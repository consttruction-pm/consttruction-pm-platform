/**
 * Typed client for the Project Checker family (`cubi-project-checker.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/project-checker`, served by
 * `src/construction_pm/http/project_checker_routes.py` over
 * `src/construction_pm/project_checker_api.py`. The wire contract itself is asserted in
 * `tests/test_project_checker.py`, `tests/test_project_checker_persistence.py`,
 * `tests/test_project_checker_routes.py` and `tests/test_project_checker_production_composition.py`;
 * this file is the browser's reading of that same contract and decides nothing of its own.
 *
 * Help basis (Oracle Primavera Cloud Portal Help v26, G57535-02):
 *   - Ch.11 "Project Checker", printed "Page 29 of 31" to "Page 31 of 31" (pages.txt indices
 *     452-454) — the option list, the three check groups, the four severities, the overview
 *     grid, and the report file name.
 *   - Ch.14, printed "Page 38 of 187" (index 559) — the Database Configuration dialog whose
 *     "Enable Project Checker" option has no counterpart in this deployment; it is carried as
 *     an open decision rather than dropped.
 *
 * Four wire facts the window depends on:
 *
 * 1. The run is read-only. `POST /run` changes no project row, which is why the router answers
 *    it on the project read privilege and why a window may re-run without a confirmation step.
 * 2. `groups` is a list; the router also accepts a comma string, and this client always sends
 *    the list so the answer cannot depend on a coercion.
 * 3. Every answer carries the same `digest` for the same findings. Two runs a minute apart over
 *    unchanged data are the same result, so the window may show "no change since the last run"
 *    without comparing documents.
 * 4. The register is the source of past runs: `GET …/runs` answers stored summaries (columns,
 *    not payload parses), and `GET …/runs/<id>` answers the full document again, verified against
 *    the digest stored beside it. A stored report is re-rendered from that document.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";

export const PROJECT_CHECKER_API_VERSION = "cubi-project-checker.v1" as const;

export const PROJECT_CHECKER_LIST_LIMIT_DEFAULT = 50;
export const PROJECT_CHECKER_LIST_LIMIT_MAX = 200;

/** Help index 453: the three groups the option list offers. */
export type ProjectCheckerGroup = "business_rule" | "foreign_key" | "unique_key";
export const PROJECT_CHECKER_GROUPS: readonly ProjectCheckerGroup[] = [
  "business_rule",
  "foreign_key",
  "unique_key",
];

/** Help index 453: 1 Important, 2 Significant, 3 Moderate, 4 Low. */
export type ProjectCheckerSeverity = 1 | 2 | 3 | 4;
export const PROJECT_CHECKER_SEVERITY_LABELS: Record<ProjectCheckerSeverity, string> = {
  1: "Important",
  2: "Significant",
  3: "Moderate",
  4: "Low",
};

/** A check whose tables are absent is reported as not run, never as clean. */
export type ProjectCheckerStatus = "ran" | "skipped_priority" | "skipped_group" | "table_absent";

/** Every code this family can put on the wire, transport refusals included. */
export type ProjectCheckerErrorCode =
  | "PROJECT_CHECKER_NO_PROJECT"
  | "PROJECT_CHECKER_PROJECT_LIST_INVALID"
  | "PROJECT_CHECKER_DUPLICATE_PROJECT"
  | "PROJECT_CHECKER_PROJECT_UNKNOWN"
  | "PROJECT_CHECKER_SCOPE_PROJECT_MISSING"
  | "PROJECT_CHECKER_NO_GROUP"
  | "PROJECT_CHECKER_UNKNOWN_GROUP"
  | "PROJECT_CHECKER_GROUP_LIST_INVALID"
  | "PROJECT_CHECKER_LIMIT_INVALID"
  | "PROJECT_CHECKER_LIMIT_OUT_OF_RANGE"
  | "PROJECT_CHECKER_RUN_ID_REQUIRED"
  | "PROJECT_CHECKER_RUN_NOT_FOUND"
  | "PROJECT_CHECKER_RUN_UNREADABLE"
  | "PROJECT_CHECKER_RUN_ID_CONFLICT"
  | "PROJECT_CHECKER_RUN_REFUSED"
  | "PROJECT_CHECKER_TENANT_REQUIRED"
  | "PROJECT_CHECKER_CONTRACT_MISMATCH"
  | "PROJECT_CHECKER_DIGEST_REQUIRED"
  | "PROJECT_CHECKER_DIGEST_MISMATCH"
  | "PROJECT_CHECKER_NAMESPACE"
  | "PROJECT_CHECKER_NOT_AUTHORIZED"
  | "INVALID_PROJECT_CHECKER_RESPONSE"
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "METHOD_NOT_ALLOWED"
  | "REQUEST_BODY_INVALID";

