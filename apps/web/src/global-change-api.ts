/**
 * Typed client for the two Global Change contracts this deployment serves.
 *
 * * `p6-global-change-definitions.v1` — the specification register
 *   (`src/construction_pm/http/global_change_definition_routes.py`).
 *   Namespace `/api/projects/<project>/p6/global-change-definitions`.
 * * `p6-global-change-api.v1` — the preview / apply engine and its run history
 *   (`src/construction_pm/http/global_change_routes.py`).
 *   Namespace `/api/projects/<project>/p6/global-changes`.
 *
 * Conventions copied from `workspace-comparisons.ts` and `p6-interchange-api.ts`:
 * the request goes through the shared `ApiTransport` (never a private `fetch`),
 * every response is parsed fail-closed into frozen narrow types, and a shape the
 * server did not send becomes a stable local error code rather than `undefined`
 * spreading through the window.
 *
 * Three wire facts are load-bearing for the window and are stated here so the UI
 * cannot drift from them:
 *
 * 1. The list route accepts **only** `limit` (`_list` → `_limit`). There is no
 *    `q`, `search` or `name` parameter anywhere in the register's router, so
 *    `listDefinitions` sends `limit`, then filters the returned page by name in
 *    the browser and reports that it did (`query`, `page_size`).
 * 2. `/run-plan` reuses the register's single `revision` field for a *different*
 *    subject: for `PUT`/`DELETE`/`/availability` it is the specification's own
 *    revision, for `/run-plan` it is the **project** revision the window read,
 *    because the value is copied verbatim into every plan body as
 *    `expected_revision`. The two must never be interchanged.
 * 3. `DELETE` is not a kinded document: `_delete` parses a bare JSON body and
 *    reads only `revision` (or `?revision=`), so no `contract_version`/`kind`
 *    wrapper is sent there.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
  GLOBAL_CHANGE_ENGINE_API_VERSION,
  GLOBAL_CHANGE_LIST_LIMIT_DEFAULT,
  GLOBAL_CHANGE_LIST_LIMIT_MAX,
  GLOBAL_CHANGE_PREVIEW_LIMIT_MAX,
  GLOBAL_CHANGE_SUPPORTED_SUBJECT,
  availabilityDocument,
  copyDefinitionDocument,
  definitionDocument,
  runPlanDocument,
  runRecordDocument,
} from "./global-change-contract.js";
import type {
  GlobalChangeApplyRequest,
  GlobalChangeAssignment,
  GlobalChangeAssignmentOperator,
  GlobalChangeAssignmentValue,
  GlobalChangeAudience,
  GlobalChangeCondition,
  GlobalChangeConditionValue,
  GlobalChangeDefinitionInput,
  GlobalChangeErrorCode,
  GlobalChangeFilterOperator,
  GlobalChangeMatchMode,
  GlobalChangePreviewRequest,
  GlobalChangeRunRecordItem,
  GlobalChangeScalar,
  GlobalChangeStatementDraft,
  GlobalChangeSubject,
} from "./global-change-contract.js";

// One import surface for the window: the read side lives here, the documents and
// the error vocabulary in `global-change-contract.ts`.
export * from "./global-change-contract.js";

export type GlobalChangeStatement = Readonly<{
  position: number;
  subject: GlobalChangeSubject;
  digest: string;
  match: GlobalChangeMatchMode;
  conditions: readonly GlobalChangeCondition[];
  assignments: readonly GlobalChangeAssignment[];
}>;

export type GlobalChangeDefinitionSummary = Readonly<{
  definition_id: string;
  name: string;
  subject: string;
  revision: number;
  available_to: string;
  statement_count: number;
  updated_at: string;
  updated_by: string;
  owned: boolean;
}>;

export type GlobalChangeDefinition = Readonly<{
  contract_version: string;
  kind: "global_change_definition";
  definition_id: string;
  name: string;
  subject: string;
  revision: number;
  available_to: string;
  shared_with: string | null;
  created_at: string;
  updated_at: string;
  created_by: string;
  updated_by: string;
  statement_count: number;
  statements: readonly GlobalChangeStatement[];
  /** null when the register could not resolve an ownership answer for this row. */
  can_edit: boolean | null;
}>;

export type GlobalChangeDefinitionList = Readonly<{
  contract_version: string;
  kind: "global_change_definition_list";
  limit: number;
  /** Server page size before the browser-side name filter; see header note 1. */
  page_size: number;
  query: string | null;
  definitions: readonly GlobalChangeDefinitionSummary[];
}>;

export type GlobalChangeFieldSpec = Readonly<{
  name: string;
  kind: string;
  filterable: boolean;
  assignable: boolean;
  filter_operators: readonly string[];
  assignment_operators: readonly string[];
  enum_values: readonly string[] | null;
}>;

