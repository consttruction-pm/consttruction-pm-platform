import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import type { ScenarioMergeResponse } from "./scenario-api.js";
import { ScenarioClient } from "./scenario-api.js";
import {
  afterMergingExplanation,
  carriesCheckBox,
  alreadyMergedReason,
  canMerge,
  displayMenuItems,
  emptySelectionReason,
  failureLogNotice,
  clearAllActivities,
  createScenarioMergeDraft,
  EMPTY_DISPLAY_STATE,
  markedActivities,
  mergeFailedReason,
  mergeTransactionUnavailableReason,
  mergeRequest,
  mergeWarningLines,
  menuEntryReason,
  mountScenarioMergeDialog,
  nothingToMergeReason,
  postMergeInstructions,
  postMergeNotice,
  readonlyReason,
  refusalNotice,
  renderDisplayMenu,
  scenarioDialogLabels,
  selectableActivities,
  selectAllActivities,
  sourceCheckedOutReason,
  statusWriteDeniedReason,
  setAfterMerging,
  setBaselineCopy,
  setBaselineCurrency,
  setGroupBy,
  toggleActivityMark,
  setXerBackup,
  xerBackupNote,
  xerBackupPayload,
  type ScenarioDisplayState,
} from "./scenario-merge-dialog.js";

function gridRow(overrides: Partial<ScenarioMergeResponse["grid"][number]> = {}): ScenarioMergeResponse["grid"][number] {
  return {
    domain: "activities",
    subject_area: "Activity",
    band: "Excavation",
    activity_id: "A-1",
    entity_id: "A-1",
    status: "Updated",
    classification: "schedule",
    field: "duration_value",
    label: "Duration",
    value_before_merging: "21",
    value_after_merging: "8",
    merge_selectable: true,
    marked: true,
    will_apply: true,
    operation: "activity.update",
    not_applied_reason: "",
    ...overrides,
  };
}

function response(
  grid: ScenarioMergeResponse["grid"],
  runId = "run-1",
  manualDeletions: ScenarioMergeResponse["manual_deletion_required"] = [],
): ScenarioMergeResponse {
  return {
    contract_version: "scenario-merge.v1",
    kind: "scenario_merge",
    merge_id: "M-1",
    outcome: "preview",
    dry_run: true,
    applied: false,
    run_id: runId,
    applied_run_id: "",
    scenario: {
      tenant_id: "tenant-1",
      project_id: "preview-rps-01-R1",
      source_tenant_id: "tenant-1",
      source_project_id: "preview-rps-01",
      source_revision: 7,
      created_by: "scenario-owner",
      created_at: "2026-12-08T00:00:00+00:00",
      status: "open",
    },
    source: { project_id: "preview-rps-01", revision: 7, status: "open" },
    reflection: { project_id: "preview-rps-01-R1", revision: 8, status: "open" },
    grid,
    counts: { operations: 1 },
    scheduling_fields_applied: [],
    baseline: {
      requested: false,
      created: false,
      would_create: true,
      baseline_id: "B1",
      name: "Seeded Schedule - B1",
      reason: "",
    },
    after_merging: { requested: "keep", applied: "keep" },
    warnings: [],
    warning_keys: [],
    next_actions: [],
    next_action_keys: [],
    manual_deletion_required: manualDeletions,
  };
}

// Two activities with editable fields, one informational row that the Merge
// column refuses (e.g. a subject-area-only band), matching the reference grid.
const grid = [
  gridRow({ activity_id: "A-1", field: "duration_value", value_before_merging: "21", value_after_merging: "8" }),
  gridRow({ activity_id: "A-1", field: "name", value_before_merging: "Excavation", value_after_merging: "Excavation II" }),
  gridRow({ activity_id: "A-2", band: "Foundations", field: "duration_value", value_before_merging: "10", value_after_merging: "5" }),
  gridRow({ activity_id: "", entity_id: "E-9", field: "calendar_id", merge_selectable: false, marked: false, will_apply: false, status: "Not in Reflection" }),
];

test("p.22 default: every mergeable activity check box is marked", () => {
  const draft = createScenarioMergeDraft(response(grid));

  assert.equal(draft.group_by, "activity");
  assert.deepEqual(markedActivities(response(grid), draft), ["A-1", "A-2"]);
  assert.equal(draft.baseline_copy, false);
  assert.equal(draft.after_merging, "keep");
  assert.equal(draft.xer_backup, false);
  assert.equal(selectableActivities(response(grid)).join(","), "A-1,A-2");
  assert.equal(canMerge(response(grid), draft), true);
});

test("toggling a non-selectable activity is a no-op", () => {
  const draft = createScenarioMergeDraft(response(grid));

  // The informational row has no activity id; the Merge column never offers it.
  const unchanged = toggleActivityMark(response(grid), draft, "");
  assert.deepEqual(unchanged.marked, draft.marked);
  assert.equal(canMerge(response(grid), unchanged), true);
});

test("toggling and clearing follow the check boxes the dialog shows", () => {
  const draft = createScenarioMergeDraft(response(grid));
  const afterToggle = toggleActivityMark(response(grid), draft, "A-1");

  assert.deepEqual(markedActivities(response(grid), afterToggle), ["A-2"]);
  const cleared = clearAllActivities(afterToggle);
  assert.deepEqual(markedActivities(response(grid), cleared), []);
  assert.equal(canMerge(response(grid), cleared), false);
  const restored = selectAllActivities(response(grid), cleared);
  assert.deepEqual(markedActivities(response(grid), restored), ["A-1", "A-2"]);
});

test("the merge request omits the selection when everything is marked", () => {
  const draft = createScenarioMergeDraft(response(grid));
  const request = mergeRequest(response(grid), draft);

  assert.equal(request.selection, undefined);
  assert.equal(request.run_id, "run-1");
  assert.deepEqual(request.options, {
    baseline_copy: false,
    after_merging: "keep",
    xer_backup: false,
  });
});

test("a partially cleared grid sends exactly the marked activity ids", () => {
  const draft = toggleActivityMark(response(grid), createScenarioMergeDraft(response(grid)), "A-1");
  const request = mergeRequest(response(grid), draft);

  assert.deepEqual(request.selection, { activity_ids: ["A-2"] });
});

test("the baseline copy answer and the currency override travel as options", () => {
  let draft = setBaselineCopy(createScenarioMergeDraft(response(grid)), true);
  draft = setBaselineCurrency(draft, "USD");

  assert.deepEqual(mergeRequest(response(grid), draft).options, {
    baseline_copy: true,
    baseline_currency: "USD",
    after_merging: "keep",
    xer_backup: false,
  });
});

test("Replace reflection travels as the After merging answer", () => {
  let draft = createScenarioMergeDraft(response(grid));
  draft = setAfterMerging(draft, "replace");

  assert.deepEqual(mergeRequest(response(grid), draft).options, {
    baseline_copy: false,
    after_merging: "replace",
    xer_backup: false,
  });
});

test("the .xer backup check box is live and travels in the merge request", () => {
  const draft = setXerBackup(createScenarioMergeDraft(response(grid)), true);

  assert.equal(draft.xer_backup, true);
  assert.deepEqual(mergeRequest(response(grid), draft).options, {
    baseline_copy: false,
    after_merging: "keep",
    xer_backup: true,
  });
});