export type ProjectCheckerOptions = {
  readonly groups: readonly ProjectCheckerGroup[];
  readonly group_by_options: boolean;
  readonly priority_only: boolean;
  readonly errors_only: boolean;
};

export type ProjectCheckerTotals = {
  readonly checks_selected: number;
  readonly checks_run: number;
  readonly checks_not_run: number;
  readonly checks_skipped: number;
  readonly violations: number;
  readonly activities_scanned: number;
};

/** One project the tenant may check, from the row's own list. */
export type ProjectCheckerProject = {
  readonly project_id: string;
  readonly name: string;
};

export type ProjectCheckerOpenDecision = {
  readonly topic: string;
  readonly clause: string;
  readonly implemented_today: string;
  readonly option_a_implement: string;
  readonly option_a_cost: string;
  readonly option_b_diverge: string;
  readonly option_b_consequence: string;
};

/** The catalog row Help index 453 shows before anything runs. */
export type ProjectCheckerCatalogue = {
  readonly contract: typeof PROJECT_CHECKER_API_VERSION;
  readonly groups: readonly { readonly group: string; readonly label: string; readonly checks: number }[];
  readonly severities: readonly { readonly severity: number; readonly label: string }[];
  readonly priority_threshold: number;
  readonly checks: readonly ProjectCheckerCatalogEntry[];
  readonly report_file_default: string;
  readonly open_decisions: readonly ProjectCheckerOpenDecision[];
};

export type ProjectCheckerCatalogEntry = {
  readonly check_id: string;
  readonly group: string;
  readonly group_label: string;
  readonly severity: number;
  readonly severity_label: string;
  readonly title: string;
  readonly basis: string;
  readonly sql: string;
  readonly requires: readonly string[];
};

export type ProjectCheckerFinding = {
  readonly subject: string;
  readonly detail: string;
  readonly activity_id: string | null;
};

export type ProjectCheckerCheck = {
  readonly check_id: string;
  readonly title: string;
  readonly severity: number;
  readonly severity_label: string;
  readonly status: ProjectCheckerStatus;
  readonly sql: string;
  readonly basis: string;
  readonly violation_count: number;
  readonly per_project: Readonly<Record<string, number>>;
  readonly findings: readonly ProjectCheckerFinding[];
  readonly number: number | null;
};

export type ProjectCheckerSection = {
  readonly group: string;
  readonly group_label: string;
  readonly checks: readonly ProjectCheckerCheck[];
};

/** The overview grid: one cell per group and severity, each an anchor in the report. */
export type ProjectCheckerOverviewCell = {
  readonly group: string;
  readonly group_label: string;
  readonly severity: number;
  readonly severity_label: string;
  readonly checks: number;
  readonly violations: number;
};

export type ProjectCheckerReport = {
  readonly contract: typeof PROJECT_CHECKER_API_VERSION;
  readonly run_id: string;
  readonly generated_at: string;
  readonly report_file_name: string;
  readonly overwrite_existing: boolean;
  readonly tenant_id: string;
  readonly projects: readonly string[];
  readonly options: ProjectCheckerOptions;
  readonly overview: readonly ProjectCheckerOverviewCell[];
  readonly sections: readonly ProjectCheckerSection[];
  readonly totals: ProjectCheckerTotals;
  readonly digest: string;
  /** Present on a run answer and on a reopened run; absent on a stored summary. */
  readonly summary?: string;
  readonly actor_user_id?: string;
  readonly report_html_path?: string;
  readonly stored?: boolean;
};

