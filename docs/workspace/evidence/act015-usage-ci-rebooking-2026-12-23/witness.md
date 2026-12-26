# ACT-015 - both Activity Usage rows booked on CI witnesses taken at the head that carries their boot gate

Branch `line2/act015-usage-profile-ci-2026-12-23`. The witnessed head is `cdb53c0c9`, the commit that adds
`activity-usage-spreadsheet-top-v26` to `CI_CERTIFIABLE`. It sits in this branch's own history, 15 commits below
the tip these files were written at. Both runs were dispatched against that sha while main was `78de3204c`; main
is `fc2f40780` where the numbers below were taken, and this branch merged it as `ed73ed97d`.

No product byte moves in this unit: it changes a pytest listing, a register instrument's harness list, two
register rows, one matrix row and one matrix residual. Everything below is what two Actions runs printed, plus
the commands that read them back.

## what was booked, and from which artifact

| register row | line | CI run | scenarios | tested head |
| --- | --- | --- | --- | --- |
| `activity-usage-v26` | 22 | 51479835911 | 11 pass / 0 fail | `cdb53c0c9` |
| `activity-usage-spreadsheet-top-v26` | 91 | 51479857234 | 7 pass / 0 fail | `cdb53c0c9` |

Each run's artifact is published in this folder as `witness-green-<run>.json`, and both rows were
written by `scenario-register-row-sync.mjs --apply`; neither number was typed. The `evidence_source`
cells, read out of the register at the main both runs were dispatched against (`78de3204c`) with
`git show` and at HEAD from the file itself. Current main (`fc2f40780`) carries the same two
`before` cells, so neither figure depends on which side of the merge it is read from:

- row 22 at `78de3204c`: `artifact-json`
  and now: `github-actions run 51479835911 (line5-browser-witness)`
- row 91 at `78de3204c`: `github-actions run 50937579468 (line5-browser-witness)`
  and now: `github-actions run 51479857234 (line5-browser-witness)`

Row 22 is the change that matters for the booking rule; row 91 already named a CI run, and its new one
is the run taken after this branch's boot gate covers its harness. The verdict step ran on each inner
artifact directory first:

```
node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
     <unzipped>/apps/web/e2e/artifacts/activity-usage-v26 \
         --expect=cdb53c0c90904bc9d7839844d98e06d167271d50
     FILE activity-usage-v26/activity-usage-v26.json verdict=GREEN status=passed scenarios=11
         pass=11 fail=0 gitHead=cdb53c0c9 testedCodeSha=cdb53c0c9 capturedAt=2026-12-24T01:11:35.043Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=cdb53c0c9

node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
     <unzipped>/apps/web/e2e/artifacts/activity-usage-spreadsheet-top-v26 \
         --expect=cdb53c0c90904bc9d7839844d98e06d167271d50
     FILE activity-usage-spreadsheet-top-v26/witness.json verdict=GREEN status=passed scenarios=7
         pass=7 fail=0 gitHead=cdb53c0c9 testedCodeSha=cdb53c0c9 capturedAt=2026-12-24T01:12:09.803Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=cdb53c0c9
```

Both runs went through `line5-browser-witness.yml`, with the tested sha given to `sha=` in full:
`cdb53c0c90904bc9d7839844d98e06d167271d50`. Each run rode its own throwaway ref, because that workflow's
concurrency group is keyed on `github.ref`. A run's `head_branch` names the ref the dispatch rode on,
not the code it tested, so the booking is decided by what the artifact carries: `gitHead` and
`testedCodeSha` are both `cdb53c0c9` there, which is what `--expect` pins above and what the
table quotes.

## why two runs, and why they were taken twice

Row 22 was the gap the matrix carried: a VERIFIED whose evidence was a directory on a laptop. Row 91 was
already CI-sourced - HS-002 harvested an artifact GitHub still retained, a legitimate carry made on byte
identity of the harness file. This branch then edits `tests/test_witness_ci_boot_contract.py`, the file
that decides whether CI may boot that harness at all, and a row kept pointing at a witness taken before
the gate existed would mean the gate was never exercised for the harness it names. So both rows moved
onto witnesses taken after it. That is why a re-booking unit dispatches two runs where one row looks
broken.

