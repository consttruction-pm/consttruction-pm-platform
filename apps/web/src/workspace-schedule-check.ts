import { readStoredValue, writeStoredValue, type PreferenceStorage } from "./workspace-preferences.js";
import type { ScheduleCheck, ScheduleCheckSeverityValue } from "./schedule-cycle.js";

/**
 * Tools > Check Schedule (Help v26 p.73 toolbar row, p.34 dialog reference,
 * chapter 6 "Checking Schedules").
 *
 * Help's dialog is a parameter sheet: each analysis is a checkbox plus a target
 * percentage, grouped on three tabs, and "Check Schedule" runs the analysis and
 * produces the report. CUBI already owns the analysis - the schedule query
 * answers with a `p6-schedule-check.v1` block whose rules, severities, counts
 * and findings are computed by
 * `src/construction_pm/scheduling/schedule_checks.py` from the immutable
 * calculation input. What the workspace was missing is the documented command
 * path and the parameter/target half of the contract, so this module owns
 * exactly that: the Help parameter set, the persisted per-project targets, and
 * the pass/fail arithmetic over the server's numbers.
 *
 * The browser never infers a rule and never recomputes a count. It only divides
 * the server's count by the authoritative population it is checking against and
 * compares that with the user's target, which is what Help's "percentage of
 * activities" wording describes.
 */

export const SCHEDULE_CHECK_API_VERSION = "p6-schedule-check.v1";

/** Help's three Check Schedule tabs. */
export type ScheduleCheckTab = "relationships" | "dates" | "constraints";

/**
 * One entry of the parameter sheet. `ruleId` is the server rule that answers
 * for this Help parameter; `population` says what the server counts are divided
 * by, which is Help's own phrasing ("percentage of activities", "percentage of
 * relationships").
 */
export type ScheduleCheckParameter = {
  ruleId: string;
  tab: ScheduleCheckTab;
  label: { en: string; fa: string };
  helpPage: number;
  population: "activities" | "relationships";
  /** Help's default is that the analysis runs; the target is the shipped value. */
  defaultEnabled: boolean;
  defaultTargetPercent: number;
};

