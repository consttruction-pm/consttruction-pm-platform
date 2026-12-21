/**
 * The Job Services window (Help v26 Ch.11 "Automating processes with Job Services", Ch.14 "Job Services
 * dialog box", Ch.12 "Administer Job Services").
 *
 * Nothing here decides what a job service *is*. The window reads and writes `p6-job-services.v1`
 * (`job-services-api.ts`) over the same routes the engine's own composition test drives
 * (`tests/test_job_services_production_composition.py`), and paints the register's answer: the six columns
 * Ch.14 prints, the two tabs it names, and the refusal codes the boundary chose. A cell the server did not
 * answer is never shaded as saved here, and a run the register refused stays a recorded refusal.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.11 "Configure a job service (P6 Professional Only)", printed "Page 11 of 31" to "Page 12 of 31"
 *     (pages.txt:23576-23620): "Choose Tools, Job Services." then Add, Job Name, Status, Service Type, then
 *     "Click the Job Details tab to schedule how often to run the job" — Application User Login Name, Last
 *     Run Status, Run Job, Log to File — and step 7 reaches into Job Options for the project/EPS list,
 *     Remove, Default Project, the new data date, the batch report and Send Report To.
 *   - Ch.14 "Job Services dialog box (P6 Professional Only)", printed "Page 93 of 187" (pages.txt:32831-32845):
 *     the six list columns (Job #, Job Name, Status, Service Type, Last Run, Next Run), the 100-character
 *     Job Name, Enabled/Disabled, the five service types, the type-lock sentence, and the two buttons Add
 *     and Delete.
 *   - Ch.14 "Job Details tab - Job Services dialog box", printed "Page 92 of 187" (pages.txt:32792-32795)
 *     and "Job Options tab - Job Services dialog box", printed "Page 93 of 187" (pages.txt:32813-32827):
 *     the "(For Apply Actuals only)"-style qualifiers and the Assign/Remove pair.
 *   - Ch.12 "Administer Job Services option", PDF p.485 (pages.txt:26218): the access level Ch.11's note
 *     calls "the appropriate level of access". The server's own privilege string is the authority; the
 *     `canAdminister` flag only hides what the route would refuse.
 *
 * Two divergences are recorded rather than papered over:
 *   - Ch.14's page-box for the Job Options tab prints *Run Job* and *Log to file* (pages.txt:32803-32810),
 *     while Ch.11 step 6 sends the operator to the **Job Details** tab "to schedule how often to run the
 *     job" and names both fields there. The corpus contradicts itself; this window follows the procedure
 *     (Ch.11 step 6), because that is the text an operator follows, and the Ch.14 box is cited in the
 *     ledger row as the documented alternative.
 *   - Ch.11's note "The Job Service Server component must be installed to use the Job Services feature"
 *     (pages.txt:23560-23561) is not satisfiable in this deployment: no job service server daemon runs
 *     here. The register is ticked by `POST /p6/job-services/run-due`, and behind it the composed
 *     deployment runs the two services whose engines exist — Apply Actuals and Summarize go through the
 *     project's own routes as the caller of the tick — while Batch Reports, Export and Schedule record a
 *     refusal that names the type, because there is no reachable engine to run them (`src/construction_pm/
 *     http/job_service_legs.py`). The window paints Ch.14's Add/Delete and the register's dates and prints
 *     whatever Last Run Detail says, rather than offering a Run Now button Ch.14 does not print.
 *   - Ch.14's Job Options tab prints "Application User Login Name: Lists the login name for the user
 *     running the job" (pages.txt:32793). CUBI holds no credential for a stored login, so a scheduled run
 *     happens as the principal that ticked the register and the row's own login field stays the
 *     informational field the dialog shows; a tick with no principal behind it is refused. The divergence
 *     is carried in the parity register rather than resolved by minting an authority here.
 *   - Ch.14's Job Options tab lists "the projects/EPS nodes" of the whole enterprise breakdown structure.
 *     This deployment has no EPS tree (`eps_node` exists only in the knowledge corpus), so the browse reads
 *     the project register `GET /api/projects` and labels itself as doing that; a row the register lists as
 *     `kind: "eps"` still round-trips untouched.
 */
import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  JOB_RUN_MODES,
  JOB_SERVICE_COLUMNS,
  addJobService,
  assignJobServiceTargets,
  deleteJobService,
  editJobService,
  jobServiceAddRefusals,
  jobServiceCadenceFields,
  jobServiceChangesBody,
  jobServiceErrorDetails,
  jobServiceLastRunIsSuccess,
  jobServiceRunRefusalMeaning,
  jobServiceTargetsBody,
  jobServiceTypeIsLocked,
  jobServiceVisibleOptionFields,
  listJobServiceTargets,
  listJobServices,
  readJobService,
  readJobServiceHistory,
} from "./job-services-api.js";
import type {
  JobServiceAddInput,
  JobServiceCatalogue,
  JobServiceHistory,
  JobServiceRow,
  JobServiceTarget,
  JobServiceTargetOption,
  JobServiceType,
} from "./job-services-api.js";
import type { JobRunMode } from "./job-services-api.js";

