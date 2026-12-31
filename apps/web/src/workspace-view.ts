import type { WorkspaceActivityGroupLevel, WorkspaceActivityRow, WorkspaceCalendarMode, WorkspaceCellValue, WorkspaceMenuKey, WorkspaceColumn, WorkspaceColumnDataType, WorkspaceGanttScale, WorkspaceProjectCalendar, WorkspaceRelationshipRow, WorkspaceRelationshipType, WorkspaceState, WorkspaceWbsMilestone } from "./workspace-model.js";
import { computeNextActivityId } from "./activity-id.js";
import { isSpotlightedActivity, selectedActivityIdList, spotlightWindow, toWorkspaceColumnDataType } from "./workspace-model.js";
import { dissolveRefusal } from "./activity-dissolve.js";
import { RELATIONSHIP_LAG_FOLLOW_PROJECT, RELATIONSHIP_LAG_LABELS, RELATIONSHIP_LAG_OPTIONS } from "./relationship-lag.js";
import { resolvePageSetupPrint, resolvePageSetupTimescaleWindow, type PageSetup, type PageSetupPrintKey, type PageSetupTimescaleWindow } from "./workspace-page-setup.js";
import type { ProjectSummary } from "./session-api.js";
import type { ScenarioMenuState, ScenarioSourceLink } from "./scenario-api.js";
import { menuEntryReason } from "./scenario-merge-dialog.js";
// REF-001: the Projects register's View > Columns > Customize model (Help v26 p.24 of 61).
import {
  addProjectRegisterColumn,
  moveProjectRegisterColumn,
  normalizeProjectRegisterColumns,
  projectRegisterColumnLabel,
  projectRegisterColumnsDialogMarkup,
  readStoredProjectRegisterColumns,
  removeProjectRegisterColumn,
  writeStoredProjectRegisterColumns,
  type ProjectRegisterColumnId,
} from "./project-register-columns.js";
import { GANTT_DAY_MS, clampGanttPanDays, clampGanttZoom, createGanttAxisTicks, createGanttBarGeometry, createGanttLinkGeometry, createGanttNonWorkingBands, createGanttPeriodGroups, createGanttScale, ganttContentWidthPx, ganttDisplayMetrics, ganttRowPitch, isoWeekNumber, ordinalNumberAt, panGanttScale, progressPointRelation, relationshipTypeFromEdges, resolveGanttLabelPosition, timescaleMajorUnit, type GanttBarGeometry, type GanttLinkEdge, type GanttPeriodGroup, type GanttRowMetric, type GanttScale } from "./workspace-gantt.js";
import { filterAndSortActivities } from "./workspace-filter-sort.js";
import { applyAutoReorg, type AutoReorgController } from "./workspace-auto-reorg.js";
import {
  ACTIVITY_EXPORT_SCOPES,
  activitiesForExport,
  activitiesToCsv,
  activityExportFileName,
  activityExportScopeCount,
  computeActivityCounts,
  type ActivityCounts,
  type ActivityExportScope,
} from "./workspace-activity-scope.js";
import {
  applyActivityFilterState,
  createActivityFilterDateContext,
  describeActivityFilter,
  type ActivityFilterApplication,
} from "./workspace-activity-filters.js";
import {
  buildWbsTreeGuides,
  buildWorkspaceDisplayRows,
  collapseAllWbsIds,
  collapseToWbsIds,
  collectWbsGroupIds,
  getCollapsedWbsIds,
  isWorkspaceBandRow,
  setCollapsedWbsIds,
  toggleCollapsedWbs,
  wbsNodeDepths,
  type WbsTreeGuide,
  type WorkspaceDisplayRow,
  type WorkspaceFieldGroupRow,
  type WorkspaceWbsGroupRow,
  type WorkspaceWbsGroupSummary,
} from "./workspace-wbs-display.js";
import {
  WORKSPACE_GROUP_FIELDS,
  groupFieldLabel,
  isWorkspaceGroupFieldId,
  type WorkspaceGroupField,
} from "./workspace-grouping.js";
import { formatWorkspaceCalendarDate } from "./workspace-calendar-display.js";
import {
  CREATE_WIZARD_CONTRACT,
  clampWizardStep,
  createWizardFieldNames,
  createWizardFooterMarkup,
  createWizardIncomplete,
  createWizardPanelAttributes,
  createWizardProgressMarkup,
  createWizardStepOf,
  createWizardSteps,
  stepCreateWizard,
  type CreateWizardStep,
} from "./workspace-create-wizard.js";
import {
  formatCostValue,
  formatDisplayDate,
  formatDisplayDateTime,
  formatDurationQuantity,
  formatUnitCount,
  isCostColumn,
  isDurationColumn,
  isWorkUnitColumn,
  storedTimeUnit,
  timeFactorsFromCalendar,
  type TimeFactorSet,
} from "./workspace-formats.js";
import { getWorkspaceNavigation, getWorkspaceNavigationLabel, getWorkspaceNavigationStatusLabel, getWorkspaceNavigationSubmenuLabel } from "./workspace-navigation.js";
import { localizeWorkspaceLabel, translateWorkspaceText, translateWorkspaceUiText } from "./workspace-localization.js";
import { SCHEDULING_REFERENCE_CATALOG } from "./scheduling-reference-catalog.generated.js";
import { cubiPlatformLogoUrl } from "./cubi-brand-assets.js";
import { workspaceIcon, type WorkspaceIconName } from "./workspace-icons.js";
import { WORKSPACE_WINDOW_ICONS } from "./workspace-command-icons.js";
import { contextAddCommands, type ContextAddItem } from "./workspace-context-add.js";
// WS-011: the tab-group title bar has to read exactly like the chrome tab it names (Help v26
// pages.txt:1732 — the title bar carries the active tab's name), so the pane headers take the shell's own
// window→title table rather than a second list that can drift from it.
import { WINDOW_TITLES, type DesktopCommand } from "./workspace-desktop-shell.js";
import {
  DEFAULT_TAB_GROUP_SPLIT,
  MAX_TAB_GROUP_SPLIT,
  MIN_TAB_GROUP_SPLIT,
  dropTargetForTab,
  evenSplit,
  isTabGroupTiled,
  pairSplitPercent,
  stepTabGroupSplit,
  tabGroupShowsStrip,
  tabGroupSplitPercent,
  tabGroupTiling,
  type TabGroupArrangement,
  type TabGroupDropTarget,
  type TabGroupRect,
  type TabGroupSplitRef,
  type WorkspaceTabBand,
  type WorkspaceTabGroup,
} from "./workspace-tab-groups.js";
import { defaultToolbarConfig, toolbarConfigSignature, type ToolbarWorkspaceConfig } from "./workspace-toolbar-config.js";
import { refreshToolbarRailCommands, renderToolbarRails, closeToolbarSurfaces, type ToolbarRailSession } from "./workspace-toolbar-view.js";
import { buildWbsHierarchy, wbsActivityCounts, wbsMoveAvailability } from "./workspace-wbs-hierarchy.js";
import { weightedPercentComplete, wbsStatusLabel, wbsTechniqueLabel } from "./workspace-wbs-milestones.js";
import {
  nextWbsCopyCode,
  wbsClipboardLabels,
  wbsClipboardText,
  type WorkspaceWbsClipboardEntry,
} from "./workspace-wbs-clipboard.js";
import { anchorPoint, openContextMenu, type ContextMenuItem } from "./workspace-context-menu.js";
import { buildActivityNetwork, clampNetworkZoom, layoutActivityNetwork, NETWORK_ZOOM_MAX, NETWORK_ZOOM_MIN, readNetworkZoom, renderActivityNetwork, storeNetworkZoom, type ActivityNetworkRenderOptions } from "./workspace-network.js";
import { activeIndustryLabel } from "./workspace-terminology.js";
import {
  applyNetworkLayoutFile,
  buildNetworkLayoutFile,
  downloadNetworkLayoutFile,
  movedNetworkPosition,
  networkLayoutFileName,
  networkLayoutNameTaken,
  openNetworkOptionsDialog,
  openOpenNetworkPositionsDialog,
  openSaveNetworkPositionsDialog,
  readNetworkOptions,
  readNetworkPositions,
  releaseNetworkHold,
  rememberNetworkLayoutName,
  resolveNetworkPositions,
  serializeNetworkLayoutFile,
  storeNetworkOptions,
  storeNetworkPositions,
  type ActivityNetworkOptions,
  type ActivityNetworkPosition,
  type NetworkCopySource,
  type NetworkLayoutFile,
} from "./workspace-network-options.js";
import { readTraceLogicDepths, renderTraceLogic, storeTraceLogicDepths } from "./workspace-trace-logic.js";
import {
  ACTIVITY_USAGE_DEFAULT_PREFS,
  readActivityUsagePrefs,
  renderActivityUsage,
  storeActivityUsagePrefs,
  type ActivityUsageSource,
} from "./workspace-activity-usage.js";
import {
  ACTIVITY_USAGE_DEFAULT_FIELDS,
  ACTIVITY_USAGE_FIELD_PRESETS,
  ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS,
  activityUsageSpreadsheetMenuItems,
  openActivityUsageFieldsDialog,
  openActivityUsageOptionsDialog,
  readActivityUsageFields,
  readActivityUsageSpreadsheetOptions,
  storeActivityUsageFields,
  storeActivityUsageSpreadsheetOptions,
  type ActivityUsageFieldId,
  type ActivityUsageSpreadsheetOptions,
} from "./workspace-usage-spreadsheet-options.js";
import {
  PROFILE_OPTIONS_DEFAULTS,
  openProfileOptionsDialog,
  profileOptionsMenuItems,
  readProfileOptions,
  storeProfileOptions,
  type ProfileOptions,
} from "./workspace-profile-options.js";
import type { EarnedValuePeriodSeriesSource } from "./workspace-evm-period-series.js";
import { activityDurationDefault } from "./workspace-administration.js";
import {
  DEFAULT_CHART_BOX_SIZES,
  DEFAULT_PRESENTATION,
  GANTT_BAR_KINDS,
  WBS_CHART_BOX_FIELDS,
  activityBarFacts,
  barKindMatchesFilter,
  barLabelText,
  chartBoxBoxWidth,
  chartBoxTotalWidth,
  ganttFinishIdName,
  hasActualDates,
  hasBaselineDates,
  presentationFontFamily,
  selectPrimaryBarKind,
  wbsBandInk,
  wbsLevelColor,
  type GanttBarKind,
  type GanttBarStyle,
  type GanttLabelFormat,
  type DisplayFormats,
  type WbsChartBoxField,
  type WorkspacePresentation,
} from "./workspace-presentation.js";

const labels = {
  en: {
    project: "Project", schedule: "Schedule", progress: "Progress", resources: "Resources", cost: "Cost", documents: "Documents", procurement: "Procurement", reports: "Reports", control: "Control", settings: "Settings", mainMenu: "Main Menu", currentSurface: "Current workspace surface", submenu: "submenu", formulaColumn: "formula column", fieldChooser: "Field Chooser", fields: "Fields", undo: "Undo", redo: "Redo", layoutHistory: "Layout history", layoutUndone: "Last layout change undone.", layoutRedone: "Layout change reapplied.", layoutRestored: "Layout revision restored.", layoutHistoryEmpty: "No earlier layout revision is available.", layoutSaveFailed: "Layout change was not saved.", layoutConflict: "Another session changed this layout. The latest saved revision was reloaded.", restore: "Restore", revisionOption: "revision", columnUnit: "column(s)", add: "Add", addAll: "Add all", remove: "Remove", moveUp: "Move up", moveDown: "Move down", narrower: "Narrower", wider: "Wider", alignStart: "Align left", alignCenter: "Align center", alignEnd: "Align right", pin: "Pin", unpin: "Unpin", freeze: "Freeze", unfreeze: "Unfreeze", hide: "Hide", show: "Show", rename: "Rename", findings: "Findings", proposedActions: "Proposed Actions", traceability: "Traceability", sources: "Sources", approvalRequired: "Approval Required", humanApprovalRequired: "Human approval required", noApprovalFlag: "No approval flag", sourceUnit: "source(s)", activityLinkUnit: "activity link(s)", evidenceUnit: "evidence", inspections: "Inspections", qualityNcr: "Quality / NCR", safety: "Safety", punchCloseout: "Punch / Closeout", due: "Due", supplier: "Supplier", reference: "Ref", amount: "Amount", itemUnit: "item(s)", linkedReferenceUnit: "linked reference(s)", stored: "stored", noStorage: "no storage", approval: "Approval", date: "Date", notices: "Notices", changeCases: "Change Cases", claims: "Claims", impactLinks: "Impact Links", scheduleLabel: "Schedule", costLabel: "Cost", noticeLabel: "Notice", changeLabel: "Change", entitlement: "Entitlement", decision: "Decision", impactLinkLabel: "Impact links",
    referenceTitle: "Scheduling logic & implementation reference", referenceDescription: "Browse scheduling requirements, calculation contracts and review evidence. A listed requirement is not proof of implementation; status is evidence-based.", referenceSearch: "Search the reference", referenceSearchPlaceholder: "Search by ID, rule, option, or status…", referenceNoMatches: "No matching entries.", referenceVersion: "Reference version", referenceAsOf: "Catalog date", referenceRequirementCount: "requirements", referenceFormulaCount: "calculation contracts", referenceDocumentationCount: "documentation review tracks", referenceMappedStatus: "Mapped; parity not yet proven", referenceGapStatus: "Known implementation gap", referenceInventoryStatus: "Inventory / acceptance evidence required", referenceFormulaStatus: "Formula contract; parity not yet proven", referenceRuleLabel: "Required behavior", referenceOptionsLabel: "Options", referenceGapLabel: "Known gap / remaining work", referenceInputsLabel: "Inputs", referenceCalendarRulesLabel: "Units & calendar rules", referenceEdgeCasesLabel: "Edge cases", referenceReviewLabel: "Review status", referenceRemainingLabel: "Remaining review work", referenceLinkedReqLabel: "Related requirement IDs", referenceRelationshipsGroupLabel: "Relationships & lag", referenceCalendarsGroupLabel: "Calendars & work time", referenceOptionsGroupLabel: "Schedule options & Data Date", referenceResourcesGroupLabel: "Resources & leveling", referenceProgressGroupLabel: "Progress & baselines", referenceOtherGroupLabel: "Other project-control areas", referenceFormulaGroupLabel: "Calculation formula contracts", referenceDocumentationGroupLabel: "Documentation review register", referenceCatalogGroupLabel: "Requirement catalogue", referenceDocReviewedLabel: "Core behavior extracted", referenceDocPartialLabel: "Partially reviewed", referenceDocPendingLabel: "Review not complete", referenceReviewNotice: "This catalogue is for traceability. Editing controls, persistent schedule updates and execution must be wired to the shared scheduling core and acceptance-tested separately.",
    wbs: "Project / WBS", wbsCreate: "Add WBS", wbsEdit: "Edit selected WBS", wbsCode: "Code", wbsName: "Name", wbsParent: "Parent WBS", wbsProjectRoot: "Project root", wbsSequence: "Sequence", wbsSave: "Save WBS", wbsDelete: "Delete selected", wbsReassignDelete: "Reassign activities to parent and delete", wbsSelectPrompt: "Select a WBS node to edit.", wbsMutationFailed: "WBS change failed.", wbsDeleteConfirm: "Delete this WBS node?", activities: "Activity Grid", activityCreate: "Add activity", activityEdit: "Edit activity", activityId: "Activity ID", activityName: "Activity name", activityDuration: "Duration", activityDurationUnit: "Duration unit", activityWbs: "WBS", activityCreateFailed: "Activity could not be saved.", activityFilter: "Filter activities", activityFilterPlaceholder: "ID, name, WBS, status…", activitySort: "Sort by", groupBy: "Group by", groupNone: "No grouping", sortNone: "Original order", sortAscending: "Ascending", sortDescending: "Descending", matchingActivities: "activities shown", noMatchingActivities: "No activities match the current filter.", gantt: "Gantt Chart", details: "Details", interchange: "Import / Export", resourceCapacity: "Resource Max Units / Time", scheduleOptions: "Schedule Options", runSchedule: "Run Schedule", formulaEditor: "Formula editor", scheduleReference: "Scheduling Code Reference", issues: "Field Issues", assurance: "Field Assurance", noActivities: "No activities loaded", noWbs: "No WBS elements loaded", noSchedule: "No scheduled activities", revision: "Revision", projectSettings: "Project settings", critical: "Critical", smartGuide: "Smart Guide", controlSummary: "Control Summary", metrics: "Metrics", commercial: "Changes & Claims", siteLogs: "Daily Field Logs", attendance: "Attendance", equipment: "Equipment",
    logic: "Logic / Relationships", predecessorsColumn: "Predecessors", relationshipCreate: "Add relationship", predecessor: "Predecessor", successor: "Successor", relationshipType: "Type", relationshipLag: "Lag", relationshipLagUnit: "Lag unit", relationshipDelete: "Delete", relationshipDeleteConfirm: "Delete this relationship? Dates are recalculated after the change.", relationshipEdit: "Edit", relationshipSave: "Save relationship", noRelationships: "No relationships defined yet.", relationshipCreateFailed: "Relationship could not be saved.", relationshipDeleteFailed: "Relationship could not be deleted.", relationshipConflict: "The relationship changed in another session. Reload and try again.", relationshipLagCalendar: "Calendar for scheduling Relationship Lag", relationshipLagCalendarNone: "Follow the project option", relationshipLagCalendarRef: "Calendar version", relationshipLagCalendarRefNone: "The calendars these activities already use", relationshipLagSave: "Save lag calendar", relationshipLagClear: "Remove lag override", workingDay: "Working day", workingHour: "Working hour",
    ganttScaleLabel: "Timeline scale", scaleDay: "Day", scaleWeek: "Week", scaleMonth: "Month", scaleQuarter: "Quarter", scaleYear: "Year", ganttLinks: "Dependency links", ganttLinksToggle: "Dependency links", ganttLinksOn: "Shown", ganttLinksOff: "Hidden", milestone: "Milestone",
  },
  fa: {
    project: "پروژه", schedule: "زمان‌بندی", progress: "پیشرفت", resources: "منابع", cost: "هزینه", documents: "اسناد", procurement: "تدارکات", reports: "گزارش‌ها", control: "کنترل", settings: "تنظیمات", mainMenu: "منوی اصلی", currentSurface: "سطح فعلی محیط کار", submenu: "زیرمنو", formulaColumn: "ستون فرمول", fieldChooser: "انتخاب‌گر فیلد", fields: "فیلدها", undo: "بازگردانی", redo: "تکرار", layoutHistory: "تاریخچهٔ چیدمان", layoutUndone: "آخرین تغییر چیدمان بازگردانی شد.", layoutRedone: "تغییر چیدمان دوباره اعمال شد.", layoutRestored: "نسخهٔ چیدمان بازگردانی شد.", layoutHistoryEmpty: "نسخهٔ قدیمی‌تری از چیدمان در دسترس نیست.", layoutSaveFailed: "تغییر چیدمان ذخیره نشد.", layoutConflict: "نشست دیگری این چیدمان را تغییر داد. آخرین نسخهٔ ذخیره‌شده دوباره بارگذاری شد.", restore: "بازگردانی نسخه", revisionOption: "نسخه", columnUnit: "ستون", add: "افزودن", addAll: "افزودن همه", remove: "حذف", moveUp: "جابجایی به بالا", moveDown: "جابجایی به پایین", narrower: "باریک‌تر", wider: "عریض‌تر", alignStart: "تراز چپ", alignCenter: "تراز وسط", alignEnd: "تراز راست", pin: "سنجاق کردن", unpin: "برداشتن سنجاق", freeze: "ثابت کردن", unfreeze: "لغو ثابت‌سازی", hide: "پنهان کردن", show: "نمایش", rename: "تغییر نام", findings: "یافته‌ها", proposedActions: "اقدامات پیشنهادی", traceability: "ردیابی", sources: "منابع", approvalRequired: "نیازمند تأیید", humanApprovalRequired: "نیازمند تأیید انسانی", noApprovalFlag: "بدون پرچم تأیید", sourceUnit: "منبع", activityLinkUnit: "پیوند فعالیت", evidenceUnit: "مستند", inspections: "بازرسی‌ها", qualityNcr: "کیفیت / NCR", safety: "ایمنی", punchCloseout: "پانچ / بستن موارد", due: "سررسید", supplier: "تأمین‌کننده", reference: "مرجع", amount: "مبلغ", itemUnit: "مورد", linkedReferenceUnit: "مرجع پیوندشده", stored: "ذخیره‌شده", noStorage: "بدون ذخیره‌سازی", approval: "تأیید", date: "تاریخ", notices: "اعلان‌ها", changeCases: "موارد تغییر", claims: "ادعاها", impactLinks: "پیوندهای اثر", scheduleLabel: "زمان‌بندی", costLabel: "هزینه", noticeLabel: "اعلان", changeLabel: "تغییر", entitlement: "استحقاق", decision: "تصمیم", impactLinkLabel: "پیوندهای اثر",
    referenceTitle: "مرجع منطق و پیاده‌سازی زمان‌بندی", referenceDescription: "الزامات زمان‌بندی، قراردادهای محاسباتی و شواهد بازبینی را مرور کنید. ثبت یک الزام به‌معنای اثبات پیاده‌سازی نیست؛ وضعیت بر پایهٔ شواهد است.", referenceSearch: "جست‌وجو در مرجع", referenceSearchPlaceholder: "جست‌وجو بر اساس شناسه، قاعده، گزینه یا وضعیت…", referenceNoMatches: "موردی با این جست‌وجو یافت نشد.", referenceVersion: "نسخه مرجع", referenceAsOf: "تاریخ کاتالوگ", referenceRequirementCount: "الزام", referenceFormulaCount: "قرارداد محاسباتی", referenceDocumentationCount: "مسیر بازبینی مستندات", referenceMappedStatus: "مسیر کد شناسایی شده؛ تطبیق هنوز اثبات نشده", referenceGapStatus: "شکاف اجرایی شناخته‌شده", referenceInventoryStatus: "تکمیل فهرست و شواهد پذیرش لازم است", referenceFormulaStatus: "قرارداد فرمول؛ تطبیق هنوز اثبات نشده", referenceRuleLabel: "رفتار الزامی", referenceOptionsLabel: "گزینه‌ها", referenceGapLabel: "شکاف شناخته‌شده / کار باقیمانده", referenceInputsLabel: "ورودی‌ها", referenceCalendarRulesLabel: "واحدها و قواعد تقویم", referenceEdgeCasesLabel: "حالت‌های مرزی", referenceReviewLabel: "وضعیت بازبینی", referenceRemainingLabel: "کار باقیمانده در بازبینی", referenceLinkedReqLabel: "شناسه‌های الزامات مرتبط", referenceRelationshipsGroupLabel: "روابط و وقفه‌ها", referenceCalendarsGroupLabel: "تقویم‌ها و ساعات کاری", referenceOptionsGroupLabel: "گزینه‌های زمان‌بندی و تاریخ داده", referenceResourcesGroupLabel: "منابع و تسطیح", referenceProgressGroupLabel: "پیشرفت و مبناها", referenceOtherGroupLabel: "سایر حوزه‌های کنترل پروژه", referenceFormulaGroupLabel: "قرارداد فرمول‌های محاسباتی", referenceDocumentationGroupLabel: "دفتر ثبت بازبینی مستندات", referenceCatalogGroupLabel: "فهرست الزامات", referenceDocReviewedLabel: "رفتار اصلی استخراج شده", referenceDocPartialLabel: "بازبینی جزئی", referenceDocPendingLabel: "بازبینی کامل نشده", referenceReviewNotice: "این فهرست برای ردیابی الزامات است. کنترل‌های ویرایش، به‌روزرسانی پایدار زمان‌بندی و اجرای محاسبه باید جداگانه به هستهٔ مشترک متصل و با آزمون پذیرش تأیید شوند.",
    wbs: "پروژه / WBS", wbsCreate: "افزودن ساختار شکست", wbsEdit: "ویرایش ساختار انتخاب‌شده", wbsCode: "کد", wbsName: "نام", wbsParent: "والد", wbsProjectRoot: "ریشهٔ پروژه", wbsSequence: "ترتیب", wbsSave: "ذخیره", wbsDelete: "حذف مورد انتخاب‌شده", wbsReassignDelete: "انتقال فعالیت‌ها به والد و حذف", wbsSelectPrompt: "برای ویرایش یک ردیف را انتخاب کنید.", wbsMutationFailed: "تغییر ساختار شکست ناموفق بود.", wbsDeleteConfirm: "این ردیف ساختار شکست حذف شود؟", activities: "جدول فعالیت‌ها", activityCreate: "افزودن فعالیت", activityEdit: "ویرایش فعالیت", activityId: "شناسه فعالیت", activityName: "نام فعالیت", activityDuration: "مدت", activityDurationUnit: "واحد مدت", activityWbs: "ساختار شکست", activityCreateFailed: "ذخیره فعالیت انجام نشد.", activityFilter: "پالایش فعالیت‌ها", activityFilterPlaceholder: "شناسه، نام، WBS، وضعیت…", activitySort: "ترتیب بر اساس", groupBy: "گروه‌بندی بر اساس", groupNone: "بدون گروه‌بندی", sortNone: "ترتیب اصلی", sortAscending: "صعودی", sortDescending: "نزولی", matchingActivities: "فعالیت نمایش‌داده‌شده", noMatchingActivities: "هیچ فعالیتی با پالایهٔ فعلی مطابقت ندارد.", gantt: "گانت", details: "جزئیات", interchange: "ورود / خروجی", resourceCapacity: "حداکثر واحد / زمان منبع", scheduleOptions: "تنظیمات زمان‌بندی", runSchedule: "اجرای زمان‌بندی", formulaEditor: "ویرایشگر فرمول", scheduleReference: "مرجع کد زمان‌بندی", issues: "مسائل کارگاه", assurance: "کنترل کیفیت و ایمنی", noActivities: "فعالیتی بارگذاری نشده است", noWbs: "ساختار شکست کار بارگذاری نشده است", noSchedule: "فعالیت زمان‌بندی‌شده‌ای وجود ندارد", revision: "نسخه", projectSettings: "تنظیمات پروژه", critical: "بحرانی", smartGuide: "راهنمای هوشمند", controlSummary: "خلاصه کنترل", metrics: "شاخص‌ها", commercial: "تغییرات و ادعاها", siteLogs: "گزارش‌های روزانه کارگاه", attendance: "حضور و غیاب", equipment: "ماشین‌آلات",
    logic: "منطق / روابط", predecessorsColumn: "پیش‌نیازها", relationshipCreate: "افزودن رابطه", predecessor: "پیش‌نیاز", successor: "پس‌نیاز", relationshipType: "نوع", relationshipLag: "وقفه", relationshipLagUnit: "واحد وقفه", relationshipDelete: "حذف", relationshipDeleteConfirm: "این رابطه حذف شود؟ تاریخ‌ها پس از تغییر دوباره محاسبه می‌شوند.", relationshipEdit: "ویرایش", relationshipSave: "ذخیرهٔ رابطه", noRelationships: "هنوز رابطه‌ای تعریف نشده است.", relationshipCreateFailed: "ذخیره رابطه انجام نشد.", relationshipDeleteFailed: "حذف رابطه انجام نشد.", relationshipConflict: "رابطه در نشست دیگری تغییر کرده است. صفحه را دوباره بارگذاری کنید.", relationshipLagCalendar: "تقویم محاسبهٔ وقفهٔ رابطه", relationshipLagCalendarNone: "همان گزینهٔ کل پروژه", relationshipLagCalendarRef: "نسخهٔ تقویم", relationshipLagCalendarRefNone: "تقویم خود فعالیت‌های این رابطه", relationshipLagSave: "ذخیرهٔ تقویم وقفه", relationshipLagClear: "برداشتن جایگزینی وقفه", workingDay: "روز کاری", workingHour: "ساعت کاری",
    ganttScaleLabel: "مقیاس زمان‌بندی", scaleDay: "روز", scaleWeek: "هفته", scaleMonth: "ماه", scaleQuarter: "فصل", scaleYear: "سال", ganttLinks: "پیوندهای وابستگی", ganttLinksToggle: "نمایش پیوندهای وابستگی", ganttLinksOn: "نمایش", ganttLinksOff: "پنهان", milestone: "نقطه عطف",
  },
} as const;

const ACTIVITY_CREATE_FIELDS = {
  activity_type: {
    label: { en: "Activity type", fa: "نوع فعالیت" },
    defaultValue: "Task Dependent",
    options: [
      { value: "Task Dependent", en: "Task Dependent", fa: "وابسته به فعالیت" },
      { value: "Resource Dependent", en: "Resource Dependent", fa: "وابسته به منابع" },
      { value: "Level of Effort", en: "Level of Effort", fa: "سطح تلاش" },
      { value: "Start Milestone", en: "Start Milestone", fa: "نقطه عطف شروع" },
      { value: "Finish Milestone", en: "Finish Milestone", fa: "نقطه عطف پایان" },
      { value: "WBS Summary", en: "WBS Summary", fa: "خلاصه WBS" },
    ],
  },
  status: {
    label: { en: "Status", fa: "وضعیت" },
    defaultValue: "Not Started",
    options: [
      { value: "Not Started", en: "Not Started", fa: "شروع‌نشده" },
      { value: "In Progress", en: "In Progress", fa: "در حال اجرا" },
      { value: "Completed", en: "Completed", fa: "تکمیل‌شده" },
    ],
  },
  status_code: {
    label: { en: "Status code", fa: "کد وضعیت" },
    defaultValue: "Planned",
    options: [
      { value: "Planned", en: "Planned", fa: "برنامه‌ریزی‌شده" },
      { value: "Active", en: "Active", fa: "فعال" },
      { value: "Inactive", en: "Inactive", fa: "غیرفعال" },
      { value: "What-If", en: "What-If", fa: "فرضی" },
      { value: "Requested", en: "Requested", fa: "درخواست‌شده" },
      { value: "Template", en: "Template", fa: "الگو" },
    ],
  },
  percent_complete_type: {
    label: { en: "Percent complete type", fa: "نوع درصد تکمیل" },
    defaultValue: "DURATION",
    options: [
      { value: "DURATION", en: "Duration", fa: "مدت" },
      { value: "UNITS", en: "Units", fa: "واحد" },
      { value: "PHYSICAL", en: "Physical", fa: "فیزیکی" },
      { value: "SCOPE", en: "Scope", fa: "دامنه" },
    ],
  },
  duration_type: {
    label: { en: "Duration type", fa: "نوع مدت" },
    defaultValue: "Fixed Duration & Units",
    options: [
      { value: "Fixed Units/Time", en: "Fixed Units/Time", fa: "واحد/زمان ثابت" },
      { value: "Fixed Duration & Units/Time", en: "Fixed Duration & Units/Time", fa: "مدت و واحد/زمان ثابت" },
      { value: "Fixed Units", en: "Fixed Units", fa: "واحد ثابت" },
      { value: "Fixed Duration & Units", en: "Fixed Duration & Units", fa: "مدت و واحد ثابت" },
    ],
  },
  leveling_priority: {
    label: { en: "Leveling priority", fa: "اولویت تسطیح منابع" },
    defaultValue: "Normal",
    options: [
      { value: "Top", en: "Top", fa: "بالاترین" },
      { value: "High", en: "High", fa: "زیاد" },
      { value: "Normal", en: "Normal", fa: "عادی" },
      { value: "Low", en: "Low", fa: "کم" },
      { value: "Lowest", en: "Lowest", fa: "پایین‌ترین" },
    ],
  },
} as const;

type ActivityCreateChoiceField = keyof typeof ACTIVITY_CREATE_FIELDS;

function getActivityCreateFieldLabel(locale: string, field: ActivityCreateChoiceField): string {
  const label = ACTIVITY_CREATE_FIELDS[field].label;
  return translateWorkspaceUiText(locale, label.en, label.fa);
}

function renderActivityCreateOptions(
  locale: string,
  field: ActivityCreateChoiceField,
  selectedValue?: string,
): string {
  const config = ACTIVITY_CREATE_FIELDS[field];
  const selected = selectedValue || config.defaultValue;
  return config.options.map((option) =>
    `<option value="${escapeAttribute(option.value)}" ${option.value === selected ? "selected" : ""}>${escapeHtml(translateWorkspaceUiText(locale, option.en, option.fa))}</option>`
  ).join("");
}

type WorkspaceLabels = Record<keyof typeof labels.en, string>;

function getWorkspaceLabels(locale: string): WorkspaceLabels {
  return Object.fromEntries(Object.entries(labels.en).map(([key, english]) => {
    const packed = translateWorkspaceText(locale, `workspace.${key}`, "");
    if (packed) return [key, packed];
    const persian = (labels.fa as Record<string, string>)[key] ?? english;
    return [key, translateWorkspaceUiText(locale, english, persian)];
  })) as WorkspaceLabels;
}

function uiText(locale: string, en: string, fa: string): string {
  return translateWorkspaceUiText(locale, en, fa);
}

type WorkspaceRenderRecord = { state: WorkspaceState; options: WorkspaceRendererOptions };
const workspaceRenderRecords = new WeakMap<HTMLElement, WorkspaceRenderRecord>();
const activityDetailsTabByContainer = new WeakMap<HTMLElement, string>();
const activityDetailsVisibleTabsByContainer = new WeakMap<HTMLElement, Set<string>>();
const projectDetailsTabByContainer = new WeakMap<HTMLElement, string>();
const wbsDetailsTabByContainer = new WeakMap<HTMLElement, string>();
const wbsViewByContainer = new WeakMap<HTMLElement, "table" | "chart">();
// The Cut/Copy clipboard is page-local, one entry per WBS surface container.
const wbsClipboardByContainer = new WeakMap<HTMLElement, WorkspaceWbsClipboardEntry>();
const ACTIVITY_DETAILS_TABS_STORAGE_KEY = "cubi:activity-details-visible-tabs:v2";
const workspaceEventDelegation = new WeakSet<HTMLElement>();
const workspaceStickyOffsetsCache = new WeakMap<readonly WorkspaceColumn[], ReadonlyMap<string, number>>();
const WORKSPACE_SPLIT_STORAGE_KEY = "cubi:workspace:split";
const WORKSPACE_TOP_LAYOUT_STORAGE_KEY = "cubi:workspace:top-layout";
const WORKSPACE_BOTTOM_LAYOUT_STORAGE_KEY = "cubi:workspace:bottom-layout";
// The reference splits the workbench evenly: the activity table and the Gantt
// each own half of the work area, with the table filler ending at the divider.
const DEFAULT_TABLE_SPLIT = 50;
const DEFAULT_DETAILS_SPLIT = 70;
const MIN_TABLE_SPLIT = 25;
const MAX_TABLE_SPLIT = 75;
const MIN_DETAILS_SPLIT = 40;
const MAX_DETAILS_SPLIT = 80;
// Help G57530-01, Edit Column dialog box, printed page 58: "Change the width by
// choosing a number from 10 to 1000." The pointer and keyboard resize paths
// share those bounds so a width chosen in the dialog is not snapped back by
// the next drag. FallbackWidth is the contract default (120) used only when a
// header carries no recorded width yet.
// Exported so the resize tests assert the printed bound itself, not a copy of it.
export const MIN_COLUMN_WIDTH = 10;
export const MAX_COLUMN_WIDTH = 1000;
const UNMEASURED_COLUMN_WIDTH = 120;

function splitStorageKey(kind: "table-gantt" | "details", state: WorkspaceState): string {
  // Presentation-only preference: scoped to tenant, project, workspace window
  // and pane, so two windows never overwrite each other's split.
  return [
    WORKSPACE_SPLIT_STORAGE_KEY,
    encodeURIComponent(state.context.tenant_id ?? ""),
    encodeURIComponent(state.context.project_id),
    state.activeMenu,
    kind,
  ].join(":");
}

export type WorkspaceTopLayout = "table-only" | "table-gantt" | "activity-network" | "activity-usage-spreadsheet";
export const WORKSPACE_TOP_LAYOUTS: readonly WorkspaceTopLayout[] = [
  "table-only",
  "table-gantt",
  "activity-network",
  "activity-usage-spreadsheet",
];
export type WorkspaceBottomLayout = "details" | "trace-logic" | "usage-profile" | "usage-spreadsheet" | "none";

function topLayoutStorageKey(state: WorkspaceState): string {
  // Presentation-only preference scoped like the pane splits, so a second
  // project or window never inherits another plan's chosen layout.
  return [
    WORKSPACE_TOP_LAYOUT_STORAGE_KEY,
    encodeURIComponent(state.context.tenant_id ?? ""),
    encodeURIComponent(state.context.project_id),
    state.activeMenu,
  ].join(":");
}

function bottomLayoutStorageKey(state: WorkspaceState): string {
  return [
    WORKSPACE_BOTTOM_LAYOUT_STORAGE_KEY,
    encodeURIComponent(state.context.tenant_id ?? ""),
    encodeURIComponent(state.context.project_id),
    state.activeMenu,
  ].join(":");
}

function networkZoomStorageKey(state: WorkspaceState): string {
  return [
    "cubi:workspace:network-zoom",
    encodeURIComponent(state.context.tenant_id ?? ""),
    encodeURIComponent(state.context.project_id),
    state.activeMenu,
  ].join(":");
}

function networkStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

function networkHoldKey(state: WorkspaceState): string {
  return [
    encodeURIComponent(state.context.tenant_id ?? ""),
    encodeURIComponent(state.context.project_id),
    state.activeMenu,
  ].join(":");
}

/**
 * Resolves the options, user-positioned boxes and Auto-Reorganization hold the Activity Network
 * paints with. Help Ch.7 :18850-18895 names the layout choices; Ch.11 :24285-24339 says the switch
 * holds the active window's arrangement still until a view change, filter, cut, copy, paste or
 * refresh reorganizes it (the controller epoch advances on every one of those).
 */
function buildNetworkRenderOptions(
  state: WorkspaceState,
  options: WorkspaceRendererOptions,
): { options: ActivityNetworkOptions; userPositions: Record<string, ActivityNetworkPosition>; render: ActivityNetworkRenderOptions } {
  const storage = networkStorage();
  const settings = readNetworkOptions(storage, state.context, state.activeMenu);
  const userPositions = readNetworkPositions(storage, state.context, state.activeMenu);
  const controller = options.autoReorg;
  const disabled = Boolean(controller && !controller.isEnabled("schedule"));
  const epoch = controller?.epoch ?? 0;
  const key = networkHoldKey(state);
  return {
    options: settings,
    userPositions,
    render: {
      options: settings,
      userPositions,
      resolvePositions: (computed) => resolveNetworkPositions({ computed, user: userPositions, disabled, controller, key, epoch }),
    },
  };
}

/** The network needs persisted activities and relationships; the table does not. */
export function isWorkspaceTopLayoutAvailable(
  layout: WorkspaceTopLayout,
  state: WorkspaceState,
  usageSource?: ActivityUsageSource,
): boolean {
  if (layout === "activity-network") return state.activities.length > 0 && state.relationships.length > 0;
  // Help Ch.7 :19680 (p.37 of 48) admits the Activity Usage Spreadsheet to the top layout, and it is
  // the same stored-facts surface as the bottom one: with no readable assignment periods it stays
  // unavailable rather than drawing a spreadsheet of zeros.
  if (layout === "activity-usage-spreadsheet") return usageSourceAvailable(usageSource);
  return true;
}

export function isWorkspaceTraceLogicAvailable(state: WorkspaceState): boolean {
  // Trace Logic is a projection of the persisted relationships; without a
  // selected activity or any relationship it stays unavailable instead of
  // showing a fabricated chain.
  return Boolean(state.selectedActivityId) && state.relationships.length > 0;
}

/**
 * The Activity Usage views only exist when the project actually stores
 * assignment periods; an empty read keeps them disabled instead of drawing a
 * fabricated zero profile.
 */
export function isWorkspaceUsageAvailable(
  layout: WorkspaceBottomLayout,
  source: ActivityUsageSource | undefined,
): boolean {
  if (layout !== "usage-profile" && layout !== "usage-spreadsheet") return true;
  return usageSourceAvailable(source);
}

function usageSourceAvailable(source: ActivityUsageSource | undefined): boolean {
  return source !== undefined && source.status === "loaded" && source.periods.length > 0;
}

export function readWorkspaceTopLayout(state: WorkspaceState, usageSource?: ActivityUsageSource): WorkspaceTopLayout {
  try {
    const raw = window.localStorage.getItem(topLayoutStorageKey(state));
    if (
      raw === "table-only" || raw === "table-gantt" || raw === "activity-network" || raw === "activity-usage-spreadsheet"
    ) {
      if (isWorkspaceTopLayoutAvailable(raw, state, usageSource)) return raw;
    }
  } catch {
    // Preference storage is optional; fall back to the table + Gantt layout.
  }
  return "table-gantt";
}

export function storeWorkspaceTopLayout(state: WorkspaceState, layout: WorkspaceTopLayout): void {
  try {
    window.localStorage.setItem(topLayoutStorageKey(state), layout);
  } catch {
    // Preference storage is optional; the choice still applies to this render.
  }
}

/**
 * Which layout a View ▸ Show on Top command selects. Help Ch.7 :19734 lists three Show on Top rows -
 * Activity Table, Activity Table + Gantt Chart, Activity Network - and :19735-19736 adds the Activity
 * Usage Spreadsheet on the Layout Options bar, which :19680 allows in the top layout; CUBI offers all
 * four on both routes. The command switch in `main.ts` and the Layout Options bar both read this table,
 * so a menu row can never select a layout the renderer does not know. Any other command maps to `null`.
 */
export function topLayoutForCommand(command: string): WorkspaceTopLayout | null {
  if (command === "view.top-table") return "table-only";
  if (command === "view.top-table-gantt") return "table-gantt";
  if (command === "view.top-network") return "activity-network";
  if (command === "view.top-usage-spreadsheet") return "activity-usage-spreadsheet";
  return null;
}

export function readWorkspaceBottomLayout(
  state: WorkspaceState,
  usageSource?: ActivityUsageSource,
): WorkspaceBottomLayout {
  try {
    const raw = window.localStorage.getItem(bottomLayoutStorageKey(state));
    if (raw === "none") return "none";
    if (raw === "trace-logic" && isWorkspaceTraceLogicAvailable(state)) return "trace-logic";
    if ((raw === "usage-profile" || raw === "usage-spreadsheet") && usageSourceAvailable(usageSource)) return raw;
    if (raw === "details") return "details";
  } catch {
    // Preference storage is optional; the details pane is the default.
  }
  return "details";
}

export function storeWorkspaceBottomLayout(state: WorkspaceState, layout: WorkspaceBottomLayout): void {
  try {
    window.localStorage.setItem(bottomLayoutStorageKey(state), layout);
  } catch {
    // Preference storage is optional; the choice still applies to this render.
  }
}

function readStoredSplit(key: string, fallback: number): number {
  try {
    const raw = window.localStorage.getItem(key);
    const parsed = raw === null ? Number.NaN : Number.parseFloat(raw);
    if (!Number.isFinite(parsed)) return fallback;
    return Math.min(100, Math.max(0, parsed));
  } catch {
    return fallback;
  }
}

function storeSplit(key: string, value: number): void {
  try {
    window.localStorage.setItem(key, String(value));
  } catch {
    // Preference storage is optional; the resize still applies for this session.
  }
}

function clearStoredSplit(key: string): void {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Preference storage is optional.
  }
}

function isRtlElement(element: Element | null): boolean {
  const direction = element?.closest?.("[dir]")?.getAttribute("dir");
  return direction === "rtl";
}

function toggleDrawer(container: HTMLElement, selector: string): void {
  const drawer = container.querySelector<HTMLElement>(selector);
  if (!drawer) return;
  const willOpen = drawer.hidden;
  if (willOpen) {
    container.querySelectorAll<HTMLElement>("[data-tools-drawer],[data-wbs-drawer],[data-nav-flyout]").forEach((other) => {
      if (other !== drawer) other.hidden = true;
    });
  }
  drawer.hidden = !willOpen;
}

function closeDrawer(container: HTMLElement, selector: string): void {
  const drawer = typeof container.querySelector === "function" ? container.querySelector<HTMLElement>(selector) : null;
  if (drawer) drawer.hidden = true;
}

function openToolsDrawer(container: HTMLElement): void {
  const drawer = container.querySelector<HTMLElement>("[data-tools-drawer]");
  if (!drawer) return;
  container.querySelectorAll<HTMLElement>("[data-wbs-drawer],[data-nav-flyout]").forEach((other) => { other.hidden = true; });
  drawer.hidden = false;
  drawer.querySelector<HTMLElement>("[data-tools-close]")?.focus({ preventScroll: true });
}

function openWbsDrawer(container: HTMLElement): void {
  const drawer = container.querySelector<HTMLElement>("[data-wbs-drawer]");
  if (!drawer) return;
  container.querySelectorAll<HTMLElement>("[data-tools-drawer],[data-nav-flyout]").forEach((other) => { other.hidden = true; });
  drawer.hidden = false;
}

/** Open the real Layout Options / Timescale dialog from any toolbar or menu. */
function openLayoutOptionsDialog(container: HTMLElement): void {
  const dialog = container.querySelector<HTMLDialogElement>("[data-layout-options-dialog]");
  if (dialog && typeof dialog.showModal === "function") dialog.showModal();
  else dialog?.setAttribute("open", "");
}

function resetTableSplit(container: HTMLElement): void {
  const split = container.querySelector<HTMLElement>("[data-panel-split]");
  if (!split) return;
  if (split.dataset.splitKey) clearStoredSplit(split.dataset.splitKey);
  split.style.setProperty("--cp-split-table", `${DEFAULT_TABLE_SPLIT}%`);
  split.querySelector<HTMLElement>("[data-panel-splitter]")?.setAttribute("aria-valuenow", String(DEFAULT_TABLE_SPLIT));
}

function resetDetailsSplit(container: HTMLElement): void {
  const main = container.querySelector<HTMLElement>(".cp-main");
  const splitter = container.querySelector<HTMLElement>("[data-details-splitter]");
  if (!main) return;
  if (splitter?.dataset.splitKey) clearStoredSplit(splitter.dataset.splitKey);
  main.style.setProperty("--cp-split-primary", `${DEFAULT_DETAILS_SPLIT}%`);
  main.style.setProperty("--cp-split-details", `${DEFAULT_DETAILS_SPLIT}%`);
  splitter?.setAttribute("aria-valuenow", String(DEFAULT_DETAILS_SPLIT));
}

function resetColumnWidths(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  const widths: Record<string, number> = {};
  for (const column of record?.state.columns ?? []) {
    if (record?.state.p6Layout?.columns.some((entry) => entry.field_id === column.id)) {
      widths[column.id] = defaultActivityColumnWidth(column);
    }
  }
  if (record?.options.onP6ColumnWidthsReset && Object.keys(widths).length > 0) {
    record.options.onP6ColumnWidthsReset(widths);
    return;
  }
  for (const [columnId, width] of Object.entries(widths)) {
    applyActivityColumnWidth(container, columnId, width, false);
  }
}

/** Open the activity create form with the clicked WBS element preselected. */
function openActivityCreateForWbs(container: HTMLElement, wbsId: string | null): void {
  openToolsDrawer(container);
  const form = container.querySelector<HTMLFormElement>("[data-activity-create-form]");
  if (!form) return;
  if (wbsId) {
    const select = form.querySelector<HTMLSelectElement>('select[name="wbs_id"]');
    if (select && Array.from(select.options).some((option) => option.value === wbsId)) select.value = wbsId;
  }
  form.querySelector<HTMLInputElement>('input[name="activity_id"]')?.focus({ preventScroll: true });
}

function startTableGanttResize(splitter: HTMLElement, event: PointerEvent): void {
  const split = splitter.closest<HTMLElement>("[data-panel-split]");
  if (!split) return;
  event.preventDefault();
  const rect = split.getBoundingClientRect();
  if (rect.width <= 0) return;
  const rtl = isRtlElement(split);
  const key = split.dataset.splitKey ?? "";
  try { splitter.setPointerCapture?.(event.pointerId); } catch { /* optional pointer capture */ }
  const move = (moveEvent: PointerEvent): void => {
    const offset = rtl ? rect.right - moveEvent.clientX : moveEvent.clientX - rect.left;
    const percent = Math.min(MAX_TABLE_SPLIT, Math.max(MIN_TABLE_SPLIT, (offset / rect.width) * 100));
    split.style.setProperty("--cp-split-table", `${percent.toFixed(2)}%`);
    splitter.setAttribute("aria-valuenow", percent.toFixed(0));
  };
  const stop = (): void => {
    splitter.removeEventListener("pointermove", move);
    splitter.removeEventListener("pointerup", stop);
    splitter.removeEventListener("pointercancel", stop);
    const current = Number.parseFloat(split.style.getPropertyValue("--cp-split-table"));
    if (key && Number.isFinite(current)) storeSplit(key, current);
  };
  splitter.addEventListener("pointermove", move);
  splitter.addEventListener("pointerup", stop);
  splitter.addEventListener("pointercancel", stop);
}

function startDetailsResize(splitter: HTMLElement, event: PointerEvent): void {
  const main = splitter.closest<HTMLElement>(".cp-main");
  if (!main) return;
  event.preventDefault();
  const rect = main.getBoundingClientRect();
  if (rect.height <= 0) return;
  const key = splitter.dataset.splitKey ?? "";
  try { splitter.setPointerCapture?.(event.pointerId); } catch { /* optional pointer capture */ }
  const move = (moveEvent: PointerEvent): void => {
    const percent = Math.min(MAX_DETAILS_SPLIT, Math.max(MIN_DETAILS_SPLIT, ((moveEvent.clientY - rect.top) / rect.height) * 100));
    main.style.setProperty("--cp-split-primary", `${percent.toFixed(2)}%`);
    main.style.setProperty("--cp-split-details", `${percent.toFixed(2)}%`);
    splitter.setAttribute("aria-valuenow", percent.toFixed(0));
  };
  const stop = (): void => {
    splitter.removeEventListener("pointermove", move);
    splitter.removeEventListener("pointerup", stop);
    splitter.removeEventListener("pointercancel", stop);
    const current = Number.parseFloat(main.style.getPropertyValue("--cp-split-primary"));
    if (key && Number.isFinite(current)) storeSplit(key, current);
  };
  splitter.addEventListener("pointermove", move);
  splitter.addEventListener("pointerup", stop);
  splitter.addEventListener("pointercancel", stop);
}

function defaultActivityColumnWidth(column: { id: string; label: string; dataType: string }): number {
  // Keep the reset widths aligned with the persisted P6 layout seed so a reset
  // restores the compact professional table rather than an inflated one.
  const canonical: Record<string, number> = {
    "activity.id": 56,
    "activity.name": 172,
    "activity.wbs": 100,
    "activity.planned_duration": 58,
    "activity.remaining_duration": 58,
    "activity.duration_percent_complete": 58,
    "activity.early_start": 64,
    "activity.early_finish": 64,
    "activity.status": 70,
    "activity.total_float": 56,
    "activity.is_critical": 55,
  };
  if (canonical[column.id] !== undefined) return canonical[column.id];
  const key = `${column.id} ${column.label}`.toLowerCase();
  if (/name|title|نام/.test(key)) return 130;
  if (/wbs|ساختار/.test(key)) return 100;
  if (/float|شناور/.test(key)) return 50;
  if (/status|وضعیت/.test(key)) return 70;
  if (/%|percent|progress|پیشرفت|درصد/.test(key)) return 50;
  if (/start|finish|date|شروع|پایان|تاریخ/.test(key)) return 68;
  if (/duration|مدت/.test(key)) return 50;
  if (/id|code|شناسه|کد/.test(key)) return 48;
  return 70;
}

function activityColumnCells(container: HTMLElement, columnId: string): HTMLElement[] {
  const grid = container.querySelector<HTMLElement>("#cp-activity-grid");
  if (!grid) return [];
  return Array.from(grid.querySelectorAll<HTMLElement>("[data-column-id]")).filter((element) => element.dataset.columnId === columnId);
}

function applyActivityColumnWidth(container: HTMLElement, columnId: string, width: number, persist: boolean): number {
  const cells = activityColumnCells(container, columnId);
  const header = cells.find((element) => element.tagName === "TH");
  if (!header) return 0;
  const current = Number.parseFloat(header.style.width) || header.getBoundingClientRect?.().width || UNMEASURED_COLUMN_WIDTH;
  const next = Math.round(Math.min(MAX_COLUMN_WIDTH, Math.max(MIN_COLUMN_WIDTH, width)));
  const table = header.closest("table");
  if (table) {
    const base = Number.parseFloat(table.style.width) || table.getBoundingClientRect?.().width || 0;
    table.style.width = `${Math.max(320, Math.round(base + next - current))}px`;
  }
  for (const cell of cells) cell.style.width = `${next}px`;
  header.querySelector<HTMLElement>("[data-column-resize]")?.setAttribute("aria-valuenow", String(next));
  if (persist) {
    const record = workspaceRenderRecords.get(container);
    if (record?.state.p6Layout?.columns.some((column) => column.field_id === columnId)) {
      record.options.onP6FieldWidthChange?.(columnId, next);
    }
  }
  return next;
}

function startColumnResize(container: HTMLElement, handle: HTMLElement, event: PointerEvent): void {
  const columnId = handle.dataset.columnResize;
  if (!columnId) return;
  event.preventDefault();
  event.stopPropagation();
  const rtl = isRtlElement(container);
  const startX = event.clientX;
  const startWidth = Number.parseFloat(handle.closest<HTMLElement>("th")?.style.width ?? "") || handle.closest<HTMLElement>("th")?.getBoundingClientRect?.().width || UNMEASURED_COLUMN_WIDTH;
  let next = startWidth;
  try { handle.setPointerCapture?.(event.pointerId); } catch { /* optional pointer capture */ }
  const move = (moveEvent: PointerEvent): void => {
    const delta = (moveEvent.clientX - startX) * (rtl ? -1 : 1);
    next = applyActivityColumnWidth(container, columnId, startWidth + delta, false);
  };
  const stop = (): void => {
    handle.removeEventListener("pointermove", move);
    handle.removeEventListener("pointerup", stop);
    handle.removeEventListener("pointercancel", stop);
    if (next) applyActivityColumnWidth(container, columnId, next, true);
  };
  handle.addEventListener("pointermove", move);
  handle.addEventListener("pointerup", stop);
  handle.addEventListener("pointercancel", stop);
}

/** Which of a bar's two authoritative edges sits under the pointer. */
function ganttLinkEdgeAt(bar: HTMLElement, clientX: number): GanttLinkEdge | null {
  const rect = bar.getBoundingClientRect?.();
  if (!rect || rect.width <= 0) return null;
  // A narrow bar (including a milestone) still needs a usable middle zone, so
  // the edge band never exceeds a quarter of the bar on each side.
  const zone = Math.min(6, Math.max(3, rect.width * 0.25));
  if (clientX <= rect.left + zone) return "start";
  if (clientX >= rect.right - zone) return "finish";
  return null;
}

function ganttLinkTypeLabel(locale: string, type: WorkspaceRelationshipType): string {
  const names: Record<WorkspaceRelationshipType, readonly [string, string]> = {
    FS: ["Finish to Start", "پایان به شروع"],
    SS: ["Start to Start", "شروع به شروع"],
    FF: ["Finish to Finish", "پایان به پایان"],
    SF: ["Start to Finish", "شروع به پایان"],
  };
  const [en, fa] = names[type];
  return `${type} — ${uiText(locale, en, fa)}`;
}

type GanttLinkTarget = { activityId: string; edge: GanttLinkEdge; type: WorkspaceRelationshipType; row: HTMLElement };

type GanttLinkDrag = {
  pointerId: number;
  predecessorId: string;
  fromEdge: GanttLinkEdge;
  body: HTMLElement;
  path: SVGPathElement;
  overlay: SVGSVGElement;
  hint: HTMLElement;
  startPercent: number;
  startY: number;
  startClientX: number;
  startClientY: number;
  moved: boolean;
  target: GanttLinkTarget | null;
  move: (event: PointerEvent) => void;
  finish: (event: PointerEvent) => void;
  cancel: () => void;
  onKey: (event: KeyboardEvent) => void;
};

const ganttLinkDrags = new WeakMap<HTMLElement, GanttLinkDrag>();

function ganttLinkPercent(body: HTMLElement, clientX: number): number {
  const rect = body.getBoundingClientRect?.();
  if (!rect || rect.width <= 0) return 0;
  return Math.min(100, Math.max(0, ((clientX - rect.left) / rect.width) * 100));
}

/**
 * Draws a relationship between two persisted bars, as the V26 Help describes:
 * the source edge decides the start, the edge released over decides the end.
 * The gesture only proposes a relationship; persistence stays with the caller.
 */
function beginGanttLinkDrag(container: HTMLElement, event: PointerEvent, barEl: HTMLElement, rowEl: HTMLElement, edge: GanttLinkEdge): void {
  const record = workspaceRenderRecords.get(container);
  const body = rowEl.closest?.(".cp-gantt-body") as HTMLElement | null;
  if (!record || !body) return;
  if (ganttLinkDrags.has(container)) return;
  const barRect = barEl.getBoundingClientRect();
  const startClientX = edge === "start" ? barRect.left : barRect.right;
  const startY = rowEl.offsetTop + rowEl.offsetHeight / 2;
  const namespace = "http://www.w3.org/2000/svg";
  const overlay = document.createElementNS(namespace, "svg");
  overlay.setAttribute("class", "cp-gantt-link-preview-layer");
  overlay.setAttribute("viewBox", `0 0 1000 ${Math.max(1, body.offsetHeight)}`);
  overlay.setAttribute("preserveAspectRatio", "none");
  overlay.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(namespace, "path");
  path.setAttribute("class", "cp-gantt-link-preview");
  path.setAttribute("data-gantt-link-preview", "");
  overlay.append(path);
  const hint = document.createElement("div");
  hint.className = "cp-gantt-link-hint";
  hint.dataset.ganttLinkHint = "";
  hint.setAttribute("role", "status");
  hint.hidden = true;
  body.append(overlay, hint);
  container.dataset.ganttLinkDragging = "true";

  const drag: GanttLinkDrag = {
    pointerId: event.pointerId,
    predecessorId: (rowEl.dataset.ganttActivityId ?? "").trim(),
    fromEdge: edge,
    body,
    path,
    overlay,
    hint,
    startPercent: ganttLinkPercent(body, startClientX),
    startY,
    startClientX,
    startClientY: event.clientY,
    moved: false,
    target: null,
    move: () => undefined,
    finish: () => undefined,
    cancel: () => undefined,
    onKey: () => undefined,
  };  const clearTargetHighlight = (): void => {
    body.querySelectorAll<HTMLElement>("[data-gantt-activity-id].is-link-target").forEach((row) => row.classList.remove("is-link-target"));
  };
  drag.move = (moveEvent: PointerEvent): void => {
    if (moveEvent.pointerId !== drag.pointerId) return;
    const distance = Math.hypot(moveEvent.clientX - drag.startClientX, moveEvent.clientY - drag.startClientY);
    if (distance > 3) drag.moved = true;
    const bodyRect = body.getBoundingClientRect();
    const pointerX = ganttLinkPercent(body, moveEvent.clientX);
    const pointerY = Math.min(body.offsetHeight, Math.max(0, moveEvent.clientY - bodyRect.top));
    // The target is resolved against row geometry for the same reason as the
    // source: shaped bars are clipped and the link layer is transparent to the
    // eye but present in hit testing.
    let target: GanttLinkTarget | null = null;
    let targetEndPercent = pointerX;
    for (const targetRow of body.querySelectorAll<HTMLElement>("[data-gantt-activity-id]")) {
      const rowRect = targetRow.getBoundingClientRect();
      if (moveEvent.clientY < rowRect.top || moveEvent.clientY > rowRect.bottom) continue;
      const activityId = (targetRow.dataset.ganttActivityId ?? "").trim();
      if (!activityId || activityId === drag.predecessorId) continue;
      const targetBar = targetRow.querySelector<HTMLElement>(".cp-gantt-bar[data-gantt-bar-primary='true']");
      if (!targetBar) continue;
      const targetRect = targetBar.getBoundingClientRect();
      const targetEdge = ganttLinkEdgeAt(targetBar, moveEvent.clientX)
        ?? (moveEvent.clientX <= targetRect.left + targetRect.width / 2 ? "start" : "finish");
      const endX = ganttLinkPercent(body, targetEdge === "start" ? targetRect.left : targetRect.right);
      // Releasing over the bar, or within a short reach of either edge, targets
      // that activity; empty track space stays an uncommitted drag.
      const reach = Math.max(12, targetRect.width * 0.25);
      if (moveEvent.clientX < targetRect.left - reach || moveEvent.clientX > targetRect.right + reach) continue;
      target = { activityId, edge: targetEdge, type: relationshipTypeFromEdges(drag.fromEdge, targetEdge), row: targetRow };
      targetEndPercent = endX;
      break;
    }
    drag.target = target;
    clearTargetHighlight();
    if (target) target.row.classList.add("is-link-target");
    // Route like the persisted links: a horizontal run from the source edge to
    // just beside the target edge, then vertically to the target row.
    let endX = targetEndPercent;
    let endY = pointerY;
    if (target) {
      endY = target.row.offsetTop + target.row.offsetHeight / 2;
    }
    const startX = drag.startPercent;
    const laneX = Math.max(0.2, Math.min(99.8, endX + (endX >= startX ? 1.2 : -1.2)));
    drag.path.setAttribute(
      "d",
      `M ${ganttRound(startX * 10)} ${ganttRound(drag.startY)} H ${ganttRound(laneX * 10)} V ${ganttRound(endY)} H ${ganttRound(endX * 10)}`,
    );
    drag.overlay.dataset.ganttLinkPreview = target ? target.type : "";
    if (target) {
      drag.hint.hidden = false;
      drag.hint.dataset.ganttLinkType = target.type;
      drag.hint.textContent = ganttLinkTypeLabel(record.state.locale, target.type);
      drag.hint.style.left = `${Math.round(moveEvent.clientX - bodyRect.left + 12)}px`;
      drag.hint.style.top = `${Math.round(pointerY + 10)}px`;
    } else {
      drag.hint.hidden = true;
      drag.hint.textContent = "";
      drag.hint.removeAttribute("data-gantt-link-type");
    }
  };
  const teardown = (): void => {
    clearTargetHighlight();
    drag.overlay.remove();
    drag.hint.remove();
    delete container.dataset.ganttLinkDragging;
    container.removeEventListener("pointermove", drag.move);
    container.removeEventListener("pointerup", drag.finish);
    container.removeEventListener("pointercancel", drag.cancel);
    document.removeEventListener("keydown", drag.onKey, true);
    try { barEl.releasePointerCapture?.(drag.pointerId); } catch { /* optional pointer capture */ }
    ganttLinkDrags.delete(container);
  };
  drag.onKey = (keyEvent: KeyboardEvent): void => {
    if (keyEvent.key !== "Escape") return;
    keyEvent.preventDefault();
    keyEvent.stopPropagation();
    drag.cancel();
  };
  drag.finish = (finishEvent: PointerEvent): void => {
    if (finishEvent.pointerId !== drag.pointerId) return;
    const committed = drag.moved ? drag.target : null;
    teardown();
    if (!committed) return;
    record.options.onRelationshipCreate?.({
      predecessorId: drag.predecessorId,
      successorId: committed.activityId,
      type: committed.type,
      lagValue: "0",
      lagUnit: "working-day",
    });
  };
  drag.cancel = (): void => teardown();
  ganttLinkDrags.set(container, drag);
  try { barEl.setPointerCapture?.(event.pointerId); } catch { /* optional pointer capture */ }
  container.addEventListener("pointermove", drag.move);
  container.addEventListener("pointerup", drag.finish);
  container.addEventListener("pointercancel", drag.cancel);
  document.addEventListener("keydown", drag.onKey, true);
  drag.path.setAttribute("d", `M ${ganttRound(drag.startPercent * 10)} ${ganttRound(startY)} L ${ganttRound(drag.startPercent * 10)} ${ganttRound(startY)}`);
}

/**
 * Help v26's two timescale gestures, "Move around a Gantt Chart" (user-guide
 * printed p.9 of 37, `pages.txt` 10908-10922):
 *
 *   - a drag on the **major** time unit moves through time — right is backward,
 *     left is forward;
 *   - a drag on the **minor** time unit expands or contracts the visible area —
 *     right is wider, left is narrower.
 *
 * Both are measured from the geometry the board actually rendered, so the
 * gesture keeps its rate whatever the pane width or the active scale is: the
 * axis's own pixel width decides how much time one pointer pixel is worth. The
 * numbers are clamped presentation state (see `setGanttPanDays`/`setGanttZoom`);
 * nothing here writes a schedule value, and the rerender each accepted step
 * triggers is why the listeners sit on the container rather than on the axis.
 */
function beginGanttAxisDrag(container: HTMLElement, event: PointerEvent, kind: "pan" | "stretch"): void {
  const record = workspaceRenderRecords.get(container);
  const track = (event.target as HTMLElement | null)?.closest?.<HTMLElement>(".cp-gantt-axis-track");
  const board = track?.closest<HTMLElement>(".cp-gantt-board");
  if (!record || !track || !board) return;
  event.preventDefault();
  const renderedWidth = track.getBoundingClientRect?.().width ?? 0;
  const totalDays = Number.parseFloat(board.dataset.ganttDays ?? "");
  if (!(renderedWidth > 0) || !(totalDays > 0)) return;
  const daysPerPx = totalDays / renderedWidth;
  const startPan = Number.isFinite(record.state.ganttPanDays) ? record.state.ganttPanDays : 0;
  const startZoom = Number.isFinite(record.state.ganttZoom) ? record.state.ganttZoom : 1;
  const startX = event.clientX;
  const pointerId = event.pointerId;
  let lastPan = startPan;
  let lastZoom = startZoom;
  let moved = false;
  // Each accepted step rerenders the section, so the board element that carried the
  // marker at pointerdown is gone by the second one. The cursor has to say "still
  // holding the timescale" for the whole gesture, and the text under the pointer must
  // not start selecting, so the marker is re-applied to the live board after each send.
  const liveBoard = (): HTMLElement => container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-board") ?? board;
  const setMarker = (value: "pan" | "stretch" | null): void => {
    const current = liveBoard();
    if (value) current.dataset.ganttAxisDrag = value;
    else delete current.dataset.ganttAxisDrag;
    if (current !== board) delete board.dataset.ganttAxisDrag;
  };
  setMarker(kind);
  // Direct manipulation: the content follows the pointer, so a rightward drag
  // reveals the earlier end of the timeline. The chart's own geometry is
  // left-to-right in both locales, so the sign never flips with `dir`.
  const send = (): void => {
    const latest = workspaceRenderRecords.get(container);
    if (!latest) return;
    latest.options.onGanttAxisChange?.(kind === "pan"
      ? { ganttPanDays: lastPan, ganttZoom: latest.state.ganttZoom }
      : { ganttPanDays: latest.state.ganttPanDays, ganttZoom: lastZoom });
  };
  const move = (moveEvent: PointerEvent): void => {
    if (moveEvent.pointerId !== pointerId) return;
    const dx = moveEvent.clientX - startX;
    if (Math.abs(dx) > 2) moved = true;
    const next = kind === "pan"
      ? clampGanttPanDays(startPan - dx * daysPerPx)
      : clampGanttZoom(startZoom * (1 + dx / renderedWidth));
    if (kind === "pan") {
      if (next === lastPan) return;
      lastPan = next;
    } else {
      if (next === lastZoom) return;
      lastZoom = next;
    }
    send();
    setMarker(kind);
  };
  const stop = (stopEvent: PointerEvent): void => {
    if (stopEvent.pointerId !== pointerId) return;
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", stop);
    window.removeEventListener("pointercancel", stop);
    setMarker(null);
    // A click without a drag is Help's other affordance for the same area: it
    // must not leave the view shifted, so an unmoved gesture writes nothing.
    if (!moved) return;
    send();
  };
  // Bound on `window`, not on `container` and not by pointer capture. The gesture is
  // meant to keep following the pointer after it leaves the timescale row, and a release
  // over the top chrome never reaches the container at all: measured in CI on run
  // 51230784685, a wild drag released at the viewport's top edge left the board carrying
  // its drag marker with the listeners still attached, so the chart went on panning under
  // an unpressed pointer. The other drags in this file solve that with
  // `setPointerCapture` on the element they drag, which is not available here because
  // every accepted step rerenders the section and removing the node releases the capture.
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", stop);
  window.addEventListener("pointercancel", stop);
}

/**
 * CB-69 - Help Ch.6's second spotlight gesture, "To increase/decrease the area between the previous data
 * date and the new date by one or more timescale increments, drag the data date line in the Gantt Chart"
 * (engineering pages.txt:15110-15112). The thing that is dragged here is the curtain's own new-data-date
 * edge: CUBISITE's data date is a stored project field owned by the server, not a line the operator
 * parks mid-chart, and Help's consequence for the drag ("P6 Professional turns off automatic scheduling",
 * :15056-15059) has no counterpart in a product that never reschedules on its own. What the drag does
 * change is the highlighted period, which is exactly what the sentence asks for.
 *
 * The measurement is the one `beginGanttAxisDrag` uses - the board's own `data-gantt-days` over the pixel
 * width the chart actually got - so the gesture keeps its rate at any pane width or scale, and the result
 * is rounded to whole increments because a fraction of the displayed timescale unit is not a band the
 * chart can paint. Like the timescale drag, the listeners sit on `window`: every accepted step rerenders
 * the section, so the element that carried the pointerdown is gone by the second move, and a release
 * outside the pane must still end the gesture.
 */
function beginSpotlightSpanDrag(container: HTMLElement, event: PointerEvent): void {
  const record = workspaceRenderRecords.get(container);
  const handle = (event.target as HTMLElement | null)?.closest?.<HTMLElement>("[data-spotlight-resize]");
  const board = handle?.closest<HTMLElement>(".cp-gantt-board");
  const body = board?.querySelector<HTMLElement>(".cp-gantt-body");
  if (!record || !handle || !board || !body) return;
  event.preventDefault();
  const renderedWidth = body.getBoundingClientRect?.().width ?? 0;
  const totalDays = Number.parseFloat(board.dataset.ganttDays ?? "");
  const incrementDays = Number.parseFloat(handle.dataset.spotlightIncrementDays ?? "");
  const startSpan = Number.parseInt(handle.dataset.spotlightSpan ?? "", 10);
  if (!(renderedWidth > 0) || !(totalDays > 0) || !(incrementDays > 0) || !Number.isFinite(startSpan)) return;
  const daysPerPx = totalDays / renderedWidth;
  const pointerId = event.pointerId;
  const startX = event.clientX;
  let lastSpan = startSpan;
  let moved = false;
  const liveBoard = (): HTMLElement => container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-board") ?? board;
  const setMarker = (value: boolean): void => {
    const current = liveBoard();
    if (value) current.dataset.ganttSpotlightDrag = "resize";
    else delete current.dataset.ganttSpotlightDrag;
    if (current !== board) delete board.dataset.ganttSpotlightDrag;
  };
  setMarker(true);
  const send = (): void => {
    const latest = workspaceRenderRecords.get(container);
    if (!latest) return;
    latest.options.onSpotlightSpanChange?.(lastSpan);
  };
  const move = (moveEvent: PointerEvent): void => {
    if (moveEvent.pointerId !== pointerId) return;
    const dx = moveEvent.clientX - startX;
    if (Math.abs(dx) > 2) moved = true;
    // The chart's time axis runs left-to-right in both locales, so rightward always means "the new data
    // date sits later", which is a wider band; the sign must not flip with `dir`.
    const next = Math.max(1, Math.round(startSpan + (dx * daysPerPx) / incrementDays));
    if (next === lastSpan) return;
    lastSpan = next;
    send();
    setMarker(true);
  };
  const stop = (stopEvent: PointerEvent): void => {
    if (stopEvent.pointerId !== pointerId) return;
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", stop);
    window.removeEventListener("pointercancel", stop);
    setMarker(false);
    // A press without a drag is Help's click on the same line: it must not widen the band by rounding
    // whatever sub-pixel jitter the pointer made, so an unmoved gesture writes nothing.
    if (!moved) return;
    send();
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", stop);
  window.addEventListener("pointercancel", stop);
}

/** Applies the presentation-only network zoom to the rendered SVG. */
function applyNetworkZoom(section: HTMLElement, nextZoom: number): void {
  const svg = section.querySelector<SVGSVGElement>(".cp-network-svg");
  if (!svg) return;
  const baseWidth = Number(section.dataset.networkBaseWidth);
  const baseHeight = Number(section.dataset.networkBaseHeight);
  if (!Number.isFinite(baseWidth) || !Number.isFinite(baseHeight) || baseWidth <= 0 || baseHeight <= 0) return;
  const zoom = clampNetworkZoom(nextZoom);
  svg.setAttribute("width", String(Math.round(baseWidth * zoom)));
  svg.setAttribute("height", String(Math.round(baseHeight * zoom)));
  section.dataset.networkZoom = String(zoom);
  const label = section.querySelector<HTMLElement>("[data-network-zoom-label]");
  if (label) label.textContent = `${Math.round(zoom * 100)}%`;
  section.querySelectorAll<HTMLButtonElement>("[data-network-zoom]").forEach((button) => {
    if (button.dataset.networkZoom === "in") button.disabled = zoom >= NETWORK_ZOOM_MAX;
    else if (button.dataset.networkZoom === "out") button.disabled = zoom <= NETWORK_ZOOM_MIN;
  });
  const storageKey = section.dataset.networkStorageKey ?? "";
  if (storageKey) storeNetworkZoom(storageKey, zoom);
}

function fitNetworkZoom(section: HTMLElement): number {
  const scroll = section.querySelector<HTMLElement>(".cp-network-scroll");
  if (!scroll) return 1;
  const baseWidth = Number(section.dataset.networkBaseWidth);
  const baseHeight = Number(section.dataset.networkBaseHeight);
  if (!Number.isFinite(baseWidth) || !Number.isFinite(baseHeight) || baseWidth <= 0 || baseHeight <= 0) return 1;
  const availableWidth = (scroll.clientWidth || 0) - 8;
  const availableHeight = (scroll.clientHeight || 0) - 8;
  if (availableWidth <= 0 || availableHeight <= 0) return 1;
  return clampNetworkZoom(Math.min(availableWidth / baseWidth, availableHeight / baseHeight, 1));
}

/** Layout signature of the last network paint per host, so "Always Zoom to Best Fit After Reorganize" only reacts to a reorganize. */
const lastNetworkSignatures = new WeakMap<HTMLElement, string>();

/** Opens Help's Activity Network Options dialog (View > Activity Network > Activity Network Options, Ch.7 p.22). */
export function openActivityNetworkOptions(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  const initial = record.state;
  const applyCopied = (file: NetworkLayoutFile): void => {
    const latestRecord = workspaceRenderRecords.get(container);
    const latest = latestRecord?.state ?? initial;
    const storage = networkStorage();
    const validIds = new Set(latest.activities.map((activity) => activity.id));
    applyNetworkLayoutFile(storage, latest.context, latest.activeMenu, file, validIds);
    releaseNetworkHold(latestRecord?.options.autoReorg, networkHoldKey(latest));
    rerenderWorkspaceRows(container);
  };
  openNetworkOptionsDialog({
    host: container,
    locale: initial.locale,
    options: readNetworkOptions(networkStorage(), initial.context, initial.activeMenu),
    onApply: (next) => {
      const latest = workspaceRenderRecords.get(container)?.state ?? initial;
      storeNetworkOptions(networkStorage(), latest.context, latest.activeMenu, next);
      rerenderWorkspaceRows(container);
    },
    loadCopySources: record.options.loadNetworkCopySources,
    onCopyFrom: applyCopied,
  });
}

/**
 * Help Ch.7 "Save and Open an Activity Network Layout" (:18965-18971): the saved layout file
 * (ANP) records the current box coordinates, which boxes the operator positioned, and the network
 * options/box template. The rendered SVG is the source of the shown coordinates, so a held or
 * dragged arrangement is saved exactly as painted.
 */
function currentNetworkSnapshot(
  container: HTMLElement,
  state: WorkspaceState,
  options: ActivityNetworkOptions,
  storage: Storage | null,
): { positions: Record<string, ActivityNetworkPosition>; positioned: string[] } {
  const positions: Record<string, ActivityNetworkPosition> = {};
  const positioned: string[] = [];
  const nodes = typeof container.querySelectorAll === "function"
    ? Array.from(container.querySelectorAll<Element>("[data-network-view] [data-gantt-activity-id]"))
    : [];
  for (const node of nodes) {
    const id = node.getAttribute("data-gantt-activity-id") ?? "";
    const x = Number(node.getAttribute("data-network-x"));
    const y = Number(node.getAttribute("data-network-y"));
    if (!id || !Number.isFinite(x) || !Number.isFinite(y)) continue;
    positions[id] = { x, y };
    if (node.getAttribute("data-network-positioned") === "true") positioned.push(id);
  }
  if (Object.keys(positions).length) return { positions, positioned };
  const user = readNetworkPositions(storage, state.context, state.activeMenu);
  const layout = layoutActivityNetwork(buildActivityNetwork(state.activities, state.relationships), options, user);
  return {
    positions: layout.positions,
    positioned: Object.keys(user).filter((id) => id in layout.positions),
  };
}

/**
 * Help Ch.7 "Apply Activity Network settings from another layout" (:18819-18825) and "Copy From"
 * (:28333): saving an Activity Layout stores the current Activity Network settings beside the
 * layout's presentation, so Copy From can apply them from a stored project/user layout.
 */
export function buildActivityNetworkLayoutMetadata(
  container: HTMLElement,
  state: WorkspaceState,
  name: string,
): NetworkLayoutFile {
  const storage = networkStorage();
  const options = readNetworkOptions(storage, state.context, state.activeMenu);
  const snapshot = currentNetworkSnapshot(container, state, options, storage);
  return buildNetworkLayoutFile({
    name,
    options,
    positions: snapshot.positions,
    positioned: snapshot.positioned,
  });
}

function saveNetworkPositions(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  const state = record.state;
  const storage = networkStorage();
  openSaveNetworkPositionsDialog({
    host: container,
    locale: state.locale,
    defaultName: "Activity Network",
    isNameTaken: (name) => networkLayoutNameTaken(storage, state.context, state.activeMenu, name),
    onSave: (name) => {
      const latest = workspaceRenderRecords.get(container)?.state ?? state;
      const latestStorage = networkStorage();
      const options = readNetworkOptions(latestStorage, latest.context, latest.activeMenu);
      const snapshot = currentNetworkSnapshot(container, latest, options, latestStorage);
      const content = serializeNetworkLayoutFile({
        name,
        options,
        positions: snapshot.positions,
        positioned: snapshot.positioned,
      });
      const doc = (container as HTMLElement & { ownerDocument?: Document | null }).ownerDocument
        ?? (typeof document !== "undefined" ? document : null);
      if (doc) downloadNetworkLayoutFile(doc, networkLayoutFileName(name), content);
      rememberNetworkLayoutName(latestStorage, latest.context, latest.activeMenu, name);
    },
  });
}

function openNetworkPositions(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  const state = record.state;
  openOpenNetworkPositionsDialog({
    host: container,
    locale: state.locale,
    onOpen: (file: NetworkLayoutFile) => {
      const latestRecord = workspaceRenderRecords.get(container);
      const latest = latestRecord?.state ?? state;
      const storage = networkStorage();
      const validIds = new Set(latest.activities.map((activity) => activity.id));
      applyNetworkLayoutFile(storage, latest.context, latest.activeMenu, file, validIds);
      releaseNetworkHold(latestRecord?.options.autoReorg, networkHoldKey(latest));
      rerenderWorkspaceRows(container);
    },
  });
}

/**
 * Help Ch.7 "Reorganize the Activity Network layout" (:18883-18895):
 * - Reorganize moves every box the operator has not positioned;
 * - Reorganize All moves every box including the positioned ones.
 * The fresh calculator layout always moves the unpositioned boxes; releasing the
 * Auto-Reorganization hold lets them move while that switch stays off, and the
 * positioned map is cleared only for Reorganize All.
 */
function reorganizeActivityNetwork(container: HTMLElement, includePositioned: boolean): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  const state = record.state;
  const storage = networkStorage();
  if (includePositioned) {
    storeNetworkPositions(storage, state.context, state.activeMenu, {});
  }
  releaseNetworkHold(record.options.autoReorg, networkHoldKey(state));
  rerenderWorkspaceRows(container);
  const section = container.querySelector<HTMLElement>("[data-network-view]");
  const settings = readNetworkOptions(networkStorage(), state.context, state.activeMenu);
  if (section && settings.alwaysZoomToBestFit) applyNetworkZoom(section, fitNetworkZoom(section));
}

const NETWORK_DRAG_THRESHOLD = 4;

/**
 * Dragging a box positions it for this project/window (Help Ch.7 :18892-18895 treats positioned
 * boxes as the ones Reorganize leaves alone). Coordinates are stored in the unscaled viewBox, so
 * the drag delta is divided by the rendered SVG scale. A press that travels less than four pixels
 * stays a click and selects the activity.
 */
function beginNetworkNodeDrag(
  container: HTMLElement,
  node: Element,
  event: PointerEvent,
  onLanded: () => void,
): void {
  const activityId = node.getAttribute("data-gantt-activity-id") ?? "";
  const section = node.closest<HTMLElement>("[data-network-view]");
  if (!activityId || !section) return;
  const svg = section.querySelector<SVGSVGElement>(".cp-network-svg");
  const baseWidth = Number(section.dataset.networkBaseWidth);
  let scale = Number(section.dataset.networkZoom) || 1;
  const rect = typeof svg?.getBoundingClientRect === "function" ? svg.getBoundingClientRect() : null;
  if (rect && rect.width > 0 && Number.isFinite(baseWidth) && baseWidth > 0) scale = rect.width / baseWidth;
  if (!Number.isFinite(scale) || scale <= 0) scale = 1;
  const origin = { x: event.clientX, y: event.clientY };
  const startX = Number(node.getAttribute("data-network-x")) || 0;
  const startY = Number(node.getAttribute("data-network-y")) || 0;
  let moved = false;
  const move = (moveEvent: PointerEvent): void => {
    const dx = moveEvent.clientX - origin.x;
    const dy = moveEvent.clientY - origin.y;
    if (!moved && Math.hypot(dx, dy) < NETWORK_DRAG_THRESHOLD) return;
    moved = true;
    node.setAttribute("transform", `translate(${(dx / scale).toFixed(1)}, ${(dy / scale).toFixed(1)})`);
  };
  const teardown = (): void => {
    container.removeEventListener("pointermove", move);
    container.removeEventListener("pointerup", finish);
    container.removeEventListener("pointercancel", cancel);
  };
  const finish = (upEvent: PointerEvent): void => {
    teardown();
    if (!moved) return;
    const record = workspaceRenderRecords.get(container);
    if (!record) return;
    const dx = upEvent.clientX - origin.x;
    const dy = upEvent.clientY - origin.y;
    const state = record.state;
    const storage = networkStorage();
    const next = { ...readNetworkPositions(storage, state.context, state.activeMenu) };
    next[activityId] = movedNetworkPosition({ x: startX, y: startY }, dx, dy, scale);
    storeNetworkPositions(storage, state.context, state.activeMenu, next);
    onLanded();
    rerenderWorkspaceRows(container);
  };
  const cancel = (): void => {
    teardown();
  };
  try { (node as Element & { setPointerCapture?: (id: number) => void }).setPointerCapture?.(event.pointerId); } catch { /* optional pointer capture */ }
  container.addEventListener("pointermove", move);
  container.addEventListener("pointerup", finish);
  container.addEventListener("pointercancel", cancel);
}

/** The press must travel this far before a tab press becomes a drag, so a click still activates a tab. */
const TAB_GROUP_DRAG_THRESHOLD = 6;

function tabGroupBasisPercent(node: HTMLElement): number {
  return Number.parseFloat(node.style?.flexBasis ?? "") || 0;
}

function tabGroupRectOf(node: HTMLElement): TabGroupRect {
  const box = node.getBoundingClientRect();
  return { x: box.left, y: box.top, width: box.width, height: box.height };
}

/**
 * WS-011 — the bar between two groups (:1766-1768). A bar moves only the pair it divides: the two sides keep
 * their own combined total while every other band or column stays put, which is the same pair-relative
 * contract resizeTabGroupSplit applies in the model. The drag paints the pair live and the released value goes
 * to the host, which stores it and repaints from the arrangement.
 */
function startTabGroupResize(container: HTMLElement, splitter: HTMLElement, event: PointerEvent): void {
  const host = splitter.closest<HTMLElement>(".cp-tabgroup-host");
  const record = workspaceRenderRecords.get(container);
  if (!host || !record) return;
  const gap = Number.parseInt(splitter.dataset.tabgroupGap ?? "", 10);
  if (!Number.isFinite(gap)) return;
  const vertical = splitter.dataset.tabgroupSplit !== "column";
  const bandId = splitter.dataset.tabgroupBand ?? "";
  const siblings = Array.from(splitter.parentElement?.children ?? []) as HTMLElement[];
  const at = siblings.indexOf(splitter);
  const first = at > 0 ? siblings[at - 1] : null;
  const second = at > 0 ? siblings[at + 1] ?? null : null;
  if (!first || !second) return;
  const pair = tabGroupBasisPercent(first) + tabGroupBasisPercent(second);
  const firstRect = first.getBoundingClientRect();
  const secondRect = second.getBoundingClientRect();
  const rtl = isRtlElement(splitter);
  // The pair's box, in the axis the bar divides. In a right-to-left workspace the leading side sits on the
  // right, so the column span is measured from the trailing side's left edge to the leading side's right one.
  const pairRect: TabGroupRect = vertical
    ? {
        x: Math.min(firstRect.left, secondRect.left),
        y: firstRect.top,
        width: Math.max(firstRect.width, secondRect.width),
        height: secondRect.bottom - firstRect.top,
      }
    : {
        x: rtl ? secondRect.left : firstRect.left,
        y: Math.min(firstRect.top, secondRect.top),
        width: rtl ? firstRect.right - secondRect.left : secondRect.right - firstRect.left,
        height: Math.max(firstRect.height, secondRect.height),
      };
  const extent = vertical ? pairRect.height : pairRect.width;
  if (!(pair > 0) || !(extent > 0)) return;
  const read = (event2: PointerEvent): number => Math.min(
    MAX_TAB_GROUP_SPLIT,
    Math.max(MIN_TAB_GROUP_SPLIT, tabGroupSplitPercent({
      orientation: vertical ? "row" : "column",
      rect: pairRect,
      point: { x: event2.clientX, y: event2.clientY },
      rtl,
    })),
  );
  let percent = read(event);
  const paint = (): void => {
    const share = (percent / 100) * pair;
    first.style.flex = `0 1 ${share.toFixed(2)}%`;
    second.style.flex = `0 1 ${(pair - share).toFixed(2)}%`;
    splitter.setAttribute("aria-valuenow", percent.toFixed(0));
  };
  const move = (event2: PointerEvent): void => {
    percent = read(event2);
    paint();
  };
  const stop = (): void => {
    splitter.removeEventListener("pointermove", move);
    splitter.removeEventListener("pointerup", stop);
    splitter.removeEventListener("pointercancel", stop);
    record.options.onTabGroupResize?.(vertical ? { kind: "row", gap } : { kind: "column", bandId, gap }, percent);
  };
  event.preventDefault();
  try {
    splitter.setPointerCapture?.(event.pointerId);
  } catch {
    /* optional pointer capture */
  }
  paint();
  splitter.addEventListener("pointermove", move);
  splitter.addEventListener("pointerup", stop);
  splitter.addEventListener("pointercancel", stop);
}

/**
 * WS-011 — dragging a tab draws the rectangular outline Help describes (:1741-1761): near the bottom edge the
 * outline is a new band, near the outer-most side a new column, and over another group a tab landing under
 * that group's title bar. A press that never travels stays a click and only activates the tab (:1732).
 */
function beginTabGroupDrag(
  container: HTMLElement,
  tab: HTMLElement,
  event: PointerEvent,
  onDropped: () => void,
): void {
  const host = tab.closest<HTMLElement>(".cp-tabgroup-host");
  const record = workspaceRenderRecords.get(container);
  const key = tab.dataset.tabgroupTab as WorkspaceMenuKey | undefined;
  if (!host || !record || !key) return;
  const startX = event.clientX;
  const startY = event.clientY;
  // The tab is a few dozen pixels wide and the outline Help wants appears at the far edge of the area
  // (:1741-1761), so the element must keep receiving the pointer after the cursor leaves it. Without the
  // capture the drag dies the moment it travels, and only a click survives.
  try { tab.setPointerCapture?.(event.pointerId); } catch { /* optional pointer capture */ }
  let moved = false;
  let target: TabGroupDropTarget = { kind: "none" };
  const stamp = (next: TabGroupDropTarget): void => {
    host.removeAttribute("data-tabgroup-drop");
    host.querySelectorAll<HTMLElement>("[data-tabgroup-drop]").forEach((node) => node.removeAttribute("data-tabgroup-drop"));
    if (next.kind === "none") return;
    host.setAttribute("data-tabgroup-drop", next.kind);
    if (next.kind === "merge-into") {
      host.querySelector<HTMLElement>(`[data-tabgroup-pane="${escapeAttribute(next.groupId)}"]`)?.setAttribute("data-tabgroup-drop", "target");
    }
  };
  const resolve = (point: PointerEvent): TabGroupDropTarget => dropTargetForTab({
    point: { x: point.clientX, y: point.clientY },
    area: tabGroupRectOf(host),
    groups: Array.from(host.querySelectorAll<HTMLElement>("[data-tabgroup-pane]")).map((pane) => ({
      bandId: pane.dataset.tabgroupBand ?? "",
      groupId: pane.dataset.tabgroupPane ?? "",
      rect: tabGroupRectOf(pane),
    })),
    rtl: isRtlElement(host),
  });
  const move = (event2: PointerEvent): void => {
    if (
      !moved &&
      Math.abs(event2.clientX - startX) < TAB_GROUP_DRAG_THRESHOLD &&
      Math.abs(event2.clientY - startY) < TAB_GROUP_DRAG_THRESHOLD
    ) return;
    moved = true;
    event2.preventDefault();
    target = resolve(event2);
    stamp(target);
  };
  const finish = (): void => {
    tab.removeEventListener("pointermove", move);
    tab.removeEventListener("pointerup", finish);
    tab.removeEventListener("pointercancel", finish);
    try { tab.releasePointerCapture?.(event.pointerId); } catch { /* optional pointer capture */ }
    stamp({ kind: "none" });
    if (!moved || target.kind === "none") return;
    onDropped();
    if (target.kind === "merge-into") {
      record.options.onTabGroupDrop?.(key, target.kind, target.bandId, target.groupId);
      return;
    }
    record.options.onTabGroupDrop?.(key, target.kind, "", "");
  };
  tab.addEventListener("pointermove", move);
  tab.addEventListener("pointerup", finish);
  tab.addEventListener("pointercancel", finish);
}
/**
 * ADM-004o row 114 — the guide's chrome words. The renderer's first paint and every page move read them
 * from here, so pressing Prev cannot rename the Finish button it never touched.
 */
function activityWizardChrome(locale: string): { step: string; of: string; prev: string; next: string; finish: string; cancel: string } {
  return {
    step: uiText(locale, "Step", "گام"),
    of: uiText(locale, "of", "از"),
    prev: uiText(locale, "Prev", "قبلی"),
    next: uiText(locale, "Next", "بعدی"),
    finish: getWorkspaceLabels(locale).activityCreate,
    cancel: uiText(locale, "Cancel", "لغو"),
  };
}

/** The page title in the language the window is in; the engine keeps both with the step. */
function activityWizardTitle(locale: string, step: CreateWizardStep | undefined): string {
  if (!step) return "";
  return locale === "fa" ? step.title[1] : step.title[0];
}

/** The guide's read of the live form: the values its own field names hold at the moment of the press. */
function activityWizardValues(form: HTMLFormElement): Record<string, string> {
  const values: Record<string, string> = {};
  for (const name of createWizardFieldNames("activity")) {
    const control = form.querySelector<HTMLInputElement | HTMLSelectElement>(`[name="${name}"]`);
    if (control) values[name] = control.value ?? "";
  }
  return values;
}

/**
 * Show the guide's current page on the form already on screen: `hidden` moves between the panels and the
 * two generated blocks are replaced. The controls are never rebuilt - the activity panel holds no draft,
 * so a rebuild would reset every field to the project default and lose what the user typed.
 */
function paintActivityWizard(form: HTMLFormElement, locale: string): void {
  const step = clampWizardStep("activity", form.dataset.wizardCurrent ?? 1);
  form.dataset.wizardCurrent = String(step);
  const steps = createWizardSteps("activity");
  const chrome = activityWizardChrome(locale);
  const title = activityWizardTitle(locale, steps[step - 1]);
  form.querySelectorAll<HTMLElement>("[data-wizard-step]").forEach((panel) => {
    panel.hidden = Number(panel.dataset.wizardStep) !== step;
  });
  const status = form.querySelector<HTMLElement>("[data-wizard-status]");
  if (status) {
    status.outerHTML = `<div data-wizard-status="activity">${createWizardProgressMarkup("activity", step, title, chrome)}</div>`;
  }
  const footer = form.querySelector<HTMLElement>("[data-wizard-footer]");
  if (footer) {
    // Finish stays refused while there is no WBS element to hang the activity on, exactly as the flat
    // form's submit button does; the guide reads it from the control rather than from a render state.
    const blocked = form.querySelector<HTMLSelectElement>('[name="wbs_id"]')?.disabled === true;
    footer.outerHTML = createWizardFooterMarkup("activity", chrome, step, blocked);
  }
}

/** The guide's own line about a refused move. Null clears it, so a later press cannot leave it standing. */
function activityWizardNotice(form: HTMLFormElement, text: string | null): void {
  const note = form.querySelector<HTMLElement>("[data-activity-wizard-note]");
  if (!note) return;
  note.textContent = text ?? "";
  note.hidden = text === null;
}

function bindWorkspaceEvents(container: HTMLElement): void {
  // WS-011: a tab press that travelled far enough to tile is a drop, not a click; the flag lets the
  // release apply the arrangement and swallows the click event the browser still fires afterwards.
  let tabGroupDragLanded = false;
  let networkDragLanded = false;
  if (typeof container.addEventListener !== "function" || workspaceEventDelegation.has(container)) return;
  workspaceEventDelegation.add(container);
  // The activity table and the chart are one vertical surface: scrolling
  // either pane keeps every bar on the row it belongs to.
  container.addEventListener("scroll", (event) => {
    const target = event.target as HTMLElement | null;
    const table = container.querySelector<HTMLElement>("#cp-activity-grid .cp-table-wrap");
    const chart = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
    if (!table || !chart || !target || (target !== table && target !== chart)) return;
    const other = target === table ? chart : table;
    // The table keeps its header and the chart keeps its timescale axis while
    // scrolling. Their heights differ, so a one-to-one scrollTop copy would
    // shift every bar by that difference; compensate for the header delta.
    const axisHeight = chart.querySelector<HTMLElement>(".cp-gantt-axis")?.getBoundingClientRect().height ?? 0;
    const headerHeight = table.querySelector<HTMLElement>("thead")?.getBoundingClientRect().height ?? 0;
    const delta = target === table ? axisHeight - headerHeight : headerHeight - axisHeight;
    const maxScroll = Math.max(0, other.scrollHeight - other.clientHeight);
    const desired = Math.max(0, Math.min(maxScroll, target.scrollTop + delta));
    if (Math.abs(other.scrollTop - desired) > 0.5) other.scrollTop = desired;
  }, true);
  // A contextual Add menu closes on any click that lands outside it and when
  // focus leaves its own subtree, so it can never sit stale over the table.
  if (typeof document !== "undefined") {
    document.addEventListener("click", (event) => {
      if (!container.isConnected) return;
      const node = event.target as Node | null;
      container.querySelectorAll<HTMLDetailsElement>("[data-context-add][open]").forEach((menu) => {
        if (!node || !menu.contains(node)) menu.open = false;
      });
    });
  }
  container.addEventListener("focusout", (event) => {
    const menu = (event.target as HTMLElement | null)?.closest?.<HTMLDetailsElement>("[data-context-add]");
    if (!menu) return;
    const next = event.relatedTarget as Node | null;
    if (!next || !menu.contains(next)) menu.open = false;
  });
  container.addEventListener("toggle", (event) => {
    const menu = event.target as HTMLDetailsElement | null;
    if (!menu?.matches?.("[data-context-add]")) return;
    const summary = menu.querySelector<HTMLElement>("summary");
    summary?.setAttribute("aria-expanded", String(menu.open));
    summary?.toggleAttribute("data-open", menu.open);
  }, true);
  container.addEventListener("pointerdown", (event) => {
    tabGroupDragLanded = false;
    networkDragLanded = false;
    const target = event.target as HTMLElement | null;
    const columnHandle = target?.closest?.<HTMLElement>("[data-column-resize]");
    if (columnHandle) {
      startColumnResize(container, columnHandle, event);
      return;
    }
    const tableSplitter = target?.closest?.<HTMLElement>("[data-panel-splitter]");
    if (tableSplitter) {
      startTableGanttResize(tableSplitter, event);
      return;
    }
    const detailsSplitter = target?.closest?.<HTMLElement>("[data-details-splitter]");
    if (detailsSplitter) {
      startDetailsResize(detailsSplitter, event);
      return;
    }
    // WS-011 — the bars between tab groups resize their pair, and a tab pressed on a group strip can be
    // dragged into a new band, a new column, or another group (:1741-1761).
    const tabGroupSplitter = target?.closest?.<HTMLElement>("[data-tabgroup-split]");
    if (tabGroupSplitter) {
      startTabGroupResize(container, tabGroupSplitter, event);
      return;
    }
    const tabGroupTab = target?.closest?.<HTMLElement>("[data-tabgroup-tab]");
    if (tabGroupTab) {
      if (event.button === 0) beginTabGroupDrag(container, tabGroupTab, event, () => { tabGroupDragLanded = true; });
      return;
    }
    // CB-69 — Help Ch.6 :15110-15112: the spotlighted period is widened by dragging, so the curtain's
    // new-data-date edge takes the pointer before the bar-relationship gesture does.
    if (target?.closest?.("[data-spotlight-resize]")) {
      if (event.button === 0) beginSpotlightSpanDrag(container, event);
      return;
    }
    // Drawing a relationship starts on an authoritative bar edge, and only
    // while relationship lines are shown, as the V26 Help documents. The link
    // layer sits above the rows and shaped bars are clipped, so the pointer is
    // resolved geometrically against the row's primary duration bar. Secondary
    // buttons keep their context-menu behaviour.
    if (event.button !== 0) return;
    // Help's two timescale gestures: the major unit pans through time, the minor
    // unit stretches the visible area. Both are hit-tested on their own rows so
    // a drag that starts on a bar keeps drawing a relationship.
    if (target?.closest?.("[data-gantt-axis-pan]")) {
      beginGanttAxisDrag(container, event, "pan");
      return;
    }
    if (target?.closest?.("[data-gantt-axis-stretch]")) {
      beginGanttAxisDrag(container, event, "stretch");
      return;
    }
    // Help Ch.7 :18892-18895 — a box dragged in the Activity Network is positioned by the
    // operator, so Reorganize later leaves it where it was dropped.
    const networkNode = target?.closest?.<Element>("[data-network-view] [data-gantt-activity-id]");
    if (networkNode) {
      beginNetworkNodeDrag(container, networkNode, event, () => { networkDragLanded = true; });
      return;
    }
    const gantt = target?.closest?.<HTMLElement>("#cp-gantt");
    let primaryBar: HTMLElement | null = null;
    let activityRow: HTMLElement | null = null;
    if (gantt) {
      for (const row of gantt.querySelectorAll<HTMLElement>("[data-gantt-activity-id]")) {
        const rowRect = row.getBoundingClientRect();
        if (event.clientY < rowRect.top || event.clientY > rowRect.bottom) continue;
        const bar = row.querySelector<HTMLElement>(".cp-gantt-bar[data-gantt-bar-primary='true']");
        if (!bar) continue;
        const barRect = bar.getBoundingClientRect();
        if (event.clientY < barRect.top || event.clientY > barRect.bottom) continue;
        primaryBar = bar;
        activityRow = row;
        break;
      }
    }
    if (primaryBar && activityRow) {
      const record = workspaceRenderRecords.get(container);
      if (record?.state.showGanttRelationships) {
        const handle = target?.closest?.<HTMLElement>("[data-gantt-link-edge]")?.dataset.ganttLinkEdge;
        const edge = handle === "start" || handle === "finish" ? handle : ganttLinkEdgeAt(primaryBar, event.clientX);
        if (edge) {
          event.preventDefault();
          beginGanttLinkDrag(container, event, primaryBar, activityRow, edge);
        }
      }
    }
  });
  container.addEventListener("input", (event) => {
    const target = event.target && typeof (event.target as { closest?: unknown }).closest === "function"
      ? event.target as HTMLElement
      : null;
    if (!target) return;
    const milestoneForm = target.closest<HTMLFormElement>("[data-wbs-milestones-form]");
    if (milestoneForm) {
      updateWbsMilestoneRollup(milestoneForm);
      return;
    }
    const filterInput = target.closest<HTMLInputElement>("[data-activity-filter]");
    if (filterInput) {
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      record.options.onActivityFilterChange?.(filterInput.value);
      const next = container.querySelector<HTMLInputElement>("[data-activity-filter]");
      if (next) {
        next.focus({ preventScroll: true });
        next.setSelectionRange(next.value.length, next.value.length);
      }
      return;
    }
    const projectSearch = target.closest<HTMLInputElement>("[data-project-search]");
    if (projectSearch) {
      projectRegisterStateFor(container).query = projectSearch.value;
      refreshProjectRegister(container);
      return;
    }
    const searchInput = target.closest<HTMLInputElement>("[data-reference-search-input]");
    if (!searchInput) return;
    const query = searchInput.value.trim().toLocaleLowerCase();
    const entries = Array.from(container.querySelectorAll<HTMLElement>("[data-reference-search]"));
    let visible = 0;
    for (const entry of entries) {
      const match = !query || (entry.dataset.referenceSearch ?? "").includes(query);
      entry.hidden = !match;
      if (match) visible++;
    }
    container.querySelectorAll<HTMLElement>("[data-reference-group]").forEach((group) => {
      group.hidden = !Array.from(group.querySelectorAll<HTMLElement>("[data-reference-search]")).some((entry) => !entry.hidden);
    });
    const empty = container.querySelector<HTMLElement>("[data-reference-no-matches]");
    if (empty) empty.hidden = visible > 0;
  });
  container.addEventListener("submit", (event) => {
    const form = event.target && typeof (event.target as { matches?: unknown }).matches === "function" ? event.target as HTMLFormElement : null;
    if (!form) return;
    const record = workspaceRenderRecords.get(container);
    if (!record) return;
    const readText = (name: string): string => form.querySelector<HTMLInputElement>(`[name="${name}"]`)?.value.trim() ?? "";
    const sequenceRaw = form.querySelector<HTMLInputElement>('[name="sequence_number"]')?.value ?? "0";
    const sequenceNumber = Number.parseInt(sequenceRaw, 10);
    // A rejected submit must say why; silently doing nothing looks like a lost
    // click. The server stays the authority for cross-activity rules.
    const relationshipInputNotice = (text: string): void => {
      const panel = container.querySelector<HTMLElement>("#cp-logic");
      if (!panel) return;
      let notice = panel.querySelector<HTMLElement>("[data-relationship-error]");
      if (!notice) {
        notice = document.createElement("p");
        notice.dataset.relationshipError = "true";
        notice.setAttribute("role", "alert");
        panel.prepend(notice);
      }
      notice.textContent = text;
    };
    if (form.matches("[data-wbs-status-form]")) {
      event.preventDefault();
      const wbsId = form.dataset.wbsStatusForm ?? "";
      const node = record.state.wbsNodes.find((item) => item.id === wbsId);
      if (!node) return;
      const status = form.querySelector<HTMLSelectElement>('[name="status"]')?.value;
      const technique = form.querySelector<HTMLSelectElement>('[name="percent_complete_technique"]')?.value;
      void record.options.onWbsUpdate?.(wbsId, {
        code: node.localCode,
        name: node.name,
        sequenceNumber: node.sequenceNumber,
        ...(status === "planned" || status === "active" || status === "inactive" || status === "what_if" ? { status } : {}),
        ...(technique === "activities" || technique === "milestones" ? { percentCompleteTechnique: technique } : {}),
      });
      return;
    }
    if (form.matches("[data-wbs-milestones-form]")) {
      event.preventDefault();
      const wbsId = form.dataset.wbsMilestonesForm ?? "";
      const expectedRevision = Number(form.dataset.wbsRevision ?? "");
      const rows = [...form.querySelectorAll<HTMLElement>("[data-wbs-milestone-row]")];
      const milestones: WorkspaceWbsMilestone[] = rows.map((row, index) => {
        const field = (role: string): HTMLInputElement | null => row.querySelector<HTMLInputElement>(`[data-milestone-field="${role}"]`);
        return {
          id: field("id")?.value.trim() ?? "",
          name: field("name")?.value.trim() ?? "",
          weight: Number(field("weight")?.value ?? ""),
          completed: field("completed")?.checked ?? false,
          sequenceNumber: index,
        };
      });
      const ids = new Set(milestones.map((item) => item.id));
      const invalid =
        !wbsId ||
        !Number.isInteger(expectedRevision) ||
        expectedRevision < 1 ||
        milestones.length === 0 ||
        ids.size !== milestones.length ||
        milestones.some(
          (item) =>
            !item.id ||
            !item.name ||
            !Number.isFinite(item.weight) ||
            item.weight <= 0,
        );
      const panel = form.closest<HTMLElement>(".cp-wbs-milestones");
      if (invalid) {
        if (panel) {
          let notice = panel.querySelector<HTMLElement>("[data-wbs-milestone-error]");
          if (!notice) {
            notice = document.createElement("p");
            notice.dataset.wbsMilestoneError = "true";
            notice.setAttribute("role", "alert");
            notice.className = "cp-activity-detail-note";
            panel.prepend(notice);
          }
          notice.textContent = uiText(
            record.state.locale,
            "Each milestone needs a unique ID and a name, with a weight greater than zero.",
            "هر نقطه عطف به شناسهٔ یکتا، نام و وزنی بزرگ‌تر از صفر نیاز دارد.",
          );
        }
        return;
      }
      void record.options.onWbsMilestonesUpdate?.(wbsId, milestones, expectedRevision);
      return;
    }
    if (form.matches("[data-activity-create-form]")) {
      event.preventDefault();
      const durationValue = Number(form.querySelector<HTMLInputElement>('[name="duration_value"]')?.value ?? "");
      const wbsId = form.querySelector<HTMLSelectElement>('[name="wbs_id"]')?.value ?? "";
      if (!readText("activity_id") || !readText("name") || !Number.isFinite(durationValue) || durationValue < 0 || !wbsId) {
        // A guided create is submitted by Finish, but Enter in a field submits the form on its own, and
        // the guide takes `required` off its hidden pages - so the create path says what is missing and
        // returns to that page instead of looking idle.
        if (form.matches("[data-activity-wizard]")) {
          const incomplete = createWizardIncomplete("activity", activityWizardValues(form));
          if (incomplete.length) {
            const page = createWizardStepOf("activity", incomplete[0]) ?? 1;
            form.dataset.wizardCurrent = String(page);
            paintActivityWizard(form, record.state.locale);
            activityWizardNotice(form, uiText(
              record.state.locale,
              `${incomplete.join(", ")} is required before the activity can be created. The guide opened step ${page}.`,
              `${incomplete.join("، ")} پیش از ایجاد فعالیت اجباری است. راهنما گام ${page} را باز کرد.`,
            ));
          }
        }
        return;
      }
      const selected = (name: string, fallback: string): string => form.querySelector<HTMLSelectElement>(`[name="${name}"]`)?.value ?? fallback;
      void record.options.onActivityCreate?.({
        activityId: readText("activity_id"),
        name: readText("name"),
        durationValue,
        durationUnit: selected("duration_unit", "working-day"),
        wbsId,
        activityType: selected("activity_type", "Task Dependent"),
        status: selected("status", "Not Started"),
        statusCode: selected("status_code", "Planned"),
        percentCompleteType: selected("percent_complete_type", "DURATION"),
        durationType: selected("duration_type", "Fixed Duration & Units"),
        costAccountId: selected("cost_account_id", "") || null,
        levelingPriority: selected("leveling_priority", "Normal"),
      });
    } else if (form.matches("[data-relationship-create-form]")) {
      event.preventDefault();
      const predecessorId = form.querySelector<HTMLSelectElement>('[name="predecessor_id"]')?.value ?? "";
      const successorId = form.querySelector<HTMLSelectElement>('[name="successor_id"]')?.value ?? "";
      const type = form.querySelector<HTMLSelectElement>('[name="relationship_type"]')?.value ?? "FS";
      const lagValue = form.querySelector<HTMLInputElement>('[name="lag_value"]')?.value.trim() ?? "";
      const lagUnit = form.querySelector<HTMLSelectElement>('[name="lag_unit"]')?.value ?? "working-day";
      if (predecessorId && successorId && predecessorId === successorId) {
        relationshipInputNotice(uiText(record.state.locale, "A relationship needs two different activities.", "یک رابطه به دو فعالیت متفاوت نیاز دارد."));
        return;
      }
      if (
        !predecessorId || !successorId || predecessorId === successorId ||
        !["FS", "SS", "FF", "SF"].includes(type) ||
        !/^-?\d+(\.\d+)?$/.test(lagValue) ||
        !["working-day", "working-hour"].includes(lagUnit)
      ) return;
      void record.options.onRelationshipCreate?.({
        predecessorId,
        successorId,
        type: type as WorkspaceRelationshipType,
        lagValue,
        lagUnit,
      });
    } else if (form.matches("[data-relationship-edit-form]")) {
      event.preventDefault();
      const relationshipId = form.dataset.relationshipEditForm ?? "";
      const recordRevision = Number(form.dataset.relationshipRevision ?? "");
      const predecessorId = form.querySelector<HTMLSelectElement>('[name="predecessor_id"]')?.value ?? "";
      const successorId = form.querySelector<HTMLSelectElement>('[name="successor_id"]')?.value ?? "";
      const type = form.querySelector<HTMLSelectElement>('[name="relationship_type"]')?.value ?? "FS";
      const lagValue = form.querySelector<HTMLInputElement>('[name="lag_value"]')?.value.trim() ?? "";
      const lagUnit = form.querySelector<HTMLSelectElement>('[name="lag_unit"]')?.value ?? "working-day";
      if (predecessorId && successorId && predecessorId === successorId) {
        relationshipInputNotice(uiText(record.state.locale, "A relationship needs two different activities.", "یک رابطه به دو فعالیت متفاوت نیاز دارد."));
        return;
      }
      if (
        !relationshipId || !Number.isInteger(recordRevision) || recordRevision < 1 ||
        !predecessorId || !successorId || predecessorId === successorId ||
        !["FS", "SS", "FF", "SF"].includes(type) ||
        !/^-?\d+(\.\d+)?$/.test(lagValue) ||
        !["working-day", "working-hour"].includes(lagUnit)
      ) return;
      void record.options.onRelationshipUpdate?.(relationshipId, recordRevision, {
        predecessorId,
        successorId,
        type: type as WorkspaceRelationshipType,
        lagValue,
        lagUnit,
      });
    } else if (form.matches("[data-relationship-lag-form]")) {
      event.preventDefault();
      const relationshipId = form.dataset.relationshipLagForm ?? "";
      const option = form.querySelector<HTMLSelectElement>('[name="lag_calendar_option"]')?.value ?? "";
      const reference = form.querySelector<HTMLSelectElement>('[name="lag_calendar_ref"]');
      const calendarId = reference?.value ?? "";
      // The version belongs to the selected calendar, so it is read from that
      // option rather than typed: a stored row must name an exact published
      // version or the schedule run refuses it.
      const calendarVersion = calendarId ? reference?.selectedOptions[0]?.dataset.lagCalendarVersion ?? "" : "";
      if (!relationshipId) return;
      if (option === RELATIONSHIP_LAG_FOLLOW_PROJECT) {
        // "Follow the project option" is Help's unselected state, which the
        // register stores as no row at all rather than as a fifth policy.
        void record.options.onRelationshipLagClear?.(relationshipId);
        return;
      }
      void record.options.onRelationshipLagSave?.(relationshipId, { option, calendarId, calendarVersion });
    } else if (!Number.isInteger(sequenceNumber) || sequenceNumber < 0) return;
    else if (form.matches("[data-wbs-create-form]")) {
      event.preventDefault();
      const parentWbsId = form.querySelector<HTMLSelectElement>('[name="parent_wbs_id"]')?.value || null;
      void record.options.onWbsCreate?.({ code: readText("code"), name: readText("name"), sequenceNumber, parentWbsId });
    } else if (form.matches("[data-wbs-edit-form]")) {
      event.preventDefault();
      const wbsId = form.dataset.wbsEditForm;
      const status = form.querySelector<HTMLSelectElement>('[name="status"]')?.value;
      const technique = form.querySelector<HTMLSelectElement>('[name="percent_complete_technique"]')?.value;
      if (wbsId) {
        void record.options.onWbsUpdate?.(wbsId, {
          code: readText("code"),
          name: readText("name"),
          sequenceNumber,
          ...(status === "planned" || status === "active" || status === "inactive" || status === "what_if" ? { status } : {}),
          ...(technique === "activities" || technique === "milestones" ? { percentCompleteTechnique: technique } : {}),
        });
      }
    }
  });
  container.addEventListener("click", (event) => {
    const target = event.target && typeof (event.target as { closest?: unknown }).closest === "function" ? (event.target as HTMLElement).closest<HTMLElement>("[data-project-settings],[data-desktop-command],[data-desktop-window],[data-context-add] summary,[data-register-tab],[data-calendar-editor-tab],[data-wbs-detail-tab],[data-project-detail-tab],[data-activity-details-options-open],[data-activity-details-options-close],[data-activity-details-apply],[data-activity-detail-tab],[data-window-close],[data-tabgroup-tab],[data-shell-command],[data-layout-options-open],[data-layout-options-close],[data-menu],[data-rail-action],[data-tools-open],[data-tools-close],[data-wbs-drawer-close],[data-wbs-view],[data-wbs-id],[data-wbs-cut],[data-wbs-copy],[data-wbs-paste],[data-wbs-move],[data-wbs-delete],[data-wbs-delete-reassign],[data-wbs-milestone-add],[data-wbs-milestone-remove],[data-document-row],[data-document-detail-tab],[data-relationship-delete],[data-relationship-lag-clear],[data-p6-field-add],[data-p6-field-add-all],[data-p6-field-remove],[data-p6-field-visibility],[data-p6-field-width],[data-p6-field-alignment],[data-p6-field-pin],[data-p6-field-freeze],[data-p6-field-move],[data-p6-layout-undo],[data-p6-layout-redo],[data-p6-layout-restore],[data-gantt-scale],[data-network-zoom],[data-network-options-open],[data-network-save-positions],[data-network-open-positions],[data-usage-fields-open],[data-usage-options-open],[data-gantt-relationships-toggle],[data-gantt-activity-id],[data-band-toggle],[data-wbs-toggle],[data-wbs-expand-all],[data-wbs-collapse-all],[data-wbs-collapse-to],[data-collapse-to-apply],[data-collapse-to-cancel],[data-wbs-row],[data-trace-goto],[data-usage-refresh],[data-activity-id],[data-activity-edit],[data-activity-sort-direction],[data-reset-table-split],[data-reset-details-split],[data-reset-column-widths],[data-activity-create-open],[data-wizard-action],[data-columns-open],[data-project-open],[data-project-row],[data-project-select],[data-project-domain-toggle],[data-project-filter-reset],[data-project-columns-open],[data-project-columns-add],[data-project-columns-remove],[data-project-columns-move],[data-project-columns-ok],[data-project-columns-cancel],[data-activity-select-all],[data-activity-export-open],[data-activity-export-cancel],[data-activity-export-scope],[data-activity-export-download]") : null;
    if (!target) return;
    const record = workspaceRenderRecords.get(container);
    if (!record) return;
    const { state, options } = record;
    if (target.dataset.tabgroupTab) {
      // WS-011 :1726-1732 — clicking a tab inside a group makes it that group's active tab, which is the
      // same activation the chrome strip performs. A dragged tab is handled by the drop, not here.
      if (tabGroupDragLanded) return;
      options.onTabGroupSelect?.(target.dataset.tabgroupTab as WorkspaceState["activeMenu"]);
      return;
    }
    if (target.dataset.activitySelectAll !== undefined) {
      // The scope contract lives in the main shell so the menu command and the
      // toolbar button take exactly the same state transition.
      options.onSelectAll?.();
      return;
    }
    if (target.dataset.activityExportOpen !== undefined) {
      openActivityExportDialog(container);
      return;
    }
    if (target.dataset.activityExportCancel !== undefined) {
      target.closest<HTMLDialogElement>("[data-activity-export-dialog]")?.close();
      return;
    }
    if (target.dataset.activityExportScope !== undefined) {
      selectActivityExportScope(container, target.dataset.activityExportScope as ActivityExportScope);
      return;
    }
    if (target.dataset.activityExportDownload !== undefined) {
      downloadActivityExport(container);
      return;
    }
    if (target.dataset.registerTab) {
      const tab = target.dataset.registerTab;
      container.querySelectorAll<HTMLElement>("[data-register-tab]").forEach((button) => {
        const active = button.dataset.registerTab === tab;
        button.setAttribute("aria-selected", String(active));
        button.classList.toggle("is-active", active);
      });
      container.querySelectorAll<HTMLElement>("[data-register-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.registerPanel !== tab;
      });
      return;
    }
    /*
     * Row 114's guide controls. They page this form where it stands - the same in-place move the
     * register tabs make above - and Finish hands the form to its own submit, so onActivityCreate stays
     * the only writer. The refusal note lives with the form, so a denied move reads as a decision rather
     * than a lost click.
     */
    if (target.dataset.wizardAction?.startsWith("activity:")) {
      const form = target.closest<HTMLFormElement>("form[data-activity-create-form]");
      if (!form) return;
      const verb = target.dataset.wizardAction.slice("activity:".length);
      if (verb === "cancel") {
        form.reset?.();
        form.dataset.wizardCurrent = "1";
        paintActivityWizard(form, state.locale);
        activityWizardNotice(form, null);
        return;
      }
      const values = activityWizardValues(form);
      if (verb === "finish") {
        const incomplete = createWizardIncomplete("activity", values);
        if (incomplete.length) {
          const page = createWizardStepOf("activity", incomplete[0]) ?? 1;
          form.dataset.wizardCurrent = String(page);
          paintActivityWizard(form, state.locale);
          activityWizardNotice(form, uiText(
            state.locale,
            `${incomplete.join(", ")} is required before the activity can be created. The guide opened step ${page}.`,
            `${incomplete.join("، ")} پیش از ایجاد فعالیت اجباری است. راهنما گام ${page} را باز کرد.`,
          ));
          return;
        }
        activityWizardNotice(form, null);
        form.requestSubmit?.();
        return;
      }
      if (verb !== "prev" && verb !== "next") return;
      const move = stepCreateWizard("activity", form.dataset.wizardCurrent ?? 1, verb, values);
      form.dataset.wizardCurrent = String(move.step);
      paintActivityWizard(form, state.locale);
      activityWizardNotice(form, move.blocked ? uiText(
        state.locale,
        `${move.missing.join(", ")} must be filled before the next step.`,
        `پیش از گام بعدی باید ${move.missing.join("، ")} پر شود.`,
      ) : null);
      return;
    }
    if (target.dataset.usageRefresh !== undefined) {
      // Re-reads the authoritative stored periods; the renderer shows its own
      // loading state until the read returns.
      options.onActivityUsageRefresh?.();
      return;
    }
    if (target.dataset.calendarEditorTab) {
      const tab = target.dataset.calendarEditorTab;
      container.querySelectorAll<HTMLElement>("[data-calendar-editor-tab]").forEach((button) => {
        const active = button.dataset.calendarEditorTab === tab;
        button.setAttribute("aria-selected", String(active));
        button.classList.toggle("is-active", active);
      });
      container.querySelectorAll<HTMLElement>("[data-calendar-editor-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.calendarEditorPanel !== tab;
      });
      return;
    }
    if (target.dataset.wbsView) {
      const view = target.dataset.wbsView === "chart" ? "chart" : "table";
      wbsViewByContainer.set(container, view);
      container.querySelectorAll<HTMLElement>("[data-wbs-view]").forEach((button) => {
        const active = button.dataset.wbsView === view;
        button.setAttribute("aria-pressed", String(active));
        button.classList.toggle("is-active", active);
      });
      const hierarchy = container.querySelector<HTMLElement>("[data-wbs-hierarchy]");
      if (hierarchy) {
        const labels = getWorkspaceLabels(state.locale);
        hierarchy.innerHTML = view === "chart"
          ? renderWbsChart(state.wbsNodes, state.selectedWbsId, state.locale, labels, options.presentation ?? DEFAULT_PRESENTATION, state.activities)
          : renderWbsTable(state.wbsNodes, state.activities, state.selectedWbsId, state.locale, labels);
      }
      return;
    }
    if (target.dataset.wbsDetailTab) {
      const tab = target.dataset.wbsDetailTab;
      wbsDetailsTabByContainer.set(container, tab);
      container.querySelectorAll<HTMLElement>("[data-wbs-detail-tab]").forEach((button) => {
        const active = button.dataset.wbsDetailTab === tab;
        button.setAttribute("aria-selected", String(active));
        button.classList.toggle("is-active", active);
      });
      container.querySelectorAll<HTMLElement>("[data-wbs-detail-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.wbsDetailPanel !== tab;
      });
      return;
    }
    if (target.dataset.projectDetailTab) {
      const tab = target.dataset.projectDetailTab;
      projectDetailsTabByContainer.set(container, tab);
      container.querySelectorAll<HTMLElement>("[data-project-detail-tab]").forEach((button) => {
        const active = button.dataset.projectDetailTab === tab;
        button.setAttribute("aria-selected", String(active));
        button.classList.toggle("is-active", active);
      });
      container.querySelectorAll<HTMLElement>("[data-project-detail-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.projectDetailPanel !== tab;
      });
      return;
    }
    if (target.dataset.activityDetailsOptionsOpen !== undefined || target.dataset.activityDetailsOptionsClose !== undefined) {
      const dialog = container.querySelector<HTMLDialogElement>("[data-activity-details-options-dialog]");
      if (target.dataset.activityDetailsOptionsOpen !== undefined) {
        const visible = getActivityDetailsVisibleTabs(container);
        dialog?.querySelectorAll<HTMLInputElement>("[data-activity-detail-visible]").forEach((input) => {
          input.checked = visible.has(input.dataset.activityDetailVisible ?? "");
        });
        if (dialog && typeof dialog.showModal === "function") dialog.showModal();
        else dialog?.setAttribute("open", "");
      } else if (dialog && typeof dialog.close === "function") dialog.close();
      else dialog?.removeAttribute("open");
      return;
    }
    if (target.dataset.activityDetailsApply !== undefined) {
      const dialog = container.querySelector<HTMLElement>("[data-activity-details-options-dialog]");
      const selected = new Set(Array.from(dialog?.querySelectorAll<HTMLInputElement>("[data-activity-detail-visible]") ?? [])
        .filter((input) => input.checked)
        .map((input) => input.dataset.activityDetailVisible ?? ""));
      if (!selected.size) return;
      activityDetailsVisibleTabsByContainer.set(container, selected);
      try { window.localStorage.setItem(ACTIVITY_DETAILS_TABS_STORAGE_KEY, JSON.stringify([...selected])); } catch { /* optional local preference storage */ }
      const currentTab = activityDetailsTabByContainer.get(container) ?? "general";
      const nextTab = selected.has(currentTab) ? currentTab : ACTIVITY_DETAIL_TABS.find(([key]) => selected.has(key))?.[0] ?? "general";
      activityDetailsTabByContainer.set(container, nextTab);
      const record = workspaceRenderRecords.get(container);
      const details = container.querySelector<HTMLElement>("#cp-details");
      if (record && details) details.innerHTML = renderActivityDetailsPanel(record.state, getWorkspaceLabels(record.state.locale), nextTab, selected, record.options);
      const optionsDialog = container.querySelector<HTMLDialogElement>("[data-activity-details-options-dialog]");
      if (optionsDialog && typeof optionsDialog.close === "function") optionsDialog.close();
      else optionsDialog?.removeAttribute("open");
      return;
    }
    if (target.dataset.activityDetailTab) {
      const tab = target.dataset.activityDetailTab;
      activityDetailsTabByContainer.set(container, tab);
      container.querySelectorAll<HTMLElement>("[data-activity-detail-tab]").forEach((button) => {
        const active = button.dataset.activityDetailTab === tab;
        button.setAttribute("aria-selected", String(active));
        button.classList.toggle("is-active", active);
      });
      container.querySelectorAll<HTMLElement>("[data-activity-detail-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.activityDetailPanel !== tab;
      });
      return;
    }
    if (target.dataset.windowClose) {
      if (["project", "schedule", "progress", "resources", "cost", "documents", "reports", "control", "settings"].includes(target.dataset.windowClose)) {
        options.onWindowClose?.(target.dataset.windowClose as WorkspaceState["activeMenu"]);
      }
      return;
    }
    if (target.dataset.shellCommand) {
      const command = target.dataset.shellCommand;
      if (command === "Timescale") {
        const dialog = container.querySelector<HTMLDialogElement>("[data-layout-options-dialog]");
        if (dialog && typeof dialog.showModal === "function") dialog.showModal();
        else dialog?.setAttribute("open", "");
      } else if (command === "Columns" || command === "Bars" || command === "Bar Chart Options") {
        openToolsDrawer(container);
      } else if (command === "Filter By") {
        container.querySelector<HTMLInputElement>("[data-activity-filter]")?.focus();
      } else if (command === "Group and Sort By") {
        container.querySelector<HTMLSelectElement>("[data-activity-group]")?.focus();
      }
      return;
    }
    if ("projectSettings" in target.dataset) return void options.onProjectSettings?.();
    if (target.dataset.projectOpen !== undefined) {
      const projectId = target.dataset.projectOpen;
      if (projectId && projectId !== state.context.project_id) options.onProjectOpen?.(projectId);
      return;
    }
    if (target.dataset.projectFilterReset !== undefined) {
      const register = projectRegisterStateFor(container);
      register.query = "";
      register.domain = PROJECT_DOMAIN_FILTER_ALL;
      register.status = PROJECT_STATUS_FILTER_ALL;
      refreshProjectRegister(container);
      container.querySelector<HTMLInputElement>("[data-project-search]")?.focus();
      return;
    }
    // REF-001, Help p.24 of 61: View > Columns > Customize moves a field from Available Options into
    // Selected Options (step 3), the Up and Down buttons change its position (step 4), and OK adopts
    // the result (step 5). The dialog edits `columnsDraft`, so a customization that is abandoned with
    // Cancel never reaches the table, and OK is the only path that persists — the same draft/commit
    // split the activity layout dialog uses.
    if (target.dataset.projectColumnsOpen !== undefined) {
      const register = projectRegisterStateFor(container);
      register.columnsDraft = [...register.columns];
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.projectColumnsAdd !== undefined) {
      const register = projectRegisterStateFor(container);
      const draft = register.columnsDraft ?? register.columns;
      register.columnsDraft = addProjectRegisterColumn(draft, target.dataset.projectColumnsAdd);
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.projectColumnsRemove !== undefined) {
      const register = projectRegisterStateFor(container);
      const draft = register.columnsDraft ?? register.columns;
      register.columnsDraft = removeProjectRegisterColumn(draft, target.dataset.projectColumnsRemove);
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.projectColumnsMove !== undefined) {
      const register = projectRegisterStateFor(container);
      const draft = register.columnsDraft ?? register.columns;
      register.columnsDraft = moveProjectRegisterColumn(
        draft,
        target.dataset.projectColumnsMove,
        Number.parseInt(target.dataset.delta ?? "0", 10),
      );
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.projectColumnsCancel !== undefined) {
      projectRegisterStateFor(container).columnsDraft = null;
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.projectColumnsOk !== undefined) {
      const register = projectRegisterStateFor(container);
      register.columns = normalizeProjectRegisterColumns(register.columnsDraft ?? register.columns);
      register.columnsDraft = null;
      writeStoredProjectRegisterColumns(projectRegisterStorage(), register.columns);
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.projectDomainToggle !== undefined) {
      const register = projectRegisterStateFor(container);
      const key = target.dataset.projectDomainToggle;
      if (register.collapsed.has(key)) register.collapsed.delete(key);
      else register.collapsed.add(key);
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.projectSelect !== undefined || target.dataset.projectRow !== undefined) {
      const projectId = target.dataset.projectSelect ?? target.dataset.projectRow;
      if (!projectId) return;
      projectRegisterStateFor(container).selectedId = projectId;
      refreshProjectRegister(container);
      return;
    }
    if (target.dataset.resetTableSplit !== undefined) { resetTableSplit(container); return; }
    if (target.dataset.resetDetailsSplit !== undefined) { resetDetailsSplit(container); return; }
    if (target.dataset.resetColumnWidths !== undefined) { resetColumnWidths(container); return; }
    if (target.dataset.activityCreateOpen !== undefined) { options.onActivityContextCommand?.("add", state.selectedActivityId ?? ""); return; }
    if (target.dataset.columnsOpen !== undefined) { options.onActivityContextCommand?.("columns", state.selectedActivityId ?? ""); return; }
    if (target.dataset.toolsOpen !== undefined) { openToolsDrawer(container); return; }
    if (target.dataset.toolsClose !== undefined) { closeDrawer(container, "[data-tools-drawer]"); return; }
    if (target.dataset.wbsDrawerClose !== undefined) { closeDrawer(container, "[data-wbs-drawer]"); return; }
    if (typeof target.matches === "function" && target.matches("[data-context-add] > summary")) {
      const menu = target.parentElement as HTMLDetailsElement | null;
      // Focus the first enabled command after the native toggle so keyboard
      // users can continue without pressing Tab through the rail again.
      window.setTimeout(() => {
        if (!menu?.open) return;
        menu.querySelector<HTMLButtonElement>("[role='menuitem']:not([disabled])")?.focus({ preventScroll: true });
      }, 0);
      return;
    }
    // Tool rails render into this container, outside the desktop host, so the
    // shell's own click router never sees their window targets. Without this
    // branch an enabled rail icon (Navigation family, Baselines, Records) was a
    // decorative control. It activates the window through the same handler the
    // workspace menu and the menu bar use — no second navigation path.
    if (target.dataset.desktopWindow) {
      const menu = target.closest<HTMLDetailsElement>("[data-context-add]");
      if (menu) {
        menu.open = false;
        menu.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true });
      }
      options.onDesktopWindow?.(target.dataset.desktopWindow as WorkspaceState["activeMenu"]);
      return;
    }
    if (target.dataset.desktopCommand) {
      const menu = target.closest<HTMLDetailsElement>("[data-context-add]");
      if (menu) {
        menu.open = false;
        menu.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true });
      }
      options.onDesktopCommand?.(target.dataset.desktopCommand as DesktopCommand);
      return;
    }
    if (target.dataset.railAction) {
      const action = target.dataset.railAction;
      if (action === "navigation") {
        toggleDrawer(container, "[data-nav-flyout]");
        const flyout = container.querySelector<HTMLElement>("[data-nav-flyout]");
        container.querySelectorAll<HTMLElement>("[data-nav-flyout-toggle]").forEach((button) => button.setAttribute("aria-expanded", String(Boolean(flyout && !flyout.hidden))));
        return;
      }
      if (action === "wbs") { openWbsDrawer(container); return; }
      if (action === "tools") { toggleDrawer(container, "[data-tools-drawer]"); return; }
      options.onRailAction?.(action);
      return;
    }
    if (target.dataset.menu) {
      closeDrawer(container, "[data-nav-flyout]");
      return void options.onMenuSelect?.(target.dataset.menu as WorkspaceState["activeMenu"]);
    }
    if (target.dataset.activityEdit) return void options.onActivityEdit?.(target.dataset.activityEdit);
    if (target.dataset.activitySortDirection !== undefined) return void options.onActivitySortDirectionToggle?.();
    if ((target.dataset.wbsMove === "up" || target.dataset.wbsMove === "down") && target.dataset.wbsId) {
      // Both the row arrows and the window toolbar arrows name the element they
      // move, so the command never depends on a selection the click missed.
      void options.onWbsMove?.(target.dataset.wbsId, target.dataset.wbsMove);
      return;
    }
    if (target.dataset.wbsId) return void options.onWbsSelect?.(target.dataset.wbsId);
    if ("wbsDelete" in target.dataset) { const selectedId = state.selectedWbsId ?? ""; if (selectedId && window.confirm(getWorkspaceLabels(state.locale).wbsDeleteConfirm)) void options.onWbsDelete?.(selectedId); return; }
    if ("wbsDeleteReassign" in target.dataset) { const selectedId = state.selectedWbsId ?? ""; if (selectedId) void options.onWbsReassignDelete?.(selectedId); return; }
    if ("wbsCut" in target.dataset || "wbsCopy" in target.dataset) {
      const selected = state.wbsNodes.find((node) => node.id === state.selectedWbsId);
      if (!selected) return;
      const entry: WorkspaceWbsClipboardEntry = {
        mode: "wbsCut" in target.dataset ? "cut" : "copy",
        wbsId: selected.id,
        code: selected.localCode,
        name: selected.name,
      };
      wbsClipboardByContainer.set(container, entry);
      const clipboard = container.querySelector<HTMLElement>("[data-wbs-clipboard]");
      if (clipboard) clipboard.textContent = wbsClipboardText(state.locale, entry);
      const paste = container.querySelector<HTMLButtonElement>("[data-wbs-paste]");
      if (paste) paste.disabled = false;
      const clipboardError = container.querySelector<HTMLElement>("[data-wbs-clipboard-error]");
      if (clipboardError) { clipboardError.hidden = true; clipboardError.textContent = ""; }
      return;
    }
    if ("wbsPaste" in target.dataset) {
      const clip = wbsClipboardLabels(state.locale);
      const entry = wbsClipboardByContainer.get(container);
      const targetNode = state.wbsNodes.find((node) => node.id === state.selectedWbsId);
      const clipboardError = container.querySelector<HTMLElement>("[data-wbs-clipboard-error]");
      const showClipboardError = (message: string): void => {
        if (!clipboardError) return;
        clipboardError.hidden = false;
        clipboardError.textContent = message;
      };
      if (!entry) { showClipboardError(clip.selectTarget); return; }
      if (!targetNode) { showClipboardError(clip.selectTarget); return; }
      if (entry.mode === "cut") {
        const source = state.wbsNodes.find((node) => node.id === entry.wbsId);
        if (!source) {
          wbsClipboardByContainer.delete(container);
          const clipboard = container.querySelector<HTMLElement>("[data-wbs-clipboard]");
          if (clipboard) clipboard.textContent = wbsClipboardText(state.locale, null);
          const paste = container.querySelector<HTMLButtonElement>("[data-wbs-paste]");
          if (paste) paste.disabled = true;
          showClipboardError(clip.selectTarget);
          return;
        }
        if (source.id === targetNode.id) { showClipboardError(clip.cannotPasteIntoSelf); return; }
        // A cut paste moves the existing record, so its activity assignments
        // stay attached to the same WBS identity (V26 cut-and-paste topic).
        wbsClipboardByContainer.delete(container);
        const clipboard = container.querySelector<HTMLElement>("[data-wbs-clipboard]");
        if (clipboard) clipboard.textContent = wbsClipboardText(state.locale, null);
        const paste = container.querySelector<HTMLButtonElement>("[data-wbs-paste]");
        if (paste) paste.disabled = true;
        void options.onWbsUpdate?.(source.id, {
          code: source.localCode,
          name: source.name,
          sequenceNumber: source.sequenceNumber,
          ...(source.status ? { status: source.status } : {}),
          ...(source.percentCompleteTechnique ? { percentCompleteTechnique: source.percentCompleteTechnique } : {}),
          parentKind: "wbs",
          parentWbsId: targetNode.id,
        });
        return;
      }
      // A copy paste asks the server to duplicate the whole subtree.
      const rootCode = nextWbsCopyCode(state.wbsNodes, targetNode.id, entry.code);
      void options.onWbsCopy?.(entry.wbsId, targetNode.id, rootCode);
      return;
    }
    if ("wbsMilestoneAdd" in target.dataset) {
      const form = target.closest<HTMLFormElement>("[data-wbs-milestones-form]");
      const body = form?.querySelector<HTMLElement>("[data-wbs-milestone-rows]");
      if (form && body) {
        body.insertAdjacentHTML(
          "beforeend",
          wbsMilestoneRowMarkup(
            state.locale,
            { id: "", name: "", weight: "1", completed: false },
            nextWbsMilestoneToken(body),
            body.querySelectorAll("[data-wbs-milestone-row]").length + 1,
          ),
        );
        renumberWbsMilestoneRows(body);
        const added = body.querySelector<HTMLElement>("[data-wbs-milestone-row]:last-child input");
        added?.focus();
        updateWbsMilestoneRollup(form);
      }
      return;
    }
    if ("wbsMilestoneRemove" in target.dataset) {
      const form = target.closest<HTMLFormElement>("[data-wbs-milestones-form]");
      target.closest<HTMLElement>("[data-wbs-milestone-row]")?.remove();
      const body = form?.querySelector<HTMLElement>("[data-wbs-milestone-rows]");
      if (body) renumberWbsMilestoneRows(body);
      if (form) updateWbsMilestoneRollup(form);
      return;
    }
    if (target.dataset.relationshipDelete) {
      const revision = Number.parseInt(target.dataset.relationshipRevision ?? "", 10);
      if (!Number.isInteger(revision) || revision < 1) return;
      // Deleting a dependency silently would remove a scheduling constraint, so
      // the Logic panel asks first like the Gantt arrow menu already does.
      if (typeof window !== "undefined" && typeof window.confirm === "function" && !window.confirm(getWorkspaceLabels(state.locale).relationshipDeleteConfirm)) {
        target.focus?.();
        return;
      }
      void options.onRelationshipDelete?.(target.dataset.relationshipDelete, revision);
      return;
    }
    if (target.dataset.relationshipLagClear) {
      void options.onRelationshipLagClear?.(target.dataset.relationshipLagClear);
      return;
    }
    if ("p6LayoutUndo" in target.dataset) return void options.onP6LayoutUndo?.();
    if ("p6LayoutRedo" in target.dataset) return void options.onP6LayoutRedo?.();
    if ("p6LayoutRestore" in target.dataset) {
      const selected = container.querySelector<HTMLSelectElement>("[data-p6-layout-revision-select]")?.value ?? "";
      const revision = Number.parseInt(selected, 10);
      if (Number.isInteger(revision)) options.onP6LayoutRestore?.(revision);
      return;
    }
    if (target.dataset.p6FieldAddAll !== undefined) {
      // "Add all" means every registry field that is not in the layout yet. It
      // never re-adds a visible column, so one click cannot duplicate fields.
      const registry = state.p6FieldRegistry;
      const layout = state.p6Layout;
      if (!registry || !layout) return;
      const inLayout = new Set(layout.columns.map((column) => column.field_id));
      const fieldIds = registry.fields.filter((field) => !inLayout.has(field.field_id)).map((field) => field.field_id);
      if (fieldIds.length) options.onP6FieldAddMany?.(fieldIds);
      return;
    }
    if (target.dataset.p6FieldAdd) return void options.onP6FieldAdd?.(target.dataset.p6FieldAdd);
    if (target.dataset.p6FieldRemove) return void options.onP6FieldRemove?.(target.dataset.p6FieldRemove);
    if (target.dataset.p6FieldVisibility) return void options.onP6FieldVisibilityChange?.(target.dataset.p6FieldVisibility, target.dataset.p6FieldVisible === "true");
    if (target.dataset.p6FieldWidth) {
      const delta = target.dataset.p6FieldWidthDelta;
      if (delta !== "increase" && delta !== "decrease") return;
      const column = state.p6Layout?.columns.find((item) => item.field_id === target.dataset.p6FieldWidth);
      if (column) options.onP6FieldWidthChange?.(target.dataset.p6FieldWidth, Math.max(40, column.width + (delta === "increase" ? 20 : -20)));
      return;
    }
    if (target.dataset.p6FieldAlignment) {
      const alignment = target.dataset.p6FieldAlignmentValue;
      if (alignment === "start" || alignment === "center" || alignment === "end") options.onP6FieldPresentationChange?.(target.dataset.p6FieldAlignment, { alignment });
      return;
    }
    if (target.dataset.p6FieldPin) return void options.onP6FieldPresentationChange?.(target.dataset.p6FieldPin, { pinned: target.dataset.p6FieldPinned !== "true" });
    if (target.dataset.p6FieldFreeze) return void options.onP6FieldPresentationChange?.(target.dataset.p6FieldFreeze, { frozen: target.dataset.p6FieldFrozen !== "true" });
    if (target.dataset.p6FieldMove) {
      const direction = target.dataset.p6FieldDirection;
      if (direction !== "up" && direction !== "down") return;
      const fieldId = target.dataset.p6FieldMove;
      const visible = state.p6Layout?.columns.filter((column) => column.visible).sort((a, b) => a.order - b.order) ?? [];
      const ordered = state.p6Layout?.columns.slice().sort((a, b) => a.order - b.order).map((column) => column.field_id) ?? [];
      const index = ordered.indexOf(fieldId);
      const visibleIndex = visible.findIndex((column) => column.field_id === fieldId);
      const nextVisibleIndex = direction === "up" ? visibleIndex - 1 : visibleIndex + 1;
      if (visibleIndex < 0 || nextVisibleIndex < 0 || nextVisibleIndex >= visible.length || index < 0) return;
      const adjacentIndex = ordered.indexOf(visible[nextVisibleIndex].field_id);
      if (adjacentIndex < 0) return;
      [ordered[index], ordered[adjacentIndex]] = [ordered[adjacentIndex], ordered[index]];
      options.onP6FieldReorder?.(ordered);
      return;
    }
    if (target.dataset.layoutOptionsOpen !== undefined) {
      openLayoutOptionsDialog(container);
      return;
    }
    if (target.dataset.layoutOptionsClose !== undefined) {
      const dialog = container.querySelector<HTMLDialogElement>("[data-layout-options-dialog]");
      if (dialog && typeof dialog.close === "function") dialog.close();
      else dialog?.removeAttribute("open");
      return;
    }
    if (target.dataset.ganttScale) {
      const mode = target.dataset.ganttScale;
      if (mode === "day" || mode === "week" || mode === "month" || mode === "quarter" || mode === "year") options.onGanttScaleChange?.(mode);
      return;
    }
    if (target.dataset.networkZoom) {
      const section = target.closest<HTMLElement>("[data-network-view]");
      if (!section) return;
      const mode = target.dataset.networkZoom;
      const current = Number(section.dataset.networkZoom) || 1;
      const next = mode === "fit" ? fitNetworkZoom(section) : mode === "in" ? current + 0.1 : mode === "out" ? current - 0.1 : current;
      applyNetworkZoom(section, next);
      return;
    }
    if (target.dataset.networkOptionsOpen !== undefined) {
      openActivityNetworkOptions(container);
      return;
    }
    if (target.dataset.networkSavePositions !== undefined) {
      saveNetworkPositions(container);
      return;
    }
    if (target.dataset.networkOpenPositions !== undefined) {
      openNetworkPositions(container);
      return;
    }
    if (target.dataset.usageFieldsOpen !== undefined) {
      openUsageFieldsDialog(container);
      return;
    }
    if (target.dataset.usageOptionsOpen !== undefined) {
      openUsageOptionsDialog(container);
      return;
    }
    if (target.dataset.ganttRelationshipsToggle !== undefined) {
      options.onGanttRelationshipsChange?.(target.dataset.ganttRelationshipsToggle === "true");
      return;
    }
    if (target.dataset.ganttActivityId) {
      // A drag that positioned a network box ended in a repaint; the click the browser fires
      // afterwards must not also change the selected activity.
      if (networkDragLanded && typeof target.closest === "function" && target.closest("[data-network-view]")) return;
      const activityId = target.dataset.ganttActivityId;
      return void options.onGanttActivitySelect?.(
        activityId,
        activitySelectionRequest(container, event, "[data-gantt-activity-id]", "ganttActivityId"),
      );
    }
    if (target.dataset.wbsToggle) {
      const projectId = state.context.project_id;
      toggleCollapsedWbs(projectId, target.dataset.wbsToggle);
      rerenderWorkspaceRows(container);
      return;
    }
    if (target.dataset.bandToggle) {
      const projectId = state.context.project_id;
      toggleCollapsedWbs(projectId, target.dataset.bandToggle);
      rerenderWorkspaceRows(container);
      return;
    }
    if (target.dataset.wbsExpandAll !== undefined) {
      setCollapsedWbsIds(state.context.project_id, []);
      rerenderWorkspaceRows(container);
      return;
    }
    if (target.dataset.wbsCollapseAll !== undefined) {
      setCollapsedWbsIds(state.context.project_id, collapseAllWbsIds(state.activities, state.wbsNodes));
      rerenderWorkspaceRows(container);
      return;
    }
    if (target.dataset.wbsCollapseTo !== undefined) {
      const dialog = container.querySelector<HTMLDialogElement>("[data-collapse-to-dialog]");
      const select = dialog?.querySelector<HTMLSelectElement>("[data-collapse-to-select]");
      if (select && state.selectedWbsId && state.wbsNodes.some((node) => node.id === state.selectedWbsId)) {
        select.value = state.selectedWbsId;
      }
      if (dialog && typeof dialog.showModal === "function") dialog.showModal();
      else dialog?.setAttribute("open", "");
      return;
    }
    if (target.dataset.collapseToApply !== undefined) {
      const dialog = container.querySelector<HTMLElement>("[data-collapse-to-dialog]");
      const targetWbsId = dialog?.querySelector<HTMLSelectElement>("[data-collapse-to-select]")?.value ?? "";
      if (targetWbsId && state.wbsNodes.some((node) => node.id === targetWbsId)) {
        setCollapsedWbsIds(state.context.project_id, collapseToWbsIds(state.activities, state.wbsNodes, targetWbsId));
        rerenderWorkspaceRows(container);
      }
      const native = dialog as HTMLDialogElement | null;
      if (native && typeof native.close === "function") native.close();
      else native?.removeAttribute("open");
      return;
    }
    if (target.dataset.collapseToCancel !== undefined) {
      const dialog = container.querySelector<HTMLDialogElement>("[data-collapse-to-dialog]");
      if (dialog && typeof dialog.close === "function") dialog.close();
      else dialog?.removeAttribute("open");
      return;
    }
    if (target.dataset.wbsRow) {
      options.onWbsSelect?.(target.dataset.wbsRow);
      return;
    }
    if (target.dataset.traceGoto) {
      options.onActivitySelect?.(target.dataset.traceGoto);
      return;
    }
    if (target.dataset.activityId) {
      options.onActivitySelect?.(
        target.dataset.activityId,
        activitySelectionRequest(container, event, "#cp-activity-grid tbody tr[data-activity-id]", "activityId"),
      );
    }
  });
  container.addEventListener("contextmenu", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;
    // The Activity Usage Profile carries its own Profile Options menu (Help p.350, p.396).
    if (target.closest('[data-usage-view="profile"]')) {
      event.preventDefault();
      openActivityUsageProfileOptions(container, event);
      return;
    }
    // The details pane is a separate surface with its own Customize menu.
    if (target.closest("#cp-details")) return;
    const context = workspaceContextAt(target);
    if (!context) return;
    event.preventDefault();
    if (context.kind === "table-activity" || context.kind === "gantt-activity") {
      const activityId = context.activityId;
      if (activityId) workspaceRenderRecords.get(container)?.options.onActivitySelect?.(activityId);
    }
    const point = event as MouseEvent;
    const fallback = anchorPoint(context.anchor);
    openWorkspaceContextMenu(
      container,
      context,
      Number.isFinite(point.clientX) ? point.clientX : fallback.x,
      Number.isFinite(point.clientY) ? point.clientY : fallback.y,
      context.anchor,
      false,
    );
  });
  container.addEventListener("dblclick", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;
    const networkEdge = target.closest<SVGGraphicsElement>("[data-network-relationship-id]");
    if (networkEdge) {
      const relationshipId = networkEdge.getAttribute("data-network-relationship-id") ?? "";
      if (!relationshipId) return;
      event.preventDefault();
      openRelationshipEditor(container, relationshipId);
      return;
    }
    const wbsRow = target.closest<HTMLElement>("[data-wbs-row]");
    if (!wbsRow?.dataset.wbsRow) return;
    event.preventDefault();
    const record = workspaceRenderRecords.get(container);
    if (!record) return;
    toggleCollapsedWbs(record.state.context.project_id, wbsRow.dataset.wbsRow);
    rerenderWorkspaceRows(container);
  });
  container.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeToolbarSurfaces();
    const keyTarget = event.target as HTMLElement | null;
    const addMenu = keyTarget?.closest?.<HTMLElement>("[data-context-add]") ?? null;
    if (addMenu && typeof addMenu.querySelector === "function") {
      const details = addMenu as HTMLDetailsElement;
      const summary = addMenu.querySelector<HTMLElement>("summary");
      const commands = () => Array.from(addMenu.querySelectorAll<HTMLButtonElement>("[role='menuitem']:not([disabled])"));
      if (event.key === "Escape" && details.open) {
        event.preventDefault();
        event.stopPropagation();
        details.open = false;
        summary?.focus({ preventScroll: true });
        return;
      }
      if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
        const items = commands();
        if (items.length) {
          event.preventDefault();
          const current = items.indexOf(document.activeElement as HTMLButtonElement);
          const last = items.length - 1;
          let next = current;
          if (event.key === "ArrowDown") next = current >= last ? 0 : current + 1;
          else if (event.key === "ArrowUp") next = current <= 0 ? last : current - 1;
          else if (event.key === "Home") next = 0;
          else next = last;
          if (!details.open) details.open = true;
          items[next].focus({ preventScroll: true });
          return;
        }
      }
    }
    if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
      if (!keyTarget || typeof keyTarget.closest !== "function") return;
      if (keyTarget.closest("#cp-details")) return;
      const context = workspaceContextAt(keyTarget);
      if (!context) return;
      event.preventDefault();
      const point = anchorPoint(context.anchor);
      openWorkspaceContextMenu(container, context, point.x, point.y, context.anchor);
      return;
    }
    const gridRow = keyTarget?.closest?.<HTMLElement>("#cp-activity-grid tbody tr[tabindex]") ?? null;
    if (gridRow && ["ArrowDown", "ArrowUp", "Home", "End", "PageDown", "PageUp"].includes(event.key)) {
      const rows = Array.from(container.querySelectorAll<HTMLElement>("#cp-activity-grid tbody tr[tabindex]"));
      const index = rows.indexOf(gridRow);
      if (index >= 0) {
        event.preventDefault();
        const page = 10;
        let next = index;
        if (event.key === "ArrowDown") next = Math.min(rows.length - 1, index + 1);
        else if (event.key === "ArrowUp") next = Math.max(0, index - 1);
        else if (event.key === "Home") next = 0;
        else if (event.key === "End") next = rows.length - 1;
        else if (event.key === "PageDown") next = Math.min(rows.length - 1, index + page);
        else if (event.key === "PageUp") next = Math.max(0, index - page);
        const targetRow = rows[next];
        if (!targetRow) return;
        const record = workspaceRenderRecords.get(container);
        const activityId = targetRow.dataset.activityId;
        // Band rows stay selectable only with Enter; moving onto them keeps the
        // current activity selection so a band never becomes a primary record.
        if (activityId && record?.options.onActivitySelect && !event.ctrlKey && !event.metaKey) {
          const orderedIds = rows.flatMap((row) => (row.dataset.activityId ? [row.dataset.activityId] : []));
          record.options.onActivitySelect(activityId, event.shiftKey ? { range: true, orderedIds } : undefined);
        } else {
          targetRow.focus();
        }
      }
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      const projectRow = keyTarget?.closest?.<HTMLElement>("[data-project-row]") ?? null;
      // A focusable table row selects the project; a nested button keeps its
      // native activation (Open or select), so only handle the row itself.
      if (projectRow && !keyTarget?.closest?.("button")) {
        event.preventDefault();
        projectRegisterStateFor(container).selectedId = projectRow.dataset.projectRow ?? null;
        refreshProjectRegister(container);
        return;
      }
      const activationTarget = keyTarget && typeof keyTarget.closest === "function"
        ? keyTarget.closest<HTMLElement>("[data-network-relationship-id],[data-gantt-activity-id],[data-activity-id],[data-document-row],[data-wbs-row]")
        : null;
      if (!activationTarget) return;
      // The toggle is a real button: let its native click handle Enter/Space
      // rather than toggling twice. Anywhere else on the focused band row
      // expands or collapses the branch.
      if (activationTarget.dataset.wbsRow && !keyTarget?.closest?.("[data-wbs-toggle]")) {
        event.preventDefault();
        const record = workspaceRenderRecords.get(container);
        if (!record) return;
        toggleCollapsedWbs(record.state.context.project_id, activationTarget.dataset.wbsRow);
        rerenderWorkspaceRows(container);
        return;
      }
      if (activationTarget.dataset.wbsRow) return;
      event.preventDefault();
      if (activationTarget.dataset.networkRelationshipId) {
        openRelationshipEditor(container, activationTarget.dataset.networkRelationshipId);
        return;
      }
      if (activationTarget.dataset.documentRow) {
        activationTarget.click();
        return;
      }
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      if (activationTarget.dataset.ganttActivityId) record.options.onGanttActivitySelect?.(activationTarget.dataset.ganttActivityId);
      else if (activationTarget.dataset.activityId) record.options.onActivitySelect?.(activationTarget.dataset.activityId);
      return;
    }
    const columnHandle = keyTarget?.closest?.<HTMLElement>("[data-column-resize]");
    if (columnHandle) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      const columnId = columnHandle.dataset.columnResize;
      if (!columnId) return;
      event.preventDefault();
      const header = columnHandle.closest<HTMLElement>("th");
      const current = Number.parseFloat(header?.style.width ?? "") || UNMEASURED_COLUMN_WIDTH;
      const step = event.shiftKey ? 40 : 10;
      const delta = (event.key === "ArrowRight" ? step : -step) * (isRtlElement(container) ? -1 : 1);
      applyActivityColumnWidth(container, columnId, current + delta, true);
      return;
    }
    const tableSplitter = keyTarget?.closest?.<HTMLElement>("[data-panel-splitter]");
    if (tableSplitter) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      const split = tableSplitter.closest<HTMLElement>("[data-panel-split]");
      if (!split) return;
      event.preventDefault();
      const current = Number.parseFloat(split.style.getPropertyValue("--cp-split-table")) || DEFAULT_TABLE_SPLIT;
      const logical = (event.key === "ArrowRight" ? 2 : -2) * (isRtlElement(split) ? -1 : 1);
      const next = Math.min(MAX_TABLE_SPLIT, Math.max(MIN_TABLE_SPLIT, current + logical));
      split.style.setProperty("--cp-split-table", `${next}%`);
      tableSplitter.setAttribute("aria-valuenow", next.toFixed(0));
      if (split.dataset.splitKey) storeSplit(split.dataset.splitKey, next);
      return;
    }
    // CB-69 — the spotlight band's edge is a slider, so the same whole-increment step the drag commits is
    // available from the keyboard. Help prints no shortcut key for Progress Spotlight (its View-menu row is
    // "None", engineering pages.txt:5751-5752; the only key this unit claims is the Alt-V, P menu
    // accelerator at :2104), so these arrows are the control's own accessibility rather than a Help binding.
    // The chart's time axis does not flip with the locale, so rightward means later here in both directions.
    const spotlightEdge = keyTarget?.closest?.<HTMLElement>("[data-spotlight-resize]");
    if (spotlightEdge) {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight" && event.key !== "Home") return;
      const edgeRecord = workspaceRenderRecords.get(container);
      const edgeSpan = Number.parseInt(spotlightEdge.dataset.spotlightSpan ?? "", 10);
      if (!edgeRecord || !Number.isFinite(edgeSpan)) return;
      event.preventDefault();
      const step = event.shiftKey ? 5 : 1;
      const next = event.key === "Home"
        ? 1
        : Math.max(1, edgeSpan + (event.key === "ArrowRight" ? step : -step));
      // The rebuilt board is looked up by the band identity the renderer stamps on it, and only when
      // the edge itself held focus: a pointer drag steps the same callback and must not steal focus
      // from wherever the operator was. Mirrors the tab-group bar's own repair above (:2956-2977).
      const edgeBoard = spotlightEdge.closest<HTMLElement>("[data-gantt-spotlight-from]");
      const edgeFrom = edgeBoard?.getAttribute("data-gantt-spotlight-from") ?? "";
      const edgeHadFocus = typeof document !== "undefined" && document.activeElement === spotlightEdge;
      edgeRecord.options.onSpotlightSpanChange?.(next);
      if (edgeHadFocus) {
        const survivor = container.querySelector<HTMLElement>(
          edgeFrom
            ? `[data-gantt-spotlight-from="${edgeFrom}"] [data-spotlight-resize="east"]`
            : `[data-spotlight-resize="east"]`,
        );
        survivor?.focus({ preventScroll: true });
      }
      return;
    }
    const tabGroupBar = keyTarget?.closest?.<HTMLElement>("[data-tabgroup-split]");
    if (tabGroupBar) {
      // WS-011 :1766-1768 — arrows step the pair the focused bar divides, Home restores it, End opens it to
      // the same maximum the pointer drag clamps to. Only the two sides around the bar ever move.
      const stepKeys = ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End"];
      if (!stepKeys.includes(event.key)) return;
      const groupRecord = workspaceRenderRecords.get(container);
      if (!groupRecord) return;
      const gap = Number.parseInt(tabGroupBar.dataset.tabgroupGap ?? "", 10);
      if (!Number.isFinite(gap)) return;
      const barSiblings = Array.from(tabGroupBar.parentElement?.children ?? []) as HTMLElement[];
      const barAt = barSiblings.indexOf(tabGroupBar);
      const firstSide = barAt > 0 ? barSiblings[barAt - 1] : null;
      const secondSide = barAt > 0 ? barSiblings[barAt + 1] ?? null : null;
      if (!firstSide || !secondSide) return;
      const pair = tabGroupBasisPercent(firstSide) + tabGroupBasisPercent(secondSide);
      if (!(pair > 0)) return;
      const verticalBar = tabGroupBar.dataset.tabgroupSplit !== "column";
      const widens = verticalBar
        ? event.key === "ArrowDown"
        : (event.key === "ArrowRight") !== isRtlElement(tabGroupBar);
      const current = (tabGroupBasisPercent(firstSide) / pair) * 100;
      const next = event.key === "Home"
        ? DEFAULT_TAB_GROUP_SPLIT
        : event.key === "End"
          ? MAX_TAB_GROUP_SPLIT
          : stepTabGroupSplit(current, widens ? 2 : -2);
      const share = (next / 100) * pair;
      firstSide.style.flex = `0 1 ${share.toFixed(2)}%`;
      secondSide.style.flex = `0 1 ${(pair - share).toFixed(2)}%`;
      tabGroupBar.setAttribute("aria-valuenow", next.toFixed(0));
      event.preventDefault();
      // The step below re-renders, and a re-render rebuilds every node under the host, so the bar the user is
      // holding is gone by the time the next arrow arrives. Witness run 50522185773 measured exactly that: the
      // first ArrowDown moved the pair 50 -> 66 and stored it, and `document.activeElement` came back BODY.
      // :1766-1768 documents stepping the bar with the keyboard, which is not a thing a user can do once per
      // click, so the bar is found again by the identity the renderer stamps it with (:4589) and refocused
      // without scrolling - the same trade refreshProjectRegister (:4485-4509) makes for a field's focus.
      const splitKind = tabGroupBar.dataset.tabgroupSplit ?? "";
      const bandForFocus = tabGroupBar.dataset.tabgroupBand;
      const barHadFocus = typeof document !== "undefined" && document.activeElement === tabGroupBar;
      groupRecord.options.onTabGroupResize?.(
        verticalBar
          ? { kind: "row", gap }
          : { kind: "column", bandId: tabGroupBar.dataset.tabgroupBand ?? "", gap },
        next,
      );
      if (barHadFocus) {
        const survivor = container.querySelector<HTMLElement>(
          `[data-tabgroup-split="${splitKind}"][data-tabgroup-gap="${gap}"]` +
            (bandForFocus ? `[data-tabgroup-band="${CSS.escape(bandForFocus)}"]` : ""),
        );
        survivor?.focus({ preventScroll: true });
      }
      return;
    }
    const detailsSplitter = keyTarget?.closest?.<HTMLElement>("[data-details-splitter]");
    if (detailsSplitter) {
      if (event.key !== "ArrowUp" && event.key !== "ArrowDown" && event.key !== "Home" && event.key !== "End") return;
      const main = detailsSplitter.closest<HTMLElement>(".cp-main");
      if (!main) return;
      event.preventDefault();
      const current = Number.parseFloat(main.style.getPropertyValue("--cp-split-primary")) || DEFAULT_DETAILS_SPLIT;
      const next = event.key === "Home"
        ? DEFAULT_DETAILS_SPLIT
        : event.key === "End"
          ? MAX_DETAILS_SPLIT
          : Math.min(MAX_DETAILS_SPLIT, Math.max(MIN_DETAILS_SPLIT, current + (event.key === "ArrowDown" ? 2 : -2)));
      main.style.setProperty("--cp-split-primary", `${next}%`);
      main.style.setProperty("--cp-split-details", `${next}%`);
      detailsSplitter.setAttribute("aria-valuenow", next.toFixed(0));
      if (detailsSplitter.dataset.splitKey) storeSplit(detailsSplitter.dataset.splitKey, next);
    }
  });
  container.addEventListener("change", (event) => {
    const element = event.target && typeof (event.target as { closest?: unknown }).closest === "function"
      ? event.target as HTMLElement
      : null;
    if (!element) return;
    if (Object.prototype.hasOwnProperty.call(element.dataset, "projectDomainFilter")) {
      const value = (element as HTMLSelectElement).value;
      projectRegisterStateFor(container).domain = value || PROJECT_DOMAIN_FILTER_ALL;
      refreshProjectRegister(container);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "projectStatusFilter")) {
      const value = (element as HTMLSelectElement).value;
      projectRegisterStateFor(container).status = value || PROJECT_STATUS_FILTER_ALL;
      refreshProjectRegister(container);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "projectSort")) {
      const value = (element as HTMLSelectElement).value;
      if (value !== "name" && value !== "start_date" && value !== "status") return;
      projectRegisterStateFor(container).sort = value;
      refreshProjectRegister(container);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "topLayout")) {
      const value = (element as HTMLSelectElement).value;
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      const layout = value as WorkspaceTopLayout;
      if (!WORKSPACE_TOP_LAYOUTS.includes(layout)) return;
      if (!isWorkspaceTopLayoutAvailable(layout, record.state, record.options.activityUsage)) return;
      storeWorkspaceTopLayout(record.state, layout);
      // Presentation-only switch: the workspace state, revision and schedule
      // result are untouched. A full render swaps the primary view and closes
      // the options dialog while the details pane and selection survive.
      renderMainWorkspace(container, record.state, record.options);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "bottomLayout")) {
      const value = (element as HTMLSelectElement).value;
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      if (value !== "details" && value !== "trace-logic" && value !== "usage-profile" && value !== "usage-spreadsheet" && value !== "none") return;
      if (value === "trace-logic" && !isWorkspaceTraceLogicAvailable(record.state)) return;
      if (!isWorkspaceUsageAvailable(value, record.options.activityUsage)) return;
      storeWorkspaceBottomLayout(record.state, value);
      // Presentation-only switch, same contract as the top layout: the
      // selection, filters and splits survive because only the bottom surface
      // is re-rendered.
      renderBottomSurface(container, record.state, record.options);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "traceDepth")) {
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      const direction = element.dataset.traceDepth;
      if (direction !== "predecessors" && direction !== "successors") return;
      // Bottom Layout Options sets the predecessor and successor levels
      // independently; both persist as one local preference pair.
      const depth = Number.parseInt((element as HTMLSelectElement).value, 10);
      storeTraceLogicDepths({ ...readTraceLogicDepths(), [direction]: depth });
      renderBottomSurface(container, record.state, record.options);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "usageMetric")) {
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      const value = (element as HTMLSelectElement).value;
      if (value !== "units" && value !== "cost") return;
      try {
        storeActivityUsagePrefs(window.localStorage, record.state.context, { ...usagePrefs(record.state), metric: value });
      } catch {
        // Presentation-only preference; the choice still applies to this render.
      }
      renderBottomSurface(container, record.state, record.options);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "usageScope")) {
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      const value = (element as HTMLSelectElement).value;
      if (value !== "all" && value !== "selected") return;
      try {
        storeActivityUsagePrefs(window.localStorage, record.state.context, { ...usagePrefs(record.state), scope: value });
      } catch {
        // Presentation-only preference; the choice still applies to this render.
      }
      renderUsageSurfaces(container, record.state, record.options);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "layoutTimescale")) {
      const mode = (element as HTMLSelectElement).value;
      if (mode === "day" || mode === "week" || mode === "month" || mode === "quarter" || mode === "year") {
        workspaceRenderRecords.get(container)?.options.onGanttScaleChange?.(mode);
      }
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "layoutLinks")) {
      workspaceRenderRecords.get(container)?.options.onGanttRelationshipsChange?.((element as HTMLInputElement).checked);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "layoutBaseline")) {
      workspaceRenderRecords.get(container)?.options.onGanttDisplayToggle?.("baseline", (element as HTMLInputElement).checked);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "layoutProgressLine")) {
      workspaceRenderRecords.get(container)?.options.onGanttDisplayToggle?.("progress-line", (element as HTMLInputElement).checked);
      return;
    }
    if (Object.prototype.hasOwnProperty.call(element.dataset, "layoutDataDateLine")) {
      workspaceRenderRecords.get(container)?.options.onGanttDisplayToggle?.("data-date-line", (element as HTMLInputElement).checked);
      return;
    }
    const isGroupSelect = Object.prototype.hasOwnProperty.call(element.dataset, "activityGroup");
    if (isGroupSelect) {
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      const value = (element as HTMLSelectElement).value;
      const direction = record.state.activityGroupLevels[0]?.direction ?? "asc";
      // The toolbar is the single-level shortcut; the Group and Sort dialog
      // owns multi-level plans and persists them with the layout.
      if (value === "none") record.options.onActivityGroupLevelsChange?.([]);
      else if (value === "wbs") record.options.onActivityGroupLevelsChange?.([{ fieldId: "wbs", direction }]);
      else if (isWorkspaceGroupFieldId(value)) record.options.onActivityGroupLevelsChange?.([{ fieldId: value, direction }]);
      return;
    }
    const isSortSelect = Object.prototype.hasOwnProperty.call(element.dataset, "activitySort");
    if (isSortSelect) {
      const record = workspaceRenderRecords.get(container);
      if (!record) return;
      const value = (element as HTMLSelectElement).value.trim();
      record.options.onActivitySortChange?.(value || null);
      return;
    }
    const target = element.closest<HTMLInputElement>("[data-p6-field-rename]");
    if (!target) return;
    const fieldId = target.dataset.p6FieldRename;
    const label = target.value.trim();
    if (fieldId && label) workspaceRenderRecords.get(container)?.options.onP6FieldPresentationChange?.(fieldId, { label });
  });
}

export type WorkspaceContextKind =
  | "table-activity"
  | "table-header"
  | "table-empty"
  | "table-wbs"
  | "gantt-activity"
  | "gantt-link"
  | "gantt-wbs"
  | "gantt-empty"
  | "gantt-timescale"
  | "network-activity"
  | "network-link"
  | "network-empty"
  | "usage-spreadsheet"
  | "project-row";

export type WorkspaceContextTarget = {
  kind: WorkspaceContextKind;
  anchor: HTMLElement;
  activityId?: string;
  wbsId?: string;
  relationshipId?: string;
  columnId?: string;
  /** The Projects-register row under the pointer (Help v26 p.19-24). */
  projectId?: string;
};

/** The Projects register's scenario commands, dispatched to main.ts's ScenarioClient. */
export type ScenarioContextCommand =
  | "scenario.create-reflection"
  | "scenario.compare-with-source"
  | "scenario.preview-changes";

/**
 * The register's own row command, dispatched to main.ts's lifecycle client.
 *
 * Help v26 keeps this out of the scenario family: p.24 answers what happens to a reflection when
 * "I delete the source project", and Ch.12 gives the command its own profile box ("Delete Projects
 * option", pages.txt:26363) rather than folding it into Create Reflection's authority.
 */
export type ProjectRowContextCommand = "project.delete";

/** Classify the object under the pointer. Each Gantt object owns its menu. */
function workspaceContextAt(target: HTMLElement): WorkspaceContextTarget | null {
  const closest = <T extends Element>(selector: string): T | null => {
    try {
      return target.closest<T>(selector);
    } catch {
      return null;
    }
  };
  const network = closest<HTMLElement>("[data-network-view]");
  if (network) {
    const edge = closest<SVGGraphicsElement>("[data-network-relationship-id]");
    const relationshipId = edge?.getAttribute("data-network-relationship-id") ?? "";
    if (relationshipId) {
      return { kind: "network-link", relationshipId, anchor: edge as unknown as HTMLElement };
    }
    const node = closest<HTMLElement>("[data-network-view] [data-gantt-activity-id]");
    const activityId = node?.dataset.ganttActivityId ?? "";
    if (activityId) return { kind: "network-activity", activityId, anchor: node as HTMLElement };
    // Blank space inside the layout still owns Help Ch.7's Reorganize commands (:18892-18895).
    return { kind: "network-empty", anchor: network };
  }
  const link = closest<SVGPathElement>("[data-gantt-link],[data-gantt-link-hit]");
  const relationshipId = link?.dataset.ganttLink ?? link?.dataset.ganttLinkHit;
  if (relationshipId) {
    // Focus restore needs a focusable owner. A relationship belongs to the
    // successor row, so Escape returns to that row (falling back to the chart)
    // rather than to an SVG path that cannot take focus.
    const successorId = link?.getAttribute("data-link-to") ?? "";
    const rows = successorId && target.ownerDocument
      ? Array.from(target.ownerDocument.querySelectorAll<HTMLElement>("#cp-gantt [data-gantt-activity-id]"))
      : [];
    const successor = rows.find((row) => row.getAttribute("data-gantt-activity-id") === successorId) ?? null;
    const chart = closest<HTMLElement>("#cp-gantt");
    return { kind: "gantt-link", relationshipId, anchor: successor ?? chart ?? (link as unknown as HTMLElement) };
  }
  const header = closest<HTMLElement>("#cp-activity-grid thead th");
  if (header) {
    return { kind: "table-header", columnId: header.dataset.columnId ?? "", anchor: header };
  }
  const activityRow = closest<HTMLElement>("#cp-activity-grid tbody tr[data-activity-id]");
  if (activityRow?.dataset.activityId) {
    return { kind: "table-activity", activityId: activityRow.dataset.activityId, anchor: activityRow };
  }
  const tableWbs = closest<HTMLElement>("#cp-activity-grid tr[data-wbs-row]");
  if (tableWbs?.dataset.wbsRow) {
    return { kind: "table-wbs", wbsId: tableWbs.dataset.wbsRow, anchor: tableWbs };
  }
  const ganttRow = closest<HTMLElement>("#cp-gantt [data-gantt-activity-id]");
  if (ganttRow) {
    const activityId = ganttRow.dataset.ganttActivityId;
    if (activityId) return { kind: "gantt-activity", activityId, anchor: ganttRow };
  }
  if (closest("#cp-gantt")) {
    const summary = closest<HTMLElement>("[data-gantt-summary]");
    const group = closest<HTMLElement>(".cp-gantt-group-row[data-gantt-wbs-id]");
    // The group row carries the focusable identity; the summary bar inside it
    // is decorative, so anchor to the row when the pointer lands on the bar.
    const wbsTarget = group ?? summary;
    if (wbsTarget) {
      const wbsId = wbsTarget.getAttribute("data-gantt-wbs-id")
        ?? wbsTarget.closest<HTMLElement>("[data-gantt-wbs-id]")?.getAttribute("data-gantt-wbs-id")
        ?? "";
      if (wbsId) return { kind: "gantt-wbs", wbsId, anchor: wbsTarget };
    }
  }
  const axis = closest<HTMLElement>("#cp-gantt .cp-gantt-axis");
  if (axis) return { kind: "gantt-timescale", anchor: axis };
  const gantt = closest<HTMLElement>("#cp-gantt");
  if (gantt) return { kind: "gantt-empty", anchor: gantt };
  const grid = closest<HTMLElement>("#cp-activity-grid");
  if (grid) return { kind: "table-empty", anchor: grid };
  // Help Ch.7 opens the spreadsheet's own shortcut menu: "Right-click in the
  // spreadsheet, then choose Spreadsheet Fields" (:19781-19782), and the
  // Spreadsheet Options dialog is named in the same chapter's dialog reference
  // (:36592-36594). The surface is classified after the schedule panes so a
  // Gantt or table row keeps its own menu.
  const usage = closest<HTMLElement>('[data-usage-view="spreadsheet"]');
  if (usage) return { kind: "usage-spreadsheet", anchor: usage };
  // The Projects register rows sit outside the schedule surfaces, so they are
  // classified last. The scenario journey starts here (Help v26 p.19-24):
  // a normal row offers Create Reflection, a what-if row Preview Changes.
  const projectRow = closest<HTMLElement>("tr[data-project-row]");
  if (projectRow?.dataset.projectRow) {
    return { kind: "project-row", projectId: projectRow.dataset.projectRow, anchor: projectRow };
  }
  return null;
}

type ContextItemOptions = {
  shortcut?: string;
  disabled?: boolean;
  reason?: { en: string; fa: string };
  checked?: boolean;
  separator?: boolean;
  /** Rows that open a flyout instead of running a command (Help's Edit ▸ Assign). */
  children?: readonly ContextMenuItem[];
};

function contextItem(
  state: WorkspaceState,
  command: string,
  label: { en: string; fa: string },
  icon: WorkspaceIconName,
  options: ContextItemOptions = {},
): ContextMenuItem {
  return {
    command,
    label: uiText(state.locale, label.en, label.fa),
    icon,
    shortcut: options.shortcut,
    disabled: options.disabled,
    reason: options.reason ? uiText(state.locale, options.reason.en, options.reason.fa) : undefined,
    checked: options.checked,
    separatorBefore: options.separator,
    children: options.children,
  };
}

/**
 * Help Ch.2 "Working with Toolbars and Menus" (printed p.48-49) documents the Assign
 * family - Resources, Roles, Activity Codes, Predecessors, Successors - and states the
 * activity right-click "includes most of the options described in the table". CUBI
 * already runs every one of those through the shell's Edit ▸ Assign submenu, so the
 * context menu mirrors the same five rows onto the same five routes rather than
 * offering only Resources. The ids match the Edit menu rows so one command has one
 * identity in the parity matrix. "Resources by Role" stays out: it has no CUBI service
 * contract, and binding it to an unrelated window is what the shell's comment at
 * workspace-desktop-shell.ts:710 refuses to do.
 */
function assignContextMenuItems(
  state: WorkspaceState,
  hasActivity: boolean,
  separator: boolean,
): ContextMenuItem {
  const selectionReason = hasActivity ? undefined : ACTIVITY_CONTEXT_REASONS.noSelection;
  return {
    command: "edit.assign",
    label: contextMenuText(ACTIVITY_CONTEXT_LABELS.assign, state.locale),
    icon: "assignment",
    separatorBefore: separator,
    children: [
      contextItem(state, "edit.assign.resources", { en: "Resources…", fa: "منابع…" }, "resource", { disabled: !hasActivity, reason: selectionReason }),
      contextItem(state, "edit.assign.roles", { en: "Roles…", fa: "نقش‌ها…" }, "roles"),
      contextItem(state, "edit.assign.activity-codes", { en: "Activity Codes (Dictionaries)…", fa: "کدهای فعالیت (فرهنگ داده‌ها)…" }, "book", { disabled: !hasActivity, reason: selectionReason }),
      contextItem(state, "edit.assign.predecessors", { en: "Predecessors…", fa: "پیش‌نیازها…" }, "left", { disabled: !hasActivity, reason: selectionReason }),
      contextItem(state, "edit.assign.successors", { en: "Successors…", fa: "پس‌نیازها…" }, "right", { disabled: !hasActivity, reason: selectionReason }),
    ],
  };
}

function activityMenuItems(
  state: WorkspaceState,
  options: WorkspaceRendererOptions,
  activityId: string | undefined,
  gantt: boolean,
  lineNumbers: boolean,
): ContextMenuItem[] {
  const hasActivity = Boolean(activityId);
  const hasWbsGroups = state.activityGroupBy === "wbs" && state.wbsNodes.length > 0;
  /* Help v26 puts Cut/Copy/Paste/Delete on the activity row's right-click, and CUBI
     has service-backed handlers for all four (main.ts:2424-2568), so the rows follow
     the Edit menu's gating instead of a permanent "not available": a project write
     role and a target row, plus a non-empty clipboard for Paste. Right-clicking a row
     selects it first, so the row under the pointer is the row the command acts on. */
  const writeReason = options.canWrite === true ? undefined : ACTIVITY_CONTEXT_REASONS.noWrite;
  const rowReason = hasActivity ? undefined : ACTIVITY_CONTEXT_REASONS.noSelection;
  const editReason = writeReason ?? rowReason;
  const editDisabled = Boolean(editReason);
  const pasteReason = writeReason ?? (options.activityClipboard === true ? undefined : ACTIVITY_CONTEXT_REASONS.clipboard);
  const pasteDisabled = Boolean(pasteReason);
  /* Help's Dissolve (pages.txt:2920-2926, chord Alt-E, O at :2077) deletes the row under the
     pointer and rejoins its predecessors to its successors, so it carries the same write gate
     its Delete sibling carries, and then Help's own row rule read off the relationships this
     window loaded: "You cannot dissolve an activity unless it has a predecessor and
     successor" (pages.txt:11287-11288). A row that satisfies both runs the desktop command
     `edit.dissolve`, which is the same runner the Edit menu row and the toolbar icon use. */
  const dissolveReason = editReason ?? dissolveContextRule(activityId, state.relationships);
  const wbsActions: ContextMenuItem[] = [
    contextItem(state, "expand-all", ACTIVITY_CONTEXT_LABELS.expandAll, "expand", { shortcut: "Ctrl+Num +", disabled: !hasWbsGroups, separator: true }),
    contextItem(state, "collapse-all", ACTIVITY_CONTEXT_LABELS.collapseAll, "collapse", { shortcut: "Ctrl+Num -", disabled: !hasWbsGroups }),
    contextItem(state, "collapse-to", ACTIVITY_CONTEXT_LABELS.collapseTo, "collapseTo", { disabled: !hasWbsGroups }),
  ];
  if (gantt) {
    return [
      contextItem(state, "details", ACTIVITY_CONTEXT_LABELS.details, "activity", { disabled: !hasActivity }),
      contextItem(state, "add", ACTIVITY_CONTEXT_LABELS.add, "plus", { shortcut: "Ins", disabled: !state.wbsNodes.length, separator: true }),
      contextItem(state, "link", ACTIVITY_CONTEXT_LABELS.link, "link", { disabled: !hasActivity }),
      // The bar's shortcut menu is the same activity menu Help describes on
      // printed p.49 ("right-click on an activity"), so the Assign family is
      // reachable from the chart as well as the table.
      assignContextMenuItems(state, hasActivity, true),
      contextItem(state, "bars", { en: "Bar Styles…", fa: "سبک میله‌ها…" }, "bars", { separator: true }),
      contextItem(state, "font-row", ACTIVITY_CONTEXT_LABELS.fontRow, "font"),
      contextItem(state, "filters", ACTIVITY_CONTEXT_LABELS.filters, "filter", { separator: true }),
      contextItem(state, "group-sort", ACTIVITY_CONTEXT_LABELS.groupSort, "group"),
      contextItem(state, "relationships", { en: "Show Relationships", fa: "نمایش روابط" }, "link", { checked: state.showGanttRelationships, separator: true }),
      ...wbsActions,
    ];
  }
  return [
    contextItem(state, "details", ACTIVITY_CONTEXT_LABELS.details, "activity", { disabled: !hasActivity }),
    contextItem(state, "edit.cut", ACTIVITY_CONTEXT_LABELS.cut, "cut", { shortcut: "Ctrl+X", disabled: editDisabled, reason: editReason, separator: true }),
    contextItem(state, "edit.copy", ACTIVITY_CONTEXT_LABELS.copy, "copy", { shortcut: "Ctrl+C", disabled: editDisabled, reason: editReason }),
    contextItem(state, "edit.paste", ACTIVITY_CONTEXT_LABELS.paste, "paste", { shortcut: "Ctrl+V", disabled: pasteDisabled, reason: pasteReason }),
    contextItem(state, "edit.fill-down", ACTIVITY_CONTEXT_LABELS.fillDown, "fill", { shortcut: "Ctrl+E", disabled: true, reason: ACTIVITY_CONTEXT_REASONS.fillDown }),
    contextItem(state, "add", ACTIVITY_CONTEXT_LABELS.add, "plus", { shortcut: "Ins", disabled: !state.wbsNodes.length }),
    contextItem(state, "edit.delete", ACTIVITY_CONTEXT_LABELS.delete, "delete", { shortcut: "Del", disabled: editDisabled, reason: editReason }),
    contextItem(state, "edit.dissolve", ACTIVITY_CONTEXT_LABELS.dissolve, "dissolve", { disabled: Boolean(dissolveReason), reason: dissolveReason ?? undefined }),
    contextItem(state, "edit.renumber", ACTIVITY_CONTEXT_LABELS.renumber, "renumber", { disabled: true, reason: ACTIVITY_CONTEXT_REASONS.renumber }),
    contextItem(state, "edit.export-excel", ACTIVITY_CONTEXT_LABELS.exportExcel, "excel"),
    assignContextMenuItems(state, hasActivity, false),
    contextItem(state, "link", ACTIVITY_CONTEXT_LABELS.link, "link", { disabled: !hasActivity }),
    contextItem(state, "columns", ACTIVITY_CONTEXT_LABELS.columns, "columns", { disabled: !hasActivity, separator: true }),
    contextItem(state, "line-numbers", ACTIVITY_CONTEXT_LABELS.lineNumbers, "lineNumbers", { checked: lineNumbers }),
    contextItem(state, "font-row", ACTIVITY_CONTEXT_LABELS.fontRow, "font", { disabled: !hasActivity }),
    contextItem(state, "filters", ACTIVITY_CONTEXT_LABELS.filters, "filter", { separator: true }),
    contextItem(state, "group-sort", ACTIVITY_CONTEXT_LABELS.groupSort, "group"),
    ...wbsActions,
  ];
}

function headerMenuItems(state: WorkspaceState, columnId: string, lineNumbers: boolean): ContextMenuItem[] {
  const sort = state.activitySort;
  const isColumn = Boolean(columnId);
  const ascending = isColumn && sort?.columnId === columnId && (sort?.direction ?? "asc") === "asc";
  const descending = isColumn && sort?.columnId === columnId && sort?.direction === "desc";
  const layoutColumn = state.p6Layout?.columns.some((entry) => entry.field_id === columnId) ?? false;
  const canHide = layoutColumn && state.columns.length > 1;
  return [
    contextItem(state, "columns", ACTIVITY_CONTEXT_LABELS.columns, "columns"),
    contextItem(state, "sort-asc", { en: "Sort Ascending", fa: "ترتیب صعودی" }, "sort", { disabled: !isColumn, checked: ascending, separator: true }),
    contextItem(state, "sort-desc", { en: "Sort Descending", fa: "ترتیب نزولی" }, "sort", { disabled: !isColumn, checked: descending }),
    contextItem(state, "hide-column", { en: "Hide Column", fa: "پنهان کردن ستون" }, "close", {
      disabled: !canHide,
      reason: layoutColumn
        ? { en: "At least one column must stay visible.", fa: "دست‌کم یک ستون باید نمایان بماند." }
        : { en: "This column is not part of the persisted layout.", fa: "این ستون بخشی از چیدمان ذخیره‌شده نیست." },
    }),
    contextItem(state, "line-numbers", ACTIVITY_CONTEXT_LABELS.lineNumbers, "lineNumbers", { checked: lineNumbers, separator: true }),
    contextItem(state, "font-row", ACTIVITY_CONTEXT_LABELS.fontRow, "font"),
    contextItem(state, "reset-column-widths", { en: "Reset Column Widths", fa: "بازنشانی عرض ستون‌ها" }, "columns"),
    contextItem(state, "filters", ACTIVITY_CONTEXT_LABELS.filters, "filter", { separator: true }),
    contextItem(state, "group-sort", ACTIVITY_CONTEXT_LABELS.groupSort, "group"),
  ];
}

function tableEmptyMenuItems(state: WorkspaceState, options: WorkspaceRendererOptions, lineNumbers: boolean): ContextMenuItem[] {
  const hasWbsGroups = state.activityGroupBy === "wbs" && state.wbsNodes.length > 0;
  const writeReason = options.canWrite === true ? undefined : ACTIVITY_CONTEXT_REASONS.noWrite;
  const pasteReason = writeReason ?? (options.activityClipboard === true ? undefined : ACTIVITY_CONTEXT_REASONS.clipboard);
  return [
    contextItem(state, "add", ACTIVITY_CONTEXT_LABELS.add, "plus", { disabled: !state.wbsNodes.length }),
    contextItem(state, "edit.paste", ACTIVITY_CONTEXT_LABELS.paste, "paste", { shortcut: "Ctrl+V", disabled: Boolean(pasteReason), reason: pasteReason }),
    contextItem(state, "columns", ACTIVITY_CONTEXT_LABELS.columns, "columns", { separator: true }),
    contextItem(state, "line-numbers", ACTIVITY_CONTEXT_LABELS.lineNumbers, "lineNumbers", { checked: lineNumbers }),
    contextItem(state, "font-row", ACTIVITY_CONTEXT_LABELS.fontRow, "font"),
    contextItem(state, "filters", ACTIVITY_CONTEXT_LABELS.filters, "filter", { separator: true }),
    contextItem(state, "group-sort", ACTIVITY_CONTEXT_LABELS.groupSort, "group"),
    contextItem(state, "expand-all", ACTIVITY_CONTEXT_LABELS.expandAll, "expand", { disabled: !hasWbsGroups, separator: true }),
    contextItem(state, "collapse-all", ACTIVITY_CONTEXT_LABELS.collapseAll, "collapse", { disabled: !hasWbsGroups }),
    contextItem(state, "collapse-to", ACTIVITY_CONTEXT_LABELS.collapseTo, "collapseTo", { disabled: !hasWbsGroups }),
    contextItem(state, "layout-options", { en: "Layout Options…", fa: "گزینه‌های چیدمان…" }, "settings", { separator: true }),
    contextItem(state, "reset-table-split", { en: "Reset Table Split", fa: "بازنشانی تقسیم جدول" }, "table"),
    contextItem(state, "reset-details-split", { en: "Reset Details Split", fa: "بازنشانی تقسیم جزئیات" }, "table"),
    contextItem(state, "reset-column-widths", { en: "Reset Column Widths", fa: "بازنشانی عرض ستون‌ها" }, "columns"),
  ];
}

function wbsMenuItems(state: WorkspaceState, wbsId: string | undefined, collapsed: boolean): ContextMenuItem[] {
  return [
    contextItem(state, collapsed ? "expand-wbs" : "collapse-wbs", collapsed
      ? { en: "Expand This Branch", fa: "بازکردن این شاخه" }
      : { en: "Collapse This Branch", fa: "بستن این شاخه" }, collapsed ? "expand" : "collapse", { disabled: !wbsId }),
    contextItem(state, "collapse-to", ACTIVITY_CONTEXT_LABELS.collapseTo, "collapseTo", { disabled: !state.wbsNodes.length }),
    contextItem(state, "wbs-add-activity", { en: "Add Activity in This WBS", fa: "افزودن فعالیت در این ساختار شکست" }, "plus", { disabled: !wbsId || !state.wbsNodes.length, separator: true }),
    contextItem(state, "wbs-details", { en: "WBS Details", fa: "جزئیات ساختار شکست" }, "wbs", { disabled: !wbsId }),
    contextItem(state, "group-wbs", { en: "Group by WBS", fa: "گروه‌بندی بر اساس ساختار شکست" }, "group", { checked: state.activityGroupBy === "wbs", separator: true }),
    contextItem(state, "layout-options", { en: "Layout Options…", fa: "گزینه‌های چیدمان…" }, "settings", { separator: true }),
  ];
}

function ganttScaleItems(state: WorkspaceState): ContextMenuItem[] {
  const labels: Record<WorkspaceGanttScale, { en: string; fa: string }> = {
    day: { en: "Day", fa: "روز" },
    week: { en: "Week", fa: "هفته" },
    month: { en: "Month", fa: "ماه" },
    quarter: { en: "Quarter", fa: "فصل" },
    year: { en: "Year", fa: "سال" },
  };
  return (["day", "week", "month", "quarter", "year"] as const).map((mode, index) =>
    contextItem(state, `scale-${mode}`, labels[mode], "calendar", {
      checked: state.ganttScale === mode,
      separator: index === 0,
    }));
}

function ganttZoomItems(state: WorkspaceState): ContextMenuItem[] {
  // Help v26 p.379: the Layout right-click menu carries Zoom In / Zoom Out.
  // Zoom is the Gantt timescale itself, so the row targets another scale and
  // is disabled at the day end (already finest) or the year end (already
  // coarsest) instead of silently doing nothing.
  const order: WorkspaceState["ganttScale"][] = ["year", "quarter", "month", "week", "day"];
  const index = order.indexOf(state.ganttScale);
  return [
    contextItem(state, "view.zoom-in", { en: "Zoom In", fa: "بزرگ‌نمایی" }, "zoomIn", {
      disabled: index >= order.length - 1,
    }),
    contextItem(state, "view.zoom-out", { en: "Zoom Out", fa: "کوچک‌نمایی" }, "zoomOut", {
      disabled: index <= 0,
    }),
  ];
}

function ganttEmptyMenuItems(state: WorkspaceState): ContextMenuItem[] {
  return [
    ...ganttScaleItems(state),
    ...ganttZoomItems(state),
    contextItem(state, "layout-options", { en: "Timescale…", fa: "مقیاس زمانی…" }, "calendar", { separator: true }),
    contextItem(state, "bars", { en: "Bar Styles…", fa: "سبک میله‌ها…" }, "bars"),
    contextItem(state, "font-row", ACTIVITY_CONTEXT_LABELS.fontRow, "font"),
    contextItem(state, "user-preferences", { en: "User Preferences…", fa: "ترجیحات کاربر…" }, "settings"),
    contextItem(state, "relationships", { en: "Show Relationships", fa: "نمایش روابط" }, "link", { checked: state.showGanttRelationships, separator: true }),
    contextItem(state, "reset-table-split", { en: "Reset Table Split", fa: "بازنشانی تقسیم جدول" }, "table", { separator: true }),
    contextItem(state, "reset-details-split", { en: "Reset Details Split", fa: "بازنشانی تقسیم جزئیات" }, "table"),
    contextItem(state, "reset-column-widths", { en: "Reset Column Widths", fa: "بازنشانی عرض ستون‌ها" }, "columns"),
  ];
}

function ganttTimescaleMenuItems(state: WorkspaceState): ContextMenuItem[] {
  return [
    contextItem(state, "layout-options", { en: "Timescale…", fa: "مقیاس زمانی…" }, "calendar"),
    ...ganttScaleItems(state),
    ...ganttZoomItems(state),
    contextItem(state, "relationships", { en: "Show Relationships", fa: "نمایش روابط" }, "link", { checked: state.showGanttRelationships, separator: true }),
  ];
}

function ganttLinkMenuItems(state: WorkspaceState, relationshipId: string | undefined): ContextMenuItem[] {
  const relationship = state.relationships.find((entry) => entry.id === relationshipId);
  return [
    contextItem(state, "relationship-edit", { en: "Edit Relationship…", fa: "ویرایش رابطه…" }, "edit", { disabled: !relationship }),
    contextItem(state, "relationship-delete", { en: "Delete Relationship", fa: "حذف رابطه" }, "delete", {
      disabled: !relationship,
      reason: { en: "The relationship was not found in the current schedule.", fa: "رابطه در زمان‌بندی جاری یافت نشد." },
    }),
    contextItem(state, "relationship-predecessor", { en: "Go to Predecessor", fa: "رفتن به پیش‌نیاز" }, "activity", { disabled: !relationship, separator: true }),
    contextItem(state, "relationship-successor", { en: "Go to Successor", fa: "رفتن به پس‌نیاز" }, "activity", { disabled: !relationship }),
  ];
}

const SCENARIO_CREATE_REFLECTION_LABEL = { en: "Create Reflection", fa: "ساختن بازتاب" };
const SCENARIO_PREVIEW_CHANGES_LABEL = { en: "Preview Changes to Project", fa: "پیش‌نمایش تغییرات روی پروژه" };
const SCENARIO_COMPARE_WITH_SOURCE_LABEL = { en: "Compare with Source", fa: "مقایسه با مبدأ" };
const PROJECT_DELETE_LABEL = { en: "Delete", fa: "حذف" };

/**
 * p.24's command, appended to whatever scenario shape the row has.
 *
 * Ch.12 gives it its own profile box, so it is not tied to the create-reflection authority that
 * can disable the entry above it: a row that cannot be reflected can still be deleted, and the
 * service answers with the box that actually governs the write.
 */
function projectDeleteItem(state: WorkspaceState, shared = false): ContextMenuItem {
  if (shared) {
    return contextItem(state, "project.delete", PROJECT_DELETE_LABEL, "delete", {
      separator: true,
      disabled: true,
      reason: {
        en: "Shared reference projects are read-only and cannot be deleted.",
        fa: "پروژه‌های مرجع مشترک فقط‌خواندنی‌اند و حذف نمی‌شوند.",
      },
    });
  }
  return contextItem(state, "project.delete", PROJECT_DELETE_LABEL, "delete", { separator: true });
}

/**
 * The Projects register's right-click (Help v26 p.19-24). A normal project row
 * offers Create Reflection; a what-if row is itself a reflection and offers
 * Preview Changes to Project. Shared reference projects are read-only and are
 * not reflected. main.ts owns the ScenarioClient and the merge dialog; this
 * view only classifies the row and dispatches the stable command id.
 *
 * SC-12 adds the pp.24-25 states to the same classification: the merge entry is
 * hidden for the row shapes the FAQ names and disabled for the authority rules,
 * and both halves arrive from the service as one read (`scenarioMenuState`)
 * rather than being re-derived here — a menu that computes permission on its own
 * is a menu that can disagree with the write it launches (DEC-014). With no
 * answer cached yet the row keeps the shape it always had: the cache can only
 * take an entry away, and the service still refuses by name.
 */
function projectRowMenuItems(record: WorkspaceRenderRecord, projectId: string): ContextMenuItem[] {
  const { state, options } = record;
  const summary = (options.projects ?? []).find((project) => project.project_id === projectId);
  const shared = summary
    ? undefined
    : (options.sharedProjects ?? []).find((project) => project.project_id === projectId);
  const menu = options.scenarioMenuState?.(projectId);
  const mergeEntry = menu?.merge_reflection;
  const createEntry = menu?.create_reflection;
  const reasonFor = (code: string): { en: string; fa: string } => ({
    en: menuEntryReason("en", code) || code,
    fa: menuEntryReason("fa", code) || code,
  });
  // Ch.12 gives the delete its own profile box, so it rides on every shape below it —
  // including the shape where the create-reflection entry is disabled.
  const deleteItems = options.onProjectDelete
    ? [projectDeleteItem(state, shared !== undefined)]
    : [];
  if (!options.onScenarioContextCommand) {
    // Without the wiring there is nothing honest to promise the user.
    return [contextItem(state, "scenario.unavailable", SCENARIO_CREATE_REFLECTION_LABEL, "copy", {
      disabled: true,
      reason: {
        en: "The scenario service is not wired into this surface.",
        fa: "سرویس سناریو به این سطح متصل نیست.",
      },
    }), ...deleteItems];
  }
  if (summary?.status === "what_if") {
    // CUBI-003: the difference is read here (Help v26 G57535-02, printed "Page 2 of 79"),
    // applying it is line 2's dialog — the window links to it, it does not own it.
    const items = [
      contextItem(state, "scenario.compare-with-source", SCENARIO_COMPARE_WITH_SOURCE_LABEL, "compare"),
    ];
    if (mergeEntry && !mergeEntry.visible) {
      // p.25's hidden shapes: a what-if row with no source link has nothing to merge.
      return [...items, ...deleteItems];
    }
    if (mergeEntry && !mergeEntry.enabled) {
      return [
        ...items,
        contextItem(state, "scenario.preview-changes", SCENARIO_PREVIEW_CHANGES_LABEL, "compare", {
          disabled: true,
          reason: reasonFor(mergeEntry.blockers[0]?.code ?? ""),
        }),
        ...deleteItems,
      ];
    }
    return [
      ...items,
      contextItem(state, "scenario.preview-changes", SCENARIO_PREVIEW_CHANGES_LABEL, "compare"),
      ...deleteItems,
    ];
  }
  if (shared) {
    return [contextItem(state, "scenario.create-reflection", SCENARIO_CREATE_REFLECTION_LABEL, "copy", {
      disabled: true,
      reason: {
        en: "Shared reference projects are read-only and cannot be reflected.",
        fa: "پروژه‌های مرجع مشترک فقط‌خواندنی‌اند و بازتاب نمی‌پذیرند.",
      },
    }), ...deleteItems];
  }
  if (createEntry && !createEntry.enabled) {
    // p.24: "The Create Reflection menu option is disabled when you do not have access to
    // create projects"; the account rule behind that sentence is the service's, not ours.
    return [contextItem(state, "scenario.create-reflection", SCENARIO_CREATE_REFLECTION_LABEL, "copy", {
      disabled: true,
      reason: reasonFor(createEntry.reason_code),
    }), ...deleteItems];
  }
  return [
    contextItem(state, "scenario.create-reflection", SCENARIO_CREATE_REFLECTION_LABEL, "copy"),
    ...deleteItems,
  ];
}

/** Help Ch.7 "Reorganize the Activity Network layout" (:18883-18895) and the options dialog. */
function networkLayoutMenuItems(state: WorkspaceState, separatorFirst = false): ContextMenuItem[] {
  return [
    contextItem(state, "network-reorganize", { en: "Reorganize", fa: "بازسازمان‌دهی" }, "network", { separator: separatorFirst }),
    contextItem(state, "network-reorganize-all", { en: "Reorganize All", fa: "بازسازمان‌دهی همه" }, "network"),
    contextItem(state, "network-options", { en: "Activity Network Options…", fa: "گزینه‌های شبکهٔ فعالیت‌ها…" }, "settings"),
    contextItem(state, "network-save-positions", { en: "Save Network Positions…", fa: "ذخیرهٔ موقعیت‌های شبکه…" }, "export"),
    contextItem(state, "network-open-positions", { en: "Open Network Positions…", fa: "بازکردن موقعیت‌های شبکه…" }, "open"),
  ];
}

function networkEmptyMenuItems(state: WorkspaceState): ContextMenuItem[] {
  return networkLayoutMenuItems(state);
}

export function workspaceMenuItems(record: WorkspaceRenderRecord, context: WorkspaceContextTarget): ContextMenuItem[] {
  const { state, options } = record;
  const lineNumbers = (record.options.presentation ?? DEFAULT_PRESENTATION).table.lineNumbers;
  switch (context.kind) {
    case "table-activity": return activityMenuItems(state, options, context.activityId, false, lineNumbers);
    case "table-header": return headerMenuItems(state, context.columnId ?? "", lineNumbers);
    case "table-empty": return tableEmptyMenuItems(state, options, lineNumbers);
    case "table-wbs": {
      const collapsed = getCollapsedWbsIds(state.context.project_id).has(context.wbsId ?? "");
      return wbsMenuItems(state, context.wbsId, collapsed);
    }
    case "gantt-activity": return activityMenuItems(state, options, context.activityId, true, lineNumbers);
    case "gantt-link": return ganttLinkMenuItems(state, context.relationshipId);
    case "network-activity": return [...activityMenuItems(state, options, context.activityId, true, lineNumbers), ...networkLayoutMenuItems(state, true)];
    case "network-link": return [...ganttLinkMenuItems(state, context.relationshipId), ...networkLayoutMenuItems(state, true)];
    case "network-empty": return networkEmptyMenuItems(state);
    case "gantt-wbs": {
      const collapsed = getCollapsedWbsIds(state.context.project_id).has(context.wbsId ?? "");
      return wbsMenuItems(state, context.wbsId, collapsed);
    }
    case "gantt-timescale": return ganttTimescaleMenuItems(state);
    case "gantt-empty": return ganttEmptyMenuItems(state);
    case "usage-spreadsheet": return activityUsageSpreadsheetMenuItems(state.locale);
    case "project-row": return projectRowMenuItems(record, context.projectId ?? "");
  }
}

const CONTEXT_MENU_LABELS: Record<WorkspaceContextKind, { en: string; fa: string }> = {
  "table-activity": { en: "Activity", fa: "فعالیت" },
  "table-header": { en: "Column", fa: "ستون" },
  "table-empty": { en: "Activity Table", fa: "جدول فعالیت‌ها" },
  "table-wbs": { en: "WBS Element", fa: "عنصر ساختار شکست" },
  "gantt-activity": { en: "Gantt Activity", fa: "فعالیت گانت" },
  "gantt-link": { en: "Relationship", fa: "رابطه" },
  "gantt-wbs": { en: "Gantt WBS Summary", fa: "خلاصهٔ ساختار شکست در گانت" },
  "gantt-empty": { en: "Gantt Chart", fa: "نمودار گانت" },
  "gantt-timescale": { en: "Timescale", fa: "مقیاس زمانی" },
  "network-activity": { en: "Network Activity", fa: "فعالیت شبکه" },
  "network-link": { en: "Relationship", fa: "رابطه" },
  "network-empty": { en: "Activity Network", fa: "شبکهٔ فعالیت‌ها" },
  "usage-spreadsheet": { en: "Activity Usage Spreadsheet", fa: "صفحه‌گستردهٔ مصرف فعالیت" },
  "project-row": { en: "Project", fa: "پروژه" },
};

function openWorkspaceContextMenu(
  container: HTMLElement,
  context: WorkspaceContextTarget,
  x: number,
  y: number,
  anchor: HTMLElement | null,
  focusFirst = true,
): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  if (context.kind === "project-row" && context.projectId) {
    // The pp.24-25 answer this menu is built from is a read of the service: taken when the
    // register rendered and refreshed on every right-click, so the row that just merged
    // is disabled the next time without anyone reloading the page. The menu itself stays
    // synchronous and shows the answer it has.
    record.options.onScenarioMenuProbe?.(context.projectId);
  }
  const items = workspaceMenuItems(record, context);
  if (!items.length) return;
  const label = CONTEXT_MENU_LABELS[context.kind];
  openContextMenu({
    x,
    y,
    anchor,
    focusFirst,
    kind: context.kind,
    label: uiText(record.state.locale, label.en, label.fa),
    direction: record.state.direction === "rtl" ? "rtl" : "ltr",
    items,
    onCommand: (command) => runWorkspaceMenuCommand(container, context, command),
  });
}

function openActivityUsageProfileOptions(container: HTMLElement, event: MouseEvent): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  const anchor = (event.target as HTMLElement | null) ?? null;
  const fallback = anchorPoint(anchor);
  openContextMenu({
    x: Number.isFinite(event.clientX) ? event.clientX : fallback.x,
    y: Number.isFinite(event.clientY) ? event.clientY : fallback.y,
    anchor,
    focusFirst: false,
    kind: "usage-profile",
    label: uiText(record.state.locale, "Activity Usage Profile", "نیم‌رخ مصرف فعالیت"),
    direction: record.state.direction === "rtl" ? "rtl" : "ltr",
    items: profileOptionsMenuItems("activity-usage", record.state.locale),
    onCommand: () => {
      openProfileOptionsDialog({
        host: container,
        surface: "activity-usage",
        locale: record.state.locale,
        options: profileOptions(record.state),
        metric: usagePrefs(record.state).metric,
        onApply: ({ options, metric }) => {
          try {
            storeProfileOptions(window.localStorage, record.state.context, "activity-usage", options);
            if (metric) {
              storeActivityUsagePrefs(window.localStorage, record.state.context, { ...usagePrefs(record.state), metric });
            }
          } catch {
            // Presentation-only preferences; the choice still applies to this render.
          }
          if (options.financialPeriods) record.options.onEarnedValuePeriodsRefresh?.();
          renderBottomSurface(container, record.state, record.options);
        },
      });
    },
  });
}

function openRelationshipEditor(container: HTMLElement, relationshipId: string): void {
  openToolsDrawer(container);
  const escaped = relationshipId.replace(/["\\]/g, "\\$&");
  const box = container.querySelector<HTMLDetailsElement>(`[data-relationship-edit-box="${escaped}"]`);
  if (!box) return;
  box.open = true;
  if (typeof box.scrollIntoView === "function") box.scrollIntoView({ block: "center" });
  box.querySelector<HTMLElement>("select, input, button")?.focus({ preventScroll: true });
}

function runWorkspaceMenuCommand(
  container: HTMLElement,
  context: WorkspaceContextTarget,
  command: string,
): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  const { state, options } = record;
  const projectId = state.context.project_id;
  const activityId = context.activityId ?? state.selectedActivityId ?? "";
  const wbsId = context.wbsId ?? "";
  const relationship = context.relationshipId
    ? state.relationships.find((entry) => entry.id === context.relationshipId)
    : undefined;
  // The Spreadsheet Fields flyout names its preset in the command (Help
  // :20131-20134), so the row carries the choice rather than the pointer.
  if (command.startsWith("usage-fields-preset:")) {
    applyUsageFieldPreset(container, command.slice("usage-fields-preset:".length));
    return;
  }
  switch (command) {
    case "details":
    case "add":
    case "link":
    case "columns":
    case "line-numbers":
    case "font-row":
    case "group-sort":
    case "filters":
      options.onActivityContextCommand?.(command as ActivityContextCommand, activityId);
      return;
    case "edit.export-excel":
    case "activity.assign-resources":
      options.onActivityContextCommand?.(command as ActivityContextCommand, activityId);
      return;
    case "scenario.create-reflection":
    case "scenario.compare-with-source":
    case "scenario.preview-changes":
      /* Help v26 p.19-24: the Projects register's scenario journey. main.ts owns
         the ScenarioClient and the merge dialog; the view only hands over the
         row identity, so a right-click and the menu item cannot diverge. */
      options.onScenarioContextCommand?.(
        command as ScenarioContextCommand,
        context.projectId ?? "",
      );
      return;
    case "project.delete":
      /* SC-41: the register's own row delete, not a scenario command. Help v26 p.24 answers
         what happens to a reflection when the source is deleted, and Ch.12 puts the authority
         in its own "Delete Projects" box, so the view hands the row identity to main.ts and
         the service decides. */
      options.onProjectDelete?.(context.projectId ?? "");
      return;
    case "edit.cut":
    case "edit.copy":
    case "edit.paste":
    case "edit.delete":
    case "edit.dissolve":
      /* One handler per command: the context menu hands these to the same desktop
         command runner the Edit menu, the toolbar and Ctrl+X/C/V/Del use, so a
         right-click cannot take a different path from the keyboard. The row under the
         pointer was already selected by the contextmenu handler before the menu opened. */
      options.onDesktopCommand?.(command as DesktopCommand);
      return;
    case "edit.assign.resources":
    case "edit.assign.activity-codes":
    case "edit.assign.predecessors":
    case "edit.assign.successors":
      /* The Assign flyout runs the identical desktop commands the Edit ▸ Assign submenu
         runs (workspace-desktop-shell.ts:723-751): activity.assign-resources opens the
         assignment surface, tools.activity-codes selects the Activity Details Codes tab
         where the project code dictionary is read and pairs are assigned, and
         activity.predecessors and activity.successors the relationship editors. Nothing
         here re-implements them. Row 97 moved the second one off `admin.dictionaries`:
         Help's Assign Toolbar row is the assign dialog (printed p. 48), while
         `admin.dictionaries` is the Dictionaries Toolbar's maintenance surface (printed
         p. 50) that the Organization menu gates on the administrator role, so a
         right-click here cannot answer the p. 48 command by painting that window. */
      options.onDesktopCommand?.({
        "edit.assign.resources": "activity.assign-resources",
        "edit.assign.activity-codes": "tools.activity-codes",
        "edit.assign.predecessors": "activity.predecessors",
        "edit.assign.successors": "activity.successors",
      }[command as string] as DesktopCommand);
      return;
    case "edit.assign.roles":
      // Help's Roles row opens the Roles window, the same target the Edit submenu uses.
      options.onMenuSelect?.("roles");
      return;
    case "expand-all":
      setCollapsedWbsIds(projectId, []);
      rerenderWorkspaceRows(container);
      return;
    case "collapse-all":
      setCollapsedWbsIds(projectId, collapseAllWbsIds(state.activities, state.wbsNodes));
      rerenderWorkspaceRows(container);
      return;
    case "collapse-to": {
      const dialog = container.querySelector<HTMLDialogElement>("[data-collapse-to-dialog]");
      const select = dialog?.querySelector<HTMLSelectElement>("[data-collapse-to-select]");
      if (select && wbsId && state.wbsNodes.some((node) => node.id === wbsId)) select.value = wbsId;
      if (dialog && typeof dialog.showModal === "function") dialog.showModal();
      else dialog?.setAttribute("open", "");
      return;
    }
    case "expand-wbs":
    case "collapse-wbs":
      if (wbsId) {
        toggleCollapsedWbs(projectId, wbsId);
        rerenderWorkspaceRows(container);
      }
      return;
    case "wbs-add-activity":
      openActivityCreateForWbs(container, wbsId || null);
      return;
    case "wbs-details":
      if (wbsId) {
        options.onWbsSelect?.(wbsId);
        openWbsDrawer(container);
      }
      return;
    case "group-wbs":
      options.onActivityGroupByChange?.("wbs");
      return;
    case "bars":
      options.onGanttCommand?.("bars");
      return;
    case "user-preferences":
      options.onGanttCommand?.("user-preferences");
      return;
    case "relationships":
      options.onGanttRelationshipsChange?.(!state.showGanttRelationships);
      return;
    case "layout-options":
      openLayoutOptionsDialog(container);
      return;
    case "network-reorganize":
      reorganizeActivityNetwork(container, false);
      return;
    case "network-reorganize-all":
      reorganizeActivityNetwork(container, true);
      return;
    case "network-options":
      openActivityNetworkOptions(container);
      return;
    case "network-save-positions":
      saveNetworkPositions(container);
      return;
    case "network-open-positions":
      openNetworkPositions(container);
      return;
    case "usage-fields-customize":
      openUsageFieldsDialog(container);
      return;
    case "usage-spreadsheet-options":
      openUsageOptionsDialog(container);
      return;
    case "reset-table-split":
      resetTableSplit(container);
      return;
    case "reset-details-split":
      resetDetailsSplit(container);
      return;
    case "reset-column-widths":
      resetColumnWidths(container);
      return;
    case "sort-asc":
    case "sort-desc":
      if (context.columnId) options.onActivitySortSet?.(context.columnId, command === "sort-asc" ? "asc" : "desc");
      return;
    case "hide-column":
      if (context.columnId) options.onP6FieldVisibilityChange?.(context.columnId, false);
      return;
    case "relationship-edit":
      if (relationship) openRelationshipEditor(container, relationship.id);
      return;
    case "relationship-delete": {
      if (!relationship || !options.onRelationshipDelete) return;
      const message = uiText(state.locale, "Delete this relationship?", "این رابطه حذف شود؟");
      if (typeof window.confirm === "function" && !window.confirm(message)) return;
      void options.onRelationshipDelete(relationship.id, relationship.recordRevision);
      return;
    }
    case "relationship-predecessor":
      if (relationship) options.onActivitySelect?.(relationship.predecessorId);
      return;
    case "relationship-successor":
      if (relationship) options.onActivitySelect?.(relationship.successorId);
      return;
    case "view.zoom-in":
    case "view.zoom-out": {
      const order: WorkspaceState["ganttScale"][] = ["year", "quarter", "month", "week", "day"];
      const index = order.indexOf(state.ganttScale);
      const next = order[Math.min(order.length - 1, Math.max(0, index + (command === "view.zoom-in" ? 1 : -1)))];
      if (next !== state.ganttScale) options.onGanttScaleChange?.(next);
      return;
    }
    default:
      if (command.startsWith("scale-")) {
        const mode = command.slice("scale-".length);
        if (mode === "day" || mode === "week" || mode === "month" || mode === "quarter" || mode === "year") {
          options.onGanttScaleChange?.(mode);
        }
      }
  }
}

/**
 * Help v26 p.128 moves a WBS element with the up/down arrows. A direction the
 * element has no sibling in stays visible but off, with the reason in its
 * tooltip, so the control never claims a move it cannot do.
 */
function wbsMoveButtons(wbsId: string, move: { up: boolean; down: boolean }, locale: string): string {
  const label = (direction: "up" | "down"): string => uiText(
    locale,
    direction === "up" ? "Move up" : "Move down",
    direction === "up" ? "انتقال به بالا" : "انتقال به پایین",
  );
  const reason = (direction: "up" | "down"): string => uiText(
    locale,
    direction === "up" ? "This is the first element at this level." : "This is the last element at this level.",
    direction === "up" ? "این نخستین عنصر در این سطح است." : "این آخرین عنصر در این سطح است.",
  );
  const button = (direction: "up" | "down", enabled: boolean): string =>
    `<button type="button" class="cp-wbs-move" data-wbs-move="${direction}"${wbsId ? ` data-wbs-id="${escapeAttribute(wbsId)}"` : ""} aria-label="${escapeAttribute(label(direction))}" title="${escapeAttribute(enabled ? label(direction) : reason(direction))}"${enabled ? "" : " disabled"}>${direction === "up" ? "↑" : "↓"}</button>`;
  return `${button("up", move.up)}${button("down", move.down)}`;
}

function renderWbsTable(
  nodes: WorkspaceState["wbsNodes"],
  activities: WorkspaceState["activities"],
  selectedWbsId: string | null,
  locale: WorkspaceState["locale"],
  labels: WorkspaceLabels,
): string {
  if (!nodes.length) return `<div class="cp-empty">${escapeHtml(labels.noWbs)}</div>`;
  const rows = buildWbsHierarchy(nodes);
  const counts = wbsActivityCounts(activities);
  const movable = wbsMoveAvailability(nodes);
  const indent = (depth: number): string => `style="padding-inline-start:${(depth - 1) * 18}px"`;
  const body = rows.map(({ node, depth, orphan }) => {
    const selected = selectedWbsId === node.id;
    const activityCount = counts.get(node.id) ?? 0;
    const move = movable.get(node.id) ?? { up: false, down: false };
    return `<tr class="cp-wbs-row${selected ? " is-selected" : ""}${orphan ? " is-orphan" : ""}" data-wbs-id="${escapeAttribute(node.id)}" data-wbs-depth="${depth}" aria-level="${depth}" aria-selected="${selected}">
      <td class="cp-wbs-code-cell"><span class="cp-wbs-indent" ${indent(depth)}>${escapeHtml(node.localCode)}</span></td>
      <td class="cp-wbs-name-cell"><button type="button" class="cp-wbs-node${selected ? " is-selected" : ""}" data-wbs-id="${escapeAttribute(node.id)}" aria-current="${selected ? "true" : "false"}">${escapeHtml(node.name)}</button>${orphan ? `<small class="cp-wbs-orphan-note">${escapeHtml(uiText(locale, "Parent not loaded", "والد بارگذاری نشده"))}</small>` : ""}</td>
      <td class="cp-wbs-count-cell">${activityCount}</td>
      <td class="cp-wbs-sequence-cell">${node.sequenceNumber}</td>
      <td class="cp-wbs-revision-cell">R${node.recordRevision}</td>
      <td class="cp-wbs-move-cell">${wbsMoveButtons(node.id, move, locale)}</td>
    </tr>`;
  }).join("");
  return `<div class="cp-wbs-table-wrap"><table class="cp-wbs-table" data-wbs-table role="treegrid" aria-label="${escapeAttribute(labels.wbs)}">
    <thead><tr>
      <th scope="col">${escapeHtml(uiText(locale, "WBS Code", "کد WBS"))}</th>
      <th scope="col">${escapeHtml(uiText(locale, "WBS Name", "نام WBS"))}</th>
      <th scope="col">${escapeHtml(uiText(locale, "Activities", "فعالیت‌ها"))}</th>
      <th scope="col">${escapeHtml(uiText(locale, "Sequence", "ترتیب"))}</th>
      <th scope="col">${escapeHtml(uiText(locale, "Rev", "ویرایش"))}</th>
      <th scope="col">${escapeHtml(uiText(locale, "Move", "جابه‌جایی"))}</th>
    </tr></thead>
    <tbody>${body}</tbody>
  </table></div>`;
}

function renderWbsChart(
  nodes: WorkspaceState["wbsNodes"],
  selectedWbsId: string | null,
  locale: WorkspaceState["locale"],
  labels: WorkspaceLabels,
  presentation: WorkspacePresentation,
  activities: WorkspaceState["activities"],
): string {
  if (!nodes.length) return `<div class="cp-empty">${escapeHtml(labels.noWbs)}</div>`;
  const wbs = presentation.wbs;
  const counts = wbsActivityCounts(activities);
  const rows = buildWbsHierarchy(nodes);
  // Help v26 p.129: Back Color paints the chart surface, Box Color the fill of
  // each box, and Chart Box Template decides which stored WBS fields a box shows.
  const surface = [
    `--cp-wbs-chart-back:${presentationColor(wbs.chartBackColor)}`,
    `--cp-wbs-chart-box:${presentationColor(wbs.chartBoxColor)}`,
    `--cp-wbs-font-family:${presentationFontFamily(wbs.fontFamily)}`,
    `--cp-wbs-font-size:${wbs.fontSize}px`,
  ].join(";");
  // Help v26 gives each element in the chart box its own Width and Height and reports the sum of
  // the Width column as Total Width (pages.txt:29789-29791). The box is stacked, so each line
  // paints at its own width — the widest one sets the box's floor — while the total stays
  // observable on the node so the dialog's read-out can be checked against the chart.
  const chartTotal = chartBoxTotalWidth(wbs.chartBoxTemplate, wbs.chartBoxSizes);
  const chartWidth = chartBoxBoxWidth(wbs.chartBoxTemplate, wbs.chartBoxSizes);
  const chartBoxStyles = WBS_CHART_BOX_FIELDS.reduce((acc, field) => {
    const size = wbs.chartBoxSizes[field] ?? DEFAULT_CHART_BOX_SIZES[field];
    // Width is the element's own box (text wraps inside it) and Height is its floor, which
    // is what Help's Width/Height columns mean for a painted line. The size is echoed as a
    // data attribute so the saved template can be read back off the painted box.
    acc[field] = `data-wbs-chart-size="${size.width}x${size.height}" style="width:${size.width}px;min-height:${size.height}px"`;
    return acc;
  }, {} as Record<WbsChartBoxField, string>);
  const cards = rows.map(({ node, depth, hasChildren, orphan }) => {
    const selected = selectedWbsId === node.id;
    const lines = wbs.chartBoxTemplate.map((field) => {
      const box = `class="cp-wbs-chart-line${field === "code" ? " cp-wbs-chart-code" : ""}" data-wbs-chart-field="${field}" ${chartBoxStyles[field]}`;
      switch (field) {
        case "code":
          return `<span ${box}>${escapeHtml(node.localCode)}</span>`;
        case "name":
          return `<strong ${box}>${escapeHtml(node.name)}</strong>`;
        case "activities": {
          const count = counts.get(node.id) ?? 0;
          return `<small ${box}>${count} ${escapeHtml(uiText(locale, count === 1 ? "activity" : "activities", "فعالیت"))}</small>`;
        }
        case "sequence":
          return `<small ${box}>#${node.sequenceNumber}</small>`;
        case "revision":
          return `<small ${box}>R${node.recordRevision}</small>`;
        default:
          return "";
      }
    }).join("");
    return `<li class="cp-wbs-chart-item" role="treeitem" aria-level="${depth}" aria-selected="${selected}"${hasChildren ? ' aria-expanded="true"' : ""}>
      <button type="button" class="cp-wbs-chart-node${selected ? " is-selected" : ""}${orphan ? " is-orphan" : ""}" data-wbs-id="${escapeAttribute(node.id)}" data-wbs-depth="${depth}" data-wbs-chart-total="${chartTotal}" data-wbs-chart-width="${chartWidth}" aria-current="${selected ? "true" : "false"}" style="margin-inline-start:${(depth - 1) * 22}px;--cp-wbs-chart-width:${chartWidth}px">${lines}</button>
    </li>`;
  }).join("");
  return `<div class="cp-wbs-chart" data-wbs-chart style="${escapeAttribute(surface)}"><ul class="cp-wbs-chart-list" role="tree" aria-label="${escapeAttribute(uiText(locale, "WBS chart", "نمودار WBS"))}">${cards}</ul></div>`;
}

function canIncrementallyUpdate(previous: WorkspaceState, next: WorkspaceState): boolean {
  return previous.context === next.context && previous.locale === next.locale && previous.direction === next.direction && previous.calendarMode === next.calendarMode && previous.ganttScale === next.ganttScale && previous.showGanttRelationships === next.showGanttRelationships && previous.visiblePanels === next.visiblePanels && previous.columns === next.columns && previous.activities === next.activities && previous.wbsNodes === next.wbsNodes && previous.relationships === next.relationships && previous.activityFilter === next.activityFilter && previous.activityGroupBy === next.activityGroupBy && previous.activityGroupLevels === next.activityGroupLevels && previous.activitySort === next.activitySort && previous.activitySortLevels === next.activitySortLevels && previous.controlSummary === next.controlSummary && previous.smartGuide === next.smartGuide && previous.siteDailyLogs === next.siteDailyLogs && previous.timecards === next.timecards && previous.equipmentReports === next.equipmentReports && previous.fieldIssues === next.fieldIssues && previous.changeNotices === next.changeNotices && previous.changeCases === next.changeCases && previous.claims === next.claims && previous.changeClaimImpacts === next.changeClaimImpacts && previous.documents === next.documents && previous.procurementRecords === next.procurementRecords && previous.inspections === next.inspections && previous.qualityRecords === next.qualityRecords && previous.safetyObservations === next.safetyObservations && previous.punchItems === next.punchItems && previous.p6FieldRegistry === next.p6FieldRegistry && previous.p6Layout === next.p6Layout;
}

function usagePrefs(state: WorkspaceState) {
  try {
    return readActivityUsagePrefs(window.localStorage, state.context);
  } catch {
    return { ...ACTIVITY_USAGE_DEFAULT_PREFS };
  }
}

/** Selected Options of the spreadsheet field chooser (Help :19781-19794). */
function usageFields(state: WorkspaceState): ActivityUsageFieldId[] {
  try {
    return readActivityUsageFields(window.localStorage, state.context);
  } catch {
    return [...ACTIVITY_USAGE_DEFAULT_FIELDS];
  }
}

/** Spreadsheet Options of the current plan (Help :36592-36605). */
function usageSpreadsheetOptions(state: WorkspaceState): ActivityUsageSpreadsheetOptions {
  try {
    return readActivityUsageSpreadsheetOptions(window.localStorage, state.context);
  } catch {
    return { ...ACTIVITY_USAGE_SPREADSHEET_OPTIONS_DEFAULTS };
  }
}

/** The stored period starts the spreadsheet's timescale is built from. */
function usagePeriodStarts(record: WorkspaceRenderRecord): string[] {
  const source = record.options.activityUsage;
  if (!source) return [];
  return [...new Set(source.periods.map((period) => period.periodStart))].sort((a, b) => a.localeCompare(b));
}

function applyUsageFields(container: HTMLElement, fields: readonly ActivityUsageFieldId[]): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  try {
    storeActivityUsageFields(window.localStorage, record.state.context, fields);
  } catch {
    // Presentation-only preference; the choice still applies to this render.
  }
  renderUsageSurfaces(container, record.state, record.options);
}

function applyUsageSpreadsheetOptions(
  container: HTMLElement,
  options: ActivityUsageSpreadsheetOptions,
): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  try {
    storeActivityUsageSpreadsheetOptions(window.localStorage, record.state.context, options);
  } catch {
    // Presentation-only preference; the choice still applies to this render.
  }
  renderUsageSurfaces(container, record.state, record.options);
}

function openUsageFieldsDialog(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  openActivityUsageFieldsDialog({
    host: container,
    locale: record.state.locale,
    fields: usageFields(record.state),
    onApply: (fields) => applyUsageFields(container, fields),
  });
}

function openUsageOptionsDialog(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  openActivityUsageOptionsDialog({
    host: container,
    locale: record.state.locale,
    options: usageSpreadsheetOptions(record.state),
    periodStarts: usagePeriodStarts(record),
    onApply: (options) => applyUsageSpreadsheetOptions(container, options),
  });
}

/** Help :20131-20134 — a predefined field set is chosen straight from the menu. */
function applyUsageFieldPreset(container: HTMLElement, presetId: string): void {
  const preset = ACTIVITY_USAGE_FIELD_PRESETS.find((entry) => entry.id === presetId);
  if (!preset) return;
  applyUsageFields(container, preset.fields);
}

function profileOptions(state: WorkspaceState): ProfileOptions {
  try {
    return readProfileOptions(window.localStorage, state.context, "activity-usage");
  } catch {
    return { ...PROFILE_OPTIONS_DEFAULTS };
  }
}

function bottomLayoutHeading(layout: WorkspaceBottomLayout): string {
  if (layout === "trace-logic") return "cp-trace-heading";
  if (layout === "usage-profile" || layout === "usage-spreadsheet") return "cp-usage-heading";
  return "cp-details-heading";
}

/**
 * The Activity Usage Spreadsheet in the top layout (Help Ch.7 :19680, printed p.37 of 48:
 * "Display the Activity Usage Spreadsheet in the top or bottom layout of the Activities window").
 * :19685-19688 splits the window into the Activity Table on the left - "including all the columns,
 * grouping, sorting, and filtering options defined for the Activity Table" - and the timescaled data
 * on the right, so this half receives the grid's own visible activities (`visibleIds`) instead of the
 * full stored list: a filter, a collapsed branch or a sort on the left changes which rows the right
 * shows and in what order. The surface itself stays the read-only bottom one (:19716 "You cannot
 * change the data in the Activity Usage Spreadsheet") and carries `pane: "top"` so both halves can be
 * painted at once.
 */
function renderTopUsageSurface(
  state: WorkspaceState,
  options: WorkspaceRendererOptions,
  visibleIds: readonly string[],
): string {
  const byId = new Map(state.activities.map((activity) => [activity.id, activity]));
  const visible = visibleIds.flatMap((id) => {
    const activity = byId.get(id);
    return activity ? [{ id: activity.id, code: activity.code, name: activity.name }] : [];
  });
  const shownIds = new Set(visible.map((activity) => activity.id));
  const source = options.activityUsage ?? { status: "loading", errorCode: null, periods: [] };
  // The row set is filtered only once the Activity Table has delivered its rows; while the table is
  // still empty the projection keeps showing the stored periods rather than going blank on a race.
  const shown = source.status === "loaded" && state.activities.length > 0
    ? { ...source, periods: source.periods.filter((period) => shownIds.has(period.activityId)) }
    : source;
  // Whichever empty state the mirror produces, say what caused it: the module's own wording assumes
  // the bottom pane's scope selection, which is not what emptied this half.
  const emptyNote = state.activities.length === 0
    ? undefined
    : visible.length === 0
      ? {
        en: "No activity is visible in the Activity Table, so the spreadsheet has no rows to show.",
        fa: "هیچ فعالیتی در جدول فعالیت‌ها نمایان نیست، بنابراین صفحه‌گسترده ردیفی برای نمایش ندارد.",
      }
      : source.status === "loaded" && shown.periods.length === 0
        ? {
          en: "No stored assignment period belongs to the activities the Activity Table shows.",
          fa: "هیچ دورهٔ تخصیص ذخیره‌شده‌ای به فعالیت‌های نمایان در جدول فعالیت‌ها تعلق ندارد.",
        }
        : undefined;
  return renderActivityUsage({
    view: "spreadsheet",
    source: shown,
    activities: visible,
    selectedIds: selectedActivityIdList(state),
    locale: state.locale,
    prefs: usagePrefs(state),
    periodSeries: options.earnedValuePeriodSeries,
    fields: usageFields(state),
    spreadsheetOptions: usageSpreadsheetOptions(state),
    pane: "top",
    rowsEmptyNote: emptyNote,
  });
}

/** The ordered activity ids the top pane last followed, so a field or option change repaints it in step. */
const usageTopPaneOrders = new WeakMap<HTMLElement, string[]>();

function renderTopUsageSpreadsheet(
  state: WorkspaceState,
  options: WorkspaceRendererOptions,
  visibleIds: readonly string[],
  printMarks: Record<string, boolean>,
): string {
  return `<section id="cp-usage-top" class="cp-panel cp-usage cp-usage-top" data-usage-top-pane data-workspace-menu="schedule" tabindex="-1"${printMarks.spreadsheet ? "" : " data-print-include=\"off\""}>
  <div class="cp-p6-usage-top-head"><h2>${escapeHtml(uiText(state.locale, "Activity Usage Spreadsheet", "صفحه‌گستردهٔ مصرف فعالیت"))}</h2></div>
  <div class="cp-p6-usage-top-body" data-usage-top-body>${renderTopUsageSurface(state, options, visibleIds)}</div>
</section>`;
}

/**
 * Content of the bottom pane for the current window. The Activities window can
 * swap the Activity Details for Trace Logic, the Activity Usage views, or hide
 * the pane entirely; every other window keeps its own details panel.
 */
function renderBottomPaneContent(state: WorkspaceState, t: WorkspaceLabels, container: HTMLElement, options: WorkspaceRendererOptions = {}): string {
  // The Roles window renders its own detail tabs, so the shared pane stays
  // empty instead of carrying the generic "detail tabs are not implemented"
  // fallback, which would be false for this window even while hidden.
  if (state.activeMenu === "roles" || state.activeMenu === "calendars") return "";
  const layout: WorkspaceBottomLayout = state.activeMenu === "schedule" ? readWorkspaceBottomLayout(state, options.activityUsage) : "details";
  if (layout === "trace-logic") {
    return renderTraceLogic(state.activities, state.relationships, state.locale, state.selectedActivityId, readTraceLogicDepths());
  }
  if (layout === "usage-profile" || layout === "usage-spreadsheet") {
    return renderActivityUsage({
      view: layout === "usage-profile" ? "profile" : "spreadsheet",
      source: options.activityUsage ?? { status: "loading", errorCode: null, periods: [] },
      activities: state.activities.map((activity) => ({ id: activity.id, code: activity.code, name: activity.name })),
      selectedIds: selectedActivityIdList(state),
      locale: state.locale,
      prefs: usagePrefs(state),
      profileOptions: profileOptions(state),
      periodSeries: options.earnedValuePeriodSeries,
      fields: usageFields(state),
      spreadsheetOptions: usageSpreadsheetOptions(state),
    });
  }
  return renderWindowDetailsPanel(state, t, container, options);
}

/**
 * Whether the shared bottom pane should occupy layout space. The Roles window
 * owns its own General / Resources / Units & Prices detail tabs inside the
 * window, and the shared surface has no role reader, so it would only repeat
 * facts or claim those tabs do not exist. The initial render, the layout-only
 * re-render and the incremental window switch all call this helper so they
 * cannot disagree and resurrect the pane after a menu change.
 */
function bottomDetailsVisible(state: WorkspaceState, layout: WorkspaceBottomLayout): boolean {
  // Roles, Calendars, Issues and Documents render a complete detail surface
  // inside their own window; the shared pane has no reader for them and would
  // only show the generic "tabs are not implemented" fallback.
  return (
    state.visiblePanels.details &&
    layout !== "none" &&
    state.activeMenu !== "roles" &&
    state.activeMenu !== "calendars" &&
    state.activeMenu !== "issues" &&
    state.activeMenu !== "documents"
  );
}

/**
 * Re-renders only the bottom surface after a Show on Bottom switch. The grid,
 * Gantt, filters and selection are untouched, so the pane keeps the exact
 * height and horizontal position the user had.
 */
function renderBottomSurface(container: HTMLElement, state: WorkspaceState, options: WorkspaceRendererOptions): void {
  const layout: WorkspaceBottomLayout = state.activeMenu === "schedule" ? readWorkspaceBottomLayout(state, options.activityUsage) : "details";
  const main = container.querySelector<HTMLElement>(".cp-main[data-details-split]");
  const aside = container.querySelector<HTMLElement>("#cp-details");
  if (!main || !aside) return;
  const visible = bottomDetailsVisible(state, layout);
  main.dataset.detailsCollapsed = visible ? "false" : "true";
  main.dataset.bottomLayout = layout;
  aside.hidden = !visible;
  aside.dataset.bottomSurface = layout;
  aside.setAttribute("aria-labelledby", bottomLayoutHeading(layout));
  aside.innerHTML = renderBottomPaneContent(state, getWorkspaceLabels(state.locale), container, options);
  if (layout === "details") options.enhanceActivityDetails?.(aside, state);
  container.querySelector<HTMLDialogElement>("[data-layout-options-dialog]")?.close();
  workspaceRenderRecords.set(container, { state, options });
}

/**
 * Repaints both usage halves after a field, option, metric or scope change. Help :19680 lets the
 * Activity Usage Spreadsheet sit in the top layout while the bottom pane shows its own surface, and
 * both halves read the *same* stored preferences (:19781-19794 names one Selected Options list), so a
 * change applied from either half must not leave the other one showing the previous selection.
 * Exported as that one seam: every usage preference handler routes through it, and the top-layout test
 * proves the repaint keeps the two halves in step without a full workspace render.
 */
export function renderUsageSurfaces(container: HTMLElement, state: WorkspaceState, options: WorkspaceRendererOptions): void {
  const body = container.querySelector<HTMLElement>("[data-usage-top-body]");
  if (
    body &&
    state.activeMenu === "schedule" &&
    readWorkspaceTopLayout(state, options.activityUsage) === "activity-usage-spreadsheet"
  ) {
    const order = usageTopPaneOrders.get(container) ?? state.activities.map((activity) => activity.id);
    body.innerHTML = renderTopUsageSurface(state, options, order);
  }
  renderBottomSurface(container, state, options);
}

/**
 * The rail session for one state - the only place the rails' capabilities are assembled.
 *
 * TB-FUNC-02c asked for this: the incremental selection path has to hand the rail the same
 * projection a full render hands it, and it has to do so with no render in progress. The four
 * presentation fields are recomputed here rather than passed in because each is a pure read of
 * `state` and `options` - the render derives the same four for its own markup - so a second copy of
 * the capability literal cannot drift from the first. That matters for more than tidiness: the
 * registry reads these fields to decide whether an icon is clickable and why not, and the desktop
 * shell's menu rows read the same rule (`workspace-desktop-shell.ts:1061`), so two builders would
 * mean two answers for one command.
 */
function buildToolbarSession(state: WorkspaceState, options: WorkspaceRendererOptions): ToolbarRailSession {
  const topLayout: WorkspaceTopLayout = state.activeMenu === "schedule" ? readWorkspaceTopLayout(state, options.activityUsage) : "table-gantt";
  const bottomLayout: WorkspaceBottomLayout = state.activeMenu === "schedule" ? readWorkspaceBottomLayout(state, options.activityUsage) : "details";
  return {
    config: options.toolbarConfig ?? defaultToolbarConfig(),
    context: {
      activeWindow: state.activeMenu,
      locale: state.locale,
      capabilities: {
        hasWbs: state.wbsNodes.length > 0,
        hasSelectedActivity: Boolean(state.selectedActivityId),
        hasMultiSelection: selectedActivityIdList(state).length > 1,
        hasActivities: state.activities.length > 0,
        hasRelationships: state.relationships.length > 0,
        // Help's Dissolve precondition for the selected row (pages.txt:11287-11288), read off
        // the same rows the context menu gates its own Dissolve row on, so the rail icon and a
        // right-click of the same row can never disagree.
        dissolveRefusal: dissolveRefusal(state.selectedActivityId, state.relationships),
        hasLayout: Boolean(state.p6Layout),
        canUndoLayout: Boolean(options.layoutHistory?.canUndo),
        canRedoLayout: Boolean(options.layoutHistory?.canRedo),
        groupByWbs: state.activityGroupBy === "wbs",
        canAdminister: options.canAdminister === true,
        canOpenFieldChooser: Boolean(state.p6Layout && state.p6FieldRegistry),
        // WS-003 — Help :6045-6048 lists the top Activity Usage Spreadsheet as a stored-facts surface, so the
        // rail reads availability through the same helper the View menu's Show-on-Top rows use (:442) instead
        // of recomputing what "has assignment periods" means.
        hasAssignmentPeriods: isWorkspaceTopLayoutAvailable("activity-usage-spreadsheet", state, options.activityUsage),
      },
      detailsVisible: bottomDetailsVisible(state, bottomLayout),
      ganttVisible: state.visiblePanels.gantt,
      // WS-003 — the Top Layout family needs the resolved pane, not the stored key: `topLayout` already drops a
      // saved network or usage sheet when its facts are missing (:476). Outside the schedule window it is left
      // unset so a disabled icon cannot read as checked.
      activityTopLayout: state.activeMenu === "schedule" ? topLayout : undefined,
      ganttRelationships: state.showGanttRelationships,
      // CB-69 — the same derived band the Gantt paints its curtain from, handed to the rail so the
      // icon's pressed state and the chart can never disagree (Help :3155-3162, :15039-15059).
      progressSpotlight: state.progressSpotlight,
      spotlightBand: spotlightWindow(options.dataDate ?? null, state.ganttScale, state.spotlightSpan),
      lineNumbers: (options.presentation ?? DEFAULT_PRESENTATION).table.lineNumbers,
    },
    translate: (english, persian) => uiText(state.locale, english, persian),
    onChange: options.onToolbarConfigChange ?? (() => undefined),
    direction: state.direction,
  };
}

function applyIncrementalWorkspaceUpdate(container: HTMLElement, previous: WorkspaceState, next: WorkspaceState, options: WorkspaceRendererOptions): boolean {
  if (!canIncrementallyUpdate(previous, next)) return false;
  const menuChanged = previous.activeMenu !== next.activeMenu;
  const wbsChanged = previous.selectedWbsId !== next.selectedWbsId;
  const previousSelection = selectedActivityIdList(previous);
  const nextSelection = selectedActivityIdList(next);
  const activityChanged = previous.selectedActivityId !== next.selectedActivityId ||
    previousSelection.length !== nextSelection.length ||
    previousSelection.some((id, index) => id !== nextSelection[index]);
  if (Number(menuChanged) + Number(wbsChanged) + Number(activityChanged) !== 1) return false;
  if (menuChanged) {
    container.querySelector<HTMLElement>(".cp-workspace")?.setAttribute("data-active-menu", next.activeMenu);
    container.querySelectorAll<HTMLElement>("[data-menu]").forEach((button) => {
      const active = button.dataset.menu === next.activeMenu;
      button.setAttribute("aria-current", active ? "page" : "false");
      if (button.dataset.windowTab !== undefined) button.setAttribute("aria-selected", String(active));
    });
    const navigation = container.querySelector<HTMLElement>(".cp-navigation-surface");
    if (navigation) navigation.outerHTML = renderNavigationSurface(next);
    const labels = getWorkspaceLabels(next.locale);
    const navigationItem = getWorkspaceNavigation(next.activeMenu);
    const title = container.querySelector<HTMLElement>("[data-activity-header] .cp-p6-activity-heading strong");
    if (title) title.textContent = getWorkspaceNavigationLabel(navigationItem, next.locale);
    const kind = container.querySelector<HTMLElement>("[data-activity-header] .cp-p6-activity-heading span");
    if (kind) kind.textContent = next.activeMenu === "schedule" ? uiText(next.locale, "Activity workspace", "محیط کار فعالیت") : uiText(next.locale, "Workspace page", "صفحهٔ محیط کار");
    const stage = container.querySelector<HTMLElement>("#cp-p6-module-stage");
    if (stage) stage.outerHTML = renderP6ModuleStage(container, next, labels, options);
    refreshContextAddMenu(container, next, options);
    // TB-FUNC-02c: a window switch changes which commands the registry will accept at all
    // (`whenWindow`), so the rails must be repainted from the session a full render would build.
    // Before this, every icon the previous window refused - or allowed - stayed painted that way
    // until an unrelated rebuild happened to refresh it.
    refreshToolbarRailCommands(container, buildToolbarSession(next, options));
    container.querySelector<HTMLElement>("[data-nav-flyout]")?.setAttribute("hidden", "");
    const schedulingReference = container.querySelector<HTMLElement>("#cp-scheduling-reference");
    if (schedulingReference) schedulingReference.hidden = next.activeMenu !== "schedule";
    const details = container.querySelector<HTMLElement>("#cp-details");
    if (details) {
      const nextLayout: WorkspaceBottomLayout = next.activeMenu === "schedule" ? readWorkspaceBottomLayout(next, options.activityUsage) : "details";
      const nextMain = container.querySelector<HTMLElement>(".cp-main[data-details-split]");
      const nextVisible = bottomDetailsVisible(next, nextLayout);
      details.hidden = !nextVisible;
      details.dataset.bottomSurface = nextLayout;
      details.setAttribute("aria-labelledby", bottomLayoutHeading(nextLayout));
      if (nextMain) {
        nextMain.dataset.detailsCollapsed = nextVisible ? "false" : "true";
        nextMain.dataset.bottomLayout = nextLayout;
      }
      details.innerHTML = renderBottomPaneContent(next, labels, container, options);
      if (nextLayout === "details") options.enhanceActivityDetails?.(details, next);
    }
    return true;
  }
  if (wbsChanged) {
    container.querySelectorAll<HTMLElement>("[data-wbs-id]").forEach((button) => {
      const selected = button.dataset.wbsId === next.selectedWbsId;
      button.classList.toggle("is-selected", selected);
      button.setAttribute("aria-current", selected ? "true" : "false");
    });
    // Selection is incremental here, so the table row state must be refreshed
    // too; otherwise the row keeps the aria-selected value it was rendered with.
    container.querySelectorAll<HTMLElement>(".cp-wbs-row[data-wbs-id]").forEach((row) => {
      row.setAttribute("aria-selected", String(row.dataset.wbsId === next.selectedWbsId));
    });
    const wbsDetails = container.querySelector<HTMLElement>(".cp-wbs-details");
    if (wbsDetails) wbsDetails.outerHTML = renderWbsDetails(next, wbsDetailsTabByContainer.get(container) ?? "general");
    // The WBS window commands depend on the selected element, so the
    // incremental selection path must update them too instead of leaving the
    // disabled state from the initial paint.
    const hasSelection = Boolean(next.selectedWbsId);
    container.querySelectorAll<HTMLButtonElement>(".cp-wbs-window [data-wbs-cut], .cp-wbs-window [data-wbs-copy], .cp-wbs-window [data-wbs-delete]").forEach((button) => {
      button.disabled = !hasSelection;
    });
    const pasteButton = container.querySelector<HTMLButtonElement>(".cp-wbs-window [data-wbs-paste]");
    if (pasteButton) pasteButton.disabled = !hasSelection || !wbsClipboardByContainer.get(container);
    return true;
  }
  const nextSelectionSet = new Set(nextSelection);
  container.querySelectorAll<HTMLElement>("[data-activity-id]").forEach((row) => {
    const selected = nextSelectionSet.has(row.dataset.activityId ?? "");
    row.classList.toggle("is-selected", selected);
    row.setAttribute("aria-selected", selected ? "true" : "false");
    if (row.tagName === "TR" && next.selectedActivityId) {
      // Move the grid's single tab stop with the primary row so Tab and the
      // arrow keys agree after an incremental selection update.
      row.setAttribute("tabindex", row.dataset.activityId === next.selectedActivityId ? "0" : "-1");
    }
  });
  container.querySelectorAll<HTMLElement>("[data-gantt-activity-id]").forEach((row) => {
    const selected = nextSelectionSet.has(row.dataset.ganttActivityId ?? "");
    row.classList.toggle("is-selected", selected);
    row.setAttribute("aria-pressed", selected ? "true" : "false");
  });
  updateActivityScopeCounts(container, next, options, nextSelection);
  // Add Relationship depends on the selected activity, so the rail follows the
  // incremental selection instead of keeping its first-paint disabled state.
  refreshContextAddMenu(container, next, options);
  // TB-FUNC-02c: the same reason covers the tool rails, which the patch above never reached. Without
  // this the icon for a selection-dependent command - Dissolve, Link, Unlink, Edit Activity,
  // Predecessors, Successors, Trace Logic, Assign Resources - keeps the refusal of the paint that
  // preceded the click, so a qualifying row reads as "select an activity in the grid first".
  refreshToolbarRailCommands(container, buildToolbarSession(next, options));
  const details = container.querySelector<HTMLElement>("#cp-details");
  if (details) {
    const t = getWorkspaceLabels(next.locale);
    details.innerHTML = renderBottomPaneContent(next, t, container, options);
    options.enhanceActivityDetails?.(details, next);
  }
  return true;
}


export type ActivityContextCommand =
  | "details"
  | "add"
  | "link"
  | "columns"
  | "line-numbers"
  | "font-row"
  | "group-sort"
  | "filters"
  | "edit.export-excel"
  | "activity.assign-resources";

export type WorkspaceActivitySelection = {
  /** Ctrl/Cmd-click: toggle this row without clearing the others. */
  additive?: boolean;
  /** Shift-click: extend from the fixed anchor to this row. */
  range?: boolean;
  /** Displayed row order used to resolve a Shift-click range. */
  orderedIds?: readonly string[];
};

function activitySelectionRequest(
  container: HTMLElement,
  event: MouseEvent,
  selector: string,
  key: "activityId" | "ganttActivityId",
): WorkspaceActivitySelection | undefined {
  if (!event.ctrlKey && !event.metaKey && !event.shiftKey) return undefined;
  const orderedIds = [...container.querySelectorAll<HTMLElement>(selector)]
    .map((row) => row.dataset[key] ?? "")
    .filter((id) => id.length > 0);
  return { additive: event.ctrlKey || event.metaKey, range: event.shiftKey, orderedIds };
}

export type WorkspaceRendererOptions = {
  onMenuSelect?: (menu: WorkspaceState["activeMenu"]) => void;
  openWindows?: readonly WorkspaceState["activeMenu"][];
  /**
   * WS-011 — the tab-group arrangement the host holds for this project (Help v26 engineering-v26
   * pages.txt:1718-1769, printed page 7 of 93). Absent or untiled means the window area shows the one active
   * window, as before.
   */
  tabGroups?: TabGroupArrangement | null;
  /** Clicking a tab inside a group, or dragging one into another group, activates it. */
  onTabGroupSelect?: (menu: WorkspaceState["activeMenu"]) => void;
  /** A splitter bar finished its drag (or took a keyboard step) at `percent` of its pair. */
  onTabGroupResize?: (split: TabGroupSplitRef, percent: number) => void;
  /** The outline a dragged tab was released over: a new band, a new column, or another group. */
  onTabGroupDrop?: (menu: WorkspaceState["activeMenu"], target: "new-band" | "new-column" | "merge-into", bandId: string, groupId: string) => void;
  onWindowClose?: (menu: WorkspaceState["activeMenu"]) => void;
  /**
   * Tools > Disable Auto-Reorganization state for the main windows (Help v26 Ch.11 printed page 26 of
   * 31). Absent means the default: every repaint follows the group and sort criteria.
   */
  autoReorg?: AutoReorgController;
  /**
   * Stored Activity Layouts (project/user) offered by Help's "Copy From" in the Activity Network
   * Options dialog (Ch.7 :18819-18825); each layout's metadata carries its Activity Network settings.
   */
  loadNetworkCopySources?: () => Promise<NetworkCopySource[]>;
  onWbsSelect?: (wbsId: string) => void;
  onWbsCreate?: (input: { code: string; name: string; sequenceNumber: number; parentWbsId: string | null }) => void | Promise<void>;
  onWbsUpdate?: (wbsId: string, input: { code: string; name: string; sequenceNumber: number; status?: "planned" | "active" | "inactive" | "what_if"; percentCompleteTechnique?: "activities" | "milestones"; parentKind?: "project" | "wbs"; parentWbsId?: string | null }) => void | Promise<void>;
  onWbsMove?: (wbsId: string, direction: "up" | "down") => void | Promise<void>;
  onWbsCopy?: (wbsId: string, targetParentWbsId: string, rootCode: string) => void | Promise<void>;
  onWbsMilestonesUpdate?: (wbsId: string, milestones: readonly WorkspaceWbsMilestone[], expectedRevision: number) => void | Promise<void>;
  onWbsDelete?: (wbsId: string) => void | Promise<void>;
  onWbsReassignDelete?: (wbsId: string) => void | Promise<void>;
  /**
   * ADM-004o row 114 — Edit > User Preferences > Assistance > "Use New Resource Wizard", the activity
   * half (engineering:10940-10942). Absent or false keeps the flat form exactly as it was; true pages the
   * same controls through the guide. It changes how a row is added and nothing else.
   */
  useNewActivityWizard?: boolean;
  onActivityCreate?: (input: { activityId: string; name: string; durationValue: number; durationUnit: string; wbsId: string; activityType: string; status: string; statusCode: string; percentCompleteType: string; durationType: string; costAccountId: string | null; levelingPriority: string }) => void | Promise<void>;
  onActivityEdit?: (activityId: string) => void | Promise<void>;
  onRelationshipCreate?: (input: { predecessorId: string; successorId: string; type: WorkspaceRelationshipType; lagValue: string; lagUnit: string }) => void | Promise<void>;
  onRelationshipUpdate?: (relationshipId: string, recordRevision: number, input: { predecessorId: string; successorId: string; type: WorkspaceRelationshipType; lagValue: string; lagUnit: string }) => void | Promise<void>;
  onRelationshipDelete?: (relationshipId: string, recordRevision: number) => void | Promise<void>;
  /**
   * Help's Schedule Options field "Calendar for scheduling Relationship Lag"
   * (engineering pages.txt:32043-32048) applied to one relationship. The empty
   * option means no override, which is the state the project-wide field decides.
   */
  onRelationshipLagSave?: (relationshipId: string, draft: { option: string; calendarId: string; calendarVersion: string }) => void | Promise<void>;
  onRelationshipLagClear?: (relationshipId: string) => void | Promise<void>;
  onActivitySelect?: (activityId: string, selection?: WorkspaceActivitySelection) => void;
  onGanttActivitySelect?: (activityId: string, selection?: WorkspaceActivitySelection) => void;
  /**
   * Replaces the rendered Activity Details with the interactive Details
   * surface. Called only while the bottom pane actually shows Details, so the
   * enhancement can never overwrite Trace Logic or a hidden pane.
   */
  enhanceActivityDetails?: (host: HTMLElement, state: WorkspaceState) => void;
  /**
   * Persisted assignment periods the Activity Usage Profile/Spreadsheet
   * project. Missing means the authoritative read has not completed yet.
   */
  activityUsage?: ActivityUsageSource;
  /** Re-reads assignment periods from the resource read API. */
  onActivityUsageRefresh?: () => void;
  /** Financial-period Earned Value series for the Activity Usage Profile. */
  earnedValuePeriodSeries?: EarnedValuePeriodSeriesSource;
  /** Re-reads the financial-period series after its option is turned on. */
  onEarnedValuePeriodsRefresh?: () => void;
  /** Activity right-click commands that belong to the desktop shell. */
  onActivityContextCommand?: (command: ActivityContextCommand, activityId: string) => void;
  onGanttScaleChange?: (ganttScale: WorkspaceGanttScale) => void;
  /** Help's timescale drag: whole-day pan of the window and/or the visible-area multiplier. */
  onGanttAxisChange?: (patch: { ganttPanDays: number; ganttZoom: number }) => void;
  onGanttRelationshipsChange?: (visible: boolean) => void;
  /**
   * CB-69 - sets how many displayed-timescale increments the Progress Spotlight band spans, after the
   * operator drags (or arrows) its new-data-date edge. Help pages.txt:15110-15112.
   */
  onSpotlightSpanChange?: (span: number) => void;
  /** Persists one Gantt display toggle through the same layout presentation. */
  onGanttDisplayToggle?: (kind: "baseline" | "progress-line" | "data-date-line", visible: boolean) => void;
  onGanttCommand?: (command: "bars" | "font-row" | "user-preferences") => void;
  onProjectSettings?: () => void;
  /**
   * The File > Page Setup record. Its Options tab steers the print through the
   * stamps this render emits (Help pages.txt:33649-33682); the downloaded
   * report never carries those stamps and is unaffected by design.
   */
  pageSetup?: PageSetup;
  /** Authoritative metadata row of the open project, when the server returned it. */
  projectSummary?: ProjectSummary | null;
  /** Stored cost-account hierarchy of the open project. */
  costAccounts?: readonly { account_id: string; name: string }[];
  /** Projects the session may open, exactly as the session service listed them. */
  projects?: readonly ProjectSummary[];
  /**
   * Shared reference projects exposed by the separate shared list. They are
   * shown in the same register but marked, and opening one never adds a
   * personal project tab.
   */
  sharedProjects?: readonly ProjectSummary[];
  /** Switches the open project from the Projects window. */
  onProjectOpen?: (projectId: string) => void;
  /**
   * The Projects register's scenario commands (Help v26 p.19-24): Create
   * Reflection on a normal row, Preview Changes to Project on a what-if row.
   * main.ts owns the ScenarioClient, the merge dialog and the register
   * refresh; the view only classifies the row.
   */
  onScenarioContextCommand?: (command: ScenarioContextCommand, projectId: string) => void;
  /**
   * SC-41: the Projects register's own "Delete" row command (Help v26 p.24, Ch.12 "Delete
   * Projects"). It is separate from the scenario commands because the write is not a scenario
   * operation: main.ts confirms in the DOM, issues DELETE /api/projects/&lt;id&gt;, then repaints
   * the register and the source-link cells the deleted row leaves behind.
   */
  onProjectDelete?: (projectId: string) => void;
  /**
   * The service's answer for one register row (Help v26 pp.24-25, SC-12), read from the
   * cache main.ts keeps: which scenario entries are visible, which are disabled, and the
   * code the write would refuse with. Synchronous on purpose — building a context menu
   * cannot await — and one-directional: a cached answer can only take an entry away.
   */
  scenarioMenuState?: (projectId: string) => ScenarioMenuState | undefined;
  /**
   * The row's Source Project answer (Help v26 p.24, SC-13), read from the batch main.ts
   * prefetches for the visible page. One-directional like the menu answer: a row with no
   * cached link yet shows an empty field, never a guessed one, and the field is a label —
   * the product has no surface that writes the link from the register (DEC-014).
   */
  scenarioSourceLink?: (projectId: string) => ScenarioSourceLink | undefined;
  /** Ask main.ts to refresh that answer, because the row was just right-clicked. */
  onScenarioMenuProbe?: (projectId: string) => void;
  onActivityFilterChange?: (filterText: string) => void;
  /** Selects every activity in the current filter/search scope, not just painted rows. */
  onSelectAll?: () => void;
  onActivitySortChange?: (columnId: string | null) => void;
  /** Sets both the sort column and direction in one state transition. */
  onActivitySortSet?: (columnId: string, direction: "asc" | "desc") => void;
  onActivityGroupByChange?: (groupBy: "wbs" | "none") => void;
  /** Ordered group plan from the toolbar or the Group and Sort dialog. */
  onActivityGroupLevelsChange?: (levels: readonly WorkspaceActivityGroupLevel[]) => void;
  onActivitySortDirectionToggle?: () => void;
  onP6FieldAdd?: (fieldId: string) => void;
  /** Adds every available registry field in one layout transition. */
  onP6FieldAddMany?: (fieldIds: readonly string[]) => void;
  onP6FieldRemove?: (fieldId: string) => void;
  onP6FieldReorder?: (orderedFieldIds: readonly string[]) => void;
  onP6FieldWidthChange?: (fieldId: string, width: number) => void;
  onP6ColumnWidthsReset?: (widths: Readonly<Record<string, number>>) => void;
  onP6FieldVisibilityChange?: (fieldId: string, visible: boolean) => void;
  onP6FieldPresentationChange?: (fieldId: string, patch: { label?: string; alignment?: "start" | "center" | "end"; pinned?: boolean; frozen?: boolean }) => void;
  onP6LayoutUndo?: () => void;
  onP6LayoutRedo?: () => void;
  onP6LayoutRestore?: (revision: number) => void;
  layoutHistory?: {
    canUndo: boolean;
    canRedo: boolean;
    noticeKey?: "undone" | "redone" | "restored" | "empty" | "failed" | "conflict" | null;
    revisions?: readonly { revision: number; columnCount: number }[];
  };
  onRailAction?: (action: string) => void;
  /** Authenticated write capability for this project (planner/administrator). */
  canWrite?: boolean;
  /**
   * True while the desktop shell's activity clipboard holds rows for this project.
   * main.ts owns that clipboard (`activityClipboard`, written by edit.cut/edit.copy)
   * and already derives the shell's `caps.hasClipboard` from it; the context menu
   * reads the same fact instead of keeping a second clipboard, so Paste cannot be
   * enabled in one surface and grey in the other.
   */
  activityClipboard?: boolean;
  /**
   * Dispatches a stable desktop command id. The contextual rail uses the same
   * ids as the toolbar and application menu, never a second action handler.
   */
  onDesktopCommand?: (command: DesktopCommand) => void;
  /**
   * Opens a workspace window named by a toolbar/rail control. The desktop shell
   * handles its own window targets; this is the same activation for controls
   * that render outside the shell host.
   */
  onDesktopWindow?: (window: WorkspaceState["activeMenu"]) => void;
  presentation?: WorkspacePresentation;
  /** Authoritative project Data Date; null when the read model exposes none. */
  dataDate?: string | null;
  /**
   * The Admin Preferences General tab default activity duration, stored as
   * "<count><unit>" (ch. 12 printed p. 5). "" or an absent read leaves the Add
   * Activity form on its own starting value.
   */
  activityDurationDefault?: string;
  /** Persisted dual-rail toolbar configuration for the signed-in user. */
  toolbarConfig?: ToolbarWorkspaceConfig;
  /** Persists a toolbar customization and repaints the workspace. */
  onToolbarConfigChange?: (next: ToolbarWorkspaceConfig) => void;
  /** True only when the signed-in session can use administrator commands. */
  canAdminister?: boolean;
};

/**
 * Windows whose content is mounted imperatively by their own page module. The
 * page stamps each host with the project and locale it was rendered for, so a
 * rebuild can tell "same window, new formats" from "different context".
 */
const MOUNTED_REGISTER_PAGES = ["[data-resources-page]", "[data-assignments-page]"] as const;

/**
 * Containers that are in a repaint sequence. A preference apply repaints the
 * workspace, publishes the layout and repaints again with the saved revision, so
 * one identity change is not enough to describe "the user changed the display,
 * nothing else". While a sequence is open the rebuild keeps the mounted register
 * windows, and the caller closes it when its save settles.
 */
const workspaceRepaintSequence = new WeakMap<HTMLElement, number>();

/** Opens a repaint sequence and returns the single-use release for it. */
export function beginWorkspaceRepaint(container: HTMLElement): () => void {
  workspaceRepaintSequence.set(container, (workspaceRepaintSequence.get(container) ?? 0) + 1);
  let open = true;
  return () => {
    if (!open) return;
    open = false;
    const remaining = (workspaceRepaintSequence.get(container) ?? 1) - 1;
    if (remaining > 0) workspaceRepaintSequence.set(container, remaining);
    else workspaceRepaintSequence.delete(container);
  };
}

/** True while a repaint sequence is open on this container. */
export function isWorkspaceRepaint(container: HTMLElement): boolean {
  return (workspaceRepaintSequence.get(container) ?? 0) > 0;
}

export function renderMainWorkspace(container: HTMLElement, state: WorkspaceState, options: WorkspaceRendererOptions = {}): void {
  const previous = workspaceRenderRecords.get(container);
  // A presentation change means "the user changed how things are displayed" and
  // nothing else, and an open repaint sequence is the same event still publishing
  // its result. Those are the only renders allowed to reuse mounted windows.
  const presentationRepaint = Boolean(previous && (options.presentation !== previous.options.presentation || isWorkspaceRepaint(container)));
  // CB-61: an edit to the toolbars repaints too. The incremental path below patches the rows, the navigation
  // surface and the details pane and never rebuilds a rail, so a rename whose render also carried a selection
  // change wrote the new preference to storage and left the painted label behind - measured live in Actions run
  // 51092705228, where the storage write is recorded 53ms before the row patch while the rail node keeps its
  // pre-click stamp. Identity cannot be the test, because every render reads the preference back as a new
  // object, so the comparison runs over toolbarConfigSignature: what the rails are actually built from.
  const toolbarRepaint = Boolean(previous
    && options.toolbarConfig
    && toolbarConfigSignature(options.toolbarConfig) !== toolbarConfigSignature(previous.options.toolbarConfig));
  if (presentationRepaint || toolbarRepaint) {
    // Presentation changes repaint table classes and bar layers, which the
    // incremental selection path does not touch.
    workspaceRenderRecords.delete(container);
  } else if (
    previous
    // WS-011 — while either side of this render is tiled, the arrangement owns the whole window area, so
    // the single-node swaps below (one root stage, one details rail) cannot describe it. Tiled repaints.
    && !isTiledRender(options.tabGroups)
    && !isTiledRender(previous.options.tabGroups)
    && applyIncrementalWorkspaceUpdate(container, previous.state, state, options)
  ) {
    workspaceRenderRecords.set(container, { state, options });
    return;
  }
  const t = getWorkspaceLabels(state.locale);
  // V26 Defaults: the create form starts from the stored project values. The
  // ID is only a suggestion the user can edit; the server stores what is sent.
  const projectSummary = options.projectSummary;
  const projectDefaults = projectSummary && projectSummary.project_id === state.context.project_id
    ? {
        prefix: projectSummary.activity_id_prefix ?? "",
        suffix: projectSummary.activity_id_suffix ?? "",
        increment: projectSummary.activity_id_increment ?? 10,
        incrementActivityId: projectSummary.increment_activity_id === true,
      }
    : { prefix: "", suffix: "", increment: 10, incrementActivityId: false };
  const activityTypeValues = new Set(ACTIVITY_CREATE_FIELDS.activity_type.options.map((option) => option.value as string));
  const percentTypeValues = new Set(ACTIVITY_CREATE_FIELDS.percent_complete_type.options.map((option) => option.value as string));
  const durationTypeValues = new Set(ACTIVITY_CREATE_FIELDS.duration_type.options.map((option) => option.value as string));
  const storedActivityType = projectSummary?.default_activity_type ?? "";
  const storedPercentType = projectSummary?.default_percent_complete_type ?? "";
  const storedDurationType = projectSummary?.default_duration_type ?? "";
  const activityDefaults = {
    activityType: activityTypeValues.has(storedActivityType) ? storedActivityType : undefined,
    percentCompleteType: percentTypeValues.has(storedPercentType.toUpperCase()) ? storedPercentType.toUpperCase() : undefined,
    durationType: durationTypeValues.has(storedDurationType) ? storedDurationType : undefined,
  };
  // ch. 12 printed p. 5 types "a default activity duration for new activities
  // added in all projects" on the Admin Preferences General tab, so a new activity
  // starts from that stored value. Only days and hours are held here; anything the
  // Time Periods factors would have to convert keeps the form's own 1-day start
  // (Decision Register D-603).
  const durationDefault = activityDurationDefault(options.activityDurationDefault ?? "");
  const costAccounts = options.costAccounts ?? [];
  const storedCostAccountId = projectSummary?.default_cost_account_id ?? "";
  let costAccountOptions = [
    `<option value="">${escapeHtml(uiText(state.locale, "No cost account", "بدون حساب هزینه"))}</option>`,
    ...costAccounts.map((account) => `<option value="${escapeAttribute(account.account_id)}" ${account.account_id === storedCostAccountId ? "selected" : ""}>${escapeHtml(account.name ? `${account.account_id} — ${account.name}` : account.account_id)}</option>`),
  ].join("");
  if (storedCostAccountId && !costAccounts.some((account) => account.account_id === storedCostAccountId)) {
    costAccountOptions += `<option value="${escapeAttribute(storedCostAccountId)}" selected>${escapeHtml(storedCostAccountId)}</option>`;
  }
  const activityIdSuggestion = computeNextActivityId(
    state.activities.map((activity) => activity.id),
    projectDefaults,
    state.selectedActivityId,
  );
  const activityIdSuggestionHint = uiText(
    state.locale,
    "Suggested from the project defaults; edit it before saving.",
    "بر پایهٔ پیش‌فرض‌های پروژه پیشنهاد شده است؛ پیش از ذخیره می‌توانید آن را ویرایش کنید.",
  );
  /*
   * ADM-004o row 114 — the New Activity Wizard over this form (engineering:10940-10942: the box makes the
   * wizard display "each time you add an activity"). One set of controls, two presentations: the guide
   * decides which page shows them and never becomes a second writer - `onActivityCreate` stays the only
   * path that creates the row. The activity panel holds no draft of its own (the submit path reads the DOM
   * in `bindWorkspaceEvents`), so the guide pages the live form in place the way the register tabs do: no
   * re-render, nothing typed can be lost, and the current page rides on the form element.
   */
  const guidedActivity = options.useNewActivityWizard === true;
  const optional = guidedActivity ? "" : " required";
  const activityCreateControls: Record<string, string> = {
    activity_id: `<label>${escapeHtml(t.activityId)} <input name="activity_id"${optional} maxlength="80" autocomplete="off" value="${escapeAttribute(activityIdSuggestion)}"><small class="cp-form-hint" data-activity-id-suggestion>${escapeHtml(activityIdSuggestionHint)}</small></label>`,
    name: `<label>${escapeHtml(t.activityName)} <input name="name"${optional} maxlength="180" autocomplete="off"></label>`,
    duration_value: `<label>${escapeHtml(t.activityDuration)} <input name="duration_value" type="number" min="0" step="any" value="${escapeAttribute(durationDefault?.count ?? "1")}"${optional}></label>`,
    duration_unit: `<label>${escapeHtml(t.activityDurationUnit)} <select name="duration_unit"><option value="working-day"${durationDefault?.unit === "working-day" ? " selected" : ""}>${escapeHtml(t.workingDay)}</option><option value="working-hour"${durationDefault?.unit === "working-hour" ? " selected" : ""}>${escapeHtml(t.workingHour)}</option></select></label>`,
    wbs_id: `<label>${escapeHtml(t.activityWbs)} <select name="wbs_id"${optional}${state.wbsNodes.length ? "" : " disabled"}>${state.wbsNodes.map((node) => `<option value="${escapeAttribute(node.id)}" ${node.id === state.selectedWbsId ? "selected" : ""}>${escapeHtml(node.localCode)} — ${escapeHtml(node.name)}</option>`).join("")}</select></label>`,
    activity_type: `<label>${escapeHtml(getActivityCreateFieldLabel(state.locale, "activity_type"))} <select name="activity_type">${renderActivityCreateOptions(state.locale, "activity_type", activityDefaults.activityType)}</select></label>`,
    status: `<label>${escapeHtml(getActivityCreateFieldLabel(state.locale, "status"))} <select name="status">${renderActivityCreateOptions(state.locale, "status")}</select></label>`,
    status_code: `<label>${escapeHtml(getActivityCreateFieldLabel(state.locale, "status_code"))} <select name="status_code">${renderActivityCreateOptions(state.locale, "status_code")}</select></label>`,
    percent_complete_type: `<label>${escapeHtml(getActivityCreateFieldLabel(state.locale, "percent_complete_type"))} <select name="percent_complete_type">${renderActivityCreateOptions(state.locale, "percent_complete_type", activityDefaults.percentCompleteType)}</select></label>`,
    duration_type: `<label>${escapeHtml(getActivityCreateFieldLabel(state.locale, "duration_type"))} <select name="duration_type">${renderActivityCreateOptions(state.locale, "duration_type", activityDefaults.durationType)}</select></label>`,
    cost_account_id: `<label>${escapeHtml(uiText(state.locale, "Cost account", "حساب هزینه"))} <select name="cost_account_id">${costAccountOptions}</select></label>`,
    leveling_priority: `<label>${escapeHtml(getActivityCreateFieldLabel(state.locale, "leveling_priority"))} <select name="leveling_priority">${renderActivityCreateOptions(state.locale, "leveling_priority")}</select></label>`,
  };
  const activityCreateForm = (() => {
    const noWbs = state.wbsNodes.length ? "" : `<p class="cp-empty">${escapeHtml(t.noWbs)}</p>`;
    if (!guidedActivity) {
      // The order here is the order the flat form has always listed its controls, which is not the
      // order the guide pages them in; `workspace-create-wizard.test.ts` proves both lists hold the
      // same twelve names, so paging cannot drop a control from the form.
      const flatOrder = ["activity_id", "name", "duration_value", "duration_unit", "wbs_id", "activity_type", "status", "status_code", "percent_complete_type", "duration_type", "cost_account_id", "leveling_priority"];
      return `<form class="cp-activity-editor" data-activity-create-form>
              <h3>${escapeHtml(t.activityCreate)}</h3>
              ${flatOrder.map((name) => activityCreateControls[name]).join("\n              ")}
              <button type="submit" ${state.wbsNodes.length ? "" : "disabled"}>${escapeHtml(t.activityCreate)}</button>
              ${noWbs}
            </form>`;
    }
    const steps = createWizardSteps("activity");
    const panels = steps.map((step, index) => {
      const number = index + 1;
      return `<div ${createWizardPanelAttributes("activity", number)}${number === 1 ? "" : " hidden"}>
                ${step.fields.map((name) => activityCreateControls[name]).join("\n                ")}
              </div>`;
    }).join("\n              ");
    return `<form class="cp-activity-editor" data-activity-create-form data-activity-wizard="${CREATE_WIZARD_CONTRACT}" data-wizard-current="1">
              <div data-wizard-status="activity">${createWizardProgressMarkup("activity", 1, activityWizardTitle(state.locale, steps[0]), activityWizardChrome(state.locale))}</div>
              ${panels}
              <p class="cp-calendar-hint" data-activity-wizard-note role="alert" hidden></p>
              ${createWizardFooterMarkup("activity", activityWizardChrome(state.locale), 1, !state.wbsNodes.length)}
              ${noWbs}
            </form>`;
  })();
  const presentation = options.presentation ?? DEFAULT_PRESENTATION;
  const tablePresentation = presentation.table;
  const lineNumbers = tablePresentation.lineNumbers;
  const presentationVars = [
    `--cp-p6-font-family:${presentationFontFamily(tablePresentation.fontFamily)}`,
    `--cp-p6-font-size:${tablePresentation.fontSize}px`,
    `--cp-p6-text-color:${presentationColor(tablePresentation.textColor)}`,
    `--cp-p6-bg-color:${presentationColor(tablePresentation.backgroundColor)}`,
    `--cp-p6-row-height:${tablePresentation.rowHeight}px`,
  ].join(";");
  const filterApplication = applyActivityFilterState(
    state.activities,
    presentation.filters,
    state.wbsNodes,
    createActivityFilterDateContext(state.activities, options.dataDate ?? null),
  );
  const filteredActivities = applyAutoReorg(
    options.autoReorg,
    "schedule",
    filterAndSortActivities(
      filterApplication.activities,
      state.activityFilter,
      state.activitySort,
      state.activityGroupBy,
      state.wbsNodes,
      state.activitySortLevels,
      state.activityGroupLevels,
    ),
    (activity) => activity.id,
  );
  // An active filter always reveals matching descendants; collapse is a view
  // preference for browsing the unfiltered schedule, never a way to hide hits.
  const collapsedWbsIds = state.activityFilter.trim() || filterApplication.filters.length
    ? new Set<string>()
    : getCollapsedWbsIds(state.context.project_id);
  const displayRows = buildWorkspaceDisplayRows(
    filteredActivities,
    state.wbsNodes,
    state.activityGroupBy,
    collapsedWbsIds,
    state.activityGroupLevels,
    state.locale,
  );
  const visibleActivityIds = displayRows.flatMap((row) => (row.kind === "activity" ? [row.activity.id] : []));
  // Help :19685-19688: the top-layout spreadsheet mirrors exactly this order, so a usage repaint
  // (field, option or scope change) can re-derive it without a full workspace render.
  usageTopPaneOrders.set(container, visibleActivityIds);
  const activityCounts = computeActivityCounts({
    activities: state.activities,
    filterMatchedIds: filterApplication.matchedIds,
    scopeActivities: filteredActivities,
    visibleIds: visibleActivityIds,
    selectedIds: selectedActivityIdList(state),
  });
  const groupRows = displayRows.filter(isWorkspaceBandRow);
  const treeColumnId = state.columns.find((column) => column.id === "activity_id" || column.id === "activity.id")?.id
    ?? state.columns.find((column) => column.id === "activity_name" || column.id === "activity.name")?.id
    ?? state.columns[0]?.id
    ?? null;
  // The time axis is anchored to every filter-matched activity, so collapsing a
  // branch never rescales the bars that remain visible.
  const scale = createGanttScale(filteredActivities);
  let stickyOffsets = workspaceStickyOffsetsCache.get(state.columns);
  if (!stickyOffsets) {
    const nextStickyOffsets = new Map<string, number>();
    let stickyOffset = 0;
    for (const column of state.columns) {
      if (column.pinned || column.frozen) {
        nextStickyOffsets.set(column.id, stickyOffset);
        stickyOffset += column.width;
      }
    }
    stickyOffsets = nextStickyOffsets;
    workspaceStickyOffsetsCache.set(state.columns, stickyOffsets);
  }
  // The P6 grid uses a fixed table layout so the persisted column widths are
  // honoured exactly; long values and headers are clipped instead of widening
  // the table and pushing the required columns out of the initial view. The
  // predecessor and row-action helpers stay in the DOM but are hidden by the
  // reference stylesheet, so they must not widen the table either.
  const activityTableWidth =
    state.columns.reduce((total, column) => total + column.width, 0) + (lineNumbers ? 40 : 0);
  // CB-31 — the Options tab's print choices become render-time stamps and
  // nothing else: pageSetupCss stays byte-identical, so the downloaded report
  // (whose generated DOM never carries these stamps) is untouched by design.
  // Help pages.txt:33649-33682. These three are declared before the row render
  // below because the group rows carry the break stamp.
  const pageSetupOptions = options.pageSetup?.options;
  const printMarks = resolvePageSetupPrint(pageSetupOptions);
  const printGroupBreak = Boolean(pageSetupOptions?.breakPageEveryGroup);
  // All Columns' registry-minus-chosen cells, and the Timescale Start/Finish window the
  // printed axis carries (`:33650-33651`, `:33654-33658`); the named kinds resolve
  // against the scheduled data the state holds, never against a guess.
  const printColumns = printMarks.allColumns
    ? printColumnsFor(state)
    : { columns: state.columns as readonly WorkspaceColumn[], printOnlyIds: new Set<string>() };
  let projectStartMs = Number.POSITIVE_INFINITY;
  let projectFinishMs = Number.NEGATIVE_INFINITY;
  for (const activity of state.activities) {
    const startMs = activity.gantt ? Date.parse(activity.gantt.start) : Number.NaN;
    const finishMs = activity.gantt ? Date.parse(activity.gantt.finish) : Number.NaN;
    if (Number.isFinite(startMs) && startMs < projectStartMs) projectStartMs = startMs;
    if (Number.isFinite(finishMs) && finishMs > projectFinishMs) projectFinishMs = finishMs;
  }
  const dataDateMs = options.dataDate ? Date.parse(options.dataDate) : Number.NaN;
  const timescaleWindow = resolvePageSetupTimescaleWindow(pageSetupOptions, {
    projectStartMs: Number.isFinite(projectStartMs) ? projectStartMs : null,
    projectFinishMs: Number.isFinite(projectFinishMs) ? projectFinishMs : null,
    dataDateMs: Number.isFinite(dataDateMs) ? dataDateMs : null,
  });
  const treeGuides = buildWbsTreeGuides(displayRows);
  let activityLineNumber = 0;
  // Roving tabindex: the activity rows share one Tab stop, and the primary
  // row (or the first activity when nothing is selected yet) receives it.
  const tabbableRowId = state.selectedActivityId
    ?? displayRows.find((row) => row.kind === "activity")?.activity.id
    ?? null;
  const activityRowMarkup = displayRows.map((row, index) => {
    if (row.kind === "wbs") return renderWbsGroupRow(row, state, stickyOffsets, presentation, t, treeGuides[index], printGroupBreak, printColumns);
    if (row.kind === "fieldGroup") return renderFieldGroupRow(row, state, stickyOffsets, presentation, t, treeGuides[index], printGroupBreak, printColumns);
    activityLineNumber += 1;
    return renderActivityRow(row.activity, state, stickyOffsets, presentation, activityLineNumber, row.depth, treeColumnId, treeGuides[index], row.activity.id === tabbableRowId, printColumns);
  }).join("");

  const rail = {
    menu: uiText(state.locale, "Workspace menu", "منوی محیط کار"),
    projects: uiText(state.locale, "Projects", "پروژه‌ها"),
    eps: uiText(state.locale, "EPS / Portfolio", "EPS / سبد پروژه"),
    wbs: uiText(state.locale, "WBS", "ساختار شکست"),
    activities: uiText(state.locale, "Activities", "فعالیت‌ها"),
    resources: uiText(state.locale, "Resources", "منابع"),
    assignments: uiText(state.locale, "Resource assignments", "تخصیص منابع"),
    reports: uiText(state.locale, "Reports", "گزارش‌ها"),
    documents: uiText(state.locale, "Documents", "اسناد"),
    expenses: uiText(state.locale, "Expenses", "هزینه‌ها"),
    risks: uiText(state.locale, "Risks", "ریسک‌ها"),
    issues: uiText(state.locale, "Issues", "مسائل"),
    forms: uiText(state.locale, "Forms", "فرم‌ها"),
    settings: uiText(state.locale, "Settings", "تنظیمات"),
    tools: uiText(state.locale, "Tools", "ابزارها"),
    comments: uiText(state.locale, "Comments", "یادداشت‌ها"),
    notes: uiText(state.locale, "Notebook", "دفترچه"),
    attachments: uiText(state.locale, "Attachments", "پیوست‌ها"),
    close: uiText(state.locale, "Close", "بستن"),
    columns: uiText(state.locale, "Columns", "ستون‌ها"),
    bars: uiText(state.locale, "Bars", "میله‌ها"),
    openTools: uiText(state.locale, "Open workspace tools", "بازکردن ابزارهای محیط کار"),
    showDetails: uiText(state.locale, "Show details", "نمایش جزئیات"),
    activityWorkspace: uiText(state.locale, "Activity workspace", "محیط کار فعالیت"),
    moduleWorkspace: uiText(state.locale, "Workspace page", "صفحهٔ محیط کار"),
    dataDate: uiText(state.locale, "Data date", "تاریخ داده"),
    filter: uiText(state.locale, "Filter", "پالایه"),
    layout: uiText(state.locale, "Layout", "چیدمان"),
    noDataDate: uiText(state.locale, "Not provided", "ارائه نشده"),
  };
  // One shared window→glyph table, so the rail, the flyout and the desktop
  // shell can never show two different shapes for the same destination.
  const railMenuIcons = WORKSPACE_WINDOW_ICONS;
  const appliedFilterName = filterApplication.filters.map((filter) => filter.name).join(" + ");
  const activeFilterName = appliedFilterName
    ? state.activityFilter.trim()
      ? `${appliedFilterName} · ${state.activityFilter.trim()}`
      : appliedFilterName
    : "";
  const highlightOnly = filterApplication.highlight;
  const activityFilterLabel = activeFilterName
    ? highlightOnly
      ? uiText(state.locale, `${activeFilterName} (highlighted)`, `${activeFilterName} (برجسته‌شده)`)
      : activeFilterName
    : uiText(state.locale, "All Activities", "همهٔ فعالیت‌ها");
  const activeFilterTitle = filterApplication.filters
    .map((filter) => describeActivityFilter(filter, state.locale))
    .join(" | ");
  const tableSplitKey = splitStorageKey("table-gantt", state);
  const detailsSplitKey = splitStorageKey("details", state);
  const tableSplit = Math.min(MAX_TABLE_SPLIT, Math.max(MIN_TABLE_SPLIT, readStoredSplit(tableSplitKey, DEFAULT_TABLE_SPLIT)));
  const detailsSplit = Math.min(MAX_DETAILS_SPLIT, Math.max(MIN_DETAILS_SPLIT, readStoredSplit(detailsSplitKey, DEFAULT_DETAILS_SPLIT)));
  const topLayout: WorkspaceTopLayout = state.activeMenu === "schedule" ? readWorkspaceTopLayout(state, options.activityUsage) : "table-gantt";
  const bottomLayout: WorkspaceBottomLayout = state.activeMenu === "schedule" ? readWorkspaceBottomLayout(state, options.activityUsage) : "details";
  const detailsVisible = bottomDetailsVisible(state, bottomLayout);
  // The session list already carries the authoritative name, so the title bar
  // keeps it on first paint instead of flashing the id until the record loads.
  const headerProject =
    options.projectSummary && options.projectSummary.project_id === state.context.project_id
      ? options.projectSummary
      : options.projects?.find((project) => project.project_id === state.context.project_id) ?? null;
  const headerProjectLabel = headerProject?.name || state.context.project_id;
  const addCommands = contextAddCommands(contextAddState(state, options));
  // CB-69 — Help measures the spotlight from two facts the user is already looking at: the stored
  // Data Date and "the date interval you are showing for the timescale" (engineering
  // pages.txt:15046-15048), widened by whole increments when the data date line is dragged
  // (:15110-15112). The band is therefore derived on every render rather than stored, so it walks
  // with the data date and the scale instead of ageing behind them. It is computed whether or not
  // the feature is on: the rail needs to know a band *could* be painted before it lets the user
  // switch it on, and only the chart consults `progressSpotlight`.
  const spotlightBand = spotlightWindow(options.dataDate ?? null, state.ganttScale, state.spotlightSpan);
  // Both rails are driven by one command registry and one persisted
  // configuration. The old hard-coded icon map is gone: every destination and
  // action below arrives through the registry, so customization can move,
  // hide, reorder and dock any of them. The session is built by the same
  // function the incremental repaint calls (TB-FUNC-02c), so the two paths
  // cannot state two different sets of capabilities for one screen.
  const toolbarRails = renderToolbarRails(container, buildToolbarSession(state, options));

  /*
   * A preference apply is a repaint, not a page reload. The register windows keep
   * their browse state in the mounted DOM node — the rows the page module
   * fetched, the selected record, the open tab — and a presentation change
   * deliberately takes the rebuild path because the incremental update does not
   * touch table classes. Reattaching the same nodes lets each window's own
   * refresher reformat what is already on screen instead of reloading the window
   * under the user. Only a presentation repaint may do this: a rebuild for any
   * other reason has to remount so the page re-reads its service, and a node
   * stamped for another project or locale is dropped for the same reason.
   */
  const preservedPages: { selector: string; node: HTMLElement }[] = presentationRepaint
    ? MOUNTED_REGISTER_PAGES.flatMap((selector) => {
      const node = container.querySelector?.<HTMLElement>(selector) ?? null;
      return node ? [{ selector: selector as string, node }] : [];
    })
    : [];
  let pageFocus: Element | null = null;
  if (typeof document !== "undefined" && document.activeElement) {
    const active = document.activeElement;
    if (preservedPages.some((page) => page.node.contains(active))) pageFocus = active;
  }

  // CB-31, continued: the bottom pane's surface key and the two root stamps.
  const bottomPrintKey: PageSetupPrintKey | null =
    bottomLayout === "trace-logic" ? "traceLogic"
      : bottomLayout === "usage-profile" ? "profile"
        : bottomLayout === "usage-spreadsheet" ? "spreadsheet"
          : null;
  // The root lookup and its writes are best-effort exactly the way the preserve
  // pass above is (`querySelector?.`): a bare container that is not an element
  // simply carries no root stamps. The real shell is always #workspace.
  const workspaceRoot = container.closest?.<HTMLElement>("#workspace")
    ?? (container.id === "workspace" ? container : null);
  if (workspaceRoot) {
    // Grid Lines (`:33663`) and Break Page Every Group (`:33680-33681`) stamp
    // the workspace root, which survives innerHTML re-renders - set or clear
    // every render so a cleared Options tab cannot leave a stale stamp behind.
    if (printMarks.gridLines) workspaceRoot.removeAttribute?.("data-cubi-print-grid");
    else workspaceRoot.setAttribute?.("data-cubi-print-grid", "off");
    if (printGroupBreak) workspaceRoot.setAttribute?.("data-cubi-print-break-groups", "");
    else workspaceRoot.removeAttribute?.("data-cubi-print-break-groups");
  }

  // WS-011 — the tiling plane reads the arrangement the host holds. `null`, or an arrangement that is
  // one band with one group, is the untiled workspace this render has always produced.
  const tabGroups = options.tabGroups ?? null;
  const tiledGroups = tabGroups && isTabGroupTiled(tabGroups) ? tabGroups : null;

  /**
   * WS-011 — the Activities window's body, lifted out of the primary area so a tab-group pane can host
   * exactly what the untiled workspace paints. The untiled render calls it once, in the same spot, so its
   * output is unchanged; a tiled render calls it only for the group whose active tab is Activities.
   */
  const scheduleRegionMarkup = (): string => `<div class="cp-layout-selector-host" data-layout-selector-host data-workspace-menu="schedule" role="region" aria-label="${escapeAttribute(uiText(state.locale, "Activities layout", "چیدمان فعالیت‌ها"))}"></div>
              <section class="cp-p6-split" data-panel-split data-top-layout="${topLayout}" data-split-key="${escapeAttribute(tableSplitKey)}" data-workspace-menu="schedule" style="--cp-split-table:${tableSplit.toFixed(2)}%">
                <section id="cp-activity-grid" class="cp-panel cp-grid" ${!state.visiblePanels.activity_grid ? "hidden" : ""}${printMarks.activityTable ? "" : " data-print-include=\"off\""} data-workspace-menu="schedule" tabindex="-1">
                  <div class="cp-p6-grid-head">
                    <h2>${escapeHtml(t.activities)}</h2>
                    <div class="cp-p6-grid-actions" role="group" aria-label="${escapeAttribute(uiText(state.locale, "Activities toolbar", "نوار ابزار فعالیت‌ها"))}">
                      <button type="button" data-activity-create-open title="${escapeAttribute(t.activityCreate)}" aria-label="${escapeAttribute(t.activityCreate)}">${workspaceIcon("plus")}</button>
                      <button type="button" data-columns-open title="${escapeAttribute(ACTIVITY_CONTEXT_LABELS.columns.en)}" aria-label="${escapeAttribute(uiText(state.locale, "Columns", "ستون‌ها"))}">${workspaceIcon("columns")}</button>
                      <button type="button" data-rail-action="wbs" title="${escapeAttribute(uiText(state.locale, "WBS", "ساختار شکست"))}" aria-label="${escapeAttribute(uiText(state.locale, "WBS", "ساختار شکست"))}">${workspaceIcon("wbs")}</button>
                      <button type="button" data-layout-options-open title="${escapeAttribute(uiText(state.locale, "Layout Options", "گزینه‌های چیدمان"))}" aria-label="${escapeAttribute(uiText(state.locale, "Layout Options", "گزینه‌های چیدمان"))}">${workspaceIcon("settings")}</button>
                      <span class="cp-action-separator" role="separator" aria-orientation="vertical"></span>
                      <button type="button" data-reset-table-split title="${escapeAttribute(uiText(state.locale, "Restore the default table / Gantt width split", "بازگردانی تقسیم پیش‌فرض عرض جدول و گانت"))}" aria-label="${escapeAttribute(uiText(state.locale, "Reset table split", "بازنشانی تقسیم جدول"))}">${workspaceIcon("resetTableSplit")}</button>
                      <button type="button" data-reset-details-split title="${escapeAttribute(uiText(state.locale, "Restore the default 70/30 activity / details height split", "بازگردانی تقسیم ارتفاع پیش‌فرض ۷۰/۳۰ فعالیت و جزئیات"))}" aria-label="${escapeAttribute(uiText(state.locale, "Reset details split", "بازنشانی تقسیم جزئیات"))}">${workspaceIcon("resetDetailsSplit")}</button>
                      <button type="button" data-reset-column-widths title="${escapeAttribute(uiText(state.locale, "Restore the saved column widths", "بازگردانی عرض‌های ذخیره‌شدهٔ ستون‌ها"))}" aria-label="${escapeAttribute(uiText(state.locale, "Reset column widths", "بازنشانی عرض ستون‌ها"))}">${workspaceIcon("resetColumns")}</button>
                    </div>
                  </div>
                  ${renderActivityFilterSort(state, activityCounts, t, groupRows.length, {
                    filterIds: filterApplication.filters.map((filter) => filter.id).join(","),
                    mode: filterApplication.highlight ? "highlight" : "replace",
                    title: activeFilterTitle,
                    stateLabel: activityFilterLabel,
                  })}
                  ${renderActivityExportDialog(activityCounts, t, state)}
                  <div class="cp-table-wrap">
                    <table role="grid" aria-label="${escapeAttribute(t.activities)}" aria-multiselectable="true" style="width:${activityTableWidth}px">
                      <thead><tr role="row">${lineNumbers ? `<th role="columnheader" scope="col" class="cp-p6-line-number">#</th>` : ""}${printColumns.columns.map((column) => `<th role="columnheader" scope="col" tabindex="-1" data-column-id="${escapeAttribute(column.id)}" data-column-type="${column.dataType}" data-column-alignment="${column.alignment}" data-column-pinned="${column.pinned}" data-column-frozen="${column.frozen}" class="cp-p6-column${printColumns.printOnlyIds.has(column.id) ? " cp-print-only-column" : ""}${column.pinned ? " is-pinned" : ""}${column.frozen ? " is-frozen" : ""}" style="width:${column.width}px;text-align:${column.alignment}${stickyOffsets.has(column.id) ? `;--cp-p6-sticky-offset:${stickyOffsets.get(column.id)}px` : ""}"><span class="cp-p6-column-label">${escapeHtml(localizeWorkspaceLabel(state.locale, activeIndustryLabel(column.label)))}${column.formula ? `<span aria-label="${escapeAttribute(t.formulaColumn)}">ƒx</span>` : ""}</span><span class="cp-p6-column-resize" data-column-resize="${escapeAttribute(column.id)}" role="separator" aria-orientation="vertical" aria-label="${escapeAttribute(uiText(state.locale, `Resize ${localizeWorkspaceLabel(state.locale, activeIndustryLabel(column.label))} column`, `تغییر عرض ستون ${localizeWorkspaceLabel(state.locale, activeIndustryLabel(column.label))}`))}" aria-valuemin="${MIN_COLUMN_WIDTH}" aria-valuemax="${MAX_COLUMN_WIDTH}" aria-valuenow="${column.width}" tabindex="0" data-resize-handle="column"></span></th>`).join("")}<th role="columnheader" scope="col" class="cp-logic-column">${escapeHtml(t.predecessorsColumn)}</th><th role="columnheader" scope="col" class="cp-actions-column"></th></tr></thead>
                      <tbody>${displayRows.length ? activityRowMarkup : `<tr role="row"><td role="gridcell" colspan="${Math.max(1, printColumns.columns.length + 2 + (lineNumbers ? 1 : 0))}">${escapeHtml(state.activities.length ? t.noMatchingActivities : t.noActivities)}</td></tr>`}</tbody>
                    </table>
                  </div>
                </section>
                ${topLayout === "table-only" ? "" : `<div class="cp-p6-splitter" data-panel-splitter role="separator" aria-orientation="vertical" tabindex="0" aria-label="${escapeAttribute(topLayout === "activity-network" ? uiText(state.locale, "Resize table and Activity Network", "تغییر اندازهٔ جدول و شبکهٔ فعالیت‌ها") : topLayout === "activity-usage-spreadsheet" ? uiText(state.locale, "Resize table and Activity Usage Spreadsheet", "تغییر اندازهٔ جدول و صفحه‌گستردهٔ مصرف فعالیت") : uiText(state.locale, "Resize table and Gantt", "تغییر اندازهٔ جدول و گانت"))}" aria-valuemin="${MIN_TABLE_SPLIT}" aria-valuemax="${MAX_TABLE_SPLIT}" aria-valuenow="${tableSplit.toFixed(0)}" data-resize-handle="table-gantt"><span></span></div>
                ${topLayout === "activity-network"
                  ? renderActivityNetwork(state.activities, state.relationships, state.locale, state.selectedActivityId, readNetworkZoom(networkZoomStorageKey(state)), networkZoomStorageKey(state), buildNetworkRenderOptions(state, options).render)
                  : topLayout === "activity-usage-spreadsheet"
                    ? renderTopUsageSpreadsheet(state, options, visibleActivityIds, printMarks)
                    : `<section id="cp-gantt" class="cp-panel cp-gantt" ${!state.visiblePanels.gantt ? "hidden" : ""}${printMarks.ganttChart ? "" : " data-print-include=\"off\""} data-workspace-menu="schedule" tabindex="-1">
                  <div class="cp-p6-gantt-head">
                    <h2>${escapeHtml(t.gantt)}</h2>
                  </div>
                  ${renderGantt(displayRows, state.relationships, state.ganttScale, state.calendarMode, scale, t, state.selectedActivityId, state.showGanttRelationships, presentation, state.locale, options.dataDate ?? null, state.projectCalendar, selectedActivityIdList(state), printGroupBreak, timescaleWindow, state.ganttPanDays, state.ganttZoom, state.progressSpotlight ? spotlightBand : null)}
                </section>`}`}
              </section>`;

  container.innerHTML = `
    <section class="cp-workspace cp-p6-workspace" dir="${state.direction}" data-project="${escapeAttribute(state.context.project_id)}" data-active-menu="${state.activeMenu}"${tiledGroups ? ' data-tabgroups="tiled"' : ""} data-table-row-mode="${tablePresentation.rowHeightMode}" data-show-icons="${tablePresentation.showIcons}" data-line-numbers="${lineNumbers}" style="${escapeAttribute(presentationVars)}">
      <header class="cp-header">
        <div class="cp-brand"><img class="cp-brand-logo" src="${escapeAttribute(cubiPlatformLogoUrl())}" width="1536" height="664" alt="CUBI Platform" /></div>
        <div class="cp-project" data-project-id="${escapeAttribute(state.context.project_id)}" title="${escapeAttribute(state.context.project_id)}">${escapeHtml(headerProjectLabel)}</div>
        <div class="cp-revision">${escapeHtml(t.revision)} R${state.context.revision}</div>
        <button type="button" id="cp-project-settings-open" class="cp-project-settings-open" data-project-settings aria-label="${escapeAttribute(t.projectSettings)}">${escapeHtml(t.projectSettings)}</button>
      </header>
      <div class="cp-p6-shell" data-left-tools="${toolbarRails.leftWide ? "wide" : "icon"}" data-right-tools="${toolbarRails.rightWide ? "wide" : "icon"}">
        <nav class="cp-menu cp-p6-rail cp-navigation-tree cp-tool-rail" data-tool-rail="left" aria-label="${escapeAttribute(uiText(state.locale, "Left tool rail", "ریل ابزار چپ"))}">
          ${toolbarRails.left}
        </nav>
        <div class="cp-p6-body">
          ${state.activeMenu === "schedule" ? renderLayoutOptionsDialog(state, t, options) : ""}
          <main class="cp-main" data-details-split data-bottom-layout="${bottomLayout}" data-details-collapsed="${detailsVisible ? "false" : "true"}" style="--cp-split-primary:${detailsSplit.toFixed(2)}%;--cp-split-details:${detailsSplit.toFixed(2)}%">
            <div class="cp-p6-primary">
              ${toolbarRails.floating}
              ${tiledGroups
                ? renderTabGroupHost(container, state, t, options, tiledGroups, scheduleRegionMarkup)
                : `${scheduleRegionMarkup()}
              ${renderP6ModuleStage(container, state, t, options)}`}
            </div>
            <div class="cp-details-splitter" data-details-splitter data-split-key="${escapeAttribute(detailsSplitKey)}" role="separator" aria-orientation="horizontal" tabindex="0" aria-label="${escapeAttribute(uiText(state.locale, "Resize activity area and details", "تغییر اندازهٔ ناحیهٔ فعالیت و جزئیات"))}" aria-valuemin="${MIN_DETAILS_SPLIT}" aria-valuemax="${MAX_DETAILS_SPLIT}" aria-valuenow="${detailsSplit.toFixed(0)}" data-resize-handle="details"><span></span></div>
            <aside id="cp-details" class="cp-panel cp-details" ${detailsVisible ? "" : "hidden"}${bottomPrintKey && !printMarks[bottomPrintKey] ? " data-print-include=\"off\"" : ""}${topLayout === "activity-network" && bottomLayout === "trace-logic" ? " data-print-break-before=\"page\"" : ""} data-bottom-surface="${bottomLayout}" data-workspace-menu="project schedule progress resources cost documents reports control settings" aria-labelledby="${bottomLayoutHeading(bottomLayout)}">${renderBottomPaneContent(state, t, container, options)}</aside>
          </main>
          <div class="cp-p6-drawer cp-p6-wbs-drawer" data-wbs-drawer hidden aria-label="${escapeAttribute(t.wbs)}">
            <div class="cp-p6-drawer-head"><strong>${escapeHtml(t.wbs)}</strong><button type="button" data-wbs-drawer-close title="${escapeAttribute(rail.close)}" aria-label="${escapeAttribute(rail.close)}">${workspaceIcon("close")}</button></div>
            <aside id="cp-project-wbs" class="cp-panel cp-wbs" ${!state.visiblePanels.project_wbs ? "hidden" : ""} data-workspace-menu="project schedule" aria-label="${escapeAttribute(t.wbs)}">
              <h2>${escapeHtml(t.wbs)}</h2>
              ${renderWbsTable(state.wbsNodes, state.activities, state.selectedWbsId, state.locale, t)}
              ${renderWbsDetails(state, "general")}
              <form class="cp-wbs-editor" data-wbs-create-form>
                <h3>${escapeHtml(t.wbsCreate)}</h3>
                <label>${escapeHtml(t.wbsCode)} <input name="code" required maxlength="80" autocomplete="off"></label>
                <label>${escapeHtml(t.wbsName)} <input name="name" required maxlength="180" autocomplete="off"></label>
                <label>${escapeHtml(t.wbsParent)}
                  <select name="parent_wbs_id" required>
                    ${state.wbsNodes.length ? state.wbsNodes.map((node) => `<option value="${escapeAttribute(node.id)}" ${node.id === (state.selectedWbsId ?? state.wbsNodes.find((item) => item.parentKind === "project")?.id) ? "selected" : ""}>${escapeHtml(node.localCode)} — ${escapeHtml(node.name)}</option>`).join("") : `<option value="__project__" selected>${escapeHtml(t.wbsProjectRoot)}</option>`}
                  </select>
                </label>
                <label>${escapeHtml(t.wbsSequence)} <input name="sequence_number" type="number" min="0" step="1" value="0" required></label>
                <button type="submit">${escapeHtml(t.wbsCreate)}</button>
              </form>
              ${state.selectedWbsId ? (() => {
                const selected = state.wbsNodes.find((node) => node.id === state.selectedWbsId);
                if (!selected) return "";
                return `<form class="cp-wbs-editor" data-wbs-edit-form="${escapeAttribute(selected.id)}">
                  <h3>${escapeHtml(t.wbsEdit)}</h3>
                  <label>${escapeHtml(t.wbsCode)} <input name="code" required maxlength="80" value="${escapeAttribute(selected.localCode)}"></label>
                  <label>${escapeHtml(t.wbsName)} <input name="name" required maxlength="180" value="${escapeAttribute(selected.name)}"></label>
                  <label>${escapeHtml(uiText(state.locale, "Status", "وضعیت"))}
                    <select name="status">
                      ${(["planned", "active", "inactive", "what_if"] as const).map((status) => `<option value="${status}" ${(selected.status ?? "planned") === status ? "selected" : ""}>${escapeHtml(wbsStatusLabel(state.locale, status))}</option>`).join("")}
                    </select>
                  </label>
                  <label>${escapeHtml(uiText(state.locale, "Percent complete technique", "روش درصد تکمیل"))}
                    <select name="percent_complete_technique">
                      ${(["activities", "milestones"] as const).map((technique) => `<option value="${technique}" ${(selected.percentCompleteTechnique ?? "activities") === technique ? "selected" : ""}>${escapeHtml(wbsTechniqueLabel(state.locale, technique))}</option>`).join("")}
                    </select>
                  </label>
                  <label>${escapeHtml(t.wbsSequence)} <input name="sequence_number" type="number" min="0" step="1" value="${selected.sequenceNumber}" required></label>
                  <button type="submit">${escapeHtml(t.wbsSave)}</button>
                  <button type="button" data-wbs-delete>${escapeHtml(t.wbsDelete)}</button>
                </form>`;
              })() : `<p class="cp-empty">${escapeHtml(t.wbsSelectPrompt)}</p>`}
              <div class="cp-wbs-delete-guidance" data-wbs-delete-guidance role="note" hidden>
                <p data-wbs-delete-guidance-text></p>
                <button type="button" data-wbs-delete-reassign hidden>${escapeHtml(t.wbsReassignDelete)}</button>
              </div>
            </aside>
          </div>
        </div>
        <aside class="cp-comments-dock-rail cp-context-command-rail cp-tool-rail" data-tool-rail="right" aria-label="${escapeAttribute(uiText(state.locale, "Right tool rail", "ریل ابزار راست"))}">
          ${renderContextAddMenu(addCommands, state)}
          ${toolbarRails.right}
        </aside>
      </div>
      <div class="cp-p6-flyout" data-nav-flyout hidden>${renderFullNavigationMenu(state, railMenuIcons)}${renderNavigationSurface(state)}</div>
      <div class="cp-p6-drawer cp-p6-tools-drawer" data-tools-drawer hidden aria-label="${escapeAttribute(rail.tools)}">
        <div class="cp-p6-drawer-head"><strong>${escapeHtml(rail.tools)}</strong><button type="button" data-tools-close title="${escapeAttribute(rail.close)}" aria-label="${escapeAttribute(rail.close)}">${workspaceIcon("close")}</button></div>
        <div class="cp-p6-tool-scroll">
          ${renderP6FieldChooser(state, options.layoutHistory)}
          <section class="cp-panel cp-p6-tool-panel" aria-label="${escapeAttribute(t.activityCreate)}">
            <h2>${escapeHtml(t.activityCreate)}</h2>
            ${activityCreateForm}
          </section>
          ${renderSmartGuide(state.smartGuide, t.smartGuide, t)}
          ${renderControlSummary(state.controlSummary, t.controlSummary, t.metrics, t.findings)}
          ${renderSiteDailyLogs(state.siteDailyLogs, t.siteLogs)}
          ${renderFieldOperations(state.fieldIssues, state.timecards, state.equipmentReports, t)}
          ${renderFieldAssurance(state.inspections, state.qualityRecords, state.safetyObservations, state.punchItems, t.assurance, t)}
          ${renderChangeClaimControl(state.changeNotices, state.changeCases, state.claims, state.changeClaimImpacts, t.commercial, state.documents, t)}
          ${renderProcurement(state.procurementRecords, t.procurement, t)}
          ${renderModuleEmptyState(state)}
          <section id="cp-schedule-options" class="cp-panel cp-schedule-panel" data-workspace-menu="schedule"><h2>${escapeHtml(t.scheduleOptions)}</h2><div data-schedule-panel><p class="cp-empty">—</p></div></section>
          <section id="cp-schedule-run" class="cp-panel cp-schedule-panel" data-workspace-menu="schedule"><h2>${escapeHtml(t.runSchedule)}</h2><div data-schedule-panel><p class="cp-empty">—</p></div></section>
          <section id="cp-logic" class="cp-panel cp-logic" data-workspace-menu="schedule"><h2>${escapeHtml(t.logic)}</h2>${renderRelationships(state, t)}</section>
          <section id="cp-formula-editor" class="cp-panel cp-schedule-panel" data-workspace-menu="schedule"><h2>${escapeHtml(t.formulaEditor)}</h2><div data-formula-editor><p class="cp-empty">—</p></div></section>
          <section id="cp-schedule-reference" class="cp-panel cp-schedule-panel" data-workspace-menu="schedule"><h2>${escapeHtml(t.scheduleReference)}</h2><div data-schedule-panel><p class="cp-empty">—</p></div>${renderSchedulingReference(state.locale, t, state.activeMenu === "schedule")}</section>
          <section id="cp-interchange" class="cp-panel cp-interchange-panel" data-workspace-menu="project"><h2>${escapeHtml(t.interchange)}</h2><div data-interchange-panel><p class="cp-empty">—</p></div></section>
          <section id="cp-resource-capacity" class="cp-panel cp-capacity-panel" data-workspace-menu="resources"><h2>${escapeHtml(t.resourceCapacity)}</h2><div data-capacity-panel><p class="cp-empty">—</p></div></section>
          <section id="cp-settings-panel" class="cp-panel" data-workspace-menu="settings" aria-label="${escapeAttribute(t.settings)}">
            <h2>${escapeHtml(t.settings)}</h2>
            <p>${escapeHtml(t.projectSettings)}</p>
            <button type="button" class="cp-project-settings-open" data-project-settings aria-label="${escapeAttribute(t.projectSettings)}">${escapeHtml(t.projectSettings)}</button>
          </section>
        </div>
      </div>
      <aside class="cp-comments-dock" data-comments-panel hidden aria-label="${escapeAttribute(rail.comments)}"></aside>
      ${state.wbsNodes.length ? renderCollapseToDialog(state) : ""}
    </section>
  `;

  workspaceRenderRecords.set(container, { state, options });
  // Help Ch.7 :18862-18863 — "Always Zoom to Best Fit After Reorganize" reacts when the layout
  // actually changed, not when a selection repainted the same diagram.
  if (topLayout === "activity-network") {
    const section = typeof container.querySelector === "function" ? container.querySelector<HTMLElement>("[data-network-view]") : null;
    if (section) {
      const nodes = typeof section.querySelectorAll === "function"
        ? Array.from(section.querySelectorAll<Element>("[data-gantt-activity-id]"))
        : [];
      const signature = [
        section.dataset?.networkBaseWidth ?? "",
        section.dataset?.networkBaseHeight ?? "",
        nodes.map((node) => `${node.getAttribute("data-gantt-activity-id")}:${node.getAttribute("data-network-x")},${node.getAttribute("data-network-y")}`).join("|"),
      ].join("/");
      const previous = lastNetworkSignatures.get(container);
      lastNetworkSignatures.set(container, signature);
      if (previous !== undefined && previous !== signature) {
        const settings = readNetworkOptions(networkStorage(), state.context, state.activeMenu);
        if (settings.alwaysZoomToBestFit) applyNetworkZoom(section, fitNetworkZoom(section));
      }
    }
  }
  if (!workspaceEventDelegation.has(container)) bindWorkspaceEvents(container);
  const detailsSurface = container.querySelector?.<HTMLElement>("#cp-details");
  if (detailsSurface && bottomLayout === "details") options.enhanceActivityDetails?.(detailsSurface, state);
  markFilterHighlights(container, filterApplication);
  alignGanttRows(container);
  for (const { selector, node } of preservedPages) {
    if (node.isConnected) continue;
    if (node.dataset.pageProject && node.dataset.pageProject !== state.context.project_id) continue;
    if (node.dataset.pageLocale && node.dataset.pageLocale !== state.locale) continue;
    const placeholder = container.querySelector?.<HTMLElement>(selector);
    if (placeholder) placeholder.replaceWith(node);
  }
  if (pageFocus?.isConnected) (pageFocus as HTMLElement).focus?.({ preventScroll: true });
}

/**
 * The table header and the chart axis must end on the same pixel so every bar
 * lands on its activity row. Both panes are independent flex children, so the
 * offset between the 34px table header (and the filter row above it) and the
 * chart axis is measured once after layout instead of guessed in CSS.
 */
function alignGanttRows(container: HTMLElement): void {
  if (typeof container.querySelector !== "function") return;
  const header = container.querySelector<HTMLElement>("#cp-activity-grid thead");
  const axis = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-axis");
  const board = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-board");
  if (!header || !axis || !board) return;
  const headerBottom = header.getBoundingClientRect().bottom;
  const axisBottom = axis.getBoundingClientRect().bottom;
  if (!headerBottom || !axisBottom) return;
  const applied = Number.parseFloat(board.style.getPropertyValue("--cp-gantt-top-offset")) || 0;
  // The axis is already shifted by the offset currently in force; subtract it
  // before comparing so repeated renders stay stable instead of collapsing.
  const offset = Math.max(0, Math.min(80, Math.round(headerBottom - (axisBottom - applied))));
  board.style.setProperty("--cp-gantt-top-offset", `${offset}px`);
}


function renderRegisterWindow(
  state: WorkspaceState,
  title: string,
  columns: readonly [string, string][],
  tabs: readonly [string, string, string][],
): string {
  const empty = uiText(state.locale, "No records are loaded for this project.", "هیچ رکوردی برای این پروژه بارگذاری نشده است.");
  return `<div class="cp-register-window">
    <div class="cp-register-toolbar"><strong>${escapeHtml(title)}</strong><div><button type="button" disabled>${escapeHtml(uiText(state.locale, "New", "جدید"))}</button><button type="button" disabled>${escapeHtml(uiText(state.locale, "Edit", "ویرایش"))}</button><button type="button" disabled>${escapeHtml(uiText(state.locale, "Delete", "حذف"))}</button><button type="button" disabled>${escapeHtml(uiText(state.locale, "Filter", "فیلتر"))}</button></div></div>
    <div class="cp-register-table-wrap"><table><thead><tr>${columns.map(([en,fa])=>`<th>${escapeHtml(uiText(state.locale,en,fa))}</th>`).join("")}</tr></thead><tbody><tr><td colspan="${columns.length}">${escapeHtml(empty)}</td></tr></tbody></table></div>
    <section class="cp-register-details"><header><strong>${escapeHtml(uiText(state.locale, "Details", "جزئیات"))}</strong><span>${escapeHtml(uiText(state.locale, "No selection", "بدون انتخاب"))}</span></header><nav class="cp-register-detail-tabs" role="tablist">${tabs.map(([key,en,fa],index)=>`<button type="button" role="tab" data-register-tab="${state.activeMenu}:${key}" aria-selected="${index===0}" class="${index===0?"is-active":""}">${escapeHtml(uiText(state.locale,en,fa))}</button>`).join("")}</nav><div class="cp-register-detail-content">${tabs.map(([key,en,fa],index)=>`<section data-register-panel="${state.activeMenu}:${key}"${index===0?"":" hidden"}><p>${escapeHtml(uiText(state.locale, `Select a record to view its ${en.toLowerCase()} details. No records are fabricated.`, `برای مشاهده جزئیات «${fa}» یک رکورد انتخاب کنید. هیچ رکوردی ساخته نشده است.`))}</p></section>`).join("")}</div></section>
    <p class="cp-register-notice">${escapeHtml(uiText(state.locale, "This is the visual register shell. Create, edit, delete and persistence actions remain disabled until the authoritative module service is connected.", "این پوسته بصری فهرست است. عملیات ایجاد، ویرایش، حذف و ذخیره تا اتصال سرویس مرجع ماژول غیرفعال هستند."))}</p>
  </div>`;
}

function renderCalendarCatalog(state: WorkspaceState): string {
  const catalog = state.calendarCatalog;
  if (catalog.status === "unavailable") {
    const message = uiText(state.locale, "Calendar catalogue unavailable", "فهرست تقویم‌ها در دسترس نیست");
    return '<div class="cp-calendar-empty">' + escapeHtml(message) + ' (' + escapeHtml(catalog.errorCode ?? "unknown") + ')</div>';
  }
  if (catalog.status !== "loaded") {
    return '<div class="cp-calendar-empty">' + escapeHtml(uiText(state.locale, "Calendar catalogue has not been loaded.", "فهرست تقویم‌ها هنوز بارگذاری نشده است.")) + '</div>';
  }
  if (!catalog.calendars.length) {
    return '<div class="cp-calendar-empty">' + escapeHtml(uiText(state.locale, "No calendar records exist for this project.", "برای این پروژه رکورد تقویمی وجود ندارد.")) + '</div>';
  }
  const headings = [
    ["Calendar ID", "شناسه تقویم"], ["Name", "نام"], ["Type", "نوع"],
    ["Kind", "ماهیت"], ["Version", "نسخه"], ["Revision", "ویرایش"],
  ];
  const head = headings.map(([en, fa]) => '<th>' + escapeHtml(uiText(state.locale, en, fa)) + '</th>').join("");
  const rows = catalog.calendars.map((calendar) => '<tr><td>' +
    escapeHtml(calendar.calendarId) + '</td><td>' + escapeHtml(calendar.name) +
    '</td><td>' + escapeHtml(calendar.calendarType) + '</td><td>' +
    escapeHtml(calendar.kind) + '</td><td>' + escapeHtml(calendar.calendarVersion) +
    '</td><td>' + escapeHtml(String(calendar.recordRevision)) + '</td></tr>').join("");
  return '<div class="cp-register-table-wrap"><table><thead><tr>' + head +
    '</tr></thead><tbody>' + rows + '</tbody></table></div>';
}


type ProjectRegisterSort = "name" | "start_date" | "status";
type ProjectRegisterState = {
  query: string;
  domain: string;
  status: string;
  sort: ProjectRegisterSort;
  selectedId: string | null;
  collapsed: Set<string>;
  /** The selection the table paints; persisted, because Help's step 5 survives the visit. */
  columns: ProjectRegisterColumnId[];
  /** Non-null while the Customize dialog is open: the draft OK adopts and Cancel discards. */
  columnsDraft: ProjectRegisterColumnId[] | null;
};
const projectRegisterStates = new WeakMap<HTMLElement, ProjectRegisterState>();
const PROJECT_DOMAIN_FILTER_ALL = "__all__";
const PROJECT_DOMAIN_FILTER_UNCLASSIFIED = "__unclassified__";
const PROJECT_STATUS_FILTER_ALL = "__all__";
const PROJECT_STATUS_VALUES = ["active", "inactive", "planned", "what_if"] as const;
const PROJECT_DOMAIN_ORDER = [
  "construction",
  "oil_gas",
  "infrastructure",
  "industrial",
  "energy",
  "other",
] as const;

function businessDomainLabel(locale: string, domain: string | undefined): string {
  switch (domain) {
    case "construction": return uiText(locale, "Construction", "ساخت‌وساز");
    case "oil_gas": return uiText(locale, "Oil & Gas", "نفت و گاز");
    case "infrastructure": return uiText(locale, "Infrastructure", "زیرساخت");
    case "industrial": return uiText(locale, "Industrial", "صنعتی");
    case "energy": return uiText(locale, "Energy", "انرژی");
    case "other": return uiText(locale, "Other", "سایر");
    /* A record may carry a domain the fixed vocabulary does not know. The bundled reference projects
       used to store their workbook Sector verbatim ("Oil, Gas & Petrochemical", "Water & Infrastructure",
       "Industrial Manufacturing") and the register printed all three as "Not classified"
       (docs/qa/tools/v26-help-parity-audit/logs/localewave8-project-register-v26.log, prj1-domain-cells).
       The importer now maps those sectors onto the canonical codes
       (reference_persistence.business_domain_for_sector); this branch stays because deleting information a
       record still has is never the right display rule: the stored value is shown and the unclassified
       label is reserved for a project that genuinely has no domain. */
    default: return (domain ?? "").trim() || uiText(locale, "Not classified", "طبقه‌بندی‌نشده");
  }
}

function projectStatusLabel(locale: string, status: string | undefined): string {
  switch (status) {
    case "inactive": return uiText(locale, "Inactive", "غیرفعال");
    case "planned": return uiText(locale, "Planned", "برنامه‌ریزی‌شده");
    case "what_if": return uiText(locale, "What-If", "فرضی");
    default: return uiText(locale, "Active", "فعال");
  }
}

/** Preference storage for the register, read the way the panel-split sizes read theirs. */
function projectRegisterStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

function projectRegisterStateFor(container: HTMLElement): ProjectRegisterState {
  let register = projectRegisterStates.get(container);
  if (!register) {
    register = {
      query: "",
      domain: PROJECT_DOMAIN_FILTER_ALL,
      status: PROJECT_STATUS_FILTER_ALL,
      sort: "name",
      selectedId: null,
      collapsed: new Set(),
      // Help's step 5 survives the visit, so the register opens on what the user left there.
      columns: readStoredProjectRegisterColumns(projectRegisterStorage()),
      columnsDraft: null,
    };
    projectRegisterStates.set(container, register);
  }
  return register;
}

function sortProjectRows(rows: readonly ProjectSummary[], sort: ProjectRegisterSort, locale: string): ProjectSummary[] {
  const byName = (a: ProjectSummary, b: ProjectSummary): number =>
    (a.name || a.project_id).localeCompare(b.name || b.project_id, locale);
  return [...rows].sort((a, b) => {
    if (sort === "start_date") {
      const left = a.start_date ?? "";
      const right = b.start_date ?? "";
      if (!left && !right) return byName(a, b);
      if (!left) return 1;
      if (!right) return -1;
      return left.localeCompare(right) || byName(a, b);
    }
    if (sort === "status") {
      return (a.status ?? "active").localeCompare(b.status ?? "active") || byName(a, b);
    }
    return byName(a, b);
  });
}

function renderProjectRegister(container: HTMLElement, state: WorkspaceState, options: WorkspaceRendererOptions): string {
  const locale = state.locale;
  const currentId = state.context.project_id;
  const listed = options.projects;
  if (!listed) {
    return `<section class="cp-project-register" data-project-register aria-busy="true"><p class="cp-project-register-empty">${escapeHtml(uiText(locale, "Loading the session-authorized project list…", "در حال بارگذاری فهرست پروژه‌های مجاز نشست…"))}</p></section>`;
  }
  const register = projectRegisterStateFor(container);
  const summary = options.projectSummary ?? null;
  const sharedRows = (options.sharedProjects ?? []).filter(
    (row) => !listed.some((owned) => owned.project_id === row.project_id),
  );
  const sharedIds = new Set(sharedRows.map((row) => row.project_id));
  // The session list is authoritative for which projects exist; the freshly
  // read summary replaces the list's row for the open project so a renamed
  // project never shows a stale name.
  const rows: ProjectSummary[] = [...listed, ...sharedRows].map(
    (row) => (row.project_id === currentId && summary ? summary : row),
  );
  if (summary && !rows.some((row) => row.project_id === currentId)) rows.unshift(summary);

  const query = register.query.trim().toLocaleLowerCase(locale);
  const matches = (row: ProjectSummary): boolean => {
    const domain = row.business_domain ?? "";
    const domainOk = register.domain === PROJECT_DOMAIN_FILTER_ALL
      || (register.domain === PROJECT_DOMAIN_FILTER_UNCLASSIFIED ? !domain : domain === register.domain);
    if (!domainOk) return false;
    const status = row.status ?? "active";
    if (register.status !== PROJECT_STATUS_FILTER_ALL && status !== register.status) return false;
    if (!query) return true;
    const haystack = [row.project_id, row.name, row.description ?? "", businessDomainLabel(locale, domain), projectStatusLabel(locale, status)]
      .join(" ")
      .toLocaleLowerCase(locale);
    return haystack.includes(query);
  };
  const visibleRows = applyAutoReorg(
    options.autoReorg,
    "project",
    sortProjectRows(rows.filter(matches), register.sort, locale),
    (row) => row.project_id,
  );
  const selected = rows.find((row) => row.project_id === register.selectedId)
    ?? rows.find((row) => row.project_id === currentId)
    ?? null;
  const selectedId = selected?.project_id ?? null;

  const presentDomains = [...new Set(rows.map((row) => row.business_domain ?? ""))]
    .sort((a, b) => {
      const left = a ? PROJECT_DOMAIN_ORDER.indexOf(a as typeof PROJECT_DOMAIN_ORDER[number]) : PROJECT_DOMAIN_ORDER.length;
      const right = b ? PROJECT_DOMAIN_ORDER.indexOf(b as typeof PROJECT_DOMAIN_ORDER[number]) : PROJECT_DOMAIN_ORDER.length;
      return left - right;
    });
  const domainOptions = [
    `<option value="${PROJECT_DOMAIN_FILTER_ALL}"${register.domain === PROJECT_DOMAIN_FILTER_ALL ? " selected" : ""}>${escapeHtml(uiText(locale, "All business domains", "همهٔ حوزه‌های کاری"))}</option>`,
    ...presentDomains.map((domain) => {
      const value = domain || PROJECT_DOMAIN_FILTER_UNCLASSIFIED;
      return `<option value="${escapeAttribute(value)}"${register.domain === value ? " selected" : ""}>${escapeHtml(businessDomainLabel(locale, domain))} (${rows.filter((row) => (row.business_domain ?? "") === domain).length})</option>`;
    }),
  ].join("");

  const presentStatuses = PROJECT_STATUS_VALUES.filter((status) =>
    rows.some((row) => (row.status ?? "active") === status));
  const statusOptions = [
    `<option value="${PROJECT_STATUS_FILTER_ALL}"${register.status === PROJECT_STATUS_FILTER_ALL ? " selected" : ""}>${escapeHtml(uiText(locale, "All project statuses", "همهٔ وضعیت‌های پروژه"))}</option>`,
    ...presentStatuses.map((status) =>
      `<option value="${status}"${register.status === status ? " selected" : ""}>${escapeHtml(projectStatusLabel(locale, status))} (${rows.filter((row) => (row.status ?? "active") === status).length})</option>`),
  ].join("");

  const groups = new Map<string, ProjectSummary[]>();
  for (const row of visibleRows) {
    const key = row.business_domain ?? "";
    groups.set(key, [...(groups.get(key) ?? []), row]);
  }
  const orderedGroups = [...groups.entries()].sort((a, b) => {
    const left = a[0] ? PROJECT_DOMAIN_ORDER.indexOf(a[0] as typeof PROJECT_DOMAIN_ORDER[number]) : PROJECT_DOMAIN_ORDER.length;
    const right = b[0] ? PROJECT_DOMAIN_ORDER.indexOf(b[0] as typeof PROJECT_DOMAIN_ORDER[number]) : PROJECT_DOMAIN_ORDER.length;
    return left - right;
  });

  const sharedBadge = (row: ProjectSummary): string => sharedIds.has(row.project_id)
    ? `<span class="cp-project-shared-badge" title="${escapeAttribute(uiText(locale, "Shared reference project; opens read-only outside personal tabs", "پروژهٔ مرجع اشتراکی؛ خارج از زبانه‌های شخصی و فقط‌خواندنی باز می‌شود"))}">${escapeHtml(uiText(locale, "Shared", "اشتراکی"))}</span>`
    : "";

  const tree = orderedGroups.length
    ? `<ul class="cp-project-domain-groups">${orderedGroups.map(([domain, groupRows]) => {
      const key = domain || PROJECT_DOMAIN_FILTER_UNCLASSIFIED;
      const collapsed = register.collapsed.has(key);
      const projects = groupRows.map((row) => {
        const active = row.project_id === selectedId;
        return `<li><button type="button" class="cp-project-tree-project${active ? " is-selected" : ""}" data-project-select="${escapeAttribute(row.project_id)}" aria-pressed="${active}" title="${escapeAttribute(`${row.project_id} · ${projectStatusLabel(locale, row.status)}`)}"><strong>${escapeHtml(row.name || row.project_id)}</strong><small>${escapeHtml(row.project_id)}${sharedBadge(row)}</small>${row.project_id === currentId ? `<span class="cp-project-current">${escapeHtml(uiText(locale, "Open", "باز"))}</span>` : ""}</button></li>`;
      }).join("");
      return `<li class="cp-project-domain-group${collapsed ? " is-collapsed" : ""}" data-project-domain-group="${escapeAttribute(key)}"><button type="button" class="cp-project-domain-toggle" data-project-domain-toggle="${escapeAttribute(key)}" aria-expanded="${!collapsed}"><span class="cp-project-domain-name">${escapeHtml(businessDomainLabel(locale, domain))}</span><span class="cp-project-domain-count">${groupRows.length}</span></button>${collapsed ? "" : `<ul class="cp-project-domain-projects">${projects}</ul>`}</li>`;
    }).join("")}</ul>`
    : `<p class="cp-project-register-empty" data-project-no-matches>${rows.length ? escapeHtml(uiText(locale, "No projects match the current search, business domain or project status filter.", "هیچ پروژه‌ای با جست‌وجو، حوزهٔ کاری یا فیلتر وضعیت پروژهٔ فعلی مطابقت ندارد.")) : escapeHtml(uiText(locale, "The session service returned no projects.", "سرویس نشست هیچ پروژه‌ای برنگرداند."))}</p>`;

  const dateSystemLabel = (row: ProjectSummary): string => row.date_system === "jalali"
    ? uiText(locale, "Jalali", "شمسی")
    : row.date_system === "gregorian" ? uiText(locale, "Gregorian", "میلادی") : "—";
  /**
   * p.24: "The system responds by displaying the name of the Project ID in the Source
   * Project field of reflection projects. Note that this field is read-only." So the cell
   * is the source's Project ID in the same label form the register already uses for ids,
   * and never a control: the link belongs to Create Reflection and the merge stamp.
   */
  const sourceCell = (projectId: string): string => {
    const link = options.scenarioSourceLink?.(projectId);
    return link
      ? `<code data-project-source-link="${escapeAttribute(projectId)}">${escapeHtml(link.source_project_id)}</code>`
      : `<span data-project-source-link-empty="${escapeAttribute(projectId)}">—</span>`;
  };
  /**
   * REF-001: the cell a field contributes, so the header and the body can be painted from one
   * selection. `source_project` keeps the read-only rule exactly where p.24 puts it — a `code`
   * element or an em dash, never a control — and moving the field elsewhere in the table cannot
   * change that, because the markup is chosen by the field and not by its position.
   */
  const registerColumns = normalizeProjectRegisterColumns(register.columns);
  const cellFor = (row: ProjectSummary, id: ProjectRegisterColumnId): string => {
    switch (id) {
      case "project_id": return `<td><code>${escapeHtml(row.project_id)}</code></td>`;
      case "project_name": return `<td>${escapeHtml(row.name || row.project_id)}${sharedBadge(row)}</td>`;
      case "source_project": return `<td>${sourceCell(row.project_id)}</td>`;
      case "business_domain": return `<td>${escapeHtml(businessDomainLabel(locale, row.business_domain))}</td>`;
      case "start_date": return `<td>${escapeHtml(row.start_date || "—")}</td>`;
      case "date_system": return `<td>${escapeHtml(dateSystemLabel(row))}</td>`;
      case "primary_calendar": return `<td>${escapeHtml(row.primary_calendar_id || "—")}</td>`;
      case "status": return `<td>${escapeHtml(projectStatusLabel(locale, row.status))}</td>`;
      case "open": {
        const open = row.project_id === currentId
          ? `<span class="cp-project-current">${escapeHtml(uiText(locale, "Open", "باز"))}</span>`
          : `<button type="button" data-project-open="${escapeAttribute(row.project_id)}">${escapeHtml(uiText(locale, "Open", "بازکردن"))}</button>`;
        return `<td>${open}</td>`;
      }
    }
  };
  const headerCells = registerColumns
    .map((id) => `<th>${escapeHtml(projectRegisterColumnLabel(locale, id))}</th>`)
    .join("");
  const tableRows = visibleRows.length
    ? visibleRows.map((row) => {
      const current = row.project_id === currentId;
      const active = row.project_id === selectedId;
      return `<tr data-project-row="${escapeAttribute(row.project_id)}"${current ? ' aria-current="true"' : ""} data-project-domain="${escapeAttribute(row.business_domain ?? "")}" data-project-selected="${active}" tabindex="0" aria-selected="${active}">${registerColumns.map((id) => cellFor(row, id)).join("")}</tr>`;
    }).join("")
    : `<tr><td colspan="${registerColumns.length}">${escapeHtml(rows.length ? uiText(locale, "No projects match the current search, business domain or project status filter.", "هیچ پروژه‌ای با جست‌وجو، حوزهٔ کاری یا فیلتر وضعیت پروژهٔ فعلی مطابقت ندارد.") : uiText(locale, "The session service returned no projects.", "سرویس نشست هیچ پروژه‌ای برنگرداند."))}</td></tr>`;

  const selection = selected
    ? `<section class="cp-project-selection" data-project-selection aria-live="polite" aria-label="${escapeAttribute(uiText(locale, "Selected project", "پروژهٔ انتخاب‌شده"))}">
        <header><h3>${escapeHtml(uiText(locale, "Selected project", "پروژهٔ انتخاب‌شده"))}</h3><span>${selected.project_id === currentId ? escapeHtml(uiText(locale, "Currently open", "اکنون باز است")) : escapeHtml(uiText(locale, "Not open", "باز نیست"))}</span></header>
        <div class="cp-project-selection-fields">
          <div><span>${escapeHtml(uiText(locale, "Project ID", "شناسه پروژه"))}</span><strong>${escapeHtml(selected.project_id)}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Project Name", "نام پروژه"))}</span><strong>${escapeHtml(selected.name || selected.project_id)}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Business Domain", "حوزهٔ کاری"))}</span><strong>${escapeHtml(businessDomainLabel(locale, selected.business_domain))}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Status", "وضعیت"))}</span><strong>${escapeHtml(projectStatusLabel(locale, selected.status))}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Access", "دسترسی"))}</span><strong>${escapeHtml(sharedIds.has(selected.project_id)
            ? uiText(locale, "Shared reference (read-only)", "مرجع اشتراکی (فقط‌خواندنی)")
            : uiText(locale, "Personal project", "پروژهٔ شخصی"))}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Start Date", "تاریخ شروع"))}</span><strong>${escapeHtml(selected.start_date || "—")}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Date System", "تقویم"))}</span><strong>${escapeHtml(dateSystemLabel(selected))}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Primary Calendar", "تقویم اصلی"))}</span><strong>${escapeHtml(selected.primary_calendar_id || "—")}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Organization", "سازمان"))}</span><strong>${escapeHtml(selected.tenant_id)}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Data revision", "ویرایش داده"))}</span><strong>R${selected.revision}</strong></div>
          <div><span>${escapeHtml(uiText(locale, "Configuration revision", "ویرایش تنظیمات"))}</span><strong>R${selected.settings_revision ?? 0}</strong></div>
        </div>
        ${selected.description?.trim() ? `<p class="cp-project-selection-description">${escapeHtml(selected.description.trim())}</p>` : ""}
        <div class="cp-project-selection-actions">
          ${selected.project_id === currentId
            ? `<button type="button" data-project-settings>${escapeHtml(uiText(locale, "Edit project properties", "ویرایش مشخصات پروژه"))}</button>`
            : `<button type="button" data-project-open="${escapeAttribute(selected.project_id)}">${escapeHtml(uiText(locale, "Open project", "بازکردن پروژه"))}</button>`}
        </div>
      </section>`
    : `<p class="cp-project-register-empty">${escapeHtml(uiText(locale, "Select a project in the business domain tree or the table to see its record.", "برای دیدن رکورد پروژه، آن را در درخت حوزهٔ کاری یا جدول انتخاب کنید."))}</p>`;

  return `<section class="cp-project-register" data-project-register aria-label="${escapeAttribute(uiText(locale, "Project Table", "جدول پروژه‌ها"))}">
    <div class="cp-project-register-toolbar">
      <label class="cp-project-register-field"><span>${escapeHtml(uiText(locale, "Search projects", "جست‌وجوی پروژه‌ها"))}</span><input type="search" data-project-search value="${escapeAttribute(register.query)}" autocomplete="off" placeholder="${escapeAttribute(uiText(locale, "Project ID, name or description", "شناسه، نام یا توضیح پروژه"))}"></label>
      <label class="cp-project-register-field"><span>${escapeHtml(uiText(locale, "Business Domain", "حوزهٔ کاری"))}</span><select data-project-domain-filter>${domainOptions}</select></label>
      <label class="cp-project-register-field"><span>${escapeHtml(uiText(locale, "Project status", "وضعیت پروژه"))}</span><select data-project-status-filter>${statusOptions}</select></label>
      <label class="cp-project-register-field"><span>${escapeHtml(uiText(locale, "Sort by", "ترتیب بر اساس"))}</span><select data-project-sort><option value="name"${register.sort === "name" ? " selected" : ""}>${escapeHtml(uiText(locale, "Name", "نام"))}</option><option value="start_date"${register.sort === "start_date" ? " selected" : ""}>${escapeHtml(uiText(locale, "Start date", "تاریخ شروع"))}</option><option value="status"${register.sort === "status" ? " selected" : ""}>${escapeHtml(uiText(locale, "Status", "وضعیت"))}</option></select></label>
      <span class="cp-project-register-count" data-project-register-count role="status" aria-live="polite">${escapeHtml(uiText(locale, `${visibleRows.length} of ${rows.length} projects`, `${visibleRows.length} از ${rows.length} پروژه`))}</span>
      <button type="button" class="cp-project-columns-open" data-project-columns-open>${escapeHtml(uiText(locale, "Customize Columns", "سفارشی‌سازی ستون‌ها"))}</button>
      ${query || register.domain !== PROJECT_DOMAIN_FILTER_ALL || register.status !== PROJECT_STATUS_FILTER_ALL ? `<button type="button" class="cp-project-filter-reset" data-project-filter-reset>${escapeHtml(uiText(locale, "Clear filters", "پاک‌کردن فیلترها"))}</button>` : ""}
    </div>
    <div class="cp-project-register-layout">
      <nav class="cp-project-domain-tree" aria-label="${escapeAttribute(uiText(locale, "Business Domain hierarchy", "سلسله‌مراتب حوزهٔ کاری"))}">
        <div class="cp-project-register-heading"><h3>${escapeHtml(uiText(locale, "Business Domains", "حوزه‌های کاری"))}</h3><span>${escapeHtml(uiText(locale, "EPS-level classification", "طبقه‌بندی سطح سازمانی"))}</span></div>
        ${tree}
      </nav>
      <div class="cp-project-register-main">
        <div class="cp-project-register-heading"><h3>${escapeHtml(uiText(locale, "Project Table", "جدول پروژه‌ها"))}</h3><span>${escapeHtml(uiText(locale, "Server project list", "فهرست پروژه‌های سرور"))}</span></div>
        <div class="cp-project-table-wrap">
          <table class="cp-project-register-table cp-project-table">
            <thead><tr>${headerCells}</tr></thead>
            <tbody>${tableRows}</tbody>
          </table>
        </div>
        ${selection}
        ${projectRegisterColumnsDialogMarkup({
          locale,
          columns: register.columnsDraft ?? register.columns,
          open: register.columnsDraft !== null,
        })}
      </div>
    </div>
  </section>`;
}

/**
 * The element whose render record this container's register has to be repainted from.
 *
 * `renderMainWorkspace` keys `workspaceRenderRecords` by the node it paints into, and the
 * app's own entry point keeps that node as the `#workspace` child of the root it was given
 * (main.ts, and the same lesson `view.network-options` records there). So a caller that holds
 * the app root — which is every caller outside this file, including the async column reads —
 * asks for the register of a container that legitimately has no record of its own. Resolving
 * the child here makes the record lookup the same question in both directions; without it the
 * repaint below silently did nothing, and a column answer that landed after the paint could
 * never reach the page (DEC-015).
 */
function workspaceRenderHost(container: HTMLElement): HTMLElement {
  if (workspaceRenderRecords.has(container)) return container;
  return container.querySelector<HTMLElement>("#workspace") ?? container;
}

/**
 * The selector that finds the position button the operator just pressed. The focus token is
 * `<field id>:<delta>`, and a field id never contains a colon, so the last one splits them.
 */
function projectColumnsMoveSelector(token: string): string {
  const split = token.lastIndexOf(":");
  const id = split === -1 ? token : token.slice(0, split);
  const delta = split === -1 ? "" : token.slice(split + 1);
  return `[data-project-columns-move="${CSS.escape(id)}"][data-delta="${CSS.escape(delta)}"]`;
}

/** Repaints only the Projects register section, keeping its filters and focus.
 * Exported for the async column reads (p.24 Source Project), which land after the
 * register was painted and must not disturb anything else on the page. */
export function refreshProjectRegister(container: HTMLElement): void {
  const host = workspaceRenderHost(container);
  const record = workspaceRenderRecords.get(host);
  const section = host.querySelector<HTMLElement>("[data-project-register]");
  if (!record || !section) return;
  const active = document.activeElement as HTMLElement | null;
  const focusKind = active?.dataset.projectSearch !== undefined ? "search"
    : active?.dataset.projectDomainFilter !== undefined ? "domain"
    : active?.dataset.projectStatusFilter !== undefined ? "status"
    : active?.dataset.projectSort !== undefined ? "sort"
    : active?.dataset.projectDomainToggle !== undefined ? `domain:${active.dataset.projectDomainToggle}`
    : active?.dataset.projectSelect !== undefined ? `project:${active.dataset.projectSelect}`
    : active?.dataset.projectColumnsOpen !== undefined ? "columns-open"
    : active?.dataset.projectColumnsAdd !== undefined ? `columns-add:${active.dataset.projectColumnsAdd}`
    : active?.dataset.projectColumnsRemove !== undefined ? `columns-remove:${active.dataset.projectColumnsRemove}`
    : active?.dataset.projectColumnsMove !== undefined ? `columns-move:${active.dataset.projectColumnsMove}:${active.dataset.delta ?? ""}`
    : active?.dataset.projectColumnsOk !== undefined ? "columns-close"
    : active?.dataset.projectColumnsCancel !== undefined ? "columns-close"
    : null;
  const caret = active instanceof HTMLInputElement && focusKind === "search" ? active.selectionStart : null;
  // The register's operation notice is prepended inside this very section (main.ts mounts it on
  // the register the command belongs to), so the swap has to carry the live node over. Without
  // this, the sentence that tells the operator what Create Reflection or the merge just did would
  // vanish the moment the async column read landed — the notice is the older promise this
  // function has to keep, and the column is the new one.
  const heldNotice = section.querySelector<HTMLElement>("[data-scenario-operation-notice]");
  section.outerHTML = renderProjectRegister(host, record.state, record.options);
  if (heldNotice) host.querySelector<HTMLElement>("[data-project-register]")?.prepend(heldNotice);
  if (!focusKind) return;
  const selector = focusKind === "search" ? "[data-project-search]"
    : focusKind === "domain" ? "[data-project-domain-filter]"
    : focusKind === "status" ? "[data-project-status-filter]"
    : focusKind === "sort" ? "[data-project-sort]"
    : focusKind.startsWith("domain:") ? `[data-project-domain-toggle="${CSS.escape(focusKind.slice(7))}"]`
    : focusKind === "columns-open" ? "[data-project-columns-open]"
    : focusKind === "columns-close" ? "[data-project-columns-open]"
    : focusKind.startsWith("columns-add:") ? `[data-project-columns-add="${CSS.escape(focusKind.slice(12))}"]`
    : focusKind.startsWith("columns-remove:") ? `[data-project-columns-remove="${CSS.escape(focusKind.slice(15))}"]`
    : focusKind.startsWith("columns-move:") ? projectColumnsMoveSelector(focusKind.slice(13))
    : `[data-project-select="${CSS.escape(focusKind.slice(8))}"]`;
  const next = host.querySelector<HTMLElement>(selector);
  next?.focus({ preventScroll: true });
  if (next instanceof HTMLInputElement && caret !== null) {
    next.setSelectionRange(caret, caret);
  }
}

/**
 * WS-011 — `true` when an arrangement actually divides the window area. A null arrangement, or one band
 * holding every open tab, is the untiled workspace: nothing to repaint around and no splitter to draw.
 */
function isTiledRender(arrangement: TabGroupArrangement | null | undefined): boolean {
  return Boolean(arrangement && isTabGroupTiled(arrangement));
}

/**
 * WS-011 — the Activities window's stage node. The untiled root and a tab-group pane paint the same element
 * and only differ in its id, so the lookup that refreshes the window on screen keeps answering exactly one
 * node whether or not the area is divided.
 */
function scheduleStageMarkup(stageId: string): string {
  return `<section id="${stageId}" class="cp-p6-module-stage" data-workspace-menu="schedule" hidden></section>`;
}

/**
 * WS-011 — the tiling plane. Help v26 "Tile windows horizontally or vertically" (engineering-v26
 * pages.txt:1718-1769, printed page 7 of 93) divides the window area into tab groups: `New Horizontal Tab
 * Group` puts the active
 * tab in a band below the last one (:1738-1740), `New Vertical Tab Group` puts it in a group at the band's
 * outer-most edge (:1753-1755), a group holding a single tab paints only that tab's title bar rather than a
 * tab (:1730-1732), and the bars between the groups resize the pair they divide (:1766-1768).
 *
 * Every pane hosts the real window body, so a tiled workspace is the same surface rearranged rather than a
 * picture of it. The pane's body drops the `data-workspace-menu` scoping the single-window switch hides on:
 * inside a group the pane IS the window, and the root's active menu belongs to a different group.
 */
function renderTabGroupHost(
  container: HTMLElement,
  state: WorkspaceState,
  t: WorkspaceLabels,
  options: WorkspaceRendererOptions,
  arrangement: TabGroupArrangement,
  scheduleRegion: () => string,
): string {
  const locale = state.locale;
  const windowTitle = (key: WorkspaceMenuKey): string => uiText(locale, WINDOW_TITLES[key].en, WINDOW_TITLES[key].fa);
  const paneBody = (group: WorkspaceTabGroup, key: WorkspaceMenuKey): string => {
    // The pane showing the window the shell believes is active keeps the root stage's id, so the code that
    // refreshes it (workspace-view itself, main.ts's reveal paths) keeps finding exactly one element. Every
    // other pane needs its own id: two nodes may not share one, and a second #cp-p6-module-stage would make
    // that lookup answer whichever pane the browser reached first rather than the window on screen.
    const stageId = key === state.activeMenu ? "cp-p6-module-stage" : `cp-tabgroup-stage-${group.id}`;
    // The Activities window is its region plus the stage section the untiled root paints beside it, so a
    // pane that showed Activities without that node would leave `#cp-p6-module-stage` answering nothing on a
    // tiled page — what the browser witness measured (run 2, scenario 04).
    const raw = key === "schedule"
      ? `${scheduleRegion()}${scheduleStageMarkup(stageId)}`
      : renderP6ModuleStage(container, { ...state, activeMenu: key }, t, options, stageId);
    // Each pane is the window it shows, so it carries the menu token the per-window rules read. Without
    // it a tiled schedule pane inherits the root's active menu and `.cp-p6-split` stays hidden (5969).
    const body = raw.replace(/ data-workspace-menu=/g, " data-tabgroup-menu=");
    return `<div class="cp-tabgroup-surface cp-p6-workspace" data-active-menu="${escapeAttribute(key)}" data-tabgroup-surface="${escapeAttribute(group.id)}">${body}</div>`;
  };
  const tab = (band: WorkspaceTabBand, group: WorkspaceTabGroup, key: WorkspaceMenuKey): string => {
    const active = key === (group.active ?? group.windows[0]);
    const title = windowTitle(key);
    const close = uiText(locale, "Close", "بستن");
    // The shell's own strip is gone while the area is tiled, so its controls move here: the label activates
    // through the group (data-tabgroup-tab) and the × through data-window-close, the same attribute the
    // untiled workspace already listens for (:1726-1731).
    return `<span class="cp-tabgroup-tab${active ? " is-active" : ""}" role="tab" aria-selected="${active}" data-tabgroup-tab="${escapeAttribute(key)}" data-tabgroup-band="${escapeAttribute(band.id)}" data-tabgroup-group="${escapeAttribute(group.id)}" tabindex="${active ? 0 : -1}"><button type="button" class="cp-tabgroup-tab-label" title="${escapeAttribute(title)}">${workspaceIcon(WORKSPACE_WINDOW_ICONS[key])}<span>${escapeHtml(title)}</span></button><button type="button" class="cp-tabgroup-tab-close" data-window-close="${escapeAttribute(key)}" aria-label="${escapeAttribute(close + " " + title)}" title="${escapeAttribute(close + " " + title)}">×</button></span>`;
  };
  const pane = (band: WorkspaceTabBand, group: WorkspaceTabGroup, width: number): string => {
    const key = group.active ?? group.windows[0] ?? null;
    const head = tabGroupShowsStrip(group)
      ? `<div class="cp-tabgroup-tabs" role="tablist" aria-label="${escapeAttribute(uiText(locale, "Tabs in this tab group", "زبانه‌های این گروه زبانه"))}">${group.windows.map((win) => tab(band, group, win)).join("")}</div>`
      : `<div class="cp-tabgroup-title" data-tabgroup-title="${escapeAttribute(group.id)}"${key ? ` data-tabgroup-tab="${escapeAttribute(key)}" data-tabgroup-band="${escapeAttribute(band.id)}" data-tabgroup-group="${escapeAttribute(group.id)}"` : ""} title="${escapeAttribute(key ? windowTitle(key) : "")}">${key ? workspaceIcon(WORKSPACE_WINDOW_ICONS[key]) : ""}<span>${escapeHtml(key ? windowTitle(key) : uiText(locale, "Tab group", "گروه زبانه"))}</span><button type="button" class="cp-tabgroup-tab-close" data-window-close="${key ? escapeAttribute(key) : ""}"${key ? "" : " disabled"} aria-label="${escapeAttribute(uiText(locale, "Close", "بستن") + (key ? " " + windowTitle(key) : ""))}">×</button></div>`;
    const body = key
      ? paneBody(group, key)
      : `<p class="cp-empty">${escapeHtml(uiText(locale, "This group has no open window", "این گروه پنجرهٔ باز ندارد"))}</p>`;
    return `<section class="cp-tabgroup-pane" data-tabgroup-pane="${escapeAttribute(group.id)}" data-tabgroup-band="${escapeAttribute(band.id)}" data-tabgroup-window="${key ? escapeAttribute(key) : ""}" style="flex:0 1 ${width.toFixed(2)}%">${head}<div class="cp-tabgroup-body">${body}</div></section>`;
  };
  const splitter = (kind: "row" | "column", band: WorkspaceTabBand | null, gap: number, percent: number): string =>
    `<div class="cp-tabgroup-splitter cp-tabgroup-splitter-${kind}" data-tabgroup-split="${kind}"${band ? ` data-tabgroup-band="${escapeAttribute(band.id)}"` : ""} data-tabgroup-gap="${gap}" role="separator" aria-orientation="${kind === "row" ? "horizontal" : "vertical"}" tabindex="0" aria-label="${escapeAttribute(kind === "row" ? uiText(locale, "Resize the tab group heights", "تغییر ارتفاع گروه‌های زبانه") : uiText(locale, "Resize the tab group widths", "تغییر عرض گروه‌های زبانه"))}" aria-valuemin="${MIN_TAB_GROUP_SPLIT}" aria-valuemax="${MAX_TAB_GROUP_SPLIT}" aria-valuenow="${Math.round(percent)}" data-resize-handle="tab-group"><span></span></div>`;
  const bands = arrangement.bands.map((band, bandIndex) => {
    const widths = arrangement.widths[band.id] ?? evenSplit(band.groups.length);
    const cells: string[] = [];
    band.groups.forEach((group, groupIndex) => {
      if (groupIndex > 0) cells.push(splitter("column", band, groupIndex - 1, pairSplitPercent(widths, groupIndex - 1)));
      cells.push(pane(band, group, widths[groupIndex] ?? 100 / band.groups.length));
    });
    const bar = bandIndex > 0
      ? splitter("row", null, bandIndex - 1, pairSplitPercent(arrangement.heights, bandIndex - 1))
      : "";
    return `${bar}<div class="cp-tabgroup-band" data-tabgroup-band="${escapeAttribute(band.id)}" style="flex:0 1 ${(arrangement.heights[bandIndex] ?? 100).toFixed(2)}%">${cells.join("")}</div>`;
  });
  // The host names the shape it is showing rather than the last command pressed (:1723 stacked bands,
  // :1724 side-by-side groups, both after step 2 then step 3 of the procedure), which is what the CSS and the
  // witness read to tell a horizontal tiling from a vertical one.
  const groupCount = arrangement.bands.reduce((sum, band) => sum + band.groups.length, 0);
  const windowCount = arrangement.bands.reduce(
    (sum, band) => sum + band.groups.reduce((inner, group) => inner + group.windows.length, 0),
    0,
  );
  return `<div class="cp-tabgroup-host" role="group" aria-label="${escapeAttribute(uiText(locale, "Tab groups", "گروه‌های زبانه"))}" data-tabgroup-tiling="${tabGroupTiling(arrangement)}" data-tabgroup-band-count="${arrangement.bands.length}" data-tabgroup-group-count="${groupCount}" data-tabgroup-window-count="${windowCount}">${bands.join("")}</div>`;
}

/**
 * The body of the active window. `stageId` exists for WS-011: a tab-group pane hosts a second window, and
 * two elements may not share the root stage's id, so a pane passes its own. The untiled workspace keeps the
 * id the rest of the app and the audit probe query.
 */
function renderP6ModuleStage(
  container: HTMLElement,
  state: WorkspaceState,
  t: WorkspaceLabels,
  options: WorkspaceRendererOptions,
  stageId = "cp-p6-module-stage",
): string {
  if (state.activeMenu === "schedule") return scheduleStageMarkup(stageId);
  const navigation = getWorkspaceNavigation(state.activeMenu);
  const title = getWorkspaceNavigationLabel(navigation, state.locale);
  const status = getWorkspaceNavigationStatusLabel(navigation, state.locale);
  const controls = (items: string): string => `<div class="cp-p6-module-actions">${items}</div>`;
  const metric = (value: string | number, label: string): string =>
    `<span class="cp-p6-module-metric"><strong>${escapeHtml(String(value))}</strong><span>${escapeHtml(label)}</span></span>`;
  let body = "";
  switch (state.activeMenu) {
    case "project": {
      const summary = options.projectSummary ?? null;
      const hasShared = Boolean(options.sharedProjects?.length);
      const registerNote = hasShared
        ? uiText(state.locale, "The register lists the projects the session service returned plus the tenant's shared reference projects, grouped by the Business Domain stored on each project. Shared rows are marked and open read-only outside personal tabs; opening any project re-reads its workspace from the server.", "این فهرست پروژه‌های برگشتی سرویس نشست را همراه با پروژه‌های مرجع اشتراکی سازمان نشان می‌دهد و بر اساس حوزهٔ کاری ذخیره‌شده در هر پروژه گروه‌بندی می‌شود. ردیف‌های اشتراکی نشانه‌گذاری شده‌اند و خارج از زبانه‌های شخصی و فقط‌خواندنی باز می‌شوند؛ بازکردن هر پروژه، محیط کار آن را از سرور دوباره می‌خواند.")
        : uiText(state.locale, "The register lists exactly the projects the session service returned, grouped by the Business Domain stored on each project. Opening a project re-reads that project's workspace from the server; nothing outside the session's membership is invented.", "این فهرست دقیقاً همان پروژه‌هایی را نشان می‌دهد که سرویس نشست برگردانده و بر اساس حوزهٔ کاری ذخیره‌شده در هر پروژه گروه‌بندی شده است. بازکردن هر پروژه، محیط کار آن را از سرور دوباره می‌خواند و هیچ پروژه‌ای بیرون از عضویت نشست ساخته نمی‌شود.");
      body = `
        <div class="cp-project-window-toolbar">
          ${controls(`${moduleButton("wbs", "wbs", uiText(state.locale, "Open WBS structure", "بازکردن ساختار WBS"))}${moduleButton("tools", "tools", uiText(state.locale, "Import / Export", "ورود / خروجی"))}${projectSettingsButton(state, t)}`)}
          <span class="cp-project-window-scope">${escapeHtml(options.sharedProjects?.length
            ? uiText(state.locale, "Session-authorized + shared reference projects", "پروژه‌های مجاز نشست + پروژه‌های مرجع اشتراکی")
            : uiText(state.locale, "Session-authorized projects", "پروژه‌های مجاز نشست"))}</span>
        </div>
        ${renderProjectRegister(container, state, options)}
        <section class="cp-project-structure-summary" aria-label="${escapeAttribute(uiText(state.locale, "Project structure summary", "خلاصه ساختار پروژه"))}">
          <div class="cp-project-register-heading"><h3>${escapeHtml(uiText(state.locale, "Project Structure", "ساختار پروژه"))}</h3><span>${escapeHtml(uiText(state.locale, "Loaded WBS hierarchy", "سلسله‌مراتب WBS بارگذاری‌شده"))}</span></div>
          ${state.wbsNodes.length ? `<div class="cp-project-wbs-list">${state.wbsNodes.map((node) => `<div class="cp-project-wbs-row"><span>${escapeHtml(node.localCode)}</span><strong>${escapeHtml(node.name)}</strong><small>R${node.recordRevision}</small></div>`).join("")}</div>` : `<p class="cp-empty">${escapeHtml(uiText(state.locale, "No WBS elements are loaded for this project.", "هیچ عنصر WBS برای این پروژه بارگذاری نشده است."))}</p>`}
        </section>
        <p class="cp-project-window-note">${escapeHtml(registerNote)}</p>
        ${summary ? "" : `<p class="cp-project-window-note" data-project-metadata-pending="true">${escapeHtml(uiText(state.locale, "The authoritative project record has not been read yet, so schedule fields stay blank instead of showing placeholder values.", "رکورد مرجع پروژه هنوز خوانده نشده است؛ بنابراین فیلدهای زمان‌بندی به‌جای نمایش مقدار جایگزین، خالی می‌مانند."))}</p>`}`;
      break;
    }
    case "wbs": {
      const wbsView = wbsViewByContainer.get(container) ?? "table";
      const clip = wbsClipboardLabels(state.locale);
      const clipEntry = wbsClipboardByContainer.get(container) ?? null;
      const hasSelection = Boolean(state.selectedWbsId);
      const selectedMove = state.selectedWbsId ? wbsMoveAvailability(state.wbsNodes).get(state.selectedWbsId) ?? { up: false, down: false } : { up: false, down: false };
      body = `<div class="cp-wbs-window"><div class="cp-register-toolbar"><strong>${escapeHtml(uiText(state.locale, "Work Breakdown Structure", "ساختار شکست کار"))}</strong><div><button type="button" data-rail-action="wbs">${escapeHtml(uiText(state.locale, "Add WBS", "افزودن WBS"))}</button><button type="button" data-wbs-cut ${hasSelection ? "" : "disabled"}>${escapeHtml(clip.cut)}</button><button type="button" data-wbs-copy ${hasSelection ? "" : "disabled"}>${escapeHtml(clip.copy)}</button><button type="button" data-wbs-paste ${hasSelection && clipEntry ? "" : "disabled"}>${escapeHtml(clip.paste)}</button><button type="button" data-wbs-delete ${hasSelection ? "" : "disabled"}>${escapeHtml(uiText(state.locale, "Delete", "حذف"))}</button>${wbsMoveButtons(state.selectedWbsId ?? "", selectedMove, state.locale)}<span data-wbs-clipboard class="cp-wbs-clipboard">${escapeHtml(wbsClipboardText(state.locale, clipEntry))}</span><p class="cp-wbs-clipboard-error" data-wbs-clipboard-error role="alert" hidden></p><span class="cp-wbs-view-toggle" role="group" aria-label="${escapeAttribute(uiText(state.locale, "WBS view", "نمای WBS"))}"><button type="button" data-wbs-view="table" aria-pressed="${wbsView === "table"}" class="${wbsView === "table" ? "is-active" : ""}">${escapeHtml(uiText(state.locale, "Table View", "نمای جدولی"))}</button><button type="button" data-wbs-view="chart" aria-pressed="${wbsView === "chart"}" class="${wbsView === "chart" ? "is-active" : ""}">${escapeHtml(uiText(state.locale, "Chart View", "نمای نمودار"))}</button></span></div></div><div class="cp-wbs-window-layout"><section><h3>${escapeHtml(uiText(state.locale, "WBS Hierarchy", "سلسله‌مراتب WBS"))}</h3><div data-wbs-hierarchy>${wbsView === "chart" ? renderWbsChart(state.wbsNodes, state.selectedWbsId, state.locale, t, options.presentation ?? DEFAULT_PRESENTATION, state.activities) : renderWbsTable(state.wbsNodes, state.activities, state.selectedWbsId, state.locale, t)}</div></section><section>${renderWbsDetails(state, wbsDetailsTabByContainer.get(container) ?? "general")}</section></div><div class="cp-wbs-delete-guidance" data-wbs-delete-guidance role="note" hidden><p data-wbs-delete-guidance-text></p><button type="button" data-wbs-delete-reassign hidden>${escapeHtml(t.wbsReassignDelete)}</button></div><p class="cp-register-notice">${escapeHtml(uiText(state.locale, "The table and chart are generated from one ordered projection of the loaded WBS hierarchy, so both show the same persisted nodes in the same order. Selecting a row or card reads the same authoritative WBS record; detail tabs show only fields the WBS core returns.", "جدول و نمودار از یک نمای مرتب واحد از سلسله‌مراتب WBS بارگذاری‌شده ساخته می‌شوند؛ بنابراین هر دو همان گره‌های ذخیره‌شده را با همان ترتیب نشان می‌دهند. انتخاب هر سطر یا کارت همان رکورد مرجع WBS را می‌خواند و زبانه‌های جزئیات فقط فیلدهای برگشتی هستهٔ WBS را نمایش می‌دهند."))}</p></div>`;
      break;
    }
    case "calendars":
      body = `
        <div class="cp-calendar-window" data-calendar-page>
          <div class="cp-calendar-window-toolbar">
            <strong>${escapeHtml(uiText(state.locale, "Calendar Register", "فهرست تقویم‌ها"))}</strong>
            <div><button type="button" disabled title="${escapeAttribute(uiText(state.locale, "Calendar persistence is not connected yet.", "ذخیره‌سازی تقویم هنوز متصل نشده است."))}">${escapeHtml(uiText(state.locale, "New Calendar", "تقویم جدید"))}</button><button type="button" disabled>${escapeHtml(uiText(state.locale, "Edit", "ویرایش"))}</button><button type="button" disabled>${escapeHtml(uiText(state.locale, "Delete", "حذف"))}</button></div>
          </div>
          <div class="cp-calendar-window-layout">
            <section class="cp-calendar-register">
              <div class="cp-calendar-section-head"><strong>${escapeHtml(uiText(state.locale, "Available Calendars", "تقویم‌های موجود"))}</strong></div>
              ${renderCalendarCatalog(state)}
            </section>
            <section class="cp-calendar-editor">
              <div class="cp-calendar-section-head"><strong>${escapeHtml(uiText(state.locale, "Calendar Details", "جزئیات تقویم"))}</strong><span>${escapeHtml(uiText(state.locale, "No selection", "بدون انتخاب"))}</span></div>
              <div class="cp-calendar-editor-tabs" role="tablist" aria-label="${escapeAttribute(uiText(state.locale, "Calendar detail tabs", "زبانه‌های جزئیات تقویم"))}">
                ${[["general","General","عمومی"],["workweek","Workweek","هفته کاری"],["exceptions","Exceptions","استثناها"],["assignments","Assignments","تخصیص‌ها"]].map(([key,en,fa],index)=>`<button type="button" role="tab" aria-selected="${index===0}" class="${index===0?"is-active":""}" data-calendar-editor-tab="${key}">${escapeHtml(uiText(state.locale,en,fa))}</button>`).join("")}
              </div>
              <div class="cp-calendar-editor-content">
                <section class="cp-calendar-editor-panel" data-calendar-editor-panel="general">
                  <div class="cp-calendar-fields">
                    <label>${escapeHtml(uiText(state.locale, "Calendar Name", "نام تقویم"))}<input disabled placeholder="${escapeAttribute(uiText(state.locale, "Select or create a calendar", "یک تقویم انتخاب یا ایجاد کنید"))}"></label>
                    <label>${escapeHtml(uiText(state.locale, "Calendar Scope", "دامنه تقویم"))}<select disabled><option>${escapeHtml(uiText(state.locale, "Select scope", "انتخاب دامنه"))}</option><option>Global</option><option>Project</option><option>Resource</option></select></label>
                    <label>${escapeHtml(uiText(state.locale, "Parent Calendar", "تقویم والد"))}<select disabled><option>—</option></select></label>
                    <label>${escapeHtml(uiText(state.locale, "Hours per Day", "ساعت در روز"))}<input type="number" disabled placeholder="—"></label>
                    <label>${escapeHtml(uiText(state.locale, "Hours per Week", "ساعت در هفته"))}<input type="number" disabled placeholder="—"></label>
                    <label>${escapeHtml(uiText(state.locale, "Hours per Month", "ساعت در ماه"))}<input type="number" disabled placeholder="—"></label>
                    <label>${escapeHtml(uiText(state.locale, "Hours per Year", "ساعت در سال"))}<input type="number" disabled placeholder="—"></label>
                    <label>${escapeHtml(uiText(state.locale, "Effective From", "اعتبار از"))}<input type="date" disabled></label>
                  </div>
                </section>
                <section class="cp-calendar-editor-panel" data-calendar-editor-panel="workweek" hidden>
                  <div class="cp-calendar-table-wrap"><table><thead><tr><th>${escapeHtml(uiText(state.locale, "Day", "روز"))}</th><th>${escapeHtml(uiText(state.locale, "Working Day", "روز کاری"))}</th><th>${escapeHtml(uiText(state.locale, "Start", "شروع"))}</th><th>${escapeHtml(uiText(state.locale, "Finish", "پایان"))}</th><th>${escapeHtml(uiText(state.locale, "Break", "وقفه"))}</th><th>${escapeHtml(uiText(state.locale, "Add Interval", "افزودن بازه"))}</th></tr></thead><tbody>
                    ${[["Saturday","شنبه"],["Sunday","یکشنبه"],["Monday","دوشنبه"],["Tuesday","سه‌شنبه"],["Wednesday","چهارشنبه"],["Thursday","پنجشنبه"],["Friday","جمعه"]].map(([en,fa])=>`<tr><th>${escapeHtml(uiText(state.locale,en,fa))}</th><td><input type="checkbox" disabled aria-label="${escapeAttribute(uiText(state.locale,"Working day","روز کاری"))}"></td><td><input type="time" disabled></td><td><input type="time" disabled></td><td><input type="text" disabled placeholder="—"></td><td><button type="button" disabled>+</button></td></tr>`).join("")}
                  </tbody></table></div>
                  <p class="cp-calendar-hint">${escapeHtml(uiText(state.locale, "Supports split shifts, multiple work intervals, overnight shifts and nonworking days.", "پشتیبانی از شیفت‌های چندبخشی، چند بازه کاری، شیفت شبانه و روزهای غیرکاری."))}</p>
                </section>
                <section class="cp-calendar-editor-panel" data-calendar-editor-panel="exceptions" hidden>
                  <div class="cp-calendar-section-head"><strong>${escapeHtml(uiText(state.locale, "Exceptions and Holidays", "استثناها و تعطیلات"))}</strong><button type="button" disabled>${escapeHtml(uiText(state.locale, "Add Exception", "افزودن استثنا"))}</button></div>
                  <div class="cp-calendar-empty">${escapeHtml(uiText(state.locale, "No exceptions are loaded.", "هیچ استثنایی بارگذاری نشده است."))}</div>
                  <p class="cp-calendar-hint">${escapeHtml(uiText(state.locale, "Exception types include nonworking days, modified working hours and recurring holidays.", "انواع استثنا شامل روز غیرکاری، ساعات کاری اصلاح‌شده و تعطیلات تکرارشونده است."))}</p>
                </section>
                <section class="cp-calendar-editor-panel" data-calendar-editor-panel="assignments" hidden>
                  <div class="cp-calendar-empty">${escapeHtml(uiText(state.locale, "No project, resource or activity calendar assignments are loaded.", "هیچ تخصیص تقویم پروژه، منبع یا فعالیت بارگذاری نشده است."))}</div>
                </section>
              </div>
              <p class="cp-calendar-notice">${escapeHtml(uiText(state.locale, "Visual editor structure is present. Editing and saving are disabled until the authoritative calendar service and scheduling-core assignment contract are connected; no sample calendar values are fabricated.", "ساختار ویرایشگر بصری آماده است. ویرایش و ذخیره تا اتصال سرویس مرجع تقویم و قرارداد تخصیص هسته زمان‌بندی غیرفعال است؛ هیچ مقدار نمونه‌ای ساخته نشده است."))}</p>
            </section>
          </div>
        </div>`;
      break;
    case "assignments":
      body = `<div class="cp-register-window" data-assignments-page></div>`;
      break;
    case "roles":
      body = `<div class="cp-register-window cp-roles-window" data-roles-page></div>`;
      break;
    case "resources":
      body = `<div class="cp-register-window cp-resources-window" data-resources-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Resource Register", "فهرست منابع"))}"></div>`;
      break;
    case "expenses":
      body = `<div class="cp-register-window" data-expenses-page role="region" aria-label="${escapeHtml(uiText(state.locale, "Project Expenses", "هزینه‌های پروژه"))}"></div>`;
      break;
    case "documents":
      body = `<div class="cp-register-window cp-documents-window" data-documents-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Documents", "اسناد پروژه"))}"></div>`;
      break;
    case "cost":
      body = `<div class="cp-register-window" data-cost-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Cost Overview", "نمای کلی هزینه"))}"></div>`;
      break;
    case "progress":
      body = `<div class="cp-register-window" data-progress-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Activity Progress", "پیشرفت فعالیت‌ها"))}"></div>`;
      break;
    case "control":
      body = `
        <div class="cp-control-window">
          <div class="cp-p6-module-metrics">
            ${metric(state.inspections.length + state.qualityRecords.length, t.assurance)}
            ${metric(state.safetyObservations.length, t.safety)}
            ${metric(state.fieldIssues.length, t.issues)}
            ${metric(state.punchItems.length, t.punchCloseout)}
          </div>
          ${controls(`${moduleButton("forms", "forms", uiText(state.locale, "Forms & Workflows", "فرم‌ها و گردش‌کار"))}${moduleButton("tools", "warning", uiText(state.locale, "Open control records", "بازکردن سوابق کنترل"))}`)}
          ${renderControlStage(state, t)}
        </div>`;
      break;
    case "reports":
      body = `<div class="cp-register-window cp-reports-window" data-reports-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Reports", "گزارش‌های پروژه"))}"></div>`;
      break;
    case "administration":
      body = `<div class="cp-register-window cp-administration-window" data-administration-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Administration", "مدیریت پروژه"))}"></div>`;
      break;
    case "exchange":
      body = `<div class="cp-register-window cp-exchange-window" data-exchange-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Import and Export", "ورود و خروجی پروژه"))}"></div>`;
      break;
    case "backup":
      body = `<div class="cp-register-window cp-backup-window" data-backup-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Backup and Recovery", "پشتیبان‌گیری و بازیابی پروژه"))}"></div>`;
      break;
    case "issues":
      body = `<div class="cp-register-window cp-issues-window" data-issues-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Issues", "مسائل پروژه"))}"></div>`;
      break;
    case "risks":
      body = `<div class="cp-register-window cp-risks-window" data-risks-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Risks", "ریسک‌های پروژه"))}"></div>`;
      break;
    case "thresholds":
      body = `<div class="cp-register-window cp-thresholds-window" data-thresholds-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Thresholds", "آستانه‌های پروژه"))}"></div>`;
      break;
    case "tracking":
      body = `<div class="cp-register-window cp-tracking-window" data-tracking-page role="region" aria-label="${escapeAttribute(uiText(state.locale, "Project Tracking", "رهگیری پروژه"))}"></div>`;
      break;
    case "settings":
      body = `
        <p>${escapeHtml(uiText(state.locale, "Project settings are edited through the existing authoritative project service.", "تنظیمات پروژه از طریق سرویس مرجع موجود پروژه ویرایش می‌شود."))}</p>
        ${controls(projectSettingsButton(state, t))}
        ${renderSettingsLayoutAdministration(state, options)}`;
      break;
    default:
      body = "";
  }
  return `<section id="${stageId}" class="cp-p6-module-stage" data-p6-module="${escapeAttribute(state.activeMenu)}" data-workspace-menu="${escapeAttribute(state.activeMenu)}">
    <header class="cp-p6-module-head"><div><h2>${escapeHtml(title)}</h2><span>${escapeHtml(status)}</span></div><span class="cp-p6-module-surface">${escapeHtml(uiText(state.locale, "Workspace page", "صفحهٔ محیط کار"))}</span></header>
    <div class="cp-p6-module-body">${body}</div>
  </section>`;
}

function moduleButton(action: string, icon: WorkspaceIconName, label: string): string {
  return `<button type="button" class="cp-p6-module-button" data-rail-action="${escapeAttribute(action)}" title="${escapeAttribute(label)}">${workspaceIcon(icon)}<span>${escapeHtml(label)}</span></button>`;
}

function projectSettingsButton(state: WorkspaceState, t: WorkspaceLabels): string {
  return `<button type="button" class="cp-p6-module-button" data-project-settings title="${escapeAttribute(t.projectSettings)}">${workspaceIcon("settings")}<span>${escapeHtml(t.projectSettings)}</span></button>`;
}

function renderModuleEmptyState(state: WorkspaceState): string {
  const locale = state.locale.split("-")[0] === "fa" ? "fa" : "en";
  const hasControlRecords = Boolean(state.controlSummary || state.smartGuide)
    || state.siteDailyLogs.length > 0
    || state.fieldIssues.length > 0
    || state.timecards.length > 0
    || state.equipmentReports.length > 0
    || state.changeNotices.length > 0
    || state.changeCases.length > 0
    || state.claims.length > 0
    || state.changeClaimImpacts.length > 0
    || state.inspections.length > 0
    || state.qualityRecords.length > 0
    || state.safetyObservations.length > 0
    || state.punchItems.length > 0;
  let copy: { title: string; message: string } | null = null;

  if (state.activeMenu === "progress") {
    copy = locale === "fa"
      ? { title: "نمای پیشرفت پروژه", message: "پیشرفت هر فعالیت از سرویس مشترک فعالیت خوانده و ویرایش می‌شود. برای ثبت یا تغییر فعالیت‌ها از جدول فعالیت‌ها و برای بازمحاسبهٔ تاریخ‌ها از اجرای زمان‌بندی استفاده کنید؛ در این صفحه درصد یا تاریخ ساختگی نمایش داده نمی‌شود." }
      : { title: "Project progress", message: "Activity progress is read from and edited through the shared activity service. Use the activity grid to add activities and Run Schedule to recalculate dates; this page does not invent percentages or dates." };
  } else if (state.activeMenu === "cost") {
    copy = locale === "fa"
      ? { title: "هزینه و جریان مالی", message: "نمای هزینه از هزینه‌ها، حساب‌های هزینه، دوره‌های مالی، مبناها و مدل خواندن مشترک ارزش کسب‌شده خوانده می‌شود. نمودارهای مالی تکمیلی هنوز در این پیش‌نمایش وجود ندارند و هیچ محاسبه‌ای در مرورگر انجام نمی‌شود." }
      : { title: "Cost & financial control", message: "The cost overview reads stored expenses, cost accounts, financial periods, baselines and the shared earned-value read model. Additional financial charts are not available in this preview, and no calculation is performed in the browser." };
  } else if (state.activeMenu === "control" && !hasControlRecords) {
    copy = locale === "fa"
      ? { title: "کنترل پروژه", message: "هنوز سابقه‌ای برای خلاصه کنترل، گزارش روزانه، بازرسی، مسئله، تغییر یا ادعا در دسترس نیست. با ثبت داده‌های معتبر، این بخش پر می‌شود." }
      : { title: "Project controls", message: "No control summary, daily log, inspection, issue, change or claim records are available yet. This area will populate when authoritative records are saved." };
  }

  if (!copy) return "";
  return `<section class="cp-panel cp-module-empty-state" data-workspace-menu="${state.activeMenu}" aria-live="polite"><h2>${escapeHtml(copy.title)}</h2><p>${escapeHtml(copy.message)}</p></section>`;
}

function renderFullNavigationMenu(state: WorkspaceState, icons: Record<WorkspaceState["activeMenu"], WorkspaceIconName>): string {
  const t = getWorkspaceLabels(state.locale);
  return `<nav class="cp-p6-flyout-tree" aria-label="${escapeAttribute(t.mainMenu)}">
    <div class="cp-p6-flyout-group"><span>${escapeHtml(uiText(state.locale, "Project workspace", "محیط پروژه"))}</span>
      ${menuButton("project", t.project, state, icons.project)}
      ${menuButton("wbs", uiText(state.locale, "WBS", "ساختار شکست"), state, icons.wbs)}
    </div>
    <div class="cp-p6-flyout-group"><span>${escapeHtml(uiText(state.locale, "Planning & execution", "برنامه‌ریزی و اجرا"))}</span>
      ${menuButton("schedule", t.schedule, state, icons.schedule)}
      ${menuButton("progress", t.progress, state, icons.progress)}
    </div>
    <div class="cp-p6-flyout-group"><span>${escapeHtml(uiText(state.locale, "Resources & cost", "منابع و هزینه"))}</span>
      ${menuButton("resources", t.resources, state, icons.resources)}
      ${menuButton("assignments", uiText(state.locale, "Assignments", "تخصیص‌ها"), state, icons.assignments)}
      ${menuButton("calendars", uiText(state.locale, "Calendars", "تقویم‌ها"), state, icons.calendars)}
      ${menuButton("roles", uiText(state.locale, "Roles", "نقش‌ها"), state, icons.roles)}
      ${menuButton("cost", t.cost, state, icons.cost)}
      ${menuButton("expenses", uiText(state.locale, "Expenses", "هزینه‌ها"), state, icons.expenses)}
    </div>
    <div class="cp-p6-flyout-group"><span>${escapeHtml(uiText(state.locale, "Project information", "اطلاعات پروژه"))}</span>
      ${menuButton("documents", t.documents, state, icons.documents)}
      ${menuButton("reports", t.reports, state, icons.reports)}
      ${menuButton("tracking", uiText(state.locale, "Tracking", "رهگیری"), state, icons.tracking)}
      ${menuButton("control", t.control, state, icons.control)}
      ${menuButton("thresholds", uiText(state.locale, "Thresholds", "آستانه‌ها"), state, icons.thresholds)}
      ${menuButton("risks", uiText(state.locale, "Risks", "ریسک‌ها"), state, icons.risks)}
      ${menuButton("issues", uiText(state.locale, "Issues", "مسائل"), state, icons.issues)}
    </div>
    <div class="cp-p6-flyout-group"><span>${escapeHtml(uiText(state.locale, "CUBI tools & administration", "ابزارها و مدیریت CUBI"))}</span>
      ${railActionButton("forms", uiText(state.locale, "Form Builder", "فرم‌ساز"), "forms")}
      ${menuButton("settings", t.settings, state, icons.settings)}
      ${menuButton("administration", uiText(state.locale, "Administration", "مدیریت"), state, icons.administration)}
      ${menuButton("exchange", uiText(state.locale, "Import / Export", "ورود / خروجی"), state, icons.exchange)}
      ${menuButton("backup", uiText(state.locale, "Backup / Recovery", "پشتیبان‌گیری / بازیابی"), state, icons.backup)}
      ${railActionButton("tools", uiText(state.locale, "Tools", "ابزارها"), "tools")}
    </div>
  </nav>`;
}

function renderNavigationSurface(state: WorkspaceState): string {
  const t = getWorkspaceLabels(state.locale);
  const item = getWorkspaceNavigation(state.activeMenu);
  const statusLabel = getWorkspaceNavigationStatusLabel(item, state.locale);
  const label = getWorkspaceNavigationLabel(item, state.locale);
  const links = navigationAnchors(item.key);

  return `<section class="cp-panel cp-navigation-surface" aria-label="${escapeAttribute(t.currentSurface)}" data-current-menu="${state.activeMenu}">
    <div><strong>${escapeHtml(label)}</strong><span data-surface-status="${item.status}">${escapeHtml(statusLabel)}</span></div>
    <nav aria-label="${escapeAttribute(label + " " + t.submenu)}">
      ${item.submenus.map((submenu, index) => {
        const anchor = links[index];
        return anchor
          ? navigationTargetAvailable(state, anchor) ? `<a class="cp-submenu-item" href="${escapeAttribute(anchor)}">${escapeHtml(getWorkspaceNavigationSubmenuLabel(item, index, state.locale))}</a>` : `<span class="cp-submenu-item" aria-disabled="true" data-submenu-status="preview">${escapeHtml(getWorkspaceNavigationSubmenuLabel(item, index, state.locale))}</span>`
          : `<span class="cp-submenu-item" aria-disabled="true" data-submenu-status="preview">${escapeHtml(getWorkspaceNavigationSubmenuLabel(item, index, state.locale))}</span>`;
      }).join("")}
    </nav>
  </section>`;
}

function navigationAnchors(menu: WorkspaceState["activeMenu"]): readonly (string | null)[] {
  switch (menu) {
    case "project":
      return ["#cp-project-wbs", "#cp-details", "#cp-interchange"];
    case "schedule":
      return ["#cp-activity-grid", "#cp-gantt", "#cp-reference-relationships", "#cp-reference-calendars", "#cp-schedule-options", "#cp-reference-resources", "#cp-reference-progress", "#cp-schedule-run", "#cp-formula-editor", "#cp-schedule-reference", "#cp-reference-options", "#cp-scheduling-reference-formulas", "#cp-scheduling-reference-documentation"];
    case "progress":
      return ["#cp-site-logs", "#cp-field-operations"];
    case "resources":
      return ["#cp-resource-capacity", "#cp-field-operations"];
    case "wbs":
    case "assignments":
    case "expenses":
    case "issues":
    case "documents":
    case "risks":
    case "thresholds":
    case "calendars":
    case "roles":
    case "tracking":
      return [];
    case "cost":
      return ["#cp-cost-overview", "#cp-cost-registers"];
    case "reports":
      return [];
    case "administration":
    case "exchange":
    case "backup":
      return [];
    case "control":
      return ["#cp-control-summary", "#cp-change-claim"];
    case "settings":
      return ["#cp-project-settings-open", "#cp-settings-panel"];

  }
}

function navigationTargetAvailable(state: WorkspaceState, anchor: string): boolean {
  switch (anchor) {
    case "#cp-site-logs":
      return state.siteDailyLogs.length > 0;
    case "#cp-field-operations":
      return state.fieldIssues.length > 0 || state.timecards.length > 0 || state.equipmentReports.length > 0;
    case "#cp-procurement":
      return state.procurementRecords.length > 0;
    case "#cp-change-claim":
      return state.changeNotices.length > 0 || state.changeCases.length > 0 || state.claims.length > 0 || state.changeClaimImpacts.length > 0 || state.documents.length > 0;
    case "#cp-control-summary":
      return state.controlSummary !== null;
    case "#cp-smart-guide":
      return state.smartGuide !== null;
    case "#cp-project-wbs":
      return state.visiblePanels.project_wbs;
    case "#cp-details":
      return state.visiblePanels.details;
    case "#cp-activity-grid":
      return state.visiblePanels.activity_grid;
    case "#cp-gantt":
      return state.visiblePanels.gantt;
    default:
      return true;
  }
}

type SchedulingReferenceRequirement = (typeof SCHEDULING_REFERENCE_CATALOG.requirements)[number];
type SchedulingReferenceFormula = (typeof SCHEDULING_REFERENCE_CATALOG.formulas)[number];
type SchedulingReferenceDocument = (typeof SCHEDULING_REFERENCE_CATALOG.documentation)[number];

function referenceStatusLabel(status: string, t: WorkspaceLabels): string {
  if (status === "MAPPED_NOT_PROVEN" || status.includes("PARITY_NOT_PROVEN")) return t.referenceMappedStatus;
  if (status === "KNOWN_GAP") return t.referenceGapStatus;
  if (status === "INVENTORY_REQUIRED") return t.referenceInventoryStatus;
  if (status === "CORE_RULES_EXTRACTED_NOT_FULL_PARITY_PROVEN" || status === "DOC_CORE_RULES_EXTRACTED") return t.referenceDocReviewedLabel;
  if (status === "TOPIC_MAP_PARTIAL" || status === "DOC_TOPIC_MAP_PARTIAL") return t.referenceDocPartialLabel;
  if (status === "INDEXED_NOT_LINE_REVIEWED" || status === "DOC_INDEXED_NOT_LINE_REVIEWED" || status === "PRODUCT_SCOPE_AND_DETAIL_REVIEW_PENDING" || status === "DOC_PRODUCT_SCOPE_PENDING") return t.referenceDocPendingLabel;
  return t.referenceDocPendingLabel;
}

function renderReferenceRequirement(item: SchedulingReferenceRequirement, t: WorkspaceLabels): string {
  const search = [item.id, item.area, item.feature, item.semantics, ...item.options, item.gap].join(" ").toLocaleLowerCase();
  return `<details class="cp-reference-entry" data-reference-search="${escapeAttribute(search)}">
    <summary><code>${escapeHtml(item.id)}</code><strong>${escapeHtml(item.feature)}</strong><span class="cp-reference-status is-${item.status.toLowerCase().replace(/[^a-z0-9-]/g, "-")}">${escapeHtml(referenceStatusLabel(item.status, t))}</span></summary>
    <div class="cp-reference-detail">
      <p><span class="cp-reference-field-label">${escapeHtml(t.referenceRuleLabel)}:</span> ${escapeHtml(item.semantics)}</p>
      ${item.options.length ? `<div><span class="cp-reference-field-label">${escapeHtml(t.referenceOptionsLabel)}:</span><ul>${item.options.map((option) => `<li>${escapeHtml(option)}</li>`).join("")}</ul></div>` : ""}
      ${item.gap ? `<p class="cp-reference-gap"><span class="cp-reference-field-label">${escapeHtml(t.referenceGapLabel)}:</span> ${escapeHtml(item.gap)}</p>` : ""}
    </div>
  </details>`;
}

function renderReferenceFormula(item: SchedulingReferenceFormula, t: WorkspaceLabels): string {
  const search = [item.id, item.feature, item.algorithm, ...item.inputs, ...item.options, item.calendarRules, ...item.edgeCases, item.gap].join(" ").toLocaleLowerCase();
  return `<details class="cp-reference-entry" data-reference-search="${escapeAttribute(search)}">
    <summary><code>${escapeHtml(item.id)}</code><strong>${escapeHtml(item.feature)}</strong><span class="cp-reference-status">${escapeHtml(t.referenceFormulaStatus)}</span></summary>
    <div class="cp-reference-detail">
      <p><span class="cp-reference-field-label">${escapeHtml(t.referenceRuleLabel)}:</span> ${escapeHtml(item.algorithm)}</p>
      ${item.inputs.length ? `<div><span class="cp-reference-field-label">${escapeHtml(t.referenceInputsLabel)}:</span><ul>${item.inputs.map((value) => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
      ${item.options.length ? `<div><span class="cp-reference-field-label">${escapeHtml(t.referenceOptionsLabel)}:</span><ul>${item.options.map((value) => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
      ${item.calendarRules ? `<p><span class="cp-reference-field-label">${escapeHtml(t.referenceCalendarRulesLabel)}:</span> ${escapeHtml(item.calendarRules)}</p>` : ""}
      ${item.edgeCases.length ? `<div><span class="cp-reference-field-label">${escapeHtml(t.referenceEdgeCasesLabel)}:</span><ul>${item.edgeCases.map((value) => `<li>${escapeHtml(value)}</li>`).join("")}</ul></div>` : ""}
      ${item.gap ? `<p class="cp-reference-gap"><span class="cp-reference-field-label">${escapeHtml(t.referenceGapLabel)}:</span> ${escapeHtml(item.gap)}</p>` : ""}
    </div>
  </details>`;
}

function renderReferenceDocument(item: SchedulingReferenceDocument, t: WorkspaceLabels): string {
  const search = [item.id, item.title, item.scope, item.status, item.reviewed, item.remaining, ...item.requirements].join(" ").toLocaleLowerCase();
  return `<details class="cp-reference-entry" data-reference-search="${escapeAttribute(search)}">
    <summary><code>${escapeHtml(item.id)}</code><strong>${escapeHtml(item.title)}</strong><span class="cp-reference-status">${escapeHtml(referenceStatusLabel(item.status, t))}</span></summary>
    <div class="cp-reference-detail">
      <p><span class="cp-reference-field-label">${escapeHtml(t.referenceReviewLabel)}:</span> ${escapeHtml(item.scope)} — ${escapeHtml(referenceStatusLabel(item.status, t))}</p>
      ${item.reviewed ? `<p>${escapeHtml(item.reviewed)}</p>` : ""}
      ${item.requirements.length ? `<p><span class="cp-reference-field-label">${escapeHtml(t.referenceLinkedReqLabel)}:</span> ${escapeHtml(item.requirements.join(", "))}</p>` : ""}
      ${item.remaining ? `<p class="cp-reference-gap"><span class="cp-reference-field-label">${escapeHtml(t.referenceRemainingLabel)}:</span> ${escapeHtml(item.remaining)}</p>` : ""}
    </div>
  </details>`;
}

function renderSchedulingReference(_locale: string, t: WorkspaceLabels, visible = true): string {
  const used = new Set<string>();
  const groupDefs: { id: string; label: string; includes: (item: SchedulingReferenceRequirement) => boolean }[] = [
    { id: "relationships", label: t.referenceRelationshipsGroupLabel, includes: (item) => ["SCH-007", "SCH-008", "SCH-012"].includes(item.id) || item.area.toLowerCase().includes("relationships") },
    { id: "calendars", label: t.referenceCalendarsGroupLabel, includes: (item) => item.id.startsWith("CAL-") },
    { id: "options", label: t.referenceOptionsGroupLabel, includes: (item) => ["SCH-001", "SCH-002", "SCH-003", "SCH-004", "SCH-005", "SCH-006", "SCH-009", "SCH-010", "SCH-011", "SCH-013", "SCH-014", "PREF-001"].includes(item.id) },
    { id: "resources", label: t.referenceResourcesGroupLabel, includes: (item) => item.id.startsWith("RES-") || item.id.startsWith("ROLE-") || item.id.startsWith("ANALYSIS-") },
    { id: "progress", label: t.referenceProgressGroupLabel, includes: (item) => item.id.startsWith("PROG-") || item.id.startsWith("BAS-") || item.id.startsWith("EVM-") },
  ];
  const groupHtml = groupDefs.map((group) => {
    const entries = SCHEDULING_REFERENCE_CATALOG.requirements.filter((item) => !used.has(item.id) && group.includes(item));
    entries.forEach((item) => used.add(item.id));
    return `<section id="cp-reference-${group.id}" class="cp-reference-group" data-reference-group><h3>${escapeHtml(group.label)} <span>${entries.length}</span></h3>${entries.map((item) => renderReferenceRequirement(item, t)).join("") || `<p class="cp-empty">${escapeHtml(t.referenceNoMatches)}</p>`}</section>`;
  }).join("");
  const remaining = SCHEDULING_REFERENCE_CATALOG.requirements.filter((item) => !used.has(item.id));
  return `<section id="cp-scheduling-reference" class="cp-panel cp-scheduling-reference" ${visible ? "" : "hidden"} dir="${_locale.startsWith("fa") ? "rtl" : "ltr"}" aria-labelledby="cp-scheduling-reference-title">
    <header class="cp-reference-header">
      <div><h2 id="cp-scheduling-reference-title">${escapeHtml(t.referenceTitle)}</h2><p>${escapeHtml(t.referenceDescription)}</p></div>
      <div class="cp-reference-version"><span>${escapeHtml(t.referenceVersion)} ${escapeHtml(SCHEDULING_REFERENCE_CATALOG.version)}</span><span>${escapeHtml(t.referenceAsOf)} ${escapeHtml(SCHEDULING_REFERENCE_CATALOG.asOf)}</span></div>
    </header>
    <p class="cp-reference-notice">${escapeHtml(t.referenceReviewNotice)}</p>
    <div class="cp-reference-metrics" aria-label="${escapeAttribute(t.referenceTitle)}">
      <div><strong>${SCHEDULING_REFERENCE_CATALOG.requirements.length}</strong><span>${escapeHtml(t.referenceRequirementCount)}</span></div>
      <div><strong>${SCHEDULING_REFERENCE_CATALOG.formulas.length}</strong><span>${escapeHtml(t.referenceFormulaCount)}</span></div>
      <div><strong>${SCHEDULING_REFERENCE_CATALOG.documentation.length}</strong><span>${escapeHtml(t.referenceDocumentationCount)}</span></div>
    </div>
    <label class="cp-reference-search"><span>${escapeHtml(t.referenceSearch)}</span><input type="search" data-reference-search-input placeholder="${escapeAttribute(t.referenceSearchPlaceholder)}" /></label>
    <p class="cp-reference-empty" data-reference-no-matches hidden>${escapeHtml(t.referenceNoMatches)}</p>
    <section id="cp-reference-catalog" class="cp-reference-group" data-reference-group><h3>${escapeHtml(t.referenceCatalogGroupLabel)} <span>${remaining.length}</span></h3>${remaining.map((item) => renderReferenceRequirement(item, t)).join("")}</section>
    ${groupHtml}
    <section id="cp-scheduling-reference-formulas" class="cp-reference-group" data-reference-group><h3>${escapeHtml(t.referenceFormulaGroupLabel)} <span>${SCHEDULING_REFERENCE_CATALOG.formulas.length}</span></h3>${SCHEDULING_REFERENCE_CATALOG.formulas.map((item) => renderReferenceFormula(item, t)).join("")}</section>
    <section id="cp-scheduling-reference-documentation" class="cp-reference-group" data-reference-group><h3>${escapeHtml(t.referenceDocumentationGroupLabel)} <span>${SCHEDULING_REFERENCE_CATALOG.documentation.length}</span></h3>${SCHEDULING_REFERENCE_CATALOG.documentation.map((item) => renderReferenceDocument(item, t)).join("")}</section>
  </section>`;
}

function renderSmartGuide(
  guide: WorkspaceState["smartGuide"],
  label: string,
  t: WorkspaceLabels,
): string {
  if (!guide) return "";

  const findings = guide.findings.length
    ? guide.findings
        .slice(0, 5)
        .map((finding) =>
          `<article class="cp-control-finding is-${escapeAttribute(finding.severity)}">
            <div class="cp-control-finding-title">${escapeHtml(finding.title_key)}</div>
            <div class="cp-control-finding-detail">${escapeHtml(finding.detail_key)}</div>
          </article>`,
        )
        .join("")
    : '<div class="cp-empty">—</div>';

  const actions = guide.proposedActions.length
    ? guide.proposedActions
        .map(
          (action) =>
            `<article class="cp-field-card" data-ai-action-id="${escapeAttribute(action.actionId)}">
              <strong>${escapeHtml(action.titleKey)}</strong>
              <span>${escapeHtml(action.actionType)}</span>
              <span>${escapeHtml(action.requiresApproval ? t.humanApprovalRequired : t.noApprovalFlag)}</span>
              <span>${action.sourceCount} ${escapeHtml(t.sourceUnit)}</span>
            </article>`,
        )
        .join("")
    : '<div class="cp-empty">—</div>';

  return `
    <section id="cp-smart-guide" class="cp-panel cp-smart-guide" aria-label="${escapeAttribute(label)}" data-workspace-menu="control reports">
      <div class="cp-control-heading">
        <div>
          <h2>${escapeHtml(label)}</h2>
          <div class="cp-control-result">${escapeHtml(guide.summaryKey)}</div>
        </div>
        <span>${escapeHtml(guide.locale)} · ${escapeHtml(guide.module)}</span>
      </div>
      <div class="cp-field-grid">
        <div>
          <h3>${escapeHtml(t.findings)}</h3>
          <div class="cp-field-list">${findings}</div>
        </div>
        <div>
          <h3>${escapeHtml(t.proposedActions)}</h3>
          <div class="cp-field-list">${actions}</div>
        </div>
        <div>
          <h3>${escapeHtml(t.traceability)}</h3>
          <div class="cp-control-metrics">
            <div class="cp-control-metric"><span>${escapeHtml(t.sources)}</span><strong>${guide.sourceCount}</strong></div>
            <div class="cp-control-metric"><span>${escapeHtml(t.approvalRequired)}</span><strong>${guide.approvalRequiredCount}</strong></div>
          </div>
        </div>
      </div>
    </section>
  `;
}

function renderControlStage(state: WorkspaceState, t: WorkspaceLabels): string {
  const locale = state.locale;
  const summary = state.controlSummary;
  if (!summary) {
    return `<section class="cp-control-stage-summary" aria-label="${escapeAttribute(t.controlSummary)}">
      <div class="cp-control-summary-empty">${escapeHtml(uiText(locale, "No control-intelligence snapshot is loaded for this project revision. The record counts above come only from the workspace read model; no analysis is calculated in the browser.", "هیچ تصویر لحظه‌ای از هوش کنترل برای این ویرایش پروژه بارگذاری نشده است. شمارش‌های بالا فقط از مدل خواندن محیط کار می‌آیند و هیچ تحلیلی در مرورگر محاسبه نمی‌شود."))}</div>
    </section>`;
  }
  const metrics = Object.entries(summary.metrics)
    .map(([key, value]) => `<div class="cp-control-metric"><span>${escapeHtml(key)}</span><strong>${escapeHtml(String(value))}</strong></div>`)
    .join("");
  const findings = summary.findings.length
    ? summary.findings.map((finding) => `<article class="cp-control-finding is-${escapeHtml(finding.severity)}">
        <div class="cp-control-finding-title">${escapeHtml(finding.title_key)}</div>
        <div class="cp-control-finding-detail">${escapeHtml(finding.detail_key)}</div>
        <div class="cp-control-finding-meta">${escapeHtml(finding.domain)} · ${escapeHtml(finding.severity)} · ${finding.source_refs.length} ${escapeHtml(t.sourceUnit)}</div>
      </article>`).join("")
    : `<div class="cp-empty">—</div>`;
  const actions = summary.proposedActions.length
    ? `<div class="cp-control-actions">${summary.proposedActions.map((action) => `<article class="cp-control-action">
        <strong>${escapeHtml(action.title_key)}</strong>
        <span>${escapeHtml(action.action_type)} · ${action.requires_approval ? escapeHtml(t.approvalRequired) : escapeHtml(t.noApprovalFlag)}</span>
      </article>`).join("")}</div>`
    : `<div class="cp-empty">—</div>`;
  return `<section class="cp-control-stage-summary" aria-label="${escapeAttribute(t.controlSummary)}">
    <div class="cp-control-heading">
      <div><h3>${escapeHtml(t.controlSummary)}</h3><div class="cp-control-result">${escapeHtml(summary.resultId)}</div></div>
      <time datetime="${escapeAttribute(summary.generatedAt)}">${escapeHtml(summary.generatedAt)}</time>
    </div>
    <div class="cp-control-section"><h4>${escapeHtml(t.metrics)}</h4><div class="cp-control-metrics">${metrics || '<div class="cp-empty">—</div>'}</div></div>
    <div class="cp-control-section"><h4>${escapeHtml(t.findings)}</h4><div class="cp-control-findings">${findings}</div></div>
    <div class="cp-control-section"><h4>${escapeHtml(t.proposedActions)}</h4>${actions}</div>
    <p class="cp-register-notice">${escapeHtml(uiText(locale, "Metrics, findings and proposed actions are rendered from the control-room read model for this project revision. This page performs no client-side analysis and invents no finding.", "شاخص‌ها، یافته‌ها و اقدامات پیشنهادی از مدل خواندن اتاق کنترل برای این ویرایش پروژه نمایش داده می‌شوند. این صفحه هیچ تحلیلی در مرورگر انجام نمی‌دهد و هیچ یافته‌ای نمی‌سازد."))}</p>
  </section>`;
}

function renderControlSummary(
  summary: WorkspaceState["controlSummary"],
  summaryLabel: string,
  metricsLabel: string,
  findingsLabel: string,
): string {
  if (!summary) return "";

  const metrics = Object.entries(summary.metrics)
    .map(([key, value]) => `<div class="cp-control-metric"><span>${escapeHtml(key)}</span><strong>${escapeHtml(String(value))}</strong></div>`)
    .join("");

  const findings = summary.findings.length
    ? summary.findings.map((finding) => `
        <article class="cp-control-finding is-${finding.severity}">
          <div class="cp-control-finding-title">${escapeHtml(finding.title_key)}</div>
          <div class="cp-control-finding-detail">${escapeHtml(finding.detail_key)}</div>
        </article>`).join("")
    : "<div class=\"cp-empty\">—</div>";

  return `
    <section id="cp-control-summary" class="cp-panel cp-control-summary" aria-label="${escapeAttribute(summaryLabel)}" data-workspace-menu="control reports">
      <div class="cp-control-heading">
        <div>
          <h2>${escapeHtml(summaryLabel)}</h2>
          <div class="cp-control-result">${escapeHtml(summary.resultId)}</div>
        </div>
        <time datetime="${escapeAttribute(summary.generatedAt)}">${escapeHtml(summary.generatedAt)}</time>
      </div>
      <div class="cp-control-section">
        <h3>${escapeHtml(metricsLabel)}</h3>
        <div class="cp-control-metrics">${metrics || '<div class="cp-empty">—</div>'}</div>
      </div>
      <div class="cp-control-section">
        <h3>${escapeHtml(findingsLabel)}</h3>
        <div class="cp-control-findings">${findings}</div>
      </div>
    </section>
  `;
}

function renderSiteDailyLogs(
  logs: WorkspaceState["siteDailyLogs"],
  label: string,
): string {
  if (!logs.length) return "";

  return `
    <section id="cp-site-logs" class="cp-panel cp-site-logs" aria-label="${escapeAttribute(label)}" data-workspace-menu="progress">
      <div class="cp-control-heading">
        <div><h2>${escapeHtml(label)}</h2></div>
      </div>
      <div class="cp-site-log-list">
        ${logs.map((log) => `
          <article class="cp-site-log" data-log-id="${escapeAttribute(log.logId)}">
            <div class="cp-site-log-meta">
              <strong>${escapeHtml(log.locationKey)}</strong>
              <span>${escapeHtml(log.logDate)}</span>
              <span>${escapeHtml(log.status)}</span>
            </div>
            <div class="cp-site-log-entries">
              ${log.entries.map((entry) => `
                <div class="cp-site-log-entry">
                  <span>${escapeHtml(entry.category)}</span>
                  <span>${escapeHtml(entry.text_key)}</span>
                  ${entry.quantity !== null ? `<span>${escapeHtml(entry.quantity)} ${escapeHtml(entry.unit ?? "")}</span>` : ""}
                </div>`).join("")}
            </div>
          </article>`).join("")}
      </div>
    </section>
  `;
}

function renderFieldOperations(
  fieldIssues: WorkspaceState["fieldIssues"],
  timecards: WorkspaceState["timecards"],
  equipmentReports: WorkspaceState["equipmentReports"],
  t: WorkspaceLabels,
): string {
  if (!fieldIssues.length && !timecards.length && !equipmentReports.length) return "";

  const issues = fieldIssues.length
    ? fieldIssues.map((issue) => `
        <div class="cp-field-card" data-field-issue-id="${escapeAttribute(issue.issueId)}">
          <strong>${escapeHtml(issue.titleKey)}</strong>
          <span>${escapeHtml(issue.category)}</span>
          <span>${escapeHtml(issue.severity)} · ${escapeHtml(issue.status)}</span>
          <span>${escapeHtml(issue.locationKey ?? "—")}</span>
          <span>${issue.activityIds.length} ${escapeHtml(t.activityLinkUnit)} · ${issue.evidenceCount} ${escapeHtml(t.evidenceUnit)}</span>
        </div>`).join("")
    : '<div class="cp-empty">—</div>';

  const attendance = timecards.length
    ? timecards.map((card) => `
        <div class="cp-field-card" data-timecard-id="${escapeAttribute(card.timecardId)}">
          <strong>${escapeHtml(card.personId)}</strong>
          <span>${escapeHtml(card.workplaceKey)}</span>
          <span>${escapeHtml(card.attendanceStatus)}</span>
          <span>${escapeHtml(card.logDate)}</span>
        </div>`).join("")
    : '<div class="cp-empty">—</div>';

  const equipment = equipmentReports.length
    ? equipmentReports.map((report) => `
        <div class="cp-field-card" data-equipment-report-id="${escapeAttribute(report.reportId)}">
          <strong>${escapeHtml(report.equipmentId)}</strong>
          <span>${escapeHtml(report.workplaceKey)}</span>
          <span>${escapeHtml(report.status)}</span>
          ${report.breakdownCauseKey ? `<span>${escapeHtml(report.breakdownCauseKey)}</span>` : ""}
          ${report.meterHours !== null ? `<span>${escapeHtml(report.meterHours)} h</span>` : ""}
        </div>`).join("")
    : '<div class="cp-empty">—</div>';

  return `
    <section id="cp-field-operations" class="cp-panel cp-field-ops" aria-label="${escapeAttribute(t.issues + " / " + t.attendance + " / " + t.equipment)}" data-workspace-menu="progress resources">
      <div class="cp-field-grid">
        <div>
          <h2>${escapeHtml(t.issues)}</h2>
          <div class="cp-field-list">${issues}</div>
        </div>
        <div>
          <h2>${escapeHtml(t.attendance)}</h2>
          <div class="cp-field-list">${attendance}</div>
        </div>
        <div>
          <h2>${escapeHtml(t.equipment)}</h2>
          <div class="cp-field-list">${equipment}</div>
        </div>
      </div>
    </section>
  `;
}

function renderFieldAssurance(
  inspections: WorkspaceState["inspections"],
  qualityRecords: WorkspaceState["qualityRecords"],
  safetyObservations: WorkspaceState["safetyObservations"],
  punchItems: WorkspaceState["punchItems"],
  label: string,
  t: WorkspaceLabels,
): string {
  if (!inspections.length && !qualityRecords.length && !safetyObservations.length && !punchItems.length) return "";

  return `
    <section class="cp-panel cp-field-assurance" aria-label="${escapeAttribute(label)}" data-workspace-menu="control">
      <h2>${escapeHtml(label)}</h2>
      <div class="cp-field-assurance-grid">
        <div>
          <h3>${escapeHtml(t.inspections)}</h3>
          ${inspections.length ? inspections.map((item) => `
            <article class="cp-field-card">
              <strong>${escapeHtml(item.inspectionTypeKey)}</strong>
              <span>${escapeHtml(item.subjectId)}</span>
              <span>${escapeHtml(item.result)} · ${escapeHtml(item.status)}</span>
              <span>${item.checklist.length} ${escapeHtml(t.itemUnit)}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
        <div>
          <h3>${escapeHtml(t.qualityNcr)}</h3>
          ${qualityRecords.length ? qualityRecords.map((item) => `
            <article class="cp-field-card is-${escapeAttribute(item.severity)}">
              <strong>${escapeHtml(item.titleKey)}</strong>
              <span>${escapeHtml(item.categoryKey)}</span>
              <span>${escapeHtml(item.severity)} · ${escapeHtml(item.status)}</span>
              <span>${item.evidenceCount} ${escapeHtml(t.evidenceUnit)} · ${escapeHtml(item.correctiveActionKey ?? "—")}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
        <div>
          <h3>${escapeHtml(t.safety)}</h3>
          ${safetyObservations.length ? safetyObservations.map((item) => `
            <article class="cp-field-card is-${escapeAttribute(item.severity)}">
              <strong>${escapeHtml(item.titleKey)}</strong>
              <span>${escapeHtml(item.categoryKey)}</span>
              <span>${escapeHtml(item.severity)} · ${escapeHtml(item.status)}</span>
              <span>${escapeHtml(item.locationKey ?? "—")}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
        <div>
          <h3>${escapeHtml(t.punchCloseout)}</h3>
          ${punchItems.length ? punchItems.map((item) => `
            <article class="cp-field-card">
              <strong>${escapeHtml(item.titleKey)}</strong>
              <span>${escapeHtml(item.priority)} · ${escapeHtml(item.status)}</span>
              <span>${escapeHtml(item.locationKey ?? "—")}</span>
              <span>${escapeHtml(t.due)}: ${escapeHtml(item.dueDate ?? "—")}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
      </div>
    </section>
  `;
}

function renderProcurement(
  records: WorkspaceState["procurementRecords"],
  label: string,
  t: WorkspaceLabels,
): string {
  if (!records.length) return "";

  return `
    <section id="cp-procurement" class="cp-panel cp-procurement" aria-label="${escapeAttribute(label)}" data-workspace-menu="resources cost">
      <div class="cp-control-heading">
        <div><h2>${escapeHtml(label)}</h2></div>
      </div>
      <div class="cp-field-list">
        ${records.map((record) => `
          <article class="cp-field-card" data-procurement-id="${escapeAttribute(record.id)}">
            <div class="cp-field-card-meta">
              <strong>${escapeHtml(record.id)}</strong>
              <span>${escapeHtml(record.type)}</span>
              <span>${escapeHtml(record.status)}</span>
            </div>
            ${record.supplierId ? `<div>${escapeHtml(t.supplier)}: ${escapeHtml(record.supplierId)}</div>` : ""}
            ${record.referenceId ? `<div>${escapeHtml(t.reference)}: ${escapeHtml(record.referenceId)}</div>` : ""}
            ${record.amount !== null ? `<div>${escapeHtml(t.amount)}: ${escapeHtml(record.amount)} ${escapeHtml(record.currency ?? "")}</div>` : ""}
            <div>${record.itemCount} ${escapeHtml(t.itemUnit)} · ${record.activityIds.length} ${escapeHtml(t.activityLinkUnit)} · ${record.evidenceCount} ${escapeHtml(t.evidenceUnit)}</div>
            ${record.approvalRef ? `<div>${escapeHtml(t.approval)}: ${escapeHtml(record.approvalRef)}</div>` : ""}
            ${record.date ? `<div>${escapeHtml(t.date)}: ${escapeHtml(record.date)}</div>` : ""}
          </article>`).join("")}
      </div>
    </section>
  `;
}

function renderChangeClaimControl(
  notices: WorkspaceState["changeNotices"],
  changes: WorkspaceState["changeCases"],
  claims: WorkspaceState["claims"],
  impacts: WorkspaceState["changeClaimImpacts"],
  label: string,
  documents: WorkspaceState["documents"] = [],
  t: WorkspaceLabels,
): string {
  if (!notices.length && !changes.length && !claims.length && !impacts.length && !documents.length) return "";

  const documentSection = documents.length === 0
    ? ""
    : `<section id="cp-documents" class="control-room-section" data-section="documents" data-workspace-menu="documents">
      <h2>${escapeHtml(t.documents)}</h2>
      <div class="control-room-cards">
        ${documents.map((document) => `<article class="control-room-card">
          <strong>${escapeHtml(document.documentId)}</strong>
          <span>${escapeHtml(document.title)}</span>
          <span>${escapeHtml(document.resourceType)} · ${escapeHtml(document.status)} · Rev ${document.revision}</span>
          <small>${document.linkedEntityRefs.length} ${escapeHtml(t.linkedReferenceUnit)} · ${escapeHtml(document.hasStorageRef ? t.stored : t.noStorage)}</small>
        </article>`).join("")}
      </div>
    </section>`;

  const renderRefs = (values: readonly string[]) =>
    values.length ? values.map((value) => `<span class="cp-ref">${escapeHtml(value)}</span>`).join(" ") : "—";

  return `
    <section id="cp-change-claim" class="cp-panel cp-change-claim" aria-label="${escapeAttribute(label)}" data-workspace-menu="control cost documents">
      <h2>${escapeHtml(label)}</h2>
      <div class="cp-change-claim-grid">
        <div data-workspace-menu="control cost">
          <h3>${escapeHtml(t.notices)}</h3>
          ${notices.length ? notices.map((item) => `
            <article class="cp-field-card">
              <strong>${escapeHtml(item.titleKey)}</strong>
              <span>${escapeHtml(item.noticeType)} · ${escapeHtml(item.status)}</span>
              <span>${escapeHtml(t.scheduleLabel)}: ${renderRefs(item.scheduleRefs)}</span>
              <span>${escapeHtml(t.costLabel)}: ${renderRefs(item.costRefs)}</span>
              <span>${item.evidenceCount} ${escapeHtml(t.evidenceUnit)} · ${escapeHtml(t.approval)}: ${item.approvalRequired ? escapeHtml(t.approvalRequired) : escapeHtml(t.noApprovalFlag)}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
        <div data-workspace-menu="control cost">
          <h3>${escapeHtml(t.changeCases)}</h3>
          ${changes.length ? changes.map((item) => `
            <article class="cp-field-card">
              <strong>${escapeHtml(item.titleKey)}</strong>
              <span>${escapeHtml(item.changeType)} · ${escapeHtml(item.status)}</span>
              <span>${escapeHtml(t.noticeLabel)}: ${escapeHtml(item.originatingNoticeId ?? "—")}</span>
              <span>${escapeHtml(t.scheduleLabel)}: ${renderRefs(item.scheduleRefs)}</span>
              <span>${escapeHtml(t.impactLinkLabel)}: ${item.impactLinkIds.length} · ${escapeHtml(t.approval)}: ${item.approvalRequired ? escapeHtml(t.approvalRequired) : escapeHtml(t.noApprovalFlag)}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
        <div data-workspace-menu="control cost">
          <h3>${escapeHtml(t.claims)}</h3>
          ${claims.length ? claims.map((item) => `
            <article class="cp-field-card">
              <strong>${escapeHtml(item.titleKey)}</strong>
              <span>${escapeHtml(item.claimType)} · ${escapeHtml(item.status)}</span>
              <span>${escapeHtml(t.changeLabel)}: ${escapeHtml(item.changeId ?? "—")}</span>
              <span>${escapeHtml(t.entitlement)}: ${escapeHtml(item.entitlementReference ?? "—")}</span>
              <span>${escapeHtml(t.decision)}: ${escapeHtml(item.decisionReference ?? "—")}</span>
              <span>${item.evidenceCount} ${escapeHtml(t.evidenceUnit)}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
        <div data-workspace-menu="control cost">
          <h3>${escapeHtml(t.impactLinks)}</h3>
          ${impacts.length ? impacts.map((item) => `
            <article class="cp-field-card">
              <strong>${escapeHtml(item.recordType)} · ${escapeHtml(item.recordId)}</strong>
              <span>${escapeHtml(item.impactedDomain)} / ${escapeHtml(item.impactedEntityType)} / ${escapeHtml(item.impactedEntityId)}</span>
              <span>${escapeHtml(item.impactType)}</span>
              <span>${escapeHtml(t.scheduleLabel)}: ${escapeHtml(item.scheduleReference ?? "—")}</span>
              <span>${escapeHtml(t.costLabel)}: ${escapeHtml(item.costReference ?? "—")}</span>
              <span>${escapeHtml(t.approval)}: ${item.requiresApplicationApproval ? escapeHtml(t.approvalRequired) : escapeHtml(t.noApprovalFlag)}</span>
            </article>`).join("") : '<div class="cp-empty">—</div>'}
        </div>
      </div>
    </section>
  `;
}

function renderActivityFilterSort(
  state: WorkspaceState,
  counts: ActivityCounts,
  t: WorkspaceLabels,
  groupCount: number,
  filterState?: { filterIds: string; mode: string; title: string; stateLabel: string },
): string {
  const sort = state.activitySort;
  const treeActions = state.activityGroupBy === "wbs" && state.wbsNodes.length > 0
    ? `<span class="cp-activity-tree-actions" role="group" aria-label="${escapeAttribute(uiText(state.locale, "WBS hierarchy", "سلسله‌مراتب ساختار شکست"))}">
      <button type="button" data-wbs-expand-all title="${escapeAttribute(uiText(state.locale, "Expand all WBS branches", "بازکردن همهٔ شاخه‌های ساختار شکست"))}" aria-label="${escapeAttribute(uiText(state.locale, "Expand all", "بازکردن همه"))}">${workspaceIcon("expand")}</button>
      <button type="button" data-wbs-collapse-all title="${escapeAttribute(uiText(state.locale, "Collapse all WBS branches", "بستن همهٔ شاخه‌های ساختار شکست"))}" aria-label="${escapeAttribute(uiText(state.locale, "Collapse all", "بستن همه"))}" ${groupCount ? "" : "disabled"}>${workspaceIcon("collapse")}</button>
      <button type="button" data-wbs-collapse-to title="${escapeAttribute(uiText(state.locale, "Collapse To…", "بستن تا…"))}" aria-label="${escapeAttribute(uiText(state.locale, "Collapse To", "بستن تا"))}" ${groupCount ? "" : "disabled"}>${workspaceIcon("collapseTo")}</button>
    </span>`
    : "";
  const direction = sort?.direction ?? "asc";
  const options = [
    `<option value="wbs"${sort?.columnId === "wbs" ? " selected" : ""}>${escapeHtml(t.activityWbs)}</option>`,
    ...state.columns
      .filter((column) => column.id !== "wbs")
      .map((column) => {
        const selected = sort?.columnId === column.id ? " selected" : "";
        return `<option value="${escapeAttribute(column.id)}"${selected}>${escapeHtml(localizeWorkspaceLabel(state.locale, activeIndustryLabel(column.label)))}</option>`;
      }),
  ].join("");
  // Select All covers the whole current scope, including branches that are
  // collapsed, so a filtered or grouped table cannot silently select only the
  // rows the DOM happens to paint.
  const selectAllTitle = uiText(
    state.locale,
    `Select all ${counts.searchMatched} activities in the current filter and search scope; collapsed rows are included`,
    `انتخاب همهٔ ${counts.searchMatched} فعالیت در محدودهٔ فیلتر و جست‌وجوی فعلی؛ ردیف‌های جمع‌شده نیز شامل می‌شوند`,
  );
  return `<div class="cp-activity-toolbar" role="search">
    <label class="cp-activity-filter">
      <span>${escapeHtml(t.activityFilter)}</span>
      <input type="search" data-activity-filter value="${escapeAttribute(state.activityFilter)}" placeholder="${escapeAttribute(t.activityFilterPlaceholder)}" autocomplete="off" spellcheck="false">
    </label>
    <label class="cp-activity-group">
      <span>${escapeHtml(t.groupBy)}</span>
      <select data-activity-group aria-label="${escapeAttribute(t.groupBy)}">
        <option value="none"${state.activityGroupLevels.length === 0 ? " selected" : ""}>${escapeHtml(t.groupNone)}</option>
        <option value="wbs"${state.activityGroupLevels[0]?.fieldId === "wbs" ? " selected" : ""}>${escapeHtml(t.activityWbs)}</option>
        ${WORKSPACE_GROUP_FIELDS.filter((field) => field.id !== "wbs").map((field) =>
          `<option value="${escapeAttribute(field.id)}"${state.activityGroupLevels[0]?.fieldId === field.id ? " selected" : ""}>${escapeHtml(groupFieldLabel(field.id, state.locale))}</option>`).join("")}
      </select>
    </label>
    <label class="cp-activity-sort">
      <span>${escapeHtml(t.activitySort)}</span>
      <select data-activity-sort aria-label="${escapeAttribute(t.activitySort)}">
        <option value=""${sort ? "" : " selected"}>${escapeHtml(t.sortNone)}</option>
        ${options}
      </select>
    </label>
    <button type="button" data-activity-sort-direction title="${escapeAttribute(direction === "asc" ? t.sortAscending : t.sortDescending)}" aria-label="${escapeAttribute(direction === "asc" ? t.sortAscending : t.sortDescending)}" ${sort ? "" : "disabled"}>${direction === "asc" ? "↑" : "↓"}</button>
    ${treeActions}
    ${filterState ? `<output class="cp-activity-filter-state" data-active-filter="${escapeAttribute(filterState.filterIds)}" data-filter-mode="${escapeAttribute(filterState.mode)}" title="${escapeAttribute(filterState.title)}">${escapeHtml(t.activityFilter)}: ${escapeHtml(filterState.stateLabel)}</output>` : ""}
    <span class="cp-activity-scope-actions" role="group" aria-label="${escapeAttribute(uiText(state.locale, "Selection and export", "انتخاب و خروجی"))}">
      <button type="button" class="cp-activity-select-all" data-activity-select-all title="${escapeAttribute(selectAllTitle)}" aria-label="${escapeAttribute(uiText(state.locale, "Select all activities in scope", "انتخاب همهٔ فعالیت‌های محدوده"))}" ${counts.searchMatched ? "" : "disabled"}>${escapeHtml(uiText(state.locale, "Select All", "انتخاب همه"))}</button>
      <button type="button" data-activity-export-open title="${escapeAttribute(uiText(state.locale, "Export all, filtered or selected activities", "خروجی همه، فیلترشده یا انتخاب‌شده"))}" aria-label="${escapeAttribute(uiText(state.locale, "Export activities", "خروجی فعالیت‌ها"))}" ${counts.total ? "" : "disabled"}>${escapeHtml(uiText(state.locale, "Export…", "خروجی…"))}</button>
    </span>
    <span class="cp-activity-counts" data-activity-counts
      data-count-total="${counts.total}" data-count-filter="${counts.filterMatched}"
      data-count-search="${counts.searchMatched}" data-count-visible="${counts.visible}"
      data-count-selected="${counts.selected}" data-count-selected-scope="${counts.selectedInScope}" aria-live="polite">
      <output data-activity-count title="${escapeAttribute(uiText(state.locale, "Painted rows / project activities", "ردیف‌های نمایش‌داده‌شده / فعالیت‌های پروژه"))}">${counts.visible} / ${counts.total} ${escapeHtml(t.matchingActivities)}</output>
      <span data-count-item="total" title="${escapeAttribute(uiText(state.locale, "Activities in the allowed project read model", "فعالیت‌های مدل خواندنی مجاز پروژه"))}">${escapeHtml(uiText(state.locale, "Total", "کل"))} <strong>${counts.total}</strong></span>
      <span data-count-item="filter" title="${escapeAttribute(uiText(state.locale, "Activities matching the checked Activity Filters", "فعالیت‌های منطبق با فیلترهای فعال"))}">${escapeHtml(uiText(state.locale, "Filter", "فیلتر"))} <strong>${counts.filterMatched}</strong></span>
      <span data-count-item="search" title="${escapeAttribute(uiText(state.locale, "Activities matching the filter and the quick search", "فعالیت‌های منطبق با فیلتر و جست‌وجوی سریع"))}">${escapeHtml(uiText(state.locale, "Search", "جست‌وجو"))} <strong>${counts.searchMatched}</strong></span>
      <span data-count-item="visible" title="${escapeAttribute(uiText(state.locale, "Activity rows painted after grouping and collapse", "ردیف‌های فعالیت پس از گروه‌بندی و جمع‌شدن"))}">${escapeHtml(uiText(state.locale, "Visible", "قابل مشاهده"))} <strong>${counts.visible}</strong></span>
      <span data-count-item="selected" title="${escapeAttribute(uiText(state.locale, "Selected activities in the project", "فعالیت‌های انتخاب‌شده در پروژه"))}">${escapeHtml(uiText(state.locale, "Selected", "انتخاب‌شده"))} <strong>${counts.selected}</strong></span>
      <span data-count-item="selected-scope" title="${escapeAttribute(uiText(state.locale, "Selected activities inside the current scope", "فعالیت‌های انتخاب‌شده در محدودهٔ فعلی"))}">${escapeHtml(uiText(state.locale, "In scope", "در محدوده"))} <strong>${counts.selectedInScope}</strong></span>
    </span>
  </div>`;
}

/**
 * Scope confirmation before any file is produced. Every number comes from the
 * same read model the table and Gantt consume; choosing a scope never adds a
 * row outside it and zero-row scopes stay disabled.
 */
function renderActivityExportDialog(
  counts: ActivityCounts,
  t: WorkspaceLabels,
  state: WorkspaceState,
): string {
  const scopeCopy: Record<ActivityExportScope, { en: string; fa: string }> = {
    all: { en: "All activities", fa: "همهٔ فعالیت‌ها" },
    filtered: { en: "Filtered activities", fa: "فعالیت‌های فیلترشده" },
    selected: { en: "Selected activities", fa: "فعالیت‌های انتخاب‌شده" },
  };
  const rows = ACTIVITY_EXPORT_SCOPES.map((scope) => {
    const count = activityExportScopeCount(scope, counts);
    const active = scope === "all";
    return `<button type="button" class="cp-activity-export-scope${active ? " is-active" : ""}" role="radio" aria-checked="${active ? "true" : "false"}" data-activity-export-scope="${scope}" ${count ? "" : "disabled"}>
      <span>${escapeHtml(uiText(state.locale, scopeCopy[scope].en, scopeCopy[scope].fa))}</span>
      <strong data-export-scope-count>${count}</strong>
    </button>`;
  }).join("");
  return `<dialog class="cp-activity-export-dialog" data-activity-export-dialog data-activity-export-active="all" data-export-total="${counts.total}" data-export-filter="${counts.filterMatched}" data-export-search="${counts.searchMatched}" data-export-selected="${counts.selected}" aria-labelledby="cp-activity-export-title">
    <h3 id="cp-activity-export-title">${escapeHtml(uiText(state.locale, "Export activities", "خروجی فعالیت‌ها"))}</h3>
    <p>${escapeHtml(uiText(state.locale, "Counts come from the authoritative project read model before any file is produced. Collapsed rows stay part of the filtered and all scopes.", "شمارش‌ها پیش از تولید فایل از مدل خواندنی مرجع پروژه گرفته می‌شوند. ردیف‌های جمع‌شده در محدودهٔ همه و فیلترشده باقی می‌مانند."))}</p>
    <div class="cp-activity-export-scopes" role="radiogroup" aria-label="${escapeAttribute(uiText(state.locale, "Export scope", "محدودهٔ خروجی"))}">${rows}</div>
    <p class="cp-activity-export-summary" data-activity-export-summary aria-live="polite">${escapeHtml(uiText(state.locale, `All activities: ${counts.total} rows · ${counts.selected} selected`, `همهٔ فعالیت‌ها: ${counts.total} ردیف · ${counts.selected} انتخاب‌شده`))}</p>
    <footer>
      <button type="button" data-activity-export-cancel>${escapeHtml(uiText(state.locale, "Cancel", "انصراف"))}</button>
      <button type="button" class="cp-dialog-primary" data-activity-export-download ${counts.total ? "" : "disabled"}>${escapeHtml(uiText(state.locale, "Download CSV", "دریافت CSV"))}</button>
    </footer>
  </dialog>`;
}

/** The filter and search scope the table, Gantt, counts and exports all share. */
function activityScopeForState(
  state: WorkspaceState,
  options: WorkspaceRendererOptions,
): { filterApplication: ActivityFilterApplication; filtered: readonly WorkspaceActivityRow[] } {
  const presentation = options.presentation ?? DEFAULT_PRESENTATION;
  const filterApplication = applyActivityFilterState(
    state.activities,
    presentation.filters,
    state.wbsNodes,
    createActivityFilterDateContext(state.activities, options.dataDate ?? null),
  );
  const filtered = applyAutoReorg(
    options.autoReorg,
    "schedule",
    filterAndSortActivities(
      filterApplication.activities,
      state.activityFilter,
      state.activitySort,
      state.activityGroupBy,
      state.wbsNodes,
      state.activitySortLevels,
      state.activityGroupLevels,
    ),
    (activity) => activity.id,
  );
  return { filterApplication, filtered };
}

function activityExportSummaryText(scope: ActivityExportScope, count: number, locale: string): string {
  const labels: Record<ActivityExportScope, { en: string; fa: string }> = {
    all: { en: "All activities", fa: "همهٔ فعالیت‌ها" },
    filtered: { en: "Filtered activities", fa: "فعالیت‌های فیلترشده" },
    selected: { en: "Selected activities", fa: "فعالیت‌های انتخاب‌شده" },
  };
  return uiText(
    locale,
    `${labels[scope].en}: ${count} rows will be exported from the authoritative read model`,
    `${labels[scope].fa}: ${count} ردیف از مدل خواندنی مرجع خروجی گرفته می‌شود`,
  );
}

/**
 * Recomputes the dialog counts when it opens. Selection changes take the
 * incremental render path, which repaints toolbar counters but not a closed
 * dialog; without this refresh, "Export selected" could name the selection
 * from an older render.
 */
function refreshActivityExportDialog(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  const dialog = container.querySelector<HTMLElement>("[data-activity-export-dialog]");
  if (!record || !dialog) return;
  const { filterApplication, filtered } = activityScopeForState(record.state, record.options);
  const visibleIds = [...container.querySelectorAll<HTMLElement>("#cp-activity-grid tbody tr[data-activity-id]")]
    .flatMap((row) => (row.dataset.activityId ? [row.dataset.activityId] : []));
  const counts = computeActivityCounts({
    activities: record.state.activities,
    filterMatchedIds: filterApplication.matchedIds,
    scopeActivities: filtered,
    visibleIds,
    selectedIds: selectedActivityIdList(record.state),
  });
  dialog.dataset.exportTotal = String(counts.total);
  dialog.dataset.exportFilter = String(counts.filterMatched);
  dialog.dataset.exportSearch = String(counts.searchMatched);
  dialog.dataset.exportSelected = String(counts.selected);
  for (const button of dialog.querySelectorAll<HTMLElement>("[data-activity-export-scope]")) {
    const scope = button.dataset.activityExportScope as ActivityExportScope | undefined;
    if (!scope || !ACTIVITY_EXPORT_SCOPES.includes(scope)) continue;
    const count = activityExportScopeCount(scope, counts);
    const counter = button.querySelector<HTMLElement>("[data-export-scope-count]");
    if (counter) counter.textContent = String(count);
    button.toggleAttribute("disabled", count === 0);
  }
  let active = (dialog.dataset.activityExportActive ?? "all") as ActivityExportScope;
  if (!ACTIVITY_EXPORT_SCOPES.includes(active) || activityExportScopeCount(active, counts) === 0) {
    active = "all";
  }
  dialog.dataset.activityExportActive = active;
  dialog.querySelectorAll<HTMLElement>("[data-activity-export-scope]").forEach((entry) => {
    const selected = entry.dataset.activityExportScope === active;
    entry.classList.toggle("is-active", selected);
    entry.setAttribute("aria-checked", selected ? "true" : "false");
  });
  const summary = dialog.querySelector<HTMLElement>("[data-activity-export-summary]");
  if (summary) summary.textContent = activityExportSummaryText(active, activityExportScopeCount(active, counts), record.state.locale);
  const download = dialog.querySelector<HTMLButtonElement>("[data-activity-export-download]");
  if (download) download.disabled = counts.total === 0;
}

function openActivityExportDialog(container: HTMLElement): void {
  const dialog = container.querySelector<HTMLDialogElement>("[data-activity-export-dialog]");
  if (!dialog) return;
  refreshActivityExportDialog(container);
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

function selectActivityExportScope(container: HTMLElement, scope: ActivityExportScope): void {
  const dialog = container.querySelector<HTMLElement>("[data-activity-export-dialog]");
  if (!dialog) return;
  const button = dialog.querySelector<HTMLElement>(`[data-activity-export-scope="${scope}"]`);
  if (!button || button.hasAttribute("disabled")) return;
  dialog.dataset.activityExportActive = scope;
  dialog.querySelectorAll<HTMLElement>("[data-activity-export-scope]").forEach((entry) => {
    const active = entry.dataset.activityExportScope === scope;
    entry.classList.toggle("is-active", active);
    entry.setAttribute("aria-checked", active ? "true" : "false");
  });
  const counts: Record<ActivityExportScope, number> = {
    all: Number(dialog.dataset.exportTotal ?? 0),
    filtered: Number(dialog.dataset.exportSearch ?? 0),
    selected: Number(dialog.dataset.exportSelected ?? 0),
  };
  const summary = dialog.querySelector<HTMLElement>("[data-activity-export-summary]");
  if (summary) {
    const locale = workspaceRenderRecords.get(container)?.state.locale ?? "en";
    summary.textContent = activityExportSummaryText(scope, counts[scope], locale);
  }
}

/**
 * Keeps the toolbar counts truthful when only the in-memory selection changed
 * and the renderer took the incremental path instead of repainting the toolbar.
 */
function updateActivityScopeCounts(
  container: HTMLElement,
  state: WorkspaceState,
  options: WorkspaceRendererOptions,
  selectedIds: readonly string[],
): void {
  const host = container.querySelector<HTMLElement>("[data-activity-counts]");
  if (!host) return;
  const { filterApplication, filtered } = activityScopeForState(state, options);
  const visibleIds = [...container.querySelectorAll<HTMLElement>("#cp-activity-grid tbody tr[data-activity-id]")]
    .flatMap((row) => (row.dataset.activityId ? [row.dataset.activityId] : []));
  const counts = computeActivityCounts({
    activities: state.activities,
    filterMatchedIds: filterApplication.matchedIds,
    scopeActivities: filtered,
    visibleIds,
    selectedIds,
  });
  host.dataset.countTotal = String(counts.total);
  host.dataset.countFilter = String(counts.filterMatched);
  host.dataset.countSearch = String(counts.searchMatched);
  host.dataset.countVisible = String(counts.visible);
  host.dataset.countSelected = String(counts.selected);
  host.dataset.countSelectedScope = String(counts.selectedInScope);
  const values: Record<string, number> = {
    total: counts.total,
    filter: counts.filterMatched,
    search: counts.searchMatched,
    visible: counts.visible,
    selected: counts.selected,
    "selected-scope": counts.selectedInScope,
  };
  for (const [key, value] of Object.entries(values)) {
    const target = host.querySelector<HTMLElement>(`[data-count-item="${key}"] strong`);
    if (target) target.textContent = String(value);
  }
  const visibleOutput = host.querySelector<HTMLElement>("[data-activity-count]");
  if (visibleOutput) {
    const labels = getWorkspaceLabels(state.locale);
    visibleOutput.textContent = `${counts.visible} / ${counts.total} ${labels.matchingActivities}`;
  }
  const selectAll = container.querySelector<HTMLButtonElement>("[data-activity-select-all]");
  if (selectAll) selectAll.disabled = counts.searchMatched === 0;
}

function downloadActivityExport(container: HTMLElement): void {  const record = workspaceRenderRecords.get(container);
  const dialog = container.querySelector<HTMLDialogElement>("[data-activity-export-dialog]");
  if (!record || !dialog) return;
  const scope = (dialog.dataset.activityExportActive ?? "all") as ActivityExportScope;
  if (!ACTIVITY_EXPORT_SCOPES.includes(scope)) return;
  const { state, options } = record;
  const { filtered } = activityScopeForState(state, options);
  const sources = {
    activities: state.activities,
    filtered,
    selectedIds: selectedActivityIdList(state),
  };
  const rows = activitiesForExport(scope, sources);
  // A zero-row scope never produces a file or a success message.
  if (rows.length === 0) return;
  const csv = activitiesToCsv(rows, state.columns);
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = activityExportFileName(scope, state.context.project_id);
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  dialog.close();
}

function renderSettingsLayoutAdministration(state: WorkspaceState, options: WorkspaceRendererOptions): string {
  const heading = `<div class="cp-settings-layout-heading"><h3>${escapeHtml(uiText(state.locale, "Layout Administration", "مدیریت چیدمان"))}</h3><span>${escapeHtml(uiText(state.locale, "Activity grid · persisted layout", "شبکه فعالیت · چیدمان ذخیره‌شده"))}</span></div>`;
  const layout = state.p6Layout;
  if (!layout) {
    return `<section class="cp-settings-layout" data-settings-layout aria-label="${escapeAttribute(uiText(state.locale, "Layout administration", "مدیریت چیدمان"))}">${heading}<p class="cp-settings-layout-empty">${escapeHtml(uiText(state.locale, "No saved activity-grid layout is loaded for this project revision. The project service did not return a layout, so this page shows no field list and invents no layout.", "هیچ چیدمان ذخیره‌شدهٔ شبکهٔ فعالیت برای این ویرایش پروژه بارگذاری نشده است. سرویس پروژه چیدمانی برنگردانده؛ بنابراین این صفحه فهرست فیلدی نمایش نمی‌دهد و چیدمانی نمی‌سازد."))}</p></section>`;
  }
  const visibleColumns = layout.columns.filter((column) => column.visible).length;
  const facts: ReadonlyArray<readonly [string, string]> = [
    [uiText(state.locale, "Scope", "دامنه"), layout.scope],
    [uiText(state.locale, "View", "نما"), layout.view_id],
    [uiText(state.locale, "Revision", "ویرایش"), `R${layout.revision}`],
    [uiText(state.locale, "Columns", "ستون‌ها"), `${visibleColumns} / ${layout.columns.length}`],
  ];
  const revisionsPending = Boolean(options.layoutHistory) && !options.layoutHistory?.revisions;
  return `<section class="cp-settings-layout" data-settings-layout aria-label="${escapeAttribute(uiText(state.locale, "Layout administration", "مدیریت چیدمان"))}">
    ${heading}
    <dl class="cp-settings-layout-facts">${facts.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join("")}</dl>
    ${renderP6FieldChooser(state, options.layoutHistory)}
    ${revisionsPending ? `<p class="cp-settings-layout-note" role="status">${escapeHtml(uiText(state.locale, "Saved revisions are loaded when layout history is requested; no revision list is shown before the server responds.", "نسخه‌های ذخیره‌شده هنگام درخواست تاریخچهٔ چیدمان بارگذاری می‌شوند؛ پیش از پاسخ سرور هیچ فهرست نسخه‌ای نمایش داده نمی‌شود."))}</p>` : ""}
    <p class="cp-register-notice">${escapeHtml(uiText(state.locale, "Layout changes persist through the shared layout contract with optimistic revision checks. Only the activity-grid layout is exposed; other surfaces keep the shared contract until their own layouts are stored.", "تغییرات چیدمان از طریق قرارداد مشترک چیدمان با بررسی خوش‌بینانهٔ ویرایش ذخیره می‌شود. فقط چیدمان شبکهٔ فعالیت در دسترس است؛ سایر سطوح تا ذخیرهٔ چیدمان خود از همان قرارداد مشترک استفاده می‌کنند."))}</p>
  </section>`;
}

function renderP6FieldChooser(
  state: WorkspaceState,
  history?: WorkspaceRendererOptions["layoutHistory"],
): string {
  const t = getWorkspaceLabels(state.locale);
  const registry = state.p6FieldRegistry;
  const layout = state.p6Layout;
  if (!registry || !layout) return "";
  const inLayout = new Set(layout.columns.map((column) => column.field_id));
  const available = registry.fields.filter((field) => !inLayout.has(field.field_id));
  const orderedColumns = layout.columns.slice().sort((a, b) => a.order - b.order);
  const visibleColumns = orderedColumns.filter((column) => column.visible);
  const hiddenColumns = orderedColumns.filter((column) => !column.visible);
  const noticeText = history?.noticeKey
    ? {
        undone: t.layoutUndone,
        redone: t.layoutRedone,
        restored: t.layoutRestored,
        empty: t.layoutHistoryEmpty,
        failed: t.layoutSaveFailed,
        conflict: t.layoutConflict,
      }[history.noticeKey]
    : null;
  const notice = noticeText
    ? `<output class="cp-p6-history-notice" role="status" aria-live="polite">${escapeHtml(noticeText)}</output>`
    : "";
  const restorable = (history?.revisions ?? []).filter((item) => item.revision < layout.revision);
  const restoreOptions = restorable
    .map((item) => `<option value="${item.revision}">R${item.revision} · ${item.columnCount} ${escapeHtml(t.columnUnit)}</option>`)
    .join("");
  const restoreControl = history
    ? `<span class="cp-p6-history-restore"><label>${escapeHtml(t.revisionOption)} <select data-p6-layout-revision-select aria-label="${escapeAttribute(t.restore)}" title="${escapeAttribute(t.layoutHistory)}" ${restoreOptions ? "" : "disabled"}>${restoreOptions || `<option value="">${escapeHtml(t.layoutHistoryEmpty)}</option>`}</select></label><button type="button" data-p6-layout-restore title="${escapeAttribute(t.restore)}" aria-label="${escapeAttribute(t.restore)}" ${restoreOptions ? "" : "disabled"}>${escapeHtml(t.restore)}</button></span>`
    : "";
  return `<section class="cp-p6-field-chooser" aria-label="${escapeAttribute(t.fieldChooser)}">
    <div class="cp-p6-field-chooser-heading">
      <strong>${escapeHtml(t.fields)}</strong><span>Field Registry · ${layout.scope} · R${layout.revision}</span>
    </div>
    <div class="cp-p6-history-bar" aria-label="${escapeAttribute(t.layoutHistory)}">
      <button type="button" data-p6-layout-undo title="${escapeAttribute(t.undo)}" ${history?.canUndo ? "" : "disabled"}>↶ ${escapeHtml(t.undo)}</button>
      <button type="button" data-p6-layout-redo title="${escapeAttribute(t.redo)}" ${history?.canRedo ? "" : "disabled"}>↷ ${escapeHtml(t.redo)}</button>
      ${restoreControl}
      ${notice}
    </div>
    <div class="cp-p6-field-list">
      ${visibleColumns.map((column, index) => {
        const field = registry.fields.find((item) => item.field_id === column.field_id);
        if (!field) return "";
        return `<span class="cp-p6-field-item"><input type="text" data-p6-field-rename="${escapeAttribute(field.field_id)}" value="${escapeAttribute(column.label ?? field.display_name)}" aria-label="${escapeAttribute(t.rename)}" title="${escapeAttribute(t.rename)}"><button type="button" data-p6-field-remove="${escapeAttribute(field.field_id)}" title="${escapeAttribute(t.remove + ": " + (column.label ?? field.display_name))}" aria-label="${escapeAttribute(t.remove + ": " + (column.label ?? field.display_name))}">${escapeHtml(t.remove)}</button><button type="button" data-p6-field-visibility="${escapeAttribute(field.field_id)}" title="${escapeAttribute(t.hide + ": " + (column.label ?? field.display_name))}" aria-label="${escapeAttribute(t.hide + ": " + (column.label ?? field.display_name))}">◌</button><button type="button" data-p6-field-move="${escapeAttribute(field.field_id)}" data-p6-field-direction="up" title="${escapeAttribute(t.moveUp)}" aria-label="${escapeAttribute(t.moveUp)}" ${index === 0 ? "disabled" : ""}>↑</button><button type="button" data-p6-field-move="${escapeAttribute(field.field_id)}" data-p6-field-direction="down" title="${escapeAttribute(t.moveDown)}" aria-label="${escapeAttribute(t.moveDown)}" ${index === visibleColumns.length - 1 ? "disabled" : ""}>↓</button><button type="button" data-p6-field-width="${escapeAttribute(field.field_id)}" data-p6-field-width-delta="decrease" title="${escapeAttribute(t.narrower)}" aria-label="${escapeAttribute(t.narrower)}">−</button><button type="button" data-p6-field-width="${escapeAttribute(field.field_id)}" data-p6-field-width-delta="increase" title="${escapeAttribute(t.wider)}" aria-label="${escapeAttribute(t.wider)}">+</button><button type="button" data-p6-field-alignment="${escapeAttribute(field.field_id)}" data-p6-field-alignment-value="start" title="${escapeAttribute(t.alignStart)}" aria-label="${escapeAttribute(t.alignStart)}" aria-pressed="${column.alignment === "start" ? "true" : "false"}">L</button><button type="button" data-p6-field-alignment="${escapeAttribute(field.field_id)}" data-p6-field-alignment-value="center" title="${escapeAttribute(t.alignCenter)}" aria-label="${escapeAttribute(t.alignCenter)}" aria-pressed="${column.alignment === "center" ? "true" : "false"}">C</button><button type="button" data-p6-field-alignment="${escapeAttribute(field.field_id)}" data-p6-field-alignment-value="end" title="${escapeAttribute(t.alignEnd)}" aria-label="${escapeAttribute(t.alignEnd)}" aria-pressed="${column.alignment === "end" ? "true" : "false"}">R</button><button type="button" data-p6-field-pin="${escapeAttribute(field.field_id)}" data-p6-field-pinned="${column.pinned ? "true" : "false"}" title="${escapeAttribute(column.pinned ? t.unpin : t.pin)}" aria-label="${escapeAttribute(column.pinned ? t.unpin : t.pin)}" aria-pressed="${column.pinned ? "true" : "false"}">📌</button><button type="button" data-p6-field-freeze="${escapeAttribute(field.field_id)}" data-p6-field-frozen="${column.frozen ? "true" : "false"}" title="${escapeAttribute(column.frozen ? t.unfreeze : t.freeze)}" aria-label="${escapeAttribute(column.frozen ? t.unfreeze : t.freeze)}" aria-pressed="${column.frozen ? "true" : "false"}">❄</button></span>`;
      }).join("")}
      ${hiddenColumns.map((column) => {
        const field = registry.fields.find((item) => item.field_id === column.field_id);
        if (!field) return "";
        return `<span class="cp-p6-field-item is-hidden"><button type="button" data-p6-field-visibility="${escapeAttribute(field.field_id)}" data-p6-field-visible="true" title="${escapeAttribute(t.show + ": " + (column.label ?? field.display_name))}" aria-label="${escapeAttribute(t.show + ": " + (column.label ?? field.display_name))}">${escapeHtml(column.label ?? field.display_name)}</button><button type="button" data-p6-field-remove="${escapeAttribute(field.field_id)}" title="${escapeAttribute(t.remove + ": " + (column.label ?? field.display_name))}" aria-label="${escapeAttribute(t.remove + ": " + (column.label ?? field.display_name))}">${escapeHtml(t.remove)}</button></span>`;
      }).join("")}
      ${available.length ? `<button type="button" class="cp-p6-field-add-all" data-p6-field-add-all title="${escapeAttribute(t.addAll)}" aria-label="${escapeAttribute(t.addAll)}">${escapeHtml(t.addAll)}</button>` : ""}
      ${available.map((field) => `<button type="button" data-p6-field-add="${escapeAttribute(field.field_id)}" title="${escapeAttribute(t.add)}">${escapeHtml(field.display_name)}</button>`).join("")}
    </div>
  </section>`;
}

const ACTIVITY_CONTEXT_LABELS = {
  details: { en: "Activity Details", fa: "جزئیات فعالیت" },
  cut: { en: "Cut", fa: "برش" },
  copy: { en: "Copy", fa: "رونوشت" },
  paste: { en: "Paste", fa: "چسباندن" },
  fillDown: { en: "Fill Down", fa: "پرکردن به پایین" },
  add: { en: "Add", fa: "افزودن" },
  delete: { en: "Delete", fa: "حذف" },
  dissolve: { en: "Dissolve", fa: "انحلال" },
  renumber: { en: "Renumber Activity IDs", fa: "شماره‌گذاری دوبارهٔ شناسه‌ها" },
  exportExcel: { en: "Export to Excel", fa: "خروجی اکسل" },
  assign: { en: "Assign", fa: "تخصیص" },
  link: { en: "Link Activities", fa: "پیوند فعالیت‌ها" },
  columns: { en: "Columns…", fa: "ستون‌ها…" },
  lineNumbers: { en: "Line Numbers", fa: "شمارهٔ ردیف" },
  fontRow: { en: "Table Font and Row…", fa: "قلم و ردیف جدول…" },
  filters: { en: "Filters…", fa: "پالایه‌ها…" },
  groupSort: { en: "Group and Sort…", fa: "گروه‌بندی و ترتیب…" },
  expandAll: { en: "Expand All", fa: "بازکردن همه" },
  collapseAll: { en: "Collapse All", fa: "بستن همه" },
  collapseTo: { en: "Collapse To…", fa: "بستن تا…" },
} as const;

/**
 * Reasons shown for a greyed context row. Cut/Copy/Paste/Delete used to claim the
 * routes were missing; main.ts has run `edit.cut`, `edit.copy`, `edit.paste` and
 * `edit.delete` against the project service since then (main.ts:2424-2568), so those
 * four rows are now gated on the user's actual state - the same conditions the Edit
 * menu and the toolbar apply through `caps`. Only rows with no server contract stay
 * disabled, and their wording matches the shell's `REASONS`.
 */
const ACTIVITY_CONTEXT_REASONS = {
  noWrite: { en: "Your session does not hold a project write role (planner or project administrator).", fa: "نشست شما نقش نوشتن پروژه (برنامه‌ریز یا مدیر پروژه) ندارد." },
  noSelection: { en: "This needs a selected activity row.", fa: "این فرمان یک ردیف فعالیت انتخاب‌شده می‌خواهد." },
  clipboard: { en: "Copy or cut an activity first; the clipboard is empty.", fa: "ابتدا فعالیتی را کپی یا برش کنید؛ کلیپ‌بورد خالی است." },
  fillDown: { en: "Fill Down needs editable table cells; CUBI edits each activity in Activity Details.", fa: "پرکردن به پایین به سلول‌های ویرایش‌پذیر نیاز دارد؛ CUBI هر فعالیت را در جزئیات فعالیت ویرایش می‌کند." },
  // Help pages.txt:11287-11288: "You cannot dissolve an activity unless it has a predecessor
  // and successor", which is the same rule the command's enablement states at :2924-2926. The
  // context menu names the missing half off the loaded relationship rows. The earlier third
  // reason - that the server route could not be reached - left with the row that needed it:
  // src/construction_pm/http/dissolve_routes.py is composed and the row runs the command.
  dissolveNoPredecessor: { en: "Dissolve needs an activity with a predecessor; this row has none.", fa: "انحلال فعالیتی با پیش‌نیاز می‌خواهد؛ این ردیف پیش‌نیاز ندارد." },
  dissolveNoSuccessor: { en: "Dissolve needs an activity with a successor; this row has none.", fa: "انحلال فعالیتی با پس‌نیاز می‌خواهد؛ این ردیف پس‌نیاز ندارد." },
  renumber: { en: "Activity identifiers are assigned by the project service; bulk renumbering has no server contract.", fa: "شناسهٔ فعالیت‌ها را سرویس پروژه تعیین می‌کند؛ شماره‌گذاری دوبارهٔ گروهی قرارداد سمت سرور ندارد." },
} as const;

/**
 * CB-32: Help's own precondition for the row under the pointer, or `null` when the row
 * qualifies. "You cannot dissolve an activity unless it has a predecessor and successor"
 * (pages.txt:11287-11288), read through the same client rule the Edit menu and the rail use
 * (`apps/web/src/activity-dissolve.ts::dissolveRefusal`) so a right-click, the menu row and
 * the toolbar icon can never disagree about which row dissolves. The write gate is the
 * caller's, because Dissolve deletes and its Delete sibling already carries it.
 */
function dissolveContextRule(
  activityId: string | undefined,
  relationships: readonly WorkspaceRelationshipRow[],
): { en: string; fa: string } | null {
  const refusal = dissolveRefusal(activityId, relationships);
  if (refusal === "NO_ACTIVITY") return ACTIVITY_CONTEXT_REASONS.noSelection;
  if (refusal === "NO_PREDECESSOR") return ACTIVITY_CONTEXT_REASONS.dissolveNoPredecessor;
  if (refusal === "NO_SUCCESSOR") return ACTIVITY_CONTEXT_REASONS.dissolveNoSuccessor;
  return null;
}

function contextMenuText(label: { en: string; fa: string }, locale: string): string {
  return uiText(locale, label.en, label.fa);
}

function renderCollapseToDialog(state: WorkspaceState): string {
  const locale = state.locale;
  const depths = wbsNodeDepths(state.wbsNodes);
  const options = state.wbsNodes.map((node) => `<option value="${escapeAttribute(node.id)}">L${(depths.get(node.id) ?? 0) + 1} · ${escapeHtml(node.localCode)} — ${escapeHtml(node.name)}</option>`).join("");
  return `<dialog class="cp-desktop-dialog cp-collapse-to-dialog" data-collapse-to-dialog aria-label="${escapeAttribute(uiText(locale, "Collapse To", "بستن تا"))}">
    <form method="dialog">
      <header class="cp-dialog-head"><strong>${escapeHtml(uiText(locale, "Collapse To…", "بستن تا…"))}</strong></header>
      <div class="cp-dialog-body">
        <label>${escapeHtml(uiText(locale, "WBS element to keep open", "عنصر ساختار شکست که باز بماند"))}
          <select data-collapse-to-select>${options}</select>
        </label>
        <p class="cp-dialog-note">${escapeHtml(uiText(locale, "Every branch outside the selected WBS path collapses. Activities keep their persisted schedule values.", "همهٔ شاخه‌های بیرون از مسیر انتخاب‌شده بسته می‌شوند. مقادیر زمان‌بندی فعالیت‌ها تغییر نمی‌کند."))}</p>
      </div>
      <div class="cp-dialog-buttons"><button type="button" data-collapse-to-cancel>${escapeHtml(uiText(locale, "Cancel", "انصراف"))}</button><button type="button" class="cp-dialog-primary" data-collapse-to-apply>${escapeHtml(uiText(locale, "Apply", "اعمال"))}</button></div>
    </form>
  </dialog>`;
}

/** Forces the next render to rebuild rows (collapse changes live outside state). */
export function invalidateWorkspaceRender(container: HTMLElement): void {
  workspaceRenderRecords.delete(container);
}

function rerenderWorkspaceRows(container: HTMLElement): void {
  const record = workspaceRenderRecords.get(container);
  if (!record) return;
  const table = container.querySelector<HTMLElement>("#cp-activity-grid .cp-table-wrap");
  const chart = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
  const tableTop = table?.scrollTop ?? 0;
  const tableLeft = table?.scrollLeft ?? 0;
  const chartTop = chart?.scrollTop ?? 0;
  workspaceRenderRecords.delete(container);
  renderMainWorkspace(container, record.state, record.options);
  const nextTable = container.querySelector<HTMLElement>("#cp-activity-grid .cp-table-wrap");
  const nextChart = container.querySelector<HTMLElement>("#cp-gantt .cp-gantt-chart");
  if (nextTable) {
    nextTable.scrollTop = tableTop;
    nextTable.scrollLeft = tableLeft;
  }
  if (nextChart) nextChart.scrollTop = chartTop;
}

function treeCellMarkup(
  guide: WbsTreeGuide,
  wbs: WorkspacePresentation["wbs"],
  content: string,
  levelDepth: number,
): string {
  // The reference draws the hierarchy as a staircase of solid level-coloured
  // spines in front of the first column: one 14px spine for every ancestor,
  // ending exactly where the branch ends. No thin guide lines are used.
  const spines = Array.from({ length: Math.max(0, Math.round(guide.depth)) }, (_, level) =>
    `<span class="cp-p6-wbs-spine" data-spine-level="${level + 1}" style="--cp-spine:${wbsLevelColor(wbs, level)}" aria-hidden="true"></span>`,
  ).join("");
  return `<span class="cp-p6-tree-guides" data-tree-depth="${guide.depth}" style="--cp-wbs-level:${wbsLevelColor(wbs, levelDepth)}">${spines}${content}</span>`;
}

/** Highlight mode keeps every row on screen and tints the matching ones. */
function markFilterHighlights(container: HTMLElement, application: ActivityFilterApplication): void {
  if (!application.highlight) return;
  const mark = (element: HTMLElement, id: string | undefined): void => {
    element.classList.toggle("is-filter-match", Boolean(id && application.matchedIds.has(id)));
  };
  container.querySelectorAll<HTMLElement>("tr[data-activity-id]").forEach((row) => mark(row, row.dataset.activityId));
  container.querySelectorAll<HTMLElement>("[data-gantt-activity-id]").forEach((row) => mark(row, row.dataset.ganttActivityId));
}

/**
 * CB-31 — All Columns (`pages.txt:33662`, "Mark to include all columns on the printed
 * layout"): the registry columns the layout does not carry, synthesized the way
 * setP6Presentation builds the chosen ones but appended after them in registry order,
 * aligned "start", and present only for paper - the `.cp-print-only-column` cells are a
 * screen-none rule in styles.css. Values the workspace read does not return print "—",
 * never a guess.
 */
type PrintColumns = {
  /** Chosen columns first, then the print-only ones. */
  columns: readonly WorkspaceColumn[];
  printOnlyIds: ReadonlySet<string>;
};

const EMPTY_PRINT_ONLY_IDS: ReadonlySet<string> = new Set();

function printColumnsFor(state: WorkspaceState): PrintColumns {
  if (!state.p6FieldRegistry) return { columns: state.columns, printOnlyIds: new Set() };
  const chosen = new Set(state.columns.map((column) => column.id));
  const printOnly = state.p6FieldRegistry.fields
    .filter((field) => !chosen.has(field.field_id))
    .map((field) => ({
      id: field.field_id,
      label: field.display_name,
      dataType: toWorkspaceColumnDataType(field.data_type),
      unit: field.unit ?? null,
      editable: false,
      formula: field.formula ?? null,
      width: 120,
      alignment: "start" as const,
      pinned: false,
      frozen: false,
    }));
  return {
    columns: [...state.columns, ...printOnly],
    printOnlyIds: new Set(printOnly.map((column) => column.id)),
  };
}

/**
 * CB-31 — the printed timescale window (`:33650-33651`, `:33654-33658`) clipped to the
 * drawn axis: a bound outside the scheduled data trims to its edge instead of inventing
 * empty paper, and a window that contains no drawn time keeps the single board.
 */
function clipGanttScale(scale: GanttScale, window: PageSetupTimescaleWindow): GanttScale | null {
  const startMs = Math.max(scale.startMs, window.start ? window.start.ms : scale.startMs);
  const endMs = Math.min(scale.endMs, window.finish ? window.finish.ms : scale.endMs);
  if (!(endMs > startMs)) return null;
  return { startMs, endMs, rangeMs: endMs - startMs };
}

function renderActivityRow(
  activity: WorkspaceActivityRow,
  state: WorkspaceState,
  stickyOffsets: ReadonlyMap<string, number>,
  presentation: WorkspacePresentation,
  rowNumber: number,
  indentDepth = 0,
  treeColumnId: string | null = null,
  guide: WbsTreeGuide = { depth: indentDepth, rails: [], lastChild: true, hasChildren: false, collapsed: false },
  tabbable = true,
  printColumns?: PrintColumns,
): string {
  const selected = selectedActivityIdList(state).includes(activity.id);
  const predecessors = predecessorSummary(activity.id, state);
  const showIcons = presentation.table.showIcons;
  const iconColumnId = showIcons
    ? state.columns.find((column) => column.id === "activity_id" || column.id === "activity.id")?.id ?? null
    : null;
  const rowIcon = showIcons ? activityTypeIcon(activity) : "";
  const formatContext = cellFormatContext(state, presentation);
  const gridColumns = printColumns ? printColumns.columns : state.columns;
  const printOnlyIds = printColumns ? printColumns.printOnlyIds : EMPTY_PRINT_ONLY_IDS;
  const cells = gridColumns.map((column) => {
    const value = renderCell(column, activity, state.calendarMode, formatContext);
    const isTree = column.id === treeColumnId;
    const content = isTree
      ? treeCellMarkup(
        guide,
        presentation.wbs,
        iconColumnId !== null && column.id === iconColumnId
          ? `<span class="cp-p6-activity-cell">${rowIcon}${value}</span>`
          : value,
        branchLevel(guide),
      )
      : value;
    const treeColor = isTree ? `;--cp-wbs-level:${wbsLevelColor(presentation.wbs, branchLevel(guide))}` : "";
    return `<td role="gridcell" data-column-id="${escapeAttribute(column.id)}" data-column-type="${column.dataType}" data-column-alignment="${column.alignment}" data-column-pinned="${column.pinned}" data-column-frozen="${column.frozen}" class="cp-p6-column${printOnlyIds.has(column.id) ? " cp-print-only-column" : ""}${isTree ? " cp-p6-tree-cell" : ""}${column.pinned ? " is-pinned" : ""}${column.frozen ? " is-frozen" : ""}" style="text-align:${column.alignment};width:${column.width}px${treeColor}${stickyOffsets.has(column.id) ? `;--cp-p6-sticky-offset:${stickyOffsets.get(column.id)}px` : ""}">${content}</td>`;
  }).join("");
  const lineNumberCell = presentation.table.lineNumbers
    ? `<td role="gridcell" class="cp-p6-line-number">${rowNumber}</td>`
    : "";
  return `<tr role="row" data-activity-id="${escapeAttribute(activity.id)}" data-activity-kind="${activityTypeKind(activity)}" tabindex="${tabbable ? "0" : "-1"}" aria-selected="${selected ? "true" : "false"}" aria-label="${escapeAttribute(activity.id)}" data-wbs-depth="${indentDepth}" data-wbs-level="${Math.min(6, guide.depth + 1)}" class="${selected ? "is-selected" : ""}">${lineNumberCell}${cells}<td class="cp-logic-column" data-predecessors="${escapeAttribute(activity.id)}">${predecessors ? escapeHtml(predecessors) : "—"}</td><td class="cp-actions-column"><button type="button" data-activity-edit="${escapeAttribute(activity.id)}">${escapeHtml(getWorkspaceLabels(state.locale).activityEdit)}</button></td></tr>`;
}

/**
 * A band produced by a non-WBS group level (for example Activity Status). It
 * carries the same derived rollups as a WBS band and its own collapse toggle;
 * the band never changes the activity rows it contains.
 */
function renderFieldGroupRow(
  row: WorkspaceFieldGroupRow,
  state: WorkspaceState,
  stickyOffsets: ReadonlyMap<string, number>,
  presentation: WorkspacePresentation,
  t: WorkspaceLabels,
  guide: WbsTreeGuide,
  printGroupBreak = false,
  printColumns?: PrintColumns,
): string {
  const nameColumnId = state.columns.find((column) => column.id === "activity_name" || column.id === "activity.name")?.id ?? null;
  const treeColumnId = state.columns.find((column) => column.id === "activity_id" || column.id === "activity.id")?.id
    ?? nameColumnId
    ?? state.columns[0]?.id
    ?? null;
  const formatContext = cellFormatContext(state, presentation);
  const formatMs = (ms: number): string => bandDateText(ms, formatContext, state.calendarMode);
  const rollupTitle = uiText(
    state.locale,
    `Derived for display from ${row.summary.activityCount} persisted child activities`,
    `برای نمایش از ${row.summary.activityCount} فعالیت فرزند ذخیره‌شده محاسبه شده است`,
  );
  const fieldLabel = groupFieldLabel(row.fieldId, state.locale);
  const count = row.summary.activityCount;
  const toggleTitle = row.collapsed
    ? uiText(state.locale, "Expand group", "بازکردن گروه")
    : uiText(state.locale, "Collapse group", "بستن گروه");
  // The toggle stays in the tree column so it lines up with the hierarchy
  // spine; the value and its count sit in the name column, where the band has
  // room to show a long status or code without clipping.
  const toggleMarkup = `<button type="button" class="cp-p6-wbs-toggle" data-band-toggle="${escapeAttribute(row.bandKey)}" aria-expanded="${row.collapsed ? "false" : "true"}" title="${escapeAttribute(toggleTitle)}">${row.collapsed ? "+" : "−"}</button>`;
  const labelMarkup = `<span class="cp-p6-group-cell"><span class="cp-p6-group-label" data-group-field="${escapeAttribute(row.fieldId)}">${escapeHtml(row.label)}</span><span class="cp-p6-group-count" title="${escapeAttribute(uiText(state.locale, `${count} activities`, `${count} فعالیت`))}">(${count})</span></span>`;
  const gridColumns = printColumns ? printColumns.columns : state.columns;
  const printOnlyIds = printColumns ? printColumns.printOnlyIds : EMPTY_PRINT_ONLY_IDS;
  const cells = gridColumns.map((column) => {
    const last = column.id.split(".").pop() ?? column.id;
    const isStart = last === "start";
    const isFinish = last === "finish";
    const isDuration = last === "duration";
    const isProgress = last === "progress" || last === "percent_complete" || last === "percentcomplete";
    let content = "";
    let derived = false;
    const isTree = column.id === treeColumnId;
    if (isTree) {
      const inline = nameColumnId === column.id ? `${toggleMarkup}${labelMarkup}` : toggleMarkup;
      content = treeCellMarkup(guide, presentation.wbs, inline, guide.depth);
    } else if (column.id === nameColumnId) {
      content = labelMarkup;
    } else if (isStart && row.summary.startMs !== null) {
      content = escapeHtml(formatMs(row.summary.startMs));
      derived = true;
    } else if (isFinish && row.summary.finishMs !== null) {
      content = escapeHtml(formatMs(row.summary.finishMs));
      derived = true;
    } else if (isDuration && row.summary.duration !== null) {
      content = escapeHtml(bandDurationText(row.summary, formatContext));
      derived = true;
    } else if (isProgress && row.summary.progressPercent !== null) {
      content = `${row.summary.progressPercent}%`;
      derived = true;
    }
    return `<td role="gridcell" data-column-id="${escapeAttribute(column.id)}" data-column-type="${column.dataType}" data-column-alignment="${column.alignment}" data-column-pinned="${column.pinned}" data-column-frozen="${column.frozen}"${derived ? ` data-rollup="display" title="${escapeAttribute(rollupTitle)}"` : ""} class="cp-p6-column cp-p6-wbs-cell-td${printOnlyIds.has(column.id) ? " cp-print-only-column" : ""}${isTree ? " cp-p6-tree-cell" : ""}${column.pinned ? " is-pinned" : ""}${column.frozen ? " is-frozen" : ""}" style="text-align:${column.alignment};width:${column.width}px${stickyOffsets.has(column.id) ? `;--cp-p6-sticky-offset:${stickyOffsets.get(column.id)}px` : ""}">${content}</td>`;
  }).join("");
  const lineNumberCell = presentation.table.lineNumbers ? `<td role="gridcell" class="cp-p6-line-number"></td>` : "";
  const levelColor = wbsLevelColor(presentation.wbs, row.depth);
  const levelInk = wbsBandInk(presentation.wbs, row.depth);
  const bandStyle = [
    `--cp-wbs-level:${levelColor}`,
    `--cp-wbs-ink:${levelInk}`,
    `--cp-wbs-font-family:${presentationFontFamily(presentation.wbs.fontFamily)}`,
    `--cp-wbs-font-size:${presentation.wbs.fontSize}px`,
    `--cp-wbs-row-height:${presentation.wbs.rowHeight}px`,
  ].join(";");
  return `<tr role="row"${printGroupBreak ? " data-print-group-break=\"first\"" : ""} data-field-group-row="${escapeAttribute(row.bandKey)}" data-group-field="${escapeAttribute(row.fieldId)}" data-group-level="${row.level}" data-group-value="${escapeAttribute(row.valueKey)}" data-band-depth="${row.depth}" data-band-collapsed="${row.collapsed}" tabindex="0" aria-label="${escapeAttribute(`${fieldLabel}: ${row.label}`)}" aria-expanded="${row.collapsed ? "false" : "true"}" class="cp-p6-wbs-band cp-p6-tree-band cp-p6-field-band${row.collapsed ? " is-collapsed" : ""}" style="${escapeAttribute(bandStyle)}">${lineNumberCell}${cells}<td class="cp-logic-column"></td><td class="cp-actions-column"></td></tr>`;
}

/** A leaf activity belongs to the branch one level above its indent. */
function branchLevel(guide: WbsTreeGuide): number {
  return guide.depth > 0 ? guide.depth - 1 : 0;
}

function renderWbsGroupRow(
  row: WorkspaceWbsGroupRow,
  state: WorkspaceState,
  stickyOffsets: ReadonlyMap<string, number>,
  presentation: WorkspacePresentation,
  t: WorkspaceLabels,
  guide: WbsTreeGuide,
  printGroupBreak = false,
  printColumns?: PrintColumns,
): string {
  const treeColumnId = state.columns.find((column) => column.id === "activity_id" || column.id === "activity.id")?.id
    ?? state.columns.find((column) => column.id === "activity_name" || column.id === "activity.name")?.id
    ?? state.columns[0]?.id
    ?? null;
  const formatContext = cellFormatContext(state, presentation);
  const formatMs = (ms: number): string => bandDateText(ms, formatContext, state.calendarMode);
  const rollupTitle = uiText(
    state.locale,
    `Derived for display from ${row.summary.activityCount} persisted child activities`,
    `برای نمایش از ${row.summary.activityCount} فعالیت فرزند ذخیره‌شده محاسبه شده است`,
  );
  const bandLabels = presentation.wbs.labels;
  const titleMarkup = bandLabels.title
    ? `<span class="cp-p6-wbs-title">${escapeHtml(uiText(state.locale, "WBS", "WBS"))}</span>`
    : "";
  const codeMarkup = bandLabels.code
    ? `<span class="cp-p6-wbs-code">${escapeHtml(row.node.localCode)}</span>`
    : "";
  const gridColumns = printColumns ? printColumns.columns : state.columns;
  const printOnlyIds = printColumns ? printColumns.printOnlyIds : EMPTY_PRINT_ONLY_IDS;
  const cells = gridColumns.map((column) => {
    const last = column.id.split(".").pop() ?? column.id;
    const isStart = last === "start";
    const isFinish = last === "finish";
    const isDuration = last === "duration";
    const isProgress = last === "progress" || last === "percent_complete" || last === "percentcomplete";
    let content = "";
    let derived = false;
    const isTree = column.id === treeColumnId;
    if (isTree) {
      content = treeCellMarkup(
        guide,
        presentation.wbs,
        `<span class="cp-p6-wbs-cell"><button type="button" class="cp-p6-wbs-toggle" data-wbs-toggle="${escapeAttribute(row.bandKey)}" aria-expanded="${row.collapsed ? "false" : "true"}" title="${escapeAttribute(row.collapsed ? uiText(state.locale, "Expand WBS branch", "بازکردن شاخهٔ ساختار شکست") : uiText(state.locale, "Collapse WBS branch", "بستن شاخهٔ ساختار شکست"))}">${row.collapsed ? "+" : "−"}</button><span class="cp-p6-wbs-icon">${workspaceIcon("wbs")}</span>${titleMarkup}${codeMarkup}</span>`,
        guide.depth,
      );
    } else if (column.id === "activity_name" || column.id === "activity.name") {
      content = bandLabels.name ? `<span class="cp-p6-wbs-name">${escapeHtml(row.node.name)}</span>` : "";
    } else if (isStart && row.summary.startMs !== null) {
      content = escapeHtml(formatMs(row.summary.startMs));
      derived = true;
    } else if (isFinish && row.summary.finishMs !== null) {
      content = escapeHtml(formatMs(row.summary.finishMs));
      derived = true;
    } else if (isDuration && row.summary.duration !== null) {
      content = escapeHtml(bandDurationText(row.summary, formatContext));
      derived = true;
    } else if (isProgress && row.summary.progressPercent !== null) {
      content = `${row.summary.progressPercent}%`;
      derived = true;
    }
    return `<td role="gridcell" data-column-id="${escapeAttribute(column.id)}" data-column-type="${column.dataType}" data-column-alignment="${column.alignment}" data-column-pinned="${column.pinned}" data-column-frozen="${column.frozen}"${derived ? ` data-rollup="display" title="${escapeAttribute(rollupTitle)}"` : ""} class="cp-p6-column cp-p6-wbs-cell-td${printOnlyIds.has(column.id) ? " cp-print-only-column" : ""}${isTree ? " cp-p6-tree-cell" : ""}${column.pinned ? " is-pinned" : ""}${column.frozen ? " is-frozen" : ""}" style="text-align:${column.alignment};width:${column.width}px${stickyOffsets.has(column.id) ? `;--cp-p6-sticky-offset:${stickyOffsets.get(column.id)}px` : ""}">${content}</td>`;
  }).join("");
  const lineNumberCell = presentation.table.lineNumbers ? `<td role="gridcell" class="cp-p6-line-number"></td>` : "";
  const levelColor = wbsLevelColor(presentation.wbs, row.depth);
  const levelInk = wbsBandInk(presentation.wbs, row.depth);
  const bandStyle = [
    `--cp-wbs-level:${levelColor}`,
    `--cp-wbs-ink:${levelInk}`,
    `--cp-wbs-font-family:${presentationFontFamily(presentation.wbs.fontFamily)}`,
    `--cp-wbs-font-size:${presentation.wbs.fontSize}px`,
    `--cp-wbs-row-height:${presentation.wbs.rowHeight}px`,
  ].join(";");
  return `<tr role="row"${printGroupBreak ? " data-print-group-break=\"first\"" : ""} data-wbs-row="${escapeAttribute(row.wbsId)}" data-band-key="${escapeAttribute(row.bandKey)}" data-wbs-level="${Math.min(6, row.depth + 1)}" data-wbs-depth="${row.depth}" data-wbs-collapsed="${row.collapsed}" tabindex="0" aria-label="${escapeAttribute(`${row.node.localCode} ${row.node.name}`)}" aria-expanded="${row.collapsed ? "false" : "true"}" class="cp-p6-wbs-band cp-p6-tree-band${row.collapsed ? " is-collapsed" : ""}" style="${escapeAttribute(bandStyle)}">${lineNumberCell}${cells}<td class="cp-logic-column"></td><td class="cp-actions-column"></td></tr>`;
}

function activityTypeKind(activity: WorkspaceActivityRow): "milestone" | "summary" | "loe" | "task" {
  const type = String(activity.cells?.["activity.activity_type"] ?? activity.cells?.activity_type ?? "").toLowerCase();
  return type.includes("milestone") ? "milestone" : type.includes("summary") ? "summary" : type.includes("level of effort") ? "loe" : "task";
}

function activityTypeIcon(activity: WorkspaceActivityRow): string {
  const kind = activityTypeKind(activity);
  const icon: WorkspaceIconName = kind === "milestone" ? "milestone" : kind === "summary" ? "wbs" : "activity";
  return `<span class="cp-p6-activity-icon is-${kind}" aria-hidden="true">${workspaceIcon(icon)}</span>`;
}

/**
 * Edit > User Preferences context for one render pass. The factors come from
 * the project's own calendar snapshot; when it declares none, no time unit is
 * restated.
 */
type CellFormatContext = {
  formats: DisplayFormats;
  factors: TimeFactorSet | null;
};

function cellFormatContext(state: WorkspaceState, presentation: WorkspacePresentation): CellFormatContext {
  return cellFormatContextFrom(presentation.formats, state.projectCalendar?.factors ?? null);
}

/** The same context for a render path that holds the calendar, not the state. */
function cellFormatContextFrom(
  formats: DisplayFormats,
  factors: WorkspaceProjectCalendar["factors"] | null | undefined,
): CellFormatContext {
  return { formats, factors: timeFactorsFromCalendar(factors ?? null) };
}

/**
 * A band's duration rollup is printed with the Durations Format in the unit its
 * own children report, so a summary row never reads in a different unit than
 * the activities under it. Children with mixed units leave the rollup empty.
 */
function bandDurationText(summary: WorkspaceWbsGroupSummary, context: CellFormatContext): string {
  if (summary.duration === null) return "";
  const formatted = formatDurationQuantity(
    summary.duration,
    storedTimeUnit(summary.durationUnit),
    context.formats,
    context.factors,
  );
  return formatted ?? String(summary.duration);
}

/** Rollup dates follow the Dates Format, the same preference the activity cells use. */
function bandDateText(ms: number, context: CellFormatContext, calendarMode: WorkspaceState["calendarMode"]): string {
  return formatDisplayDate(new Date(ms).toISOString().slice(0, 10), calendarMode, context.formats);
}

/**
 * Bar labels read the same preferences as the grid: the Durations Format for a
 * duration value. The reference's short date (16-Aug-26) stays for the label
 * the Bar Styles dialog defines that way, because the Timescale dialog owns a
 * separate date-format control for chart dates.
 */
function ganttLabelFormat(
  calendarMode: WorkspaceCalendarMode,
  locale: string,
  context: CellFormatContext | null,
): GanttLabelFormat {
  return {
    calendarMode,
    locale,
    formatDuration: context
      ? (value, storedUnit) =>
        formatDurationQuantity(value, storedTimeUnit(storedUnit), context.formats, context.factors)
      : undefined,
  };
}

/**
 * The planned-duration column is the only cell whose unit the read model
 * states (`cells.duration_unit`, from activity_master.duration_unit or the
 * scheduled day count). Other duration-typed fields carry no unit of their own,
 * so they print as stored instead of borrowing this one.
 */
function durationCellUnit(columnId: string, cells: Readonly<Record<string, WorkspaceCellValue>> | undefined): string | null {
  if (columnId !== "duration" && columnId !== "activity.duration" && columnId !== "activity.planned_duration") return null;
  const unit = cells?.duration_unit ?? cells?.["activity.duration_unit"];
  return typeof unit === "string" ? unit : null;
}

/**
 * Field metadata for a Details-panel key: the grid column when the field is in
 * the layout, otherwise the registry row under the bare key or its "activity."
 * subject area. A key neither source types stays text and prints as stored —
 * the panel never reformats a value on a guessed type.
 */
function detailCellField(state: WorkspaceState, key: string): CellField {
  const column = state.columns.find((item) => item.id === key || item.id === `activity.${key}`);
  if (column) return { id: column.id, dataType: column.dataType, unit: column.unit ?? null };
  const field = state.p6FieldRegistry?.fields.find((item) => item.field_id === key || item.field_id === `activity.${key}`);
  if (!field) return { id: key, dataType: "text", unit: null };
  return { id: field.field_id, dataType: toWorkspaceColumnDataType(field.data_type), unit: field.unit ?? null };
}

function renderCell(
  column: WorkspaceColumn,
  activity: WorkspaceActivityRow,
  calendarMode: WorkspaceState["calendarMode"],
  context: CellFormatContext,
): string {
  if (column.id === "activity_id") return escapeHtml(activity.id);
  if (column.id === "activity_code") return escapeHtml(activity.code);
  if (column.id === "activity_name") return escapeHtml(activity.name);
  return renderCellValue(
    column,
    activity.cells?.[column.id] ?? null,
    calendarMode,
    context,
    durationCellUnit(column.id, activity.cells),
  );
}

/**
 * The subset of a column the formatters need. The grid has full columns; the
 * Details panel only has a field key, so it resolves the same metadata from the
 * layout or the field registry and passes this.
 */
type CellField = Pick<WorkspaceColumn, "id" | "dataType"> & { unit?: string | null };

/** Plain-text value for a cell under the current preferences (never escaped). */
function formatCellText(
  column: CellField,
  value: WorkspaceCellValue,
  calendarMode: WorkspaceState["calendarMode"],
  context: CellFormatContext,
  storedDurationUnit: string | null = null,
): string {
  if (value === null || value === undefined) return "—";
  if (column.id === "progress" && typeof value === "number") return `${value}%`;
  if (typeof value === "boolean") return value ? "✓" : "—";
  if (column.dataType === "date" && typeof value === "string") {
    return formatDisplayDate(value, calendarMode, context.formats);
  }
  if (column.dataType === "datetime" && typeof value === "string") {
    return formatDisplayDateTime(value, calendarMode, context.formats);
  }
  const numeric = typeof value === "number" ? value : (typeof value === "string" && value.trim() !== "" ? Number(value) : Number.NaN);
  if (isDurationColumn(column.dataType, column.unit) && Number.isFinite(numeric)) {
    const formatted = formatDurationQuantity(numeric, storedTimeUnit(storedDurationUnit), context.formats, context.factors);
    if (formatted !== null) return formatted;
  }
  if (isWorkUnitColumn(column.dataType, column.unit) && Number.isFinite(numeric)) {
    // A unit-typed column declares no time dimension, so only the decimal count
    // and label rules of the Units Format apply to it.
    const formatted = formatUnitCount(numeric, context.formats.units, null, context.formats.timeAbbreviations);
    if (formatted !== null) return formatted;
  }
  if (isCostColumn(column.dataType, column.unit) && Number.isFinite(numeric)) {
    const formatted = formatCostValue(numeric, context.formats);
    if (formatted !== null) return formatted;
  }
  return String(value);
}

function renderCellValue(
  column: CellField,
  value: WorkspaceCellValue,
  calendarMode: WorkspaceState["calendarMode"],
  context: CellFormatContext,
  storedDurationUnit: string | null = null,
): string {
  return escapeHtml(formatCellText(column, value, calendarMode, context, storedDurationUnit));
}

const GANTT_KIND_LABELS: Record<GanttBarKind, readonly [string, string]> = {
  task: ["Task", "فعالیت"],
  critical: ["Critical", "بحرانی"],
  summary: ["Summary", "خلاصه"],
  milestone: ["Milestone", "نقطه عطف"],
  progress: ["Progress", "پیشرفت"],
  actual: ["Actual", "واقعی"],
  baseline: ["Baseline", "خط مبنا"],
};

type GanttBarLayer = {
  kind: GanttBarKind;
  style: GanttBarStyle;
  leftPercent: number;
  widthPercent: number;
  /** Zero-duration milestone marker: fixed marker size instead of duration width. */
  milestone: boolean;
};

function ganttPercent(startMs: number, endMs: number, scale: GanttScale): { leftPercent: number; widthPercent: number } {
  const leftPercent = Math.max(0, Math.min(100, ((startMs - scale.startMs) / scale.rangeMs) * 100));
  const rightPercent = Math.max(0, Math.min(100, ((endMs - scale.startMs) / scale.rangeMs) * 100));
  return { leftPercent, widthPercent: Math.max(1, rightPercent - leftPercent) };
}

/** Span of a persisted auxiliary date pair (actual/baseline), never derived. */
function ganttDateSpan(activity: WorkspaceActivityRow, scale: GanttScale, prefixes: readonly string[]): { leftPercent: number; widthPercent: number } | null {
  const cells = activity.cells ?? {};
  for (const prefix of prefixes) {
    const start = cells[`${prefix}start`];
    const finish = cells[`${prefix}finish`];
    if (typeof start !== "string" || start.trim() === "" || typeof finish !== "string" || finish.trim() === "") continue;
    const startMs = Date.parse(start);
    const finishMs = Date.parse(finish);
    if (!Number.isFinite(startMs) || !Number.isFinite(finishMs) || finishMs < startMs) continue;
    return ganttPercent(startMs, finishMs, scale);
  }
  return null;
}

function renderGanttBar(layer: GanttBarLayer, top: number, height: number, progressOverlay: string, activity: WorkspaceActivityRow | undefined, bar: GanttBarGeometry, t: WorkspaceLabels, locale: string, format: GanttLabelFormat, weekDividers: readonly number[] = [], primary = false, linkHandles = false): string {
  const style = layer.style;
  const kindLabel = translateWorkspaceUiText(locale, ...GANTT_KIND_LABELS[layer.kind]);
  const width = layer.milestone ? Math.max(10, height) : layer.widthPercent;
  const geometryStyle = layer.milestone
    ? `left:${ganttRound(layer.leftPercent)}%;margin-left:-${ganttRound(width / 2)}px;width:${width}px;top:${top}px;height:${height}px;`
    : `left:${ganttRound(layer.leftPercent)}%;width:${ganttRound(width)}%;top:${top}px;height:${height}px;`;
  const startMarker = style.startShape !== "none" && style.startShape !== "bar"
    ? `<span class="cp-gantt-endpoint is-start is-${style.startShape}" data-gantt-endpoint-pattern="${style.startPattern}" style="--cp-gantt-endpoint:${style.startColor}"></span>`
    : "";
  const finishMarker = style.finishShape !== "none" && style.finishShape !== "bar"
    ? `<span class="cp-gantt-endpoint is-finish is-${style.finishShape}" data-gantt-endpoint-pattern="${style.finishPattern}" style="--cp-gantt-endpoint:${style.finishColor}"></span>`
    : "";
  const labelText = barLabelText(style.labelField, bar, activity, format);
  const labelPosition = resolveGanttLabelPosition(style.labelPosition, bar);
  const label = labelText
    ? `<span dir="ltr" class="cp-gantt-bar-label is-${labelPosition}" data-gantt-label-position="${labelPosition}">${escapeHtml(labelText)}</span>`
    : "";
  // Nonwork necking: a 1px black divider at every calendar week boundary that
  // falls inside the bar, as the desktop reference draws it.
  const dividers = style.bodyShape === "bar" && !layer.milestone
    ? weekDividers.map((percent) => `<span class="cp-gantt-bar-tick" style="left:${ganttRound(percent)}%" aria-hidden="true"></span>`).join("")
    : "";
  const title = `${bar.activityId} · ${kindLabel} · ${bar.progressPercent}%${bar.critical ? " · " + t.critical : ""}${bar.milestone ? " · " + t.milestone : ""}`;
  // Only the primary duration bar carries the relationship drag handles: its
  // edges are the authoritative start and finish, unlike a stacked overlay.
  const handles = primary && linkHandles
    ? `<span class="cp-gantt-link-edge is-start" data-gantt-link-edge="start" aria-hidden="true"></span><span class="cp-gantt-link-edge is-finish" data-gantt-link-edge="finish" aria-hidden="true"></span>`
    : "";
  return `<div class="cp-gantt-bar cp-gantt-bar-${layer.kind}${bar.critical ? " is-critical" : ""} is-body-${style.bodyShape} is-pattern-${style.pattern}"${primary ? ' data-gantt-bar-primary="true"' : ""} data-gantt-bar-kind="${layer.kind}" data-gantt-bar-row="${style.row}" data-gantt-bar-shape="${style.bodyShape}" data-gantt-bar-pattern="${style.pattern}" style="${geometryStyle}--cp-bar-body:${style.bodyColor};--cp-bar-border:${style.borderColor}" title="${escapeAttribute(title)}">${startMarker}${finishMarker}${progressOverlay}${dividers}${label}${handles}</div>`;
}

function ganttRound(value: number): number {
  return Math.round(value * 100) / 100;
}

// Zoom only changes the resolution of the shared timeline: finer scales make
// the same date range wider, which is what creates horizontal scrolling.
// GANTT_CONTENT_WIDTH lives with the scale helpers so "Fit" can reason about it.

const GANTT_LAG_UNITS: Record<string, string> = {
  "working-day": "d",
  day: "d",
  "working-week": "w",
  week: "w",
  "working-month": "mo",
  month: "mo",
  year: "y",
  hour: "h",
  minute: "m",
  percent: "%",
};

/** Compact, persisted lag/lead marker; the value is never recomputed. */
function ganttLagText(lag: { value: string; unit: string }): string {
  const trimmed = lag.value.trim();
  const sign = trimmed.startsWith("-") ? "−" : "+";
  return `${sign}${trimmed.replace(/^[+-]/, "")}${GANTT_LAG_UNITS[lag.unit] ?? ""}`;
}

function renderGantt(
  rows: readonly WorkspaceDisplayRow[],
  relationships: readonly WorkspaceRelationshipRow[],
  ganttScale: WorkspaceGanttScale,
  calendarMode: WorkspaceCalendarMode,
  scale: ReturnType<typeof createGanttScale>,
  t: WorkspaceLabels,
  selectedActivityId: string | null,
  showRelationships: boolean,
  presentation: WorkspacePresentation,
  locale: string,
  dataDate: string | null = null,
  projectCalendar: WorkspaceProjectCalendar | null = null,
  selectedActivityIds?: readonly string[],
  printGroupBreak = false,
  printWindow: PageSetupTimescaleWindow | null = null,
  ganttPanDays = 0,
  ganttZoom = 1,
  spotlight: { from: string; to: string; increments: number } | null = null,
): string {
  if (!rows.length) {
    return `<div class="cp-gantt-placeholder" role="img" aria-label="${escapeAttribute(t.gantt)}">${escapeHtml(t.noSchedule)}</div>`;
  }
  // A scope whose activities carry no schedule dates still has one Gantt row
  // per table row. There is no timeline to scale, so the rows keep empty tracks
  // under a neutral axis instead of being replaced by a "no schedule" claim.
  const hasTimeline = scale !== null;
  // Help's axis gestures enter the drawing here and nowhere else: the panned
  // window feeds every tick, period group, bar, link and grid line below, and
  // the multiplier only stretches the pixel width they are laid out across.
  // Neither touches an activity date, and the printed twin is deliberately
  // called without them so a page-setup window stays anchored to the data.
  const viewScale: GanttScale = panGanttScale(scale, ganttPanDays) ?? { startMs: 0, endMs: 1, rangeMs: 1 };
  // CB-31 — the Timescale Start/Finish window (Help `:33650-33651`, `:33654-33658`)
  // bounds the PRINTED axis to a date range without filtering rows: when the Options
  // tab sets one, the printed board is a second pass over the same rows with the scale
  // clipped to the window, and the screen board keeps the full scale. The two swap by
  // media query in styles.css; without a window the markup is exactly one board.
  const windowedScale = scale !== null && printWindow ? clipGanttScale(scale, printWindow) : null;
  // Every derived value on the chart — band rollups, bar duration labels — is
  // printed with the same preferences the table uses.
  const formatContext = cellFormatContextFrom(presentation.formats, projectCalendar?.factors ?? null);

  const activities = rows
    .filter((row): row is Extract<WorkspaceDisplayRow, { kind: "activity" }> => row.kind === "activity")
    .map((row) => row.activity);
  const bars = activities
    .map((activity) => createGanttBarGeometry(activity, viewScale))
    .filter((bar): bar is GanttBarGeometry => bar !== null);

  const gantt = presentation.gantt;
  const rowHeight = ganttRowPitch(presentation.table.rowHeight);
  // Bands and activity rows have different heights, so the chart uses one
  // cumulative row metric for bars, links, sight lines and the progress line.
  const { metrics: rowMetrics, total: rowsHeight } = ganttDisplayMetrics(rows, rowHeight, presentation.wbs.rowHeight);
  const rowCenters = rowMetrics.map((metric) => metric.center);
  const contentWidth = ganttContentWidthPx(ganttScale, ganttZoom);
  const activityById = new Map(activities.map((activity) => [activity.id, activity]));
  const barById = new Map(bars.map((bar) => [bar.activityId, bar]));
  const rowIndexByActivity = new Map<string, number>();
  rows.forEach((row, index) => {
    if (row.kind === "activity") rowIndexByActivity.set(row.activity.id, index);
  });
  const ticks = hasTimeline ? createGanttAxisTicks(viewScale, ganttScale) : [];
  const links = createGanttLinkGeometry(relationships, bars, rowIndexByActivity, { rowHeight, rowCenters, xUnits: 10 });
  const scaleModeLabels: Record<WorkspaceGanttScale, string> = {
    day: t.scaleDay,
    week: t.scaleWeek,
    month: t.scaleMonth,
    quarter: t.scaleQuarter,
    year: t.scaleYear,
  };
  const toolbar = `<div class="cp-gantt-toolbar" aria-label="${escapeAttribute(uiText(locale, "Gantt chart controls", "کنترل‌های نمودار گانت"))}"><div class="cp-gantt-scale-controls" role="group" aria-label="${escapeAttribute(t.ganttScaleLabel)}">${(["day", "week", "month", "quarter", "year"] as const).map((mode) => `<button type="button" class="cp-gantt-scale-button${mode === ganttScale ? " is-active" : ""}" data-gantt-scale="${mode}" aria-pressed="${mode === ganttScale ? "true" : "false"}">${escapeHtml(scaleModeLabels[mode])}</button>`).join("")}</div><button type="button" class="cp-gantt-relationships-toggle${showRelationships ? " is-active" : ""}" data-gantt-relationships-toggle="${showRelationships ? "false" : "true"}" aria-pressed="${showRelationships ? "true" : "false"}" title="${escapeAttribute(t.ganttLinksToggle)}"><span>${escapeHtml(t.ganttLinksToggle)}</span><strong>${escapeHtml(showRelationships ? t.ganttLinksOn : t.ganttLinksOff)}</strong></button></div>`;
  const axis = hasTimeline ? (() => {
    const timescale = presentation.timescale;
    const ordinalStartMs = timescale.ordinalStart
      ? Date.parse(`${timescale.ordinalStart}T00:00:00Z`)
      : viewScale.startMs;
    const groupLabel = (unit: "year" | "quarter" | "month" | "week", group: GanttPeriodGroup): string => {
      if (unit === "year") {
        const formatted = formatWorkspaceCalendarDate(group.date, calendarMode);
        return formatted.split(/[\/\-]/)[0] ?? formatted;
      }
      if (unit === "quarter") {
        const year = formatWorkspaceCalendarDate(group.date, calendarMode).split(/[\/\-]/)[0] ?? "";
        const month = Number(group.date.slice(5, 7));
        return `Qtr ${Math.floor((month - 1) / 3) + 1}, ${year}`.trim();
      }
      if (unit === "month") {
        const calendar = calendarMode === "jalali" ? "-u-ca-persian" : "";
        const language = locale === "fa" ? "fa-IR" : "en-US";
        try {
          return new Intl.DateTimeFormat(`${language}${calendar}`, {
            timeZone: "UTC", month: "long", year: "numeric",
          }).format(new Date(`${group.date}T00:00:00Z`));
        } catch {
          return group.date.slice(0, 7);
        }
      }
      return `W${isoWeekNumber(group.startMs)}`;
    };
    const majorUnit = timescaleMajorUnit(timescale.interval);
    const groupUnits: ("year" | "quarter" | "month" | "week")[] = [];
    if (timescale.dateFormat === "primary") {
      if (timescale.lines === 3 && majorUnit !== "year") groupUnits.push("year");
      groupUnits.push(majorUnit);
    }
    // When the zoom already labels a unit, repeating it in a period row would
    // print the same text twice, so the duplicated row is omitted.
    const renderedGroupUnits = groupUnits.filter((unit) => unit !== ganttScale);
    const groupsByUnit = new Map(
      renderedGroupUnits.map((unit) => [unit, createGanttPeriodGroups(viewScale, unit)]),
    );
    const axisHeight = Math.max(20, 19 + renderedGroupUnits.length * 18);
    const groupRows = renderedGroupUnits.map((unit) => `<div class="cp-gantt-timescale-groups" data-timescale-group-unit="${unit}" data-gantt-axis-pan="${unit}" style="height:18px">${
      (groupsByUnit.get(unit) ?? []).map((group) => `<span class="cp-gantt-timescale-group" data-timescale-group="${escapeAttribute(group.date)}" title="${escapeAttribute(groupLabel(unit, group))}" style="left:${group.leftPercent}%;width:${group.widthPercent}%">${escapeHtml(groupLabel(unit, group))}</span>`).join("")
    }</div>`).join("");
    const shortMonthLabel = (date: string): string => {
      const calendar = calendarMode === "jalali" ? "-u-ca-persian" : "";
      const language = locale === "fa" ? "fa-IR" : "en-US";
      try {
        return new Intl.DateTimeFormat(`${language}${calendar}`, {
          timeZone: "UTC", month: "short",
        }).format(new Date(`${date}T00:00:00Z`));
      } catch {
        return date.slice(5, 7);
      }
    };
    const tickMarkup = ticks.map((tick, index) => {
    const fullLabel = formatWorkspaceCalendarDate(tick.date, calendarMode);
    // At day resolution daily ticks are too close together for the full date,
    // so the DOM keeps the complete label (and tooltip) while CSS renders only
    // the day number through data-gantt-day.
    const dayLabel = fullLabel.split(/[\/\-]/).filter(Boolean).pop() ?? fullLabel;
    const compactDay = presentation.timescale.dateFormat === "primary" && presentation.timescale.type !== "week-of-year" && ganttScale === "day";
    const dayAttribute = compactDay ? ` data-gantt-day="${escapeAttribute(dayLabel)}"` : "";
    const primary = timescale.dateFormat === "primary";
    // A month timescale prints the month name over its period, as the desktop
    // reference does ("Aug", "Sep"). The first tick may be the range start
    // rather than the first day of a month, so it still names its month.
    const compactMonth = primary && ganttScale === "month";
    const label = !primary
      ? String(ordinalNumberAt(tick.atMs, ordinalStartMs, timescale.ordinalInterval))
      : timescale.type === "week-of-year"
        ? `W${isoWeekNumber(tick.atMs)}`
        : compactMonth
          ? shortMonthLabel(tick.date)
          : fullLabel;
    return `<span class="cp-gantt-axis-tick${index === 0 ? " is-first" : tick.leftPercent > 88 ? " is-last" : ""}${compactDay ? " is-day" : ""}${compactMonth ? " is-month" : ""}" data-gantt-tick="${escapeAttribute(tick.date)}"${dayAttribute} title="${escapeAttribute(fullLabel)}" style="left:${tick.leftPercent}%">${escapeHtml(label)}</span>`;
    }).join("");
    return `<div class="cp-gantt-axis" tabindex="-1" data-timescale-lines="${timescale.lines}" data-timescale-format="${timescale.dateFormat}" data-timescale-interval="${timescale.interval}" data-timescale-type="${timescale.type}" style="height:${axisHeight}px;--cp-timescale-height:${axisHeight}px;--cp-timescale-font-size:${timescale.fontSize}px;--cp-timescale-color:${timescale.textColor};--cp-timescale-bg:${timescale.backgroundColor}"><div class="cp-gantt-axis-track">${groupRows}<div class="cp-gantt-timescale-ticks" data-gantt-axis-stretch="true">${tickMarkup}</div></div></div>`;
  })() : `<div class="cp-gantt-axis is-unscheduled" aria-hidden="true" style="height:20px;--cp-timescale-height:20px"></div>`;
  const linkSvg = showRelationships && links.length
    ? `<svg class="cp-gantt-links" viewBox="0 0 1000 ${rowsHeight}" preserveAspectRatio="none" role="img" aria-label="${escapeAttribute(t.ganttLinks)}" style="height:${rowsHeight}px"><defs><marker id="cp-gantt-arrow" markerUnits="userSpaceOnUse" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path class="cp-gantt-arrow-head" d="M 0 0 L 6 3 L 0 6 z"></path></marker><marker id="cp-gantt-arrow-critical" markerUnits="userSpaceOnUse" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path class="cp-gantt-arrow-head is-critical" d="M 0 0 L 6 3 L 0 6 z"></path></marker></defs>${links.map((link) => `<path class="cp-gantt-link${link.critical ? " is-critical" : ""}" data-gantt-link="${escapeAttribute(link.relationshipId)}" data-link-type="${link.type}" data-link-from="${escapeAttribute(link.predecessorId)}" data-link-to="${escapeAttribute(link.successorId)}" data-link-from-x="${link.fromX}" data-link-to-x="${link.toX}" data-link-lane-x="${link.laneX}" data-link-from-y="${link.fromY}" data-link-to-y="${link.toY}" d="${escapeAttribute(link.path)}" marker-end="url(#cp-gantt-arrow${link.critical ? "-critical" : ""})" vector-effect="non-scaling-stroke"><title>${escapeHtml(`${link.type} ${link.predecessorId} → ${link.successorId}${link.lag ? ` (${ganttLagText(link.lag)}${link.lag.unit === "percent" ? "" : " " + link.lag.unit})` : ""}`)}</title></path><path class="cp-gantt-link-hit" data-gantt-link-hit="${escapeAttribute(link.relationshipId)}" d="${escapeAttribute(link.path)}" aria-hidden="true"></path>`).join("")}</svg>`
    : "";
  // Lag and lead badges sit on the routing lane in HTML space, so they stay
  // upright and unscaled while the SVG stretches with the pane width.
  const lagBadges = showRelationships && links.some((link) => link.lag)
    ? `<div class="cp-gantt-lag-layer">${links.filter((link) => link.lag).map((link) => `<span class="cp-gantt-link-lag${link.lag && link.lag.value.trim().startsWith("-") ? " is-lead" : ""}" data-gantt-lag-for="${escapeAttribute(link.relationshipId)}" style="left:${link.laneX}%;top:${ganttRound((link.fromY + link.toY) / 2)}px" title="${escapeAttribute(`${link.type} ${link.predecessorId} → ${link.successorId}: ${ganttLagText(link.lag!)} ${link.lag!.unit}`)}">${escapeHtml(ganttLagText(link.lag!))}</span>`).join("")}</div>`
    : "";
  // Grid lines come from the same tick list as the axis; a CSS gradient cannot
  // follow month lengths, so the DOM carries exact percentages.
  // The reference chart has no fine vertical grid: only the period boundaries
  // (month starts, or year starts at the year zoom) are drawn, as dashed lines.
  const gridLines = hasTimeline ? createGanttAxisTicks(viewScale, ganttScale === "year" ? "year" : "month")
    .map((tick) => `<span class="cp-gantt-grid-line" data-gantt-grid="${escapeAttribute(tick.date)}" style="left:${tick.leftPercent}%"></span>`)
    .join("") : "";
  // Sight Lines tab: minor vertical lines follow the visible tick resolution.
  const minorVertical = gantt.sightLines.minorVertical
    ? ticks
      .filter((tick) => tick.leftPercent > 0.2)
      .map((tick) => `<span class="cp-gantt-grid-line is-minor" data-gantt-grid-minor="${escapeAttribute(tick.date)}" style="left:${tick.leftPercent}%"></span>`)
      .join("")
    : "";
  // Non-working shading comes from the primary calendar's persisted snapshot
  // and the Shared Core day-facts projection. The Bars dialog can hide the
  // layer without touching the calendar, the snapshot or any bar geometry.
  const nonWorkingBands = hasTimeline && gantt.showCalendarNonWorkingTime && projectCalendar?.status === "loaded"
    ? createGanttNonWorkingBands(viewScale, {
      workingWeekdays: projectCalendar.workingWeekdays,
      holidays: projectCalendar.holidays,
      workingDates: projectCalendar.workingDates,
      nonWorkingDates: projectCalendar.nonWorkingDates,
    })
    : [];
  const nonWorkingLayer = nonWorkingBands.length
    ? `<div class="cp-gantt-nonworking" aria-hidden="true">${nonWorkingBands.map((band) => `<span class="cp-gantt-nonworking-band is-${band.kind}" data-gantt-nonworking="${band.kind}" data-nonworking-from="${band.fromDate}" data-nonworking-to="${band.toDate}" data-nonworking-days="${band.days}" style="left:${ganttRound(band.leftPercent)}%;width:${ganttRound(band.widthPercent)}%" title="${escapeAttribute(`${band.kind === "holiday" ? "Holiday" : "Non-working day"} ${band.fromDate}${band.toDate === band.fromDate ? "" : ` – ${band.toDate}`}`)}"></span>`).join("")}</div>`
    : "";
  // Horizontal sight lines: one before every summary band, plus the documented
  // row interval. They live in the body layer so they scroll with the chart.
  const horizontalSight: string[] = [];
  if (gantt.sightLines.beforeSummaries) {
    rows.forEach((row, index) => {
      if (row.kind === "wbs") horizontalSight.push(`<span class="cp-gantt-sight-line is-horizontal is-major" style="top:${rowMetrics[index]?.top ?? 0}px"></span>`);
    });
  }
  if (gantt.sightLines.rowInterval > 0) {
    for (let index = gantt.sightLines.rowInterval; index < rows.length; index += gantt.sightLines.rowInterval) {
      horizontalSight.push(`<span class="cp-gantt-sight-line is-horizontal is-minor" style="top:${rowMetrics[index]?.top ?? 0}px"></span>`);
    }
  }
  // Completion-percentage point line over the persisted progress of every bar.
  // The Data Date is computed first so each point can be read against it: left
  // of the date is behind schedule, on it is on schedule, right of it is ahead.
  const dataDateMs = dataDate ? Date.parse(`${dataDate.slice(0, 10)}T00:00:00Z`) : Number.NaN;
  const dataDatePercent = hasTimeline && Number.isFinite(dataDateMs)
    ? ((dataDateMs - viewScale.startMs) / viewScale.rangeMs) * 100
    : Number.NaN;
  const progressRelations = { behind: 0, on: 0, ahead: 0 };
  const progressPoints = gantt.progressLine.visible
    ? rows
      .map((row, index) => {
        if (row.kind !== "activity") return null;
        const bar = barById.get(row.activity.id);
        if (!bar) return null;
        const share = Math.min(100, Math.max(0, bar.progressPercent)) / 100;
        const x = bar.leftPercent + bar.widthPercent * share;
        const relation = progressPointRelation(x, dataDatePercent, viewScale.rangeMs);
        if (relation) progressRelations[relation] += 1;
        return { x, y: rowMetrics[index]?.center ?? 0 };
      })
      .filter((point): point is { x: number; y: number } => point !== null)
    : [];
  const progressDateAttributes = Number.isFinite(dataDatePercent)
    ? ` data-gantt-progress-data-date="${escapeAttribute(dataDate!.slice(0, 10))}" data-gantt-progress-behind="${progressRelations.behind}" data-gantt-progress-on="${progressRelations.on}" data-gantt-progress-ahead="${progressRelations.ahead}"`
    : "";
  const progressLine = progressPoints.length > 1
    ? `<svg class="cp-gantt-progress-line-layer" viewBox="0 0 1000 ${rowsHeight}" preserveAspectRatio="none" style="height:${rowsHeight}px;--cp-progress-color:${gantt.progressLine.color};--cp-progress-width:${gantt.progressLine.thickness}px" aria-hidden="true"${progressDateAttributes}><path class="cp-gantt-progress-line" data-gantt-progress-line="${progressPoints.length}" d="${progressPoints.map((point, index) => `${index === 0 ? "M" : "L"} ${ganttRound(point.x * 10)} ${ganttRound(point.y)}`).join(" ")}"/></svg>`
    : "";
  const dataDateLine = gantt.dataDateLine.visible && Number.isFinite(dataDatePercent) && dataDatePercent >= 0 && dataDatePercent <= 100
    ? `<span class="cp-gantt-data-date is-${gantt.dataDateLine.style}" data-gantt-data-date="${escapeAttribute(dataDate!.slice(0, 10))}" style="left:${ganttRound(dataDatePercent)}%;--cp-data-date-color:${gantt.dataDateLine.color};--cp-data-date-width:${gantt.dataDateLine.thickness}px"><span class="cp-gantt-data-date-label">${escapeHtml(uiText(locale, "Data Date", "تاریخ داده"))}</span></span>`
    : "";
  // CB-69 — Help's Tools toolbar row says the module "highlights the activities that fall between
  // the last data date and the new data date in the Gantt Chart" (engineering pages.txt:3159-3162),
  // and Ch.6 derives the second date from the displayed timescale interval (:15046-15048). The band
  // arrives already measured by `spotlightWindow` (workspace-model.ts:733-760); all this does is put
  // it on the same percent ruler the Data Date line uses, and mark the rows inside it. The curtain is
  // clamped to the visible window: when the band has been panned out of view the chart paints no
  // sliver of it, but the row marks and the counted attributes below stay, so "the feature is on and
  // N rows fall in the band" remains a claim the harness can read off a scrolled chart.
  const spotlightIds = new Set(
    spotlight
      ? rows
        .map((row) => (row.kind === "activity" && isSpotlightedActivity(spotlight, row.activity) ? row.activity.id : null))
        .filter((id): id is string => id !== null)
      : [],
  );
  const spotlightEdges = spotlight
    ? [Date.parse(`${spotlight.from}T00:00:00Z`), Date.parse(`${spotlight.to}T00:00:00Z`)]
    : [Number.NaN, Number.NaN];
  const spotlightPercent = spotlight && hasTimeline && Number.isFinite(spotlightEdges[0]) && Number.isFinite(spotlightEdges[1])
    ? [((spotlightEdges[0] - viewScale.startMs) / viewScale.rangeMs) * 100, ((spotlightEdges[1] - viewScale.startMs) / viewScale.rangeMs) * 100]
    : null;
  const spotlightOn = spotlightPercent !== null && spotlightPercent[1] >= 0 && spotlightPercent[0] <= 100;
  const spotlightLayer = spotlight && spotlightPercent && spotlightOn
    ? `<div class="cp-gantt-spotlight" data-gantt-spotlight-band="visible" data-gantt-spotlight-from="${escapeAttribute(spotlight.from)}" data-gantt-spotlight-to="${escapeAttribute(spotlight.to)}" data-gantt-spotlight-increments="${spotlight.increments}" aria-hidden="true" style="left:${ganttRound(Math.max(0, spotlightPercent[0]))}%;width:${ganttRound(Math.min(100, spotlightPercent[1]) - Math.max(0, spotlightPercent[0]))}%"><span class="cp-gantt-spotlight-label">${escapeHtml(uiText(locale, "Progress Spotlight", "نورافکن پیشرفت"))}</span></div>`
    : "";
  const spotlightAttributes = spotlight
    ? ` data-gantt-spotlight="on" data-gantt-spotlight-from="${escapeAttribute(spotlight.from)}" data-gantt-spotlight-to="${escapeAttribute(spotlight.to)}" data-gantt-spotlight-increments="${spotlight.increments}" data-gantt-spotlight-rows="${spotlightIds.size}" data-gantt-spotlight-band="${spotlightOn ? "visible" : "outside-window"}"`
    : "";
  // CB-69 — Help gives the band a second gesture besides the press: "To increase/decrease the area
  // between the previous data date and the new date by one or more timescale increments, drag the data
  // date line in the Gantt Chart" (engineering pages.txt:15110-15112). CUBISITE's data date is a stored
  // project field rather than a pointer target, so what the operator drags is the curtain's own
  // new-data-date edge - the line the product paints where Help's new data date would sit. The handle is
  // a real slider so the identical gesture has a keyboard route, and it paints only while that edge is
  // inside the visible window; a band panned off screen stays counted by the attributes above.
  const spotlightBandDays = spotlight
    ? Math.max(0, (spotlightEdges[1] - spotlightEdges[0]) / 86400000)
    : 0;
  const spotlightIncrementDays = spotlight && spotlight.increments > 0 ? spotlightBandDays / spotlight.increments : 0;
  const spotlightEdge = spotlight && spotlightPercent && spotlightOn && spotlightPercent[1] >= 0 && spotlightPercent[1] <= 100
    ? `<span class="cp-gantt-spotlight-edge" role="slider" tabindex="0" data-spotlight-resize="east" data-gantt-spotlight-edge="visible" data-spotlight-span="${spotlight.increments}" data-spotlight-increment-days="${ganttRound(spotlightIncrementDays)}" aria-orientation="vertical" aria-valuemin="1" aria-valuemax="3650" aria-valuenow="${spotlight.increments}" aria-valuetext="${escapeAttribute(uiText(locale, `${spotlight.increments} timescale increment${spotlight.increments === 1 ? "" : "s"} from ${spotlight.from} to ${spotlight.to}`, `${spotlight.increments} بازه از ${spotlight.from} تا ${spotlight.to}`))}" aria-label="${escapeAttribute(uiText(locale, "Progress Spotlight new data date", "تاریخ دادهٔ جدید نورافکن پیشرفت"))}" title="${escapeAttribute(uiText(locale, "Drag to widen or narrow the spotlighted period by timescale increments", "برای گسترش یا کاهش بازه نورافکن با بازه‌های مقیاس زمانی بکشید"))}" style="left:${ganttRound(spotlightPercent[1])}%"><span class="cp-gantt-spotlight-edge-knob"></span></span>`
    : "";
  // CB-69 — Help's Ch.6 adds a consequence to the switch: spotlighting "turns off automatic
  // scheduling" (engineering pages.txt:15056-15059). CUBISITE has no automatic scheduler: nothing in
  // the product reschedules rows on its own, so the honest reading is that the feature only
  // highlights. The sentence is painted rather than hidden in a tooltip because the alternative is a
  // silent divergence between what Help promises and what the press does, and this line does not
  // promise what it cannot witness. The counts and the derived pair ride along so the chart states
  // the same facts the harness reads off the attributes.
  const spotlightNote = spotlight
    ? `<p class="cp-gantt-spotlight-note" data-gantt-spotlight-note="on" data-gantt-spotlight-count="${spotlightIds.size}" data-gantt-spotlight-band-days="${Math.max(0, Math.round((spotlightEdges[1] - spotlightEdges[0]) / 86400000))}">${escapeHtml(uiText(locale, `Progress Spotlight highlights ${spotlightIds.size} activit${spotlightIds.size === 1 ? "y" : "ies"} between ${spotlight.from} and ${spotlight.to}. CUBISITE has no automatic scheduling to switch off, so nothing else changes.`, `نورافکن پیشرفت ${spotlightIds.size} فعالیت را بین ${spotlight.from} و ${spotlight.to} پررنگ می‌کند. کیوبیسایت زمان‌بندی خودکاری ندارد که خاموش شود، پس چیز دیگری تغییر نمی‌کند.`))}</p>`
    : "";
  // Legend follows the General tab: only bar types that are actually displayed.
  const legendKinds = GANTT_BAR_KINDS.filter((kind) => presentation.bars[kind].visible);
  const legend = gantt.legend.visible && legendKinds.length
    ? `<div class="cp-gantt-legend is-${gantt.legend.position}" data-gantt-legend="${gantt.legend.position}" aria-label="${escapeAttribute(uiText(locale, "Gantt legend", "راهنمای گانت"))}">${legendKinds.map((kind) => {
      const style = presentation.bars[kind];
      return `<span class="cp-gantt-legend-item" data-gantt-legend-kind="${kind}"><span class="cp-gantt-legend-swatch is-${style.bodyShape} is-pattern-${style.pattern}" style="--cp-legend-color:${style.bodyColor};--cp-legend-border:${style.borderColor}"></span>${escapeHtml(translateWorkspaceUiText(locale, ...GANTT_KIND_LABELS[kind]))}</span>`;
    }).join("")}</div>`
    : "";
  const legendTop = gantt.legend.visible && gantt.legend.position === "top" ? legend : "";
  const legendBottom = gantt.legend.visible && gantt.legend.position === "bottom" ? legend : "";
  const rowsMarkup = renderGanttRows(rows, barById, activityById, presentation, rowHeight, rowMetrics, selectedActivityId, t, locale, viewScale, calendarMode, selectedActivityIds ? new Set(selectedActivityIds) : null, showRelationships, formatContext, printGroupBreak, spotlight ? spotlightIds : null);

  const board = `<div class="cp-gantt-board" role="region" aria-label="${escapeAttribute(t.gantt)}" data-gantt-scale-mode="${ganttScale}" data-gantt-pan-days="${ganttPanDays}" data-gantt-zoom="${ganttZoom}" data-gantt-days="${hasTimeline ? (viewScale.rangeMs / GANTT_DAY_MS).toFixed(4) : "0"}" data-gantt-window-start="${escapeAttribute(hasTimeline ? new Date(viewScale.startMs).toISOString().slice(0, 10) : "")}" data-gantt-window-end="${escapeAttribute(hasTimeline ? new Date(viewScale.endMs).toISOString().slice(0, 10) : "")}" data-bar-labels="${gantt.showBarLabels}"${spotlightAttributes} style="--cp-gantt-row-height:${rowHeight}px;--cp-gantt-rows-height:${rowsHeight}px;--cp-gantt-content-width:${contentWidth}px;--cp-bar-label-size:${gantt.labelFontSize}px;--cp-bar-label-color:${gantt.labelColor}">${toolbar}${spotlightNote}${legendTop}<div class="cp-gantt-chart" style="--cp-gantt-rows:${rows.length}" data-gantt-rows="${rows.length}">${axis}<div class="cp-gantt-body" data-gantt-body="${rows.length}" style="height:${rowsHeight}px">${nonWorkingLayer}${spotlightLayer}${spotlightEdge}${gridLines || minorVertical ? `<div class="cp-gantt-grid" aria-hidden="true">${gridLines}${minorVertical}</div>` : ""}${horizontalSight.length ? `<div class="cp-gantt-sight-lines" aria-hidden="true">${horizontalSight.join("")}</div>` : ""}${rowsMarkup}${progressLine}${dataDateLine}${linkSvg}${lagBadges}</div>${legendBottom}</div></div>`;
  if (!windowedScale) return board;
  // The windowed twin recomputes every bar, tick, link and sight line against the
  // clipped scale; the copy stays out of the screen and the original out of the print.
  // CB-69 — the printed twin deliberately carries no spotlight band. Help makes Progress Spotlight a
  // Gantt Chart highlight reached from the Tools toolbar or the View menu (engineering
  // pages.txt:3155-3162, :15041-15042); nothing in Ch.6 or in Page Setup prints a spotlighted range,
  // and a shaded curtain on paper would claim a Page Setup option CUBISITE does not have. The screen
  // chart is the surface Help describes, so the band stops there.
  const printBoard = renderGantt(rows, relationships, ganttScale, calendarMode, windowedScale, t, selectedActivityId, showRelationships, presentation, locale, dataDate, projectCalendar, selectedActivityIds, printGroupBreak);
  return `<div class="cp-gantt-print-window has-print-window"><div class="cp-gantt-screen-layer">${board}</div><div class="cp-gantt-print-layer">${printBoard}</div></div>`;
}

function renderGanttRows(
  rows: readonly WorkspaceDisplayRow[],
  barById: ReadonlyMap<string, GanttBarGeometry>,
  activityById: ReadonlyMap<string, WorkspaceActivityRow>,
  presentation: WorkspacePresentation,
  rowHeight: number,
  rowMetrics: readonly GanttRowMetric[],
  selectedActivityId: string | null,
  t: WorkspaceLabels,
  locale: string,
  scale: GanttScale,
  calendarMode: WorkspaceCalendarMode,
  selectedIds: ReadonlySet<string> | null = null,
  showRelationships = false,
  formatContext: CellFormatContext | null = null,
  printGroupBreak = false,
  spotlightIds: ReadonlySet<string> | null = null,
): string {
  const labelFormat = ganttLabelFormat(calendarMode, locale, formatContext);
  return rows.map((row, index) => {
    const next = rows[index + 1];
    // The reference rules a dashed line only where a group branch finishes, not
    // around every row, so branch extents read without a full row grid.
    const groupEnd = !next || next.depth < row.depth || (isWorkspaceBandRow(row) && next.depth <= row.depth);
    const metric = rowMetrics[index];
    if (row.kind === "wbs") {
      return renderGanttWbsRow(row, presentation, t, locale, scale, calendarMode, groupEnd, Math.max(14, (metric?.height ?? presentation.wbs.rowHeight) - 1), labelFormat, printGroupBreak);
    }
    if (row.kind === "fieldGroup") {
      return renderGanttFieldGroupRow(row, presentation, locale, scale, calendarMode, groupEnd, Math.max(14, (metric?.height ?? presentation.wbs.rowHeight) - 1), labelFormat, printGroupBreak);
    }
    return renderGanttActivityRow(row.activity, barById.get(row.activity.id), activityById, presentation, metric?.height ?? rowHeight, selectedActivityId, t, locale, scale, calendarMode, row.depth, groupEnd, selectedIds, showRelationships, labelFormat, spotlightIds);
  }).join("");
}

function summaryLabelText(field: GanttBarStyle["labelField"], row: WorkspaceWbsGroupRow, format: GanttLabelFormat = {}): string {
  switch (field) {
    case "activity-id": return row.node.localCode;
    case "activity-name": return row.node.name;
    case "finish-id-name": {
      const finish = row.summary.finishMs === null ? "" : new Date(row.summary.finishMs).toISOString().slice(0, 10);
      return ganttFinishIdName(finish, row.node.localCode, row.node.name, format);
    }
    case "duration": return bandLabelDuration(row.summary, format);
    case "progress": return row.summary.progressPercent === null ? "" : `${Math.round(row.summary.progressPercent)}%`;
    default: return "";
  }
}

/** A band label prints the rollup in the Durations Format, or as stored. */
function bandLabelDuration(summary: WorkspaceWbsGroupSummary, format: GanttLabelFormat): string {
  if (summary.duration === null) return "";
  const formatted = format.formatDuration
    ? format.formatDuration(summary.duration, summary.durationUnit)
    : null;
  return formatted ?? String(summary.duration);
}

type GroupBandBarLayer = { kind: GanttBarKind; style: GanttBarStyle };

/**
 * Bar Styles > Bar Settings selects which bars paint a WBS/grouping band.
 * A bar with "Show bar for grouping bands" always paints the band; a bar with
 * "Show bar when collapsed" joins only when the band is collapsed. The summary
 * kind keeps its historical role as the default band bar.
 */
function groupBandBarLayers(presentation: WorkspacePresentation, collapsed: boolean): GroupBandBarLayer[] {
  return GANTT_BAR_KINDS
    .filter((kind) => {
      const style = presentation.bars[kind];
      if (!style.visible) return false;
      return style.showForGroupingBands || (collapsed && style.showWhenCollapsed);
    })
    .map((kind) => ({ kind, style: presentation.bars[kind] }));
}

function renderGroupBandBars(
  layers: readonly GroupBandBarLayer[],
  summary: WorkspaceWbsGroupSummary,
  primaryKind: GanttBarKind | null,
  labelText: (kind: GanttBarKind) => string,
  identityAttributes: string,
  scale: GanttScale,
  title: string,
): string {
  const hasSpan = summary.startMs !== null && summary.finishMs !== null && summary.finishMs >= summary.startMs;
  if (!hasSpan) return "";
  const geometry = ganttPercent(summary.startMs as number, summary.finishMs as number, scale);
  const endpoint = (shape: GanttBarStyle["startShape"], color: string, pattern: GanttBarStyle["pattern"], edge: "start" | "finish"): string =>
    shape !== "none" && shape !== "bar"
      ? `<span class="cp-gantt-endpoint is-${edge} is-${shape}" data-gantt-endpoint-pattern="${pattern}" style="--cp-gantt-endpoint:${color}"></span>`
      : "";
  return layers.map(({ kind, style }) => {
    const height = Math.max(3, Math.min(24, style.height));
    const caps = style.startShape === "bar" && style.finishShape === "bar"
      ? `<span class="cp-gantt-summary-cap is-start" aria-hidden="true"></span><span class="cp-gantt-summary-cap is-finish" aria-hidden="true"></span>`
      : `${endpoint(style.startShape, style.startColor, style.startPattern, "start")}${endpoint(style.finishShape, style.finishColor, style.finishPattern, "finish")}`;
    const labelPosition = resolveGanttLabelPosition(style.labelPosition, geometry);
    const text = kind === primaryKind ? labelText(kind).trim() : "";
    const label = text
      ? `<span dir="ltr" class="cp-gantt-bar-label is-${labelPosition}" data-gantt-label-position="${labelPosition}">${escapeHtml(text)}</span>`
      : "";
    // Row 1 is the default band lane; rows 2 and 3 offset downward so several
    // grouping bars stay distinguishable on the same band.
    const rowOffset = style.row > 1 ? `;top:calc(50% + ${(style.row - 1) * 8}px)` : "";
    return `<div class="cp-gantt-summary-bar is-body-${style.bodyShape} is-pattern-${style.pattern}" data-gantt-summary="derived" ${identityAttributes} data-gantt-bar-kind="${kind}" data-gantt-bar-row="${style.row}" data-gantt-bar-shape="${style.bodyShape}" data-gantt-bar-pattern="${style.pattern}" style="left:${ganttRound(geometry.leftPercent)}%;width:${ganttRound(geometry.widthPercent)}%;height:${height}px;--cp-bar-body:${style.bodyColor};--cp-bar-border:${style.borderColor}${rowOffset}" title="${escapeAttribute(title)}">${caps}${label}</div>`;
  }).join("");
}

function renderGanttWbsRow(
  row: WorkspaceWbsGroupRow,
  presentation: WorkspacePresentation,
  t: WorkspaceLabels,
  locale: string,
  scale: GanttScale,
  calendarMode: WorkspaceCalendarMode,
  groupEnd: boolean,
  rowHeight: number,
  labelFormat: GanttLabelFormat = {},
  printGroupBreak = false,
): string {
  const title = uiText(
    locale,
    `WBS ${row.node.localCode}: summary derived from ${row.summary.activityCount} persisted activities`,
    `WBS ${row.node.localCode}: خلاصهٔ مشتق‌شده از ${row.summary.activityCount} فعالیت ذخیره‌شده`,
  );
  const layers = groupBandBarLayers(presentation, row.collapsed);
  const primaryKind = layers.some((layer) => layer.kind === "summary")
    ? "summary"
    : layers[0]?.kind ?? null;
  const bar = renderGroupBandBars(
    layers,
    row.summary,
    primaryKind,
    (kind) => summaryLabelText(presentation.bars[kind].labelField, row, labelFormat),
    `data-gantt-wbs-id="${escapeAttribute(row.wbsId)}"`,
    scale,
    title,
  );
  const color = wbsLevelColor(presentation.wbs, row.depth);
  // The group row uses the band height, so it stays level with the table band
  // even when the band typography needs a taller row.
  return `<div class="cp-gantt-row cp-gantt-group-row${groupEnd ? " is-group-end" : ""}"${printGroupBreak ? " data-print-group-break=\"first\"" : ""} data-gantt-wbs-id="${escapeAttribute(row.wbsId)}" data-gantt-depth="${row.depth}" tabindex="-1" data-wbs-level="${Math.min(6, row.depth + 1)}" style="--cp-wbs-level:${color};--cp-gantt-row-height:${rowHeight}px" aria-label="${escapeAttribute(title)}"><div class="cp-gantt-track">${bar}</div></div>`;
}

function fieldGroupSummaryLabelText(field: GanttBarStyle["labelField"], row: WorkspaceFieldGroupRow, format: GanttLabelFormat = {}): string {
  switch (field) {
    case "activity-id":
    case "activity-name": return row.label;
    case "finish-id-name": {
      const finish = row.summary.finishMs === null ? "" : new Date(row.summary.finishMs).toISOString().slice(0, 10);
      return ganttFinishIdName(finish, "", row.label, format);
    }
    case "duration": return bandLabelDuration(row.summary, format);
    case "progress": return row.summary.progressPercent === null ? "" : `${Math.round(row.summary.progressPercent)}%`;
    default: return "";
  }
}

/**
 * Gantt summary row for a field-group band. Geometry, style and label come
 * from the persisted Bar Styles summary style, exactly like a WBS band; only
 * the identity text differs.
 */
function renderGanttFieldGroupRow(
  row: WorkspaceFieldGroupRow,
  presentation: WorkspacePresentation,
  locale: string,
  scale: GanttScale,
  calendarMode: WorkspaceCalendarMode,
  groupEnd: boolean,
  rowHeight: number,
  labelFormat: GanttLabelFormat = {},
  printGroupBreak = false,
): string {
  const fieldLabel = groupFieldLabel(row.fieldId, locale);
  const title = `${fieldLabel}: ${row.label} — ` + (locale.toLowerCase().startsWith("fa")
    ? `خلاصهٔ مشتق‌شده از ${row.summary.activityCount} فعالیت ذخیره‌شده`
    : `summary derived from ${row.summary.activityCount} persisted activities`);
  const layers = groupBandBarLayers(presentation, row.collapsed);
  const primaryKind = layers.some((layer) => layer.kind === "summary")
    ? "summary"
    : layers[0]?.kind ?? null;
  const bar = renderGroupBandBars(
    layers,
    row.summary,
    primaryKind,
    (kind) => fieldGroupSummaryLabelText(presentation.bars[kind].labelField, row, { calendarMode, locale }),
    `data-gantt-field-band="${escapeAttribute(row.bandKey)}"`,
    scale,
    title,
  );
  const color = wbsLevelColor(presentation.wbs, row.depth);
  return `<div class="cp-gantt-row cp-gantt-group-row cp-gantt-field-group-row${groupEnd ? " is-group-end" : ""}"${printGroupBreak ? " data-print-group-break=\"first\"" : ""} data-gantt-field-group="${escapeAttribute(row.bandKey)}" data-group-field="${escapeAttribute(row.fieldId)}" data-gantt-depth="${row.depth}" tabindex="-1" data-wbs-level="${Math.min(6, row.depth + 1)}" style="--cp-wbs-level:${color};--cp-gantt-row-height:${rowHeight}px" aria-label="${escapeAttribute(title)}"><div class="cp-gantt-track">${bar}</div></div>`;
}

function renderGanttActivityRow(
  activity: WorkspaceActivityRow,
  bar: GanttBarGeometry | undefined,
  activityById: ReadonlyMap<string, WorkspaceActivityRow>,
  presentation: WorkspacePresentation,
  rowHeight: number,
  selectedActivityId: string | null,
  t: WorkspaceLabels,
  locale: string,
  scale: GanttScale,
  calendarMode: WorkspaceCalendarMode,
  depth: number,
  groupEnd: boolean,
  selectedIds: ReadonlySet<string> | null = null,
  showRelationships = false,
  labelFormat: GanttLabelFormat = {},
  spotlightIds: ReadonlySet<string> | null = null,
): string {
  const selected = selectedIds ? selectedIds.has(activity.id) : activity.id === selectedActivityId;
  const rowTitle = `${activity.id}${activity.name ? " — " + activity.name : ""}`;
  // CB-69 — the row mark is the readable half of Help's sentence ("the module highlights the
  // activities that fall between the last data date and the new data date", engineering
  // pages.txt:3159-3162): every activity row in the band carries `data-gantt-spotlight="in"`, every
  // row outside it carries "out", and neither attribute exists when the feature is off, so an
  // unspotlighted chart renders byte-identical to before this unit. Both branches below take the
  // mark, including a row with no bar: an activity outside the visible timeline is still "out".
  const spotlightIn = spotlightIds ? spotlightIds.has(activity.id) : false;
  const spotlightMark = spotlightIds ? ` data-gantt-spotlight="${spotlightIn ? "in" : "out"}"` : "";
  const rowClass = `cp-gantt-row${selected ? " is-selected" : ""}${groupEnd ? " is-group-end" : ""}${spotlightIds ? (spotlightIn ? " is-spotlight" : " is-spotlight-out") : ""}`;
  if (!bar) {
    return `<div class="${rowClass} cp-gantt-row-empty" role="button" data-gantt-activity-id="${escapeAttribute(activity.id)}" tabindex="0" aria-pressed="${selected ? "true" : "false"}" aria-label="${escapeAttribute(rowTitle)}" data-wbs-level="${Math.min(6, depth + 1)}"${spotlightMark}><div class="cp-gantt-track"></div></div>`;
  }
  const resolved = activityById.get(bar.activityId) ?? activity;
  const facts = activityBarFacts(resolved, bar);
  const primaryKind = selectPrimaryBarKind(presentation.bars, facts);
  const primaryStyle = primaryKind ? presentation.bars[primaryKind] : null;
  const layers: GanttBarLayer[] = [];
  if (primaryKind && primaryStyle) {
    layers.push({ kind: primaryKind, style: primaryStyle, leftPercent: bar.leftPercent, widthPercent: bar.widthPercent, milestone: bar.milestone });
  }
  const progressStyle = presentation.bars.progress;
  const showProgress = Boolean(primaryStyle) && progressStyle.visible && bar.progressPercent > 0 && barKindMatchesFilter(progressStyle.filter, facts);
  // A progress style assigned to the primary row is drawn as the completion
  // fill inside that bar; on another row it stays an independent bar layer.
  const progressSameRow = Boolean(primaryStyle) && progressStyle.row === primaryStyle?.row;
  if (showProgress && !progressSameRow) {
    layers.push({ kind: "progress", style: progressStyle, leftPercent: bar.leftPercent, widthPercent: Math.max(0.6, bar.widthPercent * (bar.progressPercent / 100)), milestone: false });
  }
  if (presentation.bars.actual.visible && hasActualDates(resolved)) {
    const span = ganttDateSpan(resolved, scale, ["activity.actual_", "actual_"]);
    if (span) layers.push({ kind: "actual", style: presentation.bars.actual, ...span, milestone: false });
  }
  if (presentation.bars.baseline.visible && hasBaselineDates(resolved)) {
    const span = ganttDateSpan(resolved, scale, ["activity.baseline_", "baseline_"]);
    if (span) layers.push({ kind: "baseline", style: presentation.bars.baseline, ...span, milestone: false });
  }
  layers.sort((a, b) => a.style.row - b.style.row);

  // Fit every stacked layer inside the activity row without overlap. When the
  // requested heights exceed the row, they scale down together so the bars
  // stay exactly one-per-row and aligned with the table.
  const gap = 1;
  const desired = layers.map((layer) => Math.min(24, Math.max(3, layer.style.height)));
  const available = Math.max(8, rowHeight - 2);
  const desiredTotal = desired.reduce((total, value) => total + value, 0) + Math.max(0, layers.length - 1) * gap;
  const heights = desiredTotal > available && desiredTotal > 0
    ? desired.map((value) => Math.max(2, Math.floor(value * (available / desiredTotal))))
    : desired;
  const total = heights.reduce((sum, value) => sum + value, 0) + Math.max(0, layers.length - 1) * gap;
  let top = Math.max(1, Math.round((rowHeight - total) / 2));

  let overlay = "";
  if (showProgress && progressSameRow && primaryKind) {
    const primaryIndex = layers.findIndex((layer) => layer.kind === primaryKind);
    const primaryHeight = primaryIndex >= 0 ? heights[primaryIndex] : 0;
    const overlayHeight = Math.max(2, Math.min(progressStyle.height, primaryHeight));
    overlay = `<span class="cp-gantt-progress" style="width:${ganttRound(Math.min(100, bar.progressPercent))}%;height:${overlayHeight}px;background:${progressStyle.bodyColor};top:${Math.round((primaryHeight - overlayHeight) / 2)}px"></span>`;
  }

  // Week boundaries are the shared axis ticks clipped to this bar, so necking
  // stays aligned with the timescale through every zoom and calendar change.
  const barEnd = bar.leftPercent + bar.widthPercent;
  const weekDividers = !bar.milestone && bar.widthPercent > 2
    ? createGanttAxisTicks(scale, "week")
      .filter((tick) => tick.leftPercent > bar.leftPercent + 0.2 && tick.leftPercent < barEnd - 0.2)
      .map((tick) => ((tick.leftPercent - bar.leftPercent) / bar.widthPercent) * 100)
    : [];

  const layerMarkup = layers.map((layer, index) => {
    const height = heights[index];
    const markup = renderGanttBar(layer, top, height, layer.kind === primaryKind ? overlay : "", resolved, bar, t, locale, labelFormat, layer.kind === primaryKind && layer.style.necking ? weekDividers : [], layer.kind === primaryKind, showRelationships);
    top += height + gap;
    return markup;
  }).join("");

  // Total float is painted only from an authoritative numeric field. Its unit
  // follows the persisted scheduling setting, so the bar stays a duration
  // indicator and never invents a finish date.
  const floatDays = Number(resolved.cells?.total_float);
  const floatEndMs = Number.isFinite(floatDays) && floatDays > 0 && !bar.milestone && primaryStyle
    ? Date.parse(resolved.gantt?.finish ?? "") + floatDays * 86_400_000
    : Number.NaN;
  const floatMarkup = Number.isFinite(floatEndMs)
    ? (() => {
      const span = ganttPercent(Date.parse(resolved.gantt!.finish), floatEndMs, scale);
      const left = Math.min(100, bar.leftPercent + bar.widthPercent);
      const width = Math.max(0.4, span.leftPercent + span.widthPercent - left);
      return `<span class="cp-gantt-float" data-gantt-float="${escapeAttribute(bar.activityId)}" data-gantt-float-value="${escapeAttribute(String(resolved.cells?.total_float))}" title="${escapeAttribute(uiText(locale, `Total float ${resolved.cells?.total_float}`, `شناوری کل ${resolved.cells?.total_float}`))}" style="left:${ganttRound(left)}%;width:${ganttRound(width)}%"></span>`;
    })()
    : "";
  return `<div class="${rowClass}" role="button" data-gantt-activity-id="${escapeAttribute(bar.activityId)}" tabindex="0" aria-pressed="${selected ? "true" : "false"}" aria-label="${escapeAttribute(rowTitle)}" data-wbs-level="${Math.min(6, depth + 1)}"${spotlightMark}><div class="cp-gantt-track">${layerMarkup}${floatMarkup}</div></div>`;
}





const WBS_DETAIL_TABS = [
  ["general", "General", "عمومی"],
  ["notebook", "Notebook", "دفترچه"],
  ["budget-log", "Budget Log", "دفتر ثبت بودجه"],
  ["spending-plan", "Spending Plan", "برنامه هزینه"],
  ["budget-summary", "Budget Summary", "خلاصه بودجه"],
  ["milestones", "WBS Milestones", "نقاط عطف ساختار شکست"],
  ["documents", "WPs & Docs", "محصولات کاری و اسناد"],
  ["earned-value", "Earned Value", "ارزش کسب‌شده"],
  ["planning-resources", "Planning Resources", "منابع برنامه‌ریزی"],
  ["udfs", "UDFs", "فیلدهای کاربر"],
] as const;

function wbsMilestoneRowMarkup(
  locale: WorkspaceState["locale"],
  item: { id: string; name: string; weight: string; completed: boolean },
  token: number,
  ordinal: number,
): string {
  // One name per row, and a role attribute for the readers. A browser that puts a form back after a
  // reload matches fields by `name` only, so rows that share `milestone_id` come back holding one
  // remembered value in every slot (measured three times on the served build for CB-28). Nothing in
  // this editor reads FormData, so the readers select by role inside the row and never by name.
  return `<tr data-wbs-milestone-row data-milestone-token="${token}">
    <td data-milestone-ordinal>${ordinal}</td>
    <td><input data-milestone-field="id" name="milestone_id_${token}" maxlength="80" value="${escapeAttribute(item.id)}" required autocomplete="off"></td>
    <td><input data-milestone-field="name" name="milestone_name_${token}" maxlength="180" value="${escapeAttribute(item.name)}" required autocomplete="off"></td>
    <td><input data-milestone-field="weight" name="milestone_weight_${token}" type="number" min="0.01" step="0.01" value="${escapeAttribute(item.weight)}" required></td>
    <td><input data-milestone-field="completed" name="milestone_completed_${token}" type="checkbox"${item.completed ? " checked" : ""}></td>
    <td><button type="button" data-wbs-milestone-remove aria-label="${escapeAttribute(uiText(locale, "Remove milestone", "حذف نقطه عطف"))}">${workspaceIcon("close")}</button></td>
  </tr>`;
}

/** Tokens are handed out once per form and never reused, so a removed row cannot free a name for a later row to inherit. */
function nextWbsMilestoneToken(body: HTMLElement): number {
  return [...body.querySelectorAll<HTMLElement>("[data-milestone-token]")].reduce(
    (highest, row) => Math.max(highest, Number(row.dataset.milestoneToken ?? 0) + 1),
    0,
  );
}

/** The ordinal column is the row's position, so Add and Remove renumber it rather than leaving stale counts. */
function renumberWbsMilestoneRows(body: HTMLElement): void {
  [...body.querySelectorAll<HTMLElement>("[data-wbs-milestone-row]")].forEach((row, index) => {
    const cell = row.querySelector<HTMLElement>("[data-milestone-ordinal]");
    if (cell) cell.textContent = String(index + 1);
  });
}

/** Mirrors the server's weighted roll-up from the editor's current values. */
function updateWbsMilestoneRollup(form: HTMLElement): void {
  const host = form.closest<HTMLElement>(".cp-wbs-milestones");
  if (!host) return;
  const rows = [...form.querySelectorAll<HTMLElement>("[data-wbs-milestone-row]")];
  const milestones: WorkspaceWbsMilestone[] = rows.map((row, index) => ({
    id: row.querySelector<HTMLInputElement>('[data-milestone-field="id"]')?.value.trim() ?? "",
    name: row.querySelector<HTMLInputElement>('[data-milestone-field="name"]')?.value.trim() ?? "",
    weight: Number(row.querySelector<HTMLInputElement>('[data-milestone-field="weight"]')?.value ?? "0"),
    completed: row.querySelector<HTMLInputElement>('[data-milestone-field="completed"]')?.checked ?? false,
    sequenceNumber: index,
  }));
  const total = milestones.reduce((sum, item) => sum + (Number.isFinite(item.weight) ? item.weight : 0), 0);
  const weighted = weightedPercentComplete(
    milestones.map((item) => ({ ...item, weight: Number.isFinite(item.weight) ? item.weight : 0 })),
  );
  const totalEl = host.querySelector<HTMLElement>("[data-wbs-milestone-total]");
  if (totalEl) totalEl.textContent = String(Math.round(total * 100) / 100);
  const rollupEl = host.querySelector<HTMLElement>("[data-wbs-milestone-rollup]");
  if (rollupEl) rollupEl.textContent = `${weighted.toFixed(2)}%`;
  rows.forEach((row, index) => {
    const indexCell = row.querySelector<HTMLElement>("td");
    if (indexCell) indexCell.textContent = String(index + 1);
  });
}

function renderWbsDetails(state: WorkspaceState, activeTab: string): string {
  const node = state.wbsNodes.find((item) => item.id === state.selectedWbsId);
  const panel = (tab: string): string => {
    if (!node) return `<p class="cp-activity-detail-empty">${escapeHtml(uiText(state.locale, "Select a WBS element to display its details.", "برای نمایش جزئیات، یک عنصر ساختار شکست انتخاب کنید."))}</p>`;
    if (tab === "general") {
      const parentNode = node.parentWbsId ? state.wbsNodes.find((item) => item.id === node.parentWbsId) : null;
      const parent = node.parentKind === "project"
        ? uiText(state.locale, "Project root", "ریشه پروژه")
        : parentNode ? `${parentNode.localCode} — ${parentNode.name}` : node.parentWbsId ?? "—";
      const percent = node.percentComplete ?? null;
      const fields = [
        [uiText(state.locale, "WBS ID", "شناسه WBS"), node.id],
        [uiText(state.locale, "WBS Code", "کد WBS"), node.localCode],
        [uiText(state.locale, "WBS Name", "نام WBS"), node.name],
        [uiText(state.locale, "Status", "وضعیت"), wbsStatusLabel(state.locale, node.status)],
        [uiText(state.locale, "Percent complete technique", "روش درصد تکمیل"), wbsTechniqueLabel(state.locale, node.percentCompleteTechnique)],
        [uiText(state.locale, "Weighted percent complete", "درصد تکمیل وزنی"), percent === null ? "—" : `${percent.toFixed(2)}%`],
        [uiText(state.locale, "Parent kind", "نوع والد"), node.parentKind === "project" ? uiText(state.locale, "Project", "پروژه") : uiText(state.locale, "WBS element", "عنصر WBS")],
        [uiText(state.locale, "Parent", "والد"), parent],
        [uiText(state.locale, "Sequence", "ترتیب"), String(node.sequenceNumber)],
        [uiText(state.locale, "Record revision", "ویرایش رکورد"), String(node.recordRevision)],
      ];
      const fieldsHtml = `<div class="cp-activity-detail-fields">${fields.map(([label, value]) => `<div class="cp-activity-detail-field"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("")}</div>`;
      const statusSelect = (["planned", "active", "inactive", "what_if"] as const)
        .map((status) => `<option value="${status}" ${(node.status ?? "planned") === status ? "selected" : ""}>${escapeHtml(wbsStatusLabel(state.locale, status))}</option>`)
        .join("");
      const techniqueSelect = (["activities", "milestones"] as const)
        .map((technique) => `<option value="${technique}" ${(node.percentCompleteTechnique ?? "activities") === technique ? "selected" : ""}>${escapeHtml(wbsTechniqueLabel(state.locale, technique))}</option>`)
        .join("");
      return `${fieldsHtml}
        <form class="cp-wbs-status-form" data-wbs-status-form="${escapeAttribute(node.id)}" data-wbs-revision="${node.recordRevision}">
          <label>${escapeHtml(uiText(state.locale, "Status", "وضعیت"))}<select name="status">${statusSelect}</select></label>
          <label>${escapeHtml(uiText(state.locale, "Percent complete technique", "روش درصد تکمیل"))}<select name="percent_complete_technique">${techniqueSelect}</select></label>
          <button type="submit">${escapeHtml(uiText(state.locale, "Save WBS settings", "ذخیره تنظیمات WBS"))}</button>
        </form>`;
    }
    if (tab === "milestones") {
      if (node.milestones === undefined) {
        return `<p class="cp-activity-detail-empty">${escapeHtml(uiText(state.locale, "No authoritative WBS milestone records are loaded for this element.", "اطلاعات مرجع نقاط عطف WBS برای این عنصر بارگذاری نشده است."))}</p>`;
      }
      const milestones = node.milestones;
      const weighted = weightedPercentComplete(milestones);
      const totalWeight = milestones.reduce((sum, item) => sum + item.weight, 0);
      const rows = milestones
        .map((item, index) => wbsMilestoneRowMarkup(state.locale, { ...item, weight: String(item.weight) }, index, index + 1))
        .join("");
      return `<div class="cp-wbs-milestones">
        <div class="cp-activity-detail-fields">
          <div class="cp-activity-detail-field"><span>${escapeHtml(uiText(state.locale, "Technique", "روش"))}</span><strong>${escapeHtml(wbsTechniqueLabel(state.locale, node.percentCompleteTechnique))}</strong></div>
          <div class="cp-activity-detail-field"><span>${escapeHtml(uiText(state.locale, "Total weight", "وزن کل"))}</span><strong data-wbs-milestone-total>${escapeHtml(String(Math.round(totalWeight * 100) / 100))}</strong></div>
          <div class="cp-activity-detail-field"><span>${escapeHtml(uiText(state.locale, "Weighted percent complete", "درصد تکمیل وزنی"))}</span><strong data-wbs-milestone-rollup>${escapeHtml(`${weighted.toFixed(2)}%`)}</strong></div>
        </div>
        <form class="cp-wbs-milestones-form" data-wbs-milestones-form="${escapeAttribute(node.id)}" data-wbs-revision="${node.recordRevision}">
          <table class="cp-wbs-milestone-table">
            <thead><tr>
              <th scope="col">#</th>
              <th scope="col">${escapeHtml(uiText(state.locale, "Milestone ID", "شناسه نقطه عطف"))}</th>
              <th scope="col">${escapeHtml(uiText(state.locale, "Name", "نام"))}</th>
              <th scope="col">${escapeHtml(uiText(state.locale, "Weight", "وزن"))}</th>
              <th scope="col">${escapeHtml(uiText(state.locale, "Completed", "تکمیل‌شده"))}</th>
              <th scope="col"></th>
            </tr></thead>
            <tbody data-wbs-milestone-rows>${rows}</tbody>
          </table>
          <div class="cp-wbs-milestones-actions">
            <button type="button" data-wbs-milestone-add>${escapeHtml(uiText(state.locale, "Add milestone", "افزودن نقطه عطف"))}</button>
            <button type="submit">${escapeHtml(uiText(state.locale, "Save milestones", "ذخیره نقاط عطف"))}</button>
          </div>
          <p class="cp-activity-detail-note">${escapeHtml(uiText(state.locale, "The weighted percent complete is completed milestone weight divided by total weight. Saving replaces the element's milestone list and advances its record revision.", "درصد تکمیل وزنی برابر وزن نقاط عطف تکمیل‌شده تقسیم بر وزن کل است. ذخیره، فهرست نقاط عطف عنصر را جایگزین کرده و ویرایش رکورد آن را افزایش می‌دهد."))}</p>
        </form>
      </div>`;
    }
    const tabInfo = WBS_DETAIL_TABS.find(([key]) => key === tab);
    return `<p class="cp-activity-detail-empty">${escapeHtml(uiText(state.locale, `No authoritative ${tabInfo?.[1] ?? "WBS"} records are loaded for this element.`, `اطلاعات مرجع بخش «${tabInfo?.[2] ?? "جزئیات WBS"}» برای این عنصر بارگذاری نشده است.`))}</p>`;
  };
  return `<section class="cp-wbs-details">
    <header class="cp-wbs-details-heading"><strong>${escapeHtml(uiText(state.locale, "WBS Details", "جزئیات ساختار شکست"))}</strong><span>${escapeHtml(node?.localCode ?? "—")}</span></header>
    <nav class="cp-activity-detail-tabs" role="tablist" aria-label="${escapeAttribute(uiText(state.locale, "WBS detail tabs", "زبانه‌های جزئیات WBS"))}">
      ${WBS_DETAIL_TABS.map(([key, en, fa]) => `<button type="button" role="tab" data-wbs-detail-tab="${key}" aria-selected="${activeTab === key}" class="${activeTab === key ? "is-active" : ""}" aria-controls="cp-wbs-detail-panel-${key}">${escapeHtml(uiText(state.locale, en, fa))}</button>`).join("")}
    </nav>
    ${WBS_DETAIL_TABS.map(([key]) => `<div id="cp-wbs-detail-panel-${key}" role="tabpanel" data-wbs-detail-panel="${key}"${activeTab === key ? "" : " hidden"}>${panel(key)}</div>`).join("")}
  </section>`;
}

const PROJECT_DETAIL_TABS = [
  ["general", "General", "عمومی"],
  ["dates", "Dates", "تاریخ‌ها"],
  ["notebook", "Notebook", "دفترچه"],
  ["budget-log", "Budget Log", "دفتر ثبت بودجه"],
  ["spending-plan", "Spending Plan", "برنامه هزینه"],
  ["budget-summary", "Budget Summary", "خلاصه بودجه"],
  ["funding", "Funding", "تأمین مالی"],
  ["codes", "Codes", "کدها"],
  ["defaults", "Defaults", "پیش‌فرض‌ها"],
  ["resources", "Resources", "منابع"],
  ["settings", "Settings", "تنظیمات"],
  ["calculations", "Calculations", "محاسبات"],
  ["planning-resources", "Planning Resources", "منابع برنامه‌ریزی"],
  ["contract-management", "Contract Management", "مدیریت قرارداد"],
  ["udfs", "UDFs", "فیلدهای کاربر"],
] as const;

function renderWindowDetailsPanel(state: WorkspaceState, t: WorkspaceLabels, container: HTMLElement, options: WorkspaceRendererOptions = {}): string {
  if (state.activeMenu === "schedule") {
    return renderActivityDetailsPanel(state, t, activityDetailsTabByContainer.get(container) ?? "general", getActivityDetailsVisibleTabs(container), options);
  }
  if (state.activeMenu === "project") {
    const activeTab = projectDetailsTabByContainer.get(container) ?? "general";
    const summary = options.projectSummary ?? null;
    const field = (label: string, content: string): string =>
      `<div class="cp-activity-detail-field"><span>${escapeHtml(label)}</span><strong>${escapeHtml(content)}</strong></div>`;
    const dateSystemLabel = (row: ProjectSummary): string => row.date_system === "jalali"
      ? uiText(state.locale, "Jalali", "شمسی")
      : row.date_system === "gregorian" ? uiText(state.locale, "Gregorian", "میلادی") : "—";
    const notRead = (): string => `<p class="cp-activity-detail-empty">${escapeHtml(uiText(state.locale, "The authoritative project record has not been read yet. Refresh the workspace to read it; no placeholder values are shown.", "رکورد مرجع پروژه هنوز خوانده نشده است. برای خواندن آن محیط کار را به‌روزرسانی کنید؛ هیچ مقدار جایگزینی نمایش داده نمی‌شود."))}</p>`;
    const projectContent = (tab: string): string => {
      if (tab === "general") {
        if (!summary) return notRead();
        return `<div class="cp-activity-detail-fields">
          ${field(uiText(state.locale, "Project Name", "نام پروژه"), summary.name || summary.project_id)}
          ${field(uiText(state.locale, "Project ID", "شناسه پروژه"), summary.project_id)}
          ${field(uiText(state.locale, "Business Domain", "حوزهٔ کاری"), businessDomainLabel(state.locale, summary.business_domain))}
          ${field(uiText(state.locale, "Status", "وضعیت"), projectStatusLabel(state.locale, summary.status))}
          ${field(uiText(state.locale, "Description", "توضیحات"), summary.description?.trim() || "—")}
          ${field(uiText(state.locale, "Start Date", "تاریخ شروع"), summary.start_date || "—")}
          ${field(uiText(state.locale, "Date System", "تقویم"), dateSystemLabel(summary))}
          ${field(uiText(state.locale, "Primary Calendar", "تقویم اصلی"), summary.primary_calendar_id || "—")}
          ${field(uiText(state.locale, "Settings revision", "ویرایش تنظیمات"), `R${summary.settings_revision ?? 0}`)}
        </div>`;
      }
      if (tab === "dates") {
        if (!summary) return notRead();
        return `<div class="cp-activity-detail-fields">
          ${field(uiText(state.locale, "Planned Start", "شروع برنامه‌ای"), summary.start_date || "—")}
          ${field(uiText(state.locale, "Date System", "تقویم"), dateSystemLabel(summary))}
        </div>
        <p class="cp-activity-detail-note">${escapeHtml(uiText(state.locale, "Forecast, actual and finish dates are produced by the scheduling core from the activity data; this project record stores only the planned start.", "تاریخ‌های پیش‌بینی، واقعی و پایان توسط هستهٔ زمان‌بندی از داده‌های فعالیت تولید می‌شوند؛ این رکورد پروژه فقط شروع برنامه‌ای را ذخیره می‌کند."))}</p>`;
      }
      if (tab === "defaults") {
        if (!summary) return notRead();
        const activityTypeLabel = (value: string): string => {
          if (value === "Resource Dependent") return uiText(state.locale, "Resource Dependent", "وابسته به منبع");
          if (value === "Level of Effort") return uiText(state.locale, "Level of Effort", "تلاش مستمر");
          if (value === "Start Milestone") return uiText(state.locale, "Start Milestone", "نقطه عطف آغاز");
          if (value === "Finish Milestone") return uiText(state.locale, "Finish Milestone", "نقطه عطف پایان");
          if (value === "WBS Summary") return uiText(state.locale, "WBS Summary", "خلاصهٔ WBS");
          return uiText(state.locale, "Task Dependent", "وابسته به وظیفه");
        };
        const percentTypeLabel = (value: string): string => {
          if (value === "UNITS") return uiText(state.locale, "Units", "واحدها");
          if (value === "PHYSICAL") return uiText(state.locale, "Physical", "فیزیکی");
          if (value === "SCOPE") return uiText(state.locale, "Scope", "دامنه");
          return uiText(state.locale, "Duration", "مدت");
        };
        const durationTypeLabel = (value: string): string => {
          if (value === "Fixed Units/Time") return uiText(state.locale, "Fixed Units/Time", "واحد/زمان ثابت");
          if (value === "Fixed Duration & Units/Time") return uiText(state.locale, "Fixed Duration & Units/Time", "مدت و واحد/زمان ثابت");
          if (value === "Fixed Units") return uiText(state.locale, "Fixed Units", "واحد ثابت");
          return uiText(state.locale, "Fixed Duration & Units", "مدت و واحد ثابت");
        };
        return `<div class="cp-activity-detail-fields">
          ${field(uiText(state.locale, "Default activity type", "نوع پیش‌فرض فعالیت"), activityTypeLabel(summary.default_activity_type ?? "Task Dependent"))}
          ${field(uiText(state.locale, "Percent complete type", "نوع درصد تکمیل"), percentTypeLabel((summary.default_percent_complete_type ?? "DURATION").toUpperCase()))}
          ${field(uiText(state.locale, "Duration type", "نوع مدت"), durationTypeLabel(summary.default_duration_type ?? "Fixed Duration & Units"))}
          ${field(uiText(state.locale, "Default cost account", "حساب هزینهٔ پیش‌فرض"), summary.default_cost_account_id || "—")}
          ${field(uiText(state.locale, "Activity ID prefix", "پیشوند شناسهٔ فعالیت"), summary.activity_id_prefix || "—")}
          ${field(uiText(state.locale, "Activity ID suffix", "پسوند شناسهٔ فعالیت"), summary.activity_id_suffix || "—")}
          ${field(uiText(state.locale, "ID increment", "گام افزایش شناسه"), String(summary.activity_id_increment ?? 10))}
          ${field(uiText(state.locale, "Increment from selected activity", "افزایش بر پایهٔ فعالیت انتخاب‌شده"), summary.increment_activity_id ? uiText(state.locale, "Yes", "بله") : uiText(state.locale, "No", "خیر"))}
        </div>
        <p class="cp-activity-detail-note">${escapeHtml(uiText(state.locale, "Applied when a new activity is created. Changing a default never rewrites existing activities.", "هنگام ساخت فعالیت جدید اعمال می‌شود. تغییر پیش‌فرض، فعالیت‌های موجود را بازنویسی نمی‌کند."))}</p>`;
      }
      if (tab === "settings") {
        if (!summary) return notRead();
        return `<div class="cp-activity-detail-fields">
          ${field(uiText(state.locale, "Date System", "تقویم"), dateSystemLabel(summary))}
          ${field(uiText(state.locale, "Primary Calendar", "تقویم اصلی"), summary.primary_calendar_id || "—")}
          ${field(uiText(state.locale, "Business Domain", "حوزهٔ کاری"), businessDomainLabel(state.locale, summary.business_domain))}
          ${field(uiText(state.locale, "Settings revision", "ویرایش تنظیمات"), `R${summary.settings_revision ?? 0}`)}
        </div>
        <p class="cp-activity-detail-note">${escapeHtml(uiText(state.locale, "Fiscal year start and default price per unit are not stored on the project record this server exposes. Activity ID numbering is edited on the Defaults tab.", "شروع سال مالی و قیمت پیش‌فرض واحد در رکورد پروژه‌ای که این سرور ارائه می‌دهد ذخیره نمی‌شوند. شماره‌گذاری شناسهٔ فعالیت در زبانهٔ پیش‌فرض‌ها ویرایش می‌شود."))}</p>`;
      }
      const tabInfo = PROJECT_DETAIL_TABS.find(([key]) => key === tab);
      return `<p class="cp-activity-detail-empty">${escapeHtml(uiText(state.locale, `No authoritative ${tabInfo?.[1] ?? "project"} detail fields are loaded for this project.`, `اطلاعات مرجع بخش «${tabInfo?.[2] ?? "جزئیات پروژه"}» برای این پروژه بارگذاری نشده است.`))}</p>`;
    };
    return `<div class="cp-activity-details cp-project-details">
      <header class="cp-activity-details-heading"><div><h2 id="cp-details-heading">${escapeHtml(uiText(state.locale, "Project Details", "جزئیات پروژه"))}</h2><span>${escapeHtml(summary ? `${summary.name} — ${summary.project_id}` : state.context.project_id)}</span></div><div class="cp-activity-details-heading-actions"><small>${escapeHtml(uiText(state.locale, "Selected project", "پروژه انتخاب‌شده"))}</small><button type="button" data-project-settings>${escapeHtml(uiText(state.locale, "Edit Project", "ویرایش پروژه"))}</button></div></header>
      <nav class="cp-activity-detail-tabs" role="tablist" aria-label="${escapeAttribute(uiText(state.locale, "Project detail tabs", "زبانه‌های جزئیات پروژه"))}">
        ${PROJECT_DETAIL_TABS.map(([key, en, fa]) => `<button type="button" role="tab" data-project-detail-tab="${key}" aria-selected="${activeTab === key}" class="${activeTab === key ? "is-active" : ""}" aria-controls="cp-project-detail-panel-${key}">${escapeHtml(uiText(state.locale, en, fa))}</button>`).join("")}
      </nav>
      ${PROJECT_DETAIL_TABS.map(([key]) => `<section id="cp-project-detail-panel-${key}" class="cp-activity-detail-panel" role="tabpanel" data-project-detail-panel="${key}"${activeTab === key ? "" : " hidden"}>${projectContent(key)}</section>`).join("")}
    </div>`;
  }
  const title = getWorkspaceNavigationLabel(getWorkspaceNavigation(state.activeMenu), state.locale);
  return `<div class="cp-activity-details"><header class="cp-activity-details-heading"><div><h2 id="cp-details-heading">${escapeHtml(uiText(state.locale, "Details", "جزئیات"))}</h2><span>${escapeHtml(title)}</span></div></header><p class="cp-activity-detail-empty">${escapeHtml(uiText(state.locale, "Select a record in this window to display its details. This window's detail tabs are not implemented yet.", "برای نمایش جزئیات، یک رکورد در این پنجره انتخاب کنید. زبانه‌های اختصاصی این پنجره هنوز پیاده‌سازی نشده‌اند."))}</p></div>`;
}

const ACTIVITY_DETAIL_TABS = [
  ["general", "General", "عمومی"],
  ["status", "Status", "وضعیت"],
  ["resources", "Resources", "منابع"],
  ["predecessors", "Predecessors", "پیش‌نیازها"],
  ["successors", "Successors", "پس‌نیازها"],
  ["relationships", "Relationships", "روابط"],
  ["codes", "Codes", "کدها"],
  ["notebook", "Notebook", "دفترچه"],
  ["steps", "Steps", "گام‌ها"],
  ["wps-docs", "WPs & Docs", "محصولات کاری و اسناد"],
  ["expenses", "Expenses", "هزینه‌ها"],
  ["issues", "Issues", "مسائل"],
  ["risks", "Risks", "ریسک‌ها"],
  ["summary", "Summary", "خلاصه"],
  ["udfs", "UDFs", "فیلدهای کاربر"],
  ["update-history", "Update History", "تاریخچه تغییرات"],
  ["calendar", "Calendar (CUBI)", "تقویم (CUBI)"],
] as const;

function renderActivityDetailsPanel(
  state: WorkspaceState,
  t: WorkspaceLabels,
  activeTab: string,
  visibleTabs: ReadonlySet<string>,
  options: WorkspaceRendererOptions = {},
): string {
  const activity = state.activities.find((item) => item.id === state.selectedActivityId);
  // Edit > User Preferences applies to the Details panel exactly as it does to
  // the grid: same Durations/Dates/Currency formats, same calendar factors.
  const formatContext = cellFormatContext(state, options.presentation ?? DEFAULT_PRESENTATION);
  const detailText = (key: string, raw: WorkspaceCellValue): string =>
    formatCellText(detailCellField(state, key), raw, state.calendarMode, formatContext, durationCellUnit(key, activity?.cells));
  /**
   * The read model keys a cell by its canonical registry id, so a short field
   * name is also looked up under the "activity." subject area. Nothing is
   * inferred here: when neither spelling is stored the field reports no value.
   */
  const detailEntry = (key: string): [string, WorkspaceCellValue | undefined] => {
    const cells = activity?.cells ?? {};
    for (const candidate of [key, `activity.${key}`]) {
      const value = cells[candidate];
      if (value !== undefined && value !== null && value !== "") return [candidate, value];
    }
    return [key, undefined];
  };
  /** Field caption from the same canonical metadata: layout label, then registry display name. */
  const detailLabel = (key: string): string => {
    const column = state.columns.find((item) => item.id === key || item.id === `activity.${key}`);
    if (column) return localizeWorkspaceLabel(state.locale, activeIndustryLabel(column.label));
    const field = state.p6FieldRegistry?.fields.find((item) => item.field_id === key || item.field_id === `activity.${key}`);
    if (field) return localizeWorkspaceLabel(state.locale, field.display_name);
    return key.replaceAll("_", " ");
  };
  const value = (key: string): string => {
    if (!activity) return "—";
    const [resolved, raw] = detailEntry(key);
    if (raw !== undefined && raw !== null && raw !== "") return detailText(resolved, raw);
    if (key === "activity_id" || key === "id") return activity.id;
    if (key === "activity_name" || key === "name") return activity.name;
    if (key === "wbs_id" || key === "wbs") return activity.wbsId;
    return "—";
  };
  const field = (label: string, content: string): string =>
    `<div class="cp-activity-detail-field"><span>${escapeHtml(label)}</span><strong>${escapeHtml(content)}</strong></div>`;
  const empty = (message: string): string => `<p class="cp-activity-detail-empty">${escapeHtml(message)}</p>`;
  const relationshipRows = (kind: "predecessors" | "successors" | "relationships"): string => {
    if (!activity) return empty(uiText(state.locale, "Select an activity to view its relationships.", "برای مشاهده روابط، یک فعالیت انتخاب کنید."));
    const rows = state.relationships.filter((item) => kind === "predecessors"
      ? item.successorId === activity.id
      : kind === "successors" ? item.predecessorId === activity.id
        : item.predecessorId === activity.id || item.successorId === activity.id);
    if (!rows.length) return empty(uiText(state.locale, "No relationship records are available for this activity.", "برای این فعالیت رابطه‌ای ثبت نشده است."));
    return `<div class="cp-activity-detail-table-wrap"><table class="cp-activity-detail-table"><thead><tr><th>${escapeHtml(uiText(state.locale, "Predecessor", "پیش‌نیاز"))}</th><th>${escapeHtml(uiText(state.locale, "Successor", "پس‌نیاز"))}</th><th>${escapeHtml(uiText(state.locale, "Type", "نوع"))}</th><th>${escapeHtml(uiText(state.locale, "Lag", "وقفه"))}</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${escapeHtml(row.predecessorId)}</td><td>${escapeHtml(row.successorId)}</td><td>${row.type}</td><td>${escapeHtml(formatRelationshipLag(row.lagValue, row.lagUnit, t))}</td></tr>`).join("")}</tbody></table></div>`;
  };
  const contentFor = (tab: string): string => {
    if (!activity) return empty(uiText(state.locale, "Select an activity in the table or Gantt chart to display its details.", "برای نمایش جزئیات، یک فعالیت را در جدول یا نمودار گانت انتخاب کنید."));
    if (tab === "general") {
      const coreFields = [
        field(uiText(state.locale, "Activity ID", "شناسه فعالیت"), activity.id),
        field(uiText(state.locale, "Activity Name", "نام فعالیت"), activity.name),
        field(uiText(state.locale, "WBS", "ساختار شکست"), activity.wbsId),
      ];
      const mapped = state.columns.map((column) => {
        const raw = activity.cells?.[column.id];
        return raw === undefined || raw === null || raw === ""
          ? ""
          : field(localizeWorkspaceLabel(state.locale, activeIndustryLabel(column.label)), detailText(column.id, raw));
      }).filter(Boolean);
      return `<div class="cp-activity-detail-fields">${coreFields.join("")}${mapped.join("")}</div>`;
    }
    if (tab === "status") {
      const keys = ["status", "percent_complete", "duration", "remaining_duration", "actual_duration", "actual_start", "actual_finish", "early_start", "early_finish", "late_start", "late_finish", "total_float", "free_float"];
      return `<div class="cp-activity-detail-fields">${keys.map((key) => field(detailLabel(key), value(key))).join("")}</div>`;
    }
    if (tab === "predecessors" || tab === "successors" || tab === "relationships") return relationshipRows(tab);
    if (tab === "summary") {
      const facts = activity.gantt;
      // The Summary tab prints the schedule window through the Dates Format, the
      // same preference the Start/Finish columns use, so a project never shows one
      // date twice in two different shapes.
      const dateText = (iso: string | null | undefined): string =>
        iso ? formatDisplayDate(iso, state.calendarMode, formatContext.formats) : "—";
      return facts ? `<div class="cp-activity-detail-fields">${field(uiText(state.locale, "Start", "شروع"), dateText(facts.start))}${field(uiText(state.locale, "Finish", "پایان"), dateText(facts.finish))}${field(uiText(state.locale, "Critical", "بحرانی"), facts.critical ? uiText(state.locale, "Yes", "بله") : uiText(state.locale, "No", "خیر"))}</div>` : empty(uiText(state.locale, "No authoritative schedule summary is available for this activity.", "خلاصه زمان‌بندی مرجع برای این فعالیت موجود نیست."));
    }
    const tabLabel = ACTIVITY_DETAIL_TABS.find(([key]) => key === tab);
    return empty(uiText(state.locale, `No ${tabLabel?.[1] ?? "detail"} records are loaded for this activity.`, `برای این فعالیت هنوز سابقه‌ای در بخش «${tabLabel?.[2] ?? "جزئیات"}» بارگذاری نشده است.`));
  };
  return `<div class="cp-activity-details">
    <header class="cp-activity-details-heading"><div><h2 id="cp-details-heading">${escapeHtml(t.details)}</h2><span>${escapeHtml(activity ? `${activity.id} — ${activity.name}` : state.selectedActivityId ?? "—")}</span></div><div class="cp-activity-details-heading-actions"><small>${escapeHtml(uiText(state.locale, "Activity Details", "جزئیات فعالیت"))}</small><button type="button" data-activity-details-options-open>${escapeHtml(uiText(state.locale, "Customize Tabs", "تنظیم زبانه‌ها"))}</button></div></header>
    <nav class="cp-activity-detail-tabs" role="tablist" aria-label="${escapeAttribute(uiText(state.locale, "Activity detail tabs", "زبانه‌های جزئیات فعالیت"))}">
      ${ACTIVITY_DETAIL_TABS.filter(([key]) => visibleTabs.has(key)).map(([key, en, fa]) => `<button type="button" role="tab" data-activity-detail-tab="${key}" aria-selected="${activeTab === key}" class="${activeTab === key ? "is-active" : ""}" aria-controls="cp-activity-detail-panel-${key}">${escapeHtml(uiText(state.locale, en, fa))}</button>`).join("")}
    </nav>
    ${ACTIVITY_DETAIL_TABS.filter(([key]) => visibleTabs.has(key)).map(([key]) => `<section id="cp-activity-detail-panel-${key}" class="cp-activity-detail-panel" role="tabpanel" data-activity-detail-panel="${key}"${activeTab === key ? "" : " hidden"}>${contentFor(key)}</section>`).join("")}
  </div>${renderActivityDetailsOptionsDialog(state, visibleTabs)}`;
}

function renderActivityDetailsOptionsDialog(state: WorkspaceState, visibleTabs: ReadonlySet<string>): string {
  return `<dialog class="cp-activity-details-options" data-activity-details-options-dialog aria-labelledby="cp-activity-details-options-title"><div class="cp-activity-details-options-head"><h3 id="cp-activity-details-options-title">${escapeHtml(uiText(state.locale, "Customize Activity Details", "تنظیم جزئیات فعالیت"))}</h3><button type="button" data-activity-details-options-close aria-label="${escapeAttribute(uiText(state.locale, "Close", "بستن"))}">×</button></div><p>${escapeHtml(uiText(state.locale, "Choose which detail tabs are visible in the bottom layout.", "زبانه‌هایی را که در چیدمان پایین نمایش داده می‌شوند انتخاب کنید."))}</p><div class="cp-activity-details-options-list">${ACTIVITY_DETAIL_TABS.map(([key, en, fa]) => `<label><input type="checkbox" data-activity-detail-visible="${key}"${visibleTabs.has(key) ? " checked" : ""}> ${escapeHtml(uiText(state.locale, en, fa))}</label>`).join("")}</div><footer><button type="button" data-activity-details-options-close>${escapeHtml(uiText(state.locale, "Cancel", "انصراف"))}</button><button type="button" data-activity-details-apply>${escapeHtml(uiText(state.locale, "Apply", "اعمال"))}</button></footer></dialog>`;
}

function getActivityDetailsVisibleTabs(container: HTMLElement): Set<string> {
  const existing = activityDetailsVisibleTabsByContainer.get(container);
  if (existing) return existing;
  const defaults = new Set<string>(ACTIVITY_DETAIL_TABS.map(([key]) => key));
  try {
    const raw = window.localStorage.getItem(ACTIVITY_DETAILS_TABS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as unknown;
      if (Array.isArray(parsed)) {
        const valid = new Set(parsed.filter((value): value is string => typeof value === "string" && defaults.has(value)));
        if (valid.size) { activityDetailsVisibleTabsByContainer.set(container, valid); return valid; }
      }
    }
  } catch { /* use defaults when local storage is unavailable or malformed */ }
  activityDetailsVisibleTabsByContainer.set(container, defaults);
  return defaults;
}

function renderLayoutOptionsDialog(state: WorkspaceState, t: WorkspaceLabels, options: WorkspaceRendererOptions): string {
  const scaleLabels: Record<WorkspaceGanttScale, string> = {
    day: t.scaleDay,
    week: t.scaleWeek,
    month: t.scaleMonth,
    quarter: t.scaleQuarter,
    year: t.scaleYear,
  };
  const topLayout = readWorkspaceTopLayout(state, options.activityUsage);
  const bottomLayout = readWorkspaceBottomLayout(state, options.activityUsage);
  const networkAvailable = isWorkspaceTopLayoutAvailable("activity-network", state);
  const traceAvailable = isWorkspaceTraceLogicAvailable(state);
  const usageAvailable = usageSourceAvailable(options.activityUsage);
  const presentation = options.presentation ?? DEFAULT_PRESENTATION;
  // Baseline bars are only offered when a stored baseline window is projected
  // onto the grid; otherwise the toggle would promise a date the project lacks.
  const baselineAvailable = state.activities.some(hasBaselineDates);
  return `<dialog class="cp-layout-options-dialog" data-layout-options-dialog aria-labelledby="cp-layout-options-title">
    <form method="dialog" class="cp-layout-options-form">
      <header><div><small>${escapeHtml(uiText(state.locale, "Activities window", "پنجره فعالیت‌ها"))}</small><h2 id="cp-layout-options-title">${escapeHtml(uiText(state.locale, "Layout Options", "گزینه‌های چیدمان"))}</h2></div><button type="button" data-layout-options-close aria-label="${escapeAttribute(uiText(state.locale, "Close", "بستن"))}">×</button></header>
      <section class="cp-layout-options-section">
        <h3>${escapeHtml(uiText(state.locale, "Top Layout", "چیدمان بالا"))}</h3>
        <label>${escapeHtml(uiText(state.locale, "Primary view", "نمای اصلی"))}
          <select data-top-layout><option value="table-only"${topLayout === "table-only" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "Activity Table", "جدول فعالیت‌ها"))}</option><option value="table-gantt"${topLayout === "table-gantt" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "Activity Table + Gantt Chart", "جدول فعالیت‌ها + نمودار گانت"))}</option><option value="activity-network"${networkAvailable ? "" : " disabled"}${topLayout === "activity-network" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "Activity Network", "شبکهٔ فعالیت‌ها"))}</option><option value="activity-usage-spreadsheet"${usageAvailable ? "" : " disabled"}${topLayout === "activity-usage-spreadsheet" ? " selected" : ""} title="${escapeAttribute(uiText(state.locale, "Help Ch.7 p.37 of 48: display the Activity Usage Spreadsheet in the top or bottom layout of the Activities window.", "راهنمای فصل ۷، ص ۳۷ از ۴۸: صفحه‌گستردهٔ مصرف فعالیت را در چیدمان بالا یا پایین پنجرهٔ فعالیت‌ها نمایش دهید."))}">${escapeHtml(uiText(state.locale, "Activity Usage Spreadsheet", "صفحه‌گستردهٔ مصرف فعالیت"))}</option><option value="activity-usage-profile" disabled title="${escapeAttribute(uiText(state.locale, "Help Ch.7 p.27 of 48: the Activity Usage Profile is displayed with View, Show on Bottom.", "راهنمای فصل ۷، ص ۲۷ از ۴۸: نیم‌رخ مصرف فعالیت با View، Show on Bottom نمایش داده می‌شود."))}">${escapeHtml(uiText(state.locale, "Activity Usage Profile", "نیم‌رخ مصرف فعالیت"))}</option><option value="resource-usage-spreadsheet" disabled title="${escapeAttribute(uiText(state.locale, "Help Ch.7 p.40 of 48: in the Activities window the Resource Usage Spreadsheet is available only in the bottom layout.", "راهنمای فصل ۷، ص ۴۰ از ۴۸: در پنجرهٔ فعالیت‌ها، صفحه‌گستردهٔ مصرف منبع فقط در چیدمان پایین در دسترس است."))}">${escapeHtml(uiText(state.locale, "Resource Usage Spreadsheet", "صفحه‌گستردهٔ مصرف منبع"))}</option><option value="resource-usage-profile" disabled title="${escapeAttribute(uiText(state.locale, "Help Ch.7 p.29 of 48: in the Activities window the Resource Usage Profile is available only in the bottom layout.", "راهنمای فصل ۷، ص ۲۹ از ۴۸: در پنجرهٔ فعالیت‌ها، نیم‌رخ مصرف منبع فقط در چیدمان پایین در دسترس است."))}">${escapeHtml(uiText(state.locale, "Resource Usage Profile", "نیم‌رخ مصرف منبع"))}</option></select>
        </label>
        ${networkAvailable ? "" : `<p>${escapeHtml(uiText(state.locale, "The Activity Network needs persisted activities and relationships. It stays disabled for this project instead of drawing placeholder nodes.", "شبکهٔ فعالیت‌ها به فعالیت‌ها و روابط ذخیره‌شده نیاز دارد. برای این پروژه غیرفعال می‌ماند تا گره‌های ساختگی ترسیم نشوند."))}</p>`}
        <p>${escapeHtml(uiText(state.locale, "Version 26 puts only the Activity Usage Spreadsheet in the top layout (Ch.7 printed p.37 of 48); the Activity Usage Profile and both Resource Usage views are reached with View, Show on Bottom in the Activities window (pp.27, 29 and 40 of 48), so they stay disabled here.", "نسخهٔ ۲۶ فقط صفحه‌گستردهٔ مصرف فعالیت را در چیدمان بالا قرار می‌دهد (فصل ۷، ص ۳۷ از ۴۸); نیم‌رخ مصرف فعالیت و هر دو نمای مصرف منبع با View، Show on Bottom در پنجرهٔ فعالیت‌ها باز می‌شوند (صص ۲۷، ۲۹ و ۴۰ از ۴۸)، بنابراین اینجا غیرفعال می‌مانند."))}</p>
        <p>${escapeHtml(uiText(state.locale, "The Activity Network and Trace Logic are drawn from the persisted activities and relationships already loaded in this workspace; the Activity Usage views project stored assignment periods and stay disabled until that read returns rows.", "شبکهٔ فعالیت‌ها و ردیابی منطق از فعالیت‌ها و روابط ذخیره‌شده و بارگذاری‌شده در این محیط کار ترسیم می‌شوند؛ نماهای مصرف، دوره‌های تخصیص ذخیره‌شده را نمایش می‌دهند و تا زمانی که این خواندن ردیفی برنگرداند غیرفعال می‌مانند."))}</p>
        <h3>${escapeHtml(uiText(state.locale, "Bottom Layout", "چیدمان پایین"))}</h3>
        <label>${escapeHtml(uiText(state.locale, "Details view", "نمای جزئیات"))}
          <select data-bottom-layout><option value="details"${bottomLayout === "details" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "Activity Details", "جزئیات فعالیت"))}</option><option value="trace-logic"${traceAvailable ? "" : " disabled"}${bottomLayout === "trace-logic" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "Trace Logic", "ردیابی منطق"))}</option><option value="usage-spreadsheet"${usageAvailable ? "" : " disabled"}${bottomLayout === "usage-spreadsheet" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "Activity Usage Spreadsheet", "صفحه‌گستردهٔ مصرف فعالیت"))}</option><option value="usage-profile"${usageAvailable ? "" : " disabled"}${bottomLayout === "usage-profile" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "Activity Usage Profile", "نیم‌رخ مصرف فعالیت"))}</option><option value="none"${bottomLayout === "none" ? " selected" : ""}>${escapeHtml(uiText(state.locale, "None", "بدون نما"))}</option></select>
        </label>
        ${traceAvailable ? "" : `<p>${escapeHtml(uiText(state.locale, "Trace Logic needs a selected activity and persisted relationships. Select an activity with loaded logic to enable it.", "ردیابی منطق به یک فعالیت انتخاب‌شده و روابط ذخیره‌شده نیاز دارد. برای فعال‌شدن، فعالیتی با منطق بارگذاری‌شده انتخاب کنید."))}</p>`}
        ${usageAvailable ? "" : `<p>${escapeHtml(uiText(state.locale, "The Activity Usage views need stored assignment periods for this project. They stay disabled instead of drawing a fabricated zero profile.", "نماهای مصرف فعالیت به دوره‌های تخصیص ذخیره‌شده برای این پروژه نیاز دارند. برای پرهیز از رسم نیم‌رخ صفر ساختگی، غیرفعال می‌مانند."))}</p>`}
      </section>
      ${networkAvailable ? `<section class="cp-layout-options-section">
        <h3>${escapeHtml(uiText(state.locale, "Activity Network", "شبکهٔ فعالیت‌ها"))}</h3>
        <div class="cp-layout-options-actions">
          <button type="button" data-network-save-positions>${escapeHtml(uiText(state.locale, "Save Network Positions…", "ذخیرهٔ موقعیت‌های شبکه…"))}</button>
          <button type="button" data-network-open-positions>${escapeHtml(uiText(state.locale, "Open Network Positions…", "بازکردن موقعیت‌های شبکه…"))}</button>
        </div>
        <p>${escapeHtml(uiText(state.locale, "Save writes an .anp layout file with the network options, box template and box positions; Open applies a saved .anp file to this project's Activity Network.", "ذخیره فایل چیدمان .anp را با گزینه‌های شبکه، الگوی کادر و موقعیت کادرها می‌نویسد؛ بازکردن فایل .anp ذخیره‌شده را روی شبکهٔ فعالیت این پروژه اعمال می‌کند."))}</p>
      </section>` : ""}
      ${bottomLayout === "usage-spreadsheet" ? `<section class="cp-layout-options-section">
        <h3>${escapeHtml(uiText(state.locale, "Activity Usage Spreadsheet", "صفحه‌گستردهٔ مصرف فعالیت"))}</h3>
        <div class="cp-layout-options-actions">
          <button type="button" data-usage-fields-open>${escapeHtml(uiText(state.locale, "Spreadsheet Fields…", "فیلدهای صفحه‌گسترده…"))}</button>
          <button type="button" data-usage-options-open>${escapeHtml(uiText(state.locale, "Spreadsheet Options…", "گزینه‌های صفحه‌گسترده…"))}</button>
        </div>
        <p>${escapeHtml(uiText(state.locale, "Spreadsheet Fields chooses which stored values the right pane timescales, and Spreadsheet Options divides each interval total by an average you specify. Both are presentation preferences for this plan; the stored periods do not change.", "فیلدهای صفحه‌گسترده مشخص می‌کند کدام مقادیر ذخیره‌شده در پنل راست زمان‌بندی شوند و گزینه‌های صفحه‌گسترده جمع هر دوره را بر میانگینی که مشخص می‌کنید تقسیم می‌کند. هر دو تنظیم نمایشی همین برنامه‌اند و دوره‌های ذخیره‌شده تغییر نمی‌کنند."))}</p>
      </section>` : ""}
      <section class="cp-layout-options-section">
        <h3>${escapeHtml(uiText(state.locale, "Timescale", "مقیاس زمانی"))}</h3>
        <label>${escapeHtml(uiText(state.locale, "Display interval", "بازه نمایش"))}
          <select data-layout-timescale>${(["day", "week", "month", "quarter", "year"] as const).map((mode) => `<option value="${mode}"${state.ganttScale === mode ? " selected" : ""}>${escapeHtml(scaleLabels[mode])}</option>`).join("")}</select>
        </label>
      </section>
      <section class="cp-layout-options-section">
        <h3>${escapeHtml(uiText(state.locale, "Gantt display", "نمایش گانت"))}</h3>
        <label class="cp-layout-options-check"><input type="checkbox" data-layout-links${state.showGanttRelationships ? " checked" : ""}> ${escapeHtml(uiText(state.locale, "Show relationship lines", "نمایش خطوط روابط"))}</label>
        <label class="cp-layout-options-check"><input type="checkbox" disabled> ${escapeHtml(uiText(state.locale, "Show critical path", "نمایش مسیر بحرانی"))}</label>
        <label class="cp-layout-options-check"><input type="checkbox" data-layout-progress-line${presentation.gantt.progressLine.visible ? " checked" : ""}> ${escapeHtml(uiText(state.locale, "Show progress line", "نمایش خط پیشرفت"))}</label>
        <label class="cp-layout-options-check"><input type="checkbox" data-layout-baseline${presentation.bars.baseline.visible ? " checked" : ""}${baselineAvailable ? "" : " disabled"}> ${escapeHtml(uiText(state.locale, "Show baseline bars", "نمایش میله‌های مبنا"))}</label>
        <label class="cp-layout-options-check"><input type="checkbox" data-layout-data-date-line${presentation.gantt.dataDateLine.visible ? " checked" : ""}> ${escapeHtml(uiText(state.locale, "Show Data Date line", "نمایش خط تاریخ داده"))}</label>
        <p>${escapeHtml(uiText(state.locale, "The progress line, baseline bars and Data Date line write the same saved layout presentation as the Bars dialog; they never change schedule data. The critical path is shown by the Critical bar style and the Critical filter, so this dialog does not add a second toggle.", "خط پیشرفت، میله‌های مبنا و خط تاریخ داده همان ارائهٔ چیدمان ذخیره‌شدهٔ کادر میله‌ها را می‌نویسند و هرگز دادهٔ زمان‌بندی را تغییر نمی‌دهند. مسیر بحرانی با سبک میلهٔ بحرانی و پالایهٔ بحرانی نمایش داده می‌شود؛ این کادر کلید دوم نمی‌سازد."))}</p>
        ${baselineAvailable ? "" : `<p data-layout-baseline-unavailable>${escapeHtml(uiText(state.locale, "No stored baseline window is loaded for this project, so the baseline bars stay disabled instead of drawing a derived window.", "برای این پروژه پنجرهٔ مبنای ذخیره‌شده‌ای بارگذاری نشده است؛ میله‌های مبنا غیرفعال می‌مانند تا پنجرهٔ ساختگی رسم نشود."))}</p>`}
      </section>
      <footer><button type="button" data-layout-options-close>${escapeHtml(uiText(state.locale, "Close", "بستن"))}</button></footer>
    </form>
  </dialog>`;
}

function formatRelationshipLag(value: string, unit: string, t: WorkspaceLabels): string {
  return `${value} ${unit === "working-hour" ? t.workingHour : t.workingDay}`;
}

function predecessorSummary(activityId: string, state: WorkspaceState): string {
  return state.relationships
    .filter((relationship) => relationship.successorId === activityId)
    .map((relationship) => {
      const lag = Number(relationship.lagValue);
      const lagText = lag === 0 ? "" : `${lag > 0 ? "+" : ""}${relationship.lagValue}${relationship.lagUnit === "working-hour" ? "h" : "d"}`;
      return `${relationship.predecessorId} ${relationship.type}${lagText}`;
    })
    .join(", ");
}

function renderRelationships(state: WorkspaceState, t: WorkspaceLabels): string {
  const activityOptionsFor = (selectedId?: string): string =>
    state.activities
      .map((activity) => `<option value="${escapeAttribute(activity.id)}"${activity.id === selectedId ? " selected" : ""}>${escapeHtml(activity.id)} — ${escapeHtml(activity.name)}</option>`)
      .join("");
  const typeOptions = (selected: string): string =>
    (["FS", "SS", "FF", "SF"] as const)
      .map((type) => `<option value="${type}"${type === selected ? " selected" : ""}>${type}</option>`)
      .join("");
  const unitOptions = (selected: string): string =>
    [["working-day", t.workingDay], ["working-hour", t.workingHour]]
      .map(([value, label]) => `<option value="${value}"${value === selected ? " selected" : ""}>${escapeHtml(label)}</option>`)
      .join("");
  const lagOptionTags = (selected: string): string =>
    [
      `<option value="${RELATIONSHIP_LAG_FOLLOW_PROJECT}"${selected === RELATIONSHIP_LAG_FOLLOW_PROJECT ? " selected" : ""}>${escapeHtml(t.relationshipLagCalendarNone)}</option>`,
      ...RELATIONSHIP_LAG_OPTIONS.map(
        (option) => `<option value="${option}"${option === selected ? " selected" : ""}>${escapeHtml(uiText(state.locale, RELATIONSHIP_LAG_LABELS[option].en, RELATIONSHIP_LAG_LABELS[option].fa))}</option>`,
      ),
    ].join("");
  // The reference select names one exact calendar version, because the stored row
  // is version-bound: the server refuses a half reference and refuses a version
  // whose snapshot was never published.
  const lagCalendarTags = (selectedId: string, selectedVersion: string): string =>
    [
      `<option value=""${selectedId === "" ? " selected" : ""}>${escapeHtml(t.relationshipLagCalendarRefNone)}</option>`,
      ...(state.calendarCatalog.status === "loaded"
        ? state.calendarCatalog.calendars.map(
            (record) => `<option value="${escapeAttribute(record.calendarId)}" data-lag-calendar-version="${escapeAttribute(record.calendarVersion)}"${
              record.calendarId === selectedId && record.calendarVersion === selectedVersion ? " selected" : ""
            }>${escapeHtml(`${record.calendarId} ${record.calendarVersion} — ${record.name}`)}</option>`,
          )
        : []),
    ].join("");
  const lagForm = (relationship: WorkspaceRelationshipRow): string => `<form class="cp-logic-lag" data-relationship-lag-form="${escapeAttribute(relationship.id)}">
        <label>${escapeHtml(t.relationshipLagCalendar)} <select name="lag_calendar_option">${lagOptionTags(relationship.lagCalendarOption ?? RELATIONSHIP_LAG_FOLLOW_PROJECT)}</select></label>
        <label>${escapeHtml(t.relationshipLagCalendarRef)} <select name="lag_calendar_ref" data-relationship-lag-ref-options>${lagCalendarTags(relationship.lagCalendarId ?? "", relationship.lagCalendarVersion ?? "")}</select></label>
        <button type="submit">${escapeHtml(t.relationshipLagSave)}</button>
        <button type="button" data-relationship-lag-clear="${escapeAttribute(relationship.id)}">${escapeHtml(t.relationshipLagClear)}</button>
      </form>`;
  const editForm = (relationship: WorkspaceRelationshipRow): string => `<details class="cp-logic-edit" data-relationship-edit-box="${escapeAttribute(relationship.id)}">
      <summary>${escapeHtml(t.relationshipEdit)}</summary>
      <form class="cp-logic-editor" data-relationship-edit-form="${escapeAttribute(relationship.id)}" data-relationship-revision="${relationship.recordRevision}">
        <label>${escapeHtml(t.predecessor)} <select name="predecessor_id" required>${activityOptionsFor(relationship.predecessorId)}</select></label>
        <label>${escapeHtml(t.successor)} <select name="successor_id" required>${activityOptionsFor(relationship.successorId)}</select></label>
        <label>${escapeHtml(t.relationshipType)} <select name="relationship_type">${typeOptions(relationship.type)}</select></label>
        <label>${escapeHtml(t.relationshipLag)} <input name="lag_value" type="number" step="any" value="${escapeAttribute(relationship.lagValue)}" required></label>
        <label>${escapeHtml(t.relationshipLagUnit)} <select name="lag_unit">${unitOptions(relationship.lagUnit)}</select></label>
        <button type="submit">${escapeHtml(t.relationshipSave)}</button>
      </form>
      ${lagForm(relationship)}
    </details>`;
  const rows = state.relationships.map((relationship: WorkspaceRelationshipRow) => `<li class="cp-logic-item" data-relationship-id="${escapeAttribute(relationship.id)}">
      <span class="cp-logic-pair">${escapeHtml(relationship.predecessorId)} → ${escapeHtml(relationship.successorId)}</span>
      <span class="cp-logic-type">${escapeHtml(relationship.type)}</span>
      <span class="cp-logic-lag">${escapeHtml(formatRelationshipLag(relationship.lagValue, relationship.lagUnit, t))}</span>
      <button type="button" data-relationship-delete="${escapeAttribute(relationship.id)}" data-relationship-revision="${relationship.recordRevision}">${escapeHtml(t.relationshipDelete)}</button>
      ${editForm(relationship)}
    </li>`).join("");
  const activityOptions = activityOptionsFor();
  const canCreate = state.activities.length >= 2;
  return `<div class="cp-logic-list-wrap">
    ${state.relationships.length ? `<ul class="cp-logic-list">${rows}</ul>` : `<p class="cp-empty">${escapeHtml(t.noRelationships)}</p>`}
    <form class="cp-logic-editor" data-relationship-create-form>
      <h3>${escapeHtml(t.relationshipCreate)}</h3>
      <label>${escapeHtml(t.predecessor)} <select name="predecessor_id" required ${canCreate ? "" : "disabled"}>${activityOptions}</select></label>
      <label>${escapeHtml(t.successor)} <select name="successor_id" required ${canCreate ? "" : "disabled"}>${activityOptions}</select></label>
      <label>${escapeHtml(t.relationshipType)} <select name="relationship_type">${typeOptions("FS")}</select></label>
      <label>${escapeHtml(t.relationshipLag)} <input name="lag_value" type="number" step="any" value="0" required></label>
      <label>${escapeHtml(t.relationshipLagUnit)} <select name="lag_unit">${unitOptions("working-day")}</select></label>
      <button type="submit" ${canCreate ? "" : "disabled"}>${escapeHtml(t.relationshipCreate)}</button>
    </form>
  </div>`;
}

function menuButton(key: WorkspaceState["activeMenu"], label: string, state: WorkspaceState, icon: WorkspaceIconName): string {
  const active = key === state.activeMenu;
  return `<button type="button" class="cp-rail-button" data-menu="${key}" aria-current="${active ? "page" : "false"}" title="${escapeAttribute(label)}" aria-label="${escapeAttribute(label)}">${workspaceIcon(icon)}<span class="cp-rail-label">${escapeHtml(label)}</span></button>`;
}

function railActionButton(action: string, label: string, icon: WorkspaceIconName): string {
  return `<button type="button" class="cp-rail-button" data-rail-action="${escapeAttribute(action)}" title="${escapeAttribute(label)}" aria-label="${escapeAttribute(label)}">${workspaceIcon(icon)}<span class="cp-rail-label">${escapeHtml(label)}</span></button>`;
}

/** One projection of the state facts the contextual Add menu depends on. */
function contextAddState(state: WorkspaceState, options: WorkspaceRendererOptions): Parameters<typeof contextAddCommands>[0] {
  return {
    activeMenu: state.activeMenu,
    canWrite: options.canWrite === true,
    hasWbs: state.wbsNodes.length > 0,
    hasSelectedActivity: Boolean(state.selectedActivityId),
    hasCalendarCatalog: state.calendarCatalog.calendars.length > 0,
  };
}

/**
 * The incremental menu/selection path must rebuild the rail commands from the
 * same projection as a full render; otherwise the previous window's commands
 * would stay clickable after switching windows.
 */
function refreshContextAddMenu(container: HTMLElement, state: WorkspaceState, options: WorkspaceRendererOptions): void {
  const current = typeof container.querySelector === "function"
    ? container.querySelector<HTMLElement>("[data-context-add]")
    : null;
  if (!current) return;
  current.outerHTML = renderContextAddMenu(contextAddCommands(contextAddState(state, options)), state);
}

/**
 * The single "Add" entry at the top of the contextual rail. It opens a menu of
 * real desktop commands for the active window; unavailable commands stay with
 * their reason instead of disappearing behind a decorative button.
 */
function renderContextAddMenu(items: readonly ContextAddItem[], state: WorkspaceState): string {
  const localized = (value: { en: string; fa: string }): string =>
    state.locale.toLowerCase().startsWith("fa") ? value.fa : value.en;
  const label = uiText(state.locale, "Add", "افزودن");
  const entries = items.map((item) => {
    const disabled = item.disabledReason ? " disabled aria-disabled=\"true\"" : "";
    const reason = item.disabledReason
      ? `<small class="cp-context-add-reason">${escapeHtml(localized(item.disabledReason))}</small>`
      : "";
    const title = item.disabledReason ? `${localized(item.label)} — ${localized(item.disabledReason)}` : localized(item.label);
    return `<button type="button" role="menuitem" data-desktop-command="${escapeAttribute(item.command)}"${disabled} title="${escapeAttribute(title)}">${workspaceIcon(item.icon)}<span>${escapeHtml(localized(item.label))}</span>${reason}</button>`;
  });
  return `<details class="cp-context-add-menu" data-context-add>
    <summary role="button" aria-haspopup="menu" aria-expanded="false" aria-label="${escapeAttribute(label)}" title="${escapeAttribute(label)}">+</summary>
    <div class="cp-context-add-popup" data-context-add-popup role="menu" aria-label="${escapeAttribute(label)}">
      <strong>${escapeHtml(label)}</strong>
      ${entries.length
        ? entries.join("")
        : `<p class="cp-context-add-empty">${escapeHtml(uiText(state.locale, "This window has no create action.", "این پنجره فرمان ایجاد ندارد."))}</p>`}
    </div>
  </details>`;
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]!);
}

function escapeAttribute(value: string): string { return escapeHtml(value); }

/** Presentation colours are hex by contract; reject anything else before it reaches CSS. */
function presentationColor(value: string): string {
  return /^#[0-9a-f]{6}$/i.test(value) ? value : "#1f2933";
}
