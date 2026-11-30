from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models import User, UserRole
from app.schemas import UserOut
from app.students.schemas import StudentProfileUpdate

router = APIRouter(prefix="/students", tags=["students"])

# Columns that are NOT NULL: sending an explicit null for these is an error.
_NON_NULLABLE = ("full_name", "backlogs")


@router.patch("/me", response_model=UserOut)
def update_my_profile(
    payload: StudentProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """
    Update the logged-in student's own profile and return the refreshed user
    (same shape as GET /auth/me, so the frontend can drop it straight into
    its auth state). There is deliberately no student id in the path: a
    student can only ever edit themselves.
    """
    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")

    changes = payload.model_dump(exclude_unset=True)
    for field in _NON_NULLABLE:
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=field + " cannot be null",
            )

    for field, value in changes.items():
        setattr(student, field, value)

    db.commit()
    db.refresh(user)
    return user
