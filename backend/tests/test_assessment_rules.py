"""Pure unit tests for the assessment rules - no database needed."""
from app.applications.status import ApplicationStatus as S
from app.assessments.rules import (
    MAX_OPTIONS,
    MAX_QUESTIONS,
    answers_problem,
    can_take,
    percent,
    question_problem,
    questions_problem,
    score_answers,
    stage_problem,
)


def _q(correct=1, options=("A", "B", "C", "D"), text="What is 1 + 1?"):
    return {"question": text, "options": list(options), "correct_index": correct}


# ---------- who may take it ----------

def test_only_shortlisted_and_interview_may_take_it():
    assert can_take(S.shortlisted) is True
    assert can_take(S.interview) is True
    assert can_take(S.applied) is False
    assert can_take(S.selected) is False
    assert can_take(S.rejected) is False


def test_stage_problem_explains_why():
    assert stage_problem(S.shortlisted) is None
    assert stage_problem(S.interview) is None
    assert "shortlists" in stage_problem(S.applied)
    assert "closed" in stage_problem(S.rejected)
    assert "closed" in stage_problem(S.selected)


# ---------- one question ----------

def test_good_question_is_accepted():
    assert question_problem("Q?", ["a", "b"], 0) is None
    assert question_problem("Q?", ["a", "b", "c", "d", "e", "f"], 5) is None


def test_blank_question_is_rejected():
    assert question_problem("   ", ["a", "b"], 0) is not None


def test_too_long_question_is_rejected():
    assert question_problem("x" * 501, ["a", "b"], 0) is not None
    assert question_problem("x" * 500, ["a", "b"], 0) is None


def test_option_count_must_be_between_two_and_six():
    assert question_problem("Q?", ["a"], 0) is not None
    assert question_problem("Q?", [], 0) is not None
    assert question_problem("Q?", [str(i) for i in range(MAX_OPTIONS + 1)], 0) is not None


def test_blank_or_overlong_option_is_rejected():
    assert question_problem("Q?", ["a", "  "], 0) is not None
    assert question_problem("Q?", ["a", "x" * 201], 0) is not None


def test_duplicate_options_are_rejected_ignoring_case_and_spaces():
    assert question_problem("Q?", ["Yes", "yes "], 0) is not None
    assert question_problem("Q?", ["Yes", "No"], 0) is None


def test_correct_index_must_point_at_an_option():
    assert question_problem("Q?", ["a", "b"], -1) is not None
    assert question_problem("Q?", ["a", "b"], 2) is not None
    assert question_problem("Q?", ["a", "b"], 1) is None


# ---------- the question list ----------

def test_question_list_needs_between_one_and_fifty():
    assert questions_problem([]) is not None
    assert questions_problem([_q()]) is None
    assert questions_problem([_q() for _ in range(MAX_QUESTIONS)]) is None
    assert questions_problem([_q() for _ in range(MAX_QUESTIONS + 1)]) is not None


def test_question_list_error_names_the_bad_question():
    msg = questions_problem([_q(), _q(), _q(correct=9)])
    assert msg is not None and msg.startswith("Question 3:")


# ---------- answer sheet ----------

def test_answer_count_must_match_question_count():
    qs = [_q(), _q()]
    assert answers_problem([0], qs) is not None
    assert answers_problem([0, 1, 2], qs) is not None
    assert answers_problem([0, 1], qs) is None


def test_skipped_answers_are_allowed():
    assert answers_problem([None, None], [_q(), _q()]) is None


def test_answer_must_be_a_valid_option_index():
    qs = [_q(options=("A", "B"), correct=0)]
    assert answers_problem([2], qs) is not None
    assert answers_problem([-1], qs) is not None
    assert answers_problem([1], qs) is None


# ---------- scoring ----------

def test_all_correct_scores_full_marks():
    qs = [_q(correct=0), _q(correct=2), _q(correct=3)]
    assert score_answers([0, 2, 3], qs) == 3


def test_all_wrong_scores_zero():
    qs = [_q(correct=0), _q(correct=2)]
    assert score_answers([1, 0], qs) == 0


def test_skipped_scores_zero_and_mixed_counts_only_the_correct():
    qs = [_q(correct=0), _q(correct=2), _q(correct=3)]
    assert score_answers([0, None, 1], qs) == 1


def test_index_zero_is_a_real_answer_not_a_skip():
    # Guards against a falsy-zero bug: `if a` would wrongly drop answer 0.
    assert score_answers([0], [_q(correct=0)]) == 1


# ---------- percentage ----------

def test_percent_rounds_half_up():
    assert percent(0, 4) == 0
    assert percent(4, 4) == 100
    assert percent(1, 3) == 33
    assert percent(2, 3) == 67
    assert percent(1, 8) == 13
    assert percent(1, 2) == 50


def test_percent_with_no_questions_is_zero():
    assert percent(0, 0) == 0
