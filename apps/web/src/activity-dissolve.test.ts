import assert from "node:assert/strict";
import test from "node:test";

import {
  ACTIVITY_DISSOLVE_CONTRACT_VERSION,
  activityDissolvePath,
  activityDissolveRequest,
  canDissolveActivity,
  dissolvePlan,
  dissolveRelationshipType,
  dissolveRefusal,
} from "./activity-dissolve.js";
import type { WorkspaceRelationshipRow } from "./workspace-model.js";

function link(
  predecessorId: string,
  successorId: string,
  type: WorkspaceRelationshipRow["type"],
  lagValue = "0",
): WorkspaceRelationshipRow {
  return {
    id: `${predecessorId}>${successorId}`,
    predecessorId,
    successorId,
    type,
    lagValue,
    lagUnit: "d",
    recordRevision: 1,
  };
}

test("dissolve addresses the canonical project-scoped activity route", () => {
  // The same shape the client already uses for /steps and /progress-history, and the
  // shape line 3's own contract request names. ids carry slashes and spaces in real data.
  assert.equal(
    activityDissolvePath("PRJ RPS/01", "A 130/1"),
    "/api/projects/PRJ%20RPS%2F01/p6/activities/A%20130%2F1/dissolve",
  );
  assert.deepEqual(
    activityDissolveRequest({ expectedRevision: 7, idempotencyKey: "key-1" }),
    {
      contract_version: ACTIVITY_DISSOLVE_CONTRACT_VERSION,
      expected_revision: 7,
      idempotency_key: "key-1",
      retain_lag: false,
    },
  );
  assert.equal(
    activityDissolveRequest({ expectedRevision: 7, idempotencyKey: "key-1", retainLag: true }).retain_lag,
    true,
  );
});

test("dissolve refuses exactly the rows Help leaves disabled", () => {
  // pages.txt:11287-11288 - no dissolve without both a predecessor and a successor.
  assert.equal(dissolveRefusal(undefined, [link("A", "B", "FS")]), "NO_ACTIVITY");
  assert.equal(dissolveRefusal("B", [link("B", "C", "FS")]), "NO_PREDECESSOR");
  assert.equal(dissolveRefusal("B", [link("A", "B", "FS")]), "NO_SUCCESSOR");
  assert.equal(dissolveRefusal("B", [link("A", "B", "FS"), link("B", "C", "FS")]), null);
  assert.equal(canDissolveActivity("B", [link("A", "B", "FS"), link("B", "C", "FF")]), true);
  assert.equal(canDissolveActivity("B", [link("A", "B", "FS")]), false);
});

test("the rejoined type takes its first half from the predecessor link and its second from the successor link", () => {
  assert.equal(dissolveRelationshipType("SF", "FF"), "SF");
  assert.equal(dissolveRelationshipType("SF", "FS"), "SS");
  assert.equal(dissolveRelationshipType("FS", "SS"), "FS");
  assert.equal(dissolveRelationshipType("SS", "SF"), "SF");
});

test("dissolve reproduces Help's worked example on pages.txt:11312-11321", () => {
  // A-B SF; B-C FF; B-D FS; B-E SF; B-F SS. Dissolving B must give
  // A-C SF, A-D SS, A-E SF, A-F SS - the same four rows, in that order.
  const rows = [
    link("A", "B", "SF"),
    link("B", "C", "FF"),
    link("B", "D", "FS"),
    link("B", "E", "SF"),
    link("B", "F", "SS"),
  ];
  const plan = dissolvePlan("B", rows);
  assert.deepEqual(
    plan.created.map((row) => `${row.predecessorId}-${row.successorId} ${row.type}`),
    ["A-C SF", "A-D SS", "A-E SF", "A-F SS"],
  );
  assert.deepEqual(plan.predecessorIds, ["A"]);
  assert.deepEqual(plan.successorIds, ["C", "D", "E", "F"]);
  // Every link that pointed at B goes away, from both sides.
  assert.deepEqual(plan.removed, ["A>B", "B>C", "B>D", "B>E", "B>F"]);
});

test("dissolve drops lag by default and adds the two halves when it is retained", () => {
  // pages.txt:11328-11331 - removed by default; "the lag from the predecessor
  // relationship is added to the lag from the successor relationship" with Retain lag.
  const rows = [link("A", "B", "SF", "2"), link("B", "C", "FF", "3"), link("B", "D", "FS", "1.5")];
  assert.deepEqual(
    dissolvePlan("B", rows).created.map((row) => `${row.successorId} ${row.lagValue}${row.lagUnit}`),
    ["C 0d", "D 0d"],
  );
  assert.deepEqual(
    dissolvePlan("B", rows, { retainLag: true }).created.map((row) => `${row.successorId} ${row.lagValue}${row.lagUnit}`),
    ["C 5d", "D 3.5d"],
  );
});

test("dissolve pairs every predecessor with every successor", () => {
  const rows = [
    link("A", "B", "FS"),
    link("Z", "B", "SS"),
    link("B", "C", "FF"),
  ];
  const plan = dissolvePlan("B", rows);
  // A-B is FS, so the rejoined link keeps F on A's side and takes C's side (F) from B-C FF.
  assert.deepEqual(
    plan.created.map((row) => `${row.predecessorId}-${row.successorId} ${row.type}`),
    ["A-C FF", "Z-C SF"],
  );
});
