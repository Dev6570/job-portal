import test from "node:test";
import assert from "node:assert/strict";
import {
  actionLabel,
  appliedDriveIds,
  applyState,
  countByStatus,
  hasMatchScores,
  pipelineSteps,
  statusLabel,
  statusTone,
} from "./applications.js";

test("every status has a label and a tone; unknown values fall back safely", () => {
  for (const s of ["applied", "shortlisted", "interview", "selected", "rejected"]) {
    assert.ok(statusLabel(s).length > 0);
    assert.notEqual(statusTone(s), "slate");
  }
  assert.equal(statusLabel("weird"), "weird");
  assert.equal(statusTone("weird"), "slate");
  assert.equal(statusLabel(null), "");
});

test("action labels read as verbs, rejected is plain Reject", () => {
  assert.equal(actionLabel("shortlisted"), "Shortlist");
  assert.equal(actionLabel("interview"), "Move to interview");
  assert.equal(actionLabel("selected"), "Mark selected");
  assert.equal(actionLabel("rejected"), "Reject");
});

test("pipeline steps mark earlier stages done and the current one current", () => {
  const steps = pipelineSteps("interview");
  assert.deepEqual(steps.map((s) => s.state), ["done", "done", "current", "upcoming"]);
  assert.deepEqual(steps.map((s) => s.key), ["applied", "shortlisted", "interview", "selected"]);
});

test("a freshly applied application is on the first step", () => {
  assert.deepEqual(pipelineSteps("applied").map((s) => s.state), ["current", "upcoming", "upcoming", "upcoming"]);
});

test("selected shows every step done", () => {
  assert.ok(pipelineSteps("selected").every((s) => s.state === "done"));
});

test("rejected and unknown statuses have no steps", () => {
  assert.deepEqual(pipelineSteps("rejected"), []);
  assert.deepEqual(pipelineSteps("nonsense"), []);
});

test("appliedDriveIds collects drive ids and tolerates null", () => {
  const apps = [{ drive: { id: "d1" } }, { drive: { id: "d2" } }];
  assert.deepEqual([...appliedDriveIds(apps)].sort(), ["d1", "d2"]);
  assert.equal(appliedDriveIds(null).size, 0);
});

test("applyState: applied beats eligible, eligible can apply, everything else cannot", () => {
  const applied = new Set(["d1"]);
  assert.equal(applyState({ id: "d1", eligibility: { eligible: true } }, applied), "applied");
  assert.equal(applyState({ id: "d1", eligibility: { eligible: false } }, applied), "applied");
  assert.equal(applyState({ id: "d2", eligibility: { eligible: true } }, applied), "can_apply");
  assert.equal(applyState({ id: "d2", eligibility: { eligible: false } }, applied), "not_eligible");
  assert.equal(applyState({ id: "d2" }, applied), "not_eligible");
});

test("countByStatus zero-fills and ignores unknown statuses", () => {
  assert.deepEqual(countByStatus([]), { applied: 0, shortlisted: 0, interview: 0, selected: 0, rejected: 0 });
  const counts = countByStatus([{ status: "applied" }, { status: "applied" }, { status: "rejected" }, { status: "??" }]);
  assert.equal(counts.applied, 2);
  assert.equal(counts.rejected, 1);
  assert.equal(countByStatus(null).selected, 0);
});

test("hasMatchScores is true only when some score is filled in (0 counts)", () => {
  assert.equal(hasMatchScores([{ match_score: null }, {}]), false);
  assert.equal(hasMatchScores([{ match_score: null }, { match_score: 0 }]), true);
  assert.equal(hasMatchScores(undefined), false);
});