export type JobServicesTab = "details" | "options";

/** The Persian reading of Ch.14's six column captions; English comes from `JOB_SERVICE_COLUMNS`. */
const COLUMN_LABELS_FA: Readonly<Record<string, string>> = Object.freeze({
  job_num: "شمارهٔ کار",
  job_name: "نام کار",
  status: "وضعیت",
  service_type: "نوع سرویس",
  last_run_at: "آخرین اجرا",
  next_run_at: "اجرای بعدی",
});

/** Ch.14's Job Options captions in the operator's language; the English side is the corpus's own wording. */
const OPTION_LABELS_FA: Readonly<Record<string, string>> = Object.freeze({
  after_job_num: "پس از کار شماره",
  batch_report_id: "گزارش دسته‌ای",
  day_of_month: "روز ماه (۱-۲۸)",
  default_project_id: "پروژهٔ پیش‌فرض",
  export_to: "صادرات به",
  log_as_html: "ثبت به‌صورت HTML",
  log_path: "مسیر فایل",
  new_data_date: "تاریخ دادهٔ جدید",
  run_job: "اجرای کار",
  run_time: "زمان اجرا",
  send_report_to: "ارسال گزارش به",
  timezone: "منطقهٔ زمانی",
  weekday: "روز هفته (۰-۶)",
});

export type JobServicesPageOptions = {
  transport: ApiTransport;
  /** The open project seeds the Add form's defaults; a job service itself spans many projects. */
  context: ProjectContext;
  locale: string;
  /** Ch.12 p.485 "Administer Job Services": a reader sees the register, never Add or Delete. */
  canAdminister: boolean;
  /** The register changed, so a workspace that shows schedules may want to re-read. */
  onChanged?: () => void;
};

/** The blank the window starts an Add from: Ch.11's steps 3-6 in the order it walks them. */
export type JobServicesDraft = {
  job_name: string;
  status: string;
  service_type: string;
  application_user_login: string;
  run_job: string;
  run_time: string;
  timezone: string;
  weekday: string;
  day_of_month: string;
  after_job_num: string;
  log_to_file: boolean;
  log_path: string;
  log_as_html: boolean;
  default_project_id: string;
  new_data_date: string;
  batch_report_id: string;
  send_report_to: string;
  export_to: string;
};

export const JOB_SERVICES_BLANK_DRAFT: JobServicesDraft = Object.freeze({
  after_job_num: "",
  application_user_login: "",
  batch_report_id: "",
  day_of_month: "",
  default_project_id: "",
  export_to: "",
  job_name: "",
  log_as_html: false,
  log_path: "",
  log_to_file: false,
  new_data_date: "",
  run_job: "every_week",
  run_time: "12:00",
  send_report_to: "",
  service_type: "",
  status: "enabled",
  timezone: "UTC",
  weekday: "0",
});

/**
 * Ch.14's six columns for one row, in `JOB_SERVICE_COLUMNS`' order. Each cell is what the row itself
 * answers: the type's label comes from the catalogue the list carried, and a date the register did not
 * compute prints as a dash rather than a date guessed here.
 */
export function jobServicesColumnCells(row: JobServiceRow): readonly string[] {
  return Object.freeze(
    JOB_SERVICE_COLUMNS.map((column) => {
      switch (column.field) {
        case "job_num":
          return String(row.job_num);
        case "job_name":
          return row.job_name;
        case "status":
          return row.status;
        case "service_type":
          return row.service_type_label;
        case "last_run_at":
          return row.last_run_at ?? "—";
        case "next_run_at":
          return row.next_run_at ?? "—";
        default:
          return "—";
      }
    }),
  );
}

/**
 * Ch.11 step 6's Job Details fields, in the order the procedure reads them. `last_run_status` is a
 * read-out (Ch.14: "Lists the results of the job"), which is why the list names it but the write body
 * cannot.
 */
export function jobServicesDetailsFields(): readonly string[] {
  return Object.freeze([
    "application_user_login",
    "last_run_status",
    "run_job",
    "weekday",
    "day_of_month",
    "after_job_num",
    "run_time",
    "timezone",
    "log_to_file",
    "log_path",
    "log_as_html",
  ]);
}

/**
 * The Job Options surface: Ch.14's list first ("Use the Job Options tab to list the projects/EPS nodes you
 * want to run the job service for"), then whichever "(For … only)" fields the row's Service Type prints.
 */
export function jobServicesOptionFields(serviceType: JobServiceType | ""): readonly string[] {
  const out: string[] = ["targets"];
  if (serviceType !== "") out.push(...jobServiceVisibleOptionFields(serviceType));
  return Object.freeze(out);
}

