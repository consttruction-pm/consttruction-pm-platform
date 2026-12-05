# 08 — Prototype guide

**Location:** [`design/cubi-prototype/`](../../../design/cubi-prototype/)  
**Type:** zero-dependency static application (HTML, CSS, ES modules)  
**Data:** synthetic only; labelled in the UI and in every screenshot

## 1. Run

```bash
cd design/cubi-prototype
node serve.mjs 4173
```

Open <http://127.0.0.1:4173/>. The server binds to 127.0.0.1, serves read-only files, sets
`no-store`, and sends a strict CSP. No network requests are made by the page; fonts are
self-hosted.

> ES modules require an HTTP origin. Opening `index.html` directly from `file://` will not
> load the app in Chrome. Use the server above.

## 2. Routes

| Hash | Screen |
|---|---|
| `#/workbench` | Personal Workbench |
| `#/engineering/activities` | Activities split (table + Gantt) |
| `#/engineering/wbs` | WBS / full activity table |
| `#/engineering/gantt` | Gantt focus |
| `#/engineering/resources` | Resources and workload |
| `#/engineering/costs` | Cost control |
| `#/engineering/progress` | Progress and performance |
| `#/engineering/calendars` | Calendars |
| `#/engineering/reports` | Engineering reports entry |
| `#/enterprise` | Enterprise portfolio |
| `#/scenario` | Scenario comparison |
| `#/reports` | Monthly report |
| `#/assistant` | CUBI AI workspace |
| `#/settings` | Settings |
| `#/system` | Design-system gallery |

## 3. Demo query parameters

Used for deterministic screenshots; safe for reviewers.

| Parameter | Values | Effect |
|---|---|---|
| `screen` | `workbench`, `engineering-activities`, `engineering-wbs`, `engineering-gantt`, `engineering-resources`, `engineering-costs`, `engineering-progress`, `engineering-calendars`, `engineering-reports`, `enterprise`, `scenario`, `reports`, `assistant`, `settings`, `system` | Initial route (nav clicks take over afterwards) |
| `theme` | `light`, `dark` | Titanium Light / Deep Navy Dark |
| `lang` | `en`, `fa` | English LTR / Persian RTL |
| `device` | `desktop`, `tablet`, `mobile` | Simulated frame and adaptations |
| `density` | `comfortable`, `standard`, `compact` | Density tokens |
| `drawer` | activity ID, e.g. `A220` | Opens the details drawer |
| `assistant` | `1` | Opens the assistant drawer over the current screen |
| `motion` | `reduced` | Collapses motion durations |

Example:
`http://127.0.0.1:4173/?screen=engineering-activities&theme=dark&lang=fa&drawer=A220`

## 4. Interactions to try

1. **Workbench:** open a project, resume Engineering, open the assistant.
2. **Filter:** type “piling”, then “clear”; search resets focus to the field.
3. **Sort:** click Duration, Start, Finish, %, Float or Cost headers.
4. **Views:** switch Table / Split / Gantt; drag the divider; focus it and use arrow keys.
5. **Zoom:** Month / Week on the Gantt. Drag the day-scale strip sideways to expand or contract the
   visible area and the month strip to pan the window — re-clicking Month/Week clears the drag
   multiplier, which is also the keyboard path back (Help p.327).
6. **Selection:** click a row; open details from the activity name or right-click row menu.
7. **Details:** switch General → Relationships → Resources → Costs; close with Esc. The panel, its tab
   and the activity it shows survive a reload. On the Relationships tab, use Add predecessor / Add
   successor to create a link with a picked activity, edit FS/SS/FF/SF, Lag/Lead and the lag calendar
   (5-day or 24h) in place, or remove a link with the row's trash button. Lag must be a whole number
   between −365 and 365; text or an out-of-range number is refused with a message and the stored value
   is restored. The **Logic (CPM)** card under the tables recalculates on every edit: early/late
   start and finish, total float, critical flag, and a logic check that names how far the stored
   start sits from the earliest date the links allow.
