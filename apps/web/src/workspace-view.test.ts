import assert from "node:assert/strict";
import test from "node:test";

import {
  MAX_COLUMN_WIDTH,
  MIN_COLUMN_WIDTH,
  beginWorkspaceRepaint,
  isWorkspaceRepaint,
  isWorkspaceTopLayoutAvailable,
  isWorkspaceTraceLogicAvailable,
  readWorkspaceBottomLayout,
  refreshProjectRegister,
  renderMainWorkspace,
  workspaceMenuItems,
} from "./workspace-view.js";
import type { WorkspaceGanttScale, WorkspaceMenuKey } from "./workspace-model.js";
import type { WorkspaceControlSummary } from "./workspace-control-intelligence.js";
import { createWorkspaceState, setP6Presentation, withActivities, withRelationships, withWbsNodes } from "./workspace-model.js";
import { DEFAULT_CHART_BOX_SIZES, DEFAULT_PRESENTATION, normalizeFormats, normalizePresentation } from "./workspace-presentation.js";
import type { DisplayFormats, WorkspacePresentation } from "./workspace-presentation.js";
import type { ProjectSummary } from "./session-api.js";
import type { ScenarioMenuState, ScenarioSourceLink } from "./scenario-api.js";
import { setCollapsedWbsIds } from "./workspace-wbs-display.js";
import { DEFAULT_PAGE_SETUP } from "./workspace-page-setup.js";
import { GANTT_CONTENT_WIDTH, GANTT_DAY_MS, GANTT_ZOOM_MAX } from "./workspace-gantt.js";
import { PROJECT_REGISTER_COLUMNS_STORAGE_KEY } from "./project-register-columns.js";
import type { FieldRegistry, LayoutDefinition } from "./p6-field-layout-foundation.js";

type RenderContainer = {
  innerHTML: string;
  querySelectorAll: () => HTMLElement[];
};

function render(
  locale: "en" | "fa",
  activeMenu: WorkspaceMenuKey,
  extra?: Parameters<typeof renderMainWorkspace>[2],
): string {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      locale,
    ),
    activeMenu,
  };
  const container: RenderContainer = {
    innerHTML: "",
    querySelectorAll: () => [],
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, extra);
  return container.innerHTML;
}

test("the General tab default duration pre-fills the add-activity form", () => {
  // ch. 12 printed p. 5: the default "applies only to activities added after the
  // change", so it belongs on the create form and not on any stored activity.
  const unitSelect = (html: string) =>
    html.match(/<select name="duration_unit">[\s\S]*?<\/select>/)?.[0] ?? "";

  const days = render("en", "schedule", { activityDurationDefault: "5d" });
  assert.match(days, /name="duration_value"[^>]*value="5"/);
  assert.match(unitSelect(days), /<option value="working-day" selected>/);
  const hours = render("en", "schedule", { activityDurationDefault: "6h" });
  assert.match(hours, /name="duration_value"[^>]*value="6"/);
  assert.match(unitSelect(hours), /<option value="working-hour" selected>/);
  // An unset default, or a unit the activity contract cannot hold, leaves the
  // plain starting value alone rather than inventing a conversion (D-603).
  for (const stored of ["", "2w", "1mo", "1y", "45m", "nonsense"]) {
    const html = render("en", "schedule", { activityDurationDefault: stored });
    assert.match(html, /name="duration_value"[^>]*value="1"/);
    assert.ok(!unitSelect(html).includes("selected"), stored);
  }
});

test("workspace shell uses the canonical CUBI logo and focused module layout contracts", () => {
  for (const menu of ["project", "wbs", "schedule", "progress", "resources", "assignments", "roles", "calendars", "cost", "expenses", "documents", "reports", "tracking", "issues", "risks", "thresholds", "control", "settings", "administration", "exchange", "backup"] as const) {
    const html = render("en", menu);
    assert.match(html, new RegExp(`data-active-menu="${menu}"`));
    assert.ok(html.includes('class="cp-brand-logo"'));
    assert.ok(html.includes("cubi-platform-logo-primary.svg"));
    assert.ok(!html.includes(">Construction PM</div>"));
  }
  const html = render("en", "schedule");
  assert.match(html, /data-workspace-menu="project schedule"/);
  assert.match(html, /data-workspace-menu="schedule"/);
  assert.match(html, /data-workspace-menu="resources"/);
  assert.match(html, /id="cp-activity-grid"/);
  assert.match(html, /id="cp-gantt"/);
});
test("Gantt keeps one row per filtered activity even when none has schedule dates", () => {
  const base = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const withRows = withActivities(base, [
    { id: "A-1", wbsId: "W1", code: "A-1", name: "Unscheduled one" },
    { id: "A-2", wbsId: "W1", code: "A-2", name: "Unscheduled two" },
  ]);
  const state = {
    ...withWbsNodes(withRows, [
      { id: "W1", parentKind: "project" as const, parentWbsId: null, localCode: "W1", name: "Work", sequenceNumber: 1, recordRevision: 1 },
    ]),
    activeMenu: "schedule" as const,
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const html = container.innerHTML;
  assert.match(html, /data-gantt-activity-id="A-1"/);
  assert.match(html, /data-gantt-activity-id="A-2"/);
  assert.ok(!html.includes("No scheduled activities"));
});

test("the activity grid keeps one roving tab stop on the primary activity row", () => {
  const base = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const withRows = withActivities(base, [
    { id: "A-1", wbsId: "W1", code: "A-1", name: "First" },
    { id: "A-2", wbsId: "W1", code: "A-2", name: "Second" },
  ]);
  const state = {
    ...withWbsNodes(withRows, [
      { id: "W1", parentKind: "project" as const, parentWbsId: null, localCode: "W1", name: "Work", sequenceNumber: 1, recordRevision: 1 },
    ]),
    activeMenu: "schedule" as const,
  };
  const tabStops = (candidate: typeof state): Array<[string, string]> => {
    const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
    renderMainWorkspace(container as unknown as HTMLElement, candidate);
    return [...container.innerHTML.matchAll(/<tr role="row" data-activity-id="([^"]+)"[^>]*tabindex="(-?\d+)"/g)]
      .map((match) => [match[1], match[2]] as [string, string]);
  };
  assert.deepEqual(tabStops(state), [["A-1", "0"], ["A-2", "-1"]], "with no selection the first activity carries the tab stop");
  assert.deepEqual(tabStops({ ...state, selectedActivityId: "A-2" }), [["A-1", "-1"], ["A-2", "0"]], "the primary selection owns the tab stop");
});

test("WBS panel renders localized create controls and permits creating a project root", () => {
  const english = render("en", "project");
  assert.match(english, /data-wbs-create-form/);
  assert.match(english, /Project root/);
  assert.match(english, /name="sequence_number"/);

  const persian = render("fa", "project");
  assert.match(persian, /افزودن ساختار شکست/);
  assert.match(persian, /ریشهٔ پروژه/);
});

test("WBS create form dispatches validated fields to its workspace callback", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  let created: { code: string; name: string; sequenceNumber: number; parentWbsId: string | null } | null = null;
  renderMainWorkspace(
    container as unknown as HTMLElement,
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    { onWbsCreate: (input) => { created = input; } },
  );
  const values: Record<string, { value: string }> = {
    '[name="code"]': { value: "  STR-01 " },
    '[name="name"]': { value: " Structure " },
    '[name="sequence_number"]': { value: "4" },
    '[name="parent_wbs_id"]': { value: "WBS-ROOT" },
  };
  const form = {
    matches: (selector: string) => selector === "[data-wbs-create-form]",
    querySelector: (selector: string) => values[selector] ?? null,
  };
  let prevented = false;
  listeners.get("submit")?.({ target: form, preventDefault: () => { prevented = true; } } as unknown as Event);
  assert.equal(prevented, true);
  assert.deepEqual(created, {
    code: "STR-01",
    name: "Structure",
    sequenceNumber: 4,
    parentWbsId: "WBS-ROOT",
  });
});

test("Calendar Register displays only authenticated project calendar records", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activeMenu: "calendars" as const,
    calendarCatalog: {
      status: "loaded" as const,
      calendars: [{
        calendarId: "CAL-01",
        calendarVersion: "v2",
        kind: "working-time",
        calendarType: "project",
        name: "Project Standard",
        recordRevision: 5,
      }],
      errorCode: null,
    },
  };
  const container = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /CAL-01/);
  assert.match(container.innerHTML, /Project Standard/);
  assert.match(container.innerHTML, /working-time/);
  assert.doesNotMatch(container.innerHTML, />0<\/span>/);
});

test("WBS register exposes connected add, delete and view controls", () => {
  const html = render("en", "wbs");
  assert.match(html, /data-rail-action="wbs"/);
  assert.match(html, /data-rail-action="wbs">Add WBS/);
  assert.match(html, /data-wbs-delete disabled/);
  assert.match(html, /data-wbs-delete-guidance/);
  assert.match(html, /data-wbs-delete-reassign hidden/);
  assert.match(html, /Reassign activities to parent and delete/);
  assert.match(html, /data-wbs-view="table"/);
  assert.match(html, /data-wbs-view="chart"/);
  assert.doesNotMatch(html, /WBS chart view is not connected yet/);
});

test("WBS chart view draws the loaded hierarchy and keeps selection on the same records", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const hierarchy = { innerHTML: "" };
  const chartButton = {
    dataset: { wbsView: "chart" } as Record<string, string>,
    setAttribute: () => undefined,
    classList: { toggle: () => undefined },
  };
  const container = {
    innerHTML: "",
    querySelector: (selector: string) => (selector === "[data-wbs-hierarchy]" ? hierarchy : null),
    querySelectorAll: () => [chartButton],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const state = withWbsNodes(
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    [
      { id: "WBS-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Project management", sequenceNumber: 1, recordRevision: 2 },
      { id: "WBS-2", parentKind: "wbs", parentWbsId: "WBS-1", localCode: "2", name: "Civil works", sequenceNumber: 1, recordRevision: 4 },
    ],
  );
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const clickTarget = {
    dataset: { wbsView: "chart" },
    closest: (selector: string) => (selector.includes("[data-wbs-view]") ? chartButton : null),
  };
  listeners.get("click")?.({ target: clickTarget } as unknown as Event);
  assert.match(hierarchy.innerHTML, /data-wbs-chart/);
  // The box still pairs the WBS code with the WBS name; the chart box template
  // marks which information type each line is.
  assert.match(hierarchy.innerHTML, /1<\/span>\s*<strong[^>]*>Project management<\/strong>/);
  assert.match(hierarchy.innerHTML, /2<\/span>\s*<strong[^>]*>Civil works<\/strong>/);
  assert.match(hierarchy.innerHTML, /data-wbs-id="WBS-2"/);
});

test("Documents surface is a live register page instead of a static read-model table", () => {
  const html = render("en", "documents");
  assert.match(html, /data-documents-page/);
  assert.match(html, /Project Documents/);
  assert.doesNotMatch(html, /id="cp-documents-register"/);
  assert.doesNotMatch(html, /data-document-detail-tab/);
});

test("Control page states honestly when no control-intelligence snapshot is loaded", () => {
  const html = render("en", "control");
  assert.match(html, /cp-control-window/);
  assert.match(html, /No control-intelligence snapshot is loaded for this project revision/);
  assert.match(html, /no analysis is calculated in the browser/);
});

test("Control page renders the stored control-room metrics, findings and actions", () => {
  const source = { source_id: "SRC-1", source_type: "activity", locator: "A-100", revision: 3 };
  const summary: WorkspaceControlSummary = {
    resultId: "CR-RESULT-1",
    generatedAt: "2026-11-04T10:00:00Z",
    summaryKey: "CONTROL_SUMMARY",
    metrics: { schedule_variance_days: 3, open_findings: 1 },
    findings: [{
      finding_id: "F-1",
      domain: "schedule",
      severity: "warning",
      title_key: "Schedule slip detected",
      detail_key: "Finish date moved beyond the stored baseline",
      source_refs: [source],
    }],
    proposedActions: [{
      action_id: "PA-1",
      action_type: "review",
      title_key: "Review the recovery plan",
      source_refs: [source],
      requires_approval: true,
    }],
  };
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    activeMenu: "control" as const,
    controlSummary: summary,
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const html = container.innerHTML;
  assert.match(html, /CR-RESULT-1/);
  assert.match(html, /2026-11-04T10:00:00Z/);
  assert.match(html, /schedule_variance_days/);
  assert.match(html, /<strong>3<\/strong>/);
  assert.match(html, /Schedule slip detected/);
  assert.match(html, /Finish date moved beyond the stored baseline/);
  assert.match(html, /Review the recovery plan/);
  assert.match(html, /Approval Required/);
  assert.match(html, /performs no client-side analysis/);
});

test("Activity Group and Sort defaults to WBS in English and Persian", () => {
  const english = render("en", "schedule");
  assert.match(english, /<select data-activity-group aria-label="Group by">\s*<option value="none">No grouping<\/option>\s*<option value="wbs" selected>WBS<\/option>/);
  assert.match(english, /<select data-activity-sort aria-label="Sort by">\s*<option value="">Original order<\/option>\s*<option value="wbs" selected>WBS<\/option>/);

  const persian = render("fa", "schedule");
  assert.match(persian, /گروه‌بندی بر اساس/);
  assert.match(persian, /<option value="wbs" selected>ساختار شکست<\/option>/);
});

test("Activity entry is localized and requires an authoritative WBS selection", () => {
  const empty = render("en", "schedule");
  assert.match(empty, /data-activity-create-form/);
  assert.match(empty, /name="activity_id"/);
  assert.match(empty, /name="duration_value"/);
  assert.match(empty, /name="wbs_id" required disabled/);
  const persian = render("fa", "schedule");
  assert.match(persian, /افزودن فعالیت/);
  assert.match(persian, /واحد مدت/);
  assert.match(persian, /name="activity_type"/);
  assert.match(persian, /نوع درصد تکمیل/);
  assert.match(persian, /وابسته به منابع/);
  assert.match(empty, /name="percent_complete_type"/);
  assert.match(empty, /name="duration_type"/);
  assert.match(persian, /نوع مدت/);
  assert.match(empty, /name="leveling_priority"/);
});

test("Activity create form dispatches typed fields and selected WBS to its callback", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const state = withWbsNodes(
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    [{ id: "WBS-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Root", sequenceNumber: 0, recordRevision: 1 }],
  );
  let created: { activityId: string; name: string; durationValue: number; durationUnit: string; wbsId: string; activityType: string; status: string; statusCode: string; percentCompleteType: string; durationType: string; costAccountId: string | null; levelingPriority: string } | null = null;
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    onActivityCreate: (input) => { created = input; },
  });
  const values: Record<string, { value: string }> = {
    '[name="activity_id"]': { value: " A-101 " },
    '[name="name"]': { value: " Foundation " },
    '[name="duration_value"]': { value: "2.5" },
    '[name="duration_unit"]': { value: "working-day" },
    '[name="wbs_id"]': { value: "WBS-1" },
    '[name="activity_type"]': { value: "Resource Dependent" },
    '[name="status"]': { value: "In Progress" },
    '[name="status_code"]': { value: "Active" },
    '[name="percent_complete_type"]': { value: "PHYSICAL" },
    '[name="duration_type"]': { value: "Fixed Units" },
    '[name="leveling_priority"]': { value: "High" },
  };
  const form = {
    matches: (selector: string) => selector === "[data-activity-create-form]",
    querySelector: (selector: string) => values[selector] ?? null,
  };
  let prevented = false;
  listeners.get("submit")?.({ target: form, preventDefault: () => { prevented = true; } } as unknown as Event);
  assert.equal(prevented, true);
  assert.deepEqual(created, {
    activityId: "A-101",
    name: "Foundation",
    durationValue: 2.5,
    durationUnit: "working-day",
    wbsId: "WBS-1",
    activityType: "Resource Dependent",
    status: "In Progress",
    statusCode: "Active",
    percentCompleteType: "PHYSICAL",
    durationType: "Fixed Units",
    costAccountId: null,
    levelingPriority: "High",
  });
});

test("rendered schedule surface exposes localized label and implemented status", () => {
  const html = render("en", "schedule");

  assert.match(html, /<strong>Schedule<\/strong>/);
  assert.match(html, /data-surface-status="implemented">Implemented<\/span>/);
  assert.match(html, /Activity Grid/);
  assert.match(html, /Gantt Chart/);
});

test("Activities window exposes a real Layout Options dialog with current timescale and relationship visibility", () => {
  const english = render("en", "schedule");
  assert.match(english, /data-layout-options-open/);
  assert.match(english, /data-layout-options-dialog/);
  assert.match(english, /data-layout-timescale/);
  assert.match(english, /data-layout-links/);
  assert.match(english, /Show relationship lines/);
  assert.match(english, /Display interval/);

  const persian = render("fa", "schedule");
  assert.match(persian, /گزینه‌های چیدمان/);
  assert.match(persian, /مقیاس زمانی/);
  assert.match(persian, /نمایش خطوط روابط/);
});

test("Activity Details exposes the Bottom Layout Options tab customization dialog", () => {
  const html = render("en", "schedule");
  assert.match(html, /data-activity-details-options-open/);
  assert.match(html, /data-activity-details-options-dialog/);
  assert.match(html, /data-activity-detail-visible="general" checked/);
  assert.match(html, /data-activity-detail-visible="risks" checked/);
  assert.match(html, /Customize Activity Details/);
  assert.match(html, /Choose which detail tabs are visible/);
});

test("Activities Layout Options inventories top and bottom chart layouts without enabling unimplemented renderers", () => {
  const html = render("en", "schedule");
  assert.match(html, /data-top-layout/);
  assert.match(html, /Activity Table \+ Gantt Chart/);
  assert.match(html, /Activity Network/);
  assert.match(html, /Activity Usage Spreadsheet/);
  assert.match(html, /Resource Usage Profile/);
  assert.match(html, /data-bottom-layout/);
  assert.match(html, /Show critical path/);
  assert.match(html, /Show progress line/);
  assert.match(html, /Show baseline bars/);
  assert.match(html, /disabled>Activity Network/);
});

test("Activities Details renders the complete Version 26 tab inventory without fabricating unloaded records", () => {
  const html = render("en", "schedule");
  for (const tab of ["general", "status", "resources", "predecessors", "successors", "relationships", "codes", "notebook", "steps", "wps-docs", "expenses", "issues", "risks", "summary", "udfs", "update-history", "calendar"]) {
    assert.ok(html.includes(`data-activity-detail-tab="${tab}"`), `missing Activity Details tab: ${tab}`);
  }
  assert.match(html, /Select an activity in the table or Gantt chart/);
});
test("workspace view leaves window tabs to the single desktop tab bar instead of duplicating them", () => {
  const state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    openWindows: ["project", "schedule"],
  });
  assert.doesNotMatch(container.innerHTML, /class="cp-window-tabs"/);
  assert.doesNotMatch(container.innerHTML, /data-window-tab=/);
  assert.doesNotMatch(container.innerHTML, /class="cp-window-tab/);
});

test("View menu Timescale command opens the current window Layout Options dialog", () => {
  const listeners = new Map<string, (event: Event) => void>();
  let opened = false;
  const dialog = { showModal: () => { opened = true; }, setAttribute: () => {} };
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: (selector: string) => selector === "[data-layout-options-dialog]" ? dialog : null,
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  renderMainWorkspace(
    container as unknown as HTMLElement,
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
  );
  const target = { dataset: { shellCommand: "Timescale" }, closest: () => target };
  listeners.get("click")?.({ target } as unknown as Event);
  assert.equal(opened, true);
});

test("rendered surfaces carry the status their data path supports", () => {
  const html = render("en", "reports");

  assert.match(html, /<strong>Reports<\/strong>/);
  assert.match(html, /data-surface-status="partial">Partial<\/span>/);
  assert.match(html, /Reports/);
  assert.match(html, /Print/);
});

test("rendered navigation surface follows Persian locale and RTL direction", () => {
  const html = render("fa", "schedule");

  assert.match(html, /dir="rtl"/);
  assert.match(html, /<strong>زمان‌بندی<\/strong>/);
  assert.match(html, /جدول فعالیت‌ها/);
  assert.match(html, /گانت/);
  assert.match(html, /data-surface-status="implemented">پیاده‌سازی‌شده<\/span>/);
});


test("menu selection wiring forwards the selected workspace surface", () => {
  const state = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  const selected: WorkspaceMenuKey[] = [];
  let clickListener: ((event: Event) => void) | undefined;
  const reportsButton = {
    dataset: { menu: "reports" },
    closest: () => reportsButton,
  };
  const container: RenderContainer & { addEventListener: (event: string, listener: (event: Event) => void) => void } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "click") clickListener = listener; },
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    onMenuSelect: (menu) => selected.push(menu),
  });
  clickListener?.({ target: reportsButton } as unknown as Event);
  assert.deepEqual(selected, ["reports"]);
});


test("selection-only rerenders update DOM incrementally", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  const attributes: Array<[string, string]> = [];
  const activityRow = {
    dataset: { activityId: "A-1" },
    classList: { toggled: [] as Array<[string, boolean]>, toggle(name: string, value: boolean) { this.toggled.push([name, value]); } },
    setAttribute(name: string, value: string) { attributes.push([name, value]); },
  };
  const ganttRow = {
    dataset: { ganttActivityId: "A-1" },
    classList: { toggled: [] as Array<[string, boolean]>, toggle(name: string, value: boolean) { this.toggled.push([name, value]); } },
    setAttribute(name: string, value: string) { attributes.push([name, value]); },
  };
  const details = { innerHTML: "" };
  const container = {
    innerHTML: "",
    querySelectorAll: (selector: string) => selector === "[data-activity-id]"
      ? [activityRow]
      : selector === "[data-gantt-activity-id]"
        ? [ganttRow]
        : [],
    querySelector: (selector: string) => selector === "#cp-details" ? details : null,
    addEventListener: () => {},
  };

  renderMainWorkspace(container as unknown as HTMLElement, base);
  const initialHtml = container.innerHTML;
  renderMainWorkspace(container as unknown as HTMLElement, { ...base, selectedActivityId: "A-1" });

  assert.equal(container.innerHTML, initialHtml);
  assert.deepEqual(activityRow.classList.toggled, [["is-selected", true]]);
  assert.deepEqual(ganttRow.classList.toggled, [["is-selected", true]]);
  assert.ok(attributes.some(([name, value]) => name === "aria-selected" && value === "true"));
  assert.ok(attributes.some(([name, value]) => name === "aria-pressed" && value === "true"));
  assert.match(details.innerHTML, /A-1/);
});

test("activity deselection also stays incremental", () => {
  const base = { ...createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  ), selectedActivityId: "A-1" };
  const activityRow = {
    dataset: { activityId: "A-1" },
    classList: { toggled: [] as Array<[string, boolean]>, toggle(name: string, value: boolean) { this.toggled.push([name, value]); } },
    setAttribute: () => {},
  };
  const ganttRow = {
    dataset: { ganttActivityId: "A-1" },
    classList: { toggled: [] as Array<[string, boolean]>, toggle(name: string, value: boolean) { this.toggled.push([name, value]); } },
    setAttribute: () => {},
  };
  const details = { innerHTML: "" };
  const container = {
    innerHTML: "",
    querySelectorAll: (selector: string) => selector === "[data-activity-id]"
      ? [activityRow]
      : selector === "[data-gantt-activity-id]"
        ? [ganttRow]
        : [],
    querySelector: (selector: string) => selector === "#cp-details" ? details : null,
    addEventListener: () => {},
  };

  renderMainWorkspace(container as unknown as HTMLElement, base);
  const initialHtml = container.innerHTML;
  renderMainWorkspace(container as unknown as HTMLElement, { ...base, selectedActivityId: null });

  assert.equal(container.innerHTML, initialHtml);
  assert.deepEqual(activityRow.classList.toggled, [["is-selected", false]]);
  assert.deepEqual(ganttRow.classList.toggled, [["is-selected", false]]);
  assert.match(details.innerHTML, /—/);
});

test("full rerenders do not accumulate delegated workspace listeners", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  const registrations: string[] = [];
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string) => { registrations.push(type); },
  };

  renderMainWorkspace(container as unknown as HTMLElement, base);
  renderMainWorkspace(container as unknown as HTMLElement, { ...base, locale: "fa", direction: "rtl" });

  assert.deepEqual(registrations, [
    "click", "click", "contextmenu", "pointerdown", "keydown",
    "scroll", "focusout", "toggle", "pointerdown", "input", "submit", "click", "contextmenu", "dblclick", "keydown", "change",
  ]);
});

test("delegated activity events use the latest render callbacks after incremental updates", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  let clickListener: ((event: Event) => void) | undefined;
  const activityTarget = {
    dataset: { activityId: "A-1" },
    closest: () => activityTarget,
  };
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "click") clickListener = listener;
    },
  };

  const firstSelected: string[] = [];
  const secondSelected: string[] = [];
  renderMainWorkspace(container as unknown as HTMLElement, base, {
    onActivitySelect: (activityId) => firstSelected.push(activityId),
  });
  renderMainWorkspace(container as unknown as HTMLElement, {
    ...base,
    selectedActivityId: "A-1",
  }, {
    onActivitySelect: (activityId) => secondSelected.push(activityId),
  });

  clickListener?.({ target: activityTarget } as unknown as Event);

  assert.deepEqual(firstSelected, []);
  assert.deepEqual(secondSelected, ["A-1"]);
});

test("menu-only rerenders replace only the navigation surface", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  const navigation = { outerHTML: "" };
  const addMenu = { outerHTML: "" };
  const menuButtons = [
    { dataset: { menu: "schedule" }, setAttribute: () => {} },
    { dataset: { menu: "reports" }, setAttribute: () => {} },
  ];
  const container = {
    innerHTML: "",
    querySelectorAll: (selector: string) => selector === "[data-menu]" ? menuButtons : [],
    querySelector: (selector: string) => selector === ".cp-navigation-surface"
      ? navigation
      : selector === "[data-context-add]" ? addMenu : null,
    addEventListener: () => {},
  };

  renderMainWorkspace(container as unknown as HTMLElement, base);
  const initialHtml = container.innerHTML;
  renderMainWorkspace(container as unknown as HTMLElement, { ...base, activeMenu: "reports" });

  assert.equal(container.innerHTML, initialHtml);
  assert.ok(navigation.outerHTML.includes("<strong>Reports</strong>"));
  assert.ok(navigation.outerHTML.includes('data-surface-status="partial"'));
  // The incremental path repaints the contextual Add menu for the new window.
  assert.match(addMenu.outerHTML, /This window has no create action\./);
  assert.doesNotMatch(addMenu.outerHTML, /project\.add-activity/);
});

test("incremental selection rerenders avoid workspace innerHTML replacement", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  let html = "";
  let innerHtmlWrites = 0;
  const container = {
    get innerHTML() {
      return html;
    },
    set innerHTML(value: string) {
      innerHtmlWrites += 1;
      html = value;
    },
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener: () => {},
  };

  renderMainWorkspace(container as unknown as HTMLElement, base);
  assert.equal(innerHtmlWrites, 1);

  renderMainWorkspace(container as unknown as HTMLElement, {
    ...base,
    selectedActivityId: "A-1",
  });

  assert.equal(innerHtmlWrites, 1);
});

test("representative activity sets avoid full workspace replacement on selection", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  const activities = Array.from({ length: 500 }, (_, index) => ({
    id: `A-${index + 1}`,
    wbsId: "WBS-1",
    code: `ACT-${index + 1}`,
    name: `Activity ${index + 1}`,
    cells: {},
  }));
  const state = { ...base, activities };
  let html = "";
  let innerHtmlWrites = 0;
  let initialHtmlLength = 0;
  const container = {
    get innerHTML() {
      return html;
    },
    set innerHTML(value: string) {
      innerHtmlWrites += 1;
      html = value;
      if (innerHtmlWrites === 1) initialHtmlLength = value.length;
    },
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener: () => {},
  };

  renderMainWorkspace(container as unknown as HTMLElement, state);
  renderMainWorkspace(container as unknown as HTMLElement, {
    ...state,
    selectedActivityId: "A-250",
  });

  assert.equal(activities.length, 500);
  assert.ok(initialHtmlLength > 5000);
  assert.equal(innerHtmlWrites, 1);
  assert.equal(container.innerHTML.length, initialHtmlLength);
});

test("WBS selection still uses a full render because it clears activity selection", () => {
  const base = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    selectedActivityId: "A-1",
  };
  let html = "";
  let innerHtmlWrites = 0;
  const container = {
    get innerHTML() {
      return html;
    },
    set innerHTML(value: string) {
      innerHtmlWrites += 1;
      html = value;
    },
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener: () => {},
  };

  renderMainWorkspace(container as unknown as HTMLElement, base);
  assert.equal(innerHtmlWrites, 1);

  renderMainWorkspace(container as unknown as HTMLElement, {
    ...base,
    selectedWbsId: "WBS-1",
    selectedActivityId: null,
  });

  assert.equal(innerHtmlWrites, 2);
});

test("renderer honors visible workspace panel flags", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    visiblePanels: {
      project_wbs: false,
      activity_grid: true,
      gantt: false,
      details: false,
    },
  };
  const container: RenderContainer = {
    innerHTML: "",
    querySelectorAll: () => [],
  };
  renderMainWorkspace(container as unknown as HTMLElement, state);

  assert.match(container.innerHTML, /class="cp-panel cp-wbs" hidden/);
  assert.match(container.innerHTML, /class="cp-panel cp-gantt" hidden/);
  assert.match(container.innerHTML, /class="cp-panel cp-details" hidden/);
  assert.match(container.innerHTML, /class="cp-panel cp-grid"/);
});


test("Persian workspace localizes accessibility and chooser labels", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "fa",
    ),
    p6FieldRegistry: {
      registry_version: "p6-field-registry.v1",
      reference_product: "Oracle Primavera P6 Professional",
      reference_version: "V1",
      status: "verified",
      fields: [
        {
          field_id: "activity.activity_id",
          subject_area: "activity",
          p6_field: "Activity ID",
          display_name: "شناسه فعالیت",
          data_type: "string",
          writable: false,
          computed: false,
          disposition: "verified",
        },
      ],
    } as const,
    p6Layout: {
      schema_version: "p6-layout.v1",
      scope: "project",
      view_id: "activity",
      revision: 1,
      columns: [
        {
          field_id: "activity.activity_id",
          visible: true,
          order: 0,
          width: 120,
          label: undefined,
          alignment: "start",
          pinned: false,
          frozen: false,
        },
      ],
    } as const,
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);

  assert.match(container.innerHTML, /aria-label="منوی اصلی"/);
  assert.match(container.innerHTML, /aria-label="انتخاب‌گر فیلد"/);
  assert.match(container.innerHTML, /<strong>فیلدها<\/strong>/);
  assert.match(container.innerHTML, /aria-label="حذف: شناسه فعالیت"/);
  assert.doesNotMatch(container.innerHTML, /aria-label="Main Menu"/);
  assert.doesNotMatch(container.innerHTML, /P6 Field Chooser/);
  assert.doesNotMatch(container.innerHTML, /aria-label="حذف"/);
  const visibleText = container.innerHTML.replace(/<[^>]*>/g, " ");
  assert.doesNotMatch(visibleText, /Oracle|Primavera|P6/i);
});


