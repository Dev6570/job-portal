"""
Application status machine (Member C).

PURE module: no database, no FastAPI. The router imports can_transition()
and allowed_next() so the rules live in exactly one place.

    applied -> shortlisted -> interview -> selected
       |            |             |
       +------------+-------------+--> rejected

Rules:
  * Strictly forward: no skipping a stage and no moving backwards.
  * "rejected" is allowed from any stage that is not already final.
  * "selected" and "rejected" are final: nothing may follow them.
"""
import enum


class ApplicationStatus(str, enum.Enum):
    applied = "applied"
    shortlisted = "shortlisted"
    interview = "interview"
    selected = "selected"
    rejected = "rejected"


_TRANSITIONS: dict[ApplicationStatus, tuple[ApplicationStatus, ...]] = {
    ApplicationStatus.applied: (ApplicationStatus.shortlisted, ApplicationStatus.rejected),
    ApplicationStatus.shortlisted: (ApplicationStatus.interview, ApplicationStatus.rejected),
    ApplicationStatus.interview: (ApplicationStatus.selected, ApplicationStatus.rejected),
    ApplicationStatus.selected: (),
    ApplicationStatus.rejected: (),
}


def allowed_next(current: ApplicationStatus) -> list[ApplicationStatus]:
    """Statuses an application in `current` may move to (empty if final)."""
    return list(_TRANSITIONS[current])


def is_final(current: ApplicationStatus) -> bool:
    return not _TRANSITIONS[current]


def can_transition(current: ApplicationStatus, new: ApplicationStatus) -> tuple[bool, str]:
    """Return (allowed, reason). `reason` is a short human-readable message."""
    if current == new:
        return False, "Application is already " + current.value
    if is_final(current):
        return False, "Application is already " + current.value + " and can no longer change"
    if new not in _TRANSITIONS[current]:
        options = ", ".join(s.value for s in _TRANSITIONS[current])
        return False, "Cannot move from " + current.value + " to " + new.value + " (allowed: " + options + ")"
    return True, "OK"
