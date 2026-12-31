import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiTransport, ProjectContext } from "./client.js";
import {
  buildSettingsBody,
  defaultLevelResourcesDraft,
  defaultLevelResourcesState,
  levelingDraftIssues,
  levelingLogDocumentResult,
  levelingLogExchangeText,
  levelingLogExportResult,
  levelingLogHistoryResult,
  levelingLogListPath,
  levelingLogRoutes,
  levelingLogVerdictFilter,
  levelingOptionsPatch,
  loadLevelingLogByRun,
  loadLevelingLogDocument,
  loadLevelingLogExchange,
  loadLevelingLogHistory,
  parseLevelingLogDocument,
  parseLevelingLogExchange,
  parseLevelingLogList,
  parseLevelResourcesCatalogue,
  priorityRowAdd,
  priorityRowMove,
  priorityRowRemove,
  readLevelResourcesForm,
  type LevelResourcesCatalogue,
} from "./workspace-level-resources.js";

const VERSION = "p6-level-resources.v1";

const catalogueAnswer = {
  contract_version: VERSION,
  kind: "level_resources_catalogue",
  scope: { tenant_id: "t1", project_id: "p1", project_revision: 2 },
  record_revision: 1,
  project_leveling_priority: 10,
  options: {
    external_project_priority_limit: 0,
    preserve_scheduled_early_and_late_dates: true,
    level_all_resources: true,
    resource_list: ["R-1"],
    priority_list: [
      { field_name: "total_float", sort_order: "DESCENDING" },
      { field_name: "remaining_duration", sort_order: "ASCENDING" },
    ],
    min_float_to_preserve: 0,
    over_allocation_percentage: 100,
    level_within_float: false,
  },
  options_source: "stored",
  stored_priority_list: [
    { field_name: "total_float", sort_order: "DESCENDING", engine_applied: true },
    { field_name: "remaining_duration", sort_order: "ASCENDING", engine_applied: false },
  ],
  resources: [
    {
      resource_id: "R-1",
      name: "Crew A",
      resource_type: "labor",
      parent_resource_id: null,
      is_active: true,
    },
  ],
  leveling_priorities: [
    { help_name: "Activity ID", option_value: "activity_id", engine_applied: true },
    { help_name: "Total Float", option_value: "total_float", engine_applied: true },
    { help_name: "Remaining Duration", option_value: "remaining_duration", engine_applied: false },
  ],
  sort_orders: ["ascending", "descending"],
  leveling_log_base_path: "/api/projects/p1/p6/leveling-log",
};

function parsedCatalogue(): LevelResourcesCatalogue {
  return parseLevelResourcesCatalogue(catalogueAnswer);
}

test("the catalogue parses contract-checked and keeps the engine_applied split", () => {
  const catalogue = parsedCatalogue();
  assert.equal(catalogue.recordRevision, 1);
  assert.equal(catalogue.optionsSource, "stored");
  assert.equal(catalogue.options.levelAllResources, true);
  assert.deepEqual(catalogue.options.resourceList, ["R-1"]);
  assert.deepEqual(
    catalogue.options.priorityList,
    [
      { fieldName: "total_float", sortOrder: "DESCENDING" },
      { fieldName: "remaining_duration", sortOrder: "ASCENDING" },
    ],
  );
  assert.equal(catalogue.resources.length, 1);
  assert.equal(catalogue.resources[0].resourceId, "R-1");
  assert.equal(catalogue.levelingPriorities.length, 3);
  assert.deepEqual(
    catalogue.levelingPriorities.filter((row) => row.engineApplied).map((row) => row.optionValue),
    ["activity_id", "total_float"],
  );

  assert.throws(() => parseLevelResourcesCatalogue({ ...catalogueAnswer, contract_version: "other.v1" }), /CONTRACT_MISMATCH/);
  assert.throws(() => parseLevelResourcesCatalogue({ ...catalogueAnswer, kind: "something_else" }), /CONTRACT_MISMATCH/);
  assert.throws(() => parseLevelResourcesCatalogue(null), /CONTRACT_MISMATCH/);
});

