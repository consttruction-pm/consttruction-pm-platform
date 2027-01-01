import type { DesktopCommand, LocalizedLabel } from "./workspace-desktop-shell.js";
// Type-only: the Dissolve precondition shape is the client contract's own
// (apps/web/src/activity-dissolve.ts::dissolveRefusal).
import type { DissolveRefusal } from "./activity-dissolve.js";
import type { WorkspaceMenuKey } from "./workspace-model.js";
import type { WorkspaceIconName } from "./workspace-icons.js";
// Value import on purpose: the ids are read while the registry is built, not merely typed.
import { ICON_FIRST_RUN_HIDDEN_IDS } from "./toolbar-icon-first-run.generated.js";
// Type-only: the rails are rendered by workspace-view.ts, so a value import here would be a cycle.
import type { WorkspaceTopLayout } from "./workspace-view.js";

/**
 * One authoritative command registry for both tool rails.
 *
 * A command is defined exactly once. A definition may be placed in more than
 * one toolbar family (Version 26 repeats standard commands across toolbars),
 * but the id, label, icon, target and enabled rules never diverge because both
 * rails read this table.
 */

export type ToolbarRailId = "left" | "right" | "floating";

export type ToolbarFamilyDefinition = {
  id: string;
  label: LocalizedLabel;
  rail: Exclude<ToolbarRailId, "floating">;
  /** Shown in the Customize dialog and the toolbar context menu. */
  description: LocalizedLabel;
  /**
   * Help v26 Ch.2 closes each of its eighteen toolbar sections with whether the toolbar is on screen when the
   * workspace first opens. Six sections print "By default, this toolbar is not displayed." and the twelve others
   * in the chapter print the opposite, Enterprise included. An unset field here means displayed, which is what
   * those twelve say. workspace-toolbar-rails.test.ts re-measures the split from the corpus.
   */
  defaultVisible?: boolean;
};

// CB-62b: five families carry defaultVisible: false because Help v26 Ch.2 closes their section with "By default,
// this toolbar is not displayed." - Administrator :4106, Find :5039, Dictionaries :4300, Publish :5475 and Reports
// :5520 (CUBI's standard-reports family is that toolbar: its icons are Tools > Report Wizard :5590, Report Groups
// :5600 and Batch Reports :5616). The chapter prints the sentence six times; the sixth is the Action toolbar
// (:4034), and CUBI has no such family. Help's Action icons are Import, Export, Check In and Check Out, which the
// registry places under project-tools and tools, while the family named "action" here holds CUBI's own contextual
// rail toggles (comments, notebook, record details, suggested actions, assistant, help). Hiding that family because
// a differently-meant toolbar shares its name would take working controls off the rail, so the row is booked as a
// divergence instead. workspace-toolbar-rails.test.ts re-measures all of this from the corpus.
export const TOOLBAR_FAMILIES: readonly ToolbarFamilyDefinition[] = [
  // Left rail: navigation destinations and creation verbs. The rail is a tool
  // rail, not a hard-coded menu: every entry below is a registry command.
  { id: "navigation", rail: "left", label: { en: "Navigation", fa: "پیمایش" }, description: { en: "Open project windows", fa: "بازکردن پنجره‌های پروژه" } },
  { id: "project", rail: "left", label: { en: "Project", fa: "پروژه" }, description: { en: "Project-level actions", fa: "اقدامات سطح پروژه" } },
  { id: "planning", rail: "left", label: { en: "Planning", fa: "برنامه‌ریزی" }, description: { en: "Schedule, WBS and activity planning", fa: "زمان‌بندی، WBS و برنامه‌ریزی فعالیت" } },
  { id: "resources-cost", rail: "left", label: { en: "Resources & Cost", fa: "منابع و هزینه" }, description: { en: "Create resources, roles, expenses and thresholds", fa: "ایجاد منابع، نقش‌ها، هزینه‌ها و آستانه‌ها" } },
  { id: "information", rail: "left", label: { en: "Information", fa: "اطلاعات" }, description: { en: "Documents, risks and issues", fa: "اسناد، ریسک‌ها و مسائل" } },
  { id: "administration", rail: "left", label: { en: "CUBI Administration", fa: "مدیریت CUBI" }, description: { en: "Forms, preferences and administration", fa: "فرم‌ها، ترجیحات و مدیریت" } },

  // Right rail: the Version 26 toolbar families.
  { id: "project-tools", rail: "right", label: { en: "Project Tools", fa: "ابزارهای پروژه" }, description: { en: "Interchange and project tooling", fa: "تبادل داده و ابزارهای پروژه" } },
  { id: "assign", rail: "right", label: { en: "Assign", fa: "تخصیص" }, description: { en: "Assign resources and roles", fa: "تخصیص منابع و نقش‌ها" } },
  { id: "edit", rail: "right", label: { en: "Edit", fa: "ویرایش" }, description: { en: "Selection, linking and layout history", fa: "انتخاب، پیوند و تاریخچهٔ چیدمان" } },
  { id: "layout", rail: "right", label: { en: "Layout", fa: "چیدمان" }, description: { en: "Layout, columns, bars and preferences", fa: "چیدمان، ستون‌ها، میله‌ها و ترجیحات" } },
  { id: "print", rail: "right", label: { en: "Print", fa: "چاپ" }, description: { en: "Print the current view", fa: "چاپ نمای جاری" } },
  { id: "action", rail: "right", label: { en: "Action", fa: "اقدام" }, description: { en: "Contextual workspace actions", fa: "اقدامات زمینه‌ای محیط کار" } },
  { id: "administrator", rail: "right", label: { en: "Administrator", fa: "مدیر" }, description: { en: "User and workspace administration", fa: "مدیریت کاربر و محیط کار" }, defaultVisible: false },  // CB-62b: "Administrator Toolbar", pages.txt:4106 (sentence wraps)
  { id: "bottom-layout", rail: "right", label: { en: "Bottom Layout", fa: "چیدمان پایین" }, description: { en: "Choose the bottom pane", fa: "انتخاب پنل پایین" } },
  // Help v26 Ch.2 prints "Bottom Layout Toolbar" (:4240, printed p.49 of 93) before "Top Layout Toolbar"
  // (:6005, printed pp.78-79 of 93), so the two families keep the corpus order on the rail.
  { id: "top-layout", rail: "right", label: { en: "Top Layout", fa: "چیدمان بالا" }, description: { en: "Choose the top pane", fa: "انتخاب پنل بالا" } },
  { id: "display", rail: "right", label: { en: "Display", fa: "نمایش" }, description: { en: "Zoom, hierarchy and chart display", fa: "بزرگ‌نمایی، سلسله‌مراتب و نمایش نمودار" } },
  { id: "find", rail: "right", label: { en: "Find", fa: "یافتن" }, description: { en: "Find and select activities", fa: "یافتن و انتخاب فعالیت‌ها" }, defaultVisible: false },  // CB-62b: "Find Toolbar", pages.txt:5039
  { id: "dictionaries", rail: "right", label: { en: "Dictionaries", fa: "واژه‌نامه‌ها" }, description: { en: "Codes and user-defined fields", fa: "کدها و فیلدهای سفارشی" }, defaultVisible: false },  // CB-62b: "Dictionaries Toolbar", pages.txt:4300
  { id: "publish", rail: "right", label: { en: "Publish", fa: "انتشار" }, description: { en: "Publish the project view", fa: "انتشار نمای پروژه" }, defaultVisible: false },  // CB-62b: "Publish Toolbar", pages.txt:5475
  { id: "standard-reports", rail: "right", label: { en: "Standard Reports", fa: "گزارش‌های استاندارد" }, description: { en: "Reports and tracking", fa: "گزارش‌ها و رهگیری" }, defaultVisible: false },  // CB-62b: "Reports Toolbar", pages.txt:5520
  { id: "tools", rail: "right", label: { en: "Tools", fa: "ابزارها" }, description: { en: "Schedule, formula and data tools", fa: "زمان‌بندی، فرمول و ابزارهای داده" } },
  { id: "activity", rail: "right", label: { en: "Activity", fa: "فعالیت" }, description: { en: "Edit the selected activity", fa: "ویرایش فعالیت انتخاب‌شده" } },
  { id: "critical-check", rail: "right", label: { en: "Critical Check", fa: "بررسی بحرانی" }, description: { en: "Critical path hierarchy and scheduling", fa: "سلسله‌مراتب مسیر بحرانی و زمان‌بندی" } },
  { id: "schedule", rail: "right", label: { en: "Schedule", fa: "زمان‌بندی" }, description: { en: "Run and inspect the schedule", fa: "اجرا و بررسی زمان‌بندی" } },
];

