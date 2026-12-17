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
| `ledger-rowpointer-splice.py` | the additive insert of section 2.4 plus one section 2.1 row; `--replace` swaps the existing block for the bundle's files instead; refuses to run twice |
| `ledger-rowpointer-scope.py` | reconstruction guard plus nine planted mutants (`--selftest`); `--mode replace` with `--delta-rows 0 --delta-outside 0` measures a follow-up that swaps the block instead of adding one, and since round 3 the declared movers are read from the two refs' figures rather than only from the lines that differ |
| `ledger-rowpointer-gate.py` | seven-leg merge gate, pinned in round 2 to base `fd23c4890` with the published figures read at three refs |
| `ledger-rowpointer-landing-proof.py` | `--predict` / `--prove` by tree equality, nine claims and four controls, each claim pinned to the landing parent rather than the merge-base; `--mode replace` makes the pre-merge half valid for a swap round |
| `rowpointer-census-main.txt` | verbatim census stdout at `274d1f50cc` |
| `rowpointer-census-head.txt` | verbatim census stdout at the unit's head, kept beside the base read |
| `rowpointer-census-main.json` | same census as data, for the prose leg |
| `rowpointer-table.md` | `--emit` output: one line per pointer per row (91 lines, too wide for the matrix) |
| `rowpointer-summary.md` | `--emit-summary` output: the table that section 2.4 carries |
| `rowpointer-carryforward.txt` | section 2.3's instrument re-read at `98d224a50` and `274d1f50cc` |
| `section-24-prose.md`, `history-row.md` | the exact blocks the splice writes into the matrix |
| `rowpointer-census-landed.txt` | the census verbatim at the landing parent `10936dc0b` and at the landed squash `fd23c4890`, plus the field-by-field comparison of the two |
| `ledger-rowpointer-census-landed.py` | the generator of that transcript; it runs the census at both refs and exits non-zero unless exactly the two intended movers differ |
| `rowpointer-ci.txt` | round 1 server state: both check rollups, the commit-status contexts, and each pytest leg read as its own check-run with its duration |
| `ledger-rowpointer-ci-transcript.py` | the generator of `rowpointer-ci.txt`; reads the check-rollup and commit-status surfaces over HTTPS with retries, then each pytest leg's own check-run object |
| `rowpointer-gate.txt` | round 1 gate stdout, measured at the pre-merge head |
| `rowpointer-gate-2.txt` | round 2 gate stdout: the clean seven-leg run, `GATE=GREEN legs=7 red=0`, measured on the head that carries this record against `508f075a0` as the landing parent |
| `rowpointer-gate-2-red-prevmap.txt` | the round-2 run before that one: six legs green, `prose` red because the instrument joined its carry-forward reading with a dot (`10.7`) where the claim is written `10/7` |
| `rowpointer-gate-3.txt` | round 3 gate stdout: the same seven legs re-measured at the head that carries the replace-mode predict, `GATE=GREEN legs=7 red=0`, against the merge-base `4f632c80d` |
| `rowpointer-landing-proof.txt` | round 1's landing record: `PROVE=RED`, the instrument defect round 2 fixes |
| `rowpointer-landing-proof-repair.txt` | the repaired instrument re-run against the same landing: `--predict` over local refs, then `--prove fd23c4890`, ending `PROVE=GREEN` |
| `rowpointer-predict-replace.txt` | round 3's pre-merge proof: `--predict --mode replace --delta-rows 0 --delta-outside 0` at `fd93e3102`, ending `PREDICT=OK conditions=11 unmet=none` |
| `rowpointer-predict-mover-control.txt` | the same command declaring one section 2.1 mover instead of none: `SCOPE=RED`, `PREDICT=RED unmet=['block_swap_reconstructs_the_matrix']`, written to its own pins file |

