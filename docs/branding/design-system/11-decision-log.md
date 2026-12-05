# 11 — Decision log

Each decision lists rationale, evidence and approval status. **Approved** means it comes
from the brand source of truth or the mission specification. **Proposed** means it is a
design-system proposal awaiting the brand owner. **Open** means a product/brand decision is
required and was not invented.

| ID | Decision | Rationale | Evidence | Status |
|---|---|---|---|---|
| D-01 | Keep registered anchors `#0F2747`, `#1976D2`, `#F28C28`, `#B8BDC5` and derive a semantic layer beneath them | Anchors already exist in production and are brand-approved; mission forbids replacing them | `apps/web/styles.css`, `CUBI_BRAND.md` | Approved source / derived values proposed |
| D-02 | Do not use the cartoon assistant avatar for CUBI AI; use a geometric C mark | Mission forbids mascots and generic chatbot personas; the existing asset is a cartoon character | `cubi-assistant-avatar.svg`; mission §6.6 | Proposed; retirement of the asset is open |
| D-03 | Display the canonical logo on a white plate in dark theme | The only authorised asset is a white-matted JPEG-in-SVG; inventing a transparent/on-dark variant would violate brand rules | `cubi-platform-logo-primary.svg`, `CUBI_BRAND.md` | Open (needs authorised variant) |
| D-04 | Show Gregorian schedule dates in both languages, with locale digits; do not show Jalali | Schedule parity matters; no approved calendar-display policy exists | Prototype FA screenshots | Open (product decision) |
| D-05 | Gantt timeline remains LTR chronological in RTL; table mirrors | Reading time backwards would be unsafe for engineering; matches current scheduling conventions | `03-engineering-split-fa-dark.png` | Proposed |
| D-06 | Two complete base themes plus context accents; retire arbitrary theme proliferation | Six skins fragment components; context accents preserve environment identity without a second component language | `workspace-theme.ts` audit | Proposed |
| D-07 | Keep or retire the six existing workspace skins | Product decision about user preference vs system coherence | `workspace-theme.ts` | Open |
| D-08 | Copper is an Enterprise/executive accent, not a warning or general action colour | Approved brand guidance; warning has a separate semantic token | Mission §4, tokens | Approved guidance / implementation proposed |
| D-09 | Status text and status solid fills are separate tokens | White on salmon fails contrast; semantic text colours are not automatically safe as fills | Contrast matrix | Proposed |
| D-10 | Compact density uses a 29px row with a 12.5px data floor | Professional density without inaccessible text; mission forbids tiny text | Table screenshots | Proposed |
| D-11 | Mobile activity browsing uses cards, not a 13-column table | The table becomes unusable at 430px; cards preserve review tasks | `15-mobile-engineering-fa-dark.png` | Proposed |
| D-12 | No drag-reschedule, relationship editing or resource levelling in the prototype; Gantt bars focusable but no arrow navigation | Mission forbids scheduling behaviour changes; prototype scope is demonstration | Prototype implementation | Approved boundary / enhancement open; relationship editing landed (`A84`–`A89`), Activities/WBS writes landed in-session (D-42) |
| D-13 | Scenario arithmetic is working-day addition on fixed assumptions, explicitly labelled | Gives a real, testable interaction without pretending to be a scheduling engine | Scenario screen + code | Approved as demo |
| D-14 | Use Engineering Blue for primary actions across environments; context accent only for identity | Prevents Enterprise copper from becoming a competing action colour | Enterprise/Scenario screens | Proposed |
| D-15 | Reports keep a paper metaphor, A4 print CSS and visible provenance | Formal, evidence-led output per mission | Report + PDF | Proposed |
| D-16 | Assistant proposals always require confirmation and never claim execution | Trust contract; no backend exists | AI screen + dialog | Proposed |
| D-17 | Synthetic data only, labelled in UI and screenshots | Mission safety rails; no customer data | All screens | Approved boundary |
| D-18 | No production, database, auth, permission or scheduling changes | Explicit mission constraint | Branch diff | Approved boundary |
| D-19 | On mobile, language moves into the More-actions sheet instead of the top bar | Keeps the compact 430px bar to search, theme and brand; language must stay reachable | `28-mobile-menu-fa-dark.png` | Proposed |
| D-20 | Dialogs use physical `left/top: 50%` centring, not logical insets | Logical inset + physical transform pushed RTL dialogs off-screen | Interaction suite “RTL dialog is fully on screen” | Implemented fix |
| D-21 | Engineering is a workspace: five Command Bar groups (Edit / View / Data / Format / Schedule) per task, plus row context menus, replacing the product’s separate toolbars | The v26 Help documents the commands, not the dockable bars; consolidating keeps every command reachable without a 12-bar toolbar | `A55` (5 groups / 22 buttons), `A74` (23 commands listed), `A47`, `A48`, `A42` | Implemented in the prototype; the bar is customizable (D-38) |
| D-22 | The prototype is read-only for project data; commands that would write are present and say why the write is refused | Mission keeps the schedule, DB and Preview untouched; Help procedures must stay visible, not be deleted for simplification | `A29`, `A30`; 67 matrix rows on basis `section-write-blocked` | Approved boundary |
| D-23 | Undo reverts display operations only (Command Bar and Ctrl+Z) over a snapshot of the view keys, never data | Display operations must be safe to undo; data undo needs the product transaction log | `A27`, `A56`, `A40` | Implemented |
| D-24 | Grid, mobile cards and the SVG Gantt consume one shared row model (`eng-model.js` `buildRows`) | One model is what keeps collapse, grouping, sorting and filtering coherent across views and preserves WBS order | `A04`, `A07`, `A08`, `A16`, `A20` | Implemented |
| D-25 | Relationships are quick-access everywhere: Details tab and the Relationships page, with FS/SS/FF/SF and Lag/Lead editable in place, plus self/duplicate/cycle validation | v26 Help treats relationships as schedule hygiene, not a separate window; validation prevents the prototype from drawing impossible links | `A13`–`A15`, `A36`–`A39` | Implemented; persisting links to the database needs the write contract |
| D-26 | Bar colour is semantic and comes only from approved tokens (status, WBS level, discipline code); no new hex | Mission forbids decorative colour and colours outside the palette | `A23`, `A26`, `A54`; `assets/css/engineering.css` header | Proposed (code→colour mapping needs owner sign-off) |
| D-27 | The Gantt legend is a Bar Styles toggle, on by default | The legend is documentation on the chart, not content; it must be dismissible without losing meaning | `A50`, `A51` | Implemented |
| D-28 | Mobile keeps the full toolbox with an adapted layout: scrollable command bar, WBS/activity cards, drawer details, labelled Gantt | 430px cannot show 13 columns; removing commands to fit would be a capability loss | `A42`–`A45` | Implemented |
| D-29 | No matrix row is green without a passing browser assertion: `VERIFIED` comes only from curated capability rules, and the generator fails on unknown or failing evidence ids and on drift | The audit must not become a claim log | `docs/qa/tools/v26-help-parity-audit/build-engineering-prototype-matrix.mjs` (`--check`), `evidence/engineering-help-parity.tsv` | Implemented rule |
| D-30 | Chapter 12 (Administration) rows stay REMAINING as implementation gaps now that the G57530-01 Administration Guide is indexed | Finding the source settles what P6 requires, not whether CUBI implements it; the closure re-audit moved no verdict | `docs/qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md`, matrix chapter table | Open — implementation + tests required |
| D-31 | The acceptance environment for this design line is the prototype's own local preview (`http://localhost:4173/#/engineering/activities`), not the official product Preview | Product-owner direction: this line builds and demonstrates the prototype; `main`, the official Preview, Production and the database stay untouched and #2254 is not merged | `evidence/engineering-acceptance-2026-12-04.json` (`environment.acceptanceReference`), `design/cubi-prototype/serve.mjs` | Approved boundary |
| D-32 | The functional acceptance harness lives in the repository and runs inside the prototype page — no Playwright install, no build step, no product dependency | Evidence has to be reproducible by a reviewer without private tooling, and a screenshot cannot prove an interaction | `evidence/engineering-prototype-checks.js` (95 checks in five phases, per-check `steps`, plus 15 pure CPM logic tests), `13-help-parity-matrix.md` §Reproduce | Implemented |
| D-33 | Clipboard and Delete edit cells **in the session only**: touched cells are marked, a session chip counts them with Undo, and a reload returns the shipped values | Keeps the copy/paste/delete procedures demonstrable under the read-only contract instead of hiding the commands | `A60`–`A64` | Implemented; persisting edits needs the write contract (D-22) |
| D-34 | Cut → Paste is a move: the source block is cleared, not left behind, and Undo restores both ends | A clipboard that behaves like Copy while labelled Cut misleads the reviewer about what the prototype proves | `A62` (source 35% → 0%, target takes the value), `A63` | Implemented fix |
| D-35 | The standalone WBS explorer renders the shared hierarchy card on a phone, so mobile claims cover both hierarchy surfaces | Closing the gap by building it was preferred to documenting it: one `wbsCard()` renderer feeds the workspace and the explorer, so no second mobile code path can drift | `A69` (19 cards, `listBox=270/270`, no card outside its list, table replaced), `A70` (CW-200 → 15 cards, 4 branches hidden, Expand All → 19), `A42`–`A45` | Implemented (was a recorded gap) |
| D-36 | The Gantt timescale is dragged, not only buttoned: the minor time unit rescales the chart and the major one pans it | Help p.327 describes expanding and contracting the visible area by dragging, so the row could not be evidenced by the Month/Week control alone; the multiplier rides on the zoom baseline and the active button clears it, so nothing is reachable only by mouse | `A71` (980→1568→980→588→980px, scale 1.6→1→0.6→1, 23 ticks and 35 bar titles unchanged), `A72` (pan leaves model and geometry untouched; the scroll offset itself is hand-checked — see §5 of `12-review-and-preview-comparison.md`), matrix p.327 | Implemented |
| D-37 | Help coverage is stated as a 909-row matrix instead of a summary count | The mission requires traceable parity per topic, with the missing parts named and reasoned | `13-help-parity-matrix.md`, `evidence/engineering-help-parity.tsv` | Implemented |
| D-38 | Customize Bar is built as one Engineering-wide command-bar preference (visibility, in-group order, labels, lock) rather than one bar per page or per dockable toolbar | The prototype consolidates the documented bars into a single Command Bar (D-21), and the Help describes a saved user preference, not per-window state; storing it per page would make the same command appear and disappear as the reviewer navigates and would claim a docking model the prototype does not have. The registry is the single source for both the bar and the dialog, so a command cannot be listed in one and missing from the other | `A74`–`A83`, `design/cubi-prototype/assets/js/screens-eng.js` (`cmdbarRegistry`/`cmdbarOrder`), matrix chapter 2 rows: 7 partial/remaining → verified | Implemented; per-toolbar docking, the menu bar and a per-command icon picture stay recorded gaps |
| D-39 | CPM is implemented as a live **logic check** over the link table, not as a scheduler that rewrites the board | The stored demo schedule carries progress and constraints the engine does not model, and a pure reschedule finishes 2027-08-23, past the fixed chart window that A71 pins (23 ticks). Rewriting the board would fabricate a schedule the prototype cannot defend; computing it and naming the five contradictions (A500/A510/A600/A610/M700 start 35-55 working days before their earliest logical start) is defensible and testable | `C01`-`C15` (pure engine: FS/SS/FF/SF, lag/lead, 24h calendar, float, cycles, validation), `A84`-`A93` (Details add/remove, lag validation, type recalculation, logic card, selection and reload persistence), `assets/js/cpm.js` | Implemented; apply-to-board, progress-aware scheduling and constraints are recorded gaps. Per-activity calendars are no longer a gap — they are modelled and evidenced under D-43 |
| D-40 | Each relationship carries its own lag calendar (5-day project or 24-hour) | Help p.296 makes the lag calendar a property of the relationship, not a project setting; modelling it per link is what makes the 24h case observable (5 working days from Fri 18 Dec reach Fri 25 Dec; 5 calendar days reach Wed 23 Dec) | `A93` (same link, two calendars, two early starts), `C10` (engine-level), p.296 row moved to VERIFIED | Implemented |
| D-41 | The 816 decision-bound rows are tracked in a generated register instead of being re-litigated per package | The owner asked for an explicit split between rows that need a decision and rows that need engineering; a mechanical register (help_id, blocker, approver, status, next action) keeps that split honest and reproducible, and no owner decision is invented | `15-decision-register.md`, `evidence/engineering-decision-register-2026-12-05.tsv`, `build-decision-register.mjs` | Implemented |
| D-42 | Activities and WBS authoring writes **in the session**, not to the project: add/edit/delete of activities and WBS elements, with validation and Undo/Redo, is allowed while the shipped data stays untouched | The owner's 2026-12-05 direction lifted the read-only boundary for the package-5 scope only. A reload restores the shipped Northwind project, so the Help procedures on p.195–209 are demonstrable without a schedule write; refusing them would have left 30 matrix rows asking for a decision that no longer applies | `A94`–`A96`, `A98`–`A103`, and `A97` (a reload restores the shipped project); amends the D-22 boundary for Activities/WBS | Implemented; boundary amendment recorded here |
| D-43 | Calendars are one model with three scopes (Global, Project, Resource) shown in one window, authored in the session, and their effect is a working-day recomputation of the finish of the activities assigned to them — not a board reschedule | Help p.161–163 and p.201 describe the same calendar data behind the three scope tabs and an activity-level Calendar field; splitting it into three screens would duplicate a model the Help treats as one, and rescheduling every date on a calendar edit would move the fixed chart window that A71 pins. Inheritance is modelled where the Help states it (a project calendar starts from the global holidays and exceptions) and is shown as inherited data, not as a second editable copy | `A104` (scopes, workweek, hours per day/week, exceptions, Default flag), `A105` (create/edit a project calendar in-session), `A106` (assign a calendar to an activity and read the assignments back), `A107` (delete refuses an assigned calendar, allows a free one), `A108` (a reload restores the shipped calendars), `C01`–`C15` (calendar-aware engine), `assets/js/calendars.js` | Implemented; global- and resource-scope calendar authoring are engineering test gaps (matrix rows stay PARTIAL), board-wide reschedule stays a D-39 gap |

