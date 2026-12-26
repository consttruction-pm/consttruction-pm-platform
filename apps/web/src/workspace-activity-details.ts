/**
 * Bottom details pane. The pane is a presentation surface only: every value is
 * read from the selected row or from the authoritative workspace state. Tabs
 * that the read model does not provide show an explicit empty state instead of
 * sample figures, so the pane never reports invented project facts.
 *
 * Tab set and order follow the activity-details contract used for Version 26
 * acceptance: General, Status, Resources, Predecessors, Successors,
 * Relationships, Codes, Notebook, Steps, WPs & Docs, Expenses, Issues, Risks,
 * Summary, UDFs and Update History. The Version 26 Tasks, Discussion and
 * Feedback tabs are P6 EPPM-only surfaces; this desktop-style workspace has no
 * EPPM task/messaging source, so they are not offered rather than shown as
 * permanently empty. Calendar is a CUBI addition and follows the official tabs.
 */
import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import { formatAssignedRate, loadAssignments, saveAssignment, type AssignmentRecord } from "./workspace-assignments.js";
import { formatCostValue } from "./workspace-formats.js";
import { DEFAULT_FORMATS, TIME_UNITS, type DisplayFormats } from "./workspace-presentation.js";
import { EXPENSE_CATEGORIES, loadExpenses, saveExpense, type ExpenseRecord } from "./workspace-expenses.js";
import type { WorkspaceIconName } from "./workspace-icons.js";
import { ISSUE_PRIORITIES, ISSUE_STATUSES, ISSUE_TYPES, loadIssues, saveIssue, type IssueRecord } from "./workspace-issues.js";
import { loadActivitySteps, type ActivityStepRecord } from "./workspace-activity-steps.js";
import {
  codeCellText,
  createActivityCodeDefinition,
  loadActivityCodes,
  loadCodeDictionary,
  removeActivityCode,
  saveActivityCode,
  type ActivityCodeRow,
  type P6CodeDefinitionRecord,
} from "./workspace-codes.js";
import {
  CONSTRAINT_TYPES,
  CONSTRAINT_TYPE_LABELS,
  deleteConstraint,
  loadConstraints,
  saveConstraint,
  type ConstraintRecord,
  type ConstraintTypeValue,
} from "./workspace-constraints.js";
import { loadRisks, type RiskRecord } from "./workspace-risks.js";
import {
  SUSPEND_RESUME_ERROR_CODES,
  loadSuspendResume,
  saveSuspendResume,
  suspendResumeBlockReason,
  type SuspendResumeRecord,
} from "./workspace-progress.js";
import { loadDocuments, type DocumentRecord } from "./workspace-documents.js";
import type { WorkspaceDocument } from "./workspace-document.js";
import { fetchP6ActivityUdfs, fetchP6ActivityUdfValues, saveP6ActivityUdfValue } from "./p6-udf-http.js";
import type { P6ActivityUdfValue } from "./p6-udf-http.js";
import type { P6UdfEditorMetadata } from "./p6-field-editor.js";
import { P6_FIELD_REGISTRY_VERSION } from "./p6-field-layout-foundation.js";
import { listWorkspaceEntityComments } from "./workspace-comments.js";
import {
  createNotebookNote,
  filterNotebookTopics,
  loadNotebookNotes,
  modifyNotebookNote,
  removeNotebookNote,
  type NotebookNoteRecord,
} from "./workspace-notebook.js";
import { loadDictionaries, type DictionaryEntry } from "./workspace-administration.js";
import type {
  WorkspaceActivityRow,
  WorkspaceMenuKey,
  WorkspaceRelationshipRow,
  WorkspaceState,
  WorkspaceWbsNode,
} from "./workspace-model.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import { anchorPoint, openContextMenu } from "./workspace-context-menu.js";
import { industrySayArgs } from "./workspace-terminology.js";

export const ACTIVITY_DETAILS_STORAGE_KEY = "cubi:activity-details-tab";

export type ActivityDetailsTabId =
  | "general"
  | "status"
  | "resources"
  | "predecessors"
  | "successors"
  | "relationships"
  | "codes"
  | "notebook"
  | "steps"
  | "wps-docs"
  | "expenses"
  | "issues"
  | "risks"
  | "summary"
  | "udfs"
  | "update-history"
  | "calendar";

type TabLabel = { id: string; en: string; fa: string };
type ActivityTabLabel = TabLabel & { id: ActivityDetailsTabId };

export const ACTIVITY_DETAILS_TABS: readonly ActivityTabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "status", en: "Status", fa: "وضعیت" },
  { id: "resources", en: "Resources", fa: "منابع" },
  { id: "predecessors", en: "Predecessors", fa: "پیش‌نیازها" },
  { id: "successors", en: "Successors", fa: "پس‌نیازها" },
  { id: "relationships", en: "Relationships", fa: "روابط" },
  { id: "codes", en: "Codes", fa: "کدها" },
  { id: "notebook", en: "Notebook", fa: "دفترچه" },
  { id: "steps", en: "Steps", fa: "گام‌ها" },
  { id: "wps-docs", en: "WPs & Docs", fa: "محصولات کاری و اسناد" },
  { id: "expenses", en: "Expenses", fa: "هزینه‌ها" },
  { id: "issues", en: "Issues", fa: "مسائل" },
  { id: "risks", en: "Risks", fa: "ریسک‌ها" },
  { id: "summary", en: "Summary", fa: "خلاصه" },
  { id: "udfs", en: "UDFs", fa: "فیلدهای سفارشی" },
  { id: "update-history", en: "Update History", fa: "تاریخچه تغییرات" },
  { id: "calendar", en: "Calendar (CUBI)", fa: "تقویم (CUBI)" },
];

/** Tabs removed from the display set still have to be listed by Customize. */
const OFFICIAL_ACTIVITY_TABS = ACTIVITY_DETAILS_TABS.filter((tab) => tab.id !== "calendar");

/**
 * Help pp.258/260, 215/216/218/802 and 251 document a column chooser per detail
 * tab. `DETAIL_TAB_COLUMNS` is the single list the renderer and the chooser
 * share, so a hidden column cannot drift from the dialog that hides it.
 */
export type DetailColumnTab = "steps" | "predecessors" | "successors" | "expenses";

export type DetailColumnDefinition = { id: string; en: string; fa: string };

export const DETAIL_TAB_COLUMNS: Readonly<Record<DetailColumnTab, readonly DetailColumnDefinition[]>> = Object.freeze({
  steps: [
    { id: "sequence", en: "Sequence", fa: "ترتیب" },
    { id: "name", en: "Step Name", fa: "نام گام" },
    { id: "weight", en: "Step Weight", fa: "وزن گام" },
    { id: "start", en: "Start", fa: "شروع" },
    { id: "finish", en: "Finish", fa: "پایان" },
    { id: "udfs", en: "Step UDFs", fa: "فیلدهای سفارشی گام" },
  ],
  predecessors: [
    { id: "project", en: "Project ID", fa: "شناسهٔ پروژه" },
    { id: "wbs", en: "WBS", fa: "ساختار شکست" },
    { id: "activityId", en: "Activity ID", fa: "شناسهٔ فعالیت" },
    { id: "activityName", en: "Activity Name", fa: "نام فعالیت" },
    { id: "type", en: "Relationship Type", fa: "نوع رابطه" },
    { id: "lag", en: "Lag", fa: "وقفه" },
    { id: "status", en: "Activity Status", fa: "وضعیت فعالیت" },
    { id: "resource", en: "Primary Resource", fa: "منبع اصلی" },
  ],
  successors: [
    { id: "project", en: "Project ID", fa: "شناسهٔ پروژه" },
    { id: "wbs", en: "WBS", fa: "ساختار شکست" },
    { id: "activityId", en: "Activity ID", fa: "شناسهٔ فعالیت" },
    { id: "activityName", en: "Activity Name", fa: "نام فعالیت" },
    { id: "type", en: "Relationship Type", fa: "نوع رابطه" },
    { id: "lag", en: "Lag", fa: "وقفه" },
    { id: "status", en: "Activity Status", fa: "وضعیت فعالیت" },
    { id: "resource", en: "Primary Resource", fa: "منبع اصلی" },
  ],
  expenses: [
    { id: "name", en: "Expense Item", fa: "قلم هزینه" },
    { id: "costAccount", en: "Cost Account", fa: "حساب هزینه" },
    { id: "category", en: "Expense Category", fa: "دستهٔ هزینه" },
    { id: "accrual", en: "Accrual Type", fa: "نوع تعهد" },
    { id: "planned", en: "Budgeted or Planned Cost", fa: "هزینهٔ بودجه‌ای" },
    { id: "actual", en: "Actual Cost", fa: "هزینهٔ واقعی" },
    { id: "remaining", en: "Remaining Cost", fa: "هزینهٔ باقی‌مانده" },
    { id: "atCompletion", en: "At Completion Cost", fa: "هزینهٔ پایان کار" },
    { id: "vendor", en: "Vendor", fa: "فروشنده" },
    { id: "autoCompute", en: "Auto Compute Actuals", fa: "محاسبهٔ خودکار واقعی" },
  ],
});

const DETAIL_COLUMN_COMMANDS: Readonly<Record<DetailColumnTab, { command: string; label: { en: string; fa: string } }>> = Object.freeze({
  steps: { command: "customize-steps-columns", label: { en: "Customize Steps Columns…", fa: "تنظیم ستون‌های گام‌ها…" } },
  predecessors: { command: "customize-predecessor-columns", label: { en: "Customize Predecessor Columns…", fa: "تنظیم ستون‌های پیش‌نیازها…" } },
  successors: { command: "customize-successor-columns", label: { en: "Customize Successor Columns…", fa: "تنظیم ستون‌های پس‌نیازها…" } },
  expenses: { command: "customize-expense-columns", label: { en: "Customize Expense Columns…", fa: "تنظیم ستون‌های هزینه‌ها…" } },
});

export const ACTIVITY_DETAIL_COLUMNS_STORAGE_PREFIX = "cubi:activity-details-columns:v1:";

export function isDetailColumnTab(id: string): id is DetailColumnTab {
  return id === "steps" || id === "predecessors" || id === "successors" || id === "expenses";
}

/** Visible columns for a tab, in registry order; all columns when nothing is stored. */
export function readDetailColumnVisibility(tab: DetailColumnTab, storage?: Storage): string[] {
  const all = DETAIL_TAB_COLUMNS[tab].map((column) => column.id);
  try {
    const raw = (storage ?? window.localStorage).getItem(`${ACTIVITY_DETAIL_COLUMNS_STORAGE_PREFIX}${tab}`);
    if (!raw) return all;
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return all;
    const chosen = new Set(parsed.filter((value): value is string => typeof value === "string"));
    const visible = all.filter((id) => chosen.has(id));
    return visible.length ? visible : all;
  } catch {
    return all;
  }
}

export function writeDetailColumnVisibility(tab: DetailColumnTab, ids: readonly string[], storage?: Storage): void {
  try {
    (storage ?? window.localStorage).setItem(`${ACTIVITY_DETAIL_COLUMNS_STORAGE_PREFIX}${tab}`, JSON.stringify(ids));
  } catch {
    // Persisting the column choice is a convenience, never a requirement.
  }
}

/** Menu rows for one tab: Customize Activity Details plus its column chooser. */
export function activityDetailsContextCommands(tab: string | null): Array<{ command: string; label: { en: string; fa: string }; icon: WorkspaceIconName }> {
  const items: Array<{ command: string; label: { en: string; fa: string }; icon: WorkspaceIconName }> = [
    { command: "customize-details", label: { en: "Customize Activity Details…", fa: "تنظیم جزئیات فعالیت…" }, icon: "settings" },
  ];
  if (tab && isDetailColumnTab(tab)) {
    items.push({ ...DETAIL_COLUMN_COMMANDS[tab], icon: "columns" });
  }
  return items;
}

export function renderColumnChooserBody(locale: string, tab: DetailColumnTab, selected: readonly string[]): string {
  const chosen = new Set(selected);
  const options = DETAIL_TAB_COLUMNS[tab]
    .map((column) => `<li><label><input type="checkbox" data-column-option="${column.id}"${chosen.has(column.id) ? " checked" : ""}> ${esc(t(locale, ...industrySayArgs(column.en, column.fa)))}</label></li>`)
    .join("");
  const title = DETAIL_COLUMN_COMMANDS[tab].label;
  return `<h3 id="cp-details-columns-title">${esc(t(locale, ...industrySayArgs(title.en, title.fa)))}</h3>
    <ul class="cp-detail-columns">${options}</ul>
    <footer>
      <button type="button" class="cp-detail-action" data-columns-default>${esc(t(locale, "Default", "پیش‌فرض"))}</button>
      <button type="button" class="cp-detail-action" data-columns-cancel>${esc(t(locale, "Cancel", "انصراف"))}</button>
      <button type="button" class="cp-detail-action" data-columns-ok>OK</button>
    </footer>`;
}


const PROJECT_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "dates", en: "Dates", fa: "تاریخ‌ها" },
  { id: "defaults", en: "Defaults", fa: "پیش‌فرض‌ها" },
  { id: "resources", en: "Resources", fa: "منابع" },
  { id: "settings", en: "Settings", fa: "تنظیمات" },
  { id: "codes", en: "Codes", fa: "کدها" },
  { id: "notebook", en: "Notebook", fa: "دفترچه" },
  { id: "budget-log", en: "Budget Log", fa: "گزارش بودجه" },
  { id: "spending-plan", en: "Spending Plan", fa: "برنامهٔ هزینه" },
  { id: "budget-summary", en: "Budget Summary", fa: "خلاصهٔ بودجه" },
  { id: "funding", en: "Funding", fa: "تأمین مالی" },
  { id: "baselines", en: "Baselines", fa: "مبناها" },
  { id: "documents", en: "Documents", fa: "اسناد" },
  { id: "history", en: "History", fa: "تاریخچه" },
  { id: "udfs", en: "UDFs", fa: "فیلدهای سفارشی" },
];

const WBS_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "notebook", en: "Notebook", fa: "دفترچه" },
  { id: "budget-log", en: "Budget Log", fa: "گزارش بودجه" },
  { id: "spending-plan", en: "Spending Plan", fa: "برنامهٔ هزینه" },
  { id: "budget-summary", en: "Budget Summary", fa: "خلاصهٔ بودجه" },
  { id: "milestones", en: "WBS Milestones", fa: "نقاط عطف WBS" },
  { id: "documents", en: "Documents", fa: "اسناد" },
  { id: "earned-value", en: "Earned Value", fa: "ارزش کسب‌شده" },
  { id: "udfs", en: "UDFs", fa: "فیلدهای سفارشی" },
];

const RESOURCE_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "availability", en: "Availability", fa: "دسترس‌پذیری" },
  { id: "rates", en: "Rates", fa: "نرخ‌ها" },
  { id: "roles", en: "Roles", fa: "نقش‌ها" },
  { id: "codes", en: "Codes", fa: "کدها" },
  { id: "notebook", en: "Notes", fa: "یادداشت‌ها" },
];

const DOCUMENT_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "revisions", en: "Revisions", fa: "ویرایش‌ها" },
  { id: "files", en: "Files", fa: "فایل‌ها" },
  { id: "notebook", en: "Notes", fa: "یادداشت‌ها" },
];

const COST_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "budget", en: "Budget", fa: "بودجه" },
  { id: "commitments", en: "Commitments", fa: "تعهدات" },
  { id: "changes", en: "Changes", fa: "تغییرات" },
  { id: "claims", en: "Claims", fa: "ادعاها" },
  { id: "notebook", en: "Notes", fa: "یادداشت‌ها" },
];

const PROGRESS_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "daily-logs", en: "Daily Logs", fa: "گزارش روزانه" },
  { id: "timecards", en: "Timecards", fa: "کارت زمان" },
  { id: "equipment", en: "Equipment", fa: "ماشین‌آلات" },
  { id: "issues", en: "Issues", fa: "مسائل" },
  { id: "notebook", en: "Notes", fa: "یادداشت‌ها" },
];

const CONTROL_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "quality", en: "Quality", fa: "کیفیت" },
  { id: "safety", en: "Safety", fa: "ایمنی" },
  { id: "punch", en: "Punch List", fa: "فهرست نقص" },
  { id: "issues", en: "Issues", fa: "مسائل" },
  { id: "notebook", en: "Notes", fa: "یادداشت‌ها" },
];

const REPORTS_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "available", en: "Available Reports", fa: "گزارش‌های موجود" },
  { id: "notebook", en: "Notes", fa: "یادداشت‌ها" },
];

const SETTINGS_DETAILS_TABS: readonly TabLabel[] = [
  { id: "general", en: "General", fa: "عمومی" },
  { id: "layout", en: "Layout", fa: "چیدمان" },
  { id: "localization", en: "Localization", fa: "بومی‌سازی" },
  { id: "notebook", en: "Notes", fa: "یادداشت‌ها" },
];

export type ActivityDetailsLoadStatus = "idle" | "loading" | "loaded" | "error" | "unauthorized";

/**
 * One authoritative detail collection. A tab must distinguish "not read yet",
 * "being read", "read and empty" and "read failed"; collapsing those into an
 * empty table would claim facts the service never returned.
 */
export type ActivityDetailsLoadState<T> = {
  status: ActivityDetailsLoadStatus;
  records: readonly T[];
  errorCode: string | null;
};

export type ActivityProgressHistoryEvent = {
  eventId: string;
  activityId: string;
  recordedAt: string;
  actorUserId: string;
  fromRecordRevision: number;
  toRecordRevision: number;
  changes: readonly { field: string; before: string | null; after: string | null }[];
  outOfSequence: boolean;
};

export type ActivityDetailsData = {
  assignments?: ActivityDetailsLoadState<AssignmentRecord>;
  expenses?: ActivityDetailsLoadState<ExpenseRecord>;
  issues?: ActivityDetailsLoadState<IssueRecord>;
  risks?: ActivityDetailsLoadState<RiskRecord>;
  steps?: ActivityDetailsLoadState<ActivityStepRecord>;
  udfs?: ActivityDetailsLoadState<P6UdfEditorMetadata>;
  udfValues?: ActivityDetailsLoadState<P6ActivityUdfValue>;
  history?: ActivityDetailsLoadState<ActivityProgressHistoryEvent>;
  /** Persisted scheduling constraints, filtered to this activity. */
  constraints?: ActivityDetailsLoadState<ConstraintRecord>;
  /** The stored suspend/resume days and revision, read from the activity master record. */
  suspendResume?: ActivityDetailsLoadState<SuspendResumeRecord>;
  /** Project document register, filtered to this activity's links. */
  documents?: ActivityDetailsLoadState<DocumentRecord>;
  /** User-defined code values assigned to this activity, from the code dictionary. */
  codes?: ActivityDetailsLoadState<ActivityCodeRow>;
  /** The dictionary itself; only read when the pane can offer an assignment. */
  codeDictionary?: ActivityDetailsLoadState<P6CodeDefinitionRecord>;
  /** ADM-005b: the stored notebook entries of one activity (ch. 14 printed p. 67). */
  notes?: ActivityDetailsLoadState<NotebookNoteRecord>;
  /** ch. 12 printed p. 50: only the topics an administrator marked for activities. */
  notebookTopics?: ActivityDetailsLoadState<DictionaryEntry>;
};

