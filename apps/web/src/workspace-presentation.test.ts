import assert from "node:assert/strict";
import test from "node:test";

import {
  CHART_BOX_HEIGHT_LIMITS,
  CHART_BOX_WIDTH_LIMITS,
  DEFAULT_CHART_BOX_SIZES,
  DEFAULT_PRESENTATION,
  DEFAULT_WBS_LEVEL_COLORS,
  activityBarFacts,
  barKindMatchesFilter,
  barLabelText,
  chartBoxBoxWidth,
  chartBoxTotalWidth,
  hasActualDates,
  hasBaselineDates,
  normalizeBarStyle,
  normalizePresentation,
  normalizeResourceAnalysis,
  normalizeTimescale,
  RESOURCE_ANALYSIS_INTERVALS,
  presentationDataAvailability,
  presentationFontFamily,
  selectPrimaryBarKind,
  wbsBandInk,
  wbsLevelColor,
  WBS_CHART_BOX_FIELDS,
  type GanttBarFacts,
} from "./workspace-presentation.js";
import type { WorkspaceActivityRow } from "./workspace-model.js";

function facts(patch: Partial<GanttBarFacts> = {}): GanttBarFacts {
  return {
    critical: false,
    milestone: false,
    summary: false,
    status: "Not Started",
    progress: 0,
    hasActual: false,
    hasBaseline: false,
    ...patch,
  };
}

function activity(patch: Partial<WorkspaceActivityRow> = {}): WorkspaceActivityRow {
  return { id: "A1000", wbsId: "", code: "A1000", name: "Activity", ...patch };
}

test("normalisation keeps valid presentation values and clamps invalid ones", () => {
  const normalized = normalizePresentation({
    table: { fontFamily: "cairo", fontSize: 99, textColor: "#ABC", backgroundColor: "red", rowHeight: 2, rowHeightMode: "content", showIcons: true, lineNumbers: true },
    bars: { task: { bodyColor: "#123456", height: 99, row: 9, pattern: "hatched" } },
  });
  assert.equal(normalized.table.fontFamily, "cairo");
  assert.equal(normalized.table.fontSize, 16);
  assert.equal(normalized.table.textColor, "#aabbcc");
  assert.equal(normalized.table.backgroundColor, "#ffffff");
  assert.equal(normalized.table.rowHeight, 18);
  assert.equal(normalized.table.rowHeightMode, "content");
  assert.equal(normalized.bars.task.bodyColor, "#123456");
  assert.equal(normalized.bars.task.height, 24);
  assert.equal(normalized.bars.task.row, 3);
  assert.equal(normalized.bars.task.pattern, "hatched");
});
test("Help's three pattern fields are stored independently and endpoints default to solid", () => {
  // V26 Help, printed page 13 of 37, step 6: "To change the pattern of the bar's Start Endpoint
  // (first field), body (second field), and Finish Endpoint (end field), click each corresponding
  // field and select a pattern." The model had one field, so a striped body also striped the markers.
  const defaults = normalizePresentation({});
  assert.equal(defaults.bars.task.pattern, "solid");
  assert.equal(defaults.bars.task.startPattern, "solid");
  assert.equal(defaults.bars.task.finishPattern, "solid");
  const stored = normalizePresentation({
    bars: { task: { pattern: "striped", startPattern: "hatched", finishPattern: "outline" } },
  });
  assert.equal(stored.bars.task.pattern, "striped");
  assert.equal(stored.bars.task.startPattern, "hatched");
  assert.equal(stored.bars.task.finishPattern, "outline");
  // An unknown pattern keeps the stored value instead of reaching the renderer.
  assert.equal(normalizePresentation({ bars: { task: { startPattern: "cross-hatch" } } }).bars.task.startPattern, "solid");
  assert.equal(normalizePresentation({ bars: { task: { finishPattern: "" } } }).bars.task.finishPattern, "solid");
  // Body and endpoint fields stay independent through a second normalisation, which is what a
  // re-opened layout is: none of the three may be derived from another.
  const again = normalizePresentation({ bars: { task: { pattern: "striped", startPattern: "hatched", finishPattern: "outline" } } });
  assert.equal(normalizePresentation(again).bars.task.startPattern, "hatched");
});


