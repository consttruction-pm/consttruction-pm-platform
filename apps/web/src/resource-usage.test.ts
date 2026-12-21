import assert from "node:assert/strict";
import test from "node:test";

import type { AssignmentPeriod, AssignmentRecord } from "./workspace-assignments.js";
import { weekStartOffset } from "./workspace-calendars.js";
import {
  buildResourceUsage,
  groupResourceUsageBuckets,
  groupResourceUsagePeriods,
  resourceUsageBucketBounds,
  normalizeDecimalText,
  parseAssignmentRate,
  resourceUsageResolveKey,
  summarizeResourceUsageRates,
  type CapacityResolution,
} from "./resource-usage.js";

function assignment(overrides: Partial<AssignmentRecord> = {}): AssignmentRecord {
  return {
    assignmentId: "AS-1",
    activityId: "A100",
    resourceId: "RPS-CIVIL-CREW",
    roleId: null,
    units: "8",
    actualUnits: null,
    remainingUnits: null,
    plannedCost: "1200",
    actualCost: null,
    remainingCost: null,
    unit: "crew-day",
    currency: "USD",
    calendarId: "CUBI-RPS-CAL",
    calendarVersion: null,
    note: null,
    isDriving: null,
    unitsPerTime: "4",
    unitsPerTimePeriod: "day",
    hoursPerUnitsTimePeriod: "8",
    ...overrides,
  };
}

function period(overrides: Partial<AssignmentPeriod> = {}): AssignmentPeriod {
  // A stored row carries the second series and its provenance (PDF p. 492); a fixture that
  // says nothing about them reads as a bucket with no separate remaining plan.
  const stored: AssignmentPeriod = {
    assignmentId: "AS-1",
    activityId: "A100",
    resourceId: "RPS-CIVIL-CREW",
    periodStart: "2026-09-30",
    units: "4",
    cost: "640.5",
    remainingUnits: null,
    remainingCost: null,
    origin: "MANUAL",
  };
  return Object.assign(
    stored,
    Object.fromEntries(Object.entries(overrides).filter(([, value]) => value !== undefined)),
  );
}

function resolved(capacity: string): CapacityResolution {
  return {
    status: "resolved",
    capacity,
    basis: "day",
    identity: "identity-1",
    source: "preview-fixture:capacity",
    errorCode: null,
  };
}

test("normalizeDecimalText canonicalizes stored decimals without changing values", () => {
  assert.equal(normalizeDecimalText("08.500"), "8.5");
  assert.equal(normalizeDecimalText("0.000"), "0");
  assert.equal(normalizeDecimalText("-0.0"), "0");
  assert.equal(normalizeDecimalText("-0.250"), "-0.25");
  assert.equal(normalizeDecimalText("100"), "100");
});

test("resource usage resolves one cache key per period and time definition", () => {
  assert.equal(
    resourceUsageResolveKey("2026-09-30", "DAY", "8.0"),
    "2026-09-30|day|8",
  );
  assert.equal(
    resourceUsageResolveKey("2026-09-30", "hour", "08"),
    "2026-09-30|hour|8",
  );
});

test("groupResourceUsagePeriods keeps only the selected resource and sums stored values exactly", () => {
  const groups = groupResourceUsagePeriods([
    period({ assignmentId: "AS-1", units: "0.1", cost: "0.2" }),
    period({ assignmentId: "AS-2", units: "0.2", cost: "0.3" }),
    period({ assignmentId: "AS-1", periodStart: "2026-10-16", units: "5", cost: "400" }),
    period({ assignmentId: "AS-9", resourceId: "OTHER", units: "99", cost: "99" }),
  ], "RPS-CIVIL-CREW");
  assert.deepEqual(groups.map((group) => group.periodStart), ["2026-09-30", "2026-10-16"]);
  assert.deepEqual(groups[0].assignmentIds, ["AS-1", "AS-2"]);
  assert.equal(groups[0].demandUnits, "0.3");
  assert.equal(groups[0].demandCost, "0.5");
  assert.equal(groups[1].demandUnits, "5");
});

