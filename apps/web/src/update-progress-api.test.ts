/**
 * The Update Progress client, driven by the documents `update_progress_routes.py` actually answers.
 *
 * Every fixture below is the shape captured from the composed application in
 * `tests/test_update_progress_production_composition.py` (the same capture as the wire probe in the
 * fix log), so a server-side change to this contract is a red test here rather than a dialog that
 * quietly draws blanks. Two of the fixtures exist only to hold the wire's oddities honest: the
 * counts read answers with no envelope at all, and a row the scope refused carries `{}` where the
 * arithmetic would have been.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  UPDATE_PROGRESS_API_VERSION,
  UPDATE_PROGRESS_LIST_LIMIT_DEFAULT,
  UPDATE_PROGRESS_LIST_LIMIT_MAX,
  isForwardDataDate,
  listUpdateProgressRuns,
  loadUpdateProgressCatalogue,
  loadUpdateProgressCounts,
  loadUpdateProgressRow,
  openUpdateProgressRun,
  planUpdateProgress,
  runUpdateProgress,
  updateProgressListLimit,
  updateProgressPath,
  updateProgressRecalculateMode,
  updateProgressRequestBody,
  updateProgressScopeMode,
} from "./update-progress-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const BASE = "/api/projects/P-1/p6/update-progress";
const RUN_ID = "up-4c588fe095492106a5dc6630";
const PLAN_DIGEST = "695b910f9935d2a9cc2ccdf861f7e1a2a676ee9e8577a4c87933ad50a42159ba";
const RUN_DIGEST = "2b284ec2d6ba9a172ad2d6d769a364c68bfe2748978be2cb237d9fa6d798b3f8";

type Call = { method: string; path: string; body?: unknown; context: ProjectContext };

function transport(handler: (call: Call) => ApiResult<unknown>): { transport: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  // `ApiTransport.get(path, context)` takes the workspace context where a POST takes its body, so
  // the fake records both positions: a fetcher that loses the context loses the tenant headers.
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
// `_message_key` drops the family prefix from the code, which is what the i18n table is keyed by.
const refusal = (code: string, retryable = false, details?: unknown): ApiResult<unknown> => ({
  ok: false,
  error: {
    code,
    retryable,
    message_key: `error.update_progress.${code.toLowerCase().replace(/^update_progress_/, "")}`,
    available_actions: [],
    details,
  },
});

const scope = { tenant_id: "T-1", project_id: "P-1", project_revision: 7 };
const help = {
  toolbar: 'Ch.3 toolbar table: "Update Progress - Opens the Update Progress dialog box.',
  procedure: 'Ch.6 "Update progress for spotlighted activities", printed "Page 13 of 61"',
  promise: 'Ch.6, printed "Page 18 of 61": "P6 Professional will apply actual dates',
  dialog: 'Ch.14 "Update Progress dialog box", printed "Page 181 of 187"',
  spotlight: 'Ch.6 Progress Spotlight, printed "Page 13 of 61"',
  at_complete_units: 'Ch. Activity Details Units tab: "At Complete Units(or Cost)',
  shortcut: "Ch.2 shortcut table: Alt-T, U -> Update Progress",
};
const totals = {
  changed: 2,
  days_moved: 16,
  actual_starts_written: 2,
  actual_finishes_written: 1,
  remaining_recomputed: 2,
  units_recomputed: 1,
  refused: 2,
};

/** The in-scope row, exactly as the composed service serialised it. */
const ROW_A100 = {
  activity_id: "A100",
  name: "activity A100",
  status: "Not Started",
  duration_type: "Fixed Units",
  percent_complete_type: "UNITS",
  in_scope: true,
  scope_reason: "requested",
  changed: true,
  treated_as_units: true,
  before: {
    actual_start: null,
    actual_finish: null,
    expected_finish: null,
    original_duration: 20,
    percent_complete: 40.0,
    planned_finish: null,
    remaining_duration: 10,
  },
  after: {
    actual_start: "2026-01-05",
    actual_finish: null,
    actual_duration: 15,
    expected_finish: null,
    original_duration: 20,
    percent_complete: 40.0,
    planned_finish: null,
    remaining_duration: 5,
  },
  formulas: [
    "actual_start_is_planned_start_when_earlier",
    "remaining_is_early_finish_minus_new_data_date",
    "actual_duration_is_original_minus_remaining",
  ],
  limitations: ["UPDATE_PROGRESS_ACTUAL_DURATION_REPORTED_NOT_STORED", "UPDATE_PROGRESS_WORKING_DAY_CALENDAR_UNBOUND"],
  ratio_basis: "RATIO_FROM_UNITS_PERCENT",
  ratio: "0.4",
  day_basis: "calendar_days",
  at_complete_units: "20",
  schedule_facts: {
    planned_start: "2026-01-05",
    early_finish: "2026-02-05",
    planned_finish: "2026-02-05",
    source: "published-schedule-facts",
  },
  assignments: [
    {
      assignment_id: "RA1",
      resource_id: "elec",
      actual_units: "0",
      remaining_units: "20",
      planned_units: "40",
      at_complete_units: "20",
      target_actual_units: "8",
      target_remaining_units: "12",
      formulas: ["actual_units_is_percent_complete_times_at_complete", "remaining_units_follow_the_new_data_date"],
    },
  ],
};

