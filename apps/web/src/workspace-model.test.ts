import assert from "node:assert/strict";
import test from "node:test";

import {
  addFormulaColumn,
  applyAuthoritativeScheduleFacts,
  applyBaselineDateFacts,
  createWorkspaceState,
  isSpotlightedActivity,
  selectedActivityIdList,
  selectActivity,
  selectActivityRange,
  toggleActivitySelection,
  selectWbs,
  setCalendarMode,
  setGanttScale,
  setGanttPanDays,
  setGanttZoom,
  setGanttRelationshipsVisible,
  setProgressSpotlight,
  setProgressSpotlightSpan,
  spotlightWindow,
  setLocale,
  setActivityGroupBy,
  setActivityGroupLevels,
  setControlSummary,
  setSmartGuide,
  setFieldOperations,
  setFieldIssues,
  setChangeClaimRecords,
  setDocuments,
  setFieldAssurance,
  setSiteDailyLogs,
  withActivities,
  withRelationships,
  setP6Presentation,
  addP6Field,
  addP6Fields,
  removeP6Field,
  reorderP6Fields,
  updateP6FieldPresentation,
} from "./workspace-model.js";
import { GANTT_PAN_DAYS_LIMIT, GANTT_ZOOM_MAX, GANTT_ZOOM_MIN } from "./workspace-gantt.js";

const context = {
  tenant_id: "tenant-1",
  project_id: "project-1",
  revision: 4,
};

test("workspace model creates a bilingual Main Workspace state", () => {
  const state = createWorkspaceState(context, "fa", "jalali");

  assert.equal(state.direction, "rtl");
  assert.equal(state.calendarMode, "jalali");
  assert.equal(state.activeMenu, "schedule");
  assert.equal(state.visiblePanels.activity_grid, true);
  assert.equal(state.columns.find((column) => column.id === "duration")?.dataType, "duration");
  assert.equal(state.columns.find((column) => column.id === "activity_name")?.label, "نام فعالیت");
  assert.equal(state.columns.find((column) => column.id === "progress")?.label, "پیشرفت");
});

test("authoritative schedule facts update the grid and Gantt without client calculations", () => {
  let state = createWorkspaceState(context);
  state = withActivities(state, [
    {
      id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation",
      cells: { progress: 35, start: "2026-10-19", finish: "2026-10-20", duration: 2 },
    },
    { id: "A-2", wbsId: "W-1", code: "A-2", name: "Columns" },
  ]);

  const next = applyAuthoritativeScheduleFacts(state, {
    calculation_run_identity: "run-1",
    project_finish: "2026-10-23",
    activity_count: 2,
    activities: {
      "A-1": { start: "2026-10-21", finish: "2026-10-22", duration: 2 },
      "A-2": { start: "2026-10-22", finish: "2026-10-23", duration: 1 },
    },
  });

  assert.notEqual(next, state);
  assert.equal(next.activities[0].cells?.start, "2026-10-21");
  assert.equal(next.activities[0].cells?.finish, "2026-10-22");
  assert.equal(next.activities[0].cells?.duration, 2);
  assert.deepEqual(next.activities[0].gantt, {
    start: "2026-10-21",
    finish: "2026-10-22",
    progressPercent: 35,
    critical: false,
  });
  assert.equal(next.activities[1].gantt?.start, "2026-10-22");
  assert.equal(state.activities[0].cells?.start, "2026-10-19");
});

test("authoritative float path facts populate registry cells and ignore null", () => {
  const state = withActivities(createWorkspaceState(context), [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
  ]);
  const next = applyAuthoritativeScheduleFacts(state, {
    activities: {
      "A-1": {
        start: "2026-10-21",
        finish: "2026-10-22",
        float_path: 1,
        float_path_order: 2,
      },
    },
  });
  assert.equal(next.activities[0].cells?.["activity.float_path"], 1);
  assert.equal(next.activities[0].cells?.["activity.float_path_order"], 2);

  const withoutPaths = applyAuthoritativeScheduleFacts(state, {
    activities: {
      "A-1": {
        start: "2026-10-21",
        finish: "2026-10-22",
        float_path: null,
        float_path_order: null,
      },
    },
  });
  assert.equal(withoutPaths.activities[0].cells?.["activity.float_path"], undefined);
  assert.equal(withoutPaths.activities[0].cells?.["activity.float_path_order"], undefined);
});

test("authoritative schedule result rejects invalid date windows", () => {
  const state = withActivities(createWorkspaceState(context), [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
  ]);
  assert.throws(() => applyAuthoritativeScheduleFacts(state, {
    activities: { "A-1": { start: "2026-10-22", finish: "2026-10-21", duration: 2 } },
  }), /INVALID_AUTHORITATIVE_ACTIVITY_RESULT:A-1/);
});

test("WBS selection clears Activity selection", () => {
  let state = createWorkspaceState(context);
  state = withActivities(state, [
    { id: "A-1", wbsId: "W-1", code: "01", name: "Foundation" },
    { id: "A-2", wbsId: "W-2", code: "02", name: "Structure" },
  ]);
  state = selectActivity(state, "A-1");
  assert.equal(state.selectedActivityId, "A-1");

  state = selectWbs(state, "W-2");
  assert.equal(state.selectedWbsId, "W-2");
  assert.equal(state.selectedActivityId, null);
});

