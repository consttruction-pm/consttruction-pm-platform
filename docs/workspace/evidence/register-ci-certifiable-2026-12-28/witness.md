# Register rows re-sourced onto one CI witness batch - 2026-12-28

Nine register rows in `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` said a run had witnessed them without naming
an artifact anybody could download. This unit put all nine on one CI batch - run 52251308951 of
`.github/workflows/line5-browser-witness.yml`, dispatched at main's own tip `ef4d11c9b7` - and re-booked each row from
the artifact that batch retains. Eight rows now read VERIFIED on a verdict-clean report; the ninth,
`field-chooser-v26`, reads PARTIAL on the failure the walk actually printed.


## What is claimed, and by which bytes

`activity-add-edit-v26` - VERIFIED, 9 scenarios, 9 pass / 0 fail, from
`witness-green-52251308951-activity-add-edit-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`, and
`run-52251308951-activity-add-edit-v26.log` is that leg's own runner transcript.

`activity-grid-keyboard-v26` - VERIFIED, 8 scenarios, 8 pass / 0 fail, from
`witness-green-52251308951-activity-grid-keyboard-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`, and
`run-52251308951-activity-grid-keyboard-v26.log` is that leg's own runner transcript.

`backup-v26` - VERIFIED, 7 scenarios, 7 pass / 0 fail, from `witness-green-52251308951-backup-v26.json`. The
instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`, and
`run-52251308951-backup-v26.log` is that leg's own runner transcript.

`budget-v26` - VERIFIED, 14 scenarios, 14 pass / 0 fail, from `witness-green-52251308951-budget-v26.json`. The
instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`, and
`run-52251308951-budget-v26.log` is that leg's own runner transcript.

`calendars-jalali-v26` - VERIFIED, 6 scenarios, 6 pass / 0 fail, from
`witness-green-52251308951-calendars-jalali-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`, and
`run-52251308951-calendars-jalali-v26.log` is that leg's own runner transcript.

`calendars-usage-v26` - VERIFIED, 6 scenarios, 6 pass / 0 fail, from
`witness-green-52251308951-calendars-usage-v26.json`. The instrument verdict (`exit 0`, quoted in
`measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`, and
`run-52251308951-calendars-usage-v26.log` is that leg's own runner transcript.

`issues-v26` - VERIFIED, 13 scenarios, 13 pass / 0 fail, from `witness-green-52251308951-issues-v26.json`. The
instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`, and
`run-52251308951-issues-v26.log` is that leg's own runner transcript.

`layout-trace-v26` - VERIFIED, 11 scenarios, 11 pass / 0 fail, from `witness-green-52251308951-layout-trace-v26.json`.
The instrument verdict (`exit 0`, quoted in `measured-facts.txt`) reads `gitHead` and `testedCodeSha` as `ef4d11c9b`,
and `run-52251308951-layout-trace-v26.log` is that leg's own runner transcript.

`field-chooser-v26` - PARTIAL, 0 pass / 1 fail, on both dispatches: `witness-red-52251308951-field-chooser-v26.json`
and `witness-red-52256757505-field-chooser-v26.json`. The two files are different bytes (their `baseUrl` and
timestamps differ) printing the same assertion, which is what makes this a reproducible walk failure rather than a
busy runner.


## What is not claimed

`activity-grid-keyboard-v26` is listed in `CI_CERTIFIABLE`, and its artifact passes the verdict instrument run here
over the downloaded bytes - but GitHub itself never ran that step for this leg. The harness finished 8 pass / 0 fail
on both dispatches and stamped both reports, then its node process did not exit, so the runner cut each job at the
workflow's 30-minute `timeout-minutes`. The booked row rests on the report the leg published, not on a green job, and
the teardown defect is an open finding, not a closed one.

REL-001 stays open: this unit moves no requirement row to VERIFIED, and the day basis it reports is measured by
`line2-basis` against the matrix rather than inferred from the register.

Nothing here re-runs a walk. Every scenario count, timestamp and blob id in this folder was read off an artifact
GitHub retains, off GitHub's own record of the runs, or off `git` in this checkout.


## Files in this folder

- `.gitattributes` (8 bytes)
- `blob-carry.txt` (8188 bytes)
- `measured-facts.txt` (35430 bytes)
- `run-52251308951-activity-add-edit-v26.log` (15656 bytes)
- `run-52251308951-activity-grid-keyboard-v26.log` (15752 bytes)
- `run-52251308951-backup-v26.log` (15536 bytes)
- `run-52251308951-budget-v26.log` (15386 bytes)
- `run-52251308951-calendars-jalali-v26.log` (15485 bytes)
- `run-52251308951-calendars-usage-v26.log` (15475 bytes)
- `run-52251308951-field-chooser-v26.log` (16221 bytes)
- `run-52251308951-issues-v26.log` (15386 bytes)
- `run-52251308951-layout-trace-v26.log` (15446 bytes)
- `run-52256757505-activity-grid-keyboard-v26.log` (15752 bytes)
- `run-52256757505-field-chooser-v26.log` (16221 bytes)
- `tool-census-after.log` (383 bytes)
- `tool-census-before.log` (381 bytes)
- `tool-gate-claims-check.log` (863 bytes)
- `tool-gate-claims-control.log` (4487 bytes)
- `tool-gate-closure-census.log` (561 bytes)
- `tool-gate-closure-control.log` (1437 bytes)
- `tool-gate-help-matrix.log` (301 bytes)
- `tool-gate-json-parse.log` (382 bytes)
- `tool-gate-pytest.log` (417 bytes)
- `tool-mx-check-again.log` (149 bytes)
- `tool-mx-owning-instrument.log` (385 bytes)
- `tool-plant-control.log` (1189 bytes)
- `tool-sync-apply-roundtrip.log` (1054 bytes)
- `tool-sync-control.log` (2204 bytes)
- `tool-sync-green-apply.log` (9273 bytes)
- `tool-sync-green-propose.log` (9242 bytes)
- `tool-sync-red-apply.log` (2260 bytes)
- `tool-sync-red-propose.log` (2217 bytes)
- `tool-verify-bundle.log` (5450 bytes)
- `witness-green-52251308951-activity-add-edit-v26.json` (4703 bytes)
- `witness-green-52251308951-activity-grid-keyboard-v26.json` (2693 bytes)
- `witness-green-52251308951-backup-v26.json` (3263 bytes)
- `witness-green-52251308951-budget-v26.json` (11105 bytes)
- `witness-green-52251308951-calendars-jalali-v26.json` (2415 bytes)
- `witness-green-52251308951-calendars-usage-v26.json` (2732 bytes)
- `witness-green-52251308951-issues-v26.json` (6840 bytes)
- `witness-green-52251308951-layout-trace-v26.json` (21833 bytes)
- `witness-red-52251308951-field-chooser-v26.json` (1341 bytes)
- `witness-red-52256757505-field-chooser-v26.json` (1341 bytes)

`measured-facts.txt` is the reading; the `tool-*.log` files are the instruments' own transcripts; `blob-carry.txt` is
the read-set derivation and the carry test over main's delta; `digests.txt` hashes every file above; `.gitattributes`
carries `* -text`, so a checkout reproduces these bytes rather than the platform's line endings.