test("the draft opens from the catalogue's stored options, defaults otherwise", () => {
  const stored = defaultLevelResourcesDraft(parsedCatalogue());
  assert.equal(stored.levelAllResources, true);
  assert.equal(stored.preserveScheduledEarlyAndLateDates, true);
  assert.deepEqual(stored.resourceIds, ["R-1"]);
  assert.equal(stored.priorityRows[0].fieldName, "total_float");
  assert.equal(stored.priorityRows[0].sortOrder, "DESCENDING");
  assert.equal(stored.minFloatToPreserve, "0");
  assert.equal(stored.overAllocationPercentage, "100");

  const defaults = defaultLevelResourcesDraft(null);
  assert.equal(defaults.levelAllResources, false);
  assert.deepEqual(defaults.resourceIds, []);
  assert.deepEqual(defaults.priorityRows, []);
  assert.equal(defaults.externalProjectPriorityLimit, "0");
});

test("the form read keeps server-shaped priority rows and reads the dialog fields", () => {
  const previous = defaultLevelResourcesDraft(parsedCatalogue());
  const draft = readLevelResourcesForm(
    {
      get: (name: string) =>
        ({ lrLevelAll: "on", lrPreserveDates: "on", lrMinFloat: "2", lrOverAllocation: "90" }[name] ?? null),
      getAll: (name: string) => (name === "lrResource" ? ["R-1", "R-2"] : []),
    },
    previous,
  );
  assert.equal(draft.levelAllResources, true);
  assert.equal(draft.levelWithinFloat, false);
  assert.equal(draft.minFloatToPreserve, "2");
  assert.equal(draft.overAllocationPercentage, "90");
  assert.deepEqual(draft.resourceIds, ["R-1", "R-2"]);
  // The rows are state the dialog editor owns, not form fields.
  assert.deepEqual(draft.priorityRows, previous.priorityRows);
});

test("the draft validator states the reasons Run refuses a write", () => {
  const catalogue = parsedCatalogue();
  const draft = defaultLevelResourcesDraft(catalogue);
  // remaining_duration is stored but the engine cannot apply it; a stale
  // draft carrying that row must be refused with a reason, not run.
  assert.deepEqual(levelingDraftIssues(draft, catalogue), ["LR_PRIORITY_FIELD_NOT_APPLIED"]);

  const clean = { ...draft, priorityRows: [{ fieldName: "total_float", sortOrder: "DESCENDING" as const }] };
  assert.deepEqual(levelingDraftIssues(clean, catalogue), []);

  assert.ok(levelingDraftIssues({ ...clean, overAllocationPercentage: "150" }, catalogue).includes("LR_OVERALLOCATION_RANGE"));
  assert.ok(levelingDraftIssues({ ...clean, minFloatToPreserve: "-1" }, catalogue).includes("LR_MIN_FLOAT_INVALID"));
  assert.ok(levelingDraftIssues({ ...clean, minFloatToPreserve: "10.5" }, catalogue).includes("LR_MIN_FLOAT_INVALID"));
  assert.ok(levelingDraftIssues({ ...clean, externalProjectPriorityLimit: "3.5" }, catalogue).includes("LR_EXTERNAL_LIMIT_RANGE"));
});

test("the patch carries exactly the eight dialog controls and no more", () => {
  const draft = {
    levelAllResources: true,
    levelWithinFloat: true,
    preserveScheduledEarlyAndLateDates: false,
    minFloatToPreserve: "5",
    overAllocationPercentage: "",
    externalProjectPriorityLimit: "20",
    resourceIds: ["R-9"],
    priorityRows: [{ fieldName: "activity_priority", sortOrder: "ASCENDING" as const }],
  };
  assert.deepEqual(levelingOptionsPatch(draft), {
    level_all_resources: true,
    level_within_float: true,
    preserve_scheduled_early_and_late_dates: false,
    min_float_to_preserve: 5,
    external_project_priority_limit: 20,
    resource_list: ["R-9"],
    priority_list: [{ field_name: "activity_priority", sort_order: "ASCENDING" }],
  });
});