test("P6 chooser width controls forward authoritative presentation changes", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    p6FieldRegistry: {
      registry_version: "p6-field-registry.v1",
      reference_product: "Oracle Primavera P6 Professional",
      reference_version: "26",
      status: "active",
      fields: [{
        field_id: "activity.activity_id",
        subject_area: "activity",
        p6_field: "Activity ID",
        display_name: "Activity ID",
        data_type: "string",
        writable: false,
        computed: false,
        disposition: "supported",
      }],
    } as const,
    p6Layout: {
      schema_version: "p6-layout.v1",
      scope: "project",
      view_id: "activity-grid",
      revision: 1,
      columns: [{
        field_id: "activity.activity_id",
        visible: true,
        order: 0,
        width: 120,
        alignment: "start",
        pinned: false,
        frozen: false,
      }],
    } as const,
  };
  const changes: Array<{ fieldId: string; width: number }> = [];
  let clickListener: ((event: Event) => void) | undefined;
  const widthButton = {
    dataset: { p6FieldWidth: "activity.activity_id", p6FieldWidthDelta: "increase" },
    closest: () => widthButton,
  };
  const container: RenderContainer & { addEventListener: (event: string, listener: (event: Event) => void) => void } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "click") clickListener = listener; },
  };

  renderMainWorkspace(container as unknown as HTMLElement, state, {
    onP6FieldWidthChange: (fieldId, width) => changes.push({ fieldId, width }),
  });
  clickListener?.({ target: widthButton } as unknown as Event);

  assert.deepEqual(changes, [{ fieldId: "activity.activity_id", width: 140 }]);
  assert.match(container.innerHTML, /title="Wider"/);
  assert.match(container.innerHTML, /aria-label="Wider"/);
  assert.match(container.innerHTML, /title="Narrower"/);
  assert.match(container.innerHTML, /aria-label="Narrower"/);
  assert.ok(container.innerHTML.includes('data-p6-field-alignment="activity.activity_id"'));
  assert.match(container.innerHTML, /aria-label="Align left"/);
  assert.match(container.innerHTML, /aria-label="Align center"/);
  assert.match(container.innerHTML, /aria-label="Align right"/);
  assert.ok(container.innerHTML.includes('data-p6-field-pin="activity.activity_id"'));
  assert.match(container.innerHTML, /aria-label="Pin"/);
  assert.ok(container.innerHTML.includes('data-p6-field-freeze="activity.activity_id"'));
  assert.match(container.innerHTML, /aria-label="Freeze"/);
});


test("layout history controls render localized state and dispatch undo, redo and restore", () => {
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    p6FieldRegistry: {
      registry_version: "p6-field-registry.v1",
      reference_product: "Oracle Primavera P6 Professional",
      reference_version: "26",
      status: "active",
      fields: [{
        field_id: "activity.activity_id",
        subject_area: "activity",
        p6_field: "Activity ID",
        display_name: "Activity ID",
        data_type: "string",
        writable: false,
        computed: false,
        disposition: "supported",
      }],
    } as const,
    p6Layout: {
      schema_version: "p6-layout.v1",
      scope: "project",
      view_id: "activity-grid",
      revision: 4,
      columns: [{
        field_id: "activity.activity_id",
        visible: true,
        order: 0,
        width: 120,
        alignment: "start",
        pinned: false,
        frozen: false,
      }],
    } as const,
  };
  const events: string[] = [];
  let clickListener: ((event: Event) => void) | undefined;
  const undoButton = {
    dataset: { p6LayoutUndo: "" },
    closest: () => undoButton,
  };
  const redoButton = {
    dataset: { p6LayoutRedo: "" },
    closest: () => redoButton,
  };
  const restoreButton = {
    dataset: { p6LayoutRestore: "" },
    closest: () => restoreButton,
  };
  const revisionSelect = { value: "3" };
  const container: RenderContainer & {
    addEventListener: (event: string, listener: (event: Event) => void) => void;
    querySelector: (selector: string) => unknown;
  } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "click") clickListener = listener; },
    querySelector: (selector) => selector === "[data-p6-layout-revision-select]" ? revisionSelect : null,
  };

  renderMainWorkspace(container as unknown as HTMLElement, state, {
    layoutHistory: {
      canUndo: true,
      canRedo: false,
      noticeKey: "restored",
      revisions: [
        { revision: 4, columnCount: 1 },
        { revision: 3, columnCount: 2 },
        { revision: 1, columnCount: 1 },
      ],
    },
    onP6LayoutUndo: () => events.push("undo"),
    onP6LayoutRedo: () => events.push("redo"),
    onP6LayoutRestore: (revision) => events.push(`restore:${revision}`),
  });

  assert.ok(container.innerHTML.includes("data-p6-layout-undo"));
  assert.ok(container.innerHTML.includes("data-p6-layout-redo"));
  assert.match(container.innerHTML, /Layout revision restored\./);
  assert.match(container.innerHTML, /aria-label="Layout history"/);
  assert.match(container.innerHTML, /data-p6-layout-revision-select/);
  assert.match(container.innerHTML, /<option value="3">R3 · 2 column\(s\)<\/option>/);
  assert.match(container.innerHTML, /<option value="1">R1 · 1 column\(s\)<\/option>/);
  assert.doesNotMatch(container.innerHTML, /<option value="4">/);
  const undoMarkup = container.innerHTML.match(/<button[^>]*data-p6-layout-undo[^>]*>/)?.[0] ?? "";
  const redoMarkup = container.innerHTML.match(/<button[^>]*data-p6-layout-redo[^>]*>/)?.[0] ?? "";
  const restoreMarkup = container.innerHTML.match(/<button[^>]*data-p6-layout-restore[^>]*>/)?.[0] ?? "";
  assert.ok(!undoMarkup.includes("disabled"), "undo must be enabled when canUndo is true");
  assert.ok(redoMarkup.includes("disabled"), "redo must be disabled when canRedo is false");
  assert.ok(!restoreMarkup.includes("disabled"), "restore must be enabled when older revisions exist");

  clickListener?.({ target: undoButton } as unknown as Event);
  clickListener?.({ target: redoButton } as unknown as Event);
  clickListener?.({ target: restoreButton } as unknown as Event);
  assert.deepEqual(events, ["undo", "redo", "restore:3"]);
});

test("layout restore control stays disabled without an older revision", () => {
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    p6FieldRegistry: {
      registry_version: "p6-field-registry.v1",
      reference_product: "Oracle Primavera P6 Professional",
      reference_version: "26",
      status: "active",
      fields: [{
        field_id: "activity.activity_id",
        subject_area: "activity",
        p6_field: "Activity ID",
        display_name: "Activity ID",
        data_type: "string",
        writable: false,
        computed: false,
        disposition: "supported",
      }],
    } as const,
    p6Layout: {
      schema_version: "p6-layout.v1",
      scope: "project",
      view_id: "activity-grid",
      revision: 1,
      columns: [{
        field_id: "activity.activity_id",
        visible: true,
        order: 0,
        width: 120,
        alignment: "start",
        pinned: false,
        frozen: false,
      }],
    } as const,
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    layoutHistory: { canUndo: true, canRedo: false, revisions: [{ revision: 1, columnCount: 1 }] },
  });
  const selectMarkup = container.innerHTML.match(/<select[^>]*data-p6-layout-revision-select[^>]*>/)?.[0] ?? "";
  const restoreMarkup = container.innerHTML.match(/<button[^>]*data-p6-layout-restore[^>]*>/)?.[0] ?? "";
  assert.ok(selectMarkup.includes("disabled"));
  assert.ok(restoreMarkup.includes("disabled"));
  assert.match(container.innerHTML, /No earlier layout revision is available\./);
});

test("P6 chooser exposes hidden authoritative fields", () => {  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), p6FieldRegistry: { registry_version: "p6-field-registry.v1", reference_product: "Oracle Primavera P6 Professional", reference_version: "26", status: "active", fields: [{ field_id: "activity.activity_id", subject_area: "activity", p6_field: "Activity ID", display_name: "Activity ID", data_type: "string", writable: false, computed: false, disposition: "supported" }] } as const, p6Layout: { schema_version: "p6-layout.v1", scope: "project", view_id: "activity-grid", revision: 1, columns: [{ field_id: "activity.activity_id", visible: false, order: 0, width: 120, alignment: "start", pinned: false, frozen: false }] } as const };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /data-p6-field-visibility="activity\.activity_id"/);
  assert.match(container.innerHTML, /data-p6-field-visible="true"/);
  assert.match(container.innerHTML, /aria-label="Show: Activity ID"/);
  assert.match(container.innerHTML, /aria-label="Remove: Activity ID"/);
  assert.doesNotMatch(container.innerHTML, /aria-label="Remove"/);
});


test("P6 field chooser offers Add all only while fields are available", () => {
  const registry = {
    registry_version: "p6-field-registry.v1",
    reference_product: "Oracle Primavera P6 Professional",
    reference_version: "26",
    status: "active",
    fields: [
      { field_id: "activity.activity_id", subject_area: "activity", p6_field: "Activity ID", display_name: "Activity ID", data_type: "string", writable: false, computed: false, disposition: "supported" },
      { field_id: "activity.duration", subject_area: "activity", p6_field: "Duration", display_name: "Duration", data_type: "duration", writable: false, computed: true, disposition: "supported" },
    ],
  } as const;
  const layout = {
    schema_version: "p6-layout.v1",
    scope: "project",
    view_id: "activity-grid",
    revision: 1,
    columns: [{ field_id: "activity.activity_id", visible: true, order: 0, width: 120, alignment: "start", pinned: false, frozen: false }],
  } as const;
  const partial = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), p6FieldRegistry: registry, p6Layout: layout };
  const partialContainer: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(partialContainer as unknown as HTMLElement, partial);
  assert.match(partialContainer.innerHTML, /data-p6-field-add-all/);
  assert.match(partialContainer.innerHTML, /aria-label="Add all"/);
  assert.match(partialContainer.innerHTML, /data-p6-field-add="activity\.duration"/);

  const complete = {
    ...partial,
    p6Layout: { ...layout, revision: 2, columns: [...layout.columns, { field_id: "activity.duration", visible: true, order: 1, width: 120, alignment: "start" as const, pinned: false, frozen: false }] },
  };
  const completeContainer: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(completeContainer as unknown as HTMLElement, complete);
  assert.doesNotMatch(completeContainer.innerHTML, /data-p6-field-add-all/);
});

test("P6 field chooser Add all forwards only fields missing from the layout", () => {
  const registry = {
    registry_version: "p6-field-registry.v1",
    reference_product: "Oracle Primavera P6 Professional",
    reference_version: "26",
    status: "active",
    fields: [
      { field_id: "activity.activity_id", subject_area: "activity", p6_field: "Activity ID", display_name: "Activity ID", data_type: "string", writable: false, computed: false, disposition: "supported" },
      { field_id: "activity.duration", subject_area: "activity", p6_field: "Duration", display_name: "Duration", data_type: "duration", writable: false, computed: true, disposition: "supported" },
      { field_id: "activity.status", subject_area: "activity", p6_field: "Status", display_name: "Status", data_type: "string", writable: false, computed: false, disposition: "supported" },
    ],
  } as const;
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    p6FieldRegistry: registry,
    p6Layout: {
      schema_version: "p6-layout.v1",
      scope: "project",
      view_id: "activity-grid",
      revision: 1,
      columns: [{ field_id: "activity.activity_id", visible: true, order: 0, width: 120, alignment: "start", pinned: false, frozen: false }],
    } as const,
  };
  const added: string[][] = [];
  let clickListener: ((event: Event) => void) | undefined;
  const target = { dataset: { p6FieldAddAll: "" }, closest: () => target };
  const container: RenderContainer & { addEventListener: (event: string, listener: (event: Event) => void) => void } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "click") clickListener = listener; },
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, { onP6FieldAddMany: (fieldIds) => added.push([...fieldIds]) });
  clickListener?.({ target } as unknown as Event);
  assert.deepEqual(added, [["activity.duration", "activity.status"]]);
});


test("P6 chooser rename control forwards the persisted presentation label", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), p6FieldRegistry: { registry_version: "p6-field-registry.v1", reference_product: "Oracle Primavera P6 Professional", reference_version: "26", status: "active", fields: [{ field_id: "activity.activity_id", subject_area: "activity", p6_field: "Activity ID", display_name: "Activity ID", data_type: "string", writable: false, computed: false, disposition: "supported" }] } as const, p6Layout: { schema_version: "p6-layout.v1", scope: "project", view_id: "activity-grid", revision: 1, columns: [{ field_id: "activity.activity_id", visible: true, order: 0, width: 120, alignment: "start", pinned: false, frozen: false }] } as const };
  const changes: Array<{ fieldId: string; label: string }> = [];
  let changeListener: ((event: Event) => void) | undefined;
  const input = { value: "Activity ID", dataset: { p6FieldRename: "activity.activity_id" }, closest: () => input };
  const container: RenderContainer & { addEventListener: (event: string, listener: (event: Event) => void) => void } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "change") changeListener = listener; },
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, { onP6FieldPresentationChange: (fieldId, patch) => { if (patch.label) changes.push({ fieldId, label: patch.label }); } });
  input.value = " Activity title ";
  changeListener?.({ target: input } as unknown as Event);
  assert.deepEqual(changes, [{ fieldId: "activity.activity_id", label: "Activity title" }]);
  assert.match(container.innerHTML, /data-p6-field-rename="activity\.activity_id"/);
  assert.match(container.innerHTML, /aria-label="Rename"/);
});


test("Gantt activity selection forwards to the shared Activity selection callback", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-1",
      wbsId: "W-1",
      code: "01",
      name: "Foundation",
      gantt: {
        start: "2026-09-01T00:00:00Z",
        finish: "2026-09-03T00:00:00Z",
        progressPercent: 25,
        critical: false,
      },
    }],
  };
  const selected: string[] = [];
  let clickListener: ((event: Event) => void) | undefined;
  const ganttRow = {
    dataset: { ganttActivityId: "A-1" },
    closest: () => ganttRow,
  };
  const container: RenderContainer & { addEventListener: (event: string, listener: (event: Event) => void) => void } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "click") clickListener = listener; },
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    onGanttActivitySelect: (activityId) => selected.push(activityId),
  });
  clickListener?.({ target: ganttRow } as unknown as Event);
  assert.deepEqual(selected, ["A-1"]);
  assert.match(container.innerHTML, /data-gantt-activity-id="A-1"/);
  assert.match(container.innerHTML, /tabindex="0"/);
});


test("interactive Gantt board is exposed as a region instead of an image", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-1", wbsId: "W-1", code: "01", name: "Foundation",
      gantt: { start: "2026-09-01T00:00:00Z", finish: "2026-09-03T00:00:00Z", progressPercent: 25, critical: false },
    }],
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /class="cp-gantt-board" role="region" aria-label="Gantt Chart"/);
  assert.doesNotMatch(container.innerHTML, /class="cp-gantt-board" role="img"/);
});


test("Help's timescale drags move the window and the width only", () => {
  const base = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-1", wbsId: "W-1", code: "01", name: "Foundation",
      gantt: { start: "2026-09-01T00:00:00Z", finish: "2026-09-10T00:00:00Z", progressPercent: 25, critical: false },
    }],
    ganttScale: "day" as const,
  };
  const paint = (patch: { ganttPanDays?: number; ganttZoom?: number }): string => {
    const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
    renderMainWorkspace(container as unknown as HTMLElement, { ...base, ...patch });
    return container.innerHTML;
  };
  const tickDates = (markup: string): string[] =>
    [...markup.matchAll(/data-gantt-tick="(\d{4}-\d{2}-\d{2})"/g)].map((match) => match[1] ?? "");
  const windowOf = (markup: string): { start: string; end: string; days: number } => {
    const match = /data-gantt-days="([\d.]+)" data-gantt-window-start="([^"]*)" data-gantt-window-end="([^"]*)"/.exec(markup);
    if (!match) throw new Error("board carries no measured window");
    return { days: Number(match[1]), start: match[2] ?? "", end: match[3] ?? "" };
  };
  // The bar is read out of its own box, so the assertion is arithmetic against
  // the window the board publishes rather than a copied pixel figure.
  const barBox = (markup: string): { left: number; width: number } => {
    const match = /class="cp-gantt-bar cp-gantt-bar-task[^"]*"[^>]{0,400}?style="left:([-\d.]*)%;width:([-\d.]+)%/.exec(markup);
    if (!match) throw new Error("task bar carries no box");
    return { left: Number(match[1]), width: Number(match[2]) };
  };
  const contentWidth = (markup: string): number =>
    Number(/--cp-gantt-content-width:(\d+)px/.exec(markup)?.[1] ?? Number.NaN);

  const plain = paint({});
  // Help's two gestures each have an owner row in the markup, so the affordance
  // exists without a hover, and the board states the gesture it currently carries.
  assert.match(plain, /class="cp-gantt-timescale-groups" data-timescale-group-unit="[a-z]+" data-gantt-axis-pan="/);
  assert.match(plain, /class="cp-gantt-timescale-ticks" data-gantt-axis-stretch="true"/);
  assert.match(plain, /data-gantt-pan-days="0" data-gantt-zoom="1"/);
  const plainWindow = windowOf(plain);
  const plainTicks = tickDates(plain);
  assert.equal(plainWindow.start, "2026-09-01");
  assert.equal(plainTicks.length >= 9, true, `expected a daily axis, got ${plainTicks.length} ticks`);
  assert.deepEqual(barBox(plain), { left: 0, width: 100 });

  // The major-unit drag: the printed dates and the drawn window move by exactly
  // the dragged days, and the bar leaves the view because the window passed it,
  // not because its stored dates changed.
  const panned = paint({ ganttPanDays: -5 });
  const pannedWindow = windowOf(panned);
  assert.equal(pannedWindow.start, "2026-08-27");
  assert.equal(pannedWindow.end, "2026-09-05");
  assert.equal(pannedWindow.days, plainWindow.days);
  assert.match(panned, /data-gantt-pan-days="-5"/);
  const pannedTicks = tickDates(panned);
  assert.equal(pannedTicks.length, plainTicks.length);
  pannedTicks.forEach((date, index) => {
    const shift = Math.round((Date.parse(`${date}T00:00:00Z`) - Date.parse(`${plainTicks[index]}T00:00:00Z`)) / GANTT_DAY_MS);
    assert.equal(shift, -5, `tick ${index} moved ${shift} days`);
  });
  const expectedShift = (5 / plainWindow.days) * 100;
  const box = barBox(panned);
  assert.equal(Math.abs(box.left - barBox(plain).left - expectedShift) < 0.01, true, `pan moved the bar by ${box.left}%, expected ${expectedShift}`);
  assert.equal(box.width < barBox(plain).width, true, "clipping a scrolled-past bar is the whole point of a pan");
  // The same gesture in the other direction reaches the later dates instead.
  assert.equal(windowOf(paint({ ganttPanDays: 4 })).start, "2026-09-05");

  // The minor-unit drag buys width and nothing else: the axis still names the same
  // dates and the bar keeps its percentages, so it is a stretch rather than a zoom level.
  const stretched = paint({ ganttZoom: 2 });
  assert.equal(contentWidth(plain), GANTT_CONTENT_WIDTH.day);
  assert.equal(contentWidth(stretched), GANTT_CONTENT_WIDTH.day * 2);
  assert.match(stretched, /data-gantt-zoom="2"/);
  assert.deepEqual(tickDates(stretched), plainTicks);
  assert.deepEqual(barBox(stretched), barBox(plain));
  // Past the bound the board stops widening, so a wild drag cannot grow the page.
  assert.equal(contentWidth(paint({ ganttZoom: 999 })), Math.round(GANTT_CONTENT_WIDTH.day * GANTT_ZOOM_MAX));
});

test("details complementary landmark is named by its heading", () => {
  const state = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /class="cp-panel cp-details"[^>]*aria-labelledby="cp-details-heading"/);
  assert.match(container.innerHTML, /<h2 id="cp-details-heading">Details<\/h2>/);
});


test("interactive Gantt rows expose button selection semantics", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-1", wbsId: "W-1", code: "01", name: "Foundation",
      gantt: { start: "2026-09-01T00:00:00Z", finish: "2026-09-03T00:00:00Z", progressPercent: 25, critical: false },
    }],
    selectedActivityId: "A-1",
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /class="cp-gantt-row is-selected is-group-end" role="button" data-gantt-activity-id="A-1" tabindex="0" aria-pressed="true" aria-label="A-1 — Foundation"/);
  assert.doesNotMatch(container.innerHTML, /cp-gantt-row[^>]*aria-selected=/);
});


test("interactive Activity Grid exposes grid row selection semantics", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-1", wbsId: "W-1", code: "01", name: "Foundation",
      cells: { activity_name: "Foundation" },
    }],
    selectedActivityId: "A-1",
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /<table role="grid" aria-label="Activity Grid" aria-multiselectable="true"[^>]*>/);
  assert.match(container.innerHTML, /<thead><tr role="row">/);
  assert.match(container.innerHTML, /<th role="columnheader" scope="col"/);
  assert.match(container.innerHTML, /<tr role="row" data-activity-id="A-1" data-activity-kind="task" tabindex="0" aria-selected="true" aria-label="A-1"/);
  assert.match(container.innerHTML, /<td role="gridcell"[^>]*><span class="cp-p6-tree-guides"[^>]*><span class="cp-p6-activity-cell">.*A-1<\/span><\/span><\/td>/);
});


test("the activity grid marks every row in the shared selection", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [
      { id: "A-1", wbsId: "W-1", code: "01", name: "Foundation", cells: { activity_name: "Foundation" } },
      { id: "A-2", wbsId: "W-1", code: "02", name: "Walls", cells: { activity_name: "Walls" } },
      { id: "A-3", wbsId: "W-1", code: "03", name: "Roof", cells: { activity_name: "Roof" } },
    ],
    selectedActivityId: "A-2",
    selectedActivityIds: ["A-1", "A-2"],
    selectionAnchorId: "A-1",
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const selected = [...container.innerHTML.matchAll(/data-activity-id="(A-\d)"[^>]*aria-selected="true"/g)].map((match) => match[1]);
  assert.deepEqual(selected, ["A-1", "A-2"]);
  assert.match(container.innerHTML, /data-activity-id="A-3"[^>]*aria-selected="false"/);
});

test("Gantt activity selection responds to Enter and Space keyboard activation", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-1",
      wbsId: "W-1",
      code: "01",
      name: "Foundation",
      gantt: {
        start: "2026-09-01T00:00:00Z",
        finish: "2026-09-03T00:00:00Z",
        progressPercent: 25,
        critical: false,
      },
    }],
  };
  const selected: string[] = [];
  let keydownListener: ((event: Event) => void) | undefined;
  const ganttRow = {
    dataset: { ganttActivityId: "A-1" },
    closest: () => ganttRow,
  };
  const container: RenderContainer & { addEventListener: (event: string, listener: (event: Event) => void) => void } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "keydown") keydownListener = listener; },
  };

  renderMainWorkspace(container as unknown as HTMLElement, state, {
    onGanttActivitySelect: (activityId) => selected.push(activityId),
  });

  const preventDefaultCalls: string[] = [];
  keydownListener?.({ key: "Enter", target: ganttRow, preventDefault: () => { preventDefaultCalls.push("Enter"); } } as unknown as KeyboardEvent);
  keydownListener?.({ key: " ", target: ganttRow, preventDefault: () => { preventDefaultCalls.push("Space"); } } as unknown as KeyboardEvent);

  assert.deepEqual(selected, ["A-1", "A-1"]);
  assert.deepEqual(preventDefaultCalls, ["Enter", "Space"]);
});

test("Activity Grid selection responds to Enter and Space keyboard activation", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-1",
      wbsId: "W-1",
      code: "01",
      name: "Foundation",
      cells: { activity_name: "Foundation" },
    }],
  };
  const selected: string[] = [];
  let keydownListener: ((event: Event) => void) | undefined;
  const gridRow = {
    dataset: { activityId: "A-1" },
    closest: () => gridRow,
  };
  const container: RenderContainer & { addEventListener: (event: string, listener: (event: Event) => void) => void } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "keydown") keydownListener = listener; },
  };

  renderMainWorkspace(container as unknown as HTMLElement, state, {
    onActivitySelect: (activityId) => selected.push(activityId),
  });

  const preventDefaultCalls: string[] = [];
  keydownListener?.({ key: "Enter", target: gridRow, preventDefault: () => { preventDefaultCalls.push("Enter"); } } as unknown as KeyboardEvent);
  keydownListener?.({ key: " ", target: gridRow, preventDefault: () => { preventDefaultCalls.push("Space"); } } as unknown as KeyboardEvent);

  assert.deepEqual(selected, ["A-1", "A-1"]);
  assert.deepEqual(preventDefaultCalls, ["Enter", "Space"]);
});

test("Activity Grid renders P6 alignment, pinned, and frozen presentation", () => {
  const registry = {
    registry_version: "p6-field-registry.v1" as const,
    reference_product: "Oracle Primavera P6 Professional" as const,
    reference_version: "26",
    status: "active",
    fields: [
      { field_id: "code", subject_area: "activity", p6_field: "ActivityId", display_name: "Code", data_type: "string" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "duration", subject_area: "activity", p6_field: "OriginalDuration", display_name: "Duration", data_type: "duration" as const, writable: false, computed: true, disposition: "supported" },
    ],
  };
  const layout = {
    schema_version: "p6-layout.v1" as const,
    scope: "project" as const,
    view_id: "activity-grid",
    revision: 1,
    columns: [
      { field_id: "code", visible: true, order: 0, width: 140, alignment: "center" as const, pinned: true, frozen: true },
      { field_id: "duration", visible: true, order: 1, width: 110, alignment: "end" as const, pinned: false, frozen: false },
    ],
  };
  let state = setP6Presentation(createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  ), registry, layout);
  state = {
    ...state,
    activities: [{ id: "A-1", wbsId: "W-1", code: "01", name: "Foundation", cells: { duration: 4 } }],
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /data-column-alignment="center"/);
  assert.match(container.innerHTML, /data-column-pinned="true"/);
  assert.match(container.innerHTML, /data-column-frozen="true"/);
  assert.match(container.innerHTML, /class="cp-p6-column is-pinned is-frozen"/);
  assert.match(container.innerHTML, /style="text-align:center;width:140px;--cp-wbs-level:#[0-9a-f]{6};--cp-p6-sticky-offset:0px"/);
});


test("Activity Grid offsets multiple pinned/frozen columns without overlap", () => {
  const registry = {
    registry_version: "p6-field-registry.v1" as const,
    reference_product: "Oracle Primavera P6 Professional" as const,
    reference_version: "26",
    status: "active",
    fields: [
      { field_id: "code", subject_area: "activity", p6_field: "ActivityId", display_name: "Code", data_type: "string" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "name", subject_area: "activity", p6_field: "ActivityName", display_name: "Name", data_type: "string" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "duration", subject_area: "activity", p6_field: "OriginalDuration", display_name: "Duration", data_type: "duration" as const, writable: false, computed: true, disposition: "supported" },
    ],
  };
  const layout = {
    schema_version: "p6-layout.v1" as const,
    scope: "project" as const,
    view_id: "activity-grid",
    revision: 1,
    columns: [
      { field_id: "code", visible: true, order: 0, width: 140, alignment: "start" as const, pinned: true, frozen: false },
      { field_id: "name", visible: true, order: 1, width: 200, alignment: "start" as const, pinned: true, frozen: false },
      { field_id: "duration", visible: true, order: 2, width: 110, alignment: "end" as const, pinned: false, frozen: true },
    ],
  };
  let state = setP6Presentation(createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  ), registry, layout);
  state = { ...state, activities: [{ id: "A-1", wbsId: "W-1", code: "01", name: "Foundation", cells: { duration: 4 } }] };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);

  assert.match(container.innerHTML, /data-column-pinned="true"[^>]*style="[^"]*--cp-p6-sticky-offset:140px/);
  assert.match(container.innerHTML, /data-column-frozen="true"[^>]*style="[^"]*--cp-p6-sticky-offset:340px/);
  assert.match(container.innerHTML, /<td role="gridcell"[^>]*data-column-pinned="true"[^>]*style="[^"]*--cp-p6-sticky-offset:140px/);
  assert.match(container.innerHTML, /<td role="gridcell"[^>]*data-column-frozen="true"[^>]*style="[^"]*--cp-p6-sticky-offset:340px/);
});

test("WBS panel renders the persisted hierarchy including nodes with no activities", () => {
  let state = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  state = withWbsNodes(state, [
    {
      id: "W-ROOT", parentKind: "project", parentWbsId: null,
      localCode: "1", name: "Project <Root>", sequenceNumber: 0, recordRevision: 1,
    },
    {
      id: "W-FOUNDATION", parentKind: "wbs", parentWbsId: "W-ROOT",
      localCode: "2", name: "Foundation", sequenceNumber: 10, recordRevision: 1,
    },
    {
      id: "W-EMPTY", parentKind: "wbs", parentWbsId: "W-ROOT",
      localCode: "3", name: "Package with no activities", sequenceNumber: 20, recordRevision: 1,
    },
  ]);
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /class="cp-wbs-table" data-wbs-table role="treegrid"/);
  assert.match(container.innerHTML, /data-wbs-id="W-ROOT"/);
  assert.match(container.innerHTML, /data-wbs-id="W-FOUNDATION"/);
  assert.match(container.innerHTML, /data-wbs-id="W-EMPTY"/);
  assert.match(container.innerHTML, /aria-level="2"/);
  assert.match(container.innerHTML, /Project &lt;Root&gt;/);
  assert.ok(container.innerHTML.indexOf("Foundation") < container.innerHTML.indexOf("Package with no activities"));
  assert.doesNotMatch(container.innerHTML, /data-wbs-id="A-/);
});

