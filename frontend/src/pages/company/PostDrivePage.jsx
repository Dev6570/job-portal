import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { createDrive } from "../../api/drives.js";
import { listSkills } from "../../api/resume.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { useLoad } from "../../hooks/useLoad.js";
import { BRANCHES } from "../../utils/branches.js";
import { buildDrivePayload, DRIVE_TYPES, emptyDriveForm, validateDriveForm } from "../../utils/driveForm.js";
import { cardCls, errorBoxCls, inputCls, labelCls, primaryBtnCls, secondaryBtnCls } from "../../components/styles.js";
import SkillPicker from "../../components/SkillPicker.jsx";

function FieldError({ message }) {
  return message ? <p className="mt-1 text-xs text-red-600" role="alert">{message}</p> : null;
}

export default function PostDrivePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState(emptyDriveForm);
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const skills = useLoad(listSkills);

  // The backend enforces this too; the redirect just avoids a form that can only fail.
  if (user && !user.company_profile?.is_verified) {
    return <Navigate to="/company/drives" replace />;
  }

  function setField(name, value) {
    setForm((prev) => ({ ...prev, [name]: value }));
  }

  function toggleBranch(value) {
    setForm((prev) => ({
      ...prev,
      branches: prev.branches.includes(value)
        ? prev.branches.filter((b) => b !== value)
        : [...prev.branches, value],
    }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitError("");
    const found = validateDriveForm(form);
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setSubmitting(true);
    try {
      await createDrive(buildDrivePayload(form));
      navigate("/company/drives");
    } catch (err) {
      setSubmitError(extractErrorMessage(err, "Could not post drive"));
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Post a drive</h1>
        <p className="mt-1 text-sm text-slate-500">Leave any eligibility rule empty to leave it unrestricted.</p>
      </div>

      <form onSubmit={handleSubmit} noValidate className={cardCls + " space-y-6 p-6"}>
        {submitError && <p className={errorBoxCls} role="alert">{submitError}</p>}

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <label htmlFor="title" className={labelCls}>Title</label>
            <input id="title" className={inputCls} value={form.title} maxLength={255}
              onChange={(e) => setField("title", e.target.value)} />
            <FieldError message={errors.title} />
          </div>
          <div>
            <label htmlFor="type" className={labelCls}>Type</label>
            <select id="type" className={inputCls} value={form.type} onChange={(e) => setField("type", e.target.value)}>
              {DRIVE_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="description" className={labelCls}>Description</label>
          <textarea id="description" rows={4} className={inputCls} value={form.description}
            onChange={(e) => setField("description", e.target.value)} />
          <FieldError message={errors.description} />
        </div>

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          <div>
            <label htmlFor="ctc" className={labelCls}>CTC / stipend</label>
            <input id="ctc" className={inputCls} placeholder="e.g. 12 LPA or 30000 per month" value={form.ctcOrStipend}
              onChange={(e) => setField("ctcOrStipend", e.target.value)} />
            <FieldError message={errors.ctcOrStipend} />
          </div>
          <div>
            <label htmlFor="deadline" className={labelCls}>Application deadline</label>
            <input id="deadline" type="datetime-local" className={inputCls} value={form.deadline}
              onChange={(e) => setField("deadline", e.target.value)} />
            <FieldError message={errors.deadline} />
          </div>
        </div>

        <fieldset className="rounded-lg border border-slate-200 p-4">
          <legend className="px-1 text-sm font-semibold text-slate-900">Eligibility rules</legend>

          <div className="mt-2">
            <p className={labelCls}>Branches</p>
            <div className="flex flex-wrap gap-x-5 gap-y-2">
              {BRANCHES.map((b) => (
                <label key={b.value} className="inline-flex items-center gap-2 text-sm text-slate-700">
                  <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                    checked={form.branches.includes(b.value)} onChange={() => toggleBranch(b.value)} />
                  {b.label}
                </label>
              ))}
            </div>
            <p className="mt-1 text-xs text-slate-500">None ticked means every branch is welcome.</p>
          </div>

          <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-3">
            <div>
              <label htmlFor="minCgpa" className={labelCls}>Minimum CGPA</label>
              <input id="minCgpa" inputMode="decimal" className={inputCls} placeholder="e.g. 7.5" value={form.minCgpa}
                onChange={(e) => setField("minCgpa", e.target.value)} />
              <FieldError message={errors.minCgpa} />
            </div>
            <div>
              <label htmlFor="maxBacklogs" className={labelCls}>Maximum backlogs</label>
              <input id="maxBacklogs" inputMode="numeric" className={inputCls} placeholder="0 = none allowed" value={form.maxBacklogs}
                onChange={(e) => setField("maxBacklogs", e.target.value)} />
              <FieldError message={errors.maxBacklogs} />
            </div>
            <div>
              <label htmlFor="batchYears" className={labelCls}>Batch years</label>
              <input id="batchYears" className={inputCls} placeholder="e.g. 2026, 2027" value={form.batchYears}
                onChange={(e) => setField("batchYears", e.target.value)} />
              <FieldError message={errors.batchYears} />
            </div>
          </div>
        </fieldset>

        <fieldset className="rounded-lg border border-slate-200 p-4">
          <legend className="px-1 text-sm font-semibold text-slate-900">Skills wanted (optional)</legend>
          <p className="mb-3 text-xs text-slate-500">
            Each applicant who uploaded a resume gets a match percentage: how many of these skills it mentions.
            This never stops anyone from applying.
          </p>
          {skills.loading && !skills.data ? (
            <p className="text-sm text-slate-500">Loading skills...</p>
          ) : skills.error ? (
            <p className="text-sm text-amber-800">Could not load the skill list ({skills.error}). You can still post without skills.</p>
          ) : (
            <SkillPicker
              options={skills.data}
              selected={form.requiredSkills}
              onChange={(list) => setField("requiredSkills", list)}
            />
          )}
          <FieldError message={errors.requiredSkills} />
        </fieldset>

        <div className="flex items-center justify-end gap-3">
          <Link to="/company/drives" className={secondaryBtnCls}>Cancel</Link>
          <button type="submit" className={primaryBtnCls} disabled={submitting}>
            {submitting ? "Posting..." : "Post drive"}
          </button>
        </div>
      </form>
    </div>
  );
}