test("a blank numeric control keeps the stored value instead of writing null", () => {
  // The settings CAS rejects an explicit null where the engine wants a number,
  // so a blank field omits its key and the merge preserves the stored option.
  const draft = {
    levelAllResources: false,
    levelWithinFloat: false,
    preserveScheduledEarlyAndLateDates: false,
    minFloatToPreserve: "",
    overAllocationPercentage: "",
    externalProjectPriorityLimit: "",
    resourceIds: [],
    priorityRows: [],
  };
  const patch = levelingOptionsPatch(draft);
  assert.ok(!("min_float_to_preserve" in patch), "blank min float must omit the key");
  assert.ok(!("over_allocation_percentage" in patch), "blank over-allocation must omit the key");
  assert.ok(!("external_project_priority_limit" in patch), "blank external limit must omit the key");
  assert.deepEqual(patch.resource_list, null);
  assert.deepEqual(patch.priority_list, null);
});

test("Run's settings body merges onto the stored record and preserves CAS revision", () => {
  const saved = {
    contract_version: "p6-project-schedule-settings-api.v1" as const,
    kind: "project_schedule_settings" as const,
    scope: { tenant_id: "t1", project_id: "p1", project_revision: 2 },
    record_revision: 3,
    mode: "DATE_BASED" as const,
    project_calendar: { calendar_id: "CAL-1", calendar_version: "1", kind: "working-day", system: "gregorian" as const },
    project_start: "2026-10-20",
    project_finish: null,
    schedule_options: { data_date: "2026-10-20", constraints_enabled: true },
    project_leveling_priority: 42,
    link_planned_and_at_completion: true,
  };
  const draft = defaultLevelResourcesDraft(null);
  draft.levelAllResources = true;
  const body = buildSettingsBody(saved, draft) as Record<string, unknown> & {
    schedule_options: Record<string, unknown>;
  };
  assert.equal(body.expected_record_revision, 3);
  // RES-007 D6: the leveling window owns the leveling slice, not the Calculations-tab
  // mirror, so it sends no link key at all and the route keeps the stored mark (true here).
  assert.equal(Object.hasOwn(body, "link_planned_and_at_completion"), false);
  assert.equal(body.mode, "DATE_BASED");
  assert.equal(body.project_calendar_id, "CAL-1");
  assert.equal(body.project_calendar_system, "gregorian");
  assert.equal(body.project_leveling_priority, 42);
  // Unrelated stored options survive the merge untouched.
  assert.equal(body.schedule_options.data_date, "2026-10-20");
  assert.equal(body.schedule_options.constraints_enabled, true);
  assert.equal(body.schedule_options.level_all_resources, true);
  assert.deepEqual(Object.keys(body).sort(), [
    "contract_version",
    "expected_record_revision",
    "mode",
    "project_calendar_id",
    "project_calendar_system",
    "project_calendar_version",
    "project_finish",
    "project_leveling_priority",
    "project_start",
    "schedule_options",
  ]);
});

test("the leveling-log document parses into the rows the dialog shows", () => {
  const document = parseLevelingLogDocument({
    contract_version: "p6-leveling-log.v1",
    kind: "leveling_log_document",
    log: {
      verdict: "feasible",
      run: { calculation_run_identity: "abc123" },
      moves: [
        {
          activity_id: "B-1",
          direction: "forward",
          new_start: "2026-10-21",
          shift_working_days: 1,
          advanced_days: null,
        },
      ],
      conflicts: [
        { resource_id: "R-1", period: "2026-10-20", demand: 16, base_capacity: 8 },
      ],
      deferred: [],
    },
  });
  assert.equal(document.runIdentity, "abc123");
  assert.equal(document.verdict, "feasible");
  assert.equal(document.moves.length, 1);
  assert.equal(document.moves[0].activityId, "B-1");
  assert.equal(document.moves[0].newStart, "2026-10-21");
  assert.equal(document.conflicts.length, 1);
  assert.equal(document.conflicts[0].resourceId, "R-1");
  assert.equal(document.deferredCount, 0);

  assert.throws(() => parseLevelingLogDocument({ contract_version: "p6-leveling-log.v1" }), /CONTRACT_MISMATCH/);
});

