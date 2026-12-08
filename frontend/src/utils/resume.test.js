import test from "node:test";
import assert from "node:assert/strict";
import {
  MAX_RESUME_BYTES,
  addSkill,
  filterSkills,
  formatBytes,
  formatMatch,
  matchTone,
  removeSkill,
  resumeFileProblem,
  resumeSummary,
} from "./resume.js";

const file = (name, size = 1000) => ({ name, size });

test("formatBytes", () => {
  assert.equal(formatBytes(0), "0 B");
  assert.equal(formatBytes(900), "900 B");
  assert.equal(formatBytes(2048), "2 KB");
  assert.equal(formatBytes(5 * 1024 * 1024), "5.0 MB");
  assert.equal(formatBytes(1.5 * 1024 * 1024), "1.5 MB");
  assert.equal(formatBytes(-1), "");
  assert.equal(formatBytes(NaN), "");
});

test("pdf and docx files within the limit are fine, in any letter case", () => {
  assert.equal(resumeFileProblem(file("cv.pdf")), null);
  assert.equal(resumeFileProblem(file("My Resume.DOCX")), null);
  assert.equal(resumeFileProblem(file("a.b.pdf", MAX_RESUME_BYTES)), null);
});

test("no file, wrong types, empty and oversized files are refused with a reason", () => {
  assert.match(resumeFileProblem(null), /Choose a file/);
  assert.match(resumeFileProblem(file("cv.txt")), /PDF or a .docx/);
  assert.match(resumeFileProblem(file("cv.png")), /PDF or a .docx/);
  assert.match(resumeFileProblem(file("cv")), /PDF or a .docx/);
  assert.match(resumeFileProblem(file("cv.pdf.exe")), /PDF or a .docx/);
  assert.match(resumeFileProblem(file("cv.pdf", 0)), /empty/);
  assert.match(resumeFileProblem(file("cv.pdf", MAX_RESUME_BYTES + 1)), /limit is 5.0 MB/);
});

test("old .doc files get a specific hint", () => {
  assert.match(resumeFileProblem(file("cv.doc")), /\.docx/);
  assert.match(resumeFileProblem(file("cv.doc")), /Old \.doc/);
});

test("resumeSummary", () => {
  assert.equal(resumeSummary(null), "");
  assert.equal(resumeSummary({ skills: ["A", "B", "C"], source: "pdf" }), "3 skills found in your PDF");
  assert.equal(resumeSummary({ skills: ["A"], source: "docx" }), "1 skill found in your Word file");
  assert.equal(resumeSummary({ skills: [], source: "pdf" }), "0 skills found in your PDF");
});

const ALL = ["Python", "Java", "JavaScript", "Node.js", "Go"];

test("filterSkills hides chosen skills and matches case-insensitively", () => {
  assert.deepEqual(filterSkills(ALL, "", []), ALL);
  assert.deepEqual(filterSkills(ALL, "JAVA", []), ["Java", "JavaScript"]);
  assert.deepEqual(filterSkills(ALL, "java", ["java"]), ["JavaScript"]);
  assert.deepEqual(filterSkills(ALL, "zzz", []), []);
  assert.deepEqual(filterSkills(ALL, "  js ", []), ["Node.js"]); // spaces are trimmed; only "Node.js" contains "js"
  assert.deepEqual(filterSkills(undefined, "x", undefined), []);
});

test("addSkill ignores duplicates in any case and respects the maximum", () => {
  assert.deepEqual(addSkill([], "Python"), ["Python"]);
  assert.deepEqual(addSkill(["Python"], "python"), ["Python"]);
  assert.deepEqual(addSkill(["Python"], "Java"), ["Python", "Java"]);
  assert.deepEqual(addSkill(["A", "B"], "C", 2), ["A", "B"]);
  assert.deepEqual(addSkill(undefined, "Go"), ["Go"]);
});

test("addSkill and removeSkill do not mutate their input", () => {
  const base = Object.freeze(["Python"]);
  assert.deepEqual(addSkill(base, "Java"), ["Python", "Java"]);
  assert.deepEqual(removeSkill(base, "python"), []);
  assert.deepEqual(base, ["Python"]);
});

test("removeSkill ignores case and unknown names", () => {
  assert.deepEqual(removeSkill(["Python", "Java"], "JAVA"), ["Python"]);
  assert.deepEqual(removeSkill(["Python"], "Go"), ["Python"]);
  assert.deepEqual(removeSkill(undefined, "Go"), []);
});

test("formatMatch keeps 0 distinct from no score", () => {
  assert.equal(formatMatch(0), "0%");
  assert.equal(formatMatch(50), "50%");
  assert.equal(formatMatch(null), "-");
  assert.equal(formatMatch(undefined), "-");
});

test("matchTone: no score is neutral, 0 is a real (red) score", () => {
  assert.equal(matchTone(null), "slate");
  assert.equal(matchTone(undefined), "slate");
  assert.equal(matchTone(0), "red");
  assert.equal(matchTone(50), "amber");
  assert.equal(matchTone(100), "emerald");
});
