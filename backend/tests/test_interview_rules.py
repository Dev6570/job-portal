"""Pure unit tests for the interview scheduling rules - no database needed."""
from datetime import datetime, timedelta, timezone

from app.applications.status import ApplicationStatus as S
from app.interviews.rules import booking_problem, format_when, validate_slot_times

NOW = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
START = NOW + timedelta(days=1)


def _book(**over):
    args = dict(
        application_status=S.interview,
        application_has_booking=False,
        slot_is_booked=False,
        slot_starts_at=START,
        now=NOW,
    )
    args.update(over)
    return booking_problem(**args)


def test_good_slot_is_accepted():
    assert validate_slot_times(START, START + timedelta(minutes=30), NOW) is None


def test_slot_must_end_after_it_starts():
    assert validate_slot_times(START, START, NOW) is not None
    assert validate_slot_times(START, START - timedelta(minutes=30), NOW) is not None


def test_slot_must_start_in_the_future():
    assert validate_slot_times(NOW, NOW + timedelta(minutes=30), NOW) is not None
    assert validate_slot_times(NOW - timedelta(hours=1), NOW + timedelta(minutes=30), NOW) is not None


def test_slot_length_limits_are_inclusive():
    assert validate_slot_times(START, START + timedelta(minutes=14), NOW) is not None
    assert validate_slot_times(START, START + timedelta(minutes=15), NOW) is None
    assert validate_slot_times(START, START + timedelta(hours=8), NOW) is None
    assert validate_slot_times(START, START + timedelta(hours=8, minutes=1), NOW) is not None


def test_booking_allowed_only_at_interview_stage():
    assert _book() is None
    for stage in S:
        if stage != S.interview:
            assert _book(application_status=stage) is not None


def test_booking_blocked_when_application_already_has_one():
    assert "already have" in _book(application_has_booking=True)


def test_booking_blocked_when_slot_taken():
    assert "taken" in _book(slot_is_booked=True)


def test_booking_blocked_for_past_slot():
    assert "past" in _book(slot_starts_at=NOW)
    assert "past" in _book(slot_starts_at=NOW - timedelta(hours=1))


def test_stage_is_checked_before_everything_else():
    msg = _book(application_status=S.selected, application_has_booking=True, slot_is_booked=True)
    assert "interview stage" in msg


def test_format_when_is_ascii_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    text = format_when(datetime(2026, 12, 10, 20, 0, tzinfo=ist))
    assert text == "2026-12-10 14:30 UTC"
    assert text.isascii()
