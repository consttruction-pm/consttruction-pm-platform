import type { WorkspaceActivityRow, WorkspaceCalendarMode, WorkspaceMenuKey, WorkspaceWbsNode } from "./workspace-model.js";
// Type-only: the refusal shape is the client contract's own
// (apps/web/src/activity-dissolve.ts::dissolveRefusal), and the shell only reads it.
import type { DissolveRefusal } from "./activity-dissolve.js";
import {
  captureAccountPasswordPanel,
  findAccountPasswordPanel,
  readAccountPasswordEntry,
  restoreAccountPasswordPanel,
  revealAccountPasswordFields,
  type AccountPasswordEntry,
  type AccountPasswordPanelSnapshot,
} from "./account-password.js";
import { isAutoReorgWindow } from "./workspace-auto-reorg.js";
import type { CalendarFactorSet } from "./workspace-calendars.js";
import type { WorkspaceTheme } from "./workspace-theme.js";
import { renderTitleBar, type ChromeLayoutState, type ChromeProjectContext } from "./workspace-chrome.js";
import {
  DEFAULT_PAGE_SETUP,
  isPageSetupTab,
  readPageSetupForm,
  type PageSetup,
  type PageSetupTab,
  type PageSetupTopLayout,
} from "./workspace-page-setup.js";
import { DEFAULT_USER_PREFERENCES, parseUserPreferencesForm, type UserPreferences } from "./workspace-user-preferences.js";
import { addFilterCriterion, defaultLayoutPatch, filterCriterionRows, filterValueControlMarkup, formatFilterPreview, loadFilterEditor, moveFilterCriterion, readLayoutPatch, readWelcomeDialog, removeFilterCriterion, renderLayoutDialogs, userPreferenceNoticeText, renumberFilterRows, resetFilterEditor, setFilterCriterionRows, setFilterListEnabled, sortFilterList, syncChartBoxInputs, syncFilterField, syncFilterOperator, syncPageSetupReadouts, syncPageSetupTab, syncPreferenceSamples, syncReportWizardStep, syncRowHeightInput, syncMonitorThresholdsWindow, syncScheduleCheckTab, type DesktopLayoutPatch, type DesktopSortColumn } from "./workspace-dialogs.js";
import {
  defaultScheduleCheckSettings,
  isScheduleCheckTab,
  readScheduleCheckAction,
  readScheduleCheckForm,
  type ScheduleCheckAction,
  type ScheduleCheckDialogState,
  type ScheduleCheckSettings,
  type ScheduleCheckTab,
} from "./workspace-schedule-check.js";
import {
  REPORT_WIZARD_STEPS,
  defaultReportWizardDraft,
  isReportWizardStep,
  readReportWizardAction,
  readReportWizardForm,
  type ReportWizardAction,
  type ReportWizardDialogState,
  type ReportWizardDraft,
  type ReportWizardStep,
} from "./workspace-report-wizard.js";
import {
  defaultReportBatchesDraft,
  defaultReportGroupsDraft,
  readReportBatchesAction,
  readReportBatchesForm,
  readReportGroupsAction,
  readReportGroupsForm,
  type ReportBatchesAction,
  type ReportBatchesDraft,
  type ReportBatchesDialogState,
  type ReportGroupsAction,
  type ReportGroupsDraft,
  type ReportGroupsDialogState,
} from "./workspace-report-organizations.js";
import {
  isCodeDictionaryDialog,
  readCodeDraft,
  type CodeDictionaryDialogName,
  type CodeDictionaryDialogState,
  type NewCodeDraft,
} from "./workspace-code-dictionary.js";
import {
  readLevelResourcesForm,
  type LevelResourcesAction,
  type LevelResourcesActionPayload,
  type LevelResourcesDialogState,
} from "./workspace-level-resources.js";
// CB-39 layer 1: Tools > Monitor Thresholds. The shell owns only the reader and the state shape;
// the fan-out itself lives in the client module so it is testable without a DOM.
import {
  readMonitorThresholdsForm,
  defaultMonitorThresholdsDraft,
  MONITOR_THRESHOLD_FORM_FIELDS,
  type MonitorThresholdsAction,
  type MonitorThresholdsActionPayload,
  type MonitorThresholdsDialogState,
} from "./workspace-monitor-thresholds.js";
import {
  readPortfolioForm,
  type PortfolioSelectionDialogState,
} from "./workspace-portfolio.js";
import {
  defaultSummarizeDraft,
  readSummarizeAction,
  readSummarizeForm,
  readSummarizeRemovalModes,
  type SummarizeAction,
  type SummarizeActionPayload,
  type SummarizeDialogState,
  type SummarizeScope,
} from "./workspace-summarize.js";
import {
  isPublishLayoutsAction,
  readPublishLayoutsForm,
  defaultPublishLayoutsDraft,
  type PublishLayoutKind,
  type PublishLayoutsAction,
  type PublishLayoutsDialogState,
} from "./workspace-publish-layouts.js";
import { createActivityFilterDateContext, findActivityFilter, normalizeActivityFilter, optimizeActivityFilterCriteria, previewActivityFilter, type ActivityFilterCriterion, type ActivityFilterDefinition } from "./workspace-activity-filters.js";
import { DEFAULT_PRESENTATION, type WorkspacePresentation } from "./workspace-presentation.js";
import { workspaceIcon, type WorkspaceIconName } from "./workspace-icons.js";
import { desktopMenuIcon } from "./workspace-command-icons.js";
import {
  WORKSPACE_TOOLBAR_GROUPS,
  workspaceToolbarGroupLabel,
  type WorkspaceToolbarGroup,
} from "./workspace-toolbars.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import { moveWorkspaceWindow, reorderWorkspaceWindows } from "./workspace-windows.js";
import { isTabGroupTiled, type TabGroupArrangement } from "./workspace-tab-groups.js";
import {
  applyShortcutOverrides,
  conflictingShortcut,
  shortcutChordFromEvent,
  withoutShortcutOverride,
  type ShortcutOverrides,
} from "./workspace-shortcut-preferences.js";
import { commandHelp, windowHelp, type CommandHelp } from "./workspace-command-help.js";
import {
  DISABLED_REASON_LABELS,
  type ExternalApplicationMenuRow,
  type ExternalApplicationScope,
} from "./workspace-external-applications.js";

/**
 * Desktop chrome for the professional workspace: the application menu bar, the
 * main command toolbar, window tabs and the shortcuts/about dialogs. Every
 * entry either opens a real workspace surface, runs a command the shell is
 * given, or states why it is unavailable. Nothing is rendered as decoration.
 */
export type LocalizedLabel = { en: string; fa: string };

export type DesktopCommand =
  | "forms.open"
  | "workbench.open"
  | "project.settings"
  | "project.close"
  | "project.close-all"
  | "project.interchange"
  /**
   * UTIL-002c. Help v26 documents these as File-menu launches of the Ch.13 remote-project exchange
   * wizards, not as surfaces another row already covers: pages.txt:2832 "Check In — Starts the Check
   * In wizard. Use the Check In wizard to check in open projects you currently have checked out."
   * (printed Page 27 of 93) and pages.txt:2849 "Check Out — Starts the Check Out wizard. Use the
   * Check Out wizard to check out any open project." (printed Page 28 of 93), with the Hot Keys
   * table binding Alt-F, H and Alt-F, K at pages.txt:2050 and :2061. Both run
   * workspace-remote-exchange.ts, which drives the deployed /p6/remote-exchange contract — the same
   * ProjectLifecycleAPI lease the write fence honours — rather than a second local status column.
   */
  | "file.check-in"
  | "file.check-out"
  /** Help p.68 Project > Set Default Project: remembers this project for the user's next open. */
  | "project.set-default"
  | "file.print"
  | "file.exit"
  | "edit.undo"
  | "edit.redo"
  | "edit.find"
  | "edit.find-next"
  // Help v26 pages.txt:5074-5076 gives Edit > Replace the chord Ctrl+R, and pages.txt:3030-3032
  // puts the same command on the Find Toolbar. CUBI reaches it by Alt+E, R (register K037).
  | "edit.replace"
  | "edit.export-excel"
  | "edit.group-wbs"
  | "edit.sort-toggle"
  | "edit.select-all"
  | "edit.cut"
  | "edit.copy"
  | "edit.paste"
  | "edit.delete" | "edit.dissolve"
  | "edit.link"
  | "edit.unlink"
  // Help v26: Edit > Dissolve (Alt-E, O) - deletes the selected activity and rejoins its
  // predecessors to its successors (pages.txt:2920-2926, 2077, 11283-11306).
  | "edit.dissolve"
  | "project.add-wbs"
  | "project.add-activity"
  | "project.edit-activity"
  | "project.schedule-options"
  | "resource.create"
  | "assignment.create"
  | "role.create"
  | "calendar.create"
  | "document.create"
  | "risk.create"
  | "issue.create"
  | "expense.create"
  | "threshold.create"
  | "activity.assign-resources"
  | "activity.predecessors"
  | "activity.successors"
  | "layout.open"
  | "layout.save"
  | "layout.save-as"
  | "view.fields"
  | "view.line-numbers"
  | "view.title-bar"
  | "view.menu-bar"
  | "view.status-bar"
  | "view.tool-rails"
  | "view.expand-all"
  | "view.collapse-all"
  | "view.collapse-to"
  | "view.zoom-in"
  | "view.zoom-out"
  | "view.fit"
  | "view.toggle-wbs"
  | "view.toggle-gantt"
  | "view.toggle-details"
  | "view.top-table"
  | "view.top-table-gantt"
  | "view.top-network"
  // Help Ch.7 printed p.37-38 of 48: the Activity Usage Spreadsheet is the one usage view the
  // Activities window also shows in the top layout ("Choose View, Show on Top, …").
  | "view.top-usage-spreadsheet"
  // Help Ch.2 "Top Layout Toolbar" printed p.79 of 93 (:6040-6042) gives this icon no corresponding menu
  // command ("None"), so it is a rail-only command: the Gantt's own header control (:2224 in
  // workspace-view.ts) and this one write the same `showGanttRelationships` state.
  | "view.toggle-relationship-lines"
  // CB-69 — Help Ch.2 "Tools Toolbar" printed p.32 of 93 (:3155-3162) and Ch.6
  // "Progress Spotlight" (:15039-15059). Two routes reach the same state, exactly as
  // Help prints them: "choose View, Progress Spotlight, or click [icon] on the Tools
  // toolbar" (:15041-15042), with the accelerator Alt-V, P from "Using Hot Keys" (:2104).
  | "view.toggle-progress-spotlight"
  | "view.network-options"
  | "view.bottom-details"
  | "view.bottom-trace"
  | "view.bottom-usage-spreadsheet"
  | "view.bottom-usage-profile"
  | "view.bottom-none"
  /**
   * WS-011 — Help v26 "Tile windows horizontally or vertically" (engineering pages.txt:1738-1768) puts three
   * rows under `View, Tab Groups`: `New Horizontal Tab Group` moves the active tab "as the last group on the
   * bottom" (:1740), `New Vertical Tab Group` moves it "as the last group on the outer-most side" (:1755) and
   * `Merge all Tab Groups` will "remove all tab groupings and display all open tabs in one tab group"
   * (:1762-1763). Help's Hot Keys table prints no chord for any of the three, so these rows claim no letter
   * beyond the menu mnemonic the shell assigns them.
   */
  | "view.tab-group-horizontal"
  | "view.tab-group-vertical"
  | "view.tab-group-merge"
  // Help v26 Ch.9 opens the tracking-layout register with "Choose Enterprise, Tracking, then
  // choose View, Layout, Open" (printed "Page 3 of 10"), and the same chapter's Save/Save As,
  // Export and Import rows work inside that one dialog. CUBI keeps the register as a single
  // View-menu row because it is one window over the served p6-tracking-layout.v1 routes rather
  // than four commands; the window itself is workspace-tracking-layouts.ts.
  | "view.tracking-layouts"
  | "view.theme-classic"
  | "view.theme-modern"
  | "view.theme-graphite"
  | "view.theme-arctic"
  | "view.theme-copper"
  | "view.theme-midnight"
  | "tools.run-schedule"
  | "tools.formula"
  | "tools.reference"
  // Help v26 (p.45) lists Tools > Store Period Performance as its own command. CUBI
  // already implements that operation inside the Progress window's stored-period
  // section (workspace-progress.ts over p6-activity-period-actual-api.v1), so the key
  // opens that canonical surface and moves focus into its period form instead of
  // standing up a second period dialog.
  | "tools.period-performance"
  // Help v26 Ch.6 gives Tools > Apply Actuals its own dialog box (Alt-T, A on the hot-key
  // page; printed "Page 16 of 61" lists each project with its current data date and planned
  // start). CUBI ships that dialog over the p6-apply-actuals.v1 family, so the row runs this
  // command instead of parking the user on the Tracking window that stood in for it while no
  // such surface existed.
  | "tools.apply-actuals"
  // Help v26 Ch.11 step 1 (printed "Page 30 of 31"): "Choose Tools, Project Checker". CUBI ships
  // that dialog over the cubi-project-checker.v1 family (workspace-project-checker.ts), so the row
  // opens the window instead of being a menu label with nothing behind it. Help's shortcut-key page
  // binds no chord to this row, so the row carries no accelerator either.
  | "tools.project-checker"
  // Help v26 Ch.14 (printed "Page 181 of 187" and "Page 182 of 187") gives Update Progress its
  // own dialog: the New Data Date field, the "Update Progress For" rules, the recalculation
  // switch, and the Apply step that moves the data date. CUBI ships that dialog over
  // p6-update-progress.v1 (workspace-update-progress.ts), so the chord Alt-T, U runs this command
  // rather than opening the window that stood in for the surface before it existed.
  | "tools.update-progress"
  // Help v26 Ch.11 prints "Choose Tools, Top Down Estimation." as step 1 of all three procedures
  // (pages.txt:24375 prior experience, :24396 applying a saved estimate, :24450 and :24453 function
  // points), and Ch.14 gives the window its fields (printed "Page 176 of 187" to "Page 177 of 187")
  // and its Function Point boxes (printed "Page 69 of 187" to "Page 70 of 187"). CUBI ships that
  // window over p6-top-down-estimation.v1 (workspace-top-down-estimation.ts), so the row opens the
  // real surface instead of being a menu label with nothing behind it. Help's shortcut-key page
  // binds no chord to this row (pages.txt:2261-2264 list only Schedule, Level Resources and Disable
  // Auto-Reorganization under Tools), so the row carries no accelerator either.
  | "tools.top-down-estimation"
  // Help v26 Ch.6 "Use the issue navigator" (pages.txt:16700, footer Page 43 of 61) opens a window
  // of its own from Tools, and the dialog reference (pages.txt:32776-32789, Page 92 of 187) makes it
  // the place that "Lists open issues (and associated details)" so a selected issue can be jumped to.
  // CUBI ships that window over p6-issue-navigator.v1 (workspace-issue-navigator.ts), so Alt-T, I runs
  // this command instead of switching to the single-project Issues register, which is where the row
  // went while no navigator existed.
  | "tools.issue-navigation"
  // Help v26 Ch.11 opens each of its four approval procedures with "Choose Tools, Approvals, Status
  // Updates." (pages.txt:23299 approve/reject, :23317 override, :23343 hold, :23361 discussion), and
  // Ch.14 prints the window's controls (printed "Page 169 of 187"). CUBI mounts that window over
  // p6-status-update.v1 (workspace-status-update.ts), so the fly-out row runs the surface Ch.11
  // describes instead of a label with nothing behind it. No hot key is bound: the shortcut page
  // lists none under Approvals.
  | "tools.status-updates"
  // Help v26 Ch.11 "Set up jobs in the Job Services dialog box" opens with "Choose
  // Tools, Job Services." (engineering pages.txt:23579) on the hot key Alt-T, J
  // (:2182), and Ch.14 prints the dialog's own surfaces: the six list columns, the
  // 100-character name rule, the type lock, and Add/Delete as the only list buttons
  // (:32792-32847). CUBI mounts that window over p6-job-services.v1
  // (workspace-job-services.ts) with the Ch.12 access level
  // global.administer_job_services (:26218) deciding the writes, so this row runs the
  // surface Ch.11 describes. Execution stays a recorded refusal: the Job Service
  // Server component is not part of this installation, which is exactly what
  // :23560-23561 says the feature needs.
  | "tools.job-services"
  // PUB-001: Tools ▸ Publish ▸ Project Web Site. Help Ch.10 (printed pp.1-5 of 5) describes the
  // Project Web Site Publisher; CUBI mounts that window over p6-project-website.v1
  // (workspace-project-website.ts), so this row runs the publisher instead of the announcement
  // dialog the deployment showed while no publishing target existed.
  | "tools.publish.site"
  // Help v26 Ch.11 ("Choose Tools, Global Change"; Alt-T, G on the hot-key page) opens the
  // specification register. CUBI's register is the server family mounted at
  // /p6/global-change-definitions, so this command opens that window rather than a one-shot
  // preview dialog: the saved specification, its ordered statements and the runs they produced
  // are the object Help describes.
  | "tools.global-change"
  // Help's right-rail dictionary button. CUBI reads the activity code dictionary
  // from the project code service and presents it in the Details pane, so this
  // command moves that pane to its Codes tab instead of staying permanently
  // greyed over a placeholder target.
  | "tools.activity-codes"
  // Help v26 Ch.11 "Reorganizing window data automatically" (engineering pages.txt:24287-24303, printed
  // page 26 of 31) with its <Shift>+<F12> chord (:2263) and its Tools toolbar button (:24323, button row
  // :5823-5841). One command carries both directions of the switch; Help keeps the row's own name in both
  // states and shows the state as a square outline around the icon (:24329-24330).
  | "tools.auto-reorg"
  | "admin.language"
  | "admin.calendar"
  | "admin.dictionaries"
  // Help's Enterprise menu opens the User Defined Fields dictionary. CUBI keeps
  // one Administration window, so this command selects its UDF tab.
  | "admin.udfs"
  // Help's Admin menu names several administration surfaces. CUBI keeps one
  // canonical Administration window with one tab per surface, so each command
  // opens that window on its own tab instead of shipping a second copy of the
  // page.
  | "admin.preferences"
  | "admin.permissions"
  // G57530-01 pp. 73-76: Admin > Users is the account dialog (General, Contact,
  // Global Access, Module Access, Resource Access), served by the users tab of the
  // same Administration window.
  | "admin.users"
  // G57530-01 pp. 76-78: Admin > Security Profiles is the profile dialog, served
  // by the security tab of the same Administration window.
  | "admin.security"
  | "admin.categories"
  // G57530-01 §6 pp. 52-53: Admin > Currencies is the currency dialog, served by
  // the currencies tab of the same Administration window.
  | "admin.currencies"
  | "admin.periods"
  | "admin.audit"
  | "workspace.refresh"
  | "dialog.group-sort"
  | "dialog.filters"
  | "dialog.timescale"
  | "dialog.bars"
  | "dialog.font-row"
  | "dialog.user-preferences"
  // Help p.66: File > Page Setup opens the page-setup dialog, which decides the
  // paper the printed layout goes on.
  | "dialog.page-setup"
  // Help v26 "Using Hot Keys" Alt-V, X (engineering-v26/pages.txt:2119, PDF p.44 / printed
  // p.15 of 93): View > Chart Box Template edits the ordered, sized element list every chart
  // box paints ("Chart Box Template dialog box", pages.txt:29783-29795).
  | "dialog.chart-box-template"
  // Help p.34 + the Tools toolbar row: Tools > Check Schedule opens the Check
  // Schedule parameter sheet, whose Check Schedule button runs the analysis.
  | "dialog.check-schedule"
  // Help p.16 Alt-T, W: Tools > Report Wizard walks the report contract's own
  // catalogue - subject, fields, filter, title - and stores the definition.
  | "dialog.report-wizard"
  // Help p.16 Tools > Reports flyout: the two organising rows now hold the
  // stored group outline and batch registry contracts.
  | "dialog.report-groups"
  | "dialog.report-batches"
  | "dialog.resource-codes"
  | "dialog.project-codes"
  // ADM-004p: Help pp.145-148, Enterprise > Activity Codes - the tenant's own activity-code
  // catalogue, which is a third window over the same stored dictionary.
  | "dialog.global-codes"
  // Help v26 chapter 6: Tools > Level Resources reads the catalogue contract
  // and runs the authoritative leveled calculation through the settings CAS.
  | "dialog.level-resources"
  // Help v26 printed p.103 of 187: Tools > Monitor Thresholds (Alt-T, M) opens a dialog that
  // monitors all of the open project's thresholds at once. The row used to open the Thresholds
  // register window, which is a different surface; the register keeps its own rail row.
  | "dialog.monitor-thresholds"
  // Help v26 (pages.txt:2179-2181) binds Alt-T, Z to Tools > Summarize and gives
  // the fly-out two children, Alt-T, Z, O and Alt-T, Z, A. All three reach the
  // same dialog over `p6-summarize.v1`; the two children carry their scope in the
  // command id the way `view.toolbar-<group>` carries its family, because a plain
  // `dialog.<name>` command is opened by the shell's router before the host ever
  // sees it, so a scope written on it could never reach openSummarize.
  | "dialog.summarize"
  | `dialog.summarize.${SummarizeScope}`
  // Help p.16 Tools > Publish rows announce the EPPM web-site snapshot writer;
  // this deployment implements no publishing endpoint, so the dialog says so.
  | "dialog.publish-announcement"
  // Help v26 printed p.16 of 187 gives Tools > Publish two more children:
  // `Alt-T, P, A` Activity Layouts and `Alt-T, P, T` Tracking Layouts
  // (pages.txt:2194-2195), and the action table names the dialog each one opens
  // (pages.txt:3899, 3906). They are their own dialogs, not the Project Web Site
  // announcement: Help describes a register of stored layouts with a Select button.
  | "dialog.publish-activity-layouts"
  | "dialog.publish-tracking-layouts"
  // Help v26 "Using Hot Keys" binds Alt-F, L to File > Select Project Portfolio
  // (pages.txt:2062) and the action table describes the dialog it opens
  // (pages.txt:2853-2862).
  | "dialog.select-portfolio"
  | "help.shortcuts"
  | "help.about"
  // Help p.85: F1 opens the topic for the window that is currently active.
  | "help.context"
  // ADM-004b: Help > Online Help (Alt-H, O / Ctrl+Alt+F1). Help v26 ch.12 printed p.8 of 49
  // and ch.14 printed p.108 make the Admin Preferences Options-tab Online Help URL the target
  // of this row and disable it for all users when the URL is blank.
  | "help.online"
  // Help's Local Help row: CUBI ships one documentation surface, served by this
  // same build at /<locale>/documentation/, so the row opens that page.
  | "help.documentation"
  | `view.toolbar-${WorkspaceToolbarGroup}`
  /**
   * CB-64. Help's toolbar toggles live in a flyout ("choose View, then point to Toolbars", engineering
   * pages.txt:2342) and the toolbars it means are the ones the operator sees and the Customize dialog governs, i.e.
   * the rail families of `cubi:workspace-toolbars:v2` - not CUBI's own command-strip sections, which the row above
   * still drives. Family ids are open-ended (a custom toolbar is named by the user), so the command carries the id
   * behind its own prefix rather than a closed union.
   */
  | `view.rail-toolbar-${string}`
  | "view.toolbars-customize"
  | "view.reset-all-toolbars"
  /**
   * CB-61. Help v26 p.49 names the lock on the View menu: "To lock all toolbars in their current
   * positions, choose View, Lock All Toolbars. A checkmark next to Lock All Toolbars indicates that
   * all toolbars are currently locked" (pages.txt:2436-2437), and "To unlock toolbars, choose the
   * Lock All Toolbars command again" (pages.txt:2452). CUBI had the flag on the rail customization
   * menu only (`workspace-toolbar-view.ts:363`), so the path Help prints did not exist.
   */
  | "view.lock-all-toolbars";

export type DesktopShellCapabilities = {
  canUndoLayout: boolean;
  canRedoLayout: boolean;
  hasWbs: boolean;
  hasSelectedActivity: boolean; selectedDissolvable?: boolean;
  /** Two or more activity rows are selected, so a link can address a pair. */
  hasMultiSelection: boolean;
  /** At least one activity is loaded, so whole-table selection is possible. */
  hasActivities: boolean;
  /** At least one persisted relationship is loaded, so logic views can draw. */
  hasRelationships: boolean;
  /**
   * Help's Dissolve precondition read off the selected row: `null` when the activity has
   * both a predecessor and a successor, otherwise the half that is missing
   * ("You cannot dissolve an activity unless it has a predecessor and successor",
   * pages.txt:11287-11288). The host computes it from the relationships it loaded
   * (`apps/web/src/activity-dissolve.ts::dissolveRefusal`), so the row states the real
   * reason instead of a blanket "unavailable". Undefined means the host supplied no answer:
   * the row stays disabled rather than claiming a precondition it never measured.
   */
  dissolveRefusal?: DissolveRefusal | null;
  /** At least one stored assignment period exists, so usage views can project. */
  hasAssignmentPeriods: boolean;
  hasMultipleWindows: boolean;
  canOpenFieldChooser: boolean;
  hasLayout: boolean;
  groupByWbs: boolean;
  /** The session holds a server-issued write role; the server re-authorizes. */
  canWrite: boolean;
  /** Activity ids are held by the shell's in-memory clipboard and can be pasted. */
  hasClipboard: boolean;
  /** Derived from the authenticated session's roles, never from a client guess. */
  canAdminister: boolean;
};

export type DesktopMenuItem = {
  id: string;
  label: LocalizedLabel;
  shortcut?: string;
  window?: WorkspaceMenuKey;
  command?: DesktopCommand;
  disabledReason?: LocalizedLabel;
  checked?: boolean;
  separator?: boolean;
  /**
   * Second key of an `Alt+<menu>, <letter>` hot-key sequence, as Help lists
   * them under "Using Hot Keys". `getDesktopMenus` fills this for every menu
   * it returns, so a caller never has to remember a letter by hand.
   */
  accessKey?: string;
  /** Nested entries; the parent row is a flyout, not a command. */
  submenu?: readonly DesktopMenuItem[];
  /**
   * Set on a row that switches the workspace to another project (File > Recent
   * Projects). The shell hands the id to the same handler the project tab strip
   * uses, so the server re-authorizes the open; the row never selects a project by
   * writing session or database state itself.
   */
  projectId?: string;
  /**
   * Set on a Tools row that came from the external-application dictionary. It is an identity,
   * not a command: `command` is the closed DesktopCommand union, and an administrator can add
   * or rename a Tools row at any moment without a release. The click handler hands this pair to
   * the host, which asks the server to resolve it — the row itself launches nothing (D1).
   */
  externalApplication?: { entryName: string; scope: ExternalApplicationScope };
};

export type DesktopMenu = {
  id: DesktopMenuId;
  label: LocalizedLabel;
  /** Alt+letter mnemonic used by the menu bar's hot-key navigation. */
  accessKey: string;
  items: DesktopMenuItem[];
};

export type DesktopMenuId =
  | "workspace"
  | "edit"
  | "view"
  | "project"
  | "organization"
  | "tools"
  | "administration"
  | "help";

export type DesktopToolbarItem = {
  id: string;
  label: LocalizedLabel;
  title: LocalizedLabel;
  shortcut?: string;
  window?: WorkspaceMenuKey;
  command?: DesktopCommand;
  disabledReason?: LocalizedLabel;
  active?: boolean;
  icon: WorkspaceIconName;
  group: WorkspaceToolbarGroup;
  /** Windows on which this toolbar command is meaningful. */
  windows?: readonly WorkspaceMenuKey[];
  fullscreen?: boolean;
};

export type DesktopProjectTab = {
  id: string;
  name: string;
  active: boolean;
};

/**
 * CB-64: one rail toolbar as the View ▸ Toolbars flyout has to show it.
 *
 * `en`/`fa` are the registry's own pair (or the user's custom name in both slots), so the shell can localize the row
 * the same way it localizes every other caption; `visible` is the rail document's flag, which is what Help's
 * checkmark reports.
 */
export type DesktopRailToolbarRow = {
  id: string;
  en: string;
  fa: string;
  visible: boolean;
  rail: "left" | "right" | "floating";
  custom?: boolean;
};

export type OnlineHelpPreference = {
  /** The Admin Preferences Options-tab Online Help URL, trimmed; blank disables Online Help. */
  url: string;
  /** Derived by the server (online_help_enabled): false when the stored URL is blank. */
  enabled: boolean;
  /** The Always launch Online Help for F1 / context-sensitive help switch. */
  f1Online: boolean;
};

/** Help ch.14 printed p.108: the default stored Online Help URL is Oracle's hosted client help. */
export const ONLINE_HELP_ORACLE_URL = "http://docs.oracle.com/cd/E63417_01_01/client_help/";

export type DesktopShellState = {
  locale: string;
  activeWindow: WorkspaceMenuKey;
  openWindows: readonly WorkspaceMenuKey[];
  /**
   * ADM-004b — the Admin Preferences Online Help pair (Help v26 ch.12 printed p.8 of 49,
   * ch.14 printed p.108). Null or absent means the pair has not been read for this project;
   * the shell then follows the printed defaults: Oracle URL on, local help for F1.
   */
  onlineHelp?: OnlineHelpPreference | null;
  /**
   * WS-011 — the tab-group arrangement the workspace area is tiled into (engineering pages.txt:1718-1769).
   * Absent or untiled means the single window tab bar is the whole tab story, exactly as before; when tiled,
   * each tab also records the group that holds it, which is what the drag-to-tile path reads back.
   */
  tabGroups?: TabGroupArrangement | null;
  /** Open project tabs; the active tab owns the current workspace context. */
  projectTabs?: readonly DesktopProjectTab[];
  capabilities: DesktopShellCapabilities;
  project?: ChromeProjectContext;
  layout?: ChromeLayoutState;
  sortColumns?: readonly DesktopSortColumn[];
  sortColumnId?: string | null;
  sortDirection?: "asc" | "desc";
  sortLevels?: readonly { columnId: string; direction: "asc" | "desc" }[];
  /** Ordered group plan the Group and Sort dialog edits. */
  groupLevels?: readonly { fieldId: string; direction: "asc" | "desc" }[];
  presentation?: WorkspacePresentation;
  /** Bottom Details pane visibility; drives the View command label and state. */
  detailsVisible?: boolean;
  /** Activities window: which view owns the top half (Help Ch.7 :19680 adds the usage spreadsheet).
   *  Typed as the print model's union so a new layout must also reach Page Setup's availability. */
  activityTopLayout?: PageSetupTopLayout;
  /** Activities window: which view owns the bottom half. */
  activityBottomLayout?: "details" | "trace-logic" | "usage-profile" | "usage-spreadsheet" | "none";
  /** Active workspace skin token set. */
  theme?: WorkspaceTheme;
  dataAvailability?: { actual: boolean; baseline: boolean };
  /** Authoritative project Data Date; null when the read model exposes none. */
  dataDate?: string | null;
  /** Toolbar families the user hid; the commands stay in the menus. */
  hiddenToolbarGroups?: readonly WorkspaceToolbarGroup[];
  /**
   * CB-64: the rail toolbars, in the order the rails paint them, read from `cubi:workspace-toolbars:v2`.
   *
   * Help's "Show or hide toolbars" procedure is answered by the rail document: the same `visible` flag drives the
   * rail markup, the Customize dialog's checkbox and the View-menu checkmark, so the menu cannot report a state the
   * toolbars do not have. The shell stays storage-free and receives the rows, exactly as it receives the lock.
   */
  railToolbars?: readonly DesktopRailToolbarRow[];
  /** CB-61: the checkmark state of Help p.49's View > Lock All Toolbars row. */
  toolbarsLocked?: boolean;
  /** Gantt pane visibility, used for the toolbar's pressed state. */
  ganttVisible?: boolean;
  /**
   * CB-69 - Progress Spotlight's pressed/checkmark state, read from the same field the
   * Gantt paints its band from, so the View-menu tick, the Tools rail and the chart can
   * never disagree (engineering pages.txt:3155-3162, :15039-15059).
   */
  progressSpotlight?: boolean;
  /**
   * CB-69 - the band the feature highlights: the stored data date and the new data date
   * Help derives from the displayed timescale interval (pages.txt:15046-15048), widened by
   * whole increments when the data date line is dragged (:15110-15112). Null when the read
   * model exposes no data date to measure from.
   */
  spotlightBand?: { from: string; to: string; increments: number } | null;
  /**
   * Windows whose Auto-Reorganization the operator switched off (engineering pages.txt:24291-24295). The
   * list is memory-only by design: Help switches the feature back on when the project closes or the user
   * logs out, so nothing here may survive a reload.
   */
  autoReorgDisabled?: readonly string[];
  /** Windows carrying unsaved edits, used for the tab indicator and close guard. */
  dirtyWindows?: readonly WorkspaceMenuKey[];
  /** Persisted activity rows and WBS nodes, used by the live filter preview. */
  activities?: readonly WorkspaceActivityRow[];
  wbsNodes?: readonly WorkspaceWbsNode[];
  /** Per-user shortcut deviations from the canonical catalogue. */
  shortcutOverrides?: ShortcutOverrides;
  /**
   * The projects this browser opened most recently, already filtered against the
   * session's authorized list and capped by readRecentProjects. File > Recent
   * Projects (Help v26 Alt+F, J) renders from this and switches through the same
   * canonical path the project tab strip uses.
   */
  recentProjects?: readonly { id: string; name: string }[];
  /**
   * ADM-004o: the projects the current portfolio holds for this account, which is what the Welcome
   * dialog lists under Help's "Open Existing … only projects that are included in the currently
   * selected portfolio" (engineering:37571-37573). The host narrows the session's own register; the
   * shell never invents a row.
   */
  welcomeProjects?: readonly { id: string; name: string }[];
  /**
   * Tools rows the administrator defined in the external-application dictionary (Help v26
   * Ch.11: "You can add menu items for other applications to the Tools menu"). Read from the
   * served `/menu` endpoint, which already applies Help's visibility and disabling rules;
   * absent means the dictionary was never read for this window, not that it is empty.
   */
  externalApplications?: readonly ExternalApplicationMenuRow[];
  /**
   * The project Help p.68's Set Default Project marked for this user on this
   * browser. The Project menu row checks itself against it so the command shows
   * its own result; `null` means no default was ever chosen.
   */
  defaultProjectId?: string | null;
  /**
   * Calendar context for Edit > User Preferences: the project's date system and
   * the Hours per Time Period its calendar snapshot declares. The preferences
   * dialog previews its Example and Sample values from these.
   */
  calendarMode?: WorkspaceCalendarMode;
  calendarFactors?: CalendarFactorSet | null;
  /**
   * Printed page contract for the current user and project (Help p.66 Page Setup).
   * The shell renders it into the dialog; the host owns persistence and the
   * `@page` style the browser print pass reads.
   */
  pageSetup?: PageSetup;
  /** Page Setup tab showing (Help p.111 tab strip); defaults to the Page tab. */
  pageSetupTab?: PageSetupTab;
  /**
   * ADM-004o — the account's own User Preferences record, rendered into the dialog's Email,
   * Assistance and Startup panels so reopening the dialog shows what was stored rather than the
   * shipped defaults. The host owns the register; the shell only draws it and hands the parse back.
   */
  userPreferences?: UserPreferences;
  /**
   * Tools > Check Schedule sheet state (Help p.34): the parameters the user
   * configured, the projects usable as a source, and the last report the host
   * produced. The shell only renders it; the host owns the analysis.
   */
  scheduleCheck?: ScheduleCheckDialogState | null;
  /** Report Wizard dialog state; the host owns the catalogue load and the store. */
  reportWizard?: ReportWizardDialogState | null;
  /**
   * Report Groups and Batch Reports dialog states over the stored organization
   * contract; the host owns every fetch and write, the shell only renders.
   */
  reportGroups?: ReportGroupsDialogState | null;
  reportBatches?: ReportBatchesDialogState | null;
  /**
   * CB-36: one state per enterprise code dictionary window. The host owns the
   * /p6/codes read and the create write; the shell only renders, as everywhere
   * else in this module.
   */
  codeDictionaries?: Partial<Record<CodeDictionaryDialogName, CodeDictionaryDialogState | null>> | null;
  levelResources?: LevelResourcesDialogState | null;
  /** Tools > Monitor Thresholds (Help printed p.103 of 187): the window's own host state. */
  monitorThresholds?: MonitorThresholdsDialogState | null;
  /**
   * File > Select Project Portfolio: the session's portfolio list and current choice, read
   * and stored by the host. Absent means the dialog has not been opened this session.
   */
  portfolio?: PortfolioSelectionDialogState | null;
  /**
   * Tools > Summarize state over the `p6-summarize.v1` catalogue: the scope the
   * fly-out chose, the "Summarize to WBS Level" draft and the last roll the
   * register held. The host owns every read and write; the shell renders.
   */
  summarize?: SummarizeDialogState | null;
  /**
   * Tools > Publish > Activity Layouts / Tracking Layouts: each register as the host read
   * it, the picks and Display Type sort of the open display, and the snapshot files this
   * session wrote. The host owns every read and the download; the shell renders.
   */
  publishActivityLayouts?: PublishLayoutsDialogState | null;
  publishTrackingLayouts?: PublishLayoutsDialogState | null;
};

