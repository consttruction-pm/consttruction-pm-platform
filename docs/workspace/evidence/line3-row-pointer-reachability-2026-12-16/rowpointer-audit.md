# Requirement-row pointer reachability (section 2.4) - unit record

Line 3, 2026-12-16. Branch `docs/line3-row-pointer-reachability-2026-12-16`, cut from `main` at
`274d1f50cc` (the squash that landed the section 2.3 unit). Everything here is inside line 3's ownership
boundary: this matrix, this audit bundle, and the audit instruments. No product file, no other line's
evidence cell and no requirement status token was edited.

## What this unit measures

Section 2.3 asked whether the commits cited in section 2.1's status-update rows can be resolved by a
clone of `main`. Section 2.4 asks the same question of the other half of the matrix: the status cell of
each requirement row, which is where the row's own claim lives. It also reads the document's vocabulary
rather than a list kept in a script, so a future edit to section 1 changes the census instead of quietly
contradicting it.

## Files

| Path | Role |
|---|---|
| `ledger-rowpointer-reach.py` | the census: requirement status cells, section 1's vocabulary, the tokens outside the two tables |
| `ledger-rowpointer-splice.py` | the additive insert of section 2.4 plus one section 2.1 row; refuses to run twice |
| `ledger-rowpointer-scope.py` | reconstruction guard plus nine planted mutants (`--selftest`) |
| `ledger-rowpointer-gate.py` | seven-leg merge gate |
| `ledger-rowpointer-landing-proof.py` | `--predict` / `--prove` by tree equality, with four controls |
| `rowpointer-census-main.txt` | verbatim census stdout at `274d1f50cc` |
| `rowpointer-census-head.txt` | verbatim census stdout at the unit's head, kept beside the base read |
| `rowpointer-census-main.json` | same census as data, for the prose leg |
| `rowpointer-table.md` | `--emit` output: one line per pointer per row (91 lines, too wide for the matrix) |
| `rowpointer-summary.md` | `--emit-summary` output: the table that section 2.4 carries |
| `rowpointer-carryforward.txt` | section 2.3's instrument re-read at `98d224a50` and `274d1f50cc` |
| `section-24-prose.md`, `history-row.md` | the exact blocks the splice writes into the matrix |
| `rowpointer-gate.txt` | the gate's own stdout |
| `rowpointer-ci.txt`, `rowpointer-landing-proof.txt` | server checks and the landing record, added as they run |

## How to reproduce

    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-reach.py --ref 274d1f50cc
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-splice.py --check
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-scope.py --ref HEAD --base 274d1f50cc --selftest
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-gate.py

Each is read-only apart from the files named on its own command line. The census runs `git show`,
`git rev-parse`, `git cat-file` and `git merge-base` against the repository it is called from, so it
measures a ref rather than a working tree, and it works from any checkout of this repository.

## What was measured at `274d1f50cc`

104 requirement rows; 37 of their status cells hold at least one hex-shaped token and 67 hold none; 89
tokens, 70 distinct strings, 66 after prefix forms of one sha merge. Classes: 40 on the ref, 40 branch
commits the ref does not contain, 0 non-commit objects, 9 absent from this clone. Cues: 31 commit, 12
identifier, 46 bare. Rows with every pointer on the ref: 18. Rows with none: 10, named in the matrix
prose, three of them `VERIFIED`. Commit-cued pointers: 16 on, 14 off, 1 absent. Block language: 18 cells
name a block, a refusal or a wait and all 18 are `WIRED_WRITE`; section 1 defines 8 tokens, 7 appear,
`BLOCKED_EXTERNAL` appears zero times. Naive `VERIFIED` mentions: 19 six-cell rows against 7 real tokens,
and all 15 mentions in non-VERIFIED rows are negated. 11 evidence bundles are cited from these cells and
all 11 exist at the ref. 20 hex tokens sit outside the two tables, all of them in section 2.3's table.

## Controls that ran

* `ledger-rowpointer-scope.py --selftest` plants nine mutants - a moved status token, a second edited
  requirement line, an edited requirement cell, an own history row that cites hex, a reworded history row,
  a planted CJK glyph, a tampered summary row, a reworded prose line, and an out-of-scope path - and each
  is caught by the guard that names it. The clean run reports `SELFTEST=GREEN planted=9 uncaught=0`.
* The scope guard's strongest claim is reconstruction: base matrix + this bundle's prose, table and
  history row, compared byte for byte with the committed matrix. A passing run prints
  `reconstruction=byte_identical`, which simultaneously proves no requirement cell moved, no existing
  history row moved and nothing else in the document changed.
* The gate re-runs the census twice at the same ref and compares against the committed artifacts, and it
  re-runs the splice against a temp copy of the base matrix, asserting that the reconstruction equals the
  committed matrix and that a second splice attempt exits 1 with `VERDICT=REFUSED`.
* Ref invariance: the census lines for the requirement cells are identical at the base ref and at the
  unit's head. The only lines that move are `ref=`, the history-row count 118 to 119, and the count of
  tokens outside the two tables, which rises because a subsection about pointers writes pointers down.
* Carry-forward: section 2.3's instrument reads the same output at `274d1f50cc` and at this unit's head
  (`commit_citations=10`, 7 off `main`), and 9 at `98d224a50` - the numbers that subsection published.

## Limits

* `absent from this clone` is fetch-dependent. It means this clone holds no such object, not that the
  citation is fabricated; section 3 of the section 2.3 record resolves its seven such pointers on the
  server and names their landed squashes, and this unit inherits that rather than repeating it.
* The commit-versus-identifier cue is a heuristic over the nearest cue word within 90 characters, imported
  unchanged from the landed instrument. 46 of the 89 tokens in requirement cells carry no cue word at all
  and are reported as `bare`; they are counted as pointers but not counted as commit citations.
* The unit's own prose cites six sha prefixes (`06aa8768`, `274d1f50cc`, `327de401c`, `8195bc7d4`,
  `98d224a50`, `bd9610374`), none of them a claim about a row. They are not counted by the census's
  outside scan, which reads pipe-formatted lines only; the scan's count moves from 20 at `274d1f50cc` to
  21 at this unit's head, and the single new occurrence is section 2.4's own table header naming the ref.
  Neither number touches the requirement-cell figures, which the scope guard compares line for line.
* `rowpointer-gate.txt` is the gate's own stdout and the digest leg hashes every authored path at `HEAD`,
  including that transcript. A file cannot contain its own final digest, so the transcript's line for
  itself is the version one commit earlier. This was measured for the previous unit
  (`witness-gate.txt`, where re-running at the committed transcript reproduced every line but its own),
  and the same structure applies here; every other digest line is the head's. `rowpointer-census-head.txt`
  is pinned the same way: it was produced by `--ref 65aa6d474`, the commit the transcript measures, so its
  `ref=` line names the parent of the commit that carries the file rather than resolving to a sha itself.
  Only lines that name a ref move between the two; the requirement-cell figures are identical, which is
  what the scope guard compares.
* The gate's digest leg lists the authored paths that exist at the ref it measures, so a transcript never
  carries its own final digest nor the digest of any file written after it: `rowpointer-gate.txt` omits
  `rowpointer-ci.txt`, and the `files=` count in each transcript is the count for its own measured ref,
  printed on that transcript's `digest` line. Nothing outside the matrix and this bundle appears in any
  of those listings, which is what that leg asserts.
* Nothing in this unit changes a status. The `BLOCKED_EXTERNAL` divergence and the reachability rule for
  future `VERIFIED` stamps are both the owner's decisions, recorded in section 2.4 and section 2.3.