export type GlobalChangeCatalogue = Readonly<{
  contract_version: string;
  kind: string;
  subjects: readonly string[];
  subjects_named_in_help: readonly string[];
  available_to: readonly string[];
  default_available_to: string;
  max_statements: number;
  max_name_chars: number;
  fields: readonly GlobalChangeFieldSpec[];
  assignment_fields: readonly string[];
  enum_backed_fields: readonly string[];
  not_supported: Readonly<{
    else_assignments: boolean;
    text_concatenation: boolean;
    functions: readonly string[];
    blank_field_search: boolean;
    // CB-68: `row_selection_in_apply` is gone from the register's catalogue because apply now
    // takes the rows Help p.19 step 5 selects. The remaining keys stay declared even though
    // `parseCatalogue` can only read a boolean and the register serves reason strings.
  }>;
}>;

/** The preview and apply halves of one planned step, exactly as the register issued them. */
export type GlobalChangePlannedStep = Readonly<{
  position: number;
  digest: string;
  preview: Readonly<{ method: string; path: string; body: GlobalChangePreviewRequest }>;
  apply: Readonly<{ method: string; path: string; body: GlobalChangeApplyRequest }>;
}>;

export type GlobalChangeRunPlan = Readonly<{
  contract_version: string;
  kind: string;
  definition: GlobalChangeDefinitionSummary;
  plan_id: string;
  project_id: string;
  project_scoped: boolean;
  expected_revision: number;
  preview_limit: number;
  statements: readonly GlobalChangePlannedStep[];
  caveats: readonly string[];
}>;

export type GlobalChangePreviewRow = Readonly<{
  activity_id: string;
  label: string;
  before: Readonly<Record<string, string | null>>;
  after: Readonly<Record<string, string | null>>;
  record_revision: number;
}>;

export type GlobalChangePreview = Readonly<{
  contract_version: string;
  kind: "global_change_preview";
  run_id: string | null;
  preview_token: string;
  expires_at: string;
  project_revision: number;
  matched_count: number;
  unchanged_count: number;
  affected_count: number;
  rows: readonly GlobalChangePreviewRow[];
  truncated: boolean;
  unsupported: readonly string[];
}>;

export type GlobalChangeRunEntry = Readonly<{
  activity_id: string;
  before: Readonly<Record<string, string | null>>;
  after: Readonly<Record<string, string | null>>;
  previous_record_revision: number;
  new_record_revision: number;
}>;

export type GlobalChangeRun = Readonly<{
  contract_version: string;
  kind: string;
  run_id: string;
  status: string;
  actor: string;
  applied_at: string;
  project_revision_before: number;
  project_revision_after: number;
  plan_sha256: string;
  matched_count: number;
  unchanged_count: number;
  affected_count: number;
  entries: readonly GlobalChangeRunEntry[];
  /** Present only on `GET /<run_id>` and on an apply response. */
  plan: GlobalChangePreviewRequest | null;
  idempotency_key: string | null;
  replayed: boolean;
}>;

export type GlobalChangeRunList = Readonly<{
  contract_version: string;
  kind: "global_change_run_list";
  project_revision: number;
  runs: readonly GlobalChangeRun[];
}>;

export type GlobalChangeDeleted = Readonly<{
  contract_version: string;
  kind: "global_change_definition_deleted";
  definition_id: string;
  deleted: true;
}>;

/**
 * The register's answer to `/run-record`: what it folded the caller's report into.
 * No run table backs this -- `global_change_run` already holds the per-statement
 * truth -- so these four counts are the audit detail row the register wrote.
 */
export type GlobalChangeReceipt = Readonly<{
  kind: string;
  definition_id: string;
  plan_id: string;
  project_id: string | null;
  applied: number;
  failed: number;
  skipped: number;
  reported: number;
  run_ids: readonly string[];
}>;


