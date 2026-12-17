/**
 * The Project Checker window (Help v26 Ch.11, printed "Page 29 of 31" to "Page 31 of 31").
 *
 * Nothing here decides what a violation *is*. The window reads `cubi-project-checker.v1`
 * (`project-checker-api.ts`) over the routes the engine's own suites drive
 * (`tests/test_project_checker_routes.py`, `tests/test_project_checker_production_composition.py`)
 * and renders the answer: the projects the tenant may check, the options Help lists, the
 * overview grid, the per-check statements, and the register's stored runs. A check the server
 * reported as not run is labelled as not run here; it is never shaded green.
 *
 * Help basis (Oracle Primavera Cloud Portal Help v26, G57535-02 Ch.11, pages.txt indices
 * 452-454, committed lines 24463-24580):
 *   - step 2: "Select at least one project from the list of available projects and click Add
 *     to list" — the two-pane picker below.
 *   - step 3 (Options area): Business Rule Checks / Foreign Key Checks / Unique Key Constraints.
 *   - step 4 (Report area): Group By Options, Overwrite Existing, Run Priority Checks Only,
 *     Report Errors Only. "Save Report To" has no counterpart in this deployment: the document is
 *     served from the register, so the field is shown as what it is (an open decision), not as a
 *     control that does nothing.
 *   - step 5: "Click Run Report."
 *   - "Viewing the project checker report": overview grid by group and severity, a link to the
 *     entire report, and the SQL used for each check.
 *   - Access: "If P6 Professional is using SQLite, any user can access the Project Checker."
 *     The router is the authority, and this window carries no write gate on purpose: POST /run
 *     changes no project row, so every reader who can open the project may run it, and the route
 *     answers 403 for anyone who cannot.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  listProjectCheckerRuns,
  loadProjectCheckerCatalogue,
  loadProjectCheckerRow,
  openProjectCheckerRun,
  projectCheckerRequestBody,
  projectCheckerReportPath,
  runProjectChecker,
} from "./project-checker-api.js";
import type {
  ProjectCheckerCatalogue,
  ProjectCheckerGroup,
  ProjectCheckerReport,
  ProjectCheckerRow,
  ProjectCheckerRunSummary,
  ProjectCheckerStatus,
} from "./project-checker-api.js";

export { PROJECT_CHECKER_API_VERSION, projectCheckerPath } from "./project-checker-api.js";

export type ProjectCheckerTab = "options" | "report" | "runs";

export type ProjectCheckerPageOptions = {
  transport: ApiTransport;
  /** The project whose page opened the window; it seeds the picker, it does not limit it. */
  context: ProjectContext;
  locale: string;
  /** A reader may still run: Help's SQLite sentence says any user can. This only hides the button. */
};

type State = {
  row: ProjectCheckerRow | null;
  catalogue: ProjectCheckerCatalogue | null;
  runs: readonly ProjectCheckerRunSummary[];
  selected: Set<string>;
  groups: Set<ProjectCheckerGroup>;
  groupByOptions: boolean;
  overwriteExisting: boolean;
  priorityOnly: boolean;
  errorsOnly: boolean;
  tab: ProjectCheckerTab;
  report: ProjectCheckerReport | null;
  busy: boolean;
  errorCode: string | null;
};

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** Help's own words for the three groups, in the Options area order. */
const GROUP_LABEL_KEYS: Record<ProjectCheckerGroup, { en: string; fa: string }> = {
  business_rule: { en: "Business Rule Checks", fa: "بررسی قواعد تجاری" },
  foreign_key: { en: "Foreign Key Checks", fa: "بررسی کلیدهای خارجی" },
  unique_key: { en: "Unique Key Checks", fa: "بررسی کلیدهای یکتا" },
};

