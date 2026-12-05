import test from "node:test";
import assert from "node:assert/strict";
import {
  MAX_OPTIONS,
  addDraftOption,
  removeDraftOption,
  MAX_QUESTIONS,
  buildAssessmentPayload,
  buildSubmitAnswers,
  countAnswered,
  draftProblem,
  draftToQuestion,
  emptyDraft,
  formatScore,
  optionLetter,
  scoreTone,
  submitConfirmText,
} from "./assessments.js";

const good = () => ({ question: "2 + 2 ?", options: ["3", "4"], correct: 1 });

test("a fresh draft starts with two empty options and no correct answer", () => {
  const d = emptyDraft();
  assert.deepEqual(d, { question: "", options: ["", ""], correct: null });
  assert.notEqual(emptyDraft().options, d.options); // not a shared array
});

test("a good draft has no problem", () => {
  assert.equal(draftProblem(good()), null);
  assert.equal(draftProblem({ question: "Q", options: ["a", "b", "c", "d", "e", "f"], correct: 5 }), null);
});

test("blank question, missing options and missing correct answer are caught", () => {
  assert.match(draftProblem({ ...good(), question: "   " }), /question/i);
  assert.match(draftProblem({ ...good(), options: ["only"], correct: 0 }), /at least 2/);
  assert.match(draftProblem({ ...good(), options: ["a", ""], correct: 0 }), /every option/);
  assert.match(draftProblem({ ...good(), correct: null }), /correct/);
});

test("option count above the maximum is caught", () => {
  const seven = Array.from({ length: MAX_OPTIONS + 1 }, (_, i) => "o" + i);
  assert.match(draftProblem({ question: "Q", options: seven, correct: 0 }), /at most 6/);
});

test("duplicate options are caught ignoring case and spaces", () => {
  assert.match(draftProblem({ question: "Q", options: ["Yes", " yes "], correct: 0 }), /different/);
});

test("correct index must point at an option", () => {
  assert.match(draftProblem({ ...good(), correct: 2 }), /correct/);
  assert.match(draftProblem({ ...good(), correct: -1 }), /correct/);
  assert.match(draftProblem({ ...good(), correct: "1" }), /correct/); // a string is not an index
});

test("index 0 is a valid correct answer (not treated as missing)", () => {
  assert.equal(draftProblem({ question: "Q", options: ["a", "b"], correct: 0 }), null);
});

test("long question and long option are caught", () => {
  assert.match(draftProblem({ ...good(), question: "x".repeat(501) }), /500/);
  assert.match(draftProblem({ question: "Q", options: ["a", "x".repeat(201)], correct: 0 }), /200/);
});

test("draftToQuestion trims text and uses the API field names", () => {
  const q = draftToQuestion({ question: "  Q?  ", options: [" a ", "b "], correct: 1 });
  assert.deepEqual(q, { question: "Q?", options: ["a", "b"], correct_index: 1 });
});

test("buildAssessmentPayload trims the title and keeps the questions", () => {
  const questions = [draftToQuestion(good())];
  const built = buildAssessmentPayload({ driveId: "d1", title: "  Round 1  ", questions });
  assert.equal(built.ok, true);
  assert.deepEqual(built.payload, { drive_id: "d1", title: "Round 1", questions });
});

test("buildAssessmentPayload refuses a blank title, no questions, or too many", () => {
  const q = draftToQuestion(good());
  assert.equal(buildAssessmentPayload({ driveId: "d", title: "  ", questions: [q] }).ok, false);
  assert.equal(buildAssessmentPayload({ driveId: "d", title: "T", questions: [] }).ok, false);
  assert.equal(buildAssessmentPayload({ driveId: "d", title: "T" }).ok, false);
  const many = Array.from({ length: MAX_QUESTIONS + 1 }, () => q);
  assert.equal(buildAssessmentPayload({ driveId: "d", title: "T", questions: many }).ok, false);
  assert.equal(buildAssessmentPayload({ driveId: "d", title: "x".repeat(201), questions: [q] }).ok, false);
});

