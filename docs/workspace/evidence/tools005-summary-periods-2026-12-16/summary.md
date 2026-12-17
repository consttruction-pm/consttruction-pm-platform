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
  databases by migration step 56 (`src/construction_pm/deployment/migrations.py:1108`) and validated on
  write (`src/construction_pm/administration_persistence.py:686`).
* A run now rolls through the stored periods instead of a caller-supplied period key:
  `rollup_periods` buckets time-phased rows by mode, subject kind, interval and metric
  (`src/construction_pm/summarize.py:382-609`), replaces only the modes it rolled
  (`src/construction_pm/summarize_persistence.py:314`, whose per-mode DELETE is at `:336`), and reports
  what the financial dictionary could not cover as notes (`src/construction_pm/summarize.py:93-94,:437,:606`).
* Postgres parity: `PostgresProjectSummaryStore` (`src/construction_pm/summarize_postgres.py:113`) +
  `summarize_register_status` (`src/construction_pm/summarize_postgres.py:438`), mounted by migration step 57
  (`src/construction_pm/deployment/migrations.py:1696`) through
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


## Merge 6: a clean main move, and what a clean merge is allowed to inherit

Main moved once more while merge 5's legs ran: `59a3d1a29` changes a single
file, `docs/deploy/PRODUCTION_VERCEL.md`, `added=31 deleted=0`, and no `src`, `tests` or `apps` path
(`code_paths_touched=0`). It was taken as `git merge` produced it — `merge6_commit=afae6502f parents=429a8dcd6 59a3d1a29 subject=Merge origin/main (59a3d1a29) into tools/tools-005-summary-service: docs-only, no registry collision` — because the ownership
boundary says line 1's Enterprise units merge another line's deploy document rather than edit it.

This merge is measured from objects, not described. `git merge-tree --write-tree 429a8dcd6 59a3d1a29` made the
prediction before the merge existed, and the merge matched it exactly: `predicted_tree=9b4e0448e710…` and
`actual_tree=9b4e0448e710…` are the same OID, `predicted_conflicted_paths=0`,
`markers_in_tracked_files=0`. Where a merge needs hand-written resolution the produced tree differs from the
prediction by construction (merge 5 above); where it does not, tree equality is the proof that nothing was
hand-resolved. The changed file list against the pre-merge head is `docs/deploy/PRODUCTION_VERCEL.md`, and the code
sub-trees come through untouched: src=identical tests=identical apps=identical docs/qa=identical. The registry still reads `steps=57 contiguous=True`
(`tail=55:summarize-store-registers, 56:project-administration-summarize-periods, 57:project-summary-register`), and `apps/web/dist` still hashes `adc18fe2…` — `same_as_disk=yes` against
the merge-5 build leg.

That is why the remaining legs run once on this tree instead of being re-measured per main move.
`tools/tools005-carry-proof.mjs` over `372080f4f` → `afae6502f` says

```
paths=279 blocking=0 code_same=false client_identical=false verdict=CARRY_REFUSED
```

`verdict=CARRY_REFUSED` — refused, and refused for the same reason merge 5 was: the instrument compares against the head
the suite actually ran on (`372080f4f`), not against the merge. What merge 6 contributes to the record is the other
half of that comparison, visible in the same transcript: nothing this unit's legs execute moved between the merge and
the leg, so merge 6 costs a documentation re-read rather than a suite re-run. Merge 5's refusal was a code merge
moving the ground under a suite number; merge 6 moves one deploy document. The distinction is the instrument's, not
this paragraph's: the same script, the same inputs, the opposite reason, because `src` and `tests` and the client
contract are byte-identical here.

Above the leg's bound head `110585187` there are now 37 documentation paths and
`13` code paths; all 13 are main's — measured as
`git diff --name-only 110585187 b86751b0d -- src tests` and checked path-by-path against main's own
merge-7 delta, with `0` left over — so merge 7 (`b86751b0d`, next section) is the only thing that moved code
past this leg, and this unit added none of its own. The partitioned suite ran after that, on `15b2dbc6a`,
and closes `SUITE_FINISHED failed=0`; `src`, `tests`, `apps` and `tools` differ by
`0` paths between the suite head and this head, which is what lets one suite number gate both
this section and the landing tree.


## Merge 7: main brings code without taking a slot, and the witness survives it

Main moved 3 times while this unit wrote merge-5 and merge-6 evidence — `70f900421 c74a969f4 274d1f50c`
— and the third is the one that mattered: `70f900421` (PR #2500, `compare_contractor_bids` over the procurement
register) touches 9 `src` paths and 4 `tests` paths. It was taken as `b86751b0d` — first parent
`d7adc47a5`, second parent `70f900421`, subject `#2500 bid comparison, no registry slot claimed, zero
conflicted paths` — with `59a3d1a29` as the previous main tip, so nothing between merge 6 and this head is unmeasured.

The collision that consumed merges 4, 5 and 6 is absent, and that is a measurement rather than an impression:
`git diff --name-only 59a3d1a29 70f900421 -- src/construction_pm/deployment/migrations.py` returns
`0` paths, main's own registry at the merge's second parent still ends at
`summarize-store-registers` (`main_registry_end_at_merge_parent=[55]`), and the merged registry measures
`steps=57 contiguous=True`, `_validate_registry` returning all 57 entries
(`validate_registry_returns_all=True`), and
`tail=53:external-application-dictionary, 54:ai-coaching-session-store, 55:summarize-store-registers, 56:project-administration-summarize-periods, 57:project-summary-register`. The merge is also exactly its own prediction — `git merge-tree --write-tree --name-only d7adc47a5 70f900421` produced tree
`ac65ba94381fa45b411dab79c663e55cba8e5bff` with `predicted_conflicted_paths=0`, and the merge produced tree `ac65ba94381fa45b411dab79c663e55cba8e5bff` — the same
OID, quoted in full because a nine-character truncation of both sides would prove nothing — which is the
object-level statement that nothing here was hand-resolved, alongside `markers_in_tracked_files=0` and
added=18031 deleted=6 against the previous main. All
37 paths main changed survive (`main_paths_missing=0`); the only one whose text differs from
main's after the merge is `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`
(`paths_this_unit_edited_after_main=1`), where this unit's own capability row and delivery row sit beside
line 3's rows rather than replacing them.

Two gates then had to decide, and they decided in opposite directions.

The browser witness does not run again. `apps` hashes `b53bd7510ea9…` at both `d7adc47a5` and the merge,
the four sub-trees this unit's gates read being src=changed tests=changed apps=identical docs/qa=identical, so the merged tree serves the bytes run 09 already witnessed: `disk_bundle_sha256=adc18fe21089…`
at 5635316 bytes equals the merge-5 build leg (`same_as_disk=yes`) and the digest run 09 actually served
(`same_as_disk=yes`, cross-read from `gates/tools005-run09-serving.txt` as `adc18fe21089…`).
A rebuild on an unchanged `apps` tree would produce the same bundle and prove nothing new, so run 09 stays the witness
for the merged tree and the merge's cost is measured in python instead.

