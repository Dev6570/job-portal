"""
End-to-end test through real HTTP (TestClient -> middleware -> routers -> Postgres).

One story, every module in order:

  admin exists -> company registers (unverified, cannot post) -> admin verifies it
  -> company posts a drive -> student registers, uploads a resume, applies
  -> company shortlists -> slot is posted (booking too early is refused)
  -> company builds an assessment, student takes it -> company moves the
  student to interview -> student books the slot -> both sides are notified
  -> the pipeline analytics (company and admin) match -> company selects the
  student -> the admin placement summary shows the placement.

Unlike the other *_api.py files this one uses the REAL /auth/register and
/auth/login endpoints (the only way to prove registration, login and the rest
work together). Those two endpoints are anonymous POSTs, so AuditLogMiddleware
writes audit rows with user_id NULL that no user-based cleanup can find. The
`world` fixture removes exactly those rows and nothing else: user_id NULL,
method POST, path /auth/register or /auth/login, created after this test
started. Everything else is removed through the test users' ids, in FK order.
The test data is found again by a per-run email prefix, so cleanup still works
when the test fails half way.

Isolation: all test students use batch year 2091 (other test files use 2092 to
2094), so the institution summary is read with ?batch_year=2091. Numbers that
cannot be filtered (companies, drives) are compared as a change from a
baseline taken at the start, never as absolutes.
"""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.auth.utils import hash_password
from app.database import SessionLocal
from app.main import app
from app.models import (
    Application,
    Assessment,
    AssessmentResult,
    AuditLog,
    Company,
    Drive,
    InterviewSlot,
    Notification,
    Student,
    User,
    UserRole,
    utcnow,
)
from tests.resume_fixtures import make_docx

BATCH = 2091
PASSWORD = "IntegrationPass123!"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# The only anonymous audited calls this test makes.
ANONYMOUS_AUDIT_PATHS = ("/auth/register", "/auth/login")


@pytest.fixture()
def world():
    w = SimpleNamespace(
        client=TestClient(app),
        tag=uuid.uuid4().hex[:8],
        started=utcnow(),
    )
    try:
        yield w
    finally:
        db = SessionLocal()
        try:
            pattern = f"test-integration-{w.tag}-%"
            user_ids = [r.id for r in db.query(User.id).filter(User.email.like(pattern)).all()]
            student_ids = [r.id for r in db.query(Student.id).filter(Student.user_id.in_(user_ids)).all()]
            company_ids = [r.id for r in db.query(Company.id).filter(Company.user_id.in_(user_ids)).all()]
            drive_ids = [r.id for r in db.query(Drive.id).filter(Drive.company_id.in_(company_ids)).all()]
            assessment_ids = [
                r.id for r in db.query(Assessment.id).filter(Assessment.drive_id.in_(drive_ids)).all()
            ]
            db.query(InterviewSlot).filter(InterviewSlot.drive_id.in_(drive_ids)).delete(
                synchronize_session=False
            )
            db.query(Notification).filter(Notification.user_id.in_(user_ids)).delete(synchronize_session=False)
            db.query(AssessmentResult).filter(
                AssessmentResult.assessment_id.in_(assessment_ids)
                | AssessmentResult.student_id.in_(student_ids)
            ).delete(synchronize_session=False)
            db.query(Assessment).filter(Assessment.drive_id.in_(drive_ids)).delete(synchronize_session=False)
            db.query(Application).filter(
                Application.student_id.in_(student_ids) | Application.drive_id.in_(drive_ids)
            ).delete(synchronize_session=False)
            db.query(Drive).filter(Drive.company_id.in_(company_ids)).delete(synchronize_session=False)
            # Rows written for the test users while they were logged in.
            db.query(AuditLog).filter(AuditLog.user_id.in_(user_ids)).delete(synchronize_session=False)
            # Anonymous rows from register/login: deliberately narrow (see module docstring).
            db.query(AuditLog).filter(
                AuditLog.user_id.is_(None),
                AuditLog.method == "POST",
                AuditLog.path.in_(ANONYMOUS_AUDIT_PATHS),
                AuditLog.created_at >= w.started,
            ).delete(synchronize_session=False)
            db.query(Student).filter(Student.id.in_(student_ids)).delete(synchronize_session=False)
            db.query(Company).filter(Company.id.in_(company_ids)).delete(synchronize_session=False)
            db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
            db.commit()
        finally:
            db.close()


