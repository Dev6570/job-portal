"""
Analytics rules (Member D): the arithmetic behind the pipeline and placement
numbers.

PURE module: no database, no FastAPI. The router runs the SQL and hands plain
numbers to these functions, so the rounding and the "no data" rules live in one
tested place.

Conventions:
  * Percentages and averages are whole numbers, rounded HALF UP (50.5 -> 51).
  * "No data" is None, never 0: a drive with no applicants has no shortlist
    rate, and a branch with no students has no placement rate. 0 means "there
    were some and none qualified".
"""
from fractions import Fraction

from app.applications.status import ApplicationStatus

# Display order: the happy path, then the exit.
STAGE_ORDER = (
    ApplicationStatus.applied,
    ApplicationStatus.shortlisted,
    ApplicationStatus.interview,
    ApplicationStatus.selected,
    ApplicationStatus.rejected,
)

NO_BRANCH_LABEL = "Not set"


def _round_half_up(value: Fraction) -> int:
    return int((value * 2 + 1) // 2)


def percent_of(part: int, whole: int) -> int | None:
    """part as a whole-number percentage of whole; None when whole is 0."""
    if whole <= 0:
        return None
    return _round_half_up(Fraction(part * 100, whole))


def average(values: list[int]) -> int | None:
    """Mean of the values rounded half up; None for an empty list."""
    if not values:
        return None
    return _round_half_up(Fraction(sum(values), len(values)))


def average_percent(pairs: list[tuple[int, int]]) -> int | None:
    """
    Mean of (score / total * 100) over (score, total) pairs, rounded half up.
    Pairs with a total of 0 are skipped. Each attempt counts equally, however
    many questions its test had.
    """
    usable = [(s, t) for s, t in pairs if t > 0]
    if not usable:
        return None
    total = sum((Fraction(s * 100, t) for s, t in usable), Fraction(0))
    return _round_half_up(total / len(usable))


def stage_counts(raw: dict[ApplicationStatus, int]) -> list[tuple[ApplicationStatus, int]]:
    """Every status in display order, with 0 for the ones nobody is at."""
    return [(status, int(raw.get(status, 0))) for status in STAGE_ORDER]


def branch_label(branch: str | None) -> str:
    """Branch text for display; missing or blank becomes 'Not set'."""
    text = (branch or "").strip()
    return text if text else NO_BRANCH_LABEL


def branch_rows(rows: list[tuple[str | None, int, int, int]]) -> list[dict]:
    """
    Turn raw (branch, students, with_application, placed) tuples into table
    rows. Rows whose branch label is the same (None and "" both mean 'Not set')
    are merged. Sorted by student count, biggest first, then by name.
    """
    merged: dict[str, list[int]] = {}
    for branch, students, with_application, placed in rows:
        bucket = merged.setdefault(branch_label(branch), [0, 0, 0])
        bucket[0] += students
        bucket[1] += with_application
        bucket[2] += placed
    out = [
        {
            "branch": label,
            "students": s,
            "with_application": a,
            "placed": p,
            "placement_rate": percent_of(p, s),
        }
        for label, (s, a, p) in merged.items()
    ]
    out.sort(key=lambda r: (-r["students"], r["branch"].casefold()))
    return out


def student_totals(rows: list[dict]) -> dict:
    """Sum the by-branch rows into the institution-wide student numbers."""
    students = sum(r["students"] for r in rows)
    placed = sum(r["placed"] for r in rows)
    return {
        "students": students,
        "with_application": sum(r["with_application"] for r in rows),
        "placed": placed,
        "placement_rate": percent_of(placed, students),
    }
