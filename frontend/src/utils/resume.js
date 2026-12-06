// Pure helpers for the resume UI. No React, no network, so they can be unit
// tested with node --test. The server is the real authority: it decides the
// file type from the file's own bytes, enforces the size cap and validates the
// skill names. The checks here only save a round trip and give friendlier text.
import { scoreTone } from "./assessments.js";

export const MAX_RESUME_BYTES = 5 * 1024 * 1024;
export const MAX_REQUIRED_SKILLS = 30;

// "1.5 MB", "230 KB", "12 B"
export function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

// Returns a message if the chosen file should not be uploaded, else null.
export function resumeFileProblem(file) {
  if (!file) return "Choose a file first";
  const name = String(file.name || "");
  if (/\.doc$/i.test(name)) return "Old .doc files are not supported. Save it as .docx or export a PDF";
  if (!/\.(pdf|docx)$/i.test(name)) return "Upload a PDF or a .docx Word file";
  if (!file.size) return "That file is empty";
  if (file.size > MAX_RESUME_BYTES) {
    return "That file is " + formatBytes(file.size) + ". The limit is " + formatBytes(MAX_RESUME_BYTES);
  }
  return null;
}

// "3 skills found in your PDF"
export function resumeSummary(resume) {
  if (!resume) return "";
  const count = resume.skills.length;
  const kind = resume.source === "docx" ? "Word file" : "PDF";
  return count + (count === 1 ? " skill" : " skills") + " found in your " + kind;
}

// ---- skill picker (company drive form) ----

function key(name) {
  return String(name).trim().toLowerCase();
}

// Skills not yet chosen whose name contains the query (case-insensitive).
// An empty query returns every unchosen skill.
export function filterSkills(all, query, selected) {
  const chosen = new Set((selected || []).map(key));
  const q = key(query || "");
  return (all || []).filter((name) => !chosen.has(key(name)) && (q === "" || key(name).includes(q)));
}

// New list with `name` added: no duplicates (any case), never beyond `max`.
export function addSkill(selected, name, max = MAX_REQUIRED_SKILLS) {
  const list = selected || [];
  if (list.length >= max) return list;
  if (list.some((s) => key(s) === key(name))) return list;
  return [...list, name];
}

export function removeSkill(selected, name) {
  return (selected || []).filter((s) => key(s) !== key(name));
}

// ---- match score ----

// 50 -> "50%", null/undefined -> "-"
export function formatMatch(score) {
  return score === null || score === undefined ? "-" : score + "%";
}

// Badge colour for a match score; no score is neutral.
export function matchTone(score) {
  return score === null || score === undefined ? "slate" : scoreTone(score);
}