// The thirteen rules SCHEDULE_CHECK_RULES emits, in Help's tab and label order. A
// rule can only appear here while src/construction_pm/scheduling/schedule_checks.py
// still declares it, because an unchecked checkbox would promise an analysis the
// product does not run.
export const SCHEDULE_CHECK_PARAMETERS: readonly ScheduleCheckParameter[] = [
  {
    ruleId: "OPEN_START",
    tab: "relationships",
    label: { en: "Logic - Activities missing predecessors", fa: "منطق - فعالیت‌هایی که پیش‌نیاز ندارند" },
    helpPage: 124,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 10,
  },
  {
    ruleId: "OPEN_FINISH",
    tab: "relationships",
    label: { en: "Logic - Activities missing successors", fa: "منطق - فعالیت‌هایی که پس‌نیاز ندارند" },
    helpPage: 124,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 10,
  },
  {
    ruleId: "NEGATIVE_LAG",
    tab: "relationships",
    label: { en: "Negative Lags - Relationships with a lag duration of less than 0", fa: "تاخیر منفی - رابطاتی با lag کمتر از صفر" },
    helpPage: 124,
    population: "relationships",
    defaultEnabled: true,
    defaultTargetPercent: 0,
  },
  // Help's remaining Relationships and Assignments parameters (pages.txt:34428-34461,
  // printed p. 124 of 187). Each ruleId is now declared by SCHEDULE_CHECK_RULES, which is
  // what the comment above allows: no checkbox here points at an analysis the engine lacks.
  {
    ruleId: "POSITIVE_LAG",
    tab: "relationships",
    label: { en: "Positive Lags - Relationships with a positive lag duration", fa: "تاخیر مثبت - رابطاتی با lag مثبت" },
    helpPage: 124,
    population: "relationships",
    defaultEnabled: true,
    defaultTargetPercent: 25,
  },
  {
    ruleId: "LONG_LAG",
    tab: "relationships",
    label: {
      en: "Long Lags - Relationships with a lag duration greater than 44 working days (352 hours)",
      fa: "تاخیر بلند - رابطاتی با lag بیشتر از ۴۴ روز کاری (۳۵۲ ساعت)",
    },
    helpPage: 124,
    population: "relationships",
    defaultEnabled: true,
    defaultTargetPercent: 5,
  },
  {
    ruleId: "NON_FINISH_TO_START",
    tab: "relationships",
    label: { en: "Relationship Types - The majority of relationships should be Finish to Start", fa: "نوع رابط - بیشتر رابط‌ها باید Finish to Start باشند" },
    helpPage: 124,
    population: "relationships",
    defaultEnabled: true,
    defaultTargetPercent: 10,
  },
  {
    ruleId: "OUT_OF_SEQUENCE",
    tab: "relationships",
    label: { en: "Out of Sequence - Activities completed or in progress before a predecessor", fa: "خارج از توالی - فعالیت‌های انجام‌شده یا در جریان پیش از پایان پیش‌نیاز" },
    helpPage: 124,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 0,
  },
  {
    ruleId: "DANGLING_START",
    tab: "relationships",
    label: { en: "Dangling Start - Activities with start dates that are not driven by predecessors", fa: "آغاز معلق - فعالیت‌هایی که تاریخ آغازشان از پیش‌نیازها نمی‌آید" },
    helpPage: 124,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 5,
  },
  {
    ruleId: "DANGLING_FINISH",
    tab: "relationships",
    label: { en: "Dangling Finish - Activities with finish dates that do not drive successors", fa: "پایان معلق - فعالیت‌هایی که تاریخ پایان‌شان پس‌نیازها را پیش نمی‌برد" },
    helpPage: 125,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 5,
  },

  {
    ruleId: "NEGATIVE_FLOAT",
    tab: "dates",
    label: { en: "Negative Float - Activities with a total float less than 0", fa: "شناوری منفی - فعالیت‌هایی با شناوری کل کمتر از صفر" },
    helpPage: 52,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 0,
  },
  // Help's "Activities with invalid progress dates" (pages.txt:30734-30741, printed p. 52
  // of 187). The engine reports the analysis only when a data date exists, and says so in
  // the block's not_run census when it does not, so this row can be skipped but never green
  // on an analysis that did not run.
  {
    ruleId: "INVALID_PROGRESS_DATE",
    tab: "dates",
    label: { en: "Invalid Progress Dates - Dates that contradict the data date for the activity status", fa: "تاریخ‌های نامعتبر پیشرفت - تاریخ‌های در تضاد با تاریخ داده بر اساس وضعیت فعالیت" },
    helpPage: 52,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 0,
  },
  // Help's "Constraints" tab of the Check Schedule dialog (pages.txt:30042-30058, printed
  // p. 39 of 187) states both analyses and both exclusions: the hard and soft percentages are
  // of activities, and "Completed activities, WBS Summary activities, Level of Effort
  // activities, and start constraints applied to started activities are not included in this
  // analysis". The server applies that shrink and prints the base under `rules[].analysed`.
  {
    ruleId: "MANDATORY_CONSTRAINT",
    tab: "constraints",
    label: { en: "Hard Constraints - Constraints that prevent activities being moved", fa: "قید سخت - قیدهایی که مانع جابه‌جایی فعالیت می‌شوند" },
    helpPage: 39,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 5,
  },
  {
    ruleId: "ACTIVITY_CONSTRAINT",
    tab: "constraints",
    label: { en: "Soft Constraints - Constraints that do not prevent activities being moved", fa: "قید نرم - قیدهایی که مانع جابه‌جایی فعالیت نمی‌شوند" },
    helpPage: 39,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 25,
  },
];

