/**
 * CB-37 — a window the operator opens again must answer the read it just triggered.
 *
 * Help v26 documents each of these as a command that *opens* a dialog: Tools > Report
 * Wizard (engineering-v26 pages.txt:3873-3874, bound at :2191 `Alt-T,W`), Tools > Summarize
 * (:3729, :2179 `Alt-T,Z`) and Tools > Level Resources (:3705, :2176 `Alt-T,L`, and
 * `<Shift>+<F9>` at :2262 / user-guide-v26 pages.txt:2084). The Level Resources page
 * (printed pp.94-95, pages.txt:32892-32960) describes the controls as the operator's
 * *leveling preferences* and the log as what a run writes, and the Report Groups page
 * (printed p.127, pages.txt:34616) documents a rename as a double-click on a row of the
 * register. So the two halves of the rule this file locks are Help's own: the settings an
 * operator configures stay, and the outcome of one specific earlier action does not come
 * back through a reopened window as if it described the project now open. `Select Portfolio`,
 * `Publish Layouts`, `Report Groups` and `Report Batches` have no Help dialog page in this
 * corpus - they are CUBI enterprise surfaces - so those rows are accepted against the shipped
 * register contract and the dialog's own promise text, recorded as such.
 *
 * The shell used to patch only `{ busy: true, error: null }` over the state it already held on
 * every open, which cleared the error sentence and nothing else. That is the same defect CB-36
 * found in the code dictionaries (`dictionaryReadResult`, the precedent this family copies: the
 * in-flight patch keeps the listing visible, the read replaces the outcome when it lands) and it
 * is why each family now owns a named read-result rule instead of an inline literal in main.ts.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync, readdirSync } from "node:fs";

import {
  defaultReportWizardDraft,
  reportWizardReadResult,
  type ReportWizardCatalogue,
  type ReportWizardEntry,
  type ReportWizardState,
} from "./workspace-report-wizard.js";
import {
  defaultReportBatchesDraft,
  defaultReportGroupsDraft,
  reportBatchesReadResult,
  reportGroupsReadResult,
  REPORT_ORGANIZATION_DRAFT_FIELDS,
  type ReportBatchRecord,
  type ReportBatchRunResult,
  type ReportBatchesDialogState,
  type ReportGroupRecord,
  type ReportGroupsDialogState,
} from "./workspace-report-organizations.js";
// The register a batch draws its members from is the report register's own type.
import { type ReportDefinition } from "./workspace-reports.js";
// The mirror half of the rule is checked against the markup the dialogs actually render.
import {
  levelResourcesDialogMarkup,
  monitorThresholdsDialogMarkup,
  reportBatchesDialogMarkup,
  reportGroupsDialogMarkup,
  summarizeDialogMarkup,
  syncMonitorThresholdsWindow,
  type DialogOptions,
} from "./workspace-dialogs.js";
import {
  defaultLevelResourcesDraft,
  levelResourcesReadResult,
  type LevelResourcesCatalogue,
  type LevelResourcesDialogState,
  type LevelingLogDocument,
  type LevelingLogRow,
} from "./workspace-level-resources.js";
import {
  defaultMonitorThresholdsDraft,
  MONITOR_THRESHOLD_FORM_FIELDS,
  type MonitorThresholdsDraft,
} from "./workspace-monitor-thresholds.js";

import {
  defaultSummarizeDraft,
  summarizeReadResult,
  type SummarizeCatalogue,
  type SummarizeDialogState,
  type SummarizeRunResult,
} from "./workspace-summarize.js";
import {
  defaultPublishLayoutsDraft,
  publishLayoutsReadResult,
  type PublishLayoutsDialogState,
  type PublishLayoutRow,
} from "./workspace-publish-layouts.js";
import {
  ALL_PORTFOLIO_KEY,
  portfolioReadResult,
  type PortfolioSelection,
  type PortfolioSelectionDialogState,
} from "./workspace-portfolio.js";

// A Windows checkout with core.autocrlf stores these sources CRLF; the guard reads the same
// facts on both hosts by unifying endings first (the same reason the traceability tests do).
const text = (path: URL): string => readFileSync(path, "utf8").replace(/\r\n/g, "\n");
const main = text(new URL("main.ts", import.meta.url));
const shellSrc = text(new URL("workspace-desktop-shell.ts", import.meta.url));
const srcDir = new URL(".", import.meta.url);

/** Every dialog window whose state main.ts owns, the rule that answers a read for it, and the key the
 *  render-time options literal must carry it under. The last column is what CB-39's witness run 4 proved
 *  was missing: reading a register and storing its answer is not enough, because a renderer that is never
 *  handed the state paints its loading caption forever, and no unit test that feeds the markup by hand
 *  can see that. */
const FAMILIES: Array<{ family: string; stateVars: string[]; readResult: string; module: string; optionKeys: string[] }> = [
  { family: "report-wizard", stateVars: ["reportWizardState"], readResult: "reportWizardReadResult", module: "workspace-report-wizard.ts", optionKeys: ["reportWizard"] },
  { family: "publish-layouts (activity + tracking)", stateVars: ["publishActivityLayoutsState", "publishTrackingLayoutsState"], readResult: "publishLayoutsReadResult", module: "workspace-publish-layouts.ts", optionKeys: ["publishActivityLayouts", "publishTrackingLayouts"] },
  { family: "dict.resource-codes / dict.project-codes", stateVars: ["codeDictionaryStates"], readResult: "dictionaryReadResult", module: "workspace-code-dictionary.ts", optionKeys: ["codeDictionaries"] },
  { family: "report-groups", stateVars: ["reportGroupsState"], readResult: "reportGroupsReadResult", module: "workspace-report-organizations.ts", optionKeys: ["reportGroups"] },
  { family: "report-batches", stateVars: ["reportBatchesState"], readResult: "reportBatchesReadResult", module: "workspace-report-organizations.ts", optionKeys: ["reportBatches"] },
  { family: "level-resources", stateVars: ["levelResourcesState"], readResult: "levelResourcesReadResult", module: "workspace-level-resources.ts", optionKeys: ["levelResources"] },
  { family: "select-portfolio", stateVars: ["portfolioState"], readResult: "portfolioReadResult", module: "workspace-portfolio.ts", optionKeys: ["portfolio"] },
  { family: "summarize", stateVars: ["summarizeState"], readResult: "summarizeReadResult", module: "workspace-summarize.ts", optionKeys: ["summarize"] },
  // CB-39 layer 1: the window joins the register the same day its state variable appears in main.ts,
  // because the census above is what stops a new dialog from shipping an inline literal instead.
  { family: "monitor-thresholds", stateVars: ["monitorThresholdsState"], readResult: "monitorThresholdsReadResult", module: "workspace-monitor-thresholds.ts", optionKeys: ["monitorThresholds"] },
];

