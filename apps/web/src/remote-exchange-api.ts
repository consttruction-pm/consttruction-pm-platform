/**
 * Typed client for the Ch.13 remote-project exchange family (`p6-remote-exchange.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/remote-exchange`, served by
 * `src/construction_pm/http/project_remote_exchange_routes.py` over the contract in
 * `src/construction_pm/p6_remote_exchange.py`. The routes are asserted in
 * `tests/test_remote_exchange_routes.py` and mounted-and-driven end to end in
 * `tests/test_remote_exchange_production_composition.py`; this file is the browser's reading of
 * that same contract, never a second opinion about which project may be checked out.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02, Ch.13 printed pp.1-4):
 *   - p.1: the bulleted consequences a Finish click accepts, including "Once a project is checked
 *     out, it can no longer be modified until it has been checked in".
 *   - p.3: the Note that the General-tab status field "does not export project information or import
 *     updated project information", which is why this contract is the only exchange path.
 *   - pp.2 and 4: the four procedures and their windows, walked with "Prev or Next".
 *   - Ch.2 printed pp.13-14 (Using Hot Keys) bind Alt-F, K to Check Out and Alt-F, H to Check In; the
 *     File-menu table on printed pp.27-28 documents both rows, and the Action Toolbar table on
 *     printed p.46 lists both buttons under File > Check In and File > Check Out.
 *
 * Four wire facts the dialog depends on, stated here so the UI cannot drift:
 *
 * 1. The window list is the server's, not a constant in the client: `windows` and `window` come
 *    back on every envelope, and `at_finish` is what enables Finish.
 * 2. `open_projects` / `checked_out_projects` are read from the session, so the Open Projects and
 *    File Check Out windows can grey what p.2 and p.1 say is not selectable instead of letting the
 *    user post a selection the contract will refuse.
 * 3. `expected_revision` is the lease token the wizard was shown. The dialog echoes it back on
 *    Finish; it never invents one, and it re-reads the session after a conflict rather than
 *    retrying the same stale number.
 * 4. Finish is the only call that writes. `preview` is a read the server answers with
 *    `would_write: true` and its `apply_order`, so the dialog can show the promise before it is
 *    spent.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const REMOTE_EXCHANGE_API_VERSION = "p6-remote-exchange.v1" as const;

export type RemoteExchangeProcedure =
  | "check-out-xml"
  | "check-out-local-database"
  | "check-in-xml"
  | "check-in-local-database";

export type RemoteExchangeDirection = "check-out" | "check-in";
export type RemoteExchangeTarget = "xml" | "p6-pro-local-database";
export type RemoteExchangeImportAction =
  | "update-existing"
  | "replace-existing"
  | "ignore";
export type RemoteExchangeDirectionStep = "prev" | "next";

/** Every code this family can put on the wire, transport refusals included. */
export type RemoteExchangeErrorCode =
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "PRIVILEGE_DENIED"
  | "MODULE_ACCESS_DENIED"
  | "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
  | "METHOD_NOT_ALLOWED"
  | "ROUTE_NOT_FOUND"
  | "REQUEST_BODY_INVALID"
  | "REQUEST_BODY_TOO_LARGE"
  | "REMOTE_EXCHANGE_UNSUPPORTED_PROCEDURE"
  | "REMOTE_EXCHANGE_UNSUPPORTED_TARGET"
  | "REMOTE_EXCHANGE_UNSUPPORTED_IMPORT_ACTION"
  | "REMOTE_EXCHANGE_UNSUPPORTED_CONTRACT"
  | "REMOTE_EXCHANGE_NO_PROJECTS_SELECTED"
  | "REMOTE_EXCHANGE_PROJECT_NOT_OPEN"
  | "REMOTE_EXCHANGE_PROJECT_NOT_CHECKED_OUT"
  | "REMOTE_EXCHANGE_DELETE_OUTSIDE_HELP_SCOPE"
  | "REMOTE_EXCHANGE_DELETE_MUST_NOT_TOUCH_GLOBAL_DATA"
  | "REMOTE_EXCHANGE_NOT_AT_FINISH"
  | "REMOTE_EXCHANGE_SESSION_NOT_FOUND"
  | "REMOTE_EXCHANGE_SESSION_EXPIRED"
  | "REMOTE_EXCHANGE_INTERCHANGE_UNAVAILABLE"
  | "REMOTE_EXCHANGE_PAYLOAD_REQUIRED"
  | "REMOTE_EXCHANGE_INTERCHANGE_REJECTED"
  | "REMOTE_EXCHANGE_LEASE_FAILED"
  | "P6_INTERCHANGE_REQUEST_INVALID"
  | "PROJECT_CHECKOUT_CONFLICT"
  | "PROJECT_REVISION_CONFLICT"
  | "INVALID_REMOTE_EXCHANGE_RESPONSE"
  | "REMOTE_EXCHANGE_SESSION_ID_REQUIRED"
  | "REMOTE_EXCHANGE_HTTP_PUT_UNSUPPORTED"
  | "REMOTE_EXCHANGE_HTTP_DELETE_UNSUPPORTED";

