import type { ApiTransport, ProjectContext } from "./client.js";

/**
 * Tools > Summarize (Help v26 "Using Hot Keys" pages.txt:2179-2181, the Tools
 * toolbar table :5855-5882 and the summary-service rollup at :23396-23420).
 *
 * Help binds three keys to this one surface - Alt-T, Z, and the fly-out's
 * Alt-T, Z, O (Open Projects) and Alt-T, Z, A (All Projects) - and describes the
 * command as rolling up "resource quantity, cost, and/or custom user field
 * information starting at an EPS node or from a specific WBS level" and saving it
 * "over the previously calculated summary values". So this module is not a report
 * view: it opens a catalogue (`p6-summarize.v1`'s `summarize_catalogue`), and Run
 * writes through the same route (`summarize_run_result`).
 *
 * Two rules keep the dialog honest, and both come straight from the contract:
 *
 * * Money and units are the server's own strings or `null`
 *   (`summarize.py`'s `_publish`, which str()s a Decimal and leaves an absent one
 *   absent). Nothing here adds a `0`, a rounding step or a currency conversion; a
 *   node the register holds no row for is reported as "no summarized values yet",
 *   and a row whose field is null is reported as "not stored".
 * * The catalogue describes one project (`scope.project_id`, whose rolled rows are
 *   the register's stored ones) plus the visible project list, and the run answer
 *   describes one row per project it addressed. A run that failed a project keeps
 *   that project's stable `error` code instead of dropping the row, so the dialog
 *   can name the failure rather than announce success.
 */

export const SUMMARIZE_CONTRACT = "p6-summarize.v1";
export const SUMMARIZE_CATALOGUE_KIND = "summarize_catalogue";
export const SUMMARIZE_RESULT_KIND = "summarize_run_result";
/**
 * The answer of the manual removal (`DELETE .../p6/summarize/spreads`), whose own `kind` mirrors
 * `SUMMARIZE_REMOVAL_RESULT_KIND` in `summarize.py`. Ch. 11 printed p. 10 makes this a step the
 * operator performs ("you must remove them manually"), so it is a separate result rather than a
 * flavour of a run: a run writes and redates the register, a removal deletes rows and says it did not.
 */
export const SUMMARIZE_REMOVAL_RESULT_KIND = "summarize_spread_removal";

/** Help's two fly-out choices (pages.txt:2180-2181) = `summarize.SUMMARIZE_SCOPES`. */
export type SummarizeScope = "open_projects" | "all_projects";

export const SUMMARIZE_SCOPES: readonly SummarizeScope[] = ["open_projects", "all_projects"];

/**
 * The two modes the 'Select summarization periods' section can mark (ch. 11 printed p. 9 of 31,
 * ch. 14 printed p. 108 of 187). The server sends these keys in `summarize_periods.modes` and in
 * the run answer's `period_modes_*` lists, so the dialog labels them here rather than naming a
 * mode the page does not print.
 */
export const SUMMARIZE_PERIOD_MODE_LABELS: Record<string, { en: string; fa: string }> = {
  calendar: { en: "By calendar", fa: "بر اساس تقویم" },
  financial: { en: "By financial period", fa: "بر اساس دورهٔ مالی" },
};

/**
 * The two modes in the order the Options tab prints them, and the set a removal may name —
 * `summarize_persistence.SUMMARIZE_PERIOD_MODES`. Anything outside it is dropped by
 * {@link readSummarizeRemovalModes} rather than sent, because the server refuses it too.
 */
export const SUMMARIZE_PERIOD_MODE_ORDER: readonly string[] = ["calendar", "financial"];

/**
 * The stable note codes `summarize.py` attaches to a run (`SUMMARIZE_NOTE_*`), each said in the
 * printed page's own terms. Ch. 11 printed p. 10 gives the first, second and third bullets; the
 * fourth is the engine's own statement that the project has no timephased assignment rows, which
 * is why no spread exists to store.
 */
export const SUMMARIZE_PERIOD_NOTE_TEXT: Record<string, { en: string; fa: string }> = {
  "both-summarization-period-options-cleared": {
    en: "Neither 'By calendar' nor 'By financial period' is marked on the Options tab, so this run stored no resource spreads; the rollup itself is still saved.",
    fa: "هیچ‌یک از دو گزینهٔ «بر اساس تقویم» و «بر اساس دورهٔ مالی» در تب Options علامت ندارد، پس این اجرا هیچ spread منابعی ذخیره نکرد؛ خودِ جمع‌بندی همچنان ذخیره شد.",
  },
  "financial-periods-not-defined": {
    en: "'By financial period' is marked but no financial period calendars are defined, so data was not summarized by financial period (ch. 11 p. 10).",
    fa: "گزینهٔ «بر اساس دورهٔ مالی» علامت دارد ولی هیچ تقویم دورهٔ مالی تعریف نشده است، پس داده به تفکیک دورهٔ مالی خلاصه نشد (باب ۱۱، ص ۱۰).",
  },
  "financial-periods-out-of-range": {
    en: "Some summarized days fall outside the stored financial periods, so they were left out of the financial spreads; create periods that span the project's dates (ch. 11 p. 9).",
    fa: "برخی روزهای خلاصه‌شده بیرون از دوره‌های مالی ذخیره‌شده می‌افتند، پس در spreadهای مالی نگنجیدند؛ دوره‌هایی بپوشانندهٔ تاریخ‌های پروژه بسازید (باب ۱۱، ص ۹).",
  },
  "no-timephased-assignment-rows": {
    en: "The project has no timephased assignment rows, so there was nothing to spread over any period.",
    fa: "پروژه هیچ ردیف زمان‌بندی‌شدهٔ انتساب منبع ندارد، پس چیزی برای پخش کردن روی هیچ دوره وجود نداشت.",
  },
};

/**
 * The Project Baseline field's two answers, in the register's own vocabulary
 * (`p6_baseline_assignment.BASELINE_SOURCE_*`), said the way ch. 11 printed p. 11 of 31 names them:
 * "select the baseline you want to use to summarize baseline project data" or "select the current
 * project". An unlisted kind passes through in `summarizeBaselineSourceText` rather than being
 * renamed, because the dialog has no sentence for a choice the printed page does not offer.
 */
export const SUMMARIZE_BASELINE_SOURCE_LABELS: Record<string, { en: string; fa: string }> = {
  BASELINE: { en: "the assigned baseline", fa: "مبنای انتساب‌یافته" },
  CURRENT_PROJECT: { en: "the current project", fa: "پروژهٔ فعلی" },
};

/**
 * The two baseline notes the run can report (`summarize.SUMMARIZE_NOTE_*`), each said in the printed
 * page's terms. Ch. 11 printed p. 11 makes the field an input to the command, so an unassigned field
 * still runs the roll; p. 10 gives the rule that a run producing nothing deletes nothing, which is
 * why the second note says the stored values stayed rather than being cleared.
 */