test("WBS table and chart render the same persisted nodes in the same order", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const hierarchy = { innerHTML: "" };
  const chartButton = {
    dataset: { wbsView: "chart" } as Record<string, string>,
    setAttribute: () => undefined,
    classList: { toggle: () => undefined },
  };
  const container = {
    innerHTML: "",
    querySelector: (selector: string) => (selector === "[data-wbs-hierarchy]" ? hierarchy : null),
    querySelectorAll: (selector: string) => (selector === "[data-wbs-view]" ? [chartButton] : []),
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  let state = withWbsNodes(
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    [
      { id: "W-B", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "B", name: "Second package", sequenceNumber: 30, recordRevision: 1 },
      { id: "W-ROOT", parentKind: "project", parentWbsId: null, localCode: "1", name: "Project root", sequenceNumber: 1, recordRevision: 1 },
      { id: "W-A1", parentKind: "wbs", parentWbsId: "W-A", localCode: "A.1", name: "Sub package", sequenceNumber: 5, recordRevision: 1 },
      { id: "W-A", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "A", name: "First package", sequenceNumber: 10, recordRevision: 1 },
    ],
  );
  state = withActivities(state, [
    { id: "ACT-1", wbsId: "W-A", code: "A100", name: "Activity one" },
    { id: "ACT-2", wbsId: "W-A", code: "A110", name: "Activity two" },
    { id: "ACT-3", wbsId: "W-ROOT", code: "A010", name: "Root activity" },
  ]);
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const tableOrder = [...container.innerHTML.matchAll(/class="cp-wbs-node[^"]*" data-wbs-id="([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(tableOrder, ["W-ROOT", "W-A", "W-A1", "W-B"]);
  assert.match(container.innerHTML, /<td class="cp-wbs-count-cell">2<\/td>/);
  const clickTarget = {
    dataset: { wbsView: "chart" },
    closest: (selector: string) => (selector.includes("[data-wbs-view]") ? chartButton : null),
  };
  listeners.get("click")?.({ target: clickTarget } as unknown as Event);
  const chartOrder = [...hierarchy.innerHTML.matchAll(/class="cp-wbs-chart-node[^"]*" data-wbs-id="([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(chartOrder, tableOrder);
});

test("activity grid date cells follow the selected display calendar without changing stored values", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
    "gregorian",
  );
  const dateColumn = {
    id: "start",
    label: "Start",
    dataType: "date" as const,
    editable: false,
    formula: null,
    width: 120,
    alignment: "center" as const,
    pinned: false,
    frozen: false,
  };
  const row = {
    id: "A130",
    wbsId: "civil",
    code: "A130",
    name: "Earthworks",
    cells: { start: "2026-10-07" },
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };

  renderMainWorkspace(
    container as unknown as HTMLElement,
    { ...base, columns: [dateColumn], activities: [row] },
  );
  assert.match(container.innerHTML, /data-column-id="start"[^>]*>(?:<span class="cp-p6-tree-guides"[^>]*>)?2026-10-07/);

  renderMainWorkspace(
    container as unknown as HTMLElement,
    { ...base, calendarMode: "jalali", columns: [dateColumn], activities: [row] },
  );
  assert.match(container.innerHTML, /data-column-id="start"[^>]*>(?:<span class="cp-p6-tree-guides"[^>]*>)?۱۴۰۵\/۰۷\/۱۵/);
  assert.doesNotMatch(container.innerHTML, />2026-10-07<\/td>/);
});

test("the Dates tab of User Preferences repaints a live grid cell", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
    "gregorian",
  );
  const dateColumn = {
    id: "start",
    label: "Start",
    dataType: "date" as const,
    editable: false,
    formula: null,
    width: 120,
    alignment: "center" as const,
    pinned: false,
    frozen: false,
  };
  const row = {
    id: "A130",
    wbsId: "civil",
    code: "A130",
    name: "Earthworks",
    cells: { start: "2026-10-07" },
  };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const renderWith = (formats: DisplayFormats): string => {
    renderMainWorkspace(
      container as unknown as HTMLElement,
      { ...base, columns: [dateColumn], activities: [row] },
      { presentation: { ...DEFAULT_PRESENTATION, formats } },
    );
    return container.innerHTML;
  };

  // Order, month name and separator are three controls of one saved preference
  // set, and the grid is the surface the reference shows them on.
  const preferred = renderWith(normalizeFormats({ dateOrder: "day-first", monthName: true, separator: "/" }));
  assert.match(preferred, /data-column-id="start"[^>]*>(?:<span class="cp-p6-tree-guides"[^>]*>)?07\/Oct\/2026/);
  assert.doesNotMatch(preferred, /data-column-id="start"[^>]*>(?:<span class="cp-p6-tree-guides"[^>]*>)?2026-10-07/);

  // The record keeps its ISO day, so going back to the defaults restores the
  // canonical reading without any repair to the stored date.
  assert.match(renderWith(DEFAULT_PRESENTATION.formats), /data-column-id="start"[^>]*>(?:<span class="cp-p6-tree-guides"[^>]*>)?2026-10-07/);
});

test("Activity Grid exposes a localized edit action for persisted activity rows", () => {
  const state = {
    ...createWorkspaceState(
      { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
      "en",
    ),
    activities: [{
      id: "A-101",
      wbsId: "WBS-1",
      code: "A-101",
      name: "Foundation",
      cells: { activity_name: "Foundation" },
    }],
  };
  const container: RenderContainer = {
    innerHTML: "",
    querySelectorAll: () => [],
  };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /data-activity-edit="A-101"/);
  assert.match(container.innerHTML, /Edit activity/);
});

test("logic panel renders persisted relationships and the grid shows predecessors", () => {
  let state = createWorkspaceState({ tenant_id: "t", project_id: "p", revision: 1 }, "en");
  state = withActivities(state, [
    { id: "A-1", wbsId: "W-1", code: "01", name: "Excavate", cells: {} },
    { id: "A-2", wbsId: "W-1", code: "02", name: "Concrete", cells: {} },
  ]);
  state = withRelationships(state, [{
    id: "R-1", predecessorId: "A-1", successorId: "A-2", type: "SS",
    lagValue: "1", lagUnit: "working-day", recordRevision: 1,
  }]);
  const container = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /id="cp-logic"/);
  assert.match(container.innerHTML, /data-relationship-create-form/);
  assert.match(container.innerHTML, /data-relationship-id="R-1"/);
  assert.match(container.innerHTML, /data-relationship-edit-form="R-1"/);
  assert.match(container.innerHTML, /data-relationship-revision="1"/);
  assert.match(container.innerHTML, /A-1 → A-2/);
  assert.match(container.innerHTML, /data-predecessors="A-2"[^>]*>A-1 SS\+1d</);
});

test("relationship create form dispatches the exact predecessor, successor, type and lag", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  let created: { predecessorId: string; successorId: string; type: string; lagValue: string; lagUnit: string } | null = null;
  renderMainWorkspace(
    container as unknown as HTMLElement,
    createWorkspaceState({ tenant_id: "t", project_id: "p", revision: 1 }, "en"),
    { onRelationshipCreate: (input) => { created = input; } },
  );
  const values: Record<string, { value: string }> = {
    '[name="predecessor_id"]': { value: "A-1" },
    '[name="successor_id"]': { value: "A-2" },
    '[name="relationship_type"]': { value: "SS" },
    '[name="lag_value"]': { value: " 1 " },
    '[name="lag_unit"]': { value: "working-day" },
  };
  const form = {
    matches: (selector: string) => selector === "[data-relationship-create-form]",
    querySelector: (selector: string) => values[selector] ?? null,
  };
  let prevented = false;
  listeners.get("submit")?.({ target: form, preventDefault: () => { prevented = true; } } as unknown as Event);
  assert.equal(prevented, true);
  assert.deepEqual(created, {
    predecessorId: "A-1",
    successorId: "A-2",
    type: "SS",
    lagValue: "1",
    lagUnit: "working-day",
  });
});

test("relationship edit form dispatches the stored id, revision and edited logic", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  let updated: {
    relationshipId: string;
    recordRevision: number;
    input: { predecessorId: string; successorId: string; type: string; lagValue: string; lagUnit: string };
  } | null = null;
  renderMainWorkspace(
    container as unknown as HTMLElement,
    createWorkspaceState({ tenant_id: "t", project_id: "p", revision: 1 }, "en"),
    {
      onRelationshipUpdate: (relationshipId, recordRevision, input) => {
        updated = { relationshipId, recordRevision, input };
      },
    },
  );
  const values: Record<string, { value: string }> = {
    '[name="predecessor_id"]': { value: "A-1" },
    '[name="successor_id"]': { value: "A-2" },
    '[name="relationship_type"]': { value: "FF" },
    '[name="lag_value"]': { value: " 2.5 " },
    '[name="lag_unit"]': { value: "working-hour" },
  };
  const form = {
    dataset: { relationshipEditForm: "R-1", relationshipRevision: "3" },
    matches: (selector: string) => selector === "[data-relationship-edit-form]",
    querySelector: (selector: string) => values[selector] ?? null,
  };
  let prevented = false;
  listeners.get("submit")?.({ target: form, preventDefault: () => { prevented = true; } } as unknown as Event);
  assert.equal(prevented, true);
  assert.deepEqual(updated, {
    relationshipId: "R-1",
    recordRevision: 3,
    input: {
      predecessorId: "A-1",
      successorId: "A-2",
      type: "FF",
      lagValue: "2.5",
      lagUnit: "working-hour",
    },
  });
});

function scheduledGanttState(locale: "en" | "fa" = "en", calendarMode: "gregorian" | "jalali" = "gregorian") {
  let state = createWorkspaceState({ tenant_id: "t", project_id: "p", revision: 1 }, locale, calendarMode);
  state = withActivities(state, [
    {
      id: "A-1", wbsId: "W-1", code: "01", name: "Excavate",
      gantt: { start: "2026-09-01T00:00:00Z", finish: "2026-09-03T00:00:00Z", progressPercent: 0, critical: true },
    },
    {
      id: "A-2", wbsId: "W-1", code: "02", name: "Concrete",
      gantt: { start: "2026-09-03T00:00:00Z", finish: "2026-09-05T00:00:00Z", progressPercent: 0, critical: true },
    },
    {
      id: "M-1", wbsId: "W-1", code: "M1", name: "Inspection milestone",
      gantt: { start: "2026-09-05T00:00:00Z", finish: "2026-09-05T00:00:00Z", progressPercent: 0, critical: true },
    },
  ]);
  return withRelationships(state, [
    { id: "R-FS", predecessorId: "A-1", successorId: "A-2", type: "FS", lagValue: "0", lagUnit: "working-day", recordRevision: 1 },
    { id: "R-SS", predecessorId: "A-1", successorId: "A-2", type: "SS", lagValue: "1", lagUnit: "working-day", recordRevision: 1 },
  ]);
}

test("Gantt renders persisted dependency arrows, a dated axis and milestone markers", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState());
  assert.match(container.innerHTML, /data-gantt-link="R-FS"/);
  assert.match(container.innerHTML, /data-link-type="FS"[^>]*data-link-from="A-1"[^>]*data-link-to="A-2"/);
  assert.match(container.innerHTML, /data-gantt-link="R-SS"/);
  assert.match(container.innerHTML, /data-link-type="SS"/);
  assert.match(container.innerHTML, /class="cp-gantt-link is-critical"[^>]*data-gantt-link="R-FS"/);
  assert.match(container.innerHTML, /marker-end="url\(#cp-gantt-arrow-critical\)"/);
  assert.match(container.innerHTML, /data-gantt-tick="2026-09-01"/);
  // The default month timescale prints the month over its period, like the
  // desktop reference, while the tick keeps the canonical ISO date.
  assert.match(container.innerHTML, /data-gantt-tick="2026-09-01"[^>]*>Sep</);
  assert.match(container.innerHTML, /data-gantt-grid="2026-09-01"/);
  assert.match(container.innerHTML, /data-gantt-scale-mode="month"/);
  assert.match(container.innerHTML, /data-gantt-scale="month" aria-pressed="true"/);
  assert.match(container.innerHTML, /data-gantt-scale="day" aria-pressed="false"/);
  assert.match(container.innerHTML, /data-gantt-bar-kind="critical" data-gantt-bar-row="1"/);
  assert.match(container.innerHTML, /data-gantt-bar-kind="milestone" data-gantt-bar-row="1" data-gantt-bar-shape="triangle-down"/);
  assert.equal((container.innerHTML.match(/class="cp-gantt-row/g) ?? []).length, 3);
  // Layout commands live once, in the application toolbar; the chart board
  // keeps only chart-local scale presets and the relationship toggle.
  assert.doesNotMatch(container.innerHTML, /data-gantt-command/);
  assert.match(container.innerHTML, /data-gantt-scale="day"/);
  assert.match(container.innerHTML, /data-gantt-relationships-toggle/);
});

test("Gantt axis shows the Jalali display date while keeping canonical tick dates", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState("fa", "jalali"));
  // The canonical ISO date stays on the tick, while the visible month label and
  // the tooltip use the Jalali display date.
  assert.match(container.innerHTML, /data-gantt-tick="2026-09-01"[^>]*title="۱۴۰۵\/۰۶\/۱۰"[^>]*>شهریور</);
});

test("Gantt scale buttons dispatch day/week/month/quarter/year and reject unknown modes", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const chosen: string[] = [];
  renderMainWorkspace(
    container as unknown as HTMLElement,
    scheduledGanttState(),
    { onGanttScaleChange: (mode) => chosen.push(mode) },
  );
  for (const mode of ["week", "month", "quarter", "year", "financial-period"]) {
    const button = { dataset: { ganttScale: mode }, closest: () => button };
    listeners.get("click")?.({ target: button } as unknown as Event);
  }
  assert.deepEqual(chosen, ["week", "month", "quarter", "year"]);
});

test("Gantt dependency line visibility is an accessible selectable presentation control", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const chosen: boolean[] = [];
  const state = scheduledGanttState();
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    onGanttRelationshipsChange: (visible) => chosen.push(visible),
  });
  assert.match(container.innerHTML, /data-gantt-relationships-toggle="false" aria-pressed="true"/);
  const hideButton = { dataset: { ganttRelationshipsToggle: "false" }, closest: () => hideButton };
  listeners.get("click")?.({ target: hideButton } as unknown as Event);
  const showButton = { dataset: { ganttRelationshipsToggle: "true" }, closest: () => showButton };
  listeners.get("click")?.({ target: showButton } as unknown as Event);
  assert.deepEqual(chosen, [false, true]);

  const hiddenContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(hiddenContainer as unknown as HTMLElement, {
    ...state,
    showGanttRelationships: false,
  });
  assert.match(hiddenContainer.innerHTML, /data-gantt-relationships-toggle="true" aria-pressed="false"/);
  assert.doesNotMatch(hiddenContainer.innerHTML, /class="cp-gantt-links"/);
});

test("the saved table presentation styles the real grid, rows, icons and line numbers", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({
    table: {
      fontFamily: "cairo",
      fontSize: 14,
      textColor: "#102030",
      backgroundColor: "#eef4f9",
      rowHeight: 30,
      rowHeightMode: "content",
      showIcons: true,
      lineNumbers: true,
    },
  });
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState(), { presentation });
  assert.match(container.innerHTML, /data-table-row-mode="content"/);
  assert.match(container.innerHTML, /data-show-icons="true"/);
  assert.match(container.innerHTML, /data-line-numbers="true"/);
  assert.match(container.innerHTML, /--cp-p6-row-height:30px/);
  assert.match(container.innerHTML, /--cp-p6-font-size:14px/);
  assert.match(container.innerHTML, /--cp-p6-text-color:#102030/);
  assert.match(container.innerHTML, /--cp-p6-bg-color:#eef4f9/);
  assert.match(container.innerHTML, /class="cp-p6-line-number">#</);
  assert.match(container.innerHTML, /class="cp-p6-line-number">1</);
  assert.match(container.innerHTML, /class="cp-p6-activity-icon is-task"/);
  assert.match(container.innerHTML, /class="cp-gantt-row[^"]*" role="button" data-gantt-activity-id="A-1"/);
});

test("bar styles change the real bar layers while the schedule facts stay untouched", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({
    bars: {
      task: { bodyColor: "#123456", borderColor: "#0a0b0c", height: 8, pattern: "hatched", labelField: "activity-name", labelPosition: "right" },
      critical: { visible: false },
      milestone: { visible: false },
      progress: { visible: false },
    },
  });
  const state = scheduledGanttState();
  renderMainWorkspace(container as unknown as HTMLElement, state, { presentation });
  assert.match(container.innerHTML, /data-gantt-bar-kind="task"[^>]*data-gantt-bar-shape="bar"[^>]*data-gantt-bar-pattern="hatched"/);
  assert.match(container.innerHTML, /--cp-bar-body:#123456/);
  assert.match(container.innerHTML, /class="cp-gantt-bar-label is-right"[^>]*>Excavate</);
  assert.doesNotMatch(container.innerHTML, /data-gantt-bar-kind="milestone"/);
  // The three activity rows and their persisted dependency links are unchanged.
  assert.equal((container.innerHTML.match(/class="cp-gantt-row/g) ?? []).length, 3);
  assert.match(container.innerHTML, /data-gantt-link="R-FS"/);
});

test("endpoint patterns paint the two markers separately from the body", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({
    bars: {
      task: { startShape: "diamond", finishShape: "triangle-up", pattern: "solid", startPattern: "striped", finishPattern: "outline" },
      critical: { visible: false },
      milestone: { visible: false },
      progress: { visible: false },
      summary: { visible: false },
      actual: { visible: false },
      baseline: { visible: false },
    },
  });
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState(), { presentation });
  // The shape class string stays exactly what the sibling assertions read; the pattern rides on its
  // own attribute, so Help's three fields each reach the element they name.
  assert.match(container.innerHTML, /class="cp-gantt-endpoint is-start is-diamond" data-gantt-endpoint-pattern="striped"/);
  assert.match(container.innerHTML, /class="cp-gantt-endpoint is-finish is-triangle-up" data-gantt-endpoint-pattern="outline"/);
  assert.match(container.innerHTML, /data-gantt-bar-pattern="solid"/);
  // A body pattern alone does not leak into either endpoint.
  const bodyOnly = { innerHTML: "", querySelectorAll: () => [] } as unknown as RenderContainer;
  renderMainWorkspace(bodyOnly as unknown as HTMLElement, scheduledGanttState(), {
    presentation: normalizePresentation({
      bars: {
        task: { startShape: "circle", finishShape: "circle", pattern: "hatched" },
        critical: { visible: false }, milestone: { visible: false }, progress: { visible: false },
        summary: { visible: false }, actual: { visible: false }, baseline: { visible: false },
      },
    }),
  });
  assert.match(bodyOnly.innerHTML, /class="cp-gantt-endpoint is-start is-circle" data-gantt-endpoint-pattern="solid"/);
  assert.doesNotMatch(bodyOnly.innerHTML, /data-gantt-endpoint-pattern="hatched"/);
});

test("grouping-band caps carry their own endpoint patterns", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({
    bars: {
      task: { visible: false }, critical: { visible: false }, milestone: { visible: false },
      progress: { visible: false }, actual: { visible: false }, baseline: { visible: false },
      summary: {
        visible: true, filter: "summary", bodyShape: "bar", startShape: "diamond", finishShape: "triangle-down",
        startPattern: "striped", finishPattern: "hatched", showForGroupingBands: true,
      },
    },
  });
  const state = withWbsNodes(scheduledGanttState(), [
    { id: "W-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Substructure", sequenceNumber: 1, recordRevision: 1 },
  ]);
  renderMainWorkspace(container as unknown as HTMLElement, state, { presentation });
  assert.match(container.innerHTML, /class="cp-gantt-endpoint is-start is-diamond" data-gantt-endpoint-pattern="striped"/);
  assert.match(container.innerHTML, /class="cp-gantt-endpoint is-finish is-triangle-down" data-gantt-endpoint-pattern="hatched"/);
});

test("bar labels mirror to the left of bars that reach the plotted right edge", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({
    bars: {
      task: { labelField: "activity-name", labelPosition: "right" },
      critical: { visible: false },
      milestone: { visible: false },
      progress: { visible: false },
    },
  });
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState(), { presentation });
  // A-1 finishes at the mid-timeline (Sep 3) and keeps its configured right
  // label; A-2 runs to the plotted finish (Sep 5) and is mirrored left so the
  // scrollable chart never clips it.
  assert.match(container.innerHTML, /class="cp-gantt-bar-label is-right" data-gantt-label-position="right">Excavate</);
  assert.match(container.innerHTML, /class="cp-gantt-bar-label is-left" data-gantt-label-position="left">Concrete</);
});

test("Gantt shades non-working periods from the persisted project calendar", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const base = scheduledGanttState();
  const state = {
    ...base,
    // The helper's timeline ends on Saturday 5 Sep, so move the milestone to
    // Tuesday 8 Sep to expose the full weekend inside the plotted range.
    activities: base.activities.map((activity) => activity.id === "M-1"
      ? { ...activity, gantt: { ...activity.gantt!, start: "2026-09-08T00:00:00Z", finish: "2026-09-08T00:00:00Z" } }
      : activity),
    projectCalendar: {
      status: "loaded" as const,
      calendarId: "CAL-1",
      calendarVersion: "1",
      workingWeekdays: [0, 1, 2, 3, 4],
      holidays: ["2026-09-03"],
      workingDates: [],
      nonWorkingDates: [],
      // No declared Hours per Time Period: the calendar offers no conversion basis.
      factors: { hours_per_day: null, hours_per_week: null, hours_per_month: null, hours_per_year: null },
      errorCode: null,
      dayFactsErrorCode: null,
    },
  };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /class="cp-gantt-nonworking"/);
  assert.match(container.innerHTML, /data-gantt-nonworking="holiday" data-nonworking-from="2026-09-03" data-nonworking-to="2026-09-03"/);
  assert.match(container.innerHTML, /data-gantt-nonworking="weekend" data-nonworking-from="2026-09-05" data-nonworking-to="2026-09-06"/);
});

test("Gantt applies persisted exception overrides over the snapshot shading", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const base = scheduledGanttState();
  const state = {
    ...base,
    activities: base.activities.map((activity) => activity.id === "M-1"
      ? { ...activity, gantt: { ...activity.gantt!, start: "2026-09-08T00:00:00Z", finish: "2026-09-08T00:00:00Z" } }
      : activity),
    projectCalendar: {
      status: "loaded" as const,
      calendarId: "CAL-1",
      calendarVersion: "1",
      workingWeekdays: [0, 1, 2, 3, 4],
      holidays: [],
      workingDates: ["2026-09-05"],
      nonWorkingDates: ["2026-09-04"],
      factors: { hours_per_day: null, hours_per_week: null, hours_per_month: null, hours_per_year: null },
      errorCode: null,
      dayFactsErrorCode: null,
    },
  };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  assert.match(container.innerHTML, /data-gantt-nonworking="holiday" data-nonworking-from="2026-09-04" data-nonworking-to="2026-09-04"/);
  assert.match(container.innerHTML, /data-gantt-nonworking="weekend" data-nonworking-from="2026-09-06" data-nonworking-to="2026-09-06"/);
  assert.doesNotMatch(container.innerHTML, /data-nonworking-from="2026-09-05"/);
});

test("Bars dialog can hide calendar non-working shading without touching bars or links", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const base = scheduledGanttState();
  const state = {
    ...base,
    activities: base.activities.map((activity) => activity.id === "M-1"
      ? { ...activity, gantt: { ...activity.gantt!, start: "2026-09-08T00:00:00Z", finish: "2026-09-08T00:00:00Z" } }
      : activity),
    projectCalendar: {
      status: "loaded" as const,
      calendarId: "CAL-1",
      calendarVersion: "1",
      workingWeekdays: [0, 1, 2, 3, 4],
      holidays: ["2026-09-03"],
      workingDates: [],
      nonWorkingDates: [],
      // No declared Hours per Time Period: the calendar offers no conversion basis.
      factors: { hours_per_day: null, hours_per_week: null, hours_per_month: null, hours_per_year: null },
      errorCode: null,
      dayFactsErrorCode: null,
    },
  };
  const presentation = normalizePresentation({ gantt: { showCalendarNonWorkingTime: false } });
  renderMainWorkspace(container as unknown as HTMLElement, state, { presentation });
  assert.doesNotMatch(container.innerHTML, /class="cp-gantt-nonworking"/);
  assert.doesNotMatch(container.innerHTML, /data-gantt-nonworking=/);
  // Bars, dependency links, axis and three activity rows still render from the
  // same persisted facts; only the background layer is absent.
  assert.equal((container.innerHTML.match(/class="cp-gantt-row/g) ?? []).length, 3);
  assert.match(container.innerHTML, /data-gantt-bar-kind="critical"/);
  assert.match(container.innerHTML, /data-gantt-link="R-FS"/);
  assert.match(container.innerHTML, /class="cp-gantt-axis"/);
});

test("Gantt does not shade any day without loaded calendar facts", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState());
  assert.doesNotMatch(container.innerHTML, /data-gantt-nonworking=/);
});

test("Gantt chart options drive labels, legend, sight lines and the progress line", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const state = {
    ...withWbsNodes(scheduledGanttState(), [
      { id: "W-1", parentKind: "project" as const, parentWbsId: null, localCode: "1", name: "Civil", sequenceNumber: 1, recordRevision: 1 },
    ]),
    // Day zoom exposes more than one tick, so the minor vertical sight lines exist.
    ganttScale: "day" as const,
  };
  const presentation = normalizePresentation({
    bars: { milestone: { visible: false }, progress: { visible: false } },
    gantt: {
      showBarLabels: false,
      labelFontSize: 13,
      labelColor: "#223344",
      sightLines: { beforeSummaries: true, rowInterval: 2, minorVertical: true },
      legend: { visible: true, position: "top" },
      progressLine: { visible: true, color: "#ff8800", thickness: 3 },
    },
  });
  renderMainWorkspace(container as unknown as HTMLElement, state, { presentation });
  assert.match(container.innerHTML, /data-bar-labels="false"/);
  assert.match(container.innerHTML, /--cp-bar-label-size:13px/);
  assert.match(container.innerHTML, /--cp-bar-label-color:#223344/);
  assert.match(container.innerHTML, /data-gantt-legend="top"/);
  assert.match(container.innerHTML, /cp-gantt-legend-item" data-gantt-legend-kind="task"/);
  assert.match(container.innerHTML, /class="cp-gantt-sight-line is-horizontal is-major"/);
  assert.match(container.innerHTML, /class="cp-gantt-sight-line is-horizontal is-minor"/);
  assert.match(container.innerHTML, /data-gantt-grid-minor=/);
  assert.match(container.innerHTML, /data-gantt-progress-line="\d+"/);
  assert.match(container.innerHTML, /--cp-progress-color:#ff8800/);
  // The read model exposes no Data Date, so no fabricated line is drawn.
  assert.doesNotMatch(container.innerHTML, /data-gantt-data-date=/);
});

test("an authoritative Data Date draws the line with the saved style", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({
    gantt: { dataDateLine: { visible: true, style: "dashed", thickness: 2, color: "#00aa55" } },
  });
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState(), { presentation, dataDate: "2026-09-03" });
  assert.match(container.innerHTML, /data-gantt-data-date="2026-09-03"/);
  assert.match(container.innerHTML, /cp-gantt-data-date is-dashed/);
  assert.match(container.innerHTML, /--cp-data-date-color:#00aa55/);
});

test("progress points are classified against the authoritative Data Date", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({ gantt: { progressLine: { visible: true } } });
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState(), { presentation, dataDate: "2026-09-03" });
  // A-1 starts before the date, A-2 starts on it, the milestone sits after it.
  assert.match(container.innerHTML, /data-gantt-progress-data-date="2026-09-03"/);
  assert.match(container.innerHTML, /data-gantt-progress-behind="1"/);
  assert.match(container.innerHTML, /data-gantt-progress-on="1"/);
  assert.match(container.innerHTML, /data-gantt-progress-ahead="1"/);
});

test("summary bars consume the configured summary style", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const presentation = normalizePresentation({
    bars: {
      summary: {
        bodyColor: "#0b5fa5",
        borderColor: "#063b69",
        height: 16,
        pattern: "hatched",
        startShape: "diamond",
        finishShape: "diamond",
        labelField: "activity-name",
        labelPosition: "right",
      },
    },
  });
  const state = withWbsNodes(scheduledGanttState(), [
    { id: "W-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Civil works", sequenceNumber: 1, recordRevision: 1 },
  ]);
  renderMainWorkspace(container as unknown as HTMLElement, state, { presentation });
  assert.match(container.innerHTML, /class="cp-gantt-summary-bar is-body-bar is-pattern-hatched"/);
  assert.match(container.innerHTML, /data-gantt-bar-pattern="hatched"/);
  assert.match(container.innerHTML, /height:16px/);
  assert.match(container.innerHTML, /--cp-bar-body:#0b5fa5/);
  assert.match(container.innerHTML, /cp-gantt-endpoint is-start is-diamond/);
  assert.match(container.innerHTML, /cp-gantt-endpoint is-finish is-diamond/);
  // The summary spans the whole plotted range, so it has no room for an
  // outside label and keeps it inside the finish edge.
  assert.match(container.innerHTML, /class="cp-gantt-bar-label is-inside-right" data-gantt-label-position="inside-right">Civil works</);
});

test("actual and baseline bars are drawn only from persisted date facts", () => {
  const planned: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(planned as unknown as HTMLElement, scheduledGanttState());
  assert.doesNotMatch(planned.innerHTML, /data-gantt-bar-kind="actual"/);
  assert.doesNotMatch(planned.innerHTML, /data-gantt-bar-kind="baseline"/);

  let state = createWorkspaceState({ tenant_id: "t", project_id: "p", revision: 1 });
  state = withActivities(state, [{
    id: "A-1", wbsId: "W-1", code: "01", name: "Excavate",
    gantt: { start: "2026-09-02T00:00:00Z", finish: "2026-09-04T00:00:00Z", progressPercent: 50, critical: false },
    cells: {
      "activity.actual_start": "2026-09-02T00:00:00Z",
      "activity.actual_finish": "2026-09-03T00:00:00Z",
      "activity.baseline_start": "2026-09-01T00:00:00Z",
      "activity.baseline_finish": "2026-09-04T00:00:00Z",
    },
  }]);
  const progressed: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(progressed as unknown as HTMLElement, state);
  assert.match(progressed.innerHTML, /data-gantt-bar-kind="actual" data-gantt-bar-row="2"/);
  assert.match(progressed.innerHTML, /data-gantt-bar-kind="baseline" data-gantt-bar-row="3"/);
  assert.match(progressed.innerHTML, /class="cp-gantt-progress"/);
});

test("Gantt board keeps chart-local controls and does not duplicate layout commands", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const commands: string[] = [];
  const scales: string[] = [];
  const relationships: boolean[] = [];
  renderMainWorkspace(container as unknown as HTMLElement, scheduledGanttState(), {
    onGanttCommand: (command) => commands.push(command),
    onGanttScaleChange: (mode) => scales.push(mode),
    onGanttRelationshipsChange: (visible) => relationships.push(visible),
  });
  for (const [key, value] of [["ganttCommand", "bars"], ["ganttScale", "week"], ["ganttRelationshipsToggle", "false"]] as const) {
    const button = { dataset: { [key]: value }, closest: () => button };
    listeners.get("click")?.({ target: button } as unknown as Event);
  }
  // Bars/font/preferences are owned once by the application toolbar; the
  // chart board only answers for scale presets and link visibility.
  assert.deepEqual(commands, []);
  assert.deepEqual(scales, ["week"]);
  assert.deepEqual(relationships, [false]);
});

test("project settings button dispatches a single open request", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  let opened = 0;
  renderMainWorkspace(
    container as unknown as HTMLElement,
    scheduledGanttState(),
    { onProjectSettings: () => { opened += 1; } },
  );
  assert.match(container.innerHTML, /data-project-settings/);
  const button = { dataset: { projectSettings: "true" }, closest: () => button };
  listeners.get("click")?.({ target: button } as unknown as Event);
  assert.equal(opened, 1);
});

