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
} from "./baseline-dialogs.js";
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
        baselineId: "BL-1",
        assignedAt: "2026-10-01T00:00:00Z",
        assignedBy: "user-1",
        previousBaselineId: null,
        action: "ASSIGN",
      },
      {
        role: "PRIMARY",
        baselineId: "BL-2",
        assignedAt: "2026-10-02T00:00:00Z",
        assignedBy: "user-2",
        previousBaselineId: "BL-1",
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