export const SUMMARIZE_BASELINE_NOTE_TEXT: Record<string, { en: string; fa: string }> = {
  "project-baseline-not-assigned": {
    en: "No baseline is selected for the Project Baseline field, so this run stored no baseline values; pick a baseline or the current project on the Assign Baselines dialog (ch. 11 p. 11).",
    fa: "برای فیلد «مبنای پروژه» مبنایی انتخاب نشده است، پس این اجرا هیچ مقدار مبنایی ذخیره نکرد؛ در پنجرهٔ انتساب خطوط مبنا یک مبنا یا پروژهٔ فعلی را انتخاب کنید (باب ۱۱، ص ۱۱).",
  },
  "assigned-baseline-has-no-activity-rows": {
    en: "The selected baseline holds no activity rows, so there was nothing to roll up; the baseline values stored by an earlier run were left as they were (ch. 11 p. 10).",
    fa: "مبنای انتخاب‌شده هیچ ردیف فعالیتی ندارد، پس چیزی برای جمع‌بندی وجود نداشت؛ مقادیر مبنایی که یک اجرای پیشین ذخیره کرده بود دست‌نخورده ماند (باب ۱۱، ص ۱۰).",
  },
};

/**
 * The register's two subject kinds and four metrics (`PERIOD_SUBJECT_KINDS`, `SPREAD_METRICS`) in
 * the words the dialog prints. Both lists are storage vocabularies, so the caption belongs here and
 * an unlisted value passes through rather than being renamed to the nearest known one.
 */
export const SUMMARIZE_SUBJECT_KIND_LABELS: Record<string, { en: string; fa: string }> = {
  wbs: { en: "WBS", fa: "WBS" },
  resource: { en: "Resource", fa: "منبع" },
};

export const SUMMARIZE_SPREAD_METRIC_LABELS: Record<string, { en: string; fa: string }> = {
  units: { en: "Units", fa: "واحدها" },
  cost: { en: "Cost", fa: "هزینه" },
  remaining_units: { en: "Remaining Units", fa: "واحدهای باقیمانده" },
  remaining_cost: { en: "Remaining Cost", fa: "هزینهٔ باقیمانده" },
};

/**
 * The stored section as the summarize contract publishes it. `labels` and `intervals` are the
 * server's own field captions and interval vocabulary, so the dialog prints ch. 14's words instead
 * of a client copy; `read` says whether the row could be read at all, which decides whether the
 * four values below are the administrator's marks or the shipped defaults.
 */
export type SummarizePeriodsView = {
  byCalendar: boolean;
  byFinancialPeriod: boolean;
  wbsInterval: string;
  resourceInterval: string;
  modes: string[];
  labels: Record<string, string>;
  intervals: string[];
  read: boolean;
};

/**
 * The Project Baseline field as the catalogue opens it (`summarize.py`'s `_baseline_field_block`).
 * `read` is the load-bearing one: false means the deployment could not read the assignment register at
 * all — nothing mounted, or no PROJECT_READ for this account — which is not the same answer as an
 * empty slot, and only the second may carry the unassigned note.
 */
export type SummarizeBaselineField = {
  read: boolean;
  kind: string | null;
  baselineId: string | null;
  assignedAt: string | null;
  /** The choices the printed page offers, in the register's vocabulary. */
  sources: string[];
};

/**
 * One stored `project_baseline_rollup` row: the same WBS node the spread half rolls, with the
 * baseline window the selected source held. `sourceKind`/`sourceId` name which choice produced the
 * row, so a snapshot roll and a live-project roll are distinguishable without re-reading the field.
 */
export type SummarizeBaselineRow = {
  wbsId: string;
  level: number | null;
  activityCount: number | null;
  plannedStart: string | null;
  plannedFinish: string | null;
  budgetedCost: string | null;
  currency: string | null;
  currencyMixed: boolean;
  sourceKind: string | null;
  sourceId: string | null;
  summarizedAt: string | null;
};

/**
 * One stored rollup row, exactly as `summarize_persistence.list_rows` answers it
 * (`wbs_id, level, units, actual_units, remaining_units, planned_cost,
 * actual_cost, remaining_cost, currency, currency_mixed,
 * descendant_activity_count, summarized_at`). The server sends no code or name
 * here - those live on the catalogue's `wbs` list - and no reason string: the
 * reason a node carries nothing is whether a row exists at all.
 */
export type SummarizeRollupRow = {
  wbsId: string;
  level: number | null;
  units: string | null;
  actualUnits: string | null;
  remainingUnits: string | null;
  plannedCost: string | null;
  actualCost: string | null;
  remainingCost: string | null;
  currency: string | null;
  currencyMixed: boolean;
  descendantActivityCount: number;
  summarizedAt: string | null;
};

/** A WBS node the catalogue lists (code, name and depth from `P6WBSMasterAPI`). */
export type SummarizeWbsNodeRow = {
  wbsId: string;
  code: string | null;
  name: string | null;
  level: number | null;
};

/** A WBS node joined with its stored rollup: one table row in the dialog. */
export type SummarizeNodeRow = SummarizeWbsNodeRow & {
  /** False when the register holds no row for this node: never summarized. */
  stored: boolean;
  rollup: SummarizeRollupRow | null;
  /** The node has a row but every rolled value in it is null. */
  empty: boolean;
};

/**
 * A project row. In the catalogue this is the visible project list, which the
 * route builds from `GET /api/projects` and which carries only `project_id` and
 * `name`; in a run answer the same shape carries the outcome
 * (`summarize_project`'s return). Fields the answer does not send stay null -
 * in particular `isOpen`, which CUBI's contract never asserts.
 */
export type SummarizeProjectRow = {
  projectId: string;
  name: string | null;
  summarizeToWbsLevel: number | null;
  lastSummarizedOn: string | null;
  recordRevision: number | null;
  rowsWritten: number | null;
  error: string | null;
  rollup: SummarizeRollupRow[];
  /**
   * What the run did with the 'Select summarization periods' section. A catalogue row has no run
   * behind it, so every field is null or empty there; `periodsRead` false is the server's own
   * statement that it could not read the administrator's row and therefore stored no spreads.
   */
  spreadsWritten: number | null;
  periodsRead: boolean | null;
  modesSelected: string[];
  modesApplied: string[];
  modesReplaced: string[];
  notes: string[];
  /**
   * What the run did with ch. 11's Project Baseline field. A catalogue row has no run behind it, so
   * `baselineRead` is null there; on a run answer false is the route's own statement that it could not
   * read the assignment register, which is why no baseline rows were stored. A live-project choice
   * reports `baselineSourceId` null because there is no snapshot to name.
   */
  baselineRead: boolean | null;
  baselineSourceKind: string | null;
  baselineSourceId: string | null;
  baselineRowsWritten: number | null;
  baselineNotes: string[];
  baselineRollup: SummarizeBaselineRow[];
};

/** One `SUMMARIZE_FIELDS` entry: a Help behaviour and whether this engine applies it. */
export type SummarizeCatalogueField = {
  helpName: string;
  field: string;
  engineApplied: boolean;
  reason: string | null;
};

