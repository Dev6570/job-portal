from pydantic import BaseModel, Field, field_validator


def _squash(value: str) -> str:
    return " ".join(value.split())


class StudentProfileUpdate(BaseModel):
    """
    PATCH /students/me body. Only fields that are sent are changed.

    extra="forbid" matters for security: a student must not be able to slip
    role, is_active, email or skills_json (which the resume parser owns) into
    this endpoint, so any unknown key is a 422 rather than silently ignored.
    """

    model_config = {"extra": "forbid"}

    full_name: str | None = Field(default=None, max_length=255)
    branch: str | None = Field(default=None, max_length=100)
    cgpa: float | None = Field(default=None, ge=0, le=10)
    backlogs: int | None = Field(default=None, ge=0, le=50)
    batch_year: int | None = Field(default=None, ge=2000, le=2100)

    @field_validator("full_name")
    @classmethod
    def _full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None  # router rejects an explicit null for this required column
        value = _squash(value)
        if not value:
            raise ValueError("full_name cannot be blank")
        return value

    @field_validator("branch")
    @classmethod
    def _branch(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _squash(value) or None  # blank string clears the branch