test("WBS keeps its register window", () => {
  const html = render("en", "wbs");
  assert.ok(html.includes("Work Breakdown Structure"));
  assert.match(html, /No records are loaded for this project|WBS hierarchy/);
});

test("Risks is a first-class window mounted on the real risk register", () => {
  const html = render("en", "risks");
  assert.match(html, /data-risks-page/);
  assert.match(html, /Project Risks/);
  assert.doesNotMatch(html, /No records are loaded for this project/);
});

test("Thresholds is a first-class window mounted on the real monitoring register", () => {
  const html = render("en", "thresholds");
  assert.match(html, /data-thresholds-page/);
  assert.match(html, /Project Thresholds/);
  assert.doesNotMatch(html, /No records are loaded for this project/);
});

test("Issues is a first-class window mounted on the real issue register", () => {
  const html = render("en", "issues");
  assert.match(html, /data-issues-page/);
  assert.match(html, /Project Issues/);
  assert.doesNotMatch(html, /No records are loaded for this project/);
  // The window owns its details tabs; the shared bottom pane must not add a
  // second, generic surface underneath it.
  assert.match(html, /data-details-collapsed="true"/);
  assert.match(html, /<aside id="cp-details"[^>]*hidden/);
});

test("Expenses is a first-class window mounted on the real expense and cost-account registers", () => {
  const html = render("en", "expenses");
  assert.match(html, /data-expenses-page/);
  assert.match(html, /Project Expenses/);
  assert.doesNotMatch(html, /data-register-tab="expenses:costs"/);
});

test("Progress is a first-class window mounted on the shared activity progress service", () => {
  const html = render("en", "progress");
  assert.match(html, /data-progress-page/);
  assert.match(html, /Activity Progress/);
  assert.doesNotMatch(html, /Progress presentation reads the field records/);
});

test("Cost is a first-class window mounted on the shared cost and earned-value reads", () => {
  const html = render("en", "cost");
  assert.match(html, /data-cost-page/);
  assert.match(html, /Cost Overview/);
  assert.doesNotMatch(html, /procurement, change and claim records already loaded/i);
});

test("Resource Assignments is a first-class window mounted on the real assignment register", () => {
  const html = render("en", "assignments");
  assert.match(html, /data-assignments-page/);
  assert.doesNotMatch(html, /data-register-tab="assignments:costs"/);
});

test("Roles is a first-class window mounted on the real role register", () => {
  const roles = render("en", "roles");
  assert.match(roles, /data-roles-page/);
  assert.doesNotMatch(roles, /data-register-tab="roles:rates"/);
  assert.doesNotMatch(roles, /Role management is a visual shell only/);
  const tracking = render("en", "tracking");
  assert.match(tracking, /data-tracking-page/);
  assert.match(tracking, /aria-label="Project Tracking"/);
  assert.doesNotMatch(tracking, /data-tracking-layout/);
  assert.doesNotMatch(tracking, /not connected yet/);
});

test("Calendar Register opens as a first-class window with documented editor controls", () => {
  const html = render("en", "calendars");
  assert.match(html, /data-active-menu="calendars"/);
  assert.match(html, /Calendar Register/);
  assert.match(html, /Calendar Scope/);
  assert.match(html, /Workweek/);
  assert.match(html, /Exceptions and Holidays/);
  assert.match(html, /Assignments/);
  assert.match(html, /split shifts, multiple work intervals, overnight shifts/);
  assert.match(html, /Editing and saving are disabled until the authoritative calendar service/i);
});

test("Project and WBS Details use their Version 26 tab inventories and switch by window context", () => {
  const project = render("en", "project");
  for (const tab of ["general", "dates", "notebook", "budget-log", "spending-plan", "budget-summary", "funding", "codes", "defaults", "resources", "settings", "calculations", "planning-resources", "contract-management", "udfs"]) {
    assert.ok(project.includes(`data-project-detail-tab="${tab}"`), `missing Project Details tab: ${tab}`);
  }
  const reports = render("en", "reports");
  assert.doesNotMatch(reports, /data-activity-detail-tab=/);
  assert.doesNotMatch(reports, /data-project-detail-tab=/);
  assert.match(reports, /Select a record in this window to display its details/);

  const base = withWbsNodes(
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    [{ id: "WBS-1", parentKind: "project", parentWbsId: null, localCode: "1.1", name: "Structure", sequenceNumber: 1, recordRevision: 2 }],
  );
  const wbsState = { ...base, selectedWbsId: "WBS-1" };
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, wbsState);
  for (const tab of ["general", "notebook", "budget-log", "spending-plan", "budget-summary", "milestones", "documents", "earned-value", "planning-resources", "udfs"]) {
    assert.ok(container.innerHTML.includes(`data-wbs-detail-tab="${tab}"`), `missing WBS Details tab: ${tab}`);
  }
  assert.match(container.innerHTML, /WBS Details/);
  assert.match(container.innerHTML, /Structure/);
});

test("empty and preview-only modules show an explicit truthful surface", () => {
  const reports = render("en", "reports");
  assert.match(reports, /data-workspace-menu="reports"/);
  assert.match(reports, /data-reports-page/);

  const progress = render("fa", "progress");
  assert.match(progress, /data-workspace-menu="progress"/);
  assert.match(progress, /data-progress-page/);
  assert.match(progress, /پیشرفت هر فعالیت از سرویس مشترک فعالیت/);

  const documents = render("en", "documents");
  assert.match(documents, /data-documents-page/);

  const settings = render("en", "settings");
  assert.match(settings, /id="cp-settings-panel"[^>]*data-workspace-menu="settings"/);
});


