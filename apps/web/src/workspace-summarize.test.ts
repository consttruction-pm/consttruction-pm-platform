import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

import {
  SUMMARIZE_BASELINE_NOTE_TEXT,
  SUMMARIZE_CONTRACT,
  SUMMARIZE_REMOVAL_RESULT_KIND,
  SUMMARIZE_RESULT_KIND,
  buildSummarizeRemovalBody,
  buildSummarizeRunBody,
  defaultSummarizeDraft,
  defaultSummarizeState,
  loadSummarizeCatalogue,
  parseSummarizeBaselineField,
  parseSummarizeCatalogue,
  parseSummarizePeriodsView,
  parseSummarizeRemovalResult,
  parseSummarizeRunResult,
  readSummarizeAction,
  readSummarizeForm,
  readSummarizeRemovalModes,
  removeSummarizeSpreads,
  runSummarize,
  summarizeBaselineFieldText,
  summarizeBaselineNotes,
  summarizeBaselineOutcome,
  summarizeBaselineSourceText,
  summarizeDraftIssues,
  summarizeLastRunOn,
  summarizeNodeRows,
  summarizePeriodNotes,
  summarizePeriodOutcome,
  summarizeReadResult,
  summarizeScopeOfCommand,
  summarizeStoredModes,
  type SummarizeCatalogue,
} from "./workspace-summarize.js";
import { summarizeDialogMarkup, type DialogOptions } from "./workspace-dialogs.js";
import { DEFAULT_PRESENTATION } from "./workspace-presentation.js";

/**
 * Fixtures are the two `p6-summarize.v1` answers verbatim:
 * `build_summarize_catalogue` (whose `scope` block is the read's
 * tenant/project/revision, whose `projects` list is `GET /api/projects`' id and
 * name pair, and whose `rollup` rows are `summarize_persistence.list_rows`) and
 * `_handle_summarize`'s run answer (whose `scope.choice` names what it executed).
 */
const context: ProjectContext = { tenant_id: "t1", project_id: "P-1", revision: 4 };

const storedRow = {
  wbs_id: "W-2",
  level: 2,
  units: "16",
  actual_units: "8",
  remaining_units: "8",
  planned_cost: "1200.50",
  actual_cost: "600.25",
  remaining_cost: "600.25",
  currency: "USD",
  currency_mixed: false,
  descendant_activity_count: 2,
  summarized_at: "2026-10-01T08:00:00+00:00",
};

/** A register row that holds nothing: every value null, not a fabricated zero. */
const emptyStoredRow = {
  wbs_id: "W-3",
  level: 3,
  units: null,
  actual_units: null,
  remaining_units: null,
  planned_cost: null,
  actual_cost: null,
  remaining_cost: null,
  currency: null,
  currency_mixed: false,
  descendant_activity_count: 0,
  summarized_at: "2026-10-01T08:00:00+00:00",
};

/**
 * The section `build_summarize_catalogue` publishes (summarize.py:814-823): the stored marks from
 * `SummarizePeriods.as_dict()`, the modes those marks imply, and the two server-side constants
 * `SUMMARIZE_PERIOD_LABELS` and `SUMMARIZE_PERIOD_INCREMENTS` (p6_summarize_periods.py:94-103) that
 * let the dialog print ch. 14 printed p. 108's own words instead of a client copy.
 */
const periodsSection = {
  by_calendar: true,
  by_financial_period: false,
  wbs_interval: "month",
  resource_interval: "week",
  modes: ["calendar"],
  labels: {
    by_calendar: "By calendar",
    wbs_interval: "WBS Level",
    resource_interval: "Resource/Role Assignment Level",
    by_financial_period: "By financial period",
  },
  intervals: ["day", "week", "month", "year"],
  read: true,
};

/**
 * Two `project_summary_periods` rows as `list_periods` answers them (summarize_persistence.py:710-732):
 * a calendar row keyed by the ISO date its bucket starts on, and a financial row whose width belongs
 * to the Financial Periods dictionary, so its `interval` is null and its key is a period id.
 */
const spreadAnswer = [
  {
    mode: "calendar",
    subject_kind: "wbs",
    subject_id: "W-2",
    period_key: "2026-10-01",
    interval: "month",
    period_start: "2026-10-01",
    period_end: "2026-10-31",
    metric: "units",
    value: "16",
    currency: "USD",
    summarized_at: "2026-11-20T10:15:00+00:00",
  },
  {
    mode: "financial",
    subject_kind: "resource",
    subject_id: "R-7",
    period_key: "FP-2026-11",
    interval: null,
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    metric: "cost",
    value: null,
    currency: null,
    summarized_at: "2026-11-20T10:15:00+00:00",
  },
];

/**
 * One `project_baseline_rollup` row, as `summarize_persistence.list_baseline_rows` answers it: the
 * node's baseline window, the money the source held as text, and the two provenance columns
 * `bind_baseline_rows` writes so a snapshot roll and a live-project roll stay distinguishable.
 */
const baselineStoredRow = {
  wbs_id: "W-2",
  level: 2,
  baseline_activity_count: 2,
  baseline_planned_start: "2026-09-01",
  baseline_planned_finish: "2026-09-20",
  baseline_budgeted_cost: "1200.50",
  currency: "USD",
  currency_mixed: false,
  source_kind: "BASELINE",
  source_id: "BL-2026-06",
  summarized_at: "2026-10-01T08:00:00+00:00",
};

/**
 * The same node rolled from the live project: `_publish_baseline` stamps it with the run's instant and
 * the slot has no snapshot to name, so `source_id` stays null.
 */
const baselineRow = {
  ...baselineStoredRow,
  source_kind: "CURRENT_PROJECT",
  source_id: null,
  summarized_at: "2026-11-20T10:15:00+00:00",
};

const catalogueAnswer = {
  contract_version: SUMMARIZE_CONTRACT,
  kind: "summarize_catalogue",
  scope: { tenant_id: "t1", project_id: "P-1", revision: 4 },
  scopes: ["open_projects", "all_projects"],
  fields: [
    { help_name: "Resource Units", field: "units", engine_applied: true },
    { help_name: "Planned Cost", field: "planned_cost", engine_applied: true },
    {
      help_name: "Custom User Field",
      field: "user_data",
      engine_applied: false,
      reason: "no summary store for user-defined fields in this build",
    },
  ],
  store_available: true,
  summarize_periods: periodsSection,
  project: {
    project_id: "P-1",
    summarize_to_wbs_level: 3,
    last_summarized_on: "2026-10-01T08:00:00+00:00",
    record_revision: 7,
  },
  wbs: [
    { wbs_id: "W-1", code: "1", name: "Foundation", level: 1 },
    { wbs_id: "W-2", code: "1.1", name: "Excavation", level: 2 },
    { wbs_id: "W-3", code: "1.2", name: "Concrete", level: 3 },
    { wbs_id: "W-4", code: "1.3", name: "Backfill", level: 3 },
  ],
  rollup: [storedRow, emptyStoredRow],
  spreads: spreadAnswer,
  spreads_truncated: false,
  // `_baseline_field_block` (summarize.py) states the field as the register holds it, and
  // `baseline_rollup` is one `project_baseline_rollup` row: the columns
  // `summarize_persistence.list_baseline_rows` selects, with money and dates as stored text.
  project_baseline: {
    read: true,
    kind: "BASELINE",
    baseline_id: "BL-2026-06",
    assigned_at: "2026-10-01T08:00:00+00:00",
    sources: ["BASELINE", "CURRENT_PROJECT"],
  },
  baseline_rollup: [baselineStoredRow],
  projects: [
    { project_id: "P-1", name: "River Crossing" },
    { project_id: "P-2", name: "Depot Refit" },
  ],
  unsupported: [
    { help_name: "Custom User Field", field: "user_data", reason: "no summary store for user-defined fields in this build" },
  ],
};

