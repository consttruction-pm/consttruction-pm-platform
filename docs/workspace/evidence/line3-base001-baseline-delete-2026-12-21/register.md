# Line 3 — BASE-001 baseline delete (2026-12-21)

Unit 8 of line 3. Help's `Project > Maintain Baselines` delete becomes a real command: server route,
composition, preview wiring, and the Cost register's two-click dialog, with tests on both sides.

## Help authority (quotes grepped on this tree)

- engineering-v26 `docs/reference/help/engineering-v26/pages.txt:14921-14929`, printed p. 11 of 61:
  "Choose Project, Maintain Baselines. Select the baseline you want to delete, click Delete, then click Yes."
  and "You cannot delete an active baseline. An active baseline is any baseline marked as the primary,
  secondary, or tertiary baseline in the Assign Baselines dialog box."
- user-guide-v26 `docs/reference/help/user-guide-v26/pages.txt:7958-7966`, printed p. 9 of 54: the same
  procedure and the same note.

## Delivered

Server: `src/construction_pm/p6_baseline_delete.py` (`p6-baseline-delete.v1`, `PROJECT_WRITE`, scope and
revision guards). One transaction removes the snapshot's `p6_baseline_activity` windows then its
`p6_baseline` row; `project_baseline_rollup` rows citing it are cleared afterwards through
`clear_baseline_rows`. The receipt answers `activities_deleted` and `rollup_rows_cleared`.
`p6_baseline_role_assignment` is never rewritten: PRIMARY/SECONDARY/TERTIARY refuse with
`BASELINE_ACTIVE_CANNOT_DELETE:<ROLE>`; the Project Baseline slot refuses with
`BASELINE_PROJECT_SLOT_IN_USE` because that column carries a real foreign key that Help's sentence does not
discuss (documented divergence, not a claim attributed to Help). History rows survive the deletion.

Repositories: `P6BaselineRepository.delete`, `P6BaselineActivityRepository.delete_baseline`,
`ProjectSummaryStore.clear_baseline_rows`, each with its Postgres twin statement.

Route: `DELETE /api/projects/{id}/p6/baselines/{baseline_id}` in
`src/construction_pm/http/project_lifecycle_routes.py` — claimed only when the API is composed
(otherwise `ROUTE_NOT_FOUND`), body allow-listed to `contract_version` and `expected_revision`, refusals
mapped by `_baseline_delete_error` (409 for stale revision and both slot conflicts), `baseline.delete`
audit row carrying the counts.

Wiring: `deployment/production_runtime.py` + `http/production_composition.py` (summary store attached
once) and `preview/runtime.py`.

Web: `apps/web/src/baseline-maintain.ts` (`deleteBaseline`, `baselineDeleteRefusal`,
`baselineActiveRole`, `parseDeleteReceipt`), `apps/web/src/baseline-dialogs.ts`
(`renderBaselineMaintainDialog`, `handleBaselineMaintainAction`, `deleteFailureCopy`), and
`apps/web/src/workspace-cost.ts` mounting the writer-only "Maintain Baselines" command, re-reading the
registers from the server after a receipt.

## Executed

| Leg | Result |
|---|---|
| `tests/test_p6_baseline_delete.py` | 16 passed, 0 skipped |
| baseline repos + role HTTP + Postgres twins | 40 passed, 11 skipped |
| summarize + register migrations + `tests/architecture/test_production_runtime_route_wiring.py` | 96 passed, 6 skipped |
| baseline api / capture / assignment-conversion | 29 passed, 0 skipped |
| preview runtime + current-project source + update + activity api | 88 passed, 0 skipped |
| `apps/web` `baseline-maintain.test.ts` | 17 pass (9 new legs) |
| `apps/web` `baseline-dialogs.test.ts` | 38 pass (14 new legs) |
| `apps/web` `workspace-cost.test.ts` | 23 pass (4 new legs) |
| `npm run typecheck` (`tsc --noEmit`) | exit 0 |

Every skip is `CONSTRUCTION_PM_POSTGRES_DSN is not configured` (17 rows across the two Postgres files and
the summarize/migration chunks); CI runs them with a DSN.

## Non-vacuity

Four planted mutants, each restored byte-identical (sha256 verified):

- active-role branch removed in `p6_baseline_delete.py` → 2 failed, 14 passed.
- client-side refusal removed in `baseline-maintain.ts` → 1 failed in `baseline-maintain.test.ts`,
  3 failed in `baseline-dialogs.test.ts`.
- every row allowed to offer Delete in `renderBaselineMaintainDialog` → 3 failed.
- `await reloadAll()` dropped after the receipt in `workspace-cost.ts` → 1 failed.

## Not VERIFIED

No live-browser session was affordable on this 2C/4T host (~0.5 GB free RAM against the served-app
walk's floor), and `apps/web/e2e/tools005b-baseline-source-v26.mjs` does not drive the maintain dialog.
The dialog's rendering, both steps and the reload are pinned by unit legs and CI only, so the matrix row
keeps WIRED_WRITE. `docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv:104` was re-noted for the
same reason: the parity verdict stays PARTIAL because Rename is still missing.
