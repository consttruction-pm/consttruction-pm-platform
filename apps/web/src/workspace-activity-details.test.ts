import assert from "node:assert/strict";
import test from "node:test";

import { createWorkspaceState, type WorkspaceActivityRow, type WorkspaceRelationshipRow } from "./workspace-model.js";
import {
  ACTIVITY_DETAILS_STORAGE_KEY,
  ACTIVITY_DETAILS_TABS,
  ACTIVITY_DETAILS_VISIBLE_TABS_STORAGE_KEY,
  ACTIVITY_DETAIL_COLUMNS_STORAGE_PREFIX,
  DETAIL_TAB_COLUMNS,
  activityDetailsContextCommands,
  isUnauthorizedDetailsCode,
  notebookFailureText,
  notebookRefusalPrivilege,
  parseActivityProgressHistory,
  parseUdfFormValue,
  readActivityDetailsVisibleTabs,
  readDetailColumnVisibility,
  renderActivityDetailsPanel,
  renderColumnChooserBody,
  writeDetailColumnVisibility,
} from "./workspace-activity-details.js";
import type { ActivityDetailsTabId } from "./workspace-activity-details.js";
import type { ActivityDetailsData, ActivityDetailsLoadState } from "./workspace-activity-details.js";
import type { ApiTransport } from "./client.js";
import type { DictionaryEntry } from "./workspace-administration.js";
import type { NotebookNoteRecord } from "./workspace-notebook.js";
import type { DocumentRecord } from "./workspace-documents.js";
import type { ExpenseRecord } from "./workspace-expenses.js";
import { DEFAULT_FORMATS, normalizeFormats, type DisplayFormats } from "./workspace-presentation.js";

const ACTIVITIES: WorkspaceActivityRow[] = [
  { id: "act-1", wbsId: "wbs-1", code: "A120", name: "Excavate foundation" },
  { id: "act-2", wbsId: "wbs-1", code: "A130", name: "Pour foundation" },
];

function render(selectedActivityId: string | null): string {
  return renderActivityDetailsPanel({
    locale: "en",
    activities: ACTIVITIES,
    selectedActivityId,
    relationships: [],
    projectName: "Shared Core",
    dataDate: "2026-10-07",
    calendarMode: "gregorian",
  });
}

test("activity details keeps the selected identity in the cp-detail-selected contract", () => {
  const html = render("act-2");
  assert.match(html, /<span class="cp-details-id cp-detail-selected">A130<\/span>/);
  assert.match(html, /data-details-prev="act-1"/);
  assert.match(html, /data-details-next=""/);
});

test("activity details renders an explicit placeholder when nothing is selected", () => {
  const html = render(null);
  assert.match(html, /cp-detail-selected">—<\/span>/);
  assert.match(html, /data-details-prev="" disabled/);
  assert.match(html, /data-details-next="" disabled/);
});

test("activity details renders the sixteen required Version 26 tabs in order plus the CUBI calendar tab", () => {
  const expected: ActivityDetailsTabId[] = [
    "general", "status", "resources", "predecessors", "successors", "relationships",
    "codes", "notebook", "steps", "wps-docs", "expenses", "issues", "risks",
    "summary", "udfs", "update-history",
  ];
  assert.deepEqual(ACTIVITY_DETAILS_TABS.slice(0, 16).map((tab) => tab.id), expected);
  assert.equal(ACTIVITY_DETAILS_TABS[16]?.id, "calendar");
  const html = render("act-1");
  const positions = expected.map((id) => html.indexOf(`data-detail-tab="${id}"`));
  assert.ok(positions.every((position) => position >= 0), "every required tab is rendered");
  assert.deepEqual([...positions].sort((a, b) => a - b), positions, "tabs keep the required order");
  assert.ok(html.indexOf('data-detail-tab="calendar"') > positions[positions.length - 1]);
});

test("Customize Activity Details dialog lists available and display tabs with the documented buttons", () => {
  const html = render("act-1");
  assert.match(html, /data-details-customize-open/);
  assert.match(html, /data-details-customize-dialog/);
  assert.match(html, /data-customize-list="available"/);
  assert.match(html, /data-customize-list="display"/);
  assert.match(html, /data-customize-add/);
  assert.match(html, /data-customize-remove/);
  assert.match(html, /data-customize-up/);
  assert.match(html, /data-customize-down/);
  assert.match(html, /data-customize-default/);
  assert.match(html, /data-details-customize-apply/);
  assert.match(html, /data-details-customize-ok/);
  assert.match(html, /data-details-customize-close/);
  assert.equal((html.match(/data-customize-tab=/g) ?? []).length, ACTIVITY_DETAILS_TABS.length);
});

test("visible tabs drive both the tab strip and the order", () => {
  const html = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "Shared Core", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["status", "general"],
  });
  assert.match(html, /data-detail-tab="status"/);
  assert.match(html, /data-detail-tab="general"/);
  assert.doesNotMatch(html, /data-detail-tab="risks"/);
  assert.ok(html.indexOf('data-detail-tab="status"') < html.indexOf('data-detail-tab="general"'));
  assert.match(html, /data-detail-panel="status"/);
});

test("stored tab display sets migrate earlier documents ids and reject unknown ids", () => {
  const store = new Map<string, string>([
    [ACTIVITY_DETAILS_VISIBLE_TABS_STORAGE_KEY, JSON.stringify(["general", "documents", "unknown", "general"])],
  ]);
  const storage = {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => { store.set(key, value); },
  } as unknown as Storage;
  assert.deepEqual(readActivityDetailsVisibleTabs(storage), ["general", "wps-docs"]);
  store.set(ACTIVITY_DETAILS_VISIBLE_TABS_STORAGE_KEY, "{not json");
  assert.equal(readActivityDetailsVisibleTabs(storage).length, ACTIVITY_DETAILS_TABS.length);
});

test("status At Complete is never replaced by the scheduled-duration grid fact", () => {
  // The active-tab reader falls back to general without storage; provide the
  // same storage contract a browser has so the Status tab renders.
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: { localStorage: { getItem: (key: string) => (key === ACTIVITY_DETAILS_STORAGE_KEY ? "status" : null) } },
  });
  try {
    const renderWith = (cells: Record<string, string | number>): string => renderActivityDetailsPanel({
      locale: "en",
      activities: [{ id: "act-1", wbsId: "wbs-1", code: "A100", name: "Kickoff", cells }],
      selectedActivityId: "act-1",
      relationships: [],
      projectName: "Shared Core",
      dataDate: "2026-10-07",
      calendarMode: "gregorian",
    });
    assert.match(
      renderWith({ at_complete_duration: 4, duration: 0 }),
      /At Complete<\/span><span class="cp-detail-value"[^>]*>4</,
    );
    assert.match(
      renderWith({ duration: 0, planned_duration: 1, remaining_duration: 0 }),
      /At Complete<\/span><span class="cp-detail-value is-empty"[^>]*>Not available</,
    );
  } finally {
    Reflect.deleteProperty(globalThis, "window");
  }
});