const runAnswer = {
  contract_version: SUMMARIZE_CONTRACT,
  kind: "summarize_run_result",
  scope: { choice: "all_projects", project_id: "P-1", tenant_id: "t1" },
  starting_wbs_id: null,
  summarize_to_wbs_level: 3,
  fields: catalogueAnswer.fields,
  projects: [
    {
      project_id: "P-1",
      name: "River Crossing",
      error: null,
      rows_written: 3,
      summarized_at: "2026-11-20T10:15:00+00:00",
      record_revision: 8,
      summarize_to_wbs_level: 3,
      // summarize.py:700-705 publishes these six beside the rollup for every project it rolled.
      // The marks above are calendar-only and the register already held a calendar spread, so the
      // honest note list is empty; the failure row below is the server's early return, which
      // carries only project_id, name and error.
      spreads_written: 6,
      summarize_periods_read: true,
      period_modes_selected: ["calendar"],
      period_modes_applied: ["calendar"],
      period_modes_replaced: ["calendar"],
      period_notes: [],
      rollup: [storedRow],
      // The same click's baseline half (summarize.py's per-project result). This project's field held
      // the live-project choice, so the source id is null and the note list is empty.
      baseline_read: true,
      baseline_source_kind: "CURRENT_PROJECT",
      baseline_source_id: null,
      baseline_rows_written: 3,
      baseline_notes: [],
      baseline_rollup: [baselineRow],
    },
    { project_id: "P-2", name: "Depot Refit", error: "SUMMARIZE_REVISION_CONFLICT" },
  ],
  projects_run: 1,
  projects_failed: 1,
  rows_written: 3,
  // `_handle_summarize`'s four baseline aggregates, beside the spread half's own totals: P-2's early
  // return carries no baseline keys, so only P-1 contributes to each of them.
  baseline_rows_written: 3,
  baseline_read: true,
  baseline_source_kinds: ["CURRENT_PROJECT"],
  baseline_notes: [],
  errors: [{ project_id: "P-2", code: "SUMMARIZE_REVISION_CONFLICT" }],
};

function parsedCatalogue(): SummarizeCatalogue {
  return parseSummarizeCatalogue(catalogueAnswer);
}

test("the catalogue parses contract-checked and keeps the server's own shapes", () => {
  const catalogue = parsedCatalogue();
  assert.equal(catalogue.contractVersion, SUMMARIZE_CONTRACT);
  assert.equal(catalogue.scopeProjectId, "P-1");
  assert.deepEqual(catalogue.scopes, ["open_projects", "all_projects"]);
  assert.equal(catalogue.storeAvailable, true);
  assert.equal(catalogue.project.summarizeToWbsLevel, 3);
  assert.equal(catalogue.project.lastSummarizedOn, "2026-10-01T08:00:00+00:00");
  assert.equal(catalogue.project.recordRevision, 7);
  assert.equal(catalogue.wbs.length, 4);
  assert.equal(catalogue.rollup[0].plannedCost, "1200.50");
  assert.equal(catalogue.rollup[0].descendantActivityCount, 2);
  assert.equal(catalogue.rollup[0].currencyMixed, false);
  // `GET /api/projects` answers ids and names only; the parser invents nothing else.
  assert.deepEqual(
    catalogue.projects.map((row) => [row.projectId, row.name]),
    [["P-1", "River Crossing"], ["P-2", "Depot Refit"]],
  );
  assert.equal(catalogue.projects[0].recordRevision, null);
  assert.deepEqual(
    catalogue.fields.map((row) => row.engineApplied),
    [true, true, false],
  );
  assert.deepEqual(catalogue.unsupported, [
    { helpName: "Custom User Field", field: "user_data", reason: "no summary store for user-defined fields in this build" },
  ]);

  assert.throws(() => parseSummarizeCatalogue({ ...catalogueAnswer, contract_version: "other.v1" }), /CONTRACT_MISMATCH/);
  assert.throws(() => parseSummarizeCatalogue({ ...catalogueAnswer, kind: "summarize_run_result" }), /CONTRACT_MISMATCH/);
  assert.throws(() => parseSummarizeCatalogue(null), /CONTRACT_MISMATCH/);

  // A deployment without a register says so, and the dialog disables Run on that.
  assert.equal(parseSummarizeCatalogue({ ...catalogueAnswer, store_available: false }).storeAvailable, false);
  // When an answer only carries `fields`, the unavailable half is the same rows
  // with engine_applied false, not an empty list that hides the gap.
  const { unsupported: _dropped, ...withoutUnsupported } = catalogueAnswer;
  assert.deepEqual(parseSummarizeCatalogue(withoutUnsupported).unsupported, [
    { helpName: "Custom User Field", field: "user_data", reason: "no summary store for user-defined fields in this build" },
  ]);
});

test("the node table lists every WBS node and never turns a null into a zero", () => {
  const rows = summarizeNodeRows(parsedCatalogue());
  assert.deepEqual(rows.map((row) => row.code), ["1", "1.1", "1.2", "1.3"]);
  const [root, excavation, concrete, backfill] = rows;
  // The root is in the tree but not in the register: never summarized.
  assert.equal(root.stored, false);
  assert.equal(root.rollup, null);
  assert.equal(excavation.stored, true);
  assert.equal(excavation.rollup?.units, "16");
  assert.equal(excavation.rollup?.remainingCost, "600.25");
  // A row the engine wrote with nothing in it stays empty rather than 0.
  assert.equal(concrete.stored, true);
  assert.equal(concrete.empty, true);
  assert.equal(concrete.rollup?.plannedCost, null);
  assert.equal(backfill.stored, false);
  assert.deepEqual(summarizeNodeRows(null), []);
});

test("the draft opens from the stored ceiling and the row that was pressed", () => {
  const catalogue = parsedCatalogue();
  assert.equal(defaultSummarizeDraft(catalogue).summarizeToWbsLevel, "3");
  assert.equal(defaultSummarizeDraft(catalogue).startingWbsId, "");
  assert.equal(defaultSummarizeDraft(catalogue, "all_projects").scope, "all_projects");
  // Help's bare Alt-T, Z is the command itself; its default is the Open Projects
  // choice the fly-out lists first.
  assert.equal(defaultSummarizeDraft(catalogue).scope, "open_projects");
  // A project that has never been summarized has no ceiling to prefill.
  const noState = { ...catalogue, project: { ...catalogue.project, summarizeToWbsLevel: null } };
  assert.equal(defaultSummarizeDraft(noState).summarizeToWbsLevel, "");
  assert.equal(defaultSummarizeDraft(null).summarizeToWbsLevel, "");

  const state = defaultSummarizeState("all_projects");
  assert.equal(state.loaded, false);
  assert.equal(state.catalogue, null);
  assert.equal(state.draft.scope, "all_projects");
});

test("the form reads the three controls and keeps the opened scope when the radio is invisible", () => {
  const previous = defaultSummarizeDraft(parsedCatalogue(), "all_projects");
  const draft = readSummarizeForm({ get: () => null }, previous);
  assert.deepEqual(draft, previous);

  const moved = readSummarizeForm(
    {
      get: (name: string) =>
        ({ summarizeScope: "open_projects", summarizeToWbsLevel: " 2 ", summarizeStartingWbs: " W-2 " }[name] ?? null),
    },
    previous,
  );
  assert.deepEqual(moved, { scope: "open_projects", summarizeToWbsLevel: "2", startingWbsId: "W-2" });

  // An unrecognised scope string is not a scope: the draft keeps what it was opened with.
  assert.equal(readSummarizeForm({ get: (name) => (name === "summarizeScope" ? "summary_only" : null) }, previous).scope, "all_projects");

  assert.equal(readSummarizeAction("run"), "run");
  assert.equal(readSummarizeAction("reload"), "reload");
  assert.equal(readSummarizeAction("scope"), "scope");
  assert.equal(readSummarizeAction("close"), "close");
  // Ch. 11 printed p. 10's manual step is its own action; a button this module does not print, or a
  // value typed into one, is never a write.
  assert.equal(readSummarizeAction("remove"), "remove");
  assert.equal(readSummarizeAction(null), "close");
  assert.equal(readSummarizeAction("teleport"), "close");
});

test("only the two fly-out scopes are commands with a scope", () => {
  assert.equal(summarizeScopeOfCommand("dialog.summarize.open_projects"), "open_projects");
  assert.equal(summarizeScopeOfCommand("dialog.summarize.all_projects"), "all_projects");
  assert.equal(summarizeScopeOfCommand("dialog.summarize"), null);
  assert.equal(summarizeScopeOfCommand("dialog.level-resources"), null);
  assert.equal(summarizeScopeOfCommand("dialog.summarize.summary_only_projects"), null);
});