test("the applied answer's backup payload carries the file name and document", () => {
  const applied = {
    ...response(grid),
    xer_backup: {
      requested: true,
      created: true,
      name: "preview-rps-01-backup-20261220T000000Z.xer",
      content: "%T\tPROJECT\n%E\n",
    },
  };

  assert.deepEqual(xerBackupPayload(applied), {
    name: "preview-rps-01-backup-20261220T000000Z.xer",
    content: "%T\tPROJECT\n%E\n",
  });
  assert.equal(xerBackupPayload(response(grid)), null);
});

test("the currency override accepts only ISO-4217 three-letter codes (DEC-012)", () => {
  const draft = createScenarioMergeDraft(response(grid));

  assert.equal(setBaselineCurrency(draft, "  IRR ").baseline_currency, "IRR");
  assert.equal(setBaselineCurrency(draft, "").baseline_currency, "");
  assert.throws(() => setBaselineCurrency(draft, "usd"), /BASELINE_CURRENCY_INVALID/);
  assert.throws(() => setBaselineCurrency(draft, "US"), /BASELINE_CURRENCY_INVALID/);
  assert.throws(() => setBaselineCurrency(draft, "USDD"), /BASELINE_CURRENCY_INVALID/);
});

test("delete and replace are real After merging answers and travel in the request", () => {
  const draft = createScenarioMergeDraft(response(grid));

  assert.equal(setAfterMerging(draft, "keep").after_merging, "keep");
  const deleted = setAfterMerging(draft, "delete");
  assert.equal(deleted.after_merging, "delete");
  assert.deepEqual(mergeRequest(response(grid), deleted).options, {
    baseline_copy: false,
    after_merging: "delete",
    xer_backup: false,
  });
  assert.equal(setAfterMerging(draft, "replace").after_merging, "replace");
});

test("grouping switches between the reference dialog's two orders", () => {
  const draft = setGroupBy(createScenarioMergeDraft(response(grid)), "subject_area");

  assert.equal(draft.group_by, "subject_area");
  // The selection is about activities, not display order; grouping never
  // changes what a merge would apply.
  assert.deepEqual(markedActivities(response(grid), draft), ["A-1", "A-2"]);
});

test("the disabled boxes carry their real reasons in both languages", () => {
  const enXer = xerBackupNote("en");
  const faXer = xerBackupNote("fa");
  const enAfter = afterMergingExplanation("en");
  const faAfter = afterMergingExplanation("fa");
  const enRead = readonlyReason("en");
  const faRead = readonlyReason("fa");

  assert.match(enXer, /\.xer file before the merge/);
  assert.match(faXer, /\.xer ذخیره/);
  assert.match(enAfter, /Delete removes it from the database/);
  assert.match(faAfter, /حذف/);
  assert.match(enRead, /project superuser/);
  assert.match(faRead, /کاربر ارشد پروژه/);
});

test("an empty grid cannot merge and Select All has nothing to mark", () => {
  const empty = response([]);
  const draft = createScenarioMergeDraft(empty);

  assert.deepEqual(selectableActivities(empty), []);
  assert.deepEqual(markedActivities(empty, draft), []);
  assert.equal(canMerge(empty, draft), false);
  assert.deepEqual(mergeRequest(empty, draft).selection, { activity_ids: [] });
});

test("a refused merge reads as a sentence, with the stable code in front of it (DEC-008)", () => {
  // The route answers SCENARIO_ALREADY_MERGED with its own sentence, but ClientError
  // carries code/message_key/available_actions/details and no message, so without this
  // table the dialog showed a bare code (apps/web/src/client.ts).
  const en = refusalNotice("en", { code: "SCENARIO_ALREADY_MERGED", details: { status: "merged" } });
  const fa = refusalNotice("fa", { code: "SCENARIO_ALREADY_MERGED", details: { status: "merged" } });

  assert.match(en, /^SCENARIO_ALREADY_MERGED: /);
  assert.match(en, /already been merged into its source project/);
  assert.match(en, /merges once/);
  assert.match(fa, /^SCENARIO_ALREADY_MERGED: /);
  assert.match(fa, /پیش‌تر در پروژهٔ مبدأ ادغام شده/);
  assert.match(alreadyMergedReason("en"), /new reflection/);
  assert.match(alreadyMergedReason("fa"), /بازتاب تازه/);
  assert.match(nothingToMergeReason("en"), /no change against the source project/);
  assert.match(nothingToMergeReason("fa"), /تغییری ندارد/);
});

test("p.88's Note reads as the grant refusal it is, in both locales (G57535-02 p.88 of 93)", () => {
  // The route answers the denied what-if mark with 403 SCENARIO_STATUS_WRITE_DENIED and
  // keeps the 500 SCENARIO_STATUS_WRITE_FAILED for a storage failure, so the interface has
  // to carry the same difference: the reflection exists, the access right is missing, and
  // no merge can run from this session. A code this table names must never fall back to
  // the server's English reason, because every other locale would then read English.
  const denial = {
    code: "SCENARIO_STATUS_WRITE_DENIED",
    details: { reflection_project_id: "CUBI-SRC-R1", access_rights_required: true },
  };
  const en = refusalNotice("en", denial);
  const fa = refusalNotice("fa", denial);

  assert.match(en, /^SCENARIO_STATUS_WRITE_DENIED: /);
  assert.match(en, /could not be marked What-If/);
  assert.match(en, /requires the appropriate access rights/);
  assert.match(fa, /^SCENARIO_STATUS_WRITE_DENIED: /);
  assert.match(fa, /نتوانست وضعیت فرضی بگیرد/);
  assert.match(fa, /به دسترسی مناسب نیاز دارد/);
  // One vocabulary for the dialog and the menu entry, because both answer one rule
  // (DEC-014), and the two locales are genuinely different sentences.
  assert.equal(
    menuEntryReason("en", "SCENARIO_STATUS_WRITE_DENIED"),
    statusWriteDeniedReason("en"),
  );
  assert.equal(
    menuEntryReason("fa", "SCENARIO_STATUS_WRITE_DENIED"),
    statusWriteDeniedReason("fa"),
  );
  assert.notEqual(statusWriteDeniedReason("en"), statusWriteDeniedReason("fa"));
  // The write failure stays the service's own sentence: this unit splits the two, it does
  // not rename either.
  const failure = refusalNotice("en", {
    code: "SCENARIO_STATUS_WRITE_FAILED",
    details: { reason: "database is locked" },
  });
  assert.equal(failure, "SCENARIO_STATUS_WRITE_FAILED: database is locked");
});