/** One row of the run register. Every value here is a column, so listing stays cheap. */
export type ProjectCheckerRunSummary = {
  readonly run_id: string;
  readonly actor_user_id: string;
  readonly requested_at: string;
  readonly contract: string;
  readonly groups: readonly string[];
  readonly options: {
    readonly group_by_options: boolean;
    readonly priority_only: boolean;
    readonly errors_only: boolean;
    readonly overwrite_existing: boolean;
  };
  readonly report_file_name: string;
  readonly projects: readonly string[];
  readonly totals: ProjectCheckerTotals;
  readonly digest: string;
};

export type ProjectCheckerRunList = {
  readonly contract: typeof PROJECT_CHECKER_API_VERSION;
  readonly project_id: string;
  readonly runs: readonly ProjectCheckerRunSummary[];
  readonly limit: number;
  readonly limit_max: number;
};

/** What the dialog needs before it can offer a run. */
export type ProjectCheckerRow = {
  readonly contract: typeof PROJECT_CHECKER_API_VERSION;
  readonly tenant_id: string;
  readonly project_id: string;
  readonly available_projects: readonly ProjectCheckerProject[];
  readonly defaults: ProjectCheckerOptions & { readonly overwrite_existing: boolean };
  readonly last_run: ProjectCheckerRunSummary | null;
  readonly runs_recorded: number;
};

export type ProjectCheckerRequest = {
  readonly project_ids: readonly string[];
  readonly groups: readonly ProjectCheckerGroup[];
  readonly group_by_options: boolean;
  readonly priority_only: boolean;
  readonly errors_only: boolean;
  readonly overwrite_existing: boolean;
};

