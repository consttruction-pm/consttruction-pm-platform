# Park state — ADM-004p re-booking, 2026-12-26 ~12:05 UTC

**Parked and pushed as `e8fa5ee849a1d6c5fccb166cfabcd6d60d83187f`** (`git rev-parse HEAD` equals
`origin/enterprise/adm-004p-global-activity-codes`; working tree clean; no local process left running). The park
commits are `4a3e45f6d` (instruments + this note) and `e8fa5ee84` (the walk-delta wording). They sit **after** the
witnessed head `c1818b92d`, so the instrument's post-walk census now reads "three paths, all this booking's own,
every one under docs/" rather than "nothing followed the walk" — and it asserts, instead of assuming, that no landing
of main's sits between the two.

Nothing is half-written. Before the park commit, `git status` showed only these two instruments as modified; the decision register, the
acceptance matrix, the suite-register TSV and `register-run-claims.json` were byte-clean against the branch head:

```
 M docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/audit_cite_drift.py
 M docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/rebook_merged_witness.py
```

## What is in hand

* Seventh witness dispatch: run **51942788296**, attempt 1, `completed / success`, artifact
  `adm004p-global-activity-codes-v26.mjs-witness-ci-51942788296` downloaded to
  `D:/Temp/adm004p-witness-51942788296/` (witness.json at `apps/web/e2e/artifacts/adm004p-global-activity-codes-v26/`).
* `gitHead == testedCodeSha == c1818b92dd63b562381ae257ca1ccb42611e933a`, which **is** the branch head
  (`git rev-parse HEAD`), 6 scenarios / 6 pass / 0 fail, 0 exceptions / 0 consoleErrors / 0 apiFailures,
  noise `{claimed: 4, unclaimed: 0, unusedClaims: 0}`, 19,906 bytes, 7 screenshots,
  capturedAt 2026-12-26T11:46:07.694Z, finishedAt 2026-12-26T11:46:29.899Z.
* The two merges inside that tree, measured: `c1818b92d` took main's 1 commit (`81935d64d`, the connector project
  grant) editing 10 read-set paths, its parent merge `d4e36153b` took 3 commits (`24089161a` HS-028, KB-02, the
  identity actor chip) including `apps/web/e2e/preview-e2e.mjs`. `git rev-list --count HEAD..origin/main` is 0.
* Decision id: this unit is **D-730** (main gave D-727 to PUB-001b, D-728 to PUB-001c and D-729 to HS-028 while the
  branch was under review); `renumber_after_hs028.py` moved it blame-scoped and is already committed (123a34549,
  0ac237394).

## Why the booking did not run

The gate is **not** green on `c1818b92d`: 9 of 10 check runs are success, `test (3.11)` failed with

```
FAILED tests/test_mcp_project_selection_persistence.py::test_10_concurrent_selections_settle_on_one_whole_row
  AssertionError: the reader never saw a row at all
1 failed, 12988 passed, 32 skipped, 6 warnings, 17 subtests passed in 755.64s (0:12:35)
```

Attribution, measured rather than assumed:

* that test and `src/construction_pm/mcp_project_selection.py` arrived on main with `81935d64d` (#2855);
* `git diff --name-only $(git merge-base origin/main HEAD) HEAD -- tests/test_mcp_project_selection_persistence.py
  src/construction_pm/mcp_project_selection.py` is **empty** — this branch touches neither the test nor the code it
  exercises, so the red leg is not this unit's surface;
* main's own push run on the same sha (`51940959138`) came back success, i.e. the leg is timing-dependent
  (it is the concurrency test that asserts a reader thread observed at least one whole row).

A rerun of the failed leg on the pinned head was requested: run `51942789296`, **attempt 2, in_progress**
(`gh run rerun 51942789296 --repo consttruction-pm/consttruction-pm-platform --failed`). No local process is left
running; the watcher task was stopped after its artifact arrived.

## Instrument state (rehearsed, not yet applied)

`rebook_merged_witness.py` was migrated to the seventh walk and runs clean down to the gate assert
(`assert settled`), printing every measurement it will book: the five green walks it enumerates
(`WALKS` + this run), both merges with their read-set path lists and commit subjects, the renumber's own diff
(46 lines / 13 files, summed over the two non-merge commits because the walked head is itself a merge), the
parity/census/coverage/evidence-kind re-measures, and `booking set against c1818b92d: 4 paths`.

New in this pass, all of it wired and ready to execute:

1. The suite-register TSV row is written by `scenario-register-row-sync.mjs --apply` (its owning sync) rather than by
   hand, with the generated ledgers re-measured after (`line5-closure-census`, `build-help-coverage-matrix --check`,
   `register-evidence-kinds.json`).
2. A hard assert that `register-run-claims.json`, refreshed by its own `--fetch`, carries run 51942788296 with
   `head_sha == c1818b92d…` and `conclusion == success`.
3. A leg re-pin: main's edit of the harness moved `apps/web/e2e/preview-e2e.mjs:5358-5381` (the `realClick` block the
   rail-overflow sentence quotes). The instrument audits before writing (expect exactly those 4 leg hits, all in that
   file), locates the cited text uniquely on the walked head, proves the range end moves by the same +100 lines, and
   re-pins to `5458-5481` in both cells.
4. `audit_cite_drift.py` now takes `--base=<ref>`, counts a leg whose line differs only in a decision id as
   *renumber-only* instead of drift (that is this unit's own `D-727…D-730` move on
   `src/construction_pm/http/project_lifecycle_routes.py:11082`, which is still the right line), and its default
   `BASE` re-arms to `c1818b92d`.
5. `prove_walked_surface.py`'s `WITNESSED_HEAD` is re-pinned by the instrument at the tail (it is still on
   `c238ea443`, the superseded sixth walk), with the generated comment naming the paths that made the old pin stale.

## To resume

1. `gh api repos/consttruction-pm/consttruction-pm-platform/actions/runs/51942789296 --jq '.run_attempt,.status,.conclusion'`
   — wait for attempt 2. It re-runs on the **walked** head `c1818b92d`, which is the tree the witness certified, so its
   verdict is the one the booking gate needs. The park commits also started fresh legs on `e8fa5ee84`; those are
   superseded by the booking commits and do not need to be waited for. If attempt 2 fails the same leg again, treat it
   as a real defect on #2855's line: open the finding there, do not fix another line's test from this branch, and
   re-dispatch the witness only after main carries the fix.
2. Re-confirm main has not moved (`git fetch origin && git rev-list --count HEAD..origin/main` must be 0; if it is
   not, re-check whether the new commits land inside `READ_SET` — remember the entries are directory prefixes).
3. `py -3 -u docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/rebook_merged_witness.py` → exit 0.
   If it dies mid-write, reset with `git checkout -- docs/qa docs/workspace/architecture` and re-run; the instrument
   is idempotent only from a clean ledger.
4. Commit the booking (both prose cells, the TSV row, `register-run-claims.json`, the three instruments), push,
   re-read the gate and `mergeable`/`mergeStateStatus` on the new head, re-derive `prove_landing.py` constants via
   `D:/Temp/landing_constants.py`, squash-merge #2850 with `--match-head-commit <live full sha>`, delete the remote
   branch, and prove the landing by tree equality.
5. Update PR #2850's body with the re-measured numbers, and record the duplicate-decision-id finding (three
   consecutive collisions: D-727 → PUB-001b, D-728 → PUB-001c, D-729 → HS-028) as a process observation for the
   register's tooling section.