const passesState = (source: string, key: string): boolean =>
  new RegExp(`^\\s+${key}: `, "m").test(source);

test("CB-39 register: every family hands its state to the renderer, not only to a rule", () => {
  for (const { family, optionKeys } of FAMILIES) {
    for (const key of optionKeys) {
      // The options literal is written as `key: value,` on its own line inside the render call, so a key that
      // only appears in a type declaration or as a call-site argument cannot satisfy this.
      assert.ok(passesState(main, key), `${family}: main.ts never passes "${key}" into the dialog options - the window renders its loading state forever`);
      // The shell then re-derives the object the markup is built from (`key: state.key ?? ...`). That is the
      // half CB-39 run 5 found missing: main.ts handed the state over, the derivation dropped it, and
      // monitorThresholdsDialogMarkup() still saw null.
      assert.ok(new RegExp(`^\\s+${key}: state\\.[A-Za-z?]`, "m").test(shellSrc), `${family}: workspace-desktop-shell.ts never forwards "${key}" from its state into the dialog options`);
    }
  }
  // Vacuity control: the same predicate must refuse a key the tree does not pass, otherwise the loop above
  // would be satisfied by any source at all.
  assert.equal(passesState(main, "monitorThresholdsState"), false, "the predicate matches a state variable, not an options key");
  assert.equal(passesState("const a = {\n  reportWizard: f(),\n};", "reportWizard"), true, "the predicate does not fire on a real options line");
  assert.equal(passesState("const a = {\n  reportWizardX: f(),\n};", "reportWizard"), false, "the predicate is not discriminating");
});

