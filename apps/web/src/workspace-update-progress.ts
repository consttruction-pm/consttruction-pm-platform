/**
 * The Update Progress window (Help v26 Ch.3 toolbar, Ch.6 procedure, Ch.14 dialog box).
 *
 * Nothing here decides what updating progress *is*. The window reads `p6-update-progress.v1`
 * (`update-progress-api.ts`) over the routes the engine's own composition test drives
 * (`tests/test_update_progress_production_composition.py`), and renders the answer: the date the
 * project is on, the window that date opens, the plan the server promises, the receipt the register
 * banks. A row the server did not say it changed is never shaded as changed here, and a row the
 * scope refused is shown with its reason rather than with arithmetic this engine never promised.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.3 toolbar table: "Update Progress - Opens the Update Progress dialog box. In this dialog
 *     box, you can estimate progress for spotlighted or selected activities."
 *   - Ch.6, printed "Page 13 of 61": Tools > Update Progress, pick a new data date, update all
 *     highlighted or only selected, recalculate by duration type or always, Apply; Progress
 *     Spotlight highlights "the activities that fall between the last data date and the new data
 *     date" — that window is what `scope_basis` names on the wire.
 *   - Ch.6, printed "Page 18 of 61": the promise the plan table shows row by row, including
 *     "update the remaining units according to the new data date".
 *   - Ch.14 "Update Progress dialog box", printed "Page 181 of 187" and "Page 182 of 187": Current
 *     Data Date, New Data Date, the two scope radio buttons, the recalculate switch, and Apply's
 *     four bullets; Apply "changes Current Data date to the New Data Date you specify".
 *   - p.489 / Ch.12: there is no Update Progress box under Admin > Project, so both writes bind to
 *     the same authority Apply Actuals uses (`project.apply_actuals`). `canRecord` only hides what
 *     the server would refuse.
 *
 * Scope note for this line: Engineering only. Progress Spotlight as a *curtain* is declared in the
 * parity matrix, not implemented here; the catalogue answers `not_implemented` with that sentence,
 * and this window shows it instead of pretending the highlight exists.
 */
import type { ApiTransport, ProjectContext } from "./client.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  isForwardDataDate,
  listUpdateProgressRuns,
  loadUpdateProgressCatalogue,
  loadUpdateProgressCounts,
  loadUpdateProgressRow,
  openUpdateProgressRun,
  planUpdateProgress,
  runUpdateProgress,
  updateProgressPath,
  updateProgressRecalculateMode,
  updateProgressRequestBody,
  updateProgressScopeMode,
} from "./update-progress-api.js";
import type {
  UpdateProgressCatalogue,
  UpdateProgressCounts,
  UpdateProgressPlan,
  UpdateProgressReceipt,
  UpdateProgressRecalculateMode,
  UpdateProgressRow,
  UpdateProgressRunList,
  UpdateProgressScopeMode,
} from "./update-progress-api.js";

export { UPDATE_PROGRESS_API_VERSION, updateProgressPath } from "./update-progress-api.js";

export type UpdateProgressTab = "activities" | "plan" | "runs";

export type UpdateProgressPageOptions = {
  transport: ApiTransport;
  /** Help Ch.6 acts on the project that is open; one Apply moves that project's data date. */
  context: ProjectContext;
  locale: string;
  /** The same p.489 box the writes bind to: a reader sees the plan and the register, never Apply. */
  canRecord: boolean;
  /** "Only the selected activities" is the layout's selection, not a list typed into a dialog. */
  selectedActivityIds?: readonly string[];
  projectName?: string;
  /** A successful run rewrites activity rows the workspace is showing. */
  onApplied?: () => void;
};

type Notice = { kind: "ok" | "warn" | "error"; message: string };

/**
 * What one Apply will move, named before it happens (Help Ch.14: Apply's four bullets, and the
 * data-date change). The third line is the digest of the document being applied, so a plan that
 * changed under the user is visible rather than silently replaced.
 */
export function updateProgressConfirmationLines(
  plan: UpdateProgressPlan,
  projectName: string,
): string[] {
  const totals = plan.totals;
  return [
    `${projectName}: ${plan.current_data_date ?? "unset"} -> ${plan.new_data_date}`
      + ` (${plan.counts.in_scope} of ${plan.counts.considered} activities, ${totals.days_moved} days,`
      + ` revision ${plan.settings_revision ?? "none"})`,
    `actual starts ${totals.actual_starts_written}`
      + ` · actual finishes ${totals.actual_finishes_written}`
      + ` · remaining recomputed ${totals.remaining_recomputed}`
      + ` · units recomputed ${totals.units_recomputed}`
      + ` · refused ${totals.refused}`,
    `digest ${plan.content_sha256.slice(0, 16) || "none"}`,
  ];
}

