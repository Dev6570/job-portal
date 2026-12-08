"""
API tests for /assessments against the real Postgres dev DB (same style as
test_interviews_api.py). TestClient(app) is used WITHOUT a `with` block so the
archival scheduler never starts. No anonymous POST/PATCH/DELETE calls: the
audit middleware would write a user_id NULL row these fixtures cannot clean up.

Every row these tests create is removed by the `world` fixture, in FK order:
assessment_results -> assessments -> applications -> drives -> audit_logs ->
students/companies -> users.
"""
import json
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
    Assessment,
    AssessmentResult,
    AuditLog,
    Company,
    Drive,
    DriveType,
    Student,
    User,
    UserRole,
    utcnow,
)


def _user(db, role, tag):
    user = User(
        email=f"test-asmt-{tag}-{uuid.uuid4().hex[:8]}@example.com",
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
        assessment_ids = [a.id for a in db.query(Assessment.id).filter(Assessment.drive_id.in_(drive_ids)).all()]
        db.query(AssessmentResult).filter(
            AssessmentResult.assessment_id.in_(assessment_ids) | AssessmentResult.student_id.in_(student_ids)
        ).delete(synchronize_session=False)
        db.query(Assessment).filter(Assessment.drive_id.in_(drive_ids)).delete(synchronize_session=False)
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


def _drive(w, company=None, title="Backend Engineer"):
    drive = Drive(
        company_id=(company or w.co).id,
        title=title,
        type=DriveType.job,
        eligibility_rules_json={},
        deadline=utcnow() + timedelta(days=10),
    )
    w.db.add(drive)
    w.db.commit()
    w.db.refresh(drive)
    return drive


def _application(w, drive, student, status=ApplicationStatus.shortlisted):
    row = Application(drive_id=drive.id, student_id=student.id, status=status)
    w.db.add(row)
    w.db.commit()
    w.db.refresh(row)
    return row


# Three questions; the correct options are 1, 0 and 2 (deliberately not all the
# same, and one is index 0 to catch falsy-zero bugs).
QUESTIONS = [
    {"question": "2 + 2 = ?", "options": ["3", "4", "5"], "correct_index": 1},
    {"question": "Capital of France?", "options": ["Paris", "Rome", "Oslo"], "correct_index": 0},
    {"question": "Which is a prime?", "options": ["4", "6", "7", "8"], "correct_index": 2},
]


def _body(drive, **over):
    body = {"drive_id": str(drive.id), "title": "Round 1 test", "questions": [dict(q) for q in QUESTIONS]}
    body.update(over)
    return body


def _create(w, user, body):
    return w.client.post("/assessments", json=body, headers=_auth(user))


def _db_assessment(w, drive):
    """Insert an assessment straight into the DB (the shortcut for student tests)."""
    row = Assessment(drive_id=drive.id, title="Round 1 test", questions_json=[dict(q) for q in QUESTIONS])
    w.db.add(row)
    w.db.commit()
    w.db.refresh(row)
    return row


def _submit(w, user, assessment_id, answers, client=None):
    return (client or w.client).post(
        f"/assessments/{assessment_id}/submit", json={"answers": answers}, headers=_auth(user)
    )


def _results_in_db(w, assessment_id):
    w.db.expire_all()
    return w.db.query(AssessmentResult).filter(AssessmentResult.assessment_id == assessment_id).all()


# ---------- creating ----------

def test_company_can_create_an_assessment_for_its_own_drive(world):
    w = world
    drive = _drive(w)
    r = _create(w, w.co_user, _body(drive))
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["drive_id"] == str(drive.id)
    assert data["question_count"] == 3
    # The company's own view carries the answer key.
    assert [q["correct_index"] for q in data["questions"]] == [1, 0, 2]


def test_title_is_trimmed(world):
    w = world
    drive = _drive(w)
    r = _create(w, w.co_user, _body(drive, title="  Round 1  "))
    assert r.status_code == 201, r.text
    assert r.json()["title"] == "Round 1"


def test_company_cannot_create_for_another_companys_drive(world):
    w = world
    other_drive = _drive(w, company=w.other_co)
    r = _create(w, w.co_user, _body(other_drive))
    assert r.status_code == 404
    assert w.db.query(Assessment).filter(Assessment.drive_id == other_drive.id).count() == 0


def test_unknown_drive_is_a_404(world):
    w = world
    r = _create(w, w.co_user, {"drive_id": str(uuid.uuid4()), "title": "T", "questions": QUESTIONS})
    assert r.status_code == 404


def test_students_and_admins_cannot_create(world):
    w = world
    drive = _drive(w)
    assert _create(w, w.s1_user, _body(drive)).status_code == 403
    assert _create(w, w.admin, _body(drive)).status_code == 403
    assert w.db.query(Assessment).filter(Assessment.drive_id == drive.id).count() == 0


def test_second_assessment_for_the_same_drive_is_a_409(world):
    w = world
    drive = _drive(w)
    assert _create(w, w.co_user, _body(drive)).status_code == 201
    r = _create(w, w.co_user, _body(drive, title="Another"))
    assert r.status_code == 409
    assert w.db.query(Assessment).filter(Assessment.drive_id == drive.id).count() == 1


@pytest.mark.parametrize(
    "bad_questions",
    [
        [],  # no questions
        [{"question": "Q?", "options": ["only one"], "correct_index": 0}],  # one option
        [{"question": "Q?", "options": ["a", "b"], "correct_index": 2}],  # index past the end
        [{"question": "Q?", "options": ["a", "b"], "correct_index": -1}],  # negative index
        [{"question": "Q?", "options": ["a", "b"], "correct_index": True}],  # bool is not an index
        [{"question": "Q?", "options": ["a", "b"], "correct_index": "1"}],  # string is not an index
        [{"question": "   ", "options": ["a", "b"], "correct_index": 0}],  # blank question
        [{"question": "Q?", "options": ["Yes", "yes"], "correct_index": 0}],  # duplicate options
        [{"question": "Q?", "options": ["a", ""], "correct_index": 0}],  # blank option
        [{"question": "Q?", "options": ["a", "b"]}],  # no correct_index
        [{"question": "Q?", "options": ["a", "b"], "correct_index": 0, "points": 99}],  # unknown key
    ],
)
def test_bad_questions_are_a_422_and_nothing_is_saved(world, bad_questions):
    w = world
    drive = _drive(w)
    r = _create(w, w.co_user, _body(drive, questions=bad_questions))
    assert r.status_code == 422, r.text
    assert w.db.query(Assessment).filter(Assessment.drive_id == drive.id).count() == 0


def test_too_many_questions_is_a_422(world):
    w = world
    drive = _drive(w)
    many = [{"question": f"Q{i}?", "options": ["a", "b"], "correct_index": 0} for i in range(51)]
    assert _create(w, w.co_user, _body(drive, questions=many)).status_code == 422


def test_blank_title_and_unknown_top_level_key_are_422(world):
    w = world
    drive = _drive(w)
    assert _create(w, w.co_user, _body(drive, title="   ")).status_code == 422
    assert _create(w, w.co_user, _body(drive, duration_minutes=30)).status_code == 422


# ---------- the company's own view ----------

def test_company_can_read_its_drive_assessment(world):
    w = world
    drive = _drive(w)
    _db_assessment(w, drive)
    r = w.client.get(f"/assessments/drive/{drive.id}", headers=_auth(w.co_user))
    assert r.status_code == 200
    assert [q["correct_index"] for q in r.json()["questions"]] == [1, 0, 2]


def test_drive_without_an_assessment_is_a_404(world):
    w = world
    drive = _drive(w)
    r = w.client.get(f"/assessments/drive/{drive.id}", headers=_auth(w.co_user))
    assert r.status_code == 404


def test_another_company_cannot_read_it_and_admin_can(world):
    w = world
    drive = _drive(w)
    _db_assessment(w, drive)
    assert w.client.get(f"/assessments/drive/{drive.id}", headers=_auth(w.other_co_user)).status_code == 404
    assert w.client.get(f"/assessments/drive/{drive.id}", headers=_auth(w.admin)).status_code == 200


def test_student_cannot_use_the_company_endpoints(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    assert w.client.get(f"/assessments/drive/{drive.id}", headers=_auth(w.s1_user)).status_code == 403
    assert w.client.get(f"/assessments/{row.id}/results", headers=_auth(w.s1_user)).status_code == 403


def test_endpoints_need_a_login(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    # GET only: anonymous writes would leave an audit row the fixture cannot clean up.
    assert w.client.get("/assessments/me").status_code == 401
    assert w.client.get(f"/assessments/{row.id}").status_code == 401
    assert w.client.get(f"/assessments/drive/{drive.id}").status_code == 401
    assert w.client.get(f"/assessments/{row.id}/results").status_code == 401


# ---------- the student takes it: no answer key, ever ----------

def test_shortlisted_student_gets_questions_without_answers(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1, ApplicationStatus.shortlisted)
    r = w.client.get(f"/assessments/{row.id}", headers=_auth(w.s1_user))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["question_count"] == 3
    assert data["questions"][0] == {"question": "2 + 2 = ?", "options": ["3", "4", "5"]}
    # The raw JSON text must not contain the key at all, at any depth.
    assert "correct_index" not in r.text
    assert "correct" not in json.dumps(data).lower()


def test_interview_stage_student_can_take_it_too(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1, ApplicationStatus.interview)
    assert w.client.get(f"/assessments/{row.id}", headers=_auth(w.s1_user)).status_code == 200


@pytest.mark.parametrize("stage", [ApplicationStatus.applied, ApplicationStatus.rejected, ApplicationStatus.selected])
def test_other_stages_are_a_403_with_no_questions(world, stage):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1, stage)
    r = w.client.get(f"/assessments/{row.id}", headers=_auth(w.s1_user))
    assert r.status_code == 403
    assert "options" not in r.text and "correct_index" not in r.text


def test_student_without_an_application_gets_a_404(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    assert w.client.get(f"/assessments/{row.id}", headers=_auth(w.s1_user)).status_code == 404
    assert _submit(w, w.s1_user, row.id, [1, 0, 2]).status_code == 404
    assert _results_in_db(w, row.id) == []


def test_application_to_a_different_drive_does_not_unlock_it(world):
    w = world
    drive = _drive(w)
    other_drive = _drive(w, company=w.other_co, title="Other")
    row = _db_assessment(w, drive)
    _application(w, other_drive, w.s1, ApplicationStatus.shortlisted)
    assert w.client.get(f"/assessments/{row.id}", headers=_auth(w.s1_user)).status_code == 404
    assert _submit(w, w.s1_user, row.id, [1, 0, 2]).status_code == 404


def test_unknown_assessment_is_a_404(world):
    w = world
    assert w.client.get(f"/assessments/{uuid.uuid4()}", headers=_auth(w.s1_user)).status_code == 404
    assert _submit(w, w.s1_user, uuid.uuid4(), [0]).status_code == 404


def test_company_cannot_open_the_student_endpoints(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    assert w.client.get(f"/assessments/{row.id}", headers=_auth(w.co_user)).status_code == 403
    assert _submit(w, w.co_user, row.id, [1, 0, 2]).status_code == 403


# ---------- submitting and scoring ----------

def test_all_correct_scores_full_marks(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    r = _submit(w, w.s1_user, row.id, [1, 0, 2])
    assert r.status_code == 201, r.text
    data = r.json()
    assert (data["score"], data["total_questions"], data["percent"]) == (3, 3, 100)
    stored = _results_in_db(w, row.id)
    assert len(stored) == 1 and stored[0].score == 3 and stored[0].student_id == w.s1.id


def test_all_wrong_scores_zero(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    r = _submit(w, w.s1_user, row.id, [0, 1, 0])
    assert r.status_code == 201
    assert (r.json()["score"], r.json()["percent"]) == (0, 0)


def test_mixed_and_skipped_answers_are_scored_correctly(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    # Q1 right, Q2 skipped, Q3 wrong.
    r = _submit(w, w.s1_user, row.id, [1, None, 0])
    assert r.status_code == 201
    assert (r.json()["score"], r.json()["percent"]) == (1, 33)


def test_choosing_option_zero_counts_as_an_answer(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    # Only Q2 (correct index 0) is answered, and it is right.
    r = _submit(w, w.s1_user, row.id, [None, 0, None])
    assert r.status_code == 201
    assert r.json()["score"] == 1


def test_submit_response_never_reveals_the_answer_key(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    r = _submit(w, w.s1_user, row.id, [0, 0, 0])
    assert r.status_code == 201
    assert set(r.json().keys()) == {"score", "total_questions", "percent", "submitted_at"}
    assert "correct" not in r.text


@pytest.mark.parametrize(
    "answers",
    [
        [1, 0],  # too few
        [1, 0, 2, 1],  # too many
        [],  # empty
    ],
)
def test_wrong_number_of_answers_is_a_422_and_nothing_is_stored(world, answers):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    assert _submit(w, w.s1_user, row.id, answers).status_code == 422
    assert _results_in_db(w, row.id) == []


@pytest.mark.parametrize("answers", [[3, 0, 2], [1, -1, 2], [1, 0, 4]])
def test_answer_outside_the_options_is_a_422(world, answers):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    assert _submit(w, w.s1_user, row.id, answers).status_code == 422
    assert _results_in_db(w, row.id) == []


@pytest.mark.parametrize("answers", [[True, 0, 2], ["1", 0, 2], [1.5, 0, 2]])
def test_non_integer_answers_are_a_422(world, answers):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    assert _submit(w, w.s1_user, row.id, answers).status_code == 422
    assert _results_in_db(w, row.id) == []


def test_student_cannot_set_their_own_score(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    r = w.client.post(
        f"/assessments/{row.id}/submit",
        json={"answers": [0, 1, 0], "score": 3, "total_questions": 3},
        headers=_auth(w.s1_user),
    )
    assert r.status_code == 422
    assert _results_in_db(w, row.id) == []


def test_second_submit_is_a_409_and_keeps_the_first_score(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    assert _submit(w, w.s1_user, row.id, [0, 1, 0]).status_code == 201  # score 0
    r = _submit(w, w.s1_user, row.id, [1, 0, 2])  # would be 3
    assert r.status_code == 409
    stored = _results_in_db(w, row.id)
    assert len(stored) == 1 and stored[0].score == 0


def test_questions_are_not_shown_again_after_submitting(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    assert _submit(w, w.s1_user, row.id, [1, 0, 2]).status_code == 201
    r = w.client.get(f"/assessments/{row.id}", headers=_auth(w.s1_user))
    assert r.status_code == 409
    assert "options" not in r.text


@pytest.mark.parametrize("stage", [ApplicationStatus.applied, ApplicationStatus.rejected, ApplicationStatus.selected])
def test_cannot_submit_at_a_stage_that_may_not_take_it(world, stage):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1, stage)
    assert _submit(w, w.s1_user, row.id, [1, 0, 2]).status_code == 403
    assert _results_in_db(w, row.id) == []


def test_two_students_each_get_their_own_attempt(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    _application(w, drive, w.s2)
    assert _submit(w, w.s1_user, row.id, [1, 0, 2]).json()["score"] == 3
    assert _submit(w, w.s2_user, row.id, [0, 0, 0]).json()["score"] == 1
    assert len(_results_in_db(w, row.id)) == 2


def test_simultaneous_double_submit_stores_exactly_one_result(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)

    def go(_):
        # own client per thread; each request gets its own DB session
        return _submit(w, w.s1_user, row.id, [1, 0, 2], client=TestClient(app)).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(go, [0, 1]))

    assert sorted(codes) == [201, 409], codes
    assert len(_results_in_db(w, row.id)) == 1


# ---------- the student's list ----------

def test_my_list_shows_takeable_and_finished_assessments(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    app_row = _application(w, drive, w.s1, ApplicationStatus.shortlisted)

    r = w.client.get("/assessments/me", headers=_auth(w.s1_user))
    assert r.status_code == 200, r.text
    items = r.json()
    assert len(items) == 1
    assert items[0]["assessment_id"] == str(row.id)
    assert items[0]["application_id"] == str(app_row.id)
    assert items[0]["can_take"] is True and items[0]["result"] is None
    assert "correct_index" not in r.text

    assert _submit(w, w.s1_user, row.id, [1, 0, 2]).status_code == 201
    items = w.client.get("/assessments/me", headers=_auth(w.s1_user)).json()
    assert items[0]["can_take"] is False
    assert items[0]["result"]["score"] == 3


def test_my_list_hides_applied_stage_and_drives_without_assessments(world):
    w = world
    with_test = _drive(w, title="Has test")
    without_test = _drive(w, title="No test")
    _db_assessment(w, with_test)
    _application(w, with_test, w.s1, ApplicationStatus.applied)
    _application(w, without_test, w.s1, ApplicationStatus.shortlisted)
    assert w.client.get("/assessments/me", headers=_auth(w.s1_user)).json() == []


def test_finished_result_stays_visible_after_rejection_but_untaken_test_disappears(world):
    w = world
    done_drive = _drive(w, title="Done")
    missed_drive = _drive(w, title="Missed")
    done = _db_assessment(w, done_drive)
    _db_assessment(w, missed_drive)
    done_app = _application(w, done_drive, w.s1, ApplicationStatus.shortlisted)
    missed_app = _application(w, missed_drive, w.s1, ApplicationStatus.shortlisted)
    assert _submit(w, w.s1_user, done.id, [1, 0, 2]).status_code == 201

    done_app.status = ApplicationStatus.rejected
    missed_app.status = ApplicationStatus.rejected
    w.db.commit()

    items = w.client.get("/assessments/me", headers=_auth(w.s1_user)).json()
    assert [i["drive"]["title"] for i in items] == ["Done"]
    assert items[0]["result"]["score"] == 3


def test_my_list_only_contains_my_own_applications(world):
    w = world
    drive = _drive(w)
    _db_assessment(w, drive)
    _application(w, drive, w.s2, ApplicationStatus.shortlisted)
    assert w.client.get("/assessments/me", headers=_auth(w.s1_user)).json() == []


def test_my_list_is_student_only(world):
    w = world
    assert w.client.get("/assessments/me", headers=_auth(w.co_user)).status_code == 403
    assert w.client.get("/assessments/me", headers=_auth(w.admin)).status_code == 403


# ---------- the company reads results ----------

def test_company_sees_results_best_first_without_emails(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    _application(w, drive, w.s1)
    _application(w, drive, w.s2)
    assert _submit(w, w.s1_user, row.id, [1, None, None]).status_code == 201  # 1/3
    assert _submit(w, w.s2_user, row.id, [1, 0, 2]).status_code == 201  # 3/3

    r = w.client.get(f"/assessments/{row.id}/results", headers=_auth(w.co_user))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["question_count"] == 3
    assert [x["score"] for x in data["results"]] == [3, 1]
    assert [x["student"]["full_name"] for x in data["results"]] == ["Test Student two", "Test Student one"]
    assert [x["percent"] for x in data["results"]] == [100, 33]
    assert "email" not in r.text and "@example.com" not in r.text


def test_results_with_no_submissions_is_an_empty_list(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    r = w.client.get(f"/assessments/{row.id}/results", headers=_auth(w.co_user))
    assert r.status_code == 200
    assert r.json()["results"] == []


def test_another_company_cannot_read_results_but_admin_can(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    assert w.client.get(f"/assessments/{row.id}/results", headers=_auth(w.other_co_user)).status_code == 404
    assert w.client.get(f"/assessments/{row.id}/results", headers=_auth(w.admin)).status_code == 200


def test_results_of_an_unknown_assessment_is_a_404(world):
    w = world
    assert w.client.get(f"/assessments/{uuid.uuid4()}/results", headers=_auth(w.co_user)).status_code == 404


# ---------- database backstops (what the constraints themselves enforce) ----------

def test_db_refuses_a_second_result_for_the_same_student(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    w.db.add(AssessmentResult(assessment_id=row.id, student_id=w.s1.id, score=1, total_questions=3))
    w.db.commit()
    w.db.add(AssessmentResult(assessment_id=row.id, student_id=w.s1.id, score=2, total_questions=3))
    with pytest.raises(IntegrityError):
        w.db.commit()
    w.db.rollback()


def test_db_refuses_a_score_above_the_total_or_below_zero(world):
    w = world
    drive = _drive(w)
    row = _db_assessment(w, drive)
    w.db.add(AssessmentResult(assessment_id=row.id, student_id=w.s1.id, score=4, total_questions=3))
    with pytest.raises(IntegrityError):
        w.db.commit()
    w.db.rollback()
    w.db.add(AssessmentResult(assessment_id=row.id, student_id=w.s1.id, score=-1, total_questions=3))
    with pytest.raises(IntegrityError):
        w.db.commit()
    w.db.rollback()


def test_db_refuses_two_assessments_for_one_drive(world):
    w = world
    drive = _drive(w)
    _db_assessment(w, drive)
    w.db.add(Assessment(drive_id=drive.id, title="Dup", questions_json=[dict(q) for q in QUESTIONS]))
    with pytest.raises(IntegrityError):
        w.db.commit()
    w.db.rollback()