test("CB-37 register: every dialog window main.ts owns names its read-result rule", () => {
  // The mechanical half: a ninth `let ...State ... = null` in main.ts, or a read-result rule
  // main.ts stops calling, fails here instead of shipping the question unanswered.
  const declared = [...main.matchAll(/^let (\w+State): \w+ \| null = null;$/gm)].map((match) => match[1]);
  // The shell's own application state is not a dialog and answers no read.
  const notADialog = ["currentWorkspaceState"];
  assert.deepEqual(
    declared.filter((name) => !notADialog.includes(name)).concat("codeDictionaryStates").sort(),
    FAMILIES.flatMap((entry) => entry.stateVars).sort(),
    "the dialog windows main.ts holds state for and the CB-37 register disagree",
  );

  const shipped = readdirSync(srcDir)
    .filter((file) => file.endsWith(".ts") && !file.endsWith(".test.ts"))
    .flatMap((file) => [...text(new URL(file, srcDir)).matchAll(/^export function (\w+ReadResult)\(/gm)].map((match) => match[1]));
  assert.deepEqual(
    [...new Set(shipped)].sort(),
    FAMILIES.map((entry) => entry.readResult).sort(),
    "a read-result rule exists that no family registers, or a registered rule is gone",
  );

  for (const { family, readResult, module } of FAMILIES) {
    const source = text(new URL(module, srcDir));
    assert.match(source, new RegExp(`^export function ${readResult}\\(`, "m"), `${family}: ${readResult} is not exported from ${module}`);
    assert.ok(main.includes(`  ${readResult},`), `${family}: main.ts does not import ${readResult}`);
    assert.ok(main.includes(`${readResult}(`), `${family}: main.ts never calls ${readResult} - the rule is dead code`);
  }
});

// --- fixtures shaped exactly as the declarations say -------------------------------------------

const WIZARD_CATALOGUE: ReportWizardCatalogue = { subjects: [], parameters: [] };
const WIZARD_ROW: ReportWizardEntry = {
  reportId: "r-1",
  name: "Activity List",
  subject: "activities",
  columns: ["name"],
  bindings: [],
  revision: 1,
};

/** A wizard abandoned on the last step, with a run preview and a half-built definition. */
const wizardVisit = (): ReportWizardState => ({
  step: "finish",
  draft: { ...defaultReportWizardDraft("p-old"), reportId: "r-half", name: "Half built", subject: "activities", columns: ["name"] },
  catalogue: WIZARD_CATALOGUE,
  reports: [WIZARD_ROW],
  preview: { kind: "run", reportId: "r-1", runId: "run-4", columns: ["name"], rows: [{ name: "Design" }], rowCount: 1, revision: 1 },
  busy: true,
  error: "REPORT_WIZARD_UNAVAILABLE",
});

const GROUP_ROWS: ReportGroupRecord[] = [
  { groupId: "g-1", name: "Monthly", parentId: null, position: 1, revision: 3 },
  { groupId: "g-2", name: "Weekly", parentId: "g-1", position: 2, revision: 1 },
];
const GROUP_ROWS_NEXT: ReportGroupRecord[] = [{ groupId: "g-9", name: "Executive", parentId: null, position: 1, revision: 7 }];

/** The outline after the operator double-clicked a row (Help p.127) and typed a name into it. */
const groupsVisit = (): ReportGroupsDialogState => ({
  groups: GROUP_ROWS,
  draft: { groupId: "g-2", name: "Wee", parentId: "g-1", position: 4, editing: "g-2" },
  busy: true,
  error: "REPORT_GROUPS_UNAVAILABLE",
  loaded: true,
});

const BATCH_ROWS: ReportBatchRecord[] = [{ batchId: "b-1", name: "Month-end", reportIds: ["r-1"], revision: 2 }];
const BATCH_ROWS_NEXT: ReportBatchRecord[] = [{ batchId: "b-2", name: "Weekly pack", reportIds: [], revision: 1 }];
const REPORT_ROWS: ReportDefinition[] = [
  { reportId: "r-1", name: "Activity List", description: "", subject: "activities", columns: ["name"], revision: 1 },
];
const LAST_RUN: ReportBatchRunResult = {
  batchId: "b-1",
  batchRevision: 2,
  results: [{ reportId: "r-1", status: "stored", runId: "run-77", rowCount: 12, errorCode: null }],
};

const batchesVisit = (): ReportBatchesDialogState => ({
  batches: BATCH_ROWS,
  reports: REPORT_ROWS,
  draft: { batchId: "b-1", name: "Month-end", reportIds: ["r-1"], editing: "b-1" },
  results: LAST_RUN,
  busy: true,
  error: "REPORT_BATCHES_UNAVAILABLE",
  loaded: true,
});

const LEVEL_CATALOGUE: LevelResourcesCatalogue = {
  contractVersion: "p6-level-resources.v1",
  kind: "level_resources_catalogue",
  recordRevision: 1,
  projectLevelingPriority: 10,
  options: {
    externalProjectPriorityLimit: 0,
    preserveScheduledEarlyAndLateDates: true,
    levelAllResources: true,
    resourceList: ["R-1"],
    priorityList: [{ fieldName: "total_float", sortOrder: "DESCENDING" }],
    minFloatToPreserve: 0,
    overAllocationPercentage: 100,
    levelWithinFloat: false,
  },
  optionsSource: "stored",
  storedPriorityList: [{ fieldName: "total_float", sortOrder: "DESCENDING", engineApplied: true }],
  resources: [{ resourceId: "R-1", name: "Crew A", resourceType: "resource", parentResourceId: null, isActive: true }],
  levelingPriorities: [{ helpName: "Activity ID", optionValue: "activity_id", engineApplied: false }],
  sortOrders: ["ASCENDING", "DESCENDING"],
  levelingLogBasePath: "/api/projects/p-1/p6/leveling-log",
};
const LEVEL_LOG: LevelingLogDocument = {
  runIdentity: "run-9",
  verdict: "COMPLETED",
  moves: [{ activityId: "A-1", direction: "later", newStart: "2026-03-02", shiftWorkingDays: 1, advancedDays: null }],
  conflicts: [{ resourceId: "R-1", period: "2026-03", demand: 12, baseCapacity: 8 }],
  deferredCount: 0,
};
const LEVELING_LOG_ROW: LevelingLogRow = {
  logId: "ll-1",
  runIdentity: "run-9",
  snapshotId: "snap-3",
  projectRevision: 4,
  loggedAt: "2026-12-31T10:00:00+00:00",
  verdict: "over-allocated",
  conflictCount: 1,
  movedActivityCount: 1,
  deferredActivityCount: 0,
  levelAllResources: true,
  levelWithinFloat: false,
};

const levelVisit = (): LevelResourcesDialogState => ({
  catalogue: LEVEL_CATALOGUE,
  // The operator's own settings, which Help documents and the shipped rule keeps.
  draft: { ...defaultLevelResourcesDraft(LEVEL_CATALOGUE), minFloatToPreserve: "7" },
  busy: true,
  error: "LEVEL_RESOURCES_UNAVAILABLE",
  loaded: true,
  result: LEVEL_LOG,
  runError: "PROJECT_SCHEDULE_SETTINGS_NOT_FOUND",
  // SCH-005: the browsed register belongs to the project the previous read was for, so a reopen has
  // to drop the rows, the opened document's id, and the export text along with the run's log.
  history: { verdicts: ["feasible", "over-allocated"], limitMax: 200, rows: [LEVELING_LOG_ROW] },
  historyError: "LEVELING_LOG_NOT_FOUND",
  viewingLogId: "ll-1",
  exportText: "Leveling log ll-1 - format cubi-leveling-log.v1",
  exportError: "LEVELING_LOG_EXPORT_UNHASHED",
});

const SUMMARIZE_CATALOGUE: SummarizeCatalogue = {
  contractVersion: "p6-summarize.v1",
  kind: "summarize_catalogue",
  scopeProjectId: "p-1",
  scopes: ["open_projects", "all_projects"],
  storeAvailable: true,
  project: { projectId: "p-1", summarizeToWbsLevel: 2, lastSummarizedOn: "2026-12-01", recordRevision: 5 },
  wbs: [],
  rollup: [],
  projects: [],
  fields: [],
  unsupported: [],
  // TOOLS-005 made these three required on SummarizeCatalogue. The fixture is about the dialog's open
  // state and reads none of them, so it carries the empty answer a deployment with no stored periods
  // gives: no section, no spreads, nothing cut off.
  periods: null,
  spreads: [],
  spreadsTruncated: false,
  // TOOLS-005b did the same for the Project Baseline half (ch. 11 printed p. 11 of 31): an absent
  // block is a deployment that publishes no field, which the parser reports as null rather than as an
  // unassigned slot, and no stored rows means an empty list rather than a zeroed table.
  projectBaseline: null,
  baselineRollup: [],
};
const SUMMARIZE_RESULT: SummarizeRunResult = {
  contractVersion: "p6-summarize.v1",
  kind: "summarize_run",
  scope: "open_projects",
  summarizeToWbsLevel: 2,
  startingWbsId: null,
  projects: [],
  projectsRun: 3,
  projectsFailed: 0,
  rowsWritten: 18,
  // The run's baseline aggregates (TOOLS-005b), here as an answered-but-unselected field reports
  // them: the slot was read, no source was rolled, so nothing was written and no note was raised.
  baselineRowsWritten: 0,
  baselineRead: true,
  baselineSourceKinds: [],
  baselineNotes: [],
  errors: [],
};

const summarizeVisit = (): SummarizeDialogState => ({
  catalogue: SUMMARIZE_CATALOGUE,
  draft: { scope: "all_projects", summarizeToWbsLevel: "1", startingWbsId: "WBS.2" },
  busy: true,
  error: "SUMMARIZE_CATALOGUE_UNAVAILABLE",
  loaded: true,
  result: SUMMARIZE_RESULT,
  runError: "SUMMARIZE_PARTIAL_FAILURE",
  // The visit's manual removal travels with the run outcome: a dialog reopened after a removal that
  // belongs to an earlier visit must not show it as this one's answer.
  removal: null,
  removalError: null,
});

const LAYOUT_ROWS: PublishLayoutRow[] = [
  { id: "project", name: "Activity View", displayType: null, columns: [{ id: "name", label: "Name" }] },
  { id: "user:u1", name: "Short List", displayType: "Detail Layout", columns: [] },
];
const LAYOUT_ROWS_NEXT: PublishLayoutRow[] = [
  { id: "project", name: "Activity View", displayType: null, columns: [{ id: "name", label: "Name" }] },
];

const publishVisit = (): PublishLayoutsDialogState => ({
  kind: "activity",
  rows: LAYOUT_ROWS,
  // Picks the operator is working through, one of which the next read will not return.
  draft: { selected: ["project", "user:u1", "user:gone"], sort: "asc" },
  busy: true,
  error: "PUBLISH_LAYOUTS_UNAVAILABLE",
  written: [{ layoutId: "user:u1", layoutName: "Short List", fileName: "short-list.csv", byteSize: 4096, rowCount: 12, columnCount: 6 }],
});

const PORTFOLIO_ANSWER: PortfolioSelection = {
  contractVersion: "p6-portfolio-selection.v1",
  portfolios: [
    { key: "all", label: "All Projects", projectCount: 40, source: "system", projectIds: [] },
    { key: "open", label: "Open Projects", projectCount: 12, source: "user", projectIds: ["p-1"] },
  ],
  current: "open",
  persisted: true,
  currentProjectCount: 12,
  totalProjectCount: 40,
};

const portfolioVisit = (): PortfolioSelectionDialogState => ({
  selection: PORTFOLIO_ANSWER,
  draftKey: "all",
  busy: true,
  loaded: true,
  error: "PORTFOLIO_SELECTION_UNAVAILABLE",
});

// --- the rules themselves ----------------------------------------------------------------------

test("report-wizard: a read starts at the subject step and drops the previous run's preview", () => {
  const okOutcome = {
    ok: true,
    catalogue: WIZARD_CATALOGUE,
    reports: [WIZARD_ROW],
    seed: "p-new",
  } as const;
  const ok = reportWizardReadResult(wizardVisit(), okOutcome);
  assert.deepEqual(ok.reports, [WIZARD_ROW], "the register the read returned did not land");
  assert.notEqual(ok.reports, okOutcome.reports, "the state keeps the caller's array instead of its own copy");
  assert.equal(ok.step, "subject", "a wizard abandoned on step four reopened on step four");
  // `reportWizardDraftId` stamps `Date.now()`, so the generated id is compared by shape and the
  // rest of the draft by value; a raw deepEqual would straddle a millisecond boundary.
  const fresh = defaultReportWizardDraft("p-new");
  const unstamped = (draft: typeof fresh) => ({ ...draft, reportId: "" });
  assert.deepEqual(unstamped(ok.draft), unstamped(fresh), "the abandoned half-built definition survived the read");
  assert.match(ok.draft.reportId, /^wizard-pnew-[0-9a-z]+$/, "the fresh draft is not seeded with the project this read is for");
  assert.notEqual(ok.draft.reportId, wizardVisit().draft.reportId, "the reopened wizard keeps the abandoned definition's id");
  assert.equal(ok.preview, null, "the earlier visit's preview is still on screen");
  assert.equal(ok.catalogue, WIZARD_CATALOGUE);
  assert.equal(ok.error, null);
  assert.equal(ok.busy, false);

  // The CB-36-class half: a read that failed must not leave a previous visit's preview up.
  const failed = reportWizardReadResult(wizardVisit(), { ok: false, error: "NETWORK_TIMEOUT" });
  assert.equal(failed.preview, null, "the old run preview is still presented after a read that failed");
  assert.equal(failed.error, "NETWORK_TIMEOUT");
  assert.equal(failed.busy, false);
  assert.equal(failed.catalogue, null);
  assert.deepEqual(failed.reports, []);
});

test("report-groups: a read ends the inline rename, and a failed read keeps the outline", () => {
  const ok = reportGroupsReadResult(groupsVisit(), { ok: true, groups: GROUP_ROWS_NEXT });
  assert.deepEqual(ok.draft, defaultReportGroupsDraft(), "a half-typed rename aimed at a row this read does not return survived");
  assert.deepEqual(ok.groups, GROUP_ROWS_NEXT);
  assert.equal(ok.loaded, true);
  assert.equal(ok.error, null);
  assert.equal(ok.busy, false);

  const failed = reportGroupsReadResult(groupsVisit(), { ok: false, error: "REPORT_GROUPS_UNAVAILABLE" });
  assert.deepEqual(failed.draft, defaultReportGroupsDraft());
  assert.deepEqual(failed.groups, GROUP_ROWS, "a transport blip emptied a register the operator could already read");
  assert.equal(failed.loaded, false);
  assert.equal(failed.error, "REPORT_GROUPS_UNAVAILABLE");
});

test("report-batches: a read replaces the register and the last Run's per-member outcome", () => {
  const ok = reportBatchesReadResult(batchesVisit(), { ok: true, batches: BATCH_ROWS_NEXT, reports: REPORT_ROWS });
  assert.deepEqual(ok.draft, defaultReportBatchesDraft(), "the batch whose members were being rearranged survived the read");
  assert.equal(ok.results, null, "one Run's per-member outcome is presented as current after a read");
  assert.deepEqual(ok.batches, BATCH_ROWS_NEXT);
  assert.equal(ok.loaded, true);
  assert.equal(ok.error, null);

  const failed = reportBatchesReadResult(batchesVisit(), { ok: false, error: "BATCH_READ_FAILED" });
  assert.equal(failed.results, null);
  assert.deepEqual(failed.draft, defaultReportBatchesDraft());
  assert.deepEqual(failed.batches, BATCH_ROWS, "a failed read emptied the batch register");
  assert.deepEqual(failed.reports, REPORT_ROWS);
  assert.equal(failed.loaded, false);
  assert.equal(failed.error, "BATCH_READ_FAILED");
});

test("level-resources: a reopened dialog does not present the previous Level run's log", () => {
  const ok = levelResourcesReadResult(levelVisit(), { ok: true, catalogue: LEVEL_CATALOGUE });
  assert.equal(ok.result, null, "the leveling log one earlier run wrote is shown as the answer of this open");
  assert.equal(ok.runError, null, "the sentence one earlier run refused with survived the read");
  assert.equal(ok.history, null, "rows listed for the earlier project survived the reopen");
  assert.equal(ok.historyError, null, "the refusal of the earlier register read survived the reopen");
  assert.equal(ok.viewingLogId, null, "the panel still claimed a document opened from the earlier project");
  assert.equal(ok.exportText, null, "an export rendered for the earlier project survived the reopen");
  assert.equal(ok.exportError, null, "the refusal of the earlier export survived the reopen");
  // Help's leveling preferences stay: the shipped prefill rule keeps the loaded draft.
  assert.deepEqual(ok.draft, { ...defaultLevelResourcesDraft(LEVEL_CATALOGUE), minFloatToPreserve: "7" });
  assert.equal(ok.catalogue, LEVEL_CATALOGUE);
  assert.equal(ok.loaded, true);
  assert.equal(ok.error, null);
  assert.equal(ok.busy, false);

  const failed = levelResourcesReadResult(levelVisit(), { ok: false, error: "LEVEL_RESOURCES_UNAVAILABLE" });
  assert.equal(failed.result, null);
  assert.equal(failed.runError, null);
  assert.equal(failed.history, null, "a read that failed left the earlier project's rows on the surface");
  assert.equal(failed.viewingLogId, null, "a read that failed left the earlier document's id on the surface");
  assert.equal(failed.exportText, null, "a read that failed left the earlier export text on the surface");
  assert.equal(failed.catalogue, LEVEL_CATALOGUE, "a failed read dropped the catalogue the operator was looking at");
  assert.equal(failed.loaded, false);
  assert.equal(failed.error, "LEVEL_RESOURCES_UNAVAILABLE");

  // A first read has no loaded draft to keep, so it prefills from the register.
  const first = levelResourcesReadResult({ ...levelVisit(), loaded: false, result: null, runError: null }, { ok: true, catalogue: LEVEL_CATALOGUE });
  assert.deepEqual(first.draft, defaultLevelResourcesDraft(LEVEL_CATALOGUE));
});

// SCH-005 divergence D3, on the surface: the register's rows, the document one row opened, and the
// export one row handed on. The routes and the parsing are proven in workspace-level-resources.test.ts;
// what this file owns is that the controls exist, carry the row's own identity, and state a refusal
// beside the section it belongs to.
test("level-resources: the leveling log lists, opens and exports from its own rows", () => {
  const browsed: LevelResourcesDialogState = {
    ...levelVisit(),
    busy: false,
    error: null,
    history: {
      verdicts: ["feasible", "over-allocated"],
      limitMax: 200,
      rows: [
        LEVELING_LOG_ROW,
        { ...LEVELING_LOG_ROW, logId: "ll-0", verdict: "feasible", conflictCount: null },
      ],
    },
    historyError: null,
    exportText: "Leveling log ll-1 - format cubi-leveling-log.v1\nDeferred activities: 0",
    exportError: null,
  };
  const markup = levelResourcesDialogMarkup(dialogOptions({ levelResources: browsed }));
  assert.equal(
    (markup.match(/data-lr-log-row=/g) ?? []).length,
    2,
    "the list did not render one row per recorded leveling run",
  );
  assert.match(markup, /data-lr-log-open="ll-1"/);
  assert.match(markup, /data-lr-log-export="ll-1"/);
  // A count the register never answered prints as nothing, not as a zero the run did not report.
  assert.match(markup, /<td>—<\/td>/);
  // The filter is the register's own vocabulary plus the unfiltered choice, and the list button reads
  // it off that select; both are unnamed so the DOM draft mirror cannot revive a stale filter.
  assert.match(markup, /<select data-lr-verdict-select/);
  assert.doesNotMatch(markup, /name="lrVerdict"/);
  assert.match(markup, /<option value="">Any verdict<\/option>/);
  assert.match(markup, /<option value="over-allocated">over-allocated<\/option>/);
  assert.match(markup, /data-lr-history-load/);
  // The document section says which stored log it is, and the export shows the text it handed over.
  assert.match(markup, /<legend>Leveling log ll-1<\/legend>/);
  assert.match(markup, /data-lr-export-text>/);

  const empty = levelResourcesDialogMarkup(
    dialogOptions({ levelResources: { ...browsed, history: { verdicts: [], limitMax: null, rows: [] }, exportText: null } }),
  );
  assert.match(empty, /data-lr-history-empty/);
  assert.doesNotMatch(empty, /data-lr-log-row=/);
  assert.doesNotMatch(empty, /data-lr-export-text/);

  const refused = levelResourcesDialogMarkup(
    dialogOptions({
      levelResources: {
        ...browsed,
        history: null,
        historyError: "AUTHORIZATION_DENIED",
        exportText: null,
        exportError: "LEVELING_LOG_EXPORT_UNHASHED",
      },
    }),
  );
  assert.match(refused, /data-lr-history-error>AUTHORIZATION_DENIED</);
  assert.match(refused, /data-lr-export-error>LEVELING_LOG_EXPORT_UNHASHED</);

  const busy = levelResourcesDialogMarkup(dialogOptions({ levelResources: { ...browsed, busy: true } }));
  assert.match(busy, /data-lr-log-open="ll-1" disabled/);
  assert.match(busy, /data-lr-log-export="ll-1" disabled/);
  assert.match(busy, /data-lr-history-load disabled/);
  assert.match(busy, /<select data-lr-verdict-select disabled/);
});

test("summarize: the roll-up of an earlier run is not the current answer", () => {
  const ok = summarizeReadResult(summarizeVisit(), "all_projects", { ok: true, catalogue: SUMMARIZE_CATALOGUE });
  assert.equal(ok.result, null);
  assert.equal(ok.runError, null);
  // Scope and ceiling are the operator's choices, kept once the dialog has been read.
  assert.deepEqual(ok.draft, { scope: "all_projects", summarizeToWbsLevel: "1", startingWbsId: "WBS.2" });
  assert.equal(ok.loaded, true);
  assert.equal(ok.error, null);

  const failed = summarizeReadResult(summarizeVisit(), "all_projects", { ok: false, error: "SUMMARIZE_CATALOGUE_UNAVAILABLE" });
  assert.equal(failed.result, null);
  assert.equal(failed.runError, null);
  assert.equal(failed.catalogue, SUMMARIZE_CATALOGUE);
  assert.equal(failed.loaded, false);
  assert.equal(failed.error, "SUMMARIZE_CATALOGUE_UNAVAILABLE");

  // A first read prefills the ceiling from the register's own stored value.
  const first = summarizeReadResult({ ...summarizeVisit(), loaded: false }, "open_projects", { ok: true, catalogue: SUMMARIZE_CATALOGUE });
  assert.deepEqual(first.draft, defaultSummarizeDraft(SUMMARIZE_CATALOGUE, "open_projects"));
  assert.equal(first.draft.summarizeToWbsLevel, "2");
});

test("publish-layouts: the session's written files survive, picks the register dropped do not", () => {
  const ok = publishLayoutsReadResult(publishVisit(), { rows: LAYOUT_ROWS_NEXT, error: null });
  assert.deepEqual(ok.rows, LAYOUT_ROWS_NEXT);
  assert.deepEqual(ok.draft.selected, ["project"], "Select could name a layout the server does not have");
  assert.equal(ok.draft.sort, "asc", "the sort the operator chose is not a read outcome");
  assert.deepEqual(ok.written, publishVisit().written, "the dialog's own record of what it published was erased by a re-read");
  assert.equal(ok.busy, false);
  assert.equal(ok.error, null);

  // One kind's register can answer while the other's does not, so the error follows the read.
  const failed = publishLayoutsReadResult(publishVisit(), { rows: [], error: "PUBLISH_LAYOUTS_UNAVAILABLE" });
  assert.equal(failed.error, "PUBLISH_LAYOUTS_UNAVAILABLE");
  assert.deepEqual(failed.written, publishVisit().written);
  assert.deepEqual(failed.draft.selected, [], "a pick with no row behind it survived a failed read");
});

test("select-portfolio: a read rebuilds the answer, and keeps the last one when it fails", () => {
  const ok = portfolioReadResult(portfolioVisit(), { ok: true, selection: PORTFOLIO_ANSWER });
  assert.equal(ok.selection, PORTFOLIO_ANSWER);
  assert.equal(ok.loaded, true);
  assert.equal(ok.error, null);
  assert.equal(ok.busy, false);
  // The radio the operator moved to is kept only while that row is still offered.
  assert.equal(ok.draftKey, "all");
  const moved = portfolioReadResult({ ...portfolioVisit(), draftKey: "user:gone" }, { ok: true, selection: PORTFOLIO_ANSWER });
  assert.equal(moved.draftKey, PORTFOLIO_ANSWER.current, "the radio names a portfolio this read does not offer");
  const narrowed = portfolioReadResult(portfolioVisit(), { ok: true, selection: null });
  assert.equal(narrowed.selection, null);
  assert.equal(narrowed.draftKey, ALL_PORTFOLIO_KEY);

  const failed = portfolioReadResult(portfolioVisit(), { ok: false, error: "PORTFOLIO_SELECTION_UNAVAILABLE" });
  assert.equal(failed.selection, PORTFOLIO_ANSWER, "the operator can no longer see which portfolio the list was filtered to");
  assert.equal(failed.loaded, false);
  assert.equal(failed.error, "PORTFOLIO_SELECTION_UNAVAILABLE");
  assert.equal(failed.busy, false);

  // Nothing has ever been read: the failure still has to be a state the dialog can render.
  const cold = portfolioReadResult(null, { ok: false, error: "FIRST_READ_FAILED" });
  assert.equal(cold.draftKey, ALL_PORTFOLIO_KEY);
  assert.equal(cold.selection, null);
  assert.equal(cold.loaded, false);
});

test("CB-37: no read-result rule rewrites the state it was handed", () => {
  const cases: Array<[string, () => void]> = [
    [
      "reportWizardReadResult",
      () => {
        const previous = wizardVisit();
        reportWizardReadResult(previous, { ok: true, catalogue: WIZARD_CATALOGUE, reports: [], seed: "p-new" });
        reportWizardReadResult(previous, { ok: false, error: "E" });
        assert.deepEqual(previous, wizardVisit());
      },
    ],
    [
      "reportGroupsReadResult",
      () => {
        const previous = groupsVisit();
        reportGroupsReadResult(previous, { ok: true, groups: GROUP_ROWS_NEXT });
        reportGroupsReadResult(previous, { ok: false, error: "E" });
        assert.deepEqual(previous, groupsVisit());
      },
    ],
    [
      "reportBatchesReadResult",
      () => {
        const previous = batchesVisit();
        reportBatchesReadResult(previous, { ok: true, batches: BATCH_ROWS_NEXT, reports: REPORT_ROWS });
        reportBatchesReadResult(previous, { ok: false, error: "E" });
        assert.deepEqual(previous, batchesVisit());
      },
    ],
    [
      "levelResourcesReadResult",
      () => {
        const previous = levelVisit();
        levelResourcesReadResult(previous, { ok: true, catalogue: LEVEL_CATALOGUE });
        levelResourcesReadResult(previous, { ok: false, error: "E" });
        assert.deepEqual(previous, levelVisit());
      },
    ],
    [
      "summarizeReadResult",
      () => {
        const previous = summarizeVisit();
        summarizeReadResult(previous, "all_projects", { ok: true, catalogue: SUMMARIZE_CATALOGUE });
        summarizeReadResult(previous, "all_projects", { ok: false, error: "E" });
        assert.deepEqual(previous, summarizeVisit());
      },
    ],
    [
      "publishLayoutsReadResult",
      () => {
        const previous = publishVisit();
        publishLayoutsReadResult(previous, { rows: LAYOUT_ROWS_NEXT, error: null });
        publishLayoutsReadResult(previous, { rows: [], error: "E" });
        assert.deepEqual(previous, publishVisit());
      },
    ],
    [
      "portfolioReadResult",
      () => {
        const previous = portfolioVisit();
        portfolioReadResult(previous, { ok: true, selection: PORTFOLIO_ANSWER });
        portfolioReadResult(previous, { ok: false, error: "E" });
        assert.deepEqual(previous, portfolioVisit());
      },
    ],
  ];
  for (const [name, run] of cases) run();
});

// --- the other half of the rule: the host that mirrors DOM values across a re-render ---------------
//
// `renderAppPreservingDrafts` exists so a locale switch does not discard what the operator typed: it
// snapshots every visible control, re-renders, then writes the snapshot back. That is also the only way a
// value a read has just cleared can come back, and witness run 4 measured exactly that - a reopened Report
// Groups window still holding the half-typed "CB37RENAME" after `reportGroupsReadResult` had replaced the
// draft with `defaultReportGroupsDraft()`. Five families already carry a field-level exemption inside that
// snapshot pair (`page-setup`, `check-schedule`, `report-wizard`, the summarize scope pair, and both code
// dictionaries, whose comment says the forms "are host state, not DOM"). The two report outlines had none,
// even though the read-result rules this file locks say they own their form the same way: `draft.editing`
// is the row Help p.127 double-clicked, and a rename belongs to the visit that started it.

/**
 * The named controls the host can mirror back into a dialog: every input, select and textarea the markup
 * emits that is not hidden or a button. `captureWorkspaceDrafts` skips `hidden`/`file`/`submit`/`button`/
 * `reset` outright, so a name of that class needs no exemption and must not be listed as if it did.
 */
function mirrorableNames(markup: string): string[] {
  return [...new Set(
    [...markup.matchAll(/<(?:input|select|textarea)\b[^>]*>/gi)]
      .map((match) => match[0])
      .filter((tag) => !/type="(hidden|submit|button|reset|file|image)"/i.test(tag))
      .map((tag) => tag.match(/\bname="([^"]+)"/)?.[1])
      .filter((name): name is string => Boolean(name)),
  )];
}

const dialogOptions = (state: Record<string, unknown>): DialogOptions =>
  ({ locale: "en", ...state }) as unknown as DialogOptions;

test("CB-37 mirror: the two report outlines exempt every field the DOM snapshot could revive", () => {
  // Negative control for the extractor itself - "nothing to exempt" must not pass by reading nothing.
  assert.deepEqual(
    mirrorableNames('<input type="hidden" name="h"><input type="text" name="t"><select name="s"><option value="1"></option></select><input type="submit" name="b"><textarea name="a"></textarea>'),
    ["t", "s", "a"],
    "the control extractor is not classifying a rendered form",
  );
  assert.deepEqual(mirrorableNames("<p>no form here</p>"), [], "the control extractor matches markup it should not");

  // The create form and the rename-in-progress form are the same controls: the inline editor reuses the
  // register's own name/parent/position fields (Help p.127 double-clicks a row, it does not open a second
  // form), so an exemption that holds in one state and not the other would leave the leak on screen.
  const groupsIdle = mirrorableNames(reportGroupsDialogMarkup(dialogOptions({})));
  const groupsRenaming = mirrorableNames(reportGroupsDialogMarkup(dialogOptions({ reportGroups: groupsVisit() })));
  const batchesIdle = mirrorableNames(reportBatchesDialogMarkup(dialogOptions({})));
  const batchesEditing = mirrorableNames(reportBatchesDialogMarkup(dialogOptions({ reportBatches: batchesVisit() })));
  assert.deepEqual(groupsRenaming, groupsIdle, "the rename state shows controls the idle state does not");
  assert.deepEqual(batchesEditing, batchesIdle, "the batch editor shows controls the idle state does not");

  const owned = [...new Set([...groupsIdle, ...batchesIdle])].sort();
  assert.deepEqual(
    owned,
    [...REPORT_ORGANIZATION_DRAFT_FIELDS].sort(),
    "a report-outline control the snapshot can revive is not exempted, or the list carries a name the markup never emits",
  );

  // A planted mismatch still has to fail: prove the comparison above is not satisfied by an empty side.
  assert.ok(owned.length > 0, "the report outlines emitted no mirrorable controls to compare");
  assert.notDeepEqual(owned, [...REPORT_ORGANIZATION_DRAFT_FIELDS, "notAControl"].sort(), "the comparison ignores extra names");

  // The hidden carry-overs and the submit buttons are deliberately absent, because the host never mirrors
  // them: listing them would make the exemption look wider than the mechanism it guards.
  for (const name of ["reportGroupEditing", "reportGroupId", "reportBatchEditing", "reportBatchMembers", "reportGroupsAction", "reportBatchesAction"]) {
    assert.ok(!REPORT_ORGANIZATION_DRAFT_FIELDS.includes(name), `${name} is never mirrored, so it must not sit in the exemption`);
  }

  // Scenarios 5 and 6 need the opposite answer, so the exemption must stop at these two windows: the
  // leveling preference and Summarize's WBS level are Help's operator settings and survive the read.
  for (const [family, markup] of [
    ["level-resources", levelResourcesDialogMarkup(dialogOptions({ levelResources: levelVisit() }))],
    ["summarize", summarizeDialogMarkup(dialogOptions({ summarize: summarizeVisit() }))],
  ] as const) {
    const reached = mirrorableNames(markup).filter((name) => REPORT_ORGANIZATION_DRAFT_FIELDS.includes(name));
    assert.deepEqual(reached, [], `the report exemption reaches ${family}: ${reached.join(", ")}`);
  }
});

test("CB-37 mirror: main.ts consults the exemption on both sides of the snapshot", () => {
  assert.ok(main.includes("  REPORT_ORGANIZATION_DRAFT_FIELDS,"), "main.ts does not import the exemption list");

  const bodyOf = (name: string): string => {
    const start = main.indexOf(`function ${name}(`);
    assert.ok(start >= 0, `main.ts has no ${name}`);
    const end = main.indexOf("\n}", start);
    assert.ok(end > start, `${name}: its body is not closed at column 0 - the reader would run past it`);
    return main.slice(start, end);
  };

  // Both halves have to agree. Capture-only would drop the value (and lose it on a locale switch too);
  // restore-only would still overdraw the read, which is the defect run 4 measured.
  for (const [name, write] of [["captureWorkspaceDrafts", "drafts.push("], ["restoreWorkspaceDrafts", "field.value = draft.value;"]] as const) {
    const body = bodyOf(name);
    assert.match(
      body,
      /owningDialog === "report-groups" \|\| owningDialog === "report-batches"/,
      `${name}: the exemption is not scoped to the two report outlines`,
    );
    const guard = body.search(/REPORT_ORGANIZATION_DRAFT_FIELDS\.includes\(field\.name\)/);
    assert.ok(guard >= 0, `${name}: never consults REPORT_ORGANIZATION_DRAFT_FIELDS`);
    const applied = body.indexOf(write);
    assert.ok(applied > guard, `${name}: the guard sits after ${write}, so the value is already handled by the time it runs`);
  }
});

// --- CB-39 layer 1: Tools > Monitor Thresholds ---------------------------------------------------
//
// Help v26 engineering-v26 printed p.103 of 187 (corpus pages.txt:33364-33375) names this dialog and
// its five controls. What this file owns for it are the two CB-37 claims restated in its own terms:
// the markup and the reader have to name the same controls, and a window whose state the host owns
// must be exempt from the DOM mirror in both halves of that mirror - otherwise a reopened window
// reports a value the operator never left in the draft. The reader's own behaviour, including the
// stale pair, is proven in workspace-monitor-thresholds.test.ts, where the record fixtures live.

const monitorVisit = (draft: MonitorThresholdsDraft, extra: Record<string, unknown> = {}) => ({
  records: [],
  draft,
  busy: false,
  error: null,
  result: null,
  progress: null,
  ...extra,
});

test("CB-39 Monitor Thresholds renders Help's five controls and agrees with its reader", () => {
  const markup = monitorThresholdsDialogMarkup(dialogOptions({
    monitorThresholds: monitorVisit({ windowChoice: "new", fromDate: "2026-01-04", toDate: "2026-02-04" }),
  }));
  for (const phrase of [
    "Use original threshold monitor windows",
    "Use new threshold monitor window",
    "From Date",
    "To Date",
    "Monitor",
  ]) {
    assert.ok(markup.includes(phrase), `Help printed p.103 names "${phrase}" and the window does not render it`);
  }
  // A renamed input folds to nothing, so the two halves must be checked against each other rather
  // than against a copy of the names.
  assert.deepEqual(
    mirrorableNames(markup).sort(),
    [...Object.values(MONITOR_THRESHOLD_FORM_FIELDS)].sort(),
    "the dialog's controls and readMonitorThresholdsForm disagree on the field names",
  );
  assert.ok(
    markup.includes('value="2026-01-04"') && markup.includes('value="2026-02-04"'),
    "the new-window choice renders the dates the draft holds",
  );
});

test("CB-39 the original-windows choice renders the pair empty and disabled", () => {
  const markup = monitorThresholdsDialogMarkup(dialogOptions({
    monitorThresholds: monitorVisit(defaultMonitorThresholdsDraft()),
  }));
  assert.equal(mirrorableNames(markup).length, 3, "the pair stays addressable but cannot hold a range nobody chose");
  for (const name of [MONITOR_THRESHOLD_FORM_FIELDS.fromDate, MONITOR_THRESHOLD_FORM_FIELDS.toDate]) {
    assert.match(
      markup,
      new RegExp(`name="${name}" value="" disabled`),
      `${name} must render empty and disabled while the original windows are selected`,
    );
  }
});

/**
 * Help's dialog box (pages.txt:33364-33375) describes From Date and To Date under "Use new
 * threshold monitor window:", so the pair belongs to the radio. Before this test the enable state
 * existed only in the render, which a submit triggers - a click on the radio left both inputs
 * disabled and untypeable until a button was pressed, and a field the operator cannot type into is
 * not the field Help documents. Both halves are checked: the paint at render time and the click.
 */
test("CB-39 clicking the monitor window radio moves the date inputs without a submit", () => {
  const inputs = [MONITOR_THRESHOLD_FORM_FIELDS.fromDate, MONITOR_THRESHOLD_FORM_FIELDS.toDate].map(
    (name) => ({
      name,
      value: "2026-01-04",
      disabled: false,
      attributes: {} as Record<string, string>,
      setAttribute(attr: string, value: string) { this.attributes[attr] = value; },
    }),
  );
  const dialogFor = (checked: string) => ({
    querySelector(selector: string) {
      if (selector.includes(":checked")) return { value: checked };
      const match = inputs.find((input) => selector.includes(`"${input.name}"`));
      return match ?? null;
    },
  });

  syncMonitorThresholdsWindow(dialogFor("new") as unknown as HTMLElement);
  assert.deepEqual(
    inputs.map((input) => [input.disabled, input.attributes["aria-disabled"], input.value]),
    [[false, "false", "2026-01-04"], [false, "false", "2026-01-04"]],
    "choosing the new window enables both dates and leaves what was typed alone",
  );

  syncMonitorThresholdsWindow(dialogFor("original") as unknown as HTMLElement);
  assert.deepEqual(
    inputs.map((input) => [input.disabled, input.attributes["aria-disabled"], input.value]),
    [[true, "true", ""], [true, "true", ""]],
    "going back to the original windows disables and clears both, exactly as readMonitorThresholdsForm folds them",
  );

  // The click has to be wired: a sync function nothing calls repairs nothing.
  const shellSource = text(new URL("workspace-desktop-shell.ts", import.meta.url));
  assert.ok(
    /target\.name === MONITOR_THRESHOLD_FORM_FIELDS\.windowChoice[\s\S]{0,240}syncMonitorThresholdsWindow\(monitorDialog\)/
      .test(shellSource),
    "the shell's change listener does not route the radio to the sync",
  );
});

test("CB-39 Monitor Thresholds is host state in main.ts, exempted and reopened like every sibling", () => {
  // Both halves of the mirror, not one: the capture is where a stale value is remembered and the
  // restore is where it is drawn back over the read that just replaced it.
  const guarded = [...main.matchAll(/if \(owningDialog === "monitor-thresholds"\) return;/g)].length;
  assert.equal(guarded, 2, "the dialog's controls are host state in the capture and the restore half");
  assert.ok(
    main.includes('if (name === "monitor-thresholds") void openMonitorThresholds();'),
    "opening the row triggers the register read instead of rendering an empty promise",
  );
  assert.ok(
    main.includes('openDesktopDialog(desktopHost, "monitor-thresholds", { notify: false })'),
    "the window reopens after its read, which is the defect CB-37 closed for the report outlines",
  );
});