test("priority row edits are pure and bounded", () => {
  const rows = [
    { fieldName: "total_float", sortOrder: "DESCENDING" as const },
    { fieldName: "activity_id", sortOrder: "ASCENDING" as const },
  ];
  assert.deepEqual(priorityRowAdd(rows, "free_float", "DESCENDING"), [
    ...rows,
    { fieldName: "free_float", sortOrder: "DESCENDING" },
  ]);
  assert.deepEqual(priorityRowAdd(rows, "", "ASCENDING"), rows);
  assert.deepEqual(priorityRowRemove(rows, 0), [{ fieldName: "activity_id", sortOrder: "ASCENDING" }]);
  assert.deepEqual(priorityRowRemove(rows, 7), rows);
  const moved = priorityRowMove(rows, 1, "up");
  assert.deepEqual(moved, [
    { fieldName: "activity_id", sortOrder: "ASCENDING" },
    { fieldName: "total_float", sortOrder: "DESCENDING" },
  ]);
  assert.deepEqual(priorityRowMove(rows, 0, "up"), rows);
  assert.deepEqual(priorityRowMove(rows, 1, "down"), rows);
});

// ---------------------------------------------------------------------------
// SCH-005 divergence D3: the leveling log's list, single-document and export callers.
//
// The five routes are spelled in src/construction_pm/http/leveling_log_routes.py:7-11 and the row
// shape is LevelingLog.as_entry (src/construction_pm/leveling_log.py:733-748); the answers below are
// those shapes, so a contract change on either side shows up here instead of turning the panel into
// an empty table.
// ---------------------------------------------------------------------------

const LOG_BASE = "/api/projects/p1/p6/leveling-log";

const listAnswer = {
  contract_version: "p6-leveling-log.v1",
  kind: "leveling_log_list",
  verdicts: ["feasible", "over-allocated", "no-capacity-data"],
  limit_max: 200,
  logs: [
    {
      log_id: "ll-2",
      snapshot_id: "snap-9",
      calculation_run_identity: "run-b",
      project_revision: 5,
      logged_at: "2026-12-31T10:00:00+00:00",
      verdict: "over-allocated",
      conflict_count: 2,
      moved_activity_count: 4,
      deferred_activity_count: 1,
      level_all_resources: true,
      level_within_float: false,
    },
    {
      log_id: "ll-1",
      snapshot_id: "snap-8",
      calculation_run_identity: "run-a",
      project_revision: 4,
      logged_at: "2026-12-30T09:00:00+00:00",
      verdict: "feasible",
      conflict_count: 0,
      moved_activity_count: 2,
      deferred_activity_count: 0,
      level_all_resources: false,
      level_within_float: true,
    },
  ],
};

const exchangeAnswer = {
  format: "cubi-leveling-log.v1",
  contract_version: "p6-leveling-log.v1",
  kind: "leveling_log_exchange",
  content_sha256: "3f7a9c1e2b4d5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8",
  log: {
    verdict: "over-allocated",
    run: { calculation_run_identity: "run-b" },
    moves: [
      { activity_id: "B-1", direction: "later", new_start: "2026-10-22", shift_working_days: 1, advanced_days: 3 },
      { activity_id: "B-2", direction: "earlier", new_start: null, shift_working_days: null, advanced_days: null },
    ],
    conflicts: [{ resource_id: "R-1", period: "2026-10", demand: 16, base_capacity: 8 }],
    deferred: [{ activity_id: "B-3", reason: "no-float" }],
  },
};

function recordingTransport(respond: (path: string) => unknown): { calls: string[]; transport: ApiTransport } {
  const calls: string[] = [];
  const transport = {
    get: async (path: string) => {
      calls.push(path);
      const data = respond(path);
      return { ok: true, data } as never;
    },
  } as unknown as ApiTransport;
  return { calls, transport };
}

const CONTEXT = { project_id: "p1" } as ProjectContext;

test("the register's five routes are read off the base the catalogue published", () => {
  const routes = levelingLogRoutes(LOG_BASE);
  assert.equal(routes.list, LOG_BASE);
  assert.equal(routes.catalogue, `${LOG_BASE}/catalogue`);
  assert.equal(routes.byRun("run-b"), `${LOG_BASE}/by-run/run-b`);
  assert.equal(routes.document("ll-2"), `${LOG_BASE}/ll-2`);
  assert.equal(routes.export("ll-2"), `${LOG_BASE}/ll-2/export`);
  // An identity is a path segment, so a value carrying one cannot address a second resource.
  assert.equal(routes.document("ll/../../other"), `${LOG_BASE}/ll%2F..%2F..%2Fother`);
  assert.throws(() => routes.byRun("   "), /LEVELING_LOG_RUN_ID/);
  assert.throws(() => routes.document(""), /LEVELING_LOG_ID/);
});