export type DesktopShellHandlers = {
  onWindowOpen: (window: WorkspaceMenuKey) => void;
  onWindowClose: (window: WorkspaceMenuKey) => void;
  onWindowReorder?: (open: readonly WorkspaceMenuKey[]) => void;
  onProjectTabOpen?: (projectId: string) => void;
  /**
   * A Tools row the administrator defined (Help v26 Ch.11) was pressed. The shell reports the
   * dictionary identity only; the host asks the server to resolve the entry and shows the
   * command line. Nothing here starts a process — the server's own payload says
   * `execution: "not_performed"` (owner decision D1).
   */
  onExternalApplicationLaunch?: (row: { entryName: string; scope: ExternalApplicationScope }) => void;
  onProjectTabClose?: (projectId: string) => void;
  onCommand: (command: DesktopCommand) => void;
  onLayoutOptions?: (patch: DesktopLayoutPatch) => void;
  /**
   * Edit > User Preferences > Password tab. `onAccountPasswordReveal` fires on
   * Help's step 3 click (printed page 83 of 93) so the host can read the rule the
   * server will enforce; `onAccountPassword` fires on the panel's OK with the
   * three entries. Neither is a layout patch: the first is a GET against
   * /api/account/password and the second is the credential write, so the shell
   * leaves the dialog open and the host reports the answer into it.
   */
  onAccountPasswordReveal?: () => void;
  onAccountPassword?: (entry: AccountPasswordEntry) => void;
  /**
   * Page Setup form applied: the host stores it and re-applies the print rules. `tab` is which tab
   * of Help's dialog was showing, so Apply keeps the user where they were working; `null` means the
   * form carried no tab field. `keepOpen` is Help's button split - only Apply keeps the dialog on
   * screen (pages.txt:33756, "see your selections without closing this dialog box"), so OK applies
   * and stays closed.
   */
  onPageSetup?: (setup: PageSetup, tab: PageSetupTab | null, keepOpen: boolean) => void;
  /**
   * ADM-004o — Edit > User Preferences OK, for the three tabs that are a per-account register rather
   * than a layout patch: the Email fields, the Assistance wizard boxes and the Startup Window section.
   * The shell hands over the parse, including what it refused, because the refusal is the point: a
   * record that would have stored a mail password, or an SMTP profile with no port, is not stored at
   * all, and the dialog stays open saying which rule it failed. The layout patch still runs beside a
   * clean parse, since Help gives the whole dialog one OK.
   */
  onUserPreferences?: (preferences: UserPreferences) => void;
  /**
   * ADM-004o — the Welcome dialog's pressed button (engineering:37562-37578). Each of Help's four
   * actions is handed over as it is, with the project row the form named and whether "Do not show
   * this window again" was marked; the shell decides nothing about portfolios, projects or routes,
   * and this record is deliberately not read through the User Preferences parser, because the dialog
   * carries none of those fields and a partial parse would clear the account's stored profile.
   */
  onWelcome?: (
    action: "portfolio" | "open" | "last" | "create" | "close",
    payload: { projectId: string; dontShow: boolean },
  ) => void;
  /**
   * Check Schedule submit. `action` is the pressed button's value: "run" runs
   * the analysis, "save" stores the sheet, "default" resets it, "copy" loads
   * the source project's sheet and "report" downloads the produced report.
   */
  onScheduleCheck?: (
    action: ScheduleCheckAction,
    payload: {
      settings: ScheduleCheckSettings;
      tab: ScheduleCheckTab;
      copyFromProjectId: string;
      reportFileName: string;
      overwrite: boolean;
    },
  ) => void;
  /**
   * Report Wizard submit or in-dialog edit. `action` is the pressed control:
   * "step" moves between the Help prompts, "column-*" edits the ordered field
   * list, "modify" loads a stored report, "run" reads real rows back, "finish"
   * stores the definition. `draft` is always the form read back against the
   * declared catalogue, so a typed title is never lost by a re-render.
   */
  onReportWizard?: (
    action: ReportWizardAction,
    payload: { draft: ReportWizardDraft; step?: ReportWizardStep; column?: string; targetReportId?: string },
  ) => void;
  /**
   * Report Groups submit or row action. `action` is the pressed control:
   * "reload" re-reads the outline, "create"/"update" write the draft through
   * the group contract, "delete"/"move-up"/"move-down" act on `groupId` and
   * "rename"/"cancel-edit" switch the editor on and off. `draft` is always the
   * form read back, so a typed name survives a re-render.
   */
  onReportGroups?: (action: ReportGroupsAction, draft: ReportGroupsDraft, groupId?: string) => void;
  /**
   * Batch Reports submit or row action. "create"/"save" write the draft batch,
   * "run" executes every member through the report engine, "delete" removes
   * the batch and the member-* actions edit the ordered draft members.
   */
  onReportBatches?: (action: ReportBatchesAction, draft: ReportBatchesDraft, batchId?: string) => void;
  /**
   * CB-36 dictionary submit for one of the two code windows. `action` is "create"
   * (store `draft` as a code in this window's subject area) or "reload" (re-read
   * the dictionary). The shell names neither a write nor a fetch as done; the host
   * reports what the project service answered.
   */
  onCodeDictionary?: (name: CodeDictionaryDialogName, action: "create" | "reload", draft: NewCodeDraft) => void;
  /**
   * Level Resources submit or editor action. "reload" re-reads the catalogue,
   * "run" writes the draft through the settings CAS then executes the leveled
   * calculation, and the priority-* actions edit the draft's row list.
   */
  onLevelResources?: (action: LevelResourcesAction, payload: LevelResourcesActionPayload) => void;
  /** Monitor/Reload for Tools > Monitor Thresholds; the host does every write and read. */
  onMonitorThresholds?: (action: MonitorThresholdsAction, payload: MonitorThresholdsActionPayload) => void;
  /**
   * File > Select Project Portfolio submit. "select" stores the session's current portfolio
   * and applies Help's consequence (close the open projects, then show that portfolio's
   * list); "reload" only re-reads. The shell never fetches or writes.
   */
  onPortfolio?: (action: "select" | "reload", payload: { portfolioKey: string }) => void;
  /**
   * Tools > Summarize submit or field change. "scope" stores the fly-out choice
   * the user just moved (Help: which projects the run addresses), "reload"
   * re-reads the catalogue, "run" rolls up and saves through the contract, and
   * "close" keeps the draft for the next open without writing anything. The
   * "Summarize to WBS Level" field carries no action of its own: it is read with
   * whichever control submits the form.
   */
  onSummarize?: (action: SummarizeAction, payload: SummarizeActionPayload) => void;
  /**
   * Tools > Publish > Activity Layouts / Tracking Layouts submit. "select" hands the
   * picked rows to the snapshot writer (one browser download each, Help's "Select the
   * layouts you want to publish" then "Click the Select button"), "reload" re-reads the
   * stored register, and "sort" is Help's Display Type column-label click: it reorders
   * this display and writes nothing. `selected` is the live pick list of the form.
   */
  onPublishLayouts?: (
    kind: PublishLayoutKind,
    action: PublishLayoutsAction,
    payload: { selected: readonly string[] },
  ) => void;
  /** A dialog is about to be shown; the host uses this to fetch what it renders. */
  onDialogOpen?: (name: DesktopDialogName) => void;
  onLocaleChange?: (locale: string) => void;
  onHome?: () => void;
  /** Persisted catalog overrides; the shell never writes browser storage itself. */
  onShortcutOverridesChange?: (overrides: ShortcutOverrides) => void;
};

export const WINDOW_TITLES: Record<WorkspaceMenuKey, LocalizedLabel> = {
  project: { en: "Projects", fa: "پروژه‌ها" },
  wbs: { en: "WBS", fa: "ساختار شکست" },
  schedule: { en: "Activities", fa: "فعالیت‌ها" },
  progress: { en: "Progress", fa: "پیشرفت" },
  resources: { en: "Resources", fa: "منابع" },
  assignments: { en: "Resource Assignments", fa: "تخصیص منابع" },
  roles: { en: "Roles", fa: "نقش‌ها" },
  calendars: { en: "Calendars", fa: "تقویم‌ها" },
  cost: { en: "Cost", fa: "هزینه" },
  expenses: { en: "Expenses", fa: "هزینه‌ها" },
  documents: { en: "Documents", fa: "اسناد" },
  reports: { en: "Reports", fa: "گزارش‌ها" },
  tracking: { en: "Tracking", fa: "رهگیری" },
  issues: { en: "Issues", fa: "مسائل" },
  risks: { en: "Risks", fa: "ریسک‌ها" },
  thresholds: { en: "Thresholds", fa: "آستانه‌ها" },
  control: { en: "Control", fa: "کنترل" },
  settings: { en: "Settings", fa: "تنظیمات" },
  administration: { en: "Administration", fa: "مدیریت" },
  exchange: { en: "Import / Export", fa: "ورود / خروجی" },
  backup: { en: "Backup / Recovery", fa: "پشتیبان‌گیری / بازیابی" },
};

/**
 * The seven windows a Version 26 operator switches between most often. The
 * View → Windows flyout always lists them so a closed window can be reopened
 * from the menu, and appends any other open tab so nothing becomes unreachable.
 */
export const WINDOW_SWITCHER: readonly WorkspaceMenuKey[] = [
  "schedule",
  "project",
  "wbs",
  "resources",
  "assignments",
  "reports",
  "tracking",
];

function language(locale: string): "en" | "fa" {
  return locale.split("-")[0] === "fa" ? "fa" : "en";
}

function pick(label: LocalizedLabel, locale: string): string {
  return translateWorkspaceUiText(locale, label.en, label.fa);
}

function unavailable(reason: LocalizedLabel, locale: string): LocalizedLabel {
  // The reason is already localized; this keeps the shape uniform for tests.
  return reason[language(locale)] ? reason : { en: reason.en, fa: reason.fa };
}

const REASONS = {
  undo: { en: "No earlier layout change is available", fa: "تغییر قبلی چیدمان در دسترس نیست" },
  redo: { en: "No layout change to reapply", fa: "تغییری برای اعمال دوباره وجود ندارد" },
  singleWindow: { en: "The last open window cannot be closed", fa: "آخرین پنجرهٔ باز را نمی‌توان بست" },
  // ADM-004b: Help ch.14 printed p.108 — "If the P6 Professional Online Help URL field is
  // blank, the Online Help option on the Help menu is disabled for all users."
  onlineHelpDisabled: { en: "Online Help is disabled by the administrator (the Admin Preferences Online Help URL is blank)", fa: "راهنمای آنلاین را مدیر غیرفعال کرده است (نشانی راهنمای آنلاین در ترجیحات مدیریت خالی است)" },
  // WS-011: Help tiles the workspace by moving the active tab out of the group it is in
  // (engineering pages.txt:1738-1755), which needs a second window to move, and merging is
  // only meaningful once a grouping exists (:1762-1763).
  tileNeedsAnotherWindow: { en: "Open another window before tiling a tab group", fa: "پیش از کاشی‌کردن گروه زبانه، پنجرهٔ دیگری را باز کنید" },
  nothingTiled: { en: "The workspace is not tiled into tab groups", fa: "محیط کار به گروه‌های زبانه کاشی نشده است" },
  noWbs: { en: "Create a WBS element before adding activities", fa: "پیش از افزودن فعالیت، یک عنصر WBS بسازید" },
  noWbsGroup: { en: "Group the activity table by WBS to use hierarchy commands", fa: "برای فرمان‌های سلسله‌مراتب، جدول فعالیت را بر اساس WBS گروه‌بندی کنید" },
  noSelection: { en: "Select an activity in the grid first", fa: "ابتدا یک فعالیت را در جدول انتخاب کنید" },
  activities: { en: "Check Schedule analyses the Activities window's saved activities; load them first", fa: "بررسی زمان‌بندی فعالیت‌های ذخیره‌شدهٔ پنجرهٔ فعالیت‌ها را تحلیل می‌کند؛ ابتدا آن‌ها را بارگذاری کنید" },
  noActivities: { en: "Load activities in the Activities window first", fa: "ابتدا فعالیت‌ها را در پنجرهٔ فعالیت‌ها بارگذاری کنید" },
  // CB-69: Help's band is measured from the project's Data Date ("P6 Professional highlights
  // the activities that fall between the last data date and the new data date", engineering
  // pages.txt:15043-15044), and it is a Gantt Chart highlight (:3160, :15048). With no data
  // date read, or with the chart pane closed, there is nothing to measure from or to paint.
  spotlightNoDataDate: { en: "Progress Spotlight measures from the project's Data Date; this project exposes none yet", fa: "نورافکن پیشرفت را از تاریخ دادهٔ پروژه می‌سنجد؛ این پروژه هنوز تاریخ داده‌ای ندارد" },
  spotlightNoGantt: { en: "Progress Spotlight highlights rows in the Gantt Chart; show the Gantt pane first", fa: "نورافکن پیشرفت ردیف‌ها را در نمودار گانت پررنگ می‌کند؛ ابتدا پنل گانت را نمایش دهید" },
  noMultiSelection: { en: "Select at least two activities to unlink", fa: "برای قطع پیوند، دست‌کم دو فعالیت را انتخاب کنید" },
  noRelationships: { en: "This project has no persisted relationships to draw", fa: "این پروژه رابطهٔ ذخیره‌شده‌ای برای ترسیم ندارد" },
  noAssignmentPeriods: { en: "This project stores no assignment periods to show", fa: "این پروژه دورهٔ تخصیصی برای نمایش ذخیره نکرده است" },
  activitiesWindow: { en: "Switch to the Activities window to change its layout", fa: "برای تغییر چیدمان، به پنجرهٔ فعالیت‌ها بروید" },
  noFields: { en: "No saved field layout is available for this project", fa: "چیدمان فیلد ذخیره‌شده‌ای برای این پروژه در دسترس نیست" },
  // Help v26 p.43 lists the last four opened projects under File > Recent Projects.
  // An empty browser preference is not a defect, so the flyout stays visible and
  // carries the reason instead of rendering a dead submenu.
  noRecentProjects: { en: "No other project has been opened in this browser yet", fa: "این مرورگر هنوز پروژهٔ دیگری باز نکرده است" },
  noLayout: { en: "This project has no saved layout to write", fa: "این پروژه چیدمان ذخیره‌شده‌ای برای نوشتن ندارد" },
  clipboard: { en: "Copy or cut an activity first; the clipboard is empty", fa: "ابتدا فعالیتی را کپی یا برش کنید؛ کلیپ‌بورد خالی است" },
  noWrite: { en: "Your session does not hold a project write role (planner or project administrator)", fa: "نشست شما نقش نوشتن پروژه (برنامه‌ریز یا مدیر پروژه) ندارد" },
  obs: { en: "OBS ships as the project's Responsibility structure over the /p6/obs-nodes contract", fa: "OBS به‌صورت ساختار مسئولیت پروژه از قرارداد /p6/obs-nodes سرو می‌شود" },
  admin: { en: "Requires the project administrator role", fa: "به نقش مدیر پروژه نیاز دارد" },
  findNext: { en: "Find Next needs a result set from the current filter", fa: "یافتن مورد بعدی به نتیجهٔ فیلتر جاری نیاز دارد" },
  browserReload: { en: "Ctrl+R is reserved by the browser for reload; use F5 or the Refresh command", fa: "Ctrl+R در مرورگر برای بارگذاری دوباره رزرو شده است؛ از F5 یا فرمان به‌روزرسانی استفاده کنید" },
  commit: { en: "There is no staged edit to commit", fa: "ویرایش آماده‌ای برای ثبت وجود ندارد" },
  replace: { en: "Replace edits text found in this window's activity rows; load activities first", fa: "جایگزینی متنِ یافت‌شده در ردیف‌های فعالیت همین پنجره را ویرایش می‌کند؛ ابتدا فعالیت‌ها را بار کنید" },
  // Retired by CB-18 (ENG-KEY-K133): the Level Resources dialog shipped with CB-16, so no
  // surface may still claim leveling is unavailable. The entry stays only because the seven
  // translation catalogs carry its strings; nothing in the shell renders it.
  leveling: { en: "Resource leveling is not available in this workspace yet", fa: "تسطیح منابع هنوز در این محیط کار در دسترس نیست" },
  // TOOLS-002 shipped the switch, so the retired "no automatic reorganization exists" reason is gone.
  // What remains is the honest scope sentence: the command holds the order of a window whose rows CUBI
  // reorganizes, and Help names the Activities and Projects windows as its example (:24288-24289).
  autoReorgWindow: { en: "CUBI organizes the Activities and Projects windows; this window has no automatic reorganization to disable", fa: "CUBI ردیف‌های پنجره‌های فعالیت‌ها و پروژه‌ها را بازآرایی می‌کند؛ این پنجره بازآرایی خودکاری برای غیرفعال‌کردن ندارد" },
  fillDown: { en: "Fill Down needs editable table cells; CUBI edits each activity in Activity Details", fa: "پرکردن به پایین به سلول‌های ویرایش‌پذیر نیاز دارد؛ CUBI هر فعالیت را در جزئیات فعالیت ویرایش می‌کند" },
  // CB-32 (ENG-KEY-K023) shipped Help's own semantics for this row: Dissolve deletes the
  // selected activity and rejoins its predecessors to its successors
  // (pages.txt:2920-2926, chord Alt-E, O at :2077), and Help states the row's precondition:
  // "You cannot dissolve an activity unless it has a predecessor and successor"
  // (pages.txt:11287-11288). The reason claimed the server half was unreachable; it is not
  // (src/construction_pm/http/dissolve_routes.py is composed over
  // src/construction_pm/activity_dissolve_api.py, and the rail row runs the command), so
  // what remains are the row-level refusals Help names, each one saying which half is
  // missing instead of a blanket "unavailable".
  dissolveNoPredecessor: { en: "Dissolve needs a predecessor and a successor; the selected activity has no predecessor", fa: "انحلال به پیشین و پسین نیاز دارد؛ فعالیت انتخاب‌شده پیشین ندارد" },
  dissolveNoSuccessor: { en: "Dissolve needs a predecessor and a successor; the selected activity has no successor", fa: "انحلال به پیشین و پسین نیاز دارد؛ فعالیت انتخاب‌شده پسین ندارد" },
  dissolveLinksUnknown: { en: "Dissolve needs the selected activity's relationships; this window has not loaded them", fa: "انحلال به روابط فعالیت انتخاب‌شده نیاز دارد؛ این پنجره روابط را بارگذاری نکرده است" },
  // CB-32: this row used to describe dissolving a WBS band, which is not Help's command (Help's Dissolve
  // deletes an activity and rejoins its links, pages.txt:2920-2926). The reason below no longer claims an
  // unreachable route: src/construction_pm/http/dissolve_routes.py answers the canonical path from the
  // opened session's scope (tests/test_dissolve_production_composition.py), so only Help's precondition
  // greys a row now - pages.txt:11287-11288 wants a link in and a link out on the selected activity.
  dissolve: { en: "Dissolve needs the selected activity to hold both a predecessor and a successor, so its links can be rejoined", fa: "انحلال فعالیتی را می‌خواهد که هم پیش‌نیاز و هم پس‌نیاز دارد تا پیوندهایش دوباره وصل شوند" },
  additionalActivities: { en: "CUBI keeps one canonical Activities window per project; use the window tabs instead of a second synchronized table", fa: "CUBI برای هر پروژه یک پنجرهٔ فعالیت متعارف نگه می‌دارد؛ به‌جای جدول همگام دوم از زبانه‌های پنجره استفاده کنید" },
  // Chapter 2 follow-up: reasons for the UDF, categories, financial-period, audit,
  // recovery and security-profile rows were dropped once those commands and
  // Administration tabs shipped. Nothing renders these strings any more, and a
  // "not available yet" reason the product contradicts is worse than no reason at all.
  // Unit B (G57530-01 pp. 73-76): the Users reason went the same way once Admin >
  // Users shipped as the users tab of this same window, so the Engineering
  // environment no longer defers account administration to Global Administration.
  // Chapter 2 audit: Baselines and Update Progress are no longer reported as missing.
  // Both commands exist on canonical pages - the Cost page lists stored baselines and
  // captures a new one through /p6/baselines/capture, and the Progress window is the
  // progress-entry surface - so their rows open those pages instead of carrying a
  // reason the product contradicts.
  compare: { en: "Baseline comparison is not available in this workspace yet", fa: "مقایسهٔ خط مبنا هنوز در این محیط کار در دسترس نیست" },
  // CB-15 and this unit: the report reasons left one by one as the contracts
  // shipped. The wizard went first (definitions, runs, export through
  // `p6-report-api.v1`), then Report Groups and Batch Reports - both now hold
  // stored contracts served by the report API, so their rows open dialogs and
  // the reasons below are gone. The Publish rows stay, but as a live
  // announcement dialog rather than a dead row: Help's publishing writes
  // layout snapshots to an EPPM project web site, which this deployment does
  // not expose, and the dialog states exactly that instead of disabling the
  // menu the user is looking for.
  // G57530-01 §6 pp. 52-53 shipped as the currencies tab of this same window, so
  // the Currencies reason left the table the way the Categories and Users rows did.
} satisfies Record<string, LocalizedLabel>;

/**
 * Help's Dissolve precondition as the row states it, or `undefined` when the row is enabled.
 *
 * The rule is Help's own: "You cannot dissolve an activity unless it has a predecessor and
 * successor" (docs/reference/help/engineering-v26/pages.txt:11287-11288). The host reads it
 * off the relationships it loaded and hands the answer through
 * `DesktopShellCapabilities.dissolveRefusal`, so the menu row and the rail icon name the
 * missing half rather than the generic "unavailable", and neither surface has to re-derive
 * the rule from rows it cannot see. The two capabilities answer at different resolutions and
 * each answer gets its own sentence: `selectedDissolvable === true` on its own is a
 * measurement, so the row lights; `=== false` says a half is missing without saying which, so
 * Help's own precondition sentence is the honest text; neither value at all means nobody
 * loaded the links, and the row says that instead of claiming a precondition it never
 * measured. Only the live host supplies both, off the same relationships (apps/web/src/main.ts
 * hands `dissolveRefusal` and `selectedDissolvable` from one read), so they can only disagree
 * in a fixture.
 */
function dissolveRuleReason(
  caps: DesktopShellCapabilities,
  unavailableFor: (reason: LocalizedLabel) => LocalizedLabel,
): LocalizedLabel | undefined {
  switch (caps.dissolveRefusal) {
    case null:
      return undefined;
    case "NO_ACTIVITY":
      return unavailableFor(REASONS.noSelection);
    case "NO_PREDECESSOR":
      return unavailableFor(REASONS.dissolveNoPredecessor);
    case "NO_SUCCESSOR":
      return unavailableFor(REASONS.dissolveNoSuccessor);
    case undefined:
      // No refusal from the host: fall back to whatever coarser answer it did supply.
      if (caps.selectedDissolvable === true) return undefined;
      if (caps.selectedDissolvable === false) return unavailableFor(REASONS.dissolve);
      return unavailableFor(REASONS.dissolveLinksUnknown);
    default:
      return unavailableFor(REASONS.dissolveLinksUnknown);
  }
}

/**
 * The second key of each `Alt+<menu>, <letter>` hot-key sequence.
 *
 * Letters marked `Help` are the ones Oracle P6 documents for the same command:
 * P6 Professional Help G57535-02, chapter 2 "Using Hot Keys" (PDF pp.42-45 /
 * printed pp.13-16), read from the repository's committed copy in
 * `docs/reference/help/engineering-v26/`. Letters marked `CUBI` cover a row
 * P6 does not have an equivalent for, or the second half of a collision.
 *
 * Help itself reuses one letter twice inside two menus (Edit: De**l**ete and
 * Se**l**ect All; Admin: Admin **C**ategories and **C**urrencies). CUBI cannot
 * bind one letter to two commands, so the documented-first row keeps the
 * letter and the other row gets a distinct one. Both decisions are recorded in
 * the keyboard-parity matrix rather than hidden here.
 */
const ITEM_ACCESS_KEYS: Record<string, string> = {
  // File (Alt+F)
  "file.new": "n", // Help: New
  "file.open": "o", // Help: Open
  "file.recent": "j", // Help: Alt+F, J - lists the last four projects opened
  "file.interchange": "i", // Help: Import (CUBI merges Import and Export)
  // Help v26 "Using Hot Keys" gives both wizard rows their own File letter: pages.txt:2050
  // "Alt-F, H  Check In" and pages.txt:2061 "Alt-F, K  Check Out". Neither letter is claimed by a
  // CUBI File row, so unlike the rows below these take Help's letters exactly rather than a free one.
  "file.check-in": "h", // Help: Alt+F, H
  "file.check-out": "k", // Help: Alt+F, K
  "file.print": "p", // Help: Print
  // Help v26 (p.66, Using Hot Keys) binds Alt+F, U to File > Page Setup, and no
  // other File row uses U, so the row takes Help's letter exactly.
  "file.page-setup": "u", // Help: Alt+F, U Page Setup
  // Help v26 (p.66) binds Alt+F, S to File > Print Setup. S had been given to
  // CUBI's own Save Layout row, which is not a Help row at all, so Help's letter
  // now goes back to the row Help documents and Save Layout takes Y, the next
  // free letter of its own label. Ctrl+S is untouched: that shortcut stays on
  // Save Layout, which is what CUBI bound it to.
  "file.print-setup": "s", // Help: Alt+F, S Print Setup
  "file.refresh": "r", // Help: Refresh Data
  "workspace.close-all": "c", // Help: Close All
  // Help v26 "Using Hot Keys" (pages.txt:2062) binds Alt-F, L to File > Select
  // Project Portfolio, so L belongs to that row. CUBI's Open Layout row is not a Help
  // File row at all - Help puts Layout under View - so it keeps a keyboard path on T,
  // a letter no File row claims on either side (Help's block uses n, o, c, u, s, v, p,
  // i, e, d, h, k, l, m, r, j, x; CUBI's uses n, o, j, i, p, u, s, r, c, y, a, e, v, x).
  "file.select-portfolio": "l", // Help: Alt+F, L
  "file.open-layout": "t", // CUBI: Layout commands are not in Help's File menu
  "file.save-layout": "y", // CUBI: Help's S belongs to Print Setup
  "file.save-layout-as": "a", // CUBI
  "file.settings": "e", // CUBI
  // Help v26 lists Print Preview under File (Alt+F, V). CUBI's only print path is
  // the browser's print preview, which file.print already opens, so the row moves
  // to the menu Help documents instead of keeping a second copy under Tools.
  "file.print-preview": "v", // Help: Alt+F, V
  // Help v26 (p.43, Using Hot Keys) spells File > Exit as Alt+F, X. CUBI is a
  // browser module, so the honest counterpart is leaving the Engineering shell
  // for the product hub through the existing Home path, not window.close().
  "file.exit": "x", // Help: Alt+F, X
  // Edit (Alt+E)
  "edit.cut": "t", // Help: Cut
  "edit.copy": "c", // Help: Copy
  "edit.paste": "p", // Help: Paste
  "edit.delete": "l", // Help: Delete (the first of Help's two 'l' rows)
  "edit.select-all": "s", // CUBI: Help also spells Select All with 'l'
  "edit.find": "f", // Help: Find
  "edit.find-next": "n", // Help: Alt+E, N runs Find Next
  "edit.link": "k", // Help: Link Activities
  "edit.unlink": "v", // Help: Unlink Activities
  "edit.fill-down": "w", // Help: Fill Down
  "edit.dissolve": "o", // Help: Dissolve
  "edit.undo": "u", // CUBI
  "edit.redo": "e", // CUBI: Help gives R to Replace (pages.txt:5074), so Redo takes a free letter
  "edit.replace": "r", // Help: Edit > Replace is Alt+E, R (register K037)
  "edit.group-wbs": "g", // CUBI
  "edit.sort-toggle": "d", // CUBI
  // Help's Edit ▸ Add and Edit ▸ Assign are flyouts (Alt+E, A / Alt+E, I), and
  // the Assign flyout carries the six three-key rows of "Using Hot Keys".
  "edit.add": "a", // Help: Alt+E, A
  "edit.assign": "i", // Help: Alt+E, I
  "edit.assign.resources": "r", // Help: Alt+E, I, R
  "edit.assign.roles": "o", // Help: Alt+E, I, O
  "edit.assign.activity-codes": "c", // Help: Alt+E, I, C
  "edit.assign.predecessors": "p", // Help: Alt+E, I, P
  "edit.assign.successors": "s", // Help: Alt+E, I, S
  // View (Alt+V)
  "view.fields": "o", // Help: Layout
  // Help v26 "Using Hot Keys" (pages.txt:2119, PDF p.44 / printed p.15) binds Alt+V, X to
  // View > Chart Box Template. No CUBI View row claims x — the View block uses o, y, f, g, m,
  // n, s, e, c, z, w, h, b, u, l, t, a, r, p, k, d (p since CB-69 belongs to the documented
  // Progress Spotlight row below, not to Collapse To…) — so the documented row takes its letter.
  "view.chart-box": "x", // Help: Alt+V, X Chart Box Template
  // Help's own chord for the register is Alt+V, O (View, Layout, Open), but this shell spends 'o'
  // on the Columns row above, so the register takes the next free letter of "laYouts" rather than
  // stealing a documented row's key.
  "view.tracking-layouts": "y", // CUBI: Help Ch.8, printed p.2 — View, Layout, Open
  "view.filters": "f", // Help: Filter By
  "view.group-sort": "g", // Help: Group and Sort By
  "view.timescale": "m", // Help: Timescale
  // CB-69 — Help's own hot-key row: "Alt-V, P  Progress Spotlight" (engineering
  // pages.txt:2104). The letter was held by the CUBI-only Collapse To… row below, which
  // took it precisely because Help's Arrange Children has no CUBI twin; a documented row
  // yields to nothing, so the twin moves and the documented chord comes back to its owner.
  "view.progress-spotlight": "p", // Help: Alt+V, P Progress Spotlight
  "view.font-row": "n", // Help: Table Font and Row
  "view.status-bar": "s", // Help: Status Bar
  "view.expand-all": "e", // Help: Expand All
  "view.collapse-all": "c", // Help: Collapse All
  "view.zoom-in": "z", // Help: Zoom
  "view.top-table": "w", // Help: Show on Top
  "view.bottom-details": "h", // Help: Show on Bottom
  "view.bars": "b", // CUBI
  "view.preferences": "u", // CUBI
  "view.line-numbers": "l", // CUBI
  "view.title-bar": "t", // CUBI
  "view.menu-bar": "a", // CUBI
  "view.tool-rails": "r", // CUBI
  // CB-69 gave 'p' back to Help's documented Progress Spotlight row, so this CUBI-only row
  // moves. Every letter of its own label is spent in this block (C collapse-all, o columns,
  // l line numbers, a menu-bar, p spotlight, s status-bar, e expand-all), so it takes the
  // first unused slot rather than stealing a documented row's key twice over.
  "view.collapse-to": "k", // CUBI: Help's "Arrange Children" has no CUBI twin
  "view.fit": "d", // CUBI
  // Project (Alt+P)
  "project.activities": "a", // Help: Activities
  "project.assignments-window": "s", // Help: Resource Assignments (Alt+P, S)
  "project.wbs": "w", // Help: Alt+P, W opens the WBS window
  "project.expenses-window": "e", // Help: Alt+P, E opens the Expenses window
  "project.documents-window": "d", // Help: Alt+P, D opens Work Products and Documents
  "project.thresholds": "t", // Help: Alt+P, T opens the Thresholds window
  "project.issues-window": "i", // Help: Alt+P, I opens the Issues window
  "project.risks-window": "r", // Help: Alt+P, R opens the Risks window
  // Help p.44 binds Alt+P, P to Project > Set Default Project. CUBI did not have
  // that command when the letters were handed out, so P was spent on CUBI's own
  // Properties row; now that the command ships (CB-03) the documented row takes
  // its letter back and Properties moves to J, the next free letter of "Project".
  // CUBI's other own rows (add WBS, relationships, assign resources, successors)
  // keep their place in the menu and fall through to the free-letter scheme
  // instead, so no documented row is silently denied its mnemonic.
  "project.set-default": "p", // Help: Alt+P, P Set Default Project
  "project.settings": "j", // CUBI: Help's P belongs to Set Default Project
  "project.schedule": "h", // CUBI: Help puts Schedule under Tools
  "project.formula": "f", // CUBI
  "project.predecessors": "o", // CUBI
  // Tools (Alt+T)
  "tools.reports": "p", // Help: Reports
  // Help p.16 gives the Reports flyout its own letters (Alt-T, P then P/G/B) and
  // reuses Alt-T, P for Publish, whose children are P/A/T. The collision is in
  // the source, so the second parent keeps its declared letter and the shell's
  // first-free-label-letter fallback only moves rows that would truly clash.
  "tools.reports.window": "p", // Help: Alt-T, P, P
  "tools.reports.groups": "g", // Help: Alt-T, P, G
  "tools.reports.batch": "b", // Help: Alt-T, P, B
  // Help p.16 gives Publish the parent letter P, which its own page also gives Reports
  // (that collision is recorded on ENG-KEY-K102), and Tools already answers U to Update
  // Progress, which Help binds at Alt+T, U. So the row keeps the next free letter of its own
  // label. It is declared rather than left to the fallback below, because the fallback walks
  // the rows in menu order and a row added earlier could take the letter without anyone
  // noticing; `workspace-desktop-hotkeys.test.ts` pins it. The registers are therefore
  // Alt-T, B, A and Alt-T, B, T - not Help's printed sequence, which stays a divergence.
  "tools.publish": "b",
  "tools.publish.site": "p", // Help: Alt-T, P, P under Publish
  "tools.publish.activity-layouts": "a", // Help: Alt-T, P, A
  "tools.publish.tracking-layouts": "t", // Help: Alt-T, P, T
  "tools.generate-report": "w", // Help: Report Wizard
  "tools.schedule": "s", // Help: Alt+T, S runs the scheduler
  "tools.apply-actuals": "a", // Help: Alt+T, A
  "tools.update-progress": "u", // Help: Alt+T, U
  "tools.period-performance": "o", // Help: Alt+T, O
  // Help's hot-key page binds Alt-T, Z to Tools > Summarize and gives that row a
  // flyout with its own two letters: Alt-T, Z, O for Open Projects and Alt-T, Z,
  // A for All Projects (pages.txt:2179-2181, and the same three targets in the
  // Tools toolbar table at pages.txt:5855-5882). 'z' is unused at the Tools
  // popup level, and a submenu gets its own letter space, so the children can
  // keep Help's letters without clashing with Alt-T, O above.
  "tools.summarize": "z", // Help: Alt-T, Z Summarize
  "tools.summarize.open-projects": "o", // Help: Alt-T, Z, O Summarize Open Projects
  "tools.summarize.all-projects": "a", // Help: Alt-T, Z, A Summarize All Projects
  "tools.monitor-thresholds": "m", // Help: Alt+T, M
  "tools.issue-navigation": "i", // Help: Alt+T, I
  // Help's hot-key page binds Alt-T, G to Tools > Global Change; the letter sits under the
  // Tools parent, so it does not clash with the Reports flyout's own 'g' child.
  "tools.global-change": "g", // Help: Alt+T, G
  // Help's hot-key page gives Tools > Disable Auto-Reorganization a chord (<Shift>+<F12>,
  // engineering pages.txt:2263) but no Alt letter, and the toolbar table names Shift+F2 for the same row
  // (:5823), so the letter is CUBI's own. 'd' is the row's first letter and unused at this popup level.
  "tools.auto-reorg": "d", // CUBI: Help leaves the Tools letter free for this row
  "tools.check-schedule": "h", // CUBI: Help's hot-key table lists no Tools letter for Check Schedule; 'c' belongs to Backup, and CUBI's Help row sits on 'k'
  "tools.forms": "f", // CUBI
  "tools.search": "e", // CUBI: Help reserves 's' for Schedule
  "tools.preferences": "r", // CUBI: Help reserves 'u' for Update Progress
  // Help's hot-key page binds Alt-T, J to Tools > Job Services (engineering
  // pages.txt:2182), and the row sits on Help's own letter.
  "tools.job-services": "j", // Help: Alt-T, J
  // 'j' belonged to this row while no Job Services surface existed. Help reserves
  // it for Job Services above, so the CSV row moves to 'x', its only free letter
  // that also starts one of its own words ("eXport"); a recorded re-lettering, not
  // Help's chord.
  "tools.import-export": "x", // CUBI: Help gives this row no letter; 'j' went to Job Services
  "tools.backup": "c", // CUBI
  // tools.print-preview moved to file.print-preview: Help puts Print Preview on
  // Alt+F, V, and one print path must not answer from two menus.
  "tools.language": "l", // CUBI
  "tools.help": "k", // CUBI: Help's 'h' opens Help itself
  // Administration (Alt+A)
  "admin.users": "u", // Help: Users
  "admin.security": "s", // Help: Security Profiles
  "admin.preferences": "p", // Help: Admin Preferences
  "admin.categories": "c", // Help: Admin Categories (first of Help's two 'c')
  "admin.currencies": "y", // CUBI: Help also spells Currencies with 'c'
  "admin.periods": "f", // Help: Financial Period Calendars
  "admin.permissions": "m", // CUBI
  "admin.audit": "d", // CUBI
  "admin.recovery": "v", // CUBI
  "admin.language": "l", // CUBI
  "admin.calendar": "a", // CUBI
  // Help (Alt+H)
  "help.local": "l", // Help: Alt+H, L Local Help
  "help.online": "o", // Help: Alt+H, O Online Help
  "help.about": "a", // Help: About Primavera P6 Professional
};

/**
 * Bulk rows in View that exist to show and hide a toolbar family or switch a
 * CUBI theme. Help gives them no hot key, and leaving them unlettered keeps
 * the alphabet for the command rows it does document.
 */
function letterlessRow(id: string): boolean {
  // CB-61: Help prints no chord for the lock row either, so it stays unlettered like the rows
  // above and keeps the View alphabet for the commands the Hot Keys table does claim.
  // CB-64: the same reasoning covers the flyout's family toggles and its two neighbours. Help writes the
  // procedures as "choose View, Toolbars, Customize" and "choose View, Reset All Toolbars" (pages.txt:2296, :2348)
  // with no key sequence, and the family rows are exactly the bulk rows this function exists to exempt.
  return id.startsWith("view.toolbar-")
    || id.startsWith("view.rail-toolbar-")
    || id.startsWith("view.theme-")
    || id === "view.toolbars-customize"
    || id === "view.reset-all-toolbars"
    || id === "view.lock-all-toolbars";
}

/**
 * Fill `accessKey` for one popup level. The table above wins; anything it does
 * not cover takes the first letter of its own English label that is still
 * free, which is how Windows builds a mnemonic and keeps the row discoverable.
 * A submenu has its own letter space, as Help's three-level sequences
 * (Alt+E, I, R) assume. When no label letter is free a row simply gets no
 * mnemonic, so one letter can never run two commands.
 */
