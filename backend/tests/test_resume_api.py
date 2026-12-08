"""
API tests for the resume module (/students/me/resume, /skills, drives'
required_skills and the match score on applications), against the real
Postgres dev DB. Same conventions as test_assessments_api.py: TestClient(app)
without a `with` block, no anonymous POST/PATCH/DELETE (the audit middleware
would write a user_id NULL row these fixtures cannot clean up), and the `world`
fixture removes everything it created in FK order.
"""
import io
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.auth.utils import create_access_token
from app.database import SessionLocal
from app.main import app
from app.models import (
    Application,
    ApplicationStatus,
    AuditLog,
    Company,
    Drive,
    DriveType,
    Student,
    User,
    UserRole,
    utcnow,
)
from app.resume.parser import MAX_BYTES
from tests.resume_fixtures import (
    make_blank_pdf,
    make_docx,
    make_pdf,
    make_plain_zip,
    make_zip_bomb_docx,
)


def _user(db, role, tag):
    user = User(
        email=f"test-resume-{tag}-{uuid.uuid4().hex[:8]}@example.com",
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
    fields = dict(branch="CSE", cgpa=8.0, backlogs=0, batch_year=2026)
    fields.update(profile)
    student = Student(user_id=user.id, full_name=f"Test Student {tag}", **fields)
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
    w.s1_user, w.s1 = _student(db, "one")
    w.s2_user, w.s2 = _student(db, "two")
    try:
        yield w
    finally:
        db.rollback()
        users = [w.admin, w.co_user, w.s1_user, w.s2_user]
        user_ids = [u.id for u in users]
        student_ids = [w.s1.id, w.s2.id]
        drive_ids = [d.id for d in db.query(Drive.id).filter(Drive.company_id == w.co.id).all()]
        db.query(Application).filter(
            Application.student_id.in_(student_ids) | Application.drive_id.in_(drive_ids)
        ).delete(synchronize_session=False)
        db.query(Drive).filter(Drive.company_id == w.co.id).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(Student).filter(Student.id.in_(student_ids)).delete(synchronize_session=False)
        db.query(Company).filter(Company.id == w.co.id).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.commit()
        db.close()


# A resume whose detected skills are exactly Docker, Python, SQL.
RESUME_LINES = ["Skills: Python, SQL, Docker", "Experience: built internal tools"]


def _upload(w, user, data, filename="resume.pdf", content_type="application/pdf"):
    return w.client.post(
        "/students/me/resume",
        files={"file": (filename, data, content_type)},
        headers=_auth(user),
    )


def _db_skills(w, student):
    w.db.expire_all()
    row = w.db.get(Student, student.id)
    return row.skills_json


def _post_drive(w, **over):
    body = {
        "title": "Backend Engineer",
        "type": "job",
        "eligibility_rules": {},
        "deadline": (utcnow() + timedelta(days=10)).isoformat(),
    }
    body.update(over)
    return w.client.post("/drives", json=body, headers=_auth(w.co_user))


def _drive_row(w, required_skills=None, rules=None):
    drive = Drive(
        company_id=w.co.id,
        title="Backend Engineer",
        type=DriveType.job,
        eligibility_rules_json=rules or {},
        required_skills=required_skills or [],
        deadline=utcnow() + timedelta(days=10),
    )
    w.db.add(drive)
    w.db.commit()
    w.db.refresh(drive)
    return drive


def _apply(w, user, drive):
    return w.client.post("/applications", json={"drive_id": str(drive.id)}, headers=_auth(user))


def _score_in_db(w, application_id):
    w.db.expire_all()
    return w.db.get(Application, uuid.UUID(str(application_id))).match_score


# ---------- uploading ----------

def test_student_can_upload_a_pdf_and_gets_the_detected_skills(world):
    w = world
    r = _upload(w, w.s1_user, make_pdf(RESUME_LINES))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["skills"] == ["Docker", "Python", "SQL"]
    assert data["source"] == "pdf"
    assert set(data) == {"skills", "source", "parsed_at", "text_chars"}  # no resume text comes back
    stored = _db_skills(w, w.s1)
    assert stored["skills"] == ["Docker", "Python", "SQL"] and stored["source"] == "pdf"


def test_student_can_upload_a_docx(world):
    w = world
    data = make_docx(["Skills: Python"], table_cells=["Docker", "SQL"])
    r = _upload(w, w.s1_user, data, filename="cv.docx", content_type="application/octet-stream")
    assert r.status_code == 200, r.text
    assert r.json()["skills"] == ["Docker", "Python", "SQL"]
    assert r.json()["source"] == "docx"


def test_file_type_comes_from_the_bytes_not_the_name_or_header(world):
    w = world
    r = _upload(w, w.s1_user, make_pdf(RESUME_LINES), filename="resume.txt", content_type="text/plain")
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "pdf"


def test_a_new_upload_replaces_the_old_skills(world):
    w = world
    assert _upload(w, w.s1_user, make_pdf(["Python and SQL"])).status_code == 200
    r = _upload(w, w.s1_user, make_pdf(["Java and Docker"]))
    assert r.json()["skills"] == ["Docker", "Java"]
    assert _db_skills(w, w.s1)["skills"] == ["Docker", "Java"]


def test_resume_with_no_known_skills_is_stored_as_an_empty_list(world):
    w = world
    r = _upload(w, w.s1_user, make_pdf(["I enjoy hiking and chess"]))
    assert r.status_code == 200
    assert r.json()["skills"] == []
    assert _db_skills(w, w.s1)["skills"] == []


def test_get_resume_returns_the_saved_skills_and_404_before_any_upload(world):
    w = world
    r = w.client.get("/students/me/resume", headers=_auth(w.s1_user))
    assert r.status_code == 404
    assert _upload(w, w.s1_user, make_pdf(RESUME_LINES)).status_code == 200
    r = w.client.get("/students/me/resume", headers=_auth(w.s1_user))
    assert r.status_code == 200 and r.json()["skills"] == ["Docker", "Python", "SQL"]


def test_one_students_resume_never_touches_another(world):
    w = world
    assert _upload(w, w.s1_user, make_pdf(RESUME_LINES)).status_code == 200
    assert _db_skills(w, w.s2) is None
    assert w.client.get("/students/me/resume", headers=_auth(w.s2_user)).status_code == 404


# ---------- uploads that must be refused (and must not change anything) ----------

def _refused(w, data, expected, **kw):
    assert _upload(w, w.s1_user, make_pdf(["Skills: Java"])).status_code == 200
    before = _db_skills(w, w.s1)
    r = _upload(w, w.s1_user, data, **kw)
    assert r.status_code == expected, r.text
    assert isinstance(r.json()["detail"], str) and r.json()["detail"]
    assert _db_skills(w, w.s1) == before  # the earlier resume is untouched
    return r


def test_plain_text_pretending_to_be_a_pdf_is_a_415(world):
    _refused(world, b"I am just text", 415, filename="resume.pdf", content_type="application/pdf")


def test_non_word_zip_and_images_are_a_415(world):
    _refused(world, make_plain_zip(), 415, filename="resume.docx")
    _refused(world, b"\x89PNG\r\n\x1a\n" + b"0" * 100, 415, filename="resume.png", content_type="image/png")


def test_oversized_upload_is_a_413(world):
    _refused(world, b"%PDF-" + b"0" * MAX_BYTES, 413)


def test_empty_file_is_a_422(world):
    _refused(world, b"", 422)


def test_scanned_pdf_without_text_is_a_422(world):
    r = _refused(world, make_blank_pdf(), 422)
    assert "No readable text" in r.json()["detail"]


def test_corrupt_pdf_is_a_422_not_a_500(world):
    _refused(world, b"%PDF-1.4\nnot really a pdf\n%%EOF", 422)
    _refused(world, make_pdf(["Python"])[:80], 422)


def test_zip_bomb_docx_is_a_422_and_does_not_hang_the_server(world):
    _refused(world, make_zip_bomb_docx(xml_megabytes=25), 422, filename="resume.docx")


def test_password_protected_pdf_is_a_422(world):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(make_pdf(["Skills: Python"]))))
    writer.encrypt("secret", algorithm="RC4-128")
    buf = io.BytesIO()
    writer.write(buf)
    _refused(world, buf.getvalue(), 422)