test("status renders the suspend/resume pair from served cells and never a stale date", () => {
  // Help Ch. 6, printed page 16 of 61: both dates live on the Status tab, and the same
  // page's Tip allows them as columns. The pane reads the read model, so the pair has to
  // render from the canonical ``activity.*`` cell ids and fall back to "Not available"
  // once the stored value is cleared -- an empty cell, never a date the server dropped.
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: { localStorage: { getItem: (key: string) => (key === ACTIVITY_DETAILS_STORAGE_KEY ? "status" : null) } },
  });
  try {
    const renderWith = (cells: Record<string, string | number>): string => renderActivityDetailsPanel({
      locale: "en",
      activities: [{ id: "act-1", wbsId: "wbs-1", code: "A100", name: "Kickoff", cells }],
      selectedActivityId: "act-1",
      relationships: [],
      projectName: "Shared Core",
      dataDate: "2026-10-07",
      calendarMode: "gregorian",
    });
    const rendered = renderWith({
      "activity.suspend_date": "2026-10-08",
      "activity.resume_date": "2026-10-14",
    });
    assert.match(rendered, /Suspend<\/span><span class="cp-detail-value"[^>]*>2026-10-08</);
    assert.match(rendered, /Resume<\/span><span class="cp-detail-value"[^>]*>2026-10-14</);
    const cleared = renderWith({});
    assert.match(cleared, /Suspend<\/span><span class="cp-detail-value is-empty"[^>]*>Not available</);
    assert.match(cleared, /Resume<\/span><span class="cp-detail-value is-empty"[^>]*>Not available</);
  } finally {
    Reflect.deleteProperty(globalThis, "window");
  }
});

test("status renders stored constraints and offers a typed write form only when authorized", () => {
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: { localStorage: { getItem: (key: string) => (key === ACTIVITY_DETAILS_STORAGE_KEY ? "status" : null) } },
  });
  const input = (canWrite: boolean): Parameters<typeof renderActivityDetailsPanel>[0] => ({
    locale: "en",
    activities: [{ id: "act-1", wbsId: "wbs-1", code: "A140", name: "Piling", cells: {} }],
    selectedActivityId: "act-1",
    relationships: [],
    projectName: "Shared Core",
    dataDate: "2026-10-07",
    calendarMode: "gregorian",
    canWrite,
    data: {
      constraints: {
        status: "loaded",
        errorCode: null,
        records: [
          { constraintId: "c-1", activityId: "act-1", constraintType: "START_NO_EARLIER_THAN", constraintDate: "2026-10-20", recordRevision: 1 },
          { constraintId: "c-2", activityId: "act-other", constraintType: "MANDATORY_FINISH", constraintDate: "2026-11-01", recordRevision: 1 },
        ],
      },
    },
  });
  try {
    const writable = renderActivityDetailsPanel(input(true));
    assert.match(writable, /data-constraint-row[\s\S]*data-constraint-id="c-1"/);
    assert.match(writable, /Start No Earlier Than/);
    assert.match(writable, /2026-10-20 · r1/);
    assert.match(writable, /data-constraint-delete="c-1"/);
    assert.doesNotMatch(writable, /data-constraint-id="c-2"/);
    assert.match(writable, /data-details-form="constraints"/);
    assert.match(writable, /<select[^>]*name="constraintType"/);
    assert.match(writable, /<input[^>]*name="constraintDate"[^>]*type="date"/);
    const readOnly = renderActivityDetailsPanel(input(false));
    assert.match(readOnly, /data-constraint-row/);
    assert.doesNotMatch(readOnly, /data-details-form="constraints"/);
    assert.doesNotMatch(readOnly, /data-constraint-delete/);
  } finally {
    Reflect.deleteProperty(globalThis, "window");
  }
});

test("WPS & Docs reads real linked project documents", () => {
  const state = createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 });
  const withDocs = {
    ...state,
    activeMenu: "schedule" as const,
    documents: [{
      documentId: "DOC-1", title: "Method statement", resourceType: "submittal" as const,
      status: "approved" as const, revision: 4, contentHash: "hash-1",
      hasStorageRef: true, linkedEntityRefs: ["act-1"],
    }],
  };
  const html = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", state: withDocs, visibleTabs: ["wps-docs"],
  });
  assert.match(html, /Method statement/);
  assert.match(html, /DOC-1/);
  assert.match(html, /hash-1/);
});

test("WPS & Docs offers the Help pp.318, 813 Details command for a selected document", () => {
  const render = (documents: readonly DocumentRecord[]): string => renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["wps-docs"],
    data: { documents: { status: "loaded", errorCode: null, records: documents } },
  });
  const html = render([{
    documentId: "DOC-9", resourceType: "submittal", title: "Inspection plan",
    status: "approved", storageRef: "object://doc-9", contentHash: "sha256:" + "c".repeat(64),
    linkedEntityRefs: ["act-1"], revision: 2, deliverable: true,
  }]);
  assert.match(html, /data-wps-doc-row data-wps-doc-index="0"/);
  assert.match(html, /data-wps-doc-details disabled/);
  assert.match(html, /data-wps-doc-detail="0"/);
  assert.match(html, /<summary>Inspection plan<\/summary>/);

  const empty = render([]);
  assert.match(empty, /data-wps-doc-details disabled/);
  assert.doesNotMatch(empty, /data-wps-doc-row/);
  assert.doesNotMatch(empty, /data-wps-doc-detail=/);
});

test("WPS & Docs prefers the live document register and filters by activity link", () => {
  const html = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["wps-docs"],
    data: {
      documents: {
        status: "loaded",
        errorCode: null,
        records: [
          { documentId: "DOC-LIVE", resourceType: "submittal", title: "Live method statement", status: "approved", storageRef: "local:v1/aa/bb/cc/" + "a".repeat(64) + ".pdf", contentHash: "sha256:" + "a".repeat(64), linkedEntityRefs: ["act-1"], revision: 3, deliverable: true },
          { documentId: "DOC-OTHER", resourceType: "drawing", title: "Unrelated drawing", status: "draft", storageRef: "object://other", contentHash: "sha256:" + "b".repeat(64), linkedEntityRefs: ["act-2"], revision: 1, deliverable: false },
        ],
      },
    },
  });
  assert.match(html, /Live method statement/);
  assert.match(html, /DOC-LIVE/);
  assert.doesNotMatch(html, /Unrelated drawing/);
});

