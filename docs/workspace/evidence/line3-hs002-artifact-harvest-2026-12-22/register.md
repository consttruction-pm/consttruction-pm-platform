# HS-002 - harvesting the witnesses CI already has (line 3, 2026-12-22)

Unit: HS-002, the twentieth unit of «خط ۳ — ممیزی Help و ماتریس پوشش». Branch `feat/line3-hs002-artifact-harvest`, cut from landed main `c2667181f`. This unit dispatched no workflow and spent no CI minutes: it read the artifacts GitHub still retains, and wrote the register rows that were the only thing missing.

## The question, and what the brief got wrong

The brief for this unit said: harvest «the 6 harnesses that have a green artifact on main and only lack a register row». HS-001 had just pinned 43 harnesses that the witness CI can run and the register does not mention. Six of them being harvestable is a guess about how many runs the world happened to keep, so the first act of the unit was to count instead of accepting the number.

GitHub's artifact list for this repository was walked page by page (`GET /repos/{owner}/{repo}/actions/artifacts?per_page=100&page=N`). The `?name=<harness>` filter was tried and returns nothing for these artifact names, so pagination is the only route. Result: **1,507 retained artifacts**, oldest created 2026-09-30, and none of the ones this unit needed carries `expired: true`. Of the 43 pinned harnesses:

- **23** have a retained artifact whose newest version is a GREEN witness -> harvested into register rows here.
- **2** have a retained artifact whose newest version is a **RED** witness -> refused, and booked below.
- **1** has a retained artifact that the verdict step cannot read (`help-online-preference-v26`, `VERDICT refused reason=no_evidence_json` on run 51046911795) -> stays in `UNWITNESSABLE_BASELINE`.
- **17** have no retained artifact at all -> still need a dispatch, and that is what the shrunken pin now means.

So the brief's 6 became 23, and the honest remainder became 20 rather than 37.

## Measured before the edit (main `c2667181f`)

| what | value |
|---|---|
| `apps/web/e2e/*-v26.mjs` files | 129 |
| register rows before | 88 |
| pinned unregistered before | 43 |
| phantom register rows | 2 (`activities-v26-scenarios`, `launcher-reference-project`) |
| pinned unwitnessable | 5 |
| census gate on that tree | `22 passed` (15 + 7) |

## What shipped

1. `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` - 23 rows added by the row-writing instrument, 88 -> 111 on the cut tree; the merged tree carries 112 because line 5's `project-delete-refusal-v26` landed by #2715 with its own row while this unit was open. Each row was created empty (11 columns, CRLF) and then scored from its own artifact by `scenario-register-row-sync.mjs --only=<harness> --apply`; no number in the register was typed.
2. `docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs` - the 23 names joined the `HARNESS` list with a comment block that says what a harvested row is and is not, and why two harnesses are absent.
3. `tests/test_e2e_harness_register_census.py` - `UNREGISTERED_BASELINE` 43 -> 20 names, docstring and comment updated with the harvest arithmetic and the two refusals.
4. This document, and a `HS-002` row at the head of section 2.1 of `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`.
5. The 23 notes each gained one provenance sentence, so a reader cannot mistake a harvested row for a dispatch this unit made. It names the run the artifact came from, the PR that landed the tested head, that landing sha, and whether main's copy of the harness is still the witnessed byte.

## Merging main while the unit was open