function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: GlobalChangeErrorCode): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: "error.global_change.invalid_response",
      available_actions: ["refresh"],
    },
  };
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function requiredText(value: unknown): string | null {
  const raw = text(value);
  return raw === null || raw.trim() === "" ? null : raw;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function boolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function scalarValue(value: unknown): GlobalChangeScalar | null {
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return value;
  return null;
}

function conditionValue(value: unknown): GlobalChangeConditionValue | null {
  if (value === null) return null;
  if (Array.isArray(value)) {
    const items: GlobalChangeScalar[] = [];
    for (const item of value) {
      const scalar = scalarValue(item);
      if (scalar === null) return null;
      items.push(scalar);
    }
    return items;
  }
  return scalarValue(value);
}

/** The before/after cell maps the engine serializes as `str | None`. */
function valueMap(value: unknown): Readonly<Record<string, string | null>> | null {
  if (!isRecord(value)) return null;
  const out: Record<string, string | null> = {};
  for (const [key, item] of Object.entries(value)) {
    if (item !== null && typeof item !== "string") return null;
    out[key] = item === null ? null : item;
  }
  return Object.freeze(out);
}

const FILTER_OPERATORS: readonly string[] = [
  "equals", "not_equals", "in", "not_in",
  "less_than", "less_or_equal", "greater_than", "greater_or_equal",
  "before", "on_or_before", "after", "on_or_after", "is_true", "is_false",
  "contains", "not_contains",
];
const ASSIGNMENT_OPERATORS: readonly string[] = ["set", "add", "subtract", "add_days", "subtract_days", "replace_text"];

/** The find/replace pair `replace_text` carries, validated the way the server validates it. */
function replacementValue(value: unknown): { find: string; replace: string } | null {
  if (!isRecord(value)) return null;
  const keys = Object.keys(value).sort();
  if (keys.join(",") !== "find,replace") return null;
  if (typeof value.find !== "string" || typeof value.replace !== "string") return null;
  return { find: value.find, replace: value.replace };
}

function parseCondition(value: unknown): GlobalChangeCondition | null {
  if (!isRecord(value)) return null;
  const field = requiredText(value.field);
  const operator = text(value.operator);
  if (field === null || operator === null || !FILTER_OPERATORS.includes(operator)) return null;
  const held = "value" in value ? conditionValue(value.value) : null;
  if ("value" in value && value.value !== null && held === null) return null;
  return Object.freeze({
    field,
    operator: operator as GlobalChangeFilterOperator,
    value: held ?? null,
  });
}

function parseAssignment(value: unknown): GlobalChangeAssignment | null {
  if (!isRecord(value)) return null;
  const field = requiredText(value.field);
  const operator = text(value.operator);
  if (field === null || operator === null || !ASSIGNMENT_OPERATORS.includes(operator)) return null;
  const raw = value.value;
  if (operator === "replace_text") {
    // The find/replace pair is the only assignment operand that is not a value in the field's own
    // domain, so it is held in `replacement` and the row's scalar `value` stays empty.
    const pair = replacementValue(raw);
    if (pair === null) return null;
    return Object.freeze({
      field,
      operator: operator as GlobalChangeAssignmentOperator,
      value: null,
      replacement: Object.freeze(pair),
    });
  }
  if (raw !== null && raw !== undefined && scalarValue(raw) === null) return null;
  return Object.freeze({
    field,
    operator: operator as GlobalChangeAssignmentOperator,
    value: raw === undefined ? null : (raw as GlobalChangeAssignmentValue),
  });
}

/**
 * A stored statement arrives as `filter`/`action` blocks. The engine validates
 * `match` as `all|any`; a register row written before that vocabulary could be
 * narrower, so an unknown value keeps the row readable and the window states it.
 */
function parseStatement(value: unknown): GlobalChangeStatement | null {
  if (!isRecord(value)) return null;
  const position = integer(value.position);
  const subject = text(value.subject);
  const digest = text(value.digest);
  const filter = isRecord(value.filter) ? value.filter : null;
  const action = isRecord(value.action) ? value.action : null;
  if (position === null || subject === null || digest === null || filter === null || action === null) return null;
  if (!Array.isArray(filter.conditions) || !Array.isArray(action.assignments)) return null;
  const conditions = filter.conditions.map(parseCondition);
  if (conditions.some((condition) => condition === null)) return null;
  const assignments = action.assignments.map(parseAssignment);
  if (assignments.some((assignment) => assignment === null)) return null;
  const match = filter.match === "any" ? "any" : "all";
  return Object.freeze({
    position,
    subject: subject as GlobalChangeSubject,
    digest,
    match: match as GlobalChangeMatchMode,
    conditions: Object.freeze(conditions as GlobalChangeCondition[]),
    assignments: Object.freeze(assignments as GlobalChangeAssignment[]),
  });
}

function parseSummary(value: unknown): GlobalChangeDefinitionSummary | null {
  if (!isRecord(value)) return null;
  const definitionId = requiredText(value.definition_id);
  const name = requiredText(value.name);
  const subject = text(value.subject);
  const revision = integer(value.revision);
  const availableTo = text(value.available_to);
  const statementCount = integer(value.statement_count);
  const updatedAt = text(value.updated_at);
  const updatedBy = text(value.updated_by);
  const owned = boolean(value.owned);
  if (
    definitionId === null || name === null || subject === null || revision === null
    || availableTo === null || statementCount === null || updatedAt === null
    || updatedBy === null || owned === null
  ) return null;
  return Object.freeze({
    definition_id: definitionId,
    name,
    subject,
    revision,
    available_to: availableTo,
    statement_count: statementCount,
    updated_at: updatedAt,
    updated_by: updatedBy,
    owned,
  });
}

export function parseDefinition(value: unknown): GlobalChangeDefinition | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_DEFINITIONS_API_VERSION) return null;
  if (value.kind !== "global_change_definition") return null;
  const definitionId = requiredText(value.definition_id);
  const name = requiredText(value.name);
  const subject = text(value.subject);
  const revision = integer(value.revision);
  const availableTo = text(value.available_to);
  const createdAt = text(value.created_at);
  const updatedAt = text(value.updated_at);
  const createdBy = text(value.created_by);
  const updatedBy = text(value.updated_by);
  const statementCount = integer(value.statement_count);
  if (
    definitionId === null || name === null || subject === null || revision === null
    || availableTo === null || createdAt === null || updatedAt === null
    || createdBy === null || updatedBy === null || statementCount === null
  ) return null;
  if (value.shared_with !== null && typeof value.shared_with !== "string") return null;
  if (!Array.isArray(value.statements)) return null;
  const statements = value.statements.map(parseStatement);
  if (statements.some((statement) => statement === null)) return null;
  const canEdit = value.can_edit === null || value.can_edit === undefined ? null : boolean(value.can_edit);
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition",
    definition_id: definitionId,
    name,
    subject,
    revision,
    available_to: availableTo,
    shared_with: typeof value.shared_with === "string" ? value.shared_with : null,
    created_at: createdAt,
    updated_at: updatedAt,
    created_by: createdBy,
    updated_by: updatedBy,
    statement_count: statementCount,
    statements: Object.freeze(statements as GlobalChangeStatement[]),
    can_edit: canEdit,
  });
}

