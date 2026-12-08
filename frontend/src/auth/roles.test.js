import test from "node:test";
import assert from "node:assert/strict";
import { homePathForRole, navLinksForRole, ROLES } from "./roles.js";

test("company gets Drives, student gets Drives, Applications, Assessments and Interviews, admin gets none", () => {
  assert.deepEqual(navLinksForRole(ROLES.COMPANY).map((l) => l.to), ["/company", "/company/drives"]);
  assert.deepEqual(navLinksForRole(ROLES.STUDENT).map((l) => l.to), ["/student", "/student/drives", "/student/applications", "/student/assessments", "/student/interviews", "/student/profile"]);
  assert.deepEqual(navLinksForRole(ROLES.ADMIN), []);
  assert.deepEqual(navLinksForRole("nonsense"), []);
});

test("the Dashboard link is the role's home path", () => {
  for (const role of [ROLES.COMPANY, ROLES.STUDENT]) {
    assert.equal(navLinksForRole(role)[0].to, homePathForRole(role));
  }
});