test("desktop workbench renders one compact navigation rail, a full menu flyout and no artificial command strip", () => {
  const html = render("en", "schedule");
  assert.match(html, /class="[^"]*cp-navigation-tree/);
  const navigationStart = html.indexOf('data-tool-rail="left"');
  const navigationEnd = html.indexOf("</nav>", navigationStart);
  const navigationMarkup = html.slice(navigationStart, navigationEnd + 6);
  // The left rail is a registry-driven tool rail with its own families, not a
  // second copy of the 21-destination navigation tree.
  assert.equal((navigationMarkup.match(/data-tool-family="/g) ?? []).length, 6);
  assert.match(navigationMarkup, /data-tool-family="navigation"/);
  assert.match(navigationMarkup, /data-tool-add-remove/);
  assert.match(navigationMarkup, /data-nav-flyout-toggle/);
  const flyoutStart = html.indexOf('<div class="cp-p6-flyout" data-nav-flyout hidden>');
  assert.ok(flyoutStart > -1, "the full navigation flyout must be rendered");
  const flyoutEnd = html.indexOf('<div class="cp-p6-drawer', flyoutStart);
  const flyoutMarkup = html.slice(flyoutStart, flyoutEnd);
  assert.equal((flyoutMarkup.match(/data-menu=/g) ?? []).length, 21);
  assert.match(flyoutMarkup, /class="cp-p6-flyout-tree"/);
  assert.match(html, /Project workspace/);
  assert.match(html, /Planning &amp; execution/);
  assert.match(html, /Resources &amp; cost/);
  assert.doesNotMatch(html, /cp-context-command-bar/);
  assert.doesNotMatch(html, /cp-p6-activity-header/);
  assert.doesNotMatch(html, /Current window commands/);
  assert.match(html, /data-activity-create-open/);
  assert.match(html, /data-columns-open/);
  assert.match(html, /class="cp-p6-grid-actions"/);
  assert.doesNotMatch(html, /class="cp-window-tabs"/);
  assert.match(html, /class="cp-context-add-menu"/);
  assert.doesNotMatch(html, /class="cp-window-tab\b/);
  assert.match(html, /Calendars/);
  assert.match(html, /Roles/);
  assert.match(html, /Tracking/);
  assert.match(html, /Thresholds/);
});

test("the right rail leads with one Add command menu and never repeats left navigation", () => {
  const html = render("en", "schedule");
  const railStart = html.indexOf('<aside class="cp-comments-dock-rail cp-context-command-rail cp-tool-rail"');
  assert.ok(railStart > -1, "the context command rail must be rendered");
  const railEnd = html.indexOf("</aside>", railStart);
  const rail = html.slice(railStart, railEnd);

  // The Add menu is the fixed first control in the rail in both directions.
  assert.match(rail, /^<aside[^>]*>\s*<details class="cp-context-add-menu"/);
  assert.match(rail, /<summary role="button" aria-haspopup="menu" aria-expanded="false"[^>]*>\+<\/summary>/);
  assert.match(rail, /data-context-add-popup role="menu"/);
  // Contextual create commands dispatch through stable desktop command ids.
  assert.match(rail, /data-desktop-command="project.add-activity"/);
  assert.match(rail, /data-desktop-command="edit.link"/);
  // The rail adds record-level commands; the left rail keeps destinations only.
  assert.doesNotMatch(rail, /data-menu=/);
  assert.match(rail, /data-rail-action="assistant"/);
  assert.match(rail, /data-rail-action="details"/);
  assert.match(rail, /data-rail-action="notebook"/);
  assert.match(rail, /data-rail-action="comments"/);
  // Eighteen Version 26 families are registered on the right rail; the
  // Enterprise environment is reached from the Personal Workbench, not here. CB-62b: five of the
  // eighteen carry Help v26 Ch.2's "By default, this toolbar is not displayed." (pages.txt:4106,
  // :4300, :5039, :5475, :5520), so a first run paints thirteen of them.
  assert.equal((rail.match(/data-tool-family="/g) ?? []).length, 13);
  assert.doesNotMatch(rail, /data-tool-family="administrator"/, "Ch.2 hides the Administrator toolbar until Customize Toolbars shows it");
  assert.match(rail, /data-tool-family="project-tools"/);
  assert.match(rail, /data-tool-family="schedule"/);
  // WS-003: the rail paints the pane the view resolved — readWorkspaceTopLayout defaults to table + Gantt
  // (workspace-view.ts:481) — so the checked icon cannot drift from what the split actually shows.
  assert.match(rail, /data-tool-family="top-layout"/);
  assert.match(rail, /<button[^>]*data-tool-command-id="top\.gantt"[^>]*aria-pressed="true"/);
  assert.doesNotMatch(rail, /<button[^>]*data-tool-command-id="top\.table"[^>]*aria-pressed="true"/);
  // Help :6045-6048 hides the Activity Usage Spreadsheet row by default, so it is absent until customized.
  assert.doesNotMatch(rail, /data-tool-command-id="top\.usage-spreadsheet"/);
  // No write capability means every command stays visible but disabled with a
  // reason the user can read; nothing pretends the action succeeded.
  assert.match(rail, /data-desktop-command="project.add-activity" disabled aria-disabled="true"/);
  assert.match(rail, /Requires the project planner or administrator role\./);
  // Outside the Activities window there is no top pane to switch, so every Top Layout button states why it
  // cannot act instead of silently doing nothing (a rail-only click target has no menu fallback either).
  const projectRail = render("en", "project");
  assert.match(
    projectRail,
    /<button[^>]*data-tool-command-id="top\.table"[^>]*data-tool-disabled="true"/,
    "the Top Layout family is clickable in a window without a top pane",
  );
  assert.doesNotMatch(
    projectRail,
    /<button[^>]*data-tool-command-id="top\.[a-z-]+"[^>]*aria-pressed="true"/,
    "no Top Layout button may read pressed outside the schedule window",
  );
});

test("contextual Add commands follow the active window, selection and stored data", () => {
  const state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  const renderWith = (menu: WorkspaceMenuKey, options: Parameters<typeof renderMainWorkspace>[2]): string => {
    const container = { innerHTML: "", querySelectorAll: () => [] };
    renderMainWorkspace(container as unknown as HTMLElement, { ...state, activeMenu: menu }, options);
    return container.innerHTML;
  };

  const schedule = renderWith("schedule", { canWrite: true });
  assert.match(schedule, /data-desktop-command="project.add-activity"/);
  assert.match(schedule, /data-desktop-command="edit.link"/);
  // Without a selected activity the relationship command explains why it is off.
  assert.match(schedule, /data-desktop-command="edit.link" disabled aria-disabled="true"[^>]*>/);
  assert.match(schedule, /Select an activity in the register first\./);

  const wbs = renderWith("wbs", { canWrite: true });
  assert.match(wbs, /data-desktop-command="project.add-wbs"/);
  assert.match(wbs, /data-desktop-command="project.add-activity" disabled aria-disabled="true"/);
  assert.match(wbs, /Add a WBS element before creating activities\./);

  const resources = renderWith("resources", { canWrite: true });
  assert.match(resources, /data-desktop-command="resource.create"/);

  const calendars = renderWith("calendars", { canWrite: true });
  assert.match(calendars, /data-desktop-command="calendar.create" disabled aria-disabled="true"/);
  assert.match(calendars, /A base calendar must exist before a calendar can be created\./);

  const reports = renderWith("reports", { canWrite: true });
  assert.match(reports, /This window has no create action\./);
  const reportsAdd = reports.match(/<div class="cp-context-add-popup"[\s\S]*?<\/div>/);
  assert.ok(reportsAdd, "the contextual Add popup must be rendered");
  assert.doesNotMatch(reportsAdd[0], /data-desktop-command=/);

  // A viewer sees the same commands disabled instead of write controls vanishing
  // behind an ambiguous empty rail.
  const viewer = renderWith("documents", { canWrite: false });
  assert.match(viewer, /data-desktop-command="document.create" disabled aria-disabled="true"/);
});

test("desktop workbench exposes real keyboard-operable resize separators and reset commands instead of disabled placeholders", () => {
  const html = render("en", "schedule");
  assert.match(html, /data-panel-splitter role="separator" aria-orientation="vertical" tabindex="0"[^>]*aria-valuemin="25"[^>]*aria-valuemax="75"[^>]*aria-valuenow="50"/);
  assert.match(html, /data-details-splitter[^>]*role="separator" aria-orientation="horizontal" tabindex="0"[^>]*aria-valuemin="40"[^>]*aria-valuemax="80"[^>]*aria-valuenow="70"/);
  // Keyboard-operable separators advertise the printed Edit Column range,
  // not the old private 48-640 clamp (G57530-01 p. 58).
  assert.match(
    html,
    new RegExp(
      `data-column-resize="[^"]+" role="separator" aria-orientation="vertical"[^>]*aria-valuemin="${MIN_COLUMN_WIDTH}"[^>]*aria-valuemax="${MAX_COLUMN_WIDTH}"[^>]*aria-valuenow="\\d+"`,
    ),
  );
  assert.match(html, /data-layout-options-open/);
  assert.match(html, /data-reset-table-split/);
  assert.match(html, /data-reset-details-split/);
  assert.match(html, /data-reset-column-widths/);
  assert.doesNotMatch(html, /role="menuitem" disabled/);
  assert.doesNotMatch(html, /create workflow is not connected yet/);
});

test("Settings layout administration states honestly when no layout is loaded", () => {
  const html = render("en", "settings");
  assert.match(html, /data-settings-layout/);
  assert.match(html, /Layout Administration/);
  assert.match(html, /No saved activity-grid layout is loaded for this project revision/);
  assert.match(html, /id="cp-project-settings-open"/);
  assert.doesNotMatch(html, /data-p6-layout-undo/);
  assert.doesNotMatch(html, /data-p6-field-add/);
});

test("Settings layout administration reads the persisted layout and dispatches history actions", () => {
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    activeMenu: "settings" as const,
    p6FieldRegistry: {
      registry_version: "p6-field-registry.v1",
      reference_product: "Oracle Primavera P6 Professional",
      reference_version: "26",
      status: "active",
      fields: [
        {
          field_id: "activity.activity_id",
          subject_area: "activity",
          p6_field: "Activity ID",
          display_name: "Activity ID",
          data_type: "string",
          writable: false,
          computed: false,
          disposition: "supported",
        },
        {
          field_id: "activity.name",
          subject_area: "activity",
          p6_field: "Activity Name",
          display_name: "Activity Name",
          data_type: "string",
          writable: false,
          computed: false,
          disposition: "supported",
        },
      ],
    } as const,
    p6Layout: {
      schema_version: "p6-layout.v1",
      scope: "project",
      view_id: "activity-grid",
      revision: 4,
      columns: [
        {
          field_id: "activity.activity_id",
          visible: true,
          order: 0,
          width: 120,
          alignment: "start",
          pinned: false,
          frozen: false,
        },
        {
          field_id: "activity.name",
          visible: false,
          order: 1,
          width: 240,
          alignment: "start",
          pinned: false,
          frozen: false,
        },
      ],
    } as const,
  };
  const events: string[] = [];
  let clickListener: ((event: Event) => void) | undefined;
  const undoButton = { dataset: { p6LayoutUndo: "" }, closest: () => undoButton };
  const redoButton = { dataset: { p6LayoutRedo: "" }, closest: () => redoButton };
  const restoreButton = { dataset: { p6LayoutRestore: "" }, closest: () => restoreButton };
  const revisionSelect = { value: "2" };
  const container: RenderContainer & {
    addEventListener: (event: string, listener: (event: Event) => void) => void;
    querySelector: (selector: string) => unknown;
  } = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event, listener) => { if (event === "click") clickListener = listener; },
    querySelector: (selector) => selector === "[data-p6-layout-revision-select]" ? revisionSelect : null,
  };

  renderMainWorkspace(container as unknown as HTMLElement, state, {
    layoutHistory: {
      canUndo: true,
      canRedo: false,
      revisions: [
        { revision: 4, columnCount: 2 },
        { revision: 2, columnCount: 1 },
      ],
    },
    onP6LayoutUndo: () => events.push("undo"),
    onP6LayoutRedo: () => events.push("redo"),
    onP6LayoutRestore: (revision) => events.push(`restore:${revision}`),
  });

  assert.match(container.innerHTML, /data-settings-layout/);
  assert.match(container.innerHTML, /aria-label="Layout administration"/);
  assert.match(container.innerHTML, /<dt>Scope<\/dt><dd>project<\/dd>/);
  assert.match(container.innerHTML, /<dt>View<\/dt><dd>activity-grid<\/dd>/);
  assert.match(container.innerHTML, /<dt>Revision<\/dt><dd>R4<\/dd>/);
  assert.match(container.innerHTML, /<dt>Columns<\/dt><dd>1 \/ 2<\/dd>/);
  assert.match(container.innerHTML, /Field Registry · project · R4/);
  const undoMarkup = container.innerHTML.match(/<button[^>]*data-p6-layout-undo[^>]*>/)?.[0] ?? "";
  const redoMarkup = container.innerHTML.match(/<button[^>]*data-p6-layout-redo[^>]*>/)?.[0] ?? "";
  const restoreMarkup = container.innerHTML.match(/<button[^>]*data-p6-layout-restore[^>]*>/)?.[0] ?? "";
  assert.ok(!undoMarkup.includes("disabled"), "undo must be enabled when canUndo is true");
  assert.ok(redoMarkup.includes("disabled"), "redo must be disabled when canRedo is false");
  assert.ok(!restoreMarkup.includes("disabled"), "restore must be enabled when older revisions exist");
  assert.match(container.innerHTML, /<option value="2">R2 · 1 column\(s\)<\/option>/);
  assert.match(container.innerHTML, /Only the activity-grid layout is exposed/);

  clickListener?.({ target: undoButton } as unknown as Event);
  clickListener?.({ target: redoButton } as unknown as Event);
  clickListener?.({ target: restoreButton } as unknown as Event);
  assert.deepEqual(events, ["undo", "redo", "restore:2"]);
});

function wbsActivityState() {
  let state = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  state = withWbsNodes(state, [
    { id: "W-ROOT", parentKind: "project", parentWbsId: null, localCode: "1", name: "Project", sequenceNumber: 0, recordRevision: 1 },
    { id: "W-A", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "1.1", name: "Civil", sequenceNumber: 10, recordRevision: 1 },
    { id: "W-A1", parentKind: "wbs", parentWbsId: "W-A", localCode: "1.1.1", name: "Earthwork", sequenceNumber: 10, recordRevision: 1 },
    { id: "W-B", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "1.2", name: "Structure", sequenceNumber: 20, recordRevision: 1 },
  ]);
  return withActivities(state, [
    {
      id: "A-1", wbsId: "W-A1", code: "A1", name: "Excavate",
      cells: { duration: 2 },
      gantt: { start: "2026-09-01T00:00:00Z", finish: "2026-09-03T00:00:00Z", progressPercent: 50, critical: true },
    },
    {
      id: "A-2", wbsId: "W-A1", code: "A2", name: "Haul",
      cells: { duration: 2 },
      gantt: { start: "2026-09-03T00:00:00Z", finish: "2026-09-05T00:00:00Z", progressPercent: 100, critical: false },
    },
    {
      id: "B-1", wbsId: "W-B", code: "B1", name: "Rebar",
      cells: { duration: 2 },
      gantt: { start: "2026-09-02T00:00:00Z", finish: "2026-09-04T00:00:00Z", progressPercent: 0, critical: false },
    },
  ]);
}

test("activity grid renders colored WBS bands with expand controls and matching Gantt summary rows", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, wbsActivityState());
  const html = container.innerHTML;

  assert.match(html, /<tr role="row" data-wbs-row="W-ROOT" data-band-key="W-ROOT" data-wbs-level="1" data-wbs-depth="0" data-wbs-collapsed="false" tabindex="0" aria-label="1 Project" aria-expanded="true" class="cp-p6-wbs-band cp-p6-tree-band" style="--cp-wbs-level:#0000ff;--cp-wbs-ink:#ffff00;--cp-wbs-font-family:Tahoma, &quot;Segoe UI&quot;, sans-serif;--cp-wbs-font-size:11px;--cp-wbs-row-height:22px"/);
  assert.match(html, /data-wbs-row="W-A" data-band-key="W-A" data-wbs-level="2" data-wbs-depth="1"[^>]*style="--cp-wbs-level:#80ff80;--cp-wbs-ink:#000000;--cp-wbs-font-family:Tahoma/);
  assert.match(html, /data-wbs-row="W-A1" data-band-key="W-A1" data-wbs-level="3" data-wbs-depth="2"[^>]*style="--cp-wbs-level:#ffff00;--cp-wbs-ink:#0000ff;--cp-wbs-font-family:Tahoma/);
  // The band carries its own label composition: code and name by default, and
  // the "WBS" title only when Show Title is enabled.
  assert.match(html, /class="cp-p6-wbs-code">1\.1\.1</);
  assert.doesNotMatch(html, /class="cp-p6-wbs-title"/);
  assert.match(html, /data-wbs-toggle="W-ROOT" aria-expanded="true"[^>]*>−</);
  assert.match(html, /data-wbs-toggle="W-A1" aria-expanded="true"[^>]*>−</);
  assert.match(html, /data-rollup="display" title="Derived for display from 2 persisted child activities"[^>]*>4<\/td>/);
  assert.match(html, /data-activity-id="A-1"[^>]*data-wbs-depth="3"/);
  // Each level draws a solid vertical spine inside the tree cell, so the
  // parent/child extent is visible even on leaf rows.
  assert.match(html, /class="cp-p6-tree-guides" data-tree-depth="3" style="--cp-wbs-level:#ffff00"><span class="cp-p6-wbs-spine" data-spine-level="1" style="--cp-spine:#0000ff" aria-hidden="true"><\/span><span class="cp-p6-wbs-spine" data-spine-level="2" style="--cp-spine:#80ff80" aria-hidden="true"><\/span><span class="cp-p6-wbs-spine" data-spine-level="3" style="--cp-spine:#ffff00" aria-hidden="true"><\/span>/);
  // The reference chart has no frozen label pane: rows are bars only, and the
  // table already carries the hierarchy.
  assert.doesNotMatch(html, /cp-gantt-label/);
  assert.match(html, /class="cp-gantt-row cp-gantt-group-row" data-gantt-wbs-id="W-ROOT"[^>]*><div class="cp-gantt-track">/);
  // A dashed rule closes each WBS branch instead of ruling every row.
  assert.match(html, /class="cp-gantt-row is-group-end" role="button" data-gantt-activity-id="A-2"/);
  assert.equal((html.match(/is-group-end/g) ?? []).length, 2);
  // Summary bars use the classic black bar with downward triangle caps and the
  // reference "Finish, Activity ID  Activity Name" label.
  assert.match(html, /class="cp-gantt-summary-bar[^"]*"[^>]*--cp-bar-body:#000000[^>]*><span class="cp-gantt-endpoint is-start is-triangle-down"/);
  assert.match(html, />05-Sep-26, 1  Project</);
  assert.match(html, />03-Sep-26, A-1  Excavate</);
  assert.match(html, /data-wbs-expand-all/);
  assert.match(html, /data-wbs-collapse-all/);
  assert.match(html, /data-wbs-collapse-to/);
  assert.match(html, /class="cp-gantt-row cp-gantt-group-row" data-gantt-wbs-id="W-ROOT" data-gantt-depth="0"/);
  assert.match(html, /class="cp-gantt-row cp-gantt-group-row" data-gantt-wbs-id="W-A1" data-gantt-depth="2"/);
  assert.match(html, /data-gantt-summary="derived" data-gantt-wbs-id="W-ROOT"/);
  assert.equal((html.match(/data-gantt-summary="derived"/g) ?? []).length, 4);
});

/** Every summary bar painted on a WBS/grouping band, with the bar kind it uses. */
function groupBandBars(html: string): Array<{ wbsId: string; kind: string }> {
  return [...html.matchAll(/data-gantt-summary="derived" data-gantt-wbs-id="([^"]*)" data-gantt-bar-kind="([^"]*)"/g)]
    .map(([, wbsId, kind]) => ({ wbsId, kind }));
}

/** The markup of every bar painted on one WBS grouping band, in paint order. */
function bandBarMarkup(html: string, wbsId: string): string[] {
  const marker = `data-gantt-summary="derived" data-gantt-wbs-id="${wbsId}"`;
  return [...html.matchAll(/data-gantt-summary="derived" data-gantt-wbs-id="[^"]*"[\s\S]*?<\/div>/g)]
    .map((match) => match[0])
    .filter((bar) => bar.startsWith(marker));
}

function renderWbsBands(state: () => ReturnType<typeof wbsActivityState>, presentation: WorkspacePresentation): string {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state(), { presentation });
  return container.innerHTML;
}

test("grouping bands paint exactly the bars selected in Bar Settings", () => {
  // The summary kind owns the band by default, so an existing layout keeps
  // drawing one derived bar per WBS band.
  assert.deepEqual(groupBandBars(renderWbsBands(wbsActivityState, DEFAULT_PRESENTATION)), [
    { wbsId: "W-ROOT", kind: "summary" },
    { wbsId: "W-A", kind: "summary" },
    { wbsId: "W-A1", kind: "summary" },
    { wbsId: "W-B", kind: "summary" },
  ]);

  // Turning the switch off for every bar removes the band bar but not the band.
  const bare = normalizePresentation({ bars: { summary: { showForGroupingBands: false } } });
  const bareHtml = renderWbsBands(wbsActivityState, bare);
  assert.deepEqual(groupBandBars(bareHtml), []);
  assert.match(bareHtml, /class="cp-gantt-row cp-gantt-group-row" data-gantt-wbs-id="W-ROOT"/);

  // A different kind can take the band over, keeping its own persisted colour.
  const taskBands = normalizePresentation({
    bars: { summary: { showForGroupingBands: false }, task: { showForGroupingBands: true } },
  });
  const taskHtml = renderWbsBands(wbsActivityState, taskBands);
  assert.deepEqual(groupBandBars(taskHtml).map((bar) => bar.kind), ["task", "task", "task", "task"]);
  assert.match(
    taskHtml,
    new RegExp(
      `data-gantt-summary="derived" data-gantt-wbs-id="W-A1" data-gantt-bar-kind="task"[^>]*--cp-bar-body:${taskBands.bars.task.bodyColor}`,
    ),
  );

  // Two opted-in bars stack as separate layers on the same band, in Bar Styles
  // list order, and only the summary kind keeps the band label.
  const layered = renderWbsBands(
    wbsActivityState,
    normalizePresentation({ bars: { task: { showForGroupingBands: true } } }),
  );
  assert.deepEqual(groupBandBars(layered).filter((bar) => bar.wbsId === "W-A").map((bar) => bar.kind).sort(), [
    "summary",
    "task",
  ]);
  const layeredBand = bandBarMarkup(layered, "W-A");
  assert.equal(layeredBand.length, 2);
  assert.equal(layeredBand.filter((bar) => bar.includes("cp-gantt-bar-label")).length, 1);
  assert.match(layeredBand.find((bar) => bar.includes("cp-gantt-bar-label")) ?? "", /data-gantt-bar-kind="summary"/);
});

test("Show bar when collapsed adds a band bar only to the collapsed branch", () => {
  const presentation = normalizePresentation({
    bars: { summary: { showForGroupingBands: false, showWhenCollapsed: true } },
  });
  let state = wbsActivityState();

  assert.deepEqual(groupBandBars(renderWbsBands(() => state, presentation)), []);

  setCollapsedWbsIds(state.context.project_id, ["W-A"]);
  const collapsedHtml = renderWbsBands(() => state, presentation);
  assert.match(collapsedHtml, /class="cp-gantt-row cp-gantt-group-row[^"]*" data-gantt-wbs-id="W-A" data-gantt-depth="1"/);
  assert.deepEqual(groupBandBars(collapsedHtml), [{ wbsId: "W-A", kind: "summary" }]);
  setCollapsedWbsIds(state.context.project_id, []);
});

function wbsMoveState(selectedWbsId: string | null) {
  let state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  state = withWbsNodes(state, [
    { id: "W-ROOT", parentKind: "project", parentWbsId: null, localCode: "1", name: "Project", sequenceNumber: 0, recordRevision: 1 },
    { id: "W-A", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "1.1", name: "Civil", sequenceNumber: 10, recordRevision: 1 },
    { id: "W-B", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "1.2", name: "Structure", sequenceNumber: 20, recordRevision: 1 },
    { id: "W-C", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "1.3", name: "Finishing", sequenceNumber: 30, recordRevision: 1 },
    { id: "W-A1", parentKind: "wbs", parentWbsId: "W-A", localCode: "1.1.1", name: "Earthwork", sequenceNumber: 5, recordRevision: 1 },
  ]);
  return { ...state, activeMenu: "wbs" as const, selectedWbsId };
}

function clickHarness() {
  const clickListeners: Array<(event: Event) => void> = [];
  const container: RenderContainer & {
    querySelector: (selector: string) => HTMLElement | null;
    addEventListener: (event: string, listener: (event: Event) => void) => void;
  } = {
    innerHTML: "",
    querySelectorAll: () => [],
    // The stub needs querySelector so the shell binds its click delegation to
    // this element instead of a deeper surface.
    querySelector: () => null,
    addEventListener: (event, listener) => {
      if (event === "click") clickListeners.push(listener);
    },
  };
  return {
    container,
    fire: (dataset: Record<string, string>) => {
      // A real click only matches the selectors of the element that was hit, so
      // `closest` answers for this button's own data attributes and nothing else.
      const attributes = Object.keys(dataset).map(
        (key) => `data-${key.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)}`,
      );
      const target = {
        dataset,
        closest: (selector: string) =>
          selector.split(",").some((part) => attributes.some((name) => part.includes(`[${name}]`)))
            ? target
            : null,
      };
      const event = { target, preventDefault: () => {}, stopPropagation: () => {} };
      clickListeners.forEach((listener) => listener(event as unknown as Event));
    },
  };
}

test("the WBS window moves an element with the Help arrows, per row and per selection", () => {
  const moves: Array<[string, string]> = [];
  const { container, fire } = clickHarness();
  renderMainWorkspace(container as unknown as HTMLElement, wbsMoveState("W-B"), {
    onWbsMove: (wbsId, direction) => {
      moves.push([wbsId, direction]);
    },
  });
  const html = container.innerHTML;

  // Every row carries both arrows; a direction with no sibling stays visible but
  // off, and says why, instead of pretending the element can move.
  assert.match(html, /<td class="cp-wbs-move-cell"><button type="button" class="cp-wbs-move" data-wbs-move="up" data-wbs-id="W-A" aria-label="Move up" title="This is the first element at this level\." disabled>↑<\/button><button type="button" class="cp-wbs-move" data-wbs-move="down" data-wbs-id="W-A" aria-label="Move down" title="Move down">↓<\/button><\/td>/);
  assert.match(html, /data-wbs-move="down" data-wbs-id="W-C"[^>]*disabled>↓/);
  // The only child of W-A has no direction at all inside its own branch.
  assert.match(html, /data-wbs-move="up" data-wbs-id="W-A1"[^>]*disabled>↑<\/button><button type="button" class="cp-wbs-move" data-wbs-move="down" data-wbs-id="W-A1"[^>]*disabled>↓/);

  // The window toolbar arrows name the selected element on the button itself.
  assert.match(html, /<button type="button" class="cp-wbs-move" data-wbs-move="up" data-wbs-id="W-B" aria-label="Move up" title="Move up">↑<\/button>/);
  fire({ wbsMove: "up", wbsId: "W-B" });
  assert.deepEqual(moves, [["W-B", "up"]]);

  // A row arrow acts on its own row, not on the selected one.
  fire({ wbsMove: "down", wbsId: "W-A" });
  assert.deepEqual(moves, [
    ["W-B", "up"],
    ["W-A", "down"],
  ]);
});

test("the WBS toolbar arrows close at the branch ends of the selected element", () => {
  const { container } = clickHarness();
  renderMainWorkspace(container as unknown as HTMLElement, wbsMoveState("W-A"), {});
  const html = container.innerHTML;
  assert.match(html, /<button type="button" class="cp-wbs-move" data-wbs-move="up" data-wbs-id="W-A" aria-label="Move up" title="This is the first element at this level\." disabled>↑<\/button>/);
  assert.match(html, /<button type="button" class="cp-wbs-move" data-wbs-move="down" data-wbs-id="W-A" aria-label="Move down" title="Move down">↓<\/button>/);

  const none = clickHarness();
  renderMainWorkspace(none.container as unknown as HTMLElement, wbsMoveState(null), {});
  assert.match(none.container.innerHTML, /<button type="button" class="cp-wbs-move" data-wbs-move="up" aria-label="Move up" title="This is the first element at this level\." disabled>↑<\/button>/);
  // An arrow that names no element never moves anything, even if it is clicked.
  const moves: Array<[string, string]> = [];
  renderMainWorkspace(none.container as unknown as HTMLElement, wbsMoveState(null), {
    onWbsMove: (wbsId, direction) => {
      moves.push([wbsId, direction]);
    },
  });
  none.fire({ wbsMove: "up" });
  assert.deepEqual(moves, []);
});

/**
 * The WBS window in Chart View: renders the window, presses the Chart View
 * button the same way the shell's click delegation does, and returns the chart
 * surface the delegation repainted.
 */
function wbsChartHtml(presentation: WorkspacePresentation): string {
  const listeners = new Map<string, (event: Event) => void>();
  const hierarchy = { innerHTML: "" };
  const chartButton = {
    dataset: { wbsView: "chart" } as Record<string, string>,
    setAttribute: () => undefined,
    classList: { toggle: () => undefined },
  };
  const container = {
    innerHTML: "",
    querySelector: (selector: string) => (selector === "[data-wbs-hierarchy]" ? hierarchy : null),
    querySelectorAll: (selector: string) => (selector === "[data-wbs-view]" ? [chartButton] : []),
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "click") listeners.set(type, listener);
    },
  };
  renderMainWorkspace(container as unknown as HTMLElement, { ...wbsActivityState(), activeMenu: "wbs" as const }, { presentation });
  assert.match(container.innerHTML, /data-wbs-hierarchy/);
  listeners.get("click")?.({
    target: { dataset: { wbsView: "chart" }, closest: (selector: string) => (selector.includes("[data-wbs-view]") ? chartButton : null) },
  } as unknown as Event);
  return hierarchy.innerHTML;
}

test("WBS chart format paints the back and box colours and the box template", () => {
  const defaultHtml = wbsChartHtml(DEFAULT_PRESENTATION);
  // The surface keeps what it drew before these switches existed: a plain canvas,
  // a white box, and the chart's own typeface.
  assert.match(defaultHtml, /<div class="cp-wbs-chart" data-wbs-chart style="--cp-wbs-chart-back:#ffffff;--cp-wbs-chart-box:#ffffff;--cp-wbs-font-family:Tahoma, &quot;Segoe UI&quot;, sans-serif;--cp-wbs-font-size:11px">/);
  // The default template shows code, name and the two record facts, in order, and each line
  // carries the size Chart Box Template stores for it (Help v26 pages.txt:29789-29790).
  assert.match(defaultHtml, /data-wbs-chart-total="428" data-wbs-chart-width="184"[^>]*--cp-wbs-chart-width:184px/);
  assert.match(defaultHtml, /<span class="cp-wbs-chart-line cp-wbs-chart-code" data-wbs-chart-field="code" data-wbs-chart-size="92x14" style="width:92px;min-height:14px">1\.1<\/span><strong class="cp-wbs-chart-line" data-wbs-chart-field="name" data-wbs-chart-size="184x16" style="width:184px;min-height:16px">Civil<\/strong><small class="cp-wbs-chart-line" data-wbs-chart-field="sequence" data-wbs-chart-size="80x14" style="width:80px;min-height:14px">#10<\/small><small class="cp-wbs-chart-line" data-wbs-chart-field="revision" data-wbs-chart-size="72x14" style="width:72px;min-height:14px">R1<\/small>/);
  assert.doesNotMatch(defaultHtml, /data-wbs-chart-field="activities"/);

  const custom = wbsChartHtml({
    ...DEFAULT_PRESENTATION,
    wbs: {
      ...DEFAULT_PRESENTATION.wbs,
      chartBackColor: "#102030",
      chartBoxColor: "#ffcc00",
      chartBoxTemplate: ["name", "activities"],
    },
  });
  assert.match(custom, /style="--cp-wbs-chart-back:#102030;--cp-wbs-chart-box:#ffcc00;--cp-wbs-font-family:/);
  // Only the ticked information types appear, and the count is the loaded
  // activity count, singular or plural as in the rest of the shell.
  assert.match(custom, /<strong class="cp-wbs-chart-line" data-wbs-chart-field="name" data-wbs-chart-size="184x16" style="width:184px;min-height:16px">Earthwork<\/strong><small class="cp-wbs-chart-line" data-wbs-chart-field="activities" data-wbs-chart-size="104x14" style="width:104px;min-height:14px">2 activities<\/small>/);
  assert.match(custom, /<strong class="cp-wbs-chart-line" data-wbs-chart-field="name" data-wbs-chart-size="184x16" style="width:184px;min-height:16px">Structure<\/strong><small class="cp-wbs-chart-line" data-wbs-chart-field="activities" data-wbs-chart-size="104x14" style="width:104px;min-height:14px">1 activity<\/small>/);
  // Two elements of 184 and 104 px: Total Width is their sum, the box is as wide as the widest.
  assert.match(custom, /data-wbs-chart-total="288" data-wbs-chart-width="184"/);
  assert.doesNotMatch(custom, /data-wbs-chart-field="code"/);
  assert.doesNotMatch(custom, /data-wbs-chart-field="sequence"/);
  assert.doesNotMatch(custom, /data-wbs-chart-field="revision"/);
  // A box is still the element it names, so selection and the detail tabs keep working.
  assert.match(custom, /<button type="button" class="cp-wbs-chart-node" data-wbs-id="W-A1"/);

  // A shifted and resized box paints in the order and size Chart Box Template saved: Revision
  // first at 300x40, then a narrow Name (pages.txt:29786, :29789-29790, :29794-29795). Only the
  // elements in the box add up to Total Width.
  const shifted = wbsChartHtml({
    ...DEFAULT_PRESENTATION,
    wbs: {
      ...DEFAULT_PRESENTATION.wbs,
      chartBoxTemplate: ["revision", "name"],
      chartBoxSizes: {
        ...DEFAULT_CHART_BOX_SIZES,
        revision: { width: 300, height: 40 },
        name: { width: 60, height: 10 },
      },
    },
  });
  assert.match(shifted, /data-wbs-chart-total="360" data-wbs-chart-width="300"/);
  assert.match(shifted, /<small class="cp-wbs-chart-line" data-wbs-chart-field="revision" data-wbs-chart-size="300x40" style="width:300px;min-height:40px">R1<\/small><strong class="cp-wbs-chart-line" data-wbs-chart-field="name" data-wbs-chart-size="60x10" style="width:60px;min-height:10px">Earthwork<\/strong>/);
  assert.doesNotMatch(shifted, /data-wbs-chart-field="code"/);
});

test("WBS band format applies its own font, ink, height and label selection", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, wbsActivityState(), {
    presentation: {
      ...DEFAULT_PRESENTATION,
      wbs: {
        ...DEFAULT_PRESENTATION.wbs,
        fontFamily: "cairo",
        fontSize: 14,
        inkMode: "custom",
        textColor: "#102030",
        rowHeight: 30,
        labels: { title: true, code: false, name: false },
      },
    },
  });
  const html = container.innerHTML;
  // Band typography and height are published per row, independent of the
  // activity table's font and row-height variables.
  assert.match(html, /--cp-wbs-level:#0000ff;--cp-wbs-ink:#102030;--cp-wbs-font-family:&quot;Cairo&quot;, &quot;Vazirmatn&quot;, &quot;Segoe UI&quot;, sans-serif;--cp-wbs-font-size:14px;--cp-wbs-row-height:30px/);
  assert.match(html, /class="cp-p6-wbs-title">WBS</);
  assert.doesNotMatch(html, /class="cp-p6-wbs-code">/);
  assert.doesNotMatch(html, /class="cp-p6-wbs-name"/);
});

test("collapsing a WBS branch removes its table rows and Gantt bars together", () => {
  let state = wbsActivityState();
  setCollapsedWbsIds(state.context.project_id, ["W-A"]);
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const html = container.innerHTML;
  assert.match(html, /data-wbs-row="W-A" data-band-key="W-A" data-wbs-level="2" data-wbs-depth="1" data-wbs-collapsed="true"/);
  assert.match(html, /data-wbs-toggle="W-A" aria-expanded="false"[^>]*>\+</);
  assert.doesNotMatch(html, /data-activity-id="A-1"/);
  assert.doesNotMatch(html, /data-activity-id="A-2"/);
  assert.doesNotMatch(html, /data-gantt-wbs-id="W-A1"/);
  assert.doesNotMatch(html, /data-gantt-activity-id="A-1"/);
  assert.match(html, /data-gantt-wbs-id="W-B"/);
  assert.match(html, /data-activity-id="B-1"/);
  setCollapsedWbsIds(state.context.project_id, []);
});

test("activity context menu exposes the reference commands, real ones enabled and unsupported ones disabled with a reason", () => {
  const state = { ...wbsActivityState(), selectedActivityId: "A-1" };
  const items = workspaceMenuItems(
    { state, options: {} },
    { kind: "table-activity", activityId: "A-1", anchor: {} as HTMLElement },
  );
  const commands = items.map((item) => item.command);
  for (const command of [
    "details", "edit.cut", "edit.copy", "edit.paste", "edit.fill-down", "add", "edit.delete", "edit.dissolve", "edit.renumber",
    "edit.export-excel", "edit.assign", "link", "columns", "line-numbers", "font-row", "filters",
    "group-sort", "expand-all", "collapse-all", "collapse-to",
  ]) {
    assert.ok(commands.includes(command), `missing context command ${command}`);
  }
  /* Help v26 Ch.2 "Working with Toolbars and Menus" (printed p.48-49) shows the activity
     right-click carrying the whole Assign family - Resources, Roles, Activity Codes,
     Predecessors, Successors - as Edit ▸ Assign, not a single Resources row. The flyout
     children are asserted here because the matrix counts one row per menu item. */
  const assignParent = items.find((item) => item.command === "edit.assign");
  assert.ok(assignParent?.children?.length, "Edit > Assign must carry a flyout");
  const assignCommands = (assignParent?.children ?? []).map((child) => child.command);
  assert.deepEqual(assignCommands, [
    "edit.assign.resources",
    "edit.assign.roles",
    "edit.assign.activity-codes",
    "edit.assign.predecessors",
    "edit.assign.successors",
  ]);
  assert.equal(assignParent?.disabled, undefined, "the Assign parent opens a flyout, it is not a command to gate");
  // Help v26 Ch.6 "Predecessors and Successors" (printed p.21): the two relationship
  // tabs are both documented on the activity menu, so a flyout cannot ship one without
  // the other.
  for (const command of ["edit.assign.predecessors", "edit.assign.successors"]) {
    assert.ok(assignCommands.includes(command), `${command} must be reachable from the activity menu`);
  }
  // Help's Edit rows carry the same command ids the Edit menu, the toolbar and the
  // shortcut catalogue use, so a right-click cannot be routed to a second handler.
  for (const command of ["edit.cut", "edit.copy", "edit.paste", "edit.delete"]) {
    assert.ok(commands.includes(command), `${command} must be the canonical desktop command id`);
  }
  const byCommand = new Map(items.map((item) => [item.command, item]));
  // The default renderer options carry no write role, so the clipboard rows are
  // disabled for that reason rather than for a route the product does have.
  assert.equal(byCommand.get("edit.cut")?.disabled, true);
  assert.match(byCommand.get("edit.cut")?.reason ?? "", /write role/);
  assert.equal(byCommand.get("edit.delete")?.disabled, true);
  // Export to Excel and Assign are real service paths now, so they are enabled
  // instead of carrying a stale "not available" reason.
  assert.notEqual(byCommand.get("edit.export-excel")?.disabled, true);
  assert.equal(byCommand.get("edit.export-excel")?.reason, undefined);
  const assignByCommand = new Map((assignParent?.children ?? []).map((child) => [child.command, child]));
  assert.notEqual(assignByCommand.get("edit.assign.resources")?.disabled, true);
  assert.equal(assignByCommand.get("edit.assign.resources")?.reason, undefined);
  for (const command of ["edit.assign.roles", "edit.assign.activity-codes", "edit.assign.predecessors", "edit.assign.successors"]) {
    assert.notEqual(assignByCommand.get(command)?.disabled, true, `${command} routes to an existing window and must be live`);
    assert.equal(assignByCommand.get(command)?.reason, undefined, `${command} must not carry a reason while enabled`);
  }
  assert.notEqual(byCommand.get("details")?.disabled, true);
  assert.notEqual(byCommand.get("link")?.disabled, true);

  /* The row-bound Assign children act on a target row, so when the menu is opened without
     one (keyboard invocation on an unselected grid) they are gated and say why (§3: an
     unexplained inactive control is a defect). Row 97 moved Activity Codes into that group:
     the door now runs tools.activity-codes, which selects the selected activity's Codes tab,
     so it addresses a row exactly like its siblings and carries the same stated reason. Only
     the Roles row is a window switch, and the parent remains openable like the desktop menu. */
  const noTargetAssign = workspaceMenuItems(
    { state, options: {} },
    { kind: "table-activity", anchor: {} as HTMLElement },
  ).find((item) => item.command === "edit.assign");
  assert.ok(noTargetAssign, "Edit > Assign is documented on the activity menu with no row target too");
  const noTargetByCommand = new Map((noTargetAssign?.children ?? []).map((child) => [child.command, child]));
  for (const command of ["edit.assign.resources", "edit.assign.activity-codes", "edit.assign.predecessors", "edit.assign.successors"]) {
    assert.equal(noTargetByCommand.get(command)?.disabled, true, `${command} needs a target activity`);
    assert.ok(noTargetByCommand.get(command)?.reason, `${command} must state the gating condition`);
  }
  for (const command of ["edit.assign.roles"]) {
    assert.notEqual(noTargetByCommand.get(command)?.disabled, true, `${command} is a window, not a row action`);
  }

  // Help Ch.2 p.48-49 puts the same family on the Gantt bar menu, behind a separator.
  const ganttAssign = workspaceMenuItems(
    { state, options: {} },
    { kind: "gantt-activity", activityId: "A-1", anchor: {} as HTMLElement },
  ).find((item) => item.command === "edit.assign");
  assert.ok(ganttAssign?.children?.length, "the Gantt activity menu carries Edit > Assign");
  assert.equal(ganttAssign?.separatorBefore, true);

  /* Help v26 puts Cut/Copy/Paste/Delete on the activity right-click and the workspace
     has service-backed handlers for all four, so a write session must find them ready:
     only Paste waits for a non-empty clipboard. Fill Down and Renumber still have no
     server contract and stay disabled with their reason. Dissolve is the Edit row whose
     gate is the data, not a missing service, so it is asserted on its own below. */
  const writeItems = workspaceMenuItems(
    { state, options: { canWrite: true, activityClipboard: true } },
    { kind: "table-activity", activityId: "A-1", anchor: {} as HTMLElement },
  );
  const writeByCommand = new Map(writeItems.map((item) => [item.command, item]));
  for (const command of ["edit.cut", "edit.copy", "edit.paste", "edit.delete"]) {
    assert.notEqual(writeByCommand.get(command)?.disabled, true, `${command} must be serviceable for a writer with a row`);
    assert.equal(writeByCommand.get(command)?.reason, undefined, `${command} must not carry a reason while enabled`);
  }
  for (const command of ["edit.fill-down", "edit.renumber"]) {
    assert.equal(writeByCommand.get(command)?.disabled, true, `${command} has no server contract and stays disabled`);
    assert.ok(writeByCommand.get(command)?.reason, `${command} must state why it is disabled`);
  }
  // A-1 has neither half of Help's precondition here, so the row is off for the documented
  // reason - and it names the missing half rather than a route the product now has.
  assert.equal(writeByCommand.get("edit.dissolve")?.disabled, true, "Dissolve needs a predecessor and a successor, and this row has neither");
  assert.match(writeByCommand.get("edit.dissolve")?.reason ?? "", /with a predecessor/);
  assert.doesNotMatch(writeByCommand.get("edit.dissolve")?.reason ?? "", /route is unreachable|no server contract/);
  const emptyClipboard = workspaceMenuItems(
    { state, options: { canWrite: true, activityClipboard: false } },
    { kind: "table-activity", activityId: "A-1", anchor: {} as HTMLElement },
  );
  const clipboardByCommand = new Map(emptyClipboard.map((item) => [item.command, item]));
  assert.equal(clipboardByCommand.get("edit.paste")?.disabled, true, "Paste needs the activity clipboard, like Ctrl+V in the shell");
  assert.match(clipboardByCommand.get("edit.paste")?.reason ?? "", /clipboard is empty/);
  assert.notEqual(clipboardByCommand.get("edit.copy")?.disabled, true, "Copy does not depend on the clipboard");

  const headerItems = workspaceMenuItems(
    { state, options: {} },
    { kind: "table-header", columnId: state.columns[0]?.id ?? "", anchor: {} as HTMLElement },
  );
  const headerCommands = headerItems.map((item) => item.command);
  assert.ok(headerCommands.includes("columns"), "column header menu must open the real Columns dialog");
  assert.ok(headerCommands.includes("sort-asc"));
  assert.ok(headerCommands.includes("sort-desc"));
  assert.ok(headerCommands.includes("hide-column"));

  const ganttLinkItems = workspaceMenuItems(
    { state, options: {} },
    { kind: "gantt-link", relationshipId: state.relationships[0]?.id, anchor: {} as HTMLElement },
  );
  const linkCommands = ganttLinkItems.map((item) => item.command);
  assert.ok(linkCommands.includes("relationship-edit"));
  assert.ok(linkCommands.includes("relationship-delete"));
  assert.ok(!linkCommands.includes("edit.cut"), "relationship menus must not carry activity-only commands");
});

test("Gantt layout right-click carries Zoom In and Zoom Out at the timescale limits", () => {
  const month = wbsActivityState();
  const monthItems = workspaceMenuItems(
    { state: month, options: {} },
    { kind: "gantt-timescale", anchor: {} as HTMLElement },
  );
  const monthByCommand = new Map(monthItems.map((item) => [item.command, item]));
  // Help v26 p.379: Zoom In/Out live on the Gantt layout right-click.
  for (const command of ["view.zoom-in", "view.zoom-out"]) {
    const item = monthByCommand.get(command);
    assert.ok(item, `missing ${command}`);
    assert.notEqual(item?.disabled, true, `${command} is live between the limits`);
    assert.equal(item?.icon, command === "view.zoom-in" ? "zoomIn" : "zoomOut");
  }
  assert.equal(monthByCommand.get("view.zoom-in")?.label, "Zoom In");
  assert.equal(monthByCommand.get("view.zoom-out")?.label, "Zoom Out");
  // Day is the finest scale and year the coarsest, so one end of each pair is
  // gated with a real disabled state rather than a command that does nothing.
  const day = { ...month, ganttScale: "day" as const };
  const dayByCommand = new Map(workspaceMenuItems(
    { state: day, options: {} },
    { kind: "gantt-timescale", anchor: {} as HTMLElement },
  ).map((item) => [item.command, item]));
  assert.equal(dayByCommand.get("view.zoom-in")?.disabled, true);
  assert.notEqual(dayByCommand.get("view.zoom-out")?.disabled, true);
  const year = { ...month, ganttScale: "year" as const };
  const yearByCommand = new Map(workspaceMenuItems(
    { state: year, options: {} },
    { kind: "gantt-timescale", anchor: {} as HTMLElement },
  ).map((item) => [item.command, item]));
  assert.equal(yearByCommand.get("view.zoom-out")?.disabled, true);
  assert.notEqual(yearByCommand.get("view.zoom-in")?.disabled, true);
  // The chart background exposes the same pair as the axis.
  const emptyCommands = workspaceMenuItems(
    { state: month, options: {} },
    { kind: "gantt-empty", anchor: {} as HTMLElement },
  ).map((item) => item.command);
  assert.ok(emptyCommands.includes("view.zoom-in"));
  assert.ok(emptyCommands.includes("view.zoom-out"));
  assert.deepEqual(emptyCommands.filter((command) => command.startsWith("view.zoom-")), ["view.zoom-in", "view.zoom-out"]);
});

test("right-click on an activity row selects it, prevents the browser menu and opens the pointer portal", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const selected: string[] = [];
  renderMainWorkspace(container as unknown as HTMLElement, wbsActivityState(), {
    onActivitySelect: (activityId) => selected.push(activityId),
  });
  const row = {
    dataset: { activityId: "A-1" },
    closest: (selector: string) => (selector.includes("[data-activity-id]") ? row : null),
  };
  let prevented = 0;
  listeners.get("contextmenu")?.({
    target: row,
    preventDefault: () => { prevented += 1; },
    clientX: 40,
    clientY: 30,
  } as unknown as Event);
  assert.equal(prevented, 1);
  assert.deepEqual(selected, ["A-1"]);
});

function layoutStorage(seed: Record<string, string> = {}): Storage {
  const rows = new Map(Object.entries(seed));
  return {
    get length() { return rows.size; },
    clear: () => rows.clear(),
    getItem: (key: string) => rows.get(key) ?? null,
    key: (index: number) => Array.from(rows.keys())[index] ?? null,
    removeItem: (key: string) => { rows.delete(key); },
    setItem: (key: string, value: string) => { rows.set(key, String(value)); },
  };
}

test("Activities layout helpers only offer views backed by persisted data", () => {
  const base = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
  assert.equal(isWorkspaceTopLayoutAvailable("table-only", base), true);
  assert.equal(isWorkspaceTopLayoutAvailable("table-gantt", base), true);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-network", base), false);
  assert.equal(isWorkspaceTraceLogicAvailable(base), false);
  const rows = withActivities(base, [
    { id: "A", wbsId: "W1", code: "A", name: "A" },
    { id: "B", wbsId: "W1", code: "B", name: "B" },
  ]);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-network", rows), false);
  const linked = withRelationships(rows, [
    { id: "r1", predecessorId: "A", successorId: "B", type: "FS", lagValue: "0", lagUnit: "working-day", recordRevision: 1 },
  ]);
  assert.equal(isWorkspaceTopLayoutAvailable("activity-network", linked), true);
  assert.equal(isWorkspaceTraceLogicAvailable(linked), false);
  assert.equal(isWorkspaceTraceLogicAvailable({ ...linked, selectedActivityId: "A" }), true);
});

test("Activities renders the table-only top layout and the Trace Logic bottom surface", () => {
  const state = {
    ...withRelationships(
      withActivities(createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), [
        { id: "A", wbsId: "W1", code: "A", name: "Kickoff" },
        { id: "B", wbsId: "W1", code: "B", name: "Design" },
      ]),
      [{ id: "r1", predecessorId: "A", successorId: "B", type: "FS", lagValue: "2", lagUnit: "working-day", recordRevision: 1 }],
    ),
    selectedActivityId: "B",
  };
  const storage = layoutStorage({
    "cubi:workspace:top-layout:tenant-1:project-1:schedule": "table-only",
    "cubi:workspace:bottom-layout:tenant-1:project-1:schedule": "trace-logic",
  });
  const previous = Object.getOwnPropertyDescriptor(globalThis, "window");
  Object.defineProperty(globalThis, "window", { value: { localStorage: storage }, configurable: true });
  try {
    assert.equal(readWorkspaceBottomLayout(state), "trace-logic");
    const enhanced: HTMLElement[] = [];
    const details = { id: "cp-details", innerHTML: "" };
    const container: RenderContainer & { querySelector: (selector: string) => unknown } = {
      innerHTML: "",
      querySelectorAll: () => [],
      querySelector: (selector: string) => (selector === "#cp-details" ? details : null),
    };
    renderMainWorkspace(container as unknown as HTMLElement, state, {
      enhanceActivityDetails: (host: HTMLElement) => { enhanced.push(host); },
    });
    const html = container.innerHTML;
    assert.match(html, /data-top-layout="table-only"/);
    assert.doesNotMatch(html, /id="cp-gantt"/);
    assert.doesNotMatch(html, /data-panel-splitter/);
    assert.match(html, /data-bottom-surface="trace-logic"/);
    assert.match(html, /data-trace-logic/);
    assert.match(html, /data-trace-goto="A"/);
    assert.match(html, /aria-labelledby="cp-trace-heading"/);
    // The interactive Activity Details must never replace Trace Logic.
    assert.equal(enhanced.length, 0);

    storage.setItem("cubi:workspace:bottom-layout:tenant-1:project-1:schedule", "details");
    const detailsContainer: RenderContainer & { querySelector: (selector: string) => unknown } = {
      innerHTML: "",
      querySelectorAll: () => [],
      querySelector: (selector: string) => (selector === "#cp-details" ? details : null),
    };
    renderMainWorkspace(detailsContainer as unknown as HTMLElement, state, {
      enhanceActivityDetails: (host: HTMLElement) => { enhanced.push(host); },
    });
    assert.equal(readWorkspaceBottomLayout(state), "details");
    assert.equal(enhanced.length, 1);
    assert.equal(enhanced[0], details as unknown as HTMLElement);
  } finally {
    if (previous) Object.defineProperty(globalThis, "window", previous);
    else Reflect.deleteProperty(globalThis, "window");
  }
});

test("Projects window lists exactly the session projects and marks the open one", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const summary: ProjectSummary = {
    project_id: "p-1",
    tenant_id: "tenant-1",
    name: "Metro Line",
    revision: 3,
    start_date: "2026-01-05",
    date_system: "jalali",
    primary_calendar_id: "CAL-7",
    settings_revision: 4,
  };
  const listed: ProjectSummary[] = [
    { project_id: "p-1", tenant_id: "tenant-1", name: "Stale name", revision: 1 },
    { project_id: "p-2", tenant_id: "tenant-1", name: "Depot", revision: 2, date_system: "gregorian" },
  ];
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, state, { projectSummary: summary, projects: listed });
  const html = container.innerHTML;
  assert.match(html, /data-project-row="p-1" aria-current="true"/);
  assert.match(html, /data-project-row="p-2"/);
  assert.match(html, /Metro Line/);
  assert.doesNotMatch(html, /Stale name/);
  assert.match(html, /data-project-open="p-2"/);
  assert.doesNotMatch(html, /data-project-open="p-1"/);
  assert.match(html, /cp-project-current/);
  assert.match(html, /CAL-7/);
  assert.doesNotMatch(html, /data-project-metadata-pending/);
});

test("Projects window states when the authoritative project record is still unread", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    projects: [{ project_id: "p-1", tenant_id: "tenant-1", name: "Metro Line", revision: 3 }],
  });
  assert.match(container.innerHTML, /data-project-metadata-pending="true"/);
  assert.match(container.innerHTML, /The authoritative project record has not been read yet/);
  assert.match(
    container.innerHTML,
    /<div class="cp-project" data-project-id="p-1" title="p-1">Metro Line<\/div>/,
  );
  assert.match(container.innerHTML, /data-project-row="p-1" aria-current="true"/);
  assert.match(container.innerHTML, /cp-project-current/);
  assert.doesNotMatch(container.innerHTML, /data-project-open="p-1"/);
});

test("Project Details tabs read the authoritative project summary instead of placeholders", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const summary: ProjectSummary = {
    project_id: "p-1",
    tenant_id: "tenant-1",
    name: "Metro Line",
    revision: 3,
    description: "Phase 2 civil works",
    start_date: "2026-01-05",
    date_system: "jalali",
    primary_calendar_id: "CAL-7",
    settings_revision: 4,
  };
  const withSummary = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(withSummary as unknown as HTMLElement, state, { projectSummary: summary });
  const html = withSummary.innerHTML;
  assert.match(html, /Project Details/);
  assert.match(
    html,
    /<div class="cp-project" data-project-id="p-1" title="p-1">Metro Line<\/div>/,
  );
  assert.match(html, /Edit Project/);
  assert.match(html, /Phase 2 civil works/);
  assert.match(html, /2026-01-05/);
  assert.match(html, /Jalali/);
  assert.match(html, /CAL-7/);
  assert.match(html, /R4/);
  assert.match(html, /data-project-detail-tab="general" aria-selected="true"/);
  assert.doesNotMatch(html, /The authoritative project record has not been read yet/);

  const unread = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(unread as unknown as HTMLElement, state);
  assert.match(unread.innerHTML, /The authoritative project record has not been read yet/);
  assert.doesNotMatch(unread.innerHTML, />R0</);
});

