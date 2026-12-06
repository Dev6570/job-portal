"""
API tests for /analytics against the real Postgres dev DB (same conventions as
the other *_api.py files: TestClient(app) without a `with` block, no anonymous
POST/PATCH/DELETE, every row removed by the `world` fixture in FK order).

The institution summary counts every student in the database, so these tests
isolate their own students with a made-up batch year (2093 / 2094) and filter on
it with ?batch_year=. Numbers that cannot be filtered (companies, drives) are
checked as a change from a baseline taken in the same test, never as absolutes.
"""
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
    Assessment,
    AssessmentResult,
    AuditLog,
    Company,
    Drive,
    DriveStatus,
    DriveType,
    InterviewSlot,
    Student,
    User,
    UserRole,
    utcnow,
)

BATCH = 2093
OTHER_BATCH = 2094
EMPTY_BATCH = 2092
S = ApplicationStatus


def _user(db, role, tag):
    user = User(
        email=f"test-analytics-{tag}-{uuid.uuid4().hex[:8]}@example.com",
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
    w = SimpleNamespace(db=db, client=TestClient(app), users=[], students=[], companies=[], tag=uuid.uuid4().hex[:6])
    w.admin = _user(db, UserRole.admin, "admin")
    w.users.append(w.admin)
    w.co_user, w.co = _company(w, "a")
    w.other_user, w.other_co = _company(w, "b")
    try:
        yield w
    finally:
        db.rollback()
        user_ids = [u.id for u in w.users]
        student_ids = [s.id for s in w.students]
        company_ids = [c.id for c in w.companies]
        drive_ids = [d.id for d in db.query(Drive.id).filter(Drive.company_id.in_(company_ids)).all()]
        assessment_ids = [a.id for a in db.query(Assessment.id).filter(Assessment.drive_id.in_(drive_ids)).all()]
        db.query(InterviewSlot).filter(InterviewSlot.drive_id.in_(drive_ids)).delete(synchronize_session=False)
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


def _company(w, tag, verified=True):
    user = _user(w.db, UserRole.company, tag)
    w.users.append(user)
    company = Company(user_id=user.id, company_name=f"Test Co {tag}", is_verified=verified)
    w.db.add(company)
    w.db.commit()
    w.db.refresh(company)
    w.companies.append(company)
    return user, company


def _student(w, name, branch="CSE", batch=BATCH):
    user = _user(w.db, UserRole.student, name)
    w.users.append(user)
    student = Student(user_id=user.id, full_name=f"Zed {name}", branch=branch, cgpa=8.0, backlogs=0, batch_year=batch)
    w.db.add(student)
    w.db.commit()
    w.db.refresh(student)
    w.students.append(student)
    return user, student


def _drive(w, company=None, status=DriveStatus.open, deadline_days=10, title="Backend Engineer"):
    drive = Drive(
        company_id=(company or w.co).id,
        title=title,
        type=DriveType.job,
        eligibility_rules_json={},
        deadline=utcnow() + timedelta(days=deadline_days),
        status=status,
    )
    w.db.add(drive)
    w.db.commit()
    w.db.refresh(drive)
    return drive


def _apply(w, drive, student, status=S.applied, match=None):
    row = Application(drive_id=drive.id, student_id=student.id, status=status, match_score=match)
    w.db.add(row)
    w.db.commit()
    w.db.refresh(row)
    return row


def _pipeline(w, user, drive_id):
    return w.client.get(f"/analytics/drive/{drive_id}/pipeline", headers=_auth(user))


def _summary(w, user=None, batch=BATCH):
    suffix = "" if batch is None else f"?batch_year={batch}"
    return w.client.get("/analytics/institution/summary" + suffix, headers=_auth(user or w.admin))


def _stage(data, status):
    return next(s for s in data["stages"] if s["status"] == status)


# ===================== drive pipeline =====================

def test_a_drive_with_no_applicants_is_all_zero_and_has_no_rates(world):
    w = world
    drive = _drive(w)
    r = _pipeline(w, w.co_user, drive.id)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["drive_id"] == str(drive.id) and d["title"] == "Backend Engineer" and d["status"] == "open"
    assert d["total_applicants"] == 0
    assert [s["status"] for s in d["stages"]] == ["applied", "shortlisted", "interview", "selected", "rejected"]
    assert all(s["count"] == 0 and s["percent_of_applicants"] is None for s in d["stages"])
    assert d["assessment"] == {"exists": False, "question_count": None, "awaiting": 0, "submitted": 0, "average_percent": None}
    assert d["interviews"] == {"slots_total": 0, "slots_booked": 0, "slots_open": 0}
    assert d["match"] == {"scored_applicants": 0, "average": None}


def test_stage_counts_and_percentages(world):
    w = world
    drive = _drive(w)
    plan = [S.applied, S.applied, S.shortlisted, S.interview, S.selected, S.rejected]
    for i, status in enumerate(plan):
        _apply(w, drive, _student(w, f"p{i}")[1], status)
    d = _pipeline(w, w.co_user, drive.id).json()
    assert d["total_applicants"] == 6
    assert [s["count"] for s in d["stages"]] == [2, 1, 1, 1, 1]
    assert [s["percent_of_applicants"] for s in d["stages"]] == [33, 17, 17, 17, 17]


def test_only_this_drives_applicants_are_counted(world):
    w = world
    mine, other = _drive(w), _drive(w, title="Other drive")
    _apply(w, mine, _student(w, "m1")[1], S.shortlisted)
    _apply(w, other, _student(w, "o1")[1], S.selected)
    _apply(w, other, _student(w, "o2")[1], S.selected)
    d = _pipeline(w, w.co_user, mine.id).json()
    assert d["total_applicants"] == 1 and _stage(d, "selected")["count"] == 0


def test_assessment_numbers(world):
    w = world
    drive = _drive(w)
    assessment = Assessment(
        drive_id=drive.id,
        title="Round 1",
        questions_json=[{"question": f"Q{i}", "options": ["a", "b"], "correct_index": 0} for i in range(3)],
    )
    w.db.add(assessment)
    w.db.commit()
    s1, s2, s3, s4 = (_student(w, f"a{i}")[1] for i in range(4))
    _apply(w, drive, s1, S.shortlisted)  # took it: 2/3
    _apply(w, drive, s2, S.interview)  # can take it, has not
    _apply(w, drive, s3, S.applied)  # not yet shortlisted: not "awaiting"
    _apply(w, drive, s4, S.selected)  # took it earlier: 3/3, no longer takeable
    w.db.add_all([
        AssessmentResult(assessment_id=assessment.id, student_id=s1.id, score=2, total_questions=3),
        AssessmentResult(assessment_id=assessment.id, student_id=s4.id, score=3, total_questions=3),
    ])
    w.db.commit()
    d = _pipeline(w, w.co_user, drive.id).json()
    # mean of 66.7% and 100% = 83.3% -> 83
    assert d["assessment"] == {"exists": True, "question_count": 3, "awaiting": 1, "submitted": 2, "average_percent": 83}


def test_someone_who_took_it_is_not_still_awaiting(world):
    w = world
    drive = _drive(w)
    assessment = Assessment(drive_id=drive.id, title="T", questions_json=[{"question": "Q", "options": ["a", "b"], "correct_index": 0}])
    w.db.add(assessment)
    w.db.commit()
    s1 = _student(w, "done")[1]
    _apply(w, drive, s1, S.shortlisted)
    w.db.add(AssessmentResult(assessment_id=assessment.id, student_id=s1.id, score=1, total_questions=1))
    w.db.commit()
    d = _pipeline(w, w.co_user, drive.id).json()
    assert d["assessment"]["awaiting"] == 0 and d["assessment"]["submitted"] == 1


def test_interview_slot_numbers(world):
    w = world
    drive = _drive(w)
    app_row = _apply(w, drive, _student(w, "i1")[1], S.interview)
    start = utcnow() + timedelta(days=2)
    w.db.add_all([
        InterviewSlot(drive_id=drive.id, starts_at=start, ends_at=start + timedelta(minutes=30), application_id=app_row.id, booked_at=utcnow()),
        InterviewSlot(drive_id=drive.id, starts_at=start + timedelta(hours=1), ends_at=start + timedelta(hours=1, minutes=30)),
        InterviewSlot(drive_id=drive.id, starts_at=start + timedelta(hours=2), ends_at=start + timedelta(hours=2, minutes=30)),
    ])
    w.db.commit()
    d = _pipeline(w, w.co_user, drive.id).json()
    assert d["interviews"] == {"slots_total": 3, "slots_booked": 1, "slots_open": 2}


def test_match_score_numbers_ignore_applicants_without_a_score(world):
    w = world
    drive = _drive(w)
    _apply(w, drive, _student(w, "m1")[1], match=50)
    _apply(w, drive, _student(w, "m2")[1], match=75)
    _apply(w, drive, _student(w, "m3")[1], match=None)
    d = _pipeline(w, w.co_user, drive.id).json()
    assert d["total_applicants"] == 3
    assert d["match"] == {"scored_applicants": 2, "average": 63}  # 62.5 rounds up


def test_a_score_of_zero_counts_as_a_score(world):
    w = world
    drive = _drive(w)
    _apply(w, drive, _student(w, "z1")[1], match=0)
    d = _pipeline(w, w.co_user, drive.id).json()
    assert d["match"] == {"scored_applicants": 1, "average": 0}


# ---------- who may look ----------

def test_company_cannot_see_another_companys_drive_but_admin_can(world):
    w = world
    theirs = _drive(w, company=w.other_co)
    assert _pipeline(w, w.co_user, theirs.id).status_code == 404
    assert _pipeline(w, w.admin, theirs.id).status_code == 200
    assert _pipeline(w, w.other_user, theirs.id).status_code == 200


def test_unknown_drive_is_a_404_for_everyone_allowed(world):
    w = world
    missing = uuid.uuid4()
    assert _pipeline(w, w.co_user, missing).status_code == 404
    assert _pipeline(w, w.admin, missing).status_code == 404


def test_students_cannot_open_the_pipeline(world):
    w = world
    drive = _drive(w)
    student_user, _ = _student(w, "nosy")
    assert _pipeline(w, student_user, drive.id).status_code == 403


def test_analytics_need_a_login(world):
    w = world
    drive = _drive(w)
    # GET only: anonymous writes would leave an audit row the fixture cannot clean up.
    assert w.client.get(f"/analytics/drive/{drive.id}/pipeline").status_code == 401
    assert w.client.get("/analytics/institution/summary").status_code == 401


def test_pipeline_contains_counts_only_never_people(world):
    w = world
    drive = _drive(w)
    user, student = _student(w, "private")
    _apply(w, drive, student, S.shortlisted, match=80)
    r = _pipeline(w, w.co_user, drive.id)
    assert r.status_code == 200
    assert user.email not in r.text and student.full_name not in r.text and "Zed" not in r.text
    assert "email" not in r.text and "full_name" not in r.text and "skills" not in r.text


# ===================== institution summary =====================

def _seed_placements(w):
    """6 students in BATCH: CSE x3, ECE x2, no branch x1. Returns nothing; see numbers below."""
    x = w.tag
    cse, ece = f"ZT-{x}-CSE", f"ZT-{x}-ECE"
    drive_a, drive_b = _drive(w, title="A"), _drive(w, title="B")
    c1, c2, c3 = (_student(w, f"c{i}", branch=cse)[1] for i in range(3))
    e1, e2 = (_student(w, f"e{i}", branch=ece)[1] for i in range(2))
    n1 = _student(w, "n1", branch=None)[1]
    _apply(w, drive_a, c1, S.selected)  # placed
    _apply(w, drive_a, c2, S.selected)  # placed, with two offers
    _apply(w, drive_b, c2, S.selected)
    _apply(w, drive_a, c3, S.applied)  # applied, not placed
    _apply(w, drive_a, e1, S.rejected)  # applied, not placed
    _apply(w, drive_a, n1, S.shortlisted)
    return cse, ece


def test_placement_numbers_for_a_batch(world):
    w = world
    cse, ece = _seed_placements(w)
    r = _summary(w)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["batch_year"] == BATCH
    t = d["totals"]
    assert (t["students"], t["with_application"], t["placed"], t["placement_rate"]) == (6, 5, 2, 33)
    assert t["offers"] == 3  # c2 holds two
    assert t["applications"] == 6
    assert d["by_branch"] == [
        {"branch": cse, "students": 3, "with_application": 3, "placed": 2, "placement_rate": 67},
        {"branch": ece, "students": 2, "with_application": 1, "placed": 0, "placement_rate": 0},
        {"branch": "Not set", "students": 1, "with_application": 1, "placed": 0, "placement_rate": 0},
    ]


def test_a_student_with_two_offers_is_placed_once(world):
    w = world
    _seed_placements(w)
    t = _summary(w).json()["totals"]
    assert t["placed"] == 2 and t["offers"] == 3


def test_totals_are_consistent_with_the_branch_table(world):
    w = world
    _seed_placements(w)
    d = _summary(w).json()
    rows = d["by_branch"]
    assert d["totals"]["students"] == sum(r["students"] for r in rows)
    assert d["totals"]["placed"] == sum(r["placed"] for r in rows)
    assert d["totals"]["placed"] <= d["totals"]["with_application"] <= d["totals"]["students"]


def test_batch_filter_keeps_other_batches_out(world):
    w = world
    cse, _ = _seed_placements(w)
    other = _student(w, "later", branch=cse, batch=OTHER_BATCH)[1]
    _apply(w, _drive(w, title="C"), other, S.selected)
    assert _summary(w, batch=BATCH).json()["totals"]["students"] == 6
    d2 = _summary(w, batch=OTHER_BATCH).json()
    assert d2["totals"]["students"] == 1 and d2["totals"]["placed"] == 1 and d2["totals"]["placement_rate"] == 100
    assert [r["branch"] for r in d2["by_branch"]] == [cse]


def test_without_a_batch_filter_everyone_is_included(world):
    w = world
    _seed_placements(w)
    d = _summary(w, batch=None).json()
    assert d["batch_year"] is None
    assert d["totals"]["students"] >= 6 and d["totals"]["placed"] >= 2


def test_a_batch_with_no_students_has_no_rate_and_no_rows(world):
    w = world
    d = _summary(w, batch=EMPTY_BATCH).json()
    assert d["totals"]["students"] == 0 and d["totals"]["placed"] == 0
    assert d["totals"]["placement_rate"] is None
    assert d["totals"]["applications"] == 0 and d["totals"]["offers"] == 0
    assert d["by_branch"] == []


def test_deactivated_and_archived_students_are_left_out(world):
    w = world
    _seed_placements(w)
    leaver_user, leaver = _student(w, "gone", branch="ZT-gone")
    _apply(w, _drive(w, title="D"), leaver, S.selected)
    assert _summary(w).json()["totals"]["students"] == 7

    leaver_user.is_active = False
    w.db.commit()
    d = _summary(w).json()
    assert d["totals"]["students"] == 6 and d["totals"]["placed"] == 2
    assert "ZT-gone" not in [r["branch"] for r in d["by_branch"]]

    leaver_user.is_active = True
    leaver_user.archived_at = utcnow()
    w.db.commit()
    assert _summary(w).json()["totals"]["students"] == 6


def test_company_and_drive_counts_change_by_the_right_amounts(world):
    w = world
    before = _summary(w, batch=EMPTY_BATCH).json()["totals"]
    _company(w, "pending", verified=False)
    _drive(w, title="open one")  # open, future deadline
    _drive(w, status=DriveStatus.closed, title="closed one")
    _drive(w, deadline_days=-1, title="lapsed one")  # still 'open' in the DB, but past its deadline
    after = _summary(w, batch=EMPTY_BATCH).json()["totals"]
    assert after["companies_pending"] == before["companies_pending"] + 1
    assert after["companies_verified"] == before["companies_verified"]
    assert after["drives_total"] == before["drives_total"] + 3
    assert after["drives_open"] == before["drives_open"] + 1


def test_only_admins_can_see_the_institution_summary(world):
    w = world
    student_user, _ = _student(w, "curious")
    assert _summary(w, user=w.co_user).status_code == 403
    assert _summary(w, user=student_user).status_code == 403
    assert _summary(w, user=w.admin).status_code == 200


@pytest.mark.parametrize("bad", ["1999", "2101", "abc", "-5", "20x6"])
def test_bad_batch_year_is_a_422(world, bad):
    w = world
    r = w.client.get(f"/analytics/institution/summary?batch_year={bad}", headers=_auth(w.admin))
    assert r.status_code == 422


def test_institution_summary_contains_counts_only_never_people(world):
    w = world
    _seed_placements(w)
    r = _summary(w)
    assert "@example.com" not in r.text and "Zed" not in r.text
    assert "email" not in r.text and "full_name" not in r.text and "user_id" not in r.text
