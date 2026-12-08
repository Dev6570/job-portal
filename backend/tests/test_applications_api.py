"""
API tests for /applications against the real Postgres dev DB (same style as
test_drives_api.py). TestClient(app) is used WITHOUT a `with` block so the
archival scheduler never starts. No anonymous POST/PATCH calls: the audit
middleware would write a user_id NULL row these fixtures cannot clean up.

Every row these tests create is removed by the `world` fixture, in FK order:
applications -> drives -> audit_logs -> students/companies -> users.
"""
import uuid
from datetime import datetime, timedelta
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
    Student,
    User,
    UserRole,
    utcnow,
)


def _user(db, role, tag):
    user = User(
        email=f"test-apps-{tag}-{uuid.uuid4().hex[:8]}@example.com",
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


def _student(db, tag, **profile):
    user = _user(db, UserRole.student, tag)
    student = Student(user_id=user.id, full_name=f"Test Student {tag}", **profile)
    db.add(student)
    db.commit()
    db.refresh(student)
    return user, student


def _auth(user):
    return {"Authorization": "Bearer " + create_access_token(user.id, user.role.value)}


RULES_CSE = {"branches": ["CSE", "IT"], "min_cgpa": 7.5, "max_backlogs": 0, "batch_years": [2026]}


@pytest.fixture()
def world():
    db = SessionLocal()
    w = SimpleNamespace(db=db, client=TestClient(app))
    w.admin = _user(db, UserRole.admin, "admin")
    w.co_user, w.co = _company(db, "a")
    w.other_co_user, w.other_co = _company(db, "b")
    # good_student satisfies RULES_CSE; weak_student fails every rule.
    w.good_user, w.good = _student(db, "good", branch="CSE", cgpa=8.0, backlogs=0, batch_year=2026)
    w.weak_user, w.weak = _student(db, "weak", branch="ECE", cgpa=6.0, backlogs=2, batch_year=2027)
    w.blank_user, w.blank = _student(db, "blank")
    try:
        yield w
    finally:
        db.rollback()
        users = [w.admin, w.co_user, w.other_co_user, w.good_user, w.weak_user, w.blank_user]
        user_ids = [u.id for u in users]
        company_ids = [w.co.id, w.other_co.id]
        student_ids = [w.good.id, w.weak.id, w.blank.id]
        drive_ids = [d.id for d in db.query(Drive.id).filter(Drive.company_id.in_(company_ids)).all()]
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


def _drive(w, company=None, *, rules=None, days=10, status=DriveStatus.open, title="Backend Engineer"):
    drive = Drive(
        company_id=(company or w.co).id,
        title=title,
        type=DriveType.job,
        eligibility_rules_json=RULES_CSE if rules is None else rules,
        deadline=utcnow() + timedelta(days=days),
        status=status,
    )
    w.db.add(drive)
    w.db.commit()
    w.db.refresh(drive)
    return drive


def _apply(w, user, drive_id):
    return w.client.post("/applications", json={"drive_id": str(drive_id)}, headers=_auth(user))


def _count(w, drive_id=None):
    w.db.expire_all()
    q = w.db.query(Application)
    if drive_id is not None:
        q = q.filter(Application.drive_id == drive_id)
    return q.count()


def _set_status(w, user, application_id, new_status):
    return w.client.patch(
        f"/applications/{application_id}/status", json={"status": new_status}, headers=_auth(user)
    )


# ---------- applying ----------

def test_eligible_student_can_apply(world):
    drive = _drive(world)
    resp = _apply(world, world.good_user, drive.id)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["status"] == "applied"
    assert data["match_score"] is None
    assert data["drive"]["id"] == str(drive.id)
    assert data["drive"]["company_name"] == world.co.company_name
    assert _count(world, drive.id) == 1


def test_duplicate_application_is_409_and_creates_no_second_row(world):
    drive = _drive(world)
    assert _apply(world, world.good_user, drive.id).status_code == 201
    resp = _apply(world, world.good_user, drive.id)
    assert resp.status_code == 409, resp.text
    assert "already applied" in resp.json()["detail"]
    assert _count(world, drive.id) == 1


def test_database_itself_rejects_a_duplicate_pair(world):
    # The unique constraint is the real guarantee against a double-click race.
    drive = _drive(world)
    world.db.add(Application(drive_id=drive.id, student_id=world.good.id))
    world.db.commit()
    world.db.add(Application(drive_id=drive.id, student_id=world.good.id))
    with pytest.raises(IntegrityError):
        world.db.commit()
    world.db.rollback()


def test_ineligible_student_gets_403_with_the_requirement(world):
    drive = _drive(world)
    resp = _apply(world, world.weak_user, drive.id)
    assert resp.status_code == 403, resp.text
    detail = resp.json()["detail"]
    assert detail.startswith("Not eligible: ")
    assert "CSE" in detail
    assert _count(world, drive.id) == 0


def test_incomplete_profile_fails_closed_on_a_restricted_drive(world):
    drive = _drive(world)
    resp = _apply(world, world.blank_user, drive.id)
    assert resp.status_code == 403, resp.text
    assert _count(world, drive.id) == 0


def test_incomplete_profile_can_apply_to_an_unrestricted_drive(world):
    drive = _drive(world, rules={})
    assert _apply(world, world.blank_user, drive.id).status_code == 201


def test_cannot_apply_to_a_closed_drive(world):
    drive = _drive(world, status=DriveStatus.closed)
    resp = _apply(world, world.good_user, drive.id)
    assert resp.status_code == 409, resp.text
    assert _count(world, drive.id) == 0


def test_cannot_apply_after_the_deadline(world):
    drive = _drive(world, days=-1)  # status still "open" but the deadline has passed
    resp = _apply(world, world.good_user, drive.id)
    assert resp.status_code == 409, resp.text
    assert _count(world, drive.id) == 0


def test_unknown_drive_is_404(world):
    assert _apply(world, world.good_user, uuid.uuid4()).status_code == 404


def test_only_students_can_apply(world):
    drive = _drive(world)
    assert _apply(world, world.co_user, drive.id).status_code == 403
    assert _apply(world, world.admin, drive.id).status_code == 403
    assert _count(world, drive.id) == 0


def test_create_body_cannot_smuggle_status_or_score(world):
    drive = _drive(world)
    resp = world.client.post(
        "/applications",
        json={"drive_id": str(drive.id), "status": "selected", "match_score": 100},
        headers=_auth(world.good_user),
    )
    assert resp.status_code == 422, resp.text
    assert _count(world, drive.id) == 0


def test_malformed_drive_id_is_422(world):
    resp = world.client.post("/applications", json={"drive_id": "nope"}, headers=_auth(world.good_user))
    assert resp.status_code == 422


def test_full_flow_company_posts_drive_via_api_then_student_applies(world):
    body = {
        "title": "SDE Intern",
        "type": "internship",
        "eligibility_rules": RULES_CSE,
        "deadline": (utcnow() + timedelta(days=5)).isoformat(),
    }
    posted = world.client.post("/drives", json=body, headers=_auth(world.co_user))
    assert posted.status_code == 201, posted.text
    drive_id = posted.json()["id"]

    assert _apply(world, world.good_user, drive_id).status_code == 201

    applicants = world.client.get(f"/applications/drive/{drive_id}", headers=_auth(world.co_user))
    assert applicants.status_code == 200, applicants.text
    assert [a["student"]["full_name"] for a in applicants.json()] == [world.good.full_name]


# ---------- student's own list ----------

def test_students_see_only_their_own_applications(world):
    drive = _drive(world, rules={})
    _apply(world, world.good_user, drive.id)
    mine = world.client.get("/applications/me", headers=_auth(world.good_user))
    assert mine.status_code == 200, mine.text
    assert [a["drive"]["id"] for a in mine.json()] == [str(drive.id)]

    theirs = world.client.get("/applications/me", headers=_auth(world.weak_user))
    assert theirs.status_code == 200
    assert theirs.json() == []


def test_my_applications_is_students_only(world):
    assert world.client.get("/applications/me", headers=_auth(world.co_user)).status_code == 403
    assert world.client.get("/applications/me", headers=_auth(world.admin)).status_code == 403


def test_my_applications_requires_login(world):
    # GET is not audited, so this anonymous call leaves nothing behind.
    assert world.client.get("/applications/me").status_code == 401


# ---------- company / admin view ----------

def test_company_sees_applicants_of_its_own_drive(world):
    drive = _drive(world, rules={})
    _apply(world, world.good_user, drive.id)
    _apply(world, world.weak_user, drive.id)
    resp = world.client.get(f"/applications/drive/{drive.id}", headers=_auth(world.co_user))
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    assert len(rows) == 2
    good = next(r for r in rows if r["student"]["student_id"] == str(world.good.id))
    assert good["student"]["branch"] == "CSE"
    assert good["student"]["cgpa"] == 8.0
    assert good["allowed_next"] == ["shortlisted", "rejected"]


def test_company_view_does_not_expose_applicant_email(world):
    drive = _drive(world, rules={})
    _apply(world, world.good_user, drive.id)
    row = world.client.get(f"/applications/drive/{drive.id}", headers=_auth(world.co_user)).json()[0]
    assert "email" not in row["student"]
    assert world.good_user.email not in str(row)


def test_company_cannot_see_another_companys_applicants(world):
    drive = _drive(world, rules={})
    _apply(world, world.good_user, drive.id)
    resp = world.client.get(f"/applications/drive/{drive.id}", headers=_auth(world.other_co_user))
    assert resp.status_code == 404


def test_admin_can_see_any_drives_applicants(world):
    drive = _drive(world, rules={})
    _apply(world, world.good_user, drive.id)
    resp = world.client.get(f"/applications/drive/{drive.id}", headers=_auth(world.admin))
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_student_cannot_list_a_drives_applicants(world):
    drive = _drive(world, rules={})
    assert world.client.get(f"/applications/drive/{drive.id}", headers=_auth(world.good_user)).status_code == 403


def test_applicants_of_unknown_drive_is_404(world):
    assert world.client.get(f"/applications/drive/{uuid.uuid4()}", headers=_auth(world.admin)).status_code == 404
    assert world.client.get(f"/applications/drive/{uuid.uuid4()}", headers=_auth(world.co_user)).status_code == 404


# ---------- status changes ----------

def _applied(world, rules=None):
    drive = _drive(world, rules={} if rules is None else rules)
    app_id = _apply(world, world.good_user, drive.id).json()["id"]
    return drive, app_id


def test_company_walks_an_application_through_to_selected(world):
    _, app_id = _applied(world)
    for step in ("shortlisted", "interview", "selected"):
        resp = _set_status(world, world.co_user, app_id, step)
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == step
    assert resp.json()["allowed_next"] == []

    mine = world.client.get("/applications/me", headers=_auth(world.good_user)).json()
    assert mine[0]["status"] == "selected"


def test_updated_at_moves_when_status_changes(world):
    _, app_id = _applied(world)
    def updated_at():
        raw = world.client.get("/applications/me", headers=_auth(world.good_user)).json()[0]["updated_at"]
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))

    before = updated_at()
    assert _set_status(world, world.co_user, app_id, "shortlisted").status_code == 200
    assert updated_at() > before


