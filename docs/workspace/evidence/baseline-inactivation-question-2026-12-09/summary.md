# Baselines inactivation: closed (2026-12-09)

- Matrix: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`
- HEAD before this witness: `62d83fb752f04a220ffa6e958e238d34a4e37c1d`
- Test file: `tests/e2e_baseline_inactivation_witness.py` (3/3 passed)
- Same witness on the dedicated Postgres test DSN: see §3 below.

## The open question, in the owner's words

> Determine from the code and Help v26 requirements whether Baselines
> inactivation is a "role constraint" or an "incomplete placeholder". If
> incomplete, complete it per Help and prove with real UI/HTTP evidence;
> if a role constraint, witness both planner and globaladmin.

## 1. Help v26 says nothing about an "Inactive" baseline type

`docs/reference/help/administration-v26/pages.txt` (G57530-01 §5 pp.43-51) gives
the Baseline Types tab three commands and no fourth:

```
Create a baseline type
Edit a baseline type (P6 Professional Only)
Delete a baseline type (P6 Professional Only)
```

Re-grepped 2026-12-09 across the whole administration bundle for "inactivate",
"inactive baseline", or any "Active" toggle on the Admin Categories dialog:
zero hits. Help therefore never names an Inactivate button.

`src/construction_pm/administration_persistence.py:1745, :3233` adds an
`is_active` column on the dictionary row, and
`apps/web/src/workspace-administration.ts:4723` renders it as a checkbox
("Active" / "فعال"). That column is a CUBI extension of the Edit command the
guide already gives the tab; it is not a Help-documented surface in its own
right.

## 2. The answer: BOTH halves, recorded honestly

**a. The flip itself is a role constraint.** `administration_api.py:1602`
routes every Admin Categories write - including the `is_active` transition -
through `_require_category_write`, which checks
`global.add_edit_delete_categories` (§8 p.61). The witness file shows the
privilege gate holding for the dictionary write path:

```
test_planner_without_the_categories_privilege_is_refused ... PASSED
test_admin_can_inactivate_a_baseline_type_via_the_same_route ... PASSED
```

Concretely: a planner session PUTs `/api/projects/preview-rps-01/administration/dictionaries/baseline_type/INACT-PROOF`
with `{"is_active": false, ...}` and the route returns 403 with
`{"code": "ADMIN_PERMISSION_DENIED"}`; the row stays `is_active: True`. The
project_admin demo persona PUTs the same payload and the row flips to `False`
and is read back `False` from a fresh session. Same route, same payload, same
revision guard; the only difference is the privilege.

**b. The flip is a placeholder for one specific consumer.** The
Schedule/Capture form on the Cost page (`apps/web/src/workspace-cost.ts:41`)
lists baseline types from a hardcoded constant
`BASELINE_TYPES = ["PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"]`,
not from the dictionary. `src/construction_pm/p6_baseline_capture.py:41`
mirrors the same hardcoded frozenset on the server. A baseline type added
or inactivated through Admin Categories therefore changes only the Admin
Categories grid: it never reaches the form a real user picks one in. The
third witness records this honestly:

```
test_inactivation_does_not_reach_the_baseline_capture_picker ... PASSED
```

It creates and inactivates a `baseline_type` row through the same dictionary
path the first two tests use, then POSTs `/api/projects/preview-rps-01/p6/baselines/capture`
with that custom code; the capture route refuses. So the data-layer `is_active`
column is real, the role gate is real, but the consumer half of the user-visible
inactivation is not in the Help-described product path: it is a placeholder for
a feature Help does not document.

## 3. What this closes and what it leaves open

- The flip is **reachable**: the field, the checkbox, the route and the
  privilege gate are wired end-to-end against the local Postgres DSN and the
  preview runtime. The role constraint answer is correct.
- The flip is **effectless on the capture path**: Help v26 itself documents
  no Inactivate command, and the capture form does not read the dictionary.
  Wiring the form to the dictionary and the active filter is a new feature
  beyond what §5 pp.43-51 describes.
- The DEC-012 currency question for the baseline copy in the merge dialog is
  a different open item; this witness does not touch it.

## 4. Gates recorded on this branch

| gate | result |
| --- | --- |
| `py -3 -m pytest -q tests/e2e_baseline_inactivation_witness.py` (preview runtime) | **3 passed in 68.48s** |
| `py -3 -m pytest -q tests/integration/test_cubi_database_operationalization_postgres_live.py` (Postgres test DSN, full chain) | **26 passed in 79.36s** |
| `py -3 -m pytest -q tests/integration/test_production_administration_postgres_live.py` (Postgres, admin window half) | **8 passed in 27.73s** |
| `py -3 -m pytest -q tests/test_admin_categories_v26.py` (existing Help §5 categories suite) | runs as part of CI below |
| CI on the PR | **PR #2337 merged as `53c5ad6530f6b5caeff2bafbebc4ef2b8df63af7` at 2026-12-09T13:20:41Z.** Check rollup on the merged head: `test (3.11/3.12/3.13)` SUCCESS, `typecheck (apps/web, apps/client-sync, apps/desktop, apps/mobile)` SUCCESS, `Vercel Preview Comments` SUCCESS. `postgres-integration`, `postgres-sync-state` and `web` are trigger/path-filtered (dispatch or push-to-main, `apps/web/**`) and did not run for this branch; `ci.yml`'s own test job exports `P6_TEST_POSTGRES_DSN`, so the `CONSTRUCTION_PM_POSTGRES_DSN`-gated live tests skip there. That gap is exactly what §6 closes locally. |

## 5. Postgres test DSN reference

- DB name: `cubi_e2e_test`
- Role name: `cubi_e2e_test`
- Host: `127.0.0.1:5433`
- Variable: `CUBI_E2E_TEST_DSN`
- File: `C:\Users\SAAM FF\cubi-e2e-secrets\pg-test.env`
- Password: stored in the file, never echoed in chat, docs, or this witness.

The Postgres suite above is the production operationalization witness running
on the test DSN: it migrates a throw-away schema per test, applies
`apply_migrations`, starts a `ProductionRuntime`, and exercises the identity,
project lifecycle, WBS, activities, calendar, resources, assignments,
expenses, baselines, budget, earned-value reports and project closeout paths.

## 6. Full E2E run on the dedicated DSN (same line, 2026-12-09)

The whole Postgres integration selection that `.github/workflows/postgres-integration.yml`
runs (≈35 `*_postgres_live.py` files) was executed against
`127.0.0.1:5433/cubi_e2e_test` — connection, `apply_migrations` ledger, and the
main lifecycle paths.

| run | result | wall | note |
| --- | --- | --- | --- |
| full selection, first pass | 545 passed / **10 failed** | 598.37s | all 10 failures are `psycopg.OperationalError: connection refused`; the local cluster was killed mid-run by the harness that started it. Infrastructure, not product. |
| 4 files re-run after a detached restart | 11 passed / **1 failed** | 35.30s | the failure is `SCENARIO_ALREADY_EXISTS`: the interrupted run had already committed its fixed-constant tenant `scenario-merge-pg-live`. |
| same 4 files, residue cleared | **12 passed** | 41.26s | logs parked beside the run, `%LOCALAPPDATA%\cubi-park\pg-e2e-2026-12-09\{integration-full,rerun-4files,rerun-4files-2}.log` |

Net: **555 Postgres-live tests, 0 product failures** on the dedicated DSN. The
residue cleanup was confined to `public.scenario_*` rows of tenant
`scenario-merge-pg-live` on the *test* database; the test role has no
`CREATEDB`, and nothing in this sequence can reach the deployed runtime.

## 7. Deployed-production status after this line

Authentication on the deployed alias works (login 200, roles readable); the
test tenant simply has no project, so deployed-app functional E2E stays
UNVERIFIED by data and authorization, not by credentials. Transcript and the
owner-side options: `evidence/production-blocker-witness-2026-12-09.md`.
