/**
 * Typed client for Tools ▸ Job Services (`p6-job-services.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/job-services`, served by
 * `src/construction_pm/http/job_services_routes.py` over `src/construction_pm/job_services.py`.
 * The dictionary, the schedule arithmetic and the run bookkeeping live there; this file is the
 * browser's reading of those answers. A document the server did not send stops here as
 * `INVALID_JOB_SERVICES_RESPONSE` rather than painting as an empty row, and no date in this file is
 * computed: Job #, Last Run, Next Run, Last Run Status and Revision arrive from the register and are
 * displayed as they arrived.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.11 "Job Services (P6 Professional Only)", printed "Page 11 of 31": "Set up jobs in the Job
 *     Services dialog box by entering a job name, selecting a service type, and specifying when to run
 *     the job."
 *   - Ch.11 "Configure a job service", printed "Page 12 of 31", the procedure this client's shapes
 *     follow: "1. Choose Tools, Job Services. 2. Click Add. 3. In the Job Name field, type a brief job
 *     description. 4. In the Status field, select Enabled … 5. In the Service Type field, select Apply
 *     Actuals, Batch Reports, Export, Schedule, or Summarize. The date the service was last run appears
 *     (if applicable), as well as the date the next run is scheduled to occur. 6. Click the Job Details
 *     tab to schedule how often to run the job. The Application User Login Name field displays the user
 *     login name … The Last Run Status field shows a status message from the last job run. The message
 *     "OK" displays if the job ran without errors. In the Run Job field, choose when to run the job,
 *     such as every week/2weeks/month at a specific time, or immediately after a previous job has
 *     completed. You can mark the Log to File checkbox …" Step 7 then puts the project/EPS list,
 *     Assign, Remove, the Default Project checkbox, the new data date, the Batch Report field, Send
 *     Report To and Export To on the Job Options tab.
 *   - Ch.14 "Job Services dialog box (P6 Professional Only)", printed "Page 93 of 187": the six list
 *     columns (Job #, Job Name, Status, Service Type, Last Run, Next Run), the 100-character Job Name
 *     limit, the Enabled/Disabled reading of Status, and "You cannot change the job service type once a
 *     project/EPS node is assigned in the Job Options tab."
 *   - Ch.14, printed "Page 94 of 187", the two dialog buttons: "Add: Adds a new job service." and
 *     "Delete: Removes the selected job service."
 *   - Ch.12 "Administer Job Services option … Determines whether the profile will enable users to set up
 *     the Apply Actuals, Batch Reports, Export, Schedule, and Summarize services to run at specific time
 *     intervals using the Job Service" (PDF p.485, footer "Page 31 of 49") — the privilege named in every
 *     write refusal's detail, which the server sends as `privilege` and this client passes through.
 *
 * Four wire facts the window depends on, stated so the UI cannot drift:
 *
 * 1. A row is one document for both tabs. `add`, `edit` and `assign` each answer with the whole
 *    :type:`JobServiceRow`, and `type_locked` is the server's own reading of Ch.14's sentence — the
 *    client never re-derives it from the target list.
 * 2. `edit` and `assign` are revisioned. Both bodies carry `revision`, and a row that moved answers 409
 *    `JOB_SERVICE_STALE_REVISION` with the stored number in `details.reason`, so the window re-reads
 *    rather than resends.
 * 3. There is no Run Now surface. "Run Now" appears nowhere in the corpus, and Ch.11 gives the run to
 *    the server ("The Job Service Server component must be installed to use the Job Services feature"
 *    and "If a job does not run as scheduled, check with your system administrator"). `runDueJobServices`
 *    is the deployment's own tick, not a button, and its receipt names each refusal.
 * 4. A refused run is a recorded row, not an error. Ch.11 says the Last Run Status field "shows a status
 *    message from the last job run", so a job with no targets, no batch report, no export path, or no
 *    server component is stored with `last_run_status: "refused"` and the code in `last_run_detail`; a
 *    successful run is stored with `"OK"` (`LAST_RUN_OK`).
 */
import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";

export const JOB_SERVICES_API_VERSION = "p6-job-services.v1" as const;

export const JOB_SERVICES_NAMESPACE = "job-services" as const;

/** Ch.11 step 5 / Ch.14 "Service Type", in the order the reference product lists them. */
export type JobServiceType = "apply_actuals" | "batch_reports" | "export" | "schedule" | "summarize";

/** Ch.14 "Status: Choose Enabled … choose Disabled …". */
export type JobServiceStatus = "enabled" | "disabled";

/** Ch.11 step 6 "every week/2weeks/month … or immediately after a previous job has completed". */
export type JobRunMode = "every_week" | "every_two_weeks" | "every_month" | "after_previous_job";

/** Ch.14's list is of "projects/EPS nodes", so a target says which of the two it is. */
export type JobServiceTargetKind = "project" | "eps";

/** What the deployment's tick recorded for one job. */
export type JobServiceRunState = "ok" | "refused" | "failed";

export const JOB_SERVICE_TYPES: readonly JobServiceType[] = Object.freeze([
  "apply_actuals",
  "batch_reports",
  "export",
  "schedule",
  "summarize",
]);

/**
 * The five slugs in the words Ch.14 prints beside them: "Specifies the job type: Apply Actuals, Batch
 * Reports, Export, Schedule, or Summarize" (engineering-v26 pages.txt:32839-32840). A refusal from the
 * dispatcher names the slug it could not serve, and the panel has to say it back the way the reference
 * dialog spells it rather than showing an operator a snake_case identifier.
 */
