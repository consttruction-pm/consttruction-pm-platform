import assert from "node:assert/strict";
import test from "node:test";

import { defaultLayoutPatch, filterCriterionRowMarkup, filterValueControlMarkup, readLayoutPatch, readWelcomeDialog, renderLayoutDialogs, syncRowHeightInput, type DialogOptions } from "./workspace-dialogs.js";
import { PORTFOLIO_SELECTION_CONTRACT, type PortfolioSelectionDialogState } from "./workspace-portfolio.js";
import { CHART_BOX_HEIGHT_LIMITS, CHART_BOX_WIDTH_LIMITS, DEFAULT_CHART_BOX_SIZES, DEFAULT_PRESENTATION, normalizePresentation, RESOURCE_ANALYSIS_INTERVALS } from "./workspace-presentation.js";
import type { ReportWizardCatalogue } from "./workspace-report-wizard.js";

function form(entries: Record<string, string | string[]>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) {
    if (Array.isArray(value)) for (const item of value) data.append(key, item);
    else data.append(key, value);
  }
  return data;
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
    ...patch,
  };
}

test("Table Font and Row reads a real row height and font size", () => {
  const patch = readLayoutPatch(form({ rowHeight: "29", fontSize: "12" }));
  assert.equal(patch.rowHeight, 29);
  assert.equal(patch.fontSize, 12);
  assert.equal(patch.presentation?.table.rowHeight, 29);
  assert.equal(patch.presentation?.table.fontSize, 12);
});

test("Table Font and Row clamps out-of-range values instead of applying them", () => {
  const small = readLayoutPatch(form({ rowHeight: "4", fontSize: "2" }));
  assert.equal(small.rowHeight, 18);
  assert.equal(small.fontSize, 9);

  const large = readLayoutPatch(form({ rowHeight: "99", fontSize: "40" }));
  assert.equal(large.rowHeight, 40);
  assert.equal(large.fontSize, 16);
});

test("Table Font and Row reads font family, colours, row mode and icons", () => {
  const patch = readLayoutPatch(form({
    fontFamily: "cairo",
    textColor: "#123abc",
    backgroundColor: "#f4f6f9",
    rowHeightMode: "content",
    showIcons: "on",
    lineNumbers: "on",
    tableFields: "1",
    tableLineNumbers: "1",
  }));
  const table = patch.presentation?.table;
  assert.equal(table?.fontFamily, "cairo");
  assert.equal(table?.textColor, "#123abc");
  assert.equal(table?.backgroundColor, "#f4f6f9");
  assert.equal(table?.rowHeightMode, "content");
  assert.equal(table?.showIcons, true);
  assert.equal(table?.lineNumbers, true);
});

test("invalid colours are ignored instead of replacing the saved appearance", () => {
  const patch = readLayoutPatch(form({ textColor: "red", backgroundColor: "#12" }));
  assert.equal(patch.textColor, undefined);
  assert.equal(patch.backgroundColor, undefined);
  assert.equal(patch.presentation, undefined);
});

test("Keep Current and Optimize by content never apply the height field", () => {
  const previous = normalizePresentation({
    ...DEFAULT_PRESENTATION,
    table: { ...DEFAULT_PRESENTATION.table, rowHeight: 24, rowHeightMode: "fixed" },
  });

  const keep = readLayoutPatch(form({ rowHeightMode: "keep", rowHeight: "40", tableFields: "1" }), previous);
  assert.equal(keep.rowHeight, undefined);
  assert.equal(keep.presentation?.table.rowHeight, 24, "Keep Current must keep the saved height");
  assert.equal(keep.presentation?.table.rowHeightMode, "keep");

  const content = readLayoutPatch(form({ rowHeightMode: "content", rowHeight: "40", tableFields: "1" }), previous);
  assert.equal(content.rowHeight, undefined);
  assert.equal(content.presentation?.table.rowHeight, 24, "content sizing must keep the saved minimum height");

  const fixed = readLayoutPatch(form({ rowHeightMode: "fixed", rowHeight: "32", tableFields: "1" }), previous);
  assert.equal(fixed.rowHeight, 32);
  assert.equal(fixed.presentation?.table.rowHeight, 32);
});

test("the height field is locked unless Fixed height for all rows is chosen", () => {
  const keepPresentation = normalizePresentation({
    ...DEFAULT_PRESENTATION,
    table: { ...DEFAULT_PRESENTATION.table, rowHeightMode: "keep" },
  });
  const html = renderLayoutDialogs(dialogOptions({ presentation: keepPresentation }));
  assert.match(html, /name="rowHeight"[^>]*disabled aria-disabled="true"/);
  assert.match(html, /data-row-height-note/);
  assert.match(html, /only to Fixed height for all rows/);

  const fixed = renderLayoutDialogs(dialogOptions());
  assert.match(fixed, /name="rowHeight"[^>]*value="18"/);
  assert.doesNotMatch(fixed, /name="rowHeight"[^>]*disabled/);

  const input = {
    disabled: false,
    attributes: {} as Record<string, string>,
    setAttribute(name: string, value: string) { this.attributes[name] = value; },
  };
  const dialog = {
    querySelector(selector: string) {
      return selector.includes(":checked") ? { value: "content" } : input;
    },
  };
  syncRowHeightInput(dialog as unknown as HTMLElement);
  assert.equal(input.disabled, true);
  assert.equal(input.attributes["aria-disabled"], "true");
  dialog.querySelector = ((selector: string) => (selector.includes(":checked") ? { value: "fixed" } : input)) as typeof dialog.querySelector;
  syncRowHeightInput(dialog as unknown as HTMLElement);
  assert.equal(input.disabled, false);
  assert.equal(input.attributes["aria-disabled"], "false");
});

test("Reset band format resets the band only, never the table fieldset in the same form", () => {
  const previous = normalizePresentation({
    ...DEFAULT_PRESENTATION,
    table: { ...DEFAULT_PRESENTATION.table, fontSize: 12, rowHeight: 24 },
  });
  const patch = readLayoutPatch(form({
    tableFields: "1",
    tableLineNumbers: "1",
    fontSize: "16",
    rowHeight: "40",
    rowHeightMode: "fixed",
    wbsFields: "1",
    "wbs.fontSize": "14",
    "wbs.rowHeight": "30",
    wbsReset: "1",
  }), previous);
  assert.equal(patch.fontSize, undefined);
  assert.equal(patch.rowHeight, undefined);
  assert.equal(patch.presentation?.table.fontSize, 12);
  assert.equal(patch.presentation?.table.rowHeight, 24);
  assert.equal(patch.presentation?.wbs.fontSize, DEFAULT_PRESENTATION.wbs.fontSize);
});

test("Table Font and Row dialog exposes the real controls and persisted values", () => {
  const html = renderLayoutDialogs(dialogOptions());

  assert.match(html, /name="rowHeight" min="18" max="40"[^>]*value="18"/);
  assert.match(html, /name="fontSize"/);
  assert.match(html, /<option value="11" selected>11 px<\/option>/);
  assert.match(html, /name="fontFamily"/);
  assert.match(html, /name="textColor" value="#000000"/);
  assert.match(html, /name="backgroundColor" value="#ffffff"/);
  assert.match(html, /name="rowHeightMode" value="keep"/);
  assert.match(html, /name="rowHeightMode" value="content"/);
  assert.match(html, /name="rowHeightMode" value="fixed" checked/);
  assert.match(html, /name="showIcons"/);
  assert.match(html, /name="lineNumbers"/);
  assert.doesNotMatch(html, /Primavera|Oracle|P6/);
});

test("a format-only Timescale edit does not reset the zoom picked from the toolbar", () => {
  const patch = readLayoutPatch(form({
    "timescale.interval": DEFAULT_PRESENTATION.timescale.interval,
    "timescale.fontSize": "12",
    "timescale.textColor": "#445566",
  }), DEFAULT_PRESENTATION);
  assert.equal(patch.ganttScale, undefined);
  assert.equal(patch.presentation?.timescale.fontSize, 12);
});

test("the Timescale dialog no longer duplicates the toolbar scale control", () => {
  const html = renderLayoutDialogs(dialogOptions());
  assert.doesNotMatch(html, /name="ganttScale"/);
  assert.match(html, /set by the Gantt scale buttons/);
});

test("Timescale dialog persists the header format and derives the tick scale", () => {
  const patch = readLayoutPatch(form({
    "timescale.interval": "week-day",
    "timescale.lines": "3",
    "timescale.dateFormat": "ordinal",
    "timescale.type": "week-of-year",
    "timescale.ordinalStart": "2026-01-05",
    "timescale.ordinalInterval": "day",
    "timescale.fontSize": "13",
    "timescale.textColor": "#102030",
    "timescale.backgroundColor": "#e0e6ee",
  }), DEFAULT_PRESENTATION);
  assert.equal(patch.ganttScale, "day");
  const timescale = patch.presentation?.timescale;
  assert.equal(timescale?.interval, "week-day");
  assert.equal(timescale?.lines, 3);
  assert.equal(timescale?.dateFormat, "ordinal");
  assert.equal(timescale?.type, "week-of-year");
  assert.equal(timescale?.ordinalStart, "2026-01-05");
  assert.equal(timescale?.ordinalInterval, "day");
  assert.equal(timescale?.fontSize, 13);
  assert.equal(timescale?.textColor, "#102030");
  assert.equal(timescale?.backgroundColor, "#e0e6ee");
});

test("WBS level colours are read per level and kept independent", () => {
  const patch = readLayoutPatch(form({
    "wbs.color.0": "#112233",
    "wbs.color.2": "#445566",
  }), DEFAULT_PRESENTATION);
  const colors = patch.presentation?.wbs.levelColors ?? [];
  assert.equal(colors[0], "#112233");
  assert.equal(colors[1], DEFAULT_PRESENTATION.wbs.levelColors[1]);
  assert.equal(colors[2], "#445566");
  assert.equal(patch.presentation?.table.rowHeight, DEFAULT_PRESENTATION.table.rowHeight);
});