/**
 * Is this preview still the answer to the request the controls now describe? The window applies the
 * document the server promised, so a date, a scope or a switch moved after the preview means Apply
 * has to wait for a fresh plan.
 */
export function updateProgressPlanIsCurrent(
  plan: UpdateProgressPlan | null,
  newDataDate: string | null,
  scopeMode: UpdateProgressScopeMode,
  recalculateMode: UpdateProgressRecalculateMode,
): boolean {
  if (plan === null || newDataDate === null) return false;
  return plan.new_data_date === newDataDate
    && plan.scope_mode === scopeMode
    && plan.recalculate_mode === recalculateMode;
}

/** The activities this plan would actually move: in scope, and changed by the arithmetic. */
export function updateProgressChangedIds(plan: UpdateProgressPlan | null): string[] {
  if (plan === null) return [];
  return plan.rows.filter((row) => row.in_scope && row.changed).map((row) => row.activity_id);
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** `40` for a value the server sent, `—` for the nothing a refused row carries. */
function show(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

/**
 * Mount the Update Progress window into `host`. The frame belongs to
 * :func:`mountWorkspaceUpdateProgressDialog`; everything here is read, planned, applied and listed
 * through the API module.
 */
export function mountWorkspaceUpdateProgressPage(host: HTMLElement, options: UpdateProgressPageOptions): void {
  const { transport, context, locale, canRecord } = options;
  const selection = [...(options.selectedActivityIds ?? [])];
  const state: {
    status: "loading" | "ready" | "error";
    tab: UpdateProgressTab;
    busy: boolean;
    confirming: boolean;
    row: UpdateProgressRow | null;
    catalogue: UpdateProgressCatalogue | null;
    counts: UpdateProgressCounts | null;
    countsFor: string;
    newDataDate: string | null;
    scopeMode: UpdateProgressScopeMode;
    recalculateMode: UpdateProgressRecalculateMode;
    plan: UpdateProgressPlan | null;
    receipt: UpdateProgressReceipt | null;
    opened: UpdateProgressReceipt | null;
    runs: UpdateProgressRunList | null;
    errorCode: string | null;
    notice: Notice | null;
  } = {
    status: "loading",
    tab: "activities",
    busy: false,
    confirming: false,
    row: null,
    catalogue: null,
    counts: null,
    countsFor: "",
    newDataDate: null,
    scopeMode: "all_highlighted",
    recalculateMode: "by_duration_type",
    plan: null,
    receipt: null,
    opened: null,
    runs: null,
    errorCode: null,
    notice: null,
  };

  const say = (en: string, persian: string): string => translateWorkspaceUiText(locale as never, en, persian);
  const title = (): string => options.projectName ?? state.row?.project_name ?? context.project_id;
  const body = (): UpdateProgressRow | null => state.row;

  /** The box both writes bind to (p.489 has no Update Progress control), so say which one. */
  function writeHint(): string {
    return canRecord
      ? say(
        "Apply uses the Admin > Project \"Apply Actuals\" option: the server answers POST /run with that box, and a stale preview or revision is refused before any arithmetic runs.",
        "ثبت از گزینهٔ Admin > Project «Apply Actuals» استفاده می‌کند: کارساز POST /run را با همان گزینه پاسخ می‌دهد و پیش‌نمایش یا ویرایش کهنه پیش از هر محاسبه رد می‌شود.",
      )
      : say(
        "This profile cannot move the data date, so the server would refuse the write.",
        "این پروفایل نمی‌تواند تاریخ داده را جابه‌جا کند، پس کارساز نوشتن را رد می‌کند.",
      );
  }

  /** The row is the revision holder: a run bumps it, so a stale dialog gets refused for it. */
  async function loadAll(): Promise<void> {
    state.status = "loading";
    state.errorCode = null;
    render();
    const [row, catalogue] = await Promise.all([
      loadUpdateProgressRow(transport, context, options.projectName),
      loadUpdateProgressCatalogue(transport, context),
    ]);
    state.catalogue = catalogue.ok ? catalogue.data : null;
    if (!row.ok) {
      state.row = null;
      state.status = "error";
      state.errorCode = row.error.code;
      render();
      return;
    }
    state.row = row.data;
    // Help Ch.14 opens with a New Data Date already in the field; CUBI has no such default, so the
    // date stays empty until the user picks one and the counts read waits for it too.
    state.status = "ready";
    await refreshCounts();
    render();
  }

  /** The two radio buttons show how much each would take, for the date typed so far. */
  async function refreshCounts(): Promise<void> {
    const date = state.newDataDate;
    if (date === null || date.length === 0) {
      state.counts = null;
      state.countsFor = "";
      return;
    }
    const result = await loadUpdateProgressCounts(transport, context, date);
    state.counts = result.ok ? result.data : null;
    state.countsFor = result.ok ? date : "";
    if (!result.ok) {
      state.notice = {
        kind: "warn",
        message: `${say("The counts could not be read", "شمارش خوانده نشد")} (${result.error.code})`,
      };
    }
  }

  function requestBody(): ReturnType<typeof updateProgressRequestBody> | null {
    const row = body();
    if (row === null || state.newDataDate === null) return null;
    return updateProgressRequestBody(
      row,
      state.newDataDate,
      state.scopeMode,
      state.recalculateMode,
      selection,
      options.projectName,
    );
  }

  async function makePlan(): Promise<void> {
    const row = body();
    if (row === null || state.busy) return;
    if (state.newDataDate === null || state.newDataDate.length === 0) {
      state.notice = {
        kind: "error",
        message: say("A New Data Date is needed before anything can be previewed", "پیش از پیش‌نمایش باید تاریخ دادهٔ جدید مشخص شود"),
      };
      render();
      return;
    }
    if (state.scopeMode === "selected" && selection.length === 0) {
      state.notice = {
        kind: "error",
        message: say("No activities are selected in the layout, so the selected scope has nothing to update", "هیچ فعالیتی در نمای کاری انتخاب نشده است، پس دامنهٔ انتخاب‌شده چیزی برای به‌روزرسانی ندارد"),
      };
      render();
      return;
    }
    const body_ = requestBody();
    if (body_ === null) return;
    state.busy = true;
    state.confirming = false;
    render();
    const result = await planUpdateProgress(transport, context, body_);
    state.busy = false;
    if (!result.ok) {
      state.plan = null;
      state.notice = {
        kind: "error",
        message: `${say("The plan was refused", "پیش‌نمایش رد شد")} (${result.error.code})`,
      };
      render();
      return;
    }
    state.plan = result.data;
    state.tab = "plan";
    state.notice = null;
    render();
  }

  async function doApply(): Promise<void> {
    const plan = state.plan;
    if (!canRecord || state.busy) return;
    if (!updateProgressPlanIsCurrent(plan, state.newDataDate, state.scopeMode, state.recalculateMode)) {
      state.notice = {
        kind: "error",
        message: say("The controls no longer match the previewed plan; preview it again", "کنترل‌ها با پیش‌نمایش هم‌خوان نیستند؛ دوباره پیش‌نمایش بگیرید"),
      };
      state.confirming = false;
      render();
      return;
    }
    if (plan === null) return;
    if (!state.confirming) {
      // No silent write: the first click names the four effects and the date move, the second lets
      // them happen (Help Ch.6 reads the new data date back before Apply).
      state.confirming = true;
      state.notice = null;
      render();
      return;
    }
    const sent = requestBody();
    if (sent === null) return;
    state.busy = true;
    state.confirming = false;
    render();
    const result = await runUpdateProgress(transport, context, sent);
    state.busy = false;
    if (!result.ok) {
      state.receipt = null;
      state.plan = null;
      state.notice = {
        kind: "error",
        message: `${say("Nothing was applied", "چیزی ثبت نشد")} (${result.error.code})`,
      };
      // A stale revision is refused before anything is read, so the row the dialog holds is exactly
      // what needs re-reading; a refresh keeps the next Apply from failing for an unseen reason.
      if (result.error.code === "UPDATE_PROGRESS_SETTINGS_STALE") await loadAll();
      render();
      return;
    }
    state.receipt = result.data;
    state.plan = null;
    state.tab = "runs";
    state.opened = null;
    await Promise.all([readRuns(), refreshCounts()]);
    state.notice = {
      kind: "ok",
      message:
        `${say("Progress applied", "پیشرفت ثبت شد")}: ${result.data.previous_data_date ?? "?"} -> ${result.data.new_data_date}`
        + ` (${result.data.applied?.activities_updated ?? 0} ${say("activities", "فعالیت")},`
        + ` ${result.data.applied?.assignment_units_updated ?? 0} ${say("unit rows", "سطر واحد")})`,
    };
    options.onApplied?.();
    // The run owns a new settings revision, so the row the dialog keeps has to be the moved one.
    const fresh = await loadUpdateProgressRow(transport, context, options.projectName);
    if (fresh.ok) state.row = fresh.data;
    render();
  }

  async function readRuns(): Promise<void> {
    const result = await listUpdateProgressRuns(transport, context);
    state.runs = result.ok ? result.data : null;
    if (!result.ok) {
      state.notice = {
        kind: "warn",
        message: `${say("The register could not be read", "دفترچهٔ اجرا خوانده نشد")} (${result.error.code})`,
      };
    }
  }

  async function openReceipt(runId: string): Promise<void> {
    if (!runId || state.busy) return;
    state.busy = true;
    render();
    const result = await openUpdateProgressRun(transport, context, runId);
    state.busy = false;
    if (!result.ok) {
      state.opened = null;
      state.notice = {
        kind: "error",
        message: `${say("Receipt unreadable", "رسید خوانده نشد")} (${result.error.code})`,
      };
      render();
      return;
    }
    state.opened = result.data;
    render();
  }

  // -- rendering ----------------------------------------------------------

  function scopeLabel(value: UpdateProgressScopeMode, fallback: string): string {
    const choice = body()?.scope_modes.find((entry) => entry.value === value);
    return choice ? `${choice.label_en}` : fallback;
  }

  /**
   * Each radio button names how much it would take: the server's own count for Help's first button,
   * and the layout's selection for the second, because CUBI has no spotlight curtain to count here
   * (the catalogue's `not_implemented` says so, and the window repeats it).
   */
  function countsForMode(value: UpdateProgressScopeMode): string {
    if (value === "selected") {
      return ` (${selection.length} ${say("selected in the layout", "انتخاب‌شده در نما")})`;
    }
    const counts = state.counts;
    if (counts === null || state.countsFor !== (state.newDataDate ?? "")) return "";
    return ` (${counts.highlighted} ${say("in the window", "در بازه")})`;
  }

  function renderToolbar(): string {
    const row = body();
    const date = state.newDataDate ?? "";
    const forward = isForwardDataDate(row?.current_data_date ?? null, date || null);
    const lines = state.plan === null ? [] : updateProgressConfirmationLines(state.plan, title());
    const applyLabel = state.confirming
      ? say("Confirm update progress", "تأیید به‌روزرسانی پیشرفت")
      : say("Apply", "ثبت");
    return `<div class="cp-register-toolbar" data-up-toolbar>
        <strong id="cp-update-progress-heading">${esc(say("Update Progress", "به‌روزرسانی پیشرفت"))}</strong>
        <span data-up-current>${esc(say("Current Data Date", "تاریخ دادهٔ کنونی"))}: ${esc(
          show(row?.current_data_date ?? null),
        )} · ${row?.activity_count ?? 0} ${esc(say("activities", "فعالیت"))}</span>
        <label>${esc(say("New Data Date", "تاریخ دادهٔ جدید"))}<input type="date" data-up-date value="${esc(date)}" /></label>
        <fieldset data-up-scope>
          <legend>${esc(say("Update Progress For", "به‌روزرسانی پیشرفت برای"))}</legend>
          <label><input type="radio" name="up-scope" data-up-scope-mode value="all_highlighted" ${state.scopeMode === "all_highlighted" ? "checked" : ""} />${esc(
            scopeLabel("all_highlighted", "All of the highlighted activities"),
          )}${esc(countsForMode("all_highlighted"))}</label>
          <label><input type="radio" name="up-scope" data-up-scope-mode value="selected" ${state.scopeMode === "selected" ? "checked" : ""} />${esc(
            scopeLabel("selected", "Only the selected activities"),
          )}${esc(countsForMode("selected"))}</label>
        </fieldset>
        <label>${esc(say("Use the following rules for recalculating progress", "قوانین زیر را برای دوباره‌محاسبهٔ پیشرفت به کار ببر"))}<select data-up-recalculate>
          ${(row?.recalculate_modes ?? []).map((choice) =>
            `<option value="${esc(choice.value)}" ${state.recalculateMode === choice.value ? "selected" : ""}>${esc(choice.label_en)}</option>`,
          ).join("")}
        </select></label>
        <button type="button" data-up-action="plan" ${!state.busy && row !== null ? "" : "disabled"}>${esc(
          say("Preview", "پیش‌نمایش"),
        )}</button>
        <button type="button" data-up-action="apply" ${
          canRecord && !state.busy && state.plan !== null ? "" : "disabled"
        } title="${esc(writeHint())}">${esc(applyLabel)}</button>
        ${state.confirming ? `<button type="button" data-up-action="cancel-confirm">${esc(say("Cancel", "لغو"))}</button>` : ""}
        <button type="button" data-up-action="reload">${esc(say("Refresh", "به‌روزرسانی"))}</button>
        ${date.length > 0 && !forward ? `<span class="cp-register-notice" data-up-not-forward>${esc(
          say("A New Data Date has to be later than the current one.", "تاریخ دادهٔ جدید باید بعد از تاریخ کنونی باشد."),
        )}</span>` : ""}
        ${state.confirming ? `<p class="cp-register-notice" data-up-confirm>${lines.map((line) => `<code>${esc(line)}</code>`).join("<br />")}</p>` : ""}
      </div>`;
  }

  function renderTabs(): string {
    const tabs: [UpdateProgressTab, string, string][] = [
      ["activities", "Scope", "دامنه"],
      ["plan", "Preview", "پیش‌نمایش"],
      ["runs", "Applied Runs", "اجراهای ثبت‌شده"],
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        ([key, en, persian]) =>
          `<button type="button" role="tab" data-up-tab="${key}" aria-selected="${state.tab === key}">${esc(say(en, persian))}</button>`,
      )
      .join("")}</div>`;
  }

  /** The window Help Ch.6 describes, before any row is promised: basis, counts, what CUBI cannot do. */
  function renderScope(): string {
    const row = body();
    const catalogue = state.catalogue;
    const plan = state.plan;
    const head = `<tr><th>${esc(say("Activity ID", "شناسهٔ فعالیت"))}</th><th>${esc(
      say("Status", "وضعیت"),
    )}</th><th>${esc(say("Duration Type", "نوع مدت"))}</th><th>${esc(say("Percent Complete", "درصد تکمیل"))}</th><th>${esc(
      say("Remaining", "باقی‌مانده"),
    )}</th><th>${esc(say("Would change", "تغییر می‌کند"))}</th></tr>`;
    const rows = plan?.rows ?? [];
    const body_ = rows
      .map(
        (entry) => `<tr data-up-activity="${esc(entry.activity_id)}" data-up-in-scope="${entry.in_scope}">
            <td>${esc(entry.activity_id)}</td>
            <td>${esc(entry.status)}</td>
            <td>${esc(entry.duration_type)}</td>
            <td>${esc(show(entry.before?.percent_complete ?? entry.after?.percent_complete ?? null))}</td>
            <td>${esc(show(entry.before?.remaining_duration ?? null))}</td>
            <td>${entry.changed ? "yes" : "no"}${entry.in_scope ? "" : ` (${esc(entry.scope_reason)})`}</td>
          </tr>`,
      )
      .join("");
    const counts = state.counts;
    return `<p data-up-scope-basis>${esc(
      plan?.scope_basis ?? say(
        "The preview answers the window it used in the server's own words.",
        "پیش‌نمایش بازه‌ای که استفاده کرده را با عبارت خود سرویس پاسخ می‌دهد.",
      ),
    )}</p>
      ${counts === null ? "" : `<p data-up-counts>${esc(say("Considered", "بررسی‌شده"))}: ${counts.highlighted + counts.refused} · ${esc(
        say("In the window", "در بازه"),
      )}: ${counts.highlighted} · ${esc(say("Refused", "رد‌شده"))}: ${counts.refused} · ${esc(
        say("Facts", "دادهٔ زمان‌بندی"),
      )}: ${counts.facts} (${esc(counts.facts_source)})</p>`}
      ${counts?.error ? `<p class="cp-register-notice" data-up-counts-error>${esc(counts.error)}</p>` : ""}
      ${plan === null ? `<div class="cp-calendar-empty">${esc(
        say("Preview the plan to see which activities the new data date moves.", "برای دیدن فعالیت‌هایی که تاریخ دادهٔ جدید جابه‌جا می‌کند، پیش‌نمایش بگیرید."),
      )}</div>` : `<table class="cp-admin-table" data-up-scope-table><thead>${head}</thead><tbody>${body_}</tbody></table>`}
      ${row === null || row.settings_present ? "" : `<p class="cp-register-notice" data-up-no-settings>${esc(
        say("This project has no schedule settings row, so its data date cannot be moved.", "این پروژه ردیف تنظیمات زمان‌بندی ندارد، پس تاریخ دادهٔ آن جابه‌جا نمی‌شود."),
      )}</p>`}
      ${catalogue === null ? "" : `<ul class="cp-register-notice" data-up-not-implemented>${catalogue.not_implemented
        .map((item) => `<li>${esc(item)}</li>`)
        .join("")}</ul>`}
      ${catalogue === null ? "" : `<p class="cp-register-notice" data-up-branches>${esc(
        say("Duration types recalculated by type", "انواع مدت که با قاعدهٔ نوع محاسبه می‌شوند"),
      )}: ${esc(catalogue.duration_type_branches.duration_driven.join(", "))} / ${esc(
        catalogue.duration_type_branches.units_driven.join(", "),
      )} · ${esc(catalogue.duration_type_branches.always_recalculate)}</p>`}`;
  }

  function renderPlan(): string {
    const plan = state.plan;
    if (plan === null) {
      return `<div class="cp-calendar-empty">${esc(
        say("No preview is open for these controls.", "برای این کنترل‌ها پیش‌نمایشی باز نیست."),
      )}</div>`;
    }
    const head = `<tr><th>${esc(say("Activity ID", "شناسهٔ فعالیت"))}</th><th>${esc(
      say("Name", "نام"),
    )}</th><th><span data-up-head-before>${esc(say("Before", "پیش"))}</span></th><th><span data-up-head-after>${esc(
      say("After", "پس"),
    )}</span></th><th>${esc(say("Ratio", "نسبت"))}</th><th>${esc(say("Formulas", "فرمول‌ها"))}</th><th>${esc(
      say("Limitations", "محدودیت‌ها"),
    )}</th></tr>`;
    const body_ = plan.rows
      .map((entry) => {
        const before = entry.before;
        const after = entry.after;
        return `<tr data-up-plan-row="${esc(entry.activity_id)}" data-in-scope="${entry.in_scope}" data-changed="${entry.changed}">
            <td>${esc(entry.activity_id)}</td>
            <td>${esc(entry.name)}</td>
            <td>${before === null ? esc(entry.scope_reason) : esc(
              `AS ${show(before.actual_start)} · AF ${show(before.actual_finish)} · rem ${show(
                before.remaining_duration,
              )} · % ${show(before.percent_complete)}`,
            )}</td>
            <td>${after === null ? "—" : esc(
              `AS ${show(after.actual_start)} · AF ${show(after.actual_finish)} · rem ${show(
                after.remaining_duration,
              )} · act dur ${show(after.actual_duration)} · % ${show(after.percent_complete)}`,
            )}${after === null ? "" : ` <span data-up-day-basis>${esc(entry.day_basis)}</span>`}</td>
            <td>${esc(show(entry.ratio))} <span data-up-ratio-basis>${esc(entry.ratio_basis)}</span></td>
            <td>${entry.formulas.map((formula) => `<code>${esc(formula)}</code>`).join(" ")}</td>
            <td>${entry.limitations.map((code) => `<code>${esc(code)}</code>`).join(" ")}</td>
          </tr>`;
      })
      .join("");
    const totals = plan.totals;
    const assignments = plan.rows
      .filter((entry) => entry.assignments.length > 0)
      .map(
        (entry) => `<tr data-up-units-row="${esc(entry.activity_id)}">
            <td>${esc(entry.activity_id)}</td>
            <td>${entry.assignments
              .map(
                (assignment) =>
                  `${esc(assignment.resource_id)}: ${esc(show(assignment.actual_units))} -> ${esc(
                    show(assignment.target_actual_units),
                  )}`
                  + ` / rem ${esc(show(assignment.remaining_units))} -> ${esc(
                    show(assignment.target_remaining_units),
                  )}`
                  + ` @c ${esc(show(assignment.at_complete_units))}`,
              )
              .join("<br />")}</td>
          </tr>`,
      )
      .join("");
    return `<p data-up-plan-head>${esc(title())} · ${esc(say("New Data Date", "تاریخ دادهٔ جدید"))} ${esc(
      plan.new_data_date,
    )} · ${esc(plan.scope_mode)} · ${esc(plan.recalculate_mode)}</p>
      <p data-up-plan-totals>${esc(say("changed", "تغییر"))}: ${totals.changed} · ${esc(
        say("days moved", "روز جابه‌جا"),
      )}: ${totals.days_moved} · ${esc(say("starts", "آغاز"))}: ${totals.actual_starts_written} · ${esc(
        say("finishes", "پایان"),
      )}: ${totals.actual_finishes_written} · ${esc(say("remaining", "باقی‌مانده"))}: ${totals.remaining_recomputed} · ${esc(
        say("units", "واحدها"),
      )}: ${totals.units_recomputed} · ${esc(say("refused", "رد"))}: ${totals.refused} · ${esc(
        say("writes", "نوشتن"),
      )}: ${plan.writes === null ? "—" : plan.writes ? "yes" : "no"}</p>
      <table class="cp-admin-table" data-up-plan><thead>${head}</thead><tbody>${body_}</tbody></table>
      ${assignments === "" ? "" : `<table class="cp-admin-table" data-up-units><tbody>${assignments}</tbody></table>`}
      ${plan.limitation_codes.length > 0 ? `<p class="cp-register-notice" data-up-plan-limitations>${plan.limitation_codes
        .map((code) => `<code>${esc(code)}</code>`)
        .join(" ")}</p>` : ""}
      <p class="cp-register-notice" data-up-plan-digest>${esc(plan.content_sha256.slice(0, 16) || "—")}</p>`;
  }

  function renderRuns(): string {
    const runs = state.runs;
    if (runs === null) {
      return `<div class="cp-calendar-empty">${esc(
        say("The register could not be read for this project.", "دفترچهٔ این پروژه خوانده نشد."),
      )}</div>`;
    }
    const head = `<tr><th>${esc(say("Requested", "زمان درخواست"))}</th><th>${esc(say("Actor", "کاربر"))}</th><th>${esc(
      say("From", "از"),
    )}</th><th>${esc(say("To", "به"))}</th><th>${esc(say("Scope", "دامنه"))}</th><th>${esc(
      say("Rule", "قاعده"),
    )}</th><th>${esc(say("Considered", "بررسی‌شده"))}</th><th>${esc(say("Changed", "تغییر"))}</th><th>${esc(say("Refused", "رد"))}</th><th>${esc(
      say("Revision", "ویرایش"),
    )}</th><th>${esc(say("Digest", "اثر انگشت"))}</th></tr>`;
    const body_ = runs.runs
      .map(
        (run) => `<tr data-up-run="${esc(run.run_id)}">
            <td><button type="button" data-up-action="open-run" data-run-id="${esc(run.run_id)}">${esc(run.requested_at)}</button></td>
            <td>${esc(run.actor_user_id)}</td>
            <td>${esc(show(run.previous_data_date))}</td>
            <td>${esc(run.new_data_date)}</td>
            <td>${esc(run.scope_mode)}</td>
            <td>${esc(run.recalculate_mode)}</td>
            <td>${run.considered_count}</td>
            <td>${run.changed_count}</td>
            <td>${run.refused_count}</td>
            <td>${run.settings_revision}</td>
            <td><code>${esc(run.content_sha256.slice(0, 16))}</code></td>
          </tr>`,
      )
      .join("");
    const justApplied = state.receipt;
    const opened = state.opened;
    const receiptBlock = opened === null
      ? ""
      : `<div data-up-receipt="${esc(opened.run_id)}" data-verified="${String(opened.verified)}">
          <p>${esc(say("Receipt", "رسید"))} <code>${esc(opened.run_id)}</code> · ${esc(opened.content_sha256)}</p>
          <p>${esc(say("Verified against its own digest", "با اثر انگشت خودش راستی‌آزمایی شد"))}: ${opened.verified ? "yes" : "no"}</p>
          <p>${esc(say("considered", "بررسی‌شده"))}: ${opened.considered_count} · ${esc(
            say("changed", "تغییر"),
          )}: ${opened.changed_count} · ${esc(say("refused", "رد"))}: ${opened.refused_count} · ${esc(
            say("revision", "ویرایش"),
          )}: ${opened.settings_revision}</p>
          <p>${esc(say("activities updated", "فعالیت‌های به‌روز‌شده"))}: ${opened.updated_activity_ids.join(", ") || "—"}</p>
          ${opened.plan === null ? "" : `<p>${esc(say("plan totals", "جمع پیش‌نمایش"))}: ${
            opened.plan.totals.days_moved
          } ${esc(say("days", "روز"))} / ${opened.plan.totals.units_recomputed} ${esc(
            say("units", "واحد"),
          )}</p>`}
          <p class="cp-register-notice">${esc(
            say(
              "The counters the write answered are not stored, so this row is read from the register's own columns.",
              "شمارش‌های پاسخِ نوشتن ذخیره نمی‌شوند، پس این سطر از ستون‌های خود دفترچه خوانده می‌شود.",
            ),
          )}</p>
        </div>`;
    return `${justApplied === null ? "" : `<p class="cp-register-notice" data-up-receipt-id>${esc(
      say("Applied", "ثبت شد"),
    )}: <code>${esc(justApplied.run_id)}</code> · ${esc(
      say("data date now", "تاریخ دادهٔ کنونی"),
    )} ${esc(justApplied.applied?.data_date_moved_to ?? justApplied.new_data_date)}</p>`}
      <p data-up-runs-count>${runs.count} ${esc(say("runs for", "اجرا برای"))} ${esc(runs.scope.project_id)}</p>
      <table class="cp-admin-table" data-up-runs><thead>${head}</thead><tbody>${body_}</tbody></table>
      ${receiptBlock}
      <p class="cp-register-notice">${esc(
        state.catalogue?.immutability
          ?? say("A run is never edited: a corrected run is a new run.", "اجرا ویرایش نمی‌شود: اجرای اصلاحی اجرای تازه است."),
      )}</p>`;
  }

  function render(): void {
    if (state.status === "loading") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(
        say("Update Progress", "به‌روزرسانی پیشرفت"),
      )}</strong></div><div class="cp-calendar-empty" role="status">${esc(
        say("Reading the project's data date…", "در حال خواندن تاریخ دادهٔ پروژه…"),
      )}</div>`;
      return;
    }
    if (state.status === "error") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${esc(
        say("Update Progress", "به‌روزرسانی پیشرفت"),
      )}</strong><button type="button" data-up-action="reload">${esc(
        say("Refresh", "به‌روزرسانی"),
      )}</button></div><div class="cp-calendar-empty" role="alert">${esc(
        say("Update Progress could not be read", "خواندن به‌روزرسانی پیشرفت ناموفق بود"),
      )} (${esc(state.errorCode ?? "unknown")})</div>`;
      return;
    }
    const content = state.tab === "activities" ? renderScope() : state.tab === "plan" ? renderPlan() : renderRuns();
    host.innerHTML = `${renderToolbar()}
      ${renderTabs()}
      <div class="cp-admin-body" data-up-body data-up-active-tab="${state.tab}" data-can-apply="${canRecord}" data-confirming="${state.confirming}" data-selected-ids="${esc(selection.join(","))}">${content}</div>
      ${state.notice ? `<p class="cp-calendar-notice" data-up-notice data-state="${state.notice.kind}" role="status">${esc(state.notice.message)}</p>` : ""}`;
  }

  // -- events -------------------------------------------------------------

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest<HTMLElement>("[data-up-tab]")?.dataset.upTab as UpdateProgressTab | undefined;
    if (tab) {
      state.tab = tab;
      state.notice = null;
      if (tab === "runs") void readRuns().then(render);
      else render();
      return;
    }
    const element = target.closest<HTMLElement>("[data-up-action]");
    const action = element?.dataset.upAction;
    if (action === "reload") {
      void loadAll();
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
      state.tab = "runs";
      void openReceipt(element?.dataset.runId ?? "");
      return;
    }
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    if (target.matches("[data-up-date]")) {
      const value = (target as HTMLInputElement).value || null;
      state.newDataDate = value;
      state.confirming = false;
      state.plan = null;
      void refreshCounts().then(render);
      return;
    }
    if (target.matches("[data-up-scope-mode]")) {
      const mode = updateProgressScopeMode((target as HTMLInputElement).value);
      if (mode === null) return;
      state.scopeMode = mode;
      state.confirming = false;
      state.plan = null;
      render();
      return;
    }
    if (target.matches("[data-up-recalculate]")) {
      const mode = updateProgressRecalculateMode((target as HTMLSelectElement).value);
      if (mode === null) return;
      state.recalculateMode = mode;
      state.confirming = false;
      state.plan = null;
      render();
    }
  });

  void loadAll();
}

/**
 * Open the same window as a modal. The frame carries the shared `.cp-modal-register` scope so a
 * `<dialog>` appended to `document.body` still reaches the rules that used to live only under
 * `.cp-p6`; the window itself owns none of that styling.
 */
export function mountWorkspaceUpdateProgressDialog(
  options: UpdateProgressPageOptions & { onClosed?: () => void },
): void {
  document
    .querySelectorAll<HTMLElement>("[data-update-progress-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-update-progress-dialog cp-modal-register";
  dialog.dataset.updateProgressDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-update-progress-heading");
  const body = document.createElement("div");
  body.dataset.updateProgressHost = "";
  const footer = document.createElement("div");
  footer.className = "cp-dialog-buttons";
  const closeLabel = translateWorkspaceUiText(options.locale as never, "Close", "بستن");
  footer.innerHTML = `<button type="button" data-up-action="close-dialog">${esc(closeLabel)}</button>`;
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
    if ((event.target as HTMLElement).closest("[data-up-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  mountWorkspaceUpdateProgressPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
