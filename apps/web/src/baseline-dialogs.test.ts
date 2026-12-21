import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  createBaselineAssignDialogState,
  createBaselineUpdateDialogState,
  createBaselineHistoryDialogState,
  handleBaselineAssignAction,
  handleBaselineUpdateAction,
  handleBaselineHistoryLoad,
  renderBaselineAssignDialog,
  renderBaselineUpdateDialog,
  renderBaselineHistoryDialog,
  BASELINE_ACTIVE_NOTE,
  BASELINE_PROJECT_SLOT_NOTE,
  createBaselineMaintainDialogState,
  deleteFailureCopy,
  handleBaselineMaintainAction,
  renderBaselineMaintainDialog,
} from "./baseline-dialogs.js";
import {
  assignBaselineRole,
  BASELINE_ASSIGNMENT_API_VERSION,
  BASELINE_CURRENT_PROJECT_VALUE,
  BASELINE_CURRENT_SOURCE_ROLES,
  baselineAssignInput,
  baselineAssignRefusal,
} from "./baseline-maintain.js";
import type { BaselineSummary, BaselineRoleHistory } from "./baseline-maintain.js";
import type { BaselineRecord } from "./workspace-cost.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 7 };

const SUMMARY: BaselineSummary = {
  kind: "p6_baseline_summary",
  scope: { tenantId: "t1", projectId: "project-1", projectRevision: 7 },
  roles: {
    PROJECT: null,
    PRIMARY: {
      role: "PRIMARY",
      sourceKind: "BASELINE",
      baselineId: "BL-1",
      name: "Primary baseline",
      baselineType: "PRIMARY",
      assignedAt: "2026-10-01T00:00:00Z",
      assignedBy: "user-1",
    },
    SECONDARY: null,
    TERTIARY: null,
  },
};

const BASELINES: BaselineRecord[] = [
  { baselineId: "BL-1", name: "Primary baseline", baselineType: "PRIMARY", sourceRevision: 6, createdAt: "2026-10-01T00:00:00Z" },
  { baselineId: "BL-2", name: "Secondary baseline", baselineType: "SECONDARY", sourceRevision: 6, createdAt: "2026-10-02T00:00:00Z" },
];

class FakeTransport implements ApiTransport {
  calls: Array<{ method: string; path: string; request?: unknown }> = [];
  responses: ApiResult<unknown>[] = [];
  async get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>> {
    this.calls.push({ method: "GET", path });
    return this.next<T>();
  }
  async post<I, O>(path: string, request: I, context: ProjectContext): Promise<ApiResult<O>> {
    this.calls.push({ method: "POST", path, request });
    return this.next<O>();
  }
  async delete<I, O>(path: string, request: I, context: ProjectContext): Promise<ApiResult<O>> {
    this.calls.push({ method: "DELETE", path, request });
    return this.next<O>();
  }
  private next<T>(): ApiResult<T> {
    const item = this.responses.shift();
    if (!item) throw new Error("TEST_RESPONSE_MISSING");
    return item as ApiResult<T>;
  }
}

test("assign dialog renders with role label and baseline options", () => {
  const state = { ...createBaselineAssignDialogState(), open: true, role: "PRIMARY" as const };
  const html = renderBaselineAssignDialog("en", state, SUMMARY, BASELINES);
  assert.match(html, /data-baseline-dialog="assign"/);
  assert.match(html, /Primary Baseline/);
  assert.match(html, /BL-1 — Primary baseline/);
  assert.match(html, /BL-2 — Secondary baseline/);
  assert.match(html, /This will replace the current Primary Baseline/);
});

test("assign dialog shows warning when replacing existing assignment", () => {
  const state = { ...createBaselineAssignDialogState(), open: true, role: "PRIMARY" as const };
  const html = renderBaselineAssignDialog("en", state, SUMMARY, BASELINES);
  assert.match(html, /cp-baseline-warning/);
  assert.match(html, /BL-1 — Primary baseline/);
});

test("assign dialog does not show warning for unassigned role", () => {
  const state = { ...createBaselineAssignDialogState(), open: true, role: "SECONDARY" as const };
  const html = renderBaselineAssignDialog("en", state, SUMMARY, BASELINES);
  assert.doesNotMatch(html, /cp-baseline-warning/);
});