export const TOOLBAR_FAMILY_IDS: readonly string[] = TOOLBAR_FAMILIES.map((family) => family.id);

export function toolbarFamily(id: string): ToolbarFamilyDefinition | null {
  return TOOLBAR_FAMILIES.find((family) => family.id === id) ?? null;
}

export type ToolbarCapabilities = {
  hasWbs: boolean;
  hasSelectedActivity: boolean;
  hasMultiSelection: boolean;
  hasActivities: boolean;
  hasRelationships: boolean;
  /**
   * Help's Dissolve precondition for the selected row, read off the relationships the host
   * loaded (apps/web/src/activity-dissolve.ts::dissolveRefusal): `null` when the activity has
   * both a predecessor and a successor, otherwise the half that is missing
   * (pages.txt:11287-11288). Undefined means the host did not measure this row, which is
   * the case `selectedDissolvable` below answers.
   */
  dissolveRefusal?: DissolveRefusal | null;
  selectedDissolvable?: boolean; // Help p.16: the selected row holds a link in and a link out.
  hasLayout: boolean;
  canUndoLayout: boolean;
  canRedoLayout: boolean;
  groupByWbs: boolean;
  canAdminister: boolean;
  canOpenFieldChooser: boolean;
  /** Stored assignment periods, the same fact the View menu's Show-on-Top rows read (main.ts:5964). */
  hasAssignmentPeriods?: boolean;
};

export type ToolbarContext = {
  activeWindow: WorkspaceMenuKey;
  locale: string;
  capabilities: ToolbarCapabilities;
  detailsVisible?: boolean;
  ganttVisible?: boolean;
  lineNumbers?: boolean;
  /**
   * The layout the Activities window currently paints on top, read through
   * `readWorkspaceTopLayout` so the rail's checked state and the View menu and the
   * Layout Options bar cannot disagree. Undefined outside the Activities window.
   */
  activityTopLayout?: WorkspaceTopLayout;
  /** Help Ch.2 :6040-6042: the Top Layout toolbar's relationship-lines icon mirrors the Gantt's own state. */
  ganttRelationships?: boolean;
  /**
   * CB-69: Help Ch.2's Tools toolbar row (:3155-3162, printed p.32 of 93) is a toggle, so the rail's
   * checked state is the same `progressSpotlight` field the View menu row reads
   * (workspace-desktop-shell.ts:1751 reads it, :653 declares it). Undefined outside a state that can spotlight.
   */
  progressSpotlight?: boolean;
  /**
   * The band Help's sentence measures — `{ from, to }` between the stored data date and the new one.
   * Its absence is the honest reason the icon greys out: with no data date there is no curtain to paint.
   */
  spotlightBand?: { from: string; to: string; increments: number } | null;
};

export type ToolbarCommandTarget =
  | { kind: "command"; command: DesktopCommand }
  | { kind: "window"; window: WorkspaceMenuKey }
  | { kind: "rail"; action: string }
  | { kind: "fullscreen" }
  /**
   * There is no behaviour to run. TB-FUNC-03 added this state because four rows used to carry the
   * nearest working command as their target - `edit.fill-down` named `edit.select-all`,
   * `publish.pdf` and `publish.excel` named `file.print`, `project.additional-activities` named
   * `workspace.refresh` - while sitting permanently disabled. Today that is invisible:
   * `targetAttributes` in workspace-toolbar-view.ts emits no dispatch attribute for a disabled
   * button, so nothing can fire the stand-in, and the button ships `aria-disabled` with the reason
   * in its title. But the registry was still asserting a false equivalence - Fill Down *is* Select
   * All - and the invariant test skipped a row that "is never enabled", so the first commit to
   * soften one `always(...)` reason would have lit a control that runs something else. `none` is
   * the only target a row may hold with no behaviour, and workspace-toolbar-rails.test.ts pins
   * that such a row stays disabled in every window, which is what makes it unreachable.
   */
  | { kind: "none" };

export type ToolbarCommandAction =
  | "move"
  | "hide"
  | "rename"
  | "style"
  | "group"
  | "reset";

export type ToolbarCommandDefinition = {
  id: string;
  label: LocalizedLabel;
  tooltip: LocalizedLabel;
  icon: WorkspaceIconName;
  families: readonly string[];
  target: ToolbarCommandTarget;
  /** Windows where the command is meaningful; elsewhere it is disabled with a reason. */
  windows?: readonly WorkspaceMenuKey[];
  /** Only a session with the administrator role can use the command. */
  adminOnly?: boolean;
  defaultVisible: boolean;
  active?: (context: ToolbarContext) => boolean;
  /** A null result means enabled. */
  disabledReason?: (context: ToolbarContext) => LocalizedLabel | null;
  /** Customizations the command supports in its icon context menu. */
  actions?: readonly ToolbarCommandAction[];
};

const ALL_ACTIONS: readonly ToolbarCommandAction[] = ["move", "hide", "rename", "style", "group", "reset"];

const reason = (en: string, fa: string): LocalizedLabel => ({ en, fa });
const always = (label: LocalizedLabel) => () => label;