test("Ctrl-click toggles rows while keeping the primary selection", () => {
  let state = createWorkspaceState(context);
  state = withActivities(state, [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
    { id: "A-2", wbsId: "W-1", code: "A-2", name: "Walls" },
    { id: "A-3", wbsId: "W-1", code: "A-3", name: "Roof" },
  ]);
  state = selectActivity(state, "A-1");
  state = toggleActivitySelection(state, "A-3");
  assert.deepEqual(selectedActivityIdList(state), ["A-1", "A-3"]);
  assert.equal(state.selectedActivityId, "A-3", "the added row becomes primary");
  assert.equal(state.selectionAnchorId, "A-3");

  state = toggleActivitySelection(state, "A-2");
  assert.deepEqual(selectedActivityIdList(state), ["A-1", "A-3", "A-2"]);
  assert.equal(state.selectedActivityId, "A-2");

  state = toggleActivitySelection(state, "A-2");
  assert.deepEqual(selectedActivityIdList(state), ["A-1", "A-3"]);
  assert.equal(state.selectedActivityId, "A-3", "removing the primary keeps a selected primary");

  state = toggleActivitySelection(state, "A-1");
  state = toggleActivitySelection(state, "A-3");
  assert.deepEqual(selectedActivityIdList(state), []);
  assert.equal(state.selectedActivityId, null);
});

test("Shift-click selects the inclusive displayed range from the fixed anchor", () => {
  let state = createWorkspaceState(context);
  state = withActivities(state, [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
    { id: "A-2", wbsId: "W-1", code: "A-2", name: "Walls" },
    { id: "A-3", wbsId: "W-1", code: "A-3", name: "Roof" },
    { id: "A-4", wbsId: "W-1", code: "A-4", name: "Fitout" },
  ]);
  const order = ["A-1", "A-2", "A-3", "A-4"];
  state = selectActivity(state, "A-2");
  state = selectActivityRange(state, "A-4", order);
  assert.deepEqual(selectedActivityIdList(state), ["A-2", "A-3", "A-4"]);
  assert.equal(state.selectedActivityId, "A-4");
  assert.equal(state.selectionAnchorId, "A-2", "the anchor stays fixed");

  state = selectActivityRange(state, "A-1", order);
  assert.deepEqual(selectedActivityIdList(state), ["A-1", "A-2"]);
  assert.equal(state.selectedActivityId, "A-1");
  assert.equal(state.selectionAnchorId, "A-2");
});

test("reloading activities prunes selections that no longer exist", () => {
  let state = createWorkspaceState(context);
  state = withActivities(state, [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
    { id: "A-2", wbsId: "W-1", code: "A-2", name: "Walls" },
    { id: "A-3", wbsId: "W-1", code: "A-3", name: "Roof" },
  ]);
  state = selectActivity(state, "A-1");
  state = selectActivityRange(state, "A-3", ["A-1", "A-2", "A-3"]);
  state = withActivities(state, [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
    { id: "A-3", wbsId: "W-1", code: "A-3", name: "Roof" },
  ]);
  assert.deepEqual(selectedActivityIdList(state), ["A-1", "A-3"]);
  assert.equal(state.selectedActivityId, "A-3");

  state = withActivities(state, [
    { id: "A-2", wbsId: "W-1", code: "A-2", name: "Walls" },
  ]);
  assert.deepEqual(selectedActivityIdList(state), []);
  assert.equal(state.selectedActivityId, null);
});

test("activity selection rejects activities that are not loaded", () => {
  const state = createWorkspaceState(context);
  assert.throws(() => selectActivity(state, "missing"), /ACTIVITY_NOT_FOUND/);
});

test("locale and calendar switches preserve project context", () => {
  let state = createWorkspaceState(context);
  state = setLocale(state, "fa");
  state = setCalendarMode(state, "jalali");

  assert.equal(state.direction, "rtl");
  assert.equal(state.calendarMode, "jalali");
  assert.deepEqual(state.context, context);
});

test("locale switch relocalizes default grid columns", () => {
  let state = createWorkspaceState(context, "en");
  state = setLocale(state, "fa");

  assert.equal(state.columns.find((column) => column.id === "activity_name")?.label, "نام فعالیت");
  assert.equal(state.columns.find((column) => column.id === "progress")?.label, "پیشرفت");

  state = setLocale(state, "en");
  assert.equal(state.columns.find((column) => column.id === "activity_name")?.label, "Activity Name");
  assert.equal(state.columns.find((column) => column.id === "progress")?.label, "Progress");
});

test("P6 presentation preserves the authoritative field data types", () => {
  const state = createWorkspaceState(context);
  const registry = {
    registry_version: "p6-field-registry.v1" as const,
    reference_product: "Oracle Primavera P6 Professional" as const,
    reference_version: "25.12",
    status: "seeded_not_certified",
    fields: [
      { field_id: "f-string", subject_area: "activity", p6_field: "NAME", display_name: "Name", data_type: "string" as const, writable: true, computed: false, disposition: "supported" },
      { field_id: "f-datetime", subject_area: "activity", p6_field: "DT", display_name: "Date Time", data_type: "datetime" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "f-percentage", subject_area: "activity", p6_field: "PCT", display_name: "Percent", data_type: "percentage" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "f-cost", subject_area: "activity", p6_field: "COST", display_name: "Cost", data_type: "cost" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "f-enum", subject_area: "activity", p6_field: "TYPE", display_name: "Type", data_type: "enum" as const, writable: true, computed: false, disposition: "supported" },
      { field_id: "f-object-array", subject_area: "activity", p6_field: "REFS", display_name: "References", data_type: "object-id-array" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "f-spread", subject_area: "activity", p6_field: "SPREAD", display_name: "Spread", data_type: "spread" as const, writable: false, computed: false, disposition: "supported" },
    ],
  };
  const layout = {
    schema_version: "p6-layout.v1" as const,
    scope: "project" as const,
    view_id: "activity",
    revision: 1,
    columns: registry.fields.map((field, order) => ({
      field_id: field.field_id,
      visible: true,
      order,
      width: 120,
      alignment: "start" as const,
      pinned: false,
      frozen: false,
    })),
  };
  const next = setP6Presentation(state, registry, layout);
  assert.deepEqual(
    next.columns.map((column) => column.dataType),
    ["text", "datetime", "percentage", "cost", "enum", "object-id-array", "spread"],
  );
});

