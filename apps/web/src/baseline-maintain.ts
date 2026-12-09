/**
 * Client API for baseline assignment, conversion and update routes.
 *
 * These routes were composed only in the preview runtime until the server-side
 * mount (commit b38386366). The summary shows which baselines are assigned to
 * the project, primary, secondary and tertiary roles (Help p. 535); assign
 * binds a baseline to a role; history lists the assignment audit trail; update
 * preview/apply writes a new baseline window from the current project state.
 */

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const BASELINE_ASSIGNMENT_API_VERSION = "p6-baseline-assignment-api.v1";
export const BASELINE_UPDATE_API_VERSION = "p6-baseline-update-api.v1";

export type BaselineRole = "PROJECT" | "PRIMARY" | "SECONDARY" | "TERTIARY";

export const BASELINE_ROLES: readonly BaselineRole[] = [
  "PROJECT",
  "PRIMARY",
  "SECONDARY",
  "TERTIARY",
];

export type BaselineRoleAssignment = {
  role: BaselineRole;
  baselineId: string;
  name: string;
  baselineType: string;
  assignedAt: string;
  assignedBy: string;
};

export type BaselineSummary = {
  kind: "p6_baseline_summary";
  scope: {
    tenantId: string;
    projectId: string;
    projectRevision: number;
  };
  roles: Record<BaselineRole, BaselineRoleAssignment | null>;
};

export type BaselineRoleHistoryEntry = {
  role: BaselineRole;
  baselineId: string;
  assignedAt: string;
  assignedBy: string;
  previousBaselineId: string | null;
  action: string;
};

export type BaselineRoleHistory = {
  kind: "p6_baseline_role_history";
  scope: {
    tenantId: string;
    projectId: string;
    projectRevision: number;
  };
  role: BaselineRole;
  history: readonly BaselineRoleHistoryEntry[];
};

export type BaselineUpdatePreview = {
  kind: "p6_baseline_update_preview";
  scope: {
    tenantId: string;
    projectId: string;
    projectRevision: number;
  };
  sourceBaselineId: string;
  targetBaselineId: string;
  addedActivityIds: readonly string[];
  updatedActivityIds: readonly string[];
  removedActivityIds: readonly string[];
  unchangedActivityIds: readonly string[];
};

export type BaselineUpdateApplyResult = {
  kind: "p6_baseline_update_apply";
  scope: {
    tenantId: string;
    projectId: string;
    projectRevision: number;
  };
  sourceBaselineId: string;
  baseline: {
    baselineId: string;
    name: string;
    baselineType: string;
    sourceRevision: number;
    createdAt: string;
  };
  addedActivityIds: readonly string[];
  updatedActivityIds: readonly string[];
  removedActivityIds: readonly string[];
  unchangedActivityIds: readonly string[];
};

export type BaselineAssignInput = {
  role: BaselineRole;
  baselineId: string;
  expectedRevision: number;
  replace: boolean;
};

export type BaselineUpdateSelection = {
  fields?: readonly string[];
  addNewActivities?: boolean;
  removeMissingActivities?: boolean;
};

export type BaselineUpdatePreviewInput = {
  sourceBaselineId: string;
  targetBaselineId: string;
  expectedRevision: number;
  selection: BaselineUpdateSelection;
};

export type BaselineUpdateApplyInput = {
  sourceBaselineId: string;
  targetBaselineId: string;
  targetName: string;
  baselineType: string;
  expectedRevision: number;
  selection: BaselineUpdateSelection;
};