export type RemoteExchangeProcedureChoice = Readonly<{
  id: RemoteExchangeProcedure;
  title: string;
  help_page: number;
  windows: readonly string[];
  direction: RemoteExchangeDirection;
  menu_path: string;
}>;

/** The rules the UI has to carry rather than guess (contract `catalogue()["rules"]`). */
export type RemoteExchangeRules = Readonly<{
  project_must_be_open: boolean;
  local_database_suffix: string;
  status_field_exchanges_data: boolean;
  delete_unreferenced_scope: readonly string[];
  delete_never_touches: readonly string[];
  local_database_check_in_actions: readonly string[];
  navigation: readonly RemoteExchangeDirectionStep[];
}>;

export type RemoteExchangeCatalogue = Readonly<{
  contract_version: typeof REMOTE_EXCHANGE_API_VERSION;
  kind: "remote_exchange_catalogue";
  procedures: readonly RemoteExchangeProcedureChoice[];
  import_actions: readonly RemoteExchangeImportAction[];
  targets: readonly RemoteExchangeTarget[];
  rules: RemoteExchangeRules;
  out_of_scope: Readonly<{ pages: readonly number[]; reason_key: string }>;
}>;

/** One in-flight wizard: the window it stands on and every answer the server holds for it. */
export type RemoteExchangeSession = Readonly<{
  contract_version: typeof REMOTE_EXCHANGE_API_VERSION;
  kind: "remote_exchange_session";
  /** Echoed by `POST /sessions` only; the other envelopes answer with an empty string. */
  session_id: string;
  procedure: RemoteExchangeProcedure;
  direction: RemoteExchangeDirection;
  step_index: number;
  window: string;
  windows: readonly string[];
  can_go_back: boolean;
  can_go_next: boolean;
  at_finish: boolean;
  projects: readonly string[];
  open_projects: readonly string[];
  checked_out_projects: readonly string[];
  expected_revision: number;
  baselines: readonly string[];
  target: RemoteExchangeTarget | null;
  import_action: RemoteExchangeImportAction | null;
  delete_unreferenced: boolean;
  delete_data_types: readonly string[];
  source_database: string;
  connected_to_eppm: boolean;
  /** Codes the administration currency dictionary offers, snapshotted when the wizard opened. */
  currency_types: readonly string[];
  /** The code the user selected on the Currency Type window, or null while none is chosen. */
  currency_type: string | null;
  status_field_exchanges_data: boolean;
  expires_at: string;
}>;

export type RemoteExchangeCheckOutSummary = Readonly<{
  project_ids: readonly string[];
  closed_project_ids: readonly string[];
  baselines: readonly string[];
  local_databases: readonly string[];
  target: RemoteExchangeTarget | null;
  exchanges_data: boolean;
}>;

export type RemoteExchangeCheckInSummary = Readonly<{
  import_action: RemoteExchangeImportAction | null;
  currency_type: string | null;
  currency_type_offered: boolean;
  delete_unreferenced: boolean;
  delete_data_types: readonly string[];
  baselines: readonly string[];
  local_database_login_required: boolean;
  global_data_effect: RemoteExchangeGlobalDataEffect;
  exchanges_data: boolean;
}>;

export type RemoteExchangeGlobalDataEffect = Readonly<{
  existing_global_data_updated: boolean;
  new_global_data_added: boolean;
}>;

/** The General-tab fields the lease moves, in the server's words. */
export type RemoteExchangeStatusFields = Readonly<{
  check_out_status: string;
  checked_out_by: string;
  date_checked_out: string;
  exchanges_data: string;
}>;

export type RemoteExchangePreview = Readonly<{
  contract_version: typeof REMOTE_EXCHANGE_API_VERSION;
  kind: "remote_exchange_preview";
  procedure: RemoteExchangeProcedure;
  direction: RemoteExchangeDirection;
  menu_path: string;
  window: string;
  windows_completed: readonly string[];
  at_finish: boolean;
  would_write: boolean;
  apply_order: string;
  projects: readonly string[];
  closed_projects: readonly string[];
  baselines: readonly string[];
  local_database: readonly string[];
  import_action: RemoteExchangeImportAction | null;
  delete_unreferenced: Readonly<{
    requested: boolean;
    data_types: readonly string[];
    global_data_affected: boolean;
  }>;
  global_data_effect: RemoteExchangeGlobalDataEffect;
  check_out: RemoteExchangeCheckOutSummary;
  check_in: RemoteExchangeCheckInSummary;
  status_field_exchanges_data: boolean;
  scope: Readonly<{ tenant_id: string; project_id: string }>;
}>;

