import assert from "node:assert/strict";
import test from "node:test";
import type { ScenarioMergeResponse } from "./scenario-api.js";
import {
  afterMergingUnavailableReason,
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
  menuEntryReason,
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
  xerBackupReason,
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

function response(grid: ScenarioMergeResponse["grid"], runId = "run-1"): ScenarioMergeResponse {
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
    next_actions: [],
    next_action_keys: [],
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

test("p.21 default: every mergeable activity check box is marked", () => {
  const draft = createScenarioMergeDraft(response(grid));

  assert.equal(draft.group_by, "activity");
  assert.deepEqual(markedActivities(response(grid), draft), ["A-1", "A-2"]);
  assert.equal(draft.baseline_copy, false);
  assert.equal(draft.after_merging, "keep");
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
  assert.deepEqual(request.options, { baseline_copy: false });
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
  });
});

test("the currency override accepts only ISO-4217 three-letter codes (DEC-012)", () => {
  const draft = createScenarioMergeDraft(response(grid));

  assert.equal(setBaselineCurrency(draft, "  IRR ").baseline_currency, "IRR");
  assert.equal(setBaselineCurrency(draft, "").baseline_currency, "");
  assert.throws(() => setBaselineCurrency(draft, "usd"), /BASELINE_CURRENCY_INVALID/);
  assert.throws(() => setBaselineCurrency(draft, "US"), /BASELINE_CURRENCY_INVALID/);
  assert.throws(() => setBaselineCurrency(draft, "USDD"), /BASELINE_CURRENCY_INVALID/);
});

test("delete and replace are refused in state, not remembered (DEC-003)", () => {
  const draft = createScenarioMergeDraft(response(grid));

  assert.equal(setAfterMerging(draft, "keep").after_merging, "keep");
  assert.throws(() => setAfterMerging(draft, "delete"), /AFTER_MERGING_UNAVAILABLE/);
  assert.throws(() => setAfterMerging(draft, "replace"), /AFTER_MERGING_UNAVAILABLE/);
});

test("grouping switches between the reference dialog's two orders", () => {
  const draft = setGroupBy(createScenarioMergeDraft(response(grid)), "subject_area");

  assert.equal(draft.group_by, "subject_area");
  // The selection is about activities, not display order; grouping never
  // changes what a merge would apply.
  assert.deepEqual(markedActivities(response(grid), draft), ["A-1", "A-2"]);
});

test("the disabled boxes carry their real reasons in both languages", () => {
  const enXer = xerBackupReason("en");
  const faXer = xerBackupReason("fa");
  const enAfter = afterMergingUnavailableReason("en");
  const faAfter = afterMergingUnavailableReason("fa");
  const enRead = readonlyReason("en");
  const faRead = readonlyReason("fa");

  assert.match(enXer, /no Primavera \.xer export surface/);
  assert.match(faXer, /\.xer ندارد/);
  assert.match(enAfter, /project-delete path/);
  assert.match(faAfter, /مسیر حذف پروژه/);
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

test("the register's disabled scenario entries carry the service's own reason (pp.24-25)", () => {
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
