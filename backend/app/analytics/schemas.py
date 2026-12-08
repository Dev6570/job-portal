import uuid

from pydantic import BaseModel

from app.applications.status import ApplicationStatus
from app.models import DriveStatus


# ---------- one drive's pipeline (company: own drives, admin: any) ----------

class StageCount(BaseModel):
    """How many applicants are AT this stage right now. This is a snapshot, not
    a conversion rate: rejections are not attributed to the stage they happened at."""

    status: ApplicationStatus
    count: int
    percent_of_applicants: int | None


class AssessmentStats(BaseModel):
    exists: bool
    question_count: int | None
    # Applicants at shortlisted/interview who have not taken the test yet.
    awaiting: int
    submitted: int
    average_percent: int | None


class InterviewStats(BaseModel):
    slots_total: int
    slots_booked: int
    slots_open: int


class MatchStats(BaseModel):
    scored_applicants: int
    average: int | None


class PipelineOut(BaseModel):
    drive_id: uuid.UUID
    title: str
    status: DriveStatus
    total_applicants: int
    stages: list[StageCount]
    assessment: AssessmentStats
    interviews: InterviewStats
    match: MatchStats


# ---------- institution-wide placement summary (admin only) ----------

class BranchRow(BaseModel):
    branch: str
    students: int
    with_application: int
    placed: int
    placement_rate: int | None


class InstitutionTotals(BaseModel):
    students: int
    with_application: int
    placed: int
    placement_rate: int | None
    # Selected applications. A student with two offers counts once in `placed`
    # and twice here.
    offers: int
    applications: int
    companies_verified: int
    companies_pending: int
    drives_total: int
    drives_open: int


class InstitutionSummaryOut(BaseModel):
    batch_year: int | None
    totals: InstitutionTotals
    by_branch: list[BranchRow]