function projectPath(context: ProjectContext, suffix: string): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}${suffix}`;
}

function parseSummary(value: unknown): BaselineSummary {
  if (!isRecord(value)) throw new Error("INVALID_SUMMARY_RESPONSE");
  if (value.kind !== "p6_baseline_summary") throw new Error("INVALID_SUMMARY_KIND");
  const scope = value.scope;
  if (!isRecord(scope)) throw new Error("INVALID_SUMMARY_SCOPE");
  const roles = value.roles;
  if (!isRecord(roles)) throw new Error("INVALID_SUMMARY_ROLES");
  const parsed: Record<string, BaselineRoleAssignment | null> = {};
  for (const role of BASELINE_ROLES) {
    const entry = roles[role];
    if (entry === null || entry === undefined) {
      parsed[role] = null;
    } else if (isRecord(entry)) {
      parsed[role] = {
        role,
        baselineId: requiredText(entry.baseline_id, "INVALID_ASSIGNMENT_BASELINE_ID"),
        name: requiredText(entry.name, "INVALID_ASSIGNMENT_NAME"),
        baselineType: requiredText(entry.baseline_type, "INVALID_ASSIGNMENT_TYPE"),
        assignedAt: requiredText(entry.assigned_at, "INVALID_ASSIGNMENT_TIME"),
        assignedBy: requiredText(entry.assigned_by, "INVALID_ASSIGNMENT_USER"),
      };
    } else {
      throw new Error("INVALID_ASSIGNMENT_ENTRY");
    }
  }
  return {
    kind: "p6_baseline_summary",
    scope: {
      tenantId: requiredText(scope.tenant_id, "INVALID_SUMMARY_TENANT"),
      projectId: requiredText(scope.project_id, "INVALID_SUMMARY_PROJECT"),
      projectRevision: requiredNumber(scope.project_revision, "INVALID_SUMMARY_REVISION"),
    },
    roles: parsed as Record<BaselineRole, BaselineRoleAssignment | null>,
  };
}

function parseHistory(value: unknown): BaselineRoleHistory {
  if (!isRecord(value)) throw new Error("INVALID_HISTORY_RESPONSE");
  if (value.kind !== "p6_baseline_role_history") throw new Error("INVALID_HISTORY_KIND");
  const scope = value.scope;
  if (!isRecord(scope)) throw new Error("INVALID_HISTORY_SCOPE");
  const role = value.role;
  if (typeof role !== "string" || !BASELINE_ROLES.includes(role as BaselineRole)) {
    throw new Error("INVALID_HISTORY_ROLE");
  }
  const history = value.history;
  if (!Array.isArray(history)) throw new Error("INVALID_HISTORY_ENTRIES");
  const entries: BaselineRoleHistoryEntry[] = [];
  for (const item of history) {
    if (!isRecord(item)) throw new Error("INVALID_HISTORY_ENTRY");
    entries.push({
      role: role as BaselineRole,
      baselineId: requiredText(item.baseline_id, "INVALID_HISTORY_BASELINE_ID"),
      assignedAt: requiredText(item.assigned_at, "INVALID_HISTORY_TIME"),
      assignedBy: requiredText(item.assigned_by, "INVALID_HISTORY_USER"),
      previousBaselineId:
        item.previous_baseline_id === null || item.previous_baseline_id === undefined
          ? null
          : requiredText(item.previous_baseline_id, "INVALID_HISTORY_PREVIOUS_ID"),
      action: requiredText(item.action, "INVALID_HISTORY_ACTION"),
    });
  }
  return {
    kind: "p6_baseline_role_history",
    scope: {
      tenantId: requiredText(scope.tenant_id, "INVALID_HISTORY_TENANT"),
      projectId: requiredText(scope.project_id, "INVALID_HISTORY_PROJECT"),
      projectRevision: requiredNumber(scope.project_revision, "INVALID_HISTORY_REVISION"),
    },
    role: role as BaselineRole,
    history: entries,
  };
}

function parseUpdatePreview(value: unknown): BaselineUpdatePreview {
  if (!isRecord(value)) throw new Error("INVALID_PREVIEW_RESPONSE");
  if (value.kind !== "p6_baseline_update_preview") throw new Error("INVALID_PREVIEW_KIND");
  const scope = value.scope;
  if (!isRecord(scope)) throw new Error("INVALID_PREVIEW_SCOPE");
  return {
    kind: "p6_baseline_update_preview",
    scope: {
      tenantId: requiredText(scope.tenant_id, "INVALID_PREVIEW_TENANT"),
      projectId: requiredText(scope.project_id, "INVALID_PREVIEW_PROJECT"),
      projectRevision: requiredNumber(scope.project_revision, "INVALID_PREVIEW_REVISION"),
    },
    sourceBaselineId: requiredText(value.source_baseline_id, "INVALID_PREVIEW_SOURCE"),
    targetBaselineId: requiredText(value.target_baseline_id, "INVALID_PREVIEW_TARGET"),
    addedActivityIds: requiredStringArray(value.added_activity_ids, "INVALID_PREVIEW_ADDED"),
    updatedActivityIds: requiredStringArray(value.updated_activity_ids, "INVALID_PREVIEW_UPDATED"),
    removedActivityIds: requiredStringArray(value.removed_activity_ids, "INVALID_PREVIEW_REMOVED"),
    unchangedActivityIds: requiredStringArray(
      value.unchanged_activity_ids,
      "INVALID_PREVIEW_UNCHANGED"
    ),
  };
}

function parseUpdateApply(value: unknown): BaselineUpdateApplyResult {
  if (!isRecord(value)) throw new Error("INVALID_APPLY_RESPONSE");
  if (value.kind !== "p6_baseline_update_apply") throw new Error("INVALID_APPLY_KIND");
  const scope = value.scope;
  if (!isRecord(scope)) throw new Error("INVALID_APPLY_SCOPE");
  const baseline = value.baseline;
  if (!isRecord(baseline)) throw new Error("INVALID_APPLY_BASELINE");
  return {
    kind: "p6_baseline_update_apply",
    scope: {
      tenantId: requiredText(scope.tenant_id, "INVALID_APPLY_TENANT"),
      projectId: requiredText(scope.project_id, "INVALID_APPLY_PROJECT"),
      projectRevision: requiredNumber(scope.project_revision, "INVALID_APPLY_REVISION"),
    },
    sourceBaselineId: requiredText(value.source_baseline_id, "INVALID_APPLY_SOURCE"),
    baseline: {
      baselineId: requiredText(baseline.baseline_id, "INVALID_APPLY_BASELINE_ID"),
      name: requiredText(baseline.name, "INVALID_APPLY_BASELINE_NAME"),
      baselineType: requiredText(baseline.baseline_type, "INVALID_APPLY_BASELINE_TYPE"),
      sourceRevision: requiredNumber(baseline.source_revision, "INVALID_APPLY_BASELINE_REVISION"),
      createdAt: requiredText(baseline.created_at, "INVALID_APPLY_BASELINE_TIME"),
    },
    addedActivityIds: requiredStringArray(value.added_activity_ids, "INVALID_APPLY_ADDED"),
    updatedActivityIds: requiredStringArray(value.updated_activity_ids, "INVALID_APPLY_UPDATED"),
    removedActivityIds: requiredStringArray(value.removed_activity_ids, "INVALID_APPLY_REMOVED"),
    unchangedActivityIds: requiredStringArray(
      value.unchanged_activity_ids,
      "INVALID_APPLY_UNCHANGED"
    ),
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requiredText(value: unknown, error: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(error);
  return value;
}

function requiredNumber(value: unknown, error: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) throw new Error(error);
  return value;
}

function requiredStringArray(value: unknown, error: string): readonly string[] {
  if (!Array.isArray(value)) throw new Error(error);
  const result: string[] = [];
  for (const item of value) {
    if (typeof item !== "string" || !item.trim()) throw new Error(error);
    result.push(item);
  }
  return result;
}

export async function loadBaselineSummary(
  transport: ApiTransport,
  context: ProjectContext
): Promise<ApiResult<BaselineSummary>> {
  const result = await transport.get<unknown>(projectPath(context, "/p6/baselines/summary"), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseSummary(result.data) };
  } catch (error) {
    return { ok: false, error: { code: "INVALID_SUMMARY_RESPONSE", retryable: false, message_key: "error.summary.invalid", available_actions: [] } };
  }
}

export async function loadBaselineRoleHistory(
  transport: ApiTransport,
  context: ProjectContext,
  role: BaselineRole
): Promise<ApiResult<BaselineRoleHistory>> {
  const result = await transport.get<unknown>(
    projectPath(context, `/p6/baselines/roles/${encodeURIComponent(role)}/history`),
    context
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseHistory(result.data) };
  } catch (error) {
    return { ok: false, error: { code: "INVALID_HISTORY_RESPONSE", retryable: false, message_key: "error.history.invalid", available_actions: [] } };
  }
}

export async function assignBaselineRole(
  transport: ApiTransport,
  context: ProjectContext,
  input: BaselineAssignInput
): Promise<ApiResult<BaselineRoleAssignment>> {
  const result = await transport.post<
    { contract_version: string; role: BaselineRole; expected_revision: number; replace: boolean },
    unknown
  >(
    projectPath(context, `/p6/baselines/${encodeURIComponent(input.baselineId)}/assign`),
    {
      contract_version: BASELINE_ASSIGNMENT_API_VERSION,
      role: input.role,
      expected_revision: input.expectedRevision,
      replace: input.replace,
    },
    context
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (!isRecord(payload)) {
    return { ok: false, error: { code: "INVALID_ASSIGNMENT_RESPONSE", retryable: false, message_key: "error.assignment.invalid", available_actions: [] } };
  }
  const assignment = payload.assignment;
  if (!isRecord(assignment)) {
    return { ok: false, error: { code: "INVALID_ASSIGNMENT_ENTRY", retryable: false, message_key: "error.assignment.entry", available_actions: [] } };
  }
  try {
    return {
      ok: true,
      data: {
        role: input.role,
        baselineId: requiredText(assignment.baseline_id, "INVALID_ASSIGNMENT_BASELINE_ID"),
        name: requiredText(assignment.name, "INVALID_ASSIGNMENT_NAME"),
        baselineType: requiredText(assignment.baseline_type, "INVALID_ASSIGNMENT_TYPE"),
        assignedAt: requiredText(assignment.assigned_at, "INVALID_ASSIGNMENT_TIME"),
        assignedBy: requiredText(assignment.assigned_by, "INVALID_ASSIGNMENT_USER"),
      },
    };
  } catch (error) {
    return { ok: false, error: { code: "INVALID_ASSIGNMENT_RESPONSE", retryable: false, message_key: "error.assignment.invalid", available_actions: [] } };
  }
}

export async function previewBaselineUpdate(
  transport: ApiTransport,
  context: ProjectContext,
  input: BaselineUpdatePreviewInput
): Promise<ApiResult<BaselineUpdatePreview>> {
  const result = await transport.post<
    {
      contract_version: string;
      expected_revision: number;
      target_baseline_id: string;
      selection: { fields: readonly string[]; add_new_activities: boolean; remove_missing_activities: boolean };
    },
    unknown
  >(
    projectPath(
      context,
      `/p6/baselines/${encodeURIComponent(input.sourceBaselineId)}/update/preview`
    ),
    {
      contract_version: BASELINE_UPDATE_API_VERSION,
      expected_revision: input.expectedRevision,
      target_baseline_id: input.targetBaselineId,
      selection: {
        fields: input.selection.fields ?? [],
        add_new_activities: input.selection.addNewActivities ?? false,
        remove_missing_activities: input.selection.removeMissingActivities ?? false,
      },
    },
    context
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseUpdatePreview(result.data) };
  } catch (error) {
    return { ok: false, error: { code: "INVALID_PREVIEW_RESPONSE", retryable: false, message_key: "error.preview.invalid", available_actions: [] } };
  }
}

export async function applyBaselineUpdate(
  transport: ApiTransport,
  context: ProjectContext,
  input: BaselineUpdateApplyInput
): Promise<ApiResult<BaselineUpdateApplyResult>> {
  const result = await transport.post<
    {
      contract_version: string;
      expected_revision: number;
      target_baseline_id: string;
      target_name: string;
      baseline_type: string;
      selection: { fields: readonly string[]; add_new_activities: boolean; remove_missing_activities: boolean };
    },
    unknown
  >(
    projectPath(
      context,
      `/p6/baselines/${encodeURIComponent(input.sourceBaselineId)}/update/apply`
    ),
    {
      contract_version: BASELINE_UPDATE_API_VERSION,
      expected_revision: input.expectedRevision,
      target_baseline_id: input.targetBaselineId,
      target_name: input.targetName,
      baseline_type: input.baselineType,
      selection: {
        fields: input.selection.fields ?? [],
        add_new_activities: input.selection.addNewActivities ?? false,
        remove_missing_activities: input.selection.removeMissingActivities ?? false,
      },
    },
    context
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseUpdateApply(result.data) };
  } catch (error) {
    return { ok: false, error: { code: "INVALID_APPLY_RESPONSE", retryable: false, message_key: "error.apply.invalid", available_actions: [] } };
  }
}