function parseDefinitionList(value: unknown): Omit<GlobalChangeDefinitionList, "page_size" | "query"> | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_DEFINITIONS_API_VERSION) return null;
  if (value.kind !== "global_change_definition_list") return null;
  const limit = integer(value.limit);
  if (limit === null || !Array.isArray(value.definitions)) return null;
  const definitions = value.definitions.map(parseSummary);
  if (definitions.some((definition) => definition === null)) return null;
  return {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_list",
    limit,
    definitions: Object.freeze(definitions as GlobalChangeDefinitionSummary[]),
  };
}

function parseFieldSpec(value: unknown): GlobalChangeFieldSpec | null {
  if (!isRecord(value)) return null;
  const name = requiredText(value.name);
  const kind = text(value.kind);
  const filterable = boolean(value.filterable);
  const assignable = boolean(value.assignable);
  if (name === null || kind === null || filterable === null || assignable === null) return null;
  const operators = (key: string): readonly string[] | null => {
    const raw = value[key];
    if (!Array.isArray(raw)) return null;
    return Object.freeze(raw.filter((entry): entry is string => typeof entry === "string"));
  };
  const filterOperators = operators("filter_operators");
  const assignmentOperators = operators("assignment_operators");
  if (filterOperators === null || assignmentOperators === null) return null;
  const enumValues = value.enum_values === null || value.enum_values === undefined
    ? null
    : Array.isArray(value.enum_values)
      ? Object.freeze(value.enum_values.filter((entry): entry is string => typeof entry === "string"))
      : null;
  return Object.freeze({
    name,
    kind,
    filterable,
    assignable,
    filter_operators: filterOperators,
    assignment_operators: assignmentOperators,
    enum_values: enumValues,
  });
}

export function parseCatalogue(value: unknown): GlobalChangeCatalogue | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_DEFINITIONS_API_VERSION) return null;
  const list = (key: string): readonly string[] | null => {
    const raw = value[key];
    if (!Array.isArray(raw)) return null;
    return Object.freeze(raw.filter((entry): entry is string => typeof entry === "string"));
  };
  const subjects = list("subjects");
  const subjectsNamedInHelp = list("subjects_named_in_help");
  const availableTo = list("available_to");
  const assignmentFields = list("assignment_fields");
  const enumBackedFields = list("enum_backed_fields");
  const defaultAvailableTo = text(value.default_available_to);
  const maxStatements = integer(value.max_statements);
  const maxNameChars = integer(value.max_name_chars);
  if (
    subjects === null || subjectsNamedInHelp === null || availableTo === null
    || assignmentFields === null || enumBackedFields === null || defaultAvailableTo === null
    || maxStatements === null || maxNameChars === null || !Array.isArray(value.fields)
  ) return null;
  const fields = value.fields.map(parseFieldSpec);
  if (fields.some((field) => field === null)) return null;
  const notSupported = isRecord(value.not_supported) ? value.not_supported : {};
  const strings = Array.isArray(notSupported.functions)
    ? Object.freeze(notSupported.functions.filter((entry): entry is string => typeof entry === "string"))
    : Object.freeze([] as string[]);
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: text(value.kind) ?? "",
    subjects,
    subjects_named_in_help: subjectsNamedInHelp,
    available_to: availableTo,
    default_available_to: defaultAvailableTo,
    max_statements: maxStatements,
    max_name_chars: maxNameChars,
    fields: Object.freeze(fields as GlobalChangeFieldSpec[]),
    assignment_fields: assignmentFields,
    enum_backed_fields: enumBackedFields,
    not_supported: Object.freeze({
      else_assignments: notSupported.else_assignments === true,
      text_concatenation: notSupported.text_concatenation === true,
      functions: strings,
      blank_field_search: notSupported.blank_field_search === true,
      // No `row_selection_in_apply`: CB-68 implemented Help p.19 step 5, and a client that kept
      // reading the retired flag would let a stale register re-add a ceiling the build has passed.
    }),
  });
}

