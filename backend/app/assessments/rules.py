"""
Assessment rules (Member C).

PURE module: no database, no FastAPI, no pydantic. The schemas and the router
call these so the rules live in one place and can be unit-tested without
Postgres.

A question is a dict: {"question": str, "options": [str, ...], "correct_index": int}.
An answer sheet is a list with one entry per question: the chosen option index,
or None for "skipped" (a skipped question scores 0).
"""
from app.applications.status import ApplicationStatus

MAX_QUESTIONS = 50
MIN_OPTIONS = 2
MAX_OPTIONS = 6
MAX_QUESTION_LEN = 500
MAX_OPTION_LEN = 200
MAX_TITLE_LEN = 200

# Only students the company has shortlisted (or moved on to interview) may take
# the test. Applied = not yet looked at; rejected/selected = process is over.
TAKEABLE_STATUSES = (ApplicationStatus.shortlisted, ApplicationStatus.interview)


def can_take(application_status: ApplicationStatus) -> bool:
    return application_status in TAKEABLE_STATUSES


def stage_problem(application_status: ApplicationStatus) -> str | None:
    """Why a student at this stage cannot take the assessment, or None."""
    if can_take(application_status):
        return None
    if application_status == ApplicationStatus.applied:
        return "This assessment opens once the company shortlists your application"
    return "This assessment is closed for your application"


def question_problem(question: str, options: list[str], correct_index: int) -> str | None:
    """Return what is wrong with one question, or None if it is fine."""
    if not question.strip():
        return "Question text must not be blank"
    if len(question) > MAX_QUESTION_LEN:
        return f"Question text must be at most {MAX_QUESTION_LEN} characters"
    if len(options) < MIN_OPTIONS or len(options) > MAX_OPTIONS:
        return f"Each question needs {MIN_OPTIONS} to {MAX_OPTIONS} options"
    for option in options:
        if not option.strip():
            return "Options must not be blank"
        if len(option) > MAX_OPTION_LEN:
            return f"Each option must be at most {MAX_OPTION_LEN} characters"
    normalised = [o.strip().lower() for o in options]
    if len(set(normalised)) != len(normalised):
        return "Options within one question must be different from each other"
    if correct_index < 0 or correct_index >= len(options):
        return "correct_index must point at one of the options"
    return None


def questions_problem(questions: list[dict]) -> str | None:
    """Return what is wrong with a whole question list, or None."""
    if len(questions) < 1:
        return "An assessment needs at least one question"
    if len(questions) > MAX_QUESTIONS:
        return f"An assessment can have at most {MAX_QUESTIONS} questions"
    for i, q in enumerate(questions, start=1):
        problem = question_problem(q["question"], q["options"], q["correct_index"])
        if problem is not None:
            return f"Question {i}: {problem}"
    return None


def answers_problem(answers: list[int | None], questions: list[dict]) -> str | None:
    """Return what is wrong with a submitted answer sheet, or None."""
    if len(answers) != len(questions):
        return f"Expected {len(questions)} answers (use null to skip a question), got {len(answers)}"
    for i, (answer, q) in enumerate(zip(answers, questions), start=1):
        if answer is None:
            continue
        if answer < 0 or answer >= len(q["options"]):
            return f"Answer {i} is not one of the options"
    return None


def score_answers(answers: list[int | None], questions: list[dict]) -> int:
    """Number of correct answers. Assumes answers_problem() returned None."""
    return sum(1 for a, q in zip(answers, questions) if a is not None and a == q["correct_index"])


def percent(score: int, total: int) -> int:
    """Whole-number percentage, rounded half up (0 when there are no questions)."""
    if total <= 0:
        return 0
    return (score * 100 * 2 + total) // (total * 2)
