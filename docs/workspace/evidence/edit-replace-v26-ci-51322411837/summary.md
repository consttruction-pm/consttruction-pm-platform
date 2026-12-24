# CB-66 witnessed in CI: edit-replace-v26, 8/8 on the unit's own head

- Workflow: Line 5 browser witness (full-stack preview), run **51322411837**, `line5-browser-witness.yml`,
  `workflow_dispatch` on `line5/cb66-edit-replace-boot-2026-12-23` with
  `sha=e6338947e66dc80e668ead6cd29e7d8cda75a65d` and `harness=edit-replace-v26.mjs`. Created 2026-12-23T11:35:57Z,
  finished 11:39:43Z. Job `plan` 6 steps and job `witness (edit-replace-v26.mjs)` 17 steps, every non-skipped step
  success, including "Pin the tested commit", "Gate the artifact on the tested commit" and "Upload witness evidence".
- Artifact committed here: `report.json`, the 5 frames the walk captured, and
  `edit-replace-v26-ci-51322411837.log.txt` (the harness's own stdout, renamed to the `logs`-style suffix this
  repository's witness directories use), plus this file - 8 files in all, counted against the tree that carries
  them rather than from memory.
- Authored-companion correction, recorded here rather than silently: the CB-66c bullet under "What this run
  does not prove" first claimed the definitions window posts the shape this run measured the engine refusing. It does
  not, as written there - see the corrected bullet. `report.json`, the 5 frames and the log are the workflow's own
  output and are unmodified.
- Report: `status=passed`, `scenarios=8`, `passed=8`, `failed=0`, `exceptions=[]`, `consoleErrors=[]`,
  `apiFailures=[]`, `gitHead=testedCodeSha=e6338947e66d...`. The noise attribution this harness publishes is
  `claimed=0 / unclaimed=0 / unusedClaims=0` on all three arrays, so nothing was cleared to make the run readable:
  a green walk of this dialog owes zero refused requests, and the verdict instrument re-checks that instead of
  trusting this document.
- Re-graded with the repository's own instrument rather than the harness's self-report:
  `node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs <dir> --expect=e6338947e66dc80e668ead6cd29e7d8cda75a65d`
  prints `verdict=GREEN status=passed scenarios=8 pass=8 fail=0` and `VERDICT ok artifacts=1 red=0 fixtures_skipped=0`.

## What the walk measures

The eight scenarios, from `apps/web/e2e/edit-replace-v26.mjs`, all on the served preview's own managed runtime
(port 43959 in this run, its own temp database, project `preview-rps-01`, English locale pinned after login):

| record line | scenario | what it reads |
| --- | --- | --- |
| :459 | 01 Edit > Replace reaches the menu and the Find toolbar | the Edit popup's row is "Replace…" with access key `r`, the toolbar carries a Replace button |
| :470 | 02 Alt+E then R opens the dialog | real key events; the dialog's field set is name, short_name, wbs_id |
| :492 | 03 the dialog starts from the text the Find box holds | the toolbar filter's needle arrives in the Find box ("Project"), and Replace All starts disabled |
| :509 | 04 Preview is the engine's preview, not a client-side guess | 2 matched / 2 changed over 2 painted rows, and the posted body |
| :528 | 05 editing the draft invalidates the preview token | the notice returns to "Preview the change before replacing anything." |
| :539 | 06 Replace All writes through the engine and repaints the grid | affected=2, one global-change run, and the grid cell "Project kickoff" -> "Project-cb23" after the close reload |
| :575 | 07 an empty search never reaches the engine | the client refuses it with its own notice, before the transport |
| :587 | 08 the Persian dialog reads right-to-left without overflow | `dir=rtl`, the three Persian captions, and the preview still counting 2 |

The artifact's write ledger holds six POSTs: four to `/api/projects/preview-rps-01/p6/global-changes/preview` and
two to `/api/projects/preview-rps-01/p6/global-changes` - the mark of scenario 06 and its revert. The witness
therefore leaves the served project's names as it found them, and the fourth preview POST is the revert's preview,
which is the request whose answer the apply button waits on (defect 6).

## What this run was paid for

Six failures, each found by the layer below it, are recorded in the PR body and the closure journal
(`docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md`): a route waited on before it was authenticated (run 51301455792 on `4ad3dc99a`),
a menu row clicked inside a closed popup (run 51307016330 on `7ddd9d43b`, 4 legs / 2 pass / 2 fail), the pair posted
where the engine cannot read it
where the engine cannot read it
(the 400, fixed in `4a37680e4`), an unpinned boot language, a needle the project does not hold plus a
close-triggered repaint, and a fixed 900 ms sleep the runner lost (run 51319868914, 7 legs / 5 pass / 2 fail with
zero apiFailures - the run that localised the last one). Three earlier dispatches from `main` are kept as history
rather than hidden, each of them `WAIT_TIMEOUT: first load document` with 0 frames: run 51170493961 on `6d67e483a`,
run 51286857201 on `d85a360f6` and run 51301455792 above. WB-02 had already retired the launch flake on the first of
them, which is what booked this unit.

## What this run does not prove

- The definitions window's own `replace_text` round trip. This unit first called it the refused shape and that
  reading was wrong: `assignmentDocument` (`apps/web/src/global-change-contract.ts:307-318`) puts the pair on `value`,
  which is where `src/construction_pm/global_change_api.py:254-257` reads it. What is open is the round trip -
  `parsePlannedStep` (`apps/web/src/global-change-api.ts:598`) hands `driveStepBody`
  (`apps/web/src/workspace-global-changes.ts:335-336`) the server's own preview body, and `assignmentFromDocument` at
  `:546-559` reads a stored document back as `{value: "", replacement: pair}`. No witness drives a `replace_text`
  statement through that window, so which shape the wire carries stays booked as CB-66c rather than folded into this
  artifact.
- That `Ctrl+R` opens Replace. The Edit row prints it (`apps/web/src/workspace-desktop-shell.ts:1514`) while the
  shortcut catalogue gives the same chord to the refresh substitute with its browser-reservation reason
  (`:2487`), and scenario 01 only reads the printed text. The chord's own row is `ENG-KEY-K129`
  (`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv:130`), not this one.
- Help's field breadth. pages.txt:3030-3032 keeps Replace with Find over the search results; CUBI's dialog
  replaces across name, short_name and wbs_id, which scenario 02 records as the field set rather than as parity
  with browser Find.
- Anything about the other locales: the walk pins English for scenarios 01-07 and switches to Persian for 08, so
  the remaining seven languages of the shortcut surfaces stay on WS-009's row.