test("Project Details Defaults tab shows the stored defaults without a placeholder", () => {
  const summary: ProjectSummary = {
    project_id: "p-1",
    tenant_id: "tenant-1",
    name: "Metro Line",
    revision: 3,
    settings_revision: 5,
    default_activity_type: "Level of Effort",
    default_percent_complete_type: "PHYSICAL",
    activity_id_prefix: "AH-",
    activity_id_suffix: "-B",
    activity_id_increment: 25,
    increment_activity_id: true,
  };
  for (const locale of ["en", "fa"] as const) {
    const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, locale), activeMenu: "project" as const };
    const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
    renderMainWorkspace(container as unknown as HTMLElement, state, { projectSummary: summary });
    const html = container.innerHTML;
    assert.match(html, /data-project-detail-panel="defaults"/);
    assert.match(html, /Level of Effort|تلاش مستمر/);
    assert.match(html, /Physical|فیزیکی/);
    assert.match(html, /AH-/);
    assert.match(html, /-B/);
    assert.match(html, />25</);
    assert.match(html, /Yes|بله/);
    assert.doesNotMatch(html, /No authoritative Defaults detail fields/);
    // The Settings tab must no longer claim Activity ID numbering is unstored.
    assert.doesNotMatch(html, /activity ID numbering are not stored/);
  }
});

test("opening another project from the table dispatches exactly one switch request", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const opened: string[] = [];
  renderMainWorkspace(container as unknown as HTMLElement, state, { onProjectOpen: (projectId) => opened.push(projectId) });
  const other = { dataset: { projectOpen: "p-2" }, closest: () => other };
  listeners.get("click")?.({ target: other } as unknown as Event);
  const current = { dataset: { projectOpen: "p-1" }, closest: () => current };
  listeners.get("click")?.({ target: current } as unknown as Event);
  assert.deepEqual(opened, ["p-2"]);
});

test("Projects register groups real records by persisted Business Domain and shows selection controls", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const listed: ProjectSummary[] = [
    { project_id: "p-1", tenant_id: "tenant-1", name: "Metro Line", revision: 3, business_domain: "infrastructure", status: "active" },
    { project_id: "p-2", tenant_id: "tenant-1", name: "Refinery", revision: 1, business_domain: "oil_gas", status: "planned" },
    { project_id: "p-3", tenant_id: "tenant-1", name: "Unassigned", revision: 0 },
  ];
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, state, { projects: listed });
  const html = container.innerHTML;
  assert.match(html, /data-project-register/);
  assert.match(html, /data-project-search/);
  assert.match(html, /data-project-domain-filter/);
  assert.match(html, /data-project-status-filter/);
  assert.match(html, /data-project-sort/);
  assert.match(html, /3 of 3 projects/);
  assert.match(html, /All project statuses/);
  assert.match(html, /Active \(2\)/);
  assert.match(html, /Planned \(1\)/);
  assert.match(html, /data-project-domain-group="infrastructure"/);
  assert.match(html, /data-project-domain-group="oil_gas"/);
  assert.match(html, /data-project-domain-group="__unclassified__"/);
  assert.match(html, /Infrastructure/);
  assert.match(html, /Oil &amp; Gas/);
  assert.match(html, /Not classified/);
  assert.match(html, /data-project-select="p-1"/);
  assert.match(html, /data-project-select="p-2"/);
  assert.match(html, /data-project-selection/);
  assert.match(html, /Business Domain<\/th>/);
  assert.match(html, /Planned/);
  assert.match(html, /<td>Planned<\/td><td><button type="button" data-project-open="p-2">/);
});

test("Projects register marks shared reference projects and offers to open them", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "CUBI-REF-001", revision: 3 }, "en"), activeMenu: "project" as const };
  const listed: ProjectSummary[] = [
    { project_id: "CUBI-REF-001", tenant_id: "tenant-1", name: "Reference One", revision: 3, business_domain: "construction", status: "active" },
    { project_id: "CUBI-REF-002", tenant_id: "tenant-1", name: "Reference Two", revision: 2, business_domain: "construction", status: "active" },
    { project_id: "CUBI-REF-003", tenant_id: "tenant-1", name: "Reference Three", revision: 2, business_domain: "construction", status: "active" },
  ];
  const shared: ProjectSummary[] = [
    { project_id: "CUBI-DAM-001", tenant_id: "tenant-1", name: "Dam Build", revision: 5, business_domain: "infrastructure", status: "active" },
    // A duplicated shared row is never rendered twice.
    listed[0],
  ];
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, state, { projects: listed, sharedProjects: shared });
  const html = container.innerHTML;
  assert.match(html, /4 of 4 projects/);
  assert.match(html, /data-project-row="CUBI-DAM-001"/);
  assert.match(html, /data-project-open="CUBI-DAM-001"/);
  assert.equal((html.match(/data-project-row="CUBI-REF-001"/g) ?? []).length, 1);
  assert.match(html, /cp-project-shared-badge/);
  assert.match(html, /Session-authorized \+ shared reference projects/);
  assert.match(html, /shared reference projects/);
});

test("Projects register omits shared rows entirely when none are exposed", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const listed: ProjectSummary[] = [
    { project_id: "p-1", tenant_id: "tenant-1", name: "Metro Line", revision: 3, business_domain: "infrastructure", status: "active" },
  ];
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, state, { projects: listed });
  const html = container.innerHTML;
  assert.doesNotMatch(html, /cp-project-shared-badge/);
  assert.match(html, /Session-authorized projects/);
  assert.doesNotMatch(html, /shared reference projects/);
});

test("Projects register filters by the stored project status and clears it with the other filters", (t) => {
  const listeners = new Map<string, ((event: Event) => void)[]>();
  // The repaint carries the register's live operation notice across its own outerHTML swap, so
  // the section on screen has to answer that lookup the way a real node does. A fake that stops
  // at outerHTML turns this unit's product change into ten unrelated failures, because the
  // global stand-ins below are only removed after the assertions run.
  const section = { outerHTML: "", querySelector: () => null };
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: (selector: string) => (selector === "[data-project-register]" ? section : null),
    addEventListener: (type: string, listener: (event: Event) => void) => {
      listeners.set(type, [...(listeners.get(type) ?? []), listener]);
    },
  };
  const dispatch = (type: string, event: Event): void => {
    for (const listener of listeners.get(type) ?? []) listener(event);
  };
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const listed: ProjectSummary[] = [
    { project_id: "p-1", tenant_id: "tenant-1", name: "Metro Line", revision: 3, business_domain: "infrastructure", status: "active" },
    { project_id: "p-2", tenant_id: "tenant-1", name: "Refinery", revision: 1, business_domain: "oil_gas", status: "planned" },
    { project_id: "p-3", tenant_id: "tenant-1", name: "Unassigned", revision: 0, status: "inactive" },
  ];
  renderMainWorkspace(container as unknown as HTMLElement, state, { projects: listed });
  (globalThis as { document?: unknown; HTMLInputElement?: unknown }).document = { activeElement: null };
  (globalThis as { HTMLInputElement?: unknown }).HTMLInputElement = class {};
  t.after(() => {
    delete (globalThis as { document?: unknown }).document;
    delete (globalThis as { HTMLInputElement?: unknown }).HTMLInputElement;
  });

  const select = { dataset: { projectStatusFilter: "" }, value: "planned", closest: () => select };
  dispatch("change", { target: select } as unknown as Event);
  assert.match(section.outerHTML, /1 of 3 projects/);
  assert.match(section.outerHTML, /data-project-row="p-2"/);
  assert.doesNotMatch(section.outerHTML, /data-project-row="p-1"/);
  assert.doesNotMatch(section.outerHTML, /data-project-row="p-3"/);
  assert.match(section.outerHTML, /data-project-filter-reset/);
  assert.match(section.outerHTML, /<option value="planned" selected>Planned \(1\)<\/option>/);

  const reset = {
    dataset: { projectFilterReset: "" },
    closest: () => reset,
    matches: () => false,
    hasAttribute: () => false,
    getAttribute: () => null,
    getBoundingClientRect: () => ({ left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }),
  };
  dispatch("click", { target: reset } as unknown as Event);
  assert.match(section.outerHTML, /3 of 3 projects/);
  assert.match(section.outerHTML, /<option value="__all__" selected>All project statuses<\/option>/);
});

test("a register repaint finds its record through the #workspace host and keeps the operation notice", (t) => {
  const carried: unknown[] = [];
  const notice = { dataset: { scenarioOperationNotice: "" } };
  const section = {
    outerHTML: "",
    querySelector: (selector: string) => (selector === "[data-scenario-operation-notice]" ? notice : null),
    prepend: (node: unknown) => { carried.push(node); },
  };
  // The shape main.ts really has: the workspace renders into #workspace, and the caller of the
  // repaint only holds the app root.
  const workspaceNode = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: () => {},
    querySelector: (selector: string) => (selector === "[data-project-register]" ? section : null),
  };
  const appRoot = {
    querySelector: (selector: string) => (selector === "#workspace" ? workspaceNode : null),
  };
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const listed: ProjectSummary[] = [
    { project_id: "p-1", tenant_id: "tenant-1", name: "Metro Line", revision: 3 },
    { project_id: "p-2", tenant_id: "tenant-1", name: "Depot", revision: 2 },
  ];

  renderMainWorkspace(workspaceNode as unknown as HTMLElement, state, { projects: listed });
  (globalThis as { document?: unknown; HTMLInputElement?: unknown }).document = { activeElement: null };
  (globalThis as { HTMLInputElement?: unknown }).HTMLInputElement = class {};
  t.after(() => {
    delete (globalThis as { document?: unknown }).document;
    delete (globalThis as { HTMLInputElement?: unknown }).HTMLInputElement;
  });

  refreshProjectRegister(appRoot as unknown as HTMLElement);

  // Not an early return: the section on screen now carries the rows the service listed.
  assert.match(String(section.outerHTML), /data-project-row="p-1"/, "the repaint never reached the host");
  assert.match(String(section.outerHTML), /data-project-row="p-2"/);
  // And the notice is the same live node, moved across the swap rather than dropped.
  assert.equal(carried.length, 1, "the repaint erased the register's operation notice");
  assert.equal(carried[0], notice);
});

test("Projects register renders empty and loading states without inventing rows", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "en"), activeMenu: "project" as const };
  const empty = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(empty as unknown as HTMLElement, state, { projects: [] });
  assert.match(empty.innerHTML, /The session service returned no projects\./);
  assert.doesNotMatch(empty.innerHTML, /data-project-row=/);

  const loading = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(loading as unknown as HTMLElement, state, {});
  assert.match(loading.innerHTML, /Loading the session-authorized project list/);
  assert.match(loading.innerHTML, /data-project-register aria-busy="true"/);
});

test("Projects register localizes the Business Domain tree for Persian", () => {
  const state = { ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, "fa"), activeMenu: "project" as const };
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    projects: [{ project_id: "p-1", tenant_id: "tenant-1", name: "خط مترو", revision: 3, business_domain: "infrastructure" }],
  });
  const html = container.innerHTML;
  assert.match(html, /حوزه‌های کاری/);
  assert.match(html, /زیرساخت/);
  assert.match(html, /جست‌وجوی پروژه‌ها/);
  assert.match(html, /پروژهٔ انتخاب‌شده/);
  assert.doesNotMatch(html, /Infrastructure/);
});

test("WBS window renders persisted status and the weighted milestone editor", () => {
  const base = withWbsNodes(createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), [{
    id: "W-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Project",
    sequenceNumber: 0, recordRevision: 4, status: "active", percentCompleteTechnique: "milestones",
    percentComplete: 75, milestones: [
      { id: "M-1", name: "Mobilize", weight: 9, completed: true, sequenceNumber: 0 },
      { id: "M-2", name: "Handover", weight: 3, completed: false, sequenceNumber: 1 },
    ],
  }]);
  const state = { ...base, activeMenu: "wbs" as const, selectedWbsId: "W-1" };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const html = container.innerHTML;
  assert.match(html, /Percent complete technique/);
  assert.match(html, />Active</);
  assert.match(html, />75\.00%</);
  assert.match(html, /data-wbs-milestones-form="W-1"/);
  assert.match(html, /data-wbs-revision="4"/);
  assert.equal((html.match(/<tr data-wbs-milestone-row\b/g) ?? []).length, 4);
  assert.match(html, /value="Mobilize"/);
  assert.match(html, /name="milestone_weight_0" type="number" min="0\.01" step="0\.01" value="9"/);
});

// CB-28: a browser that refills a form after a reload matches fields by `name` alone, so per-row
// controls that share one name come back holding a single row's value in every slot. The milestone
// table renders one row per record inside one <form>, which is exactly that shape.
test("WBS milestone rows never share a field name inside their form", () => {
  const base = withWbsNodes(createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), [{
    id: "W-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Project",
    sequenceNumber: 0, recordRevision: 4, status: "active", percentCompleteTechnique: "milestones",
    milestones: [
      { id: "M-1", name: "Mobilize", weight: 9, completed: true, sequenceNumber: 0 },
      { id: "M-2", name: "Handover", weight: 3, completed: false, sequenceNumber: 1 },
      { id: "M-3", name: "Punch list", weight: 1, completed: false, sequenceNumber: 2 },
    ],
  }]);
  const state = { ...base, activeMenu: "wbs" as const, selectedWbsId: "W-1" };
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const rows = [...container.innerHTML.matchAll(/<tr data-wbs-milestone-row\b([^>]*)>([\s\S]*?)<\/tr>/g)];
  assert.equal(rows.length, 6, "one set of three milestone rows per rendered panel");
  const perPanel = container.innerHTML.split(/(?=<form class="cp-wbs-milestones-form")/).slice(1);
  assert.equal(perPanel.length, 2, "the editor renders one milestone form per panel");
  for (const [panelIndex, panel] of perPanel.entries()) {
    const panelRows = [...panel.matchAll(/<tr data-wbs-milestone-row\b([^>]*)>([\s\S]*?)<\/tr>/g)];
    assert.equal(panelRows.length, 3, `panel ${panelIndex} renders one row per stored milestone`);
    const names = panelRows.flatMap(([, , body]) => [...body.matchAll(/\bname="([^"]+)"/g)].map((match) => match[1]));
    assert.equal(new Set(names).size, names.length, `panel ${panelIndex} gives every control its own name: ${names.join(", ")}`);
    assert.equal(names.length, 12, `panel ${panelIndex} names all four controls on all three rows`);
    panelRows.forEach(([, attributes, body], index) => {
      assert.match(attributes, new RegExp(`data-milestone-token="${index}"`), "the row carries the token its names use");
      assert.match(body, new RegExp(`name="milestone_id_${index}"`), `row ${index} names its id field for that row`);
      assert.match(body, /data-milestone-ordinal/, `row ${index} exposes its ordinal cell so Add and Remove can renumber it`);
      assert.match(body, /data-milestone-field="weight"/, `row ${index} carries the role the reader selects by`);
    });
  }
});

test("WBS toolbar copies the selected element and pastes beneath the selected target", () => {
  const base = withWbsNodes(
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    [
      { id: "W-ROOT", parentKind: "project", parentWbsId: null, localCode: "1", name: "Project", sequenceNumber: 0, recordRevision: 1 },
      { id: "W-CIVIL", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "1.1", name: "Civil", sequenceNumber: 0, recordRevision: 1 },
      { id: "W-CIVIL-SITE", parentKind: "wbs", parentWbsId: "W-CIVIL", localCode: "1.1.1", name: "Site works", sequenceNumber: 0, recordRevision: 1 },
      { id: "W-PM", parentKind: "wbs", parentWbsId: "W-ROOT", localCode: "1.2", name: "Project management", sequenceNumber: 1, recordRevision: 1 },
    ],
  );
  let clickListener: ((event: Event) => void) | undefined;
  const clipboard = { textContent: "" };
  const pasteButton = { disabled: true };
  const clipboardError = { hidden: true, textContent: "" };
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (event: string, listener: (event: Event) => void) => {
      if (event === "click") clickListener = listener;
    },
    querySelector: (selector: string) => {
      if (selector === "[data-wbs-clipboard]") return clipboard;
      if (selector === "[data-wbs-paste]") return pasteButton;
      if (selector === "[data-wbs-clipboard-error]") return clipboardError;
      return null;
    },
  };
  const events: string[] = [];
  const options = {
    onWbsUpdate: (wbsId: string, input: { parentWbsId?: string | null }) => {
      events.push(`update:${wbsId}:${input.parentWbsId ?? ""}`);
    },
    onWbsCopy: (wbsId: string, targetParentWbsId: string, rootCode: string) => {
      events.push(`copy:${wbsId}:${targetParentWbsId}:${rootCode}`);
    },
  };
  // A fresh presentation identity forces the full render path; a real browser
  // keeps its DOM, while this stub only exposes the rendered string.
  const paint = (selectedWbsId: string): void => {
    renderMainWorkspace(
      container as unknown as HTMLElement,
      { ...base, activeMenu: "wbs" as const, selectedWbsId },
      { ...options, presentation: { ...DEFAULT_PRESENTATION } },
    );
  };
  paint("W-CIVIL");
  assert.match(container.innerHTML, /data-wbs-cut/);
  assert.match(container.innerHTML, /data-wbs-copy/);
  assert.match(container.innerHTML, /<button type="button" data-wbs-paste disabled>/);
  assert.match(container.innerHTML, /Clipboard empty/);

  const copyButton = { dataset: { wbsCopy: "" }, closest: () => copyButton };
  clickListener?.({ target: copyButton } as unknown as Event);
  assert.equal(clipboard.textContent, "Clipboard: copy — Civil (1.1)");
  assert.equal(pasteButton.disabled, false);

  // Selecting a different element keeps the page-local clipboard entry.
  paint("W-PM");
  assert.match(container.innerHTML, /Clipboard: copy — Civil \(1\.1\)/);
  const paste = { dataset: { wbsPaste: "" }, closest: () => paste };
  clickListener?.({ target: paste } as unknown as Event);
  assert.deepEqual(events, ["copy:W-CIVIL:W-PM:1.1"]);

  // Cut pastes by moving the existing record to the selected parent.
  paint("W-CIVIL-SITE");
  const cutButton = { dataset: { wbsCut: "" }, closest: () => cutButton };
  clickListener?.({ target: cutButton } as unknown as Event);
  assert.equal(clipboard.textContent, "Clipboard: cut — Site works (1.1.1)");
  paint("W-PM");
  clickListener?.({ target: paste } as unknown as Event);
  assert.deepEqual(events, ["copy:W-CIVIL:W-PM:1.1", "update:W-CIVIL-SITE:W-PM"]);
});

test("Layout Options persists progress line, baseline and Data Date toggles through the presentation callback", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const state = withActivities(createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), [
    {
      id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation",
      cells: { "activity.baseline_start": "2026-09-01", "activity.baseline_finish": "2026-09-05" },
    },
  ]);
  const chosen: [string, boolean][] = [];
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    presentation: normalizePresentation({
      bars: { baseline: { visible: true } },
      gantt: { progressLine: { visible: false }, dataDateLine: { visible: true } },
    }),
    onGanttDisplayToggle: (kind, visible) => chosen.push([kind, visible]),
  });
  assert.match(container.innerHTML, /data-layout-baseline checked/);
  assert.match(container.innerHTML, /data-layout-progress-line>/);
  assert.match(container.innerHTML, /data-layout-data-date-line checked/);
  const fire = (dataset: Record<string, string>, checked: boolean) => {
    const target = { dataset, checked, closest: () => null };
    listeners.get("change")?.({ target } as unknown as Event);
  };
  fire({ layoutProgressLine: "" }, true);
  fire({ layoutBaseline: "" }, false);
  fire({ layoutDataDateLine: "" }, false);
  assert.deepEqual(chosen, [
    ["progress-line", true],
    ["baseline", false],
    ["data-date-line", false],
  ]);
});

test("baseline bars stay disabled with an explicit reason when no stored window is loaded", () => {
  const empty = render("en", "schedule");
  assert.match(empty, /data-layout-baseline checked disabled/);
  assert.match(empty, /No stored baseline window is loaded for this project/);
});

test("Activity create form offers the stored default cost account from the real hierarchy", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const state = withWbsNodes(
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    [{ id: "WBS-1", parentKind: "project", parentWbsId: null, localCode: "1", name: "Root", sequenceNumber: 0, recordRevision: 1 }],
  );
  const captured: { value?: { costAccountId: string | null } } = {};
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    projectSummary: {
      project_id: "project-1",
      tenant_id: "tenant-1",
      name: "Project One",
      revision: 3,
      default_cost_account_id: "CA-CIVIL",
    } as ProjectSummary,
    costAccounts: [
      { account_id: "CA-CIVIL", name: "Civil works" },
      { account_id: "CA-MEP", name: "Mechanical" },
    ],
    onActivityCreate: (input) => { captured.value = input; },
  });
  assert.match(container.innerHTML, /<option value="CA-CIVIL" selected>CA-CIVIL — Civil works<\/option>/);
  assert.match(container.innerHTML, /<option value="CA-MEP" >CA-MEP — Mechanical<\/option>/);
  const values: Record<string, { value: string }> = {
    '[name="activity_id"]': { value: "A-102" },
    '[name="name"]': { value: "Civil activity" },
    '[name="duration_value"]': { value: "1" },
    '[name="wbs_id"]': { value: "WBS-1" },
    '[name="cost_account_id"]': { value: "CA-CIVIL" },
  };
  const form = {
    matches: (selector: string) => selector === "[data-activity-create-form]",
    querySelector: (selector: string) => values[selector] ?? null,
  };
  listeners.get("submit")?.({ target: form, preventDefault: () => {} } as unknown as Event);
  assert.equal(captured.value?.costAccountId, "CA-CIVIL");
});

test("a preference repaint keeps the mounted register windows instead of reloading them", () => {
  const base = createWorkspaceState(
    { tenant_id: "tenant-1", project_id: "project-1", revision: 3 },
    "en",
  );
  let windowIsPlaceholder = false;
  const mounted = {
    dataset: { pageProject: "project-1", pageLocale: "en" } as Record<string, string>,
    isConnected: true,
    contains: () => false,
  };
  const reattached: unknown[] = [];
  const placeholder = {
    replaceWith: (node: unknown) => {
      reattached.push(node);
      windowIsPlaceholder = false;
      mounted.isConnected = true;
    },
  };
  const container = {
    get innerHTML() {
      return "";
    },
    set innerHTML(_value: string) {
      // Replacing the markup detaches whatever the page module had mounted.
      windowIsPlaceholder = true;
      mounted.isConnected = false;
    },
    querySelectorAll: () => [],
    addEventListener: () => {},
    querySelector: (selector: string) => (selector === "[data-resources-page]"
      ? (windowIsPlaceholder ? placeholder : mounted)
      : null),
  };

  renderMainWorkspace(container as unknown as HTMLElement, { ...base, activeMenu: "resources" }, {
    presentation: DEFAULT_PRESENTATION,
  });
  assert.deepEqual(reattached, [], "the first paint has no mounted window to preserve");
  // The page module mounts into the placeholder, which is what the next paint
  // must find and keep.
  windowIsPlaceholder = false;
  mounted.isConnected = true;

  // Edit > User Preferences gives the renderer a new presentation object and
  // changes nothing else, so the window the user is reading has to survive it.
  renderMainWorkspace(container as unknown as HTMLElement, { ...base, activeMenu: "resources" }, {
    presentation: { ...DEFAULT_PRESENTATION, formats: normalizeFormats({ dateOrder: "day-first" }) },
  });
  assert.deepEqual(reattached, [mounted], "a preference apply must reattach the mounted window");

  // A window mounted for another project carries that project's rows, so it is
  // left behind and the placeholder mounts fresh.
  reattached.length = 0;
  windowIsPlaceholder = false;
  mounted.isConnected = true;
  mounted.dataset.pageProject = "project-2";
  const monthFirst = { presentation: { ...DEFAULT_PRESENTATION, formats: normalizeFormats({ dateOrder: "month-first" }) } };
  renderMainWorkspace(container as unknown as HTMLElement, { ...base, activeMenu: "resources" }, monthFirst);
  assert.deepEqual(reattached, [], "a window from another project must not be reused");

  // Publishing the applied preference bumps the layout revision and renders a
  // second time with the same presentation object. The sequence main.ts opens
  // for the apply keeps the window through that round trip, and closing it puts
  // every later rebuild back on the mount-fresh path.
  mounted.dataset.pageProject = "project-1";
  const workspaceContainer = container as unknown as HTMLElement;
  const endRepaint = beginWorkspaceRepaint(workspaceContainer);
  reattached.length = 0;
  windowIsPlaceholder = false;
  mounted.isConnected = true;
  renderMainWorkspace(workspaceContainer, { ...base, activeMenu: "resources" }, monthFirst);
  assert.deepEqual(reattached, [mounted], "the save render of the same apply must keep the window too");
  assert.equal(isWorkspaceRepaint(workspaceContainer), true, "the sequence stays open until the apply is published");
  endRepaint();
  assert.equal(isWorkspaceRepaint(workspaceContainer), false, "a released sequence must not keep preserving windows");
  endRepaint();
  assert.equal(isWorkspaceRepaint(workspaceContainer), false, "releasing twice must not close another sequence");
});

test("a relationship row command deletes once and only after confirmation", () => {
  const deletes: Array<[string, number]> = [];
  const { container, fire } = clickHarness();
  renderMainWorkspace(
    container as unknown as HTMLElement,
    createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    {
      onRelationshipDelete: (relationshipId, recordRevision) => {
        deletes.push([relationshipId, recordRevision]);
      },
    },
  );
  // The Details relationships tab, the Logic panel and the Gantt arrow menu all
  // name the link and its revision on the control, so one delegation carries the
  // same revision-guarded delete for every surface.
  fire({ relationshipDelete: "rel-1", relationshipRevision: "4" });
  assert.deepEqual(deletes, [["rel-1", 4]]);
  const previousWindow = (globalThis as { window?: unknown }).window;
  (globalThis as { window?: { confirm: () => boolean } }).window = { confirm: () => false };
  try {
    fire({ relationshipDelete: "rel-2", relationshipRevision: "9" });
  } finally {
    if (previousWindow === undefined) delete (globalThis as { window?: unknown }).window;
    else (globalThis as { window?: unknown }).window = previousWindow;
  }
  assert.deepEqual(deletes, [["rel-1", 4]], "a declined confirmation must not unlink anything");
  fire({ relationshipDelete: "rel-3", relationshipRevision: "0" });
  assert.deepEqual(deletes, [["rel-1", 4]], "a link without a usable revision is never deleted blindly");
});

test("the Projects register row menu offers Create Reflection on a normal project and Preview Changes on a what-if row", () => {
  const state = wbsActivityState();
  const registerRows: ProjectSummary[] = [
    { project_id: "p-src", tenant_id: "tenant-1", name: "North Tower", revision: 4 },
    { project_id: "p-ref", tenant_id: "tenant-1", name: "North Tower (What-if)", revision: 0, status: "what_if" },
  ];
  const record = { state, options: { projects: registerRows, onScenarioContextCommand: () => {} } };
  const sourceItems = workspaceMenuItems(
    record,
    { kind: "project-row", projectId: "p-src", anchor: {} as HTMLElement },
  );
  assert.deepEqual(sourceItems.map((item) => item.command), ["scenario.create-reflection"]);
  assert.equal(sourceItems[0]?.disabled, undefined);
  assert.equal(sourceItems[0]?.label, "Create Reflection");
  const reflectionItems = workspaceMenuItems(
    record,
    { kind: "project-row", projectId: "p-ref", anchor: {} as HTMLElement },
  );
  assert.deepEqual(reflectionItems.map((item) => item.command), [
    "scenario.compare-with-source",
    "scenario.preview-changes",
  ]);
  assert.equal(reflectionItems[0]?.disabled, undefined);
  assert.equal(reflectionItems[0]?.label, "Compare with Source");
  assert.equal(reflectionItems[1]?.label, "Preview Changes to Project");
  // The Persian register names the same journey for fa sessions.
  const faRecord = { state: { ...state, locale: "fa" }, options: { projects: registerRows, onScenarioContextCommand: () => {} } };
  const faSource = workspaceMenuItems(faRecord, { kind: "project-row", projectId: "p-src", anchor: {} as HTMLElement });
  assert.equal(faSource[0]?.label, "ساختن بازتاب");
  const faReflection = workspaceMenuItems(faRecord, { kind: "project-row", projectId: "p-ref", anchor: {} as HTMLElement });
  assert.equal(faReflection[0]?.label, "مقایسه با مبدأ");
  assert.equal(faReflection[1]?.label, "پیش‌نمایش تغییرات روی پروژه");
});

test("a shared reference project row refuses reflection with an honest reason", () => {
  const state = wbsActivityState();
  const shared: ProjectSummary[] = [
    { project_id: "p-shared", tenant_id: "tenant-1", name: "Reference Library", revision: 2 },
  ];
  const items = workspaceMenuItems(
    { state, options: { sharedProjects: shared, onScenarioContextCommand: () => {} } },
    { kind: "project-row", projectId: "p-shared", anchor: {} as HTMLElement },
  );
  assert.deepEqual(items.map((item) => item.command), ["scenario.create-reflection"]);
  assert.equal(items[0]?.disabled, true);
  assert.match(items[0]?.reason ?? "", /read-only/);
});

test("without scenario wiring the register row menu is honest instead of dead", () => {
  const state = wbsActivityState();
  const items = workspaceMenuItems(
    { state, options: { projects: [{ project_id: "p-1", tenant_id: "tenant-1", name: "Metro Line", revision: 3 }] } },
    { kind: "project-row", projectId: "p-1", anchor: {} as HTMLElement },
  );
  assert.equal(items[0]?.disabled, true);
  assert.match(items[0]?.reason ?? "", /scenario service/i);
});

/**
 * One register row's answer from the scenario service (Help v26 pp.24-25, SC-12), varied by
 * each test below. Defaults are the enabled shape: an entry is present and clickable.
 */
function menuAnswer(
  overrides: {
    what_if?: boolean;
    merge?: Partial<ScenarioMenuState["merge_reflection"]>;
    create?: Partial<ScenarioMenuState["create_reflection"]>;
  } = {},
): ScenarioMenuState {
  const whatIf = Boolean(overrides.what_if);
  return {
    contract_version: "cubi-scenario-menu-state.v1",
    kind: "scenario_menu_state",
    tenant_id: "tenant-1",
    project_id: whatIf ? "p-ref" : "p-src",
    what_if_status: whatIf,
    has_source_link: whatIf,
    source_project_id: whatIf ? "p-src" : "",
    link_status: whatIf ? "open" : "",
    create_reflection: { visible: true, enabled: true, reason_code: "", ...overrides.create },
    merge_reflection: {
      visible: true,
      enabled: true,
      hidden_reason: "",
      blockers: [],
      source: { project_id: "p-src", name: "North Tower", status: "active", checkout_state: "none" },
      ...overrides.merge,
    },
    divergences: [],
  };
}