test("a fully invalid presentation falls back to the documented defaults", () => {
  assert.deepEqual(normalizePresentation(null), DEFAULT_PRESENTATION);
  assert.deepEqual(normalizePresentation({ table: 4, bars: "x" }), DEFAULT_PRESENTATION);
});

test("timescale and WBS level colours normalise and persist with the layout", () => {
  const normalized = normalizePresentation({
    timescale: {
      lines: 3,
      dateFormat: "ordinal",
      type: "week-of-year",
      interval: "week-day",
      ordinalStart: "2026-01-05",
      ordinalInterval: "day",
      fontSize: 99,
      textColor: "#ABC",
      backgroundColor: "not-a-colour",
    },
    wbs: { levelColors: ["#111111", "bad", "#333333"] },
  });
  assert.equal(normalized.timescale.lines, 3);
  // The dialog must be able to switch back from three header rows to two.
  assert.equal(normalizeTimescale({ lines: 2 }, normalized.timescale).lines, 2);
  assert.equal(normalized.timescale.dateFormat, "ordinal");
  assert.equal(normalized.timescale.type, "week-of-year");
  assert.equal(normalized.timescale.interval, "week-day");
  assert.equal(normalized.timescale.ordinalStart, "2026-01-05");
  assert.equal(normalized.timescale.ordinalInterval, "day");
  assert.equal(normalized.timescale.fontSize, 16);
  assert.equal(normalized.timescale.textColor, "#aabbcc");
  assert.equal(normalized.timescale.backgroundColor, DEFAULT_PRESENTATION.timescale.backgroundColor);
  assert.equal(normalized.wbs.levelColors.length, 6);
  assert.equal(normalized.wbs.levelColors[0], "#111111");
  assert.equal(normalized.wbs.levelColors[1], DEFAULT_WBS_LEVEL_COLORS[1]);
  assert.equal(normalized.wbs.levelColors[2], "#333333");
  assert.equal(wbsLevelColor(normalized.wbs, 99), DEFAULT_WBS_LEVEL_COLORS[5]);
  assert.equal(normalizePresentation({ timescale: { ordinalStart: "05/01/2026" } }).timescale.ordinalStart, null);
});

test("WBS band format keeps its own typeface, ink and label flags across reloads", () => {
  const normalized = normalizePresentation({
    wbs: {
      fontFamily: "cairo",
      fontSize: 44,
      inkMode: "custom",
      textColor: "#ABC",
      rowHeight: 99,
      labels: { title: true, code: false, name: "yes" },
    },
  });
  assert.equal(normalized.wbs.fontFamily, "cairo");
  assert.equal(normalized.wbs.fontSize, 16);
  assert.equal(normalized.wbs.inkMode, "custom");
  assert.equal(normalized.wbs.textColor, "#aabbcc");
  assert.equal(normalized.wbs.rowHeight, 40);
  assert.equal(normalized.wbs.labels.title, true);
  assert.equal(normalized.wbs.labels.code, false);
  // A non-boolean label flag falls back instead of being treated as false.
  assert.equal(normalized.wbs.labels.name, DEFAULT_PRESENTATION.wbs.labels.name);
  assert.equal(normalizePresentation({ wbs: { fontFamily: "comic", inkMode: "flashy" } }).wbs.fontFamily, DEFAULT_PRESENTATION.wbs.fontFamily);
  assert.equal(normalizePresentation({ wbs: { fontFamily: "comic", inkMode: "flashy" } }).wbs.inkMode, "auto");
});