test("formula columns remain metadata and do not calculate client values", () => {
  const state = createWorkspaceState(context);
  const next = addFormulaColumn(state, {
    id: "variance",
    label: "Variance",
    dataType: "decimal",
    editable: false,
    formula: "[EV] - [PV]",
    width: 120,
    alignment: "end",
    pinned: false,
    frozen: false,
  });

  assert.equal(next.columns.at(-1)?.formula, "[EV] - [PV]");
  assert.equal(next.columns.at(-1)?.alignment, "end");
  assert.equal(next.columns.at(-1)?.pinned, false);
  assert.equal(next.columns.at(-1)?.frozen, false);
  assert.equal(next.columns.at(-1)?.dataType, "decimal");
});

test("duplicate activity ids are rejected", () => {
  const state = createWorkspaceState(context);
  assert.throws(
    () =>
      withActivities(state, [
        { id: "A-1", wbsId: "W-1", code: "01", name: "One" },
        { id: "A-1", wbsId: "W-1", code: "02", name: "Two" },
      ]),
    /INVALID_ACTIVITY_ROWS/,
  );
});


test("control summary can be attached without changing project context", () => {
  const state = createWorkspaceState(context);
  const summary = {
    resultId: "result-1",
    generatedAt: "2026-09-27T08:00:00Z",
    summaryKey: "control.summary",
    metrics: Object.freeze({ progress_percent: 63 }),
    findings: [],
    proposedActions: [],
  };
  const next = setControlSummary(state, summary);
  assert.equal(next.controlSummary?.resultId, "result-1");
  assert.deepEqual(next.context, context);
});


test("smart guide attaches without changing project identity", () => {
  const state = createWorkspaceState(context);
  const next = setSmartGuide(state, {
    contractVersion: "smart-guide.v1",
    module: "schedule",
    locale: "fa",
    resultId: "result-1",
    generatedAt: "2026-09-27T08:00:00Z",
    summaryKey: "control.summary",
    findings: [],
    proposedActions: [],
    sourceCount: 1,
    approvalRequiredCount: 0,
  });
  assert.equal(next.smartGuide?.module, "schedule");
  assert.equal(next.smartGuide?.locale, "fa");
  assert.deepEqual(next.context, context);
});

test("site daily logs attach to the same project workspace", () => {
  const state = createWorkspaceState(context);
  const log = {
    logId: "log-1",
    logDate: "2026-09-27",
    locationKey: "tower-a",
    status: "submitted" as const,
    entries: [],
    updatedAt: "2026-09-27T10:00:00Z",
  };
  const next = setSiteDailyLogs(state, [log]);
  assert.equal(next.siteDailyLogs[0]?.logId, "log-1");
  assert.deepEqual(next.context, context);
});


test("field operations attach to the workspace without changing project identity", () => {
  const state = createWorkspaceState(context);
  const next = setFieldOperations(
    state,
    [{
      timecardId: "tc-1",
      personId: "person-1",
      logDate: "2026-09-27",
      workplaceKey: "tower-a",
      attendanceStatus: "present",
      startAt: "2026-09-27T07:30:00Z",
      endAt: "2026-09-27T16:30:00Z",
    }],
    [{
      reportId: "eqr-1",
      equipmentId: "exc-01",
      reportDate: "2026-09-27",
      workplaceKey: "tower-a",
      status: "active",
      breakdownCauseKey: null,
      reportedBy: "user-1",
      meterHours: "120.50",
    }],
  );
  assert.equal(next.timecards[0]?.personId, "person-1");
  assert.equal(next.equipmentReports[0]?.equipmentId, "exc-01");
  assert.deepEqual(next.context, context);
});

test("field issues attach without changing project context", () => {
  const state = createWorkspaceState(context);
  const next = setFieldIssues(state, [{
    issueId: "issue-1",
    category: "safety",
    severity: "critical",
    status: "open",
    titleKey: "issue.title",
    detailKey: "issue.detail",
    reportedBy: "user-1",
    locationKey: "tower-a",
    activityIds: ["A-101"],
    evidenceCount: 1,
    updatedAt: "2026-09-27T10:00:00Z",
  }]);
  assert.equal(next.fieldIssues[0]?.issueId, "issue-1");
  assert.deepEqual(next.context, context);
});

test("field assurance attaches without changing project context", () => {
  const state = createWorkspaceState(context);
  const next = setFieldAssurance(state, {
    inspections: [{
      inspectionId: "insp-1",
      inspectionTypeKey: "rebar",
      subjectType: "activity",
      subjectId: "A-10",
      locationKey: "tower-a",
      inspectionDate: "2026-09-27",
      inspectorId: "user-1",
      status: "completed",
      result: "pass",
      checklist: [{
        itemId: "item-1",
        criterionKey: "cover",
        result: "pass",
        commentKey: null,
      }],
    }],
    qualityRecords: [{
      recordId: "qr-1",
      categoryKey: "concrete",
      severity: "high",
      status: "pending_verification",
      titleKey: "ncr.concrete",
      detailKey: null,
      reportedBy: "qc-1",
      locationKey: "tower-a",
      activityIds: ["A-10"],
      inspectionId: "insp-1",
      specificationReference: "SPEC-09",
      correctiveActionKey: "repair",
      dispositionKey: null,
      evidenceCount: 1,
    }],
    safetyObservations: [{
      observationId: "obs-1",
      categoryKey: "ppe",
      severity: "medium",
      status: "open",
      titleKey: "ppe.gap",
      observedBy: "safety-1",
      locationKey: "tower-a",
      activityIds: ["A-10"],
      immediateActionKey: null,
      rootCauseKey: null,
    }],
    punchItems: [{
      punchId: "p-1",
      categoryKey: "finish",
      priority: "medium",
      status: "open",
      titleKey: "door.hardware",
      reportedBy: "qc-1",
      locationKey: "tower-a",
      activityIds: ["A-10"],
      responsiblePartyId: "sub-1",
      dueDate: "2026-10-05",
      verificationBy: null,
      closeoutCodeKey: null,
    }],
  });
  assert.equal(next.qualityRecords[0]?.recordId, "qr-1");
  assert.equal(next.safetyObservations[0]?.observationId, "obs-1");
  assert.equal(next.punchItems[0]?.punchId, "p-1");
  assert.deepEqual(next.context, context);
});