const registerRows: ProjectSummary[] = [
  { project_id: "p-src", tenant_id: "tenant-1", name: "North Tower", revision: 4 },
  { project_id: "p-ref", tenant_id: "tenant-1", name: "North Tower (What-if)", revision: 0, status: "what_if" },
];

function registerMenu(
  projectId: string,
  answer: ScenarioMenuState | undefined,
  locale: "en" | "fa" = "en",
) {
  const state = { ...wbsActivityState(), locale };
  return workspaceMenuItems(
    {
      state,
      options: {
        projects: registerRows,
        onScenarioContextCommand: () => {},
        scenarioMenuState: () => answer,
      },
    },
    { kind: "project-row", projectId, anchor: {} as HTMLElement },
  );
}

test("the register hides Preview Changes when the service says the row has no source", () => {
  // p.25: "hidden when ... a what-if status but no source project field value". The row is
  // still a reflection the user can compare, so only the merge entry disappears.
  const hidden = menuAnswer({
    what_if: true,
    merge: {
      visible: false,
      enabled: false,
      hidden_reason: "MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE",
    },
  });
  const items = registerMenu("p-ref", hidden);
  assert.deepEqual(items.map((item) => item.command), ["scenario.compare-with-source"]);
  assert.equal(items.some((item) => item.disabled), false);
});

test("a disabled merge entry carries the code the write refuses with, in both languages", () => {
  const blocked = menuAnswer({
    what_if: true,
    merge: {
      enabled: false,
      blockers: [{
        code: "SCENARIO_SUPERUSER_REQUIRED",
        on: ["reflection"],
        detail: { missing_on: ["reflection"] },
      }],
    },
  });
  const english = registerMenu("p-ref", blocked);
  const preview = english.find((item) => item.command === "scenario.preview-changes");
  assert.equal(preview?.disabled, true);
  assert.match(preview?.reason ?? "", /superuser/);
  const persian = registerMenu("p-ref", blocked, "fa");
  const persianPreview = persian.find((item) => item.command === "scenario.preview-changes");
  assert.equal(persianPreview?.disabled, true);
  assert.match(persianPreview?.reason ?? "", /کاربر ارشد/);
  // Compare stays clickable: the refusal is about applying, not about reading.
  assert.equal(english[0]?.command, "scenario.compare-with-source");
  assert.equal(english[0]?.disabled, undefined);
});

test("a create entry the account cannot use is disabled with the service's reason", () => {
  // p.24: "The Create Reflection menu option is disabled when you do not have access to
  // create projects". The words come from the same code the create route would answer.
  const denied = menuAnswer({ what_if: false, create: { enabled: false, reason_code: "MENU_CREATE_DENIED_PRIVILEGE" } });
  const items = registerMenu("p-src", denied);
  assert.deepEqual(items.map((item) => item.command), ["scenario.create-reflection"]);
  assert.equal(items[0]?.disabled, true);
  assert.match(items[0]?.reason ?? "", /create projects/i);
  const persian = registerMenu("p-src", denied, "fa");
  assert.match(persian[0]?.reason ?? "", /ساختن پروژه/);
});

test("the menu answer can never widen the register's own classification", () => {
  // The service answers for both entries on every row. A normal project row is not a
  // reflection, so its row's menu must stay Create Reflection even if a cached answer
  // claims a merge entry: the cache takes entries away and never adds one.
  const widened = menuAnswer({
    what_if: false,
    merge: { visible: true, enabled: true },
  });
  const items = registerMenu("p-src", widened);
  assert.deepEqual(items.map((item) => item.command), ["scenario.create-reflection"]);
});

test("an enabled answer leaves the register's journey exactly as it was", () => {
  const allowed = menuAnswer({ what_if: true });
  const items = registerMenu("p-ref", allowed);
  assert.deepEqual(items.map((item) => item.command), [
    "scenario.compare-with-source",
    "scenario.preview-changes",
  ]);
  assert.equal(items[1]?.disabled, undefined);
});

test("right-clicking a register row asks the service for that row's answer", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const probed: string[] = [];
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-src", revision: 4 }, "en"),
    activeMenu: "project" as const,
  };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    projects: registerRows,
    onScenarioContextCommand: () => {},
    onScenarioMenuProbe: (projectId) => { probed.push(projectId); },
  });
  const row = {
    dataset: { projectRow: "p-src" },
    getBoundingClientRect: () => ({ left: 8, top: 8, right: 8, bottom: 8, width: 0, height: 0, x: 8, y: 8, toJSON: () => ({}) }),
    closest: (selector: string) => (selector === "tr[data-project-row]" ? row : null),
  };
  listeners.get("contextmenu")?.({
    target: row,
    preventDefault: () => {},
    clientX: 40,
    clientY: 30,
  } as unknown as Event);
  assert.deepEqual(probed, ["p-src"]);
});

/**
 * SC-41: Help v26 p.24 gives the register's Delete its own answer ("the link is deleted from the
 * source project field in the reflection") and Ch.12 its own profile box, so the row menu has to
 * carry it beside the scenario family without belonging to it. The shape is asserted for every
 * classification the row can arrive with, including the ones where a scenario entry is hidden or
 * disabled - the delete answers to a different authority than the create does.
 */
function registerRowMenu(
  projectId: string,
  options: {
    answer?: ScenarioMenuState;
    shared?: boolean;
    wired?: boolean;
    locale?: "en" | "fa";
  } = {},
) {
  const state = { ...wbsActivityState(), locale: options.locale ?? "en" };
  return workspaceMenuItems(
    {
      state,
      options: {
        projects: options.shared ? [] : registerRows,
        sharedProjects: options.shared ? [
          { project_id: "p-shared", tenant_id: "tenant-1", name: "Reference Library", revision: 2 },
        ] : [],
        onScenarioContextCommand: () => {},
        ...(options.wired === false ? {} : { onProjectDelete: () => {} }),
        scenarioMenuState: () => options.answer,
      },
    },
    { kind: "project-row", projectId, anchor: {} as HTMLElement },
  );
}

test("every reachable register row shape also offers the register's own Delete", () => {
  const source = registerRowMenu("p-src");
  assert.deepEqual(source.map((item) => item.command), ["scenario.create-reflection", "project.delete"]);
  const del = source[1];
  assert.equal(del?.label, "Delete");
  assert.equal(del?.icon, "delete");
  // Ch.12 keeps the command out of the scenario family, so the separator says it is a new group.
  assert.equal(del?.separatorBefore, true);
  assert.equal(del?.disabled, undefined);
  const reflection = registerRowMenu("p-ref");
  assert.deepEqual(reflection.map((item) => item.command), [
    "scenario.compare-with-source",
    "scenario.preview-changes",
    "project.delete",
  ]);
  assert.equal(reflection[2]?.disabled, undefined);
  // p.24: the create is disabled when the account cannot create projects. That box is not the
  // delete's box, so the row keeps its Delete and the service refuses by name if need be.
  const blockedCreate = registerRowMenu("p-src", {
    answer: menuAnswer({ create: { enabled: false, reason_code: "MENU_CREATE_DISABLED_NO_PROJECT_CREATE" } }),
  });
  assert.deepEqual(blockedCreate.map((item) => item.command), ["scenario.create-reflection", "project.delete"]);
  assert.equal(blockedCreate[0]?.disabled, true);
  assert.equal(blockedCreate[1]?.disabled, undefined);
  // p.25's hidden merge shape: only the merge entry disappears.
  const hiddenMerge = registerRowMenu("p-ref", {
    answer: menuAnswer({
      what_if: true,
      merge: { visible: false, enabled: false, hidden_reason: "MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE" },
    }),
  });
  assert.deepEqual(hiddenMerge.map((item) => item.command), ["scenario.compare-with-source", "project.delete"]);
  // A shared reference project is read-only by nature (Ch.12), so the row offers the command and
  // says why it cannot run it - the same sentence the window would repeat.
  const shared = registerRowMenu("p-shared", { shared: true });
  assert.deepEqual(shared.map((item) => item.command), ["scenario.create-reflection", "project.delete"]);
  assert.equal(shared[1]?.disabled, true);
  assert.match(shared[1]?.reason ?? "", /read-only and cannot be deleted/);
  assert.equal(registerRowMenu("p-shared", { shared: true, locale: "fa" })[1]?.label, "حذف");
  // Without a handler the command is not offered at all: an item that runs nothing is a promise
  // the surface cannot keep, which is the rule the scenario entries already follow.
  const unwired = registerRowMenu("p-src", { wired: false });
  assert.deepEqual(unwired.map((item) => item.command), ["scenario.create-reflection"]);
});


/**
 * p.24's Source Project field as the register paints it (SC-13): the source's Project ID,
 * read-only, on the reflection's row. The assertions read the table the browser would
 * show rather than a second copy of the rule, and they count the header against the body so
 * a column cannot arrive in one and not the other.
 */
function registerHtml(
  links: Record<string, ScenarioSourceLink>,
  locale: "en" | "fa" = "en",
): string {
  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, locale),
    activeMenu: "project" as const,
  };
  const listed: ProjectSummary[] = [
    { project_id: "p-1", tenant_id: "tenant-1", name: "Reflection North", revision: 3 },
    { project_id: "p-2", tenant_id: "tenant-1", name: "Depot", revision: 2 },
  ];
  const container = { innerHTML: "", querySelectorAll: () => [], addEventListener: () => {} };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    projects: listed,
    scenarioSourceLink: (projectId) => links[projectId],
  });
  const html = container.innerHTML;
  const start = html.indexOf("cp-project-register-table");
  const end = html.indexOf("</table>", start);
  return html.slice(start, end);
}

test("the register paints the Source Project field as a read-only label", () => {
  const table = registerHtml({
    "p-1": {
      project_id: "p-1",
      source_project_id: "p-0",
      source_revision: 7,
      status: "open",
      created_at: "2026-12-08T00:00:00+00:00",
    },
  });

  assert.match(table, /<th>Source Project<\/th>/);
  assert.match(table, /<code data-project-source-link="p-1">p-0<\/code>/);
  // A row the service did not name gets an empty field, not a guess and not its own id.
  assert.match(table, /data-project-source-link-empty="p-2"/);

  const headerCells = (table.match(/<th>/g) ?? []).length;
  const bodyStart = table.indexOf("<tbody>");
  const firstRow = table.slice(bodyStart, table.indexOf("</tr>", bodyStart));
  const bodyCells = (firstRow.match(/<td/g) ?? []).length;
  assert.equal(headerCells, 9, "the header gained a column the body does not have");
  assert.equal(bodyCells, headerCells, "the row gained a cell the header does not name");

  const cell = table.slice(table.indexOf('data-project-source-link="p-1"'));
  const cellHtml = cell.slice(0, cell.indexOf("</td>"));
  // p.24: "Note that this field is read-only." No control may appear inside it, and no
  // handler may be wired to it (DEC-014: the link is written by create and by the merge).
  assert.doesNotMatch(cellHtml, /<input|<select|<button|<textarea|contenteditable|data-project-source-set/);
});

test("the Source Project column is named in both register languages", () => {
  assert.match(registerHtml({}), /<th>Source Project<\/th>/);
  assert.match(registerHtml({}, "fa"), /<th>پروژهٔ مبدأ<\/th>/);
});

/**
 * REF-001 — Help v26, printed page 24 of 61, steps 2-5: Customize moves a field between the
 * Available and Selected Options columns, the Up and Down buttons change its position, and OK
 * answers with the register. So the table has to be painted from a stored selection rather than
 * from nine unconditional fields, while p.24's read-only Source Project rule holds at every
 * position. The driver below clicks the dialog's own attributes through the register's delegated
 * listener, which is the path the browser takes; the pure reorder rules are in
 * `project-register-columns.test.ts`.
 */
interface RegisterHarness {
  html: () => string;
  click: (dataset: Record<string, string>) => void;
  change: (dataset: Record<string, string>, value?: string) => void;
  stored: () => string[] | null;
  close: () => void;
}

function registerColumnsHarness(
  t: { after: (fn: () => void) => void },
  options: {
    locale?: "en" | "fa";
    stored?: readonly string[];
    links?: Record<string, ScenarioSourceLink>;
  },
): RegisterHarness {
  const locale = options.locale ?? "en";
  const listeners = new Map<string, ((event: Event) => void)[]>();
  const section: { outerHTML: string; querySelector: () => null } = { outerHTML: "", querySelector: () => null };
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: (selector: string) => (selector === "[data-project-register]" ? section : null),
    addEventListener: (type: string, listener: (event: Event) => void) => {
      listeners.set(type, [...(listeners.get(type) ?? []), listener]);
    },
  };
  const data: Record<string, string> = options.stored
    ? { [PROJECT_REGISTER_COLUMNS_STORAGE_KEY]: JSON.stringify(options.stored) }
    : {};
  const previousWindow = Object.getOwnPropertyDescriptor(globalThis, "window");
  const cleanup = (): void => {
    if (previousWindow) Object.defineProperty(globalThis, "window", previousWindow);
    else delete (globalThis as { window?: unknown }).window;
    delete (globalThis as { document?: unknown }).document;
    delete (globalThis as { HTMLInputElement?: unknown }).HTMLInputElement;
  };
  // Registered before anything else can throw, so a failing assertion cannot leave the stub behind
  // for the next test in the file.
  t.after(cleanup);
  Object.defineProperty(globalThis, "window", {
    value: {
      localStorage: {
        getItem: (key: string) => data[key] ?? null,
        setItem: (key: string, value: string) => {
          data[key] = String(value);
        },
      },
    },
    configurable: true,
  });
  // The register wires its document-level click guard only when a document exists, so the stub has
  // to answer the calls the real document gets; `activeElement: null` keeps a repaint on its
  // no-focus-restoration path.
  (globalThis as { document?: unknown; HTMLInputElement?: unknown }).document = {
    activeElement: null,
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  (globalThis as { HTMLInputElement?: unknown }).HTMLInputElement = class {};

  const state = {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "p-1", revision: 3 }, locale),
    activeMenu: "project" as const,
  };
  const listed: ProjectSummary[] = [
    { project_id: "p-1", tenant_id: "tenant-1", name: "Reflection North", revision: 3, business_domain: "infrastructure", status: "active" },
    { project_id: "p-2", tenant_id: "tenant-1", name: "Depot", revision: 2, business_domain: "industrial", status: "planned" },
  ];
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    projects: listed,
    scenarioSourceLink: (projectId) => options.links?.[projectId],
  });

  const emptyRect = () => ({ left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 });
  // The delegated listener reads geometry and attribute helpers off whichever node a click landed
  // on, so the fake answers with the same surface a real element gives it.
  const fakeNode = (dataset: Record<string, string>, value?: string) => ({
    dataset,
    value,
    closest: () => fakeNode(dataset, value),
    matches: () => false,
    hasAttribute: () => false,
    getAttribute: () => null,
    getBoundingClientRect: emptyRect,
  });

  return {
    html: () => (section.outerHTML || container.innerHTML),
    click: (dataset: Record<string, string>) => {
      const target = fakeNode(dataset);
      target.closest = () => target;
      for (const listener of listeners.get("click") ?? []) {
        listener({ target } as unknown as Event);
      }
    },
    change: (dataset: Record<string, string>, value?: string) => {
      const target = fakeNode(dataset, value);
      target.closest = () => target;
      for (const listener of listeners.get("change") ?? []) {
        listener({ target } as unknown as Event);
      }
    },
    stored: () => {
      const raw = data[PROJECT_REGISTER_COLUMNS_STORAGE_KEY];
      return raw ? (JSON.parse(raw) as string[]) : null;
    },
    close: cleanup,
  };
}

/** The header text the register currently shows, in the order it shows it. */
function registerHeaders(html: string): string[] {
  const start = html.indexOf("cp-project-register-table");
  const head = html.slice(start, html.indexOf("</thead>", start));
  return [...head.matchAll(/<th>([^<]*)<\/th>/g)].map((match) => match[1]);
}

/** The `<td>` count of the first body row, so a column cannot arrive in the header only. */
function registerRowCells(html: string): number {
  const bodyStart = html.indexOf("<tbody>", html.indexOf("cp-project-register-table"));
  const firstRow = html.slice(bodyStart, html.indexOf("</tr>", bodyStart));
  return (firstRow.match(/<td/g) ?? []).length;
}

test("the register paints the stored selection instead of the nine fields unconditionally", (t) => {
  const harness = registerColumnsHarness(t, { stored: ["project_name", "source_project", "status"] });
  const html = harness.html();

  assert.deepEqual(registerHeaders(html), ["Project Name", "Source Project", "Status"]);
  assert.equal(registerRowCells(html), 3, "a column entered the header without entering the rows");
  // The fields left out are not painted in another shape either.
  assert.doesNotMatch(html, /<th>Start Date<\/th>/);
  assert.doesNotMatch(html, /data-project-open="p-2"/);
  // Help's read-only field keeps its own markup in whatever column position it lands.
  assert.match(html, /<th>Source Project<\/th>/);
  assert.match(html, /data-project-source-link-empty="p-1"/);
});

test("nothing is stored, so the register opens exactly as it drew before the dialog existed", (t) => {
  const harness = registerColumnsHarness(t, {});

  assert.deepEqual(registerHeaders(harness.html()), [
    "Project ID", "Project Name", "Source Project", "Business Domain", "Start Date",
    "Date System", "Primary Calendar", "Status", "Open",
  ]);
  assert.equal(harness.stored(), null, "rendering a register wrote a preference nobody chose");
});

test("Customize opens Available and Selected Options without redrawing the table", (t) => {
  const harness = registerColumnsHarness(t, {});

  harness.click({ projectColumnsOpen: "" });
  const html = harness.html();
  assert.match(html, /<dialog [^>]*data-project-columns-dialog[^>]*\bopen\b/);
  assert.match(html, /Available Options/);
  assert.match(html, /Selected Options/);
  assert.deepEqual(registerHeaders(html), registerHeaders(harness.html()), "the draft already reached the table");
  assert.equal(registerHeaders(html).length, 9, "opening the dialog changed the register behind it");
});

test("Remove only takes the field out when OK is pressed, and Cancel keeps the stored layout", (t) => {
  const harness = registerColumnsHarness(t, { stored: ["project_id", "source_project", "status"] });

  harness.click({ projectColumnsOpen: "" });
  harness.click({ projectColumnsRemove: "source_project" });
  // The draft is live in the dialog but not in the register: p.24's OK is what answers with a table.
  assert.deepEqual(registerHeaders(harness.html()), ["Project ID", "Source Project", "Status"]);
  assert.match(harness.html(), /data-project-columns-add="source_project"/);
  harness.click({ projectColumnsCancel: "" });
  assert.deepEqual(registerHeaders(harness.html()), ["Project ID", "Source Project", "Status"]);
  assert.doesNotMatch(harness.html(), /<dialog [^>]*\bopen\b/);
  assert.deepEqual(harness.stored(), ["project_id", "source_project", "status"], "Cancel persisted an abandoned customization");

  harness.click({ projectColumnsOpen: "" });
  harness.click({ projectColumnsRemove: "source_project" });
  harness.click({ projectColumnsOk: "" });
  assert.deepEqual(registerHeaders(harness.html()), ["Project ID", "Status"]);
  assert.deepEqual(harness.stored(), ["project_id", "status"], "step 5 did not survive the visit");
});

test("step 3 then step 4: Add puts Source Project in the selection and Up moves it", (t) => {
  const withoutSource = ["project_id", "project_name", "business_domain", "start_date", "date_system", "primary_calendar", "status", "open"];
  const harness = registerColumnsHarness(t, { stored: withoutSource, links: { "p-1": {
    project_id: "p-1", source_project_id: "p-0", source_revision: 7, status: "open", created_at: "2026-12-08T00:00:00+00:00",
  } } });

  // Step 3: the field Help names enters Selected Options at the end.
  harness.click({ projectColumnsOpen: "" });
  harness.click({ projectColumnsAdd: "source_project" });
  harness.click({ projectColumnsOk: "" });
  assert.equal(registerHeaders(harness.html()).at(-1), "Source Project");
  assert.deepEqual(harness.stored(), [...withoutSource, "source_project"]);

  // Step 4: one Up click moves it, and the field stays read-only in its new position.
  harness.click({ projectColumnsOpen: "" });
  harness.click({ projectColumnsMove: "source_project", delta: "-1" });
  harness.click({ projectColumnsOk: "" });
  assert.equal(registerHeaders(harness.html()).at(-2), "Source Project");
  assert.deepEqual(harness.stored(), [...withoutSource.slice(0, -1), "source_project", "open"]);

  const row = harness.html().slice(harness.html().indexOf('data-project-row="p-1"'));
  const cell = row.slice(row.indexOf("data-project-source-link="));
  assert.doesNotMatch(cell.slice(0, cell.indexOf("</td>")), /<input|<select|<button|<textarea|contenteditable/);
});

test("an arrow at the end of the list does not wrap the column to the top", (t) => {
  const harness = registerColumnsHarness(t, { stored: ["project_id", "project_name", "source_project"] });

  harness.click({ projectColumnsOpen: "" });
  harness.click({ projectColumnsMove: "project_id", delta: "-1" });
  harness.click({ projectColumnsOk: "" });
  assert.deepEqual(registerHeaders(harness.html()), ["Project ID", "Project Name", "Source Project"]);
  assert.deepEqual(harness.stored(), ["project_id", "project_name", "source_project"]);
});

test("a filter repaint carries the custom columns across the outerHTML swap", (t) => {
  const harness = registerColumnsHarness(t, { stored: ["project_name", "source_project"] });

  // The status filter is the path the register already had: it refreshes the same section, so the
  // column set a user chose has to survive it rather than fall back to the catalogue.
  harness.change({ projectStatusFilter: "" }, "planned");
  assert.match(harness.html(), /1 of 2 projects/);
  assert.deepEqual(registerHeaders(harness.html()), ["Project Name", "Source Project"], "the repaint reset the layout");
  assert.equal(registerRowCells(harness.html()), 2);
});

test("the column dialog answers in Persian", (t) => {
  const harness = registerColumnsHarness(t, { locale: "fa", stored: ["project_name", "source_project", "status"] });

  assert.deepEqual(registerHeaders(harness.html()), ["نام پروژه", "پروژهٔ مبدأ", "وضعیت"]);
  harness.click({ projectColumnsOpen: "" });
  assert.match(harness.html(), /سفارشی‌کردن ستون‌های پروژه/);
  assert.match(harness.html(), /data-project-columns-remove="source_project">برداشتن</);
});

test("the Customize control sits in the register toolbar in both languages", (t) => {
  const en = registerColumnsHarness(t, {});
  const fa = registerColumnsHarness(t, { locale: "fa" });
  t.after(() => {
    en.close();
    fa.close();
  });

  assert.match(en.html(), /<button type="button" class="cp-project-columns-open" data-project-columns-open>Customize Columns<\/button>/);
  assert.match(fa.html(), /data-project-columns-open>سفارشی‌سازی ستون‌ها</);
});

// CB-31 — the Options tab's print choices arrive as render-time DOM stamps, never injected CSS.
// These assertions pin the stamp vocabulary at the emitter end; ui-layout.test.ts pins the same
// names at the styles.css end, so a rename on either side fails a suite instead of silently
// printing wrong. Help `pages.txt:33649-33682`.

test("CB-31: the Options tab's marks land as DOM stamps on the root and the panes", () => {
  const previousWindow = Object.getOwnPropertyDescriptor(globalThis, "window");
  Object.defineProperty(globalThis, "window", { value: { localStorage: layoutStorage({}) }, configurable: true });
  try {
    const rootOps: Array<[string, string | null]> = [];
    const root = {
      setAttribute: (name: string, value: string) => void rootOps.push([name, value]),
      removeAttribute: (name: string) => void rootOps.push([name, null]),
    };
    const container: RenderContainer & { closest: (selector: string) => unknown } = {
      innerHTML: "",
      querySelectorAll: () => [],
      closest: (selector: string) => (selector === "#workspace" ? root : null),
    };
    // Shipped marks: the grid stamp is cleared from the root every render and no pane is stamped
    // out of the print.
    renderMainWorkspace(container as unknown as HTMLElement, wbsActivityState(), {
      pageSetup: DEFAULT_PAGE_SETUP,
    });
    assert.deepEqual(rootOps, [
      ["data-cubi-print-grid", null],
      ["data-cubi-print-break-groups", null],
    ]);
    assert.doesNotMatch(container.innerHTML, /data-print-include/);
    assert.doesNotMatch(container.innerHTML, /data-print-group-break/);
    assert.doesNotMatch(container.innerHTML, /data-print-break-before/);
    // Grid Lines off (`:33663`) + Break Page Every Group on (`:33680-33681`): the root stamps
    // flip, and every group row on both sides marks its page break.
    rootOps.length = 0;
    renderMainWorkspace(container as unknown as HTMLElement, wbsActivityState(), {
      pageSetup: { ...DEFAULT_PAGE_SETUP, options: { print: { gridLines: false }, breakPageEveryGroup: true } },
    });
    assert.deepEqual(rootOps, [
      ["data-cubi-print-grid", "off"],
      ["data-cubi-print-break-groups", ""],
    ]);
    assert.match(container.innerHTML, /data-print-group-break="first" data-wbs-row="W-ROOT"/);
    assert.match(container.innerHTML, /data-print-group-break="first" data-gantt-wbs-id="W-ROOT"/);
    // The panes carry their own surface keys: Activity Table (`:33661`) and Gantt (`:33664`).
    rootOps.length = 0;
    renderMainWorkspace(container as unknown as HTMLElement, wbsActivityState(), {
      pageSetup: { ...DEFAULT_PAGE_SETUP, options: { print: { activityTable: false, ganttChart: false } } },
    });
    assert.match(container.innerHTML, /id="cp-activity-grid"[^>]*data-print-include="off"/);
    assert.match(container.innerHTML, /id="cp-gantt"[^>]*data-print-include="off"/);
    assert.doesNotMatch(container.innerHTML, /id="cp-details"[^>]*data-print-include/);
  } finally {
    if (previousWindow) Object.defineProperty(globalThis, "window", previousWindow);
    else delete (globalThis as { window?: unknown }).window;
  }
});

test("CB-31: the network's Trace Logic surface stamps its include mark and its following-page break", () => {
  // Help: "Trace logic will print on the following page" (`:33676-33677`) - the break stamp is
  // tied to the Activity Network + Trace Logic pair, and clearing the mark stamps the surface out
  // of the print without touching the break.
  const state = {
    ...withRelationships(
      withActivities(createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"), [
        { id: "A", wbsId: "W1", code: "A", name: "Kickoff" },
        { id: "B", wbsId: "W1", code: "B", name: "Design" },
      ]),
      [{ id: "r1", predecessorId: "A", successorId: "B", type: "FS", lagValue: "2", lagUnit: "working-day", recordRevision: 1 }],
    ),
    selectedActivityId: "B",
  };
  const storage = layoutStorage({
    "cubi:workspace:top-layout:tenant-1:project-1:schedule": "activity-network",
    "cubi:workspace:bottom-layout:tenant-1:project-1:schedule": "trace-logic",
  });
  const previousWindow = Object.getOwnPropertyDescriptor(globalThis, "window");
  Object.defineProperty(globalThis, "window", { value: { localStorage: storage }, configurable: true });
  try {
    const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
    renderMainWorkspace(container as unknown as HTMLElement, state, {
      pageSetup: { ...DEFAULT_PAGE_SETUP, options: { print: { traceLogic: false } } },
    });
    assert.match(
      container.innerHTML,
      /id="cp-details"[^>]*data-print-include="off"[^>]*data-print-break-before="page"/,
    );
    // Shipped mark: no include stamp, and the following-page break stays.
    renderMainWorkspace(container as unknown as HTMLElement, state, { pageSetup: DEFAULT_PAGE_SETUP });
    assert.doesNotMatch(container.innerHTML, /id="cp-details"[^>]*data-print-include/);
    assert.match(container.innerHTML, /id="cp-details"[^>]*data-print-break-before="page"/);
  } finally {
    if (previousWindow) Object.defineProperty(globalThis, "window", previousWindow);
    else delete (globalThis as { window?: unknown }).window;
  }
});

