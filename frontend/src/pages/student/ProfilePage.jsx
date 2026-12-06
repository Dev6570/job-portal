import { useState } from "react";
import { updateMyProfile } from "../../api/students.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useAuth } from "../../context/AuthContext.jsx";
import { branchOptions, buildProfilePayload, profileToForm, validateProfileForm } from "../../utils/profileForm.js";
import { cardCls, errorBoxCls, inputCls, labelCls, primaryBtnCls } from "../../components/styles.js";
import ResumeCard from "../../components/ResumeCard.jsx";

function FieldError({ message }) {
  return message ? <p className="mt-1 text-xs text-red-600" role="alert">{message}</p> : null;
}

export default function StudentProfilePage() {
  const { user, updateUser } = useAuth();
  const [form, setForm] = useState(() => profileToForm(user?.student_profile));
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState("");
  const [saved, setSaved] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  function setField(name, value) {
    setSaved(false);
    setForm((prev) => ({ ...prev, [name]: value }));
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitError("");
    setSaved(false);
    const found = validateProfileForm(form);
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setSubmitting(true);
    try {
      const updatedUser = await updateMyProfile(buildProfilePayload(form));
      updateUser(updatedUser);
      setForm(profileToForm(updatedUser.student_profile));
      setSaved(true);
    } catch (err) {
      setSubmitError(extractErrorMessage(err, "Could not save profile"));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Your profile</h1>
        <p className="mt-1 text-sm text-slate-500">
          Drives are matched against your branch, CGPA, backlogs and batch year, so keep these accurate.
        </p>
      </div>

      <form onSubmit={handleSubmit} noValidate className={cardCls + " space-y-5 p-6"}>
        {submitError && <p className={errorBoxCls} role="alert">{submitError}</p>}
        {saved && (
          <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-sm text-emerald-800" role="status">
            Profile saved.
          </p>
        )}

        <div>
          <label htmlFor="fullName" className={labelCls}>Full name</label>
          <input id="fullName" className={inputCls} value={form.fullName} maxLength={255}
            onChange={(e) => setField("fullName", e.target.value)} />
          <FieldError message={errors.fullName} />
        </div>

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          <div>
            <label htmlFor="branch" className={labelCls}>Branch</label>
            <select id="branch" className={inputCls} value={form.branch} onChange={(e) => setField("branch", e.target.value)}>
              <option value="">Not set</option>
              {branchOptions(form.branch).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="batchYear" className={labelCls}>Batch year</label>
            <input id="batchYear" inputMode="numeric" className={inputCls} placeholder="e.g. 2026" value={form.batchYear}
              onChange={(e) => setField("batchYear", e.target.value)} />
            <FieldError message={errors.batchYear} />
          </div>
          <div>
            <label htmlFor="cgpa" className={labelCls}>CGPA</label>
            <input id="cgpa" inputMode="decimal" className={inputCls} placeholder="e.g. 8.5" value={form.cgpa}
              onChange={(e) => setField("cgpa", e.target.value)} />
            <FieldError message={errors.cgpa} />
          </div>
          <div>
            <label htmlFor="backlogs" className={labelCls}>Current backlogs</label>
            <input id="backlogs" inputMode="numeric" className={inputCls} placeholder="0 if none" value={form.backlogs}
              onChange={(e) => setField("backlogs", e.target.value)} />
            <FieldError message={errors.backlogs} />
          </div>
        </div>

        <div className="flex justify-end">
          <button type="submit" className={primaryBtnCls} disabled={submitting}>
            {submitting ? "Saving..." : "Save profile"}
          </button>
        </div>
      </form>

      <div className="mt-6">
        <ResumeCard />
      </div>
    </div>
  );
}
