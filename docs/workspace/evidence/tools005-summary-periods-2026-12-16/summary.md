# TOOLS-005 — Tools ▸ Summarize honors the stored summarization periods (V26 Help)

Unit: TOOLS-005 · branch `tools/tools-005-summary-service` · witness run 04 on the unit commit
`3dcb90a7d`, run 05 on the merged head `07d98536c` (accepted) · written 2026-12-16

## Help authority (G57535-02, October 9 2026 — corpus `docs/reference/help/engineering-v26/`)

| Obligation | Corpus lines | Printed footer | Register `printed_page` |
|---|---|---|---|
| Admin ▸ Preferences, Options tab, "Select summarization periods": By calendar / By financial period / both, plus WBS Level and Resource/Role Assignment Level intervals; By calendar "is selected by default"; the intervals "correspond to the … financial periods defined in the financial period calendars" | pages.txt:33585-33634 (ch. 14, "Options tab - Admin Preferences dialog box (P6 Professional Only)") | p. 108 of 187 | 461 (ch. 12 row of this ledger) |
| The same section as a procedure, and "if you have administrator rights, you can specify global summarization options for storing resource spreads at the activity and resource levels" | pages.txt:23424-23446 (ch. 11) | pp. 9-10 of 31 | 432 |
| Per-project summarization state: "type the maximum WBS level to which the project can be summarized in the Summarize to WBS Level field … The Last Summarized On field displays the last time data were summarized" | pages.txt:23413-23419 (ch. 11) | p. 9 of 31 | 432 |
| The roll-up itself: buckets rows and "saves the new summary values to the project database, overwriting any previously calculated summary values" | ch. 11 Summary Service | pp. 9-11 of 31 | 431-433 |
| The roll-up is an automation elsewhere: "Job services let you automate certain functions in P6 Professional … and summarize projects. Set up jobs … specifying when to run the job." | pages.txt:23537-23543 (ch. 11) | after p. 10 of 31 | 434-436 |
| The baseline half, left to unit TOOLS-005b: "In the Project Baseline field, select the baseline you want to use to summarize baseline project data." | pages.txt:23527-23532 (ch. 11) | p. 11 of 31 | 433 |
| G57530-01 s4 pp. 40-41 says clearing "By calendar" leaves the old activity and resource spreads for the user to remove by hand — the one documented behaviour CUBI does **not** implement (see "What stays open") | quoted in the ch. 12 ledger row | Help p. 461 | 461 |

`printed_page` in the audit ledger is the corpus index, which is not the PDF footer; both are listed so a
reader can find the sentence either way. The reference blob itself was not touched by this unit.

## Delivered

Server:

* `SummarizePeriods` — the section as a validated record with Help's defaults (By calendar marked,
  both intervals `month`, By financial period cleared) and its implied period modes
  (`src/construction_pm/p6_summarize_periods.py`).
* The section is durable project state: its own JSON cell on the preferences row, added to deployed
  databases by migration step 54 (`src/construction_pm/deployment/migrations.py:1108`) and validated on
  write (`src/construction_pm/administration_persistence.py:686`).
* A run now rolls through the stored periods instead of a caller-supplied period key:
  `rollup_periods` buckets time-phased rows by mode, subject kind, interval and metric
  (`src/construction_pm/summarize.py:382-410`), replaces only the modes it rolled
  (`src/construction_pm/summarize_persistence.py:352,:357`), and reports what the financial dictionary
  could not cover as notes (`src/construction_pm/summarize.py:93-94,:437,:606`).
* Postgres parity: `PostgresProjectSummaryStore` + `summarize_register_status`
  (`src/construction_pm/summarize_postgres.py`), mounted by migration step 55
  (`src/construction_pm/deployment/migrations.py:1610`) through
  `_build_project_summary_store` — before this unit a Postgres deployment answered every click with
  `503 SUMMARIZE_STORE_UNAVAILABLE`.
* Edit gate: reading rides the project-read scope, writing needs the Edit Admin Preferences privilege
  (`src/construction_pm/administration_api.py:210,:1606-1621`), which is what Help's "if you have
  administrator rights" names for this section.

Client:

* Tools ▸ Admin Preferences paints the section with Help's own legend, labels and rule sentences, in
  English and Persian (`apps/web/src/workspace-administration.ts:4836-4855`).
* Tools ▸ Summarize states the administrator's marks, warns where both boxes double the work, prints
  the register's stored spreads row for row (`apps/web/src/workspace-dialogs.ts:2674`), and reads the
  stamp for display (`apps/web/src/workspace-summarize.ts:788-789`).
