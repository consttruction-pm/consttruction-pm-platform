# UTIL-001: Global Change on the PostgreSQL deployment (2026-12-09)

Line 1, queue item 2. Authority: Oracle P6 Professional Help v26 (G57535-02), Chapter 6
"Global Change" / Chapter 11 Tools, User Guide `docs/reference/help/user-guide-v26/pages.txt`
lines 7196-7524, printed pp. 44-50.

## The measured gap

`GET /api/projects/<id>/p6/global-changes` and
`GET /api/projects/<id>/p6/global-change-definitions` answer `404 ROUTE_NOT_FOUND` on the
PostgreSQL deployment (read-only probe recorded in the line-1 charter journal, §4.1). The
cause is in code, not in configuration: `http/production_composition.py` decided the
backend with `isinstance(connection, sqlite3.Connection)`, and the deployment hands every
repository a `deployment.production_runtime.RequestConnection` proxy, so the family was
dropped from `extra_routes` before it could ever be reached.

Everything else the requirement needs already existed and was already witnessed on SQLite:
the typed evaluator, the preview/apply service, the immutable run history, the saved
specification register (`global_change_definition_persistence.py`), and the client window
(`apps/web/src/workspace-global-changes.ts`, `global-change-api.ts`, `global-change-contract.ts`).
The unit's real acceptance target was therefore the deployment: mount the window, and make
its writes durable and atomic in the dialect the deployment actually speaks.

## Help clauses this unit depends on

| Help statement (printed page) | What it forces in the deployment |
|---|---|
| "The last set of conditions you specified are the only ones available" (p. 44-45) | the specification and its statements are stored server-side, per tenant |
| "Multiple instances of global change specifications are not stored" (p. 45) | one row per name per tenant, regardless of how the name was typed |
| "Global change statements run in the order they are presented" (p. 49) | statement order is stored data, not client state |
| Preview Global Change, then Commit Changes / Cancel Changes (p. 46) | a preview must survive until the commit request, on a server that recycles connections between requests |
| committed changes traceable to "its original state" (p. 46) | per-row before/after values in the run register |
| all-or-nothing apply | one transaction for the batch, with no partial commit |

## What changed

| File | Change |
|---|---|
| `src/construction_pm/global_change_persistence.py` | `transaction_scope()` (dialect-aware), `PostgresGlobalChangeStore`, `PostgresActivityMasterProjectRevisionSource`, `_PG_SCHEMA` (5 tables + the run-order index), `_PG_*` write statements. `SQLiteGlobalChangeStore._transaction` now delegates to the shared scope; its behavior is unchanged, down to the statement it emits. |
| `src/construction_pm/global_change_definition_persistence.py` | `PostgresGlobalChangeDefinitionStore`: same insert/get/find_by_name/list_visible/update/delete semantics, `%s` placeholders, `lower(name)` in place of SQLite's `COLLATE NOCASE`, `updated_at DESC` index kept identical, revision compare-and-set on `rowcount`. |
| `src/construction_pm/global_change_api.py` | `apply()` wraps the whole batch in `transaction_scope(owner)`; any storage failure raises `GLOBAL_CHANGE_APPLY_FAILED` (500) and the batch is absent rather than half-applied. |
| `src/construction_pm/http/production_composition.py` | `_global_change_backend()` returns `("sqlite" \| "postgres" \| None, connection)`; both builders branch on it. The PostgreSQL branch issues **no DDL** at composition, because boot must stay DDL-free and the request connection is unbound at that point. |
| `src/construction_pm/deployment/migrations.py` | step 48 `global-change-registers` creates the six relations, calling the two stores' own `initialize()`. |
| six existing migration tests | registry-tail pins updated for step 48 (no assertion weakened; two "registered last" tests became "registered near the tail", which is the true claim once 48 exists). |

The transaction detail that decided the design: psycopg 3.3 has no `in_transaction` to ask
about, and `BEGIN IMMEDIATE` is not portable syntax, while the request boundary is the only
committer. `transaction_scope` therefore uses `connection.transaction()`, which BEGINs when
idle and SAVEPOINTs when already inside a transaction -- the deployment's case -- and never
ends a transaction it did not open.

## Witness

All numbers below were produced on this branch, against this clone's `src` (an editable
install elsewhere on this machine resolves `construction_pm` to a sibling clone, so
`PYTHONPATH` is pinned explicitly).

