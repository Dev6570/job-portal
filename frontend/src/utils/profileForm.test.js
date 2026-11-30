import test from "node:test";
import assert from "node:assert/strict";
import {
  branchOptions,
  buildProfilePayload,
  canonicalBranch,
  profileToForm,
  validateProfileForm,
} from "./profileForm.js";

function validForm(overrides = {}) {
  return { fullName: "Asha Rao", branch: "CSE", cgpa: "8.5", backlogs: "0", batchYear: "2026", ...overrides };
}

test("canonicalBranch fixes case and spacing, keeps unknown values, blanks to empty", () => {
  assert.equal(canonicalBranch("cse"), "CSE");
  assert.equal(canonicalBranch("  It "), "IT");
  assert.equal(canonicalBranch("Computer Science"), "Computer Science");
  assert.equal(canonicalBranch(null), "");
  assert.equal(canonicalBranch("   "), "");
});

test("branchOptions appends a current value that is not on the canonical list", () => {
  const plain = branchOptions("CSE");
  assert.equal(plain.length, 7);
  const extra = branchOptions("Computer Science");
  assert.equal(extra.length, 8);
  assert.deepEqual(extra[7], { value: "Computer Science", label: "Computer Science (current)" });
  assert.equal(branchOptions(null).length, 7);
});

test("profileToForm turns an empty profile into blank inputs with backlogs 0", () => {
  assert.deepEqual(profileToForm({ full_name: "A", branch: null, cgpa: null, backlogs: 0, batch_year: null }), {
    fullName: "A", branch: "", cgpa: "", backlogs: "0", batchYear: "",
  });
  assert.deepEqual(profileToForm(null), { fullName: "", branch: "", cgpa: "", backlogs: "0", batchYear: "" });
  assert.equal(profileToForm({ full_name: "A", cgpa: 0, backlogs: 2, batch_year: 2026 }).cgpa, "0");
});

test("a complete form is valid; a name-only profile is valid too", () => {
  assert.deepEqual(validateProfileForm(validForm()), {});
  assert.deepEqual(validateProfileForm(validForm({ branch: "", cgpa: "", batchYear: "" })), {});
});

test("required and range checks", () => {
  assert.ok(validateProfileForm(validForm({ fullName: "  " })).fullName);
  assert.ok(validateProfileForm(validForm({ cgpa: "11" })).cgpa);
  assert.ok(validateProfileForm(validForm({ cgpa: "abc" })).cgpa);
  assert.equal(validateProfileForm(validForm({ cgpa: "0" })).cgpa, undefined);
  assert.ok(validateProfileForm(validForm({ backlogs: "" })).backlogs);
  assert.ok(validateProfileForm(validForm({ backlogs: "1.5" })).backlogs);
  assert.ok(validateProfileForm(validForm({ backlogs: "-1" })).backlogs);
  assert.ok(validateProfileForm(validForm({ batchYear: "26" })).batchYear);
  assert.ok(validateProfileForm(validForm({ batchYear: "3000" })).batchYear);
});

test("payload: numbers are numbers, blanks are null, backlogs 0 survives", () => {
  assert.deepEqual(buildProfilePayload(validForm({ fullName: "  Asha Rao " })), {
    full_name: "Asha Rao", branch: "CSE", cgpa: 8.5, backlogs: 0, batch_year: 2026,
  });
  assert.deepEqual(buildProfilePayload(validForm({ branch: "", cgpa: "", batchYear: "" })), {
    full_name: "Asha Rao", branch: null, cgpa: null, backlogs: 0, batch_year: null,
  });
});