# ---------------------------------------------------------------- helpers

def _email(w, who):
    return f"test-integration-{w.tag}-{who}@test.com"


def _call(w, method, path, expect, token=None, **kwargs):
    """One HTTP call; fails with the response body so a failure explains itself."""
    headers = {"Authorization": "Bearer " + token} if token else {}
    resp = w.client.request(method, path, headers=headers, **kwargs)
    assert resp.status_code == expect, (
        f"{method} {path}: expected {expect}, got {resp.status_code}: {resp.text[:400]}"
    )
    return resp


def _login(w, who):
    resp = _call(w, "POST", "/auth/login", 200, json={"email": _email(w, who), "password": PASSWORD})
    body = resp.json()
    assert body["token_type"] == "bearer"
    return body["access_token"]


def _make_admin(w):
    """Admins cannot self-register, so this one row is created directly; it then
    logs in through the real endpoint like everybody else."""
    db = SessionLocal()
    try:
        db.add(User(email=_email(w, "admin"), hashed_password=hash_password(PASSWORD), role=UserRole.admin))
        db.commit()
    finally:
        db.close()


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def _stage_counts(pipeline):
    return {row["status"]: row["count"] for row in pipeline["stages"]}


def _branch_row(summary, branch):
    for row in summary["by_branch"]:
        if row["branch"] == branch:
            return row
    return {"branch": branch, "students": 0, "with_application": 0, "placed": 0}


def _assert_pipeline_at_interview(pipeline, drive_id):
    assert pipeline["drive_id"] == drive_id
    assert pipeline["total_applicants"] == 1
    counts = _stage_counts(pipeline)
    assert counts["interview"] == 1, counts
    assert sum(counts.values()) == 1, counts
    interview_row = [r for r in pipeline["stages"] if r["status"] == "interview"][0]
    assert interview_row["percent_of_applicants"] == 100
    assessment = pipeline["assessment"]
    assert assessment["exists"] is True
    assert assessment["question_count"] == 2
    assert assessment["submitted"] == 1
    assert assessment["awaiting"] == 0
    assert assessment["average_percent"] == 50
    assert pipeline["interviews"] == {"slots_total": 1, "slots_booked": 1, "slots_open": 0}
    assert pipeline["match"] == {"scored_applicants": 1, "average": 50}


# ------------------------------------------------------------------ tests