/** The `unsupported` list: the same rows with `engine_applied` false. */
export type SummarizeUnsupportedField = {
  helpName: string;
  field: string;
  reason: string;
};

/**
 * One stored spread bucket, exactly as `summarize_persistence.list_periods` answers it: the mode
 * that wrote it (`calendar` or `financial`, ch. 11 printed p. 10), the subject it summarises, the
 * period it covers, one metric of `SPREAD_METRICS`, and the stamp of the run that filed it.
 */
export type SummarizeSpreadRow = {
  mode: string;
  subjectKind: string | null;
  subjectId: string | null;
  periodKey: string | null;
  interval: string | null;
  periodStart: string | null;
  periodEnd: string | null;
  metric: string;
  value: string | null;
  currency: string | null;
  summarizedAt: string | null;
};

export type SummarizeCatalogue = {
  contractVersion: string;
  kind: string;
  /** The project the catalogue was read for (`scope.project_id`), null if unnamed. */
  scopeProjectId: string | null;
  /** Help's two scopes; `all_projects` is the visible set, `open_projects` the tab set. */
  scopes: SummarizeScope[];
  /** Whether this deployment has a summary register at all (503 otherwise). */
  storeAvailable: boolean;
  project: {
    projectId: string | null;
    summarizeToWbsLevel: number | null;
    lastSummarizedOn: string | null;
    recordRevision: number | null;
  };
  wbs: SummarizeWbsNodeRow[];
  rollup: SummarizeRollupRow[];
  projects: SummarizeProjectRow[];
  fields: SummarizeCatalogueField[];
  unsupported: SummarizeUnsupportedField[];
  /**
   * The stored 'Select summarization periods' section the run obeys, or null when the deployment
   * answered no section at all. Read-only here: the marks belong to Admin, Preferences, Options.
   */
  periods: SummarizePeriodsView | null;
  /**
   * The stored resource spreads the catalogue read bounded by `PERIOD_VIEW_LIMIT`, plus the
   * register's own statement that it cut the list. These rows are the visible half of ch. 11
   * printed p. 10: a marked run leaves buckets behind, a cleared one leaves them standing.
   */
  spreads: SummarizeSpreadRow[];
  spreadsTruncated: boolean;
  /**
   * The Project Baseline field as the register holds it (ch. 11 printed p. 11 of 31), and the
   * baseline half of the last roll. Null means the answer carried no block at all — a deployment
   * whose route predates the field — which the dialog reports as unread rather than unassigned.
   */
  projectBaseline: SummarizeBaselineField | null;
  baselineRollup: SummarizeBaselineRow[];
};

/** A stable code from the run answer's `errors` list. */
export type SummarizeRunError = { projectId: string | null; code: string };

export type SummarizeRunResult = {
  contractVersion: string;
  kind: string;
  /** The scope the run executed - the answer states it as `scope.choice`. */
  scope: SummarizeScope | null;
  summarizeToWbsLevel: number | null;
  startingWbsId: string | null;
  projects: SummarizeProjectRow[];
  projectsRun: number | null;
  projectsFailed: number | null;
  rowsWritten: number | null;
  /**
   * The same four aggregates the route states across the projects one run addressed
   * (`_handle_summarize`). Ch. 11 printed p. 10 makes the two halves of the command separable, so a
   * dialog that saw only `rowsWritten` could not tell which register moved; `baselineSourceKinds`
   * lists every choice the run used, which is more than one when the projects disagree.
   */
  baselineRowsWritten: number | null;
  baselineRead: boolean | null;
  baselineSourceKinds: string[];
  baselineNotes: string[];
  errors: SummarizeRunError[];
};

/**
 * What one manual removal reports, in the register's own words: which modes the operator named, how
 * many rows each lost, which rows still stand, and the revision the compare-and-set read. `null`
 * counts mean the answer stated none, which the dialog shows as "not stated" rather than as zero.
 */
export type SummarizeRemovalResult = {
  contractVersion: string;
  kind: string;
  projectId: string | null;
  modesRemoved: string[];
  rowsRemoved: number | null;
  rowsPerMode: Record<string, number>;
  standingPerMode: Record<string, number>;
  recordRevision: number | null;
};

export type SummarizeDraft = {
  scope: SummarizeScope;
  /** The "Summarize to WBS Level" control, kept as typed so a bad value is refused, not coerced. */
  summarizeToWbsLevel: string;
  /** The optional starting node; "" means the whole breakdown, which is Help's default. */
  startingWbsId: string;
};

export type SummarizeDialogState = {
  catalogue: SummarizeCatalogue | null;
  draft: SummarizeDraft;
  busy: boolean;
  error: string | null;
  loaded: boolean;
  result: SummarizeRunResult | null;
  runError: string | null;
  /** The last manual removal and why it failed, kept apart from the run's own outcome (ch. 11 p. 10). */
  removal: SummarizeRemovalResult | null;
  removalError: string | null;
};

/**
 * What the dialog can tell the host it did. `run` POSTs the roll-up, `reload`
 * re-reads the catalogue, `scope` is Help's fly-out choice moved inside the
 * dialog, `remove` is ch. 11 printed p. 10's manual step — it DELETEs the named modes'
 * spreads and writes no roll-up — and `close` dismisses the dialog with the draft kept
 * for the next open.
 * A ceiling change is not an action of its own: the field is read with whichever
 * button submits the form.
 */
export type SummarizeAction = "scope" | "reload" | "run" | "remove" | "close";

export type SummarizeActionPayload = {
  draft?: SummarizeDraft;
  scope?: SummarizeScope;
  /** The modes the removal's checkboxes named; empty means the operator checked nothing. */
  removeModes?: string[];
};