export type RemoteExchangeDocument = Readonly<{
  encoding: string;
  data: string;
}>;

export type RemoteExchangeImportRow = Readonly<{
  values: Readonly<Record<string, unknown>>;
  extensions: Readonly<Record<string, unknown>>;
  warnings: readonly string[];
}>;

/** Finish's answer. The check-out half carries the exported document, the check-in half the rows. */
export type RemoteExchangeApplied = Readonly<{
  contract_version: typeof REMOTE_EXCHANGE_API_VERSION;
  kind: "remote_exchange_applied";
  procedure: RemoteExchangeProcedure;
  direction: RemoteExchangeDirection;
  status: RemoteExchangeStatusFields;
  summary: Readonly<Record<string, unknown>>;
  consequence: Readonly<Record<string, boolean>>;
  document: RemoteExchangeDocument | null;
  format: string | null;
  status_field_exchanges_data: boolean | null;
  rows: readonly RemoteExchangeImportRow[];
  import_action: RemoteExchangeImportAction | null;
  global_data_effect: RemoteExchangeGlobalDataEffect | null;
  released: boolean | null;
}>;

export type RemoteExchangeOpenRequest = Readonly<{
  procedure: RemoteExchangeProcedure;
  project_ids: readonly string[];
  target?: RemoteExchangeTarget;
  import_action?: RemoteExchangeImportAction;
  baselines?: readonly string[];
}>;

/** The document fields the wizard will accept from the client; absent keys keep their value. */
export type RemoteExchangeEditRequest = Readonly<{
  procedure?: RemoteExchangeProcedure;
  project_ids?: readonly string[];
  target?: RemoteExchangeTarget | null;
  import_action?: RemoteExchangeImportAction | null;
  baselines?: readonly string[];
  delete_unreferenced?: boolean;
  delete_data_types?: readonly string[];
  connected_to_eppm?: boolean;
  source_database?: string;
  /** The code picked on the Currency Type window (p.3, step 7 of the XML check-in). */
  currency_type?: string;
  step_index?: number;
  local_database_credential?: Readonly<{ new_password: string; confirm_password: string }>;
}>;

export type RemoteExchangeAdvanceRequest = Readonly<{ direction: RemoteExchangeDirectionStep }>;

/** Check-out Finish posts the rows the interchange codec turns into the XML document. */
export type RemoteExchangeCheckOutApplyRequest = Readonly<{
  values: readonly Readonly<Record<string, unknown>>[];
  extensions?: readonly Readonly<Record<string, unknown>>[];
  expected_revision?: number;
}>;

/** Check-in Finish posts the document the user picked, verbatim, plus the token it was shown. */
export type RemoteExchangeCheckInApplyRequest = Readonly<{
  document: string | RemoteExchangeDocument;
  expected_revision?: number;
}>;

export function remoteExchangePath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/remote-exchange`;
  return tail ? `${base}/${tail}` : base;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * The refusals this module raises about itself: an argument the wire cannot carry, a route the
 * client refuses to build, or bytes that do not fit the contract.  None of them is transient — the
 * endpoint was either never asked or answered something unreadable — so a blind replay cannot change
 * the answer, which is why `retryable` is false and no retry action is offered.  Conditions the
 * server actually judges (session, revision conflict) keep the server's own flags: they arrive
 * through the pass-throughs further down, not through here.
 */
function fail<T>(code: RemoteExchangeErrorCode, detail?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.remote_exchange.${code.toLowerCase()}`,
      available_actions: [],
      ...(detail === undefined ? {} : { details: detail }),
    },
  };
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function requiredText(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

/**
 * A field the server may answer with an explicit null: null is the answer ("nothing selected yet"),
 * a non-string or an absent key is a contract defect the dialog must not guess around.
 */
function nullableText(value: unknown): string | null | undefined {
  if (value === null) return null;
  return typeof value === "string" ? value : undefined;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? Math.trunc(value) : null;
}

function boolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function stringList(value: unknown): readonly string[] | null {
  return Array.isArray(value) && value.every((item) => typeof item === "string")
    ? (value as string[])
    : null;
}

function recordMap(value: unknown): Readonly<Record<string, unknown>> | null {
  return isRecord(value) ? value : null;
}

function booleanMap(value: unknown): Readonly<Record<string, boolean>> | null {
  if (!isRecord(value)) return null;
  return Object.values(value).every((item) => typeof item === "boolean")
    ? (value as Record<string, boolean>)
    : null;
}

const PROCEDURES: readonly string[] = [
  "check-out-xml",
  "check-out-local-database",
  "check-in-xml",
  "check-in-local-database",
];
const TARGETS: readonly string[] = ["xml", "p6-pro-local-database"];
const IMPORT_ACTIONS: readonly string[] = ["update-existing", "replace-existing", "ignore"];
const DIRECTIONS: readonly string[] = ["check-out", "check-in"];

function parseProcedure(value: unknown): RemoteExchangeProcedure | null {
  return typeof value === "string" && PROCEDURES.includes(value)
    ? (value as RemoteExchangeProcedure)
    : null;
}

function parseTarget(value: unknown): RemoteExchangeTarget | null | undefined {
  if (value === null || value === undefined) return null;
  return typeof value === "string" && TARGETS.includes(value)
    ? (value as RemoteExchangeTarget)
    : undefined;
}

function parseImportAction(value: unknown): RemoteExchangeImportAction | null | undefined {
  if (value === null || value === undefined) return null;
  return typeof value === "string" && IMPORT_ACTIONS.includes(value)
    ? (value as RemoteExchangeImportAction)
    : undefined;
}

function parseDirection(value: unknown): RemoteExchangeDirection | null {
  return typeof value === "string" && DIRECTIONS.includes(value)
    ? (value as RemoteExchangeDirection)
    : null;
}

/** Every read and write lands here, so a document the server did not send stops now. */
function load<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null ? fail<T>("INVALID_REMOTE_EXCHANGE_RESPONSE") : { ok: true, data: parsed };
}

