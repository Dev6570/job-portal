import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.applications.schemas import ApplicantOut, DriveSummary
from app.assessments import rules
from app.assessments.schemas import (
    AssessmentCreate,
    AssessmentResultsOut,
    CompanyAssessmentOut,
    CompanyQuestionOut,
    MyResultOut,
    ResultRowOut,
    StudentAssessmentOut,
    StudentAssessmentSummary,
    StudentQuestionOut,
    SubmitRequest,
)
from app.auth.dependencies import require_role
from app.database import get_db
from app.models import Application, Assessment, AssessmentResult, Drive, User, UserRole

router = APIRouter(prefix="/assessments", tags=["assessments"])


def _company_out(row: Assessment) -> CompanyAssessmentOut:
    return CompanyAssessmentOut(
        id=row.id,
        drive_id=row.drive_id,
        title=row.title,
        question_count=len(row.questions_json),
        questions=[
            CompanyQuestionOut(
                question=q["question"], options=q["options"], correct_index=q["correct_index"]
            )
            for q in row.questions_json
        ],
        created_at=row.created_at,
    )


def _student_out(row: Assessment) -> StudentAssessmentOut:
    # Built field by field from the allowed keys only: correct_index is never read.
    return StudentAssessmentOut(
        id=row.id,
        drive_id=row.drive_id,
        title=row.title,
        question_count=len(row.questions_json),
        questions=[StudentQuestionOut(question=q["question"], options=q["options"]) for q in row.questions_json],
    )


def _my_result_out(row: AssessmentResult) -> MyResultOut:
    return MyResultOut(
        score=row.score,
        total_questions=row.total_questions,
        percent=rules.percent(row.score, row.total_questions),
        submitted_at=row.submitted_at,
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


def _viewable_assessment_or_404(db: Session, user: User, assessment_id: uuid.UUID) -> Assessment:
    """A company sees only assessments of its own drives (someone else's is a
    404); admins see any."""
    row = db.get(Assessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    if user.role == UserRole.company:
        company = user.company_profile
        if company is None or row.drive.company_id != company.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    return row


def _student_or_403(user: User):
    student = user.student_profile
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student profile not found")
    return student


# ---------- company / admin ----------

@router.post("", response_model=CompanyAssessmentOut, status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company)),
):
    """Attach a multiple-choice test to one of your own drives (one per drive).
    There is no edit or delete in v1, so check the answers before saving."""
    drive = _own_drive_or_404(db, user, payload.drive_id)

    exists = db.query(Assessment.id).filter(Assessment.drive_id == drive.id).first() is not None
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This drive already has an assessment")

    row = Assessment(
        drive_id=drive.id,
        title=payload.title.strip(),
        questions_json=[q.model_dump() for q in payload.questions],
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # uq_assessments_drive_id is the backstop if the pre-check lost a race.
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This drive already has an assessment")
    db.refresh(row)
    return _company_out(row)


@router.get("/drive/{drive_id}", response_model=CompanyAssessmentOut)
def get_drive_assessment(
    drive_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company, UserRole.admin)),
):
    """The assessment of one drive, with the answers (company: own drives only)."""
    if user.role == UserRole.company:
        drive = _own_drive_or_404(db, user, drive_id)
    else:
        drive = db.get(Drive, drive_id)
        if drive is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Drive not found")
    row = db.query(Assessment).filter(Assessment.drive_id == drive.id).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This drive has no assessment")
    return _company_out(row)


@router.get("/{assessment_id}/results", response_model=AssessmentResultsOut)
def get_results(
    assessment_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.company, UserRole.admin)),
):
    """Everyone's score for one assessment, best first (ties: earliest first)."""
    row = _viewable_assessment_or_404(db, user, assessment_id)
    results = (
        db.query(AssessmentResult)
        .options(joinedload(AssessmentResult.student))
        .filter(AssessmentResult.assessment_id == row.id)
        .order_by(AssessmentResult.score.desc(), AssessmentResult.submitted_at.asc())
        .all()
    )
    return AssessmentResultsOut(
        assessment_id=row.id,
        title=row.title,
        question_count=len(row.questions_json),
        results=[
            ResultRowOut(
                student=ApplicantOut(
                    student_id=r.student.id,
                    full_name=r.student.full_name,
                    branch=r.student.branch,
                    cgpa=r.student.cgpa,
                    backlogs=r.student.backlogs,
                    batch_year=r.student.batch_year,
                ),
                score=r.score,
                total_questions=r.total_questions,
                percent=rules.percent(r.score, r.total_questions),
                submitted_at=r.submitted_at,
            )
            for r in results
        ],
    )