/** A row the window refused: no arithmetic was promised, so both snapshots are literally empty. */
const ROW_A300 = {
  activity_id: "A300",
  name: "A300",
  status: "unknown",
  duration_type: "unknown",
  percent_complete_type: "unknown",
  in_scope: false,
  scope_reason: "UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE",
  changed: false,
  treated_as_units: false,
  before: {},
  after: {},
  formulas: [],
  limitations: ["UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE"],
  ratio_basis: "RATIO_MISSING",
  ratio: null,
  day_basis: "not_applied",
  at_complete_units: null,
  schedule_facts: null,
  assignments: [],
};

const PLAN = {
  kind: "p6_update_progress_plan",
  contract: UPDATE_PROGRESS_API_VERSION,
  project_name: "Tower A",
  current_data_date: "2026-01-15",
  new_data_date: "2026-01-31",
  scope_mode: "all_highlighted",
  recalculate_mode: "by_duration_type",
  scope_basis: "activities whose planned start is on or before the new data date and whose early finish is on or after the current data date (CUBI has no spotlight curtain)",
  settings_revision: 1,
  counts: { considered: 4, in_scope: 2, changed: 2, refused: 2 },
  formula_names: [
    "actual_start_is_planned_start_when_earlier",
    "remaining_is_early_finish_minus_new_data_date",
    "actual_duration_is_original_minus_remaining",
    "actual_units_is_percent_complete_times_at_complete",
    "remaining_units_follow_the_new_data_date",
    "actual_finish_is_planned_finish_when_earlier",
  ],
  limitation_codes: ["UPDATE_PROGRESS_NEW_DATA_DATE_MISSING", "UPDATE_PROGRESS_ACTUAL_DURATION_REPORTED_NOT_STORED"],
  rows: [ROW_A100, ROW_A300],
  totals,
  writes: false,
  content_sha256: PLAN_DIGEST,
};

const RUN_SUMMARY = {
  run_id: RUN_ID,
  requested_at: "2026-02-01T09:00:00+00:00",
  scope_mode: "all_highlighted",
  recalculate_mode: "by_duration_type",
  previous_data_date: "2026-01-15",
  new_data_date: "2026-01-31",
  settings_revision: 2,
  considered_count: 4,
  changed_count: 2,
  refused_count: 2,
  content_sha256: RUN_DIGEST,
  actor_user_id: "u1",
};

/** What `POST …/run` answers: the write's own counters, and no register verdict yet. */
const RECEIPT = {
  kind: "p6_update_progress_run",
  contract_version: UPDATE_PROGRESS_API_VERSION,
  run_id: RUN_ID,
  scope,
  actor_user_id: "u1",
  requested_at: "2026-02-01T09:00:00+00:00",
  scope_mode: "all_highlighted",
  recalculate_mode: "by_duration_type",
  previous_data_date: "2026-01-15",
  new_data_date: "2026-01-31",
  settings_revision: 2,
  updated_activity_ids: ["A100", "A200"],
  progress_event_ids: [],
  totals,
  plan: { ...PLAN, writes: undefined },
  content_sha256: RUN_DIGEST,
  help,
  applied: {
    activities_updated: 2,
    assignment_units_updated: 1,
    progress_events_recorded: 0,
    data_date_moved_to: "2026-01-31",
    settings_revision: 2,
  },
};