`origin/main` moved to `a556e0cd3` (#2715, line 5's project-delete-refusal witness) before this branch was mergeable. The only conflict was the register, append against append: both blocks were kept in file order, which leaves 112 rows with no duplicate `spec`, 11 columns per row and `bareLF 0`. The pin needed no change - a harness that arrives *with* a row is the case the ratchet shrinks on its own, which is the same direction PUB-001w exercised in HS-001. Census on the merged tree: 130 files, 112 rows, 20 unregistered, 2 phantom, `22 passed` with this row's numbers re-stated against it.

## The harvest, per harness

`testedSha` is the artifact's own `gitHead`, which equals its `testedCodeSha` in all 23. The artifact, not the run, is the authority on what was tested: run 50447520244 reports `head_sha` 0051a8f64, the ref tip at dispatch, while all five of its harvested legs carry `gitHead` 51bbef8d3, the sha the workflow was told to check out.

| harness | run | testedSha | scenarios | pass/fail | landed by | as | file on main |
|---|---|---|---|---|---|---|---|
| activity-suspend-resume-v26 | 50539018915 | cac67b4aa | 10 | 10 / 0 | #2598 | efb10a8c8 | identical |
| activity-usage-spreadsheet-top-v26 | 50937579468 | 2b0be91fb | 7 | 7 / 0 | #2646 | 27b643893 | identical |
| apply-actuals-v26 | 50939934319 | d131c8216 | 15 | 15 / 0 | #2674 | d131c8216 | identical |
| assistant-document-audit-v26 | 51014761975 | f8b4a0e98 | 7 | 7 / 0 | #2697 | 0a6be81c9 | identical |
| chart-box-v26 | 50447520244 | 51bbef8d3 | 9 | 9 / 0 | #2563 | 1a18a26e1 | identical |
| global-change-v26 | 50341009743 | 2cea1427c | 14 | 14 / 0 | #2505 | 18903fc8d | identical |
| issue-navigator-v26 | 50952215615 | 7346d17fc | 13 | 13 / 0 | #2683 | 7346d17fc | identical |
| launcher-open-recovery-v26 | 50405140252 | 2f8fd00b4 | 6 | 6 / 0 | #2554 | 2aae2d38d | identical |
| level-resources-v26 | 50542563934 | 1794f36cc | 5 | 5 / 0 | #2600 | 0d3861637 | identical |
| ref001-register-columns-v26 | 51016472809 | e7b8ea53e | 8 | 8 / 0 | #2701 | 52fbbb301 | identical |
| reports-cascade-v26 | 50447520244 | 51bbef8d3 | 7 | 7 / 0 | #2563 | 1a18a26e1 | identical |
| res006-primary-resource-v26 | 50950294350 | 7346d17fc | 11 | 11 / 0 | #2683 | 7346d17fc | identical |
| res007-interval-preference-v26 | 50978253522 | 3ac9065f1 | 8 | 8 / 0 | #2694 | 5e2d54b09 | **newer on main** |
| resource-explorer-v26 | 50447520244 | 51bbef8d3 | 9 | 9 / 0 | #2563 | 1a18a26e1 | identical |
| schedule-settings-v26 | 50964227365 | 1c7a36f13 | 9 | 9 / 0 | #2688 | 1c7a36f13 | identical |
| status-updates-v26 | 50463230529 | bed835202 | 17 | 17 / 0 | #2574 | 75092c80a | identical |
| summarize-v26 | 50447520244 | 51bbef8d3 | 8 | 8 / 0 | #2563 | 1a18a26e1 | identical |
| suspend-resume-v26 | 50960513837 | 6bdd27e04 | 9 | 9 / 0 | #2688 | 1c7a36f13 | identical |
| tools005-summary-periods-v26 | 50447520244 | 51bbef8d3 | 8 | 8 / 0 | #2563 | 1a18a26e1 | identical |
| top-down-estimation-v26 | 50542556982 | 1794f36cc | 12 | 12 / 0 | #2600 | 0d3861637 | **newer on main** |
| tracking-layouts-v26 | 50950809337 | 7346d17fc | 8 | 8 / 0 | #2683 | 7346d17fc | identical |
| usage-spreadsheet-options-v26 | 50947968663 | 8c375bfdc | 7 | 7 / 0 | #2685 | 551c671bd | identical |
| wbs-milestone-row-names-v26 | 50785160985 | 953d1c073 | 8 | 8 / 0 | #2645 | 953d1c073 | identical |

Five of these rows come from one run, `50447520244`, which is a `line5-browser-witness` matrix: chart-box, reports-cascade, resource-explorer, summarize and tools005-summary-periods were each a leg of it. The run's own conclusion is `failure`, because other legs of that matrix failed - which is a fact about those legs, not about these five. Judging per run would have thrown away five green witnesses; judging per artifact keeps them and still refuses the red ones.

Landing was checked the way a squash-merge requires. `git merge-base --is-ancestor <branch tip> origin/main` is false for squash-landed code, so the PR was read from `GET /commits/<testedSha>/pulls` and the landing commit tested instead: all **15 distinct landing shas are ancestors of `origin/main`** (`git merge-base --is-ancestor <sha> origin/main`, 15/15).

## What was refused, and why that is the finding

| harness | newest retained artifact | verdict | first failure |
|---|---|---|---|
| edit-replace-v26 | run 50447520244 on 51bbef8d3 | RED (0 of 1 pass) | edit-replace-aborted: WAIT_TIMEOUT: first load document |
| page-setup-v26 | run 50447520244 on 51bbef8d3 | RED (12 of 13 pass) | S13: Error: ASSERTION_FAILED: cb30-header-all-pages: the printed document has 1 sheet(s); fewer than 2 cannot distinguish a r |

Both harnesses also have older artifacts, and older runs of both were green at some point. Harvesting one of those would have put a VERIFIED row in the register for a scenario set that fails today, in the one table whose purpose is to say what has been witnessed. A register row is a claim about the present, so the rule this unit followed is: **the newest retained artifact decides**. The two failures belong to the lines that wrote those harnesses; they are booked here and in the matrix row rather than silently repaired in this diff.

## Run-id claims the ledger already made

The second half of the brief was to verify the run ids the ledger cites, since a harvest is only as trustworthy as the claims it builds on. Checked against the artifact list, where the pairing is mechanical - every witness artifact in this repository is named `<harness-file>.mjs-witness-ci-<run id>`, uniformly across all 1,507 - so a claim that run X witnessed harness Y is confirmed or refuted by the existence of one name.

| claim set | claims | confirmed | false |
|---|---|---|---|
| matrix `FILE <harness>/... report.json` citations naming a run | 81 | 81 | 0 |
| register `github-actions run <id>` citations | 29 | 29 | 0 |
| cell-level prose co-mentions (a run id and a harness name sharing a cell) | 66 | 57 clean, 9 flagged | 0 after reading |

The 9 flagged co-mentions are not false claims. Example: a cell whose run 50802582924 answers `calendars-v26` also names `calendars-jalali-v26` and `calendars-usage-v26` elsewhere in the same paragraph. Because the artifact name binds one run to one harness, such a cell invites a reader to check a pairing nobody asserted - a precision note for those cells, not a correction, and it is recorded here rather than rewritten inside another line's row.

## Gates and checks on this tree

```
py -m pytest tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py -q
...................... [100%]
22 passed

CB53_SYNC_CONTROL=1 node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs \
    --artifacts=D:/Temp/line3-hs002/matrix-chart-box-v26 --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv \
    --head=51bbef8d381363df1072e952485681e7b0e584cf --run=50447520244 --only=chart-box-v26 --apply
CONTROL PASS: all 7 planted falsifications were refused

git diff --numstat docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv
23      0       docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv
```

The control run against a harvested artifact is the check that the instrument still refuses a foreign gitHead, a hidden failing scenario, a zero-scenario report, a broken runtime, a truncated row, a note that stacks history, and a re-score that echoes itself. Control mode writes nothing, which the 23/0 numstat confirms: the register's whole diff is the 23 rows this unit intends.

Line endings, because this repository mixes them deliberately and a mixed table row merges into its neighbour. In the working copy the register, the sync tool and the matrix are uniformly CRLF - `bareLF 0` measured on each, which is what the guarded edit scripts assert before and after every write - while this document and the census test are LF there. In the objects git stores, all five are LF: `git show HEAD:<path>` reports `CR=0` for the register (113 lines), this matrix (793), the instrument (400), the census test (353) and this file, because `core.autocrlf=true` normalises on checkin and smudges on checkout. `node --check` is clean on the instrument.

## The 17 that still need a dispatch

These stay in `UNREGISTERED_BASELINE`, and no wording here makes them look witnessed: `account-password-v26`, `activity-box-template-v26`, `activity-network-options-v26`, `activity-network-positions-v26`, `adm006-industry-tab-v26`, `admin-time-abbreviations-v26`, `auto-reorg-v26`, `comparisons-window-v26`, `localization-rtl-v26`, `portfolio-v26`, `print-letters-v26`, `publish-layouts-v26`, `remote-exchange-v26`, `report-organizations-v26`, `report-wizard-v26`, `schedule-population-v26`, `tools005b-baseline-source-v26`.

## Reproducing this

```bash
# 1. enumerate what CI still keeps (the ?name= filter matches nothing here)
for p in $(seq 1 16); do gh api "repos/<owner>/<repo>/actions/artifacts?per_page=100&page=$p" \
  -q '.artifacts[] | [.name, .expired, .created_at] | @tsv'; done > all_arts.tsv
# 2. download the newest retained artifact per pinned harness, then judge it with the repo's own instrument
node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs <artifact-dir> --expect=<testedSha>
# 3. create the empty row, score it, then append the provenance sentence
node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs \
    --artifacts=<artifact-dir> --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv \
    --head=<testedSha> --run=<run id> --only=<harness> --apply
```

`D:/Temp/line3-hs002/harvest.tsv` holds the judged table this document is generated from (harness, run, testedSha, scenarios, pass, fail, report, commits touching the harness since, capturedAt, first failure, byte-identity with main). It is scratch and is deleted with the unit; the register rows and this table are the record.

## Not claimed

No browser ran for this unit. A harvested row certifies an artifact GitHub still retains, not a run HS-002 made - which is precisely why each note names its run id, since retention is GitHub's policy to end. Nothing here promotes or demotes a requirement row. The 17 unharnessed names, the 2 RED witnesses, and `help-online-preference-v26`'s renamed output remain open, in this pin and in their owning lines.
