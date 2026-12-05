import { Link } from "react-router-dom";
import { listMyAssessments } from "../../api/assessments.js";
import { useLoad } from "../../hooks/useLoad.js";
import { statusLabel, statusTone } from "../../utils/applications.js";
import { formatScore, scoreTone } from "../../utils/assessments.js";
import { formatDate } from "../../utils/format.js";
import { cardCls, errorBoxCls, primarySmBtnCls, secondaryBtnCls } from "../../components/styles.js";
import Badge from "../../components/Badge.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import Spinner from "../../components/Spinner.jsx";

function AssessmentCard({ item }) {
  const { drive, result } = item;
  return (
    <li className={cardCls + " p-5"}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{item.title}</h2>
          <p className="mt-0.5 text-sm text-slate-600">{drive.title + " - " + drive.company_name}</p>
        </div>
        <Badge tone={statusTone(item.application_status)}>{statusLabel(item.application_status)}</Badge>
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        {result ? (
          <p className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
            <Badge tone={scoreTone(result.percent)}>{formatScore(result)}</Badge>
            <span className="text-slate-500">{"submitted " + formatDate(result.submitted_at)}</span>
          </p>
        ) : (
          <p className="text-sm text-slate-600">
            {item.question_count + (item.question_count === 1 ? " question" : " questions") +
              ". One attempt, no time limit."}
          </p>
        )}
        {item.can_take && (
          <Link to={"/student/assessments/" + item.assessment_id} className={primarySmBtnCls}>
            Start assessment
          </Link>
        )}
      </div>
    </li>
  );
}

export default function StudentAssessmentsPage() {
  const { data, error, loading } = useLoad(listMyAssessments);

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">My assessments</h1>
          <p className="mt-1 text-sm text-slate-500">
            Online tests appear here once a company shortlists you for a drive that has one.
          </p>
        </div>
        <Link to="/student/applications" className={secondaryBtnCls}>My applications</Link>
      </div>

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <p className={errorBoxCls}>{error}</p>
      ) : data.length === 0 ? (
        <div className={cardCls}>
          <EmptyState
            title="No assessments yet"
            hint="If a company you applied to sets an online test, it shows up here after they shortlist you."
          />
        </div>
      ) : (
        <ul className="space-y-4">
          {data.map((item) => (
            <AssessmentCard key={item.assessment_id} item={item} />
          ))}
        </ul>
      )}
    </div>
  );
}