function assignItemAccessKeys(items: DesktopMenuItem[]): void {
  const used = new Set<string>();
  for (const item of items) {
    const letter = ITEM_ACCESS_KEYS[item.id];
    if (letter && !used.has(letter)) {
      used.add(letter);
      item.accessKey = letter;
    }
  }
  for (const item of items) {
    if (item.accessKey || item.separator || letterlessRow(item.id)) continue;
    const actionable = Boolean(item.command) || Boolean(item.window) || Boolean(item.projectId) || Boolean(item.externalApplication) || Boolean(item.submenu?.length);
    if (!actionable) continue;
    for (const ch of pick(item.label, "en").toLowerCase()) {
      if (ch >= "a" && ch <= "z" && !used.has(ch)) {
        used.add(ch);
        item.accessKey = ch;
        break;
      }
    }
  }
  for (const item of items) {
    if (!item.submenu?.length) continue;
    const children = item.submenu.map((child) => ({ ...child }));
    assignItemAccessKeys(children);
    item.submenu = children;
  }
}


export function getDesktopMenus(state: DesktopShellState): DesktopMenu[] {
  const { capabilities: caps, locale } = state;
  const onlineHelp = effectiveOnlineHelp(state);
  const presentation = state.presentation ?? DEFAULT_PRESENTATION;
  // Show on Top / Show on Bottom only address the Activities window layout.
  const layoutScopeOk = state.activeWindow === "schedule";
  const layoutScopeReason = layoutScopeOk ? undefined : unavailable(REASONS.activitiesWindow, locale);
  // WS-011 gates the Tab Groups submenu the way Help's procedure reads: a group is formed by moving the
  // active tab out of its group (engineering pages.txt:1738-1755), which needs a second open window, and
  // `Merge all Tab Groups` removes groupings that must exist first (:1762-1763).
  const tabGroupsTiled = Boolean(state.tabGroups && isTabGroupTiled(state.tabGroups));
  const tileReason = caps.hasMultipleWindows ? undefined : unavailable(REASONS.tileNeedsAnotherWindow, locale);
  // Tools > Disable Auto-Reorganization holds the painted order of the active window still, and CUBI
  // organizes rows in the two windows Help names as its example (engineering pages.txt:24288-24289):
  // Activities and Projects. Elsewhere the row states that there is no automatic reorganization to disable,
  // because Help scopes the setting to main windows whose data it reorganizes (:24302-24303).
  const autoReorgInScope = isAutoReorgWindow(state.activeWindow);
  const autoReorgOff = autoReorgInScope && (state.autoReorgDisabled ?? []).includes(state.activeWindow);
  const autoReorgReason = autoReorgInScope ? undefined : unavailable(REASONS.autoReorgWindow, locale);
  const windowShortcut = (key: WorkspaceMenuKey): string | undefined => {
    const index = state.openWindows.indexOf(key);
    return index >= 0 && index < 9 ? `Alt+${index + 1}` : undefined;
  };
  const windowItem = (key: WorkspaceMenuKey, shortcut = windowShortcut(key)): DesktopMenuItem => ({
    id: `window.${key}`,
    label: WINDOW_TITLES[key],
    shortcut,
    window: key,
    checked: state.activeWindow === key,
  });
  // The canonical seven stay listed even when closed so the flyout can reopen
  // them; any other open window is appended so no tab becomes menu-invisible.
  const windowSwitcher = [...WINDOW_SWITCHER];
  for (const key of state.openWindows) {
    if (!windowSwitcher.includes(key)) windowSwitcher.push(key);
  }
  const layoutReason = caps.hasLayout ? undefined : unavailable(REASONS.noLayout, locale);
  // File > Recent Projects (Help v26 Alt+F, J) lists "the last four projects that
  // were opened and opens" one. main.ts builds the list from the browser-local
  // preference already filtered against the session's authorized projects, and each
  // row hands its id to the same onProjectTabOpen handler the project tab strip
  // uses, so opening one goes through the server-side open rather than a second
  // selection path.
  const activeProjectTab = (state.projectTabs ?? []).find((tab) => tab.active)?.id ?? null;
  // Project > Set Default Project states its own result: the open project is
  // either the one this browser opens next, or it is not.
  const isOpenProjectDefault = Boolean(activeProjectTab && state.defaultProjectId === activeProjectTab);
  const recentProjects = state.recentProjects ?? [];
  const recentProjectsItem: DesktopMenuItem = recentProjects.length
    ? {
        id: "file.recent",
        label: { en: "Recent Projects", fa: "پروژه‌های اخیر" },
        submenu: recentProjects.map((project) => ({
          id: `file.recent.${project.id}`,
          label: { en: project.name, fa: project.name },
          projectId: project.id,
          checked: project.id === activeProjectTab,
        })),
      }
    : {
        // An empty preference must not render a flyout with no rows, so the Help
        // letter stays on a row that states why there is nothing to list.
        id: "file.recent",
        label: { en: "Recent Projects", fa: "پروژه‌های اخیر" },
        disabledReason: unavailable(REASONS.noRecentProjects, locale),
      };
  // Tools rows the administrator defined (Help v26 Ch.11: "You can add menu items for other
  // applications to the Tools menu", and "<Menu_Name> Required. The text to be shown in the Tools
  // menu"). They go straight onto the Tools menu in the served order — the tenant's entries first,
  // then the open project's own — because the /menu read already applied Help's rules: a
  // <VisibleInMenu>N</VisibleInMenu> row is absent (23092-23093) and a row Help disables through 23048-23049
  // or 23089-23091 arrives with `enabled: false` plus the reason, which this shell states instead
  // of re-deriving from its own guess about which projects are open.
  const externalApplicationItems: DesktopMenuItem[] = (state.externalApplications ?? []).map(
    (row) => ({
      id: `tools.application.${row.scope}.${row.entryName}`,
      label: { en: row.label, fa: row.label },
      externalApplication: { entryName: row.entryName, scope: row.scope },
      disabledReason: row.enabled
        ? undefined
        : unavailable(
            DISABLED_REASON_LABELS[row.disabledReason] ?? {
              en: row.disabledReason,
              fa: row.disabledReason,
            },
            locale,
          ),
    }),
  );
  // Edit commands need a server-issued write role first, then a row to act on.
  // The server re-checks PROJECT_WRITE; these reasons only explain the button.
  const writeReason = caps.canWrite ? undefined : unavailable(REASONS.noWrite, locale);
  const editSelectionReason = writeReason
    ?? (caps.hasSelectedActivity ? undefined : unavailable(REASONS.noSelection, locale));
  const pasteReason = writeReason
    ?? (caps.hasClipboard ? undefined : unavailable(REASONS.clipboard, locale));
  // Dissolve deletes the selected activity (pages.txt:2920-2926), so it takes the same
  // server-issued write role its Delete sibling demands, and then Help's own precondition
  // read off the relationships the host loaded (pages.txt:11287-11288).
  const dissolveReason = writeReason ?? dissolveRuleReason(caps, (reason) => unavailable(reason, locale));
  const hidden = new Set(state.hiddenToolbarGroups ?? []);
  const separator = (id: string): DesktopMenuItem => ({ id, label: { en: "—", fa: "—" }, separator: true });
  const toolbarLabel = (group: WorkspaceToolbarGroup): string => workspaceToolbarGroupLabel(locale, group);
  const menus: DesktopMenu[] = [
    {
      id: "workspace",
      accessKey: "f",
      label: { en: "File", fa: "فایل" },
      items: [
        { id: "file.new", label: { en: "New project…", fa: "پروژهٔ جدید…" }, window: "project", shortcut: "Ctrl+N" },
        { id: "file.open", label: { en: "Open project…", fa: "بازکردن پروژه…" }, window: "project", shortcut: "Ctrl+O" },
        recentProjectsItem,
        separator("workspace.sep1"),
        { id: "file.open-layout", label: { en: "Open Layout…", fa: "بازکردن چیدمان…" }, command: "layout.open", disabledReason: caps.canOpenFieldChooser ? undefined : unavailable(REASONS.noFields, locale) },
        { id: "file.save-layout", label: { en: "Save Layout", fa: "ذخیرهٔ چیدمان" }, command: "layout.save", shortcut: "Ctrl+S", disabledReason: layoutReason },
        { id: "file.save-layout-as", label: { en: "Save Layout As…", fa: "ذخیرهٔ چیدمان با نام…" }, command: "layout.save-as", disabledReason: layoutReason },
        separator("workspace.sep2"),
        {
          // Help v26: File > Select Project Portfolio (Alt-F, L) "Opens the Select a
          // Portfolio dialog box… When you open a portfolio, the module closes all open
          // projects, then displays the projects contained in the selected portfolio in the
          // Projects window" (pages.txt:2853-2862; procedure 6750-6759).
          id: "file.select-portfolio",
          label: { en: "Select Project Portfolio…", fa: "انتخاب پورتفوی پروژه…" },
          command: "dialog.select-portfolio",
          shortcut: "Alt+F, L",
        },
        { id: "file.settings", label: { en: "Project properties…", fa: "مشخصات پروژه…" }, command: "project.settings" },
        { id: "file.interchange", label: { en: "Import / Export…", fa: "ورود / خروجی…" }, command: "project.interchange" },
        {
          // Help v26 File > Check In: "Starts the Check In wizard. Use the Check In wizard to
          // check in open projects you currently have checked out." (pages.txt:2832-2837, printed
          // Page 27 of 93). The chord this row shows is Help's own — pages.txt:2050 binds "Alt-F, H"
          // to "Check In" — and h is one of the two File-menu access letters still unclaimed in this
          // shell, so unlike the rows below this one takes Help's letter rather than a free one.
          id: "file.check-in",
          label: { en: "Check In…", fa: "باز کردن قفل…" },
          command: "file.check-in",
          shortcut: "Alt+F, H",
        },
        {
          // Help v26 File > Check Out: "Starts the Check Out wizard. Use the Check Out wizard to
          // check out any open project." (pages.txt:2849-2852, printed Page 28 of 93), and Ch.13
          // walks the same path in prose: "Choose File, Check Out..." (pages.txt:27212). The chord
          // comes from pages.txt:2061, which binds "Alt-F, K" to "Check Out". Help lists Check In
          // first, so the rows keep Help's order.
          id: "file.check-out",
          label: { en: "Check Out…", fa: "قفل کردن…" },
          command: "file.check-out",
          shortcut: "Alt+F, K",
        },
        separator("workspace.sep3"),
        { id: "file.print", label: { en: "Print…", fa: "چاپ…" }, command: "file.print", shortcut: "Ctrl+P" },
        {
          // Help p.66 binds Alt+F, U to File > Page Setup. CUBI has the same
          // contract: the dialog writes the @page rules the print pass reads.
          id: "file.page-setup",
          label: { en: "Page Setup…", fa: "تنظیم صفحه…" },
          command: "dialog.page-setup",
          shortcut: "Alt+F, U",
        },
        {
          // Help p.66 binds Alt+F, S to File > Print Setup. In P6 Professional that
          // row opens the operating system's print dialog - printer, paper source,
          // quality - and printing itself stays under File > Print. The browser's
          // print sheet is that same dialog, and `file.print` is the command that
          // already opens it, so this row runs it rather than adding a second print
          // path CUBI would have to keep in step with the first.
          id: "file.print-setup",
          label: { en: "Print Setup…", fa: "تنظیمات چاپ…" },
          command: "file.print",
          shortcut: "Alt+F, S",
        },
        // Help v26 documents Print (Alt+F, P) and Print Preview (Alt+F, V) as two
        // rows. CUBI has one print path - the browser's print preview, which shows
        // the page as it will print and then prints it - so both rows dispatch that
        // one existing command instead of adding a second preview implementation.
        { id: "file.print-preview", label: { en: "Print preview", fa: "پیش‌نمایش چاپ" }, command: "file.print" },
        { id: "file.refresh", label: { en: "Refresh data", fa: "به‌روزرسانی داده" }, command: "workspace.refresh", shortcut: "F5" },
        {
          // Help v26 (File menu, Ctrl+W): Close All closes every open project and
          // the project-specific windows with it. CUBI keeps one active project
          // context per workspace, so the command clears the open project tabs
          // and returns to the session-authorized project register.
          id: "workspace.close-all",
          label: { en: "Close All", fa: "بستن همه" },
          command: "project.close-all",
          shortcut: "Ctrl+W",
        },
        {
          id: "workspace.close",
          label: { en: "Close window", fa: "بستن پنجره" },
          command: "project.close",
          disabledReason: caps.hasMultipleWindows ? undefined : unavailable(REASONS.singleWindow, locale),
        },
        separator("workspace.sep4"),
        { id: "file.exit", label: { en: "Exit", fa: "خروج" }, command: "file.exit" },
      ],
    },
    {
      id: "edit",
      accessKey: "e",
      label: { en: "Edit", fa: "ویرایش" },
      items: [
        {
          id: "edit.undo",
          label: { en: "Undo layout change", fa: "بازگردانی تغییر چیدمان" },
          command: "edit.undo",
          shortcut: "Ctrl+Z",
          disabledReason: caps.canUndoLayout ? undefined : unavailable(REASONS.undo, locale),
        },
        {
          id: "edit.redo",
          label: { en: "Redo layout change", fa: "اعمال دوبارهٔ تغییر چیدمان" },
          command: "edit.redo",
          shortcut: "Ctrl+Y",
          disabledReason: caps.canRedoLayout ? undefined : unavailable(REASONS.redo, locale),
        },
        separator("edit.sep1"),
        { id: "edit.cut", label: { en: "Cut", fa: "برش" }, command: "edit.cut", shortcut: "Ctrl+X", disabledReason: editSelectionReason },
        { id: "edit.copy", label: { en: "Copy", fa: "کپی" }, command: "edit.copy", shortcut: "Ctrl+C", disabledReason: editSelectionReason },
        { id: "edit.paste", label: { en: "Paste", fa: "چسباندن" }, command: "edit.paste", shortcut: "Ctrl+V", disabledReason: pasteReason },
        { id: "edit.delete", label: { en: "Delete Activity", fa: "حذف فعالیت" }, command: "edit.delete", shortcut: "Del", disabledReason: editSelectionReason },
        separator("edit.sep2"),
        // Help's "Using Hot Keys" documents Edit ▸ Add and Edit ▸ Assign as
        // flyouts, the second one carrying Alt+E, I, R/L/O/C/P/S. Every child
        // below runs a command the workspace already implements; the Help
        // children with no CUBI twin are listed in the parity matrix instead of
        // being bound to an unrelated surface.
        //
        // Row 97 repaired the last breach of that rule. The Activity Codes row
        // used to carry `admin.dictionaries`, which is Help's *Enterprise ▸
        // Activity Codes* surface (printed p. 50, pages.txt:4333-4341: "create,
        // edit, and delete global, project, and EPS activity codes and values" -
        // the Dictionaries Toolbar, scored PARTIAL in
        // docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv:30 because
        // nothing maintains the dictionary). Help's own row for this door is
        // printed p. 48: "Assign > Activity Codes - Opens the Assign Activity
        // Codes dialog box… you can assign activity code values and remove
        // existing activity code value assignments", with the window column
        // `Activities` (pages.txt:2948-2952), and the same page says "all of the
        // icons on this toolbar are enabled when the Activities window is active"
        // (pages.txt:4180-4182). CUBI's twin of that assign surface is
        // `tools.activity-codes`, which selects the Activity Details Codes tab
        // where GET /p6/codes is read and pairs are assigned or removed through
        // POST/DELETE /p6/code-assignments (main.ts:3885-3895,
        // help-toolbar-parity.tsv:18, witnessed by
        // apps/web/e2e/table-layout-line-numbers-prefs-v26.mjs scene 08). So the
        // row now runs its own twin, and the reason follows the same rule its
        // siblings use: an active Activities window with a row addressed enables
        // it, and no administrator role is required or claimed - role was never
        // Help's precondition for assigning a code value. What the mis-binding
        // cost is measured, not guessed: the row-96 walk pressed this row as the
        // served Viewer and read nineteen tabs back - `categories`,
        // `dictionaries`, `users`, `security`, `matrix`, `audit` among them -
        // through the one door that carried no reason. The durable cite for that
        // reading is the booked finding in row `admin-privilege-v26` of
        // docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv; the walk's own
        // witness.json under apps/web/e2e/artifacts/ is gitignored and this
        // row's re-walk replaces it with the repaired scenario 07.
        //
        // The label keeps its "(Dictionaries)" half: the tab reads the project
        // code dictionary, and the audit's context-menu rows ENG-CTX-023/055
        // (docs/qa/CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.tsv:24,:56) carry this
        // exact string, so changing it would move a derived table this line does
        // not own while saying nothing the tab contradicts.
        {
          id: "edit.add",
          label: { en: "Add…", fa: "افزودن…" },
          disabledReason: caps.canWrite ? undefined : unavailable(REASONS.noWrite, locale),
          submenu: [
            { id: "edit.add.activity", label: { en: "Activity…", fa: "فعالیت…" }, command: "project.add-activity" },
            { id: "edit.add.wbs", label: { en: "WBS…", fa: "ساختار شکست…" }, command: "project.add-wbs" },
          ],
        },
        {
          id: "edit.assign",
          label: { en: "Assign…", fa: "اختصاص…" },
          submenu: [
            {
              id: "edit.assign.resources",
              label: { en: "Resources…", fa: "منابع…" },
              command: "activity.assign-resources",
              disabledReason: caps.hasSelectedActivity ? undefined : unavailable(REASONS.noSelection, locale),
            },
            { id: "edit.assign.roles", label: { en: "Roles…", fa: "نقش‌ها…" }, window: "roles" },
            {
              id: "edit.assign.activity-codes",
              label: { en: "Activity Codes (Dictionaries)…", fa: "کدهای فعالیت (فرهنگ داده‌ها)…" },
              command: "tools.activity-codes",
              disabledReason: caps.hasSelectedActivity ? undefined : unavailable(REASONS.noSelection, locale),
            },
            {
              id: "edit.assign.predecessors",
              label: { en: "Predecessors…", fa: "پیش‌نیازها…" },
              command: "activity.predecessors",
              disabledReason: caps.hasSelectedActivity ? undefined : unavailable(REASONS.noSelection, locale),
            },
            {
              id: "edit.assign.successors",
              label: { en: "Successors…", fa: "پس‌نیازها…" },
              command: "activity.successors",
              disabledReason: caps.hasSelectedActivity ? undefined : unavailable(REASONS.noSelection, locale),
            },
          ],
        },
        // Help v26 prints Find as "Opens the Find dialog box… you can search for a value you specify
        // in the active window" with the window column `All` (pages.txt:3011-3015, printed p.30, and
        // the same sentence against Ctrl+F / Edit > Find on printed p.63 at pages.txt:5056-5060). The
        // Edit-menu table on printed p.14 gives the chord `Alt-E, F` (pages.txt:2089). The row is
        // therefore labelled Find, not "Find activities": it searches whichever window is active.
        { id: "edit.find", label: { en: "Find…", fa: "یافتن…" }, command: "edit.find", shortcut: "Ctrl+F" },
        // Help v26 lists Find Next (Alt-E, N, pages.txt:2090, and F3, pages.txt:5070) as a separate
        // Edit row that repeats "the search criteria you previously entered in the Find dialog box".
        // Both rows run real commands here: Find opens the dialog for the active window, Find Next
        // steps to the next occurrence of that remembered criteria and wraps at the last one.
        { id: "edit.find-next", label: { en: "Find Next", fa: "یافتن مورد بعدی" }, command: "edit.find-next", shortcut: "F3" },
        // Help v26 pages.txt:3030-3032 and 5074-5076 keep Replace with Find: it replaces the text
        // found in the search results, so it is disabled on a surface with no rows to search.
        {
          id: "edit.replace",
          label: { en: "Replace…", fa: "جایگزینی…" },
          command: "edit.replace",
          shortcut: "Ctrl+R",
          disabledReason: caps.hasActivities ? undefined : unavailable(REASONS.replace, locale),
        },
        { id: "edit.group-wbs", label: { en: "Group by WBS", fa: "گروه‌بندی بر اساس WBS" }, command: "edit.group-wbs", checked: caps.groupByWbs },
        { id: "edit.sort-toggle", label: { en: "Reverse sort direction", fa: "معکوس کردن جهت ترتیب" }, command: "edit.sort-toggle" },
        separator("edit.sep3"),
        {
          id: "edit.select-all",
          label: { en: "Select All Activities", fa: "انتخاب همهٔ فعالیت‌ها" },
          command: "edit.select-all",
          shortcut: "Ctrl+A",
          disabledReason: caps.hasActivities ? undefined : unavailable(REASONS.noActivities, locale),
        },
        {
          id: "edit.link",
          label: { en: "Link Activities…", fa: "پیوند فعالیت‌ها…" },
          command: "edit.link",
          disabledReason: caps.hasSelectedActivity ? undefined : unavailable(REASONS.noSelection, locale),
        },
        {
          id: "edit.unlink",
          label: { en: "Unlink Activities…", fa: "قطع پیوند فعالیت‌ها…" },
          command: "edit.unlink",
          disabledReason: !caps.hasMultiSelection
            ? unavailable(REASONS.noMultiSelection, locale)
            : caps.hasRelationships ? undefined : unavailable(REASONS.noRelationships, locale),
        },
        { id: "edit.fill-down", label: { en: "Fill Down", fa: "پرکردن به پایین" }, shortcut: "Ctrl+E", disabledReason: unavailable(REASONS.fillDown, locale) },
        // Help v26: "Dissolve - Deletes the selected activity and joins its predecessor and
        // successor activities with a finish to start relationship" (pages.txt:2920-2926),
        // chord Alt-E, O (pages.txt:2077). The row runs `edit.dissolve`, which posts
        // /p6/activities/<id>/dissolve through activity-dissolve-command.ts. It is disabled only
        // by Help's row rule (pages.txt:11287-11288), which names the missing half when the
        // host supplied the refusal, states Help's precondition when it answered only the
        // coarser boolean, and says the links are not loaded when nothing was measured at all.
        { id: "edit.dissolve", label: { en: "Dissolve", fa: "انحلال" }, command: "edit.dissolve", disabledReason: dissolveReason },
        // Help v26 gives this row twice: the Edit menu table lists it after Spell Check
        // (pages.txt:2093, printed page 14 of 93) and the same name carries its own row
        // description with the window column `All` (pages.txt:3050). Every procedure that
        // starts from it opens with "Choose Edit, User Preferences" - including "Change my
        // password" (printed page 83 of 93), whose first step had no row here at all: the
        // dialog was mounted only under View and Tools. This row runs the same command as
        // view.preferences. It deliberately claims no letter: the Edit menu already binds U
        // to edit.undo, and Alt-E, U is a keyboard-parity row (ENG-KEY-K039) whose re-probe
        // belongs to that unit, not to this one.
        {
          id: "edit.preferences",
          label: { en: "User Preferences…", fa: "ترجیحات کاربر…" },
          command: "dialog.user-preferences",
        },
      ],
    },
    {
      id: "view",
      accessKey: "v",
      label: { en: "View", fa: "نما" },
      items: [
        {
          id: "view.fields",
          label: { en: "Columns…", fa: "ستون‌ها…" },
          command: "view.fields",
          disabledReason: caps.canOpenFieldChooser ? undefined : unavailable(REASONS.noFields, locale),
        },
        { id: "view.filters", label: { en: "Filters…", fa: "فیلترها…" }, command: "dialog.filters" },
        { id: "view.group-sort", label: { en: "Group and Sort…", fa: "گروه‌بندی و ترتیب…" }, command: "dialog.group-sort" },
        { id: "view.timescale", label: { en: "Timescale…", fa: "مقیاس زمانی…" }, command: "dialog.timescale" },
        // CB-69 - Help's Hot Keys table puts this row between Timescale (Alt-V, M) and Table Font and
        // Row (Alt-V, N): "Alt-V, P  Progress Spotlight" (engineering pages.txt:2104), and Ch.6 names
        // the same route - "choose View, Progress Spotlight, or click [icon] on the Tools toolbar"
        // (:15041-15042). It is a checkmark row, not a dialog: the toolbar reference calls it
        // "Enables or disables the Progress Spotlight feature" (:3156).
        {
          id: "view.progress-spotlight",
          label: { en: "Progress Spotlight", fa: "نورافکن پیشرفت" },
          command: "view.toggle-progress-spotlight",
          checked: state.progressSpotlight === true,
          disabledReason: state.activeWindow !== "schedule"
            ? unavailable(REASONS.activitiesWindow, locale)
            : state.ganttVisible === false
              ? unavailable(REASONS.spotlightNoGantt, locale)
              : !state.spotlightBand
                ? unavailable(REASONS.spotlightNoDataDate, locale)
                : caps.hasActivities
                  ? undefined
                  : unavailable(REASONS.noActivities, locale),
        },
        { id: "view.bars", label: { en: "Bar Styles…", fa: "سبک میله‌ها…" }, command: "dialog.bars" },
        { id: "view.font-row", label: { en: "Table Font and Row…", fa: "قلم و ردیف جدول…" }, command: "dialog.font-row" },
        // Help v26 lists this row in View ("Using Hot Keys", pages.txt:2119) and describes
        // the sheet in "Chart Box Template dialog box" (pages.txt:29783-29795): an ordered
        // list of data elements with a width, a height and a total, edited through Add /
        // Delete / Shift Up / Shift Down, previewed in a Sample Box.
        { id: "view.chart-box", label: { en: "Chart Box Template…", fa: "الگو کادر نمودار…" }, command: "dialog.chart-box-template" },
        { id: "view.preferences", label: { en: "User Preferences…", fa: "ترجیحات کاربر…" }, command: "dialog.user-preferences" },
        { id: "view.line-numbers", label: { en: "Line Numbers", fa: "شمارهٔ ردیف" }, command: "view.line-numbers", checked: presentation.table.lineNumbers },
        { id: "view.title-bar", label: { en: "Title Bar", fa: "نوار عنوان" }, command: "view.title-bar", checked: presentation.chrome.titleBar },
        { id: "view.menu-bar", label: { en: "Menu Bar", fa: "نوار منو" }, command: "view.menu-bar", checked: presentation.chrome.menuBar },
        { id: "view.status-bar", label: { en: "Status Bar", fa: "نوار وضعیت" }, command: "view.status-bar", checked: presentation.chrome.statusBar },
        { id: "view.tool-rails", label: { en: "Tool Rails", fa: "ریل‌های ابزار" }, command: "view.tool-rails", checked: presentation.chrome.toolRails },
        separator("view.sep1"),
        {
          id: "view.expand-all",
          label: { en: "Expand All", fa: "بازکردن همه" },
          command: "view.expand-all",
          shortcut: "Ctrl+Num +",
          disabledReason: caps.hasWbs && caps.groupByWbs ? undefined : unavailable(REASONS.noWbsGroup, locale),
        },
        {
          id: "view.collapse-all",
          label: { en: "Collapse All", fa: "بستن همه" },
          command: "view.collapse-all",
          shortcut: "Ctrl+Num -",
          disabledReason: caps.hasWbs && caps.groupByWbs ? undefined : unavailable(REASONS.noWbsGroup, locale),
        },
        {
          id: "view.collapse-to",
          label: { en: "Collapse To…", fa: "بستن تا…" },
          command: "view.collapse-to",
          disabledReason: caps.hasWbs && caps.groupByWbs ? undefined : unavailable(REASONS.noWbsGroup, locale),
        },
        { id: "view.zoom-in", label: { en: "Zoom in", fa: "بزرگ‌نمایی" }, command: "view.zoom-in" },
        { id: "view.zoom-out", label: { en: "Zoom out", fa: "کوچک‌نمایی" }, command: "view.zoom-out" },
        { id: "view.fit", label: { en: "Fit to window", fa: "تناسب با پنجره" }, command: "view.fit" },
        { id: "view.toggle-wbs", label: { en: "Show project WBS", fa: "نمایش WBS پروژه" }, command: "view.toggle-wbs" },
        { id: "view.toggle-gantt", label: { en: "Show Gantt Chart", fa: "نمایش گانت" }, command: "view.toggle-gantt" },
        {
          id: "view.toggle-details",
          label: state.detailsVisible === false
            ? { en: "Show Details", fa: "نمایش جزئیات" }
            : { en: "Hide Details", fa: "پنهان کردن جزئیات" },
          command: "view.toggle-details",
          checked: state.detailsVisible !== false,
        },
        separator("view.sep-layouts"),
        {
          id: "view.top-table",
          label: { en: "Show on Top: Activity Table", fa: "نمایش در بالا: جدول فعالیت‌ها" },
          command: "view.top-table",
          checked: state.activityTopLayout === "table-only",
          disabledReason: layoutScopeOk ? undefined : layoutScopeReason,
        },
        {
          id: "view.top-table-gantt",
          label: { en: "Show on Top: Table + Gantt Chart", fa: "نمایش در بالا: جدول + نمودار گانت" },
          command: "view.top-table-gantt",
          checked: (state.activityTopLayout ?? "table-gantt") === "table-gantt",
          disabledReason: layoutScopeOk ? undefined : layoutScopeReason,
        },
        {
          id: "view.top-network",
          label: { en: "Show on Top: Activity Network", fa: "نمایش در بالا: شبکهٔ فعالیت‌ها" },
          command: "view.top-network",
          checked: state.activityTopLayout === "activity-network",
          disabledReason: !layoutScopeOk ? layoutScopeReason : caps.hasRelationships ? undefined : unavailable(REASONS.noRelationships, locale),
        },
        {
          // Help Ch.7 printed p.38 of 48: "Choose View, Show on Top or Show on Bottom, Activity Usage
          // Spreadsheet." The usage views' other three entries are bottom-only (p.27 and p.40 of 48),
          // which is why only this one appears under Show on Top.
          id: "view.top-usage-spreadsheet",
          label: { en: "Show on Top: Activity Usage Spreadsheet", fa: "نمایش در بالا: صفحه‌گستردهٔ مصرف فعالیت" },
          command: "view.top-usage-spreadsheet",
          checked: state.activityTopLayout === "activity-usage-spreadsheet",
          disabledReason: !layoutScopeOk
            ? layoutScopeReason
            : caps.hasAssignmentPeriods ? undefined : unavailable(REASONS.noAssignmentPeriods, locale),
        },
        {
          // Help Ch.7 printed p.22 of 48: "Choose View, Activity Network, Activity Network Options."
          id: "view.activity-network",
          label: { en: "Activity Network", fa: "شبکهٔ فعالیت‌ها" },
          submenu: [
            {
              id: "view.network-options",
              label: { en: "Activity Network Options…", fa: "گزینه‌های شبکهٔ فعالیت‌ها…" },
              command: "view.network-options",
              disabledReason: !layoutScopeOk ? layoutScopeReason : caps.hasRelationships ? undefined : unavailable(REASONS.noRelationships, locale),
            },
          ],
        },
        {
          id: "view.bottom-details",
          label: { en: "Show on Bottom: Activity Details", fa: "نمایش در پایین: جزئیات فعالیت" },
          command: "view.bottom-details",
          checked: (state.activityBottomLayout ?? "details") === "details",
          disabledReason: layoutScopeOk ? undefined : layoutScopeReason,
        },
        {
          id: "view.bottom-trace",
          label: { en: "Show on Bottom: Trace Logic", fa: "نمایش در پایین: ردیابی منطق" },
          command: "view.bottom-trace",
          checked: state.activityBottomLayout === "trace-logic",
          disabledReason: !layoutScopeOk
            ? layoutScopeReason
            : caps.hasSelectedActivity && caps.hasRelationships ? undefined : unavailable(caps.hasSelectedActivity ? REASONS.noRelationships : REASONS.noSelection, locale),
        },
        {
          id: "view.bottom-usage-spreadsheet",
          label: { en: "Show on Bottom: Activity Usage Spreadsheet", fa: "نمایش در پایین: صفحه‌گستردهٔ مصرف فعالیت" },
          command: "view.bottom-usage-spreadsheet",
          checked: state.activityBottomLayout === "usage-spreadsheet",
          disabledReason: !layoutScopeOk
            ? layoutScopeReason
            : caps.hasAssignmentPeriods ? undefined : unavailable(REASONS.noAssignmentPeriods, locale),
        },
        {
          id: "view.bottom-usage-profile",
          label: { en: "Show on Bottom: Activity Usage Profile", fa: "نمایش در پایین: نیم‌رخ مصرف فعالیت" },
          command: "view.bottom-usage-profile",
          checked: state.activityBottomLayout === "usage-profile",
          disabledReason: !layoutScopeOk
            ? layoutScopeReason
            : caps.hasAssignmentPeriods ? undefined : unavailable(REASONS.noAssignmentPeriods, locale),
        },
        {
          id: "view.bottom-none",
          label: { en: "Show on Bottom: None", fa: "نمایش در پایین: بدون نما" },
          command: "view.bottom-none",
          checked: state.activityBottomLayout === "none",
          disabledReason: layoutScopeOk ? undefined : layoutScopeReason,
        },
        separator("view.sep2"),
        // Help Ch.9's "View, Layout, Open" register: the tracking layouts themselves (their
        // columns, bars, profile, filters, group-and-sort and timescale) are the object, so this
        // row opens that window rather than the CUBI activity-layout chooser above, which stores a
        // presentation snapshot in the layout document.
        { id: "view.tracking-layouts", label: { en: "Tracking Layouts…", fa: "چیدمان‌های رهگیری…" }, command: "view.tracking-layouts" },
        { id: "view.calendar", label: { en: "Switch calendar display", fa: "تغییر تقویم نمایش" }, command: "admin.calendar" },
        // CB-64: Help's shape for this procedure is a flyout whose rows are the toolbars themselves - "choose View,
        // then point to Toolbars", then "Select the toolbar you want to show or hide. A checkmark next to the toolbar
        // name indicates that it is currently displayed. After selecting the toolbar you want to show or hide, the
        // menu closes" (pages.txt:2341-2345). In CUBI the toolbars a user shows or hides are the rail families of the
        // v2 document, the same `visible` flag the rails paint and the Customize dialog ticks
        // (`workspace-toolbar-config.ts:247`, `:314`), so the flyout reads `railToolbars` rather than a second list.
        {
          id: "view.toolbars",
          label: { en: "Toolbars", fa: "نوارهای ابزار" },
          submenu: [
            ...(state.railToolbars ?? []).map((family) => {
              const name = translateWorkspaceUiText(locale, family.en, family.fa);
              return {
                id: `view.rail-toolbar-${family.id}`,
                label: { en: name, fa: name },
                command: `view.rail-toolbar-${family.id}` as DesktopCommand,
                checked: family.visible,
              };
            }),
            // "To show or hide multiple toolbars: 1. Choose View, Toolbars, Customize" (pages.txt:2347-2348). The
            // dialog behind this row is the one the rail menu opens, so the flyout adds an entrance, not a copy.
            separator("view.sep-toolbar-customize"),
            {
              id: "view.toolbars-customize",
              label: { en: "Customize…", fa: "سفارشی‌سازی…" },
              command: "view.toolbars-customize" as DesktopCommand,
            },
          ],
        },
        {
          // "To reset all toolbars and menus, choose View, Reset All Toolbars" (pages.txt:2296). Help prints no
          // checkmark for it and no chord, so it is a plain action row: what it may and may not touch is CB-62a's
          // contract, and the rail menu keeps its own entry beside the lock.
          id: "view.reset-all-toolbars",
          label: { en: "Reset All Toolbars", fa: "بازنشانی همهٔ نوارهای ابزار" },
          command: "view.reset-all-toolbars" as DesktopCommand,
        },
        // The rows below are CUBI's own command strip, not Help's toolbar list: hiding one takes that section out of
        // the desktop band that `renderToolbar` paints, a different surface from the rails the flyout governs. CB-64
        // says so in the label, because "Edit" appeared in both lists and meant one of them at random.
        ...WORKSPACE_TOOLBAR_GROUPS.map((group) => ({
          id: `view.toolbar-${group}`,
          label: { en: `Main Toolbar: ${toolbarLabel(group)}`, fa: `نوار ابزار اصلی: ${toolbarLabel(group)}` },
          command: `view.toolbar-${group}` as DesktopCommand,
          checked: !hidden.has(group),
        })),
        // CB-61: the lock belongs to the group of rows that govern the toolbar area itself, after
        // the family toggles and before the theme block. The rail menu keeps its own entry because
        // that is where the drag affordance it freezes is opened.
        {
          id: "view.lock-all-toolbars",
          label: { en: "Lock All Toolbars", fa: "قفل همه نوارهای ابزار" },
          command: "view.lock-all-toolbars" as DesktopCommand,
          checked: Boolean(state.toolbarsLocked),
        },
        separator("view.sep3"),
        { id: "view.theme-classic", label: { en: "CUBI Classic — Version 26 Reference", fa: "CUBI کلاسیک — مرجع نسخه ۲۶" }, command: "view.theme-classic", checked: (state.theme ?? "classic") === "classic" },
        { id: "view.theme-modern", label: { en: "CUBI Modern 3D", fa: "CUBI مدرن سه‌بعدی" }, command: "view.theme-modern", checked: state.theme === "modern" },
        { id: "view.theme-graphite", label: { en: "CUBI Graphite", fa: "CUBI گرافیت" }, command: "view.theme-graphite", checked: state.theme === "graphite" },
        { id: "view.theme-arctic", label: { en: "CUBI Arctic", fa: "CUBI قطبی" }, command: "view.theme-arctic", checked: state.theme === "arctic" },
        { id: "view.theme-copper", label: { en: "CUBI Copper", fa: "CUBI مس" }, command: "view.theme-copper", checked: state.theme === "copper" },
        { id: "view.theme-midnight", label: { en: "CUBI Midnight", fa: "CUBI نیمه‌شب" }, command: "view.theme-midnight", checked: state.theme === "midnight" },
        separator("view.sep4"),
        {
          // Help v26 names the flyout in each procedure step: "choose View, Tab Groups, New Horizontal
          // Tab Group" (engineering pages.txt:1740), "…New Vertical Tab Group" (:1755) and "…Merge all Tab
          // Groups" (:1768). No accelerator is printed for any of them in the Hot Keys table, so the rows
          // carry the menu mnemonic only.
          id: "view.tab-groups",
          label: { en: "Tab Groups", fa: "گروه‌های زبانه" },
          submenu: [
            {
              id: "view.tab-groups.horizontal",
              label: { en: "New Horizontal Tab Group", fa: "گروه زبانهٔ افقی تازه" },
              command: "view.tab-group-horizontal",
              disabledReason: tileReason,
            },
            {
              id: "view.tab-groups.vertical",
              label: { en: "New Vertical Tab Group", fa: "گروه زبانهٔ عمودی تازه" },
              command: "view.tab-group-vertical",
              disabledReason: tileReason,
            },
            {
              id: "view.tab-groups.merge",
              label: { en: "Merge all Tab Groups", fa: "ادغام همهٔ گروه‌های زبانه" },
              command: "view.tab-group-merge",
              disabledReason: tabGroupsTiled ? undefined : unavailable(REASONS.nothingTiled, locale),
            },
          ],
        },
        {
          id: "view.windows",
          label: { en: "Windows", fa: "پنجره‌ها" },
          submenu: windowSwitcher.map((key) => windowItem(key)),
        },
        {
          id: "view.close-window",
          label: { en: "Close current window", fa: "بستن پنجرهٔ جاری" },
          command: "project.close",
          disabledReason: caps.hasMultipleWindows ? undefined : unavailable(REASONS.singleWindow, locale),
        },
      ],
    },
    {
      id: "project",
      accessKey: "p",
      label: { en: "Project", fa: "پروژه" },
      items: [
        {
          id: "project.activities",
          label: WINDOW_TITLES.schedule,
          window: "schedule",
          shortcut: windowShortcut("schedule"),
        },
        // Help's Project menu opens the WBS and Thresholds windows directly
        // (Alt+P, W and Alt+P, T); CUBI has both windows, only the rows were
        // missing, so the letters ran no command at all.
        { id: "project.wbs", label: WINDOW_TITLES.wbs, window: "wbs", shortcut: windowShortcut("wbs") },
        { id: "project.thresholds", label: WINDOW_TITLES.thresholds, window: "thresholds", shortcut: windowShortcut("thresholds") },
        // Help v26 (p.44) also opens Resource Assignments, Expenses, Work Products
        // and Documents, Issues and Risks from the Project menu. CUBI already ships
        // all five windows - the Project toolbar rail opens them - so these rows
        // point at the same canonical windows instead of adding a second surface,
        // and the letters Help prints (S, E, D, I, R) belong to them.
        { id: "project.assignments-window", label: WINDOW_TITLES.assignments, window: "assignments", shortcut: windowShortcut("assignments") },
        { id: "project.expenses-window", label: WINDOW_TITLES.expenses, window: "expenses", shortcut: windowShortcut("expenses") },
        { id: "project.documents-window", label: WINDOW_TITLES.documents, window: "documents", shortcut: windowShortcut("documents") },
        { id: "project.issues-window", label: WINDOW_TITLES.issues, window: "issues", shortcut: windowShortcut("issues") },
        { id: "project.risks-window", label: WINDOW_TITLES.risks, window: "risks", shortcut: windowShortcut("risks") },
        { id: "project.settings", label: { en: "Project properties…", fa: "مشخصات پروژه…" }, command: "project.settings" },
        {
          // Help p.68 Project > Set Default Project, hot key Alt+P, P (p.44). CUBI has
          // no server field for a session default, so the row writes the same
          // browser-local, per-user register the recent projects use; bootstrap still
          // re-checks the id against the projects this session is authorized to open.
          id: "project.set-default",
          label: { en: "Set Default Project", fa: "تنظیم پروژهٔ پیش‌فرض" },
          command: "project.set-default",
          shortcut: "Alt+P, P",
          checked: isOpenProjectDefault,
        },
        { id: "project.add-wbs", label: { en: "Add WBS element", fa: "افزودن عنصر WBS" }, command: "project.add-wbs" },
        {
          id: "project.add-activity",
          label: { en: "Add activity", fa: "افزودن فعالیت" },
          command: "project.add-activity",
          shortcut: "Insert",
          disabledReason: caps.hasWbs ? undefined : unavailable(REASONS.noWbs, locale),
        },
        {
          id: "project.edit-activity",
          label: { en: "Edit selected activity", fa: "ویرایش فعالیت انتخاب‌شده" },
          command: "project.edit-activity",
          shortcut: "Enter",
          disabledReason: caps.hasSelectedActivity ? undefined : unavailable(REASONS.noSelection, locale),
        },
        { id: "project.relationships", label: { en: "Relationships", fa: "روابط" }, window: "schedule" },
        {
          id: "project.additional-activities",
          label: { en: "Additional Activities View", fa: "نمای فعالیت‌های تکمیلی" },
          disabledReason: unavailable(REASONS.additionalActivities, locale),
        },
        { id: "project.schedule", label: { en: "Schedule activities", fa: "زمان‌بندی فعالیت‌ها" }, command: "tools.run-schedule", shortcut: "F9" },
        { id: "project.schedule-options", label: { en: "Schedule options", fa: "تنظیمات زمان‌بندی" }, command: "project.schedule-options" },
        { id: "project.formula", label: { en: "Formula editor", fa: "ویرایشگر فرمول" }, command: "tools.formula" },
        { id: "project.reference", label: { en: "Scheduling reference", fa: "مرجع زمان‌بندی" }, command: "tools.reference" },
        separator("project.sep1"),
        { id: "project.assign-resources", label: { en: "Assign resources…", fa: "تخصیص منابع…" }, command: "activity.assign-resources" },
        { id: "project.predecessors", label: { en: "Assign predecessors…", fa: "تخصیص پیش‌نیاز…" }, command: "activity.predecessors" },
        { id: "project.successors", label: { en: "Assign successors…", fa: "تخصیص پس‌نیاز…" }, command: "activity.successors" },
        // This row used to be parked with REASONS.leveling ("not available in this
        // workspace yet"). CB-16 shipped the dialog, so the reason contradicted the
        // product and made the Help chord look unbindable; the row now runs the same
        // command as Tools > Level Resources and is disabled only for what really
        // blocks it - a project whose activities have not loaded. The documented chord
        // stays on the Tools row (Help binds <Shift>+<F9> under Tools, not Project).
        { id: "project.level", label: { en: "Level resources…", fa: "تسطیح منابع…" }, command: "dialog.level-resources", disabledReason: caps.hasActivities ? undefined : unavailable(REASONS.noActivities, locale) },
        // Baselines and Update Progress ship on canonical pages (the Cost page holds
        // the stored baselines plus the capture form; the Progress window holds the
        // progress entry), so these rows open those pages instead of sitting disabled.
        { id: "project.baseline", label: { en: "Baselines…", fa: "خطوط مبنا…" }, window: "cost" },
        { id: "project.compare", label: { en: "Compare baselines…", fa: "مقایسهٔ خطوط مبنا…" }, disabledReason: unavailable(REASONS.compare, locale) },
        { id: "project.progress", label: { en: "Update progress…", fa: "به‌روزرسانی پیشرفت…" }, window: "progress" },
      ],
    },
    {
      id: "organization",
      accessKey: "o",
      label: { en: "Organization", fa: "سازمان" },
      items: [
        // Project-scoped organizational data. This is not an Enterprise
        // environment selector: every entry opens a project window backed by
        // the project's own persisted facts.
        { id: "org.resources", label: WINDOW_TITLES.resources, window: "resources" },
        { id: "org.roles", label: WINDOW_TITLES.roles, window: "roles" },
        { id: "org.calendars", label: WINDOW_TITLES.calendars, window: "calendars" },
        { id: "org.dictionaries", label: { en: "Dictionaries…", fa: "فهرست‌ها…" }, command: "admin.dictionaries", disabledReason: caps.canAdminister ? undefined : unavailable(REASONS.admin, locale) },
        separator("org.sep1"),
        { id: "org.obs", label: { en: "OBS…", fa: "OBS…" }, command: "project.settings" },
      ],
    },
    {
      id: "tools",
      accessKey: "t",
      label: { en: "Tools", fa: "ابزارها" },
      items: [
        // Help's Tools menu leads with the scheduling commands. Each row below
        // runs an existing command or opens an existing canonical window; no
        // second scheduler or progress screen is introduced.
        { id: "tools.schedule", label: { en: "Schedule…", fa: "زمان‌بندی…" }, command: "tools.run-schedule", shortcut: "F9" },
        // Help p.34 and the Tools toolbar row: Check Schedule opens the parameter
        // sheet whose Check Schedule button runs the analysis over the saved
        // activities. Enabled whenever the workspace has activities loaded, which
        // is the same state that makes the Activities window the active window.
        { id: "tools.check-schedule", label: { en: "Check Schedule…", fa: "بررسی زمان‌بندی…" }, command: "dialog.check-schedule", disabledReason: caps.hasActivities ? undefined : unavailable(REASONS.activities, locale) },
        // Help v26 Ch.11 "Project Checker" (printed "Page 29 of 31" to "Page 31 of 31"), with the
        // dialog's own field list in Ch.14 "Project Checker Dialog Box" (printed "Page 116 of 187").
        // The window runs the 22 checks against the projects a reader adds to the list and reads the
        // register back, so the row is offered whenever a project is open: the checker assesses
        // project data, not a selection of activities, and Help's SQLite sentence gives every user
        // access. The server's privilege box stays the authority.
        { id: "tools.project-checker", label: { en: "Project Checker…", fa: "بررسی پروژه…" }, command: "tools.project-checker" },
        // Help v26 chapter 6 (Tools menu): Level Resources opens the leveling
        // dialog over the catalogue contract and runs the leveled calculation.
        // The chord is Help's own (Using Shortcut Keys, PDF p.46): <Shift>+<F9>.
        { id: "tools.level-resources", label: { en: "Level Resources…", fa: "ترازبندی منابع…" }, command: "dialog.level-resources", shortcut: "Shift+F9", disabledReason: caps.hasActivities ? undefined : unavailable(REASONS.noActivities, locale) },
        // Help v26 Ch.6: Tools > Apply Actuals. The dialog lists the session's projects with
        // their own data dates and applies the periods up to the new one, so this row opens
        // that window (workspace-apply-actuals.ts over p6-apply-actuals.v1) rather than
        // switching to the Tracking window that stood in for it before the surface existed.
        // The Persian row matches the dialog's own heading.
        { id: "tools.apply-actuals", label: { en: "Apply Actuals…", fa: "ثبت عملکرد…" }, command: "tools.apply-actuals" },
        // Help v26 Ch.3 names Update Progress in the toolbar sentence and Ch.14 (printed "Page
        // 181 of 187") gives it a dialog of its own with the New Data Date, the three "Update
        // Progress For" rules and the recalculation switch. CUBI mounts that dialog over the
        // p6-update-progress.v1 family (workspace-update-progress.ts), so the row runs the
        // command instead of dropping the user on the Progress window that stood in for it.
        { id: "tools.update-progress", label: { en: "Update Progress…", fa: "به‌روزرسانی پیشرفت…" }, command: "tools.update-progress" },
        // Help v26 Ch.11 "Performing Top-down Estimation" (printed "Page 27 of 31" to "Page 29 of
        // 31") opens one window for all three procedures with "Choose Tools, Top Down Estimation.",
        // and Ch.14 "Top Down Estimation Dialog Box" (printed "Page 176 of 187" to "Page 177 of
        // 187") names its controls: the Resource Units to Estimate checkboxes, the Activities to
        // Estimate read-outs, and the Estimation Method section with Prior Experience, Function
        // Point and the Apply adjustment rule. CUBI mounts that window over p6-top-down-
        // estimation.v1 (workspace-top-down-estimation.ts), and the row is offered whenever the
        // project has activities: Ch.11 estimates the resource units distributed across them, and
        // the server's privilege box stays the authority for Apply and Save As.
        { id: "tools.top-down-estimation", label: { en: "Top Down Estimation…", fa: "تخمین بالا به پایین…" }, command: "tools.top-down-estimation", disabledReason: caps.hasActivities ? undefined : unavailable(REASONS.noActivities, locale) },
        { id: "tools.period-performance", label: { en: "Store Period Performance…", fa: "ذخیرهٔ عملکرد دوره…" }, command: "tools.period-performance" },
        // Help v26 Ch.11 opens the register with "Choose Tools, Job Services."
        // (engineering pages.txt:23579) and the hot-key page binds Alt-T, J to it
        // (:2182); the Tools toolbar table adds that the row "appears only when P6
        // Professional is connected to a P6 Professional database" and otherwise
        // "Opens the Job Services dialog box" (:3736-3740). CUBI ships that dialog
        // over p6-job-services.v1 (workspace-job-services.ts), whose list, Job
        // Details tab and Job Options tab are the surfaces Ch.14 prints
        // (:32792-32847). The window asks the session for Ch.12's
        // global.administer_job_services access level, the "Administer Job Services
        // option" that page describes (:26218-26222): a holder gets Add, Delete and
        // Save, a reader gets the register alone. One divergence is recorded in the
        // window's own text: the Job Service Server component is not installed here,
        // so a job is stored and scheduled but never executed, which is what
        // :23560-23561 predicts for an installation without the component (see
        // workspace-job-services.ts).
        { id: "tools.job-services", label: { en: "Job Services…", fa: "سرویس‌های کاری…" }, command: "tools.job-services" },
        // Help v26 (pages.txt:2179-2181 and the Tools toolbar table at
        // pages.txt:5855-5882) gives Tools > Summarize a hot key of its own,
        // Alt-T, Z, and a fly-out whose two children name the project set the
        // roll-up addresses: Open Projects and All Projects. The row carries the
        // default command and the children carry theirs, which is how the Reports
        // and Publish fly-outs above already express a target; the dialog behind
        // all three is one surface over the `p6-summarize.v1` catalogue and its
        // Scope control shows whichever row opened it.
        {
          id: "tools.summarize",
          label: { en: "Summarize…", fa: "خلاصه‌سازی…" },
          command: "dialog.summarize",
          submenu: [
            { id: "tools.summarize.open-projects", label: { en: "Open Projects", fa: "پروژه‌های باز" }, command: "dialog.summarize.open_projects" },
            { id: "tools.summarize.all-projects", label: { en: "All Projects", fa: "همهٔ پروژه‌ها" }, command: "dialog.summarize.all_projects" },
          ],
        },
        // Help v26 Ch.11: Tools > Global Change. The register's own read of the catalogue
        // decides which fields, operators and audiences the window offers, and a member
        // without project.run_global_change sees the writes disabled with that privilege
        // named, so this row opens for everyone the way chunk 482 describes.
        { id: "tools.global-change", label: { en: "Global Change…", fa: "تغییر سراسری…" }, command: "tools.global-change" },
        // Help v26 Ch.11: "You can disable this feature temporarily per view (Tools, Disable
        // Auto-Reorganization)" (engineering pages.txt:24291) and "With any window active, choose Tools,
        // Disable Auto-Reorganization" (:24321). The label stays Help's wording in both states: "By default,
        // Disable Auto-Reorganization is turned off" and "A square outline surrounding the icon on the menu
        // or in the toolbar indicates that Auto-Reorganization is currently disabled" (:24327-24330), so the
        // row is a checked switch rather than a renamed action, and it carries no ellipsis because it opens
        // no dialog.
        {
          id: "tools.auto-reorg",
          label: { en: "Disable Auto-Reorganization", fa: "غیرفعال‌کردن بازآرایی خودکار" },
          command: "tools.auto-reorg",
          shortcut: "Shift+F12",
          checked: autoReorgOff,
          disabledReason: autoReorgReason,
        },
        // Help v26 printed p.103 of 187 names this row's own dialog: "Use the Monitor Thresholds
        // dialog box to monitor all of the open project's thresholds at once" (pages.txt:33364-33366).
        // Opening the Thresholds register instead was a stand-in: the register edits definitions, the
        // dialog runs a monitor over them. The register keeps its own rail row (nav.thresholds, K103).
        { id: "tools.monitor-thresholds", label: { en: "Monitor Thresholds…", fa: "پایش آستانه‌ها…" }, command: "dialog.monitor-thresholds" },
        // Help v26 calls this row Issue Navigation on the hot-key page (pages.txt:2186, Page 16 of 93,
        // Alt-T, I) and Issue Navigator in the task text (pages.txt:16700) and the dialog reference
        // (pages.txt:32776). It is one window over the issues of every project the session can reach,
        // whose buttons then navigate to the selected issue's details, and this row runs that window
        // (workspace-issue-navigator.ts over p6-issue-navigator.v1) instead of switching to the current
        // project's register, which covered only one project.
        { id: "tools.issue-navigation", label: { en: "Issue Navigation…", fa: "پیمایش مسائل…" }, command: "tools.issue-navigation" },
        // Help v26 Ch.11 opens all four of its approval procedures the same way — "Choose Tools,
        // Approvals, Status Updates." (pages.txt:23299, 23317, 23343, 23361) — and Ch.2's command
        // table prints Approvals as a fly-out of its own (pages.txt:3830, "Approvals > Timesheets"),
        // so the entrance is a submenu rather than a Tools row. Status Updates is the fly-out's only
        // live CUBI row: the Timesheets window needs the P6 EPPM timesheet store, which this preview
        // does not have, and a disabled row naming a window that does not exist would be a claim
        // rather than a menu.
        {
          id: "tools.approvals",
          label: { en: "Approvals", fa: "تأییدها" },
          submenu: [
            { id: "tools.approvals.status-updates", label: { en: "Status Updates…", fa: "بروزرسانی‌های وضعیت…" }, command: "tools.status-updates" },
          ],
        },
        // Help's dictionary rows follow the Tools commands it documents, so an administrator
        // adding an entry never renumbers a hot key that already works.
        ...(externalApplicationItems.length ? [separator("tools.sep-applications"), ...externalApplicationItems] : []),
        separator("tools.sep1"),
        { id: "tools.forms", label: { en: "Forms & Workflows…", fa: "فرم‌ها و گردش‌کار…" }, command: "forms.open" },
        // The Tools row runs the same command as Edit > Find, and Help's Find searches "a value you
        // specify in the active window" (pages.txt:3011-3015), so the row cannot promise a search of
        // activities only — it opens whatever window the user is standing in.
        { id: "tools.search", label: { en: "Find…", fa: "یافتن…" }, command: "edit.find", shortcut: "Ctrl+F" },
        { id: "tools.preferences", label: { en: "User Preferences…", fa: "ترجیحات کاربر…" }, command: "dialog.user-preferences" },
        // Help p.16 makes Tools > Reports a flyout with three real rows: Reports
        // (the stored-definition window), Report Groups and Batch Reports. All
        // three are live: the window row opens the register, and the two
        // organising rows open dialogs over the stored group/batch contracts
        // (report API routes under /reports/groups and /reports/batches).
        {
          id: "tools.reports",
          label: WINDOW_TITLES.reports,
          submenu: [
            { id: "tools.reports.window", label: WINDOW_TITLES.reports, window: "reports" },
            { id: "tools.reports.groups", label: { en: "Report Groups…", fa: "گروه‌های گزارش…" }, command: "dialog.report-groups" },
            { id: "tools.reports.batch", label: { en: "Batch Reports…", fa: "گزارش‌های دسته‌ای…" }, command: "dialog.report-batches" },
          ],
        },
        { id: "tools.import-export", label: { en: "Project CSV Import / Export…", fa: "ورود / خروجی CSV پروژه…" }, window: "exchange" },
        { id: "tools.backup", label: { en: "Project Backup / Recovery…", fa: "پشتیبان‌گیری / بازیابی پروژه…" }, window: "backup" },
        { id: "tools.generate-report", label: { en: "Report Wizard…", fa: "جادوگر گزارش…" }, command: "dialog.report-wizard" },
        // Help p.16 lists Tools > Publish with Project Web Site, Activity Layouts and
        // Tracking Layouts (pages.txt:2194-2195), whose own children are P, A and T; the row
        // letters below are the ones the shell can actually keep, and the parent letter is
        // explained at ITEM_ACCESS_KEYS. The two layout rows open the
        // Select-Layouts-to-Publish registers of pages.txt:35611-35618 and
        // 36279-36286, which read the stored layout registers and hand back a snapshot file;
        // Project Web Site opens the publisher window over p6-project-website.v1, which renders
        // the project's stored records into a static site kept by the workspace (PUB-001).
        {
          id: "tools.publish",
          label: { en: "Publish", fa: "انتشار" },
          submenu: [
            { id: "tools.publish.site", label: { en: "Project Web Site", fa: "وب‌سایت پروژه" }, command: "tools.publish.site" },
            { id: "tools.publish.activity-layouts", label: { en: "Activity Layouts", fa: "چیدمان فعالیت‌ها" }, command: "dialog.publish-activity-layouts" },
            { id: "tools.publish.tracking-layouts", label: { en: "Tracking Layouts", fa: "چیدمان رهگیری" }, command: "dialog.publish-tracking-layouts" },
          ],
        },
        { id: "tools.language", label: { en: "Switch language", fa: "تغییر زبان" }, command: "admin.language" },
        { id: "tools.help", label: { en: "Keyboard shortcuts", fa: "کلیدهای میانبر" }, command: "help.shortcuts" },
      ],
    },
  ];
  // Administration is a first-class, role-gated menu. Non-administrators keep
  // the same workspace; they simply do not see administration commands. The
  // flag comes from the session's server-issued roles, never from the client.
  if (caps.canAdminister === true) {
    menus.push({
      id: "administration",
      accessKey: "a",
      label: { en: "Admin", fa: "مدیریت" },
      items: [
        { id: "admin.window", label: WINDOW_TITLES.settings, window: "settings" },
        { id: "admin.preferences", label: { en: "Admin Preferences…", fa: "ترجیحات مدیریتی…" }, command: "admin.preferences" },
        { id: "admin.language", label: { en: "Language", fa: "زبان" }, command: "admin.language" },
        { id: "admin.calendar", label: { en: "Calendar display", fa: "نمایش تقویم" }, command: "admin.calendar" },
        separator("admin.sep1"),
        { id: "admin.users", label: { en: "Users…", fa: "کاربران…" }, command: "admin.users" },
        { id: "admin.security", label: { en: "Security profiles…", fa: "پروفایل‌های امنیتی…" }, command: "admin.security" },
        { id: "admin.permissions", label: { en: "Permission matrix…", fa: "ماتریس دسترسی…" }, command: "admin.permissions" },
        { id: "admin.categories", label: { en: "Categories…", fa: "دسته‌ها…" }, command: "admin.categories" },
        { id: "admin.udfs", label: { en: "User Defined Fields…", fa: "فیلدهای سفارشی…" }, command: "admin.udfs" },
        { id: "admin.currencies", label: { en: "Currencies…", fa: "ارزها…" }, command: "admin.currencies" },
        { id: "admin.periods", label: { en: "Financial period calendars…", fa: "تقویم دوره‌های مالی…" }, command: "admin.periods" },
        { id: "admin.audit", label: { en: "Audit history…", fa: "تاریخچهٔ ممیزی…" }, command: "admin.audit" },
        { id: "admin.recovery", label: { en: "Recovery…", fa: "بازیابی…" }, window: "backup" },
      ],
    });
  }
  menus.push({
    id: "help",
    accessKey: "h",
    label: { en: "Help", fa: "راهنما" },
    items: [
      { id: "help.shortcuts", label: { en: "Keyboard shortcuts", fa: "کلیدهای میانبر" }, command: "help.shortcuts" },
      // Help v26 documents Local Help (Alt+H, L, Ctrl+F1) and Online Help
      // (Alt+H, O, Ctrl+Alt+F1). CUBI ships one documentation surface, served by
      // this build for every interface language, so Alt+H, L opens it. Online Help
      // obeys the Admin Preferences pair ADM-004b wired (Help ch.12 printed p.8 of
      // 49, ch.14 printed p.108): the stored Online Help URL launches when it is
      // set, and a blank URL disables this row for all users with its stated reason.
      { id: "help.local", label: { en: "Local Help (documentation)", fa: "راهنمای محلی (مستندات)" }, command: "help.documentation", shortcut: "Ctrl+F1" },
      {
        id: "help.online",
        label: { en: "Online Help", fa: "راهنمای آنلاین" },
        command: "help.online",
        shortcut: "Ctrl+Alt+F1",
        disabledReason: onlineHelp.enabled ? undefined : unavailable(REASONS.onlineHelpDisabled, locale),
      },
      { id: "help.about", label: { en: "About CUBI Workspace", fa: "دربارهٔ محیط کار CUBI" }, command: "help.about" },
    ],
  });
  // Every popup gets its hot-key letters before it reaches the renderer, so the
  // menu model, the DOM and the keydown handler cannot drift apart.
  for (const menu of menus) assignItemAccessKeys(menu.items);
  return menus;
}

