# P6 v26 keyboard parity: the open rows, with cause and what closes each

Recounted straight from `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` at this commit rather than
from the cut: **136 rows** - **96 VERIFIED**, **11 BLOCKED**, **29 DOCUMENTED DIVERGENCE**. The register was cut on `e79f1f220`; rows have left BLOCKED on functional
witnesses since, most recently `K051` on the 2026-12-12 Chart Box Template cascade recorded under
`## The BLOCKED rows` below. CB-65b recounted the two figures above by tool, from the committed TSV's own `status`
column: the tally is `VERIFIED 96, BLOCKED 11, DOCUMENTED DIVERGENCE 29`, and the `BLOCKED` rows' cause prefixes give the
table below. What the recount moved is the cause of one row, not the tally: `K037` is re-classified under a new
`BLOCKED_MISSING_WITNESS` code, so `BLOCKED_MISSING_SURFACE` drops to the two rows that still have no surface behind the
key. The one row between the cut's 12 and the 11 here is `K134`, closed by TOOLS-002 and recorded in its own section
below, not by this re-read.

The mission rule behind this file is that a row may stay BLOCKED only when the Help reference
it is scored against does not exist, and that case has to be said out loud rather than left as a
status code. Every row below therefore carries the cause string the matrix holds, the clause that
names what is needed, and the disposition line's own measurement so the claim stays checkable.

## Is every BLOCKED row really waiting on a missing Help reference?

No. The Help reference is present on all of them, in the `help_ref` column, pointing at the P6 v26
PDF pages recorded during the audit; none of these rows is blocked because Help is silent. What
the labels actually mean, counted from the cause strings:

| Cause code | Rows | What it blocks on |
| --- | --- | --- |
| `BLOCKED_MISSING_SURFACE` | 2 | Help names a command with no CUBI surface behind it: nothing to bind the key to. K107 (Security Profiles) and K130 (Spell Check) after CB-65b's re-read took K037 out of this code. |
| `BLOCKED_WRITE_CONTRACT` | 4 | The surface exists but the authoritative write operation it would have to call is not built. |
| `BLOCKED_SURFACE_PARTIAL` | 2 | A surface answers the key but does not carry the control or the result Help describes. |
| `BLOCKED_MISSING_DEPENDENCY` | 1 | The command exists and reaches a real path, but the surface Help scores it against (a printer and its properties behind Print Setup) is not in the product, and no browser API enumerates printers. |
| `BLOCKED_ENVIRONMENT_SPLIT` | 1 | The command is served by a different surface than the preview the matrix probes, so the chord cannot be observed end to end. |
| `BLOCKED_MISSING_WITNESS` | 1 | New with CB-65b, for K037: the surface exists and is tested, and the only thing absent is the operational witness this register's own queue rule requires. The cut called this row `MISSING_SURFACE`, which PR #2351 falsified. |

## The BLOCKED rows

### ENG-KEY-K005 - File: Print Setup (Alt-F, S)