export type SummarizeIssue = { field: string; message: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asNumberOrNull(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  return null;
}

function asIntOrNull(value: unknown): number | null {
  if (typeof value === "boolean") return null;
  if (typeof value === "number" && Number.isInteger(value)) return value;
  if (typeof value === "string" && value.trim() !== "" && Number.isInteger(Number(value))) return Number(value);
  return null;
}

function asStringOrNull(value: unknown): string | null {
  if (typeof value === "string") return value.trim() === "" ? null : value;
  // A stored Decimal that reached the browser as a JSON number keeps its value,
  // not a rounded display form; the table prints the string it was given.
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return null;
}

function asBoolean(value: unknown): boolean {
  return value === true;
}

function asScope(value: unknown): SummarizeScope | null {
  const text = typeof value === "string" ? value.trim() : "";
  return (SUMMARIZE_SCOPES as readonly string[]).includes(text) ? (text as SummarizeScope) : null;
}

/**
 * The scope an answer executed. The run result states it as `scope.choice`
 * (`_handle_summarize`'s answer block); the catalogue's `scope` block is the
 * read's tenant/project/revision target instead and states no choice, so a
 * caller that needs the dialog's scope uses the row the user pressed.
 */
function scopeChoiceOf(value: unknown): SummarizeScope | null {
  if (!isRecord(value)) return null;
  return asScope(value.choice);
}

function rollupRow(item: Record<string, unknown>): SummarizeRollupRow {
  return {
    wbsId: typeof item.wbs_id === "string" ? item.wbs_id : "",
    level: asIntOrNull(item.level),
    units: asStringOrNull(item.units),
    actualUnits: asStringOrNull(item.actual_units),
    remainingUnits: asStringOrNull(item.remaining_units),
    plannedCost: asStringOrNull(item.planned_cost),
    actualCost: asStringOrNull(item.actual_cost),
    remainingCost: asStringOrNull(item.remaining_cost),
    currency: asStringOrNull(item.currency),
    currencyMixed: asBoolean(item.currency_mixed),
    descendantActivityCount: asIntOrNull(item.descendant_activity_count) ?? 0,
    summarizedAt: asStringOrNull(item.summarized_at),
  };
}

/**
 * One `project_baseline_rollup` row. Money and dates are the register's own text (`_publish_baseline`
 * str()s a Decimal and isoformat()s a date, and leaves an absent one absent), so nothing here adds a
 * zero or a rounding step.
 */
function baselineRow(item: Record<string, unknown>): SummarizeBaselineRow {
  return {
    wbsId: typeof item.wbs_id === "string" ? item.wbs_id : "",
    level: asIntOrNull(item.level),
    activityCount: asIntOrNull(item.baseline_activity_count),
    plannedStart: asStringOrNull(item.baseline_planned_start),
    plannedFinish: asStringOrNull(item.baseline_planned_finish),
    budgetedCost: asStringOrNull(item.baseline_budgeted_cost),
    currency: asStringOrNull(item.currency),
    currencyMixed: asBoolean(item.currency_mixed),
    sourceKind: asStringOrNull(item.source_kind),
    sourceId: asStringOrNull(item.source_id),
    summarizedAt: asStringOrNull(item.summarized_at),
  };
}

/**
 * The catalogue's `project_baseline` block. Absent is null, not "unassigned": a deployment whose
 * answer has no block never read the field, and the dialog must not tell the operator to select
 * something on a surface that has none.
 */
export function parseSummarizeBaselineField(value: unknown): SummarizeBaselineField | null {
  if (!isRecord(value)) return null;
  return {
    read: value.read === true,
    kind: asStringOrNull(value.kind),
    baselineId: asStringOrNull(value.baseline_id),
    assignedAt: asStringOrNull(value.assigned_at),
    sources: asStringList(value.sources),
  };
}

const SUM_FIELDS: readonly (keyof SummarizeRollupRow)[] = [
  "units",
  "actualUnits",
  "remainingUnits",
  "plannedCost",
  "actualCost",
  "remainingCost",
];

/** True when a stored row holds no value at all - an empty register row, not a zero. */
function rollupIsEmpty(row: SummarizeRollupRow): boolean {
  return SUM_FIELDS.every((field) => row[field] === null);
}

/**
 * Parse one project row. Used for the catalogue's visible project list (which the
 * route builds with only `project_id` and `name`) and for the run answer's
 * outcomes (which add `error`, `rows_written`, `summarized_at`, `record_revision`,
 * `summarize_to_wbs_level` and the rolled `rollup` list).
 */
function projectRow(item: Record<string, unknown>): SummarizeProjectRow {
  const projectId = typeof item.project_id === "string" ? item.project_id : typeof item.id === "string" ? item.id : "";
  const rollupRaw = Array.isArray(item.rollup) ? item.rollup : [];
  const baselineRollupRaw = Array.isArray(item.baseline_rollup) ? item.baseline_rollup : [];
  return {
    projectId,
    name: asStringOrNull(item.name),
    summarizeToWbsLevel: asIntOrNull(item.summarize_to_wbs_level),
    // A catalogue read states the stored stamp as `last_summarized_on`
    // (`get_state`), a run answer states the run's instant as `summarized_at`
    // (`replace_rows`). Both are Help's "Last Summarized On"; neither is invented.
    lastSummarizedOn: asStringOrNull(item.last_summarized_on ?? item.summarized_at),
    recordRevision: asIntOrNull(item.record_revision),
    rowsWritten: asIntOrNull(item.rows_written),
    error: asStringOrNull(item.error),
    // The period outcome of the run (summarize.py's per-project result). Absent keys stay null or
    // empty so a catalogue row cannot be read as a run that stored nothing.
    spreadsWritten: asIntOrNull(item.spreads_written),
    periodsRead: typeof item.summarize_periods_read === "boolean" ? item.summarize_periods_read : null,
    modesSelected: asStringList(item.period_modes_selected),
    modesApplied: asStringList(item.period_modes_applied),
    modesReplaced: asStringList(item.period_modes_replaced),
    notes: asStringList(item.period_notes),
    rollup: rollupRaw.filter(isRecord).map(rollupRow),
    // The baseline half of the same run (summarize.py's per-project result). Absent keys stay null so
    // a catalogue row cannot be read as a run that rolled nothing.
    baselineRead: asBooleanOrNull(item.baseline_read),
    baselineSourceKind: asStringOrNull(item.baseline_source_kind),
    baselineSourceId: asStringOrNull(item.baseline_source_id),
    baselineRowsWritten: asIntOrNull(item.baseline_rows_written),
    baselineNotes: asStringList(item.baseline_notes),
    baselineRollup: baselineRollupRaw.filter(isRecord).map(baselineRow),
  };
}

/** Strings only: a mode list the server did not send as strings is no list at all. */
function asStringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item) => typeof item === "string").map((item) => String(item))
    : [];
}