function parseGlobalDataEffect(value: unknown): RemoteExchangeGlobalDataEffect | null {
  if (!isRecord(value)) return null;
  const existing = boolean(value.existing_global_data_updated);
  const added = boolean(value.new_global_data_added);
  return existing === null || added === null
    ? null
    : Object.freeze({ existing_global_data_updated: existing, new_global_data_added: added });
}

function parseStatusFields(value: unknown): RemoteExchangeStatusFields | null {
  if (!isRecord(value)) return null;
  const status = text(value.check_out_status);
  const by = text(value.checked_out_by);
  const at = text(value.date_checked_out);
  const exchanges = text(value.exchanges_data);
  if (status === null || by === null || at === null || exchanges === null) return null;
  return Object.freeze({
    check_out_status: status,
    checked_out_by: by,
    date_checked_out: at,
    exchanges_data: exchanges,
  });
}

function parseCheckOutSummary(value: unknown): RemoteExchangeCheckOutSummary | null {
  if (!isRecord(value)) return null;
  const projectIds = stringList(value.project_ids);
  const closed = stringList(value.closed_project_ids);
  const baselines = stringList(value.baselines);
  const databases = stringList(value.local_databases);
  const target = parseTarget(value.target);
  const exchanges = boolean(value.exchanges_data);
  if (
    projectIds === null
    || closed === null
    || baselines === null
    || databases === null
    || target === undefined
    || exchanges === null
  ) {
    return null;
  }
  return Object.freeze({
    project_ids: projectIds,
    closed_project_ids: closed,
    baselines,
    local_databases: databases,
    target,
    exchanges_data: exchanges,
  });
}

function parseCheckInSummary(value: unknown): RemoteExchangeCheckInSummary | null {
  if (!isRecord(value)) return null;
  const action = parseImportAction(value.import_action);
  const currencyType = nullableText(value.currency_type);
  const currencyOffered = boolean(value.currency_type_offered);
  const requested = boolean(value.delete_unreferenced);
  const dataTypes = stringList(value.delete_data_types);
  const baselines = stringList(value.baselines);
  const loginRequired = boolean(value.local_database_login_required);
  const effect = parseGlobalDataEffect(value.global_data_effect);
  const exchanges = boolean(value.exchanges_data);
  if (
    action === undefined
    || currencyType === undefined
    || currencyOffered === null
    || requested === null
    || dataTypes === null
    || baselines === null
    || loginRequired === null
    || effect === null
    || exchanges === null
  ) {
    return null;
  }
  return Object.freeze({
    import_action: action,
    currency_type: currencyType,
    currency_type_offered: currencyOffered,
    delete_unreferenced: requested,
    delete_data_types: dataTypes,
    baselines,
    local_database_login_required: loginRequired,
    global_data_effect: effect,
    exchanges_data: exchanges,
  });
}