test("the validator states the reasons the register would refuse a write", () => {
  const catalogue = parsedCatalogue();
  const draft = defaultSummarizeDraft(catalogue);
  assert.deepEqual(summarizeDraftIssues(draft, catalogue), []);
  assert.deepEqual(
    summarizeDraftIssues({ ...draft, summarizeToWbsLevel: "0" }, catalogue),
    [{ field: "summarizeToWbsLevel", message: "SUMMARIZE_WBS_LEVEL_INVALID" }],
  );
  assert.deepEqual(
    summarizeDraftIssues({ ...draft, summarizeToWbsLevel: "2.5" }, catalogue),
    [{ field: "summarizeToWbsLevel", message: "SUMMARIZE_WBS_LEVEL_INVALID" }],
  );
  assert.deepEqual(summarizeDraftIssues({ ...draft, summarizeToWbsLevel: "" }, catalogue), []);
  assert.deepEqual(
    summarizeDraftIssues({ ...draft, startingWbsId: "W-9" }, catalogue),
    [{ field: "startingWbsId", message: "SUMMARIZE_STARTING_WBS_NOT_FOUND" }],
  );
  assert.deepEqual(summarizeDraftIssues({ ...draft, startingWbsId: "W-2" }, catalogue), []);
  // Without a catalogue the node set is unknown, so nothing is refused on it.
  assert.deepEqual(summarizeDraftIssues({ ...draft, startingWbsId: "W-9" }, null), []);
});

test("the run body carries only the keys the request validator accepts", () => {
  const catalogue = parsedCatalogue();
  const draft = defaultSummarizeDraft(catalogue, "open_projects");
  const body = buildSummarizeRunBody(draft, catalogue, ["P-2", "P-2", " ", "P-3"]);
  assert.deepEqual(Object.keys(body).sort(), [
    "contract_version",
    "expected_revisions",
    "open_project_ids",
    "scope",
    "starting_wbs_id",
    "summarize_to_wbs_level",
  ]);
  assert.equal(body.contract_version, SUMMARIZE_CONTRACT);
  assert.equal(body.scope, "open_projects");
  assert.equal(body.starting_wbs_id, null);
  assert.equal(body.summarize_to_wbs_level, 3);
  // The only revision the catalogue publishes is the current project's; the
  // visible project list carries none, so no other project gets a CAS value.
  assert.deepEqual(body.expected_revisions, { "P-1": 7 });
  assert.deepEqual(body.open_project_ids, ["P-2", "P-3"]);

  const all = buildSummarizeRunBody({ ...draft, scope: "all_projects", startingWbsId: "W-2" }, catalogue, ["P-2"]);
  assert.equal(all.scope, "all_projects");
  assert.equal(all.starting_wbs_id, "W-2");
  assert.deepEqual(all.open_project_ids, [], "All Projects addresses the visible set, not the tab list");

  // A project with no stored state sends a null ceiling, which the route fills
  // from the project's own settings rather than the client guessing one.
  const unknown = buildSummarizeRunBody({ ...draft, summarizeToWbsLevel: "" }, null);
  assert.equal(unknown.summarize_to_wbs_level, null);
  assert.deepEqual(unknown.expected_revisions, {});
});

test("the run answer parses its scope choice, counters and per-project outcomes", () => {
  const result = parseSummarizeRunResult(runAnswer);
  assert.equal(result.scope, "all_projects");
  assert.equal(result.summarizeToWbsLevel, 3);
  assert.equal(result.startingWbsId, null);
  assert.equal(result.projectsRun, 1);
  assert.equal(result.projectsFailed, 1);
  assert.equal(result.rowsWritten, 3);
  assert.deepEqual(result.errors, [{ projectId: "P-2", code: "SUMMARIZE_REVISION_CONFLICT" }]);
  assert.equal(result.projects[0].error, null);
  assert.equal(result.projects[0].rowsWritten, 3);
  assert.equal(result.projects[0].lastSummarizedOn, "2026-11-20T10:15:00+00:00");
  assert.equal(result.projects[0].recordRevision, 8);
  assert.equal(result.projects[0].rollup[0].units, "16");
  // A failed project keeps its row and its code; it does not become an empty success.
  assert.equal(result.projects[1].projectId, "P-2");
  assert.equal(result.projects[1].rowsWritten, null);
  assert.equal(result.projects[1].rollup.length, 0);

  assert.throws(() => parseSummarizeRunResult({ ...runAnswer, kind: "summarize_catalogue" }), /CONTRACT_MISMATCH/);
  assert.throws(() => parseSummarizeRunResult({ ...runAnswer, contract_version: "p6-summarize.v2" }), /CONTRACT_MISMATCH/);
});

test("Last Summarized On reports the run's instant, then the stored stamp, then nothing", () => {
  const catalogue = parsedCatalogue();
  const base = defaultSummarizeState();
  assert.equal(summarizeLastRunOn({ ...base, catalogue }), "2026-10-01T08:00:00+00:00");
  assert.equal(summarizeLastRunOn({ ...base, catalogue, result: parseSummarizeRunResult(runAnswer) }), "2026-11-20T10:15:00+00:00");
  const never = {
    ...base,
    catalogue: { ...catalogue, project: { ...catalogue.project, lastSummarizedOn: null } },
  };
  assert.equal(summarizeLastRunOn(never), null);
});

/** The two routes are the same path; the transport decides success or failure. */
function fakeTransport(responses: Array<ApiResult<unknown>>): { transport: ApiTransport; calls: string[] } {
  const calls: string[] = [];
  let index = 0;
  const next = (): ApiResult<unknown> => responses[Math.min(index++, responses.length - 1)];
  return {
    calls,
    transport: {
      async get<T>(path: string): Promise<ApiResult<T>> {
        calls.push(`GET ${path}`);
        return next() as ApiResult<T>;
      },
      async post<TRequest, TResponse>(path: string, request: TRequest): Promise<ApiResult<TResponse>> {
        calls.push(`POST ${path} ${JSON.stringify(request)}`);
        return next() as ApiResult<TResponse>;
      },
      async delete<TRequest, TResponse>(path: string, request: TRequest): Promise<ApiResult<TResponse>> {
        calls.push(`DELETE ${path} ${JSON.stringify(request)}`);
        return next() as ApiResult<TResponse>;
      },
    } as unknown as ApiTransport,
  };
}

test("the catalogue and the run share one route and surface the server's codes", async () => {
  const read = fakeTransport([{ ok: true, data: catalogueAnswer }]);
  const catalogue = await loadSummarizeCatalogue(read.transport, context);
  assert.deepEqual(read.calls, [`GET /api/projects/${context.project_id}/p6/summarize`]);
  assert.equal(catalogue.project.projectId, "P-1");

  const failed = fakeTransport([{ ok: false, error: { code: "SUMMARIZE_STORE_UNAVAILABLE", retryable: true, message_key: "error.summarize.unavailable", available_actions: [] } }]);
  await assert.rejects(() => loadSummarizeCatalogue(failed.transport, context), /SUMMARIZE_STORE_UNAVAILABLE/);

  const body = buildSummarizeRunBody(defaultSummarizeDraft(catalogue, "all_projects"), catalogue);
  const wrote = fakeTransport([{ ok: true, data: runAnswer }]);
  const result = await runSummarize(wrote.transport, context, body, "key-1");
  assert.equal(result.projectsRun, 1);
  assert.match(wrote.calls[0], new RegExp(`^POST /api/projects/${context.project_id}/p6/summarize `));
  assert.match(wrote.calls[0], /"scope":"all_projects"/);

  const conflicted = fakeTransport([{ ok: false, error: { code: "SUMMARIZE_REVISION_CONFLICT", retryable: false, message_key: "error.request.invalid", available_actions: [] } }]);
  await assert.rejects(() => runSummarize(conflicted.transport, context, body, "key-2"), /SUMMARIZE_REVISION_CONFLICT/);
});

/**
 * The 'Select summarization periods' section, seen from Tools > Summarize. Ch. 11 printed pp. 9-10
 * of 31 make the two marks the cause of what a run stores, and ch. 14 printed p. 108 of 187 defines
 * the four fields, so the dialog has to distinguish marks the administrator set from a row the
 * deployment could not read from a deployment with no section at all - each is a different run.
 */
function periodsWith(patch: Record<string, unknown>) {
  return { ...periodsSection, ...patch };
}

function catalogueWith(periods: unknown): SummarizeCatalogue {
  return parseSummarizeCatalogue({ ...catalogueAnswer, summarize_periods: periods });
}

function dialogOptions(patch: Partial<DialogOptions> = {}): DialogOptions {
  return {
    locale: "en",
    layout: { groupBy: "wbs", ganttScale: "day", showRelationships: true, density: "compact" },
    sortColumns: [{ id: "name", label: "Activity Name" }],
    sortColumnId: "name",
    sortDirection: "asc",
    sortLevels: [{ columnId: "name", direction: "asc" }],
    rowHeight: 26,
    fontSize: 12,
    barHeight: 16,
    barTone: "crimson",
    presentation: DEFAULT_PRESENTATION,
    dataAvailability: { actual: true, baseline: false },
    summarize: defaultSummarizeState(),
    ...patch,
  };
}

