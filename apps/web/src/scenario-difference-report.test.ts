import assert from "node:assert/strict";
import test from "node:test";
import type { ScenarioMergeResponse } from "./scenario-api.js";
import { DEFAULT_PAGE_SETUP, pageSetupCss, PAGE_SETUP_PRINT_TARGETS, type PageSetup } from "./workspace-page-setup.js";
import {
  bandKeys,
  buildDifferenceReport,
  carriesCheckBox,
  collapseAllBands,
  declaredPrintPercent,
  differenceReportTsv,
  expandAllBands,
  EXPANDED_BANDS,
  findInReport,
  groupRows,
  nextFinding,
  pageSetupFromDocument,
  parsePageSetupCss,
  previousFinding,
  renderPreviewSurface,
  renderReportHtml,
  reportFileName,
  reportLabels,
  stepZoom,
  toggleBandCollapsed,
  visibleRows,
} from "./scenario-difference-report.js";
import {
  carriesCheckBox as dialogCarriesCheckBox,
  clearAllActivities,
  createScenarioMergeDraft,
  setGroupBy,
  toggleActivityMark,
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
  manualDeletions: ScenarioMergeResponse["manual_deletion_required"] = [],
): ScenarioMergeResponse {
  return {
    contract_version: "scenario-merge.v1",
    kind: "scenario_merge",
    merge_id: "M-1",
    outcome: "preview",
    dry_run: true,
    applied: false,
    run_id: "run-7",
    applied_run_id: "",
    scenario: {
      tenant_id: "tenant-1",
      project_id: "preview-rps-01-R1",
      source_tenant_id: "tenant-1",
      source_project_id: "preview-rps-01",
      source_revision: 7,
      created_by: "scenario-owner",
      created_at: "2026-12-09T00:00:00+00:00",
      status: "open",
    },
    source: { project_id: "preview-rps-01", revision: 7, status: "open" },
    reflection: { project_id: "preview-rps-01-R1", revision: 8, status: "open" },
    grid,
    counts: { operations: 1 },
    scheduling_fields_applied: ["project.start_date"],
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

// Activity banding gives two bands; the fourth row is a whole-record row the Merge column
// refuses, and the fifth belongs to another subject area.
const grid = [
  gridRow({ activity_id: "A-1", field: "duration_value", label: "Duration", value_before_merging: "21", value_after_merging: "8" }),
  gridRow({ activity_id: "A-1", field: "name", label: "Activity Name", value_before_merging: "Excavation", value_after_merging: "Excavation II" }),
  gridRow({ activity_id: "A-2", band: "Foundations", field: "remaining_dur", label: "Remaining", value_before_merging: "10", value_after_merging: "5" }),
  gridRow({
    activity_id: "",
    entity_id: "E-9",
    field: "calendar_id",
    label: "Calendar",
    merge_selectable: false,
    marked: false,
    will_apply: false,
    status: "Not in Reflection",
    not_applied_reason: "the source calendar is kept",
  }),
  gridRow({
    activity_id: "A-3",
    band: "Utilities",
    subject_area: "Documents",
    field: "doc_title",
    label: "Document Title",
    status: "Added",
    value_before_merging: "",
    value_after_merging: "Method Statement",
  }),
];

const sample = response(grid);
const draft = createScenarioMergeDraft(sample);
const ui = reportLabels("en");

test("the grid and the report band the same rows the same way", () => {
  const byActivity = groupRows(sample, "activity").map((group) => group.key);
  const report = buildDifferenceReport(sample, draft, EXPANDED_BANDS, "2026-12-09T00:00:00.000Z");

  assert.equal(dialogCarriesCheckBox, carriesCheckBox, "the dialog re-exports the one banding rule instead of keeping a copy");
  assert.deepEqual(bandKeys(report), byActivity, "the report cannot invent its own banding");
  assert.deepEqual(byActivity, ["A-1", "A-2", "", "A-3"]);
  assert.equal(report.counts.differences, 5);
  assert.equal(report.counts.bands, 4);
  assert.equal(report.contract, "cubi-scenario-difference-report.v1");
  assert.equal(report.runId, "run-7");
});

test("the Merge column marks one row per activity and never the whole-record row", () => {
  const report = buildDifferenceReport(sample, draft);
  const boxed = report.rows.filter((row) => row.carriesBox).map((row) => row.activityId);

  assert.deepEqual(boxed, ["A-1", "A-2", "A-3"], "carriesCheckBox is the grid's own rule");
  assert.equal(
    report.rows.some((row) => row.activityId === "" && row.mergeMarked),
    false,
    "a row the plan cannot write is not marked",
  );
  assert.equal(report.counts.markedActivities, 3);
});

// The two bandings p.113 of 187 offers: “Activity: Shows all changes made to an activity
// under an activity band.” and “Subject Area: Shows all changes made to the project by
// table (activity, codes, documents, issues, etc).” Both must reach the report.
test("p.113 Activity banding vs Subject Area banding both reach the report", () => {
  const bySubject = buildDifferenceReport(sample, setGroupBy(draft, "subject_area"));

  assert.deepEqual([...bandKeys(bySubject)].sort(), ["Activity", "Documents"]);
  assert.equal(bySubject.groupBy, "subject_area");
  assert.equal(bySubject.counts.differences, 5, "regrouping never loses a difference");
});

test("p.20 step 4: a collapsed node hides its rows from the printout, not from the counts", () => {
  const collapsed = toggleBandCollapsed(EXPANDED_BANDS, "A-1");
  const report = buildDifferenceReport(sample, draft, collapsed);

  assert.equal(report.counts.differences, 5, "the report still knows what the merge will write");
  assert.equal(report.counts.visibleDifferences, 3);
  assert.deepEqual(visibleRows(report).map((row) => row.bandKey).filter((key) => key === "A-1"), []);
  assert.equal(report.bands[0].collapsed, true);
  assert.equal(report.bands[0].differenceCount, 2);
  assert.equal(report.bands[0].markedCount, 1);
});

test("the collapsed set is state, so toggling twice and the all-commands stay pure", () => {
  const once = toggleBandCollapsed(EXPANDED_BANDS, "A-1");
  const twice = toggleBandCollapsed(once, "A-1");
  const all = collapseAllBands(bandKeys(buildDifferenceReport(sample, draft)));

  assert.equal(EXPANDED_BANDS.size, 0, "the shared default was not mutated");
  assert.equal(twice.size, 0);
  assert.deepEqual([...all].sort(), ["", "A-1", "A-2", "A-3"]);
  assert.equal(expandAllBands().size, 0);
  assert.equal(buildDifferenceReport(sample, draft, all).counts.visibleDifferences, 0);
});

test("p.113 copy: tab-delimited, banded, and without cell breaks", () => {
  const messy = response([
    ...grid,
    gridRow({ activity_id: "A-4", band: "Earthworks", field: "note", label: "Note", value_after_merging: "line\tone\ntwo" }),
  ]);
  const report = buildDifferenceReport(messy, createScenarioMergeDraft(messy), toggleBandCollapsed(EXPANDED_BANDS, "A-1"));
  const lines = differenceReportTsv(report, ui).split("\n");

  assert.equal(lines[0], "Group\tStatus\tField\tValue before merging\tValue after merging\tMerge");
  assert.equal(lines.length, 1 + 4, "the collapsed band's two rows are absent, as they are on paper");
  assert.ok(lines.some((line) => line === "Earthworks — A-4\tUpdated\tNote\t21\tline one two\tX"), lines.join("|"));
  assert.ok(lines.every((line) => line.split("\t").length === 6));
});

test("a cleared grid copies as nothing marked, and the header stays", () => {
  const report = buildDifferenceReport(sample, clearAllActivities(draft));
  const lines = differenceReportTsv(report, ui).split("\n");

  assert.equal(lines.length, 6);
  assert.ok(lines.slice(1).every((line) => line.endsWith("\t")), "no row claims the Merge mark");
});

test("p.113 find/find next: case-insensitive, visible only, wrapping, and blank is not a search", () => {
  const report = buildDifferenceReport(sample, draft);
  const findings = findInReport(report, "EXCAVATION");

  assert.ok(findings.length >= 2, "the band title and the before-value both carry it");
  assert.equal(findings[0].bandKey, "A-1");
  assert.deepEqual(
    findings.map((finding) => finding.column),
    ["group", "group", "before", "after", "group"],
    "each visible row searches its own node title too, including the whole-record band named Excavation",
  );
  assert.equal(findInReport(report, "   ").length, 0, "an empty needle would match every cell");

  const first = nextFinding(findings, null);
  const last = nextFinding(findings, findings.length - 1);
  const back = previousFinding(findings, 0);
  assert.equal(first?.index, 0);
  assert.equal(last?.index, 0, "find next wraps so the control never dies at the end");
  assert.equal(back?.index, findings.length - 1);

  const hidden = buildDifferenceReport(sample, draft, collapseAllBands(bandKeys(report)));
  assert.equal(findInReport(hidden, "excavation").length, 0, "a collapsed node is not searched because it is not shown");
});

test("the report prints on the paper the application is set to", () => {
  const setup: PageSetup = {
    size: "Letter",
    orientation: "portrait",
    margins: { top: 11, right: 12, bottom: 13, left: 14 },
    scaling: { mode: "percent", percent: 100 },
  };

  assert.equal(parsePageSetupCss(pageSetupCss(setup))?.size, "Letter");
  assert.deepEqual(parsePageSetupCss(pageSetupCss(setup))?.margins, { top: 11, right: 12, bottom: 13, left: 14 });
  assert.deepEqual(parsePageSetupCss(pageSetupCss(setup))?.scaling, { mode: "percent", percent: 100 });
  // The scaling is part of the same contract: a document that prints at 150% must not come back
  // as normal size, because the downloaded report re-derives its print rules from this reader.
  assert.deepEqual(
    parsePageSetupCss(pageSetupCss({ ...setup, scaling: { mode: "percent", percent: 150 } }))?.scaling,
    { mode: "percent", percent: 150 },
  );
  // A fit mode reaches the report as the number it measured out to, which is all a document that
  // cannot lay out can honour.
  assert.deepEqual(
    parsePageSetupCss(pageSetupCss({ ...setup, scaling: { mode: "fit-pages", wide: 2, tall: 2 } }, 63.24))?.scaling,
    { mode: "percent", percent: 63.24 },
  );
  // A downloaded document has no workspace element to zoom, so the scaling rule in it names the
  // report's own root; a rule for a surface that is not there would print the paper at normal size
  // while the application prints at 150%.
  const sized = renderReportHtml(
    buildDifferenceReport(sample, draft),
    ui,
    { ...setup, scaling: { mode: "percent", percent: 150 } },
    "en",
  );
  assert.match(sized, /body\.cp-difference-report main \{ zoom: 150%; \}/);
  assert.equal(sized.includes(".cp-p6 #workspace"), false, "the report names its own print surface");
  assert.deepEqual(parsePageSetupCss(sized)?.scaling, { mode: "percent", percent: 150 });
  assert.equal(declaredPrintPercent("body { color: red }"), null);
  assert.equal(declaredPrintPercent("#workspace { zoom: 150%; }"), null, "a rule for another surface is not the report's");
  assert.equal(
    parsePageSetupCss("@page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; } .cp-p6 #workspace { zoom: 5%; }"),
    null,
    "a zoom outside the band the dialog can reach is not a contract this module wrote",
  );
  assert.equal(parsePageSetupCss("body { color: red }"), null, "a rule this module did not write is refused");
  assert.equal(parsePageSetupCss("@page { size: Tabloid portrait; margin: 5mm 5mm 5mm 5mm; }")?.size, "Tabloid");

  // The injected element is what the running application carries, so the report reads it rather
  // than keeping a second paper setting the user never chose.
  const injected = { textContent: pageSetupCss(setup), attrs: { "data-cubi-page-setup": "true" } };
  const doc = {
    head: {
      querySelector: () => injected,
      children: [injected],
      appendChild: (element: typeof injected) => element,
    },
    createElement: () => ({ ...injected, textContent: "" }),
  } as unknown as Document;
  assert.deepEqual(pageSetupFromDocument(doc)?.size, "Letter");
  assert.deepEqual(pageSetupFromDocument(null), DEFAULT_PAGE_SETUP);
  const blank = { head: { querySelector: () => null } } as unknown as Document;
  assert.deepEqual(pageSetupFromDocument(blank), DEFAULT_PAGE_SETUP);
});

test("p.20 step 4 on paper: the collapsed band prints its node line and none of its rows", () => {
  const report = buildDifferenceReport(sample, draft, toggleBandCollapsed(EXPANDED_BANDS, "A-1"), "2026-12-09T09:00:00.000Z");
  const html = renderReportHtml(report, ui, DEFAULT_PAGE_SETUP, "en");

  assert.ok(html.includes("@page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; }"), html.slice(0, 400));
  assert.ok(html.includes('data-collapsed="true"'), "the collapsed band is still a band on the page");
  assert.ok(html.includes("Collapsed node: 2 differences (1 marked for merge) are not printed."));
  assert.equal(html.includes("Duration"), false, "the hidden rows are absent from the document, not hidden by CSS");
  assert.ok(html.includes("Foundations"), "the expanded bands still print");
  assert.ok(html.includes("<title>Reflection Difference Report — preview-rps-01-R1</title>"));
  assert.ok(html.includes("preview-rps-01"), "the source project is named on the report");
  assert.ok(html.includes("Scheduling date fields are not listed here"));
  assert.ok(html.includes("Not in Reflection <span class=\"cp-report-not-applied\">(not applied)</span>"));
});

test("a Persian report prints right-to-left and a row value cannot open a tag", () => {
  const hostile = response([gridRow({ activity_id: "A-9", band: "<script>x</script>", label: "Name", value_after_merging: "<img src=1 onerror=alert(1)>" })]);
  const html = renderReportHtml(buildDifferenceReport(hostile, createScenarioMergeDraft(hostile)), ui, DEFAULT_PAGE_SETUP, "fa");

  assert.ok(html.includes('<html lang="fa" dir="rtl">'), html.slice(0, 200));
  assert.equal(html.includes("<script>x</script>"), false);
  assert.ok(html.includes("&lt;script&gt;x&lt;/script&gt;"));
  assert.ok(html.includes("&lt;img src=1 onerror=alert(1)&gt;"));
});

test("p.114 output: the file name is safe and the preview carries the document, the controls and the named gap", () => {
  const report = buildDifferenceReport(sample, draft);
  const name = reportFileName({ ...report, reflectionProjectId: "p1 / R!1", runId: "run 7" });

  assert.equal(name, "difference-report-p1-R-1-run-7.html", "a run of unsafe characters collapses to one dash");

  const surface = renderPreviewSurface(report, renderReportHtml(report, ui, DEFAULT_PAGE_SETUP, "en"), ui, 1.2);
  assert.ok(surface.includes('data-report-file="difference-report-preview-rps-01-R1-run-7.html"'));
  assert.ok(surface.includes('data-scenario-preview-action="print"'));
  assert.ok(surface.includes('data-scenario-preview-action="save"'));
  assert.ok(surface.includes(">120%<"), surface.slice(0, 300));
  assert.ok(surface.includes("transform: scale(1.2)"));
  assert.ok(surface.includes("page-by-page buttons belong to a pager this application does not have"));
  assert.ok(surface.includes("&lt;!doctype html&gt;"), "the report document is escaped into srcdoc, not spliced as markup");
});

test("p.114 magnify/reduce stay inside a usable range", () => {
  let scale = 1;
  for (let i = 0; i < 30; i += 1) scale = stepZoom(scale, "in");
  assert.equal(scale, 2);
  for (let i = 0; i < 60; i += 1) scale = stepZoom(scale, "out");
  assert.equal(scale, 0.5);
  assert.equal(stepZoom(Number.NaN, "in"), 1.1, "a lost scale restarts at 100% before stepping");
});

// The service computes a sentence for every row it will not apply and ships it in
// `not_applied_reason`; the model already parsed it, and the report threw it away. These tests are
// the display half: the paper and the clipboard have to say why, not only that.
const MANUAL_DELETION = [
  "merging will not necessarily remove items from the source project that were deleted from the",
  "reflection; Activities, Resource Assignments, WBS elements, Work Products and Documents,",
  "Project Expenses and Project Issues have to be deleted from the source by hand",
].join(" ");

function refusedRow(
  reason: string,
  manualDeletions: ScenarioMergeResponse["manual_deletion_required"] = [],
): ScenarioMergeResponse {
  return response([
    gridRow({ activity_id: "A-7", entity_id: "A-7", status: "Not in Reflection", will_apply: false, not_applied_reason: reason }),
  ], manualDeletions);
}

// The plan's own record list, written as scenario_merge._skip writes it.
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

test("the paper lists the records a merge leaves behind, after the bands", () => {
  const plan = refusedRow(MANUAL_DELETION, [manualRecord(), manualRecord({ domain: "wbs", entity_id: "20014", activity_id: "", title: "1.2 Substructure" })]);
  const report = buildDifferenceReport(plan, createScenarioMergeDraft(plan));
  const html = renderReportHtml(report, reportLabels("en"), DEFAULT_PAGE_SETUP, "en");
  assert.ok(html.includes('class="cp-report-manual-deletion"'), "the printout carries the work order");
  const items = html.match(/data-report-manual-deletion-record/g) ?? [];
  assert.equal(items.length, 2, `one line per refused record: ${items.length}`);
  assert.ok(html.includes("Activities — Pour foundation (A-9)"), html.slice(html.indexOf("data-report-manual-deletion>"), html.indexOf("data-report-manual-deletion>") + 320));
  assert.ok(html.includes("WBS element — 1.2 Substructure (20014)"), "a record with no activity id is named by its entity id");
  assert.equal(report.counts.manualDeletions, 2, "and the model counts them");
});

test("a collapsed band cannot take the work order off the paper", () => {
  // The sheet's own Display menu collapses nodes before printing, and a collapsed node prints one
  // italic line instead of its rows. The record an operator has to delete by hand cannot live and
  // die with that node, so the list is built from the plan, not from the visible rows.
  const plan = refusedRow(MANUAL_DELETION, [manualRecord()]);
  const open = buildDifferenceReport(plan, createScenarioMergeDraft(plan));
  const collapsed = new Set(bandKeys(open));
  const report = buildDifferenceReport(plan, createScenarioMergeDraft(plan), collapsed);
  assert.equal(report.counts.visibleDifferences, 0, "every node is closed on the sheet");
  const html = renderReportHtml(report, reportLabels("en"), DEFAULT_PAGE_SETUP, "en");
  assert.ok(html.includes('data-collapsed="true"'), "the band prints its collapsed line");
  assert.ok(html.includes("Activities — Pour foundation (A-9)"), `while the record stays printed: ${html.slice(html.indexOf("<main>"), html.indexOf("</main>"))}`);
});

test("the tab-delimited copy stays the grid, without the list appended", () => {
  // The grid's copy action pastes the difference table into another application. A footer block would
  // arrive as stray rows in someone else's spreadsheet; the paper is where the work order belongs.
  const plan = refusedRow(MANUAL_DELETION, [manualRecord()]);
  const report = buildDifferenceReport(plan, createScenarioMergeDraft(plan));
  const lines = differenceReportTsv(report, reportLabels("en")).split("\n");
  assert.equal(lines.length, report.rows.filter((row) => row.visible).length + 1, "header plus one line per visible row");
  assert.ok(!lines.some((line) => /by hand|delete/i.test(line) && !line.includes("not applied")), `no list leaks into the cells: ${lines.join(" | ")}`);
});

test("a plan that leaves nothing behind prints no list", () => {
  const plan = refusedRow("the source calendar is kept");
  const html = renderReportHtml(buildDifferenceReport(plan, createScenarioMergeDraft(plan)), reportLabels("en"), DEFAULT_PAGE_SETUP, "en");
  // The class name also lives in the document's own stylesheet, so a substring test on it would pass
  // however empty the body were; this probe reads the element and the words it would introduce.
  assert.ok(!/<section[^>]*data-report-manual-deletion/.test(html), "no records, no section");
  assert.ok(!html.includes("data-report-manual-deletion-record"), "and no record line");
  assert.ok(!html.includes("The merge leaves"), "and no heading that promises a list");
});

test("a Persian report prints the record list in Persian", () => {
  const plan = refusedRow(MANUAL_DELETION, [manualRecord()]);
  const html = renderReportHtml(buildDifferenceReport(plan, createScenarioMergeDraft(plan)), reportLabels("fa"), DEFAULT_PAGE_SETUP, "fa");
  assert.ok(html.includes("فعالیت‌ها — Pour foundation (A-9)"), `the kind is Persian where the name is data: ${html.slice(html.indexOf("data-report-manual-deletion>"), html.indexOf("data-report-manual-deletion>") + 320)}`);
  assert.ok(html.includes("ادغام این رکورد را در پروژهٔ مبدأ باقی می‌گذارد"), "and the heading counts one record in Persian");
  assert.ok(!html.includes("<h2>Activities"), "the English kind is not what the paper shows");
});

test("the print states why a row is not applied, beside the marker", () => {
  const plan = refusedRow(MANUAL_DELETION);
  const html = renderReportHtml(buildDifferenceReport(plan, createScenarioMergeDraft(plan)), reportLabels("en"), DEFAULT_PAGE_SETUP, "en");
  assert.ok(html.includes('<span class="cp-report-not-applied">(not applied)</span>'), "the marker itself stays");
  assert.ok(html.includes('class="cp-report-not-applied-reason"'), "the sentence is printed, not only parsed");
  assert.ok(html.includes("Work Products and Documents"), "the printed sentence names the kinds the operator has to delete");
  assert.ok(html.includes("by hand"), "and names the action");
});

test("a Persian report prints the sentence in Persian", () => {
  const plan = refusedRow(MANUAL_DELETION);
  const html = renderReportHtml(buildDifferenceReport(plan, createScenarioMergeDraft(plan)), reportLabels("fa"), DEFAULT_PAGE_SETUP, "fa");
  assert.ok(html.includes("(اعمال نشد)"), "the marker is localized");
  assert.ok(html.includes("مسائل پروژه"), `the sentence is Persian too: ${html.slice(html.indexOf("cp-report-not-applied"), html.indexOf("cp-report-not-applied") + 400)}`);
  assert.ok(!html.includes("have to be deleted from the source by hand"), "the English sentence is not what a Persian reader is shown");
});

test("a server sentence the table does not name passes through, escaped", () => {
  const hostile = refusedRow('the row needs "<img src=1 onerror=alert(1)>" work by hand');
  const html = renderReportHtml(buildDifferenceReport(hostile, createScenarioMergeDraft(hostile)), reportLabels("en"), DEFAULT_PAGE_SETUP, "en");
  assert.ok(html.includes("&lt;img src=1 onerror=alert(1)&gt;"), "the unknown sentence is shown as text");
  assert.ok(!html.includes("<img"), "and cannot open a tag on the paper");
});

test("the clipboard carries the marker with the sentence, and an applied row stays bare", () => {
  const lines = differenceReportTsv(buildDifferenceReport(sample, draft), ui).split("\n");
  const refused = lines.find((line) => line.includes("Not in Reflection"));
  assert.ok(refused, "the sample plan has one row the merge will not apply");
  assert.ok(refused.includes("Not in Reflection (not applied: the source calendar is kept)"), refused);
  const applied = lines.find((line) => line.includes("\tUpdated\tDuration\t"));
  assert.ok(applied, "the sample plan has rows the merge does apply");
  assert.ok(!applied.includes("not applied"), `an applied row gains no marker: ${applied}`);
});
