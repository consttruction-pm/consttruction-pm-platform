# Register rows re-sourced onto one CI witness batch - 2026-12-30

9 register rows in `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` said a run had witnessed them without naming an
artifact anybody could download. This unit put all 9 on one CI batch - run 52623691329 of
`.github/workflows/line5-browser-witness.yml`, 18 legs dispatched on `main` with `sha=04e2cc63f0` pinned, a commit
this branch carries - and re-booked each row from the artifact that batch retains. 8 rows now read VERIFIED on a
verdict-clean report; `field-chooser-v26` reads PARTIAL on the failure the walk actually printed, and a second
dispatch at the same pin (run 52624127702) printed the same failing assertion on independent bytes (`identical:
True`), which is why the row states a walk defect rather than a busy runner. The pin is main's own tip at the moment
of the dispatch: `dispatch14.json` records `main_at_dispatch=04e2cc63f0` and GitHub's record of run 52623691329 reads
`head_sha=04e2cc63f0`, so the map and the artifacts name one commit, and `blob-carry.txt` is what shows that commit
still carries on the tree this unit lands on.


## What is claimed, and by which bytes

`activity-add-edit-v26` - VERIFIED, 9 scenarios, 9 pass / 0 fail, from
`witness-green-52623691329-activity-add-edit-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`, and
`run-52623691329-activity-add-edit-v26.log` is that leg's own runner transcript.

`activity-grid-keyboard-v26` - VERIFIED, 8 scenarios, 8 pass / 0 fail, from
`witness-green-52623691329-activity-grid-keyboard-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`, and
`run-52623691329-activity-grid-keyboard-v26.log` is that leg's own runner transcript.

`backup-v26` - VERIFIED, 7 scenarios, 7 pass / 0 fail, from `witness-green-52623691329-backup-v26.json`. The
instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`, and
`run-52623691329-backup-v26.log` is that leg's own runner transcript.

`budget-v26` - VERIFIED, 14 scenarios, 14 pass / 0 fail, from `witness-green-52623691329-budget-v26.json`. The
instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`, and
`run-52623691329-budget-v26.log` is that leg's own runner transcript.

`calendars-jalali-v26` - VERIFIED, 6 scenarios, 6 pass / 0 fail, from
`witness-green-52623691329-calendars-jalali-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`, and
`run-52623691329-calendars-jalali-v26.log` is that leg's own runner transcript.

`calendars-usage-v26` - VERIFIED, 6 scenarios, 6 pass / 0 fail, from
`witness-green-52623691329-calendars-usage-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`, and
`run-52623691329-calendars-usage-v26.log` is that leg's own runner transcript.