test("parseAssignmentRate requires every stored Units/Time component and a known basis", () => {
  assert.deepEqual(parseAssignmentRate(assignment()), {
    assignmentId: "AS-1",
    unitsPerTime: "4",
    basis: "day",
    hoursPerTimePeriod: "8",
  });
  assert.equal(parseAssignmentRate(assignment({ unitsPerTime: null })), null);
  assert.equal(parseAssignmentRate(assignment({ unitsPerTimePeriod: null })), null);
  assert.equal(parseAssignmentRate(assignment({ hoursPerUnitsTimePeriod: null })), null);
  assert.equal(parseAssignmentRate(assignment({ unitsPerTimePeriod: "fortnight" })), null);
  assert.equal(parseAssignmentRate(assignment({ unitsPerTime: "not-a-decimal" })), null);
  assert.equal(parseAssignmentRate(assignment({ hoursPerUnitsTimePeriod: "0" })), null);
});

test("summarizeResourceUsageRates combines comparable rates and refuses partial or mixed definitions", () => {
  const group = {
    periodStart: "2026-09-30",
    assignmentIds: ["AS-1", "AS-2"],
    demandUnits: "8",
    demandCost: "100",
  };
  const comparable = summarizeResourceUsageRates(group, new Map([
    ["AS-1", assignment({ unitsPerTime: "4", unitsPerTimePeriod: "day", hoursPerUnitsTimePeriod: "8" })],
    ["AS-2", assignment({ assignmentId: "AS-2", unitsPerTime: "2.5", unitsPerTimePeriod: "day", hoursPerUnitsTimePeriod: "8.0" })],
  ]));
  assert.deepEqual(comparable, {
    state: "comparable",
    unitsPerTime: "6.5",
    basis: "day",
    hoursPerTimePeriod: "8",
  });

  assert.equal(summarizeResourceUsageRates(group, new Map([
    ["AS-1", assignment({ unitsPerTime: null })],
    ["AS-2", assignment({ assignmentId: "AS-2", unitsPerTime: null })],
  ])).state, "missing");

  assert.equal(summarizeResourceUsageRates(group, new Map([
    ["AS-1", assignment()],
    ["AS-2", assignment({ assignmentId: "AS-2", unitsPerTime: null })],
  ])).state, "partial");

  assert.equal(summarizeResourceUsageRates(group, new Map([
    ["AS-1", assignment()],
    ["AS-2", assignment({ assignmentId: "AS-2", unitsPerTimePeriod: "week" })],
  ])).state, "mixed");

  assert.equal(summarizeResourceUsageRates(group, new Map([
    ["AS-1", assignment()],
    ["AS-2", assignment({ assignmentId: "AS-2", hoursPerUnitsTimePeriod: "7.5" })],
  ])).state, "mixed");
});

test("buildResourceUsage compares summed Units/Time with the resolved capacity and reports excess exactly", () => {
  const group = {
    periodStart: "2026-09-30",
    assignmentIds: ["AS-1", "AS-2"],
    demandUnits: "16",
    demandCost: "100",
  };
  const assignments = new Map([
    ["AS-1", assignment({ unitsPerTime: "12", unitsPerTimePeriod: "day", hoursPerUnitsTimePeriod: "8" })],
    ["AS-2", assignment({ assignmentId: "AS-2", unitsPerTime: "4", unitsPerTimePeriod: "day", hoursPerUnitsTimePeriod: "8" })],
  ]);
  const key = resourceUsageResolveKey("2026-09-30", "day", "8");
  const [over] = buildResourceUsage([group], assignments, new Map([[key, resolved("8")]]));
  assert.equal(over.status, "overallocated");
  assert.equal(over.unitsPerTime, "16");
  assert.equal(over.capacity, "8");
  assert.equal(over.excess, "8");
  assert.equal(over.capacityIdentity, "identity-1");
  assert.equal(over.capacitySource, "preview-fixture:capacity");

  const [within] = buildResourceUsage([group], assignments, new Map([[key, resolved("16")]]));
  assert.equal(within.status, "within");
  assert.equal(within.excess, null);
});

