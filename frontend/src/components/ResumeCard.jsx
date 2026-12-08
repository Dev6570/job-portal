import { useState } from "react";
import { deleteMyResume, getMyResume, uploadResume } from "../api/resume.js";
import { extractErrorMessage } from "../api/errors.js";
import { useLoad } from "../hooks/useLoad.js";
import { formatBytes, resumeFileProblem, resumeSummary } from "../utils/resume.js";
import { cardCls, dangerSmBtnCls, errorBoxCls, labelCls, primaryBtnCls } from "./styles.js";
import Badge from "./Badge.jsx";
import Spinner from "./Spinner.jsx";

// Student profile: upload a resume, see the skills read from it, or forget them.
// The server keeps only the skill names; the file itself is thrown away.
export default function ResumeCard() {
  const resume = useLoad(getMyResume);
  const [file, setFile] = useState(null);
  const [inputKey, setInputKey] = useState(0); // changing it clears the file input
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null); // { ok: boolean, text: string }

  function resetPicker() {
    setFile(null);
    setInputKey((k) => k + 1);
  }

  function handleChoose(event) {
    setMessage(null);
    setFile(event.target.files && event.target.files[0] ? event.target.files[0] : null);
  }

  async function handleUpload(event) {
    event.preventDefault();
    const problem = resumeFileProblem(file);
    if (problem) {
      setMessage({ ok: false, text: problem });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const result = await uploadResume(file);
      resetPicker();
      resume.reload();
      setMessage({
        ok: true,
        text: resumeSummary(result) + ". Match scores on your open applications were updated.",
      });
    } catch (err) {
      setMessage({ ok: false, text: extractErrorMessage(err, "Could not read that file") });
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (!window.confirm("Forget the skills read from your resume? Match scores on your open applications will be cleared.")) return;
    setBusy(true);
    setMessage(null);
    try {
      await deleteMyResume();
      resume.reload();
      setMessage({ ok: true, text: "Your resume skills were removed." });
    } catch (err) {
      setMessage({ ok: false, text: extractErrorMessage(err, "Could not remove your resume skills") });
    } finally {
      setBusy(false);
    }
  }

  const current = resume.data;

  return (
    <section className={cardCls + " p-6"} aria-labelledby="resume-heading">
      <h2 id="resume-heading" className="text-base font-semibold text-slate-900">Resume</h2>
      <p className="mt-1 text-sm text-slate-500">
        Upload a PDF or .docx resume (up to 5 MB). We read the skills it mentions to show companies a match
        percentage against what they asked for. The file itself is not stored, only the skills found.
      </p>

      {resume.loading && !current && !resume.error ? (
        <div className="mt-4"><Spinner /></div>
      ) : resume.error ? (
        <p className={errorBoxCls + " mt-4"} role="alert">{resume.error}</p>
      ) : current ? (
        <div className="mt-4">
          <p className="text-sm font-medium text-slate-800">{resumeSummary(current)}</p>
          {current.skills.length > 0 ? (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {current.skills.map((name) => (
                <Badge key={name} tone="indigo" className="normal-case">{name}</Badge>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-sm text-amber-800">
              None of the skills we look for were found. Make sure your resume lists them as text, for example
              "Python" or "PostgreSQL".
            </p>
          )}
          <p className="mt-2 text-xs text-slate-500">
            Detection is automatic and can miss skills written in unusual ways. Uploading again replaces these.
          </p>
          <div className="mt-3">
            <button type="button" className={dangerSmBtnCls} disabled={busy} onClick={handleDelete}>
              Remove my resume skills
            </button>
          </div>
        </div>
      ) : (
        <p className="mt-4 text-sm text-slate-600">No resume uploaded yet.</p>
      )}

      <form onSubmit={handleUpload} className="mt-5 border-t border-slate-100 pt-5" noValidate>
        <label htmlFor="resume-file" className={labelCls}>{current ? "Replace your resume" : "Choose your resume"}</label>
        <input
          key={inputKey}
          id="resume-file"
          type="file"
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          onChange={handleChoose}
          disabled={busy}
          className="block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border file:border-slate-300 file:bg-white file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-slate-700 hover:file:bg-slate-50"
        />
        {file && <p className="mt-1 text-xs text-slate-500">{file.name + " (" + formatBytes(file.size) + ")"}</p>}

        {message && (
          <p
            className={
              (message.ok ? "mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-sm text-emerald-800" : errorBoxCls + " mt-3")
            }
            role={message.ok ? "status" : "alert"}
          >
            {message.text}
          </p>
        )}

        <div className="mt-3">
          <button type="submit" className={primaryBtnCls} disabled={busy || !file}>
            {busy ? "Reading..." : "Upload resume"}
          </button>
        </div>
      </form>
    </section>
  );
}