export function parseRemoteExchangeCatalogue(value: unknown): RemoteExchangeCatalogue | null {
  if (!isRecord(value) || value.contract_version !== REMOTE_EXCHANGE_API_VERSION) return null;
  if (value.kind !== "remote_exchange_catalogue") return null;
  if (!Array.isArray(value.procedures)) return null;
  const importActions = stringList(value.import_actions);
  const targets = stringList(value.targets);
  if (importActions === null || targets === null || !isRecord(value.rules)) return null;
  const rules = value.rules;
  const mustBeOpen = boolean(rules.project_must_be_open);
  const suffix = requiredText(rules.local_database_suffix);
  const statusExchanges = boolean(rules.status_field_exchanges_data);
  const deleteScope = stringList(rules.delete_unreferenced_scope);
  const deleteNever = stringList(rules.delete_never_touches);
  const localCheckIn = stringList(rules.local_database_check_in_actions);
  const navigation = stringList(rules.navigation);
  if (
    mustBeOpen === null
    || suffix === null
    || statusExchanges === null
    || deleteScope === null
    || deleteNever === null
    || localCheckIn === null
    || navigation === null
    || !navigation.every((step) => step === "prev" || step === "next")
  ) {
    return null;
  }
  const procedures: RemoteExchangeProcedureChoice[] = [];
  for (const entry of value.procedures) {
    if (!isRecord(entry)) return null;
    const id = parseProcedure(entry.id);
    const title = requiredText(entry.title);
    const page = integer(entry.help_page);
    const windows = stringList(entry.windows);
    const direction = parseDirection(entry.direction);
    const menuPath = requiredText(entry.menu_path);
    if (
      id === null
      || title === null
      || page === null
      || page < 1
      || windows === null
      || windows.length === 0
      || direction === null
      || menuPath === null
    ) {
      return null;
    }
    procedures.push(
      Object.freeze({
        id,
        title,
        help_page: page,
        windows,
        direction,
        menu_path: menuPath,
      }),
    );
  }
  if (!isRecord(value.out_of_scope)) return null;
  const pages = value.out_of_scope.pages;
  const reasonKey = requiredText(value.out_of_scope.reason_key);
  if (!Array.isArray(pages) || !pages.every((page) => Number.isInteger(page)) || reasonKey === null) {
    return null;
  }
  return Object.freeze({
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    kind: "remote_exchange_catalogue",
    procedures: Object.freeze(procedures),
    import_actions: Object.freeze(importActions as RemoteExchangeImportAction[]),
    targets: Object.freeze(targets as RemoteExchangeTarget[]),
    rules: Object.freeze({
      project_must_be_open: mustBeOpen,
      local_database_suffix: suffix,
      status_field_exchanges_data: statusExchanges,
      delete_unreferenced_scope: deleteScope,
      delete_never_touches: deleteNever,
      local_database_check_in_actions: localCheckIn,
      navigation: Object.freeze(navigation as RemoteExchangeDirectionStep[]),
    }),
    out_of_scope: Object.freeze({
      pages: Object.freeze(pages as number[]),
      reason_key: reasonKey,
    }),
  });
}

export function parseRemoteExchangeSession(value: unknown): RemoteExchangeSession | null {
  if (!isRecord(value) || value.contract_version !== REMOTE_EXCHANGE_API_VERSION) return null;
  if (value.kind !== "remote_exchange_session") return null;
  const procedure = parseProcedure(value.procedure);
  const direction = parseDirection(value.direction);
  const sessionId = text(value.session_id);
  const stepIndex = integer(value.step_index);
  const window = requiredText(value.window);
  const windows = stringList(value.windows);
  const canBack = boolean(value.can_go_back);
  const canNext = boolean(value.can_go_next);
  const atFinish = boolean(value.at_finish);
  const projects = stringList(value.projects);
  const openProjects = stringList(value.open_projects);
  const checkedOut = stringList(value.checked_out_projects);
  const revision = integer(value.expected_revision);
  const baselines = stringList(value.baselines);
  const target = parseTarget(value.target);
  const importAction = parseImportAction(value.import_action);
  const deleteRequested = boolean(value.delete_unreferenced);
  const deleteTypes = stringList(value.delete_data_types);
  const source = text(value.source_database);
  const connected = boolean(value.connected_to_eppm);
  const currencyTypes = stringList(value.currency_types);
  const currencyType = nullableText(value.currency_type);
  const statusExchanges = boolean(value.status_field_exchanges_data);
  const expiresAt = requiredText(value.expires_at);
  if (
    procedure === null
    || direction === null
    || sessionId === null
    || stepIndex === null
    || stepIndex < 0
    || window === null
    || windows === null
    || canBack === null
    || canNext === null
    || atFinish === null
    || projects === null
    || openProjects === null
    || checkedOut === null
    || revision === null
    || baselines === null
    || target === undefined
    || importAction === undefined
    || deleteRequested === null
    || deleteTypes === null
    || source === null
    || connected === null
    || currencyTypes === null
    || currencyType === undefined
    || statusExchanges === null
    || expiresAt === null
  ) {
    return null;
  }
  return Object.freeze({
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    kind: "remote_exchange_session",
    session_id: sessionId,
    procedure,
    direction,
    step_index: stepIndex,
    window,
    windows,
    can_go_back: canBack,
    can_go_next: canNext,
    at_finish: atFinish,
    projects,
    open_projects: openProjects,
    checked_out_projects: checkedOut,
    expected_revision: revision,
    baselines,
    target,
    import_action: importAction,
    delete_unreferenced: deleteRequested,
    delete_data_types: deleteTypes,
    source_database: source,
    connected_to_eppm: connected,
    currency_types: currencyTypes,
    currency_type: currencyType,
    status_field_exchanges_data: statusExchanges,
    expires_at: expiresAt,
  });
}

