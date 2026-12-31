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
 * exactly that: the Help parameter set, the persisted per-project targets and
 * thresholds, and the pass/fail arithmetic over the server's numbers.
 *
 * The browser never infers a rule and never recomputes a count. It only divides
 * the server's count by the authoritative population it is checking against and
 * compares that with the user's target, which is what Help's "percentage of
 * activities" wording describes. A threshold is different: it is an input, so the
 * sheet sends it with the request and reads the applied value back out of the
 * answer before it judges anything the threshold decided.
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
  /**
   * Set when Help leaves the analysis a threshold to compare against, so the sheet has to carry
   * an operator-editable number. The key is the one the engine reads in
   * `constraints.schedule_check_thresholds` and echoes back under `thresholds`
   * (THRESHOLD_KEYS in src/construction_pm/scheduling/schedule_checks.py).
   */
  thresholdKey?: string;
  /**
   * Help's shipped threshold in working days, or absent when the printed help gives none. An
   * analysis without one runs only once the operator supplies a value; the product never guesses
   * the number that decides a pass.
   */
  defaultThresholdWorkingDays?: number;
  /** Help's own hour figure, printed beside the shipped default and only there. */
  defaultThresholdHours?: { en: string; fa: string };
};

// The seventeen rules SCHEDULE_CHECK_RULES emits, in Help's tab and label order. A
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
      en: "Long Lags - Relationships with a lag duration greater than {threshold} working days{hours}",
      fa: "تاخیر بلند - رابطاتی با lag بیشتر از {threshold} روز کاری{hours}",
    },
    helpPage: 124,
    population: "relationships",
    defaultEnabled: true,
    defaultTargetPercent: 5,
    thresholdKey: "LONG_LAG_WORKING_DAYS",
    defaultThresholdWorkingDays: 44,
    defaultThresholdHours: { en: " (352 hours)", fa: " (۳۵۲ ساعت)" },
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
  // Help's own position in the Relationships and Assignments section (engineering-v26
  // pages.txt:34446-34453, printed p. 124 of 187): Resource / Cost comes after Out of Sequence and
  // before the Dangling Activities subsection. This is the one analysis on the sheet whose facts are
  // not in the calculation input - resources, roles and expenses keep their own revision-scoped
  // tables - so the server answers it from an authorized read beside the snapshot and reports it in
  // its not_run census when a composition cannot make that read. There is no threshold to carry:
  // Help asks only for the target percentage of activities that may have nothing assigned.
  {
    ruleId: "RESOURCE_COST",
    tab: "relationships",
    label: { en: "Resource / Cost - Activities that do not have an expense or a resource assigned", fa: "منبع / هزینه - فعالیت‌هایی که هیچ هزینه یا منبعی بهشان تخصیص نیافته" },
    helpPage: 124,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 10,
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
  // Help's two threshold analyses on the Dates and Durations tab (engineering-v26
  // pages.txt:30719-30733, printed p. 52 of 187). Both take their number from the operator -
  // "The Check Schedule Thresholds option allows you to modify the thresholds for Long Lags,
  // Large Float, and Large Durations" (pages.txt:16284-16286, printed p. 36 of 61) - and the
  // printed help gives no shipped value for either, so these rows carry no
  // defaultThresholdWorkingDays: the field starts empty, the engine reports the analysis in its
  // not_run census until a number arrives, and the row reads "not checked" rather than a clean
  // zero measured against an invented threshold. The target percentage is the product's own
  // starting point for a row Help leaves blank, and the operator edits it like any other.
  {
    ruleId: "LARGE_FLOAT",
    tab: "dates",
    label: {
      en: "Large Float - Activities with a total float greater than {threshold} working days",
      fa: "شناوری بزرگ - فعالیت‌هایی با شناوری کل بیشتر از {threshold} روز کاری",
    },
    helpPage: 52,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 25,
    thresholdKey: "LARGE_FLOAT_WORKING_DAYS",
  },
  {
    ruleId: "LARGE_DURATION",
    tab: "dates",
    label: {
      en: "Large Durations - Activities with a remaining duration greater than {threshold} working days",
      fa: "مدت‌های بزرگ - فعالیت‌هایی با مدت باقیمانده بیشتر از {threshold} روز کاری",
    },
    helpPage: 52,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 25,
    thresholdKey: "LARGE_DURATION_WORKING_DAYS",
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
  // Help's "Late Activities - Activities scheduled to finish later than the project baseline"
  // (engineering-v26 pages.txt:30742-30749, printed p. 52 of 187), which sits on the same Dates and
  // Durations tab between Invalid Progress Dates and BEI. Like Resource / Cost its fact is outside the
  // immutable calculation input - the baseline window is its own table and which window is the
  // project's is an assignment - so the server reads it through an authorized seam beside the snapshot
  // and reports the analysis in its not_run census when that read is absent, refused, or says nothing
  // assigned. The book prints no shipped target, only "the acceptable percentage of activities that
  // can be scheduled to finish later than their baseline finish date or have no corresponding baseline
  // activity", so the percentage below is the product's starting point for a WARNING-severity row and
  // the operator edits it like any other.
  {
    ruleId: "LATE_ACTIVITIES",
    tab: "dates",
    label: { en: "Late Activities - Activities scheduled to finish later than the project baseline", fa: "فعالیت‌های عقب‌افتاده - فعالیت‌هایی که دیرتر از خط پایهٔ پروژه پایان می‌یابند" },
    helpPage: 52,
    population: "activities",
    defaultEnabled: true,
    defaultTargetPercent: 10,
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
  // The threshold analyses are no longer a gap here. Help's "Check Schedule Thresholds" option
  // (pages.txt:16284-16286, printed p. 36 of 61) makes Long Lags, Large Float and Large Durations
  // the operator's numbers, the sheet now carries a field for each, and the engine reports an
  // unset one in its not_run census instead of guessing.
  // Resources/Cost is no longer a gap either. Help pages.txt:16233 lists it as a parameter and the
  // dialog section at pages.txt:34446-34453 gives its pass rule; the server now reads the
  // assignment tables through the authorized resource and expense APIs, revision-scoped like the
  // snapshot itself, and the sheet carries the row above.
  // Help pages.txt:16235, 30750-30764: Baseline and BEI both compare the schedule against the
  // project baseline. Late Activities now has its row above because the server can read the baseline
  // window through an authorized seam; these two need more than that read (a stored baseline window to
  // measure completion against, and for BEI the completed-versus-baseline counts), so with no baseline
  // assigned the comparison has no reference and the analysis is refused rather than scored 100.
  { id: "baseline", en: "Baseline and BEI - each one needs the project baseline to compare against", fa: "خط پایه و BEI - هر دو برای مقایسه به خط پایهٔ پروژه نیاز دارند" },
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

/** The threshold keys this sheet can carry, in parameter order. */
export const SCHEDULE_CHECK_THRESHOLD_KEYS: readonly string[] = SCHEDULE_CHECK_PARAMETERS
  .map((parameter) => parameter.thresholdKey)
  .filter((key): key is string => typeof key === "string");

/**
 * A parameter's Help sentence with the threshold that was actually in force written into it.
 * The label carries "{threshold}" precisely because Help makes the number the operator's: an
 * "Over 44 working days" caption next to a sheet set to 60 would describe a check nobody ran.
 * Help's own hour figure is printed only beside the shipped default, because converting an
 * arbitrary working-day threshold into hours needs the project calendar's hours per day, which
 * this dialog does not read.
 */
export function scheduleCheckParameterLabel(
  parameter: ScheduleCheckParameter,
  thresholdDays: number | string | null | undefined,
): { en: string; fa: string } {
  const days = scheduleCheckThresholdDays(thresholdDays) ?? parameter.defaultThresholdWorkingDays ?? null;
  if (parameter.thresholdKey === undefined) return parameter.label;
  if (days === null) {
    // No number yet: print the analysis's name rather than a sentence with a hole in it. The
    // empty threshold field beside it is what tells the operator the check has not been set.
    const shorten = (sentence: string): string => sentence.split(" - ")[0];
    return { en: shorten(parameter.label.en), fa: shorten(parameter.label.fa) };
  }
  const spoken = String(Number.isInteger(days) ? days : Math.round(days * 100) / 100);
  const hours = days === parameter.defaultThresholdWorkingDays ? parameter.defaultThresholdHours : null;
  return {
    en: parameter.label.en.replace("{threshold}", spoken).replace("{hours}", hours?.en ?? ""),
    fa: parameter.label.fa.replace("{threshold}", spoken).replace("{hours}", hours?.fa ?? ""),
  };
}

/**
 * A threshold as the engine expects it: working days, finite, not negative, not absurd. Anything
 * else is dropped so the stored sheet cannot smuggle a bogus number into the request; the request
 * builder then simply omits the key and the engine says the analysis did not run.
 */
export const SCHEDULE_CHECK_THRESHOLD_MAX_WORKING_DAYS = 3650;

export function scheduleCheckThresholdDays(value: unknown): number | null {
  const days = typeof value === "string" ? Number(value.trim()) : typeof value === "number" ? value : Number.NaN;
  if (!Number.isFinite(days) || days < 0 || days > SCHEDULE_CHECK_THRESHOLD_MAX_WORKING_DAYS) return null;
  return Math.round(days * 100) / 100;
}

/** The editable half of the sheet: which analyses run, what target each allows, and thresholds. */
export type ScheduleCheckSettings = {
  enabled: Record<string, boolean>;
  targetPercent: Record<string, number>;
  /**
   * Operator thresholds by engine key, in working days. A key that Help ships a value for is
   * always present (Long Lags starts at 44); a key Help leaves blank is absent until the operator
   * types one, and stays absent when they clear the field.
   */
  thresholdDays: Record<string, number>;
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
  const thresholdDays: Record<string, number> = {};
  for (const parameter of SCHEDULE_CHECK_PARAMETERS) {
    enabled[parameter.ruleId] = parameter.defaultEnabled;
    targetPercent[parameter.ruleId] = parameter.defaultTargetPercent;
    // Only an analysis Help ships a number for starts with one. The others wait for the operator.
    if (parameter.thresholdKey && parameter.defaultThresholdWorkingDays !== undefined) {
      thresholdDays[parameter.thresholdKey] = parameter.defaultThresholdWorkingDays;
    }
  }
  return { enabled, targetPercent, thresholdDays };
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
  const thresholds = raw.thresholdDays;
  if (thresholds && typeof thresholds === "object" && !Array.isArray(thresholds)) {
    for (const [key, value] of Object.entries(thresholds as Record<string, unknown>)) {
      // Only a key some parameter actually owns can be carried, so a corrupt register cannot ask
      // the engine to read a threshold that no field on the sheet can explain.
      if (!SCHEDULE_CHECK_THRESHOLD_KEYS.includes(key)) continue;
      const days = scheduleCheckThresholdDays(value);
      if (days !== null) settings.thresholdDays[key] = days;
    }
  }
  return settings;
}

/**
 * The operator's numbers, in the shape the schedule query wants them: engine keys, working days.
 * The engine validates again and refuses anything unreadable, and it never substitutes a value
 * for a key this builder leaves out.
 */
export function scheduleCheckThresholdRequest(settings: ScheduleCheckSettings): Record<string, number> {
  const parsed = parseScheduleCheckSettings(settings);
  const request: Record<string, number> = {};
  for (const key of SCHEDULE_CHECK_THRESHOLD_KEYS) {
    const days = parsed.thresholdDays[key];
    if (days !== undefined) request[key] = days;
  }
  return request;
}

export function readScheduleCheckForm(form: FormData, previous: ScheduleCheckSettings): ScheduleCheckSettings {
  const settings = {
    enabled: { ...previous.enabled },
    targetPercent: { ...previous.targetPercent },
    thresholdDays: { ...previous.thresholdDays },
  };
  for (const parameter of SCHEDULE_CHECK_PARAMETERS) {
    // An unchecked checkbox submits nothing at all, which is exactly "off".
    settings.enabled[parameter.ruleId] = form.get(`checkEnabled${parameter.ruleId}`) === "1";
    const raw = form.get(`checkTarget${parameter.ruleId}`);
    const percent = typeof raw === "string" ? Number(raw) : Number.NaN;
    if (Number.isFinite(percent) && percent >= 0 && percent <= SCHEDULE_CHECK_TARGET_MAX_PERCENT) {
      settings.targetPercent[parameter.ruleId] = Math.round(percent * 100) / 100;
    }
    if (!parameter.thresholdKey) continue;
    const field = form.get(`checkThreshold${parameter.ruleId}`);
    if (field === null) continue;
    // Help leaves Large Float and Large Durations without a shipped value, so an empty field is a
    // decision rather than a mistake: it takes the threshold away and the analysis goes unrun.
    if (typeof field === "string" && field.trim() === "") {
      delete settings.thresholdDays[parameter.thresholdKey];
      continue;
    }
    const days = scheduleCheckThresholdDays(field);
    if (days !== null) settings.thresholdDays[parameter.thresholdKey] = days;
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
  /**
   * Help's sentence for this parameter with the threshold that produced the numbers written into
   * it, so a saved report names the number its counts were measured against.
   */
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
  /** Engine key of this analysis's operator threshold, or null for an analysis that has none. */
  thresholdKey: string | null;
  /** What the sheet asked for, in working days, or null when the field is empty. */
  askedThresholdDays: number | null;
  /** What the engine says it applied, taken from the answer's own ``thresholds`` echo. */
  appliedThresholdDays: number | null;
  /** False when the answer was produced against a different number than the sheet holds. */
  thresholdMatches: boolean;
  /** False when the answering server echoes no thresholds at all, so nothing can be confirmed. */
  thresholdsExposed: boolean;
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
 * Why a threshold row whose field is empty produced no analysis, when the engine's census does not
 * say (an answering build older than the census). This is the sheet's own state, not a schedule
 * fact: Help ships no default for Large Float or Large Durations, so the analysis waits for the
 * operator instead of running against a number the product invented.
 */
function missingThresholdNotice(parameter: ScheduleCheckParameter, asked: number | null, exposed: boolean): string | null {
  if (parameter.thresholdKey === undefined || asked !== null || !exposed) return null;
  const name = parameter.label.en.split(" - ")[0];
  return `no ${name} threshold is set on this sheet, and Help prints no default value for the analysis, so it has nothing to compare`;
}

/** Why a row that did get an answer is still not judged: the answer was measured against another number. */
function thresholdMismatchNotice(
  parameter: ScheduleCheckParameter,
  asked: number | null,
  applied: number | null,
  exposed: boolean,
): string {
  const name = parameter.label.en.split(" - ")[0];
  const spoken = (value: number | null): string => (value === null ? "none" : `${value} working days`);
  if (!exposed && applied === null) {
    return `the server that answered reports no applied thresholds, so its count cannot be tied to the ${spoken(asked)} in the sheet`;
  }
  return `the answer was measured against ${spoken(applied)} while the sheet holds ${spoken(asked)}; run Check Schedule again to judge the current threshold`;
}

/**
 * Whether an answer can be tied to the number the operator asked for. A count over "activities
 * with more than x working days of float" means nothing unless x is known, so the engine echoes
 * the thresholds it applied inside the same block; the sheet compares against that echo rather
 * than assuming its own field is what ran.
 */
function thresholdIsConfirmed(
  parameter: ScheduleCheckParameter,
  asked: number | null,
  applied: number | null,
  exposed: boolean,
): boolean {
  if (parameter.thresholdKey === undefined) return true;
  if (asked === null && applied === null) return true;
  if (asked !== null && applied !== null) return asked === applied;
  if (applied === null && !exposed) {
    // An answering build older than the echo applied its own shipped numbers. Only Help's printed
    // default can be defended from outside, and only when the sheet still holds exactly that.
    return asked !== null && asked === parameter.defaultThresholdWorkingDays;
  }
  return false;
}

/**
 * Apply the parameter sheet to a server check block. Rules the user unchecked
 * stay in `rows` with status "skipped" so the report shows what was not
 * analyzed; a rule the server did not answer for is reported as skipped too,
 * which is how a stale register reveals itself instead of passing silently. When
 * the block's census names the rule, `notRunReason` carries the engine's own
 * words, so "skipped" says whether the operator or the schedule caused it. A
 * threshold row whose answer was produced against a different number is skipped
 * for the same reason: showing 12% against a 25% target would be a pass nobody asked for.
 */
export function evaluateScheduleCheck(
  check: ScheduleCheck,
  settings: ScheduleCheckSettings,
  generatedAt = new Date().toISOString(),
): ScheduleCheckReport {
  const population = check.population;
  const parsed = parseScheduleCheckSettings(settings);
  const exposed = check.thresholdsExposed !== false;
  const thresholds = check.thresholds ?? {};
  const rows = SCHEDULE_CHECK_PARAMETERS.map((parameter): ScheduleCheckResultRow => {
    const answered = check.rules.find((rule) => rule.ruleId === parameter.ruleId) ?? null;
    const unanalyzed = check.notRun.find((entry) => entry.ruleId === parameter.ruleId) ?? null;
    const size = parameter.population === "relationships" ? population.relationships : population.activities;
    const enabled = parsed.enabled[parameter.ruleId] !== false;
    const target = parsed.targetPercent[parameter.ruleId] ?? parameter.defaultTargetPercent;
    const thresholdKey = parameter.thresholdKey ?? null;
    const asked = thresholdKey ? parsed.thresholdDays[thresholdKey] ?? null : null;
    const applied = thresholdKey ? scheduleCheckThresholdDays(thresholds[thresholdKey]) : null;
    const confirmed = thresholdIsConfirmed(parameter, asked, applied, exposed);
    // Help's exclusion clause can shrink what one analysis reads. When the server prints that
    // base, the percentage divides by it; the whole-project population stays visible beside it so
    // nobody mistakes a finished schedule for a checked one.
    const analysedSize = answered?.analysed ?? null;
    const baseSize = analysedSize ?? size;
    // A base larger than the population the same answer reports is a self-contradictory answer, not a
    // smaller denominator. The engine prints `analysed` only when it shrank its own population, so
    // this can only mean the two halves came from different runs; dividing by it would print a
    // percentage no schedule was measured over.
    const coherentBase = analysedSize === null || analysedSize <= size;
    const measurable = enabled && coherentBase && baseSize > 0 && (analysedSize !== null || check.populationExposed) && confirmed;
    // No answer, no percentage: an analysis that did not run shows a dash rather than the
    // 0% that would read as "checked and clean" in the same row that says "not checked".
    const percent = answered && measurable ? percentOf(answered.count, baseSize) : null;
    const staleThreshold = enabled && answered !== null && !confirmed;
    return {
      ruleId: parameter.ruleId,
      tab: parameter.tab,
      label: scheduleCheckParameterLabel(parameter, applied ?? asked),
      severity: answered ? answered.severity : "INFO",
      population: parameter.population,
      populationSize: size,
      analysedSize,
      baseSize,
      count: answered ? answered.count : 0,
      percent,
      targetPercent: target,
      thresholdKey,
      askedThresholdDays: asked,
      appliedThresholdDays: applied,
      thresholdMatches: confirmed,
      thresholdsExposed: exposed,
      measurable,
      status: !enabled || !answered || staleThreshold || !coherentBase ? "skipped" : measurable ? (percent! <= target ? "pass" : "fail") : "skipped",
      notRunReason: !coherentBase
        ? `the answer reports ${analysedSize} activities for this analysis but only ${size} in the project, so no percentage of it can be trusted`
        : staleThreshold
        ? thresholdMismatchNotice(parameter, asked, applied, exposed)
        : enabled && !answered
          ? unanalyzed?.reason ?? missingThresholdNotice(parameter, asked, exposed)
          : null,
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
  const header = ["Parameter", "Tab", "Severity", "Population", "Population size", "Analysed base", "Findings", "Percent", "Target percent", "Threshold working days", "Result", "Not analysed reason"];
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
    // The number the findings were counted against, taken from the answer rather than from the
    // sheet: a report that only says "Large Float, 3 findings" cannot be re-read months later.
    row.appliedThresholdDays ?? row.askedThresholdDays ?? "",
    row.status,
    row.notRunReason ?? "",
  ].map(String));
  return [header, ...lines]
    .map((cells) => cells.map((cell) => (/[",\n]/.test(cell) ? `"${cell.replace(/"/g, '""')}"` : cell)).join(","))
    .join("\r\n");
}

export function scheduleCheckReportFileName(projectId: string, generatedAt: string): string {
  const stamp = generatedAt.slice(0, 19).replace(/[-:]/g, "").replace("T", "-");
  const safeId = projectId.replace(/[^A-Za-z0-9._-]/g, "_").slice(0, 40) || "project";
  return `check-schedule-${safeId}-${stamp}.csv`;
}