def test_skipping_a_stage_is_409_and_changes_nothing(world):
    _, app_id = _applied(world)
    resp = _set_status(world, world.co_user, app_id, "interview")
    assert resp.status_code == 409, resp.text
    world.db.expire_all()
    assert world.db.get(Application, uuid.UUID(app_id)).status == ApplicationStatus.applied


def test_cannot_move_backwards(world):
    _, app_id = _applied(world)
    assert _set_status(world, world.co_user, app_id, "shortlisted").status_code == 200
    assert _set_status(world, world.co_user, app_id, "applied").status_code == 409


def test_same_status_is_409(world):
    _, app_id = _applied(world)
    assert _set_status(world, world.co_user, app_id, "applied").status_code == 409


def test_rejected_is_final(world):
    _, app_id = _applied(world)
    assert _set_status(world, world.co_user, app_id, "rejected").status_code == 200
    resp = _set_status(world, world.co_user, app_id, "shortlisted")
    assert resp.status_code == 409
    assert "can no longer change" in resp.json()["detail"]


def test_can_reject_from_a_mid_stage(world):
    _, app_id = _applied(world)
    _set_status(world, world.co_user, app_id, "shortlisted")
    _set_status(world, world.co_user, app_id, "interview")
    assert _set_status(world, world.co_user, app_id, "rejected").status_code == 200


