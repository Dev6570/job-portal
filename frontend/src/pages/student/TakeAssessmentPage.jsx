import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getAssessmentToTake, submitAssessment } from "../../api/assessments.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useLoad } from "../../hooks/useLoad.js";
import {
  buildSubmitAnswers,
  countAnswered,
  formatScore,
  optionLetter,
  scoreTone,
  submitConfirmText,
} from "../../utils/assessments.js";
import { cardCls, errorBoxCls, primaryBtnCls, secondaryBtnCls } from "../../components/styles.js";
import Badge from "../../components/Badge.jsx";
import Spinner from "../../components/Spinner.jsx";

function BackLink() {
  return <Link to="/student/assessments" className={secondaryBtnCls}>Back to assessments</Link>;
}

function Taker({ assessmentId }) {
  const { data, error, loading } = useLoad(() => getAssessmentToTake(assessmentId));
  const [answers, setAnswers] = useState({});
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const total = data ? data.question_count : 0;
  const answered = countAnswered(answers, total);
  const inProgress = !result && answered > 0;

  // Warn before closing the tab with answers that were never submitted.
  useEffect(() => {
    if (!inProgress) return undefined;
    function warn(event) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [inProgress]);

  function choose(questionIndex, optionIndex) {
    setAnswers((a) => ({ ...a, [questionIndex]: optionIndex }));
  }

  function clear(questionIndex) {
    setAnswers((a) => {
      const next = { ...a };
      delete next[questionIndex];
      return next;
    });
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!window.confirm(submitConfirmText(answered, total))) return;
    setActionError("");
    setBusy(true);
    try {
      const res = await submitAssessment(assessmentId, buildSubmitAnswers(answers, total));
      setResult(res);
    } catch (err) {
      setActionError(extractErrorMessage(err, "Could not submit your answers"));
    } finally {
      setBusy(false);
    }
  }

  if (loading && !data) return <Spinner />;
  if (error) {
    return (
      <div>
        <p className={errorBoxCls + " mb-4"} role="alert">{error}</p>
        <BackLink />
      </div>
    );
  }

  if (result) {
    return (
      <div className={cardCls + " p-6"}>
        <h1 className="text-xl font-semibold text-slate-900">Submitted</h1>
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm text-slate-700">
          <span>Your score:</span>
          <Badge tone={scoreTone(result.percent)}>{formatScore(result)}</Badge>
        </p>
        <p className="mt-2 text-sm text-slate-500">
          The company can see your score. The answer key is never shown, and you cannot retake the test.
        </p>
        <div className="mt-4"><BackLink /></div>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{data.title}</h1>
          <p className="mt-1 text-sm text-slate-500">
            {total + (total === 1 ? " question" : " questions") + ". One attempt, no time limit."}
          </p>
        </div>
        <BackLink />
      </div>

      <ol className="space-y-4">
        {data.questions.map((q, qi) => (
          <li key={qi} className={cardCls + " p-5"}>
            <fieldset>
              <legend className="mb-3 text-sm font-medium text-slate-900">{(qi + 1) + ". " + q.question}</legend>
              <ul className="space-y-2">
                {q.options.map((option, oi) => (
                  <li key={oi}>
                    <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-700 transition hover:bg-slate-50">
                      <input
                        type="radio"
                        name={"q" + qi}
                        className="h-4 w-4 border-slate-300 text-indigo-600 focus:ring-indigo-500"
                        checked={answers[qi] === oi}
                        onChange={() => choose(qi, oi)}
                      />
                      <span className="w-5 text-xs font-semibold text-slate-400">{optionLetter(oi)}</span>
                      <span>{option}</span>
                    </label>
                  </li>
                ))}
              </ul>
              {answers[qi] !== undefined && (
                <button type="button" className="mt-2 text-xs font-medium text-indigo-600 hover:text-indigo-800" onClick={() => clear(qi)}>
                  Clear answer
                </button>
              )}
            </fieldset>
          </li>
        ))}
      </ol>

      {actionError && <p className={errorBoxCls + " mt-4"} role="alert">{actionError}</p>}
      <div className="mt-6 flex flex-wrap items-center gap-3">
        <button type="submit" className={primaryBtnCls} disabled={busy}>
          {busy ? "Submitting..." : "Submit answers"}
        </button>
        <span className="text-sm text-slate-500">{answered + " of " + total + " answered"}</span>
      </div>
    </form>
  );
}

export default function TakeAssessmentPage() {
  const { assessmentId } = useParams();
  // key: a different assessment remounts the page, so answers never carry over.
  return <Taker key={assessmentId} assessmentId={assessmentId} />;
}
