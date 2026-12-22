# HS-003 - dispatching the residue, and auditing the matrix's run ids (line 3, 2026-12-22)

Unit: HS-003, the twenty-first unit of «خط ۳ — ممیزی Help و ماتریس پوشش». Branch `feat/line3-hs003-witness-dispatch`, cut from landed main `2e9f7bbc0` and rebased three times as other lines landed under it - onto `399839f07` (#2706), onto `01d7d12a4` (HS-004's landing, #2719), and onto `a55495b2b` (#2722), which is the merge-base every figure below is measured against. Where HS-002 spent no CI minutes because the world had already kept the artifacts it needed, this unit spent them: the residue HS-002 left in the census pin is exactly the set that had no retained artifact, and only a dispatch can change that. 10 runs were downloaded and judged here, and the matrix's own run-id claims were audited against the same API.

## The rule this unit follows

A witness is green when the artifact says so, and the artifact is read with the repository's instrument, not with a rule written inside a harvest script:

```
$ node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs <artifact.json> --expect=c2667181f
```

The first version of this unit judged inline, the way HS-002's harvest script did, and disagreed with the instrument on two harnesses whose reports are all-pass but whose schema the gate refuses. An inline rule that is more generous than the gate is how a register row comes to claim a run the CI would not certify, so the inline rule was deleted and the instrument is called per artifact. Every verdict below is its output.

## What came back GREEN, and what was written

| harness | run | tested sha | scenarios | instrument | register row |
|---|---|---|---|---|---|
| `activity-box-template-v26` | 51086174054 | `c2667181f` | scenarios=6 pass=6 fail=0 | `GREEN` rc=0 | `VERIFIED 6+0-6` |
| `activity-network-options-v26` | 51086922477 | `c2667181f` | scenarios=6 pass=6 fail=0 | `GREEN` rc=0 | `VERIFIED 6+0-6` |
| `activity-network-positions-v26` | 51087613295 | `c2667181f` | scenarios=6 pass=6 fail=0 | `GREEN` rc=0 | `VERIFIED 6+0-6` |

Each row was created empty and scored by `docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs`; the three harness names were added to its HARNESS list first, because `pickReports()` matches a JSON to a harness only through that list and an unlisted spec is skipped quietly - the silent no-op the list exists to refuse. The note column carries, per row, the run id, the artifact's own capturedAt, the sha, the PR that landed it (#2712), and the blob equality proof:

- `activity-box-template-v26`: blob `005498b7a` at the tested head, `005498b7a` on HEAD, `git rev-list --count` = 0, note 764 chars.
- `activity-network-options-v26`: blob `c76c8cc59` at the tested head, `c76c8cc59` on HEAD, `git rev-list --count` = 0, note 767 chars.
- `activity-network-positions-v26`: blob `2e3499f15` at the tested head, `2e3499f15` on HEAD, `git rev-list --count` = 0, note 769 chars.

The sync's own falsification pass was run against the first artifact after the list edit, because editing the list is editing a gate:

```
CONTROL foreign_gitHead caught=true problems=1 first=gitHead 111111111111 is not the witnessed head c2667181fd0b
```
```
CONTROL hidden_failed_scenario caught=true problems=3 first=declared passed=6 disagrees with the scenario list (5)
```
```
CONTROL zero_scenarios caught=true problems=1 first=the artifact records zero scenarios, which is the shape this unit clos
```
```
CONTROL clean_runtime_broken caught=true problems=1 first=exceptions carries 1 entries
```
```
CONTROL truncated_row caught=true
```
```
CONTROL nested_history caught=true levels=1
```
```
CONTROL rescoring_echo caught=true (a re-score that echoes itself and drops the older claim escapes)
```
```
CONTROL PASS: all 7 planted falsifications were refused
```

## What stayed refused, and why that is not "untested"

| harness | run | the instrument's reason | kept in |
|---|---|---|---|
| `tools005b-baseline-source-v26` | 51084819580 | [status_absent] | UNREGISTERED_BASELINE |
| `auto-reorg-v26` | 51088186458 | [status_absent; testedCodeSha_absent] | UNREGISTERED_BASELINE |
| `account-password-v26` | 51085607823 | no report JSON under `apps/web/e2e/artifacts/account-password-v26/` - the artifact holds only the harness log; the log raises `Error: CONSTRUCTION_PM_POSTGRES_DSN is required: this witness rotates a real credential` | UNREGISTERED_BASELINE |
| `print-letters-v26` | 51084644286 | no report JSON under `apps/web/e2e/artifacts/print-letters-v26/` - the artifact holds only the harness log; the log raises `Error: PREVIEW_DID_NOT_START: fetch failed` | UNREGISTERED_BASELINE |
| `localization-rtl-v26` | 51093235469 | no report JSON under `apps/web/e2e/artifacts/localization-rtl-v26/` - the artifact holds only the harness log; the log raises `Error: PREVIEW_DID_NOT_START: fetch failed` | UNREGISTERED_BASELINE |
| `portfolio-v26` | 51098651722 | no report JSON under `apps/web/e2e/artifacts/portfolio-v26/` - the artifact holds only the harness log; the log raises `Error: PREVIEW_DID_NOT_START: fetch failed` | UNREGISTERED_BASELINE |

`account-password-v26` is a different class from the other five: it refuses to run without a secret the witness workflow does not carry, so no dispatch of it can go green until that is decided, and the decision is not line 3's to make unilaterally. `tools005b-baseline-source-v26` and `auto-reorg-v26` are the interesting pair: 9 of 9 and 7 of 7 scenarios pass in their own reports, and the verdict step still refuses them, because the report has no `status` field and the auto-reorg report's `testedCodeSha` is empty. Those are harness reporting defects in files this unit does not own (landed by #2523 and #2541), and the conservative path is the one taken: the pin keeps the names, the reason is written above, and no row is created that the CI gate would refuse.

## The matrix's run-id claims, audited

`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` cites 34 distinct Actions run ids across 50 citing lines. For each, the run was fetched, its artifacts listed, and the harness pairing read from the artifact name (`<harness>.mjs-witness-ci-<run>`), which is the shape HS-002 established as authoritative. Verdicts: LINE_NAMES_NO_HARNESS=2, MATCH=46, NO_ARTIFACT_RETAINED=2.

Both counts are the matrix at the revision the audit read (`399839f07`, this branch's base before the last rebase), before HS-004's §2.1 row landed and before this unit's own row went above it; those add citing lines and run ids of their own, and every matrix line number quoted below is that file's numbering too. The run ids themselves are what a reader re-resolves, and they do not move when a row lands.

- Every cited run resolves: 34 of 34, none missing.
- No citation points at a harness other than the one its sentence names: **0 mismatches** across 50 citing lines. The 2 recorded as `LINE_NAMES_NO_HARNESS` are matrix lines 34 and 36, both citing run 50697601965: the §7 rows for WS-004 and WS-006 name the tab and selection behaviour in prose without naming a `-v26` harness file on the same line, and that run's retained artifacts are `activity-multi-select-v26,workspace-window-tabs-v26`.
- Two citations can no longer be re-read, because GitHub has dropped their artifacts: run 50917104253 (matrix line 185), run 50773633636 (matrix line 195). Both runs exist and their status is in `runid.tsv`, so the pointer is real; what is gone is the evidence behind the sentence. This unit books them rather than editing another unit's rows: the register's live claim for `workspace-theme-contrast-v26` is run 50926476782, which is retained and green, so that row is not left without a witness - only that one §2.1 sentence is.

The full table is machine-written by `tools/runid.py`, committed beside this document, and its output `runid.tsv` (34 rows; columns: run, exists, branch, head, status, witnessed harness names, first citing line) and `claims.tsv` (50 rows; per citing line, the harness the sentence mentions against what the run actually produced) are committed too, so the verdicts above can be re-read without `gh` auth. Re-running the committed script against that revision's matrix, with its output diverted to a scratch directory, reproduced both tables byte for byte.

## One cause for the residue that stayed refused

Reading the refusals together is the finding of this unit, and it was not visible from any single artifact. The workflow builds the bundle and installs the Python runtime, but it starts no preview: measured on `.github/workflows/line5-browser-witness.yml`, there is no `services:` block, no `ensurePreview` call and no `baseUrl` export - the step is literally `Run <harness> against the served preview`, and the harness is responsible for the serving. That job belongs to `apps/web/e2e/witness-boot.mjs`, which exports `ensurePreview` (`:36`) and `stampWitnessReport` (`:74`), the latter being what puts `status` and `testedCodeSha` into the report.

| harness | imports `witness-boot` | outcome |
|---|---|---|
| `activity-box-template-v26` | yes | run 51086174054 GREEN, row written |
| `activity-network-options-v26` | yes | run 51086922477 GREEN, row written |
| `activity-network-positions-v26` | yes | run 51087613295 GREEN, row written |
| `tools005b-baseline-source-v26` | no | refused: report without `status` |
| `auto-reorg-v26` | no | refused: report without `status` |
| `account-password-v26` | no | refused: no report JSON |
| `print-letters-v26` | no | refused: no report JSON |
| `localization-rtl-v26` | no | refused: no report JSON |
| `portfolio-v26` | no | refused: no report JSON |
| `publish-layouts-v26` | no | dispatched, not retained |
| `remote-exchange-v26` | no | dispatched, not retained |
| `report-organizations-v26` | no | dispatched, not retained |
| `report-wizard-v26` | no | dispatched, not retained |

So the two refusal classes in the table above - a preview that never answers, and an all-pass report the verdict step cannot read - are the same defect seen from two sides: a harness that does not use the shared boot also does not use the shared stamp. It is not a product failure and it is not flake, and it is a five-line change in each harness (`import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs"`, call them where the file currently hand-rolls `waitForHttp(..., 30000)` and writes its own report). This unit does not make that change: the seven files were landed by other units (#2410, #2475, #2523, #2541, WS-009), converting one is exactly the kind of edit that causes two lines to collide over one harness, and the census pin already carries the names. What line 3 does own is the booking, so it is recorded here, in the §2.1 ledger row, and in the pin comment.

## Dispatch, honestly counted

The first pass recorded 3 of its harnesses as `0/timeout` while their runs had in fact completed. Cause, measured: a `workflow_dispatch` run's `head_sha` is the tip of `--ref` at dispatch time, and main moved during the batch (`a556e0cd3`, then `dd29b554f`), so the script's lookup `head_sha == c2667181f` matched nothing after that point. The runs were recovered from the artifact names, which are immune to the drift - the same reason `pick.py` keys on them. A second pass re-dispatched `portfolio-v26` and `print-letters-v26` (runs 51109016430 and 51109703421, both `completed/failure`, both with the same `PREVIEW_DID_NOT_START` log and the same missing report) and was then stopped rather than continued, because the section above is why they fail and it applies unchanged to the five harnesses still queued.

## Gates, bytes

```
$ py -m pytest tests/test_e2e_harness_register_census.py -q
15 passed in 2.81s
```

The pin went from 20 names to 17, losing exactly the three rows written here:

```
account-password-v26 adm006-industry-tab-v26 admin-time-abbreviations-v26 auto-reorg-v26 comparisons-window-v26 edit-replace-v26 help-online-preference-v26 localization-rtl-v26 page-setup-v26 portfolio-v26 print-letters-v26 publish-layouts-v26 remote-exchange-v26 report-organizations-v26 report-wizard-v26 schedule-population-v26 tools005b-baseline-source-v26
```

```
3      0       docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv
9      0       docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs
1      0       docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md
26      5       tests/test_e2e_harness_register_census.py
```

The diff excludes this evidence directory on purpose: a generated document cannot report its own committed line count without the sentence changing the number it prints.

docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv: working copy CRLF 117, bareLF 0; git blob CR 0
docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs: working copy CRLF 421, bareLF 0; git blob CR 0
tests/test_e2e_harness_register_census.py: working copy CRLF 374, bareLF 0; git blob CR 0
register rows, header excluded: 116

## Reproduce

```bash
# judge one downloaded artifact the way CI does
node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
     <scratch>/run-51086174054/apps/web/e2e/artifacts/activity-box-template-v26/witness.json \
     --expect=c2667181fd0b64225002daa9c2a4de7e21c07720; echo $?
# the ratchet, and the instrument's self-test
py -m pytest tests/test_e2e_harness_register_census.py -q
CB53_SYNC_CONTROL=1 node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs \
     --artifacts=<scratch>/run-51086174054 --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv \
     --head=c2667181fd0b64225002daa9c2a4de7e21c07720 --run=51086174054 --only=activity-box-template-v26
# re-audit the matrix's run ids (needs `gh` auth; rewrites the two tables)
py docs/workspace/evidence/line3-hs003-witness-dispatch-2026-12-22/tools/runid.py
```

## Not claimed

No requirement row changed status: the three harnesses witness clauses of ACT-013 (matrix line 54), a row whose share line 3 transferred to line 2 in the group census, so this unit writes register rows and the §2.1 ledger line and touches no status word. The two schema-refused harnesses are not marked failed either - their scenarios passed, and the finding is about their report shape. `account-password-v26` is not booked as untested but as blocked on a secret the shared workflow does not carry. The 4 unwitnessable-by-naming names were not dispatched; re-dispatching them would spend CI minutes to reproduce a sentence already written in `UNWITNESSABLE_BASELINE`. And the conversion this unit's own finding points at - importing `witness-boot` in the seven unconverted harnesses - is deliberately not done here: those files belong to the units that landed them, and the register's honest vocabulary has a place for a named reason, which is where it is written.