# ---------- student ----------

# Declared before "/{assessment_id}" so the fixed path is matched first.
@router.get("/me", response_model=list[StudentAssessmentSummary])
def list_my_assessments(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """Assessments for your applications: ones you can take now (shortlisted or
    interview stage) and ones you have already submitted (any stage)."""
    student = _student_or_403(user)
    apps = (
        db.query(Application)
        .options(joinedload(Application.drive).joinedload(Drive.company))
        .filter(Application.student_id == student.id)
        .order_by(Application.applied_at.desc())
        .all()
    )
    drive_ids = [a.drive_id for a in apps]
    assessments = {}
    results = {}
    if drive_ids:
        for a in db.query(Assessment).filter(Assessment.drive_id.in_(drive_ids)).all():
            assessments[a.drive_id] = a
        if assessments:
            for r in (
                db.query(AssessmentResult)
                .filter(
                    AssessmentResult.student_id == student.id,
                    AssessmentResult.assessment_id.in_([a.id for a in assessments.values()]),
                )
                .all()
            ):
                results[r.assessment_id] = r

    out = []
    for app_row in apps:
        assessment = assessments.get(app_row.drive_id)
        if assessment is None:
            continue
        result = results.get(assessment.id)
        takeable = rules.can_take(app_row.status) and result is None
        if result is None and not takeable:
            continue
        drive = app_row.drive
        out.append(
            StudentAssessmentSummary(
                assessment_id=assessment.id,
                title=assessment.title,
                question_count=len(assessment.questions_json),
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
                result=_my_result_out(result) if result is not None else None,
                can_take=takeable,
            )
        )
    return out


@router.get("/{assessment_id}", response_model=StudentAssessmentOut)
def take_assessment(
    assessment_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """The questions and options, WITHOUT the answers. You need an application
    to this drive at the shortlisted or interview stage, and one attempt only."""
    student = _student_or_403(user)
    row = db.get(Assessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    app_row = (
        db.query(Application)
        .filter(Application.drive_id == row.drive_id, Application.student_id == student.id)
        .first()
    )
    if app_row is None:
        # Same answer as a missing assessment: do not reveal other drives' tests.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    problem = rules.stage_problem(app_row.status)
    if problem is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=problem)
    done = (
        db.query(AssessmentResult.id)
        .filter(AssessmentResult.assessment_id == row.id, AssessmentResult.student_id == student.id)
        .first()
    )
    if done is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already submitted this assessment")
    return _student_out(row)


@router.post("/{assessment_id}/submit", response_model=MyResultOut, status_code=status.HTTP_201_CREATED)
def submit_assessment(
    assessment_id: uuid.UUID,
    payload: SubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.student)),
):
    """
    Submit your answers (one entry per question, null to skip). Scored on the
    server; you get your score back but never the answer key. One attempt.

    The application row is locked FOR UPDATE so a company rejecting you at the
    same moment cannot race the stage check. Two submits at once: the unique
    (assessment, student) constraint stores exactly one and the other gets a 409.
    """
    student = _student_or_403(user)
    row = db.get(Assessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")

    # No joinedload (FOR UPDATE).
    app_row = (
        db.query(Application)
        .filter(Application.drive_id == row.drive_id, Application.student_id == student.id)
        .with_for_update()
        .first()
    )
    if app_row is None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    problem = rules.stage_problem(app_row.status)
    if problem is not None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=problem)

    done = (
        db.query(AssessmentResult.id)
        .filter(AssessmentResult.assessment_id == row.id, AssessmentResult.student_id == student.id)
        .first()
    )
    if done is not None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already submitted this assessment")

    questions = row.questions_json
    problem = rules.answers_problem(payload.answers, questions)
    if problem is not None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)

    result = AssessmentResult(
        assessment_id=row.id,
        student_id=student.id,
        score=rules.score_answers(payload.answers, questions),
        total_questions=len(questions),
    )
    db.add(result)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already submitted this assessment")
    db.refresh(result)
    return _my_result_out(result)