function parsePreviewRequest(value: unknown): GlobalChangePreviewRequest | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_ENGINE_API_VERSION) return null;
  const subject = requiredText(value.subject);
  const expectedRevision = integer(value.expected_revision);
  const previewLimit = integer(value.preview_limit);
  const filter = isRecord(value.filter) ? value.filter : null;
  const action = isRecord(value.action) ? value.action : null;
  if (subject === null || expectedRevision === null || previewLimit === null || !filter || !action) return null;
  if (!Array.isArray(filter.conditions) || !Array.isArray(action.assignments)) return null;
  const conditions = filter.conditions.map(parseCondition);
  const assignments = action.assignments.map(parseAssignment);
  if (conditions.some((condition) => condition === null)) return null;
  if (assignments.some((assignment) => assignment === null)) return null;
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    subject,
    filter: Object.freeze({
      match: filter.match === "any" ? "any" : "all",
      conditions: Object.freeze(conditions as GlobalChangeCondition[]),
    }),
    action: Object.freeze({
      kind: text(action.kind) ?? "assign",
      assignments: Object.freeze(assignments as GlobalChangeAssignment[]),
    }),
    expected_revision: expectedRevision,
    preview_limit: previewLimit,
  });
}

function parsePlannedStep(value: unknown): GlobalChangePlannedStep | null {
  if (!isRecord(value)) return null;
  const position = integer(value.position);
  const digest = text(value.digest);
  const preview = isRecord(value.preview) ? value.preview : null;
  const apply = isRecord(value.apply) ? value.apply : null;
  if (position === null || digest === null || !preview || !apply) return null;
  const body = parsePreviewRequest(preview.body);
  const applyBody = isRecord(apply.body) ? apply.body : null;
  if (body === null || applyBody === null) return null;
  const token = requiredText(applyBody.preview_token);
  const idempotencyKey = requiredText(applyBody.idempotency_key);
  if (token === null || idempotencyKey === null) return null;
  return Object.freeze({
    position,
    digest,
    preview: Object.freeze({
      method: text(preview.method) ?? "POST",
      path: text(preview.path) ?? "",
      body,
    }),
    apply: Object.freeze({
      method: text(apply.method) ?? "POST",
      path: text(apply.path) ?? "",
      body: Object.freeze({
        contract_version: text(applyBody.contract_version) ?? GLOBAL_CHANGE_ENGINE_API_VERSION,
        kind: "global_change_apply" as const,
        preview_token: token,
        idempotency_key: idempotencyKey,
      }),
    }),
  });
}

export function parseRunPlan(value: unknown): GlobalChangeRunPlan | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_DEFINITIONS_API_VERSION) return null;
  if (value.kind !== "global_change_definition_run_plan") return null;
  const definition = parseSummary(value.definition);
  const planId = requiredText(value.plan_id);
  const projectId = requiredText(value.project_id);
  const projectScoped = boolean(value.project_scoped);
  const expectedRevision = integer(value.expected_revision);
  const previewLimit = integer(value.preview_limit);
  if (
    definition === null || planId === null || projectId === null || projectScoped === null
    || expectedRevision === null || previewLimit === null || !Array.isArray(value.statements)
  ) return null;
  const statements = value.statements.map(parsePlannedStep);
  if (statements.some((statement) => statement === null)) return null;
  const caveats = Array.isArray(value.caveats)
    ? Object.freeze(value.caveats.filter((entry): entry is string => typeof entry === "string"))
    : Object.freeze([] as string[]);
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: "global_change_definition_run_plan",
    definition,
    plan_id: planId,
    project_id: projectId,
    project_scoped: projectScoped,
    expected_revision: expectedRevision,
    preview_limit: previewLimit,
    statements: Object.freeze(statements as GlobalChangePlannedStep[]),
    caveats,
  });
}