test("an unnamed code keeps the server's own reason, and a reasonless one keeps the code", () => {
  // The notice must never invent a reason for a code this line does not own, and it must
  // never drop the one the service sent. SCENARIO_SELECTION_EMPTY carries a detail
  // "reason" in the default and all branches of scenario_merge._resolve_selection and is
  // also in this table, so its own interface sentence is what the reader gets.
  const server = refusalNotice("en", { code: "SCENARIO_OPTION_INVALID", details: { reason: "after_merging must be keep" } });
  const bare = refusalNotice("en", { code: "SCENARIO_BASELINE_COPY_FAILED", details: { merge_id: "M-1" } });
  const noDetails = refusalNotice("en", { code: "SESSION_REQUIRED" });
  const empty = refusalNotice("en", { code: "SCENARIO_SELECTION_EMPTY", details: { reason: "no merge-selectable row was found" } });

  assert.equal(server, "SCENARIO_OPTION_INVALID: after_merging must be keep");
  assert.equal(bare, "SCENARIO_BASELINE_COPY_FAILED");
  assert.equal(noDetails, "SESSION_REQUIRED");
  assert.equal(empty, "SCENARIO_SELECTION_EMPTY: " + emptySelectionReason("en"));
  assert.match(emptySelectionReason("fa"), /قابل ادغام نیست/);
  assert.match(sourceCheckedOutReason("en"), /checked out/);
  assert.match(sourceCheckedOutReason("fa"), /وارسی/);
  // A named code wins over a detail reason, because the table is the interface language.
  assert.match(refusalNotice("fa", { code: "SCENARIO_ALREADY_MERGED", details: { reason: "already merged" } }), /ادغام شده است/);
});
// SC-10: the box has to reach// SC-10: the box has to reach the record the merge can apply, whatever order the rows arrive in.
test("a row the plan refuses never takes its band's check box", () => {
  const boxed = new Set<string>();
  const collision = gridRow({
    activity_id: "A-1",
    entity_id: "A-1~A-2~RelationshipType.FS",
    status: "Duplicate Record",
    field: "record",
    merge_selectable: false,
    marked: false,
    will_apply: false,
    operation: "",
    classification: "ambiguous",
  });
  const write = gridRow({ activity_id: "A-1", entity_id: "A-9", status: "Added", field: "record", operation: "activity.create" });
  assert.equal(carriesCheckBox(collision, boxed), false, "a Duplicate Record has nothing to mark");
  assert.equal(carriesCheckBox(write, boxed), true, "the band's writable row must still offer the box");
  boxed.add(write.activity_id);
  assert.equal(
    carriesCheckBox(gridRow({ activity_id: "A-1", field: "name" }), boxed),
    false,
    "one box per activity, not one per row",
  );
});

test("subject-area grouping gives every activity in the group its own box", () => {
  const rows = [
    gridRow({ activity_id: "A-1", subject_area: "Foundations", field: "duration_value" }),
    gridRow({ activity_id: "A-1", subject_area: "Foundations", field: "name" }),
    gridRow({ activity_id: "A-2", subject_area: "Foundations", field: "duration_value" }),
    gridRow({ activity_id: "A-3", subject_area: "Foundations", merge_selectable: false, marked: false, will_apply: false }),
    gridRow({ activity_id: "A-4", subject_area: "Foundations", status: "Added", field: "record", operation: "activity.create" }),
  ];
  const boxed = new Set<string>();
  const boxedRows = rows.filter((row) => {
    const answer = carriesCheckBox(row, boxed);
    if (answer) boxed.add(row.activity_id);
    return answer;
  });
  assert.deepEqual(boxedRows.map((row) => row.activity_id), ["A-1", "A-2", "A-4"]);
  // The marked set the dialog can reach is the set the plan carries: no band is displayable but
  // unmarkable, which is the class of bug that let a merge drop a record nobody could see.
  assert.deepEqual([...boxed].sort(), ["A-1", "A-2", "A-4"]);
});

// SC-23: the sheet's Subject Area correspondence note is an invariant of the mark state itself,
// whatever the grouping shows (corpus 15510-15513).
test("p.22's correspondence: a mark made under one grouping carries to the other (corpus 15510-15513)", () => {
  // Help prints under the Subject Area grouping: "Marking or clearing an activity check box in the
  // Activity grouping has a corresponding affect in the Subject Area grouping even though the check
  // boxes are not available." (corpus 15510-15513, sheet footer `Page 22 of 61` at 15554; the
  // "affect" typo is Help's own.) The clause has two halves. The availability half is DEC-020
  // (DOCUMENTED DIVERGENCE, BLOCKED on the owner's ruling): Help leaves the check boxes unavailable
  // outside the Activity grouping, while the pin above gives every activity in the group its own
  // box under both groupings. The correspondence half is what this pin asserts: the mark lives on
  // the activity, never on the grouping, so a clear under one grouping reads identically under the
  // other the moment the order switches.
  const grouped = setGroupBy(createScenarioMergeDraft(response(grid)), "subject_area");

  // Marking under the Subject Area grouping carries back to the Activity grouping.
  const clearedInSubjectArea = toggleActivityMark(response(grid), grouped, "A-1");
  assert.deepEqual(markedActivities(response(grid), clearedInSubjectArea), ["A-2"]);
  assert.deepEqual(
    markedActivities(response(grid), setGroupBy(clearedInSubjectArea, "activity")),
    ["A-2"],
  );

  // And the other direction: a mark made under the Activity grouping survives the switch.
  const backInActivity = setGroupBy(clearedInSubjectArea, "activity");
  const remarked = toggleActivityMark(response(grid), backInActivity, "A-1");
  assert.deepEqual(
    markedActivities(response(grid), setGroupBy(remarked, "subject_area")),
    ["A-1", "A-2"],
  );

  // Clearing under one grouping clears the other: one state, two orders.
  const clearedEverywhere = clearAllActivities(setGroupBy(remarked, "subject_area"));
  assert.deepEqual(markedActivities(response(grid), setGroupBy(clearedEverywhere, "activity")), []);
});

// SC-11: the p.113 Display menu is the same seven commands in the reference's order, and the
// ones that cannot act say why instead of doing nothing.
const ui = scenarioDialogLabels("en");
const shown: ScenarioDisplayState = {
  ...EMPTY_DISPLAY_STATE,
  hasRows: true,
  hasSelectable: true,
  visibleRows: 4,
};

test("Display menu carries p.113's seven operations in the reference order", () => {
  assert.deepEqual(
    displayMenuItems(ui, shown).map((item) => item.command),
    ["copy", "select-all", "find", "find-next", "print-preview", "expand-all", "collapse-all"],
  );
  assert.deepEqual(
    displayMenuItems(ui, shown).filter((item) => !item.enabled).map((item) => item.command),
    ["find-next", "expand-all"],
    "with nothing collapsed and no search running, only those two are idle",
  );
});

test("an idle Display item states its reason in the interface language", () => {
  const reasons = Object.fromEntries(
    displayMenuItems(ui, shown).map((item) => [item.command, item.reason]),
  );
  assert.equal(reasons["find-next"], ui.searchFirst);
  assert.equal(reasons["expand-all"], ui.alreadyExpanded);

  const persian = scenarioDialogLabels("fa");
  const searched = displayMenuItems(persian, {
    ...shown,
    collapsed: new Set(["A-1"]),
    findNeedle: "nothing",
    findings: [],
  });
  const found = Object.fromEntries(searched.map((item) => [item.command, item.reason]));
  assert.equal(found["find-next"], "هیچ مورد دیده‌شدنی مطابق نیست.");
  assert.equal(found["collapse-all"], "", "collapse-all acts while any node is open");
});

test("an empty grid and a fully collapsed grid refuse copy and print", () => {
  const empty = displayMenuItems(ui, { ...shown, hasRows: false, visibleRows: 0 });
  const byName = Object.fromEntries(empty.map((item) => [item.command, item]));
  assert.equal(byName["print-preview"].enabled, false);
  assert.equal(byName["print-preview"].reason, ui.nothingToPrint);
  assert.equal(byName["copy"].reason, ui.copyEmpty);

  const collapsed = displayMenuItems(ui, { ...shown, visibleRows: 0, collapsed: new Set(["A-1", "A-2"]) });
  const collapsedByName = Object.fromEntries(collapsed.map((item) => [item.command, item]));
  assert.equal(collapsedByName["copy"].enabled, false);
  assert.equal(collapsedByName["collapse-all"].reason, ui.alreadyCollapsed);
  assert.equal(collapsedByName["expand-all"].enabled, true);
});