/**
 * Help parameters the platform cannot offer yet. The dialog prints this note
 * instead of rendering inert checkboxes: every entry is a Check Schedule Report
 * analysis whose rule is absent from SCHEDULE_CHECK_RULES, so a percentage would
 * be invented in the browser.
 *
 * Two different kinds of gap live here, and they must not be merged. An analysis
 * below has no rule at all: the engine cannot compute it from the calculation
 * input this build stores. An analysis the engine does declare but could not run
 * on a given schedule is not listed here - it leaves "rules" and appears in the
 * payload's "not_run" census with the reason, so it reads as skipped rather than
 * as a clean zero.
 */
export const SCHEDULE_CHECK_UNEVALUATED: readonly { id: string; en: string; fa: string }[] = [
  // Help (engineering-v26 pages.txt:16228, 16230, printed p. 35 of 61) leaves the
  // threshold to the operator ("greater than x"), and the Check Schedule settings
  // this build carries have a target percentage but no threshold field, so the
  // engine would have to invent the number that decides the analysis.
  { id: "thresholds", en: "Large Float and Large Durations - Help takes the threshold from the operator, and this build has no field to carry it", fa: "شناوری بزرگ و مدت‌های بزرگ - در Help آستانه را کاربر تعیین می‌کند و این نسخه جایی برای نگه‌داشتن آن ندارد" },
  // Help pages.txt:16233: "Activities that do not have an expense or a resource
  // assigned". Assignments are not part of the calculation input the scheduler
  // returns, so the check layer cannot see them. Owned with resources, not here.
  { id: "assignments", en: "Resources/Cost - Activities with no resource or expense assigned; assignments are outside the calculation input this check reads", fa: "منبع/هزینه - فعالیت‌های بی‌منبع یا بی‌هزینه؛ تخصیص‌ها در دستیار محاسبه‌ای که این بررسی می‌خواند نیست" },
  // Help pages.txt:16234-16236, 30742-30750: Late Activities, Baseline and BEI all
  // compare the schedule against the project baseline. With no baseline assigned the
  // comparison has no reference, so the analysis is refused rather than scored 100.
  { id: "baseline", en: "Late Activities, Baseline and BEI - each one needs the project baseline to compare against", fa: "فعالیت‌های عقب‌افتاده، خط پایه و BEI - هر سه برای مقایسه به خط پایهٔ پروژه نیاز دارند" },
  // Help pages.txt:16236: "Activities with links to closed projects". A single
  // project's calculation input cannot see another project's activities at all.
  { id: "other-projects", en: "Links to Closed Projects - the check reads one project's calculation input and cannot see another project", fa: "پیوندها به پروژه‌های بسته - این بررسی دستیار محاسبهٔ یک پروژه را می‌خواند و پروژهٔ دیگر را نمی‌بیند" },
];

export function scheduleCheckParameter(ruleId: string): ScheduleCheckParameter | null {
  return SCHEDULE_CHECK_PARAMETERS.find((parameter) => parameter.ruleId === ruleId) ?? null;
}

/** Help's tab strip, in the order the dialog shows it. */
export const SCHEDULE_CHECK_TABS: readonly { id: ScheduleCheckTab; label: { en: string; fa: string } }[] = [
  { id: "relationships", label: { en: "Relationships and Assignments", fa: "رابط‌ها و تخصیص‌ها" } },
  { id: "dates", label: { en: "Dates and Durations", fa: "تاریخ‌ها و مدت‌ها" } },
  { id: "constraints", label: { en: "Constraints", fa: "قیدها" } },
];

export function scheduleCheckTabLabel(tab: ScheduleCheckTab): { en: string; fa: string } {
  return SCHEDULE_CHECK_TABS.find((entry) => entry.id === tab)?.label ?? SCHEDULE_CHECK_TABS[0].label;
}

export function isScheduleCheckTab(value: unknown): value is ScheduleCheckTab {
  return typeof value === "string" && SCHEDULE_CHECK_TABS.some((entry) => entry.id === value);
}

export function scheduleCheckParametersForTab(tab: ScheduleCheckTab): ScheduleCheckParameter[] {
  return SCHEDULE_CHECK_PARAMETERS.filter((parameter) => parameter.tab === tab);
}

