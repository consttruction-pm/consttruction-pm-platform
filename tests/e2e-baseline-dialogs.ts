/**
 * E2E test harness for baseline dialogs.
 *
 * This harness demonstrates the full workflow:
 * 1. Load baseline summary
 * 2. Open assign dialog and assign a baseline to a role
 * 3. Open history dialog and view audit trail
 * 4. Open update dialog, preview changes, and apply
 *
 * Run with: npx tsx tests/e2e-baseline-dialogs.ts
 */
import type { ApiResult, ApiTransport, ProjectContext } from "../apps/web/src/client.js";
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
} from "../apps/web/src/baseline-dialogs.js";
import type { BaselineSummary, BaselineRoleHistory } from "../apps/web/src/baseline-maintain.js";
import type { BaselineRecord } from "../apps/web/src/workspace-cost.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 7 };

const BASELINES: BaselineRecord[] = [
  { baselineId: "BL-1", name: "Primary baseline", baselineType: "PRIMARY", sourceRevision: 6, createdAt: "2026-10-01T00:00:00Z" },
  { baselineId: "BL-2", name: "Secondary baseline", baselineType: "SECONDARY", sourceRevision: 6, createdAt: "2026-10-02T00:00:00Z" },
  { baselineId: "BL-3", name: "Tertiary baseline", baselineType: "TERTIARY", sourceRevision: 6, createdAt: "2026-10-03T00:00:00Z" },
];

class E2ETransport implements ApiTransport {
  calls: Array<{ method: string; path: string; request?: unknown; timestamp: string }> = [];
  responses: Map<string, ApiResult<unknown>> = new Map();

  async get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>> {
    const timestamp = new Date().toISOString();
    this.calls.push({ method: "GET", path, timestamp });
    const response = this.responses.get(`GET ${path}`);
    if (!response) throw new Error(`No response configured for GET ${path}`);
    return response as ApiResult<T>;
  }

  async post<I, O>(path: string, request: I, context: ProjectContext): Promise<ApiResult<O>> {
    const timestamp = new Date().toISOString();
    this.calls.push({ method: "POST", path, request, timestamp });
    const response = this.responses.get(`POST ${path}`);
    if (!response) throw new Error(`No response configured for POST ${path}`);
    return response as ApiResult<O>;
  }
}