DSN-free decision tests -- `tests/test_global_change_postgres_composition.py` (9) and
`tests/test_migrations_global_change_registers.py` (5), plus the 6 registry-tail files:
**16 passed**. They prove the mount decision (SQLite and the Postgres repository mount, an
unknown repository mounts nothing), that composition on the deployment emits no DDL and
touches no statement, that the Postgres store joins the request transaction without
committing and without a `BEGIN`, and that step 48 is schema-only, contiguous, applied on a
boot recorded through step 47, and never replayed on a converged database.

Functional witness on a live PostgreSQL 16 -- `tests/integration/test_postgres_global_change_live.py`:
**8 passed, 0 failed** (the file is skipped without `CONSTRUCTION_PM_POSTGRES_DSN`, so CI
and any other machine take the same skip path as every other `test_postgres_*_live.py`).

| Test | What it actually exercised |
|---|---|
| `test_step_48_runs_on_a_real_server_and_is_idempotent` | the migration body against a real server: six relations present in `information_schema`, both indexes in `pg_indexes`, and a second run that errors nothing |
| `test_apply_writes_the_history_the_next_connection_can_read` | preview (5 matched / 5 affected) → apply → the run, its 5 entries with `before=4` / `after=6` and the advanced record revisions, re-read from a **second connection** |
| `test_a_refused_request_boundary_leaves_no_run_and_no_change` | preview and apply succeed, then the request fails after the batch: a fresh connection sees no run and every original duration |
| `test_a_batch_that_cannot_be_recorded_is_not_applied_in_part` | the activity saves are issued before the run row; with `save_run` unavailable, `apply` answers `GLOBAL_CHANGE_APPLY_FAILED` / 500 and no activity keeps the change |
| `test_the_same_idempotency_key_replays_the_first_run` | replay returns the first `run_id` with `replayed: true`, one run in history, durations +2 once and not twice |
| `test_a_spent_token_a_moved_row_and_an_expired_window_are_all_refused` | `GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED`, `GLOBAL_CHANGE_PREVIEW_STALE` after a row is edited outside the preview, `GLOBAL_CHANGE_PREVIEW_EXPIRED` 2 h past a 15-minute window |
| `test_one_tenant_cannot_see_or_spend_another_s_run` | two tenants on one project id: empty history, `GLOBAL_CHANGE_RUN_NOT_FOUND`, untouched durations, and `GLOBAL_CHANGE_PREVIEW_UNKNOWN` for the other tenant's token |
| `test_the_specification_register_round_trips_in_postgres_terms` | save → list → `delay SWEEP` refused as `GLOBAL_CHANGE_DEFINITION_NAME_TAKEN` through `lower(name)` → revision 1→2 → stale-revision `GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT` → delete → name free again |

Regression on the same head:

| Bundle | Result |
|---|---|
| `tests/test_global_change_*` (9 files, engine, routes, definitions, persistence, SQLite composition, the two new files) | 222 passed |
| `tests/test_migrations_*.py` + `tests/test_schema_bootstrap.py` | 32 passed, 1 skipped |
| `tests/test_*production_composition.py` + `tests/test_production_runtime_*.py` | 103 passed |
| full `pytest` on the final head | see the gates section of this bundle once the detached run lands |

## Limits this unit does not claim away

1. **Subject areas.** `SUPPORTED_SUBJECTS = {"activities"}`. Help (printed pp. 44-45) lists
   Activities, Activity Resource Assignments and Project Expenses. The other two subject
   areas are still absent, so UTIL-001 cannot be `VERIFIED`; it moves to `WIRED_WRITE`.
2. **Post-deploy HTTP witness.** This unit is witnessed at the service and database
   boundary. The deployed `ROUTE_NOT_FOUND` probe can only be re-run after this code is
   released, which is the post-deploy step of the cycle, not a claim made here.
3. **Production stayed read-only.** No project was created, no setting changed, no
   production row written. All writes went to uniquely-named tenants
   (`util001-<random>`) on the local throw-away cluster described below.

## Postgres test DSN reference

Same local cluster the baselines unit used: `C:\Users\SAAM FF\cubi-e2e-secrets\pg-test.env`
(variable `CUBI_E2E_TEST_DSN`), Postgres 16 on `127.0.0.1:5433`, database and role
`cubi_e2e_test`, `pg_hba` set to `trust` on loopback, so the DSN carries no secret. The
cluster is shared with sibling sessions; these tests are isolated by tenant id and create
no database.