test("WBS chart colours and box template normalise and persist with the layout", () => {
  // The chart surface and the box keep what the surface painted before, so a
  // layout saved before these switches exists keeps its appearance.
  assert.equal(DEFAULT_PRESENTATION.wbs.chartBackColor, "#ffffff");
  assert.equal(DEFAULT_PRESENTATION.wbs.chartBoxColor, "#ffffff");
  assert.deepEqual(DEFAULT_PRESENTATION.wbs.chartBoxTemplate, ["code", "name", "sequence", "revision"]);
  assert.deepEqual(
    DEFAULT_PRESENTATION.wbs.chartBoxTemplate.filter((field) => field === "activities"),
    [],
  );

  const stored = normalizePresentation({
    wbs: {
      chartBackColor: "#102030",
      chartBoxColor: "#FF0000",
      chartBoxTemplate: ["revision", "code", "name", "activities", "sequence", "bogus", "code"],
    },
  });
  assert.equal(stored.wbs.chartBackColor, "#102030");
  assert.equal(stored.wbs.chartBoxColor, "#ff0000");
  // Chart Box Template documents an ordered box: the Sample Box shows the elements "in the order
  // in which they will appear in the box" and Shift Up / Shift Down move a selected element
  // (Help v26 pages.txt:29786, :29794-29795). So the saved order is the rendering contract; an
  // unknown type is dropped and a repeated type keeps its first position, because one element
  // cannot be painted twice in the same box.
  assert.deepEqual(stored.wbs.chartBoxTemplate, ["revision", "code", "name", "activities", "sequence"]);

  // A junk colour falls back, and a template with nothing left in it keeps the
  // stored one rather than rendering an empty box.
  const junk = normalizePresentation({ wbs: { chartBackColor: "red", chartBoxColor: 42, chartBoxTemplate: ["nothing"] } });
  assert.equal(junk.wbs.chartBackColor, DEFAULT_PRESENTATION.wbs.chartBackColor);
  assert.equal(junk.wbs.chartBoxColor, DEFAULT_PRESENTATION.wbs.chartBoxColor);
  assert.deepEqual(junk.wbs.chartBoxTemplate, DEFAULT_PRESENTATION.wbs.chartBoxTemplate);
  assert.deepEqual(
    normalizePresentation({ wbs: { chartBoxTemplate: ["activities"] } }).wbs.chartBoxTemplate,
    ["activities"],
  );
  // An empty selection is not a usable chart, so the stored template survives.
  assert.deepEqual(
    normalizePresentation({ wbs: { chartBoxTemplate: [] } }).wbs.chartBoxTemplate,
    DEFAULT_PRESENTATION.wbs.chartBoxTemplate,
  );
  // The defaults must not share one mutable array between layouts.
  assert.notEqual(DEFAULT_PRESENTATION.wbs.chartBoxTemplate, normalizePresentation({}).wbs.chartBoxTemplate);
});

test("Chart Box Template sizes every element and clamps what the dialog cannot type", () => {
  // Help v26 gives each data element a Width and a Height (pages.txt:29789-29790) and reports
  // their sum as Total Width (:29791). A layout saved before the dialog existed keeps the box the
  // chart already painted, so the defaults are the sizes the stylesheet produced.
  assert.deepEqual(DEFAULT_PRESENTATION.wbs.chartBoxSizes.code, DEFAULT_CHART_BOX_SIZES.code);
  assert.deepEqual(
    Object.keys(DEFAULT_PRESENTATION.wbs.chartBoxSizes).sort(),
    [...WBS_CHART_BOX_FIELDS].sort(),
  );
  assert.deepEqual(normalizePresentation({}).wbs.chartBoxSizes, DEFAULT_PRESENTATION.wbs.chartBoxSizes);
  // Two layouts must not share one mutable size map.
  assert.notEqual(normalizePresentation({}).wbs.chartBoxSizes, DEFAULT_PRESENTATION.wbs.chartBoxSizes);
  assert.notEqual(
    normalizePresentation({}).wbs.chartBoxSizes.name,
    DEFAULT_PRESENTATION.wbs.chartBoxSizes.name,
  );

  // Out-of-range, junk and missing values are clamped per element; a stored element keeps its
  // own size and an absent one falls back rather than collapsing the box.
  const sized = normalizePresentation({
    wbs: {
      chartBoxTemplate: ["name", "code"],
      chartBoxSizes: {
        name: { width: 5000, height: 4 },
        code: { width: "30", height: "900" },
        sequence: { width: Number.NaN, height: "nope" },
      },
    },
  });
  assert.deepEqual(sized.wbs.chartBoxSizes.name, {
    width: CHART_BOX_WIDTH_LIMITS.max,
    height: CHART_BOX_HEIGHT_LIMITS.min,
  });
  assert.deepEqual(sized.wbs.chartBoxSizes.code, {
    width: CHART_BOX_WIDTH_LIMITS.min,
    height: CHART_BOX_HEIGHT_LIMITS.max,
  });
  assert.deepEqual(sized.wbs.chartBoxSizes.sequence, DEFAULT_CHART_BOX_SIZES.sequence);
  assert.deepEqual(sized.wbs.chartBoxSizes.revision, DEFAULT_CHART_BOX_SIZES.revision);

  // Total Width is the sum over the elements in the box, so an element that is in the box but
  // not painted here contributes nothing, and the painted box is as wide as its widest element.
  const template = ["name", "code"] as const;
  assert.equal(
    chartBoxTotalWidth(template, sized.wbs.chartBoxSizes),
    CHART_BOX_WIDTH_LIMITS.max + CHART_BOX_WIDTH_LIMITS.min,
  );
  assert.equal(chartBoxBoxWidth(template, sized.wbs.chartBoxSizes), CHART_BOX_WIDTH_LIMITS.max);
  assert.equal(chartBoxBoxWidth(["revision"], sized.wbs.chartBoxSizes), DEFAULT_CHART_BOX_SIZES.revision.width);
  assert.equal(chartBoxTotalWidth([], sized.wbs.chartBoxSizes), 0);
});