/** Undo `esc` so an assertion can quote the printed sentence rather than its entities. */
function printed(html: string, marker: string, closer: "p" | "div" = "p"): string {
  const raw = new RegExp(`${marker}>([\\s\\S]*?)</${closer}>`).exec(html)?.[1] ?? "";
  return raw
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
}

test("the summarization section parses with the server's labels, and a missing one stays missing", () => {
  const periods = catalogueWith(periodsSection).periods;
  assert.ok(periods);
  assert.equal(periods.byCalendar, true);
  assert.equal(periods.byFinancialPeriod, false);
  assert.equal(periods.wbsInterval, "month");
  assert.equal(periods.resourceInterval, "week");
  assert.deepEqual(periods.modes, ["calendar"]);
  assert.deepEqual(periods.intervals, ["day", "week", "month", "year"]);
  assert.equal(periods.labels.resource_interval, "Resource/Role Assignment Level");
  assert.equal(periods.read, true);

  // Absent is reported as absent: the dialog must not present the printed defaults as a choice.
  assert.equal(catalogueWith(undefined).periods, null);
  assert.equal(parseSummarizePeriodsView(null), null);
  assert.equal(parseSummarizePeriodsView("month"), null);
  // A payload from before the block published `read` is still a section the store answered for.
  const { read: _dropped, ...beforeRead } = periodsSection;
  assert.equal(parseSummarizePeriodsView(beforeRead)?.read, true);
  // A mark that is not a boolean is a mark that was never made, and a width the server did not
  // state as text is no width; neither becomes a truthy accident or an invented default.
  const sloppy = parseSummarizePeriodsView(periodsWith({ by_calendar: "yes", wbs_interval: 7, modes: "calendar" }));
  assert.equal(sloppy?.byCalendar, false);
  assert.equal(sloppy?.wbsInterval, "");
  assert.deepEqual(sloppy?.modes, []);
});

test("a run states the periods it stored, the ones it overwrote and the rows it left", () => {
  const result = parseSummarizeRunResult(runAnswer);
  const rolled = result.projects[0];
  assert.equal(rolled.spreadsWritten, 6);
  assert.equal(rolled.periodsRead, true);
  assert.deepEqual(rolled.modesSelected, ["calendar"]);
  assert.deepEqual(rolled.modesReplaced, ["calendar"]);
  assert.equal(
    summarizePeriodOutcome(rolled)?.en,
    "Periods stored for: By calendar. Overwritten: By calendar. Spread rows: 6.",
  );
  assert.match(summarizePeriodOutcome(rolled)?.fa ?? "", /^دوره‌های ذخیره‌شده: بر اساس تقویم\. بازنویسی‌شده: بر اساس تقویم\. ردیف‌های spread: 6\.$/);
  assert.deepEqual(summarizePeriodNotes(rolled), []);
  // A catalogue row is not a run, so it has no outcome to print.
  assert.equal(summarizePeriodOutcome(catalogueWith(periodsSection).projects[0]), null);
  // The server's early return for a failed project carries only id, name and error; the parser
  // invents no zero spreads for it.
  assert.equal(result.projects[1].spreadsWritten, null);
  assert.equal(summarizePeriodOutcome(result.projects[1]), null);
  assert.deepEqual(summarizePeriodNotes(result.projects[1]), []);

  // Both boxes cleared (ch. 11 printed p. 10 first bullet): the rollup is saved, nothing is spread.
  const cleared = parseSummarizeRunResult({
    ...runAnswer,
    projects: [
      {
        ...runAnswer.projects[0],
        spreads_written: 0,
        period_modes_selected: [],
        period_modes_applied: [],
        period_modes_replaced: [],
        period_notes: ["both-summarization-period-options-cleared"],
      },
    ],
  });
  assert.equal(
    summarizePeriodOutcome(cleared.projects[0])?.en,
    "Periods stored for: nothing. Overwritten: nothing. Spread rows: 0.",
  );
  assert.deepEqual(summarizePeriodNotes(cleared.projects[0]).map((note) => note.en), [
    "Neither 'By calendar' nor 'By financial period' is marked on the Options tab, so this run stored no resource spreads; the rollup itself is still saved.",
  ]);

  // 'By financial period' marked with no financial period calendars (p. 10 second bullet): the
  // calendar half still runs, so applied names one mode while selected names two.
  const noDictionary = parseSummarizeRunResult({
    ...runAnswer,
    projects: [
      {
        ...runAnswer.projects[0],
        spreads_written: 6,
        period_modes_selected: ["calendar", "financial"],
        period_modes_applied: ["calendar"],
        period_modes_replaced: [],
        period_notes: ["financial-periods-not-defined"],
      },
    ],
  });
  assert.equal(
    summarizePeriodOutcome(noDictionary.projects[0])?.en,
    "Periods stored for: By calendar. Overwritten: nothing. Spread rows: 6.",
  );
  assert.match(summarizePeriodNotes(noDictionary.projects[0])[0].fa, /هیچ تقویم دورهٔ مالی تعریف نشده است/);

  // A note code this build does not know is passed through, never dropped and never reworded.
  const future = parseSummarizeRunResult({
    ...runAnswer,
    projects: [{ ...runAnswer.projects[0], period_notes: ["a-note-from-a-later-build"] }],
  });
  assert.deepEqual(summarizePeriodNotes(future.projects[0]), [
    { en: "a-note-from-a-later-build", fa: "a-note-from-a-later-build" },
  ]);
});

test("the dialog prints the administrator's marks and the rule that follows from them", () => {
  const html = summarizeDialogMarkup(dialogOptions({ summarize: { ...defaultSummarizeState(), catalogue: catalogueWith(periodsSection), loaded: true } }));
  assert.match(html, /<fieldset class="cp-dialog-group" data-summarize-periods>/);
  assert.equal(
    printed(html, "data-summarize-periods-state"),
    "By calendar is marked (WBS Level month, Resource/Role Assignment Level week); By financial period is cleared.",
  );
  assert.equal(
    printed(html, "data-summarize-periods-rule"),
    "By calendar stores the activity and resource spreads at the two widths above; spreads a marked run left behind are not removed when the box is later cleared (ch. 11 p. 10).",
  );

  // Both marked: the page's own warning about the summarizer jobs, in the page's words.
  const both = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue: catalogueWith(periodsWith({ by_financial_period: true, modes: ["calendar", "financial"] })), loaded: true },
    }),
  );
  assert.equal(
    printed(both, "data-summarize-periods-state"),
    "By calendar is marked (WBS Level month, Resource/Role Assignment Level week); By financial period is marked.",
  );
  assert.match(printed(both, "data-summarize-periods-rule"), /the runtime of summarizer jobs increases \(ch\. 11 p\. 10\)/);

  // Financial only: the rule points at the Financial Periods dictionary, which is ch. 14's own
  // dependency for that box (printed p. 108).
  const financial = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: catalogueWith(periodsWith({ by_calendar: false, by_financial_period: true, modes: ["financial"] })),
        loaded: true,
      },
    }),
  );
  assert.match(printed(financial, "data-summarize-periods-state"), /By calendar is cleared .*By financial period is marked\.$/);
  assert.match(printed(financial, "data-summarize-periods-rule"), /Financial Periods dictionary/);

  // Neither marked: the run saves the rollup and stores no spreads at all.
  const neither = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue: catalogueWith(periodsWith({ by_calendar: false, modes: [] })), loaded: true },
    }),
  );
  assert.match(printed(neither, "data-summarize-periods-rule"), /^Neither box is marked, so a run saves the rollup and stores no resource spreads at all/);

  // The row could not be read: the marks shown are the printed defaults and the run stores nothing.
  const unreadable = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue: catalogueWith(periodsWith({ read: false })), loaded: true },
    }),
  );
  assert.match(printed(unreadable, "data-summarize-periods-state"), /could not be read.*printed defaults/);
  assert.match(printed(unreadable, "data-summarize-periods-rule"), /^Nothing is marked that the dialog can see/);

  // No section at all is a third state, worded differently from an unreadable row.
  const sectionless = summarizeDialogMarkup(dialogOptions());
  assert.match(printed(sectionless, "data-summarize-periods-state"), /answered no summarization-period section/);
  assert.equal(
    printed(sectionless, "data-summarize-periods-state") === printed(unreadable, "data-summarize-periods-state"),
    false,
  );

  // Persian keeps the server's field names and translates the marks and the widths.
  const fa = summarizeDialogMarkup(
    dialogOptions({
      locale: "fa",
      summarize: { ...defaultSummarizeState(), catalogue: catalogueWith(periodsSection), loaded: true },
    }),
  );
  assert.match(printed(fa, "data-summarize-periods-state"), /«By calendar» علامت دارد \(WBS Level ماه/);
  assert.match(printed(fa, "data-summarize-periods-state"), /«By financial period» علامت ندارد/);
  assert.match(printed(fa, "data-summarize-periods-rule"), /گزینهٔ «بر اساس تقویم»/);
});