- Help reference: Using Hot Keys, PDF p.42 / printed p.13
- Expected: Alt+F then S executes "Print Setup"
- Cause: `BLOCKED_MISSING_DEPENDENCY`
- Measured: Alt+F,S row: access "s" command "file.print" shortcut "Alt+F, S" label "Print Setup… Alt+F, S" visible true disabled false | window.print counter 0 -> 1 on Alt-F,S, 1 -> 2 on Alt-F,V, 2 -> 3 on Alt-F,P; dialogs left open: []/[]/[]; probe {"calls":3,"at":["2026-12-11T07:51:22.143Z","2026-12-11T07:51:26.533Z","2026-12-11T07:51:30.382Z"]} | no printer field exists in the Page Setup dialog (S3 printer controls 0) and no printer surface exists in the product
- CUBI side today: menu "workspace" (19 rows, 18 painted while the model was read) opens on Alt+F via apps/web/src/workspace-desktop-shell.ts; the row bound to S is file.print-setup command=file.print shortcut "Alt+F, S" (letter table line 735, row block 1066-1077, whose shipped comment names the browser print sheet as P6's printer dialog)
- Needed to close: Two options, costed, and neither is this unit's to pick. (A) Accept the browser's print sheet as CUBI's Print Setup and score this row VERIFIED with a recorded divergence: the cost is one register edit, because the binding (file.print on S) and the print path (0 -> 1 -> 2 -> 3 across S/V/P) are already witnessed on edcd33637, and it is the behaviour the shipped comments and tooltips already document. (B) Require a CUBI Print Setup surface that lists printers and their properties: the cost is a print-profile API in the Python server (none exists), a printer catalogue that no browser API can enumerate, and a reporting-stack change outside this audit's permission scope; until it ships the row keeps BLOCKED_MISSING_DEPENDENCY.
- Cite: docs/workspace/evidence/line5-print-letters-v26-2026-12-11/summary.md (S1 menu model, S8 print probe, testedCodeSha edcd33637) + docs/workspace/architecture/workspace-dialog-inventory.md line 16 "Print Preview / Print / Page Setup" - Partial, dependency "Print profile API (not built)"
- Disposition: owner decision between option A (score the browser's print sheet as CUBI's Print Setup, a register edit) and option B (build a print-profile surface, a server and reporting-stack change). The CB-19 re-probe this row asked for is done: the letter is bound and witnessed, so the row is no longer waiting on a probe.

Closed by witness since this register was cut: `K013` is now VERIFIED on `docs/workspace/evidence/line5-portfolio-v26-2026-12-11/summary.md` - the
`portfolio-v26.mjs` cascade on `c12761b40`, 8 scenarios / 0 failures, apiFailures 0, consoleErrors 0, exceptions 0, confirmPrompts 0, bundle
fingerprint `8b0fe101ce8ea952`. Its retired premise, quoted verbatim from the row this script just
flipped:

> Help's File > Select Project Portfolio needs the portfolio picker the inventory still records as Missing; CUBI's Alt+F, L is the Layout row, and the audit must not open a fake portfolio dialog to make the letter answer.

and its retired ask ("Schedule the portfolio/business-domain surface, then bind Alt+F, L.") are both falsified by that run: Alt+F,L raises the "Select a Portfolio"
dialog over the session's own portfolio register, OK narrows the project register to that portfolio's
projects, and switching portfolios closes the browser's open project tabs. What the row does not claim:
portfolio authoring stays Missing at workspace-dialog-inventory.md line 76, and the close-all step is
browser-local rather than a server-side project close, so Help's "Click Yes" confirmation (pages.txt:6754)
has no CUBI counterpart - the run recorded zero confirm prompts.

Closed by witness since this register was cut (second row): `K004` is now VERIFIED on
`docs/workspace/evidence/line5-print-letters-v26-2026-12-11/summary.md` - the `print-letters-v26.mjs` cascade on `edcd33637`,
8 scenarios / 0 failures, apiFailures 0, consoleErrors 0, exceptions 0, confirmPrompts 0, framesMissing 0,
bundle fingerprint `8b0fe101ce8ea952`. Its retired measurement, quoted verbatim from the 2026-12-01 cut:

> menu opened by Alt+F: yes | row on U: none | "Page Setup" is modelled as file.settings on E | selection precondition: 1 row(s)

Both clauses are falsified by S1 of that run: the File menu the shell renders today has 19 rows, the row on U
is `file.page-setup` (command `dialog.page-setup`, shortcut "Alt+F, U", visible, not disabled), `file.settings` sits on
"e" and `file.save-layout` moved to "y". S2-S7 then carry the command itself: the chord raises the "Page Setup"
dialog over the paper and margin registers, OK writes the `@page` rule the print pass reads plus a browser-local
record, a reload re-injects the rule with the dialog never opened, Cancel writes nothing, Default restores
A4 landscape 10 mm. What the row does not claim: scaling, header, footer and the Options tab stay absent at
control level (S3, counted over 18 control nodes), and no printer is chosen anywhere - that gap is K005 above.

### ENG-KEY-K014 - File: Commit Change (Alt-F, M)

- Help reference: Using Hot Keys, PDF p.43 / printed p.14
- Expected: Alt+F then M executes "Commit Change"
- Cause: `BLOCKED_WRITE_CONTRACT`
- Measured: menu opened by Alt+F: yes | row on M: none | "Commit Change" is modelled as file.settings on E | selection precondition: 1 row(s)
- CUBI side today: menu "workspace" (13 rows) opens on Alt+F via apps/web/src/workspace-desktop-shell.ts; the row bound to M is absent from the menu
- Needed to close: Decide whether CUBI adopts a staged-write model; until then the row keeps its disabled reason.
- Cite: docs/governance/PROJECT_STATE_LEDGER.md > 'ACT-021 merge and WS-003 re-audit — 2026-11-13' - "Still PARTIAL, not hidden: no staged Commit" + apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry commit
- Disposition: build queue - implementation + test + operational witness

### ENG-KEY-K023 - Edit: Dissolve (Alt-E, O)

- Help reference: Using Hot Keys, PDF p.43 / printed p.14
- Expected: Alt+E then O executes "Dissolve"
- Cause: `BLOCKED_WRITE_CONTRACT`
- Measured: menu opened by Alt+E: yes | row on O: edit.dissolve (disabled) | "Dissolve" is modelled as edit.undo on U | reason shown: Dissolving a WBS band while keeping its activities has no server contract; move its activi | selection precondition: 1 row(s)
- CUBI side today: menu "edit" (17 rows) opens on Alt+E via apps/web/src/workspace-desktop-shell.ts; the row bound to O is edit.dissolve
- Needed to close: Approve a dissolve contract, then lift the gate.
- Cite: docs/governance/PROJECT_STATE_LEDGER.md > 'ACT-021 merge and WS-003 re-audit — 2026-11-13' - "Fill Down/Dissolve disabled without a bulk-write/dissolve contract" + apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry dissolve
- Disposition: build queue - implementation + test + operational witness

### ENG-KEY-K033 - Edit: Fill Down (Alt-E, W)

- Help reference: Using Hot Keys, PDF p.43 / printed p.14
- Expected: Alt+E then W executes "Fill Down"
- Cause: `BLOCKED_WRITE_CONTRACT`
- Measured: menu opened by Alt+E: yes | row on W: edit.fill-down (disabled) | "Fill Down" is modelled as edit.undo on U | reason shown: Fill Down needs editable table cells; CUBI edits each activity in Activity Details | selection precondition: 1 row(s)
- CUBI side today: menu "edit" (17 rows) opens on Alt+E via apps/web/src/workspace-desktop-shell.ts; the row bound to W is edit.fill-down
- Needed to close: Approve the bulk-write contract, then lift the gate in REASONS.fillDown.
- Cite: docs/governance/PROJECT_STATE_LEDGER.md > 'ACT-021 merge and WS-003 re-audit — 2026-11-13' - "Fill Down/Dissolve disabled without a bulk-write/dissolve contract" + apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry fillDown
- Disposition: build queue - implementation + test + operational witness

### ENG-KEY-K037 - Edit: Replace (Alt-E, R)

- Help reference: Using Hot Keys, PDF p.43 / printed p.14
- Expected: Alt+E then R executes "Replace"
- Cause: `BLOCKED_MISSING_WITNESS` (re-read by CB-65b; the register was cut with `BLOCKED_MISSING_SURFACE`, and PR #2351 falsified that premise)
- Measured: menu opened by Alt+E: yes | row on R: edit.redo (disabled) | "Replace" is modelled as edit.undo on U | reason shown: No layout change to reapply | selection precondition: 1 row(s) - all of it read on stage41, `gitHead 203ea5cfa`, 2026-12-02, seven days before #2351 merged, so it describes the pre-feature build rather than the shipped one
- CUBI side today: Edit > Replace is shipped - `apps/web/src/workspace-replace.ts` with `apps/web/src/global-change-api.ts` in front of `src/construction_pm/global_change_api.py`, preview then apply over `POST /p6/global-changes/preview` and the same endpoint with `apply=true`, on the writable text set (name, short_name, wbs_id), reached by Alt+E,R. Ctrl+R stays Refresh, which is its own DOCUMENTED DIVERGENCE row (K129).
- Needed to close: nothing from the owner - no approval is outstanding. One operational witness: `apps/web/e2e/edit-replace-v26.mjs` booted on the served preview, probing Alt+E,R on a head that contains #2351. Booked as CB-66.
- Cite: PR #2351 (merge `18f32bd14`, 2026-12-09) with 8/8 in `apps/web/src/workspace-replace.test.ts` and 42 passed in `tests/test_global_change_api.py`; the disposition was recorded by PR #2372 (`3cbc94f79`); the witness attempt that does not attest it is line5-browser-witness run 51286857201 on `d85a360f6`, `WAIT_TIMEOUT: first load document`, scenarios=1 pass=0 fail=1.
- Disposition: build queue - implementation and test are delivered, the witness is not, and the row leaves BLOCKED on CB-66's green artifact rather than on the merge that shipped the feature.

Re-read, not closed: CB-65b made the keyboard register reproducible from tracked inputs, and the regeneration turned this
row VERIFIED - `3cbc94f79` had re-statused it in the generator's `ROW_DISPOSITIONS` on merged code and tests without
rewriting the artefact, so the tool's edit outranked the file it should describe. The flip is held. Its retired premise,
quoted verbatim from the divergence cell this re-read replaces:

> BLOCKED_MISSING_SURFACE — Replace has no surface: the inventory records the dialog as Missing and the shipped row states 'Replace is not available in this workspace yet'.

and its retired ask, also verbatim: "Approve the find/replace slice with a scoped, preview-then-confirm write." Both are
falsified by `18f32bd14`: there is a surface, it is tested on both sides of the wire, and no owner approval is needed for
it. What the row still does not claim is that the shipped build answers Alt+E,R. Under the rule this file states for the
queue - a row may leave BLOCKED only with implementation, test and operational witness - two of three is a BLOCKED row,
so the register keeps it there and CB-66 owns the third.

Closed by witness since this register was cut: `K051` is now VERIFIED on `docs/workspace/evidence/line5-chart-box-v26-2026-12-12/summary.md` - the
`chart-box-v26.mjs` cascade on `5c9439c76`, 9 scenarios / 0 failures, apiFailures 0, consoleErrors 0, exceptions 0, confirmPrompts 0, framesMissing 0,
bundle fingerprint `4ad2ba5d8ee55c6f`, and a repeat run (`chart-box-v26-repeat.json`) at 9 / 0 over layout
revisions 303-315. Its retired premise, quoted verbatim from the row this flip replaced:

> A chart-box template needs the bar-style model the inventory still lists as partial; there is nothing for the key to open honestly today.

and its retired ask ("Schedule the bar-options slice, then bind the key.") are both falsified by that run:
Alt-V,X raises "Chart Box Template" over the stored WBS chart box, the grid, the sample box and the painted
chart agree on order and on five distinct sizes with Help's Total Width as their sum (532 = 104+92+184+80+72),
and every edit publishes through the layout route - 13 writes from revision 290 to 302, each answered 200,
none repeated. What the row does not claim: Help also opens this dialog from the Activity Network window
(pages.txt:29784-29785), which the cascade does not drive, and "Bar Chart Options" stays Partial at
workspace-dialog-inventory.md row 29 - the closure never depended on it, because the chart box renders stored
WBS fields rather than bar styles.

Closed by witness since this register was cut: `K098`-`K101` (the Tools > Reports flyout and the Report
Wizard) are now VERIFIED on `docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/summary.md` - the 2026-12-11 cascade on `6d7f1d91a`,
7 scenarios / 0 failures, apiFailures 0, consoleErrors 0, exceptions 0, confirmPrompts 0. Their `BLOCKED_MISSING_SURFACE` premise ("No report-runner surface exists in CUBI, so the shortcut would open nothing.") is
falsified by that run: the flyout exists with Help's own letters, every row opens the surface Help names, and
the writes persist. The runner itself is still absent, so line 64 of
`docs/workspace/architecture/workspace-dialog-inventory.md` stays Missing, and no row here claims a previewed or
exported report. The five rows whose MD cells had drifted from the TSV (K089, K090, K091, K130, K133) were
regenerated from the TSV in the same pass, and the matrix's own `Divergence classes` line was rebuilt from it.

### ENG-KEY-K104 - Tools: Activity Layouts (Alt-T, P, A)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16; "Publishing activity and tracking layouts" pages.txt:22790-22803; procedure "Publish Activity layouts" pages.txt:22913-22919; "Select Activity Layouts to Publish" dialog box pages.txt:35611-35617
- Expected: Alt+T then P opens the submenu, then A executes "Activity Layouts"
- Cause: `BLOCKED_SURFACE_PARTIAL`
- Measured: CB-27 functional witness on the served build (`0fd7cbd03`, 10 scenarios, 0 failures): `Alt-T, B, A` opens the dialog headed "Select Activity Layouts to Publish" with Help's single "Activity View Name" column, and its rows are exactly the stored activity layouts (dialog names = register names = `Classic Schedule Layout`); Select wrote `Classic-Schedule-Layout.publish.html`, 3134 bytes, 14 body rows × 8 headings taken from that layout's own visible columns; narrowing the grid to 1 of 14 painted rows still published all 14 rows (Help pages.txt:22801); 0 register writes. The catalogue reading this row carried - `PARENT_NOT_SUBMENU`, no row on A, key not consumed - is superseded by that run.
- CUBI side today: `apps/web/src/workspace-desktop-shell.ts` renders Tools > Publish as a flyout whose layout rows are real commands, and `apps/web/src/workspace-dialogs.ts` opens the picker; the picker carries no `Display Options bar` and no location-and-filename step, because the browser's download folder is the location.
- Needed to close: Owner picks the route - re-letter Tools so Publish can hold Help's P (Reports and Update Progress move; cost is the shipped-letter tests plus rows K098-K102), or record `Alt-T, B, A` as the divergence and schedule the Display Options bar inside the publish picker.
- Cite: docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/summary.md + docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/publish-layouts-v26.json + docs/workspace/architecture/workspace-dialog-inventory.md row 32 "Layout Manager (New/Open/Save As/Delete/Import/Export)" - Partial (API + undo, no manager)
- Disposition: CB-27 witness on `0fd7cbd03`; the row stays `BLOCKED` with `evidence_basis` PROBED - the surface is proven, the two Help-described gaps are open. Not flipped on this witness alone.

### ENG-KEY-K105 - Tools: Tracking Layouts (Alt-T, P, T)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16; procedure "Publish tracking layouts" pages.txt:22922-22928; "Select Tracking Layouts to Publish" dialog box pages.txt:36279-36286
- Expected: Alt+T then P opens the submenu, then T executes "Tracking Layouts"
- Cause: `BLOCKED_SURFACE_PARTIAL`
- Measured: same witness: `Alt-T, B, T` opens "Select Tracking Layouts to Publish" with Help's own "Tracking Layout" and "Display Type" columns over 15 stored layouts (15 dialog rows = 15 server rows, including the 2 layouts the run seeded); Select wrote `CB27-Publish-Table-0FD7CBD84584.publish.html`, 2268 bytes, 14 rows × 4 headings, with the hidden pane absent from the file; clicking the Display Type label 3 times reordered the display while the stored register kept its order and revision and issued 0 writes. The catalogue reading this row carried - `PARENT_NOT_SUBMENU`, no row on T, key not consumed - is superseded by that run.
- CUBI side today: the tracking-layout register is live through the same API and the publish picker reads it, so the contract request this row waited on is delivered; the picker still has no `Display Options bar` (Help pages.txt:36282 restricts it to fonts and colors) and no location-and-filename step.
- Needed to close: Same route decision as K104 (the parent letter, and the Display Options bar in the publish picker). The tracking-layout contract request can be closed as delivered.
- Cite: docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/summary.md + docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/publish-layouts-v26.json + docs/workspace/architecture/p6-tracking-layout-contract-request.md
- Disposition: CB-27 witness on `0fd7cbd03`; the row stays `BLOCKED` with `evidence_basis` PROBED. Not flipped on this witness alone.

### ENG-KEY-K106 - Admin: Users (Alt-A, U)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16
- Expected: Alt+A then U executes "Users"
- Cause: `BLOCKED_ENVIRONMENT_SPLIT`
- Measured: page saw menu key=true, item key=true, prevented=false | menu opened by Alt+A: yes | row on U: admin.users (disabled) | "Users" is modelled as admin.preferences on P | reason shown: User administration is owned by Global Administration; open that environment from the Pers | selection precondition: 1 row(s)
- CUBI side today: menu "administration" (12 rows) opens on Alt+A via apps/web/src/workspace-desktop-shell.ts; the row bound to U is admin.users
- Needed to close: Confirm that Engineering must not duplicate Global Administration's user list, or approve an Engineering-side read-only view.
- Cite: docs/workspace/architecture/workspace-dialog-inventory.md row 70 "Users" - Missing + apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry users (the row states the split on screen)
- Disposition: CB-19 re-probe on current main (the disposition predates surfaces that have since landed)

### ENG-KEY-K107 - Admin: Security Profiles (Alt-A, S)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16
- Expected: Alt+A then S executes "Security Profiles"
- Cause: `BLOCKED_MISSING_SURFACE`
- Measured: menu opened by Alt+A: yes | row on S: admin.security (disabled) | "Security Profiles" is modelled as admin.preferences on P | reason shown: Security profiles are not available in this workspace yet | selection precondition: 1 row(s)
- CUBI side today: menu "administration" (12 rows) opens on Alt+A via apps/web/src/workspace-desktop-shell.ts; the row bound to S is admin.security
- Needed to close: Schedule the security-profile dialog slice, then bind Alt+A, S.
- Cite: docs/workspace/architecture/workspace-dialog-inventory.md row 71 "Security Profiles" - Missing + apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry security (the row states it on screen)
- Disposition: CB-19 re-probe on current main (the disposition predates surfaces that have since landed)

### ENG-KEY-K119 - File: Commit Changes (<F10>)

- Help reference: Using Shortcut Keys, PDF p.46 / printed p.17
- Expected: pressing <F10> performs "Commit Changes" (Help File menu)
- Cause: `BLOCKED_WRITE_CONTRACT`
- Measured: page saw keydown=true, shell preventDefault=false, NO_VISIBLE_EFFECT | catalogue marks it unavailable: Unavailable — There is no staged edit to commit
- CUBI side today: shortcut.commit (apps/web/src/workspace-desktop-shell.ts:1314), unavailable reason rendered at runtime
- Needed to close: Same decision as K014.
- Cite: docs/governance/PROJECT_STATE_LEDGER.md > 'ACT-021 merge and WS-003 re-audit — 2026-11-13' - "Still PARTIAL, not hidden: no staged Commit" + apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry commit
- Disposition: build queue - implementation + test + operational witness

### ENG-KEY-K130 - Edit: Spell Check (<F7>)

- Help reference: Using Shortcut Keys, PDF p.46 / printed p.17
- Expected: pressing <F7> performs "Spell Check" (Help Edit menu)
- Cause: `BLOCKED_MISSING_SURFACE`
- Measured: see the divergence column
- CUBI side today: apps/web/src/workspace-desktop-shell.ts:1671-1724 has no entry for this chord or command (CB-18 removed the F7 row)
- Needed to close: approve a spell-check surface, or accept Edit > Spell Check as out of scope for v26 parity
- Cite: docs/workspace/architecture/workspace-dialog-inventory.md + commit 0186e7a25
- Disposition: build queue - implementation + test + operational witness

### ENG-KEY-K134 - Tools: Disable Auto-Reorganization (Shift+<F12>)

- Help reference: Using Shortcut Keys, PDF p.46 / printed p.17
- Expected: pressing Shift+<F12> performs "Disable Auto-Reorganization" (Help Tools menu)
- Cause: `BLOCKED_MISSING_SURFACE`
- Measured: page saw keydown=true, shell preventDefault=true, DIALOG_OPENED | with precondition "activity cell focused": prevented=true, dialogs: about
- CUBI side today: apps/web/src/workspace-desktop-shell.ts:1291-1324 has no entry for this chord or command
- Needed to close: Either build auto-reorganization or accept the row as not applicable.
- Cite: apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry autoReorg + the Shift+F12 reservation asserted in apps/web/src/workspace-desktop-shell.test.ts
- Disposition: build queue - implementation + test + operational witness

## The DOCUMENTED DIVERGENCE rows

These are decisions, not gaps: CUBI answers the key differently or not at all, and the matrix
records why. They stay as they are unless the owner reverses the decision, so each row lists the
decision text instead of a fix.

### ENG-KEY-K010 - File: Send Project (Alt-F, D)

- Help reference: Using Hot Keys, PDF p.42 / printed p.13
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — CUBI has no XER mail-out channel; the command was retired by product decision, so the Help shortcut intentionally has no target. — cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 101 "Send Project (XER email)" - "Retired" — previous verdict FAILED — measured "menu opened by Alt+F: yes | row on D: none | \"Send Project\" is modelled as file.settings on E | selection precondition: 1 row(s)" — CASCADE_LETTER_NOT_BOUND: the menu is open but no row answers D; the command exists as file.settings on E
- Cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 101 "Send Project (XER email)" - "Retired"

### ENG-KEY-K011 - File: Check In (Alt-F, H)

- Help reference: Using Hot Keys, PDF p.42 / printed p.13
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — CUBI edits live project rows, so there is no checked-out copy to return; the command has nothing honest to do. — cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 100 "Check In / Check Out" - "Retired: no checkout model" — previous verdict FAILED — measured "menu opened by Alt+F: yes | row on H: none | \"Check In\" is modelled as file.settings on E | selection precondition: 1 row(s)" — CASCADE_LETTER_NOT_BOUND: the menu is open but no row answers H; the command exists as file.settings on E
- Cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 100 "Check In / Check Out" - "Retired: no checkout model"

### ENG-KEY-K012 - File: Check Out (Alt-F, K)

- Help reference: Using Hot Keys, PDF p.43 / printed p.14
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — See K011: the pairing command of a retired checkout model. — cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 100 "Check In / Check Out" - "Retired: no checkout model" — previous verdict FAILED — measured "menu opened by Alt+F: yes | row on K: none | \"Check Out\" is modelled as file.settings on E | selection precondition: 1 row(s)" — CASCADE_LETTER_NOT_BOUND: the menu is open but no row answers K; the command exists as file.settings on E
- Cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 100 "Check In / Check Out" - "Retired: no checkout model"

### ENG-KEY-K068 - Enterprise: Projects (Alt-N, P)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K069 - Enterprise: Enterprise Project Structure (Alt-N, E)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K070 - Enterprise: Tracking (Alt-N, C)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K071 - Enterprise: Project Portfolios (Alt-N, F)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K072 - Enterprise: Resources (Alt-N, R)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K073 - Enterprise: Roles (Alt-N, O)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K074 - Enterprise: OBS (Alt-N, O)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K075 - Enterprise: Resource Codes (Alt-N, S)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K076 - Enterprise: Project Codes (Alt-N, J)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K077 - Enterprise: Activity Codes (Alt-N, C)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K078 - Enterprise: Calendars (Alt-N, C)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K079 - Enterprise: Resource Shifts (Alt-N, E)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K080 - Enterprise: Activity Step Templates (Alt-N, V)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K081 - Enterprise: Cost Accounts (Alt-N, A)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K082 - Enterprise: Funding Sources (Alt-N, F)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K083 - Enterprise: Resource Curves (Alt-N, U)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K084 - Enterprise: External Applications (Alt-N, N)

- Help reference: Using Hot Keys, PDF p.44 / printed p.15
- Cause: `MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed`
- Recorded divergence: MENU_ABSENT_BY_PRODUCT_DECISION: Help's Enterprise menu has no CUBI counterpart on Alt+N - commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench; the row stays registered against Help and no unimplemented-key defect is filed

### ENG-KEY-K092 - Tools: Job Services (Alt-T, J)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — CUBI runs schedule and calculation work through its own job pipeline, so the P6 Job Services dialog is retired from the workspace by decision. — cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 103 "Job Services / Job Status" - "Retired from workspace" — previous verdict PARTIAL — measured "menu opened by Alt+T: yes | row on J: tools.import-export | \"Job Services\" is modelled as tools.period-performance on O | ran: active-window+surface+window-strip+dom-structure:13118->12897 | selection precondition: 1 row(s)" — ROW_NOT_HELP_INTENT: J runs tools.import-export, not "Job Services"
- Cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 103 "Job Services / Job Status" - "Retired from workspace"
- Superseded 2026-12-20 (TOOLS-004, PR #2601): the retirement this bullet records no longer holds. Tools > Job Services is a live menu row on Alt-T, J with a toolbar button and the `p6-job-services.v1` window behind it (apps/web/src/workspace-job-services.ts, apps/web/src/workspace-desktop-shell.ts:1814, apps/web/src/workspace-toolbar-registry.ts:509, apps/web/src/main.ts:4368), and the letter J no longer runs tools.import-export - that row moved to 'x' so Help's own chord answers Help's own command. The row stays a divergence in one respect: the Job Service Server component is not installed, so a due run is recorded as refused with JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED (src/construction_pm/job_services.py:700-707) and nothing executes a stored job; the keyboard-parity measurement above predates the row and needs re-running.

### ENG-KEY-K094 - Tools: Global Change (Alt-T, G)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — Global Change stays absent until the data contract is agreed. §UTIL-001 says explicitly not to expose Tools > Global Change as a fake window, so the shortcut must stay unbound. — cite: docs/qa/CUBI_V26_EXECUTION_CHECKPOINT.md > 'UTIL-001 Global Change audit — 2026-11-14 (a63c34f8)' + docs/workspace/architecture/p6-global-change-contract-request.md — previous verdict FAILED — measured "menu opened by Alt+T: yes | row on G: none | \"Global Change\" is modelled as tools.period-performance on O | selection precondition: 1 row(s)" — CASCADE_LETTER_NOT_BOUND: the menu is open but no row answers G; the command exists as tools.period-performance on O
- Cite: docs/qa/CUBI_V26_EXECUTION_CHECKPOINT.md > 'UTIL-001 Global Change audit — 2026-11-14 (a63c34f8)' + docs/workspace/architecture/p6-global-change-contract-request.md

### ENG-KEY-K102 - Tools: Publish (Alt-T, P)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16
- Cause: `SEQUENCE_REUSED_IN_HELP`
- Recorded divergence: SEQUENCE_REUSED_IN_HELP — Help itself gives Alt-T, P to two different rows (K097 Reports and K102 Publish), so one letter cannot satisfy both. CUBI binds the letter to Reports, which the probe measured executing, and Publish has no publishing service in the deployment, so a Publish row would be a decorative control. — needed from owner: If Publish is to ship, approve a publishing service and a distinct access letter; the audit will not fake the row. — cite: docs/workspace/evidence/v26-keyboard-parity-2026-12-01/help-key-register.tsv (rows K097/K102, note SEQUENCE_REUSED) "Tools - Alt-T, P is listed for Reports and for Publish"; docs/workspace/architecture/workspace-toolbar-inventory.md line 97 "Publish | Publish toolbar | ... | Disabled (no backend; local preview read-only)" and line 119 "Publish project web site | Local preview is read-only; no publishing service" — previous verdict PAR
- Cite: docs/workspace/evidence/v26-keyboard-parity-2026-12-01/help-key-register.tsv (rows K097/K102, note SEQUENCE_REUSED) "Tools - Alt-T, P is listed for Reports and for Publish"; docs/workspace/architecture/workspace-toolbar-inventory.md line 97 "Publish | Publish toolbar | ... | Disabled (no backend; local preview read-only)" and line 119 "Publish project web site | Local preview is read-only; no publishing service"

### ENG-KEY-K103 - Tools: Project Web Site (Alt-T, P, P)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — There is no publishing service in the CUBI deployment, so the command cannot do anything honest. — cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 106 "Publish Project Web Site" - "Disabled: local preview is read-only and no publishing service exists" — previous verdict FAILED — measured "model: PARENT_NOT_SUBMENU | flyout opened by P: no | row on P: none | third key ran: dom-structure:12892->12926, key not consumed" — FLYOUT_NOT_OPENED_KEY_LEAKED: the flyout did not open on P, and the state change (dom-structure:12892->12926) came from P reaching another surface rather than from this row
- Cite: docs/workspace/architecture/p6-to-cubi-mapping-matrix.md > 'Commands retired from CUBI' row 106 "Publish Project Web Site" - "Disabled: local preview is read-only and no publishing service exists"

### ENG-KEY-K113 - Help: Online Help (Alt-H, O)

- Help reference: Using Hot Keys, PDF p.45 / printed p.16
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — Online Help would leave the product for Oracle's site; CUBI's documented decision is one Help destination, which Local Help (Alt+H, L) already runs and the probe measured. — cite: apps/web/src/workspace-desktop-shell.ts (Help menu block) (the Help menu carries one documentation row because CUBI ships one documentation surface) — previous verdict FAILED — measured "menu opened by Alt+H: yes | row on O: none | \"Online Help\" is modelled as help.shortcuts on K | selection precondition: 1 row(s)" — CASCADE_LETTER_NOT_BOUND: the menu is open but no row answers O; the command exists as help.shortcuts on K
- Cite: apps/web/src/workspace-desktop-shell.ts (Help menu block) (the Help menu carries one documentation row because CUBI ships one documentation surface)

### ENG-KEY-K129 - Edit: Replace (Ctrl+R)

- Help reference: Using Shortcut Keys, PDF p.46 / printed p.17
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — The product states the browser reservation in the shipped catalogue instead of shadowing the browser's reload chord; Refresh (F5 / Alt+F, R) is the working path. — cite: apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry browserReload - "Ctrl+R is reserved by the browser for reload; use F5 or the Refresh command" — previous verdict DOCUMENTED DIVERGENCE — measured "page saw keydown=true, shell preventDefault=false, NO_VISIBLE_EFFECT | with precondition \"one activity row selected, grid focus\": prevented=false | catalogue marks it unavailable: Unavailable — Ctrl+R is reserved by the browser for reload; use F5 or the Refres" — KEY_REASSIGNED: CUBI binds Ctrl+R to shortcut.refresh-ctrl-r ("Ctrl+R -> window"), Help binds it to "Replace"
- Cite: apps/web/src/workspace-desktop-shell.ts (REASONS table, shipped as the menu row's disabledReason) entry browserReload - "Ctrl+R is reserved by the browser for reload; use F5 or the Refresh command"

### ENG-KEY-K131 - View: Hint Help (Alt+<F1>)

- Help reference: Using Shortcut Keys, PDF p.46 / printed p.17
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — Same decision as K053: CUBI ships no hint-help pick mode, so Alt+F1 stays on the shortcut catalogue and Ctrl+F1 on Local Help. — cite: docs/governance/PROJECT_STATE_LEDGER.md > 'ACT-021 merge and WS-003 re-audit — 2026-11-13' - "Still PARTIAL, not hidden: ... no Hint Help toggle" — previous verdict FAILED — measured "page saw keydown=true, shell preventDefault=false, NO_VISIBLE_EFFECT" — KEY_NOT_BOUND: no DESKTOP_SHORTCUTS entry for Alt+<F1> (keydown reaches the page and nothing claims it)
- Cite: docs/governance/PROJECT_STATE_LEDGER.md > 'ACT-021 merge and WS-003 re-audit — 2026-11-13' - "Still PARTIAL, not hidden: ... no Hint Help toggle"

### ENG-KEY-K135 - Help: Local Help (Ctrl+<F1>)

- Help reference: Using Shortcut Keys, PDF p.46 / printed p.17
- Cause: `KEY_REASSIGNED: CUBI binds Ctrl+<F1> to shortcut.documentation ("Ctrl+F1 -> help.documentation"), Help binds it to "Local Help"`
- Recorded divergence: KEY_REASSIGNED: CUBI binds Ctrl+<F1> to shortcut.documentation ("Ctrl+F1 -> help.documentation"), Help binds it to "Local Help"

### ENG-KEY-K136 - Help: Online Help (Ctrl+Alt+<F1>)

- Help reference: Using Shortcut Keys, PDF p.46 / printed p.17
- Cause: `DIVERGENCE_BY_DECISION`
- Recorded divergence: DIVERGENCE_BY_DECISION — Ctrl+Alt+F1 would open Oracle's site; CUBI's Help surface is the product's own documentation page, which Local Help reaches. — cite: apps/web/src/workspace-desktop-shell.ts (Help menu block) (one documentation row, one destination) — previous verdict FAILED — measured "page saw keydown=true, shell preventDefault=false, NO_VISIBLE_EFFECT | activation: dom-structure:13139->13173 | observed: layout: {\"top\":\"table-gantt\",\"bottom\":\"details\",\"layoutDialog\":{\"top\":\"table-gantt\",\"bottom\":\"details\"},\"detailsHidden\":false,\"detailsCollap" — KEY_NOT_BOUND: no DESKTOP_SHORTCUTS entry for Ctrl+Alt+<F1> (keydown reaches the page and nothing claims it)
- Cite: apps/web/src/workspace-desktop-shell.ts (Help menu block) (one documentation row, one destination)

## Queue

Ordered as set by the owner; each unit is implementation + test + operational witness on the real
local preview, and a row may leave BLOCKED only with all three.

1. K089
2. K090
3. K091
4. K013 - File: Select Project Portfolio
5. K014 - File: Commit Change
6. K119 - File: Commit Changes
7. K037 - Edit: Replace - implementation and test merged in PR #2351; only the witness is left, booked as CB-66
8. K051 - View: Chart Box Template
9. K130 - Edit: Spell Check
10. K134 - Tools: Disable Auto-Reorganization
11. K023 - Edit: Dissolve
12. K033 - Edit: Fill Down

Rows outside this queue stay BLOCKED with the cause above until a product decision or the
dependency they name arrives; none of them is blocked on a missing Help document.
