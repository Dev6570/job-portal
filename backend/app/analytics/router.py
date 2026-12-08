import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analytics import rules
from app.analytics.schemas import (
    AssessmentStats,
    BranchRow,
    InstitutionSummaryOut,
    InstitutionTotals,
    InterviewStats,
    MatchStats,
    PipelineOut,
    StageCount,
)
from app.applications.status import ApplicationStatus
from app.assessments.rules import TAKEABLE_STATUSES
from app.auth.dependencies import require_role
from app.database import get_db
from app.models import (
    Application,
    Assessment,
    AssessmentResult,
    Company,
    Drive,
    DriveStatus,
    InterviewSlot,
    Student,
    User,
    UserRole,
    utcnow,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _viewable_drive_or_404(db: Session, user: User, drive_id: uuid.UUID) -> Drive:
    """A company sees only its own drives (someone else's looks like a missing
    one); an admin sees any."""
    drive = db.get(Drive, drive_id)
    if drive is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    if user.role == UserRole.company:
        company = user.company_profile
        if company is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Company profile not found")
        if drive.company_id != company.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    return drive


@router.get("/drive/{drive_id}/pipeline", response_model=PipelineOut)
def drive_pipeline(
    drive_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company, UserRole.admin)),
):
    """
    Where one drive's applicants stand right now, plus assessment, interview
    and resume-match numbers. Counts only: no names, emails or resume content.
    """
    drive = _viewable_drive_or_404(db, user, drive_id)

    raw = dict(
        db.query(Application.status, func.count(Application.id))
        .filter(Application.drive_id == drive.id)
        .group_by(Application.status)
        .all()
    )
    total = sum(raw.values())
    stages = [
        StageCount(status=s, count=c, percent_of_applicants=rules.percent_of(c, total))
        for s, c in rules.stage_counts(raw)
    ]

    # --- assessment ---
    assessment = db.query(Assessment).filter(Assessment.drive_id == drive.id).first()
    if assessment is None:
        assessment_stats = AssessmentStats(
            exists=False, question_count=None, awaiting=0, submitted=0, average_percent=None
        )
    else:
        results = (
            db.query(AssessmentResult.student_id, AssessmentResult.score, AssessmentResult.total_questions)
            .filter(AssessmentResult.assessment_id == assessment.id)
            .all()
        )
        done_ids = {r.student_id for r in results}
        takeable_ids = {
            row.student_id
            for row in db.query(Application.student_id)
            .filter(Application.drive_id == drive.id, Application.status.in_(TAKEABLE_STATUSES))
            .all()
        }
        assessment_stats = AssessmentStats(
            exists=True,
            question_count=len(assessment.questions_json),
            awaiting=len(takeable_ids - done_ids),
            submitted=len(results),
            average_percent=rules.average_percent([(r.score, r.total_questions) for r in results]),
        )

    # --- interviews ---
    slots_total, slots_booked = (
        db.query(
            func.count(InterviewSlot.id),
            func.count(case((InterviewSlot.application_id.is_not(None), 1))),
        )
        .filter(InterviewSlot.drive_id == drive.id)
        .one()
    )

    # --- resume match ---
    scores = [
        row.match_score
        for row in db.query(Application.match_score)
        .filter(Application.drive_id == drive.id, Application.match_score.is_not(None))
        .all()
    ]

    return PipelineOut(
        drive_id=drive.id,
        title=drive.title,
        status=drive.status,
        total_applicants=total,
        stages=stages,
        assessment=assessment_stats,
        interviews=InterviewStats(
            slots_total=slots_total, slots_booked=slots_booked, slots_open=slots_total - slots_booked
        ),
        match=MatchStats(scored_applicants=len(scores), average=rules.average(scores)),
    )


@router.get("/institution/summary", response_model=InstitutionSummaryOut)
def institution_summary(
    batch_year: int | None = Query(default=None, ge=2000, le=2100),
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.admin)),
):
    """
    Placement numbers for the whole institution (admin only), optionally for one
    batch year. "Placed" means the student has at least one selected application,
    counted once however many offers they hold. Deactivated and archived students
    are left out. Aggregate counts only.

    NOTE for anyone exposing this beyond admins: a branch with two students
    reveals each one's placement status. Hide small groups first.
    """
    student_filters = [User.is_active.is_(True), User.archived_at.is_(None)]
    if batch_year is not None:
        student_filters.append(Student.batch_year == batch_year)

    has_application = Student.id.in_(select(Application.student_id))
    is_placed = Student.id.in_(
        select(Application.student_id).where(Application.status == ApplicationStatus.selected)
    )

    raw_rows = (
        db.query(
            Student.branch,
            func.count(Student.id),
            func.count(case((has_application, 1))),
            func.count(case((is_placed, 1))),
        )
        .join(User, User.id == Student.user_id)
        .filter(*student_filters)
        .group_by(Student.branch)
        .all()
    )
    table = rules.branch_rows([(r[0], r[1], r[2], r[3]) for r in raw_rows])
    totals = rules.student_totals(table)

    applications, offers = (
        db.query(
            func.count(Application.id),
            func.count(case((Application.status == ApplicationStatus.selected, 1))),
        )
        .join(Student, Student.id == Application.student_id)
        .join(User, User.id == Student.user_id)
        .filter(*student_filters)
        .one()
    )

    companies_verified = db.query(func.count(Company.id)).filter(Company.is_verified.is_(True)).scalar()
    companies_pending = db.query(func.count(Company.id)).filter(Company.is_verified.is_(False)).scalar()
    drives_total = db.query(func.count(Drive.id)).scalar()
    drives_open = (
        db.query(func.count(Drive.id))
        .filter(Drive.status == DriveStatus.open, Drive.deadline > utcnow())
        .scalar()
    )

    return InstitutionSummaryOut(
        batch_year=batch_year,
        totals=InstitutionTotals(
            **totals,
            offers=offers,
            applications=applications,
            companies_verified=companies_verified,
            companies_pending=companies_pending,
            drives_total=drives_total,
            drives_open=drives_open,
        ),
        by_branch=[BranchRow(**row) for row in table],
    )