def test_missing_file_field_is_a_422(world):
    w = world
    r = w.client.post("/students/me/resume", data={"note": "no file"}, headers=_auth(w.s1_user))
    assert r.status_code == 422


# ---------- who may use it ----------

def test_only_students_can_use_the_resume_endpoints(world):
    w = world
    for user in (w.co_user, w.admin):
        assert _upload(w, user, make_pdf(RESUME_LINES)).status_code == 403
        assert w.client.get("/students/me/resume", headers=_auth(user)).status_code == 403
        assert w.client.delete("/students/me/resume", headers=_auth(user)).status_code == 403


def test_resume_get_needs_a_login(world):
    w = world
    # GET only: anonymous writes would leave an audit row the fixture cannot clean up.
    assert w.client.get("/students/me/resume").status_code == 401
    assert w.client.get("/skills").status_code == 401


def test_skills_are_not_exposed_through_the_profile_or_auth_me(world):
    w = world
    assert _upload(w, w.s1_user, make_pdf(RESUME_LINES)).status_code == 200
    r = w.client.get("/auth/me", headers=_auth(w.s1_user))
    assert r.status_code == 200
    assert "skills" not in r.text


def test_student_cannot_write_skills_through_the_profile_endpoint(world):
    w = world
    r = w.client.patch("/students/me", json={"skills_json": {"skills": ["Python"]}}, headers=_auth(w.s1_user))
    assert r.status_code == 422
    assert _db_skills(w, w.s1) is None