test("WBS band ink uses the level contrast colour unless a custom ink is chosen", () => {
  const auto = normalizePresentation(undefined);
  // Level 1 is blue with yellow reference ink; a custom colour wins unchanged.
  assert.equal(wbsBandInk(auto.wbs, 0), "#ffff00");
  const custom = normalizePresentation({ wbs: { inkMode: "custom", textColor: "#102030" } });
  assert.equal(wbsBandInk(custom.wbs, 0), "#102030");
  assert.equal(wbsBandInk(custom.wbs, 2), "#102030");
});

test("calendar non-working shading defaults on and survives a saved layout", () => {
  // The band layer predates this switch, so an existing layout without the key
  // keeps shading instead of silently losing a visual capability.
  assert.equal(DEFAULT_PRESENTATION.gantt.showCalendarNonWorkingTime, true);
  assert.equal(normalizePresentation({}).gantt.showCalendarNonWorkingTime, true);
  assert.equal(normalizePresentation({ gantt: {} }).gantt.showCalendarNonWorkingTime, true);
  assert.equal(normalizePresentation({ gantt: { showCalendarNonWorkingTime: false } }).gantt.showCalendarNonWorkingTime, false);
  assert.equal(normalizePresentation({ gantt: { showCalendarNonWorkingTime: "no" } }).gantt.showCalendarNonWorkingTime, true);
});

test("each bar style is independent and does not share mutable defaults", () => {
  const normalized = normalizePresentation({ bars: { task: { bodyColor: "#010203" } } });
  assert.equal(normalized.bars.task.bodyColor, "#010203");
  assert.equal(normalized.bars.critical.bodyColor, DEFAULT_PRESENTATION.bars.critical.bodyColor);
  normalized.bars.task.height = 4;
  assert.notEqual(DEFAULT_PRESENTATION.bars.task.height, 4);
});

test("bar normalisation clamps every editable numeric field", () => {
  const style = normalizeBarStyle({ height: 0, row: 0, visible: "yes", bodyShape: "star" }, DEFAULT_PRESENTATION.bars.task);
  assert.equal(style.height, 3);
  assert.equal(style.row, 1);
  assert.equal(style.visible, DEFAULT_PRESENTATION.bars.task.visible);
  assert.equal(style.bodyShape, DEFAULT_PRESENTATION.bars.task.bodyShape);
});