test("an unpublished or foreign register base is refused rather than fetched", () => {
  // The old caller assembled the namespace from the project id in scope, so it kept fetching a path
  // the composition never published. Absence now reaches the operator as a stated reason instead.
  assert.throws(() => levelingLogRoutes(null), /LEVELING_LOG_BASE_PATH_UNPUBLISHED/);
  assert.throws(() => levelingLogRoutes(""), /LEVELING_LOG_BASE_PATH_UNPUBLISHED/);
  assert.throws(
    () => levelingLogRoutes("/api/projects/p1/p6/level-resources"),
    /LEVELING_LOG_BASE_PATH_UNPUBLISHED/,
  );
  // The parse is the other half of the same rule: a missing or foreign answer is no base.
  assert.equal(
    parseLevelResourcesCatalogue({ ...catalogueAnswer, leveling_log_base_path: undefined })
      .levelingLogBasePath,
    null,
  );
  assert.equal(
    parseLevelResourcesCatalogue({ ...catalogueAnswer, leveling_log_base_path: "/api/projects/p1/p6/other" })
      .levelingLogBasePath,
    null,
  );
  assert.equal(
    parseLevelResourcesCatalogue({ ...catalogueAnswer, leveling_log_base_path: `${LOG_BASE}/` })
      .levelingLogBasePath,
    LOG_BASE,
  );
});

test("the list query carries only what the operator chose", () => {
  assert.equal(levelingLogListPath(LOG_BASE), LOG_BASE);
  assert.equal(levelingLogListPath(LOG_BASE, { verdict: "" }), LOG_BASE);
  assert.equal(levelingLogListPath(LOG_BASE, { verdict: null, limit: null }), LOG_BASE);
  assert.equal(levelingLogListPath(LOG_BASE, { verdict: "over-allocated" }), `${LOG_BASE}?verdict=over-allocated`);
  assert.equal(levelingLogListPath(LOG_BASE, { limit: 20 }), `${LOG_BASE}?limit=20`);
  assert.equal(
    levelingLogListPath(LOG_BASE, { limit: 20, verdict: "feasible" }),
    `${LOG_BASE}?verdict=feasible&limit=20`,
  );
  // A limit outside the route's range is refused here instead of being quietly clamped, because the
  // panel would then claim "the newest N" for a number nobody asked for.
  assert.throws(() => levelingLogListPath(LOG_BASE, { limit: 0 }), /LEVELING_LOG_LIMIT/);
  assert.throws(() => levelingLogListPath(LOG_BASE, { limit: 2.5 }), /LEVELING_LOG_LIMIT/);
});

test("the verdict filter is the register's vocabulary, not a typed guess", () => {
  const history = parseLevelingLogList(listAnswer);
  assert.deepEqual(levelingLogVerdictFilter("", history), { verdict: null });
  assert.deepEqual(levelingLogVerdictFilter("feasible", history), { verdict: "feasible" });
  assert.deepEqual(levelingLogVerdictFilter("  over-allocated ", history), { verdict: "over-allocated" });
  assert.deepEqual(levelingLogVerdictFilter("impossible", history), { error: "LEVELING_LOG_VERDICT_FILTER" });
  // Before any read the dialog has no vocabulary to check against, so it asks the server unfiltered
  // rather than inventing one.
  assert.deepEqual(levelingLogVerdictFilter("feasible", null), { verdict: "feasible" });
});

test("the list keeps the register's order and answers, and refuses another contract", () => {
  const history = parseLevelingLogList(listAnswer);
  assert.deepEqual(history.verdicts, ["feasible", "over-allocated", "no-capacity-data"]);
  assert.equal(history.limitMax, 200);
  assert.deepEqual(
    history.rows.map((row) => [row.logId, row.verdict, row.movedActivityCount, row.conflictCount, row.deferredActivityCount]),
    [
      ["ll-2", "over-allocated", 4, 2, 1],
      ["ll-1", "feasible", 2, 0, 0],
    ],
  );
  assert.equal(history.rows[0].runIdentity, "run-b");
  assert.equal(history.rows[0].snapshotId, "snap-9");
  assert.equal(history.rows[0].projectRevision, 5);
  assert.equal(history.rows[0].loggedAt, "2026-12-31T10:00:00+00:00");
  assert.equal(history.rows[0].levelAllResources, true);
  assert.equal(history.rows[1].levelWithinFloat, true);

  assert.throws(() => parseLevelingLogList({ kind: "leveling_log_list" }), /LEVELING_LOG_CONTRACT_MISMATCH/);
  assert.throws(
    () => parseLevelingLogList({ ...listAnswer, kind: "leveling_log_document" }),
    /LEVELING_LOG_CONTRACT_MISMATCH/,
  );
});

