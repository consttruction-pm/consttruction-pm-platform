import assert from "node:assert/strict";
import test from "node:test";
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  loadBaselineSummary,
  loadBaselineRoleHistory,
  assignBaselineRole,
  previewBaselineUpdate,
  applyBaselineUpdate,
  BASELINE_ASSIGNMENT_API_VERSION,
  BASELINE_UPDATE_API_VERSION,
  BASELINE_ACTIVE_DELETE_ROLES,
  BASELINE_DELETE_API_VERSION,
  BASELINE_ROLES,
  baselineActiveRole,
  baselineHeldByProjectSlot,
  baselineDeleteRefusal,
  deleteBaseline,
} from "./baseline-maintain.js";
import type {
  BaselineRole,
  BaselineRoleAssignment,
  BaselineSummary,
} from "./baseline-maintain.js";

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

const context = { tenant_id: "tenant-1", project_id: "project-1", revision: 7 };

test("loads baseline summary with four roles", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_summary",
      scope: { tenant_id: "tenant-1", project_id: "project-1", project_revision: 7 },
      roles: {
        PROJECT: {
          role: "PROJECT",
          baseline_id: "BL-1",
          name: "Project baseline",
          baseline_type: "PRIMARY",
          assigned_at: "2026-12-09T10:00:00Z",
          assigned_by: "user-1",
        },
        PRIMARY: {
          role: "PRIMARY",
          baseline_id: "BL-2",
          name: "Primary baseline",
          baseline_type: "PRIMARY",
          assigned_at: "2026-12-09T10:01:00Z",
          assigned_by: "user-1",
        },
        SECONDARY: null,
        TERTIARY: null,
      },
    },
  });
  const result = await loadBaselineSummary(transport, context);
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/p6/baselines/summary");
  if (result.ok) {
    assert.equal(result.data.kind, "p6_baseline_summary");
    assert.equal(result.data.roles.PROJECT?.baselineId, "BL-1");
    assert.equal(result.data.roles.PRIMARY?.baselineId, "BL-2");
    assert.equal(result.data.roles.SECONDARY, null);
    assert.equal(result.data.roles.TERTIARY, null);
  }
});

test("loads baseline role history", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_role_history",
      scope: { tenant_id: "tenant-1", project_id: "project-1", project_revision: 7 },
      role: "PRIMARY",
      history: [
        {
          role: "PRIMARY",
          baseline_id: "BL-2",
          assigned_at: "2026-12-09T10:01:00Z",
          assigned_by: "user-1",
          previous_baseline_id: null,
          action: "ASSIGN",
        },
      ],
    },
  });
  const result = await loadBaselineRoleHistory(transport, context, "PRIMARY");
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/p6/baselines/roles/PRIMARY/history");
  if (result.ok) {
    assert.equal(result.data.kind, "p6_baseline_role_history");
    assert.equal(result.data.role, "PRIMARY");
    assert.equal(result.data.history.length, 1);
    assert.equal(result.data.history[0]?.baselineId, "BL-2");
  }
});

test("assigns baseline to role with expected revision", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      contract_version: BASELINE_ASSIGNMENT_API_VERSION,
      assignment: {
        role: "PRIMARY",
        baseline_id: "BL-2",
        name: "Primary baseline",
        baseline_type: "PRIMARY",
        assigned_at: "2026-12-09T10:01:00Z",
        assigned_by: "user-1",
      },
    },
  });
  const result = await assignBaselineRole(transport, context, {
    role: "PRIMARY",
    baselineId: "BL-2",
    expectedRevision: 7,
    replace: false,
  });
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/p6/baselines/BL-2/assign");
  assert.deepEqual(transport.calls[0]?.request, {
    contract_version: BASELINE_ASSIGNMENT_API_VERSION,
    role: "PRIMARY",
    expected_revision: 7,
    replace: false,
  });
  if (result.ok) {
    assert.equal(result.data.role, "PRIMARY");
    assert.equal(result.data.baselineId, "BL-2");
  }
});