test("assign action calls API with correct parameters", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      assignment: {
        baseline_id: "BL-2",
        name: "Secondary baseline",
        baseline_type: "SECONDARY",
        assigned_at: "2026-10-03T00:00:00Z",
        assigned_by: "user-1",
      },
    },
  });
  const state = { ...createBaselineAssignDialogState(), open: true, role: "SECONDARY" as const, selectedBaselineId: "BL-2" };
  const result = await handleBaselineAssignAction(transport, CONTEXT, state, SUMMARY, "assign", "BL-2");
  assert.equal(result.success, true);
  assert.equal(result.busy, false);
  assert.equal(transport.calls[0]?.method, "POST");
  assert.match(transport.calls[0]?.path ?? "", /\/p6\/baselines\/BL-2\/assign/);
  const request = transport.calls[0]?.request as Record<string, unknown>;
  assert.equal(request.role, "SECONDARY");
  assert.equal(request.replace, false);
});

test("assign action sets replace=true when role already assigned", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      assignment: {
        baseline_id: "BL-2",
        name: "Secondary baseline",
        baseline_type: "SECONDARY",
        assigned_at: "2026-10-03T00:00:00Z",
        assigned_by: "user-1",
      },
    },
  });
  const state = { ...createBaselineAssignDialogState(), open: true, role: "PRIMARY" as const, selectedBaselineId: "BL-2" };
  await handleBaselineAssignAction(transport, CONTEXT, state, SUMMARY, "assign", "BL-2");
  const request = transport.calls[0]?.request as Record<string, unknown>;
  assert.equal(request.replace, true);
});

test("assign action handles API error", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: false, error: { code: "BASELINE_NOT_FOUND", retryable: false, message_key: "error.baseline.notFound", available_actions: [] } });
  const state = { ...createBaselineAssignDialogState(), open: true, role: "SECONDARY" as const, selectedBaselineId: "BL-99" };
  const result = await handleBaselineAssignAction(transport, CONTEXT, state, SUMMARY, "assign", "BL-99");
  assert.equal(result.success, false);
  assert.equal(result.error, "BASELINE_NOT_FOUND");
});

test("update dialog renders select step", () => {
  const state = { ...createBaselineUpdateDialogState(), open: true, step: "select" as const };
  const html = renderBaselineUpdateDialog("en", state, BASELINES);
  assert.match(html, /data-baseline-dialog="update"/);
  assert.match(html, /Update Baseline/);
  assert.match(html, /Source baseline/);
  assert.match(html, /Target baseline/);
  assert.match(html, /Add new activities/);
  assert.match(html, /Remove missing activities/);
});

test("update dialog renders preview step with change counts", () => {
  const state = {
    ...createBaselineUpdateDialogState(),
    open: true,
    step: "preview" as const,
    preview: {
      kind: "p6_baseline_update_preview" as const,
      scope: { tenantId: "t1", projectId: "project-1", projectRevision: 7 },
      sourceBaselineId: "BL-1",
      targetBaselineId: "BL-2",
      addedActivityIds: ["A-1", "A-2"],
      updatedActivityIds: ["A-3"],
      removedActivityIds: [],
      unchangedActivityIds: ["A-4", "A-5", "A-6"],
    },
  };
  const html = renderBaselineUpdateDialog("en", state, BASELINES);
  assert.match(html, /Preview changes/);
  assert.match(html, /Added: 2 activities/);
  assert.match(html, /Updated: 1 activities/);
  assert.match(html, /Removed: 0 activities/);
  assert.match(html, /Unchanged: 3 activities/);
});

test("update dialog renders apply step with result", () => {
  const state = {
    ...createBaselineUpdateDialogState(),
    open: true,
    step: "apply" as const,
    result: {
      kind: "p6_baseline_update_apply" as const,
      scope: { tenantId: "t1", projectId: "project-1", projectRevision: 7 },
      sourceBaselineId: "BL-1",
      baseline: {
        baselineId: "BL-3",
        name: "Updated baseline",
        baselineType: "PRIMARY",
        sourceRevision: 7,
        createdAt: "2026-10-03T00:00:00Z",
      },
      addedActivityIds: ["A-1"],
      updatedActivityIds: ["A-2"],
      removedActivityIds: [],
      unchangedActivityIds: ["A-3"],
    },
  };
  const html = renderBaselineUpdateDialog("en", state, BASELINES);
  assert.match(html, /Baseline updated/);
  assert.match(html, /New baseline: BL-3 — Updated baseline/);
});

test("update preview action calls API and transitions to preview step", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_update_preview",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
      source_baseline_id: "BL-1",
      target_baseline_id: "BL-2",
      added_activity_ids: ["A-1"],
      updated_activity_ids: ["A-2"],
      removed_activity_ids: [],
      unchanged_activity_ids: ["A-3"],
    },
  });
  const state = {
    ...createBaselineUpdateDialogState(),
    open: true,
    sourceBaselineId: "BL-1",
    targetBaselineId: "BL-2",
  };
  const result = await handleBaselineUpdateAction(transport, CONTEXT, state, "preview");
  assert.equal(result.step, "preview");
  assert.ok(result.preview);
  assert.equal(result.preview?.addedActivityIds.length, 1);
});