/**
 * What `GET …/runs/<id>` answers after the service stamped its envelope on the stored row: the same
 * receipt document, plus the register's re-derivation, and without the write-only `applied`.
 */
const REGISTERED = {
  ...RECEIPT,
  applied: undefined,
  considered_count: 4,
  changed_count: 2,
  refused_count: 2,
  verified: true,
  recorded_at: "2026-02-01T09:00:00+00:00",
  plan_payload: JSON.stringify(PLAN),
};

const DIALOG_ROW = {
  kind: "p6_update_progress_row",
  contract_version: UPDATE_PROGRESS_API_VERSION,
  scope,
  project_id: "P-1",
  project_name: "Tower A",
  current_data_date: "2026-01-15",
  settings_present: true,
  settings_revision: 1,
  activity_count: 4,
  last_run: null,
  scope_modes: [
    { value: "all_highlighted", label_en: "All of the highlighted activities" },
    { value: "selected", label_en: "Only the selected activities" },
  ],
  recalculate_modes: [
    { value: "by_duration_type", label_en: "Based on the activity duration type" },
    { value: "always", label_en: "Always recalculate (Fixed Units / Fixed Units & Time)" },
  ],
  help,
};

const CATALOGUE = {
  kind: "p6_update_progress_catalogue",
  contract_version: UPDATE_PROGRESS_API_VERSION,
  scope_modes: ["all_highlighted", "selected"],
  recalculate_modes: ["by_duration_type", "always"],
  formulas: PLAN.formula_names,
  limitations: PLAN.limitation_codes,
  duration_type_branches: {
    duration_driven: ["Fixed Duration & Units", "Fixed Duration & Units/Time"],
    units_driven: ["Fixed Units", "Fixed Units/Time"],
    always_recalculate: "every activity is treated as Fixed Units or Fixed Units/Time",
  },
  immutability: "update_progress_runs has no update and no delete; each Apply is its own row",
  not_implemented: ["Progress Spotlight curtain (CUBI has no spotlight display state"],
  help,
};

test("the row is read from the project's own namespace and carries the dates the arrows need", async () => {
  const { transport: api, calls } = transport(() => ok(DIALOG_ROW));
  const result = await loadUpdateProgressRow(api, context, "Tower A");
  assert.equal(result.ok, true);
  assert.equal(calls[0].method, "GET");
  assert.equal(calls[0].path, `${BASE}?project_name=Tower%20A`);
  assert.equal(calls[0].context, context);
  if (!result.ok) return;
  assert.equal(result.data.current_data_date, "2026-01-15");
  assert.equal(result.data.settings_revision, 1);
  assert.equal(result.data.activity_count, 4);
  // The radio buttons are labelled by the server, so the window never invents Help's wording.
  assert.deepEqual(
    result.data.scope_modes.map((choice) => choice.value),
    ["all_highlighted", "selected"],
  );
  assert.equal(result.data.scope_modes[0].label_en, "All of the highlighted activities");
  assert.equal(updateProgressPath(context), BASE);
  assert.equal(updateProgressPath(context, "/counts"), `${BASE}/counts`);
});

test("a row whose last run is known reads that summary too", async () => {
  const { transport: api } = transport(() => ok({ ...DIALOG_ROW, last_run: RUN_SUMMARY }));
  const result = await loadUpdateProgressRow(api, context);
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.last_run?.run_id, RUN_ID);
  assert.equal(result.data.last_run?.changed_count, 2);
});

test("counts answers without an envelope and the window still reads it as data", async () => {
  const { transport: api, calls } = transport(() => ok({
    highlighted: 2,
    refused: 2,
    facts: 4,
    facts_source: "published-schedule-facts",
  }));
  const result = await loadUpdateProgressCounts(api, context, "2026-01-31");
  assert.equal(result.ok, true);
  assert.equal(calls[0].path, `${BASE}/counts?new_data_date=2026-01-31`);
  if (!result.ok) return;
  assert.equal(result.data.highlighted, 2);
  assert.equal(result.data.refused, 2);
  assert.equal(result.data.facts_source, "published-schedule-facts");
  assert.equal(result.data.error, null);
});

