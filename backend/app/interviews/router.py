import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.applications.schemas import ApplicantOut, DriveSummary
from app.applications.status import ApplicationStatus
from app.auth.dependencies import require_role
from app.database import get_db
from app.interviews.rules import booking_problem, format_when, validate_slot_times
from app.interviews.schemas import (
    BookedByOut,
    BookRequest,
    CompanySlotOut,
    SlotCreate,
    SlotTimes,
    StudentInterviewOut,
)
from app.models import Application, Drive, InterviewSlot, Notification, User, UserRole, utcnow

router = APIRouter(prefix="/interviews", tags=["interviews"])


def _slot_times(slot: InterviewSlot) -> SlotTimes:
    return SlotTimes(id=slot.id, starts_at=slot.starts_at, ends_at=slot.ends_at)


def _company_slot_out(slot: InterviewSlot) -> CompanySlotOut:
    booked_by = None
    if slot.application_id is not None:
        student = slot.application.student
        booked_by = BookedByOut(
            application_id=slot.application_id,
            student=ApplicantOut(
                student_id=student.id,
                full_name=student.full_name,
                branch=student.branch,
                cgpa=student.cgpa,
                backlogs=student.backlogs,
                batch_year=student.batch_year,
            ),
        )
    return CompanySlotOut(
        id=slot.id,
        drive_id=slot.drive_id,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        is_booked=slot.application_id is not None,
        booked_at=slot.booked_at,
        booked_by=booked_by,
        created_at=slot.created_at,
    )


def _own_drive_or_404(db: Session, user: User, drive_id: uuid.UUID) -> Drive:
    """The company's own drive, else 404 (another company's drive looks the
    same as a missing one)."""
    company = user.company_profile
    if company is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Company profile not found")
    drive = db.get(Drive, drive_id)
    if drive is None or drive.company_id != company.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    return drive


@router.post("/slots", response_model=CompanySlotOut, status_code=status.HTTP_201_CREATED)
def create_slot(
    payload: SlotCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    """
    Offer an interview slot for one of your own drives. The slot must be in the
    future, 15 minutes to 8 hours long, and must not overlap any other slot of
    yours (across all your drives); back-to-back slots are fine.
    """
    drive = _own_drive_or_404(db, user, payload.drive_id)

    problem = validate_slot_times(payload.starts_at, payload.ends_at, utcnow())
    if problem is not None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)

    clash = (
        db.query(InterviewSlot.id)
        .join(Drive, Drive.id == InterviewSlot.drive_id)
        .filter(
            Drive.company_id == drive.company_id,
            InterviewSlot.starts_at < payload.ends_at,
            InterviewSlot.ends_at > payload.starts_at,
        )
        .first()
    )
    if clash is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This slot overlaps another interview slot of yours",
        )

    slot = InterviewSlot(drive_id=drive.id, starts_at=payload.starts_at, ends_at=payload.ends_at)
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return _company_slot_out(slot)


@router.get("/drive/{drive_id}/slots", response_model=list[CompanySlotOut])
def list_drive_slots(
    drive_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company, UserRole.admin)),
):
    """All slots of one drive, earliest first, with who booked each. A company
    sees only its own drives (someone else's is a 404); admins see any."""
    if user.role == UserRole.company:
        drive = _own_drive_or_404(db, user, drive_id)
    else:
        drive = db.get(Drive, drive_id)
        if drive is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")

    rows = (
        db.query(InterviewSlot)
        .options(joinedload(InterviewSlot.application).joinedload(Application.student))
        .filter(InterviewSlot.drive_id == drive.id)
        .order_by(InterviewSlot.starts_at.asc())
        .all()
    )
    return [_company_slot_out(r) for r in rows]


@router.delete("/slots/{slot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_slot(
    slot_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    """Remove an UNBOOKED slot of yours (e.g. you posted the wrong time). A
    booked slot is a 409: nothing here tells the student, so it is not allowed."""
    company = user.company_profile
    if company is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Company profile not found")

    # Lock the slot so a booking in flight cannot slip in while we delete.
    slot = db.query(InterviewSlot).filter(InterviewSlot.id == slot_id).with_for_update().first()
    if slot is None or slot.drive.company_id != company.id:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slot not found")
    if slot.application_id is not None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A booked slot cannot be removed")

    db.delete(slot)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=list[StudentInterviewOut])