test("each project row says what its own run stored, and an unrun project says nothing", () => {
  const html = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: catalogueWith(periodsSection),
        loaded: true,
        result: parseSummarizeRunResult({
          ...runAnswer,
          projects: [
            { ...runAnswer.projects[0], period_notes: ["financial-periods-out-of-range", "no-timephased-assignment-rows"] },
            runAnswer.projects[1],
          ],
        }),
      },
    }),
  );
  const outcome = printed(html, 'data-summarize-period-outcome="P-1"', "div");
  assert.match(outcome, /^Periods stored for: By calendar\. Overwritten: By calendar\. Spread rows: 6\./);
  const notes = [...outcome.matchAll(/data-summarize-period-note="P-1-(\d+)">([^<]*)/g)];
  assert.deepEqual(notes.map(([, index]) => index), ["0", "1"]);
  assert.match(notes[0][2], /Some summarized days fall outside the stored financial periods/);
  assert.match(notes[1][2], /The project has no timephased assignment rows/);
  // P-2 failed before the spreading step, so its verdict cell carries no period facts at all, and
  // it is not described with the wording reserved for a run that rolled without stating periods.
  assert.equal(html.includes('data-summarize-period-outcome="P-2"'), false);
  assert.equal(html.includes("the run stated no summarization-period outcome"), false);
  assert.match(html, /Failed: SUMMARIZE_REVISION_CONFLICT/);

  // A project the run wrote with no period fields is said honestly, not as "0 spreads".
  const silent = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: catalogueWith(periodsSection),
        loaded: true,
        result: parseSummarizeRunResult({
          ...runAnswer,
          projects: [
            {
              project_id: "P-1",
              name: "River Crossing",
              error: null,
              rows_written: 3,
              summarized_at: "2026-11-20T10:15:00+00:00",
            },
          ],
          errors: [],
          projects_failed: 0,
        }),
      },
    }),
  );
  assert.equal(
    printed(silent, 'data-summarize-period-outcome="P-1"', "div"),
    "the run stated no summarization-period outcome",
  );
});

test("the stored spreads parse as the register answers them, with no invented value or width", () => {
  const catalogue = catalogueWith(periodsSection);
  assert.equal(catalogue.spreads.length, 2);
  assert.equal(catalogue.spreadsTruncated, false);
  const calendar = catalogue.spreads[0];
  assert.deepEqual(
    [calendar.mode, calendar.subjectKind, calendar.subjectId, calendar.periodKey, calendar.interval],
    ["calendar", "wbs", "W-2", "2026-10-01", "month"],
  );
  assert.deepEqual(
    [calendar.periodStart, calendar.periodEnd, calendar.metric, calendar.value, calendar.currency],
    ["2026-10-01", "2026-10-31", "units", "16", "USD"],
  );
  // A financial row's width belongs to the Financial Periods dictionary, so the register's null
  // stays null instead of borrowing the calendar row's month, and an absent value stays absent.
  const financial = catalogue.spreads[1];
  assert.equal(financial.interval, null);
  assert.equal(financial.value, null);
  assert.equal(financial.currency, null);
  assert.deepEqual(
    parseSummarizeCatalogue({ ...catalogueAnswer, spreads: undefined }).spreads,
    [],
  );
  // A number is printed as the text the client shows, and a list that is not a list is no list.
  assert.equal(
    parseSummarizeCatalogue({ ...catalogueAnswer, spreads: [{ ...spreadAnswer[0], value: 12.5 }] }).spreads[0]
      .value,
    "12.5",
  );
  assert.equal(parseSummarizeCatalogue({ ...catalogueAnswer, spreads: "none", spreads_truncated: 1 }).spreads.length, 0);
  assert.equal(parseSummarizeCatalogue({ ...catalogueAnswer, spreads: "none", spreads_truncated: 1 }).spreadsTruncated, false);
});

test("the dialog prints the stored spreads, the register's own cut, and the empty case in words", () => {
  const html = summarizeDialogMarkup(
    dialogOptions({ summarize: { ...defaultSummarizeState(), catalogue: catalogueWith(periodsSection), loaded: true } }),
  );
  assert.match(html, /<fieldset class="cp-dialog-group" data-summarize-spreads>/);
  const rows = [...html.matchAll(/<tr data-summarize-spread="(\d+)">([\s\S]*?)<\/tr>/g)];
  assert.deepEqual(rows.map(([, index]) => index), ["0", "1"]);
  assert.match(rows[0][2], /By calendar/);
  assert.match(rows[0][2], /WBS — W-2/);
  assert.match(rows[0][2], /<td>month<\/td>/);
  assert.match(rows[0][2], /<td>2026-10-01 → 2026-10-31<\/td>/);
  assert.match(rows[0][2], /<td>Units<\/td>/);
  assert.match(rows[0][2], /<td>16<\/td>/);
  assert.match(rows[1][2], /By financial period/);
  assert.match(rows[1][2], /Resource — R-7/);
  assert.match(rows[1][2], /dictionary period/);
  assert.match(rows[1][2], /not stored/);
  assert.equal(html.includes("data-summarize-spreads-truncated"), false);
  assert.equal(html.includes("data-summarize-spreads-empty"), false);

  // The register's cut is repeated as the server states it, not presented as the whole spread.
  const cut = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue: parseSummarizeCatalogue({ ...catalogueAnswer, spreads_truncated: true }), loaded: true },
    }),
  );
  assert.match(printed(cut, "data-summarize-spreads-truncated"), /cut this list at 2 rows/);

  // Empty with a marked section: the run has written none yet, and clearing a box leaves rows standing.
  const markedEmpty = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue: parseSummarizeCatalogue({ ...catalogueAnswer, spreads: [] }), loaded: true },
    }),
  );
  assert.match(printed(markedEmpty, "data-summarize-spreads-empty"), /no spread rows for this project yet/);

  // Empty with neither box marked is the expected outcome of that run, which is a different sentence.
  const clearedEmpty = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: parseSummarizeCatalogue({
          ...catalogueAnswer,
          spreads: [],
          summarize_periods: periodsWith({ by_calendar: false, modes: [] }),
        }),
        loaded: true,
      },
    }),
  );
  assert.match(printed(clearedEmpty, "data-summarize-spreads-empty"), /a run with neither box marked/);
  assert.equal(
    printed(clearedEmpty, "data-summarize-spreads-empty") === printed(markedEmpty, "data-summarize-spreads-empty"),
    false,
  );

  // An unread catalogue is not an empty register.
  const loading = summarizeDialogMarkup(dialogOptions({ summarize: { ...defaultSummarizeState(), loaded: false } }));
  assert.match(loading, /data-summarize-spreads-loading/);

  // Persian names the mode, the subject and the metric in the page's own words, and keeps the value.
  const fa = summarizeDialogMarkup(
    dialogOptions({ locale: "fa", summarize: { ...defaultSummarizeState(), catalogue: catalogueWith(periodsSection), loaded: true } }),
  );
  const faRows = [...fa.matchAll(/<tr data-summarize-spread="(\d+)">([\s\S]*?)<\/tr>/g)];
  assert.match(faRows[0][2], /بر اساس تقویم/);
  assert.match(faRows[0][2], /<td>ماه<\/td>/);
  assert.match(faRows[0][2], /<td>واحدها<\/td>/);
  assert.match(faRows[0][2], /<td>16<\/td>/);
  assert.match(faRows[1][2], /بر اساس دورهٔ مالی/);
  assert.match(faRows[1][2], /منبع — R-7/);
  assert.match(faRows[1][2], /دورهٔ فهرست/);
});

/**
 * The Project Baseline half of the same click. Ch. 11 printed p. 11 of 31 gives the Project Baseline
 * field two answers — a stored baseline or "select the current project" — and printed p. 10 keeps
 * "what the baseline roll stored" a separate fact from the period spreads, so the client carries the
 * source kind, the snapshot id and the note codes rather than flattening them into one row count.
 */