test("previews baseline update with selection", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_update_preview",
      scope: { tenant_id: "tenant-1", project_id: "project-1", project_revision: 7 },
      source_baseline_id: "BL-1",
      target_baseline_id: "BL-UPDATED",
      added_activity_ids: ["A-4"],
      updated_activity_ids: ["A-1"],
      removed_activity_ids: [],
      unchanged_activity_ids: ["A-2", "A-3"],
    },
  });
  const result = await previewBaselineUpdate(transport, context, {
    sourceBaselineId: "BL-1",
    targetBaselineId: "BL-UPDATED",
    expectedRevision: 7,
    selection: {
      fields: ["planned_start", "planned_finish"],
      addNewActivities: true,
      removeMissingActivities: false,
    },
  });
  assert.equal(result.ok, true);
  assert.equal(
    transport.calls[0]?.path,
    "/api/projects/project-1/p6/baselines/BL-1/update/preview"
  );
  assert.deepEqual(transport.calls[0]?.request, {
    contract_version: BASELINE_UPDATE_API_VERSION,
    expected_revision: 7,
    target_baseline_id: "BL-UPDATED",
    selection: {
      fields: ["planned_start", "planned_finish"],
      add_new_activities: true,
      remove_missing_activities: false,
    },
  });
  if (result.ok) {
    assert.equal(result.data.kind, "p6_baseline_update_preview");
    assert.deepEqual(result.data.addedActivityIds, ["A-4"]);
    assert.deepEqual(result.data.updatedActivityIds, ["A-1"]);
  }
});

test("applies baseline update and returns new baseline", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: true,
    data: {
      kind: "p6_baseline_update_apply",
      scope: { tenant_id: "tenant-1", project_id: "project-1", project_revision: 8 },
      source_baseline_id: "BL-1",
      baseline: {
        baseline_id: "BL-UPDATED",
        name: "Updated baseline",
        baseline_type: "USER_SELECTED",
        source_revision: 8,
        created_at: "2026-12-09T10:05:00Z",
      },
      added_activity_ids: ["A-4"],
      updated_activity_ids: ["A-1"],
      removed_activity_ids: [],
      unchanged_activity_ids: ["A-2", "A-3"],
    },
  });
  const result = await applyBaselineUpdate(transport, context, {
    sourceBaselineId: "BL-1",
    targetBaselineId: "BL-UPDATED",
    targetName: "Updated baseline",
    baselineType: "USER_SELECTED",
    expectedRevision: 7,
    selection: {
      fields: ["planned_start", "planned_finish"],
      addNewActivities: true,
      removeMissingActivities: false,
    },
  });
  assert.equal(result.ok, true);
  assert.equal(
    transport.calls[0]?.path,
    "/api/projects/project-1/p6/baselines/BL-1/update/apply"
  );
  if (result.ok) {
    assert.equal(result.data.kind, "p6_baseline_update_apply");
    assert.equal(result.data.baseline.baselineId, "BL-UPDATED");
    assert.equal(result.data.baseline.name, "Updated baseline");
  }
});

test("rejects invalid summary response", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { kind: "wrong_kind" } });
  const result = await loadBaselineSummary(transport, context);
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "INVALID_SUMMARY_RESPONSE");
});

test("rejects invalid history response", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { kind: "wrong_kind" } });
  const result = await loadBaselineRoleHistory(transport, context, "PRIMARY");
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "INVALID_HISTORY_RESPONSE");
});

test("propagates transport errors", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: false, error: { code: "ROUTE_NOT_FOUND", retryable: false, message_key: "error.route.notFound", available_actions: [] } });
  const result = await loadBaselineSummary(transport, context);
  assert.equal(result.ok, false);
  if (!result.ok) assert.equal(result.error.code, "ROUTE_NOT_FOUND");
});

