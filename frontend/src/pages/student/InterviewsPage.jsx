import { useState } from "react";
import { Link } from "react-router-dom";
import { bookSlot, listMyInterviews } from "../../api/interviews.js";
import { extractErrorMessage } from "../../api/errors.js";
import { useLoad } from "../../hooks/useLoad.js";
import { statusLabel, statusTone } from "../../utils/applications.js";
import { formatSlotRange } from "../../utils/interviews.js";
import { cardCls, errorBoxCls, secondaryBtnCls, successBoxCls } from "../../components/styles.js";
import Badge from "../../components/Badge.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import Spinner from "../../components/Spinner.jsx";

function InterviewCard({ item, busy, onBook }) {
  const { drive, booked_slot: booked, available_slots: available } = item;
  return (
    <li className={cardCls + " p-5"}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{drive.title}</h2>
          <p className="mt-0.5 text-sm text-slate-600">{drive.company_name}</p>
        </div>
        <Badge tone={statusTone(item.application_status)}>{statusLabel(item.application_status)}</Badge>
      </div>

      <div className="mt-4">
        {booked ? (
          <p className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
            <Badge tone="emerald">Booked</Badge>
            <span className="font-medium">{formatSlotRange(booked.starts_at, booked.ends_at)}</span>
          </p>
        ) : available.length === 0 ? (
          <p className="text-sm text-slate-600">
            No open slots right now. The company has not posted any times yet; check back soon.
          </p>
        ) : (
          <>
            <p className="mb-2 text-sm font-medium text-slate-700">Pick a time (you cannot change it afterwards):</p>
            <ul className="flex flex-wrap gap-2">
              {available.map((slot) => (
                <li key={slot.id}>
                  <button
                    type="button"
                    className={secondaryBtnCls}
                    disabled={busy}
                    onClick={() => onBook(item, slot)}
                  >
                    {formatSlotRange(slot.starts_at, slot.ends_at)}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </li>
  );
}

export default function StudentInterviewsPage() {
  const { data, error, loading, reload } = useLoad(listMyInterviews);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [notice, setNotice] = useState("");

  async function handleBook(item, slot) {
    const when = formatSlotRange(slot.starts_at, slot.ends_at);
    if (!window.confirm("Book " + when + " for " + item.drive.title + "? You cannot change it afterwards.")) {
      return;
    }
    setActionError("");
    setNotice("");
    setBusy(true);
    try {
      await bookSlot(slot.id, item.application_id);
      setNotice("Interview booked for " + when + ".");
    } catch (err) {
      setActionError(extractErrorMessage(err, "Could not book that slot"));
    } finally {
      setBusy(false);
      // Reload on success and on failure so the list always matches the server
      // (a slot someone else just took disappears).
      reload();
    }
  }

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">My interviews</h1>
          <p className="mt-1 text-sm text-slate-500">Book a time once a company moves you to the interview stage.</p>
        </div>
        <Link to="/student/applications" className={secondaryBtnCls}>My applications</Link>
      </div>

      {notice && <p className={successBoxCls + " mb-3"} role="status">{notice}</p>}
      {actionError && <p className={errorBoxCls + " mb-3"} role="alert">{actionError}</p>}

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <p className={errorBoxCls}>{error}</p>
      ) : data.length === 0 ? (
        <div className={cardCls}>
          <EmptyState
            title="No interviews yet"
            hint="When a company moves one of your applications to the interview stage, its time slots appear here."
          />
        </div>
      ) : (
        <ul className="space-y-4">
          {data.map((item) => (
            <InterviewCard key={item.application_id} item={item} busy={busy} onBook={handleBook} />
          ))}
        </ul>
      )}
    </div>
  );
}
