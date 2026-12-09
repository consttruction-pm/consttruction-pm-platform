import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import {
  extractScheduleCheck,
  filterScheduleReferences,
  renderScheduleCheck,
  runAuthoritativeSchedule,
  type ScheduleCodeReferenceCatalog,
} from "./schedule-cycle.js";

const catalog: ScheduleCodeReferenceCatalog = {
  contract_version: "schedule-code-reference.v1",
  reference_version: "0.8.7",
  as_of: "2026-10-23",
  summary: {
    requirement_count: 2,
    formula_count: 1,
    option_count: 1,
    option_status: { mapped_unverified: 1, known_gap: 0, not_inventoried: 0 },
    option_registry_valid: true,
    requirement_status: { mapped_unverified: 1, known_gap: 1, not_inventoried: 0 },
    documentation_review: {},
    parity_claimed_complete: false,
  },
  requirements: [
    {
      id: "SCH-001", area: "Scheduling / CPM", feature: "Early dates",
      description: "Calculate early start and finish from immutable inputs.",
      options: ["Data Date", "Schedule mode"], status: "mapped_unverified",
      known_gap: "", acceptance_evidence: [],
    },
    {
      id: "RES-001", area: "Resources", feature: "Resource leveling",
      description: "Respect resource calendars and effective capacity.",
      options: ["Capacity", "Priority"], status: "known_gap",
      known_gap: "Persistent capacity facts are not yet wired to the production query.",
      acceptance_evidence: [],
    },
  ],
  option_reference_version: "0.9.2",
  option_reference_as_of: "2026-10-23",
  formulas: [
    {
      id: "FRM-TF-001", feature: "Total Float",
      algorithm: "Selected late boundary minus early boundary.",
      inputs: ["early start", "late start"], options: ["Start Float", "Finish Float"],
      calendar_rules: "Use the project calculation calendar.", edge_cases: [],
      status: "unverified", known_gap: "",
    },
  ],
  options: [
    {
      id: "OPT-SCH-001", requirement_id: "SCH-001", area: "Scheduling / CPM",
      menu_path: "Schedule > Options", name: "Total Float calculation",
      values: ["Start Float", "Finish Float"], behavior: "Selects which early/late boundary drives float.",
      inputs: ["Early Start", "Late Start"], outputs: ["Total Float"],
      status: "mapped_unverified", known_gap: "",
      implementation_mapping_count: 2, regression_test_count: 1,
    },
  ],
  schedule_options_schema: [],
};

test("reference explorer searches feature, option and gap text", () => {
  const byOption = filterScheduleReferences(catalog, "data date", "all", "all");
  assert.deepEqual(byOption.requirements.map((item) => item.id), ["SCH-001"]);
  assert.deepEqual(byOption.formulas, []);

  const byGap = filterScheduleReferences(catalog, "persistent capacity", "all", "all");
  assert.deepEqual(byGap.requirements.map((item) => item.id), ["RES-001"]);
});

test("reference explorer filters evidence status and area separately", () => {
  const knownGaps = filterScheduleReferences(catalog, "", "known_gap", "all");
  assert.deepEqual(knownGaps.requirements.map((item) => item.id), ["RES-001"]);
  assert.deepEqual(knownGaps.formulas, []);
  assert.deepEqual(knownGaps.options, []);

  const resourceOnly = filterScheduleReferences(catalog, "", "all", "Resources");
  assert.deepEqual(resourceOnly.requirements.map((item) => item.id), ["RES-001"]);
  assert.deepEqual(resourceOnly.formulas, []);
  assert.deepEqual(resourceOnly.options.map((item) => item.id), []);
});

test("reference explorer can show formula-only results", () => {
  const result = filterScheduleReferences(catalog, "total float", "all", "all", "formulas");
  assert.deepEqual(result.requirements, []);
  assert.deepEqual(result.formulas.map((item) => item.id), ["FRM-TF-001"]);
  const optionResult = filterScheduleReferences(catalog, "total float", "all", "all", "options");
  assert.deepEqual(optionResult.options.map((item) => item.id), ["OPT-SCH-001"]);
  assert.deepEqual(optionResult.requirements, []);
  assert.deepEqual(optionResult.formulas, []);
});