/** The editable half of the sheet: which analyses run and what target each allows. */
export type ScheduleCheckSettings = {
  enabled: Record<string, boolean>;
  targetPercent: Record<string, number>;
};

/** What the dialog's footer buttons ask the host to do, in Help's order. */
export type ScheduleCheckAction = "run" | "save" | "default" | "copy" | "report";

export function readScheduleCheckAction(value: unknown): ScheduleCheckAction | null {
  return value === "run" || value === "save" || value === "default" || value === "copy" || value === "report"
    ? value
    : null;
}

export const SCHEDULE_CHECK_STORAGE_PREFIX = "cubi:workspace-schedule-check:v1";
export const SCHEDULE_CHECK_TARGET_MAX_PERCENT = 100;

export function defaultScheduleCheckSettings(): ScheduleCheckSettings {
  const enabled: Record<string, boolean> = {};
  const targetPercent: Record<string, number> = {};
  for (const parameter of SCHEDULE_CHECK_PARAMETERS) {
    enabled[parameter.ruleId] = parameter.defaultEnabled;
    targetPercent[parameter.ruleId] = parameter.defaultTargetPercent;
  }
  return { enabled, targetPercent };
}

function isRuleId(value: unknown): value is string {
  return typeof value === "string" && SCHEDULE_CHECK_PARAMETERS.some((parameter) => parameter.ruleId === value);
}

/**
 * Fail-closed parse. Anything the sheet does not know is dropped, a missing
 * entry falls back to the shipped default, and a target outside 0-100 is
 * rejected rather than clamped, so a corrupt register cannot silently invert a
 * pass into a fail.
 */
export function parseScheduleCheckSettings(value: unknown): ScheduleCheckSettings {
  const settings = defaultScheduleCheckSettings();
  if (!value || typeof value !== "object" || Array.isArray(value)) return settings;
  const raw = value as Record<string, unknown>;
  const enabled = raw.enabled;
  if (enabled && typeof enabled === "object" && !Array.isArray(enabled)) {
    for (const [ruleId, state] of Object.entries(enabled as Record<string, unknown>)) {
      if (isRuleId(ruleId) && typeof state === "boolean") settings.enabled[ruleId] = state;
    }
  }
  const targets = raw.targetPercent;
  if (targets && typeof targets === "object" && !Array.isArray(targets)) {
    for (const [ruleId, percent] of Object.entries(targets as Record<string, unknown>)) {
      if (!isRuleId(ruleId)) continue;
      if (typeof percent !== "number" || !Number.isFinite(percent) || percent < 0 || percent > SCHEDULE_CHECK_TARGET_MAX_PERCENT) {
        continue;
      }
      settings.targetPercent[ruleId] = Math.round(percent * 100) / 100;
    }
  }
  return settings;
}

export function readScheduleCheckForm(form: FormData, previous: ScheduleCheckSettings): ScheduleCheckSettings {
  const settings = { enabled: { ...previous.enabled }, targetPercent: { ...previous.targetPercent } };
  for (const parameter of SCHEDULE_CHECK_PARAMETERS) {
    // An unchecked checkbox submits nothing at all, which is exactly "off".
    settings.enabled[parameter.ruleId] = form.get(`checkEnabled${parameter.ruleId}`) === "1";
    const raw = form.get(`checkTarget${parameter.ruleId}`);
    const percent = typeof raw === "string" ? Number(raw) : Number.NaN;
    if (Number.isFinite(percent) && percent >= 0 && percent <= SCHEDULE_CHECK_TARGET_MAX_PERCENT) {
      settings.targetPercent[parameter.ruleId] = Math.round(percent * 100) / 100;
    }
  }
  return settings;
}

export function scheduleCheckStorageKey(userId: string, projectId: string): string {
  return `${SCHEDULE_CHECK_STORAGE_PREFIX}:${userId || "anon"}:${projectId || "none"}`;
}