/** The cadence cells the Run Job choice opens, delegated so the window and the test read one table. */
export function jobServicesCadenceFields(mode: string): readonly string[] {
  const asMode = JOB_RUN_MODES.some((candidate) => candidate === mode) ? (mode as JobRunMode) : null;
  return asMode === null ? Object.freeze([]) : jobServiceCadenceFields(asMode);
}

/** The editable cells of a stored row, as the draft the tabs paint. */
export function jobServicesDraftFromRow(row: JobServiceRow): JobServicesDraft {
  return {
    after_job_num: row.after_job_num === null ? "" : String(row.after_job_num),
    application_user_login: row.application_user_login,
    batch_report_id: row.batch_report_id,
    day_of_month: row.day_of_month === null ? "" : String(row.day_of_month),
    default_project_id: row.default_project_id,
    export_to: row.export_to,
    job_name: row.job_name,
    log_as_html: row.log_as_html,
    log_path: row.log_path,
    log_to_file: row.log_to_file,
    new_data_date: row.new_data_date,
    run_job: row.run_job,
    run_time: row.run_time,
    send_report_to: row.send_report_to,
    service_type: row.service_type,
    status: row.status,
    timezone: row.timezone,
    weekday: row.weekday === null ? "" : String(row.weekday),
  };
}

/**
 * What the operator changed since the row was read, in the body `edit` accepts.
 *
 * A cell whose draft still holds the row's own value is left out: the register answers an empty change
 * table with `JOB_SERVICE_NO_CHANGES`, and sending a cell nobody touched would let a stale read rewrite a
 * value another window had already changed. `timezone` is the key both sides of this pair use; the
 * register's table accepts `timezone_name` too, and the client's own docstring says so.
 */
export function jobServicesChangesFromDraft(row: JobServiceRow, draft: JobServicesDraft): Record<string, unknown> {
  const candidate: Record<string, unknown> = {
    after_job_num: asNumberOrNull(draft.after_job_num),
    application_user_login: draft.application_user_login,
    batch_report_id: draft.batch_report_id,
    day_of_month: asNumberOrNull(draft.day_of_month),
    default_project_id: draft.default_project_id,
    export_to: draft.export_to,
    job_name: draft.job_name,
    log_as_html: draft.log_as_html,
    log_path: draft.log_path,
    log_to_file: draft.log_to_file,
    new_data_date: draft.new_data_date,
    run_job: draft.run_job,
    run_time: draft.run_time,
    send_report_to: draft.send_report_to,
    service_type: draft.service_type,
    status: draft.status,
    timezone: draft.timezone,
    weekday: asNumberOrNull(draft.weekday),
  };
  const stored: Record<string, unknown> = {
    after_job_num: row.after_job_num,
    application_user_login: row.application_user_login,
    batch_report_id: row.batch_report_id,
    day_of_month: row.day_of_month,
    default_project_id: row.default_project_id,
    export_to: row.export_to,
    job_name: row.job_name,
    log_as_html: row.log_as_html,
    log_path: row.log_path,
    log_to_file: row.log_to_file,
    new_data_date: row.new_data_date,
    run_job: row.run_job,
    run_time: row.run_time,
    send_report_to: row.send_report_to,
    service_type: row.service_type,
    status: row.status,
    timezone: row.timezone,
    weekday: row.weekday,
  };
  const changed: Record<string, unknown> = {};
  for (const [field, value] of Object.entries(candidate)) {
    const before = stored[field];
    const unchanged = typeof value === "string" && typeof before === "string"
      ? value.trim() === before.trim()
      : value === before;
    if (!unchanged) changed[field] = value;
  }
  return { ...jobServiceChangesBody(changed) };
}

/** The Add body from the draft, carrying only what Ch.11's steps actually name. */
export function jobServicesAddBody(draft: JobServicesDraft): JobServiceAddInput {
  const body: Record<string, unknown> = {
    after_job_num: asNumberOrNull(draft.after_job_num),
    application_user_login: draft.application_user_login,
    day_of_month: asNumberOrNull(draft.day_of_month),
    job_name: draft.job_name,
    log_as_html: draft.log_as_html,
    log_path: draft.log_path,
    log_to_file: draft.log_to_file,
    run_job: draft.run_job,
    run_time: draft.run_time,
    service_type: draft.service_type,
    status: draft.status,
    timezone_name: draft.timezone,
    weekday: asNumberOrNull(draft.weekday),
  };
  return body as unknown as JobServiceAddInput;
}

/**
 * The key one Job Options row is tracked by.
 *
 * A NUL separator cannot be used here: a browser replaces U+0000 in an attribute value with U+FFFD, so the
 * checkbox painted from a stored target would never match the set the assignment is built from. `kind` is
 * one of two literals and the node id is percent-encoded, so the pair stays unambiguous and the attribute
 * stays printable.
 */
export function jobServicesTargetKey(target: Readonly<{ kind: string; node_id: string }>): string {
  return `${target.kind}:${encodeURIComponent(target.node_id)}`;
}

/**
 * The assignment the Job Options tab would send: the stored list against the checkboxes the operator
 * left, de-duplicated and blank-free the way the wire wants it.
 */