test("change claim records attach without changing project context", () => {
  const state = createWorkspaceState(context);
  const next = setChangeClaimRecords(state, {
    changeNotices: [{
      noticeId: "N-1",
      noticeType: "variation",
      status: "under_review",
      titleKey: "notice.title",
      detailKey: null,
      submittedBy: "user-1",
      noticeDate: "2026-09-27",
      scheduleRefs: ["A-1"],
      costRefs: ["C-1"],
      dependencyRefs: [],
      approvalRequired: true,
      evidenceCount: 1,
    }],
    changeCases: [{
      changeId: "CH-1",
      changeType: "variation",
      status: "approved",
      titleKey: "change.title",
      detailKey: null,
      initiatedBy: "user-1",
      originatingNoticeId: "N-1",
      scheduleRefs: ["A-1"],
      costRefs: ["C-1"],
      dependencyRefs: [],
      impactLinkIds: ["IMP-1"],
      implementationActivityIds: ["A-2"],
      approvalRequired: true,
      approvedBy: "user-2",
      approvedAt: "2026-09-27T09:00:00Z",
      evidenceCount: 1,
    }],
    claims: [{
      claimId: "CL-1",
      claimType: "extension_of_time",
      status: "submitted",
      titleKey: "claim.title",
      detailKey: null,
      submittedBy: "user-1",
      originatingNoticeId: "N-1",
      changeId: "CH-1",
      scheduleRefs: ["A-1"],
      costRefs: ["C-1"],
      impactLinkIds: ["IMP-2"],
      entitlementReference: "ENT-1",
      quantumReference: "Q-1",
      decisionReference: null,
      approvalRequired: true,
      decidedBy: null,
      decidedAt: null,
      evidenceCount: 1,
    }],
    changeClaimImpacts: [{
      linkId: "IMP-1",
      recordType: "change",
      recordId: "CH-1",
      impactedDomain: "schedule",
      impactedEntityType: "activity",
      impactedEntityId: "A-1",
      impactType: "potential_delay",
      scheduleReference: "A-1",
      costReference: "C-1",
      requiresApplicationApproval: true,
      evidenceCount: 1,
    }],
  });
  assert.equal(next.changeNotices[0]?.noticeId, "N-1");
  assert.equal(next.changeCases[0]?.changeId, "CH-1");
  assert.equal(next.claims[0]?.claimId, "CL-1");
  assert.equal(next.changeClaimImpacts[0]?.linkId, "IMP-1");
  assert.deepEqual(next.context, context);
});

test("typed activity cells and Gantt data remain server-projected", () => {
  const state = createWorkspaceState(context);
  const next = withActivities(state, [
    {
      id: "A-1",
      wbsId: "W-1",
      code: "01",
      name: "Foundation",
      cells: {
        start: "2026-09-01T08:00:00Z",
        finish: "2026-09-05T17:00:00Z",
        duration: 4,
        progress: 35,
      },
      gantt: {
        start: "2026-09-01T08:00:00Z",
        finish: "2026-09-05T17:00:00Z",
        progressPercent: 35,
        critical: true,
      },
    },
  ]);

  assert.equal(next.activities[0]?.cells?.duration, 4);
  assert.equal(next.activities[0]?.gantt?.critical, true);
  assert.equal(next.activities[0]?.gantt?.progressPercent, 35);
});

test("invalid Gantt geometry is rejected at the workspace boundary", () => {
  const state = createWorkspaceState(context);
  assert.throws(
    () =>
      withActivities(state, [
        {
          id: "A-1",
          wbsId: "W-1",
          code: "01",
          name: "Foundation",
          gantt: {
            start: "2026-09-05",
            finish: "2026-09-01",
            progressPercent: 40,
            critical: false,
          },
        },
      ]),
    /INVALID_GANTT_DATA/,
  );
});


test("documents attach to the workspace without changing project context", () => {
  const state = createWorkspaceState(context);
  const next = setDocuments(state, [{
    documentId: "DOC-1",
    resourceType: "rfi",
    title: "RFI — foundation reinforcement",
    status: "submitted",
    revision: 4,
    contentHash: "sha256:" + "a".repeat(64),
    linkedEntityRefs: ["A-101"],
    hasStorageRef: true,
  }]);

  assert.equal(next.documents[0]?.documentId, "DOC-1");
  assert.equal(next.documents[0]?.resourceType, "rfi");
  assert.deepEqual(next.documents[0]?.linkedEntityRefs, ["A-101"]);
  assert.deepEqual(next.context, context);
});


