/**
 * P6 code dictionary reads (Edit > User Preferences > Application).
 *
 * The reference stores user-defined codes in two tables: the code definition
 * with its values and descriptions, and the assignment that attaches a value to
 * an owner such as an activity. CUBI exposes both through the canonical
 * /p6/codes and /p6/code-assignments endpoints, so this module only reads and
 * joins them; it never derives a code from an activity ID or invents a value
 * the project service did not return.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const P6_CODE_API_VERSION = "p6-code-api.v1";
export const P6_CODE_ASSIGNMENT_API_VERSION = "p6-code-assignment-api.v1";

/** One code value as the dictionary stores it. */
export type P6CodeDefinitionRecord = {
  codeId: string;
  name: string;
  subjectArea: string;
  values: readonly { valueId: string; value: string; description: string }[];
};

/** One code value attached to one owner. */
export type P6CodeAssignmentRecord = {
  codeId: string;
  valueId: string;
  ownerType: string;
  ownerId: string;
};

/** A dictionary row joined to the definition, ready for a code cell. */
export type ActivityCodeRow = {
  codeId: string;
  codeName: string;
  valueId: string;
  value: string;
  description: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: { code, retryable: false, message_key: "error.request.invalid", available_actions: [] },
  };
}

function text(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function codesPath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/codes`;
}

function assignmentsCollectionPath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/code-assignments`;
}

function assignmentsPath(context: ProjectContext, ownerId: string): string {
  return `${assignmentsCollectionPath(context)}`
    + `?owner_type=${encodeURIComponent("ACTIVITY")}&owner_id=${encodeURIComponent(ownerId)}`;
}

/** Parses the /p6/codes list contract; a malformed body throws so the caller reports it. */
export function parseP6CodeDefinitions(value: unknown): readonly P6CodeDefinitionRecord[] {
  if (!isRecord(value) || value.contract_version !== P6_CODE_API_VERSION || !Array.isArray(value.codes)) {
    throw new Error("INVALID_P6_CODE_LIST");
  }
  return value.codes.map((raw) => {
    if (!isRecord(raw) || raw.kind !== "p6_code" || !isRecord(raw.code)) throw new Error("INVALID_P6_CODE_LIST");
    const code = raw.code;
    const codeId = text(code.code_id).trim();
    if (!codeId) throw new Error("INVALID_P6_CODE_LIST");
    if (!Array.isArray(code.values)) throw new Error("INVALID_P6_CODE_LIST");
    const values = code.values.map((entry) => {
      if (!isRecord(entry)) throw new Error("INVALID_P6_CODE_LIST");
      const valueId = text(entry.value_id).trim();
      if (!valueId) throw new Error("INVALID_P6_CODE_LIST");
      return {
        valueId,
        value: text(entry.value) || valueId,
        description: text(entry.description),
      };
    });
    return { codeId, name: text(code.name) || codeId, subjectArea: text(code.subject_area), values };
  });
}

/** Parses the /p6/code-assignments list contract. */
export function parseP6CodeAssignments(value: unknown): readonly P6CodeAssignmentRecord[] {
  if (!isRecord(value) || value.contract_version !== P6_CODE_ASSIGNMENT_API_VERSION || !Array.isArray(value.assignments)) {
    throw new Error("INVALID_P6_CODE_ASSIGNMENT_LIST");
  }
  return value.assignments.map((raw) => {
    if (!isRecord(raw) || raw.kind !== "p6_code_assignment" || !isRecord(raw.assignment)) {
      throw new Error("INVALID_P6_CODE_ASSIGNMENT_LIST");
    }
    const assignment = raw.assignment;
    const codeId = text(assignment.code_id).trim();
    const valueId = text(assignment.value_id).trim();
    if (!codeId || !valueId) throw new Error("INVALID_P6_CODE_ASSIGNMENT_LIST");
    return {
      codeId,
      valueId,
      ownerType: text(assignment.owner_type),
      ownerId: text(assignment.owner_id),
    };
  });
}

/**
 * Joins assignments to their definitions for one activity. The service scopes
 * the assignment read by owner, so any row that still names a different owner
 * (an older runtime that ignores the filter) is dropped here rather than shown.
 */
export function joinActivityCodes(
  definitions: readonly P6CodeDefinitionRecord[],
  assignments: readonly P6CodeAssignmentRecord[],
  ownerIds: readonly string[],
): readonly ActivityCodeRow[] {
  const wanted = new Set(ownerIds.map((id) => id.trim()).filter(Boolean));
  const rows: ActivityCodeRow[] = [];
  for (const assignment of assignments) {
    if (wanted.size && !wanted.has(assignment.ownerId)) continue;
    const definition = definitions.find((item) => item.codeId === assignment.codeId);
    if (!definition) continue;
    const value = definition.values.find((item) => item.valueId === assignment.valueId);
    if (!value) continue;
    if (rows.some((row) => row.codeId === assignment.codeId && row.valueId === assignment.valueId)) continue;
    rows.push({
      codeId: definition.codeId,
      codeName: definition.name,
      valueId: value.valueId,
      value: value.value,
      description: value.description,
    });
  }
  return rows.sort((a, b) => a.codeName.localeCompare(b.codeName));
}

