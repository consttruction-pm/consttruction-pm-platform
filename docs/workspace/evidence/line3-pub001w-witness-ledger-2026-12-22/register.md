# Unit 18 — PUB-001w: witness governance for the publish flow (2026-12-22)

Line 3 owns the Help Parity & Coverage Matrix *and* the e2e ledger. Most of that job is code units;
this unit is the part that is not: a harness that had been on main for three weeks with no CI witness
and no register row, and a matrix status cell that still said so.

Base head at branch point: `cc22f619d` (origin/main, #2702 merged).
Branch: `feat/line3-pub001-witness-ledger`.

## What was measured before any edit

| Fact | Where | Reading |
| --- | --- | --- |
| Harness exists | `apps/web/e2e/project-website-v26.mjs` | landed in `0b307a370` — line 4's "served-preview browser witness for ACT-013, PUB-001 and SC-38" (PR #2609) |
| Never run in CI | `gh run list --workflow=line5-browser-witness.yml` | no dispatch for this harness on any head |
| No ledger row | `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` | the file carried 85 rows; none named `project-website-v26` |
| Sync tool did not know it | `docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs` | the harness list stopped at `expenses-v26`, so the instrument would refuse the row |
| Matrix still open | matrix line 129 (PUB-001) | status cell said "no live-browser witness was run" |

An unwitnessed harness and an unregistered harness are the same drift seen from two directions: the
suite status file is what the next reader trusts, and it said nothing about the publish flow at all.

## What shipped

Three files, no product code:

1. `docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs` — `"project-website-v26"`
   appended to the harness list (line 113) with the WS-009/WS-010 rule restated in the comment above it:
   a new harness gets an empty 11-column row first, because the instrument refuses to invent a row.
2. `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` — row created empty at line 86, then scored by
   the instrument rather than typed:
   `ROW project-website-v26 line=86 status=VERIFIED scenarios=6+0-6 evidence=github-actions run 51040820389 (line5-browser-witness)` / `APPLIED 1 rows`.
3. `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` — line 129's residual
   clause replaced with the run evidence, and a §2.1 head row `PUB-001w` added directly under the
   delimiter (row 141). PUB-001 itself stays `WIRED_WRITE`; only the witness residual closes.

## The witness

Dispatched on the tree it certifies: `gh workflow run line5-browser-witness.yml --ref main
-f harness=project-website-v26.mjs -f sha=cc22f619d… -f ref_hint=main`.

Gate line read back from the run, not from memory:
`FILE … verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=cc22f619d testedCodeSha=cc22f619d`.
Artifact `project-website-v26.mjs-witness-ci-51040820389` (id 17539617533), downloaded inside the repo;
`apps/web/e2e/artifacts/project-website-v26/witness.json` is the row source the ledger instrument parsed.

Six scenarios, all through the publisher itself: 01 `Tools ▸ Publish ▸ Project Web Site` opens on
`p6-project-website.v1` with the Default scheme protected; 02 Publish renders a site that is listed and
fetched back from its own route; 03 Edit republishes in place and the served file carries the edited
name; 04 Save Scheme adds a named scheme and Delete Scheme removes only that scheme; 05 Delete removes
only that published site and its files; 06 Close dismisses the dialog with no page or server faults.

## Witnesses run locally

| Instrument | Result |
| --- | --- |
| `tests/test_matrix_row_shape.py` | 7 passed (after the row-shape repair below) |
| `scenario-register-row-sync.mjs --only=project-website-v26 --apply` | `APPLIED 1 rows`, status from the artifact |
| `CB53_SYNC_CONTROL=1 …` (same artifact) | `CONTROL PASS: all 7 planted falsifications were refused` |
| Ledger re-read after apply | row 86 `VERIFIED 6+0-6`, evidence string is the run id |

## Defect found and fixed while landing the row (own work, not inherited)

The first census run failed: `line 141 carries 9 cells, its table wants 4`. The row itself was well
formed. The cause was line endings: `core.autocrlf=true` checks the matrix out as CRLF, so
`_matrix_lines()` splits the whole file on `\r\n`; the inserted row carried a bare `\n`, which merged
it with the following row into one "line" and inflated its pipe count. Repaired by terminating that one
line with `\r\n`, verified `CRLF 789 / bareLF 0` in the working copy and `crlf 0` in the staged blob,
then 7 passed. Recorded because it applies to every future append to this matrix: **insert with the
working copy's own terminator, then check the blob is still LF.**

## Not claimed

- PUB-001 is not `VERIFIED`. Help's Graphics tab, Reports tab and per-element scheme customizer are
  still unbuilt, and the Publish Directory divergence stays open under decision D-706 — the row says
  so in its own cell.
- This unit did not edit line 4's harness. Line 3 ran it and registered it; authorship of the
  scenarios stays where it is. If a scenario is weak, that is line 4's file to change.
- Nothing here re-scores any other register row; the run touched exactly one row (`--only`).

## Pointers

- Run: https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51040820389
- Ledger row: `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` line 86
- Matrix: line 129 (PUB-001), line 141 (§2.1 head row PUB-001w)
- Scratch: `D:/Temp/line3-pub001w/` (deleted after this register lands)