/** The four severities the overview grid crosses against (Help index 454). */
const SEVERITY_LABEL_KEYS: Record<number, { en: string; fa: string }> = {
  1: { en: "Important", fa: "مهم" },
  2: { en: "Significant", fa: "قابل‌توجه" },
  3: { en: "Moderate", fa: "متوسط" },
  4: { en: "Low", fa: "پایین" },
};

/**
 * A check whose tables are absent is a statement about the database, so it reads differently
 * from a clean check. Help lists no status vocabulary here; the wire has four, all four are shown.
 */
export function projectCheckerStatusLabel(status: ProjectCheckerStatus, locale: string): string {
  const keys: Record<ProjectCheckerStatus, { en: string; fa: string }> = {
    ran: { en: "Ran", fa: "اجرا شد" },
    skipped_priority: { en: "Not run (priority)", fa: "اجرا نشد (اولویت)" },
    skipped_group: { en: "Not run (group)", fa: "اجرا نشد (گروه)" },
    table_absent: { en: "Not run (table absent)", fa: "اجرا نشد (جدول موجود نیست)" },
  };
  const entry = keys[status] ?? keys.ran;
  return translateWorkspaceUiText(locale as never, entry.en, entry.fa);
}

export function projectCheckerGroupLabel(group: string, locale: string): string {
  const entry = GROUP_LABEL_KEYS[group as ProjectCheckerGroup];
  if (!entry) return group;
  return translateWorkspaceUiText(locale as never, entry.en, entry.fa);
}

export function projectCheckerSeverityLabel(severity: number, locale: string): string {
  const entry = SEVERITY_LABEL_KEYS[severity];
  if (!entry) return String(severity);
  return translateWorkspaceUiText(locale as never, entry.en, entry.fa);
}

/**
 * The picker's two panes. Available projects come from the row; the selection keeps the order the
 * row listed them in so a re-run posts an identical body (the digest is order-sensitive through
 * `projects`, and Help's register is a register of results, not of click order).
 */
export function projectCheckerSelection(
  row: ProjectCheckerRow,
  selected: ReadonlySet<string>
): readonly { project_id: string; name: string; selected: boolean }[] {
  return row.available_projects.map((project) => ({
    project_id: project.project_id,
    name: project.name,
    selected: selected.has(project.project_id),
  }));
}

function overviewRows(report: ProjectCheckerReport): string {
  if (!report.overview.length) return "";
  const cells = report.overview
    .map(
      (cell) => `<td class="cp-pc-cell" data-pc-group="${esc(cell.group)}" data-pc-severity="${cell.severity}">` +
        `<a href="${esc(report.report_html_path ?? "")}#group-${esc(cell.group)}-severity-${cell.severity}">` +
        `${cell.violations}</a><span>${cell.checks} ${esc(projectCheckerUi("checks"))}</span></td>`
    )
    .join("");
  return (
    `<table class="cp-pc-overview" data-pc-role="overview"><thead><tr>` +
    `<th>${esc(projectCheckerUi("group"))}</th>` +
    `<th>${esc(projectCheckerUi("important"))}</th>` +
    `<th>${esc(projectCheckerUi("significant"))}</th>` +
    `<th>${esc(projectCheckerUi("moderate"))}</th>` +
    `<th>${esc(projectCheckerUi("low"))}</th>` +
    `</tr></thead><tbody><tr><th>${esc(projectCheckerUi("violations"))}</th>${cells}</tr></tbody></table>`
  );
}

/** Labels live in one table, so the window cannot invent a word the server did not answer. */
let pageLocale = "en";