export function toolbarGroupLabel(group: WorkspaceToolbarGroup, locale: string): string {
  return workspaceToolbarGroupLabel(locale, group);
}

/**
 * The toolbar is organised into the same families the View menu lists. A family
 * only appears when the active window can use it, so every visible button runs
 * a command in the current context instead of showing unrelated chrome.
 */
export function getDesktopToolbar(state: DesktopShellState): DesktopToolbarItem[] {
  const { capabilities: caps, locale } = state;
  const presentation = state.presentation ?? DEFAULT_PRESENTATION;
  const why = (label: LocalizedLabel): LocalizedLabel => unavailable(label, locale);
  // The toolbar mirrors the Edit menu's preconditions exactly.
  const writeReason = caps.canWrite ? undefined : why(REASONS.noWrite);
  const editSelectionReason = writeReason
    ?? (caps.hasSelectedActivity ? undefined : why(REASONS.noSelection));
  const pasteReason = writeReason
    ?? (caps.hasClipboard ? undefined : why(REASONS.clipboard));
  // Dissolve is a delete, so the rail's icon takes the rail's write gate and then Help's row
  // rule (pages.txt:2920-2926, 11287-11288) - the same reason the Edit menu row states.
  const dissolveReason = writeReason ?? dissolveRuleReason(caps, why);
  // The Tools toolbar's auto-reorganization button mirrors the Tools menu row: pressed while the active
  // window is switched off, and absent from the rail in the windows CUBI does not reorganize.
  const autoReorgInScope = isAutoReorgWindow(state.activeWindow);
  const autoReorgOff = autoReorgInScope && (state.autoReorgDisabled ?? []).includes(state.activeWindow);
  const items: DesktopToolbarItem[] = [
    // Standard: file and session commands that apply to the whole workspace.
    { id: "toolbar.new", label: { en: "New", fa: "جدید" }, title: { en: "New project", fa: "پروژهٔ جدید" }, window: "project", shortcut: "Ctrl+N", icon: "plus", group: "workspace" },
    { id: "toolbar.open", label: { en: "Open", fa: "بازکردن" }, title: { en: "Open project", fa: "بازکردن پروژه" }, window: "project", shortcut: "Ctrl+O", icon: "open", group: "workspace" },
    // Help v26 prints Close All on the Standard toolbar with Ctrl+W; the
    // current-window close stays on the window tab strip and the View menu.
    { id: "toolbar.close-window", label: { en: "Close All", fa: "بستن همه" }, title: { en: "Close all open projects", fa: "بستن همهٔ پروژه‌های باز" }, command: "project.close-all", shortcut: "Ctrl+W", icon: "close", group: "workspace" },
    { id: "toolbar.refresh", label: { en: "Refresh", fa: "به‌روزرسانی" }, title: { en: "Refresh project data", fa: "به‌روزرسانی داده‌های پروژه" }, command: "workspace.refresh", shortcut: "F5", icon: "refresh", group: "workspace" },

    // Edit: direct manipulation of the selected activity rows.
    { id: "toolbar.undo", label: { en: "Undo", fa: "بازگردانی" }, title: { en: "Undo layout change", fa: "بازگردانی تغییر چیدمان" }, command: "edit.undo", shortcut: "Ctrl+Z", disabledReason: caps.canUndoLayout ? undefined : why(REASONS.undo), icon: "undo", group: "edit" },
    { id: "toolbar.redo", label: { en: "Redo", fa: "تکرار" }, title: { en: "Redo layout change", fa: "اعمال دوبارهٔ تغییر چیدمان" }, command: "edit.redo", shortcut: "Ctrl+Y", disabledReason: caps.canRedoLayout ? undefined : why(REASONS.redo), icon: "redo", group: "edit" },
    { id: "toolbar.cut", label: { en: "Cut", fa: "برش" }, title: { en: "Cut the selected activities", fa: "برش فعالیت‌های انتخاب‌شده" }, command: "edit.cut", shortcut: "Ctrl+X", disabledReason: editSelectionReason, icon: "cut", group: "edit", windows: ["schedule"] },
    { id: "toolbar.copy", label: { en: "Copy", fa: "کپی" }, title: { en: "Copy the selected activities", fa: "کپی فعالیت‌های انتخاب‌شده" }, command: "edit.copy", shortcut: "Ctrl+C", disabledReason: editSelectionReason, icon: "copy", group: "edit", windows: ["schedule"] },
    { id: "toolbar.paste", label: { en: "Paste", fa: "چسباندن" }, title: { en: "Paste the clipboard into the selected WBS", fa: "چسباندن کلیپ‌بورد در WBS انتخاب‌شده" }, command: "edit.paste", shortcut: "Ctrl+V", disabledReason: pasteReason, icon: "paste", group: "edit", windows: ["schedule"] },
    { id: "toolbar.delete", label: { en: "Delete", fa: "حذف" }, title: { en: "Delete the selected activities", fa: "حذف فعالیت‌های انتخاب‌شده" }, command: "edit.delete", shortcut: "Del", disabledReason: editSelectionReason, icon: "delete", group: "edit", windows: ["schedule"] },
    { id: "toolbar.find", label: { en: "Find", fa: "یافتن" }, title: { en: "Find in the active window", fa: "یافتن در پنجرهٔ فعال" }, command: "edit.find", shortcut: "Ctrl+F", icon: "find", group: "edit" },
    // Help v26 pages.txt:3030 puts Replace on the Find Toolbar, available in all windows, so it
    // follows Find here rather than the row-selection buttons that only make sense in a schedule.
    { id: "toolbar.replace", label: { en: "Replace", fa: "جایگزینی" }, title: { en: "Replace text found in the search results", fa: "جایگزینی متن یافت‌شده در نتایج جست‌وجو" }, command: "edit.replace", shortcut: "Ctrl+R", icon: "replace", group: "edit", disabledReason: caps.hasActivities ? undefined : why(REASONS.replace) },
    { id: "toolbar.select-all", label: { en: "Select All", fa: "انتخاب همه" }, title: { en: "Select every visible activity row", fa: "انتخاب همهٔ ردیف‌های نمایان فعالیت" }, command: "edit.select-all", shortcut: "Ctrl+A", disabledReason: caps.hasActivities ? undefined : why(REASONS.noActivities), icon: "check", group: "edit", windows: ["schedule"] },
    { id: "toolbar.link", label: { en: "Link", fa: "پیوند" }, title: { en: "Link the selected activities", fa: "پیوند فعالیت‌های انتخاب‌شده" }, command: "edit.link", disabledReason: caps.hasSelectedActivity ? undefined : why(REASONS.noSelection), icon: "link", group: "edit", windows: ["schedule"] },
    { id: "toolbar.unlink", label: { en: "Unlink", fa: "قطع پیوند" }, title: { en: "Remove relationships between the selected activities", fa: "حذف روابط میان فعالیت‌های انتخاب‌شده" }, command: "edit.unlink", disabledReason: !caps.hasMultiSelection ? why(REASONS.noMultiSelection) : caps.hasRelationships ? undefined : why(REASONS.noRelationships), icon: "unlink", group: "edit", windows: ["schedule"] },
    { id: "toolbar.fill-down", label: { en: "Fill Down", fa: "پرکردن به پایین" }, title: { en: "Copy the first selected value down the column", fa: "کپی مقدار ردیف اول در ستون" }, shortcut: "Ctrl+E", disabledReason: why(REASONS.fillDown), icon: "fill", group: "edit", windows: ["schedule"] },
    { id: "toolbar.dissolve", label: { en: "Dissolve", fa: "انحلال" }, title: { en: "Dissolve the selected activity and rejoin its predecessor to its successors", fa: "انحلال فعالیت انتخاب‌شده و وصل دوبارهٔ پیشین آن به پسین‌هایش" }, command: "edit.dissolve", disabledReason: dissolveReason, icon: "dissolve", group: "edit", windows: ["schedule"] },

    // Layout: the Version 26 Layout toolbar owns every presentation command.
    { id: "toolbar.open-layout", label: { en: "Open Layout", fa: "بازکردن چیدمان" }, title: { en: "Open a saved activity layout", fa: "بازکردن چیدمان ذخیره‌شدهٔ فعالیت‌ها" }, command: "layout.open", disabledReason: caps.canOpenFieldChooser ? undefined : why(REASONS.noFields), icon: "folder", group: "layout", windows: ["schedule"] },
    { id: "toolbar.save-layout", label: { en: "Save", fa: "ذخیره" }, title: { en: "Save layout", fa: "ذخیرهٔ چیدمان" }, command: "layout.save", shortcut: "Ctrl+S", disabledReason: caps.hasLayout ? undefined : why(REASONS.noLayout), icon: "save", group: "layout", windows: ["schedule"] },
    { id: "toolbar.save-as", label: { en: "Save As", fa: "ذخیره با نام" }, title: { en: "Save the layout under a new name", fa: "ذخیرهٔ چیدمان با نام جدید" }, command: "layout.save-as", disabledReason: caps.hasLayout ? undefined : why(REASONS.noLayout), icon: "saveAs", group: "layout", windows: ["schedule"] },
    { id: "toolbar.bars", label: { en: "Bars", fa: "میله‌ها" }, title: { en: "Bar styles", fa: "سبک میله‌ها" }, command: "dialog.bars", icon: "bars", group: "layout", windows: ["schedule", "wbs"] },
    { id: "toolbar.columns", label: { en: "Columns", fa: "ستون‌ها" }, title: { en: "Activity field layout", fa: "چیدمان فیلدهای فعالیت" }, command: "view.fields", disabledReason: caps.canOpenFieldChooser ? undefined : why(REASONS.noFields), icon: "columns", group: "layout", windows: ["schedule"] },
    { id: "toolbar.timescale", label: { en: "Timescale", fa: "مقیاس زمانی" }, title: { en: "Timescale dialog", fa: "دیالوگ مقیاس زمانی" }, command: "dialog.timescale", icon: "clock", group: "layout", windows: ["schedule", "wbs"] },
    { id: "toolbar.filters", label: { en: "Filters", fa: "فیلترها" }, title: { en: "Filter activities", fa: "پالایش فعالیت‌ها" }, command: "dialog.filters", icon: "filter", group: "layout", windows: ["schedule"] },
    { id: "toolbar.group-sort", label: { en: "Group & Sort", fa: "گروه و ترتیب" }, title: { en: "Group and sort dialog", fa: "دیالوگ گروه‌بندی و ترتیب" }, command: "dialog.group-sort", icon: "sort", group: "layout", windows: ["schedule"] },
    { id: "toolbar.group-wbs", label: { en: "Group WBS", fa: "گروه WBS" }, title: { en: "Group activities by WBS", fa: "گروه‌بندی فعالیت‌ها بر اساس WBS" }, command: "edit.group-wbs", active: caps.groupByWbs, icon: "group", group: "layout", windows: ["schedule"] },
    { id: "toolbar.line-numbers", label: { en: "Line Numbers", fa: "شمارهٔ ردیف" }, title: { en: "Show or hide row numbers in the activity table", fa: "نمایش یا پنهان‌کردن شمارهٔ ردیف در جدول فعالیت‌ها" }, command: "view.line-numbers", active: presentation.table.lineNumbers, icon: "lineNumbers", group: "layout", windows: ["schedule"] },
    { id: "toolbar.font-row", label: { en: "Table Font", fa: "قلم جدول" }, title: { en: "Table font, colours and row height", fa: "قلم، رنگ و ارتفاع ردیف جدول" }, command: "dialog.font-row", icon: "rowHeight", group: "layout", windows: ["schedule"] },
    // Help v26's Top Layout Toolbar row "Chart Box Template" (extract-help-toolbars scan,
    // help-toolbar-register.tsv line 139; the same command View > Chart Box Template reaches).
    { id: "toolbar.chart-box", label: { en: "Chart Box", fa: "کادر نمودار" }, title: { en: "Chart box elements, widths and order", fa: "عناصر، عرض و ترتیب کادر نمودار" }, command: "dialog.chart-box-template", icon: "chartBox", group: "layout", windows: ["wbs"] },
    { id: "toolbar.preferences", label: { en: "User Preferences", fa: "ترجیحات کاربر" }, title: { en: "User preferences for the table and bars", fa: "ترجیحات کاربر برای جدول و میله‌ها" }, command: "dialog.user-preferences", icon: "settings", group: "layout" },

    // Display: view-only adjustments that never change stored data.
    { id: "toolbar.zoom-in", label: { en: "Zoom In", fa: "بزرگ‌نمایی" }, title: { en: "Zoom in on the timescale", fa: "بزرگ‌نمایی مقیاس زمانی" }, command: "view.zoom-in", icon: "zoomIn", group: "view" },
    { id: "toolbar.zoom-out", label: { en: "Zoom Out", fa: "کوچک‌نمایی" }, title: { en: "Zoom out of the timescale", fa: "کوچک‌نمایی مقیاس زمانی" }, command: "view.zoom-out", icon: "zoomOut", group: "view" },
    { id: "toolbar.fit", label: { en: "Fit", fa: "تناسب" }, title: { en: "Fit the Gantt to the window", fa: "تناسب گانت با پنجره" }, command: "view.fit", icon: "fit", group: "view" },
    { id: "toolbar.expand-all", label: { en: "Expand All", fa: "بازکردن همه" }, title: { en: "Expand every WBS band", fa: "بازکردن همهٔ باندهای WBS" }, command: "view.expand-all", shortcut: "Ctrl+Num +", disabledReason: caps.hasWbs && caps.groupByWbs ? undefined : why(REASONS.noWbsGroup), icon: "expand", group: "view", windows: ["schedule", "wbs"] },
    { id: "toolbar.collapse-all", label: { en: "Collapse All", fa: "بستن همه" }, title: { en: "Collapse every WBS band", fa: "بستن همهٔ باندهای WBS" }, command: "view.collapse-all", shortcut: "Ctrl+Num -", disabledReason: caps.hasWbs && caps.groupByWbs ? undefined : why(REASONS.noWbsGroup), icon: "collapse", group: "view", windows: ["schedule", "wbs"] },
    { id: "toolbar.collapse-to", label: { en: "Collapse To", fa: "بستن تا" }, title: { en: "Pick the WBS branch that stays open", fa: "انتخاب شاخهٔ WBS که باز می‌ماند" }, command: "view.collapse-to", disabledReason: caps.hasWbs && caps.groupByWbs ? undefined : why(REASONS.noWbsGroup), icon: "collapseTo", group: "view", windows: ["schedule", "wbs"] },
    { id: "toolbar.panels", label: { en: "Panels", fa: "پنل‌ها" }, title: { en: "Show or hide the details panel", fa: "نمایش یا پنهان‌کردن پنل جزئیات" }, command: "view.toggle-details", active: state.detailsVisible !== false, icon: "panels", group: "view" },
    { id: "toolbar.fullscreen", label: { en: "Full Screen", fa: "تمام‌صفحه" }, title: { en: "Enter full screen", fa: "ورود به تمام‌صفحه" }, fullscreen: true, icon: "fullscreen", group: "view" },
    { id: "toolbar.help", label: { en: "Help", fa: "راهنما" }, title: { en: "Keyboard shortcuts", fa: "کلیدهای میانبر" }, command: "help.shortcuts", icon: "help", group: "view" },

    // Project: the Version 26 project toolbar opens the project windows.
    { id: "toolbar.properties", label: { en: "Properties", fa: "مشخصات" }, title: { en: "Project properties", fa: "مشخصات پروژه" }, command: "project.settings", icon: "project", group: "project" },
    { id: "toolbar.activities-window", label: { en: "Activities", fa: "فعالیت‌ها" }, title: { en: "Open the Activities window", fa: "بازکردن پنجرهٔ فعالیت‌ها" }, window: "schedule", icon: "activity", group: "project" },
    { id: "toolbar.wbs-window", label: { en: "WBS", fa: "ساختار شکست" }, title: { en: "Open the WBS window", fa: "بازکردن پنجرهٔ WBS" }, window: "wbs", icon: "wbs", group: "project" },
    { id: "toolbar.assignments-window", label: { en: "Resource Assignments", fa: "تخصیص منابع" }, title: { en: "Open Resource Assignments", fa: "بازکردن تخصیص منابع" }, window: "assignments", icon: "assignment", group: "project" },
    { id: "toolbar.documents-window", label: { en: "Work Products & Docs", fa: "محصولات کار و اسناد" }, title: { en: "Open the Documents window", fa: "بازکردن پنجرهٔ اسناد" }, window: "documents", icon: "documents", group: "project" },
    { id: "toolbar.expenses-window", label: { en: "Expenses", fa: "هزینه‌ها" }, title: { en: "Open the Expenses window", fa: "بازکردن پنجرهٔ هزینه‌ها" }, window: "expenses", icon: "money", group: "project" },
    { id: "toolbar.thresholds-window", label: { en: "Thresholds", fa: "آستانه‌ها" }, title: { en: "Open the Thresholds window", fa: "بازکردن پنجرهٔ آستانه‌ها" }, window: "thresholds", icon: "thresholds", group: "project" },
    { id: "toolbar.issues-window", label: { en: "Issues", fa: "مسائل" }, title: { en: "Open the Issues window", fa: "بازکردن پنجرهٔ مسائل" }, window: "issues", icon: "issues", group: "project" },
    { id: "toolbar.risks-window", label: { en: "Risks", fa: "ریسک‌ها" }, title: { en: "Open the Risks window", fa: "بازکردن پنجرهٔ ریسک‌ها" }, window: "risks", icon: "risks", group: "project" },
    { id: "toolbar.baseline", label: { en: "Baselines", fa: "خطوط مبنا" }, title: { en: "Stored baselines and schedule capture on the Cost page", fa: "مبنای ذخیره‌شده و ثبت زمان‌بندی در صفحهٔ هزینه" }, window: "cost", icon: "baseline", group: "project" },

    // Activities: the row-level commands for the selected activity.
    { id: "toolbar.add-activity", label: { en: "Add Activity", fa: "افزودن فعالیت" }, title: { en: "Add activity", fa: "افزودن فعالیت" }, command: "project.add-activity", disabledReason: caps.hasWbs ? undefined : why(REASONS.noWbs), icon: "activity", group: "activities", windows: ["schedule"] },
    { id: "toolbar.edit-activity", label: { en: "Edit", fa: "ویرایش" }, title: { en: "Edit selected activity", fa: "ویرایش فعالیت انتخاب‌شده" }, command: "project.edit-activity", disabledReason: caps.hasSelectedActivity ? undefined : why(REASONS.noSelection), icon: "edit", group: "activities", windows: ["schedule"] },
    { id: "toolbar.schedule", label: { en: "Schedule", fa: "زمان‌بندی" }, title: { en: "Schedule activities", fa: "زمان‌بندی فعالیت‌ها" }, command: "tools.run-schedule", shortcut: "F9", icon: "calendar", group: "activities", windows: ["schedule"] },
    { id: "toolbar.schedule-options", label: { en: "Options", fa: "تنظیمات" }, title: { en: "Schedule options", fa: "تنظیمات زمان‌بندی" }, command: "project.schedule-options", icon: "settings", group: "activities", windows: ["schedule"] },
    { id: "toolbar.predecessors", label: { en: "Predecessors", fa: "پیش‌نیازها" }, title: { en: "Assign predecessors", fa: "تخصیص پیش‌نیاز" }, command: "activity.predecessors", icon: "link", group: "activities", windows: ["schedule"] },
    { id: "toolbar.successors", label: { en: "Successors", fa: "پس‌نیازها" }, title: { en: "Assign successors", fa: "تخصیص پس‌نیاز" }, command: "activity.successors", icon: "network", group: "activities", windows: ["schedule"] },

    { id: "toolbar.add-wbs", label: { en: "Add WBS", fa: "افزودن WBS" }, title: { en: "Add WBS element", fa: "افزودن عنصر WBS" }, command: "project.add-wbs", icon: "tree", group: "wbs", windows: ["schedule", "wbs", "project"] },
    // Chart: chart-local presentation that is not stored in the layout.
    { id: "toolbar.gantt", label: { en: "Gantt", fa: "گانت" }, title: { en: "Show or hide the Gantt chart", fa: "نمایش یا پنهان‌کردن نمودار گانت" }, command: "view.toggle-gantt", active: state.ganttVisible !== false, icon: "gantt", group: "gantt", windows: ["schedule", "wbs"] },

    { id: "toolbar.resources", label: { en: "Resources", fa: "منابع" }, title: { en: "Open the Resources window", fa: "بازکردن پنجرهٔ منابع" }, window: "resources", icon: "resource", group: "resources", windows: ["resources", "assignments", "roles"] },
    { id: "toolbar.assign", label: { en: "Assign", fa: "تخصیص" }, title: { en: "Assign resources to the selected activity", fa: "تخصیص منابع به فعالیت انتخاب‌شده" }, command: "activity.assign-resources", icon: "link", group: "resources", windows: ["resources", "assignments", "schedule"] },

    { id: "toolbar.reports", label: { en: "Reports", fa: "گزارش‌ها" }, title: { en: "Open the Reports window", fa: "بازکردن پنجرهٔ گزارش‌ها" }, window: "reports", icon: "reports", group: "reports", windows: ["reports", "documents", "tracking"] },
    { id: "toolbar.tracking", label: { en: "Tracking", fa: "رهگیری" }, title: { en: "Open the Tracking window", fa: "بازکردن پنجرهٔ رهگیری" }, window: "tracking", icon: "tracking", group: "reports", windows: ["reports", "documents", "tracking"] },
    { id: "toolbar.print-preview", label: { en: "Print Preview", fa: "پیش‌نمایش چاپ" }, title: { en: "Print the current view", fa: "چاپ نمای جاری" }, command: "file.print", icon: "print", group: "reports", windows: ["reports", "documents", "tracking"] },

    { id: "toolbar.language", label: { en: "Language", fa: "زبان" }, title: { en: "Switch language", fa: "تغییر زبان" }, command: "admin.language", icon: "language", group: "tools" },
    // Help v26 Ch.11 gives the same switch as a Tools toolbar button ("Click [icon] on the Tools
    // toolbar", engineering pages.txt:24323, and the button row in the Tools toolbar table at :5817-5830).
    // The pressed state is Help's square outline: "A square outline surrounding the icon on the menu or in
    // the toolbar indicates that Auto-Reorganization is currently disabled" (:24329-24330).
    {
      id: "toolbar.auto-reorg",
      label: { en: "Auto-Reorganization", fa: "بازآرایی خودکار" },
      title: autoReorgOff
        ? { en: "Auto-Reorganization is currently disabled; click to reorganize this window again", fa: "بازآرایی خودکار اکنون غیرفعال است؛ برای بازآرایی دوبارهٔ این پنجره کلیک کنید" }
        : { en: "Disable automatic reorganization of rows in this window", fa: "غیرفعال‌کردن بازآرایی خودکار ردیف‌ها در این پنجره" },
      command: "tools.auto-reorg",
      shortcut: "Shift+F12",
      active: autoReorgOff,
      icon: "holdOrder",
      group: "tools",
      windows: ["schedule", "project"],
    },
  ];
  return items.filter((item) => !item.windows || item.windows.includes(state.activeWindow));
}