const checkLabels = {
  checkTitle: "Schedule check",
  checkIntro: "Explicit checks.",
  checkRerunHint: "Re-run after fixes.",
  checkScope: "Scope",
  checkTotal: "Findings",
  checkErrors: "Errors",
  checkWarnings: "Warnings",
  checkInfo: "Info",
  checkRule: "Condition",
  checkSeverity: "Severity",
  checkCount: "Count",
  checkFindings: "Affected facts",
  checkNoFindings: "No findings.",
  checkOpenActivity: "Open activity",
  severityError: "Error",
  severityWarning: "Warning",
  severityInfo: "Info",
  ruleNegativeFloat: "Negative total float",
  ruleOpenStart: "No predecessor",
  ruleOpenFinish: "No successor",
  ruleActivityConstraint: "Activity constraint",
  ruleMandatoryConstraint: "Mandatory constraint",
  ruleNegativeLag: "Negative relationship lag",
};

const checkDocument = {
  schedule_check: {
    contract_version: "p6-schedule-check.v1",
    kind: "schedule_check",
    scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 4 },
    snapshot_id: "SNAP-1",
    snapshot_hash: "a".repeat(64),
    calculation_run_identity: "b".repeat(64),
    counts: { total: 2, ERROR: 0, WARNING: 1, INFO: 1 },
    rules: [
      { rule_id: "NEGATIVE_FLOAT", severity: "WARNING", count: 0 },
      { rule_id: "OPEN_START", severity: "WARNING", count: 1 },
      { rule_id: "OPEN_FINISH", severity: "WARNING", count: 0 },
      { rule_id: "ACTIVITY_CONSTRAINT", severity: "INFO", count: 1 },
      { rule_id: "MANDATORY_CONSTRAINT", severity: "WARNING", count: 0 },
      { rule_id: "NEGATIVE_LAG", severity: "INFO", count: 0 },
    ],
    findings: [
      {
        rule_id: "OPEN_START",
        severity: "WARNING",
        message: "activity A100 has no predecessor",
        activity_id: "A100",
        relationship_id: null,
        constraint_id: null,
        details: { predecessor_count: 0 },
      },
      {
        rule_id: "ACTIVITY_CONSTRAINT",
        severity: "INFO",
        message: "activity A140 carries START_NO_EARLIER_THAN on 2026-10-20",
        activity_id: "A140",
        relationship_id: null,
        constraint_id: null,
        details: { constraint_type: "START_NO_EARLIER_THAN", constraint_date: "2026-10-20" },
      },
    ],
  },
};

test("schedule check document is parsed as returned by the server", () => {
  const check = extractScheduleCheck(checkDocument);
  assert.ok(check);
  assert.equal(check.total, 2);
  assert.deepEqual(check.counts, { error: 0, warning: 1, info: 1 });
  assert.equal(check.rules.length, 6);
  assert.equal(check.rules[0].count, 0);
  assert.equal(check.findings[1].activityId, "A140");
  assert.equal(check.findings[1].details.constraint_date, "2026-10-20");
  assert.equal(check.snapshotId, "SNAP-1");
  assert.deepEqual(check.scope, { projectId: "P-1", projectRevision: 4 });
});

test("missing schedule check blocks are ignored and malformed ones fail", () => {
  assert.equal(extractScheduleCheck({}), null);
  assert.equal(extractScheduleCheck({ schedule_check: { contract_version: "old" } }), null);
  const invalid = {
    schedule_check: {
      ...checkDocument.schedule_check,
      rules: [{ rule_id: "OPEN_START", severity: "SEVERE", count: 1 }],
    },
  };
  assert.throws(() => extractScheduleCheck(invalid), /INVALID_SCHEDULE_CHECK_SEVERITY/);
});

