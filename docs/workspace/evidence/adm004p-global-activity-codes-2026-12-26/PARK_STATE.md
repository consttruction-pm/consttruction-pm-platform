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

## Resolved — 2026-12-27

The park held: the branch head at the park (`e8fa5ee84`) was never reset, the witness artifact was kept, and the
booking ran to completion from that point. Ten green walks of this contract were certified across the park and its
resumption — the nine the register names as superseded, plus the booked one — and two dispatches before them died on
the harness rather than on the product (runs 51876096951, 51877846260). The certificate the ledgers now rest on is run
**52060071694** on **5e4693039** (`gitHead == testedCodeSha`, 6 scenarios / 6 pass / 0 fail, `witness.json` 19,906
bytes, 7 screenshots, capturedAt 2026-12-27T05:03:17.000Z), booked by run 23 of `rebook_merged_witness.py` with exit 0
and every tail read-back green. Three of the nine were green artifacts this unit never booked at all (51903491645,
51933002275, 51942788296 — a power cut mid-write, a booking that died before it wrote, an assertion this instrument
later replaced); the rest went stale under main's read-set moves or this unit's own decision-id renumbers. Each is
named with its reason in the register entry rather than summarized here.

Four of those ten dispatches were issued with `--ref main` and the tested commit carried as the workflow's own `sha`
input (runs 51903491645, 51942788296, 52031627243, 52036645291), so `actions/runs?branch=<this branch>` counts 6 of
them and misses 4; the retained-artifact index, whose names embed the run id, is the only complete attribution anchor.

What the park note got wrong, corrected here rather than silently:

* Step 3's recovery command `git checkout -- docs/qa docs/workspace/architecture` is refused by the permission
  classifier as irreversible local destruction. The working mechanism is `git stash push -m "<reason>" -- <paths>`,
  which restores the booked files and keeps the crashed run's output retrievable. Seven of the repository's eleven
  stashes name this unit's killed or crashed booking runs (twelfth through eighteenth); they are deliberately left in
  the stash list as the transcripts of those refusals rather than dropped, and the other four belong to other lines.