export function parseRemoteExchangePreview(value: unknown): RemoteExchangePreview | null {
  if (!isRecord(value) || value.contract_version !== REMOTE_EXCHANGE_API_VERSION) return null;
  if (value.kind !== "remote_exchange_preview") return null;
  const procedure = parseProcedure(value.procedure);
  const direction = parseDirection(value.direction);
  const menuPath = requiredText(value.menu_path);
  const window = requiredText(value.window);
  const completed = stringList(value.windows_completed);
  const atFinish = boolean(value.at_finish);
  const wouldWrite = boolean(value.would_write);
  const applyOrder = requiredText(value.apply_order);
  const projects = stringList(value.projects);
  const closed = stringList(value.closed_projects);
  const baselines = stringList(value.baselines);
  const databases = stringList(value.local_database);
  const importAction = parseImportAction(value.import_action);
  const effect = parseGlobalDataEffect(value.global_data_effect);
  const checkOut = parseCheckOutSummary(value.check_out ?? value.summary);
  const checkIn = parseCheckInSummary(value.check_in ?? value.summary);
  const statusExchanges = boolean(value.status_field_exchanges_data);
  if (
    procedure === null
    || direction === null
    || menuPath === null
    || window === null
    || completed === null
    || atFinish === null
    || wouldWrite === null
    || applyOrder === null
    || projects === null
    || closed === null
    || baselines === null
    || databases === null
    || importAction === undefined
    || effect === null
    // The preview carries both halves; a deployment that answers one only is still readable here,
    // so parse whichever is present and require at least one.
    || (checkOut === null && checkIn === null)
    || statusExchanges === null
    || !isRecord(value.delete_unreferenced)
    || !isRecord(value.scope)
  ) {
    return null;
  }
  const deleteBlock = value.delete_unreferenced;
  const requested = boolean(deleteBlock.requested);
  const dataTypes = stringList(deleteBlock.data_types);
  const globalAffected = boolean(deleteBlock.global_data_affected);
  const tenantId = requiredText(value.scope.tenant_id);
  const projectId = requiredText(value.scope.project_id);
  if (
    requested === null
    || dataTypes === null
    || globalAffected === null
    || tenantId === null
    || projectId === null
  ) {
    return null;
  }
  return Object.freeze({
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    kind: "remote_exchange_preview",
    procedure,
    direction,
    menu_path: menuPath,
    window,
    windows_completed: completed,
    at_finish: atFinish,
    would_write: wouldWrite,
    apply_order: applyOrder,
    projects,
    closed_projects: closed,
    baselines,
    local_database: databases,
    import_action: importAction,
    delete_unreferenced: Object.freeze({
      requested,
      data_types: dataTypes,
      global_data_affected: globalAffected,
    }),
    global_data_effect: effect,
    check_out: checkOut ?? Object.freeze({
      // `_preview` answers the check-in half only; the check-out numbers are the same envelope's
      // top-level lists. The destination is not among them — it lives on the session — so the
      // derived half does not claim a target the deployment never stated.
      project_ids: projects,
      closed_project_ids: closed,
      baselines,
      local_databases: databases,
      target: null,
      exchanges_data: true,
    }),
    check_in: checkIn ?? Object.freeze({
      import_action: importAction,
      // The envelope stated no currency, so the derived half states none rather than inventing one;
      // Finish's currency gate only ever fires on a dictionary the server said it offered.
      currency_type: null,
      currency_type_offered: false,
      delete_unreferenced: requested,
      delete_data_types: dataTypes,
      baselines,
      local_database_login_required: false,
      global_data_effect: effect,
      exchanges_data: true,
    }),
    status_field_exchanges_data: statusExchanges,
    scope: Object.freeze({ tenant_id: tenantId, project_id: projectId }),
  });
}