export const JOB_SERVICE_TYPE_WORDS: Readonly<Record<string, string>> = Object.freeze({
  apply_actuals: "Apply Actuals",
  batch_reports: "Batch Reports",
  export: "Export",
  schedule: "Schedule",
  summarize: "Summarize",
});

export const JOB_SERVICE_STATUSES: readonly JobServiceStatus[] = Object.freeze([
  "enabled",
  "disabled",
]);

export const JOB_RUN_MODES: readonly JobRunMode[] = Object.freeze([
  "every_week",
  "every_two_weeks",
  "every_month",
  "after_previous_job",
]);

/** Ch.11 step 6's own success message, which the reference product prints in Last Run Status. */
export const JOB_SERVICE_LAST_RUN_OK = "OK";

/**
 * Every code this family can put on the wire, plus the boundary's own refusals the window has to
 * branch on. The ``INVALID_`` family is a prefix rule (each field validator raises its own), so the
 * shape is spelled rather than a code invented here.
 */
export type JobServiceErrorCode =
  // the model's field refusals
  | "INVALID_JOB_SERVICE_NUM"
  | "INVALID_JOB_SERVICE_TENANT"
  | "INVALID_JOB_SERVICE_TYPE"
  | "INVALID_JOB_SERVICE_STATUS"
  | "INVALID_JOB_SERVICE_RUN_MODE"
  | "INVALID_JOB_SERVICE_LOG_TO_FILE"
  | "INVALID_JOB_SERVICE_LOG_AS_HTML"
  | "INVALID_JOB_SERVICE_REVISION"
  | "INVALID_JOB_SERVICE_TARGETS"
  | "INVALID_JOB_SERVICE_TARGET_KIND"
  | "INVALID_JOB_SERVICE_TARGET_ID"
  | "INVALID_JOB_SERVICE_CADENCE_FIELDS"
  | "INVALID_JOB_SERVICE_DAY"
  | "INVALID_JOB_SERVICE_WEEKDAY"
  | "INVALID_JOB_SERVICE_RUN_TIME"
  | "INVALID_JOB_SERVICE_TIMEZONE"
  | "INVALID_JOB_SERVICE_DATA_DATE"
  | "INVALID_JOB_SERVICE_ANCHOR"
  // the dictionary's own refusals
  | "JOB_SERVICE_NAME_REQUIRED"
  | "JOB_SERVICE_NAME_TOO_LONG"
  | "JOB_SERVICE_NOT_FOUND"
  | "JOB_SERVICE_STALE_REVISION"
  | "JOB_SERVICE_TYPE_LOCKED"
  | "JOB_SERVICE_DEFAULT_PROJECT_UNLISTED"
  | "JOB_SERVICE_DEFAULT_PROJECT_NOT_APPLICABLE"
  | "JOB_SERVICE_BATCH_REPORT_NOT_APPLICABLE"
  | "JOB_SERVICE_DATA_DATE_NOT_APPLICABLE"
  | "JOB_SERVICE_EXPORT_TO_NOT_APPLICABLE"
  | "JOB_SERVICE_SEND_REPORT_NOT_APPLICABLE"
  | "JOB_SERVICE_LOG_PATH_REQUIRED"
  | "JOB_SERVICE_AFTER_JOB_REQUIRED"
  | "JOB_SERVICE_AFTER_JOB_SELF"
  | "JOB_SERVICE_WRITE_REFUSED"
  | "JOB_SERVICE_NO_CHANGES"
  | "JOB_SERVICE_CHANGES_REQUIRED"
  | "JOB_SERVICE_FIELD_UNKNOWN"
  | "JOB_SERVICE_BODY_INVALID"
  | "JOB_SERVICE_DISPATCHER_SHAPE"
  // the run's recorded reasons (Ch.11's Last Run Status column, not an HTTP refusal)
  | "JOB_SERVICE_NO_TARGETS"
  | "JOB_SERVICE_BATCH_REPORT_REQUIRED"
  | "JOB_SERVICE_EXPORT_TARGET_REQUIRED"
  | "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"
  // what the composed executor records when the engine, the principal or the log root is missing
  | "JOB_SERVICE_LEG_SESSION_REQUIRED"
  | "JOB_SERVICE_LEG_ROUTE_UNAVAILABLE"
  | "JOB_SERVICE_LOG_SINK_UNSET"
  | "JOB_SERVICE_LOG_PATH_ESCAPE"
  // the boundary's refusals, which the window labels rather than retries
  | "PRIVILEGE_DENIED"
  | "MODULE_ACCESS_DENIED"
  | "SESSION_REQUIRED"
  | "AUTHORIZATION_DENIED"
  | "CROSS_SCOPE_ACCESS"
  | "METHOD_NOT_ALLOWED"
  // this file's own readings
  | "INVALID_JOB_SERVICES_RESPONSE"
  | "JOB_SERVICES_PATCH_UNSUPPORTED"
  | "JOB_SERVICES_DELETE_UNSUPPORTED"
  | `INVALID_${string}`;

export type JobServiceTarget = Readonly<{ kind: JobServiceTargetKind; node_id: string }>;

/** One row of the dialog's list, with both tabs' fields. Keys mirror ``JobService.as_dict``. */
export type JobServiceRow = Readonly<{
  contract_version: string;
  job_num: number;
  job_name: string;
  service_type: JobServiceType;
  service_type_label: string;
  status: JobServiceStatus;
  application_user_login: string;
  run_job: JobRunMode;
  run_job_label: string;
  run_time: string;
  timezone: string;
  weekday: number | null;
  day_of_month: number | null;
  after_job_num: number | null;
  log_to_file: boolean;
  log_path: string;
  log_as_html: boolean;
  targets: readonly JobServiceTarget[];
  default_project_id: string;
  new_data_date: string;
  batch_report_id: string;
  send_report_to: string;
  export_to: string;
  last_run_at: string | null;
  next_run_at: string | null;
  last_run_status: string | null;
  last_run_detail: string;
  revision: number;
  created_at: string | null;
  updated_at: string | null;
  /** The server's reading of Ch.14's "cannot change the job service type once … assigned". */
  type_locked: boolean;
}>;