test("WBS band format reads its own font, ink, height and label flags", () => {
  const patch = readLayoutPatch(form({
    wbsFields: "1",
    "wbs.fontFamily": "cairo",
    "wbs.fontSize": "13",
    "wbs.inkMode": "custom",
    "wbs.textColor": "#102030",
    "wbs.rowHeight": "28",
    "wbs.label.title": "on",
    // Show ID/Code and Show Name are unchecked and therefore absent.
  }), DEFAULT_PRESENTATION);
  const wbs = patch.presentation?.wbs;
  assert.equal(wbs?.fontFamily, "cairo");
  assert.equal(wbs?.fontSize, 13);
  assert.equal(wbs?.inkMode, "custom");
  assert.equal(wbs?.textColor, "#102030");
  assert.equal(wbs?.rowHeight, 28);
  assert.deepEqual(wbs?.labels, { title: true, code: false, name: false });
  // The table presentation is untouched by a band-only change.
  assert.equal(wbs?.levelColors[0], DEFAULT_PRESENTATION.wbs.levelColors[0]);
  assert.equal(patch.presentation?.table.fontFamily, DEFAULT_PRESENTATION.table.fontFamily);
});

test("WBS chart colours and box template are read from the chart fieldset", () => {
  const patch = readLayoutPatch(form({
    wbsChartFields: "1",
    "wbs.chartBackColor": "#0a1a2a",
    "wbs.chartBoxColor": "#f0f0f0",
    "wbs.chartField.code": "on",
    "wbs.chartField.name": "on",
    "wbs.chartField.revision": "on",
    // Activities and Sequence are unticked, so they are absent from FormData.
  }), DEFAULT_PRESENTATION);
  const wbs = patch.presentation?.wbs;
  assert.equal(wbs?.chartBackColor, "#0a1a2a");
  assert.equal(wbs?.chartBoxColor, "#f0f0f0");
  // Every ticked type was already in the stored box, so the ticks only drop Sequence and the
  // remaining elements keep the order the stored box had.
  assert.deepEqual(wbs?.chartBoxTemplate, ["code", "name", "revision"]);
  // A chart-only change leaves the band format and the table alone.
  assert.deepEqual(wbs?.labels, DEFAULT_PRESENTATION.wbs.labels);
  assert.deepEqual(wbs?.levelColors, DEFAULT_PRESENTATION.wbs.levelColors);
  assert.equal(patch.presentation?.table.fontFamily, DEFAULT_PRESENTATION.table.fontFamily);

  // Unchecking every information type cannot blank the box: the stored template
  // survives, because a chart with no content is not a layout P6 can show. It survives in the
  // order Chart Box Template established (Help v26 pages.txt:29786, :29794-29795), not in the
  // vocabulary order, otherwise this fieldset would silently undo a Shift Up / Shift Down.
  const emptied = readLayoutPatch(form({ wbsChartFields: "1" }), {
    ...DEFAULT_PRESENTATION,
    wbs: { ...DEFAULT_PRESENTATION.wbs, chartBoxTemplate: ["activities", "code"] },
  });
  assert.deepEqual(emptied.presentation?.wbs.chartBoxTemplate, ["activities", "code"]);

  // A colour submitted without its fieldset still writes, and the template keeps
  // the stored value because no checkbox was reported.
  const colourOnly = readLayoutPatch(form({ "wbs.chartBoxColor": "#123456" }), DEFAULT_PRESENTATION);
  assert.equal(colourOnly.presentation?.wbs.chartBoxColor, "#123456");
  assert.deepEqual(colourOnly.presentation?.wbs.chartBoxTemplate, DEFAULT_PRESENTATION.wbs.chartBoxTemplate);
});

test("Chart Box Template dialog shows Help's controls over the stored box", () => {
  const html = renderLayoutDialogs(dialogOptions());
  const box = /<dialog[^>]*data-desktop-dialog="chart-box-template"[\s\S]*?<\/dialog>/.exec(html);
  assert.ok(box, "the dedicated Chart Box Template dialog must be rendered");
  const markup = box[0];
  // Field Name / Width / Height columns plus the Total Width read-out (pages.txt:29788-29791).
  assert.match(markup, /<th scope="col">Field Name<\/th>\s*<th scope="col">Width<\/th>\s*<th scope="col">Height<\/th>/);
  assert.match(markup, /<th scope="row">Total Width<\/th>/);
  // The default box holds code, name, sequence and revision, so Total Width is their sum and the
  // sample box is as wide as the widest of them (pages.txt:29791 and :29786).
  assert.equal(DEFAULT_PRESENTATION.wbs.chartBoxTemplate.join(","), "code,name,sequence,revision");
  assert.match(markup, /data-chart-box-total="428">428 px</);
  assert.match(markup, /data-chart-box-sample data-chart-box-sample-total="428" style="--cp-wbs-chart-width:184px"/);
  // One row per element in the stored order, each with its own size and its selection radio. The
  // Width and Height controls carry their element in the name (chartBoxWidth-code) because a group
  // of same-named controls is exactly what a browser reuses one remembered value for, so the name
  // beside the row is part of Help's per-element claim rather than an implementation detail.
  const rows = [...markup.matchAll(/data-chart-box-row="(\w+)"[\s\S]*?name="chartBoxWidth-\1" min="40" max="400" step="1" value="(\d+)"[\s\S]*?name="chartBoxHeight-\1" min="10" max="60" step="1" value="(\d+)"/g)];
  assert.deepEqual(rows.map((row) => [row[1], row[2], row[3]]), [
    ["code", "92", "14"],
    ["name", "184", "16"],
    ["sequence", "80", "14"],
    ["revision", "72", "14"],
  ]);
  const widthNames = [...markup.matchAll(/name="chartBoxWidth-([a-z]+)"/g)].map((match) => match[1]);
  assert.deepEqual(widthNames, DEFAULT_PRESENTATION.wbs.chartBoxTemplate);
  assert.equal(new Set(widthNames).size, widthNames.length, "two rows share one Width control name");
  const heightNames = [...markup.matchAll(/name="chartBoxHeight-([a-z]+)"/g)].map((match) => match[1]);
  assert.deepEqual(heightNames, DEFAULT_PRESENTATION.wbs.chartBoxTemplate);
  assert.match(markup, /<span class="cp-wbs-chart-line" data-chart-box-sample-line="sequence" style="width:80px;min-height:14px">/);
  // Add / Delete / Shift Up / Shift Down, each a real submit so the answer reaches the layout.
  for (const action of ["add", "delete", "shift-up", "shift-down"]) {
    assert.ok(
      markup.includes(`name="chartBoxAction" value="${action}" data-dialog-apply`),
      `the ${action} control must submit through the dialog apply path`,
    );
  }
  // Only the type that is not in the box can be added, and the first row arrives selected.
  assert.match(markup, /<select name="chartBoxAddField" data-chart-box-add-field>\s*<option value="activities">/);
  assert.doesNotMatch(markup, /<option value="code">/);
  assert.match(markup, /name="chartBoxSelected" value="code" checked/);
});