// Honest, stable reasons reused by several commands. A disabled button always
// says why it cannot run; none of these commands is presented as operational.
const R = {
  selection: reason("Select an activity in the grid first", "ابتدا یک فعالیت را در جدول انتخاب کنید"),
  activities: reason("Load activities in the Activities window first", "ابتدا فعالیت‌ها را در پنجرهٔ فعالیت‌ها بارگذاری کنید"),
  fillDown: reason("Fill Down needs editable table cells; edit each activity in Activity Details", "پرکردن به پایین به سلول‌های ویرایش‌پذیر نیاز دارد؛ هر فعالیت را در جزئیات فعالیت ویرایش کنید"),
  // CB-32 (ENG-KEY-K023): Help defines Edit > Dissolve as deleting the selected activity and
  // joining its predecessor to its successors (docs/reference/help/engineering-v26/pages.txt:2920-2926,
  // chord Alt-E, O at :2077, window column "Activities"). The earlier string on this row described
  // dissolving a WBS band, which is not Help's command, and claimed the capability had no server
  // contract at all. Both halves were wrong: the atomic engine is on main
  // (src/construction_pm/activity_dissolve_api.py, tested by tests/test_activity_dissolve_api.py),
  // and its HTTP family now answers the canonical path. dissolve_routes.py takes the tenant, the
  // project and the revision from the opened session rather than from the body, and
  // production_composition.py mounts it, so the WSGI dispatcher hands it the full
  // /api/projects/<id>/p6/activities/<id>/dissolve path (src/construction_pm/http/wsgi.py:163-171)
  // and it replies. Served end to end in tests/test_dissolve_production_composition.py: the POST
  // dissolves the row and the store holds the rejoined link, Retain lag carries both sides of the
  // row into that link, a reader is refused, and another tenant's rows stay where they are.
  dissolve: reason("Help's Dissolve deletes the selected activity and rejoins its predecessor to its successors; the row needs an activity that holds both, so its links can be rejoined", "Dissolve در Help فعالیت انتخاب‌شده را حذف و پیشین آن را به پسین‌هایش وصل می‌کند؛ ردیف فعالیتی می‌خواهد هم پیش‌نیاز و هم پس‌نیاز داشته باشد تا پیوندهایش دوباره وصل شوند"),
  // When the host hands the measured refusal (apps/web/src/main.ts reads it off the
  // relationships this session loaded) the row names the half that is missing instead of
  // repeating the precondition, worded exactly as workspace-desktop-shell.ts words it so
  // the rail and the Edit menu cannot disagree.
  dissolveNoPredecessor: reason("Dissolve needs a predecessor and a successor; the selected activity has no predecessor", "انحلال به پیشین و پسین نیاز دارد؛ فعالیت انتخاب‌شده پیشین ندارد"),
  dissolveNoSuccessor: reason("Dissolve needs a predecessor and a successor; the selected activity has no successor", "انحلال به پیشین و پسین نیاز دارد؛ فعالیت انتخاب‌شده پسین ندارد"),
  dissolveLinksUnknown: reason("Dissolve needs the selected activity's relationships; this window has not loaded them", "انحلال به روابط فعالیت انتخاب‌شده نیاز دارد؛ این پنجره روابط را بارگذاری نکرده است"),
  additional: reason("CUBI keeps one canonical Activities window per project; use the window tabs instead of a second table", "CUBI برای هر پروژه یک پنجرهٔ فعالیت متعارف نگه می‌دارد؛ به‌جای جدول دوم از زبانه‌های پنجره استفاده کنید"),
  // Chapter 2 audit rule: a disabled command states why it is disabled and where the
  // capability actually lives. A blanket "not available yet" is only allowed when no
  // shipped surface provides the behaviour, so each reason below names the surface or
  // the missing server contract the audit found.
  // CB-34: this reason went out with the row that used it. The currency dictionary is
  // served (administration_api.py:462-582, project_lifecycle_routes.py:7372 GET and :7392 POST,
  // tests/test_admin_currencies_v26.py), so no rail row may claim otherwise.
  // CB-36: these two "no stored contract yet" reasons went out with the rows that
  // used them. They were false: `p6_code_definition` carries a free-text
  // `subject_area` column (`subject_area: str` at p6_code_repository.py:33, NOT NULL at
  // :78, indexed at :83) and the deployed POST /p6/codes forwards whatever area the
  // client names
  // (project_lifecycle_routes.py:9825), so Resource Codes and Project Codes are
  // the same stored dictionary read through another area.
  // CB-15: report generation itself is served (`p6-report-api.v1` stores
  // definitions, runs them and exports the result), so the blanket "reports are
  // not available" reason would contradict the product. The organising half
  // shipped too - Report Groups and Batch Reports hold stored contracts and
  // their rows run dialogs - so their reasons are gone with the dead rows.
  publish: reason("Publishing to PDF or Excel is not implemented in this workspace", "انتشار به PDF یا Excel در این محیط کار پیاده‌سازی نشده است"),
  admin: reason("Requires the project administrator role", "به نقش مدیر پروژه نیاز دارد"),
  activitiesWindow: reason("Switch to the Activities window to use this command", "برای استفاده از این فرمان به پنجرهٔ فعالیت‌ها بروید"),
  layout: reason("This project has no saved layout to write", "این پروژه چیدمان ذخیره‌شده‌ای برای نوشتن ندارد"),
  fields: reason("No saved field layout is available for this project", "چیدمان فیلد ذخیره‌شده‌ای برای این پروژه در دسترس نیست"),
  undo: reason("No earlier layout change is available", "تغییر قبلی چیدمان در دسترس نیست"),
  redo: reason("No layout change to reapply", "تغییری برای اعمال دوباره وجود ندارد"),
  wbs: reason("Create a WBS element before adding activities", "پیش از افزودن فعالیت، یک عنصر WBS بسازید"),
  wbsGroup: reason("Group the activity table by WBS to use hierarchy commands", "برای فرمان‌های سلسله‌مراتب، جدول فعالیت را بر اساس WBS گروه‌بندی کنید"),
  multi: reason("Select at least two activities to unlink", "برای قطع پیوند، دست‌کم دو فعالیت را انتخاب کنید"),
  relationships: reason("This project has no persisted relationships", "این پروژه رابطهٔ ذخیره‌شده‌ای ندارد"),
  // Same wording the View menu row ships (workspace-desktop-shell.ts:879), so the rail and the menu
  // cannot describe the missing data differently.
  assignmentPeriods: reason("This project stores no assignment periods to show", "این پروژه دورهٔ تخصیصی برای نمایش ذخیره نکرده است"),
  // CB-69: these two sentences are the View menu row's own (workspace-desktop-shell.ts:944-945), kept
  // word-for-word here so the rail and the menu cannot describe the missing data differently.
  spotlightNoGantt: reason("Progress Spotlight highlights rows in the Gantt Chart; show the Gantt pane first", "نورافکن پیشرفت ردیف‌ها را در نمودار گانت پررنگ می‌کند؛ ابتدا پنل گانت را نمایش دهید"),
  spotlightNoDataDate: reason("Progress Spotlight measures from the project's Data Date; this project exposes none yet", "نورافکن پیشرفت را از تاریخ دادهٔ پروژه می‌سنجد؛ این پروژه هنوز تاریخ داده‌ای ندارد"),
  noActivities: reason("Load activities in the Activities window first", "ابتدا فعالیت‌ها را در پنجرهٔ فعالیت‌ها بارگذاری کنید"),
};

const scheduleOnly: readonly WorkspaceMenuKey[] = ["schedule"];
const chartWindows: readonly WorkspaceMenuKey[] = ["schedule", "wbs"];

function whenWindow(windows?: readonly WorkspaceMenuKey[], base?: (context: ToolbarContext) => LocalizedLabel | null) {
  return (context: ToolbarContext): LocalizedLabel | null => {
    if (windows && !windows.includes(context.activeWindow)) return R.activitiesWindow;
    return base ? base(context) : null;
  };
}

const cmd = (
  id: string,
  label: LocalizedLabel,
  icon: WorkspaceIconName,
  families: readonly string[],
  target: ToolbarCommandTarget,
  extra: Partial<ToolbarCommandDefinition> = {},
): ToolbarCommandDefinition => ({
  id,
  label,
  tooltip: extra.tooltip ?? label,
  icon,
  families,
  target,
  // CB-62c: Help v26 Ch.2 prints a "Displays by default?" cell per button, and eleven of those cells read "No"
  // against a command this registry carries. The list is generated from the Help text layer by
  // docs/qa/tools/v26-help-parity-audit/help-icon-first-run.mjs --emit, so the first-run default is derived rather
  // than typed here; `extra` below still wins, which is how the Top Layout row that Help describes in prose
  // (see top.usage-spreadsheet) keeps its own value.
  defaultVisible: !ICON_FIRST_RUN_HIDDEN_IDS.includes(id),
  actions: ALL_ACTIONS,
  ...extra,
});

const win = (window: WorkspaceMenuKey): ToolbarCommandTarget => ({ kind: "window", window });
const run = (command: DesktopCommand): ToolbarCommandTarget => ({ kind: "command", command });
const rail = (action: string): ToolbarCommandTarget => ({ kind: "rail", action });
/** TB-FUNC-03: the target a row carries when no behaviour exists; see the `none` state above. */
const noTarget = (): ToolbarCommandTarget => ({ kind: "none" });