test("P6 registry and persisted layout drive real workspace columns", () => {
  const registry = {
    registry_version: "p6-field-registry.v1" as const,
    reference_product: "Oracle Primavera P6 Professional" as const,
    reference_version: "26",
    status: "active",
    fields: [
      { field_id: "activity_code", subject_area: "activity", p6_field: "ActivityId", display_name: "Activity Code", data_type: "string" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "duration", subject_area: "activity", p6_field: "OriginalDuration", display_name: "Duration", data_type: "duration" as const, writable: false, computed: true, disposition: "supported" },
    ],
  };
  const layout = {
    schema_version: "p6-layout.v1" as const,
    scope: "project" as const,
    view_id: "activity-grid",
    revision: 1,
    columns: [
      { field_id: "activity_code", visible: true, order: 0, width: 140, alignment: "start" as const, pinned: false, frozen: false },
    ],
  };
  let state = createWorkspaceState(context);
  state = setP6Presentation(state, registry, layout);
  assert.deepEqual(state.columns.map((column) => column.id), ["activity_code"]);
  state = addP6Field(state, "duration");
  assert.deepEqual(state.columns.map((column) => column.id), ["activity_code", "duration"]);
  state = removeP6Field(state, "duration");
  assert.deepEqual(state.columns.map((column) => column.id), ["activity_code"]);
  assert.equal(state.p6FieldRegistry?.registry_version, "p6-field-registry.v1");
  assert.equal(state.columns[0]?.alignment, "start");
  assert.equal(state.columns[0]?.pinned, false);
  assert.equal(state.columns[0]?.frozen, false);
});

test("P6 field chooser adds every available field without duplicating columns", () => {
  const registry = {
    registry_version: "p6-field-registry.v1" as const,
    reference_product: "Oracle Primavera P6 Professional" as const,
    reference_version: "26",
    status: "active",
    fields: [
      { field_id: "activity_code", subject_area: "activity", p6_field: "ActivityId", display_name: "Activity Code", data_type: "string" as const, writable: false, computed: false, disposition: "supported" },
      { field_id: "duration", subject_area: "activity", p6_field: "OriginalDuration", display_name: "Duration", data_type: "duration" as const, writable: false, computed: true, disposition: "supported" },
      { field_id: "status", subject_area: "activity", p6_field: "Status", display_name: "Status", data_type: "string" as const, writable: false, computed: false, disposition: "supported" },
    ],
  };
  const layout = {
    schema_version: "p6-layout.v1" as const,
    scope: "project" as const,
    view_id: "activity-grid",
    revision: 1,
    columns: [
      { field_id: "activity_code", visible: true, order: 0, width: 140, alignment: "start" as const, pinned: false, frozen: false },
    ],
  };
  let state = setP6Presentation(createWorkspaceState(context), registry, layout);
  state = addP6Fields(state, ["duration", "status", "duration"]);
  assert.deepEqual(state.columns.map((column) => column.id), ["activity_code", "duration", "status"]);
  // Duplicate ids are collapsed, so two real additions advance the revision twice.
  assert.equal(state.p6Layout?.revision, 3);
  assert.throws(() => addP6Fields(state, ["duration"]), /FIELD_ALREADY_IN_LAYOUT/);
  assert.throws(() => addP6Fields(state, ["unknown"]), /P6_FIELD_NOT_FOUND/);
});

test("P6 registry projects persisted formula columns as computed metadata", () => {
  const registry = {
    registry_version: "p6-field-registry.v1" as const,
    reference_product: "Oracle Primavera P6 Professional" as const,
    reference_version: "26",
    status: "active",
    fields: [
      {
        field_id: "formula.double_progress",
        subject_area: "Activity",
        p6_field: "formula.double_progress",
        display_name: "Double Progress",
        data_type: "double" as const,
        writable: false,
        computed: true,
        disposition: "implemented",
        formula: "[activity.percent_complete] * 2",
      },
    ],
  };
  const layout = {
    schema_version: "p6-layout.v1" as const,
    scope: "project" as const,
    view_id: "activity",
    revision: 1,
    columns: [
      { field_id: "formula.double_progress", visible: true, order: 0, width: 140, alignment: "end" as const, pinned: false, frozen: false },
    ],
  };
  const state = setP6Presentation(createWorkspaceState(context), registry, layout);

  const column = state.columns[0];
  assert.equal(column.id, "formula.double_progress");
  assert.equal(column.label, "Double Progress");
  assert.equal(column.formula, "[activity.percent_complete] * 2");
  assert.equal(column.editable, false);
  assert.equal(column.dataType, "double");
});

test("P6 layout mutations remain authoritative for reorder and presentation", () => {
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
    revision: 3,
    columns: [
      { field_id: "code", visible: true, order: 0, width: 120, alignment: "start" as const, pinned: false, frozen: false },
      { field_id: "duration", visible: false, order: 1, width: 110, alignment: "end" as const, pinned: false, frozen: false },
    ],
  };
  let state = setP6Presentation(createWorkspaceState(context), registry, layout);
  assert.equal(state.columns.length, 1);
  state = reorderP6Fields(state, ["duration", "code"]);
  assert.equal(state.p6Layout?.columns[0]?.field_id, "duration");
  state = updateP6FieldPresentation(state, "code", { visible: false, width: 180 });
  assert.equal(state.p6Layout?.columns.find((column) => column.field_id === "code")?.width, 180);
  assert.equal(state.columns.length, 0);
});


test("P6 chooser can restore a hidden authoritative field", () => {
  const registry = { registry_version: "p6-field-registry.v1" as const, reference_product: "Oracle Primavera P6 Professional" as const, reference_version: "26", status: "active", fields: [{ field_id: "code", subject_area: "activity", p6_field: "ActivityId", display_name: "Code", data_type: "string" as const, writable: false, computed: false, disposition: "supported" }] };
  const layout = { schema_version: "p6-layout.v1" as const, scope: "project" as const, view_id: "activity-grid", revision: 1, columns: [{ field_id: "code", visible: false, order: 0, width: 120, alignment: "start" as const, pinned: false, frozen: false }] };
  let state = setP6Presentation(createWorkspaceState(context), registry, layout);
  assert.equal(state.columns.length, 0);
  state = addP6Field(state, "code");
  assert.equal(state.columns.length, 1);
  assert.equal(state.p6Layout?.columns[0]?.visible, true);
});