test("Chart Box Template reads a size by its row rather than by the order controls arrive", () => {
  // The dialog names each control for its element, so the row a number belongs to travels with the
  // number. The shared-name group is posted here too, deliberately wrong: a read that fell back to
  // positional order would flatten every element to 100x20, which is the defect CB-22's witness
  // caught on the running preview (the grid re-rendered after a Shift Down showing 72x14 on all five
  // rows while the layout route held each element's own size).
  const patched = readLayoutPatch(form({
    chartBoxEditor: "1",
    chartBoxField: ["code", "name", "sequence", "revision"],
    chartBoxWidth: ["100", "100", "100", "100"],
    chartBoxHeight: ["20", "20", "20", "20"],
    "chartBoxHeight-revision": "14",
    "chartBoxWidth-revision": "72",
    "chartBoxWidth-name": "184",
    "chartBoxHeight-name": "16",
    "chartBoxWidth-code": "92",
    "chartBoxHeight-code": "14",
    "chartBoxWidth-sequence": "80",
    "chartBoxHeight-sequence": "14",
    chartBoxSelected: "code",
    chartBoxAction: "shift-down",
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(patched.presentation?.wbs.chartBoxTemplate, ["name", "code", "sequence", "revision"]);
  // Every stored element keeps its own number, including the type that is in the size map but not in
  // this submit's rows - a positional read would have flattened the posted four to 100x20.
  assert.deepEqual(patched.presentation?.wbs.chartBoxSizes, {
    code: { width: 92, height: 14 },
    name: { width: 184, height: 16 },
    activities: { width: 104, height: 14 },
    sequence: { width: 80, height: 14 },
    revision: { width: 72, height: 14 },
  });
});

test("Chart Box Template writes order, sizes and membership back to the layout", () => {
  const rowsOf = (template: string[], widths: string[], heights: string[]) => ({
    chartBoxEditor: "1",
    chartBoxField: template,
    chartBoxWidth: widths,
    chartBoxHeight: heights,
  });

  // Shift Down moves the selected element one place, and the untouched elements keep their size.
  const shifted = readLayoutPatch(form({
    ...rowsOf(["code", "name", "sequence", "revision"], ["92", "184", "80", "72"], ["14", "16", "14", "14"]),
    chartBoxSelected: "code",
    chartBoxAction: "shift-down",
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(shifted.presentation?.wbs.chartBoxTemplate, ["name", "code", "sequence", "revision"]);
  assert.deepEqual(shifted.presentation?.wbs.chartBoxSizes.code, { width: 92, height: 14 });

  // Shift Up at the top of the list is a no-op rather than a wrap-around, because Help documents
  // a shift, not a rotation (pages.txt:29794).
  const atTop = readLayoutPatch(form({
    ...rowsOf(["code", "name", "sequence"], ["92", "184", "80"], ["14", "16", "14"]),
    chartBoxSelected: "code",
    chartBoxAction: "shift-up",
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(atTop.presentation?.wbs.chartBoxTemplate, ["code", "name", "sequence"]);

  // Add appends the information type at the end of the box, which is where the Sample Box shows it.
  const added = readLayoutPatch(form({
    ...rowsOf(["code", "name"], ["92", "184"], ["14", "16"]),
    chartBoxSelected: "name",
    chartBoxAction: "add",
    chartBoxAddField: "activities",
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(added.presentation?.wbs.chartBoxTemplate, ["code", "name", "activities"]);
  assert.deepEqual(added.presentation?.wbs.chartBoxSizes.activities, DEFAULT_CHART_BOX_SIZES.activities);
  // Adding a type that is already in the box cannot duplicate it.
  const doubled = readLayoutPatch(form({
    ...rowsOf(["code", "name"], ["92", "184"], ["14", "16"]),
    chartBoxSelected: "code",
    chartBoxAction: "add",
    chartBoxAddField: "code",
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(doubled.presentation?.wbs.chartBoxTemplate, ["code", "name"]);

  // Delete removes the selected element only, and a single-element box refuses to go empty.
  const deleted = readLayoutPatch(form({
    ...rowsOf(["code", "name", "sequence"], ["92", "184", "80"], ["14", "16", "14"]),
    chartBoxSelected: "name",
    chartBoxAction: "delete",
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(deleted.presentation?.wbs.chartBoxTemplate, ["code", "sequence"]);
  const lastOne = readLayoutPatch(form({
    ...rowsOf(["sequence"], ["80"], ["14"]),
    chartBoxSelected: "sequence",
    chartBoxAction: "delete",
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(lastOne.presentation?.wbs.chartBoxTemplate, ["sequence"]);

  // Width and Height reach the stored box, out-of-range values are clamped, and a plain OK-style
  // submit keeps the order it was shown in.
  const sized = readLayoutPatch(form({
    ...rowsOf(["revision", "code"], ["5000", "10"], ["2", "900"]),
  }), DEFAULT_PRESENTATION);
  assert.deepEqual(sized.presentation?.wbs.chartBoxTemplate, ["revision", "code"]);
  assert.deepEqual(sized.presentation?.wbs.chartBoxSizes.revision, {
    width: CHART_BOX_WIDTH_LIMITS.max,
    height: CHART_BOX_HEIGHT_LIMITS.min,
  });
  assert.deepEqual(sized.presentation?.wbs.chartBoxSizes.code, {
    width: CHART_BOX_WIDTH_LIMITS.min,
    height: CHART_BOX_HEIGHT_LIMITS.max,
  });

  // The dialog edits presentation only: no row height is written and the table keeps its
  // stored typeface.
  assert.equal(sized.rowHeight, undefined);
  assert.equal(sized.presentation?.table.fontFamily, DEFAULT_PRESENTATION.table.fontFamily);
});

test("WBS band reset restores only the band format", () => {
  const patch = readLayoutPatch(form({
    wbsFields: "1",
    "wbs.color.0": "#112233",
    "wbs.fontFamily": "cairo",
    "wbs.fontSize": "15",
    "wbs.inkMode": "custom",
    "wbs.textColor": "#102030",
    "wbs.rowHeight": "33",
    "wbs.label.title": "on",
    "wbs.label.name": "on",
    wbsReset: "1",
    // Another section submitted at the same time must survive the reset.
    "timescale.interval": "week-day",
  }), DEFAULT_PRESENTATION);
  const wbs = patch.presentation?.wbs;
  assert.deepEqual(wbs?.labels, DEFAULT_PRESENTATION.wbs.labels);
  assert.equal(wbs?.fontFamily, DEFAULT_PRESENTATION.wbs.fontFamily);
  assert.equal(wbs?.fontSize, DEFAULT_PRESENTATION.wbs.fontSize);
  assert.equal(wbs?.inkMode, DEFAULT_PRESENTATION.wbs.inkMode);
  assert.equal(wbs?.rowHeight, DEFAULT_PRESENTATION.wbs.rowHeight);
  assert.deepEqual(wbs?.levelColors, DEFAULT_PRESENTATION.wbs.levelColors);
  assert.equal(patch.presentation?.timescale.interval, "week-day");
});

test("Timescale and User Preferences dialogs expose the persisted controls", () => {
  const html = renderLayoutDialogs(dialogOptions());
  assert.match(html, /name="timescale.interval"[\s\S]*?value="quarter-month" selected/);
  assert.match(html, /name="timescale.lines"/);
  assert.match(html, /name="timescale.dateFormat"/);
  assert.match(html, /name="timescale.ordinalInterval"/);
  assert.match(html, /name="timescale.textColor" value="#000000"/);
  assert.match(html, /name="wbs.color.0" value="#0000ff"/);
  assert.match(html, /name="wbs.color.5" value="#d9b3ff"/);
  assert.match(html, /name="wbs.fontFamily"/);
  assert.match(html, /name="wbs.fontSize"/);
  assert.match(html, /name="wbs.inkMode"/);
  assert.match(html, /name="wbs.rowHeight"/);
  assert.match(html, /name="wbs.label.title"/);
  assert.match(html, /name="wbs.label.code" checked/);
  assert.match(html, /name="wbs.label.name" checked/);
  assert.match(html, /name="wbsReset" value="1" data-dialog-reset/);
  assert.match(html, /Reset band format/);
  assert.match(html, /Fiscal year, shift and hour intervals are not rendered/);
});

test("the WBS chart fieldset renders the colours and the box template P6 offers", () => {
  const html = renderLayoutDialogs(dialogOptions());
  assert.match(html, /<legend>WBS chart format<\/legend>/);
  assert.match(html, /name="wbsChartFields" value="1"/);
  assert.match(html, /name="wbs\.chartBackColor" value="#ffffff"/);
  assert.match(html, /name="wbs\.chartBoxColor" value="#ffffff"/);
  // Every information type is offered; the ones in the default template arrive ticked.
  for (const field of ["code", "name", "activities", "sequence", "revision"]) {
    assert.match(html, new RegExp(`name="wbs\\.chartField\\.${field}"`));
  }
  assert.match(html, /name="wbs\.chartField\.code" checked/);
  assert.match(html, /name="wbs\.chartField\.name" checked/);
  assert.match(html, /name="wbs\.chartField\.sequence" checked/);
  assert.match(html, /name="wbs\.chartField\.revision" checked/);
  assert.match(html, /name="wbs\.chartField\.activities"(?! checked)/);

  // A stored layout drives the controls instead of the defaults.
  const stored = renderLayoutDialogs(dialogOptions({
    presentation: {
      ...DEFAULT_PRESENTATION,
      wbs: {
        ...DEFAULT_PRESENTATION.wbs,
        chartBackColor: "#102030",
        chartBoxColor: "#abcdef",
        chartBoxTemplate: ["name", "activities"],
      },
    },
  }));
  assert.match(stored, /name="wbs\.chartBackColor" value="#102030"/);
  assert.match(stored, /name="wbs\.chartBoxColor" value="#abcdef"/);
  assert.match(stored, /name="wbs\.chartField\.name" checked/);
  assert.match(stored, /name="wbs\.chartField\.activities" checked/);
  assert.match(stored, /name="wbs\.chartField\.code"(?! checked)/);
});


test("Bar Styles exposes an independent editor for every bar kind", () => {
  const html = renderLayoutDialogs(dialogOptions());
  for (const kind of ["task", "critical", "summary", "milestone", "progress", "actual", "baseline"]) {
    assert.match(html, new RegExp(`data-bar-style="${kind}"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.bodyColor"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.bodyShape"`));
    // Help p.13 step 6 gives each of the three pattern fields its own control.
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.pattern"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.startPattern"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.finishPattern"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.filter"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.row"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.labelField"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.labelPosition"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.showWhenCollapsed"`));
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.showForGroupingBands"`));
  }
  // Baseline dates are absent in this fixture, so that editor is explicitly
  // unavailable instead of pretending to draw a bar without data.
  assert.match(html, /No baseline dates are loaded/);
  assert.match(html, /data-bar-style="baseline"[^>]*>\s*<summary[\s\S]*?disabled/);
  // The shading switch defaults on and belongs to the shared Gantt options,
  // not to an individual bar's Bar Settings.
  assert.match(html, /name="gantt\.showCalendarNonWorkingTime" checked/);
  assert.match(html, /Show calendar non-working time/);
});

test("bar styles are read independently and keep unrelated styles untouched", () => {
  const previous = DEFAULT_PRESENTATION;
  const patch = readLayoutPatch(form({
    "bar.task.height": "18",
    "bar.task.bodyShape": "diamond",
    "bar.task.bodyColor": "#123456",
    "bar.task.labelField": "activity-name",
    "bar.task.labelPosition": "right",
  }), previous);
  const task = patch.presentation?.bars.task;
  assert.equal(task?.height, 18);
  assert.equal(task?.bodyShape, "diamond");
  assert.equal(task?.bodyColor, "#123456");
  assert.equal(task?.labelField, "activity-name");
  assert.equal(task?.labelPosition, "right");
  assert.deepEqual(patch.presentation?.bars.critical, previous.bars.critical);
});

test("the three pattern selects are read independently per bar kind", () => {
  const patch = readLayoutPatch(form({
    "bar.task.filter": "task",
    "bar.task.pattern": "striped",
    "bar.task.startPattern": "hatched",
    "bar.task.finishPattern": "outline",
  }), DEFAULT_PRESENTATION);
  assert.equal(patch.presentation?.bars.task.pattern, "striped");
  assert.equal(patch.presentation?.bars.task.startPattern, "hatched");
  assert.equal(patch.presentation?.bars.task.finishPattern, "outline");
  // Posting only the endpoint field leaves the body pattern on its stored value.
  const onlyStart = readLayoutPatch(form({ "bar.critical.filter": "critical", "bar.critical.startPattern": "outline" }), DEFAULT_PRESENTATION);
  assert.equal(onlyStart.presentation?.bars.critical.startPattern, "outline");
  assert.equal(onlyStart.presentation?.bars.critical.pattern, "solid");
  assert.equal(onlyStart.presentation?.bars.critical.finishPattern, "solid");
  // A bar the form never posts keeps its whole stored style.
  assert.deepEqual(onlyStart.presentation?.bars.milestone, DEFAULT_PRESENTATION.bars.milestone);
});

test("a hidden bar remains hidden when its editor row is absent from the form", () => {
  const patch = readLayoutPatch(form({ "bar.task.height": "10" }), DEFAULT_PRESENTATION);
  assert.equal(patch.presentation?.bars.task.visible, false);
});

test("Bar Settings reads the calendar nonwork necking toggle per bar", () => {
  const off = readLayoutPatch(form({ "bar.task.filter": "task" }), DEFAULT_PRESENTATION);
  assert.equal(off.presentation?.bars.task.necking, false);
  const on = readLayoutPatch(form({ "bar.critical.filter": "critical", "bar.critical.necking": "on" }), DEFAULT_PRESENTATION);
  assert.equal(on.presentation?.bars.critical.necking, true);
});

test("Bar Settings persists the collapsed and grouping-band toggles per bar", () => {
  const patch = readLayoutPatch(form({
    "bar.task.filter": "task",
    "bar.task.showWhenCollapsed": "on",
    "bar.task.showForGroupingBands": "on",
  }), DEFAULT_PRESENTATION);
  assert.equal(patch.presentation?.bars.task.showWhenCollapsed, true);
  assert.equal(patch.presentation?.bars.task.showForGroupingBands, true);
  // Other kinds keep their previous flags; the form only owns the kinds it posts.
  assert.equal(patch.presentation?.bars.summary.showForGroupingBands, true);
  assert.equal(patch.presentation?.bars.critical.showWhenCollapsed, false);

  // Unchecking the summary flag is an explicit product choice, not a fall-back.
  const cleared = readLayoutPatch(form({
    "bar.summary.filter": "summary",
    "bar.summary.bodyColor": "#000000",
  }), DEFAULT_PRESENTATION);
  assert.equal(cleared.presentation?.bars.summary.showForGroupingBands, false);
});

test("Gantt chart options persist labels, legend, sight lines and lines", () => {
  const patch = readLayoutPatch(form({
    "gantt.showBarLabels": "on",
    "gantt.labelFontSize": "13",
    "gantt.labelColor": "#223344",
    "gantt.showCalendarNonWorkingTime": "on",
    "gantt.legend.visible": "on",
    "gantt.legend.position": "top",
    "gantt.sightLines.beforeSummaries": "on",
    "gantt.sightLines.rowInterval": "4",
    "gantt.sightLines.minorVertical": "on",
    "gantt.dataDateLine.visible": "on",
    "gantt.dataDateLine.style": "dashed",
    "gantt.dataDateLine.thickness": "3",
    "gantt.dataDateLine.color": "#00aa55",
    "gantt.progressLine.visible": "on",
    "gantt.progressLine.thickness": "2",
    "gantt.progressLine.color": "#ff8800",
  }), DEFAULT_PRESENTATION);
  const gantt = patch.presentation?.gantt;
  assert.equal(gantt?.showBarLabels, true);
  assert.equal(gantt?.labelFontSize, 13);
  assert.equal(gantt?.labelColor, "#223344");
  assert.equal(gantt?.showCalendarNonWorkingTime, true);
  assert.deepEqual(gantt?.legend, { visible: true, position: "top" });
  assert.deepEqual(gantt?.sightLines, { beforeSummaries: true, rowInterval: 4, minorVertical: true });
  assert.deepEqual(gantt?.dataDateLine, { visible: true, style: "dashed", thickness: 3, color: "#00aa55" });
  assert.deepEqual(gantt?.progressLine, { visible: true, thickness: 2, color: "#ff8800" });
});

test("calendar non-working shading is an independent Bars display switch", () => {
  // Hiding the shading layer must not touch bar styles or other Gantt options.
  const off = readLayoutPatch(form({
    "gantt.showBarLabels": "on",
    "gantt.labelFontSize": "10",
    "gantt.labelColor": "#000000",
  }), DEFAULT_PRESENTATION);
  assert.equal(off.presentation?.gantt.showCalendarNonWorkingTime, false);
  assert.equal(off.presentation?.gantt.labelFontSize, 10);
  // Every bar style keeps its saved values; the switch only added one flag.
  assert.deepEqual(off.presentation?.bars.task, DEFAULT_PRESENTATION.bars.task);
  const on = readLayoutPatch(form({
    "gantt.showCalendarNonWorkingTime": "on",
    "gantt.labelFontSize": "10",
  }), DEFAULT_PRESENTATION);
  assert.equal(on.presentation?.gantt.showCalendarNonWorkingTime, true);
});

test("a disabled Data Date fieldset keeps the saved line settings", () => {
  const previous = normalizePresentation({
    gantt: { dataDateLine: { visible: true, style: "dotted", thickness: 2, color: "#112233" } },
  });
  const patch = readLayoutPatch(form({
    "gantt.legend.visible": "on",
    "gantt.legend.position": "bottom",
    "gantt.progressLine.thickness": "1",
    "gantt.progressLine.color": "#7030a0",
  }), previous);
  assert.deepEqual(patch.presentation?.gantt.dataDateLine, previous.gantt.dataDateLine);
  assert.equal(patch.presentation?.gantt.legend.visible, true);
});

test("Gantt chart options clamp out-of-range values and reject invalid colours", () => {
  const patch = readLayoutPatch(form({
    "gantt.labelFontSize": "40",
    "gantt.labelColor": "purple",
    "gantt.sightLines.rowInterval": "99",
    "gantt.dataDateLine.style": "dashed",
    "gantt.dataDateLine.thickness": "0",
    "gantt.progressLine.thickness": "0",
  }), DEFAULT_PRESENTATION);
  const gantt = patch.presentation?.gantt;
  assert.equal(gantt?.labelFontSize, 16);
  assert.equal(gantt?.labelColor, DEFAULT_PRESENTATION.gantt.labelColor);
  assert.equal(gantt?.sightLines.rowInterval, 10);
  assert.equal(gantt?.dataDateLine.thickness, 1);
  assert.equal(gantt?.progressLine.thickness, 1);
});

test("Gantt chart options render with an honest Data Date state", () => {
  const withoutDate = renderLayoutDialogs(dialogOptions());
  assert.match(withoutDate, /data-gantt-options/);
  assert.match(withoutDate, /name="gantt\.showBarLabels"/);
  assert.match(withoutDate, /name="gantt\.legend\.position"/);
  assert.match(withoutDate, /name="gantt\.sightLines\.rowInterval"/);
  assert.match(withoutDate, /name="gantt\.progressLine\.color"/);
  assert.match(withoutDate, /This project&#39;s read model exposes no Data Date/);
  assert.match(withoutDate, /<fieldset class="cp-dialog-group" disabled>\s*<legend>Data Date line/);

  const withDate = renderLayoutDialogs(dialogOptions({ dataDate: "2026-09-03" }));
  assert.match(withDate, /The line marks the project Data Date \(2026-09-03\)/);
  assert.match(withDate, /<fieldset class="cp-dialog-group">\s*<legend>Data Date line/);
  assert.match(withDate, /name="gantt\.dataDateLine\.style"/);
});

test("every bar editor exposes the necking checkbox", () => {
  const html = renderLayoutDialogs(dialogOptions());
  for (const kind of ["task", "critical", "summary", "milestone", "progress", "actual", "baseline"]) {
    assert.match(html, new RegExp(`name="bar\\.${kind}\\.necking"`));
  }
});

test("a dialog without numeric fields does not reset visual preferences", () => {
  const patch = readLayoutPatch(form({ groupBy: "wbs", sortColumnId: "name", sortDirection: "asc" }));
  assert.equal(patch.groupBy, "wbs");
  assert.equal(patch.sortColumnId, "name");
  assert.equal(patch.rowHeight, undefined);
  assert.equal(patch.fontSize, undefined);
  assert.equal(patch.barHeight, undefined);
  assert.equal(patch.presentation, undefined);
});

test("Group and Sort exposes three ordered sort levels and reads them in order", () => {
  const html = renderLayoutDialogs(dialogOptions({
    sortColumns: [{ id: "name", label: "Activity Name" }, { id: "progress", label: "Progress" }],
    sortLevels: [
      { columnId: "name", direction: "desc" },
      { columnId: "progress", direction: "asc" },
    ],
  }));
  for (const index of [0, 1, 2]) {
    assert.match(html, new RegExp(`name="sort\\.field\\.${index}"`));
    assert.match(html, new RegExp(`name="sort\\.direction\\.${index}"`));
  }
  assert.match(html, /name="sort\.field\.0"[\s\S]*?<option value="name" selected>/);
  assert.match(html, /name="sort\.field\.1"[\s\S]*?<option value="progress" selected>/);

  const patch = readLayoutPatch(form({
    "sort.field.0": "name",
    "sort.direction.0": "desc",
    "sort.field.1": "progress",
    "sort.direction.1": "asc",
    "sort.field.2": "",
  }));
  assert.deepEqual(patch.sortLevels, [
    { columnId: "name", direction: "desc" },
    { columnId: "progress", direction: "asc" },
  ]);
  assert.equal(patch.sortColumnId, "name");
  assert.equal(patch.sortDirection, "desc");
});

test("default layout patch keeps the professional compact defaults", () => {
  const defaults = defaultLayoutPatch();
  assert.equal(defaults.rowHeight, 18);
  assert.equal(defaults.fontSize, 11);
  assert.equal(defaults.rowHeightMode, "fixed");
  assert.equal(defaults.showIcons, true);
  assert.equal(defaults.lineNumbers, false);
  assert.deepEqual(defaults.presentation, DEFAULT_PRESENTATION);
  assert.equal(defaults.groupBy, "wbs");
  assert.equal(defaults.ganttScale, "month");
});

test("Filters dialog exposes the version 26 list, scope categories and actions", () => {
  const html = renderLayoutDialogs(dialogOptions());
  assert.match(html, /data-desktop-dialog="filters"/);
  assert.match(html, /name="filterAllActivities"/);
  assert.match(html, /name="filterCombine" value="all"/);
  assert.match(html, /name="filterCombine" value="any"/);
  assert.match(html, /name="filterApplyMode" value="replace"/);
  assert.match(html, /name="filterApplyMode" value="highlight"/);
  assert.match(html, /name="filterSelected" value="builtin:in-progress"/);
  assert.match(html, /name="filterSelected" value="builtin:completed"/);
  assert.match(html, /name="filterSelected" value="builtin:critical"/);
  assert.match(html, /data-filter-group="default"/);
  assert.match(html, /data-filter-group="global"/);
  assert.match(html, /data-filter-group="layout"/);
  assert.match(html, /data-filter-group="user"/);
  assert.match(html, /data-filter-new/);
  assert.match(html, /data-filter-modify/);
  for (const action of ["apply", "delete", "cut", "copy", "duplicate", "paste", "make-global", "copy-as-layout"]) {
    assert.match(html, new RegExp(`name="filterAction" value="${action}"`));
  }
  assert.match(html, /data-filter-cut/);
  assert.match(html, /data-filter-clear/);
  assert.match(html, /name="filterName"/);
  assert.match(html, /name="filterScope"/);
  assert.match(html, /name="filterMatch"/);
  assert.match(html, /name="filterEditingId"/);
  for (let index = 0; index < 2; index += 1) {
    assert.match(html, new RegExp(`name="filter\\.field\\.${index}"`));
    assert.match(html, new RegExp(`name="filter\\.operator\\.${index}"`));
    assert.match(html, new RegExp(`name="filter\\.value\\.${index}"`));
    assert.match(html, new RegExp(`name="filter\\.high\\.${index}"`));
  }
  assert.match(html, /data-filter-row-add/);
  assert.match(html, /data-filter-optimize/);
  assert.match(html, /data-filter-optimize-status/);
  assert.match(html, /data-filter-high/);
  assert.match(html, /data-filter-preview/);
  assert.match(html, /id="cp-filter-date-tokens"/);
  assert.match(html, /data-filter-field-type="text"/);
  assert.match(html, /does not contain/);
  assert.match(html, /data-filter-row-move="up"/);
  assert.match(html, /data-filter-row-remove/);
});

test("checking predefined filters applies every checked filter", () => {
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: ["builtin:completed", "builtin:critical"],
    filterCombine: "any",
    filterApplyMode: "highlight",
  }), DEFAULT_PRESENTATION);
  const filters = patch.presentation?.filters;
  assert.deepEqual(filters?.selectedIds, ["builtin:completed", "builtin:critical"]);
  assert.equal(filters?.activeId, "builtin:completed");
  assert.equal(filters?.combine, "any");
  assert.equal(filters?.applyMode, "highlight");
  assert.equal(filters?.allActivities, false);
  assert.equal(filters?.saved.length, 0);
});

test("All Activities clears the visible selection without deleting filters", () => {
  const previous = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:civil-open",
        name: "Civil open",
        match: "all" as const,
        scope: "layout" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:civil-open",
      selectedIds: ["custom:civil-open"],
    },
  };
  const patch = readLayoutPatch(form({ filterList: "v26", filterAllActivities: "on" }), previous);
  assert.equal(patch.presentation?.filters.allActivities, true);
  assert.deepEqual(patch.presentation?.filters.selectedIds, ["custom:civil-open"]);
});

test("All Activities wins over a loaded builder draft", () => {
  const previous = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:civil-open",
        name: "Civil open",
        match: "all" as const,
        scope: "layout" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:civil-open",
      selectedIds: ["custom:civil-open"],
    },
  };
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterAllActivities: "on",
    filterName: "Civil open",
    filterEditingId: "custom:civil-open",
    "filter.field.0": "wbs",
    "filter.operator.0": "contains",
    "filter.value.0": "Civil",
  }), previous);
  assert.equal(patch.presentation?.filters.allActivities, true);
  assert.deepEqual(patch.presentation?.filters.selectedIds, ["custom:civil-open"]);
  assert.equal(patch.presentation?.filters.saved.length, 1);
});

test("a custom filter is saved with its category and becomes selected", () => {
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterName: "Civil open",
    filterScope: "global",
    filterMatch: "all",
    "filter.field.0": "wbs",
    "filter.operator.0": "contains",
    "filter.value.0": "Civil",
    "filter.field.1": "activity_status",
    "filter.operator.1": "not-equals",
    "filter.value.1": "Completed",
  }), DEFAULT_PRESENTATION);
  const filters = patch.presentation?.filters;
  assert.equal(filters?.activeId, "custom:civil-open");
  assert.equal(filters?.saved.length, 1);
  assert.equal(filters?.saved[0].scope, "global");
  assert.equal(filters?.saved[0].criteria.length, 2);
  assert.deepEqual(filters?.selectedIds, ["custom:civil-open"]);
});

test("Modify keeps the saved filter id instead of creating a duplicate", () => {
  const previous = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:civil-open",
        name: "Civil open",
        match: "all" as const,
        scope: "layout" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:civil-open",
      selectedIds: ["custom:civil-open"],
    },
  };
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "custom:civil-open",
    filterEditingId: "custom:civil-open",
    filterName: "Civil open",
    filterScope: "layout",
    filterMatch: "all",
    "filter.field.0": "wbs",
    "filter.operator.0": "contains",
    "filter.value.0": "Civil works",
  }), previous);
  const filters = patch.presentation?.filters;
  assert.equal(filters?.saved.length, 1);
  assert.equal(filters?.saved[0].id, "custom:civil-open");
  assert.equal(filters?.saved[0].criteria[0].value, "Civil works");
});

test("choosing a predefined filter applies it without creating a custom filter (legacy payload)", () => {
  const patch = readLayoutPatch(form({
    filterActiveId: "builtin:completed",
    filterName: "",
    filterMatch: "all",
    "filter.field.0": "wbs",
    "filter.operator.0": "contains",
    "filter.value.0": "",
  }), DEFAULT_PRESENTATION);
  assert.equal(patch.presentation?.filters.activeId, "builtin:completed");
  assert.equal(patch.presentation?.filters.saved.length, 0);
});

test("the active saved filter can be deleted from the dialog", () => {
  const saved = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:civil-open",
        name: "Civil open",
        match: "all" as const,
        scope: "layout" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:civil-open",
    },
  };
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "custom:civil-open",
    filterAction: "delete",
  }), saved);
  assert.equal(patch.presentation?.filters.activeId, null);
  assert.equal(patch.presentation?.filters.saved.length, 0);
});

