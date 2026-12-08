"""
API tests for /drives against the real Postgres dev DB (same style as
test_admin_user_status.py). TestClient(app) is used WITHOUT a `with` block so
the lifespan (and the archival scheduler) never starts during pytest.

Every row these tests create is removed by the `world` fixture, in FK order:
drives -> audit_logs -> students/companies -> users.
"""
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.auth.utils import create_access_token
from app.database import SessionLocal
from app.main import app
from app.models import AuditLog, Company, Drive, DriveStatus, DriveType, Student, User, UserRole, utcnow


def _user(db, role, tag):
    user = User(
        email=f"test-drives-{tag}-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="not-a-real-hash",  # never logged in with; only used for role checks
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _company(db, tag, verified=True):
    user = _user(db, UserRole.company, tag)
    company = Company(user_id=user.id, company_name=f"Test Co {tag}", is_verified=verified)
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


def _when(days):
    return (utcnow() + timedelta(days=days)).isoformat()


@pytest.fixture()
def world():
    db = SessionLocal()
    w = SimpleNamespace(db=db, client=TestClient(app))
    w.admin = _user(db, UserRole.admin, "admin")
    w.co_user, w.co = _company(db, "a")
    w.other_co_user, w.other_co = _company(db, "b")
    w.unverified_user, w.unverified_co = _company(db, "unverified", verified=False)
    # good_student satisfies RULES_CSE below; weak_student fails on every rule.
    w.good_user, w.good = _student(db, "good", branch="CSE", cgpa=8.0, backlogs=0, batch_year=2026)
    w.weak_user, w.weak = _student(db, "weak", branch="ECE", cgpa=6.0, backlogs=2, batch_year=2027)
    w.blank_user, w.blank = _student(db, "blank")  # profile never filled in
    try:
        yield w
    finally:
        db.rollback()
        users = [w.admin, w.co_user, w.other_co_user, w.unverified_user, w.good_user, w.weak_user, w.blank_user]
        user_ids = [u.id for u in users]
        company_ids = [w.co.id, w.other_co.id, w.unverified_co.id]
        student_ids = [w.good.id, w.weak.id, w.blank.id]
        db.query(Drive).filter(Drive.company_id.in_(company_ids)).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(Student).filter(Student.id.in_(student_ids)).delete(synchronize_session=False)
        db.query(Company).filter(Company.id.in_(company_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.commit()
        db.close()


RULES_CSE = {"branches": ["CSE", "IT"], "min_cgpa": 7.5, "max_backlogs": 0, "batch_years": [2026]}


def _body(**overrides):
    body = {
        "title": "Backend Engineer",
        "type": "job",
        "description": "Build APIs.",
        "ctc_or_stipend": "12 LPA",
        "eligibility_rules": RULES_CSE,
        "deadline": _when(10),
    }
    body.update(overrides)
    return body


def _post(w, user=None, **overrides):
    resp = w.client.post("/drives", json=_body(**overrides), headers=_auth(user or w.co_user))
    assert resp.status_code == 201, resp.text
    return resp.json()


def _insert_drive(w, company, *, days, status=DriveStatus.open, title="Direct insert"):
    drive = Drive(
        company_id=company.id,
        title=title,
        type=DriveType.job,
        eligibility_rules_json={},
        deadline=utcnow() + timedelta(days=days),
        status=status,
    )
    w.db.add(drive)
    w.db.commit()
    w.db.refresh(drive)
    return drive


# ---------- posting ----------

def test_unverified_company_cannot_post(world):
    resp = world.client.post("/drives", json=_body(), headers=_auth(world.unverified_user))
    assert resp.status_code == 403, resp.text


def test_verified_company_posts_a_drive_and_it_is_stored(world):
    data = _post(world)
    assert data["status"] == "open"
    assert data["company_name"] == world.co.company_name
    assert data["eligibility_rules"] == RULES_CSE
    assert data["eligibility"] is None  # eligibility is only attached on student reads

    world.db.expire_all()
    row = world.db.get(Drive, uuid.UUID(data["id"]))
    assert row is not None and row.company_id == world.co.id
    assert row.eligibility_rules_json["min_cgpa"] == 7.5


def test_only_companies_can_post(world):
    assert world.client.post("/drives", json=_body(), headers=_auth(world.good_user)).status_code == 403
    assert world.client.post("/drives", json=_body(), headers=_auth(world.admin)).status_code == 403
    # No anonymous-POST assertion on purpose: AuditLogMiddleware would write an
    # audit row with user_id NULL that this fixture cannot clean up. The 401 path
    # is covered by the anonymous GETs in test_listing_roles / eligibility tests.


def test_post_validation_errors(world):
    h = _auth(world.co_user)
    bad_bodies = [
        _body(deadline=_when(-1)),  # in the past
        _body(deadline="2099-01-01T00:00:00"),  # no timezone
        _body(title="   "),
        _body(type="volunteering"),
        _body(eligibility_rules={"min_cgpa": 11}),
        _body(eligibility_rules={"max_backlogs": -1}),
        _body(eligibility_rules={"batch_years": [1850]}),
        _body(eligibility_rules={"min_cpga": 7}),  # typo'd key must not be silently ignored
    ]
    for body in bad_bodies:
        resp = world.client.post("/drives", json=body, headers=h)
        assert resp.status_code == 422, (body, resp.text)


# ---------- student listing + eligibility ----------

def test_student_listing_is_annotated_and_can_be_filtered(world):
    open_to_cse = _post(world)
    ece_only = _post(world, title="ECE only", eligibility_rules={"branches": ["ECE"]})

    resp = world.client.get("/drives", headers=_auth(world.good_user))
    assert resp.status_code == 200, resp.text
    by_id = {d["id"]: d for d in resp.json()}
    assert by_id[open_to_cse["id"]]["eligibility"] == {"eligible": True, "reason": "Eligible"}
    blocked = by_id[ece_only["id"]]["eligibility"]
    assert blocked["eligible"] is False and "ECE" in blocked["reason"]

    resp = world.client.get("/drives?eligible_for_me=true", headers=_auth(world.good_user))
    ids = {d["id"] for d in resp.json()}
    assert open_to_cse["id"] in ids and ece_only["id"] not in ids
    assert all(d["eligibility"]["eligible"] for d in resp.json())


def test_weak_student_is_not_eligible_and_sees_every_reason(world):
    drive = _post(world)
    resp = world.client.get("/drives", headers=_auth(world.weak_user))
    ev = {d["id"]: d for d in resp.json()}[drive["id"]]["eligibility"]
    assert ev["eligible"] is False
    assert ev["reason"].count(";") == 3  # branch, cgpa, backlogs, batch year all fail

    resp = world.client.get("/drives?eligible_for_me=true", headers=_auth(world.weak_user))
    assert drive["id"] not in {d["id"] for d in resp.json()}


def test_incomplete_profile_is_ineligible_for_restricted_drives_but_not_open_ones(world):
    restricted = _post(world)
    unrestricted = _post(world, title="Anyone", eligibility_rules={})
    resp = world.client.get("/drives", headers=_auth(world.blank_user))
    by_id = {d["id"]: d["eligibility"] for d in resp.json()}
    assert by_id[restricted["id"]]["eligible"] is False and "not set" in by_id[restricted["id"]]["reason"]
    assert by_id[unrestricted["id"]]["eligible"] is True


def test_closed_and_expired_drives_are_hidden_from_students(world):
    closed = _post(world, title="Will be closed")
    assert world.client.delete(f"/drives/{closed['id']}", headers=_auth(world.co_user)).status_code == 200
    expired = _insert_drive(world, world.co, days=-1, title="Expired")

    h = _auth(world.good_user)
    listed = {d["id"] for d in world.client.get("/drives", headers=h).json()}
    assert closed["id"] not in listed and str(expired.id) not in listed
    assert world.client.get(f"/drives/{closed['id']}", headers=h).status_code == 404
    assert world.client.get(f"/drives/{expired.id}", headers=h).status_code == 404


def test_listing_roles(world):
    assert world.client.get("/drives").status_code == 401
    assert world.client.get("/drives", headers=_auth(world.co_user)).status_code == 403  # companies use /drives/mine


def test_admin_sees_all_drives_without_annotation_and_cannot_filter_by_eligibility(world):
    drive = _post(world)
    world.client.delete(f"/drives/{drive['id']}", headers=_auth(world.co_user))
    resp = world.client.get("/drives", headers=_auth(world.admin))
    by_id = {d["id"]: d for d in resp.json()}
    assert by_id[drive["id"]]["status"] == "closed" and by_id[drive["id"]]["eligibility"] is None
    assert world.client.get("/drives?eligible_for_me=true", headers=_auth(world.admin)).status_code == 400


# ---------- company-side management ----------

def test_company_only_sees_and_manages_its_own_drives(world):
    mine = _post(world)
    theirs = _post(world, user=world.other_co_user, title="Other company drive")

    ids = {d["id"] for d in world.client.get("/drives/mine", headers=_auth(world.co_user)).json()}
    assert mine["id"] in ids and theirs["id"] not in ids

    h = _auth(world.co_user)
    assert world.client.get(f"/drives/{theirs['id']}", headers=h).status_code == 404
    assert world.client.patch(f"/drives/{theirs['id']}", json={"title": "hijack"}, headers=h).status_code == 404
    assert world.client.delete(f"/drives/{theirs['id']}", headers=h).status_code == 404

    world.db.expire_all()
    still = world.db.get(Drive, uuid.UUID(theirs["id"]))
    assert still.title == "Other company drive" and still.status == DriveStatus.open


def test_patch_updates_fields_and_replaces_rules(world):
    drive = _post(world)
    h = _auth(world.co_user)
    resp = world.client.patch(
        f"/drives/{drive['id']}",
        json={"title": "  Platform   Engineer ", "eligibility_rules": {"min_cgpa": 6}, "description": None},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["title"] == "Platform Engineer"  # whitespace normalised
    assert data["description"] is None  # explicit null clears an optional field
    assert data["eligibility_rules"] == {"branches": [], "min_cgpa": 6.0, "max_backlogs": None, "batch_years": []}
    assert data["ctc_or_stipend"] == "12 LPA"  # untouched

    world.db.expire_all()
    assert set(world.db.get(Drive, uuid.UUID(drive["id"])).eligibility_rules_json) == {
        "branches", "min_cgpa", "max_backlogs", "batch_years",
    }  # stored in the same full shape POST uses


def test_patch_rejects_null_for_required_fields(world):
    drive = _post(world)
    h = _auth(world.co_user)
    for field in ("title", "type", "deadline", "status", "eligibility_rules"):
        resp = world.client.patch(f"/drives/{drive['id']}", json={field: None}, headers=h)
        assert resp.status_code == 422, (field, resp.text)


def test_cannot_reopen_a_drive_whose_deadline_has_passed(world):
    expired_closed = _insert_drive(world, world.co, days=-2, status=DriveStatus.closed)
    h = _auth(world.co_user)
    assert world.client.patch(f"/drives/{expired_closed.id}", json={"status": "open"}, headers=h).status_code == 400
    # Reopening together with a future deadline is fine.
    resp = world.client.patch(
        f"/drives/{expired_closed.id}", json={"status": "open", "deadline": _when(5)}, headers=h
    )
    assert resp.status_code == 200 and resp.json()["status"] == "open"


def test_delete_is_a_soft_close_not_a_row_removal(world):
    drive = _post(world)
    h = _auth(world.co_user)
    resp = world.client.delete(f"/drives/{drive['id']}", headers=h)
    assert resp.status_code == 200 and resp.json()["status"] == "closed"

    world.db.expire_all()
    assert world.db.get(Drive, uuid.UUID(drive["id"])) is not None  # row still exists
    mine = {d["id"]: d for d in world.client.get("/drives/mine", headers=h).json()}
    assert mine[drive["id"]]["status"] == "closed"


# ---------- eligibility-check endpoint ----------

def test_eligibility_check_permissions_and_results(world):
    drive = _post(world)
    url = lambda student: f"/drives/{drive['id']}/eligibility-check/{student.id}"  # noqa: E731

    # A student can check themselves...
    resp = world.client.get(url(world.good), headers=_auth(world.good_user))
    assert resp.status_code == 200, resp.text
    assert resp.json()["eligible"] is True and resp.json()["student_id"] == str(world.good.id)
    # ...but not someone else.
    assert world.client.get(url(world.weak), headers=_auth(world.good_user)).status_code == 403

    # The owning company and admins can check any student.
    resp = world.client.get(url(world.weak), headers=_auth(world.co_user))
    assert resp.status_code == 200 and resp.json()["eligible"] is False
    assert world.client.get(url(world.weak), headers=_auth(world.admin)).status_code == 200

    # A different company cannot (reported as not found).
    assert world.client.get(url(world.good), headers=_auth(world.other_co_user)).status_code == 404

    # Unknown ids and anonymous callers.
    assert world.client.get(f"/drives/{uuid.uuid4()}/eligibility-check/{world.good.id}", headers=_auth(world.admin)).status_code == 404
    assert world.client.get(f"/drives/{drive['id']}/eligibility-check/{uuid.uuid4()}", headers=_auth(world.admin)).status_code == 404
    assert world.client.get(url(world.good)).status_code == 401
