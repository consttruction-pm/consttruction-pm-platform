import { HELP_REGISTRY, WORKSPACE_MENU_HELP } from "./help-registry.js";
import type { OfficialHelpTopic } from "./help-registry.js";
import type { WorkspaceMenuKey } from "./workspace-model.js";

/**
 * Command → official P6 Professional V26 Help topic.
 *
 * The map points at a traceability row (`docs/traceability/engineering-v26.json`)
 * and resolves to that row's recorded topic. Nothing here invents a title or a
 * URL: a command either has an evidence-backed topic or is listed as having no
 * official topic, with the reason. The shortcuts dialog links every mapped
 * command, and the coverage test fails if a command silently loses its mapping.
 */
export const COMMAND_HELP_ROWS: Readonly<Record<string, string>> = Object.freeze({
  // Navigation destinations, aligned with WORKSPACE_MENU_HELP.
  "nav.activities": "ENG-WS-SCHEDULE",
  "nav.wbs": "ENG-WS-WBS",
  "nav.projects": "ENG-WS-PROJECTS",
  "nav.resources": "ENG-WS-RESOURCES",
  "nav.assignments": "ENG-WS-RESOURCE-USAGE",
  "nav.roles": "ENG-WS-ROLES",
  "nav.calendars": "ENG-WS-CALENDARS",
  "nav.cost": "ENG-WS-EXPENSES",
  "nav.expenses": "ENG-WS-EXPENSES",
  "nav.documents": "ENG-WS-DOCUMENTS",
  "nav.reports": "ENG-WS-REPORTS",
  "nav.tracking": "ENG-WS-TRACKING",
  "nav.progress": "ENG-WS-TRACKING",
  "nav.control": "ENG-WS-TRACKING",
  "nav.issues": "ENG-WS-ISSUES",
  "nav.risks": "ENG-WS-RISKS",
  "nav.thresholds": "ENG-WS-THRESHOLDS",
  "nav.settings": "ENG-WS-ADMIN",
  "nav.administration": "ENG-WS-ADMIN",
  "nav.exchange": "ENG-WS-EXCHANGE",

  // Planning and activities.
  "planning.add-activity": "ENG-WS-ACTIVITY-TABLE",
  "planning.add-wbs": "ENG-WS-WBS",
  "planning.collapse-to": "ENG-WS-WBS",
  "project.add-activity": "ENG-WS-ACTIVITY-TABLE",
  "activity.edit": "ENG-WS-DETAILS",
  "activity.predecessors": "ENG-WS-RELATIONSHIPS",
  "activity.successors": "ENG-WS-RELATIONSHIPS",
  "assign.activity": "ENG-WS-RESOURCE-USAGE",
  "assignments.create": "ENG-WS-RESOURCE-USAGE",

  // Editing.
  // CB-32: Dissolve is Help's activity command whose effect is relationship surgery
  // (pages.txt:2920-2926, 11283-11300), so its help target is the Relationships surface
  // beside edit.link/edit.unlink rather than the WBS page the retired reading pointed at.
  "edit.dissolve": "ENG-WS-RELATIONSHIPS",
  "edit.fill-down": "ENG-WS-ACTIVITY-TABLE",
  "edit.link": "ENG-WS-RELATIONSHIPS",
  "edit.unlink": "ENG-WS-RELATIONSHIPS",
  "edit.redo": "ENG-WS-LAYOUTS",
  "edit.undo": "ENG-WS-LAYOUTS",
  "edit.select-all": "ENG-WS-SELECTION",

  // Layout, grouping, filters and display.
  "layout.bars": "ENG-WS-GANTT-BARS",
  "layout.columns": "ENG-WS-ACTIVITY-TABLE",
  "layout.filters": "ENG-WS-FILTERS",
  "layout.font-row": "ENG-WS-LAYOUTS",
  "layout.group-sort": "ENG-WS-GROUPING",
  "layout.group-wbs": "ENG-WS-WBS",
  "layout.open": "ENG-WS-LAYOUTS",
  "layout.save": "ENG-WS-LAYOUTS",
  "layout.save-as": "ENG-WS-LAYOUTS",
  "layout.timescale": "ENG-WS-GANTT",
  "display.collapse-all": "ENG-WS-GANTT",
  "display.collapse-to": "ENG-WS-GANTT",
  "display.expand-all": "ENG-WS-GANTT",
  "display.fit": "ENG-WS-GANTT",
  "display.gantt": "ENG-WS-GANTT",
  "display.zoom-in": "ENG-WS-GANTT",
  "display.zoom-out": "ENG-WS-GANTT",
  "view.collapse-all": "ENG-WS-GANTT",
  "view.collapse-to": "ENG-WS-GANTT",
  "view.expand-all": "ENG-WS-GANTT",

  // Bottom panes.
  "bottom.details": "ENG-WS-DETAILS",
  "bottom.trace": "ENG-WS-TRACE-LOGIC",
  "bottom.usage-profile": "ENG-WS-USAGE-PROFILE",
  "bottom.usage-spreadsheet": "ENG-WS-USAGE-PROFILE",

  // Top panes (WS-003). Help Ch.2's "Top Layout Toolbar" table (engineering-v26 pages.txt:6005-6080, printed
  // pp.78-79 of 93) names the panes but is a toolbar reference, not a command topic, so each rail button cites
  // the same topic its pane's own command cites: the table, Gantt and network views, the relationship-line
  // topic, and the usage surface the bottom spreadsheet already uses.
  "top.table": "ENG-WS-ACTIVITY-TABLE",
  "top.gantt": "ENG-WS-GANTT",
  "top.network": "ENG-WS-NETWORK",
  "top.relationships": "ENG-WS-GANTT-RELATIONSHIPS",
  "top.usage-spreadsheet": "ENG-WS-USAGE-PROFILE",

  // Critical path and scheduling.
  "critical.collapse-all": "ENG-WS-CRITICAL-PATH",
  "critical.expand-all": "ENG-WS-CRITICAL-PATH",
  "tools.schedule": "ENG-WS-SCHEDULE",
  "tools.run-schedule": "ENG-WS-SCHEDULE",
  "project.schedule-options": "ENG-WS-SCHEDULE",
  // Help p.34's Check Schedule dialog sits inside the "Scheduling Projects"
  // topic (chapter "Checking Schedules"), which is the recorded evidence row.
  "tools.check-schedule": "ENG-WS-SCHEDULE",
  // Help v26 ch.6's Level Resources dialog is the "Leveling Resources" topic.
  "tools.level-resources": "ENG-WS-LEVELING",
  // The same dialog reached through its command id, which is how the shortcut
  // catalogue (Help's <Shift>+<F9> chord, ENG-KEY-K133) dispatches it.
  "dialog.level-resources": "ENG-WS-LEVELING",
  // Help's F1 on the Monitor Thresholds dialog lands on the thresholds topic, the same page that
  // carries the dialog reference printed p.103 of 187.
  "dialog.monitor-thresholds": "ENG-WS-THRESHOLDS",
  "project.baselines": "ENG-WS-BASELINES",

  // Dictionaries and tools.
  "dict.activity-codes": "ENG-WS-ACTIVITY-CODES",
  "dict.project-codes": "ENG-WS-PROJECTS",
  "dict.resource-codes": "ENG-WS-RESOURCES",
  // ADM-004p: Help documents the window inside the same activity-code chapter it puts
  // pp.145-148 in ("Defining Global Activity Codes and Values and Values Colors"), so its F1
  // lands on the activity-codes topic rather than on a page invented for it.
  "dict.global-codes": "ENG-WS-ACTIVITY-CODES",
  "tools.formula": "ENG-WS-UDF",
  "tools.options": "ENG-WS-ADMIN",
  "tools.reference": "ENG-WS-ACTIVITY-CODES",
  // The command runs on the Progress window's stored-period section, whose window
  // row in WORKSPACE_MENU_HELP is ENG-WS-TRACKING.
  "tools.period-performance": "ENG-WS-TRACKING",

  // Create verbs.
  "calendars.create": "ENG-WS-CALENDARS",
  "documents.create": "ENG-WS-DOCUMENTS",
  "expenses.create": "ENG-WS-EXPENSES",
  "issues.create": "ENG-WS-ISSUES",
  "resources.create": "ENG-WS-RESOURCES",
  "risks.create": "ENG-WS-RISKS",
  "roles.create": "ENG-WS-ROLES",
  "thresholds.create": "ENG-WS-THRESHOLDS",

  // Project and interchange.
  "project.additional-activities": "ENG-WS-PROJECTS",
  "project.interchange": "ENG-WS-EXCHANGE",
  "project.properties": "ENG-WS-PROJECTS",
  "action.details": "ENG-WS-DETAILS",

  // Reports, printing and publishing.
  "reports.open": "ENG-WS-REPORTS",
  "reports.tracking": "ENG-WS-REPORTS",
  "reports.wizard": "ENG-WS-REPORTS",
  // CB-15: the wizard dialog itself, the Reports flyout rows and the two rail rows
  // whose contract is missing all point at the same traceability row.
  "dialog.report-wizard": "ENG-WS-REPORTS",
  "reports.groups": "ENG-WS-REPORTS",
  "reports.batch": "ENG-WS-REPORTS",
  "print.page-setup": "ENG-WS-REPORTS",
  // Help p.66 binds File > Page Setup to the same dialog the rail button opens.
  "dialog.page-setup": "ENG-WS-REPORTS",
  "print.print": "ENG-WS-REPORTS",
  "file.print": "ENG-WS-REPORTS",
  // Help p.66's Print Setup opens the operating system's printer dialog, which in
  // the browser is the print sheet file.print already reaches - same print topic.
  "print.print-setup": "ENG-WS-REPORTS",
  "file.print-setup": "ENG-WS-REPORTS",
  "publish.pdf": "ENG-WS-REPORTS",
  // Help v26 File > Select Project Portfolio (Alt-F, L, pages.txt:2062) is the portfolio
  // picker; its evidence row is the Portfolios surface, which is where Help's own topic lives.
  "file.select-portfolio": "ENG-WS-PORTFOLIOS",

  // Administration and enterprise.
  "admin.calendar": "ENG-WS-CALENDARS",
  "admin.categories": "ENG-WS-UDF",
  // G57530-01 §6 pp. 52-53: Admin > Currencies is the administration currency
  // dialog, so it resolves through the administration row like its siblings.
  "admin.currencies": "ENG-WS-ADMIN",
  "admin.udfs": "ENG-WS-UDF",
  "admin.permissions": "ENG-WS-ADMIN",
  "admin.settings": "ENG-WS-ADMIN",
  "enterprise.audit": "ENG-WS-ADMIN",
  // CB-34: "enterprise.currencies" mapped here is gone with the invented rail row it served.
  // Help v26 puts Currencies under Admin (pages.txt:30247-30249, :4148, Alt-A, C at :2204), and
  // admin.currencies above carries that row; an Enterprise-scoped currency command is not a
  // Help command, so no map entry replaces the removed "enterprise.currencies".
  "enterprise.security": "ENG-WS-ADMIN",
  "enterprise.udfs": "ENG-WS-UDF",
  "enterprise.users": "ENG-WS-ADMIN",
});