test("update apply action calls API and transitions to apply step", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_update_apply",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
      source_baseline_id: "BL-1",
      baseline: {
        baseline_id: "BL-3",
        name: "Updated baseline",
        baseline_type: "PRIMARY",
        source_revision: 7,
        created_at: "2026-10-03T00:00:00Z",
      },
      added_activity_ids: ["A-1"],
      updated_activity_ids: [],
      removed_activity_ids: [],
      unchanged_activity_ids: ["A-2"],
    },
  });
  const state = {
    ...createBaselineUpdateDialogState(),
    open: true,
    step: "preview" as const,
    sourceBaselineId: "BL-1",
    targetBaselineId: "BL-2",
    preview: {
      kind: "p6_baseline_update_preview" as const,
      scope: { tenantId: "t1", projectId: "project-1", projectRevision: 7 },
      sourceBaselineId: "BL-1",
      targetBaselineId: "BL-2",
      addedActivityIds: ["A-1"],
      updatedActivityIds: [],
      removedActivityIds: [],
      unchangedActivityIds: ["A-2"],
    },
  };
  const result = await handleBaselineUpdateAction(transport, CONTEXT, state, "apply");
  assert.equal(result.step, "apply");
  assert.ok(result.result);
  assert.equal(result.result?.baseline.baselineId, "BL-3");
});

test("update back action returns to previous step", async () => {
  const transport = new FakeTransport();
  const state = {
    ...createBaselineUpdateDialogState(),
    open: true,
    step: "preview" as const,
    preview: {
      kind: "p6_baseline_update_preview" as const,
      scope: { tenantId: "t1", projectId: "project-1", projectRevision: 7 },
      sourceBaselineId: "BL-1",
      targetBaselineId: "BL-2",
      addedActivityIds: [],
      updatedActivityIds: [],
      removedActivityIds: [],
      unchangedActivityIds: [],
    },
  };
  const result = await handleBaselineUpdateAction(transport, CONTEXT, state, "back");
  assert.equal(result.step, "select");
  assert.equal(result.preview, null);
});

test("history dialog renders with role label", () => {
  const state = { ...createBaselineHistoryDialogState(), open: true, role: "PRIMARY" as const };
  const html = renderBaselineHistoryDialog("en", state);
  assert.match(html, /data-baseline-dialog="history"/);
  assert.match(html, /Primary Baseline History/);
});

test("history dialog shows loading state", () => {
  const state = { ...createBaselineHistoryDialogState(), open: true, role: "PRIMARY" as const, busy: true };
  const html = renderBaselineHistoryDialog("en", state);
  assert.match(html, /Loading history/);
});

test("history dialog shows empty state", () => {
  const history: BaselineRoleHistory = {
    kind: "p6_baseline_role_history",
    scope: { tenantId: "t1", projectId: "project-1", projectRevision: 7 },
    role: "PRIMARY",
    history: [],
  };
  const state = { ...createBaselineHistoryDialogState(), open: true, role: "PRIMARY" as const, history };
  const html = renderBaselineHistoryDialog("en", state);
  assert.match(html, /No assignment history for this role/);
});

test("history dialog renders history entries", () => {
  const history: BaselineRoleHistory = {
    kind: "p6_baseline_role_history",
    scope: { tenantId: "t1", projectId: "project-1", projectRevision: 7 },
    role: "PRIMARY",
    history: [
      {
        role: "PRIMARY",
        sourceKind: "BASELINE",
        baselineId: "BL-1",
        assignedAt: "2026-10-01T00:00:00Z",
        assignedBy: "user-1",
        previousBaselineId: null,
        previousSourceKind: null,
        action: "ASSIGN",
      },
      {
        role: "PRIMARY",
        sourceKind: "BASELINE",
        baselineId: "BL-2",
        assignedAt: "2026-10-02T00:00:00Z",
        assignedBy: "user-2",
        previousBaselineId: "BL-1",
        previousSourceKind: "BASELINE",
        action: "REASSIGN",
      },
    ],
  };
  const state = { ...createBaselineHistoryDialogState(), open: true, role: "PRIMARY" as const, history };
  const html = renderBaselineHistoryDialog("en", state);
  assert.match(html, /BL-1/);
  assert.match(html, /BL-2/);
  assert.match(html, /ASSIGN/);
  assert.match(html, /REASSIGN/);
  assert.match(html, /user-1/);
  assert.match(html, /user-2/);
});