test("the catalogue parses the Project Baseline field and the stored baseline rows", () => {
  const catalogue = parsedCatalogue();
  assert.deepEqual(catalogue.projectBaseline, {
    read: true,
    kind: "BASELINE",
    baselineId: "BL-2026-06",
    assignedAt: "2026-10-01T08:00:00+00:00",
    sources: ["BASELINE", "CURRENT_PROJECT"],
  });
  assert.deepEqual(catalogue.baselineRollup, [
    {
      wbsId: "W-2",
      level: 2,
      activityCount: 2,
      plannedStart: "2026-09-01",
      plannedFinish: "2026-09-20",
      budgetedCost: "1200.50",
      currency: "USD",
      currencyMixed: false,
      sourceKind: "BASELINE",
      sourceId: "BL-2026-06",
      summarizedAt: "2026-10-01T08:00:00+00:00",
    },
  ]);
  // The baseline rows are their own list; the period half's rollup is untouched by them.
  assert.equal(catalogue.rollup.length, 2);

  // Absent block is null — a deployment that never read the field — not an empty slot.
  const { project_baseline: _noBlock, baseline_rollup: _noRows, ...sectionless } = catalogueAnswer;
  const bare = parseSummarizeCatalogue(sectionless);
  assert.equal(bare.projectBaseline, null);
  assert.deepEqual(bare.baselineRollup, []);
  assert.equal(parseSummarizeBaselineField(undefined), null);
  assert.equal(parseSummarizeBaselineField(null), null);

  // The live-project choice has no snapshot, so the id stays null instead of a placeholder.
  const live = parseSummarizeCatalogue({
    ...catalogueAnswer,
    project_baseline: {
      read: true,
      kind: "CURRENT_PROJECT",
      baseline_id: null,
      assigned_at: "2026-11-20T10:15:00+00:00",
      sources: ["BASELINE", "CURRENT_PROJECT"],
    },
  });
  assert.equal(live.projectBaseline?.kind, "CURRENT_PROJECT");
  assert.equal(live.projectBaseline?.baselineId, null);
  // The stamp survives the parse for the live half too; only the id is withheld, because there is no
  // snapshot to name. The producer side is tests/test_summarize.py::test_the_current_project_choice…
  assert.equal(live.projectBaseline?.assignedAt, "2026-11-20T10:15:00+00:00");

  // An unread field is still an answered block, and a non-string in `sources` is no source.
  assert.deepEqual(parseSummarizeBaselineField({ read: false }), {
    read: false,
    kind: null,
    baselineId: null,
    assignedAt: null,
    sources: [],
  });
  assert.deepEqual(
    parseSummarizeBaselineField({ read: true, kind: "BASELINE", sources: ["BASELINE", 7, null] })?.sources,
    ["BASELINE"],
  );
});

test("a run names the source its baseline numbers came from, and says the two notes in ch. 11's words", () => {
  const result = parseSummarizeRunResult(runAnswer);
  assert.equal(result.baselineRowsWritten, 3);
  assert.equal(result.baselineRead, true);
  assert.deepEqual(result.baselineSourceKinds, ["CURRENT_PROJECT"]);
  assert.deepEqual(result.baselineNotes, []);

  const rolled = result.projects[0];
  assert.equal(rolled.baselineSourceKind, "CURRENT_PROJECT");
  assert.equal(rolled.baselineSourceId, null);
  assert.equal(rolled.baselineRowsWritten, 3);
  assert.deepEqual(rolled.baselineRollup.map((row) => [row.sourceKind, row.sourceId, row.summarizedAt]), [
    ["CURRENT_PROJECT", null, "2026-11-20T10:15:00+00:00"],
  ]);
  assert.deepEqual(summarizeBaselineOutcome(rolled), {
    en: "Baseline rows stored: 3. Source: the current project.",
    fa: "ردیف‌های مبنا ذخیره‌شده: 3. منبع: پروژهٔ فعلی.",
  });

  // P-2 is the server's early return: no run fields, so no baseline sentence is invented for it.
  assert.equal(result.projects[1].baselineRead, null);
  assert.equal(summarizeBaselineOutcome(result.projects[1]), null);

  // A snapshot source names its id; an unknown one is printed rather than renamed.
  assert.match(
    summarizeBaselineOutcome({ ...rolled, baselineSourceKind: "BASELINE", baselineSourceId: "BL-2026-06" })!.en,
    /^Baseline rows stored: 3\. Source: the assigned baseline \(BL-2026-06\)\.$/,
  );
  assert.equal(
    summarizeBaselineOutcome({ ...rolled, baselineSourceKind: "SOMETHING_NEW", baselineSourceId: null })!.en,
    "Baseline rows stored: 3. Source: SOMETHING_NEW.",
  );
  // An unassigned field is a different answer from an unread one, and both differ from a stored roll.
  assert.match(
    summarizeBaselineOutcome({ ...rolled, baselineSourceKind: null, baselineSourceId: null })!.en,
    /^Baseline rows stored: 3\. No baseline is selected for the Project Baseline field, so this run rolled none\.$/,
  );
  assert.match(
    summarizeBaselineOutcome({ ...rolled, baselineRead: false, baselineSourceKind: null, baselineRowsWritten: 0 })!.en,
    /^Baseline rows stored: 0\. The Project Baseline field could not be read, so the values an earlier run stored were left standing\.$/
  );
  assert.equal(summarizeBaselineOutcome({ ...rolled, baselineRead: null }), null);

  // The two note codes the run can report, plus a code from a later build passed through untouched.
  assert.deepEqual(
    summarizeBaselineNotes({
      ...rolled,
      baselineNotes: ["project-baseline-not-assigned", "assigned-baseline-has-no-activity-rows", "a-later-code"],
    }),
    [
      SUMMARIZE_BASELINE_NOTE_TEXT["project-baseline-not-assigned"],
      SUMMARIZE_BASELINE_NOTE_TEXT["assigned-baseline-has-no-activity-rows"],
      { en: "a-later-code", fa: "a-later-code" },
    ],
  );
  assert.match(
    SUMMARIZE_BASELINE_NOTE_TEXT["project-baseline-not-assigned"].fa,
    /در پنجرهٔ انتساب خطوط مبنا یک مبنا یا پروژهٔ فعلی را انتخاب کنید/
  );

  // The field's three pre-run answers are three different sentences, and no field is no sentence.
  assert.equal(summarizeBaselineFieldText(null), null);
  assert.deepEqual(summarizeBaselineFieldText({ read: true, kind: null, baselineId: null, assignedAt: null, sources: [] }), {
    en: "Project Baseline: not assigned. Select a baseline or the current project on the Assign Baselines dialog.",
    fa: "مبنای پروژه: انتساب نیافته. در پنجرهٔ انتساب خطوط مبنا یک مبنا یا پروژهٔ فعلی را انتخاب کنید.",
  });
  assert.equal(
    summarizeBaselineFieldText({ read: false, kind: "BASELINE", baselineId: "BL-1", assignedAt: null, sources: [] })!.en,
    "Project Baseline: this deployment could not read the baseline assignment."
  );
  assert.equal(
    summarizeBaselineFieldText({ read: true, kind: "CURRENT_PROJECT", baselineId: null, assignedAt: "2026-11-20T10:15:00+00:00", sources: [] })!
      .en,
    "Project Baseline: the current project — 2026-11-20T10:15:00+00:00."
  );
  // An unknown kind is printed as the register stated it, and a missing stamp leaves no dangling dash.
  assert.equal(
    summarizeBaselineFieldText({ read: true, kind: "SOMETHING_NEW", baselineId: "X", assignedAt: null, sources: [] })!.en,
    "Project Baseline: SOMETHING_NEW."
  );
  assert.deepEqual(summarizeBaselineSourceText("BASELINE"), { en: "the assigned baseline", fa: "مبنای انتساب‌یافته" });
  assert.equal(summarizeBaselineSourceText(null), null);
});