test("buildResourceUsage never invents capacity or combines unrunnable rows", () => {
  const group = {
    periodStart: "2026-09-30",
    assignmentIds: ["AS-1"],
    demandUnits: "4",
    demandCost: "10",
  };
  const assignments = new Map([["AS-1", assignment()]]);
  const key = resourceUsageResolveKey("2026-09-30", "day", "8");

  const [missing] = buildResourceUsage([group], assignments, new Map([[key, {
    status: "not-registered",
    capacity: null,
    basis: null,
    identity: null,
    source: null,
    errorCode: "RESOURCE_CAPACITY_NOT_REGISTERED",
  } satisfies CapacityResolution]]));
  assert.equal(missing.status, "missing-capacity");
  assert.equal(missing.capacity, null);
  assert.equal(missing.errorCode, "RESOURCE_CAPACITY_NOT_REGISTERED");

  const [conflict] = buildResourceUsage([group], assignments, new Map([[key, {
    status: "conflict",
    capacity: null,
    basis: null,
    identity: null,
    source: null,
    errorCode: "CAPACITY_SEGMENTS_OVERLAP",
  } satisfies CapacityResolution]]));
  assert.equal(conflict.status, "capacity-conflict");

  const [unresolved] = buildResourceUsage([group], assignments, new Map());
  assert.equal(unresolved.status, "capacity-error");
  assert.equal(unresolved.errorCode, "RESOURCE_CAPACITY_RESOLUTION_MISSING");

  const [noRate] = buildResourceUsage([group], new Map([["AS-1", assignment({ unitsPerTime: null })]]), new Map());
  assert.equal(noRate.status, "missing-rate");
  assert.equal(noRate.unitsPerTime, null);
});

test("usage buckets group stored period starts by day, Monday week and calendar month", () => {
  assert.deepEqual(resourceUsageBucketBounds("2026-09-30", "day"), {
    start: "2026-09-30",
    end: "2026-09-30",
  });
  assert.deepEqual(resourceUsageBucketBounds("2026-09-30", "week"), {
    start: "2026-09-28",
    end: "2026-10-04",
  });
  assert.deepEqual(resourceUsageBucketBounds("2026-10-04", "week"), {
    start: "2026-09-28",
    end: "2026-10-04",
  });
  assert.deepEqual(resourceUsageBucketBounds("2026-10-05", "week"), {
    start: "2026-10-05",
    end: "2026-10-11",
  });
  assert.deepEqual(resourceUsageBucketBounds("2026-02-01", "month"), {
    start: "2026-02-01",
    end: "2026-02-28",
  });
  assert.deepEqual(resourceUsageBucketBounds("2024-02-29", "month"), {
    start: "2024-02-01",
    end: "2024-02-29",
  });
  assert.equal(resourceUsageBucketBounds("2026-13-01", "month"), null);
  assert.equal(resourceUsageBucketBounds("not-a-date", "week"), null);
});