test("Delete refuses default filters", () => {
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "builtin:critical",
    filterAction: "delete",
  }), DEFAULT_PRESENTATION);
  // The selection still applies; the default filter itself is never removed.
  assert.equal(patch.presentation?.filters.selectedIds?.[0], "builtin:critical");
  assert.equal(patch.presentation?.filters.saved.length, 0);
});

test("Make Global converts a layout filter and Copy as Layout adds a layout copy", () => {
  const layoutFilter = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:civil-open",
        name: "Civil open",
        match: "all" as const,
        scope: "layout" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:civil-open",
      selectedIds: ["custom:civil-open"],
    },
  };
  const global = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "custom:civil-open",
    filterAction: "make-global",
  }), layoutFilter).presentation?.filters;
  assert.equal(global?.saved[0].scope, "global");

  const copy = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "builtin:critical",
    filterAction: "copy-as-layout",
  }), DEFAULT_PRESENTATION).presentation?.filters;
  assert.equal(copy?.saved.length, 1);
  assert.equal(copy?.saved[0].scope, "layout");
  assert.equal(copy?.saved[0].criteria[0].fieldId, "is_critical");
  assert.deepEqual(copy?.selectedIds, [copy?.saved[0].id]);
});

test("Duplicate stores a second copy and selects it", () => {
  const previous = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:civil-open",
        name: "Civil open",
        match: "all" as const,
        scope: "global" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:civil-open",
      selectedIds: ["custom:civil-open"],
    },
  };
  const duplicated = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "custom:civil-open",
    filterAction: "duplicate",
  }), previous).presentation?.filters;
  assert.equal(duplicated?.saved.length, 2);
  assert.equal(duplicated?.saved[0].name, "Civil open (copy)");
  assert.equal(duplicated?.saved[0].scope, "global");
  assert.deepEqual(duplicated?.saved[0].criteria, previous.filters.saved[0].criteria);
  assert.deepEqual(duplicated?.selectedIds, [duplicated?.saved[0].id]);
});