/**
 * Help p.34: "Each project can have its own configuration of these settings."
 * The register is therefore per user and per project, like Page Setup. It stores
 * a check-parameter sheet, not project data, so it needs no server contract and
 * cannot change a schedule; a lost or corrupt entry falls back to the shipped
 * defaults instead of guessing.
 */
export function readScheduleCheckSettings(
  userId: string,
  projectId: string,
  storage?: PreferenceStorage | null,
): ScheduleCheckSettings {
  const raw = readStoredValue(scheduleCheckStorageKey(userId, projectId), storage);
  if (!raw) return defaultScheduleCheckSettings();
  try {
    return parseScheduleCheckSettings(JSON.parse(raw));
  } catch {
    return defaultScheduleCheckSettings();
  }
}

export function writeScheduleCheckSettings(
  userId: string,
  projectId: string,
  settings: ScheduleCheckSettings,
  storage?: PreferenceStorage | null,
): void {
  writeStoredValue(
    scheduleCheckStorageKey(userId, projectId),
    JSON.stringify(parseScheduleCheckSettings(settings)),
    storage,
  );
}

export type ScheduleCheckResultRow = {
  ruleId: string;
  tab: ScheduleCheckTab;
  label: { en: string; fa: string };
  severity: ScheduleCheckSeverityValue;
  population: "activities" | "relationships";
  populationSize: number;
  /**
   * The population this analysis read, from the server's own base, or null when the rule had
   * no exclusion clause and read ``populationSize``. Kept apart from the divisor so a report
   * can say "2 of 4 finished-free activities, in a project of 8" instead of hiding the work
   * Help took out of the analysis.
   */
  analysedSize: number | null;
  /** What ``percent`` divides by: the analysed base when there is one, else the population. */
  baseSize: number;
  count: number;
  /** Null when nothing can be honestly divided: unchecked, unseen population, or an analysis the engine did not run. */
  percent: number | null;
  targetPercent: number;
  /** False when the population is empty: there is nothing to have failed. */
  measurable: boolean;
  status: "pass" | "fail" | "skipped";
  /**
   * Why an enabled row reads "skipped" on the server's say-so: the engine declared the
   * analysis and could not run it, with the engine's own reason. Null when the row ran,
   * and null when the operator unchecked it - the checkbox already says that.
   */
  notRunReason: string | null;
};

export type ScheduleCheckReport = {
  generatedAt: string;
  projectId: string;
  projectRevision: number;
  snapshotId: string;
  population: { activities: number; relationships: number };
  populationExposed: boolean;
  rows: ScheduleCheckResultRow[];
  totals: { pass: number; fail: number; skipped: number; findings: number };
};

function percentOf(count: number, size: number): number {
  if (size <= 0) return 0;
  return Math.round((count / size) * 10000) / 100;
}

/**
 * Apply the parameter sheet to a server check block. Rules the user unchecked
 * stay in `rows` with status "skipped" so the report shows what was not
 * analyzed; a rule the server did not answer for is reported as skipped too,
 * which is how a stale register reveals itself instead of passing silently. When
 * the block's census names the rule, `notRunReason` carries the engine's own
 * words, so "skipped" says whether the operator or the schedule caused it.
 */