test("counts answers a refusal with its code rather than with zeroes the dialog would show", async () => {
  const { transport: api } = transport(() => ok({
    error: "UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING",
    detail: { activities: 4 },
    highlighted: 0,
    facts: 0,
  }));
  const result = await loadUpdateProgressCounts(api, context, "2026-01-31");
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.error, "UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING");
  assert.equal(result.data.highlighted, 0);
  assert.equal(result.data.facts_source, "");
});

test("the catalogue is read verbatim, including the duration-type branch vocabulary", async () => {
  const { transport: api, calls } = transport(() => ok(CATALOGUE));
  const result = await loadUpdateProgressCatalogue(api, context);
  assert.equal(result.ok, true);
  assert.equal(calls[0].path, `${BASE}/catalogue`);
  if (!result.ok) return;
  assert.deepEqual(result.data.scope_modes, ["all_highlighted", "selected"]);
  assert.deepEqual(result.data.duration_type_branches.duration_driven, [
    "Fixed Duration & Units",
    "Fixed Duration & Units/Time",
  ]);
  assert.equal(result.data.duration_type_branches.always_recalculate, "every activity is treated as Fixed Units or Fixed Units/Time");
  assert.equal(result.data.immutability.startsWith("update_progress_runs has no update"), true);
});

test("a plan is the server's answer, not a form echo, and it says it wrote nothing", async () => {
  const body = updateProgressRequestBody(DIALOG_ROW, "2026-01-31", "all_highlighted", "by_duration_type");
  const { transport: api, calls } = transport(() => ok(PLAN));
  const result = await planUpdateProgress(api, context, body);
  assert.equal(result.ok, true);
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].path, `${BASE}/plan`);
  assert.deepEqual(calls[0].body, body);
  if (!result.ok) return;
  assert.equal(result.data.writes, false);
  assert.equal(result.data.content_sha256, PLAN_DIGEST);
  assert.equal(result.data.counts.considered, 4);
  assert.equal(result.data.rows.length, 2);
  assert.equal(result.data.rows[0].assignments[0].target_actual_units, "8");
  // Help's second snapshot: a refused row was promised no arithmetic, so it has none to draw.
  assert.equal(result.data.rows[1].in_scope, false);
  assert.equal(result.data.rows[1].before, null);
  assert.equal(result.data.rows[1].after, null);
  assert.equal(result.data.rows[1].scope_reason, "UPDATE_PROGRESS_STARTS_AFTER_NEW_DATA_DATE");
  assert.equal(result.data.rows[1].schedule_facts, null);
  assert.equal(result.data.totals.days_moved, 16);
});

test("a plan inside a receipt carries no writes flag, and the client does not invent one", async () => {
  const { transport: api } = transport(() => ok({ ...RECEIPT, plan: { ...PLAN, writes: undefined, content_sha256: undefined } }));
  const result = await runUpdateProgress(api, context, updateProgressRequestBody(
    DIALOG_ROW,
    "2026-01-31",
    "all_highlighted",
    "by_duration_type",
  ));
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.plan?.writes, null);
  assert.equal(result.data.plan?.content_sha256, "");
});

test("the same body is posted to run, and the receipt keeps both the plan and the counters", async () => {
  const body = updateProgressRequestBody(DIALOG_ROW, "2026-01-31", "selected", "always", ["A100"]);
  const { transport: api, calls } = transport(() => ok(RECEIPT));
  const result = await runUpdateProgress(api, context, body);
  assert.equal(result.ok, true);
  assert.equal(calls[0].method, "POST");
  assert.equal(calls[0].path, `${BASE}/run`);
  assert.deepEqual(calls[0].body, {
    new_data_date: "2026-01-31",
    scope_mode: "selected",
    recalculate_mode: "always",
    expected_settings_revision: 1,
    selected_activity_ids: ["A100"],
  });
  if (!result.ok) return;
  assert.equal(result.data.applied?.data_date_moved_to, "2026-01-31");
  assert.equal(result.data.applied?.settings_revision, 2);
  assert.equal(result.data.verified, null);
  assert.equal(result.data.help.dialog.includes("Page 181 of 187"), true);
  assert.deepEqual(result.data.updated_activity_ids, ["A100", "A200"]);
});