def test_full_placement_flow_through_real_http(world):
    w = world
    now = datetime.now(timezone.utc)

    # 1. An admin exists and logs in; take the baseline for global numbers.
    _make_admin(w)
    admin_tok = _login(w, "admin")
    base_summary = _call(
        w, "GET", f"/analytics/institution/summary?batch_year={BATCH}", 200, admin_tok
    ).json()
    base = base_summary["totals"]

    # 2. A company registers. It starts unverified and the response leaks no secrets.
    company_name = f"Integration Co {w.tag}"
    reg = _call(
        w,
        "POST",
        "/auth/register",
        201,
        json={
            "email": _email(w, "company"),
            "password": PASSWORD,
            "role": "company",
            "company": {"company_name": company_name, "website": "https://example.com"},
        },
    )
    assert "hashed_password" not in reg.text
    assert PASSWORD not in reg.text
    assert reg.json()["role"] == "company"
    assert reg.json()["company_profile"]["is_verified"] is False
    company_tok = _login(w, "company")

    # 3. Unverified, it cannot post a drive.
    drive_body = {
        "title": f"Integration Engineer {w.tag}",
        "type": "job",
        "description": "End-to-end test drive",
        "eligibility_rules": {"branches": ["CSE"], "min_cgpa": 7.0, "batch_years": [BATCH]},
        "required_skills": ["Python", "SQL", "Docker", "React"],
        "deadline": _iso(now + timedelta(days=7)),
    }
    _call(w, "POST", "/drives", 403, company_tok, json=drive_body)

    # 4. The admin finds it in the pending list and verifies it.
    pending = _call(w, "GET", "/admin/companies/pending", 200, admin_tok).json()
    mine = [c for c in pending if c["company_name"] == company_name]
    assert len(mine) == 1, "the new company should be in the pending list exactly once"
    verified = _call(w, "PATCH", f"/admin/companies/{mine[0]['id']}/verify", 200, admin_tok).json()
    assert verified["is_verified"] is True

    # 5. Now the drive can be posted.
    drive = _call(w, "POST", "/drives", 201, company_tok, json=drive_body).json()
    drive_id = drive["id"]
    assert drive["status"] == "open"
    assert set(drive["required_skills"]) == {"Python", "SQL", "Docker", "React"}

    # 6. A student registers and sees the drive as eligible.
    student_name = f"Integration Student {w.tag}"
    _call(
        w,
        "POST",
        "/auth/register",
        201,
        json={
            "email": _email(w, "student"),
            "password": PASSWORD,
            "role": "student",
            "student": {
                "full_name": student_name,
                "branch": "CSE",
                "cgpa": 8.0,
                "backlogs": 0,
                "batch_year": BATCH,
            },
        },
    )
    student_tok = _login(w, "student")
    seen = _call(w, "GET", f"/drives/{drive_id}", 200, student_tok).json()
    assert seen["eligibility"]["eligible"] is True

    # 7. The student uploads a resume: Python and SQL are found, Docker and React are not.
    resume = _call(
        w,
        "POST",
        "/students/me/resume",
        200,
        student_tok,
        files={"file": ("resume.docx", make_docx(["Skills: Python, SQL"]), DOCX_MIME)},
    ).json()
    assert set(resume["skills"]) == {"Python", "SQL"}

    # 8. The student applies; 2 of 4 required skills found gives a match of 50.
    applied = _call(w, "POST", "/applications", 201, student_tok, json={"drive_id": drive_id}).json()
    app_id = applied["id"]
    assert applied["status"] == "applied"
    assert applied["match_score"] == 50

    # 9. The company sees the applicant (academics only, no email) and a student
    #    cannot change application status.
    listing = _call(w, "GET", f"/applications/drive/{drive_id}", 200, company_tok)
    rows = listing.json()
    assert len(rows) == 1
    assert rows[0]["student"]["full_name"] == student_name
    assert set(rows[0]["allowed_next"]) == {"shortlisted", "rejected"}
    assert "@test.com" not in listing.text, "applicant emails must never reach the company view"
    _call(w, "PATCH", f"/applications/{app_id}/status", 403, student_tok, json={"status": "shortlisted"})

    # 10. Shortlist, then post an interview slot. Booking before the interview stage is refused.
    _call(w, "PATCH", f"/applications/{app_id}/status", 200, company_tok, json={"status": "shortlisted"})
    slot = _call(
        w,
        "POST",
        "/interviews/slots",
        201,
        company_tok,
        json={
            "drive_id": drive_id,
            "starts_at": _iso(now + timedelta(days=2)),
            "ends_at": _iso(now + timedelta(days=2, hours=1)),
        },
    ).json()
    slot_id = slot["id"]
    assert slot["is_booked"] is False
    _call(w, "POST", f"/interviews/{slot_id}/book", 409, student_tok, json={"application_id": app_id})

    # 11. The company builds a 2-question assessment; the student takes it (shortlisted is enough).
    created = _call(
        w,
        "POST",
        "/assessments",
        201,
        company_tok,
        json={
            "drive_id": drive_id,
            "title": f"Screening {w.tag}",
            "questions": [
                {"question": "Which keyword defines a function?", "options": ["def", "func", "fn"], "correct_index": 0},
                {"question": "Which is a relational database?", "options": ["Redis", "Neo4j", "PostgreSQL"], "correct_index": 2},
            ],
        },
    ).json()
    assessment_id = created["id"]
    assert [q["correct_index"] for q in created["questions"]] == [0, 2]
    paper = _call(w, "GET", f"/assessments/{assessment_id}", 200, student_tok)
    assert "correct_index" not in paper.text, "the answer key must never reach a student"
    assert len(paper.json()["questions"]) == 2
    result = _call(
        w, "POST", f"/assessments/{assessment_id}/submit", 201, student_tok, json={"answers": [0, 1]}
    ).json()
    assert (result["score"], result["total_questions"], result["percent"]) == (1, 2, 50)
    results = _call(w, "GET", f"/assessments/{assessment_id}/results", 200, company_tok)
    assert len(results.json()["results"]) == 1
    assert results.json()["results"][0]["score"] == 1
    assert "@test.com" not in results.text

    # 12. Move to interview; the student books the slot (and cannot book twice).
    _call(w, "PATCH", f"/applications/{app_id}/status", 200, company_tok, json={"status": "interview"})
    booked = _call(w, "POST", f"/interviews/{slot_id}/book", 200, student_tok, json={"application_id": app_id})
    assert booked.json()["id"] == slot_id
    _call(w, "POST", f"/interviews/{slot_id}/book", 409, student_tok, json={"application_id": app_id})

    # 13. Both sides see the booking.
    company_slots = _call(w, "GET", f"/interviews/drive/{drive_id}/slots", 200, company_tok)
    assert company_slots.json()[0]["is_booked"] is True
    assert company_slots.json()[0]["booked_by"]["application_id"] == app_id
    assert "@test.com" not in company_slots.text
    mine_interviews = _call(w, "GET", "/interviews/me", 200, student_tok).json()
    assert len(mine_interviews) == 1
    assert mine_interviews[0]["booked_slot"]["id"] == slot_id
    student_notes = _call(w, "GET", "/notifications/me", 200, student_tok).json()
    assert any("Interview booked" in n["message"] for n in student_notes)
    company_notes = _call(w, "GET", "/notifications/me", 200, company_tok).json()
    assert any("booked an interview" in n["message"] and student_name in n["message"] for n in company_notes)

    # 14. Pipeline analytics agree for the company and for the admin; a student is bounced.
    _assert_pipeline_at_interview(
        _call(w, "GET", f"/analytics/drive/{drive_id}/pipeline", 200, company_tok).json(), drive_id
    )
    _assert_pipeline_at_interview(
        _call(w, "GET", f"/analytics/drive/{drive_id}/pipeline", 200, admin_tok).json(), drive_id
    )
    _call(w, "GET", f"/analytics/drive/{drive_id}/pipeline", 403, student_tok)
    _call(w, "GET", "/analytics/institution/summary", 403, student_tok)
    _call(w, "GET", "/analytics/institution/summary", 403, company_tok)

    # 15. Select the student; the institution summary now shows one placement.
    _call(w, "PATCH", f"/applications/{app_id}/status", 200, company_tok, json={"status": "selected"})
    final = _call(w, "GET", "/applications/me", 200, student_tok).json()
    assert [a["status"] for a in final] == ["selected"]

    summary = _call(w, "GET", f"/analytics/institution/summary?batch_year={BATCH}", 200, admin_tok).json()
    totals = summary["totals"]
    assert totals["students"] == base["students"] + 1
    assert totals["with_application"] == base["with_application"] + 1
    assert totals["placed"] == base["placed"] + 1
    assert totals["offers"] == base["offers"] + 1
    assert totals["applications"] == base["applications"] + 1
    assert totals["companies_verified"] == base["companies_verified"] + 1
    assert totals["companies_pending"] == base["companies_pending"]  # registered, then verified
    assert totals["drives_total"] == base["drives_total"] + 1
    assert totals["drives_open"] == base["drives_open"] + 1
    if base["students"] == 0:
        assert totals["placement_rate"] == 100
    before = _branch_row(base_summary, "CSE")
    after = _branch_row(summary, "CSE")
    assert after["students"] == before["students"] + 1
    assert after["with_application"] == before["with_application"] + 1
    assert after["placed"] == before["placed"] + 1


def test_register_and_login_edge_cases(world):
    """The anonymous endpoints refuse what they should, and never leak a password hash."""
    w = world
    body = {
        "email": _email(w, "dup"),
        "password": PASSWORD,
        "role": "company",
        "company": {"company_name": f"Dup Co {w.tag}"},
    }
    first = _call(w, "POST", "/auth/register", 201, json=body)
    assert "hashed_password" not in first.text
    _call(w, "POST", "/auth/register", 409, json=body)

    # Admin accounts cannot be self-registered.
    _call(
        w,
        "POST",
        "/auth/register",
        403,
        json={"email": _email(w, "wannabe-admin"), "password": PASSWORD, "role": "admin"},
    )
    # A student without student details is rejected.
    _call(
        w,
        "POST",
        "/auth/register",
        422,
        json={"email": _email(w, "no-details"), "password": PASSWORD, "role": "student"},
    )
    # Wrong password and unknown user get the same answer.
    _call(w, "POST", "/auth/login", 401, json={"email": _email(w, "dup"), "password": "WrongPass123!"})
    _call(w, "POST", "/auth/login", 401, json={"email": _email(w, "nobody"), "password": PASSWORD})
    # The right password works.
    assert _login(w, "dup")
