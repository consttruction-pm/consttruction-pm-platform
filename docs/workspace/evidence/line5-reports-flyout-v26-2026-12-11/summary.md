# CB-26: the Tools > Reports flyout and the Report Wizard, witnessed on the running preview (2026-12-11)

Line 5, unit K098-K101. Harness `apps/web/e2e/reports-cascade-v26.mjs` (contract `cubi-reports-flyout-v26.v1`).
Authority: Oracle P6 Professional Help v26 (G57535-02), "Using Hot Keys", printed p.16 - `Alt-T, P` then
`P`/ `G`/ `B` for the Reports flyout and `Alt-T, W` for Report Wizard. The scored rows are
`ENG-KEY-K098`-`ENG-KEY-K101` in `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead 96e8eeba272e24e46435494fbdc4208c7c9ff795`,
`testedCodeSha 96e8eeba272e24e46435494fbdc4208c7c9ff795`, captured `2026-12-11T03:50:37.248Z`. Project `preview-rps-01`.
Result **7 pass / 0 fail** with `apiFailures 0`,
`consoleErrors 0`, `exceptions 0`,
`confirmPrompts 0`, `framesMissing 0`.

Every open in the cascade is a real CDP key event - 23 logged
keystrokes, no menubar click anywhere - because the claim is about the shell's chord router, not about whether
a pointer can reach a row. The dialogs' own form controls are driven with real events too, and the API calls the
page issued are recorded beside them (578 entries in `apiCalls`).

## Keys the run used

| row | Help's printed key | letter this run read off the live row |
| --- | --- | --- |
| Tools > Reports (flyout) | `Alt-T, P` | `p` opened `tools.reports(3)` with no click anywhere (S2) |
| Reports | `Alt-T, P, P` | `p` -> window `reports` |
| Report Groups | `Alt-T, P, G` | `g` -> `dialog.report-groups` |
| Batch Reports | `Alt-T, P, B` | `b` -> `dialog.report-batches` |
| Report Wizard | `Alt-T, W` | `w` -> `dialog.report-wizard` |

So Help's own letters are what shipped here - unlike Tools > Publish, which cannot hold Help's `P` and answers
to another letter (recorded on `ENG-KEY-K102` and on the CB-27 rows `K104`/`K105`). The shell's Tools menu
carried 20 items in this run, and S1 fails the whole witness if any flyout row comes back
disabled - so "no row greyed" is a measured outcome here, not an assumption.

## Bundle provenance

- fingerprint `e73d8b3fc6c4d134` over 5 built bundles, hashed on disk and
  again over HTTP from the preview; **0** of them served differently from this checkout's build:
  `ai-workbench-entry.bundle.js c7955937`, `enterprise-entry.bundle.js 31e3c06c`, `global-assistant-launcher.bundle.js 69f10d36`, `landing-entry.bundle.js 8b47b3a9`, `main.bundle.js 88bdd2e7`.
- frames this run wrote: **8** - `01-S1.png`, `02-S2.png`, `03-S3.png`, `04-S4.png`, `05-S5.png`, `06-S6.png`, `07-S7.png`, `08-final.png`.

## What the server held before and after

| register | at open | at close | written this run |
| --- | --- | --- | --- |
| report definitions | 0 | 1 | `RPT-CB26-96E8EEB22322` |
| report groups | 0 | 1 | `GRP-CB26-96E8EEB22322` |
| batch reports | 0 | 1 | `BAT-CB26-96E8EEB22322` |

The run opened on empty registers (`baseline` above: 0 reports, 0 groups,
0 batches) while the server's catalogue offered 3 subjects, so every
non-zero count above is this run's own write and nothing pre-existing. S3 records what the Reports window shows
on that empty register: `No report definitions are stored for this project.`, with `domRows` [] and
`serverRows` 0 - the window is honest about having nothing, rather than rendering a fake row.

## Per-scenario record