test("the menu markup is a menu, and each item names its command and reason", () => {
  const markup = renderDisplayMenu(ui, { ...shown, menuOpen: true, menuAnchor: { x: 12, y: 30 } });
  assert.ok(markup.includes('role="menu"'));
  assert.ok(markup.includes('data-scenario-display-item="print-preview"'));
  assert.ok(markup.includes("position:absolute;left:12px;top:30px"), "the right-click path anchors to the pointer");
  assert.ok(markup.includes('data-scenario-display-item="expand-all" disabled title="Every node is already expanded."'));
  assert.equal(renderDisplayMenu(ui, { ...shown, menuOpen: false }), "");
});


test("a failed merge notice names the location of prmReflectionMerge.log (p.25)", () => {
  const details = {
    failure_log: {
      name: "prmReflectionMerge.log",
      path: "/tmp/cubi/prmReflectionMerge.log",
      written: true,
      reason: "",
    },
  };
  const english = refusalNotice("en", { code: "SCENARIO_MERGE_APPLY_FAILED", details });
  assert.match(english, /^SCENARIO_MERGE_APPLY_FAILED/);
  assert.ok(english.includes("/tmp/cubi/prmReflectionMerge.log"), english);
  // p.25 promises a *message* that the merge process failed, before it promises the file.
  // A code alone satisfies the tests and the journal and nothing else.
  assert.ok(english.includes(mergeFailedReason("en")), english);
  assert.match(english, /The merge process failed/);
  const persian = refusalNotice("fa", { code: "SCENARIO_MERGE_APPLY_FAILED", details });
  assert.ok(persian.includes("prmReflectionMerge.log"), persian);
  assert.ok(persian.includes(mergeFailedReason("fa")), persian);
  // A composition that cannot open the transaction never started a merge, so its notice
  // must not promise a rolled-back write; it names the refusal instead.
  const unavailable = refusalNotice("en", { code: "SCENARIO_MERGE_TRANSACTION_UNAVAILABLE" });
  assert.equal(unavailable, `SCENARIO_MERGE_TRANSACTION_UNAVAILABLE: ${mergeTransactionUnavailableReason("en")}`, unavailable);
  assert.notEqual(persian, english, "the notice must be written in the interface language");
  // A refusal that never reached the write has no log to point at, and says so by itself.
  assert.equal(
    refusalNotice("en", { code: "SCENARIO_ALREADY_MERGED", details: { status: "merged" } }),
    `SCENARIO_ALREADY_MERGED: ${alreadyMergedReason("en")}`,
  );
  // An unwritable temporary directory is reported, never papered over with a path that
  // does not exist: the notification is about a file the operator can actually open.
  const unwritable = refusalNotice("en", {
    code: "SCENARIO_MERGE_APPLY_FAILED",
    details: {
      failure_log: {
        name: "prmReflectionMerge.log",
        path: "/protected/prmReflectionMerge.log",
        written: false,
        reason: "PermissionError: Permission denied",
      },
    },
  });
  assert.match(unwritable, /could not be written/);
  assert.ok(unwritable.includes("Permission denied"), unwritable);
  assert.ok(!unwritable.includes("/protected/"), unwritable);
  assert.equal(failureLogNotice("en", {}), "");
  assert.equal(failureLogNotice("en", undefined), "");
});

test("the register's disabled scenario entries carry the service's own reason (pp.24-25)", () => { // corpus 15656-15687
  // Every code menu_state can report has a sentence in both interface languages, so a
  // disabled item is never a silent one.
  for (const code of [
    "SCENARIO_SUPERUSER_REQUIRED",
    "SCENARIO_SOURCE_CHECKED_OUT",
    "SCENARIO_ALREADY_MERGED",
    "SCENARIO_CROSS_TENANT_LINK",
    "SCENARIO_NOT_FOUND_OR_NOT_AUTHORIZED",
    "MENU_CREATE_DENIED_ACCOUNT",
    "MENU_CREATE_DENIED_PRIVILEGE",
  ]) {
    const english = menuEntryReason("en", code);
    const persian = menuEntryReason("fa", code);
    assert.ok(english.length > 20, `${code} has no English sentence`);
    assert.ok(persian.length > 20, `${code} has no Persian sentence`);
    assert.notEqual(english, persian, `${code} is not localized`);
  }
  assert.match(menuEntryReason("en", "SCENARIO_SUPERUSER_REQUIRED"), /superuser/);
  assert.match(menuEntryReason("fa", "SCENARIO_SOURCE_CHECKED_OUT"), /وارسی/);
  // An unknown code is reported as itself rather than dressed up in an invented sentence.
  assert.equal(menuEntryReason("en", "SCENARIO_SOMETHING_NEW"), "");
});

test("a merged reflection is answered in words, and p.23's advice is in them (G57535-02 p.23 of 61)", () => {
  // Help prints the advice under "Merge the changes": "We suggest opening and scheduling the
  // source project after merging changes into it" (corpus 15576-15577, sheet footer `Page 23
  // of 61` at 15610). Before SC-18 the sentence lived only in the payload and the journal:
  // the dialog closed on a success and nothing else read `next_actions`, so the operator got
  // neither a confirmation nor the advice. The wording here is the client's; whether an
  // instruction applies stays the service's decision, carried by its ids (DEC-008, DEC-014).
  const applied = {
    ...response(grid, "run-2"),
    next_actions: ["Open and schedule the source project after merging changes (G57535-02 p.23)."],
    next_action_keys: ["open_and_schedule_source"],
  };
  const en = postMergeNotice("en", applied);
  const fa = postMergeNotice("fa", applied);

  assert.match(en, /^Merge applied: 1 record operations written to preview-rps-01\./);
  assert.match(en, /opening and scheduling the source project after merging changes/);
  assert.match(fa, /^ادغام اعمال شد: /);
  assert.match(fa, /پس از ادغام تغییرات در پروژهٔ مبدأ/);
  assert.notEqual(en, fa);
  // The notice is the applied answer plus the instruction lines, in the service's order.
  assert.ok(en.endsWith(postMergeInstructions("en", applied).join(" ")), en);
  assert.deepEqual(postMergeInstructions("en", applied), [
    "We suggest opening and scheduling the source project after merging changes into it.",
  ]);

  // Both instructions, when the merge left records behind.
  const withDeletions = {
    ...response(grid, "run-3"),
    next_actions: [
      "Open and schedule the source project after merging changes (G57535-02 p.23).",
      "Delete the listed records from the source project manually; a merge leaves them in place (G57535-02 p.113).",
    ],
    next_action_keys: ["open_and_schedule_source", "delete_listed_records_manually"],
  };
  const persianLines = postMergeInstructions("fa", withDeletions);
  assert.equal(persianLines.length, 2, persianLines.join(" | "));
  assert.match(persianLines[1], /به‌صورت دستی از پروژهٔ مبدأ حذف کنید/);

  // An id this table has not caught up with keeps the service's own sentence: an instruction
  // the product decided to give is never dropped because a localization is missing.
  const unknown = {
    ...response(grid, "run-4"),
    next_actions: ["Do the thing a newer service invented (G57535-02 p.99)."],
    next_action_keys: ["invented_by_a_newer_service"],
  };
  assert.deepEqual(postMergeInstructions("en", unknown), [
    "Do the thing a newer service invented (G57535-02 p.99).",
  ]);

  // And a payload that predates the ids is read from its sentences wholesale, so the advice
  // survives in both directions of a version skew.
  const legacy = {
    ...response(grid, "run-5"),
    next_actions: ["Open and schedule the source project after merging changes (G57535-02 p.23)."],
    next_action_keys: [],
  };
  assert.deepEqual(postMergeInstructions("en", legacy), [
    "Open and schedule the source project after merging changes (G57535-02 p.23).",
  ]);
});

