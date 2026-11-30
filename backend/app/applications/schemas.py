"""
Pydantic schemas for the applications module. Kept in this package (not the
shared app/schemas.py) so this feature does not touch a shared file.
"""
import uuid
from datetime import datetime

from pydantic import BaseModel

from app.applications.status import ApplicationStatus
from app.models import DriveStatus, DriveType


class ApplicationCreate(BaseModel):
    # extra="forbid": a student must not be able to slip status or match_score
    # into the create call; any unknown key is a 422.
    model_config = {"extra": "forbid"}

    drive_id: uuid.UUID


class ApplicationStatusUpdate(BaseModel):
    model_config = {"extra": "forbid"}

    status: ApplicationStatus


class DriveSummary(BaseModel):
    id: uuid.UUID
    title: str
    type: DriveType
    company_name: str
    ctc_or_stipend: str | None
    deadline: datetime
    status: DriveStatus


class StudentApplicationOut(BaseModel):
    """What a student sees about their own application."""

    id: uuid.UUID
    status: ApplicationStatus
    match_score: int | None
    applied_at: datetime
    updated_at: datetime
    drive: DriveSummary


class ApplicantOut(BaseModel):
    """What a company sees about an applicant: academics only, no email."""

    student_id: uuid.UUID
    full_name: str
    branch: str | None
    cgpa: float | None
    backlogs: int
    batch_year: int | None


class CompanyApplicationOut(BaseModel):
    """What a company (or admin) sees about an application to a drive."""

    id: uuid.UUID
    drive_id: uuid.UUID
    status: ApplicationStatus
    match_score: int | None
    applied_at: datetime
    updated_at: datetime
    student: ApplicantOut
    # The statuses this application may move to next (empty when final), so the
    # UI never has to duplicate the status machine.
    allowed_next: list[ApplicationStatus]