| Scenario | Claim | Measured |
| --- | --- | --- |
| S1 | Tools models Reports as a flyout whose three rows carry Help's letters, and W carries the wizard | `toolsItems=20`, `flyoutRows=tools.reports.window:p->reports / tools.reports.groups:g->dialog.report-groups / tools.reports.batch:b->dialog.report-batches`, `wizard=w->dialog.report-wizard` |
| S2 | Alt-T then P opens the Reports flyout with no click anywhere | `steps={"sent":"Alt+T","toolsOpen":true,"flyouts":[],"openDialogs":[],"windowTabs":["schedule","project"]} / {"sent":"p","toolsOpen":true,"flyouts":["tools.reports(3)"],"openDialogs":[],"windowTabs":["schedule","project"]}`, `rows=Reports[p] / Report Groups…[g] / Batch Reports…[b]` |
| S3 | K098: Alt-T, P, P opens the Reports window over the stored report register | `steps=schedule\|project / tools.reports(3)\|schedule\|project / project\|schedule\|reports`, `domRows=[]`, `serverRows=0`, `convergedInMs=0`, `tabLabel=Reports ×`, `headers=[]`, `emptyNote=No report definitions are stored for this project.` |
| S4 | K099: Alt-T, P, G opens Report Groups over the stored groups and stores a new one | `steps=report-groups`, `serverBefore=0`, `serverAfter=1`, `dialogRowsAfter=GRP-CB26-96E8EEB22322`, `convergedInMs=0`, `reReadInMs=0`, `emptyStateAtOpen={"empty":true,"note":"No groups stored yet. Add names the outline below the Reports window r"}`, `posts=1` |
| S5 | K101: Alt-T, W opens the Report Wizard on the server catalogue and Finish stores a report | `steps=report-wizard`, `catalogueSubjects=3`, `subjectsFromListRoute=3`, `subjectsFromCatalogueRoute=3`, `subjectsInMs=0`, `subject=activities`, `fieldsOffered=8`, `columns=activity_id / name / activity_type / status / actual_start / expected_finish / duration / percent_complete`, `definitionReadBack=Subject: ActivitiesColumns (8): Activity ID, Activity Name, Activity Type, Status, Actual Start, Expected Finish, Duration, Percent CompleteFilter: no parameter`, `serverReportsBefore=0`, `serverReportsAfter=1`, `windowRows=1` |
| S6 | K100: Alt-T, P, B opens Batch Reports and a batch built from stored reports persists | `steps=report-batches`, `reportUsed=RPT-CB26-96E8EEB22322`, `serverBefore=0`, `serverAfter=1`, `members=RPT-CB26-96E8EEB22322`, `runControl=true`, `convergedInMs=0`, `existingBatches={"existing":[],"empty":true}` |
| S7 | Escape leaves nothing open and stores nothing | `opened=report-groups`, `afterEscape={"menus":[{"id":"workspace","access":"f","expanded":false},{"id":"edit","access":"e","expanded":false},{"id":"view","access":"v","expanded":false},{"id":"project","access":"p","expanded":false},{"id":"organization","access":"o","expanded":false},{"id":"tools","access":"t","expanded":false},{"id":"ad...`, `writes=0`, `steps=3`, `settledInMs=0`, `serverRows=1`, `escapeDuringLoad={"busyAtEscape":false,"rowsAtEscape":1,"closedAtEscape":true,"openAgainAfterRead":false}` |

## The wizard's own read-back

Opening Alt-T, W reached the catalogue without waiting (`waitedMs 0`), with subjects
["activities","resources","risks"] across the steps ["subject","fields","filter","finish"], `error ""`,
`busy false`, `selectDisabled false`. S5 read the same subject list from both routes
(`subjectsFromListRoute 3`, `subjectsFromCatalogueRoute 3`)
and stored a definition whose own text S5 read back: `Subject: ActivitiesColumns (8): Activity ID, Activity Name, Activity Type, Status, Actual Start, Expected Finish, Duration, Percent CompleteFilter: no parameter`.

## Escape hygiene

S7 pressed Escape from an open Report Groups dialog and left the shell with nothing open: every menubar
`expanded=false` ["workspace:f","edit:e","view:v","project:p","organization:o","tools:t","administration:a","help:h"],
and the scenario wrote nothing of its own (`writes=0`, `serverRows=1`
carried in from S4-S6, `settledInMs=0`). S7 also runs the second escape case,
`escapeDuringLoad`: `{"busyAtEscape":false,"rowsAtEscape":1,"closedAtEscape":true,"openAgainAfterRead":false}` - dismissed with 1 row painted and the dialog not
busy, it closed (`closedAtEscape=true`) and did not come back (`openAgainAfterRead=false`).
The known reference defect - a dialog reopening when dismissed mid-read - is tracked as its own item; this run
neither reproduces it nor claims anything about a dialog that is still loading.

## Register disposition

This document is the measurement a flip cites; it is not itself the flip. The dispositions live in
`ROW_DISPOSITIONS` in `docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs`, and the matrix rows
`K098`-`K101` carry `evidence_basis: \`PROBED\`` only when that file says so. The earlier 2026-12-01 reading of
these four rows (`PARENT_NOT_SUBMENU`, `flyout opened by P: no`, `key not consumed`) came from static DOM
reasoning over a `stage41` sweep and is falsified by S1-S6 above; the 2026-12-10 run of the same harness on
`6ae3df73b` measured the same 7/0, and this re-run exists because the tree moved under it (CB-27 landed after
it), not because the first result was doubted.

Re-render this file from the artifact it reports on and check the diff:

```
node docs/qa/tools/v26-help-parity-audit/reports-flyout-evidence-summary.mjs \
  docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/reports-cascade-v26.json \
  docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11 \
  docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/summary.md
```