`issues-v26` - VERIFIED, 13 scenarios, 13 pass / 0 fail, from `witness-green-52623691329-issues-v26.json`. The
instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`, and
`run-52623691329-issues-v26.log` is that leg's own runner transcript.

`layout-trace-v26` - VERIFIED, 11 scenarios, 11 pass / 0 fail, from `witness-green-52623691329-layout-trace-v26.json`.
The instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `04e2cc63f`,
and `run-52623691329-layout-trace-v26.log` is that leg's own runner transcript.

`field-chooser-v26` - PARTIAL, 0 pass / 1 fail on run 52623691329 and 0 pass / 1 fail on run 52624127702:
`witness-red-52623691329-field-chooser-v26.json` and `witness-red-52624127702-field-chooser-v26.json`. The two files
are different bytes - 4 of 15 top-level report fields move (`baseUrl`, `capturedAt`, `finishedAt`, `scenarios`), the
rest agree, including the failing scenario's error text - which is what makes this a reproducible walk failure rather
than a busy runner.


## What is not claimed

`activity-grid-keyboard-v26` is booked VERIFIED on a leg whose job GitHub did not finish. GitHub's step records, read
by `timed7.py` and published in `tool-timed-out-leg.log`, are what the row rests on: on run 52623691329 the step `Run
activity-grid-keyboard-v26.mjs against the served preview` is recorded `cancelled` after 1816 s against the job's
`timeout-minutes: 30`, while the step after it - `Gate the artifact on the tested commit`, which the workflow gives
`if: always()` - is recorded `success` and printed this artifact's verdict line
(`run-52623691329-activity-grid-keyboard-v26.log` carries it). So the workflow did judge the artifact on the pinned
head, and the report's own `finishedAt` (2026-12-29T22:07:27.232Z) precedes the kill at 2026-12-29T22:36:18Z; what is
missing is a clean exit from the harness. The booked row therefore rests on the report the leg published and the gate
that read it, not on a green job, and the node process that will not exit is an open finding named here, not a closed
             one.

REL-001 stays open: this unit moves no requirement row to VERIFIED, and the day basis it reports is measured by
`line2-basis` against the matrix rather than inferred from the register.

Nothing here re-runs a walk. Every scenario count, timestamp and blob id in this folder was read off an artifact
GitHub retains, off GitHub's own record of the runs, or off `git` in this checkout.


## Files in this folder

- `.gitattributes` (8 bytes)
- `blob-carry.txt` (12403 bytes)
- `dispatch12.json` (2932 bytes)
- `dispatch14.json` (2827 bytes)
- `dispatch15.json` (3499 bytes)
- `dispatch7.json` (1866 bytes)
- `dispatch9.json` (2647 bytes)
- `measured-facts.txt` (57062 bytes)
- `run-52623691329-activity-add-edit-v26.log` (15550 bytes)
- `run-52623691329-activity-grid-keyboard-v26.log` (15656 bytes)
- `run-52623691329-backup-v26.log` (15408 bytes)
- `run-52623691329-budget-v26.log` (15260 bytes)
- `run-52623691329-calendars-jalali-v26.log` (15377 bytes)
- `run-52623691329-calendars-usage-v26.log` (15365 bytes)
- `run-52623691329-field-chooser-v26.log` (16160 bytes)
- `run-52623691329-issues-v26.log` (15260 bytes)
- `run-52623691329-layout-trace-v26.log` (15332 bytes)
- `run-52624127702-activity-grid-keyboard-v26.log` (15656 bytes)
- `run-52624127702-field-chooser-v26.log` (16160 bytes)
- `third-void-booking-blobs.txt` (2174 bytes)
- `tool-census-after.log` (383 bytes)
- `tool-census-before.log` (381 bytes)
- `tool-ci-test-leg.log` (3306 bytes)
- `tool-gate-claims-check.log` (863 bytes)
- `tool-gate-claims-control.log` (4487 bytes)
- `tool-gate-closure-census.log` (561 bytes)
- `tool-gate-closure-control.log` (2238 bytes)
- `tool-gate-help-matrix.log` (142 bytes)
- `tool-gate-json-parse.log` (382 bytes)
- `tool-gate-key-head-at-committed-map.log` (15965 bytes)
- `tool-gate-key-head-check.log` (7575 bytes)
- `tool-gate-key-head-control.log` (2047 bytes)
- `tool-gate-key-matrix-check.log` (15098 bytes)
- `tool-gate-pytest.log` (4392 bytes)
- `tool-kh-cause.log` (1332 bytes)
- `tool-kh-check-again.log` (7575 bytes)
- `tool-kh-check-before.log` (7575 bytes)
- `tool-kh-owning-instrument.log` (413 bytes)
- `tool-mx-check-again.log` (142 bytes)
- `tool-mx-owning-instrument.log` (378 bytes)
- `tool-plant-control.log` (2069 bytes)
- `tool-sync-apply-roundtrip.log` (1051 bytes)
- `tool-sync-control.log` (2204 bytes)
- `tool-sync-green-apply.log` (9616 bytes)
- `tool-sync-green-propose.log` (9583 bytes)
- `tool-sync-red-apply.log` (2671 bytes)
- `tool-sync-red-propose.log` (2626 bytes)
- `tool-timed-out-leg.log` (6784 bytes)
- `tool-verify-bundle.log` (5127 bytes)
- `voidnote.json` (2742 bytes)
- `voidnote11.json` (8233 bytes)
- `witness-green-52623691329-activity-add-edit-v26.json` (4703 bytes)
- `witness-green-52623691329-activity-grid-keyboard-v26.json` (2693 bytes)
- `witness-green-52623691329-backup-v26.json` (3263 bytes)
- `witness-green-52623691329-budget-v26.json` (11105 bytes)
- `witness-green-52623691329-calendars-jalali-v26.json` (2415 bytes)
- `witness-green-52623691329-calendars-usage-v26.json` (2732 bytes)
- `witness-green-52623691329-issues-v26.json` (6840 bytes)
- `witness-green-52623691329-layout-trace-v26.json` (21833 bytes)
- `witness-red-52623691329-field-chooser-v26.json` (1341 bytes)
- `witness-red-52624127702-field-chooser-v26.json` (1341 bytes)

`measured-facts.txt` is the reading; the `tool-*.log` files are the instruments' own transcripts; `blob-carry.txt` is
the read-set derivation and the carry test over main's delta; the `dispatch*.json` and `voidnote*.json` files are the
dispatch machine's own records of each batch and of the ones this supersedes, quoted by name in the prose above;
`digests.txt` hashes every file above; `.gitattributes` carries `* -text`, so a checkout reproduces these bytes rather
than the platform's line endings.
