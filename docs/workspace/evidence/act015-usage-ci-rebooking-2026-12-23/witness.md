# ACT-015 - the two Activity Usage rows moved onto CI witnesses taken at the head that carries their boot gate

Branch `line2/act015-usage-profile-ci-2026-12-23`, witnessed head `4501dae61` (the commit that adds
`activity-usage-spreadsheet-top-v26` to `CI_CERTIFIABLE`), main at booking `c1567958c`, main at
`e2d003c6d` when these numbers were taken - 8 landings since the booking, 6 of them below this
tip on `8f4cd94db` (#2779, #2773, #2782, #2778, #2780, #2769). No product byte moves in this unit:
it changes a pytest listing, a register instrument's harness list, two register rows, one matrix row and
one matrix residual. Everything below is what two Actions runs printed.

## what was booked, and from which artifact

| register row | before | after | CI run | artifact | verdict |
| --- | --- | --- | --- | --- | --- |
| `activity-usage-v26` (line 22) | VERIFIED from `artifact-json`, 11/11 on a fresh --reset database |
  VERIFIED from `github-actions run 51321917928 (line5-browser-witness)`, 11+0-11 | 51321917928 |
  `witness-green-51321917928.json` | GREEN, 11 pass / 0 fail, gitHead == testedCodeSha == 4501dae61 |
| `activity-usage-spreadsheet-top-v26` (line 91) | VERIFIED from run 50937579468 at `2b0be91fb`, harvested
  by HS-002 from a retained artifact | VERIFIED from `github-actions run 51321928472 (line5-browser-witness)`,
  7+0-7 | 51321928472 | `witness-green-51321928472.json` | GREEN, 7 pass / 0 fail, same head |

Both rows were written by `scenario-register-row-sync.mjs --apply`; neither number was typed. The verdict
step ran on each inner artifact directory first:

```
node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
     <unzipped>/apps/web/e2e/artifacts/activity-usage-v26 --expect=4501dae61abe0935461b4df8459479292a0bf274
FILE activity-usage-v26/activity-usage-v26.json verdict=GREEN status=passed scenarios=11 pass=11 fail=0
     gitHead=4501dae61 testedCodeSha=4501dae61 capturedAt=2026-12-23T11:35:26.982Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=4501dae61

node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
     <unzipped>/apps/web/e2e/artifacts/activity-usage-spreadsheet-top-v26 --expect=4501dae61abe0935461b4df8459479292a0bf274
FILE activity-usage-spreadsheet-top-v26/witness.json verdict=GREEN status=passed scenarios=7 pass=7 fail=0
     gitHead=4501dae61 testedCodeSha=4501dae61 capturedAt=2026-12-23T11:39:05.786Z
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=4501dae61
```

Both runs were dispatched through `line5-browser-witness.yml` with `sha=4501dae61`. The workflow's own
`head_branch` is the ref a dispatch rides on rather than the sha it checks out, so the field that decides
the booking is inside the artifact, and there `gitHead` and `testedCodeSha` are both `4501dae61`.

## why the pair, and not just row 22

Row 22 was the gap the matrix carried: a VERIFIED whose evidence was a directory on a laptop. Row 91 was
already CI-sourced, by HS-002's harvest of an artifact GitHub still retained - a legitimate carry, made on
byte identity of the harness file. This branch then edits `tests/test_witness_ci_boot_contract.py`, the
file that decides whether CI may boot that harness at all. A row kept pointing at a witness taken before
the gate existed would mean the gate was never actually exercised for the harness it names, so row 91 was
moved onto a witness taken after it. That is the whole reason a re-booking unit dispatches two runs where
one row looks broken.

## the instrument gap, measured before it was filled

The first sync attempt refused to run at all:

```
$ CB53_SYNC_CONTROL=1 node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs \
      --artifacts=<run 51321917928> --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv \
      --head=4501dae61abe0935461b4df8459479292a0bf274 --run=51321917928 --only=activity-usage-v26
ABORT --only names harnesses this sync does not know: activity-usage-v26 - known: help-online-preference-v26, ...
exit=2
```

`activity-usage-spreadsheet-top-v26` and `usage-spreadsheet-options-v26` were in that list; the plain
`activity-usage-v26` never had been. That is the designed behaviour - an unlisted name aborts rather than
being skipped quietly, so a typo cannot write nothing and look like a pass. Adding the name is the only way
this row can be re-sourced without typing a value, and the abort itself is the evidence that the tool was
never silently failing to cover it before.

After listing it, each row went through control mode and then applied:

```
CONTROL PASS: all 8 planted falsifications were refused      (both rows, separately)
ROW activity-usage-v26 line=22 status=VERIFIED scenarios=11+0-11 evidence=github-actions run 51321917928 ...
ROW activity-usage-spreadsheet-top-v26 line=91 status=VERIFIED scenarios=7+0-7 evidence=github-actions run 51321928472 ...
GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head
```

## what the bundle does not claim

- Line 56 stays `WIRED_READ`. The eighteen witnessed legs cover the projection, the totals, the field
  chooser, the options dialog, scope, refresh, both locales, the three top-layout routes and the no-write
  ledger. None of them creates or edits a bucket, renames a field, or opens a Financial Period Value editor,
  so no status word moved here; a status word moves when those legs exist, not when a row is re-typed.
- Row 22's `root_cause` cell still reads `verified-isolated`. `scenario-register-row-sync.mjs:392` keeps an
  existing cell and only defaults it when empty, and 11 other CI-sourced rows carry the same word.
  Editing it by hand would be exactly the unmeasured change this unit exists to avoid, so it is recorded
  here instead of written there.
- The witness logs (`run-51321917928-harness.log`, `run-51321928472-harness.log`) are the pin step, the
  harness's own stdout and the verdict step from each runner job log, ANSI-stripped and cut to those steps;
  each file's header names the job it came from and the line range it covers, so the per-leg PASS lines can
  be read without unpacking the report. The preview server logs were left out: they are 40-50 kB of HTTP
  access lines per run and add no claim this bundle makes.

## the rebase this unit took after the runs

Both runs were booked while main was `c1567958c`, the state the dispatch rode on.
main has since moved to `e2d003c6d` - 8 landings since the booking, 6 of them below
this tip (`8f4cd94db`: #2779, #2773, #2782, #2778, #2780, #2769), 2 above it (#2785, #2784).
Every gate and count in this file was re-run on the tree this tip sits on.
The numbers below are measured on the rebased tree:

```
git merge-base --is-ancestor 4501dae61 HEAD          -> false
git rev-parse --short=8 4501dae61:<path> == HEAD:<path>  for all 13 read-set paths -> 13/13 identical
CI_CERTIFIABLE entries                        -> 35 (34 at main e2d003c6d)
HARNESS entries in the row sync               -> 80 (79 at main e2d003c6d)
Both instrument counts above were read against main as it stood at `e2d003c6d`; main has taken
more landings since, which is why the matrix row pins its arithmetic to `8f4cd94db`, the tip this
branch actually sits on, and the landing proof re-measures against whatever main is at merge time.
py -3 -m pytest <the five gate files>         -> 71 passed
node docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs
                                              -> GREEN, register=135 rows
LINE5_CENSUS_CONTROL=1 ...                     -> CONTROL PASS: all 6 planted falsifications refused
```

The rebase was not optional. 8 pull requests landed on main while this unit was open:
#2785, #2784, #2779, #2773, #2782, #2778, #2780, #2769.
Between them they moved 63 path(s), 4 of which this unit edits too:
the register, this matrix, the row sync's `HARNESS` list and the boot contract's `CI_CERTIFIABLE`. Each
conflict was resolved by keeping that unit's entry and appending this unit's, which is why the counts above read
35 and 80 rather than 34 and 79, and why the matrix row says the list goes 34 -> 35. Neither side's
entry was dropped and neither number was typed: `bundle.py` re-runs the tools on the checked-out tree
and writes what they printed.

This is also where the ancestry question has to be answered honestly. `4501dae61` is the commit that adds
the `CI_CERTIFIABLE` entry, and the rebases rewrote its sha, so the tip does not descend from the head CI
witnessed and `--is-ancestor` says false. What carries both certificates is that the tip's copy of every
path the two harnesses boot, import or read through the served bundle is byte-identical to the copy that
was tested: 13 of 13 paths, all the same. The check is not an empty diff under `apps/web/` and `tests/` -
16 paths there did move above the witnessed head, from 6 landings below this tip:
#2779, #2773, #2782, #2778, #2780, #2769,
and from this unit's own instruments - it is that none of those paths is in the read set,
which is where the difference between a certificate and a claim shows up. A status word would
need more than that; a re-booked witness needs exactly it, and `blob-carry.txt` prints the
per-path attribution to re-check.

## carry

`blob-carry.txt` measures the thirteen paths both harnesses boot, import, or read through the served
bundle, at the witnessed head and at this branch's tip, and publishes the loop to re-run at the pull
request's head. `measured-facts.txt` records the verdicts, the sync commands, the gates and the census
numbers as they printed on this tree.