def test_unknown_status_value_is_422(world):
    _, app_id = _applied(world)
    assert _set_status(world, world.co_user, app_id, "hired").status_code == 422


def test_status_body_rejects_extra_keys(world):
    _, app_id = _applied(world)
    resp = world.client.patch(
        f"/applications/{app_id}/status",
        json={"status": "shortlisted", "match_score": 99},
        headers=_auth(world.co_user),
    )
    assert resp.status_code == 422


def test_other_company_gets_404_when_changing_status(world):
    _, app_id = _applied(world)
    assert _set_status(world, world.other_co_user, app_id, "shortlisted").status_code == 404
    world.db.expire_all()
    assert world.db.get(Application, uuid.UUID(app_id)).status == ApplicationStatus.applied


def test_students_and_admins_cannot_change_status(world):
    _, app_id = _applied(world)
    assert _set_status(world, world.good_user, app_id, "shortlisted").status_code == 403
    assert _set_status(world, world.admin, app_id, "shortlisted").status_code == 403
    world.db.expire_all()
    assert world.db.get(Application, uuid.UUID(app_id)).status == ApplicationStatus.applied


def test_unknown_application_is_404(world):
    assert _set_status(world, world.co_user, uuid.uuid4(), "shortlisted").status_code == 404


def test_company_can_still_process_applicants_after_the_drive_closes(world):
    drive, app_id = _applied(world)
    drive.status = DriveStatus.closed
    world.db.commit()
    assert _set_status(world, world.co_user, app_id, "shortlisted").status_code == 200


# ---------- match_score column ----------

def test_match_score_must_be_between_0_and_100(world):
    drive = _drive(world)
    world.db.add(Application(drive_id=drive.id, student_id=world.good.id, match_score=100))
    world.db.commit()
    world.db.add(Application(drive_id=drive.id, student_id=world.weak.id, match_score=101))
    with pytest.raises(IntegrityError):
        world.db.commit()
    world.db.rollback()
