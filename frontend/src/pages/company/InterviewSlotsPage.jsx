import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { createSlot, deleteSlot, listDriveSlots } from "../../api/interviews.js";
import { listMyDrives } from "../../api/drives.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useLoad } from "../../hooks/useLoad.js";
import { buildSlotPayload, DURATION_OPTIONS, formatSlotRange } from "../../utils/interviews.js";
import {
  cardCls,
  dangerSmBtnCls,
  errorBoxCls,
  inputCls,
  labelCls,
  primaryBtnCls,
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

function SlotsManager({ driveId }) {
  const slots = useLoad(() => listDriveSlots(driveId));
  const drives = useLoad(listMyDrives);
  const [startLocal, setStartLocal] = useState("");
  const [minutes, setMinutes] = useState("30");
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [formError, setFormError] = useState("");
  const [actionError, setActionError] = useState("");

  const drive = (drives.data || []).find((d) => d.id === driveId);
  const rows = slots.data || [];

  async function handleCreate(event) {
    event.preventDefault();
    setFormError("");
    const built = buildSlotPayload({ driveId, startLocal, minutes });
    if (!built.ok) {
      setFormError(built.error);
      return;
    }
    setSaving(true);
    try {
      await createSlot(built.payload);
      setStartLocal("");
    } catch (err) {
      setFormError(extractErrorMessage(err, "Could not add that slot"));
    } finally {
      setSaving(false);
      slots.reload();
    }
  }

  async function handleDelete(slot) {
    if (!window.confirm("Remove the slot on " + formatSlotRange(slot.starts_at, slot.ends_at) + "?")) return;
    setActionError("");
    setDeletingId(slot.id);
    try {
      await deleteSlot(slot.id);
    } catch (err) {
      setActionError(extractErrorMessage(err, "Could not remove that slot"));
    } finally {
      setDeletingId(null);
      slots.reload();
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Interview slots</h1>
          <p className="mt-1 text-sm text-slate-500">{drive ? drive.title : "Times students at the interview stage can book."}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={"/company/drives/" + driveId + "/applicants"} className={secondaryBtnCls}>Applicants</Link>
          <Link to="/company/drives" className={secondaryBtnCls}>Back to drives</Link>
        </div>
      </div>

      <form onSubmit={handleCreate} className={cardCls + " mb-6 p-5"} noValidate>
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label htmlFor="slot-start" className={labelCls}>Start (your local time)</label>
            <input
              id="slot-start"
              type="datetime-local"
              className={inputCls}
              value={startLocal}
              onChange={(e) => setStartLocal(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="slot-length" className={labelCls}>Length</label>
            <select id="slot-length" className={inputCls} value={minutes} onChange={(e) => setMinutes(e.target.value)}>
              {DURATION_OPTIONS.map((m) => (
                <option key={m} value={String(m)}>{m + " minutes"}</option>
              ))}
            </select>
          </div>
          <button type="submit" className={primaryBtnCls} disabled={saving}>
            {saving ? "Adding..." : "Add slot"}
          </button>
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Each slot holds one student. Slots cannot overlap any other slot of yours, across all your drives.
        </p>
        {formError && <p className={errorBoxCls + " mt-3"} role="alert">{formError}</p>}
      </form>

      {actionError && <p className={errorBoxCls + " mb-3"} role="alert">{actionError}</p>}

      {slots.loading && !slots.data ? (
        <Spinner />
      ) : slots.error ? (
        <p className={errorBoxCls}>{slots.error}</p>
      ) : rows.length === 0 ? (
        <div className={cardCls}>
          <EmptyState title="No slots yet" hint="Add a time above. Students at the interview stage can then book it." />
        </div>
      ) : (
        <div className={cardCls}>
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-slate-50">
                <tr>
                  <th className={thCls}>Time</th>
                  <th className={thCls}>Status</th>
                  <th className={thCls}>Student</th>
                  <th className={thCls}>Branch</th>
                  <th className={thCls}>CGPA</th>
                  <th className={thCls} />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((slot) => {
                  const student = slot.booked_by ? slot.booked_by.student : null;
                  return (
                    <tr key={slot.id} className="align-top transition hover:bg-slate-50/70">
                      <td className={tdCls + " whitespace-nowrap font-medium text-slate-900"}>
                        {formatSlotRange(slot.starts_at, slot.ends_at)}
                      </td>
                      <td className={tdCls}>
                        <Badge tone={slot.is_booked ? "emerald" : "slate"}>{slot.is_booked ? "Booked" : "Open"}</Badge>
                      </td>
                      <td className={tdCls}>{student ? student.full_name : "-"}</td>
                      <td className={tdCls}>{student ? dash(student.branch) : "-"}</td>
                      <td className={tdCls}>{student ? dash(student.cgpa) : "-"}</td>
                      <td className={tdCls + " text-right"}>
                        {slot.is_booked ? (
                          <span className="text-xs text-slate-400">Locked</span>
                        ) : (
                          <button
                            type="button"
                            className={dangerSmBtnCls}
                            disabled={deletingId === slot.id}
                            onClick={() => handleDelete(slot)}
                          >
                            {deletingId === slot.id ? "Removing..." : "Remove"}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export default function InterviewSlotsPage() {
  const { driveId } = useParams();
  // key: a different drive id remounts the manager, so it reloads for the new drive.
  return <SlotsManager key={driveId} driveId={driveId} />;
}