function projectCheckerUi(key: string): string {
  const table: Record<string, { en: string; fa: string }> = {
    group: { en: "Group", fa: "گروه" },
    checks: { en: "checks", fa: "بررسی" },
    violations: { en: "Violations", fa: "تخلف‌ها" },
    important: { en: "Important", fa: "مهم" },
    significant: { en: "Significant", fa: "قابل‌توجه" },
    moderate: { en: "Moderate", fa: "متوسط" },
    low: { en: "Low", fa: "پایین" },
    options: { en: "Options", fa: "گزینه‌ها" },
    report: { en: "Report", fa: "گزارش" },
    runs: { en: "Saved runs", fa: "گزارش‌های ذخیره‌شده" },
    projects: { en: "Available projects", fa: "پروژه‌های موجود" },
    selected: { en: "Selected", fa: "انتخاب‌شده" },
    addToList: { en: "Add to list", fa: "افزودن به فهرست" },
    runReport: { en: "Run Report", fa: "اجرای گزارش" },
    viewReport: { en: "View the entire report", fa: "نمایش کامل گزارش" },
    openDecisions: { en: "Open decisions", fa: "تصمیم‌های باز" },
    noSelection: { en: "Select at least one project", fa: "کمتر از یک پروژه انتخاب نشده است" },
    busy: { en: "Running…", fa: "در حال اجرا…" },
    notRun: { en: "not run", fa: "اجرا نشده" },
    clean: { en: "No violations found.", fa: "تخلفی یافت نشد." },
    file: { en: "Report file", fa: "پروندهٔ گزارش" },
    saveNote: {
      en: "Save Report To is an open decision: this deployment serves the document from the register instead of writing to a folder.",
      fa: "«محل ذخیرهٔ گزارش» یک تصمیم باز است: این استقرار سند را از رجیستر سرو می‌کند، نه از یک پوشه.",
    },
    ran: { en: "Ran", fa: "اجرا شد" },
    skipped: { en: "Not run", fa: "اجرا نشده" },
  };
  const entry = table[key];
  if (!entry) return key;
  return translateWorkspaceUiText(pageLocale as never, entry.en, entry.fa);
}

function checkBlock(report: ProjectCheckerReport, check: ProjectCheckerReport["sections"][number]["checks"][number]): string {
  const status = projectCheckerStatusLabel(check.status, pageLocale);
  const findings = check.findings.length
    ? `<ul class="cp-pc-findings">${check.findings
        .map(
          (finding) =>
            `<li><strong>${esc(finding.subject)}</strong> — ${esc(finding.detail)}` +
            `${finding.activity_id ? ` <span class="cp-pc-activity">(${esc(finding.activity_id)})</span>` : ""}</li>`
        )
        .join("")}</ul>`
    : check.status === "ran"
      ? `<p class="cp-pc-clean">${esc(projectCheckerUi("clean"))}</p>`
      : "";
  return (
    `<details class="cp-pc-check" open data-pc-check="${esc(check.check_id)}" data-pc-status="${esc(check.status)}">` +
    `<summary><span class="cp-pc-number">${check.number === null ? esc(check.check_id) : `#${check.number}`}</span>` +
    `<strong>${esc(check.check_id)}</strong> ${esc(check.title)} ` +
    `<em class="cp-pc-sev cp-pc-sev-${check.severity}">${esc(check.severity_label)}</em>` +
    `<span class="cp-pc-status">${esc(status)} · ${check.violation_count}</span></summary>` +
    `${check.basis ? `<p class="cp-pc-basis">${esc(check.basis)}</p>` : ""}` +
    findings +
    `<pre class="cp-pc-sql">${esc(check.sql)}</pre>` +
    `</details>`
  );
}