* The dialog now carries both register tables inside its own box
  (`apps/web/styles.css:3953-3955`, published copy synced byte-for-byte), pinned by
  `apps/web/src/workspace-presentation-css.test.ts`.

## What stays open (why the row reads WIRED_WRITE, not VERIFIED, and the ledger rows read PARTIAL)

1. G57530-01 p. 41's clearing behaviour is inverted: a run replaces only the modes it rolled, so
   clearing "By calendar" leaves the earlier rows standing — witness scenario S7 asserts that the
   twelve rows survive, which is the documented-against behaviour being pinned, not a pass.
2. A "By financial period" mark with an empty dictionary is a note, not a refusal (S6).
3. No job service type calls the summarizer: the roll-up is synchronous on click (unit TOOLS-004).
4. The baseline half of Help's procedure — "select the baseline you want to use to summarize baseline
   project data" (p. 11 of 31) — has no summarizer path: unit TOOLS-005b.
5. Owner observation: the "Preferences saved." notice is erased by the shell's post-save re-render
   (`apps/web/src/main.ts:7159`), which affects every Administration tab and sits outside this unit's
   diff; the assertions therefore prove the save through the revision bump and the register read-back.

## Witness

`apps/web/e2e/tools005-summary-periods-v26.mjs`, run 04, `result: pass`, 8/8 scenarios, 0 exceptions /
0 console errors / 0 API failures, captured 2026-12-15T22:36:38.023Z and finished 22:38:04.808Z against
`http://127.0.0.1:4294` on its own disposable database. Runs 02 and 03 are the iteration record; run 03's
images were overwritten by run 04, which is explained in `run03/NOTE.txt`. `code-provenance.txt` binds
each run to a port, a database and the served bytes. Run 05, below, is the witness for the head that
lands; run 04 stands as the witness for the unit commit `3dcb90a7d` it was captured against.

## Re-proof after merging main

main moved six units while this branch was open (TOOLS-001 Project Checker, CB-36 dictionaries rail,
SC-18, SC-31, the schedule-check ledger row and ai-assistant check_compliance). `git merge-tree` on the
unit commit predicted `17fd022e302f55adbd27493f96cfdc3813be5437` and the merge commit `07d98536c`
produced that tree, so nothing was hand-resolved; of the 90 unit files and 99 main files only
`apps/web/src/workspace-dialogs.ts`, `src/construction_pm/http/production_composition.py` and the
generated `help-coverage-matrix.tsv` are shared, and every non-shared blob on both sides is
byte-identical in the merge.

Witness run 05 (`witness-report-run05.json`, `run05/`) repeats the eight scenarios against the merged
build: `result: pass`, 8/8 scenarios, 0 exceptions, 0 console errors, 0 API failures, gitHead and
testedCodeSha both `07d98536c7b10c4dddc1ea624e049d914d31898c`, base `http://127.0.0.1:4295`, on its own
disposable database with `production: false`. The served bundle is now 5,575,974 bytes
(`sha256 7c6e8045ef26028f081c223f2bfdc2b7746d37124c8ae873f2c00eeb025e769a`) because main's Project Checker
client joined it, which is precisely why run 04's pass could not be carried forward as the witness for
this tree.

Gate transcripts for the merged tree are in `gates/`: `tools005-postmerge-checks.txt` (generated
artifacts match their inputs), `tools005-postmerge-compile-sweep.txt` (28 python files, 0 failures),
`tools005-postmerge-client-legs.txt` (six legs), `tools005-postmerge-client-tests.txt` (tests 2333,
pass 2333, fail 0, skipped 0, todo 0), `tools005-postmerge-python.txt` (live Postgres, summarize
families, no-DSN control) and `tools005-postmerge-step54-live.txt`, which runs the one test the families
leg skips without a DSN — the live migration-step-54 witness that the register claim rests on (7 passed,
0 skipped).

Run 05's images against run 04's: 3 of 9 changed — `S4-run-stored-spreads`,
`S5-register-spreads-printed`, `S6-both-boxes-marked-warning` — and the other six are byte-identical
because those screens carry the seeded project's numbers and Help's fixed labels rather than any
per-database value. The S5 capture, which is the one the widening fix exists to make possible, did
change, and it changed to carry the live stamp `2026-12-15T23:49:41.224238Z` inside the box: the image
set separates the two runs exactly where separation is expected.
