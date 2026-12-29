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
  /** GLOBAL / PROJECT / EPS, the three scopes P6CodeDefinition.validate accepts. */
  scopeKind: string;
  scopeKey: string;
  /** D-745: absent only on a runtime that predates the colour, which paints Help's blue. */
  values: readonly { valueId: string; value: string; description: string; colour?: string }[];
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
        description: text(entry.description), colour: text(entry.colour),
      };
    });
    return {
      codeId,
      name: text(code.name) || codeId,
      subjectArea: text(code.subject_area),
      scopeKind: text(code.scope_kind),
      scopeKey: text(code.scope_key),
      values,
    };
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
 * Help's three dictionary windows address the same table through its
 * `subject_area` column, and the deployment stores that column with
 * inconsistent capitalisation (`preview/runtime.py:940` writes "activity",
 * `:1363` writes "ACTIVITY"), so the match is trimmed and case-folded on both
 * sides rather than compared to one spelling.
 */
export function codeSubjectAreaMatches(record: Pick<P6CodeDefinitionRecord, "subjectArea">, subjectArea: string): boolean {
  return record.subjectArea.trim().toLowerCase() === subjectArea.trim().toLowerCase();
}

/** One subject area's definitions, in the order the service returned them. */
export function filterCodesBySubjectArea(
  records: readonly P6CodeDefinitionRecord[],
  subjectArea: string,
): readonly P6CodeDefinitionRecord[] {
  return records.filter((record) => codeSubjectAreaMatches(record, subjectArea));
}

/**
 * Reads the dictionary itself, which is what the Assign editor lists. It is a
 * separate read from the joined rows because a code with no assignment on this
 * activity must still be offered. The dictionary windows pass the whole result
 * through `filterCodesBySubjectArea` for their list but keep the rest for
 * validation, since a code id is unique across areas.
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
 * Defines a new code in the project's dictionary (Help v26 pp.23-26,
 * "Defining Project, Resource, and Activity Codes"). The subject area and the
 * scope are the caller's, because Help's three menus differ: Enterprise >
 * Activity Codes stores global, project and EPS codes, and Enterprise >
 * Resource Codes / Project Codes are enterprise dictionaries. The project
 * service owns id uniqueness and revision; the client only sends the stored
 * facts, so a created code is the same dictionary row every window reads.
 */
