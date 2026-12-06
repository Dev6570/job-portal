"""
Pydantic schemas for the drives module. Kept in this package (not the shared
app/schemas.py) so adding the drives feature does not touch a shared file.
"""
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator

from app.models import DriveStatus, DriveType
from app.resume.taxonomy import canonical_skill


class EligibilityRules(BaseModel):
    """Structured rules stored as JSON on a drive. Every rule is optional."""

    # Unknown keys are rejected so a typo like "min_cpga" is an error, not a
    # silently ignored (and therefore silently open) restriction.
    model_config = {"extra": "forbid"}

    branches: list[str] = Field(default_factory=list, max_length=30)
    min_cgpa: float | None = Field(default=None, ge=0, le=10)
    max_backlogs: int | None = Field(default=None, ge=0, le=50)
    batch_years: list[int] = Field(default_factory=list, max_length=10)

    @field_validator("branches")
    @classmethod
    def _clean_branches(cls, value: list[str]) -> list[str]:
        seen: set[str] = set()
        cleaned: list[str] = []
        for item in value:
            name = " ".join(item.split())
            key = name.casefold()
            if not name or key in seen:
                continue
            if len(name) > 100:
                raise ValueError("branch name is too long")
            seen.add(key)
            cleaned.append(name)
        return cleaned

    @field_validator("batch_years")
    @classmethod
    def _clean_years(cls, value: list[int]) -> list[int]:
        for year in value:
            if year < 2000 or year > 2100:
                raise ValueError("batch year must be between 2000 and 2100")
        return sorted(set(value))


def _clean_required_skills(value: list[str]) -> list[str]:
    """Canonical, de-duplicated skill names; anything outside the taxonomy is an
    error (it could never match a parsed resume, so every student would score 0)."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in value:
        name = canonical_skill(item)
        if name is None:
            raise ValueError("unknown skill " + repr(item) + "; pick skills from GET /skills")
        if name not in seen:
            seen.add(name)
            cleaned.append(name)
    return cleaned


def _require_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("deadline must include a timezone, e.g. 2026-12-31T18:00:00Z")
    return value


def _require_future(value: datetime) -> datetime:
    if value <= datetime.now(timezone.utc):
        raise ValueError("deadline must be in the future")
    return value


def _clean_title(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("title cannot be blank")
    return value


class DriveCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    type: DriveType
    description: str | None = Field(default=None, max_length=5000)
    ctc_or_stipend: str | None = Field(default=None, max_length=100)
    eligibility_rules: EligibilityRules = Field(default_factory=EligibilityRules)
    # Skills the company wants; used only to compute applicants' match score.
    required_skills: list[str] = Field(default_factory=list, max_length=30)
    deadline: datetime

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _clean_title(value)

    @field_validator("required_skills")
    @classmethod
    def _skills(cls, value: list[str]) -> list[str]:
        return _clean_required_skills(value)

    @field_validator("deadline")
    @classmethod
    def _deadline(cls, value: datetime) -> datetime:
        return _require_future(_require_aware(value))


class DriveUpdate(BaseModel):
    """PATCH body: only the fields that are sent are changed."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    type: DriveType | None = None
    description: str | None = Field(default=None, max_length=5000)
    ctc_or_stipend: str | None = Field(default=None, max_length=100)
    eligibility_rules: EligibilityRules | None = None
    required_skills: list[str] | None = Field(default=None, max_length=30)
    deadline: datetime | None = None
    status: DriveStatus | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        return None if value is None else _clean_title(value)

    @field_validator("required_skills")
    @classmethod
    def _skills(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _clean_required_skills(value)

    @field_validator("deadline")
    @classmethod
    def _deadline(cls, value: datetime | None) -> datetime | None:
        return None if value is None else _require_future(_require_aware(value))


class EligibilityOut(BaseModel):
    eligible: bool
    reason: str


class EligibilityCheckOut(EligibilityOut):
    drive_id: uuid.UUID
    student_id: uuid.UUID


class DriveOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    company_name: str
    title: str
    type: DriveType
    description: str | None
    ctc_or_stipend: str | None
    eligibility_rules: EligibilityRules
    required_skills: list[str]
    deadline: datetime
    status: DriveStatus
    created_at: datetime
    # Filled only on student-facing reads; None for company/admin views.
    eligibility: EligibilityOut | None = None