export function parsePreview(value: unknown): GlobalChangePreview | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_ENGINE_API_VERSION) return null;
  if (value.kind !== "global_change_preview") return null;
  const token = requiredText(value.preview_token);
  const expiresAt = text(value.expires_at);
  const projectRevision = integer(value.project_revision);
  const matched = integer(value.matched_count);
  const unchanged = integer(value.unchanged_count);
  const affected = integer(value.affected_count);
  const truncated = boolean(value.truncated);
  if (
    token === null || expiresAt === null || projectRevision === null || matched === null
    || unchanged === null || affected === null || truncated === null || !Array.isArray(value.rows)
  ) return null;
  const rows = value.rows.map((entry): GlobalChangePreviewRow | null => {
    if (!isRecord(entry)) return null;
    const activityId = requiredText(entry.activity_id);
    const label = text(entry.label);
    const recordRevision = integer(entry.record_revision);
    const before = valueMap(entry.before);
    const after = valueMap(entry.after);
    if (activityId === null || label === null || recordRevision === null || !before || !after) return null;
    return Object.freeze({ activity_id: activityId, label, before, after, record_revision: recordRevision });
  });
  if (rows.some((row) => row === null)) return null;
  const unsupported = Array.isArray(value.unsupported)
    ? Object.freeze(value.unsupported.filter((entry): entry is string => typeof entry === "string"))
    : Object.freeze([] as string[]);
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_preview",
    run_id: text(value.run_id),
    preview_token: token,
    expires_at: expiresAt,
    project_revision: projectRevision,
    matched_count: matched,
    unchanged_count: unchanged,
    affected_count: affected,
    rows: Object.freeze(rows as GlobalChangePreviewRow[]),
    truncated,
    unsupported,
  });
}

export function parseRun(value: unknown): GlobalChangeRun | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_ENGINE_API_VERSION) return null;
  const runId = requiredText(value.run_id);
  const status = text(value.status);
  const actor = text(value.actor);
  const appliedAt = text(value.applied_at);
  const revisionBefore = integer(value.project_revision_before);
  const revisionAfter = integer(value.project_revision_after);
  const planSha = text(value.plan_sha256);
  const matched = integer(value.matched_count);
  const unchanged = integer(value.unchanged_count);
  const affected = integer(value.affected_count);
  if (
    runId === null || status === null || actor === null || appliedAt === null
    || revisionBefore === null || revisionAfter === null || planSha === null
    || matched === null || unchanged === null || affected === null || !Array.isArray(value.entries)
  ) return null;
  const entries = value.entries.map((entry): GlobalChangeRunEntry | null => {
    if (!isRecord(entry)) return null;
    const activityId = requiredText(entry.activity_id);
    const before = valueMap(entry.before);
    const after = valueMap(entry.after);
    const previous = integer(entry.previous_record_revision);
    const next = integer(entry.new_record_revision);
    if (activityId === null || !before || !after || previous === null || next === null) return null;
    return Object.freeze({
      activity_id: activityId,
      before,
      after,
      previous_record_revision: previous,
      new_record_revision: next,
    });
  });
  if (entries.some((entry) => entry === null)) return null;
  // Only the run-detail route and an apply response carry the plan itself.
  const plan = value.plan === undefined || value.plan === null ? null : parsePreviewRequest(value.plan);
  if (value.plan !== undefined && value.plan !== null && plan === null) return null;
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: text(value.kind) ?? "global_change_run",
    run_id: runId,
    status,
    actor,
    applied_at: appliedAt,
    project_revision_before: revisionBefore,
    project_revision_after: revisionAfter,
    plan_sha256: planSha,
    matched_count: matched,
    unchanged_count: unchanged,
    affected_count: affected,
    entries: Object.freeze(entries as GlobalChangeRunEntry[]),
    plan,
    idempotency_key: typeof value.idempotency_key === "string" ? value.idempotency_key : null,
    replayed: value.replayed === true,
  });
}

function parseRunList(value: unknown): GlobalChangeRunList | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_ENGINE_API_VERSION) return null;
  if (value.kind !== "global_change_run_list") return null;
  const projectRevision = integer(value.project_revision);
  if (projectRevision === null || !Array.isArray(value.runs)) return null;
  const runs = value.runs.map(parseRun);
  if (runs.some((run) => run === null)) return null;
  return Object.freeze({
    contract_version: GLOBAL_CHANGE_ENGINE_API_VERSION,
    kind: "global_change_run_list",
    project_revision: projectRevision,
    runs: Object.freeze(runs as GlobalChangeRun[]),
  });
}

/** Every read/write goes through this so a bad document never reaches the window as `null` fields. */
function load<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null ? fail<T>("INVALID_GLOBAL_CHANGE_RESPONSE") : { ok: true, data: parsed };
}

