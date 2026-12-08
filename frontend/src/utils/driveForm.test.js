import test from "node:test";
import assert from "node:assert/strict";
import {
  buildDrivePayload,
  effectiveStatus,
  emptyDriveForm,
  missingProfileFields,
  parseBatchYears,
  summarizeRules,
  validateDriveForm,
} from "./driveForm.js";

const NOW = new Date("2026-11-17T10:00:00Z");

function validForm(overrides = {}) {
  return { ...emptyDriveForm(), title: "Backend Engineer", deadline: "2099-01-01T10:00", ...overrides };
}

test("parseBatchYears accepts commas and spaces, dedupes and sorts", () => {
  assert.deepEqual(parseBatchYears("2027, 2026 2027"), { years: [2026, 2027], invalid: [] });
  assert.deepEqual(parseBatchYears(""), { years: [], invalid: [] });
});

test("parseBatchYears flags junk and out-of-range years", () => {
  assert.deepEqual(parseBatchYears("2026, abc, 99, 1850").invalid, ["abc", "99", "1850"]);
  assert.deepEqual(parseBatchYears("2026, abc").years, [2026]);
});

test("a minimal form is valid", () => {
  assert.deepEqual(validateDriveForm(validForm(), NOW), {});
});

test("title and deadline are required", () => {
  const errors = validateDriveForm(emptyDriveForm(), NOW);
  assert.ok(errors.title);
  assert.ok(errors.deadline);
});

test("past, invalid and exactly-now deadlines are rejected", () => {
  assert.equal(validateDriveForm(validForm({ deadline: "2020-01-01T10:00" }), NOW).deadline, "Deadline must be in the future");
  assert.ok(validateDriveForm(validForm({ deadline: "not-a-date" }), NOW).deadline);
});

test("cgpa must be 0-10, backlogs a whole number, years 4 digits", () => {
  assert.ok(validateDriveForm(validForm({ minCgpa: "11" }), NOW).minCgpa);
  assert.ok(validateDriveForm(validForm({ minCgpa: "abc" }), NOW).minCgpa);
  assert.equal(validateDriveForm(validForm({ minCgpa: "0" }), NOW).minCgpa, undefined);
  assert.ok(validateDriveForm(validForm({ maxBacklogs: "1.5" }), NOW).maxBacklogs);
  assert.ok(validateDriveForm(validForm({ maxBacklogs: "-1" }), NOW).maxBacklogs);
  assert.equal(validateDriveForm(validForm({ maxBacklogs: "0" }), NOW).maxBacklogs, undefined);
  assert.ok(validateDriveForm(validForm({ batchYears: "26" }), NOW).batchYears);
});

test("payload: blanks become null, numbers become numbers, deadline is a UTC instant", () => {
  const form = validForm({
    title: "  Backend Engineer ",
    ctcOrStipend: "12 LPA",
    branches: ["CSE", "IT"],
    minCgpa: "7.5",
    maxBacklogs: "0",
    batchYears: "2027, 2026",
  });
  const payload = buildDrivePayload(form);
  assert.equal(payload.title, "Backend Engineer");
  assert.equal(payload.description, null);
  assert.equal(payload.ctc_or_stipend, "12 LPA");
  assert.deepEqual(payload.eligibility_rules, {
    branches: ["CSE", "IT"],
    min_cgpa: 7.5,
    max_backlogs: 0, // 0 must survive: it means "no backlogs allowed", not "no limit"
    batch_years: [2026, 2027],
  });
  assert.ok(payload.deadline.endsWith("Z"));
  assert.equal(new Date(payload.deadline).getTime(), new Date(form.deadline).getTime());
});

test("payload: untouched rule fields are null / empty, meaning no restriction", () => {
  const payload = buildDrivePayload(validForm());
  assert.deepEqual(payload.eligibility_rules, { branches: [], min_cgpa: null, max_backlogs: null, batch_years: [] });
});

test("summarizeRules", () => {
  assert.deepEqual(summarizeRules({}), ["Open to all students"]);
  assert.deepEqual(summarizeRules(null), ["Open to all students"]);
  assert.deepEqual(
    summarizeRules({ branches: ["CSE", "IT"], min_cgpa: 7.5, max_backlogs: 0, batch_years: [2026] }),
    ["Branches: CSE, IT", "Min CGPA 7.5", "No backlogs", "Batch: 2026"]
  );
  assert.deepEqual(summarizeRules({ min_cgpa: 0, max_backlogs: 2 }), ["Min CGPA 0", "Max 2 backlogs"]);
});

test("effectiveStatus marks a lapsed open drive as expired", () => {
  assert.equal(effectiveStatus({ status: "open", deadline: "2026-11-01T00:00:00Z" }, NOW), "expired");
  assert.equal(effectiveStatus({ status: "open", deadline: "2026-12-01T00:00:00Z" }, NOW), "open");
  assert.equal(effectiveStatus({ status: "closed", deadline: "2026-12-01T00:00:00Z" }, NOW), "closed");
});

test("missingProfileFields", () => {
  assert.deepEqual(missingProfileFields({ branch: null, cgpa: null, batch_year: null, backlogs: 0 }), ["branch", "CGPA", "batch year"]);
  assert.deepEqual(missingProfileFields({ branch: "CSE", cgpa: 0, batch_year: 2026 }), []);
  assert.deepEqual(missingProfileFields(undefined), []);
});

test("a form with no picked skills sends an empty required_skills list", () => {
  assert.deepEqual(emptyDriveForm().requiredSkills, []);
  assert.deepEqual(buildDrivePayload(validForm()).required_skills, []);
});

test("picked skills are sent as a copy, in order", () => {
  const form = validForm({ requiredSkills: ["Python", "Docker"] });
  const payload = buildDrivePayload(form);
  assert.deepEqual(payload.required_skills, ["Python", "Docker"]);
  assert.notEqual(payload.required_skills, form.requiredSkills); // not the same array
});

test("required skills never end up inside the eligibility rules", () => {
  const payload = buildDrivePayload(validForm({ requiredSkills: ["Python"] }));
  assert.deepEqual(Object.keys(payload.eligibility_rules).sort(), ["batch_years", "branches", "max_backlogs", "min_cgpa"]);
});

test("more than 30 required skills is a form error", () => {
  const many = Array.from({ length: 31 }, (_, i) => "Skill" + i);
  assert.ok(validateDriveForm(validForm({ requiredSkills: many }), NOW).requiredSkills);
  assert.equal(validateDriveForm(validForm({ requiredSkills: many.slice(0, 30) }), NOW).requiredSkills, undefined);
});