test("schedule check markup lists every rule and links a finding to its activity", () => {
  const check = extractScheduleCheck(checkDocument);
  assert.ok(check);
  const markup = renderScheduleCheck(check, checkLabels);
  assert.match(markup, /data-schedule-check/);
  assert.match(markup, /data-check-total="2"/);
  assert.match(markup, /data-check-scope="P-1@4"/);
  assert.match(markup, /data-check-rule="NEGATIVE_FLOAT"[^>]*data-check-count="0"/);
  assert.match(markup, /data-check-rule="OPEN_FINISH"/);
  assert.match(markup, /data-check-finding data-check-rule="OPEN_START"/);
  assert.match(markup, /data-check-focus="A100"/);
  assert.match(markup, /START_NO_EARLIER_THAN · 2026-10-20/);
  assert.match(markup, />No predecessor</);
});

/**
 * SCH-006 on the client: the count the panel carries has to be the server's
 * count of the authoritative input, and a Read Only account (Help v26 p. 74)
 * must reach the schedule facts without publishing an input.
 */
const runContext: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const SNAPSHOT_COLLECTION = "/api/projects/P-1/p6/schedule/snapshots";
const SNAPSHOT_LATEST = SNAPSHOT_COLLECTION + "/latest";
const SESSION_PATH = "/api/session";
const QUERY_PATH = "/api/v1/schedule/query";

type Call = { method: string; path: string; body?: unknown };

function ok<T>(data: T): ApiResult<T> {
  return { ok: true, data };
}

function failure(code: string): ApiResult<never> {
  const error: ClientError = { code, retryable: false, message_key: "error.authorization.denied", available_actions: [] };
  return { ok: false, error };
}

function stubTransport(routes: Record<string, ApiResult<unknown>>): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const lookup = (method: string, path: string, body?: unknown): ApiResult<unknown> => {
    calls.push({ method, path, body });
    const result = routes[method + " " + path];
    if (result === undefined) throw new Error("UNSTUBBED_ROUTE " + method + " " + path);
    return result;
  };
  const transport = {
    get: async (path: string) => lookup("GET", path),
    post: async (path: string, body: unknown) => lookup("POST", path, body),
  };
  return { transport: transport as unknown as ApiTransport, calls };
}

/** The `schedule-query-result.v1` answer the authoritative query produces. */
function queryAnswer(activityCount: number, ids: string[]): ApiResult<unknown> {
  const activities: Record<string, unknown> = {};
  for (const id of ids) {
    activities[id] = {
      start: "2026-01-01T08:00:00+00:00",
      finish: "2026-01-04T17:00:00+00:00",
      duration: 4,
      critical: true,
    };
  }
  return ok({
    contract_version: "schedule-query-result.v1",
    answer: {
      data: {
        activities,
        activity_count: activityCount,
        project_finish: "2026-01-04T17:00:00+00:00",
        calculation_run_identity: "e".repeat(64),
      },
    },
  });
}

const sessionRoute = ok({ session_id: "S-1", user_id: "U-1", tenant_id: "T-1", roles: ["owner"] });

const publishedRoute = ok({
  contract_version: "p6-schedule-snapshot-api.v1",
  kind: "schedule_input_snapshot",
  snapshot_id: "SNAP-9",
  snapshot_hash: "a".repeat(64),
  calculation_identity: "b".repeat(64),
  activities: 180,
  relationships: 238,
  activity_id_digest: "c".repeat(64),
});

function summaryRoute(overrides: Record<string, unknown> = {}): ApiResult<unknown> {
  return ok({
    contract_version: "p6-schedule-snapshot-api.v1",
    kind: "schedule_input_snapshot_summary",
    snapshot_id: "SNAP-4",
    snapshot_hash: "d".repeat(64),
    calculation_identity: "b".repeat(64),
    scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 7 },
    activities: 180,
    relationships: 238,
    activity_id_digest: "c".repeat(64),
    ...overrides,
  });
}

