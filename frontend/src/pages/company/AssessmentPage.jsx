import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { createAssessment, getAssessmentResults, getDriveAssessment } from "../../api/assessments.js";
import { listMyDrives } from "../../api/drives.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useLoad } from "../../hooks/useLoad.js";
import {
  MAX_OPTIONS,
  MAX_QUESTIONS,
  MIN_OPTIONS,
  addDraftOption,
  buildAssessmentPayload,
  draftProblem,
  draftToQuestion,
  emptyDraft,
  formatScore,
  optionLetter,
  removeDraftOption,
  scoreTone,
} from "../../utils/assessments.js";
import { formatDate } from "../../utils/format.js";
import {
  cardCls,
  dangerSmBtnCls,
  errorBoxCls,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
  tdCls,
  thCls,
} from "../../components/styles.js";
import Badge from "../../components/Badge.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import Spinner from "../../components/Spinner.jsx";

function dash(value) {
  return value === null || value === undefined || value === "" ? "-" : value;
}

// One question with its options; the correct one is marked. Only the company
// ever sees this: the student API never sends the answers.
function QuestionPreview({ number, question, onRemove }) {
  return (
    <li className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-medium text-slate-900">{number + ". " + question.question}</p>
        {onRemove && (
          <button type="button" className={dangerSmBtnCls} onClick={onRemove}>Remove</button>
        )}
      </div>
      <ul className="mt-2 space-y-1">
        {question.options.map((option, i) => (
          <li key={i} className="flex items-center gap-2 text-sm text-slate-700">
            <span className="w-5 text-xs font-semibold text-slate-400">{optionLetter(i)}</span>
            <span>{option}</span>
            {i === question.correct_index && <Badge tone="emerald">Correct</Badge>}
          </li>
        ))}
      </ul>
    </li>
  );
}

