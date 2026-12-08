"""
Database-side helpers for the resume module: keep applications.match_score in
step with a student's resume and a drive's required skills.

The score itself is computed by the pure app.resume.parser.match_score().
Only applications that are still in play (applied, shortlisted, interview) are
recomputed: a selected or rejected application is a finished decision, and a
score that silently changes afterwards would not match what the company saw.
"""
from sqlalchemy.orm import Session, joinedload

from app.applications.status import ApplicationStatus
from app.models import Application, Drive, Student
from app.resume.parser import match_score

LIVE_STATUSES = (
    ApplicationStatus.applied,
    ApplicationStatus.shortlisted,
    ApplicationStatus.interview,
)


def stored_skills(student: Student) -> list[str] | None:
    """The student's parsed skill names, or None when no resume was uploaded.
    Tolerates a malformed skills_json instead of raising."""
    data = student.skills_json
    if not isinstance(data, dict):
        return None
    skills = data.get("skills")
    if not isinstance(skills, list):
        return None
    return [s for s in skills if isinstance(s, str)]


def score_for(student: Student, drive: Drive) -> int | None:
    return match_score(stored_skills(student), drive.required_skills)


def recompute_for_student(db: Session, student: Student) -> int:
    """Re-score every live application of one student. Caller commits.
    Returns how many applications were looked at."""
    rows = (
        db.query(Application)
        .options(joinedload(Application.drive))
        .filter(Application.student_id == student.id, Application.status.in_(LIVE_STATUSES))
        .all()
    )
    for row in rows:
        row.match_score = score_for(student, row.drive)
    return len(rows)


def recompute_for_drive(db: Session, drive: Drive) -> int:
    """Re-score every live application of one drive. Caller commits."""
    rows = (
        db.query(Application)
        .options(joinedload(Application.student))
        .filter(Application.drive_id == drive.id, Application.status.in_(LIVE_STATUSES))
        .all()
    )
    for row in rows:
        row.match_score = score_for(row.student, drive)
    return len(rows)