test("WPS & Docs distinguishes a failed document read from an empty register", () => {
  const html = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["wps-docs"],
    data: { documents: { status: "error", errorCode: "DOCUMENT_PERMISSION_DENIED", records: [] } },
  });
  assert.match(html, /DOCUMENT_PERMISSION_DENIED/);
  assert.match(html, /could not return these records/);
});

test("Resources lists only the assignments stored for the selected activity", () => {
  const html = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["resources"],
    data: {
      assignments: {
        status: "loaded",
        errorCode: null,
        records: [
          { assignmentId: "AS-1", activityId: "act-1", resourceId: "RES-1", roleId: "civil", units: "24", actualUnits: "8", remainingUnits: "16", plannedCost: "1200", actualCost: null, remainingCost: null, unit: "h", currency: "USD", calendarId: null, calendarVersion: null, note: null, isDriving: null, unitsPerTime: null, unitsPerTimePeriod: null, hoursPerUnitsTimePeriod: null },
          { assignmentId: "AS-2", activityId: "act-2", resourceId: "RES-2", roleId: null, units: "8", actualUnits: null, remainingUnits: "8", plannedCost: null, actualCost: null, remainingCost: null, unit: "h", currency: "USD", calendarId: null, calendarVersion: null, note: null, isDriving: null, unitsPerTime: null, unitsPerTimePeriod: null, hoursPerUnitsTimePeriod: null },
        ],
      },
    },
  });
  assert.match(html, /RES-1/);
  assert.match(html, /civil/);
  // The Cost column carries the Currency tab's form, so the stored 1200 prints with
  // the thousands separator and two decimals the default preference defines.
  assert.match(html, /1,200\.00/);
  assert.doesNotMatch(html, /RES-2/);
  assert.match(html, /data-details-refresh="resources"/);
});

test("the Resources tab restates costs and rates in the preferred form", () => {
  const records = [
    { assignmentId: "AS-1", activityId: "act-1", resourceId: "RES-1", roleId: "civil", units: "24", actualUnits: "8", remainingUnits: "16", plannedCost: "1200", actualCost: null, remainingCost: null, unit: "h", currency: "USD", calendarId: null, calendarVersion: null, note: null, isDriving: null, unitsPerTime: "8", unitsPerTimePeriod: "day", hoursPerUnitsTimePeriod: "8" },
  ];
  const renderResources = (formats: DisplayFormats) => renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["resources"], formats,
    data: { assignments: { status: "loaded", errorCode: null, records } },
  });
  // Units/Time is one stored fact, so the preference chooses only its form: hours per
  // basis reads "8h/d", the percentage form resolves it against the record's own hours.
  assert.match(renderResources(DEFAULT_FORMATS), />8h\/d</);
  assert.match(renderResources(DEFAULT_FORMATS), />1,200\.00</);
  assert.match(renderResources(normalizeFormats({ unitsTime: "percent" })), />100%</);
  // A symbol belongs to the view currency the Currency tab names. With none chosen the
  // amount stays unlabelled instead of taking someone else's sign.
  assert.match(renderResources(normalizeFormats({ currency: "USD", showCurrencySymbol: true })), />\$ 1,200\.00</);
  assert.match(renderResources(normalizeFormats({ showCurrencyDecimals: false })), />1,200</);
});

test("write editors appear only for writable sessions and capture every stored field", () => {
  const base = {
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian" as const,
  };
  const readOnly = renderActivityDetailsPanel({ ...base, visibleTabs: ["resources"] });
  assert.doesNotMatch(readOnly, /data-details-form="resources"/);
  assert.match(readOnly, /Add Resource[\s\S]*disabled/);

  const resources = renderActivityDetailsPanel({ ...base, visibleTabs: ["resources"], canWrite: true });
  assert.match(resources, /data-details-form="resources"/);
  for (const name of ["resourceId", "roleId", "units", "plannedCost", "currency", "note"]) {
    assert.match(resources, new RegExp(`name="${name}"`));
  }
  assert.match(resources, /Add assignment/);

  const expenses = renderActivityDetailsPanel({ ...base, visibleTabs: ["expenses"], canWrite: true });
  assert.match(expenses, /data-details-form="expenses"/);
  assert.match(expenses, /name="category"/);
  assert.match(expenses, /<option value="material"/);

  const issues = renderActivityDetailsPanel({ ...base, visibleTabs: ["issues"], canWrite: true });
  assert.match(issues, /data-details-form="issues"/);
  for (const name of ["title", "issueType", "status", "priority", "owner", "dateIdentified"]) {
    assert.match(issues, new RegExp(`name="${name}"`));
  }
});

test("UDF tab shows stored values and edits only writable definitions for a writable session", () => {
  const base = {
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian" as const,
    visibleTabs: ["udfs"] as ActivityDetailsTabId[],
    data: {
      udfValues: {
        status: "loaded" as const,
        errorCode: null,
        records: [
          {
            udf_id: "activity.contract_status",
            subject_area: "Activity",
            display_name: "Contract Status",
            data_type: "enum" as const,
            writable: true,
            nullable: false,
            unit: null,
            allowed_values: ["draft", "signed"],
            value: "signed",
          },
          {
            udf_id: "activity.audit_ref",
            subject_area: "Activity",
            display_name: "Audit Reference",
            data_type: "string" as const,
            writable: false,
            nullable: true,
            unit: null,
            allowed_values: null,
            value: "AUD-7",
          },
        ],
      },
    },
  };

  const readOnly = renderActivityDetailsPanel(base);
  assert.doesNotMatch(readOnly, /data-details-form="udf-values"/);
  assert.match(readOnly, /Contract Status/);
  assert.match(readOnly, /signed/);
  assert.match(readOnly, /AUD-7/);

  const writable = renderActivityDetailsPanel({ ...base, canWrite: true });
  assert.match(writable, /data-details-form="udf-values"/);
  assert.match(writable, /name="udf:activity\.contract_status"/);
  assert.match(writable, /data-udf-value-input="activity\.contract_status"/);
  assert.match(writable, /<option value="signed" selected>signed<\/option>/);
  assert.doesNotMatch(writable, /data-udf-value-input="activity\.audit_ref"/);
  assert.match(writable, /Audit Reference[\s\S]*AUD-7/);
  assert.match(writable, /Save values/);
});