export type ActivityDetailsInput = {
  locale: string;
  activities: readonly WorkspaceActivityRow[];
  selectedActivityId: string | null;
  relationships: readonly WorkspaceRelationshipRow[];
  projectName: string;
  dataDate: string;
  calendarMode: "jalali" | "gregorian";
  /** Project transport used to read activity-scoped detail collections. */
  transport?: ApiTransport;
  /** Authoritative detail collections already read for this activity. */
  data?: ActivityDetailsData;
  /** Registry version used by the UDF metadata endpoint. */
  registryVersion?: string;
  /**
   * True when the authenticated role may write to this project. The pane
   * hides the inline editors otherwise; the server still authorizes every
   * request, so this only controls presentation.
   */
  canWrite?: boolean;
  /** Full authoritative state is optional so pure render tests stay small. */
  state?: WorkspaceState;
  /** Display order from Customize Activity Details; defaults to all tabs. */
  visibleTabs?: readonly ActivityDetailsTabId[];
  /**
   * Format preferences from Edit > User Preferences. Only the display form uses
   * them; every value stays the number the project service stored.
   */
  formats?: DisplayFormats;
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

function cell(row: WorkspaceActivityRow | null, ...keys: string[]): string {
  if (!row?.cells) return "";
  for (const key of keys) {
    const value = row.cells[key] ?? row.cells[`activity.${key}`];
    if (value !== undefined && value !== null && value !== "") return String(value);
  }
  return "";
}

function field(locale: string, label: string, value: string): string {
  const shown = value || t(locale, "Not available", "در دسترس نیست");
  return `<div class="cp-detail-field"><span class="cp-detail-label">${esc(label)}</span><span class="cp-detail-value${value ? "" : " is-empty"}" title="${esc(shown)}">${esc(shown)}</span></div>`;
}

function section(title: string, body: string): string {
  return `<section class="cp-detail-section"><h3>${esc(title)}</h3>${body}</section>`;
}

function empty(locale: string, text: string): string {
  return `<p class="cp-detail-empty">${esc(text)}</p>`;
}

/**
 * Version 26 keeps a documented control even when this runtime cannot write to
 * it. A disabled control with a stated reason is honest; a working-looking
 * button that silently does nothing is not.
 */
function disabledControl(locale: string, label: string, reason: string): string {
  return `<button type="button" class="cp-detail-action" disabled title="${esc(reason)}">${esc(label)}</button>`;
}

function controlBar(locale: string, controls: string): string {
  return `<div class="cp-detail-actions" role="group" aria-label="${esc(t(locale, "Tab actions", "کنش‌های زبانه"))}">${controls}</div>`;
}

/** Renders a documented grid even when the read model returns no rows. */
function gridTable(locale: string, headers: readonly string[], rows: readonly string[][], emptyText: string): string {
  const body = rows.length
    ? rows.map((row) => `<tr>${row.map((item) => `<td>${esc(item)}</td>`).join("")}</tr>`).join("")
    : `<tr><td colspan="${headers.length}" class="cp-detail-none">${esc(emptyText)}</td></tr>`;
  return `<div class="cp-detail-table-wrap"><table class="cp-detail-table"><thead><tr>${headers.map((header) => `<th>${esc(header)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`;
}

/**
 * A collection that has not been read yet is not the same as an empty
 * collection. These helpers keep those states visibly distinct.
 */
function loadStateOf<T>(value: ActivityDetailsLoadState<T> | undefined): ActivityDetailsLoadState<T> {
  return value ?? { status: "idle", records: [], errorCode: null };
}

function loadNotice(locale: string, state: ActivityDetailsLoadState<unknown>, idleText: string): string | null {
  if (state.status === "idle") return `<p class="cp-detail-hint">${esc(idleText)}</p>`;
  if (state.status === "loading") {
    return `<p class="cp-detail-hint" role="status" data-details-loading>${esc(t(locale, "Loading authoritative records from the project service…", "در حال بارگذاری سوابق مرجع از سرویس پروژه…"))}</p>`;
  }
  if (state.status === "unauthorized") {
    return `<p class="cp-detail-error" role="alert" data-details-unauthorized>${esc(t(locale, "You do not have permission to view these records in this project.", "شما اجازهٔ مشاهدهٔ این سوابق را در این پروژه ندارید."))}</p>`;
  }
  if (state.status === "error") {
    return `<p class="cp-detail-error" role="alert">${esc(t(locale, "The project service could not return these records: ", "سرویس پروژه این سوابق را برنگرداند: "))}${esc(state.errorCode ?? "UNKNOWN")}</p>`;
  }
  return null;
}

function reloadControl(locale: string, tab: ActivityDetailsTabId): string {
  return `<button type="button" class="cp-detail-action" data-details-refresh="${tab}">${esc(t(locale, "Reload", "بازخوانی"))}</button>`;
}

type DetailFormField = {
  name: string;
  label: string;
  required?: boolean;
  placeholder?: string;
  value?: string;
  options?: readonly string[];
  wide?: boolean;
};

/**
 * Inline creator for the collections whose write contracts the project
 * service already exposes. Fields are intentionally explicit: every value the
 * server stores is entered here, nothing is inferred from the selected row
 * except the activity ID, which the pane pins to the current activity.
 */
function detailForm(locale: string, kind: string, submitLabel: string, fields: readonly DetailFormField[]): string {
  const controls = fields.map((field) => {
    const id = `detail-form-${kind}-${field.name}`;
    const label = `<span>${esc(field.label)}</span>`;
    const control = field.options
      ? `<select id="${id}" name="${esc(field.name)}"${field.required ? " required" : ""}>${field.required ? "" : `<option value="">${esc(t(locale, "None", "هیچ"))}</option>`}${field.options.map((option) => `<option value="${esc(option)}"${option === field.value ? " selected" : ""}>${esc(option)}</option>`).join("")}</select>`
      : `<input id="${id}" name="${esc(field.name)}" type="text" autocomplete="off"${field.required ? " required" : ""}${field.placeholder ? ` placeholder="${esc(field.placeholder)}"` : ""}${field.value !== undefined ? ` value="${esc(field.value)}"` : ""}>`;
    return `<label class="cp-detail-form-field${field.wide ? " is-wide" : ""}" for="${id}">${label}${control}</label>`;
  }).join("");
  return `<form class="cp-detail-form" data-details-form="${kind}" novalidate>
      <div class="cp-detail-form-grid">${controls}</div>
      <div class="cp-detail-form-actions">
        <button type="submit" class="cp-detail-action">${esc(submitLabel)}</button>
        <span class="cp-detail-form-message" data-details-form-message role="status"></span>
      </div>
    </form>`;
}

function udfDisplayValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  if (typeof value === "object") {
    const record = value as { value?: unknown; unit?: unknown };
    if (typeof record.value === "string" || typeof record.value === "number") {
      const unit = typeof record.unit === "string" ? record.unit : "";
      return `${String(record.value)} ${unit}`.trim();
    }
    return JSON.stringify(value);
  }
  return String(value);
}

function udfInputName(udfId: string): string {
  return `udf:${udfId}`;
}

const UDF_DURATION_UNITS = ["hour", "day", "week", "month", "year"] as const;

/** Splits a stored duration (`{value, unit}`) into the two editor fields. */
function udfDurationParts(value: unknown): { amount: string; unit: string } {
  if (value && typeof value === "object") {
    const record = value as { value?: unknown; unit?: unknown };
    const amount = record.value === undefined || record.value === null ? "" : String(record.value).trim();
    const unit = typeof record.unit === "string" && record.unit.trim() ? record.unit.trim() : "day";
    return { amount, unit };
  }
  if (typeof value === "number" || (typeof value === "string" && value.trim())) {
    return { amount: String(value).trim(), unit: "day" };
  }
  return { amount: "", unit: "day" };
}

/** Formats a stored ISO datetime for a `datetime-local` input in the viewer's zone. */
function udfDateTimeInputValue(value: unknown): string {
  if (typeof value !== "string" || !value.trim()) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "";
  const pad = (part: number): string => String(part).padStart(2, "0");
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}T${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`;
}

function udfValueInput(udf: P6UdfEditorMetadata | P6ActivityUdfValue, value: unknown): string {
  const name = udfInputName(udf.udf_id);
  const raw = udfDisplayValue(value);
  const attribute = `name="${esc(name)}" data-udf-value-input="${esc(udf.udf_id)}"`;
  if (udf.data_type === "enum" && udf.allowed_values?.length) {
    const options = udf.allowed_values.map((option) => `<option value="${esc(option)}"${option === raw ? " selected" : ""}>${esc(option)}</option>`).join("");
    return `<select ${attribute}>${udf.nullable ? `<option value="">—</option>` : ""}${options}</select>`;
  }
  if (udf.data_type === "boolean") {
    const options = [["", "—"], ["true", "true"], ["false", "false"]]
      .map(([option, label]) => `<option value="${option}"${option === raw.toLowerCase() ? " selected" : ""}>${label}</option>`)
      .join("");
    return `<select ${attribute}>${options}</select>`;
  }
  if (udf.data_type === "datetime") {
    const inputValue = udfDateTimeInputValue(value);
    return `<input type="datetime-local" ${attribute} value="${esc(inputValue)}"${udf.nullable ? "" : " required"}>`;
  }
  if (udf.data_type === "duration") {
    const duration = udfDurationParts(value);
    const unitName = `${name}.unit`;
    const units = UDF_DURATION_UNITS.includes(duration.unit as (typeof UDF_DURATION_UNITS)[number])
      ? UDF_DURATION_UNITS
      : [duration.unit, ...UDF_DURATION_UNITS];
    const options = units.map((unit) => `<option value="${esc(unit)}"${unit === duration.unit ? " selected" : ""}>${esc(unit)}</option>`).join("");
    return `<span class="cp-udf-duration"><input type="number" step="any" ${attribute} value="${esc(duration.amount)}"${udf.nullable ? "" : " required"} aria-label="${esc(udf.display_name)}"><select name="${esc(unitName)}" data-udf-duration-unit="${esc(udf.udf_id)}" aria-label="${esc(udf.display_name)} unit"${udf.nullable ? "" : " required"}>${options}</select></span>`;
  }
  const numeric = udf.data_type === "integer"
    || udf.data_type === "decimal"
    || udf.data_type === "double"
    || udf.data_type === "cost"
    || udf.data_type === "percentage";
  const type = udf.data_type === "date" ? "date" : numeric ? "number" : "text";
  const step = udf.data_type === "integer" ? ' step="1"' : numeric ? ' step="any"' : "";
  // A text UDF is where Help's "user defined fields (UDFs)" surface lives (ch. 12 printed p. 4,
  // corpus 24735-24737), so the field is marked for the right-click gesture in edit mode (24738-24739).
  const website = type === "text" ? " data-website-field" : "";
  return `<input type="${type}" ${attribute} value="${esc(raw)}"${step}${website}${udf.nullable ? "" : " required"}>`;
}

type UdfFormParse = { skip: true } | { error: string } | { value: unknown };

export function parseUdfFormValue(
  form: FormData,
  udf: P6UdfEditorMetadata | P6ActivityUdfValue,
  original: unknown,
): UdfFormParse {
  const raw = String(form.get(udfInputName(udf.udf_id)) ?? "").trim();
  if (!raw) {
    if (original === null || original === undefined || original === "") return { skip: true };
    if (udf.nullable) return { value: null };
    return { error: "VALUE_REQUIRED" };
  }
  switch (udf.data_type) {
    case "string":
      return { value: raw };
    case "enum":
      return udf.allowed_values?.includes(raw) ? { value: raw } : { error: "INVALID_ENUM_VALUE" };
    case "boolean":
      return raw === "true" || raw === "false" ? { value: raw === "true" } : { error: "INVALID_BOOLEAN_VALUE" };
    case "date":
      return /^\d{4}-\d{2}-\d{2}$/.test(raw) ? { value: raw } : { error: "INVALID_DATE_VALUE" };
    case "datetime": {
      if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(raw)) return { error: "INVALID_DATETIME_VALUE" };
      const parsed = new Date(raw);
      if (Number.isNaN(parsed.getTime())) return { error: "INVALID_DATETIME_VALUE" };
      return { value: parsed.toISOString() };
    }
    case "integer":
      return /^-?\d+$/.test(raw) ? { value: Number(raw) } : { error: "INVALID_INTEGER_VALUE" };
    case "decimal":
    case "double":
    case "cost":
    case "percentage":
      return /^-?\d+(\.\d+)?$/.test(raw) ? { value: raw } : { error: "INVALID_DECIMAL_VALUE" };
    case "duration": {
      if (!/^-?\d+(?:\.\d+)?$/.test(raw)) return { error: "INVALID_DURATION_VALUE" };
      const unit = String(form.get(`${udfInputName(udf.udf_id)}.unit`) ?? "").trim() || udf.unit || "day";
      if (!/^[A-Za-z][A-Za-z-]*$/.test(unit)) return { error: "INVALID_DURATION_UNIT" };
      return { value: { value: raw, unit } };
    }
    default:
      return { error: "UNSUPPORTED_TYPED_UDF_VALUE" };
  }
}

function udfValuesEqual(left: unknown, right: unknown): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

function lagText(value: string, unit: string): string {
  const suffix = unit === "working-hour" ? "h" : unit === "working-day" ? "d" : unit;
  return `${value} ${suffix}`.trim();
}

function relationshipRows(
  input: ActivityDetailsInput,
  tab: "predecessors" | "successors",
  rows: Array<{ id: string; recordRevision: number; other: WorkspaceActivityRow | undefined; type: string; lag: string; unit: string }>,
): string {
  const locale = input.locale;
  const projectId = input.state?.context.project_id ?? input.projectName;
  const wbsCode = (row: WorkspaceActivityRow | undefined): string => {
    if (!row) return "—";
    const node = input.state?.wbsNodes.find((item) => item.id === row.wbsId);
    return node?.localCode ?? cell(row, "wbs") ?? row.wbsId;
  };
  const values = (row: { id: string; recordRevision: number; other: WorkspaceActivityRow | undefined; type: string; lag: string; unit: string }): Record<string, string> => ({
    project: projectId || "—",
    wbs: wbsCode(row.other),
    activityId: row.other?.code ?? "—",
    activityName: row.other?.name ?? "—",
    type: row.type,
    lag: lagText(row.lag, row.unit),
    status: cell(row.other ?? null, "status", "activity_status") || "—",
    resource: cell(row.other ?? null, "primary_resource", "resource_name") || "—",
  });
  const visible = new Set(readDetailColumnVisibility(tab));
  const columns = DETAIL_TAB_COLUMNS[tab].filter((column) => visible.has(column.id));
  // Removal is the shell's own relationship command: the row names the link and
  // its stored revision, so the delete goes through the same confirmation and
  // the same `expected_revision` route the Gantt arrow menu and the Logic panel
  // use, and the workspace reloads afterwards.
  const removable = (row: { id: string; recordRevision: number }): boolean =>
    input.canWrite === true && Boolean(row.id) && Number.isSafeInteger(row.recordRevision) && row.recordRevision >= 1;
  const actionCell = (row: { id: string; recordRevision: number; other: WorkspaceActivityRow | undefined }): string => {
    const parts = [
      row.other ? `<button type="button" class="cp-detail-action" data-details-goto="${esc(row.other.id)}">${esc(t(locale, "Go To", "رفتن به"))}</button>` : "",
      removable(row) ? `<button type="button" class="cp-detail-action" data-relationship-delete="${esc(row.id)}" data-relationship-revision="${row.recordRevision}">${esc(t(locale, "Remove", "حذف"))}</button>` : "",
    ].filter(Boolean);
    return parts.length ? parts.join(" ") : "—";
  };
  const body = rows.length
    ? rows.map((row) => {
      const cells = values(row);
      return `<tr>
        ${columns.map((column) => `<td>${esc(cells[column.id] ?? "—")}</td>`).join("")}
        <td>${actionCell(row)}</td>
      </tr>`;
    }).join("")
    : `<tr><td colspan="${columns.length + 1}" class="cp-detail-none">${esc(t(locale, "No relationships are loaded for this activity.", "برای این فعالیت رابطه‌ای بارگذاری نشده است."))}</td></tr>`;
  const removeReason = input.canWrite !== true
    ? t(locale, "This details pane is read-only; the write service is not connected.", "این پنل فقط‌خواندنی است؛ سرویس نوشتن متصل نیست.")
    : rows.length
      ? t(locale, "Each relationship row above carries its own Remove, which asks before unlinking the dependency.", "هر سطر رابطه در بالا دکمهٔ حذف خود را دارد که پیش از قطع وابستگی تأیید می‌خواهد.")
      : t(locale, "No relationship is loaded for this activity, so there is nothing to remove.", "هیچ رابطه‌ای برای این فعالیت بارگذاری نشده است؛ چیزی برای حذف نیست.");
  return `<div class="cp-detail-table-wrap"><table class="cp-detail-table"><thead><tr>
    ${columns.map((column) => `<th>${esc(t(locale, ...industrySayArgs(column.en, column.fa)))}</th>`).join("")}
    <th>${esc(t(locale, "Action", "کنش"))}</th>
  </tr></thead><tbody>${body}</tbody></table></div>
  ${controlBar(locale, `${disabledControl(locale, t(locale, "Assign", "تخصیص"), t(locale, "Relationship editing is available from the Relationships view; this details pane is read-only.", "ویرایش روابط از نمای روابط در دسترس است؛ این پنل فقط‌خواندنی است."))}${disabledControl(locale, t(locale, "Remove", "حذف"), removeReason)}`)}`;
}

function isActivityTab(id: string): id is ActivityDetailsTabId {
  return ACTIVITY_DETAILS_TABS.some((tab) => tab.id === id);
}

/** Earlier builds stored the WPS & Docs tab as "documents". */
const LEGACY_ACTIVITY_TAB_IDS: Readonly<Record<string, ActivityDetailsTabId>> = { documents: "wps-docs" };

function normalizeActivityTabId(id: string): ActivityDetailsTabId | null {
  const mapped = LEGACY_ACTIVITY_TAB_IDS[id] ?? id;
  return isActivityTab(mapped) ? mapped : null;
}

export const ACTIVITY_DETAILS_VISIBLE_TABS_STORAGE_KEY = "cubi:activity-details-visible-tabs:v2";
/** Earlier builds kept their own display set under a v1 key. */
export const LEGACY_ACTIVITY_DETAILS_VISIBLE_TABS_KEY = "cubi:activity-details-visible-tabs:v1";

export function allActivityTabIds(): readonly ActivityDetailsTabId[] {
  return ACTIVITY_DETAILS_TABS.map((tab) => tab.id);
}

export function readActivityDetailsVisibleTabs(storage?: Storage): ActivityDetailsTabId[] {
  const fallback = [...allActivityTabIds()];
  try {
    const store = storage ?? window.localStorage;
    const raw = store.getItem(ACTIVITY_DETAILS_VISIBLE_TABS_STORAGE_KEY)
      ?? store.getItem(LEGACY_ACTIVITY_DETAILS_VISIBLE_TABS_KEY);
    if (!raw) return fallback;
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return fallback;
    const seen = new Set<ActivityDetailsTabId>();
    const ids = parsed
      .map((value) => (typeof value === "string" ? normalizeActivityTabId(value) : null))
      .filter((value): value is ActivityDetailsTabId => value !== null)
      .filter((value) => (seen.has(value) ? false : (seen.add(value), true)));
    return ids.length ? ids : fallback;
  } catch {
    return fallback;
  }
}

function writeActivityDetailsVisibleTabs(ids: readonly ActivityDetailsTabId[]): void {
  try {
    window.localStorage.setItem(ACTIVITY_DETAILS_VISIBLE_TABS_STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // Persisting the display set is a convenience, never a requirement.
  }
}

export function readActivityDetailsTab(storage?: Storage): ActivityDetailsTabId {
  try {
    const raw = (storage ?? window.localStorage).getItem(ACTIVITY_DETAILS_STORAGE_KEY);
    const normalized = raw ? normalizeActivityTabId(raw) : null;
    if (normalized) return normalized;
  } catch {
    // Storage can be unavailable in a sandboxed frame.
  }
  return "general";
}

function rememberTab(id: ActivityDetailsTabId): void {
  try {
    window.localStorage.setItem(ACTIVITY_DETAILS_STORAGE_KEY, id);
  } catch {
    // Persisting the tab is a convenience, never a requirement.
  }
}

function activityWbsLabel(input: ActivityDetailsInput, activity: WorkspaceActivityRow | null): string {
  if (!activity) return "";
  const node = input.state?.wbsNodes.find((item) => item.id === activity.wbsId);
  if (node) return `${node.localCode} — ${node.name}`;
  return cell(activity, "wbs") || activity.wbsId;
}

function constraintTypeLabel(locale: string, value: string): string {
  const label = CONSTRAINT_TYPE_LABELS[value as keyof typeof CONSTRAINT_TYPE_LABELS];
  return label ? t(locale, ...industrySayArgs(label.en, label.fa)) : value;
}

function storedConstraintsMarkup(
  locale: string,
  constraints: readonly ConstraintRecord[],
  canWrite: boolean,
): string {
  const rows = constraints.length
    ? `<div class="cp-detail-grid">${constraints.map((item) => `<div class="cp-detail-field" data-constraint-row data-constraint-id="${esc(item.constraintId)}" data-constraint-revision="${item.recordRevision}">
        <span class="cp-detail-label">${esc(constraintTypeLabel(locale, item.constraintType))}</span>
        <span class="cp-detail-value">${esc(item.constraintDate)} · r${item.recordRevision}${canWrite ? ` <button type="button" class="cp-detail-action" data-constraint-delete="${esc(item.constraintId)}" data-constraint-record-revision="${item.recordRevision}">${esc(t(locale, "Remove", "حذف"))}</button>` : ""}</span>
      </div>`).join("")}</div>`
    : empty(locale, t(locale, "No constraint is stored for this activity.", "هیچ محدودیتی برای این فعالیت ذخیره نشده است."));
  if (!canWrite) return rows;
  const options = CONSTRAINT_TYPES
    .map((value) => `<option value="${esc(value)}">${esc(constraintTypeLabel(locale, value))}</option>`)
    .join("");
  return `${rows}
    <form class="cp-detail-form" data-details-form="constraints" novalidate>
      <div class="cp-detail-form-grid">
        <label class="cp-detail-form-field" for="detail-form-constraints-type"><span>${esc(t(locale, "Constraint type", "نوع محدودیت"))}</span><select id="detail-form-constraints-type" name="constraintType" required>${options}</select></label>
        <label class="cp-detail-form-field" for="detail-form-constraints-date"><span>${esc(t(locale, "Constraint date", "تاریخ محدودیت"))}</span><input id="detail-form-constraints-date" name="constraintDate" type="date" required></label>
      </div>
      <div class="cp-detail-form-actions">
        <button type="submit" class="cp-detail-action">${esc(t(locale, "Add constraint", "افزودن محدودیت"))}</button>
        <span class="cp-detail-form-message" data-details-form-message role="status"></span>
      </div>
    </form>`;
}

/** Help's stable codes, said in the reader's language. The server rejects an invalid pair with the
 * same code, so a bypassed browser still gets a sentence rather than a bare identifier. */
const SUSPEND_RESUME_MESSAGES: Record<string, { en: string; fa: string }> = {
  [SUSPEND_RESUME_ERROR_CODES.resumeWithoutSuspend]: {
    en: "Enter a suspend date before a resume date.",
    fa: "پیش از تاریخ ازسرگیری باید تاریخ توقف را وارد کنید.",
  },
  [SUSPEND_RESUME_ERROR_CODES.actualStartRequired]: {
    en: "The activity must have an actual start date before you can enter a suspend date.",
    fa: "فعالیت باید پیش از وارد کردن تاریخ توقف، تاریخ شروع واقعی داشته باشد.",
  },
  [SUSPEND_RESUME_ERROR_CODES.notAfterActualStart]: {
    en: "The suspend date must be later than the actual start date.",
    fa: "تاریخ توقف باید بعد از تاریخ شروع واقعی باشد.",
  },
  [SUSPEND_RESUME_ERROR_CODES.notAfterSuspend]: {
    en: "The resume date must be later than the suspend date.",
    fa: "تاریخ ازسرگیری باید بعد از تاریخ توقف باشد.",
  },
  [SUSPEND_RESUME_ERROR_CODES.notBeforeActualFinish]: {
    en: "The resume date must be earlier than the actual finish date.",
    fa: "تاریخ ازسرگیری باید پیش از تاریخ پایان واقعی باشد.",
  },
  [SUSPEND_RESUME_ERROR_CODES.activityTypeNotAllowed]: {
    en: "Only Task Dependent and Resource Dependent activities can be suspended.",
    fa: "فقط فعالیت‌های وابسته به تکلیف و وابسته به منبع می‌توانند متوقف شوند.",
  },
};

function suspendResumeFailureText(locale: string, code: string): string {
  const known = SUSPEND_RESUME_MESSAGES[code];
  return known ? t(locale, ...industrySayArgs(known.en, known.fa)) : code;
}

function suspendResumeMarkup(
  locale: string,
  state: ActivityDetailsLoadState<SuspendResumeRecord>,
  canWrite: boolean,
  fallback: { suspend: string; resume: string },
): string {
  const record = state.status === "loaded" ? state.records[0] ?? null : null;
  const suspendValue = record ? record.suspendDate ?? "" : fallback.suspend;
  const resumeValue = record ? record.resumeDate ?? "" : fallback.resume;
  const notice = loadNotice(
    locale,
    state,
    t(locale, "Suspend and resume dates have not been read for this activity yet.", "تاریخ‌های توقف و ازسرگیری برای این فعالیت هنوز خوانده نشده‌اند."),
  );
  const rows = `<div class="cp-detail-grid">
    ${field(locale, t(locale, "Suspend", "توقف"), suspendValue)}
    ${field(locale, t(locale, "Resume", "ازسرگیری"), resumeValue)}
  </div>`;
  if (!canWrite) return `${notice ?? ""}${rows}`;
  if (!record) {
    return `${notice ?? ""}${rows}${disabledControl(
      locale,
      t(locale, "Suspend / resume", "توقف / ازسرگیری"),
      t(locale, "The stored dates must be read before they can be edited.", "پیش از ویرایش باید تاریخ‌های ذخیره‌شده خوانده شوند."),
    )}`;
  }
  const blocked = suspendResumeBlockReason(record, { suspendDate: suspendValue, resumeDate: resumeValue });
  const blockedNote = blocked
    ? `<p class="cp-detail-hint">${esc(t(locale, SUSPEND_RESUME_MESSAGES[blocked]?.en ?? blocked, SUSPEND_RESUME_MESSAGES[blocked]?.fa ?? blocked))}</p>`
    : "";
  return `${notice ?? ""}${rows}
    <form class="cp-detail-form" data-details-form="suspend-resume" novalidate>
      <div class="cp-detail-form-grid">
        <label class="cp-detail-form-field" for="detail-form-suspend-resume-suspend"><span>${esc(t(locale, "Suspend date", "تاریخ توقف"))}</span><input id="detail-form-suspend-resume-suspend" name="suspendDate" type="date" value="${esc(suspendValue)}"></label>
        <label class="cp-detail-form-field" for="detail-form-suspend-resume-resume"><span>${esc(t(locale, "Resume date", "تاریخ ازسرگیری"))}</span><input id="detail-form-suspend-resume-resume" name="resumeDate" type="date" value="${esc(resumeValue)}"></label>
      </div>
      <div class="cp-detail-form-actions">
        <button type="submit" class="cp-detail-action">${esc(t(locale, "Save suspend / resume", "ذخیرهٔ توقف / ازسرگیری"))}</button>
        <span class="cp-detail-form-message" data-details-form-message role="status"></span>
      </div>
    </form>
    ${blockedNote}
    <p class="cp-detail-hint">${esc(t(
      locale,
      "P6 suspends and resumes the activity at the beginning of the specified day. A resume date needs a suspend date, so clearing the suspend date means clearing the resume date with it.",
      "پی‌سیکس فعالیت را از آغاز همان روزِ مشخص‌شده متوقف و ازسرگیری می‌کند. تاریخ ازسرگیری به تاریخ توقف نیاز دارد، پس با پاک کردن تاریخ توقف باید تاریخ ازسرگیری هم پاک شود.",
    ))}</p>`;
}

/**
 * The Help codes this tab can hear back, said in the reader's language.
 *
 * The service refuses a notebook write with the question it failed - no such
 * topic, a topic switched off, a topic that was never marked for this view, a
 * row someone else edited - and printed p. 50 makes those three dictionary
 * answers three different repairs in Admin Categories. A bypassed browser still
 * gets a sentence, because the code arrives from the server either way.
 */
const NOTEBOOK_MESSAGES: Record<string, { en: string; fa: string }> = {
  NOTEBOOK_TOPIC_NOT_FOUND: {
    en: "That notebook topic is not defined. Add it in Admin > Categories > Notebook.",
    fa: "این موضوع دفترچه تعریف نشده است. در «مدیریت > دسته‌ها > دفترچه» آن را بیفزایید.",
  },
  NOTEBOOK_TOPIC_NOT_ACTIVE: {
    en: "That notebook topic is switched off, so no new entry may use it.",
    fa: "این موضوع دفترچه غیرفعال است، پس مدخل تازه‌ای نمی‌تواند از آن استفاده کند.",
  },
  NOTEBOOK_TOPIC_NOT_IN_VIEW: {
    en: "That notebook topic is not marked for the Activity view.",
    fa: "این موضوع دفترچه برای نمای فعالیت علامت‌گذاری نشده است.",
  },
  NOTEBOOK_NOTE_NOT_FOUND: {
    en: "That notebook entry is no longer in the project.",
    fa: "این مدخل دفترچه دیگر در پروژه نیست.",
  },
  NOTEBOOK_NOTE_REVISION_CONFLICT: {
    en: "Someone else changed this notebook entry. Reload the tab before editing it again.",
    fa: "کسی دیگر این مدخل دفترچه را تغییر داده است. پیش از ویرایش دوباره، زبانه را بازخوانی کنید.",
  },
  NOTEBOOK_NOTE_LIMIT_REACHED: {
    en: "This record has reached the number of notebook entries one request may hold.",
    fa: "این رکورد به سقف مدخل‌های دفترچه برای هر درخواست رسیده است.",
  },
  INVALID_NOTEBOOK_BODY: {
    en: "A notebook entry needs a description before it can be stored.",
    fa: "یک مدخل دفترچه پیش از ذخیره شدن به توضیح نیاز دارد.",
  },
  INVALID_NOTEBOOK_ENTITY_KIND: {
    en: "This kind of record has no notebook.",
    fa: "این نوع رکورد دفترچه ندارد.",
  },
  ADMIN_PERMISSION_DENIED: {
    en: "Your profile cannot write notebook entries on this project's records.",
    fa: "نمای شما نمی‌تواند در رکوردهای این پروژه مدخل دفترچه بنویسد.",
  },
};

/**
 * The security-profile option a notebook refusal cost, when the server named one.
 *
 * Empty for every refusal that carries no attribution, which is every surface except the notebook: the
 * field is additive on the wire, so a dialog that renders only `code` keeps rendering what it did.
 */
export function notebookRefusalPrivilege(details: unknown): string {
  if (typeof details !== "object" || details === null) return "";
  const privilege = (details as Record<string, unknown>).privilege;
  return typeof privilege === "string" && privilege.trim() ? privilege.trim() : "";
}

/**
 * The notebook tab's refusal copy, in the locale the workspace is painted in.
 *
 * ``privilege`` is what the write gate's refusal names for this subject: CUBI grants a notebook write
 * through the single project write permission, while Help's profile list prints a different option for
 * WBS, EPS and activity subjects (ch. 14 printed pp. 165-166, ADM-005d). Saying which option an
 * administrator would tick is the difference between a dead end and a repair, and it is the sentence
 * ``workspace-administration.ts:3877`` already uses for its own privilege. A refusal without one - every
 * other code, and every other surface - renders exactly the text this map held before.
 */
export function notebookFailureText(
  locale: string,
  code: string | null | undefined,
  privilege = "",
): string | null {
  if (!code) return null;
  const known = NOTEBOOK_MESSAGES[code];
  if (!known) return code;
  const namesOption = code === "ADMIN_PERMISSION_DENIED" && privilege !== "";
  const english = namesOption
    ? `${known.en} The security-profile option that covers it is ${privilege}.`
    : known.en;
  const persian = namesOption
    ? `${known.fa} گزینهٔ نمایهٔ امنیتی که همین را پوشش می‌دهد ${privilege} است.`
    : known.fa;
  return t(locale, ...industrySayArgs(english, persian));
}

/**
 * The Notebook tab, served from the project register (ADM-005b).
 *
 * G57535-02 ch. 14 printed p. 67 of 68 gives the tab its two columns - Notebook
 * Topic and Description - and its Add/Modify/Delete gestures; ch. 12 printed
 * p. 17 sets the topics up and printed p. 50 marks each one for the views it
 * belongs to. The row body carries both markers printed p. 4 asks for: `data-website-text` on the
 * stored read-only row, so the double-click gesture reaches a URL written in a colleague's note, and
 * `data-website-field` on the same row while it is being edited, because the printed sentence covers
 * "any text field in edit mode" and not only saved records (24735-24739, ADM-005c).
 *
 * Editing is a form over the whole grid, the same shape the UDF tab already uses:
 * every row carries its stored revision, and only the rows whose text actually
 * changed are sent. An emptied description is not a modification - printed
 * p. 67 removes an entry with Delete rather than blanking it.
 */
function notebookTabMarkup(
  input: ActivityDetailsInput,
  activity: WorkspaceActivityRow | null,
): string {
  const locale = input.locale;
  const notes = loadStateOf(input.data?.notes);
  const topics = loadStateOf(input.data?.notebookTopics);
  const editable = input.canWrite && Boolean(input.transport) && Boolean(input.state?.context) && Boolean(activity);
  const offered = topics.records.map((entry) => entry.entryId);
  const topicLabel = (code: string): string =>
    topics.records.find((entry) => entry.entryId === code)?.label || code;
  // A stored row whose topic has since been switched off, or unticked for this view, keeps its own
  // option. Without it the select would show another topic as if it were stored, and Modify - which
  // sends what the field says - would retag the entry on a click that looked like a save.
  const rowOptions = (selected: string): string[] =>
    (selected && !offered.includes(selected) ? [...offered, selected] : offered);
  const topicSelect = (name: string, selected: string): string => {
    const list = rowOptions(selected);
    return `<select name="${esc(name)}" aria-label="${esc(t(locale, "Notebook Topic", "موضوع دفترچه"))}">${
      list.length
        ? list
          .map((code) => `<option value="${esc(code)}"${code === selected ? " selected" : ""}>${esc(topicLabel(code))}</option>`)
          .join("")
        : `<option value="">${esc(t(locale, "No topic is marked for activities", "هیچ موضوعی برای فعالیت‌ها علامت‌گذاری نشده است"))}</option>`
    }</select>`;
  };
  const rows = notes.records
    .map((note) => `<tr data-notebook-row="${esc(note.noteId)}" data-notebook-revision="${note.revision}">
      <td>${editable ? topicSelect(`topic:${note.noteId}`, note.topicCode) : esc(topicLabel(note.topicCode))}</td>
      <td>${editable
      ? `<input name="${esc(`body:${note.noteId}`)}" type="text" value="${esc(note.body)}" aria-label="${esc(t(locale, "Description", "توضیحات"))}" data-website-field>`
      : `<span data-website-text>${esc(note.body)}</span>`}
        <small>${esc(note.author)} · ${esc(note.createdAt)} · r${note.revision}${note.updatedAt ? ` · ${esc(t(locale, "edited", "ویرایش‌شده"))}` : ""}</small>
        ${editable
      ? `<button type="button" class="cp-detail-action" data-notebook-delete="${esc(note.noteId)}" data-notebook-revision="${note.revision}">${esc(t(locale, "Delete", "حذف"))}</button>`
      : ""}</td>
    </tr>`)
    .join("");
  const grid = `<div class="cp-detail-table-wrap"><table class="cp-detail-table"><thead><tr>
      <th>${esc(t(locale, "Notebook Topic", "موضوع دفترچه"))}</th>
      <th>${esc(t(locale, "Description", "توضیحات"))}</th>
    </tr></thead><tbody>${rows || `<tr><td colspan="2" class="cp-detail-none">${esc(
      notes.status === "loaded"
        ? t(locale, "No notebook entries are stored for this activity.", "هیچ مدخل دفترچه‌ای برای این فعالیت ذخیره نشده است.")
        : t(locale, "No entry is listed before the register answers.", "هیچ مدخلی پیش از پاسخ دفتر ثبت‌شده فهرست نمی‌شود."),
    )}</td></tr>`}</tbody></table></div>`;
  const browserLocal = input.state?.context && activity
    ? listWorkspaceEntityComments({
      projectId: input.state.context.project_id,
      entityKind: "activity",
      entityId: activity.id,
    })
    : [];
  const addForm = offered.length
    ? detailForm(locale, "notebook", t(locale, "Add", "افزودن"), [
      { name: "topicCode", label: t(locale, "Notebook Topic", "موضوع دفترچه"), required: true, options: offered },
      {
        name: "body",
        label: t(locale, "Description", "توضیحات"),
        required: true,
        wide: true,
        placeholder: t(locale, "Note for this activity", "یادداشت این فعالیت"),
      },
    ])
    : `<p class="cp-detail-hint">${esc(t(
      locale,
      "Admin > Categories > Notebook has no topic marked for the Activity view, so Add has nothing to offer. Printed p. 50 is where a topic is ticked for this view.",
      "در «مدیریت > دسته‌ها > دفترچه» هیچ موضوعی برای نمای فعالیت علامت‌گذاری نشده است، افزودن چیزی برای پیشنهاد ندارد. صفحهٔ ۵۰ جایی است که یک موضوع برای این نما تیک می‌خورد.",
    ))}</p>`;
  return `${loadNotice(
    locale,
    notes,
    t(locale, "Select an activity to read its notebook.", "برای خواندن دفترچه یک فعالیت را انتخاب کنید."),
  ) ?? ""}
    ${editable
    ? `<form class="cp-detail-form" data-details-form="notebook-modify" novalidate>${grid}
      <div class="cp-detail-form-actions">
        <button type="submit" class="cp-detail-action">${esc(t(locale, "Modify", "ویرایش"))}</button>
        <span class="cp-detail-form-message" data-details-form-message role="status"></span>
      </div>
    </form>`
    : grid}
    ${editable ? addForm : ""}
    ${controlBar(locale, [
      disabledControl(
        locale,
        t(locale, "Copy", "کپی"),
        t(locale, "A selected notebook row is copied from the grid's own command.", "یک سطر انتخابی دفترچه از فرمان خودِ جدول کپی می‌شود."),
      ),
      disabledControl(
        locale,
        t(locale, "Print", "چاپ"),
        t(locale, "No notebook topic is selected.", "هیچ موضوع دفترچه‌ای انتخاب نشده است."),
      ),
      reloadControl(locale, "notebook"),
    ].join(""))}
    <p class="cp-detail-hint">${esc(t(
      locale,
      "The rows above are project records: each carries the name that wrote it, a revision and an audit entry, and every colleague who opens this activity reads the same list. Notes added from the Comments rail stay in this browser only; they are listed underneath rather than mixed into the register.",
      "سطرهای بالا رکورد پروژه‌اند: هر یک نام نویسنده، ویرایش و یک مدخل ممیزی را نگه می‌دارند و هر همکاری که این فعالیت را باز کند همان فهرست را می‌خواند. یادداشت‌های افزوده‌شده از نوار یادداشت‌ها فقط در همین مرورگر می‌مانند و به‌جای آمیختن با دفتر، در پایین فهرست می‌شوند.",
    ))}</p>
    ${browserLocal.length
    ? `<h3>${esc(t(locale, "Browser-local notes", "یادداشت‌های محلی مرورگر"))}</h3><div class="cp-detail-notes">${browserLocal
      .map(
        (entry) => `<article class="cp-detail-note" data-detail-note="${esc(entry.id)}">
          <header><strong>${esc(entry.author)}</strong><time datetime="${esc(entry.createdAt)}">${esc(entry.createdAt)}</time></header>
          <p data-website-text>${esc(entry.body)}</p>
          ${entry.parentId ? `<small>${esc(t(locale, "Reply", "پاسخ"))}</small>` : ""}
        </article>`,
      )
      .join("")}</div>`
    : ""}`;
}

function activityTabBody(tab: ActivityDetailsTabId, input: ActivityDetailsInput): string {
  const { locale, selectedActivityId, activities, relationships, projectName, dataDate, state } = input;
  const activity = activities.find((row) => row.id === selectedActivityId) ?? null;
  const byId = new Map(activities.map((row) => [row.id, row]));
  const predecessors = relationships
    .filter((link) => link.successorId === selectedActivityId)
    .map((link) => ({ id: link.id, recordRevision: link.recordRevision, other: byId.get(link.predecessorId), type: link.type, lag: link.lagValue, unit: link.lagUnit }));
  const successors = relationships
    .filter((link) => link.predecessorId === selectedActivityId)
    .map((link) => ({ id: link.id, recordRevision: link.recordRevision, other: byId.get(link.successorId), type: link.type, lag: link.lagValue, unit: link.lagUnit }));
  const item = (...keys: string[]): string => cell(activity, ...keys);
  const projectId = state?.context.project_id ?? projectName;
  const wbsLabel = activityWbsLabel(input, activity);
  const dataDateValue = dataDate === "—" ? "" : dataDate;
  const gantt = activity?.gantt;
  const notWritable = t(locale, "This details pane is read-only; the write service is not connected.", "این پنل فقط‌خواندنی است؛ سرویس نوشتن متصل نیست.");

  switch (tab) {
    case "general":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Activity Type", "نوع فعالیت"), item("activity_type", "type"))}
        ${field(locale, t(locale, "Duration Type", "نوع مدت"), item("duration_type"))}
        ${field(locale, t(locale, "Cost Account", "حساب هزینه"), item("cost_account_id"))}
        ${field(locale, t(locale, "% Complete Type", "نوع درصد پیشرفت"), item("percent_complete_type", "progress_basis"))}
        ${field(locale, t(locale, "Activity Calendar", "تقویم فعالیت"), item("calendar_id", "calendar_name", "calendar"))}
        ${field(locale, t(locale, "WBS", "ساختار شکست"), wbsLabel)}
        ${field(locale, t(locale, "Responsible Manager", "مدیر مسئول"), item("responsible_manager"))}
        ${field(locale, t(locale, "Primary Resource", "منبع اصلی"), item("primary_resource", "resource_name"))}
        ${field(locale, t(locale, "Data date", "تاریخ داده"), dataDateValue)}
        ${field(locale, t(locale, "Description", "توضیحات"), item("description"))}
      </div>
      <p class="cp-detail-hint">${esc(t(locale, "Fields the project read model does not return are marked as not available; they are never filled with estimated values.", "فیلدهایی که مدل خواندن پروژه برنمی‌گرداند «در دسترس نیست» نمایش داده می‌شوند و هرگز با مقدار برآوردی پر نمی‌شوند."))}</p>`;
    case "status": {
      const started = item("started") || (item("actual_start") ? t(locale, "Yes", "بله") : "");
      const finished = item("finished") || (item("actual_finish") ? t(locale, "Yes", "بله") : "");
      const constraintsState = loadStateOf(input.data?.constraints);
      const suspendState = loadStateOf(input.data?.suspendResume);
      const storedConstraints = constraintsState.records
        .filter((constraint) => constraint.activityId === activity?.id)
        .sort((left, right) => left.constraintType.localeCompare(right.constraintType));
      const constraintsNotice = loadNotice(
        locale,
        constraintsState,
        t(locale, "Constraints have not been read for this activity yet.", "محدودیت‌ها هنوز برای این فعالیت خوانده نشده‌اند."),
      );
      return `${section(t(locale, "Duration", "مدت"), `<div class="cp-detail-grid">
          ${field(locale, t(locale, "Original or Planned", "اصلی یا برنامه‌ای"), item("planned_duration", "original_duration"))}
          ${field(locale, t(locale, "Actual", "واقعی"), item("actual_duration"))}
          ${field(locale, t(locale, "Remaining", "باقی‌مانده"), item("remaining_duration"))}
          ${field(locale, t(locale, "At Complete", "در پایان"), item("at_complete_duration", "at_completion_duration"))}
          ${field(locale, t(locale, "Total Float", "شناوری کل"), item("total_float"))}
          ${field(locale, t(locale, "Free Float", "شناوری آزاد"), item("free_float"))}
        </div>`)}
        ${section(t(locale, "Status", "وضعیت"), `<div class="cp-detail-grid">
          ${field(locale, t(locale, "Started", "شروع‌شده"), started)}
          ${field(locale, t(locale, "Actual Start", "شروع واقعی"), item("actual_start", "start_date"))}
          ${field(locale, t(locale, "Finished", "پایان‌یافته"), finished)}
          ${field(locale, t(locale, "Actual Finish", "پایان واقعی"), item("actual_finish", "finish_date"))}
          ${field(locale, t(locale, "Exp Finish", "پایان مورد انتظار"), item("expected_finish"))}
          ${field(locale, t(locale, "Percent Complete", "درصد پیشرفت"), item("percent_complete", "progress", "duration_percent_complete"))}
          ${field(locale, t(locale, "Physical % Complete", "درصد پیشرفت فیزیکی"), item("physical_percent_complete"))}
          ${field(locale, t(locale, "Units % Complete", "درصد پیشرفت واحدها"), item("units_percent_complete"))}
        </div>
        ${suspendResumeMarkup(
          locale,
          suspendState,
          input.canWrite === true && activity !== null,
          { suspend: item("suspend_date", "suspend"), resume: item("resume_date", "resume") },
        )}`)}
        ${section(t(locale, "Constraints", "محدودیت‌ها"), `${constraintsNotice ?? storedConstraintsMarkup(locale, storedConstraints, input.canWrite === true && activity !== null)}`)}
        ${section(t(locale, "Units and Costs", "واحدها و هزینه‌ها"), `<div class="cp-detail-grid">
          ${field(locale, t(locale, ...industrySayArgs("Budgeted or Planned", "بودجه‌ای یا برنامه‌ای")), item("budgeted_units", "planned_units", "budgeted_labor_units"))}
          ${field(locale, t(locale, "Actual", "واقعی"), item("actual_units", "actual_labor_units"))}
          ${field(locale, t(locale, "Remaining", "باقی‌مانده"), item("remaining_units", "remaining_labor_units"))}
          ${field(locale, t(locale, "At Complete", "در پایان"), item("at_complete_units", "at_completion_units"))}
        </div>`)}
        <p class="cp-detail-hint">${esc(t(locale, "A constraint is a scheduling input persisted through the constraint API. Early/late dates, float, criticality and diagnostics are calculated by the scheduling core and are never derived in this pane. Saving a constraint does not change stored dates until the schedule is published and run again.", "محدودیت یک ورودی زمان‌بندی است که از طریق API محدودیت ذخیره می‌شود. تاریخ‌های زودترین/دیرترین، شناوری، بحرانی‌بودن و تشخیص‌ها توسط هستهٔ زمان‌بندی محاسبه می‌شوند و هرگز در این پنل استنتاج نمی‌شوند. ذخیرهٔ محدودیت تا انتشار و اجرای دوبارهٔ زمان‌بندی، تاریخ‌های ذخیره‌شده را تغییر نمی‌دهد."))}</p>`;
    }
    case "resources": {
      const data = loadStateOf(input.data?.assignments);
      const formats = input.formats ?? DEFAULT_FORMATS;
      const rows = data.records
        .filter((record) => record.activityId === activity?.id)
        .map((record) => [
          record.resourceId,
          record.roleId ?? "—",
          formatAssignedRate(record, formats) ?? "—",
          record.units ?? "—",
          record.actualUnits ?? "—",
          record.remainingUnits ?? "—",
          record.plannedCost === null
            ? "—"
            : formatCostValue(record.plannedCost, formats) ?? record.plannedCost,
        ]);
      const table = data.status === "loaded"
        ? gridTable(locale,
          [t(locale, "Resource", "منبع"), t(locale, "Role", "نقش"), t(locale, "Units/Time", "واحد در زمان"), t(locale, ...industrySayArgs("Budgeted Units", "واحد بودجه‌ای")), t(locale, "Actual Units", "واحد واقعی"), t(locale, "Remaining Units", "واحد باقی‌مانده"), t(locale, "Cost", "هزینه")],
          rows,
          t(locale, "No resource assignments are stored for this activity.", "هیچ تخصیص منبعی برای این فعالیت ذخیره نشده است."))
        : loadNotice(locale, data, t(locale, "Resource assignments have not been read for this activity yet.", "تخصیص‌های منبع هنوز برای این فعالیت خوانده نشده‌اند."));
      return `${table}
        ${input.canWrite && activity
          ? detailForm(locale, "resources", t(locale, "Add assignment", "افزودن تخصیص"), [
            { name: "resourceId", label: t(locale, "Resource ID", "شناسهٔ منبع"), required: true },
            { name: "roleId", label: t(locale, "Role ID", "شناسهٔ نقش") },
            { name: "units", label: t(locale, ...industrySayArgs("Budgeted units", "واحد بودجه‌ای")), placeholder: "0" },
            { name: "unitsPerTime", label: t(locale, "Units/Time", "واحد در زمان"), placeholder: "8" },
            { name: "unitsPerTimePeriod", label: t(locale, "Time Basis", "مبنای زمان"), options: [...TIME_UNITS] },
            { name: "hoursPerUnitsTimePeriod", label: t(locale, "Hours per Time Period", "ساعت در هر دوره"), placeholder: "8" },
            { name: "plannedCost", label: t(locale, ...industrySayArgs("Planned cost", "هزینهٔ برنامه‌ای")), placeholder: "0" },
            { name: "currency", label: t(locale, "Currency", "ارز"), placeholder: "USD" },
            { name: "note", label: t(locale, "Note", "یادداشت"), wide: true },
          ])
          : controlBar(locale, [
            disabledControl(locale, t(locale, "Add Resource", "افزودن منبع"), notWritable),
            disabledControl(locale, t(locale, "Add Role", "افزودن نقش"), notWritable),
            disabledControl(locale, t(locale, "Assign By Role", "تخصیص بر اساس نقش"), notWritable),
            disabledControl(locale, t(locale, "Remove", "حذف"), notWritable),
          ].join(""))}
        ${controlBar(locale, reloadControl(locale, "resources"))}
        <label class="cp-detail-check"><input type="checkbox" disabled> ${esc(t(locale, "Drive activity dates by default", "تعیین پیش‌فرض تاریخ فعالیت"))}</label>
        <label class="cp-detail-check"><input type="checkbox" disabled> ${esc(t(locale, "Resources can be assigned to the same activity more than once", "منابع می‌توانند بیش از یک بار به همین فعالیت تخصیص یابند"))}</label>
        <p class="cp-detail-hint">${esc(t(locale, "Assignments are read from the project resource service and filtered by activity ID. The editor records a new assignment for this activity and reloads the authoritative list; it does not edit existing assignments or respect by role here.", "تخصیص‌ها از سرویس منابع پروژه خوانده و بر اساس شناسهٔ فعالیت فیلتر می‌شوند. ویرایشگر یک تخصیص جدید برای این فعالیت ثبت می‌کند و فهرست مرجع را دوباره بارگذاری می‌کند؛ تخصیص‌های موجود یا تخصیص بر اساس نقش را ویرایش نمی‌کند."))}</p>`;
    }
    case "predecessors":
      return relationshipRows(input, "predecessors", predecessors);
    case "successors":
      return relationshipRows(input, "successors", successors);
    case "codes": {
      const data = loadStateOf(input.data?.codes);
      const dictionary = loadStateOf(input.data?.codeDictionary);
      const display = (input.formats ?? DEFAULT_FORMATS).codeDisplay;
      const rows = data.records.map((record) => [
        record.codeName,
        codeCellText(record, display),
      ]);
      // Help p.145 removes the code that is assigned to this activity, so the
      // control names the exact pair it deletes instead of acting on a selection
      // the table does not keep.
      const removals = input.canWrite && data.records.length
        ? `<div class="cp-detail-form-actions" data-details-code-removals>${data.records.map((record) => {
          const key = `${record.codeId}::${record.valueId}`;
          return `<button type="button" class="cp-detail-action" data-code-delete="${esc(key)}">${esc(t(locale, "Remove", "حذف"))}: ${esc(`${record.codeName} — ${codeCellText(record, display)}`)}</button>`;
        }).join("")}</div>`
        : "";
      const choices = dictionary.records
        .flatMap((code) => code.values.map((value) => ({
          key: `${code.codeId}::${value.valueId}`,
          label: `${code.name} — ${value.value}${value.description ? ` (${value.description})` : ""}`,
        })))
        .map((choice) => `<option value="${esc(choice.key)}">${esc(choice.label)}</option>`)
        .join("");
      const notice = loadNotice(locale, data, t(locale, "Activity codes have not been read from the project service yet.", "کدهای فعالیت هنوز از سرویس پروژه خوانده نشده‌اند."));
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Activity ID", "شناسهٔ فعالیت"), activity?.code ?? activity?.id ?? "")}
        ${field(locale, t(locale, "WBS code", "کد WBS"), wbsLabel)}
        ${field(locale, t(locale, "Project code", "کد پروژه"), projectId)}
      </div>
      ${gridTable(locale,
        [
          t(locale, "Activity Code", "کد فعالیت"),
          display === "description"
            ? t(locale, "Code Description", "توضیح کد")
            : t(locale, "Code Value", "مقدار کد"),
        ],
        rows,
        t(locale, "This activity has no code value assigned in the project dictionary.", "هیچ مقدار کدی برای این فعالیت در فرهنگ واژگان کد تخصیص نیافته است."))}
      ${notice ?? ""}
      ${removals}
      ${input.canWrite
        ? `<form class="cp-detail-form" data-details-form="code-definition" novalidate>
          <div class="cp-detail-form-grid">
            <label class="cp-detail-form-field"><span>${esc(t(locale, "Code ID", "شناسهٔ کد"))}</span>
              <input name="codeId" required autocomplete="off" placeholder="DISCIPLINE">
            </label>
            <label class="cp-detail-form-field"><span>${esc(t(locale, "Code name", "نام کد"))}</span>
              <input name="codeName" required autocomplete="off" placeholder="Discipline">
            </label>
            <label class="cp-detail-form-field"><span>${esc(t(locale, "First value ID", "شناسهٔ نخستین مقدار"))}</span>
              <input name="valueId" required autocomplete="off" placeholder="CW">
            </label>
            <label class="cp-detail-form-field"><span>${esc(t(locale, "First value", "نخستین مقدار"))}</span>
              <input name="value" required autocomplete="off" placeholder="CW">
            </label>
            <label class="cp-detail-form-field is-wide"><span>${esc(t(locale, "Value description (optional)", "توضیح مقدار (اختیاری)"))}</span>
              <input name="valueDescription" autocomplete="off" placeholder="${esc(t(locale, "Civil works", "کارهای عمرانی"))}">
            </label>
          </div>
          <div class="cp-detail-form-actions">
            <button type="submit" class="cp-detail-action">${esc(t(locale, "Define code", "تعریف کد"))}</button>
            <span class="cp-detail-form-message" data-details-form-message role="status"></span>
          </div>
        </form>`
        : ""}
      ${input.canWrite && dictionary.records.length
        ? `<form class="cp-detail-form" data-details-form="codes" novalidate>
          <div class="cp-detail-form-grid">
            <label class="cp-detail-form-field is-wide"><span>${esc(t(locale, "Assign code value", "تخصیص مقدار کد"))}</span>
              <select name="codeValue" required><option value="">${esc(t(locale, "Choose a code value", "انتخاب مقدار کد"))}</option>${choices}</select>
            </label>
          </div>
          <div class="cp-detail-form-actions">
            <button type="submit" class="cp-detail-action">${esc(t(locale, "Assign", "تخصیص"))}</button>
            <span class="cp-detail-form-message" data-details-form-message role="status"></span>
          </div>
        </form>`
        : controlBar(locale, [
          disabledControl(locale,
            t(locale, "Assign", "تخصیص"),
            !input.canWrite
              ? notWritable
              : t(locale, "The project has no code definitions to assign.", "پروژه هیچ تعریف کدی برای تخصیص ندارد.")),
          disabledControl(locale, t(locale, "Remove", "حذف"), !input.canWrite
            ? notWritable
            : t(locale, "Assign a code value first; removal is offered on the rows this activity already carries.", "ابتدا یک مقدار کد تخصیص دهید؛ حذف روی سطرهایی پیشنهاد می‌شود که این فعالیت همین حالا دارد.")),
        ].join(""))}
      ${controlBar(locale, [reloadControl(locale, "codes")].join(""))}
      <p class="cp-detail-hint">${esc(t(
        locale,
        "Rows come from the project code dictionary and its activity assignments. The value column prints the stored value or its description according to Edit > User Preferences > Application; the codes themselves are project data, not a display list.",
        "سطرها از فرهنگ واژگان کد پروژه و تخصیص‌های فعالیتی آن خوانده می‌شوند. ستون مقدار، value یا توضیح آن را طبق Edit > User Preferences > Application نمایش می‌دهد؛ خودِ کدها دادهٔ پروژه‌اند، نه یک فهرست نمایشی.",
      ))}</p>`;
    }
    case "notebook":
      return notebookTabMarkup(input, activity);
    case "steps": {
      const data = loadStateOf(input.data?.steps);
      const visible = new Set(readDetailColumnVisibility("steps"));
      const columns = DETAIL_TAB_COLUMNS.steps.filter((column) => visible.has(column.id));
      const stepValue = (step: ActivityStepRecord): Record<string, string> => ({
        sequence: String(step.sequence),
        name: step.description,
        weight: step.weight ?? "—",
        start: step.startDate ?? "—",
        finish: step.finishDate ?? "—",
        udfs: Object.entries(step.udfValues).map(([key, value]) => `${key}=${value}`).join(", ") || "—",
      });
      const rows = data.records
        .filter((step) => step.activityId === activity?.id)
        .map((step) => {
          const cells = stepValue(step);
          return columns.map((column) => cells[column.id] ?? "—");
        });
      const table = data.status === "loaded"
        ? gridTable(locale,
          columns.map((column) => t(locale, ...industrySayArgs(column.en, column.fa))),
          rows,
          t(locale, "No steps are stored for this activity.", "هیچ گامی برای این فعالیت ذخیره نشده است."))
        : loadNotice(locale, data, t(locale, "Activity steps have not been read yet.", "گام‌های فعالیت هنوز خوانده نشده‌اند."));
      return `${table}
        ${controlBar(locale, [
          disabledControl(locale, t(locale, "Add", "افزودن"), notWritable),
          disabledControl(locale, t(locale, "Add from template", "افزودن از قالب"), notWritable),
          disabledControl(locale, t(locale, "Delete", "حذف"), t(locale, "No step is selected.", "هیچ گامی انتخاب نشده است.")),
          disabledControl(locale, t(locale, "Modify", "ویرایش"), t(locale, "No step is selected.", "هیچ گامی انتخاب نشده است.")),
          reloadControl(locale, "steps"),
        ].join(""))}
        <p class="cp-detail-hint">${esc(t(locale, "Steps are read from the project service in stored sequence order. The step record does not store completion percentage, so that column is not shown rather than invented.", "گام‌ها به ترتیب ذخیره‌شده از سرویس پروژه خوانده می‌شوند. رکورد گام درصد تکمیل را ذخیره نمی‌کند؛ بنابراین آن ستون نمایش داده نمی‌شود و از خود ساخته نمی‌شود."))}</p>`;
    }
    case "wps-docs": {
      const links = new Set([activity?.id, activity?.code].filter((value): value is string => Boolean(value)));
      const live = input.data?.documents;
      const liveNotice = live && live.status !== "loaded"
        ? loadNotice(locale, live, t(locale, "Project documents have not been read yet.", "اسناد پروژه هنوز خوانده نشده‌اند."))
        : null;
      const source: readonly (DocumentRecord | WorkspaceDocument)[] =
        live?.status === "loaded" ? live.records : (state?.documents ?? []);
      const docs = source.filter((document) => document.linkedEntityRefs.some((ref) => links.has(ref)));
      // Help pp.318, 813: select the work product or document in the WPs & Docs
      // tab, then click Details to display its fields. Rows carry their index so
      // the Details command opens the matching block without re-reading data.
      const headers = [t(locale, "Title", "عنوان"), t(locale, "Status Code", "کد وضعیت"), t(locale, "Type", "نوع"), t(locale, "Revision", "ویرایش")];
      const body = docs.length
        ? docs.map((document, index) => `<tr data-wps-doc-row data-wps-doc-index="${index}" tabindex="0" role="button" aria-selected="false">
            <td>${esc(document.title)}</td>
            <td>${esc(document.status)}</td>
            <td>${esc(document.resourceType)}</td>
            <td>${esc(`R${document.revision}`)}</td>
          </tr>`).join("")
        : `<tr><td colspan="${headers.length}" class="cp-detail-none">${esc(t(locale, "No project document is linked to this activity. Project documents are managed on the Documents page.", "هیچ سند پروژه‌ای به این فعالیت پیوند ندارد. اسناد پروژه در صفحهٔ اسناد مدیریت می‌شوند."))}</td></tr>`;
      const table = `<div class="cp-detail-table-wrap"><table class="cp-detail-table"><thead><tr>${headers.map((header) => `<th>${esc(header)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`;
      const details = docs.map((document, index) => `<details class="cp-detail-document" data-wps-doc-detail="${index}"><summary>${esc(document.title)}</summary><div class="cp-detail-grid">
          ${field(locale, t(locale, "Document ID", "شناسهٔ سند"), document.documentId)}
          ${field(locale, t(locale, "Type", "نوع"), document.resourceType)}
          ${field(locale, t(locale, "Status", "وضعیت"), document.status)}
          ${field(locale, t(locale, "Revision", "ویرایش"), `R${document.revision}`)}
          ${field(locale, t(locale, "Content hash", "هش محتوا"), document.contentHash)}
        </div></details>`).join("");
      return `${liveNotice ?? ""}
        ${table}
        ${details}
        <p class="cp-detail-hint">${esc(t(locale, "Uploading, downloading and verifying file bytes happen on the Documents page; this tab shows the same authoritative linked records.", "بارگذاری، دانلود و تأیید بایت‌های فایل در صفحهٔ اسناد انجام می‌شود؛ این زبانه همان رکوردهای پیوندشدهٔ مرجع را نشان می‌دهد."))}</p>
        ${controlBar(locale, [
          `<button type="button" class="cp-detail-action" data-wps-doc-details disabled title="${esc(t(locale, "Select a work product or document first.", "ابتدا یک محصول کاری یا سند انتخاب کنید."))}">${esc(t(locale, "Details", "جزئیات"))}</button>`,
          disabledControl(locale, t(locale, "Assign", "تخصیص"), notWritable),
          disabledControl(locale, t(locale, "Remove", "حذف"), notWritable),
        ].join(""))}`;
    }
    case "expenses": {
      const data = loadStateOf(input.data?.expenses);
      const visible = new Set(readDetailColumnVisibility("expenses"));
      const columns = DETAIL_TAB_COLUMNS.expenses.filter((column) => visible.has(column.id));
      const expenseValue = (record: ExpenseRecord): Record<string, string> => ({
        name: record.name,
        costAccount: record.costAccountId ?? "—",
        category: record.category,
        accrual: record.accrualType ?? "—",
        planned: record.plannedCost ?? "—",
        actual: record.actualCost ?? "—",
        remaining: record.remainingCost ?? "—",
        atCompletion: record.atCompletionCost ?? "—",
        vendor: record.vendor ?? "—",
        autoCompute: record.autoComputeActuals ? t(locale, "Yes", "بله") : "—",
      });
      const rows = data.records
        .filter((record) => !record.activityId || record.activityId === activity?.id)
        .map((record) => {
          const cells = expenseValue(record);
          return columns.map((column) => cells[column.id] ?? "—");
        });
      const table = data.status === "loaded"
        ? gridTable(locale,
          columns.map((column) => t(locale, ...industrySayArgs(column.en, column.fa))),
          rows,
          t(locale, "No expense records are stored for this activity.", "هیچ رکورد هزینه‌ای برای این فعالیت ذخیره نشده است."))
        : loadNotice(locale, data, t(locale, "Activity expenses have not been read yet.", "هزینه‌های فعالیت هنوز خوانده نشده‌اند."));
      return `${table}
      ${input.canWrite && activity
        ? detailForm(locale, "expenses", t(locale, "Add expense", "افزودن هزینه"), [
          { name: "name", label: t(locale, "Expense item", "قلم هزینه"), required: true },
          { name: "category", label: t(locale, "Category", "دسته"), required: true, value: "other", options: EXPENSE_CATEGORIES },
          { name: "currency", label: t(locale, "Currency", "ارز"), required: true, value: "USD" },
          { name: "plannedCost", label: t(locale, ...industrySayArgs("Planned cost", "هزینهٔ برنامه‌ای")), placeholder: "0" },
          { name: "note", label: t(locale, "Note", "یادداشت"), wide: true },
          { name: "vendor", label: t(locale, "Vendor", "فروشنده") },
        ])
        : controlBar(locale, [
          disabledControl(locale, t(locale, "Add", "افزودن"), notWritable),
          disabledControl(locale, t(locale, "Delete", "حذف"), t(locale, "No expense is selected.", "هیچ هزینه‌ای انتخاب نشده است.")),
        ].join(""))}
      ${controlBar(locale, reloadControl(locale, "expenses"))}
      <p class="cp-detail-hint">${esc(t(locale, "Expenses are read from the cost service with an activity filter. The editor records a new expense tied to this activity and reloads the authoritative list. Remaining cost falls back to planned minus actual and at-completion cost is their sum, both published by the cost service; a remaining cost you enter stays your override.", "هزینه‌ها از سرویس هزینه با فیلتر فعالیت خوانده می‌شوند. ویرایشگر یک هزینهٔ جدید مرتبط با این فعالیت ثبت می‌کند و فهرست مرجع را دوباره بارگذاری می‌کند. هزینه باقی‌مانده از تفاوت مبلغ برنامه‌ای و واقعی ساخته می‌شود و هزینه پایان کار مجموع همان دو است؛ اگر خودتان باقی‌مانده را وارد کنید، همان مقدار نگه داشته می‌شود."))}</p>`;
    }
    case "summary": {
      const costRow = (label: string, prefix: string): string[] => [
        label,
        cell(activity, `${prefix}_budgeted_cost`, `budgeted_${prefix}_cost`),
        cell(activity, `${prefix}_actual_cost`, `actual_${prefix}_cost`),
        cell(activity, `${prefix}_remaining_cost`, `remaining_${prefix}_cost`),
        cell(activity, `${prefix}_percent_complete`),
        cell(activity, `${prefix}_at_completion_cost`, `at_completion_${prefix}_cost`),
        cell(activity, `${prefix}_variance`, `complete_${prefix}_variance`),
      ];
      const unitRow = (label: string, prefix: string): string[] => [
        label,
        cell(activity, `${prefix}_budgeted_units`, `budgeted_${prefix}_units`),
        cell(activity, `${prefix}_actual_units`, `actual_${prefix}_units`),
        cell(activity, `${prefix}_remaining_units`, `remaining_${prefix}_units`),
        cell(activity, `${prefix}_percent_complete`),
        cell(activity, `${prefix}_at_completion_units`, `at_completion_${prefix}_units`),
        cell(activity, `${prefix}_variance`),
      ];
      const blank = (value: string): string => value || "—";
      const costRows = ["labor", "nonlabor", "material", "expenses", "total"].map((prefix) => costRow(prefix[0].toUpperCase() + prefix.slice(1), prefix).map(blank));
      const unitRows = ["labor", "nonlabor", "material", "duration"].map((prefix) => unitRow(prefix[0].toUpperCase() + prefix.slice(1), prefix).map(blank));
      const dateRow = (label: string, startKeys: string[], finishKeys: string[]): string[] => [
        label,
        cell(activity, ...startKeys) || "—",
        cell(activity, ...finishKeys) || "—",
      ];
      const dateRows = [
        dateRow(t(locale, "Current", "جاری"), ["start", "early_start", "start_date"], ["finish", "early_finish", "finish_date"]),
        dateRow(t(locale, "Original or Planned", "اصلی یا برنامه‌ای"), ["planned_start", "original_start"], ["planned_finish", "original_finish"]),
        dateRow(t(locale, "Actual", "واقعی"), ["actual_start"], ["actual_finish"]),
        dateRow(t(locale, "Remaining", "باقی‌مانده"), ["remaining_start"], ["remaining_finish"]),
        dateRow(t(locale, "Early", "زودترین"), ["early_start"], ["early_finish"]),
        dateRow(t(locale, "Late", "دیرترین"), ["late_start"], ["late_finish"]),
        dateRow(t(locale, "Baseline", "مبنا"), ["baseline_start"], ["baseline_finish"]),
      ];
      const headers = [t(locale, "Value", "مقدار"), t(locale, ...industrySayArgs("Budgeted or Planned", "بودجه‌ای یا برنامه‌ای")), t(locale, "Actual", "واقعی"), t(locale, "Remaining", "باقی‌مانده"), t(locale, "% Complete", "درصد پیشرفت"), t(locale, "At Completion", "در پایان"), t(locale, "Complete Variance", "واریانس پایان")];
      const viewButton = (id: "units" | "cost" | "dates", label: string): string =>
        `<button type="button" class="cp-detail-action${id === "dates" ? " is-active" : ""}" data-summary-view="${id}" aria-pressed="${id === "dates" ? "true" : "false"}">${esc(label)}</button>`;
      return `<div class="cp-detail-actions" role="group" aria-label="${esc(t(locale, "Summary display", "نمایش خلاصه"))}">
          ${viewButton("units", t(locale, "Display Units", "نمایش واحدها"))}
          ${viewButton("cost", t(locale, "Display Cost", "نمایش هزینه"))}
          ${viewButton("dates", t(locale, "Display Dates", "نمایش تاریخ‌ها"))}
        </div>
        <section class="cp-detail-section" data-summary-panel="units" hidden>
          ${gridTable(locale, headers, unitRows, t(locale, "No unit summaries are returned for this activity.", "هیچ خلاصهٔ واحدی برای این فعالیت برگردانده نشده است."))}
        </section>
        <section class="cp-detail-section" data-summary-panel="cost" hidden>
          ${gridTable(locale, headers, costRows, t(locale, "No cost summaries are returned for this activity.", "هیچ خلاصهٔ هزینه‌ای برای این فعالیت برگردانده نشده است."))}
        </section>
        <section class="cp-detail-section" data-summary-panel="dates">
          ${gridTable(locale, [t(locale, "Date type", "نوع تاریخ"), t(locale, "Start", "شروع"), t(locale, "Finish", "پایان")], dateRows, t(locale, "No dates are returned for this activity.", "هیچ تاریخی برای این فعالیت برگردانده نشده است."))}
        </section>
        <p class="cp-detail-hint">${esc(t(locale, "Unit and cost summaries are calculated by the shared core; missing values stay empty instead of being estimated.", "خلاصهٔ واحدها و هزینه‌ها توسط هستهٔ مشترک محاسبه می‌شود؛ مقادیر ناموجود به‌جای برآورد خالی می‌مانند."))}</p>`;
    }
    case "relationships":
      return `${section(t(locale, "Predecessors", "پیش‌نیازها"), relationshipRows(input, "predecessors", predecessors))}
        ${section(t(locale, "Successors", "پس‌نیازها"), relationshipRows(input, "successors", successors))}
        ${gantt ? `<div class="cp-detail-grid">${field(locale, t(locale, "Gantt start", "شروع گانت"), gantt.start)}${field(locale, t(locale, "Gantt finish", "پایان گانت"), gantt.finish)}${field(locale, t(locale, "Gantt progress", "پیشرفت گانت"), `${gantt.progressPercent}%`)}</div>` : ""}`;
    case "issues": {
      const data = loadStateOf(input.data?.issues);
      const rows = data.records
        .filter((issue) => issue.activityId === activity?.id)
        .map((issue) => [
          issue.issueId,
          issue.title,
          issue.issueType,
          issue.priority,
          issue.status,
          issue.owner,
          issue.updatedAt,
        ]);
      const table = data.status === "loaded"
        ? gridTable(locale,
          [t(locale, "Issue ID", "شناسه مسئله"), t(locale, "Title", "عنوان"), t(locale, "Category", "دسته‌بندی"), t(locale, "Severity", "شدت"), t(locale, "Status", "وضعیت"), t(locale, "Reported by", "گزارش‌دهنده"), t(locale, "Updated", "آخرین به‌روزرسانی")],
          rows,
          t(locale, "No issue records are linked to this activity.", "هیچ رکورد مسئله‌ای به این فعالیت پیوند ندارد."))
        : loadNotice(locale, data, t(locale, "Issue records have not been read for this activity yet.", "رکوردهای مسئله هنوز برای این فعالیت خوانده نشده‌اند."));
      return `${table}
        ${input.canWrite && activity
          ? detailForm(locale, "issues", t(locale, "Add issue", "افزودن مسئله"), [
            { name: "title", label: t(locale, "Title", "عنوان"), required: true, wide: true },
            { name: "description", label: t(locale, "Description", "توضیحات"), wide: true },
            { name: "issueType", label: t(locale, "Issue type", "نوع مسئله"), required: true, value: "other", options: ISSUE_TYPES },
            { name: "status", label: t(locale, "Status", "وضعیت"), required: true, value: "open", options: ISSUE_STATUSES },
            { name: "priority", label: t(locale, "Priority", "اولویت"), required: true, value: "normal", options: ISSUE_PRIORITIES },
            { name: "owner", label: t(locale, "Owner", "مالک"), required: true },
            { name: "dateIdentified", label: t(locale, "Date identified", "تاریخ شناسایی"), required: true, value: new Date().toISOString().slice(0, 10) },
            { name: "dueDate", label: t(locale, "Due date", "تاریخ سررسید"), placeholder: "YYYY-MM-DD" },
          ])
          : controlBar(locale, [
            disabledControl(locale, t(locale, "Assign", "تخصیص"), notWritable),
            disabledControl(locale, t(locale, "Remove", "حذف"), t(locale, "Issue links are edited in the Issues window.", "پیوندهای مسئله در پنجرهٔ مسائل ویرایش می‌شوند.")),
          ].join(""))}
        ${controlBar(locale, reloadControl(locale, "issues"))}
        <p class="cp-detail-hint">${esc(t(locale, "Issues are project records with their own revision. Only issues whose stored activity reference equals this activity are listed. The editor creates an issue already linked to this activity and reloads the authoritative list.", "مسائل رکوردهای پروژه با ویرایش مستقل هستند. فقط مسائلی فهرست می‌شوند که ارجاع فعالیت ذخیره‌شدهٔ آن‌ها با این فعالیت برابر است. ویرایشگر مسئله‌ای را از پیش مرتبط با این فعالیت ایجاد و فهرست مرجع را دوباره بارگذاری می‌کند."))}</p>`;
    }
    case "risks": {
      const data = loadStateOf(input.data?.risks);
      const rows = data.records.map((risk) => [
        risk.riskId,
        risk.title,
        risk.category,
        risk.status,
        risk.exposureLevel,
        risk.responseStrategy,
        risk.owner,
        risk.dateIdentified,
      ]);
      const table = data.status === "loaded"
        ? gridTable(locale,
          [t(locale, "Risk ID", "شناسهٔ ریسک"), t(locale, "Risk Name", "نام ریسک"), t(locale, "Risk Category", "دستهٔ ریسک"), t(locale, "Risk Status", "وضعیت ریسک"), t(locale, "Exposure", "مواجهه"), t(locale, "Response", "پاسخ"), t(locale, "Risk Owner", "مالک ریسک"), t(locale, "Identified On", "تاریخ شناسایی")],
          rows,
          t(locale, "No project risk records are stored for this project.", "هیچ رکورد ریسک پروژه‌ای برای این پروژه ذخیره نشده است."))
        : loadNotice(locale, data, t(locale, "Risk records have not been read yet.", "رکوردهای ریسک هنوز خوانده نشده‌اند."));
      return `<p class="cp-detail-hint">${esc(t(locale, "Risk records in this workspace do not store an activity reference, so the project risk register is shown without claiming that any risk is linked to this activity.", "رکوردهای ریسک در این محیط کار ارجاع فعالیت ذخیره نمی‌کنند؛ بنابراین فهرست ریسک پروژه بدون ادعای پیوند به این فعالیت نمایش داده می‌شود."))}</p>
        ${table}
        ${controlBar(locale, [
          disabledControl(locale, t(locale, "Assign", "تخصیص"), t(locale, "Risks are managed in the Risks window; this register is read-only.", "ریسک‌ها در پنجرهٔ ریسک‌ها مدیریت می‌شوند؛ این فهرست فقط‌خواندنی است.")),
          disabledControl(locale, t(locale, "Remove", "حذف"), t(locale, "No risk is selected.", "هیچ ریسکی انتخاب نشده است.")),
          reloadControl(locale, "risks"),
        ].join(""))}`;
    }
    case "udfs": {
      const data = loadStateOf(input.data?.udfs);
      const values = loadStateOf(input.data?.udfValues);
      const records: readonly (P6UdfEditorMetadata | P6ActivityUdfValue)[] = values.status === "loaded"
        ? values.records
        : data.records.filter((udf) => udf.subject_area.toLowerCase() === "activity");
      const valueOf = (udf: P6UdfEditorMetadata | P6ActivityUdfValue): unknown => {
        if ("value" in udf) return udf.value;
        return cell(activity, udf.udf_id, `udf.${udf.udf_id}`, `activity.${udf.udf_id}`);
      };
      const editable = input.canWrite === true
        && values.status === "loaded"
        && records.some((udf) => udf.writable);
      if (records.length && editable) {
        const rows = records.map((udf) => `<tr data-udf-value-row="${esc(udf.udf_id)}">
          <td>${esc(udf.display_name)}</td>
          <td>${esc(udf.data_type)}</td>
          <td>${udf.writable ? udfValueInput(udf, valueOf(udf)) : `<span data-website-text>${esc(udfDisplayValue(valueOf(udf))) || "—"}</span>`}</td>
        </tr>`).join("");
        return `<form class="cp-detail-form" data-details-form="udf-values" novalidate>
          <div class="cp-detail-table-wrap"><table class="cp-detail-table" data-udf-value-table>
            <thead><tr>
              <th>${esc(t(locale, "User Defined Field", "فیلد سفارشی"))}</th>
              <th>${esc(t(locale, "Data Type", "نوع داده"))}</th>
              <th>${esc(t(locale, "Value", "مقدار"))}</th>
            </tr></thead>
            <tbody>${rows}</tbody>
          </table></div>
          <div class="cp-detail-form-actions">
            <button type="submit" class="cp-detail-action">${esc(t(locale, "Save values", "ذخیره مقادیر"))}</button>
            ${reloadControl(locale, "udfs")}
            <span class="cp-detail-form-message" data-details-form-message role="status"></span>
          </div>
        </form>
        <p class="cp-detail-hint">${esc(t(locale, "Values are stored per activity at the current project revision. A blank value clears the field only when the definition is nullable; otherwise the stored value is kept.", "مقادیر برای هر فعالیت در ویرایش فعلی پروژه ذخیره می‌شوند. مقدار خالی تنها زمانی فیلد را پاک می‌کند که تعریف آن اجازه دهد؛ در غیر این صورت مقدار ذخیره‌شده حفظ می‌شود."))}</p>`;
      }
      const rows = records.length
        ? records.map((udf) => [
          udf.display_name,
          udf.data_type,
          udfDisplayValue(valueOf(udf)) || "—",
        ])
        : Object.entries(activity?.cells ?? {})
          .filter(([key]) => /(^|[._])udf([._]|$)/i.test(key))
          .map(([key, value]) => [key.replace(/^activity\./, ""), typeof value, String(value)]);
      const table = data.status === "loaded" || data.status === "idle"
        ? gridTable(locale,
          [t(locale, "User Defined Field", "فیلد سفارشی"), t(locale, "Data Type", "نوع داده"), t(locale, "Value", "مقدار")],
          rows,
          t(locale, "No activity user-defined fields are defined by the project registry.", "هیچ فیلد سفارشی فعالیتی توسط رجیستری پروژه تعریف نشده است."))
        : loadNotice(locale, data, t(locale, "User-defined field metadata has not been read yet.", "فرادادهٔ فیلدهای سفارشی هنوز خوانده نشده است."));
      const valueNotice = values.status === "error"
        ? `<p class="cp-detail-error" role="alert">${esc(t(locale, "Stored UDF values could not be read: ", "مقادیر ذخیره‌شدهٔ فیلدهای سفارشی خوانده نشد: "))}${esc(values.errorCode ?? "UNKNOWN")}</p>`
        : values.status === "unauthorized"
          ? `<p class="cp-detail-error" role="alert" data-details-unauthorized>${esc(t(locale, "You do not have permission to view the stored UDF values in this project.", "شما اجازهٔ مشاهدهٔ مقادیر ذخیره‌شدهٔ فیلدهای سفارشی را در این پروژه ندارید."))}</p>`
          : "";
      return `${table}
        ${valueNotice}
        ${controlBar(locale, [
          disabledControl(locale, t(locale, "Customize User Defined Fields", "تنظیم فیلدهای سفارشی"), notWritable),
          reloadControl(locale, "udfs"),
        ].join(""))}
        <p class="cp-detail-hint">${esc(t(locale, "Field names and data types come from the project UDF registry; values come from the selected activity projection. No field is inferred from its key shape.", "نام و نوع دادهٔ فیلدها از رجیستری UDF پروژه و مقادیر از نمای فعالیت انتخاب‌شده می‌آیند. هیچ فیلدی از شکل کلید آن حدس زده نمی‌شود."))}</p>`;
    }
    case "update-history": {
      const data = loadStateOf(input.data?.history);
      const rows = data.records.map((event) => [
        event.recordedAt,
        event.actorUserId,
        `R${event.fromRecordRevision} → R${event.toRecordRevision}`,
        event.changes.map((change) => `${change.field}: ${change.before ?? "—"} → ${change.after ?? "—"}`).join("; ") || "—",
        event.outOfSequence ? t(locale, "Out of sequence", "خارج از توالی") : "—",
      ]);
      const table = data.status === "loaded"
        ? gridTable(locale,
          [t(locale, "Recorded", "زمان ثبت"), t(locale, "Actor", "کاربر"), t(locale, "Record revision", "ویرایش رکورد"), t(locale, "Changes", "تغییرات"), t(locale, "Sequence review", "بازبینی توالی")],
          rows,
          t(locale, "No progress update history is stored for this activity.", "هیچ تاریخچهٔ به‌روزرسانی پیشرفتی برای این فعالیت ذخیره نشده است."))
        : loadNotice(locale, data, t(locale, "Progress update history has not been read yet.", "تاریخچهٔ به‌روزرسانی پیشرفت هنوز خوانده نشده است."));
      return `${table}
        ${controlBar(locale, reloadControl(locale, "update-history"))}
        <p class="cp-detail-hint">${esc(t(locale, "History events are append-only records written by the authoritative progress service. This pane never synthesises an entry.", "رویدادهای تاریخچه رکوردهای فقط‌افزودنی هستند که سرویس مرجع پیشرفت می‌نویسد. این پنل هرگز سابقه‌ای نمی‌سازد."))}</p>`;
    }
    case "calendar":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Activity calendar", "تقویم فعالیت"), item("calendar_id", "calendar_name", "calendar"))}
        ${field(locale, t(locale, "Project calendar", "تقویم پروژه"), state?.calendarMode === "jalali" ? t(locale, "Jalali display", "نمایش شمسی") : t(locale, "Gregorian display", "نمایش میلادی"))}
        ${field(locale, t(locale, "Data date", "تاریخ داده"), dataDateValue)}
      </div>
      <p class="cp-detail-hint">${esc(t(locale, "Calendar is a CUBI addition. It follows the sixteen Version 26 activity-details tabs and does not replace any of them. The project read model does not return activity calendar assignments yet.", "تقویم یک افزودهٔ CUBI است. پس از شانزده زبانهٔ جزئیات فعالیت نسخهٔ ۲۶ قرار دارد و جایگزین هیچ‌یک نمی‌شود. مدل خواندن پروژه هنوز تخصیص تقویم فعالیت را برنمی‌گرداند."))}</p>`;
    default:
      return "";
  }
}

function stateCounts(state: WorkspaceState): string {
  const locale = state.locale;
  return `<div class="cp-detail-grid">
    ${field(locale, t(locale, "WBS elements", "عناصر WBS"), String(state.wbsNodes.length))}
    ${field(locale, t(locale, "Activities", "فعالیت‌ها"), String(state.activities.length))}
    ${field(locale, t(locale, "Relationships", "روابط"), String(state.relationships.length))}
    ${field(locale, t(locale, "Documents", "اسناد"), String(state.documents.length))}
  </div>`;
}

function projectTabBody(tab: string, input: ActivityDetailsInput, state: WorkspaceState): string {
  const locale = input.locale;
  switch (tab) {
    case "general":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Project ID", "شناسهٔ پروژه"), state.context.project_id)}
        ${field(locale, t(locale, "Project name", "نام پروژه"), "")}
        ${field(locale, t(locale, "Business Domain", "حوزه کسب‌وکار"), "")}
        ${field(locale, t(locale, "Portfolio", "سبد پروژه"), "")}
        ${field(locale, t(locale, "Responsible manager", "مدیر مسئول"), "")}
        ${field(locale, t(locale, "Project owner", "مالک پروژه"), "")}
        ${field(locale, t(locale, "Project status", "وضعیت پروژه"), "")}
        ${field(locale, t(locale, "Project priority", "اولویت پروژه"), "")}
        ${field(locale, t(locale, "Project type", "نوع پروژه"), "")}
        ${field(locale, t(locale, "Location", "موقعیت"), "")}
        ${field(locale, t(locale, "Currency", "واحد پول"), "")}
        ${field(locale, t(locale, "Time zone", "منطقه زمانی"), "")}
        ${field(locale, t(locale, "Revision", "ویرایش"), `R${state.context.revision}`)}
      </div>
      <p class="cp-detail-hint">${esc(t(locale, "Only values supplied by the project service are displayed. Missing project metadata is not inferred.", "فقط مقادیری نمایش داده می‌شوند که سرویس پروژه ارائه کرده است. اطلاعات مفقود پروژه حدس زده نمی‌شود."))}</p>
      <button type="button" class="cp-p6-module-button" data-project-settings>${esc(t(locale, "Edit project properties", "ویرایش مشخصات پروژه"))}</button>
      ${stateCounts(state)}`;
    case "dates":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Planned start", "شروع برنامه‌ای"), "")}
        ${field(locale, t(locale, "Planned finish", "پایان برنامه‌ای"), "")}
        ${field(locale, t(locale, "Actual start", "شروع واقعی"), "")}
        ${field(locale, t(locale, "Actual finish", "پایان واقعی"), "")}
        ${field(locale, t(locale, "Anticipated start", "شروع مورد انتظار"), "")}
        ${field(locale, t(locale, "Anticipated finish", "پایان مورد انتظار"), "")}
        ${field(locale, t(locale, "Must finish by", "الزام پایان تا"), "")}
        ${field(locale, t(locale, "Data date", "تاریخ داده"), input.dataDate === "—" ? "" : input.dataDate)}
        ${field(locale, t(locale, "Scheduled start", "شروع زمان‌بندی‌شده"), "")}
        ${field(locale, t(locale, "Scheduled finish", "پایان زمان‌بندی‌شده"), "")}
        ${field(locale, t(locale, "Baseline start", "شروع مبنا"), "")}
        ${field(locale, t(locale, "Baseline finish", "پایان مبنا"), "")}
        ${field(locale, t(locale, "Date display calendar", "تقویم نمایش تاریخ"), state.calendarMode === "jalali" ? t(locale, "Jalali", "شمسی") : t(locale, "Gregorian", "میلادی"))}
      </div>
      <p class="cp-detail-hint">${esc(t(locale, "Only the date display preference and Data Date context are currently available here. Project date facts require the project and scheduling read models.", "در حال حاضر فقط ترجیح نمایش تاریخ و زمینه تاریخ داده در دسترس است. تاریخ‌های پروژه به مدل‌های خواندن پروژه و زمان‌بندی نیاز دارند."))}</p>`
    case "settings":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Scheduling mode", "حالت زمان‌بندی"), "")}
        ${field(locale, t(locale, "Duration calculation basis", "مبنای محاسبه مدت"), "")}
        ${field(locale, t(locale, "Project calendar", "تقویم پروژه"), "")}
        ${field(locale, t(locale, "Lag calendar", "تقویم وقفه"), "")}
        ${field(locale, t(locale, "Constraint policy", "سیاست محدودیت‌ها"), "")}
        ${field(locale, t(locale, "Critical activity definition", "تعریف فعالیت بحرانی"), "")}
        ${field(locale, t(locale, "Total Float threshold", "آستانه شناوری کل"), "")}
        ${field(locale, t(locale, "Out-of-sequence progress policy", "سیاست پیشرفت خارج از توالی"), "")}
        ${field(locale, t(locale, "Actual-date handling", "نحوه مدیریت تاریخ واقعی"), "")}
        ${field(locale, t(locale, "Resource leveling policy", "سیاست تسطیح منابع"), "")}
        ${field(locale, t(locale, "Fiscal year start", "شروع سال مالی"), "")}
        ${field(locale, t(locale, "Currency", "واحد پول"), "")}
        ${field(locale, t(locale, "Date and number formats", "قالب تاریخ و اعداد"), "")}
      </div>
      <p class="cp-detail-hint">${esc(t(locale, "Project scheduling and financial settings are not yet exposed by a complete project-settings contract. These values are intentionally not inferred from the current workspace display preferences.", "تنظیمات زمان‌بندی و مالی پروژه هنوز از طریق قرارداد کامل تنظیمات پروژه ارائه نشده‌اند. این مقادیر عمداً از ترجیحات نمایشی محیط کار حدس زده نمی‌شوند."))}</p>
      <button type="button" class="cp-p6-module-button" data-project-settings>${esc(t(locale, "Edit supported project properties", "ویرایش مشخصات پشتیبانی‌شده پروژه"))}</button>`
    case "defaults":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Default activity type", "نوع پیش‌فرض فعالیت"), "")}
        ${field(locale, t(locale, "Default duration type", "نوع پیش‌فرض مدت"), "")}
        ${field(locale, t(locale, "Default percent complete type", "نوع پیش‌فرض درصد پیشرفت"), "")}
        ${field(locale, t(locale, "Default activity calendar", "تقویم پیش‌فرض فعالیت"), "")}
        ${field(locale, t(locale, "Default cost account", "حساب هزینه پیش‌فرض"), "")}
        ${field(locale, t(locale, "Default activity priority", "اولویت پیش‌فرض فعالیت"), "")}
        ${field(locale, t(locale, "Default WBS", "WBS پیش‌فرض"), "")}
        ${field(locale, t(locale, "Activity ID prefix", "پیشوند شناسه فعالیت"), "")}
        ${field(locale, t(locale, "Activity ID start number", "شماره شروع شناسه فعالیت"), "")}
        ${field(locale, t(locale, "Activity ID increment", "افزایش شناسه فعالیت"), "")}
        ${field(locale, t(locale, "Automatic Activity ID", "تولید خودکار شناسه فعالیت"), "")}
        ${field(locale, t(locale, "Default rate type", "نوع نرخ پیش‌فرض"), "")}
        ${field(locale, t(locale, "Default resource calendar", "تقویم پیش‌فرض منبع"), "")}
        ${field(locale, t(locale, "WBS code separator", "جداکننده کد WBS"), "")}
      </div>
      <p class="cp-detail-hint">${esc(t(locale, "These project defaults are catalogued for the final design, but are not yet persisted by the current project metadata API. They remain read-only until a versioned settings contract is available.", "این پیش‌فرض‌های پروژه در طراحی نهایی تعریف شده‌اند، اما هنوز توسط API فراداده پروژه ذخیره نمی‌شوند. تا زمان ارائه قرارداد نسخه‌بندی‌شده تنظیمات، فقط‌خواندنی باقی می‌مانند."))}</p>`
    case "calculations":
      return `<p class="cp-detail-empty">${esc(t(locale, "Scheduling, float and cost calculations are performed by the authoritative core. Open Schedule (F9) to run them; this pane never recomputes values.", "زمان‌بندی، شناوری و محاسبات هزینه توسط هستهٔ مرجع انجام می‌شوند. برای اجرا، زمان‌بندی (F9) را باز کنید؛ این پنل هرگز مقادیر را بازمحاسبه نمی‌کند."))}</p>
        ${stateCounts(state)}`;
    case "notebook":
      return `<p class="cp-detail-empty">${esc(t(locale, "Notebook entries are not stored by the workspace read model. Browser-local notes are available from the Comments rail.", "مدخل‌های دفترچه توسط مدل خواندن محیط کار ذخیره نمی‌شوند. یادداشت‌های محلی از نوار یادداشت‌ها در دسترس است."))}</p>`;
    case "udfs":
      return empty(locale, t(locale, "No project user-defined fields are returned.", "هیچ فیلد سفارشی پروژه‌ای برگردانده نشده است."));
    case "budget-log":
    case "spending-plan":
    case "budget-summary":
    case "funding":
      return empty(locale, t(locale, "No budget or funding records are returned by the workspace read model.", "هیچ رکورد بودجه یا تأمین مالی توسط مدل خواندن محیط کار برگردانده نشده است."));
    case "baselines":
      return empty(locale, t(locale, "No project baseline records are returned by the current workspace read model.", "مدل خواندن فعلی محیط کار هیچ رکورد مبنای پروژه‌ای برنمی‌گرداند."));
    case "documents":
      return documentTabBody("general", locale, state);
    case "history":
      return empty(locale, t(locale, "Project audit history is not exposed by the current workspace read model.", "تاریخچه ممیزی پروژه در مدل خواندن فعلی محیط کار ارائه نشده است."));
    case "resources":
      return empty(locale, t(locale, "No project resource master is returned by the workspace read model.", "هیچ فهرست مرجع منبع پروژه‌ای توسط مدل خواندن محیط کار برگردانده نشده است."));
    case "codes":
      return `<div class="cp-detail-grid">${field(locale, t(locale, "Project ID", "شناسهٔ پروژه"), state.context.project_id)}${field(locale, t(locale, "Revision", "ویرایش"), `R${state.context.revision}`)}</div>`;
    default:
      return "";
  }
}

function wbsTabBody(tab: string, input: ActivityDetailsInput, state: WorkspaceState, node: WorkspaceWbsNode): string {
  const locale = input.locale;
  const parent = state.wbsNodes.find((item) => item.id === node.parentWbsId);
  const level = (() => {
    let depth = 1;
    let cursor: WorkspaceWbsNode | undefined = node;
    const seen = new Set<string>();
    while (cursor?.parentWbsId && !seen.has(cursor.id)) {
      seen.add(cursor.id);
      depth += 1;
      cursor = state.wbsNodes.find((item) => item.id === cursor?.parentWbsId);
    }
    return depth;
  })();
  const activityCount = state.activities.filter((activity) => activity.wbsId === node.id).length;
  switch (tab) {
    case "general":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "WBS code", "کد WBS"), node.localCode)}
        ${field(locale, t(locale, "WBS name", "نام WBS"), node.name)}
        ${field(locale, t(locale, "Parent", "والد"), parent ? `${parent.localCode} — ${parent.name}` : t(locale, "Project root", "ریشهٔ پروژه"))}
        ${field(locale, t(locale, "Level", "سطح"), String(level))}
        ${field(locale, t(locale, "Sequence", "ترتیب"), String(node.sequenceNumber))}
        ${field(locale, t(locale, "Record revision", "ویرایش رکورد"), `R${node.recordRevision}`)}
        ${field(locale, t(locale, "Activities", "فعالیت‌ها"), String(activityCount))}
      </div>`;
    case "documents":
      return empty(locale, t(locale, "No documents are linked to this WBS element in the project read model.", "هیچ سندی در مدل خواندن پروژه به این عنصر WBS پیوند ندارد."));
    case "notebook":
      return `<p class="cp-detail-empty">${esc(t(locale, "Notebook entries are not stored by the workspace read model. Use the Comments rail for browser-local notes on this WBS element.", "مدخل‌های دفترچه توسط مدل خواندن محیط کار ذخیره نمی‌شوند. برای یادداشت‌های محلی این عنصر WBS از نوار یادداشت‌ها استفاده کنید."))}</p>`;
    case "milestones":
      return empty(locale, t(locale, "No WBS milestones are returned for this element.", "هیچ نقطهٔ عطفی برای این عنصر برگردانده نشده است."));
    default:
      return empty(locale, t(locale, "No budget, earned-value or custom-field facts are returned for this WBS element.", "هیچ واقعیت بودجه، ارزش کسب‌شده یا فیلد سفارشی برای این عنصر WBS برگردانده نشده است."));
  }
}

function resourceTabBody(tab: string, locale: string): string {
  if (tab === "roles") return empty(locale, t(locale, "No resource roles are returned by the workspace read model.", "هیچ نقش منبعی توسط مدل خواندن محیط کار برگردانده نشده است."));
  if (tab === "codes") return empty(locale, t(locale, "No resource codes are returned by the workspace read model.", "هیچ کد منبعی توسط مدل خواندن محیط کار برگردانده نشده است."));
  if (tab === "notebook") return empty(locale, t(locale, "Resource notes are browser-local and available from the Comments rail.", "یادداشت‌های منبع محلی هستند و از نوار یادداشت‌ها در دسترس‌اند."));
  return `<div class="cp-detail-grid">
    ${field(locale, t(locale, "Resource ID", "شناسهٔ منبع"), "")}
    ${field(locale, t(locale, "Resource name", "نام منبع"), "")}
    ${field(locale, t(locale, "Resource type", "نوع منبع"), "")}
    ${field(locale, t(locale, "Calendar", "تقویم"), "")}
    ${field(locale, t(locale, "Maximum units", "حداکثر واحد"), "")}
    ${field(locale, t(locale, "Effective dates", "تاریخ‌های اعتبار"), "")}
  </div>
  <p class="cp-detail-hint">${esc(t(locale, "The workspace read model does not include resource master data. Capacity values are read from the project service when available.", "مدل خواندن محیط کار دادهٔ مرجع منبع را شامل نمی‌شود. مقادیر ظرفیت در صورت وجود از سرویس پروژه خوانده می‌شوند."))}</p>`;
}

function documentTabBody(tab: string, locale: string, state: WorkspaceState): string {
  if (!state.documents.length) return empty(locale, t(locale, "No project documents have been recorded yet.", "هنوز سندی برای این پروژه ثبت نشده است."));
  if (tab === "notebook") return empty(locale, t(locale, "Document notes are not stored by the workspace read model.", "یادداشت‌های سند توسط مدل خواندن محیط کار ذخیره نمی‌شوند."));
  return `<table class="cp-detail-table"><thead><tr>
      <th>${esc(t(locale, "Document", "سند"))}</th>
      <th>${esc(t(locale, "Title", "عنوان"))}</th>
      <th>${esc(t(locale, "Resource", "منبع"))}</th>
      <th>${esc(t(locale, "Status", "وضعیت"))}</th>
      <th>${esc(t(locale, "Revision", "ویرایش"))}</th>
    </tr></thead><tbody>
    ${state.documents.map((document) => `<tr><td>${esc(document.documentId)}</td><td>${esc(document.title)}</td><td>${esc(document.resourceType)}</td><td>${esc(document.status)}</td><td>R${document.revision}</td></tr>`).join("")}
  </tbody></table>`;
}

function countGrid(locale: string, counts: Array<[string, number]>): string {
  return `<div class="cp-detail-grid">${counts.map(([label, value]) => field(locale, label, String(value))).join("")}</div>`;
}

function entityTabBody(tab: string, input: ActivityDetailsInput, state: WorkspaceState): string {
  const locale = input.locale;
  switch (state.activeMenu) {
    case "project":
      return projectTabBody(tab, input, state);
    case "resources":
      return resourceTabBody(tab, locale);
    case "documents":
      return documentTabBody(tab, locale, state);
    case "cost":
      if (tab === "general") return countGrid(locale, [
        [t(locale, "Procurement records", "سوابق تدارکات"), state.procurementRecords.length],
        [t(locale, "Change notices", "اعلان تغییر"), state.changeNotices.length],
        [t(locale, "Change cases", "پروندهٔ تغییر"), state.changeCases.length],
        [t(locale, "Claims", "ادعاها"), state.claims.length],
      ]);
      if (tab === "changes") return state.changeNotices.length || state.changeCases.length
        ? `<table class="cp-detail-table"><thead><tr><th>${esc(t(locale, "Record", "رکورد"))}</th><th>${esc(t(locale, "Title key", "کلید عنوان"))}</th><th>${esc(t(locale, "Status", "وضعیت"))}</th></tr></thead><tbody>${state.changeNotices.map((notice) => `<tr><td>${esc(notice.noticeId)}</td><td>${esc(notice.titleKey)}</td><td>${esc(notice.status)}</td></tr>`).join("")}${state.changeCases.map((item) => `<tr><td>${esc(item.changeId)}</td><td>${esc(item.titleKey)}</td><td>${esc(item.status)}</td></tr>`).join("")}</tbody></table>`
        : empty(locale, t(locale, "No change records are loaded for this project.", "هیچ رکورد تغییری برای این پروژه بارگذاری نشده است."));
      if (tab === "claims") return state.claims.length
        ? `<table class="cp-detail-table"><thead><tr><th>${esc(t(locale, "Claim", "ادعا"))}</th><th>${esc(t(locale, "Title key", "کلید عنوان"))}</th><th>${esc(t(locale, "Status", "وضعیت"))}</th></tr></thead><tbody>${state.claims.map((claim) => `<tr><td>${esc(claim.claimId)}</td><td>${esc(claim.titleKey)}</td><td>${esc(claim.status)}</td></tr>`).join("")}</tbody></table>`
        : empty(locale, t(locale, "No claims are loaded for this project.", "هیچ ادعایی برای این پروژه بارگذاری نشده است."));
      if (tab === "commitments") return empty(locale, t(locale, "No commitment records are returned by the workspace read model.", "هیچ رکورد تعهدی توسط مدل خواندن محیط کار برگردانده نشده است."));
      if (tab === "notebook") return empty(locale, t(locale, "Cost notes are browser-local and available from the Comments rail.", "یادداشت‌های هزینه محلی هستند و از نوار یادداشت‌ها در دسترس‌اند."));
      return empty(locale, t(locale, "No budget totals are returned by the workspace read model. Financial calculations remain in the authoritative core.", "هیچ جمع بودجه‌ای توسط مدل خواندن محیط کار برگردانده نشده است. محاسبات مالی در هستهٔ مرجع باقی می‌ماند."));
    case "progress":
      if (tab === "daily-logs") return state.siteDailyLogs.length
        ? `<table class="cp-detail-table"><thead><tr><th>${esc(t(locale, "Date", "تاریخ"))}</th><th>${esc(t(locale, "Location", "موقعیت"))}</th><th>${esc(t(locale, "Entries", "مدخل‌ها"))}</th><th>${esc(t(locale, "Status", "وضعیت"))}</th></tr></thead><tbody>${state.siteDailyLogs.map((log) => `<tr><td>${esc(log.logDate)}</td><td>${esc(log.locationKey)}</td><td>${log.entries.length}</td><td>${esc(log.status)}</td></tr>`).join("")}</tbody></table>`
        : empty(locale, t(locale, "No daily logs are loaded for this project.", "هیچ گزارش روزانه‌ای برای این پروژه بارگذاری نشده است."));
      if (tab === "timecards") return countGrid(locale, [[t(locale, "Timecards", "کارت زمان"), state.timecards.length]]);
      if (tab === "equipment") return countGrid(locale, [[t(locale, "Equipment reports", "گزارش ماشین‌آلات"), state.equipmentReports.length]]);
      if (tab === "issues") return countGrid(locale, [[t(locale, "Field issues", "مسائل کارگاه"), state.fieldIssues.length]]);
      if (tab === "general") return countGrid(locale, [
        [t(locale, "Daily logs", "گزارش روزانه"), state.siteDailyLogs.length],
        [t(locale, "Timecards", "کارت زمان"), state.timecards.length],
        [t(locale, "Equipment reports", "گزارش ماشین‌آلات"), state.equipmentReports.length],
        [t(locale, "Field issues", "مسائل کارگاه"), state.fieldIssues.length],
      ]);
      return empty(locale, t(locale, "Progress notes are browser-local and available from the Comments rail.", "یادداشت‌های پیشرفت محلی هستند و از نوار یادداشت‌ها در دسترس‌اند."));
    case "control":
      if (tab === "quality") return countGrid(locale, [[t(locale, "Inspections", "بازرسی‌ها"), state.inspections.length], [t(locale, "Quality records", "سوابق کیفیت"), state.qualityRecords.length]]);
      if (tab === "safety") return countGrid(locale, [[t(locale, "Safety observations", "مشاهدات ایمنی"), state.safetyObservations.length]]);
      if (tab === "punch") return countGrid(locale, [[t(locale, "Punch items", "موارد نقص"), state.punchItems.length]]);
      if (tab === "issues") return state.fieldIssues.length
        ? `<table class="cp-detail-table"><thead><tr><th>${esc(t(locale, "Issue", "مسئله"))}</th><th>${esc(t(locale, "Title key", "کلید عنوان"))}</th><th>${esc(t(locale, "Severity", "شدت"))}</th><th>${esc(t(locale, "Status", "وضعیت"))}</th></tr></thead><tbody>${state.fieldIssues.map((issue) => `<tr><td>${esc(issue.issueId)}</td><td>${esc(issue.titleKey)}</td><td>${esc(issue.severity)}</td><td>${esc(issue.status)}</td></tr>`).join("")}</tbody></table>`
        : empty(locale, t(locale, "No field issues are loaded for this project.", "هیچ مسئلهٔ کارگاهی برای این پروژه بارگذاری نشده است."));
      if (tab === "general") return countGrid(locale, [
        [t(locale, "Inspections", "بازرسی‌ها"), state.inspections.length],
        [t(locale, "Quality records", "سوابق کیفیت"), state.qualityRecords.length],
        [t(locale, "Safety observations", "مشاهدات ایمنی"), state.safetyObservations.length],
        [t(locale, "Punch items", "موارد نقص"), state.punchItems.length],
      ]);
      return empty(locale, t(locale, "Control notes are browser-local and available from the Comments rail.", "یادداشت‌های کنترل محلی هستند و از نوار یادداشت‌ها در دسترس‌اند."));
    case "reports":
      return `<p class="cp-detail-empty">${esc(t(locale, "Report generation and print layouts are not available in this preview yet. No report is generated or claimed here.", "تولید گزارش و قالب چاپ در این پیش‌نمایش فعال نیست. هیچ گزارشی در این صفحه تولید یا ادعا نمی‌شود."))}</p>`;
    case "settings":
      return `<div class="cp-detail-grid">
        ${field(locale, t(locale, "Locale", "زبان"), state.locale)}
        ${field(locale, t(locale, "Direction", "جهت"), state.direction)}
        ${field(locale, t(locale, "Calendar", "تقویم"), state.calendarMode)}
        ${field(locale, t(locale, "Project revision", "ویرایش پروژه"), `R${state.context.revision}`)}
      </div>`;
    default:
      return "";
  }
}

/** Visible tabs in display order; falls back to the complete v26 set. */
export function visibleActivityTabIds(input: ActivityDetailsInput): ActivityDetailsTabId[] {
  const stored = input.visibleTabs;
  if (!stored?.length) return [...allActivityTabIds()];
  const seen = new Set<ActivityDetailsTabId>();
  const ids: ActivityDetailsTabId[] = [];
  for (const id of stored) {
    if (!isActivityTab(id) || seen.has(id)) continue;
    seen.add(id);
    ids.push(id);
  }
  return ids.length ? ids : [...allActivityTabIds()];
}

function tabsFor(input: ActivityDetailsInput): readonly TabLabel[] {
  const state = input.state;
  if (!state || state.activeMenu === "schedule") {
    const ordered = visibleActivityTabIds(input)
      .map((id) => ACTIVITY_DETAILS_TABS.find((tab) => tab.id === id))
      .filter((tab): tab is ActivityTabLabel => Boolean(tab));
    return ordered.length ? ordered : ACTIVITY_DETAILS_TABS;
  }
  switch (state.activeMenu) {
    case "project": return PROJECT_DETAILS_TABS;
    case "resources": return RESOURCE_DETAILS_TABS;
    case "documents": return DOCUMENT_DETAILS_TABS;
    case "cost": return COST_DETAILS_TABS;
    case "progress": return PROGRESS_DETAILS_TABS;
    case "control": return CONTROL_DETAILS_TABS;
    case "reports": return REPORTS_DETAILS_TABS;
    case "settings": return SETTINGS_DETAILS_TABS;
    default: return PROJECT_DETAILS_TABS;
  }
}

function titleFor(input: ActivityDetailsInput): string {
  const state = input.state;
  if (!state || state.activeMenu === "schedule") return t(input.locale, "Activity Details", "جزئیات فعالیت");
  switch (state.activeMenu) {
    case "project":
      return t(input.locale, "Project Details", "جزئیات پروژه");
    case "resources": return t(input.locale, "Resource Details", "جزئیات منبع");
    case "documents": return t(input.locale, "Document Details", "جزئیات سند");
    case "cost": return t(input.locale, "Cost Details", "جزئیات هزینه");
    case "progress": return t(input.locale, "Progress Details", "جزئیات پیشرفت");
    case "control": return t(input.locale, "Control Details", "جزئیات کنترل");
    case "reports": return t(input.locale, "Report Details", "جزئیات گزارش");
    case "settings": return t(input.locale, "Workspace Settings", "تنظیمات محیط کار");
    default: return t(input.locale, "Details", "جزئیات");
  }
}

function identityFor(input: ActivityDetailsInput): string {
  const state = input.state;
  if (!state || state.activeMenu === "schedule") {
    const activity = input.activities.find((row) => row.id === input.selectedActivityId);
    return activity?.code ?? "—";
  }
  if (state.activeMenu === "project") return state.context.project_id;
  return state.context.project_id;
}

function activeBody(tab: string, input: ActivityDetailsInput): string {
  const state = input.state;
  if (state && state.activeMenu !== "schedule") return entityTabBody(tab, input, state);
  return isActivityTab(tab) ? activityTabBody(tab, input) : "";
}

function identityCell(locale: string, label: string, value: string): string {
  const shown = value || t(locale, "Not available", "در دسترس نیست");
  return `<span class="cp-detail-identity-field"><span class="cp-detail-label">${esc(label)}</span><span class="cp-detail-value${value ? "" : " is-empty"}">${esc(shown)}</span></span>`;
}

type CustomizeState = {
  display: ActivityDetailsTabId[];
  selectedAvailable: ActivityDetailsTabId | null;
  selectedDisplay: ActivityDetailsTabId | null;
};

function tabLabel(locale: string, id: ActivityDetailsTabId): string {
  const tab = ACTIVITY_DETAILS_TABS.find((item) => item.id === id);
  return tab ? translateWorkspaceUiText(locale, tab.en, tab.fa) : id;
}

function customizeList(
  locale: string,
  side: "available" | "display",
  ids: readonly ActivityDetailsTabId[],
  selected: ActivityDetailsTabId | null,
): string {
  const items = ids.map((id) => `<li><button type="button" class="cp-detail-action${id === selected ? " is-selected" : ""}" role="option" aria-selected="${id === selected ? "true" : "false"}" data-customize-tab="${id}" data-customize-side="${side}">${esc(tabLabel(locale, id))}</button></li>`).join("");
  return `<ul class="cp-detail-list" role="listbox" aria-label="${esc(side === "available" ? t(locale, "Available Tabs", "زبانه‌های موجود") : t(locale, "Display Tabs", "زبانه‌های نمایش‌داده‌شده"))}" data-customize-list="${side}">${items || `<li class="cp-detail-none">${esc(t(locale, "No tabs", "زبانه‌ای موجود نیست"))}</li>`}</ul>`;
}

function customizeDialogBody(locale: string, state: CustomizeState): string {
  const all = allActivityTabIds();
  const shown = new Set(state.display);
  const available = all.filter((id) => !shown.has(id));
  return `<div class="cp-activity-details-options-head">
      <h3 id="cp-details-customize-title">${esc(t(locale, "Customize Activity Details", "تنظیم جزئیات فعالیت"))}</h3>
      <button type="button" class="cp-detail-action" data-details-customize-close aria-label="${esc(t(locale, "Close", "بستن"))}">×</button>
    </div>
    <p>${esc(t(locale, "Move tabs between the two lists to choose which tables, charts and detail views appear at the bottom of the Activities window.", "زبانه‌ها را بین دو فهرست جابه‌جا کنید تا انتخاب کنید کدام جدول‌ها، نمودارها و نماهای جزئیات در پایین پنجرهٔ فعالیت‌ها نمایش داده شوند."))}</p>
    <div class="cp-detail-columns">
      <section class="cp-detail-column">
        <h4>${esc(t(locale, "Available Tabs", "زبانه‌های موجود"))}</h4>
        ${customizeList(locale, "available", available, state.selectedAvailable)}
      </section>
      <div class="cp-detail-column-actions" role="group" aria-label="${esc(t(locale, "Move tabs", "جابه‌جایی زبانه‌ها"))}">
        <button type="button" class="cp-detail-action" data-customize-add ${state.selectedAvailable ? "" : "disabled"}>${esc(t(locale, "Add >", "افزودن >"))}</button>
        <button type="button" class="cp-detail-action" data-customize-remove ${state.selectedDisplay && state.display.length > 1 ? "" : "disabled"}>&lt; ${esc(t(locale, "Remove", "حذف"))}</button>
        <button type="button" class="cp-detail-action" data-customize-add-all ${available.length ? "" : "disabled"}>${esc(t(locale, "Add All >>", "افزودن همه >>"))}</button>
        <button type="button" class="cp-detail-action" data-customize-remove-all ${state.display.length > 1 ? "" : "disabled"}>&lt;&lt; ${esc(t(locale, "Remove All", "حذف همه"))}</button>
        <button type="button" class="cp-detail-action" data-customize-up ${state.selectedDisplay ? "" : "disabled"}>${esc(t(locale, "Move Up", "بالا"))}</button>
        <button type="button" class="cp-detail-action" data-customize-down ${state.selectedDisplay ? "" : "disabled"}>${esc(t(locale, "Move Down", "پایین"))}</button>
      </div>
      <section class="cp-detail-column">
        <h4>${esc(t(locale, "Display Tabs", "زبانه‌های نمایش‌داده‌شده"))}</h4>
        ${customizeList(locale, "display", state.display, state.selectedDisplay)}
      </section>
    </div>
    <p class="cp-detail-hint">${esc(t(locale, "The order here is the tab order in the details pane. The seventeen Version 26 tabs are always listed, even when removed from the display set, so a removed tab can be restored.", "ترتیب اینجا همان ترتیب زبانه‌ها در پنل جزئیات است. هفده زبانهٔ نسخهٔ ۲۶ همیشه فهرست می‌شوند، حتی وقتی از مجموعهٔ نمایش حذف شده باشند، تا زبانهٔ حذف‌شده قابل بازگردانی باشد."))}</p>
    <footer class="cp-activity-details-options-foot">
      <button type="button" class="cp-detail-action" data-customize-default>${esc(t(locale, "Default", "پیش‌فرض"))}</button>
      <span class="cp-detail-spacer"></span>
      <button type="button" class="cp-detail-action" data-details-customize-apply>${esc(t(locale, "Apply", "اعمال"))}</button>
      <button type="button" class="cp-detail-action" data-details-customize-ok>OK</button>
      <button type="button" class="cp-detail-action" data-details-customize-close>${esc(t(locale, "Cancel", "انصراف"))}</button>
    </footer>`;
}

function renderColumnsDialog(locale: string): string {
  return `<dialog class="cp-activity-details-options cp-details-customize" data-details-columns-dialog aria-labelledby="cp-details-columns-title" dir="${locale === "fa" ? "rtl" : "ltr"}"><div data-columns-dialog-body></div></dialog>`;
}

function renderCustomizeDialog(locale: string, display: readonly ActivityDetailsTabId[]): string {
  return `<dialog class="cp-activity-details-options cp-details-customize" data-details-customize-dialog aria-labelledby="cp-details-customize-title" dir="${locale === "fa" ? "rtl" : "ltr"}">${customizeDialogBody(locale, {
    display: [...display],
    selectedAvailable: null,
    selectedDisplay: null,
  })}</dialog>`;
}

export function renderActivityDetailsPanel(input: ActivityDetailsInput): string {
  const { locale } = input;
  const tabs = tabsFor(input);
  const state = input.state;
  const activityMode = !state || state.activeMenu === "schedule";
  const stored = activityMode ? readActivityDetailsTab() : null;
  const active = (stored && tabs.some((tab) => tab.id === stored) ? stored : tabs[0]?.id) ?? "general";
  const index = input.activities.findIndex((row) => row.id === input.selectedActivityId);
  const previous = index > 0 ? input.activities[index - 1] : null;
  const next = index >= 0 && index < input.activities.length - 1 ? input.activities[index + 1] : null;
  const selected = activityMode ? input.activities.find((row) => row.id === input.selectedActivityId) ?? null : null;
  const nav = activityMode
    ? `<div class="cp-details-nav" role="group" aria-label="${esc(t(locale, "Activity navigation", "پیمایش فعالیت"))}">
        <button type="button" data-details-prev="${esc(previous?.id ?? "")}" ${previous ? "" : "disabled"} title="${esc(t(locale, "Previous activity", "فعالیت قبلی"))}">‹</button>
        <button type="button" data-details-next="${esc(next?.id ?? "")}" ${next ? "" : "disabled"} title="${esc(t(locale, "Next activity", "فعالیت بعدی"))}">›</button>
        <span class="cp-details-id cp-detail-selected">${esc(identityFor(input))}</span>
        <button type="button" class="cp-detail-action cp-details-customize-open" data-details-customize-open>${esc(t(locale, "Customize Tabs", "تنظیم زبانه‌ها"))}</button>
      </div>`
    : `<div class="cp-details-nav" role="group">
        <span class="cp-details-id cp-detail-selected">${esc(identityFor(input))}</span>
      </div>`;
  const identity = activityMode
    ? `<div class="cp-detail-identity" role="group" aria-label="${esc(t(locale, "Selected activity", "فعالیت انتخاب‌شده"))}">
        ${identityCell(locale, t(locale, "Activity", "فعالیت"), selected?.code ?? "")}
        ${identityCell(locale, t(locale, "Activity Name", "نام فعالیت"), selected?.name ?? "")}
        ${identityCell(locale, t(locale, "Project", "پروژه"), state?.context.project_id ?? input.projectName)}
      </div>`
    : "";
  return `<div class="cp-details-head">
      <h2 id="cp-details-heading">${esc(titleFor(input))}</h2>
      ${nav}
    </div>
    ${identity}
    <div class="cp-detail-tabs" role="tablist" aria-label="${esc(t(locale, "Detail tabs", "زبانه‌های جزئیات"))}">
      ${tabs.map((tab) => `<button type="button" role="tab" class="cp-detail-tab${tab.id === active ? " is-active" : ""}" data-detail-tab="${tab.id}" aria-selected="${tab.id === active ? "true" : "false"}" tabindex="${tab.id === active ? "0" : "-1"}">${esc(translateWorkspaceUiText(locale, tab.en, tab.fa))}</button>`).join("")}
    </div>
    ${tabs.map((tab) => `<div class="cp-detail-panel" role="tabpanel" data-detail-panel="${tab.id}"${tab.id === active ? "" : " hidden"}>
      ${tab.id === active ? activeBody(tab.id, input) : ""}
    </div>`).join("")}
    ${activityMode ? renderCustomizeDialog(locale, visibleActivityTabIds(input)) : ""}
    ${activityMode ? renderColumnsDialog(locale) : ""}`;
}

/**
 * The panel is rendered once per workspace render. Tab switching is local so
 * the table keeps its scroll position; only the active tab has content in the
 * DOM, which keeps the lower pane cheap on mobile.
 */
type DetailsRuntime = { input: ActivityDetailsInput; onSelect: (id: string) => void };
const detailsRuntime = new WeakMap<HTMLElement, DetailsRuntime>();
const detailsBound = new WeakSet<HTMLElement>();
const detailsLoadToken = new WeakMap<HTMLElement, number>();
const detailsLoadedKey = new WeakMap<HTMLElement, string>();
const detailsSelectionKey = new WeakMap<HTMLElement, string | null>();
const detailsDataCache = new Map<string, ActivityDetailsData>();
/**
 * Keys whose cached read model was dropped by a write made outside this panel. The
 * per-host `detailsLoadedKey` marker below is what stops a re-read, so an invalidation has
 * to be remembered here as well: the next `enhanceActivityDetails` for a marked key clears
 * the marker and loads from the project service again.
 */
const detailsInvalidatedKeys = new Set<string>();
const customizeRuntime = new WeakMap<HTMLElement, CustomizeState>();

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function resultState<T>(result: ApiResult<readonly T[]>): ActivityDetailsLoadState<T> {
  return result.ok
    ? { status: "loaded", records: result.data, errorCode: null }
    : failedDetailsState(result.error.code);
}

/**
 * A permission failure is not a transient read error: retrying the same request
 * will not help, so the tab must say the records are not available to this user
 * instead of printing a transport code as if the service were broken.
 */
export function isUnauthorizedDetailsCode(code: string | null | undefined): boolean {
  if (!code) return false;
  return code === "AUTHORIZATION_DENIED"
    || code === "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
    || code === "UNAUTHORIZED"
    || code === "FORBIDDEN"
    || code === "SESSION_EXPIRED"
    || code === "SESSION_INVALID"
    || code === "SESSION_REVOKED"
    || code.startsWith("AUTH_")
    || code.includes("NOT_AUTHORIZED");
}

function failedDetailsState<T>(errorCode: string | null): ActivityDetailsLoadState<T> {
  return {
    status: isUnauthorizedDetailsCode(errorCode) ? "unauthorized" : "error",
    records: [],
    errorCode,
  };
}

function loadingDetailsState<T>(): ActivityDetailsLoadState<T> {
  return { status: "loading", records: [], errorCode: null };
}

/** Parse the authoritative progress-history contract into the tab shape. */
export function parseActivityProgressHistory(value: unknown): ActivityProgressHistoryEvent[] {
  if (!isRecord(value) || value.kind !== "p6_activity_progress_history" || !Array.isArray(value.events)) {
    throw new Error("INVALID_ACTIVITY_PROGRESS_HISTORY");
  }
  return value.events.map((raw) => {
    if (!isRecord(raw)) throw new Error("INVALID_ACTIVITY_PROGRESS_HISTORY");
    const { event_id, activity_id, recorded_at, actor_user_id, from_record_revision, to_record_revision } = raw;
    if (
      typeof event_id !== "string" || !event_id
      || typeof activity_id !== "string" || !activity_id
      || typeof recorded_at !== "string" || !recorded_at
      || typeof actor_user_id !== "string" || !actor_user_id
      || typeof from_record_revision !== "number"
      || typeof to_record_revision !== "number"
    ) {
      throw new Error("INVALID_ACTIVITY_PROGRESS_HISTORY");
    }
    const changes = Array.isArray(raw.changes)
      ? raw.changes.map((change) => {
        if (!isRecord(change) || typeof change.field !== "string") {
          throw new Error("INVALID_ACTIVITY_PROGRESS_HISTORY");
        }
        const text = (item: unknown): string | null => (item === null || item === undefined ? null : String(item));
        return { field: change.field, before: text(change.before), after: text(change.after) };
      })
      : [];
    const review = isRecord(raw.out_of_sequence) ? raw.out_of_sequence : null;
    return {
      eventId: event_id,
      activityId: activity_id,
      recordedAt: recorded_at,
      actorUserId: actor_user_id,
      fromRecordRevision: from_record_revision,
      toRecordRevision: to_record_revision,
      changes,
      outOfSequence: review?.is_out_of_sequence === true,
    };
  });
}

async function readProgressHistory(
  transport: ApiTransport,
  context: ProjectContext,
  activityId: string,
): Promise<ActivityDetailsLoadState<ActivityProgressHistoryEvent>> {
  const path = `/api/projects/${encodeURIComponent(context.project_id)}/p6/activities/${encodeURIComponent(activityId)}/progress-history`;
  const result = await transport.get<unknown>(path, context);
  if (!result.ok) {
    // A 404 means the activity has no progress events yet, not that the read
    // failed. Surfacing it as an error would misreport the project state.
    if (result.error.code === "P6_ACTIVITY_PROGRESS_HISTORY_NOT_FOUND") {
      return { status: "loaded", records: [], errorCode: null };
    }
    return failedDetailsState(result.error.code);
  }
  try {
    return { status: "loaded", records: parseActivityProgressHistory(result.data), errorCode: null };
  } catch (error) {
    return failedDetailsState(error instanceof Error ? error.message : "INVALID_ACTIVITY_PROGRESS_HISTORY");
  }
}

async function readDetailsData(input: ActivityDetailsInput, activityId: string): Promise<ActivityDetailsData> {
  const transport = input.transport;
  const context = input.state?.context;
  if (!transport || !context) return {};
  const registry = input.registryVersion ?? P6_FIELD_REGISTRY_VERSION;
  // Codes are assigned by the activity id the project service stores; the grid
  // row can carry a display code as well, so both are offered to the join.
  const row = input.activities.find((item) => item.id === activityId) ?? null;
  const codeOwners = [activityId, row?.code ?? ""].filter((id) => id.trim() !== "");
  const [assignments, expenses, issues, risks, steps, udfs, udfValues, history, documents, constraints, codes, codeDictionary, suspendResume, notes, notebookTopics] = await Promise.all([
    loadAssignments(transport, context).then(resultState),
    loadExpenses(transport, context, { activityId }).then(resultState),
    loadIssues(transport, context).then(resultState),
    loadRisks(transport, context).then(resultState),
    loadActivitySteps(transport, context, activityId).then(resultState),
    fetchP6ActivityUdfs(context.project_id, registry)
      .then((response): ActivityDetailsLoadState<P6UdfEditorMetadata> => ({ status: "loaded", records: response.udfs, errorCode: null }))
      .catch((error: unknown): ActivityDetailsLoadState<P6UdfEditorMetadata> =>
        failedDetailsState(error instanceof Error ? error.message : "P6_UDF_UNAVAILABLE")),
    fetchP6ActivityUdfValues(context.project_id, registry, "activity", activityId)
      .then((response): ActivityDetailsLoadState<P6ActivityUdfValue> => ({ status: "loaded", records: response.values, errorCode: null }))
      .catch((error: unknown): ActivityDetailsLoadState<P6ActivityUdfValue> =>
        failedDetailsState(error instanceof Error ? error.message : "P6_UDF_VALUE_UNAVAILABLE")),
    readProgressHistory(transport, context, activityId),
    loadDocuments(transport, context).then(resultState),
    loadConstraints(transport, context).then(resultState),
    loadActivityCodes(transport, context, codeOwners).then(resultState),
    // The dictionary is only listed for the Assign editor, so a read-only role
    // does not pay for a request whose control it cannot use.
    input.canWrite
      ? loadCodeDictionary(transport, context).then(resultState)
      : Promise.resolve({ status: "idle", records: [], errorCode: null } as ActivityDetailsLoadState<P6CodeDefinitionRecord>),
    // Read for every role: the two stored days are Status-tab facts the pane displays even when the
    // visitor cannot edit them, and the revision they come with is what a later PATCH must send.
    loadSuspendResume(transport, context, activityId).then(
      (result): ActivityDetailsLoadState<SuspendResumeRecord> =>
        result.ok
          ? { status: "loaded", records: [result.data], errorCode: null }
          : failedDetailsState(result.error.code),
    ),
    // ch. 14 printed p. 3 keeps viewing a record on the read privilege, so the
    // notebook is read for every role: a visitor sees the same entries a planner
    // wrote, which is the whole point of ADM-005b storing them server-side.
    loadNotebookNotes(transport, context, { entityKind: "activity", entityId: activityId }).then(resultState),
    // The Add list is the dictionary filtered to what printed p. 50 marks for this
    // view. It is an offer, never a decision - the service re-asks the checkbox on
    // every write, so a topic switched off between the read and the click is still
    // refused with its own code.
    loadDictionaries(transport, context, { code: "notebook_topic", search: "" }).then(
      (result): ActivityDetailsLoadState<DictionaryEntry> =>
        result.ok
          ? {
            status: "loaded",
            records: filterNotebookTopics(result.data.entries, "activity"),
            errorCode: null,
          }
          : failedDetailsState(result.error.code),
    ),
  ]);
  return { assignments, expenses, issues, risks, steps, udfs, udfValues, history, documents, constraints, codes, codeDictionary, suspendResume, notes, notebookTopics };
}

function detailsDataKey(input: ActivityDetailsInput): string | null {
  const state = input.state;
  if (!state || !input.selectedActivityId || state.activeMenu !== "schedule") return null;
  return `${state.context.tenant_id}:${state.context.project_id}:${state.context.revision}:${input.selectedActivityId}`;
}

/**
 * Drop the cached Activity Details read model for one activity so the next selection
 * re-reads the project service.
 *
 * The panel reads an activity's assignments, history and the suspend/resume pair once and
 * serves every later selection from `detailsDataCache` (Help v26, *Suspend or resume an
 * activity's progress*, printed page 16 of 61: the Status tab is where the user reads the
 * dates back). Its own forms already invalidate that cache after a successful write
 * (`finish()` above); the grid's row editor is a separate surface that PATCHes the same
 * activity master record, and without this call it leaves the Status tab showing the
 * pre-edit record - the served-preview witness saw the column read `2026-10-09` while
 * Details still said "Not available".
 */
export function invalidateActivityDetailsCache(
  context: { tenant_id: string; project_id: string; revision: string | number },
  activityId: string,
): boolean {
  const key = `${context.tenant_id}:${context.project_id}:${context.revision}:${activityId}`;
  const dropped = detailsDataCache.delete(key);
  detailsInvalidatedKeys.add(key);
  // Keys carry the project revision, so a long session that keeps editing would otherwise
  // accumulate marks nobody will ever read again.
  if (detailsInvalidatedKeys.size > 64) detailsInvalidatedKeys.clear();
  return dropped;
}

function redrawDetailsPanel(host: HTMLElement): void {
  const runtime = detailsRuntime.get(host);
  if (!runtime) return;
  const openDialog = host.querySelector<HTMLDialogElement>("[data-details-customize-dialog][open]");
  const openColumns = host.querySelector<HTMLDialogElement>("[data-details-columns-dialog][open]");
  // A background read must never discard an in-progress Customize Tabs or
  // column-choice edit.
  if (openDialog || openColumns) return;
  host.innerHTML = renderActivityDetailsPanel(runtime.input);
}

async function loadDetailsInto(host: HTMLElement, key: string, activityId: string, force = false): Promise<void> {
  const runtime = detailsRuntime.get(host);
  if (!runtime) return;
  const input = runtime.input;
  if (!input.transport || !input.state) return;
  if (!force) {
    const cached = detailsDataCache.get(key);
    if (cached) {
      detailsRuntime.set(host, { ...runtime, input: { ...input, data: cached } });
      redrawDetailsPanel(host);
      return;
    }
  }
  const token = (detailsLoadToken.get(host) ?? 0) + 1;
  detailsLoadToken.set(host, token);
  detailsRuntime.set(host, {
    ...runtime,
    input: {
      ...input,
      data: {
        assignments: loadingDetailsState(),
        expenses: loadingDetailsState(),
        issues: loadingDetailsState(),
        risks: loadingDetailsState(),
        udfs: loadingDetailsState(),
        udfValues: loadingDetailsState(),
        history: loadingDetailsState(),
        documents: loadingDetailsState(),
        constraints: loadingDetailsState(),
        suspendResume: loadingDetailsState(),
      },
    },
  });
  redrawDetailsPanel(host);
  const data = await readDetailsData(input, activityId);
  if (detailsLoadToken.get(host) !== token) return;
  detailsDataCache.set(key, data);
  const current = detailsRuntime.get(host);
  if (!current) return;
  detailsRuntime.set(host, { ...current, input: { ...current.input, data } });
  redrawDetailsPanel(host);
}

export function enhanceActivityDetails(
  host: HTMLElement,
  input: ActivityDetailsInput,
  onSelectActivity: (id: string) => void,
): void {
  const effective: ActivityDetailsInput = {
    ...input,
    visibleTabs: input.visibleTabs ?? readActivityDetailsVisibleTabs(),
  };
  detailsRuntime.set(host, { input: effective, onSelect: onSelectActivity });
  host.innerHTML = renderActivityDetailsPanel(effective);
  const key = detailsDataKey(effective);
  // A write made outside this panel (the grid's row editor PATCHes the same activity master
  // record) drops the cached read model and marks the key here; the per-host loaded marker
  // has to go with it, or the panel keeps painting the pre-edit row.
  if (key && detailsInvalidatedKeys.has(key)) {
    detailsInvalidatedKeys.delete(key);
    detailsLoadedKey.delete(host);
  }
  // A selection change invalidates an in-flight read immediately, including the
  // cached path where no new request starts. Otherwise a late response for the
  // previous activity would pass the token check and paint its rows here.
  if (detailsSelectionKey.get(host) !== key) {
    detailsSelectionKey.set(host, key);
    detailsLoadToken.set(host, (detailsLoadToken.get(host) ?? 0) + 1);
  }
  if (key && effective.selectedActivityId && effective.transport && effective.state) {
    if (effective.data) {
      detailsLoadedKey.set(host, key);
    } else if (detailsLoadedKey.get(host) !== key) {
      detailsLoadedKey.set(host, key);
      void loadDetailsInto(host, key, effective.selectedActivityId);
    }
  }
  if (detailsBound.has(host)) return;
  detailsBound.add(host);

  const dialogFor = (): HTMLDialogElement | null =>
    host.querySelector<HTMLDialogElement>("[data-details-customize-dialog]");

  const customize = (): CustomizeState => {
    const existing = customizeRuntime.get(host);
    if (existing) return existing;
    const runtime = detailsRuntime.get(host);
    const fresh: CustomizeState = {
      display: runtime ? visibleActivityTabIds(runtime.input) : [...allActivityTabIds()],
      selectedAvailable: null,
      selectedDisplay: null,
    };
    customizeRuntime.set(host, fresh);
    return fresh;
  };

  const redrawDialog = (): void => {
    const runtime = detailsRuntime.get(host);
    const dialog = dialogFor();
    if (!runtime || !dialog) return;
    dialog.innerHTML = customizeDialogBody(runtime.input.locale, customize());
  };

  const openDialog = (): void => {
    const runtime = detailsRuntime.get(host);
    const dialog = dialogFor();
    if (!runtime || !dialog) return;
    customizeRuntime.set(host, {
      display: visibleActivityTabIds(runtime.input),
      selectedAvailable: null,
      selectedDisplay: null,
    });
    redrawDialog();
    if (!dialog.open) dialog.showModal?.();
  };

  const closeDialog = (): void => {
    const dialog = dialogFor();
    if (dialog?.open) dialog.close();
  };

  const applyDisplay = (keepOpen: boolean): void => {
    const runtime = detailsRuntime.get(host);
    if (!runtime) return;
    const state = customize();
    if (!state.display.length) return;
    const ids = [...state.display];
    writeActivityDetailsVisibleTabs(ids);
    const nextInput: ActivityDetailsInput = { ...runtime.input, visibleTabs: ids };
    detailsRuntime.set(host, { ...runtime, input: nextInput });
    customizeRuntime.set(host, { display: ids, selectedAvailable: null, selectedDisplay: null });
    host.innerHTML = renderActivityDetailsPanel(nextInput);
    if (keepOpen) openDialog();
  };

  let columnsTab: DetailColumnTab = "steps";
  let columnsSelection = new Set<string>();

  const columnsDialogFor = (): HTMLDialogElement | null =>
    host.querySelector<HTMLDialogElement>("[data-details-columns-dialog]");

  const syncColumnsOk = (): void => {
    const ok = columnsDialogFor()?.querySelector<HTMLButtonElement>("[data-columns-ok]");
    if (ok) ok.disabled = columnsSelection.size === 0;
  };

  const redrawColumnsDialog = (): void => {
    const runtime = detailsRuntime.get(host);
    const body = columnsDialogFor()?.querySelector<HTMLElement>("[data-columns-dialog-body]");
    if (!runtime || !body) return;
    body.innerHTML = renderColumnChooserBody(runtime.input.locale, columnsTab, [...columnsSelection]);
    syncColumnsOk();
  };

  const openColumnsDialog = (tab: DetailColumnTab): void => {
    const dialog = columnsDialogFor();
    if (!dialog) return;
    columnsTab = tab;
    columnsSelection = new Set(readDetailColumnVisibility(tab));
    redrawColumnsDialog();
    if (!dialog.open) dialog.showModal?.();
  };

  const closeColumnsDialog = (): void => {
    const dialog = columnsDialogFor();
    if (dialog?.open) dialog.close();
  };

  const applyColumns = (): void => {
    const runtime = detailsRuntime.get(host);
    if (!runtime || columnsSelection.size === 0) return;
    writeDetailColumnVisibility(columnsTab, [...columnsSelection]);
    closeColumnsDialog();
    host.innerHTML = renderActivityDetailsPanel(runtime.input);
  };

  const moveDisplay = (offset: number): void => {
    const state = customize();
    if (!state.selectedDisplay) return;
    const from = state.display.indexOf(state.selectedDisplay);
    const to = from + offset;
    if (from < 0 || to < 0 || to >= state.display.length) return;
    const [moved] = state.display.splice(from, 1);
    state.display.splice(to, 0, moved);
    redrawDialog();
  };

  host.addEventListener("submit", (event) => {
    const form = event.target as HTMLFormElement | null;
    if (!form || typeof form.matches !== "function" || !form.matches("[data-details-form]")) return;
    event.preventDefault();
    const runtime = detailsRuntime.get(host);
    const input = runtime?.input;
    const transport = input?.transport;
    const context = input?.state?.context;
    const activityId = input?.selectedActivityId;
    const key = input ? detailsDataKey(input) : null;
    const locale = input?.locale ?? "en";
    const message = (target: HTMLFormElement, text: string, isError: boolean | null): void => {
      const slot = target.querySelector<HTMLElement>("[data-details-form-message]");
      if (slot) {
        slot.textContent = text;
        if (isError === null) delete slot.dataset.state;
        else slot.dataset.state = isError ? "error" : "ok";
      }
    };
    if (!runtime || !input || !transport || !context || !activityId || !key) {
      message(form, t(locale, "The project service is not available for this tab.", "سرویس پروژه برای این زبانه در دسترس نیست."), true);
      return;
    }
    const data = new FormData(form);
    const value = (name: string): string => String(data.get(name) ?? "").trim();
    const optional = (name: string): string | null => value(name) || null;
    const kind = form.dataset.detailsForm;
    const submit = form.querySelector<HTMLButtonElement>('button[type="submit"]');
    if (submit) submit.disabled = true;
    message(form, t(locale, "Saving to the project service…", "در حال ذخیره در سرویس پروژه…"), null);

    const finish = async (failure: string | null): Promise<void> => {
      if (failure) {
        message(form, `${t(locale, "The project service rejected the change: ", "سرویس پروژه تغییر را نپذیرفت: ")}${failure}`, true);
        if (submit) submit.disabled = false;
        return;
      }
      detailsDataCache.delete(key);
      await loadDetailsInto(host, key, activityId, true);
      const fresh = host.querySelector<HTMLFormElement>(`[data-details-form="${kind}"]`);
      if (fresh) {
        message(fresh, t(locale, "Saved. The list was reloaded from the project service.", "ذخیره شد. فهرست از سرویس پروژه دوباره بارگذاری شد."), false);
      }
    };

    void (async () => {
      if (kind === "udf-values") {
        const registry = input.registryVersion ?? P6_FIELD_REGISTRY_VERSION;
        const loaded = input.data?.udfValues?.records ?? [];
        let failure: string | null = null;
        for (const udf of loaded) {
          if (!udf.writable || udf.subject_area.toLowerCase() !== "activity") continue;
          const parsed = parseUdfFormValue(data, udf, udf.value);
          if ("skip" in parsed) continue;
          if ("error" in parsed) {
            failure = `${udf.udf_id}:${parsed.error}`;
            break;
          }
          if (udfValuesEqual(parsed.value, udf.value)) continue;
          try {
            await saveP6ActivityUdfValue(
              context.project_id,
              registry,
              "activity",
              activityId,
              udf.udf_id,
              parsed.value,
            );
          } catch (error) {
            failure = `${udf.udf_id}:${error instanceof Error ? error.message : "P6_UDF_VALUE_WRITE_FAILED"}`;
            break;
          }
        }
        await finish(failure);
        return;
      }
      if (kind === "notebook") {
        const saved = await createNotebookNote(transport, context, {
          entityKind: "activity",
          entityId: activityId,
          topicCode: value("topicCode"),
          body: value("body"),
        });
        await finish(saved.ok ? null : notebookFailureText(locale, saved.error.code, notebookRefusalPrivilege(saved.error.details)));
        return;
      }
      if (kind === "notebook-modify") {
        const stored = input.data?.notes?.records ?? [];
        let failure: string | null = null;
        let changed = 0;
        for (const note of stored) {
          const topic = value(`topic:${note.noteId}`) || note.topicCode;
          const body = value(`body:${note.noteId}`);
          // A row left exactly as it was read is not a write, and an emptied
          // description is not one either: p. 67 removes an entry, it does not
          // blank it, so sending an empty body would only lose the text.
          if (!body || (body === note.body && topic === note.topicCode)) continue;
          changed += 1;
          const saved = await modifyNotebookNote(transport, context, note.noteId, {
            topicCode: topic,
            body,
            expectedRevision: note.revision,
          });
          if (!saved.ok) {
            failure = notebookFailureText(locale, saved.error.code, notebookRefusalPrivilege(saved.error.details));
            break;
          }
        }
        if (!changed) {
          message(form, t(locale, "No notebook row was changed.", "هیچ سطر دفترچه‌ای تغییر نکرده است."), null);
          if (submit) submit.disabled = false;
          return;
        }
        await finish(failure);
        return;
      }
      if (kind === "constraints") {
        const saved = await saveConstraint(transport, context, {
          constraintId: crypto.randomUUID(),
          activityId,
          constraintType: value("constraintType") as ConstraintTypeValue,
          constraintDate: value("constraintDate"),
        });
        await finish(saved.ok ? null : saved.error.code);
        return;
      }
      if (kind === "suspend-resume") {
        const record = (input.data?.suspendResume?.records ?? [])[0] ?? null;
        if (!record) {
          await finish("SUSPEND_RESUME_RECORD_UNREAD");
          return;
        }
        const entered = { suspendDate: value("suspendDate"), resumeDate: value("resumeDate") };
        // Help's constraints are checked here first so the reader gets the sentence rather than a
        // code, and the same request still goes to the server, which is the authority on them.
        const blocked = suspendResumeBlockReason(record, entered);
        if (blocked) {
          message(form, suspendResumeFailureText(locale, blocked), true);
          if (submit) submit.disabled = false;
          return;
        }
        const saved = await saveSuspendResume(transport, context, record, entered);
        if (!saved.ok) {
          const known = SUSPEND_RESUME_MESSAGES[saved.error.code];
          if (known) {
            message(form, t(locale, ...industrySayArgs(known.en, known.fa)), true);
            if (submit) submit.disabled = false;
            return;
          }
          await finish(saved.error.code);
          return;
        }
        await finish(null);
        return;
      }
      if (kind === "resources") {
        const saved = await saveAssignment(transport, context, {
          assignmentId: crypto.randomUUID(),
          activityId,
          resourceId: value("resourceId"),
          roleId: optional("roleId"),
          units: optional("units"),
          unit: null,
          plannedCost: optional("plannedCost"),
          currency: optional("currency"),
          calendarId: null,
          calendarVersion: null,
          note: optional("note"),
          unitsPerTime: optional("unitsPerTime"),
          unitsPerTimePeriod: optional("unitsPerTimePeriod"),
          hoursPerUnitsTimePeriod: optional("hoursPerUnitsTimePeriod"),
        });
        await finish(saved.ok ? null : saved.error.code);
        return;
      }
      if (kind === "expenses") {
        const saved = await saveExpense(transport, context, {
          expenseId: crypto.randomUUID(),
          name: value("name"),
          category: value("category"),
          activityId,
          wbsId: null,
          costAccountId: null,
          expenseDate: null,
          accrualType: null,
          plannedCost: optional("plannedCost"),
          actualCost: null,
          remainingCost: null,
          vendor: optional("vendor"),
          autoComputeActuals: false,
          currency: value("currency"),
          note: optional("note"),
        });
        await finish(saved.ok ? null : saved.error.code);
        return;
      }
      if (kind === "code-definition") {
        // Help pp.23-26: a project activity code starts with its first value.
        // The service owns uniqueness; the reload below only reports the row
        // after the dictionary read returns it.
        const saved = await createActivityCodeDefinition(transport, context, {
          codeId: value("codeId"),
          name: value("codeName"),
          subjectArea: "ACTIVITY",
          valueId: value("valueId"),
          value: value("value"),
          description: value("valueDescription"),
        });
        await finish(saved.ok ? null : saved.error.code);
        return;
      }
      if (kind === "codes") {
        // The select carries the pair the dictionary stores, so the pane cannot
        // assign a value that belongs to a different code.
        const [codeId, valueId] = value("codeValue").split("::");
        const saved = await saveActivityCode(transport, context, { codeId, valueId, ownerId: activityId });
        await finish(saved.ok ? null : saved.error.code);
        return;
      }
      if (kind === "issues") {
        const saved = await saveIssue(transport, context, {
          issueId: crypto.randomUUID(),
          title: value("title"),
          description: value("description"),
          issueType: value("issueType"),
          status: value("status"),
          priority: value("priority"),
          owner: value("owner"),
          responsibleManager: null,
          dateIdentified: value("dateIdentified"),
          dueDate: optional("dueDate"),
          wbsId: null,
          activityId,
          // This command creates the issue from the activity it was run on; Help's Related Tasks
          // assignments (printed Page 44 of 79) are made in the Project Issues window, so nothing is
          // claimed here and the two link fields stay unassigned.
          resourceId: null,
          trackingLayoutId: null,
          documentRefs: [],
          resolutionNote: null,
        });
        await finish(saved.ok ? null : saved.error.code);
      }
    })();
  });

  host.addEventListener("click", (event) => {
    const runtime = detailsRuntime.get(host);
    if (!runtime) return;
    const input = runtime.input;
    const onSelectActivity = runtime.onSelect;
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;

    // Help pp.318, 813: select the row, then click Details. Selection is
    // presentation-only here; the Details command reveals the authoritative
    // fields already rendered under the table.
    const docRow = target.closest<HTMLElement>("[data-wps-doc-row]");
    if (docRow) {
      const index = docRow.dataset.wpsDocIndex ?? "";
      docRow.closest("tbody")?.querySelectorAll<HTMLElement>("[data-wps-doc-row]").forEach((row) => {
        const selected = row === docRow;
        row.classList.toggle("is-selected", selected);
        row.setAttribute("aria-selected", selected ? "true" : "false");
      });
      const detailsButton = docRow
        .closest<HTMLElement>("[data-detail-panel]")
        ?.querySelector<HTMLButtonElement>("[data-wps-doc-details]");
      if (detailsButton && index) {
        detailsButton.disabled = false;
        detailsButton.dataset.wpsDocSelected = index;
        detailsButton.removeAttribute("title");
      }
      return;
    }

    const docDetails = target.closest<HTMLButtonElement>("[data-wps-doc-details]");
    if (docDetails && !docDetails.disabled) {
      const panel = docDetails.closest<HTMLElement>("[data-detail-panel]");
      const index = docDetails.dataset.wpsDocSelected;
      const block = index ? panel?.querySelector<HTMLDetailsElement>(`[data-wps-doc-detail="${index}"]`) : null;
      if (!block) return;
      block.open = true;
      block.scrollIntoView?.({ block: "nearest" });
      block.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true });
      return;
    }

    const refresh = target.closest<HTMLElement>("[data-details-refresh]");
    if (refresh?.dataset.detailsRefresh) {
      const activityId = runtime.input.selectedActivityId;
      const key = detailsDataKey(runtime.input);
      if (activityId && key) {
        detailsDataCache.delete(key);
        detailsLoadedKey.set(host, key);
        void loadDetailsInto(host, key, activityId, true);
      }
      return;
    }

    const removeNote = target.closest<HTMLButtonElement>("[data-notebook-delete]");
    if (removeNote?.dataset.notebookDelete) {
      const transport = input.transport;
      const context = input.state?.context;
      const activityId = input.selectedActivityId;
      const key = detailsDataKey(input);
      if (!transport || !context || !activityId || !key) return;
      const revision = Number(removeNote.dataset.notebookRevision);
      if (!Number.isSafeInteger(revision) || revision < 1) return;
      removeNote.disabled = true;
      void (async () => {
        const result = await removeNotebookNote(
          transport,
          context,
          removeNote.dataset.notebookDelete ?? "",
          revision,
        );
        if (!result.ok) {
          removeNote.disabled = false;
          removeNote.textContent =
            notebookFailureText(input.locale, result.error.code, notebookRefusalPrivilege(result.error.details)) ?? result.error.code;
          return;
        }
        detailsDataCache.delete(key);
        await loadDetailsInto(host, key, activityId, true);
      })();
      return;
    }

    const removeConstraint = target.closest<HTMLButtonElement>("[data-constraint-delete]");
    if (removeConstraint?.dataset.constraintDelete) {
      const transport = input.transport;
      const context = input.state?.context;
      const activityId = input.selectedActivityId;
      const key = detailsDataKey(input);
      if (!transport || !context || !activityId || !key) return;
      const recordRevision = Number(removeConstraint.dataset.constraintRecordRevision);
      if (!Number.isSafeInteger(recordRevision) || recordRevision < 1) return;
      removeConstraint.disabled = true;
      void (async () => {
        const result = await deleteConstraint(
          transport,
          context,
          removeConstraint.dataset.constraintDelete ?? "",
          recordRevision,
        );
        if (!result.ok) {
          removeConstraint.disabled = false;
          removeConstraint.textContent = result.error.code;
          return;
        }
        detailsDataCache.delete(key);
        await loadDetailsInto(host, key, activityId, true);
      })();
      return;
    }

    const removeCode = target.closest<HTMLButtonElement>("[data-code-delete]");
    if (removeCode?.dataset.codeDelete) {
      const transport = input.transport;
      const context = input.state?.context;
      const activityId = input.selectedActivityId;
      const key = detailsDataKey(input);
      if (!transport || !context || !activityId || !key) return;
      const [codeId, valueId] = removeCode.dataset.codeDelete.split("::");
      if (!codeId || !valueId) return;
      removeCode.disabled = true;
      void (async () => {
        const result = await removeActivityCode(transport, context, { codeId, valueId, ownerId: activityId });
        if (!result.ok) {
          removeCode.disabled = false;
          removeCode.textContent = result.error.code;
          return;
        }
        if (!result.data.removed) {
          removeCode.disabled = false;
          removeCode.textContent = "P6_CODE_ASSIGNMENT_NOT_FOUND";
          return;
        }
        // The pane reloads the authoritative assignment read rather than splicing
        // the row out locally, so a removal the service did not apply cannot look
        // like a success in the table.
        detailsDataCache.delete(key);
        await loadDetailsInto(host, key, activityId, true);
      })();
      return;
    }

    const tab = target.closest<HTMLElement>("[data-detail-tab]");
    if (tab?.dataset.detailTab) {
      const id = tab.dataset.detailTab;
      if (isActivityTab(id) && (!input.state || input.state.activeMenu === "schedule")) rememberTab(id);
      host.querySelectorAll<HTMLElement>("[data-detail-tab]").forEach((button) => {
        const selected = button.dataset.detailTab === id;
        button.classList.toggle("is-active", selected);
        button.setAttribute("aria-selected", selected ? "true" : "false");
        button.tabIndex = selected ? 0 : -1;
      });
      host.querySelectorAll<HTMLElement>("[data-detail-panel]").forEach((panel) => {
        const selected = panel.dataset.detailPanel === id;
        panel.hidden = !selected;
        panel.innerHTML = selected ? activeBody(id, input) : "";
      });
      return;
    }

    const prev = target.closest<HTMLElement>("[data-details-prev]");
    if (prev?.dataset.detailsPrev) { onSelectActivity(prev.dataset.detailsPrev); return; }
    const next = target.closest<HTMLElement>("[data-details-next]");
    if (next?.dataset.detailsNext) { onSelectActivity(next.dataset.detailsNext); return; }

    const goto = target.closest<HTMLElement>("[data-details-goto]");
    if (goto?.dataset.detailsGoto) { onSelectActivity(goto.dataset.detailsGoto); return; }

    const summary = target.closest<HTMLElement>("[data-summary-view]");
    if (summary?.dataset.summaryView) {
      const panel = summary.closest(".cp-detail-panel");
      if (panel) {
        panel.querySelectorAll<HTMLElement>("[data-summary-view]").forEach((button) => {
          const on = button.dataset.summaryView === summary.dataset.summaryView;
          button.classList.toggle("is-active", on);
          button.setAttribute("aria-pressed", on ? "true" : "false");
        });
        panel.querySelectorAll<HTMLElement>("[data-summary-panel]").forEach((section) => {
          section.hidden = section.dataset.summaryPanel !== summary.dataset.summaryView;
        });
      }
      return;
    }

    if (target.closest("[data-details-customize-open]")) { openDialog(); return; }

    const chosen = target.closest<HTMLElement>("[data-customize-tab]");
    if (chosen?.dataset.customizeTab && chosen.dataset.customizeSide) {
      const state = customize();
      const id = chosen.dataset.customizeTab as ActivityDetailsTabId;
      if (chosen.dataset.customizeSide === "available") {
        state.selectedAvailable = id;
        state.selectedDisplay = null;
      } else {
        state.selectedDisplay = id;
        state.selectedAvailable = null;
      }
      redrawDialog();
      return;
    }
    if (target.closest("[data-customize-add]")) {
      const state = customize();
      if (state.selectedAvailable) {
        state.display.push(state.selectedAvailable);
        state.selectedAvailable = null;
        redrawDialog();
      }
      return;
    }
    if (target.closest("[data-customize-remove]")) {
      const state = customize();
      if (state.selectedDisplay && state.display.length > 1) {
        state.display = state.display.filter((id) => id !== state.selectedDisplay);
        state.selectedDisplay = null;
        redrawDialog();
      }
      return;
    }
    if (target.closest("[data-customize-up]")) { moveDisplay(-1); return; }
    if (target.closest("[data-customize-down]")) { moveDisplay(1); return; }
    if (target.closest("[data-customize-add-all]")) {
      const state = customize();
      const shown = new Set(state.display);
      state.display = [...state.display, ...allActivityTabIds().filter((id) => !shown.has(id))];
      state.selectedAvailable = null;
      state.selectedDisplay = null;
      redrawDialog();
      return;
    }
    if (target.closest("[data-customize-remove-all]")) {
      const state = customize();
      state.display = state.display.slice(0, 1);
      state.selectedDisplay = null;
      redrawDialog();
      return;
    }
    if (target.closest("[data-customize-default]")) {
      customizeRuntime.set(host, {
        display: [...allActivityTabIds()],
        selectedAvailable: null,
        selectedDisplay: null,
      });
      redrawDialog();
      return;
    }
    if (target.closest("[data-details-customize-apply]")) { applyDisplay(true); return; }
    if (target.closest("[data-details-customize-ok]")) { applyDisplay(false); closeDialog(); return; }
    if (target.closest("[data-details-customize-close]")) {
      customizeRuntime.delete(host);
      closeDialog();
      return;
    }
  });

  const contextTabFor = (target: HTMLElement | null): string | null => {
    const panel = target?.closest<HTMLElement>("[data-detail-panel]");
    const button = target?.closest<HTMLElement>("[data-detail-tab]");
    return panel?.dataset.detailPanel ?? button?.dataset.detailTab ?? null;
  };

  const openDetailsContextMenu = (x: number, y: number, anchor: HTMLElement | null, tab: string | null, focusFirst = true): void => {
    const runtime = detailsRuntime.get(host);
    if (!runtime) return;
    const locale = runtime.input.locale;
    const commandTab = (command: string): DetailColumnTab | null => {
      switch (command) {
        case "customize-steps-columns": return "steps";
        case "customize-predecessor-columns": return "predecessors";
        case "customize-successor-columns": return "successors";
        case "customize-expense-columns": return "expenses";
        default: return null;
      }
    };
    openContextMenu({
      x,
      y,
      anchor,
      focusFirst,
      kind: "activity-details",
      label: t(locale, "Activity Details", "جزئیات فعالیت"),
      direction: locale === "fa" ? "rtl" : "ltr",
      items: activityDetailsContextCommands(tab).map((item) => ({
        command: item.command,
        label: t(locale, ...industrySayArgs(item.label.en, item.label.fa)),
        icon: item.icon,
      })),
      onCommand: (command) => {
        if (command === "customize-details") {
          openDialog();
          return;
        }
        const columnTab = commandTab(command);
        if (columnTab) openColumnsDialog(columnTab);
      },
    });
  };

  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;
    if (target.closest("[data-columns-default]")) {
      columnsSelection = new Set(DETAIL_TAB_COLUMNS[columnsTab].map((column) => column.id));
      redrawColumnsDialog();
      return;
    }
    if (target.closest("[data-columns-cancel]")) {
      closeColumnsDialog();
      return;
    }
    if (target.closest("[data-columns-ok]")) {
      applyColumns();
    }
  });

  host.addEventListener("change", (event) => {
    const option = (event.target as HTMLElement | null)?.closest<HTMLInputElement>("[data-column-option]");
    if (!option?.dataset.columnOption) return;
    if (option.checked) columnsSelection.add(option.dataset.columnOption);
    else columnsSelection.delete(option.dataset.columnOption);
    syncColumnsOk();
  });

  // Version 26 documents right-clicking the Activity Details tab area to open
  // Customize Activity Details. The menu is a viewport portal so it appears at
  // the pointer even though this pane clips its children.
  host.addEventListener("contextmenu", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;
    if (target.closest("[data-details-customize-dialog]")) return;
    event.preventDefault();
    openDetailsContextMenu(event.clientX, event.clientY, target.closest<HTMLElement>("[data-detail-tab]") ?? host, contextTabFor(target), false);
  });

  host.addEventListener("keydown", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;
    if (event.key === "Enter" || event.key === " ") {
      const row = target.closest<HTMLElement>("[data-wps-doc-row]");
      if (row) {
        event.preventDefault();
        row.click();
        return;
      }
    }
    if (event.key !== "ContextMenu" && !(event.shiftKey && event.key === "F10")) return;
    if (target.closest("[data-details-customize-dialog]")) return;
    event.preventDefault();
    const anchor = target.closest<HTMLElement>("[data-detail-tab], .cp-details-head") ?? host;
    const point = anchorPoint(anchor);
    openDetailsContextMenu(point.x, point.y, anchor, contextTabFor(target));
  });
}
