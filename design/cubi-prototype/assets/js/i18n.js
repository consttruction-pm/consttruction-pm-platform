/* ==========================================================================
   CUBI prototype — UI strings (EN / FA) and locale-aware formatters
   Persian dates intentionally use the Gregorian calendar (ca-gregory) so the
   schedule matches Engineering data; Jalali display is an open product decision.
   ========================================================================== */

export const STR = {
  en: {
    "nav.workbench": "Workbench", "nav.engineering": "Engineering", "nav.enterprise": "Enterprise",
    "nav.scenario": "Scenario", "nav.reports": "Reports", "nav.ai": "CUBI AI",
    "nav.settings": "Settings", "nav.system": "Design system",

    "common.search": "Search", "common.searchPlaceholder": "Search projects, activities, commands",
    "common.cancel": "Cancel", "common.confirm": "Confirm", "common.close": "Close", "common.save": "Save",
    "common.apply": "Apply", "common.reset": "Reset", "common.edit": "Edit", "common.delete": "Delete",
    "common.viewAll": "View all", "common.add": "Add", "common.filter": "Filter", "common.columns": "Columns",
    "common.density": "Density", "common.comfortable": "Comfortable", "common.standard": "Standard",
    "common.compact": "Compact", "common.light": "Light", "common.dark": "Dark", "common.theme": "Theme",
    "common.language": "Language", "common.device": "Preview device", "common.desktop": "Desktop",
    "common.tablet": "Tablet", "common.mobile": "Mobile", "common.prototype": "Design prototype",
    "common.demoData": "Synthetic demo data — not production", "common.dataDate": "Data date",
    "common.status": "Status", "common.name": "Name", "common.start": "Start", "common.finish": "Finish",
    "common.duration": "Duration", "common.float": "Total float", "common.cost": "Cost",
    "common.pctComplete": "% complete", "common.activityId": "Activity ID", "common.activityName": "Activity name",
    "common.wbs": "WBS", "common.baseline": "Baseline", "common.predecessor": "Predecessor",
    "common.successor": "Successor", "common.type": "Type", "common.lag": "Lag", "common.resources": "Resources",
    "common.units": "Units", "common.rate": "Rate", "common.budget": "Budget", "common.actual": "Actual",
    "common.forecast": "Forecast", "common.variance": "Variance", "common.total": "Total",
    "common.project": "Project", "common.portfolio": "Portfolio", "common.period": "Period",
    "common.actions": "Actions", "common.details": "Details", "common.general": "General",
    "common.relationships": "Relationships", "common.costs": "Costs", "common.readOnly": "Read-only",
    "common.complete": "Complete", "common.active": "Active", "common.planned": "Planned",
    "common.critical": "Critical", "common.milestone": "Milestone", "common.summary": "Summary",
    "common.owner": "Owner", "common.region": "Region", "common.health": "Health",
    "common.onPlan": "On plan", "common.atRisk": "At risk", "common.healthy": "Healthy",
    "common.watch": "Watch", "common.notAvailable": "Not available", "common.locked": "Locked in demo",
    "common.demoOnly": "Design prototype — no data is written.", "common.more": "More actions", "common.moreViews": "More views",
    "common.of": "of", "common.showing": "Showing", "common.rows": "activities",
    "common.activities": "Activities", "common.role": "Role",
    "common.estimate": "Estimate", "common.verified": "Verified", "common.open": "Open",
    "common.print": "Print", "common.export": "Export", "common.selectAll": "Select all",
    "common.searchActivities": "Filter activities…", "common.all": "All", "common.clear": "Clear",
    "common.noResults": "No activities match this filter", "common.noResultsDesc": "Adjust the search or clear the status filter to see the schedule again.",

    "status.inControl": "In control", "status.watch": "Watch", "status.risk": "At risk",
    "status.complete": "Complete", "status.active": "Active", "status.planned": "Planned",

    "wb.greeting": "Good morning, Sara", "wb.eyebrow": "Personal workbench · Friday 20 November 2026",
    "wb.sub": "Your projects, reviews and decisions in one calm place. Continue where you left off.",
    "wb.resume": "Resume Northwind Rail — Activities", "wb.resumeMeta": "Controls Review v3 · 17 activities · data date 20 Nov 2026",
    "wb.resumeBtn": "Resume", "wb.brandline": "Beyond Borders. Built on Talent.",
    "wb.today": "Today", "wb.todaySub": "3 reviews, 2 decisions",
    "wb.agenda1": "Schedule health review", "wb.agenda1Meta": "Northwind Rail · with D. Whitfield",
    "wb.agenda2": "Approve October progress report", "wb.agenda2Meta": "Report R03 · draft",
    "wb.agenda3": "Resource levelling workshop", "wb.agenda3Meta": "Civil works · 90 min",
    "wb.envTitle": "Environments", "wb.envEngineering": "Engineering",
    "wb.envEngineeringDesc": "WBS, activities, Gantt, resources and control.",
    "wb.envEnterprise": "Enterprise", "wb.envEnterpriseDesc": "Portfolio, risk and executive reporting.",
    "wb.envAi": "CUBI AI", "wb.envAiDesc": "Evidence-linked analysis inside your current context.",
    "wb.envProjects": "3 projects", "wb.envPortfolio": "6 projects", "wb.envAssistant": "Always on",
    "wb.projects": "Pinned projects", "wb.projectsSub": "Selected by you",
    "wb.nextActions": "Next actions", "wb.nextActionsSub": "Sorted by impact",
    "wb.action1": "Review 4 activities with negative float", "wb.action1Meta": "Northwind Rail · civil works",
    "wb.action2": "Approve October progress report", "wb.action2Meta": "Draft R03 · ready for review",
    "wb.action3": "Resolve 2 over-allocated resources", "wb.action3Meta": "Piling Crew A · week 48",
    "wb.pulse": "Portfolio pulse", "wb.pulseSub": "EMEA infrastructure",
    "wb.pulseOnTrack": "On track", "wb.pulseRisk": "At risk", "wb.pulseOverrun": "Forecast overrun",
    "wb.pulseReports": "Reports due",

    "proj.nwx": "Northwind Rail Extension — Phase 2", "proj.harbour": "Harbour Water Treatment Upgrade",
    "proj.metro": "Metro Line C Systems Integration", "proj.coastal": "Coastal Flood Defence — Phase 3",
    "proj.airport": "Airport Terminal Baggage Systems", "proj.hydrogen": "Hydrogen Plant Civil Works",
    "proj.updated": "Updated 2 h ago", "proj.nextMilestone": "Next milestone",

    "eng.breadcrumb": "Workbench", "eng.projects": "Engineering",
    "eng.contract": "Contract", "eng.layout": "Layout", "eng.savedLayouts": "Saved layouts",
    "eng.dataDate": "Data date", "eng.baseline": "Baseline", "eng.currency": "Currency",
    "eng.askAi": "Ask CUBI", "eng.share": "Share", "eng.tabWbs": "WBS", "eng.tabActivities": "Activities",
    "eng.tabGantt": "Gantt", "eng.tabResources": "Resources", "eng.tabCosts": "Costs",
    "eng.tabProgress": "Progress", "eng.tabCalendars": "Calendars", "eng.tabReports": "Reports",
    "eng.viewTable": "Table", "eng.viewSplit": "Split", "eng.viewGantt": "Gantt",
    "eng.filterAll": "All", "eng.filterActive": "Active", "eng.filterCritical": "Critical",
    "eng.filterComplete": "Complete", "eng.groupBy": "Group by", "eng.sortBy": "Sort by",
    "eng.addActivity": "Add activity", "eng.columnsTitle": "Choose columns",
    "eng.columnsDesc": "Column choices are remembered per saved layout in production.",
    "eng.exportCsv": "Export CSV", "eng.deleteActivity": "Delete activity",
    "eng.openDetails": "Open details", "eng.addSuccessor": "Add successor", "eng.assignResource": "Assign resource",
    "eng.copyId": "Copy activity ID", "eng.setBaseline": "Set baseline", "eng.deleteBlocked": "Locked by schedule permissions",
    "eng.selectedCount": "{n} selected", "eng.rowsCount": "{n} activities", "eng.filteredFrom": "of {n}",
    "eng.detailsTitle": "Activity details", "eng.activityEditor": "Activity editor",
    "eng.editDisabled": "This prototype is read-only. Editing and saving are not connected to any system.",
    "eng.resTitle": "Resources and workload", "eng.resSub": "Demand against available capacity by period.",
    "eng.capacity": "Capacity", "eng.demand": "Demand", "eng.overallocated": "Over-allocated",
    "eng.assignments": "Assignments", "eng.units": "Units", "eng.rate": "Rate",
    "eng.costTitle": "Cost control", "eng.costSub": "Budget, earned value and forecast at the data date.",
    "eng.costAccounts": "Cost by WBS", "eng.eac": "Estimate at completion", "eng.vac": "Variance at completion",
    "eng.cpi": "Cost performance (CPI)", "eng.spi": "Schedule performance (SPI)",
    "eng.progressTitle": "Progress and performance", "eng.progressSub": "Planned, earned and forecast curves for the current baseline.",
    "eng.milestones": "Milestones", "eng.calendarsTitle": "Calendars",
    "eng.calendarsSub": "Working time and exceptions used by the demo schedule.",
    "eng.workingDays": "Working days", "eng.exceptions": "Exceptions",
    "eng.calendarNote": "Calendar calculations remain in the scheduling engine; this screen only presents them.",
    "eng.today": "Today", "eng.hierarchy": "Hierarchy", "eng.noSelection": "Select an activity to inspect it.",
    "eng.demoTitle": "Engineering demo project", "eng.demoSub": "Northwind Rail Extension — Phase 2",
    "eng.demoData": "Synthetic demo data — not production",

    "gantt.month": "Month", "gantt.week": "Week", "gantt.criticalPath": "Critical path",
    "gantt.baselineBar": "Baseline", "gantt.progressBar": "Progress", "gantt.milestoneLegend": "Milestone",
    "gantt.today": "Today", "gantt.float": "Float", "gantt.zoom": "Timescale",
    "gantt.relationships": "Relationships", "gantt.fit": "Fit", "gantt.showLinks": "Show links",

    "ent.title": "Enterprise portfolio", "ent.sub": "Read-only portfolio summary. Project detail stays in Engineering.",
    "ent.active": "Active projects", "ent.atRisk": "At risk", "ent.budget": "Portfolio budget",
    "ent.overrun": "Forecast overrun", "ent.curve": "Portfolio S-curve", "ent.curveSub": "Cumulative progress by portfolio value.",
    "ent.risk": "Top portfolio risks", "ent.riskSub": "Score = probability × impact",
    "ent.heatmap": "Risk and progress heatmap", "ent.heatmapSub": "Columns: progress bands · rows: risk bands",
    "ent.low": "Low", "ent.high": "High", "ent.spi": "SPI", "ent.cpi": "CPI",
    "ent.finishVar": "Finish variance", "ent.budgetM": "Budget (€M)", "ent.riskScore": "Risk",
    "ent.summaryNote": "Enterprise shows summary information only. It does not change Engineering schedules, permissions or baselines.",
    "ent.attention": "Attention needed", "ent.attentionSub": "Items requiring a management decision",
    "ent.openEngineering": "Open in Engineering", "ent.onlyDemo": "Only Northwind Rail has demo project data in this prototype.",
    "ent.month": "mo", "ent.projects": "projects",

    "scn.title": "Scenario comparison", "scn.sub": "Explore alternatives without changing approved project data.",
    "scn.simulation": "Simulation mode", "scn.base": "Baseline", "scn.scenario": "Scenario SC-03",
    "scn.assumptions": "Assumptions", "scn.assumptionsSub": "Toggle an assumption to see its illustrative effect.",
    "scn.assumptionNote": "Illustrative arithmetic for design review — not a scheduling engine.",
    "scn.finish": "Forecast finish", "scn.cost": "Total cost", "scn.peak": "Peak crew",
    "scn.critical": "Critical activities", "scn.riskScore": "Risk score", "scn.delta": "Change",
    "scn.apply": "Apply scenario…", "scn.applyTitle": "Apply this scenario?",
    "scn.applyBody": "Applying a scenario is a consequential action. In the product, it would require Planner permission, a recorded rationale, and confirmation before changing any baseline or live schedule.",
    "scn.applyConsequences": "The active baseline would be replaced after review.",
    "scn.applyConsequences2": "Affected activities and reports would be recalculated by the scheduling engine.",
    "scn.applyDemo": "This design prototype does not change any project data.",
    "scn.applied": "Simulation only — no project data was changed.",
    "scn.permission": "Requires Planner permission · you have it in this demo",
    "scn.impact": "Impact by WBS", "scn.costDelta": "Cost change",
    "scn.baselineName": "Approved baseline v12", "scn.assumptionDays": "days", "scn.current": "Current scenario",

    "rep.title": "Reports", "rep.sub": "Formal, evidence-led output for review and distribution.",
    "rep.reportTitle": "Monthly Project Controls Report", "rep.period": "Reporting period",
    "rep.revision": "Revision", "rep.preparedBy": "Prepared by", "rep.approvedBy": "Approved by",
    "rep.dataDate": "Data date", "rep.status": "Status", "rep.draft": "Draft for review",
    "rep.exec": "Executive summary", "rep.execText": "The project remains within the approved cost envelope but carries emerging schedule pressure in civil works. Piling production is forecast five working days beyond baseline, and site utilities diversion is tracking with zero total float. Steel erection remains the controlling path to substantial completion.",
    "rep.execText2": "Earned value at the data date is €7.58M against €7.72M actual cost (CPI 0.98) and 38% planned progress against 34% earned (SPI 0.96). Two mitigation options are under review in Scenario SC-03; neither has been applied.",
    "rep.kpiEv": "Earned value", "rep.kpiAc": "Actual cost", "rep.kpiCpi": "CPI", "rep.kpiSpi": "SPI",
    "rep.curve": "Figure 1 — Progress S-curve", "rep.costFig": "Figure 2 — Cost performance (€M)",
    "rep.wbsTable": "Table 1 — Progress and cost by WBS", "rep.milestoneTable": "Table 2 — Milestones",
    "rep.footnotes": "Footnotes: EV and AC are computed by the project-controls engine from approved progress and cost records. Values shown are synthetic demo data. Dates use the project calendar. Percent complete is duration-based for activities and cost-weighted for WBS summaries.",
    "rep.footnote1": "1. EV = earned value. AC = actual cost. Variance = EV − AC.",
    "rep.footnote2": "2. Forecast values are illustrative and do not modify the approved baseline.",
    "rep.generated": "Generated from demo data at 09:42 · Design prototype",
    "rep.exportNote": "Export is disabled in the design prototype.",
    "rep.milestone": "Milestone", "rep.forecastDate": "Forecast date", "rep.baselineDate": "Baseline date",
    "rep.statusCol": "Status", "rep.varianceCol": "Variance",
    "rep.periodOpt": "October 2026", "rep.template": "Template", "rep.templateExec": "Executive summary",
    "rep.templateDetail": "Detailed technical",

    "ai.title": "CUBI AI Assistant", "ai.sub": "Professional, evidence-linked analysis. It never invents project state.",
    "ai.name": "CUBI Assistant", "ai.role": "Project controls analyst", "ai.verified": "Verified",
    "ai.context": "Context", "ai.contextProject": "Northwind Rail · Engineering",
    "ai.contextSelection": "Selected: A220 Piling and foundations",
    "ai.contextData": "17 activities · data date 20 Nov",
    "ai.threads": "Threads", "ai.newThread": "New analysis",
    "ai.thread1": "Critical path review", "ai.thread1Meta": "Engineering · 12 min ago",
    "ai.thread2": "October progress commentary", "ai.thread2Meta": "Reports · yesterday",
    "ai.thread3": "Resource levelling options", "ai.thread3Meta": "Scenario · 2 days ago",
    "ai.sources": "Sources read", "ai.guardrails": "Guardrails",
    "ai.guard1": "Reads only what your permissions allow.",
    "ai.guard2": "Separates verified facts from inference.",
    "ai.guard3": "Asks before any consequential write.",
    "ai.guard4": "Never crosses projects or environments.",
    "ai.ask": "Ask about this project…", "ai.send": "Send",
    "ai.attach": "Attach", "ai.quick1": "Why is A240 critical?", "ai.quick2": "Show activities with negative float",
    "ai.quick3": "Summarise civil works risk", "ai.quick4": "Draft October commentary",
    "ai.userQ": "Why is A240 on the critical path, and what can we do about it?",
    "ai.answerLead": "A240 Steel erection is critical because it has zero total float and sits on the longest path from the data date to substantial completion.",
    "ai.finding": "Verified finding", "ai.findingText": "A240 starts 11 Jan 2027, after A220 and A230 both finish. Any delay to either predecessor moves A240 day-for-day. A300 procurement also drives its start.",
    "ai.evidence": "Evidence", "ai.inference": "Inference", "ai.inferenceText": "If piling finishes five working days late, A240 and the substantial completion milestone move by the same amount unless float is recovered elsewhere.",
    "ai.recommendation": "Recommendation", "ai.recommendationText": "Evaluate a second piling crew (Scenario SC-03) and resequence the track procurement. The scenario models 11 working days of recovery at +€397k.",
    "ai.uncertainty": "Estimate — scenario figures are illustrative until reviewed by scheduling.",    "ai.tools": "Read activities · Read relationships · Read calendar",
    "ai.sourcesCount": "{n} sources",
    "ai.proposal": "Proposed action", "ai.proposalType": "Proposal · not executed",
    "ai.proposalTitle": "Open Scenario SC-03 for review",
    "ai.proposalBody": "Compare the recovery option with the approved baseline. No data changes until you apply and confirm.",
    "ai.review": "Review scenario", "ai.dismiss": "Dismiss",
    "ai.actionTitle": "Open Scenario SC-03?", "ai.actionBody": "This opens the comparison view. It does not change the baseline or any activity.",
    "ai.actionConfirm": "Open comparison", "ai.actionDone": "Scenario opened in comparison mode — nothing was written.",
    "ai.permission": "Read and analyse allowed · write requires confirmation",
    "ai.contextAware": "Context-aware", "ai.compact": "Compact", "ai.expanded": "Expanded",
    "ai.readOnlyScope": "Scope: Northwind Rail Extension — Phase 2 · Engineering",
    "ai.disclaimer": "Answers are generated from the sources listed. Verify before acting on consequential decisions.",
    "ai.assistantNote": "CUBI AI is a professional assistant — no mascot, no generic chatbot persona.",

    "set.title": "Settings", "set.sub": "Appearance, language, accessibility and assistant behaviour.",
    "set.appearance": "Appearance", "set.appearanceDesc": "Theme, density and context accent.",
    "set.theme": "Theme", "set.themeDesc": "Titanium Light is the default professional surface. Deep Navy is the complete dark counterpart.",
    "set.density": "Density", "set.densityDesc": "Compact is designed for long engineering sessions; it never reduces text below 12.5px.",
    "set.accent": "Context accent", "set.accentDesc": "Engineering uses blue, Enterprise copper, Scenario violet.",
    "set.lang": "Language and region", "set.langDesc": "Interface language, numbers, dates and week start.",
    "set.uiLang": "Interface language", "set.uiLangDesc": "English and Persian are demonstrated end to end.",
    "set.numerals": "Numeral system", "set.numeralsDesc": "Follow the locale by default; do not force one system globally.",
    "set.native": "Locale numerals", "set.latin": "Latin numerals",
    "set.dateFormat": "Date format", "set.weekStart": "Week starts", "set.timezone": "Time zone",
    "set.access": "Accessibility", "set.accessDesc": "Motion, focus and contrast preferences.",
    "set.reducedMotion": "Reduce motion", "set.reducedMotionDesc": "Removes non-essential transitions. Respects the system preference by default.",
    "set.focusRing": "Always show focus ring", "set.focusRingDesc": "Useful for keyboard-first engineering workflows.",
    "set.assistant": "Assistant", "set.assistantDesc": "How CUBI AI behaves in your workspace.",
    "set.confirmWrites": "Always confirm writes", "set.confirmWritesDesc": "Consequential actions require an explicit confirmation step.",
    "set.compactDefault": "Start assistant compact", "set.compactDefaultDesc": "Keeps the assistant out of the way during dense scheduling work.",
    "set.contextAccent": "Match accent to environment", "set.contextAccentDesc": "Engineering blue, Enterprise copper, Scenario violet.",
    "set.saved": "Preferences saved locally in this prototype.",
    "set.about": "About this prototype", "set.aboutDesc": "Design-system demonstrator built from the approved CUBI specification. No production connection.",

    "sys.title": "CUBI design system", "sys.sub": "Semantic tokens and components used by every screen in this prototype.",
    "sys.colors": "Color and contrast", "sys.colorsDesc": "Contrast is measured against the surface it is used on. Logo cyan is reserved for the mark.",
    "sys.type": "Typography", "sys.typeDesc": "Inter for Latin, Vazirmatn for Persian. Tabular numbers for all data.",
    "sys.components": "Components", "sys.componentsDesc": "Variants and states used across the six environments.",
    "sys.icons": "Iconography", "sys.iconsDesc": "1.7px stroke, 24px grid. Directional icons mirror in RTL; charts and timelines do not.",
    "sys.spacing": "Spacing and density", "sys.spacingDesc": "4px base scale. Row heights change with density; text never drops below 12.5px.",
    "sys.states": "States", "sys.statesDesc": "Empty, loading, error and read-only patterns.",
    "sys.tokens": "Token examples", "sys.onSurface": "on surface",
    "sys.motion": "Motion", "sys.motionDesc": "Purposeful, brief and reduced-motion aware.",
    "sys.usage": "Usage", "sys.disabledWhy": "Disabled controls explain why they are unavailable.",
    "sys.openDialog": "Open confirmation dialog", "sys.showToast": "Show toast",
    "sys.openMenu": "Open context menu", "sys.emptyState": "Empty state",
    "sys.errorState": "Error state", "sys.loadingState": "Loading state",
    "sys.readOnlyState": "Read-only state", "sys.demoDialogTitle": "Confirm schedule update",
    "sys.demoDialogBody": "This example shows a consequential confirmation. Nothing is written in the prototype.",
    "sys.toastTitle": "Preference saved", "sys.toastMsg": "Your density choice applies to this device.",
    "sys.row1": "Activity row", "sys.row2": "Summary row", "sys.row3": "Selected row",
    "sys.primary": "Primary", "sys.secondary": "Secondary", "sys.ghost": "Ghost", "sys.danger": "Danger",
    "sys.inputDefault": "Default input", "sys.inputError": "Invalid input", "sys.inputDisabled": "Disabled input",
    "sys.estimatedNote": "Proposed token values are pending brand-owner review.",

    "login.note": "The official preview requires authentication; the design prototype never sends credentials.",

    "eng.commandBar": "Command bar", "eng.commandSchedule": "Schedule", "eng.commandData": "Data", "eng.commandFormat": "Format", "eng.commandView": "View",
    "eng.undo": "Undo", "eng.redo": "Redo", "eng.cut": "Cut", "eng.copy": "Copy", "eng.paste": "Paste", "eng.delete": "Delete",
    "eng.clipboardEmpty": "Clipboard is empty.", "eng.copiedRows": "{n} row(s) copied as tab-separated text.", "eng.cutRows": "{n} row(s) cut. Paste stays read-only in this prototype.",
    "eng.pasteBlocked": "Paste is disabled: the design prototype is read-only.", "eng.deleteBlocked": "Delete is disabled: the design prototype is read-only.",
    "eng.undoEmpty": "Nothing to undo.", "eng.undoDone": "View state restored.", "eng.selectRows": "Select row",
    "eng.tabBaselines": "Baselines", "eng.tabRelationships": "Relationships",
    "eng.wbsExplorer": "WBS explorer", "eng.wbsExplorerSub": "Structure only. Activities live under their WBS node in Activities and Gantt.",
    "eng.expandAll": "Expand all", "eng.collapseAll": "Collapse all", "eng.expand": "Expand", "eng.collapse": "Collapse",
    "eng.wbsCode": "WBS code", "eng.wbsNode": "WBS element", "eng.nodeCount": "{n} activities",
    "eng.details": "Details", "eng.detailsHint": "Select a row to inspect it. Drag the divider to resize.", "eng.showDetails": "Show details", "eng.hideDetails": "Hide details", "eng.resizeDetails": "Resize details",
    "eng.groupAndSort": "Group & sort", "eng.groupLevels": "Grouping levels", "eng.level": "Level {n}", "eng.noGrouping": "No grouping", "eng.returnWbs": "Back to WBS",
    "eng.groupByWbs": "WBS hierarchy", "eng.sortDirection": "Direction", "eng.ascending": "Ascending", "eng.descending": "Descending",
    "eng.groupZone": "Zone", "eng.groupPhase": "Phase", "eng.groupPackage": "Package", "eng.groupRisk": "Risk",
    "eng.barStyles": "Bar styles", "eng.barStyle": "Colour bars by", "eng.barStyleStatus": "Status", "eng.barStyleCritical": "Criticality", "eng.barStyleWbs": "WBS level", "eng.barStyleCode": "Discipline",
    "eng.showLinks": "Relationship lines", "eng.showLegend": "Chart legend", "eng.showLinkLabels": "Relationship labels", "eng.nonWork": "Non-working time", "eng.barStyleNote": "Colours use the approved CUBI palette; no custom hex is added here.",
    "eng.activityCodes": "Activity codes", "eng.udf": "UDF", "eng.codesUdf": "Codes & UDF", "eng.codesTitle": "Activity codes", "eng.codesDesc": "Project-scoped dictionary in this demo. Editing the dictionary needs the write contract.",
    "eng.codeSet": "Code set", "eng.codeValues": "Values", "eng.assignments": "Assignments", "eng.udfTitle": "User-defined fields", "eng.udfDesc": "Typed fields shown in the grid and the Codes & UDF tab.", "eng.udfType": "Type", "eng.udfValue": "Value",
    "eng.baselinesTitle": "Baselines", "eng.baselinesSub": "Current finish against the approved baseline. Read-only.", "eng.activeBaseline": "Active baseline", "eng.baselineFinish": "Baseline finish", "eng.currentFinish": "Current finish", "eng.variance": "Variance", "eng.varianceDays": "{n} d", "eng.setBaselineBlocked": "Capture baseline is disabled in this read-only prototype.",
    "eng.relationshipsTitle": "Relationships", "eng.relationshipsSub": "Logic register for the project. Edits are illustrative and never recalculate dates.", "eng.addRelationship": "Add relationship", "eng.predecessorId": "Predecessor", "eng.successorId": "Successor", "eng.type": "Type", "eng.lag": "Lag", "eng.lagHint": "Negative lag = lead.", "eng.remove": "Remove",
    "eng.relEditNote": "Illustrative only — dates are not recalculated.", "eng.relInvalid": "Choose two different activities.", "eng.relDuplicate": "That relationship already exists.", "eng.relSelf": "An activity cannot link to itself.", "eng.relAdded": "Relationship added (illustrative).", "eng.relRemoved": "Relationship removed (illustrative).", "eng.relUpdated": "Relationship updated (illustrative).", "eng.onlyVisibleLinks": "{n} links in the current view",
    "eng.calendarTab": "Calendar", "eng.codesTab": "Codes & UDF", "eng.summaryTab": "Summary", "eng.resourcesTools": "Assignments", "eng.levelResources": "Level resources", "eng.costsTools": "Cost accounts", "eng.progressTools": "Progress spotlight", "eng.baselinesTools": "Compare baseline", "eng.calendarsTools": "Exceptions", "eng.addCalendar": "Add calendar",
    "eng.filters": "Filters", "eng.filtersTitle": "Filter activities", "eng.filtersDesc": "Filters combine with grouping and WBS collapse; clearing restores the full structure.", "eng.codeFilter": "Activity code", "eng.allCodes": "All codes", "eng.applyFilters": "Apply", "eng.clearAll": "Clear all",
    "eng.lineNumbers": "Line numbers", "eng.toolbarMore": "More tools", "eng.noRelationships": "No relationships.", "eng.explicitEdit": "Edit relationship", "eng.wbsSummary": "WBS summary", "eng.activityBar": "Activity", "eng.wbsSummaryBar": "WBS summary bar",
    "status.demo": "DESIGN PROTOTYPE · SYNTHETIC DEMO DATA — NOT PRODUCTION",
  },

  fa: {
    "nav.workbench": "میزکار", "nav.engineering": "مهندسی", "nav.enterprise": "سازمانی",
    "nav.scenario": "سناریو", "nav.reports": "گزارش‌ها", "nav.ai": "هوش کوبی",
    "nav.settings": "تنظیمات", "nav.system": "سیستم طراحی",

    "common.search": "جست‌وجو", "common.searchPlaceholder": "جست‌وجوی پروژه، فعالیت یا فرمان",
    "common.cancel": "انصراف", "common.confirm": "تأیید", "common.close": "بستن", "common.save": "ذخیره",
    "common.apply": "اعمال", "common.reset": "بازنشانی", "common.edit": "ویرایش", "common.delete": "حذف",
    "common.viewAll": "مشاهدهٔ همه", "common.add": "افزودن", "common.filter": "فیلتر", "common.columns": "ستون‌ها",
    "common.density": "تراکم", "common.comfortable": "راحت", "common.standard": "استاندارد",
    "common.compact": "فشرده", "common.light": "روشن", "common.dark": "تیره", "common.theme": "پوسته",
    "common.language": "زبان", "common.device": "پیش‌نمایش دستگاه", "common.desktop": "رومیزی",
    "common.tablet": "تبلت", "common.mobile": "موبایل", "common.prototype": "پروتوتایپ طراحی",
    "common.demoData": "دادهٔ نمایشی مصنوعی — نه محیط عملیاتی", "common.dataDate": "تاریخ داده",
    "common.status": "وضعیت", "common.name": "نام", "common.start": "شروع", "common.finish": "پایان",
    "common.duration": "مدت", "common.float": "شناوری کل", "common.cost": "هزینه",
    "common.pctComplete": "درصد تکمیل", "common.activityId": "شناسهٔ فعالیت", "common.activityName": "نام فعالیت",
    "common.wbs": "WBS", "common.baseline": "مبنا", "common.predecessor": "پیش‌نیاز",
    "common.successor": "پس‌نیاز", "common.type": "نوع", "common.lag": "تأخیر", "common.resources": "منابع",
    "common.units": "واحد", "common.rate": "نرخ", "common.budget": "بودجه", "common.actual": "واقعی",
    "common.forecast": "پیش‌بینی", "common.variance": "انحراف", "common.total": "جمع",
    "common.project": "پروژه", "common.portfolio": "پورتفولیو", "common.period": "دوره",
    "common.actions": "اقدام‌ها", "common.details": "جزئیات", "common.general": "عمومی",
    "common.relationships": "روابط", "common.costs": "هزینه‌ها", "common.readOnly": "فقط‌خواندنی",
    "common.complete": "تکمیل‌شده", "common.active": "فعال", "common.planned": "برنامه‌ریزی‌شده",
    "common.critical": "بحرانی", "common.milestone": "نقطهٔ عطف", "common.summary": "خلاصه",
    "common.owner": "مالک", "common.region": "منطقه", "common.health": "سلامت",
    "common.onPlan": "مطابق برنامه", "common.atRisk": "در معرض خطر", "common.healthy": "سالم",
    "common.watch": "تحت پایش", "common.notAvailable": "در دسترس نیست", "common.locked": "قفل در نمونه",
    "common.demoOnly": "پروتوتایپ طراحی — هیچ داده‌ای نوشته نمی‌شود.", "common.more": "اقدام‌های بیشتر", "common.moreViews": "نمایش‌های بیشتر",
    "common.of": "از", "common.showing": "نمایش", "common.rows": "فعالیت",
    "common.activities": "فعالیت‌ها", "common.role": "نقش",
    "common.estimate": "برآورد", "common.verified": "تأییدشده", "common.open": "باز",
    "common.print": "چاپ", "common.export": "خروجی", "common.selectAll": "انتخاب همه",
    "common.searchActivities": "فیلتر فعالیت‌ها…", "common.all": "همه", "common.clear": "پاک کردن",
    "common.noResults": "فعالیتی با این فیلتر یافت نشد", "common.noResultsDesc": "جست‌وجو را تغییر دهید یا فیلتر وضعیت را پاک کنید تا زمان‌بندی دوباره دیده شود.",

    "status.inControl": "تحت کنترل", "status.watch": "تحت پایش", "status.risk": "در معرض خطر",
    "status.complete": "تکمیل‌شده", "status.active": "فعال", "status.planned": "برنامه‌ریزی‌شده",

    "wb.greeting": "صبح بخیر، سارا", "wb.eyebrow": "میزکار شخصی · جمعه ۲۰ نوامبر ۲۰۲۶",
    "wb.sub": "پروژه‌ها، بازبینی‌ها و تصمیم‌های شما در یک جای آرام. از همان‌جا که رها کردید ادامه دهید.",
    "wb.resume": "ادامهٔ نورث‌ویند ریل — فعالیت‌ها", "wb.resumeMeta": "بازبینی کنترل‌ها v3 · ۱۷ فعالیت · تاریخ داده ۲۰ نوامبر ۲۰۲۶",
    "wb.resumeBtn": "ادامه", "wb.brandline": "فراتر از مرزها؛ بر پایه استعداد.",
    "wb.today": "امروز", "wb.todaySub": "۳ بازبینی، ۲ تصمیم",
    "wb.agenda1": "بازبینی سلامت زمان‌بندی", "wb.agenda1Meta": "نورث‌ویند ریل · با د. ویتفیلد",
    "wb.agenda2": "تأیید گزارش پیشرفت اکتبر", "wb.agenda2Meta": "گزارش R03 · پیش‌نویس",
    "wb.agenda3": "کارگاه تعدیل منابع", "wb.agenda3Meta": "عملیات عمرانی · ۹۰ دقیقه",
    "wb.envTitle": "محیط‌ها", "wb.envEngineering": "مهندسی",
    "wb.envEngineeringDesc": "WBS، فعالیت‌ها، گانت، منابع و کنترل.",
    "wb.envEnterprise": "سازمانی", "wb.envEnterpriseDesc": "پورتفولیو، ریسک و گزارش‌های مدیریتی.",
    "wb.envAi": "هوش کوبی", "wb.envAiDesc": "تحلیل متکی به شاهد، در بستر فعلی شما.",
    "wb.envProjects": "۳ پروژه", "wb.envPortfolio": "۶ پروژه", "wb.envAssistant": "همیشه فعال",
    "wb.projects": "پروژه‌های سنجاق‌شده", "wb.projectsSub": "انتخاب‌شده توسط شما",
    "wb.nextActions": "اقدام‌های بعدی", "wb.nextActionsSub": "مرتب‌شده بر اساس اثر",
    "wb.action1": "بررسی ۴ فعالیت با شناوری منفی", "wb.action1Meta": "نورث‌ویند ریل · عملیات عمرانی",
    "wb.action2": "تأیید گزارش پیشرفت اکتبر", "wb.action2Meta": "پیش‌نویس R03 · آمادهٔ بازبینی",
    "wb.action3": "رفع ۲ منبع بیش‌تخصیص‌یافته", "wb.action3Meta": "گروه شمع‌کوبی الف · هفتهٔ ۴۸",
    "wb.pulse": "ضربان پورتفولیو", "wb.pulseSub": "زیرساخت اروپا، خاورمیانه و آفریقا",
    "wb.pulseOnTrack": "مطابق برنامه", "wb.pulseRisk": "در معرض خطر", "wb.pulseOverrun": "پیش‌بینی بیش‌بودجه",
    "wb.pulseReports": "گزارش‌های سررسید",

    "proj.nwx": "توسعه راه‌آهن نورث‌ویند — فاز ۲", "proj.harbour": "ارتقای تصفیه‌خانهٔ بندر",
    "proj.metro": "یکپارچه‌سازی سیستم‌های خط C مترو", "proj.coastal": "دفاع ساحلی در برابر سیل — فاز ۳",
    "proj.airport": "سیستم‌های بار ترمینال فرودگاه", "proj.hydrogen": "کارهای عمرانی کارخانهٔ هیدروژن",
    "proj.updated": "به‌روزرسانی ۲ ساعت پیش", "proj.nextMilestone": "نقطهٔ عطف بعدی",

    "eng.breadcrumb": "میزکار", "eng.projects": "مهندسی",
    "eng.contract": "قرارداد", "eng.layout": "چیدمان", "eng.savedLayouts": "چیدمان‌های ذخیره‌شده",
    "eng.dataDate": "تاریخ داده", "eng.baseline": "مبنا", "eng.currency": "ارز",
    "eng.askAi": "پرسش از کوبی", "eng.share": "اشتراک", "eng.tabWbs": "WBS", "eng.tabActivities": "فعالیت‌ها",
    "eng.tabGantt": "گانت", "eng.tabResources": "منابع", "eng.tabCosts": "هزینه‌ها",
    "eng.tabProgress": "پیشرفت", "eng.tabCalendars": "تقویم‌ها", "eng.tabReports": "گزارش‌ها",
    "eng.viewTable": "جدول", "eng.viewSplit": "دوطبقه", "eng.viewGantt": "گانت",
    "eng.filterAll": "همه", "eng.filterActive": "فعال", "eng.filterCritical": "بحرانی",
    "eng.filterComplete": "تکمیل‌شده", "eng.groupBy": "گروه‌بندی", "eng.sortBy": "مرتب‌سازی",
    "eng.addActivity": "افزودن فعالیت", "eng.columnsTitle": "انتخاب ستون‌ها",
    "eng.columnsDesc": "در محصول، انتخاب ستون‌ها برای هر چیدمان ذخیره می‌شود.",
    "eng.exportCsv": "خروجی CSV", "eng.deleteActivity": "حذف فعالیت",
    "eng.openDetails": "باز کردن جزئیات", "eng.addSuccessor": "افزودن پس‌نیاز", "eng.assignResource": "تخصیص منبع",
    "eng.copyId": "کپی شناسهٔ فعالیت", "eng.setBaseline": "ثبت مبنا", "eng.deleteBlocked": "قفل‌شده با مجوز زمان‌بندی",
    "eng.selectedCount": "{n} انتخاب‌شده", "eng.rowsCount": "{n} فعالیت", "eng.filteredFrom": "از {n}",
    "eng.detailsTitle": "جزئیات فعالیت", "eng.activityEditor": "ویرایشگر فعالیت",
    "eng.editDisabled": "این پروتوتایپ فقط‌خواندنی است. ویرایش و ذخیره به هیچ سیستمی متصل نیست.",
    "eng.resTitle": "منابع و بار کاری", "eng.resSub": "تقاضا در برابر ظرفیت موجود به تفکیک دوره.",
    "eng.capacity": "ظرفیت", "eng.demand": "تقاضا", "eng.overallocated": "بیش‌تخصیص",
    "eng.assignments": "تخصیص‌ها", "eng.units": "واحد", "eng.rate": "نرخ",
    "eng.costTitle": "کنترل هزینه", "eng.costSub": "بودجه، ارزش کسب‌شده و پیش‌بینی در تاریخ داده.",
    "eng.costAccounts": "هزینه به تفکیک WBS", "eng.eac": "برآورد هزینهٔ نهایی", "eng.vac": "انحراف هزینهٔ نهایی",
    "eng.cpi": "عملکرد هزینه (CPI)", "eng.spi": "عملکرد زمان‌بندی (SPI)",
    "eng.progressTitle": "پیشرفت و عملکرد", "eng.progressSub": "منحنی‌های برنامه، کسب‌شده و پیش‌بینی برای مبنای فعلی.",
    "eng.milestones": "نقاط عطف", "eng.calendarsTitle": "تقویم‌ها",
    "eng.calendarsSub": "زمان کاری و استثناهای مورد استفادهٔ زمان‌بندی نمونه.",
    "eng.workingDays": "روزهای کاری", "eng.exceptions": "استثناها",
    "eng.calendarNote": "محاسبات تقویم در موتور زمان‌بندی می‌ماند؛ این صفحه فقط نمایش می‌دهد.",
    "eng.today": "امروز", "eng.hierarchy": "سلسله‌مراتب", "eng.noSelection": "برای بررسی، یک فعالیت را انتخاب کنید.",
    "eng.demoTitle": "پروژهٔ نمونهٔ مهندسی", "eng.demoSub": "توسعه راه‌آهن نورث‌ویند — فاز ۲",
    "eng.demoData": "دادهٔ نمایشی مصنوعی — نه محیط عملیاتی",
    "eng.commandBar": "نوار فرمان", "eng.commandSchedule": "زمان‌بندی", "eng.commandData": "داده", "eng.commandFormat": "قالب", "eng.commandView": "نما",
    "eng.undo": "واگرد", "eng.redo": "ازنو", "eng.cut": "برش", "eng.copy": "کپی", "eng.paste": "چسباندن", "eng.delete": "حذف",
    "eng.clipboardEmpty": "حافظهٔ موقت خالی است.", "eng.copiedRows": "{n} سطر به‌صورت متن جداشده با تب کپی شد.", "eng.cutRows": "{n} سطر برش شد. چسباندن در این نمونه فقط خواندنی است.",
    "eng.pasteBlocked": "چسباندن غیرفعال است: پروتوتایپ طراحی فقط خواندنی است.", "eng.deleteBlocked": "حذف غیرفعال است: پروتوتایپ طراحی فقط خواندنی است.",
    "eng.undoEmpty": "چیزی برای واگرد نیست.", "eng.undoDone": "وضعیت نمایش بازگردانده شد.", "eng.selectRows": "انتخاب سطر",
    "eng.tabBaselines": "مبناها", "eng.tabRelationships": "روابط",
    "eng.wbsExplorer": "کاوش WBS", "eng.wbsExplorerSub": "فقط ساختار. فعالیت‌ها در بخش فعالیت‌ها و گانت زیر گرهٔ WBS خود دیده می‌شوند.",
    "eng.expandAll": "باز کردن همه", "eng.collapseAll": "جمع کردن همه", "eng.expand": "باز کردن", "eng.collapse": "جمع کردن",
    "eng.wbsCode": "کد WBS", "eng.wbsNode": "عنصر WBS", "eng.nodeCount": "{n} فعالیت",
    "eng.details": "جزئیات", "eng.detailsHint": "برای بررسی، یک سطر را انتخاب کنید. جداساز را بکشید تا اندازه تغییر کند.", "eng.showDetails": "نمایش جزئیات", "eng.hideDetails": "پنهان کردن جزئیات", "eng.resizeDetails": "تغییر اندازهٔ جزئیات",
    "eng.groupAndSort": "گروه‌بندی و مرتب‌سازی", "eng.groupLevels": "سطح‌های گروه‌بندی", "eng.level": "سطح {n}", "eng.noGrouping": "بدون گروه‌بندی", "eng.returnWbs": "بازگشت به WBS",
    "eng.groupByWbs": "سلسله‌مراتب WBS", "eng.sortDirection": "جهت", "eng.ascending": "صعودی", "eng.descending": "نزولی",
    "eng.groupZone": "پهنه", "eng.groupPhase": "فاز", "eng.groupPackage": "بستهٔ کاری", "eng.groupRisk": "ریسک",
    "eng.barStyles": "سبک نوارها", "eng.barStyle": "رنگ نوارها بر اساس", "eng.barStyleStatus": "وضعیت", "eng.barStyleCritical": "بحرانی بودن", "eng.barStyleWbs": "سطح WBS", "eng.barStyleCode": "رشته",
    "eng.showLinks": "خطوط روابط", "eng.showLegend": "راهنمای نمودار", "eng.showLinkLabels": "برچسب روابط", "eng.nonWork": "زمان غیرکاری", "eng.barStyleNote": "رنگ‌ها فقط از پالت مصوب CUBI استفاده می‌کنند؛ رنگ سفارشی اضافه نشده است.",
    "eng.activityCodes": "کدهای فعالیت", "eng.udf": "UDF", "eng.codesUdf": "کدها و UDF", "eng.codesTitle": "کدهای فعالیت", "eng.codesDesc": "واژه‌نامهٔ سطح پروژه در این نمونه. ویرایش واژه‌نامه به قرارداد نوشتن نیاز دارد.",
    "eng.codeSet": "مجموعهٔ کد", "eng.codeValues": "مقادیر", "eng.assignments": "تخصیص‌ها", "eng.udfTitle": "فیلدهای تعریف‌شدهٔ کاربر", "eng.udfDesc": "فیلدهای نوع‌دار که در جدول و تب کدها و UDF نمایش داده می‌شوند.", "eng.udfType": "نوع", "eng.udfValue": "مقدار",
    "eng.baselinesTitle": "مبناها", "eng.baselinesSub": "پایان فعلی در برابر مبنای تأییدشده. فقط خواندنی.", "eng.activeBaseline": "مبنای فعال", "eng.baselineFinish": "پایان مبنا", "eng.currentFinish": "پایان فعلی", "eng.variance": "انحراف", "eng.varianceDays": "{n} روز", "eng.setBaselineBlocked": "ثبت مبنا در این پروتوتایپ فقط خواندنی غیرفعال است.",
    "eng.relationshipsTitle": "روابط", "eng.relationshipsSub": "دفتر منطق پروژه. ویرایش‌ها نمایشی‌اند و تاریخ‌ها را بازمحاسبه نمی‌کنند.", "eng.addRelationship": "افزودن رابطه", "eng.predecessorId": "پیشین", "eng.successorId": "پسین", "eng.type": "نوع", "eng.lag": "تأخیر", "eng.lagHint": "تأخیر منفی = پیش‌افت.", "eng.remove": "حذف",
    "eng.relEditNote": "فقط نمایشی — تاریخ‌ها بازمحاسبه نمی‌شوند.", "eng.relInvalid": "دو فعالیت متفاوت انتخاب کنید.", "eng.relDuplicate": "این رابطه از قبل وجود دارد.", "eng.relSelf": "یک فعالیت نمی‌تواند به خودش متصل شود.", "eng.relAdded": "رابطه افزوده شد (نمایشی).", "eng.relRemoved": "رابطه حذف شد (نمایشی).", "eng.relUpdated": "رابطه به‌روزرسانی شد (نمایشی).", "eng.onlyVisibleLinks": "{n} رابطه در نمای فعلی",
    "eng.calendarTab": "تقویم", "eng.codesTab": "کدها و UDF", "eng.summaryTab": "خلاصه", "eng.resourcesTools": "تخصیص‌ها", "eng.levelResources": "تسطیح منابع", "eng.costsTools": "حساب‌های هزینه", "eng.progressTools": "نقطهٔ تمرکز پیشرفت", "eng.baselinesTools": "مقایسهٔ مبنا", "eng.calendarsTools": "استثناها", "eng.addCalendar": "افزودن تقویم",
    "eng.filters": "فیلترها", "eng.filtersTitle": "فیلتر فعالیت‌ها", "eng.filtersDesc": "فیلترها با گروه‌بندی و جمع‌شدن WBS ترکیب می‌شوند؛ پاک کردن، ساختار کامل را برمی‌گرداند.", "eng.codeFilter": "کد فعالیت", "eng.allCodes": "همهٔ کدها", "eng.applyFilters": "اعمال", "eng.clearAll": "پاک کردن همه",
    "eng.lineNumbers": "شمارهٔ سطر", "eng.toolbarMore": "ابزارهای بیشتر", "eng.noRelationships": "رابطه‌ای نیست.", "eng.explicitEdit": "ویرایش رابطه", "eng.wbsSummary": "خلاصهٔ WBS", "eng.activityBar": "فعالیت", "eng.wbsSummaryBar": "نوار خلاصهٔ WBS",

    "gantt.month": "ماه", "gantt.week": "هفته", "gantt.criticalPath": "مسیر بحرانی",
    "gantt.baselineBar": "مبنا", "gantt.progressBar": "پیشرفت", "gantt.milestoneLegend": "نقطهٔ عطف",
    "gantt.today": "امروز", "gantt.float": "شناوری", "gantt.zoom": "مقیاس زمانی",
    "gantt.relationships": "روابط", "gantt.fit": "تناسب", "gantt.showLinks": "نمایش روابط",

    "ent.title": "پورتفولیوی سازمانی", "ent.sub": "خلاصهٔ فقط‌خواندنی پورتفولیو. جزئیات پروژه در مهندسی می‌ماند.",
    "ent.active": "پروژه‌های فعال", "ent.atRisk": "در معرض خطر", "ent.budget": "بودجهٔ پورتفولیو",
    "ent.overrun": "پیش‌بینی بیش‌بودجه", "ent.curve": "منحنی S پورتفولیو", "ent.curveSub": "پیشرفت تجمعی بر اساس ارزش پورتفولیو.",
    "ent.risk": "ریسک‌های اصلی پورتفولیو", "ent.riskSub": "امتیاز = احتمال × اثر",
    "ent.heatmap": "نقشهٔ حرارتی ریسک و پیشرفت", "ent.heatmapSub": "ستون‌ها: بازهٔ پیشرفت · ردیف‌ها: بازهٔ ریسک",
    "ent.low": "کم", "ent.high": "زیاد", "ent.spi": "SPI", "ent.cpi": "CPI",
    "ent.finishVar": "انحراف پایان", "ent.budgetM": "بودجه (میلیون یورو)", "ent.riskScore": "ریسک",
    "ent.summaryNote": "محیط سازمانی فقط اطلاعات خلاصه نمایش می‌دهد و زمان‌بندی، مجوزها یا مبناهای مهندسی را تغییر نمی‌دهد.",
    "ent.attention": "نیازمند توجه", "ent.attentionSub": "مواردی که به تصمیم مدیریتی نیاز دارند",
    "ent.openEngineering": "باز کردن در مهندسی", "ent.onlyDemo": "فقط نورث‌ویند ریل در این پروتوتایپ دادهٔ نمونه دارد.",
    "ent.month": "ماه", "ent.projects": "پروژه",

    "scn.title": "مقایسهٔ سناریو", "scn.sub": "بررسی گزینه‌های جایگزین بدون تغییر دادهٔ تأییدشدهٔ پروژه.",
    "scn.simulation": "حالت شبیه‌سازی", "scn.base": "مبنا", "scn.scenario": "سناریو SC-03",
    "scn.assumptions": "فرض‌ها", "scn.assumptionsSub": "برای دیدن اثر نمایشی، یک فرض را تغییر دهید.",
    "scn.assumptionNote": "محاسبهٔ نمایشی برای بازبینی طراحی — نه موتور زمان‌بندی.",
    "scn.finish": "پیش‌بینی پایان", "scn.cost": "هزینهٔ کل", "scn.peak": "اوج نیروی کار",
    "scn.critical": "فعالیت‌های بحرانی", "scn.riskScore": "امتیاز ریسک", "scn.delta": "تغییر",
    "scn.apply": "اعمال سناریو…", "scn.applyTitle": "این سناریو اعمال شود؟",
    "scn.applyBody": "اعمال سناریو اقدامی consequential است. در محصول، مجوز Planner، ثبت دلیل و تأیید پیش از تغییر هر مبنا یا زمان‌بندی زنده لازم است.",
    "scn.applyConsequences": "مبنای فعال پس از بازبینی جایگزین می‌شود.",
    "scn.applyConsequences2": "فعالیت‌ها و گزارش‌های متأثر توسط موتور زمان‌بندی بازمحاسبه می‌شوند.",
    "scn.applyDemo": "این پروتوتایپ طراحی هیچ دادهٔ پروژه‌ای را تغییر نمی‌دهد.",
    "scn.applied": "فقط شبیه‌سازی — هیچ دادهٔ پروژه‌ای تغییر نکرد.",
    "scn.permission": "نیازمند مجوز Planner · در این نمونه دارید",
    "scn.impact": "اثر بر WBS", "scn.costDelta": "تغییر هزینه",
    "scn.baselineName": "مبناي تأییدشده v12", "scn.assumptionDays": "روز", "scn.current": "سناریوی جاری",

    "rep.title": "گزارش‌ها", "rep.sub": "خروجی رسمی و متکی به شاهد برای بازبینی و توزیع.",
    "rep.reportTitle": "گزارش ماهانهٔ کنترل پروژه", "rep.period": "دورهٔ گزارش",
    "rep.revision": "بازنگری", "rep.preparedBy": "تهیه‌کننده", "rep.approvedBy": "تأییدکننده",
    "rep.dataDate": "تاریخ داده", "rep.status": "وضعیت", "rep.draft": "پیش‌نویس برای بازبینی",
    "rep.exec": "خلاصهٔ مدیریتی", "rep.execText": "پروژه همچنان در سقف هزینهٔ تأییدشده است اما فشار زمان‌بندی در عملیات عمرانی در حال شکل‌گیری است. پیش‌بینی تولید شمع‌کوبی پنج روز کاری پس از مبناست و انتقال تأسیسات سایت با شناوری صفر پیش می‌رود. نصب سازهٔ فولادی مسیر کنترل‌کنندهٔ تکمیل اساسی باقی می‌ماند.",
    "rep.execText2": "ارزش کسب‌شده در تاریخ داده ۷٫۵۸ میلیون یورو در برابر ۷٫۷۲ میلیون یورو هزینهٔ واقعی (CPI ۰٫۹۸) و پیشرفت برنامه ۳۸٪ در برابر ۳۴٪ کسب‌شده (SPI ۰٫۹۶) است. دو گزینهٔ کاهش اثر در سناریو SC-03 بررسی می‌شود؛ هیچ‌کدام اعمال نشده است.",
    "rep.kpiEv": "ارزش کسب‌شده", "rep.kpiAc": "هزینهٔ واقعی", "rep.kpiCpi": "CPI", "rep.kpiSpi": "SPI",
    "rep.curve": "شکل ۱ — منحنی S پیشرفت", "rep.costFig": "شکل ۲ — عملکرد هزینه (میلیون یورو)",
    "rep.wbsTable": "جدول ۱ — پیشرفت و هزینه به تفکیک WBS", "rep.milestoneTable": "جدول ۲ — نقاط عطف",
    "rep.footnotes": "پانوشت: EV و AC توسط موتور کنترل پروژه از سوابق تأییدشدهٔ پیشرفت و هزینه محاسبه می‌شوند. مقادیر نمایشی و مصنوعی‌اند. تاریخ‌ها از تقویم پروژه پیروی می‌کنند. درصد تکمیل برای فعالیت‌ها مدت‌محور و برای خلاصهٔ WBS وزن‌دار هزینه است.",
    "rep.footnote1": "۱. EV = ارزش کسب‌شده. AC = هزینهٔ واقعی. انحراف = EV − AC.",
    "rep.footnote2": "۲. مقادیر پیش‌بینی نمایشی‌اند و مبنای تأییدشده را تغییر نمی‌دهند.",
    "rep.generated": "تولید از دادهٔ نمایشی در ۰۹:۴۲ · پروتوتایپ طراحی",
    "rep.exportNote": "خروجی در پروتوتایپ طراحی غیرفعال است.",
    "rep.milestone": "نقطهٔ عطف", "rep.forecastDate": "تاریخ پیش‌بینی", "rep.baselineDate": "تاریخ مبنا",
    "rep.statusCol": "وضعیت", "rep.varianceCol": "انحراف",
    "rep.periodOpt": "اکتبر ۲۰۲۶", "rep.template": "قالب", "rep.templateExec": "خلاصهٔ مدیریتی",
    "rep.templateDetail": "فنی تفصیلی",

    "ai.title": "دستیار هوش کوبی", "ai.sub": "تحلیل حرفه‌ای و متکی به شاهد. هرگز وضعیت پروژه را از خود نمی‌سازد.",
    "ai.name": "دستیار کوبی", "ai.role": "تحلیلگر کنترل پروژه", "ai.verified": "تأییدشده",
    "ai.context": "بستر", "ai.contextProject": "نورث‌ویند ریل · مهندسی",
    "ai.contextSelection": "انتخاب‌شده: A220 شمع‌کوبی و فونداسیون",
    "ai.contextData": "۱۷ فعالیت · تاریخ داده ۲۰ نوامبر",
    "ai.threads": "گفت‌وگوها", "ai.newThread": "تحلیل جدید",
    "ai.thread1": "بازبینی مسیر بحرانی", "ai.thread1Meta": "مهندسی · ۱۲ دقیقه پیش",
    "ai.thread2": "شرح پیشرفت اکتبر", "ai.thread2Meta": "گزارش‌ها · دیروز",
    "ai.thread3": "گزینه‌های تعدیل منابع", "ai.thread3Meta": "سناریو · ۲ روز پیش",
    "ai.sources": "منابع خوانده‌شده", "ai.guardrails": "حفاظت‌ها",
    "ai.guard1": "فقط چیزی را می‌خواند که مجوز شما اجازه می‌دهد.",
    "ai.guard2": "واقعیت تأییدشده را از استنتاج جدا می‌کند.",
    "ai.guard3": "پیش از هر نوشتن consequential تأیید می‌گیرد.",
    "ai.guard4": "هرگز از پروژه یا محیط عبور نمی‌کند.",
    "ai.ask": "دربارهٔ این پروژه بپرسید…", "ai.send": "ارسال",
    "ai.attach": "پیوست", "ai.quick1": "چرا A240 بحرانی است؟", "ai.quick2": "فعالیت‌های با شناوری منفی",
    "ai.quick3": "خلاصهٔ ریسک عملیات عمرانی", "ai.quick4": "تهیهٔ شرح اکتبر",
    "ai.userQ": "چرا A240 روی مسیر بحرانی است و چه می‌توان کرد؟",
    "ai.answerLead": "A240 نصب سازهٔ فولادی بحرانی است چون شناوری کل صفر دارد و روی طولانی‌ترین مسیر از تاریخ داده تا تکمیل اساسی قرار دارد.",
    "ai.finding": "یافتهٔ تأییدشده", "ai.findingText": "A240 در ۱۱ ژانویهٔ ۲۰۲۷ و پس از پایان A220 و A230 آغاز می‌شود. هر تأخیر در این پیش‌نیازها، A240 را روز‌به‌روز جابه‌جا می‌کند. تأمین A300 نیز شروع آن را هدایت می‌کند.",
    "ai.evidence": "شاهد", "ai.inference": "استنتاج", "ai.inferenceText": "اگر شمع‌کوبی پنج روز کاری دیرتر تمام شود، A240 و نقطهٔ عطف تکمیل اساسی به همان مقدار جابه‌جا می‌شوند، مگر اینکه شناوری جای دیگری جبران شود.",
    "ai.recommendation": "توصیه", "ai.recommendationText": "گروه دوم شمع‌کوبی (سناریو SC-03) و بازتوالی تأمین ریل را ارزیابی کنید. سناریو ۱۱ روز کاری بازیابی با ۳۹۷ هزار یورو هزینهٔ افزوده را مدل می‌کند.",
    "ai.uncertainty": "برآورد — ارقام سناریو تا بازبینی زمان‌بندی، نمایشی هستند.",
    "ai.tools": "خواندن فعالیت‌ها · خواندن روابط · خواندن تقویم",
    "ai.sourcesCount": "{n} منبع",
    "ai.proposal": "اقدام پیشنهادی", "ai.proposalType": "پیشنهاد · اجرا نشده",
    "ai.proposalTitle": "باز کردن سناریو SC-03 برای بازبینی",
    "ai.proposalBody": "گزینهٔ بازیابی را با مبنای تأییدشده مقایسه کنید. تا اعمال و تأیید شما هیچ داده‌ای تغییر نمی‌کند.",
    "ai.review": "بازبینی سناریو", "ai.dismiss": "رد کردن",
    "ai.actionTitle": "سناریو SC-03 باز شود؟", "ai.actionBody": "این کار نمای مقایسه را باز می‌کند و مبنای پروژه یا هیچ فعالیتی را تغییر نمی‌دهد.",
    "ai.actionConfirm": "باز کردن مقایسه", "ai.actionDone": "سناریو در حالت مقایسه باز شد — چیزی نوشته نشد.",
    "ai.permission": "خواندن و تحلیل مجاز · نوشتن نیازمند تأیید",
    "ai.contextAware": "آگاه به بستر", "ai.compact": "فشرده", "ai.expanded": "گسترده",
    "ai.readOnlyScope": "دامنه: توسعه راه‌آهن نورث‌ویند — فاز ۲ · مهندسی",
    "ai.disclaimer": "پاسخ‌ها از منابع فهرست‌شده ساخته می‌شوند. پیش از تصمیم‌های consequential آن‌ها را بررسی کنید.",
    "ai.assistantNote": "هوش کوبی دستیاری حرفه‌ای است — بدون ماسکوت و بدون شخصیت چت‌بات عمومی.",

    "set.title": "تنظیمات", "set.sub": "ظاهر، زبان، دسترس‌پذیری و رفتار دستیار.",
    "set.appearance": "ظاهر", "set.appearanceDesc": "پوسته، تراکم و لهجهٔ محیط.",
    "set.theme": "پوسته", "set.themeDesc": "تیتانیوم روشن سطح حرفه‌ای پیش‌فرض است. نیروی دریایی عمیق نسخهٔ تیرهٔ کامل است.",
    "set.density": "تراکم", "set.densityDesc": "تراکم فشرده برای جلسات طولانی مهندسی طراحی شده و هرگز متن را زیر ۱۲٫۵ پیکسل نمی‌برد.",
    "set.accent": "لهجهٔ محیط", "set.accentDesc": "مهندسی آبی، سازمانی مسی، سناریو بنفش.",
    "set.lang": "زبان و منطقه", "set.langDesc": "زبان رابط، اعداد، تاریخ و شروع هفته.",
    "set.uiLang": "زبان رابط", "set.uiLangDesc": "انگلیسی و فارسی به‌صورت سرتاسری نمایش داده می‌شوند.",
    "set.numerals": "سیستم اعداد", "set.numeralsDesc": "به‌طور پیش‌فرض از منطقه پیروی می‌کند؛ یک سیستم را به همه تحمیل نکنید.",
    "set.native": "اعداد محلی", "set.latin": "اعداد لاتین",
    "set.dateFormat": "قالب تاریخ", "set.weekStart": "شروع هفته", "set.timezone": "منطقهٔ زمانی",
    "set.access": "دسترس‌پذیری", "set.accessDesc": "حرکت، تمرکز و ترجیحات کنتراست.",
    "set.reducedMotion": "کاهش حرکت", "set.reducedMotionDesc": "انتقال‌های غیرضروری را حذف می‌کند و به‌طور پیش‌فرض ترجیح سیستم را رعایت می‌کند.",
    "set.focusRing": "همیشه نمایش حلقهٔ تمرکز", "set.focusRingDesc": "برای جریان‌های کاری مبتنی بر صفحه‌کلید مفید است.",
    "set.assistant": "دستیار", "set.assistantDesc": "رفتار هوش کوبی در میزکار شما.",
    "set.confirmWrites": "همیشه تأیید نوشتن", "set.confirmWritesDesc": "اقدام‌های consequential به مرحلهٔ تأیید صریح نیاز دارند.",
    "set.compactDefault": "شروع فشردهٔ دستیار", "set.compactDefaultDesc": "دستیار در کار زمان‌بندی فشرده مانع کار نمی‌شود.",
    "set.contextAccent": "هم‌رنگ با محیط", "set.contextAccentDesc": "مهندسی آبی، سازمانی مسی، سناریو بنفش.",
    "set.saved": "ترجیحات به‌صورت محلی در این پروتوتایپ ذخیره شد.",
    "set.about": "دربارهٔ این پروتوتایپ", "set.aboutDesc": "نمایشگر سیستم طراحی بر پایهٔ مشخصات تأییدشدهٔ کوبی. بدون اتصال به محیط عملیاتی.",

    "sys.title": "سیستم طراحی کوبی", "sys.sub": "توکن‌های معنایی و اجزای مشترک همهٔ صفحه‌های این پروتوتایپ.",
    "sys.colors": "رنگ و کنتراست", "sys.colorsDesc": "کنتراست نسبت به سطحی سنجیده می‌شود که رنگ روی آن استفاده می‌شود. فیروزه‌ای لوگو فقط برای نشان است.",
    "sys.type": "تایپوگرافی", "sys.typeDesc": "Inter برای لاتین، Vazirmatn برای فارسی. اعداد جدولی برای همهٔ داده‌ها.",
    "sys.components": "اجزا", "sys.componentsDesc": "گونه‌ها و حالت‌های مشترک شش محیط.",
    "sys.icons": "آیکون‌نگاری", "sys.iconsDesc": "ضخامت ۱٫۷ پیکسل، شبکهٔ ۲۴. آیکون‌های جهت‌دار در RTL آینه می‌شوند؛ نمودارها و زمان‌بندی نه.",
    "sys.spacing": "فاصله و تراکم", "sys.spacingDesc": "مقیاس پایهٔ ۴ پیکسل. ارتفاع سطر با تراکم تغییر می‌کند؛ متن هرگز زیر ۱۲٫۵ پیکسل نمی‌رود.",
    "sys.states": "حالت‌ها", "sys.statesDesc": "الگوهای خالی، در حال بارگذاری، خطا و فقط‌خواندنی.",
    "sys.tokens": "نمونهٔ توکن‌ها", "sys.onSurface": "روی سطح",
    "sys.motion": "حرکت", "sys.motionDesc": "هدفمند، کوتاه و سازگار با کاهش حرکت.",
    "sys.usage": "کاربرد", "sys.disabledWhy": "کنترل‌های غیرفعال دلیل در دسترس نبودن را توضیح می‌دهند.",
    "sys.openDialog": "باز کردن دیالوگ تأیید", "sys.showToast": "نمایش اعلان",
    "sys.openMenu": "باز کردن منوی زمینه", "sys.emptyState": "حالت خالی",
    "sys.errorState": "حالت خطا", "sys.loadingState": "حالت بارگذاری",
    "sys.readOnlyState": "حالت فقط‌خواندنی", "sys.demoDialogTitle": "تأیید به‌روزرسانی زمان‌بندی",
    "sys.demoDialogBody": "این نمونه یک تأیید consequential را نشان می‌دهد. در پروتوتایپ چیزی نوشته نمی‌شود.",
    "sys.toastTitle": "ترجیح ذخیره شد", "sys.toastMsg": "انتخاب تراکم شما روی این دستگاه اعمال شد.",
    "sys.row1": "سطر فعالیت", "sys.row2": "سطر خلاصه", "sys.row3": "سطر انتخاب‌شده",
    "sys.primary": "اصلی", "sys.secondary": "ثانویه", "sys.ghost": "شفاف", "sys.danger": "خطر",
    "sys.inputDefault": "ورودی پیش‌فرض", "sys.inputError": "ورودی نامعتبر", "sys.inputDisabled": "ورودی غیرفعال",
    "sys.estimatedNote": "مقادیر پیشنهادی توکن در انتظار بازبینی مالک برند است.",

    "login.note": "پیش‌نمایش رسمی نیازمند ورود است؛ پروتوتایپ طراحی هرگز مدارک ارسال نمی‌کند.",
    "status.demo": "پروتوتایپ طراحی · دادهٔ نمایشی مصنوعی — نه محیط عملیاتی",
  },
};