def list_my_interviews(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """
    Your applications that are at the interview stage (or already have a
    booking): the slot you booked, or the future unbooked slots you can still
    pick from.
    """
    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")

    apps = (
        db.query(Application)
        .options(joinedload(Application.drive).joinedload(Drive.company))
        .filter(Application.student_id == student.id)
        .order_by(Application.applied_at.desc())
        .all()
    )
    drive_ids = [a.drive_id for a in apps]
    slots = []
    if drive_ids:
        slots = (
            db.query(InterviewSlot)
            .filter(InterviewSlot.drive_id.in_(drive_ids))
            .order_by(InterviewSlot.starts_at.asc())
            .all()
        )

    now = utcnow()
    out = []
    for app_row in apps:
        booked = next((s for s in slots if s.application_id == app_row.id), None)
        at_interview = app_row.status == ApplicationStatus.interview
        if booked is None and not at_interview:
            continue
        available = []
        if booked is None:
            available = [
                _slot_times(s)
                for s in slots
                if s.drive_id == app_row.drive_id and s.application_id is None and s.starts_at > now
            ]
        drive = app_row.drive
        out.append(
            StudentInterviewOut(
                application_id=app_row.id,
                application_status=app_row.status,
                drive=DriveSummary(
                    id=drive.id,
                    title=drive.title,
                    type=drive.type,
                    company_name=drive.company.company_name,
                    ctc_or_stipend=drive.ctc_or_stipend,
                    deadline=drive.deadline,
                    status=drive.status,
                ),
                booked_slot=_slot_times(booked) if booked is not None else None,
                available_slots=available,
            )
        )
    return out


@router.post("/{slot_id}/book", response_model=SlotTimes)
def book_slot(
    slot_id: uuid.UUID,
    payload: BookRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """
    Book a slot with one of your applications (it must be at the interview
    stage). Writes a notification for you and for the company.

    Two students clicking the same slot at once: the slot row is locked with
    FOR UPDATE, so the second request waits, then sees it taken and gets a 409.
    The slot is locked first and the application second, a fixed order.
    """
    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")

    slot = db.query(InterviewSlot).filter(InterviewSlot.id == slot_id).with_for_update().first()
    if slot is None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slot not found")

    # Locked too, so a company moving this application to selected/rejected at
    # the same moment cannot race the stage check. No joinedload (FOR UPDATE).
    app_row = db.query(Application).filter(Application.id == payload.application_id).with_for_update().first()
    if app_row is None or app_row.student_id != student.id:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    if app_row.drive_id != slot.drive_id:
        # Same answer as a missing slot: do not reveal other drives' slots.
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slot not found")

    has_booking = (
        db.query(InterviewSlot.id).filter(InterviewSlot.application_id == app_row.id).first() is not None
    )
    problem = booking_problem(
        application_status=app_row.status,
        application_has_booking=has_booking,
        slot_is_booked=slot.application_id is not None,
        slot_starts_at=slot.starts_at,
        now=utcnow(),
    )
    if problem is not None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=problem)

    drive = slot.drive
    when = format_when(slot.starts_at)
    slot.application_id = app_row.id
    slot.booked_at = utcnow()
    db.add(
        Notification(
            user_id=user.id,
            message=f"Interview booked: {drive.title} at {drive.company.company_name} on {when}.",
        )
    )
    db.add(
        Notification(
            user_id=drive.company.user_id,
            message=f"{student.full_name} booked an interview for {drive.title} on {when}.",
        )
    )
    try:
        db.commit()
    except IntegrityError:
        # The unique constraint on application_id is the backstop if the
        # pre-check above ever lost a race.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an interview booked for this drive",
        )
    db.refresh(slot)
    return _slot_times(slot)