function reportBody(report: ProjectCheckerReport): string {
  const totals = report.totals;
  const sections = report.sections
    .map(
      (section) =>
        `<section class="cp-pc-section" id="group-${esc(section.group)}" data-pc-group="${esc(section.group)}">` +
        `<h4>${esc(projectCheckerGroupLabel(section.group, pageLocale))}</h4>` +
        section.checks.map((check) => checkBlock(report, check)).join("") +
        `</section>`
    )
    .join("");
  const path = report.report_html_path ?? "";
  return (
    `<div class="cp-pc-summary" data-pc-role="summary">` +
    `<p data-pc-role="summary-line">${esc(report.summary ?? "")}</p>` +
    `<p class="cp-pc-totals">` +
    `<span>${totals.checks_run}/${totals.checks_selected} ${esc(projectCheckerUi("ran"))}</span>` +
    `<span>${totals.checks_not_run} ${esc(projectCheckerUi("skipped"))}</span>` +
    `<span>${totals.violations} ${esc(projectCheckerUi("violations"))}</span>` +
    `<span>${totals.activities_scanned} ${esc(pageLocale === "fa" ? "فعالیت" : "activities")}</span>` +
    `</p>` +
    `<p class="cp-pc-file">${esc(projectCheckerUi("file"))}: <code>${esc(report.report_file_name)}</code>` +
    (path ? ` · <a href="${esc(path)}" target="_blank" rel="noopener">${esc(projectCheckerUi("viewReport"))}</a>` : "") +
    `</p>` +
    `<p class="cp-pc-hint" data-pc-role="save-note">${esc(projectCheckerUi("saveNote"))}</p>` +
    `</div>` +
    overviewRows(report) +
    sections
  );
}

function decisionBlock(catalogue: ProjectCheckerCatalogue | null): string {
  if (!catalogue || !catalogue.open_decisions.length) return "";
  const rows = catalogue.open_decisions
    .map(
      (decision) =>
        `<tr><th scope="row">${esc(decision.topic)}</th>` +
        `<td>${esc(decision.clause)}</td><td>${esc(decision.implemented_today)}</td>` +
        `<td>${esc(decision.option_a_implement)} <em>${esc(decision.option_a_cost)}</em></td>` +
        `<td>${esc(decision.option_b_diverge)} <em>${esc(decision.option_b_consequence)}</em></td></tr>`
    )
    .join("");
  return (
    `<details class="cp-pc-decisions" data-pc-role="decisions">` +
    `<summary>${esc(projectCheckerUi("openDecisions"))} (${catalogue.open_decisions.length})</summary>` +
    `<table class="cp-pc-decision-table"><thead><tr><th>Topic</th><th>Help clause</th>` +
    `<th>Implemented today</th><th>Option A — implement</th><th>Option B — diverge</th></tr></thead>` +
    `<tbody>${rows}</tbody></table></details>`
  );
}

function runsTable(
  runs: readonly ProjectCheckerRunSummary[],
  reportHref: (run: ProjectCheckerRunSummary) => string
): string {
  if (!runs.length) return `<p class="cp-pc-empty">—</p>`;
  const rows = runs
    .map(
      (run) =>
        `<tr data-pc-run-row="${esc(run.run_id)}">` +
        `<td><button type="button" data-pc-open="${esc(run.run_id)}">${esc(run.run_id)}</button></td>` +
        `<td>${esc(run.requested_at)}</td>` +
        `<td>${esc(run.projects.join(", ") || "—")}</td>` +
        `<td>${esc(run.groups.join(", "))}</td>` +
        `<td>${run.totals.violations}</td>` +
        `<td><code>${esc(run.digest.slice(0, 12))}</code></td>` +
        `<td><a href="${esc(reportHref(run))}" target="_blank" rel="noopener">${esc(run.report_file_name)}</a></td>` +
        `</tr>`
    )
    .join("");
  return (
    `<table class="cp-pc-runs" data-pc-role="runs"><thead><tr><th>Run</th><th>Requested</th><th>Projects</th>` +
    `<th>Groups</th><th>Violations</th><th>Digest</th><th>File</th></tr></thead><tbody>${rows}</tbody></table>`
  );
}