test("UDF datetime and duration definitions render typed controls", () => {
  const base = {
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian" as const,
    canWrite: true,
    visibleTabs: ["udfs"] as ActivityDetailsTabId[],
    data: {
      udfValues: {
        status: "loaded" as const,
        errorCode: null,
        records: [
          {
            udf_id: "activity.review_at", subject_area: "Activity", display_name: "Review At",
            data_type: "datetime" as const, writable: true, nullable: true, unit: null,
            allowed_values: null, value: "2026-11-12T10:30:00+00:00",
          },
          {
            udf_id: "activity.cure_time", subject_area: "Activity", display_name: "Cure Time",
            data_type: "duration" as const, writable: true, nullable: false, unit: "day",
            allowed_values: null, value: { value: "7", unit: "day" },
          },
        ],
      },
    },
  };
  const html = renderActivityDetailsPanel(base);
  assert.match(html, /<input type="datetime-local" name="udf:activity\.review_at"/);
  assert.match(html, /data-udf-duration-unit="activity\.cure_time"/);
  assert.match(html, /name="udf:activity\.cure_time\.unit"/);
  assert.match(html, /<option value="day" selected>day<\/option>/);
  assert.match(html, /value="7"/);
  assert.doesNotMatch(html, /placeholder="2026-11-12T00:00:00\+00:00"/);
});

test("UDF datetime and duration form values are converted to the typed wire shape", () => {
  const datetime = {
    udf_id: "activity.review_at", subject_area: "Activity", display_name: "Review At",
    data_type: "datetime" as const, writable: true, nullable: true, unit: null,
    allowed_values: null, value: null,
  };
  const form = new FormData();
  form.set("udf:activity.review_at", "2026-11-12T10:30");
  const parsed = parseUdfFormValue(form, datetime, null);
  assert.ok("value" in parsed);
  assert.equal(parsed.value, new Date("2026-11-12T10:30").toISOString());

  form.set("udf:activity.review_at", "2026-11-12 10:30");
  assert.deepEqual(parseUdfFormValue(form, datetime, null), { error: "INVALID_DATETIME_VALUE" });

  const duration = {
    udf_id: "activity.cure_time", subject_area: "Activity", display_name: "Cure Time",
    data_type: "duration" as const, writable: true, nullable: false, unit: "day",
    allowed_values: null, value: { value: "7", unit: "day" },
  };
  const durationForm = new FormData();
  durationForm.set("udf:activity.cure_time", "10");
  durationForm.set("udf:activity.cure_time.unit", "hour");
  assert.deepEqual(parseUdfFormValue(durationForm, duration, { value: "7", unit: "day" }), {
    value: { value: "10", unit: "hour" },
  });

  durationForm.set("udf:activity.cure_time", "ten");
  assert.deepEqual(parseUdfFormValue(durationForm, duration, { value: "7", unit: "day" }), {
    error: "INVALID_DURATION_VALUE",
  });

  durationForm.set("udf:activity.cure_time", "10");
  durationForm.set("udf:activity.cure_time.unit", "3");
  assert.deepEqual(parseUdfFormValue(durationForm, duration, { value: "7", unit: "day" }), {
    error: "INVALID_DURATION_UNIT",
  });
});

test("Steps render stored child records for the activity and omit completion columns", () => {
  const html = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["steps"],
    data: {
      steps: {
        status: "loaded",
        errorCode: null,
        records: [
          { stepId: "STEP-1", activityId: "act-1", sequence: 1, description: "Strip topsoil", weight: "25", startDate: null, finishDate: null, udfValues: { crew: "civil" } },
          { stepId: "STEP-2", activityId: "act-2", sequence: 1, description: "Other activity step", weight: null, startDate: null, finishDate: null, udfValues: {} },
        ],
      },
    },
  });
  assert.match(html, /Strip topsoil/);
  assert.match(html, /crew=civil/);
  assert.match(html, /data-details-refresh="steps"/);
  assert.doesNotMatch(html, /Other activity step/);
  assert.doesNotMatch(html, /Step % Complete/);
});

test("Issues are filtered by the stored activity reference and Update History renders revision events", () => {
  const base = {
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian" as const,
    data: {
      issues: {
        status: "loaded" as const, errorCode: null,
        records: [
          { issueId: "IS-1", title: "Late concrete", activityId: "act-1", issueType: "schedule", priority: "high", status: "open", owner: "planner", updatedAt: "2026-10-08", description: "", responsibleManager: null, dateIdentified: "2026-10-08", dueDate: null, wbsId: null, resourceId: null, trackingLayoutId: null, documentRefs: [], resolutionNote: null, recordRevision: 1, createdAt: "2026-10-08" },
          { issueId: "IS-2", title: "Other activity", activityId: "act-2", issueType: "cost", priority: "low", status: "closed", owner: "planner", updatedAt: "2026-10-09", description: "", responsibleManager: null, dateIdentified: "2026-10-09", dueDate: null, wbsId: null, resourceId: null, trackingLayoutId: null, documentRefs: [], resolutionNote: null, recordRevision: 1, createdAt: "2026-10-09" },
        ],
      },
      history: {
        status: "loaded" as const, errorCode: null,
        records: [
          { eventId: "EV-1", activityId: "act-1", recordedAt: "2026-10-08T10:00:00Z", actorUserId: "user-1", fromRecordRevision: 2, toRecordRevision: 3, changes: [{ field: "percent_complete", before: "40", after: "55" }], outOfSequence: true },
        ],
      },
    },
  };
  const issues = renderActivityDetailsPanel({ ...base, visibleTabs: ["issues"] });
  assert.match(issues, /IS-1/);
  assert.doesNotMatch(issues, /IS-2/);

  const history = renderActivityDetailsPanel({ ...base, visibleTabs: ["update-history"] });
  assert.match(history, /R2 → R3/);
  assert.match(history, /percent_complete: 40 → 55/);
  assert.match(history, /Out of sequence/);
});

test("detail tabs distinguish a pending read from a loaded but empty collection", () => {
  const pending = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["expenses"],
    data: { expenses: { status: "loading", records: [], errorCode: null } },
  });
  assert.match(pending, /Loading authoritative records/);
  assert.doesNotMatch(pending, /No expense records are stored/);

  const empty = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["expenses"],
    data: { expenses: { status: "loaded", records: [], errorCode: null } },
  });
  assert.match(empty, /No expense records are stored for this activity/);

  const failed = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["expenses"],
    data: { expenses: { status: "error", records: [], errorCode: "COST_READ_FAILED" } },
  });
  assert.match(failed, /COST_READ_FAILED/);
});