// SC-23: the sheet's Cancel clause — "click Cancel and no changes will be made to the source project"
// (corpus 15570-15571). The guarantee is about writes, so the pin runs the real ScenarioClient
// over a recording transport and reads the call list.

class FakeTransport implements ApiTransport {
  calls: Array<{ method: string; path: string; request?: unknown }> = [];
  responses: ApiResult<unknown>[] = [];
  async get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>> {
    this.calls.push({ method: "GET", path });
    return this.next<T>();
  }
  async post<I, O>(path: string, request: I, context: ProjectContext, idempotencyKey?: string): Promise<ApiResult<O>> {
    this.calls.push({ method: "POST", path, request });
    return this.next<O>();
  }
  private next<T>(): ApiResult<T> {
    const item = this.responses.shift();
    if (!item) throw new Error("TEST_RESPONSE_MISSING");
    return item as ApiResult<T>;
  }
}

type FakeEl = {
  tag: string;
  dataset: Record<string, string>;
  textContent: string;
  removed: boolean;
  remove: () => void;
  closest: (selector: string) => FakeEl | null;
};

type FakeDialog = {
  className: string;
  dataset: Record<string, string>;
  innerHTML: string;
  open: boolean;
  removed: boolean;
  setAttribute: (name: string, value: string) => void;
  addEventListener: (type: string, listener: (event: unknown) => void) => void;
  fire: (type: string, target: FakeEl | null) => void;
  querySelector: (selector: string) => FakeEl | null;
  querySelectorAll: (selector: string) => FakeEl[];
  close: () => void;
  remove: () => void;
  showModal: () => void;
  contains: (node: unknown) => boolean;
};

const camelize = (name: string): string =>
  name.replace(/-([a-z0-9])/g, (_match, letter: string) => letter.toUpperCase());

/** The data-attribute selectors the dialog's click chain and lookups actually use. */
function dataSelector(selector: string): { key: string; value?: string } | null {
  const match = /^\[data-([a-z-]+)(?:=(['"])(.*?)\2)?\]$/.exec(selector);
  if (!match) return null;
  return { key: camelize(match[1]), value: match[3] };
}

function makeFakeEl(tag: string, dataset: Record<string, string>): FakeEl {
  const el: FakeEl = {
    tag,
    dataset,
    textContent: "",
    removed: false,
    remove: () => {
      el.removed = true;
    },
    closest: (selector) => {
      const want = dataSelector(selector);
      if (!want) return null;
      if (!Object.prototype.hasOwnProperty.call(el.dataset, want.key)) return null;
      if (want.value !== undefined && el.dataset[want.key] !== want.value) return null;
      return el;
    },
  };
  return el;
}

/**
 * Enough DOM to mount the modal dialog: the markup is parsed into elements carrying their
 * data-attribute identity (the cache-by-signature shape of mountHost() in
 * workspace-remote-exchange.test.ts), and the dialog's own listeners fire on demand.
 */
function mountDialogHarness(): {
  dialog: FakeDialog;
  html: () => string;
  documentListeners: { added: string[]; removed: string[] };
  restore: () => void;
} {
  const documentListeners = { added: [] as string[], removed: [] as string[] };
  const listeners = new Map<string, (event: unknown) => void>();
  const parse = (): FakeEl[] => {
    const elements: FakeEl[] = [];
    const tagRe = /<([a-z0-9]+)\b([^>]*)>/gi;
    let tag: RegExpExecArray | null;
    while ((tag = tagRe.exec(dialog.innerHTML))) {
      const attrs = tag[2] ?? "";
      const dataset: Record<string, string> = {};
      const attrRe = /(?:^|\s)(data-[a-z-]+)(?:="([^"]*)")?/gi;
      let attr: RegExpExecArray | null;
      while ((attr = attrRe.exec(attrs))) dataset[camelize(attr[1].slice(5))] = attr[2] ?? "";
      if (Object.keys(dataset).length) elements.push(makeFakeEl(tag[1].toLowerCase(), dataset));
    }
    return elements;
  };
  const select = (selector: string): FakeEl[] => {
    const want = dataSelector(selector);
    if (!want) return [];
    return parse().filter(
      (el) =>
        Object.prototype.hasOwnProperty.call(el.dataset, want.key) &&
        (want.value === undefined || el.dataset[want.key] === want.value),
    );
  };
  const dialog: FakeDialog = {
    className: "",
    dataset: {},
    innerHTML: "",
    open: false,
    removed: false,
    setAttribute: () => undefined,
    addEventListener: (type, listener) => listeners.set(type, listener),
    fire: (type, target) => listeners.get(type)?.({ target }),
    querySelector: (selector) => select(selector)[0] ?? null,
    querySelectorAll: (selector) => select(selector),
    close: () => {
      dialog.open = false;
      listeners.get("close")?.({ target: null });
    },
    remove: () => {
      dialog.removed = true;
    },
    showModal: () => {
      dialog.open = true;
    },
    contains: () => true,
  };
  const fakeDocument = {
    querySelectorAll: () => [],
    createElement: (tag: string): unknown => {
      if (tag === "dialog") return dialog;
      throw new Error(`TEST_UNEXPECTED_CREATE_${tag.toUpperCase()}`);
    },
    body: { append: () => undefined },
    addEventListener: (type: string) => documentListeners.added.push(type),
    removeEventListener: (type: string) => documentListeners.removed.push(type),
  };
  const globals = globalThis as { document?: unknown };
  const previous = globals.document;
  globals.document = fakeDocument;
  return {
    dialog,
    html: () => dialog.innerHTML,
    documentListeners,
    restore: () => {
      globals.document = previous;
    },
  };
}

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));
const drain = async (rounds = 6): Promise<void> => {
  for (let index = 0; index < rounds; index += 1) await settle();
};

test("p.23's Cancel clause closes the dialog without a single write (corpus 15570-15571)", () => {
  // Help prints under "Merge the changes": "If for whatever reason, you decide not to merge the
  // changes in the Reflection into the Source project, click Cancel and no changes will be made
  // to the source project." (corpus 15570-15571, sheet footer `Page 23 of 61` at 15610.) The
  // clause names the control ("click Cancel") and promises no write follows, so the pin is a
  // write detector: the real ScenarioClient over a recording transport must see zero calls after
  // the footer's Cancel button is clicked — one call is the bug this sentence forbids.
  const transport = new FakeTransport();
  const harness = mountDialogHarness();
  try {
    const closed: string[] = [];
    mountScenarioMergeDialog({
      response: response(grid),
      locale: "en",
      canWrite: true,
      client: new ScenarioClient(transport),
      context: { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 7 },
      onClosed: () => closed.push("closed"),
    });
    // The footer carries Help's own label, and the label is the thing the clause tells the
    // operator to click.
    assert.ok(
      harness.html().includes('data-scenario-action="cancel" data-scenario-cancel>Cancel</button>'),
      "the footer's cancel button is labelled Cancel",
    );

    const cancel = harness.dialog.querySelector('[data-scenario-action="cancel"]');
    assert.ok(cancel, "the rendered dialog exposes the cancel button");
    harness.dialog.fire("click", cancel);

    assert.equal(harness.dialog.removed, true, "Cancel takes the dialog off the screen");
    assert.deepEqual(closed, ["closed"], "onClosed fires exactly once");
    assert.deepEqual(transport.calls, [], "Cancel performs no request at all");
  } finally {
    harness.restore();
  }

  // The Persian footer carries its own label; the clause's control is localized, not renamed.
  const persian = mountDialogHarness();
  try {
    mountScenarioMergeDialog({
      response: response(grid),
      locale: "fa",
      canWrite: true,
      client: new ScenarioClient(transport),
      context: { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 7 },
    });
    assert.ok(
      persian.html().includes('data-scenario-action="cancel" data-scenario-cancel>لغو</button>'),
      "the Persian footer labels the same control",
    );
  } finally {
    persian.restore();
  }
});

test("the After merging radios offer Keep, Delete and Replace live (DEC-021, DEC-023)", () => {
  const harness = mountDialogHarness();
  try {
    mountScenarioMergeDialog({
      response: response(grid),
      locale: "en",
      canWrite: true,
      client: new ScenarioClient(new FakeTransport()),
      context: { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 7 },
    });
    const html = harness.html();
    assert.ok(
      html.includes('<input type="radio" name="after-merging" value="replace">'),
      "Replace reflection is a reachable radio answer",
    );
    assert.ok(
      html.includes('<input type="radio" name="after-merging" value="delete">'),
      "Delete reflection is a reachable radio answer",
    );
    assert.ok(
      html.includes('data-scenario-action="merge"'),
      "the dialog still offers Merge Changes",
    );
  } finally {
    harness.restore();
  }
});

test("the merge control proves the write detector can go red", async () => {
  // The negative above is only worth its zero because this control turns the detector red: the
  // same mount, the same harness, a click on the primary button, and the recording transport
  // must see the one POST the merge is. Without it a detector that cannot observe writes would
  // pass the Cancel pin forever.
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: response(grid, "run-2") });
  const harness = mountDialogHarness();
  try {
    const merged: number[] = [];
    mountScenarioMergeDialog({
      response: response(grid),
      locale: "en",
      canWrite: true,
      client: new ScenarioClient(transport),
      context: { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 7 },
      onMerged: () => merged.push(1),
    });
    const mergeButton = harness.dialog.querySelector('[data-scenario-action="merge"]');
    assert.ok(mergeButton, "the rendered dialog exposes the merge button");
    harness.dialog.fire("click", mergeButton);
    await drain();
    assert.equal(merged.length, 1, "a successful merge answers through onMerged");
  } finally {
    harness.restore();
  }
  assert.equal(transport.calls.length, 1, "a merge click is exactly one request");
  assert.equal(transport.calls[0]?.method, "POST");
  assert.equal(transport.calls[0]?.path, "/api/projects/preview-rps-01-R1/scenario/merge");
});

