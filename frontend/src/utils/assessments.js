// Pure helpers for the assessments UI. No React, no network, so they can be
// unit tested with node --test. The real rules (option counts, no duplicate
// options, one attempt, who may take it, the scoring itself) are enforced by
// the server (backend app/assessments/rules.py); the checks here only save a
// round trip and give friendlier messages. The limits below mirror the server.

export const MAX_QUESTIONS = 50;
export const MIN_OPTIONS = 2;
export const MAX_OPTIONS = 6;
export const MAX_QUESTION_LEN = 500;
export const MAX_OPTION_LEN = 200;
export const MAX_TITLE_LEN = 200;

// A blank question form. `correct` is the index of the right option, or null
// until the company picks one.
export function emptyDraft() {
  return { question: "", options: ["", ""], correct: null };
}

// Add an empty option (up to the maximum). Returns a new draft.
export function addDraftOption(draft) {
  if (draft.options.length >= MAX_OPTIONS) return draft;
  return { ...draft, options: [...draft.options, ""] };
}

// Remove option `index` (never below the minimum) and keep `correct` pointing at
// the same option: removing the correct one clears it, removing one before it
// shifts it down by one. Returns a new draft.
export function removeDraftOption(draft, index) {
  if (draft.options.length <= MIN_OPTIONS) return draft;
  if (index < 0 || index >= draft.options.length) return draft;
  let correct = draft.correct;
  if (correct === index) correct = null;
  else if (correct !== null && correct > index) correct -= 1;
  return { ...draft, options: draft.options.filter((_, i) => i !== index), correct };
}

// Returns a message if the draft is not ready to be added, else null.
export function draftProblem(draft) {
  const question = String(draft.question || "").trim();
  if (!question) return "Write the question first";
  if (question.length > MAX_QUESTION_LEN) return "The question must be at most " + MAX_QUESTION_LEN + " characters";
  const options = (draft.options || []).map((o) => String(o || "").trim());
  if (options.length < MIN_OPTIONS) return "Give at least " + MIN_OPTIONS + " options";
  if (options.length > MAX_OPTIONS) return "Give at most " + MAX_OPTIONS + " options";
  if (options.some((o) => !o)) return "Fill in every option, or remove the empty ones";
  if (options.some((o) => o.length > MAX_OPTION_LEN)) return "Each option must be at most " + MAX_OPTION_LEN + " characters";
  const seen = new Set(options.map((o) => o.toLowerCase()));
  if (seen.size !== options.length) return "Options in one question must be different from each other";
  if (!Number.isInteger(draft.correct) || draft.correct < 0 || draft.correct >= options.length) {
    return "Mark which option is the correct one";
  }
  return null;
}

// Trimmed copy of a draft, in the shape the API uses for one question.
export function draftToQuestion(draft) {
  return {
    question: String(draft.question).trim(),
    options: draft.options.map((o) => String(o).trim()),
    correct_index: draft.correct,
  };
}

// Build the POST /assessments body from the form state. `questions` are
// already in API shape (draftToQuestion output).
// Returns { ok: true, payload } or { ok: false, error }.
export function buildAssessmentPayload({ driveId, title, questions }) {
  const cleanTitle = String(title || "").trim();
  if (!cleanTitle) return { ok: false, error: "Give the assessment a title" };
  if (cleanTitle.length > MAX_TITLE_LEN) return { ok: false, error: "The title must be at most " + MAX_TITLE_LEN + " characters" };
  if (!questions || questions.length < 1) return { ok: false, error: "Add at least one question" };
  if (questions.length > MAX_QUESTIONS) return { ok: false, error: "An assessment can have at most " + MAX_QUESTIONS + " questions" };
  return { ok: true, payload: { drive_id: driveId, title: cleanTitle, questions } };
}

// answers: an object like { 0: 2, 3: 1 } mapping question number to the chosen
// option index (questions the student never touched are simply missing).
// Returns the array the API wants: one entry per question, null when skipped.
export function buildSubmitAnswers(answers, questionCount) {
  const out = [];
  for (let i = 0; i < questionCount; i += 1) {
    const value = answers ? answers[i] : undefined;
    out.push(Number.isInteger(value) ? value : null);
  }
  return out;
}

export function countAnswered(answers, questionCount) {
  return buildSubmitAnswers(answers, questionCount).filter((a) => a !== null).length;
}

// "2 / 3 (67%)"
export function formatScore(result) {
  if (!result) return "";
  return result.score + " / " + result.total_questions + " (" + result.percent + "%)";
}

export function scoreTone(percent) {
  if (percent >= 70) return "emerald";
  if (percent >= 40) return "amber";
  return "red";
}

// The pending confirmation text before a student submits.
export function submitConfirmText(answered, total) {
  const left = total - answered;
  const skipped = left > 0 ? " " + left + (left === 1 ? " question is" : " questions are") + " still unanswered and will score 0." : "";
  return "Submit your answers? You only get one attempt and cannot change them afterwards." + skipped;
}

// Letter for an option position: 0 -> "A".
export function optionLetter(index) {
  return String.fromCharCode(65 + index);
}