export function jobServicesAssignmentWanted(
  stored: readonly JobServiceTarget[],
  browse: readonly JobServiceTargetOption[],
  picked: ReadonlySet<string>,
): readonly JobServiceTarget[] {
  const wanted: JobServiceTarget[] = [];
  const seen = new Set<string>();
  const push = (target: JobServiceTarget): void => {
    const key = jobServicesTargetKey(target);
    if (seen.has(key)) return;
    seen.add(key);
    wanted.push(target);
  };
  // A stored node the browse cannot show (another project's EPS node, say) is kept: the window has no
  // authority to un-assign a row it cannot name.
  const browsable = new Set(browse.map((option) => jobServicesTargetKey(option)));
  for (const target of stored) {
    if (!browsable.has(jobServicesTargetKey(target)) || picked.has(jobServicesTargetKey(target))) {
      push(target);
    }
  }
  for (const option of browse) {
    if (picked.has(jobServicesTargetKey(option))) push({ kind: option.kind, node_id: option.node_id });
  }
  return Object.freeze(jobServiceTargetsBody(wanted));
}

/** A refusal in the operator's own words: the code, then whatever the boundary itself named. */
export function jobServicesRefusalText(error: ClientError, say: (en: string, fa: string) => string): string {
  const details = jobServiceErrorDetails(error);
  const text = (key: string): string | null => {
    const value = details[key];
    return typeof value === "string" && value.length > 0 ? value : null;
  };
  const parts = [`${error.code}`];
  const privilege = text("privilege");
  if (privilege !== null) {
    parts.push(`${say("needs the access level", "نیازمند سطح دسترسی")} ${text("privilege_label") ?? privilege} (Ch.12 p.485)`);
  }
  const module = text("module");
  if (module !== null) parts.push(`${say("module", "ماژول")} ${text("module_label") ?? module}`);
  // `reason` is the server's own named detail: the cell it could not read, the value it rejected, or the
  // job number the row was missing under. It is copied, never translated into a word chosen here.
  const reason = text("reason");
  if (reason !== null) parts.push(`${say("detail", "جزئیات")} ${reason}`);
  return parts.join(" — ");
}

/**
 * Ch.11's Last Run Status read as a sentence.
 *
 * Only the four reasons the client explains get prose; anything else stays the register's own code,
 * because a run that was refused must not be reported in words the guide never printed.
 */