test("history load action fetches and stores history", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_role_history",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
      role: "PRIMARY",
      history: [
        {
          role: "PRIMARY",
          baseline_id: "BL-1",
          assigned_at: "2026-10-01T00:00:00Z",
          assigned_by: "user-1",
          previous_baseline_id: null,
          action: "ASSIGN",
        },
      ],
    },
  });
  const state = createBaselineHistoryDialogState();
  const result = await handleBaselineHistoryLoad(transport, CONTEXT, state, "PRIMARY");
  assert.equal(result.open, true);
  assert.equal(result.role, "PRIMARY");
  assert.ok(result.history);
  assert.equal(result.history.history.length, 1);
  assert.equal(transport.calls[0]?.method, "GET");
  assert.match(transport.calls[0]?.path ?? "", /\/p6\/baselines\/roles\/PRIMARY\/history/);
});

test("history load handles API error", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: false, error: { code: "ROLE_NOT_FOUND", retryable: false, message_key: "error.role.notFound", available_actions: [] } });
  const state = createBaselineHistoryDialogState();
  const result = await handleBaselineHistoryLoad(transport, CONTEXT, state, "PRIMARY");
  assert.equal(result.error, "ROLE_NOT_FOUND");
  assert.equal(result.history, null);
});

/**
 * Ch. 11 printed p. 11 of 31 gives the Project Baseline field a second answer — "select the current
 * project" — and the register enforces both halves of it: only the PROJECT slot takes that answer
 * (`BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED`) and it carries no snapshot id
 * (`BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN`). The fixtures below are verbatim
 * `P6BaselineRoleAssignment.to_payload()`, which has no name, no baseline_type and no action column.
 */
const PROJECT_LIVE: BaselineSummary = {
  ...SUMMARY,
  roles: {
    ...SUMMARY.roles,
    PROJECT: {
      role: "PROJECT",
      sourceKind: "CURRENT_PROJECT",
      baselineId: null,
      name: null,
      baselineType: null,
      assignedAt: "2026-11-20T10:15:00Z",
      assignedBy: "user-2",
    },
  },
};

/** A stored slot whose baseline row left the dictionary: the summary still reports the assignment. */
const PROJECT_STALE: BaselineSummary = {
  ...SUMMARY,
  roles: {
    ...SUMMARY.roles,
    PROJECT: {
      role: "PROJECT",
      sourceKind: "BASELINE",
      baselineId: "BL-9",
      name: null,
      baselineType: null,
      assignedAt: "2026-11-01T08:00:00Z",
      assignedBy: "user-1",
    },
  },
};

test("the current project is offered on the Project Baseline slot and on no comparison role", () => {
  assert.deepEqual([...BASELINE_CURRENT_SOURCE_ROLES], ["PROJECT"]);
  const project = renderBaselineAssignDialog(
    "en",
    { ...createBaselineAssignDialogState(), open: true, role: "PROJECT" },
    SUMMARY,
    BASELINES
  );
  assert.match(project, /value="__current_project__"[^>]*>Current Project</);
  assert.match(project, /<span>Select baseline, or the current project<\/span>/);
  for (const role of ["PRIMARY", "SECONDARY", "TERTIARY"] as const) {
    const html = renderBaselineAssignDialog(
      "en",
      { ...createBaselineAssignDialogState(), open: true, role },
      SUMMARY,
      BASELINES
    );
    assert.equal(html.includes(BASELINE_CURRENT_PROJECT_VALUE), false);
    assert.match(html, /<span>Select baseline<\/span>/);
  }
  // The sentinel round-trips through the select's selected state like any snapshot id.
  const picked = renderBaselineAssignDialog(
    "en",
    { ...createBaselineAssignDialogState(), open: true, role: "PROJECT", selectedBaselineId: BASELINE_CURRENT_PROJECT_VALUE },
    SUMMARY,
    BASELINES
  );
  assert.match(picked, /value="__current_project__" selected>Current Project</);
  const fa = renderBaselineAssignDialog(
    "fa",
    { ...createBaselineAssignDialogState(), open: true, role: "PROJECT" },
    SUMMARY,
    BASELINES
  );
  assert.match(fa, /value="__current_project__"[^>]*>پروژهٔ فعلی</);
  assert.match(fa, /مبنا را انتخاب کنید، یا پروژهٔ فعلی را/);
});

