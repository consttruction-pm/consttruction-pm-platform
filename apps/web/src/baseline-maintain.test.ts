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
