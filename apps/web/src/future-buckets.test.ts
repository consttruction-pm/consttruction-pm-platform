/**
 * RES-007 client evidence for the future-bucket rules and their transport.
 *
 * Two halves, in the shape the assignment suite established. The rules half proves the grid
 * grays and refuses the same cell the server does (G57535-02 PDF p. 248), reports the Manual
 * curve a typed bucket earns (p. 245) and shows the field the link option fills (p. 247).
 * The transport half proves the three verbs of the 'Edit Future Periods' box (p. 492) reach
 * the route family with the cell unconverted, and that a browser build without PUT or DELETE
 * says so instead of falling back to the reference-file POST.
 */

import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  assignmentCurve,
  bucketEntryIsReadable,
  bucketIsEditable,
  bucketRefusal,
  buildFutureBucketPayload,
  DEFAULT_BUCKET_INTERVAL,
  FUTURE_BUCKET_TIMESCALES,
  linkedBucketPair,
} from "./future-buckets.js";
import {
  deleteFutureBucket,
  editFutureBucket,
  parseAssignmentPeriod,
  planFutureBucket,
} from "./workspace-assignments.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };
const BASE = "/api/projects/project-1/p6/resource-assignment-periods";

function periodEnvelope(period: Record<string, unknown> = {}, contract = "p6-resource-write-api.v1") {
  return {
    contract_version: contract,
    kind: "resource_assignment_period",
    scope: { tenant_id: "t1", project_id: "project-1", project_revision: 4 },
    period: {
      assignment_id: "AS-1",
      activity_id: "A100",
      resource_id: "RPS-CIVIL-CREW",
      period_start: "2026-10-01",
      units: "8",
      cost: "0",
      ...period,
    },
  };
}

type VerbCalls = {
  posts: { path: string; request: unknown; idempotencyKey?: string }[];
  puts: { path: string; request: unknown }[];
  deletes: { path: string; request: unknown }[];
};

function verbTransport(
  result: ApiResult<unknown>,
  calls: VerbCalls,
  verbs: { put?: boolean; delete?: boolean } = {},
): ApiTransport {
  return {
    async get() {
      return result as ApiResult<never>;
    },
    async post(path, request, _context, idempotencyKey) {
      calls.posts.push({ path, request, idempotencyKey });
      return result as ApiResult<never>;
    },
    ...(verbs.put === false
      ? {}
      : {
          async put(path, request) {
            calls.puts.push({ path, request });
            return result as ApiResult<never>;
          },
        }),
    ...(verbs.delete === false
      ? {}
      : {
          async delete(path, request) {
            calls.deletes.push({ path, request });
            return result as ApiResult<never>;
          },
        }),
  } as ApiTransport;
}

function calls(): VerbCalls {
  return { posts: [], puts: [], deletes: [] };
}

// ------------------------------------------------------------ the grid's own rules

test("the interval preference decides which buckets the grid opens, on both sides", () => {
  // PDF p. 248: an interval of Week leaves weekly and coarser buckets editable.
  assert.equal(bucketIsEditable({ timescale: "week", interval: "week" }), true);
  assert.equal(bucketIsEditable({ timescale: "month", interval: "week" }), true);
  assert.equal(bucketIsEditable({ timescale: "financial_period", interval: "week" }), true);
  assert.equal(bucketIsEditable({ timescale: "day", interval: "week" }), false);
  assert.equal(bucketIsEditable({ timescale: "hour", interval: "week" }), false);
  // Unset interval is the finest one, so today's behaviour stays intact (audit decision D4).
  assert.equal(bucketIsEditable({ timescale: "hour", interval: DEFAULT_BUCKET_INTERVAL }), true);
  // The same words the route table uses, so a select cannot offer a bucket the server names
  // differently.
  assert.deepEqual([...FUTURE_BUCKET_TIMESCALES], [
    "hour", "day", "week", "month", "quarter", "financial_period", "year",
  ]);
});

test("a gray cell carries the refusal the route answers with", () => {
  assert.equal(bucketRefusal({ timescale: "day", interval: "week" }), "BUCKET_INTERVAL_NOT_EDITABLE");
  assert.equal(bucketRefusal({ timescale: "fortnight", interval: "week" }), "UNSUPPORTED_BUCKET_TIMESCALE");
  assert.equal(
    bucketRefusal({ timescale: "week", interval: "week", editable: { planned: true, remaining: false } }),
    "BUCKET_FIELD_NOT_EDITABLE",
  );
  assert.equal(bucketRefusal({ timescale: "week", interval: "week" }), null);
});