The suite does run again. `tools/tools005-carry-proof.mjs` over `372080f4f` → `b86751b0d` says

```
paths=372 blocking=0 code_same=false client_identical=false verdict=CARRY_REFUSED
```

`verdict=CARRY_REFUSED` with `code_or_test_paths_changed=54`: `src` and `tests` moved, which is precisely the
condition a suite number does not cross. So the merge's own legs were re-measured on the merged tree rather than
inherited — the migration families `78 passed, 45 skipped, 9591 deselected, 5 warnings in 58.45s` (`MIGRATIONS_LEG_EXIT=0`), main's new bid families
`145 passed in 41.56s` run beside them (`BID_LEG_EXIT=0`) so the merge is shown not to damage the code it brought, and the
whole-tree builtin-`compile()` sweep `compile_sweep files=1672 failures=0`. The full partitioned suite then ran on `15b2dbc6a`, which
sits above the merge by 0 code paths and 5 documentation paths
(b86751b0d → 15b2dbc6a), so one suite number covers both the merge and the tree that lands. The leg itself
binds to `b86751b0d` with `window_delta=none; the leg ran on exactly the bound tree`, meaning no tracked file changed while it ran.


## Witness run 09: the browser had to run again, and merge 7 made that run the last one

Run 09 exists because main's CB-37 fix (`eb71f9b38`, PR #2484) landed under this branch and changed the client this
unit serves. `gates/tools005-run09-serving.txt` binds the leg to `157e5f463` and records what the preview
returned: 5635316 bytes of `apps/web/dist/web/src/main.bundle.js` at `adc18fe21089…`, identical to the
file on disk and to the digest the merge-5 build leg wrote, and deliberately not run 08's
`370134c40a5b…` at 5633735 bytes — same file name, different bytes, which is why the browser ran
rather than carried. The styles sheet matches (`match=yes`).

Attempt A went red first: `WITNESS_EXIT=1` on `4065d3571`, 2 scenario(s) reached before the abort,
`S2` failing with `Error: ASSERTION_FAILED: click target not found: [data-administration-page] [data-admin-action="reload"]
    at assert…`. It is kept whole — `gates/tools005-run09-serving-attemptA-red.txt`,
`witness-report-run09-attemptA-red.json`, `run09-attemptA-red/`, `probes/preview-run9-attemptA.log` — and two things
about it are recorded rather than glossed. The served digest in attempt A's own transcript is
`adc18fe21089…`, the bytes attempt B later passed on, so the red belonged to the driver and not to the
bundle; and the repair, `f769332f4`, touches `apps/web/e2e/tools005-summary-periods-v26.mjs` and no product source, asserted here from
`git diff --name-only f769332f4^ f769332f4` rather than from the commit message.
`gates/tools005-run09-attemptA-rootcause.md` carries the mechanism: the harness settled a click while the remounted
window was still re-reading registers after its own save, and `settleAdministration` now waits on
`[data-admin-tab]` plus `[data-admin-preferences-meta]` and requires the printed revision to hold across six quiet
intervals, so a window stuck in its loading branch still goes red on a named condition.

Attempt B is the run that counts: `result=pass`, 8/8 scenarios,
exceptions=0, consoleErrors=0, apiFailures=0, captured 2026-12-16T19:56:39.577Z and finished 2026-12-16T19:58:54.051Z, on port 4303 because attempt A's preview still
holds 4299. It ran against a disposable database (`tools005-run9-attemptB-20261216-232551.sqlite3`) that the health endpoint itself names
(`health_db_is_this_attempts_file=yes`) with `production=false read_only=false`, so the isolation proof and
the witness are in the same transcript. The 9 screenshots and their digests are in `run09/` and
`run09-png-md5.txt`; against run 08 the comparison is corrected_run08_run09=png_run08=9 png_run09=9 identical=5 differing=4 only_in_run09=0 only_in_run08=0. That line is the check that the images differ where
the DOM differs and stay byte-identical where it does not — a witness whose screenshots never change is a witness that
never painted. The preview at pid 9788 was asked to stop gracefully and refused, so it is left running:
`preview_stopped=refused (pid 9788 left running, no /F escalation)`; this host forbids `/F`, and an orphaned local preview over a disposable SQLite
file is the honest cost of that rule.

Merge 7 makes this the last browser run for the landing tree, and that is a measurement rather than a convenience:
`apps tree IDENTICAL to d7adc47a5 (b53bd7510ea9a73cad158c97ed4b927e8fc4534e)`, so `b86751b0d` builds and serves the same `adc18fe21089…` run 09 witnessed, and the merge's
re-measurement is python-only. Had `apps` moved, a run 10 would be owed before this row could carry a witness at all.


## Merge 4: main took this unit's migration slot

