# HS-007 - two harnesses that walked a browser and printed a number become CI witnesses

Line 3 · Help parity and witness governance · 2026-12-23. Head `b6626dcf42e40f08ce4fad48b2e81c6ccea8c994`, PR #2740,
branch `feat/line3-hs007-harness-stamp`. Companion to
`docs/workspace/evidence/line3-hs002-artifact-harvest-2026-12-22/` (which pinned both names) and to
`line3-hs005-rtl-witness-boot-2026-12-22/register.md` (which fixed the boot ordering these two already followed).

## What was wrong, measured rather than inferred

`auto-reorg-v26` and `tools005b-baseline-source-v26` both drove a real browser over a real preview, and both were
invisible to the CI gate. HS-002's census recorded the symptom in one line per name; grading the retained artifacts on
the verdict instrument gave the exact refusals:

```
FILE auto-reorg-v26/b6626dcf4-auto-reorg.json verdict=RED ... problems=[status_absent, testedCodeSha_absent]
FILE tools005b-baseline-source-v26/witness-report.json verdict=RED ... problems=[status_absent]
```

`status` absent means `witnessGateStatus()` was never consulted, so the report described "the script returned" instead
of "scenario N passed". `testedCodeSha` absent means nothing pinned which byte the browser touched, which is the field
`ci-witness-verdict.mjs` compares against its own `--expect`. A harness in that shape cannot be scored from CI at all:
`.github/workflows/line5-browser-witness.yml` runs the verdict step over `apps/web/e2e/artifacts/<harness>` and fails
the job when the artifact refuses.

## The conversion

Both files now import the shared instrument (`apps/web/e2e/witness-boot.mjs`) and use it for the three things the gate
reads: `ensurePreview(baseUrl, log)` boots and owns the preview instead of assuming one is up, `stampWitnessReport
(report, scenarios)` writes `status` / `gitHead` / `testedCodeSha`, and the crash path records a scenario before it
rethrows. The crash path is the part that can silently lie, so the census file gained a gate rather than a sentence:

* `HS007_CONVERTED` names the two harnesses; `_hs007_teardown()` slices from the last `} finally {` and
  `_hs007_crash_catch()` slices the body of the `catch` that owns that teardown - backwards, because a forward regex
  over the whole file matched an inner `catch` first and the assertion passed on text that had nothing to do with the
  claim it was checking.
* The first test requires a recording call (`scenarios.push(` / `record(` / `scenario(`) inside that owning catch.
* The third test is the falsification: delete that one line and `report.fatal =` must still be present while exactly
  one line disappears, so the gate cannot be satisfied by a fragment that survived the edit.

## The two CI witnesses

| harness | run | artifact | verdict |
|---|---|---|---|
| `tools005b-baseline-source-v26` | [51196400925](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51196400925) | `tools005b-baseline-source-v26.mjs-witness-ci-51196400925` | `verdict=GREEN status=passed scenarios=9 pass=9 fail=0 gitHead=b6626dcf4 testedCodeSha=b6626dcf4 capturedAt=2026-12-22T23:23:11.399Z` |
| `auto-reorg-v26` | [51197969257](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51197969257) | `auto-reorg-v26.mjs-witness-ci-51197969257` | `verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=b6626dcf4 testedCodeSha=b6626dcf4 capturedAt=2026-12-22T23:30:38.927Z` |

Both were graded locally against the download with `node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs
<apps/web/e2e dir> --expect=b6626dcf42e40f08ce4fad48b2e81c6ccea8c994` -> `VERDICT ok artifacts=1 red=0
fixtures_skipped=0`, which is the same instrument the workflow's gate step runs. The first `tools005b` dispatch
(51194683122) returned the same 9/9 green, so the result is reproducible on the byte and not a one-run fluke.

## Two dispatch facts this unit had to learn the hard way

1. The `harness` input must carry its `.mjs` extension. `harness=auto-reorg-v26` passes the workflow's character
   check, then dies at `HARNESS_NOT_ON_TARGET`, and because that guard exits before the matrix the witness job is
   **skipped** while the plan job fails - a three-minute red that reads as "the harness is not on the target" instead
   of "the input was a stem".
2. A run cannot be attributed by its `inputs`. `GET /repos/.../actions/runs/<id>` returns no `inputs` key at all for
   these dispatches (measured: `keys|join(",")` on 51196400925 lists 35 keys, none of them `inputs`), so a watcher
   that polls `inputs.harness` reports a settled green run as "the dispatch was lost" and re-dispatches. What the run
   does publish is the job name `witness (<harness>.mjs)` and the artifact
   `<harness>.mjs-witness-ci-<run id>`; that is the attribution the lane actually has.

## What the harvest moved

`scenario-register-row-sync.mjs` re-scores a row and refuses to invent one (`"the register has no row with this spec,
so nothing can be re-scored"`), so under the WS-009/WS-010 rule each row was created empty with the header's 11
columns and the instrument wrote its numbers:

```
ROW tools005b-baseline-source-v26 line=121 status=VERIFIED scenarios=9+0-9 evidence=github-actions run 51196400925
ROW auto-reorg-v26 line=122 status=VERIFIED scenarios=7+0-7 evidence=github-actions run 51197969257
```

* register: 119 -> 121 data rows, CRLF preserved, 0 bare LF.
* `UNREGISTERED_BASELINE`: 16 -> 14 names; both survivors of this pair were deleted from the pin, which is what the
  census test demands once a row exists.
* `CI_CERTIFIABLE` in `tests/test_witness_ci_boot_contract.py` gained both names, so the four boot/stamp rules guard
  them the way they guard the rest, instead of only line 5's corpus guard.
* the sync instrument's own `const HARNESS = [` allowlist gained both names with the reason inline.
* control pass over the same inputs: `CONTROL PASS: all 7 planted falsifications were refused` before each `--apply`.

## Local gates on the landed byte

`py -m pytest -q tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py
tests/test_help_quote_pairing.py tests/test_witness_ci_boot_contract.py
tests/test_witness_report_gate_contract.py` -> **45 passed**.
`node --test apps/web/e2e/witness-boot.test.mjs` -> 12/12, `node --test apps/web/e2e/harness-selectors.test.mjs` ->
36/36, `node --check` on both harnesses clean, and every touched file at 0 bare LF.

## Still open after this unit

`UNREGISTERED_BASELINE` keeps 14 names. Five of them are `UNWITNESSABLE_BASELINE` (the artifact directory is not the
harness file's stem, so the gate never sees the report) - two of those are being fixed under HS-008 in its own PR,
and the three that remain belong to other units' harnesses: `adm006-industry-tab-v26` (stamps nothing; ADM-006),
`comparisons-window-v26` (writes `cubi-003-comparisons`; CUBI-003) and `schedule-population-v26` (SCH-006, line 2).
`edit-replace-v26` and `page-setup-v26` stay pinned with the causes HS-006 measured, and the 12 names in
`UNBOOTABLE_BASELINE` are booked there rather than converted here.