// The dialog marked a row "(not applied)" and kept the service's sentence in the parsed model
// without ever showing it. The unit that fixed this put the sentence on the screen twice: once per
// row, as the marker's own explanation, and once under the grid, because the sheet's instruction is
// about a set of element kinds rather than about one line of a table.
const MANUAL_DELETION = [
  "merging will not necessarily remove items from the source project that were deleted from the",
  "reflection; Activities, Resource Assignments, WBS elements, Work Products and Documents,",
  "Project Expenses and Project Issues have to be deleted from the source by hand",
].join(" ");

function planWithRefusal(
  reason: string,
  manualDeletions: ScenarioMergeResponse["manual_deletion_required"] = [],
): ScenarioMergeResponse {
  return response([
    ...grid,
    gridRow({
      activity_id: "A-9",
      entity_id: "A-9",
      status: "Not in Reflection",
      merge_selectable: false,
      marked: false,
      will_apply: false,
      not_applied_reason: reason,
    }),
  ], "run-1", manualDeletions);
}

// A record of the plan's own list, written the way scenario_merge._skip writes it: the row's domain,
// its entity id, the band it belongs to, and the sentence the row carries.
type ManualRecord = ScenarioMergeResponse["manual_deletion_required"][number];

function manualRecord(overrides: Partial<ManualRecord> = {}): ManualRecord {
  return {
    domain: "activities",
    entity_id: "10021",
    activity_id: "A-9",
    status: "not_in_reflection",
    help_status: "Not in Reflection",
    title: "Pour foundation",
    reason: MANUAL_DELETION,
    ...overrides,
  };
}

function recordsOf(...domains: string[]): ManualRecord[] {
  const titles: Record<string, string> = {
    activities: "Pour foundation",
    wbs: "1.2 Substructure",
    wbs_milestones: "Foundation complete",
    project: "Seeded Schedule",
  };
  return domains.map((domain, index) => manualRecord({
    domain,
    entity_id: String(10020 + index),
    activity_id: domain === "activities" ? `A-${9 + index}` : "",
    title: titles[domain] ?? domain,
  }));
}

function mountedWith(
  reason: string,
  locale: string,
  manualDeletions: ScenarioMergeResponse["manual_deletion_required"] = [],
): { html: () => string; restore: () => void; dialog: FakeDialog } {
  const harness = mountDialogHarness();
  mountScenarioMergeDialog({
    response: planWithRefusal(reason, manualDeletions),
    locale,
    canWrite: true,
    client: new ScenarioClient(new FakeTransport()),
    context: { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 7 },
  });
  return harness;
}

test("the grid's marker carries the sentence the service gave for that row", () => {
  const harness = mountedWith(MANUAL_DELETION, "en");
  try {
    const html = harness.html();
    assert.ok(html.includes("<small class=\"cp-scenario-not-applied\" title="), "the marker is annotated");
    assert.ok(html.includes("Work Products and Documents"), `the row's own explanation is the service's sentence: ${html.slice(html.indexOf("cp-scenario-not-applied"), html.indexOf("cp-scenario-not-applied") + 300)}`);
  } finally {
    harness.restore();
  }
});

test("one plan, one notice: the manual-deletion instruction is said under the grid", () => {
  const harness = mountedWith(MANUAL_DELETION, "en");
  try {
    const html = harness.html();
    assert.ok(html.includes('class="cp-scenario-manual-deletion" role="note"'), "the notice is a note, not a row");
    assert.ok(html.includes("Project Issues have to be deleted from the source project by hand"), "and it names the kinds");
  } finally {
    harness.restore();
  }
});

test("the notice reads in Persian when the dialog does", () => {
  const harness = mountedWith(MANUAL_DELETION, "fa");
  try {
    const html = harness.html();
    assert.ok(html.includes("مسائل پروژه"), "the Persian notice names Project Issues in Persian");
    assert.ok(!html.includes("have to be deleted from the source project by hand"), "the English sentence is not what a Persian screen shows");
  } finally {
    harness.restore();
  }
});

