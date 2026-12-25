/**
 * The Global Change specification register window (Help v26 Ch.11 / Ch.14) — Line 3.
 *
 * Everything that decides what a statement *means* lives on the server:
 * `construction_pm/global_change_definition.py` validates the document,
 * `global_change_definition_api.py` expands it into an ordered plan and
 * `global_change_api.py` previews and applies one plan at a time. This module is the
 * window those three hand their answers to: it never recomputes a match, never builds a
 * preview body of its own for a drive, and never offers a verb the engine does not serve.
 *
 * Three wire facts govern the shape of the code below, and each is visible in the UI:
 *
 * 1. **There is no "apply the whole plan".** `/run-plan` hands back one preview/apply
 *    pair per statement (`GlobalChangePlannedStep`), so the drive walks them in order,
 *    one statement at a time, and stops at the first refusal. A single "Run" button would
 *    stand up a second apply path with weaker guarantees than the engine's own.
 * 2. **A drive is not idempotent.** A statement whose filter matches nothing is refused
 *    with `GLOBAL_CHANGE_NO_MATCHES` (404), and later statements usually filter on what
 *    earlier ones wrote, so re-running a finished drive normally dies on the second pass.
 *    The window says this before the user clicks and stops on the first refusal.
 * 3. **Two different revisions share one field name.** For `PUT`/`DELETE`/`/availability`
 *    the number is the *specification's* revision; for `/run-plan` it is the *project*
 *    revision the window read. They are kept apart by construction here:
 *    `state.editing.revision` versus `context.revision` at the plan call.
 *
 * Help basis (Oracle Primavera Cloud Portal Help v26, G57535-02):
 *   - Ch.11 pp.16-22 (chunks 439-444): New / Edit a statement / Rearrange / Copy / Delete,
 *     the twenty-statement bound and the Available To box.
 *   - Ch.14 (chunks 602, 621): opening a stored specification and the runs it produced.
 *   - CB-40 closed the two dialog-box references against this window: "Global Change dialog box"
 *     (pages.txt:32196-32213, printed p.80-81 of 187) for Name / Available To / User / Apply
 *     Change / New / Delete / Modify / Copy / Paste / Import / Export, and "Modify Global Change
 *     dialog box" (pages.txt:33181-33214 + :33224-33231, p.99-100) for Select Subject Area /
 *     Global Change Name / the If +/- row visibility / Parameter Any-All / Cut / Copy / Paste.
 *     Ch.11's procedures carry the run order and paste position rules (:23890-23909) and the
 *     export/import steps (:23988-23992, :24013-24016). Each control below cites its line.
 *   - DOCUMENTED DIVERGENCE, pages.txt:32213: an export file is CUBI's JSON specification, not
 *     Oracle's binary `*.PCF`; and :32210-32211's Copy+Paste pair for a whole specification is
 *     one register action here (`Copy` writes the second specification immediately), while
 *     :33230's statement `Paste` is a real clipboard. :23906-23909's ban on pasting an If-section
 *     statement into Then/Else has no shape in this model, because a CUBI statement carries both
 *     sections as one unit.
 *
 * Every bound the view enforces (`max_statements`, `max_name_chars`, the list limit, the
 * operator lists, the enum values) is read out of the catalogue the server publishes, and
 * a control the v1 engine cannot honour is rendered disabled or absent with the reason the
 * catalogue gives — never offered as if it worked.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
  GLOBAL_CHANGE_LIST_LIMIT_DEFAULT,
  GLOBAL_CHANGE_LIST_LIMIT_MAX,
  GLOBAL_CHANGE_SUPPORTED_SUBJECT,
  applyRequestBody,
  copyDefinition,
  definitionDocument,
  globalChangeDefinitionsPath,
  globalChangeErrorText,
  parseDefinition,
} from "./global-change-api.js";
import type {
  GlobalChangeApplyRequest,
  GlobalChangeAssignment,
  GlobalChangeAudience,
  GlobalChangeCatalogue,
  GlobalChangeCondition,
  GlobalChangeDefinition,
  GlobalChangeDefinitionInput,
  GlobalChangeDefinitionList,
  GlobalChangeDefinitionSummary,
  GlobalChangeFieldSpec,
  GlobalChangeMatchMode,
  GlobalChangePlannedStep,
  GlobalChangePreview,
  GlobalChangePreviewRequest,
  GlobalChangeReceipt,
  GlobalChangeRun,
  GlobalChangeRunPlan,
  GlobalChangeScalar,
  GlobalChangeStatementDraft,
} from "./global-change-api.js";
import {
  applyPreview,
  createDefinition,
  deleteDefinition,
  listDefinitions,
  loadCatalogue,
  loadRun,
  loadRuns,
  openDefinition,
  parseRunReceipt,
  planDefinitionRun,
  previewStatement,
  recordDefinitionRun,
  setDefinitionAvailability,
  updateDefinition,
} from "./global-change-api.js";
import { getWorkspaceLocaleDirection, translateWorkspaceUiText } from "./workspace-localization.js";

export type GlobalChangesTab = "definitions" | "change" | "drive" | "runs";

/** One statement of the plan, plus what this window learned about running it. */
export type GlobalChangeDriveRow = Readonly<{
  position: number;
  digest: string;
  state: "planned" | "previewed" | "applied" | "refused";
  run_id: string | null;
  error_code: string | null;
  matched_count: number | null;
  unchanged_count: number | null;
  truncated: boolean;
}>;

/** What the last drive reported to the register through `/run-record`. */
/**
 * The receipt parser and the `/run-record` call live in `global-change-api.ts` with every
 * other wire read, so the window cannot grow a private second copy of either. Re-exported
 * here because this module is the only import surface the workspace shell uses.
 */
export { parseRunReceipt, recordDefinitionRun };
export type { GlobalChangeReceipt };

/** The editor row shapes are mutable on purpose: the dialog rewrites them cell by cell.
 *  Exported because Help's statement clipboard (pages.txt:33228-33230) is a `StatementDraft`
 *  round trip, and the static test has to hold one across a repaint. */
export type ConditionDraft = { field: string; operator: string; value: string; values: string[] };
export type AssignmentDraft = { field: string; operator: string; value: string; replace: string };
export type StatementDraft = {
  match: GlobalChangeMatchMode;
  conditions: ConditionDraft[];
  assignments: AssignmentDraft[]
};

/** `is_true` / `is_false` carry no operand, so no value cell is sent for them. */
const NO_VALUE_OPERATORS: readonly string[] = ["is_true", "is_false"];

/**
 * Operators whose operand is not a value in the field's own domain but a pair, so one rule covers how
 * the row is painted, read and written. Help states the row shape twice over: "Then / Parameter / Is /
 * Parameter/Value / Operator / Parameter/Value" (docs/reference/help/engineering-v26/pages.txt:
 * 33196-33197, and the same for Else at :33198-33199) - an operator with two operand cells after it.
 * `replace_text` is CUBI's only such operator (src/construction_pm/global_change_api.py:78-81 for the
 * text kind); its engine side demands exactly `{find, replace}` (:352-363) and swaps `find` for
 * `replace` in the stored text (:378-383). Help names the two cells for Replace at :34505-34507: the
 * text to find, then "the characters specified in the Replace With text field".
 */
const PAIR_OPERATORS: readonly string[] = ["replace_text"];

function takesPair(operator: string): boolean {
  return PAIR_OPERATORS.includes(operator);
}

function scalarToText(value: GlobalChangeScalar | null): string {
  if (value === null) return "";
  return typeof value === "string" ? value : String(value);
}

function conditionToDraft(condition: GlobalChangeCondition): ConditionDraft {
  // `Array.isArray` does not narrow a `readonly` list, so the split is explicit here.
  const raw = condition.value;
  const list: readonly GlobalChangeScalar[] | null = Array.isArray(raw) ? raw : null;
  return {
    field: condition.field,
    operator: condition.operator,
    value: list ? list.map((entry) => scalarToText(entry)).join(",") : scalarToText(raw as GlobalChangeScalar | null),
    values: list ? list.map((entry) => scalarToText(entry)) : [],
  };
}

function assignmentToDraft(assignment: GlobalChangeAssignment): AssignmentDraft {
  // CB-66c replaces the CB-66b note here, which booked this as an open unit: the pair used to be
  // dropped, so a stored replace_text statement reopened with a blank value cell and its next Save
  // posted a scalar - the statement silently changed kind. Both operands Help states
  // (pages.txt:33196-33197, named at :34505-34507) now live in the draft. `replacement` is the key the
  // contract reads back (apps/web/src/global-change-contract.ts:63 and :307-318) and `value` is where
  // a stored document carries it (src/construction_pm/global_change_api.py:254-257), so either reader
  // lands on the same pair.
  const carried = assignment.replacement ?? assignment.value;
  if (takesPair(assignment.operator) && isRecord(carried)) {
    return {
      field: assignment.field,
      operator: assignment.operator,
      value: specText(carried.find),
      replace: specText(carried.replace),
    };
  }
  const scalar = typeof carried === "object" && carried !== null ? null : carried;
  return {
    field: assignment.field,
    operator: assignment.operator,
    value: scalarToText(scalar as GlobalChangeScalar | null),
    replace: "",
  };
}

/** A stored specification becomes editable rows in run order, the way chunk 442 reads them. */
function draftsFromDefinition(statements: readonly GlobalChangeStatementDraft[]): StatementDraft[] {
  return statements.map((statement) => ({
    match: statement.match,
    conditions: statement.conditions.map(conditionToDraft),
    assignments: statement.assignments.map(assignmentToDraft),
  }));
}

/**
 * Parse one editor cell the way the engine reads it: an enum-backed field keeps its text (the
 * server checks it against its own enumeration), a numeric field must be a finite number, a
 * boolean field accepts the two spellings the contract carries, anything else is a string. An
 * unparsable number is reported rather than coerced, because sending `"abc"` for a duration
 * comes back as a bare type mismatch with no hint of which cell caused it.
 */
export function parseEditorValue(
  raw: string,
  spec: GlobalChangeFieldSpec | null,
): { value: GlobalChangeScalar | null; invalid: boolean } {
  const trimmed = raw.trim();
  if (!spec) return { value: trimmed, invalid: false };
  if (spec.enum_values && spec.enum_values.length) return { value: trimmed, invalid: false };
  if (spec.kind === "decimal" || spec.kind === "integer") {
    if (!trimmed) return { value: "", invalid: false };
    const parsed = Number(trimmed);
    return Number.isFinite(parsed) ? { value: parsed, invalid: false } : { value: trimmed, invalid: true };
  }
  if (spec.kind === "boolean") {
    const lowered = trimmed.toLowerCase();
    if (lowered === "true" || lowered === "1") return { value: true, invalid: false };
    if (lowered === "false" || lowered === "0") return { value: false, invalid: false };
    return { value: trimmed, invalid: true };
  }
  return { value: trimmed, invalid: false };
}

function conditionFromDraft(draft: ConditionDraft): GlobalChangeCondition {
  const needsValue = !NO_VALUE_OPERATORS.includes(draft.operator);
  const value: GlobalChangeCondition["value"] = draft.values.length
    ? draft.values.slice()
    : needsValue
      ? draft.value
      : null;
  return {
    field: draft.field,
    operator: draft.operator as GlobalChangeCondition["operator"],
    value,
  };
}

function assignmentFromDraft(draft: AssignmentDraft): GlobalChangeAssignment {
  if (takesPair(draft.operator)) {
    // The pair goes out as a pair, not as a stringified object: `assignmentDocument` posts
    // `replacement` on the wire `value` (apps/web/src/global-change-contract.ts:307-318), which is the
    // key src/construction_pm/global_change_api.py:254-257 takes the operand from. Both keys are set so
    // any reader of the draft - the wire builder or the contract's own type - sees the same pair.
    const pair = { find: draft.value, replace: draft.replace };
    return {
      field: draft.field,
      operator: draft.operator as GlobalChangeAssignment["operator"],
      value: pair,
      replacement: pair,
    };
  }
  return {
    field: draft.field,
    operator: draft.operator as GlobalChangeAssignment["operator"],
    value: draft.value,
  };
}

/**
 * The editor's rows → the document the register accepts. Only the contract builds the wire
 * blocks (`definitionDocument` → `statementDocument`), so a block name the register refuses
 * cannot be invented here.
 */
export function buildDefinitionInput(input: {
  name: string;
  subject: string;
  available_to: GlobalChangeAudience;
  shared_with?: string | null;
  statements: readonly StatementDraft[];
}): GlobalChangeDefinitionInput {
  return {
    name: input.name,
    subject: input.subject,
    available_to: input.available_to,
    // The register forbids a name beside any audience but "another-user": it answers
    // GLOBAL_CHANGE_DEFINITION_SHARED_WITH_UNEXPECTED (400) at
    // src/construction_pm/global_change_definition.py:357-358. The name cell is painted only while that audience is
    // chosen (:985 below), so a reader who shares a specification and then restores "Only me" has no control left to
    // clear the value, and Save re-sent it (witness run 50214608477, scenario 9). The draft keeps its text for a
    // toggle back; only the wire copy follows the audience — the same rule Set availability applies in doAvailability.
    shared_with: input.available_to === "another-user" ? input.shared_with ?? null : null,
    statements: input.statements.map((statement) => ({
      match: statement.match,
      conditions: statement.conditions.map(conditionFromDraft),
      assignments: statement.assignments.map(assignmentFromDraft),
    })),
  };
}

/**
 * A local reading of a save request, stated in the catalogue's own bounds. The server stays
 * the authority — each of these codes is also one the register answers with — but naming the
 * offending row before the round trip is the difference between a form and a guess. A code
 * suffixed with `@<index>` names the statement the browser found incomplete.
 */
export function validateDefinitionInput(
  input: GlobalChangeDefinitionInput,
  catalogue: GlobalChangeCatalogue | null,
): string | null {
  const maxStatements = catalogue?.max_statements ?? 0;
  const maxNameChars = catalogue?.max_name_chars ?? 0;
  const name = input.name.trim();
  if (!name) return "GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED";
  if (maxNameChars > 0 && name.length > maxNameChars) return "GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG";
  if (input.available_to === "another-user" && !(input.shared_with ?? "").trim()) {
    return "GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED";
  }
  if (!input.statements.length) return "GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED";
  if (maxStatements > 0 && input.statements.length > maxStatements) {
    return "GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS";
  }
  for (const [index, statement] of input.statements.entries()) {
    if (!statement.conditions.length) return `GLOBAL_CHANGE_FILTER_REQUIRED@${index}`;
    if (!statement.assignments.length) return `GLOBAL_CHANGE_FIELDS_REQUIRED@${index}`;
    for (const condition of statement.conditions) {
      if (!condition.field) return `GLOBAL_CHANGE_CONDITION_INVALID@${index}`;
      if (NO_VALUE_OPERATORS.includes(condition.operator)) continue;
      const empty = Array.isArray(condition.value)
        ? condition.value.length === 0
        : condition.value === "" || condition.value === null;
      if (empty) return `GLOBAL_CHANGE_CONDITION_INVALID@${index}`;
    }
    for (const assignment of statement.assignments) {
      if (!assignment.field) return `GLOBAL_CHANGE_ASSIGNMENT_INVALID@${index}`;
      // A pair row is not a scalar, so the test below cannot see it. It is refused with the engine's
      // own code: src/construction_pm/global_change_api.py:352-354 answers GLOBAL_CHANGE_VALUE_INVALID
      // for an operand that is not the `{find, replace}` pair, and an empty "find" is a Replace that
      // can never match - Help's procedure (pages.txt:34505-34507) types the text to find first.
      if (takesPair(assignment.operator)) {
        const pair = assignment.replacement ?? assignment.value;
        if (!isRecord(pair) || pair.find === "" || pair.find === null || !("replace" in pair)) {
          return `GLOBAL_CHANGE_VALUE_INVALID@${index}`;
        }
        continue;
      }
      if (assignment.value === "" || assignment.value === null) {
        return `GLOBAL_CHANGE_ASSIGNMENT_INVALID@${index}`;
      }
    }
  }
  return null;
}

export function filterableFields(catalogue: GlobalChangeCatalogue | null): GlobalChangeFieldSpec[] {
  return (catalogue?.fields ?? []).filter((field) => field.filterable);
}

export function assignableFields(catalogue: GlobalChangeCatalogue | null): GlobalChangeFieldSpec[] {
  return (catalogue?.fields ?? []).filter((field) => field.assignable);
}