test("the stored starting day moves only the week boundary a usage bucket carries", () => {
  // 2026-09-30 is a Wednesday. It sits in the week starting Saturday 2026-09-26, in the
  // one starting Sunday 2026-09-27, and in Monday's 2026-09-28 - the seven-day span and
  // its length stay the same, which is all the General tab's field claims to change.
  assert.deepEqual(resourceUsageBucketBounds("2026-09-30", "week", weekStartOffset("saturday")), {
    start: "2026-09-26",
    end: "2026-10-02",
  });
  assert.deepEqual(resourceUsageBucketBounds("2026-09-30", "week", weekStartOffset("sunday")), {
    start: "2026-09-27",
    end: "2026-10-03",
  });
  assert.deepEqual(resourceUsageBucketBounds("2026-09-30", "week", weekStartOffset("monday")), {
    start: "2026-09-28",
    end: "2026-10-04",
  });
  // The window's own derivation returns zero for a blank, unread or unprintable day, so
  // an unset tab reproduces the Monday bucket the pinned test above measures.
  assert.equal(weekStartOffset(""), 0);
  assert.equal(weekStartOffset(undefined), 0);
  assert.equal(weekStartOffset("funday"), 0);
  assert.deepEqual(
    resourceUsageBucketBounds("2026-09-30", "week", weekStartOffset("funday")),
    resourceUsageBucketBounds("2026-09-30", "week"),
  );
  // A day and a month carry no week boundary, so the stored day changes neither.
  for (const offset of [0, weekStartOffset("saturday"), weekStartOffset("sunday")]) {
    assert.deepEqual(resourceUsageBucketBounds("2026-09-30", "day", offset), {
      start: "2026-09-30",
      end: "2026-09-30",
    });
    assert.deepEqual(resourceUsageBucketBounds("2026-09-30", "month", offset), {
      start: "2026-09-01",
      end: "2026-09-30",
    });
  }
  // Every stored start stays inside the bucket it is grouped into, whatever the boundary,
  // which is the property a rotated label must never break.
  // Every stored start stays inside the bucket it is grouped into, every one is counted
  // exactly once and the amounts stay the same, whatever the boundary - the number of
  // buckets itself may grow (Tuesday and Wednesday split when Wednesday starts the week),
  // which is what a different boundary means, not a lost period.
  const groups = groupResourceUsagePeriods(
    [
      period({ periodStart: "2026-09-29", units: "12", cost: "960" }),
      period({ periodStart: "2026-09-30", units: "4", cost: "320" }),
      period({ periodStart: "2026-10-16", units: "0.5", cost: "40.25" }),
    ],
    "RPS-CIVIL-CREW",
  );
  const expectedBuckets: Record<string, number> = {
    "": 2,
    monday: 2,
    saturday: 2,
    sunday: 2,
    wednesday: 3,
  };
  for (const day of Object.keys(expectedBuckets)) {
    const buckets = groupResourceUsageBuckets(groups, "week", new Set(), weekStartOffset(day));
    assert.deepEqual(
      buckets.map((bucket) => [bucket.bucketStart, bucket.bucketEnd]),
      buckets.map((bucket) => {
        const span = new Date(`${bucket.bucketStart}T00:00:00Z`);
        span.setUTCDate(span.getUTCDate() + 6);
        return [bucket.bucketStart, span.toISOString().slice(0, 10)];
      }),
      `${day}: every bucket spans exactly seven days`,
    );
    assert.equal(buckets.length, expectedBuckets[day], day);
    assert.deepEqual(
      buckets.flatMap((bucket) => bucket.periodStarts).sort(),
      ["2026-09-29", "2026-09-30", "2026-10-16"],
      day,
    );
    for (const bucket of buckets) {
      for (const start of bucket.periodStarts) {
        assert.ok(bucket.bucketStart <= start && start <= bucket.bucketEnd, `${day} ${start}`);
      }
    }
    assert.equal(
      buckets.reduce((sum, bucket) => sum + Number(bucket.demandUnits ?? 0), 0),
      16.5,
      day,
    );
  }
});

test("usage buckets sum stored values exactly and keep overallocated period counts", () => {
  const groups = groupResourceUsagePeriods(
    [
      period({ periodStart: "2026-09-30", units: "12", cost: "960" }),
      period({ periodStart: "2026-10-02", assignmentId: "AS-2", units: "4", cost: "320" }),
      period({ periodStart: "2026-10-16", units: "0.5", cost: "40.25" }),
      period({ periodStart: "not-a-date", units: "1", cost: "8" }),
    ],
    "RPS-CIVIL-CREW",
  );
  const weekly = groupResourceUsageBuckets(groups, "week", new Set(["2026-09-30"]));
  assert.deepEqual(weekly.map((bucket) => [bucket.bucketStart, bucket.demandUnits, bucket.demandCost, bucket.overallocatedPeriods]), [
    ["2026-09-28", "16", "1280", 1],
    ["2026-10-12", "0.5", "40.25", 0],
    ["not-a-date", "1", "8", 0],
  ]);
  assert.deepEqual(weekly[0].periodStarts, ["2026-09-30", "2026-10-02"]);
  assert.deepEqual(weekly[0].assignmentIds, ["AS-1", "AS-2"]);

  const monthly = groupResourceUsageBuckets(groups, "month");
  assert.deepEqual(monthly.map((bucket) => [bucket.bucketStart, bucket.bucketEnd, bucket.demandUnits]), [
    ["2026-09-01", "2026-09-30", "12"],
    ["2026-10-01", "2026-10-31", "4.5"],
    ["not-a-date", "not-a-date", "1"],
  ]);
});