test("the replace warning names the slot instead of printing the nulls the register sends", () => {
  const live = renderBaselineAssignDialog(
    "en",
    { ...createBaselineAssignDialogState(), open: true, role: "PROJECT", selectedBaselineId: "BL-1" },
    PROJECT_LIVE,
    BASELINES
  );
  assert.match(live, /This will replace the current Project Baseline: Current Project</);
  assert.equal(live.includes("null"), false);
  const stale = renderBaselineAssignDialog(
    "en",
    { ...createBaselineAssignDialogState(), open: true, role: "PROJECT", selectedBaselineId: "BL-1" },
    PROJECT_STALE,
    BASELINES
  );
  assert.match(stale, /This will replace the current Project Baseline: BL-9 — Baseline not in the dictionary</);
  const snapshot = renderBaselineAssignDialog(
    "en",
    { ...createBaselineAssignDialogState(), open: true, role: "PRIMARY", selectedBaselineId: "BL-2" },
    SUMMARY,
    BASELINES
  );
  assert.match(snapshot, /This will replace the current Primary Baseline: BL-1 — Primary baseline</);
  const faLive = renderBaselineAssignDialog(
    "fa",
    { ...createBaselineAssignDialogState(), open: true, role: "PROJECT", selectedBaselineId: "BL-1" },
    PROJECT_LIVE,
    BASELINES
  );
  assert.match(faLive, /این جایگزین مبنای پروژه فعلی خواهد شد: پروژهٔ فعلی</);
});

test("one select value becomes the input the route expects", () => {
  assert.deepEqual(baselineAssignInput("PROJECT", BASELINE_CURRENT_PROJECT_VALUE, 7, true), {
    role: "PROJECT",
    baselineId: null,
    expectedRevision: 7,
    replace: true,
    sourceKind: "CURRENT_PROJECT",
  });
  assert.deepEqual(baselineAssignInput("PROJECT", "BL-1", 7, false), {
    role: "PROJECT",
    baselineId: "BL-1",
    expectedRevision: 7,
    replace: false,
  });
  assert.equal(baselineAssignRefusal(baselineAssignInput("PROJECT", BASELINE_CURRENT_PROJECT_VALUE, 7, false)), null);
  assert.equal(baselineAssignRefusal({ role: "SECONDARY", baselineId: null, expectedRevision: 7, replace: false, sourceKind: "CURRENT_PROJECT" }), "BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED");
  assert.equal(baselineAssignRefusal({ role: "PROJECT", baselineId: "BL-1", expectedRevision: 7, replace: false, sourceKind: "CURRENT_PROJECT" }), "BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN");
  assert.equal(baselineAssignRefusal({ role: "PRIMARY", baselineId: "   ", expectedRevision: 7, replace: false }), "INVALID_BASELINE_ID");
});

test("the live-project choice posts to the role-addressed route with no snapshot", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      // `to_payload()` verbatim: the stored row, with neither a name nor a baseline_type key.
      assignment: {
        role: "PROJECT",
        source_kind: "CURRENT_PROJECT",
        baseline_id: null,
        assigned_at: "2026-11-20T10:15:00Z",
        assigned_by: "user-2",
        previous_baseline_id: "BL-1",
        previous_source_kind: "BASELINE",
      },
    },
  });
  const state = { ...createBaselineAssignDialogState(), open: true, role: "PROJECT" as const, selectedBaselineId: BASELINE_CURRENT_PROJECT_VALUE };
  const result = await handleBaselineAssignAction(transport, CONTEXT, state, SUMMARY, "assign", BASELINE_CURRENT_PROJECT_VALUE);
  assert.equal(result.success, true);
  assert.equal(result.busy, false);
  assert.equal(transport.calls.length, 1);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/p6/baselines/roles/PROJECT/assign");
  assert.deepEqual(transport.calls[0]?.request, {
    contract_version: BASELINE_ASSIGNMENT_API_VERSION,
    source_kind: "CURRENT_PROJECT",
    expected_revision: 7,
    replace: false,
  });
});

test("the boundary refuses an impossible assign before it reaches the network", async () => {
  const transport = new FakeTransport();
  const state = { ...createBaselineAssignDialogState(), open: true, role: "SECONDARY" as const, selectedBaselineId: BASELINE_CURRENT_PROJECT_VALUE };
  const result = await handleBaselineAssignAction(transport, CONTEXT, state, SUMMARY, "assign", BASELINE_CURRENT_PROJECT_VALUE);
  assert.equal(result.success, false);
  assert.equal(result.error, "BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED");
  assert.equal(transport.calls.length, 0);

  const blank = await assignBaselineRole(transport, CONTEXT, { role: "PRIMARY", baselineId: "", expectedRevision: 7, replace: false });
  assert.equal(blank.ok, false);
  assert.equal(transport.calls.length, 0);

  const both = await assignBaselineRole(transport, CONTEXT, {
    role: "PROJECT",
    baselineId: "BL-1",
    expectedRevision: 7,
    replace: true,
    sourceKind: "CURRENT_PROJECT",
  });
  assert.equal(both.ok, false);
  assert.equal(transport.calls.length, 0);
});