export function fieldSpec(catalogue: GlobalChangeCatalogue | null, name: string): GlobalChangeFieldSpec | null {
  return (catalogue?.fields ?? []).find((field) => field.name === name) ?? null;
}

/**
 * The operators a cell may offer: exactly the list the catalogue carries for that field's
 * kind and that half of the statement. A field the catalogue does not know gets none —
 * inventing an operator is how a dialog ends up sending one the engine refuses.
 */
export function operatorsForField(
  catalogue: GlobalChangeCatalogue | null,
  name: string,
  side: "filter" | "action",
): string[] {
  const spec = fieldSpec(catalogue, name);
  if (!spec) return [];
  return [...(side === "filter" ? spec.filter_operators : spec.assignment_operators)];
}

/** The enum list drives a value cell when the catalogue declares one. */
export function enumValuesForField(catalogue: GlobalChangeCatalogue | null, name: string): string[] | null {
  const values = fieldSpec(catalogue, name)?.enum_values ?? null;
  return values && values.length ? [...values] : null;
}

/** One planned step's preview request, carrying the live project revision (never the spec's). */
export function driveStepBody(step: GlobalChangePlannedStep, projectRevision: number): GlobalChangePreviewRequest {
  return { ...step.preview.body, expected_revision: projectRevision };
}

/** The step's own apply request, with the token its matching preview returned. */
export function driveStepApply(
  step: GlobalChangePlannedStep,
  previewToken: string,
  selectedActivityIds?: readonly string[],
): GlobalChangeApplyRequest {
  return applyRequestBody(previewToken, step.apply.body.idempotency_key, selectedActivityIds);
}

/**
 * The ticked report rows in the order the report painted them (Help p.19 step 5). Ordering the
 * selection off the preview rather than off a `Set`'s insertion order means the same selection
 * always sends the same array, which is what makes an idempotent retry replay instead of
 * looking like a new request.
 */
export function selectionInPreviewOrder(
  preview: Pick<GlobalChangePreview, "rows">,
  selected: ReadonlySet<string>,
): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const row of preview.rows) {
    if (selected.has(row.activity_id) && !seen.has(row.activity_id)) {
      seen.add(row.activity_id);
      out.push(row.activity_id);
    }
  }
  return out;
}

/** The list route caps its own page; the window mirrors that bound instead of fighting it. */
export function clampDefinitionLimit(requested: number): number {
  if (!Number.isFinite(requested) || requested < 1) return GLOBAL_CHANGE_LIST_LIMIT_DEFAULT;
  return Math.min(Math.floor(requested), GLOBAL_CHANGE_LIST_LIMIT_MAX);
}

/** The list route has no search parameter, so the page the client holds is filtered here. */
export function filterDefinitions(list: GlobalChangeDefinitionList, query: string): GlobalChangeDefinitionSummary[] {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return [...list.definitions];
  return list.definitions.filter((definition) => definition.name.toLocaleLowerCase().includes(needle));
}

/** A copy needs a new name; the catalogue's bound decides how the suffix is trimmed. */
export function suggestCopyName(name: string, maxNameChars: number): string {
  const suffix = " (copy)";
  const base = name.trim();
  if (!base) return `Copy${suffix}`;
  if (maxNameChars > 0 && base.length + suffix.length > maxNameChars) {
    return `${base.slice(0, Math.max(1, maxNameChars - suffix.length)).trimEnd()}${suffix}`;
  }
  return `${base}${suffix}`;
}

function emptyStatement(): StatementDraft {
  return {
    match: "all",
    conditions: [{ field: "", operator: "equals", value: "", values: [] }],
    assignments: [{ field: "", operator: "set", value: "", replace: "" }],
  };
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export type GlobalChangesWindowOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  /** Saving, copying, deleting, publishing and driving are writes; listing, opening and history are not. */
  canRecord: boolean;
  /**
   * Help's `User:` cell (pages.txt:32204) names the account behind "Another User". The directory
   * behind it (`GET /p6/users`) is an administration route, so a plain project session reads the
   * register but not the names — exactly the split `workspace-tracking-layouts.ts:146-153` records.
   * Absent, refused or empty, the window keeps a typed id and says why; it never paints a picker
   * whose only option is blank.
   */
  users?: () => Promise<readonly GlobalChangeUserOption[]>;
  onSaved?: (definition: GlobalChangeDefinition) => void;
  onClosed?: () => void;
};

/** The minimum the `User` select needs from the directory. */
export type GlobalChangeUserOption = { userId: string; loginName: string; personalName?: string };

type EditingState = {
  definition_id: string | null;
  revision: number | null;
  name: string;
  subject: string;
  available_to: GlobalChangeAudience;
  shared_with: string;
  statements: StatementDraft[];
};

function newEditing(definition: GlobalChangeDefinition | null, catalogue: GlobalChangeCatalogue | null): EditingState {
  return {
    definition_id: definition?.definition_id ?? null,
    revision: definition?.revision ?? null,
    name: definition?.name ?? "",
    subject: definition?.subject ?? GLOBAL_CHANGE_SUPPORTED_SUBJECT, // not default_available_to: that is the audience, so New composed a subject the subject-area select cannot paint and the register rejects with 400 GLOBAL_CHANGE_SUBJECT_UNSUPPORTED (run 50193039275)
    available_to: (definition?.available_to ?? catalogue?.default_available_to ?? "current-user") as GlobalChangeAudience,
    shared_with: definition?.shared_with ?? "",
    statements: definition ? draftsFromDefinition(statementsToDraftsSafe(definition)) : [],
  };
}

/** `statementsToDrafts` sorts by position, which is the run order chunk 442 insists on. */
function statementsToDraftsSafe(definition: GlobalChangeDefinition): GlobalChangeStatementDraft[] {
  return definition.statements
    .slice()
    .sort((left, right) => left.position - right.position)
    .map((statement) => ({
      match: statement.match,
      conditions: statement.conditions.map((condition) => ({ ...condition })),
      assignments: statement.assignments.map((assignment) => ({ ...assignment })),
    }));
}

/* ------------------------------------------------------------------ *
 * CB-40 — Help's Export/Import pair and the statement clipboard, kept
 * as pure code so the static test can drive a round trip without a DOM
 * and without spending a memory window on a browser.
 * ------------------------------------------------------------------ */

/**
 * Help's `Export:` / `Import:` rows (pages.txt:32212-32213, printed p.81 of 187) and the two
 * procedures that spell them out: "select a location, type a file name, click Save"
 * (:23988-23992) and "select the file, click Open to add the specification to the project"
 * (:24013-24016). The add happens on the picker's Open, so the import path issues exactly one
 * create request and no second confirm button.
 *
 * DOCUMENTED DIVERGENCE (:32213): Help's row says the file is `*.PCF`, Oracle's proprietary
 * specification container. CUBI writes its own JSON specification — the register's create
 * document inside an envelope — because the v1 server neither reads nor writes PCF and a
 * look-alike extension would advertise an interchange that does not exist.
 */
export const GLOBAL_CHANGE_SPEC_FILE_KIND = "cubi_global_change_specification";
export const GLOBAL_CHANGE_SPEC_FILE_SUFFIX = ".cubi-gchange.json";

/** Either the create-ready input an imported file describes, or the reason it was refused. */
export type GlobalChangeSpecRead =
  | { ok: true; input: GlobalChangeDefinitionInput; statement_count: number }
  | { ok: false; code: string; detail?: string };

/**
 * Refusals raised in the browser, before a byte is posted. Each is one of Help's import steps
 * failing loudly instead of arriving at the register as `REQUEST_BODY_INVALID`, which names no
 * half of the drift.
 */
export const GLOBAL_CHANGE_SPEC_REFUSALS = [
  "GLOBAL_CHANGE_SPEC_UNPARSABLE",
  "GLOBAL_CHANGE_SPEC_KIND",
  "GLOBAL_CHANGE_SPEC_BODY",
  "GLOBAL_CHANGE_SPEC_CONTRACT",
  "GLOBAL_CHANGE_SPEC_NAME",
  "GLOBAL_CHANGE_SPEC_SUBJECT",
  "GLOBAL_CHANGE_SPEC_AUDIENCE",
  "GLOBAL_CHANGE_SPEC_STATEMENTS",
] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function specText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

/**
 * The stored definition as the window would send it back. Reused by Export so a specification
 * file is built by the same builder a Save uses: an export cannot invent a wire block the
 * engine does not already accept.
 */
export function definitionInputFromStored(definition: GlobalChangeDefinition): GlobalChangeDefinitionInput {
  return {
    name: definition.name,
    subject: definition.subject,
    available_to: definition.available_to as GlobalChangeAudience,
    shared_with: definition.shared_with,
    // `statementsToDraftsSafe` sorts on `position`, which is Help's run order (:23891).
    statements: statementsToDraftsSafe(definition),
  };
}

/** The specification file's contents for one opened definition. */
export function specificationFile(
  definition: GlobalChangeDefinition,
  exportedAt = new Date().toISOString(),
): Record<string, unknown> {
  const input = definitionInputFromStored(definition);
  return {
    contract_version: GLOBAL_CHANGE_DEFINITIONS_API_VERSION,
    kind: GLOBAL_CHANGE_SPEC_FILE_KIND,
    exported_at: exportedAt,
    // Provenance only. Import never reuses an id: the created specification gets a fresh one
    // from the register, so a file cannot overwrite the definition it came from.
    source: {
      definition_id: definition.definition_id,
      revision: definition.revision,
      subject: definition.subject,
    },
    specification: definitionDocument(input),
  };
}

function conditionFromDocument(value: unknown): GlobalChangeCondition | null {
  if (!isRecord(value)) return null;
  const field = specText(value.field);
  const operator = specText(value.operator);
  if (!field || !operator) return null;
  const raw = value.value;
  const noOperand = operator === "is_true" || operator === "is_false";
  // `in`/`not_in` carry a list, the boolean operators carry nothing, everything else a scalar.
  // The split mirrors `conditionFromDraft`, so a file this window wrote reads back unchanged.
  const carried: GlobalChangeCondition["value"] = Array.isArray(raw)
    ? (raw.slice() as GlobalChangeScalar[])
    : raw === undefined || raw === null
      ? noOperand
        ? null
        : ""
      : (raw as GlobalChangeScalar);
  return { field, operator: operator as GlobalChangeCondition["operator"], value: carried };
}

function assignmentFromDocument(value: unknown): GlobalChangeAssignment | null {
  if (!isRecord(value)) return null;
  const field = specText(value.field);
  const operator = specText(value.operator);
  if (!field || !operator) return null;
  if (operator === "replace_text" && isRecord(value.value)) {
    // `assignmentDocument` puts the find/replace pair where the engine reads its operand, so
    // the pair comes back as a replacement rather than a stringified object.
    return {
      field,
      operator: "replace_text",
      value: "",
      replacement: { find: specText(value.value.find), replace: specText(value.value.replace) },
    };
  }
  const carried = value.value;
  if (carried !== undefined && typeof carried !== "string" && typeof carried !== "number" && typeof carried !== "boolean") {
    return null;
  }
  return {
    field,
    operator: operator as GlobalChangeAssignment["operator"],
    value: (carried === undefined ? "" : carried) as GlobalChangeAssignment["value"],
  };
}

/** One `{filter, action}` row of the register document back into a draft statement. */
function statementFromDocument(value: unknown): GlobalChangeStatementDraft | null {
  if (!isRecord(value)) return null;
  const filter = isRecord(value.filter) ? value.filter : null;
  const action = isRecord(value.action) ? value.action : null;
  const rawConditions = Array.isArray(filter?.conditions) ? (filter?.conditions as unknown[]) : null;
  const rawAssignments = Array.isArray(action?.assignments) ? (action?.assignments as unknown[]) : null;
  if (!filter || !action || !rawConditions || !rawAssignments) return null;
  if (!rawConditions.length || !rawAssignments.length) return null;
  const conditions = rawConditions.map(conditionFromDocument);
  const assignments = rawAssignments.map(assignmentFromDocument);
  if (conditions.some((entry) => entry === null) || assignments.some((entry) => entry === null)) return null;
  return {
    match: filter.match === "any" ? "any" : "all",
    conditions: conditions as GlobalChangeCondition[],
    assignments: assignments as GlobalChangeAssignment[],
  };
}

/**
 * Read a specification file the window wrote. A foreign `contract_version` is refused by name
 * (:32213's file belongs to a build this register may not understand), and a row that is not a
 * `{filter, action}` pair is refused rather than dropped — a silently short statement list would
 * apply a different change than the one exported.
 */
export function parseSpecificationFile(text: string): GlobalChangeSpecRead {
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    return { ok: false, code: "GLOBAL_CHANGE_SPEC_UNPARSABLE" };
  }
  if (!isRecord(parsed)) return { ok: false, code: "GLOBAL_CHANGE_SPEC_UNPARSABLE" };
  if (parsed.kind !== GLOBAL_CHANGE_SPEC_FILE_KIND) return { ok: false, code: "GLOBAL_CHANGE_SPEC_KIND" };
  const body = parsed.specification;
  if (!isRecord(body)) return { ok: false, code: "GLOBAL_CHANGE_SPEC_BODY" };
  const fileVersion = specText(body.contract_version);
  if (fileVersion !== GLOBAL_CHANGE_DEFINITIONS_API_VERSION) {
    return {
      ok: false,
      code: "GLOBAL_CHANGE_SPEC_CONTRACT",
      detail: `${fileVersion || "(none)"} / ${GLOBAL_CHANGE_DEFINITIONS_API_VERSION}`,
    };
  }
  const name = specText(body.name).trim();
  if (!name) return { ok: false, code: "GLOBAL_CHANGE_SPEC_NAME" };
  const subject = specText(body.subject).trim();
  if (!subject) return { ok: false, code: "GLOBAL_CHANGE_SPEC_SUBJECT" };
  const audience = specText(body.available_to);
  if (audience !== "all-users" && audience !== "current-user" && audience !== "another-user") {
    return { ok: false, code: "GLOBAL_CHANGE_SPEC_AUDIENCE" };
  }
  const rows = Array.isArray(body.statements) ? (body.statements as unknown[]) : [];
  if (!rows.length) return { ok: false, code: "GLOBAL_CHANGE_SPEC_STATEMENTS" };
  const statements = rows.map(statementFromDocument);
  if (statements.some((entry) => entry === null)) return { ok: false, code: "GLOBAL_CHANGE_SPEC_STATEMENTS" };
  const shared_with = audience === "another-user" ? specText(body.shared_with) : "";
  return {
    ok: true,
    statement_count: statements.length,
    input: {
      name,
      subject,
      available_to: audience,
      shared_with: shared_with || null,
      statements: statements as GlobalChangeStatementDraft[],
    },
  };
}