test("a writer publishes the input and carries the server's activity count", async () => {
  const { transport, calls } = stubTransport({
    ["GET " + SESSION_PATH]: sessionRoute,
    ["POST " + SNAPSHOT_COLLECTION]: publishedRoute,
    ["POST " + QUERY_PATH]: queryAnswer(7, ["A1"]),
  });
  const run = await runAuthoritativeSchedule(transport, runContext, "en");

  // One element in the id map, seven in the payload: the measured input wins,
  // so the number on screen cannot be a client-side derivation.
  assert.equal(run.snapshotId, "SNAP-9");
  assert.equal(run.activityCount, 7);
  assert.deepEqual(run.snapshotHash, "a".repeat(64));
  assert.ok(!calls.some((call) => call.method === "GET" && call.path === SNAPSHOT_LATEST));
  const query = calls.find((call) => call.path === QUERY_PATH);
  assert.equal((query?.body as { constraints: { snapshot_id: string } }).constraints.snapshot_id, "SNAP-9");
});

test("a read-only account runs on the published input instead of losing the panel", async () => {
  const { transport, calls } = stubTransport({
    ["GET " + SESSION_PATH]: sessionRoute,
    ["POST " + SNAPSHOT_COLLECTION]: failure("AUTHORIZATION_PERMISSION_DENIED"),
    ["GET " + SNAPSHOT_LATEST]: summaryRoute(),
    ["POST " + QUERY_PATH]: queryAnswer(180, ["A1"]),
  });
  const run = await runAuthoritativeSchedule(transport, runContext, "en");

  assert.equal(run.snapshotId, "SNAP-4");
  assert.equal(run.snapshotHash, "d".repeat(64));
  assert.equal(run.activityCount, 180);
  assert.ok(calls.some((call) => call.method === "GET" && call.path === SNAPSHOT_LATEST));
  const query = calls.find((call) => call.path === QUERY_PATH);
  assert.equal((query?.body as { constraints: { snapshot_id: string } }).constraints.snapshot_id, "SNAP-4");
});

test("a summary from another project revision is refused before any query", async () => {
  const { transport, calls } = stubTransport({
    ["GET " + SESSION_PATH]: sessionRoute,
    ["POST " + SNAPSHOT_COLLECTION]: failure("AUTHORIZATION_PERMISSION_DENIED"),
    ["GET " + SNAPSHOT_LATEST]: summaryRoute({ scope: { tenant_id: "T-1", project_id: "P-1", project_revision: 6 } }),
    ["POST " + QUERY_PATH]: queryAnswer(180, ["A1"]),
  });
  await assert.rejects(
    () => runAuthoritativeSchedule(transport, runContext, "en"),
    /SCHEDULE_INPUT_NOT_PUBLISHED_FOR_REVISION/,
  );
  assert.ok(!calls.some((call) => call.path === QUERY_PATH));
});

test("a read route failure keeps the publish denial, and a non-permission failure never reads", async () => {
  const unreadable = stubTransport({
    ["GET " + SESSION_PATH]: sessionRoute,
    ["POST " + SNAPSHOT_COLLECTION]: failure("AUTHORIZATION_PERMISSION_DENIED"),
    ["GET " + SNAPSHOT_LATEST]: failure("P6_SCHEDULE_SNAPSHOT_NOT_FOUND"),
  });
  await assert.rejects(
    () => runAuthoritativeSchedule(unreadable.transport, runContext, "en"),
    /AUTHORIZATION_PERMISSION_DENIED/,
  );

  const conflicted = stubTransport({
    ["GET " + SESSION_PATH]: sessionRoute,
    ["POST " + SNAPSHOT_COLLECTION]: failure("REVISION_CONFLICT"),
  });
  await assert.rejects(() => runAuthoritativeSchedule(conflicted.transport, runContext, "en"), /REVISION_CONFLICT/);
  assert.ok(!conflicted.calls.some((call) => call.path === SNAPSHOT_LATEST));
});
