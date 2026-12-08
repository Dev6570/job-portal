import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.drives.eligibility import is_eligible
from app.drives.schemas import (
    DriveCreate,
    DriveOut,
    DriveUpdate,
    EligibilityCheckOut,
    EligibilityOut,
    EligibilityRules,
)
from app.models import Company, Drive, DriveStatus, Student, User, UserRole, utcnow
from app.resume.service import recompute_for_drive

router = APIRouter(prefix="/drives", tags=["drives"])

# Fields on PATCH that map to NOT NULL columns: sending an explicit null is an error.
_NON_NULLABLE_UPDATE_FIELDS = ("title", "type", "eligibility_rules", "required_skills", "deadline", "status")


def _is_open(drive: Drive) -> bool:
    return drive.status == DriveStatus.open and drive.deadline > utcnow()


def _to_out(drive: Drive, eligibility: EligibilityOut | None = None) -> DriveOut:
    return DriveOut(
        id=drive.id,
        company_id=drive.company_id,
        company_name=drive.company.company_name,
        title=drive.title,
        type=drive.type,
        description=drive.description,
        ctc_or_stipend=drive.ctc_or_stipend,
        eligibility_rules=EligibilityRules.model_validate(drive.eligibility_rules_json or {}),
        required_skills=list(drive.required_skills or []),
        deadline=drive.deadline,
        status=drive.status,
        created_at=drive.created_at,
        eligibility=eligibility,
    )


def _evaluate(student: Student, drive: Drive) -> EligibilityOut:
    eligible, reason = is_eligible(student, drive.eligibility_rules_json)
    return EligibilityOut(eligible=eligible, reason=reason)


def _company_of(user: User) -> Company:
    company = user.company_profile
    if company is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Company profile not found")
    return company


def _load_drive(db: Session, drive_id: uuid.UUID) -> Drive:
    drive = db.query(Drive).options(joinedload(Drive.company)).filter(Drive.id == drive_id).first()
    if drive is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    return drive


def _load_own_drive(db: Session, user: User, drive_id: uuid.UUID) -> Drive:
    """A company's own drive. Someone else's drive is reported as 404, not 403,
    so a company cannot probe which drive ids exist."""
    company = _company_of(user)
    drive = _load_drive(db, drive_id)
    if drive.company_id != company.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    return drive


@router.post("", response_model=DriveOut, status_code=status.HTTP_201_CREATED)
def create_drive(
    payload: DriveCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    company = _company_of(user)
    if not company.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your company must be verified by an admin before you can post drives",
        )
    drive = Drive(
        company_id=company.id,
        title=payload.title,
        type=payload.type,
        description=payload.description,
        ctc_or_stipend=payload.ctc_or_stipend,
        eligibility_rules_json=payload.eligibility_rules.model_dump(),
        required_skills=payload.required_skills,
        deadline=payload.deadline,
    )
    db.add(drive)
    db.commit()
    db.refresh(drive)
    return _to_out(drive)


@router.get("/mine", response_model=list[DriveOut])
def list_my_drives(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    company = _company_of(user)
    drives = (
        db.query(Drive)
        .options(joinedload(Drive.company))
        .filter(Drive.company_id == company.id)
        .order_by(Drive.created_at.desc())
        .all()
    )
    return [_to_out(d) for d in drives]


@router.get("", response_model=list[DriveOut])
def list_drives(
    eligible_for_me: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student, UserRole.admin)),
):
    """
    Students: every OPEN drive (status open and deadline not passed), each
    annotated with {eligible, reason}. With eligible_for_me=true, only the
    drives the student is eligible for. Failing drives are returned by default
    so the UI can explain "why am I not eligible".

    Admins: every drive in every status, with no eligibility annotation.
    """
    query = db.query(Drive).options(joinedload(Drive.company)).order_by(Drive.deadline.asc())

    if user.role == UserRole.admin:
        if eligible_for_me:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="eligible_for_me only applies to student accounts",
            )
        return [_to_out(d) for d in query.all()]

    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")

    results: list[DriveOut] = []
    for drive in query.filter(Drive.status == DriveStatus.open, Drive.deadline > utcnow()).all():
        evaluation = _evaluate(student, drive)
        if eligible_for_me and not evaluation.eligible:
            continue
        results.append(_to_out(drive, evaluation))
    return results


@router.get("/{drive_id}", response_model=DriveOut)
def get_drive(
    drive_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    drive = _load_drive(db, drive_id)

    if user.role == UserRole.company:
        return _to_out(_load_own_drive(db, user, drive_id))

    if user.role == UserRole.student:
        student = user.student_profile
        if student is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")
        if not _is_open(drive):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
        return _to_out(drive, _evaluate(student, drive))

    return _to_out(drive)  # admin


@router.patch("/{drive_id}", response_model=DriveOut)
def update_drive(
    drive_id: uuid.UUID,
    payload: DriveUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    drive = _load_own_drive(db, user, drive_id)
    changes = payload.model_dump(exclude_unset=True)

    for field in _NON_NULLABLE_UPDATE_FIELDS:
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=field + " cannot be null",
            )

    # A drive must not end up "open" with a deadline that has already passed
    # (e.g. re-opening an old drive without moving its deadline).
    new_status = changes.get("status", drive.status)
    new_deadline = changes.get("deadline", drive.deadline)
    if new_status == DriveStatus.open and new_deadline <= utcnow():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Set a deadline in the future to keep this drive open",
        )

    if "eligibility_rules" in changes:
        # Replace the whole rule set, stored in the same full shape POST uses
        # (model_dump(exclude_unset=True) above would have dropped unset keys).
        changes.pop("eligibility_rules")
        drive.eligibility_rules_json = payload.eligibility_rules.model_dump()
    for field, value in changes.items():
        setattr(drive, field, value)

    # Changing the required skills makes every live applicant's match score stale.
    if "required_skills" in changes:
        recompute_for_drive(db, drive)

    db.commit()
    db.refresh(drive)
    return _to_out(drive)


@router.delete("/{drive_id}", response_model=DriveOut)
def close_drive(
    drive_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    """Soft delete: sets status = closed. The row stays so later tables
    (applications) never end up pointing at a missing drive."""
    drive = _load_own_drive(db, user, drive_id)
    drive.status = DriveStatus.closed
    db.commit()
    db.refresh(drive)
    return _to_out(drive)


@router.get("/{drive_id}/eligibility-check/{student_id}", response_model=EligibilityCheckOut)
def check_eligibility(
    drive_id: uuid.UUID,
    student_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    student_id is the students.id value (not users.id).
    Students may only check themselves; a company only against its own drives;
    admins anything.
    """
    drive = _load_drive(db, drive_id)
    student = db.get(Student, student_id)
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    if user.role == UserRole.student:
        own = user.student_profile
        if own is None or own.id != student.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        if not _is_open(drive):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    elif user.role == UserRole.company:
        _load_own_drive(db, user, drive_id)

    evaluation = _evaluate(student, drive)
    return EligibilityCheckOut(
        drive_id=drive.id,
        student_id=student.id,
        eligible=evaluation.eligible,
        reason=evaluation.reason,
    )
