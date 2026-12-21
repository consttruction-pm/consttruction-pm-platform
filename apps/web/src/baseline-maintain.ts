/**
 * Client API for baseline assignment, conversion and update routes.
 *
 * These routes were composed only in the preview runtime until the server-side
 * mount (commit b38386366). The summary shows which baselines are assigned to
 * the project, primary, secondary and tertiary roles (Help p. 535); assign
 * binds a baseline to a role; history lists the assignment audit trail; update
 * preview/apply writes a new baseline window from the current project state.
 *
 * Ch. 11 printed p. 11 of 31 gives the Project Baseline field a second answer — "select the current
 * project" — which arrives here as a slot of kind `CURRENT_PROJECT` carrying no baseline id, so every
 * parse below reads the payload keys the register actually sends (`P6BaselineRoleAssignment`'s and
 * `P6BaselineRoleSummaryEntry`'s `to_payload`) and leaves an unstated one null.
 *
 * Delete a stored baseline (ch. 4 "Creating Baselines" printed p. 11 of 61, and the user guide's same
 * procedure printed p. 9 of 54) is the one write the register was missing: the snapshot is addressed
 * in the path, the verb carries the intent, and Help's note — an active baseline cannot be deleted —
 * is `baselineDeleteRefusal`'s precondition as well as the route's.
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

/**
 * The two answers ch. 11 printed p. 11 of 31 gives the Project Baseline field: pick a stored
 * baseline, or "select the current project". The assignment register stores the same pair in
 * `p6_baseline_role_assignment.source_kind` (`p6_baseline_assignment.BASELINE_SOURCE_*`), and a
 * CURRENT_PROJECT slot has no snapshot to name — which is why the fields below are nullable instead
 * of every slot claiming a baseline id.
 */
export type BaselineSourceKind = "BASELINE" | "CURRENT_PROJECT";

export const BASELINE_SOURCE_KINDS: readonly BaselineSourceKind[] = [
  "BASELINE",
  "CURRENT_PROJECT",
];

/**
 * Help offers the live-project answer for one slot only: the Project Baseline field. The server
 * refuses it elsewhere (`BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED`, checked at the boundary in
 * `P6BaselineRoleAssignment.validate`), so the dialog hides the choice rather than offering a
 * selection the route would reject.
 */
export const BASELINE_CURRENT_SOURCE_ROLES: readonly BaselineRole[] = ["PROJECT"];

/**
 * The select's sentinel for the field's second choice. It is deliberately not a baseline id: the
 * client maps it to the role-addressed route before anything reaches the network, so a request can
 * never look like a snapshot called "CURRENT".
 */
export const BASELINE_CURRENT_PROJECT_VALUE = "__current_project__";

export const BASELINE_SOURCE_LABELS: Record<BaselineSourceKind, { en: string; fa: string }> = {
  BASELINE: { en: "Baseline", fa: "مبنای ذخیره‌شده" },
  CURRENT_PROJECT: { en: "Current Project", fa: "پروژهٔ فعلی" },
};

