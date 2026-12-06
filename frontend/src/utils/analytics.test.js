import test from "node:test";
import assert from "node:assert/strict";
import {
  barLayout,
  branchRateRows,
  fillClass,
  formatRate,
  inPlayCount,
  parseBatchYearInput,
  pluralise,
  stageRows,
  truncateLabel,
} from "./analytics.js";

const STAGES = [
  { status: "applied", count: 2, percent_of_applicants: 33 },
  { status: "shortlisted", count: 1, percent_of_applicants: 17 },
  { status: "interview", count: 1, percent_of_applicants: 17 },
  { status: "selected", count: 1, percent_of_applicants: 17 },
  { status: "rejected", count: 1, percent_of_applicants: 17 },
];

test("formatRate keeps a real 0 distinct from no data", () => {
  assert.equal(formatRate(0), "0%");
  assert.equal(formatRate(67), "67%");
  assert.equal(formatRate(null), "-");
  assert.equal(formatRate(undefined), "-");
});

test("pluralise", () => {
  assert.equal(pluralise(1, "student", "students"), "1 student");
  assert.equal(pluralise(0, "student", "students"), "0 students");
  assert.equal(pluralise(5, "student", "students"), "5 students");
});

test("truncateLabel shortens with ASCII dots and handles odd input", () => {
  assert.equal(truncateLabel("CSE"), "CSE");
  assert.equal(truncateLabel("Computer Science and Engineering", 18), "Computer Scienc..."); // 15 characters + "..." = 18
  assert.equal(truncateLabel("x".repeat(18), 18), "x".repeat(18));
  assert.equal(truncateLabel(null), "");
  assert.equal(truncateLabel(undefined), "");
  assert.equal(truncateLabel("abcdef", 1), "a...");
});

test("fillClass returns full class names and a neutral fallback", () => {
  assert.equal(fillClass("emerald"), "fill-emerald-500");
  assert.equal(fillClass("nonsense"), "fill-slate-400");
  assert.equal(fillClass(undefined), "fill-slate-400");
});

test("stageRows keeps the server's order and shows counts with percentages", () => {
  const rows = stageRows(STAGES);
  assert.deepEqual(rows.map((r) => r.key), ["applied", "shortlisted", "interview", "selected", "rejected"]);
  assert.deepEqual(rows.map((r) => r.label), ["Applied", "Shortlisted", "Interview", "Selected", "Rejected"]);
  assert.equal(rows[0].valueText, "2 (33%)");
  assert.equal(rows[3].tone, "emerald");
  assert.equal(rows[4].tone, "red");
});

test("stageRows with no applicants shows plain zeros (the server sends no percentages)", () => {
  const rows = stageRows(STAGES.map((s) => ({ ...s, count: 0, percent_of_applicants: null })));
  assert.ok(rows.every((r) => r.value === 0 && r.valueText === "0"));
  assert.deepEqual(stageRows(undefined), []);
});

test("inPlayCount adds the three stages still open", () => {
  assert.equal(inPlayCount(STAGES), 4);
  assert.equal(inPlayCount([]), 0);
  assert.equal(inPlayCount(undefined), 0);
});

test("branchRateRows draws the placement rate and shows no-data as an empty bar", () => {
  const rows = branchRateRows([
    { branch: "CSE", students: 3, with_application: 3, placed: 2, placement_rate: 67 },
    { branch: "ECE", students: 2, with_application: 1, placed: 0, placement_rate: 0 },
    { branch: "ME", students: 0, with_application: 0, placed: 0, placement_rate: null },
  ]);
  assert.deepEqual(rows.map((r) => r.value), [67, 0, 0]);
  assert.equal(rows[0].valueText, "67% (2 of 3)");
  assert.equal(rows[1].valueText, "0% (0 of 2)");
  assert.equal(rows[2].valueText, "- (0 of 0)");
});

test("barLayout scales bars to the largest value", () => {
  const layout = barLayout([{ key: "a", label: "A", value: 10 }, { key: "b", label: "B", value: 5 }], { width: 600, labelWidth: 100, valueWidth: 100 });
  assert.equal(layout.trackWidth, 400);
  assert.equal(layout.rows[0].barWidth, 400);
  assert.equal(layout.rows[1].barWidth, 200);
  assert.equal(layout.max, 10);
});

test("barLayout: zero gets no bar, a tiny positive value still gets a visible sliver", () => {
  const layout = barLayout([{ key: "a", label: "A", value: 0 }, { key: "b", label: "B", value: 1 }, { key: "c", label: "C", value: 10000 }], { width: 600, labelWidth: 100, valueWidth: 100 });
  assert.equal(layout.rows[0].barWidth, 0);
  assert.equal(layout.rows[1].barWidth, 3);
  assert.equal(layout.rows[2].barWidth, 400);
});

test("barLayout: an explicit max (percent charts) and clamping above it", () => {
  const layout = barLayout([{ key: "a", label: "A", value: 50 }, { key: "b", label: "B", value: 150 }], { width: 600, labelWidth: 100, valueWidth: 100, max: 100 });
  assert.equal(layout.rows[0].barWidth, 200);
  assert.equal(layout.rows[1].barWidth, 400); // clamped to the track
});

test("barLayout: all-zero rows do not divide by zero, and rows stack downwards", () => {
  const layout = barLayout([{ key: "a", label: "A", value: 0 }, { key: "b", label: "B", value: 0 }], { rowHeight: 30 });
  assert.ok(layout.rows.every((r) => r.barWidth === 0));
  assert.equal(layout.height, 60);
  assert.ok(layout.rows[1].barY > layout.rows[0].barY);
  assert.equal(layout.max, 1);
});

test("barLayout copes with no rows, junk values and long labels", () => {
  assert.equal(barLayout([]).height, 34);
  const layout = barLayout([{ key: "a", label: "x".repeat(40), value: NaN }, { key: "b", label: "B", value: -5 }]);
  assert.ok(layout.rows.every((r) => r.barWidth === 0));
  assert.equal(layout.rows[0].labelText.length, 18);
});

test("barLayout never mutates its input rows", () => {
  const rows = Object.freeze([Object.freeze({ key: "a", label: "A", value: 3 })]);
  const layout = barLayout(rows);
  assert.equal(layout.rows[0].key, "a");
  assert.equal(rows[0].labelText, undefined);
});

test("parseBatchYearInput: blank means every batch, years are checked", () => {
  assert.deepEqual(parseBatchYearInput(""), { ok: true, year: null });
  assert.deepEqual(parseBatchYearInput("   "), { ok: true, year: null });
  assert.deepEqual(parseBatchYearInput(null), { ok: true, year: null });
  assert.deepEqual(parseBatchYearInput(" 2026 "), { ok: true, year: 2026 });
  assert.equal(parseBatchYearInput("26").ok, false);
  assert.equal(parseBatchYearInput("abcd").ok, false);
  assert.equal(parseBatchYearInput("20266").ok, false);
  assert.equal(parseBatchYearInput("1999").ok, false);
  assert.equal(parseBatchYearInput("2101").ok, false);
  assert.equal(parseBatchYearInput("2000").ok, true);
  assert.equal(parseBatchYearInput("2100").ok, true);
});
