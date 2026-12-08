"""
API tests for /interviews and /notifications against the real Postgres dev DB
(same style as test_applications_api.py). TestClient(app) is used WITHOUT a
`with` block so the archival scheduler never starts. No anonymous POST/PATCH/
DELETE calls: the audit middleware would write a user_id NULL row these
fixtures cannot clean up.

Every row these tests create is removed by the `world` fixture, in FK order:
notifications -> interview_slots -> applications -> drives -> audit_logs ->
students/companies -> users.
"""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.auth.utils import create_access_token
from app.database import SessionLocal
from app.main import app
from app.models import (
    Application,
    ApplicationStatus,
    AuditLog,
    Company,
    Drive,
    DriveStatus,
    DriveType,
    InterviewSlot,
    Notification,
    Student,
    User,
    UserRole,
    utcnow,
)


def _user(db, role, tag):
    user = User(
        email=f"test-intv-{tag}-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="not-a-real-hash",
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _company(db, tag):
    user = _user(db, UserRole.company, tag)
    company = Company(user_id=user.id, company_name=f"Test Co {tag}", is_verified=True)
    db.add(company)
    db.commit()
    db.refresh(company)
    return user, company


def _student(db, tag):
    user = _user(db, UserRole.student, tag)
    student = Student(user_id=user.id, full_name=f"Test Student {tag}", branch="CSE", cgpa=8.0, backlogs=0, batch_year=2026)
    db.add(student)
    db.commit()
    db.refresh(student)
    return user, student


def _auth(user):
    return {"Authorization": "Bearer " + create_access_token(user.id, user.role.value)}


@pytest.fixture()
def world():
    db = SessionLocal()
    w = SimpleNamespace(db=db, client=TestClient(app))
    w.admin = _user(db, UserRole.admin, "admin")
    w.co_user, w.co = _company(db, "a")
    w.other_co_user, w.other_co = _company(db, "b")
    w.s1_user, w.s1 = _student(db, "one")
    w.s2_user, w.s2 = _student(db, "two")
    try:
        yield w
    finally:
        db.rollback()
        users = [w.admin, w.co_user, w.other_co_user, w.s1_user, w.s2_user]
        user_ids = [u.id for u in users]
        company_ids = [w.co.id, w.other_co.id]
        student_ids = [w.s1.id, w.s2.id]
        drive_ids = [d.id for d in db.query(Drive.id).filter(Drive.company_id.in_(company_ids)).all()]
        db.query(Notification).filter(Notification.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(InterviewSlot).filter(InterviewSlot.drive_id.in_(drive_ids)).delete(synchronize_session=False)
        db.query(Application).filter(
            Application.student_id.in_(student_ids) | Application.drive_id.in_(drive_ids)
        ).delete(synchronize_session=False)
        db.query(Drive).filter(Drive.company_id.in_(company_ids)).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(Student).filter(Student.id.in_(student_ids)).delete(synchronize_session=False)
        db.query(Company).filter(Company.id.in_(company_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.commit()
        db.close()


def _drive(w, company=None, title="Backend Engineer", status=DriveStatus.open):
    drive = Drive(
        company_id=(company or w.co).id,
        title=title,
        type=DriveType.job,
        eligibility_rules_json={},
        deadline=utcnow() + timedelta(days=10),
        status=status,
    )
    w.db.add(drive)
    w.db.commit()
    w.db.refresh(drive)
    return drive


def _application(w, drive, student, status=ApplicationStatus.interview):
    row = Application(drive_id=drive.id, student_id=student.id, status=status)
    w.db.add(row)
    w.db.commit()
    w.db.refresh(row)
    return row


def _db_slot(w, drive, *, hours_from_now=24, minutes=30):
    """Insert a slot straight into the DB (lets tests create past slots)."""
    start = utcnow() + timedelta(hours=hours_from_now)
    slot = InterviewSlot(drive_id=drive.id, starts_at=start, ends_at=start + timedelta(minutes=minutes))
    w.db.add(slot)
    w.db.commit()
    w.db.refresh(slot)
    return slot


def _body(drive, *, hours_from_now=24, minutes=30):
    start = utcnow() + timedelta(hours=hours_from_now)
    return {
        "drive_id": str(drive.id),
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(minutes=minutes)).isoformat(),
    }


def _create(w, user, body):
    return w.client.post("/interviews/slots", json=body, headers=_auth(user))


def _book(w, user, slot_id, application_id, client=None):
    return (client or w.client).post(
        f"/interviews/{slot_id}/book", json={"application_id": str(application_id)}, headers=_auth(user)
    )


def _notes(w, user):
    w.db.expire_all()
    return w.db.query(Notification).filter(Notification.user_id == user.id).all()


# ---------- creating slots ----------

def test_company_can_create_a_slot(world):
    w = world
    drive = _drive(w)
    r = _create(w, w.co_user, _body(drive))
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["drive_id"] == str(drive.id)
    assert data["is_booked"] is False
    assert data["booked_by"] is None


def test_naive_datetime_is_rejected(world):
    w = world
    drive = _drive(w)
    body = _body(drive)
    body["starts_at"] = "2030-01-01T10:00:00"
    body["ends_at"] = "2030-01-01T10:30:00"
    assert _create(w, w.co_user, body).status_code == 422


def test_bad_times_are_rejected(world):
    w = world
    drive = _drive(w)
    assert _create(w, w.co_user, _body(drive, hours_from_now=-2)).status_code == 422  # past
    assert _create(w, w.co_user, _body(drive, minutes=10)).status_code == 422  # too short
    assert _create(w, w.co_user, _body(drive, minutes=9 * 60)).status_code == 422  # too long
    reversed_body = _body(drive)
    reversed_body["starts_at"], reversed_body["ends_at"] = reversed_body["ends_at"], reversed_body["starts_at"]
    assert _create(w, w.co_user, reversed_body).status_code == 422
    w.db.expire_all()
    assert w.db.query(InterviewSlot).filter(InterviewSlot.drive_id == drive.id).count() == 0


def test_unknown_keys_are_rejected(world):
    w = world
    drive = _drive(w)
    body = _body(drive)
    body["application_id"] = str(uuid.uuid4())
    assert _create(w, w.co_user, body).status_code == 422


def test_cannot_create_slot_for_another_companys_or_unknown_drive(world):
    w = world
    other_drive = _drive(w, w.other_co)
    assert _create(w, w.co_user, _body(other_drive)).status_code == 404
    body = _body(other_drive)
    body["drive_id"] = str(uuid.uuid4())
    assert _create(w, w.co_user, body).status_code == 404


def test_only_companies_can_create_slots(world):
    w = world
    drive = _drive(w)
    assert _create(w, w.s1_user, _body(drive)).status_code == 403
    assert _create(w, w.admin, _body(drive)).status_code == 403


def test_overlapping_slots_are_rejected_but_back_to_back_is_fine(world):
    w = world
    drive = _drive(w)
    second_drive = _drive(w, title="Data Analyst")
    assert _create(w, w.co_user, _body(drive, hours_from_now=24, minutes=60)).status_code == 201
    # starts 30 min into the first slot
    assert _create(w, w.co_user, _body(drive, hours_from_now=24.5, minutes=60)).status_code == 409
    # overlap is company-wide, so a different drive of the same company clashes too
    assert _create(w, w.co_user, _body(second_drive, hours_from_now=24, minutes=30)).status_code == 409
    # starting exactly when the first ends is allowed
    assert _create(w, w.co_user, _body(drive, hours_from_now=25, minutes=30)).status_code == 201


def test_another_company_may_use_the_same_time(world):
    w = world
    mine = _drive(w)
    theirs = _drive(w, w.other_co)
    assert _create(w, w.co_user, _body(mine, hours_from_now=24)).status_code == 201
    assert _create(w, w.other_co_user, _body(theirs, hours_from_now=24)).status_code == 201


def test_slot_end_after_start_is_a_database_rule_too(world):
    w = world
    drive = _drive(w)
    start = utcnow() + timedelta(days=1)
    w.db.add(InterviewSlot(drive_id=drive.id, starts_at=start, ends_at=start))
    with pytest.raises(IntegrityError):
        w.db.commit()
    w.db.rollback()


# ---------- listing a drive's slots ----------

def test_company_lists_its_slots_in_time_order_with_booker_but_no_email(world):
    w = world
    drive = _drive(w)
    later = _db_slot(w, drive, hours_from_now=48)
    earlier = _db_slot(w, drive, hours_from_now=24)
    app_row = _application(w, drive, w.s1)
    assert _book(w, w.s1_user, earlier.id, app_row.id).status_code == 200

    r = w.client.get(f"/interviews/drive/{drive.id}/slots", headers=_auth(w.co_user))
    assert r.status_code == 200
    rows = r.json()
    assert [x["id"] for x in rows] == [str(earlier.id), str(later.id)]
    assert rows[0]["is_booked"] is True
    assert rows[0]["booked_by"]["student"]["full_name"] == w.s1.full_name
    assert "email" not in rows[0]["booked_by"]["student"]
    assert rows[1]["booked_by"] is None


def test_listing_access_rules(world):
    w = world
    drive = _drive(w)
    _db_slot(w, drive)
    url = f"/interviews/drive/{drive.id}/slots"
    assert w.client.get(url, headers=_auth(w.admin)).status_code == 200
    assert w.client.get(url, headers=_auth(w.other_co_user)).status_code == 404
    assert w.client.get(url, headers=_auth(w.s1_user)).status_code == 403
    assert w.client.get(url).status_code == 401
    assert w.client.get(f"/interviews/drive/{uuid.uuid4()}/slots", headers=_auth(w.admin)).status_code == 404


# ---------- deleting slots ----------

def test_company_can_delete_an_unbooked_slot(world):
    w = world
    drive = _drive(w)
    slot_id = _db_slot(w, drive).id  # read now: the object is gone after the delete
    r = w.client.delete(f"/interviews/slots/{slot_id}", headers=_auth(w.co_user))
    assert r.status_code == 204
    w.db.expire_all()
    assert w.db.get(InterviewSlot, slot_id) is None


def test_booked_slot_cannot_be_deleted(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive)
    app_row = _application(w, drive, w.s1)
    assert _book(w, w.s1_user, slot.id, app_row.id).status_code == 200
    assert w.client.delete(f"/interviews/slots/{slot.id}", headers=_auth(w.co_user)).status_code == 409
    w.db.expire_all()
    assert w.db.get(InterviewSlot, slot.id) is not None


def test_delete_is_company_and_owner_only(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive)
    assert w.client.delete(f"/interviews/slots/{slot.id}", headers=_auth(w.other_co_user)).status_code == 404
    assert w.client.delete(f"/interviews/slots/{slot.id}", headers=_auth(w.s1_user)).status_code == 403
    assert w.client.delete(f"/interviews/slots/{uuid.uuid4()}", headers=_auth(w.co_user)).status_code == 404


# ---------- booking ----------

def test_student_books_a_slot_and_both_sides_are_notified(world):
    w = world
    drive = _drive(w, title="Backend Engineer")
    slot = _db_slot(w, drive)
    app_row = _application(w, drive, w.s1)

    r = _book(w, w.s1_user, slot.id, app_row.id)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == str(slot.id)

    w.db.expire_all()
    stored = w.db.get(InterviewSlot, slot.id)
    assert stored.application_id == app_row.id
    assert stored.booked_at is not None

    student_notes = _notes(w, w.s1_user)
    company_notes = _notes(w, w.co_user)
    assert len(student_notes) == 1 and len(company_notes) == 1
    assert "Backend Engineer" in student_notes[0].message and "Test Co a" in student_notes[0].message
    assert w.s1.full_name in company_notes[0].message and "Backend Engineer" in company_notes[0].message
    assert student_notes[0].message.isascii() and company_notes[0].message.isascii()
    assert student_notes[0].is_read is False
    # nobody else got a notification
    assert _notes(w, w.s2_user) == [] and _notes(w, w.other_co_user) == []


def test_booking_needs_the_interview_stage(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive)
    for stage in (ApplicationStatus.applied, ApplicationStatus.shortlisted, ApplicationStatus.selected, ApplicationStatus.rejected):
        app_row = _application(w, drive, w.s1, status=stage)
        assert _book(w, w.s1_user, slot.id, app_row.id).status_code == 409
        w.db.delete(app_row)
        w.db.commit()
    w.db.expire_all()
    assert w.db.get(InterviewSlot, slot.id).application_id is None
    assert _notes(w, w.s1_user) == []


def test_cannot_book_with_someone_elses_application_or_unknown_ids(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive)
    theirs = _application(w, drive, w.s2)
    assert _book(w, w.s1_user, slot.id, theirs.id).status_code == 404
    mine = _application(w, drive, w.s1)
    assert _book(w, w.s1_user, uuid.uuid4(), mine.id).status_code == 404
    assert _book(w, w.s1_user, slot.id, uuid.uuid4()).status_code == 404


def test_cannot_book_a_slot_of_a_different_drive(world):
    w = world
    drive_a = _drive(w, title="A")
    drive_b = _drive(w, title="B")
    slot_b = _db_slot(w, drive_b)
    app_a = _application(w, drive_a, w.s1)
    assert _book(w, w.s1_user, slot_b.id, app_a.id).status_code == 404


def test_taken_slot_cannot_be_booked_again(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive)
    a1 = _application(w, drive, w.s1)
    a2 = _application(w, drive, w.s2)
    assert _book(w, w.s1_user, slot.id, a1.id).status_code == 200
    r = _book(w, w.s2_user, slot.id, a2.id)
    assert r.status_code == 409
    assert "taken" in r.json()["detail"]
    assert _notes(w, w.s2_user) == []
    w.db.expire_all()
    assert w.db.get(InterviewSlot, slot.id).application_id == a1.id


def test_one_booking_per_application(world):
    w = world
    drive = _drive(w)
    first = _db_slot(w, drive, hours_from_now=24)
    second = _db_slot(w, drive, hours_from_now=30)
    app_row = _application(w, drive, w.s1)
    assert _book(w, w.s1_user, first.id, app_row.id).status_code == 200
    assert _book(w, w.s1_user, second.id, app_row.id).status_code == 409
    w.db.expire_all()
    assert w.db.get(InterviewSlot, second.id).application_id is None


def test_database_also_enforces_one_booking_per_application(world):
    w = world
    drive = _drive(w)
    first = _db_slot(w, drive, hours_from_now=24)
    second = _db_slot(w, drive, hours_from_now=30)
    app_row = _application(w, drive, w.s1)
    first.application_id = app_row.id
    w.db.commit()
    second.application_id = app_row.id
    with pytest.raises(IntegrityError):
        w.db.commit()
    w.db.rollback()


def test_past_slot_cannot_be_booked(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive, hours_from_now=-5)
    app_row = _application(w, drive, w.s1)
    r = _book(w, w.s1_user, slot.id, app_row.id)
    assert r.status_code == 409
    assert "past" in r.json()["detail"]


def test_booking_body_and_role_rules(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive)
    app_row = _application(w, drive, w.s1)
    extra = w.client.post(
        f"/interviews/{slot.id}/book",
        json={"application_id": str(app_row.id), "student_id": str(w.s2.id)},
        headers=_auth(w.s1_user),
    )
    assert extra.status_code == 422
    assert _book(w, w.co_user, slot.id, app_row.id).status_code == 403
    assert _book(w, w.admin, slot.id, app_row.id).status_code == 403


def test_two_students_racing_for_one_slot_get_exactly_one_booking(world):
    w = world
    drive = _drive(w)
    slot = _db_slot(w, drive)
    a1 = _application(w, drive, w.s1)
    a2 = _application(w, drive, w.s2)

    def go(user, application):
        # own client per thread; each request gets its own DB session
        return _book(w, user, slot.id, application.id, client=TestClient(app)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda pair: go(*pair), [(w.s1_user, a1), (w.s2_user, a2)]))

    assert sorted(results) == [200, 409], results
    w.db.expire_all()
    winner = w.db.get(InterviewSlot, slot.id).application_id
    assert winner in (a1.id, a2.id)
    total = w.db.query(Notification).filter(
        Notification.user_id.in_([w.s1_user.id, w.s2_user.id, w.co_user.id])
    ).count()
    assert total == 2  # one for the winning student, one for the company


# ---------- the student's view ----------

def test_student_sees_only_interview_stage_applications(world):
    w = world
    drive = _drive(w)
    _db_slot(w, drive)
    app_row = _application(w, drive, w.s1, status=ApplicationStatus.shortlisted)
    r = w.client.get("/interviews/me", headers=_auth(w.s1_user))
    assert r.status_code == 200
    assert r.json() == []
    app_row.status = ApplicationStatus.interview
    w.db.commit()
    r = w.client.get("/interviews/me", headers=_auth(w.s1_user))
    assert [x["application_id"] for x in r.json()] == [str(app_row.id)]


def test_available_slots_are_future_unbooked_and_for_the_same_drive(world):
    w = world
    drive = _drive(w)
    other_drive = _drive(w, title="Other")
    open_slot = _db_slot(w, drive, hours_from_now=24)
    _db_slot(w, drive, hours_from_now=-5)  # past: hidden
    taken = _db_slot(w, drive, hours_from_now=30)
    _db_slot(w, other_drive, hours_from_now=24)  # other drive: hidden
    a1 = _application(w, drive, w.s1)
    a2 = _application(w, drive, w.s2)
    assert _book(w, w.s2_user, taken.id, a2.id).status_code == 200

    rows = w.client.get("/interviews/me", headers=_auth(w.s1_user)).json()
    assert len(rows) == 1
    assert rows[0]["booked_slot"] is None
    assert [s["id"] for s in rows[0]["available_slots"]] == [str(open_slot.id)]
    assert rows[0]["drive"]["title"] == drive.title


def test_booked_interview_shows_the_booking_and_no_more_options(world):
    w = world
    drive = _drive(w)
    mine = _db_slot(w, drive, hours_from_now=24)
    _db_slot(w, drive, hours_from_now=30)
    app_row = _application(w, drive, w.s1)
    assert _book(w, w.s1_user, mine.id, app_row.id).status_code == 200

    rows = w.client.get("/interviews/me", headers=_auth(w.s1_user)).json()
    assert rows[0]["booked_slot"]["id"] == str(mine.id)
    assert rows[0]["available_slots"] == []

    # the booking stays visible after the company decides
    app_row.status = ApplicationStatus.selected
    w.db.commit()
    rows = w.client.get("/interviews/me", headers=_auth(w.s1_user)).json()
    assert rows[0]["application_status"] == "selected"
    assert rows[0]["booked_slot"]["id"] == str(mine.id)


def test_only_students_use_the_student_view(world):
    w = world
    assert w.client.get("/interviews/me", headers=_auth(w.co_user)).status_code == 403
    assert w.client.get("/interviews/me").status_code == 401


# ---------- notifications ----------

def _note(w, user, text, minutes_ago=0):
    row = Notification(user_id=user.id, message=text, created_at=utcnow() - timedelta(minutes=minutes_ago))
    w.db.add(row)
    w.db.commit()
    w.db.refresh(row)
    return row


def test_users_see_only_their_own_notifications_newest_first(world):
    w = world
    _note(w, w.s1_user, "older", minutes_ago=10)
    _note(w, w.s1_user, "newer", minutes_ago=1)
    _note(w, w.s2_user, "someone else")
    rows = w.client.get("/notifications/me", headers=_auth(w.s1_user)).json()
    assert [r["message"] for r in rows] == ["newer", "older"]
    assert all(r["is_read"] is False for r in rows)
    assert w.client.get("/notifications/me").status_code == 401


def test_mark_one_notification_read(world):
    w = world
    mine = _note(w, w.s1_user, "mine")
    theirs = _note(w, w.s2_user, "theirs")
    r = w.client.patch(f"/notifications/{mine.id}/read", headers=_auth(w.s1_user))
    assert r.status_code == 200 and r.json()["is_read"] is True
    assert w.client.patch(f"/notifications/{theirs.id}/read", headers=_auth(w.s1_user)).status_code == 404
    assert w.client.patch(f"/notifications/{uuid.uuid4()}/read", headers=_auth(w.s1_user)).status_code == 404
    w.db.expire_all()
    assert w.db.get(Notification, theirs.id).is_read is False


def test_mark_all_read_only_touches_my_notifications(world):
    w = world
    _note(w, w.s1_user, "a")
    _note(w, w.s1_user, "b")
    theirs = _note(w, w.s2_user, "c")
    r = w.client.patch("/notifications/read-all", headers=_auth(w.s1_user))
    assert r.status_code == 200 and r.json() == {"updated": 2}
    rows = w.client.get("/notifications/me", headers=_auth(w.s1_user)).json()
    assert all(x["is_read"] for x in rows)
    w.db.expire_all()
    assert w.db.get(Notification, theirs.id).is_read is False
