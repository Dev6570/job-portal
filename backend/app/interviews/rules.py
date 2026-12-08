"""
Interview scheduling rules (Member C).

PURE module: no database, no FastAPI. The router calls these so the rules live
in one place and can be unit-tested without Postgres.
"""
from datetime import datetime, timedelta, timezone

from app.applications.status import ApplicationStatus

MIN_SLOT = timedelta(minutes=15)
MAX_SLOT = timedelta(hours=8)


def validate_slot_times(starts_at: datetime, ends_at: datetime, now: datetime) -> str | None:
    """Return a human-readable problem with a proposed slot, or None if it is fine.
    All three datetimes must be timezone-aware."""
    if ends_at <= starts_at:
        return "Slot must end after it starts"
    if starts_at <= now:
        return "Slot must start in the future"
    length = ends_at - starts_at
    if length < MIN_SLOT:
        return "Slot must be at least 15 minutes long"
    if length > MAX_SLOT:
        return "Slot must be at most 8 hours long"
    return None


def booking_problem(
    *,
    application_status: ApplicationStatus,
    application_has_booking: bool,
    slot_is_booked: bool,
    slot_starts_at: datetime,
    now: datetime,
) -> str | None:
    """Return why a student cannot book this slot with this application, or
    None if the booking is allowed. Checks run in a fixed order."""
    if application_status != ApplicationStatus.interview:
        return "You can only book an interview once your application reaches the interview stage"
    if application_has_booking:
        return "You already have an interview booked for this drive"
    if slot_is_booked:
        return "This slot has already been taken"
    if slot_starts_at <= now:
        return "This slot is in the past"
    return None


def format_when(moment: datetime) -> str:
    """ASCII, always UTC, e.g. '2026-12-10 14:30 UTC' (used in notifications)."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