test("persisted relationships attach only when both endpoints are loaded activities", () => {
  let state = withActivities(createWorkspaceState(context), [
    { id: "A-1", wbsId: "W-1", code: "01", name: "Excavate", cells: {} },
    { id: "A-2", wbsId: "W-1", code: "02", name: "Concrete", cells: {} },
  ]);
  state = withRelationships(state, [{
    id: "R-1",
    predecessorId: "A-1",
    successorId: "A-2",
    type: "SS",
    lagValue: "1",
    lagUnit: "working-day",
    recordRevision: 1,
  }]);
  assert.equal(state.relationships.length, 1);
  assert.equal(state.relationships[0]?.type, "SS");
  assert.equal(Object.isFrozen(state.relationships[0]), true);

  assert.throws(() => withRelationships(state, [{
    id: "R-2",
    predecessorId: "A-404",
    successorId: "A-2",
    type: "FS",
    lagValue: "0",
    lagUnit: "working-day",
    recordRevision: 1,
  }]), /INVALID_WORKSPACE_RELATIONSHIPS/);
  assert.throws(() => withRelationships(state, [{
    id: "R-3",
    predecessorId: "A-1",
    successorId: "A-2",
    type: "XX" as never,
    lagValue: "0",
    lagUnit: "working-day",
    recordRevision: 1,
  }]), /INVALID_WORKSPACE_RELATIONSHIPS/);
  assert.throws(() => withRelationships(state, [{
    id: "R-4",
    predecessorId: "A-1",
    successorId: "A-2",
    type: "FS",
    lagValue: "one",
    lagUnit: "working-day",
    recordRevision: 1,
  }]), /INVALID_WORKSPACE_RELATIONSHIPS/);
});

test("Gantt scale is presentation state with validated day/week/month/quarter/year choices", () => {
  const state = createWorkspaceState(context, "en");
  assert.equal(state.ganttScale, "month");

  const weekly = setGanttScale(state, "week");
  assert.equal(weekly.ganttScale, "week");
  assert.equal(weekly.activities, state.activities);
  const quarterly = setGanttScale(weekly, "quarter");
  assert.equal(quarterly.ganttScale, "quarter");
  const yearly = setGanttScale(quarterly, "year");
  assert.equal(yearly.ganttScale, "year");
  assert.strictEqual(setGanttScale(yearly, "year"), yearly);
  assert.throws(() => setGanttScale(state, "financial-period" as never), /INVALID_GANTT_SCALE/);
});

test("Help's two timescale drags are clamped presentation numbers", () => {
  const state = createWorkspaceState(context, "en");
  assert.equal(state.ganttPanDays, 0);
  assert.equal(state.ganttZoom, 1);

  // Help's major-unit drag: the window moves, its length and the activities do not.
  const panned = setGanttPanDays(state, -40);
  assert.equal(panned.ganttPanDays, -40);
  assert.equal(panned.ganttZoom, 1);
  assert.equal(panned.activities, state.activities);
  assert.strictEqual(setGanttPanDays(panned, -40), panned);
  assert.strictEqual(setGanttPanDays(panned, -40.2).ganttPanDays, -40);
  assert.equal(setGanttPanDays(state, Number.NaN).ganttPanDays, 0);
  assert.equal(setGanttPanDays(state, -99_999).ganttPanDays, -GANTT_PAN_DAYS_LIMIT);
  assert.equal(setGanttPanDays(state, 99_999).ganttPanDays, GANTT_PAN_DAYS_LIMIT);

  // Help's minor-unit drag: the area grows or shrinks inside a drawing bound, and
  // it never reaches across into the scale the toolbar owns.
  const stretched = setGanttZoom(state, 3.7);
  assert.equal(stretched.ganttZoom, 3.7);
  assert.equal(stretched.ganttScale, state.ganttScale);
  assert.equal(stretched.ganttPanDays, state.ganttPanDays);
  assert.strictEqual(setGanttZoom(stretched, 3.7), stretched);
  assert.equal(setGanttZoom(state, 0.01).ganttZoom, GANTT_ZOOM_MIN);
  assert.equal(setGanttZoom(state, 500).ganttZoom, GANTT_ZOOM_MAX);
  assert.equal(setGanttZoom(state, Number.POSITIVE_INFINITY).ganttZoom, 1);
});

test("Gantt relationship visibility toggles presentation only and defaults on", () => {
  const state = createWorkspaceState(context, "en");
  assert.equal(state.showGanttRelationships, true);
  const hidden = setGanttRelationshipsVisible(state, false);
  assert.equal(hidden.showGanttRelationships, false);
  assert.equal(hidden.relationships, state.relationships);
  assert.strictEqual(setGanttRelationshipsVisible(hidden, false), hidden);
  assert.equal(setGanttRelationshipsVisible(hidden, true).showGanttRelationships, true);
});

test("grouping keeps an ordered plan and mirrors only the outer band", () => {
  const state = createWorkspaceState(context, "en");
  assert.deepEqual(state.activityGroupLevels, [{ fieldId: "wbs", direction: "asc" }]);
  assert.equal(state.activityGroupBy, "wbs");

  const twoLevels = setActivityGroupLevels(state, [
    { fieldId: "wbs", direction: "asc" },
    { fieldId: "activity_status", direction: "desc" },
  ]);
  assert.deepEqual(twoLevels.activityGroupLevels, [
    { fieldId: "wbs", direction: "asc" },
    { fieldId: "activity_status", direction: "desc" },
  ]);
  assert.equal(twoLevels.activityGroupBy, "wbs");
  assert.strictEqual(setActivityGroupLevels(twoLevels, twoLevels.activityGroupLevels), twoLevels);

  // Toggling WBS off is a flat table; toggling it on restores the outer band
  // without reviving a previously removed deeper level.
  const flat = setActivityGroupBy(twoLevels, "none");
  assert.deepEqual(flat.activityGroupLevels, []);
  assert.equal(flat.activityGroupBy, "none");
  const wbsOnly = setActivityGroupBy(flat, "wbs");
  assert.deepEqual(wbsOnly.activityGroupLevels, [{ fieldId: "wbs", direction: "asc" }]);

  const fieldFirst = setActivityGroupLevels(state, [
    { fieldId: "activity_type", direction: "asc" },
    { fieldId: "wbs", direction: "asc" },
  ]);
  assert.equal(fieldFirst.activityGroupBy, "none");
  assert.deepEqual(fieldFirst.activityGroupLevels.map((level) => level.fieldId), ["activity_type", "wbs"]);
});