test("CB-31: All Columns adds registry-minus-chosen cells that only paper shows", () => {
  // Help `:33662`: "Mark to include all columns on the printed layout." The extra cells carry
  // .cp-print-only-column (a screen-none rule in styles.css), sit after the chosen columns in
  // registry order, and every row carries them so the header and the body keep one cell count.
  const registry: FieldRegistry = {
    registry_version: "p6-field-registry.v1",
    reference_product: "Oracle Primavera P6 Professional",
    reference_version: "P6-compatible",
    status: "active",
    fields: [
      { field_id: "activity.id", subject_area: "Activity", p6_field: "Id", display_name: "Activity ID", data_type: "string", writable: true, computed: false, disposition: "standard" },
      { field_id: "activity.name", subject_area: "Activity", p6_field: "Name", display_name: "Activity Name", data_type: "string", writable: true, computed: false, disposition: "standard" },
      { field_id: "activity.planned_duration", subject_area: "Activity", p6_field: "PlannedDuration", display_name: "Original Duration", data_type: "duration", writable: true, computed: false, disposition: "standard" },
      { field_id: "wbs.code", subject_area: "WBS", p6_field: "Code", display_name: "WBS Code", data_type: "string", writable: true, computed: false, disposition: "standard" },
    ],
  };
  const layout: LayoutDefinition = {
    schema_version: "p6-layout.v1",
    scope: "project",
    view_id: "activity",
    revision: 4,
    columns: [
      { field_id: "activity.id", visible: true, order: 0, label: "ID", width: 120, alignment: "start", pinned: false, frozen: false },
      { field_id: "activity.name", visible: true, order: 1, width: 260, alignment: "start", pinned: false, frozen: false },
    ],
  };
  const state = setP6Presentation(wbsActivityState(), registry, layout);
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    pageSetup: { ...DEFAULT_PAGE_SETUP, options: { print: { allColumns: true } } },
  });
  const html = container.innerHTML;
  // The header gains the two registry columns the layout does not carry, after the chosen ones.
  assert.match(html, /data-column-id="activity.planned_duration"[^>]*class="cp-p6-column cp-print-only-column/);
  assert.match(html, /data-column-id="wbs.code"[^>]*class="cp-p6-column cp-print-only-column/);
  assert.ok(
    html.indexOf('data-column-id="wbs.code"') > html.indexOf('data-column-id="activity.name"'),
    "the print-only columns follow the chosen ones",
  );
  // An activity row and a WBS band both carry the cells - every row keeps the header's count.
  assert.match(html, /data-activity-id="A-1"[^]*?data-column-id="activity.planned_duration"[^>]*class="cp-p6-column cp-print-only-column/);
  assert.match(html, /data-wbs-row="W-ROOT"[^]*?data-column-id="wbs.code"[^>]*class="cp-p6-column cp-p6-wbs-cell-td cp-print-only-column/);
  // The mark off emits nothing extra: the printed table is exactly the chosen columns.
  const chosen: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(chosen as unknown as HTMLElement, state, { pageSetup: DEFAULT_PAGE_SETUP });
  assert.doesNotMatch(chosen.innerHTML, /cp-print-only-column/);
});

test("CB-31: the Timescale window swaps in a second Gantt board for paper", () => {
  // Help `:33654-33658`: Start and Finish bound the printed date range - a window on the printed
  // timescale axis, never a row filter. The screen board keeps the full scale.
  const state = wbsActivityState();
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state, {
    pageSetup: {
      ...DEFAULT_PAGE_SETUP,
      options: {
        timescaleStart: { kind: "custom", date: "2026-09-02" },
        timescaleFinish: { kind: "custom", date: "2026-09-04" },
      },
    },
  });
  const html = container.innerHTML;
  assert.match(html, /class="cp-gantt-print-window has-print-window"/);
  const screenAt = html.indexOf('class="cp-gantt-screen-layer"');
  const printAt = html.indexOf('class="cp-gantt-print-layer"');
  assert.ok(screenAt >= 0 && printAt > screenAt);
  // NO row filtering: every activity row exists in both boards...
  assert.equal((html.match(/data-gantt-activity-id="A-1"/g) ?? []).length, 2);
  // ...but A-1's bar is scaled against a different window on each side, so its geometry
  // cannot be the same string.
  const screenBoard = html.slice(screenAt, printAt);
  const printBoard = html.slice(printAt);
  const barGeometry = (chunk: string): string | null =>
    /data-gantt-activity-id="A-1"[\s\S]*?left:([0-9.]+)%;width:([0-9.]+)%/.exec(chunk)?.slice(1).join("/") ?? null;
  const screenBar = barGeometry(screenBoard);
  const printBar = barGeometry(printBoard);
  assert.ok(screenBar && printBar && screenBar !== printBar, `screen ${screenBar} vs print ${printBar}`);
  // Without a window the markup is exactly one board - the DOM is unchanged.
  const plain: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(plain as unknown as HTMLElement, state, { pageSetup: DEFAULT_PAGE_SETUP });
  assert.doesNotMatch(plain.innerHTML, /cp-gantt-print-window|cp-gantt-screen-layer|cp-gantt-print-layer/);
});

test("CB-32: Edit > Dissolve is gated only by Help's rule for the row under the pointer", () => {
  const lonely = { ...wbsActivityState(), selectedActivityId: "A-1" };
  // Typed against the menu builder's own state parameter: withRelationships returns a
  // WorkspaceState whose selectedActivityId is nullable, so `typeof lonely` is too narrow.
  const dissolveItem = (target: Parameters<typeof workspaceMenuItems>[0]["state"], canWrite = true) => workspaceMenuItems(
    { state: target, options: { canWrite } },
    { kind: "table-activity", activityId: "A-1", anchor: {} as HTMLElement },
  ).find((item) => item.command === "edit.dissolve");
  const rel = (id: string, predecessorId: string, successorId: string, type: "FS" | "FF") => ({
    id, predecessorId, successorId, type, lagValue: "0", lagUnit: "d", recordRevision: 1,
  });

  // pages.txt:11287-11288: without a predecessor there is nothing to rejoin, and the row
  // says which half is missing instead of a blanket "unavailable".
  const bare = dissolveItem(lonely);
  assert.equal(bare?.disabled, true, "Help leaves the row off until it holds both halves of the link");
  assert.match(bare?.reason ?? "", /with a predecessor/);

  // A predecessor and no successor is still refused, and the sentence names the successor.
  const predOnly = withRelationships(lonely, [rel("R-P", "A-2", "A-1", "FS")]);
  assert.match(dissolveItem(predOnly)?.reason ?? "", /with a successor/);
  assert.doesNotMatch(dissolveItem(predOnly)?.reason ?? "", /with a predecessor/);

  // Both halves: the family answers the canonical path from the opened session's scope
  // (dissolve_routes.py, served end to end in tests/test_dissolve_production_composition.py),
  // so the row is live and carries no refusal at all.
  const both = withRelationships(lonely, [
    rel("R-P", "A-2", "A-1", "FS"),
    rel("R-S", "A-1", "B-1", "FF"),
  ]);
  assert.equal(dissolveItem(both)?.disabled, false, "a row with both halves is not disabled for a missing service");
  assert.equal(dissolveItem(both)?.reason, undefined, "the route answers, so the row has nothing left to refuse");
  assert.doesNotMatch(dissolveItem(both)?.reason ?? "", /route is unreachable|WBS band/);
});


// SCH-003: what the Logic panel's lag-calendar editor shows and dispatches.
function lagLogicState(locale: "en" | "fa" = "en", stamped?: {
  lagCalendarOption: string;
  lagCalendarId: string;
  lagCalendarVersion: string;
}) {
  let state = createWorkspaceState({ tenant_id: "t", project_id: "p", revision: 1 }, locale);
  state = withActivities(state, [
    { id: "A-1", wbsId: "W-1", code: "01", name: "Excavate", cells: {} },
    { id: "A-2", wbsId: "W-1", code: "02", name: "Concrete", cells: {} },
  ]);
  state = withRelationships(state, [{
    id: "R-1", predecessorId: "A-1", successorId: "A-2", type: "FS",
    lagValue: "2", lagUnit: "working-day", recordRevision: 1, ...stamped,
  }]);
  return state;
}

const LAG_CATALOG = {
  status: "loaded" as const,
  errorCode: null,
  calendars: [
    { calendarId: "CAL-2", calendarVersion: "v9", kind: "working-day", calendarType: "project", name: "Night shift", recordRevision: 1 },
    { calendarId: "CAL-3", calendarVersion: "v1", kind: "working-day", calendarType: "project", name: "Ramadan", recordRevision: 1 },
  ],
};

/** The editor of one row, so an assertion cannot be satisfied by another form. */
function lagFormMarkup(html: string): string {
  const start = html.indexOf('data-relationship-lag-form="R-1"');
  assert.notEqual(start, -1, "the row renders no lag editor at all");
  return html.slice(start, html.indexOf("</form>", start));
}

test("the logic panel offers Help's four lag policies and the follow-project answer", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, { ...lagLogicState(), calendarCatalog: LAG_CATALOG });
  const form = lagFormMarkup(container.innerHTML);
  for (const option of [
    "SUCCESSOR_ACTIVITY_CALENDAR",
    "PREDECESSOR_ACTIVITY_CALENDAR",
    "24_HOUR_CALENDAR",
    "PROJECT_DEFAULT_CALENDAR",
  ]) {
    assert.match(form, new RegExp(`<option value="${option}">`), option);
  }
  // A row the register never wrote sits on the project-wide field, and only the
  // sentinel policy and the empty reference may start selected.
  assert.match(form, /<option value="" selected>Follow the project option</);
  assert.match(form, /<option value="" selected>The calendars these activities already use</);
  assert.equal((form.match(/ selected>/g) ?? []).length, 2, "a policy the register never wrote is pre-selected");
  // The reference names an exact published version, because a half reference is
  // refused by the route.
  assert.match(form, /<select name="lag_calendar_ref" data-relationship-lag-ref-options>/);
  assert.match(form, /<option value="CAL-2" data-lag-calendar-version="v9">CAL-2 v9 — Night shift<\/option>/);
  assert.match(form, /<option value="CAL-3" data-lag-calendar-version="v1">CAL-3 v1 — Ramadan<\/option>/);
  assert.match(form, /data-relationship-lag-clear="R-1"/);
});

test("a stamped row pre-selects the stored override and its exact calendar version", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  const state = {
    ...lagLogicState("en", {
      lagCalendarOption: "SUCCESSOR_ACTIVITY_CALENDAR",
      lagCalendarId: "CAL-2",
      lagCalendarVersion: "v9",
    }),
    calendarCatalog: LAG_CATALOG,
  };
  renderMainWorkspace(container as unknown as HTMLElement, state);
  const form = lagFormMarkup(container.innerHTML);
  assert.match(form, /<option value="SUCCESSOR_ACTIVITY_CALENDAR" selected>Successor activity calendar<\/option>/);
  assert.match(form, /<option value="CAL-2" data-lag-calendar-version="v9" selected>/);
  assert.equal((form.match(/ selected>/g) ?? []).length, 2);
});

test("an unloaded calendar catalog offers no calendar versions rather than a blank list", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, lagLogicState());
  const form = lagFormMarkup(container.innerHTML);
  assert.doesNotMatch(form, /data-lag-calendar-version=/);
  // Four policies, the sentinel and the empty reference: nothing invented while
  // the catalog read is still pending.
  assert.equal((form.match(/<option value="/g) ?? []).length, 6);
  assert.match(form, /<option value="" selected>The calendars these activities already use<\/option>/);
});

test("the lag editor speaks Persian labels from the same vocabulary", () => {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, { ...lagLogicState("fa"), calendarCatalog: LAG_CATALOG });
  const form = lagFormMarkup(container.innerHTML);
  assert.match(form, /<option value="" selected>همان گزینهٔ کل پروژه<\/option>/);
  assert.match(form, /<option value="PROJECT_DEFAULT_CALENDAR">تقویم پیش‌فرض پروژه<\/option>/);
  assert.match(form, /<option value="24_HOUR_CALENDAR">تقویم ۲۴ ساعته \(مداوم\)<\/option>/);
});

test("saving the lag calendar dispatches the policy with its version-bound reference", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const saved: Array<{ relationshipId: string; draft: Record<string, string> }> = [];
  const cleared: string[] = [];
  renderMainWorkspace(
    container as unknown as HTMLElement,
    { ...lagLogicState(), calendarCatalog: LAG_CATALOG },
    {
      onRelationshipLagSave: (relationshipId, draft) => { saved.push({ relationshipId, draft: { ...draft } }); },
      onRelationshipLagClear: (relationshipId) => { cleared.push(relationshipId); },
    },
  );
  const form = {
    dataset: { relationshipLagForm: "R-1" },
    matches: (selector: string) => selector === "[data-relationship-lag-form]",
    querySelector: (selector: string) => selector === '[name="lag_calendar_option"]'
      ? { value: "SUCCESSOR_ACTIVITY_CALENDAR" }
      : { value: "CAL-2", selectedOptions: [{ dataset: { lagCalendarVersion: "v9" } }] },
  };
  let prevented = false;
  listeners.get("submit")?.({ target: form, preventDefault: () => { prevented = true; } } as unknown as Event);
  assert.equal(prevented, true);
  assert.deepEqual(saved, [{
    relationshipId: "R-1",
    draft: { option: "SUCCESSOR_ACTIVITY_CALENDAR", calendarId: "CAL-2", calendarVersion: "v9" },
  }]);
  assert.deepEqual(cleared, []);
});

test("a fixed policy dispatches no reference even while an option carries a version", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const saved: Array<Record<string, string>> = [];
  renderMainWorkspace(
    container as unknown as HTMLElement,
    { ...lagLogicState(), calendarCatalog: LAG_CATALOG },
    { onRelationshipLagSave: (_id, draft) => { saved.push({ ...draft }); } },
  );
  const form = {
    dataset: { relationshipLagForm: "R-1" },
    matches: (selector: string) => selector === "[data-relationship-lag-form]",
    querySelector: (selector: string) => selector === '[name="lag_calendar_option"]'
      // The reference select keeps its empty answer selected, yet its first option
      // still names a version; the draft must not read that leftover.
      ? { value: "24_HOUR_CALENDAR" }
      : { value: "", selectedOptions: [{ dataset: { lagCalendarVersion: "v9" } }] },
  };
  listeners.get("submit")?.({ target: form, preventDefault: () => {} } as unknown as Event);
  assert.deepEqual(saved, [{ option: "24_HOUR_CALENDAR", calendarId: "", calendarVersion: "" }]);
});

test("the follow-project answer clears the override instead of storing a fifth policy", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const saved: string[] = [];
  const cleared: string[] = [];
  renderMainWorkspace(
    container as unknown as HTMLElement,
    { ...lagLogicState(), calendarCatalog: LAG_CATALOG },
    {
      onRelationshipLagSave: (relationshipId) => { saved.push(relationshipId); },
      onRelationshipLagClear: (relationshipId) => { cleared.push(relationshipId); },
    },
  );
  const form = {
    dataset: { relationshipLagForm: "R-1" },
    matches: (selector: string) => selector === "[data-relationship-lag-form]",
    querySelector: (selector: string) => selector === '[name="lag_calendar_option"]'
      ? { value: "" }
      : { value: "CAL-2", selectedOptions: [{ dataset: { lagCalendarVersion: "v9" } }] },
  };
  listeners.get("submit")?.({ target: form, preventDefault: () => {} } as unknown as Event);
  assert.deepEqual(saved, []);
  assert.deepEqual(cleared, ["R-1"]);
});

test("the remove-override button clears the row it belongs to", () => {
  const listeners = new Map<string, (event: Event) => void>();
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
  };
  const cleared: string[] = [];
  renderMainWorkspace(
    container as unknown as HTMLElement,
    { ...lagLogicState(), calendarCatalog: LAG_CATALOG },
    { onRelationshipLagClear: (relationshipId) => { cleared.push(relationshipId); } },
  );
  const button = { dataset: { relationshipLagClear: "R-1" }, closest: () => button };
  listeners.get("click")?.({ target: button } as unknown as Event);
  assert.deepEqual(cleared, ["R-1"]);
});

// CB-69 - Help Ch.6 "Progress Spotlight" (engineering pages.txt:15039-15112) and the toolbar reference's
// own entry for it (:3155-3162): "Enables or disables the Progress Spotlight feature ... P6 Professional
// highlights the activities that fall between the previous and new data dates in the Gantt Chart." The band
// is derived by spotlightWindow() in workspace-model.ts; what the view owes is a curtain over exactly that
// window, a mark on exactly the rows inside it, a draggable new-data-date edge (:15110-15112), and silence
// when the switch is off.
// The patch is typed rather than open so a scale the model does not know about is a compile error here,
// not a silent fall through to the day step.
type SpotlightPatch = {
  ganttScale?: WorkspaceGanttScale;
  progressSpotlight?: boolean;
  spotlightSpan?: number;
};

function spotlightState(patch: SpotlightPatch = {}) {
  return {
    ...createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en"),
    activities: [
      {
        id: "A-1", wbsId: "W-1", code: "01", name: "Foundation",
        gantt: { start: "2026-05-04T00:00:00Z", finish: "2026-05-20T00:00:00Z", progressPercent: 25, critical: false },
      },
      {
        id: "A-2", wbsId: "W-1", code: "02", name: "Backfill",
        gantt: { start: "2026-07-06T00:00:00Z", finish: "2026-07-16T00:00:00Z", progressPercent: 0, critical: true },
      },
    ],
    ganttScale: "month" as WorkspaceGanttScale,
    ...patch,
  };
}

function spotlightPaint(state: unknown, options: Record<string, unknown> = {}): string {
  const container: RenderContainer = { innerHTML: "", querySelectorAll: () => [] };
  renderMainWorkspace(container as unknown as HTMLElement, state as never, {
    dataDate: "2026-05-10",
    ...options,
  } as never);
  return container.innerHTML;
}

test("CB-69 the switch paints Help's band and marks only the rows that fall inside it", () => {
  const off = spotlightPaint(spotlightState());
  assert.ok(
    !/cp-gantt-spotlight|data-gantt-spotlight|data-spotlight-resize/.test(off),
    "an unspotlighted chart carries no curtain, note, edge or row mark",
  );

  const on = spotlightPaint(spotlightState({ progressSpotlight: true }));
  assert.match(on, /data-gantt-spotlight="on"/, "the board states the band is on");
  assert.match(on, /data-gantt-spotlight-from="2026-05-10"/, "the band starts at the read data date (:15043)");
  assert.match(on, /data-gantt-spotlight-to="2026-06-10"/, "and one timescale increment later (:15107)");
  assert.match(on, /data-gantt-spotlight-increments="1"/);
  assert.match(on, /data-gantt-spotlight-band="visible"/, "the window is inside the printed axis");
  assert.match(on, /class="cp-gantt-spotlight"[\s\S]*?style="left:[0-9.]+%;width:[0-9.]+%"/, "the curtain is geometry, not a colour hint");
  assert.match(on, /class="cp-gantt-spotlight-label"[^>]*>Progress Spotlight</);
  // A-1 lies between the two dates, A-2 does not: "the activities that fall between" (:3161).
  assert.match(on, /data-gantt-spotlight-rows="1"/);
  assert.match(on, /class="cp-gantt-row[^"]* is-spotlight"[\s\S]{0,200}?data-gantt-activity-id="A-1"/, "the covered row is highlighted");
  assert.match(on, /data-gantt-activity-id="A-2"[^\n]{0,160}?data-gantt-spotlight="out"/, "the uncovered row is dimmed, not hidden");
  assert.match(on, /class="cp-gantt-row[^"]* is-spotlight-out"/);
  // Ch.6 attaches a consequence to the switch; the note states what CUBISITE actually does with it.
  const note = /class="cp-gantt-spotlight-note"[^>]*data-gantt-spotlight-count="1"[^>]*>([^<]*)</.exec(on);
  assert.ok(note, "the chart says how many rows the band took");
  assert.match(note[1] ?? "", /highlights 1 activity between 2026-05-10 and 2026-06-10/);
  assert.match(note[1] ?? "", /no automatic scheduling to switch off/, "Help's other clause is answered, not faked (:15056-15059)");
});

test("CB-69 the band walks with the timescale and the span, and stays off the paper", () => {
  // "To increase/decrease the area between the previous data date and the new date by one or more timescale
  // increments" (:15110-15112) - the unit is the displayed scale, so month and week widen differently.
  const wide = spotlightPaint(spotlightState({ progressSpotlight: true, spotlightSpan: 2 }));
  assert.match(wide, /data-gantt-spotlight-to="2026-07-10"/, "two month increments from May 10");
  assert.match(wide, /data-gantt-spotlight-rows="2"/, "and the second activity is inside it now");

  const week = spotlightPaint(spotlightState({ progressSpotlight: true, ganttScale: "week" }));
  assert.match(week, /data-gantt-spotlight-to="2026-05-17"/, "a week scale steps seven days, not a month");
  const day = spotlightPaint(spotlightState({ progressSpotlight: true, ganttScale: "day" }));
  assert.match(day, /data-gantt-spotlight-to="2026-05-11"/, "a day scale steps one day");

  // A span of zero never reaches the model, but a render must not invent a band from it either.
  assert.ok(
    !/cp-gantt-spotlight|data-gantt-spotlight|data-spotlight-resize/.test(
      spotlightPaint(spotlightState({ progressSpotlight: false, spotlightSpan: 9 })),
    ),
    "a widened span with the switch off paints nothing",
  );

  // The printed twin: Help makes Progress Spotlight a screen highlight in the Gantt Chart view
  // (:3155-3162, :15041-15042) and nothing in Ch.6 or Page Setup prints it, so the paper board is clean.
  const printed = spotlightPaint(spotlightState({ progressSpotlight: true }), {
    pageSetup: {
      ...DEFAULT_PAGE_SETUP,
      options: {
        ...DEFAULT_PAGE_SETUP.options,
        timescaleStart: { kind: "custom", date: "2026-05-01" },
        timescaleFinish: { kind: "custom", date: "2026-07-31" },
      },
    },
  });
  const printAt = printed.indexOf('class="cp-gantt-print-layer"');
  assert.ok(printAt > 0, "the timescale window still swaps in a second board");
  assert.ok(
    !/cp-gantt-spotlight|data-gantt-spotlight|data-spotlight-resize/.test(printed.slice(printAt)),
    "the paper board carries no curtain",
  );
  assert.match(printed.slice(0, printAt), /data-gantt-spotlight="on"/, "the screen board keeps it");
});

test("CB-69 dragging the curtain's edge widens the band in whole timescale increments", () => {
  const seen: number[] = [];
  const pointerdowns: Array<(event: Event) => void> = [];
  const windowListeners = new Map<string, Set<(event: Record<string, unknown>) => void>>();
  const previousWindow = Object.getOwnPropertyDescriptor(globalThis, "window");
  const board = {
    dataset: { ganttDays: "100.0000" } as Record<string, string>,
    querySelector: (selector: string) => (selector === ".cp-gantt-body" ? body : null),
    closest: (selector: string) => (selector === ".cp-gantt-board" ? board : null),
  };
  const body = { getBoundingClientRect: () => ({ width: 500 }) };
  const handle = {
    dataset: { spotlightResize: "east", spotlightSpan: "1", spotlightIncrementDays: "20" } as Record<string, string>,
    closest: (selector: string) =>
      selector === "[data-spotlight-resize]" ? handle : selector === ".cp-gantt-board" ? board : null,
  };
  let prevented = 0;
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: (selector: string) => (selector === "#cp-gantt .cp-gantt-board" ? board : null),
    addEventListener: (type: string, listener: (event: Event) => void) => {
      if (type === "pointerdown") pointerdowns.push(listener);
    },
  };
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: {
      addEventListener: (type: string, listener: (event: Record<string, unknown>) => void) => {
        const bucket = windowListeners.get(type) ?? new Set();
        bucket.add(listener);
        windowListeners.set(type, bucket);
      },
      removeEventListener: (type: string, listener: (event: Record<string, unknown>) => void) => {
        windowListeners.get(type)?.delete(listener);
      },
    },
  });
  const fire = (type: string, event: Record<string, unknown>): void => {
    for (const listener of windowListeners.get(type) ?? []) listener(event);
  };
  try {
    renderMainWorkspace(
      container as unknown as HTMLElement,
      spotlightState({ progressSpotlight: true }),
      {
        dataDate: "2026-05-10",
        onSpotlightSpanChange: (span: number) => { seen.push(span); },
      } as never,
    );
    const event = (extra: Record<string, unknown>): Record<string, unknown> => ({
      type: "pointerdown", target: handle, button: 0, pointerId: 7, clientX: 200,
      preventDefault: () => { prevented += 1; },
      ...extra,
    });
    for (const listener of pointerdowns) {
      try {
        listener(event({}) as unknown as Event);
      } catch {
        // the rails' own pointerdown handler is not this gesture's owner
      }
    }
    assert.ok(prevented > 0, "the accepted gesture prevents the browser default so the pane does not select text");
    assert.equal(board.dataset.ganttSpotlightDrag, "resize", "the board carries the drag marker CSS needs (:styles.css)");
    // 100 days over 500 px is 0.2 day/px, and one increment is 20 days, so 100 px is exactly one step.
    fire("pointermove", { pointerId: 7, clientX: 300 });
    fire("pointermove", { pointerId: 7, clientX: 400 });
    // A pointer from another device must not hijack the gesture.
    fire("pointermove", { pointerId: 8, clientX: 900 });
    fire("pointerup", { pointerId: 7, clientX: 400 });
    assert.deepEqual(seen, [2, 3, 3], "whole increments, committed live and once on release");
    assert.equal(board.dataset.ganttSpotlightDrag, undefined, "the marker is dropped with the gesture");
    assert.equal(windowListeners.get("pointermove")?.size, 0, "and the window listeners are removed, not leaked");

    // A press that never moves is Help's click on the line: it writes nothing.
    seen.length = 0;
    for (const listener of pointerdowns) {
      try {
        listener(event({}) as unknown as Event);
      } catch {
        // as above
      }
    }
    fire("pointermove", { pointerId: 7, clientX: 201 });
    fire("pointerup", { pointerId: 7, clientX: 201 });
    assert.deepEqual(seen, [], "sub-pixel jitter does not widen the band");
  } finally {
    if (previousWindow) Object.defineProperty(globalThis, "window", previousWindow);
    else Reflect.deleteProperty(globalThis, "window");
  }
});

test("CB-69 the curtain edge answers the keyboard as the slider it declares", () => {
  const seen: number[] = [];
  const listeners = new Map<string, Array<(event: Event) => void>>();
  const handle = {
    dataset: { spotlightResize: "east", spotlightSpan: "3" } as Record<string, string>,
    closest: (selector: string) => (selector === "[data-spotlight-resize]" ? handle : null),
  };
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    addEventListener: (type: string, listener: (event: Event) => void) => {
      const bucket = listeners.get(type) ?? [];
      bucket.push(listener);
      listeners.set(type, bucket);
    },
  };
  renderMainWorkspace(
    container as unknown as HTMLElement,
    spotlightState({ progressSpotlight: true }),
    { dataDate: "2026-05-10", onSpotlightSpanChange: (span: number) => { seen.push(span); } } as never,
  );
  const presses: string[] = [];
  const press = (key: string, shiftKey = false): void => {
    const before = seen.length;
    let prevented = false;
    // The workspace, the rails and the table each own a delegated keydown listener; the one that
    // carries the spotlight branch is found by firing them, not by guessing the registration order.
    for (const listener of listeners.get("keydown") ?? []) {
      try {
        listener({
          key, shiftKey, target: handle, preventDefault: () => { prevented = true; },
        } as unknown as Event);
      } catch {
        // a handler that needs a surface this fake does not mount is not this gesture's owner
      }
    }
    // The product rerenders the edge after every accepted step, so the slider the next press reads
    // carries the span the previous press committed. This fake mirrors that; it does not invent it.
    if (seen.length > before) handle.dataset.spotlightSpan = String(seen[seen.length - 1]);
    presses.push(`${key}${shiftKey ? "+shift" : ""}=${seen.length > before ? seen[before] : "none"}/${prevented ? "prevented" : "passed"}`);
  };
  press("ArrowRight");
  press("ArrowRight", true);
  press("ArrowLeft");
  press("ArrowLeft", true);
  press("ArrowLeft", true);
  press("Home");
  press("a");
  // The role="slider" the edge renders with is only honest if the arrows step it, clamp at 1, and
  // leave every other key to the row beneath. Help prints no shortcut for this row (:5751-5752), so
  // these keys are the control's own accessibility rather than a documented binding.
  assert.deepEqual(presses, [
    "ArrowRight=4/prevented",
    "ArrowRight+shift=9/prevented",
    "ArrowLeft=8/prevented",
    "ArrowLeft+shift=3/prevented",
    "ArrowLeft+shift=1/prevented",
    "Home=1/prevented",
    "a=none/passed",
  ]);
});

test("CB-69 the curtain edge is still focused after the rebuild its own step causes", () => {
  const seen: number[] = [];
  const listeners = new Map<string, Array<(event: Event) => void>>();
  const searches: string[] = [];
  const focusCalls: Array<{ node: string; options: unknown }> = [];
  const bandFrom = "2026-05-10";
  const board = {
    getAttribute: (name: string) => (name === "data-gantt-spotlight-from" ? bandFrom : null),
    dataset: { ganttSpotlightFrom: bandFrom } as Record<string, string>,
  };
  // Every accepted step rebuilds the board, so the edge the next press has to land on is a new node
  // carrying the same stamps. The fake hands out a fresh one per lookup and never the stale handle, so a
  // product that refocused the node the press started from would be caught here.
  let rebuilt = 0;
  let provideSurvivor = true;
  type FakeEdge = {
    dataset: Record<string, string>;
    getAttribute: (name: string) => string | null;
    focus: (options?: unknown) => void;
    closest: (selector: string) => unknown;
  };
  const makeEdge = (label: string): FakeEdge => {
    const node: FakeEdge = {
      dataset: { spotlightResize: "east", spotlightSpan: "3" },
      getAttribute: (name: string) => (name === "data-spotlight-resize" ? "east" : null),
      focus: (options?: unknown) => { focusCalls.push({ node: label, options }); },
      closest: (selector: string) => (
        selector === "[data-spotlight-resize]" ? node : selector === "[data-gantt-spotlight-from]" ? board : null
      ),
    };
    return node;
  };
  const edge = makeEdge("original");
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
    querySelector: (selector: string) => {
      // Only the spotlight lookup is modelled: the render path also asks for #cp-activity-grid thead and
      // #cp-gantt .cp-gantt-axis, and a fake that answers those is read as a laid-out real board.
      if (!selector.includes('[data-spotlight-resize="east"]')) return null;
      searches.push(selector);
      if (!provideSurvivor) return null;
      rebuilt += 1;
      return makeEdge(`rebuilt-${rebuilt}`);
    },
    addEventListener: (type: string, listener: (event: Event) => void) => {
      const bucket = listeners.get(type) ?? [];
      bucket.push(listener);
      listeners.set(type, bucket);
    },
  };
  const press = (key: string, shiftKey = false): void => {
    const before = seen.length;
    for (const listener of listeners.get("keydown") ?? []) {
      try {
        listener({ key, shiftKey, target: edge, preventDefault: () => {} } as unknown as Event);
      } catch {
        // a handler that needs a surface this fake does not mount is not this gesture's owner
      }
    }
    if (seen.length > before) edge.dataset.spotlightSpan = String(seen[seen.length - 1]);
  };
  // The record is registered by an ordinary render. A `document` present during the render would send
  // workspace-view down its real-DOM path (alignGanttRows reads getBoundingClientRect), which is not what
  // this leg is about; the fake exists only while the keys are pressed.
  renderMainWorkspace(
    container as unknown as HTMLElement,
    spotlightState({ progressSpotlight: true }),
    { dataDate: bandFrom, onSpotlightSpanChange: (span: number) => { seen.push(span); } } as never,
  );
  const previousDocument = Object.getOwnPropertyDescriptor(globalThis, "document");
  let activeElement: unknown = edge;
  Object.defineProperty(globalThis, "document", {
    configurable: true,
    value: {
      get activeElement() { return activeElement; },
      addEventListener: () => {},
      removeEventListener: () => {},
    },
  });
  try {
    press("ArrowRight");
    // The step committed, the board was searched by the band identity the renderer stamps on it, and the
    // node left focused is the survivor taken with preventScroll - not a scroll jump onto the chart.
    assert.deepEqual(seen, [4], "the arrow step reached the model");
    assert.deepEqual(searches, [`[data-gantt-spotlight-from="${bandFrom}"] [data-spotlight-resize="east"]`]);
    assert.deepEqual(focusCalls, [{ node: "rebuilt-1", options: { preventScroll: true } }]);
    // A press while the edge does not hold the focus - a pointer drag steps the same callback from
    // wherever the operator was - must not move the caret out from under them.
    searches.length = 0;
    focusCalls.length = 0;
    activeElement = makeEdge("someone-else");
    press("ArrowRight", true);
    assert.deepEqual(seen, [4, 9], "the wide step still committed");
    assert.deepEqual(focusCalls, [], "an unfocused edge stole the focus from another control");
    // And a board that disappeared between the step and the lookup is a no-op, not a throw.
    activeElement = edge;
    provideSurvivor = false;
    press("ArrowLeft");
    assert.deepEqual(seen, [4, 9, 8], "the narrow step committed with no survivor to focus");
    assert.deepEqual(focusCalls, [], "a missing survivor was focused anyway");
  } finally {
    if (previousDocument) Object.defineProperty(globalThis, "document", previousDocument);
    else Reflect.deleteProperty(globalThis, "document");
  }
});