test("a denied read renders a localized unauthorized state, not a transport error", () => {
  const denied = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["expenses"],
    data: { expenses: { status: "unauthorized", records: [], errorCode: "AUTHORIZATION_DENIED" } },
  });
  assert.match(denied, /data-details-unauthorized/);
  assert.match(denied, /do not have permission to view these records/);
  assert.doesNotMatch(denied, /AUTHORIZATION_DENIED/);

  const deniedFa = renderActivityDetailsPanel({
    locale: "fa", activities: ACTIVITIES, selectedActivityId: "act-1",
    relationships: [], projectName: "project-1", dataDate: "2026-10-07",
    calendarMode: "gregorian", visibleTabs: ["expenses"],
    data: { expenses: { status: "unauthorized", records: [], errorCode: "AUTHORIZATION_DENIED" } },
  });
  assert.match(deniedFa, /اجازهٔ مشاهدهٔ این سوابق/);

  assert.equal(isUnauthorizedDetailsCode("AUTHORIZATION_DENIED"), true);
  assert.equal(isUnauthorizedDetailsCode("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"), true);
  assert.equal(isUnauthorizedDetailsCode("SESSION_EXPIRED"), true);
  assert.equal(isUnauthorizedDetailsCode("COST_READ_FAILED"), false);
  assert.equal(isUnauthorizedDetailsCode(null), false);
});

test("progress history parsing rejects malformed payloads instead of inventing events", () => {
  assert.throws(() => parseActivityProgressHistory({ events: "nope" }), /INVALID_ACTIVITY_PROGRESS_HISTORY/);
  assert.throws(() => parseActivityProgressHistory({ kind: "p6_activity_progress_history", events: [{ event_id: "EV-1" }] }), /INVALID_ACTIVITY_PROGRESS_HISTORY/);
  const parsed = parseActivityProgressHistory({
    kind: "p6_activity_progress_history",
    events: [{
      event_id: "EV-1", activity_id: "act-1", recorded_at: "2026-10-08T10:00:00Z",
      actor_user_id: "user-1", from_record_revision: 1, to_record_revision: 2,
      changes: [{ field: "status", before: "planned", after: "active" }],
      out_of_sequence: { is_out_of_sequence: false, findings: [] },
    }],
  });
  assert.equal(parsed[0]?.eventId, "EV-1");
  assert.equal(parsed[0]?.changes[0]?.field, "status");
  assert.equal(parsed[0]?.outOfSequence, false);
});

test("Projects window keeps the bottom pane scoped to Project Details", () => {
  const state = createWorkspaceState({
    tenant_id: "tenant-1", project_id: "project-1", revision: 7,
  });
  const projectState = {
    ...state,
    activeMenu: "project" as const,
    selectedWbsId: "wbs-1",
    wbsNodes: [{
      id: "wbs-1", parentKind: "project" as const, parentWbsId: null,
      localCode: "01", name: "Civil works", sequenceNumber: 1, recordRevision: 2,
    }],
  };
  const html = renderActivityDetailsPanel({
    locale: "en", activities: ACTIVITIES, selectedActivityId: null,
    relationships: [], projectName: "project-1", dataDate: "—",
    calendarMode: "gregorian", state: projectState,
  });
  assert.match(html, /Project Details/);
  assert.match(html, /data-detail-tab="defaults"/);
  assert.match(html, /data-detail-tab="settings"/);
  assert.match(html, /data-detail-tab="baselines"/);
  assert.match(html, /data-detail-tab="documents"/);
  assert.match(html, /data-detail-tab="history"/);
  assert.doesNotMatch(html, /WBS Details/);
});

function memoryStorage(): Storage {
  const values = new Map<string, string>();
  return {
    get length() { return values.size; },
    clear: () => values.clear(),
    getItem: (key: string) => values.get(key) ?? null,
    key: (index: number) => [...values.keys()][index] ?? null,
    removeItem: (key: string) => { values.delete(key); },
    setItem: (key: string, value: string) => { values.set(key, value); },
  };
}

test("Help pp.258/260, 215/216/218/251: each detail tab offers its own column chooser", () => {
  assert.deepEqual(
    activityDetailsContextCommands("steps").map((item) => item.command),
    ["customize-details", "customize-steps-columns"],
  );
  assert.deepEqual(
    activityDetailsContextCommands("predecessors").map((item) => item.command),
    ["customize-details", "customize-predecessor-columns"],
  );
  assert.deepEqual(
    activityDetailsContextCommands("successors").map((item) => item.command),
    ["customize-details", "customize-successor-columns"],
  );
  assert.deepEqual(
    activityDetailsContextCommands("expenses").map((item) => item.command),
    ["customize-details", "customize-expense-columns"],
  );
  assert.equal(activityDetailsContextCommands("steps")[1]?.label.en, "Customize Steps Columns…");
  assert.equal(activityDetailsContextCommands("expenses")[1]?.label.en, "Customize Expense Columns…");
  assert.deepEqual(
    activityDetailsContextCommands("general").map((item) => item.command),
    ["customize-details"],
    "tabs without a documented chooser keep only Customize Activity Details",
  );
  assert.deepEqual(
    activityDetailsContextCommands(null).map((item) => item.command),
    ["customize-details"],
    "right-clicking outside a tab cannot invent a column chooser",
  );
});

test("the column chooser lists every documented column and checks the visible ones", () => {
  const steps = renderColumnChooserBody("en", "steps", ["sequence", "name"]);
  for (const column of DETAIL_TAB_COLUMNS.steps) {
    assert.match(steps, new RegExp(`data-column-option="${column.id}"`), `${column.id} is offered`);
  }
  assert.match(steps, /data-column-option="sequence" checked/);
  assert.match(steps, /data-column-option="weight">/);

  const expenses = renderColumnChooserBody("en", "expenses", []);
  assert.equal((expenses.match(/data-column-option=/g) ?? []).length, DETAIL_TAB_COLUMNS.expenses.length);
  assert.doesNotMatch(expenses, /data-column-option="[^"]+" checked/);
  assert.match(expenses, /Customize Expense Columns…/);
});

test("stored column visibility keeps registry order and falls back to all columns", () => {
  const storage = memoryStorage();
  writeDetailColumnVisibility("predecessors", ["resource", "project"], storage);
  assert.deepEqual(readDetailColumnVisibility("predecessors", storage), ["project", "resource"]);

  storage.setItem(`${ACTIVITY_DETAIL_COLUMNS_STORAGE_PREFIX}successors`, JSON.stringify(["not-a-column"]));
  assert.deepEqual(
    readDetailColumnVisibility("successors", storage),
    DETAIL_TAB_COLUMNS.successors.map((column) => column.id),
    "an unknown-only selection cannot blank the table",
  );

  storage.setItem(`${ACTIVITY_DETAIL_COLUMNS_STORAGE_PREFIX}steps`, "not-json");
  assert.deepEqual(
    readDetailColumnVisibility("steps", storage),
    DETAIL_TAB_COLUMNS.steps.map((column) => column.id),
    "a corrupt entry falls back instead of hiding every column",
  );
});