## How to reproduce

    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-reach.py --ref 274d1f50cc
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-splice.py --check
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-splice.py --replace
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-scope.py --ref HEAD --base 274d1f50cc --selftest
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-scope.py --ref HEAD --base fd23c4890 --mode replace --delta-rows 0 --delta-outside 0 --selftest
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-census-landed.py
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-gate.py --parent 508f075a0
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-gate.py --parent 4f632c80d
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-landing-proof.py --predict --head <head> --main <main tip> --delta-rows 0 --delta-outside 0 --mode replace
    py -3 docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16/ledger-rowpointer-landing-proof.py --prove <squash> --delta-rows 0 --delta-outside 0

Each is read-only apart from the files named on its own command line. The census runs `git show`,
`git rev-parse`, `git cat-file` and `git merge-base` against the repository it is called from, so it
measures a ref rather than a working tree, and it works from any checkout of this repository. The gate
measures `HEAD` against the constants at the top of the file (`274d1f50cc` published, `10936dc0b` parent,
`fd23c4890` base) and against whatever `--parent` resolves to at launch (default `origin/main`), printing that
sha in its own header so a reader can tell which landing parent the four edit-measuring legs diffed against. The landing proof compares `--prove`
against the pins `--predict` writes, so the claims are made before a merge and checked after it; round 1
pinned those claims to the branch's merge-base, which is the defect round 2 repairs.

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

## Round 2: the landing proof repaired

Round 1 merged as `fd23c4890` with all seven gate legs green, but the landing proof came back
`PROVE=RED claims=8 failed=5 controls=[False, False, True, True]` (`rowpointer-landing-proof.txt`). That
red belongs to this bundle, not to the matrix: the instrument pinned every claim to the branch's own
merge-base `274d1f50cc`, while #2514 actually merged on top of `10936dc0b`, another line's squash that had
already edited the same matrix. Its `content` leg compared requirement lines to the base instead of to the
landing parent, its `blobs` leg asserted that the landed matrix equalled the branch head's blob when the
merge product was inevitable, its `census` leg compared the 89 tokens published at `274d1f50cc` with the
108 the landed ref reads, and the `superseded_blob` control asserted an identity that supersession had
already broken. `PROVE=RED` therefore did not mean the unit was unproven - it meant the prover was wrong,
and until it was repaired the landing was not closed from the proof side either.

What the red evidence did establish, and what round 2 keeps: `main`'s delta against the merge-base is
another unit's, not this one's. The census at the landing parent and the census at the landed squash
(`rowpointer-census-landed.txt`) agree on every requirement-cell figure - 104 rows, 37 rows carrying a
pointer, 108 tokens, classes 43/51/2/12, 17 rows fully reachable - and differ on exactly two lines, the
section 2.1 row count 119 to 120 and the tokens outside the two tables 20 to 21, both of them this unit's
own insert. Twelve fields move between the merge-base and the landing parent, which is the drift section
2.4 exists to measure; none of that drift is this unit's doing.

The repaired instrument (`ledger-rowpointer-landing-proof.py`) pins nine claims instead of eight: `parent`
now records measured-main-as-observed at `--predict` and states whether that parent's matrix blob already
differed from the base's; `blobs` compares the bundle paths to the head and the matrix to the blob
`git merge-tree` predicted; `content` compares six-cell requirement lines to the landing parent; `census`
compares parent against landed with `--delta-rows`/`--delta-outside` declaring the intended movers; a new
`published` claim re-reads the ref section 2.4 prints its absolutes from, so no figure in the subsection
is taken on trust from prose; and `carryforward` compares section 2.3's published figures rather than its
whole stdout, folding the `commit_citations_not_on_<ref>` field name that can never match across two refs.
`--predict --head <sha> --main <sha>` needs no open pull request, which is what let the fix be
regression-tested against #2514 itself: `PREDICT=OK`, then
`PROVE=GREEN claims=9 failed=0 controls=[True, True, True, True]`
(`rowpointer-landing-proof-repair.txt`). Both must-trip controls still trip - forging a digest catches the
blob leg, planting a status-token move catches the shape leg - and the `superseded_blob` control now
reports `landed==merged=True landed==head=False` instead of demanding the impossible identity.