test("the dialog states the field's choice, the stored baseline rows, and which source the run used", () => {
  const opened = summarizeDialogMarkup(
    dialogOptions({ summarize: { ...defaultSummarizeState(), catalogue: parsedCatalogue(), loaded: true } }),
  );
  assert.match(opened, /<fieldset class="cp-dialog-group" data-summarize-baseline>/);
  assert.equal(
    printed(opened, "data-summarize-baseline-state"),
    "Project Baseline: the assigned baseline (BL-2026-06) — 2026-10-01T08:00:00+00:00."
  );
  const storedRows = [...opened.matchAll(/<tr data-summarize-baseline-row="(\d+)">([\s\S]*?)<\/tr>/g)];
  assert.equal(storedRows.length, 1);
  assert.match(storedRows[0][2], /<td>W-2<\/td>/);
  assert.match(storedRows[0][2], /<td>2<\/td>/);
  assert.match(storedRows[0][2], /2026-09-01 → 2026-09-20/);
  assert.match(storedRows[0][2], /<td>1200\.50<\/td>/);
  assert.match(storedRows[0][2], /<td>USD<\/td>/);
  assert.match(storedRows[0][2], /<td>the assigned baseline — BL-2026-06<\/td>/);
  assert.match(storedRows[0][2], /<td>2026-10-01T08:00:00\+00:00<\/td>/);

  // A live-project slot is named without an id, because there is no snapshot to show.
  const live = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: parseSummarizeCatalogue({
          ...catalogueAnswer,
          project_baseline: { read: true, kind: "CURRENT_PROJECT", baseline_id: null, assigned_at: "2026-11-20T10:15:00+00:00", sources: [] },
          baseline_rollup: [baselineRow],
        }),
        loaded: true,
      },
    }),
  );
  assert.equal(printed(live, "data-summarize-baseline-state"), "Project Baseline: the current project — 2026-11-20T10:15:00+00:00.");
  const liveRow = /<tr data-summarize-baseline-row="0">([\s\S]*?)<\/tr>/.exec(live)?.[1] ?? "";
  assert.match(liveRow, /<td>the current project<\/td>/);
  assert.match(liveRow, /<td>2026-11-20T10:15:00\+00:00<\/td>/);
  assert.equal(liveRow.includes("null"), false);

  // An assigned field with no stored rows says so in words, next to a field that is not assigned.
  const empty = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: parseSummarizeCatalogue({ ...catalogueAnswer, baseline_rollup: [] }),
        loaded: true,
      },
    }),
  );
  assert.match(printed(empty, "data-summarize-baseline-empty"), /holds no baseline values for this project/);
  const unassigned = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: parseSummarizeCatalogue({
          ...catalogueAnswer,
          project_baseline: { read: true, kind: null, baseline_id: null, assigned_at: null, sources: [] },
          baseline_rollup: [],
        }),
        loaded: true,
      },
    }),
  );
  assert.match(printed(unassigned, "data-summarize-baseline-state"), /^Project Baseline: not assigned\./);
  assert.equal(
    printed(unassigned, "data-summarize-baseline-state") === printed(empty, "data-summarize-baseline-state"),
    false,
  );

  // No block at all is a deployment fact, worded apart from an unassigned slot and from a load.
  const { project_baseline: _noBlock, baseline_rollup: _noRows, ...sectionless } = catalogueAnswer;
  const bare = summarizeDialogMarkup(
    dialogOptions({ summarize: { ...defaultSummarizeState(), catalogue: parseSummarizeCatalogue(sectionless), loaded: true } }),
  );
  assert.match(printed(bare, "data-summarize-baseline-state"), /answered no Project Baseline block/);
  const loading = summarizeDialogMarkup(dialogOptions({ summarize: { ...defaultSummarizeState(), loaded: false } }));
  assert.match(printed(loading, "data-summarize-baseline-state"), /Reading the Project Baseline field…/);
  assert.match(printed(loading, "data-summarize-baseline-empty"), /holds no baseline values/);

  // The run's own aggregate line, beside the rollup verdict that already says something else.
  const ran = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue: parsedCatalogue(), loaded: true, result: parseSummarizeRunResult(runAnswer) },
    }),
  );
  assert.equal(printed(ran, "data-summarize-baseline-run"), "Baseline rows stored: 3. Sources used: the current project.");
  assert.match(printed(ran, "data-summarize-result-verdict"), /3 rows stored/);
  const cell = printed(ran, 'data-summarize-baseline-outcome="P-1"', "div");
  assert.match(cell, /^Baseline rows stored: 3\. Source: the current project\./);
  // The refused project carries no baseline claim, and the written cell keeps its own verdict.
  assert.equal(ran.includes('data-summarize-baseline-outcome="P-2"'), false);
  assert.equal(ran.includes("the run stated no baseline outcome"), false);

  // An unread field says the earlier stored values stayed, and a note rides inside the same cell.
  const noted = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: parsedCatalogue(),
        loaded: true,
        result: parseSummarizeRunResult({
          ...runAnswer,
          projects: [
            {
              ...runAnswer.projects[0],
              baseline_source_kind: null,
              baseline_source_id: null,
              baseline_rows_written: 0,
              baseline_notes: ["project-baseline-not-assigned", "assigned-baseline-has-no-activity-rows"],
            },
          ],
          baseline_read: false,
          baseline_source_kinds: [],
          baseline_rows_written: 0,
        }),
      },
    }),
  );
  assert.match(
    printed(noted, "data-summarize-baseline-run"),
    /^Baseline rows stored: 0\. The Project Baseline field could not be read, so the run rolled no source/
  );
  const notedCell = printed(noted, 'data-summarize-baseline-outcome="P-1"', "div");
  assert.match(notedCell, /No baseline is selected for the Project Baseline field, so this run rolled none\./);
  const noteSpans = [...notedCell.matchAll(/data-summarize-baseline-note="P-1-(\d+)">([^<]*)/g)];
  assert.deepEqual(noteSpans.map(([, index]) => index), ["0", "1"]);
  assert.match(noteSpans[0][2], /pick a baseline or the current project on the Assign Baselines dialog/);
  assert.match(noteSpans[1][2], /holds no activity rows/);

  // A row the run wrote with no baseline keys at all is stated honestly, not as "0 baseline rows".
  const silent = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue: parsedCatalogue(),
        loaded: true,
        result: parseSummarizeRunResult({
          ...runAnswer,
          projects: [
            { project_id: "P-1", name: "River Crossing", error: null, rows_written: 3, summarized_at: "2026-11-20T10:15:00+00:00" },
          ],
          errors: [],
          projects_failed: 0,
        }),
      },
    }),
  );
  assert.equal(printed(silent, 'data-summarize-baseline-outcome="P-1"', "div"), "the run stated no baseline outcome");

  // Persian names both sources and the field in the printed page's own terms.
  const fa = summarizeDialogMarkup(
    dialogOptions({
      locale: "fa",
      summarize: { ...defaultSummarizeState(), catalogue: parsedCatalogue(), loaded: true, result: parseSummarizeRunResult(runAnswer) },
    }),
  );
  assert.equal(
    printed(fa, "data-summarize-baseline-state"),
    "مبنای پروژه: مبنای انتساب‌یافته (BL-2026-06) — 2026-10-01T08:00:00+00:00."
  );
  assert.equal(
    printed(fa, "data-summarize-baseline-run"),
    "ردیف‌های مبنا ذخیره‌شده: 3. منابع استفاده‌شده: پروژهٔ فعلی."
  );
  assert.match(printed(fa, 'data-summarize-baseline-outcome="P-1"', "div"), /^ردیف‌های مبنا ذخیره‌شده: 3\. منبع: پروژهٔ فعلی\./);
  const faRow = /<tr data-summarize-baseline-row="0">([\s\S]*?)<\/tr>/.exec(fa)?.[1] ?? "";
  assert.match(faRow, /<td>مبنای انتساب‌یافته — BL-2026-06<\/td>/);
});

/**
 * The manual removal ch. 11 printed p. 10 asks for: "the previously existing summary activity and
 * resource spreads are not removed; you must remove them manually". The three tests below are the
 * dialog's half of that sentence - which boxes it offers, what it sends, and what it reports back -
 * over the shape `project_lifecycle_routes._handle_summarize` answers on DELETE.
 */
const removalAnswer = {
  contract_version: SUMMARIZE_CONTRACT,
  kind: SUMMARIZE_REMOVAL_RESULT_KIND,
  project_id: "P-1",
  modes_removed: ["calendar"],
  rows_removed: 4,
  rows_per_mode: { calendar: 4 },
  standing_per_mode: { financial: 2 },
  record_revision: 7,
};

/** A form read of the kind the shell hands over: `getAll` is what a ticked checkbox group answers. */
function removalForm(modes: string[], action = "remove") {
  return {
    get: (name: string) => (name === "summarizeAction" ? action : modes[0] ?? null),
    getAll: (name: string) => (name === "summarizeRemoveMode" ? modes : []),
  };
}