test("the cell vocabulary matches the parser's, including the refused ambiguities", () => {
  // p. 161 writes "3d6h"; p. 226 lists the increments a bucket is entered in.
  assert.equal(bucketEntryIsReadable("1d"), true);
  assert.equal(bucketEntryIsReadable("8"), true);
  assert.equal(bucketEntryIsReadable("1.5mo"), true);
  assert.equal(bucketEntryIsReadable("1m"), false);
  assert.equal(bucketEntryIsReadable("-3h"), false);
  assert.equal(bucketEntryIsReadable("junk"), false);
});

test("a typed bucket is what shows the Manual curve", () => {
  // PDF p. 245.
  assert.equal(assignmentCurve(["IMPORTED"]), null);
  assert.equal(assignmentCurve(["IMPORTED", "MANUAL"]), "Manual");
  assert.equal(assignmentCurve([null, undefined]), null);
});

test("the link option fills the other field only for not started work", () => {
  // PDF p. 247, both directions.
  assert.deepEqual(
    linkedBucketPair({ linkPlannedAndAtCompletion: true, notStarted: true, planned: "8", remaining: null }),
    { planned: "8", remaining: "8" },
  );
  assert.deepEqual(
    linkedBucketPair({ linkPlannedAndAtCompletion: true, notStarted: true, planned: null, remaining: "6" }),
    { planned: "6", remaining: "6" },
  );
  assert.deepEqual(
    linkedBucketPair({ linkPlannedAndAtCompletion: true, notStarted: false, planned: "8", remaining: null }),
    { planned: "8", remaining: null },
  );
});

// ------------------------------------------------------------- the stored row model

test("a stored bucket reads both series and its provenance", () => {
  const typed = parseAssignmentPeriod(periodEnvelope({
    remaining_units: "6",
    remaining_cost: "60",
    origin: "MANUAL",
    curve: "Manual",
  }));
  assert.equal(typed.units, "8");
  assert.equal(typed.remainingUnits, "6");
  assert.equal(typed.remainingCost, "60");
  assert.equal(typed.origin, "MANUAL");

  // Absent is not zero: the read model of an imported row has no second series.
  const imported = parseAssignmentPeriod(
    periodEnvelope({ origin: "IMPORTED" }, "p6-resource-read-api.v1"),
  );
  assert.equal(imported.remainingUnits, null);
  assert.equal(imported.remainingCost, null);
  assert.equal(imported.origin, "IMPORTED");

  assert.throws(() => parseAssignmentPeriod(periodEnvelope({ remaining_units: "lots" })), /INVALID_ASSIGNMENT_PERIOD_RECORD/);
});

// ------------------------------------------------------------------- the three verbs

test("typing a bucket posts the cell unconverted to the plan route", async () => {
  const track = calls();
  const result = await planFutureBucket(
    verbTransport({ ok: true, data: periodEnvelope({ remaining_units: "8" }) }, track),
    CONTEXT,
    {
      assignmentId: "AS-1",
      periodStart: "2026-10-01",
      plannedUnits: " 1d ",
      remainingUnits: "",
      timescale: "week",
      interval: "week",
      linkPlannedAndAtCompletion: true,
      notStarted: true,
    },
  );
  assert.equal(result.ok, true);
  if (result.ok) assert.equal(result.data.remainingUnits, "8");
  assert.equal(track.posts.length, 1);
  assert.equal(track.posts[0].path, `${BASE}/plan`);
  // "1d" reaches the server as "1d": the Unit/Time conversion is the server's (PDF p. 248).
  const sent = track.posts[0].request as Record<string, unknown>;
  assert.deepEqual(sent, {
    assignment_id: "AS-1",
    period_start: "2026-10-01",
    planned_units: "1d",
    timescale: "week",
    interval: "week",
    not_started: true,
  });
  // The mirror is the project's own setting, so the request must not state it at all
  // (audit decision D6); the route answers LINK_PLANNED_AND_AT_COMPLETION_IS_A_PROJECT_SETTING
  // for a caller that tries. deepEqual alone would pass on an undefined-valued key, so the
  // absence is asserted on its own.
  assert.equal(Object.hasOwn(sent, "link_planned_and_at_completion"), false);
  assert.equal(typeof track.posts[0].idempotencyKey, "string");
});

