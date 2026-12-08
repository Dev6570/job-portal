// Pure helpers for the student profile form (no React, no network).
import { BRANCHES } from "./branches.js";

function isBlank(value) {
  return value === null || value === undefined || String(value).trim() === "";
}

// Map a stored branch onto the canonical spelling from BRANCHES when it only
// differs by case/spacing ("cse " -> "CSE"). Unknown values are kept as-is so
// the form never silently throws away what is stored.
export function canonicalBranch(branch) {
  if (isBlank(branch)) return "";
  const key = String(branch).trim().replace(/\s+/g, " ").toLowerCase();
  const hit = BRANCHES.find((b) => b.value.toLowerCase() === key);
  return hit ? hit.value : String(branch).trim();
}

// Dropdown options: the canonical list, plus the student's current value
// when it is not on that list (so it stays selectable).
export function branchOptions(currentBranch) {
  const current = canonicalBranch(currentBranch);
  const options = BRANCHES.map((b) => ({ value: b.value, label: b.label }));
  if (current && !options.some((o) => o.value === current)) {
    options.push({ value: current, label: current + " (current)" });
  }
  return options;
}

// student_profile from the API -> form state (all strings, as inputs need).
export function profileToForm(profile) {
  const p = profile || {};
  return {
    fullName: p.full_name || "",
    branch: canonicalBranch(p.branch),
    cgpa: p.cgpa === null || p.cgpa === undefined ? "" : String(p.cgpa),
    backlogs: p.backlogs === null || p.backlogs === undefined ? "0" : String(p.backlogs),
    batchYear: p.batch_year === null || p.batch_year === undefined ? "" : String(p.batch_year),
  };
}

// Returns { fieldName: "message" }; an empty object means valid.
export function validateProfileForm(form) {
  const errors = {};

  const name = String(form.fullName || "").trim();
  if (!name) errors.fullName = "Full name is required";
  else if (name.length > 255) errors.fullName = "Full name must be 255 characters or fewer";

  if (!isBlank(form.cgpa)) {
    const cgpa = Number(form.cgpa);
    if (Number.isNaN(cgpa) || cgpa < 0 || cgpa > 10) errors.cgpa = "Enter a number between 0 and 10";
  }

  // Backlogs is required (the server stores a number, not "unknown"): 0 means none.
  if (isBlank(form.backlogs)) {
    errors.backlogs = "Enter 0 if you have no backlogs";
  } else {
    const backlogs = Number(form.backlogs);
    if (!Number.isInteger(backlogs) || backlogs < 0 || backlogs > 50) {
      errors.backlogs = "Enter a whole number between 0 and 50";
    }
  }

  if (!isBlank(form.batchYear)) {
    const year = Number(form.batchYear);
    if (!Number.isInteger(year) || year < 2000 || year > 2100) {
      errors.batchYear = "Enter a 4-digit year, e.g. 2026";
    }
  }

  return errors;
}

// Form state -> PATCH /students/me body. Call only when validation passed.
export function buildProfilePayload(form) {
  return {
    full_name: String(form.fullName).trim(),
    branch: isBlank(form.branch) ? null : String(form.branch).trim(),
    cgpa: isBlank(form.cgpa) ? null : Number(form.cgpa),
    backlogs: Number(form.backlogs),
    batch_year: isBlank(form.batchYear) ? null : Number(form.batchYear),
  };
}