// The sentence says what kinds of element survive a merge. The plan also knows which records it
// refused, and says so in `manual_deletion_required`; before this unit the client model did not even
// carry the field, so the screen offered an instruction about a list it never showed.
test("the instruction is followed by the records it is about", () => {
  const harness = mountedWith(MANUAL_DELETION, "en", recordsOf("activities", "wbs", "project"));
  try {
    const html = harness.html();
    assert.ok(html.includes("data-scenario-manual-deletion-list"), "the notice is followed by a list, not left alone");
    const items = html.match(/data-scenario-manual-deletion-record/g) ?? [];
    assert.equal(items.length, 3, `one line per refused record: ${items.length}`);
    assert.ok(html.includes("Activities — Pour foundation (A-9)"), `the activity names its band: ${html.slice(html.indexOf("manual-deletion-list"), html.indexOf("manual-deletion-list") + 400)}`);
    assert.ok(html.includes("WBS element — 1.2 Substructure (10021)"), "a WBS record is named by its element id");
    assert.ok(html.includes("Project — Seeded Schedule (10022)"), "and so is the project row");
    assert.ok(html.includes("The merge leaves these 3 records in the source project"), "the line above the list counts the list");
  } finally {
    harness.restore();
  }
});

test("the record list reads in Persian too", () => {
  const harness = mountedWith(MANUAL_DELETION, "fa", [manualRecord()]);
  try {
    const html = harness.html();
    assert.ok(html.includes("فعالیت‌ها — Pour foundation (A-9)"), `the kind is Persian even where the name is data: ${html.slice(html.indexOf("manual-deletion-list"), html.indexOf("manual-deletion-list") + 260)}`);
    assert.ok(html.includes("ادغام این رکورد را در پروژهٔ مبدأ باقی می‌گذارد"), "and one record is counted in Persian");
    assert.ok(!html.includes("data-scenario-manual-deletion-record>Activities"), "the English kind is not what a Persian screen shows");
  } finally {
    harness.restore();
  }
});

test("one record named by two rows is listed once", () => {
  // The plan can refuse the same entity under two bands. Repeating the line would make the count
  // disagree with the work, and the operator would hunt for a record that is not twice there.
  const harness = mountedWith(MANUAL_DELETION, "en", [manualRecord(), manualRecord()]);
  try {
    const html = harness.html();
    const items = html.match(/data-scenario-manual-deletion-record/g) ?? [];
    assert.equal(items.length, 1, `two rows, one record: ${items.length}`);
    assert.ok(html.includes("The merge leaves this record in the source project"), "and the heading says so in the singular");
  } finally {
    harness.restore();
  }
});

test("collapsing a node cannot hide a record the operator has to delete", () => {
  // p.20 step 4: "Expand or collapse the nodes as you would like the information to be displayed in
  // the printout." A refused record whose only carrier is a grid row disappears with its band, which
  // is why the work order is printed outside the table.
  const harness = mountedWith(MANUAL_DELETION, "en", [manualRecord()]);
  try {
    assert.ok(harness.html().includes("Activities — Pour foundation (A-9)"), "listed while the grid is open");
    const collapse = harness.dialog.querySelector('[data-scenario-action="toggle-band"]');
    assert.ok(collapse, "the dialog exposes the band node the collapse step acts on");
    harness.dialog.fire("click", collapse);
    const closed = harness.html();
    assert.match(closed, /data-scenario-band-node="[^"]*"[^>]*aria-expanded="false"/, "the node is closed on screen");
    assert.match(closed, /data-scenario-row="[^"]*"[^>]* hidden/, "and its rows are taken out of the table");
    assert.ok(closed.includes("data-scenario-manual-deletion-record"), "the work order survives the click");
    assert.ok(closed.includes("Activities — Pour foundation (A-9)"), "the same record, named the same way");
  } finally {
    harness.restore();
  }
});

test("an answer that carries no record list still says the sentence", () => {
  // `manual_deletion_required` is additive to the v1 answer, so a payload without it is older, not
  // broken: the refusal rows are all such an answer has, and they have to keep speaking.
  const harness = mountedWith(MANUAL_DELETION, "en");
  try {
    const html = harness.html();
    assert.ok(html.includes('class="cp-scenario-manual-deletion" role="note"'), "the notice is printed from the rows");
    assert.ok(!html.includes("data-scenario-manual-deletion-list"), "and no empty list is invented beside it");
  } finally {
    harness.restore();
  }
});

test("a plan with nothing refused prints no notice, and a reasonless marker gets no empty title", () => {
  const clean = mountDialogHarness();
  try {
    mountScenarioMergeDialog({
      response: response(grid),
      locale: "en",
      canWrite: true,
      client: new ScenarioClient(new FakeTransport()),
      context: { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 7 },
    });
    assert.ok(!clean.html().includes("cp-scenario-manual-deletion"), "no refusal, no notice");
  } finally {
    clean.restore();
  }

  const bare = mountedWith("", "en");
  try {
    const html = bare.html();
    assert.ok(html.includes('<small class="cp-scenario-not-applied">'), "the marker is still shown");
    assert.ok(!html.includes('<small class="cp-scenario-not-applied" title='), "and no empty title is invented for it");
    assert.ok(!html.includes("cp-scenario-manual-deletion"), "an empty reason is not the manual-deletion instruction");
  } finally {
    bare.restore();
  }
});

// SC-33: the four notes `_warning_pairs` can owe are shipped as (id, sentence) pairs. The ids are
// what the interface localizes from (DEC-008), and the sentence is what a Persian screen must fall
// back to when the id is one this table has not caught up with — never a dropped warning. The
// wording below is copied from the service, because the parse that keeps the count, the tense and
// the field list depends on exactly that shape.
//
// The notes answer four clauses of the sheet. Each page address stays on the same line as the corpus band that
// proves it, because the checker pairs a cite with the band on its own line and reads a wrapped band against the
// neighbouring sentence: the dialog the merge opens is the system's response when there is anything to merge
// ("If there are any changes to merge, the system responds by displaying the Preview Changes to Project dialog
// box" is p.21 of 61, corpus 15486-15487, sheet footer `Page 21 of 61` at 15501), the rollback copy the operator
// may mark before it ("Mark the Create a copy of the source project as a baseline if you would like to create a
// baseline in the source project" is p.22 of 61, corpus 15534-15536, footer at 15554), the dates that answer does
// not show ("Scheduling related date fields are not shown in the preview but may be updated upon merging changes"
// is p.25 of 61, corpus 15698-15699, footer at 15718), and the records a merge leaves in the source, which the
// sheet lists at p.113 of 187, corpus 33852-33854.
const WARNING_KEYS = [
  "relationship_removal_needs_baseline",
  "manual_deletion_required",
  "no_prior_merge_baseline",
  "scheduling_fields_updated",
];

const PREVIEW_WARNINGS = [
  "2 source relationship(s) would be removed by this merge. The engine cannot distinguish a " +
    "reflection deletion from a source addition made after the reflection was created (DEC-001); " +
    "mark the Prior to merging baseline to make the removal reversible.",
  "Records listed under manual_deletion_required still exist in the source project: a merge does " +
    "not delete them (G57535-02 p.113).",
  "No prior-to-merge baseline is marked, so this merge would have no rollback copy in the source " +
    "project (G57535-02 p.22).",
  "Scheduling related date fields are not shown in the preview but would be updated by the merge " +
    "(G57535-02 p.25): project.start_date, project.finish_date",
];

