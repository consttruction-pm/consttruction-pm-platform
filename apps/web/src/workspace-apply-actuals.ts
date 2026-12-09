/**
 * The Apply Actuals window (Help v26 Ch.6 procedure, Ch.14 dialog box, p.489 privilege).
 *
 * Nothing in this file decides what applying actuals *is*. The window reads
 * `p6-apply-actuals.v1` (`apply-actuals-api.ts`) over the same routes the engine's own
 * composition test drives (`tests/test_apply_actuals_production_composition.py`), and renders
 * the answer: the periods the arrows offer, the plan the server promises, the receipt the
 * register banks. A row the server did not say it changed is never shaded as changed here.
 *
 * Help basis (Oracle Primavera Cloud Portal Help v26, G57535-02):
 *   - Ch.14 "Apply Actuals dialog box", printed "Page 12 of 187": *Apply actuals and costs up
 *     to* (the New Data Date) and *Use the following rules for recalculating progress*
 *     (Based on activity duration type / Always recalculate) — the two controls in the toolbar.
 *   - Ch.6 "Apply actuals", printed "Page 16 of 61" and "Page 17 of 61": the steps this window
 *     walks, and the arithmetic behind each plan row.
 *   - Ch.11 job services, printed "Page 14 of 31", and the data-date note printed "Page 7 of
 *     18": "Each open project's data date is used", and the dialog can change a project's data
 *     date before applying — which is why the grid lists projects and offers both modes.
 *   - Ch.12, p.489: Admin > Project "Apply Actuals option". The server's privilege box
 *     (`project.apply_actuals`) is the authority; `canRecord` only hides what would be refused.
 *
 * Scope note for this line: Engineering only. The Enterprise/PM Cloud side of Apply Actuals
 * (job-service scheduling across a server) is declared in the parity matrix, not implemented
 * here; one `POST /run` per project is as far as this deployment reaches.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import type { ProjectSummary } from "./session-api.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  applyActualsPath,
  applyActualsRequestBody,
  listApplyActualsRuns,
  loadApplyActualsCatalogue,
  loadApplyActualsRow,
  openApplyActualsRun,
  planApplyActuals,
  runApplyActuals,
} from "./apply-actuals-api.js";
import type {
  ApplyActualsCatalogue,
  ApplyActualsDataDateMode,
  ApplyActualsPlan,
  ApplyActualsReceipt,
  ApplyActualsRecalculateMode,
  ApplyActualsRow,
  ApplyActualsRunList,
  ApplyActualsRunSummary,
} from "./apply-actuals-api.js";

export { APPLY_ACTUALS_API_VERSION, applyActualsPath } from "./apply-actuals-api.js";

export type ApplyActualsTab = "projects" | "plan" | "runs";

/** The slot that holds one date for every project when the shared mode is chosen. */
export const APPLY_ACTUALS_SHARED_SLOT = "__shared__";

export type ApplyActualsPageOptions = {
  transport: ApiTransport;
  /** The project the workspace has open; it seeds the active row but is not the only target. */
  context: ProjectContext;
  /** Help Ch.6 applies actuals to open projects, so the grid is the session's own list. */
  projects: readonly ProjectSummary[];
  locale: string;
  /** Admin > Project p.489: a reader sees the plan and the register, never an Apply button. */
  canRecord: boolean;
  /** A successful run rewrites activity rows the workspace is showing. */
  onApplied?: () => void;
};

export type ApplyActualsRowState = Readonly<{
  project_id: string;
  name: string;
  row: ApplyActualsRow | null;
  errorCode: string | null;
}>;

/** The project rows in dialog order: the open project first, then the session list. */
export function applyActualsTargets(
  context: ProjectContext,
  projects: readonly ProjectSummary[],
): ProjectSummary[] {
  const seen = new Set<string>();
  const ordered: ProjectSummary[] = [];
  const push = (project: ProjectSummary): void => {
    if (seen.has(project.project_id)) return;
    seen.add(project.project_id);
    ordered.push(project);
  };
  const open = projects.find((project) => project.project_id === context.project_id);
  if (open) push(open);
  for (const project of projects) push(project);
  return ordered;
}

/**
 * Where the New Data Date arrow may land: strictly forward from the date the project is on
 * now, and only onto a period end the server itself offered (Help Ch.6 step 2 reads the
 * period table, it does not invent a date).
 */