test("buildSubmitAnswers gives one entry per question with null for skipped", () => {
  assert.deepEqual(buildSubmitAnswers({ 0: 2, 2: 0 }, 4), [2, null, 0, null]);
  assert.deepEqual(buildSubmitAnswers({}, 2), [null, null]);
  assert.deepEqual(buildSubmitAnswers(undefined, 2), [null, null]);
  assert.deepEqual(buildSubmitAnswers({ 0: 1 }, 0), []);
});

test("answer 0 is a real answer, not a skip", () => {
  assert.deepEqual(buildSubmitAnswers({ 0: 0 }, 1), [0]);
  assert.equal(countAnswered({ 0: 0 }, 1), 1);
});

test("non-integer values are sent as skipped, never as garbage", () => {
  assert.deepEqual(buildSubmitAnswers({ 0: "1", 1: true, 2: 1.5, 3: null }, 4), [null, null, null, null]);
});

test("countAnswered ignores answers for questions that do not exist", () => {
  assert.equal(countAnswered({ 0: 1, 1: 1, 9: 1 }, 2), 2);
});

test("formatScore and scoreTone", () => {
  assert.equal(formatScore({ score: 2, total_questions: 3, percent: 67 }), "2 / 3 (67%)");
  assert.equal(formatScore(null), "");
  assert.equal(scoreTone(100), "emerald");
  assert.equal(scoreTone(70), "emerald");
  assert.equal(scoreTone(69), "amber");
  assert.equal(scoreTone(40), "amber");
  assert.equal(scoreTone(39), "red");
  assert.equal(scoreTone(0), "red");
});

test("submitConfirmText warns about unanswered questions", () => {
  assert.match(submitConfirmText(3, 3), /one attempt/);
  assert.doesNotMatch(submitConfirmText(3, 3), /unanswered/);
  assert.match(submitConfirmText(2, 3), /1 question is still unanswered/);
  assert.match(submitConfirmText(0, 3), /3 questions are still unanswered/);
});

test("optionLetter", () => {
  assert.equal(optionLetter(0), "A");
  assert.equal(optionLetter(5), "F");
});

test("addDraftOption appends an empty option and stops at the maximum", () => {
  let d = { question: "Q", options: ["a", "b"], correct: 1 };
  d = addDraftOption(d);
  assert.deepEqual(d.options, ["a", "b", ""]);
  assert.equal(d.correct, 1);
  for (let i = 0; i < 10; i += 1) d = addDraftOption(d);
  assert.equal(d.options.length, MAX_OPTIONS);
});

test("removeDraftOption keeps the correct answer pointing at the same option", () => {
  const base = { question: "Q", options: ["a", "b", "c", "d"], correct: 2 };
  assert.deepEqual(removeDraftOption(base, 0), { question: "Q", options: ["b", "c", "d"], correct: 1 }); // before: shifts down
  assert.deepEqual(removeDraftOption(base, 3), { question: "Q", options: ["a", "b", "c"], correct: 2 }); // after: unchanged
  assert.deepEqual(removeDraftOption(base, 2), { question: "Q", options: ["a", "b", "d"], correct: null }); // the correct one: cleared
});

test("removeDraftOption never goes below two options and ignores bad indexes", () => {
  const two = { question: "Q", options: ["a", "b"], correct: 0 };
  assert.equal(removeDraftOption(two, 0), two);
  const three = { question: "Q", options: ["a", "b", "c"], correct: null };
  assert.equal(removeDraftOption(three, 7), three);
  assert.equal(removeDraftOption(three, -1), three);
  assert.deepEqual(removeDraftOption(three, 1).options, ["a", "c"]);
  assert.equal(removeDraftOption(three, 1).correct, null);
});

test("add/remove do not mutate the draft they are given", () => {
  const d = Object.freeze({ question: "Q", options: Object.freeze(["a", "b", "c"]), correct: 1 });
  addDraftOption(d);
  removeDraftOption(d, 0);
  assert.deepEqual(d.options, ["a", "b", "c"]);
});