/**
 * Commands that intentionally have no official topic. Each is a CUBI shell
 * affordance that P6 Professional Help does not document, so the dialog offers
 * no Help link instead of citing a page that would not answer the question.
 */
export const NO_OFFICIAL_TOPIC: Readonly<Record<string, string>> = Object.freeze({
  "action.assistant": "CUBI assistant panel; no P6 Professional topic documents it",
  "action.comments": "CUBI collaboration surface; not a P6 Professional window",
  "action.help": "Opens CUBI's own Help; it is the destination, not a documented command",
  "action.notes": "CUBI notebook pane; not a P6 Professional window",
  "action.proposals": "CUBI proposal workflow; not a P6 Professional window",
  "admin.language": "CUBI language preference; not a P6 Professional command",
  "bottom.none": "CUBI-empty bottom pane; no P6 Professional topic",
  "display.fullscreen": "Browser fullscreen; no P6 Professional topic",
  "display.panels": "CUBI panel chrome; no P6 Professional topic",
  // Help p.43 (Using Hot Keys) binds Alt+F, X to File > Exit, but that page is a
  // key list rather than a command topic, and no traceability row carries it.
  // CUBI's Exit leaves the browser module for the product home instead of closing
  // a desktop application, so the row states the divergence instead of citing a
  // page that does not describe it.
  "file.exit": "File > Exit is listed on Help's hot-key page, not a command topic; CUBI's Exit leaves the browser module for the product home",
  "edit.find": "Help v26 lists Edit > Find / Ctrl+F with the active-window sentence on printed pp.30 and 63 (pages.txt:3011-3015, 5056-5060), but the traceability set carries no command topic for it",
  "edit.find-next": "Help v26 lists Edit > Find Next / F3 on printed pp.30 and 63 (pages.txt:3026-3029, 5070-5073) as repeating the criteria from the Find dialog box; the traceability set carries no command topic for it",
  "edit.cut": "P6 Professional Help records no Cut Activity topic in the traceability set; the command is contracted by CUBI's activity-operations API",
  "edit.copy": "P6 Professional Help records no Copy Activity topic in the traceability set; the command is contracted by CUBI's activity-operations API",
  "edit.paste": "P6 Professional Help records no Paste Activity topic in the traceability set; the command is contracted by CUBI's activity-operations API",
  "edit.delete": "P6 Professional Help records no Delete Activity topic in the traceability set; the command is contracted by CUBI's activity-operations API",
  "find.find": "Help v26 prints the Find Toolbar's Find row with the window column All on printed p.30 (pages.txt:3011-3015); the traceability set carries no command topic for it",
  "find.next": "Help v26 prints the Find Toolbar's Find Next row with the window column All on printed p.30 (pages.txt:3026-3029); the traceability set carries no command topic for it",
  "forms.open": "CUBI forms catalogue; not a P6 Professional command",
  "help.about": "CUBI About dialog; not a P6 Professional window",
  "help.context": "CUBI's F1 entry point; the topic it opens comes from the active window's traceability row",
  "help.documentation": "Opens CUBI's own documentation page, which is the destination rather than a P6 Professional command",
  // ADM-004b: Help ch.12 printed p.8 of 49 and ch.14 printed p.108 make the Admin Preferences
  // Online Help URL the destination of Help > Online Help; the traceability set compiled from
  // docs/traceability/*.json has no command topic for that administrator-configured URL.
  "help.online": "Help Ch.12 names the Online Help URL in Admin Preferences as this row's destination (printed p.8 of 49; Ch.14 p.108); the traceability set records no command topic for that stored URL",
  "help.shortcuts": "CUBI shortcut dialog; not a P6 Professional window",
  "layout.line-numbers": "CUBI table option; no P6 Professional topic",
  "nav.all": "CUBI window chooser; no single P6 Professional topic",
  "nav.backup": "CUBI backup surface; P6 Professional Help documents no matching page",
  "prefs.user": "CUBI user preferences; no P6 Professional topic",
  "project.close": "Window close is browser chrome, not a P6 Professional command",
  // Help v26 documents both wizards in detail — the File-menu rows at pages.txt:2832 ("Starts the
  // Check In wizard. Use the Check In wizard to check in open projects you currently have checked
  // out.") and :2849 ("Starts the Check Out wizard. Use the Check Out wizard to check out any open
  // project."), the Action-toolbar rows at :4062 and :4066, and the step-by-step procedure in Ch.13
  // (printed pp.1-4) — but the traceability set carries no command topic row for the exchange and no
  // Oracle Help URL for it has been verified, so these rows state the corpus basis instead of citing
  // ENG-WS-EXCHANGE, which is the Import/export page. The behaviour is contracted by the served
  // p6-remote-exchange.v1 routes and witnessed in tests/test_remote_exchange_production_composition.py.
  "project.check-in": "Help v26 File > Check In (pages.txt:2832, Ch.13 printed pp.1-4) but the traceability set records no command topic row for it; the wizard runs on the served p6-remote-exchange.v1 routes",
  "project.check-out": "Help v26 File > Check Out (pages.txt:2849, Ch.13 printed pp.1-4) but the traceability set records no command topic row for it; the wizard runs on the served p6-remote-exchange.v1 routes",
  "project.close-all": "Close All clears the browser-local project tabs and returns to the project register; the traceability set records no command topic for it",
  // Help p.68 lists Project > Set Default Project as a toolbar row and records no
  // command topic for it, so the row states the divergence instead of citing a
  // page that does not describe it.
  "project.set-default": "Help p.68 lists Project > Set Default Project but records no command topic for it; CUBI stores the choice per user in this browser",
  "publish.excel": "CUBI spreadsheet export; no P6 Professional topic",
  "publish.web": "CUBI web publishing; no P6 Professional topic",
  "tools.refresh": "CUBI data refresh; P6 Professional Help documents no matching command",
  // Help v26 Ch.11 writes the Global Change procedure ("Choose Tools, Global Change") and the
  // hot-key page binds Alt-T, G, but the traceability set carries no command topic row for
  // either, so the shell cannot cite a page it has no row for. The register's own evidence —
  // the served endpoints, the catalogue bounds and the drive — is recorded in
  // docs/workspace/evidence/line3-audit-followup-2026-12-07/global-change-definition-register.md.
  "tools.global-change": "Help Ch.11 names Tools > Global Change but the traceability set records no command topic for it; the register is evidenced in the line 3 global-change witness",
  // Help v26 Ch.11 writes both entrances of the switch ("With any window active, choose Tools, Disable
  // Auto-Reorganization", engineering pages.txt:24321, and the Tools toolbar button at :24323) and the
  // hot-key table binds <Shift>+<F12> (:2263), yet the traceability set carries no topic row for the
  // command, so the shortcuts dialog links no page for it. The shipped behaviour is
  // apps/web/src/workspace-auto-reorg.ts, measured by workspace-auto-reorg.test.ts.
  "tools.auto-reorg": "Help Ch.11 names Tools > Disable Auto-Reorganization and its toolbar button but the traceability set records no command topic for it; the switch itself ships in workspace-auto-reorg.ts",
  // Help v26 gives Tools > Monitor Thresholds a dialog page of its own ("Monitor Thresholds dialog
  // box", engineering-v26 pages.txt:33364-33375, printed p.103 of 187) and a procedure
  // ("To monitor all thresholds at once", :16862-16880, printed pp.46-47 of 61), and the shell
  // renders all five named controls from that page. The traceability set still carries no command
  // topic row for it, so the command cannot cite a row it does not have; the behaviour is
  // contracted by the served p6-thresholds register and witnessed by e2e/monitor-thresholds-v26.mjs.
  "tools.monitor-thresholds": "Help names the dialog at pages.txt:33364 and the procedure at :16862, but the traceability set records no command topic row for it; the window runs on the served threshold register",
  // Help's hot-key page (printed p.16) binds Alt-T, Z to Tools > Summarize and its fly-outs to
  // Open Projects / All Projects, and the roll-up procedure is described in the summary-service
  // chapter, but the traceability set carries no command topic row for either. The behaviour is
  // contracted by the served p6-summarize.v1 register instead.
  "tools.summarize": "Help's hot-key page names Tools > Summarize but the traceability set records no command topic for it; the roll-up runs on the served p6-summarize.v1 register",
  // Help v26 names the entrance ("Choose Tools, Job Services.", engineering pages.txt:23579, on the
  // Alt-T, J chord at :2182) and gives the dialog box two documented tabs — "Job Details tab - Job
  // Services dialog box (P6 Professional Only)" at :32792 and "Job Options tab - …" at :32846 — but the
  // traceability set compiled from docs/traceability/*.json carries no command topic row for it, so the
  // command cannot cite a URL it does not have. The shipped behaviour is apps/web/src/workspace-job-
  // services.ts over the served p6-job-services.v1 register.
  "tools.job-services": "Help Ch.11 names Tools > Job Services (engineering pages.txt:23579) and Ch.14 documents its Job Details and Job Options tabs (:32792, :32846), but the traceability set records no command topic for it; the window runs on the served p6-job-services.v1 register",
  // PUB-001: Help Ch.10 "Publishing Project Web sites" (printed pp.1-5 of 5) describes the Project
  // Web Site Publisher; the traceability set compiled from docs/traceability/*.json has no command
  // topic row for it, so the command cannot cite a URL it does not have. The shipped behaviour is
  // apps/web/src/workspace-project-website.ts over the served p6-project-website.v1 register.
  "tools.publish.site": "Help Ch.10 names Tools > Publish > Project Web Site (printed pp.2-5 of 5), but the traceability set records no command topic for it; the window runs on the served p6-project-website.v1 register",
  // Help v26 Ch.6 writes the procedure ("Choose Tools, Apply Actuals", printed "Page 16 of 61"
  // and "Page 17 of 61" for the recalculation switch) and Ch.14 describes the dialog box
  // itself (printed "Page 12 of 187"). The write itself is gated by the Admin > Project
  // "Apply Actuals" option, read out of G57530-01 at chunk 489 of the committed v26 text.
  "tools.project-checker": "Help Ch.11 'Project Checker' (printed Page 29-31 of 31, pages.txt indices 452-454) with the dialog fields in Ch.14 'Project Checker Dialog Box' (printed Page 116 of 187, index 637); access follows Ch.11's SQLite sentence — any user — and POST /run changes no project row, so the route requires only the project read",
  "tools.apply-actuals": "Help Ch.6 'Apply actuals' (printed Page 16-17 of 61) with the dialog fields in Ch.14 (printed Page 12 of 187); the option that authorizes the write is Admin > Project 'Apply Actuals' (G57530-01, chunk 489)",
  "workspace.refresh": "CUBI data refresh; P6 Professional Help documents no matching command",
  // Help v26 Ch.9 writes the procedure ("Choose Enterprise, Tracking, then choose View, Layout,
  // Open", printed "Page 3 of 10", with the Display Options route on the same page) and the
  // chapter's Save As, Export and Import rows work inside that dialog. The traceability set has no
  // command topic row for it — ENG-WS-TRACKING is the Tracking window's row, not this register's —
  // so the shell states the divergence instead of citing a page about another surface. The
  // register's contract is the served p6-tracking-layout.v1 routes.
  "view.tracking-layouts": "Help Ch.8 (printed p.2) names View > Layout > Open for the tracking-layout register but the traceability set records no command topic for it; the register runs on the served p6-tracking-layout.v1 routes",
  // CB-69: Help carries Progress Spotlight as a Ch.6 procedure ("To turn on Progress Spotlight",
  // engineering pages.txt:15039-15112) and as two catalogue rows — the Tools toolbar icon at
  // :3155-3162 and the View menu row at :5751-5752 — but the traceability set has no command topic row
  // for it. ENG-WS-GANTT is the Gantt Chart view's row, the surface the band is painted on; citing it
  // here would claim a spotlight topic that Help's own page does not carry, so the row says so.
  "tools.progress-spotlight": "Help Ch.6 documents the procedure (engineering pages.txt:15039-15112) and Ch.2's toolbar reference the icon (:3155-3162), but the traceability set records no command topic row for Progress Spotlight; the band is derived by spotlightWindow() in workspace-model.ts",
});

const TOPIC_BY_ROW = new Map(HELP_REGISTRY.map((entry) => [entry.id, entry.help]));

export type CommandHelp = { row: string; topic: OfficialHelpTopic };

/** The official topic for a command, or null when it is deliberately unmapped. */
export function commandHelp(command: string): CommandHelp | null {
  const row = COMMAND_HELP_ROWS[command];
  if (!row) return null;
  const topic = TOPIC_BY_ROW.get(row);
  return topic ? { row, topic } : null;
}

export function noTopicReason(command: string): string | null {
  return NO_OFFICIAL_TOPIC[command] ?? null;
}

/** The official topic for a window, through the menu-surface map. */
export function windowHelp(key: WorkspaceMenuKey): CommandHelp | null {
  const row = WORKSPACE_MENU_HELP[key];
  if (!row) return null;
  const topic = TOPIC_BY_ROW.get(row);
  return topic ? { row, topic } : null;
}