`origin/main` moved twice while the partitioned suite ran. `e4fdeb522` landed
PR #2493 (*ai-coaching-session-store*) on migration step 54 — the step this unit's
`project-administration-summarize-periods` occupied — and `f30c00432`
(PR #2492, line 3's ledger reconciliation) landed behind it. Both were merged here as one commit: `merge_commit=b8d1060cd parents=2ae8526cf f30c00432 subject=Merge origin/main (f30c00432) into tools/tools-005-summary-service`.
The collision was predicted before it was performed: `git merge-tree --write-tree 2ae8526cf f30c00432` named
12 conflicted paths (`gates/tools005-merge4-predict-raw.txt` carries 11 `CONFLICT (content)`
lines against the PR #2493 tip; the twelfth path against the pair is line 3's acceptance-matrix row, which the raw
prediction against `e4fdeb522` did not see). Eleven python paths — `src/construction_pm/deployment/migrations.py`
and ten `tests/test_migrations_*.py` — were resolved by `tools/resolve-merge4.mjs`, which rewrites only the step
digits it is told about and refuses if an anchor appears other than exactly once; the matrix was resolved by
`tools/resolve-matrix-conflict.mjs` as a union, keeping line 3's five reconciliation entries above this unit's row.

Loss was measured rather than argued. All 60 paths changed by main since the merge base still exist
(`main_paths_missing=0`), and against main's own text this tree carries `added=202 deleted=60 files_with_deletions=12` — every deleted line
being a tally or a comment naming the old step numbers, except two assertions in main's
`tests/test_migrations_coaching_sessions.py` that described a registry ending at 54, corrected in `0529ba6fc`
as merge maintenance. `markers_in_tracked_files=0`. The merged registry reads `steps=56 contiguous=True`,
`tail=53:external-application-dictionary, 54:ai-coaching-session-store, 55:project-administration-summarize-periods, 56:project-summary-register`, with `  ai-coaching-session-store: count=1 at [54]`, `  project-administration-summarize-periods: count=1 at [55]`
and `  project-summary-register: count=1 at [56]`.

The suite that had been running could not be carried: `tools/tools005-carry-proof.mjs` measured

```
paths_changed=157 code_or_test_paths_changed=36 client_identical=false verdict=CARRY_REFUSED
```

for `372080f4f` → `b8d1060cd` — `verdict=CARRY_REFUSED`, which is the instrument saying a code merge is exactly the
condition a suite number does not cross. The run had reached 17 of 23 chunks when it was stopped
(`passed=6409 skipped=346 subtests=17 failed=0 results=6755`, `files_run=680 of 889` test files, 17..22 never started) and is archived with its own note under
`suite/aborted-premerge4-17of23/` rather than being finished onto a head that was about to move.

Everything the merge touches was therefore measured again on the merged tree:

| Leg | Result | Transcript |
|---|---|---|
| client legs | six exits 0: typecheck, `tsc` test + build, esbuild, preview-server tests, harness selectors; bundle `370134c4…` at 5633735 bytes | `gates/tools005-merge4-client-legs.txt` |
| client suite | tests 2400, pass 2400, fail 0 (the same count as merge 3 because no client test was added since — measured, not carried) | `gates/tools005-merge4-client-tests.txt` |
| compile sweep | exit 0 over 1480 python files in `src` and `tests` (a wider scope than merge 2's 44-file delta union) | `gates/tools005-merge4-compile-sweep.txt` |
| python leg A, live DSN | 161 passed in 788.32s (0:13:08), 0 skipped — the step-55/56 witnesses executed | `gates/tools005-merge4-python.txt` |
| python leg B, no DSN | 157 passed, 4 skipped in 685.34s (0:11:25); all four skips named — the same 161 tests as leg A, so the live coverage is the DSN's doing | `gates/tools005-merge4-python.txt` |
| generated artifacts | 26 shortcut rows, 139 Help rows, 139 verdicts, 974 Help topics, all `--check` exits 0 | `gates/tools005-merge4-checks.txt` |
| citations | `citations_checked=37 problems=0` | `gates/tools005-merge4-checks.txt` |
| witness | run 08: 8/8 scenarios, 0 exceptions, 0 console errors, 0 API failures | `gates/tools005-run08-serving.txt` |

`apps/web` is `af838b5628c9…` before the merge and `ce2c2d510b80…` after it, and the bundle rebuilt to
5633735 bytes with a different digest than merge 3's `b1322c8b…` — the same byte length, different
bytes. That is why the browser ran again instead of carrying: a witnessed bundle is only worth what the served
bundle equals. Run 08 served 5633735 bytes `370134c4…`, equal to the file on disk and to the
build leg, on a fresh disposable SQLite file whose name the health endpoint printed, so the preview could not be
the orphan attempt A had left on another port. corrected_run07_run08=png_run07=9 png_run08=9 identical=5 differing=4 only_in_run08=0 only_in_run07=0 against run 07's nine images. Attempt A went red in
scenario 2 on a `Reload` click the shared harness settles for 2.5 s while the page re-read nine registers after its
own save — kept as `gates/tools005-run08-serving-attemptA-red.txt` rather than hidden, because the tree had not
changed (`git diff -U0 b902e66d1 HEAD -- apps/web/src` moves no non-comment line) and the fix belongs to the
shared harness, which is not this unit's file to edit. Attempt B was refused by this unit's own new
health-database proof, which compared an unescaped path against the doubled backslashes JSON writes; that
instrument bug and its fix are recorded in `gates/tools005-run08-serving-attemptB-instrument-refusal.txt`.

## The suite on the final head

suite_preamble=2026-12-16T20:48:54Z files=898 chunk=40 chunks=23 chunk_file_sum=898 partition_cmp=0 dupes=0 head=15b2dbc6a44b48850aba79afdf8ba5c3d042c386
id_partition=2026-12-16T21:12:26Z ids_from_chunks=9674 ids_from_tree=9674 id_cmp=0 collect_bad_chunks=0 tree_collect_exit=0 argv_bytes_all=39619
suite_end=2026-12-16T22:28:27Z total_elapsed=4560s failed=0

| passed | skipped | failed | errors | xfailed | xpassed | chunks | reported | collected | wallclock |
|---|---|---|---|---|---|---|---|---|---|
| 9313 | 401 | 0 | 0 | 0 | 0 | 23 | 9714 | 9674 | 1h13m |

`SUITE_FINISHED failed=0`, on `15b2dbc6a` (`tree b3cc83483`). The chunks are an exact
partition — the file lists union to the repository's own list (`partition_cmp=0`, `dupes=0`) and the node ids collected
over the chunk lists are byte-identical to those collected over `tests/` (`id_cmp=0`) — so the total is a sum of a
partition, not a sum of overlapping sets.

Step digits in this section and in the matrix row: merge 4 shifted this unit's numbers by one, so every digit
earlier in the record names the step as it was numbered while that leg ran; the step *names* never changed, and
`tools/resolve-merge4.mjs --audit` prints the census that shows no stale digit survives.

## Merge 8: main moves the client, and the suite answers as a partition

`c11613fa8` took main's 51 paths (added=3926 deleted=56) over `de9f81e53`, from `70f900421` — 3 commits
main moved while this unit was writing evidence, the newest being `c8e4f76e0` (PR #2504). It is exactly its
prediction (`predicted_tree=actual_tree=d7520b5bd27a…`, `predicted_conflicted_paths=0`,
`main_paths_missing=0`, `markers_in_tracked_files=0`), it claims no registry slot
(`main_touched_migrations=0`, `steps=57 contiguous=True`), and the split of what it touched is the
whole story of this merge: `0` paths under `src/`, `0` under `tests/`, `11` under `apps/`
and `40` under `docs/`.

That distribution was not treated as a licence to skip work, and not treated as a reason to redo all of it either. It
was measured twice, once per language:

- Python: `src` hashes `bfde02ff04f0…` and `tests` `f3c3c52c4538…` on both sides of the merge,
  and `tools/tools005-python-carry-merge8.mjs` finds `0` of the live-DSN leg's 12 files naming a changed
  path, so the leg that cost 877 s and its 851 s twin are not re-run: `PYTHON_CARRY_VERDICT=CARRY_OK`. The same
  binary, planted with one of its own files, reports `1` carrier and returns `RE_RUN`, which
  is the control that stops a clean verdict from meaning nothing.
- Suite chunks: `tools/tools005-suite-carry-merge8.mjs` asks which of the 898 files in the 23-chunk partition can
  even *see* what main changed — full changed paths, changed `.py` basenames, and quoted `apps/` or `docs/` prefixes
  a fixture walks — over the delta measured against the merge's first parent (`merge_base=70f900421`,
  `changed_paths=51`). It finds `4` files (`tests/integration/test_stage_34_3_conformance.py`, `tests/integration/test_web_client_foundation_contract.py`, `tests/test_help_booklet_register.py`, `tests/test_help_quote_pairing.py`), sitting in
  `affected_chunks=3 [chunk-04, chunk-05, chunk-13]`, and carries `20` chunks / `778` files. Re-run: `CHUNK_RERUN_TALLY=1048 passed, 124 skipped, 0 failed, 0 errors`
  (`chunk-04_exit=0 chunk-05_exit=0 chunk-13_exit=0`, 564.69 s of wall clock), unioned with the carried twenty by
  `tools005-suite-carry-union.mjs`, which refuses unless the chunk lists are byte-identical, the two sets are disjoint
  and complete, and both trees hash the same: `SUITE_ON_MERGE8=9313 passed, 401 skipped, 0 failed, 0 errors, 0 xfailed, 0 xpassed, 17 subtests`; `partition=carried=20 rerun=3 union=23 chunk_file_lists_identical=yes src_identical=true tests_identical=true reported_eq_expected=true` → `CARRY_UNION_VERDICT=merge8_suite_carries`. Its planted-path
  control widens the scan to `6` carriers and `5` chunks
  (`gates/tools005-merge8-suite-carry-control.txt`).

Two refusals belong in this section because they are the honest record of how the numbers were arrived at, and a third
because it was against the instrument itself. The chunk
scan's first attempt reported `SUITE_CARRY=ALL_CHUNKS` for the wrong reason: it computed
`merge-base(HEAD, origin/main)` *after* the merge, so main was already an ancestor of HEAD and the instrument diffed
`c8e4f76e0` against itself — `merge_base=c8e4f76e0 main_tip=c8e4f76e0 changed_paths=0`. The repaired version bases the delta on the merge's first parent and
refuses outright on an empty delta; the superseded output is kept as
`gates/tools005-merge8-suite-carry.attempt1-vacuous.txt` with a note rather than deleted. The citations leg also went
red, and correctly: main's monitor-thresholds commits added client code above two pinned `apps/web/src/main.ts`
lines, so `onPreferencesSaved` moved 7068 → 7190 and the `renderAppPreservingDrafts` call site 7439 → 7561, both
re-pinned from the verifier's own printed occurrences (`citations_checked=41 problems=4` → `citations_checked=41 problems=0`, both in
`gates/tools005-merge8-checks.txt`), while the historical sentences elsewhere in this bundle keep the digits they were
written with.

The union instrument then refused its own partition, and was wrong twice over: it compared the 23-chunk tally against
the bare node-id census instead of the census plus the 40 module-level skips the suite's sum record already
reconciles, and it exited 0 while printing `refused (partition or identity broke)`, which is how the leg came to
record `union_exit=0` under a red verdict. Both are fixed in `tools/tools005-suite-carry-union.mjs`, the superseded
tail is kept verbatim in `gates/tools005-merge8-chunks.attempt1-union-exit0-defect.txt`, and the exit-code half is
held by `tools/tools005-suite-carry-union-controls.mjs`: a swapped path in one re-run list gives
`control=listswap exit=65` and a planted `2 failed` tally over byte-identical lists gives
`control=redtally exit=1` (`refused (chunk chunk-04 is not the same list that carried)` / `refused (nonzero failed)`,
`gates/tools005-merge8-chunks-controls.txt`). The corrected arithmetic closes on the quantity that was always meant
to be compared: `reported_total=9714 collected_total=9674 module_skip_files=40 expected_total=9714 identity=yes`, and each re-run chunk reproduces its pre-merge counts exactly
(`count_compare chunk-04: before=40p/93s rerun=40p/93s same=yes` / `count_compare chunk-05: before=310p/29s rerun=310p/29s same=yes` / `count_compare chunk-13: before=698p/2s rerun=698p/2s same=yes`) — three chunks re-measured, twenty carried on identity, none of them assumed.

The client, by contrast, was owed everything. `apps` moved from `b53bd7510ea9…` to
`49dbeda15af9…` (`apps_files=11 added=2003 deleted=21` in the merge's own diff), so the six legs ran again on `c11613fa8` —
`0 0 0 0 0 0` — the rebuild hashed `5656653` bytes of `2d67edbaa5ed…` against run 09's
`5635316` bytes of `adc18fe21089…`, and the leg printed `WITNESS_DECISION=run10_owed`. The client
suite is `2426` tests / `2426` passed / `0` failed over `201` files where `200`
sat below it before the merge, because main added `workspace-monitor-thresholds.test.ts`; the denominator moved, so it
was re-counted rather than quoted from the last run.

Witness run 10 then served those bytes: `gates/tools005-run10-serving.txt` on `46be9d007`, port 4304,
`2d67edbaa5ed…` equal to the merge-8 build leg and to the file on disk, with the preflight's static check
(`preflight_verdict=clear`, `gates/tools005-run10-preflight.txt`) taken *before* the window so a selector
nobody renders could not burn it. Its ledger line reads `pass, 8/8 scenarios, 0 exceptions, 0 console errors, 0 API failures`, against run 09 the images give
`corrected_run09_run10=png_run09=9 png_run10=9 identical=3 differing=6 only_in_run10=0 only_in_run09=0`, and the window is attributed as `window_delta=none; the leg ran on exactly the bound tree`. Because `src`, `tests` and `apps` hash identically
between `c11613fa8` and the head this document is committed on (0 code paths between them), the tree
this PR lands is the tree the browser painted, and the runs stay a chain rather than a stack of substitutes:
runs 01-10, the first two archived as red and every green run tied to the build leg of its own merge.


## Merge 9: main moves the python, and the client answers with the bytes it already served

`d26ac06d3` took main's 17 paths (`added=3899 deleted=28`) over `5ab4d5891`, from `c8e4f76e0` — 3 commits main moved
while this unit was writing evidence (903894718 docs(ai-assistant): the coordinate_team_tasks delivery record, and the priority pointer it closes (#2508)|a0a7e6445 feat(ai-assistant): coordinate_team_tasks over the Enterprise task register (#2507)|fb920a7ae docs(CB-43): the Store Period Performance row, rewritten from Help's own page (#2506)). It is exactly its own prediction
(`predicted_tree=actual_tree=c756fee50…`, `predicted_conflicted_paths=0`), nothing was dropped
(`main_paths_missing=0`, `markers_in_tracked_files=0`), it claims no registry slot
(`main_touched_migrations=0`, `steps=57 contiguous=True` with this unit still holding
`summarize-store-registers=[55]`, `project-administration-summarize-periods=[56]`,
`project-summary-register=[57]`), and of the 17 paths 7 are `src`, 3 are `tests`,
7 are `docs`, 0 are `apps` and 0 are `.ts`/`.tsx`.

That distribution is merge 8 inverted, and it was measured in both directions rather than read as a licence. The client
is the half that carries: `apps` hashes `49dbeda15` on both sides of the merge, the six legs on this tree all exit 0,
and the rebuild produces 5,656,653 bytes of `2d67edbaa…` — not a carried claim but the same
digest witness run 10 served (5,656,653 bytes), which is what the leg prints as
`WITNESS_DECISION=run10_carries`. The comparison is held to be capable of saying no: the leg mutates one hex character of its
own digest and reports `identity_control: mutated_digest_match=refused_as_expected`, and `same_as_run09_served=no` against `same_as_merge8_build=yes` keeps the
chain honest about which window served which bytes. No run 11 is owed, and no run 11 was invented to look thorough.
The client suite was recounted here anyway — 2426 tests / 2426 passed / 0 failed over 201 files (the same
201 files as below the merge, since main added no `.test.ts`) — so the number in this record is stamped on the
landing tree rather than inherited.

Python is the half that cannot carry, and the refusal is measured. `src` moves `bfde02ff0… -> e3a387599…` and
`tests` `f3c3c52c4… -> f711e1a75…`; main adds 5 paths, of which 2 are test files that
are not in the 898-file partition at all (`partition_growth=from_898_to_900 delta=2 (main's two added test files)`, joining `tests/test_ai_action_team_tools.py` and `tests/test_team_coordination.py`). The mention-based scanner
that justified merge 8's twenty carried chunks is run for the record and reports `17` carriers in
`[chunk-00, chunk-10, chunk-11, chunk-12, chunk-13, chunk-14, chunk-20, chunk-21]` — which is precisely the number this merge must not trust, because that scanner reads test
*text* and `construction_pm.team_coordination` reaches a test through an `import`, not through a string. Counting the
imports instead gives `113` of the 900 test files touching a changed module directly, and the module-level split is in
`gates/tools005-merge9-checks.txt` (importers_of_ai_action_tool_registry_in_tests=17, importers_of_team_coordination_in_tests=2, importers_of_ai_action_team_tools_in_tests=2 …). So the python half is re-run whole:
`tools/tools005-carry-proof.mjs` over `c8e4f76e0` -> `d26ac06d3` reads `paths=78 blocking=0 code_same=false client_identical=true verdict=CARRY_REFUSED`, refused on 10 code/test paths out
of 78.

The live-DSN legs ran on this tree (`gates/tools005-merge9-python.txt`), 14 files: leg A `450 passed in 662.04s (0:11:02)` with
`LEG_A_EXIT=0`, leg B — the same command with no DSN — `443 passed, 7 skipped in 701.63s (0:11:41)` with `LEG_B_EXIT=0`, which is the control that
makes leg A's passes mean the rows were really executed. The port is host state, so it was probed rather than copied:
the first attempt found nothing listening (`none` in `gates/tools005-merge9-python.attempt1-cluster-down.txt`) and the
instrument refused at exit 64 instead of reporting a green it had not measured; the re-run started this line's own
postmaster over `Documents/cubi-ci-tools/pgdata` and records `cluster_probe=5432 answers as the cubi_e2e_test role this line created` with `postgresql://cubi_e2e_test@127.0.0.1:5432/cubi_e2e_test`, never line 3's cluster on 5433.

The suite is a fresh partition, not a reuse of the merge-8 one: 900 files in 23 chunks of 40
(`partition_cmp=0`, `dupes=0`), and the node-id census proves the two collection paths still name the same set —
`id_partition=2026-12-17T04:17:54Z ids_from_chunks=9798 ids_from_tree=9798 id_cmp=0 collect_bad_chunks=0 tree_collect_exit=0 merge8_collected_total=9674 id_delta=124`. Its ledger reads `SUITE_SUM_VERDICT=partition_ok collected=9798 module_skips=40 executed=9838` over 23 chunks: 9437 passed, 401 skipped, 0 failed,
0 errors, 0 xfailed, 0 xpassed, 17 subtests, in `suite_end=2026-12-17T05:39:54Z total_elapsed=4920s failed=0`. The arithmetic
that makes the sum usable is the one the instrument reconciles rather than the one a reader would guess: collected
9798 node ids + 40 module-level-skip files = expected 9838 = executed
9838 (`sum_exit=0`). The 401 skips are then
closed by reason, the way merge 8's were: 40 module placeholders (39 dsn-gated, 1 importorskip:pmcontrols),
305 item-level skips in the 17 chunks whose static fit reaches residual zero, and 56 named by a `-rs`
re-run of 20 mechanism-carrying files in chunk-09 chunk-13 chunk-14 chunk-19 chunk-20 chunk-21 chunks
(`gates/tools005-merge9-skip-attribution.txt`, `193 passed, 56 skipped, 7 warnings in 82.66s (0:01:22)`); `371 + 29 + 0 + 1 = 401`, and
`tools/tools005-merge9-skip-close.py` refuses to write the block unless those three quantities add up.

The documentation gates hold on the merged tree, which matters because merge 9 is the one that touched the generated
parity artifacts: main regenerated `help-toolbar-parity.tsv` and edited `toolbar-verdicts.tsv`, and the three `--check`
legs still agree with their sources (`26`, `toolbar parity matches the register: 139 Help rows, 139 verdicts`, `974`; shortcut_check_exit=0 toolbar_check_exit=0 matrix_check_exit=0). Citations needed no repair
this time — `citations_checked=41 problems=0`, because nothing under `apps/` moved to shove the pinned lines — and neither did the step prose
(`step_prose_audit files=1580 labels=7 registry_steps=57 stale=0`, `PROSE_SELFTEST_EXIT=0`, `0`).

GitHub, measured rather than remembered: `5ab4d5891` — the pushed head that carries run 10 — closes at
watcher end: WATCH_DONE all_completed=true head=5ab4d5891 with 4 runs, 9 jobs, 94 steps and
`all_success=true` (`ci/actions-runs-5ab4d5891.json`), and its Vercel row is
`success` deployment status success at 2026-12-17T02:39:35Z (`success`, Deployment has completed).

## Merge 10 and the landing head

Merge 10 (`e224d6eca`) is the first move under this branch that carries no code. Main's `a361b145c` — line 5's
CB-44 register-coordinate repair — took 5 paths, all of them under
`docs/qa/tools/v26-help-parity-audit/`, and 0 of them is
shared with the 721 paths this branch changed at merge 10's tip `e224d6eca` (the tip that landed carries `736`, the extra 15 all under `docs/`). The merge is exactly its prediction
(`tree_equality=yes`, merge tree `4e2b574272d1…` against
`git merge-tree --write-tree` `4e2b574272d1…`), and `src`, `tests` and `apps` hash identical across it
(`yes` / `yes` / `yes`), which is the reason merge 9's union and witness
run 10 describe the tree that lands. That argument was still executed: `tests/p6/test_public_page_proof_parity.py`, the one file in the suite that reads the
generated tables main repairs, reports `12 passed in 0.76s` at `parity_exit=0`, and
the two files that read this unit's matrix rows report `51 passed in 2.78s` at `matrix_exit=0`.

The matrix rows were then patched by `tools/patch-tools005-matrix-final.mjs` (the copy that ships in this bundle), which reads every figure above from its
transcript and refuses without
`gates/tools005-ci-final-head.txt`. Row 115 renders 6 columns and the delivery row
4, matching their own headers with escaped pipes counted as text, and the patched file survives its readers:
`63 passed in 4.15s` at `pytest_exit=0` over
`tests/p6/test_public_page_proof_parity.py tests/test_tracking_layout_model.py tests/test_tracking_layout_store.py` (`gates/tools005-matrix-patch-witness.txt`).

Remote records, both read from the archive rather than recalled: checks graded `bb702fb6c` at
`2026-12-17T06:05:18.419Z` — 4 runs, 9 jobs, 94 steps, `all_success=true`,
all four cited gate names present — and `5` paths sit between that head and `e224d6eca`,
`0 of them outside docs/`. Vercel on the same OID:
`success`, Deployment has completed at 2026-12-17T05:48:05Z (https://vercel.com/hasan-28ad/cubi-web-preview/7WKvwtmTAxei3nuQ87Wieq51fg7Q); that is a preview deployment attached to a pushed commit, not
production, and the row's acceptance still waits on an owner-side witness. Main's own tip `a361b145c` is the control on the old container-pull
refusal: 3 runs, all_completed=true, all_success=true, 76 steps, with the two names
it did not trigger disclosed rather than counted as red (`ConstructionPM Web CI, PostgreSQL Integration`).

Landing proceeds by squash from the GitHub side only — no local merge, no push to `main`, no force — from the head that carries this section.
`gates/tools005-ci-final-head.txt` measures `delta_non_docs_paths=0` between the graded `bb702fb6c` and that head, so the checks still speak for this code. It is
proved afterwards by `tools/tools005-land-proof.mjs`: landed tree equal to the `git merge-tree` prediction at the pre-merge main, per-file blob identity against this tree, and a
planted-mismatch control so the equality cannot be vacuous. The tip's own sha and its checks are recorded by the landing pass in `gates/tools005-landing-head.txt`,
because a commit cannot name itself.

## Landing

PR #2486 merged by squash from the GitHub side on `10936dc0b` over main `a361b145c`;
no local merge, no push to `main`, no force. The commit has one parent (`squash_is_squash_single_parent=true`),
its tree equals the `git merge-tree --write-tree` prediction for `a361b145c` × the graded tip
(`squash_tree_equals_merge_tree_prediction=true`), and it is an ancestor of `origin/main` (`10936dc0b` now).
Record: `gates/tools005-landing-head.txt`.

The merged head is `4a55965b2` — the same commit the checks graded green,
not a later docs commit: 4 runs, 9 jobs, 94 steps, `all_success=true`, all four cited
workflow names present (`ConstructionPM CI, ConstructionPM Web CI, Client Typecheck, PostgreSQL Integration`), archived in `ci/actions-runs-4a55965b2.json`.
Vercel on that OID: `success` (success at 2026-12-17T06:35:50Z) — a preview deployment attached to a pushed commit, not production, and not
read as this row's acceptance witness.

Between the CI-graded head `bb702fb6c` and that tip, `gates/tools005-ci-final-head-landing.txt` measures
`23` paths, `0` of them outside `docs/`, and `src`, `tests` and `apps` resolve to identical
tree objects. That is why merge 9's suite union and witness run 10 speak for the landed code: the earlier
pointer `gates/tools005-ci-final-head.txt` counts the same delta at merge 10's own tip (`5` paths,
`5` of them under `docs/`, `721` branch paths there), while the tip that landed carries
`736` branch paths because this bundle's own docs commit added instruments and transcripts under `docs/`.

Post-landing proof, in `land-proof.json`: the squash moved `736` files against
`a361b145c` for a branch delta of `736`, with `set_equality=true`
(`landed_not_in_branch=0`, `branch_not_landed=0`),
`736` of those blobs identical to the blobs the gates ran against, and
`blob_differing=0`. The same verifier pointed at `4a55965b2~1`
(the commit under this tip) returns `set_equality=false` and
`blob_identical=718`, i.e. `control_rejected_as_expected`, so the real run's
`true` values are measured rather than vacuous. Landing touched `736` files above
`a361b145c`, `38` of them outside `docs/`.

Size of the landing, agreed by two independent readers: GitHub's own PR record says
`182013 added / 153 deleted across 736 files`, and
`git diff --shortstat a361b145c..10936dc0b` says the same. The paginated per-file
`/pulls/files` rows sum to only `135762` additions because GitHub stops emitting
patches past its diff budget (`187` of `736` rows report
`additions=0`); `gates/tools005-land-gap-attrib.txt` attributes that gap file by file. The path and blob census
above does not depend on those counts.

TOOLS-005 lands as **WIRED_WRITE**, not VERIFIED: the summarization periods are wired, exercised by the
client witness and green in CI, and the matrix row's acceptance still waits on an owner-side production witness.
The Help reference blob is untouched by this unit.

This section, and the records it names, are shipped by the landing-record commit on a docs branch: pushing to
`main` directly is not permitted, so the bundle grows through its own PR.

## Landing record ships as PR #2512

The landing records above cannot ride on dba5b49e8's own PR because #2486 was already closed by the
squash, so they ship as a docs-only PR of their own: 31 paths, +2310/-3, all under `docs/` (the classifier counts 0 non-docs paths in the same diff; GitHub's own file counter had not finished computing when this line was generated).

Checks on dba5b49e8: `Client Typecheck` success (attempt 1), `ConstructionPM CI` success (attempt 1) — 7 jobs, 66 steps, `all_completed=true`, `all_success=true` (`ci/actions-runs-dba5b49e8-probe.json`).

Two of this unit's four workflows opened no run for this head, and the reason is read off the workflow files rather than guessed (`ci/actions-check-scope-dba5b49e8.json`): `ConstructionPM Web CI` — pull_request declares 2 path patterns; 0 of this head's 31 changed paths match; `PostgreSQL Integration` — pull_request declares 102 path patterns; 0 of this head's 31 changed paths match.
The same classifier predicts all four for the landing head `4a55965b2` and GitHub ran all four there (`ci/actions-check-scope-4a55965b2.json`), so the empty set above is not a vacuous pass.

The two repo-wide Vercel contexts (`consttruction-pm-platform-web`, `consttruction-pm-platform-public`) do not appear on this head at all (its only commit status is `Vercel – cubi-web-preview`). Where they do appear they are red everywhere: 17 of 17 recent PR heads that carry them, green on 0, including docs-only branches, with 0 deployment objects behind the head the census queried (`ci/vercel-env-context-census.json`) — a refused build, not a verdict on any commit. `mergeable_state` here is `clean`, and no code was changed for those two rows.

## Final head of the record branch (measured on 3b90ab349)

This section is added by the child of `3b90ab349`, and every figure below is measured on `3b90ab349` — the head PR #2512 had when they were taken.
A commit cannot carry a CI measurement of itself, so `3b90ab349`'s records live in its child and the child's own colour is published on GitHub instead:
in the PR body (regenerated by `tools/tools005-fix-pr-body-2512.mjs` from the child head's records) and in the landing-proof comment that quotes the squash commit. That is the end of the chain, not a gap in it.

On `3b90ab349`: 41 changed paths, of which 0 are outside `docs/`; GitHub's own counters for the PR at that head read +3238/-3.
Actions: `Client Typecheck` success (attempt 1), `ConstructionPM CI` success (attempt 1) — 7 jobs, 66 steps, `all_completed=true`, `all_success=true`, and 8 check runs all completed without failure (`ci/actions-runs-3b90ab349-probe.json`, `gates/tools005-docs-pr-checks-3b90ab349.txt`; the watcher log `gates/ci-watch-2512b.log` reached `WATCH_DONE` for this head at poll 15 after 6 polls lost to transient `gh` TLS handshake failures).
No run for 2 of the unit's four workflows, read from their own `on:` blocks (`ci/actions-check-scope-3b90ab349.json`): `ConstructionPM Web CI` — pull_request declares 2 path patterns; 0 of this head's 41 changed paths match; `PostgreSQL Integration` — pull_request declares 102 path patterns; 0 of this head's 41 changed paths match.
Vercel on `3b90ab349`: the combined commit status is `success`, the only Vercel row here is `Vercel – cubi-web-preview` = success, and the two repo-wide contexts do not appear on this head at all; they stay a red-on-every-carrying-head environment condition measured in `ci/vercel-env-context-census.json`, and no code was changed for them. `mergeable_state=clean`.

## Ledger witness citation corrected from the reports

The four TOOLS-005 rows that landed with #2486 cited the witness as "8/8 green on head 84198e7c9, runs 2 and 4". That
understated what the bundle holds, so `tools/tools005-fix-witness-citation.mjs` rewrote the citation from the reports
themselves and the numbers it printed are the numbers now in the ledger: **8 green reports** (runs 2, 4, 5, 6, 7, 8, 9,
10), each 8/8 scenarios, on **7 distinct branch heads**, each against its own disposable SQLite file (**8 distinct
database paths**, checked for collision rather than assumed), plus **2 aborted attempt-A reports kept as reds**. The
last green run is 10 on head `46be9d007`; **all 11 paths those rows cite** are the same blob there as on landed main
`10936dc0b` (`git rev-parse <rev>:<path>` per file), while **10 unrelated `src`/`tests` paths** differ only because
main gained other units in between — the script refuses if any unit path is among those moved.

`docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` and the generated `help-coverage-matrix.tsv` were
regenerated with `build-help-coverage-matrix.mjs` (which reports `coverage ledger matches its inputs: 974 Help topics`)
and `build-toolbar-parity.mjs --check` still reports `139 Help rows, 139 verdicts`. The stale head is gone from both
ledgers (0 mentions); the one remaining mention is in
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` line 147, where it is a dated record of
what the merge happened against, not a witness claim, so it was left alone.

## Final head of the record branch (measured on b03a3d007)

This section is added by the child of `b03a3d007`, and every figure below is measured on `b03a3d007` — the head PR #2512 had when they were taken.
A commit cannot carry a CI measurement of itself, so `b03a3d007`'s records live in its child and the child's own colour is published on GitHub instead:
in the PR body (regenerated by `tools/tools005-fix-pr-body-2512.mjs` from the child head's records) and in the landing-proof comment that quotes the squash commit. That is the end of the chain, not a gap in it.

On `b03a3d007`: 47 changed paths, of which 0 are outside `docs/`; GitHub's own counters for the PR at that head read +3634/-3.
Actions: `Client Typecheck` success (attempt 1), `ConstructionPM CI` success (attempt 1) — 7 jobs, 66 steps, `all_completed=true`, `all_success=true`, and 8 check runs all completed without failure (`ci/actions-runs-b03a3d007-probe.json`, `gates/tools005-docs-pr-checks-b03a3d007.txt`; the watcher `gates/ci-watch-2512c.log` never reached `WATCH_DONE` for it and ended in `WATCH_REFUSED`: 8 of its polls died on transient `gh` TLS handshake resets — an instrument defect, not a colour on GitHub — so `tools005-ci-record-any.mjs` now retries the API call and the census above is a direct re-run through it).
No run for 2 of the unit's four workflows, read from their own `on:` blocks (`ci/actions-check-scope-b03a3d007.json`): `ConstructionPM Web CI` — pull_request declares 2 path patterns; 0 of this head's 47 changed paths match; `PostgreSQL Integration` — pull_request declares 102 path patterns; 0 of this head's 47 changed paths match.
Vercel on `b03a3d007`: the combined commit status is `success`, the only Vercel row here is `Vercel – cubi-web-preview` = success, and the two repo-wide contexts do not appear on this head at all; they stay a red-on-every-carrying-head environment condition measured in `ci/vercel-env-context-census.json`, and no code was changed for them. `mergeable_state=clean`.

## Post-landing record (published on GitHub)

PR #2512 merged by squash as `92ad02a03` over parent `fd23c4890` with landed tree `ca17d5f77ce4`, equal to the pre-merge `git merge-tree` prediction `ca17d5f77ce4`. 55 paths landed against 55 branch paths, 54 of 55 blobs byte-identical to the graded tree, and the single differing blob is the file the other line also edits; its `+4017/-13` diffstat is GitHub's own record for the PR.

The graded head is `1f05c0cb2`: 2 Actions runs (Client Typecheck, ConstructionPM CI), 7 jobs, 66 steps, `all_completed=true`, `all_success=true`, watched to `WATCH_DONE` at poll 15 with 0 polls lost (`gates/ci-watch-2512d.log`). 2 of the unit's four workflows open no run for a docs-only diff, classified from their own `on:` blocks.

Published artefacts, re-read from GitHub for this section:

- The landing proof and the full probe record for `1f05c0cb2` are in https://github.com/consttruction-pm/consttruction-pm-platform/pull/2512#issuecomment-7803479549 (comment id `7803479549`), together with the scope classification and the negative control.
- PR #2512's body carries the `## Landed` section (`merged=true`, `merge_commit_sha=92ad02a03`).
- PR #2486's landing comment was corrected from the stale `#2511` pointer to this squash; the server copy now names `92ad02a03`.

Final cross-check (`tools/tools005-final-crosscheck.mjs`, run for this section and green):

- `origin/main` is `c4d97fd1d`, 1 commit(s) past the squash, and it carries it; the squash has 1 parent.
- 55 landed paths, 0 outside `docs/`, and 0 of them altered on main since the merge — the evidence is still byte-identical where it landed.
- 150 backticked tokens in the bundle's own summary and in the TOOLS-005 ledger rows: 140 resolve on main, 10 are prose mentions (basenames, branch names, local build paths), 0 broken evidence pointers.
- Help reference blob `45e98cc3780c` unchanged since the unit started: `true`. The unit moved no Help blob and no `src`, `tests` or `apps` blob.
- Ledger: 5 TOOLS-005 rows in `help-topic-verdicts.tsv` all reading `PARTIAL` (the Help-topic verdict vocabulary), and 1 status-change row in the acceptance matrix reading `NOT_AUDITED -> WIRED_WRITE` — the audit-status vocabulary lives there, so TOOLS-005 is WIRED_WRITE, not VERIFIED.
- Parallel-line integrity: 75 lines the other line added to the shared matrix all survive (`0` lost), and this unit's own 2/2 rows survive on main.
- The check needed 0 git retries on this run. An earlier version of this instrument answered `unknown revision or path not in the working tree` for the squash commit, and the first fix raised the retry budget on the theory that another line was repacking the shared object store; the real cause was a sha constant typed with one character dropped (39 hex, not 40), which produces exactly that message. The tool now checks every constant by shape and for presence before any range is built from it. A shared-worktree ref race is a separate real hazard — `refs/remotes/origin/*` live in the common git dir, so another line's in-flight fetch can rewind this clone's tracking ref — but it is not what happened here.

Two instrument defects were found after the merge and are fixed in this bundle, and one citation error in the published comment was corrected on the server:

- `tools/tools005-fix-2486-comment.mjs` gated on `pulls/2512 .state == "merged"`. GitHub reports a squash-merged PR as `state=closed` with `merged=true`, so the tool refused a landing that had happened. It now gates on `merged` + `merged_at` + `merge_commit_sha`; re-running it today stops at the anchor control (`anchor found 0 times`) because the server text is already corrected, which is the intended refusal. The copy that produced the published edit ships as `tools/tools005-fix-2486-comment-merged.mjs`.
- `tools/tools005-fix-witness-citation.mjs` could not be re-run after its own `--apply`, because the applied anchors are gone by design. It now has `--count-only`, which prints the measured series and stops before the anchor stage; on this tree it reports `green_reports=8 runs=2/4/5/6/7/8/9/10 distinct_heads=7 distinct_dbs=8 red_reports=2 unit_paths_identical=11/11 unrelated_moved=10`, the same figures the landed citation carries.
- A citation error in the published comment, found by the cross-check and corrected on the server rather than hidden: the comment first named `land-proof.json`, which is #2486's record (`pr=2486`, `squash=10936dc0b`, 736 paths), while its table quoted #2512's record. The heading now names `land-proof-2512.json`, shipped in this bundle, and the comment carries that record as JSON.

### Published artefacts recorded in this bundle

| file | size | sha256 (16) | server equality |
| --- | --- | --- | --- |
| `published/pr-2486-landing-comment.md` | 4296 bytes | `809ad9c8072afefd` | identical to the server copy at read time |
| `published/pr-2512-body.md` | 7896 bytes | `b0d268f2cd776b2d` | identical to the server copy at read time |
| `published/pr-2512-landing-comment.md` | 10807 bytes | `985c25adabed3955` | identical to the server copy at read time |

Each hash was recomputed here and compared against a fresh `gh api` fetch of the same artefact; the tool refuses if any byte differs, so this index is a check and not a transcription.

## Final head of the record branch (measured on 4441ad158)

This section is added by the child of `4441ad158`, and every figure below is measured on `4441ad158` — the head PR #2518 had when they were taken.
A commit cannot carry a CI measurement of itself, so `4441ad158`'s records live in its child and the child's own colour is published on GitHub instead:
in its PR body and in the landing-proof comment that quotes the squash commit — the child-head variants of `tools/tools005-pr-body-landed.mjs` and `tools/tools005-post-landing-comment.mjs` do that here. That is the end of the chain, not a gap in it.

On `4441ad158`: 21 changed paths, of which 0 are outside `docs/`; GitHub's own counters for the PR at that head read +1638/-3.
Actions: `Client Typecheck` success (attempt 1), `ConstructionPM CI` success (attempt 1) — 7 jobs, 66 steps, `all_completed=true`, `all_success=true`, and 8 check runs all completed without failure (`ci/actions-runs-4441ad158-probe.json`, `gates/tools005-docs-pr-checks-4441ad158.txt`; the watcher `gates/ci-watch-2518.log` never reached `WATCH_DONE` for it and ended in `WATCH_REFUSED`: 8 of its polls died on transient `gh` TLS handshake resets — an instrument defect, not a colour on GitHub — so `tools005-ci-record-any.mjs` now retries the API call and the census above is a direct re-run through it).
No run for 2 of the unit's four workflows, read from their own `on:` blocks (`ci/actions-check-scope-4441ad158.json`): `ConstructionPM Web CI` — pull_request declares 2 path patterns; 0 of this head's 21 changed paths match; `PostgreSQL Integration` — pull_request declares 102 path patterns; 0 of this head's 21 changed paths match.
Vercel on `4441ad158`: the combined commit status is `failure`, the only Vercel row here is `Vercel – cubi-web-preview` = success, and the two repo-wide contexts appear as consttruction-pm-platform-web=failure, consttruction-pm-platform-public=failure; they stay a red-on-every-carrying-head environment condition measured in `ci/vercel-env-context-census.json`, and no code was changed for them. `mergeable_state=unstable`.
