"""
Pydantic schemas for the interviews module (kept in this package, not the
shared app/schemas.py).
"""
import uuid
from datetime import datetime

from pydantic import AwareDatetime, BaseModel

from app.applications.schemas import ApplicantOut, DriveSummary
from app.applications.status import ApplicationStatus


class SlotCreate(BaseModel):
    # extra="forbid": unknown keys (for example a booking field) are a 422.
    # AwareDatetime rejects times without a timezone, so "10:00" can never be
    # silently read as server-local time.
    model_config = {"extra": "forbid"}

    drive_id: uuid.UUID
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class BookRequest(BaseModel):
    model_config = {"extra": "forbid"}

    application_id: uuid.UUID


class SlotTimes(BaseModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime


class BookedByOut(BaseModel):
    """Who holds a slot, as a company sees it: academics only, no email."""

    application_id: uuid.UUID
    student: ApplicantOut


class CompanySlotOut(BaseModel):
    id: uuid.UUID
    drive_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    is_booked: bool
    booked_at: datetime | None
    booked_by: BookedByOut | None
    created_at: datetime


class StudentInterviewOut(BaseModel):
    """One application of the logged-in student that is at (or past) the
    interview stage: what they booked, or what they can still book."""

    application_id: uuid.UUID
    application_status: ApplicationStatus
    drive: DriveSummary
    booked_slot: SlotTimes | None
    available_slots: list[SlotTimes]
