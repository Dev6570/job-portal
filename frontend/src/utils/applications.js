// Pure helpers for the applications UI. No React, no network, so they can be
// unit tested with node --test. The status RULES live on the server (see
// backend app/applications/status.py); the API sends each application's
// allowed_next list, so nothing here decides what a company may do.

export const PIPELINE_STAGES = ["applied", "shortlisted", "interview", "selected"];
export const ALL_STATUSES = [...PIPELINE_STAGES, "rejected"];

const LABELS = {
  applied: "Applied",
  shortlisted: "Shortlisted",
  interview: "Interview",
  selected: "Selected",
  rejected: "Rejected",
};

const TONES = {
  applied: "indigo",
  shortlisted: "sky",
  interview: "amber",
  selected: "emerald",
  rejected: "red",
};

const ACTION_LABELS = {
  shortlisted: "Shortlist",
  interview: "Move to interview",
  selected: "Mark selected",
  rejected: "Reject",
};

export function statusLabel(status) {
  return LABELS[status] || String(status || "");
}

export function statusTone(status) {
  return TONES[status] || "slate";
}

// Button text for moving an application TO `nextStatus`.
export function actionLabel(nextStatus) {
  return ACTION_LABELS[nextStatus] || statusLabel(nextStatus);
}

// Steps for the student's progress bar. A rejected application has no steps
// (the server does not record which stage it was rejected at). Selected is
// the last stage, so once reached every step shows as done.
export function pipelineSteps(status) {
  const current = PIPELINE_STAGES.indexOf(status);
  if (current === -1) return [];
  return PIPELINE_STAGES.map((key, i) => {
    let state = "upcoming";
    if (status === "selected" || i < current) state = "done";
    else if (i === current) state = "current";
    return { key, label: LABELS[key], state };
  });
}

// Set of drive ids the student has already applied to.
export function appliedDriveIds(applications) {
  return new Set((applications || []).map((a) => a.drive.id));
}

// What the Apply control on a student's drive card should show:
// "applied" | "can_apply" | "not_eligible"
export function applyState(drive, appliedIds) {
  if (appliedIds.has(drive.id)) return "applied";
  if (drive.eligibility && drive.eligibility.eligible) return "can_apply";
  return "not_eligible";
}

// { applied: n, shortlisted: n, interview: n, selected: n, rejected: n }
export function countByStatus(rows) {
  const counts = {};
  for (const status of ALL_STATUSES) counts[status] = 0;
  for (const row of rows || []) {
    if (row.status in counts) counts[row.status] += 1;
  }
  return counts;
}

// The match column stays hidden until the resume module fills match_score in.
export function hasMatchScores(rows) {
  return (rows || []).some((r) => r.match_score !== null && r.match_score !== undefined);
}