/**
 * Reads both code tables for one activity. A failure is returned as a failed
 * result so the details pane reports the transport code instead of claiming the
 * activity has no codes.
 */
export async function loadActivityCodes(
  transport: ApiTransport,
  context: ProjectContext,
  ownerIds: readonly string[],
): Promise<ApiResult<readonly ActivityCodeRow[]>> {
  const ids = ownerIds.map((id) => id.trim()).filter(Boolean);
  if (!ids.length) return localError("ACTIVITY_ID_REQUIRED");
  const [definitions, assignments] = await Promise.all([
    transport.get<unknown>(codesPath(context), context),
    transport.get<unknown>(assignmentsPath(context, ids[0]), context),
  ]);
  if (!definitions.ok) return definitions;
  if (!assignments.ok) return assignments;
  try {
    return {
      ok: true,
      data: joinActivityCodes(
        parseP6CodeDefinitions(definitions.data),
        parseP6CodeAssignments(assignments.data),
        ids,
      ),
    };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_P6_CODE_LIST");
  }
}

/**
 * Reads the dictionary itself, which is what the Assign editor lists. It is a
 * separate read from the joined rows because a code with no assignment on this
 * activity must still be offered.
 */
export async function loadCodeDictionary(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<readonly P6CodeDefinitionRecord[]>> {
  const result = await transport.get<unknown>(codesPath(context), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseP6CodeDefinitions(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_P6_CODE_LIST");
  }
}

/**
 * Defines a new project activity code with its first value (Help v26 pp.23-26,
 * "Defining Project Activity Codes and Values"). The project service owns id
 * uniqueness and revision; the client only sends the stored facts and names the
 * project as the scope, so a created code is the same dictionary row every
 * activity reads.
 */
export async function createActivityCodeDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  input: {
    codeId: string;
    name: string;
    subjectArea?: string;
    valueId: string;
    value: string;
    description?: string;
  },
): Promise<ApiResult<unknown>> {
  const codeId = input.codeId.trim();
  const name = input.name.trim();
  const valueId = input.valueId.trim();
  const value = input.value.trim();
  if (!codeId || !name || !valueId || !value) {
    return localError("P6_CODE_DEFINITION_FIELDS_REQUIRED");
  }
  const result = await transport.post<Record<string, unknown>, unknown>(
    codesPath(context),
    {
      code_id: codeId,
      name,
      subject_area: (input.subjectArea ?? "ACTIVITY").trim() || "ACTIVITY",
      scope_kind: "PROJECT",
      scope_key: context.project_id,
      values: [
        {
          value_id: valueId,
          value,
          description: (input.description ?? "").trim() || null,
        },
      ],
    },
    context,
    crypto.randomUUID(),
  );
  if (!result.ok) return result;
  return { ok: true, data: result.data };
}

/** Attaches one existing code value to one activity. */export async function saveActivityCode(
  transport: ApiTransport,
  context: ProjectContext,
  input: { codeId: string; valueId: string; ownerId: string },
): Promise<ApiResult<unknown>> {
  const codeId = input.codeId.trim();
  const valueId = input.valueId.trim();
  const ownerId = input.ownerId.trim();
  if (!codeId || !valueId || !ownerId) return localError("P6_CODE_ASSIGNMENT_FIELDS_REQUIRED");
  const result = await transport.post<Record<string, unknown>, unknown>(
    assignmentsCollectionPath(context),
    { code_id: codeId, value_id: valueId, owner_type: "ACTIVITY", owner_id: ownerId, metadata: {} },
    context,
    crypto.randomUUID(),
  );
  if (!result.ok) return result;
  return { ok: true, data: result.data };
}

/**
 * Detaches one code value from one activity (Help v26 p.145 "Remove activity codes
 * and values from activities"). The removal names the full key, and the caller
 * reloads the assignment read afterwards, so the table can only report a row as
 * gone once the project service agrees it is gone.
 */
export async function removeActivityCode(
  transport: ApiTransport,
  context: ProjectContext,
  input: { codeId: string; valueId: string; ownerId: string },
): Promise<ApiResult<{ removed: boolean }>> {
  const codeId = input.codeId.trim();
  const valueId = input.valueId.trim();
  const ownerId = input.ownerId.trim();
  if (!codeId || !valueId || !ownerId) return localError("P6_CODE_ASSIGNMENT_FIELDS_REQUIRED");
  if (!transport.delete) return localError("TRANSPORT_DELETE_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    assignmentsCollectionPath(context),
    { code_id: codeId, value_id: valueId, owner_type: "ACTIVITY", owner_id: ownerId },
    context,
  );
  if (!result.ok) return result;
  const data = result.data;
  const removed = isRecord(data) && data.removed === true;
  return { ok: true, data: { removed } };
}

/**
 * Picks the text a code cell prints. The reference offers exactly two forms, so
 * an empty description falls back to the stored value instead of rendering a
 * blank cell.
 */
export function codeCellText(row: ActivityCodeRow, display: "value" | "description"): string {
  if (display === "description") return row.description.trim() || row.value;
  return row.value;
}