test("Bar Settings flags default to the summary band and survive normalisation", () => {
  // The summary kind paints grouping bands by default so existing layouts keep
  // drawing their WBS summary bars; task and other kinds opt in.
  assert.equal(DEFAULT_PRESENTATION.bars.summary.showForGroupingBands, true);
  assert.equal(DEFAULT_PRESENTATION.bars.task.showForGroupingBands, false);
  assert.equal(DEFAULT_PRESENTATION.bars.task.showWhenCollapsed, false);
  const style = normalizeBarStyle(
    { showWhenCollapsed: true, showForGroupingBands: true },
    DEFAULT_PRESENTATION.bars.task,
  );
  assert.equal(style.showWhenCollapsed, true);
  assert.equal(style.showForGroupingBands, true);
  const keep = normalizeBarStyle({ bodyColor: "#123456" }, DEFAULT_PRESENTATION.bars.summary);
  assert.equal(keep.showForGroupingBands, true);
  assert.equal(keep.showWhenCollapsed, false);
});

test("filters read persisted activity facts only", () => {
  assert.equal(barKindMatchesFilter("all", facts()), true);
  assert.equal(barKindMatchesFilter("task", facts()), true);
  assert.equal(barKindMatchesFilter("task", facts({ summary: true })), false);
  assert.equal(barKindMatchesFilter("critical", facts({ critical: true })), true);
  assert.equal(barKindMatchesFilter("noncritical", facts({ critical: true })), false);
  assert.equal(barKindMatchesFilter("milestone", facts({ milestone: true })), true);
  assert.equal(barKindMatchesFilter("summary", facts({ summary: true })), true);
  assert.equal(barKindMatchesFilter("in-progress", facts({ progress: 40 })), true);
  assert.equal(barKindMatchesFilter("in-progress", facts({ progress: 100 })), false);
  assert.equal(barKindMatchesFilter("completed", facts({ progress: 100 })), true);
  assert.equal(barKindMatchesFilter("not-started", facts({ progress: 0 })), true);
  assert.equal(barKindMatchesFilter("not-started", facts({ progress: 0, status: "In Progress" })), false);
});

test("one primary bar is selected per activity by documented precedence", () => {
  const bars = DEFAULT_PRESENTATION.bars;
  assert.equal(selectPrimaryBarKind(bars, facts({ milestone: true })), "milestone");
  assert.equal(selectPrimaryBarKind(bars, facts({ summary: true, critical: true })), "summary");
  assert.equal(selectPrimaryBarKind(bars, facts({ critical: true })), "critical");
  assert.equal(selectPrimaryBarKind(bars, facts()), "task");
  const hiddenCritical = { ...bars, critical: { ...bars.critical, visible: false } };
  assert.equal(selectPrimaryBarKind(hiddenCritical, facts({ critical: true })), "task");
  const allHidden = { ...bars, task: { ...bars.task, visible: false }, critical: { ...bars.critical, visible: false } };
  assert.equal(selectPrimaryBarKind(allHidden, facts()), null);
});

test("missing dates disable actual and baseline bars instead of fabricating them", () => {
  const planned = activity();
  assert.equal(hasActualDates(planned), false);
  assert.equal(hasBaselineDates(planned), false);
  assert.deepEqual(presentationDataAvailability([planned]), { actual: false, baseline: false });

  const progressed = activity({ cells: { "activity.actual_start": "2026-01-02", "activity.actual_finish": "2026-01-05" } });
  assert.equal(hasActualDates(progressed), true);
  assert.equal(hasBaselineDates(progressed), false);

  const baselined = activity({ cells: { baseline_start: "2026-01-01", baseline_finish: "2026-01-04" } });
  assert.equal(hasBaselineDates(baselined), true);
  assert.deepEqual(presentationDataAvailability([planned, progressed, baselined]), { actual: true, baseline: true });
});

test("activity bar facts distinguish summary, milestone and progress", () => {
  const bars = { critical: true, milestone: true, progressPercent: 35 };
  const summaryRow = activity({ cells: { "activity.activity_type": "WBS Summary", "activity.activity_status": "In Progress" } });
  assert.deepEqual(activityBarFacts(summaryRow, bars), {
    critical: true,
    milestone: true,
    summary: true,
    status: "In Progress",
    progress: 35,
    hasActual: false,
    hasBaseline: false,
  });
});

