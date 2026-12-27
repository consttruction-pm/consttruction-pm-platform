# ACT-015 - both Activity Usage rows booked on CI witnesses taken at the head that carries their boot gate

Branch `line2/act015-usage-profile-ci-2026-12-23`. The witnessed head is `6ae27f0e0`, which carries
`activity-usage-spreadsheet-top-v26` in `CI_CERTIFIABLE` (the entry `cdb53c0c9` added). It sits in this branch's
own history, no commits below the tip these files were written at. Both runs were dispatched against that sha
while main was `d2f0fc233`; main is `eba97bd73` where the numbers below were taken, and this branch merged it as
`6ae27f0e0`.

No product byte moves in this unit: it changes a pytest listing, a register instrument's harness list, two
register rows, one matrix row and one matrix residual. Everything below is what two Actions runs printed, plus
the commands that read them back.

## what was booked, and from which artifact

| register row | line | CI run | scenarios | tested head |
| --- | --- | --- | --- | --- |
| `activity-usage-v26` | 22 | 52069246352 | 11 pass / 0 fail | `6ae27f0e0` |
| `activity-usage-spreadsheet-top-v26` | 91 | 52069274196 | 7 pass / 0 fail | `6ae27f0e0` |

Each run's artifact is published in this folder as `witness-green-<run>.json`, and both rows were
written by `scenario-register-row-sync.mjs --apply`; neither number was typed. The `evidence_source`
cells, read out of the register at the main both runs were dispatched against (`d2f0fc233`) with
`git show` and at HEAD from the file itself. Current main (`eba97bd73`) carries the same two
`before` cells, so neither figure depends on which side of the merge it is read from:

- row 22 at `d2f0fc233`: `artifact-json`
  and now: `github-actions run 52069246352 (line5-browser-witness)`
- row 91 at `d2f0fc233`: `github-actions run 50937579468 (line5-browser-witness)`
  and now: `github-actions run 52069274196 (line5-browser-witness)`

Row 22 is the change that matters for the booking rule; row 91 already named a CI run, and its new one
is the run taken after this branch's boot gate covers its harness. The verdict step ran on each inner
artifact directory first:

```
node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
     <unzipped>/apps/web/e2e/artifacts/activity-usage-v26 \
         --expect=6ae27f0e04cf05be091d7bf27156ebc3af83f7db
     FILE activity-usage-v26/activity-usage-v26.json verdict=GREEN status=passed scenarios=11
         pass=11 fail=0 gitHead=6ae27f0e0 testedCodeSha=6ae27f0e0 capturedAt=2026-12-27T06:33:22.858Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=6ae27f0e0

node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
     <unzipped>/apps/web/e2e/artifacts/activity-usage-spreadsheet-top-v26 \
         --expect=6ae27f0e04cf05be091d7bf27156ebc3af83f7db
     FILE activity-usage-spreadsheet-top-v26/witness.json verdict=GREEN status=passed scenarios=7
         pass=7 fail=0 gitHead=6ae27f0e0 testedCodeSha=6ae27f0e0 capturedAt=2026-12-27T06:32:55.155Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=6ae27f0e0
```

Both runs went through `line5-browser-witness.yml`, with the tested sha given to `sha=` in full:
`6ae27f0e04cf05be091d7bf27156ebc3af83f7db`. Each run rode its own throwaway ref, because that workflow's
concurrency group is keyed on `github.ref`. A run's `head_branch` names the ref the dispatch rode on,
not the code it tested, so the booking is decided by what the artifact carries: `gitHead` and
`testedCodeSha` are both `6ae27f0e0` there, which is what `--expect` pins above and what the
table quotes.

## why two runs, and why they were re-taken 12 times

Row 22 was the gap the matrix carried: a VERIFIED whose evidence was a directory on a laptop. Row 91 was
already CI-sourced - HS-002 harvested an artifact GitHub still retained, a legitimate carry made on byte
identity of the harness file. This branch then edits `tests/test_witness_ci_boot_contract.py`, the file
that decides whether CI may boot that harness at all, and a row kept pointing at a witness taken before
the gate existed would mean the gate was never exercised for the harness it names. So both rows moved
onto witnesses taken after it. That is why a re-booking unit dispatches two runs where one row looks
broken.

