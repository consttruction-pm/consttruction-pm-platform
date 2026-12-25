# HS-021 — witness: `activity-network-v26`'s row is booked from a CI leg, and its tally stops contradicting its own columns

Line 3 / Help-and-coverage audit. Date 2026-12-24. Branch `feat/line3-hs021-activity-network` (stacked on HS-020's
`b3804698a`), witnessed head `4ee3f0ae365d1a3ab5124951a8c5e9560804c2e8`, Actions run **51557673857**
(`line5-browser-witness`, dispatched, never modified).

## What the row said before

```
activity-network-v26  VERIFIED  4  0  4+1-5  spec re-run (isolated runtime)  0/1  4/5  needs-review (fixed)
    Harness fix re-run headcheck on 2026-12-02T14:06:35+03:30 at head 1cc7b4d (154 files dirty in the worktree):
    exit 0, "9/9 scenarios passed" from docs/qa/tools/v26-help-parity-audit/logs/headcheck-activity-network-v26.log
```

Three different tallies in one row: the passed column says 4, the scenarios cell says 4 pass **and 1 fail** of 5, and
the note says 9 of 9. A fourth disagreement lives in the same note - *"Previous status PARTIAL"* - while the status
column this row carried was VERIFIED, so the row quoted a history its own cell contradicted.

The cell is not noise: `activity-network-v26-audit-2026-12-01-qoder-iso` (gitHead `6cb55fa6c`) records exactly
4 pass / 1 fail of 5 scenarios, so `4+1-5` is a real reading of a leg that had a red scenario. The columns are the
stale part - VERIFIED with `failed 0` was typed off the December-2 headcheck the note quotes, and nothing committed
reconciles the two. That is the same bookkeeping HS-020 closed: the row is now re-scored from one artifact rather than
from three readings and a memory.

## Finding — the recorder published edge ids as scenario ids

`record()` wrote `scenarios.push({ id, name, status, at: …, ...details })`, and two bodies (scenarios 04 and 05) return
the edge they had just opened. Of the seven scenario-bearing legs this harness has tracked, five publish that edge id
twice. Read out of `activity-network-v26-2026-11-13/activity-network-v26.json`, which is tracked, green on its face
(`gitHead == testedCodeSha`, 9 passed, 0 failed, no exceptions/console errors/API failures):

```
ids: 01, 02, 03, REL-RPS-100, REL-RPS-100, 06, 07, 08, 09
```

Nine scenarios, two of them sharing one address. The booking instrument refuses that shape — and now refuses it
against this committed file rather than only against a planted mutant:

```
REFUSE activity-network-v26: duplicate scenario ids in the artifact
harnesses=1 (only) rows_ready=0 refusals=1
```

Fix, mirroring HS-020: the two bodies return `edgeId`, and `record()` throws `REPORT_SHAPE` naming the scenario if a
reserved key (`id`, `name`, `status`, `at`) is shadowed again.

## Register-wide shape census, measured on this head

Across the 424 scenario-bearing artifacts tracked under `docs/workspace/evidence`: 7 publish a duplicated scenario id
and 8 a runtime-shaped one, all from `activity-network-v26` (5 artifacts) and `activity-relationships-v26` (2 legs of
the sibling HS-020 closed). 76 harnesses spread `...details` after the reserved keys, 53 spread it first so the ids
win, 34 have no such recorder — so the exposure is wide and the realised hits are two.

The tally columns are a separate, wider problem. The convention the booking instrument itself writes is
`passed+failed-total`; measured against it on this head:

| measure | value |
| --- | --- |
| rows whose scenarios cell is `A+B-C` | 135 |
| …of which the cell contradicts the row's own `passed`/`failed` columns | **20** |
| rows carrying prose in that cell instead of a tally | 3 (`activity-shortcuts-v26`, `dialog-open-state-v26`, `monitor-thresholds-v26`) |

19 of the 20 contradictions are VERIFIED rows whose cell claims a failed scenario while `failed` says 0 — the same
`4+1-5` shape this row had; the twentieth is PARTIAL (`workspace-responsive-v26`, `0+1-1` against columns `1 / 0`),
which HS-022 books in the unit after this one. They are not all wrong: most are legacy batch/isolated readings typed before the
instrument wrote the cell. They are unresolvable in the same way this row was, and any row re-scored by the sync gets
the artifact's numbers instead, which is what happened here and to HS-020's row. This unit fixes one of the 20 by
witnessing it, and does not rewrite the other 19 from prose.

## The booked row

```
activity-network-v26  VERIFIED  9  0  9+0-9
  github-actions run 51557673857 (line5-browser-witness)  9/9  9/9  needs-review (fixed)
  Scenario conversion witnessed in CI on 4ee3f0ae3: 9 scenarios, 9 pass / 0 fail (2026-12-24T09:41:57.640Z);
  ids 01,02,03,04,05,06,07,08,+1. Previously: Harness fix re-run headcheck on 2026-12-02T14:06:35+03:30 at head
  1cc7b4d … Previous status PARTIAL. Original finding: manual triage required
```

`root_cause` stayed `needs-review (fixed)`, byte-identical through a clean re-score — that is HS-020's closure rule
demonstrated from the other side, on a row that was already closed. `first_failure` is empty because the leg recorded
zero failures. The witness is committed as JSON only
(`docs/workspace/evidence/activity-network-v26-ci-51557673857/activity-network-v26.json`), byte-identical to the
artifact's own staged copy; no screenshots.

## Evidence census after the booking

| kind | before (HS-020) | after |
| --- | --- | --- |
| resolvable | 25 | **24** |
| phrase-only | 23 | 23 |
| ci | 89 | **90** |
| dir-only | 1 | 1 |
| rows | 138 | 138 |

