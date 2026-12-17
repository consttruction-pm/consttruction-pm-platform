import assert from "node:assert/strict";
import test from "node:test";

import type { WorkspaceWbsNode } from "./workspace-model.js";
import {
  buildWbsHierarchy,
  wbsActivityCounts,
  wbsMoveAvailability,
  wbsMovePlan,
  wbsSubtreeIds,
} from "./workspace-wbs-hierarchy.js";

function node(
  id: string,
  parentWbsId: string | null,
  sequenceNumber: number,
  localCode = id,
): WorkspaceWbsNode {
  return {
    id,
    parentKind: parentWbsId ? "wbs" : "project",
    parentWbsId,
    localCode,
    name: `Name ${id}`,
    sequenceNumber,
    recordRevision: 1,
  };
}

test("hierarchy flattens depth-first in persisted sibling order", () => {
  const rows = buildWbsHierarchy([
    node("B", "A", 20),
    node("A", null, 10),
    node("C", "A", 10),
    node("D", "C", 5),
  ]);
  assert.deepEqual(rows.map((row) => row.node.id), ["A", "C", "D", "B"]);
  assert.deepEqual(rows.map((row) => row.depth), [1, 2, 3, 2]);
  assert.deepEqual(rows.map((row) => row.hasChildren), [true, true, false, false]);
});

test("siblings sort by sequence, then local code, then id", () => {
  const rows = buildWbsHierarchy([
    node("z", null, 0, "B"),
    node("y", null, 0, "A"),
    node("x", null, 0, "A"),
  ]);
  assert.deepEqual(rows.map((row) => row.node.id), ["x", "y", "z"]);
});

test("an orphan is promoted to the root and flagged, never dropped", () => {
  const rows = buildWbsHierarchy([node("orphan", "missing", 1), node("root", null, 2)]);
  assert.deepEqual(rows.map((row) => row.node.id), ["orphan", "root"]);
  assert.equal(rows[0].orphan, true);
  assert.equal(rows[1].orphan, false);
});

test("cycles cannot loop or duplicate rows", () => {
  const rows = buildWbsHierarchy([node("a", "b", 1), node("b", "a", 1)]);
  assert.equal(rows.length, 2);
  assert.deepEqual(new Set(rows.map((row) => row.node.id)), new Set(["a", "b"]));
});

test("duplicate node ids render once", () => {
  const rows = buildWbsHierarchy([node("a", null, 1), node("a", null, 2)]);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].node.sequenceNumber, 1);
});

test("activity counts ignore unknown WBS references and count repeats", () => {
  const counts = wbsActivityCounts([{ wbsId: "a" }, { wbsId: "a" }, { wbsId: "b" }]);
  assert.equal(counts.get("a"), 2);
  assert.equal(counts.get("b"), 1);
  assert.equal(counts.get("missing"), undefined);
});

test("a move swaps the persisted sequence with the sibling in that direction", () => {
  const nodes = [node("a", null, 10), node("b", null, 20), node("c", null, 30)];
  assert.deepEqual(wbsMovePlan(nodes, "b", "up"), [
    { id: "b", localCode: "b", name: "Name b", sequenceNumber: 10, recordRevision: 1, parentKind: "project", parentWbsId: null },
    { id: "a", localCode: "a", name: "Name a", sequenceNumber: 20, recordRevision: 1, parentKind: "project", parentWbsId: null },
  ]);
  assert.deepEqual(wbsMovePlan(nodes, "b", "down")?.map((write) => [write.id, write.sequenceNumber]), [
    ["b", 30],
    ["c", 20],
  ]);
  // The first and the last sibling have nowhere to go, so no write is planned.
  assert.equal(wbsMovePlan(nodes, "a", "up"), null);
  assert.equal(wbsMovePlan(nodes, "c", "down"), null);
  assert.equal(wbsMovePlan(nodes, "missing", "up"), null);
});

test("a move stays inside the branch and steps past a tied sequence", () => {
  const nodes = [node("p", null, 1), node("q", null, 2), node("c1", "p", 5), node("c2", "p", 5)];
  // c1 and c2 share a sequence, so display order falls back to the code and a
  // swap would change nothing; the moved element takes one step instead.
  const plan = wbsMovePlan(nodes, "c2", "up");
  assert.deepEqual(plan, [
    { id: "c2", localCode: "c2", name: "Name c2", sequenceNumber: 4, recordRevision: 1, parentKind: "wbs", parentWbsId: "p" },
  ]);
  assert.deepEqual(
    buildWbsHierarchy(nodes.map((item) => (item.id === "c2" ? { ...item, sequenceNumber: 4 } : item)))
      .map((row) => row.node.id),
    ["p", "c2", "c1", "q"],
  );
  // c1 is already the first element of p's branch, so it has no sibling above
  // it; roots and children never mix.
  assert.equal(wbsMovePlan(nodes, "c1", "up"), null);
  assert.deepEqual(wbsMovePlan(nodes, "p", "down")?.map((write) => [write.id, write.sequenceNumber]), [
    ["p", 2],
    ["q", 1],
  ]);
});

test("move availability is decided per branch, not across the whole WBS", () => {
  const map = wbsMoveAvailability([node("a", null, 10), node("b", null, 20), node("only", "a", 3)]);
  assert.deepEqual(map.get("a"), { up: false, down: true });
  assert.deepEqual(map.get("b"), { up: true, down: false });
  assert.deepEqual(map.get("only"), { up: false, down: false });
});

test("subtree ids cover the node and every descendant only", () => {
  const nodes = [
    node("a", null, 1),
    node("b", "a", 1),
    node("c", "b", 1),
    node("d", "a", 2),
    node("e", null, 2),
  ];
  assert.deepEqual([...wbsSubtreeIds(nodes, "a")], ["a", "b", "c", "d"]);
  assert.deepEqual([...wbsSubtreeIds(nodes, "c")], ["c"]);
  assert.deepEqual([...wbsSubtreeIds(nodes, "missing")], []);
});
