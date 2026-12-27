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


## Run 25 and the hand re-book (2026-12-27, after main landed twice more)

The booking run 24 booked onto `e6fbcae1d` went false while this note was being written, and it went false in the
one way the entry itself had warned about. main landed `eba97bd73` (#2866) and then `50d8bfb45` (#2873, HS-030);
the first moved 3 paths and the second moved 3 more, and between them they changed 6 distinct paths -
`apps/web/identity-source.test.mjs`, `docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md`,
`docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md`, and three files under `tests/` - none of them inside the harness read
set or inside the two tables this unit holds. Both were taken into this branch, `d6a06238a` and `f213b1128`. What
`50d8bfb45` actually broke was prose: it is a commit on main that edits the decision register this unit writes, so
the booked clause "Main's tip has moved one commit past it ... (`git rev-list --count e6fbcae1d..origin/main` is 1)"
became 2, and it became 2 because the clause measured against the mutable ref `origin/main` instead of against a
sha. **Rule taken from it and applied here: a booked count of "what main has done since" is written sha-vs-sha, or
it is not booked at all.** The same ref-dependent wording is why the row's evidence-kinds, hold and census clauses
now name `50d8bfb45` explicitly rather than "main's tip".

Run 25 (`D:/Temp/run_rebook25.cmd`, log `D:/Temp/rebook25.out`) re-merged and re-measured everything and then died
before it wrote a single byte, at `sub(...)` on `apps/web/e2e/preview-e2e.mjs:5358-5381`: "found 0, wanted 1". Run
24 had already re-pinned that leg to `:5872-5895`, so the premise "the ledger still carries the old citation" is
false on the tree the second run starts from. Two more premises behind it fail the same way for the same reason -
the tail pin migration asserts `_old_pin[:9] in [t[1] for t in WALKS]` and `assert _pin_stale`, both of which are
premises about a *superseded* walk rather than about the booked one, and `md_pairs` anchors on the pre-run-24
ledger text (`98 -> 99 CI kinds`, `134 citations, 130 distinct runs`). `rebook_merged_witness.py` is therefore a
migration tool: it can move a ledger from an old certificate to a new one once, and it cannot re-book the same
certificate onto a moved base. That is written here as a finding for the next unit's instrument, which should carry
the measurements and the assertions separately so a re-book is the ordinary case rather than a second run.

The leg re-pin premise was repaired in place and is now idempotent (it counts both forms, applies only if the stale
one is present, and refuses if neither is), because leaving it broken would make the next honest re-run die in the
same place. The remaining two premises were not rewritten: with the ledgers byte-clean at `f213b1128` that would
have meant hours of instrument surgery to re-derive figures that are all measurable directly, so the six affected
clauses were re-booked by hand through `D:/Temp/rebook26_manual.py`, which measures each figure from `git` or from
the owning tool and prints it before it writes it. It writes only this unit's cells: the census paragraph under
`### D-733 — HS-029` also contains a stale `origin/main` clause, and it is another line's booking, so it is left
alone rather than corrected here.

Figures that replaced the falsified ones, all measured on `f213b1128`: eleven commits and 16 paths between the
walked head `5e4693039` and the head this booking is committed onto, of the eleven seven are this branch's own (four
docs-only commits and three merges of main) and four are main's; `git rev-list --count e6fbcae1d..50d8bfb45` is 2;
`prove_walked_surface.py HEAD` prints `read-set paths that moved: 0` and PROVEN; merges of main since the walk these
cells carried before run 24 (`6bc586e7e`) are 15, and since the booked walk 3, with the renumber `d87b377fc` an
ancestor of `5e4693039` - which is what convicts two older figures in the row: "twelve merges" and "main merged
twelve times since that walk" are not reproducible from any base this contract measures (13 on `e6fbcae1d`, 15 on
this head, 3 from the booked walk), so both now name their base and their measured count. Date-led rows are 270 on
`50d8bfb45`, which carries no row of this unit's, and 271 on this head with this row third;
`icon-first-run.tsv` is byte-identical to `50d8bfb45`'s blob `0c737fcc51` and 0 `default_visible` cells differ from
it; main's tip carries 64 `### D-` headings, 64 distinct, D-401 to D-736, no duplicate, so this entry keeps D-731
without a fourth renumber.