The first full round-2 gate run returned `GATE=RED legs=7 red=2`, and both reds belonged to the
instruments' own string handling rather than to the matrix. `determinism` read this bundle's landed
transcript as though every quoted field began its own census line: six of them share one
(`rows_with_pointer_in_status_cell=37 tokens=108 distinct_objects=87 prefix_merged_groups=83`), so the
generator published an `<absent>` placeholder where a figure belonged and the leg then asked the census at
`fd23c4890` to print that placeholder back. `prose` searched a hard-wrapped block for contiguous needles, so
the four landing-parent claims that span a wrap read as absent; it matched a field name that section 2.3's
instrument publishes against this unit's census, which can never agree; and it tested the plus-one mover rule
with a word-character-only prefix match on field names that contain dots, which never matches. The generator
now groups fields by the census line that publishes them and fails on an unlocated field, the leg checks the
transcript's own verdict markers instead of trusting them, the prose block is searched with whitespace
folded, a `prev:` claim is verified against section 2.3's instrument at the ref it is quoted for, and both
regexes accept dotted names - the scope guard carried the same pattern bug and was fixed with it. That run is
kept under its own name as `rowpointer-gate-2-red-prevmap.txt`, and the published `rowpointer-gate-2.txt` is
the clean run of the repaired instruments; two still earlier attempts are recorded nowhere because they
measured files or refs that no longer match this head, and a 17:47 attempt was truncated by the harness time
limit, wrote a header and no verdicts, and is parked outside the repository rather than published as evidence.

The subsection itself was reworded through `--replace`, and its invariance sentence now names the
ref-pinned figures rather than claiming the unit's insert left every number alone. Measured against the
commit this round lands on - `508f075a0`, which carries #2480's SC-32 landing - the swap is 76
lines out and 87 in, `numstat` reads +23/-12, the matrix goes 658 to 669 lines, and all 137 six-cell
requirement lines and 122 four-cell history lines are byte identical. Measured against `fd23c4890` instead,
`numstat` reads +25/-14 and each of those two lists differs by exactly one line: the TOOLS-005 requirement
cell and the TOOLS-005 history row, both of them #2512's edit, neither of them this unit's. That contrast is
why the gate now takes a `--parent` and diffs the four edit-measuring legs (splice, prose's own-swap check,
scope, digest) against it - measuring an edit against the ref the branch was cut from books another unit's
matrix line as this unit's drift, which is the round-1 landing-proof mistake in gate form. The published
pins stay pinned where the prose points: `274d1f50cc` for the absolutes, `10936dc0b` and `fd23c4890` for the
parent-to-landed pair, and section 2.3's instrument at four refs for the carry-forward.

Re-pointing that measurement from `92ad02a03` to `508f075a0` changed no figure because the matrix blob is the
same object at both refs (`2c9be27d680c21f6450f7b376f43ab689d1c6f5d`): main moved twice after this branch was
last rebased, by #2515's deploy audit and #2480's SC-32 landing, and neither touched the matrix. The gate's
`--parent` was still re-resolved and printed in the transcript header rather than inherited from prose, which
is what caught the second discarded attempt.

Round 2's published run ends `GATE=GREEN legs=7 red=0` - compile, shape, determinism, splice, prose, scope and
digest all green, `digest files=14 out_of_scope=none`, one path more than round 1 because the red transcript
is now itself an authored evidence file. Its `prose` line reports `claims=16 paired=15 unverified=none
ref_invariant=True landed_pair=tokens_outside_the_two_tables:20->21; section_2.1_rows_at_ref:119->120
parent_drift=80`, where the drift count is how far section 2.4's census output moved between `fd23c4890` and
`508f075a0` across three other units' landings. Getting that leg green took one further repair, again in the
instrument's own string handling: the carry-forward map joined its two figures with a dot, so it held `10.7`
where a `prev:` claim is written in the census's `10/7` form, and the comparison could never hold even though
the same run's `carryforward` field showed `10/7` at three refs and `9/7` at the fourth. The map now uses the
separator the claims use, and a `prev:` claim naming a ref with no reading fails as
`prev_claim_without_reading_at_<ref>` instead of quietly comparing against a missing key. That the repaired
comparison still discriminates was shown before the published run by planting one wrong want in the shipped
file: the leg reported `prev_reading_at_10936dc0b=10/7_want=10/8` and exited 1, and the instrument was
restored byte for byte - sha256 truncated to 16 hex characters, `0f8f97f467d8c2f3` before the mutant and the
same value after the restore - so the published transcript measures the shipped instrument.