test("a row the register cannot name is skipped, and an absent count stays absent", () => {
  const history = parseLevelingLogList({
    ...listAnswer,
    logs: [
      { ...listAnswer.logs[0], log_id: "   " },
      { log_id: null, verdict: "feasible" },
      "not-a-row",
      // A row whose counts the answer left out: zero would be a claim about the run.
      { log_id: "ll-3", verdict: null },
    ],
  });
  assert.deepEqual(history.rows.map((row) => row.logId), ["ll-3"]);
  assert.equal(history.rows[0].conflictCount, null);
  assert.equal(history.rows[0].movedActivityCount, null);
  assert.equal(history.rows[0].verdict, null);
  assert.equal(history.rows[0].levelAllResources, false);
});

test("the export answer keeps the hash the register computed, or there is no export", () => {
  const exchange = parseLevelingLogExchange(exchangeAnswer);
  assert.equal(exchange.format, "cubi-leveling-log.v1");
  assert.equal(exchange.contentSha256, exchangeAnswer.content_sha256);
  assert.equal(exchange.document.moves.length, 2);
  assert.equal(exchange.document.deferredCount, 1);

  assert.throws(() => parseLevelingLogExchange({ ...exchangeAnswer, content_sha256: "" }), /LEVELING_LOG_EXPORT_UNHASHED/);
  assert.throws(() => parseLevelingLogExchange({ ...exchangeAnswer, content_sha256: "nothex" }), /LEVELING_LOG_EXPORT_UNHASHED/);
  assert.throws(() => parseLevelingLogExchange({ ...exchangeAnswer, kind: "leveling_log_list" }), /CONTRACT_MISMATCH/);
});

test("the exported text states the hash and agrees with the rows the panel shows", () => {
  const text = levelingLogExchangeText(parseLevelingLogExchange(exchangeAnswer), "ll-2");
  const lines = text.split("\n");
  assert.equal(lines[0], "Leveling log ll-2 - format cubi-leveling-log.v1");
  assert.match(lines[1], /content SHA-256 3f7a9c1e2b4d5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8/);
  // Counts are the document's own length, so the header cannot drift from the rows under it.
  assert.equal(lines[2], "Moves (2)");
  assert.equal(lines.filter((line) => line.startsWith("  B-")).length, 2);
  assert.match(lines[3], /^  B-1  later  new start 2026-10-22  shift 1  advanced 3$/);
  // A move with no recorded date prints a dash rather than an empty cell or a guessed zero.
  assert.match(lines[4], /^  B-2  earlier  new start -  shift -  advanced -$/);
  assert.equal(lines[5], "Conflicts (1)");
  assert.equal(lines[7], "Deferred activities: 1");
});

test("a register read replaces the rows it fetched and keeps what it could not read", () => {
  const opened = {
    ...defaultLevelResourcesState(),
    history: parseLevelingLogList(listAnswer),
    result: parseLevelingLogDocument({ ...exchangeAnswer }),
    viewingLogId: "ll-1",
    exportText: "old",
    exportError: "OLD",
  };

  const refreshed = levelingLogHistoryResult(opened, { ok: true, history: parseLevelingLogList(listAnswer) });
  assert.equal(refreshed.history?.rows.length, 2);
  assert.equal(refreshed.historyError, null);
  // A fresh list makes an old export text stale, so it goes; the opened document stays until another
  // read replaces it.
  assert.equal(refreshed.exportText, null);
  assert.equal(refreshed.result, opened.result);
  assert.equal(refreshed.viewingLogId, "ll-1");

  const refused = levelingLogHistoryResult(opened, { ok: false, error: "LEVELING_LOG_VERDICT_FILTER" });
  assert.equal(refused.history, null, "a refused list left the earlier rows on the surface");
  assert.equal(refused.historyError, "LEVELING_LOG_VERDICT_FILTER");
  assert.equal(refused.busy, false);
  assert.notEqual(opened.history, refused.history, "the reducer mutated the state it was handed");
});