* The gate red the park was waiting on cleared exactly the way the park note expected: attempt 2 of run 51942789296
  re-ran `test (3.11)` on the walked head and came back `completed / success`, and
  `tests/test_mcp_project_selection_persistence.py` has no commit since `81935d64d` (#2855) that introduced it — so
  the leg is timing-dependent, as attributed, and this unit never edited another line's test.
* `prove_landing.py` no longer carries hand-pasted pre-merge constants. It measures them into
  `D:/Temp/adm004p-landing-pin.json` with `--pin` and reads that pin back, because pasting the figures was
  self-defeating: re-pinning the file is itself a commit, so the proof that landed was always written for a head the
  branch no longer ended on.

Process findings, all measured on this unit rather than remembered:

1. Nothing in CI gates decision-id uniqueness. Four consecutive ids collided while this branch was in review
   (D-727 → PUB-001b, D-728 → PUB-001c, D-729 → HS-028, D-730 → this unit's own collision), and main later resolved
   *its own* duplicate D-730 by moving HS-029 to D-733 in #2868 — so a booking instrument that assumes one `### D-nnn`
   heading per id on main is wrong, and the census has to separate commits that filed a heading from commits that
   vacated it (`git log -S` mixes both).
2. A `workflow_dispatch` run's `head_sha` is the tip of `--ref` at dispatch time, never the tested commit; the only
   certified pair is `gitHead == testedCodeSha` inside `witness.json`. Dispatching with a raw sha is refused outright
   (HTTP 422), so the sha travels as the workflow's own input.
3. The witness harness input must carry its `.mjs` extension. A stem passes the character-set check and then dies at
   `HARNESS_NOT_ON_TARGET`, which *skips* the witness job instead of failing it — a silent loss of the certificate.
4. The citation grammar has a bare `:N` form that continues from the nearest anchored line in the same block, so a
   range like `:425-427` under a `codes` namespace can be read as a citation of a different file. A citation gate
   that only counts `file:N` shapes reports green on a tree whose anchors it is misreading.
5. Conflicts in generator-owned ledgers (the parity matrix `.md`/`.tsv` pair) are resolved by re-running the
   generator, not by merging text; prose survives the regeneration through `key-matrix-overrides.tsv`.
6. On this host a booking run needs its budget stated before it starts: a 40-minute cap killed a run that was
   still inside its own guard set, and background launches must not wrap the command in `cmd //c ... &` — that form
   tears the process tree down with the launcher.
7. One leg of `apps/web/e2e/witness-teardown.test.mjs` is red on this Windows host intermittently: the "held profile
   is not reclaimed" assertion depends on an open handle vetoing a directory rename, which `os.tmpdir()` here does
   not always honour. The leg is guarded by `process.platform === "win32"`, the booking instrument now accepts a red
   only when it is that single win32-guarded leg whose two files this branch never touched, and it prints the number
   instead of rounding it up. On the booked tree it passed (node suites 132/132). The premise belongs to the unit
   that owns #2818's teardown harness, so it is reported there rather than repaired from this branch.
8. A sentinel list whose patterns are one character short is not caught by a probe that looks for the correct length.
   Run 24's fill list spelled `@@QAS@`, `@@NWS@` and `@@WSS@`; each consumed seven of an eight-character sentinel and
   left one `@` behind, while the leftover census searched for the full `@@NAME@@` forms and so reported zero. Both the
   row run 23 committed and the row run 24 would have committed read `two docs/qa paths@ and one@ docs/workspace path@`.
   What makes it visible at all is that the row is prose: an `@` with no second `@` beside it has no business there, so
   the instrument now asserts that on the row itself instead of inferring it from a sentinel count.

## Re-booking run 24 — 2026-12-27

The resolution paragraph above went stale the way this unit's rows keep going stale, and it is corrected here rather
than left standing. The booking it describes (run 23, commit `620930ed5`) carried two clauses that stopped being true
the moment it committed: that main had landed nothing further past the merge, and that three commits and three paths
separated the walked head from the branch head. Main then landed `eba97bd73` (#2866) and the branch took `620930ed5`
and `e6fbcae1d` of its own.

Run 24 re-measured everything from a byte-exact restore of the six booked files to `bdef2ba7f` — taken with
`git cat-file --filters` rather than `git show > file`, because the latter writes LF under `core.autocrlf=true` and
defeats the instrument's own CRLF detection — and exited 0. The figures it booked are its own: 5 commits and 11 paths in
the window; `eba97bd73` moving 3 paths with none inside the read set or the two held tables, so no dispatch is owed;
node suites 132/132 after one rerun that came back clean; guard set 74 passed; census 141 rows / verified 51 / partial 1
with all 9 control falsifications refused; claims 154 citations, 134 distinct runs, 25 rows citing no run, 14 claims, 0
refusing; coverage 974 topics with 18 rows differing from `eba97bd73` (9 this unit's, 9 the base's own); evidence-kinds
140 → 141 rows and 115 → 116 CI kinds; 136 register ids with 0 `default_visible` cells differing from main and
`icon-first-run.tsv` byte-identical to it; date-led rows 270 on main, 271 here, this row third;
`prove_walked_surface.py` PROVEN between `5e4693039` and `e6fbcae1d`; `audit_cite_drift.py` re-armed at `5e4693039`
with 71 legs unchanged and 0 drifted.

Two edits were made in the order that keeps the booked census honest rather than the order that was convenient. The
booking commit `91c7a2be8` carries exactly the three paths the instrument counted — the decision register, the run-claims
map and the acceptance row — including the removal of the three stray `@` characters described in finding 8. This
note, the instrument's spelling fix and its new row probe sit in a second commit, because folding the instrument into
the first would have made a booked "two docs/qa paths and one docs/workspace path" describe a set of three paths that
the commit did not carry. Neither commit moves a file under `src/` or `apps/`; after the row repair the guard set was
run a third time on the tree that lands and came back 74 passed in 206.88s.

