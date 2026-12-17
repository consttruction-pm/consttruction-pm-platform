### 2.4 Requirement-row pointer reachability on `main`
Section 2.3 measured the pointers that section 2.1's status-update rows carry. A requirement row's
claim lives one table earlier, in that row's own status cell: "WIRED_WRITE (stamped on the merged tree
`8195bc7d4`: ... landed on main as the squash `327de401c` ...)". `ledger-rowpointer-reach.py` in
`docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/` measures those cells with the
rules the earlier unit published: it imports the parser, the four reachability classes and the
cue-word heuristic from the landed `ledger-witness-reach.py`, so both halves of the matrix are judged
by one set of rules rather than two, and it reads the status vocabulary from section 1 of this same
document instead of a hardcoded list. It also reads the matrix with `git show`, so it measures a ref.
The figures below are its verbatim output at `274d1f50cc`, the commit this unit branched from
(`rowpointer-census-main.txt`), where `on main` means "an ancestor of that ref".
Of the 104 requirement rows, 37 status cells hold at least one hex-shaped token, 67 hold none. Those
37 cells hold 89 tokens - 70 distinct strings, 66 after the short and long forms of one sha are merged,
since THR-002 cites `bd9610374` and its 40-character form in the same cell. Forty tokens resolve to
commits the ref contains, 40 are pull-request branch commits that `main` does not contain, 9 are
objects this clone does not hold, and none is a git object that is not a commit: unlike section 2.1,
no status cell cites a tree or blob digest. Eighteen of the 37 rows have every pointer on `main`.
10 have no pointer the ref can resolve at all - WS-004, WS-005, WS-008, WS-009, ACT-017, ACT-020,
ACT-021, PRJ-001, REL-001, ISSUE-002 - and three of those ten are stamped `VERIFIED`: WS-008, ACT-020
and ACT-021. Of the 31 tokens whose nearest cue word marks them as commits, 16 are on `main`, 14 are
branch commits `main` does not contain and 1 is an object this clone does not hold, so the same
asymmetry section 2.3 found in the changelog holds inside the requirement table.
That matters for the rule section 2.3 leaves open. A `VERIFIED` stamp resting on a `Code <sha>` cell is
reproducible only while the pull-request ref that holds that sha survives on the server; the difference
between the two halves is that in the requirement table the unreachable pointer is the row's evidence,
not a line of history. WS-001, which is also `VERIFIED`, cites `06aa8768` and that commit `main`
contains, so the exposure is per row rather than per stamp. The decision the owner still has to make -
whether a future `VERIFIED` stamp may cite only a commit a clone of `main` resolves, or must also name
the pull request and its landed squash - now has both costs measured: 7 unreachable commit citations in
the section 2.1 rows behind the seven `VERIFIED` stamps, and 15 unreachable commit citations in
requirement cells (14 branch commits and one absent object), where 49 of the 89 pointers in those cells
fail to resolve once bare citations and absent objects are counted too.
The census also reads this document's own vocabulary. Section 1 defines 8 status tokens, 7 of them
appear in the requirement table, and `BLOCKED_EXTERNAL` appears zero times. Meanwhile 18 status cells
describe being blocked, refused, or waiting - the cue counts are "block" 11, "refus" 5, "pending" 1 and
"owner decision" 1 - and all 18 are stamped `WIRED_WRITE`. Read together, the matrix carries its blocked
state in prose rather than in the token, so a query for blocked rows returns none while the rows that
name a block are counted as ordinary open work. This subsection documents that divergence and changes
no token: moving a row between `WIRED_WRITE` and `BLOCKED_EXTERNAL` is the owner's call, and since both
tokens count as open, the open and closed totals are the same either way.
Two counting facts belong to the instrument, not to the matrix, and both are measured rather than
assumed. A plain grep for `VERIFIED` over six-cell rows matches 19 rows, not 7: twelve open rows name the
word in their own status cell, and all 15 of those mentions sit behind "not" or "never", so the naive
count over-states rather than under-states. The census therefore takes the status token as the cell's
first word, which is also what the shape verifier in `line3-ledger-reconcile-2026-12-16` does. And the
20 hex-shaped tokens the census finds in pipe-formatted lines outside these two tables at `274d1f50cc`
are not stray citations: all of them sit in the section 2.3 table this document carries, which is a pointer
inventory by design. The class
`absent from this clone` is fetch-dependent in a way the ancestry class is not - it means this clone holds
no such object, not that the object was fabricated; section 2.3 resolved its seven such pointers on the
server and named their landed squashes, and this subsection inherits that resolution rather than
repeating it.
This unit is self-counting and edits nothing it measures. It added section 2.4 and one section 2.1 entry,
which cites no hex token; it touched no requirement cell and no existing history row. That invariance is
measured against the commit the merge landed on top of, not against the branch point: `main` had moved by
the time the pull request was squashed, and the landing parent already carried another line's matrix edit.
Re-running the census at that parent and at the landed squash (`rowpointer-census-landed.txt`) gives the
same 104 requirement rows, the same 37 rows with a pointer, the same 108 tokens and the same
43/51/2/12 classes at both refs, with exactly two lines moving by intent: the section 2.1 row count goes
from 119 to 120, and the count of tokens in pipe-formatted lines outside the two tables goes from 20 to
21, the extra one being this subsection's own table header naming the ref it measured.
`ledger-rowpointer-scope.py` compares the census lines at those two refs the same way and fails if any
requirement-cell figure moves. The figures printed above stay the `274d1f50cc` reading, and the landing
proof re-reads that ref rather than trusting this text: 89 tokens, the 40/40/0/9 classes, 18 rows fully
reachable. At the landing parent the same command reads 108 tokens from the same 37 rows - 43 pointers the
ref contains, 51 pull-request branch commits it does not, 2 objects that are git objects but not commits,
12 objects this clone does not hold - and 17 rows fully reachable. The gap is not this unit's insert:
between `274d1f50cc` and the landing parent another line stamped a requirement row and cited its own
pointers, which is exactly the drift this subsection exists to measure. It is recorded here so that a
reader of `main` can tell which ref each number belongs to, and so the next landing that moves a cell
shows up as a changed reading instead of a stale claim. Re-running section 2.3's instrument
reads 9 commit citations with 7 unreachable at `98d224a50` and 10 with 7 at `274d1f50cc`, at the landing
parent and at the landed squash - the numbers that subsection published (`rowpointer-carryforward.txt`).
The table is `--emit-summary` output, so it can be reproduced at any ref with one command; re-running it
against the same ref is byte-identical.