This row left the *resolvable* class, not the phrase-only one: its note did name a tracked headcheck log, so HS-018's
gate already considered it followable. What it lacked was a witness whose numbers the instrument can read.

## Verification

```
node --check apps/web/e2e/activity-network-v26.mjs                                        OK
node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs \
    --artifacts=docs/workspace/evidence/activity-network-v26-ci-51557673857 \
    --register=<temp copy of the register> --head=4ee3f0ae365d1a3ab5124951a8c5e9560804c2e8 \
    --run=51557673857 --only=activity-network-v26 --apply
  UNIVERSE named=81 tree=140 union=141 dir=apps/web/e2e
  ROW activity-network-v26 line=14 status=VERIFIED scenarios=9+0-9 evidence=github-actions run 51557673857 …
  harnesses=1 (only) rows_ready=1 refusals=0
  APPLIED 1 rows to <temp copy> (no byte change)
  GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head
CB53_SYNC_CONTROL=1 … --only=activity-network-v26
  CONTROL PASS: all 9 planted falsifications were refused      (HS-020's set; this unit adds no mutant)
node docs/qa/tools/v26-help-parity-audit/register-evidence-resolve.mjs --json=register-evidence-kinds.json
  PROPOSED only - 0 rows would change citation columns
  GREEN: every named citation resolves to exactly one tracked file
node docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs --check
  register 138 rows, 124 citations, 119 distinct runs, 45 rows cite no run, 0 cited runs absent from the map
  booked PARTIAL on a red run: tools005-summary-periods-v26
  14 claims, 0 rows refusing
  evidence 48 non-CI rows, 0 relocate, 24 resolve as written, 1 cite a directory,
  23 phrase-only against a baseline of 23, 0 unresolvable, 0 ambiguous
CI=true py -3.11 -X utf8 -m pytest tests/test_activity_network_booking.py \
    tests/test_register_evidence_citations.py tests/test_register_run_claim_gate.py -q
  18 passed in 230.36s        <- re-taken on 225920d04: 18 passed in 128.69s
CI=true py -3.13 -X utf8 -m pytest tests/test_activity_network_booking.py tests/test_activity_relationships_booking.py \
    tests/test_register_evidence_citations.py tests/test_register_run_claim_gate.py \
    tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py -q
  67 passed in 544.07s        <- the content-carry tree, before the ancestry was fixed
  67 passed in 313.21s        <- re-taken on 225920d04, which is the head this pull request lands
```

That last line is the merged tree (`origin/main` = HS-020's landing, HS-019's matrix derivation and #2811 folded in).
On the un-merged base the same six suites read `7 failed, 60 passed`, all seven in `test_e2e_harness_register_census.py`
and `test_matrix_row_shape.py`, because this park was cut from `58b0d9ce2` — HS-019's pre-merge main — and those two
files judge the register and matrix as HS-019 landed them. The merge, not an edit, is what cleared them.

`APPLIED 1 rows … (no byte change)` is the sentence that matters here: the instrument re-scored the row from the
committed artifact and produced exactly what the tree carries, so the numbers in this witness are the artifact's, not
the note's. The re-score is also what a reader can replay — `tests/test_activity_network_booking.py` does it against a
temp copy, and `git ls-files` proves the artifact is tracked.

Re-measured after the booking: 135 rows still carry an `A+B-C` scenarios cell, **19** of them contradict their own
`passed`/`failed` columns (20 before this row was re-scored), and 3 carry prose. Of the 90 CI rows, 3 now have a
tracked witness artifact — `activity-network-v26`, `activity-relationships-v26`, `edit-replace-v26` — and 87 do not.

## What this does not claim

It re-runs nothing itself: the leg is line 5's workflow, dispatched with the fixed harness and never modified. The run
map records `head_sha 8a568aabb` for run 51557673857 — the ref the workflow lives on — while the artifact records
`gitHead == testedCodeSha == 4ee3f0ae3`, which is what was tested. After a squash merge `4ee3f0ae3` is not an ancestor
of `main`, so the row cites the run plus the committed artifact rather than implying the reader can `git show` it.

The 19 remaining tally contradictions, the 3 prose-shaped cells, and the fact that only **3 of the 90** CI rows now
carry a committed artifact are recorded here as measurements. The gate still returns as soon as a run is green
(`judgeRow` → `harvest: "not-applicable"`), so no drift check runs for any of those 90 rows; extending it means
staging witnesses first, which is its own unit.

## The carry that was not a merge

This branch first brought `origin/main` in with a commit that had **one** parent: the conflicted files were resolved to
main's content and committed, so the tree was right and the ancestry was not. `git merge-base --is-ancestor
64e010d9e HEAD` answered NO and GitHub reported the pull request `CONFLICTING`, because git had no common history to
diff the other side against. Caught by reading `mergeable` rather than by re-running a suite, and fixed with a real
`git merge origin/main` (`a3b25caa0`, CB-67b's #2813 on top of HS-020's landing): the register conflict was resolved by
taking main's file and letting `--apply` re-book this row onto it, and both pins were regenerated from the merged tree
rather than hand-merged. The booked row came out byte-identical, which is the point of booking from an instrument.

The merge is `cabdf5897`, and `git rev-list --parents -n1 HEAD` names both parents (`b4977131f`, `a3b25caa0`).
`git merge-base --is-ancestor origin/main HEAD` now answers YES. On the merged tree the booking replays as
`APPLIED 1 rows … (no byte change)` and `register-run-claims.mjs --check` exits 0 with `14 claims, 0 rows refusing`,
`24 resolve as written, 1 cite a directory, 23 phrase-only against a baseline of 23`.