function asBooleanOrNull(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

/**
 * The catalogue's `summarize_periods` block. Absent is reported as null rather than as defaults:
 * the dialog has to distinguish "this deployment stores no section" from "the administrator left
 * the section at the printed marks", because ch. 11 printed p. 10 makes the marks the reason a run
 * did or did not store spreads.
 */
export function parseSummarizePeriodsView(value: unknown): SummarizePeriodsView | null {
  if (!isRecord(value)) return null;
  const labels: Record<string, string> = {};
  if (isRecord(value.labels)) {
    for (const [key, label] of Object.entries(value.labels)) {
      if (typeof label === "string") labels[key] = label;
    }
  }
  return {
    byCalendar: value.by_calendar === true,
    byFinancialPeriod: value.by_financial_period === true,
    wbsInterval: typeof value.wbs_interval === "string" ? value.wbs_interval : "",
    resourceInterval:
      typeof value.resource_interval === "string" ? value.resource_interval : "",
    modes: asStringList(value.modes),
    labels,
    intervals: asStringList(value.intervals),
    // A section published before the `read` flag existed was always readable.
    read: value.read === undefined ? true : value.read === true,
  };
}

/**
 * One project's period outcome from a run answer, in the words the printed page uses. Returns null
 * when the row carries no run behind it (a catalogue row) so the caller can leave the cell out
 * rather than claim "0 spreads" for a project that was never summarized.
 */
export function summarizePeriodOutcome(
  row: SummarizeProjectRow,
): { en: string; fa: string } | null {
  // A catalogue row has no run behind it; only the run answer fills these fields.
  if (row.spreadsWritten === null && row.modesSelected.length === 0) return null;
  const named = (modes: string[]) =>
    modes.map((mode) => SUMMARIZE_PERIOD_MODE_LABELS[mode] ?? { en: mode, fa: mode });
  const applied = named(row.modesApplied);
  const replaced = named(row.modesReplaced);
  const join = (items: Array<{ en: string; fa: string }>, sep: string) => ({
    en: items.map((item) => item.en).join(sep),
    fa: items.map((item) => item.fa).join(sep),
  });
  const none = { en: "nothing", fa: "هیچ" };
  const appliedText = applied.length ? join(applied, ", ") : none;
  const replacedText = replaced.length ? join(replaced, ", ") : none;
  return {
    en: `Periods stored for: ${appliedText.en}. Overwritten: ${replacedText.en}. Spread rows: ${row.spreadsWritten ?? 0}.`,
    fa: `دوره‌های ذخیره‌شده: ${appliedText.fa}. بازنویسی‌شده: ${replacedText.fa}. ردیف‌های spread: ${row.spreadsWritten ?? 0}.`,
  };
}

/**
 * The run's own notes, said in the printed page's words. Unknown codes are passed through rather
 * than dropped: a code the dialog has no sentence for is still a fact the register reported, and
 * silently hiding it would leave the run looking cleaner than it was.
 */
export function summarizePeriodNotes(row: SummarizeProjectRow): Array<{ en: string; fa: string }> {
  return row.notes.map((code) => ({
    en: SUMMARIZE_PERIOD_NOTE_TEXT[code]?.en ?? code,
    fa: SUMMARIZE_PERIOD_NOTE_TEXT[code]?.fa ?? code,
  }));
}

/** The chosen source in the dialog's own words; an unlisted kind passes through untranslated. */
export function summarizeBaselineSourceText(kind: string | null): { en: string; fa: string } | null {
  if (kind === null || kind === undefined) return null;
  const known = SUMMARIZE_BASELINE_SOURCE_LABELS[kind];
  return known ? { ...known } : { en: kind, fa: kind };
}

/** The run's baseline notes, said in the printed page's words; an unknown code passes through. */
export function summarizeBaselineNotes(row: SummarizeProjectRow): Array<{ en: string; fa: string }> {
  return row.baselineNotes.map((code) => ({
    en: SUMMARIZE_BASELINE_NOTE_TEXT[code]?.en ?? code,
    fa: SUMMARIZE_BASELINE_NOTE_TEXT[code]?.fa ?? code,
  }));
}

/**
 * What the field holds, as the dialog reads it before a run. The three answers are distinct on
 * purpose: unread is a deployment fact, unassigned is an operator choice, and a named source is the
 * one ch. 11 printed p. 11 of 31 says the command summarizes against.
 */
export function summarizeBaselineFieldText(
  field: SummarizeBaselineField | null
): { en: string; fa: string } | null {
  if (!field) return null;
  if (!field.read) {
    return {
      en: "Project Baseline: this deployment could not read the baseline assignment.",
      fa: "مبنای پروژه: این استقرار نتوانست انتساب خط مبنا را بخواند.",
    };
  }
  if (field.kind === null) {
    return {
      en: "Project Baseline: not assigned. Select a baseline or the current project on the Assign Baselines dialog.",
      fa: "مبنای پروژه: انتساب نیافته. در پنجرهٔ انتساب خطوط مبنا یک مبنا یا پروژهٔ فعلی را انتخاب کنید.",
    };
  }
  const source = summarizeBaselineSourceText(field.kind);
  const named = field.kind === "BASELINE" && field.baselineId ? `${source?.en} (${field.baselineId})` : source?.en;
  const namedFa = field.kind === "BASELINE" && field.baselineId ? `${source?.fa} (${field.baselineId})` : source?.fa;
  const stamp = field.assignedAt ? ` — ${field.assignedAt}` : "";
  return {
    en: `Project Baseline: ${named}${stamp}.`,
    fa: `مبنای پروژه: ${namedFa}${stamp}.`,
  };
}

/**
 * One project's baseline outcome from a run answer, in the printed page's words. Null when the row
 * carries no run behind it (a catalogue row) so the caller leaves the line out rather than reporting
 * "0 baseline rows" for a project that was never summarized.
 */
export function summarizeBaselineOutcome(
  row: SummarizeProjectRow
): { en: string; fa: string } | null {
  if (row.baselineRead === null) return null;
  const stored = row.baselineRowsWritten ?? 0;
  if (!row.baselineRead) {
    return {
      en: `Baseline rows stored: ${stored}. The Project Baseline field could not be read, so the values an earlier run stored were left standing.`,
      fa: `ردیف‌های مبنا ذخیره‌شده: ${stored}. فیلد «مبنای پروژه» خوانده نشد، پس مقادیر ذخیره‌شدهٔ یک اجرای پیشین دست‌نخورده ماند.`,
    };
  }
  const source = summarizeBaselineSourceText(row.baselineSourceKind);
  if (!source) {
    return {
      en: `Baseline rows stored: ${stored}. No baseline is selected for the Project Baseline field, so this run rolled none.`,
      fa: `ردیف‌های مبنا ذخیره‌شده: ${stored}. برای فیلد «مبنای پروژه» مبنایی انتخاب نشده است، پس این اجرا چیزی از مبنا جمع نکرد.`,
    };
  }
  const named =
    row.baselineSourceKind === "BASELINE" && row.baselineSourceId
      ? `${source.en} (${row.baselineSourceId})`
      : source.en;
  const namedFa =
    row.baselineSourceKind === "BASELINE" && row.baselineSourceId
      ? `${source.fa} (${row.baselineSourceId})`
      : source.fa;
  return {
    en: `Baseline rows stored: ${stored}. Source: ${named}.`,
    fa: `ردیف‌های مبنا ذخیره‌شده: ${stored}. منبع: ${namedFa}.`,
  };
}

function fieldRows(items: unknown): SummarizeCatalogueField[] {
  if (!Array.isArray(items)) return [];
  return items
    .filter(isRecord)
    .filter((item) => typeof item.field === "string")
    .map((item) => ({
      helpName: typeof item.help_name === "string" ? item.help_name : String(item.field),
      field: String(item.field),
      engineApplied: item.engine_applied === true,
      reason: asStringOrNull(item.reason),
    }));
}

function unsupportedRows(items: unknown, fields: SummarizeCatalogueField[]): SummarizeUnsupportedField[] {
  if (Array.isArray(items) && items.length > 0) {
    return items
      .filter(isRecord)
      .filter((item) => typeof item.field === "string")
      .map((item) => ({
        helpName: typeof item.help_name === "string" ? item.help_name : String(item.field),
        field: String(item.field),
        reason: typeof item.reason === "string" ? item.reason : "",
      }));
  }
  // `build_summarize_catalogue` publishes the same rows twice by design; if an
  // answer only carries `fields`, the unavailable half is derived from it rather
  // than left out.
  return fields
    .filter((item) => !item.engineApplied)
    .map((item) => ({ helpName: item.helpName, field: item.field, reason: item.reason ?? "" }));
}

/**
 * Parse the catalogue answer. The contract version and kind are load-bearing:
 * the dialog renders a scope pair, a ceiling field and a money table out of
 * them, so a mismatched answer refuses to render rather than guessing.
 */
export function parseSummarizeCatalogue(raw: unknown): SummarizeCatalogue {
  if (!isRecord(raw) || raw.contract_version !== SUMMARIZE_CONTRACT) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  if (raw.kind !== SUMMARIZE_CATALOGUE_KIND) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  const scope = isRecord(raw.scope) ? raw.scope : {};
  const project = isRecord(raw.project) ? raw.project : {};
  const scopes = Array.isArray(raw.scopes)
    ? raw.scopes.map(asScope).filter((item): item is SummarizeScope => item !== null)
    : [];
  const fields = fieldRows(raw.fields);
  const rollupRaw = Array.isArray(raw.rollup) ? raw.rollup : [];
  const projectsRaw = Array.isArray(raw.projects) ? raw.projects : [];
  const wbsRaw = Array.isArray(raw.wbs) ? raw.wbs : [];
  return {
    contractVersion: SUMMARIZE_CONTRACT,
    kind: SUMMARIZE_CATALOGUE_KIND,
    scopeProjectId: asStringOrNull(scope.project_id ?? project.project_id),
    // A deployment that answers with no scope list still has Help's two fly-out
    // choices in its contract (`SUMMARIZE_SCOPES`), so the control is not left empty.
    scopes: scopes.length > 0 ? scopes : [...SUMMARIZE_SCOPES],
    storeAvailable: raw.store_available !== false,
    project: {
      projectId: asStringOrNull(project.project_id),
      summarizeToWbsLevel: asIntOrNull(project.summarize_to_wbs_level),
      lastSummarizedOn: asStringOrNull(project.last_summarized_on),
      recordRevision: asIntOrNull(project.record_revision),
    },
    wbs: wbsRaw
      .filter(isRecord)
      .filter((item) => typeof item.wbs_id === "string")
      .map((item) => ({
        wbsId: String(item.wbs_id),
        code: asStringOrNull(item.code),
        name: asStringOrNull(item.name),
        level: asIntOrNull(item.level),
      })),
    rollup: rollupRaw.filter(isRecord).map(rollupRow),
    projects: projectsRaw.filter(isRecord).map(projectRow),
    fields,
    unsupported: unsupportedRows(raw.unsupported, fields),
    periods: parseSummarizePeriodsView(raw.summarize_periods),
    spreads: (Array.isArray(raw.spreads) ? raw.spreads : []).filter(isRecord).map(spreadRow),
    spreadsTruncated: raw.spreads_truncated === true,
    projectBaseline: parseSummarizeBaselineField(raw.project_baseline),
    baselineRollup: (Array.isArray(raw.baseline_rollup) ? raw.baseline_rollup : [])
      .filter(isRecord)
      .map(baselineRow),
  };
}

/**
 * One `project_summary_periods` row. The register stores a bucket's value as text and its interval
 * only for a calendar row — a financial row's width belongs to the Financial Periods dictionary —
 * so an absent interval stays null rather than becoming the other mode's.
 */
function spreadRow(item: Record<string, unknown>): SummarizeSpreadRow {
  return {
    mode: typeof item.mode === "string" ? item.mode : "",
    subjectKind: asStringOrNull(item.subject_kind),
    subjectId: asStringOrNull(item.subject_id),
    periodKey: asStringOrNull(item.period_key),
    interval: asStringOrNull(item.interval),
    periodStart: asStringOrNull(item.period_start),
    periodEnd: asStringOrNull(item.period_end),
    metric: typeof item.metric === "string" ? item.metric : "",
    value:
      typeof item.value === "string"
        ? item.value
        : typeof item.value === "number"
          ? String(item.value)
          : null,
    currency: asStringOrNull(item.currency),
    summarizedAt: asStringOrNull(item.summarized_at),
  };
}

/**
 * Join the project's WBS nodes with the register's stored rows - Help's table of
 * summary values by level. Every node the account can see is listed, whether or
 * not it has been rolled; a node with no row is what the dialog calls "never
 * summarized", and a row whose values are all null is what it calls "not stored".
 */
export function summarizeNodeRows(catalogue: SummarizeCatalogue | null): SummarizeNodeRow[] {
  if (!catalogue) return [];
  const byNode = new Map(catalogue.rollup.map((row) => [row.wbsId, row]));
  const rows = catalogue.wbs.map((node) => {
    const rollup = byNode.get(node.wbsId) ?? null;
    return {
      ...node,
      stored: rollup !== null,
      rollup,
      empty: rollup !== null && rollupIsEmpty(rollup),
    };
  });
  return rows.sort((left, right) => {
    const level = (left.rollup?.level ?? left.level ?? 0) - (right.rollup?.level ?? right.level ?? 0);
    if (level !== 0) return level;
    return (left.code ?? left.wbsId).localeCompare(right.code ?? right.wbsId);
  });
}

/** The draft a fresh dialog opens with: the stored ceiling and the row's scope. */
export function defaultSummarizeDraft(
  source: SummarizeDialogState | SummarizeCatalogue | null,
  scope?: SummarizeScope | null,
): SummarizeDraft {
  const catalogue = source && "catalogue" in source ? source.catalogue : (source as SummarizeCatalogue | null);
  return {
    scope: scope ?? "open_projects",
    summarizeToWbsLevel: catalogue?.project.summarizeToWbsLevel === null
      || catalogue?.project.summarizeToWbsLevel === undefined
      ? ""
      : String(catalogue.project.summarizeToWbsLevel),
    startingWbsId: "",
  };
}

export function defaultSummarizeState(scope?: SummarizeScope | null): SummarizeDialogState {
  return {
    catalogue: null,
    draft: defaultSummarizeDraft(null, scope),
    busy: false,
    error: null,
    loaded: false,
    result: null,
    runError: null,
    removal: null,
    removalError: null,
  };
}

/**
 * The state a *read* of the summarize catalogue leaves behind.
 *
 * Same split as Level Resources: Help's Summarize row (pages.txt:3729) and its `Alt-T,Z`
 * binding (:2179) document a dialog the operator configures and runs, so the draft's choices
 * stay - the shell's own `close` handler keeps them for the next open on purpose - while
 * `result` and `runError` are the outcome of one particular roll-up, and `removal` and
 * `removalError` of one particular manual removal. Reopening the window after either belongs to an
 * earlier visit must not show its numbers as the current answer.
 */
export function summarizeReadResult(
  previous: SummarizeDialogState,
  requestedScope: SummarizeScope,
  outcome: { ok: true; catalogue: SummarizeCatalogue | null } | { ok: false; error: string },
): SummarizeDialogState {
  const cleared = { ...previous, result: null, runError: null, removal: null, removalError: null, busy: false };
  return outcome.ok
    ? {
        ...cleared,
        catalogue: outcome.catalogue,
        // A first read prefills the ceiling from the register's own stored state; a reload keeps
        // what the user typed.
        draft: previous.loaded ? previous.draft : defaultSummarizeDraft(outcome.catalogue, requestedScope),
        loaded: true,
        error: null,
      }
    : { ...cleared, loaded: false, error: outcome.error };
}

/** Read the dialog's three controls over the previous draft. */
export function readSummarizeForm(
  data: { get(name: string): FormDataEntryValue | null },
  previous: SummarizeDraft,
): SummarizeDraft {
  // A control the form does not carry is not a control the user emptied: `null` keeps the
  // value the dialog was opened with, an empty string is the user having cleared the box.
  const read = (name: string): string | null => {
    const value = data.get(name);
    return typeof value === "string" ? value.trim() : null;
  };
  const scope = asScope(read("summarizeScope") ?? "");
  return {
    // A form read that cannot see the radio (nothing checked) keeps the scope the
    // dialog was opened with instead of silently switching which projects the run
    // addresses. The two other controls follow the same rule: dropping the stored
    // ceiling on a form read that could not see it would summarize deeper than the
    // project's own setting on the next Run.
    scope: scope ?? previous.scope,
    summarizeToWbsLevel: read("summarizeToWbsLevel") ?? previous.summarizeToWbsLevel,
    startingWbsId: read("summarizeStartingWbs") ?? previous.startingWbsId,
  };
}

export function readSummarizeAction(value: FormDataEntryValue | null): SummarizeAction {
  const text = typeof value === "string" ? value.trim() : "";
  if (text === "run" || text === "reload" || text === "scope" || text === "remove") return text;
  return "close";
}

/**
 * The modes a form's removal checkboxes named, in the register's own order.
 *
 * `getAll` because a checkbox group is the one multi-valued control here; a shell fake that can only
 * `get` sees the first checked mode, which is the conservative reading rather than none. A mode the
 * register does not know is dropped here as well as refused by the server, so a tampered form cannot
 * turn the removal into a request for something else.
 */
export function readSummarizeRemovalModes(data: {
  getAll?: (name: string) => FormDataEntryValue[];
  get?: (name: string) => FormDataEntryValue | null;
}): string[] {
  const values =
    typeof data.getAll === "function"
      ? data.getAll("summarizeRemoveMode")
      : [data.get?.("summarizeRemoveMode") ?? ""].filter((value) => value !== "");
  const picked = values
    .map((value) => (typeof value === "string" ? value.trim() : ""))
    .filter((value) => SUMMARIZE_PERIOD_MODE_ORDER.includes(value));
  return SUMMARIZE_PERIOD_MODE_ORDER.filter((mode) => picked.includes(mode));
}

/** The modes the stored spreads actually hold, in the order the tab prints them (ch. 11 p. 9).
 *
 * The removal's checkbox list is built from this, so the dialog offers a box only for a mode the
 * register can answer rows for. A mode with no rows has nothing to remove, and offering it would put
 * a control on screen whose click can only report zero.
 */
export function summarizeStoredModes(catalogue: SummarizeCatalogue | null): string[] {
  const present = new Set(
    (catalogue?.spreads ?? [])
      .map((row) => (typeof row.mode === "string" ? row.mode.trim() : ""))
      .filter((mode) => mode !== ""),
  );
  return SUMMARIZE_PERIOD_MODE_ORDER.filter((mode) => present.has(mode));
}

/**
 * The scope a fly-out command names: `dialog.summarize.open_projects` and
 * `dialog.summarize.all_projects` are Help's Alt-T, Z, O and Alt-T, Z, A. A bare
 * `dialog.summarize` (Alt-T, Z, the menu row and the rail icon) carries no scope
 * and keeps whatever the dialog holds.
 */
export function summarizeScopeOfCommand(command: string): SummarizeScope | null {
  if (!command.startsWith("dialog.summarize.")) return null;
  return asScope(command.slice("dialog.summarize.".length));
}

/**
 * The stated reasons Run refuses to write. The server validates the same rules
 * (`summarize_request_from_payload`), so a value refused here is refused for the
 * reason the register would answer with, not an invented one.
 */
export function summarizeDraftIssues(
  draft: SummarizeDraft,
  catalogue: SummarizeCatalogue | null,
): SummarizeIssue[] {
  const issues: SummarizeIssue[] = [];
  if (!asScope(draft.scope)) issues.push({ field: "scope", message: "SUMMARIZE_SCOPE_INVALID" });
  const levelText = draft.summarizeToWbsLevel.trim();
  if (levelText !== "") {
    const level = Number(levelText);
    // Help's field is a whole number of levels; the request validator refuses a
    // non-integer or a level below 1, so the dialog says so before the POST.
    if (!Number.isFinite(level) || !Number.isInteger(level) || level < 1) {
      issues.push({ field: "summarizeToWbsLevel", message: "SUMMARIZE_WBS_LEVEL_INVALID" });
    }
  }
  const starting = draft.startingWbsId.trim();
  if (starting !== "" && catalogue && !catalogue.wbs.some((node) => node.wbsId === starting)) {
    issues.push({ field: "startingWbsId", message: "SUMMARIZE_STARTING_WBS_NOT_FOUND" });
  }
  return issues;
}

function levelOrNull(text: string): number | null {
  const value = asIntOrNull(text.trim());
  if (text.trim() === "") return null;
  return value;
}

/**
 * Run's body: exactly the keys `summarize_request_from_payload` accepts, because
 * an unknown key is refused with `SUMMARIZE_REQUEST_UNKNOWN_FIELDS`.
 *
 * The compare-and-set map can only name a revision the answer carried. The
 * catalogue publishes one (`project.record_revision`, the current project's
 * register state); the visible project list publishes only ids and names, so the
 * other projects in an All Projects run are left out of the map rather than given
 * a fabricated `0`, which would turn a stale read into a silent overwrite.
 * `open_project_ids` is Help's Open Projects half: the tab set the client knows,
 * which `_summarize_targets` unions with the project in the path.
 */
export function buildSummarizeRunBody(
  draft: SummarizeDraft,
  catalogue: SummarizeCatalogue | null,
  openProjectIds: readonly string[] = [],
): Record<string, unknown> {
  const expectedRevisions: Record<string, number> = {};
  const primary = catalogue?.project.projectId ?? catalogue?.scopeProjectId ?? null;
  if (primary && catalogue?.project.recordRevision !== null && catalogue?.project.recordRevision !== undefined) {
    expectedRevisions[primary] = catalogue.project.recordRevision;
  }
  for (const row of catalogue?.projects ?? []) {
    if (!row.projectId || row.recordRevision === null || row.projectId in expectedRevisions) continue;
    expectedRevisions[row.projectId] = row.recordRevision;
  }
  const starting = draft.startingWbsId.trim();
  const openIds = [...new Set(openProjectIds.map((id) => id.trim()).filter((id) => id !== ""))];
  return {
    contract_version: SUMMARIZE_CONTRACT,
    scope: draft.scope,
    starting_wbs_id: starting === "" ? null : starting,
    summarize_to_wbs_level: levelOrNull(draft.summarizeToWbsLevel),
    expected_revisions: expectedRevisions,
    open_project_ids: draft.scope === "open_projects" ? openIds : [],
  };
}

/** Parse the run answer into the rows and counters the result table shows. */
export function parseSummarizeRunResult(raw: unknown): SummarizeRunResult {
  if (!isRecord(raw) || raw.contract_version !== SUMMARIZE_CONTRACT) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  if (raw.kind !== SUMMARIZE_RESULT_KIND) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  const projectsRaw = Array.isArray(raw.projects) ? raw.projects : [];
  const errorsRaw = Array.isArray(raw.errors) ? raw.errors : [];
  return {
    contractVersion: SUMMARIZE_CONTRACT,
    kind: SUMMARIZE_RESULT_KIND,
    scope: scopeChoiceOf(raw.scope),
    summarizeToWbsLevel: asIntOrNull(raw.summarize_to_wbs_level),
    startingWbsId: asStringOrNull(raw.starting_wbs_id),
    projects: projectsRaw.filter(isRecord).map(projectRow),
    projectsRun: asIntOrNull(raw.projects_run),
    projectsFailed: asIntOrNull(raw.projects_failed),
    rowsWritten: asIntOrNull(raw.rows_written),
    baselineRowsWritten: asIntOrNull(raw.baseline_rows_written),
    baselineRead: asBooleanOrNull(raw.baseline_read),
    baselineSourceKinds: asStringList(raw.baseline_source_kinds),
    baselineNotes: asStringList(raw.baseline_notes),
    errors: errorsRaw
      .filter(isRecord)
      .map((item) => ({ projectId: asStringOrNull(item.project_id), code: asStringOrNull(item.code) ?? "" })),
  };
}

/** The instant "Last Summarized On" reports: the run's own stamp, else the stored one. */
export function summarizeLastRunOn(
  state: SummarizeDialogState,
): string | null {
  const fromRun = state.result?.projects.find((row) => row.lastSummarizedOn)?.lastSummarizedOn ?? null;
  return fromRun ?? state.catalogue?.project.lastSummarizedOn ?? null;
}

function summarizePath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/summarize`;
}

/** The catalogue read the dialog opens with. */
export async function loadSummarizeCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<SummarizeCatalogue> {
  const result = await transport.get<unknown>(summarizePath(context), context);
  if (!result.ok) throw new Error(result.error.code);
  return parseSummarizeCatalogue(result.data);
}

/**
 * The roll-up write: the same route, POSTed, parsed by the run-result shape.
 * A refused run throws the server's stable code (`SUMMARIZE_REVISION_CONFLICT`,
 * `SUMMARIZE_STORE_UNAVAILABLE`, a privilege denial) so the dialog shows the
 * reason instead of a success message.
 */
export async function runSummarize(
  transport: ApiTransport,
  context: ProjectContext,
  body: Record<string, unknown>,
  idempotencyKey?: string,
): Promise<SummarizeRunResult> {
  const result = await transport.post<Record<string, unknown>, unknown>(
    summarizePath(context),
    body,
    context,
    idempotencyKey,
  );
  if (!result.ok) throw new Error(result.error.code);
  return parseSummarizeRunResult(result.data);
}

/**
 * The removal body: the modes the checkboxes named, plus the register revision the catalogue read
 * carried. No empty list is ever sent — the server refuses one, and a client that sent it would be
 * asking to clear every spread the project holds, which is not what ch. 11 printed p. 10 describes.
 */
export function buildSummarizeRemovalBody(
  modes: readonly string[],
  catalogue: SummarizeCatalogue | null,
): Record<string, unknown> {
  const selected = SUMMARIZE_PERIOD_MODE_ORDER.filter((mode) => modes.includes(mode));
  if (selected.length === 0) throw new Error("SUMMARIZE_REMOVAL_MODES_REQUIRED");
  const revision = catalogue?.project.recordRevision;
  return {
    contract_version: SUMMARIZE_CONTRACT,
    modes: selected,
    expected_revision: revision === null || revision === undefined ? null : revision,
  };
}

/** Parse the removal answer, refusing a body that is not one. */
export function parseSummarizeRemovalResult(raw: unknown): SummarizeRemovalResult {
  if (!isRecord(raw) || raw.contract_version !== SUMMARIZE_CONTRACT) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  if (raw.kind !== SUMMARIZE_REMOVAL_RESULT_KIND) {
    throw new Error("SUMMARIZE_CONTRACT_MISMATCH");
  }
  return {
    contractVersion: SUMMARIZE_CONTRACT,
    kind: SUMMARIZE_REMOVAL_RESULT_KIND,
    projectId: asStringOrNull(raw.project_id),
    modesRemoved: asStringList(raw.modes_removed),
    rowsRemoved: asIntOrNull(raw.rows_removed),
    rowsPerMode: asCountMap(raw.rows_per_mode),
    standingPerMode: asCountMap(raw.standing_per_mode),
    recordRevision: asIntOrNull(raw.record_revision),
  };
}

/** The counts the register states per mode; a non-integer entry is dropped, not guessed at zero. */
function asCountMap(value: unknown): Record<string, number> {
  if (!isRecord(value)) return {};
  const counts: Record<string, number> = {};
  for (const [key, entry] of Object.entries(value)) {
    const count = asIntOrNull(entry);
    if (count !== null) counts[key] = count;
  }
  return counts;
}

/**
 * Ch. 11 printed p. 10's manual step, DELETEd against the same route the dialog reads.
 *
 * A refused removal throws the server's stable code (`SUMMARIZE_REVISION_CONFLICT`,
 * `PRIVILEGE_DENIED`, `SUMMARIZE_PERIOD_MODE_INVALID`), the same shape a refused run keeps, and a
 * transport with no DELETE verb says so rather than falling back to a POST that would roll values.
 */
export async function removeSummarizeSpreads(
  transport: ApiTransport,
  context: ProjectContext,
  body: Record<string, unknown>,
): Promise<SummarizeRemovalResult> {
  if (typeof transport.delete !== "function") throw new Error("SUMMARIZE_TRANSPORT_DELETE_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    `${summarizePath(context)}/spreads`,
    body,
    context,
  );
  if (!result.ok) throw new Error(result.error.code);
  return parseSummarizeRemovalResult(result.data);
}
