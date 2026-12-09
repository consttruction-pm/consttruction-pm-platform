import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

import {
  SUMMARIZE_CONTRACT,
  buildSummarizeRunBody,
  defaultSummarizeDraft,
  defaultSummarizeState,
  loadSummarizeCatalogue,
  parseSummarizeCatalogue,
  parseSummarizeRunResult,
  readSummarizeAction,
  readSummarizeForm,
  runSummarize,
  summarizeDraftIssues,
  summarizeLastRunOn,
  summarizeNodeRows,
  summarizeScopeOfCommand,
  type SummarizeCatalogue,
} from "./workspace-summarize.js";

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
      rollup: [storedRow],
    },
    { project_id: "P-2", name: "Depot Refit", error: "SUMMARIZE_REVISION_CONFLICT" },
  ],
  projects_run: 1,
  projects_failed: 1,
  rows_written: 3,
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
