// Pure helpers for the analytics pages and the SVG bar chart. No React, no
// network, so they can be unit tested with node --test. All numbers come from
// the server (backend app/analytics); nothing here recomputes a rate.
import { statusLabel } from "./applications.js";

// Full class names on purpose: Tailwind only keeps classes it can see written
// out in the source, so these must not be built from pieces.
const FILL = {
  indigo: "fill-indigo-500",
  sky: "fill-sky-500",
  amber: "fill-amber-500",
  emerald: "fill-emerald-500",
  red: "fill-red-500",
  slate: "fill-slate-400",
};

export function fillClass(tone) {
  return FILL[tone] || FILL.slate;
}

const STAGE_TONES = {
  applied: "indigo",
  shortlisted: "sky",
  interview: "amber",
  selected: "emerald",
  rejected: "red",
};

// 50 -> "50%"; no data (null/undefined) -> "-". A real 0 stays "0%".
export function formatRate(rate) {
  return rate === null || rate === undefined ? "-" : rate + "%";
}

export function pluralise(count, one, many) {
  return count + " " + (count === 1 ? one : many);
}

// Shorten a label to `max` characters with "..." (ASCII only).
export function truncateLabel(text, max = 18) {
  const s = String(text === null || text === undefined ? "" : text);
  return s.length <= max ? s : s.slice(0, Math.max(1, max - 3)) + "...";
}

// ---- rows for the chart ----

// API stages -> chart rows, in the order the server sent them.
export function stageRows(stages) {
  return (stages || []).map((s) => ({
    key: s.status,
    label: statusLabel(s.status),
    value: s.count,
    tone: STAGE_TONES[s.status] || "slate",
    valueText: s.count + (s.percent_of_applicants === null || s.percent_of_applicants === undefined ? "" : " (" + s.percent_of_applicants + "%)"),
  }));
}

// By-branch placement rows: the bar is the placement rate (0-100). A branch
// with no rate (no students) gets an empty bar and "-", never a fake 0.
export function branchRateRows(byBranch) {
  return (byBranch || []).map((b) => ({
    key: b.branch,
    label: b.branch,
    value: b.placement_rate === null || b.placement_rate === undefined ? 0 : b.placement_rate,
    tone: "emerald",
    valueText: formatRate(b.placement_rate) + " (" + b.placed + " of " + b.students + ")",
  }));
}

// Applicants still in play: applied + shortlisted + interview.
export function inPlayCount(stages) {
  return (stages || [])
    .filter((s) => s.status === "applied" || s.status === "shortlisted" || s.status === "interview")
    .reduce((sum, s) => sum + s.count, 0);
}

// ---- chart geometry ----

// Where to draw every bar in a horizontal bar chart. `max` is the value that
// fills the whole track; it defaults to the largest value (at least 1). A bar
// for a value above `max` is clamped to the track; a positive value always
// gets a visible sliver; zero gets no bar.
export function barLayout(rows, options = {}) {
  const width = options.width || 640;
  const labelWidth = options.labelWidth || 140;
  const valueWidth = options.valueWidth || 130;
  const rowHeight = options.rowHeight || 34;
  const barHeight = options.barHeight || 18;
  const trackWidth = Math.max(1, width - labelWidth - valueWidth);
  const values = rows.map((r) => (Number.isFinite(r.value) ? r.value : 0));
  const max = options.max && options.max > 0 ? options.max : Math.max(1, ...values, 1);

  const laid = rows.map((row, i) => {
    const value = Math.min(Math.max(values[i], 0), max);
    const barWidth = value <= 0 ? 0 : Math.max(3, Math.round((trackWidth * value) / max));
    const top = i * rowHeight;
    return {
      ...row,
      labelText: truncateLabel(row.label),
      labelX: labelWidth - 10,
      labelY: top + rowHeight / 2 + 4,
      trackX: labelWidth,
      barY: top + (rowHeight - barHeight) / 2,
      barWidth: Math.min(barWidth, trackWidth),
      valueX: labelWidth + trackWidth + 10,
    };
  });
  return { width, height: Math.max(rows.length, 1) * rowHeight, trackWidth, barHeight, max, rows: laid };
}

// ---- admin filter ----

// Text box -> { ok: true, year: number | null } (blank = every batch) or
// { ok: false, error }. The server also checks 2000-2100.
export function parseBatchYearInput(text) {
  const t = String(text === null || text === undefined ? "" : text).trim();
  if (t === "") return { ok: true, year: null };
  if (!/^\d{4}$/.test(t)) return { ok: false, error: "Enter a 4-digit year, e.g. 2026, or leave blank for all batches" };
  const year = Number(t);
  if (year < 2000 || year > 2100) return { ok: false, error: "Enter a year between 2000 and 2100" };
  return { ok: true, year };
}