# ---------- deleting ----------

def test_delete_forgets_the_skills_and_is_safe_to_repeat(world):
    w = world
    assert _upload(w, w.s1_user, make_pdf(RESUME_LINES)).status_code == 200
    assert w.client.delete("/students/me/resume", headers=_auth(w.s1_user)).status_code == 204
    assert _db_skills(w, w.s1) is None
    assert w.client.get("/students/me/resume", headers=_auth(w.s1_user)).status_code == 404
    assert w.client.delete("/students/me/resume", headers=_auth(w.s1_user)).status_code == 204


# ---------- the skills list ----------

def test_skills_list_is_sorted_and_open_to_every_role(world):
    w = world
    for user in (w.s1_user, w.co_user, w.admin):
        r = w.client.get("/skills", headers=_auth(user))
        assert r.status_code == 200
        names = r.json()
        assert names == sorted(names, key=str.casefold)
        assert "Python" in names and "Go" in names


# ---------- drives: required_skills ----------

def test_drive_defaults_to_no_required_skills(world):
    w = world
    r = _post_drive(w)
    assert r.status_code == 201, r.text
    assert r.json()["required_skills"] == []


def test_required_skills_are_canonicalised_and_deduplicated(world):
    w = world
    r = _post_drive(w, required_skills=["python", "PYTHON", " postgres ", "k8s"])
    assert r.status_code == 201, r.text
    assert r.json()["required_skills"] == ["Python", "PostgreSQL", "Kubernetes"]
    w.db.expire_all()
    row = w.db.get(Drive, uuid.UUID(r.json()["id"]))
    assert row.required_skills == ["Python", "PostgreSQL", "Kubernetes"]


def test_required_skills_must_come_from_the_taxonomy(world):
    w = world
    r = _post_drive(w, required_skills=["Python", "Haskell"])
    assert r.status_code == 422
    assert "Haskell" in r.text
    assert w.db.query(Drive).filter(Drive.company_id == w.co.id).count() == 0


def test_too_many_required_skills_is_a_422(world):
    w = world
    from app.resume.taxonomy import all_skill_names

    names = all_skill_names()[:31]
    assert _post_drive(w, required_skills=names).status_code == 422


def test_required_skills_do_not_appear_inside_the_eligibility_rules(world):
    w = world
    r = _post_drive(w, required_skills=["Python"], eligibility_rules={"min_cgpa": 6})
    assert r.status_code == 201
    assert r.json()["eligibility_rules"] == {"branches": [], "min_cgpa": 6.0, "max_backlogs": None, "batch_years": []}


