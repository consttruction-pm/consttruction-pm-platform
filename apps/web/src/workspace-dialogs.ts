/**
 * Layout option dialogs for the Activities window. They edit the same state the
 * inline controls use (grouping, sorting, timescale, relationships) plus the
 * browser-local presentation model: table font/colours/row height and the Gantt
 * bar-style definitions. Every control applies immediately; there is no
 * decorative option without an effect.
 */
import type { ChromeLayoutState } from "./workspace-chrome.js";
import { accountPasswordCopy, accountPasswordPanelMarkup } from "./account-password.js";
import {
  DEFAULT_PAGE_SETUP,
  DEFAULT_PAGE_SETUP_SCALING,
  PAGE_SETUP_BANDS,
  PAGE_SETUP_BAND_SUBJECTS,
  PAGE_SETUP_MARGIN_LIMITS,
  PAGE_SETUP_OPTIONS_DATE_KINDS,
  PAGE_SETUP_ORIENTATIONS,
  PAGE_SETUP_PERCENT_LIMITS,
  PAGE_SETUP_PAGE_LIMITS,
  PAGE_SETUP_PRINT_DEFAULTS,
  PAGE_SETUP_PRINT_KEYS,
  PAGE_SETUP_SECTION_COUNTS,
  PAGE_SETUP_SIZES,
  PAGE_SETUP_SCALING_MODES,
  PAGE_SETUP_TABS,
  defaultPageSetupBand,
  formatPageSetupBandReadout,
  formatPageSetupLabel,
  formatPageSetupScalingLabel,
  pageSetupBandGeometry,
  pageSetupBandHasContent,
  pageSetupBandHeightOptions,
  pageSetupIncludeOnOptions,
  pageSetupPrintAvailability,
  isPageSetupTab,
  paperSizeDimensions,
  type PageSetup,
  type PageSetupBand,
  type PageSetupBandKind,
  type PageSetupBandSubject,
  type PageSetupBottomLayout,
  type PageSetupIncludeOn,
  type PageSetupOptions,
  type PageSetupOptionsDateKind,
  type PageSetupOrientation,
  type PageSetupPrintKey,
  type PageSetupScaling,
  type PageSetupScalingMode,
  type PageSetupSectionCount,
  type PageSetupSize,
  type PageSetupTab,
  type PageSetupTopLayout,
} from "./workspace-page-setup.js";
import {
  DEFAULT_USER_PREFERENCES,
  MAIL_PROTOCOLS,
  MAIL_SECURITY_PROTOCOLS,
  MAIL_SECURITY_PORTS,
  STARTUP_WINDOW_REMEMBER,
  mailReadout,
  parseUserPreferencesForm,
  startupWindowLabel,
  startupWindowOptions,
  type MailProtocol,
  type MailSecurity,
  type UserPreferences,
} from "./workspace-user-preferences.js";
import {
  REPORT_WIZARD_STEPS,
  REPORT_WIZARD_UNEVALUATED,
  defaultReportWizardDraft,
  reportWizardCatalogueParameters,
  reportWizardDefinitionLines,
  reportWizardFields,
  reportWizardStepLabel,
  isReportWizardStep,
  type ReportWizardDialogState,
  type ReportWizardStep,
} from "./workspace-report-wizard.js";
import {
  groupDepth,
  sortedGroupsForRender,
  defaultReportBatchesDraft,
  defaultReportGroupsDraft,
  type ReportBatchesDialogState,
  type ReportGroupsDialogState,
} from "./workspace-report-organizations.js";
import {
  ALL_PORTFOLIO_KEY,
  portfolioLabel,
  type PortfolioSelectionDialogState,
} from "./workspace-portfolio.js";
import {
  defaultLevelResourcesDraft,
  type LevelResourcesDialogState,
} from "./workspace-level-resources.js";

import {
  defaultMonitorThresholdsDraft,
  splitMonitorTargets,
  MONITOR_THRESHOLD_FORM_FIELDS,
  type MonitorThresholdsDialogState,
} from "./workspace-monitor-thresholds.js";

import {
  defaultSummarizeDraft,
  summarizeLastRunOn,
  summarizeNodeRows,
  summarizePeriodNotes,
  summarizePeriodOutcome,
  summarizeBaselineFieldText,
  summarizeBaselineNotes,
  summarizeBaselineOutcome,
  summarizeBaselineSourceText,
  SUMMARIZE_PERIOD_MODE_LABELS,
  SUMMARIZE_PERIOD_MODE_ORDER,
  SUMMARIZE_BASELINE_NOTE_TEXT,
  SUMMARIZE_SPREAD_METRIC_LABELS,
  SUMMARIZE_SUBJECT_KIND_LABELS,
  summarizeStoredModes,
  type SummarizeDialogState,
  type SummarizeNodeRow,
  type SummarizePeriodsView,
  type SummarizeScope,
} from "./workspace-summarize.js";
import {
  sortPublishRows,
  type PublishLayoutsDialogState,
} from "./workspace-publish-layouts.js";
import { industrySayArgs } from "./workspace-terminology.js";
import {
  CODE_DICTIONARY_SUBJECT_AREAS,
  CODE_DICTIONARY_WINDOW_WORDS,
  dictionaryRowsForRender,
  describeCodeDictionaryError,
  type CodeDictionaryDialogName,
  type CodeDictionaryDialogState,
} from "./workspace-code-dictionary.js";
import { codeHierarchy, type P6CodeDefinitionRecord } from "./workspace-codes.js";
import {
  SCHEDULE_CHECK_TABS,
  SCHEDULE_CHECK_TARGET_MAX_PERCENT,
  SCHEDULE_CHECK_THRESHOLD_MAX_WORKING_DAYS,
  SCHEDULE_CHECK_UNEVALUATED,
  defaultScheduleCheckSettings,
  formatScheduleCheckPercent,
  isScheduleCheckTab,
  scheduleCheckParameterLabel,
  scheduleCheckParametersForTab,
  scheduleCheckReportFileName,
  type ScheduleCheckDialogState,
  type ScheduleCheckTab,
} from "./workspace-schedule-check.js";
import {
  DEFAULT_PRESENTATION,
  GANTT_BAR_FILTERS,
  GANTT_BAR_KINDS,
  GANTT_BAR_PATTERNS,
  GANTT_BAR_SHAPES,
  GANTT_LABEL_FIELDS,
  GANTT_LABEL_POSITIONS,
  GANTT_ORDINAL_INTERVALS,
  GANTT_TIMESCALE_INTERVALS,
  TABLE_FONT_FAMILIES,
  WBS_CHART_BOX_FIELDS,
  CHART_BOX_HEIGHT_LIMITS,
  CHART_BOX_WIDTH_LIMITS,
  DEFAULT_CHART_BOX_SIZES,
  chartBoxBoxWidth,
  chartBoxTotalWidth,
  cloneChartBoxSizes,
  isHexColor,
  isIsoDate,
  normalizeBarStyle,
  normalizeGanttSettings,
  normalizePresentation,
  normalizeResourceAnalysis,
  normalizeTimescale,
  normalizeWbs,
  RESOURCE_ANALYSIS_INTERVALS,
  type GanttBarKind,
  type GanttBarStyle,
  type GanttBarStyleSet,
  type GanttTimescale,
  type TableFontFamily,
  type TablePresentation,
  type WbsChartBoxField,
  type WorkspacePresentation,
} from "./workspace-presentation.js";
import { timescaleTickScale } from "./workspace-gantt.js";
import {
  WORKSPACE_GROUP_FIELDS,
  isWorkspaceGroupFieldId,
  normalizeGroupLevels,
} from "./workspace-grouping.js";
import type { WorkspaceActivityGroupLevel } from "./workspace-model.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  ACTIVITY_FILTER_FIELDS,
  ACTIVITY_FILTER_SCOPES,
  activityFilterChoiceValues,
  activityFilterFieldLabel,
  activityFilterFieldType,
  activityFilterOperatorLabel,
  activityFilterOperatorsFor,
  canDeleteActivityFilter,
  copyActivityFilterAsLayout,
  deleteActivityFilter,
  duplicateActivityFilter,
  filterScopeLabel,
  findActivityFilter,
  getBuiltinActivityFilters,
  makeGlobalActivityFilter,
  normalizeActivityFilter,
  pasteActivityFilter,
  selectActivityFilter,
  setActiveActivityFilter,
  setActivityFilterAllActivities,
  setActivityFilterApplyMode,
  setActivityFilterCombine,
  upsertActivityFilter,
  type ActivityFilterCriterion,
  type ActivityFilterDefinition,
  type ActivityFilterFieldId,
  type ActivityFilterOperator,
  type ActivityFilterScope,
  type ActivityFilterState,
  type ActivityFilterPreview,
} from "./workspace-activity-filters.js";
import {
  CODE_DISPLAYS,
  DATE_ORDERS,
  DATE_SEPARATORS,
  TIME_DISPLAYS,
  TIME_UNITS,
  UNITS_TIME_DISPLAYS,
  normalizeFormats,
  type CodeDisplay,
  type DateOrder,
  type DisplayFormats,
  type TimeUnit,
  type TimeUnitFormat,
  type TimeDisplay,
  type UnitsTimeDisplay,
} from "./workspace-presentation.js";
import {
  VIEW_CURRENCIES,
  formatCostValue,
  formatDisplayDateTime,
  formatTimeQuantity,
  formatUnitsTime,
  timeFactorsFromCalendar,
  type TimeFactorSet,
} from "./workspace-formats.js";
import type { CalendarFactorSet } from "./workspace-calendars.js";
import type { WorkspaceCalendarMode } from "./workspace-model.js";

export type DesktopSortColumn = { id: string; label: string };

export type DesktopLayoutPatch = {
  groupBy?: "wbs" | "none";
  /** Ordered group plan from the Group and Sort dialog. */
  groupLevels?: readonly WorkspaceActivityGroupLevel[];
  sortColumnId?: string | null;
  sortDirection?: "asc" | "desc";
  /** Ordered multi-level sort from the Group and Sort dialog. */
  sortLevels?: readonly { columnId: string; direction: "asc" | "desc" }[];
  ganttScale?: ChromeLayoutState["ganttScale"];
  showRelationships?: boolean;
  density?: ChromeLayoutState["density"];
  rowHeight?: number;
  fontSize?: number;
  barHeight?: number;
  barTone?: "crimson" | "vermilion" | "amber";
  fontFamily?: TableFontFamily;
  textColor?: string;
  backgroundColor?: string;
  rowHeightMode?: TablePresentation["rowHeightMode"];
  showIcons?: boolean;
  lineNumbers?: boolean;
  bars?: GanttBarStyleSet;
  presentation?: WorkspacePresentation;
};

export type DialogOptions = {
  locale: string;
  layout: ChromeLayoutState;
  sortColumns: DesktopSortColumn[];
  sortColumnId: string | null;
  sortDirection: "asc" | "desc";
  sortLevels: readonly { columnId: string; direction: "asc" | "desc" }[];
  /** Ordered group plan currently applied; the dialog edits all three slots. */
  groupLevels?: readonly WorkspaceActivityGroupLevel[];
  rowHeight: number;
  fontSize: number;
  barHeight: number;
  barTone: DesktopLayoutPatch["barTone"];
  presentation: WorkspacePresentation;
  dataAvailability: { actual: boolean; baseline: boolean };
  /** Authoritative project Data Date; null when the read model exposes none. */
  dataDate?: string | null;
  /**
   * Calendar the Time Units and Dates samples are drawn in: the project's date
   * system and the Hours per Time Period its calendar snapshot declares. Every
   * preference is still editable without them; the dialog simply promises no
   * conversion it cannot prove.
   */
  calendarMode?: WorkspaceCalendarMode;
  calendarFactors?: CalendarFactorSet | null;
  /** Printed page contract for this user and project; defaults to the shipped A4 landscape. */
  pageSetup?: PageSetup;
  /**
   * ADM-004o — the account's own User Preferences record: the mail routing fields the Email tab
   * stores (Help pages.txt:2223-2249), the two wizard boxes of the Assistance tab (:2254-2260) and
   * the Startup Window plus the two at-startup dialogs of the Application tab (:2330-2343). Absent
   * reads as the shipped defaults, which is what an account that never opened the dialog has.
   */
  userPreferences?: UserPreferences;
  /**
   * ADM-004o Stage C — the two lists the Welcome dialog acts on, both read by the host: the projects
   * the current portfolio holds for this account, and the browser's recent register re-checked
   * against the projects it can still open. Absent means unread, which renders "nothing to list"
   * rather than a row the user cannot open.
   */
  welcomeProjects?: readonly { id: string; name: string }[];
  recentProjects?: readonly { id: string; name: string }[];
  /**
   * Which Page Setup tab the dialog is showing (Help p.111 gives the dialog a tab strip). This is
   * a dialog concern, not a print contract, so it is held by the host for the session and never
   * stored with the paper.
   */
  pageSetupTab?: PageSetupTab;
  /**
   * Help's "Options tab - Page Setup dialog box (not available for Reports)" (`:33753`): the
   * surface being printed decides whether the fifth tab exists at all.
   */
  pageSetupSurface?: "layout" | "report";
  /** The pane layout the Activity workspace shows, so the Options tab can follow Help's
   *  "The available options on this tab vary according to the current view" (`:33651-33652`).
   *  Typed as the print model's own layout union so a new top layout cannot reach the shell here
   *  without also reaching `pageSetupPrintAvailability`. */
  activityTopLayout?: PageSetupTopLayout;
  activityBottomLayout?: "details" | "trace-logic" | "usage-profile" | "usage-spreadsheet" | "none";
  /**
   * Tools > Check Schedule parameter sheet plus the last report this session
   * produced. Absent means the dialog has never been opened, which renders the
   * shipped defaults rather than an empty form.
   */
  scheduleCheck?: ScheduleCheckDialogState | null;
  /**
   * Tools > Report Wizard draft, the report catalogue it is being authored
   * against, and the last preview this session produced. Absent means the
   * wizard has never been opened, which renders an empty draft rather than a
   * form full of invented defaults.
   */
  reportWizard?: ReportWizardDialogState | null;
  /**
   * Tools > Report Groups / Batch Reports states over the stored organization
   * contract. Absent means the dialog has never been opened this session,
   * which renders an empty draft rather than invented rows.
   */
  reportGroups?: ReportGroupsDialogState | null;
  reportBatches?: ReportBatchesDialogState | null;
  /**
   * CB-36: the two enterprise code dictionaries Help's Dictionaries toolbar
   * opens. Absent means neither window has been opened this session, which
   * renders an unread notice rather than claiming the dictionary is empty.
   */
  codeDictionaries?: Partial<Record<CodeDictionaryDialogName, CodeDictionaryDialogState | null>> | null;
  /**
   * Tools > Level Resources state over the catalogue contract. Absent means
   * the dialog has never been opened this session; opening triggers the
   * catalogue read, so the dialog renders engine defaults until it arrives.
   */
  levelResources?: LevelResourcesDialogState | null;
  /** Tools > Monitor Thresholds (Help printed p.103 of 187); null means the register was never read. */
  monitorThresholds?: MonitorThresholdsDialogState | null;
  /**
   * File > Select Project Portfolio state over the session's stored choice
   * (`cubi-portfolio-selection.v1`). Absent means the dialog has never been opened
   * this session; opening triggers the read, so nothing is rendered from a guess.
   */
  portfolio?: PortfolioSelectionDialogState | null;
  /**
   * Tools > Summarize state over the `p6-summarize.v1` catalogue: the scope the
   * fly-out chose, the project's summarization settings and the last roll the
   * register held. Absent means the dialog has never been opened this session,
   * which renders "nothing read yet" instead of a table of invented values.
   */
  summarize?: SummarizeDialogState | null;
  /**
   * Tools > Publish > Activity Layouts / Tracking Layouts (Help v26 printed pp.147 and
   * 161 of 187). Each state is one register read: the activity half comes from the two
   * stored `/p6/layouts/{scope}/activity` documents, the tracking half from the
   * `/p6/tracking-layouts` list. Absent means the dialog has not been opened this
   * session, so the register renders "reading" rather than a table of invented layouts.
   */
  publishActivityLayouts?: PublishLayoutsDialogState | null;
  publishTrackingLayouts?: PublishLayoutsDialogState | null;
};

function t(locale: string, en: string, persian: string): string {
  return translateWorkspaceUiText(locale, en, persian);
}

function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

type Label = [string, string];
const BAR_KIND_LABELS: Record<GanttBarKind, Label> = {
  task: ["Task", "فعالیت"],
  critical: ["Critical", "بحرانی"],
  summary: ["Summary", "خلاصه"],
  milestone: ["Milestone", "نقطه عطف"],
  progress: ["Progress", "پیشرفت"],
  actual: ["Actual", "واقعی"],
  baseline: ["Baseline", "خط مبنا"],
};
const SHAPE_LABELS: Record<string, Label> = {
  bar: ["Bar", "میله"],
  line: ["Line", "خط"],
  "triangle-up": ["Triangle up", "مثلث رو به بالا"],
  "triangle-down": ["Triangle down", "مثلث رو به پایین"],
  diamond: ["Diamond", "لوزی"],
  circle: ["Circle", "دایره"],
  none: ["None", "بدون شکل"],
};
const PATTERN_LABELS: Record<string, Label> = {
  solid: ["Solid", "توپر"],
  striped: ["Striped", "راه‌راه"],
  hatched: ["Hatched", "هاشور"],
  outline: ["Outline", "قاب‌دار"],
};
const FILTER_LABELS: Record<string, Label> = {
  all: ["All activities", "همهٔ فعالیت‌ها"],
  task: ["Tasks and LOE", "فعالیت‌ها و سطح تلاش"],
  critical: ["Critical only", "فقط بحرانی"],
  noncritical: ["Non-critical", "غیربحرانی"],
  milestone: ["Milestones", "نقاط عطف"],
  summary: ["WBS summaries", "خلاصه‌های WBS"],
  "in-progress": ["In progress", "در حال اجرا"],
  completed: ["Completed", "تکمیل‌شده"],
  "not-started": ["Not started", "شروع‌نشده"],
};
const LABEL_FIELD_LABELS: Record<string, Label> = {
  none: ["No label", "بدون برچسب"],
  "activity-id": ["Activity ID", "شناسه فعالیت"],
  "activity-name": ["Activity name", "نام فعالیت"],
  "finish-id-name": ["Finish, ID, Name", "پایان، شناسه، نام"],
  duration: ["Duration", "مدت"],
  progress: ["Progress %", "درصد پیشرفت"],
};
const LABEL_POSITION_LABELS: Record<string, Label> = {
  "inside-left": ["Inside left", "داخل چپ"],
  "inside-center": ["Inside centre", "داخل وسط"],
  "inside-right": ["Inside right", "داخل راست"],
  above: ["Above", "بالا"],
  below: ["Below", "پایین"],
  right: ["Right", "راست"],
};
const FONT_FAMILY_LABELS: Record<TableFontFamily, Label> = {
  system: ["System UI", "قلم سیستم"],
  segoe: ["Segoe UI", "Segoe UI"],
  cairo: ["Cairo", "Cairo"],
  tahoma: ["Tahoma", "Tahoma"],
  consolas: ["Consolas", "Consolas"],
};

function selectOptions(values: readonly string[], labels: Record<string, Label>, selected: string, locale: string): string {
  return values.map((value) => {
    const label = labels[value] ?? [value, value];
    return `<option value="${esc(value)}"${value === selected ? " selected" : ""}>${esc(t(locale, label[0], label[1]))}</option>`;
  }).join("");
}

function buttons(locale: string, includeDefault = false): string {
  return `<div class="cp-dialog-buttons">
    <button type="submit" class="cp-dialog-primary" data-dialog-ok>${esc(t(locale, "OK", "تأیید"))}</button>
    <button type="button" data-dialog-cancel>${esc(t(locale, "Cancel", "لغو"))}</button>
    ${includeDefault ? `<button type="button" data-dialog-default>${esc(t(locale, "Default", "پیش‌فرض"))}</button>` : ""}
    <button type="button" data-dialog-help title="${esc(t(locale, "Keyboard help", "راهنمای کلیدها"))}">${esc(t(locale, "Help", "راهنما"))}</button>
  </div>`;
}

function shell(locale: string, id: string, title: string, body: string, includeDefault = false, footer?: string): string {
  return `<dialog class="cp-desktop-dialog cp-option-dialog" data-desktop-dialog="${id}" data-locale="${esc(locale)}" aria-labelledby="cp-dialog-${id}-heading">
    <form method="dialog" data-dialog-form="${id}">
      <h2 id="cp-dialog-${id}-heading">${esc(title)}</h2>
      <div class="cp-dialog-body">${body}</div>
      ${footer ?? buttons(locale, includeDefault)}
    </form>
  </dialog>`;
}

function tableEditor(optionsInput: DialogOptions, includeDisplayOptions: boolean): string {
  const { locale, presentation } = optionsInput;
  const table = presentation.table;
  return `${includeDisplayOptions ? '<input type="hidden" name="tableLineNumbers" value="1">' : ""}
    <input type="hidden" name="tableFields" value="1">
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Table font and colour", "قلم و رنگ جدول"))}</legend>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Font family", "خانوادهٔ قلم"))}</span>
        <select name="fontFamily">${selectOptions(TABLE_FONT_FAMILIES, FONT_FAMILY_LABELS, table.fontFamily, locale)}</select>
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Font size", "اندازهٔ قلم"))}</span>
        <select name="fontSize">${[9, 10, 11, 12, 13, 14, 15, 16].map((size) => `<option value="${size}"${table.fontSize === size ? " selected" : ""}>${size} px</option>`).join("")}</select>
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Text colour", "رنگ متن"))}</span>
        <input type="color" name="textColor" value="${esc(table.textColor)}">
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Background colour", "رنگ پس‌زمینه"))}</span>
        <input type="color" name="backgroundColor" value="${esc(table.backgroundColor)}">
      </label>
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Row height", "ارتفاع ردیف"))}</legend>
      <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "Row height mode", "حالت ارتفاع ردیف"))}">
        <label><input type="radio" name="rowHeightMode" value="keep"${table.rowHeightMode === "keep" ? " checked" : ""}> ${esc(t(locale, "Keep Current", "حفظ وضعیت فعلی"))}</label>
        <label><input type="radio" name="rowHeightMode" value="content"${table.rowHeightMode === "content" ? " checked" : ""}> ${esc(t(locale, "Optimize by content", "تنظیم بر اساس محتوا"))}</label>
        <label><input type="radio" name="rowHeightMode" value="fixed"${table.rowHeightMode === "fixed" ? " checked" : ""}> ${esc(t(locale, "Fixed height for all rows", "ارتفاع ثابت برای همهٔ ردیف‌ها"))}</label>
      </div>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Fixed height", "ارتفاع ثابت"))}</span>
        <input type="number" name="rowHeight" min="18" max="40" step="1" value="${table.rowHeight}" data-row-height-input${table.rowHeightMode === "fixed" ? "" : ' disabled aria-disabled="true"'}>
      </label>
      <p class="cp-dialog-note" data-row-height-note>${esc(t(locale, "The height applies only to Fixed height for all rows; Keep Current keeps the saved heights and Optimize by content sizes each row to its text.", "ارتفاع فقط در حالت «ارتفاع ثابت برای همهٔ ردیف‌ها» اعمال می‌شود؛ «حفظ وضعیت فعلی» ارتفاع ذخیره‌شده را نگه می‌دارد و «تنظیم بر اساس محتوا» هر ردیف را به اندازهٔ متن خود می‌کند."))}</p>
      <label class="cp-dialog-check"><input type="checkbox" name="showIcons"${table.showIcons ? " checked" : ""}> ${esc(t(locale, "Show activity type icons", "نمایش نماد نوع فعالیت"))}</label>
      ${includeDisplayOptions ? `<label class="cp-dialog-check"><input type="checkbox" name="lineNumbers"${table.lineNumbers ? " checked" : ""}> ${esc(t(locale, "Show line numbers", "نمایش شمارهٔ ردیف"))}</label>` : ""}
    </fieldset>
    ${includeDisplayOptions ? "" : `<button type="submit" class="cp-dialog-reset" name="tableReset" value="1" data-dialog-reset>${esc(t(locale, "Reset to defaults", "بازنشانی به پیش‌فرض"))}</button>`}`;
}

function barEditor(kind: GanttBarKind, style: GanttBarStyle, locale: string, availability: DialogOptions["dataAvailability"]): string {
  const label = BAR_KIND_LABELS[kind];
  const unavailable = (kind === "actual" && !availability.actual) || (kind === "baseline" && !availability.baseline);
  const note = unavailable
    ? `<p class="cp-dialog-note">${esc(kind === "actual"
      ? t(locale, "No actual start/finish dates are loaded, so this bar cannot be drawn.", "تاریخ واقعی شروع/پایان بارگذاری نشده است؛ این میله رسم نمی‌شود.")
      : t(locale, "No baseline dates are loaded, so this bar cannot be drawn.", "تاریخ خط مبنا بارگذاری نشده است؛ این میله رسم نمی‌شود."))}</p>`
    : "";
  return `<details class="cp-bar-style" data-bar-style="${kind}"${kind === "task" ? " open" : ""}>
    <summary><span class="cp-bar-swatch" style="background:${esc(style.bodyColor)};border-color:${esc(style.borderColor)}"></span><strong>${esc(t(locale, label[0], label[1]))}</strong><label class="cp-dialog-check"><input type="checkbox" name="bar.${kind}.visible"${style.visible && !unavailable ? " checked" : ""}${unavailable ? " disabled" : ""}> ${esc(t(locale, "Show", "نمایش"))}</label></summary>
    <fieldset class="cp-dialog-group"${unavailable ? " disabled" : ""}>
      ${note}
      <div class="cp-dialog-grid">
        <label class="cp-dialog-row"><span>${esc(t(locale, "Filter", "فیلتر"))}</span><select name="bar.${kind}.filter">${selectOptions(GANTT_BAR_FILTERS, FILTER_LABELS, style.filter, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Row", "ردیف"))}</span><select name="bar.${kind}.row">${[1, 2, 3].map((row) => `<option value="${row}"${style.row === row ? " selected" : ""}>${esc(t(locale, `Row ${row}`, `ردیف ${row}`))}</option>`).join("")}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Height", "ارتفاع"))}</span><input type="number" name="bar.${kind}.height" min="3" max="24" step="1" value="${style.height}"></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Start pattern", "الگوی شروع"))}</span><select name="bar.${kind}.startPattern">${selectOptions(GANTT_BAR_PATTERNS, PATTERN_LABELS, style.startPattern, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Pattern", "الگو"))}</span><select name="bar.${kind}.pattern">${selectOptions(GANTT_BAR_PATTERNS, PATTERN_LABELS, style.pattern, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Finish pattern", "الگوی پایان"))}</span><select name="bar.${kind}.finishPattern">${selectOptions(GANTT_BAR_PATTERNS, PATTERN_LABELS, style.finishPattern, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Start shape", "شکل شروع"))}</span><select name="bar.${kind}.startShape">${selectOptions(GANTT_BAR_SHAPES, SHAPE_LABELS, style.startShape, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Body shape", "شکل بدنه"))}</span><select name="bar.${kind}.bodyShape">${selectOptions(GANTT_BAR_SHAPES, SHAPE_LABELS, style.bodyShape, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Finish shape", "شکل پایان"))}</span><select name="bar.${kind}.finishShape">${selectOptions(GANTT_BAR_SHAPES, SHAPE_LABELS, style.finishShape, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Start colour", "رنگ شروع"))}</span><input type="color" name="bar.${kind}.startColor" value="${esc(style.startColor)}"></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Body colour", "رنگ بدنه"))}</span><input type="color" name="bar.${kind}.bodyColor" value="${esc(style.bodyColor)}"></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Finish colour", "رنگ پایان"))}</span><input type="color" name="bar.${kind}.finishColor" value="${esc(style.finishColor)}"></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Border colour", "رنگ حاشیه"))}</span><input type="color" name="bar.${kind}.borderColor" value="${esc(style.borderColor)}"></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Label", "برچسب"))}</span><select name="bar.${kind}.labelField">${selectOptions(GANTT_LABEL_FIELDS, LABEL_FIELD_LABELS, style.labelField, locale)}</select></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Label position", "جای برچسب"))}</span><select name="bar.${kind}.labelPosition">${selectOptions(GANTT_LABEL_POSITIONS, LABEL_POSITION_LABELS, style.labelPosition, locale)}</select></label>
      </div>
      <label class="cp-dialog-check"><input type="checkbox" name="bar.${kind}.necking"${style.necking ? " checked" : ""}> ${esc(t(locale, "Calendar nonwork time (neck the bar)", "زمان غیرکاری تقویم (باریک‌شدن میله)"))}</label>
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Bar Settings", "تنظیمات میله"))}</legend>
        <label class="cp-dialog-check"><input type="checkbox" name="bar.${kind}.showWhenCollapsed"${style.showWhenCollapsed ? " checked" : ""}> ${esc(t(locale, "Show bar when collapsed", "نمایش میله هنگام بستن شاخه"))}</label>
        <label class="cp-dialog-check"><input type="checkbox" name="bar.${kind}.showForGroupingBands"${style.showForGroupingBands ? " checked" : ""}> ${esc(t(locale, "Show bar for grouping bands", "نمایش میله برای باندهای گروه‌بندی"))}</label>
      </fieldset>
    </fieldset>
  </details>`;
}

const BUILTIN_FILTER_NAMES_FA: Record<string, string> = {
  "In Progress": "در جریان",
  "Not Started": "شروع‌نشده",
  Completed: "تکمیل‌شده",
  Critical: "بحرانی",
  "Non Critical": "غیربحرانی",
  "Negative Float": "شناوری منفی",
  Milestone: "نقطه عطف",
};

function filterDisplayName(filter: ActivityFilterDefinition, locale: string): string {
  return filter.builtin ? t(locale, filter.name, BUILTIN_FILTER_NAMES_FA[filter.name] ?? filter.name) : filter.name;
}

/**
 * One row of the version 26 Filter list. The category is carried by the tbody
 * header, so the row only needs the name in the Filter column and the checkbox
 * in the Select column.
 */
function filterListRow(filter: ActivityFilterDefinition, locale: string, selected: boolean, current: boolean, disableList: boolean): string {
  const scope = filter.scope ?? "layout";
  const name = filterDisplayName(filter, locale);
  return `<tr data-filter-id="${esc(filter.id)}" data-filter-name="${esc(name.toLocaleLowerCase())}" data-filter-scope="${esc(scope)}"${filter.builtin ? ' data-filter-builtin="true"' : ""}${current ? ' class="is-current"' : ""}>
      <td class="cp-filter-name"><button type="button" data-filter-row-select="${esc(filter.id)}" aria-pressed="${current}">${esc(name)}</button></td>
      <td class="cp-filter-select"><input type="checkbox" name="filterSelected" value="${esc(filter.id)}" aria-label="${esc(t(locale, `Select ${name}`, `انتخاب ${name}`))}"${selected ? " checked" : ""}${disableList ? " disabled" : ""}></td>
    </tr>`;
}

function filterList(state: DialogOptions["presentation"]["filters"], locale: string): string {
  const selected = new Set(state.selectedIds?.length ? state.selectedIds : state.activeId ? [state.activeId] : []);
  const currentId = state.selectedIds?.[0] ?? state.activeId ?? null;
  const saved = state.saved;
  const list = getBuiltinActivityFilters();
  const header = `<div class="cp-dialog-row cp-dialog-check">
      <label><input type="checkbox" name="filterAllActivities"${state.allActivities ? " checked" : ""}> ${esc(t(locale, "All Activities", "همهٔ فعالیت‌ها"))}</label>
    </div>`;
  const groups = ACTIVITY_FILTER_SCOPES.map((scope) => {
    const items = scope === "default"
      ? list
      : saved.filter((filter) => (filter.scope ?? "layout") === scope);
    const rows = items.map((filter) => filterListRow(filter, locale, selected.has(filter.id), filter.id === currentId, Boolean(state.allActivities))).join("");
    const empty = scope === "user"
      ? `<tr class="cp-filter-empty"><td colspan="2">${esc(t(locale, "User-defined filters are stored per user in the project database; this runtime keeps its saved filters with the layout.", "فیلترهای کاربر در پایگاه دادهٔ پروژه برای هر کاربر نگهداری می‌شوند؛ این محیط فیلترهای ذخیره‌شده را همراه چیدمان نگه می‌دارد."))}</td></tr>`
      : items.length === 0
        ? `<tr class="cp-filter-empty"><td colspan="2">${esc(t(locale, "No filters in this category", "فیلتری در این دسته نیست"))}</td></tr>`
        : "";
    return `<tbody data-filter-group="${scope}">
        <tr class="cp-filter-group"><th colspan="2">${esc(filterScopeLabel(scope, locale))}</th></tr>
        ${rows}${empty}
      </tbody>`;
  }).join("");
  return `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Filters", "فیلترها"))}</legend>
      ${header}
      <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "Show activities that match", "نمایش فعالیت‌هایی که مطابق‌اند با"))}">
        <span>${esc(t(locale, "Show activities that match", "نمایش فعالیت‌هایی که مطابق‌اند با"))}</span>
        <label><input type="radio" name="filterCombine" value="all"${state.combine !== "any" ? " checked" : ""}> ${esc(t(locale, "All selected filters", "همهٔ فیلترهای انتخاب‌شده"))}</label>
        <label><input type="radio" name="filterCombine" value="any"${state.combine === "any" ? " checked" : ""}> ${esc(t(locale, "Any selected filter", "هر یک از فیلترهای انتخاب‌شده"))}</label>
      </div>
      <input type="hidden" name="filterList" value="v26">
      <input type="hidden" name="filterRowId" value="${esc(currentId ?? "")}">
      <table class="cp-filter-list">
        <thead><tr>
          <th scope="col"><button type="button" data-filter-sort="name">${esc(t(locale, "Filter", "فیلتر"))}</button></th>
          <th scope="col"><button type="button" data-filter-sort="select">${esc(t(locale, "Select", "انتخاب"))}</button></th>
        </tr></thead>
        ${groups}
      </table>
      <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "When applying the selected filter(s)", "هنگام اعمال فیلترهای انتخاب‌شده"))}">
        <label><input type="radio" name="filterApplyMode" value="replace"${state.applyMode !== "highlight" ? " checked" : ""}> ${esc(t(locale, "Replace activities shown in current layout", "فعالیت‌های نمایش‌داده‌شده در چیدمان جاری جایگزین شوند"))}</label>
        <label><input type="radio" name="filterApplyMode" value="highlight"${state.applyMode === "highlight" ? " checked" : ""}> ${esc(t(locale, "Highlight activities in current layout which match criteria", "فعالیت‌های مطابق در چیدمان جاری برجسته شوند"))}</label>
      </div>
    </fieldset>`;
}

const FILTER_DATE_TOKENS = ["CD", "CS", "CF", "CD+7d", "CD-7d", "CD+1w", "CF+6w"] as const;

/** List values are stored in their database form; only booleans get a label. */
export function filterChoiceLabel(fieldId: ActivityFilterFieldId, value: string, locale: string): string {
  if (fieldId === "is_critical") {
    return value === "true" ? t(locale, "Yes", "بله") : t(locale, "No", "خیر");
  }
  return value;
}

/**
 * The Value cell for one criterion. Version 26 shows a picker for list
 * parameters (Activity Status, Activity Type) and a yes/no list for a flag,
 * so a typed label can no longer silently fail to match. A stored value that
 * is not in the current list stays selectable instead of being rewritten.
 */
export function filterValueControlMarkup(
  index: number,
  locale: string,
  fieldId: ActivityFilterFieldId,
  operator: ActivityFilterOperator,
  value: string,
): string {
  const type = activityFilterFieldType(fieldId);
  const blank = operator === "is-empty" || operator === "is-not-empty";
  const choices = activityFilterChoiceValues(fieldId);
  if (choices) {
    const unknown = value !== "" && !choices.includes(value);
    return `<select name="filter.value.${index}" data-filter-choice aria-label="${esc(t(locale, "Filter value", "مقدار فیلتر"))}"${blank ? " disabled" : ""}>
      <option value=""${value === "" ? " selected" : ""}>${esc(t(locale, "Select a value", "یک مقدار انتخاب کنید"))}</option>
      ${choices.map((choice) => `<option value="${esc(choice)}"${choice === value ? " selected" : ""}>${esc(filterChoiceLabel(fieldId, choice, locale))}</option>`).join("")}
      ${unknown ? `<option value="${esc(value)}" selected>${esc(value)}</option>` : ""}
    </select>`;
  }
  const dateList = type === "date" ? ` list="cp-filter-date-tokens"` : "";
  const inputMode = type === "number" ? ` inputmode="decimal"` : "";
  return `<input type="text" name="filter.value.${index}" value="${esc(value)}"${dateList}${inputMode} aria-label="${esc(t(locale, "Filter value", "مقدار فیلتر"))}" autocomplete="off" spellcheck="false"${blank ? " disabled" : ""}>`;
}

/** One editable criterion row; indices are renumbered after every mutation. */
export function filterCriterionRowMarkup(index: number, locale: string, criterion?: ActivityFilterCriterion): string {
  const fieldId = criterion?.fieldId ?? "activity_name";
  const type = activityFilterFieldType(fieldId);
  const operator = criterion?.operator ?? (activityFilterOperatorsFor(fieldId)[0] ?? "contains");
  const operators = activityFilterOperatorsFor(fieldId);
  const range = operator === "within-range";
  const dateList = type === "date" ? ` list="cp-filter-date-tokens"` : "";
  return `<div class="cp-filter-row" data-filter-row="${index}" data-filter-field-type="${type}">
      <span class="cp-filter-join" data-filter-join${index === 0 ? " hidden" : ""}>${esc(t(locale, "And", "و"))}</span>
      <select name="filter.field.${index}" aria-label="${esc(t(locale, "Filter field", "فیلد فیلتر"))}">
        ${ACTIVITY_FILTER_FIELDS.map((id) => `<option value="${id}"${id === fieldId ? " selected" : ""}>${esc(activityFilterFieldLabel(id, locale))}</option>`).join("")}
      </select>
      <select name="filter.operator.${index}" aria-label="${esc(t(locale, "Filter operator", "عملگر فیلتر"))}">
        ${operators.map((id) => `<option value="${id}"${id === operator ? " selected" : ""}>${esc(activityFilterOperatorLabel(id, locale))}</option>`).join("")}
      </select>
      ${filterValueControlMarkup(index, locale, fieldId, operator, criterion?.value ?? "")}
      <input type="text" name="filter.high.${index}" value="${esc(criterion?.highValue ?? "")}"${dateList} data-filter-high aria-label="${esc(t(locale, "High value", "مقدار بالا"))}" autocomplete="off" spellcheck="false"${range ? "" : " hidden disabled"}>
      <span class="cp-filter-row-actions">
        <button type="button" data-filter-row-move="up" title="${esc(t(locale, "Move up", "بالا بردن"))}" aria-label="${esc(t(locale, "Move criterion up", "جابه‌جایی معیار به بالا"))}">↑</button>
        <button type="button" data-filter-row-move="down" title="${esc(t(locale, "Move down", "پایین آوردن"))}" aria-label="${esc(t(locale, "Move criterion down", "جابه‌جایی معیار به پایین"))}">↓</button>
        <button type="button" data-filter-row-remove title="${esc(t(locale, "Remove criterion", "حذف معیار"))}" aria-label="${esc(t(locale, "Remove criterion", "حذف معیار"))}">×</button>
      </span>
    </div>`;
}

function filterBuilder(locale: string): string {
  const rows = [0, 1].map((index) => filterCriterionRowMarkup(index, locale)).join("");
  return `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Filter details", "جزئیات فیلتر"))}</legend>
      <p class="cp-dialog-note">${esc(t(locale, "New starts a global filter; Modify loads a saved filter for editing. Default filters cannot be modified. Date values accept an ISO date or the relative tokens CD (current date), CS (project start) and CF (project finish) with a ±n d/w/m/y offset. A filter only narrows or highlights rows on screen; it never changes schedule data.", "New یک فیلتر سراسری آغاز می‌کند و Modify یک فیلتر ذخیره‌شده را برای ویرایش بار می‌کند. فیلترهای پیش‌فرض قابل ویرایش نیستند. مقدار تاریخ می‌تواند تاریخ ISO یا نشانه‌های نسبی CD (تاریخ جاری)، CS (شروع پروژه) و CF (پایان پروژه) با جابه‌جایی ±n d/w/m/y باشد. فیلتر فقط ردیف‌های روی صفحه را محدود یا برجسته می‌کند و داده‌های زمان‌بندی را تغییر نمی‌دهد."))}</p>
      <input type="hidden" name="filterEditingId" value="">
      <div class="cp-dialog-grid">
        <label class="cp-dialog-row"><span>${esc(t(locale, "Filter name", "نام فیلتر"))}</span>
          <input type="text" name="filterName" maxlength="60" value="" autocomplete="off">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Category", "دسته"))}</span>
          <select name="filterScope">
            <option value="layout" selected>${esc(filterScopeLabel("layout", locale))}</option>
            <option value="global">${esc(filterScopeLabel("global", locale))}</option>
            <option value="user">${esc(filterScopeLabel("user", locale))}</option>
          </select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Match", "تطبیق"))}</span>
          <select name="filterMatch">
            <option value="all" selected>${esc(t(locale, "All criteria (AND)", "همهٔ معیارها (و)"))}</option>
            <option value="any">${esc(t(locale, "Any criterion (OR)", "هر یک از معیارها (یا)"))}</option>
          </select>
        </label>
      </div>
      <div class="cp-filter-criteria" role="group" aria-label="${esc(t(locale, "Where", "شرط"))}">
        <div class="cp-filter-head"><span>${esc(t(locale, "Where", "شرط"))}</span><span>${esc(t(locale, "Field", "فیلد"))}</span><span>${esc(t(locale, "Is", "است"))}</span><span>${esc(t(locale, "Value", "مقدار"))}</span><span>${esc(t(locale, "High value", "مقدار بالا"))}</span><span></span></div>
        <div class="cp-filter-rows" data-filter-rows>${rows}</div>
        <datalist id="cp-filter-date-tokens">${FILTER_DATE_TOKENS.map((token) => `<option value="${token}"></option>`).join("")}</datalist>
        <div class="cp-filter-optimize">
          <button type="button" data-filter-optimize>${esc(t(locale, "Optimize", "بهینه‌سازی"))}</button>
          <button type="button" data-filter-clear title="${esc(t(locale, "Clear the filter definition being edited", "تعریف فیلتر در حال ویرایش را پاک کن"))}" aria-label="${esc(t(locale, "Clear filter definition", "پاک‌کردن تعریف فیلتر"))}">${esc(t(locale, "Clear", "پاک‌کردن"))}</button>
          <span data-filter-optimize-status role="status" aria-live="polite"></span>
        </div>
        <button type="button" class="cp-filter-add" data-filter-row-add>${esc(t(locale, "Add criterion", "افزودن معیار"))}</button>
      </div>
      <p class="cp-filter-preview" data-filter-preview aria-live="polite">${esc(t(locale, "Preview: choose a parameter and a value to see how many activities match.", "پیش‌نمایش: پارامتر و مقدار را انتخاب کنید تا شمار فعالیت‌های مطابق دیده شود."))}</p>
    </fieldset>`;
}

function filterFooter(locale: string, filters: ActivityFilterState): string {
  const button = (en: string, fa: string, attrs: string): string => `<button ${attrs}>${esc(t(locale, en, fa))}</button>`;
  // Cut removes the filter from its category after placing it on the session
  // clipboard, so it is available only where Delete is: saved global, layout
  // and user filters. A default filter stays read-only.
  const targetId = filters.selectedIds?.[0] ?? filters.activeId ?? null;
  const target = findActivityFilter(filters, targetId);
  const canCut = Boolean(target && canDeleteActivityFilter(target));
  const canManage = Boolean(target && !target.builtin);
  const readOnlyTitle = t(locale, "Default filters are read-only; select a saved filter first", "فیلترهای پیش‌فرض فقط‌خواندنی‌اند؛ ابتدا یک فیلتر ذخیره‌شده انتخاب کنید");
  const cutTitle = canCut
    ? t(locale, "Cut the selected filter", "فیلتر انتخاب‌شده را برش بده")
    : readOnlyTitle;
  const manageAttrs = canManage ? "" : ` disabled title="${esc(readOnlyTitle)}"`;
  return `<div class="cp-dialog-buttons cp-filter-buttons">
    ${button("Apply", "اعمال", 'type="submit" data-dialog-apply name="filterAction" value="apply"')}
    ${button("New", "جدید", 'type="button" data-filter-new')}
    ${button("Delete", "حذف", `type="submit" data-dialog-apply name="filterAction" value="delete"${manageAttrs}`)}
    ${button("Cut", "برش", `type="submit" data-dialog-apply data-filter-cut name="filterAction" value="cut"${canCut ? "" : ` disabled title="${esc(cutTitle)}"`}`)}
    ${button("Copy", "کپی", 'type="submit" data-dialog-apply name="filterAction" value="copy"')}
    ${button("Duplicate", "تکثیر", 'type="submit" data-dialog-apply name="filterAction" value="duplicate"')}
    ${button("Paste", "جای‌گذاری", 'type="submit" data-dialog-apply name="filterAction" value="paste"')}
    ${button("Modify", "ویرایش", `type="button" data-filter-modify${manageAttrs}`)}
    ${button("Make Global", "سراسری کن", 'type="submit" data-dialog-apply name="filterAction" value="make-global"')}
    ${button("Copy as Layout", "کپی به چیدمان", 'type="submit" data-dialog-apply name="filterAction" value="copy-as-layout"')}
    <span class="cp-dialog-buttons-spacer" aria-hidden="true"></span>
    ${button("OK", "تأیید", 'type="submit" class="cp-dialog-primary" data-dialog-ok')}
    ${button("Cancel", "لغو", 'type="button" data-dialog-cancel')}
    ${button("Default", "پیش‌فرض", 'type="button" data-dialog-default')}
    ${button("Help", "راهنما", 'type="button" data-dialog-help')}
  </div>`;
}

function filterEditor(optionsInput: DialogOptions): string {
  const { locale, presentation } = optionsInput;
  return `${filterList(presentation.filters, locale)}${filterBuilder(locale)}`;
}

/** Enables or disables the Select column when All Activities is checked. */
export function setFilterListEnabled(dialog: HTMLElement, enabled: boolean): void {
  for (const input of dialog.querySelectorAll<HTMLInputElement>('input[name="filterSelected"]')) {
    input.disabled = !enabled;
  }
}

/**
 * Clears the filter builder. Version 26's New button creates a global filter,
 * so the scope defaults to the requested category and the name starts empty.
 */
export function resetFilterEditor(dialog: HTMLElement, scope: ActivityFilterScope = "layout"): void {
  const name = dialog.querySelector<HTMLInputElement>('input[name="filterName"]');
  if (name) name.value = "";
  const match = dialog.querySelector<HTMLSelectElement>('select[name="filterMatch"]');
  if (match) match.value = "all";
  const scopeSelect = dialog.querySelector<HTMLSelectElement>('select[name="filterScope"]');
  if (scopeSelect) scopeSelect.value = scope === "default" ? "layout" : scope;
  const editing = dialog.querySelector<HTMLInputElement>('input[name="filterEditingId"]');
  if (editing) editing.value = "";
  setFilterCriterionRows(dialog, [{ fieldId: "activity_name", operator: "contains", value: "" }]);
  dialog.querySelector('input[name="filterDelete"]')?.closest("label")?.remove();
}

/** Loads a saved filter into the builder for the Modify action. */
export function loadFilterEditor(dialog: HTMLElement, filter: ActivityFilterDefinition): void {
  resetFilterEditor(dialog, filter.scope ?? "layout");
  const name = dialog.querySelector<HTMLInputElement>('input[name="filterName"]');
  if (name) name.value = filter.name;
  const match = dialog.querySelector<HTMLSelectElement>('select[name="filterMatch"]');
  if (match) match.value = filter.match;
  const editing = dialog.querySelector<HTMLInputElement>('input[name="filterEditingId"]');
  if (editing) editing.value = filter.builtin ? "" : filter.id;
  const scopeSelect = dialog.querySelector<HTMLSelectElement>('select[name="filterScope"]');
  if (scopeSelect) scopeSelect.value = filter.scope === "global" || filter.scope === "user" ? filter.scope : "layout";
  setFilterCriterionRows(dialog, filter.criteria.length > 0 ? filter.criteria : [{ fieldId: "activity_name", operator: "contains", value: "" }]);
}

/** Reads the builder rows in display order, including the High value column. */
export function filterCriterionRows(dialog: HTMLElement): ActivityFilterCriterion[] {
  const rows = dialog.querySelectorAll<HTMLElement>("[data-filter-rows] .cp-filter-row");
  return Array.from(rows).map((row) => {
    const read = (prefix: string): string => row.querySelector<HTMLInputElement | HTMLSelectElement>(`[name^="${prefix}"]`)?.value ?? "";
    const criterion: ActivityFilterCriterion = {
      fieldId: read("filter.field.") as ActivityFilterCriterion["fieldId"],
      operator: read("filter.operator.") as ActivityFilterCriterion["operator"],
      value: read("filter.value."),
    };
    if (criterion.operator === "within-range") criterion.highValue = read("filter.high.");
    return criterion;
  });
}

/** Rebuilds the builder rows; names are renumbered from zero after the write. */
export function setFilterCriterionRows(dialog: HTMLElement, criteria: readonly ActivityFilterCriterion[]): void {
  const container = dialog.querySelector<HTMLElement>("[data-filter-rows]");
  if (!container) return;
  const locale = dialog.dataset.locale ?? "en";
  const rows = criteria.length > 0 ? criteria : [{ fieldId: "activity_name" as const, operator: "contains" as const, value: "" }];
  container.innerHTML = rows.map((criterion, index) => filterCriterionRowMarkup(index, locale, criterion)).join("");
  renumberFilterRows(dialog);
}

/** Renumbers row names and join labels after an insert, delete or move. */
export function renumberFilterRows(dialog: HTMLElement): void {
  const container = dialog.querySelector<HTMLElement>("[data-filter-rows]");
  if (!container) return;
  const locale = dialog.dataset.locale ?? "en";
  Array.from(container.querySelectorAll<HTMLElement>(".cp-filter-row")).forEach((row, index) => {
    row.dataset.filterRow = String(index);
    row.querySelector<HTMLSelectElement>('select[name^="filter.field."]')?.setAttribute("name", `filter.field.${index}`);
    row.querySelector<HTMLSelectElement>('select[name^="filter.operator."]')?.setAttribute("name", `filter.operator.${index}`);
    row.querySelector<HTMLInputElement | HTMLSelectElement>('[name^="filter.value."]')?.setAttribute("name", `filter.value.${index}`);
    row.querySelector<HTMLInputElement>('input[name^="filter.high."]')?.setAttribute("name", `filter.high.${index}`);
    const join = row.querySelector<HTMLElement>("[data-filter-join]");
    if (join) {
      const any = dialog.querySelector<HTMLSelectElement>('select[name="filterMatch"]')?.value === "any";
      join.hidden = index === 0;
      join.textContent = any
        ? translateWorkspaceUiText(locale, "Or", "یا")
        : translateWorkspaceUiText(locale, "And", "و");
    }
  });
}

/** Appends one criterion row and returns it. */
export function addFilterCriterion(dialog: HTMLElement): HTMLElement | null {
  const container = dialog.querySelector<HTMLElement>("[data-filter-rows]");
  if (!container) return null;
  const count = container.querySelectorAll(".cp-filter-row").length;
  if (count >= 8) return null;
  const locale = dialog.dataset.locale ?? "en";
  container.insertAdjacentHTML("beforeend", filterCriterionRowMarkup(count, locale));
  renumberFilterRows(dialog);
  return container.querySelector<HTMLElement>(`.cp-filter-row[data-filter-row="${count}"]`);
}

/** Removes a criterion row; the last row is kept so the editor stays usable. */
export function removeFilterCriterion(row: HTMLElement): boolean {
  const container = row.closest<HTMLElement>("[data-filter-rows]");
  if (!container || container.querySelectorAll(".cp-filter-row").length <= 1) return false;
  row.remove();
  const dialog = container.closest<HTMLElement>("dialog");
  if (dialog) renumberFilterRows(dialog);
  return true;
}

/** Moves a criterion row one place and returns true when it moved. */
export function moveFilterCriterion(row: HTMLElement, direction: "up" | "down"): boolean {
  const sibling = direction === "up" ? row.previousElementSibling : row.nextElementSibling;
  if (!sibling || !sibling.classList.contains("cp-filter-row")) return false;
  if (direction === "up") row.parentElement?.insertBefore(row, sibling);
  else row.parentElement?.insertBefore(sibling, row);
  const dialog = row.closest<HTMLElement>("dialog");
  if (dialog) renumberFilterRows(dialog);
  return true;
}

/** Keeps the value and High value boxes in step with the chosen operator. */
export function syncFilterOperator(select: HTMLSelectElement): void {
  const row = select.closest<HTMLElement>(".cp-filter-row");
  const control = row?.querySelector<HTMLInputElement | HTMLSelectElement>('[name^="filter.value."]');
  if (!control) return;
  const blank = select.value === "is-empty" || select.value === "is-not-empty";
  control.disabled = blank;
  if (blank) control.value = "";
  const high = row?.querySelector<HTMLInputElement>("[data-filter-high]");
  if (high) {
    const range = select.value === "within-range";
    high.hidden = !range;
    high.disabled = !range;
    if (!range) high.value = "";
  }
}

/** Swaps the operator list when the parameter type changes. */
export function syncFilterField(select: HTMLSelectElement): void {
  const row = select.closest<HTMLElement>(".cp-filter-row");
  if (!row) return;
  const fieldId = select.value as ActivityFilterCriterion["fieldId"];
  const type = activityFilterFieldType(fieldId);
  row.dataset.filterFieldType = type;
  const locale = (row.closest<HTMLElement>("dialog")?.dataset.locale) ?? "en";
  const operator = row.querySelector<HTMLSelectElement>('select[name^="filter.operator."]');
  if (!operator) return;
  const current = operator.value;
  const allowed = activityFilterOperatorsFor(fieldId);
  operator.innerHTML = allowed
    .map((id) => `<option value="${id}">${esc(activityFilterOperatorLabel(id, locale))}</option>`)
    .join("");
  operator.value = allowed.includes(current as ActivityFilterOperator) ? current : allowed[0];
  // A list parameter needs a picker and a date/number parameter needs a text
  // box, so the Value cell itself is replaced when the parameter type changes.
  const value = row.querySelector<HTMLInputElement | HTMLSelectElement>('[name^="filter.value."]');
  if (value) {
    const index = Number(row.dataset.filterRow ?? "0") || 0;
    value.outerHTML = filterValueControlMarkup(index, locale, fieldId, operator.value as ActivityFilterOperator, "");
  }
  const high = row.querySelector<HTMLInputElement>("[data-filter-high]");
  if (high) {
    high.value = "";
    if (type === "date") high.setAttribute("list", "cp-filter-date-tokens");
    else high.removeAttribute("list");
  }
  syncFilterOperator(operator);
}

/** Renders the editor's validation/preview line. */
export function formatFilterPreview(preview: ActivityFilterPreview, locale: string): string {
  if (!preview.valid) {
    const messages: Record<string, { en: string; fa: string }> = {
      FILTER_VALUE_REQUIRED: { en: "Enter a value for every criterion.", fa: "برای هر معیار مقداری وارد کنید." },
      FILTER_RANGE_INCOMPLETE: { en: "A range needs both a value and a high value.", fa: "بازه به مقدار و مقدار بالا نیاز دارد." },
      FILTER_VALUE_INVALID_DATE: { en: "Use an ISO date or a relative token such as CD+7d.", fa: "از تاریخ ISO یا نشانهٔ نسبی مانند CD+7d استفاده کنید." },
      FILTER_RANGE_INVALID: { en: "The high value must not be before the value.", fa: "مقدار بالا نباید پیش از مقدار باشد." },
    };
    const message = messages[preview.code] ?? messages.FILTER_VALUE_REQUIRED;
    return translateWorkspaceUiText(locale, message.en, message.fa);
  }
  return translateWorkspaceUiText(
    locale,
    `${preview.matched} of ${preview.total} activities match.`,
    `${preview.matched} از ${preview.total} فعالیت مطابق است.`,
  );
}

/** Sorts one Filter list category in place; used by the column headers. */
export function sortFilterList(dialog: HTMLElement, column: "name" | "select", descending: boolean): void {
  for (const body of dialog.querySelectorAll<HTMLTableSectionElement>("tbody[data-filter-group]")) {
    const rows = Array.from(body.querySelectorAll<HTMLTableRowElement>("tr[data-filter-id]"));
    rows.sort((a, b) => {
      const left = column === "select"
        ? (a.querySelector<HTMLInputElement>('input[name="filterSelected"]')?.checked ? 0 : 1)
        : a.dataset.filterName ?? "";
      const right = column === "select"
        ? (b.querySelector<HTMLInputElement>('input[name="filterSelected"]')?.checked ? 0 : 1)
        : b.dataset.filterName ?? "";
      const order = typeof left === "number" && typeof right === "number"
        ? left - right
        : String(left).localeCompare(String(right), undefined, { sensitivity: "base" });
      return descending ? -order : order;
    });
    const empty = body.querySelector("tr.cp-filter-empty");
    for (const row of rows) body.insertBefore(row, empty);
  }
}

/**
 * Gantt chart options shared by every bar style: labels, legend, sight lines,
 * the Data Date line and the progress-point line. Version 26 keeps these on the
 * Bars dialog's Bar Settings / Bar Labels tabs and in the Sight Lines and Data
 * Date options; here they group into one fieldset so each control is reachable.
 */
const TIME_UNIT_LABELS: Record<TimeUnit, Label> = {
  hour: ["Hour", "ساعت"],
  day: ["Day", "روز"],
  week: ["Week", "هفته"],
  month: ["Month", "ماه"],
  year: ["Year", "سال"],
};
const DATE_ORDER_LABELS: Record<DateOrder, Label> = {
  "year-first": ["Year, Month, Day", "سال، ماه، روز"],
  "day-first": ["Day, Month, Year", "روز، ماه، سال"],
  "month-first": ["Month, Day, Year", "ماه، روز، سال"],
};
const TIME_DISPLAY_LABELS: Record<TimeDisplay, Label> = {
  none: ["Do not show time", "زمان نمایش داده نشود"],
  "am-pm": ["12 hour", "۱۲ ساعته"],
  "24h": ["24 hour", "۲۴ ساعته"],
};
const UNITS_TIME_LABELS: Record<UnitsTimeDisplay, Label> = {
  percent: ["Show as a percentage", "نمایش به‌صورت درصد"],
  "units-duration": ["Show as units/duration", "نمایش واحد/مدت"],
};
const CODE_DISPLAY_LABELS: Record<CodeDisplay, Label> = {
  value: ["Code Value", "مقدار کد"],
  description: ["Code Description", "توضیح کد"],
};
const SEPARATOR_LABELS: Record<string, Label> = {
  "-": ["Dash (-)", "خط تیره (-)"],
  "/": ["Slash (/)", "اسلش (/)"],
  ".": ["Dot (.)", "نقطه (.)"],
  ",": ["Comma (,)", "ویرگول (,)"],
  " ": ["Space", "فاصله"],
};

/** Dates tab Sample value: one day with a time of day. */
const PREFERENCE_SAMPLE_DATETIME = "2026-03-05T14:07:00";
/** Currency tab Sample value. */
const PREFERENCE_SAMPLE_COST = 1234567.89;
/** Help p.110 invites the user to type an example; these are the starting values. */
const PREFERENCE_EXAMPLES = { units: 8, durations: 10, rate: 8 } as const;
type PreferenceExampleKey = keyof typeof PREFERENCE_EXAMPLES;

type PreferenceSamples = {
  units: string;
  durations: string;
  unitsTime: string | null;
  date: string;
  currency: string;
};

/**
 * Example and Sample text for the preferences form. Every string is produced by
 * the same formatter the table uses, so the dialog can never preview something
 * the grid will not print. A null units/time sample means the percentage form
 * has no declared full-time base to be measured against.
 */
function preferenceSamples(
  formats: DisplayFormats,
  factors: TimeFactorSet | null,
  mode: WorkspaceCalendarMode,
  examples: Record<PreferenceExampleKey, number>,
): PreferenceSamples {
  return {
    units: formatTimeQuantity(examples.units, formats.units.unit, formats.units, factors, formats.timeAbbreviations) ?? String(examples.units),
    durations: formatTimeQuantity(examples.durations, formats.durations.unit, formats.durations, factors, formats.timeAbbreviations) ?? String(examples.durations),
    unitsTime: formatUnitsTime(
      examples.rate,
      formats.durations.unit,
      factors?.hoursPer[formats.durations.unit] ?? null,
      formats,
    ),
    date: formatDisplayDateTime(PREFERENCE_SAMPLE_DATETIME, mode, formats),
    currency: formatCostValue(PREFERENCE_SAMPLE_COST, formats) ?? PREFERENCE_SAMPLE_COST.toFixed(2),
  };
}

/** Reads the Time Units / Dates / Currency controls exactly as submitted. */
function formatsFromFormData(data: FormData, fallback: DisplayFormats): DisplayFormats {
  const flag = (name: string): boolean => data.get(name) === "on";
  const block = (prefix: string): Record<string, unknown> => ({
    unit: data.get(`${prefix}.unit`),
    subUnit: flag(`${prefix}.subUnit`),
    decimals: Number(data.get(`${prefix}.decimals`)),
    showLabel: flag(`${prefix}.showLabel`),
  });
  return normalizeFormats({
    units: block("formats.units"),
    durations: block("formats.durations"),
    unitsTime: data.get("formats.unitsTime"),
    codeDisplay: data.get("formats.codeDisplay"),
    dateOrder: data.get("formats.dateOrder"),
    timeDisplay: data.get("formats.timeDisplay"),
    monthName: flag("formats.monthName"),
    fourDigitYear: flag("formats.fourDigitYear"),
    leadingZeroes: flag("formats.leadingZeroes"),
    separator: data.get("formats.separator"),
    showMinutes: flag("formats.showMinutes"),
    currency: data.get("formats.currency"),
    showCurrencySymbol: flag("formats.showCurrencySymbol"),
    showCurrencyDecimals: flag("formats.showCurrencyDecimals"),
  }, fallback);
}

function exampleFromFormData(data: FormData): Record<PreferenceExampleKey, number> {
  const read = (key: PreferenceExampleKey): number => {
    const value = Number(data.get(`formats.${key}.example`));
    return Number.isFinite(value) ? value : PREFERENCE_EXAMPLES[key];
  };
  return { units: read("units"), durations: read("durations"), rate: read("rate") };
}

/** One "Unit of Time / Sub-unit / Decimals / Show … Label / Example" block. */
function timeFormatBlock(
  locale: string,
  prefix: "formats.units" | "formats.durations",
  format: TimeUnitFormat,
  legend: string,
  labelOption: Label,
  sample: string,
): string {
  const exampleKey: PreferenceExampleKey = prefix === "formats.units" ? "units" : "durations";
  return `<div class="cp-dialog-subgroup">
      <h4>${esc(legend)}</h4>
      <div class="cp-dialog-grid">
        <label class="cp-dialog-row"><span>${esc(t(locale, "Unit of Time", "واحد زمان"))}</span>
          <select name="${prefix}.unit">${TIME_UNITS.map((unit) => `<option value="${unit}"${format.unit === unit ? " selected" : ""}>${esc(t(locale, ...TIME_UNIT_LABELS[unit]))}</option>`).join("")}</select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Decimals", "ارقام اعشاری"))}</span>
          <select name="${prefix}.decimals">${[0, 1, 2, 3, 4].map((digits) => `<option value="${digits}"${format.decimals === digits ? " selected" : ""}>${digits}</option>`).join("")}</select>
        </label>
        <label class="cp-dialog-check"><input type="checkbox" name="${prefix}.subUnit"${format.subUnit ? " checked" : ""}> ${esc(t(locale, "Sub-unit", "زیرواحد"))}</label>
        <label class="cp-dialog-check"><input type="checkbox" name="${prefix}.showLabel"${format.showLabel ? " checked" : ""}> ${esc(t(locale, labelOption[0], labelOption[1]))}</label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Example", "نمونه"))}</span>
          <input type="number" name="${prefix}.example" step="0.1" value="${PREFERENCE_EXAMPLES[exampleKey]}" data-preference-example="${exampleKey}" aria-label="${esc(t(locale, "Example value to format", "مقدار نمونه برای قالب‌بندی"))}">
        </label>
        <p class="cp-dialog-row"><span>${esc(t(locale, "Formatted", "قالب‌یافته"))}</span><output dir="ltr" data-preference-sample="${exampleKey}">${esc(sample)}</output></p>
      </div>
    </div>`;
}

/**
 * The Resource Analysis interval words, translated in the order the vocabulary lists them
 * (finest to coarsest). Help states the rule with its own example at printed page 54 of 68: an
 * interval of Week admits weekly and coarser buckets, so the list keeps Help's granularity names
 * rather than inventing a second vocabulary beside `future-buckets.ts`.
 */
const RESOURCE_ANALYSIS_INTERVAL_LABELS: Record<string, readonly [string, string]> = {
  hour: ["Hour", "ساعت"],
  day: ["Day", "روز"],
  week: ["Week", "هفته"],
  month: ["Month", "ماه"],
  quarter: ["Quarter", "فصل"],
  financial_period: ["Financial Period", "دورهٔ مالی"],
  year: ["Year", "سال"],
};

/**
 * The Email tab (ADM-004o, row 113). Help's procedure (user-guide pages.txt:2223-2249) and the
 * tab's own reference page (engineering:30933-30955) give three groups in this order - E-mail
 * Protocol, Mail Server Login, Mail Configuration - and six fields this panel carries under their
 * reference names: "Email Protocol", "Mail Login Name/Profile Name", "Outgoing Mail Server ( SMTP)",
 * "Security", "SMTP Port", "User Name", "User Email Address".
 *
 * Two of Help's steps are deliberately not here. Steps 4 and 8 both say "click the Password button
 * to provide the appropriate password" (engineering:30941, :30951-30952): a desktop module can hand
 * that credential to the machine's mail profile, and a browser tab has nowhere to put it that a
 * person sharing the computer could not read back. CUBI also ships no mail transport at all
 * (`record_consent_email_request`, src/construction_pm/administration_persistence.py:3406, says row
 * 113 is the blocker), so a stored password would be a secret with no consumer. The buttons are
 * absent rather than rendered-and-empty, the note says so on the surface, and
 * `workspace-user-preferences.ts` refuses any credential-shaped key on the way in.
 *
 * "This field is mandatory" (engineering:30948) is honoured as a condition rather than a blanket
 * rule: the port is mandatory once a server is named, and the server fields are cleared and disabled
 * under a protocol that names none, which is the one difference between the two protocol values a
 * browser can honestly offer.
 */
function userPreferencesMailBlock(locale: string, preferences: UserPreferences): string {
  const mail = preferences.mail;
  const protocols: Record<MailProtocol, readonly [string, string]> = {
    none: ["None — this workspace sends no mail", "هیچ — این محیط کاری نامه‌ای نمی‌فرستد"],
    smtp: ["SMTP — outgoing mail server", "SMTP — سرور رایانامهٔ خروجی"],
  };
  const securities: Record<MailSecurity, readonly [string, string]> = {
    none: ["None", "هیچ"],
    ssl: ["SSL", "SSL"],
    tls: ["TLS", "TLS"],
  };
  const serverless = mail.protocol === "none";
  const row = (label: readonly [string, string], inner: string, hint?: string) =>
    `<label class="cp-dialog-row"><span>${esc(t(locale, label[0], label[1]))}</span>${inner}${
      hint ? `<small class="cp-dialog-hint">${esc(t(locale, hint, hint))}</small>` : ""
    }</label>`;
  return `<fieldset class="cp-dialog-group" data-preference-tab="email">
    <legend>${esc(t(locale, "Email", "رایانامه"))}</legend>
    <div class="cp-dialog-subgroup" data-user-pref-group="protocol">
      <h4>${esc(t(locale, "E-mail Protocol", "قرارداد رایانامه"))}</h4>
      ${row(["Email Protocol", "قرارداد رایانامه"], `<select name="userPrefs.mail.protocol" data-user-pref-field="mail.protocol">${
        MAIL_PROTOCOLS.map((value) => `<option value="${value}"${mail.protocol === value ? " selected" : ""}>${esc(t(locale, ...protocols[value]))}</option>`).join("")
      }</select>`)}
    </div>
    <div class="cp-dialog-subgroup" data-user-pref-group="login">
      <h4>${esc(t(locale, "Mail Server Login", "ورود به سرور رایانامه"))}</h4>
      ${row(["Mail Login Name/Profile Name", "نام کاربری/نام نمایه"], `<input type="text" name="userPrefs.mail.profileName" maxlength="200" autocomplete="off" spellcheck="false" value="${esc(mail.profileName)}" data-user-pref-field="mail.profileName">`)}
      <p class="cp-dialog-note" data-user-pref-note="no-password">${esc(t(
        locale,
        "No Password button is offered here. CUBI stores no mail password anywhere in this product: the reference asks for one because a desktop module can pass it to the machine’s mail profile, and this deployment ships no mail transport to receive it. Your account credential keeps its own home on the Password tab.",
        "دکمهٔ Password اینجا ارائه نمی‌شود. کابی هیچ رمز رایانامه‌ای را در هیچ جای این محصول ذخیره نمی‌کند؛ مرجع رمز می‌خواهد چون برنامهٔ رومیزی می‌تواند آن را به نمایهٔ رایانامهٔ سیستم‌عامل بدهد، ولی این استقرار هیچ رسانندهٔ نامه‌ای ندارد. گواهینامهٔ حساب شما جای خود، تب Password، را دارد.",
      ))}</p>
    </div>
    <div class="cp-dialog-subgroup" data-user-pref-group="config">
      <h4>${esc(t(locale, "Mail Configuration", "پیکربندی رایانامه"))}</h4>
      ${row(["Outgoing Mail Server (SMTP)", "سرور رایانامهٔ خروجی (SMTP)"], `<input type="text" name="userPrefs.mail.host" maxlength="253" autocomplete="off" spellcheck="false" dir="ltr" placeholder="mail.example.com" value="${esc(mail.host)}" data-user-pref-field="mail.host"${serverless ? " disabled" : ""}>`)}
      ${row(["Security", "امنیت"], `<select name="userPrefs.mail.security" data-user-pref-field="mail.security">${
        MAIL_SECURITY_PROTOCOLS.map((value) => `<option value="${value}"${mail.security === value ? " selected" : ""}>${esc(t(locale, ...securities[value]))}</option>`).join("")
      }</select>`, t(locale, "SSL, TLS, or no security protocol.", "SSL، TLS، یا بدون پروتکل امنیت."))}
      ${row(["SMTP Port", "شانهٔ SMTP"], `<input type="number" name="userPrefs.mail.port" min="1" max="65535" step="1" inputmode="numeric" dir="ltr" placeholder="${MAIL_SECURITY_PORTS[mail.security]}" value="${mail.port ?? ""}" data-user-pref-field="mail.port"${serverless ? " disabled" : ""}>`, t(locale, "Mandatory once a server is named.", "پس از نام‌بردن سرور، اجباری است."))}
      ${row(["User Name", "نام کاربری"], `<input type="text" name="userPrefs.mail.userName" maxlength="200" autocomplete="off" spellcheck="false" dir="ltr" value="${esc(mail.userName)}" data-user-pref-field="mail.userName"${serverless ? " disabled" : ""}>`)}
      ${row(["User Email Address", "نشانی رایانامهٔ کاربر"], `<input type="email" name="userPrefs.mail.returnAddress" maxlength="320" autocomplete="off" spellcheck="false" dir="ltr" placeholder="returns@example.com" value="${esc(mail.returnAddress)}" data-user-pref-field="mail.returnAddress">`, t(locale, "Where replies are sent; leave blank to return to the sender.", "مقصد پاسخ‌ها؛ خالی بگذارید تا به فرستنده بازگردد."))}
    </div>
    <div class="cp-dialog-readout" data-user-pref-readout-group>
      <p class="cp-dialog-row"><span>${esc(t(locale, "Outgoing server", "سرور خروجی"))}</span><output dir="ltr" data-user-pref-readout="server">—</output></p>
      <p class="cp-dialog-row"><span>${esc(t(locale, "Replies return to", "پاسخ‌ها می‌روند به"))}</span><output dir="ltr" data-user-pref-readout="returns">—</output></p>
    </div>
    <p class="cp-dialog-note" data-user-pref-notice role="status"></p>
  </fieldset>`;
}

/**
 * The Assistance tab (ADM-004o, row 114). Help's procedure is two boxes and nothing else
 * (user-guide:2254-2260: "To use the New Resource wizard, mark the Use New Resource Wizard checkbox.
 * To use the New Activity wizard, mark the Use New Activity Wizard checkbox"), and its reference page
 * (engineering:29201-29214) says what the two boxes do: "The Assistance tab enables you to specify
 * whether you want to use wizards, rather than standard dialog boxes."
 *
 * The same reference page lists two further groups — Responsible Manager, which decides what happens
 * to assigned managers when data is moved, copied or cut, and Out of Sequence's "Warn about
 * out-of-sequence activities". Neither box is offered here, because neither would change anything in
 * this build until its own row is claimed: they belong to the move/copy and out-of-sequence
 * procedures, not to row 114. A control that cannot act is exactly what this dialog has avoided
 * everywhere else, so the group is named Wizards only.
 */
function userPreferencesAssistanceBlock(locale: string, preferences: UserPreferences): string {
  const assist = preferences.assistance;
  return `<fieldset class="cp-dialog-group" data-preference-tab="assistance">
    <legend>${esc(t(locale, "Assistance", "راهنمایی"))}</legend>
    <div class="cp-dialog-subgroup" data-user-pref-group="wizards">
      <h4>${esc(t(locale, "Wizards", "ویزارد ها"))}</h4>
      <label class="cp-dialog-check"><input type="checkbox" name="userPrefs.assistance.useNewResourceWizard"${assist.useNewResourceWizard ? " checked" : ""} data-user-pref-field="assistance.useNewResourceWizard"> ${esc(t(locale, "Use New Resource Wizard", "استفاده از ویزارد منبع جدید"))}</label>
      <label class="cp-dialog-check"><input type="checkbox" name="userPrefs.assistance.useNewActivityWizard"${assist.useNewActivityWizard ? " checked" : ""} data-user-pref-field="assistance.useNewActivityWizard"> ${esc(t(locale, "Use New Activity Wizard", "استفاده از ویزارد فعالیت جدید"))}</label>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "Marked, the box changes how a row is added: New Resource and New Activity open the guided form with Prev, Next, Finish and Cancel instead of the plain one, and the row is created by the same command and lands in the same register. Unmarked, adding a row is the plain form, as it is today. Neither box changes what a created row holds.",
        "با علامت زدن، جعبه نحوهٔ افزودن ردیف را تغییر می‌دهد: «منبع جدید» و «فعالیت جدید» به‌جای فرم ساده، فرم گام‌به‌گام با Prev و Next و Finish و Cancel را می‌گشایند و ردیف با همان فرمان ساخته و در همان فهرست ثبت می‌شود. بدون علامت، افزودن ردیف همان فرم سادهٔ امروز است. هیچ‌یک از دو جعبه محتوای ردیف ساخته‌شده را عوض نمی‌کند.",
      ))}</p>
    </div>
    <p class="cp-dialog-note">${esc(t(
      locale,
      "The reference page also lists Responsible Manager and Out of Sequence groups on this tab. They are not offered: each belongs to the move/copy-paste and out-of-sequence procedures, and a box that changes nothing would be a claim, not a preference.",
      "صفحهٔ مرجع در این تب گروه‌های Responsible Manager و Out of Sequence را هم می‌شمارد. آن‌ها ارائه نمی‌شوند: هر یک به رویهٔ جابه‌جایی/کپی-چسباندن و به رویهٔ فعالیت‌های خارج از توالی تعلق دارد، و جعبه‌ای که چیزی را تغییر ندهد ادعاست، نه ترجیح.",
    ))}</p>
  </fieldset>`;
}

/**
 * The Startup Window section of the Application tab (ADM-004o, row 116). Engineering:28665-28682
 * gives the section its three controls: "Application Startup Window: The name of the window
 * displayed each time you open the module. You can select a new window.", "Show the Issue Navigator
 * dialog at startup" and "Show the Welcome dialog at startup". The window list is read from
 * WORKSPACE_NAVIGATION rather than typed a second time, so a window this build does not have cannot
 * be chosen, and the first option keeps the behaviour every session has today: the window this
 * browser last used.
 */
function userPreferencesStartupBlock(locale: string, preferences: UserPreferences): string {
  const app = preferences.application;
  const windows = startupWindowOptions();
  return `<div class="cp-dialog-subgroup" data-user-pref-group="startup">
      <h4>${esc(t(locale, "Startup Window", "پنجرهٔ شروع"))}</h4>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Application Startup Window", "پنجرهٔ شروع برنامه"))}</span>
        <select name="userPrefs.application.startupWindow" data-user-pref-field="application.startupWindow">
          <option value="${STARTUP_WINDOW_REMEMBER}"${app.startupWindow === null ? " selected" : ""}>${esc(t(locale, "Last window I used", "آخرین پنجره‌ای که استفاده کردم"))}</option>
          ${windows.map((key) => {
            const label = startupWindowLabel(key);
            return `<option value="${key}"${app.startupWindow === key ? " selected" : ""}>${esc(t(locale, label.en, label.fa))}</option>`;
          }).join("")}
        </select>
      </label>
      <label class="cp-dialog-check"><input type="checkbox" name="userPrefs.application.showIssueNavigatorAtStartup"${app.showIssueNavigatorAtStartup ? " checked" : ""} data-user-pref-field="application.showIssueNavigatorAtStartup"> ${esc(t(locale, "Show the Issue Navigator Dialog at Startup", "نمایش پنجرهٔ مسئله‌یاب در شروع"))}</label>
      <label class="cp-dialog-check"><input type="checkbox" name="userPrefs.application.showWelcomeAtStartup"${app.showWelcomeAtStartup ? " checked" : ""} data-user-pref-field="application.showWelcomeAtStartup"> ${esc(t(locale, "Show the Welcome Dialog at Startup", "نمایش پنجرهٔ خوشآمد در شروع"))}</label>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "The choice is applied by the next boot of this account, and a link that names a module outright still opens that module: a bookmark is asked for in this tab, the preference in every tab. Turning either dialog box on opens it after the window is drawn, so the project is on screen behind it.",
        "این انتخاب در شروع بعدی همین حساب اعمال می‌شود، و پیوندی که مستقیم نام پنجره را دارد همان پنجره را می‌گشاید: نشانی برای همین تب است و ترجیح برای همهٔ تب‌ها. با روشن‌کردن هر یک از دو پنجره، پس از رسم شدن پنجرهٔ کاری باز می‌شود، پس پروژه پشت آن روی صفحه است.",
      ))}</p>
    </div>`;
}

/**
 * One line per reason the dialog refused to store (ADM-004o). The codes are the ones
 * `parseUserPreferencesForm` reports; the panel shows them where the field that caused them is, and
 * `SECRET_FIELD_REFUSED` is phrased so a person who has just been told "no" can see why.
 */
export function userPreferenceNoticeText(locale: string, codes: readonly string[]): string {
  const labels: Record<string, readonly [string, string]> = {
    MAIL_PROTOCOL_INVALID: ["The mail protocol is not one this build offers.", "قرارداد رایانامه از آنِ این نسخه نیست."],
    MAIL_SECURITY_INVALID: ["The security protocol is not one this build offers.", "پروتکل امنیت از آنِ این نسخه نیست."],
    MAIL_HOST_REQUIRED: ["An SMTP profile needs an outgoing mail server.", "نمایهٔ SMTP به سرور رایانامهٔ خروجی نیاز دارد."],
    MAIL_HOST_INVALID: ["The outgoing mail server is not a host name or address.", "سرور رایانامهٔ خروجی نام میزبان یا نشانی نیست."],
    MAIL_PORT_REQUIRED: ["The SMTP Port field is mandatory once a server is named.", "پس از نام‌بردن سرور، شانهٔ SMTP اجباری است."],
    MAIL_PORT_INVALID: ["The SMTP port is not a number between 1 and 65535.", "شانهٔ SMTP عددی میان ۱ تا ۶۵۵۳۵ نیست."],
    MAIL_RETURN_ADDRESS_INVALID: ["The user email address is not an address.", "نشانی رایانامهٔ کاربر، نشانی نیست."],
    STARTUP_WINDOW_INVALID: ["The startup window names a window this build does not have.", "پنجرهٔ شروع پنجره‌ای را نام می‌برد که در این نسخه نیست."],
  };
  const secret = codes.filter((code) => code.startsWith("SECRET_FIELD_REFUSED"));
  const rest = codes.filter((code) => !code.startsWith("SECRET_FIELD_REFUSED"));
  const lines: string[] = [];
  if (secret.length) {
    lines.push(t(
      locale,
      "Nothing was stored: a mail password is not a preference this product keeps, so no field of this dialog accepts one.",
      "چیزی ذخیره نشد: رمز رایانامه ترجیحی نیست که این محصول نگه دارد، پس هیچ فیلد این پنجره آن را نمی‌پذیرد.",
    ));
  }
  for (const code of rest) {
    const label = labels[code];
    lines.push(label ? t(locale, label[0], label[1]) : code);
  }
  return lines.join(" ");
}

/**
 * Edit > User Preferences, Time Units / Dates / Currency tabs (Help v26 pages
 * 108-112 and the dialog reference on pages 574, 694 and 695). The controls are
 * the reference's controls with the reference's names; the Example and Sample
 * fields are previews of the active project calendar and change live with them.
 */
function formatsEditor(optionsInput: DialogOptions): string {
  const { locale, presentation } = optionsInput;
  const formats = presentation.formats;
  const interval = presentation.resourceAnalysis.interval;
  const mode = optionsInput.calendarMode ?? "gregorian";
  const factors = timeFactorsFromCalendar(optionsInput.calendarFactors ?? null);
  const samples = preferenceSamples(formats, factors, mode, PREFERENCE_EXAMPLES);
  const calendarName = mode === "jalali" ? t(locale, "Jalali", "شمسی") : t(locale, "Gregorian", "میلادی");
  // The three ADM-004o tabs read one record: an account that never opened the dialog gets the shipped
  // defaults, which are "no server named, no wizard marked, boot as it has been".
  const userPrefs = optionsInput.userPreferences ?? DEFAULT_USER_PREFERENCES;
  const noBaseNote = t(
    locale,
    "The percentage form needs the Hours per Time Period declared by the assigned calendar; this calendar declares none, so no percentage is shown.",
    "نمایش درصدی به «ساعت در هر بازهٔ زمانی» تقویم تخصیص‌یافته نیاز دارد؛ این تقویم چنین مقداری ندارد، بنابراین درصدی نمایش داده نمی‌شود.",
  );
  return `<div class="cp-formats-editor" data-calendar-mode="${esc(mode)}" data-calendar-factors="${esc(JSON.stringify(optionsInput.calendarFactors ?? null))}">
    <fieldset class="cp-dialog-group" data-preference-tab="time-units">
      <legend>${esc(t(locale, "Time Units", "واحدهای زمانی"))}</legend>
      ${timeFormatBlock(locale, "formats.units", formats.units, t(locale, "Units Format", "قالب واحدها"), ["Show Unit Label", "نمایش برچسب واحد"], samples.units)}
      ${timeFormatBlock(locale, "formats.durations", formats.durations, t(locale, "Durations Format", "قالب مدت‌ها"), ["Show Duration Label", "نمایش برچسب مدت"], samples.durations)}
      <div class="cp-dialog-subgroup">
        <h4>${esc(t(locale, "Units/Time Format", "قالب واحد/زمان"))}</h4>
        <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "Units/Time Format", "قالب واحد/زمان"))}">
          ${UNITS_TIME_DISPLAYS.map((option) => `<label><input type="radio" name="formats.unitsTime" value="${option}"${formats.unitsTime === option ? " checked" : ""}> ${esc(t(locale, ...UNITS_TIME_LABELS[option]))}</label>`).join("")}
        </div>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Example", "نمونه"))}</span>
          <input type="number" name="formats.rate.example" step="0.1" value="${PREFERENCE_EXAMPLES.rate}" data-preference-example="rate" aria-label="${esc(t(locale, "Example rate in hours per period", "نمونهٔ نرخ به ساعت در هر بازه"))}">
        </label>
        <p class="cp-dialog-row"><span>${esc(t(locale, "Formatted", "قالب‌یافته"))}</span><output dir="ltr" data-preference-sample="rate">${esc(samples.unitsTime ?? "—")}</output></p>
        <p class="cp-dialog-note" data-preference-note="unitsTime"${samples.unitsTime === null ? "" : " hidden"}>${esc(noBaseNote)}</p>
      </div>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "A duration or work value is restated only when the project's assigned calendar supplies the Hours per Time Period that makes the conversion exact; otherwise it prints in the unit it is stored in.",
        "مقدار مدت یا کار تنها در صورتی به بازهٔ زمانی دیگر تبدیل می‌شود که تقویم تخصیص‌یافتهٔ پروژه «ساعت در هر بازهٔ زمانی» را اعلام کرده باشد؛ در غیر این صورت همان واحد ذخیره‌شده نمایش داده می‌شود.",
      ))}</p>
    </fieldset>
    <fieldset class="cp-dialog-group" data-preference-tab="dates">
      <legend>${esc(t(locale, "Dates", "تاریخ‌ها"))}</legend>
      <div class="cp-dialog-subgroup">
        <h4>${esc(t(locale, "Date Format", "قالب تاریخ"))}</h4>
        <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "Date order", "ترتیب تاریخ"))}">
          ${DATE_ORDERS.map((order) => `<label><input type="radio" name="formats.dateOrder" value="${order}"${formats.dateOrder === order ? " checked" : ""}> ${esc(t(locale, ...DATE_ORDER_LABELS[order]))}</label>`).join("")}
        </div>
      </div>
      <div class="cp-dialog-subgroup">
        <h4>${esc(t(locale, "Time", "زمان"))}</h4>
        <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "Time display", "نمایش ساعت"))}">
          ${TIME_DISPLAYS.map((option) => `<label><input type="radio" name="formats.timeDisplay" value="${option}"${formats.timeDisplay === option ? " checked" : ""}> ${esc(t(locale, ...TIME_DISPLAY_LABELS[option]))}</label>`).join("")}
        </div>
        <label class="cp-dialog-check"><input type="checkbox" name="formats.showMinutes"${formats.showMinutes ? " checked" : ""}> ${esc(t(locale, "Show minutes", "نمایش دقیقه‌ها"))}</label>
      </div>
      <div class="cp-dialog-subgroup">
        <h4>${esc(t(locale, "Options", "گزینه‌ها"))}</h4>
        <div class="cp-dialog-radios">
          <label><input type="checkbox" name="formats.fourDigitYear"${formats.fourDigitYear ? " checked" : ""}> ${esc(t(locale, "4-digit year", "سال چهاررقمی"))}</label>
          <label><input type="checkbox" name="formats.monthName"${formats.monthName ? " checked" : ""}> ${esc(t(locale, "Month name", "نام ماه"))}</label>
          <label><input type="checkbox" name="formats.leadingZeroes"${formats.leadingZeroes ? " checked" : ""}> ${esc(t(locale, "Leading zeroes", "صفر پیش از رقم"))}</label>
        </div>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Separator", "جداکننده"))}</span>
          <select name="formats.separator">${DATE_SEPARATORS.map((separator) => `<option value="${esc(separator)}"${formats.separator === separator ? " selected" : ""}>${esc(t(locale, ...SEPARATOR_LABELS[separator] ?? [separator, separator]))}</option>`).join("")}</select>
        </label>
      </div>
      <p class="cp-dialog-row"><span>${esc(t(locale, "Sample", "نمونه"))}</span><output dir="ltr" data-preference-sample="date">${esc(samples.date)}</output></p>
      <p class="cp-dialog-note">${esc(t(
        locale,
        `The sample is drawn in this project's ${calendarName} calendar for 5 March 2026 at 14:07, so the Time options preview here as well. Choosing a format never moves a stored date.`,
        `نمونه در تقویم ${calendarName} همین پروژه و برای ۵ مارس ۲۰۲۶ ساعت ۱۴:۰۷ ساخته می‌شود؛ بنابراین گزینه‌های زمان هم همین‌جا پیش‌نمایش داده می‌شوند. انتخاب قالب، تاریخ ذخیره‌شده را جابه‌جا نمی‌کند.`,
      ))}</p>
    </fieldset>
    <fieldset class="cp-dialog-group" data-preference-tab="currency">
      <legend>${esc(t(locale, "Currency", "واحد پول"))}</legend>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Select a currency for viewing monetary values", "انتخاب ارز برای نمایش مقادیر پولی"))}</span>
        <select name="formats.currency">
          <option value=""${formats.currency === "" ? " selected" : ""}>${esc(t(locale, "As stored (no currency label)", "همان‌که ذخیره شده (بدون برچسب ارز)"))}</option>
          ${VIEW_CURRENCIES.map((code) => `<option value="${code}"${formats.currency === code ? " selected" : ""}>${esc(code)}</option>`).join("")}
        </select>
      </label>
      <div class="cp-dialog-radios">
        <label><input type="checkbox" name="formats.showCurrencySymbol"${formats.showCurrencySymbol ? " checked" : ""}> ${esc(t(locale, "Show currency symbol", "نمایش نماد ارز"))}</label>
        <label><input type="checkbox" name="formats.showCurrencyDecimals"${formats.showCurrencyDecimals ? " checked" : ""}> ${esc(t(locale, "Show decimal digits", "نمایش ارقام اعشاری"))}</label>
      </div>
      <p class="cp-dialog-row"><span>${esc(t(locale, "Sample", "نمونه"))}</span><output dir="ltr" data-preference-sample="currency">${esc(samples.currency)}</output></p>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "CUBI stores one amount per cost record and keeps no exchange-rate table, so the view currency labels and rounds a value; it never converts it.",
        "CUBI برای هر رکورد هزینه فقط یک مبلغ ذخیره می‌کند و جدول نرخ تبدیل ندارد؛ بنابراین ارز نمایش فقط برچسب و گردکردن است، نه تبدیل.",
      ))}</p>
    </fieldset>
    ${userPreferencesMailBlock(locale, userPrefs)}
    ${userPreferencesAssistanceBlock(locale, userPrefs)}
    <fieldset class="cp-dialog-group" data-preference-tab="application">
      <legend>${esc(t(locale, "Application", "برنامه"))}</legend>
      ${userPreferencesStartupBlock(locale, userPrefs)}
      <div class="cp-dialog-subgroup">
        <h4>${esc(t(locale, "Specify how to display code values", "مشخص کنید مقدار کد چگونه نمایش داده شود"))}</h4>
        <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "Code display", "نمایش کد"))}">
          ${CODE_DISPLAYS.map((option) => `<label><input type="radio" name="formats.codeDisplay" value="${option}"${formats.codeDisplay === option ? " checked" : ""}> ${esc(t(locale, ...CODE_DISPLAY_LABELS[option]))}</label>`).join("")}
        </div>
      </div>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "The choice controls the code values the project service returns: the Activity Codes tab of the details pane prints the stored value (IP) or its description (In Progress). Codes not stored for an activity are not invented here.",
        "این انتخاب مقادیر کدی را که سرویس پروژه برمی‌گرداند کنترل می‌کند: تب «کدها» در پنل جزئیات، مقدار ذخیره‌شده (IP) یا توضیح آن (In Progress) را نمایش می‌دهد. کدی که برای فعالیتی ذخیره نشده در اینجا ساخته نمی‌شود.",
      ))}</p>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "Job Alert Polling and the financial-period columns are not offered: this deployment stores no job-alert queue and no period totals, so a control for them would change nothing. The Startup Window section above is offered because the window a boot opens is decided here.",
        "هشدار کار و ستون‌های دورهٔ مالی ارائه نمی‌شوند: این استقرار صف هشدار کار و جمع دورهٔ مالی ندارد، بنابراین کنترل آن‌ها هیچ تغییری ایجاد نمی‌کند. بخش پنجرهٔ شروع بالا ارائه می‌شود، چون پنجره‌ای که شروع باز می‌کند همین‌جا تعیین می‌شود.",
      ))}</p>
    </fieldset>
    <fieldset class="cp-dialog-group" data-preference-tab="resource-analysis">
      <legend>${esc(t(locale, "Resource Analysis", "تحلیل منابع"))}</legend>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Interval for time-distributed resource calculations", "بازهٔ محاسبات منابع زمان‌توزیع"))}</span>
        <select name="resourceAnalysis.interval" data-preference-field="resourceAnalysis.interval">
          ${RESOURCE_ANALYSIS_INTERVALS.map((option) => `<option value="${option}"${interval === option ? " selected" : ""}>${esc(t(locale, ...RESOURCE_ANALYSIS_INTERVAL_LABELS[option]))}</option>`).join("")}
        </select>
      </label>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "Help makes this preference the floor of manual future-period planning: with the interval set to Week, only weekly, monthly, quarterly and financial-period buckets can be entered or edited, and a daily bucket on the spreadsheet is greyed and refused. The Resource Assignments grid reads the stored value when it opens, sends it with each bucket write, and the project service refuses a finer bucket with BUCKET_INTERVAL_NOT_EDITABLE. The choice rides the saved layout like the display formats above, so a reload returns to it instead of to the finest bucket.",
        "این ترجیح کفِ برنامه‌ریزی دستی دوره‌های آینده است: اگر بازه روی هفته تنظیم شود فقط دوره‌های هفتگی، ماهانه، فصلی و دورهٔ مالی قابل ورود یا ویرایش‌اند و دورهٔ روزانه در صفحه‌گسترده خاکستری و رد می‌شود. شبکهٔ تخصیص‌ها هنگام باز شدن این مقدار را می‌خواند و آن را با هر نوشتن دوره می‌فرستد و سرویس پروژهٔ ریزتر از آن را با BUCKET_INTERVAL_NOT_EDITABLE رد می‌کند. این انتخاب، مانند قالب‌های نمایشی بالا، همراه چیدمان ذخیره‌شده می‌آید، پس بارگذاری مجدد به همان بازه بازمی‌گردد نه به ریزترین دوره.",
      ))}</p>
    </fieldset>
  </div>`;
}

/**
 * Edit > User Preferences > Password tab (Help v26 ch.2, printed page 83 of 93:
 * "1. Choose Edit, User Preferences. 2. Click the Password tab. 3. Click
 * Password. 4. Type a new password. … 6. Type the password again to verify it.
 * 7. Click OK.").
 *
 * The entries are rendered disabled and the panel hidden, because step 3 is a
 * click on "Password" before anything can be typed. The rule line is filled from
 * GET /api/account/password rather than from a table typed here, since printed
 * page 84 makes the length and character mix a property of Admin Preferences.
 * Submitting this panel rotates the account credential; it is deliberately not
 * part of the layout patch, and it does not enter .cp-formats-editor, so the
 * preference sample sync never sees these names.
 */
function accountPasswordEditor(locale: string): string {
  const copy = accountPasswordCopy((en, fa) => t(locale, en, fa));
  // The panel is built by account-password.ts - the same builder the Personal
  // Workbench calls - so the data hooks, the accountPassword.* entry names and the
  // hidden/disabled pairing cannot drift apart between the two surfaces that offer
  // Help's printed page 83 steps 1-7. This file owns only the wording and the classes.
  return accountPasswordPanelMarkup({
    id: "cp-account-password-fields",
    copy,
    groupAttribute: 'data-preference-tab="password"',
    labels: {
      heading: t(locale, "Password", "رمز عبور"),
      note: t(
        locale,
        "Changing your password stores a new one under the Admin Preferences password policy and signs out every other session of this account. Your current password is verified before anything is written.",
        "تغییر رمز عبور، رمز جدید را بر اساس سیاست رمز عبورِ تنظیمات مدیریتی ذخیره می‌کند و همهٔ نشست‌های دیگر این حساب را از سیستم خارج می‌سازد. پیش از هر نوشتن، رمز فعلی شما راستی‌آزمایی می‌شود.",
      ),
      reveal: t(locale, "Password", "رمز عبور"),
      current: t(locale, "Current password", "رمز عبور فعلی"),
      next: t(locale, "New password", "رمز عبور جدید"),
      confirm: t(locale, "Confirm password", "تأیید رمز عبور"),
      rule: t(locale, "Password policy", "سیاست رمز عبور"),
      result: t(locale, "Result", "نتیجه"),
      submit: t(locale, "OK", "تأیید"),
      footer: t(
        locale,
        "The reference hides this tab when the product runs in LDAP authentication mode or through Cloud Connect. CUBI authenticates against its own identity store, so the tab is always offered; passwords are case-sensitive and a password set under another policy stays valid until it is changed.",
        "مرجع این تب را وقتی محصول با احراز هویت LDAP یا از راه Cloud Connect کار می‌کند پنهان می‌کند. کابی با مخزن هویت خود احراز هویت می‌کند، پس این تب همیشه ارائه می‌شود؛ رمزها به حروف بزرگ و کوچک حساس‌اند و رمزی که با سیاست دیگر تنظیم شده تا تغییر نکردن معتبر می‌ماند.",
      ),
    },
    skin: {
      group: "cp-dialog-group",
      note: "cp-dialog-note",
      reveal: "cp-dialog-action",
      fields: "cp-dialog-subgroup",
      row: "cp-dialog-row",
      readout: "cp-dialog-row cp-dialog-readout",
    },
  });
}

/**
 * Recomputes the Example and Sample outputs from the form's current controls.
 * The reference keeps these live, so a preview that only showed the last saved
 * values would be a stale claim about what OK will apply.
 */
export function syncPreferenceSamples(dialog: HTMLElement): void {
  const editor = dialog.querySelector<HTMLElement>(".cp-formats-editor");
  const form = dialog.querySelector<HTMLFormElement>("[data-dialog-form]");
  if (!editor || !form) return;
  const data = new FormData(form);
  const factors = timeFactorsFromCalendar(parseCalendarFactors(editor));
  const mode: WorkspaceCalendarMode = editor.dataset.calendarMode === "jalali" ? "jalali" : "gregorian";
  const formats = formatsFromFormData(data, DEFAULT_PRESENTATION.formats);
  const samples = preferenceSamples(formats, factors, mode, exampleFromFormData(data));
  const set = (key: string, value: string | null): void => {
    const output = dialog.querySelector<HTMLElement>(`[data-preference-sample='${key}']`);
    if (output) output.textContent = value ?? "—";
  };
  set("units", samples.units);
  set("durations", samples.durations);
  set("rate", samples.unitsTime);
  set("date", samples.date);
  set("currency", samples.currency);
  const note = dialog.querySelector<HTMLElement>("[data-preference-note='unitsTime']");
  if (note) note.hidden = samples.unitsTime !== null;
  syncUserPreferencePanels(dialog, form);
}

/**
 * Brings the Email and Application panels in line with the controls as they stand (ADM-004o).
 *
 * Three things are live, and each of them is a rule the reference states rather than a courtesy:
 * a protocol that names no server cannot carry a host, a port or a user name, so those fields are
 * disabled and cleared instead of staying editable behind a claim (engineering:30948 makes the port
 * mandatory *of an SMTP profile*); the port's placeholder follows the Security value, since SSL and
 * STARTTLS live on different ports and the list would otherwise be decoration; and the two read-outs
 * say what OK would store, so a half-typed profile is visible as one before it is saved.
 */
export function syncUserPreferencePanels(dialog: HTMLElement, form: HTMLFormElement): void {
  const field = <T extends HTMLElement>(name: string): T | null =>
    dialog.querySelector<T>(`[data-user-pref-field='${name}']`);
  const protocol = field<HTMLSelectElement>("mail.protocol");
  if (!protocol) return;
  const serverless = protocol.value === "none";
  for (const name of ["mail.host", "mail.port", "mail.userName"]) {
    const input = field<HTMLInputElement>(name);
    if (!input) continue;
    input.disabled = serverless;
    if (serverless) input.value = "";
  }
  const security = field<HTMLSelectElement>("mail.security");
  const port = field<HTMLInputElement>("mail.port");
  if (security && port) port.placeholder = String(MAIL_SECURITY_PORTS[security.value as MailSecurity] ?? "");
  const readout = parseUserPreferencesForm(new FormData(form)).preferences;
  const summary = mailReadout(readout);
  const set = (key: string, value: string): void => {
    const output = dialog.querySelector<HTMLElement>(`[data-user-pref-readout='${key}']`);
    if (output) output.textContent = value || "—";
  };
  set("server", summary.server);
  set("returns", summary.returns);
  // A refusal the user has just edited away stops being true the moment the field moves, so the
  // status line goes with it. The submit path writes it after this, never before.
  const notice = dialog.querySelector<HTMLElement>("[data-user-pref-notice]");
  if (notice) notice.textContent = "";
}

function parseCalendarFactors(editor: HTMLElement): CalendarFactorSet | null {
  const raw = editor.dataset.calendarFactors ?? "";
  if (!raw || raw === "null") return null;
  try {
    const parsed = JSON.parse(raw) as unknown;
    return parsed && typeof parsed === "object" ? parsed as CalendarFactorSet : null;
  } catch {
    return null;
  }
}

function ganttChartEditor(optionsInput: DialogOptions): string {
  const locale = optionsInput.locale;
  const gantt = optionsInput.presentation.gantt;
  const dataDate = optionsInput.dataDate ?? null;
  const dataDateNote = dataDate
    ? `<p class="cp-dialog-note">${esc(t(locale, `The line marks the project Data Date (${dataDate}) on the chart.`, `خط، تاریخ دادهٔ پروژه (${dataDate}) را روی نمودار نشان می‌دهد.`))}</p>`
    : `<p class="cp-dialog-note">${esc(t(locale, "This project's read model exposes no Data Date, so the line is not drawn. The saved line settings will apply as soon as an authoritative date exists.", "مدل خواندنی این پروژه تاریخ داده ارائه نمی‌کند؛ بنابراین خط رسم نمی‌شود. تنظیمات ذخیره‌شده به‌محض وجود تاریخ معتبر اعمال خواهد شد."))}</p>`;
  const dataDateDisabled = dataDate ? "" : " disabled";
  return `<fieldset class="cp-dialog-group" data-gantt-options>
      <legend>${esc(t(locale, "Gantt chart options", "تنظیمات نمودار گانت"))}</legend>
      <p class="cp-dialog-note">${esc(t(locale, "These options change drawing only. Bar geometry still comes from the saved schedule dates.", "این تنظیمات فقط رسم نمودار را تغییر می‌دهد و هندسهٔ میله همچنان از تاریخ‌های ذخیره‌شدهٔ زمان‌بندی می‌آید."))}</p>
      <div class="cp-dialog-grid">
        <label class="cp-dialog-check"><input type="checkbox" name="gantt.showBarLabels"${gantt.showBarLabels ? " checked" : ""}> ${esc(t(locale, "Show bar labels", "نمایش برچسب میله‌ها"))}</label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Label font size", "اندازهٔ قلم برچسب"))}</span>
          <input type="number" name="gantt.labelFontSize" min="8" max="16" step="1" value="${gantt.labelFontSize}" aria-label="${esc(t(locale, "Bar label font size", "اندازهٔ قلم برچسب میله"))}">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Label colour", "رنگ برچسب"))}</span>
          <input type="color" name="gantt.labelColor" value="${esc(gantt.labelColor)}" aria-label="${esc(t(locale, "Bar label colour", "رنگ برچسب میله"))}">
        </label>
        <label class="cp-dialog-check"><input type="checkbox" name="gantt.showCalendarNonWorkingTime"${gantt.showCalendarNonWorkingTime ? " checked" : ""}> ${esc(t(locale, "Show calendar non-working time", "نمایش زمان غیرکاری تقویم"))}</label>
      </div>
      <p class="cp-dialog-note">${esc(t(locale, "Calendar non-working time shades the calendar's non-working days behind the bars, including stored exceptions and inherited calendar days. It is a display option only; the per-bar Calendar nonwork time setting separately controls whether a bar is necked at non-working time.", "زمان غیرکاری تقویم، روزهای غیرکاری — شامل استثناهای ذخیره‌شده و روزهای تقویم پایه — را پشت میله‌ها سایه می‌زند. این فقط یک گزینهٔ نمایشی است؛ تنظیم جداگانهٔ «زمان غیرکاری تقویم» در هر میله کنترل می‌کند که میله در زمان غیرکاری باریک شود یا نه."))}</p>
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Legend", "راهنما"))}</legend>
        <div class="cp-dialog-grid">
          <label class="cp-dialog-check"><input type="checkbox" name="gantt.legend.visible"${gantt.legend.visible ? " checked" : ""}> ${esc(t(locale, "Show legend", "نمایش راهنما"))}</label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Position", "موقعیت"))}</span>
            <select name="gantt.legend.position">
              <option value="bottom"${gantt.legend.position === "bottom" ? " selected" : ""}>${esc(t(locale, "Below the chart", "زیر نمودار"))}</option>
              <option value="top"${gantt.legend.position === "top" ? " selected" : ""}>${esc(t(locale, "Above the chart", "بالای نمودار"))}</option>
            </select>
          </label>
        </div>
        <p class="cp-dialog-note">${esc(t(locale, "Only bar styles that are currently shown appear in the legend.", "فقط سبک‌های میله‌ای که اکنون نمایش داده می‌شوند در راهنما می‌آیند."))}</p>
      </fieldset>
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Sight lines", "خطوط راهنمای دید"))}</legend>
        <label class="cp-dialog-check"><input type="checkbox" name="gantt.sightLines.beforeSummaries"${gantt.sightLines.beforeSummaries ? " checked" : ""}> ${esc(t(locale, "Major horizontal line above every summary", "خط افقی اصلی بالای هر خلاصه"))}</label>
        <div class="cp-dialog-grid">
          <label class="cp-dialog-row"><span>${esc(t(locale, "Minor horizontal line interval (rows, 0 = off)", "فاصلهٔ خط افقی فرعی (ردیف، ۰ = خاموش)"))}</span>
            <input type="number" name="gantt.sightLines.rowInterval" min="0" max="10" step="1" value="${gantt.sightLines.rowInterval}" aria-label="${esc(t(locale, "Minor horizontal line interval", "فاصلهٔ خط افقی فرعی"))}">
          </label>
          <label class="cp-dialog-check"><input type="checkbox" name="gantt.sightLines.minorVertical"${gantt.sightLines.minorVertical ? " checked" : ""}> ${esc(t(locale, "Minor vertical line at every timescale tick", "خط عمودی فرعی در هر نشانهٔ مقیاس زمانی"))}</label>
        </div>
      </fieldset>
      <fieldset class="cp-dialog-group"${dataDateDisabled}>
        <legend>${esc(t(locale, "Data Date line", "خط تاریخ داده"))}</legend>
        ${dataDateNote}
        <div class="cp-dialog-grid">
          <label class="cp-dialog-check"><input type="checkbox" name="gantt.dataDateLine.visible"${gantt.dataDateLine.visible ? " checked" : ""}> ${esc(t(locale, "Show Data Date line", "نمایش خط تاریخ داده"))}</label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Style", "سبک"))}</span>
            <select name="gantt.dataDateLine.style">
              <option value="solid"${gantt.dataDateLine.style === "solid" ? " selected" : ""}>${esc(t(locale, "Solid", "توپر"))}</option>
              <option value="dashed"${gantt.dataDateLine.style === "dashed" ? " selected" : ""}>${esc(t(locale, "Dashed", "خط‌چین"))}</option>
              <option value="dotted"${gantt.dataDateLine.style === "dotted" ? " selected" : ""}>${esc(t(locale, "Dotted", "نقطه‌چین"))}</option>
            </select>
          </label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Thickness", "ضخامت"))}</span>
            <input type="number" name="gantt.dataDateLine.thickness" min="1" max="10" step="1" value="${gantt.dataDateLine.thickness}" aria-label="${esc(t(locale, "Data Date line thickness", "ضخامت خط تاریخ داده"))}">
          </label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Colour", "رنگ"))}</span>
            <input type="color" name="gantt.dataDateLine.color" value="${esc(gantt.dataDateLine.color)}" aria-label="${esc(t(locale, "Data Date line colour", "رنگ خط تاریخ داده"))}">
          </label>
        </div>
        <p class="cp-dialog-note">${esc(t(locale, "A thickness above 1 is painted as a solid line; dashed and dotted lines stay 1 pixel wide.", "ضخامت بیش از ۱ به‌صورت خط توپر رسم می‌شود؛ خطوط خط‌چین و نقطه‌چین با ضخامت ۱ می‌مانند."))}</p>
      </fieldset>
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Progress point line", "خط نقاط پیشرفت"))}</legend>
        <div class="cp-dialog-grid">
          <label class="cp-dialog-check"><input type="checkbox" name="gantt.progressLine.visible"${gantt.progressLine.visible ? " checked" : ""}> ${esc(t(locale, "Show progress point line", "نمایش خط نقاط پیشرفت"))}</label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Thickness", "ضخامت"))}</span>
            <input type="number" name="gantt.progressLine.thickness" min="1" max="10" step="1" value="${gantt.progressLine.thickness}" aria-label="${esc(t(locale, "Progress line thickness", "ضخامت خط پیشرفت"))}">
          </label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Colour", "رنگ"))}</span>
            <input type="color" name="gantt.progressLine.color" value="${esc(gantt.progressLine.color)}" aria-label="${esc(t(locale, "Progress line colour", "رنگ خط پیشرفت"))}">
          </label>
        </div>
        <p class="cp-dialog-note">${esc(t(locale, "Joins the saved progress point of each drawn activity. A point left of the Data Date is behind schedule, on the date is on schedule, and right of it is ahead.", "نقاط پیشرفت ذخیره‌شدهٔ هر فعالیت رسم‌شده را به هم وصل می‌کند. نقطهٔ سمت چپ تاریخ داده عقب‌تر از برنامه، روی تاریخ داده مطابق برنامه و سمت راست آن جلوتر از برنامه است."))}</p>
      </fieldset>
    </fieldset>`;
}

/**
 * Tools > Check Schedule, Help v26 p.34 and the p.73 toolbar row.
 *
 * The form is Help's parameter sheet: every analysis it documents is a checkbox
 * with the percentage of activities (or relationships) the user is willing to
 * accept, split over the three Help tabs. "Check Schedule" itself is the submit
 * button because the analysis is what the dialog exists to run, so the markup
 * also reserves the read-only result region the server's findings are rendered
 * into. Nothing here computes a number: counts, severities and findings come
 * from the schedule query's `p6-schedule-check.v1` block.
 */
export function scheduleCheckDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.scheduleCheck;
  const settings = state?.settings ?? defaultScheduleCheckSettings();
  const tab = state?.tab ?? "relationships";
  const tabs = SCHEDULE_CHECK_TABS.map(
    (entry) => `<button type="button" role="tab" class="cp-dialog-tab${entry.id === tab ? " is-active" : ""}" data-schedule-check-tab="${entry.id}" aria-selected="${entry.id === tab ? "true" : "false"}">${esc(t(locale, entry.label.en, entry.label.fa))}</button>`,
  ).join("");
  const panels = SCHEDULE_CHECK_TABS.map((entry) => {
    const rows = scheduleCheckParametersForTab(entry.id)
      .map((parameter) => {
        const enabled = settings.enabled[parameter.ruleId] !== false;
        const target = settings.targetPercent[parameter.ruleId] ?? parameter.defaultTargetPercent;
        const thresholdKey = parameter.thresholdKey;
        const days = thresholdKey ? settings.thresholdDays[thresholdKey] : undefined;
        const spoken = scheduleCheckParameterLabel(parameter, days);
        // Help lets the operator set the threshold for Long Lags, Large Float and Large Durations
        // (pages.txt:16284-16286, printed p. 36 of 61). Long Lags ships one; the other two do not,
        // so their field starts empty and the engine reports the analysis as unrun until a number
        // arrives. Pre-filling a guess would print a check that never happened.
        const threshold = thresholdKey
          ? `<label class="cp-schedule-check-target"><span>${esc(t(locale, "Threshold (wd)", "آستانه (روز کاری)"))}</span>
            <input type="number" name="checkThreshold${esc(parameter.ruleId)}" min="0" max="${SCHEDULE_CHECK_THRESHOLD_MAX_WORKING_DAYS}" step="1"${days === undefined ? "" : ` value="${days}"`} aria-label="${esc(t(locale, `${spoken.en} threshold in working days`, `آستانهٔ «${spoken.fa}» به روز کاری`))}">
          </label>`
          : "";
        return `<div class="cp-dialog-row cp-schedule-check-rule" data-schedule-check-rule="${esc(parameter.ruleId)}" data-help-page="${parameter.helpPage}"${thresholdKey ? ` data-schedule-check-threshold-key="${esc(thresholdKey)}" data-schedule-check-default-threshold="${parameter.defaultThresholdWorkingDays ?? ""}"` : ""}>
          <label class="cp-dialog-check"><input type="checkbox" name="checkEnabled${esc(parameter.ruleId)}" value="1"${enabled ? " checked" : ""}> ${esc(t(locale, spoken.en, spoken.fa))}</label>
          <label class="cp-schedule-check-target"><span>${esc(t(locale, parameter.indexTargetIsFloor ? "Target % (at least)" : "Target %", parameter.indexTargetIsFloor ? "درصد حداقل" : "درصد مجاز"))}</span>
            <input type="number" name="checkTarget${esc(parameter.ruleId)}" min="0" max="${SCHEDULE_CHECK_TARGET_MAX_PERCENT}" step="0.5" value="${target}" aria-label="${esc(t(locale, `${parameter.label.en} target percentage`, `درصد مجاز «${parameter.label.fa}»`))}">
          </label>
          ${threshold}
        </div>`;
      })
      .join("");
    return `<div class="cp-dialog-tabpanel" data-schedule-check-panel="${entry.id}"${entry.id === tab ? "" : " hidden"}>
      <p class="cp-dialog-note">${esc(t(locale, "Percentages are of the activities or relationships this analysis can see; a finding above the target fails the check, except BEI, which Help states as a ratio the schedule has to reach.", "درصدها نسبت به فعالیت‌ها یا رابطاتی این تحلیل می‌بیند محاسبه می‌شود؛ اگر تعداد موارد بیشتر از هدف باشد این بررسی رد می‌شود، به‌جز BEI که Help آن را به‌صورت نسبتی بیان می‌کند و زمان‌بندی باید به آن برسد."))}</p>
      ${rows}
    </div>`;
  }).join("");
  const projectOptions = (state?.projects ?? [])
    .map((project) => `<option value="${esc(project.id)}"${state?.copyFromProjectId === project.id ? " selected" : ""}>${esc(project.label)}</option>`)
    .join("");
  const report = state?.report ?? null;
  const reportRows = report
    ? report.rows
        .map((row) => {
          const digits = locale === "fa" ? "fa-IR" : "en-US";
          // "6 / 4" reads as findings over the base the analysis actually saw. Help shrinks
          // that base on several analyses, so printing it here is what keeps the percentage in
          // the next column explainable against the count.
          const shrank = row.analysedSize !== null && row.analysedSize !== row.populationSize;
          // BEI's percentage is a ratio of two counts the server states, not of the findings beside it
          // (Help pages.txt:30750-30764), so an index row prints its findings alone and carries the pair
          // on the row for the report and the witness to read back.
          const indexTerms = row.numerator !== null && row.denominator !== null;
          const countCell = !shrank || indexTerms
            ? row.count.toLocaleString(digits)
            : `${row.count.toLocaleString(digits)} / ${row.baseSize.toLocaleString(digits)}`;
          const countTitle = indexTerms
            ? t(
                locale,
                `${row.count} baseline activities due by the data date are not completed; the index is ${row.numerator} of ${row.denominator}.`,
                `${row.count} فعالیت خط پایه که تا تاریخ داده کامل نشده‌اند؛ خودِ شاخص ${row.numerator} از ${row.denominator} است.`,
              )
            : shrank
            ? t(
                locale,
                `${row.count} findings among the ${row.baseSize} ${row.population} this analysis read; the project holds ${row.populationSize}.`,
                `${row.count} مورد از ${row.baseSize} ${row.population === "relationships" ? "رابط" : "فعالیت"} که این تحلیل خواند؛ کل پروژه ${row.populationSize} است.`,
              )
            : "";
          const targetCell = `${row.targetIsFloor ? "≥" : "≤"}${formatScheduleCheckPercent(row.targetPercent, locale)}`;
          return `<tr data-schedule-check-result="${esc(row.ruleId)}" data-status="${row.status}" data-schedule-check-base="${row.baseSize}" data-schedule-check-population="${row.populationSize}"${indexTerms ? ` data-schedule-check-numerator="${row.numerator}" data-schedule-check-denominator="${row.denominator}"` : ""}${row.targetIsFloor ? ' data-schedule-check-target-direction="floor"' : ""}>
            <td>${esc(t(locale, row.label.en, row.label.fa))}</td>
            <td>${esc(row.severity)}</td>
            <td class="cp-num"${countTitle ? ` title="${esc(countTitle)}"` : ""}>${esc(countCell)}</td>
            <td class="cp-num"${indexTerms ? ` title="${esc(t(locale, `${row.numerator} of ${row.denominator} activities`, `${row.numerator} از ${row.denominator} فعالیت`))}"` : ""}>${esc(formatScheduleCheckPercent(row.percent, locale))}</td>
            <td class="cp-num">${esc(targetCell)}</td>
            <td class="cp-num"${row.thresholdKey ? ` title="${esc(t(locale, `Applied by the engine: ${row.appliedThresholdDays ?? "none"}; sheet holds: ${row.askedThresholdDays ?? "none"} working days.`, `آستانهٔ اعمال‌شده: ${row.appliedThresholdDays ?? "هیچ"}؛ برگهٔ شما: ${row.askedThresholdDays ?? "هیچ"} روز کاری.`))}"` : ""}>${esc(row.thresholdKey ? String(row.appliedThresholdDays ?? row.askedThresholdDays ?? "—") : "—")}</td>
            <td${row.notRunReason ? ` title="${esc(row.notRunReason)}"` : ""}>${esc(t(locale, row.status === "pass" ? "Pass" : row.status === "fail" ? "Fail" : "Not checked", row.status === "pass" ? "قبول" : row.status === "fail" ? "رد" : "بررسی نشد"))}${row.notRunReason ? ` <span class="cp-muted">${esc(row.notRunReason)}</span>` : ""}</td>
          </tr>`;
        })
        .join("")
    : "";
  const summary = report
    ? esc(
        t(
          locale,
          `${report.totals.pass} pass, ${report.totals.fail} fail, ${report.totals.skipped} not checked · ${report.totals.findings} findings · ${report.population.activities} activities / ${report.population.relationships} relationships on revision ${report.projectRevision}`,
          `${report.totals.pass} قبول، ${report.totals.fail} رد، ${report.totals.skipped} بررسی نشد · ${report.totals.findings} مورد · ${report.population.activities} فعالیت / ${report.population.relationships} رابطه در بازنگری ${report.projectRevision}`,
        ),
      )
    : esc(t(locale, "No report yet. Check Schedule runs the CPM engine over the saved activities and reports what it finds.", "هنوز گزارشی نیست. «بررسی زمان‌بندی» موتور CPM را روی فعالیت‌های ذخیره‌شده اجرا می‌کند و یافته‌ها را نشان می‌دهد."));
  const populationNote = report && !report.populationExposed
    ? `<p class="cp-dialog-error" data-schedule-check-population>${esc(t(locale, "The server that answered does not expose the analysis population, so no percentage can be honestly measured; counts are shown and every percentage row stays unchecked.", "سروری که پاسخ داد جمعیت تحلیل را ارائه نمی‌کند، بنابراین درصدی قابل سنجش نیست؛ تعدادها نمایش داده می‌شوند و ردیف‌های درصدی «بررسی نشد» می‌مانند."))}</p>`
    : "";
  const footer = `<div class="cp-dialog-buttons">
      <button type="submit" class="cp-dialog-primary" name="scheduleCheckAction" value="run" data-schedule-check-run${state?.running ? " disabled aria-disabled=\"true\"" : ""}>${esc(t(locale, "Check Schedule", "بررسی زمان‌بندی"))}</button>
      <button type="submit" class="cp-dialog-apply" name="scheduleCheckAction" value="save" data-dialog-apply>${esc(t(locale, "Save", "ذخیره"))}</button>
      <button type="button" data-dialog-default>${esc(t(locale, "Default", "پیش‌فرض"))}</button>
      <button type="button" data-dialog-cancel>${esc(t(locale, "Cancel", "لغو"))}</button>
      <button type="button" data-dialog-help title="${esc(t(locale, "Keyboard help", "راهنمای کلیدها"))}">${esc(t(locale, "Help", "راهنما"))}</button>
    </div>`;
  return shell(
    locale,
    "check-schedule",
    t(locale, "Check Schedule", "بررسی زمان‌بندی"),
    `<input type="hidden" name="scheduleCheckTab" value="${esc(tab)}">
      <p class="cp-dialog-note">${esc(t(locale, "Help p.34: each project keeps its own targets. The analysis itself is the schedule engine's, so a check is only listed while the engine answers for it.", "طبق صفحهٔ ۳۴ Help، هر پروژه هدف‌های خودش را نگه می‌دارد. خودِ تحلیل همان موتور زمان‌بندی است، بنابراین فقط بررسی‌ای فهرست می‌شود که موتور برای آن پاسخ می‌دهد."))}</p>
      <div class="cp-dialog-tabs" role="tablist">${tabs}</div>
      ${panels}
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Use Check Schedule parameters from", "استفاده از پارامترهای بررسی زمان‌بندی از"))}</legend>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Project", "پروژه"))}</span>
          <select name="scheduleCheckCopyFrom" aria-label="${esc(t(locale, "Use Check Schedule parameters from", "استفاده از پارامترهای بررسی زمان‌بندی از"))}">${projectOptions}</select>
        </label>
        <button type="submit" class="cp-dialog-apply" name="scheduleCheckAction" value="copy" data-schedule-check-copy${(state?.projects ?? []).length ? "" : " disabled aria-disabled=\"true\""}>${esc(t(locale, "Copy parameters", "کپی پارامترها"))}</button>
        <p class="cp-dialog-note">${esc(t(locale, "Only projects open in this session are listed; a project you cannot read is never offered.", "فقط پروژه‌های باز در این نشست فهرست می‌شوند؛ پروژه‌ای که خواندن آن ممکن نیست هرگز پیشنهاد نمی‌شود."))}</p>
      </fieldset>
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Results", "نتایج"))}</legend>
        <p class="cp-dialog-note" data-schedule-check-summary>${summary}</p>
        ${populationNote}
        ${state?.error ? `<p class="cp-dialog-error" data-schedule-check-error>${esc(state.error)}</p>` : ""}
        <table class="cp-dialog-table" data-schedule-check-report>
          <thead><tr>
            <th>${esc(t(locale, "Parameter", "پارامتر"))}</th>
            <th>${esc(t(locale, "Severity", "شدت"))}</th>
            <th>${esc(t(locale, "Findings", "موارد"))}</th>
            <th>${esc(t(locale, "Actual %", "درصد واقعی"))}</th>
            <th>${esc(t(locale, "Target %", "درصد مجاز"))}</th>
            <th>${esc(t(locale, "Threshold (wd)", "آستانه (روز کاری)"))}</th>
            <th>${esc(t(locale, "Result", "نتیجه"))}</th>
          </tr></thead>
          <tbody>${reportRows}</tbody>
        </table>
      </fieldset>
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Save Report To", "ذخیرهٔ گزارش در"))}</legend>
        <label class="cp-dialog-row"><span>${esc(t(locale, "File", "فایل"))}</span>
          <input type="text" name="scheduleCheckReportName" value="${esc(state?.reportFileName ?? scheduleCheckReportFileName("", new Date().toISOString()))}" data-schedule-check-report-name>
        </label>
        <label class="cp-dialog-check"><input type="checkbox" name="scheduleCheckOverwrite" value="1"> ${esc(t(locale, "Overwrite existing", "بازنویسی فایل موجود"))}</label>
        <button type="submit" class="cp-dialog-apply" name="scheduleCheckAction" value="report" data-schedule-check-report-save${report ? "" : " disabled aria-disabled=\"true\""}>${esc(t(locale, "Save report", "ذخیرهٔ گزارش"))}</button>
        <p class="cp-dialog-note">${esc(t(locale, "Help's network path becomes a browser download: the same report rows as CSV.", "مسیر شبکه‌ای Help همان گزارش را به‌صورت دانلود مرورگر می‌دهد: ردیف‌های CSV یکسان."))}</p>
      </fieldset>
      <fieldset class="cp-dialog-group">
        <legend>${esc(t(locale, "Not offered", "ارائه نمی‌شود"))}</legend>
        ${SCHEDULE_CHECK_UNEVALUATED.map((entry) => `<p class="cp-dialog-note" data-schedule-check-unevaluated="${esc(entry.id)}">${esc(t(locale, entry.en, entry.fa))}</p>`).join("")}
        <p class="cp-dialog-note">${esc(t(locale, "These Help analyses have no rule in the schedule engine yet, so they are listed rather than shown as empty checkboxes an operator could believe are running.", "این تحلیل‌های Help هنوز قاعده‌ای در موتور زمان‌بندی ندارند، بنابراین فهرست می‌شوند نه اینکه به‌شکل چک‌باکس خالی نمایش داده شوند تا کاربر تصور کند در حال اجراست."))}</p>
      </fieldset>`,
    false,
    footer,
  );
}

/** Moves the Check Schedule dialog between its Help tabs without a server round-trip. */
export function syncScheduleCheckTab(dialog: HTMLElement | null, tab: ScheduleCheckTab): void {
  if (!dialog || !isScheduleCheckTab(tab)) return;
  dialog.querySelectorAll<HTMLElement>("[data-schedule-check-panel]").forEach((panel) => {
    const name = panel.getAttribute("data-schedule-check-panel");
    if (name === tab) panel.removeAttribute("hidden");
    else panel.setAttribute("hidden", "");
  });
  dialog.querySelectorAll<HTMLElement>("[data-schedule-check-tab]").forEach((button) => {
    const name = button.getAttribute("data-schedule-check-tab");
    const active = name === tab;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", active ? "true" : "false");
  });
  const field = dialog.querySelector<HTMLInputElement>('input[name="scheduleCheckTab"]');
  if (field) field.value = tab;
}

/**
 * Page Setup, Header and Footer tabs (Help v26 pages.txt:32468-32474 and :31594-31600). Help names
 * five controls on each tab - "Divide into section(s)", "Include on", "Height … in inches", "Define
 * Header: Select the subject area for each header section" and "Show Section Divider Lines" - and
 * never lists the values of the last three, so the tables below are CUBI's own words over CUBI's own
 * options; the options themselves are limited to what the print pass can carry, which is what
 * workspace-page-setup.ts encodes. Every control here changes what lands on the sheet.
 */
const PAGE_SETUP_TAB_LABELS: Record<PageSetupTab, [string, string]> = {
  page: ["Page", "صفحه"],
  margins: ["Margins", "حاشیه‌ها"],
  header: ["Header", "سرنویس"],
  footer: ["Footer", "پاورقی"],
  options: ["Options", "گزینه‌ها"],
};

const PAGE_SETUP_INCLUDE_ON_LABELS: Record<PageSetupIncludeOn, [string, string]> = {
  "all-pages": ["All pages", "همهٔ صفحه‌ها"],
  "first-page": ["First page only", "فقط صفحهٔ اول"],
  "last-page": ["Last page only", "فقط صفحهٔ آخر"],
};

/** The subject areas a band can print, each one resolved from data the application already holds. */
const PAGE_SETUP_SUBJECT_LABELS: Record<PageSetupBandSubject, [string, string]> = {
  none: ["— nothing —", "— هیچ —"],
  "project-name": ["Project name", "نام پروژه"],
  "project-id": ["Project ID", "شناسهٔ پروژه"],
  "layout-name": ["Layout name", "نام چیدمان"],
  "data-date": ["Data date", "تاریخ داده"],
  "baseline-name": ["Baseline name", "نام خط مبنا"],
  "user-name": ["User name", "نام کاربر"],
  "printed-date": ["Print date", "تاریخ چاپ"],
};

/** The band a tab shows when the stored contract has none: Help's controls, all at their start. */
function pageSetupBandOf(setup: PageSetup, kind: PageSetupBandKind): PageSetupBand {
  return setup[kind] ?? defaultPageSetupBand();
}

/**
 * One band tab. The section selects are all rendered and the ones past "Divide into section(s)" are
 * hidden and disabled by syncPageSetupReadouts, so raising the count reveals a control that already
 * exists rather than rebuilding the form under the user's hands.
 */
function pageSetupBandPanel(locale: string, kind: PageSetupBandKind, setup: PageSetup): string {
  const band = pageSetupBandOf(setup, kind);
  const side = kind === "header" ? "Header" : "Footer";
  const field = (name: string) => `pageSetup${side}${name}`;
  const define = t(locale, kind === "header" ? "Define Header" : "Define Footer", kind === "header" ? "تعریف سرنویس" : "تعریف پاورقی");
  const subjectSelects = PAGE_SETUP_SECTION_COUNTS.map((count) => {
    const selected = band.subjects[count - 1] ?? "none";
    const inside = band.sections >= count;
    return `<label class="cp-dialog-row cp-dialog-band-section" data-page-setup-band-section="${count}"${inside ? "" : ' hidden'}>
        <span>${define} ${count}</span>
        <select name="${field(`Subject${count}`)}" data-page-setup-band-subject aria-label="${esc(`${define} ${count}`)}"${inside ? "" : " disabled aria-disabled=\"true\""}>
          ${PAGE_SETUP_BAND_SUBJECTS.map((subject) => `<option value="${subject}"${selected === subject ? " selected" : ""}>${esc(t(locale, PAGE_SETUP_SUBJECT_LABELS[subject][0], PAGE_SETUP_SUBJECT_LABELS[subject][1]))}</option>`).join("")}
        </select>
      </label>`;
  }).join("");
  return `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, kind === "header" ? "Header" : "Footer", kind === "header" ? "سرنویس" : "پاورقی"))}</legend>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Divide into section(s)", "تقسیم به چند بخش"))}</span>
        <select name="${field("Sections")}" data-page-setup-band-sections aria-label="${esc(t(locale, "Divide into section(s)", "تقسیم به چند بخش"))}">
          ${PAGE_SETUP_SECTION_COUNTS.map((count) => `<option value="${count}"${band.sections === count ? " selected" : ""}>${count}</option>`).join("")}
        </select>
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Include on", "درج در"))}</span>
        <select name="${field("IncludeOn")}" data-page-setup-band-include aria-label="${esc(t(locale, "Include on", "درج در"))}">
          ${pageSetupIncludeOnOptions(kind).map((option) => `<option value="${option}"${band.includeOn === option ? " selected" : ""}>${esc(t(locale, PAGE_SETUP_INCLUDE_ON_LABELS[option][0], PAGE_SETUP_INCLUDE_ON_LABELS[option][1]))}</option>`).join("")}
        </select>
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Height (inches)", "ارتفاع (اینچ)"))}</span>
        <select name="${field("HeightIn")}" data-page-setup-band-height aria-label="${esc(t(locale, "Height (inches)", "ارتفاع (اینچ)"))}">
          ${pageSetupBandHeightOptions().map((value) => `<option value="${value}"${band.heightIn === value ? " selected" : ""}>${value}</option>`).join("")}
        </select>
      </label>
      <p class="cp-dialog-row cp-dialog-readout"><span>${esc(define)}</span>
        <output data-page-setup-band-subjects="${kind}">${esc(band.subjects.filter((subject) => subject !== "none").map((subject) => t(locale, PAGE_SETUP_SUBJECT_LABELS[subject][0], PAGE_SETUP_SUBJECT_LABELS[subject][1])).join(" · ") || t(locale, "nothing", "هیچ"))}</output>
      </p>
      ${subjectSelects}
      <label class="cp-dialog-row cp-dialog-inline-field"><span>${esc(t(locale, "Show Section Divider Lines", "نمایش خطوط جداساز بخش‌ها"))}</span>
        <input type="hidden" name="${field("Dividers")}" value="off" data-page-setup-band-dividers-hidden>
        <input type="checkbox" name="${field("Dividers")}" value="on" data-page-setup-band-dividers${band.dividerLines ? " checked" : ""}>
      </label>
      <p class="cp-dialog-row cp-dialog-readout"><span>${esc(t(locale, "Prints as", "چاپ به صورت"))}</span>
        <output data-page-setup-band-readout="${kind}">${esc(formatPageSetupBandReadout(kind, band, setup.margins))}</output>
      </p>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "The distance of this band from the edge of the paper is the Header and Footer field on the Margins tab. A band set to every page repeats on each sheet; one set to a single page is placed in the flow of the printed content.",
        "فاصلهٔ این نوار از لبهٔ کاغذ در همان فیلد Header و Footer روی زبانهٔ حاشیه‌ها ست. نواری که روی همهٔ صفحه‌ها تنظیم شود در هر برگ تکرار می‌شود و نوع تک‌صفحه‌ای در جریان محتوای چاپ‌شده جای می‌گیرد.",
      ))}</p>
    </fieldset>`;
}

/** The date types the Timescale bound selects offer. Help names only "the type of date or a custom
 * date" (`:33654-33658`) and never enumerates the types; these are the dates the corpus names for a
 * project. DOCUMENTED DIVERGENCE - see workspace-page-setup.ts. */
const PAGE_SETUP_DATE_KIND_LABELS: Record<PageSetupOptionsDateKind, [string, string]> = {
  "project-start": ["Project Start", "شروع پروژه"],
  "project-finish": ["Project Finish", "پایان پروژه"],
  "data-date": ["Data Date", "تاریخ داده"],
  custom: ["Custom date", "تاریخ دلخواه"],
};

/** The seven Print checkboxes, in Help's words (`:33660-33677`). */
const PAGE_SETUP_PRINT_LABELS: Record<PageSetupPrintKey, [string, string]> = {
  activityTable: ["Activity Table", "جدول فعالیت‌ها"],
  allColumns: ["All Columns", "همهٔ ستون‌ها"],
  gridLines: ["Grid Lines", "خطوط شبکه‌ای"],
  ganttChart: ["Gantt Chart", "نمودار گانت"],
  profile: ["Profile", "نمایه"],
  spreadsheet: ["Spreadsheet", "صفحه‌گسترده"],
  traceLogic: ["Trace Logic", "منطق رهگیری"],
};

/** The form field one print checkbox submits, matching what `readOptionsForm` reads. */
function pageSetupPrintFieldName(key: PageSetupPrintKey): string {
  return `pageSetupPrint${key[0].toUpperCase()}${key.slice(1)}`;
}

/**
 * One Timescale bound row: Help's "Click [icon] to select the type of date or a custom date"
 * (`:33654-33658`) is a type select plus the custom day itself. The custom field is rendered and
 * disabled by syncPageSetupReadouts until the type asks for it, so switching the type never rebuilds
 * the form under the user's hands.
 */
function pageSetupTimescaleRow(
  locale: string,
  side: "Start" | "Finish",
  bound: PageSetupOptions["timescaleStart"],
  enabled: boolean,
): string {
  const label = side === "Start"
    ? t(locale, "Timescale Start", "شروع مقیاس زمانی")
    : t(locale, "Timescale Finish", "پایان مقیاس زمانی");
  const kind = bound?.kind ?? "";
  const custom = kind === "custom";
  return `<label class="cp-dialog-row"><span>${esc(label)}</span>
        <select name="pageSetupTimescale${side}Kind" data-page-setup-timescale-kind="${side.toLowerCase()}" aria-label="${esc(label)}"${enabled ? "" : " disabled"}>
          <option value=""${kind === "" ? " selected" : ""}>${esc(t(locale, "(not set)", "— تنظیم‌نشده —"))}</option>
          ${PAGE_SETUP_OPTIONS_DATE_KINDS.map((value) => `<option value="${value}"${kind === value ? " selected" : ""}>${esc(t(locale, PAGE_SETUP_DATE_KIND_LABELS[value][0], PAGE_SETUP_DATE_KIND_LABELS[value][1]))}</option>`).join("")}
        </select>
      </label>
      <label class="cp-dialog-row cp-dialog-inline-field"><span>${esc(t(locale, "Custom date", "تاریخ دلخواه"))}</span>
        <input type="date" name="pageSetupTimescale${side}Date" data-page-setup-timescale-date="${side.toLowerCase()}" value="${custom && typeof bound?.date === "string" ? esc(bound.date) : ""}"${custom && enabled ? "" : " disabled"} aria-label="${esc(t(locale, "Custom date", "تاریخ دلخواه"))}">
      </label>`;
}

/**
 * The Options tab (Help `:33649-33682`). The three groups are the ones Help lists: the date range,
 * the seven Print checkboxes and the Page Settings pagination field. A checkbox the current view
 * does not make available is rendered disabled on BOTH of its inputs - the hidden "off" input a
 * checkbox needs to submit anything when unticked must not submit either, or a disabled control
 * would silently write the stored choice away. The availability note names the pane the checkbox is
 * waiting for, so the contract is on the tab rather than hidden in code.
 */
function pageSetupOptionsPanel(
  locale: string,
  setup: PageSetup,
  top: PageSetupTopLayout | null,
  bottom: PageSetupBottomLayout,
): string {
  const options = setup.options ?? {};
  const availability = pageSetupPrintAvailability(top, bottom);
  // The Timescale bounds ("date range … when you print window data or layouts", `:33650-33651`)
  // govern the printed timescale, so a view with no time-phased pane has nothing for them to bound.
  const timescaleAvailable = availability.ganttChart || availability.spreadsheet || availability.profile;
  const printRows = PAGE_SETUP_PRINT_KEYS.map((key) => {
    // The box shows the mark the print will actually use - the stored choice or the shipped one -
    // so an untouched tab opens on what it prints rather than on an empty-looking contract.
    const checked = options.print?.[key] ?? PAGE_SETUP_PRINT_DEFAULTS[key];
    const available = availability[key];
    const label = t(locale, PAGE_SETUP_PRINT_LABELS[key][0], PAGE_SETUP_PRINT_LABELS[key][1]);
    const name = pageSetupPrintFieldName(key);
    const state = checked ? " checked" : "";
    const note = available
      ? ""
      : ` <span class="cp-dialog-availability-note">${esc(t(locale, "not available in the current view", "در نمای فعلی در دسترس نیست"))}</span>`;
    return `<label class="cp-dialog-row cp-dialog-inline-field"${available ? "" : ' data-page-setup-print-unavailable="true"'}>
        <span>${esc(label)}${note}</span>
        <input type="hidden" name="${name}" value="off"${available ? "" : " disabled"}>
        <input type="checkbox" name="${name}" value="on"${state}${available ? "" : " disabled aria-disabled=\"true\""} aria-label="${esc(label)}">
      </label>`;
  }).join("");
  return `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Options", "گزینه‌ها"))}</legend>
      ${pageSetupTimescaleRow(locale, "Start", options.timescaleStart, timescaleAvailable)}
      ${pageSetupTimescaleRow(locale, "Finish", options.timescaleFinish, timescaleAvailable)}
      <p class="cp-dialog-row cp-dialog-readout"><span>${esc(t(locale, "Prints", "چاپ"))}</span>
        <output data-page-setup-options-readout data-full-text="${esc(t(locale, "the full timescale", "کل مقیاس زمانی"))}" data-on-text="${esc(t(locale, "on", "روشن"))}" data-off-text="${esc(t(locale, "off", "خاموش"))}" data-moved-none="${esc(t(locale, "shipped marks", "نشانه‌های پیش‌فرض"))}" data-breaks-on="${esc(t(locale, "a new page per group", "صفحهٔ تازه برای هر گروه"))}" data-breaks-off="${esc(t(locale, "no group breaks", "بدون شکست گروهی"))}">${esc(pageSetupOptionsReadout(locale, options))}</output>
      </p>
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Print", "چاپ"))}</legend>
      ${printRows}
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Page Settings", "تنظیمات صفحه"))}</legend>
      <label class="cp-dialog-row cp-dialog-inline-field"><span>${esc(t(locale, "Break Page Every Group", "شکست صفحه در هر گروه"))}</span>
        <input type="hidden" name="pageSetupBreakPageEveryGroup" value="off" data-page-setup-break-hidden>
        <input type="checkbox" name="pageSetupBreakPageEveryGroup" value="on" data-page-setup-break${options.breakPageEveryGroup ? " checked" : ""}>
      </label>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "Help disables this field when the layout has page breaks defined by a grouping band. CUBI's grouping model has no page-break property, so the field is always enabled here.",
        "راهنما این فیلد را هنگامی که چیدمان با نوار گروه‌بندی دارای شکست صفحه باشد غیرفعال می‌کند. مدل گروه‌بندی CUBI ویژگی شکست صفحه ندارد، بنابراین این فیلد همیشه فعال است.",
      ))}</p>
    </fieldset>`;
}

/** The one line that says what the Options tab will print, following the controls as they stand. */
function pageSetupOptionsReadout(locale: string, options: PageSetupOptions): string {
  const bound = (value: PageSetupOptions["timescaleStart"]): string => {
    if (!value) return t(locale, "the full timescale", "کل مقیاس زمانی");
    const kindLabel = t(locale, PAGE_SETUP_DATE_KIND_LABELS[value.kind][0], PAGE_SETUP_DATE_KIND_LABELS[value.kind][1]);
    return value.kind === "custom" && value.date ? `${kindLabel} (${value.date})` : kindLabel;
  };
  const moved = PAGE_SETUP_PRINT_KEYS.filter((key) => {
    const value = options.print?.[key];
    return typeof value === "boolean" && value !== PAGE_SETUP_PRINT_DEFAULTS[key];
  });
  const printPart = moved.length
    ? moved.map((key) => `${t(locale, PAGE_SETUP_PRINT_LABELS[key][0], PAGE_SETUP_PRINT_LABELS[key][1])}: ${options.print?.[key] ? t(locale, "on", "روشن") : t(locale, "off", "خاموش")}`).join(" · ")
    : t(locale, "shipped marks", "نشانه‌های پیش‌فرض");
  const breaks = options.breakPageEveryGroup
    ? t(locale, "a new page per group", "صفحهٔ تازه برای هر گروه")
    : t(locale, "no group breaks", "بدون شکست گروهی");
  return `${bound(options.timescaleStart)} → ${bound(options.timescaleFinish)} · ${printPart} · ${breaks}`;
}

/**
 * Where a band strip sits inside the Margins tab's sample. The sample is a scaled sheet, so the
 * geometry the model reports in millimetres becomes the same percentage insets the printed area uses,
 * anchored to the edge the band belongs to. Null means the band prints nothing, so no strip is drawn.
 */
function pageSetupSampleBandBox(
  kind: PageSetupBandKind,
  band: PageSetupBand,
  setup: PageSetup,
  paper: { widthMm: number; heightMm: number },
): { edge: "top" | "bottom"; edgePct: number; heightPct: number; placement: "repeat" | "flow"; overlaps: boolean } | null {
  if (!pageSetupBandHasContent(band) || paper.heightMm <= 0) return null;
  const geometry = pageSetupBandGeometry(kind, band, setup.margins);
  if (!geometry) return null;
  const pct = (mm: number) => Math.round(Math.min(100, Math.max(0, (mm / paper.heightMm) * 100)) * 100) / 100;
  return {
    edge: kind === "header" ? "top" : "bottom",
    edgePct: kind === "header" ? pct(geometry.startMm) : pct(paper.heightMm - geometry.endMm),
    heightPct: pct(geometry.endMm - geometry.startMm),
    placement: band.includeOn === "all-pages" ? "repeat" : "flow",
    overlaps: geometry.overlaps,
  };
}

/** The markup a sample strip carries for that box, shared by the rendered dialog and the live sync. */
function pageSetupSampleBandAttributes(box: ReturnType<typeof pageSetupSampleBandBox>): string {
  if (!box) return " hidden";
  return ` style="${box.edge}:${box.edgePct}%;height:${box.heightPct}%" data-page-setup-band-placement="${box.placement}"${box.overlaps ? ' data-page-setup-band-overlaps="true"' : ""}`;
}

/**
 * Page Setup, Margins tab: Help's "Sample: Shows how the selected margins will appear on the
 * printed page" (pages.txt:33109) is geometry, not a picture, so the inset of the printed area is
 * the margin as a share of the sheet it is measured against. Clamped so an extreme margin cannot
 * collapse the sample into nothing.
 */
export function pageSampleInset(marginMm: number, paperMm: number): number {
  if (!Number.isFinite(marginMm) || !Number.isFinite(paperMm) || paperMm <= 0) return 0;
  return Math.round(Math.min(45, Math.max(0, (marginMm / paperMm) * 100)) * 100) / 100;
}

/** What the sample is saying in one line: the sheet, and the area the page leaves for content. */
export function pageSampleLabel(setup: PageSetup): string {
  const page = paperSizeDimensions(setup.size, setup.orientation);
  if (!page) return "—";
  const printedWidth = Math.max(0, page.widthMm - setup.margins.left - setup.margins.right);
  const printedHeight = Math.max(0, page.heightMm - setup.margins.top - setup.margins.bottom);
  const mm = (value: number) => `${Math.round(value * 10) / 10} mm`;
  return `${mm(page.widthMm)} × ${mm(page.heightMm)} · ${mm(printedWidth)} × ${mm(printedHeight)}`;
}

/**
 * Page Setup tabs (Help p.111, pages.txt:33748-33753). Switching a tab is display only - every
 * field submits whichever tab is showing - so Apply from the Margins tab still stores the scaling
 * the Page tab carries, and the dialog reopens on the tab the user was working on.
 */
export function syncPageSetupTab(dialog: HTMLElement | null, tab: PageSetupTab): void {
  if (!dialog || !isPageSetupTab(tab)) return;
  dialog.querySelectorAll<HTMLElement>("[data-page-setup-panel]").forEach((panel) => {
    const name = panel.getAttribute("data-page-setup-panel");
    if (name === tab) panel.removeAttribute("hidden");
    else panel.setAttribute("hidden", "");
  });
  dialog.querySelectorAll<HTMLElement>("[data-page-setup-tab]").forEach((button) => {
    const name = button.getAttribute("data-page-setup-tab");
    const active = name === tab;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", active ? "true" : "false");
  });
  const field = dialog.querySelector<HTMLInputElement>('input[name="pageSetupTab"]');
  if (field) field.value = tab;
}

/**
 * The Page tab's live read-outs. Help lists Width and Height as things the dialog "displays" for
 * the selected paper (pages.txt:33782-33783), and the Margins tab shows its sample the same way, so
 * both follow the controls as they stand rather than the last stored contract - the user sees what
 * a sheet of that size with those margins would do before pressing Apply. Only the selected scaling
 * mode's number fields stay enabled, because a field the page would ignore cannot be left editable.
 */
export function syncPageSetupReadouts(dialog: HTMLElement | null): void {
  if (!dialog) return;
  const select = <T extends string>(name: string, allowed: readonly T[], fallback: T): T => {
    const control = dialog.querySelector<HTMLSelectElement>(`select[name="${name}"]`);
    const value = control?.value;
    return value && (allowed as readonly string[]).includes(value) ? (value as T) : fallback;
  };
  const number = (name: string, fallback: number): number => {
    const control = dialog.querySelector<HTMLInputElement>(`input[name="${name}"]`);
    const parsed = Number(String(control?.value ?? "").trim());
    return Number.isFinite(parsed) ? parsed : fallback;
  };
  const size = select("pageSetupSize", PAGE_SETUP_SIZES, DEFAULT_PAGE_SETUP.size);
  const orientation = select("pageSetupOrientation", PAGE_SETUP_ORIENTATIONS, DEFAULT_PAGE_SETUP.orientation);
  const page = paperSizeDimensions(size, orientation) ?? { widthMm: 0, heightMm: 0 };
  const widthOut = dialog.querySelector<HTMLElement>("[data-page-setup-paper-width]");
  if (widthOut) widthOut.textContent = `${page.widthMm} mm`;
  const heightOut = dialog.querySelector<HTMLElement>("[data-page-setup-paper-height]");
  if (heightOut) heightOut.textContent = `${page.heightMm} mm`;

  const checked = dialog.querySelector<HTMLInputElement>('input[name="pageSetupScalingMode"]:checked');
  const modeValue = checked?.value;
  const mode: PageSetupScalingMode = modeValue && (PAGE_SETUP_SCALING_MODES as readonly string[]).includes(modeValue)
    ? (modeValue as PageSetupScalingMode)
    : DEFAULT_PAGE_SETUP.scaling.mode;
  dialog.querySelectorAll<HTMLElement>("[data-page-setup-scaling]").forEach((group) => {
    const active = group.getAttribute("data-page-setup-scaling") === mode;
    group.setAttribute("aria-disabled", active ? "false" : "true");
    group.querySelectorAll<HTMLInputElement>("input[type=number]").forEach((field) => {
      field.disabled = !active;
    });
  });
  const bounded = (value: number, limits: { min: number; max: number }) => {
    const rounded = Math.round(value);
    return Math.min(limits.max, Math.max(limits.min, Number.isFinite(rounded) ? rounded : limits.min));
  };
  const scaling: PageSetupScaling = mode === "fit-pages"
    ? {
        mode,
        wide: bounded(number("pageSetupFitWide", PAGE_SETUP_PAGE_LIMITS.min), PAGE_SETUP_PAGE_LIMITS),
        tall: bounded(number("pageSetupFitTall", PAGE_SETUP_PAGE_LIMITS.min), PAGE_SETUP_PAGE_LIMITS),
      }
    : mode === "fit-timescale"
      ? { mode, wide: bounded(number("pageSetupFitTimescaleWide", PAGE_SETUP_PAGE_LIMITS.min), PAGE_SETUP_PAGE_LIMITS) }
      : { mode: "percent", percent: bounded(number("pageSetupScalingPercent", 100), PAGE_SETUP_PERCENT_LIMITS) };
  const scalingOut = dialog.querySelector<HTMLElement>("[data-page-setup-scaling-value]");
  if (scalingOut) scalingOut.textContent = formatPageSetupScalingLabel(scaling);

  const margins = {
    top: number("pageSetupMarginTop", DEFAULT_PAGE_SETUP.margins.top),
    right: number("pageSetupMarginRight", DEFAULT_PAGE_SETUP.margins.right),
    bottom: number("pageSetupMarginBottom", DEFAULT_PAGE_SETUP.margins.bottom),
    left: number("pageSetupMarginLeft", DEFAULT_PAGE_SETUP.margins.left),
  };
  const sample = dialog.querySelector<HTMLElement>("[data-page-setup-sample]");
  if (sample) sample.style.setProperty("--cp-page-sample-ratio", `${page.widthMm}/${page.heightMm}`);
  const area = dialog.querySelector<HTMLElement>("[data-page-setup-sample-text]");
  if (area) {
    area.style.top = `${pageSampleInset(margins.top, page.heightMm)}%`;
    area.style.right = `${pageSampleInset(margins.right, page.widthMm)}%`;
    area.style.bottom = `${pageSampleInset(margins.bottom, page.heightMm)}%`;
    area.style.left = `${pageSampleInset(margins.left, page.widthMm)}%`;
  }
  const label = dialog.querySelector<HTMLElement>("[data-page-setup-sample-label]");
  if (label) label.textContent = pageSampleLabel({ size, orientation, margins, scaling });
  // CB-30: the Header/Footer tabs and the Margins tab's two band distances. Same rule as the margins
  // above - the read-outs, the revealed subject selects and the sample strips follow the live
  // controls, so what the user sees is the band the print pass would write before Apply is pressed.
  const bandState = (kind: PageSetupBandKind): PageSetupBand => {
    const side = kind === "header" ? "Header" : "Footer";
    const base = defaultPageSetupBand();
    const option = (name: string, allowed: readonly string[], fallback: string) => {
      const value = dialog.querySelector<HTMLSelectElement>(`select[name="pageSetup${side}${name}"]`)?.value;
      return value && allowed.includes(value) ? value : fallback;
    };
    const sectionsNumber = Number(option("Sections", PAGE_SETUP_SECTION_COUNTS.map(String), String(base.sections)));
    const sections = (PAGE_SETUP_SECTION_COUNTS as readonly number[]).includes(sectionsNumber)
      ? (sectionsNumber as PageSetupSectionCount)
      : base.sections;
    const includeOn = option("IncludeOn", pageSetupIncludeOnOptions(kind), base.includeOn) as PageSetupIncludeOn;
    const heightNumber = Number(option("HeightIn", pageSetupBandHeightOptions().map(String), String(base.heightIn)));
    const heightIn = pageSetupBandHeightOptions().includes(heightNumber) ? heightNumber : base.heightIn;
    const subjects: PageSetupBandSubject[] = [];
    for (let index = 1; index <= sections; index += 1) {
      subjects.push(option(`Subject${index}`, PAGE_SETUP_BAND_SUBJECTS, "none") as PageSetupBandSubject);
    }
    const divider = dialog.querySelector<HTMLInputElement>("[data-page-setup-band-dividers]");
    const offsetRaw = number(`pageSetup${side}OffsetMm`, base.offsetMm);
    const offsetMm = Number.isInteger(offsetRaw) && offsetRaw >= PAGE_SETUP_MARGIN_LIMITS.min && offsetRaw <= PAGE_SETUP_MARGIN_LIMITS.max
      ? offsetRaw
      : base.offsetMm;
    return {
      sections,
      includeOn,
      heightIn,
      subjects,
      dividerLines: divider ? divider.checked : base.dividerLines,
      offsetMm,
    };
  };
  const sampleSetup: PageSetup = { size, orientation, margins, scaling };
  for (const kind of PAGE_SETUP_BANDS) {
    const band = bandState(kind);
    const side = kind === "header" ? "Header" : "Footer";
    dialog.querySelectorAll<HTMLElement>(`[data-page-setup-band-section]`).forEach((row) => {
      if (!row.closest(`[data-page-setup-panel="${kind}"]`)) return;
      const count = Number(row.getAttribute("data-page-setup-band-section"));
      const inside = Number.isFinite(count) && count <= band.sections;
      if (inside) row.removeAttribute("hidden");
      else row.setAttribute("hidden", "");
      row.querySelectorAll<HTMLSelectElement>("select").forEach((control) => {
        control.disabled = !inside;
        control.setAttribute("aria-disabled", inside ? "false" : "true");
      });
    });
    const subjectsOut = dialog.querySelector<HTMLElement>(`[data-page-setup-band-subjects="${kind}"]`);
    if (subjectsOut) {
      // The names come out of the live selects, so the read-out is in the language the dialog was
      // rendered in without this function being told what that language is.
      const named: string[] = [];
      for (let index = 1; index <= band.sections; index += 1) {
        const subject = band.subjects[index - 1] ?? "none";
        const control = dialog.querySelector<HTMLSelectElement>(`select[name="pageSetup${side}Subject${index}"]`);
        let text = "";
        const options = control?.options;
        for (let position = 0; options && position < options.length; position += 1) {
          if (options[position]?.value === subject) text = (options[position]?.textContent ?? "").trim();
        }
        named.push(text || subject);
      }
      const chosen = band.subjects.filter((subject) => subject !== "none");
      subjectsOut.textContent = chosen.length ? named.join(" · ") : (named[0] ?? "—");
    }
    const bandOut = dialog.querySelector<HTMLElement>(`[data-page-setup-band-readout="${kind}"]`);
    if (bandOut) bandOut.textContent = formatPageSetupBandReadout(kind, band, margins);
    const strip = dialog.querySelector<HTMLElement>(`[data-page-setup-sample-band="${kind}"]`);
    if (strip) {
      const box = pageSetupSampleBandBox(kind, band, sampleSetup, page);
      if (box) {
        strip.removeAttribute("hidden");
        strip.setAttribute("style", `${box.edge}:${box.edgePct}%;height:${box.heightPct}%`);
        strip.setAttribute("data-page-setup-band-placement", box.placement);
        if (box.overlaps) strip.setAttribute("data-page-setup-band-overlaps", "true");
        else strip.removeAttribute("data-page-setup-band-overlaps");
      } else {
        strip.setAttribute("hidden", "");
        strip.removeAttribute("style");
        strip.removeAttribute("data-page-setup-band-placement");
        strip.removeAttribute("data-page-setup-band-overlaps");
      }
    }
  }
  // The Options tab follows its controls the same way: the custom date is editable only when the
  // type asks for one, and the read-out is assembled from the live selects and checkboxes so it
  // cannot drift from the form the reader will write. The words it joins come from the rendered
  // output element's data attributes, so it stays in the language the dialog opened in.
  for (const side of ["start", "finish"] as const) {
    const kindControl = dialog.querySelector<HTMLSelectElement>(`select[data-page-setup-timescale-kind="${side}"]`);
    const dateControl = dialog.querySelector<HTMLInputElement>(`input[data-page-setup-timescale-date="${side}"]`);
    if (kindControl && dateControl) {
      const custom = kindControl.value === "custom";
      dateControl.disabled = !custom;
      dateControl.setAttribute("aria-disabled", custom ? "false" : "true");
    }
  }
  const optionsOut = dialog.querySelector<HTMLElement>("[data-page-setup-options-readout]");
  if (optionsOut) {
    const boundText = (side: "start" | "finish"): string => {
      const kindControl = dialog.querySelector<HTMLSelectElement>(`select[data-page-setup-timescale-kind="${side}"]`);
      if (!kindControl || !kindControl.value) return optionsOut.getAttribute("data-full-text") ?? "";
      const selected = kindControl.selectedOptions[0]?.textContent?.trim() ?? kindControl.value;
      if (kindControl.value !== "custom") return selected;
      const dateControl = dialog.querySelector<HTMLInputElement>(`input[data-page-setup-timescale-date="${side}"]`);
      const day = dateControl?.value.trim() ?? "";
      return day ? `${selected} (${day})` : selected;
    };
    const onText = optionsOut.getAttribute("data-on-text") ?? "on";
    const offText = optionsOut.getAttribute("data-off-text") ?? "off";
    const movedParts: string[] = [];
    for (const key of PAGE_SETUP_PRINT_KEYS) {
      const box = dialog.querySelector<HTMLInputElement>(`input[type="checkbox"][name="${pageSetupPrintFieldName(key)}"]`);
      if (!box) continue;
      const checked = box.checked;
      if (checked === PAGE_SETUP_PRINT_DEFAULTS[key]) continue;
      const labelRow = box.closest("label");
      const labelText = (labelRow?.querySelector("span")?.firstChild?.textContent ?? key).trim();
      movedParts.push(`${labelText}: ${checked ? onText : offText}`);
    }
    const printPart = movedParts.length
      ? movedParts.join(" · ")
      : (optionsOut.getAttribute("data-moved-none") ?? "");
    const breakBox = dialog.querySelector<HTMLInputElement>('input[type="checkbox"][name="pageSetupBreakPageEveryGroup"]');
    const breaks = breakBox?.checked
      ? (optionsOut.getAttribute("data-breaks-on") ?? "")
      : (optionsOut.getAttribute("data-breaks-off") ?? "");
    optionsOut.textContent = `${boundText("start")} → ${boundText("finish")} · ${printPart} · ${breaks}`;
  }
  // The one line that says what pressing the browser's print button would do, on the tab the user
  // is standing on. It is the same string the helper defines, rendered rather than kept unused, so
  // a read-out cannot drift from the contract the form writes: both come from this function.
  const contractOut = dialog.querySelector<HTMLElement>("[data-page-setup-contract]");
  if (contractOut) contractOut.textContent = formatPageSetupLabel({ size, orientation, margins, scaling });
  // The tab field carries no behaviour, but a document reload hands a named control back holding
  // whatever the browser remembered (CB-22's class), so it is re-pointed at the panel that is
  // actually showing. The dialog reopens on the tab the host stored, and the field follows it.
  const shown = dialog.querySelector<HTMLElement>("[data-page-setup-panel]:not([hidden])");
  const shownTab = shown?.getAttribute("data-page-setup-panel");
  if (isPageSetupTab(shownTab)) syncPageSetupTab(dialog, shownTab);
}

/** Help's Page Setup footer: OK, Cancel, Apply ("see your selections without closing"), Default, Help. */
function pageSetupFooter(locale: string): string {
  return `<div class="cp-dialog-buttons">
    <button type="submit" class="cp-dialog-primary" data-dialog-ok>${esc(t(locale, "OK", "تأیید"))}</button>
    <button type="button" data-dialog-cancel>${esc(t(locale, "Cancel", "لغو"))}</button>
    <button type="submit" data-dialog-apply data-page-setup-apply>${esc(t(locale, "Apply", "اعمال"))}</button>
    <button type="button" data-dialog-default>${esc(t(locale, "Default", "پیش‌فرض"))}</button>
    <button type="button" data-dialog-help title="${esc(t(locale, "Keyboard help", "راهنمای کلیدها"))}">${esc(t(locale, "Help", "راهنما"))}</button>
  </div>`;
}

/**
 * Tools > Report Wizard, Help v26 Reporting Guide p.7 and the p.73 Tools row.
 *
 * The wizard authors a `p6-report-api.v1` definition: one subject, an ordered
 * subset of that subject's fields, and the parameters it binds. Every option it
 * lists is parsed from the report catalogue, so a field the server does not
 * declare cannot be chosen here. What the guide promises but the definition
 * contract cannot carry is stated in the "Not offered" block instead of being
 * rendered as a control that would silently do nothing.
 */
export function reportWizardDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.reportWizard;
  const draft = state?.draft ?? defaultReportWizardDraft();
  const step = state?.step ?? draft.step;
  const catalogue = state?.catalogue ?? null;
  const fields = reportWizardFields(catalogue, draft.subject);
  const parameters = reportWizardCatalogueParameters(catalogue, draft.subject);
  const steps = REPORT_WIZARD_STEPS.map((entry) => `<button type="button" role="tab" class="cp-dialog-tab${entry.id === step ? " is-active" : ""}" data-report-wizard-step="${entry.id}" aria-selected="${entry.id === step ? "true" : "false"}">${esc(t(locale, entry.label.en, entry.label.fa))}</button>`).join("");
  const subjectOptions = catalogue
    ? catalogue.subjects
        .map((entry) => `<option value="${esc(entry.subject)}"${draft.subject === entry.subject ? " selected" : ""}>${esc(entry.label)}</option>`)
        .join("")
    : "";
  const reportOptions = (state?.reports ?? [])
    .map((entry) => `<option value="${esc(entry.reportId)}"${draft.modifyReportId === entry.reportId ? " selected" : ""}>${esc(`${entry.name} · ${entry.reportId}`)}</option>`)
    .join("");
  const availableRows = fields
    .filter((field) => !draft.columns.includes(field.key))
    .map(
      (field) => `<li class="cp-wizard-field" data-report-wizard-available="${esc(field.key)}">
        <span>${esc(field.label)}</span><code>${esc(field.key)}</code>
        <button type="button" data-report-wizard-edit="add" data-report-wizard-column="${esc(field.key)}">${esc(t(locale, "Add", "افزودن"))}</button>
      </li>`,
    )
    .join("");
  const chosenRows = draft.columns
    .map(
      (key, index) => `<li class="cp-wizard-field is-chosen" data-report-wizard-chosen="${esc(key)}">
        <span>${esc(fields.find((field) => field.key === key)?.label ?? key)}</span><code>${esc(key)}</code>
        <span class="cp-wizard-order">${index + 1}</span>
        <button type="button" data-report-wizard-edit="up" data-report-wizard-column="${esc(key)}"${index === 0 ? " disabled" : ""} aria-label="${esc(t(locale, "Move up", "جابجایی به بالا"))}">▲</button>
        <button type="button" data-report-wizard-edit="down" data-report-wizard-column="${esc(key)}"${index === draft.columns.length - 1 ? " disabled" : ""} aria-label="${esc(t(locale, "Move down", "جابجایی به پایین"))}">▼</button>
        <button type="button" data-report-wizard-edit="remove" data-report-wizard-column="${esc(key)}">${esc(t(locale, "Remove", "حذف"))}</button>
      </li>`,
    )
    .join("");
  const bindingRows = parameters
    .map((spec) => {
      const binding = draft.bindings.find((entry) => entry.key === spec.key);
      const value = binding?.defaultValue ?? "";
      const required = binding?.required === true;
      const input =
        spec.choices.length > 0
          ? `<select name="reportWizardParam${esc(spec.key)}">${[`<option value=""${value ? "" : " selected"}>${esc(t(locale, "No filter", "بدون پالایش"))}</option>`, ...spec.choices.map((choice) => `<option value="${esc(choice)}"${choice === value ? " selected" : ""}>${esc(choice)}</option>`)].join("")}</select>`
          : spec.dataType === "date"
            ? `<input type="date" name="reportWizardParam${esc(spec.key)}" value="${esc(value)}">`
            : spec.dataType === "integer"
              ? `<input type="number" step="1" name="reportWizardParam${esc(spec.key)}" value="${esc(value)}">`
              : spec.dataType === "boolean"
                ? `<select name="reportWizardParam${esc(spec.key)}"><option value=""${value ? "" : " selected"}>${esc(t(locale, "No filter", "بدون پالایش"))}</option>${["true", "false"].map((choice) => `<option value="${choice}"${choice === value ? " selected" : ""}>${esc(t(locale, choice === "true" ? "Yes" : "No", choice === "true" ? "بله" : "خیر"))}</option>`).join("")}</select>`
                : `<input type="text" name="reportWizardParam${esc(spec.key)}" value="${esc(value)}">`;
      return `<div class="cp-dialog-row cp-wizard-binding" data-report-wizard-binding="${esc(spec.key)}" data-type="${esc(spec.dataType)}">
        <label class="cp-dialog-row"><span>${esc(spec.label)}</span>${input}</label>
        <label class="cp-dialog-check"><input type="checkbox" name="reportWizardParamRequired${esc(spec.key)}" value="1"${required ? " checked" : ""}> ${esc(t(locale, "Ask at run time", "پرسش هنگام اجرا"))}</label>
      </div>`;
    })
    .join("");
  const preview = state?.preview ?? null;
  const runHeaders = preview?.kind === "run"
    ? preview.columns.map((column) => `<th>${esc(fields.find((field) => field.key === column)?.label ?? column)}</th>`).join("")
    : "";
  const runBody = preview?.kind === "run"
    ? preview.rows
        .slice(0, 25)
        .map((row) => {
          const cells = preview.columns
            .map((column) => {
              const value = row[column];
              return `<td>${esc(value === null || value === undefined ? "" : String(value))}</td>`;
            })
            .join("");
          return `<tr>${cells}</tr>`;
        })
        .join("")
    : "";
  const previewBody =
    preview?.kind === "run"
      ? `<table class="cp-dialog-table" data-report-wizard-run><thead><tr>${runHeaders}</tr></thead><tbody>${runBody}</tbody></table><p class="cp-dialog-note" data-report-wizard-run-count>${esc(t(locale, `${preview.rowCount} rows from run ${preview.runId} on report revision ${preview.revision}.`, `${preview.rowCount} سطر از اجرای ${preview.runId} در بازنگری ${preview.revision} گزارش.`))}</p>`
      : preview?.kind === "definition"
        ? `<ul class="cp-wizard-definition" data-report-wizard-definition>${preview.lines.map((line) => `<li>${esc(line)}</li>`).join("")}</ul>`
        : `<p class="cp-dialog-note" data-report-wizard-definition>${esc(t(locale, "No preview yet. Run reads the stored rows of a saved report; the definition read-back appears here as you choose fields.", "هنوز پیش‌نمایشی نیست. «اجرا» سطور ذخیره‌شدهٔ یک گزارش ذخیره‌شده را می‌خواند؛ خوانش تعریف هنگام انتخاب فیلدها اینجا می‌آید."))}</p>`;
  const canRun = Boolean(draft.modifyReportId ?? draft.reportId) && (state?.reports ?? []).some((entry) => entry.reportId === (draft.modifyReportId ?? draft.reportId));
  const panel = (id: ReportWizardStep, body: string) => `<div class="cp-dialog-tabpanel" data-report-wizard-panel="${id}"${id === step ? "" : " hidden"}>${body}</div>`;
  const noCatalogue = catalogue
    ? ""
    : `<p class="cp-dialog-error" data-report-wizard-error>${esc(state?.error ?? t(locale, "The report catalogue is not loaded yet, so no subject or field can be offered.", "فرهنگ گزارش هنوز بارگذاری نشده، بنابراین موضوع یا فیلدی قابل ارائه نیست."))}</p>`;
  const footer = `<div class="cp-dialog-buttons">
      <button type="button" data-report-wizard-goto="prev"${step === "subject" ? " disabled" : ""}>${esc(t(locale, "Back", "عقب"))}</button>
      <button type="button" data-report-wizard-goto="next"${step === "finish" ? " disabled" : ""}>${esc(t(locale, "Next", "بعد"))}</button>
      <button type="submit" class="cp-dialog-primary" name="reportWizardAction" value="finish" data-report-wizard-finish${catalogue ? "" : " disabled aria-disabled=\"true\""}>${esc(t(locale, "Finish", "پایان"))}</button>
      <button type="submit" name="reportWizardAction" value="run" data-report-wizard-run-submit${canRun && !state?.busy ? "" : " disabled aria-disabled=\"true\""}>${esc(t(locale, "Run", "اجرا"))}</button>
      <button type="button" data-dialog-cancel>${esc(t(locale, "Cancel", "لغو"))}</button>
      <button type="button" data-dialog-help title="${esc(t(locale, "Keyboard help", "راهنمای کلیدها"))}">${esc(t(locale, "Help", "راهنما"))}</button>
    </div>`;
  return shell(
    locale,
    "report-wizard",
    t(locale, "Report Wizard", "جادوگر گزارش"),
    `<input type="hidden" name="reportWizardStep" value="${esc(step)}">
      <input type="hidden" name="reportWizardColumns" value="${esc(draft.columns.join(","))}">
      <input type="hidden" name="reportWizardModify" value="${esc(draft.modifyReportId ?? "")}">
      <input type="hidden" name="reportWizardRevision" value="${draft.modifyRevision ?? ""}">
      ${noCatalogue}
      <div class="cp-dialog-tabs" role="tablist">${steps}</div>
      ${panel(
        "subject",
        `<fieldset class="cp-dialog-group">
          <legend>${esc(t(locale, "Subject area", "حوزهٔ موضوعی"))}</legend>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Subject", "موضوع"))}</span>
            <select name="reportWizardSubject"${catalogue ? "" : " disabled"}>${subjectOptions}</select>
          </label>
          <p class="cp-dialog-note">${esc(t(locale, "The list is the report catalogue the server declares; a subject not served here is not offered.", "این فهرست همان فرهنگ گزارش‌های سرور است؛ موضوعی که سرویس نشود اینجا ارائه نمی‌شود."))}</p>
        </fieldset>
        <fieldset class="cp-dialog-group">
          <legend>${esc(t(locale, "Modify an existing report", "تغییر یک گزارش موجود"))}</legend>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Report", "گزارش"))}</span>
            <select name="reportWizardTarget"${(state?.reports ?? []).length ? "" : " disabled"}><option value="">${esc(t(locale, "Create a new report", "ایجاد گزارش جدید"))}</option>${reportOptions}</select>
          </label>
          <button type="submit" name="reportWizardAction" value="modify"${(state?.reports ?? []).length ? "" : " disabled aria-disabled=\"true\""}>${esc(t(locale, "Load", "بارگذاری"))}</button>
          <p class="cp-dialog-note">${esc(t(locale, "Only reports stored in this project are listed, and loading one keeps its revision so a concurrent edit is not overwritten.", "فقط گزارش‌های ذخیره‌شده در این پروژه فهرست می‌شوند و بارگذاری، بازنگری را نگه می‌دارد تا ویرایش هم‌زمان بازنویسی نشود."))}</p>
        </fieldset>`,
      )}
      ${panel(
        "fields",
        `<p class="cp-dialog-note">${esc(t(locale, "The order on the right is the order the report prints in; Finish refuses an empty column list, exactly as the server does.", "ترتیب سمت راست همان ترتیب چاپ گزارش است؛ «پایان» فهرست ستون خالی را رد می‌کند، دقیقاً مانند سرور."))}</p>
          <div class="cp-wizard-columns">
            <section>
              <h3>${esc(t(locale, "Available fields", "فیلدهای موجود"))}</h3>
              <ul class="cp-wizard-list">${availableRows || `<li class="cp-wizard-empty">${esc(t(locale, "Nothing left to add.", "چیزی برای افزودن نمانده."))}</li>`}</ul>
              <button type="button" data-report-wizard-edit="all"${fields.length ? "" : " disabled"}>${esc(t(locale, "Add all", "افزودن همه"))}</button>
            </section>
            <section>
              <h3>${esc(t(locale, "Report columns", "ستون‌های گزارش"))}</h3>
              <ol class="cp-wizard-list">${chosenRows || `<li class="cp-wizard-empty">${esc(t(locale, "No column chosen yet.", "هنوز ستونی انتخاب نشده."))}</li>`}</ol>
              <button type="button" data-report-wizard-edit="none"${draft.columns.length ? "" : " disabled"}>${esc(t(locale, "Remove all", "حذف همه"))}</button>
            </section>
          </div>`,
      )}
      ${panel(
        "filter",
        `<p class="cp-dialog-note">${esc(t(locale, "A bound parameter filters the stored rows at run time. Leaving it on “No filter” stores no binding at all.", "پارامتر بسته‌شده هنگام اجرا سطور ذخیره‌شده را پالایش می‌کند؛ «بدون پالایش» هیچ بسته‌ای ذخیره نمی‌کند."))}</p>
          ${bindingRows || `<p class="cp-dialog-note">${esc(t(locale, "This subject declares no parameters, so there is nothing to filter.", "این موضوع پارامتری اعلام نکرده، پس چیزی برای پالایش نیست."))}</p>`}`,
      )}
      ${panel(
        "finish",
        `<fieldset class="cp-dialog-group">
          <legend>${esc(t(locale, "Report", "گزارش"))}</legend>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Report ID", "شناسهٔ گزارش"))}</span>
            <input type="text" name="reportWizardId" value="${esc(draft.reportId)}" maxlength="64"${draft.modifyReportId ? " readonly" : ""}>
          </label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Title", "عنوان"))}</span>
            <input type="text" name="reportWizardName" value="${esc(draft.name)}" maxlength="200">
          </label>
          <label class="cp-dialog-row"><span>${esc(t(locale, "Description", "توضیح"))}</span>
            <input type="text" name="reportWizardDescription" value="${esc(draft.description)}" maxlength="500">
          </label>
        </fieldset>
        <fieldset class="cp-dialog-group">
          <legend>${esc(t(locale, "Preview", "پیش‌نمایش"))}</legend>
          ${state?.error ? `<p class="cp-dialog-error" data-report-wizard-error>${esc(state.error)}</p>` : ""}
          ${previewBody}
          ${state?.busy ? `<p class="cp-dialog-note" data-report-wizard-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}
        </fieldset>
        <fieldset class="cp-dialog-group">
          <legend>${esc(t(locale, "Not offered", "ارائه نمی‌شود"))}</legend>
          ${REPORT_WIZARD_UNEVALUATED.map((entry) => `<p class="cp-dialog-note">${esc(t(locale, entry.en, entry.fa))}</p>`).join("")}
        </fieldset>`,
      )}`,
    false,
    footer,
  );
}

/** Moves the wizard between its prompts without a server round-trip. */
export function syncReportWizardStep(dialog: HTMLElement | null, step: ReportWizardStep): void {
  if (!dialog || !isReportWizardStep(step)) return;
  dialog.querySelectorAll<HTMLElement>("[data-report-wizard-panel]").forEach((panel) => {
    const name = panel.getAttribute("data-report-wizard-panel");
    if (name === step) panel.removeAttribute("hidden");
    else panel.setAttribute("hidden", "");
  });
  dialog.querySelectorAll<HTMLElement>("[data-report-wizard-step]").forEach((button) => {
    const name = button.getAttribute("data-report-wizard-step");
    const active = name === step;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", active ? "true" : "false");
  });
  const field = dialog.querySelector<HTMLInputElement>('input[name="reportWizardStep"]');
  if (field) field.value = step;
  const back = dialog.querySelector<HTMLButtonElement>('[data-report-wizard-goto="prev"]');
  const next = dialog.querySelector<HTMLButtonElement>('[data-report-wizard-goto="next"]');
  if (back) back.disabled = step === "subject";
  if (next) next.disabled = step === "finish";
}

/**
 * Tools > Report Groups (Help v26 p.16 flyout; dialog p.34616+ of pages.txt).
 * The dialog renders the stored outline: Add, rename, Delete, the position
 * arrows and parent choice all write through the group contract. Help's
 * Cut/Copy/Paste shortcuts between sessions are not offered because the stored
 * contract has no clipboard; renaming is the double-click affordance Help
 * names, exposed as an explicit Rename button.
 */
export function reportGroupsDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.reportGroups;
  const draft = state?.draft ?? defaultReportGroupsDraft();
  const groups = state?.groups ?? [];
  const editing = groups.find((item) => item.groupId === draft.editing) ?? null;
  const ordered = sortedGroupsForRender(groups);
  const descendantsOf = (groupId: string, accumulator = new Set<string>([groupId])) => {
    for (const item of groups) {
      if (item.parentId && accumulator.has(item.parentId) && !accumulator.has(item.groupId)) {
        accumulator.add(item.groupId);
        descendantsOf(groupId, accumulator);
      }
    }
    return accumulator;
  };
  const excluded = editing ? descendantsOf(editing.groupId) : new Set<string>();
  const parentOptions = groups
    .filter((item) => !excluded.has(item.groupId) && item.groupId !== draft.groupId)
    .map(
      (item) =>
        `<option value="${esc(item.groupId)}"${draft.parentId === item.groupId ? " selected" : ""}>${esc(item.name)}</option>`,
    )
    .join("");
  const rows = ordered
    .map((group) => {
      const depth = groupDepth(groups, group.groupId);
      const indent = "&nbsp;".repeat(depth * 4);
      const isEditing = draft.editing === group.groupId;
      return `<tr data-report-group-row="${esc(group.groupId)}"${isEditing ? ' class="is-active"' : ""}>
        <td>${indent}${esc(group.name)} <span class="cp-dialog-note">(${esc(group.groupId)})</span></td>
        <td>${esc(String(group.position))}</td>
        <td class="cp-dialog-actions">
          <button type="button" data-report-group-edit="${esc(group.groupId)}">${esc(t(locale, "Rename", "تغییر نام"))}</button>
          <button type="button" data-report-group-move="${esc(group.groupId)}" data-direction="up" aria-label="${esc(t(locale, "Move up", "جابجایی به بالا"))}">▲</button>
          <button type="button" data-report-group-move="${esc(group.groupId)}" data-direction="down" aria-label="${esc(t(locale, "Move down", "جابجایی به پایین"))}">▼</button>
          <button type="button" data-report-group-delete="${esc(group.groupId)}"${state?.busy ? " disabled" : ""}>${esc(t(locale, "Delete", "حذف"))}</button>
        </td>
      </tr>`;
    })
    .join("");
  const list = rows
    ? `<table class="cp-dialog-table" data-report-group-list><thead><tr><th>${esc(t(locale, "Group", "گروه"))}</th><th>${esc(t(locale, "Position", "ترتیب"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`
    : `<p class="cp-dialog-note" data-report-group-empty>${esc(t(locale, "No groups stored yet. Add names the outline below the Reports window rows.", "هنوز گروهی ذخیره نشده است. نام‌ها را برای ساختار زیر ردیف‌های پنجرهٔ گزارش‌ها بیفزایید."))}</p>`;
  const editingNote = editing
    ? `<p class="cp-dialog-note" data-report-group-editing>${esc(t(locale, `Editing ${editing.name}. Store the change or cancel.`, `ویرایش ${editing.name}. تغییر را ذخیره کنید یا لغو کنید.`))}</p>`
    : "";
  return shell(
    locale,
    "report-groups",
    t(locale, "Report Groups", "گروه‌های گزارش"),
    `<input type="hidden" name="reportGroupEditing" value="${esc(draft.editing)}">
      <input type="hidden" name="reportGroupId" value="${esc(draft.groupId)}">
      ${editingNote}
      ${list}
      ${state?.error ? `<p class="cp-dialog-error" data-report-group-error>${esc(state.error)}</p>` : ""}
      <fieldset class="cp-dialog-group" data-report-group-editor>
        <legend>${esc(editing ? t(locale, "Edit group", "ویرایش گروه") : t(locale, "Add group", "افزودن گروه"))}</legend>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Group ID", "شناسهٔ گروه"))}</span>
          <input type="text" name="reportGroupIdDraft" value="${esc(editing ? editing.groupId : draft.groupId)}"${editing ? " readonly" : ""} placeholder="GRP-EXCAVATION">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Name", "نام"))}</span>
          <input type="text" name="reportGroupName" value="${esc(editing ? editing.name : draft.name)}" placeholder="${esc(t(locale, "Excavation reports", "گزارش‌های عملیات خاکی"))}">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Parent", "والد"))}</span>
          <select name="reportGroupParent">
            <option value=""${draft.parentId === "" ? " selected" : ""}>${esc(t(locale, "No parent (top level)", "بدون والد (سطح بالا)"))}</option>
            ${parentOptions}
          </select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Position", "ترتیب"))}</span>
          <input type="number" name="reportGroupPosition" min="0" step="1" value="${esc(String(editing ? editing.position : draft.position))}">
        </label>
        <div class="cp-dialog-buttons">
          <button type="submit" class="cp-dialog-primary" name="reportGroupsAction" value="create"${editing || state?.busy ? " disabled" : ""}>${esc(t(locale, "Add", "افزودن"))}</button>
          <button type="submit" class="cp-dialog-primary" name="reportGroupsAction" value="update"${!editing || state?.busy ? " disabled" : ""}>${esc(t(locale, "Store change", "ذخیرهٔ تغییر"))}</button>
          <button type="button" data-report-group-cancel-edit${editing ? "" : " hidden"}>${esc(t(locale, "Cancel editing", "لغو ویرایش"))}</button>
        </div>
        <p class="cp-dialog-note">${esc(t(locale, "Help allows unlimited levels; a group that still has children cannot be deleted, and a group can never move under its own descendant.", "Help سطوح بی‌نهایت را اجازه می‌دهد؛ گروهی که فرزند دارد حذف نمی‌شود و گروهی هرگز نمی‌تواند زیر فرزند خودش برود."))}</p>
      </fieldset>
      ${state?.busy ? `<p class="cp-dialog-note" data-report-group-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`,
  );
}

/**
 * Tools > Level Resources (Help v26 chapter 6, printed pp.36-40 of pages.txt).
 * The dialog renders exactly the controls Help draws: Consider Assignments in
 * Other Projects With Priority Equal or Higher Than, Preserve Scheduled Early
 * and Late Dates, Level All Resources with the Select Resources box, the
 * Leveling Priorities table (thirteen Help rows; the five the persisted engine
 * cannot sort by are offered greyed with that stated reason), Level Resources
 * Only Within Activity Total Float, Preserve Minimum Float When Leveling and
 * Max Percent to Overallocate Resources. Run saves the eight stored controls
 * through the settings contract's CAS, then executes the authoritative
 * calculation and reads the immutable leveling log back by its run identity —
 * Help's "Log to File" is that register, so the result section shows the
 * moves and conflicts the run recorded instead of a fake file write. The
 * register is also browsable: "Leveling log" lists the recorded runs newest
 * first, one row opens its stored document, and Export hands on the document
 * with the content hash the register computed for it.
 */
export function levelResourcesDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.levelResources;
  const catalogue = state?.catalogue ?? null;
  const draft = state?.draft ?? defaultLevelResourcesDraft(catalogue);
  const priorities = catalogue?.levelingPriorities ?? [];
  const resources = catalogue?.resources ?? [];
  const busy = state?.busy === true;
  const orderLabel = (order: string) =>
    order === "DESCENDING" ? t(locale, "Descending", "نزولی") : t(locale, "Ascending", "صعودی");
  const rows = draft.priorityRows
    .map((row, index) => {
      const vocab = priorities.find((item) => item.optionValue === row.fieldName);
      return `<tr data-lr-priority-row="${esc(row.fieldName)}"><td>${esc(vocab?.helpName ?? row.fieldName)}</td><td>${esc(orderLabel(row.sortOrder))}</td>
        <td class="cp-dialog-actions">
          <button type="button" data-lr-priority-move="${index}" data-direction="up"${index === 0 || busy ? " disabled" : ""} aria-label="${esc(t(locale, "Move up", "جابجایی به بالا"))}">▲</button>
          <button type="button" data-lr-priority-move="${index}" data-direction="down"${index === draft.priorityRows.length - 1 || busy ? " disabled" : ""} aria-label="${esc(t(locale, "Move down", "جابجایی به پایین"))}">▼</button>
          <button type="button" data-lr-priority-remove="${index}"${busy ? " disabled" : ""}>${esc(t(locale, "Remove", "برداشتن"))}</button>
        </td></tr>`;
    })
    .join("");
  const priorityTable = rows
    ? `<table class="cp-dialog-table" data-lr-priority-table><thead><tr><th>${esc(t(locale, "Priority", "اولویت"))}</th><th>${esc(t(locale, "Sort Order", "ترتیب مرتب‌سازی"))}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`
    : `<p class="cp-dialog-note" data-lr-priority-empty>${esc(t(locale, "No Leveling Priorities stored. Without rows the engine sorts by Activity ID, as Help states.", "اولویتی ذخیره نشده است. بدون ردیف، موتور بر پایهٔ شناسهٔ فعالیت مرتب می‌کند؛ همان‌طور که Help می‌گوید."))}</p>`;
  const addOptions = priorities
    .map(
      (row) =>
        `<option value="${esc(row.optionValue)}"${row.engineApplied ? "" : " disabled"}>${esc(row.helpName)}${row.engineApplied ? "" : ` — ${esc(t(locale, "not applied by this engine", "با این موتور اعمال نمی‌شود"))}`}</option>`,
    )
    .join("");
  const resourceRows = resources
    .map(
      (row) =>
        `<label class="cp-dialog-row" data-lr-resource="${esc(row.resourceId)}"><span><input type="checkbox" name="lrResource" value="${esc(row.resourceId)}"${draft.resourceIds.includes(row.resourceId) ? " checked" : ""}${busy || !row.isActive ? " disabled" : ""} /> ${esc(row.name)} <span class="cp-dialog-note">(${esc(row.resourceId)})</span></span></label>`,
    )
    .join("");
  const resourcesBody = resourceRows
    ? `<div class="cp-lr-resources" data-lr-resource-list>${resourceRows}</div>`
    : `<p class="cp-dialog-note" data-lr-resource-empty>${esc(t(locale, "No resources are stored in this project yet.", "هنوز منبعی در این پروژه ذخیره نشده است."))}</p>`;
  const checkbox = (name: string, checked: boolean, label: { en: string; fa: string }): string =>
    `<label class="cp-dialog-row"><span><input type="checkbox" name="${name}"${checked ? " checked" : ""}${busy ? " disabled" : ""} /> ${esc(t(locale, label.en, label.fa))}</span></label>`;
  const numberField = (
    name: string,
    value: string,
    label: { en: string; fa: string },
    min?: string,
    max?: string,
  ): string =>
    `<label class="cp-dialog-row"><span>${esc(t(locale, label.en, label.fa))}</span><input type="number" name="${name}" value="${esc(value)}"${min ? ` min="${min}"` : ""}${max ? ` max="${max}"` : ""} step="any"${busy ? " disabled" : ""} /></label>`;
  const source = catalogue
    ? catalogue.optionsSource === "stored"
      ? esc(t(locale, `Stored settings, revision ${catalogue.recordRevision}.`, `تنظیمات ذخیره‌شده، بازنگری ${catalogue.recordRevision}.`))
      : esc(t(locale, "Engine defaults; nothing is stored yet.", "پیش‌فرض‌های موتور؛ هنوز چیزی ذخیره نشده است."))
    : esc(t(locale, "Loading the stored settings…", "در حال خواندن تنظیمات ذخیره‌شده…"));
  const result = state?.result ?? null;
  const viewingLogId = state?.viewingLogId ?? null;
  const moveRows = (result?.moves ?? [])
    .map(
      (move) =>
        `<tr data-lr-move-row="${esc(move.activityId)}"><td>${esc(move.activityId)}</td><td>${esc(move.direction)}</td><td>${move.newStart ? esc(move.newStart) : "—"}</td><td>${move.shiftWorkingDays === null ? "—" : esc(String(move.shiftWorkingDays))}</td></tr>`,
    )
    .join("");
  const conflictRows = (result?.conflicts ?? [])
    .map(
      (conflict) =>
        `<tr data-lr-conflict-row="${esc(conflict.resourceId)}"><td>${esc(conflict.resourceId)}</td><td>${esc(conflict.period)}</td><td>${conflict.demand === null ? "—" : esc(String(conflict.demand))}</td><td>${conflict.baseCapacity === null ? "—" : esc(String(conflict.baseCapacity))}</td></tr>`,
    )
    .join("");
  const resultBody = !result
    ? ""
    : `<fieldset class="cp-dialog-group" data-lr-result>
        <legend>${esc(viewingLogId ? t(locale, `Leveling log ${viewingLogId}`, `لاگ ترازبندی ${viewingLogId}`) : t(locale, "Last run", "آخرین اجرا"))}</legend>
        <p class="cp-dialog-note" data-lr-result-verdict>${esc(t(locale, `Run ${result.runIdentity ?? ""} recorded: ${result.verdict ?? "recorded"}.`, `اجرا ${result.runIdentity ?? ""} ثبت شد: ${result.verdict ?? "ثبت‌شده"}.`))}</p>
        ${moveRows ? `<table class="cp-dialog-table" data-lr-move-table><thead><tr><th>${esc(t(locale, "Activity", "فعالیت"))}</th><th>${esc(t(locale, "Direction", "جهت"))}</th><th>${esc(t(locale, "New Start", "شروع جدید"))}</th><th>${esc(t(locale, "Shift (working days)", "انتقال (روز کاری)"))}</th></tr></thead><tbody>${moveRows}</tbody></table>` : `<p class="cp-dialog-note" data-lr-move-empty>${esc(t(locale, "The run moved no activities.", "اجرا فعالیتی را جابجا نکرد."))}</p>`}
        ${conflictRows ? `<table class="cp-dialog-table" data-lr-conflict-table><thead><tr><th>${esc(t(locale, "Resource", "منبع"))}</th><th>${esc(t(locale, "Period", "دوره"))}</th><th>${esc(t(locale, "Demand", "نیاز"))}</th><th>${esc(t(locale, "Capacity", "ظرفیت"))}</th></tr></thead><tbody>${conflictRows}</tbody></table>` : ""}
        <p class="cp-dialog-note" data-lr-result-note>${esc(viewingLogId
          ? t(locale, "This is the stored document of the named run, read back from the leveling register; the register cannot be edited.", "این سند ذخیره‌شدهٔ اجرای نام‌برده است که از دفتر ترازبندی خوانده شد؛ دفتر قابل ویرایش نیست.")
          : t(locale, "Help's Log to File is the leveling register: every leveled run is recorded there; this view read the run's stored document.", "لاگ‌گیری Help همان دفتر ترازبندی است: هر اجرای ترازبندی‌شده در آن ثبت می‌شود؛ این نما سند ذخیره‌شدهٔ همان اجرا را خواند."))}</p>
      </fieldset>`;
  // The register's own rows, in the order the list answered them. A row states its verdict and its
  // three counts because that is what the register stores; nothing here recomputes a leveling run.
  const history = state?.history ?? null;
  const historyRows = (history?.rows ?? [])
    .map(
      (row) =>
        `<tr data-lr-log-row="${esc(row.logId)}"><td>${esc(row.loggedAt ?? "—")}</td><td>${esc(row.verdict ?? "—")}</td><td>${row.movedActivityCount === null ? "—" : esc(String(row.movedActivityCount))}</td><td>${row.conflictCount === null ? "—" : esc(String(row.conflictCount))}</td><td>${row.deferredActivityCount === null ? "—" : esc(String(row.deferredActivityCount))}</td>
          <td class="cp-dialog-actions">
            <button type="button" data-lr-log-open="${esc(row.logId)}"${busy ? " disabled" : ""}>${esc(t(locale, "Open", "باز کردن"))}</button>
            <button type="button" data-lr-log-export="${esc(row.logId)}"${busy ? " disabled" : ""}>${esc(t(locale, "Export", "خروجی"))}</button>
          </td></tr>`,
    )
    .join("");
  const verdictOptions = (history?.verdicts ?? [])
    .map((verdict) => `<option value="${esc(verdict)}">${esc(verdict)}</option>`)
    .join("");
  // The list button and its filter follow the Leveling Priorities editor rather than the form's
  // submit buttons: the select is deliberately unnamed, so the DOM draft mirror cannot revive a
  // verdict filter for a register the reopen already cleared.
  const historyBody = `<fieldset class="cp-dialog-group" data-lr-history>
        <legend>${esc(t(locale, "Leveling log", "لاگ ترازبندی"))}</legend>
        <div class="cp-dialog-row" data-lr-history-editor>
          <select data-lr-verdict-select${busy ? " disabled" : ""}><option value="">${esc(t(locale, "Any verdict", "هر نتیجه"))}</option>${verdictOptions}</select>
          <button type="button" data-lr-history-load${busy || !catalogue ? " disabled" : ""}>${esc(t(locale, "Show leveling log", "نمایش لاگ ترازبندی"))}</button>
        </div>
        ${state?.historyError ? `<p class="cp-dialog-error" data-lr-history-error>${esc(state.historyError)}</p>` : ""}
        ${history && history.rows.length === 0
          ? `<p class="cp-dialog-note" data-lr-history-empty>${esc(t(locale, "The register holds no leveling run for this project yet.", "دفتر ترازبندی هنوز اجرای این پروژه‌ای را نگه نمی‌دارد."))}</p>`
          : ""}
        ${historyRows ? `<table class="cp-dialog-table" data-lr-history-table><thead><tr><th>${esc(t(locale, "Logged", "ثبت"))}</th><th>${esc(t(locale, "Verdict", "نتیجه"))}</th><th>${esc(t(locale, "Moved", "جابجا شده"))}</th><th>${esc(t(locale, "Conflicts", "تعارض"))}</th><th>${esc(t(locale, "Deferred", "به تعویق"))}</th><th></th></tr></thead><tbody>${historyRows}</tbody></table>` : ""}
        ${state?.exportText ? `<pre class="cp-dialog-note" data-lr-export-text>${esc(state.exportText)}</pre>` : ""}
        ${state?.exportError ? `<p class="cp-dialog-error" data-lr-export-error>${esc(state.exportError)}</p>` : ""}
      </fieldset>`;
  return shell(
    locale,
    "level-resources",
    t(locale, "Level Resources", "ترازبندی منابع"),
    `<p class="cp-dialog-note" data-lr-source>${source}</p>
      ${state?.error ? `<p class="cp-dialog-error" data-lr-error>${esc(state.error)}</p>` : ""}
      ${state?.runError ? `<p class="cp-dialog-error" data-lr-run-error>${esc(state.runError)}</p>` : ""}
      <fieldset class="cp-dialog-group" data-lr-options>
        <legend>${esc(t(locale, "Leveling options", "گزینه‌های ترازبندی"))}</legend>
        ${numberField("lrExternalLimit", draft.externalProjectPriorityLimit, { en: "Consider Assignments in Other Projects With Priority Equal or Higher Than", fa: "تخصیص‌های پروژه‌های دیگر با اولویت برابر یا بالاتر در نظر گرفته شود" }, "0", "100")}
        ${checkbox("lrPreserveDates", draft.preserveScheduledEarlyAndLateDates, { en: "Preserve Scheduled Early and Late Dates", fa: "حفظ تاریخ‌های زودترین و دیرترین زمان‌بندی‌شده" })}
        ${checkbox("lrLevelAll", draft.levelAllResources, { en: "Level All Resources", fa: "ترازبندی همهٔ منابع" })}
        ${checkbox("lrWithinFloat", draft.levelWithinFloat, { en: "Level Resources Only Within Activity Total Float", fa: "ترازبندی منابع فقط درون شناوری کل فعالیت" })}
        ${numberField("lrMinFloat", draft.minFloatToPreserve, { en: "Preserve Minimum Float When Leveling", fa: "حداقل شناوری حفظ‌شده هنگام ترازبندی" }, "0")}
        ${numberField("lrOverAllocation", draft.overAllocationPercentage, { en: "Max Percent to Overallocate Resources", fa: "بیشینهٔ درصد تخصیص اضافی منابع" }, "0", "100")}
      </fieldset>
      <fieldset class="cp-dialog-group" data-lr-priorities>
        <legend>${esc(t(locale, "Leveling Priorities", "اولویت‌های ترازبندی"))}</legend>
        ${priorityTable}
        <div class="cp-dialog-row" data-lr-priority-editor>
          <select data-lr-priority-select${busy ? " disabled" : ""}>${addOptions}</select>
          <select data-lr-priority-order${busy ? " disabled" : ""}>
            <option value="ASCENDING">${esc(t(locale, "Ascending", "صعودی"))}</option>
            <option value="DESCENDING">${esc(t(locale, "Descending", "نزولی"))}</option>
          </select>
          <button type="button" data-lr-priority-add${busy || priorities.length === 0 ? " disabled" : ""}>${esc(t(locale, "Add", "افزودن"))}</button>
        </div>
        <p class="cp-dialog-note">${esc(t(locale, "Greyed rows are the five Help fields this engine cannot sort by yet; they stay refused here instead of failing at run time.", "ردیف‌های خاکستری پنج فیلد Help هستند که این موتور هنوز نمی‌تواند مرتب کند؛ همین‌جا رد می‌شوند تا در زمان اجرا شکست نخورند."))}</p>
      </fieldset>
      <fieldset class="cp-dialog-group" data-lr-resources>
        <legend>${esc(t(locale, "Select Resources", "انتخاب منابع"))}</legend>
        ${resourcesBody}
      </fieldset>
      <div class="cp-dialog-buttons">
        <button type="submit" class="cp-dialog-primary" name="levelResourcesAction" value="run"${busy || !catalogue ? " disabled" : ""}>${esc(t(locale, "Level Resources", "ترازبندی منابع"))}</button>
        <button type="submit" name="levelResourcesAction" value="reload"${busy ? " disabled" : ""}>${esc(t(locale, "Reload stored settings", "بازخوانی تنظیمات ذخیره‌شده"))}</button>
      </div>
      ${historyBody}
      ${resultBody}
      ${state?.busy ? `<p class="cp-dialog-note" data-lr-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`,
  );
}

/**
 * The Persian word for the interval keys ch. 14 printed p. 108 prints in the two selects. The
 * server sends the storage key, so the dialog owns only the caption.
 */
const SUMMARIZE_INTERVAL_FA: Record<string, string> = {
  day: "روز",
  week: "هفته",
  month: "ماه",
  year: "سال",
};

/**
 * One bilingual sentence naming what the stored section marks, in the page's own field captions
 * (ch. 11 printed pp. 9-10 of 31, ch. 14 printed p. 108 of 187). Three states are distinguishable
 * because they lead to three different runs: no section answered at all, a section the deployment
 * could not read (the run then stores no spreads), and a section the administrator set.
 */
function summarizePeriodsStateText(
  periods: SummarizePeriodsView | null,
): { en: string; fa: string } {
  if (!periods) {
    return {
      en: "This deployment answered no summarization-period section, so the dialog cannot state the widths; the run's own outcome below is what was stored.",
      fa: "این استقرار هیچ بخش دورهٔ خلاصه‌سازی را پاسخ نداده است، پس دیالوگ نمی‌تواند پهناها را اعلام کند؛ آنچه ذخیره شده را نتیجهٔ اجرای پایین می‌گوید.",
    };
  }
  if (!periods.read) {
    return {
      en: "The administrator's Options row could not be read, so the marks shown are the printed defaults and the run stores no resource spreads (ch. 11 p. 10).",
      fa: "ردیف Options مدیر خوانده نشد، پس علامت‌های نمایش‌داده‌شده همان پیش‌فرض‌های چاپی‌اند و اجرای خلاصه‌سازی هیچ spread منابعی ذخیره نمی‌کند (باب ۱۱، ص ۱۰).",
    };
  }
  const calendar = periods.labels.by_calendar ?? "By calendar";
  const financial = periods.labels.by_financial_period ?? "By financial period";
  const wbs = periods.labels.wbs_interval ?? "WBS Level";
  const resource = periods.labels.resource_interval ?? "Resource/Role Assignment Level";
  const marked = (value: boolean) => (value ? "marked" : "cleared");
  const faMark = (value: boolean) => (value ? "علامت دارد" : "علامت ندارد");
  return {
    en:
      `${calendar} is ${marked(periods.byCalendar)} (${wbs} ${periods.wbsInterval}, ${resource} ${periods.resourceInterval}); ` +
      `${financial} is ${marked(periods.byFinancialPeriod)}.`,
    fa:
      `«${calendar}» ${faMark(periods.byCalendar)} (${wbs} ${SUMMARIZE_INTERVAL_FA[periods.wbsInterval] ?? periods.wbsInterval}، ` +
      `${resource} ${SUMMARIZE_INTERVAL_FA[periods.resourceInterval] ?? periods.resourceInterval})؛ ` +
      `«${financial}» ${faMark(periods.byFinancialPeriod)}.`,
  };
}

/** The rule the same two boxes impose on this run, in the printed page's words (ch. 11 p. 10). */
function summarizePeriodsRuleText(periods: SummarizePeriodsView | null): { en: string; fa: string } {
  if (!periods || !periods.read) {
    return {
      en: "Nothing is marked that the dialog can see, so Run rolls up the summary values and changes no spread.",
      fa: "چیزی که دیالوگ ببیند علامت ندارد، پس Run فقط مقادیر خلاصه را جمع می‌کند و هیچ spread را تغییر نمی‌دهد.",
    };
  }
  if (periods.byCalendar && periods.byFinancialPeriod) {
    return {
      en: "Both boxes are marked, so one run stores the spreads twice over and the runtime of summarizer jobs increases (ch. 11 p. 10).",
      fa: "هر دو گزینه علامت دارد، پس یک اجرا spreadها را دوباره ذخیره می‌کند و مدت اجرای کارهای خلاصه‌سازی افزایش می‌یابد (باب ۱۱، ص ۱۰).",
    };
  }
  if (periods.byCalendar) {
    return {
      en: "By calendar stores the activity and resource spreads at the two widths above; spreads a marked run left behind are not removed when the box is later cleared (ch. 11 p. 10).",
      fa: "گزینهٔ «بر اساس تقویم» spreadهای فعالیت و منبع را در دو پهنای بالا ذخیره می‌کند؛ spreadهایی که یک اجرای علامت‌دار پشت جا گذاشته با برداشتن بعدیِ این گزینه حذف نمی‌شوند (باب ۱۱، ص ۱۰).",
    };
  }
  if (periods.byFinancialPeriod) {
    return {
      en: "By financial period stores the spreads in the periods of the Financial Periods dictionary; with no financial period calendars defined data is not summarized by financial period (ch. 11 p. 10, ch. 14 p. 108).",
      fa: "گزینهٔ «بر اساس دورهٔ مالی» spreadها را در دوره‌های فهرست دوره‌های مالی ذخیره می‌کند؛ اگر هیچ تقویم دورهٔ مالی تعریف نشده باشد داده به تفکیک دورهٔ مالی خلاصه نمی‌شود (باب ۱۱، ص ۱۰، باب ۱۴، ص ۱۰۸).",
    };
  }
  return {
    en: "Neither box is marked, so a run saves the rollup and stores no resource spreads at all (ch. 11 p. 10).",
    fa: "هیچ‌یک از دو گزینه علامت ندارد، پس یک اجرا جمع‌بندی را ذخیره می‌کند و هیچ spread منابعی نمی‌اندازد (باب ۱۱، ص ۱۰).",
  };
}

/**
 * Tools > Summarize (Help v26 "Using Hot Keys" pages.txt:2179-2181; the service
 * semantics at :23396-23420; the Settings fields at :23411-23420).
 *
 * Everything on this surface is a `p6-summarize.v1` answer. The scope pair is
 * Help's fly-out (Open Projects / All Projects, also reachable as Alt-T, Z, O and
 * Alt-T, Z, A), the two Settings fields are the project's own summarization state
 * ("Summarize to WBS Level" is editable because Run stores it, "Last Summarized
 * On" is read-only because only a run moves it), and the table is the project's
 * WBS nodes joined with the register's stored rollup. A node the register holds
 * nothing for says so in words: the engine reports an absent value as null and a
 * summary must not inherit a guess, so no cell here can render a fabricated 0.
 *
 * The five Help behaviours `SUMMARIZE_FIELDS` marks `engine_applied: false` are
 * published as unavailable with the register's own reason, the way the Level
 * Resources dialog greys the five priorities it cannot sort by. Run overwrites
 * the previously calculated values, exactly as Help states; the outcome section
 * repeats the server's per-project results and stable error codes rather than a
 * success message.
 */
export function summarizeDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.summarize ?? null;
  const catalogue = state?.catalogue ?? null;
  const draft = state?.draft ?? defaultSummarizeDraft(catalogue);
  const busy = state?.busy === true;
  const scopes = catalogue?.scopes ?? (["open_projects", "all_projects"] as const);
  const nodes = summarizeNodeRows(catalogue);
  const hasRun = Boolean(state?.loaded && catalogue && !state?.error);
  // Run writes the register, so it is refused before the answer exists and while
  // a read is in flight. A deployment without a register says so with its own
  // 503 code instead of letting the click appear to work.
  const storeMissing = catalogue !== null && catalogue.storeAvailable === false;
  const canRun = !busy && hasRun && !storeMissing;
  const scopeLabels: Record<SummarizeScope, { en: string; fa: string; noteEn: string; noteFa: string; key: string }> = {
    open_projects: {
      en: "Open Projects",
      fa: "پروژه‌های باز",
      noteEn: "Roll the projects open in this session's tabs, always including this one (Help: Alt-T, Z, O).",
      noteFa: "پروژه‌های باز شده در زبانه‌های این نشست را خلاصه می‌کند و همیشه این پروژه را هم شامل می‌شود (Help: Alt-T, Z, O).",
      key: "o",
    },
    all_projects: {
      en: "All Projects",
      fa: "همهٔ پروژه‌ها",
      noteEn: "Roll every project this account can list, which is the set the server authorises, not a wider one (Help: Alt-T, Z, A).",
      noteFa: "همهٔ پروژه‌هایی که این حساب می‌تواند فهرست کند را خلاصه می‌کند؛ همان مجموعه‌ای که سرور اجازه می‌دهد، نه گسترده‌تر (Help: Alt-T, Z, A).",
      key: "a",
    },
  };
  const scopeRows = scopes
    .map(
      (scope) =>
        `<label class="cp-dialog-row" data-summarize-scope-row="${esc(scope)}"><span><input type="radio" name="summarizeScope" value="${esc(scope)}" data-summarize-scope="${esc(scope)}" data-summarize-scope-key="${scopeLabels[scope].key}"${draft.scope === scope ? " checked" : ""}${busy ? " disabled" : ""} /> ${esc(t(locale, scopeLabels[scope].en, scopeLabels[scope].fa))}</span>
          <span class="cp-dialog-note">${esc(t(locale, scopeLabels[scope].noteEn, scopeLabels[scope].noteFa))}</span></label>`,
    )
    .join("");
  /**
   * One rolled value. `null` from the register is always words, never a digit:
   * `never` for a node the run has not written, `empty` for a stored row whose
   * values are all absent.
   */
  const missingCell = (row: SummarizeNodeRow, text: { en: string; fa: string }): string =>
    `<td><span class="cp-dialog-note" data-summarize-missing="${row.stored ? "empty" : "never"}">${esc(t(locale, text.en, text.fa))}</span></td>`;
  const valueCell = (row: SummarizeNodeRow, value: string | null): string =>
    value === null
      ? missingCell(row, { en: "not stored", fa: "ذخیره نشده" })
      : `<td>${esc(value)}</td>`;
  const stampCell = (row: SummarizeNodeRow): string =>
    row.rollup?.summarizedAt !== null && row.rollup?.summarizedAt !== undefined
      ? `<td>${esc(row.rollup.summarizedAt)}</td>`
      : missingCell(row, { en: "never summarized", fa: "هرگز خلاصه نشده" });
  const levelCell = (row: SummarizeNodeRow): string => {
    const level = row.rollup?.level ?? row.level;
    return level === null ? missingCell(row, { en: "level not stated", fa: "سطح اعلام نشده" }) : `<td>${esc(String(level))}</td>`;
  };
  const currencyCell = (row: SummarizeNodeRow): string => {
    if (row.rollup?.currency) return `<td>${esc(row.rollup.currency)}</td>`;
    if (row.rollup?.currencyMixed) return `<td>${esc(t(locale, "mixed", "مختلط"))}</td>`;
    return missingCell(row, { en: "not stored", fa: "ذخیره نشده" });
  };
  const nodeRows = nodes
    .map(
      (row) =>
        `<tr data-summarize-node="${esc(row.wbsId)}">
          <td>${esc(row.code ?? row.wbsId)}</td>
          <td>${esc(row.name ?? t(locale, "(unnamed)", "(بی‌نام)"))}</td>
          ${levelCell(row)}
          ${valueCell(row, row.rollup?.units ?? null)}
          ${valueCell(row, row.rollup?.actualUnits ?? null)}
          ${valueCell(row, row.rollup?.remainingUnits ?? null)}
          ${valueCell(row, row.rollup?.plannedCost ?? null)}
          ${valueCell(row, row.rollup?.actualCost ?? null)}
          ${valueCell(row, row.rollup?.remainingCost ?? null)}
          ${currencyCell(row)}
          ${stampCell(row)}
        </tr>`,
    )
    .join("");
  const nodeBody = nodes.length
    ? `<table class="cp-dialog-table" data-summarize-node-table><thead><tr>
        <th>${esc(t(locale, "WBS Code", "کد WBS"))}</th><th>${esc(t(locale, "WBS Name", "نام WBS"))}</th><th>${esc(t(locale, "Level", "سطح"))}</th>
        <th>${esc(t(locale, "Units", "واحدها"))}</th><th>${esc(t(locale, "Actual Units", "واحدهای واقعی"))}</th><th>${esc(t(locale, "Remaining Units", "واحدهای باقیمانده"))}</th>
        <th>${esc(t(locale, ...industrySayArgs("Planned Cost", "هزینهٔ برنامه‌ریزی‌شده")))}</th><th>${esc(t(locale, "Actual Cost", "هزینهٔ واقعی"))}</th><th>${esc(t(locale, "Remaining Cost", "هزینهٔ باقیمانده"))}</th>
        <th>${esc(t(locale, "Currency", "ارز"))}</th><th>${esc(t(locale, "Summarized At", "زمان خلاصه‌سازی"))}</th>
      </tr></thead><tbody>${nodeRows}</tbody></table>`
    : state?.loaded
      ? `<p class="cp-dialog-note" data-summarize-node-empty>${esc(t(locale, "This project has no WBS nodes the account can read, so there is nothing to roll up.", "این پروژه هیچ گره WBS قابل خواندنی برای این حساب ندارد، پس چیزی برای جمع‌زدن نیست."))}</p>`
      : `<p class="cp-dialog-note" data-summarize-node-loading>${esc(t(locale, "Reading the summarize catalogue…", "در حال خواندن دفترچهٔ خلاصه‌سازی…"))}</p>`;
  const wbsOptions = nodes
    .map((node) => `<option value="${esc(node.wbsId)}"${draft.startingWbsId === node.wbsId ? " selected" : ""}>${esc(node.code ?? node.wbsId)} — ${esc(node.name ?? "")}</option>`)
    .join("");
  const lastRunOn = state ? summarizeLastRunOn(state) : null;
  const resultById = new Map((state?.result?.projects ?? []).map((row) => [row.projectId, row]));
  const projectRows = (catalogue?.projects ?? [])
    .map((row) => {
      const outcome = resultById.get(row.projectId) ?? null;
      const verdict = outcome
        ? outcome.error
          ? esc(t(locale, `Failed: ${outcome.error}`, `ناموفق: ${outcome.error}`))
          : esc(t(locale, `Stored ${outcome.rowsWritten ?? 0} rows`, `${outcome.rowsWritten ?? 0} ردیف ذخیره شد`))
        : esc(t(locale, "not run in this session", "در این نشست اجرا نشده"));
      // The period outcome rides inside the same verdict cell: ch. 11 printed p. 10 makes "what the
      // run stored" a separate fact from "how many rollup rows it wrote". A project the run refused
      // never reached the spreading step, so its failure code is the whole answer; a project the run
      // rolled under an older contract is stated as having declared no period outcome.
      const rolled = outcome && outcome.error === null ? outcome : null;
      const outcomeText = rolled ? summarizePeriodOutcome(rolled) : null;
      const noteTexts = rolled ? summarizePeriodNotes(rolled) : [];
      const periodCell = rolled
        ? `<div class="cp-dialog-note" data-summarize-period-outcome="${esc(row.projectId)}">${esc(
            outcomeText
              ? t(locale, outcomeText.en, outcomeText.fa)
              : t(locale, "the run stated no summarization-period outcome", "اجرا نتیجهٔ دورهٔ خلاصه‌سازی را اعلام نکرد"),
          )}${noteTexts
            .map(
              (note, index) =>
                ` <span data-summarize-period-note="${esc(row.projectId)}-${index}">${esc(t(locale, note.en, note.fa))}</span>`,
            )
            .join("")}</div>`
        : "";
      // The same click's baseline half, said in the project's own cell: ch. 11 printed p. 11 makes the
      // Project Baseline field an input to this command, so the row has to name which source its
      // numbers came from rather than leave a baseline roll indistinguishable from a live-project one.
      const baselineText = rolled ? summarizeBaselineOutcome(rolled) : null;
      const baselineNoteTexts = rolled ? summarizeBaselineNotes(rolled) : [];
      const baselineCell = rolled
        ? `<div class="cp-dialog-note" data-summarize-baseline-outcome="${esc(row.projectId)}">${esc(
            baselineText
              ? t(locale, baselineText.en, baselineText.fa)
              : t(locale, "the run stated no baseline outcome", "اجرا نتیجهٔ خط مبنا را اعلام نکرد"),
          )}${baselineNoteTexts
            .map(
              (note, index) =>
                ` <span data-summarize-baseline-note="${esc(row.projectId)}-${index}">${esc(t(locale, note.en, note.fa))}</span>`,
            )
            .join("")}</div>`
        : "";
      return `<tr data-summarize-project="${esc(row.projectId)}"><td>${esc(row.projectId)}</td><td>${esc(row.name ?? t(locale, "(unnamed)", "(بی‌نام)"))}</td><td>${verdict}${periodCell}${baselineCell}</td></tr>`;
    })
    .join("");
  const appliedFields = (catalogue?.fields ?? []).filter((field) => field.engineApplied);
  /**
   * The stored time-phased rows, in the register's own order (`mode, subject_kind, subject_id,
   * period_start, period_key, metric`). Values are printed as the register holds them: a null value
   * is a cell the run did not fill, not a zero, and an absent interval says the row is financial,
   * whose width belongs to the Financial Periods dictionary rather than to this dialog.
   */
  const spreadList = catalogue?.spreads ?? [];
  const sayMode = (mode: string) =>
    t(locale, SUMMARIZE_PERIOD_MODE_LABELS[mode]?.en ?? mode, SUMMARIZE_PERIOD_MODE_LABELS[mode]?.fa ?? mode);
  const sayKind = (kind: string) =>
    t(locale, SUMMARIZE_SUBJECT_KIND_LABELS[kind]?.en ?? kind, SUMMARIZE_SUBJECT_KIND_LABELS[kind]?.fa ?? kind);
  const sayMetric = (metric: string) =>
    t(locale, SUMMARIZE_SPREAD_METRIC_LABELS[metric]?.en ?? metric, SUMMARIZE_SPREAD_METRIC_LABELS[metric]?.fa ?? metric);
  const spreadRows = spreadList
    .map(
      (row, index) =>
        `<tr data-summarize-spread="${index}">
          <td>${esc(row.mode ? sayMode(row.mode) : t(locale, "(no mode stated)", "(بدون اعلام)"))}</td>
          <td>${esc(row.subjectKind ? sayKind(row.subjectKind) : t(locale, "(no subject)", "(بدون موضوع)"))}${row.subjectId ? ` — ${esc(row.subjectId)}` : ""}</td>
          <td>${esc(row.periodKey ?? t(locale, "(no key)", "(بدون کلید)"))}</td>
          <td>${esc(row.interval ? t(locale, row.interval, SUMMARIZE_INTERVAL_FA[row.interval] ?? row.interval) : t(locale, "dictionary period", "دورهٔ فهرست"))}</td>
          <td>${esc(row.periodStart ?? "")} → ${esc(row.periodEnd ?? "")}</td>
          <td>${esc(row.metric ? sayMetric(row.metric) : t(locale, "(no metric)", "(بدون سنجه)"))}</td>
          <td>${row.value === null ? esc(t(locale, "not stored", "ذخیره نشده")) : esc(row.value)}</td>
          <td>${esc(row.currency ?? t(locale, "not stated", "اعلام نشده"))}</td>
          <td>${esc(row.summarizedAt ?? t(locale, "no stamp", "بدون مهر زمانی"))}</td>
        </tr>`,
    )
    .join("");
  const spreadBody = spreadList.length
    ? `${catalogue?.spreadsTruncated
        ? `<p class="cp-dialog-note" data-summarize-spreads-truncated>${esc(t(locale, `The register cut this list at ${spreadList.length} rows, so it is the bounded view the server answered, not the whole spread.`, `دفترچه این فهرست را در ${spreadList.length} ردیف برید، پس این نمای محدود همان پاسخ سرور است نه کل spread.`))}</p>`
        : ""
      }<table class="cp-dialog-table" data-summarize-spread-table><thead><tr>
        <th>${esc(t(locale, "Mode", "شیوه"))}</th><th>${esc(t(locale, "Subject", "موضوع"))}</th><th>${esc(t(locale, "Period", "دوره"))}</th>
        <th>${esc(t(locale, "Interval", "فاصله"))}</th><th>${esc(t(locale, "Range", "بازه"))}</th><th>${esc(t(locale, "Metric", "سنجه"))}</th>
        <th>${esc(t(locale, "Value", "مقدار"))}</th><th>${esc(t(locale, "Currency", "ارز"))}</th><th>${esc(t(locale, "Summarized At", "زمان خلاصه‌سازی"))}</th>
      </tr></thead><tbody>${spreadRows}</tbody></table>`
    : state?.loaded
      ? `<p class="cp-dialog-note" data-summarize-spreads-empty>${esc(
          t(
            locale,
            catalogue?.periods && catalogue.periods.read && !catalogue.periods.byCalendar && !catalogue.periods.byFinancialPeriod
              ? "The register holds no spread rows, which is what a run with neither box marked leaves behind; the summary values above are still saved (ch. 11 p. 10)."
              : "The register holds no spread rows for this project yet. Run with a marked box writes them, and clearing the box later leaves any rows already written standing (ch. 11 p. 10).",
            catalogue?.periods && catalogue.periods.read && !catalogue.periods.byCalendar && !catalogue.periods.byFinancialPeriod
              ? "دفترچه هیچ ردیف spread ندارد؛ این همان چیزی است که یک اجرا با هیچ‌کدام از دو گزینهٔ علامت‌دار باقی می‌گذارد، هرچند مقادیر خلاصهٔ بالا ذخیره شده‌اند (باب ۱۱، ص ۱۰)."
              : "دفترچه هنوز هیچ ردیف spread برای این پروژه ندارد. Run با یک گزینهٔ علامت‌دار آن‌ها را می‌نویسد و با برداشتن بعدیِ گزینه، ردیف‌های نوشته‌شده سر جایشان می‌مانند (باب ۱۱، ص ۱۰).",
          ),
        )}</p>`
      : `<p class="cp-dialog-note" data-summarize-spreads-loading>${esc(t(locale, "Reading the stored spreads…", "در حال خواندن spreadهای ذخیره‌شده…"))}</p>`;
  /**
   * Ch. 11 printed p. 10's manual step, as the control that step names. The boxes are the modes the
   * register holds rows for — a mode with no rows has nothing to remove, so it is not offered — and the
   * Options-tab marks are untouched, because re-marking them belongs to Admin, Preferences. The counts
   * under the button are the removal receipt's own, not a subtraction this dialog performed.
   */
  const removalModes = summarizeStoredModes(catalogue);
  const removal = state?.removal ?? null;
  const sayCounts = (counts: Record<string, number>) =>
    Object.entries(counts)
      .map(([mode, count]) => `${sayMode(mode)}: ${count}`)
      .join(", ") || t(locale, "none standing", "هیچ‌کدام باقی نمانده");
  const removalBody = !catalogue?.storeAvailable
    ? ""
    : `${removalModes.length
        ? `<div class="cp-dialog-row" data-summarize-removal-modes><span>${esc(t(locale, "Remove the stored spreads of:", "حذف spreadهای ذخیره‌شدهٔ:"))}</span>${removalModes
            .map(
              (mode) =>
                `<label><input type="checkbox" name="summarizeRemoveMode" value="${esc(mode)}" data-summarize-remove-mode="${esc(mode)}"${busy ? " disabled" : ""} /> ${esc(sayMode(mode))}</label>`,
            )
            .join("")}</div>`
        : `<p class="cp-dialog-note" data-summarize-removal-none>${esc(
            t(locale, "The register holds no spread rows to remove.", "دفترچه هیچ ردیف spread برای حذف ندارد."),
          )}</p>`
      }
      <p class="cp-dialog-note" data-summarize-removal-rule>${esc(
        t(
          locale,
          "Clearing a box on the Options tab does not delete the rows it already wrote; this removes only the modes named here, and leaves the marks and the summary values above standing (ch. 11 p. 10).",
          "با برداشتن یک گزینه در تب Options، ردیف‌های نوشته‌شدهٔ قبلی حذف نمی‌شوند؛ این کار فقط شیوه‌های اعلام‌شده اینجا را حذف می‌کند و علامت‌ها و مقادیر خلاصهٔ بالا را سر جایشان می‌گذارد (باب ۱۱، ص ۱۰).",
        ),
      )}</p>
      ${removal
        ? `<p class="cp-dialog-note" data-summarize-removal-result>${esc(
            t(
              locale,
              `Removed ${removal.rowsRemoved ?? 0} row(s) — ${sayCounts(removal.rowsPerMode)}. Standing after the removal: ${sayCounts(removal.standingPerMode)}.`,
              `${removal.rowsRemoved ?? 0} ردیف حذف شد — ${sayCounts(removal.rowsPerMode)}. باقی‌مانده پس از حذف: ${sayCounts(removal.standingPerMode)}.`,
            ),
          )}</p>`
        : ""}
      ${state?.removalError
        ? `<p class="cp-dialog-error" data-summarize-removal-error>${esc(state.removalError)}</p>`
        : ""}`;
  const periodsState = summarizePeriodsStateText(catalogue?.periods ?? null);  const periodsRule = summarizePeriodsRuleText(catalogue?.periods ?? null);
  /**
   * The Project Baseline field (ch. 11 printed p. 11 of 31, register p. 434) and the baseline half of
   * the last roll. The field's two answers are stated in the register's own vocabulary, and a node the
   * baseline source never covered is printed as holding nothing rather than as a zero.
   */
  const baselineField = catalogue?.projectBaseline ?? null;
  const baselineFieldText = summarizeBaselineFieldText(baselineField);
  const baselineStored = catalogue?.baselineRollup ?? [];
  const sayBaselineSource = (kind: string | null): string => {
    const label = summarizeBaselineSourceText(kind);
    return label ? t(locale, label.en, label.fa) : t(locale, "(no source stated)", "(منبع اعلام‌نشده)");
  };
  const baselineStoredRows = baselineStored
    .map(
      (row, index) =>
        `<tr data-summarize-baseline-row="${index}">
          <td>${esc(row.wbsId)}</td>
          <td>${esc(row.level === null ? t(locale, "(no level)", "(بدون سطح)") : String(row.level))}</td>
          <td>${esc(row.activityCount === null ? t(locale, "not stored", "ذخیره نشده") : String(row.activityCount))}</td>
          <td>${esc(row.plannedStart ?? "")} → ${esc(row.plannedFinish ?? "")}</td>
          <td>${row.budgetedCost === null ? esc(t(locale, "not stored", "ذخیره نشده")) : esc(row.budgetedCost)}</td>
          <td>${esc(row.currency ?? t(locale, "not stated", "اعلام نشده"))}</td>
          <td>${esc(sayBaselineSource(row.sourceKind))}${row.sourceId ? ` — ${esc(row.sourceId)}` : ""}</td>
          <td>${esc(row.summarizedAt ?? t(locale, "no stamp", "بدون مهر زمانی"))}</td>
        </tr>`,
    )
    .join("");
  const baselineBody = `${
    baselineFieldText
      ? `<p class="cp-dialog-note" data-summarize-baseline-state>${esc(t(locale, baselineFieldText.en, baselineFieldText.fa))}</p>`
      : state?.loaded
        ? `<p class="cp-dialog-note" data-summarize-baseline-state>${esc(t(locale, "The catalogue answered no Project Baseline block, so this deployment does not publish the field.", "دفترچه هیچ بلوکی برای «مبنای پروژه» پاسخ نداد، پس این استقرار فیلد را منتشر نمی‌کند."))}</p>`
        : `<p class="cp-dialog-note" data-summarize-baseline-state>${esc(t(locale, "Reading the Project Baseline field…", "در حال خواندن فیلد مبنای پروژه…"))}</p>`
  }${
    baselineStored.length
      ? `<table class="cp-dialog-table" data-summarize-baseline-table><thead><tr>
          <th>${esc(t(locale, "WBS", "WBS"))}</th><th>${esc(t(locale, "Level", "سطح"))}</th>
          <th>${esc(t(locale, "Baseline activities", "فعالیت‌های مبنا"))}</th>
          <th>${esc(t(locale, "Planned window", "بازهٔ زمانی‌شده"))}</th>
          <th>${esc(t(locale, ...industrySayArgs("Budgeted cost", "هزینهٔ بودجه‌شده")))}</th>
          <th>${esc(t(locale, "Currency", "ارز"))}</th>
          <th>${esc(t(locale, "Source", "منبع"))}</th>
          <th>${esc(t(locale, "Summarized At", "زمان خلاصه‌سازی"))}</th>
        </tr></thead><tbody>${baselineStoredRows}</tbody></table>`
      : `<p class="cp-dialog-note" data-summarize-baseline-empty>${esc(t(locale, "The register holds no baseline values for this project. Run with the field assigned writes them, and a run that rolls nothing leaves the stored ones standing (ch. 11 p. 10).", "دفترچه هیچ مقدار مبنایی برای این پروژه ندارد. اجرای Run با فیلد انتساب‌یافته آن‌ها را می‌نویسد، و اجرایى که چیزی جمع نکند مقادیر ذخیره‌شده را سر جایشان می‌گذارد (باب ۱۱، ص ۱۰)."))}</p>`
  }`;
  const unsupported = catalogue?.unsupported ?? [];
  const unsupportedRows = unsupported
    .map(
      (field) =>
        `<tr data-summarize-unsupported="${esc(field.field)}"><td>${esc(field.helpName)}</td><td>${esc(field.reason || t(locale, "the register states no reason", "دفترچه دلیلی ذکر نکرده"))}</td></tr>`,
    )
    .join("");
  const result = state?.result ?? null;
  const sayBaselineNote = (code: string): string => {
    const note = SUMMARIZE_BASELINE_NOTE_TEXT[code];
    return t(locale, note?.en ?? code, note?.fa ?? code);
  };
  // The run's own statement of its baseline half, across every project it addressed. Ch. 11 printed
  // p. 10 separates the two registers a click can move, so the dialog says which one the number
  // belongs to instead of leaving "0 rows" ambiguous between an unread field and an empty baseline.
  const baselineRunLine = !result
    ? ""
    : (() => {
        const stored = result.baselineRowsWritten ?? 0;
        const kinds = result.baselineSourceKinds
          .map((kind) => {
            const label = summarizeBaselineSourceText(kind);
            return t(locale, label?.en ?? kind, label?.fa ?? kind);
          })
          .join(", ");
        const notes = result.baselineNotes.map(sayBaselineNote).join(" ");
        const en =
          result.baselineRead === false
            ? `Baseline rows stored: ${stored}. The Project Baseline field could not be read, so the run rolled no source and the values an earlier run stored stay as they were.`
            : kinds === ""
              ? `Baseline rows stored: ${stored}. No baseline was selected for the Project Baseline field, so this run wrote nothing baseline-side.${notes ? ` ${notes}` : ""}`
              : `Baseline rows stored: ${stored}. Sources used: ${kinds}.${notes ? ` ${notes}` : ""}`;
        const fa =
          result.baselineRead === false
            ? `ردیف‌های مبنا ذخیره‌شده: ${stored}. فیلد «مبنای پروژه» خوانده نشد، پس این اجرا هیچ منبعی را جمع نکرد و مقادیر ذخیره‌شدهٔ اجرای پیشین سر جایشان می‌مانند.`
            : kinds === ""
              ? `ردیف‌های مبنا ذخیره‌شده: ${stored}. برای فیلد «مبنای پروژه» مبنایی انتخاب نشده بود، پس این اجرا چیزی از سمت مبنا ننوشت.${notes ? ` ${notes}` : ""}`
              : `ردیف‌های مبنا ذخیره‌شده: ${stored}. منابع استفاده‌شده: ${kinds}.${notes ? ` ${notes}` : ""}`;
        return `<p class="cp-dialog-note" data-summarize-baseline-run>${esc(t(locale, en, fa))}</p>`;
      })();
  const resultErrors = (result?.errors ?? [])
    .map((issue) => `<tr data-summarize-error="${esc(issue.projectId ?? "")}"><td>${esc(issue.projectId ?? t(locale, "(unknown project)", "(پروژهٔ نامعلوم)"))}</td><td>${esc(issue.code)}</td></tr>`)
    .join("");
  const resultBody = result
    ? `<fieldset class="cp-dialog-group" data-summarize-result>
        <legend>${esc(t(locale, "Last run", "آخرین اجرا"))}</legend>
        <p class="cp-dialog-note" data-summarize-result-verdict>${esc(t(locale, `Scope ${result.scope ?? "not stated"}: ${result.projectsRun ?? 0} project(s) written, ${result.projectsFailed ?? 0} failed, ${result.rowsWritten ?? 0} rows stored.`, `دامنه «${result.scope ?? "بدون اعلام"}»: ${result.projectsRun ?? 0} پروژه نوشته شد، ${result.projectsFailed ?? 0} ناموفق، ${result.rowsWritten ?? 0} ردیف ذخیره شد.`))}</p>
        ${baselineRunLine}
        ${resultErrors ? `<table class="cp-dialog-table" data-summarize-error-table><thead><tr><th>${esc(t(locale, "Project", "پروژه"))}</th><th>${esc(t(locale, "Code", "کد"))}</th></tr></thead><tbody>${resultErrors}</tbody></table>` : ""}
        ${projectRows ? `<table class="cp-dialog-table" data-summarize-project-table><thead><tr><th>${esc(t(locale, "Project ID", "شناسهٔ پروژه"))}</th><th>${esc(t(locale, "Name", "نام"))}</th><th>${esc(t(locale, "Outcome", "نتیجه"))}</th></tr></thead><tbody>${projectRows}</tbody></table>` : ""}
      </fieldset>`
    : projectRows
      ? `<fieldset class="cp-dialog-group" data-summarize-projects>
          <legend>${esc(t(locale, "Projects in scope", "پروژه‌های در دامنه"))}</legend>
          <table class="cp-dialog-table" data-summarize-project-table><thead><tr><th>${esc(t(locale, "Project ID", "شناسهٔ پروژه"))}</th><th>${esc(t(locale, "Name", "نام"))}</th><th>${esc(t(locale, "Outcome", "نتیجه"))}</th></tr></thead><tbody>${projectRows}</tbody></table>
          <p class="cp-dialog-note">${esc(t(locale, "The list is the visible projects the summarize catalogue answers; Open Projects adds the tabs this browser holds, and All Projects rolls the visible set the server authorises.", "فهرست، پروژه‌های دیدنی است که دفترچهٔ خلاصه‌سازی پاسخ می‌دهد؛ گزینهٔ Open Projects زبانه‌های همین مرورگر را می‌افزاید و All Projects مجموعهٔ دیدنی مجاز توسط سرور را خلاصه می‌کند."))}</p>
        </fieldset>`
      : "";
  return shell(
    locale,
    "summarize",
    t(locale, "Summarize", "خلاصه‌سازی"),
    `<p class="cp-dialog-note" data-summarize-command>${esc(t(locale, "Help's Tools > Summarize rolls up resource quantity and cost from the WBS and saves the new summary values to the project register, overwriting any previously calculated summary values.", "ابزار Summarize در Help مقدار منابع و هزینه را از WBS جمع می‌کند و مقادیر جدید خلاصه را در دفترچهٔ پروژه ذخیره می‌کند و جایگزین مقادیر محاسبه‌شدهٔ پیشین می‌شود."))}</p>
      ${state?.error ? `<p class="cp-dialog-error" data-summarize-error>${esc(state.error)}</p>` : ""}
      ${state?.runError ? `<p class="cp-dialog-error" data-summarize-run-error>${esc(state.runError)}</p>` : ""}
      ${storeMissing ? `<p class="cp-dialog-error" data-summarize-store-missing>${esc(t(locale, "SUMMARIZE_STORE_UNAVAILABLE — this deployment has no summary register, so Run cannot save anything.", "SUMMARIZE_STORE_UNAVAILABLE — این استقرار دفترچهٔ خلاصه‌سازی ندارد، پس Run چیزی برای ذخیره ندارد."))}</p>` : ""}
      <fieldset class="cp-dialog-group" data-summarize-scope>
        <legend>${esc(t(locale, "Projects to summarize", "پروژه‌های مورد خلاصه‌سازی"))}</legend>
        ${scopeRows}
      </fieldset>
      <fieldset class="cp-dialog-group" data-summarize-settings>
        <legend>${esc(t(locale, "Summarized Data", "داده‌های خلاصه‌شده"))}</legend>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Summarize to WBS Level", "خلاصه‌سازی تا سطح WBS"))}</span>
          <input type="number" name="summarizeToWbsLevel" min="1" step="1" value="${esc(draft.summarizeToWbsLevel)}"${busy ? " disabled" : ""} /></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Last Summarized On", "آخرین خلاصه‌سازی در"))}</span>
          <output data-summarize-last-run>${lastRunOn === null ? esc(t(locale, "never summarized", "هرگز خلاصه نشده")) : esc(lastRunOn)}</output></label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Start at WBS node", "شروع از گره WBS"))}</span>
          <select name="summarizeStartingWbs"${busy ? " disabled" : ""}>
            <option value=""${draft.startingWbsId === "" ? " selected" : ""}>${esc(t(locale, "Whole breakdown (no start node)", "ساختار کامل (بدون گره شروع)"))}</option>
            ${wbsOptions}
          </select></label>
        <p class="cp-dialog-note">${esc(t(locale, "Help's fields come from Enterprise, Projects, Project Details, Settings; a deeper node than the level above is left unsummarized, and the level Run sends is stored with the values.", "فیلدهای Help از Enterprise، Projects، Project Details، Settings می‌آیند؛ گرهٔ عمیق‌تر از سطح بالا خلاصه نمی‌شود و سطحی که Run می‌فرستد با مقادیر ذخیره می‌گردد."))}</p>
      </fieldset>
      <fieldset class="cp-dialog-group" data-summarize-periods>
        <legend>${esc(t(locale, "Summarization periods (Admin, Preferences, Options)", "دوره‌های خلاصه‌سازی (Admin، Preferences، Options)"))}</legend>
        <p class="cp-dialog-note" data-summarize-periods-state>${esc(t(locale, periodsState.en, periodsState.fa))}</p>
        <p class="cp-dialog-note" data-summarize-periods-rule>${esc(t(locale, periodsRule.en, periodsRule.fa))}</p>
      </fieldset>
      <fieldset class="cp-dialog-group" data-summarize-baseline>
        <legend>${esc(t(locale, "Project Baseline (Assign Baselines)", "مبنای پروژه (انتساب خطوط مبنا)"))}</legend>
        ${baselineBody}
      </fieldset>
      <fieldset class="cp-dialog-group" data-summarize-rollup>
        <legend>${esc(t(locale, "Summary values stored for this project", "مقادیر خلاصهٔ ذخیره‌شدهٔ این پروژه"))}</legend>
        ${nodeBody}
      </fieldset>
      <fieldset class="cp-dialog-group" data-summarize-spreads>
        <legend>${esc(t(locale, "Resource spreads stored by period", "spreadهای منابع ذخیره‌شده به تفکیک دوره"))}</legend>
        ${spreadBody}
        ${removalBody}
      </fieldset>
      <fieldset class="cp-dialog-group" data-summarize-fields>
        <legend>${esc(t(locale, "Help behaviours", "رفتارهای Help"))}</legend>
        <p class="cp-dialog-note" data-summarize-applied>${esc(t(locale, `Rolled by this engine: ${appliedFields.map((field) => field.helpName).join(", ") || "none stated"}.`, `با این موتور جمع می‌شود: ${appliedFields.map((field) => field.helpName).join("، ") || "هیچ‌کدام اعلام نشده"}.`))}</p>
        ${unsupportedRows ? `<table class="cp-dialog-table" data-summarize-unsupported-table><thead><tr><th>${esc(t(locale, "Help field", "فیلد Help"))}</th><th>${esc(t(locale, "Why it is unavailable here", "چرا اینجا در دسترس نیست"))}</th></tr></thead><tbody>${unsupportedRows}</tbody></table>` : ""}
        <p class="cp-dialog-note">${esc(t(locale, "A behaviour listed above is not offered by any control in this dialog; the register states the reason instead of the surface guessing one.", "هر رفتاری که در بالا آمده است با هیچ کنترلی در این دیالوگ ارائه نمی‌شود؛ دفترچه دلیل را اعلام می‌کند نه سطح برنامه."))}</p>
      </fieldset>
      <div class="cp-dialog-buttons">
        <button type="submit" class="cp-dialog-primary" name="summarizeAction" value="run" data-summarize-run${canRun ? "" : " disabled"}>${esc(t(locale, "Run", "اجرا"))}</button>
        <button type="submit" name="summarizeAction" value="reload" data-summarize-reload${busy ? " disabled" : ""}>${esc(t(locale, "Reload catalogue", "بازخوانی دفترچه"))}</button>
        ${removalModes.length && !storeMissing
          ? `<button type="submit" name="summarizeAction" value="remove" data-summarize-remove${busy ? " disabled" : ""}>${esc(t(locale, "Remove selected spreads", "حذف spreadهای انتخاب‌شده"))}</button>`
          : ""}
      </div>
      ${resultBody}
      ${state?.busy ? `<p class="cp-dialog-note" data-summarize-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`,
  );
}

/**
 * Tools > Batch Reports (Help v26 p.16 flyout; dialog p.29445+ of pages.txt).
 * Help's two lists (batch membership left, report names right) become the
 * member editor: Assign/Remove are the add/remove buttons and the arrows
 * reorder the stored sequence. Run loops every member through the real report
 * engine and shows the per-member outcome, matching the stored contract where
 * each member produces its own immutable run.
 */
export function reportBatchesDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.reportBatches;
  const draft = state?.draft ?? defaultReportBatchesDraft();
  const batches = state?.batches ?? [];
  const reports = state?.reports ?? [];
  const editing = batches.find((item) => item.batchId === draft.editing) ?? null;
  const memberIds = new Set(draft.reportIds);
  const available = reports.filter((item) => !memberIds.has(item.reportId));
  const reportName = (reportId: string) =>
    reports.find((item) => item.reportId === reportId)?.name ?? reportId;
  const batchRows = batches
    .map(
      (batch) => `<tr data-report-batch-row="${esc(batch.batchId)}"${draft.editing === batch.batchId ? ' class="is-active"' : ""}>
        <td>${esc(batch.name)} <span class="cp-dialog-note">(${esc(batch.batchId)})</span></td>
        <td>${esc(batch.reportIds.map((id) => reportName(id)).join(" → "))}</td>
        <td>${esc(String(batch.revision))}</td>
        <td class="cp-dialog-actions">
          <button type="button" data-report-batch-edit="${esc(batch.batchId)}">${esc(t(locale, "Edit", "ویرایش"))}</button>
          <button type="button" data-report-batch-run="${esc(batch.batchId)}"${state?.busy ? " disabled" : ""}>${esc(t(locale, "Run", "اجرا"))}</button>
          <button type="button" data-report-batch-delete="${esc(batch.batchId)}"${state?.busy ? " disabled" : ""}>${esc(t(locale, "Delete", "حذف"))}</button>
        </td>
      </tr>`,
    )
    .join("");
  const list = batchRows
    ? `<table class="cp-dialog-table" data-report-batch-list><thead><tr><th>${esc(t(locale, "Batch", "دسته"))}</th><th>${esc(t(locale, "Reports in order", "گزارش‌ها به‌ترتیب"))}</th><th>${esc(t(locale, "Rev", "بازنگری"))}</th><th></th></tr></thead><tbody>${batchRows}</tbody></table>`
    : `<p class="cp-dialog-note" data-report-batch-empty>${esc(t(locale, "No batches stored yet.", "هنوز دسته‌ای ذخیره نشده است."))}</p>`;
  const availableRows = available
    .map(
      (item) =>
        `<li data-report-batch-available="${esc(item.reportId)}"><span>${esc(item.name)} <span class="cp-dialog-note">(${esc(item.reportId)})</span></span>
          <button type="button" data-report-batch-member-add="${esc(item.reportId)}">${esc(t(locale, "Assign", "انتساب"))}</button></li>`,
    )
    .join("");
  const memberRows = draft.reportIds
    .map(
      (id, index) =>
        `<li class="cp-wizard-field is-chosen" data-report-batch-member="${esc(id)}"><span>${esc(reportName(id))}</span>
          <button type="button" data-report-batch-member-move="${esc(id)}" data-direction="up"${index === 0 ? " disabled" : ""} aria-label="${esc(t(locale, "Move up", "جابجایی به بالا"))}">▲</button>
          <button type="button" data-report-batch-member-move="${esc(id)}" data-direction="down"${index === draft.reportIds.length - 1 ? " disabled" : ""} aria-label="${esc(t(locale, "Move down", "جابجایی به پایین"))}">▼</button>
          <button type="button" data-report-batch-member-remove="${esc(id)}">${esc(t(locale, "Remove", "برداشتن"))}</button></li>`,
    )
    .join("");
  const results = state?.results ?? null;
  const resultsTable = results
    ? `<table class="cp-dialog-table" data-report-batch-run-results><thead><tr><th>${esc(t(locale, "Report", "گزارش"))}</th><th>${esc(t(locale, "Outcome", "نتیجه"))}</th><th>${esc(t(locale, "Rows", "سطرها"))}</th></tr></thead><tbody>${results.results
        .map(
          (item) =>
            `<tr><td>${esc(reportName(item.reportId))}</td><td>${
              item.status === "stored"
                ? esc(t(locale, `Run ${item.runId} stored`, `اجرا ${item.runId} ذخیره شد`))
                : esc(t(locale, `Error: ${item.errorCode}`, `خطا: ${item.errorCode}`))
            }</td><td>${item.rowCount === null ? "—" : esc(String(item.rowCount))}</td></tr>`,
        )
        .join("")}</tbody></table>`
    : "";
  const reportsLoaded = reports.length > 0;
  return shell(
    locale,
    "report-batches",
    t(locale, "Batch Reports", "گزارش‌های دسته‌ای"),
    `<input type="hidden" name="reportBatchEditing" value="${esc(draft.editing)}">
      <input type="hidden" name="reportBatchMembers" value="${esc(draft.reportIds.join(","))}">
      ${list}
      ${resultsTable}
      ${state?.error ? `<p class="cp-dialog-error" data-report-batch-error>${esc(state.error)}</p>` : ""}
      <fieldset class="cp-dialog-group" data-report-batch-editor>
        <legend>${esc(editing ? t(locale, `Edit batch ${editing.batchId}`, `ویرایش دستهٔ ${editing.batchId}`) : t(locale, "Add batch", "افزودن دسته"))}</legend>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Batch ID", "شناسهٔ دسته"))}</span>
          <input type="text" name="reportBatchId" value="${esc(editing ? editing.batchId : draft.batchId)}"${editing ? " readonly" : ""} placeholder="BAT-MONTHLY">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Name", "نام"))}</span>
          <input type="text" name="reportBatchName" value="${esc(editing ? editing.name : draft.name)}" placeholder="${esc(t(locale, "Monthly package", "بستهٔ ماهانه"))}">
        </label>
        <p class="cp-dialog-note">${esc(t(locale, "Batch members are stored report definitions. Assign from the register list; the arrows set the run order.", "اعضای دسته تعاریف ذخیره‌شدهٔ گزارش‌اند. از فهرست ثبت انتساب دهید؛ پیکان‌ها ترتیب اجرا را تعیین می‌کنند."))}</p>
        <ul class="cp-wizard-fields">${availableRows || `<li class="cp-dialog-note">${esc(reportsLoaded ? t(locale, "Every register report is already in this batch.", "هر گزارش ثبت در این دسته هست.") : t(locale, "The report register is not loaded yet; close and reopen this dialog to load it.", "ثبت گزارش هنوز بارگذاری نشده؛ این گفت‌وگو را ببندید و دوباره باز کنید."))}</li>`}</ul>
        <ul class="cp-wizard-fields" data-report-batch-chosen>${memberRows || `<li class="cp-dialog-note">${esc(t(locale, "No members assigned yet.", "هنوز عضوی انتساب نیافته است."))}</li>`}</ul>
        <div class="cp-dialog-buttons">
          <button type="submit" class="cp-dialog-primary" name="reportBatchesAction" value="create"${editing || !draft.reportIds.length || !draft.batchId || !draft.name || state?.busy ? " disabled" : ""}>${esc(t(locale, "Add batch", "افزودن دسته"))}</button>
          <button type="submit" class="cp-dialog-primary" name="reportBatchesAction" value="save"${!editing || !draft.reportIds.length || !draft.name || state?.busy ? " disabled" : ""}>${esc(t(locale, "Store change", "ذخیرهٔ تغییر"))}</button>
          <button type="button" data-report-batch-cancel-edit${editing ? "" : " hidden"}>${esc(t(locale, "Cancel editing", "لغو ویرایش"))}</button>
        </div>
      </fieldset>
      ${state?.busy ? `<p class="cp-dialog-note" data-report-batch-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`,
  );
}

/**
 * CB-36 — Enterprise > Resource Codes / Project Codes (Help v26
 * engineering-v26 pages.txt:3535-3543 and :3564-3575, printed pp.38-39 of the
 * toolbar chapter; user-guide-v26 pages.txt:3641-3668 "Create project codes" /
 * "Create project code values" and the resource rows at :3706-3720).
 *
 * Both rows are the same stored dictionary addressed by its `subject_area`
 * column, so one builder renders both and only the area, the title and the
 * citation differ. Everything the dialog shows was read from GET /p6/codes and
 * everything it writes goes through POST /p6/codes, which is why the form offers
 * exactly the fields the contract persists: Help's Max Length, Shift Up/Down and
 * Delete have no column or route behind them (p6_code_repository.py:79-83,
 * :99-100), so the dialog names that limit instead of drawing controls that
 * could not store anything.
 *
 * The hierarchy note cites ch. 14 printed p. 72 in both of its halves - the footer-named page
 * whose "Code Separator:" entry defines the field - because that is the page the Admin Preferences
 * General tab notice cites for the same clause (workspace-administration.ts:5862). The bare
 * "p. 38" it carried before was the EPPM section coordinate, and inside this guide page 38 is the
 * Consent Notice tab; the Persian half cited ch. 12 printed p. 5, so one sentence offered two
 * numbers. workspace-code-dictionary.test.ts now reads the printed number back from the corpus.
 */
export function codeDictionaryDialogMarkup(optionsInput: DialogOptions, name: CodeDictionaryDialogName): string {
  const { locale } = optionsInput;
  const state = optionsInput.codeDictionaries?.[name] ?? null;
  // CB-36 shipped two windows and spelled their labels in a ternary; ADM-004p adds a third, so
  // the words come from one record the module owns (CODE_DICTIONARY_WINDOW_WORDS) and the two
  // sentences that were already witnessed stay byte-identical.
  const words = CODE_DICTIONARY_WINDOW_WORDS[name];
  const [kindEn, kindFa] = words.kind;
  const subjectArea = state?.subjectArea ?? CODE_DICTIONARY_SUBJECT_AREAS[name];
  const draft = state?.draft ?? { codeId: "", name: "", valueId: "", value: "", description: "" };
  const rows = state ? dictionaryRowsForRender(state) : [];
  const windowLabel = t(locale, words.title[0], words.title[1]);
  const valueCell = (record: P6CodeDefinitionRecord): string => record.values.length
    ? record.values
      .map((value) => `<div class="cp-dialog-code-value" data-code-value="${esc(value.valueId)}">${esc(value.value)}${value.description ? ` <span class="cp-dialog-note">— ${esc(value.description)}</span>` : ""}</div>`)
      .join("")
    : `<span class="cp-dialog-note">${esc(t(locale, "no values stored", "هیچ مقداری ذخیره نشده است"))}</span>`;
  const list = rows.length
    ? `<table class="cp-dialog-table" data-code-dictionary-list><thead><tr>
        <th>${esc(t(locale, "Code ID", "شناسهٔ کد"))}</th>
        <th>${esc(t(locale, "Name", "نام"))}</th>
        <th>${esc(t(locale, "Scope", "دامنه"))}</th>
        <th>${esc(t(locale, "Values", "مقادیر"))}</th>
      </tr></thead><tbody>${rows.map((record) => `<tr data-code-row="${esc(record.codeId)}">
        <td>${esc(record.codeId)}</td>
        <td>${esc(record.name)}</td>
        <td>${esc(record.subjectArea || "—")} / ${esc(record.scopeKind || "—")}</td>
        <td>${valueCell(record)}</td>
      </tr>`).join("")}</tbody></table>`
    : `<p class="cp-dialog-note" data-code-dictionary-empty>${esc(state?.read
      ? t(
        locale,
        `No ${kindEn} codes are stored in ${words.store[0]} yet. Define the first one below; this window lists what the project service returns and never shows a sample row.`,
        `هنوز هیچ کد ${kindFa}‌ای در ${words.store[1]} ذخیره نشده است. نخستین کد را در فرم پایین تعریف کنید؛ این پنجره فقط آنچه سرویس پروژه برمی‌گرداند را فهرست می‌کند، نه نمونهٔ آزمایشی.`,
      )
      : t(
        locale,
        "The dictionary has not been read from the project service yet. Reload reads it again.",
        "فرهنگ واژگان هنوز از سرویس پروژه خوانده نشده است. بارگذاری دوباره آن را می‌خواند.",
      ))}</p>`;
  const [refusalEn, refusalFa] = state?.refusal ? describeCodeDictionaryError(state.refusal.code) : ["", ""];
  const notice = state?.storedCodeId
    ? t(
      locale,
      `Stored the ${kindEn} code ${state.storedCodeId}. The dictionary read returned it, so it is listed above.`,
      `کد ${kindFa} «${state.storedCodeId}» ذخیره شد؛ خواندن فرهنگ واژگان آن را برگرداند، پس در فهرست بالا است.`,
    )
    : null;
  return shell(
    locale,
    name,
    windowLabel,
    `<input type="hidden" name="codeDictionaryArea" value="${esc(subjectArea)}">
      ${list}
      ${notice ? `<p class="cp-dialog-note" data-code-dictionary-notice role="status">${esc(notice)}</p>` : ""}
      ${state?.refusal ? `<p class="cp-dialog-error" data-code-dictionary-refusal role="alert">${esc(t(locale, refusalEn, refusalFa))}</p>` : ""}
      ${state?.error ? `<p class="cp-dialog-error" data-code-dictionary-error role="alert">${esc(t(locale, ...describeCodeDictionaryError(state.error)))}</p>` : ""}
      <fieldset class="cp-dialog-group" data-code-dictionary-editor>
        <legend>${esc(t(locale, `Add ${kindEn} code`, `افزودن کد ${kindFa}`))}</legend>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Code ID", "شناسهٔ کد"))}</span>
          <input type="text" name="codeId" value="${esc(draft.codeId)}" placeholder="DISCIPLINE" autocomplete="off">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Name", "نام"))}</span>
          <input type="text" name="name" value="${esc(draft.name)}" placeholder="${esc(t(locale, "Discipline", "رشتهٔ کاری"))}" autocomplete="off">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "First value ID", "شناسهٔ نخستین مقدار"))}</span>
          <input type="text" name="valueId" value="${esc(draft.valueId)}" placeholder="CW" autocomplete="off">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "First value", "نخستین مقدار"))}</span>
          <input type="text" name="value" value="${esc(draft.value)}" placeholder="${esc(t(locale, "Civil works", "کارهای عمرانی"))}" autocomplete="off">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Value description (optional)", "توضیح مقدار (اختیاری)"))}</span>
          <input type="text" name="description" value="${esc(draft.description)}" autocomplete="off">
        </label>
        <div class="cp-dialog-buttons" data-dialog-apply>
          <button type="submit" class="cp-dialog-primary" name="codeDictionaryAction" value="create"${state?.busy ? " disabled" : ""}>${esc(t(locale, "Add", "افزودن"))}</button>
          <button type="submit" name="codeDictionaryAction" value="reload"${state?.busy ? " disabled" : ""}>${esc(t(locale, "Reload", "بارگذاری دوباره"))}</button>
        </div>
      </fieldset>
      <p class="cp-dialog-note" data-code-dictionary-hierarchy>${esc(t(
        locale,
        (state?.separator ?? "") === ""
          ? `No code separator is stored on the General tab of Admin Preferences, so every value here is one hierarchy level and no code-tree ceiling binds it. A separator typed there splits a value into levels (Help p. 72) and the Data Limits tab then bounds the levels each of the five code trees may reach (pp. 44-45).`
          : codeHierarchy(draft.value, state?.separator ?? "").depth > 1
            ? `The stored code separator "${state?.separator}" splits this value into ${codeHierarchy(draft.value, state?.separator ?? "").depth} levels (Help p. 72). The Data Limits tab allows ${state?.levelCeiling ?? "the stored"} levels for this code tree, so a value one level deeper is refused by the project service - every session but the platform owner's, which no ceiling binds.`
            : `The stored code separator "${state?.separator}" is what gives a value its levels (Help p. 72); this one is level 1, and the Data Limits tab allows ${state?.levelCeiling ?? "the stored"} levels for this code tree.`,
        (state?.separator ?? "") === ""
          ? "در برگهٔ General of Admin Preferences هیچ جداکنندهٔ کدی ذخیره نشده است، پس هر مقدار اینجا یک سطح سلسله‌مراتب دارد و هیچ سقفی درخت کد را محدود نمی‌کند. جداکننده در همان‌جا یک مقدار را به سطوح می‌شکافد (Help ص ۷۲) و برگهٔ Data Limits بعد تعداد مجاز سطوح هر یک از پنج درخت کد را تعیین می‌کند (صص ۴۴-۴۵)."
          : codeHierarchy(draft.value, state?.separator ?? "").depth > 1
            ? `جداکنندهٔ کد ذخیره‌شده «${state?.separator}» این مقدار را به ${codeHierarchy(draft.value, state?.separator ?? "").depth} سطح می‌شکافد (Help ص ۷۲). برگهٔ Data Limits برای این درخت کد ${state?.levelCeiling ?? "سقف ذخیره‌شده"} سطح مجاز می‌گذارد، پس مقداری یک سطح عمیق‌تر از سوی سرویس پروژه رد می‌شود — به‌جز نشست مالک سامانه که هیچ سقفی او را محدود نمی‌کند.`
            : `جداکنندهٔ کد ذخیره‌شده «${state?.separator}» همان چیزی است که به یک مقدار سطح می‌دهد (Help ص ۷۲)؛ این مقدار در سطح ۱ است و برگهٔ Data Limits برای این درخت کد ${state?.levelCeiling ?? "سقف ذخیره‌شده"} سطح مجاز می‌گذارد.`,
      ))}</p>
      <p class="cp-dialog-note" data-code-dictionary-limits>${esc(t(
        locale, words.absent[0], words.absent[1],
      ))}</p>
      ${words.scopeNote ? `<p class="cp-dialog-note" data-code-dictionary-scope>${esc(t(
        locale, words.scopeNote[0], words.scopeNote[1],
      ))}</p>` : ""}
      ${state?.busy ? `<p class="cp-dialog-note" data-code-dictionary-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`,
  );
}

/**
 * Tools > Publish (Help v26 p.16; Publish procedure p.22913-22919, the
 * "published layouts are a snapshot" warning p.22790-22795). Help's Publish
 * rows write snapshot HTML of layouts to a project web site served by the P6
 * EPPM web tier. This deployment exposes no publishing endpoint, so each row
 * opens one announcement dialog that names what Help promises and what is
 * genuinely absent, instead of a form that would pretend to publish.
 */
export function publishAnnouncementDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  return shell(
    locale,
    "publish-announcement",
    t(locale, "Publish", "انتشار"),
    `<p class="cp-dialog-note" data-publish-announcement>${esc(
      t(
        locale,
        "Help v26 publishes layouts as a snapshot: Tools > Publish > Project Web Site writes HTML files of the chosen layouts to a project web site, and Publish > Activity Layouts / Tracking Layouts select the layouts whose snapshot is written. Published layouts are not interactive - they are a snapshot of your project.",
        "Help نسخهٔ ۲۶ چیدمان‌ها را به‌صورت عکس فوری منتشر می‌کند: Tools > Publish > Project Web Site پرونده‌های HTML چیدمان‌های انتخاب‌شده را در وب‌سایت پروژه می‌نویسد و Publish > Activity Layouts / Tracking Layouts چیدمان‌هایی را انتخاب می‌کنند که عکس فوری‌شان نوشته می‌شود. چیدمان منتشرشده تعاملی نیست - عکس فوری پروژهٔ شماست.",
      ),
    )}</p>
    <p class="cp-dialog-error" data-publish-missing>${esc(
      t(
        locale,
        "This Engineering deployment has no publishing endpoint: the snapshot writer and the project web site belong to the EPPM web tier, which is not part of this workspace. Publishing is announced here and not implemented; no file is written.",
        "این محیط مهندسی هیچ پایانهٔ انتشار ندارد: نویسندهٔ عکس فوری و وب‌سایت پروژه در لایهٔ وب EPPM است که بخشی از این محیط کار نیست. انتشار اینجا اعلام می‌شود و پیاده‌سازی نمی‌شود؛ هیچ پرونده‌ای نوشته نمی‌شود.",
      ),
    )}</p>`,
  );
}

/**
 * The register both Select-Layouts-to-Publish dialogs show. Help gives each dialog its
 * own column set - `Activity View Name` for Activity Layouts (pages.txt:35611-35618,
 * printed p.147 of 187), `Tracking Layout` and `Display Type` for Tracking Layouts
 * (pages.txt:36279-36286, printed p.161 of 187) - so `kind` decides the header, and
 * nothing else is rendered as a column. Every row comes from the stored register, and a
 * register that returned nothing says so instead of showing an empty table.
 */
function publishLayoutRowsTable(state: PublishLayoutsDialogState, locale: string): string {
  const kind = state.kind;
  const ordered = sortPublishRows(state.rows, state.draft.sort);
  if (!ordered.length) {
    return `<p class="cp-dialog-note" data-publish-layouts-empty>${esc(
      kind === "activity"
        ? t(locale, "No activity layouts are stored for this project.", "هیچ چیدمان فعالیتی برای این پروژه ذخیره نشده است.")
        : t(locale, "No tracking layouts are stored for this project.", "هیچ چیدمان رهگیری‌ای برای این پروژه ذخیره نشده است."),
    )}</p>`;
  }
  const arrow = state.draft.sort === "asc" ? "▲" : state.draft.sort === "desc" ? "▼" : "";
  const displayTypeHeader = kind === "tracking"
    ? `<th><button type="submit" name="publishTrackingLayoutsAction" value="sort" data-publish-sort-display-type aria-label="${esc(t(locale, "Sort by Display Type", "ترتیب بر اساس نوع نمایش"))}">${esc(t(locale, "Display Type", "نوع نمایش"))}</button><span data-publish-sort-direction="${esc(state.draft.sort)}">${arrow}</span></th>`
    : "";
  const header = kind === "activity"
    ? `<tr><th>${esc(t(locale, "Activity View Name", "نام نمای فعالیت"))}</th><th></th></tr>`
    : `<tr><th>${esc(t(locale, "Tracking Layout", "چیدمان رهگیری"))}</th>${displayTypeHeader}<th></th></tr>`;
  const rows = ordered
    .map((row) => {
      const picked = state.draft.selected.includes(row.id);
      const cells = kind === "activity"
        ? `<td>${esc(row.name)}</td>`
        : `<td>${esc(row.name)}</td><td>${esc(row.displayType ?? "")}</td>`;
      return `<tr data-publish-layout-row="${esc(row.id)}">
        ${cells}
        <td class="cp-dialog-actions"><label class="cp-dialog-row"><input type="checkbox" name="publishLayoutPick" value="${esc(row.id)}"${picked ? " checked" : ""}${state.busy ? " disabled" : ""} aria-label="${esc(t(locale, "Select", "انتخاب"))}: ${esc(row.name)}"></label></td>
      </tr>`;
    })
    .join("");
  return `<table class="cp-register-table" data-publish-layout-list><thead>${header}</thead><tbody>${rows}</tbody></table>`;
}

function publishLayoutWrittenNote(state: PublishLayoutsDialogState, locale: string): string {
  if (!state.written.length) return "";
  const files = state.written.map((item) => `${item.fileName} (${item.rowCount} × ${item.columnCount})`).join(", ");
  return `<p class="cp-dialog-note" data-publish-layout-written>${esc(
    t(
      locale,
      `Snapshot written this session: ${files}. The browser's download folder is the location; each file is the layout as of this moment and does not update with the schedule.`,
      `عکس فوری نوشته‌شده در این نشست: ${files}. مقصد، پوشهٔ دانلود خودِ مرورگر است؛ هر پرونده همان چیدمان در این لحظه است و با زمان‌بندی به‌روز نمی‌شود.`,
    ),
  )}</p>`;
}

/**
 * Tools > Publish > Activity Layouts (Help v26 printed p.147 of 187; the procedure is
 * pages.txt:22913-22918). Help's Select button hands the chosen layouts to the publishing
 * writer; this workspace has no web tier to write into, so Select writes one snapshot
 * document per chosen layout through the browser's download - the same path the layout
 * export and the activities workbook already use. That substitution is recorded against
 * ENG-KEY-K104 as a proposed DOCUMENTED DIVERGENCE, not applied to the register.
 */
export function publishActivityLayoutsDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.publishActivityLayouts ?? null;
  const body = state
    ? `${publishLayoutRowsTable(state, locale)}
      ${state.error ? `<p class="cp-dialog-error" data-publish-layouts-error>${esc(state.error)}</p>` : ""}
      ${publishLayoutWrittenNote(state, locale)}
      <p class="cp-dialog-note">${esc(
        t(
          locale,
          "Pick the layouts to publish, then click Select. The columns of the published page are the ones the layout defines, and the rows are the project's activities whatever the current filters hide.",
          "چیدمان‌های مورد نظر را علامت بزنید، سپس Select را بزنید. ستون‌های صفحهٔ منتشرشده همان‌هایی است که چیدمان تعریف می‌کند و ردیف‌ها فعالیت‌های پروژه‌اند، فارغ از اینکه فیلترهای فعلی چه چیزی را پنهان کرده‌اند.",
        ),
      )}</p>
      ${state.busy ? `<p class="cp-dialog-note" data-publish-layouts-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`
    : `<p class="cp-dialog-note" data-publish-layouts-loading>${esc(
        t(locale, "Reading the stored activity layouts…", "در حال خواندن چیدمان‌های فعالیت ذخیره‌شده…"),
      )}</p>`;
  return shell(
    locale,
    "publish-activity-layouts",
    t(locale, "Select Activity Layouts to Publish", "انتخاب چیدمان‌های فعالیت برای انتشار"),
    body,
    false,
    `<div class="cp-dialog-buttons">
      <button type="submit" class="cp-dialog-primary" name="publishActivityLayoutsAction" value="select"${state?.busy || !state?.draft.selected.length ? " disabled" : ""}>${esc(t(locale, "Select", "انتخاب"))}</button>
      <button type="submit" name="publishActivityLayoutsAction" value="reload"${state?.busy ? " disabled" : ""}>${esc(t(locale, "Reload", "بازخوانی"))}</button>
      <button type="button" data-dialog-cancel>${esc(t(locale, "Close", "بستن"))}</button>
    </div>`,
  );
}

/**
 * Tools > Publish > Tracking Layouts (Help v26 printed p.161 of 187; the procedure is
 * pages.txt:22922-22927). Help's own words for the second column - "Display Type: Lists
 * each tracking layout's display type. To sort the display, click the Display Type column
 * label" - are what the header button does: it reorders these rows and writes nothing,
 * which the witness checks by re-reading the stored list after the sort.
 */
export function publishTrackingLayoutsDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.publishTrackingLayouts ?? null;
  const body = state
    ? `${publishLayoutRowsTable(state, locale)}
      ${state.error ? `<p class="cp-dialog-error" data-publish-layouts-error>${esc(state.error)}</p>` : ""}
      ${publishLayoutWrittenNote(state, locale)}
      <p class="cp-dialog-note">${esc(
        t(
          locale,
          "Pick the layouts to publish, then click Select. Click the Display Type label to sort this list; the stored layout is not changed by sorting.",
          "چیدمان‌های مورد نظر را علامت بزنید، سپس Select را بزنید. برای ترتیب دادن این فهرست روی برچسب Display Type کلیک کنید؛ مرتب‌سازی چیدمان ذخیره‌شده را تغییر نمی‌دهد.",
        ),
      )}</p>
      ${state.busy ? `<p class="cp-dialog-note" data-publish-layouts-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`
    : `<p class="cp-dialog-note" data-publish-layouts-loading>${esc(
        t(locale, "Reading the stored tracking layouts…", "در حال خواندن چیدمان‌های رهگیری ذخیره‌شده…"),
      )}</p>`;
  return shell(
    locale,
    "publish-tracking-layouts",
    t(locale, "Select Tracking Layouts to Publish", "انتخاب چیدمان‌های رهگیری برای انتشار"),
    body,
    false,
    `<div class="cp-dialog-buttons">
      <button type="submit" class="cp-dialog-primary" name="publishTrackingLayoutsAction" value="select"${state?.busy || !state?.draft.selected.length ? " disabled" : ""}>${esc(t(locale, "Select", "انتخاب"))}</button>
      <button type="submit" name="publishTrackingLayoutsAction" value="reload"${state?.busy ? " disabled" : ""}>${esc(t(locale, "Reload", "بازخوانی"))}</button>
      <button type="button" data-dialog-cancel>${esc(t(locale, "Close", "بستن"))}</button>
    </div>`,
  );
}

/**
 * The five stored WBS facts, named the way the chart box names them. Both the User
 * Preferences fieldset and View > Chart Box Template read this one table, so a field cannot
 * be offered under two different names by two dialogs.
 */
const CHART_BOX_FIELD_LABELS: Record<WbsChartBoxField, [string, string]> = {
  code: ["WBS Code", "کد WBS"],
  name: ["WBS Name", "نام WBS"],
  activities: ["Activities", "فعالیت‌ها"],
  sequence: ["Sequence", "ترتیب"],
  revision: ["Revision", "بازنگری"],
};

/**
 * View > Chart Box Template (Help v26 "Using Hot Keys" Alt-V, X at
 * docs/reference/help/engineering-v26/pages.txt:2119, PDF p.44 / printed p.15 of 93;
 * the dialog itself is "Chart Box Template dialog box" at pages.txt:29783-29795, PDF
 * p.555 / printed p.34 of 187; the procedure that puts it on the menu is
 * pages.txt:7180, "To change the displayed information, choose View, Chart Box Template,
 * then an information type").
 *
 * Help gives the dialog six named controls over an ordered list — Field Name, Width,
 * Height, Total Width, and Add / Delete / Shift Up / Shift Down — plus a Sample Box that
 * "Shows the data elements selected for the box, in the order in which they will appear in
 * the box". Nothing here is decorative: every row reads and writes the presentation the
 * WBS chart paints (apps/web/src/workspace-view.ts, renderWbsChart), the sample box uses
 * the chart's own `.cp-wbs-chart-node` class so the preview cannot drift from the product,
 * and each submit goes through readLayoutPatch, which saves the answer with the layout.
 *
 * The information types are the five stored WBS fields, because CUBI's chart box draws a
 * stored fact per line. Help's own sentence for the same surface is honest about this: "To
 * change the displayed information, choose View, Chart Box Template, then an information
 * type" — the palette is the data the product has, never a list of names it cannot draw.
 */
/**
 * Tools > Monitor Thresholds. Help v26 engineering-v26 printed p.103 of 187 (corpus
 * pages.txt:33364-33375) names five controls and this window renders exactly those: the choice
 * between the original monitor windows and a new one, the From Date / To Date pair that only the
 * new choice owns, and Monitor. Nothing else is claimed. The one addition is Reload, because the
 * readout counts the project's thresholds and a stale count would misstate what Monitor would run.
 *
 * The date pair is disabled, not hidden, under the original-windows choice: Help's sentence makes
 * them the new window's fields, and a reader that keeps their values under the other choice is the
 * CB-37 class of defect, so `readMonitorThresholdsForm` clears them and this markup reflects the
 * cleared draft rather than whatever the browser remembers.
 *
 * The result block states the ceiling in the user's terms. The shipped monitor contract takes no
 * date arguments, so a new window describes the batch this client ran instead of an argument the
 * server received; `windowCarriedToServer` in the stored result is the machine-visible fact the
 * register row quotes for PARTIAL.
 */
export function monitorThresholdsDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.monitorThresholds ?? null;
  const draft = state?.draft ?? defaultMonitorThresholdsDraft();
  const records = state?.records ?? null;
  const busy = state?.busy === true;
  const loading = records === null;
  const split = records ? splitMonitorTargets(records) : null;
  const isNew = draft.windowChoice === "new";
  const radio = (value: "original" | "new", label: { en: string; fa: string }, help: { en: string; fa: string }): string =>
    `<label class="cp-dialog-row" data-mt-choice="${value}"><span><input type="radio" name="${MONITOR_THRESHOLD_FORM_FIELDS.windowChoice}" value="${value}"${draft.windowChoice === value ? " checked" : ""}${busy ? " disabled" : ""} /> ${esc(t(locale, label.en, label.fa))}</span><span class="cp-dialog-note">${esc(t(locale, help.en, help.fa))}</span></label>`;
  const dateField = (
    marker: string,
    name: string,
    label: { en: string; fa: string },
  ): string =>
    `<label class="cp-dialog-row" data-mt-${marker}><span>${esc(t(locale, label.en, label.fa))}</span><input type="date" name="${name}" value="${esc(isNew ? (marker === "from" ? draft.fromDate : draft.toDate) : "")}"${isNew ? "" : " disabled"}${busy ? " disabled" : ""} /></label>`;
  const source = split
    ? t(
        locale,
        `${split.active.length} active and ${split.inactive.length} disabled thresholds in the open project.`,
        `${split.active.length} آستانهٔ فعال و ${split.inactive.length} غیرفعال در پروژهٔ باز وجود دارد.`,
      )
    : t(locale, "Loading the project's thresholds…", "در حال خواندن آستانه‌های پروژه…");
  const result = state?.result ?? null;
  const outcomeRows = (result?.outcomes ?? [])
    .map(
      (row) =>
        `<tr data-mt-outcome="${esc(row.thresholdId)}"><td>${esc(row.name)}</td><td>${row.ok ? esc(t(locale, "Monitored", "پایش شد")) : esc(t(locale, `Refused: ${row.code ?? "unknown"}`, `رد شد: ${row.code ?? "ناشناخته"}`))}</td><td>${row.run ? esc(row.run.level) : "—"}</td><td>${row.run?.generatedIssueId ? esc(row.run.generatedIssueId) : "—"}</td></tr>`,
    )
    .join("");
  const resultBody = !result
    ? ""
    : `<fieldset class="cp-dialog-group" data-mt-result>
        <legend>${esc(t(locale, "Last monitor run", "آخرین اجرای پایش"))}</legend>
        <p class="cp-dialog-note" data-mt-tally>${esc(t(locale, `${result.monitored} monitored, ${result.failed} refused, ${result.refusedInactive} disabled and not monitored.`, `${result.monitored} پایش شد، ${result.failed} رد شد، ${result.refusedInactive} غیرفعال بودند و پایش نشد.`))}</p>
        <p class="cp-dialog-note" data-mt-window>${result.window
          ? esc(t(locale, `Window run: ${result.window.from} to ${result.window.to}.`, `پنجرهٔ اجرا: از ${result.window.from} تا ${result.window.to}.`))
          : esc(t(locale, "Original threshold monitor windows.", "پنجره‌های پایش اصلی آستانه‌ها."))}</p>
        ${result.windowCarriedToServer === false
          ? `<p class="cp-dialog-note" data-mt-window-ceiling>${esc(t(locale, "The stored monitor contract records a run per threshold and takes no window argument, so the dates above describe this batch rather than a server-side range.", "قرارداد پایش ذخیره‌شده برای هر آستانه یک اجرا ثبت می‌کند و آرگومان پنجره نمی‌گیرد؛ بنابراین تاریخ‌های بالا این دسته را توصیف می‌کنند، نه یک بازه در کار."))}</p>`
          : ""}
        <p class="cp-dialog-note" data-mt-levels>${esc(t(locale, `Levels: ${result.levels.normal} normal, ${result.levels.warning} warning, ${result.levels.issue} issue, ${result.levels.unknown} unknown.`, `سطح‌ها: ${result.levels.normal} عادی، ${result.levels.warning} هشدار، ${result.levels.issue} مشکل، ${result.levels.unknown} نامعلوم.`))}</p>
        ${outcomeRows
          ? `<table class="cp-dialog-table" data-mt-outcome-table><thead><tr><th>${esc(t(locale, "Threshold", "آستانه"))}</th><th>${esc(t(locale, "Result", "نتیجه"))}</th><th>${esc(t(locale, "Level", "سطح"))}</th><th>${esc(t(locale, "Issue", "مشکل"))}</th></tr></thead><tbody>${outcomeRows}</tbody></table>`
          : `<p class="cp-dialog-note" data-mt-outcome-empty>${esc(t(locale, "Nothing was monitored. No active threshold was found in the register.", "هیچ آستانه‌ای پایش نشد؛ دفتر هیچ آستانهٔ فعالی ندارد."))}</p>`}
      </fieldset>`;
  return shell(
    locale,
    "monitor-thresholds",
    t(locale, "Monitor Thresholds", "پایش آستانه‌ها"),
    `<p class="cp-dialog-note" data-mt-source>${esc(source)}</p>
      ${state?.error ? `<p class="cp-dialog-error" data-mt-error>${esc(state.error)}</p>` : ""}
      <fieldset class="cp-dialog-group" data-mt-window-choice${loading || busy ? " disabled" : ""}>
        <legend>${esc(t(locale, "Threshold monitor window", "پنجرهٔ پایش آستانه"))}</legend>
        ${radio("original", { en: "Use original threshold monitor windows", fa: "از پنجره‌های پایش اصلی آستانه‌ها استفاده کن" }, { en: "Choose to monitor all thresholds with their original monitor time windows.", fa: "همهٔ آستانه‌ها با پنجره‌های زمانی پایش اصلی خودشان پایش می‌شوند." })}
        ${radio("new", { en: "Use new threshold monitor window", fa: "از پنجرهٔ پایش جدید آستانه‌ها استفاده کن" }, { en: "Choose to specify a new time window to monitor all thresholds.", fa: "یک بازهٔ زمانی جدید برای پایش همهٔ آستانه‌ها مشخص می‌کنی." })}
        ${dateField("from", MONITOR_THRESHOLD_FORM_FIELDS.fromDate, { en: "From Date", fa: "از تاریخ" })}
        ${dateField("to", MONITOR_THRESHOLD_FORM_FIELDS.toDate, { en: "To Date", fa: "تا تاریخ" })}
      </fieldset>
      <div class="cp-dialog-buttons">
        <button type="submit" class="cp-dialog-primary" name="monitorThresholdsAction" value="monitor"${busy || loading ? " disabled" : ""}>${esc(t(locale, "Monitor", "پایش"))}</button>
        <button type="submit" name="monitorThresholdsAction" value="reload"${busy ? " disabled" : ""}>${esc(t(locale, "Reload thresholds", "بازخوانی آستانه‌ها"))}</button>
      </div>
      ${state?.progress ? `<p class="cp-dialog-note" data-mt-progress>${esc(t(locale, `Monitoring ${state.progress.done} of ${state.progress.total}…`, `پایش ${state.progress.done} از ${state.progress.total}…`))}</p>` : ""}
      ${resultBody}
      ${busy ? `<p class="cp-dialog-note" data-mt-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`,
  );
}
/**
 * Help's dialog box lists From Date and To Date under "Use new threshold monitor window:"
 * (pages.txt:33364-33375), so the radio has to enable them where it is clicked; inputs that only
 * wake up after a button press read as a dead control. The stored draft still folds on submit, as
 * every dialog family does, and that is what decides what a batch runs - this paints only the
 * enable state Help describes. Going back to "original" clears both fields here because
 * readMonitorThresholdsForm drops them in the same situation, so what is painted and what is
 * stored cannot disagree: the CB-37 class of defect is a remembered value the dialog still shows
 * after the state has stopped holding it, and that is exactly what a one-sided clear would create.
 * The radios are inside the fieldset the markup disables while a batch runs, so a change event
 * cannot reach this mid-write and re-enable anything the render just disabled.
 */
export function syncMonitorThresholdsWindow(dialog: HTMLElement): void {
  const choice = dialog.querySelector<HTMLInputElement>(
    `input[name="${MONITOR_THRESHOLD_FORM_FIELDS.windowChoice}"]:checked`,
  )?.value;
  const isNew = choice === "new";
  for (const name of [MONITOR_THRESHOLD_FORM_FIELDS.fromDate, MONITOR_THRESHOLD_FORM_FIELDS.toDate]) {
    const input = dialog.querySelector<HTMLInputElement>(`input[name="${name}"]`);
    if (!input) return;
    input.disabled = !isNew;
    input.setAttribute("aria-disabled", String(!isNew));
    if (!isNew) input.value = "";
  }
}

export function chartBoxTemplateDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const wbs = optionsInput.presentation.wbs;
  const template = wbs.chartBoxTemplate;
  const remaining = WBS_CHART_BOX_FIELDS.filter((field) => !template.includes(field));
  const total = chartBoxTotalWidth(template, wbs.chartBoxSizes);
  const widest = chartBoxBoxWidth(template, wbs.chartBoxSizes);
  const single = template.length <= 1;
  // Help's Width and Height are numbers the user gives to one data element at a time
  // (pages.txt:29789-29790), so each row's controls are named for that element. Naming them all
  // `chartBoxWidth` is not a cosmetic choice: when the shell repaints after a layout write, the
  // browser re-creates the same-named group and restores one remembered value across it, so every
  // Width field silently shows the number the user typed last while the Sample Box and Total Width
  // still read the real sizes - and the next Apply posts that flattened grid. A name per row removes
  // the group the browser could spread, which is the only way the dialog can promise that what it
  // displays is what it stores. readLayoutPatch accepts both spellings.
  const rows = template.map((field) => {
    const size = wbs.chartBoxSizes[field] ?? DEFAULT_CHART_BOX_SIZES[field];
    return `<tr data-chart-box-row="${esc(field)}">
      <td data-chart-box-field-name><input type="hidden" name="chartBoxField" value="${esc(field)}">${esc(t(locale, ...CHART_BOX_FIELD_LABELS[field]))}</td>
      <td><input type="number" name="chartBoxWidth-${esc(field)}" min="${CHART_BOX_WIDTH_LIMITS.min}" max="${CHART_BOX_WIDTH_LIMITS.max}" step="1" value="${size.width}" data-chart-box-width aria-label="${esc(t(locale, `${CHART_BOX_FIELD_LABELS[field][0]} width`, `عرض ${CHART_BOX_FIELD_LABELS[field][1]}`))}"></td>
      <td><input type="number" name="chartBoxHeight-${esc(field)}" min="${CHART_BOX_HEIGHT_LIMITS.min}" max="${CHART_BOX_HEIGHT_LIMITS.max}" step="1" value="${size.height}" data-chart-box-height aria-label="${esc(t(locale, `${CHART_BOX_FIELD_LABELS[field][0]} height`, `ارتفاع ${CHART_BOX_FIELD_LABELS[field][1]}`))}"></td>
      <td><input type="radio" name="chartBoxSelected" value="${esc(field)}"${template[0] === field ? " checked" : ""} data-chart-box-selected aria-label="${esc(t(locale, "Select this data element", "انتخاب این عنصر داده"))}"></td>
    </tr>`;
  }).join("");
  const sample = template.map((field) => {
    const size = wbs.chartBoxSizes[field] ?? DEFAULT_CHART_BOX_SIZES[field];
    return `<span class="cp-wbs-chart-line" data-chart-box-sample-line="${esc(field)}" style="width:${size.width}px;min-height:${size.height}px">${esc(t(locale, ...CHART_BOX_FIELD_LABELS[field]))}</span>`;
  }).join("");
  const body = `<input type="hidden" name="chartBoxEditor" value="1">
    <p class="cp-dialog-note">${esc(t(
    locale,
    "Customize the chart box content and appearance for the boxes this project draws. The order below is the order the box paints.",
    "محتوا و ظاهر کادر نمودار را برای کادرهایی که این پروژه می‌کشد تنظیم کنید. ترتیبِ زیر همان ترتیبی است که کادر نقاشی می‌شود.",
  ))}</p>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Data elements in the box", "عناصر داده در کادر"))}</legend>
      <table class="cp-chart-box-grid" data-chart-box-grid>
        <thead>
          <tr>
            <th scope="col">${esc(t(locale, "Field Name", "نام فیلد"))}</th>
            <th scope="col">${esc(t(locale, "Width", "عرض"))}</th>
            <th scope="col">${esc(t(locale, "Height", "ارتفاع"))}</th>
            <th scope="col">${esc(t(locale, "Selected", "انتخاب‌شده"))}</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
        <tfoot>
          <tr>
            <th scope="row">${esc(t(locale, "Total Width", "مجموع عرض"))}</th>
            <td colspan="3" data-chart-box-total="${total}">${total} px</td>
          </tr>
        </tfoot>
      </table>
      <div class="cp-dialog-radios" role="group" aria-label="${esc(t(locale, "Box list actions", "عملیات فهرست کادر"))}">
        <label><span>${esc(t(locale, "Information type", "نوع اطلاعات"))}</span>
          <select name="chartBoxAddField" data-chart-box-add-field${remaining.length ? "" : " disabled"}>
            ${remaining.map((field) => `<option value="${esc(field)}">${esc(t(locale, ...CHART_BOX_FIELD_LABELS[field]))}</option>`).join("") || `<option value="">${esc(t(locale, "all types are in the box", "همهٔ انواع در کادر هستند"))}</option>`}
          </select>
        </label>
        <button type="submit" class="cp-dialog-apply" name="chartBoxAction" value="add" data-dialog-apply data-chart-box-add${remaining.length ? "" : ` disabled title="${esc(t(locale, "Every stored WBS field is already in the box.", "همهٔ فیلدهای ذخیره‌شدهٔ WBS از قبل در کادر هستند."))}"`}>${esc(t(locale, "Add", "افزودن"))}</button>
        <button type="submit" class="cp-dialog-apply" name="chartBoxAction" value="delete" data-dialog-apply data-chart-box-delete${single ? ` disabled title="${esc(t(locale, "A chart box keeps at least one data element.", "کادر نمودار دست‌کم یک عنصر داده را نگه می‌دارد."))}"` : ""}>${esc(t(locale, "Delete", "حذف"))}</button>
        <button type="submit" class="cp-dialog-apply" name="chartBoxAction" value="shift-up" data-dialog-apply data-chart-box-shift-up${single ? " disabled" : ""}>${esc(t(locale, "Shift Up", "انتقال به بالا"))}</button>
        <button type="submit" class="cp-dialog-apply" name="chartBoxAction" value="shift-down" data-dialog-apply data-chart-box-shift-down${single ? " disabled" : ""}>${esc(t(locale, "Shift Down", "انتقال به پایین"))}</button>
      </div>
      <p class="cp-dialog-note">${esc(t(
      locale,
      "Delete, Shift Up and Shift Down act on the selected row. Width and Height are in CSS pixels and reach the painted box; Total Width is the sum of the widths, and the box itself is as wide as its widest element.",
      "حذف، انتقال به بالا و انتقال به پایین روی ردیفِ انتخاب‌شده اعمال می‌شوند. عرض و ارتفاع به پیکسل CSS هستند و روی کادرِ نقاشی‌شده اثر می‌کنند؛ مجموع عرض جمعِ عرض‌هاست و خودِ کادر به اندازهٔ پهناورترین عنصرش پهنا دارد.",
    ))}</p>
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Sample Box", "نمونهٔ کادر"))}</legend>
      <div class="cp-chart-box-sample-wrap">
        <span class="cp-wbs-chart-node" data-chart-box-sample data-chart-box-sample-total="${total}" style="--cp-wbs-chart-width:${widest}px">${sample}</span>
      </div>
    </fieldset>`;
  return shell(locale, "chart-box-template", t(locale, "Chart Box Template", "الگو کادر نمودار"), body);
}

/**
 * Help's grid holds one Width and one Height per data element (pages.txt:29789-29790), so the row as
 * rendered is the answer the dialog must show. Chromium does not agree: it restores values into
 * controls that are re-created under a name it has seen, and a submit posts the live property rather
 * than the value="" attribute - which is how a grid rendered from correct per-element sizes can end up
 * displaying one size on every row, and store it on the next Apply. Naming each control for its
 * element (see chartBoxTemplateDialogMarkup) removes the group the browser could spread; this helper
 * still re-pins every control to what the render declared, and re-derives the read-outs from those
 * same controls, so the dialog cannot display one number and post another.
 */
export function syncChartBoxInputs(dialog: HTMLElement): void {
  const grid = dialog.querySelector<HTMLElement>("[data-chart-box-grid]");
  if (!grid) return;
  for (const input of dialog.querySelectorAll<HTMLInputElement>("input[data-chart-box-width], input[data-chart-box-height]")) {
    const declared = input.getAttribute("value") ?? "";
    if (declared && input.value !== declared) input.value = declared;
  }
  const radios = [...dialog.querySelectorAll<HTMLInputElement>('input[name="chartBoxSelected"]')];
  const wanted = radios.find((radio) => radio.hasAttribute("checked")) ?? radios[0];
  for (const radio of radios) radio.checked = radio === wanted;
  const addSelect = dialog.querySelector<HTMLSelectElement>('select[name="chartBoxAddField"]');
  if (addSelect && !addSelect.disabled) {
    const first = [...addSelect.options].find((option) => option.value);
    if (first && addSelect.value !== first.value) addSelect.value = first.value;
  }
  const rows = [...grid.querySelectorAll<HTMLElement>("[data-chart-box-row]")];
  const sizeOf = (row: HTMLElement | undefined, kind: "width" | "height") =>
    Number(row?.querySelector<HTMLInputElement>(`input[data-chart-box-${kind}]`)?.value);
  let total = 0;
  let widest = 0;
  for (const row of rows) {
    const width = sizeOf(row, "width");
    if (Number.isFinite(width)) {
      total += width;
      if (width > widest) widest = width;
    }
  }
  // The Sample Box is Help's preview of this very grid, so it follows the controls rather than the
  // numbers the render happened to start from.
  for (const line of dialog.querySelectorAll<HTMLElement>("[data-chart-box-sample-line]")) {
    const row = rows.find((item) => item.dataset.chartBoxRow === line.dataset.chartBoxSampleLine);
    if (!row) continue;
    const width = sizeOf(row, "width");
    const height = sizeOf(row, "height");
    if (Number.isFinite(width)) line.style.width = `${width}px`;
    if (Number.isFinite(height)) line.style.minHeight = `${height}px`;
  }
  const totalCell = grid.querySelector<HTMLElement>("[data-chart-box-total]");
  if (totalCell) {
    totalCell.setAttribute("data-chart-box-total", String(total));
    totalCell.textContent = `${total} px`;
  }
  const sample = dialog.querySelector<HTMLElement>("[data-chart-box-sample]");
  if (sample) {
    sample.setAttribute("data-chart-box-sample-total", String(total));
    // The node is the chart's own class, so the box width travels the same way the product sets it.
    sample.style.setProperty("--cp-wbs-chart-width", `${widest}px`);
  }
}

/**
 * File > Select Project Portfolio (Help v26 "Using Hot Keys" Alt-F, L at
 * docs/reference/help/engineering-v26/pages.txt:2062; dialog description
 * pages.txt:2853-2862; procedure pages.txt:6750-6759; the Open Project dialog's filter
 * sentence pages.txt:33562).
 *
 * The rows are the server's answer, never a browser-side list: CUBI replaces P6's EPS with
 * Business Domain (src/construction_pm/application/project_lifecycle.py:87-90), so
 * `derive_portfolios` reads them off this tenant's persisted projects and each row carries the
 * count of projects that actually have it. Help's "click Yes" step is Help's own confirmation
 * that opening a portfolio closes the projects that are open; in a browser module the open
 * projects are this client's tabs, so the dialog says that plainly instead of claiming a server
 * closed anything.
 */
export function selectPortfolioDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const state = optionsInput.portfolio ?? null;
  const selection = state?.selection ?? null;
  const draftKey = state?.draftKey ?? ALL_PORTFOLIO_KEY;
  const busy = state?.busy === true;
  const options = selection?.portfolios ?? [];
  const rows = options
    .map(
      (option) =>
        `<label class="cp-dialog-row" data-portfolio-row="${esc(option.key)}"><span><input type="radio" name="portfolioKey" value="${esc(option.key)}"${option.key === draftKey ? " checked" : ""}${busy ? " disabled" : ""} /> ${esc(option.label)} <span class="cp-dialog-note" data-portfolio-count="${option.projectCount}">(${option.projectCount})</span></span></label>`,
    )
    .join("");
  const body = selection
    ? `${rows
      ? `<fieldset class="cp-dialog-group" data-portfolio-options><legend>${esc(
          t(locale, "Select Project Portfolio", "انتخاب پورتفوی پروژه"),
        )}</legend>${rows}<p class="cp-dialog-note" data-portfolio-source>${esc(
          t(
            locale,
            `Each row is a Business Domain that at least one project this account can open is stored under (the portfolio's source is the project register, not a list written into the page). ${selection.totalProjectCount} project(s) are readable in total; ${portfolioLabel(selection, selection.current)} is current with ${selection.currentProjectCount}.`,
            `هر ردیف یک دامنهٔ کسب‌وکار است که دست‌کم یک پروژهٔ قابل‌دسترس این حساب زیر آن ذخیره شده (منبع پورتفوی دفتر ثبت پروژه‌هاست، نه فهرستی نوشته‌شده در صفحه). در مجموع ${selection.totalProjectCount} پروژه قابل خواندن است؛ اکنون ${portfolioLabel(selection, selection.current)} با ${selection.currentProjectCount} پروژه انتخاب شده است.`,
          ),
        )}</p></fieldset>`
      : `<p class="cp-dialog-error" data-portfolio-empty>${esc(
          t(
            locale,
            "The server returned no portfolio rows. Nothing is invented here: the project register this account can read has no business domain stored on it yet.",
            "کار هیچ ردیف پورتفویی برنگرداند. اینجا چیزی ساخته نمی‌شود: در دفتر ثبت پروژه‌های قابل‌دسترس این حساب هنوز دامنهٔ کسب‌وکاری ذخیره نشده است.",
          ),
        )}</p>`}
      <p class="cp-dialog-note" data-portfolio-effect>${esc(
        t(
          locale,
          `Choosing a portfolio closes the projects this browser has open, then shows only the projects of the selected portfolio in the Projects window (Help pages.txt:2853-2862). Closing open projects is client-side in CUBI: the tabs of this browser session, not a server session.`,
          `انتخاب یک پورتفوی، پروژه‌های باز این مرورگر را می‌بندد و سپس فقط پروژه‌های پورتفوی انتخاب‌شده را در پنجرهٔ Projects نشان می‌دهد (Help pages.txt:2853-2862). بستن پروژه‌های باز در CUBI سمت کارفرماست: زبانه‌های همین نشست مرورگر، نه نشست سمت سرور.`,
        ),
      )}</p>`
    : `<p class="cp-dialog-note" data-portfolio-loading>${esc(
        t(locale, "Reading the session's portfolios…", "در حال خواندن پورتفوی‌های نشست…"),
      )}</p>`;
  // Help's dialog has two buttons, OK and Cancel; the third control CUBI needs is a
  // re-read of the session, because the rows come from the project register and a project
  // created since the dialog opened is not in them. Cancel closes without a write, which is
  // the honest form of Help's Cancel: the stored portfolio is unchanged.
  const footer = `<div class="cp-dialog-buttons">
      <button type="submit" class="cp-dialog-primary" name="portfolioAction" value="select" data-portfolio-ok${
        busy || !selection || !selection.persisted ? " disabled aria-disabled=\"true\"" : ""
      }>${esc(t(locale, "OK", "تأیید"))}</button>
      <button type="submit" name="portfolioAction" value="reload" data-portfolio-reload${
        busy ? " disabled aria-disabled=\"true\"" : ""
      }>${esc(t(locale, "Reload", "بازخوانی"))}</button>
      <button type="button" data-dialog-cancel>${esc(t(locale, "Cancel", "لغو"))}</button>
      <button type="button" data-dialog-help title="${esc(t(locale, "Keyboard help", "راهنمای کلیدها"))}">${esc(
        t(locale, "Help", "راهنما"),
      )}</button>
    </div>`;
  return shell(
    locale,
    "select-portfolio",
    // Help names the surface, not just the menu row: "Opens the Select a Portfolio dialog box"
    // (pages.txt:4081), and its reference page is titled "Select a Portfolio dialog box"
    // (pages.txt:35522). The File row keeps Help's command name; the dialog carries the dialog name.
    t(locale, "Select a Portfolio", "انتخاب یک پورتفوی"),
    `<input type="hidden" name="portfolioCurrent" value="${esc(selection?.current ?? ALL_PORTFOLIO_KEY)}" data-portfolio-current="${esc(selection?.current ?? ALL_PORTFOLIO_KEY)}">
      ${state?.error ? `<p class="cp-dialog-error" data-portfolio-error>${esc(state.error)}</p>` : ""}
      ${selection && !selection.persisted
        ? `<p class="cp-dialog-error" data-portfolio-unstored>${esc(
            t(
              locale,
              "This deployment cannot store the choice, so OK is refused; the rows below are real, only remembering them across requests is unavailable.",
              "این استقرار نمی‌تواند انتخاب را ذخیره کند، بنابراین OK رد می‌شود؛ ردیف‌های زیر واقعی‌اند، فقط به‌خاطرسپردن آن‌ها میان درخواست‌ها در دسترس نیست.",
            ),
          )}</p>`
        : ""}
      ${body}
      ${busy ? `<p class="cp-dialog-note" data-portfolio-busy>${esc(t(locale, "Working…", "در حال کار…"))}</p>` : ""}`,
    false,
    footer,
  );
}

/**
 * The Welcome dialog Help describes at engineering:37562-37578, drawn with CUBI's own surfaces.
 *
 * Help's four controls each have exactly one real equivalent in this module, and the dialog says so
 * rather than dressing a no-op in Help's labels:
 * - "Select Project Portfolio … Click Select" (:37564-37566) is File > Select Project Portfolio, so
 *   the row shows the session's stored choice and Select opens that dialog - the same read, the same
 *   write, no second portfolio list typed here.
 * - "Create New: Starts the Create a New Project wizard" (:37567-37570). CUBI has one project
 *   creation form and it is the one the projects page renders (main.ts appendCreateProjectForm,
 *   shown for the selecting and empty bootstrap states). There is no second creation form inside a
 *   workspace dialog, so this button hands the user to the page that has it instead of claiming a
 *   wizard this build does not own.
 * - "Open Existing: Displays the Open Project dialog box … only projects that are included in the
 *   currently selected portfolio" (:37571-37573). The host passes the portfolio-narrowed register,
 *   so the list is the server's projects rather than a typed array, and picking a row runs the same
 *   canonical open the project tab strip and File > Recent Projects run.
 * - "Open Last … disabled if the current portfolio does not contain any projects that you opened
 *   last" (:37574). The recent register is browser-local and already re-checked against the
 *   projects this account can open, so an empty list really does disable the button.
 * - "Do not show this window again" (:37575-37578) writes one field of the account's own User
 *   Preferences record, and the note repeats Help's own way back.
 */
export function welcomeDialogMarkup(optionsInput: DialogOptions): string {
  const { locale } = optionsInput;
  const selection = optionsInput.portfolio?.selection ?? null;
  const projects = optionsInput.welcomeProjects ?? [];
  const recent = optionsInput.recentProjects ?? [];
  const portfolioLine = selection
    ? t(
        locale,
        `${portfolioLabel(selection, selection.current)} (${selection.currentProjectCount} of ${selection.totalProjectCount} project(s) readable)`,
        `${portfolioLabel(selection, selection.current)} (${selection.currentProjectCount} از ${selection.totalProjectCount} پروژهٔ قابل‌خواندن)`,
      )
    : t(locale, "The session's portfolio has not been read yet.", "پورتفوی نشست هنوز خوانده نشده است.");
  const projectRows = projects
    .map((project) => `<option value="${esc(project.id)}">${esc(project.name)}</option>`)
    .join("");
  const body = `<fieldset class="cp-dialog-group" data-welcome-group="portfolio">
      <legend>${esc(t(locale, "Select Project Portfolio", "انتخاب پورتفوی پروژه"))}</legend>
      <p class="cp-dialog-row" data-welcome-portfolio>${esc(portfolioLine)}</p>
      <button type="submit" name="welcomeAction" value="portfolio" data-welcome-portfolio-button${
        selection ? "" : ' disabled aria-disabled="true"'
      }>${esc(t(locale, "Select…", "انتخاب…"))}</button>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "Selecting a portfolio closes the projects this browser has open and narrows the list below to that portfolio (Help pages.txt:2853-2862).",
        "انتخاب یک پورتفوی، پروژه‌های باز این مرورگر را می‌بندد و فهرست زیر را به همان پورتفوی محدود می‌کند (Help pages.txt:2853-2862).",
      ))}</p>
    </fieldset>
    <fieldset class="cp-dialog-group" data-welcome-group="open">
      <legend>${esc(t(locale, "Open Existing", "باز کردن موجود"))}</legend>
      ${projects.length
        ? `<label class="cp-dialog-row"><span>${esc(t(locale, "Project", "پروژه"))}</span>
            <select name="welcomeProject" data-welcome-project-select>${projectRows}</select>
          </label>
          <button type="submit" class="cp-dialog-primary" name="welcomeAction" value="open" data-welcome-open>${
            esc(t(locale, "Open Project", "باز کردن پروژه"))}</button>`
        : `<p class="cp-dialog-note" data-welcome-no-projects>${esc(t(
            locale,
            "The portfolio this account can read holds no project besides the one that is open, so there is nothing to list here.",
            "پورتفوی قابل‌خواندن این حساب جز پروژهٔ باز، پروژهٔ دیگری ندارد؛ بنابراین فهرستی اینجا نیست.",
          ))}</p>`}
      <button type="submit" name="welcomeAction" value="last" data-welcome-last${
        recent.length ? "" : ' disabled aria-disabled="true"'
      }>${esc(t(locale, "Open Last", "باز کردن آخرین"))}</button>
      <button type="submit" name="welcomeAction" value="create" data-welcome-create>${esc(
        t(locale, "Create New", "ایجاد جدید"),
      )}</button>
      <p class="cp-dialog-note">${esc(t(
        locale,
        recent.length
          ? `Open Last opens ${recent[0].name}, the project this browser opened most recently.`
          : "Open Last is disabled: no project this account can open has been used in this browser yet.",
        recent.length
          ? `«باز کردن آخرین» ${recent[0].name} را باز می‌کند؛ آخرین پروژه‌ای که این مرورگر استفاده کرده است.`
          : "«باز کردن آخرین» غیرفعال است: هنوز هیچ پروژهٔ قابل‌دسترس این حساب در این مرورگر باز نشده است.",
      ))}</p>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "Create New goes to the projects page, which holds CUBI's one project creation form; the workspace never grows a second form for it.",
        "«ایجاد جدید» به صفحهٔ پروژه‌ها می‌رود؛ فرم ساخت پروژهٔ CUBI همان‌جاست و محیط کار هرگز فرم دومی برایش نمی‌سازد.",
      ))}</p>
    </fieldset>
    <fieldset class="cp-dialog-group" data-welcome-group="startup">
      <legend>${esc(t(locale, "At Startup", "در شروع"))}</legend>
      <label class="cp-dialog-check"><input type="checkbox" name="welcomeDontShow" value="on" data-welcome-dont-show> ${
        esc(t(locale, "Do not show this window again", "این پنجره را دیگر نشان نده"))}</label>
      <p class="cp-dialog-note">${esc(t(
        locale,
        "Marking it stores one field of Edit > User Preferences > Application, which is also where the box is marked again.",
        "علامت‌زدن آن فقط یک فیلد در Edit > User Preferences > Application ذخیره می‌کند و همان‌جا دوباره علامت زده می‌شود.",
      ))}</p>
    </fieldset>`;
  const footer = `<div class="cp-dialog-buttons">
      <button type="submit" name="welcomeAction" value="close" data-welcome-close>${
        esc(t(locale, "Close", "بستن"))}</button>
      <button type="button" data-dialog-help title="${esc(t(locale, "Keyboard help", "راهنمای کلیدها"))}">${esc(
        t(locale, "Help", "راهنما"),
      )}</button>
    </div>`;
  return shell(locale, "welcome", t(locale, "Welcome", "خوشآمد"), body, false, footer);
}

/**
 * What the Welcome dialog's pressed button asked for. The action comes from the submitter, not from
 * a tab or a radio, because Help's dialog has no OK: each of its four buttons does its own thing.
 * A project id is only returned when the form actually names one of the rows the dialog was given,
 * which the host checks against the same list it rendered.
 */
export function readWelcomeDialog(data: FormData): {
  action: "portfolio" | "open" | "last" | "create" | "close";
  projectId: string;
  dontShow: boolean;
} {
  const pressed = String(data.get("welcomeAction") ?? "close");
  const action: "portfolio" | "open" | "last" | "create" | "close" =
    pressed === "portfolio" || pressed === "open" || pressed === "last" || pressed === "create" ? pressed : "close";
  return {
    action,
    projectId: String(data.get("welcomeProject") ?? "").trim(),
    dontShow: data.get("welcomeDontShow") === "on",
  };
}

export function renderLayoutDialogs(optionsInput: DialogOptions): string {
  const { locale, layout } = optionsInput;
  const sortColumns = optionsInput.sortColumns.some((column) => column.id === "wbs")
    ? optionsInput.sortColumns
    : [{ id: "wbs", label: "WBS" }, ...optionsInput.sortColumns];
  const sortRows = [0, 1, 2].map((index) => {
    const level = optionsInput.sortLevels[index];
    const field = level?.columnId ?? "";
    const direction = level?.direction ?? "asc";
    return `<div class="cp-filter-row cp-sort-row">
      <label><span>${esc(t(locale, `Sort ${index + 1}`, `ترتیب ${index + 1}`))}</span>
        <select name="sort.field.${index}" aria-label="${esc(t(locale, `Sort field ${index + 1}`, `فیلد ترتیب ${index + 1}`))}">
          <option value=""${field ? "" : " selected"}>${esc(t(locale, "No field", "بدون فیلد"))}</option>
          ${sortColumns.map((column) => `<option value="${esc(column.id)}"${field === column.id ? " selected" : ""}>${esc(column.label)}</option>`).join("")}
        </select>
      </label>
      <label><span>${esc(t(locale, "Order", "جهت"))}</span>
        <select name="sort.direction.${index}" aria-label="${esc(t(locale, `Sort order ${index + 1}`, `جهت ترتیب ${index + 1}`))}">
          <option value="asc"${direction === "asc" ? " selected" : ""}>${esc(t(locale, "Ascending", "صعودی"))}</option>
          <option value="desc"${direction === "desc" ? " selected" : ""}>${esc(t(locale, "Descending", "نزولی"))}</option>
        </select>
      </label>
    </div>`;
  }).join("");
  const groupRows = [0, 1, 2].map((index) => {
    const level = optionsInput.groupLevels?.[index];
    const field = level?.fieldId ?? "";
    const direction = level?.direction ?? "asc";
    return `<div class="cp-filter-row cp-group-row">
      <label><span>${esc(t(locale, `Group ${index + 1}`, `گروه ${index + 1}`))}</span>
        <select name="group.field.${index}" aria-label="${esc(t(locale, `Group field ${index + 1}`, `فیلد گروه ${index + 1}`))}">
          <option value=""${field ? "" : " selected"}>${esc(index === 0 ? t(locale, "No grouping", "بدون گروه‌بندی") : t(locale, "No field", "بدون فیلد"))}</option>
          ${WORKSPACE_GROUP_FIELDS.map((option) => `<option value="${esc(option.id)}"${field === option.id ? " selected" : ""}>${esc(t(locale, option.en, option.fa))}</option>`).join("")}
        </select>
      </label>
      <label><span>${esc(t(locale, "Order", "جهت"))}</span>
        <select name="group.direction.${index}" aria-label="${esc(t(locale, `Group order ${index + 1}`, `جهت گروه ${index + 1}`))}">
          <option value="asc"${direction === "asc" ? " selected" : ""}>${esc(t(locale, "Ascending", "صعودی"))}</option>
          <option value="desc"${direction === "desc" ? " selected" : ""}>${esc(t(locale, "Descending", "نزولی"))}</option>
        </select>
      </label>
    </div>`;
  }).join("");
  const groupSort = `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Group by", "گروه‌بندی بر اساس"))}</legend>
      <p class="cp-dialog-note">${esc(t(locale, "Up to three levels apply in order. WBS walks the persisted hierarchy; the other fields form value bands. Activities inside the innermost band keep the sort plan below.", "حداکثر سه سطح به‌ترتیب اعمال می‌شود. WBS سلسله‌مراتب ذخیره‌شده را پیمایش می‌کند و فیلدهای دیگر باندهای مقداری می‌سازند. فعالیت‌های داخل داخلی‌ترین باند از ترتیب زیر پیروی می‌کنند."))}</p>
      ${groupRows}
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Sort", "ترتیب"))}</legend>
      <p class="cp-dialog-note">${esc(t(locale, "Up to three fields apply in order; the first field also drives the toolbar sort. Empty rows are ignored; a field that already groups is skipped because it cannot change the band order.", "حداکثر سه فیلد به‌ترتیب اعمال می‌شود؛ فیلد اول ترتیب نوار ابزار را نیز تعیین می‌کند. ردیف‌های خالی نادیده گرفته می‌شوند و فیلدی که خودش گروه‌بندی است نادیده می‌ماند چون ترتیب باندها را تغییر نمی‌دهد."))}</p>
      ${sortRows}
    </fieldset>`;

  const timescaleState = optionsInput.presentation.timescale;
  const timescale = `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Timescale format", "قالب مقیاس زمانی"))}</legend>
      <p class="cp-dialog-note">${esc(t(locale, "The chart scale (Day, Week, Month, Quarter, Year) is set by the Gantt scale buttons. This dialog controls the header intervals and their format; changing an interval also picks the tick density that matches it.", "مقیاس نمودار (روز، هفته، ماه، فصل، سال) با دکمه‌های مقیاس گانت تعیین می‌شود. این گفت‌وگو فاصله‌های سربرگ و قالب آن‌ها را کنترل می‌کند؛ تغییر فاصله، چگالی نشانه‌ها را نیز متناسب با آن انتخاب می‌کند."))}</p>
      <div class="cp-dialog-grid">
        <label class="cp-dialog-row"><span>${esc(t(locale, "Date interval", "فاصلهٔ تاریخ"))}</span>
          <select name="timescale.interval">
            ${GANTT_TIMESCALE_INTERVALS.map((interval) => `<option value="${interval}"${timescaleState.interval === interval ? " selected" : ""}>${esc(t(locale, {
              "year-quarter": "Year / Quarter",
              "year-month": "Year / Month",
              "quarter-month": "Quarter / Month",
              "month-week": "Month / Week",
              "week-day": "Week / Day",
            }[interval], {
              "year-quarter": "سال / فصل",
              "year-month": "سال / ماه",
              "quarter-month": "فصل / ماه",
              "month-week": "ماه / هفته",
              "week-day": "هفته / روز",
            }[interval]))}</option>`).join("")}
          </select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Header rows", "ردیف‌های سربرگ"))}</span>
          <select name="timescale.lines">
            <option value="2"${timescaleState.lines === 2 ? " selected" : ""}>2</option>
            <option value="3"${timescaleState.lines === 3 ? " selected" : ""}>3</option>
          </select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Date format", "قالب تاریخ"))}</span>
          <select name="timescale.dateFormat">
            <option value="primary"${timescaleState.dateFormat === "primary" ? " selected" : ""}>${esc(t(locale, "Calendar date", "تاریخ تقویمی"))}</option>
            <option value="ordinal"${timescaleState.dateFormat === "ordinal" ? " selected" : ""}>${esc(t(locale, "Ordinal number", "شمارهٔ ترتیبی"))}</option>
          </select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Date type", "نوع تاریخ"))}</span>
          <select name="timescale.type">
            <option value="calendar"${timescaleState.type === "calendar" ? " selected" : ""}>${esc(t(locale, "Calendar", "تقویمی"))}</option>
            <option value="week-of-year"${timescaleState.type === "week-of-year" ? " selected" : ""}>${esc(t(locale, "Week of year", "هفتهٔ سال"))}</option>
          </select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Ordinal start", "شروع ترتیبی"))}</span>
          <input type="date" name="timescale.ordinalStart" value="${esc(timescaleState.ordinalStart ?? "")}" aria-label="${esc(t(locale, "Ordinal start date", "تاریخ شروع شمارهٔ ترتیبی"))}">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Ordinal interval", "فاصلهٔ ترتیبی"))}</span>
          <select name="timescale.ordinalInterval">
            ${GANTT_ORDINAL_INTERVALS.map((unit) => `<option value="${unit}"${timescaleState.ordinalInterval === unit ? " selected" : ""}>${esc(t(locale, unit[0].toUpperCase() + unit.slice(1), { day: "روز", week: "هفته", month: "ماه", quarter: "فصل", year: "سال" }[unit]))}</option>`).join("")}
          </select>
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Header font size", "اندازهٔ قلم سربرگ"))}</span>
          <input type="number" name="timescale.fontSize" min="8" max="16" step="1" value="${timescaleState.fontSize}" aria-label="${esc(t(locale, "Header font size", "اندازهٔ قلم سربرگ"))}">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Header text", "متن سربرگ"))}</span>
          <input type="color" name="timescale.textColor" value="${esc(timescaleState.textColor)}" aria-label="${esc(t(locale, "Header text colour", "رنگ متن سربرگ"))}">
        </label>
        <label class="cp-dialog-row"><span>${esc(t(locale, "Header background", "پس‌زمینهٔ سربرگ"))}</span>
          <input type="color" name="timescale.backgroundColor" value="${esc(timescaleState.backgroundColor)}" aria-label="${esc(t(locale, "Header background colour", "رنگ پس‌زمینهٔ سربرگ"))}">
        </label>
      </div>
      <label class="cp-dialog-check"><input type="checkbox" name="showRelationships"${layout.showRelationships ? " checked" : ""}> ${esc(t(locale, "Show relationship lines", "نمایش خطوط روابط"))}</label>
      <p class="cp-dialog-note">${esc(t(locale, "Fiscal year, shift and hour intervals are not rendered by this runtime, so they are not offered here.", "فاصله‌های سال مالی، شیفت و ساعت در این محیط رندر نمی‌شوند و به همین دلیل ارائه نشده‌اند."))}</p>
    </fieldset>`;

  const bars = `<p class="cp-dialog-note">${esc(t(locale, "Each bar type has independent shape, colour, pattern, filter, row and label settings. Bar geometry still comes from the saved schedule dates.", "هر نوع میله شکل، رنگ، الگو، فیلتر، ردیف و برچسب مستقل دارد. هندسهٔ میله همچنان از تاریخ‌های ذخیره‌شدهٔ زمان‌بندی می‌آید."))}</p>
    <div class="cp-bar-style-list">${GANTT_BAR_KINDS.map((kind) => barEditor(kind, optionsInput.presentation.bars[kind], locale, optionsInput.dataAvailability)).join("")}</div>
    ${ganttChartEditor(optionsInput)}`;

  const fontRow = tableEditor(optionsInput, false);
  const wbs = optionsInput.presentation.wbs;
  const inkOptions = [
    { value: "auto", label: t(locale, "Automatic contrast", "کنتراست خودکار") },
    { value: "custom", label: t(locale, "Custom colour", "رنگ سفارشی") },
  ] as const;
  const wbsColors = `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "WBS band format", "قالب باند WBS"))}</legend>
      <input type="hidden" name="wbsFields" value="1">
      <p class="cp-dialog-note">${esc(t(locale, "Band fonts, colours and height are independent of the activity table. Each level colour paints the hierarchy cell, its guide rails and the level icon; it never fills the whole activity row, so selection and critical-path colours stay independent.", "قلم، رنگ و ارتفاع باند مستقل از جدول فعالیت‌هاست. رنگ هر سطح فقط در ستون سلسله‌مراتب، خطوط راهنمای آن و نماد سطح اعمال می‌شود و کل ردیف فعالیت را پر نمی‌کند؛ بنابراین رنگ انتخاب و مسیر بحرانی مستقل باقی می‌ماند."))}</p>
      <div class="cp-wbs-color-grid">${wbs.levelColors.map((color, index) => `<label class="cp-dialog-row"><span>${esc(t(locale, `Level ${index + 1}`, `سطح ${index + 1}`))}</span><input type="color" name="wbs.color.${index}" value="${esc(color)}" aria-label="${esc(t(locale, `WBS level ${index + 1} colour`, `رنگ سطح ${index + 1} WBS`))}"></label>`).join("")}</div>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Band font", "قلم باند"))}</span>
        <select name="wbs.fontFamily">${selectOptions(TABLE_FONT_FAMILIES, FONT_FAMILY_LABELS, wbs.fontFamily, locale)}</select>
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Band font size", "اندازهٔ قلم باند"))}</span>
        <select name="wbs.fontSize">${[9, 10, 11, 12, 13, 14, 15, 16].map((size) => `<option value="${size}"${wbs.fontSize === size ? " selected" : ""}>${size} px</option>`).join("")}</select>
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Band text", "متن باند"))}</span>
        <select name="wbs.inkMode">${inkOptions.map((option) => `<option value="${option.value}"${wbs.inkMode === option.value ? " selected" : ""}>${esc(option.label)}</option>`).join("")}</select>
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Band text colour", "رنگ متن باند"))}</span>
        <input type="color" name="wbs.textColor" value="${esc(wbs.textColor)}" aria-label="${esc(t(locale, "WBS band text colour", "رنگ متن باند WBS"))}">
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Band height", "ارتفاع باند"))}</span>
        <input type="number" name="wbs.rowHeight" min="18" max="40" step="1" value="${wbs.rowHeight}" aria-label="${esc(t(locale, "WBS band height", "ارتفاع باند WBS"))}">
      </label>
      <div class="cp-dialog-radios" role="group" aria-label="${esc(t(locale, "Band text fields", "فیلدهای متن باند"))}">
        <label><input type="checkbox" name="wbs.label.title"${wbs.labels.title ? " checked" : ""}> ${esc(t(locale, "Show Title", "نمایش عنوان"))}</label>
        <label><input type="checkbox" name="wbs.label.code"${wbs.labels.code ? " checked" : ""}> ${esc(t(locale, "Show ID/Code", "نمایش شناسه/کد"))}</label>
        <label><input type="checkbox" name="wbs.label.name"${wbs.labels.name ? " checked" : ""}> ${esc(t(locale, "Show Name", "نمایش نام"))}</label>
      </div>
      <button type="submit" class="cp-dialog-reset" name="wbsReset" value="1" data-dialog-reset>${esc(t(locale, "Reset band format", "بازنشانی قالب باند"))}</button>
    </fieldset>`;
  // Help v26 p.129, "Change the work breakdown structure chart display": the
  // chart view owns a background colour, a box colour and the information types
  // drawn inside each box. All three are presentation-only and saved with the
  // layout, and an old layout keeps the box it draws today.
  const chartFieldLabels = CHART_BOX_FIELD_LABELS;
  const wbsChart = `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "WBS chart format", "قالب نمودار WBS"))}</legend>
      <input type="hidden" name="wbsChartFields" value="1">
      <p class="cp-dialog-note">${esc(t(locale, "Chart View paints one box per WBS element. Back Color is the surface behind the boxes, Box Color is the fill of each box, and the template decides which of the stored WBS fields a box shows. Ticks only add or remove a type here - use View, Chart Box Template to set the order and the width and height of each element.", "نمای نمودار برای هر عنصر WBS یک کادر می‌کشد. رنگ پس‌زمینه سطح پشت کادرها، رنگ کادر پرکردن هر کادر است و الگو مشخص می‌کند کادر کدام فیلدهای ذخیره‌شدهٔ WBS را نشان دهد. این تیک‌ها فقط یک نوع را افزوده یا حذف می‌کنند؛ برای تنظیم ترتیب و عرض و ارتفاع هر عنصر از View, Chart Box Template استفاده کنید."))}</p>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Chart back color", "رنگ پس‌زمینهٔ نمودار"))}</span>
        <input type="color" name="wbs.chartBackColor" value="${esc(wbs.chartBackColor)}" aria-label="${esc(t(locale, "WBS chart back colour", "رنگ پس‌زمینهٔ نمودار WBS"))}">
      </label>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Chart box color", "رنگ کادر نمودار"))}</span>
        <input type="color" name="wbs.chartBoxColor" value="${esc(wbs.chartBoxColor)}" aria-label="${esc(t(locale, "WBS chart box colour", "رنگ کادر نمودار WBS"))}">
      </label>
      <div class="cp-dialog-radios" role="group" aria-label="${esc(t(locale, "Chart box template", "الگو کادر نمودار"))}">
        ${WBS_CHART_BOX_FIELDS.map((field) => `<label><input type="checkbox" name="wbs.chartField.${field}"${wbs.chartBoxTemplate.includes(field) ? " checked" : ""}> ${esc(t(locale, chartFieldLabels[field][0], chartFieldLabels[field][1]))}</label>`).join("")}
      </div>
    </fieldset>`;
  const preferences = `${formatsEditor(optionsInput)}${tableEditor(optionsInput, true)}${wbsColors}${wbsChart}
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Display", "نمایش"))}</legend>
      <p class="cp-dialog-note">${esc(t(locale, "Preferences are stored with the saved layout for this project. They do not change schedule data.", "تنظیمات به‌همراه چیدمان ذخیره‌شدهٔ این پروژه نگهداری می‌شود و داده‌های زمان‌بندی را تغییر نمی‌دهد."))}</p>
    </fieldset>${accountPasswordEditor(locale)}`;
  // Help v26 p.111 "Page Setup dialog box" (:33747-33756) gives the dialog tabs - "Page tab",
  // "Margins tab", "Header tab", "Footer tab", "Options tab" - plus "Default: Click to use the
  // default values" and "Apply: Click to see your selections without closing this dialog box".
  // The Page tab itself (:33757-33786) is Orientation, Scaling and Paper Size with "Width:
  // Displays the width of the selected paper size" / "Height: …", and the Margins tab
  // (:33101-33109) is the four distances plus "Sample: Shows how the selected margins will appear
  // on the printed page". Every control here changes what comes out of Print; nothing is decorative.
  const pageSetup = optionsInput.pageSetup ?? DEFAULT_PAGE_SETUP;
  const pageSetupTab = isPageSetupTab(optionsInput.pageSetupTab) && !(optionsInput.pageSetupTab === "options" && optionsInput.pageSetupSurface === "report")
    ? optionsInput.pageSetupTab
    : "page";
  const pageSetupScaling = pageSetup.scaling;
  const pageSetupPaper = paperSizeDimensions(pageSetup.size, pageSetup.orientation) ?? { widthMm: 0, heightMm: 0 };
  const scalingGroups: Array<{
    mode: PageSetupScalingMode;
    label: [string, string];
    fields: Array<{ name: string; en: string; fa: string; value: number; limits: { min: number; max: number } }>;
  }> = [
    {
      // "Adjust to % normal size: Choose to increase or reduce the printed size …" (:33764-33766)
      mode: "percent",
      label: ["Adjust to % normal size", "تنظیم بر درصد اندازهٔ عادی"],
      fields: [{
        name: "pageSetupScalingPercent",
        en: "Percent of normal size",
        fa: "درصد اندازهٔ عادی",
        value: pageSetupScaling.mode === "percent" ? pageSetupScaling.percent : DEFAULT_PAGE_SETUP_SCALING.percent,
        limits: PAGE_SETUP_PERCENT_LIMITS,
      }],
    },
    {
      // "Fit to Pages) wide by tall: Choose to explicitly set the number of pages wide … and … tall"
      mode: "fit-pages",
      label: ["Fit to pages wide by tall", "جاگذاری در چند صفحه پهنا × ارتفاع"],
      fields: [
        {
          name: "pageSetupFitWide",
          en: "Pages wide",
          fa: "صفحه پهنا",
          value: pageSetupScaling.mode === "fit-pages" ? pageSetupScaling.wide : PAGE_SETUP_PAGE_LIMITS.min,
          limits: PAGE_SETUP_PAGE_LIMITS,
        },
        {
          name: "pageSetupFitTall",
          en: "Pages tall",
          fa: "صفحه ارتفاع",
          value: pageSetupScaling.mode === "fit-pages" ? pageSetupScaling.tall : PAGE_SETUP_PAGE_LIMITS.min,
          limits: PAGE_SETUP_PAGE_LIMITS,
        },
      ],
    },
    {
      // "Fit timescale to page(s) wide: (option not available for Reports) Choose to compress
      // spacing and set the number of pages wide … for the displayed layout" (:33775-33777)
      mode: "fit-timescale",
      label: ["Fit timescale to page(s) wide", "تنظیم مقیاس زمانی در چند صفحه پهنا"],
      fields: [{
        name: "pageSetupFitTimescaleWide",
        en: "Pages wide",
        fa: "صفحه پهنا",
        value: pageSetupScaling.mode === "fit-timescale" ? pageSetupScaling.wide : PAGE_SETUP_PAGE_LIMITS.min,
        limits: PAGE_SETUP_PAGE_LIMITS,
      }],
    },
  ];
  const pageSetupScalingMarkup = scalingGroups.map((group) => {
    const active = pageSetupScaling.mode === group.mode;
    const disabled = active ? "" : " disabled aria-disabled=\"true\"";
    return `<div class="cp-dialog-scaling" data-page-setup-scaling="${group.mode}"${active ? "" : ' aria-disabled="true"'}>
      <label class="cp-dialog-check"><input type="radio" name="pageSetupScalingMode" value="${group.mode}" data-page-setup-scaling-mode${active ? " checked" : ""}> ${esc(t(locale, group.label[0], group.label[1]))}${group.mode === "fit-timescale" ? ` <span class="cp-dialog-aside">${esc(t(locale, "(not available for Reports)", "(برای گزارش‌ها در دسترس نیست)"))}</span>` : ""}</label>
      ${group.fields.map((field) => `<label class="cp-dialog-row cp-dialog-inline-field"><span>${esc(t(locale, field.en, field.fa))}</span>
        <input type="number" name="${field.name}" min="${field.limits.min}" max="${field.limits.max}" step="1" value="${field.value}"${disabled} aria-label="${esc(t(locale, field.en, field.fa))}">
      </label>`).join("")}
    </div>`;
  }).join("");
  const pageSetupPagePanel = `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Orientation", "جهت صفحه"))}</legend>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Orientation", "جهت صفحه"))}</span>
        <select name="pageSetupOrientation" aria-label="${esc(t(locale, "Orientation", "جهت صفحه"))}">
          ${PAGE_SETUP_ORIENTATIONS.map((orientation) => `<option value="${orientation}"${pageSetup.orientation === orientation ? " selected" : ""}>${esc(t(locale, orientation === "portrait" ? "Portrait" : "Landscape", orientation === "portrait" ? "عمودی" : "افقی"))}</option>`).join("")}
        </select>
      </label>
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Scaling", "مقیاس"))}</legend>
      <div class="cp-dialog-radios" role="radiogroup" aria-label="${esc(t(locale, "Scaling", "مقیاس"))}">
        ${pageSetupScalingMarkup}
      </div>
      <p class="cp-dialog-row cp-dialog-readout"><span>${esc(t(locale, "Printed size", "اندازهٔ چاپ"))}</span>
        <output data-page-setup-scaling-value>${esc(formatPageSetupScalingLabel(pageSetupScaling))}</output>
      </p>
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Paper size", "اندازهٔ کاغذ"))}</legend>
      <label class="cp-dialog-row"><span>${esc(t(locale, "Paper size", "اندازهٔ کاغذ"))}</span>
        <select name="pageSetupSize" aria-label="${esc(t(locale, "Paper size", "اندازهٔ کاغذ"))}">
          ${PAGE_SETUP_SIZES.map((size) => `<option value="${size}"${pageSetup.size === size ? " selected" : ""}>${size}</option>`).join("")}
        </select>
      </label>
      <p class="cp-dialog-row cp-dialog-readout"><span>${esc(t(locale, "Width", "عرض"))}</span>
        <output data-page-setup-paper-width>${pageSetupPaper.widthMm} mm</output>
      </p>
      <p class="cp-dialog-row cp-dialog-readout"><span>${esc(t(locale, "Height", "ارتفاع"))}</span>
        <output data-page-setup-paper-height>${pageSetupPaper.heightMm} mm</output>
      </p>
      <p class="cp-dialog-note">${esc(t(locale, "Help ties the available sizes to the installed printer; CUBI prints through the browser, so it offers the paper names the print pass accepts.", "راهنما اندازه‌ها را به چاپگر نصب‌شده گره می‌زند؛ کابی از طریق مرورگر چاپ می‌کند، پس همان نام‌های کاغذی را نشان می‌دهد که قواعد چاپ مرورگر می‌پذیرد."))}</p>
    </fieldset>
    <p class="cp-dialog-row cp-dialog-readout"><span>${esc(t(locale, "Prints as", "چاپ به صورت"))}</span>
      <output data-page-setup-contract>${esc(formatPageSetupLabel(pageSetup))}</output>
    </p>`;
  // Help's Margins tab lists six distances, and the order is the order here: Top, Header, then the
  // sides, then Bottom and Footer (:33101-33125). The two band distances use the same unit and the
  // same 0-60 mm range as the edges, because Help measures them the same way - from the paper edge.
  const pageSetupMarginField = (name: string, label: string, value: number, attribute = "") => `<label class="cp-dialog-row"><span>${esc(label)}</span>
        <input type="number" name="${name}" min="${PAGE_SETUP_MARGIN_LIMITS.min}" max="${PAGE_SETUP_MARGIN_LIMITS.max}" step="1" value="${value}"${attribute}>
      </label>`;
  const pageSetupMarginFields = [
    pageSetupMarginField("pageSetupMarginTop", t(locale, "Top", "بالا"), pageSetup.margins.top),
    pageSetupMarginField("pageSetupHeaderOffsetMm", t(locale, "Header", "سرنویس"), pageSetupBandOf(pageSetup, "header").offsetMm, ` data-page-setup-band-offset="header" aria-label="${esc(t(locale, "Header (mm from the paper edge)", "سرنویس (میلی‌متر از لبهٔ کاغذ)"))}"`),
    pageSetupMarginField("pageSetupMarginLeft", t(locale, "Left", "چپ"), pageSetup.margins.left),
    pageSetupMarginField("pageSetupMarginRight", t(locale, "Right", "راست"), pageSetup.margins.right),
    pageSetupMarginField("pageSetupMarginBottom", t(locale, "Bottom", "پایین"), pageSetup.margins.bottom),
    pageSetupMarginField("pageSetupFooterOffsetMm", t(locale, "Footer", "پاورقی"), pageSetupBandOf(pageSetup, "footer").offsetMm, ` data-page-setup-band-offset="footer" aria-label="${esc(t(locale, "Footer (mm from the paper edge)", "پاورقی (میلی‌متر از لبهٔ کاغذ)"))}"`),
  ].join("");
  const pageSetupSampleBands = PAGE_SETUP_BANDS.map((kind) => {
    const band = pageSetupBandOf(pageSetup, kind);
    const label = esc(t(locale, kind === "header" ? "Header" : "Footer", kind === "header" ? "سرنویس" : "پاورقی"));
    const box = pageSetupSampleBandBox(kind, band, pageSetup, pageSetupPaper);
    const text = box ? label + (band.subjects.some((subject) => subject !== "none") ? ` · ${esc(band.subjects.filter((subject) => subject !== "none").map((subject) => t(locale, PAGE_SETUP_SUBJECT_LABELS[subject][0], PAGE_SETUP_SUBJECT_LABELS[subject][1])).join(" · "))}` : "") : label;
    return `<div class="cp-page-sample-band cp-page-sample-band-${kind}" data-page-setup-sample-band="${kind}"${pageSetupSampleBandAttributes(box)}>${text}</div>`;
  }).join("");
  const pageSetupMarginsPanel = `<fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Margins (mm)", "حاشیه‌ها (میلی‌متر)"))}</legend>
      ${pageSetupMarginFields}
      <p class="cp-dialog-note">${esc(t(locale, "Top and Bottom are measured to the printed content; Header and Footer are measured from the edge of the paper, as Help separates them.", "بالا و پایین تا محتوای چاپ‌شده سنجیده می‌شوند؛ سرنویس و پاورقی از لبهٔ کاغذ، آن‌طور که راهنما این دو را جدا می‌کند."))}</p>
      <p class="cp-dialog-note">${esc(t(locale, "Applies to the printed page through the browser's own print dialog.", "روی کاغذ چاپ‌شده از همان دیالوگ چاپ مرورگر اعمال می‌شود."))}</p>
    </fieldset>
    <fieldset class="cp-dialog-group">
      <legend>${esc(t(locale, "Sample", "نمونه"))}</legend>
      <div class="cp-page-sample" data-page-setup-sample role="img" aria-label="${esc(t(locale, "How the selected margins appear on the printed page", "حاشیه‌های انتخاب‌شده روی صفحهٔ چاپ‌شده"))}" style="--cp-page-sample-ratio:${pageSetupPaper.widthMm}/${pageSetupPaper.heightMm};">
        <div class="cp-page-sample-text" data-page-setup-sample-text style="top:${pageSampleInset(pageSetup.margins.top, pageSetupPaper.heightMm)}%;right:${pageSampleInset(pageSetup.margins.right, pageSetupPaper.widthMm)}%;bottom:${pageSampleInset(pageSetup.margins.bottom, pageSetupPaper.heightMm)}%;left:${pageSampleInset(pageSetup.margins.left, pageSetupPaper.widthMm)}%;"></div>
        ${pageSetupSampleBands}
      </div>
      <p class="cp-dialog-row cp-dialog-readout"><span>${esc(t(locale, "Printed area", "سطح چاپ"))}</span>
        <output data-page-setup-sample-label>${pageSampleLabel(pageSetup)}</output>
      </p>
    </fieldset>`;
  // Help `:33753`: "Options tab - Page Setup dialog box (not available for Reports)". The surface
  // being printed decides whether the fifth tab exists at all, and a stored tab of "options" on a
  // Report surface falls back to the Page tab rather than opening on a panel that is not there.
  const pageSetupTabs: readonly PageSetupTab[] = optionsInput.pageSetupSurface === "report"
    ? PAGE_SETUP_TABS.filter((tab) => tab !== "options")
    : PAGE_SETUP_TABS;
  const pageSetupBody = `<input type="hidden" name="pageSetupTab" value="${pageSetupTab}" data-page-setup-tab-field>
    <div class="cp-dialog-tabs" role="tablist" aria-label="${esc(t(locale, "Page Setup tabs", "زبانه‌های تنظیم صفحه"))}">
      ${pageSetupTabs.map((tab) => `<button type="button" role="tab" class="cp-dialog-tab${tab === pageSetupTab ? " is-active" : ""}" data-page-setup-tab="${tab}" aria-selected="${tab === pageSetupTab ? "true" : "false"}">${esc(t(locale, PAGE_SETUP_TAB_LABELS[tab][0], PAGE_SETUP_TAB_LABELS[tab][1]))}</button>`).join("")}
    </div>
    <div data-page-setup-panel="page"${pageSetupTab === "page" ? "" : ' hidden'}>${pageSetupPagePanel}</div>
    <div data-page-setup-panel="margins"${pageSetupTab === "margins" ? "" : ' hidden'}>${pageSetupMarginsPanel}</div>
    <div data-page-setup-panel="header"${pageSetupTab === "header" ? "" : ' hidden'}>${pageSetupBandPanel(locale, "header", pageSetup)}</div>
    <div data-page-setup-panel="footer"${pageSetupTab === "footer" ? "" : ' hidden'}>${pageSetupBandPanel(locale, "footer", pageSetup)}</div>
    ${pageSetupTabs.includes("options") ? `<div data-page-setup-panel="options"${pageSetupTab === "options" ? "" : ' hidden'}>${pageSetupOptionsPanel(locale, pageSetup, optionsInput.activityTopLayout ?? null, optionsInput.activityBottomLayout ?? "none")}</div>` : ""}`;

  return [
    shell(locale, "filters", t(locale, "Filters", "فیلترها"), filterEditor(optionsInput), true, filterFooter(locale, optionsInput.presentation.filters)),
    shell(locale, "group-sort", t(locale, "Group and Sort", "گروه‌بندی و ترتیب"), groupSort, true),
    shell(locale, "timescale", t(locale, "Timescale", "مقیاس زمانی"), timescale),
    shell(locale, "bars", t(locale, "Bar Styles", "سبک میله‌ها"), bars),
    shell(locale, "font-row", t(locale, "Table Font and Row", "قلم و ردیف جدول"), fontRow),
    shell(locale, "user-preferences", t(locale, "User Preferences", "ترجیحات کاربر"), preferences, true),
    shell(locale, "page-setup", t(locale, "Page Setup", "تنظیم صفحه"), pageSetupBody, true, pageSetupFooter(locale)),
    scheduleCheckDialogMarkup(optionsInput),
    reportWizardDialogMarkup(optionsInput),
    reportGroupsDialogMarkup(optionsInput),
    reportBatchesDialogMarkup(optionsInput),
    codeDictionaryDialogMarkup(optionsInput, "resource-codes"),
    codeDictionaryDialogMarkup(optionsInput, "project-codes"),
    codeDictionaryDialogMarkup(optionsInput, "global-codes"),
    levelResourcesDialogMarkup(optionsInput),
    monitorThresholdsDialogMarkup(optionsInput),
    summarizeDialogMarkup(optionsInput),
    publishAnnouncementDialogMarkup(optionsInput),
    publishActivityLayoutsDialogMarkup(optionsInput),
    publishTrackingLayoutsDialogMarkup(optionsInput),
    selectPortfolioDialogMarkup(optionsInput),
    welcomeDialogMarkup(optionsInput),
    chartBoxTemplateDialogMarkup(optionsInput),
  ].join("");
}

/** Copied filter criteria; Version 26 Copy/Paste stays inside this session. */
let filterClipboard: ActivityFilterDefinition | null = null;

function selectManyActivityFilters(state: ActivityFilterState, ids: readonly string[]): ActivityFilterState {
  const known = ids.filter((id) => findActivityFilter(state, id) !== null);
  const current = state.selectedIds ?? (state.activeId ? [state.activeId] : []);
  if (known.length === current.length && known.every((id, index) => id === current[index])) return state;
  return { ...state, selectedIds: known, activeId: known[0] ?? null };
}

/** Selects the entry that paste/copy-as-layout just pushed to the front. */
function selectNewestActivityFilter(state: ActivityFilterState): ActivityFilterState {
  const newest = state.saved[0];
  if (!newest) return state;
  return { ...state, selectedIds: [newest.id], activeId: newest.id, allActivities: false };
}

function buildFilterDraft(data: FormData, editingId: string, scope: ActivityFilterScope): ActivityFilterDefinition | null {
  const name = String(data.get("filterName") ?? "").trim();
  if (!name) return null;
  // The editor can add, delete and reorder criterion rows; read every index the
  // form actually carries and keep DOM order so And/Or reads top to bottom.
  const indexes = new Set<number>();
  for (const key of data.keys()) {
    const match = /^filter\.field\.(\d+)$/.exec(key);
    if (match) indexes.add(Number(match[1]));
  }
  const criteria: ActivityFilterCriterion[] = [];
  for (const index of [...indexes].sort((left, right) => left - right)) {
    const fieldId = data.get(`filter.field.${index}`);
    const operator = data.get(`filter.operator.${index}`);
    if (typeof fieldId !== "string" || typeof operator !== "string") continue;
    const criterion: ActivityFilterCriterion = {
      fieldId: fieldId as ActivityFilterCriterion["fieldId"],
      operator: operator as ActivityFilterOperator,
      value: String(data.get(`filter.value.${index}`) ?? ""),
    };
    if (operator === "within-range") criterion.highValue = String(data.get(`filter.high.${index}`) ?? "");
    criteria.push(criterion);
  }
  return normalizeActivityFilter({
    id: /^custom:/.test(editingId) ? editingId : undefined,
    name,
    match: data.get("filterMatch"),
    scope,
    criteria,
  });
}

export function readLayoutPatch(form: HTMLFormElement | FormData, previous?: WorkspacePresentation): DesktopLayoutPatch {
  const data = form instanceof FormData ? form : new FormData(form);
  const patch: DesktopLayoutPatch = {};
  if (data.has("group.field.0")) {
    const requested: WorkspaceActivityGroupLevel[] = [];
    for (const index of [0, 1, 2]) {
      const field = String(data.get(`group.field.${index}`) ?? "").trim();
      if (!field || !isWorkspaceGroupFieldId(field)) continue;
      requested.push({
        fieldId: field,
        direction: data.get(`group.direction.${index}`) === "desc" ? "desc" : "asc",
      });
    }
    const groupLevels = normalizeGroupLevels(requested);
    patch.groupLevels = groupLevels;
    // Keep the legacy flag honest for chrome, menus and the WBS tree actions.
    patch.groupBy = groupLevels[0]?.fieldId === "wbs" ? "wbs" : "none";
  } else {
    const groupBy = data.get("groupBy");
    if (groupBy === "wbs" || groupBy === "none") patch.groupBy = groupBy;
  }
  if (data.has("sort.field.0")) {
    const sortLevels: { columnId: string; direction: "asc" | "desc" }[] = [];
    for (const index of [0, 1, 2]) {
      const field = String(data.get(`sort.field.${index}`) ?? "");
      if (!field) continue;
      const direction = data.get(`sort.direction.${index}`) === "desc" ? "desc" : "asc";
      sortLevels.push({ columnId: field, direction });
    }
    patch.sortLevels = sortLevels;
    patch.sortColumnId = sortLevels[0]?.columnId ?? null;
    patch.sortDirection = sortLevels[0]?.direction ?? "asc";
  } else if (data.has("sortColumnId")) {
    const value = String(data.get("sortColumnId") ?? "");
    patch.sortColumnId = value || null;
    const direction = data.get("sortDirection");
    if (direction === "asc" || direction === "desc") patch.sortDirection = direction;
  }
  const scale = data.get("ganttScale");
  if (scale === "day" || scale === "week" || scale === "month" || scale === "quarter" || scale === "year") {
    patch.ganttScale = scale;
  }
  if (data.has("showRelationships")) patch.showRelationships = data.get("showRelationships") === "on";
  const density = data.get("density");
  if (density === "compact" || density === "comfortable") patch.density = density;

  const presentation = normalizePresentation(previous ?? DEFAULT_PRESENTATION);
  let presentationChanged = false;

  // "Reset band format" carries the shared table fieldset in the same form.
  // It must reset the band only, so the table block is skipped for that submit
  // instead of silently committing whatever table edits were on screen.
  const readsTableFields = data.get("wbsReset") !== "1";

  // Version 26 applies the height field only with "Select height for all
  // rows"; Keep Current and Optimize by content ignore it. Read the mode first
  // so a height typed while another mode is selected never reaches the table.
  const rowHeightMode = data.get("rowHeightMode");
  const knownRowHeightMode = rowHeightMode === "keep" || rowHeightMode === "fixed" || rowHeightMode === "content"
    ? rowHeightMode
    : presentation.table.rowHeightMode;
  const rowHeightValue = data.get("rowHeight");
  const rowHeight = Number(rowHeightValue);
  if (
    readsTableFields
    && knownRowHeightMode === "fixed"
    && typeof rowHeightValue === "string"
    && rowHeightValue.trim() !== ""
    && Number.isFinite(rowHeight)
  ) {
    patch.rowHeight = Math.min(40, Math.max(18, Math.round(rowHeight)));
    presentation.table.rowHeight = patch.rowHeight;
    presentationChanged = true;
  }
  const fontSizeValue = data.get("fontSize");
  const fontSize = Number(fontSizeValue);
  if (readsTableFields && typeof fontSizeValue === "string" && fontSizeValue.trim() !== "" && Number.isFinite(fontSize)) {
    patch.fontSize = Math.min(16, Math.max(9, Math.round(fontSize)));
    presentation.table.fontSize = patch.fontSize;
    presentationChanged = true;
  }
  const family = data.get("fontFamily");
  if (readsTableFields && typeof family === "string" && (TABLE_FONT_FAMILIES as readonly string[]).includes(family)) {
    patch.fontFamily = family as TableFontFamily;
    presentation.table.fontFamily = patch.fontFamily;
    presentationChanged = true;
  }
  const textColor = data.get("textColor");
  if (readsTableFields && isHexColor(textColor)) {
    patch.textColor = textColor.toLowerCase();
    presentation.table.textColor = patch.textColor;
    presentationChanged = true;
  }
  const backgroundColor = data.get("backgroundColor");
  if (readsTableFields && isHexColor(backgroundColor)) {
    patch.backgroundColor = backgroundColor.toLowerCase();
    presentation.table.backgroundColor = patch.backgroundColor;
    presentationChanged = true;
  }
  if (readsTableFields && (rowHeightMode === "keep" || rowHeightMode === "fixed" || rowHeightMode === "content")) {
    patch.rowHeightMode = rowHeightMode;
    presentation.table.rowHeightMode = rowHeightMode;
    presentationChanged = true;
  }
  if (readsTableFields && data.has("tableFields")) {
    // An unchecked checkbox is absent from FormData, so the table fieldset
    // carries a marker input and both flags are read as booleans.
    patch.showIcons = data.get("showIcons") === "on";
    presentation.table.showIcons = patch.showIcons;
    if (data.has("tableLineNumbers")) {
      patch.lineNumbers = data.get("lineNumbers") === "on";
      presentation.table.lineNumbers = patch.lineNumbers;
    }
    presentationChanged = true;
  }

  const keys = Array.from(data.keys());

  if (keys.some((key) => key.startsWith("timescale."))) {
    const nextTimescale = normalizeTimescale({
      lines: Number(data.get("timescale.lines")),
      dateFormat: data.get("timescale.dateFormat"),
      type: data.get("timescale.type"),
      interval: data.get("timescale.interval"),
      ordinalStart: String(data.get("timescale.ordinalStart") ?? "").trim() || null,
      ordinalInterval: data.get("timescale.ordinalInterval"),
      fontSize: Number(data.get("timescale.fontSize")),
      textColor: data.get("timescale.textColor"),
      backgroundColor: data.get("timescale.backgroundColor"),
    }, presentation.timescale);
    const intervalChanged = nextTimescale.interval !== presentation.timescale.interval;
    presentation.timescale = nextTimescale;
    // Tick density follows the chosen interval so header groups, ticks and
    // bar geometry stay on the same date range. Only an actual interval change
    // moves the chart scale; opening the dialog and changing a colour or font
    // must not silently reset the zoom the user picked from the toolbar.
    if (intervalChanged) {
      patch.ganttScale = timescaleTickScale(nextTimescale.interval);
    }
    presentationChanged = true;
  }

  // WBS band format: level colours plus the band's own typeface, ink, height
  // and label selection. Every value is presentation-only and saved with the
  // layout; none of it reaches the schedule model.
  const wbsKeys = keys.filter((key) => key.startsWith("wbs."));
  if (wbsKeys.length || data.has("wbsFields") || data.has("wbsChartFields")) {
    const levelColors: unknown[] = [];
    for (const key of wbsKeys.filter((key) => /^wbs\.color\.\d+$/.test(key))) {
      levelColors[Number(key.slice("wbs.color.".length))] = data.get(key);
    }
    // The Chart Font & Colors fieldset only documents which types are in the box, not the order
    // (pages.txt:29798-29802), while Chart Box Template does (pages.txt:29786). So ticking a box
    // here keeps the order the dedicated dialog established and adds a new type at the end.
    const chartBoxTicks = WBS_CHART_BOX_FIELDS.filter((field) => data.get(`wbs.chartField.${field}`) === "on");
    const chartBoxTickOrder = [
      ...presentation.wbs.chartBoxTemplate.filter((field) => chartBoxTicks.includes(field)),
      ...chartBoxTicks.filter((field) => !presentation.wbs.chartBoxTemplate.includes(field)),
    ];
    presentation.wbs = normalizeWbs({
      ...(levelColors.length ? { levelColors } : {}),
      fontFamily: data.get("wbs.fontFamily"),
      fontSize: data.get("wbs.fontSize"),
      inkMode: data.get("wbs.inkMode"),
      textColor: data.get("wbs.textColor"),
      rowHeight: data.get("wbs.rowHeight"),
      // An unchecked checkbox is absent from FormData, so the label toggles are
      // read as booleans only when the band fieldset submitted its marker.
      labels: data.has("wbsFields")
        ? {
          title: data.get("wbs.label.title") === "on",
          code: data.get("wbs.label.code") === "on",
          name: data.get("wbs.label.name") === "on",
        }
        : undefined,
      chartBackColor: data.get("wbs.chartBackColor"),
      chartBoxColor: data.get("wbs.chartBoxColor"),
      // The same rule for the chart box template: the marker says the fieldset
      // was submitted, so an unticked information type is removed rather ignored.
      chartBoxTemplate: data.has("wbsChartFields") ? chartBoxTickOrder : undefined,
    }, presentation.wbs);
    presentationChanged = true;
  }

  // View > Chart Box Template (Help v26 pages.txt:29783-29795) edits the same stored
  // presentation, but as an ordered list of sized elements rather than a set of ticks: the
  // rows arrive in the order the dialog shows them, and Add / Delete / Shift Up / Shift Down
  // are re-applied here because a submit re-renders the whole shell.
  if (data.has("chartBoxEditor")) {
    const fields = data.getAll("chartBoxField").map(String).filter((field): field is WbsChartBoxField =>
      (WBS_CHART_BOX_FIELDS as readonly string[]).includes(field),
    );
    const widths = data.getAll("chartBoxWidth").map(String);
    const heights = data.getAll("chartBoxHeight").map(String);
    const sizes = cloneChartBoxSizes(presentation.wbs.chartBoxSizes);
    // Each row is read by the name the dialog gives it (chartBoxWidth-code), so a size can only land
    // on the element it was typed for; the positional list is the fallback for a form that still
    // posts the shared name, and the two cannot disagree because the dialog is the only producer.
    fields.forEach((field, index) => {
      const width = data.get(`chartBoxWidth-${field}`) ?? widths[index];
      const height = data.get(`chartBoxHeight-${field}`) ?? heights[index];
      sizes[field] = { width: Number(width), height: Number(height) };
    });
    const knownField = (value: string): WbsChartBoxField | null =>
      ((WBS_CHART_BOX_FIELDS as readonly string[]).includes(value) ? (value as WbsChartBoxField) : null);
    const selected = knownField(String(data.get("chartBoxSelected") ?? ""));
    const action = String(data.get("chartBoxAction") ?? "");
    let next = fields;
    if (action === "add") {
      const pick = knownField(String(data.get("chartBoxAddField") ?? ""));
      if (pick && !next.includes(pick)) next = [...next, pick];
    } else if (action === "delete") {
      // The box never goes empty: a chart with no data element is not a layout CUBI can
      // paint, and the dialog says so on the disabled button rather than silently.
      next = fields.length > 1 && selected ? fields.filter((field) => field !== selected) : fields;
    } else if (action === "shift-up" || action === "shift-down") {
      const from = selected ? fields.indexOf(selected) : -1;
      const to = action === "shift-up" ? from - 1 : from + 1;
      if (from >= 0 && to >= 0 && to < fields.length) {
        next = [...fields];
        [next[from], next[to]] = [next[to], next[from]];
      }
    }
    presentation.wbs = normalizeWbs(
      { ...presentation.wbs, chartBoxTemplate: next, chartBoxSizes: sizes },
      presentation.wbs,
    );
    presentationChanged = true;
  }

  if (data.get("wbsReset") === "1") {
    // Reset restores the band format only; the activity table, timescale, bars,
    // Gantt settings and filters keep their saved values. The chart box keeps
    // its own defaults so a band reset never empties a chart template.
    presentation.wbs = {
      ...DEFAULT_PRESENTATION.wbs,
      levelColors: [...DEFAULT_PRESENTATION.wbs.levelColors],
      labels: { ...DEFAULT_PRESENTATION.wbs.labels },
      chartBoxTemplate: [...DEFAULT_PRESENTATION.wbs.chartBoxTemplate],
      chartBoxSizes: cloneChartBoxSizes(DEFAULT_PRESENTATION.wbs.chartBoxSizes),
    };
    presentationChanged = true;
  }

  // Edit > User Preferences: Time Units, Dates and Currency. An unchecked
  // checkbox is absent from FormData, so each flag is read as a boolean only
  // while its tab submitted; the Example inputs stay previews and are ignored.
  if (keys.some((key) => key.startsWith("formats."))) {
    presentation.formats = formatsFromFormData(data, presentation.formats);
    presentationChanged = true;
  }

  // Edit > User Preferences > Resource Analysis tab (Help printed page 54 of 68, corpus 13625-13628):
  // the interval is a stored preference, not the per-request value the grid used to invent. An
  // unrecognised word falls back to the stored one rather than silently opening the grid at hour.
  if (keys.some((key) => key.startsWith("resourceAnalysis."))) {
    const submitted = data.get("resourceAnalysis.interval");
    const stored = presentation.resourceAnalysis.interval;
    presentation.resourceAnalysis = normalizeResourceAnalysis({
      ...presentation.resourceAnalysis,
      interval: typeof submitted === "string" && RESOURCE_ANALYSIS_INTERVALS.some((option) => option === submitted)
        ? submitted
        : stored,
    });
    presentationChanged = true;
  }

  if (keys.some((key) => key.startsWith("gantt."))) {
    const current = presentation.gantt;
    presentation.gantt = normalizeGanttSettings({
      showBarLabels: data.get("gantt.showBarLabels") === "on",
      labelFontSize: data.get("gantt.labelFontSize"),
      labelColor: data.get("gantt.labelColor"),
      showCalendarNonWorkingTime: data.get("gantt.showCalendarNonWorkingTime") === "on",
      legend: {
        visible: data.get("gantt.legend.visible") === "on",
        position: data.get("gantt.legend.position"),
      },
      sightLines: {
        beforeSummaries: data.get("gantt.sightLines.beforeSummaries") === "on",
        rowInterval: data.get("gantt.sightLines.rowInterval"),
        minorVertical: data.get("gantt.sightLines.minorVertical") === "on",
      },
      // A disabled Data Date fieldset submits nothing; keep the saved line
      // settings rather than resetting them to the fallback.
      dataDateLine: data.has("gantt.dataDateLine.style")
        ? {
            visible: data.get("gantt.dataDateLine.visible") === "on",
            style: data.get("gantt.dataDateLine.style"),
            thickness: data.get("gantt.dataDateLine.thickness"),
            color: data.get("gantt.dataDateLine.color"),
          }
        : current.dataDateLine,
      progressLine: {
        visible: data.get("gantt.progressLine.visible") === "on",
        thickness: data.get("gantt.progressLine.thickness"),
        color: data.get("gantt.progressLine.color"),
      },
    }, current);
    presentationChanged = true;
  }

  if (keys.some((key) => key.startsWith("bar."))) {    const bars = { ...presentation.bars };
    for (const kind of GANTT_BAR_KINDS) {
      const prefix = `bar.${kind}.`;
      if (!keys.some((key) => key.startsWith(prefix))) continue;
      bars[kind] = normalizeBarStyle({
        visible: data.get(`${prefix}visible`) === "on",
        filter: data.get(`${prefix}filter`),
        row: data.get(`${prefix}row`),
        height: data.get(`${prefix}height`),
        pattern: data.get(`${prefix}pattern`),
        startPattern: data.get(`${prefix}startPattern`),
        finishPattern: data.get(`${prefix}finishPattern`),
        startShape: data.get(`${prefix}startShape`),
        bodyShape: data.get(`${prefix}bodyShape`),
        finishShape: data.get(`${prefix}finishShape`),
        startColor: data.get(`${prefix}startColor`),
        bodyColor: data.get(`${prefix}bodyColor`),
        finishColor: data.get(`${prefix}finishColor`),
        borderColor: data.get(`${prefix}borderColor`),
        labelField: data.get(`${prefix}labelField`),
        labelPosition: data.get(`${prefix}labelPosition`),
        necking: data.get(`${prefix}necking`) === "on",
        showWhenCollapsed: data.get(`${prefix}showWhenCollapsed`) === "on",
        showForGroupingBands: data.get(`${prefix}showForGroupingBands`) === "on",
      }, bars[kind]);
      // A disabled Actual/Baseline fieldset never reaches FormData. Keep its
      // saved appearance, but never draw a bar without authoritative dates.
      if (!data.has(`${prefix}filter`)) bars[kind].visible = false;
    }
    patch.bars = bars;
    presentation.bars = bars;
    presentationChanged = true;
  }

  if (keys.some((key) => key.startsWith("filter"))) {
    const previousFilters = presentation.filters;
    let filters = previousFilters;
    // The version 26 form carries the list marker; older payloads only have
    // filterActiveId and keep the single-selection behaviour.
    const v26 = data.get("filterList") === "v26";
    const action = String(data.get("filterAction") ?? "");
    const selectedIds = data.getAll("filterSelected").map((value) => String(value)).filter(Boolean);
    const allActivities = data.get("filterAllActivities") === "on";
    const scopeRaw = data.get("filterScope");
    const scope: ActivityFilterScope = scopeRaw === "global" || scopeRaw === "user" ? scopeRaw : "layout";
    const editingId = String(data.get("filterEditingId") ?? "");
    const rowId = String(data.get("filterRowId") ?? "");
    // List actions apply to the highlighted row; the builder only owns edits.
    const targetId = rowId || editingId || selectedIds[0] || "";

    if (v26) {
      filters = setActivityFilterAllActivities(filters, allActivities);
      // Disabled Select checkboxes are absent from FormData; keep the saved
      // selection while All Activities is checked instead of clearing it.
      if (!allActivities) filters = selectManyActivityFilters(filters, selectedIds);
      filters = setActivityFilterCombine(filters, data.get("filterCombine") === "any" ? "any" : "all");
      filters = setActivityFilterApplyMode(filters, data.get("filterApplyMode") === "highlight" ? "highlight" : "replace");
    }

    if (!v26) {
      const selectedId = String(data.get("filterActiveId") ?? "");
      const deleteRequested = data.get("filterDelete") === "on";
      if (deleteRequested) {
        filters = deleteActivityFilter(filters, selectedId);
      } else {
        const draft = buildFilterDraft(data, "", scope);
        filters = draft ? upsertActivityFilter(filters, draft) : setActiveActivityFilter(filters, selectedId || null);
      }
    } else if (action === "delete") {
      filters = deleteActivityFilter(filters, targetId);
    } else if (action === "cut") {
      // Cut is Copy plus Delete: a default filter is read-only, so it is never
      // placed on the clipboard as if it had been removed.
      const source = findActivityFilter(filters, targetId);
      if (source && canDeleteActivityFilter(source)) {
        filterClipboard = source;
        filters = deleteActivityFilter(filters, targetId);
      }
    } else if (action === "copy") {
      const source = findActivityFilter(filters, targetId);
      if (source) filterClipboard = source;
    } else if (action === "duplicate") {
      filters = duplicateActivityFilter(filters, targetId);
      filters = selectNewestActivityFilter(filters);
    } else if (action === "paste") {
      if (filterClipboard) {
        filters = pasteActivityFilter(filters, filterClipboard, scope);
        filters = selectNewestActivityFilter(filters);
      }
    } else if (action === "make-global") {
      filters = makeGlobalActivityFilter(filters, targetId);
    } else if (action === "copy-as-layout") {
      filters = copyActivityFilterAsLayout(filters, targetId);
      filters = selectNewestActivityFilter(filters);
    } else {
      // All Activities is the applied state; the editor may still hold the
      // previously loaded draft, and re-upserting it would silently undo the
      // user's choice. Only a draft is persisted when All Activities is off.
      if (!allActivities) {
        const draft = buildFilterDraft(data, editingId, scope);
        if (draft) filters = upsertActivityFilter(filters, draft);
      }
    }

    const signature = (state: typeof filters): string => JSON.stringify({
      saved: state.saved,
      selectedIds: state.selectedIds ?? (state.activeId ? [state.activeId] : []),
      combine: state.combine ?? "all",
      allActivities: Boolean(state.allActivities),
      applyMode: state.applyMode ?? "replace",
    });
    if (signature(filters) !== signature(previousFilters)) {
      presentation.filters = filters;
      presentationChanged = true;
    }
  }

  if (data.get("tableReset") === "1") {
    // Reset replaces only the table presentation; timescale, bars, Gantt
    // settings, WBS colours and filters keep their saved values.
    presentation.table = { ...DEFAULT_PRESENTATION.table };
    presentationChanged = true;
  }

  if (presentationChanged) patch.presentation = presentation;
  return patch;
}

/**
 * The height field belongs to "Fixed height for all rows". Mirror that by
 * enabling it only while that radio is chosen, so the dialog cannot invite a
 * height that readLayoutPatch would then ignore.
 */
export function syncRowHeightInput(dialog: HTMLElement): void {
  const mode = dialog.querySelector<HTMLInputElement>('input[name="rowHeightMode"]:checked')?.value ?? "fixed";
  const input = dialog.querySelector<HTMLInputElement>('input[name="rowHeight"]');
  if (!input) return;
  input.disabled = mode !== "fixed";
  input.setAttribute("aria-disabled", String(input.disabled));
}

export function defaultLayoutPatch(): DesktopLayoutPatch {
  return {
    groupBy: "wbs",
    groupLevels: [{ fieldId: "wbs", direction: "asc" }],
    sortColumnId: "wbs",
    sortDirection: "asc",
    sortLevels: [{ columnId: "wbs", direction: "asc" }],
    // The axis density must follow the default timescale, otherwise Restore
    // Defaults leaves a default header over day-density ticks.
    ganttScale: timescaleTickScale(DEFAULT_PRESENTATION.timescale.interval),
    showRelationships: true,
    density: "compact",
    rowHeight: DEFAULT_PRESENTATION.table.rowHeight,
    fontSize: DEFAULT_PRESENTATION.table.fontSize,
    barHeight: 16,
    barTone: "crimson",
    rowHeightMode: DEFAULT_PRESENTATION.table.rowHeightMode,
    fontFamily: DEFAULT_PRESENTATION.table.fontFamily,
    textColor: DEFAULT_PRESENTATION.table.textColor,
    backgroundColor: DEFAULT_PRESENTATION.table.backgroundColor,
    showIcons: DEFAULT_PRESENTATION.table.showIcons,
    lineNumbers: DEFAULT_PRESENTATION.table.lineNumbers,
    bars: DEFAULT_PRESENTATION.bars,
    presentation: DEFAULT_PRESENTATION,
  };
}