export async function createCodeDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  input: {
    codeId: string;
    name: string;
    subjectArea: string;
    scopeKind?: "GLOBAL" | "PROJECT" | "EPS";
    scopeKey?: string;
    values: readonly { valueId: string; value: string; description?: string; colour?: string }[];
  },
): Promise<ApiResult<unknown>> {
  const codeId = input.codeId.trim();
  const name = input.name.trim();
  const subjectArea = input.subjectArea.trim();
  // P6CodeDefinition.validate rejects a blank SUBJECT_AREA (p6_code_repository.py:145-150),
  // so an empty area is refused here with a client code instead of a 400 round-trip.
  if (!codeId || !name || !subjectArea) return localError("P6_CODE_DEFINITION_FIELDS_REQUIRED");
  const values = input.values
    .map((entry) => ({
      valueId: entry.valueId.trim(),
      value: entry.value.trim(),
      description: (entry.description ?? "").trim(), colour: text(entry.colour).trim().toUpperCase(),
    }))
    .filter((entry) => entry.valueId !== "" && entry.value !== "");
  if (!values.length) return localError("P6_CODE_DEFINITION_FIELDS_REQUIRED");
  const seenIds = new Set<string>();
  const seenValues = new Set<string>();
  for (const entry of values) {
    // The service raises DUPLICATE_CODE_VALUE for a repeated id or a repeated
    // value inside one definition (p6_code_repository.py:153-160); the dialog
    // refuses the same pair before it sends it, so the operator sees which row
    // collided instead of a server code.
    if (seenIds.has(entry.valueId) || seenValues.has(entry.value)) return localError("DUPLICATE_CODE_VALUE");
    seenIds.add(entry.valueId);
    seenValues.add(entry.value);
  }
  const scopeKind = input.scopeKind ?? "PROJECT";
  const scopeKey = (input.scopeKey ?? "").trim() || context.project_id;
  const result = await transport.post<Record<string, unknown>, unknown>(
    codesPath(context),
    {
      code_id: codeId,
      name,
      subject_area: subjectArea,
      scope_kind: scopeKind,
      scope_key: scopeKey,
      values: values.map((entry) => ({
        value_id: entry.valueId,
        value: entry.value,
        description: entry.description || null, colour: entry.colour || null,
      })),
    },
    context,
    crypto.randomUUID(),
  );
  if (!result.ok) return result;
  return { ok: true, data: result.data };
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
  return createCodeDefinition(transport, context, {
    codeId: input.codeId,
    name: input.name,
    subjectArea: (input.subjectArea ?? "ACTIVITY").trim() || "ACTIVITY",
    scopeKind: "PROJECT",
    scopeKey: context.project_id,
    values: [{ valueId: input.valueId, value: input.value, description: input.description }],
  });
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

/**
 * The five subject areas whose Data Limits tree ceiling the separator can measure, one
 * row per server table entry (CODE_CEILING_KIND_FOR_SUBJECT_AREA at
 * src/construction_pm/p6_general_settings.py:172-178). `kind` is what the refusal prints
 * in its details and `limitKey` is the same field's name in AdminPreferences.dataLimits,
 * which workspace-administration.ts:291-295 keys camelCase off ADMIN_DATA_LIMIT_FIELDS.
 * Cost accounts are absent on purpose: that tree is measured by its parent links against
 * cost_account_levels, and a second measurement would refuse one write twice.
 */
export const CODE_CEILING_BY_SUBJECT_AREA: Readonly<
  Record<string, { kind: string; limitKey: string }>
> = {
  activity: { kind: "activity_code_levels", limitKey: "activityCodeLevels" },
  resource: { kind: "resource_code_levels", limitKey: "resourceCodeLevels" },
  project: { kind: "project_code_levels", limitKey: "projectCodeLevels" },
  assignment: { kind: "assignment_code_levels", limitKey: "assignmentCodeLevels" },
  role: { kind: "role_code_levels", limitKey: "roleCodeLevels" },
};

/** Which Data Limits field bounds this subject area's code tree, if any. */
export function codeCeilingFor(
  subjectArea: string,
): { kind: string; limitKey: string } | null {
  return CODE_CEILING_BY_SUBJECT_AREA[subjectArea.trim().toLowerCase()] ?? null;
}

/**
 * The ceiling the stored preferences row sets for one subject area, or null when the row
 * names no field for it or the tab left that field blank. An administrator can clear a
 * limit, and p6_data_limits.py treats null as "not stored" rather than zero, so a blank
 * cell must not read as a tree of no levels.
 */
export function codeCeilingValue(
  subjectArea: string,
  dataLimits: Record<string, number | null> | null | undefined,
): number | null {
  const field = codeCeilingFor(subjectArea);
  if (!field || !dataLimits) return null;
  return dataLimits[field.limitKey] ?? null;
}

/**
 * ADM-004d: the hierarchy one code value reaches under the administrator's separator.
 *
 * "The global code separator is the character that separates cost account and activity
 * codes to indicate hierarchy levels" (G57530-01 p. 38, ch. 14 printed p. 72). The
 * server measures the same way - GeneralSettings.code_segments splits the stored value
 * and code_depth counts the pieces, and p6_code_api.py sends that count to the ceiling -
 * so this is the client's reading of one rule, not a second opinion: with no separator
 * stored a value is one segment at level 1, and an empty piece between two characters
 * still counts as a level because the Help defines levels by the separator.
 */
export function codeHierarchy(
  value: string,
  separator: string,
): { readonly segments: readonly string[]; depth: number } {
  const text = (value ?? "").trim();
  if (!separator) return { segments: [text], depth: 1 };
  const segments = text.split(separator);
  return { segments, depth: Math.max(1, segments.length) };
}

/**
 * The colour a code value shows when nothing was chosen for it.
 *
 * "The color for each new activity code value defaults to blue" (G57535-02 p. 146,
 * engineering-v26 pages.txt:8092), and white is a decision rather than an absence: "To remove
 * color from an activity code value, launch the Color dialog box and assign the color white"
 * (p. 147, :8158-8159). The server holds the same two values (CODE_VALUE_COLOUR_DEFAULT and
 * CODE_VALUE_COLOUR_REMOVED at p6_code_repository.py:69-70), and a value stored before D-745
 * reads back with the default rather than with nothing (_values_from_json at :176-189), so a
 * window that reads a legacy row paints what the row means. A runtime whose server predates the
 * field answers no `colour` at all, which is the only case this constant covers on the client.
 */
export const P6_CODE_VALUE_COLOUR_DEFAULT = "#0000FF";
export const P6_CODE_VALUE_COLOUR_REMOVED = "#FFFFFF";

/** A colour the swatch may be painted with, or the default when the read carried none. */
export function codeValueColour(colour: string | undefined): string {
  const given = (colour ?? "").trim().toUpperCase();
  return /^#[0-9A-F]{6}$/.test(given) ? given : P6_CODE_VALUE_COLOUR_DEFAULT;
}

/**
 * Edits a stored code definition (Help G57535-02 p. 147: "Edit global activity codes",
 * "Edit global activity code values" and "Edit color of global activity code value",
 * engineering-v26 pages.txt:8102-8113, :8117-8128, :8132-8159).
 *
 * One call covers all three because the stored thing is one row: PUT /p6/codes/<code_id> carries
 * the definition the window wants the row to become, and the route answers with the same DTO a
 * create does (project_lifecycle_routes.py:11100-11162). The id rides in the path and in the body
 * because the service keys on the former and the record on the latter; naming a different row in
 * the body is refused on both sides rather than resolved by preference.
 *
 * The three identity columns are sent as the read returned them. They are not editable - a code
 * that moved between subject areas or scopes would orphan every assignment that points at it - so
 * an edit that changes one answers IMMUTABLE_CODE_IDENTITY by name (p6_code_repository.py:413-417)
 * and the window says which one. Values, in contrast, are replaced whole: Help's own procedure is
 * to add a row in the grid or change one, and the dictionary stores the list, not a diff.
 */
export async function updateCodeDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  input: {
    codeId: string;
    name: string;
    subjectArea: string;
    scopeKind: "GLOBAL" | "PROJECT" | "EPS";
    scopeKey: string;
    values: readonly { valueId: string; value: string; description?: string; colour?: string }[];
  },
): Promise<ApiResult<unknown>> {
  const codeId = input.codeId.trim();
  const name = input.name.trim();
  const subjectArea = input.subjectArea.trim();
  if (!codeId || !name || !subjectArea) return localError("P6_CODE_DEFINITION_FIELDS_REQUIRED");
  const values = input.values
    .map((entry) => ({
      valueId: entry.valueId.trim(), value: entry.value.trim(),
      description: (entry.description ?? "").trim(), colour: (entry.colour ?? "").trim().toUpperCase(),
    }))
    .filter((entry) => entry.valueId !== "" && entry.value !== "");
  if (!values.length) return localError("P6_CODE_DEFINITION_FIELDS_REQUIRED");
  const seenIds = new Set<string>();
  const seenValues = new Set<string>();
  for (const entry of values) {
    // The same pair rule createCodeDefinition applies, because the service raises
    // DUPLICATE_CODE_VALUE for either half (p6_code_repository.py:153-160).
    if (seenIds.has(entry.valueId) || seenValues.has(entry.value)) return localError("DUPLICATE_CODE_VALUE");
    seenIds.add(entry.valueId);
    seenValues.add(entry.value);
  }
  // A colour is a six-digit hex or nothing at all. The service refuses anything else with
  // INVALID_COLOUR (normalise_value_colour at p6_code_repository.py:109-128); naming it here keeps
  // a hand-edited field from costing a round trip, and "" stays "" so the server applies its own
  // default rather than the client guessing one.
  if (values.some((entry) => entry.colour !== "" && !/^#[0-9A-F]{6}$/.test(entry.colour))) {
    return localError("INVALID_CODE_VALUE_COLOUR");
  }
  if (!transport.put) return localError("TRANSPORT_PUT_UNSUPPORTED");
  const result = await transport.put<Record<string, unknown>, unknown>(
    `${codesPath(context)}/${encodeURIComponent(codeId)}`,
    {
      code_id: codeId,
      name,
      subject_area: subjectArea,
      scope_kind: input.scopeKind,
      scope_key: input.scopeKey,
      values: values.map((entry) => ({
        value_id: entry.valueId,
        value: entry.value,
        description: entry.description || null,
        colour: entry.colour || null,
      })),
    },
    context,
  );
  if (!result.ok) return result;
  return { ok: true, data: result.data };
}
