// Pure helpers for the interviews UI. No React, no network, so they can be
// unit tested with node --test. The real rules (future time, 15 min to 8 h,
// no overlap, one booking per application) are enforced by the server; the
// checks here only save a round trip and give a friendlier message.

export const DURATION_OPTIONS = [15, 30, 45, 60, 90, 120];
export const MIN_MINUTES = 15;
export const MAX_MINUTES = 480;

// API timestamps carry an offset; one without a marker is treated as UTC.
function toDate(iso) {
  if (!iso) return null;
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/.test(iso);
  const date = new Date(hasZone ? iso : iso + "Z");
  return Number.isNaN(date.getTime()) ? null : date;
}

// "Thu, 10 Dec 2026, 14:30 - 15:00" in the viewer's own timezone.
export function formatSlotRange(startsIso, endsIso) {
  const start = toDate(startsIso);
  const end = toDate(endsIso);
  if (!start) return String(startsIso || "");
  const day = start.toLocaleDateString(undefined, {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const time = (d) => d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return day + ", " + time(start) + (end ? " - " + time(end) : "");
}

// Turn the form values into the POST /interviews/slots body.
// startLocal is a <input type="datetime-local"> value ("2026-12-10T14:30"),
// which the browser means as the viewer's local time; the payload is sent as
// an unambiguous UTC instant. Returns { ok: true, payload } or { ok: false, error }.
export function buildSlotPayload({ driveId, startLocal, minutes, now = new Date() }) {
  if (!startLocal) return { ok: false, error: "Pick a start date and time" };
  const start = new Date(startLocal);
  if (Number.isNaN(start.getTime())) return { ok: false, error: "That start time is not valid" };
  if (start.getTime() <= now.getTime()) return { ok: false, error: "Start time must be in the future" };
  const length = Number(minutes);
  if (!Number.isInteger(length) || length < MIN_MINUTES || length > MAX_MINUTES) {
    return { ok: false, error: "Length must be 15 minutes to 8 hours" };
  }
  const end = new Date(start.getTime() + length * 60000);
  return {
    ok: true,
    payload: { drive_id: driveId, starts_at: start.toISOString(), ends_at: end.toISOString() },
  };
}

export function countUnread(notifications) {
  return (notifications || []).filter((n) => !n.is_read).length;
}
