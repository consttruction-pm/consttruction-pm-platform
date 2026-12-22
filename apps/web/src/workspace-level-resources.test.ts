import assert from "node:assert/strict";
import { test } from "node:test";

import {
  buildSettingsBody,
  defaultLevelResourcesDraft,
  levelingDraftIssues,
  levelingOptionsPatch,
  parseLevelingLogDocument,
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
