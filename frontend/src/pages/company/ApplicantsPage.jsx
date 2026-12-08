import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { listDriveApplications, updateApplicationStatus } from "../../api/applications.js";
import { listMyDrives } from "../../api/drives.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useLoad } from "../../hooks/useLoad.js";
import {
  actionLabel,
  ALL_STATUSES,
  countByStatus,
  hasMatchScores,
  statusLabel,
  statusTone,
} from "../../utils/applications.js";
import { formatDate } from "../../utils/format.js";
import {
  cardCls,
  dangerSmBtnCls,
  errorBoxCls,
  primarySmBtnCls,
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

function ApplicantsList({ driveId }) {
  const applicants = useLoad(() => listDriveApplications(driveId));
  const drives = useLoad(listMyDrives);
  const [busyId, setBusyId] = useState(null);
  const [actionError, setActionError] = useState("");

  const drive = (drives.data || []).find((d) => d.id === driveId);
  const rows = applicants.data || [];
  const counts = countByStatus(rows);
  const showMatch = hasMatchScores(rows);

  async function handleMove(row, next) {
    if (next === "rejected" && !window.confirm("Reject " + row.student.full_name + "? This cannot be undone.")) {
      return;
    }
    setActionError("");
    setBusyId(row.id);
    try {
      await updateApplicationStatus(row.id, next);
    } catch (err) {
      setActionError(extractErrorMessage(err, "Could not update status"));
    } finally {
      setBusyId(null);
      // Reload on success and on failure, so the buttons always match the server.
      applicants.reload();
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Applicants</h1>
          <p className="mt-1 text-sm text-slate-500">{drive ? drive.title : "Students who applied to this drive."}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={"/company/drives/" + driveId + "/interviews"} className={secondaryBtnCls}>Interview slots</Link>
          <Link to={"/company/drives/" + driveId + "/assessment"} className={secondaryBtnCls}>Assessment</Link>
          <Link to={"/company/drives/" + driveId + "/analytics"} className={secondaryBtnCls}>Analytics</Link>
          <Link to="/company/drives" className={secondaryBtnCls}>Back to drives</Link>
        </div>
      </div>

      {actionError && <p className={errorBoxCls + " mb-3"} role="alert">{actionError}</p>}

      {applicants.loading && !applicants.data ? (
        <Spinner />
      ) : applicants.error ? (
        <p className={errorBoxCls}>{applicants.error}</p>
      ) : rows.length === 0 ? (
        <div className={cardCls}>
          <EmptyState title="No applicants yet" hint="Eligible students will appear here as they apply." />
        </div>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-2">
            {ALL_STATUSES.map((status) => (
              <Badge key={status} tone={counts[status] > 0 ? statusTone(status) : "slate"}>
                {statusLabel(status) + " " + counts[status]}
              </Badge>
            ))}
          </div>
          <div className={cardCls}>
            <div className="overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th className={thCls}>Student</th>
                    <th className={thCls}>Branch</th>
                    <th className={thCls}>CGPA</th>
                    <th className={thCls}>Backlogs</th>
                    <th className={thCls}>Batch</th>
                    <th className={thCls}>Applied</th>
                    {showMatch && <th className={thCls}>Match</th>}
                    <th className={thCls}>Status</th>
                    <th className={thCls} />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((row) => (
                    <tr key={row.id} className="align-top transition hover:bg-slate-50/70">
                      <td className={tdCls + " font-medium text-slate-900"}>{row.student.full_name}</td>
                      <td className={tdCls}>{dash(row.student.branch)}</td>
                      <td className={tdCls}>{dash(row.student.cgpa)}</td>
                      <td className={tdCls}>{dash(row.student.backlogs)}</td>
                      <td className={tdCls}>{dash(row.student.batch_year)}</td>
                      <td className={tdCls + " whitespace-nowrap text-slate-600"}>{formatDate(row.applied_at)}</td>
                      {showMatch && <td className={tdCls}>{row.match_score === null ? "-" : row.match_score + "%"}</td>}
                      <td className={tdCls}><Badge tone={statusTone(row.status)}>{statusLabel(row.status)}</Badge></td>
                      <td className={tdCls}>
                        <div className="flex flex-wrap justify-end gap-2">
                          {row.allowed_next.length === 0 ? (
                            <span className="text-xs text-slate-400">Final</span>
                          ) : (
                            row.allowed_next.map((next) => (
                              <button
                                key={next}
                                type="button"
                                className={next === "rejected" ? dangerSmBtnCls : primarySmBtnCls}
                                disabled={busyId === row.id}
                                onClick={() => handleMove(row, next)}
                              >
                                {actionLabel(next)}
                              </button>
                            ))
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default function ApplicantsPage() {
  const { driveId } = useParams();
  // key: a different drive id remounts the list, so it reloads for the new drive.
  return <ApplicantsList key={driveId} driveId={driveId} />;
}