test("labels read only the persisted display facts", () => {
  const row = activity({ name: "Excavate", cells: { duration: 5 } });
  assert.equal(barLabelText("activity-id", { activityId: "A1000", progressPercent: 20 }, row), "A1000");
  assert.equal(barLabelText("activity-name", { activityId: "A1000", progressPercent: 20 }, row), "Excavate");
  assert.equal(barLabelText("duration", { activityId: "A1000", progressPercent: 20 }, row), "5");
  assert.equal(barLabelText("progress", { activityId: "A1000", progressPercent: 20 }, row), "20%");
  assert.equal(barLabelText("none", { activityId: "A1000", progressPercent: 20 }, row), "");
  // The reference prints "Finish, Activity ID  Activity Name" beside the bar.
  const dated = activity({ name: "Excavate", gantt: { start: "2026-09-01T00:00:00Z", finish: "2026-09-05T00:00:00Z", progressPercent: 0, critical: false } });
  assert.equal(barLabelText("finish-id-name", { activityId: "A1000", progressPercent: 0 }, dated), "05-Sep-26, A1000  Excavate");
  // Without a persisted finish the label still carries the real identity only.
  assert.equal(barLabelText("finish-id-name", { activityId: "A1000", progressPercent: 0 }, row), "A1000  Excavate");
});

test("font families resolve to concrete stacks without third-party product names", () => {
  for (const family of ["system", "segoe", "cairo", "tahoma", "consolas"] as const) {
    const stack = presentationFontFamily(family);
    assert.ok(stack.length > 0);
    assert.doesNotMatch(stack, /oracle|primavera/i);
  }
});

test("chrome visibility defaults to visible and survives normalization", () => {
  assert.deepEqual(DEFAULT_PRESENTATION.chrome, {
    titleBar: true,
    menuBar: true,
    statusBar: true,
    toolRails: true,
  });
  const hidden = normalizePresentation({
    ...DEFAULT_PRESENTATION,
    chrome: { titleBar: false, menuBar: false, statusBar: false, toolRails: false },
  });
  assert.equal(hidden.chrome.titleBar, false);
  assert.equal(hidden.chrome.menuBar, false);
  assert.equal(hidden.chrome.statusBar, false);
  assert.equal(hidden.chrome.toolRails, false);
  const partial = normalizePresentation({ chrome: { menuBar: false } });
  assert.equal(partial.chrome.menuBar, false);
  assert.equal(partial.chrome.titleBar, true);
  assert.equal(partial.chrome.statusBar, true);
  assert.equal(partial.chrome.toolRails, true);
});

test("the Resource Analysis interval normalises onto the interval words Help lists", () => {
  assert.deepEqual(DEFAULT_PRESENTATION.resourceAnalysis, { interval: "hour" });
  assert.deepEqual([...RESOURCE_ANALYSIS_INTERVALS], ["hour", "day", "week", "month", "quarter", "financial_period", "year"]);
  assert.equal(normalizePresentation({ resourceAnalysis: { interval: "week" } }).resourceAnalysis.interval, "week");

  const partial = normalizePresentation({ resourceAnalysis: {} });
  assert.equal(partial.resourceAnalysis.interval, "hour", "a stored record without the field keeps the unset state");
  assert.equal(normalizePresentation({ resourceAnalysis: { interval: "fortnight" } }).resourceAnalysis.interval, "hour");
  assert.equal(normalizePresentation({ resourceAnalysis: { interval: 7 } }).resourceAnalysis.interval, "hour");
  assert.equal(normalizePresentation({ resourceAnalysis: "week" }).resourceAnalysis.interval, "hour");
  assert.equal(normalizeResourceAnalysis({ interval: "financial_period" }).interval, "financial_period");

  const isolated = normalizePresentation({});
  isolated.resourceAnalysis.interval = "month";
  assert.equal(DEFAULT_PRESENTATION.resourceAnalysis.interval, "hour", "normalisation must not alias the shared default");
});
