// Pure helpers for the post-a-drive form. No React, no network, so they can
// be unit tested with node --test.

import { MAX_REQUIRED_SKILLS } from "./resume.js";

export const DRIVE_TYPES = [
  { value: "job", label: "Job" },
  { value: "internship", label: "Internship" },
];

export function emptyDriveForm() {
  return {
    title: "",
    type: "job",
    description: "",
    ctcOrStipend: "",
    branches: [],
    minCgpa: "",
    maxBacklogs: "",
    batchYears: "",
    requiredSkills: [], // canonical skill names picked from GET /skills
    deadline: "", // value of <input type="datetime-local">, e.g. "2026-12-31T18:00"
  };
}

// "2026, 2027 2028" -> { years: [2026, 2027, 2028], invalid: [] }
export function parseBatchYears(text) {
  const years = [];
  const invalid = [];
  const parts = String(text || "").split(/[\s,]+/).filter(Boolean);
  for (const part of parts) {
    const year = Number(part);
    if (!/^\d{4}$/.test(part) || year < 2000 || year > 2100) {
      invalid.push(part);
    } else if (!years.includes(year)) {
      years.push(year);
    }
  }
  return { years: years.sort((a, b) => a - b), invalid };
}

function isBlank(value) {
  return value === null || value === undefined || String(value).trim() === "";
}

// Returns { fieldName: "message" }. Empty object means the form is valid.
// `now` is injectable so tests do not depend on the clock.
export function validateDriveForm(form, now = new Date()) {
  const errors = {};

  const title = String(form.title || "").trim();
  if (!title) errors.title = "Title is required";
  else if (title.length > 255) errors.title = "Title must be 255 characters or fewer";

  if (String(form.description || "").length > 5000) {
    errors.description = "Description must be 5000 characters or fewer";
  }
  if (String(form.ctcOrStipend || "").trim().length > 100) {
    errors.ctcOrStipend = "Keep this under 100 characters";
  }

  if (!isBlank(form.minCgpa)) {
    const cgpa = Number(form.minCgpa);
    if (Number.isNaN(cgpa) || cgpa < 0 || cgpa > 10) {
      errors.minCgpa = "Enter a number between 0 and 10";
    }
  }

  if (!isBlank(form.maxBacklogs)) {
    const backlogs = Number(form.maxBacklogs);
    if (!Number.isInteger(backlogs) || backlogs < 0 || backlogs > 50) {
      errors.maxBacklogs = "Enter a whole number, 0 or more";
    }
  }

  if ((form.requiredSkills || []).length > MAX_REQUIRED_SKILLS) {
    errors.requiredSkills = "Pick at most " + MAX_REQUIRED_SKILLS + " skills";
  }

  const { invalid } = parseBatchYears(form.batchYears);
  if (invalid.length > 0) {
    errors.batchYears = "Use 4-digit years separated by commas, e.g. 2026, 2027";
  }

  if (isBlank(form.deadline)) {
    errors.deadline = "Deadline is required";
  } else {
    const deadline = new Date(form.deadline);
    if (Number.isNaN(deadline.getTime())) errors.deadline = "Enter a valid date and time";
    else if (deadline.getTime() <= now.getTime()) errors.deadline = "Deadline must be in the future";
  }

  return errors;
}

// Form state -> the JSON body POST /drives expects. Call only when
// validateDriveForm returned no errors.
export function buildDrivePayload(form) {
  const description = String(form.description || "").trim();
  const ctc = String(form.ctcOrStipend || "").trim();
  return {
    title: String(form.title).trim(),
    type: form.type,
    description: description || null,
    ctc_or_stipend: ctc || null,
    eligibility_rules: {
      branches: [...form.branches],
      min_cgpa: isBlank(form.minCgpa) ? null : Number(form.minCgpa),
      max_backlogs: isBlank(form.maxBacklogs) ? null : Number(form.maxBacklogs),
      batch_years: parseBatchYears(form.batchYears).years,
    },
    // Only used to score applicants against their resume; never blocks anyone from applying.
    required_skills: [...(form.requiredSkills || [])],
    // The datetime-local value is in the browser's local time; send an
    // unambiguous UTC instant (the API rejects deadlines with no timezone).
    deadline: new Date(form.deadline).toISOString(),
  };
}

// Rules object from the API -> short human strings for badges.
export function summarizeRules(rules) {
  const r = rules || {};
  const parts = [];
  if (Array.isArray(r.branches) && r.branches.length > 0) {
    parts.push("Branches: " + r.branches.join(", "));
  }
  if (r.min_cgpa !== null && r.min_cgpa !== undefined) {
    parts.push("Min CGPA " + r.min_cgpa);
  }
  if (r.max_backlogs !== null && r.max_backlogs !== undefined) {
    parts.push(r.max_backlogs === 0 ? "No backlogs" : "Max " + r.max_backlogs + " backlogs");
  }
  if (Array.isArray(r.batch_years) && r.batch_years.length > 0) {
    parts.push("Batch: " + r.batch_years.join(", "));
  }
  return parts.length > 0 ? parts : ["Open to all students"];
}

// A drive stored as "open" whose deadline has passed is effectively closed.
export function effectiveStatus(drive, now = new Date()) {
  if (drive.status === "open" && new Date(drive.deadline).getTime() <= now.getTime()) {
    return "expired";
  }
  return drive.status;
}

// Which student-profile fields are missing (drives that filter on them will
// show the student as not eligible until these are filled in).
export function missingProfileFields(profile) {
  const missing = [];
  if (!profile) return missing;
  if (isBlank(profile.branch)) missing.push("branch");
  if (profile.cgpa === null || profile.cgpa === undefined) missing.push("CGPA");
  if (profile.batch_year === null || profile.batch_year === undefined) missing.push("batch year");
  return missing;
}