test("history rows read the register's own columns, including a slot with no verb and no id", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_role_history",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
      role: "PROJECT",
      history: [
        {
          role: "PROJECT",
          source_kind: "CURRENT_PROJECT",
          baseline_id: null,
          assigned_at: "2026-11-20T10:15:00Z",
          assigned_by: "user-2",
          previous_baseline_id: "BL-1",
          previous_source_kind: "BASELINE",
        },
        {
          role: "PROJECT",
          source_kind: "BASELINE",
          baseline_id: "BL-1",
          assigned_at: "2026-10-01T00:00:00Z",
          assigned_by: "user-1",
          previous_baseline_id: null,
          previous_source_kind: null,
        },
      ],
    },
  });
  const result = await handleBaselineHistoryLoad(transport, CONTEXT, createBaselineHistoryDialogState(), "PROJECT");
  assert.equal(result.history?.history.length, 2);
  assert.deepEqual(result.history?.history[0], {
    role: "PROJECT",
    sourceKind: "CURRENT_PROJECT",
    baselineId: null,
    assignedAt: "2026-11-20T10:15:00Z",
    assignedBy: "user-2",
    previousBaselineId: "BL-1",
    previousSourceKind: "BASELINE",
    action: null,
  });
  assert.equal(result.history?.history[1].action, null);

  const history = result.history!;
  const html = renderBaselineHistoryDialog(
    "en",
    { ...createBaselineHistoryDialogState(), open: true, role: "PROJECT", history }
  );
  assert.match(html, /<td>Current Project<\/td>/);
  assert.match(html, /<td>Reassigned<\/td>/);
  assert.match(html, /<td>Assigned<\/td>/);
  assert.match(html, /<td>BL-1<\/td>/);
  assert.equal(html.includes("null"), false);

  const fa = renderBaselineHistoryDialog(
    "fa",
    { ...createBaselineHistoryDialogState(), open: true, role: "PROJECT", history }
  );
  assert.match(fa, /<td>پروژهٔ فعلی<\/td>/);
  assert.match(fa, /<td>جایگزینی مبنا<\/td>/);
  assert.match(fa, /<td>انتساب<\/td>/);
});

/* BASE-001 — the Maintain Baselines dialog: Help's "Select the baseline ... click Delete, then click Yes". */

const MAINTAIN_OPEN = { ...createBaselineMaintainDialogState(), open: true };

test("maintain dialog is invisible until Help's menu command opens it", () => {
  assert.equal(renderBaselineMaintainDialog("en", createBaselineMaintainDialogState(), BASELINES, SUMMARY), "");
});

test("maintain dialog lists every stored baseline and offers Delete only where it can succeed", () => {
  const html = renderBaselineMaintainDialog("en", MAINTAIN_OPEN, BASELINES, SUMMARY);
  assert.match(html, /data-baseline-dialog="maintain"/);
  assert.match(html, /<h2 id="cp-baseline-maintain-heading">Maintain Baselines<\/h2>/);
  assert.match(html, /data-baseline-row="BL-1"/);
  assert.match(html, /data-baseline-row="BL-2"/);
  // BL-1 is the Primary Baseline, so Help's note stands where the button would be.
  assert.match(
    html,
    /data-baseline-undeletable="BASELINE_ACTIVE_CANNOT_DELETE:PRIMARY"/
  );
  assert.match(html, /You cannot delete an active baseline: this baseline is the Primary Baseline\./);
  assert.equal(
    html.includes('data-baseline-maintain-action="delete" data-baseline-id="BL-1"'),
    false
  );
  assert.match(html, /data-baseline-maintain-action="delete" data-baseline-id="BL-2"/);
});

test("maintain dialog answers in Persian when the workspace is Persian", () => {
  const html = renderBaselineMaintainDialog("fa", MAINTAIN_OPEN, BASELINES, SUMMARY);
  assert.match(html, /<h2 id="cp-baseline-maintain-heading">نگهداری مبناها<\/h2>/);
  assert.match(html, /نمی‌توانید مبنای فعال را حذف کنید؛ این مبنا مبنای اصلی پروژه است\./);
  assert.match(html, />حذف</);
});

test("the Project Baseline row says which field blocks it, and does not call it active", () => {
  const held: BaselineSummary = {
    ...SUMMARY,
    roles: { ...SUMMARY.roles, PROJECT: SUMMARY.roles.PRIMARY, PRIMARY: null },
  };
  const html = renderBaselineMaintainDialog("en", MAINTAIN_OPEN, BASELINES, held);
  assert.match(html, /data-baseline-undeletable="BASELINE_PROJECT_SLOT_IN_USE"/);
  assert.match(html, /This baseline is the Project Baseline\. Assign another source to that field/);
  assert.equal(html.includes(BASELINE_ACTIVE_NOTE.PRIMARY.en), false);
  assert.match(html, /Project Baseline<\/span>/);
});

