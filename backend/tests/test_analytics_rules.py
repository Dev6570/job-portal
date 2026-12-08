"""Pure unit tests for the analytics arithmetic - no database needed."""
from app.analytics.rules import (
    NO_BRANCH_LABEL,
    STAGE_ORDER,
    average,
    average_percent,
    branch_label,
    branch_rows,
    percent_of,
    stage_counts,
    student_totals,
)
from app.applications.status import ApplicationStatus as S


# ---------- percent_of ----------

def test_percent_of_rounds_half_up():
    assert percent_of(1, 2) == 50
    assert percent_of(1, 3) == 33
    assert percent_of(2, 3) == 67
    assert percent_of(1, 8) == 13  # 12.5 -> 13
    assert percent_of(3, 8) == 38  # 37.5 -> 38
    assert percent_of(5, 5) == 100


def test_percent_of_zero_part_is_zero_but_zero_whole_is_no_data():
    assert percent_of(0, 5) == 0
    assert percent_of(0, 0) is None
    assert percent_of(3, 0) is None


# ---------- average ----------

def test_average_rounds_half_up():
    assert average([50, 51]) == 51  # 50.5 -> 51
    assert average([1, 2]) == 2  # 1.5 -> 2
    assert average([0, 0, 1]) == 0
    assert average([100]) == 100


def test_average_of_nothing_is_none_not_zero():
    assert average([]) is None
    assert average([0]) == 0


# ---------- average_percent ----------

def test_average_percent_weights_each_attempt_equally():
    # 1/2 = 50% and 1/3 = 33.3%: mean 41.67 -> 42 (not 2/5 = 40%).
    assert average_percent([(1, 2), (1, 3)]) == 42
    assert average_percent([(3, 3), (0, 4)]) == 50


def test_average_percent_handles_empty_and_zero_totals():
    assert average_percent([]) is None
    assert average_percent([(0, 0)]) is None
    assert average_percent([(0, 0), (2, 4)]) == 50  # the broken pair is skipped


def test_average_percent_full_and_zero_marks():
    assert average_percent([(4, 4)]) == 100
    assert average_percent([(0, 4)]) == 0


# ---------- stage_counts ----------

def test_stage_counts_lists_every_status_in_display_order_with_zero_fill():
    rows = stage_counts({S.interview: 2, S.rejected: 1})
    assert [s for s, _ in rows] == list(STAGE_ORDER)
    assert dict(rows) == {S.applied: 0, S.shortlisted: 0, S.interview: 2, S.selected: 0, S.rejected: 1}


def test_stage_order_is_the_happy_path_then_the_exit():
    assert STAGE_ORDER == (S.applied, S.shortlisted, S.interview, S.selected, S.rejected)
    assert set(STAGE_ORDER) == set(S)  # nothing forgotten if a status is ever added


def test_stage_counts_of_nothing_is_all_zero():
    assert [c for _, c in stage_counts({})] == [0, 0, 0, 0, 0]


# ---------- branch labels and rows ----------

def test_branch_label_names_missing_and_blank_branches():
    assert branch_label("CSE") == "CSE"
    assert branch_label("  ECE ") == "ECE"
    assert branch_label(None) == NO_BRANCH_LABEL
    assert branch_label("") == NO_BRANCH_LABEL
    assert branch_label("   ") == NO_BRANCH_LABEL


def test_branch_rows_merge_missing_branches_and_compute_rates():
    rows = branch_rows([("CSE", 10, 8, 4), (None, 2, 0, 0), ("  ", 1, 1, 1), ("ECE", 10, 5, 5)])
    assert rows == [
        {"branch": "CSE", "students": 10, "with_application": 8, "placed": 4, "placement_rate": 40},
        {"branch": "ECE", "students": 10, "with_application": 5, "placed": 5, "placement_rate": 50},
        {"branch": "Not set", "students": 3, "with_application": 1, "placed": 1, "placement_rate": 33},
    ]


def test_branch_rows_sort_biggest_first_then_by_name():
    rows = branch_rows([("ME", 1, 0, 0), ("CE", 5, 0, 0), ("AE", 5, 0, 0)])
    assert [r["branch"] for r in rows] == ["AE", "CE", "ME"]


def test_branch_rows_empty_branch_has_no_rate():
    rows = branch_rows([("CSE", 0, 0, 0)])
    assert rows[0]["placement_rate"] is None


def test_branch_rows_of_nothing_is_empty():
    assert branch_rows([]) == []


# ---------- totals ----------

def test_student_totals_sum_the_branch_rows():
    rows = branch_rows([("CSE", 10, 8, 4), ("ECE", 10, 5, 5)])
    assert student_totals(rows) == {"students": 20, "with_application": 13, "placed": 9, "placement_rate": 45}


def test_student_totals_of_no_students_has_no_rate():
    assert student_totals([]) == {"students": 0, "with_application": 0, "placed": 0, "placement_rate": None}


def test_placed_never_exceeds_students_in_a_consistent_table():
    rows = branch_rows([("CSE", 3, 3, 3), ("ECE", 4, 2, 1)])
    t = student_totals(rows)
    assert t["placed"] <= t["with_application"] <= t["students"]
