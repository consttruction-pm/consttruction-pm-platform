# CB-37 - dialog open state across the eight command-bar windows (Help v26)

Regenerated from the witness artifact by `docs/qa/tools/v26-help-parity-audit/dialog-open-state-v26-evidence-summary.mjs`;
no number below is typed by hand. The renderer refuses a run that is not clean and re-derives each
reopen claim from the recorded marker maps rather than repeating the harness' verdict.

## Run

- Contract: `cubi-dialog-open-state-v26.v1`
- Measured tree: `gitHead` = `testedCodeSha` = `42d4fa062eed22e00bf83ab054a49ef354fae095`.
- Captured: 2026-12-25T23:54:41.145Z; preview http://127.0.0.1:34127; scenarios 10 pass / 0 fail; exceptions 0; console errors 0; API failures 0.
- `appsWebStatusAtCapture` [] - the tree was clean when the browser started, so this artifact credits the commit that produced the served bundle.
- Mutating requests re-derived from `apiWrites`: 5 of 6 (POST /api/projects/preview-rps-01/open, POST /api/projects/preview-rps-01/p6/schedule/settings, POST /api/projects/preview-rps-01/p6/schedule/snapshots, POST /api/v1/schedule/query, POST /api/projects/preview-rps-01/p6/summarize).

## What the browser proved, per family

- **Census (1)**: all eight windows opened from a bound element (report-wizard=rail, report-groups=menu item, report-batches=menu item, level-resources=rail, summarize=rail, publish-activity-layouts=menu item, select-portfolio=menu item, resource-codes=rail) and each rendered something to read.
- **Report Wizard (2)**: the visit rendered a definition preview of 4 lines; after close-and-reopen the panel is `p` with 0 lines and the step is `subject`, not the subject it was left on.
- **Report Groups (3)**: the typed name `CB37RENAME` and the open inline rename are gone on reopen (`groupEditingRow` null), and the register size held at 0.
- **Report Batches (4)**: the draft name `CB37BATCH` and the member list of the batch being rearranged end with the visit; the Run outcome table census on reopen is 0 (before: 0).
- **Level Resources (5)**: the run left 1 log node(s), 0 move row(s); on reopen all three are 0/0/empty, while the leveling preference `7` survived exactly as typed.
- **Summarize (6)**: the roll-up (1 result node(s), verdict "Scope open_projects: 1 project(s) written, 0 failed, 1 rows stored.") is not the next visit's answer, and the operator's WBS ceiling `1` stayed.
- **Publish Layouts (7)**: 1 register rows held across the reload (1 -> 1), the pick on `project` is still rendered (`publishLayoutPick` project), and the session's written-file list is unchanged at 0 - the family where CB-37's reset must *not* clear.
- **Select Portfolio (8)**: after a reload that abandoned a radio move to `industrial`, the window lists 4 rows with `current` all and selection fields ["portfolioCurrent=all"].
- **Resource Codes (9)**: the typed id `CB37STALE` came back empty, with refusal and notice both "" on reopen - CB-36's rule, now guarded in the same harness.
- **Hygiene (10)**: 0 exceptions, 0 console errors, 0 5xx; 6 requests of which 5 mutate, matching the harness' own 5.

## Server-backed boundary

The preview answers /p6/level-resources, /p6/schedule/settings, /p6/summarize, /p6/layouts/{scope}/...
and /api/session/portfolio. No /reports/groups or /reports/batches route exists anywhere in
src/construction_pm, so scenarios 3 and 4 ran against a read that fails by design:
register-backed false for Report Groups (0 rows) and
false for Report Batches (0 rows). What the browser proves there
is the failed-read half of CB-37 - the one-shot draft and rename end while the listing is kept - and the
last-good-listing half is proved by the fixtures in apps/web/src/workspace-dialog-open-state.test.ts.
The missing routes are a backend gap, not a Help gap: Help documents both surfaces (Report Groups
dialog box at engineering-v26/pages.txt:34616, printed p.127 of 187; Batch Reports dialog box :29445,
printed p.27, and Run Batch dialog box :35201, printed p.139), so CB-37's rule is applied to them and
register population for the two report families remains an open item outside this unit's scope.

## Scenarios, with the fields the harness wrote

| id | recorded evidence |
| --- | --- |
| 1 | `windows` report-wizard,report-groups,report-batches,level-resources,summarize,publish-activity-layouts,select-portfolio,resource-codes<br>`routes` report-wizard=rail,report-groups=menu item,report-batches=menu item,level-resources=rail,summarize=rail,publish-activity-layouts=menu item,select-portfolio=menu item,resource-codes=rail |
| 2 | `subject` activities<br>`previewLinesBefore` 4<br>`stepBefore` subject<br>`stepAfter` subject |
| 3 | `nameBefore` CB37RENAME<br>`nameAfter` <br>`editedRow` null<br>`registerBacked` false<br>`rowsBefore` 0<br>`rowsAfter` 0 |
| 4 | `nameBefore` CB37BATCH<br>`nameAfter` <br>`editedBatch` null<br>`registerBacked` false<br>`runResultsBefore` 0<br>`runResultsAfter` 0<br>`membersBefore` 0<br>`membersAfter` 0 |
| 5 | `typedPreference` 7<br>`preferenceKept` 7<br>`resultBefore` 1<br>`movesBefore` 0<br>`runErrorBefore`  |
| 6 | `typedCeiling` 1<br>`ceilingKept` 1<br>`resultBefore` 1<br>`verdictBefore` Scope open_projects: 1 project(s) written, 0 failed, 1 rows stored. |
| 7 | `pickedValue` project<br>`pickAfter` project<br>`rowsBefore` 1<br>`rows` 1<br>`writtenBefore` 0<br>`written` 0 |
| 8 | `movedTo` industrial<br>`current` all<br>`rows` 4<br>`selected` portfolioCurrent=all |
| 9 | `codeIdBefore` CB37STALE<br>`codeIdAfter` <br>`rows` 0 |
| 10 | `writeCensus` 6<br>`mutatingCount` 5 |

## Frames

| file | bytes | sha256 (first 16) |
| --- | --- | --- |
| 01-workspace-after-the-census.png | 209814 | 69ce5dcaa1336d11 |
| 02-wizard-definition-preview.png | 207908 | ec47bf1eaa0f785e |
| 03-wizard-reopened.png | 203754 | e593e9449bb23dd1 |
| 04-groups-rename-in-progress.png | 217960 | 540794ddab5f3c68 |
| 05-groups-reopened.png | 218078 | 0bf8b8a21fdfe952 |
| 06-batch-edit-in-progress.png | 215766 | 7469d72504d4466a |
| 07-batches-reopened.png | 216101 | 7046b8d6de15636d |
| 08-level-run-result-visible.png | 232357 | ca2c066f770e173a |
| 09-level-reopened-without-the-log.png | 230391 | 4ff839750ebbe236 |
| 10-summarize-result-visible.png | 186867 | 7cba3a217188072e |
| 11-summarize-reopened-without-the-result.png | 209725 | 77c0b97af7fc0c87 |
| 12-publish-reload-keeps-picks.png | 213922 | 2dfe69ab64f38864 |
| 13-portfolio-reload.png | 230922 | fb8b0b16b585e264 |
| 14-resource-codes-reopened.png | 244153 | 1e38eeb1ec13165b |

No two frames share a hash, so every capture is a distinct page state.