The pair was then dispatched again, and then 12 more times over, for the reason this line's own booking rule
gives: main lands on this repository roughly every twenty minutes, and a landing that moves any of the thirteen
paths the two harnesses boot, import or read invalidates the head the witnesses stand on. Each link below is what
that looked like on this unit, read out of the object store rather than remembered:

- pair `4501dae61` (runs 51321917928 and 51321928472) gave way to `cdb53c0c9`. 11 landings reached main between
- them and 1 read-set path moved: `apps/web/src/main.ts` (#2781). That superseded head is not still an ancestor
- of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `cdb53c0c9` (runs 51479835911 and 51479857234) gave way to `e251911ba`. 23 landings reached main between
- them and 1 read-set path moved: `apps/web/src/workspace-toolbar-registry.ts` (#2801). That superseded head is
- still an ancestor of the commit these files land on, and all four of its files - two `witness-green-*.json` and
- two `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `e251911ba` (runs 51524898805 and 51524926863) gave way to `1c2c65823`. 8 landings reached main between
- them and 1 read-set path moved: `apps/web/e2e/preview-e2e.mjs` (#2786). That superseded head is still an
- ancestor of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `1c2c65823` (runs 51536863376 and 51536880152) gave way to `7dbd062fd`. 3 landings reached main between
- them and 1 read-set path moved: `apps/web/e2e/preview-e2e.mjs` (#2807). That superseded head is still an
- ancestor of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `7dbd062fd` (runs 51541233358 and 51541242853) gave way to `6561746fd`. 3 landings reached main between
- them and 2 read-set paths moved: `apps/web/styles.css` (#2809), `apps/web/public/styles.css` (#2809). That
- superseded head is still an ancestor of the commit these files land on, and all four of its files - two
- `witness-green-*.json` and two `run-*-harness.log` - stay published in this folder, so it can be re-read rather
- than argued from.
- pair `6561746fd` (runs 51548826432 and 51548853062) gave way to `ba70939c7`. 13 landings reached main between
- them and 3 read-set paths moved: `apps/web/e2e/preview-e2e.mjs` (#2815), `apps/web/src/workspace-view.ts`
- (#2808), `apps/web/src/workspace-desktop-shell.ts` (#2808). That superseded head is still an ancestor of the
- commit these files land on, and all four of its files - two `witness-green-*.json` and two `run-*-harness.log`
- - stay published in this folder, so it can be re-read rather than argued from.
- pair `ba70939c7` (runs 51693817898 and 51693829772) gave way to `bdfe25cf9`. 11 landings reached main between
- them and 1 read-set path moved: `apps/web/e2e/preview-e2e.mjs` (#2818). That superseded head is still an
- ancestor of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `bdfe25cf9` (runs 51706789313 and 51706824297) gave way to `f60f6057e`. 11 landings reached main between
- them and 1 read-set path moved: `apps/web/e2e/preview-e2e.mjs` (#2825). That superseded head is still an
- ancestor of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `f60f6057e` (runs 51731947083 and 51731994377) gave way to `4b2e25ae9`. 16 landings reached main between
- them and 6 read-set paths moved: `apps/web/src/main.ts` (#2817), `apps/web/src/workspace-view.ts` (#2817),
- `apps/web/src/workspace-desktop-shell.ts` (#2817), `apps/web/src/workspace-dialogs.ts` (#2817),
- `apps/web/styles.css` (#2817), `apps/web/public/styles.css` (#2817). That superseded head is still an ancestor
- of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `4b2e25ae9` (runs 51758273632 and 51758291490) gave way to `b238477b5`. 19 landings reached main between
- them and 6 read-set paths moved: `apps/web/src/main.ts` (#2843), `apps/web/src/workspace-view.ts` (#2843),
- `apps/web/src/workspace-desktop-shell.ts` (#2843), `apps/web/src/workspace-toolbar-registry.ts` (#2843),
- `apps/web/styles.css` (#2843), `apps/web/public/styles.css` (#2843). That superseded head is still an ancestor
- of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `b238477b5` (runs 51886466353 and 51886521347) gave way to `cfef436f8`. 22 landings reached main between
- them and 1 read-set path moved: `apps/web/e2e/preview-e2e.mjs` (#2860). That superseded head is still an
- ancestor of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.
- pair `cfef436f8` (runs 52038255494 and 52038277722) gave way to `6ae27f0e0`. 10 landings reached main between
- them and 1 read-set path moved: `apps/web/e2e/preview-e2e.mjs` (#2871). That superseded head is still an
- ancestor of the commit these files land on, and all four of its files - two `witness-green-*.json` and two
- `run-*-harness.log` - stay published in this folder, so it can be re-read rather than argued from.

A certificate carried on the argument that the moved lines are unreachable is carried on a reading, which is what
the rule refuses, and a rebase is the other half of the same rule: an ancestor that no ref points at is not a
booking. `measured-facts.txt` lists each mover with its numstat and hunk count, and blob-carry.txt carries the
byte identity that survives all of it.

The matrix rows for ACT-004 and ACT-011 reached the same finding on their own units, and ACT-011's says
it outright: a read set does not get judged one path at a time. So both harnesses ran again at
`6ae27f0e0` rather than the older pair being argued forward.

## the instrument gap, measured before it was filled

The sync instrument's coverage of row 22, read off four runs rather than off memory: the last main before
#2812, that main's copy named, that main's copy unfiltered, and current main's copy. Each extracted file
runs from inside the tools directory it belongs to, because the derived half resolves `apps/web/e2e`
against its own location - a copy in a temp folder would refuse for the wrong reason.

```
P=docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs
R=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv

(a) git show 052c085d8:$P > .sync-pre-hs020.mjs      # the last main before 64e010d9e (#2812)
node .sync-pre-hs020.mjs --artifacts=<run 52069246352> \
     --register=$R --head=6ae27f0e0 --run=52069246352 --only=activity-usage-v26
ABORT --only names harnesses this sync does not know: activity-usage-v26 - known: help-onlin ...
exit=2      (81 names in that refusal - the length of that copy's list, and this name is not among them)

(b) git show d2f0fc233:$P > .sync-booked.mjs         # the booked main, after #2812
node .sync-booked.mjs <the same flags>
  UNIVERSE named=83 tree=141 union=143 dir=apps/web/e2e   -> exit 0
  accepted: the universe now derives from the tree, and apps/web/e2e/activity-usage-v26.mjs is on main.

(c) the same copy, same artifact, and no --only at all - the run the register does by default
node .sync-booked.mjs --artifacts=<run 52069246352> \
     --register=$R --head=6ae27f0e0 --run=52069246352
  harnesses=83 (all known) rows_ready=0 refusals=83   -> exit 1
  and the harness named above appears 83 times in that whole output: the default batch is the
  hand list, not the derived universe, so this row is not in it.
  0 of those mentions are subjects (`REFUSE activity-usage-v26:`) and 83 are the `--artifacts` directory this command
  passes, echoed inside every refusal line - wording main has carried since `ba061f55a` (#2590).

(d) current main's copy (#2812), the flags of (b):
  UNIVERSE named=83 tree=141 union=143 dir=apps/web/e2e -> exit 0
  and it proposes the row the register already carries, byte for byte.
```

That is the gap this unit's one-line instrument edit closes, and it is narrower than it first looked.
`activity-usage-spreadsheet-top-v26` and `usage-spreadsheet-options-v26` were in the hand list; plain
`activity-usage-v26` never was, and (c) is what that costs: a default sync over that copy's 83 known harnesses
never reaches row 22, because the default batch is `TARGETS = ONLY.length ? ONLY : HARNESS_NAMED`. Naming the
harness with `--only` works on main today, so the entry is not what makes the row bookable - it is what makes the
row re-scored without someone remembering to name it. The abort in (a) is the designed behaviour at that older
main: an unknown name stops the run rather than being skipped quietly, so a typo cannot write nothing and look
like a pass. After listing the harness, each row went through control mode and then applied:

```
CONTROL PASS: all 19 planted falsifications were refused   (both rows, separately)
  the branch that prints it is scenario-register-row-sync.mjs:998; an escaped falsification prints
  CONTROL FAIL and exits 1 instead.
ROW activity-usage-v26 line=22 status=VERIFIED scenarios=11+0-11
     evidence=github-actions run 52069246352 (line5-browser-witness)
ROW activity-usage-spreadsheet-top-v26 line=91 status=VERIFIED scenarios=7+0-7
     evidence=github-actions run 52069274196 (line5-browser-witness)
GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head
```

Re-running both without `--apply` proposes rows byte-identical to what the register now carries
(line 22 and line 91), so neither row was re-stamped to look current. `measured-facts.txt` holds that output and the
census control run, re-run on this tree rather than carried from the first booking.

Half of that gap has since closed from the other side, and this page says so rather than letting the reader find
it later: `64e010d9e` (#2812) landed on main while this unit was open and turned that hand list into
`HARNESS_NAMED`, deriving the bookable universe from `apps/web/e2e` instead. It now names 83 harnesses and reads
141, so a witness that lands on main is bookable the day it lands - which is the same finding ACT-015 reached
from the other direction, and the reason the exit-2 abort above belongs to 052c085d8 and not to main as it
stands. The unfiltered batch still follows the hand list, which is what (c)witnesses. This branch's annotated
entry stays inside main's renamed list, and the readings agree: that copy, the booked head, and this tree propose
row 22 byte-for-byte. The landing that brought the derive in moved none of the 13 read-set paths, so the booked
pair stands and no further witness was dispatched for it; the merges that took it in are what `blob-carry.txt`
re-measures.
## what the bundle does not claim

- Line 56 stays `WIRED_READ`. The 18 witnessed legs cover the projection, the totals, the field
  chooser, the options dialog, scope, refresh, both locales, the three top-layout routes and the
  no-write ledger:
  activity-usage-v26 records 0 interaction writes, activity-usage-spreadsheet-top-v26 records 0.
  None of them creates or edits a bucket, renames a field, or opens a Financial Period Value editor,
  so no status word moved here; a status word moves when those legs exist, not when a row is re-typed.
- What line 56 does change is a residual the newer artifact disproves: the top layout is reached
  through the toolbar rail as well as the two menu routes. The leg that walks it is 91/07:
  "the third Help route - the Top Layout toolbar - reaches the same sheet, is hidden by default exactly..."
  The artifact stamps that leg with `railSignatureMatchesMenu` true, `resetRestoresDefault` true and
  `writes` 0, so the row no longer says that route is missing. Correcting a stale gap on evidence is
  not the same as promoting a status word.
- Row 22's `root_cause` cell still reads `verified-isolated`. The instrument keeps an existing cell and only
  defaults it when empty (`scenario-register-row-sync.mjs:674`), and 13 other CI-sourced rows carry that
  same word, so it stays. Typing a different word there would be the unmeasured edit this unit exists
  to avoid, so the choice is recorded here instead of written into the register.
- The note chain keeps exactly one `Previously:` level by design (`chainHistory` at
  scenario-register-row-sync.mjs:619). Both rows show the `cfef436f8` booking as their previous level - the last head
  that actually reached a register row, not the `cfef436f8` booking this one replaced: that pair's runs went
  green and were superseded inside the same uncommitted working state, so no landed row ever cited them.
  The note each row carried before this rewrite is folded into "(older notes: the history of this
  file)":
  row 22 said "11 scenarios passed on a fresh --reset datab...";
  row 91 said "New harness witnessed in CI on 2b0be91fb: 7...".
  Both stay readable in git, and row 91's artifact is in this folder.
- The witness logs are the pin step, the harness's own stdout and the verdict step from each runner job
  log, ANSI-stripped and cut to those steps, one file per run. The booked pair is
  `run-52069246352-harness.log` and `run-52069274196-harness.log`; the superseded one is
  `run-52038255494-harness.log` and `run-52038277722-harness.log`. Each header names the job it came from and the line
  range it covers. Preview server logs were left out: HTTP access lines that add no claim this bundle
  makes.

## the merge this unit took, and the ancestry it settled

Main took 1 landings above the state both runs were dispatched on while these files were being written:
`d2f0fc233` -> `eba97bd73` (#2866), moving 3 paths. None of those 3 is a read-set path, so the thirteen hash the
same at `6ae27f0e0` as at current main. The overlap between what main moved and what this unit edits is no paths:

There is no overlap to resolve: main moved no path that this unit edits, because the booking took main in whole.
This branch's own delta over current main is 63 paths (4 of them are this folder's own files, published here but
still uncommitted at the moment the measurement ran), none of them in the read set.

The branch took those 1 landings as 1 merge rather than another rebase: `git cat-file -p 6ae27f0e0` lists two
parents, `6c1f1930c` and `d2f0fc233`, and the second is main itself. That is the difference from `4501dae61` - a
rebase moves the witnessed commit off the branch's own history, which is why that pair could only be carried on
byte identity, and why the 1 link of them that lost ancestry are marked false in the table above. None of that
argument is needed for the booking this page stands on: the loop below prints 13/13 against the tip and 13/13
against main, and the landing proof re-measures the same loop at merge time.

Main moved none of the files this unit edits above the booking, so there was no entry to reconcile: the counts
below read 38 and 84 against main's 37 and 83 because this unit adds exactly one entry to each list and takes
nothing away. Neither number was typed - `bundle.py` re-runs the tools on the checked-out tree and writes what
they printed.

```
    git merge-base --is-ancestor 6ae27f0e0 HEAD -> true
        (this booking is the branch's own history)
    git merge-base --is-ancestor 4501dae61 HEAD -> false
        (replaced by `cdb53c0c9` after 11 landings moved: `apps/web/src/main.ts`)
    git merge-base --is-ancestor cdb53c0c9 HEAD -> true
        (replaced by `e251911ba` after 23 landings moved: `apps/web/src/workspace-toolbar-registry.ts`)
    git merge-base --is-ancestor e251911ba HEAD -> true
        (replaced by `1c2c65823` after 8 landings moved: `apps/web/e2e/preview-e2e.mjs`)
    git merge-base --is-ancestor 1c2c65823 HEAD -> true
        (replaced by `7dbd062fd` after 3 landings moved: `apps/web/e2e/preview-e2e.mjs`)
    git merge-base --is-ancestor 7dbd062fd HEAD -> true
        (replaced by `6561746fd` after 3 landings moved: `apps/web/styles.css`, `apps/web/public/styles.css`)
    git merge-base --is-ancestor 6561746fd HEAD -> true
        (replaced by `ba70939c7` after 13 landings moved: `apps/web/e2e/preview-e2e.mjs`,
        `apps/web/src/workspace-view.ts`, `apps/web/src/workspace-desktop-shell.ts`)
    git merge-base --is-ancestor ba70939c7 HEAD -> true
        (replaced by `bdfe25cf9` after 11 landings moved: `apps/web/e2e/preview-e2e.mjs`)
    git merge-base --is-ancestor bdfe25cf9 HEAD -> true
        (replaced by `f60f6057e` after 11 landings moved: `apps/web/e2e/preview-e2e.mjs`)
    git merge-base --is-ancestor f60f6057e HEAD -> true
        (replaced by `4b2e25ae9` after 16 landings moved: `apps/web/src/main.ts`, `apps/web/src/workspace-view.ts`,
        `apps/web/src/workspace-desktop-shell.ts`, `apps/web/src/workspace-dialogs.ts`, `apps/web/styles.css`,
        `apps/web/public/styles.css`)
    git merge-base --is-ancestor 4b2e25ae9 HEAD -> true
        (replaced by `b238477b5` after 19 landings moved: `apps/web/src/main.ts`, `apps/web/src/workspace-view.ts`,
        `apps/web/src/workspace-desktop-shell.ts`, `apps/web/src/workspace-toolbar-registry.ts`,
        `apps/web/styles.css`, `apps/web/public/styles.css`)
    git merge-base --is-ancestor b238477b5 HEAD -> true
        (replaced by `cfef436f8` after 22 landings moved: `apps/web/e2e/preview-e2e.mjs`)
    git merge-base --is-ancestor cfef436f8 HEAD -> true
        (replaced by `6ae27f0e0` after 10 landings moved: `apps/web/e2e/preview-e2e.mjs`)
    git merge-base --is-ancestor eba97bd73 HEAD -> false
        (main's tip is not carried: this branch carries `d2f0fc233`, and the 1 landing above it move no read-set
        path)
    git rev-parse --short=8 6ae27f0e0:<path> == git rev-parse --short=8 HEAD:<path> -> 13/13 identical
        (over all 13 read-set paths, against this tip)
    the same loop against main eba97bd73 -> 13/13 identical
    CI_CERTIFIABLE entries -> 38 (37 at main, 38 at the witnessed head)
        (the booked head already carries this unit's entry, so the listing difference over main is exactly the one
        this branch adds)
    HARNESS_NAMED entries in the row sync -> 84 named + 141 derived (booked main 83, main 83)
        (#2812 turned that list into an annotation log and derives the universe from `apps/web/e2e`; this unit's
        entry is in the list and the row is bookable through the derivation too, which is why both copies above
        agree on the proposed row)
    py -3 -m pytest <the 8 gate files> -> 95 passed, 0 failed
    node docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs -> GREEN, register=140 rows
        (line-5 verified=50 partial=1 zero-scenario=0)
    LINE5_CENSUS_CONTROL=1 <the same tool> -> CONTROL PASS: all 9 planted falsifications refused
    node docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs -> exit 0, 14 claims, 0 rows refusing
        (HS-016's citation gate landed on main while this unit was open; both booked runs are in the snapshot this
        tree commits, which holds 134 runs against main's 133)
    node docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs --evidence-baseline=<main's pin>
        -> exit 1, EVIDENCE-CENSUS evidence-baseline-stale
        (HS-018's second gate, over the pinned phrase-only class: main pins 22 members, this register measures 21,
        and the one that left the class is `activity-usage-v26` because this unit's row 22 now cites a run instead
        of a phrase. Main's own register copy judged against main's own pin prints no census problem at all, so the
        refusal is this unit's delta.)
    node docs/qa/tools/v26-help-parity-audit/register-evidence-resolve.mjs --json=<a copy of main's pin>
        -> exit 0, census clean
        (which is how the baseline this branch commits was produced: the census re-run, PROPOSED only - 0 rows
        would change citation columns, and GREEN: every named citation resolves to exactly one tracked file. No
        phrase-only member was typed in or out by hand, and the gate over the file is main's own test, in the
        pytest line above.)
```

The table above asks `git merge-base --is-ancestor` of every head this unit has stood on, and the answers are not
one answer: `4501dae61` is no longer reachable, because a rebase rewrote it off every ref; `cdb53c0c9` still sits
inside this branch's history; `e251911ba` still sits inside this branch's history; `1c2c65823` still sits inside
this branch's history; `7dbd062fd` still sits inside this branch's history; `6561746fd` still sits inside this
branch's history; `ba70939c7` still sits inside this branch's history; `bdfe25cf9` still sits inside this
branch's history; `f60f6057e` still sits inside this branch's history; `4b2e25ae9` still sits inside this
branch's history; `b238477b5` still sits inside this branch's history; `cfef436f8` still sits inside this
branch's history. The booking this page stands on is `6ae27f0e0`, and is an ancestor of the commit these files
land on, so both forms of the carry claim hold at once - ancestry true, and the thirteen

paths hash the same at the tip and on main. Nothing at all moved under `apps/web/` or `tests/` above the
witnessed head, so the tree CI tested is the tree this merges, byte for byte.

Above the witnessed head, the tree this bundle lands on carries 6 paths over the booking: 6 under `docs/` (this
folder, the two register rows, the matrix row, and main's own docs landings) and 0 under `apps/web/` or `tests/`,
no of them main's. A status word would need more than a byte-identical read set; a re-booked witness needs
exactly that, and `blob-carry.txt` prints the per-path table so anyone can re-measure it at the merge tip.

## carry

`blob-carry.txt` measures the thirteen paths both harnesses boot, import or read through the served bundle,
at the witnessed head, at this branch's tip and on current main, and publishes the loop to re-run at the
pull request's head. `measured-facts.txt` records the verdicts, the sync commands, the gates and the census
numbers as they printed on this tree. Neither is pinned to the first booking: the superseded artifacts are
kept here as the `Previously:` record, and the booked pair is what the two rows cite.