8. **Context menu:** right-click a row. An activity row offers Details, Relationships, Codes,
   Cut/Copy/Paste of the whole row, Duplicate, Copy ID, Set baseline (explains why the write is
   refused) and Delete with a confirmation. A WBS element row offers collapse/expand, Add subordinate
   element, Edit element and Delete. Everything that changes data happens in the session, is marked and
   undoable, and a reload brings back the shipped project.
9. **Command Bar:** click the Customize Bar gear. Pick a command, then Remove/Add to take it off the
   bar and back on, Move Up/Down to reorder it inside its group, Show Text Labels for icons only,
   Lock the Toolbars to freeze positions, Reset to Defaults to get the shipped bar back. Choices
   apply on Apply and are saved as a preference for the whole Engineering area, across pages and
   reloads.
10. **Columns:** open the column chooser and toggle baseline/cost/status.
11. **Dialogs:** Add activity and Add/Edit WBS element (validated in-session forms: proposed code,
    prefilled parent, duplicate and cyclic references refused), Apply scenario (consequence confirmation).
12. **Scenario:** toggle assumptions and watch finish/cost/crew update; reset; apply.
13. **AI:** open assistant; try quick prompts; Review scenario → confirmation → Scenario.
14. **Language:** EN/فا; observe RTL tables, mirrored rail, LTR Gantt, localized numbers.
    On mobile, language lives in the **More actions** sheet so the top bar stays compact.
15. **Theme:** light/dark; context accents change per environment.
16. **Density:** Compact / Standard / Comfortable; row heights and text update.
17. **Device:** Desktop / Tablet / Mobile; mobile switches to cards and bottom navigation.
18. **Search:** `Ctrl/Cmd+K`, type “A240”, open the activity; Escape closes.
19. **Reports:** Print opens the print dialog; the print stylesheet removes chrome.
20. **Settings:** theme, language, density, motion switches; preferences persist locally.
21. **Design system:** swatches, live contrast ratios, type specimens, components, icons,
    spacing, states and motion.
22. **Calendars:** switch Global / Project / Resource, select a calendar, flip a weekday column or
    click a day cell, then Add / Edit / Delete. Exceptions inherited from the base calendar are
    marked as inherited; the assignments list jumps to the activity, and a calendar edit that moves
    dates names the affected activities. Undo restores the session state; a reload brings back the
    shipped calendars.

## 5. Architecture

```
design/cubi-prototype/
├─ index.html                 shell, icon sprite, top bar/rail/status
├─ serve.mjs                  zero-dependency static server
├─ assets/
│  ├─ css/tokens.css          primitives, semantic tokens, themes, density, RTL fonts
│  ├─ css/app.css             layout and components
│  ├─ js/i18n.js              EN/FA strings + Intl formatters
│  ├─ js/data.js              synthetic projects, WBS, activities, portfolio, scenario
│  ├─ js/eng-model.js         Engineering table/Gantt model over data.js
│  ├─ js/cpm.js               pure CPM engine: early/late dates, float, critical chain, link checks
│  ├─ js/calendars.js         calendar model: scopes, workweek, exceptions, inheritance, assignments
│  ├─ js/charts.js            dependency-free SVG line/bar/waterfall/sparkline
│  ├─ js/screens-core.js      Workbench, Engineering screens: table, Gantt, drawer, Resources, Calendars
│  ├─ js/screens-eng.js       Engineering workspace shell: WBS tree, command bar, dialogs
│  ├─ js/screens-other.js     Enterprise, Scenario, Reports, AI, Settings, System
│  ├─ js/app.js               router, state, overlays, events, keyboard
│  ├─ brand/                  canonical logo copy (unmodified)
│  └─ fonts/                  Inter and Vazirmatn woff2 + OFL licences
└─ tokens/cubi.design-tokens.json
```

- No framework, bundler, chart library or icon package.
- State is in memory; only theme/language/density/motion persist in `localStorage`.
- Screens are pure template functions over state; overlays are rendered into separate roots.
- All demo arithmetic is deterministic. Scenario recomputation is working-day addition on
  fixed assumptions, explicitly labelled “illustrative arithmetic, not a scheduling engine”.

## 6. Validation performed

Environment: Windows Server 2019, Chrome (system binary), Playwright-Core 1.55, Node 24/26.

