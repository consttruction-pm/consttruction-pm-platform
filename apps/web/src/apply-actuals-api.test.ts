/**
 * The Apply Actuals client, driven by the documents `apply_actuals_routes.py` actually
 * answers. Every fixture below is the shape captured from the composed application in
 * `tests/test_apply_actuals_production_composition.py`, so a wire change here is a red test
 * there, not a silent one.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  APPLY_ACTUALS_API_VERSION,
  APPLY_ACTUALS_LIST_LIMIT_MAX,
  applyActualsPath,
  applyActualsListLimit,
  applyActualsRequestBody,
  listApplyActualsRuns,
  loadApplyActualsCatalogue,
  loadApplyActualsRow,
  openApplyActualsRun,
  planApplyActuals,
  runApplyActuals,
} from "./apply-actuals-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const BASE = "/api/projects/P-1/p6/apply-actuals";
const RUN_ID = "aa-4384974f52ebda344a98e53e";
const DIGEST = "6884bf78c103b610cd3b2158f7194cffafbb9a122b6ba63da8e2c16f1aa7bcc5";

type Call = { method: string; path: string; body?: unknown; context: ProjectContext };

function transport(handler: (call: Call) => ApiResult<unknown>): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  // `ApiTransport.get(path, context)` takes the workspace context where a POST takes its body,
  // so the fake records both positions and every expectation below asserts the context too: a
  // route that loses it loses the tenant headers.
  const send =
    (method: string) =>
    async (path: string, ...args: unknown[]) => {
      const [first, second] = args as [unknown, ProjectContext | undefined];
      const call: Call =
        method === "GET"
          ? { method, path, context: first as ProjectContext }
          : { method, path, body: first, context: second as ProjectContext };
      calls.push(call);
      return handler(call);
    };
  return {
    calls,
    transport: { get: send("GET"), post: send("POST") } as unknown as ApiTransport,
  };
}

const ok = (data: unknown): ApiResult<unknown> => ({ ok: true, data });
const refusal = (code: string, retryable = false, details?: unknown): ApiResult<unknown> => ({
  ok: false,
  error: { code, retryable, message_key: `error.apply_actuals.${code.toLowerCase()}`, available_actions: [], details },
});

const scope = { tenant_id: "T-1", project_id: "P-1", project_revision: 7 };
const help = { dialog: "G57535-02 Ch.14 'Apply Actuals dialog box', printed 'Page 12 of 187'" };

const rowDocument = {
  contract_version: APPLY_ACTUALS_API_VERSION,
  kind: "p6_apply_actuals_row",
  project_id: "P-1",
  project_name: "P-1",
  project_name_source: "project_id_fallback",
  current_data_date: "2026-10-31",
  planned_start: "2026-10-01",
  schedule_mode: "DATE_BASED",
  settings_present: true,
  settings_revision: 1,
  period_count: 3,
  period_candidates: ["2026-11-30", "2026-12-31"],
  recalculate_modes: [
    { value: "by_duration_type", label_en: "Based on activity duration type" },
    { value: "always", label_en: "Always recalculate (Fixed Units / Fixed Units & Time)" },
  ],
  data_date_modes: [
    { value: "per_project", label_en: "Each project uses its own new data date" },
    { value: "shared", label_en: "The same new data date for all projects" },
  ],
  last_run: null,
  scope,
  help,
};

const lastRunEntry = {
  run_id: RUN_ID,
  actor_user_id: "witness",
  requested_at: "2026-12-01T09:00:03+00:00",
  previous_data_date: "2026-10-31",
  new_data_date: "2026-11-30",
  recalculate_mode: "by_duration_type",
  data_date_mode: "per_project",
  settings_revision: 2,
  content_sha256: DIGEST,
  activities_changed: 2,
  applied_actual_units: "16",
  applied_actual_cost: "160",
};

const fieldsBefore = {
  actual_start: null,
  actual_finish: null,
  remaining_duration: 10,
  remaining_start: null,
  percent_complete: null,
  percent_complete_type: "DURATION",
  status: "Not Started",
  status_code: "Planned",
  duration_type: "Fixed Units",
  duration_value: "10",
};

const fieldsAfter = {
  ...fieldsBefore,
  actual_start: "2026-11-01",
  remaining_duration: 4,
  remaining_start: "2026-12-01",
  status: "In Progress",
};

const planActivity = {
  activity_id: "A1",
  name: "activity A1",
  duration_type: "Fixed Units",
  formula: "remaining_is_remaining_units_over_units_per_time",
  progress_basis: "BASIS_ASSIGNMENT_UNITS",
  progress_ratio: "0.6",
  actual_duration_days: 22,
  remaining_duration: 4,
  remaining_units: "16",
  units_per_time: "4",
  window_actual_units: "16",
  window_actual_cost: "160",
  prior_actual_units: "8",
  window_period_ids: ["2026-11-01"],
  started: true,
  finished: false,
  changed: true,
  before: fieldsBefore,
  after: fieldsAfter,
  limitations: ["PERCENT_COMPLETE_LEFT_AS_ENTERED", "PROJECT_OPTION_RECALCULATE_ACTUAL_UNITS_AND_COST_ABSENT"],
};

const planWindow = {
  period_ids: ["2026-11-01"],
  period_ids_applied_to: ["2026-11-01"],
  periods: [
    {
      period_id: "2026-11-01",
      name: "period 2026-11-01",
      start_date: "2026-11-01",
      end_date: "2026-11-30",
      status: "CLOSED",
    },
  ],
};

const planTotals = {
  activities_in_window: 2,
  activities_changed: 2,
  activities_started: 1,
  activities_finished: 0,
  applied_actual_units: "16",
  applied_actual_cost: "160",
};

const planDocument = {
  contract_version: APPLY_ACTUALS_API_VERSION,
  kind: "p6_apply_actuals_plan",
  writes: false,
  new_data_date: "2026-11-30",
  recalculate_mode: "by_duration_type",
  data_date_mode: "per_project",
  project: {
    project_id: "P-1",
    project_name: "P-1",
    current_data_date: "2026-10-31",
    planned_start: "2026-10-01",
  },
  scope,
  window: planWindow,
  totals: planTotals,
  activities: [planActivity],
  period_candidates: ["2026-11-30", "2026-12-31"],
  limitations: ["APPLY_ACTUALS_TIMESHEET_ANCHORS_ARE_PERIOD_ENDS"],
  help,
};

const receiptDocument = {
  contract_version: APPLY_ACTUALS_API_VERSION,
  kind: "p6_apply_actuals_run",
  run_id: RUN_ID,
  actor_user_id: "witness",
  requested_at: "2026-12-01T09:00:03+00:00",
  previous_data_date: "2026-10-31",
  new_data_date: "2026-11-30",
  recalculate_mode: "by_duration_type",
  data_date_mode: "per_project",
  settings_revision: 2,
  content_sha256: DIGEST,
  applied_period_ids: ["2026-11-01"],
  updated_activity_ids: ["A1", "A2"],
  scope,
  totals: planTotals,
  applied: { data_date_moved_to: "2026-11-30", settings_revision: 2, activities_updated: 2 },
  plan: { ...planDocument, writes: true, recalculate_mode: "always" },
  help,
};

const catalogueDocument = {
  contract_version: APPLY_ACTUALS_API_VERSION,
  kind: "p6_apply_actuals_catalogue",
  recalculate_modes: ["by_duration_type", "always"],
  data_date_modes: ["per_project", "shared"],
  progress_bases: [
    "BASIS_ASSIGNMENT_UNITS",
    "BASIS_PERCENT_COMPLETE",
    "BASIS_ELAPSED_WORKING_DAYS",
    "BASIS_NO_PROGRESS",
  ],
  limitations: ["APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND"],
  duration_type_branches: {
    units_driven: ["Fixed Units", "Fixed Units/Time"],
    duration_driven: ["Fixed Duration & Units", "Fixed Duration & Units/Time"],
    always_recalculate: "every activity uses the units-driven branch",
  },
  immutability: "apply_actuals_runs has no update and no delete; a period is applied once, and a corrected run is a new run",
  help,
};

test("the row is read from the project's own namespace and carries the dates the arrows need", async () => {
  const stub = transport(() => ok(rowDocument));
  const result = await loadApplyActualsRow(stub.transport, context, "RPS Plant");
  assert.ok(result.ok);
  assert.deepEqual(stub.calls, [
    { method: "GET", path: `${BASE}?project_name=RPS%20Plant`, context },
  ]);
  assert.equal(result.data.current_data_date, "2026-10-31");
  assert.deepEqual(result.data.period_candidates, ["2026-11-30", "2026-12-31"]);
  assert.equal(result.data.settings_revision, 1);
  assert.equal(result.data.last_run, null);
  assert.deepEqual(
    result.data.recalculate_modes.map((mode) => mode.value),
    ["by_duration_type", "always"],
  );
});

test("a row that names its last run reads that summary too", async () => {
  const stub = transport(() => ok({ ...rowDocument, last_run: lastRunEntry }));
  const result = await loadApplyActualsRow(stub.transport, context);
  assert.ok(result.ok);
  assert.equal(stub.calls[0]?.path, BASE);
  assert.equal(result.data.last_run?.run_id, RUN_ID);
  assert.equal(result.data.last_run?.content_sha256, DIGEST);
});

test("the catalogue is read verbatim, including the branch vocabulary", async () => {
  const stub = transport(() => ok(catalogueDocument));
  const result = await loadApplyActualsCatalogue(stub.transport, context);
  assert.ok(result.ok);
  assert.deepEqual(stub.calls, [{ method: "GET", path: `${BASE}/catalogue`, context }]);
  assert.deepEqual(result.data.duration_type_branches.units_driven, ["Fixed Units", "Fixed Units/Time"]);
  assert.match(result.data.immutability, /no update and no delete/);
});

test("a plan is a document, not a form echo, and it says it wrote nothing", async () => {
  const stub = transport(() => ok(planDocument));
  const body = applyActualsRequestBody(
    { settings_revision: 1 },
    "2026-11-30",
    "by_duration_type",
    "per_project",
  );
  const result = await planApplyActuals(stub.transport, context, body);
  assert.ok(result.ok);
  assert.deepEqual(stub.calls, [{ method: "POST", path: `${BASE}/plan`, body, context }]);
  assert.equal(result.data.writes, false);
  assert.equal(result.data.activities[0]?.formula, "remaining_is_remaining_units_over_units_per_time");
  assert.deepEqual(result.data.activities[0]?.window_period_ids, ["2026-11-01"]);
  assert.equal(result.data.activities[0]?.after.remaining_start, "2026-12-01");
  assert.equal(result.data.activities[0]?.before.remaining_duration, 10);
  assert.deepEqual(result.data.window.periods[0]?.status, "CLOSED");
});

test("the same body is posted to run, and the receipt keeps the plan it wrote", async () => {
  const stub = transport((call) => (call.path.endsWith("/run") ? ok(receiptDocument) : ok(planDocument)));
  const body = applyActualsRequestBody({ settings_revision: 1 }, "2026-11-30", "always", "shared");
  const result = await runApplyActuals(stub.transport, context, body);
  assert.ok(result.ok);
  assert.deepEqual(stub.calls, [{ method: "POST", path: `${BASE}/run`, body, context }]);
  assert.equal(result.data.run_id, RUN_ID);
  assert.equal(result.data.settings_revision, 2);
  assert.deepEqual(result.data.updated_activity_ids, ["A1", "A2"]);
  assert.deepEqual(result.data.applied, {
    data_date_moved_to: "2026-11-30",
    settings_revision: 2,
    activities_updated: 2,
  });
  // The window shows the receipt's own plan: it is the same document the run wrote.
  assert.equal(result.data.plan?.writes, true);
  assert.equal(result.data.plan?.recalculate_mode, "always");
});

test("the runs register is read with a limit the router will accept", async () => {
  const stub = transport(() => ok({
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_run_list",
    count: 1,
    scope,
    runs: [lastRunEntry],
  }));
  const result = await listApplyActualsRuns(stub.transport, context, 500);
  assert.ok(result.ok);
  assert.equal(stub.calls[0]?.path, `${BASE}/runs?limit=${APPLY_ACTUALS_LIST_LIMIT_MAX}`);
  assert.equal(result.data.runs[0]?.new_data_date, "2026-11-30");
  assert.equal(result.data.count, 1);
});

test("the limit is clamped to the wire's own bounds instead of being guessed", () => {
  assert.equal(applyActualsListLimit(undefined), 50);
  assert.equal(applyActualsListLimit(0), 50);
  assert.equal(applyActualsListLimit(-3), 50);
  assert.equal(applyActualsListLimit(1.5), 50);
  assert.equal(applyActualsListLimit(7), 7);
  assert.equal(applyActualsListLimit(10_000), 200);
});

test("a receipt is opened by id and an empty id never reaches the wire", async () => {
  const stub = transport(() => ok(receiptDocument));
  const result = await openApplyActualsRun(stub.transport, context, RUN_ID);
  assert.ok(result.ok);
  assert.equal(stub.calls[0]?.path, `${BASE}/runs/${RUN_ID}`);
  assert.equal(result.data.content_sha256, DIGEST);

  const empty = await openApplyActualsRun(stub.transport, context, "");
  assert.ok(!empty.ok);
  assert.equal(empty.error.code, "APPLY_ACTUALS_RUN_ID_REQUIRED");
  assert.equal(stub.calls.length, 1, "no request is made for a receipt with no id");
});

test("a server refusal is handed up with its code, not flattened into a parse failure", async () => {
  const stub = transport(() => refusal("APPLY_ACTUALS_SETTINGS_STALE", false, { detail: { revision: 4 } }));
  const result = await runApplyActuals(stub.transport, context, applyActualsRequestBody(
    { settings_revision: 4 },
    "2026-11-30",
    "by_duration_type",
    "per_project",
  ));
  assert.ok(!result.ok);
  assert.equal(result.error.code, "APPLY_ACTUALS_SETTINGS_STALE");
  assert.equal(result.error.retryable, false);
});

test("a document missing a field the window renders is refused locally", async () => {
  const broken = { ...planDocument } as Record<string, unknown>;
  delete broken.window;
  const stub = transport(() => ok(broken));
  const result = await planApplyActuals(stub.transport, context, applyActualsRequestBody(
    { settings_revision: 1 },
    "2026-11-30",
    "by_duration_type",
    "per_project",
  ));
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_APPLY_ACTUALS_RESPONSE");
});

test("an activity whose formula the engine never speaks is not defaulted", async () => {
  const alien = {
    ...planDocument,
    activities: [{ ...planActivity, formula: "remaining_is_magic" }],
  };
  const stub = transport(() => ok(alien));
  const result = await planApplyActuals(stub.transport, context, applyActualsRequestBody(
    { settings_revision: 1 },
    "2026-11-30",
    "by_duration_type",
    "per_project",
  ));
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_APPLY_ACTUALS_RESPONSE");
});

test("a row from another contract version is refused before it is rendered", async () => {
  const stub = transport(() => ok({ ...rowDocument, contract_version: "p6-apply-actuals.v0" }));
  const result = await loadApplyActualsRow(stub.transport, context);
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_APPLY_ACTUALS_RESPONSE");
});

test("a percent-complete the server sends as text reaches the parsed plan as the same text", async () => {
  // The refusal below is only half of the contract: this parser decides whether Help's
  // before/after table opens at all, so the text form the server owes is pinned here too.
  // Witness run 50240939429 pressed Plan on rows carrying 37.5 and 100.0 and got a refusal,
  // and no test on either side could see it because the fixtures had no percentage.
  const stub = transport(() => ok({
    ...planDocument,
    activities: [{
      ...planActivity,
      before: { ...fieldsBefore, percent_complete: "37.5" },
      after: { ...fieldsAfter, percent_complete: "37.5" },
    }],
  }));
  const result = await planApplyActuals(stub.transport, context, applyActualsRequestBody(
    { settings_revision: 1 },
    "2026-11-30",
    "by_duration_type",
    "per_project",
  ));
  assert.ok(result.ok);
  assert.equal(result.data.activities[0]?.after.percent_complete, "37.5");
  assert.equal(result.data.activities[0]?.before.percent_complete, "37.5");
});

test("a percent-complete the server sent as a number is not quietly stringified", async () => {
  const stub = transport(() => ok({
    ...planDocument,
    activities: [{ ...planActivity, after: { ...fieldsAfter, percent_complete: 75 } }],
  }));
  const result = await planApplyActuals(stub.transport, context, applyActualsRequestBody(
    { settings_revision: 1 },
    "2026-11-30",
    "by_duration_type",
    "per_project",
  ));
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_APPLY_ACTUALS_RESPONSE");
});

test("a window period without both bounds is not shown as an open-ended period", async () => {
  const stub = transport(() => ok({
    ...planDocument,
    window: { ...planWindow, periods: [{ ...planWindow.periods[0], end_date: null }] },
  }));
  const result = await planApplyActuals(stub.transport, context, applyActualsRequestBody(
    { settings_revision: 1 },
    "2026-11-30",
    "by_duration_type",
    "per_project",
  ));
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_APPLY_ACTUALS_RESPONSE");
});

test("a register row that lost the date it applied is refused, not drawn blank", async () => {
  const stub = transport(() => ok({
    contract_version: APPLY_ACTUALS_API_VERSION,
    kind: "p6_apply_actuals_run_list",
    count: 1,
    scope,
    runs: [{ ...lastRunEntry, new_data_date: null }],
  }));
  const result = await listApplyActualsRuns(stub.transport, context, 50);
  assert.ok(!result.ok);
  assert.equal(result.error.code, "INVALID_APPLY_ACTUALS_RESPONSE");
});

test("the request body carries the row's revision, which is what a stale dialog gets refused for", () => {
  const body = applyActualsRequestBody({ settings_revision: 9 }, "2026-12-31", "always", "shared");
  assert.deepEqual(body, {
    new_data_date: "2026-12-31",
    recalculate_mode: "always",
    data_date_mode: "shared",
    expected_settings_revision: 9,
  });
  assert.equal(applyActualsPath({ ...context, project_id: "P/1" }), "/api/projects/P%2F1/p6/apply-actuals");
  assert.equal(applyActualsPath(context, "/runs/aa-1"), `${BASE}/runs/aa-1`);
});