test("Copy and Paste move a filter into the chosen category", () => {  const previous = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:civil-open",
        name: "Civil open",
        match: "all" as const,
        scope: "layout" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:civil-open",
      selectedIds: ["custom:civil-open"],
    },
  };
  const copied = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "custom:civil-open",
    filterAction: "copy",
  }), previous);
  // Copy alone only fills the clipboard, so the layout is unchanged.
  assert.equal(copied.presentation, undefined);
  const pasted = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "custom:civil-open",
    filterAction: "paste",
    filterScope: "global",
  }), previous);
  const filters = pasted.presentation?.filters;
  assert.equal(filters?.saved.length, 2);
  assert.equal(filters?.saved[0].scope, "global");
  assert.equal(filters?.saved[0].name, "Civil open");
  assert.deepEqual(filters?.selectedIds, [filters?.saved[0].id]);
});

test("Cut removes a saved filter and Paste restores it from the session clipboard", () => {
  const previous = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:cut-reorder",
        name: "Cut reorder",
        match: "all" as const,
        scope: "global" as const,
        criteria: [{ fieldId: "wbs" as const, operator: "contains" as const, value: "Civil" }],
      }],
      activeId: "custom:cut-reorder",
      selectedIds: ["custom:cut-reorder"],
    },
  };
  const cut = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "custom:cut-reorder",
    filterAction: "cut",
  }), previous);
  assert.equal(cut.presentation?.filters.saved.length, 0);
  assert.equal(cut.presentation?.filters.activeId, null);
  const pasted = readLayoutPatch(form({
    filterList: "v26",
    filterAction: "paste",
    filterScope: "layout",
  }), cut.presentation ?? previous);
  const filters = pasted.presentation?.filters;
  assert.equal(filters?.saved.length, 1);
  assert.equal(filters?.saved[0].name, "Cut reorder");
  assert.equal(filters?.saved[0].scope, "layout");
  assert.deepEqual(filters?.saved[0].criteria, previous.filters.saved[0].criteria);
});

test("Cut refuses a default filter", () => {
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterSelected: "builtin:critical",
    filterAction: "cut",
  }), DEFAULT_PRESENTATION);
  // The default filter stays selected and the saved list is untouched.
  assert.equal(patch.presentation?.filters.selectedIds?.[0], "builtin:critical");
  assert.equal(patch.presentation?.filters.saved.length, 0);
});

