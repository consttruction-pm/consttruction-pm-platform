### 2.3 Witness-pointer reachability on `main`

Section 2.1 cites commits the way a test report cites a build: "verified code `7c4b5a5b`",
"the tested head `c117e491d`". This repository squash-merges, so a commit made on a pull-request
branch is a real object that GitHub keeps reachable through the pull request, while `main` carries a
different sha for the same content. A pointer of that kind is true and uncheckable from a clone:
`git log main` never contains it, and `git cat-file` in a fresh clone reports no such object.

`ledger-witness-reach.py` in `docs/workspace/evidence/line3-witness-reachability-2026-12-16/`
measures that. It reads the matrix with `git show <ref>` - so it measures a ref rather than a
working tree - extracts every hex-shaped token from each section 2.1 row, reads the nearest cue word
in front of the token to decide whether the row means a commit or a content digest, and for each
token reports one of four classes: `on main`, `branch commit off main`, `not a commit object`,
`absent from this clone`. Running it at `origin/main` `98d224a50` over the seven `VERIFIED` rows:
8 section 2.1 rows carry 17 pointer citations resolving to 12 row-level groups over 11 distinct
objects, since ACT-018 and ACT-019 share one pointer - 9 cited as commits and 3 as content digests -
and of the 9 commit citations only 2 are ancestors of `main`
(`06aa8768` for WS-001 and `86d3218b0` for SCH-006). The other 7 are not: 4 resolve as commits that
`main` does not contain, and 3 are not in this clone at all. All 8 evidence bundles those rows name do
exist at the ref.

Across the whole of section 2.1 the same run reads 314 citations in 117 rows, 285 distinct objects,
cue split 223 commit / 36 identifier / 26 bare, and 167 of the 249 commit-cited objects are not
ancestors of `main`: 84 branch commits, 80 objects missing from this clone, and 3 tokens that resolve
to a git object which is not a commit. 82 of the 117 rows hold at least one such pointer. This unit is
self-counting: its own section 2.1 entry is the 118th row and cites no hex token, and the pointer it adds
to SCH-006's row resolves on `main`, so re-running the same command at the landed ref reads 315 citations
in 118 rows, 250 of them commit citations, still 167 not ancestors of `main`, still 82 rows affected
(`witness-census-all-head.txt`). Separately,
12 tokens resolve to non-commit git objects (8 trees and 4 blobs); those are file and subtree digests
cited as evidence, which is a legitimate citation form. The 3 counted among the commit citations are
the heuristic's doing, not the matrix's: the DOC-002 row quotes the `src` and `apps` subtree ids of a
`git merge-tree --write-tree` prediction and the RES-007 row quotes `git rev-parse 25f96e7ee:src` and
`:apps` from its landing proof, so the cue word in front of them is "merge" rather than "tree". The
rule is a heuristic and is stated here rather than hidden.

The missing objects are not fabricated. `witness-github-resolution.txt` in this bundle is the
verbatim `gh api` transcript for the seven pointers that do not resolve from `main`, with WS-001's
pointer that does resolve and the three rejected digest tokens kept as controls. Each of the seven
exists on the server, is linked to a pull request that is `MERGED`, and that pull request's
squash commit is an ancestor of `main`: `cb9e931f` is PR #1893 landed as `8c1c386f22e7`,
`2b9bec96` is PR #1827 landed as `df696a6523b4` (cited by ACT-018 and ACT-019 as one shared pointer),
`0a56e7a` is PR #1790 landed as `c57e58b6e932`, `8d73a529` is PR #1892 landed as `ed6059d503cf`,
`7c4b5a5b` is PR #1894 landed as `b68452a3910c`, `c117e491d` is PR #2412 landed as `14f229382766`.
Four of the seven are commit objects this clone holds and `main` does not contain; the other three
groups are the two rows' shared `2b9bec96` and ACT-020's `0a56e7a`, which live only behind a
pull-request ref this clone has not fetched, so no local command can read them. Separately,
`0147bb5b`, `185ea04c` and `a1648ad9` are the `data-population-digest` values that the SCH-006 row
itself describes - run digests, not git objects, which the API answers with HTTP 422 - and that is why
the census files them under the digest cue and excludes them from the 9.

Two things follow, and neither is a status change.

The repair rule for this line, applied to the row line 3 owns: a pointer that a clone of `main`
cannot resolve should name the pull request beside it, or cite the landed squash commit as well. The
original sha stays - it identifies the exact state that was tested, which the squash commit does not.
SCH-006's 2026-12-14 row is edited accordingly in this PR, because that row is line 3's own. The
other six pointers belong to rows owned by other delivery lines: this subsection names them and
their landing squashes so the owning line can add the pointer, and does not edit another line's
evidence cell.

The second is a claim about the audit's own vocabulary. A row stamped `VERIFIED` on the strength of a
`Code <sha>` cell is only as reproducible as that sha. Where the sha is off `main`, reproducibility
currently depends on the pull-request ref surviving on the server. Rows WS-008, ACT-018, ACT-019,
ACT-020 and ACT-021 sit in that position; WS-001 and SCH-006 cite commits that `main` contains.
Nothing here demotes or promotes a row - the witnesses exist and the pull requests landed - but the
owner may want the reachability rule added to whatever gate governs future `VERIFIED` stamps.

The table below is `ledger-witness-reach.py --emit` output, not prose written by hand, so it can be
reproduced at any ref with one command; re-running it against the same ref is byte-identical.