## Engineering rewrite — items that need the owner’s approval

These are recorded, not silently dropped. Each maps to matrix rows in
[13-help-parity-matrix.md](13-help-parity-matrix.md); the bucket totals come from the generated
`evidence/engineering-prototype-matrix-summary.json`.

| Item | Why it is not in the prototype | Matrix rows | Approval needed for |
|---|---|---|---|
| Relationship, baseline, calendar and resource writes | Would change schedule data outside the package-5 scope; that part of the contract stays display-only (D-22) | 63 rows (44 `section-write-blocked`, 19 `section-write-session`) | A write contract for these areas: validation, audit trail, undo of data writes |
| Activity Network and Trace Logic | No surface exists in this prototype; they are separate product windows | within the 289-row surface / workspace-scope bucket; the four Activity Network and wizard rows moved out of the write-contract bucket into REMAINING with this reason | Whether the redesign adds these views at all |
| Project registers: issues, risks, thresholds, work products, documents, steps, notebooks, reflections | Owned by other CUBI workspaces, not Engineering | 76 rows | Cross-workspace ownership before duplicating UI |
| Resource and role pool administration, curves, usage profiles and spreadsheets | Resources-workspace scope | 39 rows | Scope boundary between Engineering and Resources |
| Global/EPS activity codes, value colours, EPS/OBS structures | Enterprise-workspace scope; value colours would need palette approval | 30 + 34 rows | Approved tokens for any new code colour (D-26) |
| Server and desktop tooling: Global Change, Job/Summary Service, approvals, Project Checker, Top-down, Period Performance | Not a browser surface | 55 rows | Whether any of it belongs in the web redesign |
| Toolbar/menu customization, shortcut tables, saved layout files, page setup | Product preference storage; consolidated into Command Bar and Columns & Layout (D-21). The Command Bar itself is now customizable and evidenced (D-38); what is left is the menu bar, toolbar docking and per-command icons | 40 toolbar/menu rows still PARTIAL/REMAINING (24 of them `reference-rule`) | Preference model and migration path |
| Shell behaviour: window tiling, wizards, HTML editor, remote/multiple projects | No web analogue in this prototype | 31 rows | Web-native replacements |
| Bar drag-reschedule and resource levelling | Still out: no bar drag handler and no levelling engine. Undo/Redo and in-session editing of activities, WBS elements and links landed with D-42 and D-39 | ch7 write rows | Lifting the remaining D-12 boundary |
| Administration semantics (users, security, currencies, financial periods, administrative categories) | Documented in G57530-01, not implemented (D-30) | 93 rows | Implementation plan plus tests, not relabelling |
| Reference pages with no matching window (project/resource/role code dictionaries, tracking layouts, profiles) | Overview material for product windows this prototype does not carry | 198 `reference-unlisted` rows | Confirmation that they are out of Engineering scope, not forgotten |