export function parseRemoteExchangeApplied(value: unknown): RemoteExchangeApplied | null {
  if (!isRecord(value) || value.contract_version !== REMOTE_EXCHANGE_API_VERSION) return null;
  if (value.kind !== "remote_exchange_applied") return null;
  const procedure = parseProcedure(value.procedure);
  const direction = parseDirection(value.direction);
  const status = parseStatusFields(value.status);
  const summary = recordMap(value.summary);
  const consequence = booleanMap(value.consequence);
  if (procedure === null || direction === null || status === null || summary === null || consequence === null) {
    return null;
  }
  let document: RemoteExchangeDocument | null = null;
  if (value.document !== null && value.document !== undefined) {
    if (!isRecord(value.document)) return null;
    const encoding = requiredText(value.document.encoding);
    const data = text(value.document.data);
    if (encoding === null || data === null) return null;
    document = Object.freeze({ encoding, data });
  }
  // The check-out half answers with a document and no rows at all; the check-in half always carries
  // the rows its import touched — an empty list included — so a missing key there is a broken answer
  // rather than an import of nothing.
  const rowsValue = value.rows === undefined && direction === "check-out" ? [] : value.rows;
  if (!Array.isArray(rowsValue)) return null;
  const rows = rowsValue.map((entry): RemoteExchangeImportRow | null => {
    if (!isRecord(entry)) return null;
    const values = recordMap(entry.values);
    const extensions = recordMap(entry.extensions);
    const warnings = stringList(entry.warnings);
    return values === null || extensions === null || warnings === null
      ? null
      : Object.freeze({ values, extensions, warnings });
  });
  if (rows.some((row) => row === null)) return null;
  const format = text(value.format);
  const statusExchanges = boolean(value.status_field_exchanges_data);
  const importAction = parseImportAction(value.import_action);
  const effect = value.global_data_effect === undefined ? null : parseGlobalDataEffect(value.global_data_effect);
  const released = boolean(value.released);
  if (value.global_data_effect !== undefined && effect === null) return null;
  // The halves answer differently on purpose; require what the direction promises.
  if (direction === "check-out" && (document === null || format === null || statusExchanges === null)) {
    return null;
  }
  if (direction === "check-in" && released === null) return null;
  // parseImportAction returns undefined only for a value that is present but is not one of the
  // wire's actions; null means "no action was taken".  The applied record types the field as
  // action-or-null, so an unreadable value rejects the whole answer rather than travelling onwards
  // as undefined, which the window would then render as the same "no action" as an omitted key.
  if (importAction === undefined) return null;
  return Object.freeze({
    contract_version: REMOTE_EXCHANGE_API_VERSION,
    kind: "remote_exchange_applied",
    procedure,
    direction,
    status,
    summary,
    consequence,
    document,
    format,
    status_field_exchanges_data: statusExchanges,
    rows: Object.freeze(rows as RemoteExchangeImportRow[]),
    import_action: importAction,
    global_data_effect: effect,
    released,
  });
}

/** A 204 has no body to parse; the abandon call only needs to know the draft died. */
export function remoteExchangeAbandonedSessionId(value: unknown): string | null {
  if (!isRecord(value)) return null;
  return text(value.session_id);
}

export async function loadRemoteExchangeCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<RemoteExchangeCatalogue>> {
  return load(
    await transport.get<unknown>(remoteExchangePath(context, "catalogue"), context),
    parseRemoteExchangeCatalogue,
  );
}

export async function openRemoteExchangeSession(
  transport: ApiTransport,
  context: ProjectContext,
  request: RemoteExchangeOpenRequest,
): Promise<ApiResult<RemoteExchangeSession>> {
  if (!request.procedure) return fail<RemoteExchangeSession>("REMOTE_EXCHANGE_UNSUPPORTED_PROCEDURE");
  if (request.project_ids.length === 0) {
    return fail<RemoteExchangeSession>("REMOTE_EXCHANGE_NO_PROJECTS_SELECTED");
  }
  return load(
    await transport.post<RemoteExchangeOpenRequest, unknown>(
      remoteExchangePath(context, "sessions"),
      request,
      context,
    ),
    parseRemoteExchangeSession,
  );
}

export async function readRemoteExchangeSession(
  transport: ApiTransport,
  context: ProjectContext,
  sessionId: string,
): Promise<ApiResult<RemoteExchangeSession>> {
  if (!sessionId) return fail<RemoteExchangeSession>("REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  return load(
    await transport.get<unknown>(remoteExchangePath(context, `sessions/${encodeURIComponent(sessionId)}`), context),
    parseRemoteExchangeSession,
  );
}