const RELATIONSHIP_LINKS: WorkspaceRelationshipRow[] = [
  { id: "rel-1", predecessorId: "act-1", successorId: "act-2", type: "FS", lagValue: "2", lagUnit: "working-day", recordRevision: 4 },
  { id: "rel-2", predecessorId: "act-2", successorId: "act-1", type: "SS", lagValue: "-1", lagUnit: "working-day", recordRevision: 7 },
];

function renderRelationshipTab(canWrite: boolean, relationships = RELATIONSHIP_LINKS): string {
  // Only the active tab body is rendered into the markup; ask for Relationships
  // through the same storage contract the browser uses.
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: { localStorage: { getItem: (key: string) => (key === ACTIVITY_DETAILS_STORAGE_KEY ? "relationships" : null) } },
  });
  try {
    return renderActivityDetailsPanel({
      locale: "en",
      activities: ACTIVITIES,
      selectedActivityId: "act-1",
      relationships,
      projectName: "project-1",
      dataDate: "2026-10-07",
      calendarMode: "gregorian",
      canWrite,
    });
  } finally {
    Reflect.deleteProperty(globalThis, "window");
  }
}

test("the Details relationships row removes through the shell's relationship command", () => {
  const html = renderRelationshipTab(true);
  // Each row names the stored link and its revision: that is the contract the
  // shell delegation needs in order to ask first and to delete under
  // expected_revision, the same route the Gantt arrow menu already uses.
  assert.match(html, /data-relationship-delete="rel-1" data-relationship-revision="4"/);
  assert.match(html, /data-relationship-delete="rel-2" data-relationship-revision="7"/);
  assert.equal((html.match(/data-relationship-delete=/g) ?? []).length, 2, "one remove per loaded link");
  assert.match(html, /2 d/);
  assert.match(html, /-1 d/);
  // The pane no longer claims the command is unwired.
  assert.doesNotMatch(html, /not wired to the project service/);
  assert.match(html, /carries its own Remove/);
});