test("Cut, Delete and Modify stay disabled for a default filter and enable for a saved filter", () => {
  const builtin = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [],
      activeId: "builtin:critical",
      selectedIds: ["builtin:critical"],
    },
  };
  const builtinHtml = renderLayoutDialogs(dialogOptions({ presentation: builtin }));
  const builtinCut = /<button[^>]*data-filter-cut[^>]*>/u.exec(builtinHtml)?.[0] ?? "";
  const builtinDelete = /<button[^>]*name="filterAction" value="delete"[^>]*>/u.exec(builtinHtml)?.[0] ?? "";
  const builtinModify = /<button[^>]*data-filter-modify[^>]*>/u.exec(builtinHtml)?.[0] ?? "";
  for (const [name, markup] of [["cut", builtinCut], ["delete", builtinDelete], ["modify", builtinModify]] as const) {
    assert.match(markup, /disabled/u, `${name} must be disabled for a default filter`);
    assert.match(markup, /title="Default filters are read-only/u, `${name} must explain why it is disabled`);
  }

  const saved = {
    ...DEFAULT_PRESENTATION,
    filters: {
      saved: [{
        id: "custom:manage-me",
        name: "Manage me",
        match: "all" as const,
        scope: "layout" as const,
        criteria: [{ fieldId: "is_critical" as const, operator: "equals" as const, value: "true" }],
      }],
      activeId: "custom:manage-me",
      selectedIds: ["custom:manage-me"],
    },
  };
  const savedHtml = renderLayoutDialogs(dialogOptions({ presentation: saved }));
  const savedCut = /<button[^>]*data-filter-cut[^>]*>/u.exec(savedHtml)?.[0] ?? "";
  assert.doesNotMatch(savedCut, /disabled/u);
});

test("a filter draft reads dynamic criterion rows, their order and the high value", () => {
  const patch = readLayoutPatch(form({
    filterList: "v26",
    filterName: "Lookahead",
    filterScope: "layout",
    filterMatch: "all",
    "filter.field.0": "start",
    "filter.operator.0": "within-range",
    "filter.value.0": "CD",
    "filter.high.0": "CD+6w",
    "filter.field.2": "progress",
    "filter.operator.2": "less-than",
    "filter.value.2": "100",
  }), DEFAULT_PRESENTATION);
  const saved = patch.presentation?.filters.saved ?? [];
  assert.equal(saved.length, 1);
  assert.equal(saved[0].name, "Lookahead");
  assert.deepEqual(saved[0].criteria, [
    { fieldId: "start", operator: "within-range", value: "CD", highValue: "CD+6w" },
    { fieldId: "progress", operator: "less-than", value: "100" },
  ]);
  assert.equal(saved[0].match, "all");
  assert.equal(saved[0].scope, "layout");
});

test("criterion rows render typed operators, the High value column and local row actions", () => {
  const range = filterCriterionRowMarkup(2, "fa", { fieldId: "start", operator: "within-range", value: "CD", highValue: "CF" });
  assert.match(range, /data-filter-row="2"/);
  assert.match(range, /data-filter-field-type="date"/);
  assert.match(range, /name="filter\.field\.2"/);
  assert.match(range, /name="filter\.high\.2"[^>]*value="CF"/);
  assert.match(range, /list="cp-filter-date-tokens"/);
  assert.match(range, /در بازهٔ/);
  assert.match(range, /data-filter-row-move="up"/);
  assert.match(range, /data-filter-row-remove/);
  assert.doesNotMatch(range, /name="filter\.high\.2"[^>]* hidden/);

  const text = filterCriterionRowMarkup(0, "en");
  assert.match(text, /data-filter-field-type="text"/);
  assert.match(text, /does not contain/);
  assert.doesNotMatch(text, /is within range of/);
  assert.doesNotMatch(text, /data-filter-join(?![^>]*hidden)/);
});

test("list parameters render a value picker instead of a free-text box", () => {
  const status = filterCriterionRowMarkup(1, "en", {
    fieldId: "activity_status", operator: "equals", value: "In Progress",
  });
  assert.match(status, /data-filter-field-type="choice"/);
  assert.match(status, /<select name="filter\.value\.1" data-filter-choice/);
  assert.match(status, /<option value="In Progress" selected>In Progress<\/option>/);
  assert.match(status, /<option value="Not Started">Not Started<\/option>/);
  assert.doesNotMatch(status, /<input[^>]*name="filter\.value\.1"/);

  const type = filterCriterionRowMarkup(0, "en", {
    fieldId: "activity_type", operator: "equals", value: "Start Milestone",
  });
  assert.match(type, /<option value="WBS Summary">WBS Summary<\/option>/);
  assert.match(type, /<option value="Start Milestone" selected>/);

  const critical = filterCriterionRowMarkup(0, "en", {
    fieldId: "is_critical", operator: "equals", value: "true",
  });
  assert.match(critical, /<option value="true" selected>Yes<\/option>/);
  assert.match(critical, /<option value="false">No<\/option>/);

  // A value saved outside the current list is preserved rather than rewritten.
  const unknown = filterValueControlMarkup(0, "en", "activity_status", "equals", "Suspended");
  assert.match(unknown, /<option value="Suspended" selected>Suspended<\/option>/);

  const blank = filterValueControlMarkup(0, "en", "activity_status", "is-empty", "");
  assert.match(blank, /<select[^>]*disabled[^>]*>/);

  const date = filterValueControlMarkup(0, "en", "start", "equals", "CD");
  assert.match(date, /<input type="text" name="filter\.value\.0" value="CD" list="cp-filter-date-tokens"/);
});

test("Table Font and Row resets every table value to the shipped defaults", () => {
  const patch = readLayoutPatch(form({
    rowHeight: "33",
    fontSize: "15",
    fontFamily: "cairo",
    textColor: "#123abc",
    backgroundColor: "#000000",
    rowHeightMode: "content",
    showIcons: "on",
    lineNumbers: "on",
    tableFields: "1",
    tableLineNumbers: "1",
    tableReset: "1",
  }));
  assert.deepEqual(patch.presentation?.table, DEFAULT_PRESENTATION.table);
  assert.deepEqual(
    JSON.parse(JSON.stringify(patch.presentation?.timescale)),
    JSON.parse(JSON.stringify(DEFAULT_PRESENTATION.timescale)),
  );
  assert.deepEqual(
    JSON.parse(JSON.stringify(patch.presentation?.bars)),
    JSON.parse(JSON.stringify(DEFAULT_PRESENTATION.bars)),
  );
  const html = renderLayoutDialogs(dialogOptions());
  assert.match(html, /name="tableReset" value="1"/);
  assert.match(html, /Reset to defaults/);
});

test("clearing Show activity type icons is persisted, not dropped as an unchecked box", () => {
  const patch = readLayoutPatch(form({ tableFields: "1" }));
  assert.equal(patch.showIcons, false);
  assert.equal(patch.presentation?.table.showIcons, false);
  const preferences = readLayoutPatch(form({ tableFields: "1", tableLineNumbers: "1" }));
  assert.equal(preferences.lineNumbers, false);
  assert.equal(preferences.presentation?.table.lineNumbers, false);
});

test("Group and Sort edits an ordered multi-level group plan", () => {
  const html = renderLayoutDialogs(dialogOptions({
    groupLevels: [
      { fieldId: "wbs", direction: "asc" },
      { fieldId: "activity_status", direction: "desc" },
    ],
  }));
  for (const index of [0, 1, 2]) {
    assert.match(html, new RegExp(`name="group\\.field\\.${index}"`));
    assert.match(html, new RegExp(`name="group\\.direction\\.${index}"`));
  }
  assert.match(html, /name="group\.field\.0"[\s\S]*?<option value="wbs" selected>WBS<\/option>/);
  assert.match(html, /name="group\.field\.1"[\s\S]*?<option value="activity_status" selected>Activity Status<\/option>/);
  assert.match(html, /name="group\.direction\.1"[\s\S]*?<option value="desc" selected>Descending<\/option>/);
  assert.match(html, /name="group\.field\.0"[\s\S]*?<option value="activity_status">Activity Status<\/option>/);

  const patch = readLayoutPatch(form({
    "group.field.0": "wbs",
    "group.direction.0": "asc",
    "group.field.1": "activity_status",
    "group.direction.1": "desc",
    "group.field.2": "",
  }));
  assert.deepEqual(patch.groupLevels, [
    { fieldId: "wbs", direction: "asc" },
    { fieldId: "activity_status", direction: "desc" },
  ]);
  assert.equal(patch.groupBy, "wbs");

  const fieldFirst = readLayoutPatch(form({
    "group.field.0": "is_critical",
    "group.direction.0": "desc",
    "group.field.1": "activity_status",
    "group.direction.1": "asc",
  }));
  assert.deepEqual(fieldFirst.groupLevels, [
    { fieldId: "is_critical", direction: "desc" },
    { fieldId: "activity_status", direction: "asc" },
  ]);
  // A field-first plan is not a WBS hierarchy, so the legacy flag is honest.
  assert.equal(fieldFirst.groupBy, "none");

  const flat = readLayoutPatch(form({ "group.field.0": "", "group.direction.0": "asc" }));
  assert.deepEqual(flat.groupLevels, []);
  assert.equal(flat.groupBy, "none");

  const junk = readLayoutPatch(form({ "group.field.0": "not_a_field", "group.direction.0": "asc" }));
  assert.deepEqual(junk.groupLevels, []);
  assert.equal(junk.groupBy, "none");
});