test("a register read-back opens as the same receipt document the Apply answered", async () => {
  const { transport: api, calls } = transport(() => ok(REGISTERED));
  const result = await openUpdateProgressRun(api, context, RUN_ID);
  assert.equal(result.ok, true);
  assert.equal(calls[0].path, `${BASE}/runs/${RUN_ID}`);
  if (!result.ok) return;
  assert.equal(result.data.kind, "p6_update_progress_run");
  assert.equal(result.data.contract_version, UPDATE_PROGRESS_API_VERSION);
  assert.equal(result.data.verified, true);
  // `applied` counted the writes as they happened, so a past run is read through its own columns.
  assert.equal(result.data.applied, null);
  assert.equal(result.data.content_sha256, RUN_DIGEST);
  assert.equal(result.data.plan?.rows[0].after?.remaining_duration, 5);
});

test("an empty run id never reaches the wire", async () => {
  const { transport: api, calls } = transport(() => ok(RECEIPT));
  const result = await openUpdateProgressRun(api, context, "");
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "UPDATE_PROGRESS_RUN_ID_INVALID");
  assert.deepEqual(calls, []);
});

test("the runs register is read with a limit the router will accept", async () => {
  const { transport: api, calls } = transport(() => ok({
    kind: "p6_update_progress_run_list",
    contract_version: UPDATE_PROGRESS_API_VERSION,
    scope,
    count: 1,
    runs: [RUN_SUMMARY],
  }));
  const result = await listUpdateProgressRuns(api, context, 7);
  assert.equal(result.ok, true);
  assert.equal(calls[0].path, `${BASE}/runs?limit=7`);
  if (!result.ok) return;
  assert.equal(result.data.count, 1);
  assert.equal(result.data.runs[0].run_id, RUN_ID);
  assert.equal(result.data.runs[0].requested_at, "2026-02-01T09:00:00+00:00");
});

test("the limit is clamped to the wire's own bounds instead of being guessed", () => {
  assert.equal(updateProgressListLimit(undefined), UPDATE_PROGRESS_LIST_LIMIT_DEFAULT);
  assert.equal(updateProgressListLimit(0), UPDATE_PROGRESS_LIST_LIMIT_DEFAULT);
  assert.equal(updateProgressListLimit(-3), UPDATE_PROGRESS_LIST_LIMIT_DEFAULT);
  assert.equal(updateProgressListLimit(1.5), UPDATE_PROGRESS_LIST_LIMIT_DEFAULT);
  assert.equal(updateProgressListLimit(UPDATE_PROGRESS_LIST_LIMIT_MAX + 50), UPDATE_PROGRESS_LIST_LIMIT_MAX);
  assert.equal(updateProgressListLimit(200), 200);
});

test("a server refusal is handed up with its code, not flattened into a parse failure", async () => {
  const { transport: api } = transport(() => refusal("UPDATE_PROGRESS_SETTINGS_STALE", false, { current: 2 }));
  const result = await planUpdateProgress(api, context, updateProgressRequestBody(
    DIALOG_ROW,
    "2026-01-31",
    "all_highlighted",
    "by_duration_type",
  ));
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "UPDATE_PROGRESS_SETTINGS_STALE");
  assert.equal(result.error.message_key, "error.update_progress.settings_stale");
});

test("a document missing a field the window renders is refused locally", async () => {
  const { transport: api } = transport(() => ok({ ...DIALOG_ROW, help: undefined }));
  const result = await loadUpdateProgressRow(api, context);
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "INVALID_UPDATE_PROGRESS_RESPONSE");
});

test("a row from another contract version is refused before it is rendered", async () => {
  const { transport: api } = transport(() => ok({ ...DIALOG_ROW, contract_version: "p6-update-progress.v0" }));
  const result = await loadUpdateProgressRow(api, context);
  assert.equal(result.ok, false);
});

