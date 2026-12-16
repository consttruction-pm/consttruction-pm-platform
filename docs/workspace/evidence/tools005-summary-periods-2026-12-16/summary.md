# TOOLS-005 — Tools ▸ Summarize honors the stored summarization periods (V26 Help)

Unit: TOOLS-005 · branch `tools/tools-005-summary-service` · witness run 04 on the unit commit
`3dcb90a7d`, run 05 on the first merged head `07d98536c`, run 06 on the second `71def6ad2`, run 07 on the
third `b902e66d1` (the landing head), which passed 8/8 · GitHub CI green on `b902e66d1` · written 2026-12-16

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
  databases by migration step 55 (`src/construction_pm/deployment/migrations.py:1108`) and validated on
  write (`src/construction_pm/administration_persistence.py:686`).
* A run now rolls through the stored periods instead of a caller-supplied period key:
  `rollup_periods` buckets time-phased rows by mode, subject kind, interval and metric
  (`src/construction_pm/summarize.py:382-609`), replaces only the modes it rolled
  (`src/construction_pm/summarize_persistence.py:314`, whose per-mode DELETE is at `:336`), and reports
  what the financial dictionary could not cover as notes (`src/construction_pm/summarize.py:93-94,:437,:606`).
* Postgres parity: `PostgresProjectSummaryStore` (`src/construction_pm/summarize_postgres.py:113`) +
  `summarize_register_status` (`src/construction_pm/summarize_postgres.py:438`), mounted by migration step 56
  (`src/construction_pm/deployment/migrations.py:${REGISTER_STEP}`) through
  `_build_project_summary_store` — before this unit a Postgres deployment answered every click with
  `503 SUMMARIZE_STORE_UNAVAILABLE`.
* Edit gate: reading rides the project-read scope, writing needs the Edit Admin Preferences privilege
  (`src/construction_pm/administration_api.py:77` names `global.edit_admin_preferences`, `:214` demands it
  on every preferences update, `:1717` implements the check), reached through the preferences route at
  `src/construction_pm/http/project_lifecycle_routes.py:7625` (GET) and `:7633` (PUT/PATCH), which merges
  the stored section at `:7750-7752`. This is what Help's "if you have administrator rights" names.

Client:

* Tools ▸ Admin Preferences paints the section with Help's own legend, labels and rule sentences, in
  English and Persian (`apps/web/src/workspace-administration.ts:5163-5214`, legend at `:5195`), reading
  the stored cell tolerantly at `:474`.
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
5. Owner observation: the "Preferences saved." notice (`apps/web/src/workspace-administration.ts:7849`) is
   erased by the shell's post-save re-render — the `onPreferencesSaved` hook at
   `apps/web/src/main.ts:7099` queues `loadActiveActivityDurationDefault`, whose `renderAppPreservingDrafts`
   call at `:7470` rebuilds the body. It affects every Administration tab and sits outside this unit's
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
leg skips without a DSN — the live migration witness that the register claim rests on (7 passed,
0 skipped). That transcript's file name predates merge 2: on the merged tree the register mount is step
**55**, and the live leg for it is merge 2's leg A below, re-measured on the combined tree.

Run 05's images against run 04's: 3 of 9 changed — `S4-run-stored-spreads`,
`S5-register-spreads-printed`, `S6-both-boxes-marked-warning` — and the other six are byte-identical
because those screens carry the seeded project's numbers and Help's fixed labels rather than any
per-database value. The S5 capture, which is the one the widening fix exists to make possible, did
change, and it changed to carry the live stamp `2026-12-15T23:49:41.224238Z` inside the box: the image
set separates the two runs exactly where separation is expected.


## Re-proof after merging main a second time (merge 2, head `71def6ad2`)

main moved again while the first merged head was being gated: `2491fb788` landed TOOLS-003
(Tools ▸ Launch Application, squash `8029bf5d5`) and its ledger record. Merging it produced
`71def6ad2f668a8213a1d09eac9d820c9e28741d`, tree `c4e3236c00e2eb973a45b4bfbf01a0c51a560771`.

Unlike merge 1, this merge is **not** a clean merge-tree carry. `git merge-tree --write-tree` exited 1 with
12 conflicted paths (the acceptance matrix, `src/construction_pm/deployment/migrations.py` and nine
`tests/test_migrations_*.py` files) and predicted `ca4dcf41a48cdeca6bb1f56f36c04b6e4da9505e`; the 23 blocks
in those paths were resolved by `tools/resolve-merge2.py`, which asserts that no marker survives. The
collision was a registry collision, not a textual accident: main took migration slot **53** for its
external-application dictionary, so this unit's two steps became **54**
(`project-administration-summarize-periods`, body at `src/construction_pm/deployment/migrations.py:1108`)
and **55** (`project-summary-register`, mounted at `:1610`), and every pin in the nine test files was
renumbered with the union of both registries rather than by choosing a side.