export function stepNewDataDate(
  candidates: readonly string[],
  currentDataDate: string | null,
  from: string | null,
  direction: -1 | 1,
): string | null {
  const forward = candidates.filter(
    (candidate) => currentDataDate === null || candidate > currentDataDate,
  );
  if (forward.length === 0) return null;
  if (from === null) return direction > 0 ? forward[0] ?? null : forward[forward.length - 1] ?? null;
  const index = forward.indexOf(from);
  if (index === -1) {
    // The remembered date is no longer offered (a period was closed since); snap to the
    // nearest candidate rather than holding a date the arrows cannot justify.
    const next = forward.find((candidate) => candidate > from);
    return direction > 0 ? next ?? forward[forward.length - 1] ?? null : next === undefined
      ? forward[0] ?? null
      : forward[Math.max(0, forward.indexOf(next) - 1)] ?? null;
  }
  const moved = index + direction;
  if (moved < 0 || moved >= forward.length) return forward[index] ?? null;
  return forward[moved] ?? null;
}

/** The two dates one apply will move, so the confirmation can name them before it happens. */
export function applyActualsConfirmationLines(
  states: readonly ApplyActualsRowState[],
  selected: ReadonlySet<string>,
  dates: Readonly<Record<string, string | null>>,
): string[] {
  const lines: string[] = [];
  for (const state of states) {
    if (!selected.has(state.project_id)) continue;
    const date = dates[state.project_id] ?? null;
    if (date === null || state.row === null) continue;
    lines.push(
      `${state.project_id}: ${state.row.current_data_date ?? "unset"} -> ${date}`
      + ` (${state.row.period_count} periods, revision ${state.row.settings_revision})`,
    );
  }
  return lines;
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Mount the Apply Actuals window into `host`. The frame belongs to
 * :func:`mountWorkspaceApplyActualsDialog`; everything here is read, planned, applied and
 * listed through the API module.
 */
export function mountWorkspaceApplyActualsPage(
  host: HTMLElement,
  options: ApplyActualsPageOptions,
): void {
  const { transport, context, locale, canRecord } = options;
  const targets = applyActualsTargets(context, options.projects);
  const state: {
    status: "loading" | "ready" | "error";
    tab: ApplyActualsTab;
    busy: boolean;
    confirming: boolean;
    catalogue: ApplyActualsCatalogue | null;
    rows: ApplyActualsRowState[];
    selected: Set<string>;
    active: string;
    dates: Map<string, string | null>;
    mode: ApplyActualsRecalculateMode;
    dataDateMode: ApplyActualsDataDateMode;
    plan: ApplyActualsPlan | null;
    plannedFor: string;
    receipts: ApplyActualsReceipt[];
    refusals: { project_id: string; code: string; retryable: boolean }[];
    runs: ApplyActualsRunList | null;
    receipt: ApplyActualsReceipt | null;
    errorCode: string | null;
    notice: { kind: "ok" | "warn" | "error"; message: string } | null;
  } = {
    status: "loading",
    tab: "projects",
    busy: false,
    confirming: false,
    catalogue: null,
    rows: [],
    selected: new Set([context.project_id]),
    active: context.project_id,
    dates: new Map(),
    mode: "by_duration_type",
    dataDateMode: "per_project",
    plan: null,
    plannedFor: "",
    receipts: [],
    refusals: [],
    runs: null,
    receipt: null,
    errorCode: null,
    notice: null,
  };

  const say = (en: string, persian: string): string =>
    translateWorkspaceUiText(locale as never, en, persian);

  const rowFor = (projectId: string): ApplyActualsRow | null =>
    state.rows.find((entry) => entry.project_id === projectId)?.row ?? null;

  const activeRow = (): ApplyActualsRow | null => rowFor(state.active);

  /** The date a project will be applied to: the shared one, or its own stepper. */
  function dateFor(projectId: string): string | null {
    if (state.dataDateMode === "shared") return state.dates.get(APPLY_ACTUALS_SHARED_SLOT) ?? null;
    return state.dates.get(projectId) ?? null;
  }

  const SHARED = APPLY_ACTUALS_SHARED_SLOT;

  function candidatesFor(projectId: string): readonly string[] {
    return rowFor(projectId)?.period_candidates ?? [];
  }

  /** A date the project's own period table never offered is shown, but never quietly. */
  function dateIsOffered(projectId: string, value: string | null): boolean {
    if (value === null) return false;
    return candidatesFor(projectId).includes(value);
  }

  async function loadAll(): Promise<void> {
    state.status = "loading";
    state.errorCode = null;
    render();
    const catalogue = await loadApplyActualsCatalogue(transport, context);
    state.catalogue = catalogue.ok ? catalogue.data : null;
    const reads = await Promise.all(
      targets.map(async (project): Promise<ApplyActualsRowState> => {
        const projectContext: ProjectContext = {
          tenant_id: project.tenant_id,
          project_id: project.project_id,
          revision: project.revision,
        };
        const result = await loadApplyActualsRow(transport, projectContext, project.name);
        return rowState(project, result);
      }),
    );
    state.rows = reads;
    const failed = reads.filter((entry) => entry.row === null);
    if (reads.length > 0 && failed.length === reads.length) {
      state.status = "error";
      state.errorCode = failed[0]?.errorCode ?? "SESSION_REQUIRED";
      render();
      return;
    }
    // Seed each project's New Data Date with the first period end it actually offers.
    for (const entry of reads) {
      if (state.dates.has(entry.project_id)) continue;
      state.dates.set(entry.project_id, entry.row?.period_candidates[0] ?? null);
    }
    if (!state.dates.has(SHARED)) {
      state.dates.set(SHARED, rowFor(state.active)?.period_candidates[0] ?? null);
    }
    state.status = "ready";
    render();
  }

  function rowState(
    project: ProjectSummary,
    result: ApiResult<ApplyActualsRow>,
  ): ApplyActualsRowState {
    return result.ok
      ? Object.freeze({ project_id: project.project_id, name: project.name, row: result.data, errorCode: null })
      : Object.freeze({
        project_id: project.project_id,
        name: project.name,
        row: null,
        errorCode: result.error.code,
      });
  }

  async function readRuns(): Promise<void> {
    const projectContext = contextOf(state.active);
    if (projectContext === null) return;
    const runs = await listApplyActualsRuns(transport, projectContext);
    state.runs = runs.ok ? runs.data : null;
    if (!runs.ok) state.notice = { kind: "warn", message: `${say("Runs could not be read", "دفترچهٔ اجرا خوانده نشد")} (${runs.error.code})` };
    state.receipt = null;
  }

  function contextOf(projectId: string): ProjectContext | null {
    const project = targets.find((entry) => entry.project_id === projectId);
    if (!project) return null;
    return { tenant_id: project.tenant_id, project_id: project.project_id, revision: project.revision };
  }

  async function makePlan(): Promise<void> {
    const projectContext = contextOf(state.active);
    const row = activeRow();
    const date = dateFor(state.active);
    if (projectContext === null || row === null) return;
    if (date === null) {
      state.notice = { kind: "error", message: say("No new data date is offered for this project", "هیچ دادهٔ جدیدی برای این پروژه پیشنهاد نشده است") };
      render();
      return;
    }
    state.busy = true;
    state.confirming = false;
    render();
    const result = await planApplyActuals(
      transport,
      projectContext,
      applyActualsRequestBody(row, date, state.mode, state.dataDateMode),
    );
    state.busy = false;
    if (!result.ok) {
      state.plan = null;
      state.plannedFor = "";
      state.notice = {
        kind: "error",
        message: `${say("The plan was refused", "پیش‌نمایش رد شد")} (${result.error.code})`,
      };
      render();
      return;
    }
    state.plan = result.data;
    state.plannedFor = state.active;
    state.tab = "plan";
    state.notice = null;
    render();
  }

  /** Every selected project that the grid could read, in dialog order. */
  function applyTargets(): { project: ProjectSummary; context: ProjectContext; row: ApplyActualsRow; date: string }[] {
    const ready: { project: ProjectSummary; context: ProjectContext; row: ApplyActualsRow; date: string }[] = [];
    for (const entry of state.rows) {
      if (!state.selected.has(entry.project_id) || entry.row === null) continue;
      const project = targets.find((candidate) => candidate.project_id === entry.project_id);
      const projectContext = contextOf(entry.project_id);
      const date = dateFor(entry.project_id);
      if (!project || projectContext === null || date === null) continue;
      ready.push({ project, context: projectContext, row: entry.row, date });
    }
    return ready;
  }

  async function doApply(): Promise<void> {
    if (!canRecord || state.busy) return;
    if (!state.confirming) {
      // The dialog box has no silent write: the first click names what will move, the second
      // one lets it happen (Help Ch.6 steps 3-4 read back the data date before applying).
      const lines = applyActualsConfirmationLines(
        state.rows,
        state.selected,
        Object.fromEntries([...state.dates.entries()].map(([key, value]) => [key, value])),
      );
      if (lines.length === 0) {
        state.notice = { kind: "error", message: say("Nothing is selected with a new data date", "هیچ پروژه‌ای با دادهٔ جدید انتخاب نشده است") };
        render();
        return;
      }
      state.confirming = true;
      state.notice = null;
      render();
      return;
    }
    const queue = applyTargets();
    if (queue.length === 0) {
      state.confirming = false;
      render();
      return;
    }
    state.busy = true;
    state.confirming = false;
    render();
    const receipts: ApplyActualsReceipt[] = [];
    const refusals: { project_id: string; code: string; retryable: boolean }[] = [];
    for (const target of queue) {
      const result = await runApplyActuals(
        transport,
        target.context,
        applyActualsRequestBody(target.row, target.date, state.mode, state.dataDateMode),
      );
      if (result.ok) {
        receipts.push(result.data);
        // The run bumped this project's settings revision: re-read so a second apply from the
        // same dialog is not refused for a reason the user cannot see.
        const fresh = await loadApplyActualsRow(transport, target.context, target.project.name);
        state.rows = state.rows.map((entry) =>
          entry.project_id === target.project.project_id
            ? rowState(target.project, fresh)
            : entry,
        );
      } else {
        refusals.push({
          project_id: target.project.project_id,
          code: result.error.code,
          retryable: result.error.retryable,
        });
      }
    }
    state.busy = false;
    state.receipts = receipts;
    state.refusals = refusals;
    state.plan = null;
    state.plannedFor = "";
    const moved = receipts
      .map((receipt) => `${receipt.scope.project_id}: ${receipt.previous_data_date ?? "?"} -> ${receipt.new_data_date}`)
      .join(" · ");
    if (receipts.length > 0 && refusals.length === 0) {
      state.notice = { kind: "ok", message: `${say("Actuals applied", "عملکرد ثبت شد")}: ${moved}` };
      options.onApplied?.();
    } else if (receipts.length > 0) {
      state.notice = {
        kind: "warn",
        message: `${say("Applied with refusals", "با رد‌ها ثبت شد")}: ${moved}; ${refusals
          .map((refusal) => `${refusal.project_id} ${refusal.code}`)
          .join(", ")}`,
      };
      options.onApplied?.();
    } else {
      state.notice = {
        kind: "error",
        message: `${say("Nothing was applied", "چیزی ثبت نشد")}: ${refusals
          .map((refusal) => `${refusal.project_id} ${refusal.code}`)
          .join(", ")}`,
      };
    }
    render();
  }

  async function openReceipt(runId: string): Promise<void> {
    const projectContext = contextOf(state.active);
    if (projectContext === null) return;
    state.busy = true;
    render();
    const result = await openApplyActualsRun(transport, projectContext, runId);
    state.busy = false;
    if (!result.ok) {
      state.receipt = null;
      state.notice = { kind: "error", message: `${say("Receipt unreadable", "رسید خوانده نشد")} (${result.error.code})` };
      render();
      return;
    }
    state.receipt = result.data;
    render();
  }

  // -- rendering ----------------------------------------------------------

  function renderToolbar(): string {
    const row = activeRow();
    const date = dateFor(state.active);
    const offered = date === null ? true : dateIsOffered(state.active, date);
    const selectedCount = state.rows.filter(
      (entry) => state.selected.has(entry.project_id) && entry.row !== null,
    ).length;
    const applyLabel = state.confirming
      ? say("Confirm apply actuals", "تأیید ثبت عملکرد")
      : say("Apply", "ثبت");
    const canApply = canRecord && !state.busy && selectedCount > 0;
    return `<div class="cp-register-toolbar" data-apply-toolbar>
        <strong id="cp-apply-actuals-heading">${esc(say("Apply Actuals", "ثبت عملکرد"))}</strong>
        <label>${esc(say("Use the following rules for recalculating progress", "قوانین زیر را برای دوباره‌محاسبهٔ پیشرفت به کار ببر"))}<select data-apply-mode>
          <option value="by_duration_type" ${state.mode === "by_duration_type" ? "selected" : ""}>${esc(say("Based on activity duration type", "بر اساس نوع مدت فعالیت"))}</option>
          <option value="always" ${state.mode === "always" ? "selected" : ""}>${esc(say("Always recalculate", "همیشه دوباره‌محاسبه کن"))}</option>
        </select></label>
        <label>${esc(say("Data date", "دادهٔ تاریخ"))}<select data-apply-date-mode>
          <option value="per_project" ${state.dataDateMode === "per_project" ? "selected" : ""}>${esc(say("Each project uses its own new data date", "هر پروژه تاریخ دادهٔ خود را به کار می‌برد"))}</option>
          <option value="shared" ${state.dataDateMode === "shared" ? "selected" : ""}>${esc(say("The same new data date for all projects", "یک تاریخ دادهٔ مشترک برای همهٔ پروژه‌ها"))}</option>
        </select></label>
        <span data-apply-new-date role="group">
          <button type="button" data-apply-action="step-date" data-step="-1" ${row && row.period_candidates.length > 0 ? "" : "disabled"} aria-label="${esc(say("Previous period end", "پایان دورهٔ قبلی"))}">&#8249;</button>
          <input type="date" data-apply-date value="${esc(date ?? "")}" />
          <button type="button" data-apply-action="step-date" data-step="1" ${row && row.period_candidates.length > 0 ? "" : "disabled"} aria-label="${esc(say("Next period end", "پایان دورهٔ بعدی"))}">&#8250;</button>
        </span>
        <button type="button" data-apply-action="plan" ${!state.busy && row !== null && canRecord ? "" : "disabled"} title="${esc(
          say(
            "Preview needs the Admin > Project \"Apply Actuals\" option: the server answers POST /plan with that box, so a profile without it is refused before any arithmetic runs.",
            "پیش‌نمایش به گزینهٔ Admin > Project «Apply Actuals» نیاز دارد: کارساز POST /plan را با همان گزینه پاسخ می‌دهد، پس پروفایل بدون آن پیش از هر محاسبه رد می‌شود.",
          ),
        )}">${esc(say("Plan", "پیش‌نمایش"))}</button>
        <button type="button" data-apply-action="apply" ${canApply ? "" : "disabled"}>${esc(applyLabel)}</button>
        ${state.confirming ? `<button type="button" data-apply-action="cancel-confirm">${esc(say("Cancel", "لغو"))}</button>` : ""}
        <button type="button" data-apply-action="reload">${esc(say("Refresh", "به‌روزرسانی"))}</button>
        ${row && row.period_candidates.length === 0 ? `<span class="cp-register-notice" data-apply-no-periods>${esc(say("This project has no period end after its current data date.", "این پروژه پس از تاریخ دادهٔ کنونی خود پایان دوره‌ای ندارد."))}</span>` : ""}
        ${date !== null && !offered ? `<span class="cp-register-notice" data-apply-unoffered-date>${esc(say("The date is not one of this project's period ends.", "این تاریخ یکی از پایان‌های دورهٔ این پروژه نیست."))}</span>` : ""}
      </div>`;
  }

  function renderTabs(): string {
    const tabs: [ApplyActualsTab, string, string][] = [
      ["projects", "Projects", "پروژه‌ها"],
      ["plan", "Plan", "پیش‌نمایش"],
      ["runs", "Applied Runs", "اجراهای ثبت‌شده"],
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        ([key, en, persian]) =>
          `<button type="button" role="tab" data-apply-tab="${key}" aria-selected="${state.tab === key}">${esc(say(en, persian))}</button>`,
      )
      .join("")}</div>`;
  }

  function renderProjects(): string {
    const head = `<tr><th>${esc(say("Select", "انتخاب"))}</th><th>${esc(say("Project ID", "شناسهٔ پروژه"))}</th><th>${esc(
      say("Project Name", "نام پروژه"),
    )}</th><th>${esc(say("Current Data Date", "تاریخ دادهٔ کنونی"))}</th><th>${esc(
      say("Planned Start", "آغاز برنامه‌ریزی‌شده"),
    )}</th><th>${esc(say("New Data Date", "تاریخ دادهٔ جدید"))}</th><th>${esc(say("Last run", "آخرین اجرا"))}</th></tr>`;
    const body = state.rows
      .map((entry) => {
        const row = entry.row;
        const activeProject = entry.project_id === state.active;
        const shown = state.dataDateMode === "shared" ? dateFor(SHARED) : dateFor(entry.project_id);
        const unoffered = shown !== null && row !== null && !row.period_candidates.includes(shown);
        const lastRun = row?.last_run ?? null;
        if (row === null) {
          return `<tr data-apply-row="${esc(entry.project_id)}" data-unreadable="true"><td colspan="7">${esc(entry.project_id)} · ${esc(
            entry.name,
          )}: ${esc(entry.errorCode ?? "unreadable")}</td></tr>`;
        }
        return `<tr data-apply-row="${esc(entry.project_id)}" data-active="${activeProject}" data-candidates="${row.period_candidates.length}">
            <td><input type="checkbox" data-apply-select="${esc(entry.project_id)}" ${state.selected.has(entry.project_id) ? "checked" : ""} /></td>
            <td><button type="button" data-apply-action="focus-project" data-project="${esc(entry.project_id)}">${esc(entry.project_id)}</button></td>
            <td>${esc(row.project_name)}${row.project_name_source === "project_id_fallback" ? "" : ` <small>(${esc(say("from project settings", "از تنظیمات پروژه"))})</small>`}</td>
            <td>${esc(row.current_data_date ?? "—")}</td>
            <td>${esc(row.planned_start ?? "—")}</td>
            <td>${state.dataDateMode === "shared" ? esc(shown ?? "—") : `<input type="date" data-apply-row-date="${esc(entry.project_id)}" value="${esc(shown ?? "")}" />`}
              ${unoffered ? `<small data-apply-row-unoffered="${esc(entry.project_id)}">${esc(say("not a period end", "پایان دوره نیست"))}</small>` : ""}</td>
            <td>${lastRun
? `<button type="button" data-apply-action="open-run" data-run-id="${esc(lastRun.run_id)}">${esc(lastRun.requested_at)}</button>`
: esc(say("never", "هیچ‌گاه"))}${(() => {
              // A refused project stays named on its own row: the notice is transient, the
              // reason the apply did not happen for this project is not.
              const refusal = state.refusals.find((entry2) => entry2.project_id === entry.project_id);
              return refusal
                ? `<small data-apply-row-refusal="${esc(entry.project_id)}">${esc(
                  say("last attempt refused", "آخرین تلاش رد شد"),
                )}: ${esc(refusal.code)}</small>`
                : "";
            })()}</td>
          </tr>`;
      })
      .join("");
    const settings = state.rows.some((entry) => entry.row !== null && !entry.row.settings_present)
      ? `<p class="cp-register-notice" data-apply-settings-missing>${esc(
        say("A project without schedule settings cannot be applied until its data date exists.", "پروژه‌ای بدون تنظیمات زمان‌بندی تا وقتی تاریخ دادهٔ نداشته باشد قابل ثبت نیست."),
      )}</p>`
      : "";
    return `<table class="cp-admin-table" data-apply-projects><thead>${head}</thead><tbody>${body}</tbody></table>
      ${settings}
      <p data-apply-scope>${esc(
        say(
          "Engineering scope only: each apply is one project run, and a period is applied once.",
          "دامنه فقط مهندسی: هر ثبت یک اجرای پروژه است و یک دوره یک‌بار ثبت می‌شود.",
        ),
      )}</p>`;
  }

  function renderPlan(): string {
    const plan = state.plan;
    if (plan === null) {
      return `<div class="cp-calendar-empty" data-apply-plan-empty>${esc(
        say("Plan a project to see the rows this run would move.", "برای دیدن ردیف‌هایی که این اجرا جابه‌جا می‌کند، یک پروژه را پیش‌نمایش کنید."),
      )}</div>`;
    }
    const head = `<tr><th>${esc(say("Activity ID", "شناسهٔ فعالیت"))}</th><th>${esc(say("Activity Name", "نام فعالیت"))}</th><th>${esc(
      say("Duration Type", "نوع مدت"),
    )}</th><th>${esc(say("Rule", "قاعده"))}</th><th>${esc(say("Basis", "مبنای پیشرفت"))}</th><th>${esc(
      say("Actual duration (days)", "مدت واقعی (روز)"),
    )}</th><th>${esc(say("Remaining before", "باقی‌مانده پیش از"))}</th><th>${esc(
      say("Remaining after", "باقی‌مانده پس از"),
    )}</th><th>${esc(say("Units in window", "واحدهای بازه"))}</th><th>${esc(say("Limitations", "محدودیت‌ها"))}</th></tr>`;
    const body = plan.activities
      .map(
        (activity) => `<tr data-apply-plan-row="${esc(activity.activity_id)}" data-changed="${activity.changed}">
            <td>${esc(activity.activity_id)}</td>
            <td>${esc(activity.name)}</td>
            <td>${esc(activity.duration_type)}</td>
            <td>${esc(activity.formula)}</td>
            <td>${esc(activity.progress_basis)}</td>
            <td>${activity.actual_duration_days}</td>
            <td>${activity.before.remaining_duration ?? "—"}</td>
            <td>${activity.after.remaining_duration ?? "—"}</td>
            <td>${esc(activity.window_actual_units)}</td>
            <td>${activity.limitations.length === 0 ? "—" : activity.limitations.map((limit) => `<code>${esc(limit)}</code>`).join(" ")}</td>
          </tr>`,
      )
      .join("");
    const totals = plan.totals;
    const refused = state.refusals.length === 0 ? "" : `<p class="cp-register-notice" data-apply-refused>${state.refusals
      .map((refusal) => `${esc(refusal.project_id)}: ${esc(refusal.code)}`)
      .join(" · ")}</p>`;
    return `<p data-apply-plan-head>${esc(plan.project.project_id)} · ${esc(
      say("new data date", "تاریخ دادهٔ جدید"),
    )} ${esc(plan.new_data_date)} · ${esc(say("periods", "بازه‌ها"))}: ${plan.window.period_ids.join(", ") || "—"}</p>
      <p data-apply-plan-totals>${esc(say("rows with actuals in window", "ردیف دارای عملکرد در بازه"))}: ${totals.activities_in_window} · ${esc(
        say("changed", "تغییر"),
      )}: ${totals.activities_changed} · ${esc(say("started", "آغاز"))}: ${totals.activities_started} · ${esc(
        say("finished", "پایان"),
      )}: ${totals.activities_finished} · ${esc(say("units", "واحدها"))}: ${esc(totals.applied_actual_units)} · ${esc(
        say("cost", "هزینه"),
      )}: ${esc(totals.applied_actual_cost)} · ${esc(say("writes", "نوشتن"))}: ${plan.writes ? "yes" : "no"}</p>
      <table class="cp-admin-table" data-apply-plan><thead>${head}</thead><tbody>${body}</tbody></table>
      ${plan.limitations.length > 0 ? `<p class="cp-register-notice" data-apply-plan-limitations>${plan.limitations
        .map((limit) => `<code>${esc(limit)}</code>`)
        .join(" ")}</p>` : ""}
      ${refused}`;
  }

  function renderRuns(): string {
    const runs = state.runs;
    if (runs === null) {
      return `<div class="cp-calendar-empty">${esc(say("The register could not be read for this project.", "دفترچهٔ این پروژه خوانده نشد."))}</div>`;
    }
    const head = `<tr><th>${esc(say("Requested", "زمان درخواست"))}</th><th>${esc(say("Actor", "کاربر"))}</th><th>${esc(
      say("From", "از"),
    )}</th><th>${esc(say("To", "به"))}</th><th>${esc(say("Rule", "قاعده"))}</th><th>${esc(
      say("Changed", "تغییر"),
    )}</th><th>${esc(say("Units", "واحدها"))}</th><th>${esc(say("Digest", "اثر انگشت"))}</th></tr>`;
    const body = runs.runs
      .map(
        (run: ApplyActualsRunSummary) => `<tr data-apply-run="${esc(run.run_id)}">
            <td><button type="button" data-apply-action="open-run" data-run-id="${esc(run.run_id)}">${esc(run.requested_at)}</button></td>
            <td>${esc(run.actor_user_id)}</td>
            <td>${esc(run.previous_data_date ?? "—")}</td>
            <td>${esc(run.new_data_date)}</td>
            <td>${esc(run.recalculate_mode)}</td>
            <td>${run.activities_changed}</td>
            <td>${esc(run.applied_actual_units)}</td>
            <td><code>${esc(run.content_sha256.slice(0, 16))}</code></td>
          </tr>`,
      )
      .join("");
    const receipt = state.receipt;
    const receiptBlock = receipt === null ? "" : `<div data-apply-receipt="${esc(receipt.run_id)}">
        <p>${esc(say("Receipt", "رسید"))} <code>${esc(receipt.run_id)}</code> · ${esc(receipt.content_sha256)}</p>
        <p>${esc(say("periods applied", "بازه‌های ثبت‌شده"))}: ${receipt.applied_period_ids.join(", ") || "—"} · ${esc(
          say("activities updated", "فعالیت‌های به‌روز‌شده"),
        )}: ${receipt.updated_activity_ids.length} · ${esc(say("revision", "ویرایش"))}: ${receipt.settings_revision}</p>
        ${receipt.plan === null ? "" : `<p>${esc(say("plan totals", "جمع پیش‌نمایش"))}: ${esc(
          receipt.plan.totals.applied_actual_units,
        )} ${esc(say("units", "واحد"))} / ${esc(receipt.plan.totals.applied_actual_cost)}</p>`}
      </div>`;
    return `<p data-apply-runs-count>${runs.count} ${esc(say("runs for", "اجرا برای"))} ${esc(runs.scope.project_id)}</p>
      <table class="cp-admin-table" data-apply-runs><thead>${head}</thead><tbody>${body}</tbody></table>
      ${receiptBlock}
      <p class="cp-register-notice">${esc(state.catalogue?.immutability ?? say("A run is never edited: a corrected run is a new run.", "اجرا ویرایش نمی‌شود: اجرای اصلاحی اجرای تازه است."))}</p>`;
  }

  function render(): void {
    if (state.status === "loading") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(say("Apply Actuals", "ثبت عملکرد"))}</strong></div><div class="cp-calendar-empty" role="status">${esc(
        say("Reading the projects' data dates…", "در حال خواندن تاریخ داده‌های پروژه‌ها…"),
      )}</div>`;
      return;
    }
    if (state.status === "error") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(say("Apply Actuals", "ثبت عملکرد"))}</strong><button type="button" data-apply-action="reload">${esc(
        say("Refresh", "به‌روزرسانی"),
      )}</button></div><div class="cp-calendar-empty" role="alert">${esc(
        say("Apply Actuals could not be read", "خواندن ثبت عملکرد ناموفق بود"),
      )} (${esc(state.errorCode ?? "unknown")})</div>`;
      return;
    }
    const body =
      state.tab === "projects" ? renderProjects() : state.tab === "plan" ? renderPlan() : renderRuns();
    const receipts =
      state.receipts.length === 0
        ? ""
        : `<p class="cp-register-notice" data-apply-receipts>${state.receipts
          .map((receipt) => `${esc(receipt.scope.project_id)}: <code>${esc(receipt.run_id)}</code>`)
          .join(" · ")}</p>`;
    host.innerHTML = `${renderToolbar()}
      ${renderTabs()}
      <div class="cp-admin-body" data-apply-body data-apply-active-tab="${state.tab}" data-apply-active="${esc(state.active)}" data-can-apply="${canRecord}" data-confirming="${state.confirming}">${body}${receipts}</div>
      ${state.notice ? `<p class="cp-calendar-notice" data-apply-notice data-state="${state.notice.kind}" role="status">${esc(state.notice.message)}</p>` : ""}`;
  }

  // -- events -------------------------------------------------------------

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest<HTMLElement>("[data-apply-tab]")?.dataset.applyTab as
      | ApplyActualsTab
      | undefined;
    if (tab) {
      state.tab = tab;
      state.notice = null;
      if (tab === "runs") void readRuns().then(render);
      else render();
      return;
    }
    const element = target.closest<HTMLElement>("[data-apply-action]");
    const action = element?.dataset.applyAction;
    if (action === "reload") {
      void loadAll();
      return;
    }
    if (action === "focus-project") {
      const projectId = element?.dataset.project ?? "";
      if (projectId) {
        state.active = projectId;
        state.confirming = false;
        state.plan = null;
        state.runs = null;
        render();
      }
      return;
    }
    if (action === "step-date") {
      const direction = Number(element?.dataset.step ?? "1") < 0 ? -1 : 1;
      const key = state.dataDateMode === "shared" ? SHARED : state.active;
      const row = rowFor(state.active);
      const stepped = stepNewDataDate(
        candidatesFor(state.active),
        row?.current_data_date ?? null,
        state.dates.get(key) ?? null,
        direction as -1 | 1,
      );
      if (stepped !== null) state.dates.set(key, stepped);
      state.confirming = false;
      render();
      return;
    }
    if (action === "plan") {
      void makePlan();
      return;
    }
    if (action === "apply") {
      void doApply();
      return;
    }
    if (action === "cancel-confirm") {
      state.confirming = false;
      render();
      return;
    }
    if (action === "open-run") {
      const runId = element?.dataset.runId ?? "";
      state.tab = "runs";
      if (runId) void readRuns().then(() => openReceipt(runId));
      return;
    }
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLSelectElement | HTMLInputElement;
    if (target.matches("[data-apply-mode]")) {
      state.mode = target.value === "always" ? "always" : "by_duration_type";
      state.confirming = false;
      render();
      return;
    }
    if (target.matches("[data-apply-date-mode]")) {
      state.dataDateMode = target.value === "shared" ? "shared" : "per_project";
      if (state.dataDateMode === "shared" && !state.dates.get(SHARED)) {
        state.dates.set(SHARED, rowFor(state.active)?.period_candidates[0] ?? null);
      }
      state.confirming = false;
      render();
      return;
    }
    if (target.matches("[data-apply-date]")) {
      const key = state.dataDateMode === "shared" ? SHARED : state.active;
      state.dates.set(key, target.value || null);
      state.confirming = false;
      render();
      return;
    }
    const selectKey = (target as HTMLElement).dataset?.applySelect;
    if (selectKey) {
      // Only a `[data-apply-select]` control is a checkbox, so the union is read as one here.
      if ((target as HTMLInputElement).checked === true) state.selected.add(selectKey);
      else state.selected.delete(selectKey);
      state.active = selectKey;
      state.confirming = false;
      render();
      return;
    }
    const rowDateKey = (target as HTMLElement).dataset?.applyRowDate;
    if (rowDateKey) {
      state.dates.set(rowDateKey, target.value || null);
      state.confirming = false;
      render();
    }
  });

  void loadAll();
}

/**
 * Open the same window as a modal. The frame carries the shared `.cp-modal-register` scope
 * so a `<dialog>` appended to `document.body` still reaches the rules that used to live only
 * under `.cp-p6`; the window itself owns none of that styling.
 */
export function mountWorkspaceApplyActualsDialog(
  options: ApplyActualsPageOptions & { onClosed?: () => void },
): void {
  document
    .querySelectorAll<HTMLElement>("[data-apply-actuals-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-apply-actuals-dialog cp-modal-register";
  dialog.dataset.applyActualsDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-apply-actuals-heading");
  const body = document.createElement("div");
  body.dataset.applyActualsHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  const closeLabel = translateWorkspaceUiText(options.locale as never, "Close", "بستن");
  footer.innerHTML = `<button type="button" data-apply-action="close-dialog">${esc(closeLabel)}</button>`;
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
    if ((event.target as HTMLElement).closest("[data-apply-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  mountWorkspaceApplyActualsPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