export function evaluateScheduleCheck(
  check: ScheduleCheck,
  settings: ScheduleCheckSettings,
  generatedAt = new Date().toISOString(),
): ScheduleCheckReport {
  const population = check.population;
  const rows = SCHEDULE_CHECK_PARAMETERS.map((parameter): ScheduleCheckResultRow => {
    const answered = check.rules.find((rule) => rule.ruleId === parameter.ruleId) ?? null;
    const unanalyzed = check.notRun.find((entry) => entry.ruleId === parameter.ruleId) ?? null;
    const size = parameter.population === "relationships" ? population.relationships : population.activities;
    const enabled = settings.enabled[parameter.ruleId] !== false;
    const target = settings.targetPercent[parameter.ruleId] ?? parameter.defaultTargetPercent;
    const count = answered ? answered.count : 0;
    // Help's exclusion clause can shrink what one analysis reads. When the server prints that
    // base, the percentage divides by it; the whole-project population stays visible beside it so
    // nobody mistakes a finished schedule for a checked one.
    const analysedSize = answered?.analysed ?? null;
    const baseSize = analysedSize ?? size;
    const measurable = enabled && baseSize > 0 && (analysedSize !== null || check.populationExposed);
    // No answer, no percentage: an analysis that did not run shows a dash rather than the
    // 0% that would read as "checked and clean" in the same row that says "not checked".
    const percent = answered && measurable ? percentOf(answered.count, baseSize) : null;
    return {
      ruleId: parameter.ruleId,
      tab: parameter.tab,
      label: parameter.label,
      severity: answered ? answered.severity : "INFO",
      population: parameter.population,
      populationSize: size,
      analysedSize,
      baseSize,
      count,
      percent,
      targetPercent: target,
      measurable,
      status: !enabled || !answered ? "skipped" : measurable ? (percent! <= target ? "pass" : "fail") : "skipped",
      notRunReason: enabled && !answered ? unanalyzed?.reason ?? null : null,
    };
  });
  return {
    generatedAt,
    projectId: check.scope.projectId,
    projectRevision: check.scope.projectRevision,
    snapshotId: check.snapshotId,
    population: check.population,
    populationExposed: check.populationExposed,
    rows,
    totals: {
      pass: rows.filter((row) => row.status === "pass").length,
      fail: rows.filter((row) => row.status === "fail").length,
      skipped: rows.filter((row) => row.status === "skipped").length,
      findings: check.total,
    },
  };
}

/**
 * Everything the Check Schedule dialog renders from: the sheet state plus the
 * last report, if one has been produced in this session. Kept as one object so
 * the shell, the dialog markup and main.ts share a single shape.
 */
export type ScheduleCheckDialogState = {
  tab: ScheduleCheckTab;
  settings: ScheduleCheckSettings;
  /** Help's "Use Check Schedule parameters from" list: the projects the user can open. */
  projects: { id: string; label: string }[];
  copyFromProjectId: string;
  reportFileName: string;
  report: ScheduleCheckReport | null;
  running: boolean;
  error: string | null;
};

export function scheduleCheckDefaultFileName(projectId: string): string {
  return scheduleCheckReportFileName(projectId, new Date().toISOString());
}

export function formatScheduleCheckPercent(percent: number | null, locale: string): string {
  if (percent === null) return "—";
  return `${percent.toLocaleString(locale === "fa" ? "fa-IR" : "en-US")}%`;
}

/**
 * Help p.34 gives the dialog a "Save Report To" field. A browser cannot write a
 * UNC path, so the report is produced as a CSV the user saves through the
 * download the platform already uses elsewhere; this is that file's content.
 */
export function renderScheduleCheckCsv(report: ScheduleCheckReport): string {
  const header = ["Parameter", "Tab", "Severity", "Population", "Population size", "Analysed base", "Findings", "Percent", "Target percent", "Result", "Not analysed reason"];
  const lines = report.rows.map((row) => [
    row.label.en,
    row.tab,
    row.severity,
    row.population,
    String(row.populationSize),
    // The base the percentage above divides by, printed even when it is the whole population,
    // so a saved report cannot be re-divided wrongly by whoever opens it next.
    String(row.baseSize),
    String(row.count),
    row.percent === null ? "" : String(row.percent),
    String(row.targetPercent),
    row.status,
    row.notRunReason ?? "",
  ]);
  return [header, ...lines]
    .map((cells) => cells.map((cell) => (/[",\n]/.test(cell) ? `"${cell.replace(/"/g, '""')}"` : cell)).join(","))
    .join("\r\n");
}

export function scheduleCheckReportFileName(projectId: string, generatedAt: string): string {
  const stamp = generatedAt.slice(0, 19).replace(/[-:]/g, "").replace("T", "-");
  const safeId = projectId.replace(/[^A-Za-z0-9._-]/g, "_").slice(0, 40) || "project";
  return `check-schedule-${safeId}-${stamp}.csv`;
}