export async function editRemoteExchangeSession(
  transport: ApiTransport,
  context: ProjectContext,
  sessionId: string,
  request: RemoteExchangeEditRequest,
): Promise<ApiResult<RemoteExchangeSession>> {
  if (!sessionId) return fail<RemoteExchangeSession>("REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  if (!transport.put) return fail<RemoteExchangeSession>("REMOTE_EXCHANGE_HTTP_PUT_UNSUPPORTED");
  // The route answers an edit with the same envelope a read does — window list, position and lease
  // token included — so the dialog takes that answer instead of recomputing where it now stands.
  const response = await transport.put<RemoteExchangeEditRequest, unknown>(
    remoteExchangePath(context, `sessions/${encodeURIComponent(sessionId)}`),
    request,
    context,
  );
  return load(response, parseRemoteExchangeSession);
}

export async function advanceRemoteExchange(
  transport: ApiTransport,
  context: ProjectContext,
  sessionId: string,
  direction: RemoteExchangeDirectionStep,
): Promise<ApiResult<RemoteExchangeSession>> {
  if (!sessionId) return fail<RemoteExchangeSession>("REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  return load(
    await transport.post<RemoteExchangeAdvanceRequest, unknown>(
      remoteExchangePath(context, `sessions/${encodeURIComponent(sessionId)}/advance`),
      { direction },
      context,
    ),
    parseRemoteExchangeSession,
  );
}

export async function previewRemoteExchange(
  transport: ApiTransport,
  context: ProjectContext,
  sessionId: string,
): Promise<ApiResult<RemoteExchangePreview>> {
  if (!sessionId) return fail<RemoteExchangePreview>("REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  return load(
    await transport.post<Record<string, never>, unknown>(
      remoteExchangePath(context, `sessions/${encodeURIComponent(sessionId)}/preview`),
      {},
      context,
    ),
    parseRemoteExchangePreview,
  );
}

export async function applyRemoteExchangeCheckOut(
  transport: ApiTransport,
  context: ProjectContext,
  sessionId: string,
  request: RemoteExchangeCheckOutApplyRequest,
): Promise<ApiResult<RemoteExchangeApplied>> {
  if (!sessionId) return fail<RemoteExchangeApplied>("REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  return load(
    await transport.post<RemoteExchangeCheckOutApplyRequest, unknown>(
      remoteExchangePath(context, `sessions/${encodeURIComponent(sessionId)}/apply`),
      request,
      context,
    ),
    parseRemoteExchangeApplied,
  );
}

export async function applyRemoteExchangeCheckIn(
  transport: ApiTransport,
  context: ProjectContext,
  sessionId: string,
  request: RemoteExchangeCheckInApplyRequest,
): Promise<ApiResult<RemoteExchangeApplied>> {
  if (!sessionId) return fail<RemoteExchangeApplied>("REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  return load(
    await transport.post<RemoteExchangeCheckInApplyRequest, unknown>(
      remoteExchangePath(context, `sessions/${encodeURIComponent(sessionId)}/apply`),
      request,
      context,
    ),
    parseRemoteExchangeApplied,
  );
}

export async function abandonRemoteExchangeSession(
  transport: ApiTransport,
  context: ProjectContext,
  sessionId: string,
): Promise<ApiResult<string | null>> {
  if (!sessionId) return fail<string | null>("REMOTE_EXCHANGE_SESSION_ID_REQUIRED");
  if (!transport.delete) return fail<string | null>("REMOTE_EXCHANGE_HTTP_DELETE_UNSUPPORTED");
  // 204 carries no envelope, so the id is read defensively: an absent answer still means the
  // draft is gone, which is what the caller needs to know.
  const response = await transport.delete<Record<string, never>, unknown>(
    remoteExchangePath(context, `sessions/${encodeURIComponent(sessionId)}`),
    {},
    context,
  );
  if (!response.ok) return { ok: false, error: response.error };
  return { ok: true, data: remoteExchangeAbandonedSessionId(response.data) };
}

/**
 * The lease token Finish must spend.
 *
 * The wizard's own `expected_revision` is the only acceptable value: posting the revision the
 * client happens to hold in memory would turn an optimistic guard into a rubber stamp, and
 * omitting it lets the route fall back to the same number anyway.
 */
export function remoteExchangeLeaseToken(session: Pick<RemoteExchangeSession, "expected_revision">): number {
  return session.expected_revision;
}

/**
 * The name the exported document is offered under.
 *
 * The bytes are always the interchange API's document, so the extension follows the format the
 * route reported instead of inventing a database file that was never written. p.2's own naming —
 * the local database is the source plus `_Local` — is carried as a marker so a check-out aimed at
 * P6 Pro does not save under the same name as one aimed at XML.
 */
export function remoteExchangeDownloadName(projectId: string, applied: RemoteExchangeApplied): string {
  const target = text(applied.summary.target);
  const format = (text(applied.format) ?? "PRIMAVERA_XML").toLowerCase();
  const extension = format === "primavera_xml" ? "xml" : format.replace(/[^a-z0-9]+/g, "_");
  const local = target === "p6-pro-local-database" ? "_Local" : "";
  return `${projectId.replace(/[^A-Za-z0-9._-]/g, "_")}${local}_check_out.${extension}`;
}