test("a group plan is trimmed to three unique non-empty levels", () => {
  const state = createWorkspaceState(context, "en");
  const next = setActivityGroupLevels(state, [
    { fieldId: "wbs", direction: "asc" },
    { fieldId: "wbs", direction: "desc" },
    { fieldId: "activity_status", direction: "desc" },
    { fieldId: "activity_type", direction: "asc" },
    { fieldId: "total_float", direction: "asc" },
    { fieldId: "  ", direction: "asc" },
  ]);
  assert.deepEqual(next.activityGroupLevels, [
    { fieldId: "wbs", direction: "asc" },
    { fieldId: "activity_status", direction: "desc" },
    { fieldId: "activity_type", direction: "asc" },
  ]);
  assert.ok(Object.isFrozen(next.activityGroupLevels));
});

test("baseline windows become baseline cells only for the activities the baseline stores", () => {
  const state = withActivities(createWorkspaceState(context), [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
    { id: "A-2", wbsId: "W-1", code: "A-2", name: "Columns" },
  ]);
  const facts = {
    baselineId: "BL-1",
    name: "Approved baseline",
    activities: { "A-1": { start: "2026-09-01", finish: "2026-09-05" } },
  };
  const next = applyBaselineDateFacts(state, facts);
  assert.notEqual(next, state);
  assert.equal(next.activities[0].cells?.["activity.baseline_start"], "2026-09-01");
  assert.equal(next.activities[0].cells?.["activity.baseline_finish"], "2026-09-05");
  assert.equal(next.activities[1].cells?.["activity.baseline_start"], undefined);
  // The projected cells never touch the current schedule result.
  assert.equal(next.activities[0].cells?.start, undefined);
  assert.deepEqual(next.activities[0].gantt, state.activities[0].gantt);
  // Reapplying the same facts is a no-op, so a render cannot loop.
  assert.equal(applyBaselineDateFacts(next, facts), next);
});

test("a revision or baseline change replaces or clears the projected baseline cells", () => {
  let state = withActivities(createWorkspaceState(context), [
    { id: "A-1", wbsId: "W-1", code: "A-1", name: "Foundation" },
  ]);
  state = applyBaselineDateFacts(state, {
    baselineId: "BL-1",
    name: "Baseline 1",
    activities: { "A-1": { start: "2026-09-01", finish: "2026-09-05" } },
  });
  const moved = applyBaselineDateFacts(state, {
    baselineId: "BL-2",
    name: "Baseline 2",
    activities: { "A-1": { start: "2026-09-03", finish: "2026-09-08" } },
  });
  assert.equal(moved.activities[0].cells?.["activity.baseline_start"], "2026-09-03");
  const cleared = applyBaselineDateFacts(moved, {
    baselineId: "BL-2",
    name: "Baseline 2",
    activities: {},
  });
  assert.equal(cleared.activities[0].cells?.["activity.baseline_start"], undefined);
  assert.equal(cleared.activities[0].cells?.["activity.baseline_finish"], undefined);
  assert.throws(
    () => applyBaselineDateFacts(state, {
      baselineId: "BL-1",
      name: "Baseline 1",
      activities: { "A-1": { start: "2026-09-05", finish: "2026-09-01" } },
    }),
    /INVALID_BASELINE_DATE_FACT/,
  );
});

// CB-69 — Help Ch.6 "Progress Spotlight" (engineering pages.txt:15039-15059) and the Tools Toolbar row
// (:3155-3162). The band is derived from the stored data date plus the displayed timescale, so these legs
// are what keeps that derivation honest: the new data date is never a second field the product could
// forget to move.
function spotlightState() {
  return createWorkspaceState({ tenant_id: "tenant-1", project_id: "project-1", revision: 3 }, "en");
}

test("CB-69 spotlightWindow derives the new data date from the displayed timescale", () => {
  // "P6 Professional automatically uses the date interval you are showing for the timescale to select the
  // new data date. For example, if the minimum date interval ... is set to Day, the new data date will be
  // the next day." (:15046-15048)
  assert.deepEqual(spotlightWindow("2026-05-10", "day", 1), { from: "2026-05-10", to: "2026-05-11", increments: 1 });
  assert.deepEqual(spotlightWindow("2026-05-10", "week", 2), { from: "2026-05-10", to: "2026-05-24", increments: 2 });
  assert.deepEqual(spotlightWindow("2026-05-10", "month", 1), { from: "2026-05-10", to: "2026-06-10", increments: 1 });
  assert.deepEqual(spotlightWindow("2026-05-10", "quarter", 1), { from: "2026-05-10", to: "2026-08-10", increments: 1 });
  assert.deepEqual(spotlightWindow("2026-05-10", "year", 1), { from: "2026-05-10", to: "2027-05-10", increments: 1 });
  // The same span on a different timescale is a different period, and the band follows the data date too.
  assert.notDeepEqual(spotlightWindow("2026-05-10", "week", 1), spotlightWindow("2026-05-10", "month", 1));
  assert.equal(spotlightWindow("2026-06-10", "month", 1)?.from, "2026-06-10");
  // A time-of-day on the stored date does not shift the day the band starts on.
  assert.equal(spotlightWindow("2026-05-10T17:42:00Z", "month", 1)?.from, "2026-05-10");
});