| Suite | Result |
|---|---|
| 28 rendered screens at 1440/1024/430 widths (including AI proposal and mobile menu states) | Pass, no document horizontal overflow |
| Console/page errors across all screens | **0** |
| 26 interaction assertions (filter, sort, views, drawer, dialogs, theme, language, palette, scenario, AI, RTL dialog, mobile language) | **26 pass** |
| 11 mobile/tablet/accessibility assertions | **11 pass** |
| Contrast matrix, 17 pairs × 2 themes | **34/34 AA pass** |
| A4 print PDF | Generated, 1 file |
| Engineering functional suite — 108 in-page checks (A01–A108) run against `http://localhost:4173/#/engineering/activities`, five phases, per-check recorded click path | **110/110 pass**, 0 page errors, 0 console errors/warnings, 68 network requests held for the run (16 per load) with no 4xx/5xx |
| CPM logic suite — 15 checks (C01–C15) run with `node` against the pure engine, no browser | **15/15 pass** — FS/SS/FF/SF with lag and lead, 24h lag calendar, float and critical path, cycle detection, link validation |
| Official preview login reference | Captured, HTTP 200, no authentication |

Reproduce screenshots/checks from the repository with any Playwright-capable environment;
the commands and results are recorded in [12](12-review-and-preview-comparison.md). The
Engineering suite needs no driver at all: it is committed at
[`evidence/engineering-prototype-checks.js`](evidence/engineering-prototype-checks.js) and run
by pasting it into the prototype page — phase-by-phase commands are in
[13](13-help-parity-matrix.md#reproduce).

## 7. Limits

- Synthetic data only; no API, database, auth, permission or scheduling engine.
- No drag-rescheduling, drag relationship editing, activity-column width dragging or resource levelling.
  The drags that exist are the ones the Help describes: the split divider, the Details resizer (`A73`)
  and the Gantt timescale (`A71` to expand/contract, `A72` to pan).
- The Command Bar is customizable (Customize Bar: add, remove, move inside a group, hide labels, lock
  positions, reset — `A74`–`A83`), but it is one Engineering-wide preference over the single bar the
  prototype consolidates the documented bars into. Per-toolbar docking and floating, the product's menu
  bar and its customization dialog, and a per-command icon picture are product chrome and are recorded
  as PARTIAL in the matrix, not passed off as implemented.
- The CPM is a **logic check**, not a scheduler. `cpm.js` computes early/late dates, float and the
  critical chain from the link table (FS/SS/FF/SF, lag/lead, 5-day and 24h lag calendars) and reports
  where the stored dates contradict that logic; it does not rewrite the stored schedule, because the
  demo dates carry progress and constraints the engine does not model and a reschedule would run past
  the fixed chart window. Applying the logic to the board, progress-aware scheduling and constraints
  are recorded as gaps (D-39); the calendar an activity is assigned to **is** modelled and drives the
  working days used for its dates (D-43). There is no backend: the page is
  static, so API, database and permission behaviour is not claimed.
- Calendar authoring is the same session contract as Activities and WBS: create, edit, assign and
  delete work in the browser session, are undoable, and a reload restores the shipped calendars
  (`A105`, `A107`, `A108`). Global- and resource-scope **authoring** (not viewing) is an engineering
  test gap and its Help rows stay PARTIAL in the matrix.
- Week zoom changes the timescale width and tick density, and dragging the minor time unit multiplies
  that width within a 0.6–2.4 clamp; neither adds day-level bars beyond the fixed 17-activity demo.
- Gantt bar-to-bar keyboard navigation and a chart data-table toggle are not implemented.
- The mobile experience is inspection/review focused; editing remains desktop-first. The card
  layout covers both hierarchy surfaces — the Activities workspace (cards, drawer, labelled
  Gantt) and the standalone WBS explorer, which swaps its 820px table for the same cards on a
  phone (`A69`, `A70`). Mobile geometry in the acceptance run is measured box-relative, because
  an unattached automation tab reports a 0×0 viewport.
- Screen-reader testing on NVDA/JAWS/VoiceOver and real hardware has not been performed.
- The prototype is not merged or deployed and must not be treated as production code.