export function jobServicesRunExplanation(detail: string): string | null {
  const meaning = jobServiceRunRefusalMeaning(detail);
  return meaning === null || meaning === detail ? null : meaning;
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const asNumberOrNull = (value: string): number | null => {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? Math.trunc(parsed) : null;
};

/**
 * Mount the Job Services window into `host`: Ch.14's list, its two tabs over the selected row, and the two
 * buttons the box prints. Every read and write goes through `job-services-api.ts`.
 */
export function mountWorkspaceJobServicesPage(
  host: HTMLElement,
  options: JobServicesPageOptions,
): void {
  const { transport, context, canAdminister } = options;
  const locale = options.locale as never;
  const say = (english: string, persian: string): string => translateWorkspaceUiText(locale, english, persian);

  const state: {
    status: "loading" | "ready" | "error";
    rows: readonly JobServiceRow[];
    catalogue: JobServiceCatalogue | null;
    errorCode: string | null;
    active: number | null;
    adding: boolean;
    tab: JobServicesTab;
    draft: JobServicesDraft | null;
    history: JobServiceHistory | null;
    browse: readonly JobServiceTargetOption[];
    browseFailed: boolean;
    picked: Set<string>;
    busy: boolean;
    notice: { kind: "error" | "info"; message: string } | null;
  } = {
    active: null,
    adding: false,
    browse: [],
    browseFailed: false,
    busy: false,
    catalogue: null,
    draft: null,
    errorCode: null,
    history: null,
    notice: null,
    picked: new Set(),
    rows: [],
    status: "loading",
    tab: "details",
  };

  const activeRow = (): JobServiceRow | null =>
    state.rows.find((row) => row.job_num === state.active) ?? null;

  // -- reads --------------------------------------------------------------

  async function loadList(): Promise<void> {
    const result = await listJobServices(transport, context);
    if (!result.ok) {
      state.status = "error";
      state.errorCode = result.error.code;
      state.notice = { kind: "error", message: jobServicesRefusalText(result.error, say) };
      render();
      return;
    }
    state.status = "ready";
    state.errorCode = null;
    state.rows = result.data.jobs;
    state.catalogue = result.data.catalogue;
    if (!state.adding) {
      // Ch.14 opens on a selected row: the first job is active and its own cells are on the tabs, so the
      // window never paints a highlighted row beside an empty form. A draft in progress is left alone.
      if (state.active === null || !state.rows.some((row) => row.job_num === state.active)) {
        state.active = state.rows[0]?.job_num ?? null;
      }
      const current = activeRow();
      state.draft = current === null ? null : jobServicesDraftFromRow(current);
    }
    await afterActiveChanged();
  }

  async function afterActiveChanged(): Promise<void> {
    const row = activeRow();
    state.history = null;
    state.picked = new Set(
      row === null ? [] : row.targets.map((target) => jobServicesTargetKey(target)),
    );
    if (row !== null) {
      const [history, browse] = await Promise.all([
        readJobServiceHistory(transport, context, row.job_num),
        listJobServiceTargets(transport, context),
      ]);
      state.history = history.ok ? history.data : null;
      state.browse = browse.readFailed ? [] : browse.targets;
      state.browseFailed = browse.readFailed;
      if (browse.readFailed && browse.errorCode !== null) {
        // A register that could not be read is not an empty EPS: the browse stays empty and the panel says
        // which refusal arrived, so an operator cannot mistake a failed read for "nothing to assign".
        state.notice = {
          kind: "error",
          message: `${say("The project register could not be read.", "دفترچهٔ پروژه‌ها خوانده نشد.")}: ${browse.errorCode}`,
        };
      }
    }
    render();
  }

  function beginAdd(): void {
    state.adding = true;
    state.active = null;
    state.draft = { ...JOB_SERVICES_BLANK_DRAFT };
    state.tab = "details";
    state.notice = null;
    render();
  }

  function selectRow(jobNum: number): void {
    state.adding = false;
    state.active = jobNum;
    const row = state.rows.find((candidate) => candidate.job_num === jobNum) ?? null;
    state.draft = row === null ? null : jobServicesDraftFromRow(row);
    void afterActiveChanged();
  }

  // -- writes -------------------------------------------------------------

  async function save(): Promise<void> {
    const draft = state.draft;
    if (draft === null || state.busy) return;
    state.busy = true;
    state.notice = null;
    if (state.adding) {
      const refusals = jobServiceAddRefusals(jobServicesAddBody(draft), state.catalogue);
      if (refusals.length > 0) {
        state.busy = false;
        state.notice = { kind: "error", message: refusals.join(" · ") };
        render();
        return;
      }
      const created = await addJobService(transport, context, jobServicesAddBody(draft));
      state.busy = false;
      if (!created.ok) {
        state.notice = { kind: "error", message: jobServicesRefusalText(created.error, say) };
        await loadList();
        return;
      }
      state.adding = false;
      state.active = created.data.job_num;
      state.draft = jobServicesDraftFromRow(created.data);
      options.onChanged?.();
      await loadList();
      return;
    }
    const row = activeRow();
    if (row === null) {
      state.busy = false;
      render();
      return;
    }
    const changes = jobServicesChangesFromDraft(row, draft);
    const wanted = jobServicesAssignmentWanted(row.targets, state.browse, state.picked);
    const wrote: string[] = [];
    // The assign half must ride the revision the *edit* answered with, when there was one; posting it
    // against the revision the list read would trip the register's own stale check.
    let revision = row.revision;
    if (Object.keys(changes).length > 0) {
      const edited = await editJobService(transport, context, row.job_num, changes, row.revision);
      if (!edited.ok) {
        state.busy = false;
        state.notice = { kind: "error", message: jobServicesRefusalText(edited.error, say) };
        await loadList();
        return;
      }
      wrote.push(...Object.keys(changes));
      revision = edited.data.revision;
    }
    const assignment = await assignJobServiceTargets(
      transport,
      context,
      row.job_num,
      row.targets,
      wanted,
      revision,
    );
    state.busy = false;
    if (!assignment.ok && assignment.error.code !== "JOB_SERVICE_NO_CHANGES") {
      state.notice = { kind: "error", message: jobServicesRefusalText(assignment.error, say) };
      await loadList();
      return;
    }
    if (assignment.ok) wrote.push("targets");
    state.notice = {
      kind: "info",
      message: wrote.length === 0
        ? say("Nothing changed to save.", "چیزی برای ذخیره تغییر نکرد.")
        : `${say("Saved", "ذخیره شد")}: ${wrote.join(", ")}`,
    };
    options.onChanged?.();
    await loadList();
  }

  async function removeSelected(): Promise<void> {
    const row = activeRow();
    if (row === null || state.busy) return;
    state.busy = true;
    const result = await deleteJobService(transport, context, row.job_num, row.revision);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: jobServicesRefusalText(result.error, say) };
      render();
      return;
    }
    state.adding = false;
    state.active = null;
    state.draft = null;
    state.notice = { kind: "info", message: `${say("Deleted", "حذف شد")}: ${result.data.deleted}` };
    options.onChanged?.();
    await loadList();
  }

  // -- paint --------------------------------------------------------------

  function renderTabs(): string {
    const details = say("Job Details", "جزئیات کار");
    const jobOptions = say("Job Options", "گزینه‌های کار");
    return `<div class="cp-desktop-tabs" data-js-tabs>
      <button type="button" data-js-tab="details" data-active="${state.tab === "details"}">${esc(details)}</button>
      <button type="button" data-js-tab="options" data-active="${state.tab === "options"}">${esc(jobOptions)}</button>
    </div>`;
  }

  function renderDetails(draft: JobServicesDraft, row: JobServiceRow | null): string {
    const locked = row !== null && jobServiceTypeIsLocked(row);
    const cadence = jobServicesCadenceFields(draft.run_job);
    const lastRun = state.history?.last_run_status ?? row?.last_run_status ?? null;
    const weekdayOptions = [0, 1, 2, 3, 4, 5, 6]
      .map((day) => `<option value="${day}"${draft.weekday === String(day) ? " selected" : ""}>${day}</option>`)
      .join("");
    return `<div class="cp-admin-grid" data-js-details>
      ${textField(say("Job Name", "نام کار"), "job_name", draft.job_name, canAdminister, 100)}
      ${choiceField(say("Status", "وضعیت"), "status", draft.status,
        [["enabled", "Enabled"] as const, ["disabled", "Disabled"] as const], canAdminister)}
      ${choiceField(say("Service Type", "نوع سرویس"), "service_type", draft.service_type,
        (state.catalogue?.service_types ?? []).map((entry) => [entry.value, entry.label] as const),
        canAdminister && !locked)}
      ${locked ? `<p class="cp-register-notice" data-js-type-locked>${esc(
        say("Ch.14: the service type cannot change once a project/EPS node is assigned.",
          "چاپ ۹۳: پس از تخصیص یک پروژه/گره EPS نوع سرویس تغییر نمی‌کند."),
      )}</p>` : ""}
      <p data-js-login-label>${esc(say("Application User Login Name", "نام کاربری واردکننده"))}</p>
      <input type="text" data-js-field="application_user_login" value="${esc(draft.application_user_login)}"${canAdminister ? "" : " disabled"} />
      <p data-js-last-run-label="${row === null ? "" : jobServiceLastRunIsSuccess(row)}">${esc(
        say("Last Run Status", "آخرین وضعیت اجرا"),
      )}: ${esc(lastRun ?? "—")}</p>
      <p data-js-last-run-detail>${esc(jobServicesRunExplanation(row?.last_run_detail ?? "") ?? "")}</p>
      ${choiceField(say("Run Job", "اجرای کار"), "run_job", draft.run_job,
        (state.catalogue?.run_job_modes ?? []).map((entry) => [entry.value, entry.label] as const), canAdminister)}
      ${cadence.includes("weekday") ? `<label data-js-cadence-weekday>${esc(say("Weekday (0-6)", "روز هفته (۰-۶)"))}
        <select data-js-field="weekday"${canAdminister ? "" : " disabled"}>${weekdayOptions}</select></label>` : ""}
      ${cadence.includes("day_of_month") ? numberField(say("Day of Month (1-28)", "روز ماه (۱-۲۸)"), "day_of_month",
        draft.day_of_month, canAdminister) : ""}
      ${cadence.includes("after_job_num") ? numberField(say("After Job #", "پس از کار شماره"), "after_job_num",
        draft.after_job_num, canAdminister) : ""}
      ${cadence.includes("run_time") ? textField(say("Run Time", "زمان اجرا"), "run_time", draft.run_time, canAdminister, 5) : ""}
      ${cadence.includes("timezone") ? textField(say("Timezone", "منطقهٔ زمانی"), "timezone", draft.timezone, canAdminister, 64) : ""}
      <label data-js-log-toggle><input type="checkbox" data-js-flag="log_to_file"${draft.log_to_file ? " checked" : ""}${canAdminister ? "" : " disabled"} /> ${esc(
        say("Log to File", "ثبت در فایل"),
      )}</label>
      ${draft.log_to_file ? textField(say("Log Path", "مسیر فایل"), "log_path", draft.log_path, canAdminister, 260) : ""}
      ${draft.log_to_file ? `<label data-js-log-html><input type="checkbox" data-js-flag="log_as_html"${draft.log_as_html ? " checked" : ""}${canAdminister ? "" : " disabled"} /> ${esc(
        say("Log as HTML", "ثبت به‌صورت HTML"),
      )}</label>` : ""}
    </div>`;
  }

  function renderOptions(draft: JobServicesDraft, row: JobServiceRow | null): string {
    const fields = jobServicesOptionFields((draft.service_type === "" ? "" : draft.service_type) as JobServiceType | "");
    const browseRows = state.browse
      .map((option) => `<li data-js-target="${esc(jobServicesTargetKey(option))}" data-node-id="${esc(
        option.node_id,
      )}"><label><input type="checkbox" data-js-pick="${esc(jobServicesTargetKey(option))}"${
        state.picked.has(jobServicesTargetKey(option)) ? " checked" : ""
      }${canAdminister && row !== null ? "" : " disabled"} /> ${esc(option.label || option.node_id)}</label></li>`)
      .join("");
    const stored = (row?.targets ?? [])
      .map((target) => `<li data-js-stored="${esc(jobServicesTargetKey(target))}">${esc(target.node_id)}</li>`)
      .join("");
    const text = (label: string, field: keyof JobServicesDraft): string =>
      fields.includes(field)
        ? textField(say(label, OPTION_LABELS_FA[field] ?? label), field, draft[field] as string, canAdminister, 260)
        : "";
    return `<div class="cp-admin-grid" data-js-options>
      <p data-js-browse-caption>${esc(
        say("Ch.14 lists projects/EPS nodes of the enterprise breakdown. This deployment has no EPS tree, so the list is the project register.",
          "چاپ ۹۳ پروژه‌ها/گره‌های ساختار سازمانی را فهرست می‌کند. این استقرار درخت EPS ندارد، پس فهرست همان دفترچهٔ پروژه‌ها است."),
      )}</p>
      ${state.browseFailed ? `<p class="cp-register-notice" data-js-browse-failed>${esc(
        say("The list could not be read.", "فهرست خوانده نشد."),
      )}</p>` : ""}
      <p data-js-assign-caption>${esc(say("Assign / Remove (Ch.14)", "تخصیص / حذف (چاپ ۹۳)"))}</p>
      <ul data-js-target-list>${browseRows}</ul>
      <p data-js-stored-caption>${esc(say("Assigned to this job", "به این کار تخصیص یافته"))}</p>
      <ul data-js-stored-list>${stored}</ul>
      ${text("Default Project", "default_project_id")}
      ${text("New Data Date", "new_data_date")}
      ${text("Batch Report", "batch_report_id")}
      ${text("Send Report To", "send_report_to")}
      ${text("Export To", "export_to")}
    </div>`;
  }

  function textField(label: string, field: keyof JobServicesDraft, value: string, enabled: boolean, size: number): string {
    return `<label data-js-label="${esc(field)}">${esc(label)}
      <input type="text" size="${size}" data-js-field="${esc(field)}" value="${esc(value)}"${enabled ? "" : " disabled"} /></label>`;
  }

  function numberField(label: string, field: keyof JobServicesDraft, value: string, enabled: boolean): string {
    return `<label data-js-label="${esc(field)}">${esc(label)}
      <input type="number" data-js-field="${esc(field)}" value="${esc(value)}"${enabled ? "" : " disabled"} /></label>`;
  }

  function choiceField(
    label: string,
    field: keyof JobServicesDraft,
    value: string,
    entries: readonly (readonly [string, string])[],
    enabled: boolean,
  ): string {
    const options = entries
      .map(([candidate, candidateLabel]) => `<option value="${esc(candidate)}"${value === candidate ? " selected" : ""}>${esc(
        candidateLabel,
      )}</option>`)
      .join("");
    return `<label data-js-label="${esc(field)}">${esc(label)}
      <select data-js-field="${esc(field)}"${enabled ? "" : " disabled"}>${options}</select></label>`;
  }

  function renderList(): string {
    const head = `<tr>${JOB_SERVICE_COLUMNS.map((column) => `<th data-js-column="${esc(
      column.field,
    )}">${esc(say(column.label, COLUMN_LABELS_FA[column.field] ?? column.label))}</th>`)
      .join("")}</tr>`;
    if (state.status === "loading") {
      return `<div class="cp-calendar-empty" data-js-loading>${esc(say("Reading the register…", "خواندن دفترچه…"))}</div>`;
    }
    if (state.status === "error") {
      return `<div class="cp-calendar-empty" data-js-read-failed="${esc(state.errorCode ?? "")}">${esc(
        state.notice?.message ?? say("The register could not be read.", "دفترچه خوانده نشد."),
      )}</div>`;
    }
    if (state.rows.length === 0) {
      return `<div class="cp-calendar-empty" data-js-empty>${esc(
        say("No job services are defined. Ch.11 step 2: click Add.", "هیچ سرویس کاری تعریف نشده. گام ۲ چاپ ۱۱: Add."),
      )}</div>`;
    }
    const body = state.rows
      .map((row, index) => {
        const cells = jobServicesColumnCells(row);
        return `<tr data-js-row="${row.job_num}" data-active="${row.job_num === state.active}" data-index="${index}">
          ${cells.map((cell) => `<td>${esc(cell)}</td>`).join("")}
        </tr>`;
      })
      .join("");
    return `<table class="cp-admin-table" data-js-list><thead>${head}</thead><tbody>${body}</tbody></table>`;
  }

  function render(): void {
    const row = activeRow();
    const draft = state.draft;
    const body = draft === null
      ? `<div class="cp-calendar-empty" data-js-no-selection>${esc(
        say("Select a job service, or click Add.", "یک سرویس کار را انتخاب کنید یا Add را بزنید."),
      )}</div>`
      : (state.tab === "details" ? renderDetails(draft, row) : renderOptions(draft, row));
    const serverNote = `<p class="cp-register-notice" data-js-server-note>${esc(
      say("Ch.11: the Job Service Server component must be installed to run these jobs. This deployment stores the schedule and records a refusal when a job falls due.",
        "چاپ ۱۱: برای اجرای این کارها جزء Job Service Server باید نصب باشد. این استقرار زمان‌بندی را نگه می‌دارد و هنگام رسیدن زمان اجرا یک رد را ثبت می‌کند."),
    )}</p>`;
    host.innerHTML = `<div class="cp-desktop-toolbar" data-js-toolbar>
        <button type="button" data-js-action="add"${canAdminister ? "" : " disabled"}>${esc(say("Add", "افزودن"))}</button>
        <button type="button" data-js-action="delete"${canAdminister && row !== null ? "" : " disabled"}>${esc(
          say("Delete", "حذف"),
        )}</button>
        <button type="button" data-js-action="reload">${esc(say("Refresh", "نوسازی"))}</button>
        <button type="button" data-js-action="save"${canAdminister && draft !== null ? "" : " disabled"}>${esc(
          say("Save", "ذخیره"),
        )}</button>
      </div>
      ${renderList()}
      ${renderTabs()}
      <div class="cp-admin-body" data-js-body data-js-body-tab="${state.tab}" data-js-active="${state.active ?? ""}" data-adding="${state.adding}">${body}</div>
      ${serverNote}
      ${state.notice ? `<p class="cp-calendar-notice" data-js-notice data-state="${state.notice.kind}" role="status">${esc(
        state.notice.message,
      )}</p>` : ""}`;
  }

  // -- events -------------------------------------------------------------

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest<HTMLElement>("[data-js-tab]")?.dataset.jsTab as JobServicesTab | undefined;
    if (tab === "details" || tab === "options") {
      state.tab = tab;
      render();
      return;
    }
    const rowElement = target.closest<HTMLElement>("[data-js-row]");
    if (rowElement !== null && rowElement.dataset.jsRow !== undefined) {
      const jobNum = Number(rowElement.dataset.jsRow);
      if (Number.isFinite(jobNum)) selectRow(jobNum);
      return;
    }
    const action = target.closest<HTMLElement>("[data-js-action]")?.dataset.jsAction;
    if (action === "add") {
      beginAdd();
      return;
    }
    if (action === "delete") {
      void removeSelected();
      return;
    }
    if (action === "reload") {
      state.notice = null;
      void loadList();
      return;
    }
    if (action === "save") {
      void save();
    }
  });

  host.addEventListener("change", (event) => {
    const element = (event.target ?? host) as HTMLElement;
    const view = element as unknown as { checked?: boolean; value?: string };
    const checked = view.checked === true;
    const draft = state.draft;
    const field = element.dataset?.jsField;
    if (draft !== null && field !== undefined) {
      // A checkbox-shaped cell writes a boolean, everything else the text the operator left; a cell the
      // draft does not carry is ignored rather than bolted onto the body.
      const cells = draft as unknown as Record<string, string | boolean>;
      if (!(field in cells)) return;
      cells[field] = typeof cells[field] === "boolean" ? checked : (view.value ?? "");
      state.notice = null;
      render();
      return;
    }
    const flag = element.dataset?.jsFlag;
    if (draft !== null && flag !== undefined) {
      const cells = draft as unknown as Record<string, string | boolean>;
      if (flag in cells) {
        cells[flag] = checked;
        render();
      }
      return;
    }
    const pick = element.dataset?.jsPick;
    if (pick !== undefined) {
      if (checked) state.picked.add(pick);
      else state.picked.delete(pick);
      render();
    }
  });

  void loadList();
}

/**
 * Open the same window as a modal. The frame carries the shared `.cp-modal-register` scope so a `<dialog>`
 * appended to `document.body` reaches the rules that live outside `.cp-p6`; Ch.14 prints Add and Delete as
 * the window's own buttons, and Close is this frame's.
 */
export function mountWorkspaceJobServicesDialog(
  options: JobServicesPageOptions & { onClosed?: () => void },
): void {
  document
    .querySelectorAll<HTMLElement>("[data-job-services-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-job-services-dialog cp-modal-register";
  dialog.dataset.jobServicesDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-job-services-heading");
  const heading = document.createElement("h2");
  heading.id = "cp-job-services-heading";
  heading.dataset.jobServicesHeading = "";
  const body = document.createElement("div");
  body.dataset.jobServicesHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  const closeLabel = translateWorkspaceUiText(options.locale as never, "Close", "بستن");
  footer.innerHTML = `<button type="button" data-js-action="close-dialog">${esc(closeLabel)}</button>`;
  dialog.append(heading, body, footer);
  document.body.append(dialog);

  let closed = false;
  const finish = (): void => {
    if (closed) return;
    closed = true;
    dialog.remove();
    options.onClosed?.();
  };
  const close = (): void => {
    if (typeof dialog.close === "function" && dialog.open) {
      dialog.close();
      return;
    }
    finish();
  };
  dialog.addEventListener("click", (event) => {
    if ((event.target as HTMLElement).closest("[data-js-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", finish);
  mountWorkspaceJobServicesPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