def test_company_can_change_required_skills_and_other_edits_leave_them_alone(world):
    w = world
    drive = _post_drive(w, required_skills=["Python"]).json()
    r = w.client.patch(f"/drives/{drive['id']}", json={"title": "Platform Engineer"}, headers=_auth(w.co_user))
    assert r.status_code == 200 and r.json()["required_skills"] == ["Python"]
    r = w.client.patch(f"/drives/{drive['id']}", json={"required_skills": ["docker", "Go"]}, headers=_auth(w.co_user))
    assert r.status_code == 200 and r.json()["required_skills"] == ["Docker", "Go"]
    r = w.client.patch(f"/drives/{drive['id']}", json={"required_skills": []}, headers=_auth(w.co_user))
    assert r.status_code == 200 and r.json()["required_skills"] == []


def test_required_skills_cannot_be_set_to_null_or_unknown_on_update(world):
    w = world
    drive = _post_drive(w, required_skills=["Python"]).json()
    assert w.client.patch(f"/drives/{drive['id']}", json={"required_skills": None}, headers=_auth(w.co_user)).status_code == 422
    assert w.client.patch(f"/drives/{drive['id']}", json={"required_skills": ["Cobol"]}, headers=_auth(w.co_user)).status_code == 422
    assert w.client.get("/drives/mine", headers=_auth(w.co_user)).json()[0]["required_skills"] == ["Python"]


# ---------- match score when applying ----------

def test_apply_sets_the_match_score_from_the_resume(world):
    w = world
    assert _upload(w, w.s1_user, make_pdf(RESUME_LINES)).status_code == 200  # Docker, Python, SQL
    drive = _drive_row(w, required_skills=["Python", "Docker", "Go", "AWS"])
    r = _apply(w, w.s1_user, drive)
    assert r.status_code == 201, r.text
    assert r.json()["match_score"] == 50
    assert _score_in_db(w, r.json()["id"]) == 50


def test_no_resume_means_no_score(world):
    w = world
    drive = _drive_row(w, required_skills=["Python"])
    r = _apply(w, w.s1_user, drive)
    assert r.status_code == 201 and r.json()["match_score"] is None


def test_drive_without_required_skills_means_no_score(world):
    w = world
    assert _upload(w, w.s1_user, make_pdf(RESUME_LINES)).status_code == 200
    drive = _drive_row(w)
    r = _apply(w, w.s1_user, drive)
    assert r.status_code == 201 and r.json()["match_score"] is None


def test_resume_with_none_of_the_skills_scores_zero(world):
    w = world
    assert _upload(w, w.s1_user, make_pdf(["I enjoy hiking"])).status_code == 200
    drive = _drive_row(w, required_skills=["Python"])
    assert _apply(w, w.s1_user, drive).json()["match_score"] == 0


def test_required_skills_are_not_an_eligibility_gate(world):
    w = world
    # Zero matching skills can still apply...
    assert _upload(w, w.s1_user, make_pdf(["I enjoy hiking"])).status_code == 200
    drive = _drive_row(w, required_skills=["Python"])
    assert _apply(w, w.s1_user, drive).status_code == 201
    # ...and a perfect match is still refused when the eligibility rules say no.
    assert _upload(w, w.s2_user, make_pdf(["Python"])).status_code == 200
    strict = _drive_row(w, required_skills=["Python"], rules={"min_cgpa": 9.9})
    assert _apply(w, w.s2_user, strict).status_code == 403


def test_a_student_cannot_send_their_own_match_score(world):
    w = world
    drive = _drive_row(w, required_skills=["Python"])
    r = w.client.post(
        "/applications", json={"drive_id": str(drive.id), "match_score": 100}, headers=_auth(w.s1_user)
    )
    assert r.status_code == 422


# ---------- keeping scores in step ----------