The pair was then dispatched a second time, for the reason this line's own booking rule gives. The
first pair ran at `4501dae61` (runs 51321917928 and 51321928472, both GREEN, both artifacts
still published in this folder). 10 landings then reached main up to `78de3204c`, and 1 of them moved a
read-set path - `apps/web/src/main.ts`, from #2781 (`2fe1a78e4`) - and that file is the bundle entry: both
harnesses boot the served app through `witness-boot.mjs`, which starts from it. A
certificate carried on the argument that the moved lines are unreachable is carried on a reading,
which is what the rule refuses. `measured-facts.txt` lists the mover with its numstat and hunk count.
The matrix rows for ACT-004 and ACT-011 reached the same finding on their own units, and ACT-011's says
it outright: a read set does not get judged one path at a time. So both harnesses ran again at
`cdb53c0c9` rather than the older pair being argued forward.

## the instrument gap, measured before it was filled

The sync run refused to run at all - on main's copy of the instrument, with this tree's artifact:

```
$ CB53_SYNC_CONTROL=1 node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs \
      --artifacts=<run 51479835911> --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv \
      --head=cdb53c0c90904bc9d7839844d98e06d167271d50 --run=51479835911 --only=activity-usage-v26
ABORT --only names harnesses this sync does not know: activity-usage-v26 - known: help-online-pr ...
exit=2      (81 names in that refusal - the length of main's HARNESS list)
```

`activity-usage-spreadsheet-top-v26` and `usage-spreadsheet-options-v26` were in that list; plain
`activity-usage-v26` never had been. The abort is the designed behaviour - an unlisted name stops the run rather
than being skipped quietly, so a typo cannot write nothing and look like a pass - and it is also the evidence
that this instrument never silently failed to cover row 22. After listing the harness, each row went through
control mode and then applied:

```
CONTROL PASS: all 8 planted falsifications were refused   (both rows, separately)
  the branch that prints it is scenario-register-row-sync.mjs:526; an escaped falsification prints
  CONTROL FAIL and exits 1 instead.
ROW activity-usage-v26 line=22 status=VERIFIED scenarios=11+0-11
     evidence=github-actions run 51479835911 (line5-browser-witness)
ROW activity-usage-spreadsheet-top-v26 line=91 status=VERIFIED scenarios=7+0-7
     evidence=github-actions run 51479857234 (line5-browser-witness)
GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head
```

Re-running both without `--apply` proposes rows byte-identical to what the register now carries
(line 22 and line 91), so neither row was re-stamped to look current. `measured-facts.txt` holds that output and the
census control run, re-run on this tree rather than carried from the first booking.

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
  defaults it when empty (`scenario-register-row-sync.mjs:416`), and 12 other CI-sourced rows carry that
  same word, so it stays. Typing a different word there would be the unmeasured edit this unit exists
  to avoid, so the choice is recorded here instead of written into the register.
- The note chain keeps exactly one `Previously:` level by design (`chainHistory` at
  scenario-register-row-sync.mjs:379). Both rows now show the `4501dae61` booking as their previous level.
  The note each carried at `78de3204c` is folded into "(older notes: the history of this
  file)":
  row 22 said "11 scenarios passed on a fresh --reset datab...";
  row 91 said "New harness witnessed in CI on 2b0be91fb: 7...".
  Both stay readable in git, and row 91's artifact is in this folder.
- The witness logs are the pin step, the harness's own stdout and the verdict step from each runner job
  log, ANSI-stripped and cut to those steps, one file per run. The booked pair is
  `run-51479835911-harness.log` and `run-51479857234-harness.log`; the superseded one is
  `run-51321917928-harness.log` and `run-51321928472-harness.log`. Each header names the job it came from and the line
  range it covers. Preview server logs were left out: HTTP access lines that add no claim this bundle
  makes.

## the merges this unit took, and the ancestry they settled

