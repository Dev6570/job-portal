import { useState } from "react";
import { Link } from "react-router-dom";
import { applyToDrive, listMyApplications } from "../../api/applications.js";
import { listDrives } from "../../api/drives.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { useLoad } from "../../hooks/useLoad.js";
import { appliedDriveIds, applyState } from "../../utils/applications.js";
import { missingProfileFields, summarizeRules } from "../../utils/driveForm.js";
import { formatDate } from "../../utils/format.js";
import { cardCls, errorBoxCls, primarySmBtnCls } from "../../components/styles.js";
import Badge from "../../components/Badge.jsx";
import { SkillBadges } from "../../components/SkillPicker.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import Spinner from "../../components/Spinner.jsx";

function DriveCard({ drive, state, applying, error, onApply }) {
  const eligibility = drive.eligibility;
  return (
    <li className={cardCls + " p-5"}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{drive.title}</h2>
          <p className="mt-0.5 text-sm text-slate-600">{drive.company_name}</p>
        </div>
        {eligibility && (
          <Badge tone={eligibility.eligible ? "emerald" : "amber"}>
            {eligibility.eligible ? "Eligible" : "Not eligible"}
          </Badge>
        )}
      </div>

      <p className="mt-3 text-sm text-slate-600">
        <Badge tone="indigo" className="mr-2">{drive.type}</Badge>
        {drive.ctc_or_stipend ? drive.ctc_or_stipend + " - " : ""}
        Apply by {formatDate(drive.deadline)}
      </p>

      {drive.description && (
        <p className="mt-3 whitespace-pre-line text-sm text-slate-700">{drive.description}</p>
      )}

      <div className="mt-3 flex flex-wrap gap-1">
        {summarizeRules(drive.eligibility_rules).map((part) => (
          <Badge key={part} tone="slate">{part}</Badge>
        ))}
      </div>
      <SkillBadges skills={drive.required_skills} />

      {eligibility && !eligibility.eligible && (
        <p className="mt-3 text-sm text-amber-800">{eligibility.reason}</p>
      )}

      {state === "applied" && (
        <p className="mt-4 flex items-center gap-3 text-sm">
          <Badge tone="emerald">Applied</Badge>
          <Link to="/student/applications" className="font-medium text-indigo-700 underline">View application</Link>
        </p>
      )}
      {state === "can_apply" && (
        <div className="mt-4">
          <button type="button" className={primarySmBtnCls} disabled={applying} onClick={() => onApply(drive)}>
            {applying ? "Applying..." : "Apply"}
          </button>
        </div>
      )}
      {error && <p className="mt-3 text-sm text-red-700" role="alert">{error}</p>}
    </li>
  );
}

export default function StudentDrivesPage() {
  const { user } = useAuth();
  const { data, error, loading } = useLoad(listDrives);
  const applications = useLoad(listMyApplications);
  const [onlyEligible, setOnlyEligible] = useState(false);
  const [applyingId, setApplyingId] = useState(null);
  const [cardErrors, setCardErrors] = useState({});
  // Drives applied to in this visit, so the button flips at once instead of
  // waiting for the applications list to reload.
  const [justApplied, setJustApplied] = useState(() => new Set());

  const appliedIds = appliedDriveIds(applications.data);
  for (const id of justApplied) appliedIds.add(id);

  async function handleApply(drive) {
    setCardErrors((prev) => ({ ...prev, [drive.id]: "" }));
    setApplyingId(drive.id);
    try {
      await applyToDrive(drive.id);
      setJustApplied((prev) => new Set(prev).add(drive.id));
      applications.reload();
    } catch (err) {
      setCardErrors((prev) => ({ ...prev, [drive.id]: extractErrorMessage(err, "Could not apply") }));
      // 409 = already applied elsewhere, or the drive just closed: resync.
      if (err.response && err.response.status === 409) applications.reload();
    } finally {
      setApplyingId(null);
    }
  }

  const missing = missingProfileFields(user?.student_profile);
  const shown = (data || []).filter((d) => !onlyEligible || (d.eligibility && d.eligibility.eligible));

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Drives</h1>
          <p className="mt-1 text-sm text-slate-500">Open jobs and internships, checked against your profile.</p>
        </div>
        <label className="inline-flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            checked={onlyEligible} onChange={(e) => setOnlyEligible(e.target.checked)} />
          Only drives I am eligible for
        </label>
      </div>

      {missing.length > 0 && (
        <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-3 text-sm text-amber-800">
          Your profile has no {missing.join(", ")}. Drives that filter on {missing.length > 1 ? "these" : "this"} will
          show as not eligible until {missing.length > 1 ? "they are" : "it is"} filled in.{" "}
          <Link to="/student/profile" className="font-medium underline">Complete your profile</Link>
        </p>
      )}

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <p className={errorBoxCls}>{error}</p>
      ) : shown.length === 0 ? (
        <div className={cardCls}>
          <EmptyState
            title={onlyEligible && data.length > 0 ? "No eligible drives right now" : "No open drives"}
            hint={onlyEligible && data.length > 0 ? "Untick the filter to see every open drive and why it is not a match." : "Check back soon."}
          />
        </div>
      ) : (
        <ul className="space-y-4">
          {shown.map((drive) => (
            <DriveCard
              key={drive.id}
              drive={drive}
              state={applyState(drive, appliedIds)}
              applying={applyingId === drive.id}
              error={cardErrors[drive.id]}
              onApply={handleApply}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
