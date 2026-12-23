# HS-008 - two harnesses that passed in CI and were still refused, because the report landed one directory away

Line 3 · Help parity and witness governance · 2026-12-23. Head `de1dc650eac7bec33ddacfddb483895844fac7a9` (the witnessed
byte; the branch tip after rebasing onto `ae76024cd` is `5a53ba8f9`), PR #2742, branch
`feat/line3-hs008-artifact-dir`. Companion to `line3-hs002-artifact-harvest-2026-12-22/`, which pinned both names, and
to `line3-hs007-harness-stamp-2026-12-23/`, which converted the two harnesses whose refusal had a different cause.

## The measurement that made this a unit and not a guess

`tests/test_e2e_harness_register_census.py` carried five names in `UNWITNESSABLE_BASELINE`, and its own comment said
why they were there: the witness workflow judges `apps/web/e2e/artifacts/<harness>`
(`.github/workflows/line5-browser-witness.yml:305`, `base="${{ matrix.harness }}"` with `.mjs` stripped), so a harness
that writes its report anywhere else can never be scored from CI. That was a claim about a mechanism; run
**51046911795** is the measurement of it:

```
status=passed  scenarios=6  pass=6  fail=0  noise=0
VERDICT refused reason=no_evidence_json path=apps/web/e2e/artifacts/help-online-preference-v26
```

A clean six-scenario browser walk, and a red verdict step, because `help-online-preference-v26.mjs` built
`const outDir = join(artifactsDir, "help-online-preference")`. Same shape in `admin-time-abbreviations-v26.mjs`
(`"admin-time-abbreviations"`). Nothing about either harness was broken except the directory name.

## The rename, and the guard that caught the half-fix

Both `outDir` values now use the harness file's own stem. The first pass changed only `outDir` and line 5's corpus
guard failed it: `apps/web/e2e/witness-boot.test.mjs` has a test named *"no harness screenshots into a directory
nothing creates"* (line 780), and `capture()` builds its file name from a second literal -
`` const file = `<suite>/${name}.png` `` - so renaming `outDir` alone would have moved the report and stranded the
frames in a directory no code creates any more. The screenshot prefix and the header sentence that points a reader at
`` `e2e/artifacts/<suite>/witness.json` `` moved with it. `reportDir = join(tmpdir(), "<suite>")` deliberately did
**not** move: that is a scratch path, not the evidence path the gate reads.

## The two CI witnesses

| harness | run | artifact | verdict |
|---|---|---|---|
| `admin-time-abbreviations-v26` | [51200575615](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51200575615) | `admin-time-abbreviations-v26.mjs-witness-ci-51200575615` | `verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=de1dc650e testedCodeSha=de1dc650e capturedAt=2026-12-22T23:45:31.260Z` |
| `help-online-preference-v26` | [51201059512](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51201059512) | `help-online-preference-v26.mjs-witness-ci-51201059512` | `verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=de1dc650e testedCodeSha=de1dc650e capturedAt=2026-12-22T23:47:54.669Z` |

Both graded with `node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs
<apps/web/e2e/artifacts>/<harness> --expect=de1dc650eac7bec33ddacfddb483895844fac7a9` -> `VERDICT ok artifacts=1 red=0
fixtures_skipped=0`. Attribution came from the run itself, not from recency: the job is named
`witness (<harness>.mjs)` and the artifact carries the run id, and a dispatch that failed attribution
(51198805384, cancelled by the shared `line5-browser-witness` concurrency group while HS-007's runs held the lane) was
discarded rather than harvested.

## What the harvest moved

Rows created empty with the header's 11 columns, scored by `scenario-register-row-sync.mjs --apply` after
`CONTROL PASS: all 7 planted falsifications were refused` over the same inputs:

```
ROW admin-time-abbreviations-v26 line=121 status=VERIFIED scenarios=6+0-6 evidence=github-actions run 51200575615
ROW help-online-preference-v26  line=122 status=VERIFIED scenarios=6+0-6 evidence=github-actions run 51201059512
```

* register: 119 -> 121 data rows on this branch, CRLF preserved, 0 bare LF.
* Corrected after the rebase on `e91a22e3d`: HS-007's two rows landed first, so the block above was printed on
  `548a2cd99` and the same two rows are now data rows 122 and 123 of 123. The tool output is kept as printed. Its
  two removals also stack on HS-007's removal of `auto-reorg-v26` and `tools005b-baseline-source-v26`, so on the
  merged tree `UNREGISTERED_BASELINE` runs 16 -> 12 rather than 16 -> 14; `UNWITNESSABLE_BASELINE` is 5 -> 3 as
  written, because HS-007 did not touch that set.
* `UNREGISTERED_BASELINE`: 16 -> 14 names.
* `UNWITNESSABLE_BASELINE`: 5 -> 3 names, with the comment rewritten to keep the measurement (run 51046911795's
  fields, the `:57` line of the pre-unit blob that produced them, and the fact that both harnesses came from
  ADM-004b/ADM-004c at `f2064a310` already importing `witness-boot.mjs` and stamping) and to name the cause per
  survivor: `adm006-industry-tab-v26` stamps nothing (ADM-006, another line's harness), `comparisons-window-v26`
  writes `cubi-003-comparisons` (CUBI-003), `schedule-population-v26` came from SCH-006 (`14f229382`), a row family
  line 2 holds.
* `CI_CERTIFIABLE` gained both names - `violations()` returns `[]` for both files, measured before the name was added -
  and the sync instrument's `const HARNESS = [` allowlist gained both.

## Local gates on the landed byte

`py -m pytest -q tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py
tests/test_help_quote_pairing.py tests/test_witness_ci_boot_contract.py
tests/test_witness_report_gate_contract.py` -> **42 passed**;
`node --test apps/web/e2e/witness-boot.test.mjs` -> 12/12;
`node --test apps/web/e2e/harness-selectors.test.mjs` -> 38/38;
`node --check` clean on both harnesses.

## Why this unit touched nothing that belongs to another line

No shared workflow file was edited - the gate's directory contract is documented in Help and in the workflow comment,
and moving the harness to satisfy it is smaller than changing a file every line dispatches. The other three
`UNWITNESSABLE_BASELINE` names were left alone on purpose: each is that harness author's conversion to book, and two of
them already have a unit of their own.