export function globalChangeDefinitionsPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/global-change-definitions`;
  return tail ? `${base}/${tail.replace(/^\//, "")}` : base;
}

export function globalChangeEnginePath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/global-changes`;
  return tail ? `${base}/${tail.replace(/^\//, "")}` : base;
}

/** The preview body a planned step carries, with the live project revision. */
export function previewBodyFromStep(step: GlobalChangePlannedStep, expectedRevision: number): GlobalChangePreviewRequest {
  return Object.freeze({
    ...step.preview.body,
    expected_revision: expectedRevision,
  });
}

export async function listDefinitions(
  transport: ApiTransport,
  context: ProjectContext,
  options: { limit?: number; q?: string } = {},
): Promise<ApiResult<GlobalChangeDefinitionList>> {
  const limit = Math.max(1, Math.min(options.limit ?? GLOBAL_CHANGE_LIST_LIMIT_DEFAULT, GLOBAL_CHANGE_LIST_LIMIT_MAX));
  const query = (options.q ?? "").trim();
  // Header note 1: the list route's query parser reads `limit` and nothing else,
  // so a `q` parameter would be silently ignored by the server. The filter runs
  // over the page the server returned and says so through `query`.
  const result = await transport.get<unknown>(
    `${globalChangeDefinitionsPath(context)}?limit=${limit}`,
    context,
  );
  const page = !result.ok
    ? null
    : parseDefinitionList(result.data);
  if (page === null) return result.ok ? fail("INVALID_GLOBAL_CHANGE_RESPONSE") : { ok: false, error: result.error };
  const needle = query.toLocaleLowerCase();
  const definitions = needle
    ? page.definitions.filter((definition) => definition.name.toLocaleLowerCase().includes(needle))
    : page.definitions;
  return {
    ok: true,
    data: Object.freeze({
      contract_version: page.contract_version,
      kind: page.kind,
      limit: page.limit,
      page_size: page.definitions.length,
      query: query || null,
      definitions: Object.freeze([...definitions]),
    }),
  };
}

export async function loadCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<GlobalChangeCatalogue>> {
  return load(
    await transport.get<unknown>(`${globalChangeDefinitionsPath(context)}/catalogue`, context),
    parseCatalogue,
  );
}

export async function openDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  definitionId: string,
): Promise<ApiResult<GlobalChangeDefinition>> {
  return load(
    await transport.get<unknown>(
      globalChangeDefinitionsPath(context, encodeURIComponent(definitionId)),
      context,
    ),
    parseDefinition,
  );
}

export async function createDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  input: GlobalChangeDefinitionInput,
): Promise<ApiResult<GlobalChangeDefinition>> {
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      globalChangeDefinitionsPath(context),
      definitionDocument(input),
      context,
    ),
    parseDefinition,
  );
}

/** A new revision of the whole document: the register has no partial statement edit. */
export async function updateDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  definitionId: string,
  input: GlobalChangeDefinitionInput,
  revision: number,
): Promise<ApiResult<GlobalChangeDefinition>> {
  if (!transport.put) return fail("TRANSPORT_UNAVAILABLE");
  return load(
    await transport.put<Record<string, unknown>, unknown>(
      globalChangeDefinitionsPath(context, encodeURIComponent(definitionId)),
      definitionDocument(input, { definitionId, revision }),
      context,
    ),
    parseDefinition,
  );
}

export async function copyDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  definitionId: string,
  name: string,
): Promise<ApiResult<GlobalChangeDefinition>> {
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      globalChangeDefinitionsPath(context, `${encodeURIComponent(definitionId)}/copy`),
      copyDefinitionDocument(name),
      context,
    ),
    parseDefinition,
  );
}

/**
 * Sets the audience. The all-users choice is the register's own `global.edit_global_change_definitions`
 * privilege: the client sends the request the route asks for and shows whatever
 * the server answers — it never asserts the privilege locally, and a refusal
 * leaves the stored audience untouched.
 */
export async function setDefinitionAvailability(
  transport: ApiTransport,
  context: ProjectContext,
  definitionId: string,
  input: { available_to: GlobalChangeAudience; shared_with?: string | null; revision: number },
): Promise<ApiResult<GlobalChangeDefinition>> {
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      globalChangeDefinitionsPath(context, `${encodeURIComponent(definitionId)}/availability`),
      availabilityDocument(input),
      context,
    ),
    parseDefinition,
  );
}

export async function planDefinitionRun(
  transport: ApiTransport,
  context: ProjectContext,
  definitionId: string,
  input: { projectRevision: number; previewLimit?: number },
): Promise<ApiResult<GlobalChangeRunPlan>> {
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      globalChangeDefinitionsPath(context, `${encodeURIComponent(definitionId)}/run-plan`),
      runPlanDocument(input.projectRevision, input.previewLimit),
      context,
    ),
    parseRunPlan,
  );
}

