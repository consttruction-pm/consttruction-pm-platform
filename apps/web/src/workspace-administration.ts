import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  loadResourceDictionary,
  type ResourceDictionaryEntry,
} from "./resource-dictionary.js";
import {
  industryServerLabels,
  type IndustryLabelKey,
} from "./workspace-terminology.js";

/**
 * Project administration client.
 *
 * Preferences and dictionary entries are project-scoped administration facts
 * stored by the server with revision guards and an audit trail. The permission
 * matrix is read from the single authorization policy, and financial periods
 * come from the existing authoritative period register.
 */

export const ADMIN_API_VERSION = "p6-administration-api.v1";
export const PERIOD_API_VERSION = "p6-financial-period-api.v1";
export const CENTRAL_AUDIT_API_VERSION = "cubi-central-audit.v1";

/**
 * The dictionary codes the server accepts. G57530-01 §5 (pp.43-51) lists the
 * Admin Categories tabs; the two extra CUBI codes predate that crosswalk.
 */
export const ADMIN_DICTIONARY_CODES = [
  "baseline_type",
  "cost_category",
  "risk_category",
  "issue_type",
  "document_type",
  "document_status",
  "expense_category",
  "notebook_topic",
  "unit_of_measure",
  "wbs_category",
] as const;

export type AdminDictionaryCode = (typeof ADMIN_DICTIONARY_CODES)[number];

export type AdminTab =
  | "preferences"
  | "application-preferences"
  | "industry"
  | "id-lengths"
  | "data-limits"
  | "time-periods"
  | "exception-sites"
  | "categories"
  | "dictionaries"
  | "currencies"
  | "udfs"
  | "users"
  | "security"
  | "matrix"
  | "calendars"
  | "periods"
  | "consent"
  | "consent-status"
  | "audit";

export const WBS_CATEGORY_DEFAULT_NAME = "Project Phase";

/**
 * ch.14 printed p.71 ("You can select a new weekday") and ch.12 printed p.5
 * ("select the day on which you want the workweek to begin") give the seven
 * days; the stored form is the lowercase key the server validates.
 */
export const WEEK_START_DAYS = [
  "sunday",
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
] as const;

/**
 * ch.12 printed p.5 types the default duration "in minutes, hours, days, weeks,
 * months, or years". The stored form is a whole count and the unit letter the
 * product's duration format uses, so the list carries both.
 */
export const ACTIVITY_DURATION_UNITS = [
  { value: "m", en: "Minute", fa: "دقیقه" },
  { value: "h", en: "Hour", fa: "ساعت" },
  { value: "d", en: "Day", fa: "روز" },
  { value: "w", en: "Week", fa: "هفته" },
  { value: "mo", en: "Month", fa: "ماه" },
  { value: "y", en: "Year", fa: "سال" },
] as const;

/**
 * ch. 12 printed p. 3: "Oracle recommends that at least the default values of .exe,
 * .com, .bat, .cmd, .vbs, .js, and .msi should be entered in this field". The list is
 * a recommendation the administrator accepts or edits, not a shipped default, so the
 * stored value starts empty exactly like the three General-tab fields (D-601, D-606).
 */
export const RECOMMENDED_INVALID_DOCUMENT_TYPES = [
  ".exe",
  ".com",
  ".bat",
  ".cmd",
  ".vbs",
  ".js",
  ".msi",
] as const;

/** Splits the comma-separated field into the entries the server would store. */
export function splitInvalidDocumentTypes(value: string): string[] {
  return (value ?? "")
    .split(",")
    .map((entry) => entry.trim().toLowerCase())
    .filter(Boolean);
}

const WEEK_DAY_LABELS: Record<string, { en: string; fa: string }> = {
  sunday: { en: "Sunday", fa: "یکشنبه" },
  monday: { en: "Monday", fa: "دوشنبه" },
  tuesday: { en: "Tuesday", fa: "سه‌شنبه" },
  wednesday: { en: "Wednesday", fa: "چهارشنبه" },
  thursday: { en: "Thursday", fa: "پنجشنبه" },
  friday: { en: "Friday", fa: "جمعه" },
  saturday: { en: "Saturday", fa: "شنبه" },
};

/** Splits a stored "5d" into the count and the unit the two controls show. */
export function splitActivityDuration(
  value: string,
): { count: string; unit: string } {
  const digits = /^\d+/.exec(value)?.[0] ?? "";
  const unit = digits && value.length > digits.length ? value.slice(digits.length) : "d";
  return { count: digits, unit };
}

/**
 * Maps the stored General-tab default onto the duration units an activity can
 * hold. ch. 12 printed p. 5 types the default in six units ("minutes, hours,
 * days, weeks, months, or years") while the activity contract stores working days
 * or working hours; a week, month, year or minute default would have to be
 * converted through the Hours per Time Period factors that the Time Periods tab
 * owns, so it returns null and the caller keeps its own starting value instead of
 * an invented factor (Decision Register D-603).
 */
export function activityDurationDefault(
  value: string,
): { count: string; unit: "working-day" | "working-hour" } | null {
  const parts = splitActivityDuration((value ?? "").trim().toLowerCase());
  if (!parts.count) return null;
  const unit =
    parts.unit === "d" ? "working-day" : parts.unit === "h" ? "working-hour" : null;
  return unit ? { count: parts.count, unit } : null;
}

/**
 * Admin, Preferences, Options tab, "Select summarization periods" — ch. 11 printed p. 9 of 31 and
 * ch. 14 printed p. 108 of 187. The page calls the section "global summarization options for storing
 * resource spreads at the activity and resource levels": the two checkboxes decide whether a
 * Tools, Summarize run stores spreads at all, and the two selects give the same day two widths —
 * the WBS Level field is "for storing summarized activity data" and the Resource/Role Assignment
 * Level field is "for storing summarized resource data". All four belong to the one row the
 * summarize route reads, so they travel together.
 */
export type SummarizePeriodsSection = {
  byCalendar: boolean;
  byFinancialPeriod: boolean;
  wbsInterval: string;
  resourceInterval: string;
};

/** The interval vocabulary ch. 11 printed p. 9 prints as examples ("such as week or month"). */
export const SUMMARIZE_PERIOD_INTERVALS = ["day", "week", "month", "year"] as const;

const SUMMARIZE_PERIOD_INTERVAL_LABELS: Record<string, { en: string; fa: string }> = {
  day: { en: "Day", fa: "روز" },
  week: { en: "Week", fa: "هفته" },
  month: { en: "Month", fa: "ماه" },
  year: { en: "Year", fa: "سال" },
};

/** Ch. 14 printed p. 108 marks By calendar and prints no default sentence for the other three. */
export const SUMMARIZE_PERIODS_DEFAULT: SummarizePeriodsSection = {
  byCalendar: true,
  byFinancialPeriod: false,
  wbsInterval: "month",
  resourceInterval: "month",
};

/**
 * The Earned Value tab of the same dialog. Ch. 12 printed p. 7 of 49 walks the administrator
 * to it ("Click the Earned Value tab.") and ch. 14 printed p. 57 of 187 says what it is for:
 * "The Earned Value tab enables you to specify default settings for calculating earned value."
 * Three sections, stored in one cell beside the summarization section above it.
 */
export type EarnedValueSection = {
  performanceTechnique: string;
  etcTechnique: string;
  /** The tab's PF field, which p. 57 ties to the "PF =" method. Blank means no factor. */
  performanceFactor: string;
  calculationMode: string;
};

/** The five methods p. 57 prints for "Technique for Computing Performance Percent Complete". */
export const EV_PERFORMANCE_TECHNIQUES = [
  "ACTIVITY_PERCENT_COMPLETE",
  "WBS_MILESTONE",
  "ZERO_HUNDRED",
  "FIFTY_FIFTY",
  "CUSTOM_PERCENT_COMPLETE",
] as const;

/** The five methods p. 57 prints for "Technique for Computing Estimate To Complete (ETC)". */
export const EV_ETC_TECHNIQUES = [
  "REMAINING_COST",
  "PF_ONE",
  "PF_CPI",
  "PF_CPI_SPI",
  "USER_PF",
] as const;

/** The three answers p. 57 prints for "When calculating earned value from a baseline use". */
export const EV_CALCULATION_MODES = [
  "BASELINE_AT_COMPLETION_CURRENT_DATES",
  "PLANNED_VALUES_PLANNED_DATES",
  "PLANNED_VALUES_CURRENT_DATES",
] as const;

// The English side is the printed wording of ch. 14 printed p. 57, kept identical to
// p6_earned_value_defaults.EV_*_LABELS so the panel cannot paraphrase the guide; the
// acronyms stay in the Persian line because the guide's own formulae use them.
// Exported because the Cost window paints the same five ETC methods (PRO-003c): the guide
// prints one wording for a choice, so no window may carry a paraphrase of its own.
export const EV_CHOICE_LABELS: Record<string, { en: string; fa: string }> = {
  ACTIVITY_PERCENT_COMPLETE: {
    en: "Activity % Complete",
    fa: "درصد تکمیل فعالیت",
  },
  WBS_MILESTONE: {
    en: "Use WBS Milestones",
    fa: "استفاده از سنگ‌های Milestone در WBS",
  },
  ZERO_HUNDRED: {
    en: "0/100 % Complete",
    fa: "۰/۱۰۰ درصد تکمیل",
  },
  FIFTY_FIFTY: {
    en: "50/50% Complete",
    fa: "۵۰/۵۰ درصد تکمیل",
  },
  CUSTOM_PERCENT_COMPLETE: {
    en: "Custom% Complete",
    fa: "درصد تکمیل سفارشی",
  },
  REMAINING_COST: {
    en: "ETC = remaining cost for activity",
    fa: "ETC = هزینهٔ باقی‌ماندهٔ فعالیت",
  },
  PF_ONE: {
    en: "ETC = PF * (Budget at Completion – Earned Value Cost), where PF = 1",
    fa: "ETC = PF × (بودجهٔ در نقطهٔ پایان − ارزش کسب‌شده)، با PF = ۱",
  },
  PF_CPI: {
    en: "PF = 1/Cost Performance Index",
    fa: "PF = ۱ / شاخص عملکرد هزینه",
  },
  PF_CPI_SPI: {
    en: "PF = 1/ (Cost Performance Index * Schedule Performance Index)",
    fa: "PF = ۱ / (شاخص عملکرد هزینه × شاخص عملکرد زمان)",
  },
  USER_PF: {
    en: "PF =",
    fa: "PF =",
  },
  BASELINE_AT_COMPLETION_CURRENT_DATES: {
    en: "The baseline's At Completion values and current dates",
    fa: "مقادیر At Completion خط پایه با تاریخ‌های فعلی",
  },
  PLANNED_VALUES_PLANNED_DATES: {
    en: "Budgeted or planned values with planned dates",
    fa: "مقادیر بودجه‌شده یا برنامه‌ریزی‌شده با تاریخ‌های برنامه‌ای",
  },
  PLANNED_VALUES_CURRENT_DATES: {
    en: "Budgeted or planned values with current dates",
    fa: "مقادیر بودجه‌شده یا برنامه‌ریزی‌شده با تاریخ‌های فعلی",
  },
};

/**
 * No page prints a starting choice for any of the three sections, unlike the summarization
 * section above it. The panel therefore starts where CUBI already measured - Activity Percent
 * Complete, ETC = remaining cost for activity, planned values with planned dates - which is
 * the same section the server stores for a tab nobody opened.
 */
export const EARNED_VALUE_DEFAULT: EarnedValueSection = {
  performanceTechnique: "ACTIVITY_PERCENT_COMPLETE",
  etcTechnique: "REMAINING_COST",
  performanceFactor: "",
  calculationMode: "PLANNED_VALUES_PLANNED_DATES",
};

/**
 * The four choices of the Industry tab, in the printed order of ch. 12 printed p. 9.
 *
 * The labels are the dialog's own field definitions, ch. 14 printed p. 91: "Engineering and
 * Construction", "Government, Aerospace and Defense", "High-Technology, Manufacturing and
 * Others", "Utilities, Oil and Gas". The ch. 12 tables print two of the same four with a serial
 * comma ("Government, Aerospace, and Defense", "Utilities, Oil, and Gas") and p. 9 shortens the
 * third to "High-Technology, Manufacturing"; the variant is recorded in the Decision Register
 * (D-612) rather than smoothed over, and the stored keys stay the server's either way.
 *
 * Those keys are the ones `administration_persistence.INDUSTRY_TYPES` validates, and the two
 * effect columns are copied from the same printed table: "Engineering and Construction - Budgeted
 * Units Budgeted Cost Original Duration - Activities window", "Government, Aerospace, and Defense
 * - Planned Units Planned Cost Planned Duration - Projects window", "High-Technology, Manufacturing
 * - Planned Units Planned Cost Planned Duration - Projects window", "Utilities, Oil, and Gas -
 * Budgeted Units Budgeted Cost Original Duration - Projects window". Nothing else is derived,
 * because p. 9 prints nothing else and the same page's Note limits the change to new logins.
 */
export const INDUSTRY_TYPE_FIELDS = [
  {
    value: "engineering_construction",
    en: "Engineering and Construction",
    fa: "مهندسی و ساخت",
    terminology: "budgeted",
    startupWindow: "activities",
  },
  {
    value: "government_aerospace_defense",
    en: "Government, Aerospace and Defense",
    fa: "دولتی، هوافضا و پدافند",
    terminology: "planned",
    startupWindow: "projects",
  },
  {
    value: "high_technology_manufacturing_others",
    en: "High-Technology, Manufacturing and Others",
    fa: "فناوری بالا، تولیدی و سایر",
    terminology: "planned",
    startupWindow: "projects",
  },
  {
    value: "utilities_oil_gas",
    en: "Utilities, Oil and Gas",
    fa: "خدمات عمومی، نفت و گاز",
    terminology: "budgeted",
    startupWindow: "projects",
  },
] as const;

export type IndustryTypeField = (typeof INDUSTRY_TYPE_FIELDS)[number];

/** The stored fallback: "neither page prints a starting industry" (migration step 42, D-612). */
export const INDUSTRY_TYPE_DEFAULT = "";

export function industryField(value: string): IndustryTypeField | null {
  return (
    INDUSTRY_TYPE_FIELDS.find((field) => field.value === value) ?? null
  );
}

/**
 * One numeric ceiling of the three Admin Preferences tabs ch. 12 printed pp. 6-7 documents.
 *
 * ``api`` is the storage key the preferences route reads and writes, so a tab sends the group in
 * the shape ``IdLengths.merged``/``DataLimits.merged``/``TimePeriods.merged`` expect. ``min`` and
 * ``max`` are the bounds Help prints in that field's own sentence — ch. 14 printed pp. 44-45 for
 * Data Limits, p. 86 for the four conversion factors, p. 87 for the six ID lengths. A null ``max``
 * is the one field p. 45 leaves unbounded: "There is no limit to the number of baselines per
 * project, so you can enter any number in this field."
 */
type AdminLimitField = {
  key: string;
  api: string;
  en: string;
  fa: string;
  min: number;
  max: number | null;
};

/**
 * ch. 14 printed p. 87: "The ID Lengths tab enables you to specify the maximum number of
 * characters for codes, from 1 to 40", then the six fields in the order the tab lists them.
 */
export const ADMIN_ID_LENGTH_FIELDS: readonly AdminLimitField[] = [
  { key: "projectId", api: "project_id", en: "Project ID maximum characters", fa: "حداکثر نویسهٔ شناسهٔ پروژه", min: 1, max: 40 },
  { key: "wbsCode", api: "wbs_code", en: "WBS Code maximum characters", fa: "حداکثر نویسهٔ کد WBS", min: 1, max: 40 },
  { key: "resourceId", api: "resource_id", en: "Resource ID maximum characters", fa: "حداکثر نویسهٔ شناسهٔ منبع", min: 1, max: 40 },
  { key: "activityId", api: "activity_id", en: "Activity ID maximum characters", fa: "حداکثر نویسهٔ شناسهٔ فعالیت", min: 1, max: 40 },
  { key: "costAccountId", api: "cost_account_id", en: "Cost Account ID maximum characters", fa: "حداکثر نویسهٔ شناسهٔ حساب هزینه", min: 1, max: 40 },
  { key: "roleId", api: "role_id", en: "Role ID maximum characters", fa: "حداکثر نویسهٔ شناسهٔ نقش", min: 1, max: 40 },
];

/**
 * ch. 14 printed pp. 44-45: the ten hierarchy fields, then the two counts and the copy ceiling.
 *
 * The order is the printed order, and the ranges are the ones each field's own sentence prints —
 * 1-50 for EPS/WBS and 1-25 for the nine other trees, 0-500 for activity codes per project, no
 * upper bound for baselines per project, 1-50 for the baselines copied with a project.
 */
export const ADMIN_DATA_LIMIT_FIELDS: readonly AdminLimitField[] = [
  { key: "epsWbsLevels", api: "eps_wbs_levels", en: "EPS/WBS tree maximum levels", fa: "حداکثر سطوح درخت EPS/WBS", min: 1, max: 50 },
  { key: "obsLevels", api: "obs_levels", en: "OBS tree maximum levels", fa: "حداکثر سطوح درخت OBS", min: 1, max: 25 },
  { key: "resourceLevels", api: "resource_levels", en: "Resources tree maximum levels", fa: "حداکثر سطوح درخت منابع", min: 1, max: 25 },
  { key: "roleLevels", api: "role_levels", en: "Role tree maximum levels", fa: "حداکثر سطوح درخت نقش‌ها", min: 1, max: 25 },
  { key: "costAccountLevels", api: "cost_account_levels", en: "Cost Account tree maximum levels", fa: "حداکثر سطوح درخت حساب هزینه", min: 1, max: 25 },
  { key: "activityCodeLevels", api: "activity_code_levels", en: "Activity Code tree maximum levels", fa: "حداکثر سطوح درخت کد فعالیت", min: 1, max: 25 },
  { key: "resourceCodeLevels", api: "resource_code_levels", en: "Resource Code tree maximum levels", fa: "حداکثر سطوح درخت کد منبع", min: 1, max: 25 },
  { key: "projectCodeLevels", api: "project_code_levels", en: "Project Code tree maximum levels", fa: "حداکثر سطوح درخت کد پروژه", min: 1, max: 25 },
  { key: "assignmentCodeLevels", api: "assignment_code_levels", en: "Assignment Code tree maximum levels", fa: "حداکثر سطوح درخت کد انتساب", min: 1, max: 25 },
  { key: "roleCodeLevels", api: "role_code_levels", en: "Role Code tree maximum levels", fa: "حداکثر سطوح درخت کد نقش", min: 1, max: 25 },
  { key: "activityCodesPerProject", api: "activity_codes_per_project", en: "Maximum activity codes per project", fa: "حداکثر کدهای فعالیت هر پروژه", min: 0, max: 500 },
  { key: "baselinesPerProject", api: "baselines_per_project", en: "Maximum baselines per project", fa: "حداکثر خط پایه‌های هر پروژه", min: 0, max: null },
  { key: "baselinesCopiedWithProject", api: "baselines_copied_with_project", en: "Maximum baselines copied with project", fa: "حداکثر خط پایهٔ کپی‌شده با پروژه", min: 1, max: 50 },
];

/** ch. 14 printed p. 86: the four factors of the Hours per Time Period block and their ranges. */
export const ADMIN_TIME_PERIOD_FIELDS: readonly AdminLimitField[] = [
  { key: "hoursPerDay", api: "hours_per_day", en: "Hours/Day", fa: "ساعت/روز", min: 1, max: 24 },
  { key: "hoursPerWeek", api: "hours_per_week", en: "Hours/Week", fa: "ساعت/هفته", min: 1, max: 168 },
  { key: "hoursPerMonth", api: "hours_per_month", en: "Hours/Month", fa: "ساعت/ماه", min: 1, max: 744 },
  { key: "hoursPerYear", api: "hours_per_year", en: "Hours/Year", fa: "ساعت/سال", min: 1, max: 8784 },
];

/**
 * ch. 14 printed p. 173: "For each time period increment, specify the abbreviation you want to use
 * when displaying time unit values", for the five increments that page lists ("hours, days, weeks,
 * months, or years"). The bound is CUBI's own storage guard (TIME_PERIOD_ABBREVIATION_MAX), not a
 * printed one, and is stated as such in the tab's note.
 */
export const ADMIN_TIME_PERIOD_ABBREVIATIONS: readonly { key: string; api: string; en: string; fa: string }[] = [
  { key: "abbreviationHour", api: "abbreviation_hour", en: "Hour", fa: "ساعت" },
  { key: "abbreviationDay", api: "abbreviation_day", en: "Day", fa: "روز" },
  { key: "abbreviationWeek", api: "abbreviation_week", en: "Week", fa: "هفته" },
  { key: "abbreviationMonth", api: "abbreviation_month", en: "Month", fa: "ماه" },
  { key: "abbreviationYear", api: "abbreviation_year", en: "Year", fa: "سال" },
];

/** The printed default URL of the Options tab, copied from ch. 14 printed p. 108 verbatim. */
export const ONLINE_HELP_DEFAULT_URL = "http://docs.oracle.com/cd/E63417_01_01/client_help/";

/**
 * CUBI's storage guard on the five abbreviations of ch. 14 printed p. 173 — the same bound
 * ``p6_time_periods.TIME_PERIOD_ABBREVIATION_MAX`` refuses above, and the tab's note says the number
 * is CUBI's own because the printed page states none.
 */
export const ADMIN_TIME_PERIOD_ABBREVIATION_MAX = 12;

/** The six fields of the ID Lengths tab, as the route stores them. */
export type AdminIdLengths = Record<string, number | null>;

/** The thirteen ceilings of the Data Limits tab; null is p. 45's "no limit" state. */
export type AdminDataLimits = Record<string, number | null>;

/** The Time Periods tab: four factors, the mode checkbox, five abbreviations. */
export type AdminTimePeriods = {
  hours: Record<string, number | null>;
  useAssignedCalendarHours: boolean;
  abbreviations: Record<string, string>;
};

/**
 * The tier of `project_administration_preferences` that answered a read.
 *
 * G57530-01 §4 printed p.1 of 7: "Your organization can define a series of application-wide parameters and
 * values that apply to all projects", and "You can use this dialog box to check the defaults that have been
 * defined" - the printed dialog distinguishes the organization's row from the project's own, so a client that
 * cannot say which one answered is showing a third of the page. CUBI's resolver
 * (`src/construction_pm/administration_scope.py`) picks on presence, not content: own row, else application
 * row, else the shipped defaults.
 */
export type AdminPreferencesScope = "project" | "application" | "defaults";

/**
 * The reserved key the project routes handler maps to the organization's row
 * (`src/construction_pm/http/project_lifecycle_routes.py:8302-8311`), exported because the dialog's Save and
 * the contract test have to name the same path rather than each keep a copy of the string.
 */
export const APPLICATION_PREFERENCES_SUFFIX = "/application-preferences";

export type AdminPreferences = {
  currency: string;
  unitOfMeasure: string;
  dateDisplay: "gregorian" | "jalali";
  decimalPlaces: number;
  fiscalYearStartMonth: number;
  /** §5 p.45: the WBS Category tab is named by this project fact. */
  wbsCategoryName: string;
  /** §6 p.52: the currency amounts are displayed in, empty meaning the base. */
  viewCurrency: string;
  /** p. 59: the Admin Preferences checkbox the Users password rules follow. */
  passwordPolicyEnabled: boolean;
  /** ch.12 p.5 / ch.14 p.71: the three General-tab defaults, unset by default. */
  codeSeparator: string;
  weekStartDay: string;
  defaultActivityDuration: string;
  /** ch.12 p.3 / ch.14 p.108: the Options-tab document-type list, empty by default. */
  invalidDocumentTypes: string;
  /** ch.11 p.9 / ch.14 p.108: the Options-tab summarization section the next run obeys. */
  summarizePeriods: SummarizePeriodsSection;
  /** ch.12 p.7 / ch.14 p.57: the Earned Value tab's three default sections. */
  earnedValue: EarnedValueSection;
  /**
   * ch.12 pp.6-7 / ch.14 pp.44-45, 86, 87, 173: the three Professional-only tabs of the same
   * dialog. Null means the read carried no group at all, which is the state a runtime whose
   * preferences bootstrap never ran is in; it is not the same as a group of zeroes.
   */
  idLengths: AdminIdLengths | null;
  dataLimits: AdminDataLimits | null;
  timePeriods: AdminTimePeriods | null;
  /**
   * ch.12 p.8 / ch.14 p.108: the Options-tab Online Help pair. ``onlineHelpEnabled`` is derived by
   * the server from the URL alone ("If the P6 Professional Online Help URL field is blank, the
   * Online Help option on the Help menu is disabled for all users"), so a client reads it rather
   * than re-deriving the rule from a string.
   */
  onlineHelpUrl: string | null;
  onlineHelpF1Enabled: boolean | null;
  onlineHelpEnabled: boolean | null;
  /** ch.12 p.9 / ch.14 p.91: the stored Industry-tab choice, "" until an admin picks one. */
  industryType: string;
  /** Derived by the server from the same printed table; null while no industry is set. */
  industryTerminology: string | null;
  industryStartupWindow: string | null;
  /**
   * The server's own English spelling of the printed terminology column, keyed units/cost/duration.
   *
   * Read, never stored: `as_dict()` derives it from `INDUSTRY_EFFECTS` in
   * `src/construction_pm/administration_persistence.py`, so the page prints what the read says instead
   * of keeping a second copy of the printed table (D-615).
   */
  industryLabels: Partial<Record<IndustryLabelKey, string>> | null;
  /**
   * Which row answered, read from the server's own `scope` key. Optional because a record built by hand, or
   * served by a runtime that predates ADM-004m's DTO change, carries no tier - and the printed page does not
   * make the dialog unreadable in that case, it just cannot claim a tier.
   */
  scope?: AdminPreferencesScope;
  revision: number;
  updatedAt: string | null;
  updatedBy: string | null;
};

export type AdminPreferencesInput = {
  currency: string;
  unitOfMeasure: string;
  dateDisplay: string;
  decimalPlaces: number;
  fiscalYearStartMonth: number;
  wbsCategoryName: string;
  /** §6 p.52: an omitted or empty choice leaves amounts in the base currency */
  viewCurrency?: string;
  passwordPolicyEnabled: boolean;
  /** Omitted means "unchanged"; an empty string clears the stored value. */
  codeSeparator?: string;
  weekStartDay?: string;
  defaultActivityDuration?: string;
  invalidDocumentTypes?: string;
  /** Omitted means "unchanged": ch. 11's section belongs to the same row, not to this dialog. */
  summarizePeriods?: SummarizePeriodsSection;
  /** Omitted means "unchanged": the Earned Value tab of ch. 14 p. 57 rides on the same row. */
  earnedValue?: EarnedValueSection;
  /** Omitted means "unchanged"; an empty string clears the choice back to the unset state. */
  industryType?: string;
  /**
   * Omitted means "unchanged" for the same reason as the section above. A group that is sent must
   * be sent whole: the route merges each group over the module defaults, so a payload naming one
   * field resets the fields the tab did not print.
   */
  idLengths?: AdminIdLengths | null;
  dataLimits?: AdminDataLimits | null;
  timePeriods?: AdminTimePeriods | null;
  /** Blank is a value here, not a gap: ch. 12 printed p. 8 makes removing the URL the way to
   * disable the Help menu option for all users. Null means the runtime stores no pair. */
  onlineHelpUrl?: string | null;
  onlineHelpF1Enabled?: boolean | null;
};

/**
 * One row of the Exception Site List tab (ch. 14 printed p. 62).
 *
 * The printed row is a site template plus the checkbox beside it — "Checkbox: Marked
 * websites are launchable by users" — and nothing else, so the type carries nothing
 * else. The template is kept exactly as the administrator typed it, including any
 * ``%20`` that ch. 12 printed p. 4 requires in place of a space: a client that decoded
 * it would store a path the rule on that page can never match.
 */
export type ExceptionSiteRow = {
  template: string;
  isLaunchable: boolean;
};

/** The tab's own read: rows in list order, the six schemes, and the write guard. */
export type ExceptionSiteList = {
  sites: ExceptionSiteRow[];
  schemes: string[];
  revision: number;
};

/**
 * The server's answer for one url, carried as the printed rule states it.
 *
 * ``decidedBy`` names the row that answered, which is what ch. 12 printed p. 4 needs for
 * the two distinct states it describes: an unmarked match ("Marked websites are
 * launchable by users" means an unmarked one is listed but not launchable) and a marked
 * wildcard that beats an unmarked exact row, whose overridden template arrives in
 * ``overrideOf``. A record surface shows the reason instead of inventing one.
 */
export type SiteLaunchDecision = {
  url: string;
  launchable: boolean;
  decidedBy: string | null;
  overrideOf: string | null;
};

export type PermissionRole = {
  role: string;
  permissions: string[];
};

export type PermissionMatrix = {
  roles: PermissionRole[];
  permissions: string[];
};

export type DictionaryEntry = {
  dictionaryCode: AdminDictionaryCode;
  entryId: string;
  label: string;
  sequence: number;
  isActive: boolean;
  /** §5 p.49: risk categories nest, every other tab stays flat. */
  parentEntryId: string | null;
  /** §5 p.50: notebook topics carry one boolean per view column. */
  attributes: Record<string, boolean>;
  revision: number;
  updatedAt: string | null;
  updatedBy: string | null;
};

export type DictionaryDraft = {
  dictionaryCode: AdminDictionaryCode;
  entryId: string;
  label: string;
  sequence: number;
  isActive: boolean;
  parentEntryId?: string | null;
  attributes?: Record<string, boolean>;
};

export type FinancialPeriod = {
  periodId: string;
  name: string;
  startDate: string;
  endDate: string;
  status: "OPEN" | "CLOSED";
};

export type FinancialPeriodDraft = {
  periodId: string;
  name: string;
  startDate: string;
  endDate: string;
  status: "OPEN" | "CLOSED";
};

/**
 * The Batch Create Financial Periods section of the Financial Periods dialog box
 * (Help G57535-02 printed p.23): a batch window, a duration of every n weeks,
 * every n months or every year, and the weekday or month each period ends on.
 */
export type FinancialPeriodBatchUnit = "WEEK" | "MONTH" | "YEAR";

export type FinancialPeriodBatchDraft = {
  startDate: string;
  endDate: string;
  unit: FinancialPeriodBatchUnit;
  interval: string;
  endsOn: string;
};

export const PERIOD_BATCH_WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
] as const;

export const PERIOD_BATCH_MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
] as const;

/** The Period Ends On list is a weekday or a month, so it needs its own labels. */
export const PERIOD_BATCH_ENDS_ON_FA: Record<string, string> = {
  Monday: "دوشنبه",
  Tuesday: "سه‌شنبه",
  Wednesday: "چهارشنبه",
  Thursday: "پنجشنبه",
  Friday: "جمعه",
  Saturday: "شنبه",
  Sunday: "یکشنبه",
  January: "ژانویه",
  February: "فوریه",
  March: "مارس",
  April: "آوریل",
  May: "مه",
  June: "ژوئن",
  July: "ژوئیه",
  August: "اوت",
  September: "سپتامبر",
  October: "اکتبر",
  November: "نوامبر",
  December: "دسامبر",
};

/** One immutable row of the central audit register. */
export type CentralAuditEvent = {
  auditId: number;
  projectId: string | null;
  actorUserId: string;
  action: string;
  entityKind: string;
  entityId: string | null;
  occurredAt: string;
  detail: Record<string, unknown>;
};

export type AdministrationPageOptions = {
  transport: ApiTransport;
  context: ProjectContext;
  locale: string;
  canAdmin: boolean;
  /** Tab requested by an Organization menu command; defaults to Preferences. */
  initialTab?: AdminTab;
  /**
   * Notifies the shell that a saved row may have changed what the rest of the
   * product reads from these preferences — today the General tab's starting day of
   * week and default activity duration (ch. 12 printed p. 5). Without it the shell
   * keeps the values it read when the project opened.
   */
  onPreferencesSaved?: (preferences: AdminPreferences) => void;
  /**
   * Prints the window the tab is in.
   *
   * ch.12 printed p.3 puts Print on the Status of User Acceptance tab, and
   * everywhere else CUBI prints through the browser's own dialog
   * (apps/web/src/enterprise/pages/records.ts:240, apps/web/src/main.ts:3635).
   * The seam is the window call itself, so a runtime that has no window
   * reports that instead of painting a button that does nothing.
   */
  print?: () => void;
};

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function localError(code: string): ApiResult<never> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: "error.request.invalid",
      available_actions: [],
    },
  };
}

function requiredText(value: unknown, code: string): string {
  if (typeof value !== "string" || !value.trim()) throw new Error(code);
  return value;
}

function integer(value: unknown, code: string): number {
  if (typeof value !== "number" || !Number.isInteger(value)) throw new Error(code);
  return value;
}

function adminPath(context: ProjectContext, suffix: string): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/administration${suffix}`;
}

function periodPath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/financial-periods`;
}

function auditPath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/audit?limit=200`;
}

function dictionaryCodeOf(value: unknown): AdminDictionaryCode {
  if (
    typeof value !== "string" ||
    !ADMIN_DICTIONARY_CODES.includes(value as AdminDictionaryCode)
  ) {
    throw new Error("INVALID_ADMIN_DICTIONARY_CODE");
  }
  return value as AdminDictionaryCode;
}

/**
 * The stored "Select summarization periods" section, read tolerantly. A runtime without migration
 * step 56 has no cell to read, and ch. 14 printed p. 108 gives the four controls a printed starting
 * state, so absence means those defaults rather than an unreadable Preferences panel. An interval
 * outside the printed vocabulary is kept as the row holds it — the select gains the stored choice,
 * exactly as the General tab's starting day of week does — because the panel must not silently
 * rewrite a value it cannot name.
 */
export function parseSummarizePeriods(value: unknown): SummarizePeriodsSection {
  const raw = isRecord(value) ? value : {};
  const interval = (stored: unknown, fallback: string): string =>
    typeof stored === "string" && stored.trim()
      ? stored.trim().toLowerCase()
      : fallback;
  return {
    byCalendar:
      typeof raw.by_calendar === "boolean"
        ? raw.by_calendar
        : SUMMARIZE_PERIODS_DEFAULT.byCalendar,
    byFinancialPeriod:
      typeof raw.by_financial_period === "boolean"
        ? raw.by_financial_period
        : SUMMARIZE_PERIODS_DEFAULT.byFinancialPeriod,
    wbsInterval: interval(raw.wbs_interval, SUMMARIZE_PERIODS_DEFAULT.wbsInterval),
    resourceInterval: interval(
      raw.resource_interval,
      SUMMARIZE_PERIODS_DEFAULT.resourceInterval,
    ),
  };
}

/**
 * The stored Earned Value tab, read tolerantly. A runtime without migration step 69 has no
 * cell to read and ch. 14 printed p. 57 names no starting choice, so absence means the three
 * values CUBI measured with before the tab existed. A choice outside the printed vocabulary
 * is kept as the row holds it and gains an option, the same rule the summarization intervals
 * follow: the panel must not silently rewrite a value it cannot name.
 */
export function parseEarnedValueDefaults(value: unknown): EarnedValueSection {
  const raw = isRecord(value) ? value : {};
  const choice = (stored: unknown, fallback: string): string =>
    typeof stored === "string" && stored.trim()
      ? stored.trim().toUpperCase()
      : fallback;
  const factor =
    raw.performance_factor === null || raw.performance_factor === undefined
      ? ""
      : String(raw.performance_factor).trim();
  return {
    performanceTechnique: choice(
      raw.performance_technique,
      EARNED_VALUE_DEFAULT.performanceTechnique,
    ),
    etcTechnique: choice(raw.etc_technique, EARNED_VALUE_DEFAULT.etcTechnique),
    performanceFactor: factor,
    calculationMode: choice(raw.calculation_mode, EARNED_VALUE_DEFAULT.calculationMode),
  };
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/**
 * One numeric group of the dialog, read field by field without inventing a value for any of them.
 *
 * Null for the whole group means the runtime answered with no such key, which is the state before
 * the preferences bootstrap ran; a null *inside* a group means that one field carries no number.
 * A number outside the printed range is kept rather than dropped: the row was accepted by the
 * server's own validate(), so a client that quietly rewrote it would be editing the tab behind the
 * administrator's back. The tab marks the out-of-range field instead.
 */
function parseLimitGroup(
  value: unknown,
  fields: readonly AdminLimitField[],
): Record<string, number | null> | null {
  if (!isRecord(value)) return null;
  const group: Record<string, number | null> = {};
  for (const field of fields) group[field.key] = numberOrNull(value[field.api]);
  return group;
}

/** The Time Periods tab: p. 86's four factors, p. 173's checkbox and its five abbreviations. */
function parseTimePeriods(value: unknown): AdminTimePeriods | null {
  if (!isRecord(value)) return null;
  const hours: Record<string, number | null> = {};
  for (const field of ADMIN_TIME_PERIOD_FIELDS) hours[field.key] = numberOrNull(value[field.api]);
  const abbreviations: Record<string, string> = {};
  for (const field of ADMIN_TIME_PERIOD_ABBREVIATIONS) {
    abbreviations[field.key] =
      typeof value[field.api] === "string" ? (value[field.api] as string) : "";
  }
  return {
    hours,
    abbreviations,
    // p. 173 prints both modes and the server stores a real boolean, so only an unread key falls
    // back — and it falls back to the marked state the same page recommends.
    useAssignedCalendarHours:
      typeof value.use_assigned_calendar_hours === "boolean"
        ? value.use_assigned_calendar_hours
        : true,
  };
}

/** The group back in the storage shape, every field present because the route merges over defaults. */
function limitGroupPayload(
  group: Record<string, number | null>,
  fields: readonly AdminLimitField[],
): Record<string, number | null> {
  const payload: Record<string, number | null> = {};
  for (const field of fields) payload[field.api] = group[field.key] ?? null;
  return payload;
}

function timePeriodsPayload(section: AdminTimePeriods): Record<string, unknown> {
  const payload: Record<string, unknown> = {
    use_assigned_calendar_hours: section.useAssignedCalendarHours,
  };
  for (const field of ADMIN_TIME_PERIOD_FIELDS) {
    payload[field.api] = section.hours[field.key] ?? null;
  }
  for (const field of ADMIN_TIME_PERIOD_ABBREVIATIONS) {
    payload[field.api] = section.abbreviations[field.key] ?? "";
  }
  return payload;
}

export function parsePreferences(value: unknown): AdminPreferences {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_PREFERENCES");
  }
  const dateDisplay = value.date_display;
  if (dateDisplay !== "gregorian" && dateDisplay !== "jalali") {
    throw new Error("INVALID_ADMIN_PREFERENCES");
  }
  const currency = requiredText(value.currency, "INVALID_ADMIN_PREFERENCES");
  if (currency.length !== 3 || !/^[A-Z]{3}$/.test(currency)) {
    throw new Error("INVALID_ADMIN_PREFERENCES");
  }
  const decimalPlaces = integer(value.decimal_places, "INVALID_ADMIN_PREFERENCES");
  if (decimalPlaces < 0 || decimalPlaces > 4) throw new Error("INVALID_ADMIN_PREFERENCES");
  const fiscalYearStartMonth = integer(
    value.fiscal_year_start_month,
    "INVALID_ADMIN_PREFERENCES",
  );
  if (fiscalYearStartMonth < 1 || fiscalYearStartMonth > 12) {
    throw new Error("INVALID_ADMIN_PREFERENCES");
  }
  // A runtime without the §6 column reads as "display in the base currency",
  // which is the same answer the server gives and keeps Preferences usable.
  const viewCurrency =
    typeof value.view_currency === "string" ? value.view_currency.trim() : "";
  if (viewCurrency && !/^[A-Z]{3}$/.test(viewCurrency)) {
    throw new Error("INVALID_ADMIN_PREFERENCES");
  }
  // The tier is the server's answer, never a client guess. A record without the key - every response before
  // ADM-004m, and every hand-built test record - reads as the project row, which is the behaviour the dialog
  // has always had; a value that is none of the three literals means the DTO and this parser disagree about
  // the contract, so it is refused rather than displayed as something it is not.
  if (
    value.scope !== undefined &&
    value.scope !== null &&
    value.scope !== "project" &&
    value.scope !== "application" &&
    value.scope !== "defaults"
  ) {
    throw new Error("INVALID_ADMIN_PREFERENCES");
  }
  const scope: AdminPreferencesScope =
    value.scope === "application" || value.scope === "defaults" ? value.scope : "project";
  return {
    currency,
    unitOfMeasure: requiredText(value.unit_of_measure, "INVALID_ADMIN_PREFERENCES"),
    dateDisplay,
    decimalPlaces,
    fiscalYearStartMonth,
    wbsCategoryName:
      typeof value.wbs_category_name === "string" && value.wbs_category_name.trim()
        ? value.wbs_category_name
        : WBS_CATEGORY_DEFAULT_NAME,
    viewCurrency,
    // A runtime without migration step 33 has no column to read, and the guide's
    // default for the checkbox is clear (p. 59), so absence means false rather
    // than making the whole preferences panel unreadable.
    passwordPolicyEnabled: value.password_policy_enabled === true,
    // A runtime without migration step 37 has no General columns to read, and
    // ch.12 printed p.5 gives no starting value for any of the three, so absence
    // means unset rather than an unreadable preferences panel.
    codeSeparator:
      typeof value.code_separator === "string" ? value.code_separator : "",
    weekStartDay:
      typeof value.week_start_day === "string"
        ? value.week_start_day.trim().toLowerCase()
        : "",
    defaultActivityDuration:
      typeof value.default_activity_duration === "string"
        ? value.default_activity_duration.trim().toLowerCase()
        : "",
    // A runtime without migration step 38 has no document-security column, and the
    // printed field carries no starting value either, so absence means an empty list
    // - which is exactly the state that blocks no upload (p. 3).
    invalidDocumentTypes:
      typeof value.invalid_document_types === "string"
        ? value.invalid_document_types
        : "",
    // A runtime without migration step 56 has no section cell, and ch. 14 printed p. 108 prints the
    // starting marks, so absence reads as the printed state rather than as an unreadable dialog.
    summarizePeriods: parseSummarizePeriods(value.summarize_periods),
    // Step 69's cell, absent on a runtime that has not migrated yet, which reads as the
    // three values CUBI measured with before the tab existed.
    earnedValue: parseEarnedValueDefaults(value.earned_value),
    // The three Professional-only tabs of ch. 12 pp. 6-7 ride on the same row. Absence reads as "no
    // group stored", never as zeroes: the printed pages give no starting number for any of the
    // thirteen Data Limits fields, so inventing one would put an undocumented ceiling into a
    // structure the write paths then enforce.
    idLengths: parseLimitGroup(value.id_lengths, ADMIN_ID_LENGTH_FIELDS),
    dataLimits: parseLimitGroup(value.data_limits, ADMIN_DATA_LIMIT_FIELDS),
    timePeriods: parseTimePeriods(value.time_periods),
    // ch. 14 printed p. 108 gives the URL a printed default and the checkbox no mark, but both
    // keys are still absent on a runtime before deployment step 41 — so absence stays "not stored"
    // rather than silently writing Oracle's URL into a row that never had one.
    onlineHelpUrl: typeof value.online_help_url === "string" ? value.online_help_url : null,
    onlineHelpF1Enabled:
      typeof value.online_help_f1_enabled === "boolean"
        ? value.online_help_f1_enabled
        : null,
    onlineHelpEnabled:
      typeof value.online_help_enabled === "boolean" ? value.online_help_enabled : null,
    // A runtime without migration step 42 has no industry column, and ch. 12 printed p. 9 prints no
    // starting industry, so absence reads as unset rather than as an unreadable dialog. The two effect
    // columns are the server's own derivation of that page's table, so the client carries them without
    // re-deriving the rule.
    industryType:
      typeof value.industry_type === "string" ? value.industry_type.trim() : "",
    industryTerminology:
      typeof value.industry_terminology === "string"
        ? value.industry_terminology
        : null,
    industryStartupWindow:
      typeof value.industry_startup_window === "string"
        ? value.industry_startup_window
        : null,
    // The server spells the printed column; a key it does not send stays absent so the client falls
    // back to its own table rather than printing an empty caption.
    industryLabels: industryServerLabels(value.industry_labels),
    scope,
    revision: integer(value.revision, "INVALID_ADMIN_PREFERENCES"),
    updatedAt: typeof value.updated_at === "string" ? value.updated_at : null,
    updatedBy: typeof value.updated_by === "string" ? value.updated_by : null,
  };
}

export function parseExceptionSiteList(value: unknown): ExceptionSiteList {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_SITE_LIST");
  }
  if (!Array.isArray(value.sites)) throw new Error("INVALID_ADMIN_SITE_LIST");
  const sites = value.sites.map((entry) => {
    if (!isRecord(entry)) throw new Error("INVALID_ADMIN_SITE_LIST");
    const marked = entry.is_launchable;
    if (typeof marked !== "boolean") throw new Error("INVALID_ADMIN_SITE_LIST");
    // The template is not trimmed here: p. 4 stores the row as typed and the server
    // has already refused anything blank, space-bearing or scheme-less, so a client
    // that tidied it further would be a second copy of that rule.
    return {
      template: requiredText(entry.template, "INVALID_ADMIN_SITE_LIST"),
      isLaunchable: marked,
    };
  });
  return {
    sites,
    // A runtime that predates the tab sends no scheme list; the note then names none
    // rather than the client quoting six forms it has not been served.
    schemes: Array.isArray(value.site_schemes)
      ? value.site_schemes.filter(
          (scheme): scheme is string => typeof scheme === "string",
        )
      : [],
    revision: integer(value.revision, "INVALID_ADMIN_SITE_LIST"),
  };
}

export function parseSiteDecisions(value: unknown): SiteLaunchDecision[] {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_SITE_LAUNCHABILITY");
  }
  if (!Array.isArray(value.decisions)) throw new Error("INVALID_SITE_LAUNCHABILITY");
  return value.decisions.map((entry) => {
    if (!isRecord(entry)) throw new Error("INVALID_SITE_LAUNCHABILITY");
    if (typeof entry.launchable !== "boolean") {
      throw new Error("INVALID_SITE_LAUNCHABILITY");
    }
    return {
      url: typeof entry.url === "string" ? entry.url : "",
      launchable: entry.launchable,
      decidedBy: typeof entry.decided_by === "string" ? entry.decided_by : null,
      overrideOf: typeof entry.override_of === "string" ? entry.override_of : null,
    };
  });
}

export function parsePermissionMatrix(value: unknown): PermissionMatrix {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_MATRIX");
  }
  if (!Array.isArray(value.permissions) || !value.permissions.length) {
    throw new Error("INVALID_ADMIN_MATRIX");
  }
  const permissions = value.permissions.map((permission) =>
    requiredText(permission, "INVALID_ADMIN_MATRIX"),
  );
  if (new Set(permissions).size !== permissions.length) throw new Error("INVALID_ADMIN_MATRIX");
  if (!Array.isArray(value.roles) || !value.roles.length) throw new Error("INVALID_ADMIN_MATRIX");
  const roles: PermissionRole[] = [];
  for (const entry of value.roles) {
    if (!isRecord(entry)) throw new Error("INVALID_ADMIN_MATRIX");
    if (!Array.isArray(entry.permissions)) throw new Error("INVALID_ADMIN_MATRIX");
    const granted = entry.permissions.map((permission) =>
      requiredText(permission, "INVALID_ADMIN_MATRIX"),
    );
    if (granted.some((permission) => !permissions.includes(permission))) {
      throw new Error("INVALID_ADMIN_MATRIX");
    }
    roles.push({
      role: requiredText(entry.role, "INVALID_ADMIN_MATRIX"),
      permissions: [...new Set(granted)],
    });
  }
  if (new Set(roles.map((role) => role.role)).size !== roles.length) {
    throw new Error("INVALID_ADMIN_MATRIX");
  }
  return { roles, permissions };
}

export function parseDictionaryEntry(value: unknown): DictionaryEntry {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_DICTIONARY");
  }
  if (typeof value.is_active !== "boolean") throw new Error("INVALID_ADMIN_DICTIONARY");
  const sequence = integer(value.sequence, "INVALID_ADMIN_DICTIONARY");
  if (sequence < 0 || sequence > 9999) throw new Error("INVALID_ADMIN_DICTIONARY");
  return {
    dictionaryCode: dictionaryCodeOf(value.dictionary_code),
    entryId: requiredText(value.entry_id, "INVALID_ADMIN_DICTIONARY"),
    label: requiredText(value.label, "INVALID_ADMIN_DICTIONARY"),
    sequence,
    isActive: value.is_active,
    parentEntryId:
      typeof value.parent_entry_id === "string" && value.parent_entry_id
        ? value.parent_entry_id
        : null,
    attributes: isRecord(value.attributes)
      ? Object.fromEntries(
          Object.entries(value.attributes)
            .filter(([, flag]) => typeof flag === "boolean")
            .map(([flagName, flag]) => [flagName, flag as boolean]),
        )
      : {},
    revision: integer(value.revision, "INVALID_ADMIN_DICTIONARY"),
    updatedAt: typeof value.updated_at === "string" ? value.updated_at : null,
    updatedBy: typeof value.updated_by === "string" ? value.updated_by : null,
  };
}

export function parseDictionaryList(value: unknown): {
  codes: AdminDictionaryCode[];
  entries: DictionaryEntry[];
} {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_DICTIONARY_LIST");
  }
  if (!Array.isArray(value.dictionary_codes)) throw new Error("INVALID_ADMIN_DICTIONARY_LIST");
  const codes = value.dictionary_codes.map((code) => dictionaryCodeOf(code));
  if (!Array.isArray(value.entries)) throw new Error("INVALID_ADMIN_DICTIONARY_LIST");
  const entries = value.entries.map((entry) => parseDictionaryEntry(entry));
  const keys = new Set(entries.map((entry) => `${entry.dictionaryCode}/${entry.entryId}`));
  if (keys.size !== entries.length) throw new Error("INVALID_ADMIN_DICTIONARY_LIST");
  return { codes, entries };
}

export function parseFinancialPeriodList(value: unknown): FinancialPeriod[] {
  if (!isRecord(value) || value.contract_version !== PERIOD_API_VERSION) {
    throw new Error("INVALID_FINANCIAL_PERIOD_LIST");
  }
  if (!Array.isArray(value.financial_periods)) throw new Error("INVALID_FINANCIAL_PERIOD_LIST");
  return value.financial_periods.map((entry) => {
    if (!isRecord(entry)) throw new Error("INVALID_FINANCIAL_PERIOD_LIST");
    const period = entry.financial_period;
    if (!isRecord(period)) throw new Error("INVALID_FINANCIAL_PERIOD_LIST");
    const status = period.status;
    if (status !== "OPEN" && status !== "CLOSED") throw new Error("INVALID_FINANCIAL_PERIOD_LIST");
    const startDate = requiredText(period.start_date, "INVALID_FINANCIAL_PERIOD_LIST");
    const endDate = requiredText(period.end_date, "INVALID_FINANCIAL_PERIOD_LIST");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(startDate) || !/^\d{4}-\d{2}-\d{2}$/.test(endDate)) {
      throw new Error("INVALID_FINANCIAL_PERIOD_LIST");
    }
    return {
      periodId: requiredText(period.period_id, "INVALID_FINANCIAL_PERIOD_LIST"),
      name: requiredText(period.name, "INVALID_FINANCIAL_PERIOD_LIST"),
      startDate,
      endDate,
      status,
    };
  });
}

export async function loadPreferences(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<AdminPreferences>> {
  const result = await transport.get<unknown>(adminPath(context, "/preferences"), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parsePreferences(result.data) };
  } catch {
    return localError("INVALID_ADMIN_PREFERENCES");
  }
}

/**
 * The Admin Preferences write body, built once because the project row and the application-wide row are the
 * same columns of the same table.
 *
 * G57535-02 ch. 12 printed p. 3 of 49: "Your organization can define a series of application-wide parameters
 * and values that apply to all projects", and "Application administrators use the Admin Preferences dialog box
 * to establish default settings." The printed dialog reaches both rows; CUBI stores the second as one more row
 * of `project_administration_preferences` under the reserved `__application__` id
 * (`src/construction_pm/administration_scope.py`), so the two writes differ only in the path they are sent to.
 * Keeping one payload builder is what stops the two rows from drifting apart on the thirteen Data Limits
 * fields, the four Summarize controls and the "send the group whole" rule the tabs depend on.
 */
function preferencesBody(
  input: AdminPreferencesInput,
  expectedRevision: number,
): Record<string, unknown> {
  return {
    currency: input.currency,
    unit_of_measure: input.unitOfMeasure,
    date_display: input.dateDisplay,
    decimal_places: input.decimalPlaces,
    fiscal_year_start_month: input.fiscalYearStartMonth,
    wbs_category_name: input.wbsCategoryName,
    // Absent and empty both mean "display in the base currency" (§6 p.52),
    // so a caller that has no view-currency control leaves the key out.
    ...(input.viewCurrency === undefined
      ? {}
      : { view_currency: input.viewCurrency }),
    password_policy_enabled: input.passwordPolicyEnabled,
    // ch.12 printed p.5: the General tab is part of the same dialog, so the
    // preferences body carries it. A caller with no General controls leaves the
    // keys out, which the route reads as "unchanged".
    ...(input.codeSeparator === undefined
      ? {}
      : { code_separator: input.codeSeparator }),
    ...(input.weekStartDay === undefined
      ? {}
      : { week_start_day: input.weekStartDay }),
    ...(input.defaultActivityDuration === undefined
      ? {}
      : { default_activity_duration: input.defaultActivityDuration }),
    ...(input.invalidDocumentTypes === undefined
      ? {}
      : { invalid_document_types: input.invalidDocumentTypes }),
    // ch. 11 printed p. 9 makes this the section the next summarize run obeys, so the dialog that
    // shows it sends all four controls; a caller with no such control leaves the key out, which
    // the route reads as "unchanged".
    ...(input.summarizePeriods === undefined
      ? {}
      : {
          summarize_periods: {
            by_calendar: input.summarizePeriods.byCalendar,
            by_financial_period: input.summarizePeriods.byFinancialPeriod,
            wbs_interval: input.summarizePeriods.wbsInterval,
            resource_interval: input.summarizePeriods.resourceInterval,
          },
        }),
    // ch. 12 printed p. 9 makes the Industry tab a control of this same row, so the dialog that shows
    // it sends the choice; a caller with no Industry control leaves the key out, which the route reads
    // as "unchanged" (the preferences route keeps the stored value).
    // ch. 14 printed p. 57 puts the three sections on this same dialog, so the panel that
    // shows them sends the group whole; a caller with no such control leaves the key out,
    // which the route reads as "unchanged". A blank PF is sent as null, the cleared field
    // p. 57 leaves the other four methods with.
    ...(input.earnedValue === undefined
      ? {}
      : {
          earned_value: {
            performance_technique: input.earnedValue.performanceTechnique,
            etc_technique: input.earnedValue.etcTechnique,
            performance_factor: input.earnedValue.performanceFactor.trim() || null,
            calculation_mode: input.earnedValue.calculationMode,
          },
        }),
    ...(input.industryType === undefined
      ? {}
      : { industry_type: input.industryType }),
    // ch. 12 printed pp. 6-7 puts the three tabs on the same dialog as the fields above, so the
    // body carries each group whole. Whole, not partial: the route merges a group over its module
    // defaults (IdLengths.merged(IdLengths.defaults(), ...)), so a payload naming one field resets
    // the other fields of that tab.
    ...(input.idLengths
      ? { id_lengths: limitGroupPayload(input.idLengths, ADMIN_ID_LENGTH_FIELDS) }
      : {}),
    ...(input.dataLimits
      ? { data_limits: limitGroupPayload(input.dataLimits, ADMIN_DATA_LIMIT_FIELDS) }
      : {}),
    ...(input.timePeriods ? { time_periods: timePeriodsPayload(input.timePeriods) } : {}),
    // ch. 12 printed p. 8 / ch. 14 printed p. 108: the pair is sent as two keys, and validate()
    // refuses the one combination the printed dialog cannot show — the F1 mark with a blank URL.
    ...(input.onlineHelpUrl === undefined || input.onlineHelpUrl === null
      ? {}
      : { online_help_url: input.onlineHelpUrl }),
    ...(input.onlineHelpF1Enabled === undefined || input.onlineHelpF1Enabled === null
      ? {}
      : { online_help_f1_enabled: input.onlineHelpF1Enabled }),
    expected_revision: expectedRevision,
  };
}

export async function savePreferences(
  transport: ApiTransport,
  context: ProjectContext,
  input: AdminPreferencesInput,
  expectedRevision: number,
): Promise<ApiResult<AdminPreferences>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    adminPath(context, "/preferences"),
    preferencesBody(input, expectedRevision),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parsePreferences(result.data) };
  } catch {
    return localError("INVALID_ADMIN_PREFERENCES");
  }
}

/**
 * Read the application-wide row of the same dialog (ADM-004n).
 *
 * The reserved key travels in the path because the server's dispatch for it sits inside the project routes
 * handler and maps `application-preferences` itself
 * (`src/construction_pm/http/project_lifecycle_routes.py:8302-8311`), so `adminPath` is reused rather than a
 * second path builder being invented. A read on a fresh installation answers `scope: "defaults"` - no row
 * exists yet - which is the printed page's "check the defaults that have been defined", not an error.
 */
export async function loadApplicationPreferences(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<AdminPreferences>> {
  const result = await transport.get<unknown>(
    adminPath(context, APPLICATION_PREFERENCES_SUFFIX),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parsePreferences(result.data) };
  } catch {
    return localError("INVALID_ADMIN_PREFERENCES");
  }
}

/**
 * Write the application-wide row, under the same revision lock and the same privilege pair the project row
 * costs (`_require_preferences_privileges(..., project_id=APPLICATION_SCOPE_PROJECT_ID, ...)`), so an
 * administrator without the edit privilege is refused by the route rather than by a client-side guess.
 */
export async function saveApplicationPreferences(
  transport: ApiTransport,
  context: ProjectContext,
  input: AdminPreferencesInput,
  expectedRevision: number,
): Promise<ApiResult<AdminPreferences>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const body = preferencesBody(input, expectedRevision);
  // One builder, then this one key removed. The reserved route refuses `view_currency` *by name* rather
  // than ignoring it (`REFUSED_APPLICATION_FIELDS`, src/construction_pm/administration_api.py:168-170),
  // because Admin, Currencies is keyed on (tenant, project) and an application-wide row has no currency
  // list a selection could be a member of. The dialog's draft always carries a string there -
  // `parsePreferences` reads an absent column as `""` and `inputFrom` passes it on - so sending the
  // shared shape unchanged makes every served Save of this tab a refusal. Measured on a fresh preview
  // (D:/Temp/adm004n/view_currency_probe.py): the dialog's body answered 400
  // ADMIN_APPLICATION_VIEW_CURRENCY_UNSUPPORTED, the same body without that key answered 200 at
  // revision 1, and the project route took the identical body at 200 - the rule is the reserved row's,
  // not a validator that rejects an empty string. `savePreferences` keeps naming the key, because
  // clearing a project's view currency is an edit that route understands.
  delete body.view_currency;
  const result = await transport.put<Record<string, unknown>, unknown>(
    adminPath(context, APPLICATION_PREFERENCES_SUFFIX),
    body,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parsePreferences(result.data) };
  } catch {
    return localError("INVALID_ADMIN_PREFERENCES");
  }
}

/**
 * Read the Exception Site List tab (ch. 12 printed p. 4, ch. 14 printed p. 62).
 *
 * The list is read on its own rather than picked out of the preferences body because the
 * write is guarded on the same revision the read carries: a tab that edited rows it had
 * never served would be editing rows another administrator had already replaced.
 */
export async function loadExceptionSites(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ExceptionSiteList>> {
  const result = await transport.get<unknown>(
    adminPath(context, "/preferences/exception-sites"),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseExceptionSiteList(result.data) };
  } catch {
    return localError("INVALID_ADMIN_SITE_LIST");
  }
}

/**
 * Replace the tab's rows, under the preferences revision guard.
 *
 * One write per save, exactly as the dialog behaves: ch. 12 printed p. 4 has the
 * administrator Add, type and mark rows and then leave the tab, not one request per
 * keystroke. The whole list goes because the printed Delete acts on a selection from the
 * list, so a row's place is part of what the tab holds.
 */
export async function saveExceptionSites(
  transport: ApiTransport,
  context: ProjectContext,
  sites: ExceptionSiteRow[],
  expectedRevision: number,
): Promise<ApiResult<ExceptionSiteList>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    adminPath(context, "/preferences/exception-sites"),
    {
      sites: sites.map((row) => ({
        template: row.template,
        is_launchable: row.isLaunchable,
      })),
      expected_revision: expectedRevision,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseExceptionSiteList(result.data) };
  } catch {
    return localError("INVALID_ADMIN_SITE_LIST");
  }
}

/**
 * Ask the server which of these urls a user may launch.
 *
 * This is a read of the printed rule, and the rule lives in
 * ``construction_pm.exception_sites``: ch. 12 printed p. 4 makes the match depend on the
 * six schemes, on ``%20`` standing for a space, on a wildcard stopping at a path
 * separator, and on a marked wildcard overriding an unmarked row. The batch goes as JSON
 * rather than a query string for the first reason — a query string would percent-decode
 * the ``%20`` the stored template needs.
 */
export async function loadSiteLaunchability(
  transport: ApiTransport,
  context: ProjectContext,
  urls: string[],
): Promise<ApiResult<SiteLaunchDecision[]>> {
  const result = await transport.post<Record<string, unknown>, unknown>(
    adminPath(context, "/preferences/exception-sites/launchable"),
    { urls },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseSiteDecisions(result.data) };
  } catch {
    return localError("INVALID_SITE_LAUNCHABILITY");
  }
}

export async function loadPermissionMatrix(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<PermissionMatrix>> {
  const result = await transport.get<unknown>(
    adminPath(context, "/permission-matrix"),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parsePermissionMatrix(result.data) };
  } catch {
    return localError("INVALID_ADMIN_MATRIX");
  }
}

export async function loadDictionaries(
  transport: ApiTransport,
  context: ProjectContext,
  filters: { code: string; search: string },
): Promise<ApiResult<{ codes: AdminDictionaryCode[]; entries: DictionaryEntry[] }>> {
  const params = new URLSearchParams();
  if (filters.code) params.set("dictionary_code", filters.code);
  if (filters.search) params.set("search", filters.search);
  const query = params.toString();
  const result = await transport.get<unknown>(
    `${adminPath(context, "/dictionaries")}${query ? `?${query}` : ""}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseDictionaryList(result.data) };
  } catch {
    return localError("INVALID_ADMIN_DICTIONARY_LIST");
  }
}

export async function saveDictionary(
  transport: ApiTransport,
  context: ProjectContext,
  input: DictionaryDraft,
  editingRevision?: number,
  idempotencyKey?: string,
): Promise<ApiResult<DictionaryEntry>> {
  if (editingRevision === undefined) {
    if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
    const result = await transport.post<Record<string, unknown>, unknown>(
      adminPath(context, "/dictionaries"),
      {
        dictionary_code: input.dictionaryCode,
        entry_id: input.entryId,
        label: input.label,
        sequence: input.sequence,
        is_active: input.isActive,
        parent_entry_id: input.parentEntryId ?? null,
        attributes: input.attributes ?? {},
      },
      context,
      idempotencyKey,
    );
    if (!result.ok) return result;
    try {
      return { ok: true, data: parseDictionaryEntry(result.data) };
    } catch {
      return localError("INVALID_ADMIN_DICTIONARY");
    }
  }
  if (!transport.patch) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.patch<Record<string, unknown>, unknown>(
    adminPath(
      context,
      `/dictionaries/${encodeURIComponent(input.dictionaryCode)}/${encodeURIComponent(input.entryId)}`,
    ),
    {
      label: input.label,
      sequence: input.sequence,
      is_active: input.isActive,
      // The server rebuilds the entry from this payload, so an edit that only
      // changes the label has to carry the hierarchy and the view columns too.
      parent_entry_id: input.parentEntryId ?? null,
      attributes: input.attributes ?? {},
      expected_revision: editingRevision,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseDictionaryEntry(result.data) };
  } catch {
    return localError("INVALID_ADMIN_DICTIONARY");
  }
}

export type CategoryDeletion = {
  deleted: boolean;
  deletedEntries: string[];
  childrenRemoved: string[];
  references: Record<string, number>;
  detachedAssignments: Record<string, number>;
};

/**
 * Delete one dictionary entry.
 *
 * G57530-01 §5 p.49 deletes a category together with its children and p.51
 * confirms a value that is still in use, so both answers are carried as flags
 * instead of a second request.
 */
export async function deleteDictionary(
  transport: ApiTransport,
  context: ProjectContext,
  entry: { dictionaryCode: string; entryId: string; revision: number },
  options: { cascadeChildren?: boolean; confirmInUse?: boolean } = {},
): Promise<ApiResult<CategoryDeletion>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    adminPath(
      context,
      `/dictionaries/${encodeURIComponent(entry.dictionaryCode)}/${encodeURIComponent(entry.entryId)}`,
    ),
    {
      expected_revision: entry.revision,
      cascade_children: options.cascadeChildren === true,
      confirm_in_use: options.confirmInUse === true,
    },
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.deleted !== true) {
    return localError("INVALID_ADMIN_DICTIONARY_DELETE");
  }
  const counts = (value: unknown): Record<string, number> =>
    isRecord(value)
      ? Object.fromEntries(
          Object.entries(value)
            .filter(([, count]) => typeof count === "number")
            .map(([key, count]) => [key, count as number]),
        )
      : {};
  const strings = (value: unknown): string[] =>
    Array.isArray(value) ? value.map((item) => String(item)) : [];
  return {
    ok: true,
    data: {
      deleted: true,
      deletedEntries: strings(result.data.deleted_entries),
      childrenRemoved: strings(result.data.children_removed),
      references: counts(result.data.references),
      detachedAssignments: counts(result.data.detached_assignments),
    },
  };
}

/** One tab of the Admin Categories dialog, with only the commands the guide gives it. */
export type AdminCategoryTab = {
  code: AdminDictionaryCode;
  label: string;
  labelFa: string;
  ordering: boolean;
  hierarchy: boolean;
  create: boolean;
  rename: boolean;
  delete: boolean;
  cascadeDelete: boolean;
  inUseConfirm: boolean;
  renameableCategory: boolean;
  hasReferences: boolean;
  attributes: string[];
};

/** One grid row: the stored entry plus the nesting and in-use facts of §5. */
export type AdminCategoryRow = DictionaryEntry & {
  depth: number;
  childCount: number;
  referenceCount: number | null;
  referencesKnown: boolean;
};

export type AdminCategoryGrid = {
  tab: AdminCategoryTab;
  rows: AdminCategoryRow[];
  movable: boolean;
  nestable: boolean;
};

const CATEGORY_ERROR = "INVALID_ADMIN_CATEGORY_TABS";
const GRID_ERROR = "INVALID_ADMIN_CATEGORY_GRID";

function flagList(value: unknown, code: string): string[] {
  if (!Array.isArray(value)) throw new Error(code);
  return value.map((item) => requiredText(item, code));
}

function parseCategoryTab(value: unknown): AdminCategoryTab {
  if (!isRecord(value)) throw new Error(CATEGORY_ERROR);
  return {
    code: dictionaryCodeOf(value.code),
    label: requiredText(value.en, CATEGORY_ERROR),
    labelFa: typeof value.fa === "string" ? value.fa : "",
    ordering: value.ordering === true,
    hierarchy: value.hierarchy === true,
    create: value.create === true,
    rename: value.rename === true,
    delete: value.delete === true,
    cascadeDelete: value.cascade_delete === true,
    inUseConfirm: value.in_use_confirm === true,
    renameableCategory: value.renameable_category === true,
    hasReferences: value.has_references === true,
    attributes: Array.isArray(value.attributes)
      ? value.attributes.map((attribute) => String(attribute))
      : [],
  };
}

export function parseCategoryTabs(value: unknown): AdminCategoryTab[] {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error(CATEGORY_ERROR);
  }
  if (!Array.isArray(value.tabs) || !value.tabs.length) throw new Error(CATEGORY_ERROR);
  const tabs = value.tabs.map((tab) => parseCategoryTab(tab));
  const codes = new Set(tabs.map((tab) => tab.code));
  if (codes.size !== tabs.length) throw new Error(CATEGORY_ERROR);
  return tabs;
}

function parseCategoryRow(value: unknown): AdminCategoryRow {
  if (!isRecord(value)) throw new Error(GRID_ERROR);
  return {
    ...parseDictionaryEntry(value),
    depth: integer(value.depth, GRID_ERROR),
    childCount: integer(value.child_count, GRID_ERROR),
    referenceCount: typeof value.reference_count === "number" ? value.reference_count : null,
    referencesKnown: value.references_known === true,
  };
}

export function parseCategoryGrid(value: unknown): AdminCategoryGrid {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error(GRID_ERROR);
  }
  if (!Array.isArray(value.rows)) throw new Error(GRID_ERROR);
  const rows = value.rows.map((row) => parseCategoryRow(row));
  if (!isRecord(value.tab)) throw new Error(GRID_ERROR);
  const tab = parseCategoryTab(value.tab);
  if (value.dictionary_code !== tab.code) throw new Error(GRID_ERROR);
  return {
    tab,
    rows,
    movable: value.movable === true,
    nestable: value.nestable === true,
  };
}

export async function loadCategoryTabs(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<AdminCategoryTab[]>> {
  const result = await transport.get<unknown>(adminPath(context, "/categories"), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseCategoryTabs(result.data) };
  } catch {
    return localError(CATEGORY_ERROR);
  }
}

export async function loadAdminCategoryGrid(
  transport: ApiTransport,
  context: ProjectContext,
  code: string,
  search = "",
): Promise<ApiResult<AdminCategoryGrid>> {
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  const query = params.toString();
  const result = await transport.get<unknown>(
    `${adminPath(context, `/categories/${encodeURIComponent(code)}`)}${query ? `?${query}` : ""}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseCategoryGrid(result.data) };
  } catch {
    return localError(GRID_ERROR);
  }
}

/** Shift Up/Down/Right/Left; the reply is the reordered grid (§5 p.44-49). */
export async function moveCategoryEntry(
  transport: ApiTransport,
  context: ProjectContext,
  grid: { code: string; entryId: string },
  direction: "up" | "down" | "right" | "left",
): Promise<ApiResult<DictionaryEntry[]>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    adminPath(
      context,
      `/dictionaries/${encodeURIComponent(grid.code)}/${encodeURIComponent(grid.entryId)}/move`,
    ),
    { direction },
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || !Array.isArray(result.data.entries)) {
    return localError(GRID_ERROR);
  }
  try {
    return { ok: true, data: result.data.entries.map((row) => parseDictionaryEntry(row)) };
  } catch {
    return localError(GRID_ERROR);
  }
}

export async function deleteCategoryValue(
  transport: ApiTransport,
  context: ProjectContext,
  entry: { dictionaryCode: string; entryId: string; revision: number },
  options: { cascadeChildren?: boolean; confirmInUse?: boolean },
): Promise<ApiResult<CategoryDeletion>> {
  return deleteDictionary(transport, context, entry, options);
}

/** §5 p.45: renaming the WBS category renames its tab, not its values. */
export async function renameWbsCategory(
  transport: ApiTransport,
  context: ProjectContext,
  preferences: AdminPreferences,
  name: string,
): Promise<ApiResult<AdminPreferences>> {
  return savePreferences(
    transport,
    context,
    { ...inputFrom(preferences), wbsCategoryName: name },
    preferences.revision,
  );
}

/**
 * One row of the Admin, Currencies table of G57530-01 §6 (printed pp. 52-53).
 *
 * The guide gives the dialog its General tab (ID, name, symbol, global exchange
 * rate) and its Appearance tab (decimal separator, thousands separator, decimal
 * places and the positive or negative format). ``exchangeRate`` stays a string so
 * a stored ``0.75`` renders exactly as the server holds it instead of through
 * binary float rounding, and ``revision`` 0 marks the projected base row that has
 * never been written to the table.
 */
export const CURRENCY_NEGATIVE_FORMATS = [
  "minus",
  "parentheses",
  "trailing_minus",
] as const;
export type CurrencyNegativeFormat = (typeof CURRENCY_NEGATIVE_FORMATS)[number];
export const CURRENCY_DECIMAL_SEPARATORS = [".", ","] as const;
export const CURRENCY_THOUSANDS_SEPARATORS = [",", ".", " ", "-"] as const;

export type AdminCurrency = {
  currencyId: string;
  name: string;
  symbol: string;
  exchangeRate: string;
  isBase: boolean;
  decimalSeparator: string;
  thousandsSeparator: string;
  decimalPlaces: number;
  negativeFormat: CurrencyNegativeFormat;
  revision: number;
  updatedAt: string | null;
  updatedBy: string | null;
};

export type AdminCurrencyDraft = {
  currencyId: string;
  name: string;
  symbol: string;
  exchangeRate: string;
  isBase: boolean;
  decimalSeparator: string;
  thousandsSeparator: string;
  decimalPlaces: number;
  negativeFormat: CurrencyNegativeFormat;
};

/** What §6 p.52 shows a user once a view currency is selected. */
export type CurrencyConversion = {
  amount: string;
  currencyId: string;
  currencyName: string;
  symbol: string;
  exchangeRate: string;
  isBase: boolean;
  decimalPlaces: number;
  displayAmount: string;
  displayText: string;
  storedAmount: string;
  baseCurrency: string;
  viewCurrency: string;
};

function negativeFormat(value: unknown): CurrencyNegativeFormat {
  if (
    typeof value === "string" &&
    (CURRENCY_NEGATIVE_FORMATS as readonly string[]).includes(value)
  ) {
    return value as CurrencyNegativeFormat;
  }
  throw new Error("INVALID_ADMIN_CURRENCY_LIST");
}

/**
 * A separator is read as the exact character it is. A space is one of the
 * thousands separators §6 offers, so this cannot reuse the trim-based reader.
 */
function separator(value: unknown, allowed: readonly string[]): string {
  if (typeof value === "string" && allowed.includes(value)) return value;
  throw new Error("INVALID_ADMIN_CURRENCY_LIST");
}

export function parseCurrency(value: unknown): AdminCurrency {
  if (!isRecord(value)) throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  const currencyId = requiredText(value.currency_id, "INVALID_ADMIN_CURRENCY_LIST");
  if (!/^[A-Z]{3}$/.test(currencyId)) throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  if (typeof value.is_base !== "boolean") throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  const decimalPlaces = integer(value.decimal_places, "INVALID_ADMIN_CURRENCY_LIST");
  if (decimalPlaces < 0 || decimalPlaces > 4) throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  const decimalSeparator = separator(
    value.decimal_separator,
    CURRENCY_DECIMAL_SEPARATORS,
  );
  const thousandsSeparator = separator(
    value.thousands_separator,
    CURRENCY_THOUSANDS_SEPARATORS,
  );
  // The store refuses a row whose two separators are the same character, and a
  // table that answers with one would render amounts nobody can read.
  if (decimalSeparator === thousandsSeparator) {
    throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  }
  return {
    currencyId,
    name: requiredText(value.name, "INVALID_ADMIN_CURRENCY_LIST"),
    symbol: requiredText(value.symbol, "INVALID_ADMIN_CURRENCY_LIST"),
    exchangeRate: requiredText(value.exchange_rate, "INVALID_ADMIN_CURRENCY_LIST"),
    isBase: value.is_base,
    decimalSeparator,
    thousandsSeparator,
    decimalPlaces,
    negativeFormat: negativeFormat(value.negative_format),
    revision: integer(value.revision, "INVALID_ADMIN_CURRENCY_LIST"),
    updatedAt: typeof value.updated_at === "string" ? value.updated_at : null,
    updatedBy: typeof value.updated_by === "string" ? value.updated_by : null,
  };
}

export function parseCurrencyList(value: unknown): AdminCurrency[] {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  }
  if (!Array.isArray(value.currencies)) throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  const rows = value.currencies.map(parseCurrency);
  if (new Set(rows.map((row) => row.currencyId)).size !== rows.length) {
    throw new Error("INVALID_ADMIN_CURRENCY_LIST");
  }
  return rows;
}

function parseConversion(value: unknown): CurrencyConversion {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_CONVERSION");
  }
  const asText = (key: string): string =>
    typeof value[key] === "string" ? (value[key] as string) : String(value[key] ?? "");
  // The notice the page builds reads the amount, both results and the two
  // currency IDs, so a reply that omits one of them is a contract break rather
  // than a sentence with a blank in it. The symbol may be absent, and an empty
  // view currency is the documented "display in the base" state.
  for (const key of [
    "amount",
    "currency_id",
    "display_amount",
    "display_text",
    "stored_amount",
    "base_currency",
  ]) {
    if (typeof value[key] !== "string" || !value[key]) {
      throw new Error("INVALID_ADMIN_CONVERSION");
    }
  }
  if (typeof value.is_base !== "boolean") throw new Error("INVALID_ADMIN_CONVERSION");
  return {
    amount: asText("amount"),
    currencyId: asText("currency_id"),
    currencyName: asText("currency_name"),
    symbol: asText("symbol"),
    exchangeRate: asText("exchange_rate"),
    isBase: value.is_base,
    decimalPlaces: integer(value.decimal_places, "INVALID_ADMIN_CONVERSION"),
    displayAmount: asText("display_amount"),
    displayText: asText("display_text"),
    storedAmount: asText("stored_amount"),
    baseCurrency: asText("base_currency"),
    viewCurrency: asText("view_currency"),
  };
}

export async function loadCurrencies(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<AdminCurrency[]>> {
  const result = await transport.get<unknown>(adminPath(context, "/currencies"), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseCurrencyList(result.data) };
  } catch {
    return localError("INVALID_ADMIN_CURRENCY_LIST");
  }
}

/**
 * Save one currency row.
 *
 * A create posts the new ID; §6 p.53 changes the base currency by typing a new
 * ID over the existing row, so an edit addresses the row by the ID it holds
 * today (``currentCurrencyId``) and may rename it.
 */
export async function saveCurrency(
  transport: ApiTransport,
  context: ProjectContext,
  draft: AdminCurrencyDraft,
  options: { currentCurrencyId?: string; expectedRevision?: number; idempotencyKey?: string } = {},
): Promise<ApiResult<AdminCurrency>> {
  const body = {
    currency_id: draft.currencyId,
    name: draft.name,
    symbol: draft.symbol,
    exchange_rate: draft.exchangeRate,
    is_base: draft.isBase,
    decimal_separator: draft.decimalSeparator,
    thousands_separator: draft.thousandsSeparator,
    decimal_places: draft.decimalPlaces,
    negative_format: draft.negativeFormat,
  };
  if (options.expectedRevision === undefined) {
    if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
    const result = await transport.post<Record<string, unknown>, unknown>(
      adminPath(context, "/currencies"),
      body,
      context,
      options.idempotencyKey,
    );
    if (!result.ok) return result;
    try {
      return { ok: true, data: parseCurrency(result.data) };
    } catch {
      return localError("INVALID_ADMIN_CURRENCY_LIST");
    }
  }
  if (!transport.patch || !options.currentCurrencyId) {
    return localError("TRANSPORT_UNAVAILABLE");
  }
  const result = await transport.patch<Record<string, unknown>, unknown>(
    adminPath(context, `/currencies/${encodeURIComponent(options.currentCurrencyId)}`),
    { ...body, expected_revision: options.expectedRevision },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseCurrency(result.data) };
  } catch {
    return localError("INVALID_ADMIN_CURRENCY_LIST");
  }
}

export type CurrencyDeletion = {
  deleted: boolean;
  currencyId: string;
  clearedViewCurrency: boolean;
};

export async function deleteCurrency(
  transport: ApiTransport,
  context: ProjectContext,
  currency: AdminCurrency,
): Promise<ApiResult<CurrencyDeletion>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    adminPath(context, `/currencies/${encodeURIComponent(currency.currencyId)}`),
    { expected_revision: currency.revision },
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.deleted !== true) {
    return localError("INVALID_ADMIN_CURRENCY_DELETE");
  }
  return {
    ok: true,
    data: {
      deleted: true,
      currencyId: requiredText(result.data.currency_id, "INVALID_ADMIN_CURRENCY_DELETE"),
      clearedViewCurrency: result.data.cleared_view_currency === true,
    },
  };
}

/** §6 p.52: the view currency is a preferences field, so it saves through them. */
export async function chooseViewCurrency(
  transport: ApiTransport,
  context: ProjectContext,
  preferences: AdminPreferences,
  currencyId: string,
): Promise<ApiResult<AdminPreferences>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    adminPath(context, "/preferences/view-currency"),
    { currency_id: currencyId, expected_revision: preferences.revision },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parsePreferences(result.data) };
  } catch {
    return localError("INVALID_ADMIN_PREFERENCES");
  }
}

export async function convertAmount(
  transport: ApiTransport,
  context: ProjectContext,
  amount: string,
): Promise<ApiResult<CurrencyConversion>> {
  const params = new URLSearchParams({ amount });
  const result = await transport.get<unknown>(
    `${adminPath(context, "/currencies/convert")}?${params.toString()}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseConversion(result.data) };
  } catch {
    return localError("INVALID_ADMIN_CONVERSION");
  }
}

export const UDF_API_VERSION = "p6-field-registry-api.v1";
export const UDF_REGISTRY_VERSION = "p6-field-registry.v1";

/** Help's User Defined Fields dialog groups definitions by subject area. */
export const UDF_SUBJECT_AREAS = [
  "Activity",
  "Project",
  "Resource",
  "Resource Assignment",
  "WBS",
] as const;

export type UdfSubjectArea = (typeof UDF_SUBJECT_AREAS)[number];

/** The scalar and value-list types the Help dictionary form offers. */
export const UDF_DATA_TYPES = [
  "string",
  "date",
  "datetime",
  "duration",
  "decimal",
  "percentage",
  "boolean",
  "enum",
  "integer",
  "double",
  "cost",
  "unit",
] as const;

export type UdfDataType = (typeof UDF_DATA_TYPES)[number];

export type UserDefinedField = {
  udfId: string;
  subjectArea: string;
  displayName: string;
  dataType: UdfDataType;
  writable: boolean;
  nullable: boolean;
  unit: string | null;
  allowedValues: string[];
};

export type UdfDraft = UserDefinedField;

function udfPath(context: ProjectContext, subjectArea: string): string {
  const query = new URLSearchParams({ subject_area: subjectArea });
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/udfs/${encodeURIComponent(UDF_REGISTRY_VERSION)}?${query.toString()}`;
}

/** One definition row from either list (`{udfs:[...]}`) or save (`{...udf}`) shape. */
function parseUserDefinedField(value: unknown): UserDefinedField {
  if (!isRecord(value)) throw new Error("INVALID_UDF");
  const dataType = value.data_type;
  const allowedValues = value.allowed_values;
  if (
    typeof value.udf_id !== "string"
    || typeof value.subject_area !== "string"
    || typeof value.display_name !== "string"
    || typeof dataType !== "string"
    || !(UDF_DATA_TYPES as readonly string[]).includes(dataType)
    || typeof value.writable !== "boolean"
    || typeof value.nullable !== "boolean"
    || (value.unit !== null && typeof value.unit !== "string")
    || !Array.isArray(allowedValues)
    || !allowedValues.every((item) => typeof item === "string")
  ) {
    throw new Error("INVALID_UDF");
  }
  return {
    udfId: value.udf_id,
    subjectArea: value.subject_area,
    displayName: value.display_name,
    dataType: dataType as UdfDataType,
    writable: value.writable,
    nullable: value.nullable,
    unit: value.unit as string | null,
    allowedValues: [...allowedValues] as string[],
  };
}

export function parseUdfDefinitionList(value: unknown): UserDefinedField[] {
  if (!isRecord(value) || value.contract_version !== UDF_API_VERSION || !Array.isArray(value.udfs)) {
    throw new Error("INVALID_UDF_LIST");
  }
  return value.udfs.map(parseUserDefinedField);
}

export function parseUdfDefinition(value: unknown): UserDefinedField {
  if (!isRecord(value) || value.contract_version !== UDF_API_VERSION) {
    throw new Error("INVALID_UDF");
  }
  return parseUserDefinedField(value);
}

export async function loadUdfDefinitions(
  transport: ApiTransport,
  context: ProjectContext,
  subjectArea: string = "Activity",
): Promise<ApiResult<UserDefinedField[]>> {
  const result = await transport.get<unknown>(udfPath(context, subjectArea), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseUdfDefinitionList(result.data) };
  } catch {
    return localError("INVALID_UDF_LIST");
  }
}

export async function saveUdfDefinition(
  transport: ApiTransport,
  context: ProjectContext,
  input: UdfDraft,
): Promise<ApiResult<UserDefinedField>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    `/api/projects/${encodeURIComponent(context.project_id)}/p6/udfs/${encodeURIComponent(UDF_REGISTRY_VERSION)}`,
    {
      udf_id: input.udfId,
      subject_area: input.subjectArea,
      display_name: input.displayName,
      data_type: input.dataType,
      writable: input.writable,
      nullable: input.nullable,
      unit: input.unit,
      allowed_values: input.allowedValues,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseUdfDefinition(result.data) };
  } catch {
    return localError("INVALID_UDF");
  }
}

// ------------------------------------------------------------- consent notices
// G57535-02 ch.12 printed p.2 (Configuring Consent Notices) and printed p.3
// (Auditing Consent Notices) are the two procedures these calls implement, and
// ch.14 printed p.38 (Consent Notice tab - Admin Preferences dialog box) plus
// printed p.168 (Status of User Acceptance tab) name the controls on them.

/**
 * The Consent Type list of ch.14 printed p.38, in the order the dialog prints it.
 *
 * The guide names exactly five types and the action each one gates, so the tab
 * offers these and nothing else; an entry the server answers that is not one of
 * them is a contract break rather than a sixth row.
 */
export const CONSENT_TYPES = [
  "add_resources",
  "add_users",
  "download_data",
  "login_page",
  "visualizer_login",
] as const;

export type ConsentType = (typeof CONSENT_TYPES)[number];

/** ch.14 printed p.168: "Sets the acceptance status for all users to Not Responded". */
export const CONSENT_STATUS_NOT_RESPONDED = "not_responded";

export const CONSENT_STATUSES = ["accepted", "rejected", CONSENT_STATUS_NOT_RESPONDED] as const;

/**
 * The names of the Consent Type list, exactly as ch.14 printed p.38 prints them.
 * The server returns the same words; the map exists so the tab can label an
 * unconfigured type before any row was ever saved.
 */
export const CONSENT_TYPE_LABELS: Record<ConsentType, string> = {
  add_resources: "Add resources",
  add_users: "Add users",
  download_data: "Download data",
  login_page: "Login page",
  visualizer_login: "Visualizer login",
};

/** The three states the Status of User Acceptance tab reports (ch.14 printed p.168). */
export function consentStatusText(
  say: (en: string, fa: string) => string,
  status: string,
): string {
  switch (status) {
    case "accepted":
      return say("Accepted", "پذیرفته‌شده");
    case "rejected":
      return say("Rejected", "ردشده");
    default:
      return say("Not Responded", "پاسخ نداده");
  }
}

export type ConsentNoticeRow = {
  consentType: string;
  label: string;
  message: string;
  textHash: string;
  isEnabled: boolean;
  revision: number;
  updatedAt: string | null;
  updatedBy: string | null;
};

export type ConsentNoticeDraft = {
  consentType: string;
  message: string;
  isEnabled: boolean;
};

export type ConsentAcceptanceRow = {
  userId: string;
  personalName: string;
  status: string;
  respondedAt: string;
  email: string;
  officePhone: string;
};

export type ConsentAcceptanceView = {
  consentType: string;
  rows: ConsentAcceptanceRow[];
  counts: Record<string, number>;
  directoryAvailable: boolean;
};

/** The gate a gated action reads before it lets the user through (p.38). */
export type ConsentGate = {
  consentType: string;
  label: string;
  required: boolean;
  status: string;
  accepted: boolean;
  message: string;
  revision: number;
  textHash: string;
};

function consentTypeOf(value: unknown, code: string): string {
  if (typeof value !== "string" || !CONSENT_TYPES.includes(value as ConsentType)) {
    throw new Error(code);
  }
  return value;
}

export function parseConsentNotice(value: unknown): ConsentNoticeRow {
  // The contract version belongs to the envelope, which every caller checks; a row
  // is what ConsentNotice.as_dict() returns, and it carries none of its own.
  if (!isRecord(value)) {
    throw new Error("INVALID_ADMIN_CONSENT_LIST");
  }
  const message = typeof value.message === "string" ? value.message : null;
  if (
    message === null
    || typeof value.label !== "string"
    || typeof value.text_hash !== "string"
    || typeof value.is_enabled !== "boolean"
  ) {
    throw new Error("INVALID_ADMIN_CONSENT_LIST");
  }
  return {
    consentType: consentTypeOf(value.consent_type, "INVALID_ADMIN_CONSENT_LIST"),
    label: value.label,
    message,
    textHash: value.text_hash,
    isEnabled: value.is_enabled,
    revision: integer(value.revision, "INVALID_ADMIN_CONSENT_LIST"),
    updatedAt: typeof value.updated_at === "string" ? value.updated_at : null,
    updatedBy: typeof value.updated_by === "string" ? value.updated_by : null,
  };
}

/**
 * Read the Consent Type list.
 *
 * The dialog shows all five types whether or not anybody configured them, so a
 * reply that omits one is rejected here instead of quietly shrinking the list.
 */
export function parseConsentNoticeList(value: unknown): ConsentNoticeRow[] {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION || !Array.isArray(value.notices)) {
    throw new Error("INVALID_ADMIN_CONSENT_LIST");
  }
  const rows = value.notices.map(parseConsentNotice);
  if (new Set(rows.map((row) => row.consentType)).size !== rows.length) {
    throw new Error("INVALID_ADMIN_CONSENT_LIST");
  }
  const missing = CONSENT_TYPES.filter(
    (type) => !rows.some((row) => row.consentType === type),
  );
  if (missing.length) throw new Error("INVALID_ADMIN_CONSENT_LIST");
  return CONSENT_TYPES.map(
    (type) => rows.find((row) => row.consentType === type) as ConsentNoticeRow,
  );
}

function parseConsentAcceptanceRow(value: unknown): ConsentAcceptanceRow {
  if (!isRecord(value)) throw new Error("INVALID_ADMIN_CONSENT_STATUS_LIST");
  const optional = (key: string): string =>
    typeof value[key] === "string" ? (value[key] as string) : "";
  const status = optional("status");
  if (!CONSENT_STATUSES.includes(status as (typeof CONSENT_STATUSES)[number])) {
    // An unknown state would be counted under no column of the tab, so the row is
    // refused rather than shown with a status the guide does not print.
    throw new Error("INVALID_ADMIN_CONSENT_STATUS_LIST");
  }
  return {
    userId: optional("user_id"),
    personalName: optional("personal_name"),
    status,
    respondedAt: optional("responded_at"),
    email: optional("email"),
    officePhone: optional("office_phone"),
  };
}

export function parseConsentAcceptanceView(value: unknown): ConsentAcceptanceView {
  if (
    !isRecord(value)
    || value.contract_version !== ADMIN_API_VERSION
    || !Array.isArray(value.rows)
  ) {
    throw new Error("INVALID_ADMIN_CONSENT_STATUS_LIST");
  }
  const rows = value.rows.map(parseConsentAcceptanceRow);
  const counts = isRecord(value.counts) ? value.counts : {};
  return {
    consentType: consentTypeOf(value.consent_type, "INVALID_ADMIN_CONSENT_STATUS_LIST"),
    rows,
    counts: Object.fromEntries(
      CONSENT_STATUSES.map((status) => [
        status,
        typeof counts[status] === "number" ? counts[status] : 0,
      ]),
    ),
    directoryAvailable: value.directory_available === true,
  };
}

export function parseConsentGate(value: unknown): ConsentGate {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_ADMIN_CONSENT_STATUS");
  }
  const status = typeof value.status === "string" ? value.status : "";
  if (
    !CONSENT_STATUSES.includes(status as (typeof CONSENT_STATUSES)[number])
    || typeof value.required !== "boolean"
    || typeof value.accepted !== "boolean"
    || typeof value.message !== "string"
  ) {
    throw new Error("INVALID_ADMIN_CONSENT_STATUS");
  }
  return {
    consentType: consentTypeOf(value.consent_type, "INVALID_ADMIN_CONSENT_STATUS"),
    label: typeof value.label === "string" ? value.label : "",
    required: value.required,
    status,
    accepted: value.accepted,
    message: value.message,
    revision: integer(value.revision, "INVALID_ADMIN_CONSENT_STATUS"),
    textHash: typeof value.text_hash === "string" ? value.text_hash : "",
  };
}

export async function loadConsentNotices(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<ConsentNoticeRow[]>> {
  const result = await transport.get<unknown>(
    adminPath(context, "/consent/notices"),
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseConsentNoticeList(result.data) };
  } catch {
    return localError("INVALID_ADMIN_CONSENT_LIST");
  }
}

/**
 * Write the Consent Message area and the Enable Consent Notice box of one type.
 *
 * ch.12 printed p.2 steps 4a and 4b are one save: both controls belong to the
 * type selected at step 4, and the dialog applies them together.
 */
export async function saveConsentNotice(
  transport: ApiTransport,
  context: ProjectContext,
  draft: ConsentNoticeDraft,
  options: { expectedRevision: number },
): Promise<ApiResult<ConsentNoticeRow>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    adminPath(context, `/consent/${encodeURIComponent(draft.consentType)}`),
    {
      message: draft.message,
      is_enabled: draft.isEnabled,
      expected_revision: options.expectedRevision,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseConsentNotice(result.data) };
  } catch {
    return localError("INVALID_ADMIN_CONSENT_LIST");
  }
}

export async function loadConsentAcceptance(
  transport: ApiTransport,
  context: ProjectContext,
  consentType: string,
): Promise<ApiResult<ConsentAcceptanceView>> {
  const result = await transport.get<unknown>(
    `${adminPath(context, "/consent/acceptance")}?consent_type=${encodeURIComponent(consentType)}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseConsentAcceptanceView(result.data) };
  } catch {
    return localError("INVALID_ADMIN_CONSENT_STATUS_LIST");
  }
}

/** Forget All User Acceptance: one consent notice type, all of its users (p.168). */
export async function forgetAllConsentAcceptance(
  transport: ApiTransport,
  context: ProjectContext,
  consentType: string,
  idempotencyKey?: string,
): Promise<ApiResult<{ consentType: string; resetUsers: number }>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    adminPath(context, "/consent/forget-all"),
    { consent_type: consentType },
    context,
    idempotencyKey,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.contract_version !== ADMIN_API_VERSION) {
    return localError("INVALID_ADMIN_CONSENT_STATUS");
  }
  return {
    ok: true,
    data: {
      consentType: String(result.data.consent_type ?? consentType),
      resetUsers:
        typeof result.data.reset_users === "number" ? result.data.reset_users : 0,
    },
  };
}

export type ConsentEmailReceipt = {
  consentType: string;
  recipients: number;
  rejected: number;
  notResponded: number;
  delivered: boolean;
  transport: string;
};

/**
 * Email on the Status of User Acceptance tab (ch.12 printed p.3).
 *
 * The server answers with the audience it recorded - the users this tab was
 * showing as Rejected or Not Responded - and with delivered false, because
 * there is no mail transport in this product. The client repeats that; nothing
 * here claims a send.
 */
export async function emailConsentNoticeAudience(
  transport: ApiTransport,
  context: ProjectContext,
  consentType: string,
  idempotencyKey?: string,
): Promise<ApiResult<ConsentEmailReceipt>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    adminPath(context, "/consent/email"),
    { consent_type: consentType },
    context,
    idempotencyKey,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.contract_version !== ADMIN_API_VERSION) {
    return localError("INVALID_ADMIN_CONSENT_EMAIL");
  }
  return {
    ok: true,
    data: {
      consentType: String(result.data.consent_type ?? consentType),
      recipients:
        typeof result.data.recipients === "number" ? result.data.recipients : 0,
      rejected: typeof result.data.rejected === "number" ? result.data.rejected : 0,
      notResponded:
        typeof result.data.not_responded === "number" ? result.data.not_responded : 0,
      delivered: result.data.delivered === true,
      transport: String(result.data.transport ?? ""),
    },
  };
}

export async function loadConsentStatus(
  transport: ApiTransport,
  context: ProjectContext,
  consentType: string,
): Promise<ApiResult<ConsentGate>> {
  const result = await transport.get<unknown>(
    `${adminPath(context, "/consent/status")}?consent_type=${encodeURIComponent(consentType)}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseConsentGate(result.data) };
  } catch {
    return localError("INVALID_ADMIN_CONSENT_STATUS");
  }
}

/** The user's own answer to the notice that was just shown to them (p.38). */
export async function recordConsentAnswer(
  transport: ApiTransport,
  context: ProjectContext,
  consentType: string,
  decision: "accepted" | "rejected",
  idempotencyKey?: string,
): Promise<ApiResult<{ decision: string; acceptedTextHash: string; respondedAt: string }>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    adminPath(context, "/consent/answer"),
    { consent_type: consentType, decision },
    context,
    idempotencyKey,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.contract_version !== ADMIN_API_VERSION) {
    return localError("INVALID_ADMIN_CONSENT_STATUS");
  }
  const answer: Record<string, unknown> = result.data;
  const text = (key: string): string =>
    typeof answer[key] === "string" ? (answer[key] as string) : "";
  return {
    ok: true,
    data: {
      decision: text("decision"),
      acceptedTextHash: text("accepted_text_hash"),
      respondedAt: text("responded_at"),
    },
  };
}

/**
 * Forget User Acceptance on the Personal Information tab (ch.14 printed p.112).
 *
 * The button withdraws "your previous agreements to consent notices" in the plural,
 * so calling it without a type withdraws every type the user answered.
 */
export async function forgetConsentAnswer(
  transport: ApiTransport,
  context: ProjectContext,
  consentType?: string,
): Promise<ApiResult<{ withdrawn: boolean; consentTypes: string[]; scope: string }>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    adminPath(context, "/consent/forget"),
    consentType ? { consent_type: consentType } : {},
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.contract_version !== ADMIN_API_VERSION) {
    return localError("INVALID_ADMIN_CONSENT_STATUS");
  }
  const types = Array.isArray(result.data.consent_types)
    ? result.data.consent_types.filter((item): item is string => typeof item === "string")
    : [];
  return {
    ok: true,
    data: {
      withdrawn: result.data.withdrawn === true,
      consentTypes: types,
      scope: typeof result.data.scope === "string" ? result.data.scope : "",
    },
  };
}

/**
 * What the consent windows say when the server refuses. Each message repeats the
 * printed rule so the operator can find it in the help.
 */
export function consentFailure(say: (en: string, fa: string) => string, code: string): string {
  switch (code) {
    case "ADMIN_CONSENT_MESSAGE_REQUIRED":
      return say(
        "Enable Consent Notice needs a Consent Message: the notice has to say what the user is agreeing to (p. 2).",
        "برای فعال‌سازی اعلام رضایت باید متن آن نوشته شده باشد؛ پیام باید بگوید کاربر با چه چیزی موافقت می‌کند (ص ۲).",
      );
    case "ADMIN_CONSENT_NOTICE_DISABLED":
      return say(
        "Users will not see the consent notices of a type that is not enabled, so there is no answer to record for it (p. 38).",
        "کاربران پیام رضایت نوعی که فعال نشده را نمی‌بینند، پس پاسخی برای ثبت آن وجود ندارد (ص ۳۸).",
      );
    case "INVALID_ADMIN_CONSENT_TYPE":
      return say(
        "Consent Notice offers Add resources, Add users, Download data, Login page and Visualizer login (p. 38).",
        "تب اعلام رضایت تنها این پنج نوع را دارد: افزودن منابع، افزودن کاربران، بارگیری داده، صفحهٔ ورود، و ورود Visualizer (ص ۳۸).",
      );
    case "INVALID_ADMIN_CONSENT_DECISION":
      return say(
        "A consent notice is answered by accepting or rejecting it (p. 38).",
        "به پیام رضایت با پذیرش یا رد پاسخ داده می‌شود (ص ۳۸).",
      );
    case "INVALID_ADMIN_REVISION":
      return say(
        "The notice was changed in another window; refresh before saving it again.",
        "این پیام در پنجرهٔ دیگری تغییر کرده است؛ پیش از ذخیرهٔ دوباره آن را به‌روزرسانی کنید.",
      );
    case "ADMIN_PERMISSION_DENIED":
      return say(
        "Configuring a consent notice and forgetting user acceptance are administrator actions (pp. 2-3).",
        "تنظیم پیام رضایت و «فراموش کردن پذیرش همهٔ کاربران» کار مدیر پروژه است (ص ۲–۳).",
      );
    default:
      return `(${code})`;
  }
}

/**
 * Says what the server's refusal of a site list means, in the printed page's terms.
 *
 * The refusal itself is always the server's: ch. 12 printed p. 4 states the rules a typed
 * template is judged against, and the tab quotes that page instead of re-deciding the
 * match in the browser.
 */
export function siteFailure(say: (en: string, fa: string) => string, code: string): string {
  switch (code) {
    case "INVALID_ADMIN_SITE_TEMPLATE":
      return say(
        "One template was refused: a site must begin with https://, http://, ftps://, ftp://, mailto: or telnet:, and a path cannot hold a space — use %20 for one (p. 4). No row of the list was changed.",
        "یک قالب رد شد: وب‌گاه باید با https://، http://، ftps://، ftp://، mailto: یا telnet: آغاز شود و مسیر نمی‌تواند فاصله داشته باشد؛ به‌جای آن %20 (ص ۴). هیچ ردیفی از فهرست تغییر نکرد.",
      );
    case "ADMIN_REQUEST_INVALID":
      return say(
        "The request named no site list, so the stored list was kept (p. 4).",
        "درخواست فهرست وب‌گاه را مشخص نکرده بود، پس فهرست ذخیره‌شده دست‌نخورده ماند (ص ۴).",
      );
    case "ADMIN_PREFERENCES_REVISION_CONFLICT":
      return say(
        "The preferences changed after this list was read; the tab now shows the stored rows, so re-apply the change and save again (p. 4).",
        "ترجیحات پس از خواندن این فهرست تغییر کرده است؛ اکنون ردیف‌های ذخیره‌شده نشان داده می‌شود، پس تغییر را دوباره اعمال و ذخیره کنید (ص ۴).",
      );
    case "ADMIN_PERMISSION_DENIED":
      return say(
        "Writing the Exception Site List costs the same Edit Admin Preferences privilege as the rest of the dialog (p. 4).",
        "نوشتن فهرست استثنای وب‌گاه همان دسترسی ویرایش ترجیحات مدیریتی را می‌خواهد که بقیهٔ این پنجره (ص ۴).",
      );
    case "INVALID_ADMIN_SITE_LIST":
      return say(
        "The site list did not arrive in the form the tab reads; refresh to try again.",
        "فهرست وب‌گاه در شکل قابل خواندن نرسید؛ برای تلاش دوباره به‌روزرسانی کنید.",
      );
    case "TRANSPORT_UNAVAILABLE":
      return say(
        "This runtime cannot write the site list.",
        "این محیط اجرا توانایی نوشتن فهرست وب‌گاه را ندارد.",
      );
    default:
      return `(${code})`;
  }
}

export async function loadFinancialPeriods(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<FinancialPeriod[]>> {
  const result = await transport.get<unknown>(periodPath(context), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseFinancialPeriodList(result.data) };
  } catch {
    return localError("INVALID_FINANCIAL_PERIOD_LIST");
  }
}

export function parseCentralAuditList(value: unknown): CentralAuditEvent[] {
  if (!isRecord(value) || value.contract_version !== CENTRAL_AUDIT_API_VERSION) {
    throw new Error("INVALID_CENTRAL_AUDIT");
  }
  if (!Array.isArray(value.events)) throw new Error("INVALID_CENTRAL_AUDIT");
  return value.events.map((event) => {
    if (!isRecord(event)) throw new Error("INVALID_CENTRAL_AUDIT");
    const detail = isRecord(event.detail) ? { ...event.detail } : {};
    return {
      auditId: integer(event.audit_id, "INVALID_CENTRAL_AUDIT"),
      projectId: typeof event.project_id === "string" ? event.project_id : null,
      actorUserId: requiredText(event.actor_user_id, "INVALID_CENTRAL_AUDIT"),
      action: requiredText(event.action, "INVALID_CENTRAL_AUDIT"),
      entityKind: requiredText(event.entity_kind, "INVALID_CENTRAL_AUDIT"),
      entityId: typeof event.entity_id === "string" ? event.entity_id : null,
      occurredAt:
        typeof event.occurred_at === "string" ? event.occurred_at : "",
      detail,
    };
  });
}

export async function loadProjectAudit(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<CentralAuditEvent[]>> {
  const result = await transport.get<unknown>(auditPath(context), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseCentralAuditList(result.data) };
  } catch {
    return localError("INVALID_CENTRAL_AUDIT");
  }
}

export async function createFinancialPeriod(
  transport: ApiTransport,
  context: ProjectContext,
  input: FinancialPeriodDraft,
): Promise<ApiResult<FinancialPeriod>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    periodPath(context),
    {
      period_id: input.periodId,
      name: input.name,
      start_date: input.startDate,
      end_date: input.endDate,
      status: input.status,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    const parsed = parseFinancialPeriodList({ contract_version: PERIOD_API_VERSION, financial_periods: [result.data] });
    return { ok: true, data: parsed[0] };
  } catch {
    return localError("INVALID_FINANCIAL_PERIOD");
  }
}

// Help G57535-02 printed p.24 gives the Financial Periods window a Delete command
// and one refusal: a period that still holds past period actual data stays. The
// server owns that check, so the window asks for the delete and repeats the rule
// when the answer is no.
export type FinancialPeriodDeletion = {
  deleted: boolean;
  periodId: string;
};

/**
 * The same command on a selection: "If you attempt to delete multiple financial
 * periods at the same time, none of the financial periods will be deleted if any
 * period contains past period actual data" (p. 24). The server names the periods it
 * removed, so the window reports a delete it can prove and nothing else.
 */
export type FinancialPeriodDeletionBatch = {
  deleted: boolean;
  periodIds: string[];
};

export async function deleteFinancialPeriods(
  transport: ApiTransport,
  context: ProjectContext,
  periodIds: readonly string[],
): Promise<ApiResult<FinancialPeriodDeletionBatch>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  if (!periodIds.length) return localError("FINANCIAL_PERIOD_DELETE_SELECTION_EMPTY");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    periodPath(context),
    { period_ids: [...periodIds] },
    context,
  );
  if (!result.ok) return result;
  const payload = result.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== PERIOD_API_VERSION ||
    payload.kind !== "p6_financial_period_delete_batch" ||
    payload.deleted !== true ||
    !Array.isArray(payload.period_ids)
  ) {
    return localError("INVALID_FINANCIAL_PERIOD_DELETE_BATCH");
  }
  const deleted: string[] = [];
  for (const item of payload.period_ids) {
    if (typeof item !== "string" || !item) {
      return localError("INVALID_FINANCIAL_PERIOD_DELETE_BATCH");
    }
    deleted.push(item);
  }
  // An answer that drops, adds or reorders a period is not the delete that was asked
  // for; the window fails closed instead of reporting a register it cannot trust.
  const same =
    deleted.length === periodIds.length && deleted.every((id, index) => id === periodIds[index]);
  if (!same || new Set(deleted).size !== deleted.length) {
    return localError("INVALID_FINANCIAL_PERIOD_DELETE_BATCH");
  }
  return { ok: true, data: { deleted: true, periodIds: deleted } };
}

export async function deleteFinancialPeriod(
  transport: ApiTransport,
  context: ProjectContext,
  periodId: string,
): Promise<ApiResult<FinancialPeriodDeletion>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    `${periodPath(context)}/${encodeURIComponent(periodId)}`,
    {},
    context,
  );
  if (!result.ok) return result;
  if (
    !isRecord(result.data) ||
    result.data.contract_version !== PERIOD_API_VERSION ||
    result.data.kind !== "p6_financial_period_delete" ||
    result.data.deleted !== true
  ) {
    return localError("INVALID_FINANCIAL_PERIOD_DELETE");
  }
  return {
    ok: true,
    data: {
      deleted: true,
      periodId: requiredText(result.data.period_id, "INVALID_FINANCIAL_PERIOD_DELETE"),
    },
  };
}

/**
 * Admin, Financial Period Calendars (Help G57535-02 printed p.21). The register is the
 * organization's, not the project's: Add, type a Financial Period Calendar Name, and
 * "mar the Default option" for "the default financial period calendar to be assigned to
 * new projects and projects imported without a financial period calendar". Chapter 14's
 * Assign Financial Period Calendars dialog box is the link between one of those rows and
 * a project, so this window reads the register and the calendar in force for the project
 * it is open on.
 */
export const PERIOD_CALENDAR_API_VERSION = "p6-financial-period-calendar-api.v1";

export type FinancialPeriodCalendar = {
  calendarId: string;
  name: string;
  isDefault: boolean;
};

export type FinancialPeriodCalendarRegister = {
  calendars: FinancialPeriodCalendar[];
  defaultCalendarId: string | null;
  /** The calendar this project's periods are cut along: assigned, else default. */
  inForceCalendarId: string | null;
  assigned: boolean;
};

export type FinancialPeriodCalendarAssignment = {
  assigned: boolean;
  calendarId: string | null;
};

function calendarRegisterPath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/financial-period-calendars`;
}

function calendarInForcePath(context: ProjectContext): string {
  return `/api/projects/${encodeURIComponent(context.project_id)}/p6/financial-period-calendar`;
}

function parseCalendarRow(value: unknown, code: string): FinancialPeriodCalendar {
  if (
    !isRecord(value) ||
    value.contract_version !== PERIOD_CALENDAR_API_VERSION ||
    value.kind !== "p6_financial_period_calendar"
  ) {
    throw new Error(code);
  }
  const row = value.financial_period_calendar;
  if (!isRecord(row) || typeof row.is_default !== "boolean") throw new Error(code);
  return {
    calendarId: requiredText(row.calendar_id, code),
    name: requiredText(row.name, code),
    isDefault: row.is_default,
  };
}

export function parseFinancialPeriodCalendar(value: unknown): FinancialPeriodCalendar {
  return parseCalendarRow(value, "INVALID_FINANCIAL_PERIOD_CALENDAR");
}

function parseAssignmentAnswer(
  value: unknown,
  code: string,
): ApiResult<FinancialPeriodCalendarAssignment> {
  if (
    !isRecord(value) ||
    value.contract_version !== PERIOD_CALENDAR_API_VERSION ||
    value.kind !== "p6_financial_period_calendar_assignment" ||
    typeof value.assigned !== "boolean"
  ) {
    return localError(code);
  }
  const calendarId = value.calendar_id;
  if (calendarId !== null && typeof calendarId !== "string") return localError(code);
  // An answer that says a project is assigned without naming the calendar is not one
  // the window can show, so it fails closed like every other read here.
  if (value.assigned && typeof calendarId !== "string") return localError(code);
  return { ok: true, data: { assigned: value.assigned, calendarId: calendarId ?? null } };
}

export async function loadFinancialPeriodCalendars(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<FinancialPeriodCalendarRegister>> {
  const code = "INVALID_FINANCIAL_PERIOD_CALENDAR_LIST";
  const listed = await transport.get<unknown>(calendarRegisterPath(context), context);
  if (!listed.ok) return listed;
  const payload = listed.data;
  if (
    !isRecord(payload) ||
    payload.contract_version !== PERIOD_CALENDAR_API_VERSION ||
    payload.kind !== "p6_financial_period_calendar_list" ||
    !Array.isArray(payload.financial_period_calendars)
  ) {
    return localError(code);
  }
  let calendars: FinancialPeriodCalendar[];
  try {
    calendars = payload.financial_period_calendars.map((entry) => parseCalendarRow(entry, code));
  } catch {
    return localError(code);
  }
  if (new Set(calendars.map((item) => item.calendarId)).size !== calendars.length) {
    return localError(code);
  }
  const flagged = calendars
    .filter((item) => item.isDefault)
    .map((item) => item.calendarId);
  // p.21 step 4 names one default, so two of them mean the register the server reads is
  // not the one the window would show; the answer is refused rather than guessed at.
  if (flagged.length > 1) return localError(code);
  const stated = payload.default_calendar_id;
  if (stated !== null && typeof stated !== "string") return localError(code);
  if ((flagged[0] ?? null) !== stated) return localError(code);

  const inForce = await transport.get<unknown>(calendarInForcePath(context), context);
  if (!inForce.ok) return inForce;
  const forced = inForce.data;
  const effectiveCode = "INVALID_FINANCIAL_PERIOD_CALENDAR_EFFECTIVE";
  if (
    !isRecord(forced) ||
    forced.contract_version !== PERIOD_CALENDAR_API_VERSION ||
    forced.kind !== "p6_financial_period_calendar_effective" ||
    typeof forced.assigned !== "boolean"
  ) {
    return localError(effectiveCode);
  }
  const effective = forced.calendar_id;
  if (effective !== null && typeof effective !== "string") return localError(effectiveCode);
  return {
    ok: true,
    data: {
      calendars,
      defaultCalendarId: flagged[0] ?? null,
      inForceCalendarId: effective,
      assigned: forced.assigned,
    },
  };
}

export async function saveFinancialPeriodCalendar(
  transport: ApiTransport,
  context: ProjectContext,
  input: { calendarId: string; name: string; isDefault: boolean; stored: boolean },
): Promise<ApiResult<FinancialPeriodCalendar>> {
  const calendarId = input.calendarId.trim();
  const body = { calendar_id: calendarId, name: input.name, is_default: input.isDefault };
  // p.21 step 2 adds a row; p.22 step 2 modifies the selected one, which the route
  // addresses by its ID.
  const result = input.stored
    ? await transport.put?.<unknown, unknown>(
        `${calendarRegisterPath(context)}/${encodeURIComponent(calendarId)}`,
        body,
        context,
      )
    : await transport.post<unknown, unknown>(calendarRegisterPath(context), body, context);
  if (!result) return localError("TRANSPORT_UNAVAILABLE");
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseFinancialPeriodCalendar(result.data) };
  } catch {
    return localError("INVALID_FINANCIAL_PERIOD_CALENDAR");
  }
}

export async function deleteFinancialPeriodCalendar(
  transport: ApiTransport,
  context: ProjectContext,
  calendarId: string,
): Promise<ApiResult<{ deleted: boolean; calendarId: string }>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    `${calendarRegisterPath(context)}/${encodeURIComponent(calendarId)}`,
    {},
    context,
  );
  if (!result.ok) return result;
  const code = "INVALID_FINANCIAL_PERIOD_CALENDAR_DELETE";
  if (
    !isRecord(result.data) ||
    result.data.contract_version !== PERIOD_CALENDAR_API_VERSION ||
    result.data.kind !== "p6_financial_period_calendar_delete" ||
    result.data.deleted !== true
  ) {
    return localError(code);
  }
  try {
    return { ok: true, data: { deleted: true, calendarId: requiredText(result.data.calendar_id, code) } };
  } catch {
    return localError(code);
  }
}

/** Ch.14, Assign Financial Period Calendars: selecting a row and clicking OK. */
export async function assignFinancialPeriodCalendar(
  transport: ApiTransport,
  context: ProjectContext,
  calendarId: string,
): Promise<ApiResult<FinancialPeriodCalendarAssignment>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<unknown, unknown>(
    calendarInForcePath(context),
    { calendar_id: calendarId },
    context,
  );
  if (!result.ok) return result;
  return parseAssignmentAnswer(result.data, "INVALID_FINANCIAL_PERIOD_CALENDAR_ASSIGN");
}

/**
 * The same dialog without a selection: the project falls back to the default calendar,
 * which p.21 step 4 defines as the one "assigned to new projects and projects imported
 * without a financial period calendar".
 */
export async function unassignFinancialPeriodCalendar(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<FinancialPeriodCalendarAssignment>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    calendarInForcePath(context),
    {},
    context,
  );
  if (!result.ok) return result;
  return parseAssignmentAnswer(result.data, "INVALID_FINANCIAL_PERIOD_CALENDAR_UNASSIGN");
}

/**
 * "Last Period End Date: Displays the latest period end date contained in the
 * calendar. This field is read-only" (the Financial Periods dialog reference,
 * Ch.14). The register the server returned is that calendar, so the display is
 * read out of it instead of kept as a second copy the window could drift from.
 */
export function lastPeriodEndDate(periods: readonly FinancialPeriod[]): string | null {
  let latest: string | null = null;
  for (const period of periods) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(period.endDate)) continue;
    if (latest === null || period.endDate > latest) latest = period.endDate;
  }
  return latest;
}

function addIsoDays(iso: string, days: number): string | null {
  const start = Date.parse(`${iso}T00:00:00Z`);
  if (Number.isNaN(start)) return null;
  return new Date(start + days * 86_400_000).toISOString().slice(0, 10);
}

/**
 * The defaults the dialog's Add button opens the timescale form with: "the default
 * start date is the day after the previous period's end date; the default end date
 * is seven days later", and "When you create a new financial period, the name
 * defaults to the start date for the period" — YYYY-MM-DD (printed p. 22). Seven
 * days later is read as a seven-day period, the shortest one the same dialog's
 * batch rule allows (p. 23), so the end is the start plus six days inclusive. An
 * empty calendar has no previous period, so the dates stay the planner's choice.
 */
export function nextPeriodDraft(periods: readonly FinancialPeriod[]): FinancialPeriodDraft {
  const lastEnd = lastPeriodEndDate(periods);
  const startDate = lastEnd === null ? "" : addIsoDays(lastEnd, 1) ?? "";
  const endDate = startDate === "" ? "" : addIsoDays(startDate, 6) ?? "";
  return {
    periodId: startDate,
    name: startDate,
    startDate,
    endDate,
    status: "OPEN",
  };
}

export type FinancialPeriodBatchResult = {
  created: number;
  periods: FinancialPeriod[];
};

/**
 * The p.23 fields the window can honestly check before it asks the server: the
 * batch needs both dates, at least a week of room, a positive count for the
 * weeks/months option, and a Period Ends On choice only where the dialog offers
 * one ("If you selected Every n Months, this field is disabled").
 */
export function periodBatchProblem(
  say: (en: string, fa: string) => string,
  draft: FinancialPeriodBatchDraft,
): string | null {
  const iso = /^\d{4}-\d{2}-\d{2}$/;
  if (!iso.test(draft.startDate) || !iso.test(draft.endDate)) {
    return say(
      "Enter both the Batch Start Date and the Batch End Date (p. 23).",
      "هم تاریخ شروع و هم تاریخ پایان دسته را وارد کنید (ص ۲۳).",
    );
  }
  if (draft.endDate < draft.startDate) {
    return say(
      "The Batch End Date cannot precede the Batch Start Date.",
      "تاریخ پایان دسته نمی‌تواند پیش از تاریخ شروع آن باشد.",
    );
  }
  const days =
    (Date.parse(`${draft.endDate}T00:00:00Z`) - Date.parse(`${draft.startDate}T00:00:00Z`)) /
      86_400_000 +
    1;
  if (days < 7) {
    return say(
      "Financial periods created in a batch must be at least one week in duration (p. 23).",
      "دوره‌های مالی ساخته‌شده به‌صورت دسته‌ای باید دست‌کم یک هفته باشند (ص ۲۳).",
    );
  }
  const interval = Number.parseInt(draft.interval, 10);
  if (!Number.isInteger(interval) || interval < 1 || String(interval) !== draft.interval.trim()) {
    return say(
      "Enter how many weeks or months each financial period in the batch covers.",
      "بشکنید هر دورهٔ مالی چند هفته یا چند ماه باشد.",
    );
  }
  if (draft.unit === "YEAR" && interval !== 1) {
    return say(
      "Every Year makes each financial period in the batch one year long (p. 23).",
      "گزینهٔ «هر سال» هر دوره را یک ساله می‌کند (ص ۲۳).",
    );
  }
  if (draft.unit === "MONTH") {
    if (draft.endsOn) {
      return say(
        "Each monthly financial period ends on the last day of the month, so Period Ends On stays empty.",
        "هر دورهٔ ماهانه در روز آخر ماه تمام می‌شود، پس «پایان دوره در» خالی می‌ماند.",
      );
    }
    return null;
  }
  const allowed: readonly string[] =
    draft.unit === "WEEK" ? PERIOD_BATCH_WEEKDAYS : PERIOD_BATCH_MONTHS;
  if (!allowed.includes(draft.endsOn)) {
    return draft.unit === "WEEK"
      ? say(
          "Choose the weekday you want each financial period to end on (p. 23).",
          "روز هفتهٔ پایان هر دورهٔ مالی را انتخاب کنید (ص ۲۳).",
        )
      : say(
          "Choose the month you want the financial period batch to end on (p. 23).",
          "ماه پایان دستهٔ دوره‌های مالی را انتخاب کنید (ص ۲۳).",
        );
  }
  return null;
}

export async function createFinancialPeriodBatch(
  transport: ApiTransport,
  context: ProjectContext,
  input: FinancialPeriodBatchDraft,
): Promise<ApiResult<FinancialPeriodBatchResult>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    `${periodPath(context)}/batch`,
    {
      start_date: input.startDate,
      end_date: input.endDate,
      unit: input.unit,
      interval: Number.parseInt(input.interval, 10),
      period_ends_on: input.unit === "MONTH" ? null : input.endsOn || null,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    if (
      !isRecord(result.data) ||
      result.data.kind !== "p6_financial_period_batch" ||
      typeof result.data.created !== "number"
    ) {
      throw new Error("INVALID_FINANCIAL_PERIOD_BATCH");
    }
    const periods = parseFinancialPeriodList(result.data);
    if (periods.length !== result.data.created || periods.length === 0) {
      throw new Error("INVALID_FINANCIAL_PERIOD_BATCH");
    }
    return { ok: true, data: { created: result.data.created, periods } };
  } catch {
    return localError("INVALID_FINANCIAL_PERIOD_BATCH");
  }
}

/**
 * What the window says when the server refuses a period write. Each message
 * repeats the printed rule so the operator can find it in the help.
 */
export function periodFailure(say: (en: string, fa: string) => string, code: string): string {
  switch (code) {
    case "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS":
      return say(
        "A financial period that contains past period actual data cannot be deleted (p. 24). When several periods are selected, none of them are deleted.",
        "دورهٔ مالی که دادهٔ واقعی دوره‌های گذشته دارد قابل حذف نیست (ص ۲۴). وقتی چند دوره انتخاب شده باشد، هیچ‌کدام حذف نمی‌شوند.",
      );
    case "FINANCIAL_PERIOD_DELETE_SELECTION_EMPTY":
      return say(
        "Select the financial periods you want to delete (p. 24).",
        "دوره‌های مالی مورد نظر برای حذف را انتخاب کنید (ص ۲۴).",
      );
    case "INVALID_FINANCIAL_PERIOD_DELETE_BATCH":
      return say(
        "The answer did not name every selected period, so nothing is reported as deleted until the register is read back (p. 24).",
        "پاسخ همهٔ دوره‌های انتخابی را نام نبرده است، پس تا بازخوانی ثبت، چیزی حذف‌شده گزارش نمی‌شود (ص ۲۴).",
      );
    case "P6_FINANCIAL_PERIOD_NOT_FOUND":
      return say(
        "No period with that ID is stored in this project revision.",
        "دوره‌ای با این شناسه در این نسخهٔ پروژه ذخیره نشده است.",
      );
    case "REVISION_CONFLICT":
      return say(
        "The period belongs to another project revision; refresh the window.",
        "دوره به نسخهٔ دیگری از پروژه تعلق دارد؛ پنجره را به‌روزرسانی کنید.",
      );
    case "P6_FINANCIAL_PERIOD_REQUEST_INVALID":
      return say(
        "Period dates cannot overlap an existing period, and the start and end dates cannot change after the period is created (pp. 22-23).",
        "تاریخ دوره‌ها نمی‌تواند با دورهٔ موجود هم‌پوشانی داشته باشد و پس از ساخت دوره، تاریخ شروع و پایان تغییر نمی‌کند (ص ۲۲–۲۳).",
      );
    case "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID":
      return say(
        "A batch needs both dates, periods at least one week long, and a Period Ends On choice the selected duration allows (p. 23).",
        "دسته‌سازی به هر دو تاریخ، دوره‌های دست‌کم یک‌هفته‌ای و انتخاب «پایان دوره در» متناسب با طول دوره نیاز دارد (ص ۲۳).",
      );
    case "OVERLAPPING_FINANCIAL_PERIOD":
      return say(
        "The start and end dates of a financial period cannot overlap existing financial period dates, so none of the batch was created (pp. 22-23).",
        "تاریخ شروع و پایان دوره‌ها نمی‌تواند با دوره‌های موجود هم‌پوشانی داشته باشد؛ به همین دلیل هیچ بخشی از دسته ساخته نشد (ص ۲۲–۲۳).",
      );
    case "AUTHORIZATION_PERMISSION_DENIED":
      return say(
        "Deleting a financial period needs the project write privilege.",
        "حذف دورهٔ مالی به دسترسی نوشتن روی پروژه نیاز دارد.",
      );
    default:
      return `(${code})`;
  }
}

/** Why a financial period calendar command was refused, in the guide's own terms. */
export function calendarFailure(
  say: (en: string, fa: string) => string,
  code: string,
): string {
  switch (code) {
    case "AUTHORIZATION_PERMISSION_DENIED":
      return say(
        "You must have the Add/Edit/Delete Financial Period Calendars global privilege to add or edit data in the Financial Periods dialog box (p. 24).",
        "برای افزودن یا ویرایش داده در پنجرهٔ دوره‌های مالی به دسترسی سراسری «افزودن/ویرایش/حذف تقویم‌های دورهٔ مالی» نیاز دارید (ص ۲۴).",
      );
    case "FINANCIAL_PERIOD_CALENDAR_IN_USE":
      return say(
        "This project uses that calendar, so removing it would leave its periods without one. Assign another calendar first (Ch. 14).",
        "این پروژه از آن تقویم استفاده می‌کند، پس حذف آن دوره‌ها را بی‌تقویم می‌گذارد. نخست تقویم دیگری انتساب دهید (باب ۱۴).",
      );
    case "FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS":
      return say(
        "The period register still holds financial periods, and p. 24 cuts them along this calendar, so the calendar cannot be removed yet.",
        "ثبت دوره‌ها هنوز دورهٔ مالی دارد و ص ۲۴ آن‌ها را در همین تقویم می‌بُرد، پس تقویم هنوز قابل حذف نیست.",
      );
    case "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND":
      return say(
        "No calendar with that ID is in the organization's register.",
        "تقویمی با این شناسه در ثبت سازمان نیست.",
      );
    case "INVALID_CALENDAR_ID":
    case "INVALID_NAME":
    case "INVALID_DEFAULT_FLAG":
      return say(
        "A financial period calendar needs an ID, a Financial Period Calendar Name, and a Default choice that is yes or no (p. 21).",
        "هر تقویم دورهٔ مالی به شناسه، نام تقویم و انتخاب بله/خیرِ «پیش‌فرض» نیاز دارد (ص ۲۱).",
      );
    case "INVALID_FINANCIAL_PERIOD_CALENDAR_LIST":
    case "INVALID_FINANCIAL_PERIOD_CALENDAR_EFFECTIVE":
      return say(
        "The register was answered with more than one default calendar, so nothing is shown as default until it is read back (p. 21).",
        "ثبت سازمان بیش از یک تقویمِ پیش‌فرض نشان داده است، تا بازخوانی هیچ تقویمی پیش‌فرض نمایش داده نمی‌شود (ص ۲۱).",
      );
    case "TRANSPORT_UNAVAILABLE":
      return say(
        "This deployment cannot write the calendar register from the browser.",
        "این استقرار نمی‌تواند ثبت تقویم را از مرورگر بنویسد.",
      );
    default:
      return `(${code})`;
  }
}

// ------------------------------------------------------------ security profiles
//
// Administration Guide G57530-01, Chapter 8 (PDF pp. 58-78). A user's privileges
// come from a global profile (application-wide options, pp. 61-67) and, per
// project, from a project profile (pp. 68-73). Admin > Security Profiles edits
// those rows; the server stores them and answers what is actually applied, so
// the checkboxes here are not a decorative copy of a matrix.

export const SECURITY_API_VERSION = "cubi-security-profiles.v1";

export type SecurityScope = "global" | "project";

export type SecurityPrivilege = {
  key: string;
  label: string;
  labelFa: string;
  group: string;
  page: number;
  summary: string;
  implies: string[];
  requires: string[];
  alsoRequires: string[];
};

export type SecurityProfile = {
  profileId: string;
  tenantId: string;
  scope: SecurityScope;
  name: string;
  privileges: string[];
  isBuiltin: boolean;
  isDefault: boolean;
  revision: number;
  assignedUsers: number;
  editable: boolean;
};

export type SecurityProfilesView = {
  scope: SecurityScope;
  profiles: SecurityProfile[];
  privileges: SecurityPrivilege[];
  groups: string[];
  canEdit: boolean;
  canEditUsers: boolean;
  assigned: string[];
  effective: string[];
};

export type PrivilegeCatalogue = {
  scope: SecurityScope;
  privileges: SecurityPrivilege[];
  groups: string[];
  modules: Array<{ key: string; labelEn: string; labelFa: string; route: string }>;
  passwordPolicy: {
    loginNameMaxLength: number;
    policyOnMinLength: number;
    policyOnMaxLength: number;
    policyOffMaxLength: number;
  };
  canEdit: boolean;
  canEditUsers: boolean;
};

export type SecurityProfileDraft = {
  profileId: string | null;
  scope: SecurityScope;
  name: string;
  privileges: string[];
  isDefault: boolean;
  revision: number | null;
};

function securityScope(value: unknown): SecurityScope {
  if (value !== "global" && value !== "project") throw new Error("INVALID_SECURITY_SCOPE");
  return value;
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) throw new Error("INVALID_SECURITY_PRIVILEGES");
  return value.map((item) => requiredText(item, "INVALID_SECURITY_PRIVILEGES"));
}

export function parseSecurityPrivilege(value: unknown): SecurityPrivilege {
  if (!isRecord(value)) throw new Error("INVALID_SECURITY_PRIVILEGE");
  return {
    key: requiredText(value.key, "INVALID_SECURITY_PRIVILEGE"),
    label: requiredText(value.label_en, "INVALID_SECURITY_PRIVILEGE"),
    labelFa: typeof value.label_fa === "string" ? value.label_fa : "",
    group: requiredText(value.group, "INVALID_SECURITY_PRIVILEGE"),
    page: integer(value.page, "INVALID_SECURITY_PRIVILEGE"),
    summary: typeof value.summary_en === "string" ? value.summary_en : "",
    implies: stringList(value.implies),
    requires: stringList(value.requires),
    alsoRequires: stringList(value.also_requires),
  };
}

export function parseSecurityProfile(value: unknown): SecurityProfile {
  if (!isRecord(value)) throw new Error("INVALID_SECURITY_PROFILE");
  return {
    profileId: requiredText(value.profile_id, "INVALID_SECURITY_PROFILE"),
    tenantId: requiredText(value.tenant_id, "INVALID_SECURITY_PROFILE"),
    scope: securityScope(value.scope),
    name: requiredText(value.name, "INVALID_SECURITY_PROFILE"),
    privileges: stringList(value.privileges),
    isBuiltin: value.is_builtin === true,
    isDefault: value.is_default === true,
    revision: integer(value.revision, "INVALID_SECURITY_PROFILE"),
    assignedUsers: integer(value.assigned_users, "INVALID_SECURITY_PROFILE"),
    editable: value.editable === true,
  };
}

function parsePrivilegeList(value: unknown): SecurityPrivilege[] {
  if (!Array.isArray(value) || !value.length) throw new Error("INVALID_SECURITY_PRIVILEGES");
  return value.map(parseSecurityPrivilege);
}

export function parseSecurityProfilesView(value: unknown): SecurityProfilesView {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_SECURITY_PROFILE_LIST");
  }
  const scope = securityScope(value.scope);
  if (!Array.isArray(value.profiles)) throw new Error("INVALID_SECURITY_PROFILE_LIST");
  if (!Array.isArray(value.groups)) throw new Error("INVALID_SECURITY_PROFILE_LIST");
  return {
    scope,
    profiles: value.profiles.map(parseSecurityProfile),
    privileges: parsePrivilegeList(value.privileges),
    groups: value.groups.map((group) => requiredText(group, "INVALID_SECURITY_PROFILE_LIST")),
    canEdit: value.can_edit_security_profiles === true,
    canEditUsers: value.can_edit_users === true,
    assigned: stringList(value.assigned_profile_ids),
    effective: stringList(value.effective_privileges),
  };
}

export function parsePrivilegeCatalogue(value: unknown): PrivilegeCatalogue {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_PRIVILEGE_CATALOGUE");
  }
  const scope = securityScope(value.scope);
  // An empty module list would silently remove every Module Access checkbox from
  // the Users dialog (p. 60), so it is treated as a broken contract.
  if (!Array.isArray(value.modules) || !value.modules.length || !Array.isArray(value.groups)) {
    throw new Error("INVALID_PRIVILEGE_CATALOGUE");
  }
  const policy = isRecord(value.password_policy) ? value.password_policy : {};
  return {
    scope,
    privileges: parsePrivilegeList(value.privileges),
    groups: value.groups.map((group) => requiredText(group, "INVALID_PRIVILEGE_CATALOGUE")),
    modules: value.modules.map((module) => {
      if (!isRecord(module)) throw new Error("INVALID_PRIVILEGE_CATALOGUE");
      return {
        key: requiredText(module.key, "INVALID_PRIVILEGE_CATALOGUE"),
        labelEn: requiredText(module.label_en, "INVALID_PRIVILEGE_CATALOGUE"),
        labelFa: typeof module.label_fa === "string" ? module.label_fa : "",
        route: typeof module.route === "string" ? module.route : "",
      };
    }),
    passwordPolicy: {
      loginNameMaxLength: integer(policy.login_name_max_length, "INVALID_PRIVILEGE_CATALOGUE"),
      policyOnMinLength: integer(policy.policy_on_min_length, "INVALID_PRIVILEGE_CATALOGUE"),
      policyOnMaxLength: integer(policy.policy_on_max_length, "INVALID_PRIVILEGE_CATALOGUE"),
      policyOffMaxLength: integer(policy.policy_off_max_length, "INVALID_PRIVILEGE_CATALOGUE"),
    },
    canEdit: value.can_edit_security_profiles === true,
    canEditUsers: value.can_edit_users === true,
  };
}

/**
 * The options the guide says are selected along with the checked ones.
 *
 * p. 63 words these as "This privilege also selects …", so the dialog ticks them
 * for the administrator instead of waiting for a server refusal. The closure is
 * transitive: an implied option can imply another one.
 */
export function autoSelectedPrivileges(
  privileges: SecurityPrivilege[],
  selected: Iterable<string>,
): Set<string> {
  const byKey = new Map(privileges.map((privilege) => [privilege.key, privilege]));
  const result = new Set<string>([...selected].filter((key) => byKey.has(key)));
  let grew = true;
  while (grew) {
    grew = false;
    for (const key of [...result]) {
      for (const implied of byKey.get(key)?.implies ?? []) {
        if (byKey.has(implied) && !result.has(implied)) {
          result.add(implied);
          grew = true;
        }
      }
    }
  }
  return result;
}

/**
 * Options that cannot be selected until another one is (p. 69: "You must assign
 * … before you can select this privilege"). Evaluated on the closed set, because
 * an auto-selected option satisfies a precondition just like a manual one.
 */
export function missingPrivilegePrerequisites(
  privileges: SecurityPrivilege[],
  selected: Iterable<string>,
): Array<{ privilege: SecurityPrivilege; requires: SecurityPrivilege[] }> {
  const byKey = new Map(privileges.map((privilege) => [privilege.key, privilege]));
  const closed = autoSelectedPrivileges(privileges, selected);
  const missing: Array<{ privilege: SecurityPrivilege; requires: SecurityPrivilege[] }> = [];
  for (const key of [...closed].sort()) {
    const definition = byKey.get(key);
    if (!definition) continue;
    const unmet = definition.requires.filter((need) => !closed.has(need));
    if (unmet.length) {
      missing.push({
        privilege: definition,
        requires: unmet.map((need) => byKey.get(need)).filter(Boolean) as SecurityPrivilege[],
      });
    }
  }
  return missing;
}

export function securityProfilesPath(context: ProjectContext, scope: SecurityScope): string {
  return `${adminPath(context, "/security-profiles")}?scope=${scope}`;
}

export async function loadSecurityProfiles(
  transport: ApiTransport,
  context: ProjectContext,
  scope: SecurityScope,
): Promise<ApiResult<SecurityProfilesView>> {
  const result = await transport.get<unknown>(securityProfilesPath(context, scope), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseSecurityProfilesView(result.data) };
  } catch {
    return localError("INVALID_SECURITY_PROFILE_LIST");
  }
}

export async function loadPrivilegeCatalogue(
  transport: ApiTransport,
  context: ProjectContext,
  scope: SecurityScope,
): Promise<ApiResult<PrivilegeCatalogue>> {
  const result = await transport.get<unknown>(
    `${adminPath(context, "/privileges")}?scope=${scope}`,
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: parsePrivilegeCatalogue(result.data) };
  } catch {
    return localError("INVALID_PRIVILEGE_CATALOGUE");
  }
}

export async function createSecurityProfile(
  transport: ApiTransport,
  context: ProjectContext,
  draft: SecurityProfileDraft,
): Promise<ApiResult<SecurityProfile>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    adminPath(context, "/security-profiles"),
    {
      scope: draft.scope,
      name: draft.name,
      privileges: draft.privileges,
      is_default: draft.isDefault,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    if (!isRecord(result.data) || !isRecord(result.data.profile)) {
      throw new Error("INVALID_SECURITY_PROFILE");
    }
    return { ok: true, data: parseSecurityProfile(result.data.profile) };
  } catch {
    return localError("INVALID_SECURITY_PROFILE");
  }
}

export async function updateSecurityProfile(
  transport: ApiTransport,
  context: ProjectContext,
  draft: SecurityProfileDraft,
): Promise<ApiResult<SecurityProfile>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  if (!draft.profileId || draft.revision === null) return localError("INVALID_SECURITY_PROFILE");
  const body: Record<string, unknown> = { expected_revision: draft.revision };
  if (draft.name) body.name = draft.name;
  // Sent even when empty: clearing every option is a valid save, and omitting the
  // field would leave the stored privileges untouched.
  body.privileges = [...draft.privileges].sort();
  body.is_default = draft.isDefault;
  const result = await transport.put<Record<string, unknown>, unknown>(
    `${adminPath(context, "/security-profiles")}/${encodeURIComponent(draft.profileId)}`,
    body,
    context,
  );
  if (!result.ok) return result;
  try {
    if (!isRecord(result.data) || !isRecord(result.data.profile)) {
      throw new Error("INVALID_SECURITY_PROFILE");
    }
    return { ok: true, data: parseSecurityProfile(result.data.profile) };
  } catch {
    return localError("INVALID_SECURITY_PROFILE");
  }
}

export async function deleteSecurityProfile(
  transport: ApiTransport,
  context: ProjectContext,
  profileId: string,
): Promise<ApiResult<{ deleted: string }>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    `${adminPath(context, "/security-profiles")}/${encodeURIComponent(profileId)}`,
    {},
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || typeof result.data.deleted !== "string") {
    return localError("INVALID_SECURITY_PROFILE");
  }
  return { ok: true, data: { deleted: result.data.deleted } };
}

/**
 * What the dialog says when the server refuses a profile change.
 *
 * The wording follows the guide's own sentences, so an administrator can connect
 * the message on screen to the documented rule (pp. 61, 63, 69, 76, 78).
 */
export function securityFailure(
  say: (en: string, fa: string) => string,
  code: string,
): string {
  switch (code) {
    case "PROFILE_IS_BUILTIN":
      return say(
        "The shipped superuser profile cannot be edited or deleted (p. 61).",
        "پروفایل سوپرکاربری همراه محصول قابل ویرایش یا حذف نیست (ص ۶۱).",
      );
    case "PROFILE_IS_DEFAULT":
      return say(
        "Clear the Default checkbox before deleting this profile (p. 76).",
        "پیش از حذف، تیک پیش‌فرض را بردارید (ص ۷۶).",
      );
    case "PROFILE_IN_USE":
      return say(
        "This profile is assigned to users; remove the assignment first (p. 78).",
        "این پروفایل به کاربرانی اختصاص یافته؛ نخست اختصاص آن را بردارید (ص ۷۸).",
      );
    case "PRIVILEGE_PREREQUISITE_MISSING":
      return say(
        "A selected privilege requires a privilege that is not selected (p. 69).",
        "یکی از دسترسی‌های انتخابی پیش‌نیازی دارد که انتخاب نشده است (ص ۶۹).",
      );
    case "PRIVILEGE_NOT_IN_CATALOGUE":
      return say(
        "That privilege is not in the Administration privilege list.",
        "آن دسترسی در فهرست دسترسی‌های مدیریت نیست.",
      );
    case "PROFILE_NAME_DUPLICATE":
      return say(
        "A profile with this name already exists in this scope (p. 76).",
        "پروفایلی با همین نام در این دامنه وجود دارد (ص ۷۶).",
      );
    case "PROFILE_NAME_INVALID":
      return say("Enter a name for the profile (p. 76).", "برای پروفایل نام وارد کنید (ص ۷۶).");
    case "REVISION_CONFLICT":
      return say(
        "Someone saved this profile first; the list was reloaded.",
        "تغییر دیگری زودتر ذخیره شده بود؛ فهرست تازه شد.",
      );
    case "SUPERUSER_PROFILE_REQUIRES_OWNER":
      return say(
        "Only an Admin Superuser can apply the Admin Superuser profile (p. 61).",
        "تنها سوپرکاربر مدیریت می‌تواند پروفایل سوپرکاربر را اختصاص دهد (ص ۶۱).",
      );
    case "GLOBAL_ADMIN_PROTECTED":
      return say(
        "The platform owner's account is not managed from this surface.",
        "حساب مالک پلتفرم از این سطح مدیریت نمی‌شود.",
      );
    case "ADMIN_PERMISSION_DENIED":
      return say(
        "Your profile does not include Add/Edit/Delete Security Profiles (p. 63).",
        "پروفایل شما افزودن/ویرایش/حذف پروفایل‌های امنیتی را ندارد (ص ۶۳).",
      );
    default:
      return `${say("Security profile was not saved", "پروفایل امنیتی ذخیره نشد")} (${code})`;
  }
}

/**
 * Admin > Users (G57530-01 Chapter 8, PDF pp. 58-78).
 *
 * The window is where an account is given the three things the guide says an
 * account needs before it can work: module access, a global profile and — for
 * project work — a project profile (p. 58, p. 59). The client only mirrors the
 * rules it can apply before sending (the login-name length and the two password
 * regimes); the server remains the authority and refuses with the same codes.
 */

export type DirectoryUser = {
  userId: string;
  loginName: string;
  personalName: string;
  email: string;
  status: "active" | "inactive";
  roles: string[];
  officePhone: string;
  calendarResourceId: string;
  resourceAllAccess: boolean;
  resourceNodes: string[];
  moduleAccess: Record<string, boolean>;
  globalProfileId: string | null;
  projectProfiles: Array<{ projectId: string; profileId: string }>;
  isProtected: boolean;
  revision: number;
};

export type UsersView = {
  users: DirectoryUser[];
  modules: Array<{ key: string; labelEn: string; labelFa: string; page: number }>;
  counts: Record<string, { total: number; loginNames: string[] }>;
  passwordPolicy: { enabled: boolean; loginNameMaxLength: number; resourceNodeMax: number };
  canEditUsers: boolean;
  currentUserId: string;
};

export type UserDraft = {
  userId: string | null;
  loginName: string;
  personalName: string;
  email: string;
  officePhone: string;
  calendarResourceId: string;
  status: "active" | "inactive";
  modules: string[];
  resourceAllAccess: boolean;
  resourceNodes: string[];
  /**
   * p. 79's three modes as the tab holds them. Two columns store the state, so
   * "Resource nodes" with nothing ticked yet is a screen the operator can be on
   * while the stored pair still reads as No Resources; the picker would otherwise
   * refuse to open at all.
   */
  resourceMode: "all" | "none" | "selected";
  globalProfileId: string;
  revision: number | null;
};

export type UserFilters = { query: string; status: string; module: string };

function booleanMap(value: unknown): Record<string, boolean> {
  if (!isRecord(value)) throw new Error("INVALID_USER_LIST");
  const out: Record<string, boolean> = {};
  for (const [key, item] of Object.entries(value)) {
    out[key] = item === true;
  }
  return out;
}

export function parseDirectoryUser(value: unknown): DirectoryUser {
  if (!isRecord(value)) throw new Error("INVALID_USER");
  const status = value.status === "inactive" ? "inactive" : "active";
  const projectProfiles = Array.isArray(value.project_profiles)
    ? value.project_profiles.flatMap((assignment) =>
        isRecord(assignment) && typeof assignment.project_id === "string"
          ? [
              {
                projectId: assignment.project_id,
                profileId: typeof assignment.profile_id === "string" ? assignment.profile_id : "",
              },
            ]
          : [],
      )
    : [];
  return {
    userId: requiredText(value.user_id, "INVALID_USER"),
    loginName: requiredText(value.login_name, "INVALID_USER"),
    personalName: typeof value.personal_name === "string" ? value.personal_name : "",
    email: typeof value.email === "string" ? value.email : "",
    status,
    roles: Array.isArray(value.roles)
      ? value.roles.map((role) => requiredText(role, "INVALID_USER"))
      : [],
    officePhone: typeof value.office_phone === "string" ? value.office_phone : "",
    calendarResourceId:
      typeof value.calendar_resource_id === "string" ? value.calendar_resource_id : "",
    resourceAllAccess: value.resource_all_access === true,
    resourceNodes: stringList(value.resource_nodes),
    moduleAccess: booleanMap(value.module_access),
    globalProfileId:
      typeof value.global_profile_id === "string" && value.global_profile_id
        ? value.global_profile_id
        : null,
    projectProfiles,
    // The server marks the platform owner's row; the dialog must not offer a
    // control that can only fail.
    isProtected: value.protected === true,
    revision: integer(value.revision, "INVALID_USER"),
  };
}

export function parseUsersView(value: unknown): UsersView {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_USER_LIST");
  }
  if (!Array.isArray(value.users) || !Array.isArray(value.modules) || !value.modules.length) {
    // An empty module list would silently remove every Module Access checkbox
    // (p. 60), so it is treated as a broken contract rather than an empty window.
    throw new Error("INVALID_USER_LIST");
  }
  const policy = isRecord(value.password_policy) ? value.password_policy : {};
  const counts = isRecord(value.counts) ? value.counts : {};
  const parsedCounts: UsersView["counts"] = {};
  for (const [key, entry] of Object.entries(counts)) {
    if (!isRecord(entry) || !Array.isArray(entry.login_names)) {
      throw new Error("INVALID_USER_LIST");
    }
    parsedCounts[key] = {
      total: integer(entry.total, "INVALID_USER_LIST"),
      loginNames: entry.login_names.map((name) => requiredText(name, "INVALID_USER_LIST")),
    };
  }
  return {
    users: value.users.map(parseDirectoryUser),
    modules: value.modules.map((module) => {
      if (!isRecord(module)) throw new Error("INVALID_USER_LIST");
      return {
        key: requiredText(module.key, "INVALID_USER_LIST"),
        labelEn: requiredText(module.label, "INVALID_USER_LIST"),
        labelFa: typeof module.label_fa === "string" ? module.label_fa : "",
        page: integer(module.page, "INVALID_USER_LIST"),
      };
    }),
    counts: parsedCounts,
    passwordPolicy: {
      enabled: policy.enabled === true,
      loginNameMaxLength: integer(policy.login_name_max_length, "INVALID_USER_LIST"),
      resourceNodeMax: integer(policy.resource_node_max, "INVALID_USER_LIST"),
    },
    canEditUsers: value.can_edit_users === true,
    currentUserId: typeof value.current_user_id === "string" ? value.current_user_id : "",
  };
}


/**
 * The Project Access tab of the Users window (G57530-01 pp. 59, 75, 77, 78).
 *
 * p. 75, step 4 gives the tab its shape: "To remove the user's current access to
 * project information associated with a specific responsible manager, select the
 * manager, then click Remove. To grant the user access to project information
 * associated with a specific responsible manager, click Assign. Double-click the OBS
 * element to which you want to grant access, then click Close. To change the user's
 * security profile for a project, double-click the security profile you want to
 * change, then select a new project profile." So one row is (OBS element, project
 * profile) labelled by that element's manager, and the two commands are Assign and
 * Remove - which is what the server's `rows` of
 * `construction_pm.security_profiles.py:project_access` return, row keyed on the
 * element under D-49's exact-element boundary.
 *
 * p. 78's Note is the sentence the summary line prints, p. 61 the Admin Superuser
 * case, and the owner exemption (D-44) carries a decision id instead of a page
 * because no page of the guide states it.
 */
export type UserProjectAccessRow = {
  obsId: string;
  elementName: string;
  elementCode: string;
  elementMissing: boolean;
  managerId: string;
  managerName: string;
  profileId: string;
  profileName: string;
  isProjectSuperuser: boolean;
  projects: Array<{ projectId: string; name: string }>;
  page: number;
};

export type UserProjectAccess = {
  userId: string;
  rows: UserProjectAccessRow[];
  projectRows: Array<{ projectId: string; name: string; profileId: string }>;
  access: {
    mode: string;
    reason: string;
    helpPage: number;
    decision: string;
    allProjects: boolean;
    accessibleProjects: string[];
    projectCount: number;
  };
  elementsWithoutRow: Array<{ obsId: string; name: string }>;
};

export function projectAccessPath(context: ProjectContext, userId: string): string {
  return usersPath(context, `/${encodeURIComponent(userId)}/project-access`);
}

export function parseUserProjectAccess(value: unknown): UserProjectAccess {
  if (!isRecord(value) || value.contract_version !== ADMIN_API_VERSION) {
    throw new Error("INVALID_PROJECT_ACCESS");
  }
  if (!Array.isArray(value.rows) || !Array.isArray(value.project_rows)) {
    throw new Error("INVALID_PROJECT_ACCESS");
  }
  const rows = value.rows.map((item) => {
    if (!isRecord(item)) throw new Error("INVALID_PROJECT_ACCESS");
    const element = isRecord(item.element) ? item.element : {};
    const manager = isRecord(item.responsible_manager) ? item.responsible_manager : {};
    const profile = isRecord(item.profile) ? item.profile : {};
    return {
      obsId: requiredText(item.obs_id, "INVALID_PROJECT_ACCESS"),
      elementName: typeof element.name === "string" ? element.name : "",
      elementCode: typeof element.code === "string" ? element.code : "",
      // The guide is silent about a row whose element was deleted; the server
      // flags it rather than hiding it, and the tab has to show the difference.
      elementMissing: item.element_missing === true,
      managerId: typeof manager.user_id === "string" ? manager.user_id : "",
      managerName: typeof manager.personal_name === "string" ? manager.personal_name : "",
      profileId: typeof profile.profile_id === "string" ? profile.profile_id : "",
      profileName: typeof profile.name === "string" ? profile.name : "",
      isProjectSuperuser: profile.is_project_superuser === true,
      projects: Array.isArray(item.governs_projects)
        ? item.governs_projects.flatMap((project) =>
            isRecord(project) && typeof project.project_id === "string"
              ? [
                  {
                    projectId: project.project_id,
                    name: typeof project.name === "string" ? project.name : project.project_id,
                  },
                ]
              : [],
          )
        : [],
      page: integer(item.page, "INVALID_PROJECT_ACCESS"),
    };
  });
  const projectRows = Array.isArray(value.project_rows)
    ? value.project_rows.flatMap((item) =>
        isRecord(item) && typeof item.project_id === "string"
          ? [
              {
                projectId: item.project_id,
                name: typeof item.name === "string" ? item.name : item.project_id,
                profileId: typeof item.profile_id === "string" ? item.profile_id : "",
              },
            ]
          : [],
      )
    : [];
  const access = isRecord(value.access) ? value.access : {};
  const withoutRow = Array.isArray(value.elements_without_a_row)
    ? value.elements_without_a_row.flatMap((item) =>
        isRecord(item) && typeof item.obs_id === "string"
          ? [{ obsId: item.obs_id, name: typeof item.name === "string" ? item.name : item.obs_id }]
          : [],
      )
    : [];
  return {
    userId: typeof value.user_id === "string" ? value.user_id : "",
    rows,
    projectRows,
    access: {
      mode: typeof access.mode === "string" ? access.mode : "no-project-profile",
      reason: typeof access.reason === "string" ? access.reason : "",
      helpPage: typeof access.help_page === "number" ? access.help_page : 0,
      decision: typeof access.decision === "string" ? access.decision : "",
      allProjects: access.all_projects === true,
      accessibleProjects: Array.isArray(access.accessible_projects)
        ? access.accessible_projects.map((id) => String(id))
        : [],
      projectCount: typeof access.project_count === "number" ? access.project_count : 0,
    },
    elementsWithoutRow: withoutRow,
  };
}

export async function loadUserProjectAccess(
  transport: ApiTransport,
  context: ProjectContext,
  userId: string,
): Promise<ApiResult<UserProjectAccess>> {
  const result = await transport.get<unknown>(projectAccessPath(context, userId), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseUserProjectAccess(result.data) };
  } catch (error) {
    return localError(error instanceof Error ? error.message : "INVALID_PROJECT_ACCESS");
  }
}

/**
 * p. 59, step 4: "To restrict resource access to specific resource nodes, select up
 * to five resource nodes." The cap is the stored one (`resource_node_max`), and a
 * sixth selection is refused here rather than sent and bounced, so the panel never
 * shows a state the server cannot hold.
 */
export function toggleResourceNode(
  current: readonly string[],
  resourceId: string,
  max: number,
): { nodes: string[]; refused: boolean } {
  if (current.includes(resourceId)) {
    return { nodes: current.filter((id) => id !== resourceId), refused: false };
  }
  if (max > 0 && current.length >= max) {
    return { nodes: [...current], refused: true };
  }
  return { nodes: [...current, resourceId].sort(), refused: false };
}

/**
 * The hierarchy the guide draws. p. 79: "the administrator assigns each user to one
 * or more resource nodes in the resource hierarchy. These are the user's root nodes"
 * and "the user has access to the root node and all of its children", so the picker
 * lists a node with the children it carries under it, and says how many.
 */
export function resourceNodeTree(
  entries: readonly ResourceDictionaryEntry[],
): Array<{ entry: ResourceDictionaryEntry; depth: number; descendants: number }> {
  const byParent = new Map<string, ResourceDictionaryEntry[]>();
  const ids = new Set(entries.map((entry) => entry.resourceId));
  for (const entry of entries) {
    // A parent that is not in the list is treated as a root, so a partial
    // dictionary never hides a node the operator has to be able to grant.
    const key = entry.parentResourceId && ids.has(entry.parentResourceId)
      ? entry.parentResourceId
      : "";
    const bucket = byParent.get(key);
    if (bucket) bucket.push(entry);
    else byParent.set(key, [entry]);
  }
  const countBelow = (entry: ResourceDictionaryEntry): number =>
    (byParent.get(entry.resourceId) ?? []).reduce(
      (total, child) => total + 1 + countBelow(child),
      0,
    );
  const out: Array<{ entry: ResourceDictionaryEntry; depth: number; descendants: number }> = [];
  const walk = (parent: ResourceDictionaryEntry, depth: number): void => {
    out.push({ entry: parent, depth, descendants: countBelow(parent) });
    for (const child of byParent.get(parent.resourceId) ?? []) walk(child, depth + 1);
  };
  for (const root of byParent.get("") ?? []) walk(root, 0);
  return out;
}

/**
 * What the tab says about the account's project access, in the guide's own words.
 *
 * p. 78's Note decides the negative case - "unless a user's global profile is Admin
 * Superuser, a user cannot access project information without a project profile" -
 * p. 61 the Admin Superuser case - "complete access to all global information and all
 * projects" - and p. 60 the positive one, where the profile "applies only to those
 * elements of the EPS that are assigned to the OBS element/responsible manager you
 * selected". The owner's answer carries the decision id instead of a page because no
 * page of the guide states it (D-44).
 */
export function projectAccessSummary(access: UserProjectAccess["access"]): {
  en: string;
  fa: string;
  citation: string;
} {
  if (access.reason === "platform-owner") {
    return {
      en: "The platform owner is not restricted by a project profile, a resource filter or a menu limit.",
      fa: "مالک پلتفرم با هیچ پروفایل پروژه، فیلتر منبع یا محدودیت منو محدود نمی‌شود.",
      citation: "(D-44)",
    };
  }
  const citation = access.helpPage ? `(p. ${access.helpPage})` : "";
  if (access.mode === "all-projects") {
    return {
      en: "The Admin Superuser profile reaches all global information and all projects.",
      fa: "پروفایل Admin Superuser به همهٔ اطلاعات جهانی و همهٔ پروژه‌ها دسترسی دارد.",
      citation,
    };
  }
  if (access.mode === "project-profiles") {
    return {
      en: `Project access follows the profiles listed below (${access.projectCount} project${
        access.projectCount === 1 ? "" : "s"
      }).`,
      fa: `دسترسی پروژه از پروفایل‌های زیر پیروی می‌کند (${access.projectCount} پروژه).`,
      citation,
    };
  }
  return {
    en: "Without a project profile this account cannot access project information.",
    fa: "بدون پروفایل پروژه، این حساب به اطلاعات پروژه دسترسی ندارد.",
    citation,
  };
}

/** The three modes p. 79 lists, read back out of the two stored columns. */
export function resourceModeOf(
  allAccess: boolean,
  nodes: readonly string[],
): "all" | "none" | "selected" {
  if (allAccess) return "all";
  return nodes.length ? "selected" : "none";
}

/**
 * The password rule the Add and Password buttons apply (p. 59, p. 75).
 *
 * With the Admin Preferences checkbox clear a password is 1-20 characters; with
 * it set the password needs at least eight characters including one letter and
 * one digit. The codes match the server's, so a message shown here and one
 * returned by the store read the same.
 */
export function passwordRuleError(
  password: string,
  policyEnabled: boolean,
  maxLength = 20,
): string | null {
  // Counted in characters, not UTF-16 units, and judged with the Unicode letter and
  // decimal-digit classes, so a Persian password is measured here exactly as
  // ``password_policy_error`` measures it in Python (p. 59, p. 75).
  const length = [...password].length;
  if (!password) return "PASSWORD_REQUIRED";
  if (policyEnabled) {
    if (length < 8) return "PASSWORD_POLICY_TOO_SHORT";
    if (length > maxLength) return "PASSWORD_POLICY_TOO_LONG";
    if (!/\p{L}/u.test(password)) return "PASSWORD_POLICY_NEEDS_ALPHA";
    if (!/\p{Nd}/u.test(password)) return "PASSWORD_POLICY_NEEDS_DIGIT";
    return null;
  }
  if (length > maxLength) return "PASSWORD_TOO_LONG";
  return null;
}

/** p. 73: the Add dialog asks for the password twice. */
export function passwordsMatch(password: string, confirm: string): boolean {
  return password === confirm;
}

/** p. 59: a login name is 1-255 characters and carries no separators. */
export function loginNameError(loginName: string, maxLength = 255): string | null {
  const value = loginName.trim();
  const length = [...value].length;
  if (!value || length > maxLength) return "USER_LOGIN_NAME_INVALID";
  if (/[\s@]/.test(value)) return "USER_LOGIN_NAME_INVALID";
  return null;
}

export function usersPath(context: ProjectContext, suffix = ""): string {
  return `${adminPath(context, "/users")}${suffix}`;
}

export function usersListPath(context: ProjectContext, filters: UserFilters): string {
  const params = new URLSearchParams();
  if (filters.query.trim()) params.set("q", filters.query.trim());
  if (filters.status) params.set("status", filters.status);
  if (filters.module) params.set("module", filters.module);
  const query = params.toString();
  return query ? `${usersPath(context)}?${query}` : usersPath(context);
}

export async function loadUsers(
  transport: ApiTransport,
  context: ProjectContext,
  filters: UserFilters = { query: "", status: "", module: "" },
): Promise<ApiResult<UsersView>> {
  const result = await transport.get<unknown>(usersListPath(context, filters), context);
  if (!result.ok) return result;
  try {
    return { ok: true, data: parseUsersView(result.data) };
  } catch {
    return localError("INVALID_USER_LIST");
  }
}

function userFromResult(result: unknown): DirectoryUser {
  if (!isRecord(result) || !isRecord(result.user)) throw new Error("INVALID_USER");
  return parseDirectoryUser(result.user);
}

export async function createUser(
  transport: ApiTransport,
  context: ProjectContext,
  draft: UserDraft,
  password: string,
): Promise<ApiResult<DirectoryUser>> {
  if (!transport.post) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.post<Record<string, unknown>, unknown>(
    usersPath(context),
    {
      login_name: draft.loginName.trim(),
      personal_name: draft.personalName.trim(),
      password,
      email: draft.email.trim(),
      office_phone: draft.officePhone.trim(),
      calendar_resource_id: draft.calendarResourceId.trim(),
      global_profile_id: draft.globalProfileId || null,
      modules: [...draft.modules].sort(),
      resource_all_access: draft.resourceAllAccess,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: userFromResult(result.data) };
  } catch {
    return localError("INVALID_USER");
  }
}

export async function updateUser(
  transport: ApiTransport,
  context: ProjectContext,
  draft: UserDraft,
): Promise<ApiResult<DirectoryUser>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  if (!draft.userId || draft.revision === null) return localError("INVALID_USER");
  const result = await transport.put<Record<string, unknown>, unknown>(
    usersPath(context, `/${encodeURIComponent(draft.userId)}`),
    {
      expected_revision: draft.revision,
      personal_name: draft.personalName.trim(),
      email: draft.email.trim(),
      status: draft.status,
      office_phone: draft.officePhone.trim(),
      calendar_resource_id: draft.calendarResourceId.trim(),
      resource_all_access: draft.resourceAllAccess,
      resource_nodes: draft.resourceNodes,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    return { ok: true, data: userFromResult(result.data) };
  } catch {
    return localError("INVALID_USER");
  }
}

export async function setUserPassword(
  transport: ApiTransport,
  context: ProjectContext,
  userId: string,
  password: string,
): Promise<ApiResult<{ userId: string }>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    usersPath(context, `/${encodeURIComponent(userId)}/password`),
    { password },
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || result.data.password_changed !== true) {
    return localError("INVALID_USER");
  }
  return { ok: true, data: { userId } };
}

export async function setUserModules(
  transport: ApiTransport,
  context: ProjectContext,
  userId: string,
  modules: string[],
): Promise<ApiResult<Record<string, boolean>>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    usersPath(context, `/${encodeURIComponent(userId)}/modules`),
    { modules: [...modules].sort() },
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data)) return localError("INVALID_USER");
  try {
    return { ok: true, data: booleanMap(result.data.module_access) };
  } catch {
    return localError("INVALID_USER");
  }
}

export async function assignUserProfile(
  transport: ApiTransport,
  context: ProjectContext,
  args: {
    userId: string;
    scope: SecurityScope;
    profileId: string;
    projectId?: string;
    /** p. 59, step 5: a Project Access row is keyed on the OBS element. */
    obsId?: string;
    remove?: boolean;
  },
): Promise<ApiResult<{ user: DirectoryUser; effective: string[] }>> {
  if (!transport.put) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.put<Record<string, unknown>, unknown>(
    usersPath(context, `/${encodeURIComponent(args.userId)}/profiles`),
    {
      scope: args.scope,
      profile_id: args.profileId,
      project_id: args.projectId ?? "",
      // `assign_user_profile` accepts exactly one of project_id and obs_id, so an
      // element-keyed row (pp. 60, 77) travels in its own field.
      obs_id: args.obsId ?? "",
      remove: args.remove === true,
    },
    context,
  );
  if (!result.ok) return result;
  try {
    if (!isRecord(result.data)) throw new Error("INVALID_USER");
    return {
      ok: true,
      data: {
        user: parseDirectoryUser(result.data.user),
        effective: Array.isArray(result.data.effective_privileges)
          ? stringList(result.data.effective_privileges)
          : [],
      },
    };
  } catch {
    return localError("INVALID_USER");
  }
}

export async function deleteUser(
  transport: ApiTransport,
  context: ProjectContext,
  userId: string,
): Promise<ApiResult<{ loginName: string }>> {
  if (!transport.delete) return localError("TRANSPORT_UNAVAILABLE");
  const result = await transport.delete<Record<string, unknown>, unknown>(
    usersPath(context, `/${encodeURIComponent(userId)}`),
    {},
    context,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data) || !isRecord(result.data.deleted)) {
    return localError("INVALID_USER");
  }
  const loginName = result.data.deleted.login_name;
  if (typeof loginName !== "string") return localError("INVALID_USER");
  return { ok: true, data: { loginName } };
}

/**
 * What the window says when the server refuses an account change. The wording
 * repeats the documented rule so the operator can find it in the guide.
 */
export function usersFailure(say: (en: string, fa: string) => string, code: string): string {
  switch (code) {
    case "USER_LOGIN_NAME_INVALID":
      return say(
        "A login name is 1-255 characters and cannot contain spaces (p. 59).",
        "نام کاربری ۱ تا ۲۵۵ نویسه و بدون فاصله (ص ۵۹).",
      );
    case "USER_LOGIN_NAME_TAKEN":
      return say(
        "Another account already uses this login name (p. 59).",
        "حساب دیگری همین نام کاربری را دارد (ص ۵۹).",
      );
    case "USER_PERSONAL_NAME_INVALID":
      return say(
        "Enter the personal name shown in lookups (p. 73).",
        "نام نمایشی کاربر را وارد کنید (ص ۷۳).",
      );
    case "USER_EMAIL_INVALID":
      return say(
        "The Contact tab needs a valid email address (p. 73).",
        "برای تب تماس، یک رایانامهٔ معتبر لازم است (ص ۷۳).",
      );
    case "USER_EMAIL_TAKEN":
      return say(
        "Another account already uses this email address.",
        "حساب دیگری همین رایانامه را دارد.",
      );
    case "USER_PASSWORD_REJECTED":
    case "PASSWORD_REQUIRED":
    case "PASSWORD_POLICY_TOO_SHORT":
    case "PASSWORD_POLICY_TOO_LONG":
    case "PASSWORD_POLICY_NEEDS_ALPHA":
    case "PASSWORD_POLICY_NEEDS_DIGIT":
    case "PASSWORD_TOO_LONG":
      return say(
        "The password does not match the rule set in Admin Preferences (p. 59, p. 75).",
        "رمز با قانون انتخاب‌شده در ترجیحات مدیریت نمی‌خواند (ص ۵۹، ۷۵).",
      );
    case "USER_STATUS_INVALID":
      return say("Use an active or inactive status.", "وضعیت را فعال یا غیرفعال انتخاب کنید.");
    case "USER_RESOURCE_NODES_LIMIT":
      return say(
        "Select up to five resource nodes for this user (p. 59).",
        "حداکثر پنج گره منبع برای کاربر انتخاب کنید (ص ۵۹).",
      );
    case "USER_RESOURCE_NODES_INVALID":
      return say("Resource nodes are entered as a list of identifiers.", "گره‌های منبع فهرست شناسه‌اند.");
    case "OBS_ELEMENT_NOT_FOUND":
      return say(
        "That OBS element no longer exists (p. 60).",
        "آن عنصر OBS دیگر وجود ندارد (ص ۶۰).",
      );
    case "USER_NOT_FOUND":
      return say(
        "That account is not in the user list any more.",
        "این حساب دیگر در فهرست کاربران نیست.",
      );
    case "USER_REVISION_CONFLICT":
      return say(
        "Someone saved this account first; the list was reloaded.",
        "تغییر دیگری زودتر ذخیره شده بود؛ فهرست تازه شد.",
      );
    case "USER_DELETE_SELF":
      return say(
        "Sign in as another administrator to remove your own account.",
        "برای حذف حساب خودتان با مدیر دیگری وارد شوید.",
      );
    case "GLOBAL_ADMIN_PROTECTED":
      return say(
        "The platform owner's account is not managed from this window.",
        "حساب مالک پلتفرم از این پنجره مدیریت نمی‌شود.",
      );
    case "SUPERUSER_PROFILE_REQUIRES_OWNER":
      return say(
        "Only an Admin Superuser can apply the Admin Superuser profile (p. 60).",
        "تنها سوپرکاربر مدیریت می‌تواند پروفایل سوپرکاربر را اختصاص دهد (ص ۶۰).",
      );
    case "PROFILE_NOT_FOUND":
      return say(
        "That security profile does not exist in this scope (p. 76).",
        "آن پروفایل امنیتی در این دامنه وجود ندارد (ص ۷۶).",
      );
    case "USER_DIRECTORY_UNAVAILABLE":
      return say(
        "The user directory is not available in this workspace (migration step 32).",
        "فهرست کاربران در این محیط در دسترس نیست (مرحلهٔ ۳۲ مهاجرت).",
      );
    case "ADMIN_PERMISSION_DENIED":
      return say(
        "Your profile does not include Add/Edit/Delete Users (p. 63).",
        "پروفایل شما افزودن/ویرایش/حذف کاربران را ندارد (ص ۶۳).",
      );
    default:
      return `${say("User was not saved", "کاربر ذخیره نشد")} (${code})`;
  }
}

type PageState = {
  tab: AdminTab;
  status: "loading" | "loaded" | "error";
  errorCode: string | null;
  preferences: AdminPreferences | null;
  /**
   * The organization's row of the same dialog (ADM-004n): read on demand, because a runtime that
   * predates the route must still open Administration on its project tab.
   */
  applicationPreferences: AdminPreferences | null;
  applicationError: string | null;
  /**
   * ch. 14 printed p. 62: the Exception Site List tab of the same dialog. The rows are
   * edited in a draft and written as one list, because the printed Add, Delete and
   * checkbox act on the list the administrator is looking at, not on the store.
   */
  exceptionSites: ExceptionSiteList | null;
  exceptionSitesError: string | null;
  exceptionSiteDraft: ExceptionSiteRow[];
  /** Index into the draft for the row the double-click opened (p. 62: edit by double click). */
  exceptionSiteEditing: number | null;
  /** Index into the draft for the row Delete acts on (p. 62: "Removes the selected website"). */
  exceptionSiteSelected: number | null;
  /** "Sortable list" (p. 62) is a view of the rows; the stored order is the list order. */
  exceptionSiteSort: "none" | "asc" | "desc";
  matrix: PermissionMatrix | null;
  entries: DictionaryEntry[];
  codes: AdminDictionaryCode[];
  categories: AdminCategoryTab[];
  categoryCode: string;
  categoryGrid: AdminCategoryGrid | null;
  categoryError: string | null;
  categorySearch: string;
  categoryMode: "browse" | "create" | "edit";
  categoryRevision: number | null;
  categoryDraft: { entryId: string; label: string; attributes: Record<string, boolean> };
  /** §5 p.51: the dialog asks before an in-use value or a category with children. */
  pendingDelete: { entryId: string; label: string; reason: "children" | "in_use" } | null;
  wbsNameDraft: string | null;
  filters: { code: string; search: string };
  dictionaryMode: "browse" | "create" | "edit";
  editingRevision: number | null;
  draft: DictionaryDraft;
  udfs: UserDefinedField[];
  udfError: string | null;
  udfSubjectArea: string;
  udfMode: "browse" | "create" | "edit";
  udfDraft: UdfDraft;
  periods: FinancialPeriod[];
  periodDraft: FinancialPeriodDraft;
  /** p.22: a stored period is open in the form for its name to be edited. */
  periodEditingId: string | null;
  /** p.23: the Batch Create Financial Periods section keeps its own draft. */
  periodBatch: FinancialPeriodBatchDraft;
  /** p.24: the list selects periods, and one Delete command answers the selection. */
  periodSelected: string[];
  /**
   * p.21: Admin, Financial Period Calendars is the organization's register, with one
   * row marred Default and the Ch.14 assignment showing which one this project uses.
   */
  calendars: FinancialPeriodCalendar[];
  calendarDefaultId: string | null;
  calendarInForceId: string | null;
  calendarAssigned: boolean;
  calendarError: string | null;
  calendarMode: "browse" | "create" | "edit";
  calendarEditingId: string | null;
  calendarDraft: { calendarId: string; name: string; isDefault: boolean };
  /** Ch.14: the row the Assign dialog has selected before OK is pressed. */
  calendarPickedId: string | null;
  /** §6 pp.52-53: the Admin, Currencies table and its add/edit form. */
  currencies: AdminCurrency[];
  currencyError: string | null;
  currencyMode: "browse" | "create" | "edit";
  currencyEditingId: string | null;
  currencyRevision: number | null;
  currencyDraft: AdminCurrencyDraft;
  /** The guide's own check: base USD, view EUR, so $10 displays as 7.5. */
  currencyPreviewAmount: string;
  currencyConversion: CurrencyConversion | null;
  /**
   * ch.12 printed p.2: the Consent Notice tab selects a type, then writes its
   * message and its Enable Consent Notice box. p.3 adds the audit tab above it.
   */
  consentNotices: ConsentNoticeRow[];
  consentError: string | null;
  /** The type selected in the Consent Type list (p.2 step 3). */
  consentSelected: string;
  /** The Consent Message area and the checkbox, as edited but not yet saved. */
  consentDraft: ConsentNoticeDraft;
  consentNoticeMode: "browse" | "edit";
  /**
   * The logged-in user's own answer for the selected type. ch.14 printed p.112 puts
   * Accept, Decline and Forget User Acceptance on User Preferences > Personal
   * Information, and the same page prints the withdrawal as clearing "your previous
   * agreements to consent notices" — the user's own answers, not an audit row.
   */
  consentMine: ConsentGate | null;
  consentMineError: string | null;
  /** ch.12 printed p.3: the Status of User Acceptance tab of the selected type. */
  consentAcceptance: ConsentAcceptanceView | null;
  consentAcceptanceType: string;
  consentAcceptanceError: string | null;
  security: SecurityProfilesView | null;
  securityError: string | null;
  securityScope: SecurityScope;
  securityDraft: SecurityProfileDraft;
  securityMode: "browse" | "create";
  securitySort: "name" | "selected";
  users: UsersView | null;
  usersError: string | null;
  /** Global profiles for the Global Access tab, read independently of the other tab. */
  userGlobalProfiles: SecurityProfile[];
  userFilters: UserFilters;
  userDraft: UserDraft;
  userMode: "browse" | "create";
  userSelected: string | null;
  /** The Project Access tab of the selected account (pp. 59, 75, 77, 78). */
  projectAccess: UserProjectAccess | null;
  projectAccessError: string | null;
  assignOpen: boolean;
  assignProfileId: string;
  /** Project-scope profiles, the list p. 77 step 4 offers in the Assign dialog. */
  userProjectProfiles: SecurityProfile[];
  /** The resource hierarchy behind the node picker (pp. 59, 79). */
  resourceChoices: ResourceDictionaryEntry[] | null;
  resourceChoicesError: string | null;
  userPassword: string;
  userPasswordConfirm: string;
  audit: CentralAuditEvent[];
  auditError: string | null;
  busy: boolean;
  notice: { kind: "ok" | "error"; message: string } | null;
};

function defaultDraft(): DictionaryDraft {
  return {
    dictionaryCode: "cost_category",
    entryId: "",
    label: "",
    sequence: 0,
    isActive: true,
  };
}

function emptyCategoryDraft(): {
  entryId: string;
  label: string;
  attributes: Record<string, boolean>;
} {
  return { entryId: "", label: "", attributes: {} };
}

function defaultPeriod(): FinancialPeriodDraft {
  return { periodId: "", name: "", startDate: "", endDate: "", status: "OPEN" };
}

function defaultPeriodBatch(): FinancialPeriodBatchDraft {
  return { startDate: "", endDate: "", unit: "WEEK", interval: "1", endsOn: "Friday" };
}

/**
 * The Add form of Admin, Financial Period Calendars (p.21 step 2) starts empty apart
 * from the Default box: the guide lets one calendar of the register be the default, so
 * the first row an organization creates is the natural one to mark.
 */
function defaultCalendarDraft(): { calendarId: string; name: string; isDefault: boolean } {
  return { calendarId: "", name: "", isDefault: false };
}

/**
 * A new view currency starts the way §6 p.52 describes one: rate 1 (the guide's
 * example continues with 0.75 for EUR), two decimals, plain separators and a
 * minus sign for a negative amount.
 */
function defaultCurrencyDraft(): AdminCurrencyDraft {
  return {
    currencyId: "",
    name: "",
    symbol: "",
    exchangeRate: "1",
    isBase: false,
    decimalSeparator: ".",
    thousandsSeparator: ",",
    decimalPlaces: 2,
    negativeFormat: "minus",
  };
}

/** The stored state of a row, so a cancelled edit returns to it. */
function currencyDraftOf(currency: AdminCurrency): AdminCurrencyDraft {
  return {
    currencyId: currency.currencyId,
    name: currency.name,
    symbol: currency.symbol,
    exchangeRate: currency.exchangeRate,
    isBase: currency.isBase,
    decimalSeparator: currency.decimalSeparator,
    thousandsSeparator: currency.thousandsSeparator,
    decimalPlaces: currency.decimalPlaces,
    negativeFormat: currency.negativeFormat,
  };
}

/** A new profile starts empty: the guide adds a name first, then the options. */
function defaultSecurityDraft(scope: SecurityScope): SecurityProfileDraft {
  return { profileId: null, scope, name: "", privileges: [], isDefault: false, revision: null };
}

/** The stored state of a profile, so the form can be reset to it after a cancel. */
function securityDraftOf(profile: SecurityProfile): SecurityProfileDraft {
  return {
    profileId: profile.profileId,
    scope: profile.scope,
    name: profile.name,
    privileges: [...profile.privileges],
    isDefault: profile.isDefault,
    revision: profile.revision,
  };
}

/** A new account: the Add User dialog opens with the name fields empty (p. 73). */
function defaultUserDraft(): UserDraft {
  return {
    userId: null,
    loginName: "",
    personalName: "",
    email: "",
    officePhone: "",
    calendarResourceId: "",
    status: "active",
    modules: [],
    resourceAllAccess: false,
    resourceNodes: [],
    resourceMode: "none",
    globalProfileId: "",
    revision: null,
  };
}

/** The stored state of an account, so a cancel returns the form to it. */
function userDraftOf(user: DirectoryUser, modules: string[]): UserDraft {
  return {
    userId: user.userId,
    // p. 59: the login name identifies the account, so it is shown, not typed.
    loginName: user.loginName,
    personalName: user.personalName,
    email: user.email,
    officePhone: user.officePhone,
    calendarResourceId: user.calendarResourceId,
    status: user.status,
    modules: modules.filter((key) => user.moduleAccess[key]),
    resourceAllAccess: user.resourceAllAccess,
    resourceNodes: [...user.resourceNodes],
    resourceMode: resourceModeOf(user.resourceAllAccess, user.resourceNodes),
    globalProfileId: user.globalProfileId ?? "",
    revision: user.revision,
  };
}

function defaultUdf(subjectArea: string = "Activity"): UdfDraft {
  return {
    udfId: "",
    subjectArea,
    displayName: "",
    dataType: "string",
    writable: true,
    nullable: true,
    unit: null,
    allowedValues: [],
  };
}

function inputFrom(preferences: AdminPreferences): AdminPreferencesInput {
  return {
    currency: preferences.currency,
    unitOfMeasure: preferences.unitOfMeasure,
    dateDisplay: preferences.dateDisplay,
    decimalPlaces: preferences.decimalPlaces,
    fiscalYearStartMonth: preferences.fiscalYearStartMonth,
    wbsCategoryName: preferences.wbsCategoryName,
    viewCurrency: preferences.viewCurrency,
    passwordPolicyEnabled: preferences.passwordPolicyEnabled,
    // Every caller that rewrites the row sends the General tab back as it was
    // read, so a currency or WBS change cannot clear it.
    codeSeparator: preferences.codeSeparator,
    weekStartDay: preferences.weekStartDay,
    defaultActivityDuration: preferences.defaultActivityDuration,
    invalidDocumentTypes: preferences.invalidDocumentTypes,
    // Every caller that rewrites the row sends the section back as it was read, so a currency or
    // General-tab change cannot clear an administrator's summarization marks.
    summarizePeriods: { ...preferences.summarizePeriods },
    // Same rule as the section above: the tab rides on every write of this row, so a
    // currency change cannot clear an administrator's earned value defaults.
    earnedValue: { ...preferences.earnedValue },
    // Same rule as the General tab: the Industry choice rides on every write of this row so a
    // currency change cannot clear an administrator's industry.
    industryType: preferences.industryType,
    // The three groups ride whole, for the same reason and with one more force: the route merges
    // each group over its module defaults, so a write that sent a partial group would reset the
    // ceilings this dialog never shows. A group the read did not carry stays absent instead of
    // being sent as zeroes, which the route then reads as "unchanged".
    ...(preferences.idLengths ? { idLengths: { ...preferences.idLengths } } : {}),
    ...(preferences.dataLimits ? { dataLimits: { ...preferences.dataLimits } } : {}),
    ...(preferences.timePeriods
      ? {
          timePeriods: {
            hours: { ...preferences.timePeriods.hours },
            abbreviations: { ...preferences.timePeriods.abbreviations },
            useAssignedCalendarHours: preferences.timePeriods.useAssignedCalendarHours,
          },
        }
      : {}),
    // The Online Help pair too: an empty URL is p. 8's decision to disable the Help menu option, so
    // a write of another part of the row must resend it as it was read rather than drop it.
    ...(preferences.onlineHelpUrl === null
      ? {}
      : { onlineHelpUrl: preferences.onlineHelpUrl }),
    ...(preferences.onlineHelpF1Enabled === null
      ? {}
      : { onlineHelpF1Enabled: preferences.onlineHelpF1Enabled }),
  };
}

export function mountWorkspaceAdministrationPage(
  host: HTMLElement,
  options: AdministrationPageOptions,
): void {
  if (host.dataset.administrationMounted === "true") return;
  host.dataset.administrationMounted = "true";
  const { transport, context, locale, canAdmin, onPreferencesSaved } = options;
  const say = (en: string, fa: string): string => text(locale, en, fa);
  /**
   * The field a group refusal names, in the tab's own words.
   *
   * The preferences route answers a ceiling refusal with `details.kind` — the storage key of the
   * field it refused — so the dialog can mark that box instead of reporting a form-level failure the
   * administrator has to decode. A refusal that carries no key keeps the bare code.
   */
  const refusedFieldLabel = (details: unknown): string => {
    if (!isRecord(details) || typeof details.kind !== "string" || details.kind === "") return "";
    const field = [...ADMIN_ID_LENGTH_FIELDS, ...ADMIN_DATA_LIMIT_FIELDS, ...ADMIN_TIME_PERIOD_FIELDS].find(
      (entry) => entry.api === details.kind,
    );
    return field ? ` · ${say(field.en, field.fa)}` : ` · ${details.kind}`;
  };
  /**
   * The Time Periods tab is one stored section, so each of its nine controls edits the same draft
   * object rather than replacing it. The section the read carried is the base; an empty base only
   * happens on a runtime that stores no group at all, and that state renders a notice instead of
   * fields, so no control can reach it.
   */
  const timePeriodsDraft = (
    mutate: (base: AdminTimePeriods) => AdminTimePeriods,
  ): AdminTimePeriods =>
    mutate(
      preferenceDraft.timePeriods ??
        state.preferences?.timePeriods ?? {
          hours: {},
          abbreviations: {},
          useAssignedCalendarHours: true,
        },
    );
  const state: PageState = {
    tab: options.initialTab ?? "preferences",
    status: "loading",
    errorCode: null,
    preferences: null,
    applicationPreferences: null,
    applicationError: null,
    exceptionSites: null,
    exceptionSitesError: null,
    exceptionSiteDraft: [],
    exceptionSiteEditing: null,
    exceptionSiteSelected: null,
    exceptionSiteSort: "none",
    matrix: null,
    entries: [],
    codes: [...ADMIN_DICTIONARY_CODES],
    categories: [],
    categoryCode: "",
    categoryGrid: null,
    categoryError: null,
    categorySearch: "",
    categoryMode: "browse",
    categoryRevision: null,
    categoryDraft: emptyCategoryDraft(),
    pendingDelete: null,
    wbsNameDraft: null,
    filters: { code: "", search: "" },
    dictionaryMode: "browse",
    editingRevision: null,
    draft: defaultDraft(),
    udfs: [],
    udfError: null,
    udfSubjectArea: "Activity",
    udfMode: "browse",
    udfDraft: defaultUdf(),
    periods: [],
    periodDraft: defaultPeriod(),
    periodEditingId: null,
    periodBatch: defaultPeriodBatch(),
    periodSelected: [],
    calendars: [],
    calendarDefaultId: null,
    calendarInForceId: null,
    calendarAssigned: false,
    calendarError: null,
    calendarMode: "browse",
    calendarEditingId: null,
    calendarDraft: defaultCalendarDraft(),
    calendarPickedId: null,
    currencies: [],
    currencyError: null,
    currencyMode: "browse",
    currencyEditingId: null,
    currencyRevision: null,
    currencyDraft: defaultCurrencyDraft(),
    currencyPreviewAmount: "10",
    currencyConversion: null,
    consentNotices: [],
    consentError: null,
    consentSelected: CONSENT_TYPES[0],
    consentDraft: { consentType: CONSENT_TYPES[0], message: "", isEnabled: false },
    consentNoticeMode: "browse",
    consentMine: null,
    consentMineError: null,
    consentAcceptance: null,
    consentAcceptanceType: CONSENT_TYPES[0],
    consentAcceptanceError: null,
    security: null,
    securityError: null,
    securityScope: "global",
    securityDraft: defaultSecurityDraft("global"),
    securityMode: "browse",
    securitySort: "name",
    users: null,
    usersError: null,
    userGlobalProfiles: [],
    userFilters: { query: "", status: "", module: "" },
    userDraft: defaultUserDraft(),
    userMode: "browse",
    userSelected: null,
    projectAccess: null,
    projectAccessError: null,
    assignOpen: false,
    assignProfileId: "",
    userProjectProfiles: [],
    resourceChoices: null,
    resourceChoicesError: null,
    userPassword: "",
    userPasswordConfirm: "",
    audit: [],
    auditError: null,
    busy: false,
    notice: null,
  };
  let preferenceDraft: AdminPreferencesInput = {
    currency: "USD",
    unitOfMeasure: "day",
    dateDisplay: "gregorian",
    decimalPlaces: 2,
    fiscalYearStartMonth: 1,
    wbsCategoryName: WBS_CATEGORY_DEFAULT_NAME,
    viewCurrency: "",
    passwordPolicyEnabled: false,
    codeSeparator: "",
    weekStartDay: "",
    defaultActivityDuration: "",
    invalidDocumentTypes: "",
  };

  /**
   * The application-wide tab's own draft, built from the row that tab read.
   *
   * It is not the project draft with a different save button: `preferencesBody` sends the whole row, so
   * two rows edited through one draft would carry each other's uncommitted typing into whichever Save
   * was pressed last. Null until `loadApplicationPreferences` answers, which is also when the form paints.
   */
  let applicationDraft: AdminPreferencesInput | null = null;

  function notice(kind: "ok" | "error", message: string): void {
    state.notice = { kind, message };
  }

  async function reloadAll(): Promise<void> {
    state.status = "loading";
    render();
    const [
      prefs,
      matrix,
      dictionaries,
      periods,
      audit,
      udfs,
      security,
      currencies,
      users,
      userProfiles,
      calendars,
      consentNotices,
      exceptionSites,
    ] = await Promise.all([
      loadPreferences(transport, context),
      loadPermissionMatrix(transport, context),
      loadDictionaries(transport, context, state.filters),
      loadFinancialPeriods(transport, context),
      loadProjectAudit(transport, context),
      loadUdfDefinitions(transport, context, state.udfSubjectArea),
      loadSecurityProfiles(transport, context, state.securityScope),
      loadCurrencies(transport, context),
      loadUsers(transport, context, state.userFilters),
      loadSecurityProfiles(transport, context, "global"),
      loadFinancialPeriodCalendars(transport, context),
      loadConsentNotices(transport, context),
      loadExceptionSites(transport, context),
    ]);
    if (prefs.ok) {
      state.preferences = prefs.data;
      preferenceDraft = inputFrom(prefs.data);
    }
    if (matrix.ok) state.matrix = matrix.data;
    if (dictionaries.ok) {
      state.entries = dictionaries.data.entries;
      state.codes = dictionaries.data.codes;
    }
    if (periods.ok) {
      state.periods = periods.data;
      primePeriodDraft();
    }
    applyCalendarRegister(calendars);
    // The currency table is optional for the same reason as the audit trail: a
    // database that has not run migration step 34 must still open Preferences.
    if (currencies.ok) {
      state.currencies = currencies.data;
      state.currencyError = null;
    } else {
      state.currencies = [];
      state.currencyError = currencies.error.code;
    }
    // The audit trail is an optional read: an older runtime without the route
    // must not turn the whole Administration page into an error.
    if (audit.ok) {
      state.audit = audit.data;
      state.auditError = null;
    } else {
      state.audit = [];
      state.auditError = audit.error.code;
    }
    // The definition register is optional for the same reason as the audit
    // trail: an older runtime without the versioned definition route must not
    // blank the rest of the Administration page.
    if (udfs.ok) {
      state.udfs = udfs.data;
      state.udfError = null;
    } else {
      state.udfs = [];
      state.udfError = udfs.error.code;
    }
    // Security profiles are optional for the same reason: a runtime without
    // migration step 31 must still open Preferences.
    if (security.ok) {
      state.security = security.data;
      state.securityError = null;
    } else {
      state.security = null;
      state.securityError = security.error.code;
    }
    // Users is optional for the same reason: a runtime without migration step 32
    // must still open Preferences instead of blanking the whole page.
    if (users.ok) {
      state.users = users.data;
      state.usersError = null;
      selectUserFromList();
    } else {
      state.users = null;
      state.usersError = users.error.code;
    }
    if (userProfiles.ok) {
      state.userGlobalProfiles = userProfiles.data.profiles.filter(
        (profile) => profile.scope === "global",
      );
    }
    // Consent notices are optional for the same reason: a database that has not
    // run migration step 36 has no register, and Administration must still open.
    if (consentNotices.ok) {
      state.consentNotices = consentNotices.data;
      state.consentError = null;
      primeConsentDraft();
    } else {
      state.consentNotices = [];
      state.consentError = consentNotices.error.code;
    }
    // The site list is optional for the same reason: a runtime that predates the tab has
    // no route to read, and Administration must still open on Preferences rather than
    // blank the page.
    applyExceptionSites(exceptionSites);
    const failure = [prefs, matrix, dictionaries, periods].find((result) => !result.ok);
    if (failure && !failure.ok) {
      state.status = "error";
      state.errorCode = failure.error.code;
    } else {
      state.status = "loaded";
      state.errorCode = null;
    }
    // A menu command can open the page straight on Admin Categories, so the
    // tab is read here as well as when it is clicked.
    // A menu command can open the dialog straight on the organization's row, so its read
    // happens here as well as on the click - the same rule as Admin Categories above.
    if (state.tab === "application-preferences") await ensureApplicationPreferences();
    if (state.tab === "categories") await loadCategories();
    if (state.tab === "currencies") await refreshConversion();
    if (state.tab === "consent-status") await showConsentAcceptance(state.consentAcceptanceType);
    // The same tab shows the administrator their own answer, because p.112 keeps it
    // on the user's Personal Information tab; a register that could not be read has
    // no gate to read either.
    if (state.tab === "consent" && !state.consentError) await showMyConsent(state.consentSelected);
    render();
  }

  /**
   * Put a served site list into the tab, or record why it could not be read.
   *
   * The draft is reset from the served rows on every successful read, so a row the
   * administrator typed but did not save never survives a reload: the printed tab shows
   * the list, and a half-edited row that a later Save would write is not on it (D-607).
   */
  function applyExceptionSites(
    result: ApiResult<ExceptionSiteList>,
  ): void {
    if (result.ok) {
      state.exceptionSites = result.data;
      state.exceptionSitesError = null;
      state.exceptionSiteDraft = result.data.sites.map((row) => ({ ...row }));
      state.exceptionSiteEditing = null;
      state.exceptionSiteSelected = null;
    } else {
      state.exceptionSites = null;
      state.exceptionSitesError = result.error.code;
    }
  }

  /** Re-read the tab after a write, so what shows is what the server stored. */
  async function reloadExceptionSites(): Promise<void> {
    applyExceptionSites(await loadExceptionSites(transport, context));
    render();
  }

  /**
   * The served rows in the order the list shows them.
   *
   * "Site list: Displays a sortable list of sites" (ch. 14 printed p. 62) is a property of
   * the list on screen, and the same page gives no rule that sorting changes what is
   * stored, so this maps the draft to display positions and nothing writes through it.
   * Positions are the draft index, which keeps a selection or an open editor on its row
   * while the order changes under it.
   */
  function exceptionSiteOrder(): number[] {
    const indexes = state.exceptionSiteDraft.map((_, index) => index);
    if (state.exceptionSiteSort === "none") return indexes;
    const direction = state.exceptionSiteSort === "asc" ? 1 : -1;
    return indexes.sort((left, right) => {
      const a = (state.exceptionSiteDraft[left]?.template ?? "").toLowerCase();
      const b = (state.exceptionSiteDraft[right]?.template ?? "").toLowerCase();
      // Two rows that differ only in case or trailing blanks keep their stored order,
      // which is the list the administrator built (p. 4).
      return a === b ? left - right : a < b ? -direction : direction;
    });
  }

  /**
   * The Exception Site List tab: the four controls ch. 14 printed p. 62 names, and nothing
   * more.
   *
   * That page gives a checkbox ("Marked websites are launchable by users"), a site list
   * ("Displays a sortable list of sites you want to allow users to be able to launch",
   * with "You can edit a website in this list by double clicking on it"), "Add: Select to
   * add a website to the list" and "Delete: Removes the selected website"; ch. 12 printed
   * p. 4 gives the steps that use them and the rules a typed template is refused against.
   * No search box, filter or launchability checker is rendered here because no printed
   * page gives one for this tab.
   */
  function renderExceptionSites(): string {
    if (state.exceptionSitesError && !state.exceptionSites) {
      return `<p class="cp-register-notice" role="alert">${escapeHtml(
        say(
          `The Exception Site List could not be read (${state.exceptionSitesError}).`,
          `فهرست استثنای وب‌گاه خوانده نشد (${state.exceptionSitesError}).`,
        ),
      )}</p>`;
    }
    const disabled = canAdmin ? "" : "disabled";
    const draft = state.exceptionSiteDraft;
    const rows = exceptionSiteOrder()
      .map((index) => {
        const row = draft[index];
        if (!row) return "";
        const editing = state.exceptionSiteEditing === index;
        const selected = state.exceptionSiteSelected === index;
        const cell = editing
          ? `<input name="admin-site-template" data-admin-site-template="${index}" value="${escapeHtml(row.template)}" placeholder="https://www.example.com/document" size="40" autofocus>`
          : `<code data-admin-site-template-text="${index}">${escapeHtml(row.template)}</code>`;
        return `<tr data-admin-site-row="${index}" data-admin-site-selected="${selected}" class="${selected ? "is-selected" : ""}">
      <td class="cp-admin-site-check"><input type="checkbox" name="admin-site-mark" data-admin-site-mark="${index}" ${row.isLaunchable ? "checked" : ""} ${disabled} aria-label="${escapeHtml(say("Launchable", "قابل اجرا"))}"></td>
      <td>${cell}</td>
      <td>${row.isLaunchable ? escapeHtml(say("Launchable", "قابل اجرا")) : escapeHtml(say("Listed, not launchable", "فهرست‌شده، غیرقابل اجرا"))}</td>
    </tr>`;
      })
      .join("");
    const schemes = state.exceptionSites?.schemes ?? [];
    const meta = state.exceptionSites
      ? `${say("Revision", "نسخه")} ${state.exceptionSites.revision}`
      : say("No site list has been read", "فهرست وب‌گاهی خوانده نشده است");
    return `<div class="cp-register-filters">
      ${canAdmin ? `<button type="button" data-admin-action="add-site" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Add", "افزودن"))}</button>` : ""}
      ${canAdmin ? `<button type="button" data-admin-action="delete-site" ${state.exceptionSiteSelected === null ? "disabled" : ""} ${state.busy ? "disabled" : ""}>${escapeHtml(say("Delete", "حذف"))}</button>` : ""}
      <button type="button" data-admin-action="sort-sites">${escapeHtml(say("Sort by site", "مرتب‌سازی بر پایهٔ وب‌گاه"))}</button>
      ${canAdmin ? `<button type="button" data-admin-action="save-sites" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save site list", "ذخیرهٔ فهرست وب‌گاه"))}</button>` : ""}
      <span data-admin-sites-meta>${escapeHtml(meta)}</span>
    </div>
    <div class="cp-table-scroll"><table class="cp-register-table" data-admin-sites><thead><tr><th>${escapeHtml(say("Launchable", "قابل اجرا"))}</th><th>${escapeHtml(say("Site", "وب‌گاه"))}</th><th>${escapeHtml(say("State", "وضعیت"))}</th></tr></thead><tbody>${rows || `<tr><td colspan="3">${escapeHtml(say("No website is listed. Click Add and enter the website (p. 4).", "هیچ وب‌گاهی فهرست نشده است. با Add یک وب‌گاه وارد کنید (ص ۴)."))}</td></tr>`}</tbody></table></div>
    <p class="cp-register-notice" data-admin-sites-hint>${escapeHtml(
      say(
        `A template must begin with ${schemes.length ? schemes.join(" ") : "one of the site schemes the server names"}; a path cannot hold a space, so use %20 for one; wildcards such as https://* are allowed. Marked websites are launchable by users, and a marked wildcard overrides an unmarked match (p. 4, p. 62).`,
        `قالب وب‌گاه باید با ${schemes.length ? schemes.join(" ") : "یکی از قالب‌هایی که سرور می‌شناسد"} آغاز شود؛ مسیر نمی‌تواند فاصله داشته باشد و به‌جای آن %20 می‌آید؛ کاراکتر * مجاز است. وب‌گاه علامت‌دار برای کاربران قابل اجرا است و یک الگوی ستاره‌دار علامت‌دار بر مورد علامت‌نخورده غلبه می‌کند (ص ۴، ۶۲).`,
      ),
    )}</p>
    <p class="cp-register-notice">${escapeHtml(
      say(
        "Double-click a website to edit it, and select a row before Delete. Saving writes the list under its revision; Launch and Copy on a website come from this list (p. 4).",
        "با دوباره‌زشدن روی یک وب‌گاه آن را ویرایش کنید و پیش از Delete یک ردیف را انتخاب کنید. ذخیره، فهرست را با نسخهٔ خودش می‌نویسد؛ اجرا و کپی وب‌گاه از همین فهرست می‌آید (ص ۴).",
      ),
    )}</p>`;
  }

  /**
   * Put the selected notice's stored text and checkbox into the form.
   *
   * The revision travels with it because ch.12 printed p.2 edits one type at a
   * time, and the store refuses a save that was built on a superseded row.
   */
  function primeConsentDraft(): void {
    const selected =
      state.consentNotices.find((row) => row.consentType === state.consentSelected)
      ?? state.consentNotices[0];
    if (!selected) return;
    state.consentSelected = selected.consentType;
    state.consentDraft = {
      consentType: selected.consentType,
      message: selected.message,
      isEnabled: selected.isEnabled,
    };
  }

  /** Read the Consent Type list back after a write, so the tab shows stored rows. */
  async function reloadConsentNotices(): Promise<void> {
    const result = await loadConsentNotices(transport, context);
    if (result.ok) {
      state.consentNotices = result.data;
      state.consentError = null;
      primeConsentDraft();
    } else {
      state.consentError = result.error.code;
    }
    render();
  }

  /** Read the Status of User Acceptance grid of one consent notice type (p.3). */
  async function showConsentAcceptance(consentType: string): Promise<void> {
    state.consentAcceptanceType = consentType;
    const result = await loadConsentAcceptance(transport, context, consentType);
    if (result.ok) {
      state.consentAcceptance = result.data;
      state.consentAcceptanceError = null;
    } else {
      state.consentAcceptance = null;
      state.consentAcceptanceError = result.error.code;
    }
  }

  /** Read the user's own answer for one type, the way p.112 shows it. */
  async function showMyConsent(consentType: string): Promise<void> {
    const result = await loadConsentStatus(transport, context, consentType);
    if (result.ok) {
      state.consentMine = result.data;
      state.consentMineError = null;
    } else {
      state.consentMine = null;
      state.consentMineError = result.error.code;
    }
  }

  async function reloadDictionaries(): Promise<void> {
    const result = await loadDictionaries(transport, context, state.filters);
    if (result.ok) {
      state.entries = result.data.entries;
      state.codes = result.data.codes;
    } else {
      notice("error", `${say("Dictionaries were not read", "فهرست‌ها خوانده نشد")} (${result.error.code})`);
    }
    render();
  }

  /**
   * Re-read the §6 p.52 conversion for the amount typed in the dialog.
   *
   * The arithmetic is the server's, so the dialog shows the number an amount
   * really displays and stores as instead of a client-side approximation. An
   * amount the server refuses just leaves the previous answer out.
   */
  async function refreshConversion(): Promise<void> {
    if (state.currencyError) {
      state.currencyConversion = null;
      return;
    }
    const result = await convertAmount(transport, context, state.currencyPreviewAmount);
    state.currencyConversion = result.ok ? result.data : null;
  }

  /**
   * Re-read §6 after a write.
   *
   * The base row can be re-keyed and a delete can clear the display choice, so
   * both the table and the preferences come back from the server rather than
   * being patched locally.
   */
  async function reloadCurrencies(): Promise<void> {
    const result = await loadCurrencies(transport, context);
    if (result.ok) {
      state.currencies = result.data;
      state.currencyError = null;
    } else {
      state.currencies = [];
      state.currencyError = result.error.code;
    }
    const prefs = await loadPreferences(transport, context);
    if (prefs.ok) {
      state.preferences = prefs.data;
      preferenceDraft = inputFrom(prefs.data);
    }
    await refreshConversion();
    render();
  }

  /**
   * Which grid read is still the newest one issued.
   *
   * Measured by row 96's witness: two Adds in a row painted the second value and then
   * lost it, because the first Add's reload answered after the second Add's, and the
   * older answer carried only the first value. The tab code cannot catch that - both
   * reads are for the same tab - so every read takes a number and an answer that a
   * newer read has superseded is dropped.
   */
  let categoryRead = 0;

  /**
   * Read the Admin Categories tabs and the selected grid.
   *
   * Like the audit trail this is an optional read: a runtime without the
   * versioned categories routes must still render the rest of the page and say
   * which contract is missing.
   */
  async function loadCategories(): Promise<void> {
    const tabs = await loadCategoryTabs(transport, context);
    if (!tabs.ok) {
      state.categories = [];
      state.categoryGrid = null;
      state.categoryError = tabs.error.code;
      render();
      return;
    }
    state.categories = tabs.data;
    state.categoryError = null;
    if (!tabs.data.some((tab) => tab.code === state.categoryCode)) {
      state.categoryCode = tabs.data[0]?.code ?? "";
    }
    await loadCategoryGrid();
  }

  async function loadCategoryGrid(): Promise<void> {
    const code = state.categoryCode;
    const token = (categoryRead += 1);
    if (!code) {
      state.categoryGrid = null;
      render();
      return;
    }
    const grid = await loadAdminCategoryGrid(
      transport,
      context,
      code,
      state.categorySearch,
    );
    if (state.categoryCode !== code || token !== categoryRead) {
      // Two things can make this answer stale, and the tab code alone cannot see the
      // second: the operator switched tabs while the read was in flight, or a newer read
      // of this very tab was already issued - which is what a second Add does, because the
      // save handler releases `busy` and paints its notice before it reloads. Painting
      // either answer would show another category's values, or an earlier moment's, under
      // the selected tab (§5 p.43).
      return;
    }
    if (grid.ok && grid.data.tab.code !== code) {
      state.categoryGrid = null;
      state.categoryError = GRID_ERROR;
    } else if (grid.ok) {
      state.categoryGrid = grid.data;
      state.categoryError = null;
    } else {
      state.categoryGrid = null;
      state.categoryError = grid.error.code;
    }
    render();
  }

  /** Run one confirmed delete and report what the server removed with it. */
  async function removeCategoryValue(
    entryId: string,
    revision: number,
    options: { cascadeChildren?: boolean; confirmInUse?: boolean },
  ): Promise<void> {
    if (!state.categoryCode) return;
    state.busy = true;
    render();
    const result = await deleteCategoryValue(
      transport,
      context,
      { dictionaryCode: state.categoryCode, entryId, revision },
      options,
    );
    state.busy = false;
    if (!result.ok) {
      if (result.error.code === "ADMIN_DICTIONARY_HAS_CHILDREN") {
        state.pendingDelete = {
          entryId,
          label: entryId,
          reason: "children",
        };
      } else if (result.error.code === "ADMIN_DICTIONARY_IN_USE") {
        state.pendingDelete = { entryId, label: entryId, reason: "in_use" };
      }
      notice(
        "error",
        `${say("The value was not deleted", "مقدار حذف نشد")} (${result.error.code})`,
      );
      render();
      return;
    }
    const extras: string[] = [];
    if (result.data.childrenRemoved.length) {
      extras.push(
        `${result.data.childrenRemoved.length} ${say("children removed", "زیرمجموعه حذف شد")}`,
      );
    }
    for (const [label, count] of Object.entries(result.data.detachedAssignments)) {
      if (count) extras.push(`${count} ${say(`${label} detached`, `${label} جدا شد`)}`);
    }
    notice(
      "ok",
      `${say("Category value deleted.", "مقدار دسته حذف شد.")}${extras.length ? ` (${extras.join(", ")})` : ""}`,
    );
    await loadCategoryGrid();
  }

  /**
   * §5 p.50: the notebook columns live in the grid, so marking a checkbox
   * writes the entry it belongs to instead of a separate settings form.
   */
  async function persistCategoryAttribute(input: HTMLInputElement): Promise<void> {
    const entryId = input.dataset.adminCatEntry ?? "";
    const attribute = input.dataset.attrName ?? "";
    const revision = Number(input.dataset.attrRevision ?? "0");
    const row = state.categoryGrid?.rows.find((item) => item.entryId === entryId);
    if (!row || !state.categoryCode || !attribute) return;
    state.busy = true;
    render();
    const result = await saveDictionary(
      transport,
      context,
      {
        dictionaryCode: state.categoryCode as AdminDictionaryCode,
        entryId,
        label: row.label,
        sequence: row.sequence,
        isActive: row.isActive,
        parentEntryId: row.parentEntryId,
        attributes: { ...row.attributes, [attribute]: input.checked },
      },
      revision,
    );
    state.busy = false;
    if (!result.ok) {
      notice(
        "error",
        `${say("The notebook column was not saved", "ستون دفترچه ذخیره نشد")} (${result.error.code})`,
      );
    } else {
      notice("ok", say("Notebook columns saved.", "ستون‌های دفترچه ذخیره شد."));
    }
    await loadCategoryGrid();
  }

  async function reloadUdfs(): Promise<void> {    const result = await loadUdfDefinitions(transport, context, state.udfSubjectArea);
    if (result.ok) {
      state.udfs = result.data;
      state.udfError = null;
    } else {
      state.udfs = [];
      state.udfError = result.error.code;
      notice("error", `${say("User-defined fields were not read", "فیلدهای سفارشی خوانده نشد")} (${result.error.code})`);
    }
    render();
  }

  /**
   * Ch.14: the Add button opens on the day after the calendar's last period end.
   * The create form is re-primed whenever the register is (re)read, but a draft
   * someone is already typing into, or a stored period open for its name, is left
   * alone.
   */
  function primePeriodDraft(): void {
    if (state.periodEditingId !== null) return;
    const draft = state.periodDraft;
    if (draft.periodId || draft.name || draft.startDate || draft.endDate) return;
    state.periodDraft = nextPeriodDraft(state.periods);
  }

  async function reloadPeriods(): Promise<void> {
    const result = await loadFinancialPeriods(transport, context);
    if (result.ok) {
      state.periods = result.data;
      // A period that is no longer in the register cannot stay selected for the next
      // Delete command, which the server would refuse as P6_FINANCIAL_PERIOD_NOT_FOUND.
      const stored = new Set(result.data.map((period) => period.periodId));
      state.periodSelected = state.periodSelected.filter((id) => stored.has(id));
      primePeriodDraft();
    } else {
      notice("error", `${say("Financial periods were not read", "دوره‌های مالی خوانده نشد")} (${result.error.code})`);
    }
    render();
  }

  /**
   * One server answer, two things the window shows: the organization's calendar
   * register and the calendar this project actually uses (its Ch.14 assignment, or the
   * p.21 default when it has none). A row that is no longer stored cannot stay open in
   * the form or selected in the Assign dialog.
   */
  function applyCalendarRegister(
    result: ApiResult<FinancialPeriodCalendarRegister>,
  ): void {
    if (!result.ok) {
      state.calendars = [];
      state.calendarDefaultId = null;
      state.calendarInForceId = null;
      state.calendarAssigned = false;
      state.calendarError = result.error.code;
      return;
    }
    state.calendars = result.data.calendars;
    state.calendarDefaultId = result.data.defaultCalendarId;
    state.calendarInForceId = result.data.inForceCalendarId;
    state.calendarAssigned = result.data.assigned;
    state.calendarError = null;
    const stored = new Set(result.data.calendars.map((item) => item.calendarId));
    if (state.calendarEditingId !== null && !stored.has(state.calendarEditingId)) {
      state.calendarEditingId = null;
      state.calendarMode = "browse";
      state.calendarDraft = defaultCalendarDraft();
    }
    if (state.calendarPickedId !== null && !stored.has(state.calendarPickedId)) {
      state.calendarPickedId = null;
    }
  }

  async function reloadCalendars(): Promise<void> {
    applyCalendarRegister(await loadFinancialPeriodCalendars(transport, context));
    render();
  }

  /** p. 74: the account list the window shows is always the server's answer. */
  /**
   * Read the Project Access tab for one account (pp. 59, 75).
   *
   * Optional for the same reason the rest of the window is: a runtime without the
   * route must keep showing the users list and say why the tab is empty.
   */
  async function loadProjectAccess(userId: string | null): Promise<void> {
    if (!userId) {
      state.projectAccess = null;
      state.projectAccessError = null;
      return;
    }
    const result = await loadUserProjectAccess(transport, context, userId);
    if (result.ok) {
      state.projectAccess = result.data;
      state.projectAccessError = null;
      if (!state.assignProfileId) {
        state.assignProfileId =
          state.userProjectProfiles.find((profile) => profile.isDefault)?.profileId ??
          state.userProjectProfiles[0]?.profileId ??
          "";
      }
    } else {
      state.projectAccess = null;
      state.projectAccessError = result.error.code;
    }
    render();
  }

  /** p. 77, step 4: the Assign dialog offers "an existing project security profile". */
  async function ensureProjectProfiles(): Promise<void> {
    if (state.userProjectProfiles.length) return;
    const result = await loadSecurityProfiles(transport, context, "project");
    if (result.ok) {
      state.userProjectProfiles = result.data.profiles.filter(
        (profile) => profile.scope === "project",
      );
    }
  }

  /** The hierarchy behind the picker (pp. 59, 79). Read once per open window. */
  async function ensureResourceChoices(): Promise<void> {
    if (state.resourceChoices) return;
    const result = await loadResourceDictionary(transport, context);
    if (result.ok) {
      state.resourceChoices = [...result.data];
      state.resourceChoicesError = null;
    } else {
      state.resourceChoices = [];
      state.resourceChoicesError = result.error.code;
    }
  }

  function selectUserFromList(): void {
    const listed =
      state.users?.users.find((user) => user.userId === state.userSelected) ??
      state.users?.users[0];
    if (!listed) {
      state.userSelected = null;
      if (state.userMode !== "create") state.userDraft = defaultUserDraft();
      return;
    }
    state.userSelected = listed.userId;
    if (state.userMode !== "create") {
      state.userDraft = userDraftOf(listed, state.users?.modules.map((module) => module.key) ?? []);
    }
  }

  async function reloadUsers(): Promise<void> {
    const [result, profiles] = await Promise.all([
      loadUsers(transport, context, state.userFilters),
      loadSecurityProfiles(transport, context, "global"),
    ]);
    if (profiles.ok) {
      state.userGlobalProfiles = profiles.data.profiles.filter(
        (profile) => profile.scope === "global",
      );
    }
    if (result.ok) {
      state.users = result.data;
      state.usersError = null;
      selectUserFromList();
    } else {
      state.users = null;
      state.usersError = result.error.code;
      notice(
        "error",
        `${say("Users were not read", "کاربران خوانده نشد")} (${result.error.code})`,
      );
    }
    // The tab belongs to the selected account, so every list reload re-reads it: a
    // save, an Assign/Remove and a delete all move that selection.
    void loadProjectAccess(state.userSelected);
    render();
  }

  /** Re-read the profile list; the server's answer is the only source here. */
  async function reloadSecurity(): Promise<void> {
    const result = await loadSecurityProfiles(transport, context, state.securityScope);
    if (result.ok) {
      state.security = result.data;
      state.securityError = null;
      // Keep the draft on the profile the dialog actually shows, so an unsaved
      // selection is replaced by the stored one after a reload instead of
      // drifting onto a different profile.
      if (state.securityMode !== "create") {
        const shown =
          result.data.profiles.find(
            (profile) => profile.profileId === state.securityDraft.profileId,
          ) ?? result.data.profiles[0];
        if (shown) state.securityDraft = securityDraftOf(shown);
      }
    } else {
      state.security = null;
      state.securityError = result.error.code;
      notice("error", `${say("Security profiles were not read", "پروفایل‌های امنیتی خوانده نشد")} (${result.error.code})`);
    }
    render();
  }

  function renderTabs(): string {
    const tabs: Array<[AdminTab, string, string]> = [
      ["preferences", "Preferences", "ترجیحات"],
      // ch. 12 printed p. 3 of 49 opens the same dialog on the organization's row: "Your organization
      // can define a series of application-wide parameters and values that apply to all projects", and
      // "Application administrators use the Admin Preferences dialog box to establish default settings."
      // CUBI stores that as one more row of `project_administration_preferences` under the reserved id,
      // so the printed half of the dialog is one more tab here rather than a second window.
      ["application-preferences", "Application-Wide Defaults", "تنظیمات سراسری سازمان"],
      ["industry", "Industry", "حوزهٔ فعالیت"],
      // ch. 12 printed pp. 6-7 documents these three tabs of the same Admin Preferences dialog, and
      // ch. 14 printed pp. 44-45, 87 and 173 defines their fields; one tab per printed tab.
      ["data-limits", "Data Limits", "محدودیت داده"],
      ["id-lengths", "ID Lengths", "طول شناسه‌ها"],
      ["time-periods", "Time Periods", "دوره‌های زمانی"],
      ["exception-sites", "Exception Site List", "فهرست استثنای وب‌گاه"],
      ["categories", "Admin Categories", "دسته‌های مدیریتی"],
      ["dictionaries", "Dictionaries", "فهرست‌ها"],
      ["currencies", "Currencies", "ارزها"],
      ["udfs", "User Defined Fields", "فیلدهای سفارشی"],
      ["users", "Users", "کاربران"],
      ["security", "Security Profiles", "پروفایل‌های امنیتی"],
      ["matrix", "Permission Matrix", "ماتریس دسترسی"],
      ["calendars", "Financial Period Calendars", "تقویم‌های دورهٔ مالی"],
      ["periods", "Financial Periods", "دوره‌های مالی"],
      ["consent", "Consent Notice", "اعلام رضایت"],
      ["consent-status", "Status of User Acceptance", "وضعیت پذیرش کاربران"],
      ["audit", "Audit History", "تاریخچهٔ ممیزی"],
    ];
    return `<div class="cp-register-tabs" role="tablist">${tabs
      .map(
        ([key, en, fa]) =>
          `<button type="button" role="tab" data-admin-tab="${key}" aria-selected="${state.tab === key}" class="${state.tab === key ? "is-active" : ""}">${escapeHtml(say(en, fa))}</button>`,
      )
      .join("")}</div>`;
  }

  /**
   * The Options-tab note under the field. It states the effect the route really has
   * (an upload of a listed type is refused with INVALID_DOCUMENT_TYPE) and carries the
   * printed limit from the same page: "This is not intended to replace robust virus
   * checking software and procedures." (ch. 12 printed p. 3, ch. 14 printed p. 108;
   * Decision Register D-606.)
   */
  function documentTypesNotice(listedTypes: string[]): string {
    const recommended = RECOMMENDED_INVALID_DOCUMENT_TYPES.join(", ");
    return listedTypes.length
      ? say(
          `Document security: uploads of ${listedTypes.join(", ")} are refused (p. 3, p. 108). Oracle recommends at least ${recommended}. The list blocks the upload only; it is not a replacement for virus checking (p. 3).`,
          `امنیت سند: بارگذاری ${listedTypes.join("، ")} رد می‌شود (ص ۳، ۱۰۸). اوراکل حداقل ${recommended} را پیشنهاد می‌کند. این فهرست فقط بارگذاری را می‌بندد و جای بررسی ضدویروس را نمی‌گیرد (ص ۳).`,
        )
      : say(
          `Document security: no file type is listed, so the Options tab blocks no upload. Oracle recommends at least ${recommended} (p. 3). The list blocks the upload only; it is not a replacement for virus checking (p. 3).`,
          `امنیت سند: هیچ نوع فایلی فهرست نشده، پس تب Options بارگذاری را نمی‌بندد. اوراکل حداقل ${recommended} را پیشنهاد می‌کند (ص ۳). این فهرست فقط بارگذاری را می‌بندد و جای بررسی ضدویروس را نمی‌گیرد (ص ۳).`,
        );
  }

  /**
   * The note under the Options tab's "Select summarization periods" section. It states what the
   * stored marks make the next Tools, Summarize run do, in the printed page's own terms: p. 9 names
   * the two interval fields, and p. 10 gives the three consequences a reader can act on — both
   * marks lengthen the job, a cleared box leaves the spreads standing ("you must remove them
   * manually"), and a marked financial box with no financial period calendars defined stores nothing.
   */
  function summarizePeriodsNotice(section: SummarizePeriodsSection): string {
    const widths = `WBS Level ${section.wbsInterval}, Resource/Role Assignment Level ${section.resourceInterval}`;
    if (!section.byCalendar && !section.byFinancialPeriod) {
      return say(
        "Neither box is marked, so a summarize run stores no resource spreads at all; the rollup is still saved, and spreads already in the register are not removed (ch. 11 p. 10).",
        "هیچ‌یک از دو گزینه علامت ندارد، پس اجرای Summarize هیچ spread منابعی ذخیره نمی‌کند؛ همان جمع‌بندی ذخیره می‌شود و spreadهای پیشین هم پاک نمی‌شوند (باب ۱۱، ص ۱۰).",
      );
    }
    if (section.byCalendar && section.byFinancialPeriod) {
      return say(
        `Both boxes are marked, so one run stores the spreads twice over and "the runtime of summarizer jobs will increase" (ch. 11 p. 10). Calendar widths: ${widths}; financial buckets take the Financial Periods dictionary's own periods.`,
        `هر دو گزینه علامت دارد، پس یک اجرا spreadها را دوباره ذخیره می‌کند و «مدت اجرای کارهای summarizer افزایش می‌یابد» (باب ۱۱، ص ۱۰). پهنای تقویمی: ${widths}؛ سطل‌های مالی از خودِ دوره‌های «Financial Periods» می‌آیند.`,
      );
    }
    if (section.byCalendar) {
      return say(
        `By calendar stores summarized activity data and summarized resource data at two widths — ${widths} (ch. 11 p. 9). Clearing the box later leaves these spreads standing; they must be removed manually (p. 10).`,
        `گزینهٔ «بر اساس تقویم» دادهٔ خلاصه‌شدهٔ فعالیت و منبع را در دو پهنا ذخیره می‌کند — ${widths} (باب ۱۱، ص ۹). اگر بعداً این گزینه را بردارید، همین spreadها سر جایشان می‌مانند و باید دستی حذف شوند (ص ۱۰).`,
      );
    }
    return say(
      "By financial period stores the spreads in the periods of the Financial Periods dictionary (ch. 14 p. 108). If no financial period calendars are defined the box stays selectable but data is not summarized by financial period (ch. 11 p. 10); the run removes no spread it did not store, which the same page states for the calendar box and this build applies to both boxes.",
      "گزینهٔ «بر اساس دورهٔ مالی» spreadها را در دوره‌های همان دورهٔ منتشرشدهٔ مالی ذخیره می‌کند (باب ۱۴، ص ۱۰۸). اگر هیچ تقویم دورهٔ مالی تعریف نشده باشد این گزینه قابل انتخاب می‌ماند ولی داده به تفکیک دورهٔ مالی خلاصه نمی‌شود (باب ۱۱، ص ۱۰)؛ اجرای خلاصه‌سازی هیچ spread ذخیره‌نشده را حذف نمی‌کند — همان صفحه این را برای گزینهٔ تقویم می‌گوید و این نسخه آن را به هر دو گزینه اعمال می‌کند.",
    );
  }

  /**
   * The note under the Earned Value tab. It states what the three stored answers make the
   * next measurement do, in the printed page's own terms: a technique is a default under a
   * WBS setting or an activity's own answer (p. 57: "default settings"), the PF field exists
   * only for "PF =" ("If you choose this option, type a factor in the PF field."), and the
   * calculation mode chooses the series and the dates, which G57530-01 printed p. 5 splits:
   * "The current dates options use the Start/Finish dates for an activity or resource
   * assignment."
   */
  function earnedValueNotice(section: EarnedValueSection): string {
    const mode = EV_CHOICE_LABELS[section.calculationMode];
    const modeLabel = mode ? say(mode.en, mode.fa) : section.calculationMode;
    if (section.etcTechnique === "USER_PF" && !section.performanceFactor) {
      return say(
        "PF = is chosen with no factor typed, so saving this tab is refused: p. 57 says " +
          "\"If you choose this option, type a factor in the PF field.\"",
        "گزینهٔ «PF =» با PF خالی انتخاب شده، پس ذخیرهٔ این زبانه رد می‌شود: " +
          "در صفحهٔ ۵۷ آمده «اگر این گزینه را انتخاب کردید، یک ضریب در فیلد PF تایپ کنید.»",
      );
    }
    if (section.calculationMode === "BASELINE_AT_COMPLETION_CURRENT_DATES") {
      return say(
        `${modeLabel}: the row's Budget at Completion is spread across its own current dates, "` +
          "so a period bucket or resource curve is not read as the planned series here. An " +
          "activity with no progressed window is still measured on its baseline window (p. 57).",
        `${modeLabel}: بودجهٔ در نقطهٔ پایان سطر روی تاریخ‌های فعلی همان فعالیت پخش می‌شود، ` +
          "پس در این حالت bucket دوره‌ای یا منحنی منبع به‌جای سری برنامه‌ای خوانده نمی‌شود. " +
          "فعالیتی که پنجرهٔ پیشرفتهٔ کاملی ندارد همان پنجرهٔ خط پایه را نگه می‌دارد (ص ۵۷).",
      );
    }
    return say(
      `${modeLabel}: planned value keeps the row's own buckets or curve where it has them. ` +
        "The technique is the default a baseline capture stamps on its rows, under a WBS " +
        "setting or an activity's own answer, and the ETC method is what a measurement with no " +
        "explicit method divides by (ch. 14 p. 57, G57530-01 p. 5).",
      `${modeLabel}: ارزش برنامه‌ای در سطری که bucket یا منحنی دارد همان را نگه می‌دارد. ` +
        "تکنیک، پیش‌فرضی است که یک Capture روی سطرها می‌زند و پایین‌تر از تنظیم WBS یا پاسخ " +
        "خود فعالیت می‌نشیند؛ روش ETC هم ضریبی است که یک اندازه‌گیری بدون روش صریح از آن " +
        "استفاده می‌کند (ص ۵۷ فصل ۱۴، ص ۵ راهنمای G57530-01).",
    );
  }

  /**
   * The note under the Industry select. It restates the two columns of ch. 12 printed p. 9 for the
   * choice on screen, and carries the printed Note of the same page: "If you set the industry type and
   * later change it, the new industry setting is immediately effective for new users. However, the change
   * will not take effect for users who have logged in since it was last set." What the product really
   * does is stated rather than widened: the choice is stored on the preferences row and the server
   * answers with the two derived values, and no other CUBI surface reads them yet.
   */
  function industryNotice(choice: string, prefs: AdminPreferences): string {
    if (!choice) {
      return say(
        "No industry is set, so the server derives no terminology and no startup window (ch. 12 p. 9; D-612). Neither printed page gives a starting industry, so this is a decision, not a gap.",
        "هیچ حوزه‌ای انتخاب نشده، پس هیچ اصطلاحی و هیچ پنجرهٔ آغازینی مشتق نمی‌شود (باب ۱۲، ص ۹؛ D-612). هیچ‌یک از دو صفحهٔ چاپی حوزهٔ پیش‌فرض نمی‌دهد، پس این یک تصمیم است نه کاستی.",
      );
    }
    const printed = industryField(choice);
    const terminology = printed?.terminology ?? prefs.industryTerminology ?? choice;
    const startup = printed?.startupWindow ?? prefs.industryStartupWindow ?? choice;
    const terminologyLabel =
      terminology === "budgeted"
        ? say("Budgeted Units, Budgeted Cost, Original Duration", "واحدهای بودجه‌بندی‌شده، هزینهٔ بودجه‌بندی‌شده، مدت اصلی")
        : terminology === "planned"
          ? say("Planned Units, Planned Cost, Planned Duration", "واحدهای برنامه‌ریزی‌شده، هزینهٔ برنامه‌ریزی‌شده، مدت برنامه‌ریزی‌شده")
          : terminology;
    const startupLabel =
      startup === "activities"
        ? say("Activities window", "پنجرهٔ فعالیت‌ها")
        : startup === "projects"
          ? say("Projects window", "پنجرهٔ پروژه‌ها")
          : startup;
    return say(
      `p. 9 ties this choice to exactly two effects: terminology ${terminologyLabel}, default startup window ${startupLabel}. Changing it later is "immediately effective for new users" but not for users already logged in (p. 9 Note), and in this build the choice is stored on the preferences row and returned as the two derived values — no other surface reads them yet.`,
      `ص ۹ این انتخاب را تنها به دو اثر می‌بندد: اصطلاحات ${terminologyLabel} و پنجرهٔ پیش‌فرض آغازین ${startupLabel}. تغییر بعدی آن «برای کاربران تازه بی‌درنگ اثر می‌کند» ولی برای کسانی که پیش‌تر وارد شده‌اند نه (یادداشت ص ۹)؛ در این نسخه انتخاب در ردیف ترجیحات ذخیره می‌شود و به همان دو مقدار مشتق بازگردانده می‌شود — هنوز هیچ سطح دیگری آن را نمی‌خواند.`,
    );
  }

  /**
   * The Industry tab (ch. 12 printed p. 9 step 3 "Click the Industry tab", ch. 14 printed p. 91). The
   * dialog writes the same preferences row the Preferences tab does, so this form carries the same
   * `data-admin-preferences-form` marker and the same revision guard.
   */
  function renderIndustry(): string {
    const prefs = state.preferences;
    if (!prefs) {
      return `<p class="cp-register-notice" role="alert">${escapeHtml(say("Administration preferences are not available.", "ترجیحات مدیریت در دسترس نیست."))}</p>`;
    }
    const disabled = canAdmin ? "" : "disabled";
    const stored = preferenceDraft.industryType ?? prefs.industryType ?? "";
    // A stored value the printed four do not carry stays selectable, exactly as the starting day of week
    // does on the General tab: the tab must not silently rewrite what the store holds.
    const choices =
      stored === "" || industryField(stored)
        ? INDUSTRY_TYPE_FIELDS.map((field) => [field.value, field.en, field.fa] as const)
        : [...INDUSTRY_TYPE_FIELDS.map((field) => [field.value, field.en, field.fa] as const), [stored, stored, stored] as const];
    return `<form data-admin-preferences-form class="cp-expense-fields">
      <label class="cp-report-field"><span>${escapeHtml(say("Industry Type", "حوزهٔ فعالیت"))}</span><select name="admin-industry-type" data-admin-industry-type ${disabled}><option value="">${escapeHtml(say("Not set", "تنظیم نشده"))}</option>${choices
        .map(
          ([value, en, fa]) =>
            `<option value="${escapeHtml(value)}" ${stored === value ? "selected" : ""}>${escapeHtml(say(en, fa))}</option>`,
        )
        .join("")}</select></label>
      <div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save preferences", "ذخیره ترجیحات"))}</button>` : ""}<span data-admin-preferences-meta>${escapeHtml(say("Revision", "نسخه"))} ${prefs.revision}${prefs.updatedBy ? ` · ${escapeHtml(prefs.updatedBy)}` : ""}</span></div>
    </form>
    <p class="cp-register-notice" data-admin-industry-current>${escapeHtml(
      say(
        `Stored industry: ${prefs.industryType || say("not set", "تنظیم نشده")} · terminology ${prefs.industryTerminology ?? say("none derived", "هیچ")} · startup window ${prefs.industryStartupWindow ?? say("none derived", "هیچ")}`,
        `حوزهٔ ذخیره‌شده: ${prefs.industryType || say("تنظیم نشده", "تنظیم نشده")} · اصطلاحات ${prefs.industryTerminology ?? say("هیچ", "هیچ")} · پنجرهٔ آغازین ${prefs.industryStartupWindow ?? say("هیچ", "هیچ")}`,
      ),
    )}</p>
    <p class="cp-register-notice" data-admin-industry-hint>${escapeHtml(
      industryNotice(stored, prefs),
    )}</p>`;
  }

  /**
   * One numeric ceiling field, shared by the Data Limits and ID Lengths tabs.
   *
   * The field types digits only (the route refuses anything else with the field's own code), carries
   * the printed range as its placeholder, and is marked when the stored number sits outside that
   * range — a row the server accepted is shown as it is stored rather than rewritten by the client.
   */
  function limitFieldHtml(
    group: string,
    field: AdminLimitField,
    value: number | null,
  ): string {
    const bound = field.max === null
      ? say("no limit", "بدون سقف")
      : `${field.min}-${field.max}`;
    const outside =
      value !== null && (value < field.min || (field.max !== null && value > field.max));
    const width = field.max === null || field.max > 999 ? 6 : 4;
    return `<label class="cp-report-field"><span>${escapeHtml(say(field.en, field.fa))}</span><input name="admin-${group}-${field.key}" data-admin-limit="${group}" data-admin-limit-key="${field.key}" type="text" inputmode="numeric" maxlength="6" size="${width}" value="${value === null ? "" : String(value)}" placeholder="${escapeHtml(bound)}" ${outside ? 'data-admin-limit-outside="true" ' : ""}${canAdmin ? "" : "disabled"}></label>`;
  }

  /** The shared tail of the three tab forms: the same row, the same guard, the same revision. */
  function limitFormTail(): string {
    const prefs = state.preferences;
    return `<div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save preferences", "ذخیره ترجیحات"))}</button>` : ""}<span data-admin-preferences-meta>${escapeHtml(say("Revision", "نسخه"))} ${prefs ? prefs.revision : 0}</span></div>`;
  }

  /**
   * The ID Lengths tab (ch. 12 printed p. 6 "Define the maximum ID length", ch. 14 printed p. 87).
   *
   * The tab writes the same preferences row the Preferences tab does, so it carries the same
   * `data-admin-preferences-form` marker and revision guard.
   */
  function renderIdLengths(): string {
    const prefs = state.preferences;
    if (!prefs) {
      return `<p class="cp-register-notice" role="alert">${escapeHtml(say("Administration preferences are not available.", "ترجیحات مدیریت در دسترس نیست."))}</p>`;
    }
    const group = preferenceDraft.idLengths ?? prefs.idLengths;
    if (!group) {
      return limitUnavailable(say("ID Lengths", "طول شناسه‌ها"));
    }
    return `<form data-admin-preferences-form class="cp-expense-fields">
      ${ADMIN_ID_LENGTH_FIELDS.map((field) => limitFieldHtml("id-lengths", field, group[field.key] ?? null)).join("")}
      ${limitFormTail()}
    </form>
    <p class="cp-register-notice" data-admin-id-lengths-hint>${escapeHtml(
      say(
        "p. 87 bounds every field of this tab from 1 to 40, and p. 6 gives the same range in the procedure. CUBI enforces the stored maximum in the activity, WBS, resource, role, cost-account and OBS write paths, which answer a longer code with ADMIN_ID_LENGTH_OUT_OF_RANGE naming the field; the platform-owner account is exempt, so an over-long code there is a documented exception rather than a hole.",
        "ص ۸۷ هر خانهٔ این تب را از ۱ تا ۴۰ محدود می‌کند و ص ۶ همان بازه را در دستور کار می‌نویسد. کیوبی سقف ذخیره‌شده را در مسیرهای نوشتن فعالیت، WBS، منبع، نقش، حساب هزینه و OBS اعمال می‌کند و به کد بلندتر از آن با ADMIN_ID_LENGTH_OUT_OF_RANGE و نام همان خانه پاسخ می‌دهد؛ حساب مالک پلتفرم از این قاعده مستثناست، پس کد بلندتر در آنجا استثنای ثبت‌شده است نه شکاف.",
      ),
    )}</p>
    <p class="cp-register-notice">${escapeHtml(
      say(
        "p. 6 notes the maxima apply only when you add new elements or edit existing ones, so shortening a field here does not touch the codes already stored.",
        "یادداشت ص ۶ می‌گوید سقف‌ها تنها هنگام افزودن عنصر تازه یا ویرایش عنصر موجود اعمال می‌شوند؛ پس کوتاه‌کردن خانه‌ای در اینجا کدهای ذخیره‌شده را تغییر نمی‌دهد.",
      ),
    )}</p>`;
  }

  /** The Data Limits tab (ch. 12 printed p. 6, ch. 14 printed pp. 44-45). */
  function renderDataLimits(): string {
    const prefs = state.preferences;
    if (!prefs) {
      return `<p class="cp-register-notice" role="alert">${escapeHtml(say("Administration preferences are not available.", "ترجیحات مدیریت در دسترس نیست."))}</p>`;
    }
    const group = preferenceDraft.dataLimits ?? prefs.dataLimits;
    if (!group) {
      return limitUnavailable(say("Data Limits", "محدودیت داده"));
    }
    return `<form data-admin-preferences-form class="cp-expense-fields">
      ${ADMIN_DATA_LIMIT_FIELDS.map((field) => limitFieldHtml("data-limits", field, group[field.key] ?? null)).join("")}
      ${limitFormTail()}
    </form>
    <p class="cp-register-notice" data-admin-data-limits-hint>${escapeHtml(
      say(
        "pp. 44-45 print each ceiling in the field's own sentence: 1-50 for EPS/WBS, 1-25 for the nine other trees, 0-500 for activity codes per project, 1-50 for the baselines copied with a project, and no upper bound for baselines per project - so an empty ceiling there means the printed \"no limit\". CUBI refuses a level or total that passes the stored ceiling, naming the field, in the WBS, OBS, cost-account, resource, role, code and baseline APIs.",
        "صص ۴۴-۴۵ هر سقف را در جملهٔ همان خانه می‌نویسند: ۱-۵۰ برای EPS/WBS، ۱-۲۵ برای نه درخت دیگر، ۰-۵۰۰ برای کدهای فعالیت هر پروژه، ۱-۵۰ برای خط پایه‌های کپی‌شده با پروژه، و هیچ سقفی برای خط پایه‌های هر پروژه — پس خانهٔ خالی همان «بدون سقف» چاپی است. کیوبی سطح یا تعدادی را که از سقف ذخیره‌شده بگذرد رد می‌کند و نام خانه را می‌گوید؛ در مسیرهای WBS، OBS، حساب هزینه، منبع، نقش، کد و خط پایه.",
      ),
    )}</p>
    <p class="cp-register-notice" data-admin-data-limits-gap>${escapeHtml(
      say(
        "All thirteen reach a write. \"Maximum baselines copied with project\" has no project-copy operation in CUBI, so its ceiling binds the nearest write this build has - the copy-baselines step of creating a reflection, which refuses past it (src/construction_pm/scenario_api.py:917-944). The hierarchy ceilings take effect only when new elements are added or existing ones edited (p. 6 Note), and the five *Code tree maximum levels* fields measure the levels the General tab's code separator produces - with that field blank a code value is one level, which is the tab's own meaning rather than a gap here.",
        "هر سیزده خانه به یک نوشتار می‌رسد. «حداکثر خط پایهٔ کپی‌شده با پروژه» عملیات کپی‌پروژه در کیوبی ندارد، پس سقفش نزدیک‌ترین نوشتارِ موجود را محدود می‌کند: گام کپی خط پایه‌ها در ساخت بازتاب که گذر از آن را رد می‌کند (src/construction_pm/scenario_api.py:917-944). سقف‌های سلسله‌مراتب تنها هنگام افزودن یا ویرایش عنصر اثر می‌کنند (یادداشت ص ۶)، و پنج خانهٔ «حداکثر سطوح درخت کد» سطوحی را می‌سنجند که جداکنندهٔ کدِ برگهٔ General می‌سازد — تا آن خانه خالی است هر مقدار کد یک سطح است، و این معنای خودِ برگه است نه شکافِ اینجا.",
      ),
    )}</p>`;
  }

  /** The Time Periods tab (ch. 12 printed pp. 6-7, ch. 14 printed pp. 86 and 173). */
  function renderTimePeriods(): string {
    const prefs = state.preferences;
    if (!prefs) {
      return `<p class="cp-register-notice" role="alert">${escapeHtml(say("Administration preferences are not available.", "ترجیحات مدیریت در دسترس نیست."))}</p>`;
    }
    const section = preferenceDraft.timePeriods ?? prefs.timePeriods;
    if (!section) {
      return limitUnavailable(say("Time Periods", "دوره‌های زمانی"));
    }
    const marked = section.useAssignedCalendarHours;
    return `<form data-admin-preferences-form class="cp-expense-fields">
      <label class="cp-report-field"><input type="checkbox" name="admin-use-assigned-calendar" data-admin-use-assigned-calendar ${marked ? "checked" : ""} ${canAdmin ? "" : "disabled"}> ${escapeHtml(
        say(
          "Use assigned calendar to specify the number of work hours for each time period",
          "از تقویم انتساب‌شده برای تعیین ساعت کاری هر دورهٔ زمانی استفاده کن",
        ),
      )}</label>
      ${ADMIN_TIME_PERIOD_FIELDS.map((field) =>
        limitFieldHtml("time-periods", field, section.hours[field.key] ?? null),
      ).join("")}
      ${ADMIN_TIME_PERIOD_ABBREVIATIONS.map(
        (field) =>
          `<label class="cp-report-field"><span>${escapeHtml(say(field.en, field.fa))}</span><input name="admin-abbreviation-${field.key}" data-admin-abbreviation="${field.key}" type="text" maxlength="12" size="6" value="${escapeHtml(section.abbreviations[field.key] ?? "")}" ${canAdmin ? "" : "disabled"}></label>`,
      ).join("")}
      ${limitFormTail()}
    </form>
    <p class="cp-register-notice" data-admin-time-periods-hint>${escapeHtml(
      say(
        marked
          ? "p. 173 prints both modes: with the box marked, the Hours per Time Period settings of each activity's or resource's assigned calendar convert and store units and durations, and the four factors below are ignored. p. 86 gives them their ranges - 1-24, 1-168, 1-744 and 1-8784. CUBI reads the answer from this row in the schedule input composer, the persisted resource leveling resolver, the assignment, capacity and resource write paths."
          : "p. 173 prints both modes: with the box clear, the four factors typed here always convert and store units and durations. p. 86 gives them their ranges - 1-24, 1-168, 1-744 and 1-8784. CUBI reads the answer from this row in the schedule input composer, the persisted resource leveling resolver, the assignment, capacity and resource write paths.",
        marked
          ? "ص ۱۷۳ هر دو حالت را چاپ می‌کند: با جعبهٔ علامت‌زده، تبدیل و ذخیرهٔ واحدها و مدت‌ها با ساعت‌های تقویم انتساب‌شدهٔ هر فعالیت یا منبع انجام می‌شود و چهار عدد پایین نادیده می‌مانند. ص ۸۶ بازهٔ هر خانه را می‌دهد: ۱-۲۴، ۱-۱۶۸، ۱-۷۴۴ و ۱-۸۷۸۴. کیوبی همین پاسخ را از این ردیف در سازندهٔ ورودی زمان‌بندی، حل‌کنندهٔ سطح‌بندی منبع، و مسیرهای نوشتن انتساب، ظرفیت و منبع می‌خواند."
          : "ص ۱۷۳ هر دو حالت را چاپ می‌کند: با جعبهٔ خالی، چهار عدد اینجا همیشه واحدها و مدت‌ها را تبدیل و ذخیره می‌کنند. ص ۸۶ بازهٔ هر خانه را می‌دهد: ۱-۲۴، ۱-۱۶۸، ۱-۷۴۴ و ۱-۸۷۸۴. کیوبی همین پاسخ را از این ردیف در سازندهٔ ورودی زمان‌بندی، حل‌کنندهٔ سطح‌بندی منبع، و مسیرهای نوشتن انتساب، ظرفیت و منبع می‌خواند.",
      ),
    )}</p>
    <p class="cp-register-notice" data-admin-abbreviation-hint>${escapeHtml(
      say(
        "p. 173 asks for one abbreviation per increment «For each time period increment, specify the abbreviation you want to use when displaying time unit values»; the twelve-character guard on these five fields is CUBI's own storage limit, not a printed one. The stored abbreviations label time-unit values in the workspace's duration and unit cells (ADM-004c: workspace-formats.ts reads formats.timeAbbreviations, which main.ts fills from this row).",
        "ص ۱۷۳ برای هر دوره یک مخفف می‌خواهد: «برای هر دورهٔ زمانی مخففی را که می‌خواهید نمایش داده شود مشخص کنید». محدودیت دوازده‌نویسه‌ای روی این پنج خانه، نگهبان ذخیره‌سازی خودِ کیوبی است نه چاپ‌شده. مخفف‌های ذخیره‌شده برچسب واحدهای زمانی در خانه‌های مدت و واحد محیط کار را می‌سازند (ADM-004c: workspace-formats.ts از formats.timeAbbreviations می‌خواند و main.ts آن را از همین ردیف پر می‌کند).",
      ),
    )}</p>`;
  }

  /** A tab whose group the runtime never stored: the row is not written, and the reason is said. */
  function limitUnavailable(label: string): string {
    return `<p class="cp-register-notice" role="alert">${escapeHtml(
      say(
        `${label} are not stored by this runtime, so the tab writes nothing.`,
        `${label} در این نسخه ذخیره نمی‌شود، بنابراین این تب چیزی نمی‌نویسد.`,
      ),
    )}</p>`;
  }

  /**
   * The Options-tab Online Help pair (ch. 12 printed p. 8, ch. 14 printed p. 108).
   *
   * p. 108 makes the checkbox unreachable while the URL is blank — "If the P6 Professional Online
   * Help URL field is blank, this option is disabled and local help will always launch" — so the
   * dialog marks it disabled rather than letting an administrator type a combination the route then
   * refuses with INVALID_ADMIN_ONLINE_HELP. The printed default URL arrives as the placeholder, not
   * as a value typed into an empty field: a blank URL is p. 8's decision, not an oversight.
   */
  function onlineHelpFieldsHtml(
    prefs: AdminPreferences,
    disabled: string,
  ): string {
    const stored = preferenceDraft.onlineHelpUrl ?? prefs.onlineHelpUrl ?? "";
    const f1 = preferenceDraft.onlineHelpF1Enabled ?? prefs.onlineHelpF1Enabled ?? false;
    const unreachable = stored.trim() === "";
    return `<label class="cp-report-field"><span>${escapeHtml(
      say("P6 Professional Online Help URL", "نشانی راهنمای آنلاین"),
    )}</span><input name="admin-online-help-url" data-admin-online-help-url type="text" size="34" maxlength="300" placeholder="${escapeHtml(
      ONLINE_HELP_DEFAULT_URL,
    )}" value="${escapeHtml(stored)}" ${disabled}></label>
      <label class="cp-report-field"><input type="checkbox" name="admin-online-help-f1" data-admin-online-help-f1 ${f1 && !unreachable ? "checked" : ""} ${disabled}${unreachable ? " disabled" : ""}> ${escapeHtml(
        say(
          "Always launch Online Help for the F1 shortcut key and context-sensitive help option",
          "همیشه راهنمای آنلاین را برای کلید F1 و گزینهٔ راهنمای زمینه‌ای باز کن",
        ),
      )}</label>`;
  }

  /** What the pair does in this build, said in the dialog rather than left to a status cell. */
  function onlineHelpNotice(prefs: AdminPreferences): string {
    const stored = preferenceDraft.onlineHelpUrl ?? prefs.onlineHelpUrl ?? "";
    const enabled = prefs.onlineHelpEnabled;
    const stateLine = stored.trim() === ""
      ? say(
          "The URL is blank, which p. 8 makes the way to \"disable the Online Help option from the Help menu for all users\", and the server returns online_help_enabled false for exactly that reason.",
          "نشانی خالی است و ص ۸ همین را راه «خاموش‌کردن گزینهٔ راهنمای آنلاین از منوی Help برای همهٔ کاربران» می‌داند؛ سرور هم به همان دلیل online_help_enabled را false برمی‌گرداند.",
        )
      : say(
          `The stored URL is ${stored}; p. 108 says the Help menu's Online Help option launches it, and the server returns online_help_enabled ${enabled}.`,
          `نشانی ذخیره‌شده ${stored} است؛ ص ۱۰۸ می‌گوید گزینهٔ راهنمای آنلاین منوی Help همان را باز می‌کند و سرور online_help_enabled را ${enabled} برمی‌گرداند.`,
        );
    return say(
      `${stateLine} The row is read, not merely stored: the Help menu's Online Help item and its Ctrl+Alt+F1 chord launch this URL — the shipped Oracle default opens that manual's topic for the window in focus, and a blank URL disables the item with a printed reason — while F1 and Ctrl+F1 stay inside this workspace unless the switch above is on (ADM-004b: workspace-desktop-shell.ts takes the pair from onlineHelp, which main.ts fills from this row).`,
      `${stateLine} این ردیف خوانده می‌شود، نه فقط ذخیره: گزینهٔ راهنمای آنلاین منوی Help و کلید Ctrl+Alt+F1 همین نشانی را باز می‌کنند — پیش‌فرض اوراکل موضوعِ همان راهنما را برای پنجرهٔ فعال می‌گشاید و نشانی خالی، گزینه را با دلیلِ چاپ‌شده از کار می‌اندازد — و F1 و Ctrl+F1 تا کلیدِ بالا روشن نشده باشد، درون همین محیط می‌مانند (ADM-004b: workspace-desktop-shell.ts این جفت را از onlineHelp می‌خواند و main.ts آن را از همین ردیف پر می‌کند).`,
    );
  }

  /**
   * The dialog's eight General settings, painted for whichever row is being edited.
   *
   * Both the project tab and the application-wide tab of the same dialog show exactly these fields - nine
   * inputs, because the default activity duration paints a number and its unit beside each other - and
   * both rows are the same twenty-four columns of `project_administration_preferences`, so the markup
   * exists once and takes the draft it edits plus a name prefix. Ch. 12 printed p. 5 of 49 names three of
   * the eight on this tab: the code separator, the starting day of week, and the default activity duration
   * with its note that a change reaches only activities added afterwards. The other five are settings the
   * dialog has carried since before the organization's tab existed, and no page of that chapter is claimed
   * for them here. The prefix is not decoration: the field
   * listeners below dispatch on `name`, and the two rows are saved through different routes - one shared
   * name would type an organization-wide value into the project's draft.
   */
  function generalFieldsHtml(
    draft: AdminPreferencesInput,
    disabled: string,
    prefix: string,
  ): string {
    const months = Array.from({ length: 12 }, (_, index) => index + 1);
    // The General tab of ch.12 printed p.5: one separator character, one weekday,
    // one default duration.
    const storedWeekDay = draft.weekStartDay ?? "";
    const weekDays = WEEK_START_DAYS.includes(storedWeekDay as (typeof WEEK_START_DAYS)[number])
      ? WEEK_START_DAYS
      : ([...WEEK_START_DAYS, storedWeekDay].filter(Boolean) as string[]);
    const duration = splitActivityDuration(draft.defaultActivityDuration ?? "");
    return `      <label>${escapeHtml(say("Currency", "ارز"))}<input name="admin-${prefix}currency" maxlength="3" value="${escapeHtml(draft.currency)}" ${disabled}></label>
      <label>${escapeHtml(say("Unit of measure", "واحد اندازه‌گیری"))}<input name="admin-${prefix}unit" maxlength="20" value="${escapeHtml(draft.unitOfMeasure)}" ${disabled}></label>
      <label>${escapeHtml(say("Date display", "نمایش تاریخ"))}<select name="admin-${prefix}date-display" ${disabled}><option value="gregorian" ${draft.dateDisplay === "gregorian" ? "selected" : ""}>${escapeHtml(say("Gregorian", "میلادی"))}</option><option value="jalali" ${draft.dateDisplay === "jalali" ? "selected" : ""}>${escapeHtml(say("Jalali", "شمسی"))}</option></select></label>
      <label>${escapeHtml(say("Decimal places", "رقم اعشار"))}<select name="admin-${prefix}decimals" ${disabled}>${[0, 1, 2, 3, 4].map((value) => `<option value="${value}" ${draft.decimalPlaces === value ? "selected" : ""}>${value}</option>`).join("")}</select></label>
      <label>${escapeHtml(say("Fiscal year starts", "آغاز سال مالی"))}<select name="admin-${prefix}fiscal-month" ${disabled}>${months.map((value) => `<option value="${value}" ${draft.fiscalYearStartMonth === value ? "selected" : ""}>${escapeHtml(say(`Month ${value}`, `ماه ${value}`))}</option>`).join("")}</select></label>
      <label>${escapeHtml(say("Code separator", "جداکنندهٔ کد"))}<input name="admin-${prefix}code-separator" maxlength="1" size="3" value="${escapeHtml(draft.codeSeparator ?? "")}" ${disabled}></label>
      <label>${escapeHtml(say("Starting day of week", "روز آغاز هفته"))}<select name="admin-${prefix}week-start" ${disabled}><option value="">${escapeHtml(say("Not set", "تنظیم نشده"))}</option>${weekDays.map((day) => `<option value="${escapeHtml(day)}" ${storedWeekDay === day ? "selected" : ""}>${escapeHtml(say(WEEK_DAY_LABELS[day]?.en ?? day, WEEK_DAY_LABELS[day]?.fa ?? day))}</option>`).join("")}</select></label>
      <label class="cp-report-field"><span>${escapeHtml(say("Activity duration", "مدت پیش‌فرض فعالیت"))}</span><input name="admin-${prefix}activity-duration" type="text" inputmode="numeric" maxlength="5" size="5" value="${escapeHtml(duration.count)}" ${disabled}> <select name="admin-${prefix}activity-duration-unit" ${disabled}>${ACTIVITY_DURATION_UNITS.map((unit) => `<option value="${unit.value}" ${duration.unit === unit.value ? "selected" : ""}>${escapeHtml(say(unit.en, unit.fa))}</option>`).join("")}</select></label>
    `;
  }

  function renderPreferences(): string {
    const prefs = state.preferences;
    if (!prefs) {
      return `<p class="cp-register-notice" role="alert">${escapeHtml(say("Administration preferences are not available.", "ترجیحات مدیریت در دسترس نیست."))}</p>`;
    }
    const disabled = canAdmin ? "" : "disabled";
    // ch. 12 printed p. 3 puts a second field on the same dialog: the Options tab's
    // "Invalid document types", a comma-separated list whose uploads P6 "should not
    // accept". The list is loaded from the server like the General fields.
    const listedTypes = splitInvalidDocumentTypes(
      preferenceDraft.invalidDocumentTypes ?? "",
    );
    const recommendedTypes = RECOMMENDED_INVALID_DOCUMENT_TYPES.join(", ");
    // ch. 12 printed p. 3 puts the Options tab's second documented block on the same dialog:
    // "Select summarization periods", whose two boxes and two interval fields ch. 11 printed
    // pp. 9-10 describe. Like the week start day, a stored interval outside the printed four
    // stays selectable so saving this tab cannot silently rewrite it.
    const section = preferenceDraft.summarizePeriods ?? SUMMARIZE_PERIODS_DEFAULT;
    const summarizeIntervals = SUMMARIZE_PERIOD_INTERVALS.includes(
      section.wbsInterval as (typeof SUMMARIZE_PERIOD_INTERVALS)[number],
    )
      ? SUMMARIZE_PERIOD_INTERVALS
      : ([...SUMMARIZE_PERIOD_INTERVALS, section.wbsInterval] as string[]);
    const resourceIntervals = SUMMARIZE_PERIOD_INTERVALS.includes(
      section.resourceInterval as (typeof SUMMARIZE_PERIOD_INTERVALS)[number],
    )
      ? SUMMARIZE_PERIOD_INTERVALS
      : ([...SUMMARIZE_PERIOD_INTERVALS, section.resourceInterval] as string[]);
    // ch. 12 printed p. 7 of 49 opens a third block on the same dialog - the Earned Value
    // tab - whose three sections ch. 14 printed p. 57 of 187 defines. Like the intervals
    // above, a stored choice outside the printed vocabulary stays selectable, so saving the
    // tab cannot silently rewrite a value the panel cannot name.
    const earned = preferenceDraft.earnedValue ?? EARNED_VALUE_DEFAULT;
    const earnedChoices = (values: readonly string[], current: string): string[] =>
      values.includes(current) ? [...values] : [...values, current];
    const earnedOptions = (values: readonly string[], current: string) =>
      values
        .map(
          (value) =>
            `<option value="${escapeHtml(value)}" ${current === value ? "selected" : ""}>${escapeHtml(
              say(EV_CHOICE_LABELS[value]?.en ?? value, EV_CHOICE_LABELS[value]?.fa ?? value),
            )}</option>`,
        )
        .join("");
    const intervalOptions = (values: readonly string[], current: string) =>
      values
        .map(
          (value) =>
            `<option value="${escapeHtml(value)}" ${current === value ? "selected" : ""}>${escapeHtml(
              say(SUMMARIZE_PERIOD_INTERVAL_LABELS[value]?.en ?? value, SUMMARIZE_PERIOD_INTERVAL_LABELS[value]?.fa ?? value),
            )}</option>`,
        )
        .join("");
    return `<form data-admin-preferences-form class="cp-expense-fields">
      ${generalFieldsHtml(preferenceDraft, disabled, "")}
      <label class="cp-report-field"><input type="checkbox" name="admin-password-policy" data-admin-password-policy ${preferenceDraft.passwordPolicyEnabled ? "checked" : ""} ${disabled}> ${escapeHtml(say("Enable Password Policy", "فعال‌سازی سیاست رمز"))}</label>
      <label class="cp-report-field"><span>${escapeHtml(say("Invalid document types", "انواع فایل نامعتبر"))}</span><input name="admin-invalid-document-types" size="28" placeholder="${escapeHtml(recommendedTypes)}" value="${escapeHtml(preferenceDraft.invalidDocumentTypes ?? "")}" ${disabled}> ${canAdmin ? `<button type="button" data-admin-action="use-recommended-types" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Use recommended list", "فهرست پیشنهادی"))}</button>` : ""}</label>
      <fieldset class="cp-report-field" data-admin-summarize-section>
        <legend>${escapeHtml(say("Select summarization periods", "انتخاب دوره‌های خلاصه‌سازی"))}</legend>
        <label class="cp-report-field"><input type="checkbox" name="admin-summarize-by-calendar" data-admin-summarize-by-calendar ${section.byCalendar ? "checked" : ""} ${disabled}> ${escapeHtml(say("By calendar", "بر اساس تقویم"))}</label>
        <label class="cp-report-field"><span>${escapeHtml(say("WBS Level", "سطح WBS"))}</span><select name="admin-summarize-wbs-interval" data-admin-summarize-wbs-interval ${disabled}>${intervalOptions(summarizeIntervals, section.wbsInterval)}</select></label>
        <label class="cp-report-field"><span>${escapeHtml(say("Resource/Role Assignment Level", "سطح انتساب منبع/نقش"))}</span><select name="admin-summarize-resource-interval" data-admin-summarize-resource-interval ${disabled}>${intervalOptions(resourceIntervals, section.resourceInterval)}</select></label>
        <label class="cp-report-field"><input type="checkbox" name="admin-summarize-by-financial" data-admin-summarize-by-financial ${section.byFinancialPeriod ? "checked" : ""} ${disabled}> ${escapeHtml(say("By financial period", "بر اساس دورهٔ مالی"))}</label>
      </fieldset>
      <fieldset class="cp-report-field" data-admin-earned-value-section>
        <legend>${escapeHtml(say("Earned Value", "ارزش کسب‌شده"))}</legend>
        <label class="cp-report-field"><span>${escapeHtml(
          say(
            "Technique for computing performance percent complete",
            "تکنیک محاسبهٔ درصد تکمیل عملکرد",
          ),
        )}</span><select name="admin-ev-performance-technique" data-admin-ev-performance-technique ${disabled}>${earnedOptions(
          earnedChoices(EV_PERFORMANCE_TECHNIQUES, earned.performanceTechnique),
          earned.performanceTechnique,
        )}</select></label>
        <label class="cp-report-field"><span>${escapeHtml(
          say(
            "Technique for computing Estimate To Complete (ETC)",
            "تکنیک محاسبهٔ برآورد تا تکمیل (ETC)",
          ),
        )}</span><select name="admin-ev-etc-technique" data-admin-ev-etc-technique ${disabled}>${earnedOptions(
          earnedChoices(EV_ETC_TECHNIQUES, earned.etcTechnique),
          earned.etcTechnique,
        )}</select></label>
        <label class="cp-report-field"><span>${escapeHtml(say("PF =", "PF ="))}</span><input name="admin-ev-performance-factor" data-admin-ev-performance-factor type="text" inputmode="decimal" maxlength="12" size="6" placeholder="${escapeHtml(say("only for PF =", "فقط برای PF ="))}" value="${escapeHtml(earned.performanceFactor)}" ${disabled}></label>
        <label class="cp-report-field"><span>${escapeHtml(
          say(
            "When calculating earned value from a baseline use",
            "هنگام محاسبهٔ ارزش کسب‌شده از خط پایه، این را به کار ببر",
          ),
        )}</span><select name="admin-ev-calculation-mode" data-admin-ev-calculation-mode ${disabled}>${earnedOptions(
          earnedChoices(EV_CALCULATION_MODES, earned.calculationMode),
          earned.calculationMode,
        )}</select></label>
      </fieldset>
      <fieldset class="cp-report-field" data-admin-online-help-section>
        <legend>${escapeHtml(say("Online Help", "راهنمای آنلاین"))}</legend>
        ${onlineHelpFieldsHtml(prefs, disabled)}
      </fieldset>
      <div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save preferences", "ذخیره ترجیحات"))}</button>` : ""}<span data-admin-preferences-meta>${escapeHtml(say("Revision", "نسخه"))} ${prefs.revision}${prefs.updatedBy ? ` · ${escapeHtml(prefs.updatedBy)}` : ""}</span></div>
    </form>
    <p class="cp-register-notice" data-admin-preferences-scope>${escapeHtml(scopeNotice(prefs.scope))}</p>
    <p class="cp-register-notice">${escapeHtml(say("Preferences are project facts used by financial and calendar presentation. Only a project administrator can change them.", "ترجیحات، واقعیت‌های پروژه برای نمایش مالی و تقویمی هستند و فقط مدیر پروژه می‌تواند آن‌ها را تغییر دهد."))}</p>
    <p class="cp-register-notice" data-admin-general-hint>${escapeHtml(
      say(
        "General: the code separator splits cost account and activity codes into hierarchy levels (ch. 14 printed p. 72); the starting day of week applies to all global, project, and resource calendars (p. 5), and in CUBI it is the week the calendar window labels, the week the summarizer's spreads bucket on, and the week the tracking bar chart, the activity profile and the Resource Explorer's stored-period buckets carry - a calendar's working days stay its own weekday set, which rotating a label cannot change; the activity duration is the default only for activities added after the change (p. 5). The separator is also what the five *Code tree maximum levels* fields of the Data Limits tab have a hierarchy to measure: while this field is blank a code value is one level and no code-tree ceiling binds it, and once a character is stored p6_code_api.py counts the segments it produces and refuses a value past the ceiling.",
        "عمومی: جداکنندهٔ کد، سطوح سلسله‌مراتب را در کدهای حساب هزینه و فعالیت جدا می‌کند (ص ۷۲); روز آغاز هفته بر همهٔ تقویم‌های سراسری، پروژه و منبع اثر می‌گذارد (ص ۵)، و در CUBI همان هفته‌ای است که پنجرهٔ تقویم برچسب می‌زند، دوره‌های خلاصه‌سازی روی آن دسته می‌شوند، و نمودار میله‌ای ردیابی، نمای فعالیت و بازه‌های دورهٔ ذخیره‌شدهٔ کاوشگر منبع آن را حمل می‌کنند - روزهای کاری تقویم همان مجموعهٔ روزهای هفتهٔ خودش می‌ماند و چرخاندن یک برچسب آن را تغییر نمی‌دهد; مدت فعالیت فقط پیش‌فرض فعالیت‌های افزوده‌شده پس از تغییر است (ص ۵). جداکننده همان چیزی است که پنج خانهٔ «حداکثر سطوح درخت کد» در برگهٔ Data Limits برای سنجیدن یک سلسله‌مراتب با آن کار می‌کنند: تا این خانه خالی است هر مقدار کد یک سطح است و هیچ سقفی درخت کد را محدود نمی‌کند، و وقتی یک نویسه ذخیره شد p6_code_api.py تعداد بخش‌های ساخته‌شده را می‌شمارد و مقدار عبورکننده از سقف را رد می‌کند.",
      ),
    )}</p>
    <p class="cp-register-notice" data-admin-document-types-hint>${escapeHtml(
      documentTypesNotice(listedTypes),
    )}</p>
    <p class="cp-register-notice" data-admin-summarize-hint>${escapeHtml(
      summarizePeriodsNotice(section),
    )}</p>
    <p class="cp-register-notice" data-admin-earned-value-hint>${escapeHtml(
      earnedValueNotice(earned),
    )}</p>
    <p class="cp-register-notice" data-admin-password-policy-hint>${escapeHtml(
      preferenceDraft.passwordPolicyEnabled
        ? say(
            "With the policy on, a new password needs at least 8 characters including one letter and one digit (p. 59, p. 75). Passwords already set stay valid.",
            "با سیاست روشن، رمز تازه حداقل ۸ نویسه شامل یک حرف و یک رقم می‌خواهد (ص ۵۹، ۷۵). رمزهای قبلی معتبر می‌مانند.",
          )
        : say(
            "With the policy off, a password is 1-20 characters and case-sensitive (p. 59, p. 75).",
            "با سیاست خاموش، رمز ۱ تا ۲۰ نویسه و حساس به حروف بزرگ/کوچک است (ص ۵۹، ۷۵).",
          ),
    )}</p>
    <p class="cp-register-notice" data-admin-online-help-hint>${escapeHtml(
      onlineHelpNotice(prefs),
    )}</p>`;
  }

  /**
   * Read the organization's row, or record why it could not be read (ADM-004n).
   *
   * The read is lazy for the same reason the Admin Categories and currency conversion reads are: the
   * application-wide route arrived after the tab set, and an older runtime that answers 404 must not
   * blank the rest of the dialog. `state.applicationError` is what the tab then shows instead of a form.
   */
  async function ensureApplicationPreferences(): Promise<void> {
    const result = await loadApplicationPreferences(transport, context);
    if (result.ok) {
      state.applicationPreferences = result.data;
      applicationDraft = inputFrom(result.data);
      state.applicationError = null;
    } else {
      state.applicationError = result.error.code;
    }
    render();
  }

  /**
   * Which row the values on the screen came from.
   *
   * The tier is the server's answer, not a client guess: `_preferences_dto(..., scope=...)` names the tier
   * that resolved (`src/construction_pm/administration_api.py`), and `administration_scope.py` decides it
   * by presence - own row, else the application row, else the shipped defaults. An absent tier (a response
   * from before ADM-004m) stays the project sentence, which is what the dialog believed until now.
   */
  function scopeNotice(scope: AdminPreferencesScope | undefined): string {
    if (scope === "application") {
      return say(
        "This project has no Admin Preferences row of its own, so the values shown come from the organization's application-wide row - ch. 12 printed p. 3: \"a series of application-wide parameters and values that apply to all projects\".",
        "این پروژه ردیف ترجیحات مدیریتی خودش را ندارد، پس مقدارهای نمایش‌داده‌شده از ردیف سراسری سازمان می‌آیند - ص ۳ فصل ۱۲: «مجموعه‌ای از پارامترها و مقدارهای سراسری که بر همهٔ پروژه‌ها حاکم‌اند».",
      );
    }
    if (scope === "defaults") {
      return say(
        "Neither this project nor the organization has a row, so these are the defaults CUBI ships; saving this tab creates the row for whichever one it writes.",
        "نه این پروژه ردیفی دارد و نه سازمان، پس این‌ها مقدارهای پیش‌فرض کیوبی‌اند؛ ذخیرهٔ این برگه ردیف همان ردیفی را می‌سازد که برایش ذخیره می‌کنید.",
      );
    }
    return say(
      "These values come from this project's own Admin Preferences row.",
      "این مقدارها از ردیف خویشِ پروژهٔ ترجیحات مدیریتی می‌آیند.",
    );
  }

  /**
   * Which row the organization's tab is showing.
   *
   * Not `scopeNotice`, whose `application` sentence is written *to a project* - "this project has no row of its
   * own" - and on the organization's own tab it states the wrong thing about the wrong row. Measured in the
   * served browser, where the tab the administrator had just written answered with that project sentence
   * (apps/web/e2e/adm004n-application-wide-prefs-v26.mjs scenario 04). The tiers the reserved route can answer
   * are the two it does (D:/Temp/adm004n/view_currency_probe.py: `defaults` at revision 0, `application` once
   * written), and an answer that names neither stays named as unnamed rather than borrowed from the project.
   */
  function applicationScopeNotice(scope: AdminPreferencesScope | undefined): string {
    if (scope === "application") {
      return say(
        "These are the organization's application-wide row - ch. 12 printed p. 3: \"a series of application-wide parameters and values that apply to all projects\". A project that has saved its own Admin Preferences row keeps its own numbers; one that has not reads these.",
        "این‌ها ردیف سراسریِ خودِ سازمان‌اند - ص ۳ فصل ۱۲: «مجموعه‌ای از پارامترها و مقدارهای سراسری که بر همهٔ پروژه‌ها حاکم‌اند». پروژه‌ای که ردیف ترجیحات مدیریتی خویش را ذخیره کرده مقدارهای خودش را نگه می‌دارد؛ پروژه‌ای که نکرده همین‌ها را می‌خواند.",
      );
    }
    if (scope === "defaults") {
      return say(
        "The organization has no application-wide row yet, so these are the defaults CUBI ships; saving this tab creates the organization's row.",
        "سازمان هنوز ردیف سراسری ندارد، پس این‌ها مقدارهای پیش‌فرض کیوبی‌اند؛ ذخیرهٔ این برگه ردیف سراسری سازمان را می‌سازد.",
      );
    }
    return say(
      "The row came back without naming its tier, so these are the application-wide values exactly as this runtime served them.",
      "ردیف، سطح خویش را نام نگرفته است، پس این‌ها مقدارهای سراسری دقیقاً همان‌گونه‌اند که این اجرا پاسخ داده است.",
    );
  }

  /** The form tail of the application-wide tab: its own Save, its own guard, its own revision. */
  function applicationFormTail(app: AdminPreferences): string {
    return `<div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save application-wide defaults", "ذخیرهٔ تنظیمات سراسری"))}</button>` : ""}<span data-admin-application-preferences-meta>${escapeHtml(say("Revision", "نسخه"))} ${app.revision}${app.updatedBy ? ` · ${escapeHtml(app.updatedBy)}` : ""}</span></div>`;
  }

  /**
   * The Application-Wide Defaults tab (ch. 12 printed p. 3 of 49, G57530-01 §4 printed p. 1 of 7).
   *
   * The same eight General settings as the project's tab, without that tab's password-policy input, pointed
   * at the reserved row, and written
   * through `saveApplicationPreferences` - so the tab cannot reach the project's row even by accident.
   * The printed page's two halves both live here: "all users can view these settings" (the section
   * renders and its fields are readable without the edit privilege, which the route spends on the write)
   * and "Application administrators use the Admin Preferences dialog box to establish default settings"
   * (the Save). The banner says which row answered, because after this write a project with no row of its
   * own starts showing the organization's numbers, and an administrator has to be able to see that.
   */
  function renderApplicationPreferences(): string {
    const app = state.applicationPreferences;
    if (!app) {
      if (state.applicationError) {
        return `<p class="cp-register-notice" role="alert" data-admin-application-error>${escapeHtml(
          say(
            `The organization's application-wide row could not be read (${state.applicationError}). An older runtime does not serve it; the project's own tabs are unaffected.`,
            `ردیف سراسری سازمان خوانده نشد (${state.applicationError}). اجرای قدیمی آن را ارائه نمی‌دهد؛ برگه‌های خویشِ پروژه دست‌نخورده می‌مانند.`,
          ),
        )}</p><div class="cp-calendar-panel-actions"><button type="button" data-admin-action="reload-application-preferences" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Read the application-wide row", "خواندن ردیف سراسری"))}</button></div>`;
      }
      return `<div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading the organization's application-wide row…", "در حال خواندن ردیف سراسری سازمان…"))}</div>`;
    }
    const draft = applicationDraft ?? inputFrom(app);
    const disabled = canAdmin ? "" : "disabled";
    return `<form data-admin-application-preferences-form class="cp-expense-fields">
      ${generalFieldsHtml(draft, disabled, "app-")}
      ${applicationFormTail(app)}
    </form>
    <p class="cp-register-notice" data-admin-application-scope>${escapeHtml(applicationScopeNotice(app.scope))}</p>
    <p class="cp-register-notice" data-admin-application-hint>${escapeHtml(
      say(
        "What is saved here is the row a project with no row of its own reads. A project that has saved its own tab keeps it: `resolve_preferences` answers own row, else application row, else shipped defaults, by presence rather than by content (src/construction_pm/administration_scope.py), and ch. 12 printed p. 3 keeps the edit behind the named security privilege while leaving the view open to all users.",
        "چیزی که اینجا ذخیره می‌شود همان ردیفی است که پروژه‌ای بدون ردیف خویش آن را می‌خواند. پروژه‌ای که برگهٔ خودش را ذخیره کرده، همان را نگه می‌دارد: `resolve_preferences` با حضور ردیف تصمیم می‌گیرد، نه با محتوا - اول ردیف خویش، سپس ردیف سراسری، آنگاه پیش‌فرض‌های محمول (src/construction_pm/administration_scope.py) - و ص ۳ فصل ۱۲ دیدن را برای همه آزاد می‌گذارد و ویرایش را پشت همان دسترسی امنیتی نام‌برده نگه می‌دارد.",
      ),
    )}</p>`;
  }

  function renderDictionaryForm(): string {
    const editing = state.dictionaryMode === "edit";
    return `<form data-admin-dict-form class="cp-expense-fields">
      <label>${escapeHtml(say("Dictionary", "فهرست"))}<select name="admin-dict-code" ${editing ? "disabled" : ""}>${state.codes.map((code) => `<option value="${code}" ${state.draft.dictionaryCode === code ? "selected" : ""}>${escapeHtml(code)}</option>`).join("")}</select></label>
      <label>${escapeHtml(say("Entry ID", "شناسه ورودی"))}<input name="admin-dict-entry" value="${escapeHtml(state.draft.entryId)}" ${editing ? "readonly" : ""}></label>
      <label>${escapeHtml(say("Label", "برچسب"))}<input name="admin-dict-label" value="${escapeHtml(state.draft.label)}"></label>
      <label>${escapeHtml(say("Sequence", "ترتیب"))}<input name="admin-dict-sequence" type="number" min="0" max="9999" value="${state.draft.sequence}"></label>
      <label class="cp-report-field"><input type="checkbox" name="admin-dict-active" data-admin-dict-active ${state.draft.isActive ? "checked" : ""}> ${escapeHtml(say("Active", "فعال"))}</label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(editing ? say("Save entry", "ذخیره ورودی") : say("Create entry", "ایجاد ورودی"))}</button><button type="button" data-admin-action="cancel-dict">${escapeHtml(say("Cancel", "لغو"))}</button></div>
    </form>`;
  }

  /**
   * The Admin Categories dialog of G57530-01 §5 (pp.43-51): one tab per
   * category, a grid of values, Shift Up/Down for ordering, Shift Right/Left
   * for the nested risk categories, notebook view columns and the WBS tab that
   * carries the category's own name.
   */
  function renderCategories(): string {
    const fa = locale.split("-")[0] === "fa";
    const strip = `<div class="cp-register-tabs" role="tablist" data-admin-category-tabs>${state.categories
      .map(
        (item) =>
          `<button type="button" role="tab" data-admin-cat-tab="${escapeHtml(item.code)}" aria-selected="${item.code === state.categoryCode}" class="${item.code === state.categoryCode ? "is-active" : ""}">${escapeHtml(fa && item.labelFa ? item.labelFa : item.label)}</button>`,
      )
      .join("")}</div>`;
    if (state.categoryError) {
      return `${strip || ""}<p class="cp-register-notice" role="alert" data-admin-category-error>${escapeHtml(say("Admin Categories are not available", "دسته‌های مدیریتی در دسترس نیستند"))} (${escapeHtml(state.categoryError)})</p>`;
    }
    const selected = state.categories.find((item) => item.code === state.categoryCode);
    if (!selected) {
      return `${strip}<div class="cp-calendar-empty" data-admin-category-empty>${escapeHtml(say("No administration categories are published by this runtime.", "این محیط هیچ دستهٔ مدیریتی منتشر نکرده است."))}</div>`;
    }
    const grid = state.categoryGrid;
    const tab = grid?.tab ?? selected;
    const rows = grid?.rows ?? [];
    const disabled = canAdmin ? "" : "disabled";
    const attributeHead = tab.attributes
      .map(
        (attribute) =>
          `<th scope="col">${escapeHtml(attribute.toUpperCase())}</th>`,
      )
      .join("");
    const head = `<tr><th scope="col">${escapeHtml(tab.code === "unit_of_measure" ? say("Unit Abbreviation", "مخفف واحد") : say("Value", "مقدار"))}</th><th scope="col">${escapeHtml(tab.code === "unit_of_measure" ? say("Unit Name", "نام واحد") : say("Label", "برچسب"))}</th>${attributeHead}${tab.hasReferences ? `<th scope="col">${escapeHtml(say("In use", "در حال استفاده"))}</th>` : ""}<th scope="col">${escapeHtml(say("Revision", "نسخه"))}</th><th></th></tr>`;
    const body = rows
      .map((row) => {
        const cells = tab.attributes
          .map(
            (attribute) =>
              `<td><input type="checkbox" name="admin-cat-attr" data-admin-cat-attr data-admin-cat-entry="${escapeHtml(row.entryId)}" data-attr-name="${escapeHtml(attribute)}" data-attr-revision="${row.revision}" ${row.attributes[attribute] ? "checked" : ""} ${disabled}></td>`,
          )
          .join("");
        const reference = row.referencesKnown
          ? `${row.referenceCount ?? 0}${(row.referenceCount ?? 0) > 0 ? "" : ` ${escapeHtml(say("free", "بدون استفاده"))}`}`
          : "—";
        const commands = canAdmin
          ? [
              tab.rename
                ? `<button type="button" data-admin-cat-edit="${escapeHtml(row.entryId)}">${escapeHtml(say("Rename", "تغییر نام"))}</button>`
                : "",
              grid?.movable
                ? `<button type="button" data-admin-cat-move="up" data-admin-cat-entry="${escapeHtml(row.entryId)}">${escapeHtml(say("Shift Up", "انتقال به بالا"))}</button><button type="button" data-admin-cat-move="down" data-admin-cat-entry="${escapeHtml(row.entryId)}">${escapeHtml(say("Shift Down", "انتقال به پایین"))}</button>`
                : "",
              grid?.nestable
                ? `<button type="button" data-admin-cat-move="right" data-admin-cat-entry="${escapeHtml(row.entryId)}">${escapeHtml(say("Shift Right", "تودرتو"))}</button><button type="button" data-admin-cat-move="left" data-admin-cat-entry="${escapeHtml(row.entryId)}">${escapeHtml(say("Shift Left", "خروج از تودرتو"))}</button>`
                : "",
              tab.delete
                ? `<button type="button" data-admin-cat-delete="${escapeHtml(row.entryId)}">${escapeHtml(say("Delete", "حذف"))}</button>`
                : "",
            ].join("")
          : "";
        return `<tr data-admin-cat-row data-entry="${escapeHtml(row.entryId)}" data-revision="${row.revision}" data-children="${row.childCount}" data-refs="${row.referenceCount ?? ""}" style="padding-inline-start:${row.depth * 14}px"><td><strong>${"　".repeat(row.depth)}${escapeHtml(row.entryId)}</strong></td><td>${escapeHtml(row.label)}</td>${cells}${tab.hasReferences ? `<td data-admin-cat-refs="${escapeHtml(row.entryId)}">${reference}</td>` : ""}<td>${row.revision}</td><td>${commands}</td></tr>`;
      })
      .join("");
    const table = rows.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table" data-admin-category-grid><thead>${head}</thead><tbody>${body}</tbody></table></div>`
      : `<div class="cp-calendar-empty" data-admin-category-empty>${escapeHtml(say("This category has no values yet.", "این دسته هنوز مقداری ندارد."))}</div>`;
    const editing = state.categoryMode === "edit";
    const draft = state.categoryDraft;
    const attributeBoxes = tab.attributes
      .map(
        (attribute) =>
          `<label class="cp-report-field"><input type="checkbox" name="admin-cat-draft-attr" data-draft-attr="${escapeHtml(attribute)}" ${draft.attributes[attribute] ? "checked" : ""}> ${escapeHtml(attribute.toUpperCase())}</label>`,
      )
      .join("");
    const valueForm =
      canAdmin && tab.create
        ? `<form data-admin-cat-form class="cp-expense-fields" data-admin-category-form>
      <label>${escapeHtml(tab.code === "unit_of_measure" ? say("Unit Abbreviation", "مخفف واحد") : say("Value", "مقدار"))}<input name="admin-cat-entry-id" value="${escapeHtml(draft.entryId)}" ${editing ? "readonly" : ""} maxlength="20"></label>
      <label>${escapeHtml(tab.code === "unit_of_measure" ? say("Unit Name", "نام واحد") : say("Label", "برچسب"))}<input name="admin-cat-label" value="${escapeHtml(draft.label)}" maxlength="80"></label>
      ${attributeBoxes}
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(editing ? say("Save value", "ذخیره مقدار") : say("Add value", "افزودن مقدار"))}</button>${editing ? `<button type="button" data-admin-action="cancel-cat">${escapeHtml(say("Cancel", "لغو"))}</button>` : ""}</div>
    </form>`
        : "";
    const wbsForm =
      tab.renameableCategory && canAdmin
        ? `<form data-admin-wbs-form class="cp-expense-fields">
      <label>${escapeHtml(say("WBS category name", "نام دستهٔ WBS"))}<input name="admin-wbs-name" value="${escapeHtml(state.wbsNameDraft ?? state.preferences?.wbsCategoryName ?? WBS_CATEGORY_DEFAULT_NAME)}" maxlength="40"></label>
      <div class="cp-calendar-panel-actions"><button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Rename category", "تغییر نام دسته"))}</button></div>
    </form>`
        : "";
    const confirm = state.pendingDelete
      ? `<p class="cp-calendar-notice" data-admin-cat-confirm role="status">${escapeHtml(
          state.pendingDelete.reason === "children"
            ? say(
                `Deleting ${state.pendingDelete.label} deletes all its children and their assignments. Continue?`,
                `حذف ${state.pendingDelete.label} همهٔ زیرمجموعه‌ها و انتساب‌هایشان را حذف می‌کند. ادامه می‌دهید؟`,
              )
            : say(
                `${state.pendingDelete.label} is still in use. The value is removed from the records that use it, but those records remain. Continue?`,
                `${state.pendingDelete.label} هنوز در حال استفاده است. مقدار از رکوردهای استفاده‌کننده حذف می‌شود ولی خود رکورد می‌ماند. ادامه می‌دهید؟`,
              ),
        )}<button type="button" data-admin-cat-confirm="yes">${escapeHtml(say("Yes", "بله"))}</button><button type="button" data-admin-cat-confirm="no">${escapeHtml(say("No", "خیر"))}</button></p>`
      : "";
    const filters = `<div class="cp-register-filters"><label>${escapeHtml(say("Search", "جستجو"))}<input type="search" name="admin-cat-search" value="${escapeHtml(state.categorySearch)}" placeholder="${escapeHtml(say("ID or label", "شناسه یا برچسب"))}"></label><span data-admin-cat-count>${rows.length} ${escapeHtml(say("values", "مقادیر"))}</span></div>`;
    // Help v26 p. 43 states both halves of this tab in one sentence, and the page only
    // painted one of them: an operator who reached the tab through a menu row that was not
    // gated (§5 opens from Edit > Assign too, workspace-desktop-shell.ts:1478-1482) found the
    // values, no Add form, no Rename, no Shift and no Delete, and nothing that said why. The
    // write controls above are already decided by `canAdmin`; this is the same decision
    // spoken out loud, in the guide's own words, and only for the identity that lost them.
    const privilegeNotice = canAdmin
      ? ""
      : `<p class="cp-register-notice" data-admin-category-readonly role="note">${escapeHtml(
          say(
            "While all users can view these settings, a user must have the Add/Edit/Delete Categories global privilege to edit them.",
            "همهٔ کاربران می‌توانند این تنظیم‌ها را ببینند، اما ویرایششان به سطح‌اختیار سراسری Add/Edit/Delete Categories نیاز دارد.",
          ),
        )}</p>`;
    return `${strip}${filters}${wbsForm}${confirm}${valueForm}${table}
      <p class="cp-register-notice">${escapeHtml(say("Values keep their identity when they are renamed: assignments follow the value, so a rename here reaches every section that uses it.", "مقدارها هویت خود را در تغییر نام نگه می‌دارند: انتساب‌ها با مقدار می‌مانند، پس تغییر نام اینجا به همهٔ بخش‌های استفاده‌کننده می‌رسد."))}</p>${privilegeNotice}`;
  }

  function renderDictionaries(): string {
    const rows = state.entries
      .map(
        (entry) =>
          `<tr data-admin-dict-row data-code="${escapeHtml(entry.dictionaryCode)}" data-entry="${escapeHtml(entry.entryId)}"><td><strong>${escapeHtml(entry.entryId)}</strong><br><span>${escapeHtml(entry.label)}</span></td><td>${escapeHtml(entry.dictionaryCode)}</td><td>${entry.sequence}</td><td>${entry.isActive ? escapeHtml(say("Yes", "بله")) : escapeHtml(say("No", "خیر"))}</td><td>${entry.revision}</td><td>${canAdmin ? `<button type="button" data-admin-dict-edit="${escapeHtml(entry.entryId)}" data-admin-dict-code="${escapeHtml(entry.dictionaryCode)}">${escapeHtml(say("Edit", "ویرایش"))}</button><button type="button" data-admin-dict-delete="${escapeHtml(entry.entryId)}" data-admin-dict-code="${escapeHtml(entry.dictionaryCode)}" data-admin-dict-revision="${entry.revision}">${escapeHtml(say("Delete", "حذف"))}</button>` : ""}</td></tr>`,
      )
      .join("");
    const body = state.entries.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr><th>${escapeHtml(say("Entry", "ورودی"))}</th><th>${escapeHtml(say("Dictionary", "فهرست"))}</th><th>${escapeHtml(say("Sequence", "ترتیب"))}</th><th>${escapeHtml(say("Active", "فعال"))}</th><th>${escapeHtml(say("Revision", "نسخه"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
      : `<div class="cp-calendar-empty" data-admin-dict-empty>${escapeHtml(say("No dictionary entries match the current filters.", "هیچ ورودی فهرستی با پالایه‌های جاری مطابقت ندارد."))}</div>`;
    return `${renderDictionaryForm()}${body}`;
  }

  /**
   * The General and Appearance tabs §6 p.52 describes for a currency row.
   *
   * The Base check box is read-only here on purpose: the same page states "You
   * cannot mark or clear this check box", and the guide changes the base currency
   * by reconfiguring its row instead.
   */
  function renderCurrencyForm(): string {
    const editing = state.currencyMode === "edit";
    const draft = state.currencyDraft;
    const disabled = state.busy ? "disabled" : "";
    const separators = (name: string, values: readonly string[], current: string) =>
      `<select name="${name}" ${disabled}>${values
        .map(
          (value) =>
            `<option value="${escapeHtml(value)}" ${current === value ? "selected" : ""}>${escapeHtml(
              value === " " ? say("space", "فاصله") : value,
            )}</option>`,
        )
        .join("")}</select>`;
    return `<form data-admin-currency-form class="cp-expense-fields">
      <fieldset class="cp-admin-currency-general"><legend>${escapeHtml(say("General", "عمومی"))}</legend>
        <label>${escapeHtml(say("ID", "شناسه"))}<input name="admin-cur-id" maxlength="3" value="${escapeHtml(draft.currencyId)}" ${disabled} placeholder="${escapeHtml(say("EUR", "EUR"))}"></label>
        <label>${escapeHtml(say("Name", "نام"))}<input name="admin-cur-name" maxlength="60" value="${escapeHtml(draft.name)}" ${disabled}></label>
        <label>${escapeHtml(say("Symbol", "نماد"))}<input name="admin-cur-symbol" maxlength="6" value="${escapeHtml(draft.symbol)}" ${disabled} placeholder="$"></label>
        <label>${escapeHtml(say("Exchange rate", "نرخ تبدیل"))}<input name="admin-cur-rate" inputmode="decimal" value="${escapeHtml(draft.exchangeRate)}" ${disabled}></label>
        <label class="cp-report-field"><input type="checkbox" name="admin-cur-base" ${draft.isBase ? "checked" : ""} disabled> ${escapeHtml(say("Base currency", "ارز پایه"))}<span>${escapeHtml(say("Rate is always 1.0", "نرخ همیشه ۱٫۰ است"))}</span></label>
      </fieldset>
      <fieldset class="cp-admin-currency-appearance"><legend>${escapeHtml(say("Appearance", "نمایش"))}</legend>
        <label>${escapeHtml(say("Decimal separator", "جداکننده اعشار"))}${separators("admin-cur-decimal-separator", CURRENCY_DECIMAL_SEPARATORS, draft.decimalSeparator)}</label>
        <label>${escapeHtml(say("Thousands separator", "جداکننده هزارگان"))}${separators("admin-cur-thousands-separator", CURRENCY_THOUSANDS_SEPARATORS, draft.thousandsSeparator)}</label>
        <label>${escapeHtml(say("Decimal places", "رقم اعشار"))}<select name="admin-cur-decimals" ${disabled}>${[0, 1, 2, 3, 4].map((value) => `<option value="${value}" ${draft.decimalPlaces === value ? "selected" : ""}>${value}</option>`).join("")}</select></label>
        <label>${escapeHtml(say("Positive/Negative", "مثبت/منفی"))}<select name="admin-cur-format" ${disabled}>${CURRENCY_NEGATIVE_FORMATS.map((value) => `<option value="${value}" ${draft.negativeFormat === value ? "selected" : ""}>${escapeHtml(say(value === "minus" ? "-123 (minus sign)" : value === "parentheses" ? "(123) (parentheses)" : "123- (trailing minus)", value === "minus" ? "-۱۲۳ (علامت منفی)" : value === "parentheses" ? "(۱۲۳) (پرانتز)" : "۱۲۳- (منفی انتهایی)"))}</option>`).join("")}</select></label>
      </fieldset>
      <div class="cp-calendar-panel-actions">
        <button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(editing ? say("Save currency", "ذخیره ارز") : say("Add currency", "افزودن ارز"))}</button>
        <button type="button" data-admin-currency-cancel>${escapeHtml(say("Cancel", "لغو"))}</button>
      </div>
    </form>`;
  }

  /**
   * The Admin, Currencies window of G57530-01 §6 (printed pp. 52-53): one base
   * row and its view currencies, their rates and appearance, and the display
   * choice that turns a stored base amount into the view currency.
   */
  function renderCurrencies(): string {
    if (state.currencyError) {
      return `<p class="cp-register-notice" role="alert" data-admin-currency-error>${escapeHtml(say("The currency table is not available", "جدول ارز در دسترس نیست"))} (${escapeHtml(state.currencyError)})</p>`;
    }
    const preferences = state.preferences;
    const view = preferences?.viewCurrency ?? "";
    const rows = state.currencies
      .map(
        (currency) =>
          `<tr data-admin-currency-row data-currency="${escapeHtml(currency.currencyId)}" data-base="${currency.isBase ? "1" : ""}"><td><strong>${escapeHtml(currency.currencyId)}</strong>${currency.currencyId === view ? `<br><span>${escapeHtml(say("displayed in", "نمایش به"))}</span>` : ""}</td><td>${escapeHtml(currency.name)}</td><td>${escapeHtml(currency.symbol)}</td><td>${escapeHtml(currency.exchangeRate)}</td><td>${currency.isBase ? escapeHtml(say("Yes", "بله")) : escapeHtml(say("No", "خیر"))}</td><td>${escapeHtml(`0${currency.decimalSeparator}1`)}</td><td>${escapeHtml(say(currency.negativeFormat === "minus" ? "-x" : currency.negativeFormat === "parentheses" ? "(x)" : "x-", currency.negativeFormat === "minus" ? "-x" : currency.negativeFormat === "parentheses" ? "(x)" : "x-"))}</td><td>${currency.revision}</td><td>${canAdmin ? `<button type="button" data-admin-currency-edit="${escapeHtml(currency.currencyId)}">${escapeHtml(say(currency.isBase ? "Reconfigure" : "Edit", currency.isBase ? "بازپیکاری" : "ویرایش"))}</button>${currency.isBase ? "" : `<button type="button" data-admin-currency-delete="${escapeHtml(currency.currencyId)}">${escapeHtml(say("Delete", "حذف"))}</button>`}` : ""}</td></tr>`,
      )
      .join("");
    const table = state.currencies.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table" data-admin-currency-table><thead><tr><th>${escapeHtml(say("ID", "شناسه"))}</th><th>${escapeHtml(say("Name", "نام"))}</th><th>${escapeHtml(say("Symbol", "نماد"))}</th><th>${escapeHtml(say("Rate", "نرخ"))}</th><th>${escapeHtml(say("Base", "پایه"))}</th><th>${escapeHtml(say("Decimal", "اعشار"))}</th><th>${escapeHtml(say("Negative", "منفی"))}</th><th>${escapeHtml(say("Revision", "نسخه"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
      : `<div class="cp-calendar-empty" data-admin-currency-empty>${escapeHtml(say("The currency table has not been read yet.", "جدول ارز هنوز خوانده نشده است."))}</div>`;
    const base = state.currencies.find((currency) => currency.isBase);
    const conversion = state.currencyConversion;
    return `<div class="cp-register-filters"><label>${escapeHtml(say("Display amounts in", "نمایش مبالغ به"))}<select name="admin-currency-view" ${canAdmin ? "" : "disabled"}><option value="">${escapeHtml(say(`Base currency (${base?.currencyId ?? preferences?.currency ?? "USD"})`, `ارز پایه (${base?.currencyId ?? preferences?.currency ?? "USD"})`))}</option>${state.currencies
      .filter((currency) => !currency.isBase)
      .map(
        (currency) =>
          `<option value="${escapeHtml(currency.currencyId)}" ${view === currency.currencyId ? "selected" : ""}>${escapeHtml(`${currency.currencyId} — ${currency.name}`)}</option>`,
      )
      .join("")}</select></label><label>${escapeHtml(say("Check an amount", "بررسی یک مبلغ"))}<input name="admin-currency-amount" inputmode="decimal" value="${escapeHtml(state.currencyPreviewAmount)}"></label>${canAdmin ? `<button type="button" data-admin-action="new-currency">${escapeHtml(say("New currency", "ارز جدید"))}</button>` : ""}</div>
    ${
      conversion
        ? `<p class="cp-register-notice" data-admin-currency-conversion>${escapeHtml(
            // The symbol is already inside display_text, which is the server's own
            // rendering of rate, separators, decimals and negative format.
            say(
              `${conversion.amount} ${conversion.baseCurrency} displays as ${conversion.displayText}. An amount entered as ${conversion.amount} ${conversion.currencyId} stores as ${conversion.storedAmount} ${conversion.baseCurrency}.`,
              `${conversion.amount} ${conversion.baseCurrency} به ${conversion.displayText} نمایش داده می‌شود. مبلغی که به صورت ${conversion.amount} ${conversion.currencyId} وارد شود به ${conversion.storedAmount} ${conversion.baseCurrency} ذخیره می‌شود.`,
            ),
          )}</p>`
        : ""
    }
    ${state.currencyMode === "browse" ? "" : renderCurrencyForm()}
    ${table}
    <p class="cp-register-notice">${escapeHtml(say("The base currency keeps the rate 1.0 and is reconfigured rather than deleted. Only an administrator with the Add/Edit/Delete Currencies privilege can change this table.", "ارز پایه نرخ ۱٫۰ را نگه می‌دارد و به‌جای حذف، بازپیکاری می‌شود. فقط مدیری با اختیار افزودن/ویرایش/حذف ارز می‌تواند این جدول را تغییر دهد."))}</p>`;
  }

  function renderUdfs(): string {
    if (state.udfError) {
      return `<p class="cp-register-notice" role="alert" data-admin-udf-error>${escapeHtml(say("User-defined fields are not available", "فیلدهای سفارشی در دسترس نیستند"))} (${escapeHtml(state.udfError)})</p>`;
    }
    const editing = state.udfMode === "edit";
    const subjectOptions = UDF_SUBJECT_AREAS
      .map((area) => `<option value="${escapeHtml(area)}" ${state.udfSubjectArea === area ? "selected" : ""}>${escapeHtml(area)}</option>`)
      .join("");
    const typeOptions = UDF_DATA_TYPES
      .map((type) => `<option value="${type}" ${state.udfDraft.dataType === type ? "selected" : ""}>${escapeHtml(type)}</option>`)
      .join("");
    const form = !canAdmin ? "" : `<form data-admin-udf-form class="cp-expense-fields">
      <label>${escapeHtml(say("Subject area", "حوزهٔ موضوع"))}<select name="admin-udf-subject" data-admin-udf-subject ${editing ? "disabled" : ""}>${subjectOptions}</select></label>
      <label>${escapeHtml(say("Field ID", "شناسه فیلد"))}<input name="admin-udf-id" value="${escapeHtml(state.udfDraft.udfId)}" ${editing ? "readonly" : ""} placeholder="activity.vendor"></label>
      <label>${escapeHtml(say("Display name", "نام نمایشی"))}<input name="admin-udf-name" value="${escapeHtml(state.udfDraft.displayName)}"></label>
      <label>${escapeHtml(say("Data type", "نوع داده"))}<select name="admin-udf-type">${typeOptions}</select></label>
      <label>${escapeHtml(say("Unit", "واحد"))}<input name="admin-udf-unit" value="${escapeHtml(state.udfDraft.unit ?? "")}" placeholder="${escapeHtml(say("Optional", "اختیاری"))}"></label>
      <label>${escapeHtml(say("Allowed values", "مقادیر مجاز"))}<input name="admin-udf-values" value="${escapeHtml(state.udfDraft.allowedValues.join(", "))}" placeholder="${escapeHtml(say("Comma separated, enum only", "جدا با ویرگول، فقط enum"))}"></label>
      <label class="cp-report-field"><input type="checkbox" name="admin-udf-writable" ${state.udfDraft.writable ? "checked" : ""}> ${escapeHtml(say("Writable", "قابل ویرایش"))}</label>
      <label class="cp-report-field"><input type="checkbox" name="admin-udf-nullable" ${state.udfDraft.nullable ? "checked" : ""}> ${escapeHtml(say("Nullable", "می‌تواند خالی باشد"))}</label>
      <div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(editing ? say("Save field", "ذخیره فیلد") : say("Create field", "ایجاد فیلد"))}</button>` : ""}${editing || state.udfMode === "create" ? `<button type="button" data-admin-action="cancel-udf">${escapeHtml(say("Cancel", "لغو"))}</button>` : ""}</div>
    </form>`;
    const rows = state.udfs
      .map(
        (udf) =>
          `<tr data-admin-udf-row data-udf-id="${escapeHtml(udf.udfId)}"><td><strong>${escapeHtml(udf.udfId)}</strong><br><span>${escapeHtml(udf.displayName)}</span></td><td>${escapeHtml(udf.subjectArea)}</td><td>${escapeHtml(udf.dataType)}</td><td>${udf.writable ? escapeHtml(say("Yes", "بله")) : escapeHtml(say("No", "خیر"))}</td><td>${escapeHtml(udf.allowedValues.join(", "))}</td><td>${canAdmin ? `<button type="button" data-admin-udf-edit="${escapeHtml(udf.udfId)}">${escapeHtml(say("Edit", "ویرایش"))}</button>` : ""}</td></tr>`,
      )
      .join("");
    const body = state.udfs.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr><th>${escapeHtml(say("Field", "فیلد"))}</th><th>${escapeHtml(say("Subject area", "حوزه"))}</th><th>${escapeHtml(say("Type", "نوع"))}</th><th>${escapeHtml(say("Writable", "ویرایش‌پذیر"))}</th><th>${escapeHtml(say("Allowed values", "مقادیر مجاز"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
      : `<div class="cp-calendar-empty" data-admin-udf-empty>${escapeHtml(say("No user-defined fields are defined for this subject area.", "هیچ فیلد سفارشی برای این حوزهٔ موضوع تعریف نشده است."))}</div>`;
    return `<label class="cp-register-notice">${escapeHtml(say("Definitions are stored per project revision through the versioned field registry. Only a project administrator can change them.", "تعریف‌ها برای هر نسخهٔ پروژه در ثبت نسخه‌دار فیلد ذخیره می‌شوند و فقط مدیر پروژه می‌تواند آن‌ها را تغییر دهد."))}</label>
      ${form}${body}`;
  }

  /**
   * The Security Profiles dialog (G57530-01 pp. 76-78).
   *
   * Left: the profile list with Add, Delete, Name and the Default checkbox.
   * Right: the privilege options of the selected profile, grouped as the guide
   * groups them and carrying its page reference, so a row can be checked against
   * the printed definition. The locked Admin/Project Superuser pair is shown
   * complete and uneditable (p. 61).
   */
  function renderSecurity(): string {
    if (state.securityError && !state.security) {
      return `<p class="cp-register-notice" role="alert" data-admin-security-error>${escapeHtml(say("Security profiles are not available in this workspace", "پروفایل‌های امنیتی در این محیط در دسترس نیست"))} (${escapeHtml(state.securityError)})</p>`;
    }
    const view = state.security;
    if (!view) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("Reading security profiles…", "در حال خواندن پروفایل‌های امنیتی…"))}</div>`;
    }
    const scopeSwitch = (["global", "project"] as SecurityScope[])
      .map(
        (scope) =>
          `<button type="button" data-admin-security-scope="${scope}" aria-pressed="${view.scope === scope}" class="${view.scope === scope ? "is-active" : ""}">${escapeHtml(scope === "global" ? say("Global Profiles", "پروفایل‌های جهانی") : say("Project Profiles", "پروفایل‌های پروژه"))}</button>`,
      )
      .join("");
    // "Add" opens an empty profile, so the grid must describe the draft rather
    // than fall back to the first (locked, shipped) row of the list.
    const creating = state.securityMode === "create";
    const selected = creating
      ? undefined
      : view.profiles.find((profile) => profile.profileId === state.securityDraft.profileId) ??
        view.profiles[0];
    const draftIsSelected = creating || state.securityDraft.profileId === selected?.profileId;
    const checked = new Set(
      draftIsSelected
        ? state.securityDraft.privileges
        : selected
          ? selected.privileges
          : [],
    );
    const listItems = view.profiles
      .map(
        (profile) =>
          `<li><button type="button" data-admin-security-profile="${escapeHtml(profile.profileId)}" aria-current="${profile.profileId === selected?.profileId}" class="${profile.profileId === selected?.profileId ? "is-active" : ""}">${escapeHtml(profile.name)}${profile.isDefault ? ` <span>${escapeHtml(say("default", "پیش‌فرض"))}</span>` : ""}${profile.isBuiltin ? ` <span>${escapeHtml(say("locked", "قفل"))}</span>` : ""}${profile.assignedUsers ? ` <span>${profile.assignedUsers} ${escapeHtml(say("users", "کاربر"))}</span>` : ""}</button></li>`,
      )
      .join("");
    const locked = !view.canEdit || (!creating && !selected?.editable);
    const uneditable = !creating && !selected?.editable;
    // A new profile needs a name before the server will accept it (p. 76); an
    // existing one is editable only when it is not shipped and the caller holds
    // Add/Edit/Delete Security Profiles (p. 63).
    const canSave =
      view.canEdit &&
      (creating ? Boolean(state.securityDraft.name.trim()) : Boolean(selected?.editable));
    const blocked = missingPrivilegePrerequisites(view.privileges, checked);
    // A box is ticked "by itself" only when no other selection drags it in. The
    // guide words those rows as "This privilege also selects …" (p. 63), so the
    // dialog marks them instead of leaving an unexplained check.
    const impliedByOthers = (key: string): boolean => {
      const without = new Set(checked);
      without.delete(key);
      return autoSelectedPrivileges(view.privileges, without).has(key);
    };
    const labelOf = (privilege: SecurityPrivilege): string =>
      locale.split("-")[0] === "fa" && privilege.labelFa ? privilege.labelFa : privilege.label;
    const blockedKeys = new Map(
      blocked.map((item) => [item.privilege.key, item.requires.map(labelOf).join(", ")]),
    );
    const ordered = view.privileges.slice().sort((left, right) => {
      if (state.securitySort === "selected") {
        const rank = (key: string): number => (checked.has(key) ? 0 : 1);
        if (rank(left.key) !== rank(right.key)) return rank(left.key) - rank(right.key);
      }
      return labelOf(left).localeCompare(labelOf(right));
    });
    const groupOf = new Map<string, SecurityPrivilege[]>();
    for (const privilege of ordered) {
      const bucket = groupOf.get(privilege.group) ?? [];
      bucket.push(privilege);
      groupOf.set(privilege.group, bucket);
    }
    const groups = view.groups
      .filter((group) => groupOf.has(group))
      .map((group) => {
        const rows = (groupOf.get(group) ?? [])
          .map((privilege) => {
            const isSet = checked.has(privilege.key);
            const implied = isSet && impliedByOthers(privilege.key);
            const blockedBy = blockedKeys.get(privilege.key);
            return `<label class="cp-priv-row" data-admin-priv-row="${escapeHtml(privilege.key)}"${blockedBy ? ` data-admin-priv-blocked="${escapeHtml(blockedBy)}"` : ""} title="${escapeHtml(blockedBy ? `${say("Requires", "پیش‌نیاز")}: ${blockedBy}` : privilege.summary)} · p. ${privilege.page}">
              <input type="checkbox" data-admin-privilege="${escapeHtml(privilege.key)}" ${isSet ? "checked" : ""} ${locked ? "disabled" : ""}>
              <span>${escapeHtml(labelOf(privilege))}</span>
              ${implied ? `<em>${escapeHtml(say("also selected", "انتخاب خودکار"))}</em>` : ""}
              <code>p. ${privilege.page}</code>
            </label>`;
          })
          .join("");
        return `<section class="cp-priv-group"><h4>${escapeHtml(group)}</h4>${rows}</section>`;
      })
      .join("");
    const nameValue = draftIsSelected ? state.securityDraft.name : (selected?.name ?? "");
    const defaultValue = draftIsSelected
      ? state.securityDraft.isDefault
      : (selected?.isDefault ?? false);
    const actions = `<div class="cp-calendar-panel-actions">
        <button type="button" data-admin-action="new-profile" ${view.canEdit ? "" : "disabled"}>${escapeHtml(say("Add", "افزودن"))}</button>
        <button type="submit" ${!canSave || state.busy ? "disabled" : ""}>${creating ? escapeHtml(say("Add profile", "افزودن پروفایل")) : escapeHtml(say("Save privileges", "ذخیرهٔ دسترسی‌ها"))}</button>
        <button type="button" data-admin-security-delete="${escapeHtml(selected?.profileId ?? "")}" ${!view.canEdit || !selected?.editable || creating ? "disabled" : ""}>${escapeHtml(say("Delete", "حذف"))}</button>
        ${creating ? `<button type="button" data-admin-action="cancel-profile">${escapeHtml(say("Cancel", "لغو"))}</button>` : ""}
        <span data-admin-privilege-count>${checked.size} / ${view.privileges.length}</span>
      </div>`;
    const blockedNotice = blocked.length
      ? `<p class="cp-register-notice" role="alert" data-admin-privilege-blocked>${escapeHtml(
          say(
            "You must assign these privileges before you can select the marked ones",
            "پیش از انتخاب گزینه‌های نشان‌دار باید این دسترسی‌ها را اختصاص دهید",
          ),
        )}: ${escapeHtml(blocked.map((item) => `${item.privilege.label} ← ${item.requires.map(labelOf).join(", ")}`).join(" · "))}</p>`
      : "";
    const appliedNotice = `<p class="cp-register-notice" data-admin-security-applied>${escapeHtml(
      say(
        `Applied to your session: ${view.effective.length} privilege(s) from ${view.assigned.length ? "the assigned profile" : `the default profile "${view.profiles.find((profile) => profile.isDefault)?.name ?? "—"}"`}`,
        `اعمال‌شده برای نشست شما: ${view.effective.length} دسترسی از ${view.assigned.length ? "پروفایل اختصاص‌یافته" : `پروفایل پیش‌فرض «${view.profiles.find((profile) => profile.isDefault)?.name ?? "—"}»`}`,
      ),
    )}</p>`;
    return `<div class="cp-register-filters" role="group" aria-label="${escapeHtml(say("Profile scope", "دامنهٔ پروفایل"))}">${scopeSwitch}
        <button type="button" data-admin-action="sort-privileges" aria-pressed="${state.securitySort === "selected"}">${escapeHtml(say("Sort by privileges", "مرتب‌سازی بر اساس دسترسی"))}</button>
      </div>
      ${uneditable && selected ? `<p class="cp-register-notice">${escapeHtml(say(`"${selected.name}" is shipped by the product and cannot be edited; apply it to a user instead.`, `«${selected.name}» محصولی است و قابل ویرایش نیست؛ آن را به کاربر اختصاص دهید.`))}</p>` : ""}
      ${blockedNotice}
      ${appliedNotice}
      <div class="cp-security-layout">
        <div class="cp-security-list"><h4>${escapeHtml(say("Profiles", "پروفایل‌ها"))}</h4><ul class="cp-security-profiles" data-admin-security-list>${listItems}</ul></div>
        <form data-admin-profile-form class="cp-security-detail">
          <label>${escapeHtml(say("Name", "نام"))}<input name="admin-profile-name" value="${escapeHtml(nameValue)}" maxlength="80" ${locked ? "disabled" : ""}></label>
          <label class="cp-check"><input type="checkbox" name="admin-profile-default" ${defaultValue ? "checked" : ""} ${locked ? "disabled" : ""}> ${escapeHtml(say("Default", "پیش‌فرض"))}</label>
          ${actions}
          <div class="cp-privilege-grid" data-admin-privilege-grid>${groups}</div>
        </form>
      </div>`;
  }

  /**
   * Admin > Users (pp. 73-76).
   *
   * The reference software puts one dialog per account with General, Contact,
   * Global Access, Project Access and Module Access tabs plus the Add, Delete,
   * Password and Count buttons, so this panel keeps that shape: the list on the
   * left, one tabbed form on the right, and the Count figure the guide prints from
   * the same window (p. 74).
   */
  function renderUsers(): string {
    if (state.usersError && !state.users) {
      return `<p class="cp-register-notice" role="alert" data-admin-users-error>${escapeHtml(say("The user directory is not available in this workspace", "فهرست کاربران در این محیط در دسترس نیست"))} (${escapeHtml(state.usersError)})</p>`;
    }
    const view = state.users;
    if (!view) {
      return `<div class="cp-calendar-empty">${escapeHtml(say("Reading users…", "در حال خواندن کاربران…"))}</div>`;
    }
    const creating = state.userMode === "create";
    const selected = creating
      ? undefined
      : view.users.find((user) => user.userId === state.userSelected) ?? view.users[0];
    const draftShowsSelected = creating || state.userDraft.userId === selected?.userId;
    const draft = draftShowsSelected ? state.userDraft : selected ? userDraftOf(selected, view.modules.map((module) => module.key)) : defaultUserDraft();
    const editable = view.canEditUsers && !selected?.isProtected;
    const locked = creating ? !view.canEditUsers : !editable;
    const labelOf = (module: { key: string; labelEn: string; labelFa: string }): string =>
      locale.split("-")[0] === "fa" && module.labelFa ? module.labelFa : module.labelEn;
    const listItems = view.users
      .map((user) => {
        const badges = [
          user.status === "inactive" ? `<span>${escapeHtml(say("inactive", "غیرفعال"))}</span>` : "",
          user.isProtected ? `<span>${escapeHtml(say("owner", "مالک"))}</span>` : "",
          user.userId === view.currentUserId ? `<span>${escapeHtml(say("you", "شما"))}</span>` : "",
        ].join("");
        return `<li><button type="button" data-admin-user="${escapeHtml(user.userId)}" aria-current="${user.userId === selected?.userId && !creating}" class="${user.userId === selected?.userId && !creating ? "is-active" : ""}">${escapeHtml(user.personalName || user.loginName)} <span class="cp-user-login">${escapeHtml(user.loginName)}</span>${badges}</button></li>`;
      })
      .join("");
    const moduleBoxes = view.modules
      .map(
        (module) =>
          `<label class="cp-priv-row" title="${escapeHtml(say("Module Access", "دسترسی به ماژول"))} · p. ${module.page}">
            <input type="checkbox" data-admin-user-module="${escapeHtml(module.key)}" ${draft.modules.includes(module.key) ? "checked" : ""} ${locked ? "disabled" : ""}>
            <span>${escapeHtml(labelOf(module))}</span><code>p. ${module.page}</code>
          </label>`,
      )
      .join("");
    const profiles = state.userGlobalProfiles;
    const globalProfiles = profiles.filter((profile) => profile.scope === "global");
    const defaultProfile = globalProfiles.find((profile) => profile.isDefault);
    const profileOptions = `<option value="">${escapeHtml(
      defaultProfile
        ? say(`Default — ${defaultProfile.name}`, `پیش‌فرض — ${defaultProfile.name}`)
        : say("Default", "پیش‌فرض"),
    )}</option>${globalProfiles
      .map(
        (profile) =>
          `<option value="${escapeHtml(profile.profileId)}" ${draft.globalProfileId === profile.profileId ? "selected" : ""}>${escapeHtml(profile.name)}</option>`,
      )
      .join("")}`;
    const nameOfProfile = (profileId: string | null): string =>
      globalProfiles.find((profile) => profile.profileId === profileId)?.name ??
      (profileId || "—");
    const counts = view.modules
      .map((module) => {
        const entry = view.counts[module.key] ?? { total: 0, loginNames: [] };
        return `<div class="cp-user-count-row" data-admin-user-count="${escapeHtml(module.key)}"><strong>${escapeHtml(labelOf(module))}</strong>: ${entry.total}${entry.loginNames.length ? ` — ${escapeHtml(entry.loginNames.join(", "))}` : ""}</div>`;
      })
      .join("");
    // p. 73: the Add dialog collects the password twice. p. 75: the Password
    // button changes it on an existing account, with the same rule applied.
    const passwordFields = `<h4>${escapeHtml(creating ? say("Password", "رمز") : say("Change Password", "تغییر رمز"))}</h4>
        <label>${escapeHtml(say("Password", "رمز"))}<input type="password" name="admin-user-password" autocomplete="new-password" maxlength="64" ${locked ? "disabled" : ""}></label>
        <label>${escapeHtml(say("Confirm Password", "تأیید رمز"))}<input type="password" name="admin-user-password-confirm" autocomplete="new-password" maxlength="64" ${locked ? "disabled" : ""}></label>
        <p class="cp-register-notice" data-admin-user-password-hint>${escapeHtml(
          view.passwordPolicy.enabled
            ? say("At least 8 characters, with one letter and one digit (p. 59).", "حداقل ۸ نویسه شامل یک حرف و یک رقم (ص ۵۹).")
            : say("1-20 characters, case-sensitive (p. 59).", "۱ تا ۲۰ نویسه، حساس به حروف (ص ۵۹)."),
        )}</p>`;
    // p. 79 names the three modes, and the Admin Superuser sentence on the same page
    // ("For Admin superusers, resource security access settings are ignored; they are
    // always granted All Resources access") is shown from the project-access answer
    // rather than from a second read, because that answer is where the server decides
    // the profile. The owner account is exempt from every one of these controls (D-44),
    // so the tab shows the exemption instead of controls that would be ignored.
    const ownerControlled = selected?.isProtected === true;
    const accessView = state.projectAccess;
    const access = accessView?.access ?? null;
    const summary = access ? projectAccessSummary(access) : null;
    const adminSuperuser = access?.mode === "all-projects";
    // The tab follows the draft, not the stored pair: p. 79's third mode is a screen
    // the operator is on before any node is ticked.
    const resourceMode = draft.resourceMode;
    const nodeMax = view.passwordPolicy.resourceNodeMax;
    const modeRows = (
      [
        ["all", "All Resources", "همه منابع", say("p. 79: access to all resources with no restriction; this option disables resource security", "ص ۷۹: دسترسی به همه منابع بدون محدودیت؛ این گزینه امنویت منبع را غیرفعال می‌کند")],
        ["none", "No Resources", "هیچ منبعی", say("p. 79: the user has no access to resources; this is the default resource access to new users", "ص ۷۹: کاربر هیچ دسترسی به منابع ندارد؛ این حالت پیش‌فرض کاربران جدید است")],
        ["selected", "Resource nodes (Selected Resources)", "گره‌های منبع (منابع انتخابی)", say("pp. 59, 79: access to the assigned nodes and their children; select up to five resource nodes", "ص ۵۹ و ۷۹: دسترسی به گره‌های انتخابی و فرزندان آن‌ها؛ تا پنج گره انتخاب کنید")],
      ] as Array<[string, string, string, string]>
    )
      .map(
        ([key, en, fa, help]) =>
          `<label class="cp-check" title="${escapeHtml(help)}"><input type="radio" name="admin-user-resource-mode" value="${key}" ${resourceMode === key ? "checked" : ""} ${locked ? "disabled" : ""}><span>${escapeHtml(say(en, fa))}</span></label>`,
      )
      .join("");
    const nodeRows = (() => {
      if (state.resourceChoices === null) {
        return `<li class="cp-calendar-empty">${escapeHtml(say("Reading the resource hierarchy…", "در حال خواندن سلسله‌مراتب منابع…"))}</li>`;
      }
      const choices = state.resourceChoices;
      if (!choices.length) {
        return `<li class="cp-calendar-empty">${escapeHtml(
          state.resourceChoicesError
            ? `${say("The resource dictionary is not available in this workspace", "فهرست منابع در این محیط در دسترس نیست")} (${state.resourceChoicesError})`
            : say("The resource dictionary has no nodes (p. 79).", "فهرست منابع گره‌ای ندارد (ص ۷۹)."),
        )}</li>`;
      }
      // p. 79: "the administrator assigns each user to one or more resource nodes in the
      // resource hierarchy. These are the user's root nodes… the user has access to the
      // root node and all of its children." So the list is the hierarchy, and each node
      // says how many children a tick on it carries.
      const listed = resourceNodeTree(choices)
        .map(
          ({ entry, depth, descendants }) =>
            `<li><label class="cp-check cp-resource-node" style="padding-inline-start:${depth * 14}px"><input type="checkbox" data-admin-user-node="${escapeHtml(entry.resourceId)}" ${draft.resourceNodes.includes(entry.resourceId) ? "checked" : ""} ${locked ? "disabled" : ""}><span>${escapeHtml(entry.name || entry.resourceId)}</span><code>${escapeHtml(entry.resourceId)}</code>${descendants ? `<em data-admin-resource-children>${descendants} ${escapeHtml(say("children (p. 79)", "زیرمجموعه (ص ۷۹)"))}</em>` : ""}</label></li>`,
        )
        .join("");
      // A stored node the dictionary no longer lists stays visible and ticked so a save
      // cannot silently drop it; p. 79 says a deleted resource means "no access", which is
      // the server's answer, not something the panel should pretend away.
      const stale = draft.resourceNodes
        .filter((id) => !choices.some((entry) => entry.resourceId === id))
        .map(
          (id) =>
            `<li><label class="cp-check cp-resource-node"><input type="checkbox" data-admin-user-node="${escapeHtml(id)}" checked ${locked ? "disabled" : ""}><span>${escapeHtml(id)}</span><em>${escapeHtml(say("not in the resource dictionary (p. 79)", "در فهرست منابع نیست (ص ۷۹)"))}</em></label></li>`,
        )
        .join("");
      return listed + stale;
    })();
    const resourcePanel = `<h4>${escapeHtml(say("Resource Access", "دسترسی به منبع"))}</h4>
        <div class="cp-privilege-grid cp-resource-modes" data-admin-resource-modes>${modeRows}</div>
        ${adminSuperuser ? `<p class="cp-register-notice" role="status" data-admin-resource-superuser>${escapeHtml(say("An Admin Superuser is always granted All Resources; these settings are ignored (p. 79).", "پروفایل Admin Superuser همیشه به همهٔ منابع دسترسی دارد؛ این تنظیمات نادیده گرفته می‌شود (ص ۷۹)."))}</p>` : ""}
        ${ownerControlled ? `<p class="cp-register-notice" data-admin-resource-owner>${escapeHtml(say("No resource filter applies to the platform owner (D-44).", "هیچ فیلتر منبعی روی مالک پلتفرم اعمال نمی‌شود (D-44)."))}</p>` : ""}
        ${
          resourceMode === "selected"
            ? `<p class="cp-register-notice" data-admin-resource-count>${draft.resourceNodes.length} / ${nodeMax} ${escapeHtml(say("nodes (p. 59: select up to five resource nodes).", "گره (ص ۵۹: تا پنج گرهٔ منبع انتخاب کنید)."))}</p>
        <ul class="cp-resource-tree" data-admin-resource-tree>${nodeRows}</ul>
        <label>${escapeHtml(say("Resource Nodes", "گره‌های منبع"))}<input name="admin-user-nodes" value="${escapeHtml(draft.resourceNodes.join(", "))}" ${locked ? "disabled" : ""}></label>`
            : ""
        }`;
    const accessRows = accessView
      ? accessView.rows
          .map(
            (row) =>
              `<tr data-admin-access-row="${escapeHtml(row.obsId)}"><td>${escapeHtml(row.elementName || row.obsId)}${row.elementCode ? ` <code>${escapeHtml(row.elementCode)}</code>` : ""}${row.elementMissing ? `<em> ${escapeHtml(say("element missing (p. 60)", "عنصر موجود نیست (ص ۶۰)"))}</em>` : ""}</td><td>${escapeHtml(row.managerName || row.managerId || "—")}</td><td>${escapeHtml(row.profileName || row.profileId || "—")}${row.isProjectSuperuser ? ` <span>${escapeHtml(say("Project Superuser", "ارشد پروژه"))}</span>` : ""}</td><td>${row.projects.length ? `${row.projects.length} — ${escapeHtml(row.projects.slice(0, 3).map((project) => project.name).join(", "))}` : "—"}</td><td><code>p. ${row.page}</code></td><td>${ownerControlled ? "" : `<button type="button" data-admin-access-remove="${escapeHtml(row.obsId)}" ${editable ? "" : "disabled"}>${escapeHtml(say("Remove", "حذف"))}</button>`}</td></tr>`,
          )
          .join("")
      : "";
    const assignPanel =
      state.assignOpen && accessView
        ? `<div class="cp-privilege-grid cp-access-assign" data-admin-access-assign-panel>
            <label>${escapeHtml(say("Project security profile", "پروفایل امنیتی پروژه"))}<select name="admin-project-access-profile" ${editable ? "" : "disabled"}>${
              state.userProjectProfiles.length
                ? state.userProjectProfiles
                    .map(
                      (profile) =>
                        `<option value="${escapeHtml(profile.profileId)}" ${state.assignProfileId === profile.profileId ? "selected" : ""}>${escapeHtml(profile.name)}</option>`,
                    )
                    .join("")
                : `<option value="">${escapeHtml(say("No project profile", "پروفایل پروژه‌ای نیست"))}</option>`
            }</select></label>
            ${
              accessView.elementsWithoutRow.length
                ? accessView.elementsWithoutRow
                    .map(
                      (element) =>
                        `<button type="button" data-admin-access-element="${escapeHtml(element.obsId)}" ${editable && state.assignProfileId ? "" : "disabled"} title="${escapeHtml(say("Assign this OBS element with the selected profile (p. 59, step 5).", "این عنصر OBS را با پروفایل انتخابی اختصاص دهید (ص ۵۹، گام ۵)."))}">+ ${escapeHtml(element.name)}</button>`,
                    )
                    .join("")
                : `<p class="cp-register-notice">${escapeHtml(say("Every OBS element already holds a row (p. 78).", "همهٔ عناصر OBS ردیف دارند (ص ۷۸)."))}</p>`
            }
            <button type="button" data-admin-access-cancel>${escapeHtml(say("Cancel", "لغو"))}</button>
          </div>`
        : "";
    const projectPanel = `<h4>${escapeHtml(say("Project Access", "دسترسی به پروژه"))}</h4>
        <p class="cp-register-notice" role="status" data-admin-access-summary>${
          summary
            ? `${escapeHtml(say(summary.en, summary.fa))} ${summary.citation}`
            : state.projectAccessError
              ? `${escapeHtml(say("Project access is not available in this workspace", "دسترسی پروژه در این محیط در دسترس نیست"))} (${escapeHtml(state.projectAccessError)})`
              : escapeHtml(say("Reading project access…", "در حال خواندن دسترسی پروژه…"))
        }</p>
        ${
          ownerControlled
            ? `<p class="cp-register-notice" data-admin-access-owner>${escapeHtml(say("The platform owner is exempt from project profiles, resource filters and menu limits (D-44), so this tab holds no row for the account.", "مالک پلتفرم از پروفایل‌های پروژه، فیلتر منابع و محدودیت منو مستثنی است (D-44)؛ بنابراین این تب ردیفی برای این حساب ندارد."))}</p>`
            : `<table class="cp-user-access-table" data-admin-access-table>
            <thead><tr><th>${escapeHtml(say("OBS Element", "عنصر OBS"))}</th><th>${escapeHtml(say("Responsible Manager", "مدیر مسئول"))}</th><th>${escapeHtml(say("Project Profile", "پروفایل پروژه"))}</th><th>${escapeHtml(say("Projects", "پروژه‌ها"))}</th><th>${escapeHtml(say("Help", "راهنما"))}</th><th></th></tr></thead>
            <tbody>${accessRows || `<tr><td colspan="6">${escapeHtml(say("No project access row is assigned (p. 78).", "ردیف دسترسی پروژه‌ای اختصاص نیافته است (ص ۷۸)."))}</td></tr>`}</tbody>
          </table>
          ${
            accessView && accessView.projectRows.length
              ? `<p class="cp-register-notice" data-admin-access-project-rows>${escapeHtml(say("Stored project-keyed rows", "ردیف‌های ذخیره‌شده بر پایهٔ پروژه"))}: ${accessView.projectRows.length} — ${escapeHtml(accessView.projectRows.slice(0, 3).map((row) => row.name || row.projectId).join(", "))}</p>`
              : ""
          }
          <div class="cp-calendar-panel-actions">
            <button type="button" data-admin-access-assign ${editable && !state.assignOpen ? "" : "disabled"}>${escapeHtml(say("Assign", "اختصاص"))}</button>
            <span data-admin-access-hint>${escapeHtml(say("Assign puts an OBS element (responsible manager) on the account with a project profile (p. 59, step 5).", "اختصاص، عنصر OBS (مدیر مسئول) را با پروفایل پروژه روی حساب می‌گذارد (ص ۵۹، گام ۵)."))}</span>
          </div>
          ${assignPanel}`
        }`;
    const saveLabel = creating ? say("Add user", "افزودن کاربر") : say("Save user", "ذخیره کاربر");
    return `<div class="cp-security-layout cp-users-layout">
      <div class="cp-security-list">
        <div class="cp-register-filters cp-user-filters">
          <label>${escapeHtml(say("Search", "جستجو"))}<input type="search" name="admin-user-search" value="${escapeHtml(state.userFilters.query)}" placeholder="${escapeHtml(say("Login or name", "نام کاربری یا نام"))}"></label>
          <label>${escapeHtml(say("Status", "وضعیت"))}<select name="admin-user-status"><option value="">${escapeHtml(say("All", "همه"))}</option><option value="active" ${state.userFilters.status === "active" ? "selected" : ""}>${escapeHtml(say("Active", "فعال"))}</option><option value="inactive" ${state.userFilters.status === "inactive" ? "selected" : ""}>${escapeHtml(say("Inactive", "غیرفعال"))}</option></select></label>
          <label>${escapeHtml(say("Module", "ماژول"))}<select name="admin-user-module-filter"><option value="">${escapeHtml(say("All", "همه"))}</option>${view.modules.map((module) => `<option value="${escapeHtml(module.key)}" ${state.userFilters.module === module.key ? "selected" : ""}>${escapeHtml(labelOf(module))}</option>`).join("")}</select></label>
        </div>
        <ul class="cp-security-profiles" data-admin-user-list>${listItems || `<li class="cp-calendar-empty">${escapeHtml(say("No user matches this filter", "کاربری با این فیلتر نیست"))}</li>`}</ul>
        <div class="cp-calendar-panel-actions">
          <button type="button" data-admin-action="new-user" ${view.canEditUsers ? "" : "disabled"}>${escapeHtml(say("Add", "افزودن"))}</button>
          <button type="button" data-admin-user-delete="${escapeHtml(selected?.userId ?? "")}" ${editable && selected && selected.userId !== view.currentUserId ? "" : "disabled"}>${escapeHtml(say("Delete", "حذف"))}</button>
          <button type="button" data-admin-user-password="${escapeHtml(selected?.userId ?? "")}" ${editable && selected ? "" : "disabled"}>${escapeHtml(say("Password", "رمز"))}</button>
        </div>
        <div class="cp-user-counts" data-admin-user-counts>${counts}</div>
      </div>
      ${selected?.isProtected ? `<p class="cp-register-notice" role="status" data-admin-user-protected>${escapeHtml(say("The platform owner's account is not managed from this window; its password, email, status, modules and profile cannot be changed here.", "حساب مالک پلتفرم از این پنجره مدیریت نمی‌شود؛ رمز، رایانامه، وضعیت، ماژول‌ها و پروفایل آن اینجا تغییر نمی‌کند."))}</p>` : ""}
      <form data-admin-user-form class="cp-security-detail">
        <h4>${escapeHtml(say("General", "عمومی"))}</h4>
        <label>${escapeHtml(say("Login Name", "نام کاربری"))}<input name="admin-user-login" value="${escapeHtml(draft.loginName)}" maxlength="255" ${creating ? "" : "readonly"} ${locked ? "disabled" : ""}></label>
        <label>${escapeHtml(say("Personal Name", "نام نمایشی"))}<input name="admin-user-name" value="${escapeHtml(draft.personalName)}" maxlength="100" ${locked ? "disabled" : ""}></label>
        <label>${escapeHtml(say("Status", "وضعیت"))}<select name="admin-user-state" ${locked ? "disabled" : ""}><option value="active" ${draft.status === "active" ? "selected" : ""}>${escapeHtml(say("Active", "فعال"))}</option><option value="inactive" ${draft.status === "inactive" ? "selected" : ""}>${escapeHtml(say("Inactive", "غیرفعال"))}</option></select></label>
        <h4>${escapeHtml(say("Contact", "تماس"))}</h4>
        <label>${escapeHtml(say("Email", "رایانامه"))}<input name="admin-user-email" type="email" value="${escapeHtml(draft.email)}" ${locked ? "disabled" : ""}></label>
        <label>${escapeHtml(say("Office Phone", "تلفن دفتر"))}<input name="admin-user-phone" maxlength="30" value="${escapeHtml(draft.officePhone)}" ${locked ? "disabled" : ""}></label>
        <label>${escapeHtml(say("Resource ID", "شناسه منبع"))}<input name="admin-user-resource" maxlength="64" value="${escapeHtml(draft.calendarResourceId)}" ${locked ? "disabled" : ""}></label>
        <h4>${escapeHtml(say("Module Access", "دسترسی به ماژول"))}</h4>
        <div class="cp-privilege-grid" data-admin-user-modules>${moduleBoxes}</div>
        <h4>${escapeHtml(say("Global Access", "دسترسی جهانی"))}</h4>
        <label>${escapeHtml(say("Global Profile", "پروفایل جهانی"))}<select name="admin-user-profile" ${locked ? "disabled" : ""}>${profileOptions || `<option value="">${escapeHtml(say("No profile", "پروفایلی نیست"))}</option>`}</select></label>
        <p class="cp-register-notice">${escapeHtml(say("Effective privileges are applied as soon as the profile is saved.", "دسترسی‌های مؤثر بلافاصله پس از ذخیرهٔ پروفایل اعمال می‌شوند."))} ${selected ? `— ${escapeHtml(nameOfProfile(selected.globalProfileId))}` : ""}</p>
        ${resourcePanel}
        ${projectPanel}
        ${passwordFields}
        <div class="cp-calendar-panel-actions">
          <button type="submit" ${locked || state.busy ? "disabled" : ""}>${escapeHtml(saveLabel)}</button>
          ${creating ? `<button type="button" data-admin-action="cancel-user">${escapeHtml(say("Cancel", "لغو"))}</button>` : ""}
          <span data-admin-user-meta>${selected ? `${escapeHtml(say("Revision", "نسخه"))} ${selected.revision}` : ""}</span>
        </div>
      </form>
    </div>`;
  }

  function renderMatrix(): string {
    if (!state.matrix) {
      return `<p class="cp-register-notice" role="alert">${escapeHtml(say("The permission matrix is not available.", "ماتریس دسترسی در دسترس نیست."))}</p>`;
    }
    const matrix = state.matrix;
    const head = matrix.roles.map((role) => `<th scope="col">${escapeHtml(role.role)}</th>`).join("");
    const rows = matrix.permissions
      .map((permission) => {
        const cells = matrix.roles
          .map(
            (role) =>
              `<td data-admin-grant="${escapeHtml(role.role)}">${role.permissions.includes(permission) ? "✓" : "—"}</td>`,
          )
          .join("");
        return `<tr data-admin-permission="${escapeHtml(permission)}"><th scope="row">${escapeHtml(permission)}</th>${cells}</tr>`;
      })
      .join("");
    return `<p class="cp-register-notice">${escapeHtml(say("The matrix is generated from the same authorization policy that enforces every API call; it is not a separate editable copy.", "این ماتریس از همان سیاست دسترسی که هر فراخوانی API را اعمال می‌کند تولید می‌شود و نسخهٔ قابل ویرایش جداگانه نیست."))}</p>
      <div class="cp-table-scroll"><table class="cp-register-table" data-admin-matrix><thead><tr><th>${escapeHtml(say("Permission", "دسترسی"))}</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderCalendars(): string {
    // p.21 opens Admin, Financial Period Calendars on a table whose columns the guide
    // names in Ch.14: a Financial Period Calendar Name and one Default per row, so the
    // register is shown as rows and the Add/Modify form below them carries those fields.
    const disabled = canAdmin ? "" : "disabled";
    const editing = state.calendarEditingId !== null;
    const adding = state.calendarMode === "create";
    const inForce = state.calendars.find(
      (calendar) => calendar.calendarId === state.calendarInForceId,
    );
    const status = state.calendarError
      ? `<p class="cp-register-notice" role="alert" data-admin-calendar-error>${escapeHtml(
          `${say("The financial period calendar register could not be read", "ثبت تقویم‌های دورهٔ مالی خوانده نشد")} — ${calendarFailure(say, state.calendarError)}`,
        )}</p>`
      : `<p class="cp-register-notice" data-admin-calendar-in-force>${escapeHtml(
          state.calendarInForceId
            ? say(
                `The financial periods of this project are cut along ${inForce?.name ?? state.calendarInForceId}${state.calendarAssigned ? ", the calendar assigned to it in the Assign Financial Period Calendars dialog" : ", the default calendar, because this project has none assigned"} (Ch. 14, p. 21).`,
                `دوره‌های مالی این پروژه بر پایهٔ ${inForce?.name ?? state.calendarInForceId}${state.calendarAssigned ? "، تقویمی که در پنجرهٔ انتساب به این پروژه داده شده" : "، تقویم پیش‌فرض، زیرا این پروژه تقویمی انتساب ندارد"} بریده می‌شوند (باب ۱۴، ص ۲۱).`,
              )
            : say(
                "This project has no financial period calendar in force, because the organization has none yet (p. 21).",
                "این پروژه تقویم دورهٔ مالی جاری ندارد، زیرا سازمان هنوز هیچ‌کدام ندارد (ص ۲۱).",
              ),
        )}</p>`;
    const rows = state.calendars
      .map(
        (calendar) =>
          `<tr data-admin-calendar-row data-calendar-id="${escapeHtml(calendar.calendarId)}" data-selected="${state.calendarPickedId === calendar.calendarId ? "1" : ""}"><td><input type="radio" name="admin-calendar-pick" data-admin-calendar-pick="${escapeHtml(calendar.calendarId)}" ${state.calendarPickedId === calendar.calendarId ? "checked" : ""} ${canAdmin && !state.busy ? "" : "disabled"}></td><td><button type="button" data-admin-calendar-edit="${escapeHtml(calendar.calendarId)}" ${canAdmin ? "" : "disabled"}><strong>${escapeHtml(calendar.name)}</strong><br><span>${escapeHtml(calendar.calendarId)}</span></button></td><td><input type="radio" name="admin-calendar-default" data-admin-calendar-default="${escapeHtml(calendar.calendarId)}" ${calendar.isDefault ? "checked" : ""} ${canAdmin && !state.busy ? "" : "disabled"}></td><td>${canAdmin ? `<button type="button" data-admin-calendar-delete="${escapeHtml(calendar.calendarId)}" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Delete", "حذف"))}</button>` : ""}</td></tr>`,
      )
      .join("");
    const body = state.calendars.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr><th>${escapeHtml(say("Assign", "انتساب"))}</th><th>${escapeHtml(say("Financial Period Calendar Name", "نام تقویم دورهٔ مالی"))}</th><th>${escapeHtml(say("Default", "پیش‌فرض"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
      : `<div class="cp-calendar-empty" data-admin-calendar-empty>${escapeHtml(
          say(
            "No financial period calendars are defined for this organization. Click Add, give the calendar a name, and mar one Default (p. 21).",
            "هیچ تقویم دورهٔ مالی برای این سازمان تعریف نشده است. بیافزایید، نام بدهید و یکی را پیش‌فرض علامت بزنید (ص ۲۱).",
          ),
        )}</div>`;
    // Ch.14, Assign Financial Period Calendars: a selection plus OK. Cancel is the
    // same window leaving the project on whatever it already used.
    const assign = canAdmin
      ? `<div class="cp-calendar-panel-actions"><button type="button" data-admin-calendar-assign ${state.calendarPickedId && !state.busy ? "" : "disabled"}>${escapeHtml(say("Assign the selected calendar to this project", "انتساب تقویم انتخابی به این پروژه"))}</button><button type="button" data-admin-calendar-unassign ${state.calendarAssigned && !state.busy ? "" : "disabled"}>${escapeHtml(say("Return this project to the default calendar", "بازگرداندن این پروژه به تقویم پیش‌فرض"))}</button></div>`
      : "";
    // p.21 steps 2-4 add a calendar with a name and the Default option; p.22 step 2
    // modifies the selected one, which is why the ID stays put once the row exists.
    const form = `<form data-admin-calendar-form class="cp-expense-fields">
      <label>${escapeHtml(say("Calendar ID", "شناسه تقویم"))}<input name="admin-calendar-id" value="${escapeHtml(state.calendarDraft.calendarId)}" ${editing ? "disabled" : disabled}></label>
      <label>${escapeHtml(say("Financial Period Calendar Name", "نام تقویم دورهٔ مالی"))}<input name="admin-calendar-name" value="${escapeHtml(state.calendarDraft.name)}" ${disabled}></label>
      <label>${escapeHtml(say("Default", "پیش‌فرض"))}<input name="admin-calendar-is-default" type="checkbox" ${state.calendarDraft.isDefault ? "checked" : ""} ${disabled}></label>
      ${editing ? `<p class="cp-register-notice">${escapeHtml(say("Modify renames the selected calendar and keeps its identity (p. 22); marking another row Default moves the flag, because p. 21 speaks of one default calendar for the organization.", "تغییر، نام همان تقویم انتخابی را عوض می‌کند و شناسهٔ آن می‌ماند (ص ۲۲)؛ علامت‌زدن ردیفِ دیگری به‌عنوان پیش‌فرض علامت را منتقل می‌کند، زیرا ص ۲۱ تنها یک تقویم پیش‌فرض برای سازمان می‌شناسد."))}</p>` : ""}
      <div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(editing ? say("Save calendar", "ذخیره تقویم") : say("Add calendar", "افزودن تقویم"))}</button>${adding || editing ? `<button type="button" data-admin-action="cancel-calendar">${escapeHtml(say("Cancel", "لغو"))}</button>` : ""}</div>` : ""}
    </form>`;
    return `${status}${assign}${form}${body}`;
  }

  /**
   * Admin, Admin Preferences, Consent Notice tab (ch.12 printed p.2, ch.14 p.38).
   *
   * Step 3 selects a consent type from the list, step 4a enters the text in the
   * Consent Message area and step 4b ticks Enable Consent Notice. Modify, Print,
   * Copy and Preview of that text are the desktop editor's own commands, so the
   * tab writes only the message and the flag (Decision Register D-507).
   */
  function renderConsent(): string {
    if (state.consentError) {
      return `<p class="cp-register-notice" role="alert" data-admin-consent-error>${escapeHtml(
        `${say("The consent notice register could not be read", "ثبت پیام‌های اعلام رضایت خوانده نشد")} — ${consentFailure(say, state.consentError)}`,
      )}</p>`;
    }
    const disabled = canAdmin ? "" : "disabled";
    const selected =
      state.consentNotices.find((row) => row.consentType === state.consentSelected)
      ?? state.consentNotices[0];
    if (!selected) {
      return `<div class="cp-calendar-empty" data-admin-consent-empty>${escapeHtml(
        say(
          "The five consent notice types could not be read from this project.",
          "پنج نوع اعلام رضایت از این پروژه خوانده نشد.",
        ),
      )}</div>`;
    }
    // p.2 step 3 is a list the administrator selects from; the five printed types
    // are always offered, which is why the register reads back as five rows.
    const list = state.consentNotices
      .map(
        (row) =>
          `<li><label><input type="radio" name="admin-consent-type" data-admin-consent-type="${escapeHtml(row.consentType)}" ${row.consentType === selected.consentType ? "checked" : ""} ${disabled}> <strong>${escapeHtml(row.label)}</strong>${row.isEnabled ? "" : ` <span>${escapeHtml(say("not enabled", "فعال نیست"))}</span>`}</label></li>`,
      )
      .join("");
    const editing = state.consentNoticeMode === "edit";
    const saving = editing ? state.consentDraft : { consentType: selected.consentType, message: selected.message, isEnabled: selected.isEnabled };
    const form = `<form data-admin-consent-form class="cp-expense-fields">
      <label>${escapeHtml(say("Consent Message", "متن اعلام رضایت"))}<textarea name="admin-consent-message" rows="6" data-admin-consent-message ${editing ? disabled : `${disabled} readonly`}>${escapeHtml(saving.message)}</textarea></label>
      <label class="cp-report-field"><input type="checkbox" name="admin-consent-enabled" data-admin-consent-enabled ${saving.isEnabled ? "checked" : ""} ${editing ? disabled : `${disabled} disabled`}> ${escapeHtml(say("Enable Consent Notice", "فعال‌سازی اعلام رضایت"))}</label>
      <div class="cp-calendar-panel-actions">${canAdmin ? (editing ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Save notice", "ذخیره پیام"))}</button><button type="button" data-admin-action="cancel-consent">${escapeHtml(say("Cancel", "لغو"))}</button>` : `<button type="button" data-admin-action="modify-consent" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Modify", "تغییر"))}</button>`) : ""}<span data-admin-consent-meta>${escapeHtml(say("Revision", "نسخه"))} ${selected.revision}${selected.updatedBy ? ` · ${escapeHtml(selected.updatedBy)}` : ""}</span></div>
    </form>`;
    // ch.14 printed p.112: the same notice is answered by the user on their own
    // Personal Information tab, and Preview (D-507) means the user sees exactly the
    // stored text, so the panel repeats that text instead of summarising it.
    const mine = state.consentMine;
    const minePanel = state.consentMineError
      ? `<p class="cp-register-notice" role="alert" data-admin-consent-mine-error>${escapeHtml(
        `${say("Your own consent status could not be read", "وضعیت رضایت شما خوانده نشد")} — ${consentFailure(say, state.consentMineError)}`,
      )}</p>`
      : mine && mine.consentType === selected.consentType
        ? `<div class="cp-security-detail" data-admin-consent-mine>
          <p class="cp-register-notice" data-admin-consent-preview>${escapeHtml(
            mine.message
            || say(
              "No consent message is stored for this type yet.",
              "هنوز برای این نوع متنی ذخیره نشده است.",
            ),
          )}</p>
          <p data-admin-consent-mine-status>${escapeHtml(say("Your status", "وضعیت شما"))}: ${escapeHtml(consentStatusText(say, mine.status))}${mine.required ? "" : ` · ${escapeHtml(say("you are not asked for this type", "این نوع از شما پرسیده نمی‌شود"))}`}</p>
          <div class="cp-calendar-panel-actions">${mine.required ? `<button type="button" data-admin-consent-answer="${escapeHtml(mine.consentType)}" data-admin-consent-decision="accepted" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Accept", "پذیرش"))}</button><button type="button" data-admin-consent-answer="${escapeHtml(mine.consentType)}" data-admin-consent-decision="rejected" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Decline", "رد"))}</button>` : ""}<button type="button" data-admin-action="forget-my-consent" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Forget User Acceptance", "فراموش کردن پذیرش کاربر"))}</button></div>
          <p class="cp-register-notice">${escapeHtml(
            say(
              "Forget User Acceptance withdraws your previous agreements to consent notices (Ch. 14, p. 112), and refusing the login notice denies access to P6 Professional (Getting Started, p. 1).",
              "«فراموش کردن پذیرش کاربر» توافق‌های قبلی شما را برمی‌دارد (باب ۱۴، ص ۱۱۲)، و رد کردن اعلام رضایت صفحهٔ ورود دسترسی به P6 Professional را می‌بندد (شروع، ص ۱).",
            ),
          )}</p>
        </div>`
        : "";
    return `<p class="cp-register-notice" data-admin-consent-hint>${escapeHtml(
      say(
        "Once a user has accepted a consent notice type, they will no longer see that notice unless the text has been modified since they accepted it (Ch. 14, p. 38).",
        "کاربری که یک نوع اعلام رضایت را پذیرفته، تا زمانی که متن آن پس از پذیرش تغییر نکرده باشد، دوباره آن را نمی‌بیند (باب ۱۴، ص ۳۸).",
      ),
    )}</p>
    <div class="cp-register-filters"><ul data-admin-consent-list>${list}</ul></div>
    ${form}
    ${minePanel}
    <p class="cp-register-notice">${escapeHtml(
      selected.revision === 0
        ? say(
            "This type has not been configured yet; saving writes its first row (p. 2).",
            "این نوع هنوز تنظیم نشده است؛ ذخیره کردن نخستین رکورد آن را می‌سازد (ص ۲).",
          )
        : say(
            "Users see this text only while Enable Consent Notice is checked (p. 38).",
            "کاربران این متن را فقط وقتی «فعال‌سازی اعلام رضایت» علامت دارد می‌بینند (ص ۳۸).",
          ),
    )}</p>`;
  }

  /**
   * Admin, Consent Notices, Status of User Acceptance tab (ch.12 printed p.3).
   *
   * ch.14 printed p.168 names the columns — Personal Name, Status, Modified Date,
   * User Email Address and Office Phone — and three commands. Forget All User
   * Acceptance and Email are writes this server owns; Email records the audience
   * the tab is showing rather than delivering anything, because no mail
   * transport exists. Print is the window's own dialog over this very table.
   */
  function renderConsentStatus(): string {
    if (state.consentAcceptanceError) {
      return `<p class="cp-register-notice" role="alert" data-admin-consent-acceptance-error>${escapeHtml(
        `${say("The acceptance status could not be read", "وضعیت پذیرش خوانده نشد")} — ${consentFailure(say, state.consentAcceptanceError)}`,
      )}</p>`;
    }
    const grid = state.consentAcceptance;
    const typeOptions = CONSENT_TYPES.map(
      (type) =>
        `<option value="${type}" ${grid?.consentType === type ? "selected" : ""}>${escapeHtml(CONSENT_TYPE_LABELS[type])}</option>`,
    ).join("");
    const chooser = `<div class="cp-register-filters"><label>${escapeHtml(say("Consent type", "نوع اعلام رضایت"))}<select name="admin-consent-status-type" data-admin-consent-status-type>${typeOptions}</select></label></div>`;
    if (!grid) {
      return `${chooser}<div class="cp-calendar-empty" data-admin-consent-acceptance-empty>${escapeHtml(
        say("Select a consent type to see who has answered it.", "یک نوع اعلام رضایت را انتخاب کنید تا ببینید چه کسانی پاسخ داده‌اند."),
      )}</div>`;
    }
    const rows = grid.rows
      .map(
        (row) =>
          `<tr data-admin-consent-acceptance-row data-user-id="${escapeHtml(row.userId)}"><td>${escapeHtml(row.personalName)}</td><td>${escapeHtml(consentStatusText(say, row.status))}</td><td>${escapeHtml(row.respondedAt || "—")}</td><td>${escapeHtml(row.email || "—")}</td><td>${escapeHtml(row.officePhone || "—")}</td></tr>`,
      )
      .join("");
    const counts = CONSENT_STATUSES.map(
      (status) =>
        `<span data-admin-consent-count="${status}">${escapeHtml(consentStatusText(say, status))}: ${grid.counts[status] ?? 0}</span>`,
    ).join(" ");
    // p.168: Forget All belongs to the type the tab is showing, so it is the one
    // thing that resets, and no other type loses its answers. p.3 adds Email, which
    // addresses the rows that are not Accepted; it is a write, so it keeps the same
    // ceiling. Print is the list itself and every viewer of the tab has it.
    const forget = canAdmin
      ? `<button type="button" data-admin-consent-forget-all="${escapeHtml(grid.consentType)}" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Forget All User Acceptance", "فراموش کردن پذیرش همهٔ کاربران"))}</button>`
      : "";
    const email = canAdmin
      ? `<button type="button" data-admin-consent-email="${escapeHtml(grid.consentType)}" ${state.busy ? "disabled" : ""}>${escapeHtml(say("Email", "ایمیل"))}</button>`
      : "";
    const printButton = `<button type="button" data-admin-consent-print="${escapeHtml(grid.consentType)}">${escapeHtml(say("Print", "چاپ"))}</button>`;
    const commands = `<div class="cp-calendar-panel-actions">${forget}${email}${printButton}</div>`;
    const table = grid.rows.length
      ? `<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr><th>${escapeHtml(say("Personal Name", "نام شخصی"))}</th><th>${escapeHtml(say("Status", "وضعیت"))}</th><th>${escapeHtml(say("Modified Date", "تاریخ تغییر"))}</th><th>${escapeHtml(say("User Email Address", "پست الکترونیکی کاربر"))}</th><th>${escapeHtml(say("Office Phone", "تلفن محل کار"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`
      : `<div class="cp-calendar-empty" data-admin-consent-acceptance-empty>${escapeHtml(
          say(
            "No user account has been registered, so nobody has an acceptance status yet (p. 168).",
            "هنوز هیچ حساب کاربری ثبت نشده است، پس وضعیت پذیرش کسی تعریف نشده (ص ۱۶۸).",
          ),
        )}</div>`;
    const fallback = grid.directoryAvailable
      ? ""
      : `<p class="cp-register-notice" data-admin-consent-acceptance-unjoined>${escapeHtml(
          say(
            "The user register is not reachable, so only the users who answered are listed and their name, e-mail and phone stay empty.",
            "ثبت کاربران در دسترس نیست، پس فقط کاربرانی که پاسخ داده‌اند فهرست می‌شوند و نام، پست و تلفن آن‌ها خالی می‌ماند.",
          ),
        )}</p>`;
    return `${chooser}<p class="cp-register-notice" data-admin-consent-acceptance-counts>${counts}</p>${commands}${fallback}${table}`;
  }

  function renderPeriods(): string {
    // p.24 is written around a selection: the list of financial periods is
    // multi-select and one Delete command answers the whole selection.
    const rows = state.periods
      .map(
        (period) =>
          `<tr data-admin-period-row data-period-id="${escapeHtml(period.periodId)}" data-selected="${state.periodEditingId === period.periodId ? "1" : ""}">${canAdmin ? `<td><input type="checkbox" name="admin-period-select" data-admin-period-select="${escapeHtml(period.periodId)}" ${state.periodSelected.includes(period.periodId) ? "checked" : ""} ${state.busy ? "disabled" : ""}></td>` : ""}<td><button type="button" data-admin-period-edit="${escapeHtml(period.periodId)}" ${canAdmin ? "" : "disabled"}><strong>${escapeHtml(period.periodId)}</strong><br><span>${escapeHtml(period.name)}</span></button></td><td>${escapeHtml(period.startDate)}</td><td>${escapeHtml(period.endDate)}</td><td>${escapeHtml(period.status)}</td><td>${canAdmin ? `<button type="button" data-admin-period-delete="${escapeHtml(period.periodId)}">${escapeHtml(say("Delete", "حذف"))}</button>` : ""}</td></tr>`,
      )
      .join("");
    const deleteSelected = canAdmin
      ? `<div class="cp-calendar-panel-actions"><button type="button" data-admin-period-delete-selected ${state.periodSelected.length && !state.busy ? "" : "disabled"}>${escapeHtml(say("Delete selected", "حذف انتخاب‌ها"))} (${state.periodSelected.length})</button></div>`
      : "";
    const body = state.periods.length
      ? `${deleteSelected}<div class="cp-table-scroll"><table class="cp-register-table"><thead><tr>${canAdmin ? `<th>${escapeHtml(say("Select", "انتخاب"))}</th>` : ""}<th>${escapeHtml(say("Period", "دوره"))}</th><th>${escapeHtml(say("Start", "شروع"))}</th><th>${escapeHtml(say("End", "پایان"))}</th><th>${escapeHtml(say("Status", "وضعیت"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`
      : `<div class="cp-calendar-empty" data-admin-period-empty>${escapeHtml(say("No financial periods are stored for this project.", "هیچ دورهٔ مالی برای این پروژه ذخیره نشده است."))}</div>`;
    const disabled = canAdmin ? "" : "disabled";
    const editing = state.periodEditingId !== null;
    // p.22: "You cannot modify the start and end dates of a financial period
    // after you create it", but "Click on a period in the Period Name column to
    // edit the name." So an open period keeps its identity, dates and status.
    const stored = editing ? "disabled" : disabled;
    const form = `<form data-admin-period-form class="cp-expense-fields">
      <label>${escapeHtml(say("Period ID", "شناسه دوره"))}<input name="admin-period-id" value="${escapeHtml(state.periodDraft.periodId)}" ${stored}></label>
      <label>${escapeHtml(say("Name", "نام"))}<input name="admin-period-name" value="${escapeHtml(state.periodDraft.name)}" ${disabled}></label>
      <label>${escapeHtml(say("Start date", "تاریخ شروع"))}<input name="admin-period-start" type="date" value="${escapeHtml(state.periodDraft.startDate)}" ${stored}></label>
      <label>${escapeHtml(say("End date", "تاریخ پایان"))}<input name="admin-period-end" type="date" value="${escapeHtml(state.periodDraft.endDate)}" ${stored}></label>
      <label>${escapeHtml(say("Status", "وضعیت"))}<select name="admin-period-status" ${stored}><option value="OPEN" ${state.periodDraft.status === "OPEN" ? "selected" : ""}>OPEN</option><option value="CLOSED" ${state.periodDraft.status === "CLOSED" ? "selected" : ""}>CLOSED</option></select></label>
      ${editing ? `<p class="cp-register-notice">${escapeHtml(say("Only the name is editable; the start and end dates of a period cannot change after it is created (p. 22).", "فقط نام قابل ویرایش است؛ تاریخ شروع و پایان دوره پس از ساخت تغییر نمی‌کند (ص ۲۲)."))}</p>` : ""}
      ${!editing && state.periodDraft.startDate ? `<p class="cp-register-notice" data-admin-period-add-defaults>${escapeHtml(say("Add opens on the day after the last period end date, seven days long, named by its start date (Ch. 14, p. 22). Edit any of the three dates before you save.", "فرم افزودن، روزِ پس از تاریخ پایان آخرین دوره را با طول هفت روز و نامِ برابر تاریخ شروع آماده می‌آورد (باب ۱۴، ص ۲۲). می‌توانید پیش از ذخیره هر سه تاریخ را ویرایش کنید."))}</p>` : ""}
      <div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" ${state.busy ? "disabled" : ""}>${escapeHtml(editing ? say("Save period name", "ذخیره نام دوره") : say("Save period", "ذخیره دوره"))}</button>` : ""}${editing ? `<button type="button" data-admin-action="cancel-period">${escapeHtml(say("Cancel", "لغو"))}</button>` : ""}</div>
    </form>`;
    const endsOnOptions: readonly string[] =
      state.periodBatch.unit === "WEEK" ? PERIOD_BATCH_WEEKDAYS : PERIOD_BATCH_MONTHS;
    // Ch.14: the read-only Last Period End Date above the batch fields, and the
    // Add defaults below them, both come from the register the server returned.
    const lastPeriodEnd = lastPeriodEndDate(state.periods) ?? "";
    const batch = `<form data-admin-period-batch-form class="cp-expense-fields">
      <p class="cp-register-notice">${escapeHtml(say("Batch Create Financial Periods (p. 23): whole periods of the chosen length are created inside the batch window, each named by its start date.", "ساخت دسته‌ای دوره‌های مالی (ص ۲۳): دوره‌های کامل با طول انتخاب‌شده در بازهٔ دسته ساخته و هر کدام با تاریخ شروع نام‌گذاری می‌شوند."))}</p>
      <label>${escapeHtml(say("Last Period End Date", "تاریخ پایان آخرین دوره"))}<input name="admin-period-last-end" data-admin-period-last-end type="text" value="${escapeHtml(lastPeriodEnd)}" readonly disabled placeholder="${escapeHtml(say("No periods yet", "هنوز دوره‌ای نیست"))}"></label>
      <label>${escapeHtml(say("Batch Start Date", "تاریخ شروع دسته"))}<input name="admin-period-batch-start" type="date" value="${escapeHtml(state.periodBatch.startDate)}" ${disabled}></label>
      <label>${escapeHtml(say("Batch End Date", "تاریخ پایان دسته"))}<input name="admin-period-batch-end" type="date" value="${escapeHtml(state.periodBatch.endDate)}" ${disabled}></label>
      <label>${escapeHtml(say("Financial Period", "طول دوره"))}<select name="admin-period-batch-unit" ${disabled}><option value="WEEK" ${state.periodBatch.unit === "WEEK" ? "selected" : ""}>${escapeHtml(say("Every n Weeks", "هر n هفته"))}</option><option value="MONTH" ${state.periodBatch.unit === "MONTH" ? "selected" : ""}>${escapeHtml(say("Every n Months", "هر n ماه"))}</option><option value="YEAR" ${state.periodBatch.unit === "YEAR" ? "selected" : ""}>${escapeHtml(say("Every Year", "هر سال"))}</option></select></label>
      <label>${escapeHtml(say("Every n", "هر n عدد"))}<input name="admin-period-batch-interval" type="number" min="1" step="1" value="${escapeHtml(state.periodBatch.interval)}" ${state.periodBatch.unit === "YEAR" ? "disabled" : disabled}></label>
      <label>${escapeHtml(say("Period Ends On", "پایان دوره در"))}<select name="admin-period-batch-ends-on" ${state.periodBatch.unit === "MONTH" ? "disabled" : disabled}><option value="" ${state.periodBatch.endsOn ? "" : "selected"}>—</option>${endsOnOptions
        .map(
          (option) =>
            `<option value="${option}" ${state.periodBatch.endsOn === option ? "selected" : ""}>${escapeHtml(say(option, PERIOD_BATCH_ENDS_ON_FA[option] ?? option))}</option>`,
        )
        .join("")}</select></label>
      ${state.periodBatch.unit === "MONTH" ? `<p class="cp-register-notice">${escapeHtml(say("Each monthly financial period ends on the last day of the month, so Period Ends On stays disabled (p. 23).", "هر دورهٔ ماهانه در روز آخر ماه تمام می‌شود، به همین دلیل «پایان دوره در» غیرفعال است (ص ۲۳)."))}</p>` : ""}
      <div class="cp-calendar-panel-actions">${canAdmin ? `<button type="submit" data-admin-period-batch-create ${state.busy ? "disabled" : ""}>${escapeHtml(say("Batch Create", "ساخت دسته‌ای"))}</button>` : ""}</div>
    </form>`;
    return `${form}${batch}${body}`;
  }

  function renderAudit(): string {
    if (state.auditError) {
      return `<p class="cp-register-notice" role="alert" data-admin-audit-error>${escapeHtml(say("The central audit register is not available", "ثبت ممیزی مرکزی در دسترس نیست"))} (${escapeHtml(state.auditError)})</p>`;
    }
    if (!state.audit.length) {
      return `<div class="cp-calendar-empty" data-admin-audit-empty>${escapeHtml(say("No central audit events are stored for this project yet.", "هنوز رویداد ممیزی مرکزی برای این پروژه ذخیره نشده است."))}</div>`;
    }
    const rows = state.audit
      .map(
        (event) =>
          `<tr data-admin-audit-row data-audit-action="${escapeHtml(event.action)}"><td>${escapeHtml(event.occurredAt)}</td><td>${escapeHtml(event.actorUserId)}</td><td><strong>${escapeHtml(event.action)}</strong></td><td>${escapeHtml(event.entityKind)}${event.entityId ? `<br><span>${escapeHtml(event.entityId)}</span>` : ""}</td><td><code>${escapeHtml(JSON.stringify(event.detail))}</code></td></tr>`,
      )
      .join("");
    return `<p class="cp-register-notice">${escapeHtml(say("This register is append-only and central: project, activity and baseline writes are recorded by the server. It is read-only here.", "این ثبت فقط-افزودنی و مرکزی است: نوشتن‌های پروژه، فعالیت و بیس‌لاین را سرور ثبت می‌کند. اینجا فقط خواندنی است."))}</p>
      <div class="cp-table-scroll"><table class="cp-register-table" data-admin-audit><thead><tr><th>${escapeHtml(say("Time", "زمان"))}</th><th>${escapeHtml(say("Actor", "کاربر"))}</th><th>${escapeHtml(say("Action", "اقدام"))}</th><th>${escapeHtml(say("Entity", "موجودیت"))}</th><th>${escapeHtml(say("Detail", "جزئیات"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function render(): void {
    // The tab the window is on, kept on the window node itself and not only on the body the loaded branch
    // paints below (:7480). The shell rebuilds this host on every workspace render (workspace-view.ts:5763)
    // and the fresh mount then reads the administration routes, so for the length of that read the document
    // holds no `[data-admin-body]` at all - and that is the moment main.ts asks which tab to carry
    // (renderAppPreservingDrafts, ADM-004n). Reading `host` answers it in every state, loading included.
    host.dataset.adminTab = state.tab;
    if (state.status === "loading") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(say("Administration", "مدیریت"))}</strong></div><div class="cp-calendar-empty" role="status">${escapeHtml(say("Reading project administration…", "در حال خواندن مدیریت پروژه…"))}</div>`;
      return;
    }
    if (state.status === "error") {
      host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(say("Administration", "مدیریت"))}</strong><div><button type="button" data-admin-action="reload">${escapeHtml(say("Refresh", "به‌روزرسانی"))}</button></div></div><div class="cp-calendar-empty" role="alert">${escapeHtml(say("Administration could not be read", "خواندن مدیریت پروژه ناموفق بود"))} (${escapeHtml(state.errorCode ?? "unknown")})</div>`;
      return;
    }
    const body =
      state.tab === "preferences"
        ? renderPreferences()
        : state.tab === "application-preferences"
          ? renderApplicationPreferences()
        : state.tab === "industry"
          ? renderIndustry()
          : state.tab === "data-limits"
            ? renderDataLimits()
            : state.tab === "id-lengths"
              ? renderIdLengths()
              : state.tab === "time-periods"
                ? renderTimePeriods()
                : state.tab === "exception-sites"
          ? renderExceptionSites()
          : state.tab === "categories"
          ? renderCategories()
          : state.tab === "dictionaries"
          ? renderDictionaries()
          : state.tab === "currencies"
          ? renderCurrencies()
          : state.tab === "udfs"
            ? renderUdfs()
            : state.tab === "users"
              ? renderUsers()
              : state.tab === "security"
                ? renderSecurity()
                : state.tab === "matrix"
                  ? renderMatrix()
                  : state.tab === "calendars"
                  ? renderCalendars()
                  : state.tab === "periods"
                    ? renderPeriods()
                    : state.tab === "consent"
                      ? renderConsent()
                      : state.tab === "consent-status"
                        ? renderConsentStatus()
                        : renderAudit();
    host.innerHTML = `<div class="cp-register-toolbar"><strong>${escapeHtml(say("Administration", "مدیریت"))}</strong><div><button type="button" data-admin-action="reload">${escapeHtml(say("Refresh", "به‌روزرسانی"))}</button></div></div>
      ${state.tab === "dictionaries" ? `<div class="cp-register-filters"><label>${escapeHtml(say("Dictionary", "فهرست"))}<select name="admin-dictionary-filter"><option value="">${escapeHtml(say("All dictionaries", "همهٔ فهرست‌ها"))}</option>${state.codes.map((code) => `<option value="${code}" ${state.filters.code === code ? "selected" : ""}>${escapeHtml(code)}</option>`).join("")}</select></label><label>${escapeHtml(say("Search", "جستجو"))}<input type="search" name="admin-dict-search" value="${escapeHtml(state.filters.search)}" placeholder="${escapeHtml(say("ID or label", "شناسه یا برچسب"))}"></label>${canAdmin ? `<button type="button" data-admin-action="new-dict">${escapeHtml(say("New entry", "ورودی جدید"))}</button>` : ""}</div>` : ""}
      ${renderTabs()}
      <div class="cp-admin-body" data-admin-body data-admin-active-tab="${state.tab}">${body}</div>
      ${state.notice ? `<p class="cp-calendar-notice" data-admin-notice data-state="${state.notice.kind}" role="status">${escapeHtml(state.notice.message)}</p>` : ""}`;
  }

  // ch. 14 printed p. 62: "You can edit a website in this list by double clicking on it."
  // The double-click opens the row in place, so the tab needs no separate Edit button that
  // the printed page does not name.
  host.addEventListener("dblclick", (event) => {
    if (!canAdmin || state.busy) return;
    const target = event.target as HTMLElement;
    const row = target.closest<HTMLElement>("[data-admin-site-row]");
    if (!row || target.closest("input,select,button")) return;
    const index = Number(row.dataset.adminSiteRow);
    if (!Number.isInteger(index) || index < 0 || index >= state.exceptionSiteDraft.length) {
      return;
    }
    state.exceptionSiteEditing = index;
    state.exceptionSiteSelected = index;
    state.notice = null;
    render();
    host.querySelector<HTMLInputElement>("[data-admin-site-template]")?.focus();
  });

  host.addEventListener("click", async (event) => {
    const target = event.target as HTMLElement;
    // The tab strip answers with its own buttons (:5870, `role="tab" data-admin-tab="…"`).
    // A bare `[data-admin-tab]` read used to mean exactly those buttons, until the host began
    // mirroring the open tab for the shell's carrier (host.dataset.adminTab, :7500 - ADM-004n).
    // From that moment every click inside the panel resolved `closest("[data-admin-tab]")` to the
    // host, so this branch swallowed it: it cleared the notice and the pending delete, repainted,
    // and returned before any body control below could answer. Row 96's Chromium walk measured
    // that on the served page - an Add whose create never reached the wire, a Delete that issued
    // no request - and the unit harness could not see it because its fake host carries no mirror.
    // The strip is still the only click this branch answers: the mirror is the host itself.
    const carrier = target.closest<HTMLElement>("[data-admin-tab]");
    const tab = (carrier && carrier !== host ? carrier : undefined)?.dataset
      .adminTab as AdminTab | undefined;
    if (tab) {
      state.tab = tab;
      state.notice = null;
      state.pendingDelete = null;
      if (tab === "categories" && !state.categories.length) void loadCategories();
      // The row is read when its tab is asked for, the way Admin Categories is: a runtime
      // without the application-wide route must not cost every other tab a failed read.
      if (tab === "application-preferences") void ensureApplicationPreferences();
      if (tab === "exception-sites" && !state.exceptionSites) {
        // The page load already reads the list; this covers a first read that failed, so
        // the tab re-asks rather than showing an empty list the store does not hold.
        void reloadExceptionSites();
      }
      if (tab === "currencies") void refreshConversion().then(render);
      if (tab === "users") {
        void (async () => {
          await Promise.all([ensureProjectProfiles(), ensureResourceChoices()]);
          await loadProjectAccess(state.userSelected);
        })();
      }
      if (tab === "consent-status" && !state.consentAcceptance) {
        void showConsentAcceptance(state.consentAcceptanceType).then(render);
      }
      if (tab === "consent" && !state.consentMine && !state.consentError) {
        // p.112: the user's own answer is read for the type the list selects.
        void showMyConsent(state.consentSelected).then(render);
      }
      render();
      return;
    }
    const categoryTab = target.closest<HTMLElement>("[data-admin-cat-tab]")?.dataset
      .adminCatTab;
    if (categoryTab && categoryTab !== state.categoryCode) {
      state.categoryCode = categoryTab as AdminDictionaryCode;
      state.categoryGrid = null;
      state.categoryMode = "browse";
      state.categoryDraft = emptyCategoryDraft();
      state.pendingDelete = null;
      state.notice = null;
      void loadCategoryGrid();
      return;
    }
    const categoryEdit = target.closest<HTMLElement>("[data-admin-cat-edit]")?.dataset
      .adminCatEdit;
    if (categoryEdit) {
      const row = state.categoryGrid?.rows.find((item) => item.entryId === categoryEdit);
      if (row) {
        state.categoryMode = "edit";
        state.categoryRevision = row.revision;
        state.categoryDraft = {
          entryId: row.entryId,
          label: row.label,
          attributes: { ...row.attributes },
        };
        state.pendingDelete = null;
        state.notice = null;
        render();
      }
      return;
    }
    const moveDirection = target.closest<HTMLElement>("[data-admin-cat-move]")?.dataset
      .adminCatMove as "up" | "down" | "right" | "left" | undefined;
    const moveEntry = target.closest<HTMLElement>("[data-admin-cat-move]")?.dataset
      .adminCatEntry;
    if (moveDirection && moveEntry && canAdmin && state.categoryCode) {
      void (async () => {
        state.busy = true;
        render();
        const result = await moveCategoryEntry(
          transport,
          context,
          { code: state.categoryCode, entryId: moveEntry },
          moveDirection,
        );
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("The value was not moved", "مقدار جابه‌جا نشد")} (${result.error.code})`,
          );
          await loadCategoryGrid();
          return;
        }
        notice("ok", say(`Value moved ${moveDirection}.`, `مقدار به ${moveDirection === "up" ? "بالا" : moveDirection === "down" ? "پایین" : moveDirection === "right" ? "تودرتو" : "خروج از تودرتو"} رفت.`));
        await loadCategoryGrid();
      })();
      return;
    }
    const categoryDelete = target.closest<HTMLElement>("[data-admin-cat-delete]")?.dataset
      .adminCatDelete;
    if (categoryDelete && canAdmin) {
      const row = state.categoryGrid?.rows.find((item) => item.entryId === categoryDelete);
      if (row) {
        const tabFlags = state.categoryGrid?.tab;
        const hasChildren = row.childCount > 0 && tabFlags?.cascadeDelete;
        const inUse = (row.referenceCount ?? 0) > 0 && tabFlags?.inUseConfirm;
        if (hasChildren || inUse) {
          state.pendingDelete = {
            entryId: row.entryId,
            label: row.label,
            reason: hasChildren ? "children" : "in_use",
          };
          render();
          return;
        }
        await removeCategoryValue(row.entryId, row.revision, {});
        return;
      }
    }
    const confirmAnswer = target.closest<HTMLElement>("[data-admin-cat-confirm]")?.dataset
      .adminCatConfirm;
    if (confirmAnswer) {
      const pending = state.pendingDelete;
      state.pendingDelete = null;
      if (confirmAnswer === "no" || !pending) {
        render();
        return;
      }
      const row = state.categoryGrid?.rows.find((item) => item.entryId === pending.entryId);
      await removeCategoryValue(
        pending.entryId,
        row?.revision ?? 0,
        pending.reason === "children"
          ? { cascadeChildren: true }
          : { confirmInUse: true },
      );
      return;
    }
    const edit = target.closest<HTMLElement>("[data-admin-dict-edit]");
    if (edit) {
      const code = edit.dataset.adminDictCode;
      const entryId = edit.dataset.adminDictEdit;
      const entry = state.entries.find(
        (item) => item.dictionaryCode === code && item.entryId === entryId,
      );
      if (entry) {
        state.dictionaryMode = "edit";
        state.editingRevision = entry.revision;
        state.draft = {
          dictionaryCode: entry.dictionaryCode,
          entryId: entry.entryId,
          label: entry.label,
          sequence: entry.sequence,
          isActive: entry.isActive,
          parentEntryId: entry.parentEntryId,
          attributes: { ...entry.attributes },
        };
        state.notice = null;
        render();
      }
      return;
    }
    const remove = target.closest<HTMLElement>("[data-admin-dict-delete]");
    if (remove && canAdmin) {
      const entry = state.entries.find(
        (item) =>
          item.dictionaryCode === remove.dataset.adminDictCode &&
          item.entryId === remove.dataset.adminDictDelete,
      );
      if (entry) {
        void (async () => {
          state.busy = true;
          render();
          const result = await deleteDictionary(transport, context, entry);
          state.busy = false;
          if (!result.ok) {
            notice("error", `${say("Entry was not deleted", "ورودی حذف نشد")} (${result.error.code})`);
          } else {
            notice("ok", say("Dictionary entry deleted.", "ورودی فهرست حذف شد."));
          }
          await reloadDictionaries();
        })();
      }
      return;
    }
    const udfEdit = target.closest<HTMLElement>("[data-admin-udf-edit]");
    if (udfEdit) {
      const udf = state.udfs.find((item) => item.udfId === udfEdit.dataset.adminUdfEdit);
      if (udf) {
        state.udfMode = "edit";
        state.udfDraft = { ...udf, allowedValues: [...udf.allowedValues] };
        state.udfSubjectArea = udf.subjectArea;
        state.notice = null;
        render();
      }
      return;
    }
    const securityScopeButton = target.closest<HTMLElement>("[data-admin-security-scope]");
    if (securityScopeButton) {
      const scope = securityScopeButton.dataset.adminSecurityScope as SecurityScope;
      if (scope === "global" || scope === "project") {
        state.securityScope = scope;
        state.securityDraft = defaultSecurityDraft(scope);
        state.securityMode = "browse";
        state.notice = null;
        void reloadSecurity();
      }
      return;
    }
    const securityProfile = target.closest<HTMLElement>("[data-admin-security-profile]");
    if (securityProfile) {
      const profile = state.security?.profiles.find(
        (item) => item.profileId === securityProfile.dataset.adminSecurityProfile,
      );
      if (profile) {
        state.securityMode = "browse";
        state.securityDraft = securityDraftOf(profile);
        state.notice = null;
        render();
      }
      return;
    }
    const securityDelete = target.closest<HTMLElement>("[data-admin-security-delete]");
    if (securityDelete && state.security?.canEdit) {
      const profileId = securityDelete.dataset.adminSecurityDelete ?? "";
      const profile = state.security.profiles.find((item) => item.profileId === profileId);
      if (profile && profile.editable) {
        void (async () => {
          state.busy = true;
          render();
          const result = await deleteSecurityProfile(transport, context, profile.profileId);
          state.busy = false;
          if (!result.ok) {
            notice("error", securityFailure(say, result.error.code));
          } else {
            state.securityDraft = defaultSecurityDraft(state.securityScope);
            notice("ok", say("Security profile deleted.", "پروفایل امنیتی حذف شد."));
          }
          await reloadSecurity();
        })();
      }
      return;
    }
    const currencyEdit = target.closest<HTMLElement>("[data-admin-currency-edit]")?.dataset
      .adminCurrencyEdit;
    if (currencyEdit && canAdmin) {
      const row = state.currencies.find(
        (currency) => currency.currencyId === currencyEdit,
      );
      if (row) {
        state.currencyMode = "edit";
        state.currencyEditingId = row.currencyId;
        state.currencyRevision = row.revision;
        state.currencyDraft = currencyDraftOf(row);
        state.notice = null;
        render();
      }
      return;
    }
    const userPick = target.closest<HTMLElement>("[data-admin-user]");
    if (userPick) {
      const user = state.users?.users.find(
        (item) => item.userId === userPick.dataset.adminUser,
      );
      if (user) {
        state.userMode = "browse";
        state.userSelected = user.userId;
        state.userDraft = userDraftOf(
          user,
          state.users?.modules.map((module) => module.key) ?? [],
        );
        state.userPassword = "";
        state.userPasswordConfirm = "";
        state.notice = null;
        state.projectAccess = null;
        state.projectAccessError = null;
        state.assignOpen = false;
        render();
        void loadProjectAccess(user.userId);
      }
      return;
    }
    // p. 59, step 5 and p. 75, step 4 are the tab's only two commands: Assign puts
    // an OBS element with a project profile on the account, Remove takes it off.
    // The owner's row is exempt from both (D-44), so the controls are not rendered
    // for it at all rather than disabled after a click.
    if (target.closest<HTMLElement>("[data-admin-access-assign]")) {
      state.assignOpen = !state.assignOpen;
      render();
      void ensureProjectProfiles();
      return;
    }
    if (target.closest<HTMLElement>("[data-admin-access-cancel]")) {
      state.assignOpen = false;
      render();
      return;
    }
    const assignElement = target.closest<HTMLElement>("[data-admin-access-element]")?.dataset
      .adminAccessElement;
    if (assignElement && state.userSelected) {
      void (async () => {
        state.busy = true;
        render();
        const result = await assignUserProfile(transport, context, {
          userId: state.userSelected ?? "",
          scope: "project",
          profileId: state.assignProfileId,
          obsId: assignElement,
        });
        state.busy = false;
        if (!result.ok) {
          notice("error", usersFailure(say, result.error.code));
          render();
          return;
        }
        state.assignOpen = false;
        notice(
          "ok",
          say(
            "Project profile assigned to the OBS element (p. 77).",
            "پروفایل پروژه به عنصر OBS اختصاص یافت (ص ۷۷).",
          ),
        );
        await reloadUsers();
      })();
      return;
    }
    const removeElement = target.closest<HTMLElement>("[data-admin-access-remove]")?.dataset
      .adminAccessRemove;
    if (removeElement && state.userSelected) {
      void (async () => {
        state.busy = true;
        render();
        const result = await assignUserProfile(transport, context, {
          userId: state.userSelected ?? "",
          scope: "project",
          profileId: "",
          obsId: removeElement,
          remove: true,
        });
        state.busy = false;
        if (!result.ok) {
          notice("error", usersFailure(say, result.error.code));
          render();
          return;
        }
        notice(
          "ok",
          say(
            "Project access for that OBS element was removed (p. 75).",
            "دسترسی پروژهٔ آن عنصر OBS حذف شد (ص ۷۵).",
          ),
        );
        await reloadUsers();
      })();
      return;
    }
    const currencyDelete = target.closest<HTMLElement>("[data-admin-currency-delete]")?.dataset
      .adminCurrencyDelete;
    if (currencyDelete && canAdmin) {
      const row = state.currencies.find(
        (currency) => currency.currencyId === currencyDelete,
      );
      if (!row) return;
      state.currencyEditingId = null;
      state.currencyMode = "browse";
      void (async () => {
        state.busy = true;
        render();
        const result = await deleteCurrency(transport, context, row);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Currency was not deleted", "ارز حذف نشد")} (${result.error.code})`,
          );
          await reloadCurrencies();
          return;
        }
        notice(
          "ok",
          result.data.clearedViewCurrency
            ? say(
                "Currency deleted; amounts display in the base currency again.",
                "ارز حذف شد؛ مبالغ دوباره به ارز پایه نمایش داده می‌شوند.",
              )
            : say("Currency deleted.", "ارز حذف شد."),
        );
        await reloadCurrencies();
      })();
      return;
    }
    const consentEmail = target.closest<HTMLElement>(
      "[data-admin-consent-email]",
    )?.dataset.adminConsentEmail;
    if (consentEmail && canAdmin) {
      // ch.12 printed p.3: "To email users who have rejected or not responded to
      // a consent notice click Email." The button names an audience; the record of
      // it is what the platform can honestly do without a mail transport.
      void (async () => {
        state.busy = true;
        render();
        const result = await emailConsentNoticeAudience(transport, context, consentEmail);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("The e-mail request was not recorded", "درخواست ایمیل ثبت نشد")} — ${consentFailure(say, result.error.code)}`,
          );
          await showConsentAcceptance(consentEmail);
          render();
          return;
        }
        notice(
          "ok",
          say(
            `E-mail request recorded for ${result.data.recipients} user(s) who had rejected or not responded to this notice (p. 3); nothing was sent, because this product has no mail transport.`,
            `درخواست ایمیل برای ${result.data.recipients} کاربر که این اعلام رضایت را رد کرده یا پاسخ نداده‌اند ثبت شد (ص ۳); هیچ پیامی فرستاده نشد، زیرا این محصول فرستندهٔ ایمیل ندارد.`,
          ),
        );
        render();
      })();
      return;
    }
    const consentPrint = target.closest<HTMLElement>(
      "[data-admin-consent-print]",
    )?.dataset.adminConsentPrint;
    if (consentPrint) {
      // ch.12 printed p.3 gives the button; the desktop client printed the window,
      // and so does CUBI everywhere else. What is on the page is the list itself.
      const view = (globalThis as { window?: { print?: () => void } }).window;
      const printWindow = view?.print;
      const run =
        options.print ?? (typeof printWindow === "function" ? () => printWindow() : null);
      if (!run) {
        notice(
          "error",
          say(
            "This window cannot open a print dialog.",
            "این پنجره نمی‌تواند پنجرهٔ چاپ را باز کند.",
          ),
        );
        render();
        return;
      }
      run();
      notice(
        "ok",
        say(
          "The acceptance list was handed to the print dialog (p. 168).",
          "فهرست پذیرش به پنجرهٔ چاپ سپرده شد (ص ۱۶۸).",
        ),
      );
      render();
      return;
    }
    const consentForget = target.closest<HTMLElement>(
      "[data-admin-consent-forget-all]",
    )?.dataset.adminConsentForgetAll;
    if (consentForget && canAdmin) {
      // ch.14 printed p.168: "To reset all users status of this consent notice
      // type, click Forget All User Acceptance." One command, one type, all users.
      void (async () => {
        state.busy = true;
        render();
        const result = await forgetAllConsentAcceptance(transport, context, consentForget);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("User acceptance was not forgotten", "پذیرش کاربران فراموش نشد")} — ${consentFailure(say, result.error.code)}`,
          );
          await showConsentAcceptance(consentForget);
          render();
          return;
        }
        notice(
          "ok",
          say(
            `Acceptance forgotten for ${result.data.resetUsers} user(s) of this consent notice type (p. 168).`,
            `پذیرش ${result.data.resetUsers} کاربر از این نوع اعلام رضایت فراموش شد (ص ۱۶۸).`,
          ),
        );
        await showConsentAcceptance(result.data.consentType);
        render();
      })();
      return;
    }
    const consentAnswerRow = target.closest<HTMLElement>("[data-admin-consent-answer]")?.dataset;
    if (consentAnswerRow?.adminConsentAnswer && consentAnswerRow.adminConsentDecision) {
      // ch.14 printed p.112: Accept and Decline are the user's own answers, not an
      // administrator command, so the panel offers them whatever the role is.
      const consentType = consentAnswerRow.adminConsentAnswer;
      const decision = consentAnswerRow.adminConsentDecision === "accepted"
        ? "accepted"
        : "rejected";
      void (async () => {
        state.busy = true;
        render();
        const result = await recordConsentAnswer(transport, context, consentType, decision);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Your consent answer was not recorded", "پاسخ رضایت شما ثبت نشد")} — ${consentFailure(say, result.error.code)}`,
          );
          await showMyConsent(consentType);
          render();
          return;
        }
        notice(
          "ok",
          decision === "accepted"
            ? say(
                "You accepted this consent notice (p. 112). If the text is edited later, the notice asks you again (p. 38).",
                "این اعلام رضایت را پذیرفتید (ص ۱۱۲). اگر بعداً متن تغییر کند، پیام دوباره از شما می‌پرسد (ص ۳۸).",
              )
            : say(
                "You declined this consent notice; the status tab lists you as Rejected (p. 168).",
                "این اعلام رضایت را رد کردید؛ تب وضعیت شما را «رد شده» نشان می‌دهد (ص ۱۶۸).",
              ),
        );
        await showMyConsent(consentType);
        render();
      })();
      return;
    }
    const calendarEdit = target.closest<HTMLElement>("[data-admin-calendar-edit]")?.dataset
      .adminCalendarEdit;
    if (calendarEdit) {
      // p.22 step 2: "Select the financial period calendar you want to modify, then
      // click Modify." The row keeps its identity; only the name is offered for edit.
      const row = state.calendars.find((calendar) => calendar.calendarId === calendarEdit);
      if (!row) return;
      state.calendarEditingId = row.calendarId;
      state.calendarMode = "edit";
      state.calendarDraft = { calendarId: row.calendarId, name: row.name, isDefault: row.isDefault };
      state.notice = null;
      render();
      return;
    }
    const calendarDelete = target.closest<HTMLElement>("[data-admin-calendar-delete]")?.dataset
      .adminCalendarDelete;
    if (calendarDelete && canAdmin) {
      state.calendarEditingId = null;
      state.calendarMode = "browse";
      state.calendarDraft = defaultCalendarDraft();
      void (async () => {
        state.busy = true;
        render();
        const result = await deleteFinancialPeriodCalendar(transport, context, calendarDelete);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Financial period calendar was not deleted", "تقویم دورهٔ مالی حذف نشد")} — ${calendarFailure(say, result.error.code)}`,
          );
          await reloadCalendars();
          return;
        }
        if (state.calendarPickedId === result.data.calendarId) state.calendarPickedId = null;
        notice(
          "ok",
          `${say("Financial period calendar deleted.", "تقویم دورهٔ مالی حذف شد.")} ${result.data.calendarId}`,
        );
        await reloadCalendars();
      })();
      return;
    }
    if (target.closest<HTMLElement>("[data-admin-calendar-assign]") && canAdmin) {
      // Ch.14: the dialog assigns the selected calendar to the project, so the row has
      // to be picked before the command means anything.
      const picked = state.calendarPickedId;
      if (!picked) {
        notice(
          "error",
          `${say("Nothing was assigned", "چیزی انتساب نیافت")} — ${calendarFailure(say, "INVALID_CALENDAR_ID")}`,
        );
        render();
        return;
      }
      void (async () => {
        state.busy = true;
        render();
        const result = await assignFinancialPeriodCalendar(transport, context, picked);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Financial period calendar was not assigned", "تقویم دورهٔ مالی انتساب نیافت")} — ${calendarFailure(say, result.error.code)}`,
          );
          await reloadCalendars();
          return;
        }
        // Ch. 14 shows the calendar by its Name column, so the confirmation reads the
        // register back before it names the row the project now follows.
        await reloadCalendars();
        notice(
          "ok",
          `${say("Assigned to this project:", "به این پروژه انتساب یافت:")} ${
            state.calendars.find((calendar) => calendar.calendarId === result.data.calendarId)
              ?.name ?? result.data.calendarId
          }`,
        );
        render();
      })();
      return;
    }
    if (target.closest<HTMLElement>("[data-admin-calendar-unassign]") && canAdmin) {
      void (async () => {
        state.busy = true;
        render();
        const result = await unassignFinancialPeriodCalendar(transport, context);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Assignment was not removed", "انتساب برداشته نشد")} — ${calendarFailure(say, result.error.code)}`,
          );
          await reloadCalendars();
          return;
        }
        state.calendarPickedId = null;
        // The command only says the project has no calendar of its own again. Which one
        // is in force is the register's answer (p. 21 step 4), so the notice reads it
        // back rather than claiming a default the organization does not have.
        await reloadCalendars();
        const fallback = state.calendars.find(
          (calendar) => calendar.calendarId === state.calendarInForceId,
        );
        notice(
          "ok",
          state.calendarInForceId
            ? `${say("Assignment removed; this project reads through the default calendar again:", "انتساب برداشته شد؛ این پروژه دوباره از تقویم پیش‌فرض استفاده می‌کند:")} ${fallback?.name ?? state.calendarInForceId}`
            : say(
                "Assignment removed. The organization has no default calendar, so this project has none in force (p. 21).",
                "انتساب برداشته شد. سازمان تقویم پیش‌فرض ندارد، پس این پروژه تقویم جاری ندارد (ص ۲۱).",
              ),
        );
        render();
      })();
      return;
    }
    const periodEdit = target.closest<HTMLElement>("[data-admin-period-edit]")?.dataset
      .adminPeriodEdit;
    if (periodEdit) {
      // p.22 opens the period from the Period Name column for its name only.
      const row = state.periods.find((period) => period.periodId === periodEdit);
      if (!row) return;
      state.periodEditingId = row.periodId;
      state.periodDraft = {
        periodId: row.periodId,
        name: row.name,
        startDate: row.startDate,
        endDate: row.endDate,
        status: row.status,
      };
      state.notice = null;
      render();
      return;
    }
    const periodDelete = target.closest<HTMLElement>("[data-admin-period-delete]")?.dataset
      .adminPeriodDelete;
    if (periodDelete && canAdmin) {
      state.periodEditingId = null;
      state.periodDraft = defaultPeriod();
      void (async () => {
        state.busy = true;
        render();
        const result = await deleteFinancialPeriod(transport, context, periodDelete);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Financial period was not deleted", "دورهٔ مالی حذف نشد")} — ${periodFailure(say, result.error.code)}`,
          );
          await reloadPeriods();
          return;
        }
        notice(
          "ok",
          `${say("Financial period deleted.", "دورهٔ مالی حذف شد.")} ${result.data.periodId}`,
        );
        await reloadPeriods();
      })();
      return;
    }
    if (target.closest<HTMLElement>("[data-admin-period-delete-selected]") && canAdmin) {
      // p.24 answers a selection: either every period in it goes, or none does.
      const selected = state.periodSelected;
      if (!selected.length) {
        notice(
          "error",
          `${say("Nothing was deleted", "چیزی حذف نشد")} — ${periodFailure(say, "FINANCIAL_PERIOD_DELETE_SELECTION_EMPTY")}`,
        );
        render();
        return;
      }
      state.periodEditingId = null;
      state.periodDraft = defaultPeriod();
      void (async () => {
        state.busy = true;
        render();
        const result = await deleteFinancialPeriods(transport, context, selected);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Financial periods were not deleted", "دوره‌های مالی حذف نشدند")} — ${periodFailure(say, result.error.code)}`,
          );
          await reloadPeriods();
          return;
        }
        state.periodSelected = [];
        notice(
          "ok",
          `${say("Financial periods deleted.", "دوره‌های مالی حذف شدند.")} ${result.data.periodIds.length}`,
        );
        await reloadPeriods();
      })();
      return;
    }
    if (target.closest<HTMLElement>("[data-admin-currency-cancel]")) {
      state.currencyMode = "browse";
      state.currencyEditingId = null;
      state.currencyRevision = null;
      state.currencyDraft = defaultCurrencyDraft();
      state.notice = null;
      render();
      return;
    }
    const userDelete = target.closest<HTMLElement>("[data-admin-user-delete]");
    if (userDelete && state.users?.canEditUsers) {
      const user = state.users.users.find(
        (item) => item.userId === userDelete.dataset.adminUserDelete,
      );
      // p. 76: Remove asks for a yes before the account is taken away.
      if (user && !user.isProtected && user.userId !== state.users.currentUserId) {
        void (async () => {
          state.busy = true;
          render();
          const result = await deleteUser(transport, context, user.userId);
          state.busy = false;
          if (!result.ok) {
            notice("error", usersFailure(say, result.error.code));
            await reloadUsers();
            return;
          }
          state.userSelected = null;
          state.userDraft = defaultUserDraft();
          notice(
            "ok",
            say(
              `User ${result.data.loginName} removed.`,
              `کاربر ${result.data.loginName} حذف شد.`,
            ),
          );
          await reloadUsers();
        })();
      }
      return;
    }
    const userPassword = target.closest<HTMLElement>("[data-admin-user-password]");
    if (userPassword && state.users?.canEditUsers) {
      const user = state.users.users.find(
        (item) => item.userId === userPassword.dataset.adminUserPassword,
      );
      if (user && !user.isProtected) {
        void (async () => {
          const rule = passwordRuleError(state.userPassword, state.users?.passwordPolicy.enabled ?? false);
          if (rule) {
            notice("error", usersFailure(say, rule));
            render();
            return;
          }
          if (!passwordsMatch(state.userPassword, state.userPasswordConfirm)) {
            notice(
              "error",
              say("The two passwords do not match (p. 73).", "دو رمز با هم برابر نیستند (ص ۷۳)."),
            );
            render();
            return;
          }
          state.busy = true;
          render();
          const result = await setUserPassword(transport, context, user.userId, state.userPassword);
          state.busy = false;
          // The credential is dropped from the form whether or not the save worked.
          state.userPassword = "";
          state.userPasswordConfirm = "";
          if (!result.ok) {
            notice("error", usersFailure(say, result.error.code));
          } else {
            notice("ok", say("Password changed.", "رمز تغییر کرد."));
          }
          await reloadUsers();
        })();
      }
      return;
    }
    // ch. 14 printed p. 62 gives Delete a selection to act on ("Removes the selected
    // website"), so a row is selectable, and ch. 12 printed p. 4 gives the row two states
    // that the list itself has to show: a marked one is launchable, an unmarked one is
    // listed without being launchable. The checkbox is left to the change listener.
    const siteRow = target.closest<HTMLElement>("[data-admin-site-row]");
    if (siteRow && !target.closest("input,select,button")) {
      const index = Number(siteRow.dataset.adminSiteRow);
      if (Number.isInteger(index) && index >= 0 && index < state.exceptionSiteDraft.length) {
        if (state.exceptionSiteEditing === index) {
          // The printed tab names no Cancel button for a row, so a second click on it
          // closes the in-place editor; what was typed stays in the draft the list is
          // saved from, and an unfinished row is reported at save time.
          state.exceptionSiteEditing = null;
        } else {
          state.exceptionSiteSelected =
            state.exceptionSiteSelected === index ? null : index;
        }
        state.notice = null;
        render();
      }
      return;
    }
    const action = target.closest<HTMLElement>("[data-admin-action]")?.dataset.adminAction;
    if (!action) return;
    if (action === "reload") {
      void (async () => {
        await reloadAll();
        state.notice = null;
        render();
      })();
    } else if (action === "reload-application-preferences") {
      void ensureApplicationPreferences();
    } else if (action === "new-dict" && canAdmin) {
      state.dictionaryMode = "create";
      state.editingRevision = null;
      state.draft = defaultDraft();
      state.notice = null;
      render();
    } else if (action === "new-currency" && canAdmin) {
      state.currencyMode = "create";
      state.currencyEditingId = null;
      state.currencyRevision = null;
      state.currencyDraft = defaultCurrencyDraft();
      state.notice = null;
      render();
    } else if (action === "modify-consent" && canAdmin) {
      // p.2 step 4 is reached through Modify: the stored text and flag are copied
      // into the form, which stays read-only until the administrator asks to edit.
      state.consentNoticeMode = "edit";
      primeConsentDraft();
      state.notice = null;
      render();
    } else if (action === "forget-my-consent") {
      // p.112 withdraws "your previous agreements to consent notices" in the plural,
      // so no type is named: every answer of this user goes back to Not Responded.
      void (async () => {
        state.busy = true;
        render();
        const result = await forgetConsentAnswer(transport, context);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Your consent answers were not withdrawn", "پاسخ‌های رضایت شما پس گرفته نشد")} — ${consentFailure(say, result.error.code)}`,
          );
          render();
          return;
        }
        notice(
          "ok",
          say(
            `Your acceptance was withdrawn for ${result.data.consentTypes.length} consent notice type(s) (p. 112).`,
            `پذیرش شما برای ${result.data.consentTypes.length} نوع اعلام رضایت پس گرفته شد (ص ۱۱۲).`,
          ),
        );
        await showMyConsent(state.consentSelected);
        render();
      })();
    } else if (action === "cancel-consent") {
      state.consentNoticeMode = "browse";
      primeConsentDraft();
      state.notice = null;
      render();
    } else if (action === "use-recommended-types") {
      // ch. 12 printed p. 3 prints the seven types Oracle recommends; the button only
      // types them into the field, so the administrator still has to save (D-606).
      preferenceDraft.invalidDocumentTypes =
        RECOMMENDED_INVALID_DOCUMENT_TYPES.join(", ");
      render();
    } else if (action === "cancel-dict") {
      state.dictionaryMode = "browse";
      state.editingRevision = null;
      state.notice = null;
      render();
    } else if (action === "cancel-cat") {
      state.categoryMode = "browse";
      state.categoryRevision = null;
      state.categoryDraft = emptyCategoryDraft();
      state.pendingDelete = null;
      state.notice = null;
      render();
    } else if (action === "cancel-udf") {
      state.udfMode = "browse";
      state.udfDraft = defaultUdf(state.udfSubjectArea);
      state.notice = null;
      render();
    } else if (action === "new-profile" && state.security?.canEdit) {
      state.securityMode = "create";
      state.securityDraft = defaultSecurityDraft(state.securityScope);
      state.notice = null;
      render();
    } else if (action === "cancel-profile") {
      state.securityMode = "browse";
      const shown = state.security?.profiles[0];
      state.securityDraft = shown
        ? securityDraftOf(shown)
        : defaultSecurityDraft(state.securityScope);
      state.notice = null;
      render();
    } else if (action === "new-user" && state.users?.canEditUsers) {
      // p. 73: Add opens an empty dialog; the default global profile is applied by
      // the server when the account is created without one.
      state.userMode = "create";
      state.userSelected = null;
      state.userDraft = defaultUserDraft();
      state.userPassword = "";
      state.userPasswordConfirm = "";
      state.notice = null;
      render();
    } else if (action === "cancel-user") {
      state.userMode = "browse";
      state.userPassword = "";
      state.userPasswordConfirm = "";
      selectUserFromList();
      state.notice = null;
      render();
    } else if (action === "cancel-calendar") {
      state.calendarEditingId = null;
      state.calendarMode = "browse";
      state.calendarDraft = defaultCalendarDraft();
      state.notice = null;
      render();
    } else if (action === "cancel-period") {
      state.periodEditingId = null;
      state.periodDraft = nextPeriodDraft(state.periods);
      state.notice = null;
      render();
    } else if (action === "sort-privileges") {
      state.securitySort = state.securitySort === "selected" ? "name" : "selected";
      render();
    } else if (action === "add-site" && canAdmin) {
      // ch. 12 printed p. 4: "Click Add and enter the website", so Add gives the
      // administrator a row to type into rather than a row that must then be opened.
      state.exceptionSiteDraft = [
        ...state.exceptionSiteDraft,
        { template: "", isLaunchable: false },
      ];
      state.exceptionSiteEditing = state.exceptionSiteDraft.length - 1;
      state.exceptionSiteSelected = state.exceptionSiteEditing;
      state.notice = null;
      render();
      host.querySelector<HTMLInputElement>("[data-admin-site-template]")?.focus();
    } else if (action === "delete-site" && canAdmin) {
      // ch. 14 printed p. 62: "Delete: Removes the selected website". The row leaves the
      // draft only; the stored list is untouched until the list is saved, which is why no
      // printed page asks this tab for a deletion confirmation.
      const index = state.exceptionSiteSelected;
      if (index === null || index >= state.exceptionSiteDraft.length) {
        notice(
          "error",
          say(
            "Select a website in the list, then choose Delete (p. 62).",
            "ابتدا یک وب‌گاه را در فهرست انتخاب کنید، سپس Delete را بزنید (ص ۶۲).",
          ),
        );
        render();
      } else {
        state.exceptionSiteDraft = state.exceptionSiteDraft.filter(
          (_, position) => position !== index,
        );
        state.exceptionSiteSelected = null;
        state.exceptionSiteEditing =
          state.exceptionSiteEditing === index
            ? null
            : (state.exceptionSiteEditing ?? 0) > index
              ? (state.exceptionSiteEditing ?? 0) - 1
              : state.exceptionSiteEditing;
        notice(
          "ok",
          say(
            "The website is removed from the list you are editing; it leaves the stored list when you save.",
            "این وب‌گاه از فهرست در حال ویرایش حذف شد؛ با ذخیره از فهرست ذخیره‌شده هم بیرون می‌رود.",
          ),
        );
        render();
      }
    } else if (action === "sort-sites") {
      // "Site list: Displays a sortable list of sites" (ch. 14 printed p. 62). The order is
      // the view's; the stored list keeps the order it was served in, because the printed
      // pages give sorting no effect on what is saved.
      state.exceptionSiteSort =
        state.exceptionSiteSort === "none"
          ? "asc"
          : state.exceptionSiteSort === "asc"
            ? "desc"
            : "none";
      state.notice = null;
      render();
    } else if (action === "save-sites" && canAdmin) {
      if (!state.exceptionSites) {
        notice(
          "error",
          say(
            "The site list has not been read, so there is nothing to save against.",
            "فهرست وب‌گاه خوانده نشده است، پس چیزی برای ذخیره کردن وجود ندارد.",
          ),
        );
        render();
      } else if (state.exceptionSiteDraft.some((row) => !row.template.trim())) {
        // An unfinished row is not a template that the printed rules can judge; the tab
        // says so instead of sending a list it knows the server will refuse whole.
        notice(
          "error",
          say(
            "A listed row has no website yet. Enter it, or delete the row, before saving.",
            "یک ردیف فهرست هنوز وب‌گاه ندارد. پیش از ذخیره آن را وارد یا حذف کنید.",
          ),
        );
        render();
      } else {
        const expectedRevision = state.exceptionSites.revision;
        void (async () => {
          state.busy = true;
          render();
          const result = await saveExceptionSites(
            transport,
            context,
            state.exceptionSiteDraft,
            expectedRevision,
          );
          state.busy = false;
          if (!result.ok) {
            // Every refusal is the server's, and the list is re-read after it so the tab
            // shows the rows that survived rather than the ones it tried to write.
            const reloaded = await loadExceptionSites(transport, context);
            if (reloaded.ok) applyExceptionSites(reloaded);
            notice(
              "error",
              `${say("The site list was not saved", "فهرست وب‌گاه ذخیره نشد")} — ${siteFailure(say, result.error.code)}`,
            );
            render();
            return;
          }
          applyExceptionSites(result);
          // The write advanced the same revision the Preferences tab guards on, so the
          // other tab of the dialog is told rather than left to fail its next save.
          if (state.preferences) {
            state.preferences = { ...state.preferences, revision: result.data.revision };
          }
          notice(
            "ok",
            say(
              `Site list saved as revision ${result.data.revision}: ${result.data.sites.filter((row) => row.isLaunchable).length} of ${result.data.sites.length} website(s) are launchable (p. 4).`,
              `فهرست وب‌گاه به نسخهٔ ${result.data.revision} ذخیره شد: ${result.data.sites.filter((row) => row.isLaunchable).length} از ${result.data.sites.length} وب‌گاه برای کاربران قابل اجرا است (ص ۴).`,
            ),
          );
          render();
        })();
      }
    }
  });

  host.addEventListener("input", (event) => {
    const target = event.target as HTMLInputElement;
    // Both preferences forms carry the same eight General settings, so a keystroke says which row drafts
    // by its name: the `admin-app-` prefix is rendered only inside
    // `[data-admin-application-preferences-form]` (`generalFieldsHtml(draft, disabled, "app-")`), and the
    // switch below runs on the prefix stripped back to the shared `admin-` spelling.
    const fromAppRow = target.name.startsWith("admin-app-");
    let draft: AdminPreferencesInput = preferenceDraft;
    if (fromAppRow) {
      if (!applicationDraft) return;
      draft = applicationDraft;
    }
    const field = fromAppRow ? target.name.replace(/^admin-app-/, "admin-") : target.name;
    // The three tabs ch. 12 printed pp. 6-7 documents are groups of numeric fields, so one
    // data-driven branch covers all twenty-three of them: the markup names its group and its own
    // key, the draft keeps the digits, and the note under the tab is rewritten in place. A full
    // render here would drop the caret out of the number still being typed, which is the same reason
    // the document list below updates its hint by hand.
    const limitGroup = target.dataset.adminLimit;
    const limitKey = target.dataset.adminLimitKey;
    if (limitGroup && limitKey) {
      const digits = target.value.replace(/\D/g, "").slice(0, 6);
      const number = digits === "" ? null : Number(digits);
      if (limitGroup === "id-lengths") {
        preferenceDraft.idLengths = {
          ...(preferenceDraft.idLengths ?? state.preferences?.idLengths ?? {}),
          [limitKey]: number,
        };
      } else if (limitGroup === "data-limits") {
        preferenceDraft.dataLimits = {
          ...(preferenceDraft.dataLimits ?? state.preferences?.dataLimits ?? {}),
          [limitKey]: number,
        };
      } else if (limitGroup === "time-periods") {
        preferenceDraft.timePeriods = timePeriodsDraft((current) => ({
          ...current,
          hours: { ...current.hours, [limitKey]: number },
        }));
      }
      return;
    }
    const abbreviationKey = target.dataset.adminAbbreviation;
    if (abbreviationKey) {
      // p. 173 asks for an abbreviation per increment and states no length, so the only bound applied
      // here is CUBI's own storage guard; the tab says so rather than hiding it.
      preferenceDraft.timePeriods = timePeriodsDraft((current) => ({
        ...current,
        abbreviations: {
          ...current.abbreviations,
          [abbreviationKey]: target.value.slice(0, ADMIN_TIME_PERIOD_ABBREVIATION_MAX),
        },
      }));
      return;
    }
    if (target.name === "admin-ev-performance-factor") {
      // p. 57 gives this field to one option alone - "If you choose this option, type a
      // factor in the PF field." - and the server stores a positive decimal. The digits are
      // kept as typed (a full render would drop the caret), and only the note is rewritten.
      const typed = target.value.replace(/[^0-9.]/g, "");
      const digits = typed.replace(/\.(?=.*\.)/g, "").slice(0, 12);
      if (digits !== target.value) target.value = digits;
      const next = {
        ...(preferenceDraft.earnedValue ?? EARNED_VALUE_DEFAULT),
        performanceFactor: digits,
      };
      preferenceDraft.earnedValue = next;
      const evHint = host.querySelector<HTMLElement>("[data-admin-earned-value-hint]");
      if (evHint) evHint.textContent = earnedValueNotice(next);
      return;
    }
    if (target.name === "admin-online-help-url") {
      // ch. 12 printed p. 8 makes a removed URL a decision ("Remove the URL to disable the Online
      // Help option from the Help menu for all users"), so the blank is kept as the blank rather than
      // falling back to the printed default.
      preferenceDraft.onlineHelpUrl = target.value;
      const f1 = host.querySelector<HTMLInputElement>("[data-admin-online-help-f1]");
      if (f1) {
        const unreachable = target.value.trim() === "";
        if (unreachable) {
          f1.checked = false;
          preferenceDraft.onlineHelpF1Enabled = false;
        }
        f1.disabled = unreachable || !canAdmin;
      }
      const hint = host.querySelector<HTMLElement>("[data-admin-online-help-hint]");
      if (hint && state.preferences) {
        hint.textContent = onlineHelpNotice(state.preferences);
      }
      return;
    }
    switch (field) {
      case "admin-currency": draft.currency = target.value.toUpperCase(); break;
      case "admin-unit": draft.unitOfMeasure = target.value; break;
      case "admin-code-separator":
        // p. 71 types "a new character", so the field carries one at most; the
        // server still refuses a blank or unprintable choice.
        draft.codeSeparator = target.value.slice(0, 1);
        break;
      case "admin-activity-duration": {
        // p. 5 types a count next to the unit the select holds, so the two
        // controls compose the one stored form ("5d").
        const digits = target.value.replace(/\D/g, "").slice(0, 4);
        draft.defaultActivityDuration = digits
          ? `${digits}${splitActivityDuration(draft.defaultActivityDuration ?? "").unit}`
          : "";
        break;
      }
      case "admin-invalid-document-types": {
        // p. 3 types "a comma-separated list of file types", so the field is kept
        // verbatim and the note is rewritten in place; a full render would drop the
        // caret out of the list the administrator is still typing.
        draft.invalidDocumentTypes = target.value;
        const hint = host.querySelector<HTMLElement>("[data-admin-document-types-hint]");
        if (hint) {
          hint.textContent = documentTypesNotice(
            splitInvalidDocumentTypes(target.value),
          );
        }
        break;
      }
      case "admin-site-template": {
        // The typed text is kept verbatim, spaces included. ch. 12 printed p. 4 refuses a
        // template that holds a space and names the six schemes a template must begin
        // with; a client that quietly repaired either would be storing a site the
        // administrator never typed, so the server's refusal is what reaches them.
        const index = Number(target.dataset.adminSiteTemplate);
        const row = state.exceptionSiteDraft[index];
        if (row) row.template = target.value;
        break;
      }
      case "admin-dict-entry": state.draft.entryId = target.value; break;
      case "admin-dict-label": state.draft.label = target.value; break;
      case "admin-dict-sequence": state.draft.sequence = Number(target.value); break;
      case "admin-cat-entry-id": state.categoryDraft.entryId = target.value.trim(); break;
      case "admin-cat-label": state.categoryDraft.label = target.value; break;
      case "admin-wbs-name": state.wbsNameDraft = target.value; break;
      case "admin-udf-id": state.udfDraft.udfId = target.value.trim(); break;
      case "admin-udf-name": state.udfDraft.displayName = target.value; break;
      case "admin-udf-unit": state.udfDraft.unit = target.value.trim() || null; break;
      case "admin-udf-values":
        state.udfDraft.allowedValues = target.value
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean);
        break;
      case "admin-calendar-id":
        state.calendarDraft.calendarId = target.value.trim();
        if (state.calendarEditingId === null) state.calendarMode = "create";
        break;
      case "admin-calendar-name":
        state.calendarDraft.name = target.value;
        if (state.calendarEditingId === null) state.calendarMode = "create";
        break;
      case "admin-period-id": state.periodDraft.periodId = target.value; break;
      case "admin-user-login": state.userDraft.loginName = target.value; break;
      case "admin-user-name": state.userDraft.personalName = target.value; break;
      case "admin-user-email": state.userDraft.email = target.value; break;
      case "admin-user-phone": state.userDraft.officePhone = target.value; break;
      case "admin-user-resource": state.userDraft.calendarResourceId = target.value; break;
      case "admin-user-nodes":
        // p. 59: up to five resource nodes; the server refuses more, so the form
        // keeps what was typed and says why the save fails.
        state.userDraft.resourceNodes = target.value
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean);
        break;
      case "admin-user-password": state.userPassword = target.value; break;
      case "admin-user-password-confirm": state.userPasswordConfirm = target.value; break;
      case "admin-period-name": state.periodDraft.name = target.value; break;
      case "admin-period-start": state.periodDraft.startDate = target.value; break;
      case "admin-period-end": state.periodDraft.endDate = target.value; break;
      case "admin-period-batch-start": state.periodBatch.startDate = target.value; break;
      case "admin-period-batch-end": state.periodBatch.endDate = target.value; break;
      case "admin-period-batch-interval": state.periodBatch.interval = target.value; break;
      case "admin-profile-name": {
        state.securityDraft.name = target.value;
        // A new profile is only submittable once it is named (p. 76). Toggling the
        // button directly keeps the caret in the field instead of re-rendering.
        if (state.securityMode === "create") {
          const submit = target
            .closest("form")
            ?.querySelector<HTMLButtonElement>("button[type=submit]");
          if (submit) submit.disabled = !target.value.trim();
        }
        break;
      }
      default: break;
    }
  });

  host.addEventListener("change", (event) => {
    const target = event.target as HTMLInputElement | HTMLSelectElement;
    // Both preferences forms carry the same eight General settings, so a change says which row drafts by
    // its name: the `admin-app-` prefix is rendered only inside
    // `[data-admin-application-preferences-form]` (`generalFieldsHtml(draft, disabled, "app-")`), and the
    // switch below runs on the prefix stripped back to the shared `admin-` spelling.
    const fromAppRow = target.name.startsWith("admin-app-");
    let draft: AdminPreferencesInput = preferenceDraft;
    if (fromAppRow) {
      if (!applicationDraft) return;
      draft = applicationDraft;
    }
    const field = fromAppRow ? target.name.replace(/^admin-app-/, "admin-") : target.name;
    switch (field) {
      case "admin-date-display":
        draft.dateDisplay = target.value;
        break;
      case "admin-week-start":
        // p. 5 step 3 selects the day; "Not set" keeps the product's own week.
        draft.weekStartDay = target.value;
        break;
      case "admin-activity-duration-unit": {
        const count = splitActivityDuration(
          draft.defaultActivityDuration ?? "",
        ).count;
        draft.defaultActivityDuration = count ? `${count}${target.value}` : "";
        break;
      }
      case "admin-decimals":
        draft.decimalPlaces = Number(target.value);
        break;
      case "admin-fiscal-month":
        draft.fiscalYearStartMonth = Number(target.value);
        break;
      case "admin-dict-code":
        state.draft.dictionaryCode = dictionaryCodeOf(target.value);
        break;
      case "admin-udf-subject":
        state.udfSubjectArea = target.value;
        state.udfDraft = defaultUdf(target.value);
        state.udfMode = "browse";
        void reloadUdfs();
        break;
      case "admin-udf-type":
        state.udfDraft.dataType = target.value as UdfDataType;
        break;
      case "admin-dictionary-filter":
        state.filters.code = target.value;
        void reloadDictionaries();
        break;
      case "admin-dict-search":
        state.filters.search = target.value.trim();
        void reloadDictionaries();
        break;
      case "admin-site-mark": {
        // "Checkbox: Marked websites are launchable by users" (ch. 14 printed p. 62). The
        // mark belongs to the row, so the draft takes it and only that row's state column
        // is rewritten: a full render would drop the administrator out of the list they
        // are working down.
        const index = Number((target as HTMLElement).dataset.adminSiteMark);
        const row = state.exceptionSiteDraft[index];
        if (!row) break;
        row.isLaunchable = (target as HTMLInputElement).checked;
        const cell = host.querySelector<HTMLElement>(
          `[data-admin-site-row="${index}"] td:last-child`,
        );
        if (cell) {
          cell.textContent = row.isLaunchable
            ? say("Launchable", "قابل اجرا")
            : say("Listed, not launchable", "فهرست‌شده، غیرقابل اجرا");
        }
        break;
      }
      case "admin-consent-message":
        // Typing must not re-render, or the caret jumps out of the message area.
        state.consentDraft.message = target.value;
        break;
      case "admin-consent-type": {
        // p.2 step 3 selects the consent type the message area then edits.
        const chosen = (target as HTMLElement).dataset.adminConsentType ?? "";
        if (!chosen || !(target as HTMLInputElement).checked) break;
        state.consentSelected = chosen;
        state.consentNoticeMode = "browse";
        primeConsentDraft();
        state.notice = null;
        // Each type holds its own notice, so the user's answer shown below the form
        // belongs to the type that was just selected (p.112).
        if (!state.consentError) void showMyConsent(chosen).then(render);
        render();
        break;
      }
      case "admin-consent-enabled":
        if (state.consentNoticeMode === "edit") {
          state.consentDraft.isEnabled = (target as HTMLInputElement).checked;
        } else {
          render();
        }
        break;
      case "admin-consent-status-type":
        void (async () => {
          await showConsentAcceptance(target.value);
          render();
        })();
        break;
      case "admin-calendar-pick": {
        // Ch.14, Assign Financial Period Calendars: one row is selected before OK, so a
        // radio group carries the pick and choosing another row moves it.
        const picked = (target as HTMLElement).dataset.adminCalendarPick ?? "";
        if (picked && (target as HTMLInputElement).checked) {
          state.calendarPickedId = picked;
          state.notice = null;
          render();
        }
        break;
      }
      case "admin-calendar-default": {
        // p.21 step 4: "If you want this calendar to be the default financial period
        // calendar to be assigned to new projects … mar the Default option." One box
        // serves the register, so ticking another row is a Modify that moves the flag.
        const chosen = (target as HTMLElement).dataset.adminCalendarDefault ?? "";
        if (!chosen || !(target as HTMLInputElement).checked) break;
        const row = state.calendars.find((calendar) => calendar.calendarId === chosen);
        if (!row) break;
        if (row.isDefault) {
          render();
          break;
        }
        void (async () => {
          state.busy = true;
          render();
          const result = await saveFinancialPeriodCalendar(transport, context, {
            calendarId: row.calendarId,
            name: row.name,
            isDefault: true,
            stored: true,
          });
          state.busy = false;
          if (!result.ok) {
            notice(
              "error",
              `${say("Default calendar was not changed", "تقویم پیش‌فرض تغییر نکرد")} — ${calendarFailure(say, result.error.code)}`,
            );
            await reloadCalendars();
            return;
          }
          notice(
            "ok",
            `${say("Default financial period calendar:", "تقویم دورهٔ مالی پیش‌فرض:")} ${result.data.name}`,
          );
          await reloadCalendars();
        })();
        break;
      }
      case "admin-calendar-is-default":
        state.calendarDraft.isDefault = (target as HTMLInputElement).checked;
        if (state.calendarMode === "browse") state.calendarMode = "create";
        break;
      case "admin-period-status":
        state.periodDraft.status = target.value === "CLOSED" ? "CLOSED" : "OPEN";
        break;
      case "admin-period-batch-unit": {
        const unit = target.value === "MONTH" || target.value === "YEAR" ? target.value : "WEEK";
        state.periodBatch.unit = unit;
        // p.23: Period Ends On takes a weekday for weeks, a month for years, and is
        // disabled for months; Every Year makes each period one year long.
        const allowed: readonly string[] =
          unit === "WEEK" ? PERIOD_BATCH_WEEKDAYS : unit === "YEAR" ? PERIOD_BATCH_MONTHS : [];
        if (!allowed.includes(state.periodBatch.endsOn)) state.periodBatch.endsOn = "";
        if (unit === "YEAR") state.periodBatch.interval = "1";
        render();
        break;
      }
      case "admin-period-batch-ends-on":
        state.periodBatch.endsOn = target.value;
        break;
      case "admin-period-select": {
        // p. 24: the register is multi-select, so the selection is state the re-render
        // after any reload has to keep rather than read back out of the DOM.
        const picked = (target as HTMLElement).dataset.adminPeriodSelect ?? "";
        if (picked) {
          state.periodSelected = (target as HTMLInputElement).checked
            ? [...new Set([...state.periodSelected, picked])]
            : state.periodSelected.filter((id) => id !== picked);
          state.notice = null;
          render();
        }
        break;
      }
      case "admin-cat-search":
        state.categorySearch = target.value.trim();
        void loadCategoryGrid();
        break;
      case "admin-currency-amount":
        state.currencyPreviewAmount = target.value.trim() || "0";
        void refreshConversion().then(render);
        break;
      case "admin-currency-view":
        void (async () => {
          const preferences = state.preferences;
          if (!preferences) return;
          state.busy = true;
          render();
          const result = await chooseViewCurrency(
            transport,
            context,
            preferences,
            target.value,
          );
          state.busy = false;
          if (!result.ok) {
            notice(
              "error",
              `${say("Display currency was not saved", "ارز نمایش ذخیره نشد")} (${result.error.code})`,
            );
            await reloadCurrencies();
            return;
          }
          state.preferences = result.data;
          preferenceDraft = inputFrom(result.data);
          notice(
            "ok",
            result.data.viewCurrency
              ? say(
                  `Amounts display in ${result.data.viewCurrency}.`,
                  `مبالغ به ${result.data.viewCurrency} نمایش داده می‌شوند.`,
                )
              : say(
                  "Amounts display in the base currency.",
                  "مبالغ به ارز پایه نمایش داده می‌شوند.",
                ),
          );
          await refreshConversion();
          render();
        })();
        break;
      case "admin-use-assigned-calendar": {
        // ch. 14 printed p. 173 describes both states, and the state decides which of the four
        // factors the schedule paths obey, so the note under the tab is rewritten at once. Nothing is
        // written until Save preferences posts the row.
        const box = target as HTMLInputElement;
        preferenceDraft.timePeriods = timePeriodsDraft((base) => ({
          ...base,
          useAssignedCalendarHours: box.checked,
        }));
        render();
        break;
      }
      case "admin-online-help-f1": {
        // p. 108 prints the mark as unreachable while the URL is blank, and validate() refuses that
        // combination, so the dialog keeps the two controls in the only states the printed page allows.
        const box = target as HTMLInputElement;
        const url = (preferenceDraft.onlineHelpUrl ?? "").trim();
        preferenceDraft.onlineHelpF1Enabled = box.checked && url !== "";
        render();
        break;
      }
      case "admin-industry-type":
        // ch. 12 printed p. 9 makes the select the whole tab, so the draft carries it and the note
        // under the tab restates the two printed effects at once. Nothing is written until Save
        // preferences posts the row.
        preferenceDraft.industryType = target.value;
        render();
        break;
      case "admin-password-policy":
        // p. 59: the checkbox is what the Users password rules follow, so the
        // panel restates the active rule as soon as it is toggled.
        preferenceDraft.passwordPolicyEnabled = (target as HTMLInputElement).checked;
        render();
        break;
      case "admin-summarize-by-calendar":
      case "admin-summarize-by-financial":
      case "admin-summarize-wbs-interval":
      case "admin-summarize-resource-interval": {
        // ch. 11 printed pp. 9-10 makes each of the four controls a statement about the next
        // Tools, Summarize run, so the draft carries it and the note under the tab restates
        // that run's effect at once. Nothing is written until Save preferences posts the row.
        const box = target as HTMLInputElement;
        const next = { ...(preferenceDraft.summarizePeriods ?? SUMMARIZE_PERIODS_DEFAULT) };
        if (box.type === "checkbox") {
          if (box.name === "admin-summarize-by-calendar") next.byCalendar = box.checked;
          else next.byFinancialPeriod = box.checked;
        } else if (box.name === "admin-summarize-wbs-interval") {
          next.wbsInterval = box.value;
        } else {
          next.resourceInterval = box.value;
        }
        preferenceDraft.summarizePeriods = next;
        render();
        break;
      }
      case "admin-ev-performance-technique":
      case "admin-ev-etc-technique":
      case "admin-ev-calculation-mode": {
        // ch. 12 printed p. 7 makes each of the three sections a statement about the next
        // earned value calculation, so the draft carries the whole group and the note under
        // the tab restates it at once. Nothing is written until Save preferences posts the row.
        const pick = target as HTMLSelectElement;
        const next = { ...(preferenceDraft.earnedValue ?? EARNED_VALUE_DEFAULT) };
        if (pick.name === "admin-ev-performance-technique") {
          next.performanceTechnique = pick.value;
        } else if (pick.name === "admin-ev-etc-technique") {
          next.etcTechnique = pick.value;
          // The PF field belongs to "PF =" alone, and the route refuses a factor stored under
          // any other method, so switching away from it clears the typed value here rather
          // than carrying a group the save cannot accept.
          if (pick.value !== "USER_PF") next.performanceFactor = "";
        } else {
          next.calculationMode = pick.value;
        }
        preferenceDraft.earnedValue = next;
        render();
        break;
      }
      case "admin-user-state":
        state.userDraft.status = target.value === "inactive" ? "inactive" : "active";
        break;
      case "admin-user-profile":
        state.userDraft.globalProfileId = target.value;
        render();
        break;
      case "admin-user-all-resources":
        state.userDraft.resourceAllAccess = (target as HTMLInputElement).checked;
        break;
      case "admin-user-resource-mode": {
        // p. 79 names three modes; only two columns store them, so the third value
        // is the empty node list rather than a new field.
        const mode = target.value === "all" || target.value === "selected" ? target.value : "none";
        state.userDraft.resourceMode = mode;
        state.userDraft.resourceAllAccess = mode === "all";
        // p. 59: "To disable access to all resources, clear the All Resource Access
        // checkbox (if necessary), and do not select a resource node" - so No Resources
        // empties the list, while All Resources leaves the stored nodes alone.
        if (mode === "none") state.userDraft.resourceNodes = [];
        state.notice = null;
        render();
        break;
      }
      case "admin-project-access-profile":
        state.assignProfileId = target.value;
        render();
        break;
      case "admin-user-search":
        state.userFilters.query = target.value.trim();
        void reloadUsers();
        break;
      case "admin-user-status":
        state.userFilters.status = target.value;
        void reloadUsers();
        break;
      case "admin-user-module-filter":
        state.userFilters.module = target.value;
        void reloadUsers();
        break;
      default: {
        const moduleKey = (target as HTMLElement).dataset.adminUserModule;
        if (moduleKey !== undefined) {
          const next = new Set(state.userDraft.modules);
          if ((target as HTMLInputElement).checked) next.add(moduleKey);
          else next.delete(moduleKey);
          // p. 60: an Admin Superuser automatically holds every module; the box is
          // still editable because the profile is what decides that server-side.
          state.userDraft.modules = [...next].sort();
          state.notice = null;
          render();
          break;
        }
        const nodeKey = (target as HTMLElement).dataset.adminUserNode;
        if (nodeKey !== undefined) {
          const max = state.users?.passwordPolicy.resourceNodeMax ?? 5;
          const next = toggleResourceNode(state.userDraft.resourceNodes, nodeKey, max);
          state.userDraft.resourceNodes = next.nodes;
          // p. 59: "select up to five resource nodes". The panel says so and leaves
          // the stored list alone rather than queuing a write the server refuses.
          state.notice = next.refused
            ? { kind: "error", message: usersFailure(say, "USER_RESOURCE_NODES_LIMIT") }
            : null;
          render();
          break;
        }
        if (target.matches("[data-draft-attr]")) {
          const draftKey = (target as HTMLElement).dataset.draftAttr ?? "";
          if (draftKey) {
            state.categoryDraft.attributes[draftKey] = (target as HTMLInputElement).checked;
          }
        } else if (target.matches("[data-admin-cat-attr]")) {
          void persistCategoryAttribute(target as HTMLInputElement);
        } else if (target.matches("[data-admin-dict-active]")) {
          state.draft.isActive = (target as HTMLInputElement).checked;
        } else if (target.name === "admin-udf-writable") {
          state.udfDraft.writable = (target as HTMLInputElement).checked;
        } else if (target.name === "admin-udf-nullable") {
          state.udfDraft.nullable = (target as HTMLInputElement).checked;
        } else if (target.name === "admin-profile-default") {
          state.securityDraft.isDefault = (target as HTMLInputElement).checked;
          render();
        } else {
          const privilegeKey = (target as HTMLElement).dataset.adminPrivilege;
          if (privilegeKey && state.security) {
            const next = new Set(state.securityDraft.privileges);
            if ((target as HTMLInputElement).checked) next.add(privilegeKey);
            else next.delete(privilegeKey);
            // "This privilege also selects …" (p. 63): the stored set is the
            // closure of what is ticked, exactly as the server will save it.
            state.securityDraft.privileges = [
              ...autoSelectedPrivileges(state.security.privileges, next),
            ].sort();
            state.notice = null;
            render();
          }
        }
        break;
      }
    }
  });

  host.addEventListener("submit", (event) => {
    const form = event.target as HTMLFormElement;
    event.preventDefault();
    if (state.busy) return;
    const securityForm = form.matches("[data-admin-profile-form]");
    const usersForm = form.matches("[data-admin-user-form]");
    // Security writes are gated by the privilege the guide names (p. 63), which the
    // server reports through canEdit; the other forms keep the coarse admin gate.
    if (securityForm ? !state.security?.canEdit : usersForm ? !state.users?.canEditUsers : !canAdmin) return;
    if (form.matches("[data-admin-consent-form]")) {
      const stored = state.consentNotices.find(
        (row) => row.consentType === state.consentSelected,
      );
      if (!stored) return;
      // The message area is the consent text itself, so leading and trailing
      // spaces are kept: only an all-blank box is treated as no text at all.
      const message = state.consentDraft.message;
      const draft: ConsentNoticeDraft = {
        consentType: stored.consentType,
        message,
        isEnabled: state.consentDraft.isEnabled,
      };
      state.busy = true;
      render();
      void (async () => {
        const result = await saveConsentNotice(transport, context, draft, {
          expectedRevision: stored.revision,
        });
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Consent notice was not saved", "پیام اعلام رضایت ذخیره نشد")} — ${consentFailure(say, result.error.code)}`,
          );
          await reloadConsentNotices();
          return;
        }
        state.consentNoticeMode = "browse";
        state.consentSelected = result.data.consentType;
        notice(
          "ok",
          say(
            `Consent notice saved as revision ${result.data.revision}. Editing the text sends every user back to the dialog (p. 38).`,
            `پیام اعلام رضایت به نسخهٔ ${result.data.revision} ذخیره شد. تغییر متن، کاربران را دوباره به پیام بازمی‌گرداند (ص ۳۸).`,
          ),
        );
        await reloadConsentNotices();
        // p.38: editing the text sends every user back to the dialog, the viewer
        // included, so the panel's own status is read again rather than kept.
        await showMyConsent(state.consentSelected);
        render();
      })();
      return;
    }
    if (form.matches("[data-admin-currency-form]")) {
      void (async () => {
        const raw = (name: string): string =>
          form.querySelector<HTMLInputElement | HTMLSelectElement>(`[name="${name}"]`)
            ?.value ?? "";
        const value = (name: string): string => raw(name).trim();
        const editing = state.currencyMode === "edit";
        const row = editing
          ? state.currencies.find((item) => item.currencyId === state.currencyEditingId)
          : undefined;
        const draft: AdminCurrencyDraft = {
          currencyId: value("admin-cur-id").toUpperCase(),
          name: value("admin-cur-name"),
          symbol: value("admin-cur-symbol"),
          exchangeRate: value("admin-cur-rate") || "1",
          // §6 p.53: the Base box cannot be marked or cleared, so an edit keeps
          // the stored flag and a new row is always a view currency.
          isBase: editing ? row?.isBase === true : false,
          // A space is a legal thousands separator, so these two are not trimmed.
          decimalSeparator: raw("admin-cur-decimal-separator") || ".",
          thousandsSeparator: raw("admin-cur-thousands-separator") || ",",
          decimalPlaces: Number(value("admin-cur-decimals") || "2"),
          negativeFormat: (value("admin-cur-format") || "minus") as CurrencyNegativeFormat,
        };
        state.busy = true;
        render();
        const result = await saveCurrency(transport, context, draft,
          editing
            ? {
                currentCurrencyId: state.currencyEditingId ?? undefined,
                expectedRevision: state.currencyRevision ?? 0,
              }
            : {
                idempotencyKey: `admin-cur-${Date.now().toString(36)}-${Math.random()
                  .toString(36)
                  .slice(2)}`,
              },
        );
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Currency was not saved", "ارز ذخیره نشد")} (${result.error.code})`,
          );
          if (result.error.code === "ADMIN_CURRENCY_REVISION_CONFLICT") {
            state.currencyMode = "browse";
            state.currencyEditingId = null;
            state.currencyRevision = null;
            await reloadCurrencies();
            return;
          }
          render();
          return;
        }
        state.currencyMode = "browse";
        state.currencyEditingId = null;
        state.currencyRevision = null;
        state.currencyDraft = defaultCurrencyDraft();
        notice(
          "ok",
          say(
            `${result.data.currencyId} (${result.data.name}) saved.`,
            `${result.data.currencyId} (${result.data.name}) ذخیره شد.`,
          ),
        );
        await reloadCurrencies();
      })();
      return;
    }
    if (form.matches("[data-admin-application-preferences-form]")) {
      void (async () => {
        const stored = state.applicationPreferences;
        if (!stored || !applicationDraft) return;
        state.busy = true;
        render();
        const result = await saveApplicationPreferences(
          transport,
          context,
          applicationDraft,
          stored.revision,
        );
        state.busy = false;
        if (!result.ok) {
          if (result.error.code === "ADMIN_PREFERENCES_REVISION_CONFLICT") {
            const reloaded = await loadApplicationPreferences(transport, context);
            if (reloaded.ok) {
              state.applicationPreferences = reloaded.data;
              applicationDraft = inputFrom(reloaded.data);
              state.applicationError = null;
            }
          }
          notice("error", `${say("Application-wide defaults were not saved", "تنظیمات سراسری ذخیره نشد")} (${result.error.code}${refusedFieldLabel(result.error.details)})`);
          render();
          return;
        }
        state.applicationPreferences = result.data;
        applicationDraft = inputFrom(result.data);
        // The organization's row is what a project without a row of its own resolves to, so this Save
        // makes the project tab's numbers stale whether or not the project has a row. Re-reading it is
        // the resolver's answer after the write, banner included - the half `resolve_preferences` promises
        // and a dialog that kept its old copy would contradict.
        const projectRow = await loadPreferences(transport, context);
        if (projectRow.ok) {
          state.preferences = projectRow.data;
          preferenceDraft = inputFrom(projectRow.data);
        }
        // No exception-site revision sync here, unlike the project branch below: that one is right
        // because the Preferences and Exception Site List tabs write the same row, while this row is
        // a different one with its own counter, and renumbering the project's guard from it would
        // make the next site-list save conflict on a revision that never existed.
        onPreferencesSaved?.(projectRow.ok ? projectRow.data : result.data);
        notice("ok", say("Application-wide defaults saved.", "تنظیمات سراسری ذخیره شد."));
        render();
      })();
      return;
    }

    if (form.matches("[data-admin-preferences-form]")) {
      void (async () => {
        if (!state.preferences) return;
        state.busy = true;
        render();
        const result = await savePreferences(
          transport,
          context,
          preferenceDraft,
          state.preferences.revision,
        );
        state.busy = false;
        if (!result.ok) {
          if (result.error.code === "ADMIN_PREFERENCES_REVISION_CONFLICT") {
            const reloaded = await loadPreferences(transport, context);
            if (reloaded.ok) {
              state.preferences = reloaded.data;
              preferenceDraft = inputFrom(reloaded.data);
            }
          }
          notice("error", `${say("Preferences were not saved", "ترجیحات ذخیره نشد")} (${result.error.code}${refusedFieldLabel(result.error.details)})`);
          render();
          return;
        }
        state.preferences = result.data;
        preferenceDraft = inputFrom(result.data);
        // Both tabs of this dialog write the one preferences row, so the site list is told
        // its guard moved instead of being left to meet a conflict on its next save.
        if (state.exceptionSites) {
          state.exceptionSites = {
            ...state.exceptionSites,
            revision: result.data.revision,
          };
        }
        // Only this form can change the General tab, so this is the point where the
        // shell's copies of the starting day and default duration go stale.
        onPreferencesSaved?.(result.data);
        notice("ok", say("Preferences saved.", "ترجیحات ذخیره شد."));
        render();
      })();
      return;
    }
    if (form.matches("[data-admin-dict-form]")) {
      void (async () => {
        state.busy = true;
        render();
        const editing = state.dictionaryMode === "edit";
        const result = await saveDictionary(
          transport,
          context,
          state.draft,
          editing ? state.editingRevision ?? undefined : undefined,
          editing ? undefined : `admin-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`,
        );
        state.busy = false;
        if (!result.ok) {
          notice("error", `${say("Entry was not saved", "ورودی ذخیره نشد")} (${result.error.code})`);
          if (result.error.code === "ADMIN_DICTIONARY_REVISION_CONFLICT") {
            state.dictionaryMode = "browse";
            await reloadDictionaries();
          } else {
            render();
          }
          return;
        }
        state.dictionaryMode = "browse";
        state.editingRevision = null;
        state.draft = defaultDraft();
        notice("ok", say("Dictionary entry saved.", "ورودی فهرست ذخیره شد."));
        await reloadDictionaries();
      })();
      return;
    }
    if (form.matches("[data-admin-cat-form]")) {
      void (async () => {
        if (!state.categoryCode) return;
        const editing = state.categoryMode === "edit";
        const row = state.categoryGrid?.rows.find(
          (item) => item.entryId === state.categoryDraft.entryId,
        );
        const sequence = editing
          ? row?.sequence ?? 0
          : (state.categoryGrid?.rows ?? []).reduce(
              (highest, item) => Math.max(highest, item.sequence),
              0,
            ) + 1;
        state.busy = true;
        render();
        const result = await saveDictionary(
          transport,
          context,
          {
            dictionaryCode: state.categoryCode as AdminDictionaryCode,
            entryId: state.categoryDraft.entryId,
            label: state.categoryDraft.label,
            sequence,
            isActive: row?.isActive ?? true,
            parentEntryId: editing ? row?.parentEntryId ?? null : null,
            attributes: { ...state.categoryDraft.attributes },
          },
          editing ? state.categoryRevision ?? undefined : undefined,
          editing
            ? undefined
            : `cat-${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`,
        );
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("The value was not saved", "مقدار ذخیره نشد")} (${result.error.code})`,
          );
          if (result.error.code === "ADMIN_DICTIONARY_REVISION_CONFLICT") {
            state.categoryMode = "browse";
            await loadCategoryGrid();
          } else {
            render();
          }
          return;
        }
        state.categoryMode = "browse";
        state.categoryRevision = null;
        state.categoryDraft = emptyCategoryDraft();
        notice("ok", say("Category value saved.", "مقدار دسته ذخیره شد."));
        await loadCategoryGrid();
      })();
      return;
    }
    if (form.matches("[data-admin-wbs-form]")) {
      void (async () => {
        if (!state.preferences) return;
        const name = (state.wbsNameDraft ?? "").trim();
        if (!name) {
          notice("error", say("The category name is required.", "نام دسته لازم است."));
          render();
          return;
        }
        state.busy = true;
        render();
        const result = await renameWbsCategory(transport, context, state.preferences, name);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("The category was not renamed", "دسته تغییر نام نیافت")} (${result.error.code})`,
          );
          render();
          return;
        }
        state.preferences = result.data;
        preferenceDraft = inputFrom(result.data);
        state.wbsNameDraft = null;
        notice(
          "ok",
          say(
            "WBS category renamed; its values keep their assignments.",
            "دستهٔ WBS تغییر نام یافت؛ مقادیر انتساب‌شان را نگه می‌دارند.",
          ),
        );
        await loadCategories();
      })();
      return;
    }
    if (form.matches("[data-admin-udf-form]")) {
      void (async () => {
        state.busy = true;
        render();
        const result = await saveUdfDefinition(transport, context, state.udfDraft);
        state.busy = false;
        if (!result.ok) {
          notice("error", `${say("User-defined field was not saved", "فیلد سفارشی ذخیره نشد")} (${result.error.code})`);
          render();
          return;
        }
        state.udfMode = "browse";
        state.udfSubjectArea = result.data.subjectArea;
        state.udfDraft = defaultUdf(result.data.subjectArea);
        notice("ok", say("User-defined field saved.", "فیلد سفارشی ذخیره شد."));
        await reloadUdfs();
      })();
      return;
    }
    if (form.matches("[data-admin-calendar-form]")) {
      void (async () => {
        const calendarId = state.calendarDraft.calendarId.trim();
        // p.21 step 2 adds the calendar; p.22 step 2 modifies the selected one. The ID
        // field is disabled during a Modify, so whether the register already holds it
        // decides which of the two commands the form is answering.
        const stored = state.calendars.some((calendar) => calendar.calendarId === calendarId);
        state.busy = true;
        render();
        const result = await saveFinancialPeriodCalendar(transport, context, {
          calendarId,
          name: state.calendarDraft.name,
          isDefault: state.calendarDraft.isDefault,
          stored,
        });
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("Financial period calendar was not saved", "تقویم دورهٔ مالی ذخیره نشد")} — ${calendarFailure(say, result.error.code)}`,
          );
          render();
          return;
        }
        state.calendarEditingId = null;
        state.calendarMode = "browse";
        state.calendarDraft = defaultCalendarDraft();
        notice(
          "ok",
          `${stored ? say("Financial period calendar saved.", "تقویم دورهٔ مالی ذخیره شد.") : say("Financial period calendar added.", "تقویم دورهٔ مالی افزوده شد.")} ${result.data.name}`,
        );
        await reloadCalendars();
      })();
      return;
    }
    if (form.matches("[data-admin-period-form]")) {
      void (async () => {
        const renaming = state.periodEditingId !== null;
        state.busy = true;
        render();
        const result = await createFinancialPeriod(transport, context, state.periodDraft);
        state.busy = false;
        if (!result.ok) {
          notice("error", `${say("Financial period was not saved", "دورهٔ مالی ذخیره نشد")} — ${periodFailure(say, result.error.code)}`);
          render();
          return;
        }
        state.periodEditingId = null;
        state.periodDraft = defaultPeriod();
        notice(
          "ok",
          renaming
            ? `${say("Financial period name saved.", "نام دورهٔ مالی ذخیره شد.")} ${result.data.periodId}`
            : say("Financial period saved.", "دورهٔ مالی ذخیره شد."),
        );
        await reloadPeriods();
      })();
      return;
    }
    if (form.matches("[data-admin-period-batch-form]")) {
      void (async () => {
        const problem = periodBatchProblem(say, state.periodBatch);
        if (problem) {
          notice("error", problem);
          render();
          return;
        }
        if (!canAdmin) {
          notice(
            "error",
            say(
              "Batch creation needs the project write privilege.",
              "ساخت دسته‌ای به دسترسی نوشتن روی پروژه نیاز دارد.",
            ),
          );
          render();
          return;
        }
        state.busy = true;
        render();
        const result = await createFinancialPeriodBatch(transport, context, state.periodBatch);
        state.busy = false;
        if (!result.ok) {
          notice(
            "error",
            `${say("The batch was not created", "دسته ساخته نشد")} — ${periodFailure(say, result.error.code)}`,
          );
          await reloadPeriods();
          return;
        }
        // The list the batch produced closes any open name edit.
        state.periodEditingId = null;
        state.periodDraft = defaultPeriod();
        state.periodBatch = defaultPeriodBatch();
        notice(
          "ok",
          `${say("Financial periods created in this batch.", "دوره‌های مالی این دسته ساخته شد.")} ${result.data.created}`,
        );
        await reloadPeriods();
      })();
      return;
    }
    if (usersForm) {
      void (async () => {
        const creating = state.userMode === "create";
        const draft = state.userDraft;
        // The disabled controls are the visible answer; this is the invisible one, so
        // a scripted submit cannot put a write through to the owner's row either.
        if (
          !creating &&
          state.users?.users.find((item) => item.userId === draft.userId)?.isProtected === true
        ) {
          notice("error", usersFailure(say, "GLOBAL_ADMIN_PROTECTED"));
          render();
          return;
        }
        const policy = state.users?.passwordPolicy;
        if (creating) {
          // Client-side pre-check only mirrors the documented rule (pp. 59, 73, 75);
          // the store remains the authority and can still refuse.
          const login = loginNameError(draft.loginName, policy?.loginNameMaxLength ?? 255);
          if (login) {
            notice("error", usersFailure(say, login));
            render();
            return;
          }
          if (!draft.personalName.trim()) {
            notice("error", usersFailure(say, "USER_PERSONAL_NAME_INVALID"));
            render();
            return;
          }
          const rule = passwordRuleError(state.userPassword, policy?.enabled ?? false);
          if (rule) {
            notice("error", usersFailure(say, rule));
            render();
            return;
          }
          if (!passwordsMatch(state.userPassword, state.userPasswordConfirm)) {
            notice(
              "error",
              say("The two passwords do not match (p. 73).", "دو رمز با هم برابر نیستند (ص ۷۳)."),
            );
            render();
            return;
          }
        } else if (!draft.userId || draft.revision === null) {
          return;
        }
        if (draft.resourceNodes.length > (policy?.resourceNodeMax ?? 5)) {
          notice("error", usersFailure(say, "USER_RESOURCE_NODES_LIMIT"));
          render();
          return;
        }
        state.busy = true;
        render();
        const result = creating
          ? await createUser(transport, context, draft, state.userPassword)
          : await updateUser(transport, context, draft);
        // Never leave the typed credential in the panel, whichever way the write went.
        state.userPassword = "";
        state.userPasswordConfirm = "";
        if (!result.ok) {
          state.busy = false;
          notice("error", usersFailure(say, result.error.code));
          if (result.error.code === "USER_REVISION_CONFLICT") {
            // The row moved under the dialog: reload so the next save carries the
            // current expected_revision instead of failing again.
            state.userMode = "browse";
            await reloadUsers();
          } else {
            render();
          }
          return;
        }
        let account = result.data;
        const partial: string[] = [];
        const moduleKeys = state.users?.modules.map((module) => module.key) ?? [];
        // Creating sends modules and profile with the account (p. 73); the resource
        // nodes are a follow-up write because the Add dialog creates the identity row
        // first and the node list belongs to the directory extras.
        if (creating && draft.resourceNodes.length) {
          const nodes = await updateUser(
            transport,
            context,
            { ...userDraftOf(account, moduleKeys), resourceNodes: draft.resourceNodes },
          );
          if (nodes.ok) account = nodes.data;
          else partial.push(nodes.error.code);
        }
        // Editing is a three-part write because the reference dialog keeps the
        // account, the module access and the profile separate (pp. 60, 76).
        if (!creating) {
          const wanted = [...draft.modules].sort();
          const stored = Object.keys(account.moduleAccess).filter((key) => account.moduleAccess[key]);
          if (wanted.join(",") !== stored.sort().join(",")) {
            const modules = await setUserModules(transport, context, account.userId, wanted);
            if (modules.ok) account = { ...account, moduleAccess: modules.data };
            else partial.push(modules.error.code);
          }
          const wantedProfile = draft.globalProfileId;
          if (wantedProfile !== (account.globalProfileId ?? "")) {
            const profile = wantedProfile
              ? await assignUserProfile(transport, context, {
                  userId: account.userId,
                  scope: "global",
                  profileId: wantedProfile,
                })
              : await assignUserProfile(transport, context, {
                  userId: account.userId,
                  scope: "global",
                  profileId: "",
                  remove: true,
                });
            if (profile.ok) account = profile.data.user;
            else partial.push(profile.error.code);
          }
        }
        state.busy = false;
        state.userMode = "browse";
        state.userSelected = account.userId;
        state.userDraft = userDraftOf(account, moduleKeys);
        notice(
          "ok",
          partial.length
            ? say(
                `Account saved, but ${partial.join(", ")} was not applied.`,
                `حساب ذخیره شد، اما ${partial.join("، ")} اعمال نشد.`,
              )
            : creating
              ? say(
                  `User ${account.loginName} added.`,
                  `کاربر ${account.loginName} افزوده شد.`,
                )
              : say("User saved.", "کاربر ذخیره شد."),
        );
        await reloadUsers();
      })();
      return;
    }
    if (form.matches("[data-admin-profile-form]")) {
      void (async () => {
        const creating = state.securityMode === "create";
        if (creating && !state.securityDraft.name.trim()) return;
        if (!creating && !state.securityDraft.profileId) return;
        state.busy = true;
        render();
        const result = creating
          ? await createSecurityProfile(transport, context, state.securityDraft)
          : await updateSecurityProfile(transport, context, state.securityDraft);
        state.busy = false;
        if (!result.ok) {
          notice("error", securityFailure(say, result.error.code));
          if (result.error.code === "REVISION_CONFLICT") {
            // The stored revision moved under the dialog; reload so the next save
            // carries the right expected_revision instead of failing again.
            await reloadSecurity();
          } else {
            render();
          }
          return;
        }
        state.securityMode = "browse";
        state.securityDraft = securityDraftOf(result.data);
        notice(
          "ok",
          creating
            ? say("Security profile added.", "پروفایل امنیتی افزوده شد.")
            : say("Security profile saved.", "پروفایل امنیتی ذخیره شد."),
        );
        await reloadSecurity();
      })();
    }
  });

  void reloadAll();
}