test("a read-only or empty relationships tab offers no removal", () => {
  const readOnly = renderRelationshipTab(false);
  assert.doesNotMatch(readOnly, /data-relationship-delete=/);
  assert.match(readOnly, /disabled title="This details pane is read-only/);
  const empty = renderRelationshipTab(true, []);
  assert.doesNotMatch(empty, /data-relationship-delete=/);
  assert.match(empty, /No relationship is loaded for this activity/);
  // A link without a usable stored revision cannot be deleted blindly.
  const stale = renderRelationshipTab(true, [
    { id: "rel-3", predecessorId: "act-1", successorId: "act-2", type: "FF", lagValue: "0", lagUnit: "working-day", recordRevision: 0 },
  ]);
  assert.doesNotMatch(stale, /data-relationship-delete="rel-3"/);
});


// PRO-004 — Suspend/Resume are Status-tab fields (Help v26, "Suspend or resume an activity's progress"
// printed p.16 of 61 and the Activity Details Status tab printed p.64 of 79: "Suspend: Enter the date
// on which the activity's progress stopped. Resume: Enter the date on which the suspended activity's
// progress resumed.").

const SUSPEND_LOADED = {
  status: "loaded" as const,
  errorCode: null,
  records: [
    {
      activityId: "act-1",
      recordRevision: 3,
      actualStart: "2026-11-02",
      actualFinish: null,
      activityType: "Task Dependent",
      suspendDate: "2026-11-06",
      resumeDate: "2026-11-09",
    },
  ],
};

function renderStatusTab(
  suspendResume: unknown,
  options: { canWrite?: boolean; locale?: string } = {},
): string {
  return renderActivityDetailsPanel({
    locale: options.locale ?? "en",
    activities: ACTIVITIES,
    selectedActivityId: "act-1",
    relationships: [],
    projectName: "Shared Core",
    dataDate: "2026-10-07",
    calendarMode: "gregorian",
    visibleTabs: ["status"],
    canWrite: options.canWrite,
    data: { suspendResume: suspendResume as never },
  });
}

test("the Status tab shows the stored interruption days and offers both fields for entry", () => {
  const html = renderStatusTab(SUSPEND_LOADED, { canWrite: true });
  assert.match(html, /data-details-form="suspend-resume"/);
  assert.match(html, /name="suspendDate" type="date" value="2026-11-06"/);
  assert.match(html, /name="resumeDate" type="date" value="2026-11-09"/);
  assert.match(html, /Save suspend \/ resume/);
  // Beginning-of-day placement is Help's own rule, stated next to the editors.
  assert.match(html, /at the beginning of the specified day/);
});

test("the Status tab keeps the interruption days read-only for a session that cannot write", () => {
  const html = renderStatusTab(SUSPEND_LOADED);
  assert.doesNotMatch(html, /data-details-form="suspend-resume"/);
  assert.match(html, /Suspend[\s\S]*2026-11-06[\s\S]*Resume[\s\S]*2026-11-09/);
});

test("the Status tab refuses to edit interruption days it has not read", () => {
  const unread = renderStatusTab({ status: "failed", errorCode: "PROJECT_UNAUTHORIZED", records: [] }, { canWrite: true });
  assert.doesNotMatch(unread, /data-details-form="suspend-resume"/);
  assert.match(unread, /The stored dates must be read before they can be edited/);
  const loading = renderStatusTab({ status: "loading", errorCode: null, records: [] }, { canWrite: true });
  assert.doesNotMatch(loading, /data-details-form="suspend-resume"/);
});

test("the Status tab names the broken entry rule in the session language", () => {
  const contradicted = {
    status: "loaded" as const,
    errorCode: null,
    records: [{ ...SUSPEND_LOADED.records[0], actualStart: "2026-11-08" }],
  };
  assert.match(
    renderStatusTab(contradicted, { canWrite: true }),
    /The suspend date must be later than the actual start date/,
  );
  assert.match(
    renderStatusTab(contradicted, { canWrite: true, locale: "fa" }),
    /تاریخ توقف باید بعد از تاریخ شروع واقعی باشد/,
  );
});

/** The Activity Details Expenses tab with one authoritative record already read. */
function expensesPanel(record: ExpenseRecord, locale = "en"): string {
  return renderActivityDetailsPanel({
    locale, activities: ACTIVITIES, selectedActivityId: "act-1", relationships: [],
    projectName: "project-1", dataDate: "2026-10-07", calendarMode: "gregorian",
    visibleTabs: ["expenses"],
    data: { expenses: { status: "loaded", records: [record], errorCode: null } },
  });
}

const DASH = "—";

function expenseRowCells(html: string): string[] {
  const body = html.match(/<tbody>([\s\S]*?)<\/tbody>/);
  assert.ok(body, "the loaded expense table renders a body");
  const row = body[1].match(/<tr>([\s\S]*?)<\/tr>/);
  assert.ok(row, "the loaded expense table renders a row");
  return [...row[1].matchAll(/<td>([\s\S]*?)<\/td>/g)].map((cell) => cell[1]);
}

test("Help's at-completion cost, vendor and auto-compute flag reach the Activity Details grid", () => {
  const record = (overrides: Partial<ExpenseRecord> = {}): ExpenseRecord => ({
    expenseId: "EXP-HELP", name: "Concrete", category: "material", activityId: "act-1",
    wbsId: "wbs-1", costAccountId: null, expenseDate: "2026-11-15", accrualType: "START",
    plannedCost: "1200.00", actualCost: "600.00", remainingCost: "400.00",
    atCompletionCost: "1000.00", vendor: "Pars Concrete", autoComputeActuals: true,
    currency: "USD", note: null, revision: 3,
    ...overrides,
  });
  // Columns stay in registry order, so each cell below answers one Help column.
  assert.deepEqual(expenseRowCells(expensesPanel(record())), [
    "Concrete", DASH, "material", "START", "1200.00", "600.00", "400.00",
    "1000.00", "Pars Concrete", "Yes",
  ]);
  // Control: the same row from a record that stores nothing keeps the dash.
  const blank = expenseRowCells(expensesPanel(record({
    atCompletionCost: null, vendor: null, autoComputeActuals: false,
  })));
  assert.deepEqual(blank.slice(7), [DASH, DASH, DASH]);
  assert.match(expensesPanel(record({}), "fa"), /<th>فروشنده<\/th>/);
});

/**
 * ADM-005b: the Notebook tab is a stored register, so these legs measure that the tab reads and
 * writes project rows (ch. 14 printed p. 67) and that the topic list stays the administrator's
 * marking (ch. 12 printed p. 50) rather than anything the client invents.
 */
const NOTEBOOK_TRANSPORT = { get: async () => ({ ok: true as const, data: null }) } as unknown as ApiTransport;

function notebookRecord(overrides: Partial<NotebookNoteRecord> = {}): NotebookNoteRecord {
  return {
    noteId: "note-1",
    entityKind: "activity",
    entityId: "act-1",
    topicCode: "SAFETY",
    body: "Crane inspection: http://intranet/inspection/2026",
    author: "preview-admin",
    createdAt: "2026-10-05T09:12:00Z",
    revision: 2,
    updatedAt: "2026-10-06T14:03:00Z",
    updatedBy: "preview-planner",
    ...overrides,
  };
}

function notebookTopic(entryId: string, attributes: Record<string, boolean>): DictionaryEntry {
  return {
    dictionaryCode: "notebook_topic",
    entryId,
    label: entryId.charAt(0) + entryId.slice(1).toLowerCase(),
    sequence: 0,
    isActive: true,
    parentEntryId: null,
    attributes,
    revision: 1,
    updatedAt: null,
    updatedBy: null,
  };
}

function notebookPanel(data: ActivityDetailsData, canWrite: boolean): string {
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: {
      localStorage: {
        getItem: (key: string) => (key === ACTIVITY_DETAILS_STORAGE_KEY ? "notebook" : null),
      },
    },
  });
  try {
    return renderActivityDetailsPanel({
      locale: "en",
      activities: [{ id: "act-1", wbsId: "wbs-1", code: "A120", name: "Excavate foundation", cells: {} }],
      selectedActivityId: "act-1",
      relationships: [],
      projectName: "Shared Core",
      dataDate: "2026-10-07",
      calendarMode: "gregorian",
      canWrite,
      transport: NOTEBOOK_TRANSPORT,
      state: createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }),
      data,
    });
  } finally {
    Reflect.deleteProperty(globalThis, "window");
  }
}

const NOTEBOOK_ROWS: NotebookNoteRecord[] = [
  notebookRecord(),
  notebookRecord({
    noteId: "note-2", topicCode: "FIELD", body: "Formwork sign-off pending.",
    author: "preview-planner", revision: 1, updatedAt: null, updatedBy: null,
  }),
];

/** What the tab is handed: `readDetailsData` stores the dictionary already cut to this view. */
const NOTEBOOK_TOPICS: DictionaryEntry[] = [notebookTopic("SAFETY", { activity: true, wbs: true })];