async function main() {
  const evidence: Record<string, unknown> = {
    test: "E2E baseline dialogs",
    startedAt: new Date().toISOString(),
    steps: [],
  };

  const transport = new E2ETransport();

  // Step 1: Load baseline summary
  const summaryResponse: ApiResult<BaselineSummary> = {
    ok: true,
    data: {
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
    },
  };
  transport.responses.set("GET /api/projects/project-1/p6/baselines/summary", summaryResponse);

  const summary = summaryResponse.ok ? summaryResponse.data : null;
  evidence.steps.push({
    step: "load_summary",
    status: "ok",
    summary: summary?.roles,
  });

  // Step 2: Open assign dialog for SECONDARY role
  let assignState = createBaselineAssignDialogState();
  assignState = { ...assignState, open: true, role: "SECONDARY", selectedBaselineId: "BL-2" };
  const assignHtml = renderBaselineAssignDialog("en", assignState, summary, BASELINES);
  evidence.steps.push({
    step: "open_assign_dialog",
    status: "ok",
    role: "SECONDARY",
    selectedBaselineId: "BL-2",
    htmlIncludes: {
      hasDialog: assignHtml.includes('data-baseline-dialog="assign"'),
      hasRoleLabel: assignHtml.includes("Secondary Baseline"),
      hasBaselineOption: assignHtml.includes("BL-2 — Secondary baseline"),
      noWarning: !assignHtml.includes("cp-baseline-warning"),
    },
  });

  // Step 3: Assign baseline to SECONDARY role
  const assignResponse: ApiResult<unknown> = {
    ok: true,
    data: {
      assignment: {
        baseline_id: "BL-2",
        name: "Secondary baseline",
        baseline_type: "SECONDARY",
        assigned_at: "2026-10-04T00:00:00Z",
        assigned_by: "user-1",
      },
    },
  };
  transport.responses.set("POST /api/projects/project-1/p6/baselines/BL-2/assign", assignResponse);

  assignState = await handleBaselineAssignAction(transport, CONTEXT, assignState, summary, "assign", "BL-2");
  evidence.steps.push({
    step: "assign_baseline",
    status: assignState.success ? "ok" : "error",
    success: assignState.success,
    error: assignState.error,
    apiCall: transport.calls.find((c) => c.method === "POST" && c.path.includes("/assign")),
  });

  // Step 4: Open history dialog for PRIMARY role
  const historyResponse: ApiResult<BaselineRoleHistory> = {
    ok: true,
    data: {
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
      ],
    },
  };
  transport.responses.set("GET /api/projects/project-1/p6/baselines/roles/PRIMARY/history", historyResponse);

  let historyState = createBaselineHistoryDialogState();
  historyState = await handleBaselineHistoryLoad(transport, CONTEXT, historyState, "PRIMARY");
  const historyHtml = renderBaselineHistoryDialog("en", historyState);
  evidence.steps.push({
    step: "open_history_dialog",
    status: historyState.history ? "ok" : "error",
    role: "PRIMARY",
    historyEntries: historyState.history?.history.length ?? 0,
    htmlIncludes: {
      hasDialog: historyHtml.includes('data-baseline-dialog="history"'),
      hasRoleLabel: historyHtml.includes("Primary Baseline History"),
      hasBaselineId: historyHtml.includes("BL-1"),
      hasAction: historyHtml.includes("ASSIGN"),
    },
  });

  // Step 5: Open update dialog
  let updateState = createBaselineUpdateDialogState();
  updateState = { ...updateState, open: true, sourceBaselineId: "BL-1", targetBaselineId: "BL-2" };
  const updateSelectHtml = renderBaselineUpdateDialog("en", updateState, BASELINES);
  evidence.steps.push({
    step: "open_update_dialog_select",
    status: "ok",
    sourceBaselineId: "BL-1",
    targetBaselineId: "BL-2",
    htmlIncludes: {
      hasDialog: updateSelectHtml.includes('data-baseline-dialog="update"'),
      hasSourceSelect: updateSelectHtml.includes("data-baseline-update-source"),
      hasTargetSelect: updateSelectHtml.includes("data-baseline-update-target"),
      hasCheckboxes: updateSelectHtml.includes("data-baseline-update-add-new"),
    },
  });

  // Step 6: Preview update
  const previewResponse: ApiResult<unknown> = {
    ok: true,
    data: {
      kind: "p6_baseline_update_preview",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
      source_baseline_id: "BL-1",
      target_baseline_id: "BL-2",
      added_activity_ids: ["A-1", "A-2"],
      updated_activity_ids: ["A-3"],
      removed_activity_ids: [],
      unchanged_activity_ids: ["A-4", "A-5"],
    },
  };
  transport.responses.set("POST /api/projects/project-1/p6/baselines/BL-1/update/preview", previewResponse);

  updateState = await handleBaselineUpdateAction(transport, CONTEXT, updateState, "preview");
  const updatePreviewHtml = renderBaselineUpdateDialog("en", updateState, BASELINES);
  evidence.steps.push({
    step: "preview_update",
    status: updateState.preview ? "ok" : "error",
    step: updateState.step,
    preview: updateState.preview && {
      added: updateState.preview.addedActivityIds.length,
      updated: updateState.preview.updatedActivityIds.length,
      removed: updateState.preview.removedActivityIds.length,
      unchanged: updateState.preview.unchangedActivityIds.length,
    },
    htmlIncludes: {
      hasPreviewSection: updatePreviewHtml.includes("Preview changes"),
      hasAddedCount: updatePreviewHtml.includes("Added: 2 activities"),
      hasUpdatedCount: updatePreviewHtml.includes("Updated: 1 activities"),
    },
  });

  // Step 7: Apply update
  const applyResponse: ApiResult<unknown> = {
    ok: true,
    data: {
      kind: "p6_baseline_update_apply",
      scope: { tenant_id: "t1", project_id: "project-1", project_revision: 7 },
      source_baseline_id: "BL-1",
      baseline: {
        baseline_id: "BL-2",
        name: "Updated baseline",
        baseline_type: "PRIMARY",
        source_revision: 7,
        created_at: "2026-10-04T00:00:00Z",
      },
      added_activity_ids: ["A-1", "A-2"],
      updated_activity_ids: ["A-3"],
      removed_activity_ids: [],
      unchanged_activity_ids: ["A-4", "A-5"],
    },
  };
  transport.responses.set("POST /api/projects/project-1/p6/baselines/BL-1/update/apply", applyResponse);

  updateState = await handleBaselineUpdateAction(transport, CONTEXT, updateState, "apply");
  const updateApplyHtml = renderBaselineUpdateDialog("en", updateState, BASELINES);
  evidence.steps.push({
    step: "apply_update",
    status: updateState.result ? "ok" : "error",
    step: updateState.step,
    result: updateState.result && {
      baselineId: updateState.result.baseline.baselineId,
      name: updateState.result.baseline.name,
      added: updateState.result.addedActivityIds.length,
      updated: updateState.result.updatedActivityIds.length,
      removed: updateState.result.removedActivityIds.length,
    },
    htmlIncludes: {
      hasResultSection: updateApplyHtml.includes("Baseline updated"),
      hasBaselineId: updateApplyHtml.includes("BL-2"),
      hasName: updateApplyHtml.includes("Updated baseline"),
    },
  });

  // Final summary
  evidence.completedAt = new Date().toISOString();
  evidence.totalApiCalls = transport.calls.length;
  evidence.allStepsOk = (evidence.steps as Array<{ status: string }>).every((s) => s.status === "ok");

  console.log(JSON.stringify(evidence, null, 2));
  process.exit(evidence.allStepsOk ? 0 : 1);
}

main().catch((error) => {
  console.error("E2E test failed:", error);
  process.exit(1);
});
