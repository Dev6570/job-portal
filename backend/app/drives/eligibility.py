"""
Eligibility engine for drives (Member B).

is_eligible() is a PURE function: no database, no FastAPI, no I/O. Give it a
student-like object and a rules dict, get back (eligible, reason). Other
modules (e.g. applications) should import and reuse it rather than copy it:

    from app.drives.eligibility import is_eligible
    ok, reason = is_eligible(student, drive.eligibility_rules_json)

Rules shape (every key optional; a missing / None / empty rule means "no
restriction" for that dimension):

    {
        "branches":     ["CSE", "IT"],   # student's branch must be in this list
        "min_cgpa":     7.5,             # student's CGPA must be >= this
        "max_backlogs": 0,               # student's backlogs must be <= this
        "batch_years":  [2026, 2027],    # student's batch year must be in this list
    }

Note max_backlogs = 0 means "no backlogs allowed", which is different from
max_backlogs = None ("no limit").

Fail-closed on missing student data: if a drive restricts on a field the
student has not filled in on their profile (e.g. CGPA is None), the student is
NOT eligible, and the reason says to complete the profile. Silently treating
unknown as "passes" would let incomplete profiles through.

Reasons describe the drive's requirement, never the student's actual values,
so a reason is safe to show to the student and to the posting company.
"""

from typing import Any

ELIGIBLE_REASON = "Eligible"
BAD_RULES_REASON = "Eligibility rules for this drive are misconfigured"


def _norm(text: Any) -> str:
    """Case-insensitive, whitespace-tolerant comparison key for branch names."""
    return " ".join(str(text).split()).casefold()


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    # A bare scalar like "CSE" is treated as a one-item list.
    return [value]


def _fmt_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def is_eligible(student: Any, rules: dict | None) -> tuple[bool, str]:
    """
    Decide whether `student` may apply under `rules`.

    `student` only needs the attributes: branch, cgpa, backlogs, batch_year
    (a SQLAlchemy Student row works, and so does a SimpleNamespace in tests).

    Returns (eligible, reason). When ineligible, reason lists EVERY failed
    rule, joined with "; ", so the UI can explain it in one go.
    """
    if rules is None:
        rules = {}
    if not isinstance(rules, dict):
        return False, BAD_RULES_REASON

    failures: list[str] = []

    # --- branch ---
    allowed_branches = [b for b in _as_list(rules.get("branches")) if str(b).strip()]
    if allowed_branches:
        label = ", ".join(str(b).strip() for b in allowed_branches)
        student_branch = getattr(student, "branch", None)
        if student_branch is None or not str(student_branch).strip():
            failures.append("Your branch is not set on your profile (open to: " + label + ")")
        elif _norm(student_branch) not in {_norm(b) for b in allowed_branches}:
            failures.append("Open to branches: " + label + " only")

    # --- minimum CGPA ---
    min_cgpa = rules.get("min_cgpa")
    if min_cgpa is not None:
        try:
            min_cgpa_value = float(min_cgpa)
        except (TypeError, ValueError):
            return False, BAD_RULES_REASON
        student_cgpa = getattr(student, "cgpa", None)
        if student_cgpa is None:
            failures.append("Your CGPA is not set on your profile (minimum " + _fmt_number(min_cgpa_value) + " required)")
        elif float(student_cgpa) < min_cgpa_value:
            failures.append("Minimum CGPA " + _fmt_number(min_cgpa_value) + " required")

    # --- maximum backlogs ---
    max_backlogs = rules.get("max_backlogs")
    if max_backlogs is not None:
        try:
            max_backlogs_value = int(max_backlogs)
        except (TypeError, ValueError):
            return False, BAD_RULES_REASON
        student_backlogs = getattr(student, "backlogs", None)
        if student_backlogs is None:
            failures.append("Your backlog count is not set on your profile")
        elif int(student_backlogs) > max_backlogs_value:
            if max_backlogs_value == 0:
                failures.append("No backlogs allowed")
            else:
                failures.append("At most " + str(max_backlogs_value) + " backlogs allowed")

    # --- batch year ---
    allowed_years_raw = _as_list(rules.get("batch_years"))
    if allowed_years_raw:
        try:
            allowed_years = {int(y) for y in allowed_years_raw}
        except (TypeError, ValueError):
            return False, BAD_RULES_REASON
        label = ", ".join(str(y) for y in sorted(allowed_years))
        student_year = getattr(student, "batch_year", None)
        if student_year is None:
            failures.append("Your batch year is not set on your profile (open to: " + label + ")")
        elif int(student_year) not in allowed_years:
            failures.append("Open to batch years: " + label + " only")

    if failures:
        return False, "; ".join(failures)
    return True, ELIGIBLE_REASON