test("the notebook tab renders the stored rows in the two columns Help prints", () => {
  const html = notebookPanel(
    {
      notes: { status: "loaded", errorCode: null, records: NOTEBOOK_ROWS },
      notebookTopics: { status: "loaded", errorCode: null, records: NOTEBOOK_TOPICS },
    },
    false,
  );
  assert.match(html, /<th>Notebook Topic<\/th>/);
  assert.match(html, /<th>Description<\/th>/);
  assert.match(html, /data-notebook-row="note-1"/);
  assert.match(html, /Crane inspection: http:\/\/intranet\/inspection\/2026/);
  // The double-click gesture of printed p. 4 reaches a URL in a colleague's note; the read-only half
  // keeps its own marker, and never picks up the edit-mode one.
  assert.match(html, /<span data-website-text>/);
  assert.doesNotMatch(html, /data-website-field/);
  // The storage stamps the row carries, not a browser's memory of who typed it.
  assert.match(html, /preview-admin · 2026-10-05T09:12:00Z · r2 · edited/);
  assert.match(html, /preview-planner · 2026-10-05T09:12:00Z · r1/);
  assert.match(html, /Safety/);
  assert.doesNotMatch(html, /data-details-form="notebook/);
  assert.doesNotMatch(html, /data-notebook-delete/);
  // The tab no longer claims the entries are one browser's.
  assert.match(html, /The rows above are project records/);
  assert.doesNotMatch(html, /These notes are stored in this browser only/);
});

test("a writer gets the printed Add, Modify and Delete gestures on the stored row", () => {
  const html = notebookPanel(
    {
      notes: { status: "loaded", errorCode: null, records: NOTEBOOK_ROWS },
      notebookTopics: { status: "loaded", errorCode: null, records: NOTEBOOK_TOPICS },
    },
    true,
  );
  assert.match(html, /data-details-form="notebook-modify"/);
  assert.match(html, /<select name="topic:note-1"/);
  assert.match(html, /<input name="body:note-1" type="text" value="Crane inspection/);
  // Help's second sentence is about a field in edit mode, and `websiteTargetAt` only ever looks for
  // `data-website-field` there (24738-24739). Without this attribute the row is the one surface whose
  // typed URL has neither Launch nor Copy, which is what ADM-005c closes.
  assert.match(html, /<input name="body:note-1"[^>]*data-website-field[^>]*>/);
  assert.match(html, /data-notebook-delete="note-1" data-notebook-revision="2"/);
  assert.match(html, /data-details-form="notebook"/);
  assert.match(html, /<select[^>]*name="topicCode"/);
  assert.match(html, /<option value="SAFETY"/);
  assert.match(html, /data-details-refresh="notebook"/);
  // A topic whose row was never marked for this view is not offered by the Add list either:
  // "FIELD" is stored on note-2 but absent from the dictionary read, so only the row's own
  // select keeps it (below), and Add still offers what an administrator ticked.
  assert.match(html, /<option value="FIELD" selected>FIELD<\/option>/);
});

test("a row keeps its own topic when the dictionary no longer offers it", () => {
  const html = notebookPanel(
    {
      notes: { status: "loaded", errorCode: null, records: [notebookRecord({ topicCode: "RETIRED" })] },
      notebookTopics: { status: "loaded", errorCode: null, records: NOTEBOOK_TOPICS },
    },
    true,
  );
  assert.match(html, /<select name="topic:note-1"[\s\S]*?<option value="RETIRED" selected>RETIRED<\/option>/);
  // Add is still the marked list, so a new entry cannot be filed under a retired topic from here.
  const addSelect = /<select[^>]*name="topicCode"[^>]*>([\s\S]*?)<\/select>/.exec(html);
  assert.ok(addSelect, "the Add form still renders its topic select");
  assert.doesNotMatch(addSelect[1], /RETIRED/);
  assert.match(addSelect[1], /<option value="SAFETY">SAFETY<\/option>/);
});

test("with no topic ticked for activities Add has nothing to offer and names printed p. 50", () => {
  const html = notebookPanel(
    {
      notes: { status: "loaded", errorCode: null, records: NOTEBOOK_ROWS },
      // The dictionary has topics; none of them is marked for this view, which is what the
      // filter in readDetailsData (and filterNotebookTopics, tested beside it) turns into.
      notebookTopics: { status: "loaded", errorCode: null, records: [] },
    },
    true,
  );
  assert.doesNotMatch(html, /data-details-form="notebook" novalidate/);
  assert.match(html, /Admin &gt; Categories &gt; Notebook has no topic marked for the Activity view/);
  assert.match(html, /Printed p\. 50/);
  // Existing rows stay editable: the printed tab edits a stored entry, and the service re-asks the
  // matrix on every write.
  assert.match(html, /data-details-form="notebook-modify"/);
});

test("an unread or refused notebook never reads as an empty one", () => {
  const topics = { status: "idle", errorCode: null, records: [] } as ActivityDetailsLoadState<DictionaryEntry>;
  const loading = notebookPanel(
    { notes: { status: "loading", errorCode: null, records: [] }, notebookTopics: topics },
    true,
  );
  assert.match(loading, /data-details-loading/);
  assert.match(loading, /No entry is listed before the register answers\./);
  assert.doesNotMatch(loading, /No notebook entries are stored for this activity\./);
  const denied = notebookPanel(
    { notes: { status: "unauthorized", errorCode: "ADMIN_PERMISSION_DENIED", records: [] }, notebookTopics: topics },
    false,
  );
  assert.match(denied, /data-details-unauthorized/);
  assert.doesNotMatch(denied, /No notebook entries are stored for this activity\./);
  const empty = notebookPanel(
    { notes: { status: "loaded", errorCode: null, records: [] }, notebookTopics: topics },
    false,
  );
  assert.match(empty, /No notebook entries are stored for this activity\./);
});

// ADM-005d: one coarse grant, four printed sentences. The refusal says which option to tick.
test("the notebook write refusal names the security-profile option it costs", () => {
  const plain = notebookFailureText("en", "ADMIN_PERMISSION_DENIED");
  assert.equal(plain, "Your profile cannot write notebook entries on this project's records.");
  assert.equal(
    notebookFailureText(
      "en",
      "ADMIN_PERMISSION_DENIED",
      notebookRefusalPrivilege({ privilege: "project.add_edit_delete_eps_except_costs" }),
    ),
    "Your profile cannot write notebook entries on this project's records. The security-profile option " +
      "that covers it is project.add_edit_delete_eps_except_costs.",
  );
  const persian =
    notebookFailureText(
      "fa",
      "ADMIN_PERMISSION_DENIED",
      notebookRefusalPrivilege({ privilege: "project.add_edit_delete_wbs_except_costs" }),
    ) ?? "";
  assert.ok(
    persian.startsWith("نمای شما نمی‌تواند در رکوردهای این پروژه مدخل دفترچه بنویسد."),
    persian,
  );
  assert.ok(persian.includes("project.add_edit_delete_wbs_except_costs"), persian);
});

test("the option reaches the copy only from the gate that carries one", () => {
  assert.equal(notebookRefusalPrivilege(undefined), "");
  assert.equal(notebookRefusalPrivilege({}), "");
  assert.equal(notebookRefusalPrivilege({ privilege: 7 }), "");
  assert.equal(notebookRefusalPrivilege({ privilege: "   " }), "");
  assert.equal(notebookRefusalPrivilege(["privilege"]), "");
  assert.equal(notebookRefusalPrivilege("project.add_edit_delete_wbs_except_costs"), "");
  assert.equal(
    notebookRefusalPrivilege({ privilege: " project.add_edit_activities_except_relationships " }),
    "project.add_edit_activities_except_relationships",
  );
  // The attribution belongs to the privilege gate alone: a revision conflict that somehow arrives with
  // the field keeps the sentence the tab has always painted.
  assert.equal(
    notebookFailureText("en", "NOTEBOOK_NOTE_REVISION_CONFLICT", "project.add_edit_delete_wbs_except_costs"),
    "Someone else changed this notebook entry. Reload the tab before editing it again.",
  );
  // And a code the map does not hold still falls through verbatim, with or without an option.
  assert.equal(notebookFailureText("en", "NOTEBOOK_TOPIC_NOT_MARKED", "x"), "NOTEBOOK_TOPIC_NOT_MARKED");
});