export function t(lang, key, vars) {
  const bundle = STR[lang] || STR.en;
  let s = bundle[key] ?? STR.en[key] ?? key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
  return s;
}

export function tr(lang, value) {
  if (value == null) return "";
  if (typeof value === "string") return value;
  return value[lang] ?? value.en ?? "";
}

const LOCALE = { en: "en-GB", fa: "fa-IR" };
const DATE_LOCALE = { en: "en-GB", fa: "fa-IR-u-ca-gregory" };

export function fmtNum(lang, n, opts = {}) {
  if (n == null || Number.isNaN(n)) return "—";
  return new Intl.NumberFormat(LOCALE[lang] || "en-GB", opts).format(n);
}

export function fmtDate(lang, iso, opts = {}) {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00Z`);
  return new Intl.DateTimeFormat(DATE_LOCALE[lang] || "en-GB", {
    day: "2-digit", month: "short", year: "numeric", timeZone: "UTC", ...opts,
  }).format(d);
}

export function fmtDateShort(lang, iso) {
  if (!iso) return "—";
  const d = new Date(`${iso}T00:00:00Z`);
  return new Intl.DateTimeFormat(DATE_LOCALE[lang] || "en-GB", {
    day: "2-digit", month: "short", timeZone: "UTC",
  }).format(d);
}

export function money(lang, n, { compact = false, decimals } = {}) {
  if (n == null) return "—";
  const neg = n < 0;
  const abs = Math.abs(n);
  const sign = neg ? "−" : "";
  if (compact && abs >= 1e6) {
    const v = abs / 1e6;
    return `${sign}€ ${fmtNum(lang, v, { minimumFractionDigits: decimals ?? 1, maximumFractionDigits: decimals ?? 1 })}${lang === "fa" ? " م" : "M"}`;
  }
  if (compact && abs >= 1e4) {
    const v = abs / 1e3;
    return `${sign}€ ${fmtNum(lang, v, { maximumFractionDigits: 0 })}k`;
  }
  return `${sign}€ ${fmtNum(lang, abs, { maximumFractionDigits: 0 })}`;
}

export function pct(lang, n) {
  if (n == null) return "—";
  return `${fmtNum(lang, n, { maximumFractionDigits: 0 })}${lang === "fa" ? "٪" : "%"}`;
}

/** Add working days (Mon–Fri). Illustrative date arithmetic only — not a scheduling engine. */
export function addWorkingDays(iso, days) {
  const d = new Date(`${iso}T00:00:00Z`);
  let remaining = Math.abs(days);
  const dir = days >= 0 ? 1 : -1;
  while (remaining > 0) {
    d.setUTCDate(d.getUTCDate() + dir);
    const wd = d.getUTCDay();
    if (wd !== 0 && wd !== 6) remaining -= 1;
  }
  return d.toISOString().slice(0, 10);
}

export function workingDaysBetween(a, b) {
  const start = new Date(`${a}T00:00:00Z`);
  const end = new Date(`${b}T00:00:00Z`);
  let count = 0;
  const d = new Date(start);
  while (d < end) {
    d.setUTCDate(d.getUTCDate() + 1);
    const wd = d.getUTCDay();
    if (wd !== 0 && wd !== 6) count += 1;
  }
  return count;
}
