# CB-27: Tools > Publish > Activity Layouts and Tracking Layouts, witnessed on the running preview (2026-12-11)

Line 5, unit K104-K105. Harness `apps/web/e2e/publish-layouts-v26.mjs`.
Authority: Oracle P6 Professional Help v26 (G57535-02), Engineering guide. "Publishing activity and tracking
layouts" (pages.txt:22790-22803, including "Regardless of the view settings, layouts are published with all
project elements expanded" at pages.txt:22801), the procedures "Publish Activity layouts"
(pages.txt:22913-22919) and "Publish tracking layouts" (pages.txt:22922-22928), and the two dialog-box entries
"Select Activity Layouts to Publish" (pages.txt:35611-35617) and "Select Tracking Layouts to
Publish" (pages.txt:36279-36286); the key rows are `ENG-KEY-K104` and `ENG-KEY-K105` in
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead 0fd7cbd0380e8b9f5d8d6c05bed35ca041261879`,
`testedCodeSha 0fd7cbd0380e8b9f5d8d6c05bed35ca041261879`, captured `2026-12-11T02:21:29.882Z`. Result
**10 pass / 0 fail** with `apiFailures 0`,
`consoleErrors 0`, `exceptions 0`,
`confirmPrompts 0`. Project `preview-rps-01`,
run tag `84584`. Every menu path in this file is a real CDP key event - the harness never touches a
menubar item with the mouse. The dialogs' own controls are pressed with real CDP pointer events for one
reason: Chrome honours repeated automatic downloads only from a page the user has activated, so a scripted
`.click()` publishes the first snapshot and silently drops every one after it. The keystrokes themselves are in
the artifact's `keyLog`, and each publish carries the browser's own download events beside it.

## Keys the run actually used

Help prints `Alt-T, P, A` and `Alt-T, P, T` (its own Hot Keys page, printed p.16). The shell cannot keep that
parent letter: `P` answers Tools > Reports (the collision is in Help itself, recorded on ENG-KEY-K102) and `U`
is already Tools > Update Progress. The harness reads the letter off the live row instead of assuming one, and
this run used:

| surface | shipped keys | Help's printed keys |
| --- | --- | --- |
| Publish flyout | `Alt-T, B` | `Alt-T, P` |
| Select Activity Layouts to Publish | `Alt-T, B, A` | `Alt-T, P, A` |
| Select Tracking Layouts to Publish | `Alt-T, B, T` | `Alt-T, P, T` |

## Bundle provenance

- fingerprint `e73d8b3fc6c4d134` over 5 built bundles, hashed on disk and again
  over HTTP from the preview; **0** served differently from this checkout's build:
  `ai-workbench-entry.bundle.js c7955937`, `enterprise-entry.bundle.js 31e3c06c`, `global-assistant-launcher.bundle.js 69f10d36`, `landing-entry.bundle.js 8b47b3a9`, `main.bundle.js 88bdd2e7`.
- frames this run wrote: **11** - `01-S1.png`, `02-S2.png`, `03-S3.png`, `04-S3b.png`, `05-S4.png`, `06-S4b.png`, `07-S5.png`, `08-S6.png`, `09-S7.png`, `10-S8.png`, `11-final.png`.

## Register the run read from the server

- activity layout `Classic Schedule Layout` revision 1: 8 visible
  columns, 12 hidden (`activity.status`, `activity.wbs`, `activity.is_critical`, `activity.type`, `activity.leveling_priority`, `activity.status_code`, `activity.planned_finish`, `activity.actual_start`, `activity.actual_finish`, `activity.late_start`, `activity.late_finish`, `activity.free_float`).
- tracking layouts seeded this run: 2 created, 0 reused (`CB27 Publish Table 0FD7CBD84584`, `CB27 Publish Bar 0FD7CBD84584`).

## Per-scenario record

| Scenario | Claim | Measured |
| --- | --- | --- |
| S1 | Tools models Publish as a flyout whose layout rows are commands, not announcements | `parentAccess=b`, `helpParentAccess=p (bound to tools.reports, ENG-KEY-K102)`, `declaredAccessKey=b`, `updateProgressAccess=u`, `steps=Alt+T-> / b->tools.publish(3)`, `rows=tools.publish.site:p->dialog.publish-announcement / tools.publish.activity-layouts:a->dialog.publish-activity-layouts / tools.publish.tracking-layouts:t->dialog.publish-tracking-layouts` |
| S2 | Help's literal Alt-T, P, A still reaches Reports, which is why the parent letter stays a divergence | `publishFlyout=false`, `reportsFlyout=true`, `reportsRows=tools.reports.window:p / tools.reports.groups:g / tools.reports.batch:b`, `openDialogs=`, `steps=Alt+T->flyouts[]-dialogs[] / p->flyouts[tools.reports(3)]-dialogs[] / a->flyouts[tools.reports(3)]-dialogs[]` |
| S3 | K104: the shipped chord opens Select Activity Layouts to Publish with Help's single column | `steps=Alt+T->dialogs[] / b->dialogs[] / a->dialogs[publish-activity-layouts]`, `heading=Select Activity Layouts to Publish`, `headers=Activity View Name / `, `footer=Select(disabled) / Reload / Close`, `rows=Classic Schedule Layout` |
| S3b | The activity register offers exactly the stored layouts and nothing else | `domNames=Classic Schedule Layout`, `storedNames=Classic Schedule Layout`, `userScopeStatus=404`, `storedVisibleColumns=activity.id->Activity ID / activity.name->Activity Name / activity.planned_duration->Original Duration / activity.remaining_duration->Remaining Duration / activity.duration_percent_complete->Schedule % Complete / activity.early_start->Start / activity.early_finish->Finish / activity.total_float->Tot...`, `storedHiddenColumns=activity.status / activity.wbs / activity.is_critical / activity.type / activity.leveling_priority / activity.status_code / activity.planned_finish / activity.actual_start / activity.actual_finish / activity.late_start / activity.late_finish / activity.free_float` |
| S4 | K104 Select writes a snapshot whose columns are the layout's and whose rows are the whole read model | `fileName=Classic-Schedule-Layout.publish.html`, `bytes=3134`, `headings=Activity ID / Activity Name / Original Duration / Remaining Duration / Schedule % Complete / Start / Finish / Total Float`, `bodyRows=14`, `readModelTotal=14`, `paintedRows=14`, `firstRows=["A100","Project kickoff","1","0","100","2026-09-21","2026-09-21","12"] / ["A110","Mobilization","3","0","100","2026-09-22","2026-09-24","10"]`, `dialogNote=Snapshot written this session: Classic-Schedule-Layout.publish.html (14 × 8). The browser's download folder is the location; each file is the layout as of this moment and does not update with the schedule.`, `layoutRevisionBefore=1`, `layoutRevisionAfter=1`, `registerWrites=`, `checks={"titledByLayout":true,"ltrDir":true,"snapshotNote":true,"noDisplayType":true,"footerNamesLayout":true,"hiddenColumnAbsent":true,"rowWidth":true,"noteNamesFile":true}` |
| S4b | The snapshot ignores the view: a narrowed grid still publishes every project element | `searchTerm=kickoff`, `gridWide={"total":14,"search":14,"painted":14}`, `gridNarrow={"total":14,"search":1,"visible":1,"painted":1}`, `snapshotRows=14`, `snapshotBytes=3134`, `gridRestored={"total":14,"search":14}` |
| S5 | K105: the shipped chord opens Select Tracking Layouts to Publish over the stored layouts | `steps=Alt+T->dialogs[] / b->dialogs[] / t->dialogs[publish-tracking-layouts]`, `heading=Select Tracking Layouts to Publish`, `headers=Tracking Layout / Display Type / `, `footer=Select / Reload / Close`, `sortDirectionAtOpen=none`, `domRows=15`, `serverRows=15`, `seededRows={"id":"tl-0fdee4279a73c1c2","name":"CB27 Publish Bar 0FD7CBD84584","displayType":"Project Bar Chart"} / {"id":"tl-05a6f024ef7cf176","name":"CB27 Publish Table 0FD7CBD84584","displayType":"Project Table"}` |
| S6 | K105 Select publishes each visible pane, headed by the layout's own labels | `fileName=CB27-Publish-Table-0FD7CBD84584.publish.html`, `bytes=2268`, `sections=Table`, `headings=Activity ID / Activity Name / Total Float / activity.unlabelled_probe`, `bodyRows=14`, `readModelTotal=14`, `hiddenPane=hidden`, `firstRows=["A100","Project kickoff","12",""] / ["A110","Mobilization","10",""]`, `documentRevisionBefore=0`, `documentRevisionAfter=0`, `registerWrites=`, `dialogNote=Snapshot written this session: CB27-Publish-Table-0FD7CBD84584.publish.html (14 × 4). The browser's download folder is the location; each file is the layout as of this moment and does not update with the schedule.` |
| S7 | Clicking the Display Type label reorders the display and leaves the stored register alone | `orderAtOpen=tl-c77df9cfdce07380 / tl-0fdee4279a73c1c2 / tl-4a75162596d3f565 / tl-4d13d24a7b9c353b / tl-8883fbd7537fb494 / tl-623487fddd05a2f4 / tl-299d2cbfed53410b / tl-d0e5a1e801b538fa / tl-05a6f024ef7cf176 / tl-01158fbb0b5ad61c / tl-19f9d9dab3ad8459 / tl-dd30a16453d19864 / tl-d6aecb097450f1a3 / tl-8850fd66f86...`, `displayTypeAtOpen=Project Table / Project Bar Chart / Project Bar Chart / Project Bar Chart / Project Bar Chart / Project Bar Chart / Project Bar Chart / Project Bar Chart / Project Table / Project Table / Project Table / Project Table / Project Table / Project Table / Project Table`, `clicks={"direction":"asc","order":["tl-0fdee4279a73c1c2","tl-4a75162596d3f565","tl-4d13d24a7b9c353b","tl-8883fbd7537fb494","tl-623487fddd05a2f4","tl-299d2cbfed53410b","tl-d0e5a1e801b538fa","tl-c77df9cfdce07380","tl-05a6f024ef7cf176","tl-01158fbb0b5ad61c","tl-19f9d9dab3ad8459","tl-dd30a16453d19864","tl-d6ae...`, `serverOrderBefore=CB-27 probe layout:project-table / CB27 Publish Bar 0FD7CBD84584:project-bar-chart / CB27 Publish Bar 192AE9760057:project-bar-chart / CB27 Publish Bar 7B5F0AC19380:project-bar-chart / CB27 Publish Bar 8677FF919373:project-bar-chart / CB27 Publish Bar 9DDB67770168:project-bar-chart / CB27 Publish Ba...`, `serverOrderAfter=CB-27 probe layout:project-table / CB27 Publish Bar 0FD7CBD84584:project-bar-chart / CB27 Publish Bar 192AE9760057:project-bar-chart / CB27 Publish Bar 7B5F0AC19380:project-bar-chart / CB27 Publish Bar 8677FF919373:project-bar-chart / CB27 Publish Bar 9DDB67770168:project-bar-chart / CB27 Publish Ba...`, `registerWrites=` |
| S8 | Close leaves nothing open and stores nothing; a mid-read dismissal is recorded, not asserted | `rowsWhileOpen=1`, `afterClose={"dialogs":[],"flyouts":[]}`, `writesDuringSession=`, `escapeDuringLoad={"atEscape":{"open":["publish-activity-layouts"],"loading":false,"busy":false,"rows":1},"closedAtEscape":true,"openAgainAfterRead":false}` |

## Files Select wrote

- `activity` - `Classic-Schedule-Layout.publish.html`, 3134 bytes, 14 body rows parsed from the bytes in S4; the dialog's
  own note claimed 14 × 8. Click `2026-12-11T02:21:56.324Z`, file last written
  `2026-12-11T02:21:58.216Z`, archived to `publish-layouts-v26/downloads/S4-Classic-Schedule-Layout.publish.html` and removed from the
  browser's folder. Chrome's own events for this press: `Page.downloadWillBegin:Classic-Schedule-Layout.publish.html:? | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:completed`.
- `activity-while-narrowed` - `Classic-Schedule-Layout.publish.html`, 3134 bytes, 14 body rows parsed from the bytes; the dialog's
  own note claimed 14 × 8. Click `2026-12-11T02:22:05.872Z`, file last written
  `2026-12-11T02:22:06.615Z`, archived to `publish-layouts-v26/downloads/S4b-Classic-Schedule-Layout.publish.html` and removed from the
  browser's folder. Chrome's own events for this press: `Page.downloadWillBegin:Classic-Schedule-Layout.publish.html:? | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:completed`.
  The grid was narrowed to 1 of 14 painted rows by the term
  `kickoff`, and the file still carries 14 rows - Help's "regardless of the view" property.
- `tracking` - `CB27-Publish-Table-0FD7CBD84584.publish.html`, 2268 bytes, 14 body rows parsed from the bytes in S6; the dialog's
  own note claimed 14 × 4. Click `2026-12-11T02:22:14.902Z`, file last written
  `2026-12-11T02:22:16.973Z`, archived to `publish-layouts-v26/downloads/S6-CB27-Publish-Table-0FD7CBD84584.publish.html` and removed from the
  browser's folder. Chrome's own events for this press: `Page.downloadWillBegin:CB27-Publish-Table-0FD7CBD84584.publish.html:? | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:inProgress | Page.downloadProgress:?:completed`.

Total downloads this run: 3.

## Register disposition

This document is evidence, not a flip. `K104` and `K105` stay `BLOCKED`: the two registers exist and publish,
but Help's own key path to them is unreachable (the parent letter is spoken for twice over) and Help's
`Display Options bar` and its step 5 - "Specify a location for the new files and type a filename (with no
extension)" then "Click Open" (pages.txt:22918-22919 and 22927-22928) - have no
counterpart: the browser's download folder is the location. Both remain proposals for the owner (flip path: a
`ROW_DISPOSITIONS` entry with `basis: "PROBED"`, or a re-baselined `stage*` cascade artifact), not a quiet pass.

Re-render this file from the artifact it reports on and check the diff:

```
node docs/qa/tools/v26-help-parity-audit/publish-layouts-evidence-summary.mjs \
  docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/publish-layouts-v26.json \
  docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11 \
  docs/workspace/evidence/line5-publish-layouts-v26-2026-12-11/summary.md
```