Blob audit of the merge against merge-base `fa6d97304`: 118 branch-side files and 142 main-side files,
16 paths shared (the 12 conflicted ones plus `apps/web/styles.css`, its published copy,
`production_composition.py` and `project_lifecycle_routes.py`, which auto-merged). All 126 main-only paths
are byte-identical in the merged tree, so no main blob was lost. Of the 102 branch-only paths, 95 are
byte-identical and 7 differ only in the step renumbering — `summarize.py`, `summarize_postgres.py`,
`test_admin_general_options_v26.py`, `test_migrations_summary_register.py` (including its `_STEP_VERSION`
and schema prefix), `test_postgres_administration_store.py`, `test_summarize_periods_v26.py` and
`test_summarize_postgres.py`.

Gates on the combined tree, in `gates/`:

| Leg | Transcript | Measured result |
|---|---|---|
| Generated artifacts | `tools005-merge2-checks.txt`, `tools005-merge2-checks-postdocs.txt` | 26 shortcut rows, 139 toolbar rows against 139 verdicts, 974 Help topics; all three `--check` exits 0, and the post-docs pass re-confirms them after the ledger edits |
| Compile sweep | `tools005-merge2-compile-sweep.txt` | 44 python files (the union of both sides' deltas), `failures=0` |
| Client legs | `tools005-merge2-client-legs.txt` | six legs green; esbuild bundle 5,595,687 bytes `sha256 35517a1ced3ede9aeab98e8fd35c655270f4e07acbe9897c5894ce22ba6b0c78` |
| Client suite | `tools005-merge2-client-tests.txt` | tests 2356, pass 2356, fail 0, skipped 0, todo 0, `CLIENT_SUITE_EXIT=0` |
| Python, live DSN | `tools005-merge2-python.txt` leg A | 58 passed in 34.32 s — the Postgres register, the step-55 migration witness, and main's external-application persistence/API |
| Python, no DSN | same transcript, leg B | 262 passed, 29 skipped in 866.38 s |
| Python, control | same transcript, leg C | 21 passed, 4 skipped — the same files leg A runs live, proving those skips are DSN-shaped and not silent passes |

The 29 skips in leg B are attributable individually: 26 are the Postgres-live cases in the files leg A
owns, and 3 are the named live migration witnesses; leg C is the control that shows the mechanism is real.

Each transcript carries its own `=== attribution ===` block, written by `tools/tools005-merge2-bind.mjs`
after the legs closed, from the transcript's birth time and the runner's `.done` marker (never from the
binder's own append). The block names the HEAD and tree OID that the leg ran on — `71def6ad2` /
`c4e3236c00e2eb973a45b4bfbf01a0c51a560771`, with `head_reflog_entries_after_this_commit=0` — and then
classifies every tracked file whose content differs from HEAD by modification time inside that leg's own
window. Two legs did overlap documentation edits (the client suite and the python legs); for both the
instrument reports `opens_in_this_legs_inputs=0`, meaning no file the leg reads opens the changed path, so
the binding stands. The classifier was validated against planted inputs, not against the repository:
`node tools/tools005-merge2-bind.mjs --selftest` requires it to catch an explicit `Path(...).read_text()`
open and to refuse to call a comment a read.

## Witness run 06 and the comment renumbering

Run 06 repeats the eight scenarios on the merge-2 tree: `witness-report-run06.json`, `result: pass`,
8/8 scenarios, 0 exceptions, 0 console errors, 0 API failures, `gitHead` and `testedCodeSha` both
`71def6ad2f668a8213a1d09eac9d820c9e28741d`, captured 2026-12-16T08:14:16.036Z and finished
08:15:15.654Z against `http://127.0.0.1:4296` on its own disposable database
(`tools005-run6-20261216-114342.sqlite3`, `production: false`). The bundle it served is the merge-2 build:
`gates/tools005-run06-serving.txt` records `dist_bundle_sha256` and `served_sha256` as the same
`35517a1c…` over the same 5,595,687 bytes, and the stylesheet digest likewise matched its file on disk, so
the witnessed bytes are the built bytes. Run 05's bundle was `7c6e8045…` over 5,575,974 bytes, 19,713 bytes
smaller, which is why run 04's and run 05's passes could not be carried forward as this tree's witness.

Run 06's images against run 05's: 6 of 9 changed, 3 byte-identical (`S1`, `S2`, `S8` — the Admin
Preferences screens, which carry Help's fixed labels and the seeded numbers and no per-run value). Every
screen that shows the Summarize dialog's register rows moved, which is where the stamped column lives.
`S3` was opened and compared by eye rather than assumed: run 06 has the Administration panel painted behind
the dialog and main's external-application rail contributing its Refresh control, neither of which run 05
had, and the dialog's own content is identical in both. The pre-flight and post-flight process snapshots
around the run are in the same transcript: another line's pytest leg (pid 23040) ran across the whole
window, free memory went 2,210 MB → 2,343 MB, and the witness still finished in 59.6 s with no failures, so
the pass was not bought with contention and no slow-response red was masked.

`9fbe495ae` then corrected three comments in this unit's own Administration client files that still named
migration step 53 after main took that slot. Comment-only, and proved as such: the rebuilt bundle is the
same 5,595,687 bytes and differs from the witnessed `35517a1c…` at **one byte** (`cmp -l` → offset 866208,
the digit inside `// A runtime without migration step 54 has no section cell`), and
`workspace-administration.test.ts` reports 142 tests / 142 passed / 0 failed on the fixed file.

## Re-proof after merging main a third time (merge 3, head `b902e66d1`)

`origin/main` moved three commits past `2491fb788` to `72547d648` — ADM-005 (Define Clickable Websites,
#2489 and its landing record #2490) and the `identify_project_risks` assistant tool (#2491). Merging it
produced `b902e66d1`, tree `37e1546e768109864976942d951e36d2ca8b25f4`, over merge-base `2491fb788`.

Two paths conflicted, both pure unions, resolved by `tools/resolve-merge3.mjs`, which asserts the marker
census (1/1/1 per file) and that each side's content actually survives: the
`apps/web/src/workspace-administration.test.ts` import list keeps both `parseSummarizePeriods` and
`parseSiteDecisions` in alphabetical order, and the acceptance ledger keeps this unit's TOOLS-005 row above
line 3's ADM-005 row. The other overlapping paths (`workspace-administration.ts`, `main.ts`,
`administration_application.py`, `project_lifecycle_routes.py`, `production_runtime.py`,
`preview/runtime.py`) auto-merged, and no file owned by another line was rewritten. Blob audit against the
merge base: 174 branch-side-only files and 36 main-side-only files, **0 lost on either side**, 5 shared
paths.

## Witness run 07, the merge-3 gates, and CI turning green (head `b902e66d1`)

Run 07 is the witness for the landing head: the same `apps/web/e2e/tools005-summary-periods-v26.mjs`, port
4297, its own disposable database `tools005-run7-20261216-123225.sqlite3`, preview pid 16292, health
`production=false read_only=false demo_data=true seed=cubi-preview-seed.v4 projects=5 activities=560`.

```
result: pass   scenarios 8/8   exceptions 0   consoleErrors 0   apiFailures 0
gitHead/testedCodeSha b902e66d14c05b04d463719273254cbc3e528a83
captured 2026-12-16T09:03:08.468Z   finished 2026-12-16T09:04:31.967Z
bundle  apps/web/dist/web/src/main.bundle.js 5,633,735 bytes sha256 b1322c8b… == the merge-3 build leg's
        recorded digest == the digest the preview served, so the witnessed bytes are the built bytes
sheet   apps/web/styles.css served digest c488e667… == the file on disk (match=yes)
window  2026-12-16T09:02:24.568Z .. 2026-12-16T09:04:37.866Z, tracked_changes_inside_this_window=none
stop    taskkill refused gracefully; pid 16292 left running, no /F escalation
```

Run 06's bundle was 5,595,687 bytes (`35517a1c…`); merge 3 added main's ADM-005 client surfaces plus this
unit's step-number comments, +38,048 bytes, which is the reason a seventh run was owed rather than a choice.

Images: the runner's own comparison line (`png_run06=10 … identical=1 differing=8`) is **wrong** and is
corrected in `run07-png-md5.txt`: it built its name→digest map from every line of `run06-png-md5.txt`,
including the summary lines that comparison itself had appended, so one png was matched against text. The
filtered instrument (`tools/tools005-run07-imagecmp.mjs`) gives **identical=2, differing=7**, and it
reproduces the recorded run05-vs-run06 figure (3/6) as its control. `tools/tools005-run07-pixdiff.py`
then says *where* the seven differ instead of asserting a cause — PIL difference, threshold 8, with both a
must-differ and a must-match control:

| Frame | Asserted DOM state | Pixel split |
|---|---|---|
| S1, S8 | identical | no pixel differs (byte-identical digests too) |
| S2 | `save_notice` changed | in-dialog 86,695 / outside 8,376 — the "Preferences saved." notice and its stamp |
| S3, S7 | identical | in-dialog 2,668 / outside 9,503 — the Administration panel behind the dialog and the right rail |
| S4 | identical | in-dialog 5,369 / outside 10,387 — same chrome |
| S5 | `sample` and `geometry` changed | in-dialog 11,080 / outside 12,282 |
| S6 (warning) | `save_notice` changed | bbox x=1168..1309 only — the warning column inside the dialog |
| S6 (rows) | identical | in-dialog 2,658 / outside 6,941 |

So the frames that carry a per-run value differ, the frames that carry none are byte-identical across a
merge that changed the shell, and where an image moved while its asserted state did not, the movement is in
chrome the witness makes no claim about. `lastCellText` is the per-run stamp itself:
`2026-12-16T08:14:36.033981Z` in run 06 against `2026-12-16T09:03:35.790847Z` in run 07, while
`revision_before=0` / `revision_after=1` in both.

## Gates measured on the third merged tree

Every transcript carries its own attribution block (`tools/tools005-merge3-bind.mjs`), bound to
`b902e66d1` / tree `37e1546e768109864976942d951e36d2ca8b25f4`.

| Leg | Result |
|---|---|
| generated artifacts (`tools005-merge3-checks.txt`) | 26 shortcut rows, 139 toolbar rows vs 139 verdicts, 974 Help topics; all `--check` exits 0 |
| `compile()` sweep (`tools005-merge3-compile-sweep.txt`) | 44 python files across both sides' deltas, 0 failures |
| client legs (`tools005-merge3-client-legs.txt`) | `tsc -p tsconfig.test.json` and `-p tsconfig.build.json` green; esbuild 5 entries; bundle `b1322c8b…`; preview-server 16/16; harness selectors 2/2 |
| client suite (`tools005-merge3-client-tests.txt`) | tests 2400, pass 2400, fail 0, skipped 0, todo 0 |
| python leg A, live DSN (`tools005-merge3-python.txt`) | 45 passed in 257.49 s — this unit's Postgres register, the step-55 migration witness, main's ADM-005 store |
| python leg B, no DSN | 89 passed, 29 skipped in 61.37 s; all 29 named: 26 `tests/integration/test_cubi_database_operationalization_postgres_live.py`, `test_migrations_ai_action_idempotency.py:251`, `test_migrations_identity_account_columns.py:270`, `test_migrations_summary_register.py:229` |
| python leg C, control | 21 passed, 4 skipped — the same files leg A runs live, so leg A's passes are the DSN's doing |
| attribution | `delta_in_window=0` for four legs; the client-suite leg's only in-window change was `ci/actions-census.json`, which that leg's inputs open 0 times and mention 0 times |

Merge 2's 866-second registry leg was deliberately not repeated: its files are a subset of leg B plus the
full suite chunks, and the substitution is recorded here rather than left implicit.

## CI on GitHub: the refusal lifted, and the checks are green

The account-wide Actions refusal recorded on AUTH-001 and TOOLS-003 ended during this unit's work. The four
runs PR #2486 opened on `b902e66d1` started 2026-12-16T08:48:33Z and every one completed **success**:
Client Typecheck 08:50:04Z, PostgreSQL Integration 08:50:13Z, ConstructionPM Web CI 08:52:56Z,
ConstructionPM CI 09:03:44Z. The eleven-poll watcher transcript is `gates/ci-watch-b902e66d1.log` and the
machine record is `ci/actions-runs-b902e66d1.json` (`all_completed=true`, `all_success=true`). The earlier
censuses (`ci/actions-census-e18930d0f.json`, and the control set where 19 of 24 runs still show zero-step
jobs) stay in the bundle as the history they measured; they are not the current state.

## Citation repair, machine-checked

`tools/tools005-citations-verify.mjs` re-reads every `path:line` this unit's evidence cites from the tree
that is actually checked out and exits 1 on a mismatch. On `b902e66d1` it first reported
`citations_checked=24 problems=22`: the drift was inherited from pre-merge trees. Corrected here —
`migrations.py` 1598→1600 and 1604→1606; `summarize_persistence.py` 352/:357 → 314 (function), 324
(docstring), 336 (per-mode DELETE), 286 (`bind_period_rows`); `summarize_postgres.py` 51 → 113 (class) and
438 (`summarize_register_status`); `p6_summarize_periods.py` 152 → 153; `administration_api.py` 210 and
1606-1621 → 77 (`global.edit_admin_preferences`), 214 (demanded on update), 1717 (the check);
`project_lifecycle_routes.py` 7605/:7613 → 7625 (GET), 7633 (PUT/PATCH), 7750 (the merged section), 924
(PROJECT_READ); `workspace-administration.ts` 4836-4855 → 5163-5214 with the legend at 5195 and the
tolerant read at 474; `main.ts` 7159 → 7099 (`onPreferencesSaved`) and 7470 (`renderAppPreservingDrafts`).
Current state: `citations_checked=37 problems=0`.