test("re-typing a bucket is a PUT on the cell itself, without a duplicate identity", async () => {
  const track = calls();
  const result = await editFutureBucket(
    verbTransport({ ok: true, data: periodEnvelope({ units: "16" }) }, track),
    CONTEXT,
    { assignmentId: "AS-1", periodStart: "2026-10-01", plannedUnits: "2d", plannedCost: "", timescale: "week" },
  );
  assert.equal(result.ok, true);
  assert.deepEqual(track.puts, [{
    path: `${BASE}/AS-1/2026-10-01`,
    request: { planned_units: "2d", timescale: "week" },
  }]);
});

test("deleting a bucket reports the store's answer, not an assumed success", async () => {
  const track = calls();
  const removed = await deleteFutureBucket(
    verbTransport({ ok: true, data: { kind: "resource_assignment_period_delete", assignment_id: "AS-1", period_start: "2026-10-01", deleted: true } }, track),
    CONTEXT,
    { assignmentId: "AS-1", periodStart: "2026-10-01" },
  );
  assert.equal(removed.ok, true);
  if (removed.ok) assert.deepEqual(removed.data, { assignmentId: "AS-1", periodStart: "2026-10-01", deleted: true });
  assert.deepEqual(track.deletes, [{ path: `${BASE}/AS-1/2026-10-01`, request: {} }]);

  const absent = await deleteFutureBucket(
    verbTransport({ ok: true, data: { kind: "resource_assignment_period_delete", assignment_id: "AS-1", period_start: "2026-11-01", deleted: false } }, calls()),
    CONTEXT,
    { assignmentId: "AS-1", periodStart: "2026-11-01" },
  );
  assert.equal(absent.ok, true);
  if (absent.ok) assert.equal(absent.data.deleted, false);
});

test("a refusal from the route reaches the caller as its own code", async () => {
  const track = calls();
  const refused = await planFutureBucket(
    verbTransport(
      { ok: false, error: { code: "BUCKET_INTERVAL_NOT_EDITABLE", retryable: false, message_key: "error.p6.future_bucket.not_editable", available_actions: [] } },
      track,
    ),
    CONTEXT,
    { assignmentId: "AS-1", periodStart: "2026-10-01", plannedUnits: "2h", timescale: "hour", interval: "day" },
  );
  assert.equal(refused.ok, false);
  if (!refused.ok) assert.equal(refused.error.code, "BUCKET_INTERVAL_NOT_EDITABLE");
});

test("a build without the verb says so instead of using the reference-file POST", async () => {
  const track = calls();
  const noPut = await editFutureBucket(
    verbTransport({ ok: true, data: periodEnvelope() }, track, { put: false }),
    CONTEXT,
    { assignmentId: "AS-1", periodStart: "2026-10-01", plannedUnits: "1d" },
  );
  assert.equal(noPut.ok, false);
  if (!noPut.ok) assert.equal(noPut.error.code, "TRANSPORT_VERB_UNAVAILABLE");

  const noDelete = await deleteFutureBucket(
    verbTransport({ ok: true, data: {} }, track, { delete: false }),
    CONTEXT,
    { assignmentId: "AS-1", periodStart: "2026-10-01" },
  );
  assert.equal(noDelete.ok, false);
  if (!noDelete.ok) assert.equal(noDelete.error.code, "TRANSPORT_VERB_UNAVAILABLE");
  // Nothing was quietly posted to the legacy shape instead.
  assert.deepEqual(track.posts, []);
});

test("an unusable draft never reaches the transport", async () => {
  const track = calls();
  const bad = await planFutureBucket(
    verbTransport({ ok: true, data: periodEnvelope() }, track),
    CONTEXT,
    { assignmentId: "AS-1", periodStart: "10/01/2026", plannedUnits: "1d" },
  );
  assert.equal(bad.ok, false);
  if (!bad.ok) assert.equal(bad.error.code, "INVALID_ASSIGNMENT_PERIOD_START");
  assert.deepEqual(track.posts, []);

  assert.throws(
    () => buildFutureBucketPayload({ assignmentId: "", periodStart: "2026-10-01", plannedUnits: "1d" }),
    /FUTURE_BUCKET_ASSIGNMENT_REQUIRED/,
  );
});
