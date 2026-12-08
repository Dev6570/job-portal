import { Link } from "react-router-dom";
import { listMyApplications } from "../../api/applications.js";
import { useLoad } from "../../hooks/useLoad.js";
import { statusLabel, statusTone } from "../../utils/applications.js";
import { formatDate } from "../../utils/format.js";
import { formatMatch, matchTone } from "../../utils/resume.js";
import { cardCls, errorBoxCls, secondaryBtnCls } from "../../components/styles.js";
import Badge from "../../components/Badge.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import PipelineSteps from "../../components/PipelineSteps.jsx";
import Spinner from "../../components/Spinner.jsx";

function ApplicationCard({ application }) {
  const { drive } = application;
  return (
    <li className={cardCls + " p-5"}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{drive.title}</h2>
          <p className="mt-0.5 text-sm text-slate-600">{drive.company_name}</p>
        </div>
        <Badge tone={statusTone(application.status)}>{statusLabel(application.status)}</Badge>
      </div>

      <p className="mt-3 text-sm text-slate-600">
        <Badge tone="indigo" className="mr-2">{drive.type}</Badge>
        {drive.ctc_or_stipend ? drive.ctc_or_stipend + " - " : ""}
        Applied {formatDate(application.applied_at)}
        {application.updated_at !== application.applied_at && (
          <span className="text-slate-400"> - updated {formatDate(application.updated_at)}</span>
        )}
      </p>
      {application.match_score !== null && application.match_score !== undefined && (
        <p className="mt-2 text-sm text-slate-600">
          <Badge tone={matchTone(application.match_score)} className="mr-2 normal-case">
            {"Skills match " + formatMatch(application.match_score)}
          </Badge>
          of the skills this company asked for appear in your resume.
        </p>
      )}

      <div className="mt-5">
        {application.status === "rejected" ? (
          <p className="text-sm text-slate-600">This application was not taken forward.</p>
        ) : (
          <PipelineSteps status={application.status} />
        )}
        {application.status === "interview" && (
          <p className="mt-4 text-sm">
            <Link to="/student/interviews" className="font-medium text-indigo-600 hover:text-indigo-800">
              Pick an interview time
            </Link>
          </p>
        )}
      </div>
    </li>
  );
}

export default function StudentApplicationsPage() {
  const { data, error, loading } = useLoad(listMyApplications);

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">My applications</h1>
          <p className="mt-1 text-sm text-slate-500">Where each of your applications stands.</p>
        </div>
        <Link to="/student/drives" className={secondaryBtnCls}>Browse drives</Link>
      </div>

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <p className={errorBoxCls}>{error}</p>
      ) : data.length === 0 ? (
        <div className={cardCls}>
          <EmptyState title="No applications yet" hint="Apply to an eligible drive and it will show up here." />
        </div>
      ) : (
        <ul className="space-y-4">
          {data.map((application) => <ApplicationCard key={application.id} application={application} />)}
        </ul>
      )}
    </div>
  );
}
