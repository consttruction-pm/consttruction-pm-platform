# 12 — Review summary and official-preview comparison

**Mission status:** complete for the design-system package and clickable prototype, including
the Engineering workspace rewrite and the generated v26 Help → Prototype matrix (§8); **not**
merged, deployed or promoted to production.  
**Branch:** `docs/cubi-global-design-identity-experience-system`  
**PR:** [#2254](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2254)
against `main` — open, mergeable, **not merged**. The design package and prototype are in
commit `6470dc8` on this branch; the Engineering rewrite is in `c7085dd4d` and the parity
matrix, evidence and this update follow on the same branch.

## 1. What was built

A complete design-system package and a working prototype, all under a dedicated worktree:

- Semantic token system in CSS and machine-readable DTCG JSON, with two complete themes,
  four context accents, three densities, chart and Gantt tokens.
- Typography and localization rules with self-hosted Inter/Vazirmatn, tabular numbers,
  locale formatting and RTL/LTR behavior.
- Component catalogue covering shell, navigation, tables, Gantt, split panes, drawer,
  dialogs, forms, menus, toasts, charts, calendars and AI surfaces.
- Six environment specifications and a full AI assistant interaction contract.
- A zero-dependency clickable prototype with 15 routes and 24 demo parameters.
- 28 rendered screens, a print PDF, a contrast matrix, and automated interaction evidence.
- Handoff plan, decision log and this review.

## 2. Tools actually used — and not used

| Tool / capability | Availability | What happened |
|---|---|---|
| Qoder agent (files, shell, browser validation) | Available | Used for reading, implementation, self-hosted assets, Chromium/Playwright validation, PDF generation |
| Qoder **Design Workspace — High Fidelity** | **Not available in this session** | Not used; no AI-rendered high-fidelity boards were produced |
| Qoder **Design Planning** | **Not available** | Not used |
| Qoder **Auto Style Reference** | **Not available** | Not used |
| Qoder Sites / Sites Workbench | Present but site-bound | Inspected capability, did not create or publish a site. No public deployment. |
| Canvas artifacts | Not needed | Not used; the deliverable is a repo prototype |
| Headless Chrome + Playwright-Core | Available | 26 interaction assertions, 11 mobile/a11y assertions, 28 screenshots, console capture |
| Official Vercel preview | Read-only visual reference | Public `/login` page captured (HTTP 200); **no login attempted**, no preview configuration or data touched |

This is stated explicitly because the mission asked not to claim Design Workspace usage when
it is absent. The prototype is code-based and runnable.

## 3. Official-preview comparison

Reference: [`evidence/reference/official-preview-login-2026-12-04.png`](evidence/reference/official-preview-login-2026-12-04.png)
(public login page; title “CUBI Workspace — ورود”; Persian UI; 10 language options).
Authenticated product screens were not accessed; the comparison for operational screens uses
the repository’s existing reviewer screenshots and current code.

### 3.1 What is preserved

- Deep Navy, Engineering Blue, Copper Orange and Brushed Titanium are intact.
- Persian UI uses Vazirmatn and correct RTL form layout.
- The canonical logo is the same asset; no redraw or recolour.
- The calm, professional tone and the white-card-on-navy brand moment are preserved.
- Blue primary action and copper executive accent remain the palette’s two roles.

### 3.2 Key differences

| Area | Official preview / current product | Prototype proposal | Why |
|---|---|---|---|
| Login screen | White card on a navy gradient, blue “ورود” and copper “ثبتنام” buttons, logo inside card | No login screen in the prototype (environment scope) | Login is authentication, not one of the six product environments; not invented |
| Copper usage | Copper is used for a primary sign-up CTA | Copper is reserved for Enterprise hierarchy and selected scenario action; primary actions are blue | Mission says copper is an executive accent, not a general action/warning colour. **Conflict recorded** (D-08); the marketing CTA may be a deliberate exception |
| Logo treatment | Logo lockup sits inside the card, quite small | Header shows the same lockup on a white plate; dark theme keeps the plate | Only authorised asset is white-matted; a transparent/dark variant needs brand approval (D-03) |
| Shell density | Dense P6-like menu bar and a long icon toolbar; green WBS bands; right tools rail; bottom details grid | Calmer contextual toolbar, no green banding, critical pattern + red, copper today line, right details drawer | Reduces visual noise while preserving compact 29px professional density |
| Themes | Six workspace skins (classic, modern, graphite, arctic, copper, midnight) | Two complete base themes + four context accents | Prevents component fragmentation; product decision on migrating skins is open (D-06/D-07) |
| RTL Gantt | Screenshots show mirrored table/chart context; current scheduling conventions vary | Table mirrors; Gantt stays chronological LTR; scroll container forced LTR so it opens at project start | Reading time backwards is unsafe for engineering; this is a deliberate, documented rule |
| Details | Bottom grid with many tabs | Side drawer with four primary tabs, evidence note, read-only footer | Keeps the Gantt visible while inspecting; mobile becomes full-screen |
| Mobile | Desktop-first shell | Purpose-built WBS and activity cards (workspace and the standalone explorer), bottom navigation, full-screen drawer, scrollable Gantt | A 13-column table at 430px is not usable; review tasks remain possible |
| AI | Existing assistant chrome and cartoon avatar asset | Geometric C mark, evidence table, uncertainty, proposal + confirmation, no mascot | Mission requires a professional, non-mascot, evidence-led assistant (D-02) |
| Brand philosophy | Not visible in login | One understated line on Workbench, localized | Mission allows selected brand moments, not every screen |
| Reports | Existing report views | Paper layout with metadata, legends, footnotes, A4 print CSS | Formal, evidence-led output with explicit provenance |

### 3.3 Risks of the differences

1. Users of the current desktop shell may miss the menu bar/shortcut density. Mitigation:
   command palette, keyboard accelerators, and task-based usability testing before removing
   the toolbar.
2. The copper CTA in the public login conflicts with “copper is not a general action”. Decide
   whether marketing CTAs are an approved exception (D-08).
3. Migrating six skins to two bases is a visible user change. Keep saved theme preferences
   mapped or provide a compatibility period (D-07).
4. The logo white plate is visually heavier in dark mode; a brand-approved variant is needed.
5. Mobile review-only scope must be stated in release notes to avoid parity expectations.

## 4. Validation matrix

| Check | Method | Result | Evidence |
|---|---|---|---|
| Spec and PR read in full | 466-line spec, brand doc, PR #2254 metadata | Complete | This branch, `docs/branding/…` |
| Worktree isolation | Separate `cubi-design-wt`; main worktree untouched | Pass | `git worktree list`; main still on `feat/2047…` |
| 28 screens render | Chromium 1440/1024/430 | Pass | `evidence/screens/01…28` |
| Console/page errors | Playwright listener on every route | **0** | Capture output (27 screenshots, 0 errors) |
| Interaction suite | 26 assertions | **26 pass** | Filter/sort/views/drawer/dialog/theme/lang/palette/scenario/AI |
| RTL dialog containment | Persian scenario dialog bounding box | Pass (fully on screen) | Interaction suite |
| Mobile language access | More-actions sheet → English | Pass (sheet centred, RTL→LTR) | Interaction suite + `28-mobile-menu-fa-dark.png` |
| Mobile/tablet/a11y suite | 11 assertions | **11 pass** | Cards, no overflow, full-width drawer, Gantt reachable, tablet rail, names |
| Accessible names | Scan of buttons/links/inputs/selects | Pass | Engineering screen |
| Single h1 | DOM query | Pass | Engineering screen |
| Logo alt text | DOM query | Pass | Header |
| Contrast | 17 pairs × 2 themes, computed CSS | **34/34 AA** | `evidence/contrast-results.json` |
| Print | A4 PDF | Pass | `evidence/reports-monthly-nwx2-en.pdf` |
| Engineering acceptance suite | In-page functional harness committed at [`evidence/engineering-prototype-checks.js`](evidence/engineering-prototype-checks.js), driven in the local prototype preview `http://localhost:4173/#/engineering/activities`; 108 checks over WBS including element authoring, grid/Gantt including the timescale drags, details with the resizer, relationships and the register, codes and UDFs, command bar including the Customize Bar dialog and toolbars, clipboard on cells and on activity rows, the Calendars window over its three scopes including authoring and assignment, reload persistence, mobile cards on both hierarchy surfaces, RTL and density — every check clicks or drags a real control and records the path in `steps` | **110/110 pass**, 0 page errors, 0 console errors/warnings, 68 network requests held for the run (16 per load, all 200, no 4xx/5xx) | [`evidence/engineering-acceptance-2026-12-04.json`](evidence/engineering-acceptance-2026-12-04.json) (ids A01–A108 plus the A40prep and A92prep probes), [`evidence/screens/eng-01…eng-13`](evidence/screens/) |
| Help → Prototype matrix | Generated from the 909-topic Engineering inventory; every `VERIFIED` row must cite a passing A-id, `--check` mode fails on drift | **104 verified / 215 partial / 590 remaining** | [13](13-help-parity-matrix.md), [`evidence/engineering-help-parity.tsv`](evidence/engineering-help-parity.tsv) |
| CPM logic suite | Pure-engine tests run with `node` (no browser, no driver): FS/SS/FF/SF with lag and lead, the 24-hour lag calendar, forward/backward pass and float, cycle detection, link validation, and the same logic over the demo link table | **15/15 pass** (`C01`–`C15`); the demo run reports 5 stored starts that precede their earliest logical start | [`evidence/engineering-cpm-tests.mjs`](evidence/engineering-cpm-tests.mjs), [`evidence/engineering-cpm-tests-2026-12-05.json`](evidence/engineering-cpm-tests-2026-12-05.json) |
| Official login | Public GET + screenshot | HTTP 200, no auth | `evidence/reference/…png` |
| Production changes | `git status` in main worktree | None | Only untracked design/docs in the isolated worktree |
| Merge/deploy | Not performed | N/A | PR open, no merge |

Commands used for reproduction are documented in [08](08-prototype-guide.md) and in the
Reproduce section of [13](13-help-parity-matrix.md). The Engineering acceptance harness is now
committed inside the repository (`evidence/engineering-prototype-checks.js`): it installs no
dependency and needs no build — paste or inject it into the prototype page and call
`__cubiEngRun({ phase: … })`. The earlier browser suites stay outside the repository as
temporary tooling.

## 5. Limitations and unverified items

- **High-fidelity visual design tooling:** not available in the session; no claim of use.
- **Authenticated preview:** not accessed. Comparison beyond the public login relies on
  repository screenshots and code, not a live authenticated walkthrough.
- **Screen readers / real devices:** NVDA/JAWS/VoiceOver and physical tablet/phone testing
  were not performed.
- **Locales:** English and Persian are rendered end to end; the other eight languages are
  specified but not rendered.
- **Scenario arithmetic:** working-day arithmetic on fixed assumptions, not a scheduling
  engine, and clearly labelled.
- **AI:** no backend, model, retrieval, execution, audit or permission integration.
- **Scheduling writes:** drag, relationship edit, baseline set and delete are disabled.
- **Command Bar customization:** what is editable is which commands sit on the single Engineering
  Command Bar, their order inside a group, whether they show labels, and the position lock. The
  product's menu bar, dockable/floating toolbars, user-defined bars and a per-command icon picture
  are not reproduced, so those Help rows stay `PARTIAL`/`REMAINING` rather than riding on the
  Customize Bar evidence (`A74`–`A83`).
- **CPM:** the engine is a logic calculation, not a scheduler. It computes early/late dates, float
  and the critical chain from the link table and prints how far each stored start is from the
  earliest date the logic allows; it never rewrites the stored dates, because the demo carries
  progress and constraints the engine does not model and a reschedule would run past the fixed
  chart window (the pure-CPM finish is 2027-08-23). The demo link table is itself inconsistent:
  five activities (A500, A510, A600, A610, M700) are planned before their earliest logical start,
  which the panel reports rather than silently "fixing". Progress-aware scheduling, activity
  calendars and date constraints are gaps (D-39).
- **Backend:** none. The prototype is a static page; there is no API, database, auth or permission
  layer, so nothing is claimed for a backend (the logic suite runs the engine directly in Node).
- **Mobile geometry:** the acceptance tab runs unattached, so `window.innerWidth`/`innerHeight`
  read 0 and viewport-relative rects are not usable there. Every mobile assertion is measured
  box-relative (a container's own `scrollWidth` vs `clientWidth`, a card edge against its list
  edge) and the check prints the box sizes, so a zero-width measurement cannot pass silently.
  Physical phone/tablet testing is still not performed.
- **Timescale pan:** dragging the major time unit changes the chart's scroll position, and an
  unattached automation pane has no scroll range (`clientWidth`/`scrollWidth` read 0), so `A72`
  only proves that the pan leaves the model, bar count and chart width untouched. The resulting
  offset is confirmed by hand in the preview; it is not claimed as machine evidence.
- **Enterprise:** flat demo portfolio; no invented org hierarchy or role model.
- **Logo:** dark-theme presentation depends on a white plate until an authorised variant.
- **Existing cartoon avatar:** conflicts with the AI specification; retirement is an open
  brand decision.
- **Large schedules:** no virtualization or performance test beyond 17 rows.
- **Production parity:** explicitly not claimed.

## 6. Explicit statement of production changes

**None.** No production page, shared component, style, runtime, database, migration, seed,
auth, permission, role, project data, scheduling calculation, calendar, import/export or
Enterprise model was modified. The canonical logo is copied into the prototype but not
changed. The branch adds documentation and an isolated `design/cubi-prototype` directory
only. Nothing is merged or deployed.

## 7. Remaining work

**Blocking for promotion (owner decisions)**
- D-01 token approval; D-02 assistant identity; D-03 logo on dark; D-04 Jalali policy;
  D-06/D-07 theme catalogue; D-08 copper CTA conflict.

**Required before production implementation**
- Translate the prototype rules into the existing `apps/web` components via the staged plan.
- Add token linting and visual regression in CI.
- Add drag/keyboard parity for Gantt and production virtualization.
- Implement print pagination against real report templates.
- Define AI backend, citations, audit and permissions.

**Optional improvements**
- Add chart data-table toggles and Gantt arrow-key navigation.
- Add more locale screenshots (DE, AR, ZH, FR, JA, KO, RU, TR).
- Add a high-fidelity board if Design Workspace becomes available.
- Add automated axe-core checks once a test harness exists.

## 8. Engineering rewrite and Help parity (2026-12-04)

The Engineering workspace was rebuilt as a professional scheduling surface, and the v26 Help
coverage was turned into a generated matrix instead of a narrative claim.

**What changed structurally** (`design/cubi-prototype/assets/js/screens-eng.js`,
`eng-model.js`, `assets/css/engineering.css`)

- A task-specific Command Bar with the documented groups — Edit (Undo, Cut, Copy, Paste,
  Delete), View (Table / Split / Gantt, Details), Data (Activity codes, UDF, Baselines,
  Relationships), Format (Bar styles, Group & Sort, Columns, Filters), Schedule (Expand all,
  Collapse all, Add activity, Ask CUBI) — over a filter bar (search, All/Active/Critical/
  Complete chips, Clear, row count, Group by, Columns, density) and, on schedule views, a
  view bar with the same three views, Month/Week timescale zoom and the Details toggle.
  Non-schedule pages (Resources, Costs, Progress, Calendars, Reports) carry their own
  compact command bar, and WBS and activity rows have distinct right-click menus
  (`A47`, `A48`, `A55`).
- WBS rows and activity rows are distinct row types with exact hierarchy indentation and
  per-branch Expand/Collapse; collapsing hides the whole subtree in the grid, the mobile
  cards and the Gantt at once, and expanding restores the original order (`A01`–`A10`,
  `A41`, `A43`).
- One shared row model feeds grid, Gantt and mobile, so grouping, sorting and filtering
  reorder the display without touching values and always return to the real WBS hierarchy
  (`A04`, `A16`–`A22`).
- Summary bars are computed per WBS level from the visible subtree; relationship lines carry
  FS/SS/FF/SF geometry with lag labels; non-working time, data-date line, legend and bar
  styles are display controls, all coloured from approved tokens only (`A08`, `A10`, `A23`–
  `A26`, `A50`–`A54`).
- Details docks beside the workspace with six specialised tabs and a draggable resizer;
  Relationships are quick-access both there and on their own register page, with Lag/Lead
  editable in place and self/duplicate/cycle attempts rejected with a reason (`A11`–`A15`,
  `A36`–`A39`).
- Display state persists across reload and is undoable (Command Bar and Ctrl+Z); the shipped
  project data stays immutable and a reload restores it (`A27`, `A29`, `A30`, `A40`, `A56`, `A97`).
  What does change is the session: the clipboard (Copy/Cut → Paste, Delete), the Details fields,
  the relationship table, the calendar model and — since the Activities/WBS and Calendars packages —
  activity, WBS element and project-calendar authoring with activity assignment. Every one of those
  is marked, counted by the session chip and undoable, and all of it drops back to the shipped values
  on reload (`A60`–`A64`, `A84`–`A89`, `A94`–`A96`, `A98`–`A103`, `A105`–`A107`).
- Mobile keeps the whole toolbox on both hierarchy surfaces: horizontally scrollable command bar,
  WBS/activity cards, drawer details with tabs, labelled Gantt with summary bars (`A42`–`A45`),
  and the standalone WBS explorer rendering the same 19 nodes as cards instead of its 820px
  table, with working per-branch collapse and Expand All (`A69`, `A70`).
- English LTR and Persian RTL both render the workspace; the Gantt stays time-directed while
  the table mirrors (`A49`).

**Help parity method.** `docs/qa/CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md` supplies
909 Engineering topics in 85 sections. `docs/qa/tools/v26-help-parity-audit/build-engineering-prototype-matrix.mjs`
classifies every topic against the prototype and writes the TSV plus [13](13-help-parity-matrix.md).
The honesty rules are mechanical: `VERIFIED` can only come from curated capability or
reference rules that cite evidence ids, the generator throws on an unknown or failing id, and
`--check` fails if the committed output no longer matches a rerun. Result: **104 verified,
215 partial, 590 remaining**. Section defaults may only claim that a surface exists
(`PARTIAL`) or that it does not (`REMAINING`) — never that a printed procedure is reproduced.

**Acceptance environment for this line.** Every functional check was run against the prototype's
own local preview, `http://localhost:4173/#/engineering/activities`, which is the reference
environment the product owner set for the design line. The official product Preview was not used,
and nothing here replaces or changes anything upstream.

**Fixes found by this pass.** The Gantt legend had no on/off control (now a Bar Styles
toggle, `A50`/`A51`), and the Lag/Lead fields rendered digits at a fraction of their size
because Chrome draws `type=number` with its internal spinner font; the workspace numeric
fields now use `type=text inputmode=numeric`, visible in
[`eng-09-relationships-en-light.png`](evidence/screens/eng-09-relationships-en-light.png).
Cut → Paste also left the values in the source rows, i.e. it behaved like Copy; `applyPaste`
now clears the source cells of a cut block (name, % complete, cost) and marks them, so a move
is a move (`A62`), and the same Undo stack restores a paste (`A61`) and a delete (`A63`).
Building the mobile and density checks exposed
two measurement bugs in the harness itself rather than in the prototype: the device switch was
being read before the click landed, and row height was measured on a `<tr>` in a pane that the
Gantt-only view keeps hidden — both checks now confirm `body[data-device]` and measure a laid-out
data cell (`A42`–`A45`, `A68`).
The gap recorded as D-35 is closed the same way instead of being documented away: the standalone
WBS explorer now renders the shared hierarchy card on a phone (`wbsCard()` in
`assets/js/screens-eng.js`, four `body[data-device="mobile"]` rules in `assets/css/engineering.css`)
and `A69`/`A70` prove the 19 cards lay out inside their list with no horizontal overflow and that
collapsing CW-200 takes its four child branches out until Expand All restores them.

**Grid/Gantt package (2026-12-05).** Help p.327 expands and contracts the visible area of a
timescaled layout by dragging the *minor* time unit and moves the window by dragging the *major*
one; the prototype had only the Month/Week segmented control, so the row could not rise above
partial. The day-scale strip is now a horizontal drag that multiplies the selected timescale
(clamped 0.6–2.4, persisted in the session view state) and the month strip pans the chart, with
`.is-gantt-dragging` feedback and tooltips in both languages; re-clicking the active Month/Week
button clears the multiplier, which keeps a keyboard-reachable path back (`A71`:
980→1568→980→588→980px with scale 1.6→1→0.6→1 while the 23 ticks and the 35 bar titles stay
identical; `A72` proves the pan leaves model and geometry untouched, and its scroll offset is
disclosed as hand-checked rather than claimed). `A73` closes the other unevidenced claim in this
area: p.328 says the Details pane resizes, and the resizer now measures 380→460px by drag and 440px
after ArrowLeft with the width persisted — the cursor and keyboard paths the product documents.
The p.327 row moved partial → verified; the tracking-layout twin on p.379 stays partial because
its four-pane window arrangement is product chrome.
This package also surfaced a measurement bug in the harness rather than in the prototype: the
page-error list is stored under the same acceptance key, so a second run inherited the previous
run's errors and A46 reported a regression that had never happened on this page. The main phase now
clears that list before it starts — checked by seeding a throw, watching A46 fail with the seeded
message on a targeted re-run, and watching the full run start from zero errors.

**Command Bar package (2026-12-05).** Help p.47–51 describes a bar the user edits — commands on and
off, moved, icons shown without text, position locked, reset to factory defaults — and the prototype
only *rendered* a fixed bar, so those rows were stuck at `PARTIAL` (four of them) and `REMAINING`
(three). The bar is now built from one registry (`cmdbarRegistry`/`cmdbarOrder` in
`assets/js/screens-eng.js`) that feeds both the rendered groups and the Customize Bar dialog, so the
list a reviewer sees is the list the bar uses; the choices are stored in the existing preference key
and applied on Apply. Help pages 47, 48, 49 and 50 moved to `VERIFIED` on real interaction evidence:
`A74` (23 commands listed with the bar, actions gated until a pick), `A75` (remove → listed under
Commands → add → back on the bar), `A76`/`A77` (a swap inside the group, and a refusal with a reason
at the group edge), `A78` (labels off: `cmd-btn--icon`, empty visible text, `aria-label` kept),
`A79` (lock disables both Move buttons and says why while Add/Remove keep working), `A80` (Reset to
Defaults returns the shipped bar and clears the saved choices), `A81`+`A82` (a customized bar left in
place survives a document reload) and `A83` (the bar is one Engineering-wide preference: hiding
Toolbars on Activities hides it on Baselines). The full suite then ran clean: **84/84**, 0 page
errors, 0 console errors or warnings, 15 requests per load with no 4xx/5xx.
Two defects in this package were found by testing rather than by reading the code, and both are
fixed with live proof: a value ticked in the dialog was discarded when an Add/Remove/Move rebuilt it
(both checkboxes now apply on change, and focus returns to the control that caused the rebuild), and
the hidden list was trimmed to the current page's registry, which silently undid a choice made on
another page (it is now a union, proved by `A83`). Menu-level customization (`Customizing menus`,
`Delete menus and menu commands`, `Move menu commands`, `Create a custom menu`) and the
factory-reset of *menus* stay recorded gaps rather than passing on Command-Bar evidence.

**Details & Relationships package (2026-12-05).** The Relationships tab of the docked Details panel
was read-only beyond type and lag, the lag input silently clamped to ±120 instead of validating, the
panel forgot which activity it showed after a reload, and nothing calculated anything: the page said
"dates are not recalculated". The tab now edits the link table in place — Add predecessor / Add
successor pick an activity and create the link, the row's trash button removes it, and a per-link
**lag calendar** (5-day or 24h) is what Help p.296 describes. Lag is validated as whole days
−365…365; text and out-of-range numbers are refused with a message and the stored value is
re-rendered rather than clamped. A pure engine (`assets/js/cpm.js`) runs the forward/backward pass
over FS/SS/FF/SF links, computes early/late dates, total float and the critical chain, and prints a
**Logic (CPM)** card under the tables that recounts on every edit and names how far the stored start
sits from the earliest date the links allow. The panel, its tab and the activity survive a reload
(`A92`), and grid/Gantt selection drive the same panel (`A91`).
The layers are tested separately: 15 pure-logic checks (`C01`–`C15`, `node`, no browser) cover the
four link types with lag and lead, the 24-hour lag calendar, float, cycle detection and validation;
ten in-page checks (`A84`–`A93`) drive the real controls; there is no backend to test (static page).
Help p.296 *Choose a calendar for relationship lag* and p.211 *Linking Activities with Relationships*
moved to `VERIFIED`.
The package also surfaced a real property of the demo data instead of hiding it: a pure CPM says the
stored schedule of A500/A510/A600/A610/M700 starts **before** the logic allows (35–55 working days
early) and would finish 2027-08-23, past the fixed chart window. The panel reports the five conflicts
by name; the board is deliberately not rewritten (D-39). Two test defects were found on the way: the
first A89 fixture assumed that flipping one non-binding predecessor would move A240's early start
(it is A300's FS that binds), and a stale in-memory harness copy once reported an already-fixed
failure — the driver now re-reads the checks file before every injection.

**Activities & WBS package (2026-12-05).** Chapter 3's *Defining the WBS* and chapter 5's *Adding
Activities to a Project* were the last package-5 procedures still scored behind the write contract.
Three real gaps came out of driving the page rather than reading it: the element row menu had no
authoring commands at all, the row shortcut menu's Copy/Cut/Paste went through the cell-block path
and did nothing on a whole row, and finish was a derived label rather than a field. The element menu
now adds, edits and deletes WBS rows with Help's own rules — next free code proposed, parent
prefilled, duplicate code refused, an element with children or assigned activities not deletable,
a move under its own subordinate refused, and a confirmation before anything goes (`A98`–`A101`).
Activity authoring covers add, the general-information fields, duration, start **and** finish,
physical percent complete, milestone type and delete (`A94`–`A96`), the WBS element field in Details
moves an activity and both roll-ups recount (`A100`), and a row Copy/Paste duplicates while a row
Cut/Paste moves to the target's element (`A102`, `A103`). None of it persists: `A97` reloads the page
and gets the shipped 19 elements and 17 activities back. Six checks were added (`A98`–`A103`), the
suite was 105/105 at that commit, and 13 matrix rows moved to `VERIFIED`; the Activity Network and wizard rows moved
to `REMAINING` naming the missing surface instead of the contract, because the prototype carries no
such layout (D-12 boundary, p.199–209).

**Calendars package (2026-12-05).** Chapter 3's *Defining Calendars* was scored behind two
assumptions that driving the page disproved: that a calendar is one project-wide setting rather than
a Global/Project/Resource model an activity can be assigned to, and that a calendar change can only
be described, not shown. `assets/js/calendars.js` is now the single calendar model behind the
Calendars window — scope tabs over one list, workweek, hours per day with the week and month
conversion figures, dated exceptions, inheritance of holidays and exceptions from a base calendar,
the Default flag, the assignment list and the activities a change moves. `cpm.js` reads working days
through that model, so the calendar assigned to an activity decides which dates its dates may land
on. Authoring follows the D-42 session contract: create, edit, assign and delete work in the browser
and a reload brings the shipped calendars back (`A108`), and deleting a calendar that still has
activities assigned makes you say where they go instead of silently orphaning them (`A107`). Five checks were added (`A104`–`A108`), the suite is
110/110, and 7 matrix rows moved to `VERIFIED`. Global- and resource-scope **authoring** is present
in the same dialog but has no dedicated passing check yet, so those Help rows stay `PARTIAL` as an
engineering test gap rather than an owner decision (D-43).

**What is still open** is grouped in [13](13-help-parity-matrix.md) and carried into
[11](11-decision-log.md) as approval items: the write contract behind the add/edit/delete
procedures that are not yet in the session contract (51 matrix rows — 32 where a write is refused
outright and 19 that sit on the session contract but have no passing check yet; the Activities/WBS
rows closed by D-42 and the calendar rows closed by D-43 are no longer counted here), Administration semantics now documented in the indexed G57530-01 guide
(93 rows), surfaces with no prototype equivalent such as Activity Network and Trace Logic
(87 rows), project registers (76), server and desktop tooling (55), resource pool and
profiles (39), EPS/OBS (34), shell and multi-project behaviour (31), global/EPS code
administration and value colours (30), future-period bucket planning (18), preference files
and toolbar customization (5) and 14 ungrouped rows.

**Boundaries held.** Nothing was merged or deployed; PR [#2254](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2254)
remains open and unmerged, `main`, the official Preview, the database and sensitive settings
were not touched, and the only writes are to this branch in the isolated worktree
`cubi-design-wt`.
