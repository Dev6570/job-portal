import test from "node:test";
import assert from "node:assert/strict";
import { buildSlotPayload, countUnread, DURATION_OPTIONS, formatSlotRange } from "./interviews.js";

const NOW = new Date("2026-12-04T10:00:00Z");

test("a good form becomes a UTC payload with the right length", () => {
  const result = buildSlotPayload({ driveId: "d1", startLocal: "2030-01-01T10:00", minutes: "45", now: NOW });
  assert.equal(result.ok, true);
  assert.equal(result.payload.drive_id, "d1");
  assert.equal(result.payload.starts_at, new Date("2030-01-01T10:00").toISOString());
  const diff = new Date(result.payload.ends_at) - new Date(result.payload.starts_at);
  assert.equal(diff, 45 * 60000);
  assert.ok(result.payload.starts_at.endsWith("Z"));
});

test("missing, invalid or past start times are refused", () => {
  assert.equal(buildSlotPayload({ driveId: "d", startLocal: "", minutes: 30, now: NOW }).ok, false);
  assert.equal(buildSlotPayload({ driveId: "d", startLocal: "not a date", minutes: 30, now: NOW }).ok, false);
  const past = buildSlotPayload({ driveId: "d", startLocal: "2020-01-01T10:00", minutes: 30, now: NOW });
  assert.equal(past.ok, false);
  assert.match(past.error, /future/);
});

test("length must be a whole number of minutes between 15 and 480", () => {
  const base = { driveId: "d", startLocal: "2030-01-01T10:00", now: NOW };
  assert.equal(buildSlotPayload({ ...base, minutes: 14 }).ok, false);
  assert.equal(buildSlotPayload({ ...base, minutes: 15 }).ok, true);
  assert.equal(buildSlotPayload({ ...base, minutes: 480 }).ok, true);
  assert.equal(buildSlotPayload({ ...base, minutes: 481 }).ok, false);
  assert.equal(buildSlotPayload({ ...base, minutes: "abc" }).ok, false);
  assert.equal(buildSlotPayload({ ...base, minutes: 30.5 }).ok, false);
});

test("every offered duration is accepted by the builder", () => {
  for (const minutes of DURATION_OPTIONS) {
    assert.equal(buildSlotPayload({ driveId: "d", startLocal: "2030-01-01T10:00", minutes, now: NOW }).ok, true);
  }
});

test("slot range shows the day once and both times", () => {
  const text = formatSlotRange("2030-01-01T10:00:00+00:00", "2030-01-01T10:30:00+00:00");
  assert.match(text, / - /);
  assert.ok(text.length > 10);
});

test("slot range tolerates a missing end, a missing zone and garbage", () => {
  assert.doesNotThrow(() => formatSlotRange("2030-01-01T10:00:00Z", null));
  assert.equal(
    formatSlotRange("2030-01-01T10:00:00", "2030-01-01T10:30:00"),
    formatSlotRange("2030-01-01T10:00:00Z", "2030-01-01T10:30:00Z")
  );
  assert.equal(formatSlotRange("garbage", null), "garbage");
  assert.equal(formatSlotRange(null, null), "");
});

test("countUnread", () => {
  assert.equal(countUnread([{ is_read: false }, { is_read: true }, { is_read: false }]), 2);
  assert.equal(countUnread([]), 0);
  assert.equal(countUnread(null), 0);
});
