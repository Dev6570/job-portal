"""Pure unit tests for the application status machine - no database needed."""
import itertools

from app.applications.status import ApplicationStatus as S
from app.applications.status import allowed_next, can_transition, is_final

ALL = list(S)

LEGAL = {
    (S.applied, S.shortlisted),
    (S.applied, S.rejected),
    (S.shortlisted, S.interview),
    (S.shortlisted, S.rejected),
    (S.interview, S.selected),
    (S.interview, S.rejected),
}


def test_every_legal_transition_is_allowed():
    for current, new in LEGAL:
        ok, _ = can_transition(current, new)
        assert ok, (current, new)


def test_every_other_pair_is_rejected():
    for current, new in itertools.product(ALL, ALL):
        if (current, new) in LEGAL:
            continue
        ok, reason = can_transition(current, new)
        assert ok is False, (current, new)
        assert reason


def test_no_skipping_stages():
    assert can_transition(S.applied, S.interview)[0] is False
    assert can_transition(S.applied, S.selected)[0] is False
    assert can_transition(S.shortlisted, S.selected)[0] is False


def test_no_moving_backwards():
    assert can_transition(S.interview, S.shortlisted)[0] is False
    assert can_transition(S.shortlisted, S.applied)[0] is False


def test_final_states_cannot_change():
    for final in (S.selected, S.rejected):
        assert is_final(final)
        assert allowed_next(final) == []
        for new in ALL:
            assert can_transition(final, new)[0] is False


def test_same_status_is_not_a_transition():
    for status in ALL:
        ok, reason = can_transition(status, status)
        assert ok is False
        assert "already" in reason


def test_rejected_reachable_from_every_non_final_state():
    for status in (S.applied, S.shortlisted, S.interview):
        assert S.rejected in allowed_next(status)


def test_allowed_next_matches_can_transition():
    for current in ALL:
        expected = [new for new in ALL if can_transition(current, new)[0]]
        assert sorted(s.value for s in allowed_next(current)) == sorted(s.value for s in expected)