test("a percent-complete the server sent as a number is shown, not rejected as drift", async () => {
  const { transport: api } = transport(() => ok(PLAN));
  const result = await planUpdateProgress(api, context, updateProgressRequestBody(
    DIALOG_ROW,
    "2026-01-31",
    "all_highlighted",
    "by_duration_type",
  ));
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.rows[0].before?.percent_complete, "40");
});

test("a refused row with no reason is not drawn as a silent dash", async () => {
  const { transport: api } = transport(() => ok({ ...PLAN, rows: [{ ...ROW_A300, scope_reason: "" }] }));
  const result = await planUpdateProgress(api, context, updateProgressRequestBody(
    DIALOG_ROW,
    "2026-01-31",
    "all_highlighted",
    "by_duration_type",
  ));
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "INVALID_UPDATE_PROGRESS_RESPONSE");
});

test("an empty snapshot is a promise of nothing, a half one is a document this client rejects", async () => {
  const half = { ...ROW_A100, before: { actual_start: "2026-01-05" } };
  const { transport: rejected } = transport(() => ok({ ...PLAN, rows: [half] }));
  const result = await planUpdateProgress(rejected, context, updateProgressRequestBody(
    DIALOG_ROW,
    "2026-01-31",
    "all_highlighted",
    "by_duration_type",
  ));
  assert.equal(result.ok, false);
  if (result.ok) return;
  assert.equal(result.error.code, "INVALID_UPDATE_PROGRESS_RESPONSE");
  const { transport: accepted } = transport(() => ok({ ...PLAN, rows: [{ ...ROW_A100, after: {} }] }));
  const kept = await planUpdateProgress(accepted, context, updateProgressRequestBody(
    DIALOG_ROW,
    "2026-01-31",
    "all_highlighted",
    "by_duration_type",
  ));
  assert.equal(kept.ok, true);
  if (!kept.ok) return;
  assert.equal(kept.data.rows[0].after, null);
});

test("a request body ties the preview to a revision only when the project has one", () => {
  const withRevision = updateProgressRequestBody(
    { settings_revision: 4 },
    "2026-01-31",
    "all_highlighted",
    "by_duration_type",
  );
  assert.equal(withRevision.expected_settings_revision, 4);
  assert.equal("selected_activity_ids" in withRevision, false);
  const withoutRevision = updateProgressRequestBody(
    { settings_revision: null },
    "2026-01-31",
    "selected",
    "always",
    ["A100", "A200"],
    "Tower A",
  );
  assert.equal("expected_settings_revision" in withoutRevision, false);
  assert.deepEqual(withoutRevision.selected_activity_ids, ["A100", "A200"]);
  assert.equal(withoutRevision.project_name, "Tower A");
});

test("a New Data Date has to move forward, which is what Help's step 2 asks for", () => {
  assert.equal(isForwardDataDate("2026-01-15", "2026-01-15"), false);
  assert.equal(isForwardDataDate("2026-01-15", "2026-01-14"), false);
  assert.equal(isForwardDataDate("2026-01-15", "2026-01-31"), true);
  assert.equal(isForwardDataDate("2026-01-15", ""), false);
  assert.equal(isForwardDataDate(null, "2026-01-31"), true);
  assert.equal(isForwardDataDate(null, null), false);
});

// The live register answers this pair and nothing else: the witness over the real SQLite stores
// posted recalculate_mode "always_recalculate" once and got 400
// UPDATE_PROGRESS_RECALCULATE_MODE_INVALID back, which is how the client learned that the
// catalogue's sentence key (duration_type_branches.always_recalculate) is not a mode. These
// assertions keep that lesson on the wire instead of in a comment.
test("only the values the register itself answers are readable as modes", () => {
  assert.equal(updateProgressScopeMode("all_highlighted"), "all_highlighted");
  assert.equal(updateProgressScopeMode("selected"), "selected");
  assert.equal(updateProgressScopeMode("all_activities"), null);
  assert.equal(updateProgressScopeMode(null), null);
  assert.equal(updateProgressRecalculateMode("by_duration_type"), "by_duration_type");
  assert.equal(updateProgressRecalculateMode("always"), "always");
  assert.equal(updateProgressRecalculateMode("always_recalculate"), null);
  assert.equal(updateProgressRecalculateMode("Always"), null);
});