export type BaselineRoleAssignment = {
  role: BaselineRole;
  /** Which of the field's two answers the slot holds (the payload's `source_kind`). */
  sourceKind: BaselineSourceKind;
  /** The snapshot named by the slot; null for the live project, or for a slot left dangling. */
  baselineId: string | null;
  name: string | null;
  baselineType: string | null;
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
  sourceKind: BaselineSourceKind;
  baselineId: string | null;
  assignedAt: string;
  assignedBy: string;
  previousBaselineId: string | null;
  /** Null when the slot this row replaced had nothing before it. */
  previousSourceKind: BaselineSourceKind | null;
  /**
   * The register stores a history row, not a verb: `P6BaselineRoleAssignment.to_payload` has no
   * `action` key, so a real answer leaves this null and the dialog says what the row does state —
   * whether the slot had something before it (`baseline-dialogs.ts`).
   */
  action: string | null;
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
  /**
   * The snapshot to store, or null for the field's second choice. A `BASELINE` assign must name one:
   * the server reads an empty id as `INVALID_BASELINE_ID` rather than guessing.
   */
  baselineId: string | null;
  expectedRevision: number;
  replace: boolean;
  /** Omitted means the snapshot choice, which is every assign this dialog made before ch. 11 p. 11. */
  sourceKind?: BaselineSourceKind;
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

/**
 * The slot's two table cells, said once so the summary table, the Assign dialog's replace warning and
 * the History rows cannot drift apart. A live-project slot has no id to print, so its id cell is the
 * register's own em dash; its name cell carries the choice's label rather than an invented baseline.
 */
export function baselineSlotSubject(assignment: BaselineRoleAssignment): { en: string; fa: string } {
  if (assignment.sourceKind === "CURRENT_PROJECT") return { en: "—", fa: "—" };
  if (assignment.baselineId) return { en: assignment.baselineId, fa: assignment.baselineId };
  return { en: "Unresolved baseline", fa: "مبنای نامشخص" };
}

export function baselineSlotName(assignment: BaselineRoleAssignment): { en: string; fa: string } {
  if (assignment.sourceKind === "CURRENT_PROJECT") return BASELINE_SOURCE_LABELS.CURRENT_PROJECT;
  if (assignment.name) return { en: assignment.name, fa: assignment.name };
  // A BASELINE slot with no name is one whose snapshot row is no longer in the dictionary: the
  // summary still reports the assignment, so the dialog says what is missing instead of a blank.
  return { en: "Baseline not in the dictionary", fa: "مبنا در فرهنگ مبناها نیست" };
}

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
      const sourceKind = sourceKindOf(entry.source_kind, "INVALID_ASSIGNMENT_SOURCE_KIND");
      const baselineId = optionalText(entry.baseline_id, "INVALID_ASSIGNMENT_BASELINE_ID");
      if (sourceKind === "CURRENT_PROJECT" && baselineId !== null) {
        // The live-project slot has no snapshot to point at; a payload that says both is a register
        // this client cannot describe honestly, and the service refuses writing one
        // (`BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN`).
        throw new Error("INVALID_ASSIGNMENT_SOURCE_KIND");
      }
      parsed[role] = {
        role,
        sourceKind,
        // `P6BaselineRoleSummaryEntry.to_payload` nulls the snapshot fields for a live-project slot
        // and for a stored slot whose baseline row is gone, so both are read as optional here.
        baselineId,
        name: optionalText(entry.name, "INVALID_ASSIGNMENT_NAME"),
        baselineType: optionalText(entry.baseline_type, "INVALID_ASSIGNMENT_TYPE"),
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
      sourceKind: sourceKindOf(item.source_kind, "INVALID_HISTORY_SOURCE_KIND"),
      // A history row for the live-project choice stores no snapshot id
      // (`P6BaselineRoleAssignment.to_payload` sends `baseline_id: null`).
      baselineId: optionalText(item.baseline_id, "INVALID_HISTORY_BASELINE_ID"),
      assignedAt: requiredText(item.assigned_at, "INVALID_HISTORY_TIME"),
      assignedBy: requiredText(item.assigned_by, "INVALID_HISTORY_USER"),
      previousBaselineId: optionalText(item.previous_baseline_id, "INVALID_HISTORY_PREVIOUS_ID"),
      previousSourceKind: previousSourceKindOf(
        item.previous_source_kind,
        "INVALID_HISTORY_PREVIOUS_SOURCE_KIND"
      ),
      action: optionalText(item.action, "INVALID_HISTORY_ACTION"),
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

function optionalText(value: unknown, error: string): string | null {
  if (value === null || value === undefined) return null;
  return requiredText(value, error);
}

/**
 * The slot's kind as the register states it.
 *
 * A row written before the source columns existed carries no `source_kind`, and the server reads that
 * absence as a snapshot (`p6_baseline_assignment._from_row` defaults it to `BASELINE`). The client
 * defaults the same way so an old register still lists its slots; a value outside the two kinds is
 * refused rather than renamed to the nearest known one.
 */
function sourceKindOf(value: unknown, error: string): BaselineSourceKind {
  if (value === null || value === undefined) return "BASELINE";
  if (typeof value !== "string" || !BASELINE_SOURCE_KINDS.includes(value as BaselineSourceKind)) {
    throw new Error(error);
  }
  return value as BaselineSourceKind;
}

function previousSourceKindOf(value: unknown, error: string): BaselineSourceKind | null {
  if (value === null || value === undefined) return null;
  return sourceKindOf(value, error);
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

/**
 * The rule the boundary applies before it stores anything, stated here so the dialog cannot send a
 * request the register would reject: only the Project Baseline field takes the live-project answer
 * (`BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED`), and that answer carries no snapshot id
 * (`BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN`). Both codes are the server's own, so a refusal in
 * the browser reads the same as one from the route.
 */
export function baselineAssignRefusal(
  input: BaselineAssignInput
): string | null {
  const kind = input.sourceKind ?? "BASELINE";
  if (kind === "CURRENT_PROJECT") {
    if (!BASELINE_CURRENT_SOURCE_ROLES.includes(input.role)) {
      return "BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED";
    }
    if (input.baselineId !== null && input.baselineId !== "") {
      return "BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN";
    }
    return null;
  }
  if (typeof input.baselineId !== "string" || !input.baselineId.trim()) {
    return "INVALID_BASELINE_ID";
  }
  return null;
}

/**
 * One select's value as an assign input. Help's field offers both answers from one control, so the
 * live-project sentinel becomes a source kind here rather than travelling to the network as though a
 * snapshot were called `__current_project__`.
 */
export function baselineAssignInput(
  role: BaselineRole,
  selected: string,
  expectedRevision: number,
  replace: boolean
): BaselineAssignInput {
  return selected === BASELINE_CURRENT_PROJECT_VALUE
    ? { role, baselineId: null, expectedRevision, replace, sourceKind: "CURRENT_PROJECT" }
    : { role, baselineId: selected, expectedRevision, replace };
}

export async function assignBaselineRole(
  transport: ApiTransport,
  context: ProjectContext,
  input: BaselineAssignInput
): Promise<ApiResult<BaselineRoleAssignment>> {
  const refusal = baselineAssignRefusal(input);
  if (refusal) {
    return {
      ok: false,
      error: { code: refusal, retryable: false, message_key: "error.assignment.invalid", available_actions: [] },
    };
  }
  const liveProject = (input.sourceKind ?? "BASELINE") === "CURRENT_PROJECT";
  // A snapshot is addressed by its id; the live project is addressed by its slot, because there is
  // no stored row to point at. The two grammars are the route's, not a client preference.
  const path = liveProject
    ? projectPath(context, `/p6/baselines/roles/${encodeURIComponent(input.role)}/assign`)
    : projectPath(context, `/p6/baselines/${encodeURIComponent(String(input.baselineId))}/assign`);
  const result = await transport.post<
    {
      contract_version: string;
      role?: BaselineRole;
      source_kind?: string;
      expected_revision: number;
      replace: boolean;
    },
    unknown
  >(
    path,
    {
      contract_version: BASELINE_ASSIGNMENT_API_VERSION,
      // The role-addressed path already names the slot; only the snapshot body carries it.
      ...(liveProject ? { source_kind: "CURRENT_PROJECT" } : { role: input.role }),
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
    const sourceKind = sourceKindOf(assignment.source_kind, "INVALID_ASSIGNMENT_SOURCE_KIND");
    const baselineId = optionalText(assignment.baseline_id, "INVALID_ASSIGNMENT_BASELINE_ID");
    if (sourceKind === "CURRENT_PROJECT" && baselineId !== null) {
      throw new Error("INVALID_ASSIGNMENT_SOURCE_KIND");
    }
    return {
      ok: true,
      data: {
        role: input.role,
        sourceKind,
        baselineId,
        // The assignment payload is the stored row, not the resolved slot: `to_payload` has no name
        // or type, so neither is invented here. The dialog re-reads the summary for those.
        name: optionalText(assignment.name, "INVALID_ASSIGNMENT_NAME"),
        baselineType: optionalText(assignment.baseline_type, "INVALID_ASSIGNMENT_TYPE"),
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

/**
 * The contract the delete route answers on (`p6_baseline_delete.P6_BASELINE_DELETE_API_VERSION`).
 */
export const BASELINE_DELETE_API_VERSION = "p6-baseline-delete.v1";

/**
 * Help's own list of what makes a baseline "active": primary, secondary or tertiary in the Assign
 * Baselines dialog. The Project Baseline slot is deliberately absent — ch. 4 printed p. 11 of 61
 * names only those three, and `p6_baseline_delete.ACTIVE_BASELINE_ROLES` is the server's copy of the
 * same sentence, so a refusal here and a refusal there read the same.
 */
export const BASELINE_ACTIVE_DELETE_ROLES: readonly BaselineRole[] = [
  "PRIMARY",
  "SECONDARY",
  "TERTIARY",
];

/** What one successful Delete removed, as the route reports it. */
export type BaselineDeleteReceipt = {
  baselineId: string;
  name: string;
  baselineType: string;
  sourceRevision: number;
  activitiesDeleted: number;
  rollupRowsCleared: number;
};

function parseDeleteReceipt(value: unknown): BaselineDeleteReceipt {
  if (!isRecord(value)) throw new Error("INVALID_DELETE_RESPONSE");
  if (value.kind !== "p6_baseline_deleted") throw new Error("INVALID_DELETE_RESPONSE");
  return {
    baselineId: requiredText(value.baseline_id, "INVALID_DELETE_RESPONSE"),
    name: requiredText(value.name, "INVALID_DELETE_RESPONSE"),
    baselineType: requiredText(value.baseline_type, "INVALID_DELETE_RESPONSE"),
    sourceRevision: requiredNumber(value.source_revision, "INVALID_DELETE_RESPONSE"),
    activitiesDeleted: requiredNumber(value.activities_deleted, "INVALID_DELETE_RESPONSE"),
    rollupRowsCleared: requiredNumber(value.rollup_rows_cleared, "INVALID_DELETE_RESPONSE"),
  };
}

/**
 * The rule the route applies before it deletes anything, stated here so the register cannot offer a
 * Delete that is certain to fail: a baseline a comparison role names is active and undeletable. The
 * returned code is the server's (`BASELINE_ACTIVE_CANNOT_DELETE:<ROLE>`), so the row reads the same
 * whether the refusal came from the register's own data or from the response.
 *
 * The Project Baseline slot is not one of Help's three, but it is a real foreign key
 * (`p6_baseline_role_assignment.baseline_id → p6_baseline`), so `p6_baseline_delete` refuses it under
 * its own code rather than unassigning the project's own baseline. `p6_baseline_delete.PROJECT_BASELINE_ROLE`
 * is the server's copy of that name.
 */
export function baselineActiveRole(
  baselineId: string,
  summary: BaselineSummary | null
): BaselineRole | null {
  if (!summary) return null;
  for (const role of BASELINE_ACTIVE_DELETE_ROLES) {
    const assignment = summary.roles[role];
    if (assignment && assignment.baselineId === baselineId) return role;
  }
  return null;
}

export function baselineHeldByProjectSlot(
  baselineId: string,
  summary: BaselineSummary | null
): boolean {
  if (!summary) return false;
  const slot = summary.roles.PROJECT;
  return slot !== null && slot.baselineId === baselineId;
}

/**
 * Delete is a two-click command in Help — Delete, then Yes — so the confirmation step needs to know
 * the answer before it sends: an empty id never reaches the network, and a snapshot a slot names is
 * refused with the reason that blocks it rather than a generic error.
 */
export function baselineDeleteRefusal(
  baselineId: string,
  summary: BaselineSummary | null
): string | null {
  if (typeof baselineId !== "string" || !baselineId.trim()) return "BASELINE_DELETE_REQUEST_INVALID";
  const role = baselineActiveRole(baselineId, summary);
  if (role) return `BASELINE_ACTIVE_CANNOT_DELETE:${role}`;
  return baselineHeldByProjectSlot(baselineId, summary)
    ? "BASELINE_PROJECT_SLOT_IN_USE"
    : null;
}

export async function deleteBaseline(
  transport: ApiTransport,
  context: ProjectContext,
  input: { baselineId: string; expectedRevision: number; summary?: BaselineSummary | null }
): Promise<ApiResult<BaselineDeleteReceipt>> {
  const refusal = baselineDeleteRefusal(input.baselineId, input.summary ?? null);
  if (refusal) {
    return {
      ok: false,
      error: { code: refusal, retryable: false, message_key: "error.p6.baseline.conflict", available_actions: [] },
    };
  }
  if (typeof transport.delete !== "function") {
    return {
      ok: false,
      error: { code: "DELETE_TRANSPORT_UNAVAILABLE", retryable: false, message_key: "error.p6.baseline.invalid", available_actions: [] },
    };
  }
  const result = await transport.delete<
    { contract_version: string; expected_revision: number },
    unknown
  >(
    projectPath(context, `/p6/baselines/${encodeURIComponent(input.baselineId)}`),
    { contract_version: BASELINE_DELETE_API_VERSION, expected_revision: input.expectedRevision },
    context
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseDeleteReceipt(result.data) };
  } catch (error) {
    return {
      ok: false,
      error: { code: "INVALID_DELETE_RESPONSE", retryable: false, message_key: "error.p6.baseline.invalid", available_actions: [] },
    };
  }
}