/* BASE-001 — Project > Maintain Baselines > Delete, the client half (p6_baseline_delete.py). */

const DELETE_OK = {
  kind: "p6_baseline_deleted",
  scope: { tenant_id: "tenant-1", project_id: "project-1", project_revision: 7 },
  baseline_id: "BL-3",
  name: "February checkpoint",
  baseline_type: "SECONDARY",
  source_revision: 5,
  activities_deleted: 14,
  rollup_rows_cleared: 3,
};

function slot(role: BaselineRole, baselineId: string | null): BaselineRoleAssignment | null {
  if (!baselineId) return null;
  return {
    role,
    sourceKind: "BASELINE",
    baselineId,
    name: `${baselineId} snapshot`,
    baselineType: role === "PROJECT" ? "PRIMARY" : role,
    assignedAt: "2026-12-09T10:00:00Z",
    assignedBy: "user-1",
  };
}

function summaryWith(held: Partial<Record<BaselineRole, string>> = {}): BaselineSummary {
  const roles = { PROJECT: null, PRIMARY: null, SECONDARY: null, TERTIARY: null } as Record<
    BaselineRole,
    BaselineRoleAssignment | null
  >;
  for (const role of BASELINE_ROLES) roles[role] = slot(role, held[role] ?? null);
  return {
    kind: "p6_baseline_summary",
    scope: { tenantId: "tenant-1", projectId: "project-1", projectRevision: 7 },
    roles,
  };
}

test("deleteBaseline sends DELETE to the baseline's own path with the delete contract", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: DELETE_OK });
  const result = await deleteBaseline(transport, context, {
    baselineId: "BL-3",
    expectedRevision: 7,
    summary: summaryWith({ PRIMARY: "BL-1" }),
  });
  assert.equal(result.ok, true);
  assert.deepEqual(transport.calls, [
    {
      method: "DELETE",
      path: "/api/projects/project-1/p6/baselines/BL-3",
      request: { contract_version: BASELINE_DELETE_API_VERSION, expected_revision: 7 },
    },
  ]);
  if (result.ok) {
    assert.deepEqual(result.data, {
      baselineId: "BL-3",
      name: "February checkpoint",
      baselineType: "SECONDARY",
      sourceRevision: 5,
      activitiesDeleted: 14,
      rollupRowsCleared: 3,
    });
  }
});

test("deleteBaseline refuses each active role under the server's own code, before the network", async () => {
  for (const role of BASELINE_ACTIVE_DELETE_ROLES) {
    const transport = new FakeTransport();
    const result = await deleteBaseline(transport, context, {
      baselineId: "BL-1",
      expectedRevision: 7,
      summary: summaryWith({ [role]: "BL-1" } as Partial<Record<BaselineRole, string>>),
    });
    assert.equal(result.ok, false, role);
    assert.equal(transport.calls.length, 0, role);
    if (!result.ok) {
      assert.equal(result.error.code, `BASELINE_ACTIVE_CANNOT_DELETE:${role}`);
      assert.equal(result.error.retryable, false);
      assert.equal(result.error.message_key, "error.p6.baseline.conflict");
    }
  }
});

test("the Project Baseline slot is refused under its own code, not as an active baseline", async () => {
  const transport = new FakeTransport();
  const result = await deleteBaseline(transport, context, {
    baselineId: "BL-1",
    expectedRevision: 7,
    summary: summaryWith({ PROJECT: "BL-1" }),
  });
  assert.equal(result.ok, false);
  assert.equal(transport.calls.length, 0);
  if (!result.ok) assert.equal(result.error.code, "BASELINE_PROJECT_SLOT_IN_USE");
  assert.equal(baselineActiveRole("BL-1", summaryWith({ PROJECT: "BL-1" })), null);
  assert.equal(baselineHeldByProjectSlot("BL-1", summaryWith({ PROJECT: "BL-1" })), true);
});

