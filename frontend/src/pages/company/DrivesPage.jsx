import { useState } from "react";
import { Link } from "react-router-dom";
import { closeDrive, listMyDrives } from "../../api/drives.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { useLoad } from "../../hooks/useLoad.js";
import { effectiveStatus, summarizeRules } from "../../utils/driveForm.js";
import { formatDate } from "../../utils/format.js";
import { cardCls, dangerSmBtnCls, errorBoxCls, primaryBtnCls, secondaryBtnCls, tdCls, thCls } from "../../components/styles.js";
import Badge from "../../components/Badge.jsx";
import { SkillBadges } from "../../components/SkillPicker.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import Spinner from "../../components/Spinner.jsx";

const STATUS_TONES = { open: "emerald", closed: "slate", expired: "amber" };

export default function CompanyDrivesPage() {
  const { user } = useAuth();
  const verified = Boolean(user?.company_profile?.is_verified);
  const { data, error, loading, reload } = useLoad(listMyDrives);
  const [closingId, setClosingId] = useState(null);
  const [actionError, setActionError] = useState("");

  async function handleClose(drive) {
    if (!window.confirm('Close "' + drive.title + '"? Students will no longer see it.')) return;
    setActionError("");
    setClosingId(drive.id);
    try {
      await closeDrive(drive.id);
      reload();
    } catch (err) {
      setActionError(extractErrorMessage(err, "Could not close drive"));
    } finally {
      setClosingId(null);
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Your drives</h1>
          <p className="mt-1 text-sm text-slate-500">Postings visible to eligible students.</p>
        </div>
        {verified ? (
          <Link to="/company/drives/new" className={primaryBtnCls}>Post a drive</Link>
        ) : (
          <button type="button" className={primaryBtnCls} disabled>Post a drive</button>
        )}
      </div>

      {!verified && (
        <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-3 text-sm text-amber-800">
          An admin needs to verify your company before you can post drives.
        </p>
      )}
      {actionError && <p className={errorBoxCls + " mb-3"} role="alert">{actionError}</p>}

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <p className={errorBoxCls}>{error}</p>
      ) : (
        <div className={cardCls}>
          {data.length === 0 ? (
            <EmptyState title="No drives yet" hint={verified ? "Post your first drive to start receiving eligible students." : "You can post once your company is verified."} />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full text-left text-sm">
                <thead className="bg-slate-50">
                  <tr>
                    <th className={thCls}>Drive</th>
                    <th className={thCls}>Eligibility</th>
                    <th className={thCls}>Deadline</th>
                    <th className={thCls}>Status</th>
                    <th className={thCls} />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.map((drive) => {
                    const status = effectiveStatus(drive);
                    return (
                      <tr key={drive.id} className="align-top transition hover:bg-slate-50/70">
                        <td className={tdCls}>
                          <p className="font-medium text-slate-900">{drive.title}</p>
                          <p className="mt-0.5 text-xs text-slate-500">
                            <span className="capitalize">{drive.type}</span>
                            {drive.ctc_or_stipend ? " - " + drive.ctc_or_stipend : ""}
                          </p>
                        </td>
                        <td className={tdCls}>
                          <div className="flex flex-wrap gap-1">
                            {summarizeRules(drive.eligibility_rules).map((part) => (
                              <Badge key={part} tone="slate">{part}</Badge>
                            ))}
                          </div>
                          <SkillBadges skills={drive.required_skills} />
                        </td>
                        <td className={tdCls + " whitespace-nowrap text-slate-600"}>{formatDate(drive.deadline)}</td>
                        <td className={tdCls}><Badge tone={STATUS_TONES[status] || "slate"}>{status}</Badge></td>
                        <td className={tdCls + " text-right"}>
                          <div className="flex flex-wrap justify-end gap-2">
                            <Link to={"/company/drives/" + drive.id + "/applicants"} className={secondaryBtnCls}>
                              Applicants
                            </Link>
                            <Link to={"/company/drives/" + drive.id + "/interviews"} className={secondaryBtnCls}>
                              Interviews
                            </Link>
                            <Link to={"/company/drives/" + drive.id + "/assessment"} className={secondaryBtnCls}>
                              Assessment
                            </Link>
                            <Link to={"/company/drives/" + drive.id + "/analytics"} className={secondaryBtnCls}>
                              Analytics
                            </Link>
                            {drive.status === "open" && (
                              <button type="button" className={dangerSmBtnCls} disabled={closingId === drive.id}
                                onClick={() => handleClose(drive)}>
                                {closingId === drive.id ? "Closing..." : "Close"}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
