import { Link, useParams } from "react-router-dom";
import { getDrivePipeline } from "../../api/analytics.js";
import { useLoad } from "../../hooks/useLoad.js";
import { formatRate, inPlayCount, pluralise, stageRows } from "../../utils/analytics.js";
import { cardCls, errorBoxCls, secondaryBtnCls } from "../../components/styles.js";
import BarChart from "../../components/BarChart.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import Spinner from "../../components/Spinner.jsx";
import StatCard from "../../components/StatCard.jsx";

function Report({ data }) {
  const { assessment, interviews, match } = data;
  const selected = data.stages.find((s) => s.status === "selected");

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Applicants" value={data.total_applicants} hint={inPlayCount(data.stages) + " still in play"} />
        <StatCard label="Selected" value={selected ? selected.count : 0} hint={formatRate(selected ? selected.percent_of_applicants : null) + " of applicants"} />
        <StatCard label="Interviews booked" value={interviews.slots_booked} hint={"of " + pluralise(interviews.slots_total, "slot", "slots")} />
        <StatCard label="Average match" value={formatRate(match.average)} hint={pluralise(match.scored_applicants, "scored applicant", "scored applicants")} />
      </div>

      <section className={cardCls + " p-5"} aria-labelledby="stages-heading">
        <h2 id="stages-heading" className="text-base font-semibold text-slate-900">Where applicants are now</h2>
        <p className="mb-4 mt-1 text-sm text-slate-500">
          A snapshot of each applicant's current stage, not a conversion rate. Rejected applicants are not
          attributed to the stage they were rejected at.
        </p>
        <BarChart rows={stageRows(data.stages)} ariaLabel="Applicants at each stage" />
      </section>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <section className={cardCls + " p-5"} aria-labelledby="assessment-heading">
          <h2 id="assessment-heading" className="text-base font-semibold text-slate-900">Assessment</h2>
          {assessment.exists ? (
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-slate-600">Questions</dt><dd className="font-medium text-slate-900">{assessment.question_count}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Submitted</dt><dd className="font-medium text-slate-900">{assessment.submitted}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Waiting to take it</dt><dd className="font-medium text-slate-900">{assessment.awaiting}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Average score</dt><dd className="font-medium text-slate-900">{formatRate(assessment.average_percent)}</dd></div>
            </dl>
          ) : (
            <p className="mt-3 text-sm text-slate-600">
              This drive has no assessment.{" "}
              <Link to={"/company/drives/" + data.drive_id + "/assessment"} className="font-medium text-indigo-600 hover:text-indigo-800">Create one</Link>
            </p>
          )}
        </section>

        <section className={cardCls + " p-5"} aria-labelledby="interviews-heading">
          <h2 id="interviews-heading" className="text-base font-semibold text-slate-900">Interview slots</h2>
          {interviews.slots_total > 0 ? (
            <dl className="mt-3 space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-slate-600">Offered</dt><dd className="font-medium text-slate-900">{interviews.slots_total}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Booked</dt><dd className="font-medium text-slate-900">{interviews.slots_booked}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Still open</dt><dd className="font-medium text-slate-900">{interviews.slots_open}</dd></div>
            </dl>
          ) : (
            <p className="mt-3 text-sm text-slate-600">
              No interview slots yet.{" "}
              <Link to={"/company/drives/" + data.drive_id + "/interviews"} className="font-medium text-indigo-600 hover:text-indigo-800">Add slots</Link>
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

function Analytics({ driveId }) {
  const { data, error, loading } = useLoad(() => getDrivePipeline(driveId));

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Drive analytics</h1>
          <p className="mt-1 text-sm text-slate-500">{data ? data.title : "How this drive is going."}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={"/company/drives/" + driveId + "/applicants"} className={secondaryBtnCls}>Applicants</Link>
          <Link to="/company/drives" className={secondaryBtnCls}>Back to drives</Link>
        </div>
      </div>

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <p className={errorBoxCls} role="alert">{error}</p>
      ) : data.total_applicants === 0 ? (
        <div className={cardCls}>
          <EmptyState title="No applicants yet" hint="Numbers appear here once students start applying." />
        </div>
      ) : (
        <Report data={data} />
      )}
    </div>
  );
}

export default function DriveAnalyticsPage() {
  const { driveId } = useParams();
  // key: a different drive id remounts the page, so it reloads for the new drive.
  return <Analytics key={driveId} driveId={driveId} />;
}