Server state for round 1 is recorded in `rowpointer-ci.txt`: at the gated head `03d53d86956` and again at
the landed squash `fd23c489082`, all eight check runs are `completed/success` - including the three pytest
legs `test (3.11)`, `test (3.12)` and `test (3.13)` - with the Vercel deployment status `success`. The
legs were also read individually, because a rollup row can read green on this host while the job executed
no steps; each took between 850 and 980 seconds on the head and between 865 and 971 seconds on the landed
squash, so all six runs did work.

## Round 3: the pre-merge proof made replace-aware

Round 2 left the merge gate green and `--prove` repaired, but the pre-merge half still refused the round:
`--predict` ended `PREDICT=RED` at `4aac4262e` while every fact it printed was healthy - `merge_tree_clean=True`,
`out_of_scope=none`, the landing parent's matrix blob equal to the base's, section 2.3's carry-forward reading
of 10 citations with 7 off `main`. The failing term was the instrument's own `matrix_deleted == "0"` claim,
which belongs to an additive round: a follow-up that swaps the existing section 2.4 block deletes the lines it
replaces by definition. The verdict also named no reason, so a reader could not tell a stale assumption from a
blocked merge.

`--predict` now takes `--mode insert|replace`, prints the name of every unmet condition, and for a replace round
hands the delete-claim to this bundle's reconstruction guard: the base matrix plus the bundle's prose, table and
history row, rebuilt and compared byte for byte with the committed matrix. That is a stronger claim than "nothing
was deleted" - it shows the deletions are exactly the block being swapped and that no requirement cell or existing
history row moved with them. The guard runs between the merge-base and the head, and the leg prints whether the
landing parent's matrix blob is the same object as the base's; where it is, the reading transfers to the parent
untouched.

Repairing that leg exposed a second instrument defect, in the guard itself. Declaring one section 2.1 mover - a
row this unit's swap does not add - still ended `SCOPE=GREEN`, because both mover checks ran only over the census
and shape lines that differed, and a swap that moves nothing leaves both diff lists empty. The guard now reads
`section_2.1_rows_at_ref`, `tokens_outside_the_two_tables` and the shape report's `history_rows` from the base and
ref figures unconditionally, and a declared field it cannot locate fails by name instead of passing silently. The
published control (`rowpointer-predict-mover-control.txt`) shows the repaired check discriminating: `REJECT
shape_history_moved_by_0_want_1:120->120`, `REJECT census_history_moved_by_0_want_1:120->120`, `SCOPE=RED`, the
leg reporting `mode=replace conditions=11 unmet=['block_swap_reconstructs_the_matrix']`, and `runner_exit=1`. The
correct declaration at the same head ends `PREDICT=OK conditions=11 unmet=none` with `runner_exit=0`
(`rowpointer-predict-replace.txt`), and both runs name the instrument that produced them:
`instrument_sha256_16=6a748adbfaed8a32`.