test("a slot held by another snapshot, or by the live project, leaves delete free to run", async () => {
  assert.equal(
    baselineDeleteRefusal("BL-3", summaryWith({ PRIMARY: "BL-1", PROJECT: "BL-2" })),
    null
  );
  assert.equal(baselineDeleteRefusal("BL-3", null), null);
  assert.equal(baselineActiveRole("BL-3", null), null);
  assert.equal(baselineHeldByProjectSlot("BL-3", null), false);
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { ...DELETE_OK, baseline_id: "BL-3" } });
  const result = await deleteBaseline(transport, context, {
    baselineId: "BL-3",
    expectedRevision: 7,
    summary: summaryWith({ PROJECT: "BL-2" }),
  });
  assert.equal(result.ok, true);
  assert.equal(transport.calls.length, 1);
});

test("a blank baseline id never reaches the transport", async () => {
  for (const blank of ["", "   "]) {
    const transport = new FakeTransport();
    const result = await deleteBaseline(transport, context, {
      baselineId: blank,
      expectedRevision: 7,
      summary: null,
    });
    assert.equal(result.ok, false, JSON.stringify(blank));
    assert.equal(transport.calls.length, 0, JSON.stringify(blank));
    if (!result.ok) assert.equal(result.error.code, "BASELINE_DELETE_REQUEST_INVALID");
  }
});

test("a transport without the DELETE verb reports the missing verb instead of throwing", async () => {
  const partial = {
    get: async () => {
      throw new Error("UNUSED");
    },
    post: async () => {
      throw new Error("UNUSED");
    },
  } as unknown as ApiTransport;
  const result = await deleteBaseline(partial, context, {
    baselineId: "BL-3",
    expectedRevision: 7,
    summary: null,
  });
  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.equal(result.error.code, "DELETE_TRANSPORT_UNAVAILABLE");
    assert.equal(result.error.retryable, false);
  }
});

test("the server refusal is passed through unchanged", async () => {
  const transport = new FakeTransport();
  transport.responses.push({
    ok: false,
    error: {
      code: "BASELINE_DELETE_STALE_REVISION",
      retryable: true,
      message_key: "error.p6.baseline.conflict",
      available_actions: ["reload"],
    },
  });
  const result = await deleteBaseline(transport, context, {
    baselineId: "BL-3",
    expectedRevision: 6,
    summary: null,
  });
  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.equal(result.error.code, "BASELINE_DELETE_STALE_REVISION");
    assert.equal(result.error.retryable, true);
    assert.deepEqual(result.error.available_actions, ["reload"]);
  }
});

test("a body that is not a delete receipt is refused rather than half-read", async () => {
  const bodies: Array<[string, unknown]> = [
    ["wrong kind", { ...DELETE_OK, kind: "p6_baseline_captured" }],
    ["missing counts", { ...DELETE_OK, activities_deleted: undefined }],
    ["not an object", "BL-3"],
  ];
  for (const [label, data] of bodies) {
    const transport = new FakeTransport();
    transport.responses.push({ ok: true, data });
    const result = await deleteBaseline(transport, context, {
      baselineId: "BL-3",
      expectedRevision: 7,
      summary: null,
    });
    assert.equal(result.ok, false, label);
    if (!result.ok) assert.equal(result.error.code, "INVALID_DELETE_RESPONSE", label);
  }
});

test("the baseline id is escaped into the path", async () => {
  const transport = new FakeTransport();
  transport.responses.push({ ok: true, data: { ...DELETE_OK, baseline_id: "BL 1/x" } });
  const result = await deleteBaseline(transport, context, {
    baselineId: "BL 1/x",
    expectedRevision: 7,
    summary: null,
  });
  assert.equal(result.ok, true);
  assert.equal(transport.calls[0]?.path, "/api/projects/project-1/p6/baselines/BL%201%2Fx");
});