Main took 9 landings above the state both runs were dispatched on while these files were being written:
`78de3204c` -> `fc2f40780` (#2800, #2798, #2775, #2794, #2792, #2791, #2790, #2789, #2788), moving 52 paths. None
of those 52 is a read-set path, so the thirteen hash the same at `cdb53c0c9` as at current main. The overlap
between what main moved and what this unit edits is 4 paths:

- `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`
- `docs/qa/tools/v26-help-parity-audit/register-run-claims.json`
- `docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs`
- `tests/test_witness_ci_boot_contract.py`

None of those 4 paths is a harness, a product module or a read-set path. This branch's own delta over current
main is 18 paths (4 of them are this folder's own files, published here but still uncommitted at the moment the
measurement ran), none of them in the read set.

The branch took those 9 landings as 4 merges, not another rebase: `git cat-file -p ed73ed97d` lists two parents,
`37eb46d0b` and `fc2f40780`, and the second is main itself. That is the difference from the superseded head - a
rebase moves the witnessed commit off the branch's own history, which is why the first pair could only be carried
on byte identity. Nothing here needed that: the loop below prints 13/13 against the tip and 13/13 against main,
and the landing proof re-measures the same loop at merge time.

Where main edited the same file while this unit was open, both entries were kept and this unit's was appended
last, which is why the counts below read 36 and 82 rather than main's 35 and 81, with no duplicate in either
list. Neither side's entry was dropped and neither number was typed: `bundle.py` re-runs the tools on the
checked-out tree and writes what they printed.

```
    git merge-base --is-ancestor cdb53c0c9 HEAD -> true
        (this booking is the branch's own history)
    git merge-base --is-ancestor 4501dae61 HEAD -> false
        (the rebase rewrote the replaced head)
    git merge-base --is-ancestor fc2f40780 HEAD -> true
        (current main is inside the branch now)
    git rev-parse --short=8 cdb53c0c9:<path> == git rev-parse --short=8 HEAD:<path> -> 13/13 identical
        (over all 13 read-set paths, against this tip)
    the same loop against main fc2f40780 -> 13/13 identical
    CI_CERTIFIABLE entries -> 36 (35 at main, 35 at the witnessed head)
        (same count on both, different entries - each side added one of its own)
    HARNESS entries in the row sync -> 82 (81 at main)
    py -3 -m pytest <the 6 gate files> -> 79 passed, 0 failed
    node docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs -> GREEN, register=137 rows
        (line-5 verified=26 partial=1 zero-scenario=2)
    LINE5_CENSUS_CONTROL=1 <the same tool> -> CONTROL PASS: all 6 planted falsifications refused
    node docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs -> exit 0, 9 claims, 0 rows refusing
        (HS-016's citation gate landed on main while this unit was open; both booked runs are in the snapshot this
        tree commits, which holds 115 runs against main's 114)
```

The ancestry answer changed with the re-booking. The first pair stood on `4501dae61`, which the
rebase took off every ref, so that pair could only be carried on byte identity. This pair stands on a
commit of this branch, so both forms of the check hold at once: `--is-ancestor` is true, and the thirteen
paths hash the same at the tip and on main. 17 paths moved under `apps/web/` or `tests/` above the witnessed
head: 16 of them came in with main's landings and `tests/test_witness_ci_boot_contract.py` is this unit's own.
None of them is a read-set path, which is what `blob-carry.txt` tabulates path by path, blob by blob.

The instrument this unit's own commits put above the witnessed head is `tests/test_witness_ci_boot_contract.py`:
it moved 24 lines, 21 of them comments, and the listing it guards gained `edit-replace-v26` and lost none, in the
witnessed head's own order. Neither a pytest nor the register instrument is loaded by the served bundle, so
neither edit changes what the two artifacts witnessed.

Above the witnessed head, the tree this bundle lands on carries 60 paths over the booking: 43 under `docs/` (this
folder, the two register rows, the matrix row, and main's own docs landings) and 17 under `apps/web/` or
`tests/`, 16 of them main's. A status word would need more than a byte-identical read set; a re-booked witness
needs exactly that, and `blob-carry.txt` prints the per-path table so anyone can re-measure it at the merge tip.

## carry

`blob-carry.txt` measures the thirteen paths both harnesses boot, import or read through the served bundle,
at the witnessed head, at this branch's tip and on current main, and publishes the loop to re-run at the
pull request's head. `measured-facts.txt` records the verdicts, the sync commands, the gates and the census
numbers as they printed on this tree. Neither is pinned to the first booking: the superseded artifacts are
kept here as the `Previously:` record, and the booked pair is what the two rows cite.