Figures for the published pre-merge run: head `fd93e3102`, measured `main` `4f632c80d`, which is also this
branch's merge-base after the round-3 merge, so `main_moved_past_base=False`; 15 changed paths and
`out_of_scope=none`; matrix delta `+23/-12`; matrix blob `2c9be27d680c` at both base and parent and
`029d79c8814a` at the head, which is the blob `git merge-tree` predicts for the merge
(`predicted_tree=66eaef9cea48`); `section_2.1_rows_at_ref=120` and `tokens_outside_the_two_tables=21` at the
parent against declared movers of 0 and 0; `census_base_to_parent_drift=0 none`. `main` moved twice more between
round 2's gate run and this one, to `48a0738c7` and then `4f632c80d`, and neither move touched the matrix, which is
why the gate re-resolves its parent at launch rather than inheriting it from prose.

Seven legs re-measured at that head (`rowpointer-gate-3.txt`, `head=8e87fd952`, `parent=4f632c80d`, resolved by
the runner as the merge-base and printed beside main's tip so a reader can see the two were the same object at
launch) end `GATE=GREEN legs=7 red=0`: `compile files=10 all_parse`, `shape exit=0 missing=none`, `determinism
twice_identical=True matches_committed=True sha256_16=9e309e8581b211fd`, `splice idempotent=True
insert_refused=True identical_to_head=True`, `prose claims=16 paired=15 unverified=none ref_invariant=True
parent_drift=80` with the four carry-forward readings unchanged, `scope scope_exit=0 selftest_exit=0 planted=9
uncaught=0`, `digest files=17 out_of_scope=none`. The scope leg is the one the round-3 fix could have broken: it
runs the guard with the same 0-and-0 declaration the pre-merge proof now pins, so the leg passing means the
unconditional mover reading agrees with the diff-loop reading it replaced, and the selftest still catches each of
its nine mutants. The parent here is `4f632c80d`, main's tip and this branch's merge-base in the same commit,
which is the case round 2 could not assume.

The pins `--prove` reads come from the last `--predict`, and that has to run against the exact commit the pull
request ends on; a transcript of the final run cannot live inside the commit it measures. The published pair
therefore documents the head that carried the repaired instruments, and the final head's `PREDICT` line, the merge
sha and the `PROVE` line are recorded on the pull request as they are produced.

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
  what the scope guard compares. `rowpointer-gate-2.txt` is pinned the same way and to the same extent: its
  `head=` line names `afdc1dabe`, the commit the run measured, while the commit that carries the transcript is
  that commit's child, so its `audit` digest line is the blob from before this round's wording and its
  `files=14` count excludes the transcript itself. That listing cross-checks the mutant control from the other
  side: its line for `ledger-rowpointer-gate.py` is `0f8f97f467d8c2f3`, the same truncated sha256 the restore
  reported, so the published run measured the shipped instrument and not the planted one.
  `rowpointer-gate-3.txt` is pinned identically: it names `head=8e87fd952`, the commit its legs measured, and is
  carried by that commit's child, so its `files=17` count is the authored set before the transcript itself and
  before the round-3 wording it is committed with; every other digest line in it is the measured head's.
* The gate's digest leg lists the authored paths that exist at the ref it measures, so a transcript never
  carries its own final digest nor the digest of any file written after it: `rowpointer-gate.txt` omits
  `rowpointer-ci.txt`, and the `files=` count in each transcript is the count for its own measured ref,
  printed on that transcript's `digest` line. Nothing outside the matrix and this bundle appears in any
  of those listings, which is what that leg asserts.
* A declared mover is only evidence when the check runs whether or not anything moved. Round 3 found the scope
  guard comparing `--delta-rows`/`--delta-outside` inside the loops over census and shape lines that differed,
  which is vacuous for exactly the no-mover case a replace round needs; the guard now reads those figures from
  both refs directly, and the wrong-declaration control in `rowpointer-predict-mover-control.txt` is what shows
  the comparison discriminates rather than merely passing. The same rule governs `--predict`'s verdict: it names
  the condition it could not meet, because a red that explains nothing cannot be triaged against the merge it
  claims to precede.
* Nothing in this unit changes a status. The `BLOCKED_EXTERNAL` divergence and the reachability rule for
  future `VERIFIED` stamps are both the owner's decisions, recorded in section 2.4 and section 2.3.