test("an empty register says so instead of rendering a headerless table", () => {
  const html = renderBaselineMaintainDialog("en", MAINTAIN_OPEN, [], SUMMARY);
  assert.match(html, /No baselines are stored for this project\./);
  assert.equal(html.includes("<table>"), false);
  const fa = renderBaselineMaintainDialog("fa", MAINTAIN_OPEN, [], SUMMARY);
  assert.match(fa, /هیچ مبنایی برای این پروژه ذخیره نشده است\./);
});

test("the confirm step is Help's second click and names the snapshot it will remove", () => {
  const html = renderBaselineMaintainDialog(
    "en",
    { ...MAINTAIN_OPEN, step: "confirm", pending: "BL-2" },
    BASELINES,
    SUMMARY
  );
  assert.match(html, /Delete the baseline BL-2 — Secondary baseline\?/);
  assert.match(html, /data-baseline-maintain-action="yes"/);
  assert.match(html, /data-baseline-maintain-action="no"/);
  // The list is replaced, not doubled: the operator cannot click Delete twice at once.
  assert.equal(html.includes('data-baseline-maintain-action="delete"'), false);
});

test("a busy dialog disables both the row buttons and the confirmation", () => {
  const busy = { ...MAINTAIN_OPEN, busy: true };
  const list = renderBaselineMaintainDialog("en", busy, BASELINES, SUMMARY);
  assert.match(
    list,
    /data-baseline-maintain-action="delete" data-baseline-id="BL-2" disabled>/
  );
  const confirm = renderBaselineMaintainDialog(
    "en",
    { ...busy, step: "confirm", pending: "BL-2" },
    BASELINES,
    SUMMARY
  );
  assert.match(confirm, /data-baseline-maintain-action="yes" disabled>/);
  assert.match(confirm, /data-baseline-maintain-action="no" disabled>/);
});

test("the success line reports what actually left the registers", () => {
  const html = renderBaselineMaintainDialog(
    "en",
    {
      ...MAINTAIN_OPEN,
      receipt: {
        baselineId: "BL-2",
        name: "Secondary baseline",
        baselineType: "SECONDARY",
        sourceRevision: 6,
        activitiesDeleted: 2,
        rollupRowsCleared: 3,
      },
    },
    BASELINES,
    SUMMARY
  );
  assert.match(
    html,
    /Baseline BL-2 deleted; 2 baseline activity windows and 3 project-baseline rows were removed with it\./
  );
});

test("open, delete, no and close walk the two steps Help describes", async () => {
  const transport = new FakeTransport();
  const opened = await handleBaselineMaintainAction(
    transport,
    CONTEXT,
    createBaselineMaintainDialogState(),
    SUMMARY,
    "open"
  );
  assert.deepEqual(opened, MAINTAIN_OPEN);
  const asked = await handleBaselineMaintainAction(
    transport,
    CONTEXT,
    opened,
    SUMMARY,
    "delete",
    "BL-2"
  );
  assert.equal(asked.step, "confirm");
  assert.equal(asked.pending, "BL-2");
  assert.equal(asked.receipt, null);
  const declined = await handleBaselineMaintainAction(transport, CONTEXT, asked, SUMMARY, "no");
  assert.equal(declined.step, "list");
  assert.equal(declined.pending, "");
  assert.equal(declined.open, true);
  assert.equal(transport.calls.length, 0);
  const closed = await handleBaselineMaintainAction(transport, CONTEXT, declined, SUMMARY, "close");
  assert.deepEqual(closed, createBaselineMaintainDialogState());
});

test("a Delete click with no row, and a Yes with nothing pending, change nothing", async () => {
  const transport = new FakeTransport();
  const same = await handleBaselineMaintainAction(transport, CONTEXT, MAINTAIN_OPEN, SUMMARY, "delete");
  assert.deepEqual(same, MAINTAIN_OPEN);
  const noPending = { ...MAINTAIN_OPEN, step: "confirm" as const, pending: "" };
  const answered = await handleBaselineMaintainAction(transport, CONTEXT, noPending, SUMMARY, "yes");
  assert.deepEqual(answered, noPending);
  assert.equal(transport.calls.length, 0);
  const unknown = await handleBaselineMaintainAction(transport, CONTEXT, noPending, SUMMARY, "maybe");
  assert.deepEqual(unknown, noPending);
});

