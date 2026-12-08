from datetime import datetime

from pydantic import BaseModel


class ResumeOut(BaseModel):
    """What the student sees about their parsed resume. The file itself is never stored."""

    skills: list[str]
    source: str  # "pdf" or "docx"
    parsed_at: datetime
    text_chars: int
