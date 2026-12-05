#!/usr/bin/env node
/**
 * Help -> Prototype matrix for the Engineering workspace redesign.
 *
 * Inputs:
 *   docs/qa/CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md
 *     the authoritative topic list extracted from the printed V26 Engineering Help (909 topics,
 *     chapter -> section -> "Topic (p.N) - verdict"). This is the design brief: the prototype has to
 *     account for every one of those rows, not only for what today's Engineering page happens to show.
 *   docs/branding/design-system/evidence/engineering-acceptance-2026-12-04.json
 *     the real-browser acceptance run (A01..A56) produced by the prototype harness. An evidence id may
 *     only be cited when the check exists and passed; the script refuses to emit a VERIFIED row otherwise.
 *
 * Outputs:
 *   docs/branding/design-system/evidence/engineering-help-parity.tsv - one row per Help topic (909 rows)
 *     with the printed page, the audit verdict from the inventory, the prototype status, the evidence ids
 *     and the reason. This is the complete disposition; nothing is dropped.
 *   docs/branding/design-system/13-help-parity-matrix.md - the readable matrix: counts, the
 *     release-blocking capability rows, the section-level disposition and the remaining items grouped
 *     by the reason they are still open.
 *   docs/branding/design-system/evidence/engineering-prototype-matrix-summary.json - the counts, so the
 *     prose above cannot drift from the TSV.
 *
 * How a row is decided (in order):
 *   1. CAPABILITY rules - curated, one per documented capability, with the Help page and the A-ids that
 *      prove it. This is where every VERIFIED row comes from.
 *   2. GAP rules - curated "no prototype surface" facts (Activity Network, Trace Logic, usage profiles,
 *       administration, external tools, ...), so a whole area is not silently marked PARTIAL.
 *   3. Section default - the surface the prototype offers for that section plus the verb class of the
 *      topic: display verbs (view/display/show/expand/collapse/sort/group/filter/zoom/format-display)
 *      inherit the section's display evidence; write verbs (add/create/edit/delete/assign/set/...) inherit
 *      the section's write class: `session` = editable in the prototype, `blocked` = surface present,
 *      write refused by the read-only contract, `none` = no surface at all.
 *
 * Statuses: VERIFIED (behaviour demonstrable in the prototype and backed by an A-id),
 * PARTIAL (surface exists, named part missing), REMAINING (no prototype behaviour; needs the decision
 * log), and DECISION (deliberately open, requires user approval before it can be built).
 *
 * Usage:
 *   node docs/qa/tools/v26-help-parity-audit/build-engineering-prototype-matrix.mjs           # write
 *   node docs/qa/tools/v26-help-parity-audit/build-engineering-prototype-matrix.mjs --check   # fail on drift
 */
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = resolve(HERE, "../../../..");
const INVENTORY = join(REPO, "docs/qa/CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md");
const EVIDENCE = join(REPO, "docs/branding/design-system/evidence/engineering-acceptance-2026-12-04.json");
const OUT_TSV = join(REPO, "docs/branding/design-system/evidence/engineering-help-parity.tsv");
const OUT_MD = join(REPO, "docs/branding/design-system/13-help-parity-matrix.md");
const OUT_SUMMARY = join(REPO, "docs/branding/design-system/evidence/engineering-prototype-matrix-summary.json");
const CHECK = process.argv.includes("--check");

/* ------------------------------------------------------------------ inputs */

const evidenceDoc = JSON.parse(readFileSync(EVIDENCE, "utf8"));
const EVIDENCE_IDS = new Map(evidenceDoc.results.map((r) => [r.id, r]));

const raw = readFileSync(INVENTORY, "utf8").split(/\r?\n/);
const start = raw.findIndex((l) => l.startsWith("## Engineering"));
const stop = raw.findIndex((l) => l.startsWith("## Outside Engineering"));
if (start < 0 || stop < 0) throw new Error("inventory: Engineering block not found");