/** The pickers' contents, from `GET /catalogue`, so the window never carries its own vocabulary. */
export type JobServiceCatalogue = Readonly<{
  contract_version: string;
  service_types: readonly Readonly<{ value: JobServiceType; label: string }>[];
  statuses: readonly JobServiceStatus[];
  run_job_modes: readonly Readonly<{ value: JobRunMode; label: string }>[];
  job_name_max: number;
  privilege: string;
}>;

export type JobServiceList = Readonly<{
  contract_version: string;
  jobs: readonly JobServiceRow[];
  catalogue: JobServiceCatalogue;
}>;

/** `GET /<job>/history`: the two dates the dialog reports, plus what the last run said. */
export type JobServiceHistory = Readonly<{
  contract_version: string;
  job_num: number;
  last_run_at: string | null;
  last_run_status: string | null;
  last_run_detail: string;
  next_run_at: string | null;
  application_user_login: string;
  log_to_file: boolean;
  log_path: string;
  log_as_html: boolean;
}>;

/** One job's outcome inside the tick's receipt; mirrors ``JobServiceService.run_now``'s dict. */
export type JobServiceRunResult = Readonly<{
  contract_version: string;
  job_num: number;
  state: JobServiceRunState;
  detail: string;
  projects: readonly string[];
  record: JobServiceRow;
}>;

export type JobServiceRunDue = Readonly<{
  contract_version: string;
  checked: number;
  ran: number;
  refused: number;
  results: readonly JobServiceRunResult[];
}>;

export type JobServiceDeleteReceipt = Readonly<{
  contract_version: string;
  deleted: number;
}>;

/** One selectable row of the Job Options browse. */
export type JobServiceTargetOption = Readonly<{
  kind: JobServiceTargetKind;
  node_id: string;
  label: string;
}>;

export type JobServiceTargetList = Readonly<{
  targets: readonly JobServiceTargetOption[];
  /** Whether the browse could be read at all; a refusal never renders as an empty EPS. */
  readFailed: boolean;
  errorCode: JobServiceErrorCode | null;
}>;

/** The Add body, in Ch.11's own order (steps 3-6). */
export type JobServiceAddInput = Readonly<{
  job_name: string;
  service_type: JobServiceType;
  status?: JobServiceStatus;
  application_user_login?: string;
  run_job?: JobRunMode;
  run_time?: string;
  timezone_name?: string;
  weekday?: number | null;
  day_of_month?: number | null;
  after_job_num?: number | null;
  log_to_file?: boolean;
  log_path?: string;
  log_as_html?: boolean;
}>;

/**
 * The cells `edit` accepts, which is exactly the table `JobServiceService.edit` reads
 * (`src/construction_pm/job_services.py`, the ``fields`` mapping). A key outside it answers
 * `JOB_SERVICE_FIELD_UNKNOWN`, so the window cannot quietly invent an editable column.
 */
export const JOB_SERVICE_EDITABLE_FIELDS: readonly string[] = Object.freeze([
  "job_name",
  "status",
  "service_type",
  "application_user_login",
  "run_job",
  "run_time",
  "timezone",
  "timezone_name",
  "weekday",
  "day_of_month",
  "after_job_num",
  "log_to_file",
  "log_path",
  "log_as_html",
  "default_project_id",
  "new_data_date",
  "batch_report_id",
  "send_report_to",
  "export_to",
]);

/**
 * Which Job Options fields a Service Type shows, from Ch.14's "(For … only)" qualifiers, printed
 * "Page 93 of 187": New Data Date for Apply Actuals, Batch Report and Send Report To for Batch
 * Reports, Export To for Export. Default Project is the one field the corpus states twice and
 * differently — Ch.14 says "(For Schedule only)" while Ch.11 marks its checkbox inside the Apply
 * Actuals procedure — so this table takes the wider reading the server enforces, and the dialog says
 * so rather than hiding the other project type's checkbox.
 */
export const JOB_SERVICE_OPTION_FIELDS: Readonly<Record<string, readonly JobServiceType[]>> =
  Object.freeze({
    new_data_date: Object.freeze(["apply_actuals"] as const),
    batch_report_id: Object.freeze(["batch_reports"] as const),
    send_report_to: Object.freeze(["batch_reports"] as const),
    export_to: Object.freeze(["export"] as const),
    default_project_id: Object.freeze(["apply_actuals", "schedule"] as const),
  });

/** The four list columns plus the two dates Ch.14 prints, in the dialog's order. */
export const JOB_SERVICE_COLUMNS: readonly Readonly<{ field: string; label: string }>[] =
  Object.freeze([
    Object.freeze({ field: "job_num", label: "Job #" }),
    Object.freeze({ field: "job_name", label: "Job Name" }),
    Object.freeze({ field: "status", label: "Status" }),
    Object.freeze({ field: "service_type", label: "Service Type" }),
    Object.freeze({ field: "last_run_at", label: "Last Run" }),
    Object.freeze({ field: "next_run_at", label: "Next Run" }),
  ]);

