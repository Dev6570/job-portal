"""
API tests for PATCH /students/me against the real Postgres dev DB.
Same conventions as test_drives_api.py: TestClient(app) without a `with`
block, a fixture that removes every row it creates in FK order, and no
anonymous POST/PATCH calls (AuditLogMiddleware would write an audit row with
user_id NULL that no fixture could clean up).
"""
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.auth.utils import create_access_token
from app.database import SessionLocal
from app.main import app
from app.models import AuditLog, Company, Drive, DriveType, Student, User, UserRole, utcnow


def _user(db, role, tag):
    user = User(
        email=f"test-students-{tag}-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="not-a-real-hash",
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth(user):
    return {"Authorization": "Bearer " + create_access_token(user.id, user.role.value)}


@pytest.fixture()
def world():
    db = SessionLocal()
    w = SimpleNamespace(db=db, client=TestClient(app))
    w.student_user = _user(db, UserRole.student, "s")
    w.student = Student(user_id=w.student_user.id, full_name="Test Student")  # profile starts empty
    w.company_user = _user(db, UserRole.company, "c")
    w.company = Company(user_id=w.company_user.id, company_name="Test Co students", is_verified=True)
    w.admin = _user(db, UserRole.admin, "a")
    db.add_all([w.student, w.company])
    db.commit()
    db.refresh(w.student)
    db.refresh(w.company)
    try:
        yield w
    finally:
        db.rollback()
        user_ids = [w.student_user.id, w.company_user.id, w.admin.id]
        db.query(Drive).filter(Drive.company_id == w.company.id).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(Student).filter(Student.id == w.student.id).delete(synchronize_session=False)
        db.query(Company).filter(Company.id == w.company.id).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.commit()
        db.close()


def _patch(w, body, user=None):
    return w.client.patch("/students/me", json=body, headers=_auth(user or w.student_user))


def test_patch_updates_sent_fields_and_returns_the_refreshed_user(world):
    resp = _patch(world, {"full_name": "  Asha   Rao ", "branch": " CSE ", "cgpa": 8.25, "backlogs": 1, "batch_year": 2026})
    assert resp.status_code == 200, resp.text
    profile = resp.json()["student_profile"]
    assert profile == {"full_name": "Asha Rao", "branch": "CSE", "cgpa": 8.25, "backlogs": 1, "batch_year": 2026}
    assert resp.json()["email"] == world.student_user.email  # same shape as /auth/me

    world.db.expire_all()
    row = world.db.get(Student, world.student.id)
    assert (row.full_name, row.branch, row.cgpa, row.backlogs, row.batch_year) == ("Asha Rao", "CSE", 8.25, 1, 2026)

    # A second PATCH touching one field leaves the others alone.
    resp = _patch(world, {"cgpa": 9.0})
    assert resp.json()["student_profile"]["cgpa"] == 9.0
    assert resp.json()["student_profile"]["branch"] == "CSE"


def test_empty_body_is_a_no_op(world):
    _patch(world, {"branch": "ECE"})
    resp = _patch(world, {})
    assert resp.status_code == 200 and resp.json()["student_profile"]["branch"] == "ECE"


def test_null_clears_optional_fields_but_not_required_ones(world):
    _patch(world, {"branch": "CSE", "cgpa": 8.0, "batch_year": 2026})
    resp = _patch(world, {"branch": None, "cgpa": None, "batch_year": None})
    assert resp.status_code == 200, resp.text
    profile = resp.json()["student_profile"]
    assert profile["branch"] is None and profile["cgpa"] is None and profile["batch_year"] is None

    assert _patch(world, {"full_name": None}).status_code == 422
    assert _patch(world, {"backlogs": None}).status_code == 422


def test_blank_branch_string_clears_the_branch(world):
    _patch(world, {"branch": "CSE"})
    resp = _patch(world, {"branch": "   "})
    assert resp.status_code == 200 and resp.json()["student_profile"]["branch"] is None


def test_validation_errors(world):
    bad_bodies = [
        {"cgpa": 11},
        {"cgpa": -0.1},
        {"backlogs": -1},
        {"backlogs": 99},
        {"batch_year": 1990},
        {"batch_year": 3000},
        {"full_name": "   "},
        {"branch": "x" * 101},
        {"cgpa": "high"},
    ]
    for body in bad_bodies:
        resp = _patch(world, body)
        assert resp.status_code == 422, (body, resp.text)


def test_students_cannot_write_fields_that_are_not_theirs(world):
    for body in (
        {"role": "admin"},
        {"is_active": False},
        {"email": "x@example.com"},
        {"skills_json": "{}"},
        {"user_id": str(uuid.uuid4())},
    ):
        assert _patch(world, body).status_code == 422, body
    world.db.expire_all()
    assert world.db.get(User, world.student_user.id).role == UserRole.student


def test_only_students_can_use_the_endpoint(world):
    assert _patch(world, {"cgpa": 8}, user=world.company_user).status_code == 403
    assert _patch(world, {"cgpa": 8}, user=world.admin).status_code == 403


def test_completing_the_profile_flips_drive_eligibility(world):
    drive = Drive(
        company_id=world.company.id,
        title="Test drive for profile flip",
        type=DriveType.job,
        eligibility_rules_json={"branches": ["CSE"], "min_cgpa": 7.5, "max_backlogs": 0, "batch_years": [2026]},
        deadline=utcnow() + timedelta(days=5),
    )
    world.db.add(drive)
    world.db.commit()
    world.db.refresh(drive)

    def eligibility():
        resp = world.client.get("/drives", headers=_auth(world.student_user))
        return {d["id"]: d["eligibility"] for d in resp.json()}[str(drive.id)]

    before = eligibility()
    assert before["eligible"] is False and "not set" in before["reason"]

    assert _patch(world, {"branch": "CSE", "cgpa": 8.0, "backlogs": 0, "batch_year": 2026}).status_code == 200
    assert eligibility() == {"eligible": True, "reason": "Eligible"}

    assert _patch(world, {"cgpa": 6.0}).status_code == 200
    after = eligibility()
    assert after["eligible"] is False and "7.5" in after["reason"]
