import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.applications.schemas import (
    ApplicantOut,
    ApplicationCreate,
    ApplicationStatusUpdate,
    CompanyApplicationOut,
    DriveSummary,
    StudentApplicationOut,
)
from app.applications.status import allowed_next, can_transition
from app.auth.dependencies import require_role
from app.database import get_db
from app.drives.eligibility import is_eligible
from app.models import Application, Drive, DriveStatus, User, UserRole, utcnow
from app.resume.service import score_for

router = APIRouter(prefix="/applications", tags=["applications"])


def _drive_accepts_applications(drive: Drive) -> bool:
    return drive.status == DriveStatus.open and drive.deadline > utcnow()


def _student_out(app_row: Application) -> StudentApplicationOut:
    drive = app_row.drive
    return StudentApplicationOut(
        id=app_row.id,
        status=app_row.status,
        match_score=app_row.match_score,
        applied_at=app_row.applied_at,
        updated_at=app_row.updated_at,
        drive=DriveSummary(
            id=drive.id,
            title=drive.title,
            type=drive.type,
            company_name=drive.company.company_name,
            ctc_or_stipend=drive.ctc_or_stipend,
            deadline=drive.deadline,
            status=drive.status,
        ),
    )


def _company_out(app_row: Application) -> CompanyApplicationOut:
    student = app_row.student
    return CompanyApplicationOut(
        id=app_row.id,
        drive_id=app_row.drive_id,
        status=app_row.status,
        match_score=app_row.match_score,
        applied_at=app_row.applied_at,
        updated_at=app_row.updated_at,
        student=ApplicantOut(
            student_id=student.id,
            full_name=student.full_name,
            branch=student.branch,
            cgpa=student.cgpa,
            backlogs=student.backlogs,
            batch_year=student.batch_year,
        ),
        allowed_next=allowed_next(app_row.status),
    )


@router.post("", response_model=StudentApplicationOut, status_code=status.HTTP_201_CREATED)
def apply_to_drive(
    payload: ApplicationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """
    Apply to a drive as the logged-in student. Checks, in order:
    drive exists (404) -> drive still open (409) -> not already applied (409)
    -> student meets the eligibility rules (403, with the reason).
    """
    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")

    drive = (
        db.query(Drive)
        .options(joinedload(Drive.company))
        .filter(Drive.id == payload.drive_id)
        .first()
    )
    if drive is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")

    if not _drive_accepts_applications(drive):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This drive is closed or its deadline has passed",
        )

    already = (
        db.query(Application.id)
        .filter(Application.drive_id == drive.id, Application.student_id == student.id)
        .first()
    )
    if already is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already applied to this drive")

    eligible, reason = is_eligible(student, drive.eligibility_rules_json)
    if not eligible:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not eligible: " + reason)

    # Match score from the student's parsed resume vs the drive's required skills
    # (None when either side has nothing to compare).
    app_row = Application(drive_id=drive.id, student_id=student.id, match_score=score_for(student, drive))
    db.add(app_row)
    try:
        db.commit()
    except IntegrityError:
        # Lost a race with a simultaneous identical request: the unique
        # constraint on (drive_id, student_id) is the real guarantee.
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already applied to this drive")
    db.refresh(app_row)
    return _student_out(app_row)


@router.get("/me", response_model=list[StudentApplicationOut])
def list_my_applications(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")
    rows = (
        db.query(Application)
        .options(joinedload(Application.drive).joinedload(Drive.company))
        .filter(Application.student_id == student.id)
        .order_by(Application.applied_at.desc())
        .all()
    )
    return [_student_out(r) for r in rows]


@router.get("/drive/{drive_id}", response_model=list[CompanyApplicationOut])
def list_drive_applications(
    drive_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company, UserRole.admin)),
):
    """Applicants of one drive. A company only sees its own drives (someone
    else's is a 404, like in /drives); admins see any."""
    drive = db.get(Drive, drive_id)
    if user.role == UserRole.company:
        company = user.company_profile
        if company is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Company profile not found")
        if drive is None or drive.company_id != company.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    elif drive is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")

    rows = (
        db.query(Application)
        .options(joinedload(Application.student))
        .filter(Application.drive_id == drive.id)
        .order_by(Application.applied_at.asc())
        .all()
    )
    return [_company_out(r) for r in rows]


@router.patch("/{application_id}/status", response_model=CompanyApplicationOut)
def update_application_status(
    application_id: uuid.UUID,
    payload: ApplicationStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    """
    Move an application along the pipeline (see app/applications/status.py).
    Only the company that owns the drive can do this; another company's
    application is a 404. Allowed even after the drive has closed, so a
    company can finish processing its applicants.
    """
    company = user.company_profile
    if company is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Company profile not found")

    # FOR UPDATE locks the row so two simultaneous status changes cannot both
    # pass the transition check against the same old status. No joinedload
    # here: Postgres refuses FOR UPDATE on the nullable side of an outer join.
    app_row = (
        db.query(Application)
        .filter(Application.id == application_id)
        .with_for_update()
        .first()
    )
    if app_row is None or app_row.drive.company_id != company.id:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    allowed, reason = can_transition(app_row.status, payload.status)
    if not allowed:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=reason)

    app_row.status = payload.status
    db.commit()
    db.refresh(app_row)
    return _company_out(app_row)
