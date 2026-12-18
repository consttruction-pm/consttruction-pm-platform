/**
 * The Top Down Estimation window (Help v26 Ch.11 procedure, Ch.14 dialog boxes).
 *
 * This module is a reader. Every number it paints — Estimated Units under the Function Point
 * method, Adjusted Units, the two-level distribution, the weights an element carries, the UFP and
 * TDI legs of a function point count — arrives from `p6-top-down-estimation.v1`
 * (`top-down-estimation-api.ts`) and is copied through untouched. Nothing here adds, multiplies or
 * rounds: Help's own arithmetic ("Adjusted Units = Units * Adjustment %", "VAF =0.65 + (0.01 *
 * Total Degree of Influence (TDI))", "Estimated Units is the product of the Final Adjusted Function
 * Point Count and the Average Productivity value") belongs to the engine that answers `POST /plan`
 * and `POST /function-points`, and a second implementation in the browser would be a second answer
 * to give.
 *
 * Help basis (Oracle Primavera P6 Professional Help v26, G57535-02):
 *   - Ch.11 "Performing top-down estimations using prior experience", printed "Page 28 of 31":
 *     Tools > Top Down Estimation, choose labor or nonlabor, "In the WBS field, click the Browse
 *     button to select the WBS element whose activities you want to estimate. Click Select", the
 *     Resource field the same way, Choose Prior Experience, "Enter the estimate in the Estimated
 *     Units field", "Mark the Apply adjustment checkbox … Type the adjustment percentage", "Click
 *     Save As … Type a name and any assumptions and notes about the estimate, then click Save",
 *     "Click apply … Click Yes when prompted to confirm".
 *   - Ch.11 function points, printed "Page 28 of 31" and "Page 29 of 31": "Choose Function Point,
 *     then click Function Points", the Data and Transactions box, the System Characteristics box
 *     ("Select a value for all system characteristics, then click Close"), "Type the average
 *     productive value (function points/person month), then click Close."
 *   - Ch.11 "Applying Saved Top-Down Estimations To a Project", printed "Page 29 of 31": "P6
 *     Professional also maintains a history of saved top-down estimations"; Click History, select the
 *     estimate, click Apply; and the one privilege the whole window answers to, "Add/Edit Activities
 *     Except Relationships".
 *   - Ch.11 overview, printed "Page 27 of 31": the scope rule this window shows rather than enforces
 *     silently ("Completed activities, that is activities with remaining units equal to zero, are not
 *     affected by top-down estimation") and "Top-down estimations do not affect project expenses."
 *   - Ch.14 "Top Down Estimation dialog box", printed "Page 176 of 187" and "Page 177 of 187": the
 *     three groups (Resource Units to Estimate / Activities to Estimate / Estimation Method), their
 *     fields, and the four buttons Close, Apply, Save As, History.
 *   - Ch.14 "Function Point Estimation dialog box" and its two sub-boxes, printed "Page 69 of 187"
 *     and "Page 70 of 187", including "Clear: Clears all displayed values" and the Value Description
 *     section.
 *   - Ch.14 "General tab", "Detail tab" and "Assumptions and Notes tab - Estimation History dialog
 *     box": the three tabs of the History window and the fields each one names.
 *
 * Two things are declared rather than hidden, because the reference product leaves CUBI no
 * documented place for them:
 *   - Material. Ch.14 lists two radios ("Estimate Labor", "Estimate Nonlabor") while Ch.11 reaches
 *     material through the Resource field ("You must select material resources individually because
 *     their units of measure may differ", printed "Page 27 of 31"). The window offers the class the
 *     catalogue names and says so on the pane ([data-td-material-note]).
 *   - Estimated weights. Ch.11 makes them a precondition ("you must first assign estimation weights
 *     to WBS elements and activities", printed "Page 27 of 31"), while Ch.14's "More information
 *     about removed fields" lists Estimated Weight among the fields "removed as selections from the
 *     Columns dialog box" (printed "Page 103 of 187"), so no Help-documented surface assigns them.
 *     The Weights tab is CUBI's surface for that precondition — a pane of this window, not a claim
 *     about a P6 column.
 *
 * A Calculate click in the Function Point Estimation box answers both legs at once, because the
 * engine needs the counterpart to report the Final Adjusted Function Point Count. The leg that was
 * not calculated this time is sent as the field holds it — 0 while blank — and the box prints the
 * server's own `ufp_source` / `tdi_source` next to the values so an assumed 0 is visible rather than
 * passed off as the user's number.
 */
import type { ApiTransport, ProjectContext } from "./client.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  applySavedTopDownEstimate,
  applyTopDownEstimate,
  calculateTopDownFunctionPoints,
  deleteTopDownWeight,
  listTopDownHistory,
  loadTopDownCatalogue,
  loadTopDownRow,
  loadTopDownWeights,
  openTopDownEstimate,
  planTopDownEstimate,
  putTopDownWeights,
  saveTopDownEstimate,
  topDownEstimateBody,
  topDownMethodValue,
  topDownMissingField,
  topDownPlanIsCurrent,
  topDownResourceClassValue,
  topDownWeightScopeKind,
  topDownWeightsBody,
  topDownWrittenIds,
} from "./top-down-estimation-api.js";
import type {
  TopDownCatalogue,
  TopDownEstimateBody,
  TopDownEstimateRecord,
  TopDownFunctionPointRow,
  TopDownFunctionPoints,
  TopDownHistory,
  TopDownMethod,
  TopDownPlanAnswer,
  TopDownReceipt,
  TopDownResourceClass,
  TopDownRow,
  TopDownWeightRow,
  TopDownWeightScopeKind,
  TopDownWeights,
} from "./top-down-estimation-api.js";

export { TOP_DOWN_ESTIMATION_API_VERSION, topDownEstimationPath } from "./top-down-estimation-api.js";

export type TopDownTab = "estimate" | "weights";

export type TopDownHistoryTab = "general" | "detail" | "assumptions";

export type TopDownDialogOptions = {
  transport: ApiTransport;
  /** Ch.11 acts on the project that is open: "Click apply to perform top-down estimation." */
  context: ProjectContext;
  locale: string;
  /** Help's one box for this window: a reader sees the estimate, never Apply or Save As. */
  canRecord: boolean;
  projectName?: string;
  /** An apply rewrites the remaining units the workspace is showing. */
  onApplied?: () => void;
};

/** What the Function Point Estimation box hands back to the estimate it belongs to. */
export type TopDownFunctionPointEntry = {
  ufp: string;
  tdi: string;
  averageProductivity: string;
};

/** The window's controls, which are also the one body the router reads. */
export type TopDownControls = {
  method: TopDownMethod;
  resourceClass: TopDownResourceClass;
  wbsId: string;
  resourceId: string | null;
  units: string;
  applyAdjustment: boolean;
  adjustmentPercent: string;
  functionPoints: TopDownFunctionPointEntry | null;
};

type Notice = { kind: "ok" | "warn" | "error"; message: string };

type RouterError = {
  code: string;
  message_key: string;
  retryable: boolean;
  details?: Record<string, unknown>;
};

type State = {
  status: "loading" | "ready" | "error";
  errorCode: string | null;
  tab: TopDownTab;
  row: TopDownRow | null;
  catalogue: TopDownCatalogue | null;
  weights: TopDownWeights | null;
  weightDraft: Record<string, string>;
  resourceClass: TopDownResourceClass;
  wbsId: string;
  resourceId: string | null;
  units: string;
  method: TopDownMethod;
  functionPoints: TopDownFunctionPointEntry | null;
  applyAdjustment: boolean;
  adjustmentPercent: string;
  browsing: "none" | "wbs" | "resource";
  plan: TopDownPlanAnswer | null;
  planning: boolean;
  busy: boolean;
  confirming: boolean;
  receipt: TopDownReceipt | null;
  notice: Notice | null;
};

export function topDownWeightKey(scopeKind: TopDownWeightScopeKind, scopeId: string): string {
  return `${scopeKind}:${scopeId}`;
}

/**
 * The rows a Store click sends: the draft as typed, keyed back to the register's own scope.
 *
 * A blank box is left out rather than sent as zero, because zero is a weight the engine would
 * honour and a blank is a row the user never touched.
 */
export function topDownWeightRows(
  draft: Record<string, string>,
): { scopeKind: TopDownWeightScopeKind; scopeId: string; weight: string }[] {
  const rows: { scopeKind: TopDownWeightScopeKind; scopeId: string; weight: string }[] = [];
  for (const [key, weight] of Object.entries(draft)) {
    const trimmed = weight.trim();
    if (trimmed.length === 0) continue;
    const split = key.indexOf(":");
    if (split < 0) continue;
    const scopeKind = topDownWeightScopeKind(key.slice(0, split));
    if (scopeKind === null) continue;
    rows.push({ scopeKind, scopeId: key.slice(split + 1), weight: trimmed });
  }
  return rows;
}

/**
 * What one Apply will write, in the server's own numbers, named before it happens.
 *
 * Help Ch.11 step 9 asks for a Yes "when prompted to confirm that you want to apply a top-down
 * estimate to the project"; these are the lines that prompt names. The cost sentence is the wire's,
 * not a conclusion drawn here.
 */