test("Tools > Check Schedule renders Help's parameter sheet and its results", async () => {
  const { defaultScheduleCheckSettings, evaluateScheduleCheck } = await import("./workspace-schedule-check.js");
  const settings = defaultScheduleCheckSettings();
  const report = evaluateScheduleCheck({
    contractVersion: "p6-schedule-check.v1",
    snapshotId: "S-9",
    snapshotHash: "h".repeat(64),
    calculationRunIdentity: "r".repeat(64),
    scope: { projectId: "P1", projectRevision: 3 },
    population: { activities: 40, relationships: 10 },
    populationExposed: true,
    total: 2,
    counts: { error: 0, warning: 2, info: 0 },
    rules: [
      // The server shrank this analysis's population to the 25 activities Help leaves after its
      // exclusion clause, so the row has to print 2 over 25 and not over the 40 in the project.
      { ruleId: "OPEN_START", severity: "WARNING", count: 2, analysed: 25, numerator: null, denominator: null },
      { ruleId: "OPEN_FINISH", severity: "WARNING", count: 0, analysed: null, numerator: null, denominator: null },
      // BEI arrives with its own two counts, which the row prints beside the findings instead of
      // dividing them (Help pages.txt:30750-30764).
      { ruleId: "BASELINE_EXECUTION_INDEX", severity: "WARNING", count: 1, analysed: 4, numerator: 3, denominator: 4 },
      { ruleId: "MISSING_BASELINE", severity: "WARNING", count: 2, analysed: null, numerator: null, denominator: null },
    ],
    findings: [],
    notRun: [],
    thresholds: { LONG_LAG_WORKING_DAYS: "44" },
    thresholdsExposed: true,
  }, settings);

  const html = renderLayoutDialogs(dialogOptions({
    scheduleCheck: {
      tab: "dates",
      settings,
      projects: [{ id: "P1", label: "Harbour upgrade" }],
      copyFromProjectId: "P1",
      reportFileName: "check.csv",
      report,
      running: false,
      error: null,
    },
  }));

  assert.match(html, /data-desktop-dialog="check-schedule"/);
  for (const tab of ["relationships", "dates", "constraints"]) {
    assert.match(html, new RegExp(`data-schedule-check-tab="${tab}"`));
    assert.match(html, new RegExp(`data-schedule-check-panel="${tab}"`));
  }
  // The active tab is the one the caller asked for.
  assert.match(html, /data-schedule-check-panel="dates">/);
  assert.match(html, /data-schedule-check-panel="relationships" hidden/);
  for (const rule of [
    "OPEN_START", "OPEN_FINISH", "NEGATIVE_LAG", "POSITIVE_LAG", "LONG_LAG", "NON_FINISH_TO_START",
    "OUT_OF_SEQUENCE", "RESOURCE_COST", "DANGLING_START", "DANGLING_FINISH", "NEGATIVE_FLOAT", "LARGE_FLOAT",
    "LARGE_DURATION",
    "INVALID_PROGRESS_DATE", "LATE_ACTIVITIES", "MISSING_BASELINE", "BASELINE_EXECUTION_INDEX",
    "MANDATORY_CONSTRAINT", "ACTIVITY_CONSTRAINT",
  ]) {
    assert.match(html, new RegExp(`name="checkEnabled${rule}"`));
    assert.match(html, new RegExp(`name="checkTarget${rule}"`));
  }
  // BEI's target is a floor, so its field has to say so; every other row is a share to stay under.
  assert.match(
    html,
    /<span>Target % \(at least\)<\/span>\s*<input type="number" name="checkTargetBASELINE_EXECUTION_INDEX"/,
    "the index row does not label its target as a floor",
  );
  assert.match(
    html,
    /<span>Target %<\/span>\s*<input type="number" name="checkTargetMISSING_BASELINE"/,
    "a findings row cannot ask to be reached",
  );
  // Help's threshold analyses (pages.txt:16284-16286, printed p. 36 of 61) each carry a working-day
  // field. Long Lags starts at Help's own 44; the two the printed help leaves blank start empty,
  // because a pre-filled guess would be a threshold nobody chose.
  assert.match(html, /name="checkThresholdLONG_LAG" min="0" max="3650" step="1" value="44"/);
  assert.match(html, /data-schedule-check-rule="LONG_LAG"[^>]*data-schedule-check-threshold-key="LONG_LAG_WORKING_DAYS"/);
  assert.match(html, /greater than 44 working days \(352 hours\)/, "Help's shipped sentence is intact at its default");
  for (const rule of ["LARGE_FLOAT", "LARGE_DURATION"]) {
    assert.match(html, new RegExp(`data-schedule-check-rule="${rule}"[^>]*data-schedule-check-threshold-key="${rule}_WORKING_DAYS"`));
    assert.match(html, new RegExp(`name="checkThreshold${rule}" min="0" max="3650" step="1" aria-label`), `${rule} has no threshold field`);
  }
  assert.match(html, /Use Check Schedule parameters from/);
  // The not-offered block names only what the engine still lacks. A note that listed an
  // analysis the checkboxes above now offer would tell the operator the opposite of the
  // truth, which is the failure this whole census exists to prevent.
  const notOffered = [...html.matchAll(/data-schedule-check-unevaluated="([^"]+)">([^<]*)/g)].map((match) => match[1]);
  assert.deepEqual(notOffered, ["other-projects"], `the not-offered block lists ${notOffered.join(", ")}`);
  // A note that listed Baseline or BEI now contradicts the checkboxes two rows above it: the engine
  // answers both through the baseline read, and says so in its own census when the project has none.
  const notes = [...html.matchAll(/data-schedule-check-unevaluated="[^"]+">([^<]*)/g)].map((match) => match[1]);
  for (const shipped of ["Positive Lags", "Long Lags", "Relationship Types", "Out of Sequence", "Resource / Cost", "Dangling", "Invalid Progress", "Large Float", "Large Durations", "Late Activities", "Baseline", "BEI"]) {
    assert.ok(!notes.some((note) => note.includes(shipped)), `the not-offered block still names ${shipped}`);
  }
  assert.match(html, /name="scheduleCheckCopyFrom"/);
  assert.match(html, /Harbour upgrade/);
  assert.match(html, /name="scheduleCheckReportName"[^>]*value="check\.csv"/);
  assert.match(html, /name="scheduleCheckOverwrite"/);
  assert.match(html, /name="scheduleCheckAction" value="run"/);
  assert.match(html, /name="scheduleCheckAction" value="save"/);
  assert.match(html, /data-status="pass"[^>]*>[\s\S]*?Pass/);
  assert.match(html, /40 activities \/ 10 relationships/);
  // The shrunk base is printed next to the count and on the row, so the percentage in the next
  // column can be checked against the population the analysis actually read.
  assert.match(html, /data-schedule-check-result="OPEN_START"[^>]*data-schedule-check-base="25" data-schedule-check-population="40"/);
  assert.match(html, /title="[^"]*2 findings among the 25 activities this analysis read[^"]*">2 \/ 25</);
  assert.match(html, /data-schedule-check-result="OPEN_FINISH"[^>]*data-schedule-check-base="40"/);
  // BEI is the one row whose percentage is not its findings over a base: Help states it as two counts
  // (pages.txt:30750-30764), so the row carries both, divides by its own denominator, prints the
  // findings alone, and marks its target as the floor the index has to reach rather than the ceiling
  // every other row stays under. 3 of 4 completed is 75%, which fails a 90% floor.
  assert.match(html, /data-schedule-check-result="BASELINE_EXECUTION_INDEX"[^>]*data-schedule-check-base="4" data-schedule-check-population="40" data-schedule-check-numerator="3" data-schedule-check-denominator="4" data-schedule-check-target-direction="floor"/);
  assert.match(html, /data-schedule-check-result="BASELINE_EXECUTION_INDEX"[\s\S]*?title="1 baseline activities due by the data date are not completed; the index is 3 of 4\.">1<\/td>/);
  assert.match(html, /data-schedule-check-result="BASELINE_EXECUTION_INDEX"[\s\S]*?title="3 of 4 activities">75%<\/td>/);
  assert.match(html, /data-schedule-check-result="BASELINE_EXECUTION_INDEX"[\s\S]*?<td class="cp-num">≥90%<\/td>/);
  assert.match(html, /data-schedule-check-result="BASELINE_EXECUTION_INDEX" data-status="fail"/);
  // A plain findings row keeps its ceiling sign, so the two directions cannot be confused on a printout.
  assert.match(html, /data-schedule-check-result="MISSING_BASELINE"[\s\S]*?<td class="cp-num">≤0%<\/td>/);
  // The results table also prints the threshold each count was measured against, with both numbers
  // in the tooltip: what the engine applied and what the sheet holds. A report re-read next month
  // has to be able to say which threshold produced it.
  assert.match(html, /<th>Threshold \(wd\)<\/th>/);
  assert.match(html, /data-schedule-check-result="LONG_LAG"[\s\S]*?title="[^"]*sheet holds: 44 working days[^"]*">44<\/td>/);
  // The report download is only offered once a report exists.
  const withoutReport = renderLayoutDialogs(dialogOptions({
    scheduleCheck: {
      tab: "relationships",
      settings,
      projects: [],
      copyFromProjectId: "",
      reportFileName: "check.csv",
      report: null,
      running: false,
      error: null,
    },
  }));
  assert.match(withoutReport, /data-schedule-check-report-save disabled/);
  assert.match(withoutReport, /No report yet/);
});

/**
 * CB-15 - Tools > Report Wizard (Help p.16 Alt-T, W). The markup is driven by the
 * report catalogue, so these tests pin the promise the dialog makes: only a
 * declared subject, only declared fields, and an honest block for what the
 * contract cannot carry.
 */
const wizardCatalogue: ReportWizardCatalogue = {
  subjects: [
    { subject: "activities", label: "Activities", fields: [{ key: "activity_name", label: "Activity Name", dataType: "string" }, { key: "status", label: "Status", dataType: "string" }] },
    { subject: "resources", label: "Resources", fields: [{ key: "resource_name", label: "Resource Name", dataType: "string" }] },
  ],
  parameters: [
    { subject: "activities", parameters: [{ key: "status", label: "Status", dataType: "string", choices: ["Not Started", "In Progress"] }, { key: "actual_start_from", label: "Actual start from", dataType: "date", choices: [] }] },
    { subject: "resources", parameters: [] },
  ],
};

const wizardDraft = {
  step: "finish" as const,
  modifyReportId: null,
  modifyRevision: null,
  reportId: "wizard-activities-1",
  name: "Open work",
  description: "",
  subject: "activities" as const,
  columns: ["activity_name", "status"],
  bindings: [{ key: "status", required: false, defaultValue: "In Progress" }],
};

test("the Report Wizard renders Help's four prompts over the declared catalogue", () => {
  const html = renderLayoutDialogs(dialogOptions({
    reportWizard: { step: "finish", draft: wizardDraft, catalogue: wizardCatalogue, reports: [{ reportId: "wizard-activities-1", name: "Open work", subject: "activities", columns: ["activity_name"], bindings: [], revision: 2 }], preview: null, busy: false, error: null },
  }));
  assert.match(html, /data-desktop-dialog="report-wizard"/);
  for (const step of ["subject", "fields", "filter", "finish"]) {
    assert.match(html, new RegExp(`data-report-wizard-step="${step}"`));
    assert.match(html, new RegExp(`data-report-wizard-panel="${step}"`));
  }
  assert.match(html, /data-report-wizard-panel="finish">/);
  // Subject and field lists come from the catalogue, not from a hard-coded table.
  assert.match(html, /<option value="resources"/);
  // Only the current subject's fields are offered: a resources field belongs to
  // another subject and must not leak into the Activities column list.
  assert.doesNotMatch(html, /data-report-wizard-available="resource_name"/);
  assert.match(html, /data-report-wizard-chosen="activity_name"/);
  // A field of the same subject that is not chosen yet stays addable.
  const oneColumn = renderLayoutDialogs(dialogOptions({
    reportWizard: { step: "fields", draft: { ...wizardDraft, columns: ["activity_name"] }, catalogue: wizardCatalogue, reports: [], preview: null, busy: false, error: null },
  }));
  assert.match(oneColumn, /data-report-wizard-available="status"/);
  assert.match(oneColumn, /data-report-wizard-panel="fields">/);
  assert.match(html, /<input type="date" name="reportWizardParamactual_start_from"/);
  assert.match(html, /<option value="Not Started"/);
  // A stored report's revision travels with the draft so a concurrent edit conflicts.
  assert.match(html, /name="reportWizardTarget"/);
  assert.match(html, /Open work · wizard-activities-1/);
  assert.match(html, /name="reportWizardColumns" value="activity_name,status"/);
  // Help's prompts that this contract cannot serve are stated, not rendered dead.
  assert.match(html, /Not offered/);
  assert.match(html, /Group and Sort/);
});

test("the Report Wizard refuses to offer anything before the catalogue loads", () => {
  const html = renderLayoutDialogs(dialogOptions({ reportWizard: { ...currentReportWizardFixture(), catalogue: null } }));
  assert.match(html, /data-report-wizard-error/);
  assert.match(html, /name="reportWizardSubject"[^>]*disabled/);
  assert.match(html, /data-report-wizard-finish[^>]*disabled|disabled aria-disabled="true"[^>]*data-report-wizard-finish/);
});

function currentReportWizardFixture() {
  return { step: "subject" as const, draft: { ...wizardDraft, subject: "" as const, columns: [] as string[], bindings: [] }, reports: [], preview: null, busy: false, error: null };
}

test("the Report Wizard run preview renders real rows and caps what it prints", () => {
  const rows = Array.from({ length: 30 }, (_, index) => ({ activity_name: `A-${index}`, status: "In Progress" }));
  const html = renderLayoutDialogs(dialogOptions({
    reportWizard: { step: "finish", draft: wizardDraft, catalogue: wizardCatalogue, reports: [{ reportId: wizardDraft.reportId, name: "Open work", subject: "activities", columns: ["activity_name", "status"], bindings: [], revision: 4 }], preview: { kind: "run", reportId: wizardDraft.reportId, runId: "run-9", columns: ["activity_name", "status"], rows, rowCount: rows.length, revision: 4 }, busy: false, error: null },
  }));
  assert.match(html, /data-report-wizard-run/);
  assert.match(html, /data-report-wizard-run-count/);
  assert.match(html, /30 rows from run run-9 on report revision 4/);
  assert.equal((html.match(/<td>A-/g) ?? []).length, 25, "the preview prints at most 25 rows");
  // A stored report makes Run live; an unsaved draft does not.
  assert.match(html, /data-report-wizard-run-submit[^>]*>/);
});

test("the preferences dialog offers the Resource Analysis interval on the stored value", () => {
  const stored = normalizePresentation({ ...DEFAULT_PRESENTATION, resourceAnalysis: { interval: "week" } });
  const html = renderLayoutDialogs(dialogOptions({ presentation: stored }));
  const fieldset = html.match(/<fieldset[^>]*data-preference-tab="resource-analysis"[^>]*>[\s\S]*?<\/fieldset>/);
  assert.ok(fieldset, "the User Preferences dialog must carry a Resource Analysis tab");
  assert.match(fieldset[0], /<select name="resourceAnalysis\.interval" data-preference-field="resourceAnalysis\.interval">/);
  assert.match(fieldset[0], /<option value="week" selected>/, "the stored interval is the selected one, not the finest bucket");
  assert.equal(
    (fieldset[0].match(/<option value="/g) ?? []).length,
    RESOURCE_ANALYSIS_INTERVALS.length,
    "one option per interval word Help lists",
  );
  assert.match(fieldset[0], /BUCKET_INTERVAL_NOT_EDITABLE/, "the note names the refusal the interval causes");

  const fa = renderLayoutDialogs(dialogOptions({ locale: "fa", presentation: stored }));
  const faFieldset = fa.match(/<fieldset[^>]*data-preference-tab="resource-analysis"[^>]*>[\s\S]*?<\/fieldset>/);
  assert.ok(faFieldset);
  assert.match(faFieldset[0], /تحلیل منابع/);
  assert.match(faFieldset[0], /بازهٔ محاسبات منابع زمان‌توزیع/);
});

test("readLayoutPatch stores the chosen interval and keeps the stored one for an unknown word", () => {
  const stored = normalizePresentation({ ...DEFAULT_PRESENTATION, resourceAnalysis: { interval: "week" } });

  const changed = readLayoutPatch(form({ "resourceAnalysis.interval": "month" }), stored);
  assert.equal(changed.presentation?.resourceAnalysis.interval, "month");
  assert.deepEqual(changed.presentation?.formats, stored.formats, "the interval must not disturb the other tabs");

  const kept = readLayoutPatch(form({ "resourceAnalysis.interval": "fortnight" }), stored);
  assert.equal(kept.presentation?.resourceAnalysis.interval, "week", "an unknown word cannot open the grid at the finest bucket");

  const empty = readLayoutPatch(form({ "resourceAnalysis.interval": "" }), stored);
  assert.equal(empty.presentation?.resourceAnalysis.interval, "week");

  const untouched = readLayoutPatch(form({ rowHeight: "30" }), stored);
  assert.equal(untouched.presentation?.resourceAnalysis.interval, "week", "a tab that did not submit keeps the stored interval");
});

const PORTFOLIO_STATE: PortfolioSelectionDialogState = {
  selection: {
    contractVersion: PORTFOLIO_SELECTION_CONTRACT,
    portfolios: [
      { key: "all", label: "All Portfolios", projectCount: 2, source: "project-register", projectIds: ["p-1", "p-2"] },
      { key: "buildings", label: "Buildings", projectCount: 1, source: "project-register", projectIds: ["p-1"] },
    ],
    current: "buildings",
    persisted: true,
    currentProjectCount: 1,
    totalProjectCount: 2,
  },
  draftKey: "buildings",
  busy: false,
  loaded: true,
  error: null,
};

function welcomeSection(options: Partial<DialogOptions>): string {
  const markup = renderLayoutDialogs(dialogOptions({ portfolio: PORTFOLIO_STATE, ...options }));
  const start = markup.indexOf('<dialog class="cp-desktop-dialog cp-option-dialog" data-desktop-dialog="welcome"');
  assert.ok(start >= 0, "the Welcome dialog is one of the dialogs the shell registers");
  const end = markup.indexOf("</dialog>", start);
  return markup.slice(start, end);
}

test("the Welcome dialog runs Help's four actions through the surfaces that already perform them", () => {
  const html = welcomeSection({
    welcomeProjects: [{ id: "p-1", name: "North Depot" }],
    recentProjects: [{ id: "p-2", name: "Airport Line" }],
  });
  for (const action of ["portfolio", "open", "last", "create", "close"]) {
    assert.match(html, new RegExp(`name="welcomeAction" value="${action}"`), `engineering:37562-37578 names ${action}`);
  }
  // The portfolio line is the session's stored choice, not a label typed into the page.
  assert.match(html, /data-welcome-portfolio>Buildings \(1 of 2 project\(s\) readable\)/);
  assert.match(html, /<select name="welcomeProject"[\s\S]*?<option value="p-1">North Depot<\/option>/);
  assert.match(html, /Open Last opens Airport Line/);
  assert.doesNotMatch(html, /data-welcome-last[^>]*disabled/, "a used recent project makes Help's Open Last live");
  // Help's Create New is a real route, and the dialog says where it goes rather than naming a wizard.
  assert.match(html, /data-welcome-create>Create New<\/button>/);
  assert.match(html, /CUBI&#39;s one project creation form/);
});

test("an unlisted portfolio and an unused browser disable exactly the buttons Help disables", () => {
  const empty = welcomeSection({ welcomeProjects: [], recentProjects: [] });
  assert.match(empty, /data-welcome-no-projects/, "no rows means the note, not an empty select");
  assert.doesNotMatch(empty, /name="welcomeAction" value="open"/, "nothing can be opened from a list with no rows");
  assert.match(empty, /data-welcome-last[^>]*disabled aria-disabled="true"/, "engineering:37574");
  assert.match(empty, /no project this account can open has been used in this browser yet/);

  const unread = welcomeSection({ portfolio: { ...PORTFOLIO_STATE, selection: null } });
  assert.match(unread, /data-welcome-portfolio>The session&#39;s portfolio has not been read yet/);
  assert.match(unread, /data-welcome-portfolio-button[^>]*disabled/);
});

test("the Welcome dialog owns no preference field, so it can never half-store the register", () => {
  const html = welcomeSection({
    welcomeProjects: [{ id: "p-1", name: "North Depot" }],
    recentProjects: [{ id: "p-1", name: "North Depot" }],
  });
  assert.equal(html.includes("userPrefs."), false, "the account register's names belong to Edit > User Preferences");
  assert.equal(/name="[^"]*(pass|pwd|token|secret)[^"]*"/i.test(html), false);
  // The one box that writes a preference says which field it writes, in the user's words.
  assert.match(html, /name="welcomeDontShow" value="on" data-welcome-dont-show/);
  assert.match(html, /Edit &gt; User Preferences &gt; Application/);
});

test("the pressed button is the action, and an absent one reads as a plain close", () => {
  assert.deepEqual(
    readWelcomeDialog(form({ welcomeAction: "open", welcomeProject: "  p-1  " })),
    { action: "open", projectId: "p-1", dontShow: false },
  );
  assert.deepEqual(readWelcomeDialog(form({ welcomeAction: "nonsense" })), {
    action: "close",
    projectId: "",
    dontShow: false,
  });
  assert.deepEqual(
    readWelcomeDialog(form({ welcomeAction: "last", welcomeDontShow: "on" })),
    { action: "last", projectId: "", dontShow: true },
    "a marked box travels with whichever button was pressed",
  );
  assert.equal(readWelcomeDialog(form({})).action, "close");
});
