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

/** The editor row shapes are mutable on purpose: the dialog rewrites them cell by cell. */
type ConditionDraft = { field: string; operator: string; value: string; values: string[] };
type AssignmentDraft = { field: string; operator: string; value: string };
type StatementDraft = {
  match: GlobalChangeMatchMode;
  conditions: ConditionDraft[];
  assignments: AssignmentDraft[];
};

/** `is_true` / `is_false` carry no operand, so no value cell is sent for them. */
const NO_VALUE_OPERATORS: readonly string[] = ["is_true", "is_false"];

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
  return { field: assignment.field, operator: assignment.operator, value: scalarToText(assignment.value) };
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
    shared_with: input.shared_with ?? null,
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
export function driveStepApply(step: GlobalChangePlannedStep, previewToken: string): GlobalChangeApplyRequest {
  return applyRequestBody(previewToken, step.apply.body.idempotency_key);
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
    assignments: [{ field: "", operator: "set", value: "" }],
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
  onSaved?: (definition: GlobalChangeDefinition) => void;
  onClosed?: () => void;
};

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
    subject: definition?.subject ?? catalogue?.default_available_to ?? GLOBAL_CHANGE_SUPPORTED_SUBJECT,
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
    drive: GlobalChangeDriveRow[];
    receipt: GlobalChangeReceipt | null;
    runs: GlobalChangeRun[];
    selectedRunId: string;
    focusedStatement: number;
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
    drive: [],
    receipt: null,
    runs: [],
    selectedRunId: "",
    focusedStatement: -1,
  };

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
    const entries = Object.entries(map);
    return entries.length ? entries.map(([field, value]) => `${field}=${value ?? ""}`).join(", ") : "—";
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
    return `<div class="cp-register-toolbar">
        <strong>${esc(say("Global Change", "تغییر سراسری"))}</strong>
        <label>${esc(say("Limit", "سقف"))}<select data-gchange-limit aria-label="${esc(say("Specification page size", "اندازهٔ صفحهٔ مشخصات"))}">
          ${[GLOBAL_CHANGE_LIST_LIMIT_DEFAULT, 100, GLOBAL_CHANGE_LIST_LIMIT_MAX]
            .map((value) => `<option value="${value}" ${state.limit === value ? "selected" : ""}>${value}</option>`)
            .join("")}
        </select></label>
        <button type="button" data-gchange-action="new" ${canRecord ? "" : "disabled"} title="${esc(newTitle)}">${esc(say("New", "جدید"))}</button>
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
          <td><button type="button" data-gchange-action="open" data-definition-id="${esc(row.definition_id)}">${esc(say("Open", "باز کردن"))}</button></td>
        </tr>`,
      )
      .join("");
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

  function renderEditor(): string {
    const catalogue = state.catalogue;
    const { maxStatements, maxNameChars } = bounds();
    const definition = state.definition;
    const audiences = catalogue?.available_to ?? [];
    const subjects = catalogue?.subjects ?? [];
    const unsupportedSubjects = (catalogue?.subjects_named_in_help ?? []).filter(
      (subject) => !subjects.includes(subject),
    );
    const head = `<div class="cp-register-filters" data-gchange-editor-head>
        <label>${esc(say("Name", "نام"))}<input type="text" data-gchange-field="name" maxlength="${maxNameChars || 0}" value="${esc(state.editing.name)}" aria-label="${esc(say("Specification name", "نام مشخصه"))}"><small data-gchange-name-count>${state.editing.name.length}/${maxNameChars || "?"}</small></label>
        <label>${esc(say("Subject", "موضوع"))}<select data-gchange-field="subject">${subjects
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
        ${state.editing.available_to === "another-user"
          ? `<label>${esc(say("Shared with", "مشترک با"))}<input type="text" data-gchange-field="shared_with" value="${esc(state.editing.shared_with)}" aria-label="${esc(say("User the specification is shared with", "کاربری که مشخصه با او مشترک است"))}"></label>`
          : ""}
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
      <div class="cp-register-toolbar" data-gchange-editor-actions>
        <button type="button" data-gchange-action="add-statement" ${atLimit || !canRecord ? "disabled" : ""} title="${esc(atLimit ? say(`The register stores at most ${maxStatements} statements`, `فهرست بیش از ${maxStatements} گزاره ذخیره نمی‌کند`) : say("Add another If/Then statement", "افزودن گزارهٔ اگر/آنگاه دیگر"))}">${esc(say("Add statement", "افزودن گزاره"))}</button>
        <button type="button" data-gchange-action="move-up" ${canRecord ? "" : "disabled"}>${esc(say("Move up", "انتقال به بالا"))}</button>
        <button type="button" data-gchange-action="move-down" ${canRecord ? "" : "disabled"}>${esc(say("Move down", "انتقال به پایین"))}</button>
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
      items.push(say("no row selection at apply time: apply is all-or-nothing", "بدون انتخاب ردیف هنگام اعمال: اعمال همه‌یاهیچ است"));
    }
    if (!items.length) return "";
    return `<p class="cp-register-notice" data-gchange-not-supported>${esc(say("This build does not offer:", "این نسخه ارائه نمی‌کند:"))} ${esc(items.join(" · "))}</p>`;
  }

  function renderStatement(statement: StatementDraft, index: number): string {
    const conditions = statement.conditions
      .map((condition, position) => renderCondition(condition, index, position))
      .join("");
    const assignments = statement.assignments
      .map((assignment, position) => renderAssignment(assignment, index, position))
      .join("");
    return `<fieldset class="cp-gchange-statement" data-gchange-statement="${index}">
      <legend>${index + 1}. ${esc(say("Statement", "گزاره"))} · ${esc(say("run order follows this list", "ترتیب اجرا این فهرست را دنبال می‌کند"))}</legend>
      <label>${esc(say("Match", "انطباق"))}<select data-gchange-action="match" data-index="${index}">
        <option value="all" ${statement.match === "all" ? "selected" : ""}>${esc(say("all conditions", "همهٔ شرایط"))}</option>
        <option value="any" ${statement.match === "any" ? "selected" : ""}>${esc(say("any condition", "هر یک از شرایط"))}</option>
      </select></label>
      <div class="cp-gchange-rows" data-gchange-conditions>${conditions}</div>
      <button type="button" data-gchange-action="add-condition" data-index="${index}" ${canRecord ? "" : "disabled"}>${esc(say("Add condition", "افزودن شرط"))}</button>
      <div class="cp-gchange-rows" data-gchange-assignments>${assignments}</div>
      <button type="button" data-gchange-action="add-assignment" data-index="${index}" ${canRecord ? "" : "disabled"}>${esc(say("Add assignment", "افزودن انتساب"))}</button>
      <button type="button" data-gchange-action="remove-statement" data-index="${index}" ${canRecord ? "" : "disabled"}>${esc(say("Remove statement", "حذف گزاره"))}</button>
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
    const valueCell = enums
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
    const rows = plan.statements
      .map((step) => {
        const outcome = state.drive.find((row) => row.position === step.position);
        const applyEnabled = canRecord && !state.busy && !stopped && state.previewPosition === step.position && Boolean(state.preview);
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
            <button type="button" data-gchange-action="apply-step" data-position="${step.position}" ${applyEnabled ? "" : "disabled"}>${esc(say("Apply", "اعمال"))}</button>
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
    const rows = preview.rows
      .map(
        (row) => `<tr data-gchange-preview-row data-activity-id="${esc(row.activity_id)}" data-record-revision="${row.record_revision}">
          <td><code>${esc(row.activity_id)}</code></td>
          <td>${esc(row.label)}</td>
          <td>${esc(cellText(row.before))}</td>
          <td>${esc(cellText(row.after))}</td>
          <td>${row.record_revision}</td>
        </tr>`,
      )
      .join("");
    return `<div class="cp-table-scroll"><table class="cp-register-table" data-gchange-preview-table><caption>${esc(say("Preview of statement", "پیش‌نمایش گزارهٔ"))} ${(state.previewPosition ?? 0) + 1} · ${preview.matched_count} ${esc(say("matched", "منطبق"))} · ${preview.unchanged_count} ${esc(say("unchanged", "بدون تغییر"))}${preview.truncated ? ` · ${esc(say("rows truncated", "ردیف‌ها بریده شده‌اند"))}` : ""}</caption><thead><tr>
        <th>${esc(say("Activity", "فعالیت"))}</th><th>${esc(say("Label", "برچسب"))}</th>
        <th>${esc(say("Before", "پیش"))}</th><th>${esc(say("After", "پس"))}</th>
        <th>${esc(say("Record rev", "ویرایش رکورد"))}</th>
      </tr></thead><tbody>${rows}</tbody></table></div>
      ${preview.unsupported.length
        ? `<p class="cp-register-notice" data-gchange-preview-unsupported>${esc(say("The engine marked these unsupported:", "موتور این‌ها را پشتیبانی‌نشده دانسته:"))} ${esc(preview.unsupported.join(", "))}</p>`
        : ""}`;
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
    state.preview = null;
    state.previewPosition = null;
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
    state.preview = null;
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
    state.preview = null;
    state.previewPosition = null;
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
      state.preview = null;
      state.previewPosition = null;
      state.notice = { kind: "error", message: `${say("Preview refused", "پیش‌نمایش رد شد")} (${errorText(result.error.code)})` };
      render();
      return;
    }
    state.preview = result.data;
    state.previewPosition = position;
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
    state.busy = true;
    render();
    const result = await applyPreview(transport, context, driveStepApply(step, preview.preview_token));
    state.busy = false;
    if (!result.ok) {
      setDriveRow(position, { state: "refused", error_code: result.error.code });
      // The token is spent either way, so the preview is dropped: a stale answer means the
      // project moved mid-drive and the only honest next step is a fresh plan.
      state.preview = null;
      state.previewPosition = null;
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
    state.preview = null;
    state.previewPosition = null;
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
        state.focusedStatement = 0;
        state.plan = null;
        state.preview = null;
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
          state.editing.statements[index]?.assignments.push({ field: "", operator: "set", value: "" });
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
      case "preview-step":
        void doPreviewStep(position);
        return;
      case "apply-step":
        void doApplyStep(position);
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