test("CB-69 spotlightWindow walks calendar months instead of overflowing them", () => {
  // A Month increment has to land on the same day of the month it walks into. Date arithmetic alone turns
  // Jan 31 + 1 month into Mar 3; Help's band ends at the last day the target month actually has.
  assert.equal(spotlightWindow("2026-01-31", "month", 1)?.to, "2026-02-28");
  assert.equal(spotlightWindow("2024-01-31", "month", 1)?.to, "2024-02-29");
  assert.equal(spotlightWindow("2026-01-31", "month", 2)?.to, "2026-03-31");
  assert.equal(spotlightWindow("2026-11-30", "quarter", 1)?.to, "2027-02-28");
  assert.equal(spotlightWindow("2026-05-31", "year", 1)?.to, "2027-05-31");
});

test("CB-69 spotlightWindow refuses to invent a band it cannot anchor", () => {
  assert.equal(spotlightWindow(null, "month", 1), null);
  assert.equal(spotlightWindow(undefined, "month", 1), null);
  assert.equal(spotlightWindow("not-a-date", "month", 1), null);
  // 2026-02-29 does not exist; Date.parse rolls it into March, which would draw the curtain one day late.
  assert.equal(spotlightWindow("2026-02-29", "year", 1), null);
  // Help's default is one increment (:15107), and the span is a whole number, never zero or fractional.
  assert.equal(spotlightWindow("2026-05-10", "month", 0)?.increments, 1);
  assert.equal(spotlightWindow("2026-05-10", "month", Number.NaN)?.increments, 1);
  assert.equal(spotlightWindow("2026-05-10", "month", 2.4)?.increments, 2);
  assert.equal(spotlightWindow("2026-05-10", "month", 4000)?.increments, 3650);
});

test("CB-69 setProgressSpotlight is the two-way command Help prints", () => {
  const state = spotlightState();
  assert.equal(state.progressSpotlight, false);
  assert.equal(state.spotlightSpan, 1);
  const on = setProgressSpotlight(state, true);
  assert.equal(on.progressSpotlight, true);
  // "Enables or disables the Progress Spotlight feature" (:3156) - the same press closes the band.
  assert.equal(setProgressSpotlight(on, false).progressSpotlight, false);
  // Closing drops a widened span rather than remembering a drag forever.
  const widened = setProgressSpotlightSpan(on, 4);
  assert.equal(widened.spotlightSpan, 4);
  const closed = setProgressSpotlight(widened, false);
  assert.equal(closed.progressSpotlight, false);
  assert.equal(closed.spotlightSpan, 1);
  // No-op presses return the identical state, so a stale rail press cannot mark the workspace dirty.
  assert.equal(setProgressSpotlight(state, false), state);
  assert.equal(setProgressSpotlight(on, true), on);
  assert.throws(() => setProgressSpotlight(state, "yes" as unknown as boolean), /INVALID_PROGRESS_SPOTLIGHT_STATE/);
});

test("CB-69 setProgressSpotlightSpan is whole, clamped, and implies the band exists", () => {
  const state = spotlightState();
  // Dragging the edge is a gesture on a band, so it turns the feature on as it widens it.
  const widened = setProgressSpotlightSpan(state, 3);
  assert.equal(widened.progressSpotlight, true);
  assert.equal(widened.spotlightSpan, 3);
  assert.equal(setProgressSpotlightSpan(state, 0).spotlightSpan, 1);
  assert.equal(setProgressSpotlightSpan(state, -5).spotlightSpan, 1);
  assert.equal(setProgressSpotlightSpan(state, 9000).spotlightSpan, 3650);
  assert.equal(setProgressSpotlightSpan(widened, 3.4).spotlightSpan, 3);
  assert.equal(setProgressSpotlightSpan(widened, 3), widened);
  assert.throws(() => setProgressSpotlightSpan(state, Number.NaN), /INVALID_SPOTLIGHT_STEP/);
});

test("CB-69 isSpotlightedActivity counts the band on both ends", () => {
  const band = { from: "2026-05-10", to: "2026-05-16" };
  const row = (id: string, start: string, finish: string) => ({
    id,
    wbsId: "W-1",
    code: id,
    name: id,
    gantt: { start, finish, progressPercent: 0, critical: false },
  });
  const inside = (id: string, start: string, finish: string) => isSpotlightedActivity(band, row(id, start, finish));
  // "started, progressed, or finished between the previous data date and the new data date" (:15072-15073)
  assert.equal(inside("A-in", "2026-05-11", "2026-05-13"), true);
  assert.equal(inside("A-start", "2026-05-10", "2026-06-02"), true);
  assert.equal(inside("A-finish", "2026-04-01", "2026-05-16"), true);
  // An activity long enough to cover the whole band is inside it, and either boundary is inclusive.
  assert.equal(inside("A-cover", "2026-04-01", "2026-06-30"), true);
  assert.equal(inside("A-edge", "2026-05-16", "2026-05-20"), true);
  assert.equal(inside("A-before", "2026-04-01", "2026-05-09"), false);
  assert.equal(inside("A-after", "2026-05-17", "2026-05-30"), false);
  // A row the schedule projection has no dates for cannot be in a dated band, and no band means no marks.
  assert.equal(isSpotlightedActivity(band, { id: "A-x", wbsId: "W-1", code: "A-x", name: "A-x" }), false);
  assert.equal(isSpotlightedActivity(null, row("A-1", "2026-05-11", "2026-05-13")), false);
});