def test_upload_after_applying_fills_in_and_updates_the_score(world):
    w = world
    drive = _drive_row(w, required_skills=["Python", "Docker", "Go", "AWS"])
    app_id = _apply(w, w.s1_user, drive).json()["id"]
    assert _score_in_db(w, app_id) is None

    assert _upload(w, w.s1_user, make_pdf(RESUME_LINES)).status_code == 200  # Docker, Python, SQL
    assert _score_in_db(w, app_id) == 50

    # "golang", not "Go": a plain "Go" is deliberately not detected (see the parser tests).
    assert _upload(w, w.s1_user, make_pdf(["Python Docker golang AWS"])).status_code == 200
    assert _score_in_db(w, app_id) == 100

    assert w.client.delete("/students/me/resume", headers=_auth(w.s1_user)).status_code == 204
    assert _score_in_db(w, app_id) is None


def test_finished_applications_keep_the_score_the_company_saw(world):
    w = world
    drive = _drive_row(w, required_skills=["Python", "Docker"])
    assert _upload(w, w.s1_user, make_pdf(["Python"])).status_code == 200
    live = _apply(w, w.s1_user, drive).json()["id"]  # 50

    done_drive = _drive_row(w, required_skills=["Python", "Docker"])
    done = Application(
        drive_id=done_drive.id, student_id=w.s1.id, status=ApplicationStatus.rejected, match_score=50
    )
    w.db.add(done)
    w.db.commit()
    done_id = done.id

    assert _upload(w, w.s1_user, make_pdf(["Python Docker"])).status_code == 200
    assert _score_in_db(w, live) == 100  # still in play: updated
    assert _score_in_db(w, done_id) == 50  # decided: left alone


def test_changing_a_drives_required_skills_rescores_live_applicants(world):
    w = world
    drive = _post_drive(w, required_skills=["Python", "Go"]).json()
    drive_obj = SimpleNamespace(id=uuid.UUID(drive["id"]))
    assert _upload(w, w.s1_user, make_pdf(["Python Docker"])).status_code == 200
    a1 = _apply(w, w.s1_user, drive_obj).json()["id"]  # 1 of 2 = 50
    a2 = _apply(w, w.s2_user, drive_obj).json()["id"]  # no resume
    assert _score_in_db(w, a1) == 50 and _score_in_db(w, a2) is None

    r = w.client.patch(f"/drives/{drive['id']}", json={"required_skills": ["Python", "Docker"]}, headers=_auth(w.co_user))
    assert r.status_code == 200
    assert _score_in_db(w, a1) == 100
    assert _score_in_db(w, a2) is None  # still no resume

    r = w.client.patch(f"/drives/{drive['id']}", json={"required_skills": []}, headers=_auth(w.co_user))
    assert r.status_code == 200
    assert _score_in_db(w, a1) is None  # nothing to compare against any more


def test_editing_something_else_does_not_touch_scores(world):
    w = world
    drive = _post_drive(w, required_skills=["Python", "Go"]).json()
    assert _upload(w, w.s1_user, make_pdf(["Python"])).status_code == 200
    app_id = _apply(w, w.s1_user, SimpleNamespace(id=uuid.UUID(drive["id"]))).json()["id"]
    assert _score_in_db(w, app_id) == 50
    assert w.client.patch(f"/drives/{drive['id']}", json={"title": "Renamed"}, headers=_auth(w.co_user)).status_code == 200
    assert _score_in_db(w, app_id) == 50


# ---------- what the company sees ----------

def test_company_sees_the_score_but_never_the_skills_or_resume(world):
    w = world
    drive = _drive_row(w, required_skills=["Python", "Docker"])
    assert _upload(w, w.s1_user, make_pdf(["Python Secretword"])).status_code == 200
    assert _apply(w, w.s1_user, drive).status_code == 201

    r = w.client.get(f"/applications/drive/{drive.id}", headers=_auth(w.co_user))
    assert r.status_code == 200, r.text
    assert r.json()[0]["match_score"] == 50
    assert "skills" not in r.text and "Python" not in r.text and "Secretword" not in r.text


def test_students_own_application_list_shows_the_score(world):
    w = world
    drive = _drive_row(w, required_skills=["Python"])
    assert _upload(w, w.s1_user, make_pdf(["Python"])).status_code == 200
    assert _apply(w, w.s1_user, drive).status_code == 201
    r = w.client.get("/applications/me", headers=_auth(w.s1_user))
    assert r.status_code == 200 and r.json()[0]["match_score"] == 100
