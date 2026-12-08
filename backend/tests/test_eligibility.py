"""Pure unit tests for the eligibility engine - no database needed."""
from types import SimpleNamespace

from app.drives.eligibility import BAD_RULES_REASON, ELIGIBLE_REASON, is_eligible


def _student(branch="CSE", cgpa=8.0, backlogs=0, batch_year=2026):
    return SimpleNamespace(branch=branch, cgpa=cgpa, backlogs=backlogs, batch_year=batch_year)


FULL_RULES = {"branches": ["CSE", "IT"], "min_cgpa": 7.5, "max_backlogs": 0, "batch_years": [2026, 2027]}


def test_student_meeting_every_rule_is_eligible():
    assert is_eligible(_student(), FULL_RULES) == (True, ELIGIBLE_REASON)


def test_empty_none_and_missing_rules_mean_no_restriction():
    s = _student(branch=None, cgpa=None, batch_year=None)
    assert is_eligible(s, {}) == (True, ELIGIBLE_REASON)
    assert is_eligible(s, None) == (True, ELIGIBLE_REASON)
    assert is_eligible(s, {"branches": [], "min_cgpa": None, "max_backlogs": None, "batch_years": []}) == (True, ELIGIBLE_REASON)


def test_wrong_branch_rejected_and_reason_lists_allowed_branches():
    ok, reason = is_eligible(_student(branch="ME"), FULL_RULES)
    assert ok is False
    assert "CSE" in reason and "IT" in reason


def test_branch_match_ignores_case_and_extra_spaces():
    assert is_eligible(_student(branch="  cse "), FULL_RULES)[0] is True
    assert is_eligible(_student(branch="Computer  Science"), {"branches": ["computer science"]})[0] is True


def test_cgpa_boundary_is_inclusive():
    assert is_eligible(_student(cgpa=7.5), FULL_RULES)[0] is True
    ok, reason = is_eligible(_student(cgpa=7.49), FULL_RULES)
    assert ok is False and "7.5" in reason


def test_zero_backlog_limit_means_none_allowed():
    ok, reason = is_eligible(_student(backlogs=1), FULL_RULES)
    assert ok is False and "No backlogs" in reason


def test_nonzero_backlog_limit():
    rules = {"max_backlogs": 2}
    assert is_eligible(_student(backlogs=2), rules)[0] is True
    ok, reason = is_eligible(_student(backlogs=3), rules)
    assert ok is False and "At most 2" in reason


def test_backlog_rule_none_means_unlimited_not_zero():
    assert is_eligible(_student(backlogs=9), {"max_backlogs": None})[0] is True


def test_batch_year_rule():
    assert is_eligible(_student(batch_year=2027), FULL_RULES)[0] is True
    ok, reason = is_eligible(_student(batch_year=2028), FULL_RULES)
    assert ok is False and "2026" in reason and "2027" in reason


def test_all_failures_reported_together():
    ok, reason = is_eligible(_student(branch="ME", cgpa=5.0, backlogs=4, batch_year=2030), FULL_RULES)
    assert ok is False
    assert reason.count(";") == 3  # four failed rules, joined by "; "


def test_missing_student_data_fails_closed_only_for_rules_that_need_it():
    # No CGPA rule -> a missing CGPA does not matter.
    assert is_eligible(_student(cgpa=None), {"branches": ["CSE"]})[0] is True
    # CGPA rule present -> missing CGPA is ineligible, and says why.
    ok, reason = is_eligible(_student(cgpa=None), {"min_cgpa": 7})
    assert ok is False and "not set" in reason and "7" in reason
    ok, reason = is_eligible(_student(branch=None), {"branches": ["CSE"]})
    assert ok is False and "not set" in reason
    ok, reason = is_eligible(_student(batch_year=None), {"batch_years": [2026]})
    assert ok is False and "not set" in reason


def test_reason_never_leaks_the_students_actual_values():
    ok, reason = is_eligible(_student(cgpa=6.123, backlogs=7), {"min_cgpa": 8, "max_backlogs": 0})
    assert ok is False
    assert "6.123" not in reason and "7" not in reason.replace("7.5", "")


def test_misconfigured_rules_fail_closed_instead_of_crashing():
    assert is_eligible(_student(), {"min_cgpa": "abc"}) == (False, BAD_RULES_REASON)
    assert is_eligible(_student(), {"batch_years": ["x"]}) == (False, BAD_RULES_REASON)
    assert is_eligible(_student(), ["not", "a", "dict"]) == (False, BAD_RULES_REASON)


def test_unknown_rule_keys_are_ignored_by_the_engine():
    # The API rejects unknown keys on write; the engine itself just ignores them.
    assert is_eligible(_student(), {"favourite_colour": "blue"})[0] is True
