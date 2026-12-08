"""
Pydantic schemas for the assessments module (kept in this package, not the
shared app/schemas.py).

IMPORTANT: the student-facing schemas (StudentQuestionOut and everything that
contains it) deliberately have NO correct_index field. FastAPI builds the
response from response_model, so a field that does not exist here can never be
serialised, even if a developer passes in a dict that still contains it. Only
the Company* schemas carry answers.
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, StrictInt, model_validator

from app.applications.schemas import ApplicantOut, DriveSummary
from app.applications.status import ApplicationStatus
from app.assessments import rules


class QuestionIn(BaseModel):
    model_config = {"extra": "forbid"}

    # StrictInt: JSON true/false or "1" must not be accepted as an index.
    question: str
    options: list[str]
    correct_index: StrictInt

    @model_validator(mode="after")
    def _check(self):
        problem = rules.question_problem(self.question, self.options, self.correct_index)
        if problem is not None:
            raise ValueError(problem)
        return self


class AssessmentCreate(BaseModel):
    model_config = {"extra": "forbid"}

    drive_id: uuid.UUID
    title: str = Field(min_length=1, max_length=rules.MAX_TITLE_LEN)
    questions: list[QuestionIn]

    @model_validator(mode="after")
    def _check(self):
        if not self.title.strip():
            raise ValueError("Title must not be blank")
        problem = rules.questions_problem([q.model_dump() for q in self.questions])
        if problem is not None:
            raise ValueError(problem)
        return self


class SubmitRequest(BaseModel):
    model_config = {"extra": "forbid"}

    # One entry per question, in order: the chosen option index, or null to skip.
    answers: list[StrictInt | None]


# ---------- company / admin side (carries the answers) ----------

class CompanyQuestionOut(BaseModel):
    question: str
    options: list[str]
    correct_index: int


class CompanyAssessmentOut(BaseModel):
    id: uuid.UUID
    drive_id: uuid.UUID
    title: str
    question_count: int
    questions: list[CompanyQuestionOut]
    created_at: datetime


class ResultRowOut(BaseModel):
    """One student's result, as a company sees it: academics only, no email."""

    student: ApplicantOut
    score: int
    total_questions: int
    percent: int
    submitted_at: datetime


class AssessmentResultsOut(BaseModel):
    assessment_id: uuid.UUID
    title: str
    question_count: int
    results: list[ResultRowOut]


# ---------- student side (NO correct_index anywhere below) ----------

class StudentQuestionOut(BaseModel):
    question: str
    options: list[str]


class StudentAssessmentOut(BaseModel):
    """The test a student is about to take."""

    id: uuid.UUID
    drive_id: uuid.UUID
    title: str
    question_count: int
    questions: list[StudentQuestionOut]


class MyResultOut(BaseModel):
    score: int
    total_questions: int
    percent: int
    submitted_at: datetime


class StudentAssessmentSummary(BaseModel):
    """One assessment in the student's list: still to take, or already done."""

    assessment_id: uuid.UUID
    title: str
    question_count: int
    application_id: uuid.UUID
    application_status: ApplicationStatus
    drive: DriveSummary
    # None until submitted. Only the score is shown, never which answers were wrong.
    result: MyResultOut | None
    can_take: bool