export function jobServicesPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/${JOB_SERVICES_NAMESPACE}`;
  return tail.length > 0 ? `${base}/${tail}` : base;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fail<T>(code: JobServiceErrorCode, detail?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.job_services.${code.toLowerCase()}`,
      available_actions: [],
      ...(detail === undefined ? {} : { details: detail }),
    },
  };
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function stringOrEmpty(value: unknown): string | null {
  if (value === null || value === undefined) return "";
  return typeof value === "string" ? value : String(value);
}

function nullableText(value: unknown): string | null {
  if (value === null || value === undefined) return null;
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return null;
}

function integer(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value)
    ? Math.trunc(value)
    : typeof value === "string" && /^\d+$/.test(value.trim())
      ? Number(value.trim())
      : null;
}

function integerOrNull(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  return integer(value);
}

function requiredInteger(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return Math.trunc(value);
  return null;
}

function boolean(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function jobServiceType(value: unknown): JobServiceType | null {
  return JOB_SERVICE_TYPES.some((type) => type === value) ? (value as JobServiceType) : null;
}

function jobServiceStatus(value: unknown): JobServiceStatus | null {
  return value === "enabled" || value === "disabled" ? value : null;
}

function jobRunMode(value: unknown): JobRunMode | null {
  return JOB_RUN_MODES.some((mode) => mode === value) ? (value as JobRunMode) : null;
}

function targetKind(value: unknown): JobServiceTargetKind | null {
  return value === "project" || value === "eps" ? value : null;
}

function jobServiceContract(value: unknown): string | null {
  // One contract version is a hard read: a document from another version has different columns, and
  // rendering it as if it matched is the drift this family's parity rows exist to catch.
  return text(value) === JOB_SERVICES_API_VERSION ? JOB_SERVICES_API_VERSION : null;
}

function parseTarget(value: unknown): JobServiceTarget | null {
  if (!isRecord(value)) return null;
  const kind = targetKind(value.kind);
  const nodeId = text(value.node_id);
  if (kind === null || nodeId === null) return null;
  return Object.freeze({ kind, node_id: nodeId });
}

/** The Job Options list as the row carries it. An absent cell is a malformed row, never an empty list:
 * the register answers `targets` on every row, including a job nothing is assigned to, and painting a
 * dropped cell as "no projects" would let the operator unlock Ch.14's Service Type by accident. */
function parseTargets(value: unknown): readonly JobServiceTarget[] | null {
  if (!Array.isArray(value)) return null;
  const out: JobServiceTarget[] = [];
  for (const entry of value) {
    const target = parseTarget(entry);
    if (target === null) return null;
    out.push(target);
  }
  return Object.freeze(out);
}

function parseRow(value: unknown): JobServiceRow | null {
  if (!isRecord(value)) return null;
  const contract = jobServiceContract(value.contract_version);
  const jobNum = requiredInteger(value.job_num);
  const jobName = text(value.job_name);
  const serviceType = jobServiceType(value.service_type);
  const serviceTypeLabel = text(value.service_type_label);
  const status = jobServiceStatus(value.status);
  const runJob = jobRunMode(value.run_job);
  const runJobLabel = text(value.run_job_label);
  const runTime = text(value.run_time);
  const timezoneName = text(value.timezone);
  const targets = parseTargets(value.targets);
  if (
    contract === null
    || jobNum === null
    || jobName === null
    || serviceType === null
    || serviceTypeLabel === null
    || status === null
    || runJob === null
    || runJobLabel === null
    || runTime === null
    || timezoneName === null
    || targets === null
  ) {
    return null;
  }
  const logToFile = boolean(value.log_to_file);
  const logAsHtml = boolean(value.log_as_html);
  const revision = requiredInteger(value.revision);
  const typeLocked = boolean(value.type_locked);
  if (logToFile === null || logAsHtml === null || revision === null || typeLocked === null) {
    return null;
  }
  return Object.freeze({
    contract_version: contract,
    job_num: jobNum,
    job_name: jobName,
    service_type: serviceType,
    service_type_label: serviceTypeLabel,
    status,
    application_user_login: stringOrEmpty(value.application_user_login) ?? "",
    run_job: runJob,
    run_job_label: runJobLabel,
    run_time: runTime,
    timezone: timezoneName,
    weekday: integerOrNull(value.weekday),
    day_of_month: integerOrNull(value.day_of_month),
    after_job_num: integerOrNull(value.after_job_num),
    log_to_file: logToFile,
    log_path: stringOrEmpty(value.log_path) ?? "",
    log_as_html: logAsHtml,
    targets,
    default_project_id: stringOrEmpty(value.default_project_id) ?? "",
    new_data_date: stringOrEmpty(value.new_data_date) ?? "",
    batch_report_id: stringOrEmpty(value.batch_report_id) ?? "",
    send_report_to: stringOrEmpty(value.send_report_to) ?? "",
    export_to: stringOrEmpty(value.export_to) ?? "",
    last_run_at: nullableText(value.last_run_at),
    next_run_at: nullableText(value.next_run_at),
    last_run_status: nullableText(value.last_run_status),
    last_run_detail: stringOrEmpty(value.last_run_detail) ?? "",
    revision,
    created_at: nullableText(value.created_at),
    updated_at: nullableText(value.updated_at),
    type_locked: typeLocked,
  });
}

function parseOptionList<T>(
  value: unknown,
  read: (entry: unknown) => T | null,
): readonly T[] | null {
  if (!Array.isArray(value)) return null;
  const out: T[] = [];
  for (const entry of value) {
    const parsed = read(entry);
    if (parsed === null) return null;
    out.push(parsed);
  }
  return Object.freeze(out);
}

function parseCatalogue(value: unknown): JobServiceCatalogue | null {
  if (!isRecord(value)) return null;
  const contract = jobServiceContract(value.contract_version);
  const privilege = text(value.privilege);
  const jobNameMax = requiredInteger(value.job_name_max);
  const statuses = parseOptionList(value.statuses, jobServiceStatus);
  if (contract === null || privilege === null || jobNameMax === null || statuses === null) {
    return null;
  }
  const serviceTypes = parseOptionList(value.service_types, (entry) => {
    if (!isRecord(entry)) return null;
    const typed = jobServiceType(entry.value);
    const label = text(entry.label);
    return typed === null || label === null ? null : Object.freeze({ value: typed, label });
  });
  const runJobModes = parseOptionList(value.run_job_modes, (entry) => {
    if (!isRecord(entry)) return null;
    const mode = jobRunMode(entry.value);
    const label = text(entry.label);
    return mode === null || label === null ? null : Object.freeze({ value: mode, label });
  });
  if (serviceTypes === null || runJobModes === null) return null;
  return Object.freeze({
    contract_version: contract,
    service_types: serviceTypes,
    statuses,
    run_job_modes: runJobModes,
    job_name_max: jobNameMax,
    privilege,
  });
}

function parseList(value: unknown): JobServiceList | null {
  if (!isRecord(value)) return null;
  const contract = jobServiceContract(value.contract_version);
  const catalogue = parseCatalogue(value.catalogue);
  const jobs = parseOptionList(value.jobs, parseRow);
  if (contract === null || catalogue === null || jobs === null) return null;
  return Object.freeze({ contract_version: contract, jobs, catalogue });
}

function parseHistory(value: unknown): JobServiceHistory | null {
  if (!isRecord(value)) return null;
  const contract = jobServiceContract(value.contract_version);
  const jobNum = requiredInteger(value.job_num);
  const logToFile = boolean(value.log_to_file);
  const logAsHtml = boolean(value.log_as_html);
  if (contract === null || jobNum === null || logToFile === null || logAsHtml === null) return null;
  return Object.freeze({
    contract_version: contract,
    job_num: jobNum,
    last_run_at: nullableText(value.last_run_at),
    last_run_status: nullableText(value.last_run_status),
    last_run_detail: stringOrEmpty(value.last_run_detail) ?? "",
    next_run_at: nullableText(value.next_run_at),
    application_user_login: stringOrEmpty(value.application_user_login) ?? "",
    log_to_file: logToFile,
    log_path: stringOrEmpty(value.log_path) ?? "",
    log_as_html: logAsHtml,
  });
}

function parseRunResult(value: unknown): JobServiceRunResult | null {
  if (!isRecord(value)) return null;
  const contract = jobServiceContract(value.contract_version);
  const jobNum = requiredInteger(value.job_num);
  const state = value.state === "ok" || value.state === "refused" || value.state === "failed"
    ? value.state
    : null;
  const record = parseRow(value.record);
  const projects = parseOptionList(value.projects, (entry) =>
    entry === null || entry === undefined ? null : String(entry));
  if (contract === null || jobNum === null || state === null || record === null || projects === null) {
    return null;
  }
  return Object.freeze({
    contract_version: contract,
    job_num: jobNum,
    state,
    detail: stringOrEmpty(value.detail) ?? "",
    projects,
    record,
  });
}

function parseRunDue(value: unknown): JobServiceRunDue | null {
  if (!isRecord(value)) return null;
  const contract = jobServiceContract(value.contract_version);
  const checked = requiredInteger(value.checked);
  const ran = requiredInteger(value.ran);
  const refused = requiredInteger(value.refused);
  const results = parseOptionList(value.results, parseRunResult);
  if (contract === null || checked === null || ran === null || refused === null || results === null) {
    return null;
  }
  // The receipt counts itself; a document whose own figures do not add up is a server bug, and a
  // window that printed it would be reporting runs nobody performed.
  if (results.length !== checked || ran + refused !== checked) return null;
  return Object.freeze({ contract_version: contract, checked, ran, refused, results });
}

function parseDeleteReceipt(value: unknown): JobServiceDeleteReceipt | null {
  if (!isRecord(value)) return null;
  const contract = jobServiceContract(value.contract_version);
  const deleted = requiredInteger(value.deleted);
  if (contract === null || deleted === null) return null;
  return Object.freeze({ contract_version: contract, deleted });
}

/** Every read and write lands here, so a document the server did not send stops now. */
function load<T>(result: ApiResult<unknown>, parse: (value: unknown) => T | null): ApiResult<T> {
  if (!result.ok) return { ok: false, error: result.error };
  const parsed = parse(result.data);
  return parsed === null ? fail<T>("INVALID_JOB_SERVICES_RESPONSE") : { ok: true, data: parsed };
}

// --------------------------------------------------------------------------- rules

/** Ch.14's sentence, said by the server's own field: "You cannot change the job service type once a
 * project/EPS node is assigned in the Job Options tab." */
export function jobServiceTypeIsLocked(row: JobServiceRow): boolean {
  return row.type_locked;
}

/** The Job Options fields a Service Type shows; Summarize has none of Ch.14's "For … only" fields. */
export function jobServiceVisibleOptionFields(
  serviceType: JobServiceType,
): readonly string[] {
  const out: string[] = [];
  for (const [field, types] of Object.entries(JOB_SERVICE_OPTION_FIELDS)) {
    if (types.some((type) => type === serviceType)) out.push(field);
  }
  return Object.freeze(out);
}

/** The cadence cells Ch.11 step 6 offers, as a function of the chosen Run Job mode. */
export function jobServiceCadenceFields(mode: JobRunMode): readonly string[] {
  if (mode === "after_previous_job") return Object.freeze(["after_job_num"]);
  if (mode === "every_month") return Object.freeze(["day_of_month", "run_time", "timezone"]);
  return Object.freeze(["weekday", "run_time", "timezone"]);
}

/**
 * The window's own check before it sends, in the order the dialog reaches the fields.
 *
 * These are the same rules ``JobService.validate`` enforces; the list exists so the panel can name the
 * missing cell before a round trip rather than after one, and the server's refusal is still what
 * decides. A date is never recomputed here, so no rule below invents a Next Run.
 */
export function jobServiceAddRefusals(
  draft: JobServiceAddInput,
  catalogue: JobServiceCatalogue | null,
): readonly JobServiceErrorCode[] {
  const out: JobServiceErrorCode[] = [];
  const name = draft.job_name.trim();
  if (name.length === 0) out.push("JOB_SERVICE_NAME_REQUIRED");
  const limit = catalogue?.job_name_max ?? 100;
  if (name.length > limit) out.push("JOB_SERVICE_NAME_TOO_LONG");
  if (draft.service_type === undefined || jobServiceType(draft.service_type) === null) {
    out.push("INVALID_JOB_SERVICE_TYPE");
  }
  const mode = draft.run_job ?? "every_week";
  if (jobRunMode(mode) === null) out.push("INVALID_JOB_SERVICE_RUN_MODE");
  else if (mode === "after_previous_job") {
    if (draft.after_job_num === null || draft.after_job_num === undefined) {
      out.push("JOB_SERVICE_AFTER_JOB_REQUIRED");
    }
  } else if (mode === "every_month") {
    const day = draft.day_of_month;
    if (day === null || day === undefined || day < 1 || day > 28) out.push("INVALID_JOB_SERVICE_DAY");
  } else {
    const weekday = draft.weekday;
    if (weekday === null || weekday === undefined || weekday < 0 || weekday > 6) {
      out.push("INVALID_JOB_SERVICE_WEEKDAY");
    }
  }
  if (draft.log_to_file === true && (draft.log_path ?? "").trim().length === 0) {
    out.push("JOB_SERVICE_LOG_PATH_REQUIRED");
  }
  return Object.freeze(out);
}

/** Ch.11's status message is the row's, not a word chosen here: "OK" or the recorded state. */
export function jobServiceLastRunIsSuccess(row: JobServiceRow): boolean {
  return row.last_run_status === JOB_SERVICE_LAST_RUN_OK;
}

/** The target list as the Assign body sends it: de-duplicated, and never an empty string. */
export function jobServiceTargetsBody(
  targets: ReadonlyArray<Readonly<{ kind: string; node_id: string }>>,
): readonly JobServiceTarget[] {
  const seen = new Set<string>();
  const out: JobServiceTarget[] = [];
  for (const target of targets) {
    const nodeId = target.node_id.trim();
    const key = `${target.kind}\u0000${nodeId}`;
    if (nodeId.length === 0 || seen.has(key)) continue;
    seen.add(key);
    out.push(Object.freeze({ kind: targetKind(target.kind) ?? "project", node_id: nodeId }));
  }
  return Object.freeze(out);
}

/**
 * The diff the Job Options tab sends: only what moved.
 *
 * The register answers `JOB_SERVICE_NO_CHANGES` for an assign that leaves the list as it found it, and
 * that refusal is worth avoiding in the client: it would bump nothing but still cost a round trip and a
 * stale-revision risk on a row the operator is editing beside.
 */
export function jobServiceAssignmentDiff(
  stored: readonly JobServiceTarget[],
  wanted: readonly JobServiceTarget[],
): Readonly<{ add: readonly JobServiceTarget[]; remove: readonly JobServiceTarget[] }> {
  const key = (target: JobServiceTarget): string => `${target.kind}\u0000${target.node_id}`;
  const storedKeys = new Set(stored.map(key));
  const wantedKeys = new Set(wanted.map(key));
  return Object.freeze({
    add: Object.freeze(wanted.filter((target) => !storedKeys.has(key(target)))),
    remove: Object.freeze(stored.filter((target) => !wantedKeys.has(key(target)))),
  });
}

// --------------------------------------------------------------------------- reads

/** Tools ▸ Job Services: the dialog's rows with the vocabulary its pickers are built from. */
export async function listJobServices(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<JobServiceList>> {
  return load(await transport.get<unknown>(jobServicesPath(context), context), parseList);
}

/** The five service types, the two statuses, the four Run Job modes, the name limit, the privilege. */
export async function readJobServiceCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<JobServiceCatalogue>> {
  return load(
    await transport.get<unknown>(jobServicesPath(context, "catalogue"), context),
    parseCatalogue,
  );
}

/** One row, both tabs' fields — the read behind an edit so the panel never paints a stale cell. */
export async function readJobService(
  transport: ApiTransport,
  context: ProjectContext,
  jobNum: number,
): Promise<ApiResult<JobServiceRow>> {
  if (!Number.isFinite(jobNum) || Math.trunc(jobNum) < 1) {
    return fail<JobServiceRow>("INVALID_JOB_SERVICE_NUM", { job_num: jobNum });
  }
  return load(
    await transport.get<unknown>(
      jobServicesPath(context, encodeURIComponent(String(Math.trunc(jobNum)))),
      context,
    ),
    parseRow,
  );
}

/** The Job Details tab's two dates and what the last run said. */
export async function readJobServiceHistory(
  transport: ApiTransport,
  context: ProjectContext,
  jobNum: number,
): Promise<ApiResult<JobServiceHistory>> {
  if (!Number.isFinite(jobNum) || Math.trunc(jobNum) < 1) {
    return fail<JobServiceHistory>("INVALID_JOB_SERVICE_NUM", { job_num: jobNum });
  }
  return load(
    await transport.get<unknown>(
      jobServicesPath(context, `${encodeURIComponent(String(Math.trunc(jobNum)))}/history`),
      context,
    ),
    parseHistory,
  );
}

/**
 * The list the Job Options browse offers.
 *
 * Ch.14 says "All projects in the EPS are listed, regardless of the current portfolio you have open"
 * (printed "Page 93 of 187"). CUBI's engineering deployment keeps no EPS tree — the node hierarchy
 * lives in the Enterprise knowledge store, and the service expands no node into its projects — so this
 * browse is the session's own accessible project register (`GET /api/projects`), and the panel says so
 * instead of presenting it as an EPS. A register read that fails is reported as a failure: an empty
 * list would otherwise look like a project-less tenant.
 */
export async function listJobServiceTargets(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<JobServiceTargetList> {
  const result = await transport.get<{ projects?: unknown }>("/api/projects", context);
  if (!result.ok) {
    return Object.freeze({
      targets: Object.freeze([]),
      readFailed: true,
      errorCode: result.error.code as JobServiceErrorCode,
    });
  }
  const projects = isRecord(result.data) ? result.data.projects : undefined;
  if (!Array.isArray(projects)) {
    return Object.freeze({
      targets: Object.freeze([]),
      readFailed: true,
      errorCode: "INVALID_JOB_SERVICES_RESPONSE",
    });
  }
  const out: JobServiceTargetOption[] = [];
  for (const entry of projects) {
    if (!isRecord(entry)) continue;
    const projectId = text(entry.project_id);
    if (projectId === null) continue;
    const label = text(entry.name) ?? projectId;
    out.push(Object.freeze({ kind: "project", node_id: projectId, label }));
  }
  return Object.freeze({ targets: Object.freeze(out), readFailed: false, errorCode: null });
}

// --------------------------------------------------------------------------- writes

/** "Add: Adds a new job service." — steps 2-6 of Ch.11's procedure on one row. */
export async function addJobService(
  transport: ApiTransport,
  context: ProjectContext,
  input: JobServiceAddInput,
): Promise<ApiResult<JobServiceRow>> {
  const body: Record<string, unknown> = {
    job_name: input.job_name,
    service_type: input.service_type,
  };
  for (const key of [
    "status",
    "application_user_login",
    "run_job",
    "run_time",
    "timezone_name",
    "weekday",
    "day_of_month",
    "after_job_num",
    "log_to_file",
    "log_path",
    "log_as_html",
  ] as const) {
    const value = input[key];
    if (value !== undefined) body[key] = value;
  }
  return load(
    await transport.post<Record<string, unknown>, unknown>(jobServicesPath(context), body, context),
    parseRow,
  );
}

/**
 * The edited cells of one row, against the revision the window read.
 *
 * A key outside :data:`JOB_SERVICE_EDITABLE_FIELDS` is dropped here rather than sent, because the
 * register answers the whole write with `JOB_SERVICE_FIELD_UNKNOWN`; losing one cell is recoverable and
 * refusing an operator's Save is not what the dialog's OK button promises.
 */
export function jobServiceChangesBody(
  changes: Readonly<Record<string, unknown>>,
): Readonly<Record<string, unknown>> {
  const out: Record<string, unknown> = {};
  for (const [field, value] of Object.entries(changes)) {
    if (!JOB_SERVICE_EDITABLE_FIELDS.some((known) => known === field)) continue;
    out[field] = typeof value === "string" ? value.trim() : value;
  }
  return Object.freeze(out);
}

export async function editJobService(
  transport: ApiTransport,
  context: ProjectContext,
  jobNum: number,
  changes: Readonly<Record<string, unknown>>,
  revision: number,
): Promise<ApiResult<JobServiceRow>> {
  if (!Number.isFinite(jobNum) || Math.trunc(jobNum) < 1) {
    return fail<JobServiceRow>("INVALID_JOB_SERVICE_NUM", { job_num: jobNum });
  }
  if (!Number.isFinite(revision) || Math.trunc(revision) < 1) {
    return fail<JobServiceRow>("INVALID_JOB_SERVICE_REVISION", { revision });
  }
  const body = jobServiceChangesBody(changes);
  if (Object.keys(body).length === 0) return fail<JobServiceRow>("JOB_SERVICE_NO_CHANGES");
  if (typeof transport.patch !== "function") {
    return fail<JobServiceRow>("JOB_SERVICES_PATCH_UNSUPPORTED");
  }
  return load(
    await transport.patch<Record<string, unknown>, unknown>(
      jobServicesPath(context, encodeURIComponent(String(Math.trunc(jobNum)))),
      { changes: body, revision: Math.trunc(revision) },
      context,
    ),
    parseRow,
  );
}

/** Assign/Remove on the Job Options tab, sent as the diff so an unchanged list never writes. */
export async function assignJobServiceTargets(
  transport: ApiTransport,
  context: ProjectContext,
  jobNum: number,
  stored: readonly JobServiceTarget[],
  wanted: readonly JobServiceTarget[],
  revision: number,
): Promise<ApiResult<JobServiceRow>> {
  if (!Number.isFinite(jobNum) || Math.trunc(jobNum) < 1) {
    return fail<JobServiceRow>("INVALID_JOB_SERVICE_NUM", { job_num: jobNum });
  }
  if (!Number.isFinite(revision) || Math.trunc(revision) < 1) {
    return fail<JobServiceRow>("INVALID_JOB_SERVICE_REVISION", { revision });
  }
  const diff = jobServiceAssignmentDiff(stored, wanted);
  if (diff.add.length === 0 && diff.remove.length === 0) {
    return fail<JobServiceRow>("JOB_SERVICE_NO_CHANGES");
  }
  return load(
    await transport.post<Record<string, unknown>, unknown>(
      jobServicesPath(context, `${encodeURIComponent(String(Math.trunc(jobNum)))}/assign`),
      {
        add: diff.add.map((target) => ({ kind: target.kind, node_id: target.node_id })),
        remove: diff.remove.map((target) => ({ kind: target.kind, node_id: target.node_id })),
        revision: Math.trunc(revision),
      },
      context,
    ),
    parseRow,
  );
}

/** "Delete: Removes the selected job service." — the dialog's second button. */
export async function deleteJobService(
  transport: ApiTransport,
  context: ProjectContext,
  jobNum: number,
  revision?: number,
): Promise<ApiResult<JobServiceDeleteReceipt>> {
  if (!Number.isFinite(jobNum) || Math.trunc(jobNum) < 1) {
    return fail<JobServiceDeleteReceipt>("INVALID_JOB_SERVICE_NUM", { job_num: jobNum });
  }
  if (typeof transport.delete !== "function") {
    return fail<JobServiceDeleteReceipt>("JOB_SERVICES_DELETE_UNSUPPORTED");
  }
  const body: Record<string, unknown> = {};
  if (revision !== undefined && Number.isFinite(revision)) body.revision = Math.trunc(revision);
  return load(
    await transport.delete<Record<string, unknown>, unknown>(
      jobServicesPath(context, encodeURIComponent(String(Math.trunc(jobNum)))),
      body,
      context,
    ),
    parseDeleteReceipt,
  );
}

/**
 * The deployment's own server tick.
 *
 * Ch.11 gives the schedule to the Job Service Server rather than to the dialog — "The Job Service
 * Server component must be installed to use the Job Services feature" (pages.txt:23560-23561) — and this
 * deployment installs no such daemon, so the register is ticked by this call instead. What a tick then
 * does depends on the row's type: Apply Actuals and Summarize are run by the project's own engine,
 * through the same `POST /p6/apply-actuals/run` and `POST /p6/summarize` the operator's dialog posts to,
 * and the other three record a refusal that names them because no engine is reachable for them here. A
 * tick with no authenticated session behind it is refused rather than run unowned, so what the Job
 * Details tab reports is the register's own answer, not the window's guess. The window offers no Run Now
 * button because the reference product does not have one either.
 */
export async function runDueJobServices(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<JobServiceRunDue>> {
  return load(
    await transport.post<Record<string, never>, unknown>(
      jobServicesPath(context, "run-due"),
      {},
      context,
    ),
    parseRunDue,
  );
}

/** The structured detail a boundary refusal carries (`details.privilege`, `details.reason`, …). */
export function jobServiceErrorDetails(error: ClientError): Record<string, unknown> {
  return isRecord(error.details) ? (error.details as Record<string, unknown>) : {};
}

/**
 * Why a run did nothing, in the operator's terms.
 *
 * The code is the register's own — this table only says what each one of Ch.11/Ch.14's sentences means
 * for the row, so the panel never reports a run that did not happen as a successful one.
 */
export function jobServiceRunRefusalMeaning(detail: string): string | null {
  if (detail === "JOB_SERVICE_NO_TARGETS") {
    return "No project or EPS node is assigned to this job (Ch.11 step 7).";
  }
  if (detail === "JOB_SERVICE_BATCH_REPORT_REQUIRED") {
    return "This Batch Reports job has no batch report selected (Ch.14, Batch Report).";
  }
  if (detail === "JOB_SERVICE_EXPORT_TARGET_REQUIRED") {
    return "This Export job has no Export To location (Ch.14, Export To).";
  }
  if (detail === "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED") {
    return "The Job Service Server component is not installed in this deployment (Ch.11 note).";
  }
  // What a composed deployment can record instead, now that the legs run through the project's own
  // routes: an engine that is not reachable, a tick nobody authenticated, a log with nowhere to go.
  if (detail === "JOB_SERVICE_LEG_SESSION_REQUIRED") {
    return "The tick that ran this job carried no authenticated session, so the service refused to run unowned (Ch.14, Application User Login Name).";
  }
  if (detail === "JOB_SERVICE_LEG_ROUTE_UNAVAILABLE") {
    return "The job was asked of a route family this deployment does not serve, so no engine accepted the work.";
  }
  if (detail === "JOB_SERVICE_LOG_SINK_UNSET") {
    return "The job ran, and Log to File had nowhere to write: this deployment set no job log root (Ch.11 Log to File).";
  }
  if (detail === "JOB_SERVICE_LOG_PATH_ESCAPE") {
    return "The row's Log File Name points outside the deployment's job log root, so the log was refused (Ch.11 Log to File).";
  }
  const engine = /^JOB_SERVICE_ENGINE_UNAVAILABLE(?::([a-z_]+))?$/.exec(detail);
  if (engine) {
    const words = JOB_SERVICE_TYPE_WORDS[engine[1] ?? ""] ?? engine[1] ?? "this service type";
    return `No engine is reachable for ${words} in this deployment, so the row records the refusal instead of a run (Ch.11 note).`;
  }
  return detail.length > 0 ? detail : null;
}
