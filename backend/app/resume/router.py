from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.models import Student, User, UserRole
from app.resume import parser, service
from app.resume.schemas import ResumeOut
from app.resume.taxonomy import all_skill_names

router = APIRouter(tags=["resume"])


def _student_or_403(user: User) -> Student:
    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")
    return student


def _resume_out(student: Student) -> ResumeOut:
    data = student.skills_json
    skills = service.stored_skills(student)
    if skills is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No resume uploaded yet")
    return ResumeOut(
        skills=skills,
        source=str(data.get("source", "")),
        parsed_at=datetime.fromisoformat(data["parsed_at"]),
        text_chars=int(data.get("text_chars", 0)),
    )


@router.get("/skills", response_model=list[str])
def list_skills(user: User = Depends(get_current_user)):
    """The fixed list of skill names the parser can detect and a drive can require."""
    return all_skill_names()


@router.post("/students/me/resume", response_model=ResumeOut)
def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """
    Upload a PDF or .docx resume. It is parsed in memory and thrown away: only
    the detected skill names are saved (replacing any earlier resume), and the
    match score of every application still in play is recalculated.

    There is no student id in the path on purpose: you can only upload for
    yourself. The file type is decided from the file's own bytes, not its name.
    """
    student = _student_or_403(user)

    # Read at most one byte more than the limit, so an oversized upload is
    # refused without reading all of it into memory.
    data = file.file.read(parser.MAX_BYTES + 1)
    try:
        kind, text = parser.extract_text(data)
    except parser.TooLarge as exc:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=exc.message)
    except parser.UnsupportedType as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=exc.message)
    except parser.ResumeError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.message)

    student.skills_json = {
        "skills": parser.extract_skills(text),
        "source": kind,
        "parsed_at": datetime.now(timezone.utc).isoformat(),
        "text_chars": len(text),
    }
    service.recompute_for_student(db, student)
    db.commit()
    db.refresh(student)
    return _resume_out(student)


@router.get("/students/me/resume", response_model=ResumeOut)
def get_my_resume(
    user: User = Depends(require_role(UserRole.student)),
):
    """The skills found in your last upload (404 if you have not uploaded one)."""
    return _resume_out(_student_or_403(user))


@router.delete("/students/me/resume", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_resume(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """Forget the parsed skills. Match scores of live applications go back to empty."""
    student = _student_or_403(user)
    student.skills_json = None
    service.recompute_for_student(db, student)
    db.commit()