/** A file name from Help's "type a file name" step (:23991), safe for any download folder. */
export function safeSpecFileName(name: string): string {
  const cleaned = name
    .replace(/[\\/:*?"<>|]+/g, "-")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 64)
    .replace(/[. ]+$/, "");
  return `${cleaned || "global-change"}${GLOBAL_CHANGE_SPEC_FILE_SUFFIX}`;
}

/** Help p.19 step 6 saves the report with this extension, next to the specification's own. */
export const GLOBAL_CHANGE_REPORT_FILE_SUFFIX = ".txt";

/**
 * Help Ch.11 printed p.19 step 6: "The report saves as an ASCII document." Every character
 * outside printable ASCII therefore leaves as a `\uXXXX` escape, which keeps both the promise
 * the sentence makes (a 7-bit text file a scheduler can grep) and the data the operator was
 * shown - a Persian activity label survives the trip and can be decoded back. Line breaks and
 * tabs flatten to a space: this is the reading of one *cell*, and `previewReportText` owns the
 * document's own rows, so a label containing a newline cannot tear the table apart.
 */
export function asciiReportText(value: string): string {
  let out = "";
  // One run of line breaks or tabs is one space, so a CRLF inside a label does not widen the gap.
  for (const ch of value.replace(/[\n\r\t]+/g, " ")) {
    const code = ch.codePointAt(0) ?? 0;
    if (code >= 0x20 && code <= 0x7e) out += ch;
    else if (code <= 0xffff) out += `\\u${code.toString(16).toUpperCase().padStart(4, "0")}`;
    else {
      const plane = code - 0x10000;
      const high = 0xd800 + (plane >> 10);
      const low = 0xdc00 + (plane & 0x3ff);
      out += `\\u${high.toString(16).toUpperCase().padStart(4, "0")}\\u${low.toString(16).toUpperCase().padStart(4, "0")}`;
    }
  }
  return out;
}

/** The before/after pair of one report row, in the same `field=value` reading the window paints. */
export function previewCellText(map: Readonly<Record<string, string | null>>, empty: string): string {
  const entries = Object.entries(map);
  return entries.length ? entries.map(([field, value]) => `${field}=${value ?? ""}`).join(", ") : empty;
}

/** Help p.19 step 6's file name, ASCII like the document it carries. */
export function reportFileName(base: string): string {
  // Escape first so nothing non-ASCII survives, then drop the escape sequences themselves: a file
  // name has to be typeable on any keyboard, while the document inside keeps every character as
  // its `\uXXXX` reading. A name with no ASCII letters left falls back to a constant.
  const cleaned = asciiReportText(base)
    .replace(/\\u[0-9A-F]{4}/g, "")
    .replace(/[\\/:*?"<>|\s._-]+/g, "-")
    .replace(/^-+/, "")
    .slice(0, 64)
    .replace(/-+$/, "");
  return `${cleaned || "global-change-report"}${GLOBAL_CHANGE_REPORT_FILE_SUFFIX}`;
}

/**
 * The Global Change Report as the ASCII document Help's step 6 describes: the statement it
 * reports, the engine's counts, then one line per row the operator saw, each marked `[X]` or
 * `[ ]` so the saved file carries step 5's selection rather than only the preview. It is built
 * from the served preview alone - no second read of the engine - because the report is what the
 * operator was shown before committing.
 */
export function previewReportText(input: {
  definitionName: string;
  definitionRevision: number;
  planId: string;
  statementPosition: number;
  statementCount: number;
  projectRevision: number;
  preview: Pick<GlobalChangePreview, "rows" | "matched_count" | "unchanged_count" | "truncated" | "unsupported">;
  selected: readonly string[];
  savedAt: string;
}): string {
  const chosen = new Set(input.selected);
  const lines = [
    "GLOBAL CHANGE REPORT",
    "====================",
    `Specification: ${asciiReportText(input.definitionName)} (revision ${input.definitionRevision})`,
    `Plan: ${asciiReportText(input.planId)}`,
    `Statement: ${input.statementPosition + 1} of ${input.statementCount}`,
    `Project revision: ${input.projectRevision}`,
    `Saved: ${asciiReportText(input.savedAt)}`,
    "",
    `Preview: ${input.preview.matched_count} matched, ${input.preview.unchanged_count} unchanged, ${input.preview.rows.length} rows shown${input.preview.truncated ? ", truncated" : ""}`,
    `Selected: ${chosen.size} of ${input.preview.rows.length} rows`,
    "",
    `${" ".repeat(4)}${"ACTIVITY".padEnd(18)}${"LABEL".padEnd(26)}${"BEFORE".padEnd(28)}${"AFTER".padEnd(26)}RECORD REV`,
  ];
  for (const row of input.preview.rows) {
    lines.push(
      `${chosen.has(row.activity_id) ? "[X]" : "[ ]"} ${asciiReportText(row.activity_id).padEnd(18)}${asciiReportText(row.label).padEnd(26)}${asciiReportText(previewCellText(row.before, "-")).padEnd(28)}${asciiReportText(previewCellText(row.after, "-")).padEnd(26)}rev ${row.record_revision}`,
    );
  }
  lines.push(
    "",
    `Unsupported: ${input.preview.unsupported.length ? input.preview.unsupported.map(asciiReportText).join(", ") : "none"}`,
    "The rows marked [X] are what Commit Changes writes. This document is ASCII: characters",
    "outside printable ASCII appear as \\uXXXX escapes.",
    "",
  );
  return lines.join("\n");
}

/** Help's `Copy:` of a statement (:33229) keeps the source, so the clipboard holds a clone. */
export function cloneStatementDraft(statement: StatementDraft): StatementDraft {
  return {
    match: statement.match,
    conditions: statement.conditions.map((condition) => ({ ...condition, values: condition.values.slice() })),
    assignments: statement.assignments.map((assignment) => ({ ...assignment })),
  };
}

/**
 * Help's paste rule, stated once in Ch.11 and not in the dialog reference: "the new statement is
 * placed at the bottom of the list" (pages.txt:23903). Paste therefore appends, and a paste that
 * would pass the register's own bound is refused with the limit named rather than truncated.
 */
export function pasteStatementDraft(
  statements: readonly StatementDraft[],
  clipboard: StatementDraft | null,
  maxStatements: number,
): { statements: StatementDraft[]; position: number; refused: "" | "empty" | "limit" } {
  if (!clipboard) return { statements: statements.slice(), position: -1, refused: "empty" };
  if (maxStatements > 0 && statements.length >= maxStatements) {
    return { statements: statements.slice(), position: -1, refused: "limit" };
  }
  const next = statements.map((statement) => cloneStatementDraft(statement));
  next.push(cloneStatementDraft(clipboard));
  return { statements: next, position: next.length - 1, refused: "" };
}

/**
 * Mount the register window into `host`. One document is held at a time (a stored
 * specification, or the draft being composed) and every tab re-reads from the server rather
 * than re-shading a stale answer — the same discipline `workspace-comparisons.ts` follows.
 */
export function mountWorkspaceGlobalChangesPage(
  host: HTMLElement,
  options: GlobalChangesWindowOptions,
): void {
  const { transport, context, locale, canRecord } = options;
  /** Help's `User:` cell reads the directory through the caller's loader, if the session may. */
  const readUserDirectory = options.users;
  const say = (en: string, persian: string): string => translateWorkspaceUiText(locale as never, en, persian);

  const state: {
    status: "loading" | "ready" | "error";
    tab: GlobalChangesTab;
    errorCode: string | null;
    busy: boolean;
    notice: { kind: "ok" | "warn" | "error"; message: string } | null;
    catalogue: GlobalChangeCatalogue | null;
    list: GlobalChangeDefinitionList | null;
    query: string;
    limit: number;
    definition: GlobalChangeDefinition | null;
    editing: EditingState;
    plan: GlobalChangeRunPlan | null;
    preview: GlobalChangePreview | null;
    previewPosition: number | null;
    /**
     * Help Ch.11 printed p.19 step 5: "Select the rows to apply to your data." The set holds
     * the activity ids ticked in the report; a fresh preview starts fully ticked, which is the
     * whole-preview commit the register already made, and every later commit sends this set.
     */
    previewSelected: Set<string>;
    drive: GlobalChangeDriveRow[];
    receipt: GlobalChangeReceipt | null;
    runs: GlobalChangeRun[];
    selectedRunId: string;
    focusedStatement: number;
    /** Help's statement clipboard (:33230, :23898-23903). One statement, like the register's box. */
    clipboard: StatementDraft | null;
    /** Which statements have their rows hidden through the +/- sign (:33190). */
    collapsed: Set<StatementDraft>;
    /** The `User:` directory read, staged so a repaint never re-asks or shows a blank picker. */
    userDirectory: {
      status: "unset" | "loading" | "ready" | "refused";
      rows: readonly GlobalChangeUserOption[];
      reason: string | null;
    };
    /** Which save branch the last Export took, stamped on the toolbar for the witness. */
    lastExportMode: "" | "picker" | "anchor";
    /** Which save branch the last report save took (Help p.19 step 6), stamped the same way. */
    lastReportMode: "" | "picker" | "anchor";
  } = {
    status: "loading",
    tab: "definitions",
    errorCode: null,
    busy: false,
    notice: null,
    catalogue: null,
    list: null,
    query: "",
    limit: GLOBAL_CHANGE_LIST_LIMIT_DEFAULT,
    definition: null,
    editing: newEditing(null, null),
    plan: null,
    preview: null,
    previewPosition: null,
    previewSelected: new Set<string>(),
    drive: [],
    receipt: null,
    runs: [],
    selectedRunId: "",
    focusedStatement: -1,
    clipboard: null,
    collapsed: new Set<StatementDraft>(),
    userDirectory: { status: "unset", rows: [], reason: null },
    lastExportMode: "" as "" | "picker" | "anchor",
    lastReportMode: "" as "" | "picker" | "anchor",
  };

  /**
   * The preview, its statement and its row selection are one thing (Help p.19 steps 4-5), so
   * they are set and dropped together: a selection that outlived its token would name rows of
   * a report nobody is looking at.
   */
  function clearPreview(): void {
    state.preview = null;
    state.previewPosition = null;
    state.previewSelected = new Set<string>();
  }

  /** A served preview arrives with every report row ticked, which is Help's default Commit. */
  function setPreview(preview: GlobalChangePreview, position: number): void {
    state.preview = preview;
    state.previewPosition = position;
    state.previewSelected = new Set(preview.rows.map((row) => row.activity_id));
  }

  /** Both bounds come from the catalogue; nothing here restates the engine's numbers. */
  function bounds(): { maxStatements: number; maxNameChars: number } {
    return {
      maxStatements: state.catalogue?.max_statements ?? 0,
      maxNameChars: state.catalogue?.max_name_chars ?? 0,
    };
  }

  /**
   * The engine evaluates only `activities`; the register stores the other two names Help
   * uses but issues no plan for them, so a drive is offered for the supported subject only.
   */
  function drivable(): boolean {
    return canRecord && state.editing.subject === GLOBAL_CHANGE_SUPPORTED_SUBJECT;
  }

  function errorText(code: string): string {
    const bare = code.split("@")[0];
    const text = globalChangeErrorText(bare, (en, fa) => say(en, fa));
    return code.includes("@")
      ? `${text} (${say("statement", "گزاره")} ${Number(code.split("@")[1]) + 1})`
      : text;
  }

  function audienceLabel(value: string): string {
    if (value === "all-users") return say("All Users", "همهٔ کاربران");
    if (value === "another-user") return say("Another User", "کاربر دیگر");
    if (value === "current-user") return say("Current User", "کاربر فعلی");
    return value;
  }

  const operatorLabel = (value: string): string => value.replace(/_/g, " ");

  function cellText(map: Readonly<Record<string, string | null>>): string {
    return previewCellText(map, "—");
  }

  function render(): void {
    // The locale is stamped on the host so a shell mounting the page without the dialog
    // frame still knows which direction it laid out, exactly as the window reads it.
    host.dataset.gchangeLocale = locale;
    if (state.status === "loading") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(say("Global Change", "تغییر سراسری"))}</strong></div><div class="cp-calendar-empty" role="status">${esc(say("Reading the specification register…", "در حال خواندن فهرست مشخصات…"))}</div>`;
      return;
    }
    if (state.status === "error") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(say("Global Change", "تغییر سراسری"))}</strong><div><button type="button" data-gchange-action="reload">${esc(say("Refresh", "به‌روزرسانی"))}</button></div></div><div class="cp-calendar-empty" role="alert">${esc(say("The register could not be read", "خواندن فهرست ناموفق بود"))} (${esc(state.errorCode ?? "unknown")})</div>`;
      return;
    }
    const body =
      state.tab === "definitions"
        ? renderDefinitions()
        : state.tab === "change"
          ? renderEditor()
          : state.tab === "drive"
            ? renderDrive()
            : renderRuns();
    host.innerHTML = `${renderToolbar()}
      ${renderTabs()}
      <div class="cp-admin-body" data-gchange-body data-gchange-active-tab="${state.tab}" data-can-write="${canRecord}" data-definition-id="${esc(state.editing.definition_id ?? "")}" data-revision="${state.editing.revision ?? ""}" data-project-revision="${context.revision}" data-drive-stopped="${sequenceStopped()}">${body}</div>
      ${state.notice ? `<p class="cp-calendar-notice" data-gchange-notice data-state="${state.notice.kind}" role="status">${esc(state.notice.message)}</p>` : ""}`;
  }

  function renderToolbar(): string {
    const pageSize = state.list?.limit ?? 0;
    const newTitle = canRecord
      ? say("Compose a new specification", "ترکیب یک مشخصهٔ تازه")
      : say("Saving a specification needs project write access.", "ذخیرهٔ مشخصه به دسترسی نوشتن روی پروژه نیاز دارد.");
    // Help's box names eight buttons (pages.txt:32196-32213): New, Delete, Modify, Copy, Paste,
    // Import, Export, Apply Change. Delete/Copy/Paste live with the opened specification in the
    // editor, because this window holds one document at a time instead of a selection.
    const opened = Boolean(state.editing.definition_id);
    const applyEnabled = opened && canRecord;
    const applyTitle = !opened
      ? say("Apply Change works on a saved specification: Modify one first, or New and Save.", "«اعمال تغییر» روی مشخصهٔ ذخیره‌شده کار می‌کند؛ ابتدا یکی را ویرایش کنید یا بسازید و ذخیره کنید.")
      : !canRecord
        ? say("Applying a change writes to the project; this session may read the register and its history only.", "اعمال تغییر نوشتن روی پروژه است؛ این نشست تنها خواندن فهرست و تاریخچه را مجاز است.")
        : say("Preview this specification's changes in a report before applying them.", "تغییرهای این مشخصه را در گزارشی پیش از اعمال پیش‌نمایش کنید.");
    const exportEnabled = Boolean(state.definition);
    const exportTitle = exportEnabled
      ? say("Writes the opened specification to a file (Help names the format *.PCF; CUBI writes its own JSON specification).", "مشخصهٔ باز شده را در فایلی می‌نویسد (Help قالب را ‎*.PCF نامیده است؛ کیو‌بی آی JSON خودش را می‌نویسد).")
      : say("Export writes the specification this window has open. Modify one first.", "صدور مشخصهٔ باز شده در این پنجره را می‌نویسد. ابتدا یکی را ویرایش کنید.");
    return `<div class="cp-register-toolbar" data-gchange-export-mode="${esc(state.lastExportMode)}">
        <strong>${esc(say("Global Change", "تغییر سراسری"))}</strong>
        <label>${esc(say("Limit", "سقف"))}<select data-gchange-limit aria-label="${esc(say("Specification page size", "اندازهٔ صفحهٔ مشخصات"))}">
          ${[GLOBAL_CHANGE_LIST_LIMIT_DEFAULT, 100, GLOBAL_CHANGE_LIST_LIMIT_MAX]
            .map((value) => `<option value="${value}" ${state.limit === value ? "selected" : ""}>${value}</option>`)
            .join("")}
        </select></label>
        <button type="button" data-gchange-action="new" ${canRecord ? "" : "disabled"} title="${esc(newTitle)}">${esc(say("New", "جدید"))}</button>
        <button type="button" data-gchange-action="apply-change" ${applyEnabled ? "" : "disabled"} title="${esc(applyTitle)}">${esc(say("Apply Change", "اعمال تغییر"))}</button>
        <button type="button" data-gchange-action="import" ${canRecord ? "" : "disabled"} title="${esc(canRecord
          ? say("Add a specification from a file this window exported.", "افزودن مشخصه از فایلی که این پنجره صادر کرده است.")
          : say("Import adds a specification, which is a write; this session may read the register only.", "وارد کردن مشخصه افزودن است و نوشتن محسوب می‌شود؛ این نشست تنها خواندن فهرست را مجاز است."))}">${esc(say("Import", "وارد کردن"))}</button>
        <input type="file" accept="application/json,.json" data-gchange-import-file hidden>
        <button type="button" data-gchange-action="export" ${exportEnabled ? "" : "disabled"} title="${esc(exportTitle)}">${esc(say("Export", "صدور"))}</button>
        <button type="button" data-gchange-action="reload">${esc(say("Refresh", "به‌روزرسانی"))}</button>
        <span data-gchange-page-size>${esc(say("server page size", "اندازهٔ صفحهٔ کارنامه"))}: ${pageSize}</span>
      </div>`;
  }

  function renderTabs(): string {
    const tabs: [GlobalChangesTab, string, string][] = [
      ["definitions", "Specifications", "مشخصات"],
      ["change", "If/Then Statements", "گزاره‌های اگر/آنگاه"],
      ["drive", "Run Plan", "طرح اجرا"],
      ["runs", "Runs", "اجراها"],
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        ([key, en, persian]) =>
          `<button type="button" role="tab" data-gchange-tab="${key}" aria-selected="${state.tab === key}">${esc(say(en, persian))}</button>`,
      )
      .join("")}</div>`;
  }

  function renderDefinitions(): string {
    const list = state.list;
    if (!list) {
      return `<div class="cp-calendar-empty">${esc(say("The register has not been read yet.", "فهرست هنوز خوانده نشده است."))}</div>`;
    }
    const filtered = filterDefinitions(list, state.query);
    // The list route reads `limit` and nothing else, so a name filter is honest only when
    // it says which page it ran over.
    const filterNote = list.query
      ? `<p class="cp-register-notice" data-gchange-filter-note>${esc(
        say(
          `The list route serves only a page size; the name filter ran in this browser over the ${list.page_size} rows the page returned.`,
          `مسیر فهرست تنها اندازهٔ صفحه می‌دهد؛ پالایش نام در همین مرورگر روی ${list.page_size} ردیف این صفحه اجرا شد.`,
        ),
      )}</p>`
      : "";
    const controls = `<div class="cp-register-filters" data-gchange-filters><label>${esc(say("Find by name", "جست‌وجو بر اساس نام"))}<input type="search" data-gchange-query value="${esc(state.query)}" aria-label="${esc(say("Filter the listed specifications by name", "پالایش مشخصات فهرست‌شده بر اساس نام"))}"></label></div>`;
    if (!filtered.length) {
      return `${controls}${filterNote}<div class="cp-calendar-empty" data-gchange-list-empty>${esc(
        state.query
          ? say("No saved specification on this page carries that name.", "هیچ مشخصهٔ ذخیره‌شده‌ای در این صفحه این نام را ندارد.")
          : say("This project has no saved global change specification yet.", "این پروژه هنوز هیچ مشخصهٔ تغییر سراسری ذخیره‌شده‌ای ندارد."),
      )}</div>`;
    }
    const rows = filtered
      .map(
        (row) => `<tr data-gchange-definition-row data-definition-id="${esc(row.definition_id)}" data-revision="${row.revision}" data-owned="${row.owned}">
          <td><code data-gchange-definition-id>${esc(row.definition_id)}</code></td>
          <td><strong>${esc(row.name)}</strong></td>
          <td>${esc(row.subject)}</td>
          <td>${row.statement_count}</td>
          <td>${esc(audienceLabel(row.available_to))}</td>
          <td>${row.revision}</td>
          <td>${esc(row.updated_at)}</td>
          <td>${esc(row.updated_by)}</td>
          <td><button type="button" data-gchange-action="open" data-definition-id="${esc(row.definition_id)}">${esc(say("Modify", "ویرایش"))}</button></td>
        </tr>`,
      )
      .join("");
    // Help names the row action "Modify: Displays the settings for a selected specification"
    // (pages.txt:32209), so the caption is Help's word. The action id stays `open`, which is what
    // the harness selectors and the runs tab already read.
    return `${controls}${filterNote}
      <div class="cp-table-scroll"><table class="cp-register-table" data-gchange-list><thead><tr>
        <th>${esc(say("Id", "شناسه"))}</th>
        <th>${esc(say("Name", "نام"))}</th>
        <th>${esc(say("Subject", "موضوع"))}</th>
        <th>${esc(say("Statements", "گزاره‌ها"))}</th>
        <th>${esc(say("Available To", "در دسترس"))}</th>
        <th>${esc(say("Rev", "ویرایش"))}</th>
        <th>${esc(say("Updated", "به‌روزرسانی"))}</th>
        <th>${esc(say("By", "کاربر"))}</th>
        <th></th>
      </tr></thead><tbody>${rows}</tbody></table></div>
      <p class="cp-register-notice" data-gchange-delete-guard>${esc(
        say(
          "Deleting sends the revision this window is looking at, so a specification changed elsewhere comes back as a conflict instead of disappearing.",
          "حذف همان شمارهٔ ویرایشی را می‌فرستد که این پنجره دیده است؛ اگر مشخصه جای دیگری تغییر کرده باشد پاسخ تضاد است نه ناپدید شدن.",
        ),
      )}</p>`;
  }

  /**
   * Help's `User:` cell (pages.txt:32204): "Click and select a user name to make the
   * specification available to this user." The directory behind it is an administration route, so
   * the picker appears only when the caller's loader answered with names; otherwise the cell stays
   * a typed id and says which gate refused. Never a silently empty picker — the split
   * `workspace-tracking-layouts.ts:146-153` already documents for the same route.
   */
  function renderUserField(): string {
    const label = say("User", "کاربر");
    const who = say("User the specification is shared with", "کاربری که مشخصه با او مشترک است");
    const directory = state.userDirectory;
    const shared = state.editing.shared_with;
    if (directory.status === "loading") {
      return `<label>${esc(label)}<input type="text" value="${esc(shared)}" disabled aria-label="${esc(who)}"><small data-gchange-user-reason>${esc(say("reading the user directory…", "در حال خواندن فهرست کاربران…"))}</small></label>`;
    }
    if (directory.status === "ready" && directory.rows.length) {
      return `<label>${esc(label)}<select data-gchange-field="shared_with" data-gchange-user-count="${directory.rows.length}" aria-label="${esc(who)}">
          <option value="">${esc(say("— user —", "— کاربر —"))}</option>
          ${directory.rows
            .map(
              (user) =>
                `<option value="${esc(user.userId)}" ${shared === user.userId ? "selected" : ""}>${esc(user.loginName)}${user.personalName ? ` · ${esc(user.personalName)}` : ""}</option>`,
            )
            .join("")}
        </select></label>`;
    }
    const reason =
      directory.reason ??
      say(
        "The user directory is an administration route this session may not read, so the id is typed here.",
        "فهرست کاربران مسیر مدیریتی است و این نشست اجازهٔ خواندنش را ندارد، پس شناسه اینجا تایپ می‌شود.",
      );
    return `<label>${esc(label)}<input type="text" data-gchange-field="shared_with" value="${esc(shared)}" aria-label="${esc(who)}"><small data-gchange-user-reason>${esc(reason)}</small></label>`;
  }

  function renderEditor(): string {
    const catalogue = state.catalogue;
    const { maxStatements, maxNameChars } = bounds();
    const definition = state.definition;
    const audiences = catalogue?.available_to ?? [];
    const subjects = catalogue?.subjects ?? [];
    const unsupportedSubjects = (catalogue?.subjects_named_in_help ?? []).filter(
      (subject) => !subjects.includes(subject),
    );
    // Two of the Modify dialog's captions are Help's own words, which the v1 window had renamed:
    // "Global Change Name: Type a name to identify the specification" (pages.txt:33189) and
    // "Select Subject Area: Choose the subject area…" (:33183). The box's `Name` column header
    // (pages.txt:32196) is painted by `renderDefinitions`, so both Help captions exist.
    const head = `<div class="cp-register-filters" data-gchange-editor-head>
        <label>${esc(say("Global Change Name", "نام تغییر سراسری"))}<input type="text" data-gchange-field="name" maxlength="${maxNameChars || 0}" value="${esc(state.editing.name)}" aria-label="${esc(say("Specification name", "نام مشخصه"))}"><small data-gchange-name-count>${state.editing.name.length}/${maxNameChars || "?"}</small></label>
        <label>${esc(say("Select Subject Area", "انتخاب حوزهٔ موضوع"))}<select data-gchange-field="subject">${subjects
          .map(
            (subject) =>
              `<option value="${esc(subject)}" ${state.editing.subject === subject ? "selected" : ""}>${esc(subject)}${subject === GLOBAL_CHANGE_SUPPORTED_SUBJECT ? "" : ` — ${esc(say("no evaluator in v1", "ارزیاب در نسخهٔ اول ندارد"))}`}</option>`,
          )
          .join("")}</select></label>
        <label>${esc(say("Available To", "در دسترس"))}<select data-gchange-field="available_to">${audiences
          .map(
            (audience) =>
              `<option value="${esc(audience)}" ${state.editing.available_to === audience ? "selected" : ""}>${esc(audienceLabel(audience))}</option>`,
          )
          .join("")}</select></label>
        ${state.editing.available_to === "another-user" ? renderUserField() : ""}
      </div>
      ${unsupportedSubjects.length
        ? `<p class="cp-register-notice" data-gchange-subject-gap>${esc(
          say(
            `Help names ${unsupportedSubjects.join(", ")} too, but the register accepts no subject besides ${subjects.join(", ")} and the v1 engine evaluates activities only.`,
            `Help موارد ${unsupportedSubjects.join(", ")} را هم نام می‌برد، اما فهرست موضوعی جز ${subjects.join(", ")} را نمی‌پذیرد و موتور نسخهٔ اول تنها فعالیت‌ها را ارزیابی می‌کند.`,
          ),
        )}</p>`
        : ""}
      ${definition ? renderOwnership(definition) : ""}`;

    const statements = state.editing.statements.map((statement, index) => renderStatement(statement, index)).join("");
    const atLimit = maxStatements > 0 && state.editing.statements.length >= maxStatements;
    const opened = Boolean(state.editing.definition_id);
    return `${head}
      <div data-gchange-statements>${statements || `<div class="cp-calendar-empty" data-gchange-no-statements>${esc(say("A specification needs at least one If/Then statement.", "یک مشخصه به دستکم یک گزارهٔ اگر/آنگاه نیاز دارد."))}</div>`}</div>
      <div class="cp-register-toolbar" data-gchange-editor-actions data-gchange-clipboard="${state.clipboard ? "set" : "empty"}">
        <button type="button" data-gchange-action="add-statement" ${atLimit || !canRecord ? "disabled" : ""} title="${esc(atLimit ? say(`The register stores at most ${maxStatements} statements`, `فهرست بیش از ${maxStatements} گزاره ذخیره نمی‌کند`) : say("Add another If/Then statement", "افزودن گزارهٔ اگر/آنگاه دیگر"))}">${esc(say("Add statement", "افزودن گزاره"))}</button>
        <button type="button" data-gchange-action="move-up" ${canRecord ? "" : "disabled"}>${esc(say("Move up", "انتقال به بالا"))}</button>
        <button type="button" data-gchange-action="move-down" ${canRecord ? "" : "disabled"}>${esc(say("Move down", "انتقال به پایین"))}</button>
        <button type="button" data-gchange-action="paste-statement" ${state.clipboard && canRecord ? "" : "disabled"} title="${esc(state.clipboard
          ? say("Paste adds the cut or copied statement at the bottom of the list.", "چسباندن گزارهٔ بریده یا رونوشت‌شده را به انتهای فهرست می‌افزاید.")
          : say("Nothing is on the clipboard: Cut or Copy a statement first.", "چیزی در حافظهٔ موقت نیست؛ ابتدا یک گزاره را ببرید یا رونوشت کنید."))}">${esc(say("Paste", "چسباندن"))}</button>
        <button type="button" data-gchange-action="save" ${canRecord ? "" : "disabled"}>${esc(
          opened ? say("Save revision", "ذخیرهٔ ویرایش") : say("Save specification", "ذخیرهٔ مشخصه"),
        )}</button>
        <button type="button" data-gchange-action="copy" ${opened && canRecord ? "" : "disabled"} title="${esc(say("The copy needs a new name; the register refuses a duplicate.", "رونوشت به نامی تازه نیاز دارد؛ فهرست نام تکراری را رد می‌کند."))}">${esc(say("Copy", "رونوشت"))}</button>
        <button type="button" data-gchange-action="delete" ${opened && canRecord ? "" : "disabled"}>${esc(say("Delete", "حذف"))}</button>
        <button type="button" data-gchange-action="availability" ${opened && canRecord && state.editing.available_to !== (definition?.available_to ?? "") ? "" : "disabled"}>${esc(say("Set availability", "تنظیم دسترس‌پذیری"))}</button>
        <button type="button" data-gchange-action="plan" ${opened && drivable() ? "" : "disabled"} title="${esc(drivable() ? say("Issue the ordered preview/apply requests for this specification", "صدور درخواست‌های پیش‌نمایش/اعمال به ترتیب برای این مشخصه") : say(`The v1 engine evaluates ${GLOBAL_CHANGE_SUPPORTED_SUBJECT} only, so no plan is issued for this subject.`, `موتور نسخهٔ اول تنها ${GLOBAL_CHANGE_SUPPORTED_SUBJECT} را ارزیابی می‌کند، بنابراین طرحی برای این موضوع صادر نمی‌شود.`))}">${esc(say("Plan a run", "طرح اجرای"))}</button>
      </div>
      ${renderNotSupported()}`;
  }

  function renderOwnership(definition: GlobalChangeDefinition): string {
    return `<p class="cp-register-notice" data-gchange-ownership>${esc(say("Opened at revision", "باز شده در ویرایش"))} ${definition.revision} · ${esc(say("created by", "ایجادکننده"))} ${esc(definition.created_by)} · ${esc(definition.created_at)}${
      definition.can_edit === false
        ? ` · ${esc(say("Only its owner may edit it; the register refuses this session.", "تنها مالک آن را ویرایش می‌کند؛ فهرست این نشست را رد می‌کند."))}`
        : ""
    }</p>`;
  }

  /** The v1 limits, stated twice on purpose. */
  function renderNotSupported(): string {
    const gaps = state.catalogue?.not_supported;
    // `parseCatalogue` reads each flag as `value === true`, but the register serves these as
    // *reason strings* (`else_assignments: "p6-global-change-api.v1 carries one action per
    // statement"`), so against real data every flag below is false and only `functions` — a
    // genuine list — survives. The plan's own `caveats` are therefore rendered beside this
    // paragraph rather than replaced by it; see the report's gap note.
    const items: string[] = [];
    if (gaps) {
      items.push(say("no Else branch: v1 carries one action per statement", "بدون شاخهٔ Else: نسخهٔ اول یک کنش برای هر گزاره دارد"));
      items.push(say('no "&" text concatenation operator', 'بدون عملگر الحاق متن "&"'));
      if (gaps.functions.length) items.push(`${say("no functions", "بدون تابع")}: ${esc(gaps.functions.join(", "))}`);
      items.push(say('no blank-field (" ") search operand', 'بدون عملگر جست‌وجوی فیلد خالی (" ")'));
      // CB-68 closed the row-selection gap (Help p.19 step 5), so this paragraph no longer
      // claims it: a ceiling the build has passed must be struck from the list, not kept as
      // a hedge. What v1 really still cannot do is one statement per apply - see the drive
      // tab's own ceiling text.
    }
    if (!items.length) return "";
    return `<p class="cp-register-notice" data-gchange-not-supported>${esc(say("This build does not offer:", "این نسخه ارائه نمی‌کند:"))} ${esc(items.join(" · "))}</p>`;
  }

  /**
   * One If/Then statement. Three of Help's Modify-dialog controls live here and were missing
   * before CB-40: the `+/-` that hides the rows ("If: Click the plus or minus sign to show or
   * hide rows in the global change statement", pages.txt:33190), the Any/All chooser, which Help
   * captions `Parameter` (:33191), and the per-statement `Cut` / `Copy` (:33228-33229). `Cut` and
   * `Copy` stay outside the collapsible body: hiding rows must not hide the statement's identity.
   */
  function renderStatement(statement: StatementDraft, index: number): string {
    const collapsed = state.collapsed.has(statement);
    const conditions = statement.conditions
      .map((condition, position) => renderCondition(condition, index, position))
      .join("");
    const assignments = statement.assignments
      .map((assignment, position) => renderAssignment(assignment, index, position))
      .join("");
    const body = collapsed
      ? `<p class="cp-register-notice" data-gchange-rows-hidden>${esc(
        say(
          "Rows hidden. The statement keeps its position and still runs in this order.",
          "ردیف‌ها پنهان‌اند. گزاره جایگاهش را نگه می‌دارد و همچنان در همین ترتیب اجرا می‌شود.",
        ),
      )}</p>`
      : `<label>${esc(say("Parameter", "پارامتر"))}<select data-gchange-action="match" data-index="${index}">
          <option value="all" ${statement.match === "all" ? "selected" : ""}>${esc(say("All of the following", "همهٔ موارد زیر"))}</option>
          <option value="any" ${statement.match === "any" ? "selected" : ""}>${esc(say("Any of the following", "هر یک از موارد زیر"))}</option>
        </select></label>
        <div class="cp-gchange-rows" data-gchange-conditions>${conditions}</div>
        <button type="button" data-gchange-action="add-condition" data-index="${index}" ${canRecord ? "" : "disabled"}>${esc(say("Add condition", "افزودن شرط"))}</button>
        <div class="cp-gchange-rows" data-gchange-assignments>${assignments}</div>
        <button type="button" data-gchange-action="add-assignment" data-index="${index}" ${canRecord ? "" : "disabled"}>${esc(say("Add assignment", "افزودن انتساب"))}</button>
        <button type="button" data-gchange-action="remove-statement" data-index="${index}" ${canRecord ? "" : "disabled"}>${esc(say("Remove statement", "حذف گزاره"))}</button>`;
    return `<fieldset class="cp-gchange-statement" data-gchange-statement="${index}" data-gchange-collapsed="${collapsed}">
      <legend>${index + 1}. ${esc(say("Statement", "گزاره"))} · ${esc(say("run order follows this list", "ترتیب اجرا این فهرست را دنبال می‌کند"))}
        <button type="button" data-gchange-action="collapse-statement" data-index="${index}" aria-expanded="${String(!collapsed)}" title="${esc(collapsed
          ? say("Show rows", "نمایش ردیف‌ها")
          : say("Hide rows", "پنهان‌کردن ردیف‌ها"))}">${collapsed ? "+" : "−"}</button>
        <button type="button" data-gchange-action="cut-statement" data-index="${index}" ${canRecord ? "" : "disabled"} title="${esc(say("Cut removes the statement from the list and keeps it for Paste.", "بریدن گزاره را از فهرست برمی‌دارد و برای چسباندن نگه می‌دارد."))}">${esc(say("Cut", "بریدن"))}</button>
        <button type="button" data-gchange-action="copy-statement" data-index="${index}" ${canRecord ? "" : "disabled"} title="${esc(say("Copy keeps the statement in the list and holds a clone for Paste.", "رونوشت گزاره را در فهرست نگه می‌دارد و یک همتا برای چسباندن نگه می‌دارد."))}">${esc(say("Copy", "رونوشت"))}</button>
      </legend>
      ${body}
    </fieldset>`;
  }

  function renderCondition(condition: ConditionDraft, statementIndex: number, position: number): string {
    const fields = filterableFields(state.catalogue);
    const operators = operatorsForField(state.catalogue, condition.field, "filter");
    const enums = enumValuesForField(state.catalogue, condition.field);
    const needsValue = !NO_VALUE_OPERATORS.includes(condition.operator);
    const selected = condition.values.length ? condition.values : [condition.value];
    const valueCell = enums
      ? `<select data-gchange-cell="condition-value" data-index="${statementIndex}" data-position="${position}" ${condition.operator === "in" || condition.operator === "not_in" ? "multiple" : ""}>${enums
        .map((value) => `<option value="${esc(value)}" ${selected.includes(value) ? "selected" : ""}>${esc(value)}</option>`)
        .join("")}</select>`
      : `<input type="text" data-gchange-cell="condition-value" data-index="${statementIndex}" data-position="${position}" value="${esc(condition.value)}" ${needsValue ? "" : "disabled"}>`;
    return `<div class="cp-gchange-row" data-gchange-condition-row data-index="${statementIndex}" data-position="${position}">
      <span>${esc(say("If", "اگر"))}</span>
      <select data-gchange-cell="condition-field" data-index="${statementIndex}" data-position="${position}">
        <option value="">${esc(say("— field —", "— فیلد —"))}</option>
        ${fields.map((field) => `<option value="${esc(field.name)}" ${condition.field === field.name ? "selected" : ""}>${esc(field.name)} (${esc(field.kind)})</option>`).join("")}
      </select>
      ${operators.length
        ? `<select data-gchange-cell="condition-operator" data-index="${statementIndex}" data-position="${position}">${operators.map((operator) => `<option value="${esc(operator)}" ${condition.operator === operator ? "selected" : ""}>${esc(operatorLabel(operator))}</option>`).join("")}</select>`
        : `<span data-gchange-operator-missing>${esc(say("pick a filterable field first", "ابتدا یک فیلد فیلترپذیر انتخاب کنید"))}</span>`}
      ${valueCell}
      <button type="button" data-gchange-action="remove-condition" data-index="${statementIndex}" data-position="${position}" ${canRecord ? "" : "disabled"}>×</button>
    </div>`;
  }

  function renderAssignment(assignment: AssignmentDraft, statementIndex: number, position: number): string {
    const fields = assignableFields(state.catalogue);
    const operators = operatorsForField(state.catalogue, assignment.field, "action");
    const enums = enumValuesForField(state.catalogue, assignment.field);
    // Help's Modify row puts two operand cells after the operator of a pair statement
    // (pages.txt:33196-33197) and names them at :34505-34507; the second cell is what CB-66c adds. The
    // first keeps `assignment-value` - every existing read, repaint and paste of a row addresses it -
    // and carries the text to find.
    const valueCell = takesPair(assignment.operator)
      ? `<input type="text" data-gchange-cell="assignment-value" data-index="${statementIndex}" data-position="${position}" value="${esc(assignment.value)}" aria-label="${esc(say("Find text", "متن یافتن"))}">`
        + `<input type="text" data-gchange-cell="assignment-replace" data-index="${statementIndex}" data-position="${position}" value="${esc(assignment.replace)}" aria-label="${esc(say("Replace with", "جایگزینی با"))}">`
      : enums
        ? `<select data-gchange-cell="assignment-value" data-index="${statementIndex}" data-position="${position}">${enums
          .map((value) => `<option value="${esc(value)}" ${assignment.value === value ? "selected" : ""}>${esc(value)}</option>`)
          .join("")}</select>`
        : `<input type="text" data-gchange-cell="assignment-value" data-index="${statementIndex}" data-position="${position}" value="${esc(assignment.value)}">`;
    return `<div class="cp-gchange-row" data-gchange-assignment-row data-index="${statementIndex}" data-position="${position}">
      <span>${esc(say("Then", "آنگاه"))}</span>
      <select data-gchange-cell="assignment-field" data-index="${statementIndex}" data-position="${position}">
        <option value="">${esc(say("— field —", "— فیلد —"))}</option>
        ${fields.map((field) => `<option value="${esc(field.name)}" ${assignment.field === field.name ? "selected" : ""}>${esc(field.name)} (${esc(field.kind)})</option>`).join("")}
      </select>
      ${operators.length
        ? `<select data-gchange-cell="assignment-operator" data-index="${statementIndex}" data-position="${position}">${operators.map((operator) => `<option value="${esc(operator)}" ${assignment.operator === operator ? "selected" : ""}>${esc(operatorLabel(operator))}</option>`).join("")}</select>`
        : `<span data-gchange-operator-missing>${esc(say("pick an assignable field first", "ابتدا یک فیلد قابل انتساب انتخاب کنید"))}</span>`}
      ${valueCell}
      <button type="button" data-gchange-action="remove-assignment" data-index="${statementIndex}" data-position="${position}" ${canRecord ? "" : "disabled"}>×</button>
    </div>`;
  }

  function renderDrive(): string {
    const plan = state.plan;
    if (!plan) {
      return `<div class="cp-calendar-empty" data-gchange-plan-empty>${esc(
        canRecord
          ? say("Open a saved specification and press Plan a run: the register issues the ordered preview/apply requests.", "یک مشخصهٔ ذخیره‌شده باز کنید و «طرح اجرا» را بزنید: فهرست درخواست‌های پیش‌نمایش/اعمال را به ترتیب صادر می‌کند.")
          : say("Planning and applying a run are writes; this session may read the register and its history only.", "طرح‌ریزی و اجرای تغییر نوشتن است؛ این نشست تنها خواندن فهرست و تاریخچه را مجاز است."),
      )}</div>`;
    }
    const stopped = sequenceStopped();
    // Help p.19 step 5 gates step 7: a commit with no ticked row is not a change the operator
    // asked for, so the accept control stays armed only while the report has a selection.
    const selectedCount = state.preview ? selectionInPreviewOrder(state.preview, state.previewSelected).length : 0;
    const rows = plan.statements
      .map((step) => {
        const outcome = state.drive.find((row) => row.position === step.position);
        const applyEnabled = canRecord && !state.busy && !stopped && state.previewPosition === step.position && Boolean(state.preview) && selectedCount > 0;
        const previewEnabled = canRecord && !state.busy && !stopped && outcome?.state !== "applied";
        return `<tr data-gchange-step="${step.position}" data-digest="${esc(step.digest)}" data-state="${outcome?.state ?? "planned"}">
          <td>${step.position + 1}</td>
          <td><code>${esc(step.digest.slice(0, 12))}</code></td>
          <td data-gchange-step-state>${esc(outcome?.state ?? "planned")}</td>
          <td>${outcome?.matched_count ?? "—"}</td>
          <td>${outcome?.unchanged_count ?? "—"}</td>
          <td>${outcome?.truncated ? esc(say("truncated", "بریده")) : "—"}</td>
          <td><code>${esc(outcome?.run_id ?? "")}</code></td>
          <td data-gchange-step-error>${outcome?.error_code ? esc(errorText(outcome.error_code)) : ""}</td>
          <td>
            <button type="button" data-gchange-action="preview-step" data-position="${step.position}" ${previewEnabled ? "" : "disabled"}>${esc(say("Preview", "پیش‌نمایش"))}</button>
            <button type="button" data-gchange-action="apply-step" data-position="${step.position}" ${applyEnabled ? "" : "disabled"} title="${esc(say("Help's Commit Changes: writes the rows ticked in the report below", "تأیید تغییرات در Help: ردیف‌های علامت‌خورده در گزارش زیر را می‌نویسد"))}">${esc(say("Commit Changes", "تأیید تغییرات"))}</button>
          </td>
        </tr>`;
      })
      .join("");
    return `<div class="cp-register-filters" data-gchange-plan-head>
        <span>${esc(say("Plan", "طرح"))}: <code>${esc(plan.plan_id)}</code></span>
        <span>${esc(say("Specification", "مشخصه"))}: ${esc(plan.definition.name)} · ${esc(say("rev", "ویرایش"))} ${plan.definition.revision}</span>
        <span>${esc(say("Issued against project revision", "صادر شده مقابل ویرایش پروژه"))} ${plan.expected_revision}</span>
        <span>${esc(say("Steps", "گام‌ها"))}: ${plan.statements.length}</span>
        <button type="button" data-gchange-action="drive-next" ${canRecord && !state.busy && !stopped ? "" : "disabled"}>${esc(say("Preview next statement", "پیش‌نمایش گزارهٔ بعدی"))}</button>
        <button type="button" data-gchange-action="replan" ${canRecord && !state.busy ? "" : "disabled"}>${esc(say("Fresh plan", "طرح تازه"))}</button>
        <button type="button" data-gchange-action="report" ${canRecord && !state.busy && state.drive.length ? "" : "disabled"}>${esc(say("Report drive to register", "گزارش اجرا به فهرست"))}</button>
      </div>
      <p class="cp-register-notice" data-gchange-drive-warning>${esc(
        say(
          "One statement at a time: v1 has no whole-program transaction. A statement whose filter matches nothing is refused with GLOBAL_CHANGE_NO_MATCHES, and because later statements usually filter on what earlier ones wrote, running a finished specification again is not a no-op — it normally fails on the second pass. This window stops the sequence at the first refusal.",
          "یک گزاره در هر نوبت: نسخهٔ اول تراکنش کل برنامه ندارد. گزاره‌ای که فیلترش چیزی پیدا نکند با GLOBAL_CHANGE_NO_MATCHES رد می‌شود و چون گزاره‌های بعدی معمولاً بر پایهٔ آنچه گزاره‌های پیشین نوشته‌اند فیلتر می‌کنند، اجرای دوبارهٔ یک مشخصهٔ کامل‌شده بی‌اثر نیست — معمولاً در دور دوم شکست می‌خورد. این پنجره پس از نخستین رد متوقف می‌شود.",
        ),
      )}</p>
      ${plan.caveats.length ? `<ul data-gchange-caveats>${plan.caveats.map((caveat) => `<li>${esc(caveat)}</li>`).join("")}</ul>` : ""}
      <div class="cp-table-scroll"><table class="cp-register-table" data-gchange-plan-table><thead><tr>
        <th>#</th><th>${esc(say("Digest", "اثر انگشت"))}</th><th>${esc(say("State", "وضعیت"))}</th>
        <th>${esc(say("Matched", "منطبق"))}</th><th>${esc(say("Unchanged", "بدون تغییر"))}</th>
        <th>${esc(say("Rows", "ردیف‌ها"))}</th><th>${esc(say("Run", "اجرا"))}</th><th>${esc(say("Refusal", "رد"))}</th><th></th>
      </tr></thead><tbody>${rows}</tbody></table></div>
      ${renderPreviewTable()}
      ${state.receipt ? renderReceipt() : ""}`;
  }

  function renderPreviewTable(): string {
    const preview = state.preview;
    if (!preview) {
      return `<div class="cp-calendar-empty" data-gchange-preview-empty>${esc(say("No preview on screen. Each apply needs the token its own preview returned.", "هیچ پیش‌نمایشی روی صفحه نیست. هر اعمال به توکن پیش‌نمایش خودش نیاز دارد."))}</div>`;
    }
    const ticked = selectionInPreviewOrder(preview, state.previewSelected);
    const allTicked = ticked.length === preview.rows.length && preview.rows.length > 0;
    const rows = preview.rows
      .map(
        (row) => {
          const on = state.previewSelected.has(row.activity_id);
          return `<tr data-gchange-preview-row data-activity-id="${esc(row.activity_id)}" data-record-revision="${row.record_revision}" data-gchange-row-selected="${on ? "yes" : "no"}">
          <td><input type="checkbox" data-gchange-action="select-row" data-activity-id="${esc(row.activity_id)}" ${on ? "checked" : ""} aria-label="${esc(say("Commit this row", "اعمال این ردیف"))}: ${esc(row.activity_id)}" /></td>
          <td><code>${esc(row.activity_id)}</code></td>
          <td>${esc(row.label)}</td>
          <td>${esc(cellText(row.before))}</td>
          <td>${esc(cellText(row.after))}</td>
          <td>${row.record_revision}</td>
        </tr>`;
        },
      )
      .join("");
    return `<div class="cp-table-scroll" data-gchange-preview-shown="${ticked.length}" data-gchange-preview-rows="${preview.rows.length}"><table class="cp-register-table" data-gchange-preview-table><caption>${esc(say("Preview of statement", "پیش‌نمایش گزارهٔ"))} ${(state.previewPosition ?? 0) + 1} · ${preview.matched_count} ${esc(say("matched", "منطبق"))} · ${preview.unchanged_count} ${esc(say("unchanged", "بدون تغییر"))} · ${ticked.length} ${esc(say("selected", "انتخاب‌شده"))}${preview.truncated ? ` · ${esc(say("rows truncated", "ردیف‌ها بریده شده‌اند"))}` : ""}</caption><thead><tr>
        <th><input type="checkbox" data-gchange-action="select-all" ${allTicked ? "checked" : ""} aria-label="${esc(say("Select every row of the report", "انتخاب همهٔ ردیف‌های گزارش"))}" /></th>
        <th>${esc(say("Activity", "فعالیت"))}</th><th>${esc(say("Label", "برچسب"))}</th>
        <th>${esc(say("Before", "پیش"))}</th><th>${esc(say("After", "پس"))}</th>
        <th>${esc(say("Record rev", "ویرایش رکورد"))}</th>
      </tr></thead><tbody>${rows}</tbody></table></div>
      ${renderReportToolbar(preview)}
      ${preview.unsupported.length
        ? `<p class="cp-register-notice" data-gchange-preview-unsupported>${esc(say("The engine marked these unsupported:", "موتور این‌ها را پشتیبانی‌نشده دانسته:"))} ${esc(preview.unsupported.join(", "))}</p>`
        : ""}`;
  }

  /**
   * The two controls Help hangs on the report itself - p.19 step 6 "To save the report, click
   * Save to File and type a name for the report. The report saves as an ASCII document"
   * (pages.txt:23938-23939) and step 7's "Cancel Changes" (:23940-23941). Which save branch ran
   * is stamped the same way Export's is, so the witness reports the served branch.
   */
  function renderReportToolbar(preview: GlobalChangePreview): string {
    const ticked = selectionInPreviewOrder(preview, state.previewSelected).length;
    return `<div class="cp-register-toolbar" data-gchange-report-toolbar data-gchange-report-mode="${esc(state.lastReportMode)}">
        <span data-gchange-report-count>${esc(say("Rows selected", "ردیف‌های انتخاب‌شده"))}: ${ticked} / ${preview.rows.length}</span>
        <button type="button" data-gchange-action="save-report" ${state.busy ? "disabled" : ""} title="${esc(say("Writes this report as an ASCII document, under the name you type", "این گزارش را به‌صورت یک سند ASCII با نامی که می‌نویسید ذخیره می‌کند"))}">${esc(say("Save to File", "ذخیره در فایل"))}</button>
        <button type="button" data-gchange-action="cancel-preview" ${state.busy ? "disabled" : ""} title="${esc(say("Help's Cancel Changes: drops this report; nothing of it was written", "لغو تغییرات در Help: این گزارش را کنار می‌گذارد؛ چیزی از آن نوشته نشده است"))}">${esc(say("Cancel Changes", "لغو تغییرات"))}</button>
      </div>`;
  }

  function renderReceipt(): string {
    const receipt = state.receipt;
    if (!receipt) return "";
    return `<p class="cp-calendar-notice" data-state="ok" data-gchange-receipt>${esc(say("Reported to the register", "به فهرست گزارش شد"))} · ${receipt.applied} ${esc(say("applied", "اعمال‌شده"))} · ${receipt.failed} ${esc(say("failed", "ناموفق"))} · ${receipt.skipped} ${esc(say("skipped", "پریده"))} · ${esc(say("runs", "اجراها"))} ${receipt.run_ids.map((runId) => `<code>${esc(runId)}</code>`).join(", ")}</p>`;
  }

  function renderRuns(): string {
    if (!state.runs.length) {
      return `<div class="cp-calendar-empty" data-gchange-runs-empty>${esc(say("This project has no global change run yet.", "این پروژه هنوز هیچ اجرای تغییر سراسری ندارد."))}</div>`;
    }
    const rows = state.runs
      .map(
        (run) => `<tr data-gchange-run-row data-run-id="${esc(run.run_id)}" data-status="${esc(run.status)}">
          <td><code>${esc(run.run_id)}</code></td>
          <td>${esc(run.status)}</td>
          <td>${esc(run.actor)}</td>
          <td>${esc(run.applied_at)}</td>
          <td>${run.project_revision_before} → ${run.project_revision_after}</td>
          <td>${run.matched_count}</td>
          <td>${run.affected_count}</td>
          <td><code>${esc(run.plan_sha256.slice(0, 12))}</code></td>
          <td><button type="button" data-gchange-action="open-run" data-run-id="${esc(run.run_id)}" ${state.selectedRunId === run.run_id ? "disabled" : ""}>${esc(say("Open", "باز کردن"))}</button></td>
        </tr>`,
      )
      .join("");
    return `<div class="cp-table-scroll"><table class="cp-register-table" data-gchange-runs><thead><tr>
        <th>${esc(say("Run", "اجرا"))}</th><th>${esc(say("Status", "وضعیت"))}</th><th>${esc(say("Actor", "کاربر"))}</th>
        <th>${esc(say("Applied", "زمان اعمال"))}</th><th>${esc(say("Project rev", "ویرایش پروژه"))}</th>
        <th>${esc(say("Matched", "منطبق"))}</th><th>${esc(say("Affected", "تأثیرگرفته"))}</th><th>${esc(say("Plan sha", "اثر طرح"))}</th><th></th>
      </tr></thead><tbody>${rows}</tbody></table></div>
      ${renderRunEntries()}
      <p class="cp-register-notice" data-gchange-run-immutable>${esc(
        say(
          "A stored run is an audit record: the engine serves no write to it, and applying changes belongs to the preview/apply steps above.",
          "اجرای ذخیره‌شده یک سابقهٔ ممیزی است: موتور هیچ نوشتنی برایش ارائه نمی‌کند و اعمال تغییرات به گام‌های پیش‌نمایش/اعمال بالا تعلق دارد.",
        ),
      )}</p>`;
  }

  function renderRunEntries(): string {
    const run = state.runs.find((candidate) => candidate.run_id === state.selectedRunId);
    if (!run) return "";
    const entries = run.entries
      .map(
        (entry) => `<tr data-gchange-run-entry data-activity-id="${esc(entry.activity_id)}">
          <td><code>${esc(entry.activity_id)}</code></td>
          <td>${esc(cellText(entry.before))}</td>
          <td>${esc(cellText(entry.after))}</td>
          <td>${entry.previous_record_revision} → ${entry.new_record_revision}</td>
        </tr>`,
      )
      .join("");
    return `<div class="cp-table-scroll"><table class="cp-register-table" data-gchange-run-detail><caption>${esc(run.run_id)} · ${esc(say("Applying a statement moves each activity's record revision, not the project revision.", "اعمال یک گزاره شمارهٔ ویرایش رکورد هر فعالیت را جابه‌جا می‌کند، نه ویرایش پروژه را."))}</caption><thead><tr>
        <th>${esc(say("Activity", "فعالیت"))}</th><th>${esc(say("Before", "پیش"))}</th><th>${esc(say("After", "پس"))}</th><th>${esc(say("Record rev", "ویرایش رکورد"))}</th>
      </tr></thead><tbody>${entries}</tbody></table></div>`;
  }

  // -- behaviour ---------------------------------------------------------

  async function loadRegister(): Promise<void> {
    state.status = "loading";
    render();
    const [catalogue, list] = await Promise.all([
      loadCatalogue(transport, context),
      listDefinitions(transport, context, { limit: state.limit, q: state.query }),
    ]);
    if (!catalogue.ok) {
      state.status = "error";
      state.errorCode = catalogue.error.code;
      render();
      return;
    }
    if (!list.ok) {
      state.status = "error";
      state.errorCode = list.error.code;
      render();
      return;
    }
    state.status = "ready";
    state.catalogue = catalogue.data;
    state.list = list.data;
    state.limit = list.data.limit;
    state.errorCode = null;
    if (!state.editing.definition_id) state.editing = newEditing(null, catalogue.data);
    render();
  }

  async function refreshList(): Promise<void> {
    const list = await listDefinitions(transport, context, { limit: state.limit, q: state.query });
    if (list.ok) state.list = list.data;
    render();
  }

  async function doOpen(definitionId: string): Promise<void> {
    state.busy = true;
    render();
    const result = await openDefinition(transport, context, definitionId);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Could not open the specification", "مشخصه باز نشد")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    adoptDefinition(result.data);
    state.plan = null;
    clearPreview();
    state.drive = [];
    state.receipt = null;
    state.tab = "change";
    state.notice = {
      kind: "ok",
      message: `${say("Opened", "باز شد")} ${result.data.name} · ${say("revision", "ویرایش")} ${result.data.revision}`,
    };
    render();
  }

  function adoptDefinition(definition: GlobalChangeDefinition): void {
    state.definition = definition;
    state.editing = newEditing(definition, state.catalogue);
    state.focusedStatement = definition.statements.length ? definition.statements.length - 1 : -1;
    // The drafts are new objects, so a hidden row from the previous document has no meaning here.
    state.collapsed.clear();
    // A specification already shared with another account needs the names on its first paint, not
    // only after the audience select is touched again.
    if (definition.available_to === "another-user") void ensureUsers();
  }

  function currentInput(): GlobalChangeDefinitionInput {
    return buildDefinitionInput({
      name: state.editing.name,
      subject: state.editing.subject,
      available_to: state.editing.available_to,
      shared_with: state.editing.shared_with,
      statements: state.editing.statements,
    });
  }

  async function doSave(): Promise<void> {
    if (state.busy) return;
    if (!canRecord) {
      refuseReadOnly("saving");
      return;
    }
    const input = currentInput();
    const local = validateDefinitionInput(input, state.catalogue);
    if (local) {
      state.notice = { kind: "warn", message: errorText(local) };
      render();
      return;
    }
    // A specification row is created at revision 1, so a window that never read one has no
    // number to send. The register answers `GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED` for
    // exactly that request; saying it here saves the round trip and the ambiguity.
    if (state.editing.definition_id && state.editing.revision === null) {
      state.notice = { kind: "warn", message: errorText("GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED") };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = state.editing.definition_id
      // The revision the window is looking at, not the project's.
      ? await updateDefinition(transport, context, state.editing.definition_id, input, state.editing.revision as number)
      : await createDefinition(transport, context, input);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Save failed", "ذخیره ناموفق بود")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    adoptDefinition(result.data);
    await refreshList();
    state.notice = { kind: "ok", message: `${say("Saved at revision", "در ویرایش ذخیره شد")} ${result.data.revision}` };
    options.onSaved?.(result.data);
    render();
  }

  async function doCopy(): Promise<void> {
    if (state.busy || !state.editing.definition_id) return;
    if (!canRecord) {
      refuseReadOnly("copying");
      return;
    }
    const source = state.editing.definition_id;
    // The register requires a new name, so the suggestion is made here and the server still
    // decides: a duplicate comes back as GLOBAL_CHANGE_DEFINITION_NAME_TAKEN.
    const suggested = suggestCopyName(state.editing.name, bounds().maxNameChars);
    state.busy = true;
    render();
    const result = await copyDefinition(transport, context, source, suggested);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Copy failed", "رونوشت ناموفق بود")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    adoptDefinition(result.data);
    await refreshList();
    state.notice = { kind: "ok", message: `${say("Copied to", "رونوشت شد به")} ${result.data.name}` };
    render();
  }

  async function doDelete(): Promise<void> {
    if (state.busy || !state.editing.definition_id) return;
    if (!canRecord) {
      refuseReadOnly("deleting");
      return;
    }
    const revision = state.editing.revision;
    if (revision === null) {
      state.notice = { kind: "warn", message: errorText("GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED") };
      render();
      return;
    }
    const definitionId = state.editing.definition_id;
    state.busy = true;
    render();
    const result = await deleteDefinition(transport, context, definitionId, revision);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Delete failed", "حذف ناموفق بود")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    state.definition = null;
    state.editing = newEditing(null, state.catalogue);
    state.plan = null;
    clearPreview();
    state.drive = [];
    state.receipt = null;
    state.tab = "definitions";
    await refreshList();
    state.notice = { kind: "ok", message: `${say("Deleted specification", "مشخصه حذف شد")} ${result.data.definition_id}` };
    render();
  }

  async function doAvailability(): Promise<void> {
    if (state.busy || !state.editing.definition_id) return;
    if (!canRecord) {
      refuseReadOnly("changing the audience");
      return;
    }
    const audience = state.editing.available_to;
    const sharedWith = state.editing.shared_with.trim();
    if (audience === "another-user" && !sharedWith) {
      state.notice = { kind: "warn", message: errorText("GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED") };
      render();
      return;
    }
    const revision = state.editing.revision;
    if (revision === null) {
      state.notice = { kind: "warn", message: errorText("GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED") };
      render();
      return;
    }
    state.busy = true;
    render();
    const result = await setDefinitionAvailability(transport, context, state.editing.definition_id, {
      available_to: audience,
      shared_with: audience === "another-user" ? sharedWith : null,
      revision,
    });
    state.busy = false;
    if (!result.ok) {
      // Publishing to all-users is the register's privilege question to answer. The window
      // never pre-permits it: whatever the server said is shown, and the stored audience
      // stays exactly as the register left it.
      state.notice = {
        kind: "error",
        message: `${say("Availability unchanged", "دسترس‌پذیری تغییر نکرد")} (${errorText(result.error.code)})`,
      };
      render();
      return;
    }
    adoptDefinition(result.data);
    await refreshList();
    state.notice = { kind: "ok", message: `${say("Available to", "در دسترس")} ${audienceLabel(result.data.available_to)}` };
    render();
  }

  async function doPlan(): Promise<void> {
    if (state.busy || !state.editing.definition_id) return;
    if (!canRecord) {
      refuseReadOnly("planning a run");
      return;
    }
    if (state.editing.subject !== GLOBAL_CHANGE_SUPPORTED_SUBJECT) {
      // The button is disabled for this too, and `disabled` is a hint a console bypasses: a
      // plan for a subject the engine never evaluates would end in a run record of a drive
      // that could not have run, so the handler refuses it as well.
      state.notice = {
        kind: "warn",
        message: say(
          `The v1 engine evaluates ${GLOBAL_CHANGE_SUPPORTED_SUBJECT} only, so no plan is issued for this subject.`,
          `موتور نسخهٔ اول تنها ${GLOBAL_CHANGE_SUPPORTED_SUBJECT} را ارزیابی می‌کند، بنابراین طرحی برای این موضوع صادر نمی‌شود.`,
        ),
      };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    // `/run-plan`'s `revision` field is the PROJECT revision the window read, not the
    // specification's; the register copies it into every plan body as `expected_revision`.
    const result = await planDefinitionRun(transport, context, state.editing.definition_id, {
      projectRevision: context.revision,
    });
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Planning failed", "طرح‌ریزی ناموفق بود")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    state.plan = result.data;
    clearPreview();
    state.receipt = null;
    state.drive = result.data.statements.map((step) => freezeRow({
      position: step.position,
      digest: step.digest,
      state: "planned",
      run_id: null,
      error_code: null,
      matched_count: null,
      unchanged_count: null,
      truncated: false,
    }));
    state.tab = "drive";
    state.notice = {
      kind: "warn",
      message: say(
        `Plan ${result.data.plan_id} issued for ${result.data.statements.length} statement(s). Read the warning below before applying: a finished drive cannot simply be run again.`,
        `طرح ${result.data.plan_id} برای ${result.data.statements.length} گزاره صادر شد. پیش از اعمال هشدار پایین را بخوانید: اجرای کامل‌شده را نمی‌توان صرفاً دوباره اجرا کرد.`,
      ),
    };
    render();
  }

  function freezeRow(row: GlobalChangeDriveRow): GlobalChangeDriveRow {
    return Object.freeze(row);
  }

  function setDriveRow(position: number, patch: Partial<GlobalChangeDriveRow>): void {
    const existing = state.drive.findIndex((row) => row.position === position);
    const base = existing >= 0 ? state.drive[existing] : null;
    const next = freezeRow({
      position,
      digest: base?.digest ?? state.plan?.statements.find((step) => step.position === position)?.digest ?? "",
      state: base?.state ?? "planned",
      run_id: base?.run_id ?? null,
      error_code: base?.error_code ?? null,
      matched_count: base?.matched_count ?? null,
      unchanged_count: base?.unchanged_count ?? null,
      truncated: base?.truncated ?? false,
      ...patch,
    });
    if (existing >= 0) state.drive[existing] = next;
    else state.drive.push(next);
  }

  /** The first statement neither applied nor refused yet — the sequence order chunk 442 states. */
  function nextPlannedPosition(): number | null {
    const step = state.plan?.statements.find((candidate) => {
      const row = state.drive.find((entry) => entry.position === candidate.position);
      return row?.state !== "applied" && row?.state !== "refused";
    });
    return step?.position ?? null;
  }

  function sequenceStopped(): boolean {
    return state.drive.some((row) => row.state === "refused");
  }

  async function doPreviewStep(position: number): Promise<void> {
    const step = state.plan?.statements.find((candidate) => candidate.position === position);
    if (!step || state.busy) return;
    if (!canRecord) {
      refuseReadOnly("previewing a statement");
      return;
    }
    if (sequenceStopped()) {
      state.notice = {
        kind: "warn",
        message: say(
          "The sequence stopped at an earlier refusal. Take a fresh plan before continuing: the statements already applied changed what the later filters see.",
          "ترتیب پس از یک رد پیشین متوقف شده است. پیش از ادامه طرح تازه بگیرید: گزاره‌های اعمال‌شده آنچه فیلترهای بعدی می‌بینند را تغییر داده‌اند.",
        ),
      };
      render();
      return;
    }
    state.busy = true;
    state.notice = null;
    render();
    const result = await previewStatement(transport, context, driveStepBody(step, context.revision));
    state.busy = false;
    if (!result.ok) {
      // GLOBAL_CHANGE_NO_MATCHES and GLOBAL_CHANGE_PREVIEW_STALE both land here, and both
      // stop the drive: the window never continues past a refusal.
      setDriveRow(position, { state: "refused", error_code: result.error.code });
      clearPreview();
      state.notice = { kind: "error", message: `${say("Preview refused", "پیش‌نمایش رد شد")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    setPreview(result.data, position);
    setDriveRow(position, {
      state: "previewed",
      error_code: null,
      matched_count: result.data.matched_count,
      unchanged_count: result.data.unchanged_count,
      truncated: result.data.truncated,
    });
    state.notice = {
      kind: "ok",
      message: `${say("Preview of statement", "پیش‌نمایش گزارهٔ")} ${position + 1}: ${result.data.matched_count} ${say("matched", "منطبق")}${
        result.data.truncated ? ` · ${say("the served rows are truncated", "ردیف‌های سروشده بریده‌اند")}` : ""
      }`,
    };
    render();
  }

  async function doApplyStep(position: number): Promise<void> {
    const step = state.plan?.statements.find((candidate) => candidate.position === position);
    const preview = state.preview;
    if (!step || !preview || state.previewPosition !== position || state.busy) return;
    if (!canRecord) {
      refuseReadOnly("applying a statement");
      return;
    }
    if (sequenceStopped()) return;
    const selected = selectionInPreviewOrder(preview, state.previewSelected);
    if (!selected.length) {
      // The button is disabled in this state; reaching the handler anyway (a stale repaint,
      // a scripted click) must not fall through to the whole-preview commit.
      state.notice = {
        kind: "warn",
        message: say(
          "No row of the report is ticked, so nothing was committed. Tick the rows you accept first.",
          "هیچ ردیفی از گزارش علامت نخورده است، بنابراین چیزی تأیید نشد. نخست ردیف‌های پذیرفته‌شده را علامت بزنید.",
        ),
      };
      render();
      return;
    }
    state.busy = true;
    render();
    const result = await applyPreview(transport, context, driveStepApply(step, preview.preview_token, selected));
    state.busy = false;
    if (!result.ok) {
      setDriveRow(position, { state: "refused", error_code: result.error.code });
      // The token is spent either way, so the preview is dropped: a stale answer means the
      // project moved mid-drive and the only honest next step is a fresh plan.
      clearPreview();
      state.notice = {
        kind: "error",
        message:
          result.error.code === "GLOBAL_CHANGE_PREVIEW_STALE"
            ? `${say("The preview went stale", "پیش‌نمایش کهنه شد")} (${errorText(result.error.code)}) ${say("Take a fresh plan instead of retrying this token.", "به‌جای دوباره‌زدن همین توکن، طرح تازه بگیرید.")}`
            : `${say("Apply refused", "اعمال رد شد")} (${errorText(result.error.code)})`,
      };
      render();
      return;
    }
    setDriveRow(position, { state: "applied", run_id: result.data.run_id, error_code: null });
    clearPreview();
    state.notice = {
      kind: "ok",
      message: `${say("Applied statement", "گزاره اعمال شد")} ${position + 1} → ${result.data.run_id}`,
    };
    render();
  }

  async function doReport(): Promise<void> {
    const plan = state.plan;
    if (!plan || state.busy) return;
    if (!canRecord) {
      refuseReadOnly("reporting a drive");
      return;
    }
    const results = plan.statements.map((step) => {
      const row = state.drive.find((candidate) => candidate.position === step.position);
      const status = row?.state === "applied" ? "applied" : row?.state === "refused" ? "failed" : "skipped";
      return { position: step.position, status, run_id: row?.run_id ?? null };
    });
    state.busy = true;
    render();
    const result = await recordDefinitionRun(transport, context, plan.definition.definition_id, {
      planId: plan.plan_id,
      statementCount: plan.statements.length,
      results,
    });
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Report failed", "گزارش ناموفق بود")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    state.receipt = result.data;
    state.notice = {
      kind: "ok",
      message: `${say("Drive reported to the register", "اجرا به فهرست گزارش شد")} · ${result.data.applied} ${say("applied", "اعمال‌شده")}`,
    };
    render();
  }

  async function doLoadRuns(): Promise<void> {
    const result = await loadRuns(transport, context, state.limit);
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Run history unreadable", "تاریخچهٔ اجراها خوانده نشد")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    state.runs = [...result.data.runs];
    state.selectedRunId = "";
    render();
  }

  async function doOpenRun(runId: string): Promise<void> {
    state.busy = true;
    render();
    const result = await loadRun(transport, context, runId);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Could not open the run", "اجرا باز نشد")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    state.selectedRunId = runId;
    state.runs = state.runs.map((run) => (run.run_id === runId ? result.data : run));
    state.notice = { kind: "ok", message: `${say("Showing run", "نمایش اجرای")} ${runId}` };
    render();
  }

  function refuseReadOnly(action: string): void {
    state.notice = {
      kind: "warn",
      message: say(
        `This session may read the register and its history, but ${action} writes; the server gate decides and the button stays disabled.`,
        `این نشست می‌تواند فهرست و تاریخچه را بخواند اما ${action} نوشتن است؛ درازهٔ سمت سرور تصمیم می‌گیرد و دکمه غیرفعال می‌ماند.`,
      ),
    };
    render();
  }

  function activeStatementIndex(): number {
    if (state.focusedStatement >= 0 && state.focusedStatement < state.editing.statements.length) {
      return state.focusedStatement;
    }
    return state.editing.statements.length - 1;
  }

  function moveStatement(direction: "up" | "down"): void {
    const index = activeStatementIndex();
    const target = direction === "up" ? index - 1 : index + 1;
    const statements = state.editing.statements;
    if (index < 0 || target < 0 || target >= statements.length) return;
    const [moved] = statements.splice(index, 1);
    if (moved) statements.splice(target, 0, moved);
    state.focusedStatement = target;
    render();
  }

  /** One of this window's own import refusals, in the user's language. */
  function specErrorText(code: string, detail?: string): string {
    const named = detail ? ` (${esc(detail)})` : "";
    if (code === "GLOBAL_CHANGE_SPEC_UNPARSABLE") {
      return say("the file is not JSON written by this window", "فایل JSON نوشتهٔ این پنجره نیست");
    }
    if (code === "GLOBAL_CHANGE_SPEC_KIND") {
      return say(`not a Global Change specification file${named}`, `فایل مشخصهٔ تغییر سراسری نیست${named}`);
    }
    if (code === "GLOBAL_CHANGE_SPEC_BODY") {
      return say("the file carries no specification block", "فایل بلوک مشخصه ندارد");
    }
    if (code === "GLOBAL_CHANGE_SPEC_CONTRACT") {
      return say(
        `the file was written for another register contract; this build reads ${GLOBAL_CHANGE_DEFINITIONS_API_VERSION}${named}`,
        `فایل برای قرارداد دیگری نوشته شده؛ این نسخه ${GLOBAL_CHANGE_DEFINITIONS_API_VERSION} را می‌خواند${named}`,
      );
    }
    if (code === "GLOBAL_CHANGE_SPEC_NAME") return say("the file has no specification name", "فایل نام مشخصه ندارد");
    if (code === "GLOBAL_CHANGE_SPEC_SUBJECT") return say("the file has no subject area", "فایل حوزهٔ موضوع ندارد");
    if (code === "GLOBAL_CHANGE_SPEC_AUDIENCE") return say("the file names an availability this register does not serve", "فایل دسترس‌پذیری‌ای را نام می‌برد که این فهرست ارائه نمی‌کند");
    return say("no statement of the file is a readable filter/action pair", "هیچ گزارهٔ فایل جفت فیلتر/کنش خوانا نیست");
  }

  /**
   * The directory read behind Help's `User:` cell. Once, and only when the audience needs it; a
   * refusal is remembered as text so a repaint cannot re-ask the server or drop to a blank picker.
   */
  async function ensureUsers(): Promise<void> {
    if (state.userDirectory.status !== "unset") return;
    if (!readUserDirectory) {
      state.userDirectory = {
        status: "refused",
        rows: [],
        reason: say(
          "The shell did not hand this window a user directory; the id is typed instead.",
          "شل، فهرست کاربران را به این پنجره نداده است؛ به‌جای آن شناسه تایپ می‌شود.",
        ),
      };
      render();
      return;
    }
    state.userDirectory = { status: "loading", rows: [], reason: null };
    render();
    const rows = await readUserDirectory().catch(() => [] as GlobalChangeUserOption[]);
    state.userDirectory = rows.length
      ? { status: "ready", rows, reason: null }
      : {
        status: "refused",
        rows: [],
        reason: say(
          "The user directory is an administration route this session may not read, so the id is typed here.",
          "فهرست کاربران مسیر مدیریتی است و این نشست اجازهٔ خواندنش را ندارد، پس شناسه اینجا تایپ می‌شود.",
        ),
      };
    render();
  }

  /**
   * Help's `Export:` (pages.txt:32213) run through Ch.11's steps (:23988-23992). The picker *is*
   * Help's "select a location, type a file name, click Save"; where it is unavailable the same
   * bytes leave through an anchor download, which the witness captures with
   * `Browser.setDownloadBehavior`. Which branch ran is stamped as `data-gchange-export-mode`, so
   * the witness reports the branch that served rather than the one that was intended.
   */
  async function doExport(): Promise<void> {
    const definition = state.definition;
    if (!definition) {
      state.notice = {
        kind: "warn",
        message: say(
          "Export writes the specification this window has open. Modify one first.",
          "صدور مشخصه‌ای را می‌نویسد که این پنجره باز کرده است؛ ابتدا یکی را ویرایش کنید.",
        ),
      };
      render();
      return;
    }
    const fileName = safeSpecFileName(definition.name);
    const text = `${JSON.stringify(specificationFile(definition), null, 2)}\n`;
    const picker = (globalThis as unknown as {
      showSaveFilePicker?: (options: {
        suggestedName?: string;
        types?: readonly { description: string; accept: Record<string, readonly string[]> }[];
      }) => Promise<{ createWritable(): Promise<{ write(data: string | Blob): Promise<void>; close(): Promise<void> }> }>;
    }).showSaveFilePicker;
    if (typeof picker === "function") {
      try {
        const handle = await picker({
          suggestedName: fileName,
          types: [{ description: "Global Change specification", accept: { "application/json": [".json"] } }],
        });
        const writable = await handle.createWritable();
        await writable.write(text);
        await writable.close();
        state.lastExportMode = "picker";
        state.notice = { kind: "ok", message: `${say("Exported", "صادر شد")} ${fileName}` };
        render();
        return;
      } catch (error) {
        // A cancelled picker is Help's own answer to "Save" being declined, not a failure.
        if ((error as { name?: string } | null)?.name === "AbortError") {
          state.notice = { kind: "ok", message: say("Export cancelled; nothing was written.", "صدور لغو شد؛ هیچ چیزی نوشته نشد.") };
          render();
          return;
        }
      }
    }
    if (typeof document === "undefined" || typeof URL?.createObjectURL !== "function") {
      state.notice = { kind: "error", message: say("Export could not hand the file to the browser.", "صدور نتوانست فایل را به مرورگر بسپارد.") };
      render();
      return;
    }
    const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    link.rel = "noopener";
    link.dataset.gchangeExportLink = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    // The download reads the blob on its own schedule, so revoking on this tick can truncate the
    // file the witness is about to read back.
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
    state.lastExportMode = "anchor";
    state.notice = { kind: "ok", message: `${say("Exported", "صادر شد")} ${fileName}` };
    render();
  }

  /**
   * Help Ch.11 printed p.19 step 6 (pages.txt:23938-23939): "To save the report, click Save to
   * File and type a name for the report. The report saves as an ASCII document." The picker is
   * where the name is typed - the same reading Export's unit reached for `Export:` - and where it
   * is unavailable the identical bytes leave through an anchor download under the suggested name.
   * Nothing is posted here: a saved report is evidence of the preview the operator was shown, not
   * of a change, so the file is written from the served preview alone.
   */
  async function doSaveReport(): Promise<void> {
    const preview = state.preview;
    const plan = state.plan;
    const position = state.previewPosition;
    if (!preview || !plan || position === null) {
      state.notice = {
        kind: "warn",
        message: say(
          "Save to File writes the report on screen. Take a preview first.",
          "ذخیره در فایل همان گزارشی را می‌نویسد که روی صفحه است؛ نخست پیش‌نمایش بگیرید.",
        ),
      };
      render();
      return;
    }
    const fileName = reportFileName(`${plan.definition.name}-statement-${position + 1}`);
    const text = previewReportText({
      definitionName: plan.definition.name,
      definitionRevision: plan.definition.revision,
      planId: plan.plan_id,
      statementPosition: position,
      statementCount: plan.statements.length,
      projectRevision: preview.project_revision,
      preview,
      selected: selectionInPreviewOrder(preview, state.previewSelected),
      savedAt: new Date().toISOString(),
    });
    const picker = (globalThis as unknown as {
      showSaveFilePicker?: (options: {
        suggestedName?: string;
        types?: readonly { description: string; accept: Record<string, readonly string[]> }[];
      }) => Promise<{ createWritable(): Promise<{ write(data: string | Blob): Promise<void>; close(): Promise<void> }> }>;
    }).showSaveFilePicker;
    if (typeof picker === "function") {
      try {
        const handle = await picker({
          suggestedName: fileName,
          types: [{ description: "Global Change report", accept: { "text/plain": [".txt"] } }],
        });
        const writable = await handle.createWritable();
        await writable.write(text);
        await writable.close();
        state.lastReportMode = "picker";
        state.notice = { kind: "ok", message: `${say("Report saved", "گزارش ذخیره شد")} ${fileName}` };
        render();
        return;
      } catch (error) {
        if ((error as { name?: string } | null)?.name === "AbortError") {
          state.notice = { kind: "ok", message: say("Report not saved; nothing was written.", "گزارش ذخیره نشد؛ چیزی نوشته نشد.") };
          render();
          return;
        }
      }
    }
    if (typeof document === "undefined" || typeof URL?.createObjectURL !== "function") {
      state.notice = { kind: "error", message: say("The report could not be handed to the browser.", "گزارش نتوانست به مرورگر سپرده شود.") };
      render();
      return;
    }
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    link.rel = "noopener";
    link.dataset.gchangeReportLink = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
    state.lastReportMode = "anchor";
    state.notice = { kind: "ok", message: `${say("Report saved", "گزارش ذخیره شد")} ${fileName}` };
    render();
  }

  /**
   * Help's step 7 cancel half (:23940-23941), read for what v1 can honestly do with it: dropping
   * the report takes the token away from the window, so this preview cannot be committed from
   * here, and because a preview writes nothing there is nothing to undo. The window does not
   * claim a revert of an already-applied run - the drive tab's ceiling sentence keeps that limit
   * in view, and the register row states it.
   */
  function doCancelPreview(): void {
    const preview = state.preview;
    if (!preview) {
      state.notice = { kind: "warn", message: say("There is no report to cancel.", "گزارشی برای لغو کردن وجود ندارد.") };
      render();
      return;
    }
    const pending = selectionInPreviewOrder(preview, state.previewSelected).length;
    clearPreview();
    state.notice = {
      kind: "ok",
      message: say(
        `Report cancelled: ${pending} selected row(s) were not committed, and a preview writes nothing, so the data is unchanged.`,
        `گزارش لغو شد: ${pending} ردیف انتخاب‌شده تأیید نشدند، و چون پیش‌نمایش چیزی نمی‌نویسد، داده‌ها تغییر نکرده‌اند.`,
      ),
    };
    render();
  }

  /**
   * Help's `Import:` (pages.txt:32212) and Ch.11's "select the file, click Open to add the
   * specification to the project" (:24013-24016). The add happens on the picker's Open, so the
   * window issues one create and no second confirmation, and the imported specification becomes
   * the opened one — which is what the notice has to name.
   */
  async function doImport(file: File): Promise<void> {
    if (state.busy) return;
    if (!canRecord) {
      refuseReadOnly("importing a specification");
      return;
    }
    state.busy = true;
    render();
    const text = await file.text().catch(() => "");
    const read = parseSpecificationFile(text);
    if (!read.ok) {
      state.busy = false;
      state.notice = {
        kind: "error",
        message: `${say("Import refused", "وارد کردن رد شد")}: ${specErrorText(read.code, read.detail)}`,
      };
      render();
      return;
    }
    const result = await createDefinition(transport, context, read.input);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: `${say("Import failed", "وارد کردن ناموفق بود")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    adoptDefinition(result.data);
    await refreshList();
    state.notice = {
      kind: "ok",
      message: `${say("Imported specification", "مشخصه وارد شد")} ${result.data.name} · ${read.statement_count} ${say("statements", "گزاره")}`,
    };
    render();
  }

  /**
   * Help's `Apply Change:` — "Allows you to preview the selected specification's changes in a
   * report before applying them to the project" (pages.txt:32205-32206), which is the box's own
   * wording for what the drive does. The entry point therefore issues the plan and the first
   * statement's preview, and stops: `Commit Changes` remains the per-statement Apply, because v1
   * has no whole-program apply (see the header's wire facts).
   */
  async function doApplyChange(): Promise<void> {
    if (state.busy) return;
    if (!state.editing.definition_id) {
      state.notice = {
        kind: "warn",
        message: say(
          "Apply Change works on a saved specification: Modify one, or New it and Save it first.",
          "«اعمال تغییر» روی مشخصهٔ ذخیره‌شده کار می‌کند؛ ابتدا یکی را ویرایش کنید یا بسازید و ذخیره کنید.",
        ),
      };
      render();
      return;
    }
    if (!canRecord) {
      refuseReadOnly("applying a change");
      return;
    }
    await doPlan();
    if (!state.plan) return;
    const first = nextPlannedPosition();
    if (first !== null) await doPreviewStep(first);
  }

  /** Help's `Cut:` for a statement (:33228) — the source leaves the list and the clipboard holds it. */
  function cutStatement(index: number): void {
    const statement = state.editing.statements[index];
    if (!statement) return;
    if (state.editing.statements.length <= 1) {
      state.notice = {
        kind: "warn",
        message: say(
          "A specification needs at least one statement, so the last one cannot be cut.",
          "یک مشخصه به دستکم یک گزاره نیاز دارد، پس آخرین گزاره بریده نمی‌شود.",
        ),
      };
      render();
      return;
    }
    state.clipboard = cloneStatementDraft(statement);
    state.collapsed.delete(statement);
    state.editing.statements.splice(index, 1);
    state.focusedStatement = Math.min(state.focusedStatement, state.editing.statements.length - 1);
    state.notice = {
      kind: "ok",
      message: `${say("Statement", "گزاره")} ${index + 1} ${say("cut — Paste adds it at the bottom of the list.", "بریده شد — «چسباندن» آن را به انتهای فهرست می‌افزاید.")}`,
    };
    render();
  }

  /** Help's `Copy:` for a statement (:33229) — the clone goes to the clipboard, the source stays. */
  function copyStatement(index: number): void {
    const statement = state.editing.statements[index];
    if (!statement) return;
    state.clipboard = cloneStatementDraft(statement);
    state.notice = {
      kind: "ok",
      message: `${say("Statement", "گزاره")} ${index + 1} ${say("copied — Paste adds a clone at the bottom of the list.", "رونوشت شد — «چسباندن» همتای آن را به انتهای فهرست می‌افزاید.")}`,
    };
    render();
  }

  /** Help's `Paste:` (:33230) landing "at the bottom of the list" (:23903), inside the register's bound. */
  function pasteStatement(): void {
    if (!canRecord) {
      refuseReadOnly("pasting a statement");
      return;
    }
    const { maxStatements } = bounds();
    const result = pasteStatementDraft(state.editing.statements, state.clipboard, maxStatements);
    if (result.refused === "empty") {
      state.notice = {
        kind: "warn",
        message: say("Nothing is on the clipboard: Cut or Copy a statement first.", "چیزی در حافظهٔ موقت نیست؛ ابتدا گزاره‌ای را ببرید یا رونوشت کنید."),
      };
      render();
      return;
    }
    if (result.refused === "limit") {
      state.notice = {
        kind: "warn",
        message: say(
          `Paste refused — the register stores at most ${maxStatements} statements.`,
          `چسباندن رد شد — فهرست بیش از ${maxStatements} گزاره ذخیره نمی‌کند.`,
        ),
      };
      render();
      return;
    }
    state.editing.statements = result.statements;
    state.focusedStatement = result.position;
    state.notice = {
      kind: "ok",
      message: `${say("Pasted at the bottom of the list", "به انتهای فهرست چسبانده شد")} · ${say("statement", "گزاره")} ${result.position + 1}`,
    };
    render();
  }

  /** Help's `If:` plus/minus (pages.txt:33190). Keyed on the statement object, so reordering a
   *  list keeps a hidden row hidden and a pasted clone starts open. */
  function toggleStatementCollapse(index: number): void {
    const statement = state.editing.statements[index];
    if (!statement) return;
    if (state.collapsed.has(statement)) state.collapsed.delete(statement);
    else state.collapsed.add(statement);
    render();
  }

  // -- event wiring ------------------------------------------------------

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tabElement = target.closest<HTMLElement>("[data-gchange-tab]");
    if (tabElement?.dataset.gchangeTab) {
      state.tab = tabElement.dataset.gchangeTab as GlobalChangesTab;
      state.notice = null;
      if (state.tab === "runs") void doLoadRuns();
      else render();
      return;
    }
    const element = target.closest<HTMLElement>("[data-gchange-action]");
    const action = element?.dataset.gchangeAction;
    const index = Number(element?.dataset.index ?? -1);
    const position = Number(element?.dataset.position ?? -1);
    switch (action) {
      case "reload":
        void loadRegister();
        return;
      case "new":
        if (!canRecord) {
          refuseReadOnly("composing a specification");
          return;
        }
        state.definition = null;
        state.editing = newEditing(null, state.catalogue);
        state.editing.statements = [emptyStatement()];
        state.collapsed.clear();
        state.focusedStatement = 0;
        state.plan = null;
        clearPreview();
        state.drive = [];
        state.receipt = null;
        state.tab = "change";
        state.notice = null;
        render();
        return;
      case "open": {
        const definitionId = element?.dataset.definitionId ?? "";
        if (definitionId) void doOpen(definitionId);
        return;
      }
      case "add-statement": {
        const { maxStatements } = bounds();
        if (maxStatements > 0 && state.editing.statements.length >= maxStatements) {
          state.notice = { kind: "warn", message: errorText("GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS") };
          render();
          return;
        }
        state.editing.statements.push(emptyStatement());
        state.focusedStatement = state.editing.statements.length - 1;
        render();
        return;
      }
      case "add-condition":
        if (index >= 0) {
          state.editing.statements[index]?.conditions.push({ field: "", operator: "equals", value: "", values: [] });
          render();
        }
        return;
      case "add-assignment":
        if (index >= 0) {
          state.editing.statements[index]?.assignments.push({ field: "", operator: "set", value: "", replace: "" });
          render();
        }
        return;
      case "remove-condition": {
        const statement = state.editing.statements[index];
        if (statement && position >= 0 && statement.conditions.length > 1) {
          statement.conditions.splice(position, 1);
          render();
        }
        return;
      }
      case "remove-assignment": {
        const statement = state.editing.statements[index];
        if (statement && position >= 0 && statement.assignments.length > 1) {
          statement.assignments.splice(position, 1);
          render();
        }
        return;
      }
      case "remove-statement":
        if (index >= 0 && state.editing.statements.length > 1) {
          state.editing.statements.splice(index, 1);
          state.focusedStatement = Math.min(state.focusedStatement, state.editing.statements.length - 1);
          render();
        }
        return;
      case "move-up":
        moveStatement("up");
        return;
      case "move-down":
        moveStatement("down");
        return;
      case "save":
        void doSave();
        return;
      case "copy":
        void doCopy();
        return;
      case "delete":
        void doDelete();
        return;
      case "availability":
        void doAvailability();
        return;
      case "plan":
        void doPlan();
        return;
      // Help's box buttons, named as Help names them (pages.txt:32205, :32212, :32213).
      case "apply-change":
        void doApplyChange();
        return;
      case "export":
        void doExport();
        return;
      case "import":
        if (!canRecord) {
          refuseReadOnly("importing a specification");
          return;
        }
        (host.querySelector("[data-gchange-import-file]") as HTMLInputElement | null)?.click();
        return;
      // The Modify dialog's clipboard and row visibility (:33190, :33228-33230).
      case "collapse-statement":
        toggleStatementCollapse(index);
        return;
      case "cut-statement":
        if (!canRecord) {
          refuseReadOnly("cutting a statement");
          return;
        }
        cutStatement(index);
        return;
      case "copy-statement":
        if (!canRecord) {
          refuseReadOnly("copying a statement");
          return;
        }
        copyStatement(index);
        return;
      case "paste-statement":
        pasteStatement();
        return;
      case "preview-step":
        void doPreviewStep(position);
        return;
      case "apply-step":
        void doApplyStep(position);
        return;
      // The two controls of Help's report step (pages.txt:23938-23941).
      case "save-report":
        void doSaveReport();
        return;
      case "cancel-preview":
        doCancelPreview();
        return;
      case "drive-next": {
        const next = nextPlannedPosition();
        if (next === null) {
          state.notice = { kind: "ok", message: say("Every statement of this plan has been reached.", "به همهٔ گزاره‌های این طرح رسیده‌اید.") };
          render();
          return;
        }
        void doPreviewStep(next);
        return;
      }
      case "replan":
        void doPlan();
        return;
      case "report":
        void doReport();
        return;
      case "open-run": {
        const runId = element?.dataset.runId ?? "";
        if (runId) void doOpenRun(runId);
        return;
      }
      default:
        return;
    }
  });

  host.addEventListener("focusin", (event) => {
    const element = (event.target as HTMLElement | null)?.closest<HTMLElement>("[data-gchange-statement]");
    const index = Number(element?.dataset.gchangeStatement ?? NaN);
    if (Number.isFinite(index)) state.focusedStatement = index;
  });

  host.addEventListener("keydown", (event) => {
    const keyboard = event as KeyboardEvent;
    if (keyboard.key === "Escape") {
      host.dispatchEvent(new CustomEvent("workspace-global-changes-close-requested"));
      return;
    }
    if ((keyboard.ctrlKey || keyboard.metaKey) && keyboard.key.toLowerCase() === "s") {
      keyboard.preventDefault();
      void doSave();
    }
  });

  host.addEventListener("change", (event) => {
    const element = event.target as HTMLSelectElement;
    // Help's third import step is the picker's Open itself (pages.txt:24016) — the file arrives
    // here, is read once, and the input is cleared so choosing the same file twice still fires.
    if (element.matches("[data-gchange-import-file]")) {
      const input = element as unknown as HTMLInputElement;
      const file = input.files?.[0] ?? null;
      input.value = "";
      if (file) void doImport(file);
      return;
    }
    // Help p.19 step 5, "Select the rows to apply to your data": the tick marks *are* the
    // selection the Commit sends. The set is rebuilt whenever a preview arrives, so a tick made
    // against one token can never travel into the next preview's request.
    if (element.matches("[data-gchange-action='select-row']")) {
      const box = element as unknown as HTMLInputElement;
      const activityId = box.dataset.activityId ?? "";
      if (!activityId) return;
      if (box.checked) state.previewSelected.add(activityId);
      else state.previewSelected.delete(activityId);
      render();
      return;
    }
    if (element.matches("[data-gchange-action='select-all']")) {
      const box = element as unknown as HTMLInputElement;
      state.previewSelected = new Set(box.checked && state.preview ? state.preview.rows.map((row) => row.activity_id) : []);
      render();
      return;
    }
    const cell = element.dataset.gchangeCell;
    const index = Number(element.dataset.index ?? -1);
    const position = Number(element.dataset.position ?? -1);
    const statement = state.editing.statements[index];
    if (cell === "condition-field" && statement) {
      const condition = statement.conditions[position];
      if (!condition) return;
      condition.field = element.value;
      const operators = operatorsForField(state.catalogue, element.value, "filter");
      condition.operator = operators[0] ?? "";
      condition.value = "";
      condition.values = [];
      render();
      return;
    }
    if (cell === "assignment-field" && statement) {
      const assignment = statement.assignments[position];
      if (!assignment) return;
      assignment.field = element.value;
      const operators = operatorsForField(state.catalogue, element.value, "action");
      assignment.operator = operators[0] ?? "";
      // A text field's sorted operator list starts with `replace_text`
      // (src/construction_pm/global_change_definition_api.py:175), so picking one lands the row on the
      // pair operator; a row that lands anywhere else must not keep a second operand nobody paints.
      if (!takesPair(assignment.operator)) assignment.replace = "";
      render();
      return;
    }
    // Help's Modify cell is Field / Operator / Value, and the operator is a chooser (:1103, :1126).
    // Nothing read those two selects: the only writes to .operator in this module are the derived
    // operators[0] on a field change (:2272, :2283), so every condition silently used the first operator
    // the catalogue sorts for its field - the run 50193039275 body filtered activity_id with "contains"
    // after the walk had picked "equals". A value the served catalogue does not offer for the field is
    // refused rather than stored, so the window still cannot compose a statement the register rejects.
    if (cell === "condition-operator" && statement) {
      const condition = statement.conditions[position];
      if (!condition) return;
      const filterOperators = operatorsForField(state.catalogue, condition.field, "filter");
      if (!filterOperators.includes(element.value)) {
        render();
        return;
      }
      condition.operator = element.value;
      if (NO_VALUE_OPERATORS.includes(element.value)) {
        condition.value = "";
        condition.values = [];
      }
      render();
      return;
    }
    if (cell === "assignment-operator" && statement) {
      const assignment = statement.assignments[position];
      if (!assignment) return;
      const actionOperators = operatorsForField(state.catalogue, assignment.field, "action");
      if (!actionOperators.includes(element.value)) {
        render();
        return;
      }
      assignment.operator = element.value;
      if (!takesPair(element.value)) assignment.replace = "";
      render();
      return;
    }
    if (cell === "condition-value" && statement && element.multiple) {
      const condition = statement.conditions[position];
      if (!condition) return;
      condition.values = [...element.options].filter((option) => option.selected).map((option) => option.value);
      condition.value = condition.values.join(",");
      render();
      return;
    }
    if (element.matches("[data-gchange-action='match']") && statement) {
      statement.match = element.value === "any" ? "any" : "all";
      render();
      return;
    }
    if (element.matches("[data-gchange-field='subject']")) {
      state.editing.subject = element.value;
      render();
      return;
    }
    if (element.matches("[data-gchange-field='available_to']")) {
      state.editing.available_to = element.value as GlobalChangeAudience;
      // The `User:` cell only needs the directory once the audience asks for another account.
      if (state.editing.available_to === "another-user") void ensureUsers();
      render();
      return;
    }
    if (element.matches("[data-gchange-field='shared_with']")) {
      state.editing.shared_with = element.value;
      render();
      return;
    }
    if (element.matches("[data-gchange-limit]")) {
      state.limit = clampDefinitionLimit(Number(element.value));
      void refreshList();
      return;
    }
  });

  host.addEventListener("input", (event) => {
    const element = event.target as HTMLInputElement;
    if (element.matches("[data-gchange-query]")) {
      state.query = element.value;
      void refreshList();
      return;
    }
    if (element.matches("[data-gchange-field='name']")) {
      state.editing.name = element.value;
      return;
    }
    if (element.matches("[data-gchange-field='shared_with']")) {
      state.editing.shared_with = element.value;
      return;
    }
    const cell = element.dataset.gchangeCell;
    if (!cell) return;
    const index = Number(element.dataset.index ?? -1);
    const position = Number(element.dataset.position ?? -1);
    const statement = state.editing.statements[index];
    if (!statement) return;
    if (cell === "condition-value") {
      const condition = statement.conditions[position];
      if (condition) condition.value = element.value;
      return;
    }
    if (cell === "assignment-value") {
      const assignment = statement.assignments[position];
      if (assignment) assignment.value = element.value;
      return;
    }
    // CB-66c: the second half of Help's pair row (pages.txt:33196-33197). Without this branch the cell
    // paints and the typed text is thrown away on the next repaint.
    if (cell === "assignment-replace") {
      const assignment = statement.assignments[position];
      if (assignment) assignment.replace = element.value;
    }
  });

  void loadRegister();
}

/**
 * Open the register as a modal, the way the Comparisons window does: the shell owns nothing
 * but the frame, the escape path closes it, and reading, saving and driving all stay in
 * :func:`mountWorkspaceGlobalChangesPage`.
 */
export function mountWorkspaceGlobalChangesDialog(options: GlobalChangesWindowOptions): void {
  document.querySelectorAll<HTMLElement>("[data-gchange-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  // The shared modal scope (line 3 audit, owner decision ب): the register is appended to
  // `document.body`, so it is not a descendant of `.cp-p6` and none of its dense register
  // rules would reach this markup without the class the aliases in `apps/web/styles.css` name.
  dialog.className = "cp-desktop-dialog cp-gchange-dialog cp-modal-register";
  dialog.dataset.gchangeDialog = "";
  dialog.setAttribute("dir", getWorkspaceLocaleDirection(options.locale as never));
  const body = document.createElement("div");
  body.dataset.gchangeHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  const closeLabel = translateWorkspaceUiText(options.locale as never, "Close", "بستن");
  footer.innerHTML = `<button type="button" data-gchange-action="close-dialog">${esc(closeLabel)}</button>`;
  dialog.append(body, footer);
  document.body.append(dialog);

  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    dialog.remove();
    options.onClosed?.();
  };
  dialog.addEventListener("click", (event) => {
    if ((event.target as HTMLElement).closest("[data-gchange-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  body.addEventListener("keydown", (event) => {
    if ((event as KeyboardEvent).key === "Escape") close();
  });
  body.addEventListener("workspace-global-changes-close-requested", () => close());
  mountWorkspaceGlobalChangesPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

/** The exact document a save sends, exposed so the wiring layer and tests read one builder. */
export function definitionWireDocument(input: GlobalChangeDefinitionInput): Record<string, unknown> {
  return definitionDocument(input);
}

/** Re-exported so a caller imports one module for the whole register surface. */
export { parseDefinition };