## Open questions for the owner

1. **Logo on dark:** authorise a transparent or dark-surface logo variant, or keep the white
   plate indefinitely? (D-03)
2. **Assistant avatar:** retire the cartoon mascot and adopt the geometric mark, or keep the
   mascot in a non-AI context? (D-02)
3. **Jalali dates:** should Persian schedules show Jalali, Gregorian, or a user preference?
   (D-04)
4. **Theme catalogue:** keep all six existing skins, migrate them to the two base themes, or
   allow only personal accents? (D-06/D-07)
5. **Token values:** approve or adjust the derived hues, especially the copper text
   (`#9A4C0B`), dark accent (`#4C9AFF`), and context violet/teal. (D-01)
6. **Density default:** is compact the default for Engineering, or standard with per-user
   choice? The prototype defaults to compact.
7. **AI execution:** when/if AI writes are allowed, what audit trail, confirmation text and
   permission model apply? Out of scope here.
8. **Enterprise hierarchy:** the demo uses a flat portfolio; a real org hierarchy requires
   approved product rules and was not invented.
9. **Mobile parity:** confirm that mobile remains review/inspection focused for scheduling.
10. **High-fidelity design tooling:** if the team wants Figma/Design-Workspace source files,
    that is a separate deliverable; this package is the code-based demonstrator.
11. **Write contract:** which remaining Engineering mutations (baseline capture, calendar
    authoring, relationship persistence beyond the session, progress posting) are in scope for the
    web product, and with what validation, audit trail and data-level Undo? Until then those 63 Help
    rows stay recorded as refused commands (D-22). Activities and WBS authoring are no longer part
    of this question: they write in the session under D-42.
12. **Code→colour mapping:** approve the discipline/activity-code bar colours used by Bar
    Styles, or restrict bar colour to status only (D-26).
13. **Activity Network and Trace Logic:** add them to the Engineering redesign, or declare
    them out of the web scope (D-21 scope note)?
14. **Mobile scheduling:** confirm mobile stays review-focused, since the toolbox is present
    but the writes are not (D-28, D-22).
15. **CPM applied dates:** the Logic (CPM) card reports where the stored starts sit against the
    earliest dates the links allow, and deliberately does not move the bars (D-39). Should the web
    product apply the calculated dates to the schedule, or keep the check advisory — conflict
    named, dates untouched?