/** Header note 3: the delete body is a bare `{"revision": n}`, not a kinded document. */
export async function deleteDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  definitionId: string,
  revision: number,
): Promise<ApiResult<GlobalChangeDeleted>> {
  if (!transport.delete) return fail("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    globalChangeDefinitionsPath(context, encodeURIComponent(definitionId)),
    { revision },
    context,
  );
  if (!result.ok) return { ok: false, error: result.error };
  const data = result.data;
  if (
    !isRecord(data)
    || data.contract_version !== GLOBAL_CHANGE_DEFINITIONS_API_VERSION
    || data.kind !== "global_change_definition_deleted"
    || data.deleted !== true
    || requiredText(data.definition_id) === null
  ) return fail("INVALID_GLOBAL_CHANGE_RESPONSE");
  return {
    ok: true,
    data: Object.freeze({
      contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
      kind: "global_change_definition_deleted" as const,
      definition_id: data.definition_id as string,
      deleted: true as const,
    }),
  };
}

export async function previewStatement(
  transport: ApiTransport,
  context: ProjectContext,
  body: GlobalChangePreviewRequest,
): Promise<ApiResult<GlobalChangePreview>> {
  return load(
    await transport.post<GlobalChangePreviewRequest, unknown>(
      globalChangeEnginePath(context, "/preview"),
      body,
      context,
    ),
    parsePreview,
  );
}

export async function applyPreview(
  transport: ApiTransport,
  context: ProjectContext,
  body: GlobalChangeApplyRequest,
): Promise<ApiResult<GlobalChangeRun>> {
  return load(
    await transport.post<GlobalChangeApplyRequest, unknown>(
      globalChangeEnginePath(context),
      body,
      context,
    ),
    parseRun,
  );
}

export async function loadRuns(
  transport: ApiTransport,
  context: ProjectContext,
  limit = GLOBAL_CHANGE_LIST_LIMIT_DEFAULT,
): Promise<ApiResult<GlobalChangeRunList>> {
  const clamped = Math.max(1, Math.min(limit, GLOBAL_CHANGE_LIST_LIMIT_MAX));
  return load(
    await transport.get<unknown>(`${globalChangeEnginePath(context)}?limit=${clamped}`, context),
    parseRunList,
  );
}

export function parseRunReceipt(value: unknown): GlobalChangeReceipt | null {
  if (!isRecord(value) || value.contract_version !== GLOBAL_CHANGE_DEFINITIONS_API_VERSION) return null;
  if (value.kind !== "global_change_definition_run_receipt") return null;
  const definitionId = requiredText(value.definition_id);
  const planId = requiredText(value.plan_id);
  const applied = integer(value.applied);
  const failed = integer(value.failed);
  const skipped = integer(value.skipped);
  const reported = integer(value.reported);
  if (
    definitionId === null || planId === null || applied === null || failed === null
    || skipped === null || reported === null || !Array.isArray(value.run_ids)
  ) return null;
  // A run id the client could not read back as text is a shape change, not a detail to
  // drop: silently shortening `run_ids` would let the window report fewer runs than ran.
  if (value.run_ids.some((entry) => requiredText(entry) === null)) return null;
  if (
    "project_id" in value
    && value.project_id !== null
    && typeof value.project_id !== "string"
  ) return null;
  return Object.freeze({
    kind: "global_change_definition_run_receipt",
    definition_id: definitionId,
    plan_id: planId,
    project_id: typeof value.project_id === "string" ? value.project_id : null,
    applied,
    failed,
    skipped,
    reported,
    run_ids: Object.freeze(value.run_ids.map((entry) => (entry as string).trim())),
  });
}

/**
 * Report a finished drive so the specification stays associated with the runs it
 * produced (Ch.14, chunk 621). This is a claim the caller makes, not a fact the
 * register verifies: an item whose status it does not recognise is folded into
 * `failed`, never into `applied`, so an over-eager report cannot inflate the record.
 */
export async function recordDefinitionRun(
  transport: ApiTransport,
  context: ProjectContext,
  definitionId: string,
  input: {
    planId: string;
    statementCount: number;
    results: readonly GlobalChangeRunRecordItem[];
  },
): Promise<ApiResult<GlobalChangeReceipt>> {
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      globalChangeDefinitionsPath(context, `${encodeURIComponent(definitionId)}/run-record`),
      runRecordDocument(input),
      context,
    ),
    parseRunReceipt,
  );
}

export async function loadRun(
  transport: ApiTransport,
  context: ProjectContext,
  runId: string,
): Promise<ApiResult<GlobalChangeRun>> {
  return load(
    await transport.get<unknown>(globalChangeEnginePath(context, encodeURIComponent(runId)), context),
    parseRun,
  );
}