export function mountWorkspaceProjectCheckerPage(
  host: HTMLElement,
  options: ProjectCheckerPageOptions
): void {
  pageLocale = options.locale;
  const state: State = {
    row: null,
    catalogue: null,
    runs: [],
    selected: new Set([options.context.project_id]),
    groups: new Set<ProjectCheckerGroup>(["business_rule", "foreign_key", "unique_key"]),
    groupByOptions: true,
    overwriteExisting: true,
    priorityOnly: false,
    errorsOnly: false,
    tab: "options",
    report: null,
    busy: false,
    errorCode: null,
  };

  const t = (en: string, fa: string): string =>
    translateWorkspaceUiText(options.locale as never, en, fa);

  const optionBox = (key: keyof State, label: string, hint: string): string =>
    `<label class="cp-pc-option"><input type="checkbox" data-pc-option="${key}"` +
    `${state[key] === true ? " checked" : ""} /> ${esc(label)}` +
    `<span class="cp-pc-hint">${esc(hint)}</span></label>`;

  const render = (): void => {
    const row = state.row;
    const projects = row ? projectCheckerSelection(row, state.selected) : [];
    const tabs: ProjectCheckerTab[] = ["options", "report", "runs"];
    const tabsHtml = tabs
      .map(
        (tab) =>
          `<button type="button" role="tab" data-pc-tab="${tab}" aria-selected="${String(state.tab === tab)}">` +
          `${esc(projectCheckerUi(tab))}</button>`
      )
      .join("");
    // Help step 2 reads "select at least one project from the list of available projects and click
    // Add to list". One verb per row keeps the highlighted project something the window can name —
    // and something a test can click — rather than a selection it would have to guess.
    const picker = `
      <div class="cp-pc-picker" data-pc-role="picker">
        <fieldset data-pc-role="available"><legend>${esc(t("Available projects", "پروژه‌های موجود"))}</legend>
          <ul>
            ${projects
              .filter((project) => !project.selected)
              .map(
                (project) =>
                  `<li data-pc-available="${esc(project.project_id)}">${esc(project.name)} ` +
                  `<button type="button" data-pc-add="${esc(project.project_id)}">${esc(t("Add to list", "افزودن به فهرست"))}</button></li>`
              )
              .join("") || `<li class="cp-pc-empty">—</li>`}
          </ul>
        </fieldset>
        <fieldset data-pc-role="selected"><legend>${esc(t("Selected", "انتخاب‌شده"))}</legend>
          <ul>
            ${projects
              .filter((project) => project.selected)
              .map(
                (project) =>
                  `<li data-pc-selected="${esc(project.project_id)}">${esc(project.name)} ` +
                  `<button type="button" data-pc-remove="${esc(project.project_id)}">${esc(t("Remove from list", "حذف از فهرست"))}</button></li>`
              )
              .join("") || `<li class="cp-pc-empty">${esc(t("Select at least one project", "کمتر از یک پروژه انتخاب نشده است"))}</li>`}
          </ul>
        </fieldset>
      </div>`;
    let body = "";
    if (state.busy) {
      body = `<p class="cp-pc-busy" data-pc-role="busy">${esc(t("Running…", "در حال اجرا…"))}</p>`;
    } else if (state.errorCode) {
      body = `<p class="cp-pc-error" data-pc-role="error">${esc(state.errorCode)}</p>`;
    } else if (!row) {
      body = `<p class="cp-pc-empty" data-pc-role="loading">${esc(t("Loading…", "در حال بارگذاری…"))}</p>`;
    } else if (state.tab === "options") {
      body = `${picker}
        <fieldset class="cp-pc-area" data-pc-area="options"><legend>${esc(t("Options", "گزینه‌ها"))}</legend>
          ${(["business_rule", "foreign_key", "unique_key"] as ProjectCheckerGroup[])
            .map(
              (group) =>
                `<label class="cp-pc-option"><input type="checkbox" data-pc-group-option="${group}"` +
                `${state.groups.has(group) ? " checked" : ""} /> ${esc(projectCheckerGroupLabel(group, options.locale))}</label>`
            )
            .join("")}
        </fieldset>
        <fieldset class="cp-pc-area" data-pc-area="report"><legend>${esc(t("Report", "گزارش"))}</legend>
          ${optionBox("groupByOptions", t("Group By Options", "گروه‌بندی بر پایهٔ گزینه‌ها"), t("Expandable sections with numbered checks.", "بخش‌های بازشونده با بررسی‌های شماره‌دار."))}
          ${optionBox("overwriteExisting", t("Overwrite Existing", "بازنویسی نسخهٔ قبلی"), t("Cleared appends the date and time in reverse notation to the file name.", "با انتخاب نشدن، تاریخ و ساعت به‌صورت معکوس به نام پرونده افزوده می‌شود."))}
          ${optionBox("priorityOnly", t("Run Priority Checks Only", "فقط بررسی‌های اولویت‌دار"), t("Severity 3 and 4 checks are not run.", "بررسی‌های با شدت ۳ و ۴ اجرا نمی‌شوند."))}
          ${optionBox("errorsOnly", t("Report Errors Only", "فقط خطاها در گزارش"), t("Clean checks are left out of the report.", "بررسی‌های سالم در گزارش نمی‌آیند."))}
          <p class="cp-pc-hint" data-pc-role="save-note">${esc(t("Save Report To is an open decision: this deployment serves the document from the register instead of writing to a folder.", "«محل ذخیرهٔ گزارش» یک تصمیم باز است: این استقرار سند را از رجیستر سرو می‌کند، نه از یک پوشه."))}</p>
          <p class="cp-pc-buttons"><button type="button" data-pc-action="run"${state.groups.size && state.selected.size ? "" : " disabled"}>${esc(t("Run Report", "اجرای گزارش"))}</button></p>
        </fieldset>
        ${decisionBlock(state.catalogue)}`;
    } else if (state.tab === "report") {
      body = state.report
        ? reportBody(state.report)
        : `<p class="cp-pc-empty">${esc(t("Run a report to see it here.", "یک گزارش اجرا کنید تا اینجا دیده شود."))}</p>`;
    } else {
      body = runsTable(state.runs, (run) => projectCheckerReportPath(options.context, run.run_id));
    }

    const lastRun = row?.last_run ?? null;
    host.innerHTML = `
      <div class="cp-pc" dir="${options.locale === "fa" ? "rtl" : "ltr"}">
        <h3 id="cp-project-checker-heading">${esc(t("Project Checker", "بررسی پروژه"))}</h3>
        <p class="cp-pc-meta" data-pc-role="meta">
          <span data-pc-contract>${esc(row?.contract ?? "")}</span>
          <span>${esc(t("Checks", "بررسی‌ها"))}: ${state.catalogue?.checks.length ?? 0}</span>
          <span>${esc(t("Saved runs", "گزارش‌های ذخیره‌شده"))}: ${row?.runs_recorded ?? 0}</span>
          ${lastRun ? `<span>${esc(lastRun.requested_at)} · ${esc(lastRun.digest.slice(0, 12))}</span>` : ""}
        </p>
        <div role="tablist" class="cp-pc-tabs">${tabsHtml}</div>
        ${body}
      </div>`;
  };

  const settle = (result: ApiResult<unknown>): void => {
    state.busy = false;
    state.errorCode = result.ok ? null : (result.error?.code ?? "PROJECT_CHECKER_REFUSED");
    render();
  };

  async function loadAll(): Promise<void> {
    const [row, catalogue, runs] = await Promise.all([
      loadProjectCheckerRow(options.transport, options.context),
      loadProjectCheckerCatalogue(options.transport, options.context),
      listProjectCheckerRuns(options.transport, options.context),
    ]);
    if (row.ok) {
      state.row = row.data;
      state.groups = new Set(row.data.defaults.groups);
      state.groupByOptions = row.data.defaults.group_by_options;
      state.priorityOnly = row.data.defaults.priority_only;
      state.errorsOnly = row.data.defaults.errors_only;
      state.overwriteExisting = row.data.defaults.overwrite_existing;
      const known = new Set(row.data.available_projects.map((project) => project.project_id));
      state.selected = new Set([...state.selected].filter((id) => known.has(id)));
      if (!state.selected.size && known.has(options.context.project_id)) {
        state.selected.add(options.context.project_id);
      }
    }
    if (catalogue.ok) state.catalogue = catalogue.data;
    if (runs.ok) state.runs = runs.data.runs;
    state.busy = false;
    state.errorCode = row.ok ? null : (row as { error?: { code?: string } }).error?.code ?? "PROJECT_CHECKER_REFUSED";
    render();
  }

  async function run(): Promise<void> {
    const row = state.row;
    if (!row) return;
    const body = projectCheckerRequestBody(row, {
      project_ids: [...state.selected],
      groups: [...state.groups],
      group_by_options: state.groupByOptions,
      priority_only: state.priorityOnly,
      errors_only: state.errorsOnly,
      overwrite_existing: state.overwriteExisting,
    });
    if (!body) {
      state.errorCode = "PROJECT_CHECKER_NO_PROJECT";
      render();
      return;
    }
    state.busy = true;
    render();
    const result = await runProjectChecker(options.transport, options.context, body);
    if (result.ok) {
      state.report = result.data;
      state.tab = "report";
      const listed = await listProjectCheckerRuns(options.transport, options.context);
      if (listed.ok) state.runs = listed.data.runs;
    }
    settle(result);
  }

  async function openRun(runId: string): Promise<void> {
    state.busy = true;
    render();
    const result = await openProjectCheckerRun(options.transport, options.context, runId);
    if (result.ok) {
      state.report = result.data;
      state.tab = "report";
    }
    settle(result);
  }

  host.addEventListener("click", (event: Event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest("[data-pc-tab]") as HTMLElement | null;
    if (tab?.dataset?.pcTab) {
      state.tab = tab.dataset.pcTab as ProjectCheckerTab;
      render();
      return;
    }
    const add = (target.closest("[data-pc-add]") as HTMLElement | null)?.dataset?.pcAdd;
    if (add) {
      state.selected.add(add);
      render();
      return;
    }
    const remove = (target.closest("[data-pc-remove]") as HTMLElement | null)?.dataset?.pcRemove;
    if (remove) {
      state.selected.delete(remove);
      render();
      return;
    }
    if ((target.closest("[data-pc-action='run']") as HTMLElement | null)?.dataset?.pcAction === "run") {
      void run();
      return;
    }
    const open = (target.closest("[data-pc-open]") as HTMLElement | null)?.dataset?.pcOpen;
    if (open) void openRun(open);
  });

  host.addEventListener("change", (event: Event) => {
    const target = event.target as HTMLElement;
    const option = target.dataset?.pcOption as keyof State | undefined;
    if (option) {
      (state as unknown as Record<string, unknown>)[option] = !state[option];
      render();
      return;
    }
    const group = target.dataset?.pcGroupOption as ProjectCheckerGroup | undefined;
    if (group) {
      if (state.groups.has(group)) state.groups.delete(group);
      else state.groups.add(group);
      render();
    }
  });

  render();
  void loadAll();
}

/**
 * Open the same window as a modal. The frame carries the shared `.cp-modal-register` scope so a
 * `<dialog>` appended to `document.body` still reaches the register rules (the decision the owner
 * took for body-appended windows), and the window owns none of that styling.
 */
export function mountWorkspaceProjectCheckerDialog(
  options: ProjectCheckerPageOptions & { onClosed?: () => void }
): void {
  document
    .querySelectorAll<HTMLElement>("[data-project-checker-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-project-checker-dialog cp-modal-register";
  dialog.dataset.projectCheckerDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-project-checker-heading");
  const body = document.createElement("div");
  body.dataset.projectCheckerHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  const closeLabel = translateWorkspaceUiText(options.locale as never, "Close", "بستن");
  footer.innerHTML = `<button type="button" data-pc-action="close-dialog">${esc(closeLabel)}</button>`;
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
    if ((event.target as HTMLElement).closest("[data-pc-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  mountWorkspaceProjectCheckerPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
