/**
 * Single icon registry for application menu commands.
 *
 * The icon family is shared with the toolbars and shortcut menus, so a command
 * looks the same wherever it appears. Entries are keyed by the stable menu item
 * id rather than by the localized label; a missing id is a programming error
 * that the unit tests catch, not a silent fallback to an unrelated glyph.
 */
import type { WorkspaceIconName } from "./workspace-icons.js";
import type { WorkspaceMenuKey } from "./workspace-model.js";

/**
 * The one window→glyph map. The navigation rail, the full-menu flyout and the
 * desktop shell all read this table so a destination can never look like a
 * different one depending on where it is drawn.
 */
export const WORKSPACE_WINDOW_ICONS: Record<WorkspaceMenuKey, WorkspaceIconName> = {
  project: "folder",
  wbs: "wbs",
  schedule: "gantt",
  progress: "progress",
  resources: "resource",
  assignments: "assignment",
  roles: "roles",
  calendars: "calendar",
  cost: "money",
  expenses: "expense",
  documents: "documents",
  reports: "reports",
  tracking: "tracking",
  issues: "issues",
  risks: "risks",
  thresholds: "thresholds",
  control: "control",
  settings: "settings",
  administration: "administration",
  exchange: "exchange",
  backup: "backup",
};

const MENU_ITEM_ICONS: Readonly<Record<string, WorkspaceIconName>> = {
  // File
  "file.new": "plus",
  "file.open": "open",
  // Help p.43 File > Recent Projects lists projects, so it carries the same folder
  // glyph the open-layout row uses; its child rows resolve by prefix below.
  "file.recent": "folder",
  "file.open-layout": "folder",
  // Help v26's File > Select Project Portfolio opens a chooser over a set of projects,
  // the same container gesture as the other File rows that reach a project collection.
  "file.select-portfolio": "folder",
  "file.save-layout": "save",
  "file.save-layout-as": "saveAs",
  "file.settings": "project",
  "file.interchange": "export",
  // Help v26 pages.txt:2832 "Check In — Starts the Check In wizard. Use the Check In wizard to
  // check in open projects you currently have checked out." and pages.txt:2849 "Check Out — Starts
  // the Check Out wizard. Use the Check Out wizard to check out any open project."; pages.txt:4033
  // puts both rows on the Action toolbar. Check-out locks the local copy (pages.txt:27169 "Once a
  // project is checked out, it can no longer be modified until it has been checked" back in), so it
  // carries the padlock the write fence reports; check-in gives the lease back, so it carries the
  // open one. Both glyphs already exist in workspace-icons — no symbol was invented for this row.
  "file.check-out": "lock",
  "file.check-in": "unlock",
  "file.print": "print",
  // Help p.66 File > Page Setup uses the print glyph too: the dialog decides what
  // the Print rows put on paper.
  "file.page-setup": "print",
  "dialog.page-setup": "print",
  // Help p.66 File > Print Setup reaches the same printer sheet as the Print rows.
  "file.print-setup": "print",
  "file.print-preview": "print",
  "file.refresh": "refresh",
  "workspace.close": "close",
  "workspace.close-all": "close",
  // Help p.43 File > Exit. The row leaves the module for the product home, so it
  // carries the home glyph rather than the window-close one.
  "file.exit": "home",
  // Edit
  "edit.undo": "undo",
  "edit.redo": "redo",
  "edit.cut": "cut",
  "edit.copy": "copy",
  "edit.paste": "paste",
  "edit.delete": "delete",
  "edit.find": "find",
  "edit.find-next": "right",
  // Help v26 pages.txt:3030-3032 puts Replace on the Find Toolbar with Find and Find Next.
  "edit.replace": "replace",
  "edit.group-wbs": "group",
  "edit.sort-toggle": "sort",
  "edit.select-all": "check",
  "edit.link": "link",
  "edit.unlink": "unlink",
  "edit.fill-down": "fill",
  "edit.dissolve": "dissolve",
  // Help v26 "Change my password" (printed page 83 of 93) starts from Edit > User Preferences, so the
  // row runs the same command as view.preferences and carries the same settings glyph.
  "edit.preferences": "settings",
  // View
  // CB-61: View > Lock All Toolbars (Help p.49, pages.txt:2436-2437) is a fixed row, so it needs
  // its own glyph; the rail menu button already draws this lock while the flag is set ("lock" vs
  // "settings" in workspace-toolbar-view.ts).
  "view.lock-all-toolbars": "lock",
  // CB-64: View > Toolbars > Customize (Help pages.txt:2347-2348) opens the same dialog the rail button does, and
  // that button draws this glyph whenever the toolbars are unlocked (workspace-toolbar-view.ts:162). The flyout
  // parent draws the window glyph every other View fly-out uses for a group of surfaces, and its Reset row draws
  // the restore glyph, because the icon census (workspace-desktop-shell.test.ts:1491) admits no glyphless row.
  "view.toolbars": "workspace",
  "view.toolbars-customize": "settings",
  "view.reset-all-toolbars": "undo",
  "view.fields": "columns",
  "view.filters": "filter",
  "view.group-sort": "sort",
  "view.timescale": "clock",
  // CB-69: Help's Progress Spotlight row shares the glyph the Tools toolbar icon already uses
  // (workspace-toolbar-registry.ts), so the menu and the rail say the same thing twice.
  "view.progress-spotlight": "progress",
  "view.bars": "bars",
  "view.font-row": "font",
  // View > Chart Box Template (Help v26 pages.txt:2119, dialog at :29783-29795).
  "view.chart-box": "chartBox",
  "view.preferences": "settings",
  "view.line-numbers": "lineNumbers",
  "view.title-bar": "table",
  "view.menu-bar": "workspace",
  "view.status-bar": "details",
  "view.tool-rails": "tools",
  "view.expand-all": "expand",
  "view.collapse-all": "collapse",
  "view.collapse-to": "collapseTo",
  "view.zoom-in": "zoomIn",
  "view.zoom-out": "zoomOut",
  "view.fit": "fit",
  "view.toggle-wbs": "wbs",
  "view.toggle-gantt": "gantt",
  "view.toggle-details": "panels",
  "view.top-table": "table",
  "view.top-table-gantt": "gantt",
  "view.top-network": "network",
  // Help Ch.7 p.37-38 of 48: the same spreadsheet surface, shown in the top layout instead of the bottom.
  "view.top-usage-spreadsheet": "table",
  // Help Ch.7 p.22: View ▸ Activity Network ▸ Activity Network Options opens the layout dialog.
  "view.activity-network": "network",
  "view.network-options": "settings",
  "view.bottom-details": "activity",
  "view.bottom-trace": "tracking",
  "view.bottom-usage-spreadsheet": "activity",
  "view.bottom-usage-profile": "activity",
  "view.bottom-none": "close",
  // Help Ch.9's register edits the pair of Layout windows (Top and Bottom), so it carries the
  // split-panel glyph the shell already uses for that pair rather than a new path.
  "view.tracking-layouts": "panels",
  "view.calendar": "calendar",
  "view.close-window": "close",
  "view.windows": "workspace",
  // WS-011: the flyout groups the open windows, and its two tiling rows are the split-panel and
  // side-by-side glyphs the shell already draws for those shapes; merging collapses them back.
  "view.tab-groups": "group",
  "view.tab-groups.horizontal": "panels",
  "view.tab-groups.vertical": "columns",
  "view.tab-groups.merge": "collapse",
  // Project
  "project.activities": "gantt",
  "project.settings": "project",
  // Help p.68's Set Default Project acts on the project itself, so it reuses the
  // project glyph the properties row carries instead of inventing a second one.
  "project.set-default": "project",
  "project.add-wbs": "wbs",
  "project.add-activity": "plus",
  "project.edit-activity": "edit",
  "project.relationships": "link",
  "project.additional-activities": "activity",
  "project.schedule": "calendar",
  "project.schedule-options": "settings",
  "project.formula": "fill",
  "project.reference": "book",
  "project.assign-resources": "assignment",
  "project.predecessors": "link",
  "project.successors": "network",
  "project.level": "resource",
  "project.baseline": "baseline",
  "project.compare": "compare",
  "project.progress": "progress",
  // Organization — project-scoped organizational data
  "org.resources": "resource",
  "org.roles": "roles",
  "org.calendars": "calendar",
  "org.dictionaries": "book",
  "org.obs": "group",
  // Enterprise
  "enterprise.projects": "project",
  "enterprise.resources": "resource",
  "enterprise.assignments": "assignment",
  "enterprise.roles": "roles",
  "enterprise.calendars": "calendar",
  "enterprise.udfs": "columns",
  "enterprise.forms": "forms",
  "enterprise.ai-workbench": "control",
  // Help's Edit flyouts and the Tools/Project rows the parity audit added.
  "edit.add": "plus",
  "edit.add.activity": "activity",
  "edit.add.wbs": "wbs",
  "edit.assign": "assignment",
  "edit.assign.resources": "resource",
  "edit.assign.roles": "roles",
  "edit.assign.activity-codes": "book",
  "edit.assign.predecessors": "link",
  "edit.assign.successors": "unlink",
  "project.wbs": "wbs",
  "project.thresholds": "thresholds",
  // Help p.44's Project window rows reuse the one window→glyph table, so a
  // destination looks the same in the menu, on the navigation rail and on the
  // toolbar instead of getting a second glyph per surface.
  "project.assignments-window": WORKSPACE_WINDOW_ICONS.assignments,
  "project.expenses-window": WORKSPACE_WINDOW_ICONS.expenses,
  "project.documents-window": WORKSPACE_WINDOW_ICONS.documents,
  "project.issues-window": WORKSPACE_WINDOW_ICONS.issues,
  "project.risks-window": WORKSPACE_WINDOW_ICONS.risks,
  // Tools
  "tools.schedule": "clock",
  "tools.check-schedule": "check",
  // The Level Resources dialog carries the Tools > Schedule calendar glyph.
  "tools.level-resources": "calendar",
  // CB-17: Help p.488 Tools > Summarize rolls WBS values up the hierarchy, so the row carries
  // the WBS glyph. Its two scope children carry the glyphs of the project set they act on:
  // the open project tabs and the whole enterprise.
  "tools.summarize": "wbs",
  "tools.summarize.open-projects": "folder",
  "tools.summarize.all-projects": "organization",
  "tools.apply-actuals": "tracking",
  // Help's Project Checker is a check, and the glyph already means that here.
  "tools.project-checker": "check",
  "tools.update-progress": "progress",
  // Help's Top Down Estimation starts from a WBS element — "In the WBS field, click the Browse
  // button to select the WBS element whose activities you want to estimate." (pages.txt:24378) —
  // and spreads the units down that element's activities, so the row carries the WBS glyph the
  // Tools rails already use rather than inventing a near-duplicate path.
  "tools.top-down-estimation": "wbs",
  // Help's Store Period Performance runs on the Progress window's period section,
  // so it carries that window's glyph rather than inventing a new one.
  "tools.period-performance": "progress",
  // Ch.12's "Administer Job Services option" says what the row does: it lets a profile
  // "set up the Apply Actuals, Batch Reports, Export, Schedule, and Summarize services to
  // run at specific time intervals using the Job Service" (engineering pages.txt:26219-26221).
  // A time interval is the clock glyph the Tools rails already carry for Schedule, so the row
  // reuses it rather than inventing a near-duplicate path.
  "tools.job-services": "clock",
  // Help's Tools > Global Change is a bulk edit over the activity table. The shell has no
  // bulk-edit glyph, so the row carries the Tools glyph the tool rails already use instead
  // of inventing a near-duplicate path.
  "tools.global-change": "tools",
  // Tools > Disable Auto-Reorganization holds the painted row order still, so it carries the held-rows
  // glyph rather than a generic settings wheel.
  "tools.auto-reorg": "holdOrder",
  "tools.monitor-thresholds": "thresholds",
  "tools.issue-navigation": "issues",
  // Tools ▸ Approvals is the fly-out Ch.2's command table prints (pages.txt:3830) and Ch.11 opens
  // with "Choose Tools, Approvals, Status Updates."; the parent carries the check glyph because the
  // fly-out's whole purpose is to approve, and its Status Updates row carries the progress glyph
  // because every card in it proposes a progress value for an activity.
  "tools.approvals": "check",
  "tools.approvals.status-updates": "progress",
  "tools.forms": "forms",
  "tools.search": "find",
  "tools.preferences": "settings",
  "tools.reports": "reports",
  // CB-15: Help p.16 turns Tools > Reports into a flyout and lists Tools > Publish
  // with three children; each row gets the icon of the surface it stands for.
  "tools.reports.window": "reports",
  "tools.reports.groups": "group",
  "tools.reports.batch": "reports",
  "tools.publish": "export",
  "tools.publish.site": "workspace",
  "tools.publish.activity-layouts": "columns",
  "tools.publish.tracking-layouts": "tracking",
  "tools.import-export": "exchange",
  "tools.backup": "backup",
  "tools.generate-report": "reports",
  "tools.language": "language",
  "tools.help": "help",
  "help.local": "help",
  // Help v26 (p.46) also documents Online Help; it runs the context-help command,
  // so the row shares the help glyph instead of inventing a second one.
  "help.online": "help",
  // Admin
  "admin.window": "settings",
  "admin.preferences": "settings",
  "admin.language": "language",
  "admin.calendar": "calendar",
  "admin.users": "roles",
  "admin.security": "administration",
  "admin.permissions": "administration",
  "admin.categories": "group",
  "admin.udfs": "columns",
  "admin.currencies": "money",
  "admin.periods": "calendar",
  "admin.audit": "book",
  "admin.recovery": "backup",
  // Help
  "help.shortcuts": "help",
  "help.context": "help",
  "help.about": "help",
};

/**
 * Resolve the icon for a menu entry.
 *
 * Window entries and the View menu's generated toggle/theme rows carry dynamic
 * ids, so those families are resolved structurally; the fixed commands come
 * from the exact map above. Separators return `undefined` and render no icon.
 */
export function desktopMenuIcon(id: string): WorkspaceIconName | undefined {
  if (id.startsWith("window.")) {
    return WORKSPACE_WINDOW_ICONS[id.slice("window.".length) as WorkspaceMenuKey];
  }
  // CB-64: the rail family rows are generated from the toolbar document, so they resolve structurally like the
  // command-strip toggles beside them rather than through the exact map above.
  if (id.startsWith("view.toolbar-") || id.startsWith("view.rail-toolbar-") || id.startsWith("view.theme-")) {
    return "workspace";
  }
  // File > Recent Projects rows are named after the projects themselves.
  if (id.startsWith("file.recent.")) {
    return "folder";
  }
  return MENU_ITEM_ICONS[id];
}