test("yes runs the delete and the receipt lands on the list step", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_deleted",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
      baseline_id: "BL-2",
      name: "Secondary baseline",
      baseline_type: "SECONDARY",
      source_revision: 6,
      activities_deleted: 2,
      rollup_rows_cleared: 3,
    },
  });
  const confirmed = { ...MAINTAIN_OPEN, step: "confirm" as const, pending: "BL-2" };
  const done = await handleBaselineMaintainAction(transport, CONTEXT, confirmed, SUMMARY, "yes");
  assert.deepEqual(
    transport.calls.map((call) => [call.method, call.path, call.request]),
    [
      [
        "DELETE",
        "/api/projects/project-1/p6/baselines/BL-2",
        { contract_version: "p6-baseline-delete.v1", expected_revision: 7 },
      ],
    ]
  );
  assert.equal(done.step, "list");
  assert.equal(done.pending, "");
  assert.equal(done.busy, false);
  assert.equal(done.error, null);
  assert.equal(done.receipt?.baselineId, "BL-2");
  assert.equal(done.receipt?.activitiesDeleted, 2);
  assert.equal(done.receipt?.rollupRowsCleared, 3);
  // The receipt renders through the same dialog function the register uses.
  const html = renderBaselineMaintainDialog("en", done, BASELINES, SUMMARY);
  assert.match(html, /Baseline BL-2 deleted; 2 baseline activity windows and 3 project-baseline rows/);
});

test("a snapshot that left the register between the list and the click is still named", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: false, error: { code: "BASELINE_NOT_FOUND", retryable: false, message_key: "error.p6.baseline.not_found", available_actions: [] } });
  const confirmed = { ...MAINTAIN_OPEN, step: "confirm" as const, pending: "BL-9" };
  const failed = await handleBaselineMaintainAction(transport, CONTEXT, confirmed, SUMMARY, "yes");
  assert.equal(failed.error, "BASELINE_NOT_FOUND");
  assert.equal(failed.step, "list");
  assert.equal(failed.pending, "");
  assert.equal(failed.failed, "BL-9");
  assert.equal(failed.receipt, null);
  const html = renderBaselineMaintainDialog("en", failed, BASELINES, SUMMARY);
  assert.match(html, /The baseline BL-9 is no longer stored; refresh the register\./);
});

test("a refusal the client can see never becomes a request, and reads the same sentence", async () => {
  const transport = new FakeTransport();
  const confirmed = { ...MAINTAIN_OPEN, step: "confirm" as const, pending: "BL-1" };
  const refused = await handleBaselineMaintainAction(transport, CONTEXT, confirmed, SUMMARY, "yes");
  assert.equal(transport.calls.length, 0);
  assert.equal(refused.error, "BASELINE_ACTIVE_CANNOT_DELETE:PRIMARY");
  assert.equal(refused.failed, "BL-1");
  const html = renderBaselineMaintainDialog("en", refused, BASELINES, SUMMARY);
  assert.match(html, /class="cp-baseline-error" role="alert">You cannot delete an active baseline: this baseline is the Primary Baseline\.</);
});

test("deleteFailureCopy answers every code this route can return", () => {
  assert.equal(
    deleteFailureCopy("en", "BASELINE_ACTIVE_CANNOT_DELETE:TERTIARY", "BL-4"),
    BASELINE_ACTIVE_NOTE.TERTIARY.en
  );
  assert.equal(
    deleteFailureCopy("fa", "BASELINE_ACTIVE_CANNOT_DELETE:SECONDARY", "BL-4"),
    BASELINE_ACTIVE_NOTE.SECONDARY.fa
  );
  assert.equal(
    deleteFailureCopy("fa", "BASELINE_ACTIVE_CANNOT_DELETE:PROJECT", "BL-4"),
    "نمی‌توانید مبنای فعال را حذف کنید."
  );
  assert.equal(
    deleteFailureCopy("en", "BASELINE_PROJECT_SLOT_IN_USE", "BL-4"),
    BASELINE_PROJECT_SLOT_NOTE.en
  );
  assert.match(deleteFailureCopy("en", "BASELINE_NOT_FOUND", "BL-7"), /baseline BL-7 is no longer stored/);
  assert.match(
    deleteFailureCopy("en", "BASELINE_DELETE_STALE_REVISION", "BL-7"),
    /The project changed since this register was read/
  );
  assert.equal(
    deleteFailureCopy("en", "BASELINE_DELETE_CONTRACT_VERSION_UNSUPPORTED", "BL-7"),
    "Baseline delete failed (BASELINE_DELETE_CONTRACT_VERSION_UNSUPPORTED)"
  );
  assert.match(deleteFailureCopy("fa", "BASELINE_NOT_FOUND", "BL-7"), /مبنای BL-7 دیگر ذخیره نشده است/);
});