export const TOOLBAR_COMMANDS: readonly ToolbarCommandDefinition[] = [
  // Left rail — navigation destinations.
  cmd("nav.all", { en: "All Menus", fa: "همهٔ منوها" }, "group", ["navigation"], rail("navigation"), { tooltip: { en: "Open every menu and category", fa: "بازکردن همهٔ منوها و دسته‌ها" } }),
  cmd("nav.projects", { en: "Projects", fa: "پروژه‌ها" }, "portfolio", ["navigation"], win("project")),
  cmd("nav.wbs", { en: "WBS", fa: "ساختار شکست" }, "wbs", ["navigation"], win("wbs")),
  cmd("nav.activities", { en: "Activities", fa: "فعالیت‌ها" }, "activity", ["navigation"], win("schedule")),
  cmd("nav.progress", { en: "Progress", fa: "پیشرفت" }, "progress", ["navigation"], win("progress")),
  cmd("nav.resources", { en: "Resources", fa: "منابع" }, "resource", ["navigation"], win("resources")),
  cmd("nav.assignments", { en: "Assignments", fa: "تخصیص‌ها" }, "assignment", ["navigation"], win("assignments")),
  cmd("nav.calendars", { en: "Calendars", fa: "تقویم‌ها" }, "calendar", ["navigation"], win("calendars")),
  cmd("nav.roles", { en: "Roles", fa: "نقش‌ها" }, "roles", ["navigation"], win("roles")),
  cmd("nav.cost", { en: "Cost", fa: "هزینه" }, "money", ["navigation"], win("cost")),
  cmd("nav.expenses", { en: "Expenses", fa: "هزینه‌ها" }, "expense", ["navigation"], win("expenses")),
  cmd("nav.documents", { en: "Documents", fa: "اسناد" }, "documents", ["navigation"], win("documents")),
  cmd("nav.reports", { en: "Reports", fa: "گزارش‌ها" }, "reports", ["navigation"], win("reports")),
  cmd("nav.tracking", { en: "Tracking", fa: "رهگیری" }, "tracking", ["navigation"], win("tracking")),
  cmd("nav.risks", { en: "Risks", fa: "ریسک‌ها" }, "risks", ["navigation"], win("risks")),
  cmd("nav.issues", { en: "Issues", fa: "مسائل" }, "issues", ["navigation"], win("issues")),
  cmd("nav.thresholds", { en: "Thresholds", fa: "آستانه‌ها" }, "thresholds", ["navigation"], win("thresholds")),
  cmd("nav.control", { en: "Control", fa: "کنترل" }, "control", ["navigation"], win("control")),
  cmd("nav.settings", { en: "Settings", fa: "تنظیمات" }, "settings", ["navigation"], win("settings")),
  cmd("nav.administration", { en: "Administration", fa: "مدیریت" }, "administration", ["navigation"], win("administration")),
  cmd("nav.exchange", { en: "Import / Export", fa: "ورود / خروجی" }, "exchange", ["navigation"], win("exchange")),
  cmd("nav.backup", { en: "Backup / Recovery", fa: "پشتیبان‌گیری / بازیابی" }, "backup", ["navigation"], win("backup")),

  // Left rail — project and planning actions.
  cmd("project.properties", { en: "Project Properties", fa: "مشخصات پروژه" }, "project", ["project"], run("project.settings")),
  // Help p.68 Project > Set Default Project. The platform has no session-default
  // field, so the command writes the same browser-local, per-user register the
  // recent projects use, and bootstrap still re-checks the stored id against the
  // projects this session is authorized to open. That is a real effect, so the
  // rail button runs it instead of sitting disabled.
  cmd("project.set-default", { en: "Set Default Project", fa: "تنظیم پروژهٔ پیش‌فرض" }, "project", ["project"], run("project.set-default"), { tooltip: { en: "Open this project first in this browser", fa: "این پروژه را نخستین بازشدنی در همین مرورگر می‌کند" } }),
  cmd("project.interchange", { en: "Import / Export", fa: "ورود / خروجی" }, "exchange", ["project-tools", "tools", "project"], run("project.interchange")),
  // Help v26 pages.txt:2832 and :2849 document File > Check In and File > Check Out as the two
  // wizard launches, and pages.txt:4033/4062/4066 put both on the Action toolbar under
  // "File > Check In" / "File > Check Out". The rail buttons run the same commands the menu rows do,
  // which open the Ch.13 wizard in workspace-remote-exchange.ts; the wizard itself decides whether a
  // project is open or already leased, so these rows are not pre-disabled. Persian reuses the
  // checkout glossary the General tab already ships (bootstrap-labels.ts:293 "قفل کردن" /
  // :294 "باز کردن قفل") instead of inventing a second word for the same lease.
  cmd("project.check-out", { en: "Check Out", fa: "قفل کردن" }, "lock", ["project-tools", "tools"], run("file.check-out"), { tooltip: { en: "Start the Check Out wizard", fa: "ویزارد Check Out را باز می‌کند" } }),
  cmd("project.check-in", { en: "Check In", fa: "باز کردن قفل" }, "unlock", ["project-tools", "tools"], run("file.check-in"), { tooltip: { en: "Start the Check In wizard", fa: "ویزارد Check In را باز می‌کند" } }),
  // Help chapter 2 puts "Baselines" on the Project Toolbar and in the Project
  // menu. The baseline surface is real: workspace-cost.ts renders the stored
  // baselines and the capture form that POSTs /p6/baselines/capture, main.ts reads
  // them through loadBaselines and paints the baseline bars, and
  // capability-inheritance.ts records Baselines as PARTIAL. Keeping this rail button
  // disabled with "not available yet" contradicted the shipped behaviour, so it opens
  // the page where the command lives.
  cmd("project.baselines", { en: "Baselines", fa: "خطوط مبنا" }, "baseline", ["project-tools", "project"], win("cost"), { tooltip: { en: "Stored baselines and schedule capture", fa: "مبنای ذخیره‌شده و ثبت زمان‌بندی" } }),
  cmd("project.additional-activities", { en: "Additional Activities View", fa: "نمای فعالیت‌های بیشتر" }, "activity", ["project-tools"], noTarget(), { disabledReason: always(R.additional) }),
  cmd("planning.add-wbs", { en: "Add WBS", fa: "افزودن WBS" }, "tree", ["planning", "activity"], run("project.add-wbs")),
  cmd("planning.add-activity", { en: "Add Activity", fa: "افزودن فعالیت" }, "plus", ["planning", "activity"], run("project.add-activity"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasWbs ? null : R.wbs)) }),
  cmd("planning.collapse-to", { en: "Collapse To", fa: "بستن تا" }, "collapseTo", ["planning", "critical-check"], run("view.collapse-to"), { windows: chartWindows, disabledReason: whenWindow(chartWindows, (context) => (context.capabilities.hasWbs && context.capabilities.groupByWbs ? null : R.wbsGroup)) }),

  // Left rail — creation verbs.
  cmd("resources.create", { en: "New Resource", fa: "منبع جدید" }, "resource", ["resources-cost", "assign"], run("resource.create")),
  cmd("assignments.create", { en: "New Assignment", fa: "تخصیص جدید" }, "assignment", ["resources-cost", "assign"], run("assignment.create")),
  cmd("roles.create", { en: "New Role", fa: "نقش جدید" }, "roles", ["resources-cost"], run("role.create")),
  cmd("expenses.create", { en: "New Expense", fa: "هزینهٔ جدید" }, "expense", ["resources-cost"], run("expense.create")),
  cmd("thresholds.create", { en: "New Threshold", fa: "آستانهٔ جدید" }, "thresholds", ["resources-cost"], run("threshold.create")),
  cmd("calendars.create", { en: "New Calendar", fa: "تقویم جدید" }, "calendar", ["resources-cost"], run("calendar.create")),
  cmd("documents.create", { en: "New Document", fa: "سند جدید" }, "documents", ["information"], run("document.create")),
  cmd("risks.create", { en: "New Risk", fa: "ریسک جدید" }, "risks", ["information"], run("risk.create")),
  cmd("issues.create", { en: "New Issue", fa: "مسئلهٔ جدید" }, "issues", ["information"], run("issue.create")),
  cmd("forms.open", { en: "Form Builder", fa: "فرم‌ساز" }, "forms", ["tools", "administration"], run("forms.open")),

  // Right rail — Project Tools.
  cmd("tools.refresh", { en: "Refresh", fa: "به‌روزرسانی" }, "refresh", ["project-tools", "tools"], run("workspace.refresh"), { tooltip: { en: "Re-read the project from the server", fa: "خواندن دوبارهٔ پروژه از سرور" } }),

  // Right rail — Assign.
  cmd("assign.activity", { en: "Assign Resources", fa: "تخصیص منابع" }, "link", ["assign"], run("activity.assign-resources"), { windows: ["schedule", "resources", "assignments"], disabledReason: whenWindow(["schedule", "resources", "assignments"], (context) => (context.capabilities.hasSelectedActivity ? null : R.selection)) }),

  // Right rail — Edit.
  cmd("edit.undo", { en: "Undo", fa: "بازگردانی" }, "undo", ["edit"], run("edit.undo"), { disabledReason: (context) => (context.capabilities.canUndoLayout ? null : R.undo) }),
  cmd("edit.redo", { en: "Redo", fa: "تکرار" }, "redo", ["edit"], run("edit.redo"), { disabledReason: (context) => (context.capabilities.canRedoLayout ? null : R.redo) }),
  cmd("edit.select-all", { en: "Select All", fa: "انتخاب همه" }, "check", ["edit", "find"], run("edit.select-all"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasActivities ? null : R.activities)) }),
  cmd("edit.link", { en: "Link", fa: "پیوند" }, "link", ["edit"], run("edit.link"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasSelectedActivity ? null : R.selection)) }),
  cmd("edit.unlink", { en: "Unlink", fa: "قطع پیوند" }, "unlink", ["edit"], run("edit.unlink"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (!context.capabilities.hasMultiSelection ? R.multi : context.capabilities.hasRelationships ? null : R.relationships)) }),
  cmd("edit.fill-down", { en: "Fill Down", fa: "پرکردن به پایین" }, "fill", ["edit"], noTarget(), { windows: scheduleOnly, disabledReason: always(R.fillDown) }),
  // Help's window column for Dissolve is Activities (pages.txt:2920-2926), so the row sits in the
  // schedule window only; the earlier chartWindows scope is what pulled the retired WBS-band reading
  // into the rail. The target is the command itself: main.ts posts the write that
  // apps/web/src/activity-dissolve.ts describes against POST
  // /api/projects/<id>/p6/activities/<activity>/dissolve through activity-dissolve-command.ts,
  // against the family production_composition.py mounts (dissolve_routes.py), which answers the
  // canonical path. The gate is Help's precondition, never a missing route: with the measured
  // refusal the row names the half that is missing, otherwise R.dissolve states Help's rule
  // for the row (pages.txt:11287-11288).
  cmd("edit.dissolve", { en: "Dissolve", fa: "انحلال" }, "dissolve", ["edit"], run("edit.dissolve"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => {
    switch (context.capabilities.dissolveRefusal) {
      case undefined:
        return context.capabilities.selectedDissolvable === true
          ? null
          : (context.capabilities.hasSelectedActivity ? R.dissolve : R.selection);
      case null: return null;
      case "NO_ACTIVITY": return R.selection;
      case "NO_PREDECESSOR": return R.dissolveNoPredecessor;
      case "NO_SUCCESSOR": return R.dissolveNoSuccessor;
      default: return R.dissolveLinksUnknown;
    }
  }) }),

  // Right rail — Layout.
  cmd("layout.open", { en: "Open Layout", fa: "بازکردن چیدمان" }, "folder", ["layout"], run("layout.open"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.canOpenFieldChooser ? null : R.fields)) }),
  // Help Ch.9 reaches the register the same way from the other side: "click the Display Options bar
  // in the Layout window and choose Layout, Open". CUBI has one Display Options rail per window, so
  // the row sits there over the served p6-tracking-layout.v1 register. The schedule window is the
  // only one whose layout the register can describe, hence the same window list as Open Layout, and
  // no capability gates it further: reading the register is what any project member may do.
  cmd("view.tracking-layouts", { en: "Tracking Layouts", fa: "چیدمان‌های رهگیری" }, "panels", ["layout"], run("view.tracking-layouts"), { windows: scheduleOnly, tooltip: { en: "Open the tracking layout register", fa: "بازکردن دفترچهٔ چیدمان‌های رهگیری" }, disabledReason: whenWindow(scheduleOnly) }),
  cmd("layout.save", { en: "Save Layout", fa: "ذخیرهٔ چیدمان" }, "save", ["layout"], run("layout.save"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasLayout ? null : R.layout)) }),
  cmd("layout.save-as", { en: "Save Layout As", fa: "ذخیرهٔ چیدمان با نام" }, "saveAs", ["layout"], run("layout.save-as"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasLayout ? null : R.layout)) }),
  cmd("layout.bars", { en: "Bars", fa: "میله‌ها" }, "bars", ["layout"], run("dialog.bars"), { windows: chartWindows, disabledReason: whenWindow(chartWindows) }),
  cmd("layout.columns", { en: "Columns", fa: "ستون‌ها" }, "columns", ["layout"], run("view.fields"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.canOpenFieldChooser ? null : R.fields)) }),
  cmd("layout.timescale", { en: "Timescale", fa: "مقیاس زمانی" }, "clock", ["layout"], run("dialog.timescale"), { windows: chartWindows, disabledReason: whenWindow(chartWindows) }),
  cmd("layout.filters", { en: "Filters", fa: "فیلترها" }, "filter", ["layout"], run("dialog.filters"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly) }),
  cmd("layout.group-sort", { en: "Group & Sort", fa: "گروه و ترتیب" }, "sort", ["layout"], run("dialog.group-sort"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly) }),
  cmd("layout.group-wbs", { en: "Group by WBS", fa: "گروه‌بندی بر اساس WBS" }, "group", ["layout", "activity"], run("edit.group-wbs"), { windows: scheduleOnly, active: (context) => context.capabilities.groupByWbs, disabledReason: whenWindow(scheduleOnly) }),
  cmd("layout.line-numbers", { en: "Line Numbers", fa: "شمارهٔ ردیف" }, "lineNumbers", ["layout"], run("view.line-numbers"), { windows: scheduleOnly, active: (context) => Boolean(context.lineNumbers), disabledReason: whenWindow(scheduleOnly) }),
  cmd("layout.font-row", { en: "Table Font", fa: "قلم جدول" }, "font", ["layout"], run("dialog.font-row"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly) }),
  cmd("prefs.user", { en: "User Preferences", fa: "ترجیحات کاربر" }, "settings", ["layout", "administrator", "administration"], run("dialog.user-preferences")),

  // Right rail — Administrator. The commands that still have no server contract
  // remain placeholders there, and they belong to the role-gated Administrator
  // group: the Engineering workspace never presents an Environment-wide "Enterprise"
  // toolbar, because environment selection happens in the Personal Workbench.
  // G57530-01 pp. 73-76 give Users its own Admin window. CUBI ships that account
  // dialog as the Administration window's Users tab (apps/web/src/
  // workspace-administration.ts renderUsers over the /p6/users directory), so the
  // rail button runs the same command the Admin menu row and Alt+A, U use instead of
  // deferring to Global Administration, which never served these accounts.
  cmd("enterprise.users", { en: "Users", fa: "کاربران" }, "roles", ["administrator"], run("admin.users"), { adminOnly: true, tooltip: { en: "Open the user accounts window", fa: "بازکردن پنجرهٔ حساب‌های کاربران" } }),
  // Help's "Security Profiles" is the surface that says what a role may do. CUBI
  // answers that with the Administration window's Permission Matrix tab, which is read
  // from the same authorization policy every API call is enforced against
  // (workspace-administration.ts /permission-matrix). The button runs that real
  // command; editing a profile stays a platform-policy change and is reported by the
  // menu row, not by a dead toolbar button.
  cmd("enterprise.security", { en: "Security Profiles", fa: "پروفایل‌های امنیتی" }, "lock", ["administrator"], run("admin.permissions"), { adminOnly: true, tooltip: { en: "Open the role and permission matrix", fa: "بازکردن ماتریس نقش و دسترسی" } }),
  // CB-34: Help v26 documents exactly one Currencies command - "choose Admin,
  // Currencies" (pages.txt:30247-30249, dialog box topic; :4148 the Administrator Toolbar row,
  // which prints "No" under "Displays by default?"; Alt-A, C at :2204) - and admin.currencies
  // below is that command, already a MATCH row
  // (help-toolbar-parity.tsv line 13). This family previously carried a second, invented
  // "enterprise.currencies" row that was permanently greyed on the reason "a currency
  // dictionary has no server contract". The reason was false: administration_api.py:462-582
  // stores the dictionary with G57530-01 §6's fields, project_lifecycle_routes.py:7372 and
  // :7392 serve the read and the write, and tests/test_admin_currencies_v26.py proves the
  // contract (17 tests). Its nominal target was also the wrong command (run("admin.language")).
  // Removing the row deletes a lie, not a capability: nothing in Help, the parity ledger or a
  // stored preference depends on an id that no surface ever dispatched.
  // Help's "Audit History" answers "what changed in this project". CUBI ships that
  // answer as the Administration window's Audit tab, which reads the project trail
  // from GET /api/projects/<id>/audit (apps/web/src/workspace-administration.ts
  // loadProjectAudit, asserted by workspace-administration.test.ts). The rail button
  // runs the same command the Admin menu row uses instead of claiming no surface.
  cmd("enterprise.audit", { en: "Audit History", fa: "تاریخچهٔ ممیزی" }, "book", ["administrator"], run("admin.audit"), { adminOnly: true, tooltip: { en: "Open the project audit history", fa: "بازکردن تاریخچهٔ ممیزی پروژه" } }),
  // The UDF definition editor is the Administration window's User Defined Fields
  // tab over the versioned /p6/udfs route; values remain editable in Activity
  // Details. The rail opens that one canonical surface.
  cmd("enterprise.udfs", { en: "User-Defined Fields", fa: "فیلدهای سفارشی" }, "columns", ["dictionaries"], run("admin.udfs"), { adminOnly: true, tooltip: { en: "Define user-defined fields", fa: "تعریف فیلدهای سفارشی" } }),

  // Right rail — Print.
  cmd("print.print", { en: "Print", fa: "چاپ" }, "print", ["print", "standard-reports"], run("file.print")),
  // Help's Page Setup writes the printed page. The dialog stores paper, orientation
  // and margins per user and project and applies them as the @page rules the
  // browser's print pass reads, so the button runs that command instead of being
  // disabled with "a separate page-setup surface is not implemented".
  cmd("print.page-setup", { en: "Page Setup", fa: "تنظیم صفحه" }, "print", ["print"], run("dialog.page-setup"), { tooltip: { en: "Set the paper, orientation and margins used for printing", fa: "تعیین کاغذ، جهت و حاشیه‌های چاپ" } }),
  // Help p.66 also lists File > Print Setup on this toolbar. P6 opens the operating
  // system's printer dialog there; the browser's print sheet - which `file.print`
  // already opens - is that dialog, so the rail runs the existing path.
  cmd("print.print-setup", { en: "Print Setup", fa: "تنظیمات چاپ" }, "print", ["print"], run("file.print"), { tooltip: { en: "Choose the printer in the browser's print sheet", fa: "انتخاب چاپگر در برگهٔ چاپ مرورگر" } }),

  // Right rail — Action.
  cmd("action.comments", { en: "Comments", fa: "نظرات" }, "comment", ["action"], rail("comments")),
  cmd("action.notes", { en: "Notebook", fa: "دفترچه" }, "book", ["action"], rail("notebook")),
  cmd("action.details", { en: "Record Details", fa: "جزئیات رکورد" }, "details", ["action"], rail("details")),
  cmd("action.proposals", { en: "Suggested Actions", fa: "اقدامات پیشنهادی" }, "proposal", ["action"], rail("proposals")),
  cmd("action.assistant", { en: "CUBI Assistant", fa: "دستیار CUBI" }, "assistant", ["action"], rail("assistant")),
  cmd("action.help", { en: "Help", fa: "راهنما" }, "help", ["action"], rail("help")),

  // Right rail — Administrator.
  cmd("admin.language", { en: "Language", fa: "زبان" }, "language", ["administrator", "administration"], run("admin.language")),
  cmd("admin.calendar", { en: "Calendar Display", fa: "نمایش تقویم" }, "calendar", ["administrator"], run("admin.calendar")),
  cmd("admin.permissions", { en: "Permission Matrix", fa: "ماتریس دسترسی" }, "lock", ["administrator", "administration"], run("admin.permissions"), { adminOnly: true }),
  cmd("admin.categories", { en: "Categories", fa: "دسته‌ها" }, "group", ["administrator"], run("admin.categories"), { adminOnly: true }),
  // G57530-01 §6 pp. 52-53: the Currencies dialog gets the same rail entry as the
  // other administration windows the Admin menu names.
  cmd("admin.currencies", { en: "Currencies", fa: "ارزها" }, "money", ["administrator"], run("admin.currencies"), { adminOnly: true }),
  cmd("admin.settings", { en: "Administration", fa: "مدیریت" }, "administration", ["administrator"], win("settings"), { adminOnly: true }),

  // Right rail — Bottom Layout.
  cmd("bottom.details", { en: "Show Details", fa: "نمایش جزئیات" }, "details", ["bottom-layout"], run("view.bottom-details"), { windows: scheduleOnly, active: (context) => Boolean(context.detailsVisible), disabledReason: whenWindow(scheduleOnly) }),
  cmd("bottom.trace", { en: "Show Trace Logic", fa: "نمایش ردیابی منطق" }, "network", ["bottom-layout"], run("view.bottom-trace"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasSelectedActivity && context.capabilities.hasRelationships ? null : context.capabilities.hasSelectedActivity ? R.relationships : R.selection)) }),
  cmd("bottom.usage-profile", { en: "Show Usage Profile", fa: "نمایش نمودار استفاده" }, "progress", ["bottom-layout"], run("view.bottom-usage-profile"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly) }),
  cmd("bottom.usage-spreadsheet", { en: "Show Usage Spreadsheet", fa: "نمایش جدول استفاده" }, "table", ["bottom-layout"], run("view.bottom-usage-spreadsheet"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly) }),
  cmd("bottom.none", { en: "Hide Details", fa: "پنهان‌کردن جزئیات" }, "close", ["bottom-layout"], run("view.bottom-none"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly) }),

  // Right rail — Top Layout. Help v26 Ch.2 "Top Layout Toolbar", engineering-v26/pages.txt:6005-6080, printed
  // pp.78-79 of 93 (the footers at :6034 and :6096 close the two halves of the table). `defaultVisible` below
  // is that table's "Displays by default?" column - the Bottom Layout table (:4240-4290, printed p.49) prints
  // no such column, so only these five rows are read from Help rather than from CUBI's own preference.
  // Help :6077-6080 states these icons carry no shortcut keys, so none is claimed in the catalogue.
  cmd("top.table", { en: "Table", fa: "جدول" }, "table", ["top-layout"], run("view.top-table"), { windows: scheduleOnly, active: (context) => context.activityTopLayout === "table-only", disabledReason: whenWindow(scheduleOnly) }), // :6012-6014 "Shows or hides the table view in the top layout", Yes, View > Show on Top > Table
  cmd("top.gantt", { en: "Gantt Chart", fa: "نمودار گانت" }, "gantt", ["top-layout"], run("view.top-table-gantt"), { windows: scheduleOnly, active: (context) => context.activityTopLayout === "table-gantt", disabledReason: whenWindow(scheduleOnly) }), // :6015-6016 "Shows or hides the Gantt chart in the top layout", Yes, View > Show on Top > Gantt Chart
  cmd("top.network", { en: "Activity Network", fa: "شبکهٔ فعالیت" }, "network", ["top-layout"], run("view.top-network"), { windows: scheduleOnly, active: (context) => context.activityTopLayout === "activity-network", disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasActivities && context.capabilities.hasRelationships ? null : context.capabilities.hasActivities ? R.relationships : R.noActivities)) }), // :6018-6026 "Shows or hides the Activity Network in the top layout", Yes; the rule is isWorkspaceTopLayoutAvailable's own (needs stored activities and relationships)
  cmd("top.relationships", { en: "Relationship Lines", fa: "خطوط روابط" }, "link", ["top-layout"], run("view.toggle-relationship-lines"), { windows: scheduleOnly, active: (context) => context.activeWindow === "schedule" && context.ganttRelationships !== false, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasRelationships ? null : R.relationships)) }), // :6040-6042 "Shows or hides relationship lines in the Gantt Chart", Yes, Activities, and Help prints "None" for the menu command - so the rail owns the only route to it. Checked only in the window that paints the Gantt.
  cmd("top.usage-spreadsheet", { en: "Activity Usage Spreadsheet", fa: "صفحه‌گستردهٔ مصرف فعالیت" }, "table", ["top-layout"], run("view.top-usage-spreadsheet"), { windows: scheduleOnly, defaultVisible: false, active: (context) => context.activityTopLayout === "activity-usage-spreadsheet", disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasAssignmentPeriods ? null : R.assignmentPeriods)) }), // :6045-6048 "Shows or hides the Activity Usage Spreadsheet in the top layout", No (hidden until customized), View > Show on Top > Activity Usage Spreadsheet

  // Right rail — Display.
  cmd("display.zoom-in", { en: "Zoom In", fa: "بزرگ‌نمایی" }, "zoomIn", ["display"], run("view.zoom-in"), { windows: chartWindows, disabledReason: whenWindow(chartWindows) }),
  cmd("display.zoom-out", { en: "Zoom Out", fa: "کوچک‌نمایی" }, "zoomOut", ["display"], run("view.zoom-out"), { windows: chartWindows, disabledReason: whenWindow(chartWindows) }),
  cmd("display.fit", { en: "Fit", fa: "تناسب" }, "fit", ["display"], run("view.fit"), { windows: chartWindows, disabledReason: whenWindow(chartWindows) }),
  cmd("display.panels", { en: "Panels", fa: "پنل‌ها" }, "panels", ["display"], run("view.toggle-details"), { active: (context) => context.detailsVisible !== false }),
  cmd("display.gantt", { en: "Gantt Chart", fa: "نمودار گانت" }, "gantt", ["display"], run("view.toggle-gantt"), { windows: chartWindows, active: (context) => context.ganttVisible !== false, disabledReason: whenWindow(chartWindows) }),
  cmd("display.expand-all", { en: "Expand All", fa: "بازکردن همه" }, "expand", ["display"], run("view.expand-all"), { windows: chartWindows, disabledReason: whenWindow(chartWindows, (context) => (context.capabilities.hasWbs && context.capabilities.groupByWbs ? null : R.wbsGroup)) }),
  cmd("display.collapse-all", { en: "Collapse All", fa: "بستن همه" }, "collapse", ["display"], run("view.collapse-all"), { windows: chartWindows, disabledReason: whenWindow(chartWindows, (context) => (context.capabilities.hasWbs && context.capabilities.groupByWbs ? null : R.wbsGroup)) }),
  cmd("display.collapse-to", { en: "Collapse To", fa: "بستن تا" }, "collapseTo", ["display", "critical-check"], run("view.collapse-to"), { windows: chartWindows, disabledReason: whenWindow(chartWindows, (context) => (context.capabilities.hasWbs && context.capabilities.groupByWbs ? null : R.wbsGroup)) }),
  cmd("display.fullscreen", { en: "Full Screen", fa: "تمام‌صفحه" }, "fullscreen", ["display"], { kind: "fullscreen" }),

  // Right rail — Find. Help v26 gives both rows of this family the window column `All`
  // (pages.txt:3011-3015 and 3026-3029, printed p.30), and Edit > Find "search[es] for a value you
  // specify in the active window", so neither button is parked on the schedule any more.
  cmd("find.find", { en: "Find", fa: "یافتن" }, "find", ["find"], run("edit.find")),
  // Help v26 gives Find Next its own command (Alt-E, N and F3, pages.txt:2090 and 5070) and binds it
  // to "the search criteria you previously entered in the Find dialog box". CUBI runs it against the
  // remembered criteria of whichever window is active; when the window has no remembered Find the
  // command opens Help's dialog box instead of doing nothing, so the button never needs a reason.
  cmd("find.next", { en: "Find Next", fa: "یافتن مورد بعدی" }, "right", ["find"], run("edit.find-next")),

  // Right rail — Dictionaries. Activity codes have a canonical service in this
  // deployment (/p6/codes plus /p6/code-assignments) and are maintained in the
  // Details pane, so the button runs a real command.
  cmd("dict.activity-codes", { en: "Activity Codes", fa: "کدهای فعالیت" }, "columns", ["dictionaries"], run("tools.activity-codes"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasActivities ? null : R.activities)) }),
  // CB-36: both rows used to be greyed with "no stored contract yet" while carrying
  // `admin.language` as their target. The dictionary stores a subject_area column
  // (p6_code_repository.py:85 declares it, :132 stores it, POST forwards any area at
  // project_lifecycle_routes.py:11089, :11092, and the seeded activity codes prove the round
  // trip), so the claim was false and the target was a placeholder. Help gives both
  // rows the window column `All` and says each opens its own dialog box
  // (engineering-v26 pages.txt:3535-3543, :3564-3575), so they now open that window
  // from any surface, and the dialog states the controls the contract cannot persist.
  cmd("dict.resource-codes", { en: "Resource Codes", fa: "کدهای منابع" }, "resource", ["dictionaries"], run("dialog.resource-codes"), { tooltip: { en: "Open the Resource Codes dictionary (Help: create, edit and delete resource codes)", fa: "باز کردن فرهنگ کدهای منبع (Help: ساخت، ویرایش و حذف کدهای منبع)" } }),
  cmd("dict.project-codes", { en: "Project Codes", fa: "کدهای پروژه" }, "project", ["dictionaries"], run("dialog.project-codes"), { tooltip: { en: "Open the Project Codes dictionary (Help: create, edit and delete global and project codes)", fa: "باز کردن فرهنگ کدهای پروژه (Help: ساخت، ویرایش و حذف کدهای سراسری و پروژه)" } }),
  // ADM-004p / D-731: Help's third dictionary window, Enterprise > Activity Codes
  // (G57535-02 pp.145-148 "Create global activity codes", "Create global activity code
  // values"). It is a rail row of its own because the rows it writes are a different
  // tenancy: the POST carries scope_kind GLOBAL, which the route files on the tenant
  // catalogue rather than on the opened project (project_lifecycle_routes.py:11079-11091), so
  // one write reaches every project in the tenant. `dict.activity-codes` above is untouched —
  // it still runs `tools.activity-codes`, the Details-tab door the keyboard harness pins
  // (harness-selectors.test.mjs, `edit.assign.activity-codes`).
  cmd("dict.global-codes", { en: "Global Activity Codes", fa: "کدهای فعالیت سراسری" }, "network", ["dictionaries"], run("dialog.global-codes"), { tooltip: { en: "Open the Global Activity Codes catalogue (Help: activity codes the whole tenant shares)", fa: "باز کردن کتابخانهٔ کدهای فعالیت سراسری (Help: کدهای فعالیتی که کل مشتری آن‌ها را مشترک‌اند)" } }),

  // Right rail — Publish.
  cmd("publish.pdf", { en: "Publish to PDF", fa: "انتشار به PDF" }, "export", ["publish"], noTarget(), { disabledReason: always(R.publish) }),
  cmd("publish.excel", { en: "Publish to Excel", fa: "انتشار به Excel" }, "excel", ["publish"], noTarget(), { disabledReason: always(R.publish) }),
  // PUB-001: the Project Web Site Publisher ships (Help Ch.10, printed pp.1-5 of 5), so the
  // Publish rail button opens the same window the Tools menu row opens over p6-project-website.v1.
  cmd("publish.web", { en: "Publish to Web Site", fa: "انتشار به وب" }, "workspace", ["publish"], run("tools.publish.site")),

  // Right rail — Standard Reports.
  cmd("reports.open", { en: "Reports", fa: "گزارش‌ها" }, "reports", ["standard-reports"], win("reports")),
  cmd("reports.tracking", { en: "Tracking", fa: "رهگیری" }, "tracking", ["standard-reports"], win("tracking")),
  // CB-15: the wizard row used to run `admin.language` while carrying a
  // "not available" reason, which was both dead and misleading. It now opens the
  // Report Wizard dialog, whose subject, field and parameter lists come from the
  // report catalogue the server declares.
  cmd("reports.wizard", { en: "Report Wizard", fa: "جادوگر گزارش" }, "file", ["standard-reports", "information"], run("dialog.report-wizard")),
  // Help's Reports toolbar also lists Report Groups and Batch Reports. Both
  // now hold stored contracts (the report API serves the outline and the
  // batch registry), so the rows open the real dialogs instead of stating a
  // missing symbol.
  cmd("reports.groups", { en: "Report Groups", fa: "گروه‌های گزارش" }, "group", ["standard-reports"], run("dialog.report-groups")),
  cmd("reports.batch", { en: "Batch Reports", fa: "گزارش‌های دسته‌ای" }, "reports", ["standard-reports"], run("dialog.report-batches")),

  // Right rail — Tools.
  cmd("tools.schedule", { en: "Schedule", fa: "زمان‌بندی" }, "calendar", ["tools", "critical-check", "schedule", "planning"], run("tools.run-schedule"), { tooltip: { en: "Run the schedule (F9)", fa: "اجرای زمان‌بندی (F9)" } }),
  // Help's Tools toolbar row: Check Schedule analyses the saved activities and
  // reports the ones failing Help's quality checks. Enabled on the Activities
  // window, exactly as Help states ("enabled when you display an Activity table
  // or Gantt Chart in the active window").
  cmd("tools.check-schedule", { en: "Check Schedule", fa: "بررسی زمان‌بندی" }, "check", ["tools", "schedule", "planning"], run("dialog.check-schedule"), { windows: scheduleOnly, tooltip: { en: "Run Help's schedule-quality checks against this project's saved activities", fa: "اجرای بررسی‌های کیفیت زمان‌بندی Help روی فعالیت‌های ذخیره‌شدهٔ این پروژه" }, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasActivities ? null : R.activities)) }),
  // Help v26 Ch.11 step 1: Tools > Project Checker assesses "the health of the data that
  // constitutes projects" across the whole project, so the entry needs no activity selection and no
  // schedule settings — only an open project. Help's own page puts the row next to Check Schedule.
  cmd("tools.project-checker", { en: "Project Checker", fa: "بررسی پروژه" }, "check", ["tools"], run("tools.project-checker"), { tooltip: { en: "Check the project data for unique key, foreign key and business rule violations", fa: "بررسی دادهٔ پروژه برای تخلف کلید یکتا، کلید خارجی و قواعد تجاری" } }),
  // Help v26 ch.6 "Level Resources" (printed p.37): the dialog edits the eight
  // stored leveling controls and Run executes the authoritative leveled calc.
  cmd("tools.level-resources", { en: "Level Resources", fa: "ترازبندی منابع" }, "calendar", ["tools", "schedule", "planning"], run("dialog.level-resources"), { windows: scheduleOnly, tooltip: { en: "Level resources through the authoritative calculation", fa: "ترازبندی منابع از طریق محاسبهٔ معتبر" }, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasActivities ? null : R.activities)) }),
  // Help v26 printed p.103 of 187 gives Tools > Monitor Thresholds (Alt-T, M) its own dialog box:
  // "monitor all of the open project's thresholds at once". The rail row reached the Thresholds
  // register window before, which edits definitions rather than running a monitor; the register keeps
  // its own row (nav.thresholds). No disabledReason — the threshold register answers for any loaded
  // project, and the dialog states what it found, an empty register included.
  cmd("tools.monitor-thresholds", { en: "Monitor Thresholds", fa: "پایش آستانه‌ها" }, "thresholds", ["tools"], run("dialog.monitor-thresholds"), { tooltip: { en: "Monitor all of the open project's thresholds at once, with their original windows or a new one", fa: "همهٔ آستانه‌های پروژهٔ باز را یکجا پایش کن، با پنجره‌های اصلی یا یک پنجرهٔ جدید" } }),
  // Help v26 Tools > Summarize (hot keys Alt-T, Z with the Open Projects / All Projects fly-outs,
  // printed p.16): the row opens the p6-summarize.v1 catalogue dialog and Run writes the summary
  // register. It carries no disabledReason — the catalogue answers for any loaded project, and what
  // the deployment cannot serve is stated inside the dialog through the contract's own
  // store_available flag, unsupported list and stable error codes rather than by a greyed button.
  cmd("tools.summarize", { en: "Summarize", fa: "خلاصه‌سازی" }, "wbs", ["tools", "planning"], run("dialog.summarize"), { tooltip: { en: "Roll this project's WBS values up into the summary register", fa: "جمع‌کردن مقادیر WBS این پروژه در دفترچهٔ خلاصه‌سازی" } }),
  cmd("tools.options", { en: "Schedule Options", fa: "تنظیمات زمان‌بندی" }, "settings", ["tools", "schedule"], run("project.schedule-options")),
  cmd("tools.formula", { en: "Formula Editor", fa: "ویرایشگر فرمول" }, "font", ["tools", "schedule"], run("tools.formula")),
  cmd("tools.reference", { en: "Scheduling Reference", fa: "مرجع زمان‌بندی" }, "book", ["tools", "schedule"], run("tools.reference")),
  // Help v26's Tools toolbar row "Global Change" (the toolbar table names it, Ch.11 opens it
  // with Tools > Global Change). The v1 engine's catalogue serves one subject — activities —
  // so the button belongs on the Activities window, where those rows are the ones a
  // statement can match; on any other window it is absent rather than promising a
  // resource or expense drive the register would refuse.
  cmd("tools.global-change", { en: "Global Change", fa: "تغییر سراسری" }, "tools", ["tools", "schedule"], run("tools.global-change"), { windows: scheduleOnly, tooltip: { en: "Open the Global Change specification register", fa: "بازکردن دفترچهٔ مشخصات تغییر سراسری" }, disabledReason: whenWindow(scheduleOnly) }),

  // Help v26 Ch.6 (printed "Page 16 of 61"): Tools > Apply Actuals updates progress for every
  // activity and assignment between the current and the new data date. The dialog reads each
  // project's own dates from /p6/apply-actuals, so the button sits where a data date exists —
  // the schedule windows — and a reader of a project without schedule settings is refused by
  // the server, not by a guess here.
  cmd("tools.apply-actuals", { en: "Apply Actuals", fa: "ثبت عملکرد" }, "tracking", ["tools", "schedule"], run("tools.apply-actuals"), { windows: scheduleOnly, tooltip: { en: "Apply actuals up to a new data date", fa: "ثبت عملکرد تا تاریخ دادهٔ جدید" }, disabledReason: whenWindow(scheduleOnly) }),

  // CB-43 layer 1: Help v26 Ch.2's Tools toolbar table (engineering-v26 pages.txt:5916-5920, whose page footer sits
  // at :5969 = printed p.77 of 93) documents a button that "Opens the Store Period Performance dialog box". The
  // command, the Alt-T, O chord (pages.txt:2183) and the Tools menu row already shipped; only the toolbar button was
  // missing, so the Help row had no registry entry to point at. It runs the same command the menu row runs
  // (apps/web/src/main.ts:3959), and it carries no `windows` restriction because that command activates a window
  // rather than acting on the one in view — the same shape as tools.monitor-thresholds at :468.
  cmd("tools.period-performance", { en: "Store Period Performance", fa: "ذخیرهٔ عملکرد دوره" }, "progress", ["tools", "schedule"], run("tools.period-performance"), { tooltip: { en: "Store period performance for the open project's stored periods (Alt-T, O)", fa: "ذخیرهٔ عملکرد دوره برای دوره‌های ذخیره‌شدهٔ پروژهٔ باز (Alt-T, O)" } }),

  // Help v26's Tools toolbar table gives Job Services its own button row, "Tools > Job Services"
  // (engineering-v26 pages.txt:5885), and the command table says it "Opens the Job Services dialog
  // box" where "you can create jobs and schedule them to run automatically on any number of projects
  // or EPS" (:3740-3744). The command, the Alt-T, J chord (pages.txt:2182) and the menu row are wired
  // in workspace-desktop-shell.ts; this is the toolbar button the Help row names. It carries no
  // `windows` restriction because it opens a window rather than acting on the one in view - the same
  // shape as tools.period-performance above. Help's own condition on the row is recorded in the window
  // rather than hidden here: the button appears whether or not a Job Service Server component is
  // installed, and the panel says plainly that jobs are stored and scheduled but not executed.
  cmd("tools.job-services", { en: "Job Services", fa: "سرویس‌های کاری" }, "clock", ["tools", "schedule"], run("tools.job-services"), { tooltip: { en: "Set up jobs that run on a schedule (Alt-T, J)", fa: "راه‌اندازی کارهایی که در زمان‌بندی اجرا می‌شوند (Alt-T، J)" } }),

  // CB-69: Help Ch.2's Tools toolbar table row, engineering pages.txt:3155-3162 (printed "Page 32 of 93"):
  // "Enables or disables the Progress Spotlight feature. When Progress Spotlight is enabled, the module
  // highlights the activities that fall between the last data date and the new data date in the Gantt
  // Chart." The row's window column is Activities and Ch.6's procedure names this same icon
  // (:15102-15104, "choose View, Progress Spotlight, or click [icon] on the Tools toolbar"), so the button
  // belongs on the schedule window and flips the very field the View menu row flips
  // (workspace-desktop-shell.ts:1751 reads it, :653 declares it) - one state, two surfaces, as Help describes them.
  // It greys out only where the curtain cannot exist: outside the Activities window (whenWindow), with the
  // Gantt pane hidden, or with no data date to measure the band from. Help's other sentence - spotlighting
  // "turns off automatic scheduling" (:15056-15059) - is stated inside the window rather than here,
  // because CUBI has no automatic scheduler to turn off; the rail tooltip does not promise one.
  cmd("tools.progress-spotlight", { en: "Progress Spotlight", fa: "نورافکن پیشرفت" }, "progress", ["tools", "schedule"], run("view.toggle-progress-spotlight"), {
    windows: scheduleOnly,
    tooltip: {
      en: "Highlights the activities that fall between the data date and the next timescale increment (Alt-V, P)",
      fa: "فعالیت‌هایی را که بین تاریخ داده و گام بعدی مقیاس زمانی می‌افتند پررنگ می‌کند (Alt-V، P)",
    },
    active: (context) => context.activeWindow === "schedule" && context.progressSpotlight === true,
    disabledReason: whenWindow(scheduleOnly, (context) => (
      context.ganttVisible === false ? R.spotlightNoGantt : context.spotlightBand ? null : R.spotlightNoDataDate
    )),
  }),

  // Right rail — Activity.
  cmd("activity.edit", { en: "Edit Activity", fa: "ویرایش فعالیت" }, "edit", ["activity"], run("project.edit-activity"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasSelectedActivity ? null : R.selection)) }),
  cmd("activity.predecessors", { en: "Predecessors", fa: "پیش‌نیازها" }, "link", ["activity"], run("activity.predecessors"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasSelectedActivity ? null : R.selection)) }),
  cmd("activity.successors", { en: "Successors", fa: "پس‌نیازها" }, "network", ["activity"], run("activity.successors"), { windows: scheduleOnly, disabledReason: whenWindow(scheduleOnly, (context) => (context.capabilities.hasSelectedActivity ? null : R.selection)) }),

  // Right rail — Critical Check.
  cmd("critical.expand-all", { en: "Expand All", fa: "بازکردن همه" }, "expand", ["critical-check"], run("view.expand-all"), { windows: chartWindows, disabledReason: whenWindow(chartWindows, (context) => (context.capabilities.hasWbs && context.capabilities.groupByWbs ? null : R.wbsGroup)) }),
  cmd("critical.collapse-all", { en: "Collapse All", fa: "بستن همه" }, "collapse", ["critical-check"], run("view.collapse-all"), { windows: chartWindows, disabledReason: whenWindow(chartWindows, (context) => (context.capabilities.hasWbs && context.capabilities.groupByWbs ? null : R.wbsGroup)) }),
];

export const TOOLBAR_COMMAND_IDS: readonly string[] = TOOLBAR_COMMANDS.map((command) => command.id);

export function toolbarCommand(id: string): ToolbarCommandDefinition | null {
  return TOOLBAR_COMMANDS.find((command) => command.id === id) ?? null;
}

export function toolbarCommandsForFamily(familyId: string): ToolbarCommandDefinition[] {
  return TOOLBAR_COMMANDS.filter((command) => command.families.includes(familyId));
}

/** Runtime permission gate: hidden admin commands are disabled, never silently executed. */
export function toolbarCommandDisabledReason(
  command: ToolbarCommandDefinition,
  context: ToolbarContext,
): LocalizedLabel | null {
  if (command.adminOnly && !context.capabilities.canAdminister) return R.admin;
  return command.disabledReason ? command.disabledReason(context) : null;
}

export function toolbarCommandActive(command: ToolbarCommandDefinition, context: ToolbarContext): boolean {
  try {
    return Boolean(command.active?.(context));
  } catch {
    return false;
  }
}