function Builder({ driveId, onSaved }) {
  const [title, setTitle] = useState("");
  const [questions, setQuestions] = useState([]);
  const [draft, setDraft] = useState(emptyDraft());
  const [mode, setMode] = useState("edit"); // "edit" or "review"
  const [draftError, setDraftError] = useState("");
  const [saveError, setSaveError] = useState("");
  const [saving, setSaving] = useState(false);

  function setOption(index, value) {
    setDraft((d) => ({ ...d, options: d.options.map((o, i) => (i === index ? value : o)) }));
  }

  function addOption() {
    setDraft((d) => addDraftOption(d));
  }

  function removeOption(index) {
    setDraft((d) => removeDraftOption(d, index));
  }

  function handleAddQuestion(event) {
    event.preventDefault();
    const problem = draftProblem(draft);
    if (problem) {
      setDraftError(problem);
      return;
    }
    if (questions.length >= MAX_QUESTIONS) {
      setDraftError("An assessment can have at most " + MAX_QUESTIONS + " questions");
      return;
    }
    setDraftError("");
    setQuestions((qs) => [...qs, draftToQuestion(draft)]);
    setDraft(emptyDraft());
  }

  function handleReview() {
    setSaveError("");
    const built = buildAssessmentPayload({ driveId, title, questions });
    if (!built.ok) {
      setSaveError(built.error);
      return;
    }
    setMode("review");
  }

  async function handleSave() {
    setSaveError("");
    const built = buildAssessmentPayload({ driveId, title, questions });
    if (!built.ok) {
      setSaveError(built.error);
      setMode("edit");
      return;
    }
    setSaving(true);
    try {
      await createAssessment(built.payload);
      onSaved();
    } catch (err) {
      setSaveError(extractErrorMessage(err, "Could not save the assessment"));
      setSaving(false);
    }
  }

  if (mode === "review") {
    return (
      <div>
        <div className={cardCls + " mb-4 p-5"}>
          <h2 className="text-base font-semibold text-slate-900">{title.trim()}</h2>
          <p className="mt-1 text-sm text-slate-600">
            {questions.length + (questions.length === 1 ? " question" : " questions")}. Check every correct answer.
            Once saved, an assessment cannot be edited or deleted.
          </p>
        </div>
        <ol className="space-y-3">
          {questions.map((q, i) => (
            <QuestionPreview key={i} number={i + 1} question={q} />
          ))}
        </ol>
        {saveError && <p className={errorBoxCls + " mt-4"} role="alert">{saveError}</p>}
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" className={secondaryBtnCls} disabled={saving} onClick={() => setMode("edit")}>
            Back to editing
          </button>
          <button type="button" className={primaryBtnCls} disabled={saving} onClick={handleSave}>
            {saving ? "Saving..." : "Save assessment"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className={cardCls + " mb-6 p-5"}>
        <label htmlFor="asmt-title" className={labelCls}>Assessment title</label>
        <input
          id="asmt-title"
          type="text"
          className={inputCls}
          value={title}
          maxLength={200}
          placeholder="Round 1 - aptitude test"
          onChange={(e) => setTitle(e.target.value)}
        />
        <p className="mt-2 text-xs text-slate-500">
          Multiple choice, scored automatically. Only students you have shortlisted (or moved to interview) can take it,
          once each. There is no time limit.
        </p>
      </div>

      {questions.length > 0 && (
        <div className="mb-6">
          <h2 className="mb-2 text-sm font-semibold text-slate-900">
            {"Questions added (" + questions.length + " of " + MAX_QUESTIONS + ")"}
          </h2>
          <ol className="space-y-3">
            {questions.map((q, i) => (
              <QuestionPreview
                key={i}
                number={i + 1}
                question={q}
                onRemove={() => setQuestions((qs) => qs.filter((_, idx) => idx !== i))}
              />
            ))}
          </ol>
        </div>
      )}

      <form onSubmit={handleAddQuestion} className={cardCls + " p-5"} noValidate>
        <h2 className="mb-3 text-sm font-semibold text-slate-900">{"Question " + (questions.length + 1)}</h2>
        <label htmlFor="asmt-question" className={labelCls}>Question</label>
        <textarea
          id="asmt-question"
          rows={2}
          className={inputCls}
          value={draft.question}
          maxLength={500}
          onChange={(e) => setDraft((d) => ({ ...d, question: e.target.value }))}
        />

        <fieldset className="mt-4">
          <legend className={labelCls}>Options (select the correct one)</legend>
          <ul className="space-y-2">
            {draft.options.map((option, i) => (
              <li key={i} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="asmt-correct"
                  aria-label={"Option " + optionLetter(i) + " is correct"}
                  className="h-4 w-4 border-slate-300 text-indigo-600 focus:ring-indigo-500"
                  checked={draft.correct === i}
                  onChange={() => setDraft((d) => ({ ...d, correct: i }))}
                />
                <span className="w-5 text-xs font-semibold text-slate-400">{optionLetter(i)}</span>
                <input
                  type="text"
                  aria-label={"Option " + optionLetter(i)}
                  className={inputCls}
                  value={option}
                  maxLength={200}
                  onChange={(e) => setOption(i, e.target.value)}
                />
                <button
                  type="button"
                  className={secondaryBtnCls}
                  disabled={draft.options.length <= MIN_OPTIONS}
                  onClick={() => removeOption(i)}
                  aria-label={"Remove option " + optionLetter(i)}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
          <button
            type="button"
            className={secondaryBtnCls + " mt-3"}
            disabled={draft.options.length >= MAX_OPTIONS}
            onClick={addOption}
          >
            Add option
          </button>
        </fieldset>

        {draftError && <p className={errorBoxCls + " mt-4"} role="alert">{draftError}</p>}
        <div className="mt-4">
          <button type="submit" className={primaryBtnCls}>Add question</button>
        </div>
      </form>

      {saveError && <p className={errorBoxCls + " mt-4"} role="alert">{saveError}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button type="button" className={primaryBtnCls} disabled={questions.length === 0} onClick={handleReview}>
          Review and save
        </button>
        {questions.length === 0 && <span className="text-xs text-slate-500">Add at least one question first.</span>}
      </div>
    </div>
  );
}

function ResultsTable({ assessmentId }) {
  const results = useLoad(() => getAssessmentResults(assessmentId));
  const rows = results.data ? results.data.results : [];

  if (results.loading && !results.data) return <Spinner />;
  if (results.error) return <p className={errorBoxCls}>{results.error}</p>;
  if (rows.length === 0) {
    return (
      <div className={cardCls}>
        <EmptyState title="No submissions yet" hint="Scores appear here as shortlisted students finish the test." />
      </div>
    );
  }
  return (
    <div className={cardCls}>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-50">
            <tr>
              <th className={thCls}>#</th>
              <th className={thCls}>Student</th>
              <th className={thCls}>Branch</th>
              <th className={thCls}>CGPA</th>
              <th className={thCls}>Score</th>
              <th className={thCls}>Submitted</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row, i) => (
              <tr key={row.student.student_id} className="align-top transition hover:bg-slate-50/70">
                <td className={tdCls + " text-slate-500"}>{i + 1}</td>
                <td className={tdCls + " font-medium text-slate-900"}>{row.student.full_name}</td>
                <td className={tdCls}>{dash(row.student.branch)}</td>
                <td className={tdCls}>{dash(row.student.cgpa)}</td>
                <td className={tdCls}>
                  <Badge tone={scoreTone(row.percent)}>{formatScore(row)}</Badge>
                </td>
                <td className={tdCls + " whitespace-nowrap text-slate-600"}>{formatDate(row.submitted_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ExistingAssessment({ assessment }) {
  const questions = assessment.questions;
  return (
    <div>
      <div className={cardCls + " mb-6 p-5"}>
        <h2 className="text-base font-semibold text-slate-900">{assessment.title}</h2>
        <p className="mt-1 text-sm text-slate-600">
          {assessment.question_count + (assessment.question_count === 1 ? " question" : " questions") +
            ", created " + formatDate(assessment.created_at) + ". It cannot be edited."}
        </p>
      </div>

      <h2 className="mb-2 text-sm font-semibold text-slate-900">Results</h2>
      <div className="mb-6">
        <ResultsTable assessmentId={assessment.id} />
      </div>

      <details className={cardCls + " p-5"}>
        <summary className="cursor-pointer text-sm font-semibold text-slate-900">
          Questions and answer key (visible to you only)
        </summary>
        <ol className="mt-4 space-y-3">
          {questions.map((q, i) => (
            <QuestionPreview key={i} number={i + 1} question={q} />
          ))}
        </ol>
      </details>
    </div>
  );
}

function AssessmentManager({ driveId }) {
  const existing = useLoad(() => getDriveAssessment(driveId));
  const drives = useLoad(listMyDrives);
  const drive = (drives.data || []).find((d) => d.id === driveId);

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Assessment</h1>
          <p className="mt-1 text-sm text-slate-500">
            {drive ? drive.title : "An online test for students you shortlist."}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={"/company/drives/" + driveId + "/applicants"} className={secondaryBtnCls}>Applicants</Link>
          <Link to="/company/drives" className={secondaryBtnCls}>Back to drives</Link>
        </div>
      </div>

      {existing.loading && existing.data === null ? (
        <Spinner />
      ) : existing.error ? (
        <p className={errorBoxCls}>{existing.error}</p>
      ) : existing.data === null ? (
        <Builder driveId={driveId} onSaved={existing.reload} />
      ) : (
        <ExistingAssessment assessment={existing.data} />
      )}
    </div>
  );
}

export default function AssessmentPage() {
  const { driveId } = useParams();
  // key: a different drive id remounts the manager, so it reloads for the new drive.
  return <AssessmentManager key={driveId} driveId={driveId} />;
}
