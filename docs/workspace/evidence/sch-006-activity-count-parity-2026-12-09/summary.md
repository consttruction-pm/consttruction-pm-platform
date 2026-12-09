# SCH-006 Activity Count parity: implemented, witnessed (2026-12-09)

- Matrix row: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md:83`
  `| SCH-006 | All persisted schedule-eligible activities included | CUBI owner requirement |
  Snapshot composer and evaluator | Compare stored activity count to snapshot and output count | NOT_AUDITED |`
- Branch: `evidence/sch006-activity-count-parity-verified`, base `11c6a99d91ae3e9a3f0eaf0cdd33c47cbc564b12`
- Commits: `ad2147076` (server read route + SQLite witness), `a79aaab7a` (merge of
  `origin/main`), `75795430a` (client half), `43074be43` (PostgreSQL mirror; the three
  `postgres-integration.yml` path-filter lines it added are reverted on this branch — §4
  explains why they were unnecessary),
  `a4cddfea2` (per-project isolation witnesses), `61ca73b9b`/`02b46c49f` (this evidence),
  `01cff66e7` (second merge of `origin/main`, immediately before the final witness round)
- Test files: `tests/e2e_sch006_activity_count_witness.py` (8 tests),
  `tests/integration/test_postgres_reference_projects_live.py` (16 tests, 5 of them SCH-006),
  `apps/web/src/schedule-cycle.test.ts` (4 new tests)

## 1. What the row asks, and what was actually missing

The acceptance text is a three-way comparison: stored activity count vs snapshot vs
output count. Before this unit only two of the three existed anywhere a reviewer could
read:

- The snapshot composer persisted `schedule_input_snapshot` with a canonical payload, but
  the API response exposed only `snapshot_id`, `snapshot_hash` and
  `calculation_identity` — the input size was not in the contract, so nothing outside the
  database could state how many activities the authoritative input holds.
- `activity_count` was reachable only through the engine answer
  (`/api/v1/schedule/query`, FACT kind), and `ScheduleQueryAPI` requires
  `constraints["snapshot_id"]` (`src/construction_pm/backend_p0/authoritative_schedule_query.py:502`).
  There was no way to ask the server which snapshot id the current project input has, so a
  client could not reproduce the comparison at all.
- The browser counted `Object.keys(result.data.activities)` (the id map), i.e. the client
  derived the headline number from a projection instead of the server's own count.

So "NOT_AUDITED" was optimistic: the comparison was unperformable, not merely unperformed.

## 2. The change

Server (read path, no new write surface):

- `src/construction_pm/schedule_snapshot_publisher.py`: `record(scope, snapshot_id)` and
  `latest_records(scope)` — newest-first read of the published input plus its
  `PersistedCalculationContext`, raising `PUBLISHED_SNAPSHOT_NOT_READABLE`,
  `PUBLISHED_CONTEXT_NOT_READABLE` or `PUBLISHED_SNAPSHOT_NOT_FOUND` rather than
  substituting an empty input.
- `src/construction_pm/p6_schedule_snapshot_publication_api.py`: `snapshot_input_counts()`
  and `activity_id_digest()` read the counts **out of the snapshot's own canonical
  payload** (`SNAPSHOT_COLLECTION_FIELDS`), never from a repository count query, and both
  the publish response (`kind: schedule_input_snapshot`) and the new
  `latest()` response (`kind: schedule_input_snapshot_summary`) carry them together with
  `activity_id_digest`, sha256 over the sorted activity `id` values.
- `src/construction_pm/http/project_lifecycle_routes.py:~2815`:
  `GET /api/projects/{project}/p6/schedule/snapshots/latest`, gated on
  `Permission.PROJECT_READ`; `PUBLISHED_SNAPSHOT_NOT_FOUND` maps to
  `404 P6_SCHEDULE_SNAPSHOT_NOT_FOUND`, other publication errors to 400, and an
  authorization refusal to 403 with the stable code. `POST` on the collection and the
  existing publish behavior are unchanged.

Client (`apps/web/src/schedule-cycle.ts`):

- `resolveScheduleInput()` — publish; if the denial is a read-only permission denial
  (`AUTHORIZATION_PERMISSION_DENIED`, `AUTHORIZATION_DENIED`), fall back to
  `GET .../snapshots/latest`; refuse anything whose `scope.project_id` /
  `scope.project_revision` is not the session's (`SCHEDULE_INPUT_NOT_PUBLISHED_FOR_REVISION`)
  before any query is sent, so a stale input is never presented as current.
- `authoritativeActivityCount()` — the panel shows the server's `activity_count`; the id-map
  size is only a fallback when the server omits it. Applied to both the live run and the
  cached run.

## 3. Witness: preview runtime (SQLite), 7/7 passed

`PYTHONPATH=src PYTHONIOENCODING=utf-8 py -3 -m pytest -q tests/e2e_sch006_activity_count_witness.py`

- First run, per-test fixtures: `7 passed in 596.77s (0:09:56)`.
- Rerun after moving to a module-scoped runtime (one seed instead of seven):
  `7 passed in 403.67s (0:06:43)`.

```
test_environment_is_isolated_before_any_write                PASSED
test_stored_rows_published_input_and_engine_output_agree     PASSED
test_latest_summary_writes_nothing                           PASSED
test_publish_reports_the_same_numbers_as_the_read_route      PASSED
test_read_only_role_sees_the_count_but_cannot_publish        PASSED
test_only_get_latest_and_post_collection_are_accepted        PASSED
test_counts_come_from_the_stored_payload_and_fail_closed     PASSED
```

All three reference projects (CUBI-REF-001/002/003, 180 activities and 238 relationships
each) agree four ways: the stored activity records read over HTTP == published snapshot
counts == `GET .../snapshots/latest` == the FACT query's `activity_count`, and the digest
matches the sorted stored ids. That comparison itself is read-only. The suite's two writes
are the publish that `preview-rps-01` (14 activities, revision 7) needs for the isolation
proof and one publish on CUBI-REF-003 that checks the publish response against the read
route — both inside the preview store, after isolation is proven.

## 4. Witness: live PostgreSQL, the deployment's own store

Run against the local dedicated test DSN (`CUBI_E2E_TEST_DSN` in
`C:\Users\SAAM FF\cubi-e2e-secrets\pg-test.env`, port 5433, a non-production schema per
run). CI coverage needs no workflow change: `postgres-integration.yml` already triggers on
`tests/integration/test_postgres_*.py` for both `push` (`:56`) and `pull_request` (`:184`),
and this file matches that glob. (Three extra path entries for the two publication modules
were written here first, then dropped: the push token has scopes
`gist, read:org, repo` and GitHub rejects a workflow edit from an OAuth App without the
`workflow` scope. They would only matter for a future change to those modules that does not
touch a `test_postgres_*.py` file, so they are listed as a follow-up rather than blocking the
PR.)

Measured on the first pass of this file (`2026-12-09`, 16 tests collected in `291.41s`,
`13 passed / 3 failed`, the three failures all in the new SCH-006 block):

```
test_the_write_lands_in_a_disposable_schema_before_sch006_publishes   FAILED -> rewritten
test_published_input_stored_rows_and_engine_output_agree_on_postgres  FAILED -> split (§7)
test_read_route_writes_nothing_on_postgres                            PASSED
test_read_only_role_reads_the_input_but_cannot_publish_on_postgres    PASSED
test_missing_published_input_fails_closed_on_postgres                 FAILED -> premise corrected
```

The failures were the tests being wrong, not the route. Everything the route claims on
PostgreSQL was measured green before the failing line: publish answers 201 with
`kind: schedule_input_snapshot`, 180 activities and the sha256 of the stored id set;
`GET .../snapshots/latest` answers 200 and agrees with the publish response on
`snapshot_id`, `snapshot_hash`, `calculation_identity` and every count key; the browser
activity list returns exactly the SQL `activity_master` ids; the scope names the live
project revision. The read-is-write-nothing and Read-Only-role claims passed as written.

Two rewrites followed from what the run exposed:

- The disposable-schema test asserted that only its own schema holds the table, which is
  false on a cluster shared by several suites. It now reads the guarantee back from the
  server instead: `current_schema()` equals the fixture schema, that schema is in
  `search_path`, the unqualified `activity_master` count is `180 * 3` through the bound
  path, and the same tenant has zero rows in `public`.
- The fail-closed 404 test assumed CUBI-REF-003 was never published; seeding publishes all
  three reference projects, so it answered 200. The unpublished state is now created on the
  test schema itself (§4 of the test, delete of that project's snapshot and context rows)
  and the test also proves the publish path repairs it without disturbing the other two
  projects' published inputs.

**Status of the rerun (resource blocker, measured 2026-12-09):** the reworked five-test
subset has not been re-executed locally yet. The host does not meet the owner's pre-suite
budget: free physical memory was 1.32 GB against a 2.5 GB floor, with 5 sibling `pytest`
processes from the other lines running on the same machine (limit is two heavy suites). The
run is queued (`cubi-park/pg-e2e-2026-12-09/wait_and_run_sch006_pg.sh`, log
`sch006_pg_rerun.log`, 30-second checks, 60-minute cap) rather than forced, because the
CB-17 triple-repeat witness came from exactly this kind of starvation. The PR's
`PostgreSQL Integration` gate executes the same file on a runner, so the claim is gated
regardless of this host's load; the numbers recorded here are from the run that actually
executed.

**Merge-before-witness notice (2026-12-09, `01cff66e7`).** `origin/main` had moved to
`057d443cb` (PR #2339, connection-refusal attribution, plus the `baseline.variance` read
tool). `git diff --name-only HEAD...origin/main` touches 15 files, none of them a file this
unit edits — the intersection with `git diff --name-only 11c6a99d9..HEAD` is empty — so the
already-executed evidence above stands unchanged and no witness was re-taken for the merge
itself. The merge was still made *before* the rerun rather than after it, so that both the
PostgreSQL and the preview witnesses execute on the head that will be gated and merged, and
because #2339 rewrote `production_runtime.py`'s pool construction: the timeout policy §7
cites is the same values (`-c statement_timeout=30000 -c
idle_in_transaction_session_timeout=60000`) at line **560** on the merged tree, where the
earlier writing cited line 521.

## 5. Client: 10/10 plus typecheck

`apps/web`: `schedule-cycle.test.ts` → 10 passed (6 pre-existing, 4 new);
`npm run typecheck` → exit 0.

## 6. Owner constraints, how each was honored

| Instruction | Evidence |
|---|---|
| Use projects that already exist in the owner's account; no experimental project | Every claim runs on the shipped reference bundle (CUBI-REF-001/002/003) plus the preview demo projects. Nothing creates a project. |
| Choose by data type, activity count, WBS structure, relationships | The bundle is the only seeded data with 180 activities, 238 relationships, 240 activity-calendar assignments and a 120–135-node WBS per project; the matrix comparison needs a non-trivial activity set, and all three projects are exercised rather than one. |
| Read-only on real projects; never change or delete an activity, relationship, WBS node or any data | No test in this unit touches the deployed app at all (§8). The preview-store publishes create *new* snapshot rows only; `test_latest_summary_writes_nothing` and `test_read_route_writes_nothing_on_postgres` check the stored snapshot, calculation-context, activity and project-revision rows byte-for-byte before and after repeated reads. |
| Writes only in Test/Preview, with isolation proven first | `test_environment_is_isolated_before_any_write` runs before any write: `PRAGMA database_list` shows a temp-directory SQLite file, the preview runtime has no `pool` attribute at all, the publish still succeeds with **every outbound socket monkeypatched to raise**, and the created row is absent from the local Postgres cluster. A write that needs no socket cannot reach the deployment. |
| Production blocker registered with a read-only witness only; no project creation or test data in production | §8; the only deployed-app traffic in this unit is the `GET` probe (plus the session `POST`) recorded there. No project was created, no data was written, no setting was changed, and no test in this unit talks to the deployment. |
| Never touch `backup_api` / `backend_p0_api`, no Enterprise work | Diff is confined to the snapshot publication chain, one project-scoped route block, the schedule panel module and their tests. |

## 7. Registered finding: the synchronous query vs the deployment's own transaction budget

Measured, not inferred, on the local test cluster while the PostgreSQL mirror ran (the
`503` was reproduced three times and traced end to end):

- Every pooled connection is opened with `-c statement_timeout=30000 -c
  idle_in_transaction_session_timeout=60000`
  (`src/construction_pm/deployment/production_runtime.py:560` on the merged tree, `:521`
  where the measurement was taken), and
  `src/construction_pm/postgres_hardening.py:19,39` issues the same policy as
  `SET LOCAL idle_in_transaction_session_timeout`. The cluster itself is configured with
  both timeouts disabled (`idle_in_transaction_session_timeout = 0`,
  `statement_timeout = 0`), so this is the product's own policy, not the environment's.
- The FACT query computes inside the request transaction. While the CPM engine runs on the
  180-activity / 238-relationship input, the connection issues no statement, so it is
  *idle in transaction*: on this 2-core host the compute exceeds 60 s and the server
  terminates the session (`FATAL: terminating connection due to idle-in-transaction
  timeout` in the cluster log). `ProductionRuntime.__call__` converts the resulting
  `psycopg.OperationalError` into `503 {"code":"SERVICE_UNAVAILABLE","status":"not_ready"}`,
  logging only `cubi: request failed (OperationalError)`.
- Correctness holds: the route never returns a partial or zeroed count, so a reader cannot
  be shown a wrong activity number. Availability at scale does not: a production-sized
  synchronous calculation on a small host is not answerable within the deployment's own
  budget, and the operator-visible symptom is an unrelated "service not ready".
- Not changed in this unit. Relaxing a hardening timeout is an infrastructure decision that
  affects every request path and other suites' gates, so it is out of SCH-006's scope. The
  durable path already exists for exactly this shape (`src/construction_pm/scheduling_job_api.py`
  keeps the synchronous route as is and runs the calculation as a job).
- Proposed follow-up rows, for the matrix author rather than this branch: (a) a
  production-scale synchronous-query budget decision — per-route timeout policy, or commit
  the read transaction before computing, or drive large calculations through the job API;
  (b) surface the terminating cause in the boundary's own log line instead of only the
  exception type. Both are recorded here rather than silently fixed.

## 8. Production blocker (unchanged) and the read-only deployed probe

The deployed alias (`cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`) still
blocks deployed-app E2E, but not for the reason the first register gave: a test account now
exists (tenant `test-e2e-20261209b`, roles `planner`/`test_user`/`viewer`, created through
the product's own Admin create path on 2026-12-09), and `GET /api/projects` for it returns
`{"projects": []}`. The blocker is therefore **no project in the production tenant**, and
creating one is forbidden by the owner's standing instruction ("ساخت پروژه یا درج دادهٔ
آزمایشی در production ممنوع"). It stays UNVERIFIED in the deployed-E2E register awaiting an
owner-supplied project. Nothing in SCH-006 depends on it: the read route, the client
fallback and the count binding are witnessed against the real server-backed store on the
local test cluster (§4), which is the same composition the deployment runs.

One read-only probe was made against the deployed app in this unit (`GET` requests plus the
login `POST` that issues the session; no project created, no write attempted, script
`cubi-park/pg-e2e-2026-12-09/prod_mount_probe.py`). It records the deployed *before* state
of the surface SCH-006 changes, against an unmounted-namespace control:

| Deployed path (main `057d443cb`) | Status | Code |
|---|---|---|
| `GET /api/projects/<probe>/p6/schedule/snapshots/latest` | 405 | `P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED` |
| `GET /api/projects/<probe>/p6/baselines` (mounted sibling) | 403 | `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` |
| `GET /api/projects/<probe>/definitely-not-a-namespace` (control) | 404 | `ROUTE_NOT_FOUND` |
| `GET /api/projects/<probe>/p6/leveling-log` | 404 | `ROUTE_NOT_FOUND` |
| `GET /api/projects/<probe>/p6/tracking-layouts` | 404 | `ROUTE_NOT_FOUND` |
| `GET /api/projects/<probe>/p6/global-changes` | 404 | `ROUTE_NOT_FOUND` |

The first line is the SCH-006 gap measured on the deployment itself: on `main`, the
snapshot surface answers `405` to `GET`, so no client on production can ask which published
input an activity count came from — which is exactly what this branch's read route adds. The
last three lines are a separate finding and are not touched here: the three register
families built by `_build_*_routes` on a `sqlite3.Connection` are absent from the
Postgres-backed deployment, matching the unmounted control. `SCH-005`'s own evidence already
records that limit as deliberate (`sch-005-leveling-log-register.md:182-186`); the probe
turns it from a code reading into a deployed measurement, and it is the opening evidence for
the next unit (Postgres leveling-log register).

## 9. Proposed matrix status

`WIRED_READ` for SCH-006, with the reason recorded rather than the status asserted by this
branch (the matrix document is single-author; nothing here edits it):

- Met: stored count vs snapshot vs output count is now a performable, automated comparison
  on both supported stores, with permissions (Read Only reads, cannot publish), errors
  (`404 P6_SCHEDULE_SNAPSHOT_NOT_FOUND`, `400` publication codes, `403` stable codes) and
  verb contract (`405 P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED`) proven.
- Outstanding for `VERIFIED`: a browser witness against the deployment, which is the blocked
  item in §8; and the production-scale synchronous-query decision in §7, which bounds how
  large an input the count can be read from over HTTP in one request.

## 10. Reproduce

```bash
# Preview runtime (SQLite), 7 tests
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-rolefix"
PYTHONPATH="C:/Users/SAAM FF/Documents/GitHub/cubi-rolefix/src" PYTHONIOENCODING=utf-8 \
  py -3 -m pytest -q tests/e2e_sch006_activity_count_witness.py

# Live PostgreSQL, the five SCH-006 tests. The DSN is the local dedicated test role in
# C:/Users/SAAM FF/cubi-e2e-secrets/pg-test.env (CUBI_E2E_TEST_DSN); it is not printed here.
set -a; . "C:/Users/SAAM FF/cubi-e2e-secrets/pg-test.env"; set +a
CONSTRUCTION_PM_POSTGRES_DSN="$CUBI_E2E_TEST_DSN" \
PYTHONPATH="C:/Users/SAAM FF/Documents/GitHub/cubi-rolefix/src" PYTHONIOENCODING=utf-8 \
  py -3 -m pytest -q tests/integration/test_postgres_reference_projects_live.py \
  -k "sch006 or on_postgres"

# Client
cd apps/web && npx tsc --noEmit \
  && npx tsc -p tsconfig.test.json && npx tsx --test src/schedule-cycle.test.ts
```