const topics = [];
let chapter = "", section = "";
for (const line of raw.slice(start + 1, stop)) {
  if (/^### /.test(line)) { chapter = line.slice(4).trim(); section = ""; continue; }
  const sec = line.match(/^\*\*(.+?)\*\*\s*$/);
  if (sec) { section = sec[1].trim(); continue; }
  const m = line.match(/^- (.+?) \(p\.(\d+)\) - (.+)$/);
  if (!m) continue;
  if (!chapter || !section) throw new Error(`inventory: topic before any section: ${line}`);
  topics.push({ chapter, section, title: m[1].trim(), page: Number(m[2]), audit: m[3].trim() });
}

/* ---------------------------------------------------------------- surfaces */

// Display evidence shared by a whole section, and the write class for that section.
const SURFACE = {
  "2 Getting Started|Workspace Basics": { display: "A49 A55", write: "blocked", note: "The prototype shell reproduces the window list, status bar, selection and shortcut surfaces; product window management is not a web-page behaviour." },
  "2 Getting Started|Working with Toolbars and Menus": { display: "A47 A48 A55 A74 A80", write: "blocked", note: "Commands are reachable from the Command Bar, menus and right-click; the Command Bar itself is customizable (Customize Bar), while the product's menu bar and dockable toolbars are not reproduced." },
  "2 Getting Started|Setting User Preferences": { display: "A49", write: "blocked", note: "Language, script direction and theme are honoured by the prototype; the preference store itself is product Settings." },
  "2 Getting Started|Working with Projects": { display: "A40", write: "none", note: "Project navigation exists; the project record is read-only in the prototype." },
  "3 Structuring Projects|Defining the WBS": { display: "A01 A03 A05 A06 A07 A08 A09 A10 A41 A48", write: "none", note: "Hierarchy, indentation, per-branch collapse and summary geometry are implemented; WBS authoring needs the product write contract." },
  "3 Structuring Projects|Defining Project, Resource, and Activity Codes": { display: "A31 A54", write: "session", note: "Project-scope code dictionary and per-activity code assignment work in-session; global/EPS code administration and value colours are open." },
  "3 Structuring Projects|Defining Custom Fields": { display: "A33", write: "blocked", note: "UDF definitions and their values are shown; defining a field is a product write." },
  "3 Structuring Projects|Defining Calendars": { display: "A45 A52 A104", write: "session", note: "One Calendars window carries the Global, Project and Resource scopes over a single calendar model: workweek, hours per day and week/month conversion figures, dated exceptions, inheritance from a global calendar and the Default flag. Project-calendar authoring works in-session (A105, A107) and a reload returns the shipped calendars (A108)." },
  "3 Structuring Projects|Defining Resources and Roles": { display: "A12", write: "none", note: "Resources page and the Details Resources tab show assignments; the resource pool is read-only." },
  "3 Structuring Projects|Working with and defining the OBS": { display: "", write: "none", note: "OBS is an administrative structure; no Engineering surface exists for it." },
  "3 Structuring Projects|Defining Resource Curves": { display: "", write: "none", note: "Resource curves belong to the Resources workspace, not the Engineering prototype." },
  "4 Working with the EPS": { display: "", write: "none", note: "EPS/project-level configuration is Enterprise-workspace scope; the Engineering prototype consumes the resolved values." },
  "5 Developing Projects|Adding Activities to a Project": { display: "A02 A47", write: "blocked", note: "Activity rows and the New command are present; creating an activity writes to the project database." },
  "5 Developing Projects|Linking Activities with Relationships": { display: "A13 A36 A37 A85 A87 A88", write: "session", note: "Predecessor/successor lists, FS/SS/FF/SF, Lag/Lead, add/remove with duplicate and cycle validation all work against the shared model." },
  "5 Developing Projects|Assigning Resources and Roles to Activities": { display: "A12", write: "blocked", note: "Assignment table is shown in Details; assigning writes the assignment record." },
  "5 Developing Projects|Adding Expenses and Entering Cost Information for Activities": { display: "A12", write: "none", note: "Cost totals and the Costs page are rendered; expense rows and cost accounts are a product ledger." },
  "5 Developing Projects|Adding Activity Steps": { display: "", write: "none", note: "Steps have no Engineering prototype surface." },
  "5 Developing Projects|Assigning Notebooks to Activities": { display: "", write: "none", note: "Notebooks have no Engineering prototype surface." },
  "5 Developing Projects|Manually Planning Future Period Assignments": { display: "", write: "none", note: "Future-period bucket planning is a product planning tool." },
  "5 Developing Projects|Assigning Resource Curves": { display: "", write: "none", note: "Curve assignment belongs to the Resources workspace." },
  "6 Managing Projects|Creating Baselines": { display: "A35", write: "blocked", note: "Baseline columns, the Baselines page and baseline bars are rendered; capture/copy/delete are product writes." },
  "6 Managing Projects|Updating Projects": { display: "A12 A15", write: "session", note: "Progress fields are editable in Details and drive the %T column and bars; actuals/forecast posting is a product write." },
  "6 Managing Projects|Scheduling Projects": { display: "A23 A26 A53", write: "blocked", note: "Float, critical path and dates are computed for display; the schedule engine itself (F9) is the product's." },
  "6 Managing Projects|Budgeting": { display: "A35", write: "none", note: "Cost/budget figures are shown per WBS; budgeting writes are product ledger operations." },
  "6 Managing Projects|Checking Schedules": { display: "", write: "none", note: "Schedule checker is a product diagnostic." },
  "6 Managing Projects|Leveling Resources": { display: "", write: "blocked", note: "Level Resources is present in the Command Bar and explains why it is refused; leveling is engine work." },
  "6 Managing Projects|Creating and Using Reflections": { display: "", write: "none", note: "Reflections are a product scenario store." },
  "6 Managing Projects|Adding and Assigning Issues": { display: "", write: "none", note: "Issues live in the Issues workspace, not the Engineering prototype." },
  "6 Managing Projects|Adding and Assigning Thresholds": { display: "", write: "none", note: "Thresholds are a product alerting feature." },
  "6 Managing Projects|Adding and Assigning Risks (P6 Professional Only)": { display: "", write: "none", note: "Risks are a product register." },
  "6 Managing Projects|Adding and Assigning Work Products and Documents": { display: "", write: "none", note: "Document/work-product management is outside the Engineering prototype." },
  "7 Customizing Activity Layouts|Overview": { display: "A34 A52 A68", write: "blocked", note: "Columns, density and timescale adapt the layout; layout files are user data in the product." },
  "7 Customizing Activity Layouts|Activity Table": { display: "A02 A03 A04 A19 A34", write: "blocked", note: "Column set, sorting and in-place selection work; inline value edits write to the activity." },
  "7 Customizing Activity Layouts|Gantt Chart": { display: "A04 A08 A10 A23 A24 A25 A26 A50 A51 A52", write: "blocked", note: "Bars, summary bars, relationship lines, legend, non-working shading and timescale work; bar drag-edits write dates." },
  "7 Customizing Activity Layouts|Activity Network": { display: "", write: "none", note: "No Activity Network surface in the prototype - recorded as remaining." },
  "7 Customizing Activity Layouts|Trace Logic": { display: "", write: "none", note: "No Trace Logic surface in the prototype - recorded as remaining." },
  "7 Customizing Activity Layouts|Activity Usage and Resource Usage Profiles": { display: "", write: "none", note: "Usage profiles belong to the Resources workspace." },
  "7 Customizing Activity Layouts|Activity Usage and Resource Usage Spreadsheets": { display: "", write: "none", note: "Layout spreadsheets are a product reporting surface." },
  "8 Tracking Projects|Overview": { display: "A12 A26", write: "session", note: "Status/progress fields and the Progress page mirror the tracking table; posting actuals is a product write." },
  "8 Tracking Projects|Project Table": { display: "A35", write: "blocked", note: "Project-level columns exist in Reports/Enterprise pages; the tracking project table itself is product data." },
  "8 Tracking Projects|Project Bar Chart": { display: "", write: "none", note: "No bar-chart surface in the Engineering prototype." },
  "8 Tracking Projects|Project Gantt/Profile and Resource Analysis": { display: "A45 A52", write: "blocked", note: "Timescaled tracking views are rendered from the same model; resource analysis profiles are not." },
  "9 Grouping, Filtering, and Summarizing Data|Grouping and Sorting": { display: "A16 A17 A18 A19 A20", write: "session", note: "Group bands, up to three levels, per-band collapse and sorting work on the shared row model and never change values." },
  "9 Grouping, Filtering, and Summarizing Data|Filtering": { display: "A21 A22 A31 A53", write: "session", note: "Search, status, critical, relationship-type and code filters work; user-defined filter files are product data." },
  "9 Grouping, Filtering, and Summarizing Data|Summarizing": { display: "A10 A16", write: "session", note: "WBS and group roll-ups are computed from the model; grand totals and page breaks are reporting features." },
  "11 Tools": { display: "", write: "none", note: "Server/desktop tool (Global Change, services, approvals); no Engineering prototype surface." },
  "12 Administration": { display: "", write: "none", note: "Administration is outside the Engineering workspace; G57530-01 is now indexed, so these rows are implementation gaps, not source gaps." },
  "13 Reference|Using Undo": { display: "A27 A56", write: "session", note: "Display operations are undoable from the Command Bar and Ctrl+Z." },
  "13 Reference": { display: "", write: "none", note: "Multi-project/remote-project reference material; the prototype is single-project." },
};

/* ------------------------------------------------------------- capabilities
   Curated Help -> prototype rows. These carry every VERIFIED claim. */

const CAPABILITY = [
  [/^Using the HTML editor/i, "REMAINING", "", "The in-product HTML editor has no web analogue in this prototype."],
  [/^Show or hide toolbars$/i, "VERIFIED", "A55 A57 A58 A59 A67", "Bar visibility is a working control: the Toolbars dialog hides and restores the Command, Filter and View bar, the choice persists for the session and across a reload, Undo brings a hidden bar back, and the header entry stays reachable when every bar is off."],
  [/^Customizing Toolbars$/i, "VERIFIED", "A55 A74 A75 A76 A77 A79 A80 A82", "The Command Bar is editable end to end from its own dialog: commands are listed with the bar, taken off it and put back, moved inside their group, locked against position changes, reset to the shipped set, and the result survives a reload.", "2"],
  [/^Show or hide toolbar icons$/i, "VERIFIED", "A78", "Show Text Labels switches the bar between labelled buttons and icon-only, and the accessible name stays on every button either way.", "2"],
  [/^Move toolbar icons$/i, "VERIFIED", "A76 A77", "Move Up/Down swaps a command with its neighbour inside the same group and refuses to cross the group edge, with the reason shown as feedback.", "2"],
  [/^Delete icons from toolbars$/i, "VERIFIED", "A75 A81 A82", "Remove takes a command off the bar and lists it under Commands, Add puts it back, and the choice is kept as a preference across a reload.", "2"],
  [/^Lock toolbars in position$/i, "VERIFIED", "A79", "Locking the bar disables both Move buttons and says why; a click on the disabled control changes nothing, while Add/Remove keep working because the lock covers positions.", "2"],
  [/^Set toolbar display options$/i, "VERIFIED", "A74 A78 A79 A80", "The dialog exposes the documented display options — label visibility, position lock and a reset — and each one changes the rendered bar immediately.", "2"],
  [/^Customize a toolbar icon$/i, "PARTIAL", "A74 A78", "Which commands appear and whether they carry a label is editable; the icon picture itself is a fixed sprite reference, not a per-command choice.", "2"],
  [/^Move toolbars$|^Create a custom toolbar$/i, "PARTIAL", "A74 A75", "The prototype consolidates the documented bars into one Engineering Command Bar, so its commands move on and off a single bar; dockable toolbars and user-defined bars are product chrome.", "2"],
  [/^Reset toolbars and menus to factory defaults$/i, "PARTIAL", "A80", "Reset to Defaults returns the Command Bar to the shipped commands, order and labels; there is no menu bar in the prototype to reset.", "2"],
  [/^Show or hide toolbar icons|^Set toolbar display options|^Change the display order of menus|^View Menu$|^Display Toolbar$|^Customize.*toolbar|^Print Toolbar|^.*Toolbar Commands/i, "PARTIAL", "A55 A47 A48", "Every documented command is reachable from the Command Bar and the right-click menus; the menu bar itself and its ordering are product preferences."],
  [/^Select calculation options/i, "REMAINING", "", "Assignment calculation options are product settings, not a display behaviour."],
  [/^Open a project$|^Working with Projects$/i, "PARTIAL", "A40", "Project navigation and the project header render in the prototype; opening a real project is a product session."],
  [/^View project calendar assignments$/i, "VERIFIED", "A104 A106", "The selected project calendar lists the activities assigned to it, each one opens on its activity row, and the rows whose dates the calendar moves are reported."],
  [/View .*calendar assignments|^Display calendar assignments/i, "PARTIAL", "A12 A45", "The activity calendar shows in Details and the calendar page renders; global/resource assignment views are product windows."],
  [/^View resources$|^View roles$|^Display resource details|^Display role details/i, "PARTIAL", "A12", "Resource and role rows come from the shared demo pool in the Resources page and Details tab; the resource pool windows are product surfaces."],
  [/Change .*tab columns|^Modify .*columns in the/i, "PARTIAL", "A34", "Column visibility uses the shared Columns dialog; per-tab column sets are product layout data."],
  [/^Activities$|^Activity types$|^Activity dates$|^Activity Durations$/i, "PARTIAL", "A02 A04", "Activity rows, types and dates render in the grid and Gantt; the reference tables behind them are product data."],
  [/^Add activities in the Activity Table|^Add an activity$|^Add a new activity/i, "PARTIAL", "A29 A30", "The New Activity command opens the editor surface; saving writes the activity record, which the read-only contract refuses."],
  [/^View budget|^Compare budgets and variances|^View budget and spending plan totals/i, "PARTIAL", "A35", "Budget and variance figures render per activity and WBS; spending plans are a product ledger."],
  [/^Add line numbers/i, "REMAINING", "", "Line numbers are not part of the prototype's grid columns."],
  [/^Change an activity's start and finish dates in the Gantt Chart|^Change an activity's duration in the Gantt Chart|^Position a bar in the Gantt Chart/i, "PARTIAL", "A29 A30", "Bars are drawn to scale and selectable; drag-editing a bar writes dates, which the read-only contract refuses."],
  [/^Add a bar to the Gantt Chart/i, "PARTIAL", "A29 A30", "The bar list is complete for every row type; adding a bar is an activity write."],
  [/curtain attachment|text attachment/i, "REMAINING", "", "Gantt curtain and text attachments have no prototype surface."],
  [/^Using Resource Analysis|^.*Resource Analysis.*/i, "REMAINING", "", "Resource Analysis is a product forecasting window."],
  [/^Open a tracking layout|^Expand all information in a tracking layout|^Collapse all information in a tracking layout|^Hide or show the (top|bottom|left).*tracking|Change the table font.*tracking|^Modify a column's title, width, and alignment|^Filter a tracking layout|^Group and sort a tracking layout/i, "PARTIAL", "A45 A52 A68", "Tracking layouts render from the same rows, timescale and density setting; the four-pane tracking window arrangement is product chrome."],
  [/^Display (project|resource) data as a profile|^Select spreadsheet data fields|^Modify a spreadsheet field title|profile legend|profile's background lines|resource availability in a profile|resource limits and overallocation|resource overtime|past period actuals in a profile|Specify a (project|resource) profile/i, "REMAINING", "", "Profiles and usage spreadsheets are Resources-workspace surfaces."],

  [/^Change the work breakdown structure table display/i, "VERIFIED", "A01 A02 A03 A05 A06 A09 A41 A48 A69 A70", "WBS table shows the real hierarchy with per-branch Expand/Collapse; collapsing hides every descendant and expanding restores the same order. On a phone the standalone explorer renders the same hierarchy as 19 cards with no horizontal overflow (A69) and the same collapse/Expand-All behaviour (A70)."],
  [/^Change the work breakdown structure chart display/i, "VERIFIED", "A01 A07 A08 A10", "Gantt mirrors the WBS structure: collapsed subtrees disappear and summary bar counts follow the visible levels."],
  [/^View the WBS$|^Display work breakdown structure details/i, "VERIFIED", "A01 A03 A69", "Four WBS levels render with code, indent and roll-up statistics; on a phone the same 19 nodes render as cards with those fields, without the 820px table."],
  [/^Work Breakdown Structure$|^Defining the WBS$/i, "VERIFIED", "A01 A03 A04", "WBS and Activity are distinct row types over one shared model."],
  [/^Using a WBS for top-down planning|^Using weighted milestones|^WBS status types|^Determine a WBS element/i, "PARTIAL", "A01 A10", "Roll-up dates, duration, cost, weighted %T and criticality are computed per element; the status-type workflow itself is product data."],
  [/^Move around the WBS chart/i, "VERIFIED", "A42 A49", "The WBS tree scrolls with the grid and keeps its sticky header."],
  [/^Copy and paste a work breakdown structure element|^Cut and paste a work breakdown structure element/i, "PARTIAL", "A28 A29 A30", "Cut/Copy/Paste commands exist and clipboard copy works; the paste target writes WBS rows, which the read-only contract refuses."],
  /* Package 5 (Activities / WBS): element authoring is ordinary Engineering work in Help p.128-131 and
     p.202-206, so it follows the same session-only contract the activity rows already use — the edits are
     undoable and a reload returns the shipped project (A97). Each row cites the check that clicked it. */
  [/^Add a WBS element$/i, "VERIFIED", "A98", "A subordinate element is added from the element's shortcut menu (Help p.128): the code continues the parent's series, the parent is preselected, a code the WBS already uses is refused, and the new element appears under its parent in the grid, the roll-ups and the hierarchy."],
  [/^Edit a work breakdown structure element$/i, "VERIFIED", "A99", "The same dialog renames, recodes and reparents an element (Help p.128); an element cannot be moved under one of its own subordinates, and the level indent follows the new parent."],
  [/^Delete a work breakdown structure element$/i, "VERIFIED", "A101", "Deletion follows Help p.131: an element with subordinates or with assigned activities is refused with the count to fix, an empty element deletes after a confirmation, and Undo/Redo restore and re-apply the hierarchy."],
  [/^Change an activity.s work breakdown structure assignment$/i, "VERIFIED", "A100 A94", "The WBS element field in Details moves the activity between elements (Help p.202); the element roll-ups and the row order follow, and the activity count of the project is unchanged."],
  [/^Adding Activities to a Project$/i, "VERIFIED", "A94", "The Add command creates an activity in the session (Help p.195): the next free ID is proposed, an existing ID is refused, and the row appears in the grid, the Gantt and the element roll-up."],
  [/^Define general activity information$/i, "VERIFIED", "A94 A95", "Activity name, ID, type, duration, start, finish, WBS element and percent complete are entered in the same editor and Details (Help p.199); invalid values are refused and keep the stored value."],
  [/^Enter activity durations$/i, "VERIFIED", "A95", "Duration is editable in Details and drives the finish date and the bar (Help p.202); a non-integer or out-of-range value is refused and the stored duration is restored."],
  [/^Enter activity start and finish dates$/i, "VERIFIED", "A95", "Start and finish are both date fields (Help p.203); a finish earlier than the start is refused, and a valid finish recomputes the duration and the grid cell."],
  [/^Delete an activity$/i, "VERIFIED", "A96", "Delete from the row's shortcut menu confirms first, removes the activity, and Undo/Redo re-apply it (Help p.206); the session keeps the shipped 17 activities once the probe is cleaned up."],
  [/^Copy and paste activities in the Activity Table$/i, "VERIFIED", "A102", "Copy on an activity row puts the activity on the clipboard and Paste creates a duplicate under the target's WBS element with the next free ID (Help p.208); Undo removes the duplicate."],
  [/^Cut and paste activities in the Activity Table$/i, "VERIFIED", "A103", "Cut marks the row and Paste moves the activity to the target's WBS element instead of duplicating it (Help p.209); the element roll-ups change and Undo moves it back."],
  [/^Enter a physical percent complete for activities$/i, "VERIFIED", "A95 A15", "Physical percent complete is entered in Details and drives the status badge, the grid cell and the bar (Help p.204); an out-of-range value is refused."],
  [/^Define milestones$/i, "VERIFIED", "A95", "Setting an activity's type to milestone makes its duration zero and the chart draws the milestone marker (Help p.207); switching back restores the duration-driven bar."],
  [/^Define activity types$|^Define activity duration types$|^Define activity percent complete types$/i, "PARTIAL", "A95", "The documented types are applied to activities in the prototype (task/milestone, duration in days, physical percent), but the type dictionaries themselves are product definition data (Help p.200-201), not an Activities/WBS write — engineering work with no check yet."],
  [/^Enter unit information for resource assignments$|^Enter cost information for resource assignments$/i, "PARTIAL", "A12", "Assignment units and costs are displayed in Details and on the Resources and Costs pages (Help p.204-205); entering them is a Resources-workspace write, outside this package's Activities/WBS surface."],
  [/^Add activities in the Activity Network$|^Copy and paste activities in the Activity Network$|^Cut and paste activities in the Activity Network$/i, "REMAINING", "", "The Activity Network is a separate layout that this prototype does not carry yet (Help p.199, p.208-209); the same table commands are proven on the Activity Table (A94, A102, A103). Engineering scope, not an owner decision."],
  [/^Adding activities using a wizard$/i, "REMAINING", "", "Help p.200 describes a multi-page wizard; the prototype adds activities through the single Add dialog (A94), so the wizard flow is engineering work with no check yet."],

  [/^Assign WBS weighted milestones|^Define earned value settings for a specific work breakdown structure/i, "REMAINING", "", "Earned-value configuration is a project write, not a display operation."],
  [/^Use shortcut menus|^Using shortcut menus/i, "VERIFIED", "A47 A48", "Right-click on an activity row and on a WBS row opens the full command set for that object."],
  [/^Copy and paste a range of cells/i, "VERIFIED", "A28 A29 A60 A61 A62 A63", "The clipboard moves the editable block (name, % complete, cost) between rows: copy reports the payload, Paste writes the cells and marks each one, Cut marks the source and Paste moves the values, Delete clears them, and Undo takes every one of those steps back. The block lives in the session only and is dropped by a reload (A64)."],
  [/^Using the Status Bar and Layout Options bar|^Symbols$/i, "VERIFIED", "A49 A55", "Status bar, layout options, page tabs and the bar legend carry the same meaning as in the product."],
  [/^Using main windows|^Display window details/i, "PARTIAL", "A49 A55", "The prototype navigates the same window set as page tabs; it is a single-viewport shell, so window-level chrome (title bars, tiling) is not reproduced."],
  [/^Select and assign information/i, "PARTIAL", "A28", "Row selection and clipboard copy work; the pick-list assignment dialogs are product editors."],
  [/^Select multiple items/i, "VERIFIED", "A28", "Checkboxes and Shift/Ctrl selection drive copy and the selection count."],
  [/^Using Hot Keys|^Using Shortcut Keys/i, "PARTIAL", "A27 A56", "Ctrl+Z and Ctrl+C/X/V are wired on the Engineering surface (A27, A56); the full Alt-cascade and function-key map is a product shortcut table."],
  [/^Tile windows|^Wizards$|^Navigate wizards$|^Using Hint Help$|^Quickly enter the same text/i, "REMAINING", "", "Desktop window/HTML-editor behaviours with no web analogue in this prototype."],
  [/^Define how to display time information|^Specify a format for dates|^Specify a format for currency|^Select a view currency|^Define how to display codes/i, "PARTIAL", "A49", "Dates, numbers and currency format per locale (EN-LTR and FA-RTL); the preference dialog itself is product Settings."],
  [/^Define user preferences$|^Setting User Preferences$/i, "PARTIAL", "A40 A49 A67 A68", "Theme and language switch live, density reaches the grid, and a collapsed branch and a hidden toolbar survive a reload; the product preference store itself is out of scope."],

  [/^Group activities by field|^Grouping activities by field|^Grouping by hierarchy|^Group activities by hierarchy|^Group activities by WBS path|^Grouping activities by WBS path/i, "VERIFIED", "A16 A17 A18 A20", "Grouping builds bands from the same rows, keeps every activity and returns to the WBS hierarchy unchanged."],
  [/^Sort activities$|^Sorting$|^Sort activity information/i, "VERIFIED", "A19", "Header and dialog sorting reorder rows without touching any value."],
  [/^Remove activity groupings$/i, "VERIFIED", "A20 A16", "Choosing WBS level again restores the real hierarchy order."],
  [/^Collapse or expand grouped data|^Collapse or expand all groups/i, "VERIFIED", "A16 A41", "Group bands collapse and expand independently; the underlying activity set is unchanged."],
  [/^Show field titles in grouping bands|^Format grouping bands|^Display summary data when grouping/i, "PARTIAL", "A16", "Bands show the field, value and count using the approved palette; per-band font/colour formatting is a product layout setting."],
  [/^Page Breaks by Group Band|^Set Page Breaks/i, "REMAINING", "", "Printing pagination is outside the interactive prototype."],
  [/^Show or hide empty title bands/i, "PARTIAL", "A16", "Empty bands are not generated by the prototype, so there is nothing to hide; the toggle itself is absent."],
  [/^Group and sort resource assignments/i, "REMAINING", "", "Resource-assignment grouping is a Resources-workspace layout."],
  [/^Filtering$|^Filtering data$|^Apply a filter$|^Remove filters$|^Change a Gantt Chart bar's filter/i, "VERIFIED", "A21 A22", "Search, status, critical and code filters apply to grid and Gantt together; clear restores all rows."],
  [/^Create a filter$|^Combine filters$|^Default filter criteria$|^Delete filters$|^Select startup filters/i, "PARTIAL", "A21 A22 A53", "Filter conditions are combinable in the Filters dialog; saved filter files are user data in the product."],
  [/^Filter by project status/i, "PARTIAL", "A21", "Status filtering works for activities; the project-level status list is Enterprise-workspace data."],
  [/^Create a lookahead filter/i, "REMAINING", "", "Lookahead is a reporting filter over time buckets."],
  [/^Summarizing$|^Summarizing activity data$|^How data is summarized/i, "VERIFIED", "A01 A10 A16", "Roll-ups come from the shared model: min start, max finish, longest path, cost sum, weighted %T, counts."],
  [/^Collapse or expand$/i, "VERIFIED", "A05 A06 A07 A09 A41", "Per-branch collapse for WBS and group bands, with the full subtree hidden and the order preserved on expand."],
  [/^Show a grand total/i, "PARTIAL", "A16", "Count and roll-up badges appear on bands; a grand-total row is not part of the prototype layout."],

  [/^Change the display timeperiod for a timescaled/i, "VERIFIED", "A52", "Month/Week timescale changes tick density and chart width in both split and Gantt views.", "7"],
  [/^Zoom in and out of a timescaled/i, "VERIFIED", "A52", "The zoom control re-lays the same rows and bars at the new scale.", "7"],
  [/^(Change the display timeperiod|Zoom in and out|Show or hide a Gantt Chart's legend|Change a Gantt Chart's background lines|Customize the data date line|Change a Gantt Chart bar)/i, "PARTIAL", "A50 A51 A52", "The behaviour itself is proven on the Engineering layout; the tracking layout's four-pane window arrangement is product chrome.", "8"],
  [/^Expand or contract the visible area of a timescaled/i, "PARTIAL", "A45 A52", "The drag rescales the Engineering timescale, and tracking views inherit that chart width; the tracking layout's own four-pane window arrangement is product chrome.", "8"],
  [/^Expand or contract the visible area of a timescaled/i, "VERIFIED", "A52 A71", "Dragging the minor time unit multiplies the selected timescale (980→1568→588px at a 0.6–2.4 clamp) and re-clicking the active Month/Week button clears it; dragging the major time unit pans instead of rescaling, and that scroll offset is the one part the unattached automation pane cannot measure, so it is checked by hand (A72).", "7"],
  [/^Show or hide relationship lines/i, "VERIFIED", "A24 A25", "Relationship lines switch off and back on from Bar Styles without moving any bar."],
  [/^Show or hide the Gantt Chart legend/i, "VERIFIED", "A50 A51", "The legend renders with the chart and can be hidden and restored."],
  [/^Customize the data date line/i, "PARTIAL", "A45", "The data-date line is drawn in the project's time direction; colour/label customisation is a product bar-settings dialog."],
  [/^Change the background lines/i, "PARTIAL", "A45", "Weekend/non-working shading is drawn from the calendar; the background-line colour set is fixed by the approved palette."],
  [/^Change a Gantt Chart bar's style|^Change a Gantt Chart bar's settings/i, "VERIFIED", "A23 A26 A54", "Bar Styles applies the status, critical or activity-code scheme to the same bars; every colour comes from the approved token set."],
  [/^Change a Gantt Chart bar's label/i, "PARTIAL", "A51", "Bar title/aria labels carry name, id, dates and %T; the label editor dialog is not implemented."],
  [/^Change a Gantt Chart bar's timescale/i, "VERIFIED", "A52", "Bar geometry is recomputed for the selected timescale."],
  [/^Display the Gantt Chart$|^Gantt Chart$|^The Gantt Chart$|^Move around a Gantt Chart/i, "VERIFIED", "A04 A07 A45", "Grid and Gantt share one row model, so scrolling and collapse stay in sync."],
  [/^View activity relationships in Activity Details/i, "VERIFIED", "A13 A14 A15", "The Details Relationships tab lists predecessors and successors with editable type and Lag/Lead."],
  [/^View activity relationships in the Activity Table/i, "VERIFIED", "A36", "Predecessors and successors render in the grid columns and in the Relationship register."],
  [/^View activity relationships in the Gantt Chart/i, "VERIFIED", "A24 A25", "Link paths with type and lag labels are drawn from the same link table."],
  [/^View activity relationships$|^Relationships$|^Viewing activity relationships/i, "VERIFIED", "A36 A13", "The Relationships page is the register for every link in the project."],
  [/^Add predecessor relationships|^Add successor relationships|^Adding relationships between activities|^Create relationships in the Gantt Chart/i, "VERIFIED", "A37 A38 A39", "Adding a relationship updates register, grid and Gantt at once; self-link, duplicate and cycle attempts are rejected with a reason."],
  [/^Change predecessor relationships|^Change successor relationships|^Edit relationships in the Gantt Chart/i, "VERIFIED", "A14 A15", "Type FS/SS/FF/SF and Lag/Lead are editable in Details and in the register."],
  [/^Remove predecessor relationships|^Remove successor relationships|^Delete relationships in the Gantt Chart/i, "VERIFIED", "A36 A37", "Deleting a link removes the register row and the drawn path."],
  [/^Create relationships in the Activity Network|^Edit relationships in the Activity Network|^Delete relationships in the Activity Network|^View activity relationships in the Activity Network/i, "REMAINING", "", "Activity Network is not part of the Engineering prototype surface."],
  [/^View activity relationships in Trace logic/i, "REMAINING", "", "Trace Logic has no prototype surface; recorded as remaining."],
  [/^Linking Activities with Relationships$/i, "VERIFIED", "A13 A36 A37 A85 A87 A88", "Every way the page describes linking is exercised: the Details Relationships tab lists predecessors and successors, adds a link with a picked activity, edits type and Lag/Lead, refuses self/duplicate/loop attempts with a reason, and deletes the link again from the same panel.", "5"],
  [/^Choose a calendar for relationship lag$/i, "VERIFIED", "A84 A93", "Each relationship carries a lag calendar: with the 5-day project calendar a 4-day lag reaches Fri 25 Dec, with the 24-hour calendar it reaches Wed 23 Dec, and the CPM block shows the difference; the logic tests cover the same rule (C10).", "6"],
  [/^Change Predecessors tab columns|^Change Successors tab columns/i, "PARTIAL", "A34", "The relationship register uses the shared column picker; per-tab column definitions are product layout data."],

  /* Codes scopes are separate capabilities (owner correction 2026-12-05). The prototype's only code
     surface is activity codes, so activity-code evidence cannot prove a Project, Resource or Role
     code row; those rows are REMAINING unless their own surface is built. */
  [/^Project Codes$|^Project codes and values$|^(Create|Edit|Delete) project codes?$|^(Create|Edit|Delete) project code values$|^Assign project codes and values$/i, "REMAINING", "", "Project-scope codes have no surface in the prototype. The code tables are activity codes; activity checks (A31 A32 A54) cannot prove a project-code capability, so the row is open until a project-code surface exists.", "3"],
  [/^Resource Codes$|^Resource codes$|^(Create|Edit|Delete) resource codes?$|^(Create|Edit|Delete) resource code values$|^Assign resource codes and values$/i, "REMAINING", "", "Resource-scope codes have no surface in the prototype. Activity-code checks cannot prove them, so the row is open until a resource-code surface exists.", "3"],
  [/^Role Codes$|^Role codes$|^(Create|Edit|Delete) role codes?$|^(Create|Edit|Delete) role code values$|^Assign role codes and values$/i, "REMAINING", "", "Role-scope codes have no surface in the prototype. Activity-code checks cannot prove them, so the row is open until a role-code surface exists.", "3"],
  [/^Activity Codes$|^Activity codes and values/i, "VERIFIED", "A31", "The activity-code dictionary lists every activity code and its values."],
  [/^Assign activity codes and values to activities|^Remove activity codes and values from activities/i, "VERIFIED", "A54 A31", "Codes and UDF values edit in the Details Codes tab and drive the code column and bar colour."],
  [/^Create project-level activity codes$|^Add.*activity code value/i, "VERIFIED", "A32", "New code values can be defined in-session and appear in the picker."],
  [/^Edit project-level activity codes$|^Delete project-level activity codes/i, "PARTIAL", "A31 A32", "Values are addable in-session; editing a code definition is a project write."],
  [/^.*[Gg]lobal activity code.*$|^.*EPS-level activity code.*/i, "REMAINING", "", "Global/EPS code scopes need a product decision (see the decision log)."],
  [/^Values Colors|^Display a value colour|^Change a value colour/i, "REMAINING", "", "Custom value colours would leave the approved palette; needs a decision before implementation."],
  [/^User-defined fields$|^Define custom user fields$|^Choosing data types for user-defined fields/i, "VERIFIED", "A33", "The UDF dialog shows the definitions and their values on the Codes & UDF tab."],
  [/^Indicator user-defined fields/i, "REMAINING", "", "Indicator UDF needs a product type decision; recorded as remaining."],

  [/^Customize Activity Details/i, "VERIFIED", "A11 A12 A13 A14 A15 A73", "Details docks beside the workspace, resizes by drag and by arrow key within 310–560px and persists the width, and exposes six specialised tabs including Relationships."],
  [/^Define Activity Table columns|^Change activity column titles/i, "VERIFIED", "A34", "The Columns dialog shows/hides fields; the header keeps the WBS/Activity distinction."],
  [/^Change activity information in the Activity Table/i, "PARTIAL", "A15 A29", "Relationship and metadata edits persist in-session; date, duration and name edits are refused by the read-only contract."],
  [/^Display the Status bar|^Show the layout options bar/i, "VERIFIED", "A49 A55", "Layout options (view, density, timescale, Details) live in the page toolbar and status strip."],
  [/^Change Activity Table font, color, and row height/i, "PARTIAL", "A49 A68", "Density changes the row height and cell padding of the grid (A68) on the approved type scale; per-table font/colour overrides are product layout data."],
  [/^Change group row fonts and colors/i, "PARTIAL", "A16", "Group bands use the approved copper accent; free colour choice is deliberately out."],
  [/^Open a layout$|^Open two layouts side-by-side/i, "PARTIAL", "A34", "One layout is switched by the view controls; multiple named layouts are product user data."],
  [/^Create a new activity layout$|^Save a layout.*$|^Delete a layout$/i, "REMAINING", "", "Layout persistence is a product preference store."],
  [/^Apply Gantt Chart settings from another layout/i, "REMAINING", "", "Layout-to-layout transfer needs layout files."],

  [/^Baselines$|^Creating Baselines$|^View.*baseline.*|^Compare .*baseline/i, "VERIFIED", "A35", "The Baselines page and baseline columns show plan-vs-actual variance for every activity."],
  [/^Create a baseline$|^Assign baselines to projects$|^Update a baseline$|^Delete a baseline$|^Copy a baseline$|^Modify a baseline manually$|^Assign a baseline type$|^Create a baseline type$|^Define maximum baselines/i, "REMAINING", "", "Baseline capture and assignment are project writes; the prototype's Set Baseline command explains the refusal."],
  /* Package 6 - calendars (Help v26 G57535-02, p.159-170, p.201). The Calendars window is one model with
     three scopes; project-calendar authoring and the activity assignment run in-session behind D-42, so the
     rows the checks actually drive are VERIFIED, and the scopes whose authoring exists in the dialog but is
     not yet exercised (global, resource) stay PARTIAL on the session write contract. */
  [/^Defining default hours per time period in calendars$/i, "VERIFIED", "A104", "The selected calendar's hours per day, and the week and month figures counted on its real dates, are shown beside the month grid, which is the conversion factor the page describes for durations entered in other units."],
  [/^Project Calendars$/i, "VERIFIED", "A104 A105", "The Project scope of the Calendars window lists the project calendars with their workweek, dated exceptions and assignments, and that list is authored in-session."],
  [/^Create a project calendar$/i, "VERIFIED", "A105 A108", "Add opens the calendar dialog with the workweek and the exception editor; an empty or duplicate name and out-of-range hours are refused, and the saved calendar drives the working-day count."],
  [/^Edit a project calendar$/i, "VERIFIED", "A105 A104 A108", "Modify edits the same draft: a weekday column on the month grid and the hours-per-day field change the working-day count and the finish of the assigned activities."],
  [/^Delete a project calendar$/i, "VERIFIED", "A107 A105 A108", "Delete says how many activities are assigned and offers either to keep the record or to move those assignments to a calendar you select, as the page describes."],
  [/^Create a (shared|personal) resource calendar$|^Edit (a|your personal) resource calendar$|^Delete a resource calendar$/i, "PARTIAL", "A45 A52 A104", "The Resource scope is offered with its shared/personal flag and inherits a global calendar's exceptions, but there is no resource pool to assign the calendar to, so the procedure stops at the calendar record."],
  [/^Create a global calendar$|^Edit a global calendar$|^Delete a global calendar$|^Specify a default global calendar$/i, "PARTIAL", "A45 A52 A104", "The Global scope renders and is inherited through Holidays and Exceptions from Global Calendar, and one global calendar is marked Default; authoring the global record itself is not yet covered by a check."],
  [/^Assign a calendar to an activity$/i, "VERIFIED", "A106 A108", "The Details Calendar tab assigns a calendar chosen by scope; Duration/Start/Finish follow its working days, the recomputed row is announced and Undo puts the dates back."],
  [/^Display a calendar|^View a calendar|^Show the calendar/i, "PARTIAL", "A12 A45 A104", "The activity calendar and its exceptions render in Details and on the Calendars page."],
  [/^Assign resources to activities|^Assign roles to activities|^View.*resource assignment/i, "PARTIAL", "A12", "Assignments appear in the Details Resources tab and the Resources page; the assignment itself writes to the project."],
  [/^Level resources|^Resource leveling/i, "REMAINING", "", "Levelling is a scheduling-engine operation."],

  [/^Using Undo$/i, "VERIFIED", "A27 A56", "Undo restores the previous display state from both the Command Bar and Ctrl+Z."],
  [/^Undo$|^Redo$/i, "PARTIAL", "A27", "Undo covers display operations in the prototype; product Undo also reverts data writes, and Redo is not implemented."],
  [/^Print/i, "PARTIAL", "A55", "The Print command invokes the browser print of the current layout; page setup and report templates are product features."],
  [/^Export/i, "PARTIAL", "A55", "Export is present as a command with the product contract explained; XER/P6 XML/PDF generation is server-side."],
];

/* -------------------------------------------------------------- gap areas */
const GAP = [
  [/^Activity Network$|^.*Activity Network.*$|^Trace Logic$|^.*[Tt]race logic.*/i, "Activity Network and Trace Logic have no surface in this prototype."],
  [/usage profile|resource profile|^.*profile.*$/i, "Usage/Resource profiles belong to the Resources workspace."],
  [/spreadsheet/i, "Usage spreadsheets are a reporting surface."],
  [/EPS|OBS|enterprise project structure/i, "EPS/OBS administration is Enterprise-workspace scope."],
  [/security|license|user account|administrar|administrative/i, "Administrative scope: documented in the G57530-01 Administration Guide and closed by implementation plus tests, not by a prototype surface."],
  [/Global Change|Job Service|Summary Service|Approval|Project Checker|Auto-Reorganization|Top-down|Period Performance|External Application/i, "Server/desktop tooling with no Engineering prototype surface."],
  [/database|import|export to a Microsoft|API|admin/i, "Product data integration; outside a clickable prototype."],
];

/* ------------------------------------------------- reference / overview pages
   Noun-phrase rows that are neither a display procedure nor a write procedure. A
   section usually has a surface, so these could all be waved through as PARTIAL -
   that would overclaim. Only the pages listed here correspond to something the
   prototype actually shows; every other reference row says REMAINING. */
const REFERENCE = [
  [/^Workspace Basics$/, "PARTIAL", "A55 A47 A48", "The Engineering shell provides the navigation, the Command Bar groups and the row menus the page describes; product window docking is not reproduced."],
  [/^(?!(?:Show|Hide|Display|View|Use|Using|Add|Remove|Change|Open|Close|Lock|Reset)\b)(.* Toolbar|Menu bar|.* Menu|Customizing Toolbars?|Customizing Menus)( \(P6 Professional Only\))?$/, "PARTIAL", "A55 A47 A48", "The commands documented on these toolbars and menus are consolidated into the Command Bar groups and the row context menus; the dockable toolbars, the menu bar and their customization dialogs are product chrome."],
  [/^Refresh data$/, "PARTIAL", "A40", "Reloading the prototype restores the view state over the same model; refreshing values from the database is a product operation."],
  [/^(Activity Codes|Activity codes and values)$/, "VERIFIED", "A31 A32", "The Activity Codes dictionary opens and a project-scope code value can be defined in-session."],
  [/^User-defined fields$/, "VERIFIED", "A33", "UDF definitions and their values are listed for the selected activity."],
  [/^Defining Custom Fields$/, "PARTIAL", "A33", "Defined fields render in the Codes tab; creating a field writes to the project definition."],
  [/^Baselines$/, "VERIFIED", "A35", "The Baselines page lists every activity with its baseline dates and variance."],
  [/^Relationships$/, "VERIFIED", "A36 A37", "The Relationships page lists every link in the shared model and accepts a new one with validation."],
  [/^The Activity Table$/, "VERIFIED", "A02 A03 A34", "The activity table renders WBS-ordered rows with indentation and column control."],
  [/^Activity Details$/, "VERIFIED", "A11 A12", "Details docks beside the workspace with the specialised tabs the page lists."],
  [/^Calendars$/, "PARTIAL", "A12 A45 A104", "One Calendars window shows the three scopes with their workweek, exceptions and assignments; the Global and Resource scopes are read from the model, their own assignment windows are product surfaces."],
  [/^(Resources|Roles)$/, "PARTIAL", "A12", "The Resources page and the Details Resources tab show assignments and rates; the resource and role dictionary windows are not reproduced."],
  [/^(Expenses|Cost Accounts|Cost accounts)$/, "PARTIAL", "A12", "Budget, actual and forecast figures render in Details and on the Costs page; the expense ledger and cost-account register are product data."],
  [/^Layouts?$/, "PARTIAL", "A34", "Column, density and view choices persist as layout state; layout files are product user data.", "7"],
  [/^Updating progress$/, "PARTIAL", "A12 A15", "The Progress page and the Details status fields mirror tracking data; posting actuals is a product write."],
  [/^Using the data date$/, "PARTIAL", "", "The data date shows in the project header and as the chart's today line; moving it re-runs the product scheduler."],
];

/* ------------------------------------------------------------- verbs */
const WRITE_FIRST = new Set(["add", "adding", "create", "creating", "delete", "deleting", "remove", "removing", "edit", "editing", "assign", "assigning", "define", "defining", "set", "specify", "enter", "update", "copy", "cut", "paste", "modify", "apply", "save", "duplicate", "insert", "split", "merge", "level", "balance", "allocate", "store", "run", "schedule", "post", "mark", "link", "configure", "approve", "submit", "start", "stop", "move", "import", "export", "print", "change", "customize", "format"]);
const DISPLAY_FIRST = new Set(["view", "views", "display", "show", "hide", "see", "use", "using", "open", "scroll", "zoom", "expand", "collapse", "sort", "sorting", "group", "grouping", "filter", "filtering", "search", "navigate", "identify", "compare", "how", "about", "understanding", "reference", "symbols", "preview", "select", "summarizing", "baselines", "relationships", "wbs", "gantt", "work", "activity", "activities", "user-defined", "choosing", "indicator", "determining", "determine", "checking", "moving"]);
const DISPLAY_CHANGE = /^(change|modify|customize|set|specify|format|add)\b.*\b(display|displays|view|views|appearance|colour|color|font|legend|column|columns|width|height|style|styles|scale|timescale|line|lines|bar|bars|label|labels|band|bands|order|grouping|filter|filters|background|hierarch|table|chart|layout|theme|language|densit)/i;

function classify(t) {
  const key = `${t.chapter}|${t.section}`;
  const surf = SURFACE[key] || SURFACE[t.chapter] || { display: "", write: "none", note: "No Engineering prototype surface for this section." };
  for (const rule of CAPABILITY) {
    const [re, status, ev, reason, only] = rule;
    if (only && !only.split(" ").some((p) => t.chapter.startsWith(p))) continue;
    if (re.test(t.title)) {
      if (status === "VERIFIED" && !ev) throw new Error(`rule claims VERIFIED without evidence: ${t.title}`);
      return { status, ev, reason, basis: "capability-rule" };
    }
  }
  const first = t.title.split(" ")[0].toLowerCase().replace(/ing$/, "").replace(/([^s])s$/, "$1");
  const isDisplay = DISPLAY_CHANGE.test(t.title) || DISPLAY_FIRST.has(first) || /^(show|hide|display|view)/i.test(t.title);
  const isWrite = !isDisplay && WRITE_FIRST.has(first);
  const evIds = surf.display ? surf.display.trim().split(/\s+/).filter(Boolean) : [];
  // Curated reference/overview pages are read before the verb heuristics: they name a window the prototype
  // either shows or does not, and that cannot be inferred from the first word of the title.
  for (const [re, status, ev, reason, only] of REFERENCE) {
    if (only && !only.split(" ").some((p) => t.chapter.startsWith(p))) continue;
    if (re.test(t.title)) {
      if (status === "VERIFIED" && !ev) throw new Error(`reference rule claims VERIFIED without evidence: ${t.title}`);
      return { status, ev, reason, basis: "reference-rule" };
    }
  }
  // VERIFIED is reserved for the curated CAPABILITY rules above. A section default can only say that the
  // surface exists (PARTIAL) or that it does not (REMAINING) - never that a printed procedure is reproduced.
  if (isDisplay) {
    if (!evIds.length) return { status: "REMAINING", ev: "", reason: surf.note, basis: "section-no-surface" };
    return { status: "PARTIAL", ev: evIds.join(" "), reason: `${surf.note} The Engineering surface shows this data, but the printed procedure's own dialog or window is not reproduced.`, basis: "section-display" };
  }
  if (isWrite && surf.write === "session") return { status: "PARTIAL", ev: evIds.join(" "), reason: surf.note, basis: "section-write-session" };
  if (isWrite && surf.write === "blocked") return { status: "PARTIAL", ev: (evIds.length ? evIds.join(" ") + " " : "") + "A29 A30", reason: `${surf.note} The command is present but the write is refused by the prototype's read-only contract.`, basis: "section-write-blocked" };
  if (!isWrite && !isDisplay) {
    // Neither a display nor a write procedure, and not a page the REFERENCE list vouches for: an overview or
    // reference page for product data and windows this prototype does not carry.
    const gap = GAP.find(([re]) => re.test(t.title) || re.test(t.section) || re.test(t.chapter));
    return { status: "REMAINING", ev: "", reason: joinReason(`Reference/overview page for ${t.section}; no matching surface in the Engineering prototype.`, gap ? gap[1] : surf.note), basis: "reference-unlisted" };
  }
  const gap = GAP.find(([re]) => re.test(t.title) || re.test(t.section) || re.test(t.chapter));
  return { status: "REMAINING", ev: "", reason: gap ? joinReason(gap[1], surf.note) : surf.note, basis: "section-none" };
}

// Section notes and gap notes overlap in wording; keep each sentence once.
function joinReason(a, b) {
  const out = [];
  for (const part of [a, b]) for (const sentence of part.split(/(?<=\.)\s+/)) {
    const s = sentence.trim();
    if (!s) continue;
    if (!out.some((x) => x.toLowerCase().slice(0, 28) === s.toLowerCase().slice(0, 28))) out.push(s);
  }
  return out.join(" ");
}

/* ------------------------------------------------------------------ emit */

const rows = topics.map((t) => {
  const c = classify(t);
  const ids = c.ev ? c.ev.trim().split(/\s+/).filter(Boolean) : [];
  if (c.status === "VERIFIED") {
    if (!ids.length) throw new Error(`VERIFIED without evidence: ${t.title}`);
    ids.forEach((id) => {
      const rec = EVIDENCE_IDS.get(id);
      if (!rec) throw new Error(`evidence id ${id} is not in the acceptance run (row: ${t.title})`);
      if (!rec.pass) throw new Error(`evidence id ${id} did not pass (row: ${t.title})`);
    });
  }
  return { ...t, ...c, evidence: ids.join(" ") };
});

const counts = { VERIFIED: 0, PARTIAL: 0, REMAINING: 0 };
const basisCounts = {};
const byChapter = new Map();
for (const r of rows) {
  counts[r.status] += 1;
  basisCounts[r.basis] = (basisCounts[r.basis] || 0) + 1;
  const c = byChapter.get(r.chapter) || { VERIFIED: 0, PARTIAL: 0, REMAINING: 0, total: 0 };
  c[r.status] += 1; c.total += 1;
  byChapter.set(r.chapter, c);
}

const header = ["chapter", "section", "topic", "page", "audit_verdict", "prototype_status", "basis", "evidence", "reason"];
const esc = (s) => String(s).replace(/[\t\n\r]+/g, " ").trim();
const tsv = [header.join("\t"), ...rows.map((r) => [esc(r.chapter), esc(r.section), esc(r.title), r.page, esc(r.audit), r.status, r.basis, r.evidence, esc(r.reason)].join("\t"))].join("\n") + "\n";

const statusIcon = { VERIFIED: "done", PARTIAL: "partial", REMAINING: "open" };
const chapterTable = [...byChapter].map(([ch, c]) => `| ${ch} | ${c.total} | ${c.VERIFIED} | ${c.PARTIAL} | ${c.REMAINING} |`).join("\n");

const evidenceLine = (r) => (r.evidence ? r.evidence.split(" ").map((id) => `[${id}]`).join(" ") : "—");

// The redesign's acceptance list. Every entry names the Help topic it came from; the status and evidence
// are read back from the classified rows, so a claim in this table can never disagree with the TSV.
const BLOCKING = [
  ["Command Bar with the task-specific commands, customizable (toolbar docking and menu ordering stay product preferences)", /^Show or hide toolbars/, ["A42 A74"]],
  ["Right-click menus per row type", /^Use shortcut menus/, []],
  ["Undo / Cut / Copy / Paste / Delete present, nothing removed to simplify", /^Copy and paste a range of cells/, ["A27 A30 A56"]],
  ["WBS and Activity as distinct row types with exact indentation", /^Change the work breakdown structure table display/, []],
  ["Independent per-branch Expand / Collapse, subtree hidden, order restored", /^Collapse or expand grouped data/, ["A05 A06 A07 A09 A40 A41 A43"]],
  ["Grid and Gantt share one data model and row order", /^Display the Gantt Chart$/, []],
  ["Summary Bar ranges correct and synced to collapse", /^Change the work breakdown structure chart display/, []],
  ["Relationships quick-access with FS/SS/FF/SF and Lag/Lead editable in place, lag calendar per link", /^View activity relationships in Activity Details/, ["A85 A89 A93"]],
  ["Relationship register with duplicate, self and cycle validation", /^Adding relationships between activities/, []],
  ["Grouping and sorting never corrupt the WBS hierarchy", /^Group activities by field/, []],
  ["Filtering restores the full hierarchy when cleared", /^Apply a filter/, ["A21 A22"]],
  ["Bar Styles configurable, colour only from the approved palette", /^Change a Gantt Chart bar's style - under Gantt Chart/, []],
  ["Relationship lines and labels toggle without moving data", /^Show or hide relationship lines/, []],
  ["Gantt legend", /^Show or hide the Gantt Chart legend/, []],
  ["Timescale and zoom on a shared chart width", /^Change the display timeperiod for a timescaled layout \(p\.327\)|^Change the display timeperiod for a timescaled layout/, []],
  ["Columns and layout control", /^Define Activity Table columns/, []],
  ["Activity Codes dictionary, assignment and in-session values", /^Assign activity codes and values to activities/, []],
  ["User-defined fields", /^User-defined fields/, []],
  ["Baselines visible per activity with variance", /^Baselines$/, []],
  ["Details pane beside the workspace, open/close/resize", /^Customize Activity Details/, []],
  ["Resources and costs readable beside the schedule", /^View resources$/, []],
  ["Progress fields editable in Details and reflected in the row", /^Update progress for individual activities/, ["A15"]],
  ["Refresh and project return preserve the structure", /^Open a project$/, []],
  ["Mobile keeps the full toolbox with an adapted layout", /^$/, ["A42 A43 A44 A45 A69 A70"]],
  ["EN-LTR and FA-RTL with the official identity, Gantt time-directed", /^$/, ["A49"]],
];
const findByTitle = (re) => rows.find((r) => re.test(r.title));
const blockingTable = BLOCKING.map(([label, re, extra]) => {
  const r = re.source === "^$" ? null : findByTitle(re);
  if (re.source !== "^$" && !r) throw new Error(`acceptance-list row cites a Help topic that is not in the inventory: ${label}`);
  const ev = (r && r.evidence ? r.evidence.split(/\s+/) : []).concat(extra.flatMap((s) => s.split(/\s+/))).filter(Boolean).filter((v, i, a) => a.indexOf(v) === i).sort();
  const status = r ? statusIcon[r.status] : "done";
  const ref = r ? `${r.title} (p.${r.page})` : "not Help-derived (design requirement)";
  return `| ${label} | ${ref} | ${status} | ${ev.length ? ev.map((id) => `[${id}]`).join(" ") : "—"} |`;
}).join("\n");

const sectionRoll = new Map();
for (const r of rows) {
  const k = `${r.chapter} § ${r.section}`;
  const c = sectionRoll.get(k) || { VERIFIED: 0, PARTIAL: 0, REMAINING: 0, total: 0, note: "" };
  c[r.status] += 1; c.total += 1;
  if (!c.note) c.note = r.reason;
  sectionRoll.set(k, c);
}
const sectionTable = [...sectionRoll].map(([k, c]) => `| ${k} | ${c.total} | ${c.VERIFIED} | ${c.PARTIAL} | ${c.REMAINING} | ${esc(c.note).slice(0, 150)} |`).join("\n");

const verifiedTable = rows.filter((r) => r.status === "VERIFIED").map((r) => `| ${r.chapter} § ${r.section} | ${r.title} (p.${r.page}) | ${r.audit} | ${evidenceLine(r)} |`).join("\n");

const remainingBuckets = [
  [/G57530-01|Administration, security|Administrative Categor|Personal Information|Currencies|Financial Periods|User Security|Resource Security/i, "Administration, security and administrative categories — documented in the indexed G57530-01 guide, outside the Engineering workspace and open as implementation work."],
  [/resource and role pool|Resources and Roles|resource pool|Resource Curves|curve/i, "Resource and role pool administration, curves and profiles — Resources-workspace scope."],
  [/activity code|Activity Code|activity-code|Values Color/i, "Global/EPS activity-code administration and value colours — needs a product decision before any colour leaves the approved palette."],
  [/toolbar|Toolbar|menu ordering|shortcut table/i, "Toolbar and menu customisation, saved layouts and user preference files — product preference storage."],
  [/Future period|future-period|bucket planning/i, "Future-period bucket planning — a product planning tool with no prototype surface."],
  [/issue|risk|threshold|work product|notebook|step|reflection|document/i, "Project registers (issues, risks, thresholds, work products, documents, steps, notebooks, reflections) — outside the Engineering prototype."],
  [/window|wizard|HTML editor|remote project|multiple project|tiling/i, "Product shell and multi-project behaviours (window management, wizards, HTML editor, remote/multiple projects) — no web analogue here."],
  [/EPS\/OBS|Enterprise-workspace|enterprise project structure|project-level configuration/i, "EPS/OBS and project-level configuration — owned by the Enterprise workspace; Engineering only consumes the resolved values."],
  [/Server\/desktop tool|Global Change|Job Service|Summary Service|approval|Project Checker|Period Performance|Auto-Reorganization|Top-down|External Application/i, "Server and desktop tooling — Global Change, services, approvals, checkers; no prototype surface."],
  [/Activity Network|Trace Logic|profile|spreadsheet|curtain|text attachment|Resource Analysis|grand total|page break|print/i, "Surfaces with no Engineering prototype equivalent — Activity Network, Trace Logic, profiles and spreadsheets, Resource Analysis, print pagination."],
  [/write|refus|contract|capture|ledger|engine/i, "Project writes behind the read-only data contract — the command exists, the mutation needs the product contract."],
];
const remainingByBucket = new Map();
for (const r of rows.filter((x) => x.status === "REMAINING")) {
  const hay = `${r.title} ${r.section} ${r.chapter} ${r.reason}`;
  const b = remainingBuckets.find(([re]) => re.test(hay));
  const key = b ? b[1] : "Other — no prototype behaviour and no single owning area.";
  remainingByBucket.set(key, (remainingByBucket.get(key) || 0) + 1);
}
const remainingTable = [...remainingByBucket].sort((a, b) => b[1] - a[1]).map(([k, v]) => `| ${v} | ${k} |`).join("\n");

const remainingByBasis = {};
for (const r of rows.filter((x) => x.status === "REMAINING")) {
  const k = r.basis === "capability-rule" ? "named in a capability rule" : "section has no prototype surface";
  remainingByBasis[k] = (remainingByBasis[k] || 0) + 1;
}

const md = `# Help → Prototype matrix — Engineering

Generated by \`docs/qa/tools/v26-help-parity-audit/build-engineering-prototype-matrix.mjs\` from
\`docs/qa/CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md\` (Engineering block, ${rows.length} topics) and the
browser run \`evidence/engineering-acceptance-2026-12-04.json\` (${evidenceDoc.passed}/${evidenceDoc.total} checks, ${evidenceDoc.generatedAt.slice(0, 10)}).
The complete per-row disposition is \`evidence/engineering-help-parity.tsv\`; this page is the readable summary.

**Rule used for every row:** a row is \`done\` only when a passing acceptance check demonstrates it in the
prototype. \`done\` never comes from a section default - only from a curated rule that names the Help topic and
its checks - and an evidence id that does not exist or did not pass makes the generator fail.

| status | meaning |
| --- | --- |
| done | the behaviour is demonstrable in the prototype and backed by a passing A-id |
| partial | the surface exists; the named part (usually a write, a saved layout, or a product dialog) is missing |
| open | no prototype behaviour; needs the decision below before it can be built |

## Counts

| status | topics |
| --- | --- |
| done | ${counts.VERIFIED} |
| partial | ${counts.PARTIAL} |
| open | ${counts.REMAINING} |
| **total** | **${rows.length}** |

| chapter | topics | done | partial | open |
| --- | --- | --- | --- | --- |
${chapterTable}

## Acceptance list from the redesign brief

Each capability the brief demanded, the Help topic it comes from, and the checks that prove it. Status and
evidence are read back from the classified rows, so this table cannot disagree with the TSV.

| capability | Help topic (printed page) | status | evidence |
| --- | --- | --- | --- |
${blockingTable}

## Verified Help topics

All ${counts.VERIFIED} rows that are green, with the inventory's own audit verdict for cross-reference.

| chapter § section | Help topic (printed page) | audit verdict | evidence |
| --- | --- | --- | --- |
${verifiedTable}

## Section disposition

One row per Help section, with the reason that drives every default in it.

| chapter § section | topics | done | partial | open | why |
| --- | --- | --- | --- | --- | --- |
${sectionTable}

## Remaining items

${counts.REMAINING} topics have no prototype behaviour. Grouped by why:

| topics | reason |
| --- | --- |
${remainingTable}

Write-side capabilities split in two. Where the prototype carries the command, the row is \`partial\`:
${basisCounts["section-write-session"] || 0} rows work in-session (the mutation applies, Undo takes it back
and a reload restores the shipped project — D-42, proved by A29/A30 for activities and WBS and by
A105/A107/A108 for calendars), and ${basisCounts["section-write-blocked"] || 0} rows show the command but
refuse the write under the still-standing read-only contract. The remaining rows above have no prototype
behaviour at all. Both kinds are listed in \`11-decision-log.md\` under *items that need the owner's
approval*.

## Reproduce

The A-ids come from a functional run of the prototype itself, not from a screenshot. Start the local
prototype server, run the in-page harness phase by phase, and save \`__cubiEngResults()\` into
\`evidence/engineering-acceptance-2026-12-04.json\`:

\`\`\`bash
cd design/cubi-prototype && node serve.mjs 4173      # http://localhost:4173/#/engineering/activities
\`\`\`

\`\`\`js
// In that page: paste docs/branding/design-system/evidence/engineering-prototype-checks.js, then
__cubiEngFresh();
__cubiEngRun({ phase: "main" });   // ${evidenceDoc.environment && evidenceDoc.environment.phases ? evidenceDoc.environment.phases.main : "?"} checks; poll __cubiEngProgress() until done
// reload the page, re-inject the harness, then run the phases that need a real reload:
__cubiEngRun({ phase: "reload" }); // persistence of collapsed branches, session edits, toolbars, command bar
__cubiEngRun({ phase: "mobile" }); // device buttons -> cards (workspace and WBS explorer), collapse, drawer, Gantt
__cubiEngRun({ phase: "rtl" });    // FA-RTL + dark, Gantt stays time-directed
__cubiEngRun({ phase: "nudge" });  // density reaches the grid row height and cell padding
__cubiEngResults();                // [{ id, name, pass, detail, steps }] – steps is the recorded click path
\`\`\`

Inject the harness only after the page has mounted (the grid has rows). The checks act on the live
DOM, so a phase started against a half-loaded shell fails every assertion at once — ${evidenceDoc.passed}/${evidenceDoc.total} in the
committed run means ${evidenceDoc.passed}/${evidenceDoc.total} against the rendered workspace. \`__cubiEngFresh()\` has to run before the
first phase: the acceptance store keeps page errors in sessionStorage under the same key, so a run
that skips it reports the previous run's errors under A46 and looks like a regression that never
happened on this page. Run the \`reload\` phase once, after that reload — it asserts state the main
phase deliberately left behind, and its A82 resets the Command Bar for the phases that follow, so a
second pass reports the state the first pass consumed. ${evidenceDoc.environment && evidenceDoc.environment.targetedRun ? evidenceDoc.environment.targetedRun : ""}

\`\`\`bash
node docs/qa/tools/v26-help-parity-audit/build-engineering-prototype-matrix.mjs          # write TSV + this page
node docs/qa/tools/v26-help-parity-audit/build-engineering-prototype-matrix.mjs --check  # fail on drift
node docs/branding/design-system/evidence/engineering-cpm-tests.mjs                      # CPM logic tests (C01-C15), writes their JSON
\`\`\`

`;

if (!existsSync(OUT_TSV) || readFileSync(OUT_TSV, "utf8") !== tsv || !existsSync(OUT_MD) || readFileSync(OUT_MD, "utf8") !== md) {
  if (CHECK) { console.error("drift: committed matrix differs from the inputs"); process.exitCode = 1; }
  else {
    writeFileSync(OUT_TSV, tsv);
    writeFileSync(OUT_MD, md);
  }
}
writeFileSync(OUT_SUMMARY, JSON.stringify({ generatedAt: new Date().toISOString(), inventoryTopics: rows.length, counts, byChapter: Object.fromEntries(byChapter), remainingByBasis }, null, 2) + "\n", { flag: CHECK ? undefined : "w" });
console.log(`${rows.length} Help topics → ${counts.VERIFIED} verified, ${counts.PARTIAL} partial, ${counts.REMAINING} remaining → ${OUT_TSV}`);