export function topDownConfirmationLines(
  view: {
    body: TopDownEstimateBody;
    plan: TopDownPlanAnswer | null;
    wbsLabel: string;
    resourceLabel: string | null;
    projectName: string;
  },
  say: (english: string, persian: string) => string,
): string[] {
  const echo = view.plan?.estimate ?? null;
  const plan = view.plan?.plan ?? null;
  const units = echo === null ? String(view.body.units ?? "") : echo.adjusted_units;
  const methodLine = view.body.method === "function_point"
    ? say("Function Point", "نقطهٔ عملکرد")
    : say("Prior Experience", "سابقه/تجربه پیشین");
  const counts = plan === null
    ? ""
    : ` · ${say("activities", "فعالیت‌ها")}: ${plan.activities}`
      + ` · ${say("assignments", "تخصیص‌ها")}: ${plan.rows.length}`
      + ` · ${say("not affected", "بدون تغییر")}: ${plan.excluded.length}`;
  const adjustment = echo !== null && echo.apply_adjustment
    ? ` · ${say("adjustment", "تعدیل")}: ${echo.adjustment_percent ?? ""}%`
    : "";
  return [
    `${view.projectName}: ${view.wbsLabel}`
      + `${view.resourceLabel === null ? "" : ` / ${view.resourceLabel}`}`
      + ` (${methodLine} · ${view.body.resource_class})`,
    `${say("Adjusted Units", "واحدهای تعدیل‌شده")}: ${units}${counts}${adjustment}`,
    say(
      "Remaining units are rewritten for not-started and in-progress activities only; project expenses are not touched.",
      "واحدهای باقی‌مانده فقط برای فعالیت‌های شروع‌نشده و در جریان بازنویسی می‌شوند؛ هزینه‌های پروژه دست‌نخورده می‌ماند.",
    ),
  ];
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** A number the server sent, printed as the server sent it. */
function show(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

export function mountWorkspaceTopDownEstimationPage(
  host: HTMLElement,
  options: TopDownDialogOptions,
): void {
  const locale = options.locale;
  const hostRoot = host;
  // The window paints into its own layer while the sub-dialogs mount beside it. Writing straight
  // into the host erased any open dialog on the next render, so Ch.11's History Apply destroyed the
  // very dialog whose receipt it had just written.
  const surface = document.createElement("div");
  surface.dataset.topDownSurface = "";
  hostRoot.append(surface);
  const say = (english: string, persian: string): string =>
    translateWorkspaceUiText(locale as never, english, persian);
  const serverLabel = (english: string, persian: string): string =>
    (locale.split("-")[0].toLowerCase() === "fa" ? persian : english) || english;

  const state: State = {
    status: "loading",
    errorCode: null,
    tab: "estimate",
    row: null,
    catalogue: null,
    weights: null,
    weightDraft: {},
    resourceClass: "labor",
    wbsId: "",
    resourceId: null,
    units: "",
    method: "prior_experience",
    functionPoints: null,
    applyAdjustment: false,
    adjustmentPercent: "",
    browsing: "none",
    plan: null,
    planning: false,
    busy: false,
    confirming: false,
    receipt: null,
    notice: null,
  };

  surface.innerHTML = `<div class="cp-calendar-empty" role="status">${esc(
    say("Reading the project's WBS, resources and weights…", "در حال خواندن WBS، منابع و وزن‌های پروژه…"),
  )}</div>`;

  // -- helpers -------------------------------------------------------------

  const controls = (): TopDownControls => ({
    method: state.method,
    resourceClass: state.resourceClass,
    wbsId: state.wbsId,
    resourceId: state.resourceId,
    units: state.units,
    applyAdjustment: state.applyAdjustment,
    adjustmentPercent: state.adjustmentPercent,
    functionPoints: state.functionPoints,
  });

  const body = (): TopDownEstimateBody => topDownEstimateBody(controls());

  const wbsOption = () => state.row?.wbs_options.find((entry) => entry.wbs_id === state.wbsId) ?? null;

  const wbsLabel = (): string => {
    const wbs = wbsOption();
    return wbs === null ? state.wbsId : `${wbs.code} ${wbs.name}`;
  };

  const resourceOption = () =>
    state.row?.resource_options.find((entry) => entry.resource_id === state.resourceId) ?? null;

  const resourceLabel = (): string | null => {
    if (state.resourceId === null) return null;
    return resourceOption()?.name ?? state.resourceId;
  };

  const writeHint = (): string =>
    state.row === null
      ? say("The estimate has not been read yet.", "تخمین هنوز خوانده نشده است.")
      : `${say("Requires the privilege", "نیازمند دسترسی")} ${state.row.privilege.key}`;

  const setNotice = (kind: Notice["kind"], message: string): void => {
    state.notice = { kind, message };
  };

  /**
   * Every refusal the router answers carries a code and, sometimes, named details.
   *
   * The details are the actionable half of the answer, so they are printed rather than dropped.
   * ESTIMATION_WEIGHT_MISSING exists to name the scopes that were never weighted (top_down_
   * estimation.py:669-682), and TOP_DOWN_UNKNOWN_WEIGHT_TARGET names the targets it refused; an
   * operator shown only the code has nothing to type into the Weights tab, and Help's quoted
   * sentence is the reason the refusal is worth reading at all.
   */
  const describeError = (error: RouterError): string => {
    const detail = error.details ?? {};
    const names = (key: string): string[] =>
      Array.isArray(detail[key]) ? (detail[key] as unknown[]).map(String) : [];
    const parts = [error.code];
    const missing = names("missing");
    if (missing.length > 0) parts.push(`${say("missing", "وارد نشده")}: ${missing.join(", ")}`);
    if (typeof detail.field === "string") parts.push(`${say("field", "فیلد")}: ${detail.field}`);
    const fields = names("fields");
    if (fields.length > 0) parts.push(`${say("unknown field", "فیلد ناشناخته")}: ${fields.join(", ")}`);
    const ids = names("ids");
    if (ids.length > 0) parts.push(`${say("unweighted", "بدون وزن")}: ${ids.join(", ")}`);
    const targets = Array.isArray(detail.targets) ? (detail.targets as unknown[]) : [];
    if (targets.length > 0) {
      parts.push(
        `${say("unknown target", "هدف ناشناخته")}: ${targets
          .map((target) => {
            const row = (target ?? {}) as Record<string, unknown>;
            return `${String(row.scope_kind ?? "")} ${String(row.scope_id ?? "")}`.trim();
          })
          .filter((text) => text.length > 0)
          .join(", ")}`,
      );
    }
    if (typeof detail.level === "string") parts.push(detail.level);
    if (typeof detail.estimation_id === "string") parts.push(detail.estimation_id);
    if (typeof detail.help === "string") parts.push(detail.help);
    if (error.retryable) parts.push(say("retry", "تلاش دوباره"));
    return parts.join(" · ");
  };

  // -- reads ---------------------------------------------------------------

  async function loadAll(): Promise<void> {
    state.status = "loading";
    state.errorCode = null;
    render();
    const [row, catalogue] = await Promise.all([
      loadTopDownRow(options.transport, options.context, {
        wbsId: state.wbsId.length > 0 ? state.wbsId : null,
        resourceId: state.resourceId,
      }),
      loadTopDownCatalogue(options.transport, options.context),
    ]);
    if (!row.ok) {
      state.status = "error";
      state.errorCode = row.error.code;
      setNotice("error", describeError(row.error as RouterError));
      render();
      return;
    }
    if (!catalogue.ok) {
      state.status = "error";
      state.errorCode = catalogue.error.code;
      setNotice("error", describeError(catalogue.error as RouterError));
      render();
      return;
    }
    state.row = row.data;
    state.catalogue = catalogue.data;
    if (state.wbsId.length === 0) state.wbsId = row.data.selected_wbs.wbs_id;
    const classes = catalogue.data.resource_classes.map((entry) => entry.key);
    if (!classes.includes(state.resourceClass) && classes.includes("labor")) {
      state.resourceClass = "labor";
    }
    if (state.method === "function_point" && !row.data.methods.includes("function_point")) {
      state.method = "prior_experience";
    }
    state.status = "ready";
    render();
    void refreshPlan();
  }

  /**
   * The distribution the controls now describe.
   *
   * The router answers this without storing anything, which is how Estimated Units under the
   * Function Point method and Adjusted Units can be painted as the server's numbers instead of the
   * browser's guess.
   */
  let planToken = 0;
  async function refreshPlan(): Promise<void> {
    if (state.status !== "ready") return;
    const token = ++planToken;
    state.plan = null;
    if (topDownMissingField(controls()) !== null) {
      render();
      return;
    }
    state.planning = true;
    render();
    const result = await planTopDownEstimate(options.transport, options.context, body());
    if (token !== planToken) return;
    state.planning = false;
    if (!result.ok) {
      setNotice("warn", describeError(result.error as RouterError));
      render();
      return;
    }
    state.plan = result.data;
    render();
  }

  async function readWeights(): Promise<void> {
    const result = await loadTopDownWeights(options.transport, options.context);
    if (!result.ok) {
      setNotice("error", describeError(result.error as RouterError));
      state.weights = null;
      render();
      return;
    }
    state.weights = result.data;
    const draft: Record<string, string> = {};
    for (const row of result.data.weights) {
      draft[topDownWeightKey(row.scope_kind, row.scope_id)] = row.weight;
    }
    state.weightDraft = draft;
    render();
  }

  /** The row document carries the recorded-weight counts the Weights pane prints. */
  async function reloadRow(): Promise<void> {
    const result = await loadTopDownRow(options.transport, options.context, {
      wbsId: state.wbsId.length > 0 ? state.wbsId : null,
      resourceId: state.resourceId,
    });
    if (!result.ok) {
      setNotice("error", describeError(result.error as RouterError));
      render();
      return;
    }
    state.row = result.data;
    render();
    void refreshPlan();
  }

  // -- writes --------------------------------------------------------------

  async function storeWeights(): Promise<void> {
    const rows = topDownWeightRows(state.weightDraft);
    if (rows.length === 0) {
      setNotice("warn", say(
        "Type a weight before storing it; a blank box is not a weight.",
        "پیش از ذخیره، وزن را وارد کنید؛ کادر خالی وزن نیست.",
      ));
      render();
      return;
    }
    state.busy = true;
    render();
    const result = await putTopDownWeights(options.transport, options.context, rows);
    state.busy = false;
    if (!result.ok) {
      setNotice("error", describeError(result.error as RouterError));
      render();
      return;
    }
    setNotice("ok", `${say("Stored", "ذخیره شد")}: ${result.data.updated}`);
    render();
    await readWeights();
    void reloadRow();
  }

  async function forgetWeight(row: TopDownWeightRow): Promise<void> {
    state.busy = true;
    render();
    const result = await deleteTopDownWeight(options.transport, options.context, {
      scopeId: row.scope_id,
      scopeKind: row.scope_kind,
    });
    state.busy = false;
    if (!result.ok) {
      setNotice("error", describeError(result.error as RouterError));
      render();
      return;
    }
    delete state.weightDraft[topDownWeightKey(row.scope_kind, row.scope_id)];
    setNotice("ok", `${say("Removed weight", "وزن حذف شد")}: ${row.scope_id}`);
    render();
    await readWeights();
    void reloadRow();
  }

  function controlsChanged(): void {
    state.confirming = false;
    state.receipt = null;
    void refreshPlan();
  }

  async function doApply(): Promise<void> {
    const missing = topDownMissingField(controls());
    if (missing !== null) {
      setNotice("error", `${say("Missing", "وارد نشده")}: ${missing}`);
      render();
      return;
    }
    if (state.plan === null || !topDownPlanIsCurrent(state.plan, body())) {
      setNotice("warn", say(
        "The controls changed since the last read; the distribution is read again before Apply.",
        "کنترل‌ها پس از آخرین خواندن تغییر کرده‌اند؛ پیش از Apply دوباره توزیع خوانده می‌شود.",
      ));
      render();
      await refreshPlan();
      if (state.plan === null) return;
    }
    if (!state.confirming) {
      state.confirming = true;
      render();
      return;
    }
    state.confirming = false;
    state.busy = true;
    render();
    const result = await applyTopDownEstimate(options.transport, options.context, {
      ...body(),
      confirm: "yes",
    });
    state.busy = false;
    if (!result.ok) {
      setNotice("error", describeError(result.error as RouterError));
      render();
      return;
    }
    state.receipt = result.data;
    setNotice("ok", `${say("Applied", "ثبت شد")}: ${result.data.assignments_updated}`);
    render();
    options.onApplied?.();
    void reloadRow();
  }

  function openSaveDialog(): void {
    const missing = topDownMissingField(controls());
    if (missing !== null) {
      setNotice("error", `${say("Missing", "وارد نشده")}: ${missing}`);
      render();
      return;
    }
    mountTopDownSaveDialog(hostRoot, {
      transport: options.transport,
      context: options.context,
      estimate: body(),
      defaultName: `${wbsLabel()} · ${state.resourceClass}`,
      say,
      onSaved: (record) => {
        state.receipt = null;
        state.confirming = false;
        setNotice("ok", `${say("Saved as", "ذخیره شد با نام")} ${record.name} · ${record.estimation_id}`);
        render();
      },
      onError: (message) => {
        setNotice("error", message);
        render();
      },
      onClose: () => {
        void reloadRow();
      },
    });
  }

  function openHistoryDialog(): void {
    mountTopDownHistoryDialog(hostRoot, {
      transport: options.transport,
      context: options.context,
      canRecord: options.canRecord,
      writeHint: writeHint(),
      say,
      onApplied: () => {
        state.receipt = null;
        state.confirming = false;
        render();
        options.onApplied?.();
      },
      onError: (message) => {
        setNotice("error", message);
        render();
      },
    });
  }

  function openFunctionPointsDialog(): void {
    mountTopDownFunctionPointsDialog(hostRoot, {
      transport: options.transport,
      context: options.context,
      catalogue: state.catalogue,
      initial: state.functionPoints,
      say,
      describe: describeError,
      onAccepted: (entry) => {
        state.functionPoints = entry;
        setNotice("ok", `${say("Function Point values", "مقادیر نقطهٔ عملکرد")}: UFP ${entry.ufp}`
          + ` · TDI ${entry.tdi} · ${say("productivity", "بهره‌وری")} ${entry.averageProductivity}`);
        controlsChanged();
      },
    });
  }

  // -- render --------------------------------------------------------------

  function classRadio(key: TopDownResourceClass, labelEn: string, labelFa: string): string {
    return `<label><input type="radio" name="td-class" data-td-class value="${key}" ${
      state.resourceClass === key ? "checked" : ""
    } ${state.busy ? "disabled" : ""} />${esc(serverLabel(labelEn, labelFa))}</label>`;
  }

  function methodRadio(key: TopDownMethod, disabled: boolean): string {
    const entry = state.catalogue?.methods.find((item) => item.key === key);
    const label = entry === undefined
      ? [key === "prior_experience" ? "Prior Experience" : "Function Point",
        key === "prior_experience" ? "سابقه/تجربه پیشین" : "نقطهٔ عملکرد"]
      : [entry.label_en, entry.label_fa];
    return `<label><input type="radio" name="td-method" data-td-method value="${key}" ${
      state.method === key ? "checked" : ""
    } ${disabled || state.busy ? "disabled" : ""} />${esc(serverLabel(label[0], label[1]))}</label>`;
  }

  function renderTabs(): string {
    const tabs: [TopDownTab, string, string][] = [
      ["estimate", "Top Down Estimation", "تخمین بالا به پایین"],
      ["weights", "Estimated Weights", "وزن‌های تخمین"],
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        ([key, en, persian]) =>
          `<button type="button" role="tab" data-td-tab="${key}" aria-selected="${state.tab === key}">${esc(
            say(en, persian),
          )}</button>`,
      )
      .join("")}<button type="button" class="cp-register-tool" data-td-action="reload">${esc(
        say("Refresh", "به‌روزرسانی"),
      )}</button></div>`;
  }

  function renderEstimate(): string {
    const row = state.row;
    const catalogue = state.catalogue;
    const plan = state.plan?.plan ?? null;
    const echo = state.plan?.estimate ?? null;
    const materialClass = catalogue?.resource_classes.find((entry) => entry.key === "material");
    const fpRow: TopDownFunctionPointRow | null = echo?.function_points ?? null;
    const unitsField = state.method === "prior_experience"
      ? `<label>${esc(say("Estimated Units", "واحدهای تخمینی"))}<input type="text" inputmode="decimal"`
        + ` data-td-units value="${esc(state.units)}" placeholder="0.00" ${state.busy ? "disabled" : ""} /></label>`
      : `<p data-td-units-answer>${esc(say("Estimated Units", "واحدهای تخمینی"))}: <strong>${esc(
        show(fpRow?.estimated_units ?? null),
      )}</strong> ${esc(say(
        "— the product of the final adjusted function point count and the average productivity, answered by the server.",
        "— حاصل شمار نهایی نقاط عملکرد تعدیل‌شده در بهره‌وری میانگین؛ پاسخ خود سرویس.",
      ))}</p>`;
    return `<div class="cp-dialog-grid" data-td-estimate>
        <fieldset data-td-group="units">
          <legend>${esc(say("Resource Units to Estimate", "واحدهای منبع برای تخمین"))}</legend>
          ${classRadio("labor", "Estimate Labor", "تخمین نیروی انسانی")}
          ${classRadio("nonlabor", "Estimate Nonlabor", "تخمین غیرنیروی انسانی")}
          ${materialClass === undefined ? "" : classRadio("material", materialClass.label_en, materialClass.label_fa)}
          ${state.resourceClass === "material"
            ? `<p class="cp-register-notice" data-td-material-note>${esc(say(
              "Ch.14 lists Estimate Labor and Estimate Nonlabor; Ch.11 reaches material through the Resource field, so the material resource has to be selected here.",
              "فصل ۱۴ فقط «تخمین نیروی انسانی» و «تخمین غیرنیروی انسانی» را فهرست می‌کند؛ فصل ۱۱ منبع مصالحه را از فیلد Resource انتخاب می‌کند، پس منبع مصالح را اینجا انتخاب کنید.",
            ))}</p>`
            : ""}
        </fieldset>
        <fieldset data-td-group="activities">
          <legend>${esc(say("Activities to Estimate", "فعالیت‌های مورد تخمین"))}</legend>
          <label>${esc(say("WBS", "عنصر WBS"))}<input type="text" readonly data-td-wbs value="${esc(
            wbsLabel(),
          )}" /></label>
          <button type="button" data-td-action="browse-wbs" ${state.busy ? "disabled" : ""}>${esc(
            say("Browse", "مرور"),
          )}</button>
          <p data-td-total-activities>${esc(say("Total Activities", "شمار کل فعالیت‌ها"))}: ${esc(
            show(row?.selected_wbs.total_activities ?? null),
          )} · ${esc(say("elements in scope", "عناصر در دامنه"))}: ${esc(
            show(row?.selected_wbs.elements_in_scope ?? null),
          )} · ${esc(say("eligible", "شایست"))}: ${esc(show(row?.eligible_activities ?? null))}</p>
          <label>${esc(say("Resource", "منبع"))}<input type="text" readonly data-td-resource value="${esc(
            resourceLabel() ?? say("(none)", "(هیچ)"),
          )}" /></label>
          <button type="button" data-td-action="browse-resource" ${state.busy ? "disabled" : ""}>${esc(
            say("Browse", "مرور"),
          )}</button>
          <p data-td-current-units>${esc(say("Current Units", "واحدهای کنونی"))}: ${esc(
            show(row?.current_units ?? null),
          )}${Object.entries(row?.units_by_class ?? {}).length === 0 ? "" : ` · ${esc(
            say("by class", "به تفکیک کلاس"),
          )}: ${esc(Object.entries(row?.units_by_class ?? {}).map(([key, value]) => `${key} ${value}`).join(" / "))}`}</p>
          ${state.browsing === "wbs" ? renderWbsBrowse() : ""}
          ${state.browsing === "resource" ? renderResourceBrowse() : ""}
        </fieldset>
        <fieldset data-td-group="method">
          <legend>${esc(say("Estimation Method", "روش تخمین"))}</legend>
          ${methodRadio("prior_experience", false)}
          ${methodRadio("function_point", !(row?.methods.includes("function_point") ?? false))}
          ${unitsField}
          <button type="button" data-td-action="function-points" ${
  state.method === "function_point" && !state.busy ? "" : "disabled"
}>${esc(say("Function Points", "نقاط عملکرد"))}</button>
          <label><input type="checkbox" data-td-adjust ${state.applyAdjustment ? "checked" : ""} ${
  state.busy ? "disabled" : ""
} />${esc(say("Apply adjustment", "اعمال تعدیل"))}</label>
          <label>${esc(say("Adjustment %", "درصد تعدیل"))}<input type="text" inputmode="decimal" data-td-adjustment`
            + ` value="${esc(state.adjustmentPercent)}" placeholder="0" ${
  state.applyAdjustment && !state.busy ? "" : "disabled"
} /></label>
          <p data-td-adjusted>${esc(say("Adjusted Units", "واحدهای تعدیل‌شده"))}: <strong>${esc(
    show(echo?.adjusted_units ?? null),
  )}</strong>${fpRow === null ? "" : ` · ${esc(say("final adjusted FP count", "نقاط عملکرد تعدیل‌شده"))}: ${
    esc(show(fpRow.final_adjusted_function_points))} · VAF ${esc(show(fpRow.value_adjustment_factor))}`}</p>
        </fieldset>
      </div>
      ${renderPlanArea(plan)}
      ${renderConfirm()}
      ${renderReceipt()}`;
  }

  function renderWbsBrowse(): string {
    const options_ = state.row?.wbs_options ?? [];
    if (options_.length === 0) {
      return `<div class="cp-calendar-empty" data-td-wbs-browse>${esc(
        say("This project has no WBS elements to select.", "این پروژه عنصر WBS برای انتخاب ندارد."),
      )}</div>`;
    }
    const head = `<tr><th>${esc(say("Code", "کد"))}</th><th>${esc(say("Name", "نام"))}</th><th>${esc(
      say("Activities", "فعالیت‌ها"),
    )}</th><th>${esc(say("Estimated Weight", "وزن تخمین"))}</th><th></th></tr>`;
    const rows = options_
      .map(
        (entry) => `<tr data-td-wbs-row="${esc(entry.wbs_id)}">
          <td>${esc(entry.code)}</td>
          <td>${entry.is_root ? `${esc(entry.name)} (${esc(say("root", "ریشه"))})` : esc(entry.name)}</td>
          <td>${entry.activities}</td>
          <td>${esc(show(entry.weight))}</td>
          <td><button type="button" data-td-action="select-wbs" data-td-wbs-id="${esc(entry.wbs_id)}">${esc(
            say("Select", "انتخاب"),
          )}</button></td>
        </tr>`,
      )
      .join("");
    return `<table class="cp-admin-table" data-td-wbs-browse><thead>${head}</thead><tbody>${rows}</tbody></table>`;
  }

  function renderResourceBrowse(): string {
    const list = state.row?.resource_options ?? [];
    if (list.length === 0) {
      return `<div class="cp-calendar-empty" data-td-resource-browse>${esc(
        say("No resource is assigned in this project.", "در این پروژه منبعی تخصیص داده نشده است."),
      )}</div>`;
    }
    const head = `<tr><th>${esc(say("Name", "نام"))}</th><th>${esc(say("Type", "نوع"))}</th><th>${esc(
      say("Unit of Measure", "واحد اندازه"),
    )}</th><th></th></tr>`;
    const rows = list
      .map(
        (entry) => `<tr data-td-resource-row="${esc(entry.resource_id)}" data-td-resource-type="${esc(
          entry.resource_type,
        )}">
          <td>${esc(entry.name)}</td>
          <td>${esc(entry.resource_type)}</td>
          <td>${esc(show(entry.unit_of_measure))}</td>
          <td><button type="button" data-td-action="select-resource" data-td-resource-id="${esc(
            entry.resource_id,
          )}">${esc(say("Select", "انتخاب"))}</button></td>
        </tr>`,
      )
      .join("");
    return `<table class="cp-admin-table" data-td-resource-browse><thead>${head}</thead><tbody>${rows}</tbody></table>`;
  }

  function renderPlanArea(plan: TopDownPlanAnswer["plan"] | null): string {
    if (state.planning) {
      return `<div class="cp-calendar-empty" role="status" data-td-planning>${esc(
        say("Reading the distribution these controls describe…", "در حال خواندن توزیع این کنترل‌ها…"),
      )}</div>`;
    }
    if (plan === null) {
      return `<div class="cp-calendar-empty" data-td-plan>${esc(
        say(
          "Finish the WBS, the units and — for function points — the UFP, TDI and productivity values; the window then reads the distribution.",
          "عنصر WBS، واحدها و در روش نقطهٔ عملکرد مقادیر UFP و TDI و بهره‌وری را کامل کنید؛ پنجره سپس توزیع را می‌خواند.",
        ),
      )}</div>`;
    }
    const head = `<tr><th>${esc(say("Activity ID", "شناسهٔ فعالیت"))}</th><th>${esc(
      say("Resource", "منبع"),
    )}</th><th>${esc(say("Status", "وضعیت"))}</th><th>${esc(say("Before", "پیش"))}</th><th>${esc(
      say("After", "پس"),
    )}</th><th>${esc(say("Activity weight", "وزن فعالیت"))}</th><th>${esc(
      say("WBS weight", "وزن WBS"),
    )}</th><th>${esc(say("Split basis", "مبنای تقسیم"))}</th><th>${esc(say("Unit", "واحد"))}</th></tr>`;
    const rows = plan.rows
      .map(
        (entry) => `<tr data-td-plan-row="${esc(entry.assignment_id)}" data-td-activity="${esc(
          entry.activity_id,
        )}">
          <td>${esc(entry.activity_id)}</td>
          <td>${esc(entry.resource_id)}</td>
          <td>${esc(entry.status)}</td>
          <td>${esc(entry.remaining_units_before)}</td>
          <td>${esc(entry.remaining_units_after)}</td>
          <td>${esc(show(entry.estimated_weight))}</td>
          <td>${esc(show(entry.wbs_estimated_weight))}</td>
          <td>${esc(entry.assignment_split_basis)}${
  entry.remaining_units_source === "stored" ? "" : ` (${esc(entry.remaining_units_source)})`
}</td>
          <td>${esc(show(entry.unit))}</td>
        </tr>`,
      )
      .join("");
    const excluded = plan.excluded
      .map(
        (entry) => `<tr data-td-excluded-row="${esc(entry.activity_id)}" data-td-reason="${esc(entry.reason)}">
          <td>${esc(entry.activity_id)}</td>
          <td>${esc(entry.status)}</td>
          <td>${esc(entry.remaining_units)}</td>
          <td>${esc(entry.reason)}</td>
        </tr>`,
      )
      .join("");
    const rules = state.catalogue?.rules ?? {};
    return `<div data-td-plan>
        <p data-td-plan-totals>${esc(say("Total Units", "جمع واحدها"))}: ${esc(plan.total_units)} · ${esc(
          say("activities", "فعالیت‌ها"),
        )}: ${plan.activities} · ${say("assignments", "تخصیص‌ها")}: ${plan.rows.length} · ${esc(
          say("not affected", "بدون تغییر"),
        )}: ${plan.excluded.length} · ${esc(say("cost written", "هزینه نوشته شد"))}: ${
  plan.cost_written ? "yes" : "no"
}</p>
        ${plan.rows.length === 0
          ? `<div class="cp-calendar-empty">${esc(
            say("No assignment in this scope would be changed.", "هیچ تخصیصی در این دامنه تغییر نمی‌کند."),
          )}</div>`
          : `<table class="cp-admin-table" data-td-plan-table><thead>${head}</thead><tbody>${rows}</tbody></table>`}
        ${excluded.length === 0
          ? ""
          : `<details open data-td-exclusions><summary>${esc(
            say("Activities not affected", "فعالیت‌هایی که تغییر نمی‌کنند"),
          )}</summary><table class="cp-admin-table"><thead><tr><th>${esc(
            say("Activity ID", "شناسهٔ فعالیت"),
          )}</th><th>${esc(say("Status", "وضعیت"))}</th><th>${esc(
            say("Remaining Units", "واحدهای باقی‌مانده"),
          )}</th><th>${esc(say("Reason", "علت"))}</th></tr></thead><tbody>${excluded}</tbody></table></details>`}
        ${rules.expenses === undefined ? "" : `<p class="cp-register-notice" data-td-rule-expenses>${esc(
          rules.expenses,
        )}</p>`}
        ${rules.distribution === undefined ? "" : `<p class="cp-register-notice" data-td-rule-distribution>${esc(
          rules.distribution,
        )}</p>`}
      </div>`;
  }

  function renderConfirm(): string {
    if (!state.confirming) return "";
    const lines = topDownConfirmationLines(
      {
        body: body(),
        plan: state.plan,
        wbsLabel: wbsLabel(),
        resourceLabel: resourceLabel(),
        projectName: options.projectName ?? options.context.project_id,
      },
      say,
    );
    return `<p class="cp-register-notice" data-td-confirm>${lines
      .map((line) => `<span>${esc(line)}</span>`)
      .join("<br />")}</p>`;
  }

  function renderReceipt(): string {
    const receipt = state.receipt;
    if (receipt === null) return "";
    return `<div data-td-receipt="${esc(receipt.estimation_id)}" data-from-history="${receipt.from_history}">
        <p>${esc(say("Estimate", "تخمین"))} <code>${esc(receipt.estimation_id)}</code> · ${esc(receipt.name)}</p>
        <p data-td-receipt-counts>${esc(say("Activities updated", "فعالیت‌های به‌روز‌شده"))}: ${receipt.activities_updated} · ${esc(
          say("Assignments updated", "تخصیص‌های به‌روز‌شده"),
        )}: ${receipt.assignments_updated} · ${esc(say("Total Units", "جمع واحدها"))}: ${esc(
          receipt.total_units,
        )} · ${esc(say("applied", "ثبت"))} ${receipt.apply_count}×</p>
        <p data-td-receipt-ids>${esc(topDownWrittenIds(receipt).join(", ") || "—")}</p>
        <p class="cp-register-notice">${esc(receipt.cost_help)}</p>
        ${receipt.excluded.length === 0 ? "" : `<p class="cp-register-notice">${esc(
          say("not affected", "بدون تغییر"),
        )}: ${esc(receipt.excluded.map((entry) => `${entry.activity_id} (${entry.reason})`).join(", "))}</p>`}
      </div>`;
  }

  function renderWeights(): string {
    const row = state.row;
    const weights = state.weights;
    const storedWbs = new Map<string, TopDownWeightRow>();
    const storedActivity = new Map<string, TopDownWeightRow>();
    for (const entry of weights?.weights ?? []) {
      (entry.scope_kind === "wbs" ? storedWbs : storedActivity).set(entry.scope_id, entry);
    }
    const activityIds = new Map<string, string>();
    for (const entry of state.plan?.plan.rows ?? []) activityIds.set(entry.activity_id, entry.wbs_id);
    for (const entry of storedActivity.keys()) activityIds.set(entry, "");
    const weightOf = (kind: TopDownWeightScopeKind, id: string, listed: string | null): string =>
      state.weightDraft[topDownWeightKey(kind, id)]
        ?? listed
        ?? (kind === "wbs" ? storedWbs.get(id)?.weight : storedActivity.get(id)?.weight)
        ?? "";
    const line = (kind: TopDownWeightScopeKind, id: string, label: string, current: string): string =>
      `<tr data-td-weight-row="${esc(kind)}:${esc(id)}">
        <td>${esc(kind === "wbs" ? say("WBS", "عنصر WBS") : say("Activity", "فعالیت"))}</td>
        <td><code>${esc(id)}</code></td>
        <td>${esc(label)}</td>
        <td><input type="text" inputmode="decimal" data-td-weight-input data-td-weight-kind="${esc(
          kind,
        )}" data-td-weight-id="${esc(id)}" value="${esc(current)}" placeholder="${esc(
          say("none", "هیچ"),
        )}" ${options.canRecord && !state.busy ? "" : "disabled"} /></td>
        <td>${storedWbs.has(id) || storedActivity.has(id)
          ? `<button type="button" data-td-action="forget-weight" data-td-weight-kind="${esc(
            kind,
          )}" data-td-weight-id="${esc(id)}" ${options.canRecord && !state.busy ? "" : "disabled"}>${esc(
            say("Remove", "حذف"),
          )}</button>`
          : ""}</td>
      </tr>`;
    const rows = [
      ...(row?.wbs_options ?? []).map((entry) =>
        line(
          "wbs",
          entry.wbs_id,
          `${entry.code} ${entry.name} · ${entry.activities}`,
          weightOf("wbs", entry.wbs_id, entry.weight),
        )),
      ...[...activityIds.keys()].map((id) => line("activity", id, activityIds.get(id) ?? "", weightOf("activity", id, null))),
    ].join("");
    const recorded = row?.weights_recorded ?? { activity: 0, wbs: 0 };
    return `<div data-td-weights>
        <p class="cp-register-notice" data-td-weights-divergence>${esc(say(
          "Help Ch.11 makes estimated weights a precondition, while Ch.14 lists Estimated Weight among the fields removed from the Columns dialog box; this pane is CUBI's surface for that precondition.",
          "فصل ۱۱ وزن‌های تخمین را پیش‌شرط می‌داند، اما فصل ۱۴ «وزن تخمین» را در فهرست فیلدهای حذف‌شده از Columns می‌آورد؛ این صفحه همان پیش‌شرط را در CUBI فراهم می‌کند.",
        ))}</p>
        <p data-td-weights-counted>${esc(say("Recorded weights", "وزن‌های ثبت‌شده"))}: WBS ${recorded.wbs} · ${esc(
          say("activities", "فعالیت‌ها"),
        )} ${recorded.activity}</p>
        ${weights === null
          ? `<div class="cp-calendar-empty" role="status">${esc(
            say("Reading the weights register…", "در حال خواندن دفترچهٔ وزن‌ها…"),
          )}</div>`
          : ""}
        <table class="cp-admin-table" data-td-weights-table><thead><tr><th>${esc(
          say("Scope", "دامنه"),
        )}</th><th>${esc(say("ID", "شناسه"))}</th><th>${esc(say("Name", "نام"))}</th><th>${esc(
          say("Estimated Weight", "وزن تخمین"),
        )}</th><th></th></tr></thead><tbody>${rows}</tbody></table>
        ${weights?.help === undefined ? "" : `<p class="cp-register-notice" data-td-weights-help>${esc(
          weights.help,
        )}</p>`}
      </div>`;
  }

  function renderToolbar(): string {
    const row = state.row;
    return `<div class="cp-register-toolbar">
        <strong id="cp-top-down-heading" data-td-heading>${esc(
          say("Top Down Estimation", "تخمین بالا به پایین"),
        )}</strong>
        <span data-td-contract>${esc(row?.contract_version ?? "")}</span>
        ${row === null ? "" : `<span data-td-privilege="${esc(row.privilege.key)}">${esc(
          say("privilege", "دسترسی"),
        )}: ${esc(row.privilege.key)}</span>`}
        ${row === null ? "" : `<span data-td-methods>${esc(row.methods.join(", "))}</span>`}
      </div>`;
  }

  function renderFooter(): string {
    const applyReady = options.canRecord
      && !state.busy
      && state.plan !== null
      && topDownPlanIsCurrent(state.plan, body());
    const applyLabel = state.confirming
      ? say("Apply — confirm Yes", "Apply — تأیید با Yes")
      : say("Apply", "اعمال");
    return `<div class="cp-dialog-buttons" data-td-footer>
        <button type="button" data-td-action="close-dialog">${esc(say("Close", "بستن"))}</button>
        <button type="button" data-td-action="apply" ${applyReady ? "" : "disabled"} title="${esc(
          writeHint(),
        )}">${esc(applyLabel)}</button>
        ${state.confirming
          ? `<button type="button" data-td-action="cancel-confirm">${esc(say("Cancel", "لغو"))}</button>`
          : ""}
        <button type="button" data-td-action="save-as" ${
  options.canRecord && !state.busy ? "" : "disabled"
} title="${esc(writeHint())}">${esc(say("Save As", "ذخیره به‌عنوان"))}</button>
        <button type="button" data-td-action="history">${esc(say("History", "تاریخچه"))}</button>
        ${state.tab === "weights"
          ? `<button type="button" data-td-action="store-weights" ${
            options.canRecord && !state.busy ? "" : "disabled"
          } title="${esc(writeHint())}">${esc(say("Store Weights", "ذخیرهٔ وزن‌ها"))}</button>`
          : ""}
      </div>`;
  }

  function render(): void {
    if (state.status === "error") {
      surface.innerHTML = `${renderToolbar()}<div class="cp-calendar-empty" role="alert">${esc(
        say("Top Down Estimation could not be read", "خواندن تخمین بالا به پایین ناموفق بود"),
      )} (${esc(state.errorCode ?? "unknown")})</div>
        <div class="cp-dialog-buttons"><button type="button" data-td-action="reload">${esc(
          say("Refresh", "به‌روزرسانی"),
        )}</button></div>
        ${state.notice === null ? "" : `<p class="cp-calendar-notice" data-td-notice data-state="${state.notice.kind}" role="status">${esc(
          state.notice.message,
        )}</p>`}`;
      return;
    }
    const content = state.status === "loading"
      ? `<div class="cp-calendar-empty" role="status">${esc(
        say("Reading the project's WBS, resources and weights…", "در حال خواندن WBS، منابع و وزن‌های پروژه…"),
      )}</div>`
      : state.tab === "estimate" ? renderEstimate() : renderWeights();
    surface.innerHTML = `${renderToolbar()}
      ${renderTabs()}
      <div class="cp-admin-body" data-td-body data-td-active-tab="${state.tab}" data-can-write="${options.canRecord}" data-confirming="${state.confirming}" data-method="${state.method}" data-class="${state.resourceClass}" data-wbs="${esc(
        state.wbsId,
      )}" data-resource="${esc(state.resourceId ?? "")}">${content}</div>
      ${renderFooter()}
      ${state.notice === null ? "" : `<p class="cp-calendar-notice" data-td-notice data-state="${state.notice.kind}" role="status">${esc(
        state.notice.message,
      )}</p>`}`;
  }

  // -- events --------------------------------------------------------------

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest<HTMLElement>("[data-td-tab]")?.dataset.tdTab as TopDownTab | undefined;
    if (tab !== undefined && tab !== state.tab) {
      state.tab = tab;
      state.notice = null;
      if (tab === "weights") void readWeights();
      render();
      return;
    }
    const element = target.closest<HTMLElement>("[data-td-action]");
    const action = element?.dataset.tdAction;
    if (action === "reload") {
      void loadAll();
      return;
    }
    if (action === "browse-wbs") {
      state.browsing = state.browsing === "wbs" ? "none" : "wbs";
      render();
      return;
    }
    if (action === "browse-resource") {
      state.browsing = state.browsing === "resource" ? "none" : "resource";
      render();
      return;
    }
    if (action === "select-wbs") {
      const id = element?.dataset.tdWbsId ?? "";
      if (id.length === 0) return;
      state.wbsId = id;
      state.browsing = "none";
      state.confirming = false;
      state.receipt = null;
      void reloadRow();
      return;
    }
    if (action === "select-resource") {
      const id = element?.dataset.tdResourceId ?? "";
      state.resourceId = id.length === 0 ? null : id;
      state.browsing = "none";
      state.confirming = false;
      state.receipt = null;
      // Ch.11 reaches material through this field, so the class follows the chosen resource.
      const chosen = state.row?.resource_options.find((entry) => entry.resource_id === id);
      const classes = state.catalogue?.resource_classes.map((entry) => entry.key) ?? [];
      if (chosen !== undefined && classes.includes(chosen.resource_type as TopDownResourceClass)) {
        state.resourceClass = chosen.resource_type as TopDownResourceClass;
      }
      void reloadRow();
      return;
    }
    if (action === "function-points") {
      openFunctionPointsDialog();
      return;
    }
    if (action === "save-as") {
      openSaveDialog();
      return;
    }
    if (action === "history") {
      openHistoryDialog();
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
    if (action === "store-weights") {
      void storeWeights();
      return;
    }
    if (action === "forget-weight") {
      const kind = topDownWeightScopeKind(element?.dataset.tdWeightKind ?? "");
      const id = element?.dataset.tdWeightId ?? "";
      if (kind === null || id.length === 0) return;
      const stored = (state.weights?.weights ?? []).find(
        (entry) => entry.scope_kind === kind && entry.scope_id === id,
      );
      void forgetWeight(
        stored ?? {
          scope_id: id,
          scope_kind: kind,
          scope_kind_label_en: kind,
          scope_kind_label_fa: kind,
          updated_at: "",
          weight: "",
        },
      );
    }
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    if (target.matches("[data-td-class]")) {
      const value = topDownResourceClassValue((target as HTMLInputElement).value);
      if (value === null) return;
      state.resourceClass = value;
      state.confirming = false;
      state.receipt = null;
      void reloadRow();
      return;
    }
    if (target.matches("[data-td-method]")) {
      const value = topDownMethodValue((target as HTMLInputElement).value);
      if (value === null) return;
      state.method = value;
      controlsChanged();
      return;
    }
    if (target.matches("[data-td-units]")) {
      state.units = (target as HTMLInputElement).value;
      controlsChanged();
      return;
    }
    if (target.matches("[data-td-adjustment]")) {
      state.adjustmentPercent = (target as HTMLInputElement).value;
      controlsChanged();
      return;
    }
    if (target.matches("[data-td-adjust]")) {
      state.applyAdjustment = (target as HTMLInputElement).checked;
      if (!state.applyAdjustment) state.adjustmentPercent = "";
      controlsChanged();
      return;
    }
    if (target.matches("[data-td-weight-input]")) {
      const kind = topDownWeightScopeKind((target as HTMLElement).dataset.tdWeightKind ?? "");
      const id = (target as HTMLElement).dataset.tdWeightId ?? "";
      if (kind === null || id.length === 0) return;
      state.weightDraft[topDownWeightKey(kind, id)] = (target as HTMLInputElement).value;
    }
  });

  void loadAll();
}

/**
 * The Function Point Estimation dialog box (Ch.14, printed "Page 70 of 187").
 *
 * UFP and TDI may be typed or calculated. Both Calculate legs post the same endpoint, which answers
 * the whole row; each leg shows the server's own source for the value it did not calculate.
 */
function mountTopDownFunctionPointsDialog(
  host: HTMLElement,
  options: {
    transport: ApiTransport;
    context: ProjectContext;
    catalogue: TopDownCatalogue | null;
    initial: TopDownFunctionPointEntry | null;
    say: (english: string, persian: string) => string;
    describe: (error: RouterError) => string;
    onAccepted: (entry: TopDownFunctionPointEntry) => void;
  },
): void {
  const say = options.say;
  const escapeHtml = esc;
  const showValue = show;
  host.querySelectorAll("[data-td-fp-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-top-down-fp-dialog cp-modal-register";
  dialog.dataset.tdFpDialog = "";
  const body = document.createElement("div");
  dialog.append(body);
  host.append(dialog);

  const counts: Record<string, Record<string, string>> = {};
  for (const element of options.catalogue?.function_point_element_types ?? []) {
    counts[element.key] = { low: "", average: "", high: "" };
  }
  const scores: Record<string, number> = {};
  for (const entry of options.catalogue?.system_characteristics ?? []) scores[entry.characteristic] = 0;

  const state = {
    ufp: options.initial?.ufp ?? "",
    tdi: options.initial?.tdi ?? "",
    productivity: options.initial?.averageProductivity ?? "",
    answer: null as TopDownFunctionPoints | null,
    busy: false,
    // Only one answer owns the row: a derivation the operator overtyped must not land afterwards.
    sequence: 0,
    notice: null as Notice | null,
  };

  /** The counterpart leg the engine needs, sent as the field holds it (0 while blank). */
  function counterpart(value: string): string | number {
    const trimmed = value.trim();
    return trimmed.length === 0 ? 0 : trimmed;
  }

  function filledCounts(): Record<string, Record<string, number>> {
    const out: Record<string, Record<string, number>> = {};
    for (const [element, byLevel] of Object.entries(counts)) {
      const row: Record<string, number> = {};
      for (const [level, raw] of Object.entries(byLevel)) {
        if (raw.trim().length > 0) row[level] = Number(raw);
      }
      if (Object.keys(row).length > 0) out[element] = row;
    }
    return out;
  }

  /** "productivity" is Ch.11 step 11: both counts are already listed, so only the derived row moves. */
  type CalculationLeg = "ufp" | "tdi" | "productivity";

  function request(leg: CalculationLeg): Record<string, unknown> {
    const payload: Record<string, unknown> = leg === "ufp"
      ? { counts: filledCounts(), tdi: counterpart(state.tdi) }
      : leg === "tdi"
        ? { characteristics: { ...scores }, ufp: counterpart(state.ufp) }
        : { ufp: counterpart(state.ufp), tdi: counterpart(state.tdi) };
    if (state.productivity.trim().length > 0) payload.average_productivity = state.productivity.trim();
    return payload;
  }

  function render(): void {
    const answer = state.answer;
    const points = answer?.function_points ?? null;
    body.innerHTML = `<div class="cp-register-toolbar"><strong data-td-fp-heading>${escapeHtml(
      say("Function Point Estimation", "تخمین نقطهٔ عملکرد"),
    )}</strong><span data-td-fp-sources>${answer === null
      ? ""
      : `${say("UFP", "UFP")}: ${showValue(points?.ufp_source ?? null)} · ${say("TDI", "TDI")}: ${showValue(
        points?.tdi_source ?? null,
      )}`}</span></div>
      <div class="cp-dialog-grid" data-td-fp-body>
        <label>${escapeHtml(
          say("Unadjusted Function Point Count (UFP)", "شمار نقاط عملکرد پیش از تعدیل (UFP)"),
        )}<input type="text" inputmode="decimal" data-td-fp-ufp value="${escapeHtml(state.ufp)}" placeholder="0" ${
  state.busy ? "disabled" : ""
} /></label>
        <button type="button" data-td-fp-action="calculate" data-td-fp-calculate ${state.busy ? "disabled" : ""}>${escapeHtml(
          say("Calculate", "محاسبه"),
        )}</button>
        <label>${escapeHtml(
          say("Total Degree of Influence (TDI)", "مجموع درجات تأثیر (TDI)"),
        )}<input type="text" inputmode="numeric" data-td-fp-tdi value="${escapeHtml(state.tdi)}" placeholder="0" ${
  state.busy ? "disabled" : ""
} /></label>
        <button type="button" data-td-fp-action="characteristics" data-td-fp-characteristics ${
  state.busy ? "disabled" : ""
}>${escapeHtml(say("Characteristics", "ویژگی‌های سیستم"))}</button>
        <p data-td-fp-final>${escapeHtml(
          say("Final Adjusted Function Point Count", "شمار نهایی نقاط عملکرد تعدیل‌شده"),
        )}: <strong>${escapeHtml(showValue(points?.final_adjusted_function_points ?? null))}</strong> · VAF ${escapeHtml(
          showValue(points?.value_adjustment_factor ?? null),
        )}</p>
        <label>${escapeHtml(
          say("Average Productivity", "بهره‌وری میانگین"),
        )} (${escapeHtml(say("function points/person month", "نقطهٔ عملکرد/نفر-ماه"))})<input type="text" inputmode="decimal" data-td-fp-productivity value="${escapeHtml(
          state.productivity,
        )}" ${state.busy ? "disabled" : ""} /></label>
        <p data-td-fp-units>${escapeHtml(
          say("Estimated Units", "واحدهای تخمینی"),
        )}: <strong>${escapeHtml(showValue(points?.estimated_units ?? null))}</strong></p>
        ${options.catalogue === null ? "" : `<p class="cp-register-notice" data-td-fp-rule>${escapeHtml(
          options.catalogue.rules.value_adjustment_factor ?? "",
        )} · ${escapeHtml(options.catalogue.rules.estimated_units ?? "")}</p>`}
        ${options.catalogue === null ? "" : `<p class="cp-register-notice" data-td-fp-basis>${escapeHtml(
          options.catalogue.characteristics_basis,
        )}</p>`}
      </div>
      ${state.notice === null ? "" : `<p class="cp-calendar-notice" data-td-fp-notice data-state="${state.notice.kind}" role="status">${escapeHtml(
        state.notice.message,
      )}</p>`}
      <div class="cp-dialog-buttons">
        <button type="button" data-td-fp-action="close">${escapeHtml(say("Close", "بستن"))}</button>
        <button type="button" data-td-fp-action="accept" data-td-fp-accept ${
  state.ufp.trim().length === 0 || state.tdi.trim().length === 0 || state.productivity.trim().length === 0
    ? "disabled"
    : ""
}>${escapeHtml(say("OK", "تأیید"))}</button>
      </div>`;
  }

  async function calculate(leg: CalculationLeg): Promise<void> {
    const token = ++state.sequence;
    // The counts and the characteristics come from a sub-dialog, so the fields lock while that
    // answer is in flight. Step 11 only re-derives a row from figures the dialog already lists,
    // so it leaves the controls usable: the operator may press Calculate right after typing.
    const modal = leg !== "productivity";
    if (modal) state.busy = true;
    state.notice = null;
    render();
    const result = await calculateTopDownFunctionPoints(options.transport, options.context, request(leg));
    if (modal) state.busy = false;
    if (token !== state.sequence) return;
    if (!result.ok) {
      state.notice = { kind: "error", message: options.describe(result.error as RouterError) };
      render();
      return;
    }
    state.answer = result.data;
    const points = result.data.function_points;
    if (leg === "ufp") state.ufp = points.ufp;
    else if (leg === "tdi") state.tdi = String(points.tdi);
    state.notice = leg === "productivity"
      ? {
        kind: "ok",
        message: `Estimated Units ${showValue(points.estimated_units)}`
          + ` · ${showValue(points.ufp_source ?? "—")}/${showValue(points.tdi_source ?? "—")}`,
      }
      : {
        kind: "ok",
        message: `${leg === "ufp" ? `UFP ${points.ufp}` : `TDI ${points.tdi}`}`
          + ` · ${showValue(points.ufp_source ?? "—")}/${showValue(points.tdi_source ?? "—")}`,
      };
    render();
  }

  body.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const action = target.closest<HTMLElement>("[data-td-fp-action]")?.dataset.tdFpAction;
    if (action === "close") {
      dialog.close();
      return;
    }
    if (action === "accept") {
      options.onAccepted({
        ufp: state.ufp.trim(),
        tdi: state.tdi.trim(),
        averageProductivity: state.productivity.trim(),
      });
      dialog.close();
      return;
    }
    if (action === "calculate") {
      mountTopDownDataTransactionsDialog(dialog, {
        catalogue: options.catalogue,
        say,
        initial: counts,
        onApply: (next) => {
          for (const [element, byLevel] of Object.entries(next)) counts[element] = { ...byLevel };
          void calculate("ufp");
        },
      });
      return;
    }
    if (action === "characteristics") {
      mountTopDownSystemCharacteristicsDialog(dialog, {
        catalogue: options.catalogue,
        say,
        initial: scores,
        onApply: (next) => {
          for (const [name, value] of Object.entries(next)) scores[name] = value;
          void calculate("tdi");
        },
      });
    }
  });

  body.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    if (target.matches("[data-td-fp-ufp]")) state.ufp = (target as HTMLInputElement).value;
    else if (target.matches("[data-td-fp-tdi]")) state.tdi = (target as HTMLInputElement).value;
    else if (target.matches("[data-td-fp-productivity]")) {
      state.productivity = (target as HTMLInputElement).value;
      // Ch.11 step 11 types the productivity last and the dialog answers Estimated Units from it;
      // asking the engine keeps the arithmetic off the client. Without UFP and TDI listed there is
      // nothing to multiply, so the row stays blank instead of the dialog inventing zeroes.
      if (
        state.productivity.trim().length > 0 && state.ufp.trim().length > 0
        && state.tdi.trim().length > 0
      ) void calculate("productivity");
    } else return;
    render();
  });

  render();
  if (typeof dialog.showModal === "function") dialog.showModal();
}

/** Ch.14 "Function Point Estimation - Data and Transactions dialog box", printed "Page 69 of 187". */
function mountTopDownDataTransactionsDialog(
  host: HTMLElement,
  options: {
    catalogue: TopDownCatalogue | null;
    say: (english: string, persian: string) => string;
    initial: Record<string, Record<string, string>>;
    onApply: (counts: Record<string, Record<string, string>>) => void;
  },
): void {
  const { say } = options;
  host.querySelectorAll("[data-td-dt-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-top-down-dt-dialog cp-modal-register";
  dialog.dataset.tdDtDialog = "";
  const body = document.createElement("div");
  dialog.append(body);
  host.append(dialog);

  const counts: Record<string, Record<string, string>> = {};
  for (const element of options.catalogue?.function_point_element_types ?? []) {
    counts[element.key] = { ...(options.initial[element.key] ?? { low: "", average: "", high: "" }) };
  }
  let notice: Notice | null = null;

  function render(): void {
    const levels = options.catalogue?.complexity_levels ?? ["low", "average", "high"];
    const head = `<tr><th></th>${levels
      .map(
        (level) => `<th>${esc(
          say(
            level === "low" ? "Low Complexity" : level === "average" ? "Average Complexity" : "High Complexity",
            level === "low" ? "پیچیدگی کم" : level === "average" ? "پیچیدگی متوسط" : "پیچیدگی زیاد",
          ),
        )}</th>`,
      )
      .join("")}<th>${esc(say("Weight (low/average/high)", "وزن (کم/متوسط/زیاد)"))}</th></tr>`;
    const rows = (options.catalogue?.function_point_element_types ?? [])
      .map(
        (element) => `<tr data-td-dt-row="${esc(element.key)}">
          <th>${esc(element.label)}</th>
          ${levels
            .map(
              (level) => `<td><input type="text" inputmode="numeric" size="4" data-td-dt-count`
                + ` data-td-element="${esc(element.key)}" data-td-level="${esc(level)}"`
                + ` value="${esc(counts[element.key]?.[level] ?? "")}" placeholder="0" /></td>`,
            )
            .join("")}
          <td>${esc([element.weights.low, element.weights.average, element.weights.high].join(" / "))}</td>
        </tr>`,
      )
      .join("");
    body.innerHTML = `<div class="cp-register-toolbar"><strong data-td-dt-heading>${esc(
      say("Function Point Estimation - Data and Transactions", "تخمین نقطهٔ عملکرد - داده و تراکنش"),
    )}</strong></div>
      <table class="cp-admin-table" data-td-dt-table><thead>${head}</thead><tbody>${rows}</tbody></table>
      ${notice === null ? "" : `<p class="cp-calendar-notice" data-td-dt-notice data-state="${notice.kind}">${esc(
        notice.message,
      )}</p>`}
      <div class="cp-dialog-buttons">
        <button type="button" data-td-dt-action="clear">${esc(say("Clear", "پاک کردن"))}</button>
        <button type="button" data-td-dt-action="close">${esc(say("Close", "بستن"))}</button>
      </div>`;
  }

  dialog.addEventListener("click", (event) => {
    const action = (event.target as HTMLElement).closest<HTMLElement>("[data-td-dt-action]")
      ?.dataset.tdDtAction;
    if (action === "clear") {
      for (const key of Object.keys(counts)) counts[key] = { low: "", average: "", high: "" };
      options.onApply(counts);
      render();
      return;
    }
    if (action === "close") dialog.close();
  });

  dialog.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    if (!target.matches("[data-td-dt-count]")) return;
    const element = target.dataset.tdElement ?? "";
    const level = target.dataset.tdLevel ?? "";
    if (counts[element] === undefined || level.length === 0) return;
    const raw = (target as HTMLInputElement).value.trim();
    if (raw.length > 0 && !/^\d+$/.test(raw)) {
      notice = {
        kind: "error",
        message: say(
          "Counts are whole numbers of files and transactions.",
          "شمار، تعداد صحیح فایل‌ها و تراکنش‌هاست.",
        ),
      };
      render();
      return;
    }
    counts[element][level] = raw;
    notice = null;
    options.onApply(counts);
    render();
  });

  render();
  if (typeof dialog.showModal === "function") dialog.showModal();
}

/** Ch.14 "Function Point Estimation - System Characteristics dialog box", printed "Page 70 of 187". */
function mountTopDownSystemCharacteristicsDialog(
  host: HTMLElement,
  options: {
    catalogue: TopDownCatalogue | null;
    say: (english: string, persian: string) => string;
    initial: Record<string, number>;
    onApply: (values: Record<string, number>) => void;
  },
): void {
  const { say } = options;
  host.querySelectorAll("[data-td-sc-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-top-down-sc-dialog cp-modal-register";
  dialog.dataset.tdScDialog = "";
  const body = document.createElement("div");
  dialog.append(body);
  host.append(dialog);

  const entries = options.catalogue?.system_characteristics ?? [];
  const values: Record<string, number> = {};
  for (const entry of entries) values[entry.characteristic] = options.initial[entry.characteristic] ?? 0;
  let selected = entries[0]?.characteristic ?? "";

  function descriptionFor(characteristic: string, value: number): string {
    const entry = entries.find((item) => item.characteristic === characteristic);
    return entry?.values.find((item) => item.value === value)?.description ?? "";
  }

  function render(): void {
    const rows = entries
      .map(
        (entry) => `<tr data-td-sc-row="${esc(entry.characteristic)}" data-td-selected="${
  entry.characteristic === selected
}">
        <th><button type="button" data-td-sc-action="pick-characteristic" data-td-characteristic="${esc(
          entry.characteristic,
        )}">${esc(entry.characteristic)}</button></th>
        <td>${[0, 1, 2, 3, 4, 5]
          .map(
            (value) => `<label><input type="radio" name="td-sc-${esc(entry.characteristic)}"`
              + ` data-td-sc-value value="${value}" data-td-characteristic="${esc(entry.characteristic)}"`
              + ` ${values[entry.characteristic] === value ? "checked" : ""} />${value}</label>`,
          )
          .join("")}</td>
        <td>${values[entry.characteristic]}</td>
      </tr>`,
      )
      .join("");
    // The running total is Help's own arithmetic, so it is shown as a count of picked values only;
    // the authoritative TDI arrives from the endpoint when Close's caller posts them.
    const picked = entries.filter((entry) => values[entry.characteristic] !== undefined).length;
    body.innerHTML = `<div class="cp-register-toolbar"><strong data-td-sc-heading>${esc(
      say("Function Point Estimation - System Characteristics", "تخمین نقطهٔ عملکرد - ویژگی‌های سیستم"),
    )}</strong><span data-td-sc-counted>${picked} / ${entries.length}</span></div>
      <table class="cp-admin-table" data-td-sc-table><thead><tr><th>${esc(
        say("System Characteristic", "ویژگی سیستم"),
      )}</th><th>${esc(say("Value 0-5", "مقدار ۰ تا ۵"))}</th><th>${esc(say("Current", "کنونی"))}</th></tr></thead><tbody>${
        rows
      }</tbody></table>
      <p data-td-sc-description>${esc(say("Characteristic Description", "توضیح ویژگی"))}: ${esc(
        selected,
      )} — ${esc(descriptionFor(selected, values[selected] ?? 0))}</p>
      <p data-td-sc-value-description>${esc(say("Value Description", "توضیح مقدار"))}: ${esc(
        descriptionFor(selected, values[selected] ?? 0),
      )}</p>
      <p class="cp-register-notice" data-td-sc-rule>${esc(say(
        "Zero indicates no influence, five the strongest. Select a value for all system characteristics, then click Close.",
        "صفر یعنی بدون تأثیر و پنج یعنی بیشترین تأثیر. برای همهٔ ویژگی‌ها مقدار انتخاب کنید، سپس Close را بزنید.",
      ))}</p>
      <div class="cp-dialog-buttons">
        <button type="button" data-td-sc-action="close">${esc(say("Close", "بستن"))}</button>
      </div>`;
  }

  dialog.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const action = target.closest<HTMLElement>("[data-td-sc-action]")?.dataset.tdScAction;
    if (action === "close") {
      dialog.close();
      return;
    }
    if (action === "pick-characteristic") {
      const name = target.closest<HTMLElement>("[data-td-characteristic]")?.dataset.tdCharacteristic ?? "";
      if (name.length === 0) return;
      selected = name;
      render();
    }
  });

  dialog.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    if (!target.matches("[data-td-sc-value]")) return;
    const name = target.dataset.tdCharacteristic ?? "";
    const value = Number((target as HTMLInputElement).value);
    if (name.length === 0 || !Number.isInteger(value) || value < 0 || value > 5) return;
    values[name] = value;
    selected = name;
    options.onApply(values);
    render();
  });

  render();
  if (typeof dialog.showModal === "function") dialog.showModal();
}

/** Ch.11 step 8: "Type a name and any assumptions and notes about the estimate, then click Save." */
function mountTopDownSaveDialog(
  host: HTMLElement,
  options: {
    transport: ApiTransport;
    context: ProjectContext;
    estimate: TopDownEstimateBody;
    defaultName: string;
    say: (english: string, persian: string) => string;
    onSaved: (record: TopDownEstimateRecord) => void;
    onError: (message: string) => void;
    onClose?: () => void;
  },
): void {
  const { say } = options;
  host.querySelectorAll("[data-td-save-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-top-down-save-dialog cp-modal-register";
  dialog.dataset.tdSaveDialog = "";
  const body = document.createElement("div");
  dialog.append(body);
  host.append(dialog);

  const state = {
    name: options.defaultName,
    assumptions: "",
    notes: "",
    busy: false,
    notice: null as Notice | null,
  };

  function render(): void {
    body.innerHTML = `<div class="cp-register-toolbar"><strong data-td-save-heading>${esc(
      say("Save As", "ذخیره به‌عنوان"),
    )}</strong></div>
      <div class="cp-dialog-grid">
        <label>${esc(say("Estimate Name", "نام تخمین"))}<input type="text" data-td-save-name value="${esc(
          state.name,
        )}" ${state.busy ? "disabled" : ""} /></label>
        <label>${esc(say("Assumptions", "فرض‌ها"))}<textarea rows="3" data-td-save-assumptions ${
  state.busy ? "disabled" : ""
}>${esc(state.assumptions)}</textarea></label>
        <label>${esc(say("Notes", "یادداشت‌ها"))}<textarea rows="3" data-td-save-notes ${
  state.busy ? "disabled" : ""
}>${esc(state.notes)}</textarea></label>
      </div>
      <p data-td-save-echo>${esc(say("Method", "روش"))}: ${esc(options.estimate.method)} · ${esc(
        say("WBS", "عنصر WBS"),
      )}: ${esc(options.estimate.wbs_id)} · ${esc(say("Resource class", "کلاس منبع"))}: ${esc(
        options.estimate.resource_class,
      )}</p>
      ${state.notice === null ? "" : `<p class="cp-calendar-notice" data-td-save-notice data-state="${state.notice.kind}">${esc(
        state.notice.message,
      )}</p>`}
      <div class="cp-dialog-buttons">
        <button type="button" data-td-save-action="cancel">${esc(say("Cancel", "لغو"))}</button>
        <button type="button" data-td-save-action="save" data-td-save-submit ${
  state.busy || state.name.trim().length === 0 ? "disabled" : ""
}>${esc(say("Save", "ذخیره"))}</button>
      </div>`;
  }

  dialog.addEventListener("click", (event) => {
    const action = (event.target as HTMLElement).closest<HTMLElement>("[data-td-save-action]")
      ?.dataset.tdSaveAction;
    if (action === "cancel") {
      dialog.close();
      return;
    }
    if (action !== "save") return;
    void (async () => {
      state.busy = true;
      render();
      const result = await saveTopDownEstimate(options.transport, options.context, {
        ...options.estimate,
        name: state.name.trim(),
        assumptions: state.assumptions,
        notes: state.notes,
      });
      state.busy = false;
      if (!result.ok) {
        state.notice = { kind: "error", message: result.error.code };
        options.onError(result.error.code);
        render();
        return;
      }
      options.onSaved(result.data);
      dialog.close();
    })();
  });

  dialog.addEventListener("change", (event) => {
    const target = event.target as HTMLElement;
    if (target.matches("[data-td-save-name]")) state.name = (target as HTMLInputElement).value;
    else if (target.matches("[data-td-save-assumptions]")) {
      state.assumptions = (target as HTMLTextAreaElement).value;
    } else if (target.matches("[data-td-save-notes]")) state.notes = (target as HTMLTextAreaElement).value;
    else return;
    render();
  });

  dialog.addEventListener("close", () => options.onClose?.());

  render();
  if (typeof dialog.showModal === "function") dialog.showModal();
}

/**
 * The Estimation History dialog box: Ch.14's General, Detail and Assumptions and Notes tabs over
 * Ch.11's list, with the Apply step that re-plans the stored estimate against live data.
 */
function mountTopDownHistoryDialog(
  host: HTMLElement,
  options: {
    transport: ApiTransport;
    context: ProjectContext;
    canRecord: boolean;
    writeHint: string;
    say: (english: string, persian: string) => string;
    onApplied: (receipt: TopDownReceipt) => void;
    onError: (message: string) => void;
  },
): void {
  const { say } = options;
  host.querySelectorAll("[data-td-history-dialog]").forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-top-down-history-dialog cp-modal-register";
  dialog.dataset.tdHistoryDialog = "";
  const body = document.createElement("div");
  dialog.append(body);
  host.append(dialog);

  const state = {
    busy: false,
    confirming: false,
    history: null as TopDownHistory | null,
    opened: null as TopDownEstimateRecord | null,
    tab: "general" as TopDownHistoryTab,
    notice: null as Notice | null,
    receipt: null as TopDownReceipt | null,
  };

  async function load(): Promise<void> {
    state.busy = true;
    render();
    // Ch. 11 reaches History as step 2 of "Applying Saved Top-Down Estimations To a Project", before
    // any WBS has been picked in this window, and Ch. 14 lists each row's own WBS ("the WBS element on
    // which the selected estimate was performed"). So the register is the project's, not the current
    // field's: filtering it by the window's transient selection hid every saved estimate.
    const result = await listTopDownHistory(options.transport, options.context, {});
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: result.error.code };
      options.onError(result.error.code);
      render();
      return;
    }
    state.history = result.data;
    state.opened = result.data.estimates[0] ?? null;
    render();
  }

  async function open(estimationId: string): Promise<void> {
    state.busy = true;
    render();
    const result = await openTopDownEstimate(options.transport, options.context, estimationId);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: result.error.code };
      render();
      return;
    }
    state.opened = result.data;
    render();
  }

  async function apply(): Promise<void> {
    const record = state.opened;
    if (record === null) return;
    if (!state.confirming) {
      state.confirming = true;
      render();
      return;
    }
    state.confirming = false;
    state.busy = true;
    render();
    const result = await applySavedTopDownEstimate(options.transport, options.context, record.estimation_id);
    state.busy = false;
    if (!result.ok) {
      state.notice = { kind: "error", message: result.error.code };
      options.onError(result.error.code);
      render();
      return;
    }
    state.receipt = result.data;
    state.notice = { kind: "ok", message: `${say("Applied", "ثبت شد")}: ${result.data.assignments_updated}` };
    render();
    options.onApplied(result.data);
    void load();
  }

  function renderTabs(): string {
    const tabs: [TopDownHistoryTab, string, string][] = [
      ["general", "General", "عمومی"],
      ["detail", "Detail", "جزئیات"],
      ["assumptions", "Assumptions and Notes", "فرض‌ها و یادداشت‌ها"],
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        ([key, en, persian]) =>
          `<button type="button" role="tab" data-td-history-tab="${key}" aria-selected="${state.tab === key}">${esc(
            say(en, persian),
          )}</button>`,
      )
      .join("")}</div>`;
  }

  function renderTab(): string {
    const record = state.opened;
    if (record === null) {
      return `<div class="cp-calendar-empty">${esc(
        say("No saved estimate is selected.", "هیچ تخمین ذخیره‌شده‌ای انتخاب نشده است."),
      )}</div>`;
    }
    if (state.tab === "general") {
      return `<dl data-td-history-general>
        <dt>${esc(say("Estimate Name", "نام تخمین"))}</dt><dd>${esc(record.name)}</dd>
        <dt>${esc(say("Method", "روش"))}</dt><dd>${esc(record.method_label)}</dd>
        <dt>${esc(say("WBS", "عنصر WBS"))}</dt><dd>${esc(record.wbs_id)}</dd>
        <dt>${esc(say("Resource", "منبع"))}</dt><dd>${esc(show(record.resource_id))}</dd>
        <dt>${esc(say("Total Activities", "شمار کل فعالیت‌ها"))}</dt><dd>${record.total_activities}</dd>
        <dt>${esc(say("Date", "تاریخ"))}</dt><dd>${esc(record.date)}</dd>
        <dt>${esc(say("Applied", "ثبت‌شده"))}</dt><dd>${record.apply_count}× · ${esc(show(record.applied_at))}</dd>
      </dl>`;
    }
    if (state.tab === "detail") {
      const detailRows = Object.entries(record.details)
        .map(([key, value]) => `<tr data-td-history-detail-row="${esc(key)}"><th>${esc(
          key,
        )}</th><td>${esc(String(value))}</td></tr>`)
        .join("");
      return `<dl data-td-history-detail>
        <dt>${esc(say("Units", "واحدها"))}</dt><dd>${esc(record.units)}</dd>
        <dt>${esc(say("Adjustment", "تعدیل"))}</dt><dd>${esc(show(record.adjustment))}</dd>
        <dt>${esc(say("Adjusted Units", "واحدهای تعدیل‌شده"))}</dt><dd>${esc(record.adjusted_units)}</dd>
      </dl>
      ${record.method === "function_point"
        ? `<table class="cp-admin-table" data-td-history-fp><tbody>${detailRows}</tbody></table>`
        : `<p class="cp-register-notice" data-td-history-fp-empty>${esc(say(
          "This section is blank for estimates that use the Prior Experience method.",
          "این بخش برای تخمین‌های «سابقه/تجربه پیشین» خالی است.",
        ))}</p>`}
      ${record.plan === null
        ? ""
        : `<p data-td-history-plan>${esc(say("Stored distribution", "توزیع ذخیره‌شده"))}: ${record.plan.rows.length}`
          + ` · ${esc(say("total units", "جمع واحدها"))} ${esc(record.plan.total_units)}</p>`}`;
    }
    return `<div data-td-history-notes>
        <p><strong>${esc(say("Assumptions", "فرض‌ها"))}</strong></p>
        <p data-td-history-assumptions>${esc(record.assumptions) || "—"}</p>
        <p><strong>${esc(say("Notes", "یادداشت‌ها"))}</strong></p>
        <p data-td-history-notes-text>${esc(record.notes) || "—"}</p>
      </div>`;
  }

  function render(): void {
    const estimates = state.history?.estimates ?? [];
    const rows = estimates
      .map(
        (entry) => `<tr data-td-history-row="${esc(entry.estimation_id)}" data-td-selected="${
  state.opened?.estimation_id === entry.estimation_id
}">
        <td><button type="button" data-td-history-action="open" data-td-estimation-id="${esc(
          entry.estimation_id,
        )}">${esc(entry.name)}</button></td>
        <td>${esc(entry.method_label)}</td>
        <td>${esc(entry.wbs_id)}</td>
        <td>${entry.total_activities}</td>
        <td>${esc(entry.date)}</td>
        <td>${entry.apply_count}</td>
      </tr>`,
      )
      .join("");
    body.innerHTML = `<div class="cp-register-toolbar"><strong data-td-history-heading>${esc(
      say("Estimation History", "تاریخچهٔ تخمین"),
    )}</strong><span data-td-history-count>${estimates.length}${state.history === null
      ? ""
      : ` / ${state.history.limit}`}</span></div>
      ${estimates.length === 0
        ? `<div class="cp-calendar-empty">${esc(
          say(
            "No top-down estimate has been saved or applied in this project yet.",
            "هنوز هیچ تخمین بالا به پایین در این پروژه ذخیره یا اعمال نشده است.",
          ),
        )}</div>`
        : `<table class="cp-admin-table" data-td-history-list><thead><tr><th>${esc(
          say("Estimate Name", "نام تخمین"),
        )}</th><th>${esc(say("Method", "روش"))}</th><th>${esc(
          say("WBS", "عنصر WBS"),
        )}</th><th>${esc(say("Total Activities", "شمار کل فعالیت‌ها"))}</th><th>${esc(
          say("Date", "تاریخ"),
        )}</th><th>${esc(say("Applied", "ثبت"))}</th></tr></thead><tbody>${rows}</tbody></table>`}
      ${renderTabs()}
      <div class="cp-admin-body" data-td-history-tab-body data-td-active-tab="${state.tab}">${renderTab()}</div>
      ${state.confirming
        ? `<p class="cp-register-notice" data-td-history-confirm>${esc(say(
          "Apply rewrites the remaining units of the not-started and in-progress activities in this estimate's scope. Click Apply again to confirm.",
          "Apply واحدهای باقی‌ماندهٔ فعالیت‌های شروع‌نشده و در جریان در دامنهٔ این تخمین را بازنویسی می‌کند. برای تأیید دوباره Apply را بزنید.",
        ))}</p>`
        : ""}
      ${state.receipt === null
        ? ""
        : `<p class="cp-register-notice" data-td-history-receipt>${esc(
          say("Assignments updated", "تخصیص‌های به‌روز‌شده"),
        )}: ${state.receipt.assignments_updated} · ${esc(say("Total Units", "جمع واحدها"))}: ${esc(
          state.receipt.total_units,
        )}</p>`}
      ${state.notice === null ? "" : `<p class="cp-calendar-notice" data-td-history-notice data-state="${state.notice.kind}">${esc(
        state.notice.message,
      )}</p>`}
      <div class="cp-dialog-buttons">
        <button type="button" data-td-history-action="close">${esc(say("Close", "بستن"))}</button>
        <button type="button" data-td-history-action="apply" data-td-history-apply ${
  options.canRecord && !state.busy && state.opened !== null ? "" : "disabled"
} title="${esc(options.writeHint)}">${esc(
  state.confirming ? say("Apply — confirm Yes", "Apply — تأیید با Yes") : say("Apply", "اعمال"),
)}</button>
        <button type="button" data-td-history-action="reload">${esc(say("Refresh", "به‌روزرسانی"))}</button>
      </div>`;
  }

  dialog.addEventListener("click", (event) => {
    const target = event.target as HTMLElement;
    const tab = target.closest<HTMLElement>("[data-td-history-tab]")?.dataset.tdHistoryTab as
      | TopDownHistoryTab
      | undefined;
    if (tab !== undefined) {
      state.tab = tab;
      render();
      return;
    }
    const action = target.closest<HTMLElement>("[data-td-history-action]")?.dataset.tdHistoryAction;
    if (action === "close") {
      dialog.close();
      return;
    }
    if (action === "reload") {
      void load();
      return;
    }
    if (action === "apply") {
      void apply();
      return;
    }
    if (action === "open") {
      const id = target.closest<HTMLElement>("[data-td-estimation-id]")?.dataset.tdEstimationId ?? "";
      if (id.length > 0) void open(id);
    }
  });

  render();
  void load();
  if (typeof dialog.showModal === "function") dialog.showModal();
}

/**
 * Open the window as a modal. The frame carries the shared `.cp-modal-register` scope so a
 * `<dialog>` appended to `document.body` still reaches the rules that used to live only under
 * `.cp-p6`; the window owns none of that styling.
 */
export function mountWorkspaceTopDownEstimationDialog(
  options: TopDownDialogOptions & { onClosed?: () => void },
): void {
  document
    .querySelectorAll<HTMLElement>("[data-top-down-estimation-dialog]")
    .forEach((element) => element.remove());
  const dialog = document.createElement("dialog");
  dialog.className = "cp-desktop-dialog cp-top-down-estimation-dialog cp-modal-register";
  dialog.dataset.topDownEstimationDialog = "";
  dialog.setAttribute("aria-labelledby", "cp-top-down-heading");
  const body = document.createElement("div");
  body.dataset.topDownEstimationHost = "";
  dialog.append(body);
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
    if ((event.target as HTMLElement).closest("[data-td-action='close-dialog']")) close();
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    options.onClosed?.();
  });
  mountWorkspaceTopDownEstimationPage(body, options);
  if (typeof dialog.showModal === "function") dialog.showModal();
}