export function getDesktopToolbarGroups(state: DesktopShellState): Array<{
  id: WorkspaceToolbarGroup;
  label: LocalizedLabel;
  items: DesktopToolbarItem[];
}> {
  const hidden = new Set(state.hiddenToolbarGroups ?? []);
  const groups = WORKSPACE_TOOLBAR_GROUPS
    .filter((group) => !hidden.has(group))
    .map((group) => ({
      id: group,
      label: { en: toolbarGroupLabel(group, state.locale), fa: toolbarGroupLabel(group, state.locale) },
      items: [] as DesktopToolbarItem[],
    }));
  for (const item of getDesktopToolbar(state)) {
    const group = groups.find((candidate) => candidate.id === item.group);
    group?.items.push(item);
  }
  return groups.filter((group) => group.items.length > 0);
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderMenuItem(item: DesktopMenuItem, locale: string): string {
  if (item.separator) return `<div class="cp-menubar-separator" role="separator"></div>`;
  if (item.submenu?.length) return renderSubmenuItem(item, locale);
  const disabled = Boolean(item.disabledReason);
  const reason = item.disabledReason ? pick(item.disabledReason, locale) : "";
  const target = item.window
    ? ` data-desktop-window="${escapeHtml(item.window)}"`
    : item.projectId
      ? ` data-desktop-project="${escapeHtml(item.projectId)}"`
      : item.externalApplication
        ? ` data-desktop-application="${escapeHtml(item.externalApplication.entryName)}" data-desktop-application-scope="${escapeHtml(item.externalApplication.scope)}"`
        : item.command
          ? ` data-desktop-command="${escapeHtml(item.command)}"`
          : "";
  const icon = desktopMenuIcon(item.id);
  const access = item.accessKey ? ` data-desktop-item-access="${escapeHtml(item.accessKey)}"` : "";
  return `<button type="button" role="menuitem" class="cp-menubar-item${disabled ? " is-disabled" : ""}${item.checked ? " is-checked" : ""}" data-desktop-item="${escapeHtml(item.id)}"${target}${access}${disabled ? ' disabled aria-disabled="true"' : ""}${item.checked ? ' aria-checked="true"' : ""}${reason ? ` title="${escapeHtml(reason)}"` : ""}>
    <span class="cp-menubar-item-check" aria-hidden="true">${item.checked ? "✓" : ""}</span>
    <span class="cp-menubar-item-icon" aria-hidden="true">${icon ? workspaceIcon(icon) : ""}</span>
    <span class="cp-menubar-item-label">${escapeHtml(pick(item.label, locale))}</span>
    ${reason ? `<span class="cp-menubar-item-reason">${escapeHtml(reason)}</span>` : item.shortcut ? `<span class="cp-menubar-item-shortcut">${escapeHtml(item.shortcut)}</span>` : ""}
  </button>`;
}

function renderSubmenuItem(item: DesktopMenuItem, locale: string): string {
  const icon = desktopMenuIcon(item.id);
  const label = pick(item.label, locale);
  const access = item.accessKey ? ` data-desktop-item-access="${escapeHtml(item.accessKey)}"` : "";
  // A fly-out is normally just a folder of rows, but Help has one row that is
  // both: Tools > Summarize answers Alt-T, Z with its own dialog and its
  // children answer Alt-T, Z, O / Alt-T, Z, A. Declaring the row's command in
  // the markup is what lets the chord path run it (see runDesktopCommand); the
  // pointer keeps expanding the fly-out, so nothing about the other menus moves.
  const command = item.command ? ` data-desktop-command="${escapeHtml(item.command)}"` : "";
  return `<div class="cp-menubar-submenu" data-desktop-submenu="${escapeHtml(item.id)}">
    <button type="button" role="menuitem" aria-haspopup="true" aria-expanded="false" class="cp-menubar-item cp-menubar-submenu-trigger" data-desktop-submenu-trigger="${escapeHtml(item.id)}"${command}${access}>
      <span class="cp-menubar-item-check" aria-hidden="true"></span>
      <span class="cp-menubar-item-icon" aria-hidden="true">${icon ? workspaceIcon(icon) : ""}</span>
      <span class="cp-menubar-item-label">${escapeHtml(label)}</span>
      <span class="cp-menubar-submenu-arrow" aria-hidden="true">›</span>
    </button>
    <div class="cp-menubar-submenu-popup" role="menu" data-desktop-submenu-popup="${escapeHtml(item.id)}" aria-label="${escapeHtml(label)}" hidden>
      ${item.submenu!.map((child) => renderMenuItem(child, locale)).join("")}
    </div>
  </div>`;
}

function renderMenus(state: DesktopShellState): string {
  const locale = state.locale;
  const menus = getDesktopMenus(state);
  const menuAria = translateWorkspaceUiText(locale, "Application menu", "منوی برنامه");
  return `<div class="cp-menubar" role="menubar" aria-label="${escapeHtml(menuAria)}">
    ${menus.map((menu) => `<div class="cp-menubar-group">
      <button type="button" class="cp-menubar-trigger" role="menuitem" aria-haspopup="true" aria-expanded="false" aria-keyshortcuts="Alt+${escapeHtml(menu.accessKey.toUpperCase())}" title="${escapeHtml(`Alt+${menu.accessKey.toUpperCase()}`)}" data-desktop-menu="${escapeHtml(menu.id)}" data-desktop-access="${escapeHtml(menu.accessKey)}">${escapeHtml(pick(menu.label, locale))}</button>
      <div class="cp-menubar-popup" role="menu" data-desktop-popup="${escapeHtml(menu.id)}" aria-label="${escapeHtml(pick(menu.label, locale))}" hidden>
        ${menu.items.map((item) => renderMenuItem(item, locale)).join("")}
      </div>
    </div>`).join("")}
  </div>`;
}

function renderToolbarButton(item: DesktopToolbarItem, locale: string, compact: boolean): string {
  const disabled = Boolean(item.disabledReason);
  const title = item.disabledReason ? pick(item.disabledReason, locale) : pick(item.title, locale);
  const target = item.fullscreen
    ? ' data-fullscreen-toggle="true"'
    : item.window
      ? ` data-desktop-window="${escapeHtml(item.window)}"`
      : item.command
        ? ` data-desktop-command="${escapeHtml(item.command)}"`
        : "";
  return `<button type="button" class="cp-toolbar-button${compact ? " is-compact" : ""}${item.fullscreen ? " is-fullscreen" : ""}" data-toolbar-command="${escapeHtml(item.id)}"${target} title="${escapeHtml(title)}" aria-label="${escapeHtml(title)}"${item.active ? ' aria-pressed="true"' : ""}${disabled ? ' disabled aria-disabled="true"' : ""}>${workspaceIcon(item.icon ?? "activity")}<span class="cp-toolbar-label">${escapeHtml(pick(item.label, locale))}</span></button>`;
}

function renderToolbar(state: DesktopShellState): string {
  const locale = state.locale;
  const groups = getDesktopToolbarGroups(state);
  const all = groups.flatMap((group) => group.items);
  const toolbarAria = translateWorkspaceUiText(locale, "Main toolbar", "نوار ابزار اصلی");
  const moreTools = translateWorkspaceUiText(locale, "More tools", "ابزارهای بیشتر");
  const more = translateWorkspaceUiText(locale, "More", "بیشتر");
  return `<div class="cp-toolbar" role="toolbar" aria-label="${escapeHtml(toolbarAria)}">
    <div class="cp-toolbar-scroll">
      ${groups.map((group) => `<div class="cp-toolbar-group" data-toolbar-group="${escapeHtml(group.id)}" role="group" aria-label="${escapeHtml(pick(group.label, locale))}" title="${escapeHtml(pick(group.label, locale))}">
        ${group.items.map((item) => renderToolbarButton(item, locale, false)).join("")}
      </div>`).join("")}
    </div>
    <button type="button" class="cp-toolbar-more" data-toolbar-overflow aria-haspopup="true" aria-expanded="false" title="${escapeHtml(moreTools)}">${workspaceIcon("right")}<span>${escapeHtml(more)}</span></button>
    <div class="cp-toolbar-overflow-popup" data-toolbar-overflow-popup hidden role="menu" aria-label="${escapeHtml(moreTools)}">
      ${all.map((item) => renderToolbarButton(item, locale, true)).join("")}
    </div>
  </div>`;
}

function renderProjectTabs(state: DesktopShellState): string {
  const tabs = state.projectTabs ?? [];
  if (!tabs.length) return "";
  const locale = state.locale;
  const closable = tabs.length > 1;
  const aria = translateWorkspaceUiText(locale, "Open projects", "پروژه‌های باز");
  const closeWord = translateWorkspaceUiText(locale, "Close project", "بستن پروژه");
  return `<div class="cp-project-tabs" role="tablist" aria-label="${escapeHtml(aria)}">
    ${tabs.map((tab) => `<span class="cp-project-tab${tab.active ? " is-active" : ""}" role="tab" aria-selected="${tab.active ? "true" : "false"}" data-project-tab="${escapeHtml(tab.id)}" tabindex="${tab.active ? "0" : "-1"}">
      <button type="button" class="cp-project-tab-label" data-project-tab-open="${escapeHtml(tab.id)}" title="${escapeHtml(tab.name)}">${escapeHtml(tab.name)}</button>
      ${closable ? `<button type="button" class="cp-project-tab-close" data-project-tab-close="${escapeHtml(tab.id)}" aria-label="${escapeHtml(closeWord + " " + tab.name)}" title="${escapeHtml(closeWord + " " + tab.name)}">×</button>` : ""}
    </span>`).join("")}
  </div>`;
}

function renderTabs(state: DesktopShellState): string {
  const locale = state.locale;
  const closable = state.openWindows.length > 1;
  const reorderable = state.openWindows.length > 1;
  const dirty = new Set(state.dirtyWindows ?? []);
  // A tiled workspace has no single strip: Help splits the area into tab groups (:1723-1724) and each group
  // paints its own tabs (or its active-tab title bar, :1730-1732), which is what `renderTabGroupHost`
  // in workspace-view.ts emits inside the window area. Untiled output stays exactly the strip it was.
  if (state.tabGroups && isTabGroupTiled(state.tabGroups)) return "";
  const openWindowsAria = translateWorkspaceUiText(locale, "Open windows", "پنجره‌های باز");
  const closeWord = translateWorkspaceUiText(locale, "Close", "بستن");
  const unsaved = translateWorkspaceUiText(locale, "Unsaved changes", "تغییرات ذخیره‌نشده");
  return `<div class="cp-window-tabs" role="tablist" aria-label="${escapeHtml(openWindowsAria)}">
    ${state.openWindows.map((key) => {
      const selected = key === state.activeWindow;
      const title = pick(WINDOW_TITLES[key], locale);
      const isDirty = dirty.has(key);
      return `<span class="cp-window-tab${selected ? " is-active" : ""}${isDirty ? " is-dirty" : ""}" role="tab" aria-selected="${selected ? "true" : "false"}"${isDirty ? ' data-window-dirty="true"' : ""} data-window-tab="${escapeHtml(key)}" tabindex="${selected ? "0" : "-1"}"${reorderable ? ' draggable="true"' : ""}>
        <button type="button" class="cp-window-tab-label" data-window-open="${escapeHtml(key)}"${isDirty ? ` title="${escapeHtml(unsaved)}"` : ""}>${escapeHtml(title)}${isDirty ? `<span class="cp-window-tab-dirty" aria-label="${escapeHtml(unsaved)}"></span>` : ""}</button>
        ${closable ? `<button type="button" class="cp-window-tab-close" data-window-close="${escapeHtml(key)}" aria-label="${escapeHtml(closeWord + " " + title)}" title="${escapeHtml(closeWord + " " + title)}">×</button>` : ""}
      </span>`;
    }).join("")}
  </div>`;
}

/**
 * Shortcuts are a closed catalog independent of the menus: a key is either
 * executed here or listed as unavailable with the reason its service is
 * missing. Menus can therefore be reorganised without changing any binding.
 */
export type DesktopShortcutChord = {
  key?: string;
  code?: string;
  ctrlOrMeta?: boolean;
  alt?: boolean;
  shift?: boolean;
};

export type DesktopShortcut = {
  id: string;
  label: LocalizedLabel;
  keys: string;
  chord: DesktopShortcutChord;
  command?: DesktopCommand;
  window?: WorkspaceMenuKey;
  requires?: { test: (caps: DesktopShellCapabilities) => boolean; reason: LocalizedLabel };
  unavailable?: LocalizedLabel;
};

const DESKTOP_SHORTCUTS: readonly DesktopShortcut[] = [
  { id: "shortcut.new", label: { en: "New project", fa: "پروژهٔ جدید" }, keys: "Ctrl+N", chord: { key: "n", ctrlOrMeta: true }, window: "project" },
  { id: "shortcut.open", label: { en: "Open project", fa: "بازکردن پروژه" }, keys: "Ctrl+O", chord: { key: "o", ctrlOrMeta: true }, window: "project" },
  // Help v26 binds Ctrl+W to File > Close All, not to closing one window. The
  // single-window close keeps its tab-strip button and View menu row.
  { id: "shortcut.close-window", label: { en: "Close All", fa: "بستن همه" }, keys: "Ctrl+W", chord: { key: "w", ctrlOrMeta: true }, command: "project.close-all" },
  { id: "shortcut.print", label: { en: "Print", fa: "چاپ" }, keys: "Ctrl+P", chord: { key: "p", ctrlOrMeta: true }, command: "file.print" },
  { id: "shortcut.save-layout", label: { en: "Save layout", fa: "ذخیرهٔ چیدمان" }, keys: "Ctrl+S", chord: { key: "s", ctrlOrMeta: true }, command: "layout.save", requires: { test: (caps) => caps.hasLayout, reason: REASONS.noLayout } },
  { id: "shortcut.undo", label: { en: "Undo layout change", fa: "بازگردانی تغییر چیدمان" }, keys: "Ctrl+Z", chord: { key: "z", ctrlOrMeta: true }, command: "edit.undo", requires: { test: (caps) => caps.canUndoLayout, reason: REASONS.undo } },
  { id: "shortcut.redo", label: { en: "Redo layout change", fa: "اعمال دوبارهٔ تغییر چیدمان" }, keys: "Ctrl+Y", chord: { key: "y", ctrlOrMeta: true }, command: "edit.redo", requires: { test: (caps) => caps.canRedoLayout, reason: REASONS.redo } },
  { id: "shortcut.cut", label: { en: "Cut", fa: "برش" }, keys: "Ctrl+X", chord: { key: "x", ctrlOrMeta: true }, command: "edit.cut", requires: { test: (caps) => caps.canWrite && caps.hasSelectedActivity, reason: REASONS.noSelection } },
  { id: "shortcut.copy", label: { en: "Copy", fa: "کپی" }, keys: "Ctrl+C", chord: { key: "c", ctrlOrMeta: true }, command: "edit.copy", requires: { test: (caps) => caps.canWrite && caps.hasSelectedActivity, reason: REASONS.noSelection } },
  { id: "shortcut.paste", label: { en: "Paste", fa: "چسباندن" }, keys: "Ctrl+V", chord: { key: "v", ctrlOrMeta: true }, command: "edit.paste", requires: { test: (caps) => caps.canWrite && caps.hasClipboard, reason: REASONS.clipboard } },
  { id: "shortcut.delete", label: { en: "Delete activity", fa: "حذف فعالیت" }, keys: "Del", chord: { key: "Delete" }, command: "edit.delete", requires: { test: (caps) => caps.canWrite && caps.hasSelectedActivity, reason: REASONS.noSelection } },
  { id: "shortcut.insert", label: { en: "Insert activity", fa: "درج فعالیت" }, keys: "Ins", chord: { key: "Insert" }, command: "project.add-activity", requires: { test: (caps) => caps.hasWbs, reason: REASONS.noWbs } },
  { id: "shortcut.find", label: { en: "Find in the active window", fa: "یافتن در پنجرهٔ فعال" }, keys: "Ctrl+F", chord: { key: "f", ctrlOrMeta: true }, command: "edit.find" },
  { id: "shortcut.select-all", label: { en: "Select all visible activities", fa: "انتخاب همهٔ فعالیت‌های نمایان" }, keys: "Ctrl+A", chord: { key: "a", ctrlOrMeta: true }, command: "edit.select-all", requires: { test: (caps) => caps.hasActivities, reason: REASONS.noActivities } },
  { id: "shortcut.find-next", label: { en: "Find next", fa: "یافتن مورد بعدی" }, keys: "F3", chord: { key: "F3" }, command: "edit.find-next" },
  { id: "shortcut.refresh", label: { en: "Refresh project data", fa: "به‌روزرسانی داده‌های پروژه" }, keys: "F5", chord: { key: "F5" }, command: "workspace.refresh" },
  // Version 26 Help lists Ctrl+R alongside F5. The browser owns Ctrl+R for
  // reload, so the catalog records the mapping and states the CUBI substitute
  // instead of silently hijacking the user's reload.
  { id: "shortcut.refresh-ctrl-r", label: { en: "Refresh project data (Ctrl+R)", fa: "به‌روزرسانی داده‌های پروژه (Ctrl+R)" }, keys: "Ctrl+R", chord: { key: "r", ctrlOrMeta: true }, unavailable: REASONS.browserReload },
  { id: "shortcut.schedule", label: { en: "Schedule activities", fa: "زمان‌بندی فعالیت‌ها" }, keys: "F9", chord: { key: "F9" }, command: "tools.run-schedule" },
  // Help v26 (Using Shortcut Keys, PDF p.46 / printed p.17) lists exactly three Tools
  // chords - <F9> Schedule, <Shift>+<F9> Level Resources, <Shift>+<F12> Disable
  // Auto-Reorganization - and gives Schedule options no key at all (no register row in
  // help-key-register.tsv and no line in the corpus pairs "Options" with a chord). The
  // Shift+F9 row below was CUBI's own invention and shadowed Help's documented chord
  // (ENG-KEY-K133 reported it as KEY_REASSIGNED). Schedule options keeps its Project menu
  // row and the schedule window's Options toolbar button, so dropping the invented key
  // strands no command.
  //
  // F7 went the same way: Help binds <F7> to Spell Check, so CUBI must not answer it with
  // a different window. The catalog keeps no F7 row; the leveling command lives on the
  // chord Help documents, and since CB-16 shipped the dialog that chord has a real target
  // (the earlier "leveling is not available yet" reason is gone with the row).
  { id: "shortcut.leveling", label: { en: "Level Resources", fa: "ترازبندی منابع" }, keys: "Shift+F9", chord: { key: "F9", shift: true }, command: "dialog.level-resources", requires: { test: (caps) => caps.hasActivities, reason: REASONS.noActivities } },
  // Help's Tools menu key table binds <Shift>+<F12> to Disable Auto-Reorganization (engineering
  // pages.txt:2263), which is the chord ENG-KEY-K134 measures. The Tools toolbar table names Shift+F2 for
  // the same command at :5826, and Shift+F2 appears nowhere else in the corpus; the keyboard table is the
  // shortcut register CUBI audits, so F12 carries the chord and the toolbar table's F2 stays unbound as a
  // documented divergence in help-toolbar-parity.tsv rather than binding one command to two keys.
  { id: "shortcut.auto-reorg", label: { en: "Disable Auto-Reorganization", fa: "غیرفعال‌کردن بازآرایی خودکار" }, keys: "Shift+F12", chord: { key: "F12", shift: true }, command: "tools.auto-reorg" },
  { id: "shortcut.commit", label: { en: "Commit changes", fa: "ثبت تغییرات" }, keys: "F10", chord: { key: "F10" }, unavailable: REASONS.commit },
  { id: "shortcut.expand-all", label: { en: "Expand all WBS bands", fa: "بازکردن همهٔ باندهای WBS" }, keys: "Ctrl+Num +", chord: { code: "NumpadAdd", ctrlOrMeta: true }, command: "view.expand-all", requires: { test: (caps) => caps.hasWbs && caps.groupByWbs, reason: REASONS.noWbsGroup } },
  { id: "shortcut.collapse-all", label: { en: "Collapse all WBS bands", fa: "بستن همهٔ باندهای WBS" }, keys: "Ctrl+Num -", chord: { code: "NumpadSubtract", ctrlOrMeta: true }, command: "view.collapse-all", requires: { test: (caps) => caps.hasWbs && caps.groupByWbs, reason: REASONS.noWbsGroup } },
  { id: "shortcut.help", label: { en: "Help for this window", fa: "راهنما برای این پنجره" }, keys: "F1", chord: { key: "F1" }, command: "help.context" },
  // Help v26 binds Ctrl+F1 to Local Help. CUBI's documentation page answers it, so
  // the chord is real rather than reserved.
  { id: "shortcut.documentation", label: { en: "Local Help (documentation)", fa: "راهنمای محلی (مستندات)" }, keys: "Ctrl+F1", chord: { key: "F1", ctrlOrMeta: true }, command: "help.documentation" },
  // Help v26 (Using Shortcut Keys, PDF p.46) binds Ctrl+Alt+F1 to Online Help, the same
  // Admin Preferences-driven command the Help menu row runs (ADM-004b).
  { id: "shortcut.online-help", label: { en: "Online Help", fa: "راهنمای آنلاین" }, keys: "Ctrl+Alt+F1", chord: { key: "F1", ctrlOrMeta: true, alt: true }, command: "help.online" },
  // Shift+F12 belonged here until the parity audit: Help v26 documents that chord
  // as Tools > Disable Auto-Reorganization, so the shell must not answer it with a
  // different window. About stays reachable from its own menu row (Alt+H, A).
  { id: "shortcut.about", label: { en: "About CUBI Workspace", fa: "دربارهٔ محیط کار CUBI" }, keys: "—", chord: {}, command: "help.about" },
];

/** Catalog plus the live Alt+1…9 window bindings for the open tabs. */
export function getDesktopShortcuts(
  openWindows: readonly WorkspaceMenuKey[] = [],
  overrides: ShortcutOverrides = {},
): DesktopShortcut[] {
  const windowShortcuts = openWindows.slice(0, 9).map((key, index) => ({
    id: `shortcut.window.${key}`,
    label: WINDOW_TITLES[key],
    keys: `Alt+${index + 1}`,
    chord: { key: String(index + 1), alt: true } satisfies DesktopShortcutChord,
    window: key,
  }));
  return applyShortcutOverrides([...DESKTOP_SHORTCUTS, ...windowShortcuts], overrides);
}

/** Null when the shortcut is executable in this state, otherwise the reason. */
export function shortcutUnavailableReason(
  shortcut: DesktopShortcut,
  caps: DesktopShellCapabilities,
): LocalizedLabel | null {
  if (shortcut.unavailable) return shortcut.unavailable;
  if (shortcut.requires && !shortcut.requires.test(caps)) return shortcut.requires.reason;
  return null;
}

/**
 * A chord bound to more than one command is a conflict: whichever entry runs
 * first silently shadows the other. The catalogue must stay conflict-free,
 * and the shortcuts dialog reports any conflict instead of hiding it.
 */
export function shortcutConflicts(
  shortcuts: readonly DesktopShortcut[],
): Array<{ keys: string; ids: string[] }> {
  const byKeys = new Map<string, string[]>();
  for (const shortcut of shortcuts) {
    const normalized = shortcut.keys.replace(/\s+/g, "").toLowerCase();
    const ids = byKeys.get(normalized) ?? [];
    ids.push(shortcut.id);
    byKeys.set(normalized, ids);
  }
  return [...byKeys.entries()]
    .filter(([, ids]) => ids.length > 1)
    .map(([keys, ids]) => ({ keys, ids }));
}

export type DesktopKeyEvent = {
  key: string;
  code?: string;
  ctrlKey?: boolean;
  metaKey?: boolean;
  altKey?: boolean;
  shiftKey?: boolean;
};

function chordMatches(chord: DesktopShortcutChord, event: DesktopKeyEvent): boolean {
  const ctrlOrMeta = Boolean(event.ctrlKey || event.metaKey);
  if (Boolean(chord.ctrlOrMeta) !== ctrlOrMeta) return false;
  if (Boolean(chord.alt) !== Boolean(event.altKey)) return false;
  if (Boolean(chord.shift) !== Boolean(event.shiftKey)) return false;
  if (chord.code) return event.code === chord.code;
  return Boolean(chord.key) && event.key.toLowerCase() === chord.key?.toLowerCase();
}

/** First catalog entry whose chord matches; later entries never shadow earlier ones. */
export function matchDesktopShortcut(
  event: DesktopKeyEvent,
  shortcuts: readonly DesktopShortcut[],
): DesktopShortcut | null {
  return shortcuts.find((shortcut) => chordMatches(shortcut.chord, event)) ?? null;
}

/**
 * Normalizes text for the shortcut search so one command is found whichever
 * language the interface is in and however the user types it: case, the
 * Arabic-letter variants a keyboard set for Arabic produces for the Persian ی/ک,
 * the optional zero-width non-joiner inside Persian words, and repeated spaces.
 */
export function normalizeShortcutSearchText(value: string): string {
  return value
    .toLowerCase()
    .replace(/[\u200b\u200c]/g, "")
    .replace(/ي/g, "ی")
    .replace(/ى/g, "ی")
    .replace(/ك/g, "ک")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Everything a shortcut row can be searched by.
 *
 * The runtime audit (docs/qa/CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv) found
 * the index monolingual: it held only the label in the active locale, so typing the
 * English command name in the Persian dialog - or the reverse - matched nothing,
 * even though both names belong to the same row of the catalogue. The index now
 * carries both locale labels, the id of the command or window the row runs, and the
 * chord. Only the index widens; the visible cell keeps the single label the locale
 * uses, so no presentation changes.
 */
export function shortcutSearchText(shortcut: DesktopShortcut, locale: string): string {
  const other = locale === "fa" ? "en" : "fa";
  return normalizeShortcutSearchText([
    pick(shortcut.label, locale),
    pick(shortcut.label, other),
    shortcut.command ?? "",
    shortcut.window ? `window ${shortcut.window}` : "",
    shortcut.keys,
  ].filter(Boolean).join(" "));
}

/**
 * The query typed into the shortcuts dialog's search field, per host. Typing filters the rows in the
 * DOM (`bindHost`'s input listener) because a re-render per keystroke would rebuild the whole catalogue
 * (28 rows with the Project and Activities windows open), so the value lived only in the input node -
 * and any background repaint replaced that node with the empty markup this builder emits, losing both the
 * query and the filter it produced. Recording it here lets the next render restore both, while the rows
 * themselves stay fresh (which is why the dialog is not in DIALOGS_CARRIED_ACROSS_RENDERS: carrying the
 * node would also freeze rows a state change has moved).
 */
const shortcutSearchByHost = new WeakMap<HTMLElement, string>();

/**
 * Records the query so the next render can restore it. The input listener is the only caller in the
 * browser, and it is unreachable from the DOM-free suite (`instanceof HTMLInputElement` has no global
 * to test against there), so the half that carries a state defect is exposed on its own.
 */
export function recordShortcutSearch(host: HTMLElement, value: string): void {
  if (value) shortcutSearchByHost.set(host, value);
  else shortcutSearchByHost.delete(host);
}

/**
 * Ends the query outright: the recorded value goes and so does the state on the node that holds it.
 * A dismissal never reaches renderDesktopShell (both form method="dialog" and Escape only hide the
 * node), so without this the next showModal shows the old filter over the rows that node still keeps,
 * while the same reopen after a background poll shows everything - one action with two outcomes.
 */
export function clearShortcutSearch(host: HTMLElement, dialog?: HTMLElement): void {
  shortcutSearchByHost.delete(host);
  const field = dialog?.querySelector<HTMLInputElement>("[data-shortcut-search]");
  if (field) field.value = "";
  dialog?.querySelectorAll<HTMLElement>("[data-shortcut-row]").forEach((row) => { row.hidden = false; });
  const empty = dialog?.querySelector<HTMLElement>("[data-shortcut-empty]");
  if (empty) empty.hidden = true;
}

function renderShortcutsDialog(state: DesktopShellState, host: HTMLElement): string {
  const locale = state.locale;
  const caps = state.capabilities;
  const overrides = state.shortcutOverrides ?? {};
  const search = shortcutSearchByHost.get(host) ?? "";
  const query = normalizeShortcutSearchText(search);
  const groups: Array<{ title: string; rows: DesktopShortcut[] }> = [
    { title: translateWorkspaceUiText(locale, "Workspace", "محیط کار"), rows: [] },
    { title: translateWorkspaceUiText(locale, "Editing", "ویرایش"), rows: [] },
    { title: translateWorkspaceUiText(locale, "View and schedule", "نما و زمان‌بندی"), rows: [] },
  ];
  const bucket = (shortcut: DesktopShortcut): number => {
    if (shortcut.id.startsWith("shortcut.window.")) return 0;
    if (/^shortcut\.(new|open|close-window|print|save-layout|help|documentation|online-help|about|refresh)$/.test(shortcut.id)) return 0;
    if (/^shortcut\.(undo|redo|cut|copy|paste|delete|insert|find|select-all)$/.test(shortcut.id)) return 1;
    return 2;
  };
  for (const shortcut of getDesktopShortcuts(state.openWindows, overrides)) {
    groups[bucket(shortcut)].rows.push(shortcut);
  }
  const heading = translateWorkspaceUiText(locale, "Keyboard shortcuts", "کلیدهای میانبر");
  const command = translateWorkspaceUiText(locale, "Command", "فرمان");
  const shortcutWord = translateWorkspaceUiText(locale, "Shortcut", "میانبر");
  const close = translateWorkspaceUiText(locale, "Close", "بستن");
  const unavailableWord = translateWorkspaceUiText(locale, "Unavailable", "در دسترس نیست");
  const searchLabel = translateWorkspaceUiText(locale, "Search commands or keys", "جست‌وجوی فرمان یا کلید");
  const emptyLabel = translateWorkspaceUiText(locale, "No shortcut matches this search.", "هیچ میانبری با این جست‌وجو مطابقت ندارد.");
  const conflictLabel = translateWorkspaceUiText(
    locale,
    "Conflicting bindings:",
    "میانبرهای متعارض:",
  );
  const helpLabel = translateWorkspaceUiText(locale, "Help", "راهنما");
  const changeLabel = translateWorkspaceUiText(locale, "Change", "تغییر");
  const resetLabel = translateWorkspaceUiText(locale, "Reset", "بازنشانی");
  const resetAllLabel = translateWorkspaceUiText(locale, "Reset all to defaults", "بازنشانی همه به پیش‌فرض");
  const captureHint = translateWorkspaceUiText(
    locale,
    "A shortcut needs Ctrl or Alt with a letter, or a function/navigation key; a plain letter would hijack typing.",
    "میانبر باید Ctrl یا Alt همراه یک حرف داشته باشد، یا یک کلید تابعی/پیمایش باشد؛ یک حرف تنها تایپ را مختل می‌کند.",
  );
  const hasOverrides = Object.keys(overrides).length > 0;
  const shortcuts = getDesktopShortcuts(state.openWindows, overrides);
  const conflicts = shortcutConflicts(shortcuts);
  // Counted while the rows are built so the restored markup decides the "no match" note the same way
  // the live input listener does: a query that matches nothing shows the note, one that matches shows rows.
  let matched = 0;
  const sections = groups
    .filter((group) => group.rows.length > 0)
    .map((group) => `<h3>${escapeHtml(group.title)}</h3>
      <table><thead><tr><th>${escapeHtml(command)}</th><th>${escapeHtml(shortcutWord)}</th><th><span class="cp-visually-hidden">${escapeHtml(changeLabel)}</span></th><th><span class="cp-visually-hidden">${escapeHtml(helpLabel)}</span></th></tr></thead>
      <tbody>${group.rows.map((shortcut) => {
        const reason = shortcutUnavailableReason(shortcut, caps);
        const rowText = shortcutSearchText(shortcut, locale);
        // Restored with the same rule the input listener uses live: the normalized query against the
        // row's own search text, so a repaint cannot show a row the typed query had filtered out.
        const shown = !query || rowText.includes(query);
        if (shown) matched += 1;
        const overridden = Boolean(overrides[shortcut.id]);
        const help = shortcut.command ? commandHelp(shortcut.command) : shortcut.window ? windowHelp(shortcut.window) : null;
        const helpCell = help
          ? `<td class="cp-shortcut-help-cell"><a class="cp-shortcut-help" href="${escapeHtml(help.topic.url)}" target="_blank" rel="noopener noreferrer" aria-label="${escapeHtml(`${helpLabel}: ${help.topic.title}`)}" title="${escapeHtml(`${help.topic.source} — ${help.topic.title}`)}">${escapeHtml(helpLabel)}</a></td>`
          : `<td class="cp-shortcut-help-cell"></td>`;
        return `<tr data-shortcut-row${shown ? "" : " hidden"} data-shortcut-text="${escapeHtml(rowText)}" data-shortcut-id="${escapeHtml(shortcut.id)}"${reason ? ' class="is-unavailable"' : ""}><td>${escapeHtml(pick(shortcut.label, locale))}</td><td><kbd>${escapeHtml(shortcut.keys)}</kbd>${reason ? ` <span class="cp-shortcut-reason">${escapeHtml(unavailableWord)} — ${escapeHtml(pick(reason, locale))}</span>` : ""}</td><td class="cp-shortcut-actions"><button type="button" data-shortcut-change="${escapeHtml(shortcut.id)}">${escapeHtml(changeLabel)}</button>${overridden ? `<button type="button" data-shortcut-reset="${escapeHtml(shortcut.id)}">${escapeHtml(resetLabel)}</button>` : ""}</td>${helpCell}</tr>`;
      }).join("")}</tbody></table>`)
    .join("");
  return `<dialog class="cp-desktop-dialog" data-desktop-dialog="shortcuts" aria-labelledby="cp-shortcuts-heading">
    <h2 id="cp-shortcuts-heading">${escapeHtml(heading)}</h2>
    <label class="cp-shortcut-search"><span>${escapeHtml(searchLabel)}</span>
      <input type="search" data-shortcut-search placeholder="${escapeHtml(searchLabel)}" aria-label="${escapeHtml(searchLabel)}" value="${escapeHtml(search)}">
    </label>
    ${conflicts.length
      ? `<p class="cp-shortcut-conflicts" role="alert">${escapeHtml(conflictLabel)} ${conflicts.map((conflict) => escapeHtml(`${conflict.keys} (${conflict.ids.join(", ")})`)).join(", ")}</p>`
      : ""}
    <p class="cp-shortcut-capture" data-shortcut-capture-status role="status" hidden></p>
    ${sections}
    <p class="cp-shortcut-capture-hint">${escapeHtml(captureHint)}</p>
    <p class="cp-shortcut-empty" data-shortcut-empty${matched > 0 ? " hidden" : ""}>${escapeHtml(emptyLabel)}</p>
    <form method="dialog" class="cp-shortcut-footer">
      ${hasOverrides ? `<button type="button" data-shortcut-reset-all>${escapeHtml(resetAllLabel)}</button>` : ""}
      <button type="submit">${escapeHtml(close)}</button>
    </form>
  </dialog>`;
}

function renderAboutDialog(state: DesktopShellState): string {
  const locale = state.locale;
  const close = translateWorkspaceUiText(locale, "Close", "بستن");
  const heading = translateWorkspaceUiText(locale, "About CUBI Workspace", "دربارهٔ محیط کار CUBI");
  const summary = translateWorkspaceUiText(
    locale,
    "The CUBI project controls workspace: project structure, work breakdown, activities, relationships, scheduling and graphical views.",
    "محیط کار کنترل پروژهٔ CUBI: ساختار پروژه، ساختار شکست کار، فعالیت‌ها، روابط، زمان‌بندی و نمایش گرافیکی.",
  );
  const sources = translateWorkspaceUiText(
    locale,
    "Data is read from this session's project server; the workspace never reports invented figures or states.",
    "داده‌ها از سرور پروژهٔ همین نشست خوانده می‌شوند؛ صفحهٔ راهنما هیچ عدد یا وضعیت ساختگی نمایش نمی‌دهد.",
  );
  return `<dialog class="cp-desktop-dialog" data-desktop-dialog="about" aria-labelledby="cp-about-heading">
    <h2 id="cp-about-heading">${escapeHtml(heading)}</h2>
    <p>${escapeHtml(summary)}</p>
    <p>${escapeHtml(sources)}</p>
    <form method="dialog"><button type="submit">${escapeHtml(close)}</button></form>
  </dialog>`;
}

export function renderDesktopShell(
  host: HTMLElement,
  state: DesktopShellState,
  handlers: DesktopShellHandlers,
): void {
  runtimeByHost.set(host, { state, handlers });
  // A re-render replaces the dialog DOM, so any in-flight capture would point
  // at a detached row and silently rebind after a refresh; cancel it instead.
  shortcutCaptureByHost.delete(host);
  const openFilter = host.querySelector<HTMLDialogElement>('dialog[data-desktop-dialog="filters"]');
  const filterSnapshot = openFilter?.open ? captureFilterDialog(openFilter) : null;
  // The Password panel of User Preferences carries the same way, and only while that dialog is on
  // screen: a render between Help's step 3 and step 7 otherwise closes the entries it just opened,
  // erases the policy sentence read from Admin Preferences, and leaves OK unusable. A dialog the
  // user has closed carries nothing - reopening it has to start at step 3 again.
  const openPreferences = host.querySelector<HTMLDialogElement>('dialog[data-desktop-dialog="user-preferences"]');
  const passwordSnapshot: AccountPasswordPanelSnapshot | null = openPreferences?.open
    ? captureAccountPasswordPanel(openPreferences)
    : null;
  // A render replaces every dialog node it holds, and a layout write renders twice: once for the
  // change and again when the stored revision comes back. The dialog submit handler reopens after
  // the first of those, so the second one used to leave the user's open dialog closed underneath
  // them - which is what a Chart Box Template Add/Delete looks like when it "works" and vanishes.
  // Whatever was on screen is carried across the render onto the node this render produced, without
  // notifying the host (the same boundary that keeps the wizard's reopen from recursing).
  const openBeforeRender = host.querySelector<HTMLDialogElement>("dialog[data-desktop-dialog][open]");
  const openNameBeforeRender = openBeforeRender?.dataset.desktopDialog ?? null;
  // The same hazard one level up: the write below replaces the whole menubar, and the fresh markup ships
  // every trigger at aria-expanded="false" with its popup hidden. A render nobody caused - a layout
  // refresh, an authoritative schedule read, the Tools dictionary refetch that follows a write - therefore
  // closes a menu the person is looking at. The TOOLS-003 browser walk met this as a twenty-second wait
  // for a Tools popup that had opened and been rebuilt shut, with no page error to explain it.
  const openMenuBeforeRender = host.querySelector<HTMLElement>('[data-desktop-menu][aria-expanded="true"]')
    ?.dataset.desktopMenu ?? null;
  // A typed search belongs to the dialogue open now, so any render arriving with a different one open
  // (or none) retires it. That covers the repaint paths; a dismissal that never renders is handled by the
  // `close` listener instead. Either way reopening shows the whole catalogue rather than a filter over a
  // box nobody can see any more.
  if (openNameBeforeRender !== "shortcuts") shortcutSearchByHost.delete(host);
  // The node that is on screen right now, when this render is a background one. Written after the
  // new markup is in place, by swapping this node back over the copy the render just made.
  const carriedDialog = openBeforeRender
    && userDrivenDispatches === 0
    && DIALOGS_CARRIED_ACROSS_RENDERS.has(openNameBeforeRender ?? "")
    && typeof document !== "undefined"
    ? openBeforeRender
    : null;
  const carriedFocus = (() => {
    if (!carriedDialog) return null;
    const active = document.activeElement;
    if (!(active instanceof HTMLElement) || !carriedDialog.contains(active)) return null;
    // Only a text control carries a caret; a button or a select simply gets its focus back.
    const field = active as Partial<HTMLInputElement>;
    return {
      element: active,
      field,
      start: typeof field.selectionStart === "number" ? field.selectionStart : null,
      end: typeof field.selectionEnd === "number" ? field.selectionEnd : null,
    };
  })();
  // The caret is the other half of the loss this dialog suffers: it is rebuilt rather than carried, so
  // restoring the value without the caret still leaves the person clicking back into the box to keep
  // typing. Read here, before the write detaches the node this one is looking at.
  const searchCaretBeforeRender = openNameBeforeRender === "shortcuts" && typeof document !== "undefined"
    ? (() => {
        const active = document.activeElement;
        if (!(active instanceof HTMLElement) || !active.matches("[data-shortcut-search]")) return null;
        const field = active as Partial<HTMLInputElement>;
        return {
          start: typeof field.selectionStart === "number" ? field.selectionStart : null,
          end: typeof field.selectionEnd === "number" ? field.selectionEnd : null,
        };
      })()
    : null;
  if (carriedDialog && pressesInCarriedDialog > 0) {
    // A finger is down inside the dialog this render would rebuild. Writing now would take the pressed
    // control out of the document, and Chrome then delivers the release without a click - the press
    // reads as a dead button. The newest state is held and rendered once the gesture is over.
    pendingShellRenders.set(host, { state, handlers });
    pendingShellHosts.add(host);
    noteShellRender(host, "deferred");
    return;
  }
  // A render that runs once the gesture is over paints this state, which makes any parked earlier
  // state moot: this one is newer, since every render is called with the state the shell holds now.
  // Chrome dispatches the click a release produces ahead of a 0 ms timer, so that click render is the
  // usual winner of the race with flushPendingShellRenders. The supersession is counted because the
  // park is otherwise invisible: a witness that reads `flushed` 0 cannot tell a repaint resolved this
  // way from one that was silently dropped.
  if (pendingShellHosts.delete(host)) noteShellRender(host, "superseded");
  const layout = state.layout ?? { groupBy: state.capabilities.groupByWbs ? "wbs" : "none", ganttScale: "day", showRelationships: true, density: "compact" };
  const chrome = {
    locale: state.locale,
    project: state.project,
    layout,
    activeWindowTitle: pick(WINDOW_TITLES[state.activeWindow], state.locale),
    openWindowCount: state.openWindows.length,
  };
  host.innerHTML = `<section class="cp-desktop" data-desktop-shell>
    ${renderTitleBar(chrome)}
    ${renderMenus(state)}
    ${renderToolbar(state)}
    ${renderProjectTabs(state)}
    ${renderTabs(state)}
  </section>
  ${renderLayoutDialogs({
    locale: state.locale,
    layout,
    sortColumns: [...(state.sortColumns ?? [])],
    sortColumnId: state.sortColumnId ?? null,
    sortDirection: state.sortDirection ?? "asc",
    sortLevels: state.sortLevels ?? [],
    groupLevels: state.groupLevels ?? [],
    rowHeight: (state.presentation ?? DEFAULT_PRESENTATION).table.rowHeight,
    fontSize: (state.presentation ?? DEFAULT_PRESENTATION).table.fontSize,
    barHeight: (state.presentation ?? DEFAULT_PRESENTATION).bars.task.height,
    barTone: "crimson",
    presentation: state.presentation ?? DEFAULT_PRESENTATION,
    dataAvailability: state.dataAvailability ?? { actual: false, baseline: false },
    dataDate: state.dataDate ?? null,
    calendarMode: state.calendarMode ?? "gregorian",
    calendarFactors: state.calendarFactors ?? null,
    // Page Setup reopened after Apply must show the values it stored, not the
    // shipped defaults; the host owns the register but the shell renders it.
    pageSetup: state.pageSetup ?? DEFAULT_PAGE_SETUP,
    pageSetupTab: state.pageSetupTab ?? "page",
    userPreferences: state.userPreferences ?? DEFAULT_USER_PREFERENCES,
    // Help `:33753`: the Options tab is "(not available for Reports)", and the Print checkboxes
    // follow "the current view displayed when you select the Page Setup option" (`:33650-33651`) -
    // both read from the window and pane layout the shell state already holds.
    pageSetupSurface: state.activeWindow === "reports" ? "report" : "layout",
    activityTopLayout: state.activityTopLayout,
    activityBottomLayout: state.activityBottomLayout,
    scheduleCheck: state.scheduleCheck ?? null,
    reportWizard: state.reportWizard ?? null,
    reportGroups: state.reportGroups ?? null,
    codeDictionaries: state.codeDictionaries ?? null,
    reportBatches: state.reportBatches ?? null,
    levelResources: state.levelResources ?? null,
    portfolio: state.portfolio ?? null,
    // ADM-004o: the Welcome dialog opens both lists the host already reads for File — the projects of
    // the current portfolio and the browser's own recent register. Absent renders "nothing to list".
    welcomeProjects: state.welcomeProjects ?? [],
    recentProjects: state.recentProjects ?? [],
    summarize: state.summarize ?? null,
    publishActivityLayouts: state.publishActivityLayouts ?? null,
    publishTrackingLayouts: state.publishTrackingLayouts ?? null,
    // Tools > Monitor Thresholds: the second half of the same pass. main.ts holds the state and now hands
    // it over, but this derivation is what the dialog markup actually receives, and CB-39 run 5 showed the
    // window still painting "Loading the project's thresholds…" without it.
    monitorThresholds: state.monitorThresholds ?? null,
  })}
  ${renderShortcutsDialog(state, host)}
  ${renderAboutDialog(state)}`;
  bindHost(host);
  if (openMenuBeforeRender && userDrivenDispatches === 0) {
    // Attribute-only, and no focus moves: openMenu with focusFirst left alone is exactly what the person
    // already had. The gate on userDrivenDispatches is the carried dialog's own boundary - a render this
    // click caused (choosing a row, pressing a dialog button) still closes the menu, which is the point.
    // What is carried is the top-level popup: openMenu starts at closeMenus, so a submenu flyout the
    // person had reached one level down does not survive the rebuild. Closing a level is a visible
    // shrink; closing the menu the walk met was the whole popup disappearing mid-reach.
    openMenu(host, openMenuBeforeRender);
  }
  if (carriedDialog && openNameBeforeRender) {
    // The node that stays on screen is the one this render just built. A modal dialog lives in the
    // document's top layer, and an element taken out of the document does not go back into it, so
    // putting the old node back would leave the page painting over the dialog - the witness saw
    // exactly that as a control whose hit test came back with some other panel's paragraph.
    // What carries is the content: the panels, the values typed into them, the scroll position, and
    // the very nodes a pointer press already found, moved into the fresh dialog before it is shown.
    const rebuilt = host.querySelector<HTMLDialogElement>(`dialog[data-desktop-dialog="${openNameBeforeRender}"]`);
    if (rebuilt) {
      const scrollTop = carriedDialog.scrollTop;
      while (rebuilt.firstChild) rebuilt.removeChild(rebuilt.firstChild);
      for (const child of [...carriedDialog.childNodes]) rebuilt.appendChild(child);
      rebuilt.scrollTop = scrollTop;
      if (carriedFocus) {
        carriedFocus.element.focus();
        if (carriedFocus.start !== null && carriedFocus.end !== null) {
          carriedFocus.field.setSelectionRange?.(carriedFocus.start, carriedFocus.end);
        }
      }
    }
  }
  if (filterSnapshot) {
    const dialog = host.querySelector<HTMLDialogElement>('dialog[data-desktop-dialog="filters"]');
    if (dialog) {
      restoreFilterDialog(dialog, filterSnapshot);
      if (!dialog.open) dialog.showModal();
    }
  }
  if (openNameBeforeRender && openNameBeforeRender !== "filters") {
    const again = host.querySelector<HTMLDialogElement>(`dialog[data-desktop-dialog="${openNameBeforeRender}"]`);
    if (again && !again.open) openDialog(host, openNameBeforeRender as DesktopDialogName, { notify: false });
    if (again && searchCaretBeforeRender) {
      const field = again.querySelector<HTMLInputElement>("[data-shortcut-search]");
      if (field) {
        field.focus();
        if (searchCaretBeforeRender.start !== null && searchCaretBeforeRender.end !== null) {
          field.setSelectionRange(searchCaretBeforeRender.start, searchCaretBeforeRender.end);
        }
      }
    }
  }
  if (passwordSnapshot) {
    const dialog = host.querySelector<HTMLDialogElement>('dialog[data-desktop-dialog="user-preferences"]');
    if (dialog) restoreAccountPasswordPanel(dialog, passwordSnapshot);
  }
  syncFullscreenControls();
}

type ShellRuntime = { state: DesktopShellState; handlers: DesktopShellHandlers };
const runtimeByHost = new WeakMap<HTMLElement, ShellRuntime>();
/** Shortcut id whose next key chord is being captured, if any. */
const shortcutCaptureByHost = new WeakMap<HTMLElement, { id: string }>();
const boundHosts = new WeakSet<HTMLElement>();
let documentBound = false;

function shortcutDialog(host: HTMLElement): HTMLDialogElement | null {
  return host.querySelector<HTMLDialogElement>('dialog[data-desktop-dialog="shortcuts"]');
}

function setShortcutCaptureMessage(
  host: HTMLElement,
  message: string,
  tone: "info" | "error" | "" = "",
): void {
  const status = shortcutDialog(host)?.querySelector<HTMLElement>("[data-shortcut-capture-status]");
  if (!status) return;
  status.textContent = message;
  status.hidden = !message;
  status.dataset.tone = tone;
}

function beginShortcutCapture(host: HTMLElement, locale: string, id: string): void {
  const dialog = shortcutDialog(host);
  if (!dialog || !dialog.open) return;
  shortcutCaptureByHost.set(host, { id });
  dialog.querySelectorAll<HTMLElement>("[data-shortcut-row]").forEach((row) => {
    row.classList.toggle("is-capturing", row.dataset.shortcutId === id);
  });
  setShortcutCaptureMessage(
    host,
    translateWorkspaceUiText(
      locale,
      "Press the new shortcut, or Escape to cancel",
      "میانبر جدید را فشار دهید یا برای لغو Escape بزنید",
    ),
    "info",
  );
  dialog.querySelector<HTMLElement>(`[data-shortcut-change="${id}"]`)?.focus();
}

function popupFor(host: HTMLElement, menuId: string): HTMLElement | null {
  return host.querySelector<HTMLElement>(`[data-desktop-popup="${menuId}"]`);
}

/**
 * The innermost flyout that is currently open inside `popup`, or null when the
 * popup has no expanded submenu.
 */
function deepestOpenFlyout(popup: HTMLElement): HTMLElement | null {
  const flyouts = Array.from(popup.querySelectorAll<HTMLElement>("[data-desktop-submenu-popup]"))
    .filter((child) => !child.hidden);
  return flyouts.length ? flyouts[flyouts.length - 1] : null;
}

/**
 * The popup a key belongs to when focus never left the menu bar, which is the
 * state a pointer click or Alt+mnemonic can leave the bar in. The innermost
 * open flyout wins, because that is the level the next letter applies to.
 */
function openPopupOf(host: HTMLElement): HTMLElement | null {
  const popups = Array.from(host.querySelectorAll<HTMLElement>("[data-desktop-popup]"))
    .filter((popup) => !popup.hidden);
  for (const popup of popups.reverse()) {
    const flyout = deepestOpenFlyout(popup);
    if (flyout) return flyout;
  }
  const trigger = host.querySelector<HTMLElement>("[data-desktop-menu][aria-expanded=\"true\"]");
  const menuId = trigger?.dataset.desktopMenu;
  return menuId ? popupFor(host, menuId) : null;
}

function triggerFor(host: HTMLElement, menuId: string): HTMLElement | null {
  return host.querySelector<HTMLElement>(`[data-desktop-menu="${menuId}"]`);
}

function closeMenus(host: HTMLElement, restoreFocus = false): void {
  const overflowPopup = host.querySelector<HTMLElement>("[data-toolbar-overflow-popup]");
  if (overflowPopup) overflowPopup.hidden = true;
  host.querySelector<HTMLElement>("[data-toolbar-overflow]")?.setAttribute("aria-expanded", "false");
  host.querySelectorAll<HTMLElement>("[data-desktop-submenu-trigger]").forEach((trigger) => {
    trigger.setAttribute("aria-expanded", "false");
  });
  host.querySelectorAll<HTMLElement>("[data-desktop-submenu-popup]").forEach((popup) => {
    popup.hidden = true;
  });
  let restored = false;
  host.querySelectorAll<HTMLElement>("[data-desktop-menu]").forEach((trigger) => {
    const wasOpen = trigger.getAttribute("aria-expanded") === "true";
    trigger.setAttribute("aria-expanded", "false");
    const menuId = trigger.dataset.desktopMenu;
    if (menuId) {
      const popup = popupFor(host, menuId);
      if (popup) popup.hidden = true;
    }
    if (restoreFocus && wasOpen && !restored) {
      trigger.focus();
      restored = true;
    }
  });
}

function openMenu(host: HTMLElement, menuId: string, focusFirst = false): void {
  closeMenus(host);
  const trigger = triggerFor(host, menuId);
  const popup = popupFor(host, menuId);
  if (!trigger || !popup) return;
  trigger.setAttribute("aria-expanded", "true");
  popup.hidden = false;
  if (focusFirst) {
    popup.querySelector<HTMLElement>("button:not([disabled])")?.focus();
  }
}

function toggleSubmenu(host: HTMLElement, submenuId: string, open?: boolean): void {
  const trigger = host.querySelector<HTMLElement>(`[data-desktop-submenu-trigger="${submenuId}"]`);
  const popup = host.querySelector<HTMLElement>(`[data-desktop-submenu-popup="${submenuId}"]`);
  if (!trigger || !popup) return;
  const next = open ?? popup.hidden;
  if (!next) {
    popup.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
    return;
  }
  popup.hidden = false;
  trigger.setAttribute("aria-expanded", "true");
  // The parent popup scrolls, so a flyout anchored with plain CSS would be
  // clipped by that viewport. Place it in the window instead, flipping to the
  // opposite side when the row is too close to the screen edge.
  if (typeof window !== "undefined" && typeof trigger.getBoundingClientRect === "function") {
    const row = trigger.getBoundingClientRect();
    const box = popup.getBoundingClientRect();
    const gap = 2;
    const margin = 8;
    const rtl = typeof getComputedStyle === "function"
      && getComputedStyle(trigger).direction === "rtl";
    let left = rtl ? row.left - box.width - gap : row.right + gap;
    if (left < margin) left = row.right + gap;
    if (left + box.width > window.innerWidth - margin) left = row.left - box.width - gap;
    if (left < margin) left = margin;
    let top = row.top - 5;
    if (top + box.height > window.innerHeight - margin) {
      top = Math.max(margin, window.innerHeight - box.height - margin);
    }
    popup.style.left = `${Math.round(left)}px`;
    popup.style.top = `${Math.round(top)}px`;
  }
  popup.querySelector<HTMLElement>("button:not([disabled])")?.focus();
}

export type DesktopDialogName = "shortcuts" | "about" | "filters" | "group-sort" | "timescale" | "bars" | "font-row" | "user-preferences" | "page-setup" | "check-schedule" | "report-wizard" | "report-groups" | "report-batches" | "level-resources"
  // Help v26 pages.txt:2179-2181: Tools > Summarize (Alt-T, Z, with the fly-out's
  // Alt-T, Z, O and Alt-T, Z, A). One dialog serves all three chords; the scope
  // the row names is stored on the state before it opens.
  | "summarize"
  // Help v26 Alt-F, L: File > Select Project Portfolio, a chooser over the projects this
  // session can read (pages.txt:2853-2862).
  | "select-portfolio"
  // CB-36: the two enterprise code dictionaries Help's Dictionaries toolbar names
  // (engineering-v26 pages.txt:3535-3543 Resource Codes, :3564-3575 Project Codes;
  // user-guide-v26 pages.txt:3641-3668 and :3706-3720 for the procedures).
  | "resource-codes"
  | "project-codes"
  // ADM-004p / D-731: the third window of that family, Help's Enterprise > Activity Codes
  // (G57535-02 pp.145-148, G57530-01 p.63, v26 p.483). Its rows are the tenant's, not the
  // opened project's, which is the whole difference.
  | "global-codes"
  // Tools > Publish > Activity Layouts / Tracking Layouts (Help v26 printed pp.147 and
  // 161 of 187): the two Select-…-to-Publish registers, each over its own stored layout
  // list. Distinct from publish-announcement, which is the Project Web Site row (K103).
  | "publish-activity-layouts"
  | "publish-tracking-layouts"
  // View > Chart Box Template (Help v26 pages.txt:29783-29795): the ordered, sized element
  // list a chart box paints. Distinct from the User Preferences fieldset, which only ticks
  // which types appear and cannot set a width, a height or an order.
  | "chart-box-template"
  // CB-39 layer 1: Tools > Monitor Thresholds. Help v26 engineering-v26 printed p.103 of 187
  // (corpus pages.txt:33364-33375) gives this dialog five controls verbatim - the two window
  // choices, From Date, To Date and Monitor - and printed p.46 of 61 gives the procedure. It is a
  // dialog over the open project's thresholds, not the Thresholds register window (K103's rail row),
  // so it has its own name instead of reusing that window target.
  | "monitor-thresholds"
  // ADM-004o row 116: Help's Welcome dialog box (engineering:37562-37578), which Application >
  // "Show the Welcome Dialog at Startup" (pages.txt:2341-2343) opens on boot. CUBI gives it no menu
  // row because P6 opens it from the login, not from a command — which is also why the proof that it
  // is a real startup effect has to be a boot, not a click.
  | "welcome"
  | "publish-announcement";

type FilterDialogSnapshot = {
  builder: {
    name: string;
    editingId: string;
    scope: string;
    match: string;
    rows: { field: string; operator: string; value: string; high: string }[];
  };
  list: {
    selected: string[];
    allActivities: boolean;
    combine: string;
    applyMode: string;
    currentRow: string | null;
  } | null;
};

function fieldValue(dialog: HTMLDialogElement, selector: string): string {
  const element = dialog.querySelector<HTMLInputElement | HTMLSelectElement>(selector);
  return element?.value ?? "";
}

/** Deleting the filter loaded in the builder must also clear that builder. */
let clearFilterBuilderAfterRender = false;

/**
 * A submit applies the visible selection, so the re-rendered list already shows
 * the fresh state. Restoring the pre-submit checkboxes would undo the result of
 * actions such as Paste or Copy as Layout.
 */
let filterListFromState = false;

/**
 * A layout commit answers asynchronously and re-renders the shell. The Filters
 * dialog is modal, so its in-progress criteria and checked rows must survive that
 * render instead of being wiped under the user's hands.
 */
function captureFilterDialog(dialog: HTMLDialogElement): FilterDialogSnapshot {
  const clearBuilder = clearFilterBuilderAfterRender;
  clearFilterBuilderAfterRender = false;
  const listFromState = filterListFromState;
  filterListFromState = false;
  return {
    builder: clearBuilder
      ? {
        name: "",
        editingId: "",
        scope: "layout",
        match: "all",
        rows: [{ field: "activity_name", operator: "contains", value: "", high: "" }],
      }
      : {
        name: fieldValue(dialog, 'input[name="filterName"]'),
        editingId: fieldValue(dialog, 'input[name="filterEditingId"]'),
        scope: fieldValue(dialog, 'select[name="filterScope"]'),
        match: fieldValue(dialog, 'select[name="filterMatch"]'),
        rows: filterCriterionRows(dialog).map((criterion) => ({
          field: criterion.fieldId,
          operator: criterion.operator,
          value: criterion.value,
          high: criterion.highValue ?? "",
        })),
      },
    list: listFromState
      ? null
      : {
        selected: Array.from(dialog.querySelectorAll<HTMLInputElement>('input[name="filterSelected"]'))
          .filter((input) => input.checked)
          .map((input) => input.value),
        allActivities: dialog.querySelector<HTMLInputElement>('input[name="filterAllActivities"]')?.checked ?? false,
        combine: dialog.querySelector<HTMLInputElement>('input[name="filterCombine"]:checked')?.value ?? "all",
        applyMode: dialog.querySelector<HTMLInputElement>('input[name="filterApplyMode"]:checked')?.value ?? "replace",
        currentRow: dialog.querySelector<HTMLElement>("tr.is-current")?.dataset.filterId ?? null,
      },
  };
}

/**
 * Validates the builder and counts matching rows without applying anything.
 * Incomplete or inverted criteria are reported instead of silently matching.
 */
function updateFilterPreview(host: HTMLElement, dialog: HTMLDialogElement): void {
  const preview = dialog.querySelector<HTMLElement>("[data-filter-preview]");
  const state = runtimeByHost.get(host)?.state;
  if (!preview || !state) return;
  const criteria = filterCriterionRows(dialog);
  // A blank row is simply not part of the filter yet; it must not turn the
  // preview into a validation error while the user is still filling it in.
  const active = criteria.filter((criterion) => criterion.value.trim() !== ""
    || criterion.highValue?.trim()
    || criterion.operator === "is-empty" || criterion.operator === "is-not-empty");
  if (active.length === 0) {
    preview.textContent = translateWorkspaceUiText(
      state.locale,
      "Preview: choose a parameter and a value to see how many activities match.",
      "پیش‌نمایش: پارامتر و مقدار را انتخاب کنید تا شمار فعالیت‌های مطابق دیده شود.",
    );
    preview.classList.remove("is-invalid");
    return;
  }
  const match = fieldValue(dialog, 'select[name="filterMatch"]') === "any" ? "any" : "all";
  const draft: ActivityFilterDefinition = { id: "preview", name: "preview", match, criteria: active };
  const result = previewActivityFilter(
    state.activities ?? [],
    draft,
    state.wbsNodes ?? [],
    createActivityFilterDateContext(state.activities ?? [], state.dataDate ?? null),
  );
  preview.textContent = formatFilterPreview(result, state.locale);
  preview.classList.toggle("is-invalid", !result.valid);
  preview.dataset.filterPreviewMatched = String(result.matched);
  preview.dataset.filterPreviewValid = result.valid ? "true" : "false";
}

function restoreFilterDialog(dialog: HTMLDialogElement, snapshot: FilterDialogSnapshot): void {
  const set = (selector: string, value: string): void => {
    const element = dialog.querySelector<HTMLInputElement | HTMLSelectElement>(selector);
    if (element && value) element.value = value;
  };
  set('input[name="filterName"]', snapshot.builder.name);
  set('input[name="filterEditingId"]', snapshot.builder.editingId);
  set('select[name="filterScope"]', snapshot.builder.scope);
  set('select[name="filterMatch"]', snapshot.builder.match);
  setFilterCriterionRows(dialog, snapshot.builder.rows.map((row) => ({
    fieldId: row.field as ActivityFilterCriterion["fieldId"],
    operator: row.operator as ActivityFilterCriterion["operator"],
    value: row.value,
    ...(row.operator === "within-range" ? { highValue: row.high } : {}),
  })));
  if (snapshot.list) {
    const all = dialog.querySelector<HTMLInputElement>('input[name="filterAllActivities"]');
    if (all) all.checked = snapshot.list.allActivities;
    const combine = dialog.querySelector<HTMLInputElement>(`input[name="filterCombine"][value="${snapshot.list.combine}"]`);
    if (combine) combine.checked = true;
    const mode = dialog.querySelector<HTMLInputElement>(`input[name="filterApplyMode"][value="${snapshot.list.applyMode}"]`);
    if (mode) mode.checked = true;
    const wanted = new Set(snapshot.list.selected);
    for (const input of dialog.querySelectorAll<HTMLInputElement>('input[name="filterSelected"]')) {
      input.checked = wanted.has(input.value);
    }
    setFilterListEnabled(dialog, !snapshot.list.allActivities);
  }
  const current = snapshot.list
    ? snapshot.list.currentRow
    : dialog.querySelector<HTMLInputElement>('input[name="filterSelected"]:checked')?.value ?? null;
  const row = current
    ? dialog.querySelector<HTMLElement>(`tr[data-filter-id="${current}"]`)
    : null;
  if (row) {
    markCurrentFilterRow(dialog, row);
  } else {
    const hidden = dialog.querySelector<HTMLInputElement>('input[name="filterRowId"]');
    if (hidden) hidden.value = "";
  }
}

function markCurrentFilterRow(dialog: HTMLDialogElement, row: HTMLElement, locale = "en"): void {
  for (const other of dialog.querySelectorAll("tr.is-current")) other.classList.remove("is-current");
  row.classList.add("is-current");
  for (const button of dialog.querySelectorAll<HTMLElement>("[data-filter-row-select]")) {
    const selected = button.closest("tr") === row;
    button.setAttribute("aria-pressed", String(selected));
  }
  const hidden = dialog.querySelector<HTMLInputElement>('input[name="filterRowId"]');
  if (hidden) hidden.value = row.dataset.filterId ?? "";
  syncFilterRowActions(dialog, locale);
}

/**
 * Delete, Cut and Modify act on the highlighted filter. Default filters are
 * read-only in Version 26, so those commands stay disabled with a localized
 * reason instead of silently doing nothing.
 */
function syncFilterRowActions(dialog: HTMLDialogElement, locale: string): void {
  const row = dialog.querySelector<HTMLElement>("tr.is-current");
  const builtin = row?.dataset.filterBuiltin === "true";
  const manage = Boolean(row) && !builtin;
  const reason = row
    ? translateWorkspaceUiText(locale, "Default filters are read-only; select a saved filter first", "فیلترهای پیش‌فرض فقط‌خواندنی‌اند؛ ابتدا یک فیلتر ذخیره‌شده انتخاب کنید")
    : translateWorkspaceUiText(locale, "Select a filter row first", "ابتدا یک ردیف فیلتر انتخاب کنید");
  for (const selector of [
    '[name="filterAction"][value="delete"]',
    "[data-filter-cut]",
    "[data-filter-modify]",
  ]) {
    const button = dialog.querySelector<HTMLButtonElement>(selector);
    if (!button) continue;
    button.disabled = !manage;
    if (manage) button.removeAttribute("title");
    else button.title = reason;
  }
}

/**
 * Read the Report Wizard form the clicked control belongs to. The draft comes
 * from the DOM plus the catalogue the server declared, never from stored state
 * alone, so an in-place edit that did not re-render still reaches the host.
 */
function readWizardFormFrom(from: Element, state: DesktopShellState): ReportWizardDraft {
  const dialog = from.closest<HTMLDialogElement>('dialog[data-desktop-dialog="report-wizard"]');
  const form = dialog?.querySelector<HTMLFormElement>('form[data-dialog-form="report-wizard"]');
  const wizard = state.reportWizard ?? null;
  if (!form) return wizard?.draft ?? defaultReportWizardDraft();
  return readReportWizardForm(new FormData(form), wizard?.draft ?? defaultReportWizardDraft(), wizard?.catalogue ?? null);
}

function readGroupsFormFrom(from: Element, state: DesktopShellState): ReportGroupsDraft {
  const dialog = from.closest<HTMLDialogElement>('dialog[data-desktop-dialog="report-groups"]');
  const form = dialog?.querySelector<HTMLFormElement>('form[data-dialog-form="report-groups"]');
  const groups = state.reportGroups ?? null;
  if (!form) return groups?.draft ?? defaultReportGroupsDraft();
  return readReportGroupsForm(new FormData(form), groups?.draft ?? defaultReportGroupsDraft());
}

function readBatchesFormFrom(from: Element, state: DesktopShellState): ReportBatchesDraft {
  const dialog = from.closest<HTMLDialogElement>('dialog[data-desktop-dialog="report-batches"]');
  const form = dialog?.querySelector<HTMLFormElement>('form[data-dialog-form="report-batches"]');
  const batches = state.reportBatches ?? null;
  if (!form) return batches?.draft ?? defaultReportBatchesDraft();
  return readReportBatchesForm(new FormData(form), batches?.draft ?? defaultReportBatchesDraft());
}

function openDialog(
  host: HTMLElement,
  name: DesktopDialogName,
  options: { notify?: boolean } = {},
): void {
  if (!host.querySelector(`[data-desktop-dialog="${name}"]`)) return;
  closeMenus(host);
  // The host owns every server read a dialog needs (the Report Wizard cannot
  // render a subject list it has not fetched), so opening is reported before the
  // dialog is shown. The shell itself never fetches.
  //
  // A re-render that only has to put the same dialog back on screen passes
  // notify: false. Without that boundary the wizard's own reopen would report an
  // open, the host would reload the catalogue, and the reload would reopen -
  // recursing until the page stops responding.
  if (options.notify !== false) {
    runtimeByHost.get(host)?.handlers.onDialogOpen?.(name);
  }
  // The handler may re-render the shell, and a render replaces every dialog node
  // it held. Showing the node looked up before the handler ran would throw
  // "The element is not in a Document", so the dialog is resolved again here.
  const dialog = host.querySelector<HTMLDialogElement>(`[data-desktop-dialog="${name}"]`);
  if (!dialog) return;
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
  // The preferences dialog previews its Examples and Samples live, so it has to
  // be rendered from the current controls the moment it opens.
  if (name === "user-preferences") syncPreferenceSamples(dialog);
  // The chart box grid is the same case one step further on: every list action re-renders the
  // dialog under the same control names, and the browser hands the new inputs the values the user
  // last typed rather than the ones this render declared. The dialog is shown from its own markup.
  if (name === "chart-box-template") syncChartBoxInputs(dialog);
  // Page Setup reads its own numbers off the controls that are on screen: the paper Width/Height
  // and the margin sample are displays (Help pages.txt:33782-33783, :33109), and after a document
  // reload the browser can hand the selects back holding something other than what this render
  // declared, so the displays are recomputed from the live form rather than from stored state.
  if (name === "page-setup") syncPageSetupReadouts(dialog);
}

/** Opens a layout dialog from another region (for example the Gantt command bar). */
export function openDesktopDialog(
  host: HTMLElement,
  name: DesktopDialogName,
  options: { notify?: boolean } = {},
): void {
  openDialog(host, name, options);
}

/**
 * Help pp.85-86 and 462-463: F1 opens the topic for the currently active
 * window, so the answer follows the window instead of always being the
 * shortcut list. Windows with no traceability topic fall back to that list.
 */
export function contextHelpTopic(activeWindow: WorkspaceMenuKey): CommandHelp | null {
  return windowHelp(activeWindow);
}

export const ONLINE_HELP_DEFAULT: OnlineHelpPreference = Object.freeze({
  url: ONLINE_HELP_ORACLE_URL,
  enabled: true,
  f1Online: false,
});

function effectiveOnlineHelp(state: DesktopShellState): OnlineHelpPreference {
  return state.onlineHelp ?? ONLINE_HELP_DEFAULT;
}

export function localHelpHref(locale: string): string {
  return locale && locale !== "en" ? `/${locale}/documentation/` : "/documentation/";
}

function isOracleDefaultOnlineHelpUrl(url: string): boolean {
  const strip = (value: string) => value.trim().replace(/\/+$/, "").toLowerCase();
  return strip(url) === strip(ONLINE_HELP_ORACLE_URL);
}

/**
 * Where Help > Online Help (Alt-H, O / Ctrl+Alt+F1) goes, or null when the administrator
 * blanked the Admin Preferences Online Help URL (Help ch.14 printed p.108 disables the option
 * for all users in that state). A custom stored URL launches exactly as stored; the printed
 * default Oracle URL opens the active window's official P6 V26 topic inside that hosted help,
 * which is the "topic reflects the currently active window" sentence of ch.2.
 */
export function onlineHelpTarget(state: DesktopShellState): string | null {
  const pref = effectiveOnlineHelp(state);
  const url = pref.url.trim();
  if (!pref.enabled || url.length === 0) return null;
  if (isOracleDefaultOnlineHelpUrl(url)) {
    const topic = contextHelpTopic(state.activeWindow)?.topic;
    if (topic) return topic.url;
  }
  return url;
}

/**
 * Where F1 / context-sensitive help goes (Help ch.14 printed p.108): by default local help
 * launches; when the administrator marks "Always launch Online Help for the F1 shortcut key
 * and context-sensitive help option" and an Online Help URL exists, the Online Help target
 * launches instead. A blank URL keeps local help.
 */
export function contextHelpDestination(state: DesktopShellState): string {
  const pref = effectiveOnlineHelp(state);
  if (pref.enabled && pref.f1Online) {
    const target = onlineHelpTarget(state);
    if (target !== null) return target;
  }
  return localHelpHref(state.locale);
}

function openOnlineHelp(host: HTMLElement, state: DesktopShellState): void {
  void host;
  const target = onlineHelpTarget(state);
  if (target === null) return;
  window.open(target, "_blank", "noopener,noreferrer");
}

function openContextHelp(host: HTMLElement, state: DesktopShellState): void {
  void host;
  window.open(contextHelpDestination(state), "_blank", "noopener,noreferrer");
}

function dialogNameForCommand(command: string): DesktopDialogName | null {
  switch (command) {
    case "dialog.filters": return "filters";
    case "dialog.group-sort": return "group-sort";
    case "dialog.timescale": return "timescale";
    case "dialog.bars": return "bars";
    case "dialog.font-row": return "font-row";
    case "dialog.user-preferences": return "user-preferences";
    case "dialog.page-setup": return "page-setup";
    case "dialog.chart-box-template": return "chart-box-template";
    case "dialog.check-schedule": return "check-schedule";
    case "dialog.report-wizard": return "report-wizard";
    case "dialog.report-groups": return "report-groups";
    case "dialog.report-batches": return "report-batches";
    // CB-36: Help's two Dictionaries rows each open their own window over the same
    // stored dictionary, addressed by subject area. ADM-004p adds the third: the same
    // dictionary addressed by scope, so the rows it lists are the tenant's.
    case "dialog.resource-codes": return "resource-codes";
    case "dialog.project-codes": return "project-codes";
    case "dialog.global-codes": return "global-codes";
    case "dialog.level-resources": return "level-resources";
    case "dialog.monitor-thresholds": return "monitor-thresholds";
    // Tools > Summarize's bare row (Alt-T, Z, and the toolbar icon) opens the
    // dialog. Help's two fly-out children deliberately fall through to
    // handlers.onCommand instead: they address the same dialog with a different
    // project set, and that scope is host state chosen before the catalogue is
    // read, so mapping them to a second dialog name would be a fiction.
    case "dialog.summarize": return "summarize";
    case "dialog.publish-announcement": return "publish-announcement";
    case "dialog.publish-activity-layouts": return "publish-activity-layouts";
    case "dialog.publish-tracking-layouts": return "publish-tracking-layouts";
    case "dialog.select-portfolio": return "select-portfolio";
    default: return null;
  }
}

function commandForTarget(target: HTMLElement): { command?: string; window?: string } {
  const command = target.closest<HTMLElement>("[data-desktop-command]")?.dataset.desktopCommand;
  const windowKey = target.closest<HTMLElement>("[data-desktop-window]")?.dataset.desktopWindow;
  return { command, window: windowKey };
}

/**
 * Run one menu row's target: its dialog, window or command, in that order.
 *
 * Extracted from the click router so the hot-key path can use the very same
 * activation. Help's menu rows are reached three ways - pointer, the toolbar
 * icon and the Alt chord - and those routes must not be able to disagree about
 * what a row does. A row that is both a fly-out and a command (Tools > Summarize
 * in pages.txt:2179-2181) needs exactly that single route: the chord runs the
 * row's own dialog while the pointer still opens its children.
 */
function runDesktopCommand(host: HTMLElement, runtime: ShellRuntime, target: HTMLElement): void {
  if (target.hasAttribute("disabled")) return;
  const { command, window: windowKey } = commandForTarget(target);
  closeMenus(host);
  if (command === "help.context") { openContextHelp(host, runtime.state); return; }
  if (command === "help.online") { openOnlineHelp(host, runtime.state); return; }
  if (command === "help.shortcuts") { openDialog(host, "shortcuts"); return; }
  if (command === "help.about") { openDialog(host, "about"); return; }
  const dialogName = command ? dialogNameForCommand(command) : null;
  if (dialogName) { openDialog(host, dialogName); return; }
  if (windowKey) { runtime.handlers.onWindowOpen(windowKey as WorkspaceMenuKey); return; }
  if (command) runtime.handlers.onCommand(command as DesktopCommand);
}

/**
 * Help's third fly-out letter, read from the open Summarize dialog.
 *
 * Alt-T, Z opens Tools > Summarize and Alt-T, Z, O / Alt-T, Z, A are its Open
 * Projects and All Projects choices (pages.txt:2179-2181). The dialog is modal,
 * so the menus are already closed when the third letter arrives; the two scope
 * controls carry their fly-out letters in `data-summarize-scope-key`, and the
 * letter resolves to the scoped command the row itself carries. A bare letter is
 * only claimed when it names one of those controls and the focus is not a field
 * the user is typing in, so nothing else about a modal dialog changes.
 */
function summarizeScopeLetterCommand(host: HTMLElement, event: KeyboardEvent): DesktopCommand | null {
  const key = event.key;
  if (key.length !== 1 || !/\S/.test(key)) return null;
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return null;
  const dialog = host.querySelector<HTMLElement>('dialog[data-desktop-dialog="summarize"]');
  if (!dialog || !dialog.hasAttribute("open")) return null;
  const letter = key.toLowerCase();
  const control = dialog.querySelector<HTMLElement>(`[data-summarize-scope-key="${letter}"]`);
  const scope = control?.dataset.summarizeScope;
  if (!summarizeScopeIsKnown(scope)) return null;
  const focused = event.target as HTMLElement | null;
  const typing = focused?.closest?.(
    "input[type=text], input[type=number], input[type=search], input:not([type]), textarea, select, [contenteditable=true]",
  );
  if (typing) return null;
  return `dialog.summarize.${scope}` as DesktopCommand;
}

/** The scope half of the contract, checked against the parsed vocabulary. */
function summarizeScopeIsKnown(scope: string | undefined): scope is SummarizeScope {
  return scope === "open_projects" || scope === "all_projects";
}

function isFullscreen(): boolean {
  return typeof document !== "undefined" && Boolean(document.fullscreenElement);
}

function activeLocale(): string {
  return typeof document !== "undefined" ? document.documentElement.lang || "en" : "en";
}

function localizedFullscreenLabel(fullscreen: boolean): string {
  const locale = activeLocale();
  return fullscreen
    ? translateWorkspaceUiText(locale, "Return to Main View", "بازگشت به نمای اصلی")
    : translateWorkspaceUiText(locale, "Full Screen", "تمام‌صفحه");
}

export function syncFullscreenControls(): void {
  if (typeof document === "undefined") return;
  const locale = activeLocale();
  const fullscreen = isFullscreen();
  const label = localizedFullscreenLabel(fullscreen);
  const title = fullscreen
    ? translateWorkspaceUiText(locale, "Return to the main workspace view", "بازگشت به نمای اصلی محیط کار")
    : translateWorkspaceUiText(locale, "Enter full screen", "ورود به تمام‌صفحه");
  document.querySelectorAll<HTMLElement>("[data-fullscreen-toggle]").forEach((button) => {
    button.setAttribute("title", title);
    button.setAttribute("aria-label", title);
    button.setAttribute("aria-pressed", fullscreen ? "true" : "false");
    const text = button.querySelector<HTMLElement>(".cp-toolbar-label");
    if (text) text.textContent = label;
    const icon = button.querySelector("svg");
    if (icon) icon.outerHTML = workspaceIcon(fullscreen ? "exitfullscreen" : "fullscreen");
  });
}

function toggleFullscreen(): void {
  if (typeof document === "undefined") return;
  if (isFullscreen()) {
    void document.exitFullscreen?.().catch(() => undefined);
    return;
  }
  const request = document.documentElement.requestFullscreen?.();
  if (request && typeof request.catch === "function") request.catch(() => undefined);
}

let fullscreenBound = false;
function bindFullscreen(): void {
  if (fullscreenBound || typeof document === "undefined") return;
  fullscreenBound = true;
  document.addEventListener("fullscreenchange", syncFullscreenControls);
}

/**
 * Counts the event dispatches a person caused. Dialog buttons notify their host synchronously from
 * the handler, so the render that handler queues lands inside the marked dispatch; a background read
 * resolves in a later task and is not marked. The microtask runs when the dispatch's stack empties,
 * which is after every synchronous handler of that event has finished.
 */
let userDrivenDispatches = 0;
let userDrivenMarksBound = false;
const USER_DRIVEN_EVENT_TYPES = ["pointerdown", "mousedown", "click", "change", "input", "keydown", "submit", "drop"];

function markUserDrivenDispatch(): void {
  userDrivenDispatches += 1;
  queueMicrotask(() => {
    userDrivenDispatches -= 1;
  });
}

function bindUserDrivenMarks(): void {
  if (userDrivenMarksBound || typeof document === "undefined") return;
  userDrivenMarksBound = true;
  for (const type of USER_DRIVEN_EVENT_TYPES) document.addEventListener(type, markUserDrivenDispatch, true);
  document.addEventListener("pointerdown", (event) => {
    if (carriedDialogOf(event.target)) pressesInCarriedDialog += 1;
  }, true);
  document.addEventListener("pointerup", releaseCarriedDialogPress, true);
  document.addEventListener("pointercancel", releaseCarriedDialogPress, true);
}

/**
 * Dialogs whose content survives a render the person did not cause. Page Setup is the one: its fields
 * exist only in the DOM, so a rebuild from the register dropped the visible tab and any number being
 * typed. A render caused by the dialog's own button is not carried, because that one has to show the
 * values just applied.
 */
const DIALOGS_CARRIED_ACROSS_RENDERS = new Set(["page-setup"]);

/**
 * Presses held inside a carried dialog, and the renders that arrived while one was down. A mouse-down
 * node that is taken out of the document before the release strands the gesture: the witness sees
 * pointer-down, mouse-down, pointer-up and mouse-up all on the right control and no click at all. So
 * a repaint that would move that subtree waits for the gesture to end and lands one task later, after
 * the click has been dispatched.
 */
let pressesInCarriedDialog = 0;
const pendingShellRenders = new WeakMap<HTMLElement, { state: DesktopShellState; handlers: DesktopShellHandlers }>();
const pendingShellHosts = new Set<HTMLElement>();
const shellRenderCounts = new WeakMap<HTMLElement, { deferred: number; flushed: number; superseded: number }>();

/**
 * The park is a decision the shell makes and nobody can see from the outside: the page simply does not
 * change. It is reported on the host so a person (and the witness) can tell "nothing needed repainting"
 * from "a repaint was held back", and each held repaint is then marked with the way it was resolved -
 * replayed by the release, or overtaken by a newer render.
 */
function noteShellRender(host: HTMLElement, kind: "deferred" | "flushed" | "superseded"): void {
  const counts = shellRenderCounts.get(host) ?? { deferred: 0, flushed: 0, superseded: 0 };
  counts[kind] += 1;
  shellRenderCounts.set(host, counts);
  if (!host.dataset) return;
  host.dataset.desktopDeferredRenders = String(counts.deferred);
  host.dataset.desktopFlushedRenders = String(counts.flushed);
  host.dataset.desktopSupersededRenders = String(counts.superseded);
}

function flushPendingShellRenders(): void {
  for (const host of [...pendingShellHosts]) {
    pendingShellHosts.delete(host);
    const pending = pendingShellRenders.get(host);
    if (!pending || !host.isConnected) continue;
    noteShellRender(host, "flushed");
    renderDesktopShell(host, pending.state, pending.handlers);
  }
}

function releaseCarriedDialogPress(): void {
  if (pressesInCarriedDialog <= 0) return;
  pressesInCarriedDialog -= 1;
  // After the click this release produces, not during it.
  setTimeout(flushPendingShellRenders, 0);
}

function carriedDialogOf(node: EventTarget | null): boolean {
  if (!(node instanceof Element)) return false;
  const dialog = node.closest<HTMLDialogElement>("dialog[data-desktop-dialog]");
  return Boolean(dialog && dialog.open && DIALOGS_CARRIED_ACROSS_RENDERS.has(dialog.dataset.desktopDialog ?? ""));
}

/**
 * Shell keyboard handling is registered on `document`, not on the host element.
 * A click on a non-focusable row or the workspace background leaves focus on
 * `document.body`, so host-scoped listeners silently dropped Alt+mnemonic,
 * function keys and command chords until the user tabbed into a control.
 */
function bindShellKeydown(host: HTMLElement, listener: (event: KeyboardEvent) => void): void {
  host.addEventListener("keydown", listener);
  if (typeof document === "undefined") return;
  document.addEventListener("keydown", (event) => {
    if (!host.isConnected || !runtimeByHost.has(host)) return;
    // Keys that bubble through the shell were already handled by the host
    // listener; only a target outside it (body, page chrome) needs this path.
    const target = event.target as Node | null;
    if (target && typeof target === "object" && host.contains(target as Node)) return;
    listener(event);
  });
}

/**
 * The control names whose change repaints the User Preferences dialog's live displays.
 *
 * `formats.*` was the only name here when the repaint existed for the Time Units, Dates and Currency
 * tabs alone. ADM-004o added a second live region to the same dialog - the E-mail panel disables and
 * clears the server fields under a protocol that names none, moves the port's placeholder with
 * Security, and prints what OK would store - and `syncUserPreferencePanels` says so in its own words:
 * those are rules the reference states, not a courtesy. A rule that only holds until the first keystroke
 * is a stale claim about what the dialog will accept, so the mail and application controls belong on the
 * same list; the repaint reads the form as it stands and writes nothing, so widening it cannot store a
 * half-typed profile.
 *
 * Exported so `workspace-preference-live-wiring.test.ts` can ask it about the names the dialog really
 * renders, instead of restating them here.
 */
const PREFERENCE_LIVE_PREFIXES = ["formats.", "userPrefs."] as const;

export function repaintsPreferenceDisplays(name: string): boolean {
  return PREFERENCE_LIVE_PREFIXES.some((prefix) => name.startsWith(prefix));
}

function bindHost(host: HTMLElement): void {
  if (boundHosts.has(host)) return;
  boundHosts.add(host);
  bindFullscreen();
  bindUserDrivenMarks();
  host.addEventListener("click", (event) => {
    const target = event.target as HTMLElement | null;
    if (!target || typeof target.closest !== "function") return;
    const runtime = runtimeByHost.get(host);
    if (!runtime) return;

    // Shortcut rebinding: Change starts a key capture, Reset removes one
    // override, Reset all clears the user's deviations. The shell only reports
    // the next catalogue; persistence belongs to the workspace, not this dialog.
    const changeShortcut = target.closest<HTMLElement>("[data-shortcut-change]");
    if (changeShortcut?.dataset.shortcutChange) {
      beginShortcutCapture(host, runtime.state.locale, changeShortcut.dataset.shortcutChange);
      return;
    }
    const resetShortcut = target.closest<HTMLElement>("[data-shortcut-reset]");
    if (resetShortcut?.dataset.shortcutReset) {
      const overrides = runtime.state.shortcutOverrides ?? {};
      runtime.handlers.onShortcutOverridesChange?.(withoutShortcutOverride(overrides, resetShortcut.dataset.shortcutReset));
      return;
    }
    if (target.closest<HTMLElement>("[data-shortcut-reset-all]")) {
      runtime.handlers.onShortcutOverridesChange?.({});
      return;
    }

    // Layout commands kept for the legacy command ribbon and keyboard paths:
    // they must open their owning dialog instead of leaving the workspace.
    const shellCommand = target.closest<HTMLElement>("[data-shell-command]");
    if (shellCommand) {
      if (shellCommand.hasAttribute("disabled")) return;
      const commands: Record<string, DesktopCommand> = {
        Columns: "view.fields",
        "Filter By": "dialog.filters",
        "Group and Sort By": "dialog.group-sort",
        Timescale: "dialog.timescale",
        Bars: "dialog.bars",
        "Bar Chart Options": "dialog.bars",
        "Table Font and Row": "dialog.font-row",
        // Help v26 pages.txt:7180 spells the same path in words: "choose View, Chart Box
        // Template, then an information type".
        "Chart Box Template": "dialog.chart-box-template",
        "User Preferences": "dialog.user-preferences",
        "Line Numbers": "view.line-numbers",
      };
      const command = commands[shellCommand.dataset.shellCommand ?? ""];
      host.querySelectorAll<HTMLDetailsElement>(".cubi-command-menubar details[open]").forEach((item) => item.removeAttribute("open"));
      const dialogName = command ? dialogNameForCommand(command) : null;
      if (dialogName) openDialog(host, dialogName);
      else if (command) runtime.handlers.onCommand(command);
      return;
    }

    const home = target.closest<HTMLElement>("[data-workspace-home]");
    if (home) {
      closeMenus(host);
      runtime.handlers.onHome?.();
      return;
    }

    const overflowToggle = target.closest<HTMLElement>("[data-toolbar-overflow]");
    if (overflowToggle) {
      const popup = host.querySelector<HTMLElement>("[data-toolbar-overflow-popup]");
      if (popup) {
        const open = popup.hidden;
        popup.hidden = !open;
        overflowToggle.setAttribute("aria-expanded", open ? "true" : "false");
      }
      return;
    }
    const fullscreen = target.closest<HTMLElement>("[data-fullscreen-toggle]");
    if (fullscreen) {
      toggleFullscreen();
      return;
    }

    const filterDialog = target.closest<HTMLDialogElement>('dialog[data-desktop-dialog="filters"]');
    const filterNew = target.closest<HTMLElement>("[data-filter-new]");
    if (filterNew && filterDialog) {
      // Version 26: New starts a global filter; the list selection is unchanged.
      resetFilterEditor(filterDialog, "global");
      filterDialog.querySelector<HTMLInputElement>('input[name="filterName"]')?.focus();
      return;
    }
    const filterRowAdd = target.closest<HTMLElement>("[data-filter-row-add]");
    if (filterRowAdd && filterDialog) {
      const row = addFilterCriterion(filterDialog);
      row?.querySelector<HTMLSelectElement>('select[name^="filter.field."]')?.focus();
      updateFilterPreview(host, filterDialog);
      return;
    }
    const filterRowRemove = target.closest<HTMLElement>("[data-filter-row-remove]");
    if (filterRowRemove && filterDialog) {
      const row = filterRowRemove.closest<HTMLElement>(".cp-filter-row");
      if (row) removeFilterCriterion(row);
      updateFilterPreview(host, filterDialog);
      return;
    }
    const filterRowMove = target.closest<HTMLElement>("[data-filter-row-move]");
    if (filterRowMove && filterDialog) {
      const row = filterRowMove.closest<HTMLElement>(".cp-filter-row");
      if (row) moveFilterCriterion(row, filterRowMove.dataset.filterRowMove === "down" ? "down" : "up");
      updateFilterPreview(host, filterDialog);
      return;
    }
    const filterRowSelect = target.closest<HTMLElement>("[data-filter-row-select]");
    if (filterRowSelect && filterDialog) {
      const row = filterRowSelect.closest<HTMLElement>("tr[data-filter-id]");
      if (row) markCurrentFilterRow(filterDialog, row, runtime.state.locale);
      return;
    }
    const filterClear = target.closest<HTMLElement>("[data-filter-clear]");
    if (filterClear && filterDialog) {
      const scope = filterDialog.querySelector<HTMLSelectElement>('select[name="filterScope"]')?.value;
      resetFilterEditor(filterDialog, scope === "global" || scope === "user" ? scope : "layout");
      updateFilterPreview(host, filterDialog);
      filterDialog.querySelector<HTMLInputElement>('input[name="filterName"]')?.focus();
      return;
    }
    const filterOptimize = target.closest<HTMLElement>("[data-filter-optimize]");
    if (filterOptimize && filterDialog) {
      const match = filterDialog.querySelector<HTMLSelectElement>('select[name="filterMatch"]')?.value === "any" ? "any" : "all";
      const result = optimizeActivityFilterCriteria(filterCriterionRows(filterDialog), match);
      const status = filterDialog.querySelector<HTMLElement>("[data-filter-optimize-status]");
      if (result.removed > 0) {
        setFilterCriterionRows(filterDialog, result.criteria);
        renumberFilterRows(filterDialog);
      }
      if (status) {
        status.textContent = result.removed > 0
          ? translateWorkspaceUiText(runtime.state.locale, `Removed ${result.removed} redundant criteria.`, `${result.removed} معیار تکراری حذف شد.`)
          : translateWorkspaceUiText(runtime.state.locale, "No redundant criteria found.", "معیار تکراری پیدا نشد.");
      }
      updateFilterPreview(host, filterDialog);
      return;
    }
    const filterModify = target.closest<HTMLElement>("[data-filter-modify]");
    if (filterModify && filterDialog) {
      const currentRow = filterDialog.querySelector<HTMLElement>("tr.is-current");
      const checked = filterDialog.querySelector<HTMLInputElement>('input[name="filterSelected"]:checked');
      const filters = (runtime.state.presentation ?? DEFAULT_PRESENTATION).filters;
      const filter = findActivityFilter(filters, currentRow?.dataset.filterId ?? checked?.value);
      // Default filters ship read-only, exactly as the Help says.
      if (filter && !filter.builtin) {
        loadFilterEditor(filterDialog, filter);
        filterDialog.querySelector<HTMLInputElement>('input[name="filterName"]')?.focus();
      } else {
        filterModify.setAttribute("title", translateWorkspaceUiText(runtime.state.locale, "Select a saved global or layout filter to modify.", "برای ویرایش، یک فیلتر سراسری یا چیدمان ذخیره‌شده را انتخاب کنید."));
      }
      return;
    }
    const filterSort = target.closest<HTMLElement>("[data-filter-sort]");
    if (filterSort && filterDialog) {
      const column = filterSort.dataset.filterSort === "select" ? "select" : "name";
      const descending = filterSort.dataset.filterSortDirection === "desc";
      filterSort.dataset.filterSortDirection = descending ? "asc" : "desc";
      sortFilterList(filterDialog, column, descending);
      return;
    }

    const cancel = target.closest<HTMLElement>("[data-dialog-cancel]");
    if (cancel) {
      cancel.closest<HTMLDialogElement>("dialog")?.close();
      return;
    }
    const reset = target.closest<HTMLElement>("[data-dialog-default]");
    if (reset) {
      const resetDialog = reset.closest<HTMLDialogElement>("dialog");
      const resetName = resetDialog?.dataset.desktopDialog;
      // Help p.34: Default in Check Schedule returns every check to its shipped
      // value. It must not fall through to the layout defaults.
      if (resetName === "check-schedule") {
        resetDialog?.close();
        runtime.handlers.onScheduleCheck?.("default", {
          settings: defaultScheduleCheckSettings(),
          tab: runtime.state.scheduleCheck?.tab ?? "relationships",
          copyFromProjectId: "",
          reportFileName: "",
          overwrite: false,
        });
        return;
      }
      // Help p.111: Default in Page Setup "Click to use the default values" - the shipped paper,
      // margins and scaling, and the Page tab the dialog opens on.
      if (resetName === "page-setup") {
        resetDialog?.close();
        runtime.handlers.onPageSetup?.({
          ...DEFAULT_PAGE_SETUP,
          margins: { ...DEFAULT_PAGE_SETUP.margins },
          scaling: { ...DEFAULT_PAGE_SETUP.scaling },
        }, "page", true);
        return;
      }
      resetDialog?.close();
      runtime.handlers.onLayoutOptions?.(defaultLayoutPatch());
      return;
    }
    const help = target.closest<HTMLElement>("[data-dialog-help]");
    if (help) {
      help.closest<HTMLDialogElement>("dialog")?.close();
      openDialog(host, "shortcuts");
      return;
    }

    // Check Schedule tabs (Help p.34): switching a tab is display only, so the
    // sheet's values are untouched and the hidden tab field follows the strip.
    const checkTab = target.closest<HTMLElement>("[data-schedule-check-tab]");
    if (checkTab) {
      const checkDialog = checkTab.closest<HTMLDialogElement>('dialog[data-desktop-dialog="check-schedule"]');
      const tabName = checkTab.dataset.scheduleCheckTab;
      if (checkDialog && isScheduleCheckTab(tabName)) syncScheduleCheckTab(checkDialog, tabName);
      return;
    }

    // Page Setup tabs (Help p.111, pages.txt:33748-33753): like Check Schedule, a tab switch is
    // display only. The read-outs are re-synced after the switch because the Margins tab holds the
    // sample, and a sample that was computed while its panel was hidden still has to match the
    // numbers the Page tab left in the form.
    const pageSetupTabButton = target.closest<HTMLElement>("[data-page-setup-tab]");
    if (pageSetupTabButton) {
      const pageDialog = pageSetupTabButton.closest<HTMLDialogElement>('dialog[data-desktop-dialog="page-setup"]');
      const tabName = pageSetupTabButton.dataset.pageSetupTab;
      if (pageDialog && isPageSetupTab(tabName)) {
        syncPageSetupTab(pageDialog, tabName);
        syncPageSetupReadouts(pageDialog);
      }
      return;
    }

    // Edit > User Preferences > Password tab, Help's step 3 ("Click Password",
    // printed page 83 of 93): the click is what makes the three entries usable, and
    // it is the moment the dialog asks the server which rule it will apply. This is
    // a display move and a read; no credential is written from here.
    const passwordReveal = target.closest<HTMLElement>("[data-account-password-reveal]");
    if (passwordReveal) {
      const preferenceDialog = passwordReveal.closest<HTMLDialogElement>('dialog[data-desktop-dialog="user-preferences"]');
      const panel = preferenceDialog ? findAccountPasswordPanel(preferenceDialog) : null;
      if (panel) revealAccountPasswordFields(panel);
      runtime.handlers.onAccountPasswordReveal?.();
      return;
    }

    // Report Wizard (Help p.16 Alt-T, W): step tabs and Back/Next are display
    // moves over the same draft, and the field-list buttons edit the ordered
    // column list. All three read the form first so a typed title or a changed
    // subject survives the re-render instead of reverting to stored state.
    const wizardStep = target.closest<HTMLElement>("[data-report-wizard-step]");
    if (wizardStep) {
      const name = wizardStep.dataset.reportWizardStep;
      if (isReportWizardStep(name)) {
        syncReportWizardStep(wizardStep.closest<HTMLDialogElement>('dialog[data-desktop-dialog="report-wizard"]'), name);
        runtime.handlers.onReportWizard?.("step", { step: name, draft: readWizardFormFrom(wizardStep, runtime.state) });
      }
      return;
    }
    const wizardGoto = target.closest<HTMLElement>("[data-report-wizard-goto]");
    if (wizardGoto) {
      const order = REPORT_WIZARD_STEPS.map((entry) => entry.id);
      const dialog = wizardGoto.closest<HTMLDialogElement>('dialog[data-desktop-dialog="report-wizard"]');
      const current = dialog?.querySelector<HTMLInputElement>('input[name="reportWizardStep"]')?.value;
      const index = order.indexOf(isReportWizardStep(current) ? current : "subject");
      const next = wizardGoto.dataset.reportWizardGoto === "prev" ? index - 1 : index + 1;
      const step = order[next];
      if (step) {
        syncReportWizardStep(dialog, step);
        runtime.handlers.onReportWizard?.("step", { step, draft: readWizardFormFrom(wizardGoto, runtime.state) });
      }
      return;
    }
    const wizardEdit = target.closest<HTMLElement>("[data-report-wizard-edit]");
    if (wizardEdit) {
      const kind = wizardEdit.dataset.reportWizardEdit;
      const column = wizardEdit.dataset.reportWizardColumn ?? "";
      const editAction =
        kind === "add" || kind === "remove" || kind === "up" || kind === "down" ? `column-${kind}` : kind === "all" || kind === "none" ? `column-${kind}` : null;
      if (editAction) {
        runtime.handlers.onReportWizard?.(editAction as ReportWizardAction, {
          column,
          draft: readWizardFormFrom(wizardEdit, runtime.state),
        });
      }
      return;
    }
    // Report Groups row actions: rename prefills the editor from the stored
    // record; move and delete carry the group id through to the host.
    const groupRename = target.closest<HTMLElement>("[data-report-group-edit]");
    if (groupRename?.dataset.reportGroupEdit) {
      const groupId = groupRename.dataset.reportGroupEdit;
      const stored = runtime.state.reportGroups?.groups.find((item) => item.groupId === groupId);
      runtime.handlers.onReportGroups?.("rename", {
        groupId,
        name: stored?.name ?? "",
        parentId: stored?.parentId ?? "",
        position: stored?.position ?? 0,
        editing: groupId,
      });
      return;
    }
    const groupCancel = target.closest<HTMLElement>("[data-report-group-cancel-edit]");
    if (groupCancel) {
      const draft = readGroupsFormFrom(groupCancel, runtime.state);
      runtime.handlers.onReportGroups?.("cancel-edit", { ...draft, editing: "" });
      return;
    }
    const groupMove = target.closest<HTMLElement>("[data-report-group-move]");
    if (groupMove?.dataset.reportGroupMove) {
      const direction: ReportGroupsAction = groupMove.dataset.direction === "down" ? "move-down" : "move-up";
      runtime.handlers.onReportGroups?.(
        direction,
        readGroupsFormFrom(groupMove, runtime.state),
        groupMove.dataset.reportGroupMove,
      );
      return;
    }
    const groupDelete = target.closest<HTMLElement>("[data-report-group-delete]");
    if (groupDelete?.dataset.reportGroupDelete) {
      runtime.handlers.onReportGroups?.(
        "delete",
        readGroupsFormFrom(groupDelete, runtime.state),
        groupDelete.dataset.reportGroupDelete,
      );
      return;
    }
    // Leveling Priorities editor: add reads the dialog's own vocabulary and
    // sort-order selects, remove/move carry the row index. Nothing is invented
    // outside the rendered controls.
    const lrAdd = target.closest<HTMLElement>("[data-lr-priority-add]");
    if (lrAdd) {
      const form = lrAdd.closest("form");
      const field = form?.querySelector<HTMLSelectElement>("[data-lr-priority-select]");
      const order = form?.querySelector<HTMLSelectElement>("[data-lr-priority-order]");
      runtime.handlers.onLevelResources?.("priority-add", {
        fieldName: field?.value ?? "",
        sortOrder: order?.value ?? "ASCENDING",
      });
      return;
    }
    const lrMove = target.closest<HTMLElement>("[data-lr-priority-move]");
    if (lrMove && typeof lrMove.dataset.lrPriorityMove === "string" && lrMove.dataset.lrPriorityMove !== "") {
      runtime.handlers.onLevelResources?.("priority-move", {
        index: Number(lrMove.dataset.lrPriorityMove),
        direction: lrMove.dataset.direction === "down" ? "down" : "up",
      });
      return;
    }
    const lrRemove = target.closest<HTMLElement>("[data-lr-priority-remove]");
    if (lrRemove && typeof lrRemove.dataset.lrPriorityRemove === "string" && lrRemove.dataset.lrPriorityRemove !== "") {
      runtime.handlers.onLevelResources?.("priority-remove", {
        index: Number(lrRemove.dataset.lrPriorityRemove),
      });
      return;
    }
    // Batch Reports row and member actions; member add/remove edit the ordered
    // draft list in place, the rest act on a stored batch id.
    const batchEdit = target.closest<HTMLElement>("[data-report-batch-edit]");
    if (batchEdit?.dataset.reportBatchEdit) {
      const batchId = batchEdit.dataset.reportBatchEdit;
      const stored = runtime.state.reportBatches?.batches.find((item) => item.batchId === batchId);
      runtime.handlers.onReportBatches?.("rename", {
        batchId,
        name: stored?.name ?? "",
        reportIds: stored?.reportIds ?? [],
        editing: batchId,
      });
      return;
    }
    const batchRun = target.closest<HTMLElement>("[data-report-batch-run]");
    if (batchRun?.dataset.reportBatchRun) {
      runtime.handlers.onReportBatches?.(
        "run",
        readBatchesFormFrom(batchRun, runtime.state),
        batchRun.dataset.reportBatchRun,
      );
      return;
    }
    const batchDelete = target.closest<HTMLElement>("[data-report-batch-delete]");
    if (batchDelete?.dataset.reportBatchDelete) {
      runtime.handlers.onReportBatches?.(
        "delete",
        readBatchesFormFrom(batchDelete, runtime.state),
        batchDelete.dataset.reportBatchDelete,
      );
      return;
    }
    const batchCancel = target.closest<HTMLElement>("[data-report-batch-cancel-edit]");
    if (batchCancel) {
      const draft = readBatchesFormFrom(batchCancel, runtime.state);
      runtime.handlers.onReportBatches?.("cancel-edit", { ...draft, editing: "" });
      return;
    }
    const memberAdd = target.closest<HTMLElement>("[data-report-batch-member-add]");
    if (memberAdd?.dataset.reportBatchMemberAdd) {
      const draft = readBatchesFormFrom(memberAdd, runtime.state);
      runtime.handlers.onReportBatches?.("member-add", {
        ...draft,
        reportIds: draft.reportIds.includes(memberAdd.dataset.reportBatchMemberAdd)
          ? draft.reportIds
          : [...draft.reportIds, memberAdd.dataset.reportBatchMemberAdd],
      });
      return;
    }
    const memberRemove = target.closest<HTMLElement>("[data-report-batch-member-remove]");
    if (memberRemove?.dataset.reportBatchMemberRemove) {
      const draft = readBatchesFormFrom(memberRemove, runtime.state);
      runtime.handlers.onReportBatches?.("member-remove", {
        ...draft,
        reportIds: draft.reportIds.filter((id) => id !== memberRemove.dataset.reportBatchMemberRemove),
      });
      return;
    }
    const memberMove = target.closest<HTMLElement>("[data-report-batch-member-move]");
    if (memberMove?.dataset.reportBatchMemberMove) {
      const direction: ReportBatchesAction = memberMove.dataset.direction === "down" ? "member-down" : "member-up";
      const draft = readBatchesFormFrom(memberMove, runtime.state);
      const index = draft.reportIds.indexOf(memberMove.dataset.reportBatchMemberMove);
      const swapWith = direction === "member-up" ? index - 1 : index + 1;
      if (index >= 0 && swapWith >= 0 && swapWith < draft.reportIds.length) {
        const reportIds = [...draft.reportIds];
        [reportIds[index], reportIds[swapWith]] = [reportIds[swapWith], reportIds[index]];
        runtime.handlers.onReportBatches?.(direction, { ...draft, reportIds });
      }
      return;
    }

    const closeWindow = target.closest<HTMLElement>("[data-window-close]");
    if (closeWindow?.dataset.windowClose) {
      event.stopPropagation();
      runtime.handlers.onWindowClose(closeWindow.dataset.windowClose as WorkspaceMenuKey);
      return;
    }
    const closeProjectTab = target.closest<HTMLElement>("[data-project-tab-close]");
    if (closeProjectTab?.dataset.projectTabClose) {
      event.stopPropagation();
      runtime.handlers.onProjectTabClose?.(closeProjectTab.dataset.projectTabClose);
      return;
    }
    const openProjectTab = target.closest<HTMLElement>("[data-project-tab-open]");
    if (openProjectTab?.dataset.projectTabOpen) {
      runtime.handlers.onProjectTabOpen?.(openProjectTab.dataset.projectTabOpen);
      return;
    }
    const openTab = target.closest<HTMLElement>("[data-window-open]");
    if (openTab?.dataset.windowOpen) {
      runtime.handlers.onWindowOpen(openTab.dataset.windowOpen as WorkspaceMenuKey);
      return;
    }
    const tab = target.closest<HTMLElement>("[data-window-tab]");
    if (tab?.dataset.windowTab) {
      runtime.handlers.onWindowOpen(tab.dataset.windowTab as WorkspaceMenuKey);
      return;
    }
    const trigger = target.closest<HTMLElement>("[data-desktop-menu]");
    if (trigger?.dataset.desktopMenu) {
      event.stopPropagation();
      const expanded = trigger.getAttribute("aria-expanded") === "true";
      if (expanded) closeMenus(host);
      else openMenu(host, trigger.dataset.desktopMenu);
      return;
    }
    const submenuTrigger = target.closest<HTMLElement>("[data-desktop-submenu-trigger]");
    if (submenuTrigger?.dataset.desktopSubmenuTrigger) {
      event.stopPropagation();
      toggleSubmenu(host, submenuTrigger.dataset.desktopSubmenuTrigger);
      return;
    }
    const recentProject = target.closest<HTMLElement>("[data-desktop-project]");
    if (recentProject?.dataset.desktopProject) {
      if (recentProject.hasAttribute("disabled")) return;
      closeMenus(host);
      // Same canonical switch the project tab strip performs; the server decides
      // whether this session may open the project.
      runtime.handlers.onProjectTabOpen?.(recentProject.dataset.desktopProject);
      return;
    }
    const applicationRow = target.closest<HTMLElement>("[data-desktop-application]");
    if (applicationRow?.dataset.desktopApplication) {
      if (applicationRow.hasAttribute("disabled")) return;
      closeMenus(host);
      // The host resolves the entry through the server and shows the command line; a Tools row
      // from the dictionary launches nothing here, which is what the served payload states too.
      runtime.handlers.onExternalApplicationLaunch?.({
        entryName: applicationRow.dataset.desktopApplication,
        scope: applicationRow.dataset.desktopApplicationScope === "project" ? "project" : "global",
      });
      return;
    }
    const commandTarget = target.closest<HTMLElement>("[data-desktop-command], [data-desktop-window]");
    if (commandTarget) {
      runDesktopCommand(host, runtime, commandTarget);
      return;
    }
    if (host.contains(target)) closeMenus(host);
  });

  host.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLSelectElement) && !(target instanceof HTMLInputElement)) return;
    // Page Setup (Help p.111): the paper Width/Height, the printed-size line, the enabled scaling
    // fields and the margin sample are displays over the form as it stands, so every control that
    // feeds one re-renders them the moment it changes - a select needs no Apply to be read back.
    if (target.name.startsWith("pageSetup")) {
      const pageDialog = target.closest<HTMLElement>('dialog[data-desktop-dialog="page-setup"]');
      if (pageDialog) syncPageSetupReadouts(pageDialog);
      return;
    }
    // Table Font and Row / User Preferences: the height field follows the
    // "Fixed height for all rows" radio instead of accepting a value the
    // dialog would then ignore.
    if (target instanceof HTMLInputElement && target.name === "rowHeightMode") {
      const optionDialog = target.closest<HTMLElement>("dialog[data-desktop-dialog]");
      if (optionDialog) syncRowHeightInput(optionDialog);
      return;
    }
    // Tools > Monitor Thresholds (Help v26 printed p.103 of 187): From Date / To Date belong to
    // the "Use new threshold monitor window" radio, so the enable state follows the click. What a
    // batch actually runs is still decided by the submit fold below - this paints Help's control
    // behaviour, it does not move the draft.
    if (target.name === MONITOR_THRESHOLD_FORM_FIELDS.windowChoice) {
      const monitorDialog = target.closest<HTMLElement>('dialog[data-desktop-dialog="monitor-thresholds"]');
      if (monitorDialog) syncMonitorThresholdsWindow(monitorDialog);
      return;
    }
    // Time Units / Dates / Currency: the Example and Sample lines follow the
    // control that changed, the same way the reference dialog's do. ADM-004o's E-mail and Application
    // panels are displays over that same form, so a mail control moves them too.
    if (repaintsPreferenceDisplays(target.name)) {
      const preferenceDialog = target.closest<HTMLElement>("dialog[data-desktop-dialog]");
      if (preferenceDialog) syncPreferenceSamples(preferenceDialog);
      return;
    }
    const dialog = target.closest<HTMLDialogElement>('dialog[data-desktop-dialog="filters"]');
    if (dialog) {
      if (target instanceof HTMLInputElement && target.name === "filterAllActivities") {
        setFilterListEnabled(dialog, !target.checked);
        return;
      }
      if (target instanceof HTMLSelectElement && target.name.startsWith("filter.field.")) {
        syncFilterField(target);
        updateFilterPreview(host, dialog);
        return;
      }
      if (target instanceof HTMLSelectElement && target.name.startsWith("filter.operator.")) {
        syncFilterOperator(target);
        updateFilterPreview(host, dialog);
        return;
      }
      if (target instanceof HTMLSelectElement && target.name.startsWith("filter.value.")) {
        updateFilterPreview(host, dialog);
        return;
      }
      if (target instanceof HTMLSelectElement && target.name === "filterMatch") {
        renumberFilterRows(dialog);
        updateFilterPreview(host, dialog);
        return;
      }
      if (target instanceof HTMLInputElement && /^filter\.(value|high)\./.test(target.name)) {
        updateFilterPreview(host, dialog);
        return;
      }
    }
    // Tools > Summarize: moving the scope radio is Help's fly-out choice, so the
    // dialog re-renders with the scope the user just picked rather than keeping
    // it hidden until a button is pressed. The table and the projects the run
    // addresses both follow this control.
    if (target instanceof HTMLInputElement && target.name === "summarizeScope") {
      const summarizeDialog = target.closest<HTMLDialogElement>('dialog[data-desktop-dialog="summarize"]');
      const runtime = summarizeDialog ? runtimeByHost.get(host) : null;
      if (summarizeDialog && runtime) {
        const previous = runtime.state.summarize ?? null;
        const data = new FormData(summarizeDialog.querySelector<HTMLFormElement>("[data-dialog-form]") ?? undefined);
        data.set("summarizeScope", target.value);
        const draft = readSummarizeForm(data, previous?.draft ?? defaultSummarizeDraft(previous?.catalogue ?? null));
        runtime.handlers.onSummarize?.("scope", { draft, scope: draft.scope });
      }
      return;
    }
    // Tools > Publish registers: Help's procedure is "Select the layouts you want to
    // publish" and then "Click the Select button" (pages.txt:22913-22918), so the tick has to
    // be what enables Select. That gate reads the dialog state's draft, and a draft only
    // learns a tick when the form is read, so the change is folded through the same reader a
    // submit uses and handed to the host - otherwise the documented primary action could not
    // be reached without pressing the unrelated Reload first.
    if (target instanceof HTMLInputElement && target.name === "publishLayoutPick") {
      const publishDialog = target.closest<HTMLDialogElement>(
        'dialog[data-desktop-dialog="publish-activity-layouts"], dialog[data-desktop-dialog="publish-tracking-layouts"]',
      );
      const runtime = publishDialog ? runtimeByHost.get(host) : null;
      if (publishDialog && runtime) {
        const kind: PublishLayoutKind = publishDialog.getAttribute("data-desktop-dialog") === "publish-activity-layouts" ? "activity" : "tracking";
        const previous = kind === "activity"
          ? runtime.state.publishActivityLayouts ?? null
          : runtime.state.publishTrackingLayouts ?? null;
        const data = new FormData(publishDialog.querySelector<HTMLFormElement>("[data-dialog-form]") ?? undefined);
        const draft = readPublishLayoutsForm(data, previous?.draft ?? defaultPublishLayoutsDraft());
        runtime.handlers.onPublishLayouts?.(kind, "toggle", { selected: draft.selected });
      }
      return;
    }
    if (!(target instanceof HTMLSelectElement)) return;
    if (!target.matches("[data-workspace-language]")) return;
    const runtime = runtimeByHost.get(host);
    if (!runtime) return;
    runtime.handlers.onLocaleChange?.(target.value);
  });

  // The shortcuts dialog filters its own catalog; Escape and the shortcut
  // bindings stay disabled while the modal owns the keyboard.
  host.addEventListener("input", (event) => {
    const target = event.target;
    // Page Setup: a typed margin moves the sample while the field is still focused, the same way
    // the preferences dialog reformats its Example as it is typed.
    if ((target instanceof HTMLInputElement || target instanceof HTMLSelectElement) && target.name.startsWith("pageSetup")) {
      const pageDialog = target.closest<HTMLElement>('dialog[data-desktop-dialog="page-setup"]');
      if (pageDialog) syncPageSetupReadouts(pageDialog);
      return;
    }
    // Typing an Example on the Time Units tab reformats the preview immediately;
    // a "change" event would only arrive when the field loses focus. The mail fields are typed the same
    // way, and their panel says what OK would store, so it moves while the field still has focus.
    if ((target instanceof HTMLInputElement || target instanceof HTMLSelectElement) && repaintsPreferenceDisplays(target.name)) {
      const preferenceDialog = target.closest<HTMLElement>("dialog[data-desktop-dialog]");
      if (preferenceDialog) syncPreferenceSamples(preferenceDialog);
      return;
    }
    if (!(target instanceof HTMLInputElement) || !target.matches("[data-shortcut-search]")) return;
    const dialog = target.closest<HTMLDialogElement>('[data-desktop-dialog="shortcuts"]');
    if (!dialog) return;
    // Recorded as well as applied, because the rows this hides are not the only thing the query decided:
    // a later render - a background repaint, or the one a Reset click causes - rebuilds the whole table,
    // and without this it rebuilds an empty box over a field that still looks like a search.
    recordShortcutSearch(host, target.value);
    const query = normalizeShortcutSearchText(target.value);
    let visible = 0;
    dialog.querySelectorAll<HTMLElement>("[data-shortcut-row]").forEach((row) => {
      const match = !query || (row.dataset.shortcutText ?? "").includes(query);
      row.hidden = !match;
      if (match) visible += 1;
    });
    const empty = dialog.querySelector<HTMLElement>("[data-shortcut-empty]");
    if (empty) empty.hidden = visible > 0;
  });

  // Closing the catalogue is not a render: the form's method="dialog" button and Escape both just hide
  // the node this shell wrote, so the typed query and the rows it hid would survive into the next open.
  // The `close` event does not bubble, hence capture. The recorded value goes with the node's own state
  // so a reopen is whole whether or not a background repaint happened in between.
  host.addEventListener("close", (event) => {
    const dialog = event.target;
    if (!(dialog instanceof HTMLDialogElement) || !dialog.matches('[data-desktop-dialog="shortcuts"]')) return;
    clearShortcutSearch(host, dialog);
  }, true);

  host.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.matches("[data-dialog-form]")) return;
    event.preventDefault();
    const runtime = runtimeByHost.get(host);
    const dialog = form.closest<HTMLDialogElement>("dialog");
    const dialogName = dialog?.dataset.desktopDialog;
    // Apply and the filter actions keep the dialog open (Version 26 behaviour);
    // the patch re-renders the shell, so reopen the freshly rendered dialog.
    const submitter = event instanceof SubmitEvent ? event.submitter : null;
    const keepOpen = Boolean(submitter?.closest("[data-dialog-apply]"));
    const data = new FormData(form);
    if (submitter instanceof HTMLButtonElement && submitter.name) data.append(submitter.name, submitter.value);
    // Edit > User Preferences > Password tab owns the account credential contract,
    // not the layout patch: its OK posts /api/account/password (Help ch.2 printed
    // page 83 steps 4-7). It is routed before the dialog closes so the answer stays
    // readable on the surface the user is on, and the layout patch never sees these
    // names because readLayoutPatch reads only presentation keys.
    if (dialogName === "user-preferences" && submitter?.matches("[data-account-password-submit]")) {
      const panel = dialog ? findAccountPasswordPanel(dialog) : null;
      const entry = readAccountPasswordEntry((name) => data.get(name)?.toString() ?? "");
      if (!panel) return;
      // The step-6 agreement, the busy line, the post and the answer all belong to
      // account-password.ts, the one flow the Personal Workbench panel runs too. This
      // shell only routes the typed entry and keeps the dialog open, so the result
      // line stays readable on the surface the user is on.
      runtime?.handlers.onAccountPassword?.(entry);
      return;
    }
    // ADM-004o: the same OK also carries the per-account register — the Email fields, the two wizard
    // boxes, and the Startup Window section of the Application tab. It is routed before the dialog
    // closes, because a refusal has to stay on the surface that caused it: Help gives this dialog one
    // OK for every tab, and an OK that stored nothing while looking accepted would read as a saved
    // preference. A clean parse stores and then falls through to the layout patch, which owns the
    // remaining tabs' fields, so one press applies both contracts exactly as the reference intends.
    if (dialogName === "user-preferences") {
      const read = parseUserPreferencesForm(data);
      const reasons = [...read.refusals.map(() => "SECRET_FIELD_REFUSED"), ...read.errors];
      if (reasons.length) {
        const notice = dialog?.querySelector<HTMLElement>("[data-user-pref-notice]");
        if (notice) notice.textContent = userPreferenceNoticeText(runtime?.state.locale ?? "en", reasons);
        return;
      }
      // The close belongs here, before the store, for the reason the filter path above already states:
      // `onUserPreferences` writes the register and re-renders the shell, and a render that finds this
      // dialog open re-opens the freshly built node (the `openNameBeforeRender` pass). Closing after that
      // releases a node the render had already replaced, so the stored profile would be live on a dialog
      // that still looked unaccepted - which is what the ADM-004o walk met in CI.
      if (!keepOpen) dialog?.close();
      runtime?.handlers.onUserPreferences?.(read.preferences);
    }
    if (dialogName === "filters") filterListFromState = true;
    if (data.get("filterAction") === "delete" || data.get("filterAction") === "cut") {
      const editingId = String(data.get("filterEditingId") ?? "");
      const targetId = String(data.get("filterRowId") ?? "") || editingId;
      // The render happens inside onLayoutOptions, so flag the builder reset first.
      if (editingId && editingId === targetId) clearFilterBuilderAfterRender = true;
    }
    // Closing before the patch matters: renderDesktopShell re-opens a filters
    // dialog that was open when it rendered, so a dialog left open here would
    // be snapshotted and shown again after OK, making OK look ineffective.
    if (!keepOpen) dialog?.close();
    // Page Setup owns its own contract: it writes the printed page, not the layout
    // patch, so it must not be folded into onLayoutOptions.
    if (dialogName === "page-setup") {
      const tabValue = data.get("pageSetupTab");
      runtime?.handlers.onPageSetup?.(
        readPageSetupForm(data, runtime.state.pageSetup ?? DEFAULT_PAGE_SETUP),
        isPageSetupTab(tabValue) ? tabValue : null,
        keepOpen,
      );
      return;
    }
    // Tools > Check Schedule (Help p.34) owns its own contract as well: the
    // sheet is a per-project preference and the analysis is the schedule
    // engine's, so it must not become a layout patch either. Every button keeps
    // the dialog open so the result table stays readable.
    if (dialogName === "check-schedule") {
      const previous = runtime?.state.scheduleCheck ?? null;
      const tabValue = data.get("scheduleCheckTab");
      runtime?.handlers.onScheduleCheck?.(readScheduleCheckAction(data.get("scheduleCheckAction")) ?? "run", {
        settings: readScheduleCheckForm(
          data,
          previous?.settings ?? defaultScheduleCheckSettings(),
        ),
        tab: isScheduleCheckTab(tabValue) ? tabValue : previous?.tab ?? "relationships",
        copyFromProjectId: String(data.get("scheduleCheckCopyFrom") ?? ""),
        reportFileName: String(data.get("scheduleCheckReportName") ?? ""),
        overwrite: data.get("scheduleCheckOverwrite") === "1",
      });
      return;
    }
    // Tools > Report Wizard (Help p.16) owns the report contract, not the layout
    // patch: Finish stores a definition through POST/PUT, Run reads rows back and
    // Load prefills from a stored report. The shell never renders a wizard answer
    // itself; the host re-renders and reopens this dialog in the same task, so the
    // produced rows or the validation message stay on the surface the user is on.
    if (dialogName === "report-wizard") {
      const previous = runtime?.state.reportWizard ?? null;
      const draft = readReportWizardForm(
        data,
        previous?.draft ?? defaultReportWizardDraft(),
        previous?.catalogue ?? null,
      );
      const action = readReportWizardAction(data.get("reportWizardAction")) ?? "finish";
      runtime?.handlers.onReportWizard?.(action, {
        draft,
        step: draft.step,
        targetReportId: String(data.get("reportWizardTarget") ?? "").trim() || undefined,
      });
      return;
    }
    // Tools > Report Groups / Batch Reports own the stored organization
    // contract, not the layout patch: every button writes or reads through the
    // report API's group/batch routes. The shell never renders a contract
    // answer itself; the host re-renders and reopens this dialog in the same
    // task, so the stored outline or the validation message stays on the
    // surface the user is on. Tools > Publish announces the EPPM snapshot
    // writer and closes; it has no form of its own.
    if (dialogName === "publish-announcement") {
      return;
    }
    if (dialogName === "level-resources") {
      const previous = runtime?.state.levelResources ?? null;
      const draft = readLevelResourcesForm(
        data,
        previous?.draft ?? { levelAllResources: false, levelWithinFloat: false, preserveScheduledEarlyAndLateDates: false, minFloatToPreserve: "", overAllocationPercentage: "", externalProjectPriorityLimit: "0", resourceIds: [], priorityRows: [] },
      );
      const action = String(data.get("levelResourcesAction") ?? "reload");
      runtime?.handlers.onLevelResources?.(
        action === "run" ? "run" : "reload",
        { draft },
      );
      return;
    }
    // Tools > Monitor Thresholds (Help v26 printed p.103 of 187): the window's three controls are
    // host state folded on every submit, exactly as the Level Resources form does, because the
    // shell repaints the dialog and the browser hands the inputs back the last typed value. Monitor
    // runs the batch through the shipped monitor contract; Reload re-reads the register. The shell
    // fetches nothing and never claims a threshold was monitored - the host's result does.
    if (dialogName === "monitor-thresholds") {
      const previous = runtime?.state.monitorThresholds ?? null;
      const draft = readMonitorThresholdsForm(
        data,
        previous?.draft ?? defaultMonitorThresholdsDraft(),
      );
      const action = String(data.get("monitorThresholdsAction") ?? "reload");
      runtime?.handlers.onMonitorThresholds?.(
        action === "monitor" ? "monitor" : "reload",
        { draft },
      );
      return;
    }
    if (dialogName === "select-portfolio") {
      // Help's OK (pages.txt:6750-6759): the radio decides the session's portfolio and the
      // host re-reads the contract, so nothing here is remembered only in the form.
      const previous = runtime?.state.portfolio ?? null;
      const fallback = previous?.draftKey
        ?? previous?.selection?.current
        ?? "all";
      const read = readPortfolioForm(data, fallback);
      runtime?.handlers.onPortfolio?.(read.action, { portfolioKey: read.portfolioKey });
      return;
    }
    // The Welcome dialog is startup's own surface, and its buttons are actions rather than a form to
    // accept: Help gives it no OK (engineering:37562-37578). The dialog closes first — the host opens
    // whatever it asked for next — but the "Do not show this window again" box travels with whichever
    // button was pressed, including a plain Close, which is how a marked box and an unmarked one read
    // back the same on the next boot.
    if (dialogName === "welcome") {
      const read = readWelcomeDialog(data);
      runtime?.handlers.onWelcome?.(read.action, { projectId: read.projectId, dontShow: read.dontShow });
      return;
    }
    // Tools > Summarize owns the summarize contract, not the layout patch: Run
    // rolls the values up and saves them through the POST (Help's "saves the new
    // summary values to the project database", pages.txt:23396-23420), Reload
    // re-reads the catalogue, Remove DELETEs the spread rows a cleared box left
    // standing (ch. 11 printed p. 10, "you must remove them manually"), and the
    // scope radio and "Summarize to WBS Level" field report the control the user
    // just moved so the reopened dialog shows the choice that was made rather than
    // the one the catalogue opened with.
    if (dialogName === "summarize") {
      const previous = runtime?.state.summarize ?? null;
      const draft = readSummarizeForm(
        data,
        previous?.draft ?? defaultSummarizeDraft(previous?.catalogue ?? null),
      );
      runtime?.handlers.onSummarize?.(readSummarizeAction(data.get("summarizeAction")), {
        draft,
        scope: draft.scope,
        // The removal's checkboxes travel with the action that needs them. Reading them here, rather
        // than in the host, keeps the form's own control names inside the shell that owns the DOM: an
        // unchecked box is simply absent from FormData, which is what "not selected" means.
        removeModes: readSummarizeRemovalModes(data),
      });
      return;
    }
    // Tools > Publish > Activity Layouts / Tracking Layouts own the publish-register
    // contract, not the layout patch: the picks, the Display Type sort and the snapshot
    // writes all belong to the host, which reads the stored registers and offers the
    // files. The shell never fetches and never claims a publish happened.
    if (dialogName === "publish-activity-layouts" || dialogName === "publish-tracking-layouts") {
      const kind: PublishLayoutKind = dialogName === "publish-activity-layouts" ? "activity" : "tracking";
      const previous = kind === "activity"
        ? runtime?.state.publishActivityLayouts ?? null
        : runtime?.state.publishTrackingLayouts ?? null;
      const draft = readPublishLayoutsForm(data, previous?.draft ?? defaultPublishLayoutsDraft());
      const pressed = data.get(kind === "activity" ? "publishActivityLayoutsAction" : "publishTrackingLayoutsAction");
      const action: PublishLayoutsAction = isPublishLayoutsAction(pressed) ? pressed : "reload";
      runtime?.handlers.onPublishLayouts?.(kind, action, { selected: draft.selected });
      return;
    }
    // CB-36: the two code dictionary windows. Each keeps its own state, and the
    // pressed button decides whether the host re-reads the dictionary or stores the
    // draft it just read; nothing here writes or fetches.
    if (isCodeDictionaryDialog(dialogName)) {
      const previous = runtime?.state.codeDictionaries?.[dialogName] ?? null;
      const pressed = data.get("codeDictionaryAction");
      runtime?.handlers.onCodeDictionary?.(
        dialogName,
        pressed === "create" ? "create" : "reload",
        readCodeDraft(data, previous?.draft),
      );
      return;
    }
    if (dialogName === "report-groups") {
      const previous = runtime?.state.reportGroups ?? null;
      const draft = readReportGroupsForm(data, previous?.draft ?? defaultReportGroupsDraft());
      const action = readReportGroupsAction(data.get("reportGroupsAction")) ?? "reload";
      runtime?.handlers.onReportGroups?.(action, draft);
      return;
    }
    if (dialogName === "report-batches") {
      const previous = runtime?.state.reportBatches ?? null;
      const draft = readReportBatchesForm(data, previous?.draft ?? defaultReportBatchesDraft());
      const action = readReportBatchesAction(data.get("reportBatchesAction")) ?? "reload";
      runtime?.handlers.onReportBatches?.(action, draft);
      return;
    }
    runtime?.handlers.onLayoutOptions?.(readLayoutPatch(data, runtime.state.presentation ?? DEFAULT_PRESENTATION));
    filterListFromState = false;
    clearFilterBuilderAfterRender = false;
    if (keepOpen && dialogName) {
      // The patch re-rendered the shell, so the original dialog is detached.
      const fresh = host.querySelector<HTMLDialogElement>(`[data-desktop-dialog="${dialogName}"]`);
      if (fresh && !fresh.open) openDialog(host, dialogName as DesktopDialogName);
    }
  });

  bindShellKeydown(host, (event) => {
    // A shortcut capture owns Escape (it cancels the capture) and must not
    // also close the menu or pull focus out of the dialog.
    if (shortcutCaptureByHost.has(host)) return;
    const target = event.target as HTMLElement | null;
    if (!target) return;
    if (event.key === "Escape") {
      closeMenus(host, true);
      return;
    }
    const trigger = target.closest<HTMLElement>("[data-desktop-menu]");
    if (!trigger) return;
    const triggers = Array.from(host.querySelectorAll<HTMLElement>("[data-desktop-menu]"));
    const index = triggers.indexOf(trigger);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      openMenu(host, trigger.dataset.desktopMenu ?? "", true);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      triggers[(index + 1) % triggers.length]?.focus();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      triggers[(index - 1 + triggers.length) % triggers.length]?.focus();
    }
  });

  bindShellKeydown(host, (event) => {
    const runtime = runtimeByHost.get(host);
    if (!runtime) return;

    // A shortcut capture owns the keyboard until it completes or is cancelled,
    // so the chord being recorded never also fires its current command.
    const capture = shortcutCaptureByHost.get(host);
    if (capture) {
      event.preventDefault();
      event.stopPropagation();
      const dialog = shortcutDialog(host);
      if (!dialog) {
        shortcutCaptureByHost.delete(host);
        return;
      }
      if (event.key === "Escape") {
        shortcutCaptureByHost.delete(host);
        dialog.querySelectorAll<HTMLElement>("[data-shortcut-row]").forEach((row) => row.classList.remove("is-capturing"));
        setShortcutCaptureMessage(host, "");
        return;
      }
      const binding = shortcutChordFromEvent(event);
      if (!binding) {
        setShortcutCaptureMessage(
          host,
          translateWorkspaceUiText(
            runtime.state.locale,
            "That is not a usable shortcut. Add Ctrl or Alt to a letter, or use a function or navigation key.",
            "این میانبر قابل استفاده نیست. Ctrl یا Alt را با یک حرف به کار ببرید، یا از کلید تابعی یا پیمایش استفاده کنید.",
          ),
          "error",
        );
        return;
      }
      const overrides = runtime.state.shortcutOverrides ?? {};
      const catalog = getDesktopShortcuts(runtime.state.openWindows, overrides);
      const conflict = conflictingShortcut(catalog, capture.id, binding.keys);
      if (conflict) {
        const name = pick(conflict.label, runtime.state.locale);
        setShortcutCaptureMessage(
          host,
          translateWorkspaceUiText(
            runtime.state.locale,
            `Already used by “${name}”. Choose another shortcut.`,
            `پیش‌تر برای «${name}» استفاده شده است. میانبر دیگری انتخاب کنید.`,
          ),
          "error",
        );
        return;
      }
      shortcutCaptureByHost.delete(host);
      runtime.handlers.onShortcutOverridesChange?.({ ...overrides, [capture.id]: binding });
      return;
    }

    // A control that already consumed the chord (grid navigation, splitter,
    // context menu) keeps precedence over the shell binding.
    if (event.defaultPrevented) return;
    const candidate = event.target as HTMLElement | null;
    const target = candidate && typeof candidate.closest === "function" ? candidate : null;
    const typing = Boolean(target?.closest("input, textarea, select, [contenteditable=true]"));

    // Keyboard tab reordering: Ctrl+Shift+Left/Right while a window tab has focus.
    const tab = target?.closest<HTMLElement>("[data-window-tab]");
    if (
      !typing && tab?.dataset.windowTab && event.ctrlKey && event.shiftKey
      && (event.key === "ArrowLeft" || event.key === "ArrowRight")
    ) {
      event.preventDefault();
      const next = moveWorkspaceWindow(
        runtime.state.openWindows,
        tab.dataset.windowTab as WorkspaceMenuKey,
        event.key === "ArrowRight" ? 1 : -1,
      );
      runtime.handlers.onWindowReorder?.(next);
      return;
    }

    if (event.key === "Escape") return;
    // Help's Tools > Summarize is documented with a three-key sequence on a row
    // that is also a command (pages.txt:2179-2181): Alt-T, Z opens the dialog and
    // Alt-T, Z, O / Alt-T, Z, A are its fly-out's two scopes. The dialog is modal,
    // so by the third key the menus are closed and this guard would end the
    // sequence; the fly-out's letters therefore live on the dialog's own scope
    // controls, and this is the only bare letter allowed to reach a command while
    // a dialog owns the keyboard. Text fields keep whatever is typed into them.
    const scoped = summarizeScopeLetterCommand(host, event);
    if (scoped) {
      event.preventDefault();
      runtime.handlers.onCommand(scoped);
      return;
    }
    // A modal dialog owns the keyboard while it is open; application commands
    // must not fire behind it.
    if (host.querySelector("dialog[open]")) return;
    // Help pp.85-86 and 462-463: F1 answers for the active window even when a
    // search field owns focus. A function key types nothing, so the typing
    // guard below must not swallow it (the Projects register focuses its
    // search box as soon as the window opens).
    if (
      event.key === "F1"
      && !event.ctrlKey && !event.metaKey && !event.altKey && !event.shiftKey
    ) {
      event.preventDefault();
      openContextHelp(host, runtime.state);
      return;
    }
    if (typing) return;

    // Alt+mnemonic opens a top-level menu. The access key lives on the menu
    // model, so the bar and this handler cannot drift apart.
    if (event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      const menu = getDesktopMenus(runtime.state).find(
        (candidate) => candidate.accessKey === event.key.toLowerCase(),
      );
      if (menu) {
        event.preventDefault();
        openMenu(host, menu.id, true);
        return;
      }
    }

    const shortcut = matchDesktopShortcut(
      event,
      getDesktopShortcuts(runtime.state.openWindows, runtime.state.shortcutOverrides ?? {}),
    );
    if (!shortcut) return;
    if (shortcutUnavailableReason(shortcut, runtime.state.capabilities)) {
      // Documented but unserviced: the binding is reported in the dialog and
      // never silently performs a different action.
      return;
    }
    event.preventDefault();
    if (shortcut.window) {
      runtime.handlers.onWindowOpen(shortcut.window);
      return;
    }
    if (!shortcut.command) return;
    if (shortcut.command === "help.context") { openContextHelp(host, runtime.state); return; }
    if (shortcut.command === "help.online") { openOnlineHelp(host, runtime.state); return; }
    if (shortcut.command === "help.shortcuts") { openDialog(host, "shortcuts"); return; }
    if (shortcut.command === "help.about") { openDialog(host, "about"); return; }
    const dialogName = dialogNameForCommand(shortcut.command);
    if (dialogName) { openDialog(host, dialogName); return; }
    runtime.handlers.onCommand(shortcut.command);
  });

  // Inside an open menu: arrows, Home/End, the hot-key sequence and type-ahead.
  bindShellKeydown(host, (event) => {
    if (event.defaultPrevented) return;
    const target = event.target as HTMLElement | null;
    const isLetter = event.key.length === 1 && /\S/.test(event.key);
    const popup = target?.closest<HTMLElement>("[data-desktop-popup], [data-desktop-submenu-popup]")
      ?? (isLetter ? openPopupOf(host) : null);
    if (!popup || popup.hidden) return;
    // A three-key Help hot key (Alt-E, I, R) delivers its last letter while the
    // flyout is open but focus may still sit on the parent row, so the open
    // flyout - not the menu that owns it - gets the first chance at the letter.
    const level = (isLetter ? deepestOpenFlyout(popup) : null) ?? popup;
    const items = Array.from(level.querySelectorAll<HTMLElement>("button:not([disabled])"))
      // A nested flyout owns its own rows even while it is collapsed.
      .filter((button) => button.closest("[data-desktop-popup], [data-desktop-submenu-popup]") === level);
    if (!items.length) return;
    const current = items.indexOf(target?.closest<HTMLElement>("button") ?? items[0]);
    const focusItem = (index: number): void => {
      const next = items[(index + items.length) % items.length];
      next?.focus();
    };
    const focused = target?.closest<HTMLElement>("button");
    const isSubmenuPopup = popup.hasAttribute("data-desktop-submenu-popup");
    if (event.key === "ArrowDown") { event.preventDefault(); focusItem(current + 1); return; }
    if (event.key === "ArrowUp") { event.preventDefault(); focusItem(current - 1); return; }
    if (event.key === "Home") { event.preventDefault(); focusItem(0); return; }
    if (event.key === "End") { event.preventDefault(); focusItem(items.length - 1); return; }
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      // Left closes a flyout and returns focus to its row; Right opens the
      // focused flyout row instead of leaving the menu it belongs to.
      if (event.key === "ArrowLeft" && isSubmenuPopup) {
        const submenuId = popup.dataset.desktopSubmenuPopup;
        popup.hidden = true;
        host.querySelector<HTMLElement>(`[data-desktop-submenu-trigger="${submenuId}"]`)?.focus();
        host.querySelector<HTMLElement>(`[data-desktop-submenu-trigger="${submenuId}"]`)?.setAttribute("aria-expanded", "false");
        return;
      }
      const submenuRow = focused?.dataset.desktopSubmenuTrigger;
      if (event.key === "ArrowRight" && submenuRow) {
        toggleSubmenu(host, submenuRow, true);
        return;
      }
      if (isSubmenuPopup) return;
      const triggers = Array.from(host.querySelectorAll<HTMLElement>("[data-desktop-menu]"));
      const activeTrigger = popup.closest(".cp-menubar-group")?.querySelector<HTMLElement>("[data-desktop-menu]");
      const index = triggers.indexOf(activeTrigger ?? triggers[0]);
      const next = triggers[(index + (event.key === "ArrowRight" ? 1 : -1) + triggers.length) % triggers.length];
      if (next?.dataset.desktopMenu) {
        next.focus();
        openMenu(host, next.dataset.desktopMenu, true);
      }
      return;
    }
    if (event.key.length === 1 && /\S/.test(event.key)) {
      // A chord with a modifier belongs to the shortcut catalogue above, not
      // to the open menu.
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      const letter = event.key.toLowerCase();
      // Alt+<menu> followed by the row's letter runs that row, which is the
      // sequence Help documents under "Using Hot Keys". Activation goes through
      // the row's own click route, so the hot key, the pointer and the toolbar
      // icon cannot disagree about what the command does. A key that opens a
      // menu is already consumed there, so it never reaches this branch.
      const keyed = items.find((item) => item.dataset.desktopItemAccess === letter);
      if (keyed) {
        event.preventDefault();
        // A fly-out row that also declares a command answers its own two-key
        // chord with that command (Help: Alt-T, Z opens Tools > Summarize) while
        // the pointer still gets the children by expanding it; the three-key
        // letters of the fly-out keep selecting the scoped rows.
        const flyoutDefault = keyed.dataset.desktopSubmenuTrigger
          ? keyed.dataset.desktopCommand
          : undefined;
        if (flyoutDefault) {
          const runtime = runtimeByHost.get(host);
          if (runtime) runDesktopCommand(host, runtime, keyed);
          return;
        }
        keyed.click();
        return;
      }
      // With no lettered row to run, the key still moves the highlight.
      const match = items.find((item) =>
        (item.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim().toLowerCase().startsWith(letter),
      );
      if (match) { event.preventDefault(); match.focus(); }
    }
  });

  // Pointer reordering of window tabs (drag a tab onto another tab).
  let draggedTab: WorkspaceMenuKey | null = null;
  host.addEventListener("dragstart", (event) => {
    const tab = (event.target as HTMLElement | null)?.closest<HTMLElement>("[data-window-tab]");
    if (!tab?.dataset.windowTab) return;
    draggedTab = tab.dataset.windowTab as WorkspaceMenuKey;
    event.dataTransfer?.setData("text/plain", draggedTab);
    if (event.dataTransfer) event.dataTransfer.effectAllowed = "move";
  });
  host.addEventListener("dragover", (event) => {
    const tab = (event.target as HTMLElement | null)?.closest<HTMLElement>("[data-window-tab]");
    if (!draggedTab || !tab || tab.dataset.windowTab === draggedTab) return;
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "move";
  });
  host.addEventListener("drop", (event) => {
    const tab = (event.target as HTMLElement | null)?.closest<HTMLElement>("[data-window-tab]");
    const runtime = runtimeByHost.get(host);
    if (!draggedTab || !tab?.dataset.windowTab || !runtime) return;
    event.preventDefault();
    const targetKey = tab.dataset.windowTab as WorkspaceMenuKey;
    if (targetKey !== draggedTab) {
      runtime.handlers.onWindowReorder?.(reorderWorkspaceWindows(runtime.state.openWindows, draggedTab, targetKey));
    }
    draggedTab = null;
  });
  host.addEventListener("dragend", () => { draggedTab = null; });
}

function bindDocument(): void {
  if (documentBound || typeof document === "undefined") return;
  documentBound = true;
  document.addEventListener("click", (event) => {
    const target = event.target as Node | null;
    document.querySelectorAll<HTMLElement>("[data-desktop-shell]").forEach((shell) => {
      const host = shell.parentElement;
      if (!host) return;
      if (!target || !host.contains(target)) closeMenus(host);
    });
  });
}

if (typeof document !== "undefined") bindDocument();
