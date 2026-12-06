import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.applications.status import ApplicationStatus
from app.database import Base
from app.roles import UserRole

__all__ = [
    "User", "Student", "Company", "AuditLog", "Drive",
    "DriveType", "DriveStatus", "Application", "ApplicationStatus",
    "InterviewSlot", "Notification", "Assessment", "AssessmentResult",
    "UserRole", "utcnow",
]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """
    Shared table - any change to this class goes through a PR the other
    three members glance at, per the team's models.py/schemas.py rule.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    # Set when an admin deactivates this user; cleared on reactivation.
    # Drives the 3-month student archival job - see app/jobs/archival.py.
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set by the archival job once a deactivated student has been inactive
    # for 90+ days. Archiving never deletes the row - it just hides the
    # user from the default admin Users list.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    student_profile: Mapped["Student | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    company_profile: Mapped["Company | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class Student(Base):
    __tablename__ = "students"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    branch: Mapped[str | None] = mapped_column(String(100))
    cgpa: Mapped[float | None] = mapped_column()
    backlogs: Mapped[int] = mapped_column(Integer, default=0)
    batch_year: Mapped[int | None] = mapped_column(Integer)
    # Owned by the resume parser (POST /students/me/resume); never writable through
    # PATCH /students/me. Shape: {"skills": [...canonical names...], "source": "pdf"|"docx",
    # "parsed_at": ISO-8601 UTC, "text_chars": int}. NULL = no resume uploaded.
    skills_json: Mapped[dict | None] = mapped_column(JSONB)

    user: Mapped["User"] = relationship(back_populates="student_profile")


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True, nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    website: Mapped[str | None] = mapped_column(String(255))
    # Admin must PATCH /admin/companies/{id}/verify before a company can post drives
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship(back_populates="company_profile")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(500), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DriveType(str, enum.Enum):
    job = "job"
    internship = "internship"


class DriveStatus(str, enum.Enum):
    open = "open"
    closed = "closed"


class Drive(Base):
    """
    A job/internship posting by a company (Member B's table; column names
    follow the build doc). Never hard-deleted: later tables (applications)
    will reference drives, so "deleting" a drive sets status = closed.
    """

    __tablename__ = "drives"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[DriveType] = mapped_column(Enum(DriveType), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # Free text on purpose ("12 LPA", "30000 / month") - no currency modelling.
    ctc_or_stipend: Mapped[str | None] = mapped_column(String(100))
    # {"branches": [...], "min_cgpa": 7.5, "max_backlogs": 0, "batch_years": [...]}
    # Validated by EligibilityRules on write; evaluated by app/drives/eligibility.py.
    eligibility_rules_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # Canonical skill names (app/resume/taxonomy.py) a company wants. Not an
    # eligibility gate: it only feeds applications.match_score.
    required_skills: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[DriveStatus] = mapped_column(Enum(DriveStatus), default=DriveStatus.open, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    company: Mapped["Company"] = relationship()


class Application(Base):
    """
    A student's application to a drive (Member C's table).

    One application per (drive, student), enforced by a DB unique constraint so
    two simultaneous requests cannot both succeed. Its leading column is
    drive_id, so it also serves as the index for "applicants of a drive".
    Status changes follow app/applications/status.py.
    """

    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("drive_id", "student_id", name="uq_applications_drive_student"),
        CheckConstraint(
            "match_score IS NULL OR (match_score >= 0 AND match_score <= 100)",
            name="ck_applications_match_score_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    drive_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drives.id"), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id"), index=True, nullable=False)
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus), default=ApplicationStatus.applied, nullable=False
    )
    # 0-100 resume/drive match. Stays NULL until the resume-parsing module fills it.
    match_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    drive: Mapped["Drive"] = relationship()
    student: Mapped["Student"] = relationship()


class InterviewSlot(Base):
    """
    One interview time window offered by a company for one of its drives
    (Member C). A slot holds one student: it is booked when application_id is
    set, and a student can only book it through an application that is at the
    "interview" stage.

    The unique constraint on application_id means one booking per application
    (Postgres allows many NULLs, so unbooked slots do not collide). Booking
    itself takes a row lock on the slot - see app/interviews/router.py.
    """

    __tablename__ = "interview_slots"
    __table_args__ = (
        UniqueConstraint("application_id", name="uq_interview_slots_application_id"),
        CheckConstraint("ends_at > starts_at", name="ck_interview_slots_end_after_start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    drive_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drives.id"), index=True, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    application_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("applications.id"), nullable=True)
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    drive: Mapped["Drive"] = relationship()
    application: Mapped["Application | None"] = relationship()


class Notification(Base):
    """An in-app message for one user (written by interview booking for now)."""

    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Assessment(Base):
    """
    An online multiple-choice test a company attaches to one of its drives
    (Member C). One assessment per drive (unique drive_id).

    questions_json is a list of {"question": str, "options": [str, ...],
    "correct_index": int}. correct_index must never be sent to a student: the
    student-facing schemas in app/assessments/schemas.py leave it out entirely.
    There is no time limit in v1, so there is no duration column.
    """

    __tablename__ = "assessments"
    __table_args__ = (UniqueConstraint("drive_id", name="uq_assessments_drive_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    drive_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drives.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    questions_json: Mapped[list] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    drive: Mapped["Drive"] = relationship()


class AssessmentResult(Base):
    """
    One student's single attempt at an assessment, scored on the server.
    The unique (assessment_id, student_id) constraint means two simultaneous
    submits cannot both be stored; its leading column also serves as the index
    for "results of an assessment". score = number of correct answers and
    total_questions is copied at submit time so the result stays meaningful.
    """

    __tablename__ = "assessment_results"
    __table_args__ = (
        UniqueConstraint("assessment_id", "student_id", name="uq_assessment_results_assessment_student"),
        CheckConstraint(
            "score >= 0 AND score <= total_questions",
            name="ck_assessment_results_score_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id"), index=True, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    assessment: Mapped["Assessment"] = relationship()
    student: Mapped["Student"] = relationship()
