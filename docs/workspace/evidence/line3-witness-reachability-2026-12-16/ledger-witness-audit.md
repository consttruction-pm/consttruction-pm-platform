# Witness-pointer reachability on `main` — line 3 audit unit, 2026-12-16

## The question

Section 2.1 of the v26 acceptance matrix records, for every status change, the commit that was
tested. Seven rows are stamped `VERIFIED` on the strength of such a pointer. The question this unit
answers is narrow and mechanical: if an auditor clones `main` today, can they resolve those pointers,
and are the commits they name actually on `main`'s history? Nothing here re-runs a witness, changes a
status, or re-scores a row.

## Inputs, pinned

| Input | Value |
|---|---|
| Measured ref for the claim | `origin/main` at `98d224a500c8494564c8bc2b11bba0614c9f758e` (PR #2495's squash) |
| Matrix blob at that ref | `b1220a79a56c0b56270fe391c75a35d36eb8a213` |
| `origin/main` when the unit was gated | `59a3d1a29aa31fd8b15307f79aadab5bda14bfc1` (PR #2497, `docs/deploy/PRODUCTION_VERCEL.md` only) — matrix blob unchanged, so the measurement still describes current `main` |
| Merge-base of this branch | `98d224a50` |
| Shape verifier | `docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-verify-matrix.py`, output in `witness-shape.txt` |
| Census tool | `ledger-witness-reach.py` in this directory |

The census reads the matrix with `git show <ref>:<path>`, so it measures a ref, not a working tree,
and every number below is reproducible with one command (see "Reproducing").

## What was measured

At `98d224a50`, over the rows behind the seven `VERIFIED` stamps (`witness-census-verified.txt`):

```
requirement_rows=104 history_rows=117 history_rows_matched=8
pointers=17 on main=3 branch commit off main=7 absent from this clone=7
distinct_objects_cited=12 commit_citations=9 identifier_citations=3
commit_citations_not_on_origin/main=7 (branch commit off main=4, not a commit object=0, absent from this clone=3)
distinct_cited_bundles=8 missing_on_ref=0
rows_in_scope_holding_an_off_main_commit_pointer=6 of 8 matched
```

Of the 9 commit-cited groups, 2 are ancestors of `main` (`06aa8768` for WS-001, `86d3218b0` for
SCH-006) and 7 are not. The 12 groups are 11 distinct objects because ACT-018 and ACT-019 share
`2b9bec96`. The 3 identifier-cued tokens (`0147bb5b`, `185ea04c`, `a1648ad9`) are SCH-006's
`data-population-digest` run values, not git objects, and are excluded from the 9. All 8 evidence
bundles those rows name exist at the ref.

Over all of section 2.1 (`witness-census-all.txt`): 314 citations in 117 rows, 285 groups, cue split
223 commit / 36 identifier / 26 bare, and 167 of the 249 commit-cited objects are not ancestors of
`main` — 84 branch commits, 80 objects this clone does not hold, 3 tokens that resolve to a git object
which is not a commit. 82 of 117 rows hold at least one such pointer; 75 distinct bundles are cited,
none missing from the ref.

`witness-github-resolution.txt` is the verbatim `gh api` transcript that supplies the server side of
the claim: each of the 7 off-`main` pointers exists on the server, is linked to a pull request whose
state is `MERGED`, and that pull request's squash commit is an ancestor of local `main`. WS-001's
on-`main` pointer and the three rejected digests are kept in the same transcript as controls — the
first shows the query resolves a pointer that is genuinely reachable, the other three show the API
answering `HTTP 422 No commit found for SHA` for values that were never commits.

## What was written

1. Section 2.3 (`section-23-prose.md`, 62 lines) inserted before `## 3. Window completion checklist`,
   with the emitted table (`witness-table.md`, 14 lines) after it. `ledger-witness-splice.py` does the
   insertion and refuses to run twice; the matrix's copy of the block is byte-identical to these two
   files, which the gate's `scope` leg proves.
2. One section 2.1 history row (`history-row.md`) that names the measurement, its ref, its scope, and
   the fact that no status moved. It cites no hex token, so it cannot change the counts it reports.
3. One edit to an existing row: SCH-006's 2026-12-14 entry now reads
   "`c117e491d…`, the tested branch commit of PR #2412 which `main` does not contain because that pull
   request was squash-merged as `14f229382766`, captured …". The original sha is kept because it names
   the state that was tested; the squash sha is added because it is what a clone of `main` can resolve.
   Line 3 owns that row. The six pointers owned by other delivery lines are named for their owners and
   were not edited.

Matrix delta: `+80 -1` lines (`matrix_lines=501 -> 580`), of which 77 are insertions of this unit's
own content and 1 is the documented repair.

## Self-counting

The unit measures a document it is also editing, so both readings are committed. At the head of this
branch the same commands read (`witness-census-head.txt`, `witness-census-all-head.txt`):

```
VERIFIED scope: pointers=18 … commit_citations=10 identifier_citations=3
                commit_citations_not_on_HEAD=7 (branch commit off main=4, absent from this clone=3)
all scope:      pointers=315 in 118 rows, commit_citations=250, off main=167, 82 rows affected
```

The repair therefore adds exactly one resolvable commit citation and one on-`main` pointer, and creates
no new broken one: the off-`main` commit population stays 7 for the `VERIFIED` rows and 167 across
section 2.1, and the affected-row count stays 82.

## Controls run

`ledger-witness-gate.py` (exit 0, 7 legs green) proved, on the committed tree:

* `compile` — every python file in this bundle compiles with the builtin `compile()` and is ASCII
  source (`ledger-witness-reach.py`, `ledger-witness-splice.py`, `ledger-witness-scope.py`,
  `ledger-witness-gate.py`, `ledger-witness-landing-proof.py`).
* `shape` — the shipped verifier is green: `main_rows=104 main_shape_problems=0`,
  `history_rows=118 history_shape_problems=0`, `VERIFIED:7`, `TOTALS status_rows=104 open=94`.
* `determinism` — re-emitting the table twice at `98d224a50` is byte-identical to itself and to the
  committed `witness-table.md` (sha256 `1e2b7a32b9bee0e1…`).
* `splice` — the splice refuses a second application: `VERDICT=REFUSED reason=section_2.3_already_present`.
* `prose` — 23 numeric claims in the new section 2.3 and history row were matched back to the committed
  measurement files; the repair-effect conditions hold.
* `scope` — the scope tool is green, and its 8 planted mutants were each caught by its own guard
  (moved status token, second edited line, repair removed, own row citing a hex token, planted CJK,
  tampered table, out-of-scope path, reworded bundle row), with the clean tree green again afterwards.
* `digest` — every path between the merge-base and the head is the matrix or a file of this bundle, and
  nothing outside them was touched; the leg prints the set with a sha256 prefix per file, which is the
  table the landing proof compares against.

## Checks on the server

`witness-ci.txt` is the verbatim watcher transcript for PR #2498's head `36fbb6edb`: all seven Actions
legs are `success` (`test (3.11)`, `test (3.12)`, `test (3.13)`, four `typecheck` jobs), and
`Vercel Preview Comments` is `success`. Two Vercel *commit statuses* -
`Vercel – consttruction-pm-platform-public` and `Vercel – consttruction-pm-platform-web` - read
`Deployment failed.` with no target URL. `witness-ci-vercel.md` beside this note root-causes them: the
account's newest deployments in those two projects are 37 and 40 days old, so no build ever started on
this head; the same integration states its reason on another line's head as `Cannot deploy from a private
GitHub orga...`; and neither context appears on `main`'s head or on the two previously landed docs heads.
The PR's own preview build did complete (`Vercel – cubi-web-preview=success`). No setting was changed to
make a number green.

## Limits and disclosures

* The commit/digest decision is a heuristic over the nearest cue word, and it is wrong in a known
  direction: DOC-002's two `git merge-tree --write-tree` subtree ids and RES-007's
  `git rev-parse 25f96e7ee:src` are git trees cited correctly but cued as commits, so 3 of the 12
  non-commit objects sit on the commit side of the split. Stated in section 2.3 rather than hidden.
* `absent from this clone` is fetch-dependent. This clone has fetched `+refs/pull/*/head`, so that
  class understates what a bare clone of `main` would fail to resolve; `on main` (merge-base ancestry)
  is the fetch-independent axis and is what the counts use.
* The census counts 118 section 2.1 rows on this branch against 117 at the pinned ref because this unit
  adds one row; the row is hex-free, which the scope tool enforces.
* `witness-gate.txt` is the gate's own stdout, and the digest leg hashes every authored path at `HEAD`,
  including that transcript. A file cannot contain its own final digest, so the transcript's line for
  `witness-gate.txt` is the version one commit earlier; every other line is the head's. This was
  measured, not assumed: the gate ran at `a076ab280`, its output was committed as the transcript at
  `36fbb6edb`, and re-running it there reproduced that transcript line for line except line 44, where
  the file's own digest reads `ade5359749d8eff1 3493 B` against the `77d9b6a0f8e75f31 3430 B` written one
  commit earlier. Both runs ended `GATE=GREEN legs=7 red=0`. The difference is the expected shape rather
  than drift.
* No witness was produced, no requirement row moved, and nothing in this unit promotes a row toward
  `VERIFIED`. Rows WS-008, ACT-018, ACT-019, ACT-020 and ACT-021 keep the status they had.
* One defect of my own during the previous unit is recorded in the ledger-reconcile bundle, not here:
  a landing-proof comment was posted four times because the id was parsed from the wrong URL segment;
  the duplicates were deleted and the surviving comment verified by body digest.

## What landing this means

`main` gains a stated reachability rule for line 3's own rows and a measured basis for a decision the
owner has not yet made: whether a future `VERIFIED` stamp may cite only a commit that a clone of `main`
can resolve, or must also name the pull request and its landed squash. Until that is decided, five
`VERIFIED` rows remain reproducible only while the server keeps the corresponding pull-request refs.

Because this repository squash-merges, the head this note certifies will not be an ancestor of `main`
after the merge, so `ledger-witness-landing-proof.py` predicts the landed tree from `git merge-tree`
before the merge and re-reads the six claims against the landed commit afterwards: tree equality, the
measured parent, per-path blob identity, the exact matrix numstat with no out-of-scope path, the three
content markers appearing once each, and the `VERIFIED` census at the landed ref reading one more
reachable commit citation than the base ref with the off-`main` population unchanged. Its three
controls (base census one lower, the superseded matrix blob, a planted digest substitution) must all
trip.

## Reproducing

```
py -3 docs/workspace/evidence/line3-witness-reachability-2026-12-16/ledger-witness-reach.py --ref 98d224a50
py -3 docs/workspace/evidence/line3-witness-reachability-2026-12-16/ledger-witness-reach.py --ref 98d224a50 --scope all
py -3 docs/workspace/evidence/line3-witness-reachability-2026-12-16/ledger-witness-scope.py
py -3 docs/workspace/evidence/line3-witness-reachability-2026-12-16/ledger-witness-scope.py --selftest
py -3 docs/workspace/evidence/line3-witness-reachability-2026-12-16/ledger-witness-gate.py
```

After the merge, the landing itself is predicted and proved by:

```
py -3 docs/workspace/evidence/line3-witness-reachability-2026-12-16/ledger-witness-landing-proof.py --predict --pr <n>
py -3 docs/workspace/evidence/line3-witness-reachability-2026-12-16/ledger-witness-landing-proof.py --prove <landed-sha>
```