export function projectCheckerPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/project-checker`;
  return tail ? `${base}/${tail.replace(/^\//, "")}` : base;
}

/** Where the register's rendered HTML document lives for a stored run. */
export function projectCheckerReportPath(context: ProjectContext, runId: string): string {
  return projectCheckerPath(context, `runs/${encodeURIComponent(runId)}/report.html`);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: ProjectCheckerErrorCode, detail?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.project_checker.${code.toLowerCase().replace(/^project_checker_/, "")}`,
      available_actions: [],
      ...(detail === undefined ? {} : { details: { detail } }),
    },
  };
}

function requiredText(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function anyText(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) ? value : null;
}

function flag(value: unknown): boolean | null {
  if (typeof value === "boolean") return value;
  if (value === 0 || value === 1) return value === 1;
  return null;
}

function groupList(value: unknown): readonly ProjectCheckerGroup[] | null {
  if (!Array.isArray(value)) return null;
  const groups: ProjectCheckerGroup[] = [];
  for (const entry of value) {
    if (typeof entry !== "string" || !PROJECT_CHECKER_GROUPS.includes(entry as ProjectCheckerGroup)) {
      return null;
    }
    groups.push(entry as ProjectCheckerGroup);
  }
  return groups;
}

/** A shape we cannot show is a refusal, never a half-rendered dialog. */
function load<T>(
  result: ApiResult<unknown>,
  parse: (value: unknown) => T | null,
): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null ? fail<T>("INVALID_PROJECT_CHECKER_RESPONSE") : { ok: true, data: parsed };
}

function parseTotals(value: unknown): ProjectCheckerTotals | null {
  if (!isRecord(value)) return null;
  const keys = [
    "checks_selected",
    "checks_run",
    "checks_not_run",
    "checks_skipped",
    "violations",
    "activities_scanned",
  ] as const;
  const out: Record<string, number> = {};
  for (const key of keys) {
    const number = integer(value[key]);
    if (number === null || number < 0) return null;
    out[key] = number;
  }
  return out as unknown as ProjectCheckerTotals;
}

function parseFinding(value: unknown): ProjectCheckerFinding | null {
  if (!isRecord(value)) return null;
  const subject = anyText(value.subject);
  const detail = anyText(value.detail);
  if (subject === null || detail === null) return null;
  // The engine writes `"activity_id": null` for every finding that is not about one
  // activity — a check whose table is absent, a duplicate that spans the project. An
  // omitted key and an explicit null are the same fact here; only a value that is
  // neither a string nor null is a document this client should refuse.
  const raw = value.activity_id;
  if (raw === undefined || raw === null) return Object.freeze({ subject, detail, activity_id: null });
  const activity = anyText(raw);
  if (activity === null) return null;
  return Object.freeze({ subject, detail, activity_id: activity });
}

function parseCheck(value: unknown): ProjectCheckerCheck | null {
  if (!isRecord(value)) return null;
  const checkId = requiredText(value.check_id);
  const title = anyText(value.title);
  const severity = integer(value.severity);
  const severityLabel = anyText(value.severity_label);
  const status = value.status;
  if (!checkId || title === null || severity === null || severityLabel === null) return null;
  if (
    status !== "ran" &&
    status !== "skipped_priority" &&
    status !== "skipped_group" &&
    status !== "table_absent"
  ) {
    return null;
  }
  const violations = integer(value.violation_count);
  if (violations === null || violations < 0) return null;
  if (!Array.isArray(value.findings)) return null;
  const findings = value.findings.map(parseFinding);
  if (findings.some((finding) => finding === null)) return null;
  const perProject: Record<string, number> = {};
  if (isRecord(value.per_project)) {
    for (const [project, count] of Object.entries(value.per_project)) {
      const number = integer(count);
      if (number === null) return null;
      perProject[project] = number;
    }
  }
  const number = value.number === undefined || value.number === null ? null : integer(value.number);
  if (number === null && value.number !== null && value.number !== undefined) return null;
  return Object.freeze({
    check_id: checkId,
    title,
    severity,
    severity_label: severityLabel,
    status: status as ProjectCheckerStatus,
    sql: anyText(value.sql) ?? "",
    basis: anyText(value.basis) ?? "",
    violation_count: violations,
    per_project: Object.freeze(perProject),
    findings: Object.freeze(findings as ProjectCheckerFinding[]),
    number,
  });
}

function parseSection(value: unknown): ProjectCheckerSection | null {
  if (!isRecord(value) || !Array.isArray(value.checks)) return null;
  const group = requiredText(value.group);
  const checks = value.checks.map(parseCheck);
  if (!group || checks.some((check) => check === null)) return null;
  return Object.freeze({
    group,
    group_label: anyText(value.group_label) ?? group,
    checks: Object.freeze(checks as ProjectCheckerCheck[]),
  });
}

/** The full report document, as stored and as served. */
function parseReport(value: unknown): ProjectCheckerReport | null {
  if (!isRecord(value) || value.contract !== PROJECT_CHECKER_API_VERSION) return null;
  const runId = requiredText(value.run_id);
  const digest = requiredText(value.digest);
  const generatedAt = requiredText(value.generated_at);
  const fileName = requiredText(value.report_file_name);
  const tenant = requiredText(value.tenant_id);
  const totals = parseTotals(value.totals);
  const options = value.options;
  if (!runId || !digest || !generatedAt || !fileName || !tenant || totals === null) return null;
  if (!isRecord(options) || !Array.isArray(value.sections) || !Array.isArray(value.overview)) return null;
  const groups = groupList(options.groups);
  const groupBy = flag(options.group_by_options);
  const priority = flag(options.priority_only);
  const errors = flag(options.errors_only);
  const overwrite = flag(value.overwrite_existing);
  if (groups === null || groupBy === null || priority === null || errors === null || overwrite === null) {
    return null;
  }
  if (!Array.isArray(value.projects) || value.projects.some((id) => typeof id !== "string")) {
    return null;
  }
  const sections = value.sections.map(parseSection);
  if (sections.some((section) => section === null)) return null;
  const overview: ProjectCheckerOverviewCell[] = [];
  for (const cell of value.overview) {
    if (!isRecord(cell)) return null;
    const group = requiredText(cell.group);
    const severity = integer(cell.severity);
    const checks = integer(cell.checks);
    const violations = integer(cell.violations);
    if (!group || severity === null || checks === null || violations === null) return null;
    overview.push({
      group,
      group_label: anyText(cell.group_label) ?? group,
      severity,
      severity_label: anyText(cell.severity_label) ?? String(severity),
      checks,
      violations,
    });
  }
  return Object.freeze({
    contract: PROJECT_CHECKER_API_VERSION,
    run_id: runId,
    generated_at: generatedAt,
    report_file_name: fileName,
    overwrite_existing: overwrite,
    tenant_id: tenant,
    projects: Object.freeze([...(value.projects as string[])]),
    options: Object.freeze({
      groups,
      group_by_options: groupBy,
      priority_only: priority,
      errors_only: errors,
    }),
    overview: Object.freeze(overview),
    sections: Object.freeze(sections as ProjectCheckerSection[]),
    totals,
    digest,
    ...(value.summary === undefined ? {} : { summary: anyText(value.summary) ?? "" }),
    ...(value.actor_user_id === undefined ? {} : { actor_user_id: anyText(value.actor_user_id) ?? "" }),
    ...(value.report_html_path === undefined
      ? {}
      : { report_html_path: requiredText(value.report_html_path) ?? "" }),
    ...(value.stored === undefined ? {} : { stored: flag(value.stored) ?? false }),
  });
}

function parseRunSummary(value: unknown): ProjectCheckerRunSummary | null {
  if (!isRecord(value)) return null;
  const runId = requiredText(value.run_id);
  const requestedAt = requiredText(value.requested_at);
  const digest = requiredText(value.digest);
  const totals = parseTotals(value.totals);
  const options = value.options;
  if (!runId || !requestedAt || !digest || totals === null || !isRecord(options)) return null;
  const groupBy = flag(options.group_by_options);
  const priority = flag(options.priority_only);
  const errors = flag(options.errors_only);
  const overwrite = flag(options.overwrite_existing);
  if (groupBy === null || priority === null || errors === null || overwrite === null) return null;
  if (!Array.isArray(value.groups) || value.groups.some((group) => typeof group !== "string")) {
    return null;
  }
  const projects = Array.isArray(value.projects) ? value.projects : [];
  if (projects.some((project) => typeof project !== "string")) return null;
  return Object.freeze({
    run_id: runId,
    actor_user_id: anyText(value.actor_user_id) ?? "",
    requested_at: requestedAt,
    contract: anyText(value.contract) ?? PROJECT_CHECKER_API_VERSION,
    groups: Object.freeze([...(value.groups as string[])]),
    options: Object.freeze({
      group_by_options: groupBy,
      priority_only: priority,
      errors_only: errors,
      overwrite_existing: overwrite,
    }),
    report_file_name: anyText(value.report_file_name) ?? "ProjectCheckReport.html",
    projects: Object.freeze([...(projects as string[])]),
    totals,
    digest,
  });
}

function parseRunList(value: unknown): ProjectCheckerRunList | null {
  if (!isRecord(value) || value.contract !== PROJECT_CHECKER_API_VERSION) return null;
  if (!Array.isArray(value.runs)) return null;
  const limit = integer(value.limit);
  const projectId = anyText(value.project_id) ?? "";
  if (limit === null) return null;
  const runs = value.runs.map(parseRunSummary);
  if (runs.some((run) => run === null)) return null;
  return Object.freeze({
    contract: PROJECT_CHECKER_API_VERSION,
    project_id: projectId,
    runs: Object.freeze(runs as ProjectCheckerRunSummary[]),
    limit,
    limit_max: integer(value.limit_max) ?? PROJECT_CHECKER_LIST_LIMIT_MAX,
  });
}

function parseCatalogue(value: unknown): ProjectCheckerCatalogue | null {
  if (!isRecord(value) || value.contract !== PROJECT_CHECKER_API_VERSION) return null;
  if (!Array.isArray(value.groups) || !Array.isArray(value.severities) || !Array.isArray(value.checks)) {
    return null;
  }
  const groups: { group: string; label: string; checks: number }[] = [];
  for (const entry of value.groups) {
    if (!isRecord(entry)) return null;
    const group = requiredText(entry.group);
    const count = integer(entry.checks);
    if (!group || count === null) return null;
    groups.push({ group, label: anyText(entry.label) ?? group, checks: count });
  }
  const severities: { severity: number; label: string }[] = [];
  for (const entry of value.severities) {
    if (!isRecord(entry)) return null;
    const severity = integer(entry.severity);
    if (severity === null) return null;
    severities.push({ severity, label: anyText(entry.label) ?? String(severity) });
  }
  const checks: ProjectCheckerCatalogEntry[] = [];
  for (const entry of value.checks) {
    if (!isRecord(entry)) return null;
    const checkId = requiredText(entry.check_id);
    const severity = integer(entry.severity);
    if (!checkId || severity === null) return null;
    if (!Array.isArray(entry.requires) || entry.requires.some((table) => typeof table !== "string")) {
      return null;
    }
    checks.push({
      check_id: checkId,
      group: anyText(entry.group) ?? "",
      group_label: anyText(entry.group_label) ?? "",
      severity,
      severity_label: anyText(entry.severity_label) ?? String(severity),
      title: anyText(entry.title) ?? "",
      basis: anyText(entry.basis) ?? "",
      sql: anyText(entry.sql) ?? "",
      requires: Object.freeze([...(entry.requires as string[])]),
    });
  }
  const decisions: ProjectCheckerOpenDecision[] = [];
  if (Array.isArray(value.open_decisions)) {
    for (const entry of value.open_decisions) {
      if (!isRecord(entry)) return null;
      const topic = requiredText(entry.topic);
      if (!topic) return null;
      decisions.push({
        topic,
        clause: anyText(entry.clause) ?? "",
        implemented_today: anyText(entry.implemented_today) ?? "",
        option_a_implement: anyText(entry.option_a_implement) ?? "",
        option_a_cost: anyText(entry.option_a_cost) ?? "",
        option_b_diverge: anyText(entry.option_b_diverge) ?? "",
        option_b_consequence: anyText(entry.option_b_consequence) ?? "",
      });
    }
  }
  const threshold = integer(value.priority_threshold) ?? 3;
  return Object.freeze({
    contract: PROJECT_CHECKER_API_VERSION,
    groups: Object.freeze(groups),
    severities: Object.freeze(severities),
    priority_threshold: threshold,
    checks: Object.freeze(checks),
    report_file_default: anyText(value.report_file_default) ?? "ProjectCheckReport.html",
    open_decisions: Object.freeze(decisions),
  });
}

function parseRow(value: unknown): ProjectCheckerRow | null {
  if (!isRecord(value) || value.contract !== PROJECT_CHECKER_API_VERSION) return null;
  const tenant = requiredText(value.tenant_id);
  const projectId = requiredText(value.project_id);
  const recorded = integer(value.runs_recorded);
  const defaults = value.defaults;
  if (!tenant || !projectId || recorded === null || !isRecord(defaults)) return null;
  const groups = groupList(defaults.groups);
  const groupBy = flag(defaults.group_by_options);
  const priority = flag(defaults.priority_only);
  const errors = flag(defaults.errors_only);
  const overwrite = flag(defaults.overwrite_existing);
  if (groups === null || groupBy === null || priority === null || errors === null || overwrite === null) {
    return null;
  }
  if (!Array.isArray(value.available_projects)) return null;
  const projects: ProjectCheckerProject[] = [];
  for (const entry of value.available_projects) {
    if (!isRecord(entry)) return null;
    const id = requiredText(entry.project_id);
    if (!id) return null;
    projects.push({ project_id: id, name: anyText(entry.name) ?? id });
  }
  if (value.last_run !== null && !isRecord(value.last_run)) return null;
  const lastRun = value.last_run === null ? null : parseRunSummary(value.last_run);
  if (value.last_run !== null && lastRun === null) return null;
  return Object.freeze({
    contract: PROJECT_CHECKER_API_VERSION,
    tenant_id: tenant,
    project_id: projectId,
    available_projects: Object.freeze(projects),
    defaults: Object.freeze({
      groups,
      group_by_options: groupBy,
      priority_only: priority,
      errors_only: errors,
      overwrite_existing: overwrite,
    }),
    last_run: lastRun,
    runs_recorded: recorded,
  });
}

/** Clamp to the router's own bound: `?limit=` answers 400 outside 1…200, so never send that. */
export function projectCheckerListLimit(limit: number | undefined): number {
  if (typeof limit !== "number" || !Number.isInteger(limit) || limit < 1) {
    return PROJECT_CHECKER_LIST_LIMIT_DEFAULT;
  }
  return Math.min(limit, PROJECT_CHECKER_LIST_LIMIT_MAX);
}

/**
 * The body for `/run`. Help index 453 makes "Select at least one project from the list of
 * available projects" the first rule of the dialog, so an empty selection never reaches the wire:
 * it falls back to the project whose page the dialog was opened from.
 */
export function projectCheckerRequestBody(
  row: ProjectCheckerRow,
  selection: {
    readonly project_ids?: readonly string[];
    readonly groups?: readonly ProjectCheckerGroup[];
    readonly group_by_options?: boolean;
    readonly priority_only?: boolean;
    readonly errors_only?: boolean;
    readonly overwrite_existing?: boolean;
  } = {}
): ProjectCheckerRequest | null {
  const wanted = selection.project_ids?.length ? selection.project_ids : [row.project_id];
  const known = new Set(row.available_projects.map((project) => project.project_id));
  if (wanted.some((id) => !known.has(id))) return null;
  const groups = selection.groups ?? row.defaults.groups;
  if (!groups.length) return null;
  return Object.freeze({
    project_ids: Object.freeze([...new Set(wanted)]),
    groups: Object.freeze([...groups]),
    group_by_options: selection.group_by_options ?? row.defaults.group_by_options,
    priority_only: selection.priority_only ?? row.defaults.priority_only,
    errors_only: selection.errors_only ?? row.defaults.errors_only,
    overwrite_existing: selection.overwrite_existing ?? row.defaults.overwrite_existing,
  });
}

export async function loadProjectCheckerRow(
  transport: ApiTransport,
  context: ProjectContext
): Promise<ApiResult<ProjectCheckerRow>> {
  return load(await transport.get<unknown>(projectCheckerPath(context), context), parseRow);
}

export async function loadProjectCheckerCatalogue(
  transport: ApiTransport,
  context: ProjectContext
): Promise<ApiResult<ProjectCheckerCatalogue>> {
  return load(
    await transport.get<unknown>(projectCheckerPath(context, "catalogue"), context),
    parseCatalogue
  );
}

export async function runProjectChecker(
  transport: ApiTransport,
  context: ProjectContext,
  body: ProjectCheckerRequest
): Promise<ApiResult<ProjectCheckerReport>> {
  return load(
    await transport.post<ProjectCheckerRequest, unknown>(
      projectCheckerPath(context, "run"),
      body,
      context
    ),
    parseReport
  );
}

export async function listProjectCheckerRuns(
  transport: ApiTransport,
  context: ProjectContext,
  limit?: number
): Promise<ApiResult<ProjectCheckerRunList>> {
  const clamped = projectCheckerListLimit(limit);
  return load(
    await transport.get<unknown>(`${projectCheckerPath(context, "runs")}?limit=${clamped}`, context),
    parseRunList
  );
}

export async function openProjectCheckerRun(
  transport: ApiTransport,
  context: ProjectContext,
  runId: string
): Promise<ApiResult<ProjectCheckerReport>> {
  if (!runId) return fail<ProjectCheckerReport>("PROJECT_CHECKER_RUN_ID_REQUIRED", { run_id: runId });
  return load(
    await transport.get<unknown>(
      projectCheckerPath(context, `runs/${encodeURIComponent(runId)}`),
      context
    ),
    parseReport
  );
}

/** Checks that ran clean, ran dirty, or never ran; the window labels each differently. */
export function projectCheckerFindingsOf(report: ProjectCheckerReport): number {
  return report.sections.reduce(
    (total, section) =>
      total + section.checks.reduce((sum, check) => sum + check.findings.length, 0),
    0
  );
}