const APPLIED_WARNINGS = [
  "2 source relationship(s) were removed by this merge. The engine cannot distinguish a reflection " +
    "deletion from a source addition made after the reflection was created (DEC-001); mark the Prior " +
    "to merging baseline to make the removal reversible.",
  "Records listed under manual_deletion_required still exist in the source project: a merge does " +
    "not delete them (G57535-02 p.113).",
  "No prior-to-merge baseline was created, so this merge has no rollback copy in the source project " +
    "(G57535-02 p.22).",
  "Scheduling related date fields are not shown in the preview but were updated by the merge " +
    "(G57535-02 p.25): project.start_date, project.finish_date",
];

function planWithWarnings(warnings: readonly string[], warningKeys: readonly string[]): ScenarioMergeResponse {
  return { ...response(grid, "run-9"), warnings: [...warnings], warning_keys: [...warningKeys] };
}

function mountedPlan(plan: ScenarioMergeResponse, locale: string): { html: () => string; restore: () => void } {
  const harness = mountDialogHarness();
  mountScenarioMergeDialog({
    response: plan,
    locale,
    canWrite: true,
    client: new ScenarioClient(new FakeTransport()),
    context: { tenant_id: "tenant-1", project_id: "preview-rps-01", revision: 7 },
  });
  return harness;
}

test("the English screen shows the service's own warning sentences, in the service's order", () => {
  assert.deepEqual(mergeWarningLines("en", planWithWarnings(PREVIEW_WARNINGS, WARNING_KEYS)), PREVIEW_WARNINGS);
  // Nothing is reworded locally: one vocabulary per rule across surfaces (DEC-014).
  assert.deepEqual(mergeWarningLines("en", planWithWarnings(APPLIED_WARNINGS, WARNING_KEYS)), APPLIED_WARNINGS);
});

test("the same four warnings arrive in Persian with their count, tense and field list intact", () => {
  const lines = mergeWarningLines("fa", planWithWarnings(PREVIEW_WARNINGS, WARNING_KEYS));

  assert.equal(lines.length, 4, "a localized screen cannot quietly shorten the list");
  assert.match(lines[0], /^2 رابطه از پروژهٔ مبدأ با این ادغام حذف خواهد شد\./);
  assert.match(lines[0], /baseline/);
  assert.match(lines[1], /manual_deletion_required/, "the label itself stays in the code shape the report lists");
  assert.match(lines[1], /حذف نمی‌کند/);
  assert.match(lines[2], /نخواهد داشت/);
  assert.match(lines[3], /project\.start_date, project\.finish_date/, "the field list is the service's, never a guess");
  assert.match(lines[3], /به‌روزرسانی خواهد کرد/);
  assert.notEqual(lines.join("|"), PREVIEW_WARNINGS.join("|"));
  // A reference the operator may look up survives the translation; only the prose moves.
  assert.ok(lines[0].includes("DEC-001"), lines[0]);
  assert.ok(lines.slice(1).every((line) => line.includes("G57535-02")), lines.join("|"));

  const applied = mergeWarningLines("fa", planWithWarnings(APPLIED_WARNINGS, WARNING_KEYS));
  assert.match(applied[0], /حذف شد\./, "the applied answer does not keep the preview's future tense");
  assert.equal(applied[0].includes("حذف خواهد شد"), false);
  assert.match(applied[2], /ندارد/);
  assert.equal(applied[2].includes("نخواهد داشت"), false);
  assert.match(applied[3], /به‌روزرسانی کرد/);
});

test("a warning this table cannot parse, or has not met, is shown in the English it was journalled in", () => {
  // Known id, a sentence whose shape the parse relies on has moved: the parse refuses rather than
  // emit a Persian line with an invented count.
  const moved = [
    "Two source relationship(s) would be removed by this merge, differently worded now.",
    "Scheduling related date fields are not shown in the preview but would be updated by the merge.",
  ];
  assert.deepEqual(mergeWarningLines("fa", planWithWarnings(moved, ["relationship_removal_needs_baseline", "scheduling_fields_updated"])), moved);

  // Unknown id: the newer service's note passes through untouched in either locale.
  const newer = "A warning a newer service added, in words this table has never read.";
  assert.deepEqual(mergeWarningLines("fa", planWithWarnings([newer], ["warning_from_a_newer_service"])), [newer]);
  assert.deepEqual(mergeWarningLines("en", planWithWarnings([newer], ["warning_from_a_newer_service"])), [newer]);

  // An answer that predates the ids is read from its sentences wholesale, so no note is lost in
  // either direction of a version skew.
  assert.deepEqual(mergeWarningLines("fa", planWithWarnings(PREVIEW_WARNINGS, [])), PREVIEW_WARNINGS);

  // Extra ids cannot invent lines and fewer ids cannot drop them: the loop walks the sentences.
  assert.equal(mergeWarningLines("fa", planWithWarnings(PREVIEW_WARNINGS.slice(0, 1), [...WARNING_KEYS, "extra"])).length, 1);
  assert.deepEqual(mergeWarningLines("en", planWithWarnings([], [])), []);
});

test("the dialog shows every warning as its own line under one labelled note, and none when the merge is clean", () => {
  const english = mountedPlan(planWithWarnings(PREVIEW_WARNINGS, WARNING_KEYS), "en");
  try {
    const html = english.html();
    assert.ok(html.includes('<ul class="cp-scenario-warnings" role="note" aria-label="Warnings" data-scenario-warnings>'), html.slice(0, 400));
    assert.deepEqual(
      html.match(/data-scenario-warning="([^"]*)"/g)?.map((attribute) => /"([^"]*)"/.exec(attribute)?.[1] ?? ""),
      WARNING_KEYS,
      "one item per sentence, carrying the id that produced it, in the service's order",
    );
    assert.ok(html.indexOf("2 source relationship(s)") < html.indexOf("Scheduling related date fields"), "the service's order is kept");
  } finally {
    english.restore();
  }

  const persian = mountedPlan(planWithWarnings(PREVIEW_WARNINGS, WARNING_KEYS), "fa");
  try {
    const html = persian.html();
    assert.ok(html.includes('aria-label="هشدارها"'), "the label the note carries reads in the screen's language");
    assert.ok(html.includes("حذف خواهد شد"), `the warning is Persian: ${html.slice(html.indexOf("cp-scenario-warnings"), html.indexOf("cp-scenario-warnings") + 260)}`);
    assert.equal(html.includes("would be removed by this merge"), false, "the English sentence is not what a Persian screen shows");
  } finally {
    persian.restore();
  }

  // A warning is text, never markup: the service could one day carry a project name in it.
  const hostile = mountedPlan(planWithWarnings(['a baseline named "<script>alert(1)</script>" is missing'], ["no_prior_merge_baseline"]), "en");
  try {
    const html = hostile.html();
    assert.ok(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));
    assert.equal(html.includes("<script>alert(1)"), false);
  } finally {
    hostile.restore();
  }

  const keyless = mountedPlan(planWithWarnings(PREVIEW_WARNINGS, []), "en");
  try {
    const html = keyless.html();
    assert.equal(html.split('data-scenario-warning=""').length - 1, 4, "a legacy answer still shows all four lines");
  } finally {
    keyless.restore();
  }

  const clean = mountedPlan(response(grid, "run-10"), "en");
  try {
    assert.equal(clean.html().includes("cp-scenario-warnings"), false, "an answer with nothing to warn about adds no block");
  } finally {
    clean.restore();
  }
});