test("opening a stored document names it, and a refusal keeps the readable one", () => {
  const base = { ...defaultLevelResourcesState(), result: parseLevelingLogDocument(exchangeAnswer), viewingLogId: "ll-1" };
  const document = parseLevelingLogDocument({
    contract_version: "p6-leveling-log.v1",
    kind: "leveling_log_document",
    log: exchangeAnswer.log,
  });

  const opened = levelingLogDocumentResult(base, { ok: true, logId: "ll-2", document });
  assert.equal(opened.viewingLogId, "ll-2");
  assert.equal(opened.result, document);
  assert.equal(opened.runError, null);
  assert.equal(opened.exportText, null);

  const refused = levelingLogDocumentResult(base, { ok: false, error: "LEVELING_LOG_NOT_FOUND" });
  assert.equal(refused.historyError, "LEVELING_LOG_NOT_FOUND");
  assert.equal(refused.result, base.result, "a refused row wiped the document that was on screen");
  assert.equal(refused.viewingLogId, "ll-1");
});

test("an export read hands over text or the reason it did not", () => {
  const base = defaultLevelResourcesState();
  const ok = levelingLogExportResult(base, { ok: true, logId: "ll-2", text: "Leveling log ll-2" });
  assert.equal(ok.exportText, "Leveling log ll-2");
  assert.equal(ok.viewingLogId, "ll-2", "the panel shows one document and names another as exported");
  assert.equal(ok.exportError, null);

  const refused = levelingLogExportResult(ok, { ok: false, error: "LEVELING_LOG_EXPORT_UNHASHED" });
  assert.equal(refused.exportText, null, "a failed export left the earlier text claiming to be the file");
  assert.equal(refused.exportError, "LEVELING_LOG_EXPORT_UNHASHED");
});

test("the four reads go to the published routes and carry the server's own reason back", async () => {
  const byRun = recordingTransport(() => ({
    contract_version: "p6-leveling-log.v1",
    kind: "leveling_log_document",
    log: exchangeAnswer.log,
  }));
  const document = await loadLevelingLogByRun(byRun.transport, CONTEXT, LOG_BASE, "run-b");
  assert.deepEqual(byRun.calls, [`${LOG_BASE}/by-run/run-b`]);
  assert.equal(document.verdict, "over-allocated");

  const list = recordingTransport(() => listAnswer);
  const history = await loadLevelingLogHistory(list.transport, CONTEXT, LOG_BASE, { verdict: "feasible" });
  assert.deepEqual(list.calls, [`${LOG_BASE}?verdict=feasible`]);
  assert.equal(history.rows.length, 2);

  const row = recordingTransport(() => ({
    contract_version: "p6-leveling-log.v1",
    kind: "leveling_log_document",
    log: exchangeAnswer.log,
  }));
  await loadLevelingLogDocument(row.transport, CONTEXT, LOG_BASE, "ll-2");
  assert.deepEqual(row.calls, [`${LOG_BASE}/ll-2`]);

  const exported = recordingTransport(() => exchangeAnswer);
  const result = await loadLevelingLogExchange(exported.transport, CONTEXT, LOG_BASE, "ll-2");
  assert.deepEqual(exported.calls, [`${LOG_BASE}/ll-2/export`]);
  assert.equal(result.text.split("\n")[0], "Leveling log ll-2 - format cubi-leveling-log.v1");

  // A refusal is the route's code, not a swallowed exception: the panel has to name the cause.
  const denied = {
    get: async () => ({ ok: false, error: { code: "AUTHORIZATION_DENIED" } }) as never,
  } as unknown as ApiTransport;
  await assert.rejects(
    () => loadLevelingLogHistory(denied, CONTEXT, LOG_BASE, {}),
    /AUTHORIZATION_DENIED/,
  );
  // And an unpublished base never reaches the network at all.
  const never = recordingTransport(() => ({}));
  await assert.rejects(
    () => loadLevelingLogHistory(never.transport, CONTEXT, null, {}),
    /LEVELING_LOG_BASE_PATH_UNPUBLISHED/,
  );
  assert.deepEqual(never.calls, []);
});