test("the removal names its modes in the register's order and refuses to guess them", () => {
  assert.deepEqual(readSummarizeRemovalModes(removalForm(["financial", "calendar"])), [
    "calendar",
    "financial",
  ], "tick order is not the receipt's order");
  // A mode the register does not know is dropped here as well as refused server-side, so a tampered
  // form cannot widen what the delete is about.
  assert.deepEqual(readSummarizeRemovalModes(removalForm(["weekly", "calendar"])), ["calendar"]);
  assert.deepEqual(readSummarizeRemovalModes({ get: () => null, getAll: () => [] }), []);
  // A host that can only `get` still sees the first box rather than none.
  assert.deepEqual(
    readSummarizeRemovalModes({ get: (name: string) => (name === "summarizeRemoveMode" ? "financial" : null) }),
    ["financial"],
  );
});

test("the boxes offered are the modes the register holds rows for", () => {
  const catalogue = parsedCatalogue();
  assert.deepEqual(summarizeStoredModes(catalogue), ["calendar", "financial"]);
  assert.deepEqual(summarizeStoredModes({ ...catalogue, spreads: [] }), []);
  assert.deepEqual(
    summarizeStoredModes({
      ...catalogue,
      spreads: [{ ...catalogue.spreads[0], mode: "financial" }, ...catalogue.spreads.slice(1)],
    }),
    ["financial"],
  );
  assert.deepEqual(summarizeStoredModes(null), []);
});

test("the removal body carries the revision the catalogue read held", () => {
  const catalogue = parsedCatalogue();
  assert.deepEqual(buildSummarizeRemovalBody(["financial", "calendar"], catalogue), {
    contract_version: SUMMARIZE_CONTRACT,
    modes: ["calendar", "financial"],
    expected_revision: 7,
  });
  // An unnamed removal would have to mean "every mode", which the page never says: the client refuses
  // it before the request exists, exactly as the route does.
  assert.throws(() => buildSummarizeRemovalBody([], catalogue), /SUMMARIZE_REMOVAL_MODES_REQUIRED/);
  assert.deepEqual(buildSummarizeRemovalBody(["calendar", "weekly"], catalogue).modes, ["calendar"]);
  // A register that stated no revision sends none, so the store's guard stays optional rather than
  // comparing against a number the dialog invented.
  assert.equal(
    buildSummarizeRemovalBody(["calendar"], {
      ...catalogue,
      project: { ...catalogue.project, recordRevision: null },
    }).expected_revision,
    null,
  );
});

test("the removal is the catalogue route with /spreads on it, DELETEd", async () => {
  const catalogue = parsedCatalogue();
  const body = buildSummarizeRemovalBody(["calendar"], catalogue);
  const removed = fakeTransport([{ ok: true, data: removalAnswer }]);
  const removal = await removeSummarizeSpreads(removed.transport, context, body);
  assert.deepEqual(removed.calls, [
    `DELETE /api/projects/${context.project_id}/p6/summarize/spreads ${JSON.stringify(body)}`,
  ]);
  assert.equal(removal.projectId, "P-1");
  assert.deepEqual(removal.modesRemoved, ["calendar"]);
  assert.equal(removal.rowsRemoved, 4);
  assert.deepEqual(removal.rowsPerMode, { calendar: 4 });
  assert.deepEqual(removal.standingPerMode, { financial: 2 });
  assert.equal(removal.recordRevision, 7);

  const denied = fakeTransport([
    { ok: false, error: { code: "PRIVILEGE_DENIED", retryable: false, message_key: "error.privilege.denied", available_actions: [] } },
  ]);
  await assert.rejects(() => removeSummarizeSpreads(denied.transport, context, body), /PRIVILEGE_DENIED/);
  const stale = fakeTransport([
    { ok: false, error: { code: "SUMMARIZE_REVISION_CONFLICT", retryable: false, message_key: "error.revision.conflict", available_actions: [] } },
  ]);
  await assert.rejects(() => removeSummarizeSpreads(stale.transport, context, body), /SUMMARIZE_REVISION_CONFLICT/);

  // An answer that is not a removal receipt is refused, not read as one: a run's numbers would otherwise
  // be reported under the removal's own line.
  const wrongKind = fakeTransport([{ ok: true, data: { ...removalAnswer, kind: SUMMARIZE_RESULT_KIND } }]);
  await assert.rejects(() => removeSummarizeSpreads(wrongKind.transport, context, body), /SUMMARIZE_CONTRACT_MISMATCH/);
  assert.throws(() => parseSummarizeRemovalResult({ ...removalAnswer, contract_version: "p6-summarize.v2" }), /SUMMARIZE_CONTRACT_MISMATCH/);

  // A transport without DELETE cannot perform the manual step, and must not answer it with a POST that
  // would roll values instead of removing rows.
  const postOnly = {
    get: async () => ({ ok: true, data: removalAnswer }),
    post: async () => ({ ok: true, data: runAnswer }),
  } as unknown as ApiTransport;
  await assert.rejects(() => removeSummarizeSpreads(postOnly, context, body), /SUMMARIZE_TRANSPORT_DELETE_UNAVAILABLE/);
});

test("a fresh read clears the last removal, and the state carries it until then", () => {
  const base = defaultSummarizeState();
  assert.equal(base.removal, null);
  assert.equal(base.removalError, null);
  const carried = {
    ...base,
    catalogue: parsedCatalogue(),
    loaded: true,
    removal: parseSummarizeRemovalResult(removalAnswer),
  };
  assert.equal(carried.removal?.rowsRemoved, 4);
  const reread = summarizeReadResult(carried, "open_projects", { ok: true, catalogue: parsedCatalogue() });
  assert.equal(reread.removal, null, "a receipt from an earlier visit is not this visit's answer");
  assert.equal(reread.removalError, null);
});

test("the spreads table carries the manual removal the page asks for", () => {
  const catalogue = parsedCatalogue();
  const opened = summarizeDialogMarkup(
    dialogOptions({ summarize: { ...defaultSummarizeState(), catalogue, loaded: true } }),
  );
  assert.match(opened, /data-summarize-removal-modes/);
  assert.match(opened, /<input type="checkbox" name="summarizeRemoveMode" value="calendar"/);
  assert.match(opened, /<input type="checkbox" name="summarizeRemoveMode" value="financial"/);
  assert.match(opened, /name="summarizeAction" value="remove" data-summarize-remove>/);
  assert.match(
    printed(opened, "data-summarize-removal-rule"),
    /Clearing a box on the Options tab does not delete the rows it already wrote/,
  );

  // Nothing stored, nothing offered: a box for an empty mode would only be able to report zero.
  const empty = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue: { ...catalogue, spreads: [] }, loaded: true },
    }),
  );
  assert.match(empty, /data-summarize-removal-none/);
  assert.doesNotMatch(empty, /data-summarize-remove"/);
  assert.doesNotMatch(empty, /name="summarizeRemoveMode"/);

  // The receipt prints the register's counts, including the modes it left standing.
  const receipt = summarizeDialogMarkup(
    dialogOptions({
      summarize: {
        ...defaultSummarizeState(),
        catalogue,
        loaded: true,
        removal: parseSummarizeRemovalResult(removalAnswer),
      },
    }),
  );
  assert.equal(
    printed(receipt, "data-summarize-removal-result"),
    "Removed 4 row(s) — By calendar: 4. Standing after the removal: By financial period: 2.",
  );

  const fa = summarizeDialogMarkup(
    dialogOptions({
      locale: "fa",
      summarize: {
        ...defaultSummarizeState(),
        catalogue,
        loaded: true,
        removal: parseSummarizeRemovalResult(removalAnswer),
      },
    }),
  );
  assert.match(printed(fa, "data-summarize-removal-result"), /^4 ردیف حذف شد — بر اساس تقویم: 4/);
  assert.match(printed(fa, "data-summarize-removal-rule"), /باب ۱۱، ص ۱۰/);
  assert.match(fa, /حذف spreadهای انتخاب‌شده/);

  // A refused removal states the server's code and keeps the rows on screen: it deleted nothing.
  const refused = summarizeDialogMarkup(
    dialogOptions({
      summarize: { ...defaultSummarizeState(), catalogue, loaded: true, removalError: "PRIVILEGE_DENIED" },
    }),
  );
  assert.equal(printed(refused, "data-summarize-removal-error"), "PRIVILEGE_DENIED");
  assert.match(refused, /data-summarize-spread-table/);

  // While the host is working, the boxes and the button are disabled rather than clickable twice.
  const busy = summarizeDialogMarkup(
    dialogOptions({ summarize: { ...defaultSummarizeState(), catalogue, loaded: true, busy: true } }),
  );
  assert.match(busy, /data-summarize-remove-mode="calendar" disabled/);
  assert.match(busy, /data-summarize-remove disabled>/);
});

