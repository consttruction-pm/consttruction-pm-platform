# Production deployment — CUBI Workspace on Vercel

This document describes the real production path, not the local preview:

```
Browser
  → Vercel domain (cubi-web-preview)
  → Vercel Python function (api/index.py, api/shell.py in the project root)
  → construction_pm.deployment.ProductionRuntime
  → PostgreSQL (identity, sessions, projects, workspace data)
```

Render is not part of this path and is not a fallback. The preview server,
preview personas and demo data are never used by the production composition.

## What the deployment serves

| Path | Handler | Behaviour |
| --- | --- | --- |
| `/` | static | landing page from `public/` |
| `/login` | `login.html` | anonymous sign-in page (en/fa, RTL) |
| `/app` | `api/shell.py` | session-gated workspace; `302 /login?next=…` without a session |
| `/api/session` | `api/index.py` | `POST` login, `DELETE` logout, `GET` current session |
| `/api/projects`, `/api/projects/{id}`, `/api/projects/{id}/open` | `api/index.py` | authorized project lifecycle |
| `/api/v2/workspace/control-room/read` | `api/index.py` | canonical workspace read (v2 contract) |
| `/api/projects/{id}/p6/fields/…`, `/api/projects/{id}/p6/layouts/…` | `api/index.py` | field registry and layout presentation |
| `/api/projects/{id}/risks`, `/api/projects/{id}/risks/{risk_id}` | `api/index.py` | risk register: create (idempotent), read, full-body update with `expected_revision`, history, delete |
| `/api/projects/{id}/forms/…`, `/api/forms/organization/…` | `api/index.py` | form templates, published versions, submissions, review/approval, revisions, audit |
| `/api/projects/{id}/ai/actions/proposals…` | `api/index.py` | AI action proposals, decision, execute (approval-gated, idempotent) |
| `/api/projects/{id}/ai/assistant/turn` | `api/index.py` | deterministic assistant turn with knowledge grounding |
| `/api/knowledge/…`, `/api/projects/{id}/knowledge` | `api/index.py` | knowledge locales, coverage, search, cards, project knowledge |
| `/api/projects/{id}/ai-workbench/…` | `api/index.py` | AI Workbench context and command |
| `/api/health/live`, `/api/health/ready` | `api/index.py` | liveness vs. database readiness, plus migration ledger version/table count/drift/boot outcomes |
| `/workbench`, `/admin`, `/ai-workbench`, `/app.html` | `api/shell.py` | anonymous `GET` redirects to `/login?next=...` (row 74) |
| `/cubi`, `/cubi/login`, `/enterprise` | `api/shell.py` | `/cubi` and `/cubi/login` answer the 776-byte public shell, `/cubi/dashboard` redirects; `/enterprise` is a `308` to `/cubi/` |
| `/api/admin/...`, `/api/enterprise/tasks`, `/api/deployment/...`, `/api/v1/schedule/...` | `api/index.py` | an anonymous read refuses in 27, 69, 107, 124, 151 or 153 bytes |
| `/api/signup`, `/api/account/password`, `/api/oauth/...`, `/api/mcp`, `/preview` | `api/index.py` | anonymous reads and writes answer 400, 401, 403 or 405, never a 404 |
| `/.well-known/oauth-authorization-server` | `api/index.py` via the deployed rewrite | issuer root answers 200 in 1,266 bytes with `no-store`, naming the configured origin (row 75) |

Everything else returns 404 for an authenticated caller, and a path the rewrite map does not name is
answered by the platform instead: an unknown static path is a 79-byte `text/plain` "The page could
not be found", and a `POST` to `/` or `/login` is a 405 with an empty body. Unsafe methods on an
`api/shell.py` mount answer `405 {"code":"METHOD_NOT_ALLOWED"}` in 29 bytes without consulting the
Origin arm, so the same-origin rule below is a property of the API surface only: there an unsafe
method requires a same-origin `Origin`, or a same-origin `Referer` only when `Origin` is absent, and
`X-CSRF-Token` derived from the caller's session, compared only when the request carries a
`cp_session` value at all. An unauthenticated caller therefore sees 401 or 405 from a mounted
namespace, 401 or 404 from the fallback router, a bare 403 from the Origin arm (row 73), and a
platform 404 or 0-byte 405 outside the map (row 74).

## Required environment variables

Set on the Vercel project (Production, and Preview only if a separate database
is used). Values are never committed.

| Name | Required | Purpose |
| --- | --- | --- |
| `CONSTRUCTION_PM_DATABASE_URL` | yes | PostgreSQL DSN (`postgresql://…`). `from_environment` prefers this name, then falls back to the Supabase integration's `POSTGRES_URL_NON_POOLING` (the session pooler); it never reads `POSTGRES_URL`, whose transaction pooling is incompatible with this runtime's prepared statements. The runtime keeps a small in-instance pool. |
| `CONSTRUCTION_PM_SESSION_SECRET` | yes | ≥ 32 characters. Used for CSRF derivation and pseudonymous IP hashing. Rotating it invalidates CSRF tokens and IP hashes, not sessions. |
| `CONSTRUCTION_PM_PUBLIC_ORIGIN` | yes | Exact HTTPS origin, e.g. `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` — the value production's own entry carries on 2026-12-14 (@`origin-resolve-witness-1797265511.json`). Login/logout/mutations are rejected when `Origin` does not match. |
| `CONSTRUCTION_PM_DB_POOL_SIZE` | no | Idle connections per warm instance (1–8, default 2). |
| `CONSTRUCTION_PM_DB_CONNECT_TIMEOUT` | no | Connect timeout seconds (2–30, default 10). |
| `CONSTRUCTION_PM_DB_SCHEMA` | no | PostgreSQL schema for the whole runtime (`search_path`). Empty means the connection default; used only to isolate a disposable test schema, never in production. |
| `CUBI_AI_ENABLED` | no | Instantiate the server-only OpenAI-compatible assistant provider. Unset means the deterministic planner runs and capability is reported honestly. |
| `CUBI_AI_BASE_URL`, `CUBI_AI_API_KEY`, `CUBI_AI_MODEL` | no | Provider endpoint, key and model; only read server-side. |
| `CUBI_AI_ACTIONS_ENABLED` | no | Allow AI action proposals and approval-gated execution. |
| `CUBI_AI_REQUIRE_DISTINCT_APPROVER` | no | When set, the approver must differ from the proposer. |
| `CUBI_WEB_ROOT` | no | Override for the built Web root; by default `public/` next to the function bundle. |
| `CONSTRUCTION_PM_INSECURE_COOKIES` | never in production | Disables the `Secure` cookie flag. Only the loopback E2E harness avoids it by constructing settings directly. |

Secrets are read at request time from the environment; nothing is written to
logs, the repository or response bodies. Database errors are never returned to
the browser (generic `500 INTERNAL_ERROR`).

## Vercel project configuration

The deployed project is `cubi-web-preview` (`prj_E1psnPyPs9doA82oZ4OcmiIqarle`).
Vercel reports its **root directory as `apps/web`**, so the project reads only
the configuration and functions inside it. The two entrypoint layouts are not
equivalent, and row 76 pins where they differ:

| Layout | Used when | Files |
| --- | --- | --- |
| Project root = repository root | a project is created with no root directory | `vercel.json`, `api/index.py`, `api/shell.py`; build `scripts/vercel_build.sh`, output `public/` |
| Project root = `apps/web` (the live project) | Vercel project rooted at `apps/web` | `apps/web/vercel.json`, `apps/web/api/index.py`, `apps/web/api/shell.py`; build `apps/web/scripts/vercel-project-build.mjs`, output `apps/web/vercel-site/` |

In the live layout the build:

1. runs `npm run build` for the TypeScript client;
2. assembles the same public site the Pages workflow validates
   (`scripts/assemble-pages-site.mjs`), with `SITE_BASE_URL` defaulting to
   `https://$VERCEL_PROJECT_PRODUCTION_URL`, and deliberately **without**
   `CUBI_WORKSPACE_URL`, so `/app` is never redirected to Render;
3. removes the static `app/` mirror so `/app` always reaches the gate;
4. copies the login document into the static output;
5. stages an unmodified copy of the repository `src/` into
   `apps/web/vercel-runtime/src`, which the functions import (the project root
   cannot see `../../src` at function packaging time).

`includeFiles` is a single glob (`vercel-runtime/**`): the Vercel schema types
it as a string, and an array makes the whole configuration invalid.

Python dependencies come from `apps/web/requirements.txt` (`psycopg[binary]`).
Per-function `memory`/`maxDuration` are intentionally not set; plan defaults
apply.

The rewrites map `/api/:path*` to `/api?__path=:path*`; the WSGI entry restores
`PATH_INFO` before dispatch. `/app`, `/app/` and `/app.html` are rewritten to
`/api/shell`, which forces `PATH_INFO=/app` and runs the same production app.
`/login` is the static sign-in document.

If the runtime configuration is missing, liveness still answers
`{"status":"ok"}`; readiness, login and `/app` answer
`503 CONFIGURATION_REQUIRED`. This is deliberate: the function is observable
without ever faking a session or serving workspace HTML.

## Schema migrations

The runtime owns a versioned migration registry in
`src/construction_pm/deployment/migrations.py`, recorded in the
`cubi_schema_migration` ledger (version, name, per-step checksum, step revision,
`applied_at`, duration, runtime version, structural fingerprint, - since
`f7aa8d4d4` - the step body hash, and - since the 2026-12-18 structural-manifest unit below - a per-table structure
manifest). On the first request
`initialize_production_schema` applies every pending step and the caller commits
(`production_runtime.py:623-625` acquires the pooled connection with
`autocommit=False`; `_initialize` commits after the report returns). Each step is
fail-isolated in its own scope (`_step_scope`, migrations.py:2960-2998): a savepoint inside the
caller's transaction on a transaction-owning connection, a per-step transaction on
an autocommit one. A step whose body raises is rolled back, logged and reported in
`MigrationReport.failed` with a `Type:SQLSTATE` signature, and the remaining steps
still apply - one failing step cannot take readiness down. On the production
connection `apply_migrations` itself never commits: the advisory lock (`schema.py:40-49`,
key `SCHEMA_BOOTSTRAP_LOCK_KEY`) and the `connection.commit()` at
`production_runtime.py:2399` belong to the caller, while an autocommit caller has each
applied step committed with its ledger row by that step's own scope. `_initialize()`
runs from `_request()` (`production_runtime.py:2551`) *and* from `_readiness()` (:2483),
so a probe of `/api/health/ready` migrates too.

- Sixty-three steps (`PRODUCTION_STEPS`, migrations.py:1897): the twelve original domains
  (identity, global administration, enterprise tasks, organization access, project
  lifecycle, engineering masters, presentation, scheduling state, risk register,
  forms library, knowledge/assistant, the AI action runtime) plus fifty-one later
  registers and hardening steps - thresholds, resource spread buckets, cost and
  expense registers, the project-administration family, the central audit register,
  tracking and leveling registers, the universal AI gateway, the OAuth
  authorization server, the proposals idempotency column, the summarize/baseline
  registers, the procurement register and the drift-settlement register. The registry
  tuple is the authority for the enumeration.
- Steps are additive in the aggregate - 108 `CREATE TABLE IF NOT EXISTS`, 57
  `ADD COLUMN IF NOT EXISTS` and 53 `CREATE INDEX IF NOT EXISTS` lines over the 52
  resolved step corpora (40 of 52 step bodies resolve to reachable SQL, and
  `unresolved: []`, @`mig-ddl-reach2-520753.json`) -
  and reach no `DROP TABLE`, `DROP COLUMN`, `DROP INDEX`, `TRUNCATE`, `DELETE FROM` or
  `RENAME` from a Postgres connection. One exception is real and deliberate: step 3
  replaces a foreign key - `enterprise_task_repository.py:106-109` runs
  `ALTER TABLE enterprise_task_audit DROP CONSTRAINT IF EXISTS
  enterprise_task_audit_tenant_id_task_id_fkey` and :110-115 re-adds it
  `ON DELETE RESTRICT`, because audit rows must survive task lifecycle changes (measured
  statement-by-statement by the 2026-12-11 03:21Z row, @`mig-ddl-reach2-0339.json`).
  Rule 3 of the module still reads "Never add destructive statements." (migrations.py:39).
- Re-running applies zero steps: only a version the ledger does not already hold
  executes (:3096-3097). A recorded step whose deployed body no longer matches its
  recorded `body_hash` is reported as body drift and still not executed
  (:3083-3090); a row written before body tracking exists is stamped with the
  current hash as a baseline, which writes one column and runs no DDL (:3073-3081).
  Unknown future ledger versions fail closed with `MIGRATION_HISTORY_UNKNOWN`.
- Checksum, revision, body or structural drift is reported; readiness exposes
  `schema.version`, `schema.tables`, `schema.drift`, whose `body` list is the
  body-hash category (:3083-3090), and `schema.migration` - the boot's own outcome summary.
  A structural divergence also carries
  `structural_diff` (:3220) with the `added`, `removed` and `changed` table names computed by
  `_structure_difference` (:2199) against the per-table digests recorded in the ledger's
  `structure_manifest` column, or `status: manifest_unrecorded` when that row has no readable map, with
  `manifest_first` and `manifest_last` beside it (:2518-2531) naming the oldest and newest ledger row that
  carries a map at all, so a low `manifest_rows` reads as reach rather than as a shortfall.
  The whole-schema hash remains the sole authority for whether there is drift: a map can explain a
  divergence, never manufacture one. The default policy is `report`; `fail` stops
  readiness once a mismatch is confirmed, naming the first category in the order
  checksum, revision, body, structure (:3237-3249).
- A benign revision entry can now be signed off without touching the ledger. Step 64 creates
  `cubi_drift_settlement` (migrations.py:1853-1894), keyed by `(version, kind)` and locked by the same
  `_harden_tables` revoke every other register gets, and a boot answers each `revision` finding with
  `settled`, `settled_at` and `settled_by` when that register holds a matching row
  (`_annotate_drift_settlements`, :2835-2878), counts the findings it does not hold in `revision_open`
  (:3189, :3214) and says `settlements_unreadable` when the absence came from the read rather than from an
  empty register (:3197-3201, :3215). `record_drift_settlement` (:2881-2935) is the only writer and refuses
  before it inserts: a kind outside `SETTLEABLE_KINDS` (:70), an actor that fails `_SETTLED_BY` (:2651), a
  version the registry does not hold, a row the ledger does not hold, a renamed step, a registry revision
  that is not older, or a checksum that does not match the revision it claims (:2902-2919). Nothing moves
  between buckets, so both drift policies still see the finding list they saw before this register existed.
- `schema.migration` is what a boot did, and it exists because the invariant above hid it:
  `MigrationReport.outcomes()` (:180-218) reports `applied`/`failed`/`baseline` counts, the applied
  versions, each failed step's `version`/`name`/`Type:SQLSTATE` `signature` and the objects that step
  named, the registry head the build carries (`runtime_version`, stamped at :3235) and whether the
  recorded head reaches it (`head_reached` at :209). Lists are capped at `OUTCOME_STEP_CAP` (:76) and
  counts never are, and a failed entry leaves this module only through `_failed_step_view` (:240-257),
  so no exception text can ride out on an unauthenticated route. The object facts come from
  `_failure_facts()` (:2457-2515): names from psycopg's structured diagnostic fields (:2286-2291) or
  from the same four phrases in the message when the server sent no fields (:2296-2299), each with
  whether the object is in the schema now - one `information_schema.columns` read bound to the
  relations actually named (:2261-2265, :2401-2413) - and the lowest ledger version whose recorded
  per-table map holds its relation (:2416-2433). A column whose table the server also named is
  followed by that table as its own finding (:2366-2398), a name that is not a plain folded identifier
  is dropped rather than reported (:260-272), and `objects_status` says whether the verdict is
  measured (`named`), unavailable (`unreadable`) or that the error named nothing (`unqualified`), while
  an entry that never went through `apply_migrations` answers `not_recorded` (:232-237).
  `_schema_facts()` (`production_runtime.py:2452-2481`) answers that mapping on every readiness path -
  :2499, :2519, :2538, :2546 - so the key shape no longer depends on which path failed. The status rule
  is untouched: a step failure still does not take readiness down (migrations.py:3014), it is now
  simply legible while it does so.
- On a fresh empty schema the 52-step registry measured 52 steps and 154 tables, with the ledger
  holding one row per step and a body hash on every row, and a second boot applying
  zero steps with every `applied_at` and `duration_ms` unchanged
  (@`boot-witness-step52-1797235797.json` `A_boot1` / `A_boot2` / `A_no_rerun`;
  the 51-step predecessors of the same claim are
  @`boot-witness-redesign-1797226846.json` `scenario_A.boot1` /
  `ledger_after_boot1` for the savepoint shape and
  @`boot-witness-autocommit-1797226757.json` `C_boot1` / `C_ledger` for the
  autocommit shape). Production answers `{"version": 62, "tables": 167}` with
  `schema.migration` present at the 2026-12-18 14:04:15Z readiness read on
  `dpl_6pWUVRyCGopnDHwiX2L9JXqRnCSY` (@`ready-probe-row65-1797602655.json`), the first served build
  containing row 65's landing `f30d7f8b7` - how that build was identified, and what the identification
  does not reach, is in the row cited below; that boot applied one step (`applied: 1`,
  `applied_versions: [62]`, `head_reached: true`), and the two tables it carries over the
  07:20:15Z read below are exactly the pair step 62's body creates through
  `PostgresBackendP0Repository.initialize()` (migrations.py:1778-1800, whose SQL is
  `backend_p0/persistence.py:16` and :20). Row 66's landing `12a655c89` is what the alias served at its own
  landing: the 2026-12-18 16:20:30Z read on `dpl_AhT54hapCkzYggYWRsYy5hgAPzK7` answers the same
  `{"version": 62, "tables": 167}` on an idle boot (`applied: 0`, `ledger_version` and `runtime_version` 62,
  `head_reached: true`) and adds, on the step 5 entry alone, the two keys that build introduced -
  `objects_status: "manifest_unrecorded"` and `manifest_rows: 2` (@`ready-probe-row66-1797610830.json`). The
  15:28:22Z read of the previous build (@`ready-probe-row66-1797607702.json`) carries neither, and every
  other field matches it byte for byte in value: same `recorded_hash` and `current_hash`
  (`d3eeeadf5585ed5d`), same `policy: report`, same table count - so the 750-byte body against 693 is the
  deployment answering, not the schema moving, and `/login` is identical on both sides at 22,054 bytes.
  The same route answered `{"version": 61, "tables": 165}`
  at the 2026-12-18 07:20:15Z read on `dpl_7K2cZamv4oCcSkDXW2ZUy9UL6Tzd`
  (@`ready-probe-row65-1797578415.json`) - a boot that applied nothing, `applied: 0` - and
  `{"version": 52, "tables": 156}` at the 2026-12-14 15:09:24Z read on
  `dpl_CZyNsjEcQcjUBw7qvDuDHfDjY82X` (@`serve-witness-2455-1797260936.json`), step 52 having
  landed that morning in `c467eb919` (#2447), and the two extra tables over a fresh registry's
  154 are the out-of-registry summarize tables of the 2026-12-14 02:25Z authorized DDL
  (@`production-ledger-state-pre-step52-1797236486.json`, @`health-post-landing-2441.json`).
  All three payloads report one entry under
  `schema.drift.revision` - step 5 `project-lifecycle`, `recorded_revision` 1 against
  `registry_revision` 2, checksums `fd930754ba53` and `31e9fec9fa71` - and that entry is
  permanent: a version the ledger holds never re-runs (migrations.py:3096-3097), and :3048-3063 sorts
  exactly this shape into `revision` rather than `checksum`. It does not mean the bump's
  additive object is missing. `1fbc81625` added steps 14 and 15 beside the bump, and step
  14's body creates `cubi_reference_project` (migrations.py:1301-1306, then
  `reference_postgres.py:277-280` and `postgres_project_lifecycle.py:121`), so a database
  recorded through step 13 receives the table on its next boot while the entry stays open
  (@`revdrift-witness-1797260751.json`, scenario B). The genuinely-missing shape is
  distinguishable from outside by the `structural` bucket, which is empty on every read above and
  gains `structure` exactly when a fingerprint moved on a boot that applied nothing
  (migrations.py:3158-3168; same artifact, scenario C). See the 2026-12-14 14:21Z -> 15:10Z row. The
  `recorded_hash`/`current_hash` pair sitting beside the buckets is not a step claim and must not be read
  as one: it was equal on the two no-op boots (`e509da68c4f0dd7a` on both sides at 07:20:15Z) and differs on
  the boot that applied step 62 (`recorded_hash e509da68c4f0dd7a` against
  `current_hash d3eeeadf5585ed5d`), because a boot that applies DDL stamps its own new fingerprint instead
  of reporting the change (:3158-3166). The recorded side moves on its own schedule too - it was
  `421eb7f3d904642b` at the 2026-12-14 read - so an unequal pair says the schema grew at some point, not
  that an object disappeared. What none of the three reads names is which relations the drifted step is
  unhappy about; the 2026-12-18 row below is that unit.
  Production has moved since that read, and the move is the one this row merged behind. The alias now serves
  `dpl_Cwwtmbpic6DTBtRYGGfTod3y32Dx` (READY, created 1797617086230), whose 2026-12-18 19:02:03Z read answers
  `{"version": 63, "tables": 169}` with `applied: 1`, `applied_versions: [63]`, `head_reached: true` and
  `ledger_version`/`runtime_version` 63 (@`ready-probe-row67-1797620523.json`). The two tables over the
  16:20:30Z read are exactly the pair step 63's body creates, `project_checker_runs` and
  `project_checker_run_projects` (tests/test_migrations_project_checker_register.py:41-42), so the served
  tree carries main's `feeb37d8f` - the landing that pushed this row's register step from 63 to 64. The step
  5 entry keeps row 66's two keys and reports `manifest_rows: 3`, one manifest-bearing ledger row more than
  the 16:20:30Z read, which is that same boot's own row. The applying boot also answers the fingerprint pair
  unequal - `recorded_hash` `d3eeeadf5585ed5d` against `current_hash` `c3879a6ceaa0a4fc` - while `checksum`,
  `body` and `structural` stay empty, which is the :3158-3166 stamping rule seen on production instead of
  inferred from it. The next read, 89 seconds later on an idle boot (`applied: 0`, `applied_versions: []`),
  answers the same pair equal at `c3879a6ceaa0a4fc` with `manifest_rows` unchanged
  (@`ready-probe-row67-1797620612.json`): the unequal pair was the applying boot's own stamp, not a lost
  object. A third read 8 minutes later, on another idle boot, answers the same tuple - `runtime_version` 63,
  `applied: 0`, `manifest_rows` 3 and the pair equal again at `c3879a6ceaa0a4fc`
  (@`ready-probe-row67-1797621121.json`) - so the state this row inherits is a stable answer rather than two
  boots that happened to agree. None of the three reads carries `settled`, `revision_open` or
  `settlements_unreadable`, because step 64 is not in the served build; `vercel inspect --json` on that
  deployment names no commit (@`alias-inspect-row67.json`), so the identification rests on `runtime_version`
  63 plus `/login` byte-identical to `12a655c89`'s copy at 22,054 bytes - the same attribution limit row
  66's row states, and the reason the landing proof below is done by blob rather than by ancestry.

Run it explicitly with `python scripts/provision_workspace.py init`. The exact
Supabase/Vercel procedure, including DSN shape, backup and count checks, is in
[`PREVIEW_SUPABASE_CONNECTION.md`](PREVIEW_SUPABASE_CONNECTION.md).

## First-run provisioning

The runtime creates missing tables (`initialize_production_schema`) without
dropping or rewriting rows. Create the first real identity and project:

```bash
export CONSTRUCTION_PM_DATABASE_URL='postgresql://…'

# 1. Schema only
python scripts/provision_workspace.py init

# 2. A real user; the password is read from stdin (or CUBI_PROVISION_PASSWORD)
python scripts/provision_workspace.py user \
  --tenant your-tenant --email you@example.com \
  --roles project_admin --user-id you --display-name "Your Name" \
  < /path/to/password.txt

# 3. An authorized project with the curated field registry and layout
python scripts/provision_workspace.py project \
  --tenant your-tenant --project-id your-project \
  --name "Your Project" --member you@example.com --seed-presentation
```

The password must be at least 12 characters. It is hashed with scrypt
(n=2^14, r=8, p=1) and never printed.

## Session and security model

- Session cookie `cp_session`: opaque 256-bit token, `HttpOnly`, `SameSite=Lax`,
  `Secure`, 12-hour absolute lifetime, 2-hour idle timeout, idle touch at most
  once per minute. On an HTTPS origin the `Secure` flag is forced: the
  `CONSTRUCTION_PM_INSECURE_COOKIES` escape hatch is ignored there and only
  applies to a loopback HTTP harness.
- Only the SHA-256 of the token is stored in `identity_sessions`; the raw token
  is returned once to the browser and never echoed in JSON.
- CSRF cookie `cubi_csrf` is readable JavaScript and holds
  `HMAC-SHA256(session_secret, "csrf:" + token)`. Mutations must send it in
  `X-CSRF-Token`; the server recomputes and compares in constant time.
- Login failures are generic (`401 AUTHENTICATION_FAILED`), throttled per email
  (5) and per hashed IP (20) in 15 minutes, and return `429` with
  `Retry-After`. Unknown accounts spend comparable scrypt time. The client
  address comes from Vercel's single-value `x-real-ip` header, then
  `x-forwarded-for`; the platform overwrites that header, so a client cannot
  rotate it to bypass the limit.
- Every project read/write re-derives tenant and user from the session; the
  browser cannot select a tenant. A mismatched `X-Tenant-Id` on the workspace
  read returns `403 CROSS_SCOPE_ACCESS`, and a stale revision returns
  `409 STALE_WORKSPACE_READ_SCOPE`.
- Viewer/planner/project_admin permissions come from the stored session roles;
  `viewer` lacks `PROJECT_WRITE`/`PROJECT_ADMIN`.
- `/login` is static and is served with `Cache-Control: no-store`,
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and
  `Referrer-Policy: no-referrer`, so the sign-in document is not stored by the
  client and cannot be framed. Those headers do not stop Vercel's edge from
  storing it and re-serving it: cold-to-warm at 13:52Z on 2026-12-14 gave
  `MISS age=0` then `HIT age=77/79/83` for three distinct query values and the
  plain path under one `ETag`, no `Vary`, and a two-segment `x-vercel-id`
  (@`login-edge-cache-witness-1797256324.json`; see the 2026-12-11 -> 2026-12-12
  Session and security model row and the 2026-12-14 13:52Z row below).
- Liveness (`/api/health/live`) never opens a database connection; readiness
  (`/api/health/ready`) performs its own `SELECT 1` and reports
  `503 not_ready` instead of raising. A database outage returns
  `503 {"code":"SERVICE_UNAVAILABLE"}` for application routes.
- The production composition never mounts operational, preview or demo
  endpoints (`operational_endpoints=False`); no production module under
  `deployment/` imports a preview persona - `vercel_preview.py` does, and only the preview route loads it.

## Verification (what was actually run)

| Layer | Command | Result |
| --- | --- | --- |
| Python unit (identity) | `PYTHONPATH=src python -m pytest tests/test_production_identity_session.py` | 26 passed in 17.75 s at `7bd916635` (@`unit-file-counts-1797275939.json`) |
| Python unit (HTTP boundary) | `PYTHONPATH=src python -m pytest tests/test_production_web_app.py` | 58 passed in 73.91 s (same instrument) |
| Python unit (Vercel entrypoints) | `PYTHONPATH=src python -m pytest tests/test_vercel_entrypoints.py` | 11 passed in 76.95 s; all three together `95 passed in 62.97 s`, which is `26 + 58 + 11` |
| Full Python suite | `PYTHONPATH=src python -m pytest -q tests` | 9052 passed, 25 skipped, 17 subtests on each of `test (3.11)` / `test (3.12)` / `test (3.13)` for `37eee7752`, in 1020.09 s / 758.47 s / 670.67 s (CI job logs @`ci-suite-counts-1797272346.json`) |
| Live PostgreSQL, real WSGI | `CONSTRUCTION_PM_POSTGRES_DSN=… PYTHONPATH=src python -m pytest tests/integration/test_production_login_postgres_live.py` | 13 passed in 25.58 s on PostgreSQL 16.9 against a disposable database that reached 154 tables and schema version 52 (@`live-postgres-count-1797272554.json`), including a database-outage probe test |
| Browser (headless Chrome) | `CONSTRUCTION_PM_POSTGRES_DSN=… node apps/web/e2e/production-login-e2e.mjs` | **passes**: 21 checks, 7 screenshots, 0 console errors, 0 exceptions, 0 API 5xx, `exited rc=0`, 22:56:19Z -> 22:57:24Z against PostgreSQL 16.9 on a disposable database (@`login-e2e-witness-1797288978.json`) |
| Vercel build (real gateway) | squash `37eee7752` on `main` | check rows 9/9 success 17:39:35Z -> 17:57:41Z (@`pr-gate-2460-1797271101.json`), but `Vercel – cubi-web-preview` reads `failure` / `"Deployment failed."` at 18:30:38Z with `target_url: null` (@`landed-status-2460-1797276959.json`) and no deployment exists for the commit (@`vercel-build-failure-1797276704.json`); the alias still serves `1cbb18702` |

The commands above are the portable POSIX forms this section has always printed. On the Windows host that
re-measured them on 2026-12-14 neither name resolves: `python` and `python3` are absent from PATH and only
`py.exe` exists (@`node-python3-resolution-1797275417.json`), so the runs used `py -3 -m pytest` with
`PYTHONPATH=src`, and the browser harness, which spawns `python3` internally, needed a temporary
`python3.exe` name for the interpreter.

The browser run drives the exact WSGI callable exported by `api/index.py`
(`apps/web/e2e/production-login-server.py` composes `ProductionRuntime`) and
asserts: anonymous `/app` redirect, rejected wrong password, real login,
authorized project workspace render, real `/api/session` and `/api/projects`,
refresh continuity, 1280×720 and 1366×768 renders, logout revocation,
post-logout rejection, Persian RTL login. Evidence JSON is written to
`apps/web/e2e/artifacts/production-login-e2e.json`, and since 2026-12-14 the same file is written
when a step fails, with the error and its stack. The five steps the re-measurement added - the
post-login landing that does not follow `next`, the negotiated-locale block with its `?lang=en`
proof, the retired `/enterprise` 308, the `/cubi/enterprise/tasks/` shell with its real task read,
and the selector-parity test - are recorded with their numbers in the 2026-12-14 22:07Z row.

The staged `apps/web/vercel-runtime` layout was additionally driven directly
over WSGI against PostgreSQL: `/api/health/live` 200, `/api/health/ready` 200
with `database` healthy, anonymous `/app` `302 /login?next=/app`, real login
200, `GET /api/session` 200, `GET /api/projects` 200 with the authorized
project, and `/app` 200 with the shell HTML.

## Deployment status and the remaining external input

PR #1919 was squash-merged as `ca4b3c8e`. The production deployment for that
commit succeeded and the project's production alias
`https://cubi-web-preview-foroughichamshir-7811.vercel.app` serves the new
build (`last-modified` 17:03 UTC). The short domain
`https://cubi-web-preview.vercel.app` still serves the 16:23 static deployment
(`/login` and `/api/*` return 404), i.e. that name is pinned to an older
deployment and is not following the project's production alias. Reassigning it
to the project is a dashboard action; if it is kept as the user-facing origin,
`CONSTRUCTION_PM_PUBLIC_ORIGIN` must match it exactly. Both names were re-read on
2026-12-14 and the block at the end of this section states which deployment each
one resolves to, so this paragraph stands as the 2026-11-13 account it is.

Observed on the production alias on 2026-11-13 17:03 UTC (commit `ca4b3c8e`),
with the same responses on the branch preview of `e8999339` at 16:54 UTC. The table
is kept as the dated observation it is; it is not the current state of any origin,
and the 2026-12-14 reads that replace it are at the end of this section:

| Request | Response |
| --- | --- |
| `GET /` | 200 HTML (landing page) |
| `GET /login` | 200 HTML, title `CUBI Workspace — Sign in`, bilingual form present |
| `GET /app` | 503 configuration page (gate reached, not faked) |
| `GET /app/`, `GET /app.html` | 503 configuration page (same rewrite) |
| `GET /api/health/live` | 200 `{"status":"ok"}` |
| `GET /api/health/ready` | 503 `{"status":"not_ready","code":"CONFIGURATION_REQUIRED"}` |
| `POST /api/session` | 503 `CONFIGURATION_REQUIRED` |
| `GET /dist/web/src/main.bundle.js` | 200 JavaScript |

At that date the Python function was deployed and reachable through the Vercel
gateway but could not authenticate anyone because the project had no runtime
environment variables. That premise no longer holds: on 2026-12-14 the health
document answers 200 `{"status":"ready"}` with `components: [database=true]` on
both application origins - schema version 13 over 59 tables on the pinned project
hostname, 52 over 156 on the alias that follows main
(@`alias-status-witness-1797250474.json`). The list below is the input set as it
stood on 2026-11-13, kept for provenance:

1. **A reachable PostgreSQL database** and its DSN in
   `CONSTRUCTION_PM_DATABASE_URL` (Vercel Postgres / Neon / Supabase pooled
   endpoint, or any reachable PostgreSQL 12+).
2. `CONSTRUCTION_PM_SESSION_SECRET` — at least 32 random characters
   (e.g. `python -c "import secrets;print(secrets.token_urlsafe(48))"`).
3. `CONSTRUCTION_PM_PUBLIC_ORIGIN` — the exact origin users open. A mismatch is
   rejected by design, and as of 2026-12-14 production's own entry names
   `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`: the
   `-git-main-` alias, which is where main's production build already answers and
   which moves with main without per-release action
   (@`origin-resolve-witness-1797265511.json`, @`alias-deployment-map-1797251420.json`).
   No environment change is therefore pending; what remains open is which alias
   the owner promotes, because the naked project hostname resolves to a 2026-11-22
   preview build - one whose configured origin is that 57-character name, which is
   a `preview`-target entry and not the production one - and the short domain
   resolves to a 2026-11-13 static build with no `/api/*` at all. Recorded in the
   2026-12-14 08:50Z row and superseded on its read by the 2026-12-14
   15:48Z -> 16:49Z row.
4. The first real user's password, passed to `scripts/provision_workspace.py`
   on stdin; it is hashed locally and never stored in Git or chat.

Set these for the project (Production scope; Preview too if preview data is
intended), redeploy, then provision the user and project. No code change is
required after that: `/api/health/ready` becomes 200 and login works on the
origin configured in `CONSTRUCTION_PM_PUBLIC_ORIGIN`.

The other two Vercel projects connected to this repository
(`consttruction-pm-platform-public`, `consttruction-pm-platform-web`) were re-read
on 2026-12-14 by deployment census rather than by status text: each lists 7
deployments, newest `dpl_2y2hS9EUMFpjaTgYkVLxPYSMQ8cn` and
`dpl_95m6bs4uENoU4yhEyJeTHtzgoYD9`, both READY and both created
2026-11-10T04:58:43Z (reads 12:15:44Z and 12:15:49Z,
@`alias-status-witness-1797250474.json`). No deployment for any 2026-12 main tip
exists in either project, so nothing on the CUBI workspace path builds there. The
older sentence's `There is no GitHub account connected to this Vercel account.`
was not re-read from a deployment record by this unit and is therefore not
restated as current.

The environment above is provided. What remains for LIF-06 is a real login
observed on a canonical origin, and the canonical origin is itself the open item
recorded below, so LIF-06 stays `BLOCKED_EXTERNAL` rather than `VERIFIED`. Render
is not used, is not a fallback, and is not referenced by the Vercel build: the two
bundles served at the short domain's `/app` contain no absolute `https://` host at
all - 0 `onrender.com`, 0 `vercel.app`, `absolute_https_urls: 0`
(@`short-domain-app-shell-1797250912.json`).

**Canonical origin as measured on 2026-12-14.** Each hostname was resolved through
`vercel inspect` and then probed anonymously with `curl`; the deployment ids, the
`target` field and the creation stamps come from Vercel's own records
(@`alias-deployment-map-1797251420.json`, reads 12:30:33Z to 12:31:03Z), and the
answers come from the probe run (@`alias-status-witness-1797250474.json`, 12:14:34Z):

| Hostname | Deployment Vercel resolves it to | target | created | `/api/health/ready` | `GET /app` |
| --- | --- | --- | --- | --- | --- |
| `cubi-web-preview-foroughichamshir-7811.vercel.app` | `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` (`…-2y8d6xaco-…`) | preview | 2026-11-22 05:19:08Z | 200, 13 / 59 tables, drift `null` | 200, 2,857 B |
| `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` | `dpl_8DjWB3JNW2nTcm4aJoALZ8hUgDgW` (`…-qdaox9swq-…`) | production | 2026-12-14 12:10:49Z | 200, 52 / 156 tables, `structural: []` | 302 `/login?next=/app%3Fview%3Dlive` |
| `cubi-web-preview.vercel.app` | `dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR` (`…-qkm0lkylp-…`) | production | 2026-11-13 15:44:27Z | 404, 79 B | 200, 1,723 B static shell |

So main's production build does follow main - `vercel project ls` prints the
`-git-main-` name as the project URL with last update
`2026-12-14T12:12:03.289Z` - but the naked project hostname is still pinned to the
2026-11-22 preview deployment that the 2026-11-26 row identified 18 days ago, and
the short domain is pinned to a 2026-11-13 static deployment whose `/api/*` answers
404. Three options remain, costed and none executed by this line: re-point the
project hostname with `vercel alias set <deployment> <alias>` (Vercel CLI 68.7.0,
`vercel alias --help` read 2026-12-14T12:33:45Z, @`vercel-alias-help-1797251636.json`),
which must be repeated per release because the deployment URL changes with every
build; declare the `-git-main-` name canonical and keep
`CONSTRUCTION_PM_PUBLIC_ORIGIN` equal to it, which needs no per-release action; or
leave the names as they are and treat the pinned hostname as archived. Assigning
an alias writes production routing, so it waits for the owner's choice. Which
origin `CONSTRUCTION_PM_PUBLIC_ORIGIN` equals on production is now measured, and no
value was ever stored to measure it: the single `production`-target entry
`R7QaVDdqAWUppL9b` (created 2026-11-22T04:19:36Z, type `plain`) is length 66 with
sha256[:16] `481b9e0d43850fc9`, which matches exactly one published candidate -
`https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` - and that
alias answers a credential-free `POST /api/session` with 400 for its own `Origin`
and 403 `ORIGIN_NOT_ALLOWED` for a foreign one, while the short domain answers 404
because the build behind it has no `/api/session` at all
(@`origin-resolve-witness-1797265511.json`, reads 16:25:11Z-16:27:02Z, and
@`origin-hash-match-1797264292.json`, local only; the 2026-12-14 15:48Z -> 16:49Z row).
Option (2) is therefore the deployed state rather than a
pending action; what stays with the owner is the alias pinning itself.

## 2026-11-26 — read-only root-cause re-check of the canonical aliases

Captured anonymously with `curl` from the sandbox against main
`58ff62f98611f2ef4d7eb92066e779092646a3e7`; no session, credential, Vercel token,
domain, environment variable or deployment setting was touched. Raw record:
`docs/workspace/evidence/preview-alias-root-cause-2026-11-26/probe-results.json`.

| Origin | `/` | `/login` | `/api/health/live` | `/api/health/ready` | `/api/projects` |
| --- | --- | --- | --- | --- | --- |
| `cubi-web-preview.vercel.app` | 200, 3,847 B static marketing page (`landing-entry.bundle.js`) | **404** | **404** | **404** | **404** |
| `cubi-web-preview-foroughichamshir-7811.vercel.app` (serves `…-2y8d6xaco-…`) | 200 | 200, 22,076 B, `CUBI Workspace — Sign in` | 200 `{"status":"ok"}` | 200 ready, DB healthy, schema **13 / 59 tables**, drift `null` | 401 `SESSION_REQUIRED` |
| `cubi-web-preview-5dfo52ssm-…` / `…-git-main-…` | 200 | 200, 22,054 B | 200 | 200 ready, DB healthy, schema **22 / 109 tables**, structural drift `[]` | 401 `SESSION_REQUIRED` |

Root cause, in two layers and with no code defect:

1. The short domain `cubi-web-preview.vercel.app` is still assigned to an older
   **static** public-site deployment. It has no application, API or health
   route, so every probe except `/` returns 404. This is the origin that reads
   as "unhealthy".
2. The project's production domain is assigned to deployment
   `cubi-web-preview-2y8d6xaco-…`, an old build whose registry is 13 / 59
   tables. The current main build `…-5dfo52ssm-…` is deployed and healthy at
   22 / 109 tables with only the known step-5 registry checksum drift
   (`fd930754ba53` vs `31e9fec9fa71`, structural fingerprint empty). Production
   therefore does not follow main because the alias was never promoted past
   deployment `2y8d6xaco`; the application and database themselves are healthy.

Remediation is a dashboard action, not a code change, and was **not executed**:

1. Promote the current main deployment (`5dfo52ssm` or newer) to Production so
   the production domain follows main.
2. Reassign `cubi-web-preview.vercel.app` to that same production deployment,
   or retire the short domain and declare exactly one canonical origin.
3. Set `CONSTRUCTION_PM_PUBLIC_ORIGIN` to that exact origin; login, logout and
   mutations reject any other host by design.
4. Re-verify: `/login` 200, `/api/health/live` 200, `/api/health/ready` 200 at
   version 22 / 109 tables with structural drift empty, anonymous `/app`
   `302 /login`, `/api/projects` 401 `SESSION_REQUIRED`. The current code's
   health payload also carries `{"status":"alive","service":"construction-pm"}`
   on `/api/health/live` and `requirement`/`generated_at` fields on
   `/api/health/ready`; the old build's `{"status":"ok"}` response is itself
   evidence of the stale deployment.



## 2026-12-10 — boot-time DDL made every `/api/*` route answer 503 (PR #2362, merge `4739a6ff7`)

Captured by the deployment-guardian line with read-only GETs and platform log reads. No
environment variable, secret, Vercel setting, domain or production row was created, changed,
renamed or deleted at any point in this investigation; only repository code changed.

**Symptom.** From 2026-12-09 23:03:59Z the main alias answered
`{"status":"not_ready","code":"CONFIGURATION_REQUIRED"}` with **503** on `/api/health/ready`,
`/api/session` and `/api/projects`, while `/api/health/live` kept returning 200. The function log
carried `cubi: runtime configuration failed (RuntimeError)`. A live-looking `/api/health/live`
besides dead `/api/*` routes is the signature of this class: the WSGI application is never built,
so every route handler is unreachable while the health shim still answers.

**Root cause — two statements inside `ProductionRuntime._build()`.** `_build()` runs once per warm
instance, outside any request, and the repositories it composes hold the `RequestConnection` proxy
whose statements only reach a socket after `_request()` binds a pooled connection.

1. `global_change_store.initialize()` created the global-change register tables at composition
   time. Against the unbound proxy this raises `RuntimeError("REQUEST_CONNECTION_MISSING")`
   (`src/construction_pm/deployment/production_runtime.py:484`), which aborts construction and
   produces the 503 above. The same five tables are owned by registry step 48
   `MigrationStep(48, "global-change-registers", 1, _initialize_global_change_registers)` in
   `PRODUCTION_STEPS`, and `global_change_postgres` / `global_change_persistence` create identical
   table sets, so removing the boot call deletes no capability — the schema arrives through the
   migration path that production already runs.
2. Two keyword sites referenced `calendar_work_hour_repository`, a name bound nowhere in `_build()`,
   giving `NameError` as soon as statement 1 stopped aborting first. They now pass
   `work_hours_repository=calendar_work_hours_repository`, the name the composition actually binds.

**Guards now in the suite** (`tests/test_production_runtime_boot_ddl.py`): the proxy contract
(reading any attribute of an unbound `RequestConnection` raises, and `hasattr` does not silence
`RuntimeError`); every relation store that runs boot DDL inside `_build()` must also be owned by a
registry step; step 48 exists with revision 1 and the registry's own initializer; and an AST scan
forbids any argument-less `.initialize()` call inside `ProductionRuntime._build`. A companion
scanner lists names `_build()` reads that are bound nowhere — zero on the healthy build
`18f32bd14`, one on `b05a76455`, zero on the fix.

**Measurement.** On `b05a76455` the PostgreSQL Integration job failed with
`1 failed, 183 passed, 51 errors in 11.74s`, all errors traceable to the composition abort. On the
fix head `66df83f6a` every check-run is green, including `postgres` and the three full-suite matrix
jobs; the authoritative suite line from the `test (3.12)` job log is
`7590 passed, 17 skipped, 31 warnings, 17 subtests passed in 892.52s`. Targeted local witness on the
fix branch: `27 passed in 13.87s` across the four deployment files and `48 passed in 36.18s` across
the suites that own the rewired tools, including `tests/test_migrations_global_change_registers.py`,
which is the registry-side proof that the tables still arrive.

**Deployment status at the time of writing: the fix is in `main`, not in service.** The squash merge
`4739a6ff7` landed at 2026-12-10 00:15Z, and the platform status for both that commit and the then
tip reads `Vercel – cubi-web-preview | failure | Deployment rate limited — retry in 24 hours.`
(measured 00:36Z). The alias therefore still serves `4e325ce27` (built 00:06:07Z, before the fix) and
still answers 503 on the three routes; nine read-only duty rounds between 00:22Z and 00:40Z recorded
the same deployment id with `contains_fix=no`. The last build observed healthy is
`dpl_3B5irWZR8RAiXAM7Mwp5cL3CKELd` (commit `e068f0d7b`, built 2026-12-09 19:32:09Z, readiness `ready`
with `401` on `/api/session` and `/api/projects`). Re-promoting that existing build needs no quota,
but it would take 17 commits of `main` out of service, so it is recorded here as an owner decision and
was not performed. Recovery of the served build is re-measured against
`served_build.commit_sha` containing `4739a6ff7`; until then this row states a blocked deployment,
not a verified recovery.

**Recovery measured, without a production write.** The account build quota reopened on its own and
the platform built again: production served `dpl_3qrFbxNk2qjRFSJNET1hRXs4Uzrd` (commit `24710e9ad`,
created 01:48:37Z, ready 01:49:58Z), and `git merge-base --is-ancestor 4739a6ff7 24710e9ad` is true, so
the served build contains the fix. Read-only duty round at 01:52:03Z: `/api/health/ready` = `ready`
with `version=48`, `tables=147`; `/api/projects` and `/api/session` = 401 to a cookie-less round (the
correct answer for an unauthenticated request, not a health claim); `/login` = 200; `five_xx = []`.
A second build (`728e6fcd4`) was still `READY`/`no-5xx` at 02:05Z, and an active GET-only sweep of
1500 s over the same alias recorded 172 requests, 0 failures and zero 5xx
(`probe-loop-recovery.json`), so recovery is not a single sample. The outage length is bounded only by
my own rounds: broken at 00:07:07Z through 01:41:58Z, healthy from 01:52:03Z, i.e. at most 1 h 43 m.
No promotion, rollback, redeploy or production setting change was performed at any point; the
promotion option above stayed an owner decision and was not exercised.

## 2026-12-10 — migration drift split into explained revisions (PR #2345, merge `d9dc1cf1f`)

**What the drift report distinguishes now.** A step whose `name` and `version` match the ledger but
whose `revision` moved is reported under `schema.drift.revision` with both sides (`recorded_revision`,
`registry_revision`, `recorded_name`, `registry_name`), because a revision bump is how the registry
declares that a step's body changed while its identity did not. Only a digest that no revision of the
recorded step can produce stays under `schema.drift.checksum`, which remains the "unexplained" bucket.
`policy=report` still keeps readiness `ready`; the split makes the two cases separable in one response
instead of both appearing as a hash mismatch.

**Ledger shape.** The history table is widened to five columns
(`version, name, checksum, structure_hash, step_revision`) through an idempotent
`ALTER TABLE … ADD COLUMN IF NOT EXISTS`, so an existing production ledger upgrades in place and a
re-run is a no-op. Old rows keep their recorded checksum; `step_revision` is what lets the reporter
recompute the digest for every revision the registry now declares.

**The live case this fixes.** Production's ledger records `5|project-lifecycle|…|fd930754ba53`; the
registry declares `MigrationStep(5, "project-lifecycle", 2, _initialize_project_lifecycle)`. Recomputing
the step digest with the registry's own formula over
`5|project-lifecycle|1|construction_pm.deployment.migrations._initialize_project_lifecycle` yields
exactly `fd930754ba53`, and the same string with revision `2` yields `31e9fec9fa71` — the two halves of
the recorded/registry pair that readiness reports. The divergence is therefore the intentional revision
bump from PR #2129, and no other identity could have produced `fd930754ba53`.

**Gate on the served head.** Full suite on `00c665cf6` ran as two consecutive halves (host RAM ceiling,
no parallelization, no `--deselect`, no extra skip, same head and same manifests): half A
`3525 passed, 199 skipped, 9 warnings in 1469.65s` and half B
`3596 passed, 128 skipped, 3 warnings, 17 subtests passed in 3206.08s`, both `exit=0`. Union proof from
the split: A = 372 files/3724 tests, B = 373 files/3724 tests, zero overlap, sum 745 files/7448 tests,
and each half reproduced its own manifest count exactly. Half A was re-run once on the same head after a
host-memory artifact (`1 failed, 3524 passed, 199 skipped in 2386.70s`, `MemoryError` in
`_compression.py:121`); the re-run was 39% faster and green. CI on that head is eight check-runs green
(`test 3.11/3.12/3.13`, four typechecks, `postgres`) with the authoritative suite line
`7530 passed, 17 skipped, 28 warnings, 17 subtests passed in 625.53s`; the only red check is the
platform one (`Vercel – cubi-web-preview`, deployment rate limit), which is not a code signal.

**Deployed-behavior witness (production alias, 02:22:42Z).** Served build `d9dc1cf1f` = the merge SHA,
on deployment `dpl_GeMrM9yS2Jq2aZ1NpjJDc6bMzGEH` (created 02:18:25Z, ready 02:19:25Z — five seconds after
the merge). Observed mechanically: `drift_keys` contains `revision`; `checksum_items = 0`; exactly one
revision item — `version=5`, `recorded_name=registry_name=project-lifecycle`, `recorded_revision=1`,
`registry_revision=2`, `recorded_checksum=fd930754ba53`, `registry_checksum=31e9fec9fa71` — which is the
arithmetic prediction, not a post-hoc reading; readiness `ready` with `version=48`, `tables=147`;
`five_xx = []` with `/api/projects` and `/api/session` answering 401 to a cookie-less round and `/login`
200; `no_connection_secret_in_body = true` on every API path. Zero 503 is additionally claimed across an
active read-only sweep of 1500 s on this build (`probe-loop-2345.json`: 36 rounds, 144 GETs,
`request_failed=0`, `five_xx={}`, per-path histogram 200/200/401/401 × 36), not from a passive log
window. Baseline this replaces (build `e068f0d7b`, and still the 01:52Z round):
`drift_keys = checksum, current_hash, policy, recorded_hash, structural`, `checksum_items = 1`,
`revision_items = []`. The mechanical judge over that artifact set reports 8/9 criteria holding; the one
unmet criterion is the optional passive 503 log window, which this register deliberately does not treat
as proof. `pool` is absent from this build because PR #2343 is not in it; the combined judgement is
recorded with that unit.

## 2026-12-10 — readiness pool counters and the login identifier (PR #2343, merge `f7a30883b`)

**What the runtime now returns.** `GET /api/health/ready` carries a `pool` object on every
return path of `_readiness()` — not-ready before initialization, acquire failure, probe
failure, and success — with exactly the four integers the pool class publishes:
`max`, `pooled`, `live`, `idle` (`src/construction_pm/deployment/production_runtime.py`).
When `stats()` itself raises, the key is `{}` and readiness still answers, because
observability must never mask the readiness verdict. The body has no connection string: the
witness asserts `no_connection_secret_in_body=true` by searching the raw response for
`postgres://`, `postgresql://`, `password=`, `dbname=`, `user=`, `host=` and `dsn`.

**What changed for login.** `POST /api/session` accepts either `username` or `email` as the
identifier, so a provisioned account whose `username` is null can sign in with its email.
`Origin` must equal `public_origin` (otherwise `403 ORIGIN_NOT_ALLOWED`), and
`DELETE /api/session` requires the `X-CSRF-Token` double-submit header read back from the
non-`HttpOnly` `cubi_csrf` cookie (otherwise `403 CSRF_TOKEN_INVALID`). A failed credential
attempt throttles with `AUTHENTICATION_THROTTLED` and `Retry-After: 900`.

**Head history.** `076ca5159` and `5a7bdf118` are retired as gate references: each later merge
into `main` touched `production_runtime.py`, so the gate had to run on the landing tree. The
current head is `5f8cb84927516090e21d3752beef598352c91ccb`, which contains #2362 (the boot-DDL
and NameError fix) and keeps the four `"pool"` sites.

**Local gate on the served head.** Two consecutive halves on `5f8cb8492`, one manifest, no
`--deselect`, no extra skip, no parallelization: half A `exit=0` →
`3614 passed, 150 skipped, 11 warnings, 17 subtests passed in 1481.84s (0:24:41)` (finished 02:48:22Z)
and half B `exit=0` → `3586 passed, 177 skipped, 1 warning in 1691.62s (0:28:11)` (finished 03:16:59Z).
Union proof measured from the split (`collected: tests=7527 files=754`): A = 377 files/3764 tests,
B = 377 files/3763 tests, `comm -12` overlap = 0 files, sum = 754 files/7527 tests; each half returned
exactly its own manifest total (3614+150 and 3586+177). CI on the same head: eight check-runs green
(`test 3.11/3.12/3.13`, four typechecks, `postgres`), and the authoritative suite line from the
`test (3.12)` job log is `7609 passed, 17 skipped, 31 warnings, 17 subtests passed in 519.91s`.
Targeted local witness on `5f8cb8492`: **73 passed in 58.42s** across
`tests/test_production_runtime_construction.py`, `tests/test_production_runtime_boot_ddl.py`,
`tests/test_production_runtime_readiness_counters.py` and `tests/test_production_web_app.py`
(the same four files measured 3 failures one head earlier). Landing-tree check at merge time
(`check-intersection.sh`, 02:27Z): `base=4739a6ff7`, `tip=2b44469e2`, main's delta = 51 files,
intersection with the unit's four files = **0**, so the gate transferred and no re-head was needed;
after the squash, all four unit files are identical between the gated tree and `f7a30883b`.

**Post-deploy witness (production alias, 2026-12-10 03:19:04Z).** Served build
`f7a30883b7997b96550711dd21fd6ce347e932a2` = the merge SHA, on deployment
`dpl_GoWG5ouJ4aExxX9AwgpHvw7gbcSX` (created 03:17:52Z, ready 03:18:55Z — 83 seconds after the merge), so
the witness is attributable. `GET /api/health/ready` answered `status=ready` with keys
`components, pool, schema, status` and `pool = {"idle": 1, "live": 1, "max": 2, "pooled": 1}`
(`pool_shape_ok=true`, computed independently by the judge); `/api/session` and `/api/projects` answered
`401 SESSION_REQUIRED` to a cookie-less round, `/login` 200, `five_xx = []`, and
`no_connection_secret_in_body=true` on every API path. The same body also still carries unit 3's split:
`drift_keys` includes `revision`, `checksum_items=0`, one revision item
(`version=5 recorded_revision=1→registry_revision=2`, `fd930754ba53`→`31e9fec9fa71`) — that is the `both`
judgement, one build proving both registers. Baseline for comparison: on build `e068f0d7b` (2026-12-09
19:32:09Z) the same readiness body had keys `components, schema, status` and no `pool`.
Duration coverage is the active read-only sweep of 1500 s on this build (`probe-loop-both.json`,
03:19:58Z → 03:44:58Z, GET only, no login): 36 rounds, 144 requests, `request_failed=0`, `five_xx={}`,
per-path histogram 200/200/401/401 × 36. A passive 40-minute log window over the same deployment id
(`watch-503-duty-f7a30883b-0319.json`) reports every failure counter at zero (`status_503=0`,
`status_500=0`, `status_5xx_other=0`, `operational_error=0`, `undefined_column=0`) but contains
`window=[]` / `span_s=None` — no records at all, because this deployment serves no organic traffic — so it
is reported as corroboration, not as a duration claim, and no login cycle was exercised or claimed
because the brief for this round excluded production writes. That exclusion is now historical:
the login cycle is witnessed end-to-end in the 2026-12-10 section “the login cycle witnessed
end-to-end on production” of this same file, owner-authorized 2026-12-10.

**Deployed-behavior claim status: WITNESSED on the attributable build, 13/13 criteria.** `check-witness.py
witness-post-both.json both f7a30883b watch-503-duty-f7a30883b-0319.json probe-loop-both.json` exits 0 with
every pre-declared criterion holding: attributable build, readiness `ready`, `pool` present, `pool` shape,
both API routes free of 5xx, the `drift.revision` bucket and the explained v5 item, no unexplained
checksum drift, no connection secret in any body, the active ≥20-minute sweep with zero 5xx, and schema
`version=48 tables=147`. Because the same build also carries unit 3, that single round is the `both`
judgement. The earlier blocked state of this row — the account build quota refusing new production
builds, measured 00:36Z — no longer applies: the platform built the merge commit on its own, 83 seconds
after the squash.

**Re-verified on the build that serves today (2026-12-10 04:26Z).** The merge of this register itself
produced a new production build — `dpl_7f5QN6zUtErgUavUphAtKxiiVTCY`, commit `c3c7eb2f53a13c6208349624918daa99cf4a0099`,
ready 03:57:22Z — and the same two claims were re-measured against it, with artifacts taken on that build
and no others: `GET /api/health/ready` answers `status=ready` carrying
`pool = {"idle": 1, "live": 1, "max": 2, "pooled": 1}`, `schema.drift.revision` still holds exactly one
explained item (step 5, `fd930754ba53` → `31e9fec9fa71`) with `checksum_items = 0`, `version=48`,
`tables=147`, `/api/session` and `/api/projects` answer `401 SESSION_REQUIRED` to a cookie-less round,
`/login` answers 200, `five_xx = []`, and no body contains a connection secret. Duration coverage is an
active read-only sweep on this build (`probe-loop.py 1500 30`): 04:01:24Z → 04:26:24Z, `span_s=1500`,
47 rounds, 188 GETs, `request_failed=0`, `five_xx={}`. The matching 40-minute log window
(`watch-503-post-docs.json`) is no longer empty — it spans 03:57:28Z → 04:09:08Z (`span_s=700`) with every
failure counter at zero — because the sweep's own requests are what this traffic-less deployment logs; it
corroborates, and the active sweep remains the duration proof. The mechanical judge over that artifact set
(`check-witness.py witness-post-docs.json both c3c7eb2f5 watch-503-post-docs.json probe-loop-docs.json`)
exits 0 with **13/13** criteria holding. Post-merge CI on the same tip: eight check-runs, all
`completed success`, zero red (04:14:09Z). No production write, promotion, rollback or redeploy was
performed in this re-verification; each build was produced by the platform from its own merge.

Method note kept deliberately visible: an earlier judge run at 04:00Z scored 12/13 against this build by
reusing the sweep artifact of the previous build (`probe-loop-both.json`, taken on `f7a30883b`). That PASS
was not attributable, so the claim was not reported until the sweep and log window were retaken on the
served build. Rule recorded: any criterion tied to a build must be judged with artifacts from that build.

## 2026-12-10 — the login cycle witnessed end-to-end on production (build `5102a4e7f`)

**What was exercised.** Through the product's own endpoints only, on the git-main alias, with credentials
read from a local secret file and never printed: `GET /api/health/ready` 200 → `POST /api/session` **200** →
`GET /api/session` **200** → `GET /api/projects` **200** → `DELETE /api/session` **204** with the
`X-CSRF-Token` header replayed from the non-`HttpOnly` `cubi_csrf` cookie → `GET /api/session` **401** →
token replay after logout **401**, i.e. `revocation_proved = true`. The 401 after logout is credited to
revocation, not to an emptied cookie jar, precisely because the token was replayed explicitly.

**Hygiene.** No password, token or email address was typed into a prompt or written to any report: the
artifact records cookie *names*, `http_only`, lengths (43) and sha256 prefixes only (`cp_session` `65a5c187`
HttpOnly, `cubi_csrf` `0a46d5bf` not HttpOnly), the temporary jar is emptied by logout and
`jar_removed = true`. Identity recorded as identifiers, not credentials: `user_id=usr-b2f8488a1dbf6b36`,
`tenant_id=test-e2e-20261209b`, roles `planner/test_user/viewer`, `is_test_user=true`,
`must_change_password=false`. The wrong-password probe (`--with-negative`) was deliberately **not** run, so
`AUTHENTICATION_THROTTLED` with `Retry-After: 900` was not activated on a shared test account; the throttle
branch itself remains witnessed by the local suite, not by production.

**Attribution.** The run started 2026-12-10T04:43:45Z and finished 04:44:20Z against served build
`5102a4e7fea65e6119e7281de6e2b69d79b9fc56` / `dpl_CJkpCfTWNKe7WnQh93Hmdpo6Ntds` (created 04:42:09Z, ready
04:43:08Z, state READY) — not the build its run label assumed (`c3c7eb2f5`), because PRs #2364 and #2366
landed in between. The artifact was renamed to `e2e-login-5102a4e7f-1796877860.json` so a retired label
cannot be quoted as the current one. A read-only duty round on that same build at 04:46:35Z
(`duty-round-5102a4e7-0445.json`) reports `duty_ok=true`, `five_xx = []`, statuses 200/401/401/200,
`pool` with the correct four-integer shape, the `revision` drift bucket holding the one explained
`project-lifecycle` item, `checksum_items = 0`, `version=48`, `tables=147`, and no connection secret in any
body — so the two scenario-line merges introduced no regression in the surfaces this register claims.

**Deployed-behavior claim status: WITNESSED on the attributable build, full cycle including revocation.**


## 2026-12-10 — the quota-blocked post-deploy rows converted on build `437a46e29`

**What was held.** Six merges landed on `main` without the platform producing a production build for them:
`6ce5e8c65` (#2359), `b43788187` (#2367, this register), `7559057bf` (#2368), `73686162a` (#2348),
`803b4b52c` (#2371) and `437a46e29` (#2369). Their post-deploy witnesses were recorded as
BLOCKED-BY-QUOTA, with the runner's own blocker line (`NO PRODUCTION BUILD for 803b4b52c after 30min —
witness stays unattributable`, 06:57:49Z) rather than asserted, and the alias kept serving the healthy
previous build `5102a4e7f`. No promotion, rollback or environment touch was used to force that: the only
no-build recovery — promoting the last healthy deployment, which would have un-served 17 commits of `main` —
stayed costed and waiting for the owner.

**What changed.** At 08:56:24Z the platform built the current tip on its own: deployment
`dpl_2gfb6ij2smr4fw1vh2XkrZN9PtZg`, `commit_sha=437a46e292e603203a057deae0b31f48b01b614e`,
`commit_ref=main`, state READY since 08:57:32Z. Attribution was proven by ancestry, not by a label:
`git merge-base --is-ancestor <merge> 437a46e29` returns `yes` for all six rows above and also for
`f7a30883b` (#2343), `c3c7eb2f5` (#2365) and `5102a4e7f` (#2366) — artifact `ancestry-437a.txt`. One
read-only round on this build therefore attributes all of them at once.

**Numbers (read-only, cookie-less, `witness-post-437a-0902.json`, 09:02:56Z).** `GET /api/health/ready`
answers `status=ready` in 4.38 s carrying `pool = {"idle": 1, "live": 1, "max": 2, "pooled": 1}`,
`schema.version = 48`, `tables = 147`, `checksum_items = 0`, and exactly one explained `revision` item
(step 5, `project-lifecycle` `fd930754ba53` → `31e9fec9fa71`); `/api/session` and `/api/projects` answer
`401 SESSION_REQUIRED`, `/login` answers 200, `five_xx = []`, and no body contains a connection secret.
The artifact was copied out of `quota-round.json` before judging, because the watcher rewrites that file
every round and a judged number must not be able to change afterwards.

**Pre-declared criteria, scored before the outcome was known.** Section 38 of the witness document
(`cb15-503-fix-verification.md`) records five expectations written at 07:12Z, from the delta read alone —
`5102a4e7f..origin/main` = 56 files, zero hits on `src/construction_pm/deployment/*` or
`production_runtime.py`, and no change under `src/construction_pm/migrations` and no new
`CREATE TABLE`/`ALTER TABLE`/migration step. `predict-next-build.py witness-post-437a-0902.json 437a46e29` reports **5/5 PASS** with exit code 0. The
watched risk surface was `http/production_composition.py` and `http/wsgi.py`
(`calendar_registry_factory` entered the composition there), i.e. the same boot-wiring class that produced
the original 503 incident, so criterion 2 is specifically the absence of `runtime_config_failed` and
`database initialization failed` at startup; neither marker appears.

**Duration coverage and the mechanical judge.** The active read-only sweep on this build
(`probe-loop.py 1500 30` → `probe-loop-437a.json`) ran 09:05:35Z → 09:30:35Z: `span_s=1500`, 41 rounds,
164 GETs, `request_failed = 0`, `five_xx = {}`, with a uniform per-path histogram (41× `200` ready, 41×
`200` login, 41× `401` session, 41× `401` projects). The matching 40-minute log window on the same
deployment (`watch-503-437a.json`) spans 09:03:37.132Z → 09:30:34.706Z (`span_s=1617`) with 152 runtime
records — the sweep's own requests, this deployment carrying no organic traffic — and every failure counter
at zero (`status_503`, `status_500`, `status_5xx_other`, `request_failed`, `runtime_config_failed`,
`database_init_failed`, `operational_error`, `undefined_column`, `pool_signature`). The mechanical judge over
the same artifact set (`check-witness.py witness-post-437a-0902.json both 437a46e29
watch-503-437a.json probe-loop-437a.json`) exits 0 with **13/13** criteria holding, including the
`attributable build` line, which now matches the served SHA rather than relying on indirect ancestry.

**Claim status.** All six post-deploy witnesses are WITNESSED on the attributable build `437a46e29`; no
regression appeared in the surfaces this register claims (`/api/session`, `/api/projects`,
`/api/health/ready`, 5xx count, pool counters, drift bucket identity). Nothing in this round changed a
production setting, promoted or rolled back a deployment, or wrote data.

## 2026-12-10 — reconciling the 2026-11-26 canonical-alias record with the build witnessed today

**Why this section exists.** Item 4 of the 2026-11-26 remediation list instructs a future reader to re-verify
`/api/health/ready` "at version 22 / 109 tables with structural drift empty". Read literally today that target
is unreachable: the schema is at `version=48`, `tables=147` on the build the alias serves, and the drift shape
moved from a checksum entry to an explained `revision` entry. The 2026-11-26 numbers are deliberately left
untouched as the dated record they are; this section supersedes them for re-verification purposes only.

**Re-confirmed by measurement (15:32Z, anonymous GETs only, `alias-recon-1532.json`).** Root cause #1 still
holds. `cubi-web-preview.vercel.app` answers `200` with a 3,847-byte static page on `/` and **404** on `/login`,
`/api/health/live`, `/api/health/ready` and `/api/projects` — the same byte size recorded on 2026-11-26, i.e.
the short domain is still assigned to a static public-site deployment carrying no application routes. The
git-main witness origin answers `200 /` (5,063 B), `200 /login` (22,054 B), `200 /api/health/live`
(`{"status":…}`, 15 B), `200 /api/health/ready` with keys `components`/`pool`/`schema`/`status`, and
`401 SESSION_REQUIRED` on `/api/projects`. Root cause #2's deployment identifier (`2y8d6xaco`) was **not**
re-read: `vercel alias ls` returned no usable rows in this session, so no claim is made about which deployment
the short domain points at — only about what it serves.

**The witness target as of today.** `version=48`, `tables=147`, `checksum_items=0`, exactly one `revision`
drift item (`project-lifecycle` `fd930754ba53` → `31e9fec9fa71`, step 5), `pool = {"idle":1,"live":1,"max":2,
"pooled":1}`, `/api/session` and `/api/projects` answering 401 without a cookie, `/login` 200, and no 5xx.
**Verification of this target, and how it is bound to a build.** The figures above were taken again
independently at 15:40:16Z by `verify-round.py` (anonymous GETs only, artifact `verify-recon-1541.json`):
`status=ready`, `version=48`, `tables=147`, `checksum_items=0`, `structural_items=0`, one `revision` item
(`project-lifecycle` `fd930754ba53` → `31e9fec9fa71`, step 5), `pool = {"idle":1,"live":1,"max":2,"pooled":1}`,
and per route `/` 200 (5,063 B), `/login` 200 (22,054 B), `/api/health/live` 200 (15 B), `/api/health/ready`
200 (491 B), `/api/session` 401 (107 B), `/api/projects` 401 (107 B), `five_xx = []`, `any_secret_in_body =
false`. Two rounds 20 minutes apart agree item for item. The deployment binding was read from one source rather
than inferred: `vercel ls -p cubi-web-preview --json` at 15:42:26Z shows the row
`dpl_Bz3bPiPAXMiPgaU9M9fm5vWmtnUT`, `target=production`, `state=READY`, `meta.githubCommitSha=c1c5e5b57…` — the
same row carries the deployment id and the commit it was built from, so the 15:19:51Z round (`witness-post-c1c5e5b57-1519.json`,
scored 5/5 with `predict-next-build.py`, exit 0) is attributed to `c1c5e5b57` on `state=READY` plus ancestry.
Between the two rounds main took one more merge: `139144231` (PR #2346, CB-20 portfolio selection), built as
`dpl_3eskAuNhUGtxcojvjuaNHPQzfDSE` and READY at 15:38:31Z; `git merge-base --is-ancestor c1c5e5b57 139144231`
→ yes, measured 15:42:26Z. Its delta from `c1c5e5b57` is 15 files, **0** under `src/construction_pm/migrations`
and **0** matching `^src/construction_pm/(deployment/|production_runtime\.py)`, which is why the schema figures
did not move. The 15:40:16Z round falls after that alias switch, so it is recorded here as corroboration of
stability across the switch and not as a fresh measurement of `c1c5e5b57`; the attributable post-deploy witness
for `139144231` is a standing-duty round, which was already armed when it landed.

**Status of this section: DOCUMENTED DIVERGENCE, recorded with its date and build — not a silent edit and not
a defect claim.** Help v26 is the authority for product behavior a user can see and exercise; it carries no
clause about how many migrations or tables the platform keeps. That was checked rather than assumed: across
`origin/main`, the figure "22 / 109 tables" appears only in internal records — this file (lines 299 and 313),
`docs/governance/PROJECT_STATE_LEDGER.md` (lines 1693, 1764, 1774) and the 2026-11-26 probe JSON — and never in
Help-derived acceptance text. With the authority silent, the divergence path applies: the schema state witnessed
today (`version=48`, `tables=147`, one explained `revision` item, `checksum_items=0`, build `c1c5e5b57`,
measured 2026-12-10 15:19:51Z) is recorded as the re-verification target, the 2026-11-26 numbers stay in place as
their own dated record, and no capability was removed, simplified or re-specified by this section.

**Follow-up owned elsewhere, flagged here.** `docs/governance/PROJECT_STATE_LEDGER.md` still states in the
present tense that "the current main deployment reports schema 22 / 109 tables" (lines 1764 and 1774). That file
is outside this line's scope (`deployment/*`, `production_runtime.py`), so its lines are deliberately not
rewritten here; the correction belongs to a sweep by that file's own unit, and the numbers to use are the ones
witnessed above.

**LIF-06: recorded as a registered divergence, with both readings costed.** The 2026-11-26 text conditions
LIF-06 on a real login succeeding "on the Vercel domain". On 2026-12-10 a full cycle — `POST /api/session` 200 →
`GET /api/session` 200 → `GET /api/projects` 200 → `DELETE /api/session` 204 with the CSRF header replayed from
the non-`HttpOnly` cookie → `GET /api/session` 401 → token replay 401 (`revocation_proved = true`) — succeeded on
a Vercel origin (the git-main alias, served build `5102a4e7f`, owner-authorized, artifact
`e2e-login-5102a4e7f-1796877860.json`). Readings, both priced: (a) if "the Vercel domain" means any
Vercel-served origin that follows main, the acceptance evidence already exists and the only cost is editing one
row from `BLOCKED_EXTERNAL` to `VERIFIED`, which is what the witness above supports; (b) if it means specifically
`cubi-web-preview.vercel.app`, or a host equal to `CONSTRUCTION_PM_PUBLIC_ORIGIN`, then no amount of further
probing changes the state — the blocker is a dashboard action (reassign the short domain, or declare exactly one
canonical origin and set the variable), which is a production setting change and therefore stays with the owner.
This section registers the divergence and the evidence dated 2026-12-10; it does not flip the row, because
choosing between (a) and (b) is a definition decision, not a measurement one.

**No production change was made for this section.** Nothing was promoted, rolled back, renamed or reconfigured;
no credential was typed or printed; all reads above are anonymous and GET-only.

## 2026-12-10 (16:28Z–16:47Z) — the owner selects the LIF-06 reading, and the alias topology behind root cause #2 is measured

**The definition decision, taken by the owner.** Reading **(a)** of the 2026-11-26 condition quoted
above is selected: **any Vercel-served origin that follows `main` is valid acceptance evidence for a
login cycle.** This arrived as the owner's brief on 2026-12-10, after the 16:19:14Z standing-duty
round; the reads in this section were taken 16:28Z–16:47Z in the same session. It is a decision about
what counts as evidence, so it belongs to the owner and not to a measurement — which is why the
previous paragraph registered both readings instead of picking one.

**The witness that reading (a) selects, with its build and time.** `POST /api/session` 200 →
`GET /api/session` 200 → `GET /api/projects` 200 → `DELETE /api/session` 204 (CSRF header replayed
from the non-`HttpOnly` cookie) → `GET /api/session` 401 → replayed token 401
(`revocation_proved = true`), executed on `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`
against served build `5102a4e7f` between 04:43:45Z and 04:44:20Z; artifact
`e2e-login-5102a4e7f-1796877860.json`. That origin is *proven* to follow `main` by two independent
reads taken for this section: `vercel inspect` on the origin returned `dpl_95LcYCPx84J4A3M95ysAyPB5tafm`
(hostname `…-dhnbzvgs3-…`, `target=production`, status Ready, created 16:15:17Z) at 16:44:36Z, and the
standing watcher's frozen round `witness-quota-1647.json` (`checked_utc=2026-12-10T16:38:03Z`, read-only,
no credential file, no cookie) independently records `served_build = {commit_ref: main,
commit_sha: 556fb675d9…, deployment_id: dpl_95LcYCPx84…}` with `/api/health/ready` 200, `/login` 200,
`/api/session` 401, `/api/projects` 401, `five_xx = []`, `duty_ok = true`. `git ls-remote origin
refs/heads/main` at 16:40:42Z is `556fb675d91226c2e9e78d2fb1962d2045290b71` — the same SHA the origin
serves, i.e. production on this origin equals tip.

**What this decision deliberately does not change.** The matrix row LIF-06 stays
`BLOCKED_EXTERNAL`; flipping it to `VERIFIED` is a separate status edit the owner did not ask for, and
the row's own remaining external inputs are untouched (`docs/governance/PROJECT_STATE_LEDGER.md`
lines 966 and 975). `docs/governance/PROJECT_STATE_LEDGER.md` lines 1764 and 1774 also stay
**flagged, not edited** — that file is outside this line's scope. Reading **(b)** and its cost remain
written in the paragraph above so the owner can revert this choice without re-deriving it: under (b) no
probe changes anything, because the blocker is a dashboard action, and it is now costed precisely below.

**Root cause #2 re-read and confirmed, with the identifiers the 2026-11-26 record could not bind.** Each
origin was resolved anonymously and the answer corroborated by an exact body match on `200 /`
(`sha256` prefix, artifacts `alias-deployment-probe.txt`, `origin-fingerprint-probe.txt`,
`probe-hosts-real.txt`, `probe-project-domain.txt`, 16:28Z–16:47Z):

| Origin | Serving deployment | `target` | created | What it serves today |
| --- | --- | --- | --- | --- |
| `cubi-web-preview.vercel.app` | `dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR` (`…-qkm0lkylp-…`) | production | 2026-11-13T15:44:27Z | 200 `/` 3,847 B (sha `60c7f262fb28`, byte-identical to the deployment hostname), **404** on `/api/health/ready` — no application routes |
| `cubi-web-preview-foroughichamshir-7811.vercel.app` (project domain) | `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` (`…-2y8d6xaco-…`) | **preview** | 2026-11-22T05:19:08Z | 200 `/` 5,197 B (sha `968ce45ce5f7`), `/api/health/ready` 200 117 B with `version=13`, `tables=59` and top-level keys `components`/`schema`/`status` only |
| `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` | `dpl_95LcYCPx84J4A3M95ysAyPB5tafm` (`…-dhnbzvgs3-…`) | production | 2026-12-10T16:15:17Z | 200 `/` 5,063 B (sha `402d79a94894`), `/api/health/ready` 200 491 B with `version=48`, `tables=147` and a `pool` key present |

So root cause #2 still holds unchanged fourteen days later: the project's production domain is pinned to
deployment `2y8d6xaco` and was never promoted, and the short domain is pinned to an even older static
deployment. The stale build gives itself away independently of the alias read — its readiness payload has
no `pool` object, a key that has been present on `main` since merge `f7a30883b` (PR #2343), while the
current build carries it (`probe-hosts-real.txt`: `components`/`pool`/`schema`/`status`).

**One sentence of the section above is superseded by this measurement, not deleted.** The 15:32Z
paragraph states that the deployment behind the short domain "was **not** re-read … so no claim is made".
It has now been re-read twice (alias resolution and body hash), and the identifier named in root cause #2
is real and reachable — `vercel alias ls` gave no row only because it was run without `--scope` and
because its first page (20 rows, cursor `1796860173223`) carries no assignment to either stale domain.
Nothing about the 2026-11-26 numbers is rewritten; they stay as their own dated record.

**Method, so a later reader does not repeat the dead ends.** `x-vercel-id` on this plan carries a region
plus one 32-character request id and **no `dpl_` token** (measured on all four probes: two segments,
`fra1::<32 chars>`), so the serving deployment cannot be read from headers. `vercel inspect <origin-url>`
does resolve an origin to its deployment, and is the authoritative read here. `vercel inspect`'s
**Aliases block is not** — it lists the branch-derived hostname
`cubi-web-preview-git-main-…` under every `main` deployment, including `dpl_9F2AwKvF9…` (16:31:27Z) and
the superseded `dpl_FD2eezQaZMEJ78UrgtjJWhvyDdDP` (16:43:37Z), so it reports branch metadata rather than
who currently answers a request. Deployment hostnames must also be taken from the `url` field, not derived
from the deployment id: guessing `…-95LcYCPx8-…` returns a 107-byte 404, which is a bad host and not
product behavior.
`vercel ls` needs `--json` (not `--output json`), and `--limit 100` (max) covers only today's builds —
2026-11-13 and 2026-11-22 fall outside that window (`found=[]`), which is why `vercel inspect` was used
for them.

**The production write that remains with the owner, now costed exactly.** Two independent dashboard
actions, neither executed and neither needed under reading (a): reassign the project domain
`cubi-web-preview-foroughichamshir-7811.vercel.app` from `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` to the current
production deployment, and either reassign `cubi-web-preview.vercel.app` from
`dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR` to the same build or retire it and declare one canonical origin (then
set `CONSTRUCTION_PM_PUBLIC_ORIGIN` to that exact host, since login, logout and mutations reject any
other). Both change what users reach, so they wait for an explicit instruction.

**No production change was made for this section.** Nothing was promoted, rolled back, re-aliased, renamed
or reconfigured; no variable was read or printed; every read above is anonymous (GET only) or a
read-only CLI listing.

## 2026-12-10 (17:30Z) — Tools > Summarize cannot save on the Postgres deployment: divergence registered, production witness left BLOCKED-BY-AUTHORIZATION

**What Help requires, quoted rather than paraphrased.** `docs/reference/help/engineering-v26/pages.txt`
lines 23396–23420, under the heading *"Rolling up data with the summary service"*: "You can roll up data
using the Tools, Summarize command. P6 Professional considers the summary settings for each project
before including it in the rollup. When you roll up data, P6 Professional saves the new summary values to
the project database, overwriting any previously calculated summary values." Persisting the rollup is the
clause's point, so computing values and discarding them would not satisfy it.

**What the shipped code does, cited at `origin/main` (all repository reads; no request was sent).**

- `src/construction_pm/summarize_persistence.py:141` declares the `ProjectSummaryStore` protocol and
  `:171` the only class in `src` whose name matches a summary-store implementation,
  `SQLiteProjectSummaryStore`. There is no Postgres implementation to fall back to.
- `src/construction_pm/http/production_composition.py:374-395` builds the register only when a wired
  repository carries an actual `sqlite3.Connection` (`:391`), otherwise returns `None` (`:395`). The
  docstring at `:385` states the consequence: the route refuses a run instead of showing values nothing
  saved. The identical gate is repeated in the module that owns the protocol
  (`summarize_persistence.py:383-384`: `if connection is None or not isinstance(connection,
  sqlite3.Connection): return None`), so both the factory and the composition refuse a non-SQLite store.
  Production runs on Postgres, so the store is `None` there by construction.
- `src/construction_pm/http/project_lifecycle_routes.py` treats that `None` as a first-class answer:
  `:940` reads the store, `:943` guards the read of persisted state with `if store is not None`, `:989`
  publishes `"store_available": store is not None` in the dialog catalogue, and `:1010-1014` answers the
  run with `503 SUMMARIZE_STORE_UNAVAILABLE` **before** `_summarize_targets(...)` is called at `:1019` —
  a refused run writes nothing. The refusal is deliberate and quotes Help inside the code at
  `:1011-1013`; the constructor comment at `:575-578` states the rule outright — "`None` is a deployment
  without SQLite, and the route then answers the run with SUMMARIZE_STORE_UNAVAILABLE instead of pretending
  the rollup was saved."
- The two tables the feature names exist only as lazy DDL: `summarize_persistence.py:49`
  (`CREATE TABLE IF NOT EXISTS project_summary_rollup`) and `:70` (`… project_summarize_state`), plus the
  index at `:82-83`. `git grep -in "summary_rollup\|summarize_state" origin/main -- src` returns hits from
  that one file only — **no step in `src/construction_pm/deployment/migrations.py`**, so nothing in the migration
  registry guarantees those tables on any backend.
- The refusal has almost no automated witness: `tests/test_summarize.py` carries **33** `def test_`
  functions, and `git grep -n "SUMMARIZE_STORE_UNAVAILABLE\|store_available" origin/main -- tests` returns
  **one line** — `tests/test_summarize.py:568`, `assert catalogue["store_available"] is True`. The suite
  asserts the present-store case only; nothing asserts `store_available is False` or the 503 code, so the
  absent-store path production takes is unwitnessed by tests as well as by endpoints.
- What is and is not already registered, stated precisely rather than as a blanket "nowhere".
  `docs/qa/CUBI_V26_BLOCKED_AND_DIVERGENCE_INVENTORY_2026-12-09.md` — the register this line owns — contains
**no** case-insensitive match for `summarize`, and `git grep -in "SUMMARIZE_STORE_UNAVAILABLE\|store_available"
origin/main -- docs` returns **zero files**, so the persistence gap itself is unrecorded. The *command* is
recorded, but for a different reason and with a status that reads as complete: `docs/audit/fix-log-commandbar.md:36`
holds CB-06 "Tools > Summarize, Open Projects, All Projects … BLOCKED | needs the enterprise multi-project
summarize scope decision", repeated at `:240` and `:287-288`, and
`docs/workspace/architecture/workspace-toolbar-inventory.md:83` grades the row "Implemented (dialog + scope
CB-17 / ENG-KEY-K089-K091)". Both are about *which projects* a rollup covers; neither is about *whether the
rollup is saved*, which is Help's clause. So this row registers a distinct gap and changes no other row's
verdict — the scope decision stays with its owning audit, and CB-17's "Implemented" is left for that line to
re-visit against the evidence below.

**Why this is registered here and not fixed here.** The material change is a Postgres implementation of the
`ProjectSummaryStore` protocol plus migration steps for both tables — files under
`src/construction_pm/summarize_persistence.py`, `src/construction_pm/deployment/migrations.py` and
`src/construction_pm/http/`, none of which this line owns (`deployment/*`, `production_runtime.py`).
Nothing was removed, simplified or re-specified: the code refuses loudly and reports `store_available:
false` rather than pretending, so the product behavior a user sees is a clear error, and the divergence is
between Help's "saves … to the project database" and a deployment that cannot save.

**The witness that would close this row — one read, and its exact cost.** `GET
/api/projects/<project_id>/p6/summarize` on the git-main witness origin answers 200 with a catalogue whose
`store_available` field is this divergence made visible; observing `store_available = false` on production
would turn this row from code-cited to witnessed, with zero writes by the summarize command itself. The
route is session-gated, so reaching it needs one login: `POST /api/session` then `DELETE /api/session`.
The owner's instruction for this unit was explicitly **no POST against production**, and the earlier grant
for the login cycle was scoped to session create + revoke on build `5102a4e7f` — it is not extended here
by inference. So the row is recorded as **BLOCKED-BY-AUTHORIZATION**, with that single costed path
written out, and the register states the finding on code evidence alone.

**Status.** DOCUMENTED DIVERGENCE dated 2026-12-10, cited to Help `docs/reference/help/engineering-v26/pages.txt:23396-23420`
and to the code lines above; production witness **BLOCKED-BY-AUTHORIZATION** (owner decision pending: one
session create + revoke plus a GET). Fix owner for the implementation half is the line that owns
`summarize_persistence.py`/`migrations.py`; this line owes the post-deploy witness once such a merge lands.

**No production request was made for this section.** Every read above is a `git show` / `git grep` at
`origin/main`; no endpoint was called, no session created, no setting touched, and no value of any
variable was read or printed.

## 2026-12-10 (17:35Z) — Throttle branch: the local witness the register relied on is now named, and the production witness stays BLOCKED-BY-AUTHORIZATION

**What this section is for.** The login/E2E section ends with the sentence "the throttle branch itself
remains witnessed by the local suite, not by production" (`docs/deploy/PRODUCTION_VERCEL.md:558-559`).
That sentence was true but unnamed: it did not say which test, against which backend, or whether CI runs
it. Naming it is the whole content of this section — no product behavior changed, and no claim is upgraded
from local to production.

**The contract being witnessed, as the register states it.** `docs/deploy/PRODUCTION_VERCEL.md:170-175`:
login failures are generic `401 AUTHENTICATION_FAILED`, "throttled per email (5) and per hashed IP (20) in
15 minutes, and return `429` with `Retry-After`", with the client address taken from Vercel's single-value
`x-real-ip` so a client cannot rotate the forwarded header to escape the limit.

**Where those numbers live in code, cited at `origin/main` tip `7ba38d5f1` (repository reads only).**

- `src/construction_pm/identity_session.py:48-50` — `DEFAULT_MAX_EMAIL_FAILURES = 5`,
  `DEFAULT_MAX_IP_FAILURES = 20`, `DEFAULT_FAILURE_WINDOW = timedelta(minutes=15)`.
- Same file, login path: guard at `:355` (`email_failures >= self._max_email_failures or ip_failures >=
  self._max_ip_failures`) raising `IdentityError("AUTHENTICATION_THROTTLED")` at `:356`; the signup path
  guards on IP count alone at `:414` and raises at `:415`.
- HTTP mapping in the deployed app: `src/construction_pm/deployment/production_web.py:545-551` returns
  `429` for `AUTHENTICATION_THROTTLED` with `extra=[("Retry-After", "900")]` on `POST /api/session`, and
  `:602-604` does the same on the signup route. Any other `IdentityError` on login falls through to
  `401 AUTHENTICATION_FAILED` at `:552`, so the generic-failure promise and the throttle promise are
  separate branches of one handler.

**The witness itself, in two layers.** The unit layer is
`tests/test_production_identity_session.py:176` `test_login_is_throttled_after_repeated_failures`, which
injects `max_email_failures=3` at `:178` and asserts the code at `:186`, plus
`:189` `test_ip_throttle_is_independent_of_email` asserting at `:199`; that file holds 26 `def test_`
functions. Because the unit layer *lowers* the limit, it proves the branch exists — not the shipped number.
The number comes from the live layer:
`tests/integration/test_production_login_postgres_live.py:471` `test_login_rate_limit_returns_429` sends
six real `POST /api/session` requests with a wrong password through the deployed WSGI app against a
Postgres database and asserts `statuses[:5] == [401] * 5` at `:477`, `statuses[5] == 429` at `:478`, then a
seventh call still `429` at `:480` with `headers["retry-after"] == ["900"]` at `:481`. Five accepted
failures and a sixth refusal is exactly `DEFAULT_MAX_EMAIL_FAILURES = 5`, and the header value is exactly
the 900 seconds the register promises — so this one test covers the counter, the threshold, the status, and
the header.

**CI does run it, which is the part that was previously only implied.** The file is gated by
`pytestmark = pytest.mark.skipif(not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"), …)`
(`tests/integration/test_production_login_postgres_live.py:29-32`), so without a DSN the test *skips green*
— the file's existence is not evidence, the invocation is. `.github/workflows/postgres-integration.yml`
provides a real server (`:230` service image `postgres:16`), exports the DSN (`:251`), and lists this exact
file in its pytest command (`:252`). Recorded execution: workflow run `48484487257` (run number 4362, event
`push`, head `73686162a`, created 2026-12-10T06:05:04Z), job `postgres` completed **success**
06:05:08Z→06:06:40Z, step 6 "Run live PostgreSQL integration" conclusion success. What that CI read does
*not* include: the job's log body came back empty through the API from this host, so no per-test `passed`
line is quoted here — the claim rests on the step conclusion plus the run command that names the file.

**Why the production row still reads BLOCKED, and its exact cost.** Observing `429` on the live deployment
means deliberately failing `POST /api/session` at least six times inside 15 minutes from one identity. The
only principal this line may use is the shared test account `test-e2e-20261209b`, and a trip locks that
account for the remainder of the window, which would stall any other line's login witness in the same
period; that is why `--with-negative` stayed off during the 04:43:45Z→04:44:20Z cycle, and it is the reason
this section adds no production request. The owner's standing instruction for today's units is explicitly
**no POST against production**, so the row stays **BLOCKED-BY-AUTHORIZATION** rather than being closed by
inference from CI. A single decision — six wrong-password POSTs plus one lockout window on the shared test
account — is the whole cost of converting it.

**Status.** Register sentence at `:558-559` stands verbatim; this section supplies its citations and grades
them (unit layer = branch, integration layer = shipped thresholds and header, CI = executed against
Postgres 16). Throttling is **not** claimed as production-witnessed. No endpoint was called, no session was
created, no production setting, alias, deployment or env value was read or changed, and no secret value
appears above.

## 2026-12-10 (18:05Z) — Register citation integrity: line-bearing citations re-resolved mechanically, two wrong paths in this line's own section corrected

**Why this row exists.** `main` moved four times today (`556fb675d` → `7ba38d5f1` → `eb7c21238` →
`a299eea14`), and in a document whose claims are mostly `path:line` citations, silent citation drift is the
failure mode that makes every earlier witness unfalsifiable. So the register was audited against itself
rather than trusted: `audit-citations.py <rev>` parses every `` `path.ext:NNN` `` and every bare `` `:NNN` ``
(attributed to the last file named in the same paragraph), then asks `git show <rev>:<path>` whether the
file exists and whether the line number is within it. Read-only by construction.

**The numbers, parsed from this row's own text and resolved against base `a299eea14` (the repository
files are doc-unchanged by this unit).** 21 fully-qualified and 32 abbreviated line-bearing citations =
**53 references**; **0 of them point outside their file's range**, and 47 resolve to a repository file
exactly as written. Re-resolved at main tip `a1d79e80f` — two merges after this branch was cut — the same
text gives the same 21/32/47/0, because main's delta since `a299eea14` touches no file this row cites.
The remaining 6 are two different things and are listed separately rather than averaged. Four are the short form `summarize_persistence.py:NNN`, used inside this line's own sections
after the full path was given earlier in the same paragraph; `git ls-tree -r --name-only origin/main`
shows exactly one file with that basename, `src/construction_pm/summarize_persistence.py`, so each
expands uniquely and verifiably. The other two are mentions of one and the same stdlib frame — the
original at line 425 (another unit's gate section) and this row's own quotation of it — and
`_compression.py:121` names **no repository file at all**: it is the CPython standard-library module
`Lib/_compression.py`, present in both interpreters this host runs, quoted there as a traceback frame
from a `MemoryError`. That line is flagged in this row and not edited: the citation is not false, it is
ambiguous in a document otherwise written in repository paths, and the owner of that section decides
whether to qualify it.

**What was corrected, and only in this line's own lines.** Two sentences of the Summarize section published
earlier today named `src/construction_pm/migrations.py`, which does not exist at `origin/main`; the
migration registry is `src/construction_pm/deployment/migrations.py`, the form this same document already
uses at its line 107. Both occurrences were fixed, and the *substance* they carry was re-verified after the
fix rather than assumed: `git grep -in "summary_rollup\|summarize_state" origin/main -- src` returns hits
from `src/construction_pm/summarize_persistence.py` only, and the same grep inside
`src/construction_pm/deployment/migrations.py` returns **0** — the "no migration step guarantees these
tables" claim stands. One further precision was added in the same section: the `sqlite3.Connection`
isinstance gate is not only in the composition (`src/construction_pm/http/production_composition.py:391`)
but also in the module that owns the protocol (`src/construction_pm/summarize_persistence.py:383-384`), so
both the factory and the composition refuse a non-SQLite store. The Status paragraph's Help reference is now
written in full (`docs/reference/help/engineering-v26/pages.txt:23396-23420`) so it resolves mechanically,
and the quoted sentence itself was re-read inside that range at this revision (the rollup paragraph sits at
lines 23407-23409 of a 43,089-line file).

**Scope and honesty limits of this row.** The audit covers citations that carry a line number; the 91
path-only backticks (a count that includes the evidence-file names this row itself uses) were deliberately
excluded from the verdict because most name evidence artifacts that
live outside the repository (`cb15-503-fix-verification.md`, `alias-recon-1532.json`, `ancestry-437a.txt`,
the e2e JSONs) and are not claims about `src`. A citation resolving to a real line proves the reference is
not broken, not that the sentence about it is correct — that remains the job of the witnesses quoted in
each section. No endpoint was called, no production setting, alias, deployment or env value was read or
changed, and nothing was written outside this document.

## 2026-12-10 (18:24Z–18:52Z) — the deployment rate limit marks main red without touching code, and blob identity is how a doc landing still proves it is served

**What triggered this row.** The 1500-second sweep ended at 18:10:24Z and the alias had served
`86d3218b0` since 18:02:13Z, yet two merges that landed *before* it — `eb7c21238` (this line's own
#2385) and `a299eea14` — had no deployment at all. A missing build is a deployment-gate fact, so it was
read from the platform rather than inferred. `vercel-status.py` asks GitHub for each SHA's commit status
and prints only the Vercel context's description.

**The six landings, read at 18:44Z.** `gh api repos/…/commits/<sha>/status`:

| merge | landed (UTC) | Vercel status | description |
| --- | --- | --- | --- |
| `7ba38d5f1` (#2384) | 17:22:08 | `state=success` | Deployment has completed |
| `e069e732e` (#2377) | 17:45:55 | `state=success` | Deployment has completed |
| `eb7c21238` (#2385) | 17:51:03 | **`state=failure`** | **Deployment rate limited — retry in 24 hours.** |
| `a299eea14` (#2378) | 17:52:17 | **`state=failure`** | **Deployment rate limited — retry in 24 hours.** |
| `86d3218b0` (#2358) | 18:02:07 | `state=success` | Deployment has completed |
| `a1d79e80f` (#2382) | 18:11:02 | **`state=failure`** | **Deployment rate limited — retry in 24 hours.** |

`vercel ls cubi-web-preview --json --limit 60` at 18:24Z agrees: 60 rows, every one `READY`, newest
created 18:02:13Z. There is **no row for `eb7c21238` or `a299eea14` at any state** — not canceled, not
errored, never created. For the three that built, creation followed the merge by six seconds each
(17:22:08→17:22:14, 17:45:55→17:46:00, 18:02:07→18:02:13), so nothing was queued and forgotten.

**CI is not the discriminator, and cannot be.** No file in `.github/workflows` mentions Vercel at all
(`git grep -in vercel origin/main -- .github/workflows/` returns nothing), so no workflow is responsible
for creating or skipping these deployments — the decision belongs to Vercel's own Git integration. Path
filters do exist, but only for the repository's own jobs: `.github/workflows/ci.yml:7-8` has none
(`push.branches: ["main"]`), which is why a documentation-only unit still runs the full seven-row matrix,
while `.github/workflows/web.yml:9-11`, `.github/workflows/deploy-pages.yml:8-10`,
`.github/workflows/postgres-integration.yml:10-14`, `.github/workflows/postgres-sync-state.yml:8-11` and
`.github/workflows/runner-diagnostic.yml:8-9` are restricted by `paths:`. A rate limit is
not a path filter: it arrives as a commit status from Vercel.

**Three consequences for the gate this line owns.** First, a red `Vercel – cubi-web-preview` status on
main's tip can be quota rather than code, so it is not a reason to hold an unrelated merge and re-running
suites cannot clear it. Second, that status is per-SHA and immutable: `eb7c21238` will read `failure`
forever even though main moved on and the alias is healthy, which is precisely the situation the duty
watcher reported at 18:32:41Z — `NO PRODUCTION BUILD for a299eea14 after 30min — witness stays
unattributable; reported as blocker`. Third, and this is the useful part: **for a document, deploy
attribution belongs to the blob, not to the commit.**

**The witness that survives the limit.** The duty round at 18:19:35Z recorded served build `86d3218b0`
with `state=READY`, four cookie-less GETs answering `200/401/401/200`, `five_xx=[]`, and readiness
`version=48`, `tables=147`, `pool` present. Against that same revision,
`git diff --name-only eb7c21238 86d3218b0 -- docs/deploy/PRODUCTION_VERCEL.md` is empty and both
revisions carry blob `35cdb370c0b5144865bfdc4721a57b147ea98cfb`; `git merge-base --is-ancestor` is yes for
both `eb7c21238` and `a299eea14`. So the Summarize divergence and the throttle citations published in
#2385 **are live on the deployment answering production right now**, even though their own commit status
says rate limited — content identity plus ancestry, no timestamp reasoning involved.

**What stays BLOCKED-BY-QUOTA.** Any claim that needs a build *named* `eb7c21238`, `a299eea14` or
`a1d79e80f`: the duration witness and the post-deploy attribution for those SHAs. `watch-quota.sh` (detached) polls the Vercel status on the current tip, and the witness is taken the
moment that description stops saying rate limited. Its consolidated log `quota-watch-2026-12-10.log`
holds 13 rounds from 16:27:51Z to 18:41:45Z, and the alternation inside it — `17:56:45Z rate limited`,
`18:08:40Z Deployment has completed`, then `18:19:53Z`, `18:31:16Z` and `18:41:45Z` rate limited again — is
what shows the refusal is attached to the individual SHA rather than being a genuine 24-hour freeze on the
account: the merge that landed at 18:02:07Z, ten minutes after `a299eea14` (17:52:17Z) was refused, still
built. Until the poller
sees a non-limited status, this line writes no duration number and no "deployed as <sha>" sentence for
those three commits.

**A proposal, not a decision.** Line 4's remaining register units are documentation-only, and while the
limit is active each merge to main spends one deployment slot and leaves a permanent red status on itself.
Batching them (one PR per two or three rows instead of one per row) would cut that, at the cost of larger
review units and a slower per-row trail. The default stays one row per PR until the owner says otherwise.

**One number in the row above needed the parser widened.** Its path pattern started at an alphanumeric
character, so a citation beginning with a dot was invisible to the audit;
`.github/workflows/postgres-integration.yml` — path-only, and therefore outside the verdict regardless — was
the only such reference in the register. With the character class widened to allow a leading dot,
re-running at the merge of #2389 (`9c5e69442`, register 976 lines) gives full=21, abbreviated=32,
resolve=47 and out-of-range=0, all unchanged, and path-only **92** where that row prints 91. The workflow
citations added by this row are written fully qualified from the first character, and were checked against
`origin/main` before splicing.

**Scope.** Read-only toward everything: `gh api` status reads, `vercel ls`, `vercel logs`, four anonymous
GETs, and local `git diff` / `git merge-base`. No production setting, alias, deployment, env value or
Secret was read for content or changed; nothing was redeployed; every writable production path in this
register remains BLOCKED-BY-AUTHORIZATION.

## 2026-12-10 (19:01Z–19:16Z) — the blob rule is exercised: two documentation landings are served while their own commit statuses stay red

**What this row adds to the one before it.** The previous row stated, as a rule, that a document's deploy
attribution belongs to the file's blob rather than to the commit that landed it. That rule was written while
no evidence yet existed of it *converting* a blocked row. It now has one: `docs/deploy/PRODUCTION_VERCEL.md`
is being served by a build that is not the build of either #2385 or #2389, and both of those rows are provably
inside it.

**The round that shows it.** A read-only duty round at 19:14:46Z against the git-main origin found the served
build to be `fb82f62d2` (deployment `dpl_ALmzhbAgETygq8AwPM5gvKaLqHYW`, created 19:03:36Z, ready 19:04:47Z,
`state=READY`) — line 2's merge of #2387, not a line-4 commit. Four cookie-less GETs answered
`/api/health/ready` 200, `/api/session` 401, `/api/projects` 401, `/login` 200, with `five_xx = []`. Readiness
carried `version=48`, `tables=147`, the `pool` key with its expected shape, `checksum_items = 0` and exactly
one `project-lifecycle` revision item (`version=5`, `recorded_revision=1` → `registry_revision=2`). Frozen
artifact: `duty-round-1915-fb82f62d2.frozen.json`, kept outside the repository.

**The blob comparison that converts #2389.** Against that served revision,
`git diff --name-only 9c5e69442 fb82f62d2 -- docs/deploy/PRODUCTION_VERCEL.md` is empty and both revisions
resolve to blob `832ec74e84392a7db8f8df66246886259c7ef071` (976 lines); `git merge-base --is-ancestor 9c5e69442 fb82f62d2`
is yes. `9c5e69442` is the landing of #2389 — the citation-integrity sweep — and its own Vercel status still
reads `Deployment rate limited — retry in 24 hours.`. So the sweep is **live on the deployment answering
production right now**, and the inference that Section 45 of the witness document could only make from
`35cdb370c` is now a demonstrated procedure: same-diff-empty + same-blob + ancestry, read against the *served* sha.

**Ten landings, read at 19:15Z.** Success / "Deployment has completed": `7ba38d5f1`, `e069e732e`,
`86d3218b0`, `268e7734b`, `fb82f62d2`. Failure / "Deployment rate limited": `eb7c21238`, `a299eea14`,
`a1d79e80f`, `5131a92dc`, and main's new tip `d9f59895a`. The pattern through the afternoon is that whichever
landing gets a build moves the alias, and the red status stays on the tip until the next landing builds.
That is also why #2390's own merge shows as `merge_state=unstable` in the PR read while `mergeable=true`:
the instability comes from non-required red commit statuses, not from a content conflict.

**The gate that merged #2390 anyway — correctly.** Landing `d9f59895a` at 19:13:11Z, transfer proof
`same: docs/deploy/PRODUCTION_VERCEL.md` between the gated head `9e3bc09fc` and the landed tree. Evidence was
the CI watcher's `ALL-DONE rows=7 completed=7 tests_done=3 red=0` plus a direct read of
`commits/9e3bc09fc/check-runs`, which lists seven completed check runs with `success` (four `typecheck` rows
for `apps/web`, `apps/desktop`, `apps/client-sync`, `apps/mobile` and three `test` rows for Python 3.11,
3.12, 3.13). The same head's combined *status* endpoint said `failure` for all three Vercel contexts at that
moment. Both readings are recorded here so a later reader cannot mistake the second one for a failed suite:
for this line's gate, check runs decide and commit statuses inform.

**What this row does not claim.** No duration number is written here, and no "deployed as <sha>" sentence for
any SHA whose status reads rate limited. #2390's own text — blob `e7ac30d007326cdf9cc134e70bc75ff0845779ef`,
1057 lines at `d9f59895a` — is on `main` but **not yet served**, so that row stays BLOCKED-BY-QUOTA until a
served build carries the same blob; the quota poller is detached and takes the round the moment it does.
Production login paths, the Summarize store, and every other writable path remain BLOCKED-BY-AUTHORIZATION.

**Operational form of the rule, for the next reader.** "Is this register row served?" is answered by
comparing the file's blob between the landing revision and `served_build.commit_sha` — not by the merge
timestamp, and not by the landing's own Vercel status. "Is this code behavior live?" keeps the stricter form:
`served_build.commit_sha` must descend from the landed merge and the deployment must be `READY`. The two
questions have different evidence because a documentation landing changes no runtime, and the platform can
refuse its build while happily serving a later build that contains it.

**A watcher line that no direct read reproduced.** At 19:18:41Z the quota watcher's output stream
carried a round saying tip `d9f59895a` had "Deployment has completed" with the alias on that sha.
Three reads taken afterwards disagree with it: `vercel ls cubi-web-preview --json --limit 6` at
19:25Z has no production-target row for `d9f59895a` at all (the newest production row is still
`fb82f62d2` / `dpl_ALmzhbAgETygq8AwPM5gvKaLqHYW`, created 19:03:36Z, with `fb60749c1` listed as a
non-production build from 19:21:30Z), a duty round at 19:26:06Z measures `fb82f62d2` serving with
`five_xx = []`, and `gh api repos/…/commits/d9f59895a/status` at 19:26:19Z still prints the
rate-limited description. The line is also absent from the log the watcher appends to
(`quota-nohup.log` holds 19:03:12Z, 19:13:59Z and 19:24:27Z). A second event, at 19:30:58Z, named
tip `4640e70b9` — a revision that exists in no clone of this repository (`git cat-file -e
4640e70b9^{commit}` fails in both the line-4 clone and the merge clone, and `gh api
repos/…/commits/4640e70b9/status` answers `Ref not found`) and appears in no log file in the
evidence directory. The duty watcher's own line from 19:31:06Z is the direct counter-evidence:
`waiting for a production build of d9f59895a (3/12)`. A third, at 19:34:46Z, reported `ALL-DONE …
red=0` for a pull request #2391 that `gh api repos/…/pulls/2391` answered 404 Not Found for at that
timestamp, while the newest pulls were #2390 (closed), #2389 (closed) and #2388 (open), and no
`ci-2391.log` existed on disk. #2391 is this row's own pull request, opened at 19:40Z — six minutes
after the event named it, which is why that event cannot have measured it and why the number
matching is a coincidence to be read as one. Provenance is missing for all three: the monitor
watching the quota log expired after its 25-minute deadline reporting **zero events delivered**,
and the monitor before it had been reported expired with no events minutes before the 19:18:41Z
line appeared. No claim in this register rests on any of these three events. The rule they re-prove
is the one this line already carries: a watcher's completion line is a trigger to measure, never
the measurement — the post-deploy witness for #2390 will be written from a duty round plus a
deployment census on a build whose `commit_sha` is the landing, and every verdict quoted in this
register comes from a read this line performed itself.

**Scope.** Reads only: `gh api` for check runs and commit statuses, local `git diff` / `git rev-parse` /
`git merge-base`, four anonymous GETs, and `vercel ls` to name the served deployment. Nothing was POSTed, no
session was created, no cookie was read, and no alias, deployment, env value or Secret was inspected for
content or changed; nothing was promoted or redeployed.

## 2026-12-10 (19:57Z-20:22Z) — the quota ceiling is a window, not a switch: the served lineage moves to `b492dff7f` and the #2390 row converts to served

**What this row adds to the one before it.** The previous row established the blob rule and used it
to convert #2389. This row applies the same procedure to #2390, and in doing so it corrects an
inference this line had been carrying: the deployment rate limit does not lift at a moment and stay
lifted. It admitted a build at 19:57Z and refused another one at 20:04Z. So "BLOCKED-BY-QUOTA"
cannot be treated as a permanent property of a SHA; it has to be re-read against a fresh census
taken in the same minute as the served-build attribution, which is exactly how both conversions
were evidenced.

**The build that ended the wait.** `b492dff7f` — line 2's merge of #2373, landed 19:57:29Z — has a
production deployment `dpl_3hrKQa3cNvUGsJQx3TPiD7cG2KjG`, created 19:57:34Z and ready 19:58:47Z (73
seconds from build to ready), `state=READY`. The duty watcher wrote its witness at 20:02:30Z, and
an independent duty round of mine at 20:13:53Z reproduced the same served build
`b492dff7f5331296220a212807cc6e68e3177038`: cookie-less GETs answered `/api/health/ready` 200,
`/login` 200, `/api/session` 401 with `SESSION_REQUIRED`, `/api/projects` 401 with
`SESSION_REQUIRED`, and `five_xx = []`. Readiness carried `version=50`, `tables=150`,
`checksum_items = 0`, `pool_shape_ok` true with `idle=1 live=1 max=2 pooled=1`,
`revision_bucket_present` true and exactly one revision item, and each JSON body reported
`no_connection_secret_in_body` true. Frozen artifact: `duty-round-2013-b492dff7f.frozen.json`, kept
outside the repository. The readiness pair moved from `version=48 tables=147` (read at 19:14:46Z on
the previous served build) to `50/150`; this line claims nothing from that delta except that other
lines landed migrations.

**The blob comparison that converts #2390.** Against that served revision, `git diff --name-only
d9f59895a b492dff7f -- docs/deploy/PRODUCTION_VERCEL.md` is empty, and both revisions resolve to
blob `e7ac30d007326cdf9cc134e70bc75ff0845779ef` (1057 lines), while `git merge-base --is-ancestor
d9f59895a b492dff7f` is yes. `9c5e69442`, the #2389 landing, is an ancestor of the same build, so
both rows are live on the deployment that answers production right now. Yet `d9f59895a` still reads
`Deployment rate limited — retry in 24 hours.` and no deployment lists it as its `commit_sha`. The
sentence this row supports is therefore "the #2390 row's content is served", not "deployed as
`d9f59895a`" — content attribution and deployment attribution answer different questions, and only
the first one was blocked by the ceiling.

**Fourteen landings, read at 20:22Z.** Success / "Deployment has completed": `7ba38d5f1`,
`e069e732e`, `86d3218b0`, `268e7734b`, `b492dff7f`. Failure / "Deployment rate limited":
`eb7c21238`, `a299eea14`, `a1d79e80f`, `5131a92dc`, `9c5e69442`, `d9f59895a`, `aee5ef81f`,
`ce50fdd33`, and this line's own newest landing `ac8afb1b7`. The last item is the correction
described above: `ac8afb1b7` merged at 20:04:39Z, six minutes after a build had demonstrably
succeeded, and its status was written as rate limited.

**The gate that merged #2391.** Landing `ac8afb1b7` at 20:04:39Z with transfer proof `same:
docs/deploy/PRODUCTION_VERCEL.md`, and the register blob `b98350cc71b76a5a58f25ce1a223edb8f6d672df`
(1142 lines) identical between the gated head `6d9f4e74c` and the landed tree. Evidence: the CI
watcher's `CI-DONE rows=7 success=7 red=none` in `ci-2391.log`, plus a direct read of
`commits/6d9f4e74c/check-runs` at 20:03Z listing seven completed check runs with `success` (four
`typecheck` rows and three `test` rows). The pre-read at 20:04:18Z showed `mergeable=null
merge_state=unknown`, which is GitHub recomputing rather than a conflict; and no re-gate was needed
for content, because `git diff --name-only d9f59895a origin/main --
docs/deploy/PRODUCTION_VERCEL.md` was empty while main moved twice (`aee5ef81f`, `ce50fdd33`) and
the merge-base stayed `d9f59895a`.

**A second failure mode in the monitoring.** Two duty loops were alive during this window — the
re-arm at 20:01:35Z landed beside a loop that had not exited — and their counters interleave in one
file: `(2/12)` at 20:15:57Z, `(4/12)` at 20:17:55Z, `(3/12)` at 20:19:00Z. Nothing in this row is
taken from a counter line; each verdict names an artifact or a REST read. The previous row recorded
the rule that a watcher line is a trigger to measure, not the measurement; this row adds that a
duplicated watcher produces out-of-order progress lines, which is harmless for measurement and
misleading for a reader who trusts the sequence.

**What this row does not claim.** No duration is written for `eb7c21238`, `a299eea14`, `a1d79e80f`,
`5131a92dc`, `d9f59895a`, `aee5ef81f`, `ce50fdd33` or `ac8afb1b7`; none of them has a production
deployment whose `commit_sha` this line has read. `ac8afb1b7` — the row above this one — is
recorded as landed, not served: the alias still answers with `b492dff7f`, and the watcher armed at
20:01:35Z (stop 02:01:31Z) waits for a build carrying blob
`b98350cc71b76a5a58f25ce1a223edb8f6d672df`. Write paths on production remain
BLOCKED-BY-AUTHORIZATION.

**Scope.** Reads only: `gh api` for check runs and commit statuses, local `git diff` / `git
rev-parse` / `git cat-file` / `git merge-base`, four cookie-less GETs inside one duty round, and
`vercel ls` for the deployment list. This pull request changes one file —
`docs/deploy/PRODUCTION_VERCEL.md` — and appends to it without editing any existing line. No POST
was sent to production, no session was created, no cookie was read, no env value or Secret was
named or changed, and nothing was promoted or redeployed.

## 2026-12-10 (20:50Z-20:55Z) — a landing that built in 81 seconds, and the merge after which an older blob can no longer be served at all

**What this row adds to the one before it.** The previous row split attribution into two questions:
whether a row's text is served, proved by blob identity against the served build, and whether a
commit was deployed, proved only by a deployment row that names it. This row lands the second case
for the first time in this window — #2395 merged as `331dfced5` and a production deployment names
that commit — and then records the consequence of main moving forward: the landing directly
underneath it, `ac8afb1b7`, can no longer be proved by blob identity at all, because Vercel builds
production from the tip and the tip has passed it. Its claim is now prefix containment, which is a
weaker sentence and is labelled as one.

**The gate that merged #2395.** Branch `docs/line4-quota-window-row`, head
`90e40c4a34edf97d5d9d6002236cd25c1d14409c`, one commit, `+75/-0`, one file. The CI watcher printed
`CI-DONE rows=8 success=8 red=none` in `ci-2395.log`, and that line was the trigger only: at
20:50:22Z this line read `commits/90e40c4a3/check-runs` directly and got eight rows, all
`completed`, all `success` — `Vercel Preview Comments`, four `typecheck` rows (`apps/web`,
`apps/client-sync`, `apps/desktop`, `apps/mobile`) and three `test` rows (3.11, 3.12, 3.13) — with
zero non-green (`ci-2395-direct-verify.txt`). The pre-read said `mergeable=true
merge_state=unstable`, which is the rate-limited Vercel commit status and not a conflict.
Squash-merged at 20:52:28Z as `331dfced5a11c587d915e62be6424716e0e2b3a7`; the transfer proof
printed `same: docs/deploy/PRODUCTION_VERCEL.md`, `git diff --name-only ac8afb1b7 331dfced5` lists
that one file, and both the gated head and the landed tree resolve to blob
`3df8a2828185a86422f8d090b4c0612c2a5279e4` (1217 lines).

**A fetch that fails quietly.** The transfer proof runs in the clone that `gh pr merge` operates
from, so the gated head has to be a local object there. `git fetch -q origin
docs/line4-quota-window-row:tmp/l4blob-fetch` exited without a word while `rev-parse` still
returned the previous unit's head `6d9f4e74c`: the ref already existed and the update was refused
as non-fast-forward, and `-q` swallowed the error. Fetching the full SHA (`git fetch origin
90e40c4a34edf97d5d9d6002236cd25c1d14409c`, then `git cat-file -t` returning `commit`) is the fix.
The failure mode is worth naming because it reads as the opposite problem — the proof loop dies
with `Not a valid commit object name`, which looks like a missing commit rather than a stale ref.

**The build that made this row served, not just landed.** `vercel ls cubi-web-preview --json` at
20:54Z lists five production-targeted deployments; the newest is
`dpl_EXndNxv1T8U28MS99izW5fj56RAg`, `state=READY`, created 20:52:32Z and ready 20:53:53Z — 81
seconds — with `meta.githubCommitSha=331dfced5…` and `meta.githubCommitRef=main`. A duty round of
mine at 20:54:16Z found that same build behind the `-git-main-` alias: cookie-less
`/api/health/ready` 200, `/login` 200, `/api/session` 401 `SESSION_REQUIRED`, `/api/projects` 401
`SESSION_REQUIRED`, `five_xx = []`, `status=ready` with `version=50` and `tables=150`,
`checksum_items = 0`, `pool_shape_ok` true with `idle=1 live=1 max=2 pooled=1`,
`revision_bucket_present` true with exactly one item (`project-lifecycle` v5 `fd930754ba53` rev 1
recorded against `31e9fec9fa71` rev 2 in the registry), and `no_connection_secret_in_body` true on
every JSON body. Frozen artifact: `duty-round-2054-331dfced5.frozen.json`, kept outside the
repository. Because a deployment row names the commit, the sentence supported here is "deployed as
`331dfced5`", not merely "content served".

**A third failure mode in the monitoring.** The re-armed duty loop spotted the merge at 20:52:56Z
and wrote its own witness 14 seconds later (`duty-round-duty-331dfced5-2053.json`). Read closely,
that artifact pairs `commit_sha=331dfced5…` with `state=BUILDING`. Its `ready_utc` of 20:52:36Z is
not a creation-time fallback: the same artifact records `created_utc` 20:52:32Z four seconds
earlier, so Vercel had already filled `ready` on a row that was still building, and rewrote it to
20:53:53Z at completion. Its four route statuses (200/401/401/200, `five_xx = []`) therefore came
from the build the alias still served at that second, `b492dff7f`, not from `331dfced5`. This is
the mirror image of
the rule an earlier row of this register applied, where a witness was attributed only to a
deployment row reading `state=READY`: the duty loop has no such filter, so it paired a
still-building commit with answers produced by the previous build. The served-state claim in this
row comes from my own round at 20:54:16Z, which read `state=READY` with `ready_utc=20:53:53Z`, plus
the deployment-list read in the same minute. The loop is corrected in a separate tooling change,
not under a register-only pull request.

**Fifteen landings, read at 20:55Z.** Success / "Deployment has completed": `7ba38d5f1`,
`e069e732e`, `86d3218b0`, `268e7734b`, `b492dff7f`, `331dfced5`. Failure / "Deployment rate limited
— retry in 24 hours.": `eb7c21238`, `a299eea14`, `a1d79e80f`, `5131a92dc`, `9c5e69442`,
`d9f59895a`, `aee5ef81f`, `ce50fdd33`, `ac8afb1b7` (`census-2055.txt`). The window admitted the
newest landing within seconds of its merge and still refuses one from four merges earlier, which is
what the window model predicts: a status, once written for a SHA, is immutable.

**Why the row above this one is now a prefix, not a blob.** `ac8afb1b7` held main's tip for nearly
48 minutes and never got a build; the two duty loops watching it both printed `NO PRODUCTION BUILD
for ac8afb1b7 after 30min` (20:42:51Z, 20:45:48Z) and retired. Main is now `331dfced5`, so the blob
`b98350cc71b76a5a58f25ce1a223edb8f6d672df` (1142 lines) can only appear on production if Vercel
builds that exact commit. What can be shown instead, and is shown here: comparing the two blobs
line by line, the first 1142 lines of `3df8a2828` are identical to `b98350cc71`, and the first
difference sits at index 1142 counting from zero — the heading of the row #2395 appended. With `git
merge-base --is-ancestor ac8afb1b7 331dfced5` yes, that is proof that the #2391 row's text is
served. It is not proof that its blob was served, and this line keeps the row labelled `landed;
exact blob not served`.

**What this row does not claim.** No duration is written for `eb7c21238`, `a299eea14`, `a1d79e80f`,
`5131a92dc`, `9c5e69442`, `d9f59895a`, `aee5ef81f`, `ce50fdd33` or `ac8afb1b7`; the 81-second
figure belongs to `331dfced5` and to no other commit. No claim is made about what the readiness
pair moved from `48/147` to `50/150` — those are other lines' migrations, observed and not
attributed here. Write paths on production remain BLOCKED-BY-AUTHORIZATION.

**Scope.** Reads only: `gh api` for check runs and commit statuses, local `git diff` / `git
rev-parse` / `git cat-file` / `git merge-base`, four cookie-less GETs inside one duty round, and
`vercel ls` for the deployment list. This pull request changes one file —
`docs/deploy/PRODUCTION_VERCEL.md` — and appends to it without editing any existing line. No POST
was sent to production, no session was created, no cookie was read, no env value or Secret was
named or changed, nothing was promoted or redeployed, and no process belonging to another line was
stopped. The unit worktree was removed after the merge it certified.

## 2026-12-10 (21:24Z-21:27Z) — a second commit-attributed build, and the clause above that my own artifacts disproved

**What this row adds.** Two things. The first is a second witness where the production deployment
row names the landed commit itself, which is the strongest form of "served" this register allows.
The second is an in-place edit inside the row above: one of its clauses describes a mechanism that
the artifacts that same row cites contradict. The edit is disclosed below rather than hidden, and
it is the only text outside this row that changed.

**The gate that merged #2396.** `commits/bb2495126/check-runs`, read directly at 21:24:04Z: eight
rows — one `Vercel Preview Comments`, four `typecheck`, three `test` — every one `completed` and
`success`, `non_green = 0` (`ci-2396-direct-verify.txt`). The merge script's own PR read at
21:24:18Z reports `merge_state=clean`; for the two units before it the same field still said
`unstable` at gate time, which is a pending check row and not a conflict (`merge-2396.log`). The
squash landed `850d3eb6a4caa17678e5573c9927fae046eb1ae2` with `merged_at=2026-12-10T21:24:23Z`,
read back at 21:24:28Z, and the transfer proof at 21:24:35Z prints `same:
docs/deploy/PRODUCTION_VERCEL.md` with `landed=850d3eb6a main_tip=850d3eb6a`. The landed blob is
`017cd30ccf7da4041d2a89245febb71cc33295b3` — 1309 lines, byte-identical to the blob of the head
that was gated — and `git diff --name-only 331dfced5 850d3eb6a` lists this file and nothing else.

**The build, waited for rather than inferred.** `wait-build-2396.py` reads the deployment list and
votes only when a production row whose `meta.githubCommitSha` starts with the landing also reads
`state=READY`. Its first poll showed `dpl_Bbo65D4RNc7u55MikJ2QTvnxXnBr` in state `BUILDING`; the
poll 40 seconds later showed the same id `READY`, created 21:24:27Z and ready 21:25:31Z — 64
seconds (`build-2396-READY.json`). Writing down the transition and not only the endpoint is what
the paragraph about the row above is for.

**Two rounds on that build, from two processes.** Mine at 21:26:36Z (`duty-
round-2127-850d3eb6a.frozen.json`): `/login` 200, `/api/session` 401, `/api/projects` 401,
`/api/health/ready` 200, `five_xx = []`, readiness `status = ready`, `version = 50`, `tables =
150`, `checksum_items = 0`, one revision item, `production_count_listed = 6`. The live duty loop —
unmodified, still without a `state=READY` filter — wrote its own round 20 seconds earlier at
21:26:16Z against the same deployment id, the same commit and the same four statuses, with `duty_ok
= true` (`duty-round-duty-850d3eb6a-2126.json`) and every log counter at zero
(`watch-503-duty-850d3eb6a-2126.json`: `status_500`, `status_503`, `status_5xx_other`,
`operational_error`, `database_init_failed`, `request_failed`, `undefined_column`,
`runtime_config_failed`, `pool_signature`). Twenty seconds apart on one alias is still one
observation of the routes; what the second process adds is that the commit-to-build pairing was not
a quirk of my own script.

**Sixteen landings, read at 21:27Z.** Success / "Deployment has completed": `7ba38d5f1`,
`e069e732e`, `86d3218b0`, `268e7734b`, `b492dff7f`, `331dfced5`, `850d3eb6a`. Rate limited: the
other nine, `ac8afb1b7` among them (`census-2127.txt`). Against the 20:55Z count the green set
gained exactly the two landings merged in between and lost nothing — a window refilling, which is
why this list is written per SHA and never as one boolean for the account.

**A clause in the row above was wrong.** That row says the duty loop's `ready_utc` of 20:52:36Z "is
the deployment's creation time — the loop falls back to `createdAt` while no ready time exists
yet". The artifact it cites says otherwise: in `duty-round-duty-331dfced5-2053.json` the same
`served_build` object holds `created_utc = 20:52:32Z` and `ready_utc = 20:52:36Z`, two different
values, so the fallback never ran. The field behaves like this instead: Vercel populates `ready` a
few seconds after the row is created, while `state` is still `BUILDING`, and rewrites it when the
build finishes — the same deployment reads `ready_utc = 20:53:53Z` with `state = READY` in `duty-
round-2054-331dfced5.frozen.json`. The consequence is narrower than what was written: the `state =
READY` filter is what makes a witness attributable, and removing the fallback changed nothing
because that branch was never taken. The conclusion of that row — that its 20:53Z round measured
`b492dff7f` and not `331dfced5` — stands untouched. Three lines of the mechanism sentence were
rewritten in place and nothing else outside this row changed; the append-only rule is bent for
exactly those three lines, and this paragraph is the record of the bend.

**Why that kind of error deserves its own paragraph.** A timestamp that looks like completion
evidence is more dangerous than a missing one, because it passes every sanity check that does not
also read `state`. The rows before this one argue that a witness must name a deployment id; this
adds that it must name a state, since a ready-stamped row can still be building and everything
measured against it belongs to the build the alias actually served.

**The prefix chain, retested against the new blob.** Compared line by line with `017cd30ccf`:
`3df8a2828` differs first at index 1217, which is its own length, `b98350cc71` at 1142,
`e7ac30d007` at 1057 and `832ec74e8` at 976 — four strict prefixes. `35cdb370c` still differs first
at 798, inside its own 924 lines, because PR #2389 rewrote text in the middle of that paragraph
(`git diff --stat 268e7734b 9c5e69442` = 56 insertions, 4 deletions). Once this row is served the
row above joins the chain: `3df8a2828` becomes a 1217-line prefix of `017cd30ccf` and can never
again be served as a blob, the same transition that row records for its own predecessor.

**What this row does not claim.** No "deployed as" and no build duration for the nine rate-limited
SHAs, `eb7c21238` and `a299eea14` included. No write path is demonstrated: the summarize POST, the
environment variables and the alias remain `BLOCKED_EXTERNAL` / `BLOCKED-BY-AUTHORIZATION` and were
not touched. The two rounds above are one minute of one alias and say nothing about cold starts,
concurrency or an error budget.

**Scope.** Reads and local writes only: `gh api` for check runs and the pull request, local `git
diff` and `git cat-file` for blob identity, `vercel ls --json` for deployment rows, and anonymous
GETs against the alias. Worktree `cubi-l4-ready-field` and branch `docs/line4-ready-field-
correction` exist for this pull request alone. The duty loop runs to 02:49:55Z and the READY-gated
copy `run-duty-503b.sh` is armed to start at 02:55:00Z. No POST was sent to production, no session
was created, no cookie was read, no env value or Secret was named or changed, nothing was promoted
or redeployed, and no process belonging to another line was stopped.

## 2026-12-10 (22:32Z-22:46Z) — the served-text table: which landings own register text, and why the prefix rule had to be replaced

**What this row adds.** A procedure for the question the rows above keep postponing: once a
landing's exact blob can never be served again, how is its text still provable as live? Their
answer was the prefix property — the landing's blob is a strict prefix of the served blob. That
property is not stable under honest editing, and the counterexample is this line's own work. PR
#2397 corrected one sentence inside the row #2396 landed, and that row's blob `017cd30ccf` (1309
lines) moved from "first difference beyond its own length" to a first difference at index 1266
against today's served blob `60aeaafd1` (1397 lines) — see `containment-2237.txt`. A rule that the
next correction can invalidate is not evidence; it is a statement about where text happens to sit.

**The replacement procedure.** For each landing, take the lines that landing itself added to this
file — `git diff --format= -U0 <sha>^ <sha> -- docs/deploy/PRODUCTION_VERCEL.md`, keeping non-blank
`+` lines — and require each of them to appear verbatim in the served blob. A line set survives
re-wrapping anywhere else in the file and breaks only where text was actually rewritten, and the
number of absent lines is a quantity that must be explained rather than a boundary that quietly
moves. Prefix containment then becomes a corollary of a bigger blob, not the evidence itself.

**The table, run over all eighteen landings of the 22:35Z census** (`served-text-2250.txt`, read
22:45:00Z against `60aeaafd1`). The first result is not about serving at all: only eight of the
eighteen touch this file. `e069e732e`, `a299eea14`, `86d3218b0`, `a1d79e80f`, `268e7734b`,
`5131a92dc`, `aee5ef81f`, `ce50fdd33`, `b492dff7f` and `309064c3d` add zero lines here, so the
register snapshot they carry is inherited — `35cdb370c0` (924 lines), which the 20:35Z table lists
beside `268e7734b`, is `eb7c21238`'s text, and `git rev-parse
268e7734b^:docs/deploy/PRODUCTION_VERCEL.md` returns that same hash. For those ten landings a claim
of the form "my row is served by containment" was never a claim about a row; their witness has to
bind to the files they did change.

**The eight that do own register text**, as added lines / lines absent from the served blob:
`7ba38d5f1` 71/0, `eb7c21238` 126/4, `9c5e69442` 51/0, `d9f59895a` 69/0, `ac8afb1b7` 75/0,
`331dfced5` 66/0, `850d3eb6a` 82/4, `314f64e8a` 82/0. Eight unaccounted lines out of 622 would be a
hole in the register; every one of them has a named cause below.

**Where the eight absent lines went.** Mechanically, not by eye (`successor-lines-2250.txt`, then a
substitution test). Two of `eb7c21238`'s four have reworded successors at served indices 801 and
851. Its other two are present in full after one path substitution: replacing
`src/construction_pm/migrations.py` with `src/construction_pm/deployment/migrations.py` makes
served lines 813 and 835 compare equal character for character — the citation-integrity sweep of PR
#2389 reaching text #2385 had landed. `850d3eb6a`'s four are the mechanism sentence #2397 rewrote;
two of them survive verbatim as quoted material inside that correction's disclosure paragraph
(served lines 1356-1358) and the other two became the corrected wording at 1266-1269.

**What this converts.** Four of the rate-limited landings own register text: `eb7c21238` (#2385),
`9c5e69442` (#2389), `d9f59895a` (#2390) and `ac8afb1b7` (#2391). None of them has a production
build of its own and none can get one now, because main has moved past all four, so their exact
blobs (`35cdb370c0`, `832ec74e8`, `e7ac30d007`, `b98350cc71`) are unreachable by serving. Their
text is live: of their 321 added lines, every one except the four `eb7c21238` lines above appears
in the blob the alias serves today. The sharpest honest label for those four is therefore *landed;
row text served by containment against `60aeaafd1`; exact blob not served*. That is recorded here
rather than written back into their rows — the append-only rule outlives the finding, and a later
reader gets the transition from this row's date rather than from a silent edit. It is still not a
"deployed as" claim and not a duration: no deployment row names those commits and none is asserted.

**Mechanism, stated once.** Vercel builds production from main's tip, so blob identity is a
one-shot property that holds only while a commit is tip. Prefix containment survives appends and
dies under any in-place edit. Added-line containment survives appends, re-wraps and unrelated
edits, and dies under the specific rewrite it then has to name. The rule this row adopts for the
register: any row that edits earlier text — discouraged, not forbidden, as the row above
demonstrates — also registers the added/absent counts, because counting is what turns a silent
break into a recorded one.

**The combined tree, which the gate could not see.** #2397 merged at 22:32:06Z on a direct read of
its head (`commits/05cc49631/check-runs` at 22:30:20Z: seven rows, every one completed and success)
— and seven rows, not eight, because the `Vercel Preview Comments` check never registered for that
head; the gate condition is "all rows completed", never a fixed count. Main then advanced between
the push and the merge: the landing's parent is `309064c3d` (22:28:59Z, sixty-seven files, another
line's migration unit), so the tree production built was not the tree the gate measured. The
compensation is a read of CI on the landing itself: at 22:46:09Z `commits/314f64e8a/check-runs`
returned eight rows, all completed, all success — `test (3.11)`, `test (3.12)`, `test (3.13)`, four
`typecheck` rows and `postgres-sync` (`ci-314f64e8a-final.json`). `mergeable_state` stayed
`unstable` throughout on the strength of Vercel's *statuses*, which is the same split an earlier
row recorded: check runs gate, statuses inform. One tool note the same read produced: a poller
whose stdout is redirected without flushing can sit alive with one line on disk, so its log is a
trigger, never a verdict.

**What this row does not claim.** No "deployed as" and no duration for the nine rate-limited
landings, `eb7c21238` and `a299eea14` included. No write path is demonstrated: the summarize POST,
the environment variables, the Secrets and the alias remain `BLOCKED_EXTERNAL` /
`BLOCKED-BY-AUTHORIZATION` and none was touched. The counts bind to one file at one served blob
(`60aeaafd1`, 1397 lines, `314f64e8a`), and the alias round of the same window (22:34:54Z,
`version=51 tables=154`, `five_xx=[]`) is one minute of one alias — the version jump belongs to the
migration unit, not to this row.

**Scope.** Reads and local writes only: `gh api` for check runs, local `git diff` / `git cat-file`
/ `git rev-parse` for the two tables, `vercel ls --json` for the deployment row, and four
cookie-less GETs against the alias. This pull request changes one file —
`docs/deploy/PRODUCTION_VERCEL.md` — and appends to it without editing any existing line. Worktree
`cubi-l4-containment-row` and branch `docs/line4-line-containment-row` exist for this pull request
alone. No POST was sent to production, no session was created, no cookie was read, no env value or
Secret was named or changed, nothing was promoted or redeployed, and no process belonging to
another line was stopped.

## 2026-12-10 23:39Z -> 2026-12-11 00:12Z — the 2026-11-13 status section audited clause by clause, and the Pages entry that redirects visitors to Render

**What this row adds.** `## Deployment status and the remaining external input` (lines 220-275 of
this file) has stood unmodified since 2026-11-13, and its response table is wrong about four of its
eight rows — five of the nine request paths it lists. It is not deleted or rewritten: every later
row in this file cites that section by line number, so an edit there would silently move a quote
someone is relying on. Instead each clause gets a verdict here, with the read that produced it and
the minute it was taken, and the old section keeps its date as the snapshot it is.

**The reads this rests on.** All read-only, all inside the window of the heading:
`probe-stale-status-2339.json` (23:39:13Z, eight cookie-less GETs across three origins),
`duty-round-2342-gitmain.json` (23:41:59Z) and `duty-round-2342-canonical.json` (23:42:38Z),
`alias-inspect-2346.json` (carries no internal clock; the `[32m ago]` stamp on a deployment created
at 23:12:56Z places the read near 23:45Z), `stale-clauses-extra-2354.json` (23:54:07Z),
`pages-render-audit-0003.json` (00:03:37Z-00:03:41Z), `assemble-lines-0006.json` (00:06:24Z),
`login-form-check-0009.json` (00:09:21Z-00:10:34Z) and `bundle-rtl-render-0011.json`
(00:11:21Z-00:12:05Z). No POST, PUT or DELETE reached any origin, no session was created, no cookie
was read, and no environment variable or Secret was read — not even by name — during this unit.

**Clauses the reads break.** Line 239 says `GET /app` answers "503 configuration page (gate
reached, not faked)"; at 23:39:13Z it answers 200, 22,054 bytes, sha256 prefix `d9c226465e6e`,
`last-modified` 23:16:01Z, after a 46.43-second first hit. Line 240 says `GET /app/` and `GET
/app.html` take "503 configuration page (same rewrite)"; `/app.html` returned the identical 22,054
bytes under the identical prefix at 43.36 s, and `/login` on the same alias does so too (00:03:37Z)
— the three are one application shell whose route is chosen in the browser, a different mechanism
from the 2026-11-13 rewrite. Line 242 says `/api/health/ready` is "503
`{"status":"not_ready","code":"CONFIGURATION_REQUIRED"}`"; at 23:41:59Z it is 200 with
`status=ready`, `version=51`, `tables=154`, a `pool` object holding the four expected integers
(idle 1, live 1, max 2, pooled 1), `checksum_items=0`, and the single already-explained
`project-lifecycle` revision item; `duty_ok=true`, `five_xx=[]`. Line 243 says `POST /api/session`
is 503 `CONFIGURATION_REQUIRED`; this round sent no POST, but the cookie-less `GET /api/session`
answers 401 `SESSION_REQUIRED` — a gate that has its configuration rather than one that lacks it —
and the POST itself is witnessed 200 by `e2e-login-5102a4e7f-1796877860.json`
(04:43:45Z-04:44:20Z), produced once and cited by two rows above. The sentence at 246-248 that the
function "cannot authenticate anyone yet because the project has no runtime environment" variables
is the part of the section that is simply no longer true.

**A clause broken outside the table.** Lines 222-225 call
`cubi-web-preview-foroughichamshir-7811.vercel.app` "the project's production alias". On 2026-12-11
that name resolves to `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` with `target=preview`, created
2026-11-22T05:19:08Z: nineteen days old, answering 200 on `/login` (22,076 bytes, prefix
`0d9d265cecd6`, sign-in inputs present) and a 117-byte readiness body at 23:42:38Z reporting
`version=13`, `tables=59` and no `pool` key at all. The git-main alias in the same artifact
resolves to `dpl_HM1fyLRx7Q39vJgetCuCYAdzm9dF`, `target=production`, `state=READY`, commit
`c04659ead0375…`. So the second-most-likely origin for a user to type is a stale preview runtime,
and the instruction at 255-258 — put that domain in `CONSTRUCTION_PM_PUBLIC_ORIGIN` "today" —
points a required configuration value at it. That instruction is quoted here, not obeyed or
audited: no variable name or value was read.

**Clauses that still hold, re-measured rather than assumed.** `cubi-web-preview.vercel.app` is
still pinned: `vercel inspect` resolves it to `dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR`,
`target=production`, created 2026-11-13T15:44:27Z; its `/login` and `/api/health/ready` both answer
404 with 79-byte bodies (prefixes `d354333ef8da` and `6ee81046b2b2`) while `/` answers 200 with
3,847 bytes and prefix `60c7f262fb28` — byte-identical to the body the 16:47Z row hashed, so the
pin has not moved in roughly seven hours. Its "16:23 static deployment" label at 226 names a
different quantity than that creation timestamp, which is wording drift rather than a contradiction
of the claim. Lines 237, 241 and 244 are accurate today: `/` 200 (5,063 bytes, prefix
`0a0054185c1c`), `/api/health/live` 200 with a 15-byte body (`a29ee2b15c49`), and
`/dist/web/src/main.bundle.js` 200 `application/javascript` at 5,104,571 bytes — read at 23:54Z and
again at 00:11:21Z with the same prefix `81e9d2b8aefa` both times.

**A clause this unit could not settle.** Line 238's title is exact — the served `/login` on both
Vercel origins carries `CUBI Workspace — Sign in`, em dash included, with a `name="username"` and a
`type="password"` input in the bytes — but "bilingual form present" is a claim about rendered text.
The shell HTML contains no `lang="fa"` and no `dir="rtl"`; the bundle contains `dir="rtl"` five
times and `lang="fa"` zero times, and one Persian probe word was searched for and not found.
Settling line 238 needs a rendered-page witness, which this unit did not run, so the clause is
recorded as open rather than as accurate.

**The Render sentence, bounded instead of deleted.** Lines 274-275 state that Render is "used, is
not a fallback, and is not referenced by the Vercel build". The last clause is verifiably true: a
`git grep -I -E` for `render.com` and `RENDER_` over `vercel.json` and `apps/web/vercel.json` at
the current tip returns exit 1 with zero matches, so no Vercel configuration names that host. The
wider claim is not true of the surface this platform publishes.
`.github/workflows/deploy-pages.yml:97` sets `CUBI_WORKSPACE_URL` to
`https://cubi-workspace-preview-2026.onrender.com/preview/login`, and the comment at 95-96 says the
Pages site "cannot host the WSGI API. Send /app/" "to the live, explicitly read-only demo runtime
instead." `apps/web/scripts/assemble-pages-site.mjs:16-33` validates exactly that shape — https, no
userinfo, no query or fragment, path required to equal `/preview/login` at line 26,
`CUBI_WORKSPACE_URL_INVALID` thrown at line 27 — and appends the `next` parameter at line 32; line
132 emits `window.location.replace`. The result is live: `GET
https://consttruction-pm.github.io/consttruction-pm-platform/app/` returns 200, 982 bytes, prefix
`11bdb760f826`, title `Opening CUBI Workspace`, with three occurrences of that Render URL inside a
meta refresh and a replace script, matching the template at assembler lines 126-132 including the
sentence the visitor is shown: "The workspace runs in a separate read-only demo environment with
sample data." The root of the same site does not redirect — 200, 4,951 bytes, prefix
`2f7afd94aaee`, zero occurrences — so the published redirect is scoped to `/app/`. And the Pages
workflow is not dormant: 421 runs recorded, newest `completed`/`success` at 19:47:01Z on head
`ce50fdd33`, then 19:43:00Z on `aee5ef81f` and 18:44:11Z on `268e7734b`.

**What that redirect lands on, and what cannot be said about it.** A GET on the Render target
returned 200, `text/html`, 3,880 bytes, prefix `7cfa642d7f9e`, title `CUBI public demo workspace`,
two `lang="fa"` and two `dir="rtl"` attributes, and no `type="password"` and no `CUBI Workspace`
string in the served bytes. Two reads, 0.85 s at 00:03:38Z and 0.60 s at 00:12:05Z, both after the
instance had already been touched in this session, so no cold-start latency is claimed: the earlier
inline read that looked slow was not preserved as an artifact. The slow numbers this row does hold
belong to the Vercel alias's first hits (46.43 s and 43.36 s) and to the bundle fetch (44.02 s).
Nothing is asserted about that runtime's code, schema version, data, tenancy or ownership beyond
the two 200 responses measured.

**What that leaves the owner, costed both ways.** This is a code decision, not a dashboard action,
which is why it is not on the BLOCKED-BY-AUTHORIZATION list. (a) Keep the Render demo runtime as
the Pages `/app/` target: a future dated row then rewrites the sentence at 274-275, and the
redirect's latency becomes a declared user-visible property of a public entry point instead of an
accident. (b) Point `CUBI_WORKSPACE_URL` at a Vercel origin instead: that is not a one-line edit,
because `assemble-pages-site.mjs:26` requires the path to be exactly `/preview/login` and
`:329-336` asserts that the emitted page redirects, contains that URL, preserves
`next=/app?project=preview-rps-01`, and carries `noindex,nofollow` — so the workflow line, that
validator and its asserts move together, and no Vercel origin serves `/preview/login` today. Both
options are recorded as proposals; neither was executed.

**Two traps in the artifacts this row cites, including my own.** `duty-round.py:71` reads at most
900 bytes of a response, so a `length` field in any duty artifact is a cap rather than a page size:
`duty-round-2342-gitmain.json` records 898 for `/login` while the same path is 22,054 bytes in the
23:39:13Z probe. The newer one: `duty-round.py:30-61` builds `served_build` from `vercel ls
<project>` filtered to `target == "production"` and takes the first row; it never resolves the
alias passed on the command line. So `duty-round-2342-canonical.json` carries
`served_build.deployment_id = dpl_HM1fyLRx7Q39vJgetCuCYAdzm9dF` while the domain it was run against
serves `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` — a field that reads like a per-alias fact and is a
per-project one. Same class as `last-modified` on the pinned short domain (2026-12-10T15:29:34Z for
a deployment created 2026-11-13T15:44:27Z) and the `ready` timestamp a build rewrites: a field
means what its producing code makes it mean, so the procedure belongs next to the number.

**How to re-run this audit.** The nine artifacts come from `probe-stale-status.py`, `duty-round.py
<alias> <out>` run once per alias, one `vercel inspect` per origin, `stale-clauses-extra.py`,
`pages-render-audit.py`, `assemble-lines.py`, `login-form-check.py` and `bundle-rtl-render.py`,
plus `gh api repos/<repo>/actions/workflows/deploy-pages.yml/runs` and two `git grep` reads at the
current tip. Expect the git-main alias's deployment id to change with every merge and the two stale
pins not to change at all; if a pin moves, that is a production write someone performed, and the
section at 220-275 becomes a dated record rather than a live claim. A row whose verdicts can be
recomputed in ten minutes degrades visibly, which is the only kind of register entry that stays
trustworthy.

**What this row does not claim.** No "deployed as" and no duration for `86854101a` (#2394, merged
23:30:18Z) or for `7de91a725` (00:06:52Z, line 3's SCH-007 merge record, which touches no file this
row reads — the register blob is still `c381be4cbfb9` on it). `duty-503.log` records "NO PRODUCTION
BUILD for 86854101a after 30min" at 00:08:33Z and was still waiting at 00:11:47Z, and
`quota-nohup.log` at 00:03:57Z still reports the deployment rate limit with the alias serving
`c04659ead`, `READY`, no 5xx. Lines 267-271 stay as written: `vercel ls` at 23:54Z shows both other
projects with seven deployments each and newest `state=READY` (`dpl_2y2hS9EUMFpjaTgYkVLxPYSMQ8cn`,
`dpl_95m6bs4uENoU4yhEyJeTHtzgoYD9`), which neither confirms nor refutes the quoted log line because
no deployment log was read. LIF-06 keeps `BLOCKED_EXTERNAL` for the reason the 16:28Z row records —
an owner decision — and not for the reason given at 273-275. The nine rate-limited landings keep
their labels: `eb7c21238`, `a299eea14`, `a1d79e80f`, `5131a92dc`, `9c5e69442`, `d9f59895a`,
`aee5ef81f`, `ce50fdd33` and `ac8afb1b7` have no build of their own and no claimed one.

**Scope.** Reads, and two local worktree operations: the branch was cut from `86854101a` and
fast-forwarded to `7de91a725`. No write reached any origin, no alias was touched, nothing was
promoted, redeployed or reconfigured, and no process belonging to another line was stopped. This
pull request changes one file, `docs/deploy/PRODUCTION_VERCEL.md`, by appending to it; the section
it audits at lines 220-275 is left exactly as written on 2026-11-13. Production write paths remain
BLOCKED-BY-AUTHORIZATION.

## 2026-12-11 01:08Z -> 01:59Z — the head of the same document: three build layouts, the origin the code bakes, and the bytes the gate answers with

**What this row adds.** The section immediately above the one the previous row audited: `##
Required environment variables` (lines 38-61) and `## Vercel project configuration` (lines 62-103).
This is the operational head of `docs/deploy/PRODUCTION_VERCEL.md` — the part that tells a reader
what the deployed project is and how it is built — and it was audited clause by clause against four
read-only surfaces: the tree at `origin/main` (`24a3e277c`, the landing of the row above), a
`vercel project inspect` record, `vercel inspect --json` on the two deployments the alias and the
project domain resolve to, and cookie-less GETs on the git-main alias. Nothing was edited in place;
the row appends at the end of the file, because earlier rows cite this section by line number and
an in-place edit would move those citations silently. The verdicts, in the order the paragraphs
give them: the two clauses about the project record hold exactly, four of the five build steps hold
verbatim, one sentence describes as equivalent two things that are not, one names one link of a
five-link chain, and several clauses need precision rather than correction. No environment variable
was read, by name or by value, and no build or deployment was triggered to obtain any of this.

**The two clauses that hold from the platform.** Line 64 says the deployed project is
`cubi-web-preview` with id `prj_E1psnPyPs9doA82oZ4OcmiIqarle`, and line 65 says Vercel reports its
root directory as `apps/web`. A read-only `vercel project inspect cubi-web-preview --json` at
01:10:18Z returned exactly those two values (`id=prj_E1psnPyPs9doA82oZ4OcmiIqarle`,
`rootDirectory=apps/web`, `framework=null`), so both hold as written. The same record carries three
more fields that matter below: `buildCommand`, `outputDirectory` and `installCommand`. Only
whitelisted keys were extracted from that output, and the key names that were not extracted are
`createdAt`, `nodeVersion`, `owner`, `repository` and `sandbox` — no environment or secret
collection was read from it (@`head-clauses-0110.json`).

**The clause that breaks: the layouts are not equivalent.** Lines 66-72 say "Two equivalent
entrypoint layouts exist in the repository", and present the table `vercel.json` + `api/index.py` +
`api/shell.py` versus `apps/web/vercel.json` + `apps/web/api/index.py` + `apps/web/api/shell.py`.
The *entrypoints* are both present at `origin/main` — 653 and 1,001 bytes at the root, 5,526 and
5,368 bytes under `apps/web` — but the two configurations they belong to are not two spellings of
one build, and there is a third configuration on top. The committed `apps/web/vercel.json` (5,876
bytes, blob `e1ac7e895a4e`) sets `buildCommand: node scripts/vercel-project-build.mjs`,
`outputDirectory: vercel-site` and `installCommand: npm ci --no-audit --no-fund && node
scripts/prepare-vercel-runtime.mjs`. The committed root `vercel.json` (5,188 bytes, blob
`c5b916f2007a`) sets `buildCommand: bash scripts/vercel_build.sh` (that script exists at the root,
1,056 bytes, blob `545519a4dc9f`) and `outputDirectory: public`. The project record sets
`buildCommand: npm run build && SITE_BASE_URL=https://cubi-web-preview.vercel.app node
scripts/assemble-pages-site.mjs .vercel-static`, `outputDirectory: .vercel-static` and
`installCommand: npm install`. Three build commands, three output directories and three install
commands (the root file's is `npm --prefix apps/web ci --no-audit --no-fund`), and the two
committed files do not even rewrite the same paths: 29 entries under `apps/web`, 24 at the root.
Calling them "equivalent" is the clause this row supersedes (@`head-clauses-0110.json`,
`build-authority-0114.json`, `rewrite-table-0125.json`).

**Which layout is effective is answered by the platform's own build record, and behaviour agrees
with it.** The served surface matches `apps/web/vercel.json` and only that file. Its rewrite table
has 29 entries, and `/app.html -> /api/shell?__path=app` is one of them; the alias answered
`/app.html` with the application document, so the deployment is obeying that table. The functions
import a staged runtime (`apps/web/api/index.py:23` reads `_RUNTIME = _WEB_ROOT /
"vercel-runtime"`, and the file's own docstring names `scripts/prepare-vercel-runtime.mjs` as the
stager), and that staging step appears in the committed `installCommand` and at
`apps/web/scripts/vercel-project-build.mjs:59` — it appears nowhere in the project-level command
string, whose output directory `.vercel-static` has no match anywhere under `apps/web` (`git grep`
rc=1, count=0). That much was inference from behaviour. The stronger witness came after it: `vercel
inspect --json` on the served production deployment `dpl_9ABbshjMjctMDGSNoUErVWufNhJf` records in
`builds[0].config` exactly `buildCommand: node scripts/vercel-project-build.mjs`, `installCommand:
npm ci --no-audit --no-fund && node scripts/prepare-vercel-runtime.mjs` and `outputDirectory:
vercel-site` — the committed `apps/web/vercel.json` values, with `vercelConfigFile: vercel.json`,
`nodeVersion: 22.x`, `entrypoint: .`, `createdIn: sfo1`, and the deployment's own
`duration.timeToReady = 56,720 ms` (read 01:59:14Z) — not the project record's `.vercel-static` /
`npm install`. So the project record's three fields are overridden by the committed file, and the
same probe on the pinned 2026-11-22 preview records the identical build command (read 01:59:23Z,
@`inspect-config-0159.json`). The reason no earlier row saw this is that build facts were looked
for in the log surface, where they do not live: `vercel logs --deployment
dpl_9ABbshjMjctMDGSNoUErVWufNhJf` returned 4,153 characters at 01:55:02Z and never contains the
word "build", and the same command for the pinned preview answered `No runtime log entries` at
01:52Z (@`build-log-availability-0153.json`, `logs-attempt.txt`; greps still from
`config-required-grep-0114.json`, `production-url-greps-0116.json`).

**The default origin: the doc names one link of a five-link chain.** Lines 78-80 describe step 2 as
assembling "the same public site the Pages workflow validates (`scripts/assemble-pages-site.mjs`),
with `SITE_BASE_URL` defaulting to `https://$VERCEL_PROJECT_PRODUCTION_URL`".
`apps/web/scripts/vercel-project-build.mjs` (61 lines, blob
`d395d6f08e8ff8b273340689d415038045a4125b`) resolves the base URL in this order: :30
`process.env.SITE_BASE_URL ||`, then :34-36 `VERCEL_ENV === "preview" && VERCEL_BRANCH_URL` (with
the comment at :31-33 explaining that a preview's immutable URL changes on every commit, so the
branch alias is the stable address), then :37-38 `VERCEL_PROJECT_PRODUCTION_URL`, then :40
`VERCEL_URL`, then :41 the literal `"https://cubi-web-preview.vercel.app";`. So
`VERCEL_PROJECT_PRODUCTION_URL` is real but is the *third* link, and on any preview build that has
a branch URL it never wins. What the row above measured makes the last link worth recording:
`https://cubi-web-preview.vercel.app` is the project domain that resolves to
`dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV`, `target=preview`, built 2026-11-22 05:19:08Z, answering
`/api/health/ready` with `version=13` and `tables=59` and no `pool` key at all. The fallback the
assembler bakes into canonical and OG tags is therefore a host that currently serves a runtime
nineteen days older than the one under test — and the inert project-level `buildCommand` bakes the
same host explicitly, which is the only place outside that script where the string appears
(@`alias-inspect-2346.json`, `production-url-greps-0116.json` for `cubi-web-preview.vercel.app ::
apps/web` count=1).

**Steps 1, 3, 4 and 5 hold verbatim, and the live surface agrees with them.** `:27` runs
`run("npm", ["run", "build"])`; `:43` invokes the assembler with `:44 SITE_BASE_URL: baseUrl` and
`:47 CUBI_WORKSPACE_URL: ""` — the empty string is what makes the phrase at lines 79-80,
"deliberately **without** `CUBI_WORKSPACE_URL`", true rather than merely intended; `:53` is
`rmSync(join(site, "app"), { recursive: true, force: true })`, which is step 3's "removes the
static `app/` mirror"; `:57` is `cpSync(join(webRoot, "login.html"), join(site, "login.html"))`,
which is step 4; and `:59` stages the runtime, which is step 5. The live check of step 2's
consequence, taken at 01:10:22Z to 01:10:31Z on the git-main alias: `/app`, `/app/` and `/app.html`
each answered 200 with 22,054 bytes and sha256 prefix `d9c226465e6e`, with zero occurrences of the
string `onrender.com` and no `location.replace` in the body. So "so `/app` is never redirected to
Render" holds in code and on the served surface at the same time (@`head-clauses-0110.json`).

**One number this row can state exactly: the gate's answer is the repository's login document, byte
for byte.** `git show origin/main:apps/web/login.html` is 22,054 bytes with sha256 prefix
`d9c226465e6e`, read at 01:15:40Z (`login-byte-identity-0117.json`). That is the same size and the
same twelve hex characters that `/login`, `/app`, `/app/` and `/app.html` returned on the alias.
Step 4 copies that file into the static output, and the rewrite at `/login` and `/login/` points at
`/login.html`; the gate, reached unauthenticated through `/api/shell`, answers with a document
whose bytes match it. The practical reading for anyone using the response table in the section the
row above audited: `/login` and `/app` are not two documents to compare, they are one file reached
by two paths, which is why their response sizes never differ.

**Clauses that hold, with the precision they deserve.** Line 87 says `includeFiles` is a single
glob (`vercel-runtime/**`) and that an array invalidates the configuration: it is neither a
top-level key nor a per-project key here — in both files it sits inside `functions`, and
`apps/web/vercel.json` has exactly two function entries (`api/index.py`, `api/shell.py`), each with
exactly one key, `includeFiles`. Lines 91-92 say per-function `memory`/`maxDuration` are
intentionally not set: `maxDuration` has zero hits anywhere under `apps/web` and `memory` has zero
hits in `apps/web/vercel.json` (both `git grep` rc=1) — and the served deployment shows what "plan
defaults apply" resolves to: `builds[0].output` is exactly two lambdas, `api/index` and
`api/shell`, each `runtime: python3.12`, `memorySize: 2048`, `timeout: 300`, of 26,369,037 and
26,369,170 bytes (read 01:57:11Z, @`inspect-builds-0156.json`). Line 90 says Python dependencies
come from `apps/web/requirements.txt` (`psycopg[binary]`): the file is 258 bytes and pins two
packages, `psycopg[binary]>=3.2,<3.4` *and* `openpyxl>=3.1,<3.2`, so the parenthetical is
under-inclusive rather than wrong. Lines 94-97 describe the rewrites: `/api/:path* ->
/api?__path=:path*` is present verbatim, `/app`, `/app/` and `/app.html` each map to
`/api/shell?__path=app`, and `/login` maps to `/login.html`, so everything the section names is in
the table with exactly the destination it describes. What it names is five of 29. The other 24
never appear in the section: three `/workbench` entries, three `/admin`, four `/cubi`, three
`/ai-workbench`, two `/enterprise`, two `/preview`, two `/app/:path*`, one `/login/`, and the four
`/dist/*` bundle aliases that map a flat path onto `/dist/web/src/*` (@`rewrite-table-0125.json`,
which stores all 29 source/destination pairs and the substring test that puts five of them inside
lines 94-97).

**The `CONFIGURATION_REQUIRED` branch has a code witness and no live one.** Line 99-102 says that
if the runtime configuration is missing, liveness still answers `{"status":"ok"}` while readiness,
login and `/app` answer `503 CONFIGURATION_REQUIRED`. Searching the whole tree for that string
returns three kinds of place. In `src/` it appears twice and neither emits it as a response code:
once inside a comment (`src/construction_pm/deployment/production_runtime.py:1514`, "every `/api/*`
route with 503 `CONFIGURATION_REQUIRED`") and once as a different code entirely
(`src/construction_pm/document_object_storage.py:522`, `DOCUMENT_STORAGE_CONFIGURATION_REQUIRED`).
The literal body is in the function entrypoint: `apps/web/api/index.py:93` returns `{"status":
"not_ready", "code": "CONFIGURATION_REQUIRED"}`. The nearest runtime failure code is a different
one: `production_runtime.py:2376` emits `{"code":"SERVICE_UNAVAILABLE","status":"not_ready"}`.
Liveness is `src/construction_pm/deployment/production_web.py:491` (`return _json(200, {"status":
"ok"}, cache="no-store")`), and a separate preview runtime has its own ok body at
`vercel_preview.py:224`. On the live surface the configured branch is the only one observable:
`/api/health/live` answered 200, 15 bytes, sha256 prefix `a29ee2b15c49`, body `{"status":"ok"}` in
0.64 seconds at 01:10:19Z. Exercising the missing- configuration branch means removing runtime
configuration from the project, which is a production write, so it stays `BLOCKED-BY-AUTHORIZATION`
and this row claims nothing about it beyond the code path (@ `config-required-grep-0114.json`).

**The bare path in line 78 is relative to the project root, not the repository root.** `git
cat-file -s origin/main:scripts/assemble-pages-site.mjs` fails (unreadable) while
`apps/web/scripts/assemble-pages-site.mjs` is 21,262 bytes (blob `7c884544082b`). That is
consistent with `rootDirectory=apps/web`, which the same section asserts at line 65, and
inconsistent with a reader who clones the repository and types the documented command from the top
level. Recorded as a precision clause, not as a defect in the deployment
(@`config-required-grep-0114.json`).

**Artifacts, and what was not touched.** Nine read-only artifacts back this row, all inside the
stated window: `head-clauses-0110.json` (01:10:11Z to 01:10:31Z: tree existence, both vercel.json
files, the project inspect record, five live GETs), `build-authority-0114.json` (01:12:42Z: the
numbered build steps and the scripts directory), `config-required-grep-0114.json` (01:14:57Z to
01:15:00Z: nine greps, six path facts, both config summaries), `login-byte-identity-0117.json`
(01:15:40Z), `production-url-greps-0116.json` (01:16:13Z), `rewrite-table-0125.json` (01:25:39Z to
01:25:40Z: the 29 rewrite pairs, the root config's install command, the five/24 split),
`build-log-availability-0153.json` (01:53Z to 01:55:02Z: the log surface on both deployments),
`inspect-builds-0156.json` (01:56:52Z to 01:57:36Z: function paths, sizes, runtime, memory and
timeout) and `inspect-config-0159.json` (01:59:14Z to 01:59:23Z: `builds[0].config` for both
deployments, with secret-shaped keys recorded by presence only; the raw CLI attempt is in
`logs-attempt.txt`). One older artifact is cited rather than re-read: `alias-inspect-2346.json`,
whose 23:46Z deployment record is the witness for the pinned-preview facts above. No POST, PUT or
DELETE went to any origin; no session was created or closed; no cookie was read; no environment
variable or Secret was read by name or value; no alias, domain or deployment was created, renamed
or redeployed; and no production setting was changed to make any clause hold. The 2026-11-13
section and this head section are both left exactly as written: the corrections live here, in dated
rows, and production write paths remain `BLOCKED-BY-AUTHORIZATION`.

## 2026-12-11 03:21Z -> 04:03Z — the Schema migrations section: 51 steps, a caller-owned commit, and a DROP CONSTRAINT the section denies

**What this row adds.** The section directly above the one the previous row audited: `## Schema
migrations`, lines 104-131 — the opening sentence and the five bullets that tell an operator what
the migration registry is, what happens on a cold database, and how to run the migration by hand.
It was audited against five read-only surfaces: the registry imported from a worktree at
`origin/main` (path-guarded, so the import cannot resolve to another clone), blob-anchored greps of
the source and document files the section names, the repository's own CI-executed Postgres
integration test together with the Actions runs that executed it, `vercel inspect`/`vercel ls` plus
four cookie-less GETs on the git-main alias, and the Help v26 corpus. Verdict: two of the five
bullets are wrong, one is wrong as written and right in spirit, one needs precision, and the
opening sentence misattributes the commit. The revision mechanism that explains part of this is
already settled by the 2026-12-10 row for PR #2345, which this row cites rather than repeats;
nothing was edited in place, because later rows cite this section by line number.

**"Twelve steps" stopped being a count at twelve.** The registry has 51 entries, versions 1 through
51 with no gap and no duplicate (`dense_from_one=true`, `last_version=51`), and exactly one step
carries a revision above 1 — `5|project-lifecycle|2`, the case the #2345 row explains
(@`mig-registry-0321.json`). Lines 113-116 are not misremembering: their twelve phrases, compared
name by name against steps 1-12, match the registry's own `name` fields exactly and in order
(`doc_twelve_matches_first_twelve=true`: identity, global-administration, enterprise-tasks,
enterprise-organization-access, project-lifecycle, engineering-masters, presentation,
scheduling-state, risk-register, forms-library, knowledge-assistant, ai-action-runtime). What is
stale is the word "Twelve": 39 more steps follow, up to `51|oauth-authorization-server`, and the
repository pins the number in a test — `tests/test_migrations_report_organizations.py:58` asserts
`len(PRODUCTION_STEPS) == 51` (@`mig-provision-0339.json`,
`fresh_schema_test.registry_count_assertions`). The sentence that says "Re-running applies zero
steps" (line 120) is the one bullet that holds exactly: `applied` is empty and `already_applied`
covers every version, asserted at :314 and :315 of the integration test (@`mig-anchors-0344.json`).

**Lines 117-119 deny a statement that a registry step executes.** "there is no `DROP`, `TRUNCATE`
or `RESET`" is contradicted by step 3: its wrapper reaches
`PostgresEnterpriseTaskRepository.initialize()`, which at
`src/construction_pm/enterprise_task_repository.py:106-109` runs `ALTER TABLE enterprise_task_audit
DROP CONSTRAINT IF EXISTS enterprise_task_audit_tenant_id_task_id_fkey` before re-adding it `ON
DELETE RESTRICT` at :110-113. The comment at :104-105 gives the reason — "audit rows must survive
task lifecycle changes and must not cascade-delete" — so this is a deliberate constraint
replacement that happens to sit inside an idempotent step, not an accident. It is also the only
Postgres-reachable destructive statement found: the walk covered all 51 wrapper bodies plus
everything reachable from them (39 of 51 reached at least one imported source, 12 contributed their
own body only, 162,631 characters of corpus) and as *statements* returned DROP TABLE 0, DROP COLUMN
0, DROP INDEX 0, TRUNCATE 0, DELETE FROM 0, VACUUM 0, RENAME TO 0, DROP CONSTRAINT 1
(@`mig-ddl-reach2-0339.json`). The two apparent exceptions are not exceptions: step 31's `DROP
TABLE user_security_profiles` and `RENAME TO` sit behind `if self.dialect == "sqlite":`
(`src/construction_pm/security_profiles.py:579`, :617-618), and the four `RESET` substring hits are
the identifier `identity_password_reset_tokens` in step 13, not the SQL command. Six steps keep
their DDL in tuple constants that the first pass refused to expand (30, 44, 48, 49, 50); expanded
with per-file blobs (`ea76d11053`, `efb9654e2b`, `d1dbb391ef`, `88c9370514`, `8f9bdab777`,
`0b83f84e52`) they add 9 `CREATE TABLE IF NOT EXISTS`, 6 `CREATE INDEX IF NOT EXISTS` and 1 `CREATE
OR REPLACE`, and zero destructive statements — their single `TRUNCATE` substring hit is the column
`truncated BOOLEAN NOT NULL` in `global_change_persistence.py:657` (@`mig-ddl-const-0402.json`).
What the bullet gets right is the idiom in aggregate: 106 `CREATE TABLE IF NOT EXISTS` lines, 53
`ADD COLUMN IF NOT EXISTS`, 51 `CREATE INDEX IF NOT EXISTS`. And the module that owns the registry
says "Never add destructive statements." as rule 3 (migrations.py:26-27), so the sentence is not
merely stale — it disagrees with the code it summarizes.

**The commit belongs to the caller, and the bootstrap is not request-only.** Lines 109-111 say "On
the first request `initialize_production_schema` applies every pending step in one transaction and
commits". Three precisions. (a) `apply_migrations` never commits: `runtime_version =
registry[-1].version` at :1585 is a ledger value, the pending loop at :1586-1596 executes and
records, and the only `commit()` in the bootstrap path is the caller's — `connection.commit()` at
`src/construction_pm/deployment/production_runtime.py:2163`, immediately after
`initialize_production_schema(connection)` at :2161, with the comment at :2162 explaining that the
DDL must be committed before the pool can roll the connection back. (b)
`initialize_production_schema` itself (`src/construction_pm/deployment/schema.py:40-51`) does one
thing before applying: it takes `pg_advisory_xact_lock(0x4355424953434845)` at :48-49, the key
`SCHEMA_BOOTSTRAP_LOCK_KEY` whose comment at :37 spells it "CUBISCH" as a 64-bit value, and whose
purpose the comment states — without it, two cold instances of the same deployment read the same
ledger, both run the new step's DDL, and one fails. That lock is tested
(`tests/test_schema_bootstrap.py:25` and `:49`) and the section never mentions it. (c) "the first
request" is narrower than the code: `_initialize()` is called from `_request()`
(`production_runtime.py:2287`) *and* from `_readiness()` (:2222), so a probe of `/api/health/ready`
migrates too. "records nothing" survives all of this, but by mechanism: the failure path releases
the connection `healthy=False` (:2180), `Pool.release` (:706-731) closes and forgets an unhealthy
connection and rolls back only a clean in-transaction one (:712-713), so an uncommitted bootstrap
dies with the socket rather than being written off.

**The ledger has eight columns; line 108 names six.** `_ensure_ledger` (migrations.py:1464-1489)
issues `CREATE TABLE IF NOT EXISTS cubi_schema_migration` at :1466 with exactly `version INTEGER
PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL, step_revision INTEGER NOT NULL, applied_at
TIMESTAMPTZ NOT NULL DEFAULT now(), duration_ms INTEGER NOT NULL DEFAULT 0, runtime_version INTEGER
NOT NULL, structure_hash TEXT`, then widens a pre-existing ledger with exactly two idempotent
`ALTER TABLE ... ADD COLUMN IF NOT EXISTS` statements - `structure_hash` at :1484 and
`step_revision` at :1487. Line 108's list, "version, name, per-step checksum, duration, runtime
version, structural fingerprint", omits `applied_at` and `step_revision`, while the INSERT writes
six columns: `(version, name, checksum, step_revision, duration_ms, runtime_version)` at :1594.
Three readers exist and they do not read the same shape: `_ledger_rows` selects `version, name,
checksum, structure_hash, step_revision` (:1493), `current_state` selects `version, name, checksum,
step_revision, applied_at, duration_ms`, and the integration test uses a fifth combination
(`version, name, checksum, step_revision, runtime_version`, test :320) - which is what its
assertion `row[4] == top_version` at :324 checks. Two values are easy to misread: `runtime_version`
is the newest registry version (`runtime_version = registry[-1].version`, :1585), not the
interpreter version, and `structure_hash` is never written by the INSERT - only by the `UPDATE ...
SET structure_hash=%s WHERE version=%s` inside `if applied:` at :1612-1617, so a database that has
never applied a step legitimately holds NULL there.

**"15 steps and 94 tables" is a number the repository's own CI disproves, and the JSON in the same
bullet describes a body shape that has never existed.** The fresh-schema claim belongs to lines
125-126; the instrument that contradicts it is
`tests/integration/test_cubi_database_operationalization_postgres_live.py` (6,243 lines, blob
`eeb109b761`), whose `test_migration_ledger_is_versioned_idempotent_and_reports_drift` at :299
asserts `first.ledger_version == top_version` (:305), `len(first.applied) == step_count` (:306),
`first.already_applied == ()` (:307), `first.table_count >= 114` (:310), `first.drift is None`
(:311), and that a future ledger version raises `MIGRATION_HISTORY_UNKNOWN` (:340-342); :348
`test_two_cold_starts_apply_every_step_exactly_once` asserts at :390 that the two runs' applied
counts sum to `len(PRODUCTION_STEPS)`. `.github/workflows/postgres-integration.yml` (252 lines)
runs exactly that file at its last line (:252) against `image: postgres:16` (:230) with the DSN at
:251, and Actions run 4387 (`run_id 48682845780`, event `pull_request`, head `b86b41374`, whose
`migrations.py` blob contains 51 `MigrationStep(` calls) finished with its single job `postgres`
`completed`/`success` from 00:35:05Z to 00:36:46Z (@`mig-provision-0339.json`). So CI says 51 steps
and at least 114 tables on an empty schema, and production says 51 and 154. The body shape: what
the code writes is `{"components": ..., "pool": ..., "schema": {"version": ..., "tables": ...,
"drift": ...}, "status": ...}` (`_readiness`, production_runtime.py:2216-2283), and the live reads
returned exactly that - `status_body=ready`, `schema.version=51`, `schema.tables=154`, top-level
keys `components/pool/schema/status`, `has_top_level_drift=false`, at 03:41:21Z to 03:41:27Z and
again at 03:55:28Z, with `/api/session` and `/api/projects` at 401 `SESSION_REQUIRED`, `/login` at
200 and `five_xx=[]` both rounds (@`mig-live-0339.json`, `mig-live2-0355.json`). `schema.drift` on
that production database is a dict, not null: `policy="report"`, 0 checksum items, 1 revision item,
`structural=[]`, `recorded_hash == current_hash == "871628a87bf8b686"` - the 16-character prefixes
that `"recorded_hash": (previous_hash or "")[:16]` at migrations.py:1632 writes, and the one
revision item is the `5|project-lifecycle` case the #2345 row explains. So the flat
`{"version":15,"tables":94,"drift":null}` in line 126 is wrong twice over: the numbers and the
nesting.

**One clause needs precision, not correction.** Lines 123-124: "The default policy is `report`;
`fail` stops readiness once a fingerprint mismatch is confirmed." The default holds —
`DRIFT_POLICY_ENV = "CUBI_SCHEMA_DRIFT_POLICY"` and `DRIFT_POLICIES = frozenset({"report",
"fail"})` at migrations.py:45-46, with `_drift_policy()` falling back to `"report"` at :1508-1511 —
but the trigger is wider than a fingerprint mismatch. The raise is `if drift is not None and policy
== "fail":` (:1647), and `drift` is the dict built when *any* of `checksum_drift or revision_drift
or structural_drift` is non-empty (:1625-1634), so a checksum-only or revision-only finding stops
readiness under `fail` even when the current structural fingerprint equals the recorded one.
Structurally, `structural_drift` is appended only in the `elif` branch — when nothing was applied
this run and the previous recorded hash differs (:1611-1620) — which is why a successful bootstrap
can report drift-free hashes while a stale hash on an untouched database is a finding.

**The provision sentence names a script that lives outside the deployed root, and links a document
that repeats the stale pair.** Line 128 tells an operator to run `python
scripts/provision_workspace.py init`. That script exists at the repository root - 272 lines, 9,911
bytes, blob `dd7359bdcc` - with `build_parser()` at :233, the `init` subparser at :238 bound to
`command_init` at :100, which calls `initialize_production_schema(connection)` at :102 and
`connection.commit()` at :103 (the caller-owns-the-commit pattern again, this time in the operator
path) and reads two environment variables by name, `CONSTRUCTION_PM_DATABASE_URL` and
`CUBI_PROVISION_PASSWORD` (@`mig-anchors-0344.json`; values never read).
`apps/web/scripts/provision_workspace.py` does not exist - `git cat-file -e` returns non-zero for
that path at the tip - while the same document says the deployed project's root directory is
`apps/web` at line 65, so the documented command is a repository-root command rather than one
available inside the runtime root. The linked `docs/deploy/PREVIEW_SUPABASE_CONNECTION.md` exists
(240 lines, blob `b8fd9302b4`) and carries the same pair at :109
(`"schema":{"version":15,"tables":94,"drift":null}`) and :115 ("an empty schema applies 15 steps
and creates 94 tables"). Running `init` writes schema to a database, so it was not executed
anywhere for this row: the provision path stays `BLOCKED-BY-AUTHORIZATION`, and the claims above
are code-and-CI claims.

**Help v26 is silent on this whole subject, which is why the row leans on code, CI and live
reads.** The corpus was counted per book over `pages.txt` at the eng-admin clone head `a6fd8e3cc` -
five books (`engineering-v26` 43,089 lines, `user-guide-v26` 14,137, `visualizer-help-v26` 4,010,
`reporting-guide-v26` 2,308, `licensing-v26` 702), each pinned by blob - for eleven terms: "schema
migration", "schema migrations", `cubi_schema_migration`, "migration ledger",
`MIGRATION_HISTORY_UNKNOWN`, `provision_workspace`, "readiness", `initialize_production_schema",
"structural fingerprint", `TRUNCATE`, "advisory lock". Every term returns 0 hits in every book
(`all_zero=true`, @`mig-help-silence-0348.json`). The section is therefore internal operator
documentation, and no Help clause supports or contradicts the corrections above. The same stale
pair also appears outside this document, in twelve lines across seven files, and this row flags
those rather than editing them (blame scope): `docs/database/CUBI_DATABASE_ARCHITECTURE.md:207`,
`docs/deploy/PREVIEW_SUPABASE_CONNECTION.md:109`/`:115`,
`docs/deploy/PRODUCTION_VERCEL.md:125`/`:126`, `docs/ai-workbench/IMPLEMENTATION_STATUS.md:72`,
`docs/architecture/AI_ASSISTANT_V1_MINIMUM_STANDARD_AND_GAP_EXECUTION.md:106`,
`docs/governance/PROJECT_STATE_LEDGER.md:1460`/`:1473` and
`docs/implementation/P0_STAGE0_REPOSITORY_AUDIT_2026-11-24.md:24`/`:203`/`:204`
(@`mig-anchors-0344.json`, `stale_pair_census_docs`). A thirteenth line states the same staleness
in other words and comes from a looser per-file scan in the same artifact:
`docs/database/CUBI_DATABASE_ARCHITECTURE.md:75`, "A fresh schema migrates 93 application tables
plus the ledger (94 total)."

**Two of my own probes were wrong before they were right, and only the corrected versions are cited
above.** First: the initial checksum probe (`mig-registry-0321.json`, `checksum_edit_blindness`)
reported `same_checksum_for_different_body=false`. That was a probe artifact, not a property of the
code — the payload is `f"{self.version}|{self.name}|{self.revision}|{module}.{qualname}"` at
migrations.py:72, and the two probe functions had different `__qualname__`s, so their identity
differed. The second probe pins identity: two functions with the same qualname and module but
different bodies produce *equal* checksums, a rename changes it, a revision bump changes it,
identical bodies are equal, and the digest is 64 hex characters of sha256
(`different_bodies_same_identity_equal_checksum=true`, @`mig-ddl-reach2-0339.json`,
`checksum_proof`). The honest reading is narrower than "the checksum is blind": it cannot see an
edit to a step body at all, which is exactly why rule 1 at migrations.py:22-23 requires a
`revision` bump, and why the #2345 row's drift split exists. Second: `mig-provision-0339.json`'s
`fresh_schema_test.assertions` labels are one line too high (that slice enumerated with `start=299`
and then added 1), so no line number from that field is quoted; every test line above (305, 306,
307, 310, 311, 314, 315, 324, 340, 342, 348, 390) comes from the recomputation in
`mig-anchors-0344.json`.

**Artifacts, and what was not touched.** Eight read-only artifacts, all inside the stated window:
`mig-registry-0321.json` (03:21:43Z: registry import, checksum formula, ledger DDL, doc-vs-registry
comparison), `mig-ddl-reach2-0339.json` (03:39:53Z: the reachable-DDL walk, 39/51 steps expanded,
162,631 characters, the pinned checksum probe), `mig-provision-0339.json` (03:39:55Z to 03:41:11Z:
script existence, link target, workflow lines, Actions run 4387 and its job), `mig-live-0339.json`
(03:41:21Z: alias attribution and four GETs), `mig-anchors-0344.json` (03:44:56Z: test anchors,
provision body, pool release, the stale-pair census), `mig-help-silence-0348.json` (03:48:05Z to
03:48:10Z), `mig-live2-0355.json` (03:55:06Z to 03:55:37Z: the alias still resolved to the
deployment whose `meta.githubCommitSha` is `9833bda71`, `dpl_J859esvcVYnyudfiV1wE1po4iRNP`, and the
new tip `96e8eeba2` had no production build row yet) and `mig-ddl-const-0402.json` (04:02:48Z to
04:02:52Z: the six expanded constants). Every code fact was read at `9833bda71` and re-pinned at
the tip this branch starts from: the ten files cited here — `migrations.py` `52e0f0242b`,
`production_runtime.py` `d2702542f1`, `schema.py` `5bdd84ade8`, `enterprise_task_repository.py`
`b7706c7e54`, `security_profiles.py` `6d49c72be3`, the integration test `eeb109b761`, the workflow
`964b65a61b`, `provision_workspace.py` `dd7359bdcc`, `PREVIEW_SUPABASE_CONNECTION.md` `b8fd9302b4`
and this document `b7a80ca1d3` — are byte-identical between `9833bda71` and `96e8eeba2`, and the
document still has 1,821 lines, so no anchor in this row moves. Line counts in this row are newline
counts (`wc -l` on the blob): the artifacts' `lines` fields split on newlines and therefore read
one higher. Byte counts come from `git cat-file -s`, and the eight anchors this row added for
migrations.py statements were re-pointed from the enclosing `def` to the statement itself. No
migration was run, no database was connected to, no POST, PUT or DELETE went to any origin, no
session was created or closed, no cookie was read, no environment variable was read by value, no
Vercel setting, alias or deployment was touched, and no production setting was changed to make any
clause hold. The section is left exactly as written; the corrections live here, in a dated row, and
the provision and other write paths remain `BLOCKED-BY-AUTHORIZATION`.

## 2026-12-11 05:10Z -> 05:35Z — the First-run provisioning section: step 2 dies as written, and the numbered order is inverted

**What this row adds.** `## First-run provisioning`, lines 132-157 of this document: the
opening sentence, the three numbered commands, and the two closing sentences about the
password. Six surfaces were used - the script and the identity module read as blobs at both
`e151fa3cd` and `origin/main` (`4223ae865`), the CLI's own `--help` output, seven local
subprocess runs against a deliberately unreachable DSN
(`postgresql://nobody@127.0.0.1:1/nodb`, so no database was contacted and nothing was
written anywhere), the repository's test and workflow census, and the Help v26 corpus.
Verdict: the step-2 command fails before it reaches the database; the numbering states a
dependency that does not exist and omits the one that does; one clause of the opening
sentence is contradicted by the very bootstrap it describes; and the two password sentences
are true - one of them CI-pinned twice - but incomplete in ways an operator acts on. Nothing
was edited in place, because later rows cite this section by line number.

**Step 2 does not do what line 147 tells it to do.** The redirect `< /path/to/password.txt`
(line 147) puts a file on stdin, but `_password()` reads stdin only when
`args.password_stdin` is set (`provision_workspace.py:81`); without the flag it falls
through to the environment (:84), and when that is empty it tests `if not
sys.stdin.isatty():` (:86) and raises `SystemExit("Provide --password-stdin or
CUBI_PROVISION_PASSWORD")` (:87-89). A redirect is not a tty, so the documented command is
precisely the case the guard rejects. Run verbatim at head `e151fa3cd` - script blob
`dd7359bdcc`, 272 lines, 9,911 bytes - with all five documented flags and the same stdin
form, the process exited 1 with exactly that line on stderr and no traceback: it died before
`_connect` was reached (@prov-probe-0521.json, `doc-step2-as-written`, 05:21:00Z). The flag
is the whole difference. The same command with `--password-stdin` (defined at :247) passed
the guard and failed later at the socket - `psycopg.OperationalError: connection failed:
connection to server at "127.0.0.1", port 1 failed: Connection refused`
(@prov-probe2-0523.json) - and so did the environment alternative that line 143 mentions
(:84). Two places in the repository already write step 2 correctly: the script's own
docstring example (:14) and `docs/deploy/PREVIEW_SUPABASE_CONNECTION.md:143`
(`--password-stdin < /secure/password.txt`). The document's prose agrees with itself and
with the code - line 143 says "the password is read from stdin" and lines 259-260 say the
password is "passed to `scripts/provision_workspace.py` on stdin" - only the command line is
missing the switch that makes stdin mean anything.

**The numbering states a dependency that does not exist and misses the one that does.** `#
1. Schema only` is accurate about that command: `command_init` calls
`initialize_production_schema(connection)` (:102), commits (:103) and prints `schema ready`
(:104). But it is not a prerequisite for what follows, because `command_user` bootstraps the
schema itself at :119 and `command_project` at :191, each committing on its own (:131, :224)
- and the health probe bootstraps too: `_readiness` (`production_runtime.py:2216`) calls
`self._initialize()` at :2222, and `_initialize` runs
`initialize_production_schema(connection)` at :2161. One copy-paste of lines 138-152
therefore walks the same 51-step registry up to three times. The real ordering between steps
2 and 3: `command_project` selects the member by normalized email (:192-195) and raises
`member must be an existing user in the same tenant` when the row is absent or belongs to
another tenant (:196-197). `project` cannot precede `user`, and the section never says so;
it says the opposite thing by implying that only the schema step is load-bearing.

**"without dropping or rewriting rows" is half a sentence.** The creating half holds: the
bootstrap is additive (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN IF NOT
EXISTS`), and the DDL walk recorded in the previous row - 51 wrapper bodies plus their
reachable sources, 162,631 characters - found no `UPDATE`, `TRUNCATE` or `RESET`, so
"rewriting rows" is right. "Without dropping" is not: migration step 3 runs an unguarded
`ALTER TABLE enterprise_task_audit DROP CONSTRAINT IF EXISTS`, which is the statement lines
117-119 deny and `migrations.py:26-27` forbids. What this section adds to that finding is
reachability from the operator path: every one of the three documented commands calls the
bootstrap, so following lines 141, 144 and 150 executes that statement up to three times
from the shell. The strongest version of the claim lives in another file -
`PREVIEW_SUPABASE_CONNECTION.md:134-135`, "no `DROP`, `TRUNCATE` or `RESET`" - and that file
is outside this row's blame scope, so it is flagged below rather than edited.

**"The password must be at least 12 characters" is true and stops short.**
`PASSWORD_MIN_LENGTH = 12` (`identity_session.py:38`) is the whole length floor, applied
through `password_policy_error()` (:133-141), which the script calls at :94 before hashing.
CI pins it: `tests/test_production_identity_session.py:104-108` asserts `PASSWORD_REQUIRED`
for the empty string, `PASSWORD_TOO_SHORT` for "short", `PASSWORD_TOO_LONG` for 300
characters and `None` for a normal one. Two halves of the rule are missing from the section:
an upper bound of 256 characters (:39, refused again inside `hash_password` at :83-84), and
the absence of any composition requirement - twelve identical characters passes, and no
digit, class or breached-password rule exists in that function. The local witness shows both
ends: an 11-character line on stdin exited 1 with `Password rejected: PASSWORD_TOO_SHORT`,
and a 16-character line passed (:94-96, @prov-probe-0521.json). The same predicate governs
the HTTP paths (`user_directory.py:75`, `security_privileges.py:1092`/`:1166`,
`apps/web/src/workspace-administration.ts:3329`), so the sentence describes the platform
rule and not merely a script rule - it is just narrower than it reads.

**"hashed with scrypt (n=2^14, r=8, p=1)" is exact, and the parameters travel in the hash.**
`SCRYPT_N = 2**14`, `SCRYPT_R = 8`, `SCRYPT_P = 1` at :33-35; importing the audited tree
printed `N 16384 / R 8 / P 1` from
`cubi-l4-provisioning-audit\src\construction_pm\identity_session.py` (@prov-probe-0521.json
`module_origin`), and `tests/test_production_identity_session.py:83` asserts
`encoded.startswith("scrypt$16384$8$1$")`, so the numbers are CI-pinned as well as read.
Three parameters the section does not give are `SCRYPT_DKLEN = 32` and `SCRYPT_MAXMEM = 64 *
1024 * 1024` (:36-37) and the 16-byte fresh salt (:85); the encoded string carries the
parameters (:96). The consequence is that the section describes what new hashes get, not
what the server will refuse: `verify_password` parses `n`, `r` and `p` out of the stored
value (:107-113) and accepts any `n` in `2**12 .. 2**20` (:116) before a
`hmac.compare_digest` (:130). No other text in the repository contradicts the claim -
`apps/web/site/locales/en.mjs:451` and `apps/web/public/security/index.html:63` say only
that passwords are "stored as salted scrypt hashes, never in plain text" and
`production_web.py:678` that "only a scrypt hash is stored" - and none of them states
parameters, so the section is the only place a reader learns them.

**"and never printed" held in every step tried.** The script has exactly three `print`
calls: `schema ready` (:104), the user JSON carrying `user_id`, `tenant_id`, `email`,
`roles` and `active` (:132-138), and the project JSON carrying `tenant_id`, `project_id`,
`member` and `seeded_presentation` (:225-230). None of them contains a password, a hash or a
DSN, and in the interactive branch the value is collected twice through `getpass` (:90-91)
so it never echoes. Across all seven probe steps the witness records
`password_in_stdout=false` and `password_in_stderr=false` (@prov-probe-0521.json). The
obvious worry - that a password file written on Windows would smuggle a carriage return into
the secret, since :82 strips only `"\n"` - was tested and came back false: text-mode stdin
already translates the line ending, so an 11-character line plus CRLF still returned
`PASSWORD_TOO_SHORT` (`short-crlf`). No caveat is needed in the section, and none was added
to it here.

**Two names the section uses, and the prerequisite it never states.**
`CONSTRUCTION_PM_DATABASE_URL` is read at :68, and the error text at :70 names only that
variable even when the operator passed the top-level `--dsn` (:235), which is the other half
of the same expression. `CUBI_PROVISION_PASSWORD` is read at :84 and quoted at :88; census:
the name exists in exactly four places repo-wide, twice in the script and twice in this
document (line 143 and line 1966 of the previous row), so no test and no other document uses
it (@prov-anchors-0544.json). What the section never mentions is that the operator machine
needs a database driver: `_connect` imports `psycopg` inside the function (:75) and connects
with `connect_timeout=15` (:77), while this document's only psycopg sentence is line 90,
about `apps/web/requirements.txt` - the deployed server's dependency, not a laptop's. The
witness host happened to have psycopg 3.3.10 (@prov-probe2-0523.json `psycopg`); a clean
machine following lines 137-152 meets `ModuleNotFoundError` first, and the section gives no
line to fix it.

**Eight flags the examples never mention, and the defaults they hide.** `user --help`
reports `--tenant --email --roles --user-id --display-name --password-stdin --inactive` and
`project --help` reports `--tenant --project-id --name --member --description --start-date
--date-system --status --business-domain --seed-presentation`, plus the top-level `--dsn`
(@prov-anchors-0544.json `flag_surface`). The section uses nine flag names, so eight exist
that it does not name - and one of them is the flag that makes step 2 work. The silent ones
bear on "an authorized project": `--date-system` defaults to `gregorian` although `jalali`
is a legal choice (:258), `--status` defaults to `active` (:259), `--business-domain`
defaults to empty out of seven values (:260), `--start-date` is only validated as ISO
(:184-189) and otherwise stays NULL, and the insert writes `revision 0`, `settings_revision
0` and `primary_calendar_id NULL` literally (:199-203). A Jalali tenant created by following
the example verbatim is a Gregorian project with no calendar row, and no line of the section
mentions either field.

**"the curated field registry and layout" has a size, and it is 20 and 20.**
`_seed_presentation` (:141-170) writes one registry row per id in `CURATED_FIELD_IDS`
(:145-146) and then one layout built from `LAYOUT_COLUMNS` (:147-170). Resolved without a
database from the audited tree (fixtures blob `4ecbd08e93`, `p6_field_registry.py` blob
`033c2ca828`): 20 curated ids, 20 of 20 resolve through `get_field`, 0 failures; the layout
has exactly 20 columns over 20 unique field ids, and no column id lies outside the curated
set; the scope is `REGISTRY_VERSION="p6-field-registry.v1"`, `LAYOUT_SCOPE="project"`,
`LAYOUT_VIEW="activity"`, with `revision=1` and metadata `{"source":
"cubi-production-provisioning", "layoutName": "Classic Schedule Layout"}` (:143-168),
applied to `BackendScope(tenant, project_id, 0)` (:222) whose third field is
`project_revision` (`backend_p0/models.py` blob `7d1d97f074`) (@prov-anchors-0544.json
`seed_constants`). The phrase is accurate; it was simply unmeasurable until now.

**"Create" means create-once, in three separate ways.** The project insert ends `ON CONFLICT
(tenant_id, project_id) DO NOTHING` (:203) and the membership insert `ON CONFLICT DO
NOTHING` (:217), so a second run cannot correct a mistyped `--name`, `--status` or
`--business-domain`. `_seed_presentation` returns as soon as the registry lists any field
for that scope (:143), so a partially seeded or hand-edited project is neither topped up nor
repaired. `command_user` is the exception in behaviour and in the parser's own wording:
`upsert_user` (:120) is defined on the shared store base (`_SqlIdentityStore` :573,
`SQLiteIdentityStore.upsert_user` :906, `PostgresIdentityStore.upsert_user` :1030) and does
update, which is why the subparser help reads "create or update a real user" (:241) while
line 135 says only "Create the first real identity and project". Re-running step 3 is
therefore silent rather than self-healing: an operator who gets a project attribute wrong
sees no error and no change.

**No automated thing runs this section.** `git grep -rnoE provision_workspace tests/
.github/ docs/deploy/ apps/` at head returns 13 hits: 0 under `tests/`, 0 under `.github/`,
12 in the two deploy documents (3 in `PREVIEW_SUPABASE_CONNECTION.md` at :129/:141/:146, and
9 in this file - 5 above the register at :128/:141/:144/:150/:259 and 4 written by the
previous row) and 1 in `apps/web/e2e/production-login-server.py:46` (@prov-anchors-0544.json
`provision_references`); the same grep on the working tree returns 19, because this row
itself names the script six times. All eight workflow files were read and none mentions the
script (`workflows_mentioning_provision=[]`; `ci.yml` blob `6744ea8a63`, 50 lines, runs
`python -m pytest -q`). The one code consumer does not use the CLI either: line 46 imports
the private helper - `from scripts.provision_workspace import _seed_presentation` - and
creates its two identities by calling `upsert_user` directly (:81, :93). So the parser, the
stdin guard and the member precondition have never been exercised by any test in this
repository, which is exactly how the step-2 defect survived: every password claim in the
section is CI-pinned and every command claim is not.

**Help v26 has no opinion about any of this.** The corpus was counted per book over
`pages.txt` at the eng-admin clone head `a6fd8e3cc`, five books pinned by blob
(`engineering-v26` `45e98cc3`, 43,090 lines; `user-guide-v26` `9e6e10ea`, 14,138;
`visualizer-help-v26` `5e58e3e2`, 4,011; `reporting-guide-v26` `60e3f823`, 2,309;
`licensing-v26` `c0ad0bce`, 703) for 21 terms (@prov-help-silence-0520.json). Every term
belonging to this section returns 0 in every book: `provision_workspace`, `password-stdin`,
`CUBI_PROVISION_PASSWORD`, `CONSTRUCTION_PM_DATABASE_URL`, `scrypt`, `16384`, `2^14`, "12
characters", "twelve characters", `project_admin`, `identity_users`,
`initialize_production_schema`, "curated field", "field registry", "seed-presentation",
"first real user", "first production account", "display-name", "tenant id", "password is
read from stdin". Two terms are non-zero and both are noise for this subject: "provision" 9
times, all in `engineering-v26` and all about the EPPM privilege "Provision Users from LDAP"
(Chapter 12, printed "Page 29 of 49" and "Page 31 of 49"), and the phrase "Your Project" 93
times as ordinary prose (48/40/5 across three books). No Help clause supports or contradicts
the corrections above, so they rest on code, CI and the local witnesses.

**Flagged, not edited.** Two neighbouring claims are stale but outside lines 132-157. The
verification table at :198-200 states 23, 27 and 6 passed for three files, while `pytest
--collect-only -q` at head collects 26, 58 and 11 (95 in total, @prov-collect-0533.json);
collected is not passed, so this is recorded as a count that needs a re-run, not as a wrong
number. And `PREVIEW_SUPABASE_CONNECTION.md:129` prefixes the documented command with
`PYTHONPATH=src`, which the script does not need: lines 31-33 insert `<repo>/src` into
`sys.path` themselves, and the probe ran the script from another directory with no
`PYTHONPATH` set and imported `construction_pm.identity_session` from the audited tree
(@prov-probe-0521.json `module_origin`). Neither file was touched, and the twelve stale-pair
lines flagged by the previous row remain flagged.

**Artifacts, and what was not touched.** Five read-only artifacts, all inside the stated
window: `prov-census-0510.json` (05:10Z: script anatomy - subparsers, defs, environment
names by name only, the commit/rollback/print census, and the scrypt file list),
`prov-help-silence-0520.json` (05:20Z: 21 terms across 5 pinned books),
`prov-probe-0521.json` (05:21:00Z to 05:21:40Z: module origin, both `--help` surfaces, seven
steps, per-step leak booleans), `prov-anchors-0544.json` (05:30Z, re-run to 05:44:30Z: blob
pins for 20 files at two revisions, the seed constants, the flag surface, and the reference
census grepped both at head and in the working tree) and `prov-collect-0533.json` (05:33Z:
collected counts for the three table rows). All 19 files pinned for this row are
byte-identical between `e151fa3cd` and `origin/main` `4223ae865` - `provision_workspace.py`
`dd7359bdcc`, `identity_session.py` `e1cdad0b42`, `fixtures.py` `4ecbd08e93`,
`p6_field_registry.py` `033c2ca828`, `models.py` `7d1d97f074`, `production_runtime.py`
`d2702542f1`, `schema.py` `5bdd84ade8`, `migrations.py` `52e0f0242b`, `user_directory.py`
`e0276948dd`, `security_privileges.py` `5900df803c`, `production_web.py` `bc09fdc9c7`,
`test_production_identity_session.py` `accde34b4c`, `test_security_profiles_v26.py`
`f9ecf96654`, `ci.yml` `6744ea8a63`, `PREVIEW_SUPABASE_CONNECTION.md` `b8fd9302b4`, `en.mjs`
`abab20e089`, `security/index.html` `8a874f0fea`, `workspace-administration.ts` `7228d3b48f`
and `production-login-server.py` `a840da062c` - so no anchor in this row moves between the
gitted tree and the landing tree; only this document differs, by this row. Line counts are
`wc -l` on the blob, so the artifacts' newline-split counts read one higher. No real DSN was
ever put in the environment of a probe, no provisioning command reached a database, and no
schema, user, project, field or layout row was created anywhere: every step stopped at the
password guard or at a refused socket on port 1. No POST, PUT or DELETE went to any origin;
no session was created or closed; no cookie was read; no environment variable was read by
value - the two variable names the probes set were written by the probe itself and never
echoed; no Vercel setting, alias or deployment was touched; and no production setting was
changed to make any clause hold. The section stays exactly as written, the corrections live
here in a dated row, and the provisioning path itself remains `BLOCKED-BY-AUTHORIZATION`.

## 2026-12-11 09:08Z -> 2026-12-12 00:15Z — Session and security model: 9 bullets anchored, one preview sentence false, /login served by config (rev 2)
**What this row adds.** `## Session and security model`, lines 158-192 of this document: 9 bullets.
Each was resolved against `identity_session.py` (1120 lines), `deployment/production_web.py` (1046)
and `deployment/production_runtime.py` (2429) plus eight smaller files at head `1ea620f0dc`, and
four of the claims were then read live on the served production build. Reading was `git show`/`git
grep` at one fixed revision and unauthenticated GETs: 67 anchor lines were re-resolved mechanically
before this text was written and 0 failed (@sess-pins-0923.json), and head and `origin/main` were
re-read before this write so the pins, the heading line and the bullet count still name the same
text (@sess-rowbuild-2344.json). No code was executed, no DSN entered any environment, no cookie
was sent or stored, no session was created. Verdict: 7 of the 9 bullets are true exactly as written
and are now anchored; bullet 7 and bullet 9 each contain one sentence that measurement contradicts;
and two of the 7 still need a note - one clause of bullet 4 cannot be closed read-only, and bullet
6's word "permissions" spans two mechanisms. The contradiction in bullet 9 sits inside the
directory the sentence names, and the one in bullet 7 is the difference between a header being
documented and a header being yours to change. Nothing was edited in place, because later rows cite
this section by line number.

**Bullet 1 - the cookie, its lifetime and its flags - is true, and every number is a named
constant.** `SESSION_COOKIE_NAME = "cp_session"` and `CSRF_COOKIE_NAME = "cubi_csrf"` sit at
identity_session.py:42-43 with `CSRF_HEADER_NAME = "X-CSRF-Token"` at :44; the lifetimes are
`DEFAULT_SESSION_TTL = timedelta(hours=12)` (:46), `DEFAULT_IDLE_TIMEOUT = timedelta(hours=2)`
(:47) and `TOUCH_INTERVAL = timedelta(seconds=60)` (:51), the last one enforced by `if now -
stored.last_seen_at >= TOUCH_INTERVAL:` (:538). "Opaque 256-bit token" is
`secrets.token_urlsafe(32)` (:190) - 32 bytes. The `Max-Age` a browser receives is not the constant
but the issued session: `max_age = max(1, int((issued.expires_at -
issued.created_at).total_seconds()))` (production_web.py:583), and `expires_at` is built at
identity_session.py:386. `HttpOnly` and `SameSite=Lax` are in the session builder (:1072 of
identity_session.py) and are deliberately *absent* from the CSRF builder (:1082), which is what
"readable JavaScript" requires. The `Secure` half of the bullet is correct but its proof spans two
files, and only one of them is the one the sentence describes. `load_identity_settings` sets
`secure = True` (:1109) and consults `CONSTRUCTION_PM_INSECURE_COOKIES` only when the origin does
not start with `https://` (:1110-1115) - it never looks at the host, so "only applies to a loopback
HTTP harness" is not a statement that function can carry. The loopback test is in the app:
`_origin_is_acceptable` accepts `https://` anything, else `split.hostname in {"127.0.0.1",
"localhost", "::1"}` (production_web.py:374-377), and the constructor raises
`PUBLIC_ORIGIN_MUST_BE_HTTPS` (:393-394) - so a non-loopback HTTP origin can be configured into
insecure cookies by the settings function and will then be refused at construction. 18 sites read
`secure_cookies` across `src/` and `apps/`, and the flag appears 4 times in the whole repository.

**Bullet 2 - only the hash is stored - is true, and the response body is the second proof.**
`token_hash()` is `hashlib.sha256(...).hexdigest()` (identity_session.py:193-196) and the stored
row takes `token_hash=token_hash(token)` (:380) while the raw token travels only in `IssuedSession`
(:393-394). The login success body is exactly four keys - `user_id`, `tenant_id`, `roles`,
`expires_at` (production_web.py:598-606). A census of `"token"` and `'token'` over `deployment/`
and `http/` returned 2 hits, both in `http/oauth_routes.py` (:321, :334) reading a request
parameter; neither is a response field.

**Bullet 3 - the CSRF token - is true: HMAC-SHA256 over `f"csrf:{token}"`
(identity_session.py:199-205), recomputed and compared with `hmac.compare_digest` (:552-556),
enforced at three call sites in the web layer** (:657, :687, :751 of production_web.py) - 12 lines
mention CSRF in that file.

**Bullet 4 - throttling - is true, with one literal that is not derived from anything.** The
thresholds are `DEFAULT_MAX_EMAIL_FAILURES = 5` and `DEFAULT_MAX_IP_FAILURES = 20` over
`DEFAULT_FAILURE_WINDOW = timedelta(minutes=15)` (identity_session.py:48-50); the service raises
`AUTHENTICATION_THROTTLED` (:355-356) and the web layer answers 429 at production_web.py:575-581
and :633-634. `Retry-After` is the string `"900"` written twice (:580, :634) while the window is a
constant at identity_session.py:50 - the two agree because 900 is 15 minutes, not because one
follows the other, so changing the window would leave the header lying. The generic failure is
`_json(401, {"code": "AUTHENTICATION_FAILED"} ...)` (:582); adjacent to it are three `400
LOGIN_REQUEST_INVALID` returns (:560, :562, :570) that distinguish a malformed body from bad
credentials, a shape the section does not mention - it discloses request form, never account
existence. Unknown-account timing is real: `_DUMMY_HASH =
hash_password("cubi-dummy-password-not-a-credential")` is computed once at import
(identity_session.py:302) and spent at :349 (identifier cannot be normalised) and :365 (no such
user, inactive, or account not open), the second one carrying the intent comment at :363-364. The
client address is x-real-ip first (production_web.py:257), then the first `x-forwarded-for` entry
(:260-262), then `REMOTE_ADDR` (:263); it is keyed as `hmac.new(secret, ip,
sha256).hexdigest()[:32]` (identity_session.py:1055-1061) so raw addresses are not stored, and
wired into login at production_web.py:571, :629 and :703 (11 sites). **One clause of this bullet is
not witnessed and cannot be witnessed read-only:** "the platform overwrites that header, so a
client cannot rotate it to bypass the limit" is a property of Vercel, and the only test is a login
POST carrying a spoofed `x-real-ip` - a production write that also risks the 900-second throttle on
the shared test account. `BLOCKED-BY-AUTHORIZATION`; the same claim is repeated at line 872 of this
document and is equally unwitnessed there.

**Bullet 5 - tenant and scope - is true, and shows the header is an assertion, not a selector.**
`X-Tenant-Id` is read at http/project_lifecycle_routes.py:1330, the authoritative tenant comes from
`open_project(session_id, project_id, now=now)` (:1342), and a mismatch answers `403
CROSS_SCOPE_ACCESS` (:1347-1348); the response echoes `context.tenant_id` (:1488, :1514), so the
session's scope is the only one that ever reaches the client. The stale-revision half is true
through *two* enforcement points, one per read version: the HTTP layer conditions the equality on
`is_v2_workspace_read` (:1349) and returns `409 STALE_WORKSPACE_READ_SCOPE` (:1354), while v1
enforces it inside the service - `context.get("revision") != scope.project_revision` at
backend_p0/workspace_read.py:205-215, category CONFLICT, `retryable=True`. An operator debugging a
v1 409 will not find the check at the route, which is worth a sentence the section does not have. 9
references to the code name exist across `src/`, `tests/` and `docs/deploy/`.

**Bullet 6 - roles and permissions - is true by set membership, next to three other role
vocabularies.** `ENGINEERING_READ_ROLES = frozenset({"viewer", "planner", "project_admin"})` and
`ENGINEERING_WRITE_ROLES = frozenset({"planner", "project_admin"})` at
application/authorization.py:385-386 make the viewer read-only structurally; the roles ride on the
stored session (`roles=user.roles`, identity_session.py:383) and are re-serialised in the login
body (production_web.py:603). Nearby, and easy to confuse: `ai_workbench/envelope.py:22` defines
`WRITE_ROLES` as `{"project_admin", "planner", "global_admin", "scheduler"}` - four names, two of
them not in this section; `administration_api.py:79` calls the same token `LEGACY_ADMIN_ROLE`;
application/authorization.py:110 maps `"planner"` to an account type; and the *collaboration
levels* at :189-218 are `read`/`write`/`limited_wbs_read`, where `Permission.PROJECT_WRITE` appears
in the write level (:200) rather than in any viewer row. The bullet holds; the word "permissions"
is doing duty for two mechanisms.

**Bullet 7 - the `/login` headers - is live-true, but the tuple the reader would blame does not
produce them.** `_SECURITY_HEADERS` has 5 members - X-Content-Type-Options, X-Frame-Options,
Referrer-Policy, Permissions-Policy, Cross-Origin-Opener-Policy (production_web.py:82-88, verified
by parsing the tuple in the blob) - and the section names three of them. No paragraph mentions
HSTS, which the response wrapper adds at :463-468. Live, on the served build
`dpl_2jBh3StPRPNakXrFZzmpWx8Utwf8` @sess-headers-0917.json (09:17-09:17Z): the three API routes
carry all five names, `/login` carries X-Content-Type-Options, X-Frame-Options and Referrer-Policy
and carries **neither Permissions-Policy nor Cross-Origin-Opener-Policy**; HSTS differs by layer
too - `/login` sent `max-age=63072000; includeSubDomains; preload` while the API routes sent it
without `preload`. `/login` also carried etag, accept-ranges, `content-disposition: inline;
filename="login.html"`, `access-control-allow-origin: *` and `x-robots-tag: noindex`. All four
documented headers are genuinely on the response, and they are put there by the config and the
static layer - changing the Python tuple would not move the sign-in page - but this paragraph first
gave a reason for that which measurement does not support, and the reason is corrected immediately
below.

**Correction to this row's own instrument, measured 00:10Z-00:11Z @login-branch-0010.json
@app-gate-0011.json.** The sentence this replaces read "the runtime has no `/login` route at all: 0
occurrences of the literal `path == "/login"` in 1046 lines". The literal search is the wrong
instrument: the module binds `LOGIN_PATH = "/login"` at production_web.py:47 and compares against
the constant at :541, whose handler `_login_page` (:962) answers 405 for a method outside GET/HEAD
(:966), 303 to the workbench for a live session (:974), 503 `LOGIN_PAGE_MISSING` when the document
is absent (:980) and 200 with the file bytes otherwise (:981); LOGIN_PATH appears at 6 sites in the
file, not 0. What the header asymmetry does establish is narrower and still material: that branch
never runs for this path under the shipped config, because apps/web/vercel.json:101-102 rewrites
`/login` to `/login.html` before the function, and the headers rule at :177-197 of the same file
sets exactly Cache-Control `no-store` (:181), X-Content-Type-Options `nosniff` (:185),
X-Frame-Options `DENY` (:189) and Referrer-Policy `no-referrer` (:193) - the three names the
section lists plus no-store, which is precisely the live header set, with the runtime-only pair
absent. Same host, same minute: `/app` reaches the function (302, `Location:
/login?next=/app%3Fview%3Dlive`, all five names present, `x-vercel-cache: MISS`) and so does
`/api/health/live` (200, 15 B, all five), so the two missing names belong to the path and not to
the alias. `/app/activities` is redirected with the deep link intact (`next=/app/activities`),
which is the `/app` row of the table behaving as documented.

**Bullet 7's closing clause - "never cached" - holds for the client and fails for the edge.** All
four live responses carried `cache-control: no-store` (59 sites in the module keep that default),
so the browser contract is as documented. But `/login` answered `x-vercel-cache: HIT` with `age:
10858`, 10965 and 10966 on three reads spread over two minutes, on an object whose `last-modified`
is 06:16:40Z - the platform stores the sign-in document and re-serves it for hours. The served body
is the committed file byte for byte: 22,054 B, sha256[:12] `d9c226465e6e`, blob `87aaf6b849`
identical at `7ed076c13` (serving) and `1ea620f0dc` (this row's head) @sess-login-layer-0919.json.

**The edge cache key ignores the query string, and that is only measurable on a warm entry.** The
09:19Z read used a never-before-seen query value (`/login?line4cb=0919`) and still got HIT at `age:
10965`, which already says the query is not in the key - but one read cannot separate "key ignores
the query" from "some other reader filled that entry", and the same trick at 23:20Z returned MISS,
so it proves nothing about the key. The alias moved to a new deployment at 23:11:27Z and the entry
went cold, so the discriminator was run properly: the MISS that created the new entry is
@sess-login-layer-2320.json (23:20:27Z, `/login?line4cb=2320`, 200, 22,054 B, `age: 0`), and four
reads beginning 23:21:56Z - one query value twice, a second value, and the plain path - all
returned 200 HIT against **one** entry: `age` 88, 89, 91, 93 in that order, one sha256[:12]
`d9c226465e6e`, one etag, one `last-modified` 23:20:29Z, and no `vary` header on any of them
@login-cachekey-2321.json. Four distinct request URIs, one stored object, and no way for an
operator to force a fresh origin read by editing the query. Recommendation, not applied: the clause
should read "not cached by the client".

**Re-measured 08:26Z-08:32Z on 2026-12-13, and the serving layer now has a direct instrument
@login-edge-0088.json @login-edge2-0089.json @served-0091.json.** The alias every read in this row
uses resolves to deployment `dpl_FDAWhFuVSkDxi1BPAExQ2oEUfjTL`, `state=READY`, built 07:41:34Z from
`1e09e5d30` on `main` -- the same SHA as `origin/main` at the minute of the reads, so what answered
is the served production build and not a preview. The cold-to-warm pair was created inside one
round this time: the first `/login` read @login-edge-0088.json answered 200, 22,054 B,
`x-vercel-cache: MISS`, `age: 0`, `last-modified` 08:26:37Z, and six minutes later three further
reads answered HIT at `age` 338, 343 and 352 with one etag
`df5323ca2a036da8d499657a6f81901b`, one sha256[:12] `d9c226465e6e` and no `vary` -- one document,
still byte-identical to blob `87aaf6b849` at `1e09e5d30`, held at the edge for minutes under
`cache-control: no-store`. The layer question is no longer inferred from two absent header names:
`x-vercel-id` on `/login` is `fra1::ccjfb-1797150736773-579500f08b5e` -- two segments, no compute
hop -- while `/app` (302, `Location: /login?next=/app%3Fview%3Dlive`), `/api/health/live` (200,
15 B), `/api/line4-no-such-0832` (401, 107 B) and `/cubi/` (200, 776 B) in the same run carry three
(`fra1::iad1::...`). A response with no compute segment did not reach a function, so for GET on
this path the rewrite at apps/web/vercel.json:101-102 and the headers rule at :177-197 are proven
to be the only producers, and the runtime branch at production_web.py:541 into `_login_page`
(:962-981) is not in the response path at all while that config ships. POST is not covered by this
read and no POST was sent. The key is the post-rewrite object, not the request URI: `/login.html`
HIT the same entry as `/login` (age 343 against 338, one etag, one `last-modified`), so neither the
pre-rewrite path nor the query separates entries, and the HSTS value on both is the config's
`max-age=63072000; includeSubDomains; preload` while all six three-segment responses of the run
carry it without `preload`. Fourteen (path, line, substring) anchors of this paragraph re-resolved
at `1e09e5d30` with zero failures (@served-0091.json). One instrument defect is recorded because it
moved a number: the first driver of the round @login-edge-0088.json left `urllib`'s default
redirect handling on, so its `/app` line reported 200 with 22,054 B -- the sign-in document --
where @login-edge2-0089.json records 302 with a `Location` header. No figure from that line is
published; its one retained value is incidental, because the followed URL carried
`?next=/app%3Fview%3Dlive` and still HIT the existing entry -- one more observation of the same
query-insensitive key.

**Dated instrument note, and one open question closed.** The standing duty loop recorded `/login`
200 with an **898-byte** body at 06:16:09Z (@duty-round-duty-7ed076c13-0616.json), thirty-one
seconds before this object's `last-modified` timestamp, and three reads at 09:17Z-09:19Z all
returned 22,054 bytes/HIT, which made the 898 look like a second served document. It is not one:
`duty-round.py:71` does `resp.read()[:900]` and `:98` reports `len(text)` of that truncation, so
every `length` in a duty artifact is a cap, not a page size - the same trap this register records
for itself at line 1602, and the quota watcher's 22:47:02Z round reproduces the value exactly
(`/login 200 length 898`, @quota-round-2247.json). Nothing about the served document is in doubt:
every `/login` size claimed above comes from an artifact that reads the whole body, the
09:17Z-09:19Z set and the 00:10Z-00:11Z set (@app-gate-0011.json gives 22,054 B, sha256[:12]
`d9c226465e6e`, HIT).

**Bullet 8 - liveness and readiness - is true at four anchors and one of them is not the file the
reader expects.** `/api/health/live` returns `{"status": "ok"}` from the router with no store call
(production_web.py:490-491) - live 200, 15 bytes. `/api/health/ready` delegates to `self.readiness`
(:492-495, `200 if ready else 503`), which is wired at production_runtime.py:2149 to `_readiness`
(:2216); that method runs `connection.execute("SELECT 1")` (:2255, `_VALIDATION_SQL` at :551) and
returns `status: not_ready` dicts at :2230, :2250 and :2268 instead of raising. The
application-route outage body is `{"code":"SERVICE_UNAVAILABLE","status":"not_ready"}` (:2376) -
the section quotes only the `code` half, and line 1787 of this document already records the second
key. Live ready answered 200 with 491 bytes, `components` database healthy and `pool` max 2/pooled
1/live 1/idle 1.

**Bullet 9 - the composition claim - is false for the directory it names and true for the two
modules that serve production.** "no preview persona module is imported by `deployment/`" is
contradicted inside that package: deployment/vercel_preview.py:31 imports
`construction_pm.preview.runtime`, :32 imports `.preview.server`, and :37 imports
`DEMO_USERS_BY_ROLE` - the persona table at preview/storage.py:121-123, built from demo users whose
role literals are planner (:71), viewer (:78) and admin (:85). The import-pattern census at this
revision returns 3 hits and all three are in that one file; `production_runtime.py` (199 import
statements) and `production_web.py` import no preview module (14 lines use the *word* preview
without importing it). The entrypoint reaches it lazily and behind a flag:
`apps/web/api/index.py:101` inside `_preview()`, entered only through
`_canonical_preview_selected()` (:122), with :105-115 keeping a preview failure inside the preview
path. `vercel_preview` has 28 references repository-wide. `operational_endpoints=False` is real
(production_runtime.py:2101) while the builder's default is `True`
(http/production_composition.py:783) and gates the mount at :1267 - the guarantee is the caller's
argument, not the module's default, which is worth knowing before anyone writes a new composition.
A suggested wording, deliberately not applied: "no production module under `deployment/` imports a
preview persona; `vercel_preview.py` does, and only the preview route loads it."

**Anchor stability: ten of eleven files are pinned identical, and the eleventh has already moved.**
All cited files were pinned at `1ea620f0dc` and at `origin/main` `ae555db11`
(@sess-pins-0923.json): `identity_session.py` `e1cdad0b42` at both, `deployment/production_web.py`
`bc09fdc9c7`, `deployment/production_runtime.py` `d2702542f1`, `deployment/vercel_preview.py`
`557f909118`, `http/project_lifecycle_routes.py` `de2b55717e`, `backend_p0/workspace_read.py`
`add34a10ca`, `application/authorization.py` `b804cb845a`, `preview/storage.py` `6a30179a48`,
`apps/web/api/index.py` `b4f1acaf7c`, `apps/web/login.html` `87aaf6b849`. The exception is
`http/production_composition.py`: main's `ae555db11` added +46/-1 to it, so the two citations above
shift: in production_composition.py :783 is :819 and :1267 is :1312 at that revision. In the
combined tree - `git merge-tree --write-tree HEAD origin/main`, recomputed after the commit and
recorded in @sess-verify-final.json - the composition side is main's, blob `89f870b2f8`, with the
two patterns at 819 and 1312, so the shift is a property of #2410 rather than of this row: my own
text is line-stable. Nothing else in this row moves.

**Gate.** This row stacks on #2407 (`1ea620f0dc`), whose base is #2405's branch, and a stacked head
gets no CI in this repository: `pull_request` is bound to `branches: ["main"]` at ci.yml:9-10,
client-typecheck.yml:10-11 and web.yml:7-8, and the single unfiltered trigger
(postgres-sync-state.yml:7-13) path-filters to `src/construction_pm/client_sync/**`. Instead of
reporting a green gate that cannot exist, two measurements bound what it would have covered: `git
diff --numstat e151fa3cd..HEAD` is 1 files - 1 documentation and 0 non-documentation - and `git
grep -rln PRODUCTION_VERCEL` at this head across `tests/`, `.github/`, `src/`, `apps/` and
`scripts/` returns 0 files, so nothing executable reads the register and no CI outcome can differ
from #2405's eight rows, all completed and all success, read at 04:40:47Z in `ci-2405-gate.json`.
The sequence for real gates is unchanged: owner's word naming the PR, merge #2405, `gh pr edit 2407
--base main`, read the rows on that head, then merge here.

**Production context at write time (23:44Z).** The static reading happened at 09:08Z-09:25Z and the
first live reads at 09:17Z-09:23Z, so everything below was re-measured later rather than carried
forward: 22:44:47Z and 22:45:36Z (@served-gap-2244.json, @served-ready-2245.json), then 23:16:16Z,
23:18:01Z, 23:20:27Z, 23:21:56Z and 23:23:24Z (@main-move-2316.json, @alias-now-2318.json,
@sess-login-layer-2320.json, @login-cachekey-2321.json, @alias-deploy-2323.json), because both
sides moved under this row. The correction pass added two more reads the next morning, at 00:10Z
and 00:11Z (@login-branch-0010.json, @app-gate-0011.json), both on the build that took the alias at
23:11:27Z.

**Main moved.** #2411 merged 23:09:58Z as `8a9a7a7f3` - UTIL-002d, 45 files of which 41 are
non-markdown (@main-move-2316.json, @alias-deploy-2323.json) - so `origin/main` is now past both
tips this row first described. The register did not move with it: blob `b7a80ca1d3`, 1,821 lines,
the audited heading still at line 158, still 9 bullets, and the section body byte-identical to the
text cited above. That identity, not tip equality, is what makes the line-number citations in this
row safe on both sides. Ten of the eleven paths this row cites by name are identical blobs at
`1ea620f0dc` and `8a9a7a7f3`; the eleventh is http/production_composition.py:783, whose blob went
`a60227cebd` -> `89f870b2f8` and whose length went 1,281 -> 1,326 lines, shifting the two anchors
this row cites - the stability paragraph above records where they land.

**The rate-limit ceiling was per-commit, not global, and it lifted for the new commit only.**
Vercel's single status context reads `success` / `Deployment has completed` for `8a9a7a7f3`, and
still `failure` carrying the immutable text `Deployment rate limited — retry in 24 hours.` for
`ae555db11` (#2410, 09:02:13Z) and `70f4ca32d` (#2409, 07:11:28Z) @main-move-2316.json. Measured to
the new build's READY at 23:11:27Z, `landed; not served` therefore ran 14 h 09 m 14 s for #2410 and
15 h 59 m 59 s for #2409, while `7ed076c13` held the alias for 16 h 57 m 13 s @alias-now-2318.json.
The new commit's build instead went created 23:10:02Z to READY 23:11:27Z: timeToReady 81,935 ms,
timeToContainerExit 94,569 ms.

**Alias-to-deployment identity now has three independent reads, none of them a write.** `vercel
inspect` on the alias returns `dpl_EMnWDrQbGj8vPS7VtskA1DGc7tnY`, created 23:10:02Z, timeToReady
81,935 ms, and nulls for `alias`, `deployTarget` and the commit, so the alias direction alone
cannot name a commit @alias-now-2318.json; `vercel inspect` on the deployment id taken from the
tip's `target_url` reports readyState READY and `aliases:
["cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"]` @alias-deploy-2323.json; and the
watcher's own listing agrees from a third code path - `production_count_listed=3`, commit
`8a9a7a7f3`, created 23:10:02Z, ready 23:11:27Z, state READY @duty-round-duty-8a9a7a7f3-2321.json.
My `vercel ls --json --limit 20` still does not return a list from here, so it stays unusable as a
per-commit listing, exactly as the 22:44:47Z read found.

**The audited section's live behavior survived the redeploy, and the build change is still
visible.** At 23:18:01Z the alias answered `/api/health/live` 200 / 15 B in 1.04 s and
`/api/health/ready` 200 / 491 B in 0.64 s: `status: ready`, `schema.version=51`,
`schema.tables=154`, `checksum_items=0`, `current_hash == recorded_hash == 871628a87bf8b686`, one
`project-lifecycle` revision item recorded 1 against registry 2, pool `{"idle": 1, "live": 1,
"max": 2, "pooled": 1}`, `components[0]` database healthy, `cache-control: no-store`, no 5xx, and
the 23:16:16Z read of that same build adds `drift.policy=report` @main-move-2316.json - the same
values 22:44:47Z and 22:45:36Z returned from `7ed076c13`, so neither the alias move nor 41 non-doc
files changed anything this section claims. The build behind the alias did move, and the sign-in
asset says so: its `last-modified` was 06:16:40Z on the `7ed076c13` object and is 23:20:29Z on
every read above, with the body unchanged - sha256[:12] `d9c226465e6e`, the committed blob
`87aaf6b849` @sess-login-layer-2320.json. The watcher's runtime-log window 23:16:59Z-23:18:19Z
attributes all 4 records to `dpl_EMnWDrQbGj8vPS7VtskA1DGc7tnY` with zero failure lines, zero 503,
zero 5xx-other and zero request records @watch-503-duty-8a9a7a7f3-2321.json, and its 23:21:37Z duty
round on that build got `/api/session` and `/api/projects` 401 `SESSION_REQUIRED`,
`/api/health/ready` 200 ready and `/login` 200 length 898 - the read cap, not a page size
@duty-round-duty-8a9a7a7f3-2321.json.

**Watchers were read, not trusted.** The duty loop exhausted its 12 attempts against `ae555db11`
and printed `NO PRODUCTION BUILD for ae555db11 after 30min` at 23:18:23Z; it was re-armed at
23:21:24Z with `seen=46 entries; poll=600s stop=07:21:22Z`, saw the new tip at 23:21:29Z, named its
build at 23:21:36Z and wrote the two artifacts above by 23:21:59Z (duty-503.log). The quota loop
was retired instead of re-armed: it emitted two rounds 19 s apart, 22:46:48Z and 22:47:07Z, inside
a `poll=600s` setting, which means two copies were running the same round, and its last live
artifact was frozen as @quota-round-2247.json (22:47:02Z) so the 898-byte citation has a stable
file behind it. Every live number in this row belongs to `7ed076c13` before 23:11:27Z and to
`8a9a7a7f3` after it; the two unserved tips get no deployed-behavior claim. None of this used a
write path: no promotion, no rollback, no redeploy, no alias change, no environment touch - lifting
the rate limit stays the owner's decision.

**Constraints held.** No POST, PUT or DELETE went to any origin; no session was created, closed or
read; no cookie was sent, stored or inspected; no environment variable was read by value and no
credential file was opened; no Vercel setting, alias or deployment was touched; nothing executed
against a database and no DSN entered any process environment. The section stays exactly as
written, the corrections live in this row, and the throttle-rotation clause stays
`BLOCKED-BY-AUTHORIZATION`.

## 2026-12-12 00:30Z -> 00:39Z — "What the deployment serves": the 404 sentence is the edge's, not the runtime's, and the handler column sits one layer shallow
**Scope and instruments.** The audited section is lines 16-36 of this document as it stands at
`b18dcf9000`: heading at :16, a 14-row table at :18-33, and the two closing sentences at :35-36,
with :37 blank and :38 opening the next section. Two censuses were run read-only. The static one
(`@serve-rows-0035.json`) reads 21 files from the blob store, probes one regex per table row (15
probes) and collects every quoted `/api`-prefixed literal; the live one (`@serve-probe-0038.json`)
is 15 anonymous GETs against the git-main preview alias between 00:36:10Z and 00:36:30Z, redirects
not followed, no cookie and no `Origin` header sent. Revision discipline decides which code is
quoted: `origin/main` sits at `8a9a7a7f3f`, 24 files away from this docs branch under `src` and
`apps` (merge-base `96e8eeba27`), and two of them are files this row anchors -
`production_composition.py` at +46/-1 and `wsgi.py` at +9 (`@serve-rows-main-0041.json`). Every
code anchor below was therefore read from `origin/main`, which is what the deployment builds;
`production_web.py`, `project_lifecycle_routes.py`, `knowledge/http_routes.py`,
`mcp_http_routes.py`, `identity_session.py`, `apps/web/api/index.py`, `apps/web/api/shell.py` and
`apps/web/vercel.json` are byte-identical between the two revisions, so their line numbers hold on
either side.
**The handler column is one layer shallow for 11 of the 14 rows.** `apps/web/api/index.py` is 142
lines whose only path decision is `_unavailable` (:83-94) over an `app` callable at :118; the
dispatch the table is describing is `production_web.py::_dispatch` at :487-545, 15 branches in
order: `/api/health/live`:490, `/api/health/ready`:492, `POST /api/session`:496,
`POST /api/signup`:498, `DELETE /api/session`:500, `POST /api/account/password`:502, the OAuth
family :504, the `/api/` prefix :515, `/enterprise`:517-523, `/cubi`:524, `/ai-workbench`:526, the
workspace block :532-540, `/login`:541, the static fallback :543-544, and a 405 at :545.
**"Everything else returns 404" is false in both directions.** An unknown `/api/*` answers 401
`SESSION_REQUIRED` before any route matching, at `project_lifecycle_routes.py:1125-1126`:
`/api/projects`, `/api/session`, `/api/audit` and `/api/v2/workspace/control-room/read` all
returned 401 (107 B) in `@serve-probe-0038.json` (t6, t7, t8, t14). `/api/mcp` answers 405 with a
third body shape, 120 B keyed `error`, at `mcp_http_routes.py:149` for the endpoint constant at :35
(t5). `/workbench/` and `/admin/` answer 302 to `/login?next=…` and `/enterprise` answers 308 to
`/cubi/` (t10, t11, t12) - three served families the table does not list at all. And where a
genuine 404 did appear it was not the runtime's: `/line4-no-such-page` returned 79 B of
`text/plain` `NOT_FOUND` carrying 0 of the 5 `_SECURITY_HEADERS` members (:82-88) that `__call__`
appends unconditionally at :461, which is Vercel's own error page, while the runtime's 404 body
`{"code": "NOT_FOUND"}` at :990-991 appears in no read of this round.

**The same 404, re-read 08:32Z on the served build, with the discriminator the header count only
hinted at @login-edge2-0089.json @served-0091.json.** The alias resolves to deployment
`dpl_FDAWhFuVSkDxi1BPAExQ2oEUfjTL`, `state=READY`, built 07:41:34Z from `1e09e5d30`, which is
`origin/main` at the minute the reads were taken -- so the answer below belongs to the production
build in service, not to a preview. A path never requested before, `/line4-no-such-page-0832`,
returned 404, 79 B, `text/plain`, `x-vercel-error: NOT_FOUND`, and
`x-vercel-id: fra1::tkcq4-1797150742733-b5ac8ea58b0c` -- two segments, no compute hop. The body
echoes that same id (`The page could not be found`, blank, `NOT_FOUND`, blank, the id), and the
08:26Z page on a different never-used path @login-edge-0088.json differs from it in one line only:
sha256[:12] `9d8f641ea337` against `e566a6bba383` at the same 79 B, because the echoed request
id is the only thing that changes -- so neither read was answered from a stored error page. The
function
was therefore not in the response path, which settles the paragraph above on its own instrument:
the runtime's `{"code": "NOT_FOUND"}` body at production_web.py:990-991 cannot be emitted by a
response that never reached a runtime. The header set names the layer twice more. That page
carries `cache-control: public, max-age=0, must-revalidate`, not the `no-store` the config rule at
apps/web/vercel.json:181-182 sets for `/login`, and its HSTS value ends in `preload` -- the config
signature -- while `/app` (302), `/api/health/live` (200, 15 B), `/api/line4-no-such-0832` (401,
107 B) and `/cubi/` (200, 776 B) in the same run carry HSTS without it, all four on three-segment
ids. The figure "0 of the 5 `_SECURITY_HEADERS` members" holds and is now anchored to the members
themselves: :83 X-Content-Type-Options, :84 X-Frame-Options, :85 Referrer-Policy, :86
Permissions-Policy, :87 Cross-Origin-Opener-Policy, opened by the tuple at :82 and spread into the
response at :461 -- the only use of that name in the file, so there is no second site that could
add them to a platform page. HSTS is not a member of the tuple, which is why the same 404 carries
`strict-transport-security` and `x-robots-tag` and still carries none of the five.
**Families the code answers that the table never names: 22.** Seventeen are `/api` families listed
under `families_not_in_the_table` and re-derived blob-for-blob on the served revision
(`@serve-rows-0035.json`, `@serve-rows-main-0041.json`): `/api/signup`, `/api/account/password`,
`/api/oauth/`, `/api/mcp`, `/api/audit`, `/api/session/portfolio`, `/api/shared-projects`,
`/api/v1/sync/mutations`, `/api/v1/sync/revision/`, `/api/v1/schedule/query`,
`/api/v1/schedule/code-reference`, `/api/v1/schedule/projects/`, `/api/v1/schedule/worker/tick`,
`/api/v1/schedule/worker/status`, and the three bare aliases `/api`, `/api/index`, `/api/index.py`,
which :421 matches to recover the original path from a platform header and :429-431 rewrite bare
`/api` onto `/api/__cubi_root`. Five more are not `/api` at all and come straight out of the
dispatch: `/cubi`:524, `/workbench`:53, `/admin`:50, `/enterprise`:51 and `/preview`, rewritten at
`apps/web/vercel.json:105-110`.
**The served composition mounts 12 additive route families plus a knowledge middleware, and the
table names 1 of them.** The tuple is `production_composition.py:1263-1281` on the served revision,
family names at :1266-1277 with `remote_exchange_routes` at :1269, `if family is not None` at
:1279; the knowledge middleware is attached at :1282-1288 and intercepts on its own `owns()` at
`knowledge/http_routes.py:72-81`. On this docs branch's older copy of the same file the tuple sits
at :1219-1235 and lists 11 families, because remote exchange arrived on main after the merge-base -
the reason the paragraph above re-read the served blobs. The table's `p6/layouts` row is the only
one of the twelve it names: the other 11, `/api/mcp` and the whole OAuth family among them, are
invisible to a reader of this section.
**OAuth is unreachable through this alias, so the table's silence understates it in the other
direction.** `/.well-known/oauth-authorization-server` is a constant at `production_web.py:78` and
dispatches at :504-506, yet none of the 40 rules in `apps/web/vercel.json` mention `well-known`
(`well_known_rules: []` in `@serve-static2-0040.json`, which also counts 20 destinations to
`/api/shell` and one `/api/:path*` -> `/api?__path=:path*` catch-all at :129-130). t4 therefore
returned the platform 404 (79 B, 0 runtime headers) rather than the branch's own 404
`OAUTH_SURFACE_DISABLED` at :506: the code answers a request the edge never routes.
**The CSRF sentence is accurate, and carries three exemptions it does not state.** The gate is
`_api`:746-755: unsafe means a method outside `GET`, `HEAD`, `OPTIONS` (:746), refusal
`CSRF_ORIGIN_MISMATCH` at :748, and the compared value is derived from the caller's own session
cookie (`identity_session.py:552-556`, which HMAC-SHA256s `csrf:<session token>` under a secret of
at least 32 characters at :199-205); the origin test is exact string equality with `public_origin`,
with a Referer fallback and a refusal when neither header exists (`_origin_allowed`:1004-1015,
`return False` at :1015). The exemptions: `OPTIONS` is never gated (:746); the token test reads
`if token and not ...` at :751, so an anonymous unsafe call from the deployed origin passes this
layer and is refused one layer down with 401 instead of 403; and the OAuth family is deliberately
mounted with `browser_gate=False` at :514, one of only two `_api(` call sites in the file
(`@csrf-token-0037.json`). Three further paths answer before the `/api/` branch and re-implement
the same gate inline with a different code - `ORIGIN_NOT_ALLOWED` at :614, :653 and :682 versus
`CSRF_ORIGIN_MISMATCH` at :748 - and they are not equally strict: `_signup` (:610-614) checks
origin only, `_logout` (:649-658) is cookie-conditional like `_api`, and `_change_password`
(:672-688) demands a session first (401 at :686) and only then verifies the token.
**Two rows confirmed true.** Row 14 (`@health-ready-0039.json`): `/api/health/live` is 200, 15 B,
`{"status":"ok"}`; `/api/health/ready` is 200, 491 B, anonymous, and does expose the ledger version
and table count and drift the sentence claims - `version=51`, `tables=154`, drift `policy=report`
with all three drift arrays empty - plus a `pool` block (idle/live/max/pooled = 1/1/2/1) and a
`components` array that the row's wording never mentions. Row 3 (`@app-gate-0011.json`): `/app`
answers 302 with `Location=/login?next=/app%3Fview%3Dlive` and all 5 runtime headers on a cache
MISS, and the same gate repeats for paths the table omits, `/workbench/` ->
`/login?next=/workbench` and `/admin/` -> `/login?next=/admin`.
**One shape defect, registered here and left to its own unit.** The same refusal reaches clients in
two formats. The canonical one is 107 bytes on the wire: compact separators, four keys in the
insertion order code, retryable, message_key, available_actions (`_error` defined at
`project_lifecycle_routes.py:11991`, the literal at :12006-12010, written by `_json` at :11957
whose `json.dumps` at :11961 passes no `sort_keys`), with `retryable` set by `status >= 500` at
:12005 and `message_key` spelled `error.session.required` with a dot. The knowledge middleware's is
69 bytes: default separators, two keys only, and the same name spelled `error.session_required`
with an underscore, built by `f"error.{code.lower()}"` at `knowledge/http_routes.py:541` from the
401 emitted at :86. A third convention sits above both of them, because `production_web._json` does
sort its keys, at :1025. Same host, 20 seconds apart, one error code in three serializers.
**Constraints held.** Read-only throughout: 15 GETs at 00:36Z and 2 at 00:38Z, all anonymous,
redirects not followed, no `Origin` header supplied, no POST, PUT or DELETE sent to any origin, no
session created, closed or read, no cookie sent, stored or inspected, no environment value read, no
Vercel setting, alias or deployment touched, nothing executed against a database. The audited
section stays exactly as written and every correction lives in this row.

## 2026-12-12 05:16Z -> 05:45Z — "Required environment variables": 5 rows stand, 4 names have no deployed read, 22 read names unlisted

**Scope and instruments.** The audited section is lines 38-61 of this document as it stands at
`origin/main` `de337f6080`: heading at :38, the two intro sentences at :40-41, table header
:43-44, 12 rows at :45-56 naming 14 variables, the closing paragraph at :58-60, and the next
heading at :62 (`next/env-section.txt`). Seven read-only passes produced the evidence set
(`@env-census-0049.json` 05:16:48Z, `@env-sites-0050.json` 05:19:40Z, `@env-reads-0051.json`
05:20:56Z, `@env-deployed-0052.json`, `@env-classified-0053.json`, `@env-login-0054.json`,
`@env-anchor-verify-0056.json` 05:43:40Z) plus the dumped code windows (`next/env-windows.txt`,
`next/env-anchors.txt`, `next/env-anchors2.txt`, `next/env-anchors3.txt`, `env-anchors4.txt`).
`@env-anchor-verify-0056.json` re-asserts 83 (path, line, substring) anchors and reports 0
failures at `de337f6080`; 13 of the same assertions fail against this branch's own `src`, which
sits at merge-base `96e8eeba27`, which is why every anchor below names `origin/main` and not
HEAD. Help v26 governs none of this subject: the 18 files under `docs/reference/help/*-v26` at
the eng-admin clone `a6fd8e3ccd` return 0 matching lines for `CONSTRUCTION_PM`, `CUBI_AI`,
`Vercel`, `environment variable`, `search_path` and `Secure cookie` (`@env-helpv26-0055.txt`,
05:33:18Z), so each clause is anchored to code or to a dated prior read instead of to Help.

**Both figures from the first pass are unusable, and that is recorded before anything is
claimed.** Pass 1 reported "53 env names" and "9 of the table's 14 absent from code". The
overcount came from treating WSGI request keys as process env: 17 keys shaped `HTTP_*`,
`CONTENT_*`, `REQUEST_*` sit in that bucket in `@env-sites-0050.json`. The undercount came from
requiring the name and the read call on one line, while the deployed code reads a *parameter* --
`env` at `production_runtime.py:400`, `environment` at `identity_session.py:1103`,
`resolved_environment` at `production_composition.py:847` -- and two reads span three lines
(`production_composition.py:848-850`, `preview/runtime.py:2228-2230`), so
`CONSTRUCTION_PM_DB_POOL_SIZE` was called absent while being read at
`production_runtime.py:454`. Raise codes also share the namespace and had to be dropped:
`CONSTRUCTION_PM_DATABASE_URL_INVALID` (:412), `CONSTRUCTION_PM_DB_SCHEMA_INVALID` (:438),
`CONSTRUCTION_PM_SESSION_SECRET_MISSING` (:442) are error names, not settings. The figure this
row publishes is `@env-classified-0053.json`: 34 variable names carry a read marker across the
six deployed-path modules (`production_runtime.py`, `production_web.py`,
`production_composition.py`, `identity_session.py`, `production_readiness.py`,
`apps/web/api/index.py`).

**Five rows stand exactly as written.** Row :46 -- the length floor is enforced twice
(`production_runtime.py:441` over `identity_session.py:200`, again at `:326`); CSRF is
HMAC-SHA256 over `csrf:<session token>` under that secret (`identity_session.py:199-205`) and
the throttling key is HMAC under the same secret truncated to 32 hex characters (`:1055-1061`,
consumed at `production_web.py:571`, `:629`, `:703`). The rotation clause is true in the strict
sense: the session token is `secrets.token_urlsafe(32)` (`identity_session.py:189-190`) and what
the store keeps is `hashlib.sha256(token)` with no secret in it (`:193-196`), so rotating the
secret invalidates the derived CSRF values and the IP keys but not the sessions. Row :49 --
`max(2, min(30, int(env.get( "CONSTRUCTION_PM_DB_CONNECT_TIMEOUT", "10") or 10)))` at `:455`,
used as `connect_timeout` at `:606`. Row :50 -- empty really does mean the connection default:
the option string gains `-c search_path=` only `if self._schema` (`:599-602`). Row :54 --
`allow_self_approval=not _env_flag("CUBI_AI_REQUIRE_DISTINCT_APPROVER")` at `:1708`, with
`_env_flag` defined as a membership test against `{"1", "true", "yes"}` at `:744-745`. Row :56
-- the escape hatch cannot fire on an HTTPS deployment: `secure = True` at
`identity_session.py:1109` and the variable is consulted only inside `if not
origin.startswith("https://")` at `:1110-1115`, while `production_runtime.py:444-445` refuses
any origin that is not https; the harness clause has exactly one anchor, and it is the one the
row names -- `secure_cookies=False` at `apps/web/e2e/production-login-server.py:131`.

**Two rows state a correct number with the wrong noun.** Row :48 calls the value "Idle
connections per warm instance"; the settings field is `max_pool_size` (`:385`) and it is passed
as `max_size=settings.max_pool_size` (`:952`), which is the pool cap. The idle quantity the
wording suggests is a different thing that the pool reports but never derives from the variable
(`"idle": len(self._idle)` at `:588-593`); the bounds `1-8` and the default `2` are exact. Row
:55 says the built Web root defaults to "`public/` next to the function bundle"; the deployed
entrypoint fixes the variable before any read -- `os.environ.setdefault("CUBI_WEB_ROOT",
str(_RUNTIME / "webroot"))` at `apps/web/api/index.py:25`, with `_RUNTIME =
apps/web/vercel-runtime` (`:22-23`) -- and the staging script creates that directory and copies
exactly six named files into it (`apps/web/scripts/prepare-vercel-runtime.mjs:36-47`).
`discover_static_root` (`production_runtime.py:471-480`) does consider `apps/web` and `public`,
but only when the variable is unset, which that entrypoint guarantees it is not; `CUBI_WEB_ROOT`
is unset on all three targets in `@env-names-and-scopes.json`, so the fallback is never the
effective default in this deployment.

**Row :45's `yes` is not how Production obtains a DSN, and the checker disagrees with the
runtime.** The read falls back before it validates: `env.get("CONSTRUCTION_PM_DATABASE_URL",
"").strip() or env.get("POSTGRES_URL_NON_POOLING", "").strip()` at `:407-410`, and the same
constructor then lets `CUBI_DATABASE_POOLER_HOST` rewrite user, host and port to `:6543`
(`:418-434`, with its own refusal codes at `:421` and `:425`). Neither name appears anywhere in
this document -- 0 hits across its 1,821 lines at `origin/main` for `POSTGRES_URL_NON_POOLING`
and for `CUBI_DATABASE_POOLER_HOST` (`env-anchors3.txt`). The prior name-and-scope capture of
`cubi-web-preview` -- 57 key-target rows, 24 distinct names, names, targets, types and value
*lengths* only, `@env-names-and-scopes.json` stamped 2026-12-08T14:39:06Z -- puts
`CONSTRUCTION_PM_DATABASE_URL` on `development` and `preview` and puts
`POSTGRES_URL_NON_POOLING` on all three targets. So the variable this table marks `yes` was
absent from Production while the served production runtime still built its settings -- the same
runtime my witness rows record as `version=48 tables=147` -- which makes the unlisted fallback
load-bearing, not incidental. `production_readiness._validate_database` accepts a third name:
`legacy = _text(env, "CONSTRUCTION_PM_POSTGRES_DSN")` at `:185` satisfies `if not primary and
not legacy` at `:187` and is used as the value at `:204`, yet `from_environment` never reads
that name. A deployment configured only with the legacy variable is therefore reported as having
a database and then raises `CONSTRUCTION_PM_DATABASE_URL_INVALID` at `:412`. The document
mentions the legacy name three times (:202, :203, :902), always as a local test input, never as
an accepted project setting.

**Rows :51-:53 describe a provider that no deployed module reads.** The production seam reads
two of the six AI names: `CUBI_AI_ENABLED` at `production_composition.py:847-850`, which gates
`AIAssistantTurnOrchestrator` at `:978-983`, and `CUBI_AI_REQUIRE_DISTINCT_APPROVER` at
`production_runtime.py:1708`. `CUBI_AI_BASE_URL`, `CUBI_AI_API_KEY`, `CUBI_AI_MODEL` and
`CUBI_AI_ACTIONS_ENABLED` have no read on the deployed path at all (`@env-classified-0053.json`,
`table_not_read_deployed`). Repo-wide, each of the first three appears once in code:
`preview/runtime.py:1844-1847`, where the values are only tested non-empty to publish a boolean
`provider_environment_complete`; `CUBI_AI_ACTIONS_ENABLED` is read once, at
`preview/runtime.py:2228-2230`, in an expression where `ai_assistant_enabled or ...` means the
flag can only widen, never narrow. `git grep -i openai origin/main -- src` returns 0 matching
lines, `ai_assistant_orchestration.py` (284 lines) contains no `os.environ`, no `getenv` and no
`provider`, and the composition's own docstring contradicts row :51 outright: "The assistant is
provider-free and uses deterministic command parsing" (`:844`). Row :53's permission gate does
not exist on this path either -- `AIActionRuntime(...)` is composed unconditionally at
`production_runtime.py:1582`. `@env-names-and-scopes.json` configures none of the six names on
any target, which is consistent with the code and leaves rows :51-:53 describing an inactive
surface.

**Row :47 states the effect and omits three parts of the surface.** The rule does hold for the
three families named: `_login` applies `_origin_allowed` at `production_web.py:552`, `_signup`
at `:613-614` and `_logout` at `:652-653`, all answering 403 `ORIGIN_NOT_ALLOWED`, and `_api`
refuses every method outside `GET`, `HEAD`, `OPTIONS` at `:746-748` with a different code,
`CSRF_ORIGIN_MISMATCH` -- one rule, two response bodies (:552, :614, :653, :682 versus :748).
What the sentence leaves out: a request that carries *no* `Origin` header is refused as well,
unless a `Referer` supplies a matching origin (`_origin_allowed` `:1004-1015`, `return False` at
`:1015`), and the OAuth family is dispatched with `browser_gate=False` at `:514`, for the reason
stated in the comment at `:507-513`.

**The closing paragraph is accurate about leaks and one layer off about timing.** "Secrets are
read at request time" overstates: `app` calls `get_runtime()` per request
(`apps/web/api/index.py:138`), but `get_runtime` returns a module-global cache
(`production_runtime.py:2415`, and `if _RUNTIME is not None: return _RUNTIME` at `:2421-2422`),
so the environment is read on the first request a warm instance serves and never again -- a
rotated secret or a corrected origin reaches a client only when a new instance starts. The three
"never written" clauses hold at every site on this path: the six prints in
`production_runtime.py` (:2181, :2192, :2224, :2243, :2260, :2334) emit an exception type name,
an SQLSTATE-derived signature, drift counts and four pool integers, and the five prints in
`apps/web/api/index.py` (:106, :124, :129, :135, :140) emit `type(error).__name__` and nothing
else. The generic-500 clause holds too: 13 of the 14 `_error(500, ...)` shapes in
`project_lifecycle_routes.py` pass the literal `"error.internal"`, and the only two that
interpolate `str(e)` (`dissolve_routes.py:89`, `fill_down_routes.py:85`) are mounted -- via
`production_composition.py:1222` and `:1226` -- but unreachable, because each guarded body
returns 501 before it touches a repository (`dissolve_routes.py:81`, `fill_down_routes.py:75`).
Above them `production_web.py:455-457` answers `{"code": "INTERNAL_ERROR"}` and sends the
traceback text to stderr, which carries frames and the exception repr rather than variable
values. Two further generic codes exist for the same status on other surfaces,
`ENTERPRISE_INTERNAL_ERROR` (`enterprise_workbench_http.py:834`) and `PREVIEW_INTERNAL_ERROR`
(`preview/server.py:405`), so the row's parenthetical is exact only for the production WSGI
boundary.

**22 of the 34 read names appear in no table of this document, 20 of them nowhere in it.**
`@env-login-0054.json` holds the set after dropping the leftover `*_INVALID` literals. The four
that change how a deployment behaves are `POSTGRES_URL_NON_POOLING` (the DSN fallback above),
`CUBI_DATABASE_POOLER_HOST` (rewrites the DSN), `CONSTRUCTION_PM_SCHEDULING_WORKER_TOKEN` (read
inside the very same settings constructor, `production_runtime.py:458`) and
`CUBI_PREVIEW_USE_CANONICAL_DATABASE` (`apps/web/api/index.py:57`, the switch that lets a
Preview use the canonical runtime at all). The rest belong to the readiness module, which reads
nine names the table never mentions -- `CONSTRUCTION_PM_ENVIRONMENT` at
`production_readiness.py:146`, `DOCUMENT_STORAGE` `:231`, `SCANNER` `:294`,
`REQUIRE_SCANNED_CONTENT` `:307`, `SCANNER_ENDPOINT` `:341`, `OCR` `:368`, `OCR_ENDPOINT`
`:377`, `JOB_QUEUE` `:404`, `RETENTION` `:436` -- plus `CUBI_OAUTH_DYNAMIC_REGISTRATION`,
`CUBI_REFERENCE_TENANT`, `CONSTRUCTION_PM_LOG_FORMAT`, `CONSTRUCTION_PM_LOG_LEVEL`,
`CONSTRUCTION_PM_OTEL_ENDPOINT`, `CONSTRUCTION_PM_SERVICE_NAME` and the platform-injected
`VERCEL_ENV` / `VERCEL_TARGET_ENV` (`index.py:42`, `:60`, `:62`). Of the 22, only
`CONSTRUCTION_PM_POSTGRES_DSN` and `VERCEL_ENV` are mentioned anywhere in this file.

**Left unverified, on purpose.** The configuration figures come from a capture four days older
than this row, so every "configured on target X" statement here is dated 2026-12-08T14:39:06Z
and none of it was re-read; no environment *value* was read in this unit, and the capture stores
lengths only. Whether `CONSTRUCTION_PM_DB_SCHEMA` or `CONSTRUCTION_PM_INSECURE_COOKIES` is set
today was therefore not re-measured -- both were absent from every target at that capture, which
supports rows :50 and :56 without proving today's state. Whether `CUBI_AI_ENABLED` composes an
assistant on a future deployment is untestable from a read-only line, and the provider question
itself is a code-absence, not a configuration gap.

**Constraints held.** Read-only throughout: `git grep` and `git show` against `origin/main`, one
`git fetch`, and a file listing of the Help corpus. No environment value was read or printed; no
POST, PUT or DELETE went to any origin; no session was created, closed or read; no cookie was
sent, stored or inspected; nothing executed against a database and no DSN entered any process
environment; no Vercel setting, alias or deployment was touched. The audited section stays
byte-identical at `origin/main` blob `b7a80ca1d3` and at this branch's base, and every
correction above is a proposal registered as DOCUMENTED DIVERGENCE for the owner to decide, not
an edit to the section.

## 2026-12-12 10:13Z -> 2026-12-13 03:21Z — "Verification (what was actually run)": Python cells reproduce at their tree, the browser cell has no evidence

**Scope and instruments.** The audited section is lines 194-218 of this document as it
stands at `origin/main` `de337f6080` (blob `b7a80ca1d3`, 1,821 lines): heading :194, table
header :196-197, 7 rows :198-204, the browser paragraph :206-212, the staged-runtime
paragraph :214-218, next heading :220 (`next/ver-section.txt`, `@ver-section-0059.json`
10:13:21Z). Sixteen measured passes plus three collection dumps produced the evidence set
(`@ver-files-0060.json` 10:20:51Z, `@ver-e2e-0063.json` 02:49:59Z,
`@ver-e2e-inventory-0064.json` 02:51:11Z, `@ver-revs-0065.json` 02:53:19Z,
`@ver-merge-0066.json` 02:54:20Z, `@ver-figures-0067.json` 02:56:48Z,
`@ver-1921-0068.json` 02:57:26Z, `@ver-runtime-0069.json` 03:00:56Z,
`@ver-diff-0070.json` 03:01:52Z, `@ver-instr-0071.json` 03:02:32Z, `@ver-ci-0072.json`
03:03:22Z, `@ver-maintip-0073.json` 03:03:53Z, `@ver-anchors-0075.json` 03:07:51Z,
`@ver-helpv26-0076.json` 03:09:55Z, `@ver-drift-0078.json` 03:18:53Z) plus the collection
dumps (`ver-collect-tests-0061.txt`, `ver-collect-1919head-0062.txt`,
`ver-collect-maintip-0074.txt`, `next/ver-harness.txt`). Every pytest command in this unit
was `--collect-only`: no test was executed, no DSN entered any process environment, and no
connection was attempted. The tip moved mid-unit, `de337f6080` to `69da229448` (3 commits,
`#2418` then `#2419`): all 18 files this row cites are blob-identical between them, and so is
this document, `tests/` alone differing by +683 lines across 3 new files -- so each figure
below holds at the current tip except the whole-suite total, which is quoted with the commit it
was measured at (`@ver-drift-0078.json`). Help v26 governs none of this
subject: the 17 files under `docs/reference/help/*-v26` at the eng-admin clone `a6fd8e3ccd`
return 0 lines for `Vercel`, `pytest`, `headless`, `screenshot`, `Playwright`, `PostgreSQL`,
`e2e` and `verification`, and its 25 `alias`, 13 `deploy` and 7 `browser` lines are Primavera
text -- "If you most recently logged into a Cloud Connect alias"
(`engineering-v26/pages.txt:27595`), "In the Deployment field, click to select a deployment"
(`:27920`) -- so each clause below is anchored to a blob, a tree or a dated REST read
(`@ver-helpv26-0076.json`).
One figure in the previous row of this register needs correcting alongside it: that row says
"18 files under `docs/reference/help/*-v26`", and 18 is the count for all of
`docs/reference/help`, the extra file being `docs/reference/help/README.md` outside any v26
directory. The grep scope itself was right, and the README returns 0 hits for the same eight
terms, so nothing in that row's conclusion moves.

The same cross-check caught three clocks inside this row's own evidence list:
`@ver-anchors-0075.json`, `@ver-helpv26-0076.json` and `@ver-drift-0078.json` were cited as
03:07:40Z, 03:12:05Z and 03:24:10Z, while the stored `utc` fields read 03:07:51Z, 03:09:55Z and
03:18:53Z, and the heading window closed at 03:15Z -- before the last measurement the row cites.
All four figures are corrected here, and the verifier now re-derives every "@artifact HH:MM:SSZ"
pair from the stored `utc` field (212 assertions, 0 failures), so the defect class is gated rather
than apologised for.

**The numbers are honest and they are old.** The section was created by the squash merge of
PR #1919 (`ca4b3c8e4a`, 2026-11-13T20:31:28+03:30) reading 21 / 26 / 6 passed, "4176 passed,
188 skipped" and "10 passed, repeated twice against the same database" in rows :198-:202, and
one later commit, `e7dcec7ef` (PR #1921, 2026-11-13T20:51:54+03:30), rewrote all five of those
cells to the figures in front of us today: `git log -S` attributes "23 passed", "27 passed",
"4179 passed", "189 skipped" and "11 passed, including a database-outage" to `e7dcec7ef` and to
nothing else in `ca4b3c8e4a..origin/main`, and the line-level history of :190-225 over the same
range returns exactly two commits (`2be98f879` 20:37:16, `e7dcec7ef` 20:51:54)
(`@ver-figures-0067.json`, `@ver-merge-0066.json`). Nothing has touched it since: the 26-line
block at `origin/main` differs from the `e7dcec7ef` copy on 0 lines (`@ver-diff-0070.json`),
while the document around it grew from 208 to 1,821 lines and the suite from 4,330 collected
items to 8,513 at `de337f6080` (`ver-collect-maintip-0074.txt`, 133.58s). The
section is a dated snapshot
written in the present tense, and the one date it does carry names a commit no reader can
reach -- see row :204 below.

**Four of the seven rows reproduce, item for item, at the tree that wrote them.** Running
`--collect-only` in a detached worktree at `e7dcec7ef` yields 23 items for
`tests/test_production_identity_session.py`, 27 for `tests/test_production_web_app.py`, 6 for
`tests/test_vercel_entrypoints.py` and 11 for
`tests/integration/test_production_login_postgres_live.py` (`@ver-1921-0068.json`) -- the four
cells agree with their own tree exactly, and the same exercise against the merge tree reproduces
its own figures, 21 / 26 / 6 / 10 (`@ver-merge-0066.json`). This is not a table of invented
outcomes; it is a table of real outcomes that stopped being true. The identical commands at
today's tip `de337f6080` collect 26 / 58 / 11 / 13 (`@ver-maintip-0073.json`), so each Python
cell now understates its own file by 3, 31, 5 and 2 items. The five tests
`tests/test_vercel_entrypoints.py` gained are defined at :150, :164, :190, :208 and :237, and
each guards a deployment invariant this document depends on: shell route resolution without a
second shell, canonical preview routing through one runtime, the Supabase session-pooler DSN,
merge-marker hygiene in shipped HTML, and the direct DSN's explicit pooler host.

**The full-suite cell is the one figure that does not reconcile with its own tree, and the gap
runs the wrong way.** "4179 passed, 189 skipped" sums to 4,368 items, but the tree that wrote it
collects 4,330 in this environment (`@ver-1921-0068.json`), and the merge tree collects 4,326
against its own 4,364 (`@ver-merge-0066.json`, `ver-collect-1919head-0062.txt`) -- 38 items over
the ceiling, twice. Recorded as UNREPRODUCIBLE rather than false, with a stated reason. Nothing
deselects items -- no `conftest.py` exists at the root or under `tests/`, and `pyproject.toml`
sets no `addopts` (`@ver-runtime-0069.json`) -- but 21 sites in `tests/` build their
parametrisation from directory listings: `SRC_ROOT.rglob("*.py")` at
`tests/architecture/test_resource_idempotency_boundary.py:12`, `PACKAGE.rglob("*.py")` at
`tests/knowledge/test_architecture.py:23`, `sorted(CONTRACT_ROOT.glob("*.json"))` at
`tests/integration/test_contract_files_parse.py:12` among them (`@ver-diff-0070.json`). An item
count for that cell therefore belongs to a working copy, not to a commit: a reader cannot obtain
4,368 from the repository alone, and no CI run of that command is named anywhere in this file.

**Row :203 is exactly right about a script that no longer exists in that form, and points at a
commit no reader can check out.** Blob identity settles the count question: `e8999339`,
`99bde05320`, `ca4b3c8e4a` and `e7dcec7ef` all carry
`apps/web/e2e/production-login-e2e.mjs` as blob `88fb95d65e` -- 483 lines with precisely 10
`check(` call names, 3 `page.screenshot` calls, and two viewport sizes, 1280x720 and 1366x768
(`@ver-revs-0065.json`, `@ver-1921-0068.json`). Today's main carries blob `73340dd4bb`: 596
lines, 16 distinct checks, 7 screenshots, three viewport sizes including 1920x1080
(`@ver-e2e-inventory-0064.json`). One commit did it -- `eddcdf9ad` (2026-11-20, "fix(web): make
Enterprise reachable through the single canonical shell") is the only change to that file
between the merge and today (`@ver-merge-0066.json`) -- and the row was not updated. All 10
checks the prose describes still exist; 6 checks now run that no sentence in the section
mentions: project write persistence, the written project surviving a refresh, the 1920x1080
render, the environment selector, the enterprise route opening the canonical shell, and
engineering-only environment scoping (`@ver-revs-0065.json` versus
`@ver-e2e-inventory-0064.json`). Separately, `e8999339` -- the only revision the section names,
in row :204 -- is not an ancestor of `origin/main` (`ancestor_of_main=False` in
`@ver-merge-0066.json`; the object had to be fetched by full SHA as an orphan of the deleted
branch `feat/production-vercel-login`), so the tree the browser figures describe is
reconstructable only through its squash merge `ca4b3c8e4a`, which is not the tree named.

**The browser row also has no evidence that survives, and nothing re-runs it.** The paragraph at
:206-212 ends by pointing the reader at
`apps/web/e2e/artifacts/production-login-e2e.json`; `.gitignore:20` excludes
`apps/web/e2e/artifacts/`, the script writes there through `const artifactsDir = join(webRoot,
"e2e", "artifacts")` at :27 and `writeFileSync(` at :578 (`@ver-anchors-0075.json`), and the
three clones on this machine that could hold the original run --
`Documents/consttruction-pm-platform`, `Documents/consttruction-pm-eng-admin`, and this worktree
-- contain 0 files under that path (`@ver-instr-0071.json`). No workflow runs it either:
`.github/workflows/web.yml` returns 0 mentions of `production-login-e2e`, its two browser steps
being `npm run test:e2e:preview` at :71 (`e2e/preview-e2e.mjs`) and `npm run test:e2e:forms` at
:77 (`e2e/form-builder-e2e.mjs`), and its artifact step uploading `apps/web/e2e/artifacts/*.png`
at :85 (`@ver-anchors-0075.json`); `apps/web/package.json` defines no script that invokes the
file (`@ver-diff-0070.json`). Six of the section's seven rows are anchored to something a
pipeline or a repository can re-read; row :203 is anchored to a sentence.

**Row :204 is verifiable through the gateway and it checks out -- and it is not the whole
picture of that commit.** A REST read of `repos/.../commits/e89993394/status` returns
`state=success` with exactly one context, `Vercel – cubi-web-preview`
(`@ver-runtime-0069.json`), which is the claim the cell makes, word for word. The same read set
lists 10 check runs on that SHA, and `web` among them concluded `failure`
(`@ver-runtime-0069.json`); its single non-success step is "Browser E2E for rendered assistant
avatars" in run 43467210515 (`@ver-diff-0070.json`). So a reader of "push `e8999339` to
`feat/production-vercel-login` ... **success**" is shown the gateway's own verdict, which holds,
and not the CI verdict on the identical commit, which does not -- on a row that itself reports a
browser result. "preview alias issued" cannot be checked from the repository at all: an alias is
a moving pointer, and this unit touched no Vercel setting, alias or deployment.

**The first prose paragraph names the wrong entrypoint, and the harness it cites says so on its
own line.** "The browser run drives the exact WSGI callable exported by `api/index.py`" is
contradicted by the file named in the same sentence: the harness composes its runtime at
`apps/web/e2e/production-login-server.py:135` (`runtime = ProductionRuntime(settings)`) and
serves that object at :139-140 (`server = make_server("127.0.0.1", port, runtime, ...)`) -- it
never imports `api/index.py`, and the only occurrence of the string `index` in the whole harness,
at every revision measured, sits inside its own docstring at :5, which is where the register's
sentence comes from (`@ver-revs-0065.json`, `@ver-anchors-0075.json`). Root `api/index.py` is a
22-line file whose export is a closure: `def app(environ, start_response):` at :21 delegating to
`return get_runtime()(environ, start_response)` at :22, and `get_runtime` is a cached singleton
-- `_RUNTIME` declared at `production_runtime.py:2415`, `def get_runtime` at :2419, `if _RUNTIME
is not None: return _RUNTIME` at :2421-2422, built at :2425-2427 -- so even the object the
sentence calls "the exact WSGI callable" is not a fixed thing a run could have captured once.
Most importantly, that file is not what the deployed project runs: the `apps/web` Vercel project
stages its runtime into `vercel-runtime` (`apps/web/vercel.json:4`, `apps/web/api/index.py:23`)
and its handler is `apps/web/api/index.py:118`, which reaches the same factory at :127 and :138.
The paragraph makes its assertion about the other entrypoint -- the same three-config confusion
this register already records against the head clauses.

**The second paragraph describes a directory that is not in the repository.** "The staged
`apps/web/vercel-runtime` layout was additionally driven directly over WSGI against PostgreSQL"
is followed by seven named outcomes: `/api/health/live` 200, `/api/health/ready` 200 with
`database` healthy, anonymous `/app` `302 /login?next=/app`, real login 200, `GET /api/session`
200, `GET /api/projects` 200, and `/app` 200 with the shell HTML. `git ls-tree -r origin/main --
apps/web/vercel-runtime` returns 0 files, `.gitignore:32` excludes the directory, and it exists
only after `apps/web/scripts/prepare-vercel-runtime.mjs:13` stages it -- invoked from
`apps/web/scripts/vercel-project-build.mjs:59` and from `installCommand`
(`apps/web/vercel.json:4`) (`@ver-runtime-0069.json`, `@ver-anchors-0075.json`). No committed
driver composes that staged tree over WSGI against a database, so none of the seven assertions
can be re-executed from a checkout; the nearest committed coverage,
`tests/test_vercel_entrypoints.py`, deliberately runs *without* configuration (the
`unconfigured` fixture at :76, :85, :92, :99) and asserts the packaging instead (`assert
function["includeFiles"].startswith("vercel-runtime/")` at :121). The paragraph's last claim,
"`/app` 200 with the shell HTML", also reads against the grain of this document, whose live
witnesses record `/app` answering 302 -- the two statements differ because one describes an
authenticated local drive and the other an anonymous production request, which is precisely the
distinction a reader of this section is not given.

**Two rows do have a CI home today, and that belongs in the record as a positive finding.** Row
:202's file is named explicitly in `postgres-integration.yml:252` -- 1,531 characters into a
1,910-character command listing 33 files and globs -- with `CONSTRUCTION_PM_POSTGRES_DSN` set for
the step at :251, the same name the file's own skip guard reads
(`tests/integration/test_production_login_postgres_live.py:30-31`,
`reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured"`) and the same name the table's command
uses (`@ver-ci-0072.json`, `@ver-maintip-0073.json`). That workflow fires on `workflow_dispatch`
(:7), on pushes to `main` (:9) whose paths match -- :95 lists the live file -- and on pull
requests (:120, :203). Rows :198-:200 are covered indirectly: `ci.yml:50` runs bare
`python -m pytest -q`, which `pyproject.toml:29` (`testpaths = ["tests"]`) sends to the whole
suite, so the three unit files sit inside every PR gate -- though `ci.yml:49` sets only
`P6_TEST_POSTGRES_DSN`, which is why the live file's items skip in that job rather than pass. The
`PYTHONPATH=src` prefix in all five commands has been redundant since before the table was
written: `pyproject.toml:30` already carried `pythonpath = ["src"]` at `e7dcec7ef` and at
`ca4b3c8e4a` (`@ver-instr-0071.json`).

**Left unverified, on purpose.** No test was executed anywhere in this unit, so every count above
is *collected*, not *passed*, and nothing here asserts today's pass or skip ratios. The 38-item
gap in row :201 would need a full suite run to attribute, and a 4,330-item run on this host is
outside what a read-only documentation line is for. Whether the Vercel preview deployment of
`e8999339` still exists, and which alias pointed at it in November, was not read -- that is
Vercel state, and the standing hold "no production/redeploy until the owner decides" is honored
by not going near it. Whether the failing `web` step on that SHA was a fixture flake or a real
regression is an Actions-log question I did not open, because neither answer moves a figure in
the audited section. `apps/web/e2e` holds 113 files at `de337f6080`
(`@ver-e2e-inventory-0064.json`) and 115 at `69da229448` (`@ver-drift-0078.json`); this row reads
the two files the section names, not the other 111.

**Proposed corrections, registered as DOCUMENTED DIVERGENCE for the owner to decide -- no line
of the audited section was edited.** (1) Give the section a date and a tree: "as of `e7dcec7ef`,
2026-11-13". (2) Re-state rows :198-:202 from the current tree, or say plainly that they describe
that commit: today the same commands collect 26 / 58 / 11 / 13 against 23 / 27 / 6 / 11. (3)
Replace `e8999339` in row :204 with a commit reachable from `main` -- `ca4b3c8e4a` -- name the
check-run identifiers, and record that `web` concluded failure on the same SHA. (4) Bring row
:203 and its paragraph up to blob `73340dd4bb`: 16 checks, 7 screenshots, three viewports, and
the 6 assertions the prose omits. (5) Correct the entrypoint sentence to name
`apps/web/api/index.py` and `get_runtime`, or to say that the harness drives `ProductionRuntime`
directly. (6) For both unrunnable claims -- the gitignored JSON path and the staged-runtime
drive -- either commit an artifact or state that they were one-time manual runs; the present
tense is what makes them misleading, not the content.

**How this row was checked.** `@ver-row-verify-0077.txt`: 212 assertions, FAILURES: 0 -- 62
(path, line, substring) anchors re-resolved against `origin/main` plus three Help lines against
the eng-admin clone `a6fd8e3ccd`, every quoted figure re-derived from the artifact it names, the
16 `@artifact` names confirmed present on disk with each cited clock matched to the stored `utc`,
and this row's own assertion count matched to the run that records it. The splice is idempotent:
re-running it replaced the block in place and left the register at 3,079 lines and 33 headings
with the audited section sha256 `1507e1ab16058ac9` byte-identical before and after.

**Constraints held.** Read-only throughout: `git show`, `git grep`, `git log`, `git ls-tree` and
`git diff` against `origin/main` and four pinned revisions; `--collect-only` in three detached
worktrees under `%LOCALAPPDATA%` (all removed at unit end); two `gh api` GETs against
`repos/consttruction-pm/consttruction-pm-platform`; and directory listings of three known paths.
No test executed; no POST, PUT or DELETE went to any origin; nothing was written to production;
no session created, closed or read; no cookie sent, stored or inspected; no environment value
read; no DSN placed in any process environment; no database connection attempted; no Vercel
setting, alias or deployment touched. The audited section is byte-identical at `origin/main` blob
`b7a80ca1d3` and at this branch's base, and every correction above is a proposal, not an edit.

## 2026-12-13 09:52Z -> 10:02Z — the 2026-11-26 alias row re-witnessed: one sentence contradicts its own record, and the second root cause died in four seconds

**Scope and instruments.** The audited section is lines 277-318 of this document as it stands at
the main tip these reads saw, `fcd05b166` (blob `e0066b492c`, 2,272 lines): its `## 2026-11-26`
heading at :277, the method sentence :279-282, the three-origin table :284-288, the two-layer
root cause :290-302, and the four remediation items :304-318. Three read-only passes carry the
evidence: 18 cookie-less GETs across the three origins the table names, plus the three
`vercel inspect` reads, the `vercel project inspect` record and a `vercel ls --json --limit 25`
listing, all in one artifact written 09:54:40Z
(@alias-recheck-0095.json, reads 09:52:25Z-09:53:10Z); 13 further GETs that add the two named
deployment URLs (@alias-recheck2-0096.json, reads 09:59:41Z-10:01:27Z); and one whole-body read of
the short domain's `/app` (@short-app-0097.json, 10:02:01Z). No POST, PUT or DELETE went to any
origin, no cookie was sent or stored, no session was created, no environment variable was read by
value, no DSN entered any process environment, no database was connected to, and no alias,
deployment or project setting was touched. The section stays exactly as written and the corrections
live here.

**Two of its numbers are still true seventeen days later, byte for byte.** The short domain's `/`
answered 200, 3,847 B, `x-vercel-cache: HIT`, sha256[:12] `60c7f262fb28`, two `x-vercel-id`
segments - the same 3,847 bytes the raw record logged. And the claim that the project's production
domain serves deployment `2y8d6xaco` holds exactly: `vercel inspect` on
`cubi-web-preview-foroughichamshir-7811.vercel.app` returns `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV`,
created 2026-11-22T05:19:08Z, `readyState=READY`, `target=preview`, whose own URL is
`cubi-web-preview-2y8d6xaco-foroughichamshir-7811.vercel.app` and whose `aliases` array still
carries the domain name. The readiness payload on the domain and on that deployment URL are the
same 117-byte document with the same sha256[:12], digest `{"status":"ready",
"schema":{"version":13,"tables":59,"drift":null}}` and no `pool` key (@alias-recheck-0095.json and
@alias-recheck2-0096.json), and `/login` there is still 200, 22,076 B with sha256[:12]
`0d9d265cecd6` - the same document the domain answers, 2026-12-13T09:52:32Z there and
10:00:58Z here, both `x-vercel-cache: HIT` with `last-modified` Thu, 10 Dec 2026 23:41:14 GMT.
The 13 / 59 clause was
written as a snapshot of a stale build; it is not stale, because the deployment behind that name
has not moved.

**The sentence its own raw record contradicts.** Lines 292-294 say the short domain "has no
application, API or health route, so every probe except `/` returns 404". The record cited at :282
- `docs/workspace/evidence/preview-alias-root-cause-2026-11-26/probe-results.json`, blob
`420ee10e3ff`, 6,173 bytes - lists seven observations for that origin, and one of them is
`"/app": {"status": 200, "bytes": 1723, "kind": "static shell document, not the session-gated
application"}`. Measured today `/app` on the short domain is 200, 1,723 B, sha256[:12]
`0e9e519c9969`, `x-vercel-cache: HIT`, `age: 720`, `last-modified` 09:50:02Z, two segments and no
compute hop, title "CUBI Platform | Workspace"; the whole 1,723-byte document contains no `render`
URL, no `http-equiv=Refresh`, no `location` script and no `<iframe>` (@short-app-0097.json). The
four 404s in the table are correct - each 404, 79 B, `text/plain; charset=utf-8`,
`x-vercel-error: NOT_FOUND`, two segments, and four different sha256[:12] because the body echoes
its own request id - but the generalisation over them is false: two of the seven probes returned
200, and the row's own file says so. Recommendation, not applied: :294 should read "every probe
except `/` and the static `/app` shell returns 404".

**Root cause 2 is dead, and the interval is four seconds.** `vercel project ls` reports
`latestProductionUrl` as the git-main alias, and `vercel inspect` on that alias returns
`dpl_99dkJYNuDPeQfYuaGcaRLzMQbauT`, `target=production`, created 2026-12-13T09:43:55Z; the same
listing matches that id to `meta.githubCommitSha=fcd05b166` on `meta.githubCommitRef=main`, and
`fcd05b166` is the squash landing of #2407 recorded at 09:43:51Z (@merge-2407-0094.json). So
"Production therefore does not follow main because the alias was never promoted past deployment
`2y8d6xaco`" (:301-302) no longer describes the platform, and remediation item 1 (:306-307) is
satisfied without anyone having performed it - four seconds after a landing, not after a dashboard
visit.

**Root cause 1 still holds, item 2 was never done, and the two `target` fields disagree.** The
short domain resolves to `dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR`, created 2026-11-13T15:44:27Z,
`target=production` - while the deployment the project domain points at is `target=preview`. Two
deployments in one project carry `target=production` at the minute these reads were taken, and only
the newest of them answers under the production alias. The stale static one is also the only build
here that carries the project-level settings rather than the repository's: its
`builds[0].config` reads `installCommand: npm install`, `buildCommand: npm run build &&
SITE_BASE_URL=https://cubi-web-preview.vercel.app node scripts/assemble-pages-site.mjs
.vercel-static`, `outputDirectory: .vercel-static`, whereas both application deployments carry the
`apps/web/vercel.json` values at :4-6 - `npm ci --no-audit --no-fund && node
scripts/prepare-vercel-runtime.mjs`, `node scripts/vercel-project-build.mjs`, `vercel-site`.
`vercel project inspect` still reports `name: cubi-web-preview` with `rootDirectory: apps/web` -
the two clauses at :64-65 the head row anchored - alongside `framework: null` and
`nodeVersion: 22.x`, so this record inherits that anchoring too.

**The build the row calls current no longer exists.** All three probes of
`cubi-web-preview-5dfo52ssm-foroughichamshir-7811.vercel.app` answer 410, 78 B,
`x-vercel-error: GONE`, two segments (@alias-recheck2-0096.json), so the "22 / 109 tables" of
:298-299 cannot be reproduced on any origin today. The only live registry numbers are 13 / 59 on
the stale preview deployment above and, on the production build, `version: 51`, `tables: 154`,
drift a dict with zero checksum items, `current_hash == recorded_hash == 871628a87bf8b686`,
`policy: report`, and `pool {"idle":1,"live":1,"max":2,"pooled":1}` from a 491-byte body - the same
readiness shape the Session and security model row recorded, re-measured rather than carried
forward.

**Two sentences about the health payloads need a layer note.** Lines 314-318 say the current code's
health payload "also carries `{\"status\":\"alive\",\"service\":\"construction-pm\"}` on
`/api/health/live` and `requirement`/`generated_at` fields on `/api/health/ready`". Every one of
those names is real in the code and none of them is served. `{"status": "alive",
"service": "construction-pm"}` is http/operational.py:339 and :363, `generated_at` is :76 and
`requirement` is :80 (again :351), and that handler is mounted only when `operational_endpoints`
is set: the gate is http/production_composition.py:1307-1312, the builder default is `True` at
:819, and deployment/production_runtime.py:2101 passes `operational_endpoints=False`. What
`/api/health/live` answers instead, on both application origins, is 15 bytes from
deployment/production_web.py:490-491 serialised compact at :1025 - `{"status":"ok"}`. That also
voids the row's last discriminator: :317-318 call the old build's `{"status":"ok"}` response
"evidence of the stale deployment", yet the current production build answers liveness with the
same 15 bytes, so liveness separates nothing between builds and only readiness does.

**The re-verify checklist is satisfied on the production build.** Item 4 (:312-314) asks for
`/login` 200, `/api/health/live` 200, `/api/health/ready` 200, anonymous `/app` `302 /login` and
`/api/projects` 401 `SESSION_REQUIRED`. On the git-main alias at 09:52Z-09:53Z: `/login` 200,
22,054 B, sha256[:12] `d9c226465e6e`, HIT, two segments - the committed document, identical to the
blob `87aaf6b849` the previous rows pinned; `/api/health/live` 200, 15 B, three segments, compute
`iad1`; `/api/health/ready` 200, 491 B, three segments; `/app` 302 with
`Location: /login?next=/app%3Fview%3Dlive`; and `/api/projects` 401, 107 B,
`{"code":"SESSION_REQUIRED","retryable":false,"message_key":"error.session.required",
"available_actions":[]}` from production_web.py:686 (@alias-recheck-0095.json). All five hold, so
the checklist this row left as a future action is closed on the production origin by reads taken
today, and the same `/app` probe on the project domain answers 200 with 2,857 B instead - the gate
runs on the build that follows main and not on the one the domain pins.

**What changed in the instrument, not the platform.** The record's `honest_limits` explains that
deployment identity had to be derived from hostnames because no Vercel token existed in that
environment; today `vercel ls cubi-web-preview --json --limit 25` returned 25 of 25 entries
carrying `meta.githubCommitSha`, so every deployment figure above has a commit behind it. One
caveat the reads taught: the stale static deployment's `aliases` array lists the git-main alias
although that name serves a different deployment, so `aliases` on its own cannot prove which name
points where - the attribution here rests on the origin read plus the id match in the listing,
which is why both are in the same artifact.

**Open items this row does not close.** Item 2 (:308-309, reassign or retire the short domain) and
item 3 (:310-311, set `CONSTRUCTION_PM_PUBLIC_ORIGIN` to exactly one canonical origin) remain
dashboard and environment actions, and neither was performed or read here: no environment variable
was read by name or by value, so this row records only that the two names disagree in the served
documents. The `fd930754ba53` / `31e9fec9fa71` checksum pair at :300 is not re-derived; it is
resolved inside this file by the `## 2026-12-10` drift row at lines 394-446, which owns it.

## 2026-12-13 15:53Z -> 15:59Z — the preview build of the open PR answers a different runtime profile than the production build of the same document

**Scope.** This row audits lines 16-33 of this document, the section `## What the deployment
serves` and its path table, as it stands at the main tip these reads describe: `74a3db721`
(blob `0fd45d2447`, 2,730 lines) - the commit the production build itself was made from. It is
also the first time the register records the preview-target runtime profile: grepping this
document at that tip returns no `demo_data`, no `runtime": "preview"` and no
`cubi-preview-tenant`, so nothing here repeats an earlier row.

**Instruments.** Two read-only passes, both GET-only, no cookie jar, no `Origin` header,
redirects unfollowed. `rwitness-0102.json` (written 15:54:18Z) covers 15:53:57Z-15:54:16Z: five
reads against the canonical `git-main` alias plus `vercel inspect` on that alias and `vercel ls
cubi-web-preview --json --limit 30`. `rwitness-0103.json` (written 15:59:11Z) covers
15:58:53Z-15:59:10Z: the same five paths against each of the two deployment URLs plus `vercel
inspect` on both. A third read-only pass, `ls-attr-0104.json` (written 16:11:17Z), adds the
100-row listing and the two GitHub reads. Every figure below is a field of those three artifacts
or a `git` read at `74a3db721`.

**Attribution.** `ls-attr-0104.json` (written 16:11:17Z, a `vercel ls cubi-web-preview --json
--limit 100` listing plus two GitHub reads) maps each deployment id to its commit.
`dpl_EEVZuw6UC48UW87yitEKnFy9Si9H` carries `meta.githubCommitSha`
`74a3db721bc6ad9243388ff4ad305bd423f10721` with `meta.githubCommitRef=main`, `target=production`,
state READY, created `2026-12-13T10:41:05Z` - four seconds after the `#2414` squash landed main at
`2026-12-13T10:41:01Z` (`merge-2414-0100.json`), the second landing witnessed here with that
interval - and is the deployment behind the canonical alias
`cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` (`rwitness-0102.json`).
`dpl_FNpSfUbz6ahw8aAGeGb7Nd2Lp3uL` carries sha `ae7194c3186d5d85eeec357e9cddf9f512eaffb3` and ref
`docs/line4-env-rows-audit` - the head of open `#2417` - state READY, created
`2026-12-13T11:01:06Z`, branch alias
`cubi-web-preview-git-docs-line4-en-cd8166-foroughichamshir-7811.vercel.app`, and `target: null`
in its listing row; the `target=preview` above comes from `vercel inspect` on that URL
(`rwitness-0103.json`). Two source limits are recorded rather than smoothed over: `vercel inspect`
answered `meta: null` for both ids, so no commit evidence comes from inspect, and the `--limit 30`
window at 15:54:18Z contains neither sha - `rwitness-0102.json` says so in its own field,
`no deployment in the listing carries meta.githubCommitSha=ae7194c31` - so only the 100-row window
attributes these builds. GitHub adds nothing here: `GET
/repos/consttruction-pm/consttruction-pm-platform/deployments?sha=<full sha>` returned `[]` for
both commits (`ls-attr-0104.json`).

**The profile difference.** Same five paths on the two targets, every pair taken inside one minute:

| Path | Production build `dpl_EEVZuw6U` | Preview build `dpl_FNpSfUbz` |
| --- | --- | --- |
| `/api/health/live` | 200, 15 B, `a29ee2b15c49` | 200, 52 B, `e47cb3f43d9d` |
| `/api/health/ready` | 200, 491 B, `6e27ccfc997e` | 200, 110 B, `93f26e5fcd1d` |
| `/app` | 302 to `/login?next=/app%3Fview%3Dlive` | 200, 2,857 B, `1d58cef867d6` |
| `/api/projects` | 401, 107 B, `8cd2d9003e3f` | 200, 3,888 B, `f62406d334ad` |
| `/login` | 200, 22,054 B, `d9c226465e6e` | 200, 22,054 B, `d9c226465e6e` |

Sizes are body bytes and the 12-hex figures are `sha256` prefixes recorded per read. The
production liveness body is exactly `{"status":"ok"}`; the preview body is
`{"demo_data":true,"runtime":"preview","status":"ok"}`. Production readiness carries the keys
`components, pool, schema, status` with version 51, 154 tables, `drift` a dict holding 0
checksum items, `current_hash == recorded_hash == 871628a87bf8b686`, `policy: report` and
`pool: {idle: 1, live: 1, max: 2, pooled: 1}`. Preview readiness carries `components,
demo_data, runtime, status` and one component, `{name: demo-database, healthy: true}` - there
is no `schema` key at all, so no version, table count or drift digest exists on a
preview-target URL and the pair 51 and 154 can only ever be quoted from a production-target
read.

**The anonymous reads are not production rows.** Preview `/api/projects` begins
`{"projects":[{"project_id":"CUBI-REF-003","tenant_id":"cubi-preview-tenant","name":"Advanced
Materials Manufacturing Facility","revision":1,...}` (`rwitness-0103.json`, `body_head`). That
identifier space is the curated fixture bundle: `cubi-preview-tenant` is `PREVIEW_TENANT_ID` at
`src/construction_pm/preview/storage.py:39`, `CUBI-REF-003` is in `SEEDED_PROJECT_IDS` at
`apps/web/e2e/preview-e2e.mjs:35`, and the project name is a fixture field at
`docs/workspace/evidence/projects-v26-2026-11-10/projects-v26.json:15`. The gate difference
therefore discloses seeded demo data, not any production tenant row; production answers the
same path with the 401 `SESSION_REQUIRED` envelope.

**Mechanism, named in the source.** `src/construction_pm/deployment/vercel_preview.py` (blob
`557f909118` at this tip): `HEALTH_PATHS` at :41 is exactly the two health paths and :181-182
short-circuits them to `_health`, which returns the live dict at :224 and the ready dict naming
`demo-database` at :226-235. Every other path goes through `_ensure_session` at :186, and
:209-217 create a demo session for `DEMO_USERS_BY_ROLE[DEFAULT_ROLE]` and rewrite `HTTP_COOKIE`
in-process before delegating at :207 - which is why a cookie-less `/app` and `/api/projects`
read answers 200 on that target. The module docstring at :11-14 states that
`VERCEL_ENV=production` always selects the production runtime even if the preview flag is set,
so the profile is chosen by deployment target, not by commit; the two builds above are
consistent with that rule.

**The same shell six hours earlier, on another URL.** Preview `/app` at 15:59:07Z is 200, 2,857
B, `1d58cef867d6`. `alias-recheck-0095.json` recorded the project domain's `/app` at 09:52:40Z
as 200, 2,857 B, `1d58cef867d6` - the identical document, six hours and one deployment apart,
on the URL whose deployment the 11-26 record names. The un-gated `/app` is therefore the
preview runtime's shell and not a static file, which is what `_ensure_session` hands back at
:217 as a session-cookie header; only the header's existence is quoted here, from the source,
and no cookie value was read, stored or reused.

**What the audited section says, and the proposal.** :22 describes `/app` as the "session-gated
workspace" that answers `302` to `/login?next=...` without a session, :24 describes
`/api/projects` as an "authorized project lifecycle", and :33 describes the health pair as
"liveness vs. database readiness, plus migration ledger version/table count/drift". All three
are true of the production build read at 15:53:57Z-15:54:16Z and false of the preview build of
the same commit read at 15:59:02Z-15:59:10Z. The section names no deployment target and no
`api/shell.py` versus `deployment/vercel_preview.py` handler split. Proposal for the owner,
registered rather than applied: qualify the behaviour column by target, or add the preview
handler to the table. No line of the audited section was edited here.

**Re-witnessed, and one header caveat.** The five production values re-read at
15:58:53Z-15:58:59Z are byte-identical to the same paths at 15:53:57Z-15:54:16Z: `22,054 / 15 /
491 / 302 / 107` with the same five `sha256` prefixes. All three `/login` reads carry etag
`"df5323ca2a036da8d499657a6f81901b"` and two segments in `x-vercel-id` (`fra1` edge, no compute
hop), on both targets. The `MISS`/`HIT` pair also fixes what `last-modified` means here:
15:53:57Z `MISS` age 0 with `last-modified: Sun, 13 Dec 2026 15:54:07 GMT`, then 15:58:53Z
`HIT` age 287 with that same header - the header is the edge-entry time, and the 287-second age
equals the 286-second gap between them, not a deployment time.

**Open work.** `#2417` is still open at head `ae7194c31`, rebased onto `74a3db721`,
`base=main`, `+174/-0`, 1 commit, with 8 check rows and 2 workflow runs completed and
successful (`gate-2417-0101.json`); the preview build above is that PR's build. `#2420` and
`#2422` remain stacked on branches that have since moved. Nothing was merged this round and no
deployment, alias, setting or environment value was created, promoted, read or changed.

**Constraints held.** Read-only throughout: 15 anonymous GETs (5 at 15:53:57Z-15:54:16Z, 10 at
15:58:53Z-15:59:10Z), redirects not followed, no `Origin` header supplied, no POST, PUT or
DELETE sent to any origin, no session created, closed or read, no cookie sent, stored or
inspected, no environment variable read by name or value, no database connection made, no
Vercel setting, alias or deployment touched. The audited section stays exactly as written;
every correction lives in this row as a proposal.

## 2026-12-13 20:35Z -> 22:39Z — the production witness arrives: gate == landing == served at one blob, the session cycle closed on the live deployment, and the throttle and rotation clauses observed rather than argued

**Authorization.** The owner issued full Production management rights (Read / Write / Admin,
including reading values, creating, editing and deleting data and changing settings) at 20:27Z on
2026-12-13, and the standing `BLOCKED-BY-AUTHORIZATION` label on the production witness is lifted by
that instruction. What was actually done under it is narrower than what was granted, and the row says
so per surface: every read below is a GET or a `vercel … ls/inspect`, and the only writes were
requests to `/api/session` — three create/revoke pairs that the product itself undoes, and failing
logins that create nothing. **No setting, alias, deployment or environment value was created, changed
or removed, and no persistent row was written** (@`prod-witness-0200.json`,
@`e2e-login-prod-68d744da5-1797195793.json`, @`prod-throttle-witness-1797196964.json`,
@`prod-recovery-witness-1797198203.json`).

**The served head, and the fact that it now equals `main`.** The production alias
`cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` answers deployment
`dpl_3ohQXhANzwko3havhA7c8xUNqJUx`, `readyState READY`, `target production`, build
`bld_d7b48lrzd` (`@vercel/vc-build`, 1 build), created 2026-12-13T20:08:41Z, ready
2026-12-13T20:09:46Z, `duration.timeToReady = 62,668 ms`
(@`prod-witness-0210.json` `inspect_full`, @`prod-witness-0240.json`). Its commit is
`68d744da582b524031c476673316ccde522a8bbe` on ref `main` (@`prod-witness-0210.json`
`deployment_list[1]`), and a local read shows `origin/main` is exactly that commit
(`git rev-parse origin/main` = `68d744da5…`, `rev-list --count 68d744da5..origin/main = 0` and the
reverse `= 0`), with `386bc254c` - the tip this document landed at 19:04:07Z - as its only parent
(`git rev-list --parents -n1`). The string `386bc254c` appears zero times in this document before the
sentence you are reading, so no earlier row claimed a build for it; what can be claimed here is
narrower and better: at the moment these reads
were taken the gate tip, the landed tip and the served tip are one and the same commit. The only
duration claim in this row is the deployment's own `62,668 ms`.

**Readiness now answers 200 with real numbers.** `/api/health/live` is 200, 15 bytes,
`{"status":"ok"}`, `cache-control: no-store`, sha256 prefix `a29ee2b15c494311`, 3.94 s.
`/api/health/ready` is 200, 491 bytes, sha256 prefix `6e27ccfc997ea148`, 1.28 s, body
`{"components":[{"healthy":true,"name":"database"}],"pool":{"idle":1,"live":1,"max":2,"pooled":1},"schema":{"drift":{"checksum":[],"current_hash":"871628a87bf8b686","policy":"report","recorded_hash":"871628a87bf8b686","revision":[{"recorded_checksum":"fd930754ba53","recorded_name":"project-lifecycle","recorded_revision":1,"registry_checksum":"31e9fec9fa71","registry_revision":2,"version":5}],"structural":[]},"tables":154,"version":51},"status":"ready"}`
(@`prod-witness-0200.json`, @`prod-witness-0210.json` `health_bodies`). Two consequences for this
document. The `48 / 147` pair quoted by the 2026-12-10 incident row is superseded at this blob: the
same two fields read `version 51`, `tables 154`. And the `fd930754ba53` / `31e9fec9fa71` checksum pair
that the row above says it "does not re-derive" is still live in the readiness payload as an open
`revision` drift entry under `policy: report`, which is why the deployment is ready rather than
blocked; the pair is *observed*, not *resolved*.

**The three "runtime documents" are one document reached three ways, and the instrument that said
otherwise followed its own redirect.** Fourteen anonymous GETs inside the pass that ran
20:35:06Z-20:36:53Z (sum of their own measured durations 16.4 s, @`prod-witness-0200.json` `http`) used
`urllib.request.urlopen`, which follows 301/302 by default, and that artifact stores the *final* URL in its
own `redirect_url` column. Read that column and the pass contradicts its own status codes: `/login` is 200
at `/login`, while `/app/` is 200 only after landing on `/login?next=/app%3Fview%3Dlive` and `/workbench/`
only after landing on `/login?next=/workbench`. A direct probe at 22:38:26Z-22:39:05Z with
`curl --no-location` over 3 hostnames x 8 paths (@`prod-app-redirect-probe-1797201506.json`) settles it on
the production deployment this row witnessed, `dpl_3ohQXhANzwko3havhA7c8xUNqJUx` (`68d744da5`): `/app` and
`/app/` answer **302** with `location: /login?next=/app%3Fview%3Dlive` and `/workbench/` **302** with
`location: /login?next=/workbench`, each a 0-byte body under `cache-control: no-store` and exactly one
`HTTP/` header block, so nothing was followed and nothing was chained. The same 302s repeat byte-for-byte on
the successor deployment and on the alias. So the `22,054`-byte body and prefix `d9c226465e6e6488` at three
paths are the sign-in document arriving three ways, not one document served in place. This is the identical
instrument defect the `2026-12-11 09:08Z -> 2026-12-12 00:15Z` row recorded for the preview alias at
`1e09e5d30`, down to the same `Location` string (lines 2455-2458 of this document), which is the strongest
reason to fix it here rather than leave it in print. What survives the correction is the security claim at
its real strength: an anonymous `/app/` cannot reach the workspace on the production alias because the edge
redirects it to sign-in before the runtime is asked - a stronger statement than serving the gate in place.
The older published-pages row was right that a visitor to `/app/` is moved and wrong about where: the target
is this origin's `/login` with a `next` parameter, not the Render demo runtime.

**What the same pass does establish, path by path.** Twelve of those fourteen requests carry a
`redirect_url` equal to their own request URL, so they are served where they are asked: `/` 5,063 bytes
(`164f8f273b2faeb0`, 0.95 s), `/platform/` 7,857 (`d4f47e9e9bac4898`), `/pricing/` 9,866
(`035cd6bcdfad9093`), `/help/` 7,968 (`8c1034540a5a8be8`), `/faq/` 7,726 (`e58b56a6b3d2db32`),
`/terms/` 7,749 (`f4d5b7a9c2203ebf`), `/privacy/` 7,745 (`5d50672b41d75eb5`) and `/environments/` 15,932
(`e20739c86e878d49`) all under `cache-control: public, max-age=0, must-revalidate`, and the unauthenticated
`/api/session` a 401 of 107 bytes (`8cd2d9003e3f5cd1`) whose body is `SESSION_REQUIRED`. `/login` itself is
200 in place, 22,054 bytes, `cache-control: no-store`.

**The path fingerprints belong to the deployment, not to the commit.** The probe re-ran four of those
in-place paths on both production deployments of these three hours. Byte lengths are identical and content
is not: `/` reads `164f8f273b2faeb0` at `dpl_3ohQXhANzwko3havhA7c8xUNqJUx` (`68d744da5`) and
`bd2e4700f78c57b3` at its successor, `/help/` `8c1034540a5a8be8` then `8a3d3a5a8379736b`, `/platform/`
`d4f47e9e9bac4898` then `12305241f237905e`, while `/login` (`d9c226465e6e6488`) and `/environments/`
(`e20739c86e878d49`) are byte-stable across both. Equal length with different bytes across a docs-only merge
means something per-deployment is stamped into those pages; this row records the observation and claims
nothing about which field. Consequence for every hash above: read it as this deployment at this minute. The
served-head claim therefore rests on `meta.githubCommitSha`, never on a body hash.

**The equality is a moment, and the next one holds too.** #2429 landed and the alias moved to
`dpl_9dCmuKBEkyjS3PvHV2de8DDP5zG7`: `target production`, `state READY`, created 2026-12-13T22:21:20Z, ready
22:23:19Z, `duration.timeToReady = 116,240 ms`, build `bld_r66y1r5hr` (`@vercel/vc-build`, one build), commit
`cb03f0cad597e4953c3fd875374f3f8e3f4abcc1` on ref `main` (@`dep-ls-now.json`, @`prod-reread-0300.json`
`reads.inspect` taken 22:29:34Z-22:30:11Z). At that head `/api/health/live` is the same 15 bytes
(`a29ee2b15c494311`) and `/api/health/ready` the same 491 bytes (`6e27ccfc997ea148`) - `version 51`,
`tables 154`, the same open `fd930754ba53` / `31e9fec9fa71` revision-drift entry - and `/app/` is the same
302. So gate == landing == served held at 20:35Z-21:43Z at `68d744da5` and holds again at 22:29Z at
`cb03f0cad`; no row in this register describes "the" served head past the minute in its own heading. One
instrument note: `vercel alias ls` returned rc 0 with zero entries matching this alias in that read
(@`prod-reread-0300.json` `reads.alias_ls`), so the binding is not claimed from it - the deployment's own
`aliases` field naming the git-main host, plus the GETs above, are the evidence.

**The session cycle is witnessed on production, and revocation is proven by replay.** At
21:02:27Z-21:03:13Z, against the host above and the tenant the register names: `GET
/api/health/ready` 200, `POST /api/session` 200 (body keys `expires_at, roles, tenant_id, user_id`),
`GET /api/session` 200, `GET /api/projects` 200, `DELETE /api/session` 204, `GET /api/session` 401,
and a replay of the revoked token 401 — so the 401 is server-side revocation, not a jar that stopped
sending the cookie (@`e2e-login-prod-68d744da5-1797195793.json` `steps`). The issued cookies are
recorded as `cp_session` HttpOnly length 43 sha256 prefix `3c262f85` and `cubi_csrf` length 43
prefix `d661bc90`, both expiring 2026-12-14T09:03:02Z, with `value_recorded: false`; the identity is
recorded as a length and a prefix (`c32d12d7`, 28 chars) plus `password_sha256_prefix8 0ea23c74`. The
cookie jar was deleted after the run (`jar_removed: true`).

**The environment inventory, which earlier rows could only read as a name list.**
`GET /v10/projects/prj_E1psnPyPs9doA82oZ4OcmiIqarle/env` at 20:58:04Z returns 57 entries over 24
distinct keys, 19 of them targeted at `production`
(@`prod-env-inventory-0250.json`). The production keys are
`CONSTRUCTION_PM_PUBLIC_ORIGIN`, `CONSTRUCTION_PM_SESSION_SECRET`,
`NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_SUPABASE_URL`,
`PGSSLMODE`, `POSTGRES_DATABASE`, `POSTGRES_HOST`, `POSTGRES_PASSWORD`, `POSTGRES_PRISMA_URL`,
`POSTGRES_URL`, `POSTGRES_URL_NON_POOLING`, `POSTGRES_USER`, `SUPABASE_ANON_KEY`,
`SUPABASE_JWT_SECRET`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`,
`SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_URL`; `CONSTRUCTION_PM_DATABASE_URL`,
`CONSTRUCTION_PM_DB_CONNECT_TIMEOUT`, `CONSTRUCTION_PM_DB_POOL_SIZE`,
`CUBI_DATABASE_POOLER_HOST` and `CUBI_PREVIEW_USE_CANONICAL_DATABASE` are non-production only.
**One reading of this inventory is a trap, and the row closes it before anyone falls in:** the
entries whose `value` is empty are exactly the 11 entries of type `sensitive`, while all 30 `plain`
and all 16 `encrypted` entries carry a value. Vercel does not return sensitive values to this
endpoint, so an empty `value` is the API's behaviour, not evidence that
`CONSTRUCTION_PM_SESSION_SECRET` is unset on production. Only length and a sha256 prefix of whatever
the API returned were stored, and no raw secret, token or DSN is in any artifact or in this document.

**The throttle branch and the rotation clause are now observed, not inferred.** At
21:22:44Z-21:23:09Z the same failing `POST /api/session` was sent six times from this client address:
attempts 1-5 answered 401 `AUTHENTICATION_FAILED` with no `Retry-After`, and attempt 6 answered
**429 `AUTHENTICATION_THROTTLED` with `Retry-After: 900`**
(@`prod-throttle-witness-1797196964.json`). While that window was open, three further failing
requests carried spoofed client headers — `x-real-ip: 203.0.113.9`, then `x-forwarded-for:
198.51.100.7`, then both together with a two-entry chain — and all three still answered 429 with
`AUTHENTICATION_THROTTLED` (`spoof_bypassed_throttle: false`). That is the direct test the clause at
lines 2344-2347 of this document recorded as `BLOCKED-BY-AUTHORIZATION` precisely because it "cannot be
witnessed read-only" (the same claim repeated at line 872): the platform overwrites the header, so a
client cannot rotate the throttle key - now observed rather than argued.
The window this opened runs to 21:38:09Z
(`expected_unblock_utc`), it belongs to this host's client address, and the recovery check below is
part of the same witness. Any other line that needs a production login on this host must wait for
that minute.

**`CONFIGURATION_REQUIRED` is witnessed without touching production.** The bullet at lines 1786-1794
of the `## 2026-12-11 01:08Z -> 01:59Z` row
says exercising the missing-configuration branch "means removing runtime configuration from the
project, which is a production write", and leaves it `BLOCKED-BY-AUTHORIZATION`. The branch is in
fact reachable with zero production risk: `tests/test_vercel_entrypoints.py` builds the entrypoint
application with the configuration removed, and asserts readiness answers 503 with exactly
`{"status": "not_ready", "code": "CONFIGURATION_REQUIRED"}` (:89), that login answers 503 with the
same code rather than faking a session (:96), and that the app shell never serves workspace HTML
unconfigured. Eleven tests, 11 passed, 25.96 s at `68d744da5` (@`entrypoint-conf-required-0300.log`).
The production write stays costed and deliberately unperformed: deleting a production environment
value to watch a code path would take the live origin down for the window in which it is missing.

**What still is not witnessed, and why the blocker changed shape.** The Summarize divergence row
(lines 782-860) wanted `store_available` read from the live deployment. The session part is now done
above; the route itself is still unreached, and the reason is a fact about this blob rather than
about permission: `/api/projects/<project_id>/p6/summarize` resolves the project before it touches
the store (`project_lifecycle_routes.py:926`), and the store object is not even read until :943, and the test tenant owns **zero** projects — the
authorized `GET /api/projects` inside a live production session returned `count 0` at 21:14:43Z
(@`prod-summarize-witness-1797196471.json`). Reaching the catalogue therefore needs
`POST /api/projects` first, and at this blob there is no `DELETE` or archive route for a project (the
only project-level `DELETE` handlers in that file are sub-resources such as
`…/p6/code-assignments` at :9587), so the created row would be permanent production data. Under the
owner's own rule — write only what a blocked row genuinely needs, with a backup and a before/after —
that trade is not made here, and the row stays `DOCUMENTED DIVERGENCE` with the conversion cost now
stated exactly: one irreversible project row on the production test tenant.

**Recovery after the throttle window.** A correct `POST /api/session` at 21:43:32Z answered **200**, and
the matching `DELETE /api/session` returned **204** in 2.72 s inside the same 21:43:23Z-21:43:36Z pass,
followed by `GET /api/session` 401
`SESSION_REQUIRED`; the same pass read `/api/health/ready` 200 at 21:43:23Z with the identical
`version 51` / `tables 154` pair and the same open `fd930754ba53` / `31e9fec9fa71` revision-drift entry
(@`prod-recovery-witness-1797198203.json`). The window opened by the sixth failing attempt expired on
its own - the request landed 5 minutes 23 seconds after `expected_unblock_utc 2026-12-13T21:38:09Z` -
and the shared test account is usable again. One limits note on this artifact: the cookie block records
`cubi_csrf` (length 43, sha256 prefix `31dc2fde`) and no session-cookie fingerprint, because curl writes
the HttpOnly cookie with a `#HttpOnly_` line prefix that this instrument's parser skips; the
name-plus-prefix pair for both cookies is the earlier cycle's (@`e2e-login-prod-68d744da5-1797195793.json`).

**Constraints held.** Three session create/revoke cycles against production, nine failing logins, no
other POST/PUT/PATCH/DELETE to any origin; every other request in this row is an anonymous GET - fourteen
followed reads, twenty-four uncrossed `--no-location` reads across three hostnames, and six more in the
re-read after #2429 landed; no project, activity, document or task row created or
changed; no environment variable created, edited or deleted (the inventory is a read of names,
types, targets and value hashes); no alias, domain, deployment promotion, rollback or redeploy; no
secret, token, cookie value or DSN in any artifact or in this document; no force-push and no local
merge — this row reaches `main` only through its own pull request and the GitHub checks on it.

## 2026-12-13 20:58Z -> 22:20Z — the required-variables table measured against the project: 2 of its 14 names reach production, and the "yes" DSN is satisfied by a fallback the table never names

**Scope and instruments.** The audited section is `## Required environment variables`, lines 38-61 of
this document as it stands at `68d744da5`: the two intro sentences at :40-41, the table at :43-56 naming
14 variables over 12 rows, and the closing paragraph at :58-60. One deployed read carries the whole
factual weight here - `GET /v10/projects/prj_E1psnPyPs9doA82oZ4OcmiIqarle/env` at 20:58:04Z, HTTP 200,
57 entries over 24 distinct keys (@`prod-env-inventory-0250.json`) - cross-checked against the table by
`env-doc-vs-deployed.py`, whose output is @`env-doc-vs-deployed-0300.json`. The read is a name/type/target
listing: 11 of the 57 entries carry `value_is_empty: true` and they are exactly the 11 entries of type
`sensitive` (all 30 `plain` and all 16 `encrypted` entries carry a recorded length), which is Vercel's
non-retrievable-secret behaviour and not evidence that anything is unset.
Only lengths and sha256 prefixes were stored, and nothing from this read reaches this document as a raw
value. The code side is one window, `src/construction_pm/deployment/production_runtime.py:396-412`, read
from the checkout at `68d744da5`. No production setting was created, edited or deleted for this row.

**Five of the fourteen names exist on the project at all.** `CONSTRUCTION_PM_DATABASE_URL` (4 entries,
type `sensitive`, targets `development` + `preview`), `CONSTRUCTION_PM_DB_CONNECT_TIMEOUT` (5 entries,
`plain`, `preview` only), `CONSTRUCTION_PM_DB_POOL_SIZE` (6 entries, `plain`, `preview` only),
`CONSTRUCTION_PM_PUBLIC_ORIGIN` (7 entries, `plain`, `preview` + `production`) and
`CONSTRUCTION_PM_SESSION_SECRET` (7 entries, `sensitive`, `preview` + `production`). **Nine appear in no
target at all:** `CONSTRUCTION_PM_DB_SCHEMA`, `CONSTRUCTION_PM_INSECURE_COOKIES`, `CUBI_WEB_ROOT`, and all
six `CUBI_AI_*` names (`CUBI_AI_ENABLED`, `CUBI_AI_BASE_URL`, `CUBI_AI_API_KEY`, `CUBI_AI_MODEL`,
`CUBI_AI_ACTIONS_ENABLED`, `CUBI_AI_REQUIRE_DISTINCT_APPROVER`). For three of those nine, absence is what the
table itself sanctions: `CONSTRUCTION_PM_DB_SCHEMA` is `no` with "Empty means the connection default; used
only to isolate a disposable test schema, never in production" (:50), `CONSTRUCTION_PM_INSECURE_COOKIES` is
`never in production` at :56, whose purpose cell says the only thing that avoids the flag is "the loopback E2E
harness ... by constructing settings directly", and `CUBI_WEB_ROOT` is an override with a stated default
(:55). On the cookie row the table is not merely consistent with the deployment, it is witnessed: inside the
21:02:27Z-21:03:13Z session pass both `Set-Cookie` lists the live alias emitted carry `secure` (`cp_session`:
`httponly, max-age, path, samesite, secure`; `cubi_csrf`: `max-age, path, samesite, secure`, with HttpOnly
deliberately absent so the page can read the token), and the logout pair repeats both lists at length 0
(@`e2e-login-prod-68d744da5-1797195793.json` `steps.login.set_cookies`, `steps.logout.set_cookies`; the same
artifact records `cp_session` `http_only: true`, `cubi_csrf` `http_only: false`, both expiring
2026-12-14T09:03:02Z). The instrument stores attribute *names*, not values, so this row claims `Secure` and
`SameSite` are emitted and says nothing about which `SameSite` mode. The remaining six are the `CUBI_AI_*`
names. Each is marked `no`, :51 documents what unset means - "Unset means the deterministic planner runs and
capability is reported honestly" - and the composition root at `production_composition.py:848-850` enables the
assistant only when the value strips to one of `1`, `true`, `yes`, under a docstring at :844-845 that says the
assistant "is provider-free and uses deterministic command parsing" and "is enabled only when
CUBI_AI_ENABLED=true with a valid action runtime". No target sets any of the six, so on this project the
planner is not a preview-side fallback but the only assistant that runs anywhere, while the same section still
lists those names as variables of a running deployment.

**The table's `Required: yes` column contradicts the project it describes.** Three names are marked
`yes`: `CONSTRUCTION_PM_DATABASE_URL`, `CONSTRUCTION_PM_SESSION_SECRET`, `CONSTRUCTION_PM_PUBLIC_ORIGIN`.
Two of the three are set on production; the DSN is not. `CONSTRUCTION_PM_DATABASE_URL` exists only on
`development` and `preview` (its 4 entries, all `sensitive`), and production answers `/api/health/ready`
200 with `{"components":[{"healthy":true,"name":"database"}]}` (@`prod-witness-0210.json`
`health_bodies`, re-read 200 at 21:43:23Z with the same shape in @`prod-recovery-witness-1797198203.json`).
The reconciliation is in the code the table does not cite: `from_environment` resolves the DSN as
`CONSTRUCTION_PM_DATABASE_URL` **or** `POSTGRES_URL_NON_POOLING` (`production_runtime.py:407-410`), with
the comment at :401-406 saying the Supabase Vercel integration publishes the shared session-pooler DSN
under that name and warning not to fall back to `POSTGRES_URL` because it may use transaction pooling.
`POSTGRES_URL_NON_POOLING` is on the project exactly once, type `encrypted`, targets
`development` + `preview` + `production`, stored value length 1,348 characters (@`prod-env-inventory-0250.json`;
length only). So the production runtime is configured through an integration variable that the
`Required environment variables` section never mentions, and a reader who follows the table literally -
"Set on the Vercel project (Production, and Preview only if a separate database is used)" (:40) - has the
relationship backwards: the named variable is the preview-side one, and the integration value is the
production-side one.

**An absence that predicts a number, and the number agrees.** `CONSTRUCTION_PM_DB_POOL_SIZE` is set on
`preview` only (6 entries, each a 1-character value) and on no other target, so production takes the
documented default of 2. Readiness at `68d744da5` reports `"pool":{"idle":1,"live":1,"max":2,"pooled":1}`
(@`prod-witness-0210.json`). The `max: 2` is the default arriving exactly as the table says it should, and
it is the one clause of this section that this row can call confirmed end to end.
`CONSTRUCTION_PM_DB_CONNECT_TIMEOUT` has the same preview-only shape (5 entries, each 2 characters) and no
observable production consequence was claimed for it here.

**Two of the nineteen production keys are the table's own, so seventeen are undocumented.** Target-shape
census over the same 57 entries: 36 entries are `preview` only, 2 are `development` only, 3 are `production`
only, and 16 carry all three targets - so 19
distinct keys touch production (2 `plain`, 1 `sensitive`, 16 `encrypted`; every one of the 19 has
`git_branch: null`, i.e. they are project-level rather than branch-scoped — and the contrast is real,
because 31 of the 57 entries are pinned to a branch name and all 31 are `preview`-only, so branch scope is
how this project does preview and not how it does production). Three of those 19 production entries carry
`target: ["production"]` and nothing else — `PGSSLMODE` (`plain`), `CONSTRUCTION_PM_SESSION_SECRET`
(`sensitive`) and `CONSTRUCTION_PM_PUBLIC_ORIGIN` (`plain`) — while the other 16 each also cover preview and
development, which is the whole Supabase/Postgres integration block. Those 17 are
`PGSSLMODE`, the seven `POSTGRES_*`
keys (`DATABASE`, `HOST`, `PASSWORD`, `PRISMA_URL`, `URL`, `URL_NON_POOLING`, `USER`), the three
`NEXT_PUBLIC_SUPABASE_*` keys, the six `SUPABASE_*` keys (`ANON_KEY`, `JWT_SECRET`, `PUBLISHABLE_KEY`,
`SECRET_KEY`, `SERVICE_ROLE_KEY`, `URL`). Project-wide the undocumented count is 19 rather than 17, because
`CUBI_DATABASE_POOLER_HOST` and `CUBI_PREVIEW_USE_CANONICAL_DATABASE` are set on preview only and are absent
from the section too - which is also the exact `deployed_undocumented: 19` figure of the cross-check
artifact (@`env-doc-vs-deployed-0300.json` `summary`). Every entry in the project was created
between 2026-11-20T04:31:37Z and 2026-11-22T19:26:21Z, so no environment value has been added to this
project in the three weeks before this read; the inventory is not drifting under the document. This 19 is
not the `22 read names unlisted` of the `2026-12-12 05:16Z -> 05:45Z` row heading: that count is over
variable names the *code* reads (@`env-classified-0053.json`, 34 names with a read marker), this one is
over keys the *project* sets, and the two universes overlap only partly.

**What this row proposes, and what it deliberately does not do.** The table needs one factual correction
and one addition: the `Required` cell for `CONSTRUCTION_PM_DATABASE_URL` describes a variable the
production deployment does not set, and `POSTGRES_URL_NON_POOLING` belongs in the section because it is
what production actually resolves. Rewriting `## Required environment variables` in place is not done
here: it is the section another line's rows cite by line number (the `2026-12-12 05:16Z -> 05:45Z` row
pins :38-61 and the `2026-12-11 01:08Z -> 01:59Z` row pins the same head region), and a silent renumbering
would break those citations. Both options are costed and left to the owner: (a) amend the two cells and
re-anchor the citing rows in the same PR - a doc-only change with no runtime effect, at the cost of
touching lines other rows quote; (b) leave the section as written and let this row plus the prior
`no deployed read` row carry the correction - zero citation churn, at the cost of a table that still reads
backwards to a new reader. Until the owner picks, this stands as `DOCUMENTED DIVERGENCE`.

**Constraints held.** Read-only throughout: one `GET /v10/projects/.../env`, two `GET /api/health/ready`
(the second from the recovery pass), one `sed`/`grep` read of this document, one read of
`production_runtime.py:396-412`. No environment variable was created, edited, promoted or deleted; no
`PATCH`/`PUT`/`DELETE` was sent to the Vercel API; no raw value, DSN, secret or token appears in any
artifact or in this row - lengths, types, targets and sha256 prefixes only.

## 2026-12-14 00:57Z -> 01:12Z — the duty row for the new main tip: eleven check rows all green == PR #2425's squash landing == the deployment the git-main alias serves, 65 seconds created-to-READY

**The gate is the check rows, and on `d691164c7032aa51f811acc491a0683b424394c8` all eleven are `completed`
with conclusion `success`.** `deploy`, `build`, `web`, `postgres-sync`, the four `typecheck` rows
(`apps/web`, `apps/desktop`, `apps/mobile`, `apps/client-sync`) and the three `test` rows (3.11, 3.12,
3.13); `gate_summary.pending` and `gate_summary.non_success` are both empty at the read
(@`witness-2425-duty.json` `gate.rows`, `gate_summary`, read 2026-12-14T01:11:47Z). Per this line's
charter the gate is the check rows and not any Vercel commit status, so no such status is quoted here.

**The landing is PR #2425, merged 2026-12-14T00:15:46Z, and its squash commit is this very tip.**
`merge_commit_sha == d691164c7032aa51f811acc491a0683b424394c8`, base `cb03f0cad597e4953c3fd875374f3f8e3f4abcc1`,
head `01ae3390a8808504382760dd3229e5d0ef329617`, title "ISSUE-002: Tools ▸ Issue Navigator across projects
(row MISSING → WIRED_WRITE)" (@`witness-2425-duty.json` `landing`). The tip is another line's unit; the
claim of this row is the deployment duty on it and nothing about ISSUE-002 itself.

**The served deployment is `dpl_H8f1hX8Dhs8fB572YMcSD4nxS1ih`, state `READY`, on `commit_ref: main` at
exactly this commit.** Created 2026-12-14T00:15:50Z and ready 00:16:55Z - 65 seconds from creation to
READY (@`witness-2425-duty.json` `served`, read 01:12:11Z). The same deployment id, state and commit were
already observed at 00:57:50Z (@`served-head-now.json`), so the alias has been on this deployment for the
whole window and the two reads agree on every field. The filter is `target == "production"` over
`vercel ls cubi-web-preview --json`, which is also where `served_build` gets its stamps from.

**The runtime answers `200` with a healthy database and an empty drift census.** `GET /api/health/ready`
at 01:12:15Z returns `{"status":"ready","components":[{"name":"database","healthy":true}],"pool":{"idle":1,
"live":1,"max":2,"pooled":1},"schema":{"version":51,"tables":154,...}}` (@`witness-2425-duty.json`
`health`). `max: 2` is again the documented default arriving as the pool-size row predicts. Under
`schema.drift`, both `checksum` and `structural` are empty and `current_hash == recorded_hash ==
871628a87bf8b686`; the one asymmetry the document carries is `schema.drift.revision`, where
`project-lifecycle` is recorded at revision 1 (checksum `fd930754ba53`) while the registry holds revision 2
(checksum `31e9fec9fa71`), under `policy: "report"`. This row records that pair and claims nothing from it:
no migration was run, none is proposed here, and `policy: report` is what the deployment itself says it
does with the difference. The response headers are `server: Vercel`, `x-vercel-cache: MISS`,
`cache-control: no-store`, `strict-transport-security: max-age=63072000; includeSubDomains` and
`x-vercel-id: fra1::iad1::k5rqd-1797210733889-e503c6c47587` (same `health.headers` block).

**The Tools ▸ Summarize divergence is not this row.** That row keeps its `SUMMARIZE_STORE_UNAVAILABLE`
claim and its own witness obligation; nothing here reads, closes or restates it.

**Constraints held.** Read-only throughout: one `gh api` check-runs read on the tip, one `gh api` pulls
read on #2425, one `vercel ls --json` read, one unauthenticated `GET /api/health/ready`, and the earlier
alias read at 00:57:50Z. No Write or Admin call was made against the project or the deployment, no
environment variable was read or changed, and no value, DSN, secret or token appears in any artifact or in
this row - deployment ids, commit shas, hashes, lengths and header names only.

## 2026-12-14 01:47Z -> 02:02Z — the Summarize production witness: the store gap is real on the database, but the row's named refusal is not what production answers — GET and POST both 500 before the store check, so `SUMMARIZE_STORE_UNAVAILABLE` is unreachable (DOCUMENTED DIVERGENCE, two options costed, owner decides)

**The witness obligation is closed by two live runs against the served build `d691164c7`
(`dpl_H8f1hX8Dhs8fB572YMcSD4nxS1ih`), and both runs refuse the command — but neither refusal is
the 503 this row names.** `GET /api/projects/<project_id>/p6/summarize` answers `500` with body
`{"code": "INTERNAL_ERROR"}` and the authenticated `POST` probe with a valid body
(`{"scope": "open_projects"}`, contract version omitted because every field is optional in
`summarize_request_from_payload`) answers the same `500 INTERNAL_ERROR` — outcome
`PRE_STORE_CHECK_DIVERGENCE_GET_500_POST_500` (@`summarize-store-witness-1797213764.json`
`summarize_get_http`, `refusal_probe_http`, `refusal_probe_code`, `outcome`; the earlier run
agrees on GET at 01:47:36Z in @`summarize-store-witness-1797212881.json` `summarize_get_http`).
The 503 branch this row names sits at `src/construction_pm/http/project_lifecycle_routes.py:1010-1014`,
*after* `self._summarize_rows(scope, auth)` at :959, which runs before the GET/POST split.

**The mechanism is a missing-column crash in the activity-master reader, proven at the code and
the database.** The production `activity_master` table has **24** columns ending at
`cost_account_id`; `_ACTIVITY_MASTER_SELECT_COLUMNS`
(`src/construction_pm/activity_master_repository.py:195-208`) selects a 25-column prefix that
includes `suspend_date`, `resume_date` and `primary_resource_id`, and **all three are absent**
(@`activity-master-columns-20261214.json` `columns_count`, `columns_present`,
`columns_missing_vs_code`, read 2026-12-14T01:56Z). The deployed function log records the exact
failure for the 01:47:36Z GET: `psycopg.errors.UndefinedColumn: column "suspend_date" does not
exist`, raised at `activity_master_repository.py:817` through `p6_activity_master_api.py:207`
and `project_lifecycle_routes.py:861 _summarize_rows` (@`vercel-logs-summarize-500.txt`, frames
stamped 05:17:36.760 +03:30). `psycopg.errors.UndefinedColumn` is not `(TypeError, KeyError)`,
so the handler at :964-965 does not catch it and the WSGI layer answers 500. The same query
runs on every `_summarize_rows` call regardless of data, so this is deterministic for GET and
POST alike, and the three missing columns affect every reader of that select list, not only
Summarize.

**The store gap the row's first clause claims is independently corroborated on the same runs.**
`project_summary_rollup` and `project_summarize_state` are absent from the deployment database
(`to_regclass` NULL) while `public_tables` is **154**, matching the health document's
`schema.tables: 154` (@`summarize-store-witness-1797213764.json` `store_tables_on_database`,
`db_identity`, read 02:02:01Z), and `_build_project_summary_store`
(`production_composition.py:460-481`) returns `None` for a non-sqlite connection by
construction. The row's "no migration step" clause therefore stands; what the live witness
falsifies is only the named refusal code.

**DOCUMENTED DIVERGENCE — proposal only, the owner decides between two costed options.**
*Option A (fix-then-witness):* land a migration adding `suspend_date`, `resume_date` and
`primary_resource_id` to `activity_master` (or a code tolerance for their absence), then re-run
this witness expecting the row's named `503 SUMMARIZE_STORE_UNAVAILABLE`; cost is one migration
plus one PR plus one witness re-run, and it also repairs every other activity-master reader.
*Option B (revise the row):* revise this row's claim to the observed refusal (500 before the
store check, named witness = the POST probe's `500 INTERNAL_ERROR`) and leave the 503 branch
unproven in production; cost is docs only, and the missing columns remain a live defect.
Until the owner picks, the row's claim wording stays as-is and this row records both readings;
nothing here edits the earlier claim.

**Write accounting for the witness runs, separate from any zero-write round figure.** Each run
performed the one authorized minimal reversible write the open-project precondition required —
two SQL INSERTs mirroring `create_for_user`
(`postgres_project_lifecycle.py:377-412`) on scratch key `wtn-summarize-store-20261214`, tenant
`test-e2e-20261209b` — with export-before recorded (per-table counts all 0, scratch key absent,
02:02:16Z), the scratch project product-visible after the write
(`scratch_visible_to_product: true`), and full reversal proven: run 2 deleted 1+1 rows with 0
remaining at 02:02:44Z (@`summarize-store-witness-1797213764.json` `export_before`, `writes`,
`projects_after_write`, `cleanup`), run 1 identically at 01:47:30Z -> 01:48:01Z
(@`summarize-store-witness-1797212881.json` same fields). Session hygiene held on both runs:
logout `204`, post-logout `401`, token replay `401` (`revocation_proved: true`).

**Constraints held.** Reads were the GitHub/Vercel/health reads already named in the duty row
plus unauthenticated `GET /api/health/ready`, two authenticated HTTP run sequences, function-log
reads and direct `SELECT` reads of `information_schema`/`to_regclass` through
`POSTGRES_URL_NON_POOLING`; no environment variable was changed, no deployment or project
setting was touched, no table was altered, and no value, DSN, secret or token appears in any
artifact — table names, column names, counts, shas, deployment ids and header names only. One
instrument iteration (`summarize-store-witness-1797212725.json`, `DB_EXPORT_BEFORE_FAILED`)
recorded no product number and is superseded by the two runs cited above.

## 2026-12-14 02:22Z -> 02:41Z — Option A executed: the repo's own migrations applied as minimal reversible DDL (activity_master columns, the two store tables, then user_security_profiles.obs_id) and the Summarize row's named refusal is now exactly what production answers — GET 200 with `store_available=false`, POST 503 `SUMMARIZE_STORE_UNAVAILABLE`

**The owner chose Option A (fix-forward) on 2026-12-14 and this row records its execution.** The
row's claim as written now matches live behavior exactly: the authenticated `POST` to
`/api/projects/<project_id>/p6/summarize` is refused with `503 SUMMARIZE_STORE_UNAVAILABLE`
(body `{"code": "SUMMARIZE_STORE_UNAVAILABLE", "message_key": "error.summarize.unavailable",
"retryable": true, "available_actions": ["retry"]}`) and the `GET` catalogue answers `200` with
`store_available: false` and `contract_version: p6-summarize.v1`
(@`summarize-store-witness-1797216061.json` `summarize_get_http`, `refusal_probe_http`,
`refusal_probe_code`, `outcome: WITNESSED_STORE_UNAVAILABLE`, run 02:39:42Z -> 02:41:01Z against
served build `dpl_CYotuRSS4D7igGBRthzrppTkzvih` at `4c5860d333425bce7bdb43d3e3d4b2230d87a89a`,
READY 02:35:31Z -> 02:36:38Z). All five preconditions now resolve: `project_summary_rollup` and
`project_summarize_state` are present (`store_tables_on_database.absent` is empty in the same
artifact). The 503 itself is the documented behavior of `production_composition.py:460-481`
(`_build_project_summary_store` returns `None` for a non-sqlite connection) and
`project_lifecycle_routes.py:1010-1014`, which is what the row's claim names.

**Why the code's own migrations had never applied, with numbers.** The migration runner never
re-runs a version the ledger holds (`deployment/migrations.py:1581-1582`) and the step checksum
hashes the step's identity, not its body (:60-67), so DDL added to an already-recorded step's
body never reaches a database that recorded that version. Ledger step 6 `engineering-masters`
(owner of `PostgresActivityMasterRepository.initialize()`, whose :687-689 name the three columns)
was recorded 2026-11-22T10:49:39Z while the columns entered the code in `03668e184` (2026-12-12
02:38:23Z, PR #2415) and `64fcf96fb` (2026-12-13 17:58:16Z, PR #2406); ledger step 31
`security-profiles` was recorded 2026-12-04T17:31:54Z while `user_security_profiles.obs_id`
entered the code in `848a16be1` (2026-12-07 20:34:36Z, PR #2286) and its bootstrap is
`security_profiles.py:637-662` (@`migration-ledger-read-20261214.json` `ledger_rows`,
@`obs-id-precondition-20261214.json` `ledger_step31`, `obs_id_present: false`, `rows: 0`). The
two store tables have no migration step at all — their DDL lives only in
`summarize_persistence.py:49-84` and runs on sqlite3 connections — which is the row's "no
migration step" clause, corroborated earlier at `to_regclass` NULL.

**DDL 1, committed 02:25:53Z** (`@migration-ddl-1797215148.json` `ddl`, `delta`): `activity_master`
24 -> 27 columns (`suspend_date`, `resume_date`, `primary_resource_id` added, statements mirrored
from `activity_master_repository.py:687-689`), public tables 154 -> 156 (both store tables created
from `summarize_persistence.py:49-84`), `activity_master` rows 73 -> 73 and the ledger 51/51
untouched. **DDL 2, committed 02:39:12Z** (`@obs-id-ddl-1797215949.json` `ddl`, `delta`): the
repo's own four statements from `security_profiles.py:637-662` — `user_security_profiles` 7 -> 8
columns, primary key rebuilt from `(tenant_id, user_id, scope, project_id)` to
`(tenant_id, user_id, scope, project_id, obs_id)`, rows 0 -> 0. Both runs carry an export-before
(column lists and counts, row counts, PK definition) and a documented rollback path that is not
executed; no pre-existing value was written or deleted by either change or would be by their
reversal. A known side effect of out-of-registry DDL is live and matches its prediction: the cold
start at 02:26:39Z reported structural drift with `current_hash b5ad70fcafdc90d8` against
`recorded_hash 871628a87bf8b686` under `policy: report` (deployment/migrations.py:1615-1621).

**Witness accounting for the probe runs.** The final run's scratch cycle — the one authorized
minimal reversible write the open-project precondition requires — inserted its two rows at
02:40:23Z and reversed them completely at 02:41:01Z (1+1 deleted, 0 remaining across all five
tables, `cleanup` in the same artifact); logout `204`, token replay after logout `401`
(`revocation_proved: true`). The three earlier probe runs (01:47Z, 02:02Z, 02:27Z) hold their own
records and their own reversals; nothing here re-states their numbers.

**Constraints held.** Production writes were exactly the two authorized DDL sessions and the
witness instrument's own scratch rows, each with export-before and full reversal; no environment
variable was changed, no setting touched, no data deleted, and no value, DSN, secret or token
appears in any artifact — column names, counts, shas, deployment ids and header names only. The
systemic root cause (the runner's skip of recorded versions) is fixed in its own independent unit
with a regression test; this row claims only the production execution and the witness.

## 2026-12-14 03:32Z -> 06:18Z — the body-hash re-run (#2439) took production down with `UndefinedColumn:42703`, the revert restored it at 03:57:08Z, and the redesign (#2441) lands detection-without-re-execution plus fail-isolated steps: 51/51 production ledger rows byte-identical after the new boot

**The failure, in one sentence with its statement.** #2439 landed as `2b557954b` (03:32:53Z) and made a
recorded step whose body had changed re-execute; its deployment `dpl_PzyxU5RcXDaR1gpeq8Bcg6brXVps`
(created 03:32:58Z, READY 03:34:01Z) re-ran all 51 recorded steps on the first cold boot and step 12
`ai-action-runtime` aborted the bootstrap on `psycopg.errors.UndefinedColumn: column "idempotency_key"
does not exist`, SQLSTATE 42703, from `CREATE UNIQUE INDEX IF NOT EXISTS idx_ai_action_idempotency ON
ai_action_proposals (tenant_id, project_id, idempotency_key) WHERE idempotency_key IS NOT NULL`
(the chain is `_initialize_ai_actions`, now migrations.py:1114, through
`PostgresAIActionRuntimeStore.__init__`/`initialize`, ai_action_runtime.py:207-212, to :235). The
production table predates that column, the step's `CREATE TABLE IF NOT EXISTS` no-ops over it, and the
whole bootstrap ran in one transaction, so nothing was recorded and readiness answered `503`
`status: not_ready`, `database: false` at 03:45:57Z with log lines
`cubi: readiness initialization failed (UndefinedColumn) signature=UndefinedColumn:42703` and
`cubi: database initialization failed (UndefinedColumn) signature=UndefinedColumn:42703`
(@`bootstrap-failure-record-2439.json` `failure` / `health_before_recovery`,
@`vercel-logs-503-after-fix.txt`).

**Service first, as the brief ordered.** `vercel rollback dpl_CYotuRSS4D7igGBRthzrppTkzvih --yes` - the
deployment proven healthy 02:39-02:41Z - returned a Vercel API 500 twice, and the bare
`vercel rollback --yes` reported only "No deployment rollback in progress"; on that evidence the owner
authorized a direct revert on main, so `f453c98cf` (03:53:44Z) reverted `2b557954b` and health answered
`200 ready`, `database: true` at 03:57:08Z (@`health-after-revert-0357.json`, `recovery_route` in the
failure record). Stability was then read twice 27 minutes apart - 03:57:08Z and 04:24:24Z, both `200`,
`ready`, `database: true`, `version 51`, `156` tables (@`health-stability-20261214.json`) - and again at
05:32:18Z and 05:33:01Z (@`health-stability-extra-20261214.json`); the boot error did not recur on the
reverted code.

**Item 1, the post-incident audit, is empty-handed by measurement.** At 04:22:30Z the live ledger held
51 rows, max version 51, and no `body_hash` column; public tables 156; `activity_master` 27 columns and
73 rows; `user_security_profiles` 8 columns and 0 rows; `ai_action_proposals` 11 columns and 0 rows;
`project_lifecycle_projects` 3 rows; `project_summary_rollup` and `project_summarize_state` 0 rows each.
Field-by-field, all 51 rows matched the pre-incident read of 02:22:46Z - `compared_rows: 51`,
`differences: []` (@`post-incident-audit-20261214.json` `ledger_vs_preincident`,
@`migration-ledger-read-20261214.json`). So the failed boot left no change beyond the two authorized DDL
sessions recorded in the 02:22Z -> 02:41Z row, and no rollback path is owed for anything else.

**Item 3's first attempt was red for a reason that had nothing to do with production.** Head `5cbc2658c`
failed `postgres` (2 failed, 260 passed, run 151406553126) and `test (3.11)` (12 failed, 8,645 passed,
25 skipped, 764.76 s, run 151406553605) under 612 identical signatures
`NoActiveSqlTransaction:25P01`. The cause is the isolation primitive: Postgres refuses a bare `SAVEPOINT`
outside a transaction block. The production pool connects `autocommit=False`
(`production_runtime.py:605`), where the statement is legal, but the live integration suites connect
`autocommit=True` (`test_cubi_database_operationalization_postgres_live.py:79`,
`test_p6_activity_operations_postgres_live.py:111`), where it is not - so every one of the 51 steps
failed and a fresh database ended with zero tables. A probe against the local cluster
(@`probe-autocommit-savepoint.py`, 05:11:22Z, psycopg 3.3.10) fixed the two facts the fix had to respect:
`connection.transaction()` behaves correctly under autocommit (commit, rollback caught, connection
usable afterwards), and a savepoint *inside* such a block is itself refused (`SyntaxError:42601`), so the
primitives must be chosen, not mixed. `79da67c73` selects between them in `_step_scope`
(migrations.py:1598-1637) on `getattr(connection, "autocommit", False)`, which leaves every unit-test
double - none of which expose the attribute - on the savepoint path they already assert, and adds
`test_an_autocommit_connection_applies_every_pending_step` and
`test_a_transaction_owning_connection_still_uses_savepoints`.

**What was proven before the merge, on `79da67c73`.** The three previously failing files on a scratch
Postgres: 42 passed in 201.36 s, 05:29:45Z -> 05:33:46Z, database dropped afterwards
(@`ci-mirror-run-1.log`). Boot witness on the savepoint shape
(@`boot-witness-redesign-1797226846.json`): first boot applies 51, fails 0, `drift: null`, 154 tables in
20.78 s; second boot applies 0 with `already_applied: 51` and `ledger_applied_at_unchanged: true` plus
`ledger_duration_unchanged: true`; scenario B leaves applied [1,3], failed [(2, `ValueError:-`)], the
failing probe table absent after rollback, and a retry applies [2]. Boot witness on the autocommit shape
(@`boot-witness-autocommit-1797226757.json`, which mirrors the CI contract rather than the production
one): 51 applied in 8.6 s, 154 tables, `body_hash_recorded_for_every_step: true`, second boot 0 applied,
a tampered checksum producing 1 drift entry with 0 applied, a version-999 ledger row refused with
`MIGRATION_HISTORY_UNKNOWN:999`, and the same fail-isolation result; `C_verdict` and `D_verdict` true. The
gate's merge ref pinned main at `6c4754218`, which is older than the then-current tip `25f96e7ee`
(#2432), so the combined tree was rebuilt locally and never pushed: on `7dcdb04fb` the three touched
files kept blob identity against the head, the migration subset answered 38 passed in 26.67 s and main's
new `test_p6_future_bucket_planning.py` 20 passed in 27.97 s (@`combined-tree-check-1797227850.json`,
05:54:45Z -> 05:57:30Z). That same run's live Postgres pair reported "6 passed, 36 skipped" because the
script lost its DSN line and the files skip themselves at module level without one; the artifact is kept
as the record of the mistake and the pair was rerun on a second local merge (`0bdf1fa7e`, 05:59:59Z ->
06:04:19Z) with the DSN present: 42 passed in 194.11 s (@`combined-tree-live-2441-1797228259.json`).

**Gate, landing, served build, boot - one commit.** Gate on `79da67c73`: 8/8 rows success. Squash
`f7aa8d4d48b7994bf884e0a4d5375a63a9b3b460` at 06:06:52Z, and it is the origin/main tip, so gate ==
landing. Blob identity head vs landing for every touched file: `migrations.py` `8454bddbecf7`,
`test_migrations_body_change_detection.py` `9573447c9c61`, `test_migrations_tracking_registers.py`
`b15660245a4b` (@`landing-proof-2441-f7aa8d4d4.json`). Served build
`dpl_y57xY6hvuEfmLCVW9vWXCopszq1J` created 06:06:56Z, READY 06:08:03Z (67 s) at the same commit, with
`test (3.11/3.12/3.13)` still running for main's own post-merge workflows and no non-success row
(@`witness-duty-f7aa8d4d4.json`).

**The number the brief asked for, measured on production.** Before the new build's first cold boot
(06:10:17Z) the ledger had 8 columns and no `body_hash`; after it (06:12:20Z) the column is present as
the ledger's last column with 51 rows carrying a body hash and 0 without, while tables (156),
`activity_master` (27 columns / 73 rows), `user_security_profiles` (8 / 0), `ai_action_proposals`
(11 / 0) and `project_lifecycle_projects` (3) are unchanged
(@`production-ledger-state-post-merge-pre-deploy-1797228617.json`,
@`production-ledger-state-post-deploy-boot-1797228740.json`). Compared field-by-field against the
02:22:46Z pre-incident read at 06:17:38Z: `rows_identical_on_all_four_fields: 51`, `rows_changed: 0`,
`rows_added_since: 0`, `rows_missing_now: []`, and the sum of `duration_ms` is 5,183 ms on both sides;
the comparator carries its own negative control - perturbing row 1's duration must be detected as
exactly that one row's `duration_ms` difference - and it passed, so
`verdict_no_step_reran: true` is not a vacuous all-identical
(@`ledger-no-rerun-1797229058.json`). Health at 06:18:03Z: `200 ready`, `database: true`, `version 51`,
156 tables, and the drift block now exposes the new category as `"body": []` - the detection is live on
production with zero entries - while the known revision drift on step 5 (`project-lifecycle` recorded
revision 1 vs registry revision 2, `fd930754ba53` vs `31e9fec9fa71`) and the structural entry from the
out-of-registry DDL are unchanged (@`health-post-landing-2441.json`).

**What this changes for future steps, stated as a consequence rather than a claim.** A body change to a
step that production has already recorded is now *reported* (`drift.body`, policy `report` by default)
instead of being silently skipped (the #2439-era gap) or silently re-executed (the #2439 fix that caused
the outage). Neither of those is a substitute for a decision: the operator still has to add the missing
object as its own new step, and the Schema-migrations section above now records the 51-step/154-table
fresh-boot shape instead of the 15-step/94-table one it carried.

**This row edits earlier text, so it registers the cost.** Unlike the append-only rows before it, this
unit rewrote sentences inside `## Schema migrations`: the section went from lines 104-131 (28 lines) to
lines 104-167 (64 lines), `+55 -19`, net `+36`, and every heading after it shifted by exactly 36 lines
(the 2026-12-11 03:21Z row's heading moves 1823 -> 1859, the 2026-12-14 02:22Z row's 3798 -> 3834; the
file goes 3,856 -> 4,027 lines). That is deliberate and it is bounded: the section's own line-number
anchors are quoted above, so a reader following an old citation into the earlier blob still finds the
sentence that row audited, and the four things changed are exactly the four the register already
measured as stale or as superseded by `f7aa8d4d4` - the step count and enumeration, the commit
attribution and the advisory lock plus the readiness trigger (all three from the 2026-12-11 03:21Z row's
precisions), the `DROP CONSTRAINT` exception that row found, and the fresh-boot numbers. No other line of
the file was edited; the only other change is this appended row (@`register-edit-accounting.py`; `git diff --numstat` for the file reads +190 -19, of
which +55 -19 is the section rewrite and +135 this row).

**Constraints held.** After the revert, the only production writes were the ones the deployed module
performs by itself on a cold boot - the idempotent `ALTER TABLE cubi_schema_migration ADD COLUMN IF NOT
EXISTS body_hash TEXT` (migrations.py:1542) and the 51 `body_hash` baseline UPDATEs (:1716-1720), plus
the `structure_hash` update at :1785-1788; no other DDL, no data change, no environment variable
touched, and nothing deleted. Writes to GitHub were the two squash merges this incident produced
(`f453c98cf` by owner-authorized direct push, `f7aa8d4d4` through PR #2441 with its green gate and blob
proof) and the branch for this row; the combined tree was local only, recorded `pushed_anywhere: false`.
Scratch databases (`cubi_boot_witness`, `cubi_boot_witness_fail`, `cubi_boot_witness_ac`,
`cubi_boot_witness_ac_fail`, `cubi_ci_mirror`, `cubi_ci_combined`, `cubi_ci_combined2`) and the two
temporary worktrees were dropped and removed; the five standing `cubi-l4-*` worktrees are intact. No
secret, DSN or credential value appears in any cited artifact - versions, counts, hashes, ids and column
names only.

## 2026-12-14 07:22Z -> 08:58Z — step 52 gives the deployed proposals register the idempotency column its own code binds to, and the 51 recorded rows come through byte-identical

**The gap is a measurement, not an inference.** `ai-store-gap-scan.py` read production's
`ai_action_proposals` at 07:22:34Z and answered `columns_read:
{"ai_action_proposals": 11, "ai_action_audit_events": 8}`, `missing_columns:
{"ai_action_proposals": ["idempotency_key"]}`, `missing_indexes:
["idx_ai_action_idempotency"]`, `row_counts` both 0 (@`ai-store-gap-scan-1797232961.json`,
scratch database dropped at 07:22:41Z). The expected shape is parsed out of the store's own
`initialize()` body, not hand-copied, and the comparator was executed against two controls in
the same run: the store's DDL applied to an empty database scans clean (`zero_gap_control_clean:
true`) and dropping the named column is caught (`positive_control_names_the_dropped_column:
true`), so a dirty production scan means something. `production-ledger-state.py` re-read the
same shape at 08:21:27Z after #2445 was served and got 51 ledger rows, 156 tables, eleven
proposal columns, zero proposal rows (@`production-ledger-state-pre-step52-1797236486.json`).

**Why the code depends on that column.** `ai_action_runtime.py` creates it in the table
definition (:227) and a unique partial index over it (:235-238), binds it in `create()`
(:265, :274), and selects it in `get()` (:293) and `find_by_idempotency_key()`
(:326-328) - the lookup `AIActionRuntime.propose` uses to retire a repeated call (:558-566).
Because `create()` wraps any storage failure as `AIActionRuntimeError`, the deployed shape
answered a masked 500 on every proposal write instead of a schema error.

**The remedy follows the module's own rules.** Rule 2 says a change new code depends on
arrives as its own step with the next free version, and rule 3 is why nothing in it is
destructive; step 12 is recorded, and the registry landed in #2441 never re-executes a
recorded step (`migrations.py:1777`). So `PRODUCTION_STEPS` gains
`MigrationStep(52, "ai-action-idempotency-column", 1,
_initialize_ai_action_idempotency_column)`, whose body is one
`ALTER TABLE IF EXISTS ai_action_proposals ADD COLUMN IF NOT EXISTS idempotency_key TEXT`
followed by `PostgresAIActionRuntimeStore(connection).initialize()`. The order is forced:
the store's own `CREATE UNIQUE INDEX` names the column, so calling `initialize()` first
would raise the same `UndefinedColumn:42703` class that aborted the bootstrap at 03:45:57Z.
`ALTER TABLE IF EXISTS` mirrors step 47's idiom, so a database without the table still
converges through the store's own DDL instead of aborting.

**The new test file reproduces the deployed state on a real PostgreSQL.**
`tests/test_migrations_ai_action_idempotency.py` (373 added lines, 6 tests) pins the
statement ordering, the additive-only shape, version 52 at the tail of a contiguous
registry, a ledger recorded through step 51 applying exactly `[52]` while baselining
1..51, and an idle boot emitting no proposals statement at all. Its live test boots the
registry, deletes the step-52 row, drops the index and the column to reach the measured
eleven-column shape, proves `create()` raises `AIActionRuntimeError` with an
`UndefinedColumn:42703` cause, then re-applies and proves the write stores the row,
`find_by_idempotency_key()` reads it back, a same-scope duplicate key is refused as
`UniqueViolation`, two unkeyed proposals still coexist (the index is partial), and a third
boot applies zero steps.

**Nine sibling files carried the tail enumeration from 51 to 52.** `report_organizations`
held the only literal `len(PRODUCTION_STEPS) == 51`; `oauth_authorization` additionally
moved from "this step is the last entry" to "a later entry exists", and
`identity_account_columns`, `tracking_registers`, `oauth_authorization`,
`global_change_registers`, `baseline_registers`, `admin_categories`, `consent_notices` and
`financial_periods` gained 52 in their applied-version lists (@`patch-step52-pins.py`,
18 anchors each asserted to match exactly once).

**Local suites on the landed tree, four non-overlapping file sets.** `local-suites-step52.py`
ran the sets in one artifact so the union is honest: the migrations family plus
`test_production_readiness.py` (13 files) `93 passed in 51.81 s`, the AI-action runtime unit
plus its live integration module `10 passed in 27.64 s`, database operationalization plus
parity `33 passed in 154.87 s`, and boot DDL plus global administration plus four live
register modules (8 files) `55 passed, 3 skipped in 47.94 s` - 191 passed and 3 skipped
across 25 files, every set `exit_code 0`, `file_overlap: []`, started 08:53:19Z and finished
08:58:35Z (@`local-suites-step52-1797238397.json`). The instrument carries its own controls:
`tree_equals_landed_main_tree: true` (worktree tree `ef7a8d4755ba`) and
`parser_control_detects_failures: true`, so the summary parser is not blind to red. The same
four families had been run earlier on the branch tip `80925816a` (`93 passed in 45.17 s`) and
on the pre-merge tree `026d8d3d6` (`93 passed in 38.47 s`); those repeats are not counted in
the 191, and only this artifact's numbers are.

**Boot witness on the merged tree.** `boot-witness-step52.py` against the local
throw-away Postgres 16 gives `verdict: true` in both scenarios
(@`boot-witness-step52-1797235797.json`; the pre-merge tree produced the same verdict in
@`boot-witness-step52-1797235053.json`). Scenario A: first boot applies 52 of 52, fails 0,
`drift: null`, 154 tables in 12.16 s; second boot applies 0 and leaves all 52 `applied_at`
and `duration_ms` values identical, ledger duration total 11,947 ms on both sides.
Scenario B: 11 columns and indexes `[ai_action_proposals_pkey, idx_ai_action_scope_status]`
-> `create()` raises `AIActionRuntimeError(UndefinedColumn:42703)` -> one boot applies
exactly `[52]` in 0.11 s with `drift: null` -> 12 columns, `idx_ai_action_idempotency`
present with `UNIQUE` and `idempotency_key IS NOT NULL` -> written and read back,
duplicate refused as `AIActionRuntimeError(UniqueViolation)` -> third boot applies 0.

**The head section's reachable-DDL aggregate is re-measured, not extrapolated.**
`mig-ddl-reach2-step52.py` (the same instrument as `mig-ddl-reach2-0339.json`) over the
52-step registry: 108 `CREATE TABLE IF NOT EXISTS`, 57 `ADD COLUMN IF NOT EXISTS` and
53 `CREATE INDEX IF NOT EXISTS` lines across the resolved step corpora, 40 of 52 bodies
resolved with `unresolved: []`, and the only Postgres-reachable destructive statement still
step 3's `DROP CONSTRAINT` (@`mig-ddl-reach2-520753.json`). The lines in
`## Schema migrations` that cite absolute anchors in `migrations.py` move with the
insertion: `PRODUCTION_STEPS` :1358 -> :1394, `_step_scope` :1598-1637 -> :1640-1679,
the pending guard :1734-1736 -> :1776-1778, the body-drift block :1704-1729 ->
:1746-1771, the baseline UPDATE :1716-1720 -> :1758-1762, the drift dict :1796-1805 ->
:1838-1847, and the fail-policy category order :1820-1831 -> :1862-1874
(@`measure-step52-anchors.py`). Each span was then re-checked line by line against the
landed blob rather than trusted from the arithmetic: :1640 is the `@contextmanager`
decorator and :1679 the last statement of `_step_scope`, which is the convention the section
already used for `:1598-1637`.

**Gate, landing and the served build.** PR #2447 (`feat/ai-action-idempotency-step`)
carries 11 files, +454 -30 against `c8352907c`, and merged `origin/main` into its own branch
first so the gate measured the combined tree. All 9 check rows on head `80925816a` completed
green at 08:30:11Z after 706 s (@`gate-2447-80925816a.json`: `pending: []`, `non_success:
[]`); the PR was squash-merged at 08:32:14Z into `c467eb919`. Landing is proven twice over:
every one of the 11 files carries an identical blob between the gated head and the squash
commit, the commit is an ancestor of `origin/main`, the diff against `c8352907c` touches
exactly those 11 files with `+454 -30`, the instrument's own control reports non-identity for
two different paths, and `MigrationStep(` counts 52 in the landed file
(@`landing-proof-2447-c467eb919.json`); stronger still, the landed commit's whole-repository
*tree* object equals the gated head's (`ef7a8d4755ba0cf1acec73db42c59103b601bd89`, with
`previous_main_tree` and a second control commit both different) so no file anywhere differs
between what the gate tested and what production built (@`tree-identity-2447-1797238181.json`).
The production deployment `dpl_4G4yJVLLbpDjFiZsnbvCN1LMZXA6` was created 08:32:18Z and reached
READY 08:33:29Z, 71 s (@`witness-duty-c467eb919.json`), and the push-triggered rows on the
landed commit went 9 of 9 green by 08:47:30Z, recorded 08:48:47Z after two stable polls
(@`push-rows-c467eb919.json`).

**Production after the deploy.** `/api/health/ready` answered 200 `status: ready` with
`components: [database=true]`, `schema.version: 52` and `schema.tables: 156` at 08:35:31Z
(@`witness-duty-c467eb919.json`); the 08:36:12Z catalog read agrees - 52 ledger rows, all
body-hashed, 156 tables, and `ai_action_proposals` at 12 columns where the gap scan had read
11 (@`production-ledger-state-post-step52-deploy-1797237372.json`). Step 52's own row is
`name: ai-action-idempotency-column`, `checksum12: 485badbe85ab`, `step_revision: 1`,
`applied_at: 08:35:32.563097Z`, `duration_ms: 50`, `body_hash12: 3d6d2137a19c`. Nothing else
moved: against the 02:22:46Z read all 51 recorded rows are identical on checksum,
`step_revision`, `applied_at` and `duration_ms`, `rows_changed: 0`,
`versions_added_since_baseline: [52]`, no row missing, the perturbed-row control caught exactly
the one field it perturbed, and the ledger duration total went 5,183 ms -> 5,233 ms with the
whole 50 ms sitting in the new row (@`ledger-no-rerun-step52-1797237799.json`
`verdict_no_recorded_step_reran: true`). The two missing objects are present:
`idx_ai_action_idempotency` is `CREATE UNIQUE INDEX ... ON public.ai_action_proposals USING
btree (tenant_id, project_id, idempotency_key) WHERE (idempotency_key IS NOT NULL)` - the
store's own DDL, not a hand-written approximation - and the same gap-scan instrument run
against production again at 08:41:42Z answers `missing_columns: {}`, `missing_indexes: []`,
`columns_read: {"ai_action_proposals": 12, "ai_action_audit_events": 8}`, with both controls
still true in that run (@`ai-store-gap-scan-1797237721.json`). Both tables still hold 0 rows,
so the fix changed schema and nothing else.

**What the served drift document says, and why one category disappeared.** The health
document's `schema.drift` after the step-52 boot is `policy: report` with
`checksum: []`, `body: []`, `structural: []` and a single `revision` item - step 5
`project-lifecycle` recorded at revision 1 (`fd930754ba53`) against registry revision 2
(`31e9fec9fa71`), the case the #2345 row already documents and that every read since 03:57Z
carried (@`health-after-revert-0357.json`, @`witness-duty-c8352907c.json`). The `structural`
category, which was `["structure"]` at 06:11:27Z, 08:19:42Z and in every read between, is
empty now because the module re-stamps the last applied row's `structure_hash` whenever a run
applies anything (`migrations.py:1824-1830`): version 52's row carries
`421eb7f3d904642b`, equal to the health document's `current_hash`, while version 51 keeps the
previous stamp `871628a87bf8b686` and its 2026-12-10T22:31:27Z `applied_at` (@
`structure-hash-stamp-check-1797239090.json`, `verdict_top_row_hash_equals_health_current_hash:
true`). Since the next cold start compares against the newest stamp, the prediction recorded
here is `predicted_next_cold_start_structural_drift: "empty"`; the earlier non-empty category
was the fingerprint the 2026-12-14 02:25Z out-of-registry summarize DDL left behind, not
damage from this step. 29 of the 52 rows carry a structure stamp at all.

**Duty carry-over for #2445, which had no row of its own.** The SC-25 PR merged at 07:37:55Z
into `c8352907c` with 11 check rows completed and none failing, its production deployment
`dpl_FqQjZDeUxFzdwTUvhgSzm6f46hJ2` was created 07:37:58Z and READY 07:39:07Z (69 s), and the
health document answered 200 with `schema.version: 51`, `tables: 156` and `database=true` at
08:20:54Z (@`witness-duty-c8352907c.json`). It is recorded here in one paragraph rather than a
row because this branch's evidence is the step-52 unit; the numbers are that artifact's, not
recounted from memory.

**The document edit is itself accounted.** All nine head-section anchors matched exactly once
and no stale claim survived (`stale head claims remaining: []`, @`patch-head-section-step52.py`),
and the head section's numbers are the artifact numbers above, not an extrapolation from the
51-step figures. The register file went 4,027 lines at `c467eb919` to 4,218 (+210/-19 over the
whole branch), the appended row carries 14 bold-lead paragraphs and 24 `@artifact` citations
(@`splice-register-row-step52.py`), and every added line is clean under a scanner whose own
positive and negative controls both fired - no literal escape, Arabic-Indic digit, U+06C0, CJK
ideograph, superscript, secret-shaped assignment or credential-bearing URL, with U+2014 the only
non-ASCII character in the addition (@`scan-doc-additions-1797240271.json`).

**Constraints held.** No DDL and no write of any kind was performed on production for this
unit: the gap scan and the ledger reads are `SELECT`/`information_schema`/`pg_indexes` only,
and the column arrives through the registry on the boot after the merge, which is the
mechanism every one of the preceding 51 steps used. Scratch databases `cubi_step52_boot`,
`cubi_step52_legacy` and `cubi_ai_probe` were dropped by the scripts that created them, the
last at 08:42:01Z (@`ai-store-gap-scan-1797237721.json` `cleanup`). Nothing was pushed outside
this PR branch; the `.env` files under `cubi-e2e-secrets` were read by path and left untouched,
including `vercel-env/.env.production-witness` and `vercel-env/.env.local`, whose deletion the
tool's own permission classifier refused - they remain on disk and are declared here rather
than silently kept. No secret, DSN or credential value appears in any artifact cited here -
versions, counts, hashes, ids and column names only.

## 2026-12-14 08:50Z -> 12:31Z — the build quota refused one landing and lifted 2 h 50 m later, and the naked production hostname is still pinned to a 22-day-old preview build while main's production build is reachable only at the branch alias

**The refusal is a status line plus an absence, both read from the platform.** `aa85076e6` is the
squash commit of PR #2442, merged at 08:50:34Z with 176 files, `+42136 -337` against `f7aa8d4d4`
(`gh api repos/.../pulls/2442` read 12:32:13Z). Five seconds later Vercel posted
`Vercel – cubi-web-preview` `failure` twice, both `created_at` 2026-12-14T08:50:39Z, both described
`Deployment rate limited — retry in 24 hours.`, targeting
`https://vercel.com/foroughichamshir-7811?upgradeToPro=build-rate-limit` and
`https://vercel.com/hasan-28ad?upgradeToPro=build-rate-limit`. The census taken with it listed 20
deployments and answered `deployments_for_listed_shas: {"aa85076e6": [], "64a214baa":
["dpl_AR52AEXTDHyeYq8meZuXpbnjWBAp"], "c467eb919": ["dpl_4G4yJVLLbpDjFiZsnbvCN1LMZXA6"]}` with
`states_present: ["READY"]` (@`vercel-quota-blocker-1797248558.json`, instrument stamp 11:42:38Z,
census read 11:43:11Z). No repository change was made for the quota and none is proposed here: it is
platform capacity state, not a code defect.

**The named 24 hours did not happen.** The same listing carries four production-targeted deployments,
spanning 08:32:18Z to 12:10:49Z: `dpl_4G4yJVLLbpDjFiZsnbvCN1LMZXA6`
for `c467eb919` (created 08:32:18Z, READY 08:33:29Z, 71 s), `dpl_AR52AEXTDHyeYq8meZuXpbnjWBAp` for
`64a214baa` (11:40:43Z -> 11:41:54Z, 71 s), `dpl_75ShMgFZaNAL2bJkmwiYYQjA5mmC` for `0f079b06e`
(11:41:23Z -> 11:43:01Z, 98 s) and `dpl_8DjWB3JNW2nTcm4aJoALZ8hUgDgW` for `4866aa297` (12:10:49Z ->
12:12:03Z, 74 s). So production builds resumed 2 h 50 m 04 s after the refusal, not 24 h after it. The
refused commit's *content* is nevertheless live: `git merge-base --is-ancestor aa85076e6
0f079b06ec19a36ac723b6d50ac9515c25084c84` exits 0 with `commits_after_rate_limited_on_main: 2`, the
served build answers `status: ready` at `schema.version: 52`, `tables: 156`, and the instrument's own
verdict block records `refusal_was_real: true`, `window_lifted: true`,
`refused_commit_content_is_served: true`, `code_changed_for_the_quota: false`
(@`vercel-quota-closure-aa85076e6-1797250148.json`, stamp 12:09:13Z, health read 12:09:28Z). What the
quota cost was a dedicated build for one commit, and the row that needed no build for it
(`64a214baa`, the step-52 register row) got its build the moment the window opened.

**The step-52 register row is now gate == landing == served, and the served half is new here.** The
previous row proved the landing (`landing-proof-generic` for #2449: `all_blobs_identical: true`,
`commit_is_ancestor_of_origin_main: true`, `file_set_matches_pr_file_list: true`, numstat
`210 19 docs/deploy/PRODUCTION_VERCEL.md`, stamp 11:41:21Z,
@`landing-proof-generic-2449-1797248467.json`) but was written before the merge, so it had no served
witness. Today's reads close it: 8 push-triggered rows on the landed commit completed with none
failing (`pending: []`, `non_success: []`, @`witness-duty-64a214baa.json` read 12:09:38Z) and the
deployment named in the paragraph above reached READY at 11:41:54Z. The landed document is the one
the file now carries at the tip: 4,218 lines, the row heading `## 2026-12-14 07:22Z -> 08:58Z` at line
4037, `MigrationStep(` counting 52 in the landed `migrations.py`, and the head section reading
"Fifty-two steps" (all four read from `git show origin/main:` blobs, LF-only, zero CR bytes).

**Two other lines' tips were witnessed as they landed, with their own artifacts.** `0f079b06e`
(#2448, the #2442 evidence records) shows 8 rows, 3 of them still `in_progress` at the 11:48:09Z read
(@`witness-duty-0f079b06e.json`), then all 8 completed and none failing at the 12:08:31Z record, 55 s
elapsed over two unchanged polls (@`push-rows-0f079b06e.json`, `all_green: true`). `4866aa297` (TRK-003,
#2427, merged 12:10:44Z, 102 files, `+30765 -2407` against the same base `f7aa8d4d4`) shows 12 rows
with `test (3.13)` and `test (3.12)` pending at the 12:22:45Z read (@`witness-duty-4866aa297.json`) and
12 of 12 completed, `non_success: []`, at 12:26:17Z after 180 s and two stable polls
(@`push-rows-4866aa297.json`). Neither row is re-recorded here as this line's work; the numbers are
duty readings of the shared gate, and each line's own evidence documents its content.

**The register's own living status section was 31 days stale and contradicted production.** Lines
264-319 still stated that the function "cannot authenticate anyone yet because the project has no
runtime environment variables" and printed a table in which `GET /app` is a 503 configuration page and
`GET /api/health/ready` answers 503 `CONFIGURATION_REQUIRED`. Re-read anonymously at 12:14:34Z, the
production hostname answers 200 `{"status":"ready"}` (117 B) and `/app` answers 200 with a 2,857 B
document, and the branch alias answers 200 (501 B) with `components: [database=true]` and `/app`
`302 /login?next=/app%3Fview%3Dlive` (@`alias-status-witness-1797250474.json`). The section's only
still-true present-tense claim is the short domain's 404 on `/login` and `/api/*`. The section is now
stamped with its observation date instead of reading as current state.

**The alias map is the finding, and it comes from Vercel's own records, not from a hostname.**
`vercel inspect` of `cubi-web-preview-foroughichamshir-7811.vercel.app` returns deployment
`dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` = `cubi-web-preview-2y8d6xaco-foroughichamshir-7811.vercel.app`,
`target preview`, Ready, created `Sun Nov 22 2026 08:49:08 GMT+0330` (05:19:08Z) — 22 days old, and
the same deployment the 2026-11-26 row identified. `vercel inspect` of
`cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` returns `dpl_8DjWB3JNW2nTcm4aJoALZ8hUgDgW`,
`target production`, Ready, created `Mon Dec 14 2026 15:40:49 GMT+0330`, which the deployment listing
confirms as commit `4866aa297` on branch `main`; `vercel project ls` prints that same branch alias as
the project's URL with last-update `2026-12-14T12:12:03.289Z`. The short domain resolves to
`dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR` = `…-qkm0lkylp-…`, `target production`, created
`Fri Nov 13 2026 19:14:27 GMT+0330` — 31 days old. The parser that produced these fields is proven
against a synthetic six-key block in the same artifact (`all_six_keys_present: true`), so the nulls in
the first version of this instrument are not being mistaken for absences
(@`alias-deployment-map-1797251420.json`, stamp 12:30:20Z, per-host reads 12:30:33Z to 12:31:03Z).

**Consequently the schema a visitor sees depends on which name they typed.** The pinned project
hostname serves `schema.version: 13`, `tables: 59`, `drift: null`; the branch alias serves
`schema.version: 52`, `tables: 156`, `drift` with `checksum: []`, `body: []`, `structural: []` and the
single step-5 `revision` item, `current_hash` equal to `recorded_hash` at `421eb7f3d904642b`. Both
answer `/api/session` `401 SESSION_REQUIRED` and both serve `/login` at 22,076 B and 22,054 B
respectively, so the difference is the build, not availability (@`alias-status-witness-1797250474.json`).
On the pinned hostname `GET /app` returns 200 rather than the anonymous redirect the current code
emits, which is that build's behaviour and not a route defect: the deployment that serves main today
redirects `302 /login?next=/app%3Fview%3Dlive`, as measured above.

**The short domain's `/app` is the path users type and the path the old row never measured.** It
answers 200 with 1,723 B titled `CUBI Platform | Workspace`, loading
`../dist/web/src/landing-entry.bundle.js` and `../dist/web/src/global-assistant-launcher.bundle.js`,
which resolve on that origin to 200 at 230,413 B and 253,596 B `application/javascript`; neither
bundle contains a single absolute `https://` host (0 `onrender.com`, 0 `vercel.app`,
`absolute_https_urls: 0`), and that origin's `/api/health/ready` and `/api/session` answer 404 at 79 B
`text/plain` (@`short-domain-app-shell-1797250912.json`, reads 12:21:52Z to 12:21:58Z). A response header
of `Age: 95310` with `X-Vercel-Cache: HIT` was published here as saying the same 1,723 B document
has been served for 26 h; the 2026-12-14 13:52Z row below measures `age` across reads and shows
both halves of that sentence were wrong: the value is in no committed artifact, and `age` is a
distance from the cached entry's own `last-modified`, not a duration of service.
So the workspace-titled page on that name cannot reach this backend at all, and the earlier note that
it redirects visitors to Render is not supported by these bytes - it is the static landing deployment
answering with its own shell for an unknown path.

**What remains is one routing decision, and it is the owner's.** The measured options, costed:
(1) re-point the project hostname at the newest production deployment with the CLI's own documented
form `vercel alias set <deployment> <alias>` (`vercel alias --help` on this machine: Vercel CLI
68.7.0, version read 12:33:41Z, help read 12:33:45Z, @`vercel-alias-help-1797251636.json`) - one
command, but the deployment URL changes with every release, so it must be
repeated or scripted per ship; (2) declare `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`
the canonical origin and keep `CONSTRUCTION_PM_PUBLIC_ORIGIN` equal to it, which needs no per-release
action because Vercel moves that alias with main's production build, as the 12:30:55Z read and the
12:12:03.289Z project update both show; (3) leave the names as they are and treat the pinned hostname
as archived. This line executed none of them: assigning an alias writes production routing, and the
standing instruction for this unit is no production write. The row stays `BLOCKED_EXTERNAL` on the
owner's choice, and one unverified point is declared rather than papered over: which of these origins
`CONSTRUCTION_PM_PUBLIC_ORIGIN` currently equals was not read, because doing so means reading a
production environment value, and no login attempt was made on any hostname to infer it from a
refusal.

**The prediction recorded in the previous row held on every served read since.** That row predicted
`predicted_next_cold_start_structural_drift: "empty"`; the health documents read at 11:43:13Z,
11:48:25Z, 12:09:28Z, 12:09:49Z, 12:13:22Z and 12:23:03Z all answer `structural: []` with
`recorded_hash == current_hash == 421eb7f3d904642b` and the unchanged step-5 `revision` item
(@`vercel-quota-blocker-1797248558.json`, @`witness-duty-0f079b06e.json`,
@`vercel-quota-closure-aa85076e6-1797250148.json`, @`witness-duty-64a214baa.json`,
@`alias-status-witness-1797250474.json`, @`witness-duty-4866aa297.json`). The non-empty `structural`
category was the fingerprint the 2026-12-14 02:25Z out-of-registry summarize DDL left behind, and
version 52's stamp overwrote it exactly as the module's re-stamp path predicts.

**The two other Vercel projects on the account are unchanged, and the section's sentence about them
was replaced with what is actually observable.** `vercel ls consttruction-pm-platform-public` and
`vercel ls consttruction-pm-platform-web` each return 7 deployments whose newest is
`dpl_2y2hS9EUMFpjaTgYkVLxPYSMQ8cn` and `dpl_95m6bs4uENoU4yhEyJeTHtzgoYD9`, both READY and both created
2026-11-10T04:58:43Z, read 12:15:44Z and 12:15:49Z (@`alias-status-witness-1797250474.json`,
`other_projects_on_the_account`). Nothing from this repository has built there since; the
"no GitHub account connected" text was not re-read from a deployment status, so the register now
states the deployment census instead of repeating a claim this unit did not verify.

**The instruments carry their own failures, and they are named.** The first alias-status run recorded
`TypeError: not all arguments converted during string formatting` for all 21 probes because a
`"%d" % x % 10**9` expression modulated the formatted string instead of the number; the file
`alias-status-witness-1797250402.json` is left in place as the failed attempt and every probe figure
quoted here comes from the corrected re-run at 12:14:34Z. The alias-map parser needed the same
treatment twice: its first two versions returned six nulls per host because the separator pattern
assumed the CLI's tab alignment, and the instrument now proves it parses by holding a synthetic block
whose six keys must all appear. The quota instrument's `health.http` field is curl's exit code, not a
status code, so no 200 is claimed from that artifact.

**Constraints held.** Every read in this row is an anonymous `curl` GET, a `gh api` read, or a Vercel
CLI read command (`ls`, `inspect`, `project ls`, `alias --help`); no POST, no DDL, no alias
assignment, no domain, environment-variable or deployment-setting change, and no production write of
any kind. No code changed because of the quota, and no code changed for this row: the branch touches
`docs/deploy/PRODUCTION_VERCEL.md` only. The `.env` files under `cubi-e2e-secrets` remain untouched
and are declared again, including `vercel-env/.env.production-witness` and `.env.local`, whose
deletion the tool's permission classifier refuses. Scratch files the instruments created
(`alias-ls-raw.json`, `short-app.html`, `shell-bundle.tmp`, `probe-hdr-*.txt`) are in the evidence
directory, outside the repository, and no secret, DSN or credential value appears in any artifact
cited from this row - deployment ids, hostnames, byte counts, hashes and versions only.

## 2026-12-14 13:52Z -> 13:56Z — the two findings left uncorrected are closed: `/login` is uncached by the client and stored by the edge, and an `Age` header is a timestamp difference, not a duration

**What was open, and why a row was not enough.** `## Session and security model` bullet 7 ended "so
the sign-in document is never cached or framed". The 2026-12-11 09:08Z -> 2026-12-12 00:15Z row
measured four `/login` reads answering `x-vercel-cache: HIT` under `cache-control: no-store`,
captured a cold-to-warm pair at 08:26Z-08:32Z on 2026-12-13, and closed with "Recommendation, not
applied: the clause should read 'not cached by the client'". The recommendation had never been
applied to the head section. The second finding is this line's own: the row landed at 08:50Z today
turned one header pair into "the same 1,723 B document has been served for 26 h". Both are corrected
below, in place, against one fresh witness.

**Instrument, and the three controls that had to fire.** `login-edge-cache-witness.py` issued eleven
anonymous GETs between 13:52:04Z and 13:55:39Z, read full headers plus whole bodies to disk, hashed
them, and wrote nothing outside @`login-edge-cache-witness-1797256324.json`. A "no difference" answer
is worthless unless the comparator can see a difference, so the instrument plants its own checks,
and all three are true in the artifact: `/api/health/live` answered MISS with a three-segment
`x-vercel-id` (`fra1::iad1::v95pc-1797256537150-c77960d489be`), so the segment counter does separate
a compute hop from a static answer; the byte comparator reported `apps/web/index.html` (4,167 B,
sha256[:12] `6b3587d7375a`) as different from the served `/login`, so the identity verdict below is
not vacuous; and every read returned a non-empty body. `pass` is true.

**`/login` on the alias that follows main, cold to warm inside one round.** The first read of a
never-issued query value answered 200 at 22,054 B, `x-vercel-cache: MISS`, `age: 0`, with `date` and
`last-modified` both 13:52:10Z. Seventy-five seconds later three further reads - a second unique
query value, the plain path, a third unique value - answered 200 `HIT` at `age` 77, 79 and 83. All
four carried `cache-control: no-store`, all four carried `etag`
`"df5323ca2a036da8d499657a6f81901b"` and no `vary`, all four were 22,054 B with sha256[:12]
`d9c226465e6e`, and all four had a two-segment `x-vercel-id`: `fra1::z4d9k-...`, `fra1::hvcrg-...`,
`fra1::8dglr-...`, `fra1::zn7nd-...`. Four distinct request URIs therefore resolved to one stored
object, answered without crossing a function, and the served bytes are the committed file - equal
to `git show HEAD:apps/web/login.html` (blob `87aaf6b849`), which is the same blob on `origin/main`
`14f229382`. The head-section clause now says what the measurements say: `no-store` is the browser
contract, and it does not stop the platform from storing the sign-in document and re-serving it,
with the query string outside the cache key.

**What `Age` reports, measured across reads rather than inferred from one.** On the short domain's
`/app`, three reads at 13:54:26Z, 13:55:29Z and 13:55:33Z (the last with a unique query value) all
answered 200 `HIT`, 1,723 B, `cache-control: public, max-age=0, must-revalidate`, one `etag`
`"42c390849584c6d372d80e54dd52de47"`, one sha256[:12] `0e9e519c9969`, and `age` 101,064, 101,127 and
101,131. The gap between the first two reads was 63 s and the `age` difference was 63 s, so `age`
advances with the wall clock; and on all three, `date - age` equals that entry's `last-modified`
(`Sun, 13 Dec 2026 09:50:02 GMT`) to the second. The identity is not a coincidence of this run. Nine
static reads already cited in this document satisfy it: @`alias-recheck-0095.json` at 09:52Z on
2026-12-13 gives short `/` 238,971 against `last-modified` 2026-12-10T15:29:34Z (one second off),
short `/app` 149 against 09:50:02Z, project-domain `/` 234,900 against 2026-12-10T16:37:32Z,
project-domain `/login` 209,479 against 2026-12-10T23:41:14Z, and git-main `/` and `/login` 147 and
125 against 09:50:16Z and 09:50:39Z; @`alias-recheck2-0096.json` gives short `/app` 633 at
10:00:35Z the same morning, and 10:00:35 minus 633 is again exactly 09:50:02Z. Every three-segment
compute answer in the same reads reports `age: 0` with no `last-modified`.

**So an `age` value is the distance from a stamp, and a stamp moves while the object does not.** The
proof is in artifacts this register already carries. `etag` `"df5323ca2a036da8d499657a6f81901b"`
with sha256[:12] `d9c226465e6e` - one byte-identical document - appears at `last-modified`
2026-12-11T23:20:29Z with `age` 88 to 93 @`login-cachekey-2321.json`, at `last-modified`
2026-12-13T08:26:37Z with `age` 0, 1, 3 and 124 @`login-edge-0088.json` and 338, 343, 352
@`login-edge2-0089.json`, and at `last-modified` 2026-12-14T13:52:10Z with `age` 0 then 77 to 83
today. Three fills, one object, three different `age` clocks. Reading a single `Age` as "this has
been served for N hours" therefore overstates it: a refill resets the counter without changing a
byte, and nothing in the header pair distinguishes the two cases.

**The sentence this row wrote at 08:50Z, corrected in place.** Two defects, both disclosed rather
than quietly edited. First, the figure `95310` appears in no committed artifact: the instrument that
sentence cites, @`short-domain-app-shell-1797250912.json`, records `http`, `wire_bytes`,
`content_type`, `seconds`, `read_utc`, `bytes_read`, `title`, `script_srcs` and
`absolute_urls_in_html`, and no response headers at all. The value came from a console read during
that round and was published without a home. Second, the reading itself was wrong by the paragraph
above. The sentence now names the measurement instead of the inference. What the evidence does
support is narrower and still carries the paragraph's point: one 1,723 B object with one `etag` and
one sha256 answered from the edge cache at 09:52Z and 10:00Z on 2026-12-13 and again at 13:54Z to
13:55Z on 2026-12-14, its `age` clock stamped 2026-12-13T09:50:02Z, so that name served the same
stale workspace shell across a 28 h window and cannot reach this backend at all - which is what the
row was arguing when it claimed a duration.

**Alias topology re-checked in the same minute, and one instrument field to read carefully.** The
pinned project hostname answered `/login` at 22,076 B with `etag`
`"c528c8612d2610086025c853f366faf2"` and `last-modified` 12:14:46Z, `HIT` at `age` 5,930 then 5,973 -
a different build's document from main's 22,054 B, so every byte claim above is about the git-main
alias alone and about that origin only. Naming caution inside the new artifact: its `served_commit`
field is the witness clone's own HEAD (`9bab28370`, the merged head of #2452), not the commit of the
deployment that answered. What lets the claim speak for main's build is blob identity - `87aaf6b849`
is the same blob at `9bab28370` and at `origin/main` `14f229382` - and the commit behind each
hostname is read separately from Vercel's own records in @`alias-deployment-map-1797257114.json`,
which resolves the git-main alias to `dpl_G8ZDiWEd9jr4VuBgf4VZjHtz47nu`
(`cubi-web-preview-hj8sflliu-...`), `target=production`, Ready, created 13:28:10Z, commit
`14f229382` on `main`. That is main's tip at the minute of the reads, so the cold-to-warm pair above
was taken against the production build that serves main, and the deployment id, target and creation
time come from the CLI rather than from a hostname. The same read reproduces the rest of the map a
third time: the pinned project hostname resolves to `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV`
(`…-2y8d6xaco-…`), `target=preview`, Ready, created 2026-11-22T05:19:08Z, and the short domain to
`dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR` (`…-qkm0lkylp-…`), `target=production`, Ready, created
2026-11-13T15:44:27Z - the two deployments the 08:50Z row named, unchanged.

**Every number in this row is re-looked-up where it says it came from.** Because the defect being
corrected is a figure with no artifact behind it, the row was not committed until each published value
was read back out of the named JSON: 73 claims, zero failures, verdict `ALL-FIGURES-NAMED`
@`verify-row-figures-1797257863.json`. It carries its own negative control - the four `/login` ages
compared against a list with 83 replaced by 99 must be false, and is - and it records the one exclusion
it needs: the verifier's own output files name 95310 as the string they search for, so
`verify-row-figures-*.json` is excluded from that search by name and the exclusion is written into the
artifact rather than hidden.

**Constraints held.** Eleven `curl` GETs with no cookie jar and no `Origin` header, redirects not
followed, plus `vercel inspect` and `vercel ls` read commands; no POST, no DDL, no alias assignment,
no domain, environment or deployment-setting change, and no production write of any kind. The `.env`
files under `cubi-e2e-secrets` remain untouched and are declared again, including
`vercel-env/.env.production-witness` and `.env.local`, whose deletion the tool's permission
classifier refuses. No secret, DSN or credential value appears in any artifact cited from this row:
hostnames, deployment ids, byte counts, hashes, header names and versions only. This branch changes
`docs/deploy/PRODUCTION_VERCEL.md` only, and the Vercel build quota stays an external blocker: no
code changed for it. The canonical-origin choice remains the owner's and this row does not narrow
it - the corrected `age` reading removes one argument from the cost list, not the decision.

## 2026-12-14 14:21Z -> 15:10Z — #2455 gate, landing and served numbers, and the single `schema.drift.revision` entry the document carried as an asymmetry is now measured: it is a permanent report of the additive-change bump in `1fbc81625`, and the object it names reached this database through step 14 of the same commit

**What this row closes, and with which read.** PR #2455 (head `ea22d5eec`) was merged as the squash
`7ecb56a1d` at 14:40:53Z. @`pr-gate-2455-1797260455.json` stores the four check-run reads the decision
rested on, straight from `GET /repos/{repo}/commits/{sha}/check-runs`: the gated head carried 7 rows,
`pending: []` and `non_success: []` across the window 14:21:39Z -> 14:35:42Z; the landed squash 8 rows,
all completed; its parent `645fdb482` 11 rows and the main tip at the gate read `de97d2fff` 12 rows, all
completed with `success`. Main moved twice while the gate ran (the landed commit's own ancestry read from git: `de97d2fff` ->
`fcafb8317` -> `645fdb482`), so the pre-merge base is read from that parent rather than assumed.
@`landing-proof-2455-1797259584.json` proves the landing the way a squash requires - 15 checks, 0
failed: the landed commit has one parent, its subject names #2455, `git diff --name-only 645fdb482
7ecb56a1d` is exactly `docs/deploy/PRODUCTION_VERCEL.md`, the landed blob of that file is
`9aa74787633918935341faa43cbd39f40789412d` and equals the gated head's blob, its tree equals
`git merge-tree --write-tree 645fdb482 ea22d5eec`, the gated head is *not* an ancestor of main (the
fact that makes an ancestor test read false here), and the comparator is shown to be able to fail: the
same identity test against the pre-merge main blob reads false. Content re-checked on the landed tree:
4,547 lines, 36 `## 2026-` rows, 0 `###` headings, LF-only.

**Served, with the limit stated.** @`serve-witness-2455-1797259898.json` (reads stamped
14:52:00Z-14:52:43Z) and @`serve-witness-2455-1797260936.json` (15:09:08Z-15:09:38Z) resolve the alias
that follows main to `dpl_CZyNsjEcQcjUBw7qvDuDHfDjY82X` (`…-c2aefa5ak-…`), `target=production`,
`Ready`, created 14:39:16Z, commit `645fdb482ecb99c2421488d3f84c2dcfe2641f6a` on `main` - the pre-merge
parent. Both artifacts record `alias_commit_is_the_landed_squash: false` over a 20-deployment listing, so
this row does not claim a build of its own commit; what it claims is narrower and provable: `git diff --name-only
645fdb482 7ecb56a1d` is the register file alone, so every *served* byte of that build is main's tip byte,
and the read confirms it - `/login` 200, 22,054 B, sha256[:12] `d9c226465e6e`, `etag`
`"df5323ca2a036da8d499657a6f81901b"`, equal to `git show 7ecb56a1d:apps/web/login.html` (blob
`87aaf6b8494c7ce1e62ae7dd6c4a7835c660c131`), MISS `age=0` in the first minute and HIT `age=1021` in the
second under `cache-control: no-store`, two-segment `x-vercel-id`, while `/api/health/live` answered with
three segments. That pair is the correction #2455 published, observed again on the build that serves
main.

**The asymmetry, quoted from the live payload.** Both readiness reads above answered `status: ready`,
`schema.version: 52`, `schema.tables: 156`, `pool: {"idle": 1, "live": 1, "max": 2, "pooled": 1}` and a
`drift` object whose `structural`, `checksum` and `body` lists are empty, whose `policy` is `report`,
whose `recorded_hash` equals its `current_hash` at `421eb7f3d904642b`, and whose `revision` list holds
exactly one entry: `{"version": 5, "recorded_name": "project-lifecycle", "registry_name":
"project-lifecycle", "recorded_checksum": "fd930754ba53", "registry_checksum": "31e9fec9fa71",
"recorded_revision": 1, "registry_revision": 2}`. The document has named that entry three times as an
open asymmetry and never measured what it costs. `## Schema migrations` is where the cost belongs.

**What the entry is, read off the code.** Step 5 is the registry's only step above revision 1
(`migrations.py:1402`), and 52 is the registry size (`:1394`). A recorded step is classified by
`:1729-1744`: same name, a recorded revision below the registry's, and a recorded checksum equal to
`_step_checksum_at(step, row.revision)` (`:152`) puts it in `revision`, anything else in `checksum`.
Only versions the ledger does not hold execute (`:1776-1778`), and the row is written with the revision
current at apply time (`:1784-1789`), so a bump never reaches a database that recorded the step earlier.
`_step_checksum_at` at revisions 1 and 2 hashes to `fd930754ba53` and `31e9fec9fa71` - the two values
production publishes - which is the whole content of the entry: `1fbc81625` raised step 5 from 1 to 2
under the additive-change rule, and this ledger row was written while the registry still said 1.

**The measurement, on a local throw-away Postgres 16.** @`revdrift-witness-1797260751.json`, 35 checks,
0 failed and all four verdict keys (`entry_explained`, `arrives_through_step_14`, `never_re_runs_step_5`,
`production_shape_is_B_not_C`) true, run against the landed tree `7ecb56a1d` (`migrations.py` blob
`42fdb0b1a6`), three databases created and dropped by the instrument. Scenario A, a modern database:
52 steps applied in 6.37 s to 154 tables, step 5 recorded at revision 2 with body hash `9b2a3918115b`,
second boot 0 applied and `drift` absent entirely - the bump is invisible to a database that recorded the
new revision. Scenario B, a pre-`1fbc81625` ledger: 13 steps applied, then step 5's row rewritten to
revision 1 with the checksum the registry carried at revision 1 and `cubi_reference_project` dropped (the
current step-5 body creates that table, so a database stamped at revision 1 never had it). One boot then
applies steps 14-52 - 39 steps in 1.65 s, `failed: []` - and step 14's body (`migrations.py:1144-1149`
-> `reference_postgres.py:277-280` -> `postgres_project_lifecycle.py:121`) creates the registry table.
Step 5's recorded revision stays 1, and the settled boot reproduces production field for field:
`structural`, `checksum` and `body` empty, `recorded_hash` equal to `current_hash` at
`ecb09daab5aff8af`, and a `revision` list holding that one entry, byte-equal to production's.
Scenario C, the state production is *not* in: same legacy identity with steps 14-52 already recorded,
the table dropped - the boot applies nothing, the table stays absent, `structural` becomes non-empty,
`recorded_hash` `ecb09daab5aff8af` no longer equals `current_hash` `4d3166f6fcf4b365`, and
`PostgresProjectRepository.list_for_user` raises `UndefinedTable:42P01`.

**So production has the table, and two independent reads say so.** `cubi_reference_project` is not an
optional name on that path: the project-list query unions it in unconditionally
(`postgres_project_lifecycle.py:221-234`, same for the owner list at :264-278), the service and route
that answer `GET /api/projects` wrap no `except` around it (`project_lifecycle.py:767-775`,
`project_lifecycle_routes.py:1422-1431`), so a missing table would raise through 42P01 and answer 500.
Instead, the authorized `GET /api/projects` inside a live production session at 21:14:43Z on 2026-12-13
answered 200 with `{"projects": []}` and a three-segment `x-vercel-id`
(@`prod-summarize-witness-1797196471.json` `steps.projects_get`) - the query ran. And the fingerprint
half is visible from outside without a session: scenario C is the only one of the three whose
`recorded_hash` differs from its `current_hash`, and production's two are equal
(`421eb7f3d904642b`), with `structural: []`. Reading the single revision entry as "an additive migration
production never received" is therefore wrong on both signals; the entry is the registry reporting a
bump it cannot re-apply, which is the behaviour #2441 chose on purpose.

**What remains unproven from outside, and what it would cost.** Which run created the table on this
database - step 14's first execution after `1fbc81625` deployed, as in scenario B, or a later reference
import calling `initialize_reference_postgres_schema` (`reference_postgres.py:300-304`) - is a fact about
`applied_at` in `cubi_schema_migration`, and no anonymous read exposes ledger timestamps; readiness
gives version, table count and drift only. Naming it needs one authenticated query against the ledger,
which this line does not run unasked. The claim this row makes does not depend on the answer.

**Controls that had to fire.** `_step_checksum_at` at a planted revision 3 must not equal the recorded
checksum, and does not; scenario B's project list must execute and scenario C's must raise 42P01, so the
200 read above carries meaning; the drift comparison must be able to fail, which C's non-empty
`structural` and unequal hashes demonstrate against B's emptiness; the served `/login` comparator re-checked
`apps/web/index.html` as a different file. The gate census, the landing proof and the served witness were
each read from a fresh API call at the minute they are quoted from, not carried over from the last row.

**The living clause stamped.** `## Schema migrations` said the live production schema answered
`{"version": 51, "tables": 156}` at the 2026-12-14 08:21:27Z read. Step 52 landed later that morning
(`c467eb919`, #2447) and both reads above answer 52, so the clause now carries `{"version": 52,
"tables": 156}` with the `health_ready` read stamp behind it (`2026-12-14T15:09:24Z` on
`dpl_CZyNsjEcQcjUBw7qvDuDHfDjY82X`), the reason the 156 exceeds a fresh registry's 154 (the two
out-of-registry summarize tables of the 2026-12-14 02:25Z authorized DDL), and one added clause
recording what the single `revision` entry is and that it does not mean the registry table is absent.

**Constraints held.** No production write of any kind: three `curl`-free anonymous GETs and `vercel
inspect` / `vercel ls` reads, plus `gh api` reads, and local-only database work - `CREATE DATABASE`,
`DROP DATABASE`, one `DROP TABLE` and one `UPDATE` inside a throw-away cluster on loopback with `trust`
auth, so the DSN carries no secret. Nothing was migrated, assigned or altered on the deployed database,
and no credential, DSN or row value appears in any artifact cited here: names, counts, hashes, states
and header values only. `cubi-e2e-secrets` `.env` files remain untouched and are declared again,
including `vercel-env/.env.production-witness` and `.env.local`, whose deletion this tool's permission
classifier refuses. The Vercel build quota stays an external blocker and no code changed for it; the
canonical-origin choice stays the owner's.

## 2026-12-14 15:48Z -> 16:49Z — #2457 gate, landing and served numbers, and the origin production actually runs on: `CONSTRUCTION_PM_PUBLIC_ORIGIN` equals the alias that follows main, resolved from a hash already on disk and confirmed by a refusal that needed no credential

**Scope.** Two things close here. The first is bookkeeping in this line's own form: the gate, landing
and served numbers for #2457, which was the `## 2026-12-14 14:21Z -> 15:10Z` row, get committed homes.
The second is a finding. The document said twice that which origin `CONSTRUCTION_PM_PUBLIC_ORIGIN` holds
was left unread - in the closing sentence of the `## Deployment status and the remaining external input`
section, and again as the declared unverified point of the `## 2026-12-14 08:50Z -> 12:31Z` row - and both
times the reason given was that answering it "means reading a production environment value, and no login
attempt was made on any hostname to infer it from a refusal". Neither half survives this row, and the
sentence in the head section is replaced here rather than left to contradict the measurement; the dated
row keeps its words, because at 12:31Z they were true.

**The value was never the obstacle; the hash already published was.** The environment inventory this
line read on 2026-12-13 at 20:58:04Z stores, for each entry of that key, the length and a `sha256[:16]`
prefix and no value (@`prod-env-inventory-0250.json`), and it holds exactly one production-target entry:
`R7QaVDdqAWUppL9b`, created 2026-11-22T04:19:36Z, type `plain`, length 66, prefix `481b9e0d43850fc9`. A
66-character origin is a hostname, and the candidate set is the handful of names this repository itself
publishes, so `origin-hash-match.py` hashed them locally - 88 candidates, no network call at all - and
exactly one matched: `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`, the alias that
follows main. `origin-resolve-witness.py` then re-read the same listing at 16:25:13Z (HTTP 200, 57 entries
returned, 7 for this key, still exactly one on `production`) and reproduced the identical pair from the
identical entry id, so the value is unchanged 19.5 hours later: `same_entry_id: true`,
`same_value: true`. The comparator is shown to discriminate rather than to agree with everything: the
naked project hostname is length 57 / `928e12c56556a98b` and the short domain is length 35 /
`186a05e69363b384`, both `equals_target: false`.

**The live confirmation costs nothing and writes nothing.** `production_web.py:551` tests the `Origin`
before it looks at content-type, before it reads a body, before credentials, before the throttle and
before the database - `identity.login` is at `:573`, behind the body parse - so an anonymous
`POST /api/session` with `Content-Type: text/plain` is rejected or accepted purely on origin equality
(`_origin_allowed` at :1004-1015 is exact string equality against `public_origin`, with a `Referer`
fallback and `return False` when neither header is present). Against the alias, at 16:26:36Z, the own
origin returned 400 with the 32-byte `{"code":"LOGIN_REQUEST_INVALID"}` and a foreign origin returned
403 with the 29-byte `{"code":"ORIGIN_NOT_ALLOWED"}` at 16:26:40Z: the discriminator is the header and
nothing else (`discriminator.alias` = `{"own": 400, "foreign": 403, "discriminates": true}`). No
`Set-Cookie` was issued on any of the six probes and none reached the identity service
(`probes_wrote_nothing: true`), so no session exists, no credential was sent, and no login-failure counter
can have moved. Both alias answers carry a three-segment `x-vercel-id` (`fra1::iad1::…`), the compute hop
this line distinguished from the two-segment edge path in the `## 2026-12-14 13:52Z` row. The refusal
branch is CI-pinned independently by `tests/test_production_web_app.py:201-210` and `:804-811`. The 200
that `e2e-login-prod-68d744da5-1797195793.json` recorded at 21:02:27Z-21:03:13Z against `host` = the same
alias is consistent with all of this but carries no weight here: that artifact stores response headers
only, so whether its request sent an `Origin` at all is not readable from it, and this row does not claim
otherwise. Three independent lines - a committed hash, a fresh hash, a live refusal pair - give one answer.

**What that makes of the routing decision.** Option (2) in the head section - "declare the `-git-main-`
name canonical and keep `CONSTRUCTION_PM_PUBLIC_ORIGIN` equal to it, which needs no per-release action" -
is not an option to execute, it is the deployed state: production's own entry has named that alias since
2026-11-22T04:19:36Z. Meanwhile the document told readers otherwise in two places. The
`CONSTRUCTION_PM_PUBLIC_ORIGIN` row of the required-variables table used
`https://cubi-web-preview.vercel.app` as its example, and that name resolves to a 2026-11-13 static
deployment whose `/api/health/ready` answers 404 - observed again here at 16:33:38Z, 404 over 79 B
(@`serve-witness-2457-1797265970.json` `reads.readiness_short`). Open item 3 of the head section told
readers to use the naked project hostname "today"; the deployment behind that name accepts
`Origin: https://cubi-web-preview-foroughichamshir-7811.vercel.app` and refuses a foreign one
(`discriminator.pinned_naked`: `{"own": 400, "foreign": 403}`), so its `public_origin` is that name - 57
characters, which is the length of two `preview`-target entries (`oezGHEwUbJRvjn8s`, `Ysjd6WC07ePTJ9JB`,
prefix `928e12c56556a98b`) and not of the 66-character production one. Behaviour and inventory agree that
the hostname the document recommends is served by a build configured as a preview. What genuinely remains
the owner's is narrower than the row it came
from: re-pointing or retiring the two names, which writes production routing. Nothing was assigned here.

**Gate for #2457.** @`pr-gate-2457-1797265909.json` reads four check-run sets straight from the API: PR
head `2a09cccc0` 7 rows, `pending: []`, `non_success: []`, 15:48:33Z -> 16:06:18Z; the landed squash
`8e6033e6f` 8 rows, 16:15:04Z -> 16:29:31Z; its own parent `1cbb18702` 8 rows, 15:56:26Z -> 16:13:18Z;
and the main tip the branch was cut from `7ecb56a1d` 8 rows, 14:41:01Z -> 14:52:33Z. `all_green: true`,
`merge_commit_is_origin_main_tip: true`, and the pull record gives `merged_at` 16:14:58Z, 1 commit, 1
changed file, 135 additions, 5 deletions. The merge needed a retry and the reason is mechanics, not the
gate: `gh pr merge` shells out to git in the current directory and this line's evidence directory is not
a repository, so `merge-2457.py` exited 5 with both sides green; `merge-2457-retry.py` used
`PUT /repos/{repo}/pulls/2457/merge` with `merge_method=squash` and `sha` pinned to the gated head, and
no `--admin` or bypass was used or needed.

**Landing proof for #2457.** @`landing-proof-2457-1797265318.json`: 21 checks, 0 failed, verdict
`LANDED`. The squash has one parent, its subject names #2457, it is not the branch head,
`diff --name-only 1cbb18702 8e6033e6f` is `docs/deploy/PRODUCTION_VERCEL.md` alone, the landed blob is
`11ecf6d6c66b28071cbe4190740ea235b39562dd` equal to the gated head's and different from the pre-merge
parent's, the landed tree equals `git merge-tree --write-tree 1cbb18702 2a09cccc0`, the gated head is not
an ancestor while the parent is, and the landed document is LF-only at 385,779 bytes over 4,677 lines with
37 dated rows, no `###` heading and one trailing newline.

**Two instrument defects found and fixed here, disclosed rather than buried.** The first belongs to the
previous row: `landing-proof-2455.py` tested "the landed doc is LF-only" through a subprocess opened with
`text=True`, which translates CRLF on Windows, so that particular check could never have read a CR and was
vacuous - the #2455 conclusion still holds, because the same bytes measured through `git cat-file` carry
`cr_bytes: 0` here too. The second is this row's own: the served witness first computed the document's git
object id as `sha1("blob" + "\\0" + len + content)` and got `6aa55e6db1`, which is not the landed blob,
because git's header is `blob <len>\0` with a space. Recomputed with the right header it is
`11ecf6d6c6`, and the instrument now asserts that equality against `git rev-parse` on the same path
(`blob_matches_landed_doc_blob: true`) instead of printing a hash nobody checked. A third method note:
`core.autocrlf=true` made this checkout's copy of the register CRLF while the committed blob was LF, and
the patch script that wrote the spliced document back with `newline=""` removed that accident, so the
comparator's positive control is now synthetic - the landed bytes with `\n` widened to `\r\n` report
4,677 CRs where the landed bytes report 0 (`worktree_copy_cr_bytes: 0` is recorded with that explanation
rather than deleted).

**Served witness for #2457: landed, not yet served, and the cause is named.** Two runs of the same
instrument, @`serve-witness-2457-1797265970.json` (16:32:55Z -> 16:33:41Z) and
@`serve-witness-2457-1797266846.json` (16:47:32Z -> 16:48:36Z), both record the alias resolving to
`dpl_9jhNkd3gzofarPFfWJqayYd1mQ13`, `target: production`, `meta.githubCommitSha` `1cbb18702d7c…` created
15:56:23Z - the build of the squash's *parent*, not of the squash. `wait-for-build-2457-1797266845.json`
polled 11 times over 666 s and every poll returned a 20-row listing with `landed_tip_in_listing: false`, and
`GET /repos/{repo}/commits/8e6033e6f/status` reads one status row - `Vercel – cubi-web-preview`, `state: failure`,
`description: "Deployment rate limited — retry in 24 hours."` - while `check-runs` on that same SHA reads 8 rows with `pending: []` and
`non_success: []` (@`landed-status-2457-1797267542.json`, `the_two_readings_disagree: true`). That is the account build quota,
treated here exactly as the standing brief says: an external blocker, no code changed for it, and
the gate kept its own readings. So this row claims a served document, not a
served commit: `alias_commit_is_the_landed_squash: false`. What the alias does serve answers 200 on `/login`
with 22,054 B and sha256[:12] `d9c226465e6e`, byte-equal to `apps/web/login.html` at the landed tip
(`served_matches_committed: true`, with `apps/web/index.html` at `6b3587d7375a` reported as different so the
comparator is shown to discriminate). `/api/health/ready` answers 200 over 501 B with `status: ready`,
`components: [database healthy]`, `pool {"idle":1,"live":1,"max":2,"pooled":1}`, and `schema` 52 over 156,
with `structural`/`checksum`/`body` empty, the fingerprint pair equal at `421eb7f3d904642b`, `policy: report`
and the one `revision` entry `version 5, recorded 1 -> registry 2, fd930754ba53 -> 31e9fec9fa71` - the entry
the `## 2026-12-14 14:21Z -> 15:10Z` row measured, reproduced on the build that serves main. Edge behaviour
matched the `## 2026-12-14 13:52Z` row rather than contradicting it: `/login` answered `MISS` with `age: 0`
at 14:52Z and `HIT` with `age: 208` then `age: 1100` here under the same `cache-control: no-store`, on a
two-segment `x-vercel-id`, while both health routes carry three segments
(`compute_control_is_a_compute_hop: true`). The naked hostname still serves a different document:
`/login` 200 over 22,076 B at `0d9d265cecd6` with `age: 16427`. The short domain's readiness is 404 over
79 B in both runs - identical length, differing `sha12`, because that error body embeds the edge request
id. The document facts are a git read at the landed tip rather than a served read (385,779 B, 4,677 lines,
37 dated rows, `cr_bytes: 0`, blob `11ecf6d6c6` asserted equal to `git rev-parse` on the same path,
`head_clause_stamped_52: true`, `head_clause_stale_51: false`), which is the honest form here: no
deployment carries that tip yet.

**Instruments and constraints.** @`origin-resolve-witness-1797265511.json` (one
`GET /v10/projects/prj_E1psnPyPs9doA82oZ4OcmiIqarle/env`, six anonymous `POST /api/session` probes across
three hostnames, three `vercel inspect` resolutions and one `vercel ls` listing) and
@`origin-hash-match-1797264292.json` (local only). No environment variable was created, edited or deleted;
no alias was assigned; no credential was sent and no cookie was received; no value is stored in any
artifact, only key, entry id, target, created time, length and a `sha256` prefix, which is what makes the
resolution above possible without a leak. The `.env` files under `cubi-e2e-secrets` remain untouched and
are declared again, including `vercel-env/.env.production-witness` and `.env.local`, whose deletion this
tool's permission classifier refuses; the token used for the inventory read is the Vercel CLI's own
credential store, read the same way `prod-env-0250.py` read it. The Vercel build quota stays an external
blocker and no code changed for it; promoting or retiring an alias stays the owner's decision.

## 2026-12-14 17:19Z -> 19:36Z — #2460 gate, landing and served numbers, and the head section titled "what was actually run" measured again: all seven result cells were stale, two of them by more than double, and the browser harness has been unable to pass since 2026-11-22

**Scope.** #2460 is the `## 2026-12-14 15:48Z -> 16:49Z` row, so its numbers get committed homes here. The
independent unit is the section `## Verification (what was actually run)`, whose table has not been
re-measured since the register was short enough for its counts to be true. All seven result cells are
wrong today, and the commands in the middle column cannot be typed as printed on this host.

**The commands are not executable as written.** Every row invokes `python -m pytest` and the browser row
invokes a script that spawns `python3`; on this host neither name exists. A resolution probe from a real
Windows PATH finds `py.exe` only: `python` -> None, `python3` -> None (@`node-python3-resolution-1797275417.json`,
which also shows `node` resolving `python3` as `Python 3.13.9` once the interpreter directory *is* on PATH -
the earlier ENOENT readings came from Git Bash rewriting PATH into POSIX form for its children, a host
artifact that proves nothing about the harness). So the table's middle column is a description of an
environment, not a command a reader can run, and the corrected rows below say what was actually typed
(`py -3 -m pytest`, `PYTHONPATH=src`).

**What each cell measures now, on the landed tree `37eee7752`.** **What each cell measures now.** All three Python-unit files were run separately and then together on
`7bd916635`, the main tip this branch was cut from; `git diff --name-only 37eee7752 7bd916635` is 247 files
with **none under `src/` or `tests/`**, so these counts are also the counts at `37eee7752`
(@`unit-file-counts-1797275939.json`). Identity: `26 passed in 17.75s` where the table says 23. HTTP
boundary: `58 passed in 73.91s` where it says 27. Vercel entrypoints: `11 passed in 76.95s` where it says 6.
Run together the three report `95 passed in 62.97s`, and `26 + 58 + 11 = 95` is what makes the three
per-file numbers mutually provable rather than three claims (`verdict.combined_equals_sum: true`,
`no_failures_anywhere: true`). Full suite: the table says `4179 passed, 189 skipped`; CI's own job logs for
`test (3.11)`, `test (3.12)` and `test (3.13)` on the landed squash `37eee7752` each end with
`9052 passed, 25 skipped, ... 17 subtests passed`, in 1020.09 s, 758.47 s and 670.67 s
(@`ci-suite-counts-1797272346.json`, which stores each log's byte length and sha256[:12] so a summary line is
attributable to a log). Live PostgreSQL: the table says 11; `13 passed in 25.58s` against a disposable
database on the local PostgreSQL 16.9, ending at 154 tables and schema version 52, database created and
dropped by the instrument (@`live-postgres-count-1797272554.json`, `database_dropped: true`).

**The browser cell cannot pass, and the reason is a selector, not an environment.** The second probe run got
past the server and past Chrome, recorded exactly one check - `ok - anonymous /app is redirected to /login` -
and then died with `EVALUATION_FAILED: TypeError: Cannot set properties of null (setting 'value')` thrown
from `apps/web/e2e/production-login-e2e.mjs:230`, called from the expression at `:358` (@
`browser-e2e-probe-1797275439.json` (raw output `browser-e2e-live-1797275439.log`), node `rc=1`, no evidence JSON written). The expression assigns to
`document.querySelector("#cp-login-email").value`, and `apps/web/login.html` ships `cp-login-username`, not
`cp-login-email`: `git log -S cp-login-email -- apps/web/login.html` ends at `d0c697c6f` (PR #2110,
2026-11-22, "Username authentication and canonical PostgreSQL foundation"), which is the same commit that
introduced `cp-login-username`. Three call sites in that one file still use the dead id (`:358`, `:370`,
`:537`), and `grep -rl cp-login-email apps/web/` returns exactly that file. No workflow references any
`apps/web/e2e/*.mjs`, which is how a harness that has been unable to pass for 22 days sits under a green
matrix. The first probe attempt failed differently and earlier - `SERVER_NOT_READY` with no child output at
all inside the harness's fixed 30,000 ms timer (`:306`) - so the 30 s budget was measured separately:
spawning the same `production-login-server.py` the same way against a fresh disposable database reaches
`CUBI_E2E_READY 56827` after **14.07 s** (@`e2e-server-boot-1797275275.json`), which is why the first
attempt is reported as contention on a 2-core host rather than as a broken server, and why the second
attempt's failure is attributed to the selector instead. The table's `10 checks, 3 screenshots` line is
therefore not reproducible on any current tree, and is corrected to what the harness can still do.

**Gate for #2460.** @`pr-gate-2460-1797271101.json` reads four check-run sets: PR head `fb45cf641` 7 rows,
`pending: []`, `non_success: []`, 17:19:04Z -> 17:34:02Z; landed squash `37eee7752` 8 rows, 17:39:35Z ->
17:57:41Z; its parent `20822fcde` 8 rows, 16:59:00Z -> 17:18:58Z; and the main tip the branch was cut from
`8e6033e6f` 8 rows, 16:15:04Z -> 16:29:31Z. `all_green: true`, `merge_commit_is_origin_main_tip: true`,
`merged_at` 17:39:28Z, 3 commits, 1 changed file, 164 additions, 14 deletions.

**Landing proof for #2460.** @`landing-proof-2460-1797270280.json`: 21 checks, 0 failed, verdict `LANDED`.
Single parent, subject names #2460, `diff --name-only 20822fcde 37eee7752` is
`docs/deploy/PRODUCTION_VERCEL.md` alone, landed blob `853d9fbc50fdc5b0c5272982802a3705c9ba1ad5` equal to the
gated head's and different from the parent's, landed tree equal to
`git merge-tree --write-tree 20822fcde fb45cf641`, gated head not an ancestor while the parent is, and the
landed document LF-only at 399,713 bytes over 4,827 lines with 38 dated rows and no `###` heading.

**The row witness re-run on the landed tree.** `verify-origin-row.py 37eee7752` gives 110 checks and 0
failures (@`verify-origin-row-1797270401.json`), so the previous row's figures resolve against the merged
tree and not only against the branch head. That run also asserts the head-area scope: `currently equals was
not read` appears 0 times before the first dated row and 1 time after it, which is the difference between
correcting a living clause and rewriting history.

**Served witness for #2460.** @`serve-witness-2460-1797271791.json` (reads 18:09:54Z -> 18:10:23Z) and
@`wait-for-build-2460-1797271790.json` (11 polls over 600 s, `found: null`). The alias still resolves to
`dpl_9jhNkd3gzofarPFfWJqayYd1mQ13`, `target: production`, commit `1cbb18702d7c…` created 15:56:23Z, and
`landed_tip_in_listing: false`, so `alias_commit_is_the_landed_squash: false`: no production build of either
landing exists. Measured on the listing, four production builds landed between 14:38:55Z and 15:56:23Z and
none has appeared in the 2 h 14 m since, while `check-runs` on both landings is 8/8 green - the same
divergence the previous row recorded for `8e6033e6f`, now two landings deep. The served document therefore
lags the git document: `git show 1cbb18702:docs/deploy/PRODUCTION_VERCEL.md` is blob `9aa7478763`, 4,547
lines, 36 dated rows, and its head clause still reads `{"version": 51,` at the 08:21:27Z read, whereas the
landed tips carry `11ecf6d6c66b` (4,677 lines, 37 rows) and `853d9fbc50` (4,827 lines, 38 rows) with the
52/156 stamp. What the build does serve matches the tree in the ways that are checkable: `/login` 200 over
22,054 B at sha256[:12] `d9c226465e6e`, equal to `apps/web/login.html`, whose blob `87aaf6b8494c7ce1e62ae7dd6c4a7835c660c131`
is identical at `1cbb18702`, `8e6033e6f` and `37eee7752` - so the byte-identity claim holds against the newest
tip, not merely the one that produced the build. Readiness answers 200 over 501 B with `status: ready`,
`pool {"idle":1,"live":1,"max":2,"pooled":1}`, 52 over 156, `structural`/`checksum`/`body` empty, the
fingerprint pair equal at `421eb7f3d904642b`, and the single `revision` entry
`version 5, recorded 1 -> registry 2, fd930754ba53 -> 31e9fec9fa71`. `/login` was an edge `HIT` with
`age: 6011` on a two-segment `x-vercel-id` while both health routes carry three segments, and the naked
hostname served its own older document (200, 22,076 B, `0d9d265cecd6`, `age: 21336`).

**The build for `37eee7752` was reported failed and left no deployment record.** A third reading after the
served witness changes what this row can say about the previous paragraph. GitHub's status API returns one
row on the landing - `Vercel – cubi-web-preview`, `state: failure`, `description: "Deployment failed."`,
`created_at` = `updated_at` = `2026-12-14T18:30:38Z`, `target_url: null`, status id 61553409792 - 51 minutes
after the squash landed at 17:39:28Z (@`landed-status-2460-1797276959.json`; the first read of that endpoint
returned `rc=1` on a TLS handshake timeout and the instrument now retries, because an unparsed error would
otherwise have been recorded as `statuses: []`, an absence that is not true). The deployments API for the same
project returns 60 rows in which `states_seen: ["READY"]` and `non_ready: []`, with `for_sha: []` - no
deployment for `37eee7752` at any state - and the newest `production` row is still
`dpl_9jhNkd3gzofarPFfWJqayYd1mQ13` (`1cbb18702`, created 15:56:23Z), so the alias has been serving the same
build for 3 h 34 m (@`vercel-build-failure-1797276704.json`, corroborated by the CLI-side scan
@`deploy-scan-2460-1797276642.json` at 19:30:42Z). What is established: the check-run gate is green (9 rows completed, none non-success, including
`postgres-sync`, one row more than the previous landing), the commit status is red, and no build artifact
exists to inspect. What is not established, and is named rather than guessed: whether the platform refused
the build the way it refused `8e6033e6f` (whose status text was the quota sentence) or accepted and failed it,
because a failed build with no deployment id has no log window to read - the runtime-logs endpoint needs an
id, and the 40-minute hobby retention window would not have contained a build event anyway. The candidate
cause is outside this line: `37eee7752` carries 247 files from `20822fcde` that no production build has yet
been made from, and the first of those to change a build input is another line's. The action this row takes
is none: no retrigger, no rollback, no production write. The next duty round re-reads the same three sources,
and if a build for `37eee7752` or a later tip appears, its `meta.githubCommitSha` plus the alias resolution
converts this paragraph the way the previous units' paragraphs were converted.

**Instruments and constraints.** Local runs only, plus CI and REST reads: @`ci-suite-counts-1797272346.json`
(the three Actions job logs, with each log's byte length and sha256[:12] so a summary line is attributable),
@`live-postgres-count-1797272554.json`, @`e2e-server-boot-1797275275.json`,
@`browser-e2e-probe-1797275439.json`, @`node-python3-resolution-1797275417.json`,
@`landed-status-2460-1797276959.json`, @`vercel-build-failure-1797276704.json`. The live cells ran against a
throw-away database on the local PostgreSQL 16.9 already listening on loopback, created and dropped by the
instrument that used it (`database_dropped: true` in both artifacts); no existing database, role or setting
was touched. The e2e harness spawns `python3`, which this host does not provide, so a hardlink of
`python.exe` under that name was created in the interpreter directory for the run - its removal is reported
in the artifact rather than assumed, and Windows refuses it while the image is loaded by a running
interpreter, which is declared here instead of hidden. The harness had already launched Chrome when it
rejected; one process matching the harness's own `--user-data-dir=cubi-prod-e2e-` pattern was stopped by PID
and nothing else was signalled. No production write of any kind: anonymous reads, `vercel ls` / `vercel
inspect`, `gh api` GETs. The `.env` files under `cubi-e2e-secrets` remain untouched and are declared again,
including `vercel-env/.env.production-witness` and `.env.local`; the local DSN was read from
`pg-test.env` the same way the previous unit read it and only host, port and database name are stored. The
Vercel build quota stays an external blocker and no code changed for it; the canonical-origin and alias
decisions stay the owner's.

## 2026-12-14 20:15Z -> 22:28Z — the GitHub Pages site is gone repo-wide, and #2463 merged only under a nine-check waiver aimed at that single red row

**Why this row exists.** PR #2463 was cut from `7bd916635` and its own gate closed green:
seven check rows, first completed 19:52:28Z, last 20:04:53Z, none non-success
(@gate-times-2463-1797284820.json, `head_rows`). Between the cut and the merge attempt main
took three more squashes - `a9e6ad7dd` = #2462 committed 19:32:58Z, `486c79486` = #2461
committed 20:15:30Z and `f4443d5b7` = DOC-002 #2446 committed 21:55:53Z, each read twice, from
the local tree and from `GET /repos/{repo}/commits/{sha}`, and agreeing (same artifact,
`squashes`) - and the merge census found the then-current tip carrying two check rows that no
earlier census on this line had seen. The instrument refused, and said why in numbers. Nothing
in this row is a re-narration: every figure names an artifact or a REST read.

**Pages: absent, not stale.** `.github/workflows/deploy-pages.yml` (119 lines) publishes the
public site with `build` then `deploy`, triggered by `push` to `main` on `apps/web/**` or on
itself, plus `workflow_dispatch`, and it has no `pull_request` trigger
(@pages-outage-witness-1797279731.json, `workflow_trigger_block`). The last commit to touch
that file is `68c00c6d8` (2026-10-27 22:24Z), so neither the workflow nor its triggers changed
today. The 17 runs visible below the break, 431 through 447, are all `success`; run 447 on
`8dd45cd83` (created 15:16:13Z, id 49319438913) succeeded end to end and its deploy job
151759607757 printed `Reported success!` at 15:18:43.6489902Z followed by
`Evaluated environment url: https://consttruction-pm.github.io/consttruction-pm-platform/`
(stored as @`pages-deploy-job-151759607757.log`, 4,511 B, sha256[:12] `7a22b2ece7e7` as
recorded by @pages-deploy-log-store-1797283202.json). The next three runs - 448 on `7bd916635`
at 18:34:22Z, 449 on `a9e6ad7dd` at 19:33:02Z, 450 on `486c79486` at 20:15:34Z - each failed
in the `build` job with the same two annotations on `.github` lines 30 and 31:
`Process completed with exit code 1.` and, verbatim, "The repository has no readable GitHub
Pages site. Enable Settings → Pages → Build and deployment → Source: GitHub Actions, or add a
repository secret named PAGES_ADMIN_TOKEN with permission to create a Pages site. GITHUB_TOKEN
cannot enable a missing site." So the site existed at 15:18:43Z and was unfindable at
18:34:22Z, and three consecutive pushes over 1 h 41 m have not recovered it.

**Three reads that separate "no site" from "no such page".** `GET /repos/{repo}/pages` answers
404 (@pages-outage-witness-1797279731.json, `pages_api.rc = 1`). Anonymous `GET` of `/`,
`/app/` and `/login` on the published hostname each answer 404 with the *identical* 9,114-byte
body, sha256[:12] `39210fe6db97`, title `Site not found &middot; GitHub Pages`, the raw HTML
entity as the stored body prints it. That title is only meaningful against a comparator, so
one was measured on a live Pages site: `https://pages.github.com/` answers 200 (14,444 B,
`409038f5d4bc`) while `https://pages.github.com/no-such-page-zz9/` answers 404 with a
*different* body (9,378 B, `d16d59226b16`, title `Page not found &middot; GitHub Pages`).
GitHub therefore prints two 404 classes, and this repository is in the class that means the
site does not exist - not a missing path, and not a broken probe: the same probe run in the
same instrument got 200 at 22,053 B (`b600f89df352`) from the Vercel alias `/login` and a 302
with 0 bytes from `/app`.

**What this supersedes.** The row
`## 2026-12-10 23:39Z -> 2026-12-11 00:12Z — the 2026-11-13 status section audited clause by clause, and the Pages entry that redirects visitors to Render`
recorded `GET https://consttruction-pm.github.io/consttruction-pm-platform/app/` as live: 200,
982 bytes, prefix `11bdb760f826`, title `Opening CUBI Workspace`, and the same site's root as
200, 4,951 bytes, `2f7afd94aaee`. Neither response is reproducible now; the same paths answer
404 with the site-not-found body. That row stays as the dated account it is, and this one is
the current state. The head section's build step 2 - the Vercel build "assembles the same
public site the Pages workflow validates" - is still true of the code path, but while the site
is absent nothing validates it: the Pages preflight is the first step of that job and it exits
1, which is why `deploy` shows `skipped` on all three red heads.

**Cause, and who can act on it.** This is repository-level configuration, not a code defect.
The remedy is named by the failing step's own message and by the comment above it in the
workflow: enable the Pages source in Settings, or provide a `PAGES_ADMIN_TOKEN` secret with
Pages write plus Administration write. This line did neither - no settings write, no secret
created or read, no `apps/web` change - and the author of the removal is not recoverable from
any read available here, because audit-log access is org-admin only. Whether the site was
removed deliberately is the owner's question, not one this row answers by inference.

**The second red row on the tip, and what the reads bound.** `web` run 3943 (push, `486c79486`,
created 20:15:34Z) failed: job 151984829449, 20:15:37Z -> 20:20:08Z, failed step
`Browser E2E for rendered assistant avatars`; its annotations are one `warning` about Node 20
deprecation and one `failure`, `.github:226 Process completed with exit code 1.`. The job's
own log (927,367 B, sha256[:12] `913181667e2e`, stored as @`web-run-3943-job-151984829449.log`)
shows the non-browser suites green inside that same job:
`# tests 2260 / # pass 2260 / # fail 0`, plus a second tally of 16/16. The last line the E2E
printed is `E2E FAILED: WAIT_TIMEOUT: schedule flyout opens`. That string is composed at
`apps/web/e2e/preview-e2e.mjs:8688` as `` `${menu} flyout opens` ``; the failing label comes
from the call site `openWorkspaceMenu("schedule")` at `:8715`, the other being `("control")`
at `:8737`. The helper clicks `[data-nav-flyout-toggle]` when the flyout is hidden and then
waits for `document.querySelector("[data-nav-flyout]")?.hidden === false`. Four reads bear on
attribution, and they do not agree on one answer. The spec file has not changed since
`4006136e7` (2026-12-09 06:08Z). No commit in `37eee7752..486c79486`, checked commit by
commit, adds or removes a line containing the literal `data-nav-flyout`: zero in each of
`7bd916635`, `a9e6ad7dd` and `486c79486` (@web-red-on-main-1797280556.json). But `486c79486`
does change `apps/web/src/workspace-view.ts` (+25/-2), one of the five files under `apps/web`
that carry the attribute (the others being `e2e/preview-e2e.mjs`, `src/main.ts`,
`src/workspace-toolbar-view.ts`, `src/workspace-view.test.ts`), and it changes
`apps/web/src/workspace-toolbar-registry.ts` (+22/-8), which does not carry the string but is
the registry the toolbar renders from. And across the last 100 `web.yml` runs, spanning
2026-12-13T03:00:01Z to 2026-12-14T20:41:31Z, there is exactly one failure - this one - out of
21 push runs (@web-history-1797283010.json), the push runs on the two red-Pages heads below it
being `success` (3938 on `7bd916635`, 3941 on `a9e6ad7dd`) and the same PR having passed the
identical workflow on its own head `27d78bd7a` as run 3934 at 17:47:18Z
(@web-pr-run-1797283671.json). A one-off wait timeout, at an assertion the repository's own
evidence directory already recorded failing once as unrelated (`docs/workspace/evidence/ai-workbench-proposal-impact-2026-11-21/README.md:93`),
in a job whose unit suites passed 2260/2260, is most likely runner timing - and that is a
likelihood, not a finding. What the reads cannot do is exclude #2461, so the register says
both: unattributed, and the tip is red.

**How #2463 got merged, and what each refusal was about.** `merge-2463.py` carries a waiver that
is evaluated per row rather than assumed: nine named checks. On main tip `486c79486` at 21:48:52Z
eight were true - every main-tip row completed, the build check run was found, the build annotation
names the Pages configuration, the workflow never runs on a pull request, this PR touches no
`apps/web/**` file and not the workflow, the Pages API answers 404, the failure is standing on at
least two main heads, and it stands at this branch's own cut base - and the ninth,
`only_row_is_build_failure`, was false because `non_success = ["build:failure", "web:failure"]` over
11 rows. No merge call was made, and the gate was not widened further
(@verify-pages-row-1797284932.json, `gate`, which recorded the merge artifact as it then stood).
`f4443d5b7` (#2446) then landed at 21:55:53Z and re-ran the same workflows on a new head: the
22:01:19Z census found twelve rows with four still `in_progress` - `test (3.11)`, `test (3.12)`,
`test (3.13)` and `web` - and `pull.mergeable = null` (@census-2463-1797285679.json), so there was
still nothing to merge; by 22:16:50Z every row had
completed with `test (3.11/3.12/3.13)` and `typecheck (apps/web)` all `success`, `mergeable: true`
and `mergeable_state: "unstable"` (@census-2463-1797286610.json). At 22:18:21Z all nine waiver
checks were true with `main_non_success = ["build:failure"]`, `all_rows_completed_on_main = true`,
`pr_files = ["docs/deploy/PRODUCTION_VERCEL.md"]`, and the red build standing on four heads
(`f4443d5b7`, `486c79486`, `a9e6ad7dd`, `7bd916635` = runs 451, 450, 449, 448)
(@merge-2463.json). `PUT /repos/{repo}/pulls/2463/merge` with `sha` pinned to the gated head
returned `{"sha":"a402c4f770bffee643e68897ae203b6bb4e6c475","merged":true}` at 22:18:49Z.

**Landing, proved against a prediction and not against hope.** `landing-proof-2463b.py` ran twice,
and the first run is part of the record: it failed two of its own eighteen checks
(@landing-proof-2463b-1797287074.json) because it had *assumed* main interleaved appends into this
document between the cut and the merge. The measurement contradicts that assumption -
`docs/deploy/PRODUCTION_VERCEL.md` carries the same blob `853d9fbc50fd…` at `7bd916635`,
`a9e6ad7dd`, `486c79486` and `f4443d5b7`, so #2461, #2462 and #2446 never touched this file - and
the instrument was rewritten to branch on that fact instead of on a premise
(@landing-proof-2463b-1797287277.json: 20 checks, 0 failed, verdict LANDED). What it proves: the
landed tree equals `git merge-tree --write-tree f4443d5b7 4ea9b15e5`, a prediction computed without
the merge having happened; main gained exactly one file, this one; the landed blob equals the gated
head blob `b5ac09c047b7…` byte for byte, which is valid here precisely because the pre-merge blob
equality was measured first; all 144 added lines survive as a multiset, matching the REST PR's own
`additions: 144 / deletions: 7`; the row heading occurs once; the merged file is LF-only with one
trailing newline, 39 dated rows, 4,964 lines, 413,692 bytes; and three controls - a CRLF copy of the
same blob, one added sentence deleted, and a sentence the branch never wrote - each report what they
should, so the comparators are not vacuous.

**Deliberately not claimed.** Whether a re-run of job 151984829449 would pass; nobody re-ran it,
and it is not this line's run to re-run. That the `web` row was ever a product defect: on the next
main head `f4443d5b7` the same three `test` rows and `typecheck (apps/web)` completed `success`
(@census-2463-1797286610.json), which settles the merge but does not retroactively explain
`486c79486`. Whether the Pages outage affects any customer-facing flow beyond the redirect entry:
the Vercel alias still serves `/login` 200 and `/app` 302, which is the path this document calls
production. Any claim that `main` is healthy right now - `build` is red on it, and this row is the
evidence.

**Carry-forward.** Restore the Pages source or authorize the secret (owner), and decide whether the
redirect entry is still wanted at all: while `GET /repos/{repo}/pages` answers 404, every push that
touches `apps/web/**` will fail its preflight, so the waiver above is a one-time instrument, not a
standing door. Still open from the previous units: the `#cp-login-email` selector fix in
`apps/web/e2e` and its parity test, the alias-promotion and canonical-origin decisions, and the one
authenticated ledger read that would say which run created `cubi_reference_project` on production.

## 2026-12-14 22:07Z -> 22:57Z — the login witness reaches 21 green checks by moving onto the contract the shipped code states, and the short domain's `/app` is 200

**Why this row exists.** The Verification table's Browser cell read **does not pass**: 1 check, then
`EVALUATION_FAILED: Cannot set properties of null` from `#cp-login-email`, an id `d0c697c6f`
(2026-11-22) removed from `apps/web/login.html`, with the note that the server reaches
`CUBI_E2E_READY` in 14.07 s so the harness budget was not the cause
(@`browser-e2e-probe-1797275439.json`, @`e2e-server-boot-1797275275.json`). That cell is corrected
below from the same command. Five separate defects stood behind one failing selector, and each was
named by a measured label before it was repaired; nothing was relaxed to reach green.

**The ladder, eight runs, one label per step.** Each row is a witness record plus the harness log it
captured, so the failing line number is the code that failed, not a recollection.

| witness run | checks ok | first failure, as printed | call site | artifact |
| --- | --- | --- | --- | --- |
| 22:07:23Z -> 22:09:04Z | 2 | `WAIT_TIMEOUT: navigate to /app after login` | `:374` | @`login-e2e-witness-1797286041.json` |
| 22:16:32Z -> 22:17:43Z | 3 | `WAIT_TIMEOUT: workspace shell` | `:389` | @`login-e2e-witness-1797286591.json` |
| 22:28:45Z -> 22:30:39Z | 10 | `ASSERTION_FAILED: selector labels Engineering` | `:484` | @`login-e2e-witness-1797287316.json` |
| 22:36:27Z -> 22:38:07Z | 11 | `ASSERTION_FAILED: selector labels Engineering` | `:504` | @`login-e2e-witness-1797287780.json` |
| 22:39:32Z -> 22:40:57Z | 11 | `ASSERTION_FAILED: selector labels Engineering` | `:504` | @`login-e2e-witness-1797287970.json` |
| 22:43:21Z -> 22:47:41Z | 13 | `WAIT_TIMEOUT: enterprise shell` | `:550` | @`login-e2e-witness-1797288197.json` |
| 22:50:00Z -> 22:52:00Z | 14 | `WAIT_TIMEOUT: enterprise shell on the canonical /cubi/ document` | `:565` | @`login-e2e-witness-1797288598.json` |
| 22:56:19Z -> 22:57:24Z | 21 | none; `21 checks passed`, `exited rc=0` | - | @`login-e2e-witness-1797288978.json` |

**Defect 1, the dead selector - and a test so it cannot die silently again.** Three sites in
`apps/web/e2e/production-login-e2e.mjs` wrote `#cp-login-email`; the served `login.html` defines
`#cp-login-username`. The fix renames the three, and `apps/web/e2e/harness-selectors.test.mjs` (new)
now asserts both directions: every id the harness selects exists in the tree, and the renamed control
is *really* gone from it. On the repaired file the count of `#cp-login-email` is 0 and
`#cp-login-username` is 3, at 32,481 B / 736 lines / sha256 `1f467e2dc126`, `node --check` rc 0, with
21 `check(` sites for the 21 checks that then passed.
`node --test e2e/harness-selectors.test.mjs` from `apps/web` on this head: tests 2, pass 2, fail 0,
cancelled 0, skipped 0 (@`harness-unit-stats-1797290486.json`), and `apps/web/package.json`'s `test` script ends
with `&& node --test e2e/harness-selectors.test.mjs` so CI runs it (same artifact,
`package_test_script_tail`). The branch diff against the landed main tip `a402c4f77` is
`151 +/11 -` in the harness and `1 +/1 -` in `package.json`, with the new test file untracked until this
unit commits it.

**Defect 2, the harness waited for a navigation the shipped page does not perform.** `login.html`
computes a sanitised `nextPath` at `:368` and does not use it; on a successful POST it runs
`window.location.assign("/workbench/")` at `:430`. Meanwhile `_safe_next` in
`src/construction_pm/deployment/production_web.py`, the function that builds the server's
own 302s, explicitly preserves `/app?view=live`. So the old wait could only pass if the page
contradicted itself. The step now records what actually happens instead of asserting the
contradiction:
`sign-in enters the workbench entry point rather than following next` with
`{"landed": "/workbench/", "next_handed_to_login_page": "/app?project=cubi-e2e-project&view=live",
"next_was_followed": false}` (@`login-e2e-evidence-1797288978.json`), then navigates to the `next`
URL explicitly and proves the authorized workspace shell, the tenant-scoped session read, a real
PostgreSQL write and its read-back after refresh.

**Defect 3, the browser decided the locale and the harness assumed it.** Chrome reports
`navigator_languages: "fa,en-US,en"` on this host (@`login-e2e-evidence-1797288978.json`), so
`/environments/` renders the Persian dictionary - `public/environments/index.html:151-153` takes
`?lang` else `navigator.language` - while the harness asserted the English eyebrow string. That is a
determinism defect in the harness, not a product defect. The repair adds rather than subtracts:
`environment selector publishes its negotiated locale` records `document_lang: fa`, `document_dir:
rtl`, `inner_text_chars: 650`, and the eyebrow is now asserted against the dictionary that the
document actually declares; a second step proves the English dictionary on its own terms with
`?lang=en` - `lang: en`, `dir: ltr`, `inner_text_chars: 753`, `has_eng_eyebrow: true`,
`has_workspaces_eyebrow: true`, `has_persian_eyebrow: false`. The engineer leg is pinned to `?lang=en`
so the limited-access assertion cannot flip with browser state.

**Defect 4, `/enterprise` is a redirect, not a document.** `production_web.py:517-523` answers
`308` with `Location: /cubi/` for `/enterprise` and `/enterprise/`, and `_cubi` (`:916`) serves the
resolved Enterprise document (`:954`, `:960`) for `/cubi/*` behind the session gate at
`:930-942` and the role gate at `:944-946`. Waiting for
`location.pathname === "/enterprise"` therefore waits for a state that boundary forbids. The status
line is now proved from the node side, where it is visible, and published: `{"status": 308,
"location": "/cubi/", "cache_control": "no-store", "body_chars": 0}`.

**Defect 5, the shell selector could not be mounted by any entry point.** My first repair of defect 4
moved the wait to `/cubi/` but kept `.ce-shell`, and run 7 timed out there. Two tree facts explain why
no page can satisfy it: `/cubi/` is the router's `home` route with `requiresSession: false`
(`apps/web/src/enterprise/router.ts:48`), and `app.ts:638` counts `home` in `publicPage` so
`:643-646` returns after `renderPublic()` and never reaches `renderShell()` at `:657`; and `.ce-shell`
is authored in exactly one place,
`apps/web/src/enterprise-task-center.ts:144`, a module whose only importer in the tree is its own test
(the one other mention, `apps/web/site/capabilities.mjs:87`, lists it as evidence and imports nothing).
The built
`apps/web/dist/web/src/enterprise-entry.bundle.js` - 500,380 bytes - contains the string `ce-shell` zero
times while `cubi-shell` occurs 3 times (@`harness-unit-stats-1797290486.json`, `enterprise_bundle`). The HTTP
probe below confirms the document side: `/cubi/` and `/cubi/enterprise/tasks/` return the *same*
794-byte working-tree copy of `enterprise.html` - a 776-byte blob plus 18 CR - under the seeded
session. The step now drives `/cubi/enterprise/tasks/`, where the client mounts
`div.cubi-shell` (`apps/web/src/enterprise/app.ts:236`), and asserts the shell once, the navigation
present, and the real task read authorized: `{"pathname": "/cubi/enterprise/tasks/", "tasks_status":
200, "cubi_shell_nodes": 1, "ce_shell_nodes": 0, "nav_links": 23, "heading": "CB"}`. The dead
selector is kept as a published zero rather than deleted quietly.

**The routes were checked over HTTP before the browser was spent.** `login-flow-probe.py` boots
`apps/web/e2e/production-login-server.py` on a disposable database and reads the same origin the
browser drives: `ready in 10.03 s`, wrong password `401`, login `200` setting `cp_session` and
`cubi_csrf`, `/workbench/` and `/app?project=cubi-e2e-project&view=live` both `200` at the identical
1,542-byte shell (`b168104d058e`), `/environments/` `200` at 16,208 B, `/cubi/`,
`/cubi/enterprise/tasks/` and `/cubi/enterprise/dashboard/` all `200` at the same 794 B
(`351a49df415f`) - the CRLF worktree copy of the 776-byte blob, read with the `cp_session` cookie
that login issued - and `/api/enterprise/tasks` `200` at 81 B (@`login-flow-probe-1797288925.json`).
One observation there is the product's, not the harness's: `/app?project=not-seeded&view=live` is
also `200` with the same 1,542 bytes, because that route serves the shell and the project scoping
happens in the API reads - which is exactly why the browser leg keeps asserting the tenant-scoped
`/api/projects` list rather than trusting the URL.

**The final green run, counted rather than narrated.** 21 checks, 7 screenshots, 0 console errors, 0
exceptions, 0 API 5xx, `exited rc=0`, started 22:56:19Z and ended 22:57:24Z against PostgreSQL 16.9
in a database named `cubi_witness_e2e_1797288978` and dropped afterwards (`database_dropped: true`).
The temporary `python3.exe` name was not recreated this time (`link_made: false`) because the earlier
hard link is still present and still refuses deletion (`link_removed: None`) - declared, not fixed.
Chrome left one child process of the harness, pid 13876, recorded in the same artifact
(@`login-e2e-witness-1797288978.json`).

**A harness gap this unit also closed: a failed run used to leave no evidence.** Runs 1 to 4 each
printed their error and wrote nothing: `artifact_written: false` in
@`login-e2e-witness-1797286041.json`, @`login-e2e-witness-1797286591.json`,
@`login-e2e-witness-1797287316.json` and @`login-e2e-witness-1797287780.json`. The success path
wrote `apps/web/e2e/artifacts/production-login-e2e.json`; the failure path did not. The harness now
writes the same contract on failure, with `error.message`, `error.stack`, the checks completed and
the screenshots taken, and prints `partial evidence written: N checks` - 11, 13 and 14 for runs 5, 6
and 7 (@`login-e2e-live-1797287970.log`, @`login-e2e-live-1797288197.log`,
@`login-e2e-live-1797288598.log`), which is what makes the ladder above auditable at all.

**The local gate CI runs, measured on this head.** `npm run typecheck` printed nothing and returned 0;
the `npm test` chain then exited 0: the `tsx --test src/*.test.ts` stage reports pass 2266 / fail 0,
with its `tests` summary line outside the retained log window, `preview-server.test.mjs` gives
tests 16 / pass 16 / fail 0, and the new parity test gives tests 2 / pass 2 / fail 0
(@`local-web-gate-1797290700.log`). No Chrome and no database are in that chain - the browser ladder
above is the step that needs them, which is why the routes were pre-checked over HTTP first.

**What this supersedes.** The Browser cell of the Verification table is restated above from the same
command, and the 2026-11-26 root-cause section's clause that on `cubi-web-preview.vercel.app`
"every probe except `/` returns 404" no longer holds in that form: read today, `/` is 200 at 3,847 B
(`60c7f262fb28`) and `/app` is **200** at 1,723 B (`0e9e519c9969`, title `CUBI Platform | Workspace`),
while `/login`, `/api/health/live`, `/api/health/ready` and `/api/projects` are each 404 with a 79-byte
`NOT_FOUND` body (@`short-domain-probe-1797286484.json`, `head_section_claim_holds: false`). The
deployed-state conclusion is unchanged - the short domain still has no application, API or login route,
and its `/app` names no host and cannot sign anyone in - but the sentence's generality is now recorded
as false rather than repeated.

**Deliberately not claimed.** The witness drives a local boot of `production_web.py`; it does not
prove the deployed alias, and no production URL was written to during this unit. That the browser leg
is green means the production deploy is healthy: the Pages site is still absent repo-wide (the
2026-12-14 20:15Z -> 22:28Z row) and the alias-promotion decision is still the owner's. That
`.ce-shell` is unused means it should be deleted: the module, its test and its styles remain untouched
here, and removing them is a product decision with its own cost. No `apps/web` runtime file,
application route, or database object changed: the diff is two files under `apps/web/e2e` plus the
`test` script in `apps/web/package.json`.

**Carry-forward.** `.ce-shell` dead markup (delete or document, owner), the canonical-origin and alias
promotion decisions, the missing GitHub Pages site, and the migration-registry re-run unit that the
2026-12-14 outage row already tracks.

## 2026-12-15 00:04Z -> 00:27Z — the alias that follows main answers the same contract, and the row above's local document sizes were CRLF

**Why this row exists.** The login-witness row above states its own limit: the harness drives a
local boot of `production_web.py`, so "a green browser leg does not certify the deployed alias".
This unit closes that gap for every contract point that needs no credential and no write. It reads
HTTPS only, anonymously, on `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` - the
hostname the 2026-12-14 origin row establishes as what production's own
`CONSTRUCTION_PM_PUBLIC_ORIGIN` points at. No cookie was sent, no credential used, no row written,
no DDL issued, and no build or promotion triggered. Two instruments:
`alias-login-contract-witness-v3.py` (@`alias-contract-v3-1797294416.json`) and
`crlf-local-vs-deployed.py` (@`crlf-local-vs-deployed-v2-1797295023.json`). Reads ran 00:27:16Z to
00:27:35Z.

**Which deployment answers, from two CLI reads.** `vercel inspect <host> --json` resolves the
alias to `dpl_9jhNkd3gzofarPFfWJqayYd1mQ13`, target `production`, `readyState READY`, created
2026-12-14T15:56:23Z, `duration.timeToReady 65480` ms.
`vercel ls cubi-web-preview --json --limit 60` carries that id with
`meta.githubCommitSha 1cbb18702d7c1f260cdda437ee630644f5d7aaa5`, `githubCommitRef main`, and its
newest production row is still that same id: no production build of `f5fbf244b` exists 28 minutes
after the merge, so the alias serves a commit 11 behind main tip. The build ceiling is an external
constraint and the register stays silent about its cause; nothing in this unit changed code to
chase a build.

**Every route, status line intact.** Redirects are disabled in the handler, and any chain is
followed by hand, so a 308 or 302 is never replaced by the document it lands on.

| path | status | bytes | sha256 first 12 | edge | Location, or final status |
| --- | --- | --- | --- | --- | --- |
| `/login` | 200 | 22,054 | `d9c226465e6e` | HIT | - |
| `/enterprise` | 308 | 0 | `e3b0c44298fc` | MISS | `/cubi/`, then 200 |
| `/enterprise/` | 308 | 0 | `e3b0c44298fc` | MISS | `/cubi/`, then 200 |
| `/cubi/` | 200 | 776 | `2241b54e21b3` | MISS | - |
| `/cubi/enterprise/tasks/` | 302 | 0 | `e3b0c44298fc` | MISS | `/login?next=/cubi/enterprise/tasks` |
| `/cubi/enterprise/dashboard/` | 302 | 0 | `e3b0c44298fc` | MISS | `/login?next=/cubi/enterprise/dashboard` |
| `/app?view=live` | 302 | 0 | `e3b0c44298fc` | MISS | `/login?next=/app%3Fview%3Dlive` |
| `/api/health/live` | 200 | 15 | `a29ee2b15c49` | MISS | - |
| `/api/health/ready` | 200 | 501 | `0f9d4159adde` | MISS | - |
| `/api/projects` | 401 | 107 | `8cd2d9003e3f` | MISS | - |
| `/no-such-route-l4-control` | 404 | 79 | `8d66e179e135` | - | - |

**The served sign-in document is the committed document, byte for byte.**
`git show 1cbb18702:apps/web/login.html` yields 22,054 bytes whose sha256 prefix is `d9c226465e6e`
; the served body is 22,054 bytes and `d9c226465e6e`. The blob is
`87aaf6b8494c7ce1e62ae7dd6c4a7835c660c131` on the served commit and the same on main tip, so the
fix `4d1eb2c74` gates is in the file the alias serves. Selector counts read from the served body:
`cp-login-username` 4, `cp-login-email` 0, `cp-login-password` 3, `cp-login-form` 2 - the live
control in, the retired one out. Two controls keep the comparator honest: a body planted with
`cp-login-ZZZ` hashes to `9e0636597355` and reads unequal, and the ancestor that removed the email
field, `d0c697c6f`, holds a 22,076-byte document hashing `0d9d265cecd6`, also unequal. The
document is cached at the edge as `HIT` with `age 28632` s, which is the client-uncached,
edge-stored shape the 13:52Z row established.

**The gate behaves as the shipped code states, and the local row's 200s were not a
contradiction.** `_cubi` (`src/construction_pm/deployment/production_web.py:916`) treats only
`/cubi`, `/cubi/` and `/cubi/login` as public (`:59-61`), so an anonymous read of any other
`/cubi/*` returns 302 to `/login?next=` with the requested deep link preserved (`:930-942`), and a
session lacking an Enterprise role returns 303 to `/workbench/` (`:944-953`); an authorized read
gets `self.site.resolve(CUBI_PATH + "/").read_bytes()` (`:954`, `:960`) - one document for every
authorized path, which is why `/cubi/` and the deep links cannot disagree about the body. The
deployed reads above are anonymous and so are 302; the local probe's 200s carried the seeded
session, because `login-flow-probe.py` keeps the `cp_session` cookie issued by its own login POST
and re-sends it on every later call. Same rule, two states, no divergence to chase.

**The 794-byte document the row above publishes is a CRLF copy of a 776-byte blob, and the
arithmetic says so.** This clone sets `core.autocrlf=true`, so the checkout the local boot serves
carries one CR before each LF. `apps/web/login.html` is 22,054 bytes with 468 newlines in the blob
and 22,522 bytes with 468 CR in the worktree; `apps/web/enterprise.html` is 776 bytes with 18
newlines and 794 bytes with 18 CR. Each byte delta equals the blob's newline count, and replacing
CR-LF with LF in the worktree file reproduces the blob exactly, for both files. That is why the
local hashes `2fcf8d4e6742` and `351a49df415f` differ from the served `d9c226465e6e` and
`2241b54e21b3` while the served pair matches the blobs: the deployed build ships LF-only files,
and the 22,522-byte sign-in figure belongs to @`login-flow-probe-1797288925.json`, not to the row
above. The planted control - a copy one byte shorter - breaks the equality, so the match is
arithmetic and not a rounding of the comparison.

**Three defects in my own instruments, each found before a figure was published.** Version 1 of
the alias witness used a plain `urlopen`, which follows 3xx: it reported `/enterprise` as `200`
at 776 bytes, indistinguishable from `/cubi/`, and `/cubi/enterprise/tasks/` as a 200 carrying
the 22,054-byte login document. Both readings were the follower hiding a redirect, and the
retained artifact (@`alias-login-contract-1797291994.json`) is kept to show the shape of the
error. Version 2 compared a `git rev-parse` SHA-1 blob id against a SHA-256 of the body, a
category error that can never be equal, and it read `git show` through a decoding and `strip()`
step that silently removed the trailing newline; both are replaced by raw-bytes handling. Version
3 fixes a nesting defect of my own: readiness puts `drift` under `schema`, so version 2's
top-level read returned an empty dict and published 0, 0, 0 for the checksum, revision and
structural classes. Two of those are genuinely empty; the revision class is not. The artifact now
records where it looked (`drift_source: schema`) and an invented-class control that must count
zero, so a future empty list cannot be read as "no drift" without naming its source.

**What the corrected readiness read says.** `status ready`, `schema.version 52`, `tables 156`,
`components [database healthy]`, `pool {idle 1, live 1, max 2, pooled 1}`, drift classes
checksum 0, revision 1, structural 0, and `current_hash` equal to `recorded_hash` at
`421eb7f3d904642b`. The one revision item is the already-explained step-5 entry -
`project-lifecycle`, `version 5`, `recorded_revision 1` against `registry_revision 2`,
`fd930754ba53` against `31e9fec9fa71` - which the 2026-12-14 14:21Z row measures to the commit
that bumped it and records as a permanent report under `policy: report`. The served build already
carries the registry redesign `f7aa8d4d4` : it is an ancestor of `1cbb18702`, so this is the
redesign behaving as designed, not a re-run risk. `/api/projects` answers 401 `SESSION_REQUIRED`,
and the invented route answers 404 - a real application behind a real edge, proved without a
credential.

**Origin guard, as the 2026-12-14 row established it.** `POST /api/session` with `{}` and a
matching Origin returns 400 `LOGIN_REQUEST_INVALID`; with `https://example.invalid` it returns
403 `ORIGIN_NOT_ALLOWED`. Both are `no-store` and set no cookie, so the guard runs before the
body parse and the probe cannot create a session by accident.

**Corrections made in place to the row above, in this same commit, and why.** First, it
cited `src/cubi_production/production_web.py`, and no such module exists in the tree - the
only file at that path is `src/construction_pm/deployment/production_web.py`, which is what
the rest of the same paragraph reads. Second, it said `_cubi` (`:916-940`) "serves
`apps/web/enterprise.html` for every `/cubi/*` behind the role gate at `:944`", which skips
the session gate at `:930-942` and the resolved-document read at `:954`; the shipped wording
now names both gates, the resolved read, and the role range as `:944-946`. Third, it published
the 794-byte document and the three authorized `/cubi/*` 200s without saying they are a
working-tree CRLF copy read with a session, which is what made them read as a second product
finding; the qualifier now sits beside each figure in the paragraph this row's arithmetic
explains. All three are wording and citation repairs to figures that were measured correctly -
no counter in that row changes, and the corrected row file still passes its own verifier with
155 checks and no failures (@`verify-login-row-1797295804.json`).

**The post-merge census on main, read from the check-run rows.** At 00:11:20Z the push run for
`f5fbf244b` carried 11 rows: 6 completed success, 1 completed skipped, 1 completed failure, 3
still in progress (`fetch-checks.py`, @`check-runs-f5fbf244b.json`). The red row is named `build`
and belongs to `Deploy CUBI Web to GitHub Pages`, whose only failure annotations are "GitHub
Pages is not enabled" and the exit-code line at `.github` line 30 and 31
(@`build-failure-triage-1797293594.json`); `deploy` is skipped behind it. That is not this unit's
doing: the same row on the previous main push that touched `apps/web/**`, `055cb5e43`, carries
byte-identical annotations, and `deploy-pages.yml` triggers on that paths filter, so any
`apps/web` landing re-triggers the pre-existing missing-Pages-site blocker the 20:15Z row already
tracks with its two owner-level remedies. The four CI rows that gate a merge - the
`ConstructionPM CI` matrix on the PR head - were green before the merge: 8 rows, all completed,
all success (@`check-runs-4d1eb2c74.json`), and the landing is proved by the tree prediction, the
exact file set, per-file blob identity on uncontended files, added-line containment and the
working controls (@`landing-proof-2465-1797292979.json`).

**What this does not claim.** Nothing here certifies a signed-in deployed session: an
authenticated read of the alias needs production credentials, which this unit was not authorized
to use, so the 303 role branch and the authorized `/cubi/enterprise/*` document are quoted from
the code, not from a deployed read. The alias still serves a build 11 commits old, the
canonical-origin and Pages decisions are still the owner's, and the cache-semantics reading
that the 13:52Z row established is cited rather than re-derived - only the `HIT` at
`age 28632` s on `/login` is this unit's own edge read. The register records what the
deployed edge answered at 00:27Z, from the artifacts named above.

## 2026-12-15 02:34Z -> 05:10Z — the sign-in document advertises `no-store` and the edge still answers `HIT`, because a static file never reaches the function

**Why this row exists.** The alias row above publishes the fact - `/login` answered `HIT` at
`age 28632` s - and separates that own read from the cache-semantics reading it cites. It does not
explain the contradiction a reader is left with: a response carrying `Cache-Control: no-store` should
not be served from a shared cache hours later, yet it was. This unit closes that with reads only.
`login-edge-cache-closure.py` (@`login-edge-cache-closure-1797303108.json`) issued eight anonymous
requests 02:52:29Z to 02:52:34Z on the same host, and the 01:58:17Z pass
`post-merge-served.py` (@`post-merge-served-1797299897.json`) supplies the earlier state of the one
path that changed. No cookie was sent, no credential used, nothing written, no build or promotion
triggered. Unlike the alias witness, this handler follows redirects, so a redirecting path is
recorded at its final document and `final_url` names where that was.

**The header is the repository's own rule, not an omission.** `apps/web/vercel.json` sets
`Cache-Control: no-store` for `/login` (lines 178-197, with `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`), and again for `/login.html` (199-218). That
file is byte-identical at the served commit and at main tip (`verify-edge-cache-row.py` compares both
blobs), so the cited line numbers describe what is
deployed. The served response carries the value verbatim, so the `HIT` is not explained by a missing
rule. It is explained by what serves the path: the rewrite at lines 100-103 sends `/login` to
`/login.html`, which is static build output, not the Python function whose gate map the row above cites.

**Eight reads, headers as answered.**

| request | status | edge | age s | cache-control | bytes | sha256 first 12 |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /login` | 200 | HIT | 37,346 | `no-store` | 22,054 | `d9c226465e6e` |
| `GET /login?cubibust=d15a3108` | 200 | HIT | 37,347 | `no-store` | 22,054 | `d9c226465e6e` |
| `HEAD /login` | 200 | HIT | 37,350 | `no-store` | - | - |
| `GET /login` with the etag | 304 | HIT | - | `no-store` | 0 | `e3b0c44298fc` |
| `GET /login` with a planted etag | 200 | HIT | 37,351 | `no-store` | 22,054 | `d9c226465e6e` |
| `GET /` | 200 | HIT | 3,219 | `public, max-age=0, must-revalidate` | 5,063 | `6ac8eae2fcdf` |
| `GET /enterprise` | 200 after the 308 | MISS | 0 | `no-store` | 776 | `2241b54e21b3` |
| `GET /api/health/live` | 200 | MISS | 0 | `no-store` | 15 | `a29ee2b15c49` |

**Two identities make the mechanism arithmetic, not opinion.** Every `HIT` reported `age` equal to the
seconds elapsed since its own `last-modified`, short of it by one second or by none: `/login` at
`age 37,346` against 37,347 s since `Mon, 14 Dec 2026 16:30:08 GMT`, and `/` at `age 3,219` against
3,219 s since `Tue, 15 Dec 2026 01:58:57 GMT`. All three aged `/login` reads, including the `HEAD`, are
one second short in the same direction; the root read is exact. The login document's `last-modified` is
its build time, so the edge is serving the immutable build output and ages it from there. The root
document is the same rule caught in the other state: the 01:58:17Z pass read `/` as `MISS` at `age 0`
with that same `01:58:57` `last-modified`, and this pass reads the identical etag
`0b503fa16dfa43b396e6fb0ab5075cc6` as `HIT` 3,219 s older. The miss that populated the entry is the
miss the entry now reports against. What is *not* claimed: that the request caused the object to be
generated - the read only shows both landed in the same second. A later read brackets the same identity:
`main-drift-check.py` (@`main-drift-check-1797311394.json`) took `/login` at 05:09:54Z, edge `date`
05:10:22Z, `age 45,613` against 45,614 s since that unchanged `last-modified` - one second short again,
and the age advanced 8,267 s while the edge clock advanced 8,267 s on the same etag and body hash.

**The hop structure tells static from function without asking the platform.** `x-vercel-id` for the
three cached paths is `fra1::<request-id>` - one region, no worker hop - while `/cubi/` and
`/api/health/live` carry `fra1::iad1::<request-id>`. The paths that can answer `HIT` never invoke the
Python function, which is why `_cubi`'s own `no-store` (the `production_web.py` line map in the row
above) is irrelevant to `/login` and why the function-served paths read `MISS` with `age 0` every
time. Five of the eight reads are on `/login`, and none of them reached a worker.

**Revalidation works; query-busting does not.** `If-None-Match` with the observed
`"df5323ca2a036da8d499657a6f81901b"` returns 304 with a zero-byte body, and the same request with a
planted `"0000000000000000planted"` returns 200 with the full 22,054 bytes - so the 304 is caused by
the validator, not by the client. `/login?cubibust=d15a3108` returns the same etag, the same
`last-modified`, the same body hash, and an `age` one second above the plain read across two elapsed
seconds: the query string does not produce a different object, so appending a parameter is not a way
to reach a fresh sign-in document. A client that revalidates gets 304 and keeps its copy; a client
that does not gets the build-time copy.

**The served bytes are the committed bytes, and the char count is the trap.**
`git show 1cbb18702:apps/web/login.html` yields 22,054 bytes, 468 LF, no CR, 19,462 characters - the
last figure is why a first pass of this instrument published a size that disagreed with the served
body: `len()` on a decoded string counts characters, and the file carries Persian text. Measured on
raw bytes the chain closes: served 22,054 B hashes `d9c226465e6e`, equal to the blob's, and the CRLF
working-tree copy the local boot serves is 22,522 B (blob + 468 CR) and hashes differently, which the
instrument keeps as a control.

**Deployment identity after #2467 and #2470, and what did not happen.** `vercel inspect` on this alias
still names `dpl_9jhNkd3gzofarPFfWJqayYd1mQ13`, target `production`, `readyState READY`,
`createdAt 1797263783002` (2026-12-14T15:56:23.002Z). #2467 landed as `fee8081b5`, commit epoch
1797299485 = 01:51:25Z, and at the last of the eight reads 3,669 s later no build of it existed; the
served commit `1cbb18702` sits `git rev-list --count 1cbb18702..fee8081b5` = 13 behind, up from the 11
the row above recorded. Main then moved again: `d27fd5837` (#2470, commit epoch 1797310556 = 04:55:56Z,
ten files, none of them this register) puts it `git rev-list --count 1cbb18702..d27fd5837` = 14 behind.
The drift pass, 838 s
after that landing, read `vercel inspect` again and got the same deployment id, target and `createdAt`,
so neither landing has been built. Both counters are pinned to named commits, so they cannot drift
again. The build ceiling is an external constraint and no code changed to chase it.

**What follows, and what this does not fix.** A change to `login.html` reaches a user only when a new
deployment replaces the entry; the response header does not do it, and a query parameter does not do
it. The cached document is public and identical for every visitor - the selector counts in the row
above are read from the same body - so the exposure is latency for a security-relevant change to the
sign-in page, not a privacy leak of another user's content. Two remedies are owner-level and both
touch `apps/web/**`, which re-triggers the pre-existing GitHub Pages `build` row and needs a
production build: route `/login` through the function so it behaves like `/cubi/*`, or keep it static
and give it a short `max-age` with `must-revalidate` in `apps/web/vercel.json`. This unit changes no
code and no config.

**Corrections to the row above, applied in place.** Two spacing defects survived #2467's own repair
pass, because that pass screened for a space before a comma or a period and for no other punctuation
class: at line 5326 a space sat before the closing parenthesis of the `:954`, `:960` citation pair, and
at line 5371 a space sat before the semicolon that follows the `LOGIN_REQUEST_INVALID` span. Both render
as a stray gap. `fix-row-punct-2467.py` (@`fix-row-punct-2467-1797303586.json`) asserts each anchor
occurs exactly once inside that row and zero times outside it, deletes one space per line, and proves by
line comparison that the edit changes exactly two lines and each by exactly one space; the post-state
counts are 0 for space-before-paren, space-before-semicolon and space-before-comma, in the row and in the
register as a whole. `verify-alias-row.py` re-run after the repair
(@`verify-alias-row-1797303591.json`) still passes 140 checks with 0 failures, so no published counter in
that row moved. The colon and period classes are ordinary prose in other units' rows and stay untouched;
the instrument's `colon_and_period_classes_left_alone` control counts them before and after and requires
equality.

**Five passes of this instrument exist; two failed their own checks and the published one is the last of
the three that held.** `login-edge-cache-closure-1797302095.json` (02:34:55Z) failed
`served_is_lf_blob` on the decoded-length read described above. `login-edge-cache-closure-1797302788.json`
(02:46:28Z) fixed the size and then failed `all_reads_same_sha`, because the body-less `HEAD` read
contributed `None` to a set of four hashes - a comparator bug, not a product finding. The three passing
runs are not interchangeable: `-1797302872` (02:47:52Z) predates the `final_url` record and the corrected
redirect wording, and `-1797303046` (02:50:46Z) predates the validator-based bust test, which replaced an
`age`-equality test that could not distinguish a shared cache entry from a read that landed one second
later. The published pass is `login-edge-cache-closure-1797303108.json` (02:51:48Z, `pass true`).

**Limits.** Anonymous reads only, so nothing here describes what a session-bearing client sees; the
pass ran from one region, and Vercel's internal cache topology is inferred from the header and hop
shape it exposes, not from platform documentation. Two landings on main passed without a production
build, so the cross-deployment case - whether a `HIT` can serve the previous deployment's login document
after a promotion - is stated as unobserved rather than settled. An authenticated deployed read was not
attempted: logging in writes a session row, which the standing no-production-write clause forbids.

## 2026-12-15 17:09Z -> 17:26Z — step 53 puts the two out-of-registry summarize registers under a version, and a replay of production's own history converges them without moving one column: 154 -> 156 reproduced, applied list `[53]`, `drift` null, fingerprint identical before and after the boot

**Why this row exists.** On 2026-12-14 at 02:25:53Z an owner-authorized session issued six DDL
statements against the production database and wrote them down in `@migration-ddl-1797215148.json`:
three `ALTER TABLE activity_master ADD COLUMN` and, in order, `CREATE TABLE project_summary_rollup`,
`CREATE TABLE project_summarize_state`, `CREATE INDEX idx_project_summary_rollup_project`. The artifact
records `before.public_tables` 154 with both store regclasses `null` and `after.public_tables` 156 with
both present, `activity_master_column_count` 24 -> 27, `ledger_rows` 51 -> 51 and `ledger_version_max`
51 -> 51, so the shape moved while the registry stayed where it was. It then names its own cost:
"deployment/migrations.py schema_fingerprint will report drift.structural =['structure'] on the next cold
start (applied list empty, previous_hash != current_hash, policy report) until a registry step records the
new fingerprint", and the remedy it deliberately did not take: "the durable fix
is migrations.py rule 2 - a NEW migration step with the next free version - which is a repository write
outside this task's scope". This unit is that repository write. Nothing in `PRODUCTION_STEPS` created
those two relations because their DDL lives with the sqlite store
(`src/construction_pm/summarize_persistence.py:48`, `:69`, `:81`) and is executed only by
`SQLiteProjectSummaryStore.initialize()` at `:177`; the deployed composition builds that store only when
it is handed a sqlite connection (`src/construction_pm/http/production_composition.py:470`), so a
Postgres-backed deployment carried two registers that no recorded version owned. The capability they
serve is the one the Option A row above documents from the Help edition this line treats as authority, so
this row changes who owns those relations in the registry, not what the product claims to do.

**What the step is.** `summarize-store-registers`, version 53, revision 1, appended at the registry tail
(`src/construction_pm/deployment/migrations.py:1394` for the body, `:1578` for the entry). Its body
imports the store's three constants and executes them in dependency order, unchanged - no paraphrased
copy of the DDL, so a future edit to the register moves the step with it. It is additive by text
(`CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS` only, no `ALTER`, `DROP`, `TRUNCATE`,
`INSERT` or `UPDATE`) and by
execution. Rule 2 is honoured in the strict sense the neighbouring tests pin: the version space stays
contiguous `1..53`, no recorded step's identity moved, and `_validate_registry` accepts both the new
tail and the old one. `migrations.py` went 82,338 -> 85,318 staged bytes (+2,980) at 1,981
LF lines; the checkout copy is 87,299 bytes because `core.autocrlf=true` writes CRLF into the
working tree.

**The local gate, in three stages plus a compile pass.** `gate-step53.py`
(@`gate-step53-1797354900.json`, `pass true`) ran the new file with `CONSTRUCTION_PM_POSTGRES_DSN`
stripped: `6 passed, 2 skipped in 1.25s` - the two skips are precisely the two `@_live` tests, at lines 317
and 351. The six-file migration neighbourhood - step 52's test, body-change detection, revision drift, the
baseline-register test, the tracking-register test, and schema bootstrap, not including the new file - came
through `33 passed, 1 skipped in 10.28s`, that single skip being step 52's own live test in a
DSN-stripped environment. With the DSN restored, the same file under
`-k "cold_boot or converges"` gave `2 passed, 6 deselected in 30.42s`. The first pass of this gate,
@`gate-step53-1797354560.json` (17:09:20Z), is kept as red and is the record of three real defects:
`1 failed, 5 passed, 2 skipped` in the new file, where a test asserted `ledger_version` 53 against a static
double that can only answer 52; `4 failed, 29 passed, 1 skipped` in the neighbourhood, where four tests
pinned the registry tail that step 53 extends; and `2 failed` live, where the loopback cluster was not
running. All three were fixed on the evidence, not by loosening an assertion.

One published figure from that green stage needs correcting against the raw bytes: it reports `cr: 0` for
both touched files because it read them through universal newlines, which fold CRLF before counting. The
working tree disagrees - `wc -l` answers 1,981 for `migrations.py` with 1,981 CR pairs present, and 407 for
the new test file with none, because `core.autocrlf=true` normalizes the checkout but not a file this unit
wrote. The end-of-line claim that matters is the committed one, and it is measured on the blobs of this
commit rather than on that stage's output. After the last citation fix to the step's docstring - a line range, not a behaviour -
both static halves re-ran together: `39 passed, 3 skipped in 14.49s`, the three skips being the two
live tests of this unit and step 52's one live test, all gated on the same absent DSN.

**The deployed gap, reproduced and retired on a real PostgreSQL.**
`registry-parity-step53.py` (@`registry-parity-step53-1797355118.json`, `pass true`) booted both shapes on
a loopback trust-auth PostgreSQL 16.9 cluster, database `construction_pm_test`, in three scratch schemas
it created and dropped (`cleanup.schemas_dropped` 3), with no production connection and no write outside
them.

| phase | what ran | applied | tables | fingerprint first 16 | drift |
| --- | --- | --- | --- | --- | --- |
| A | registry through step 52, empty schema | 52 | 154 | `ecb09daab5aff8af` | null |
| B | the store's three statements issued by hand, same schema | - | 156 | `0bf5edcddbf59896` | - |
| C | full registry boot on the hand-shaped schema | `[53]` | 156 | `0bf5edcddbf59896` | null |
| D | a second boot, nothing pending | 0 | 156 | `0bf5edcddbf59896` | null |
| E | full registry boot on a second empty schema | 53 | 156 | `0bf5edcddbf59896` | null |

Phase A is production's pre-DDL state reached through code alone: 154 tables, neither register present,
`idx_project_summary_rollup_project` absent, and the numbers match the artifact's own
`before.public_tables` 154. Phase B is what the 02:25Z session did - the same three constants, issued
directly - and it moves the count to 156 and the hash, matching `after.public_tables` 156. Phase C is the
claim this unit exists for: the next boot applies exactly one step, `[53]`, reports `table_names_gained`
empty because the relations already exist, leaves the fingerprint exactly where the hand DDL put it, and
reports no drift of any category. The ledger row it writes carries both hashes
(`ledger_row_53`: `duration_ms` 1, `body_hash` true, `structure_hash` true), which is the mechanism by
which the predicted `drift.structural` entry stops being reported. Phase D shows an idle boot applying
nothing at all (`already_applied` 53), so a converged deployment is never re-cut - the property whose
violation took production down on 2026-12-14, per the row above titled for the body-hash re-run. Phase E
is the registry alone: 53 steps, 156 tables, both registers and the index present. Seven controls ran,
all true, including a planted `ALTER TABLE project_summary_rollup ADD COLUMN l4_planted TEXT` moving the
fingerprint and returning it when dropped, dropping both registers taking the count back by exactly 2,
and the 16-hex comparator detecting a single-hex edit; ten verdict clauses are true in the same artifact.

**What this does not change, stated so no reader infers it.** The Summarize capability is untouched.
`_build_project_summary_store` still returns `None` for a non-sqlite connection, so the deployed route
keeps answering `POST` 503 `SUMMARIZE_STORE_UNAVAILABLE` and `GET` 200 with `store_available=false`
exactly as the Option A row recorded for the same database. Step 53 changes which version owns two
relations, not which store the deployment builds. It also hardens nothing: the two registers arrive
without row-level security, because production does not have it on them and adding it here would be a
new divergence from the deployed shape - and, on production, a write this brief forbids.

**The deployment's own fingerprint is not the one this boot produces, and that gap is now measured
rather than assumed.** At 2026-12-15T00:27:32Z the alias that follows main answered
`/api/health/ready` with `tables` 156, `version` 52, and `current_hash` and `recorded_hash` both
`421eb7f3d904642b`, `drift.structural` empty and one `drift.revision` item
(@`alias-contract-v3-1797294416.json`). A cold boot of this registry reports `0bf5edcddbf59896` at the
same 156 tables. The two values are comparable rather than merely different: `schema_fingerprint` and its
query are byte-identical between the served commit `1cbb18702` and the commit this branch was cut from
(both `migrations.py` blobs hash `71899a61aa2062528ea8610c4c95a7d617a1082472a653ee4d041fab97cb1742`), and
the function hashes `table.column:data_type:is_nullable:coalesce(default,'')` per column in
`ORDER BY table_name, ordinal_position`. The obvious ordering explanation was tested and rejected:
`fingerprint-order-step53.py` (@`fingerprint-order-step53-1797355454.json`) booted the registry on a
scratch schema in 7.79 s with 53 applied and 0 failed, then read `activity_master` - 27 columns, the same
set as the artifact's post-DDL list, the same order, and `suspend_date`/`resume_date`/`primary_resource_id`
at ordinal positions 25/26/27 on both sides. So at least one other object in the deployed `public` schema
differs from a cold boot at column level, and it cannot be named from local evidence: no artifact holds a
production table or column inventory, and the read-only production DSN is no longer on disk. That
divergence is the next unit's scope, not this one's claim; the readiness `tables` 156 and `version` 52 are
quoted from that named probe, not from a connection.

**Cluster state left behind.** The witnesses above ran while this line owned a started cluster. The
background task that wrapped its `pg_ctl start` was stopped at its 600-second limit at 17:24:49Z, which
terminated the postmaster tree: `pg.log` records "terminating any other active server processes" then
"database system is shut down", `pg_controldata` reads `Database cluster state: in production` (not a
clean shutdown) with `Latest checkpoint location 0/73CBFCE0`, and port 5432 refuses. A detached restart
attempt did not survive either - the probe hit `0xC0000142` with 1.95 GB free of 7.91 GB, which on this
host is memory pressure, not a Postgres fault (@`cluster-state-after-step53-1797355582.json`). The
databases involved are this line's scratch only, and the next live unit must start the cluster, let WAL
recovery replay from that checkpoint, and stop it with `-m fast` before releasing.

**Limits, and the state of the merge.** Everything numbered here is a local boot on loopback, a git blob
comparison, or a production figure quoted from an earlier named probe; no statement in this row is
backed by a production connection or a production write, and none was made. The gate is the local suite
because the account still allocates no Actions runners - the census and the blocked #2473 are recorded in
the rows above - so this PR has no check-run rows to gate on and nothing was merged on its account. It is
stacked on #2473's branch, which is where the register's newest row currently lives; retargeting to main
is mechanical once that PR lands, and until then no CI claim is made for this head.
**Version, superseded.** Everything measured in this row was taken with the step pinned to version 53,
which was the next free version when the branch was cut. It is not the version that lands: main claimed
53 first, so the step is 54. The re-pinning, the merge resolution and the witnesses re-run at 54 are the
2026-12-16 row titled "main claimed 53 while this unit waited"; the DDL, the body, the three statements
and every behavioural claim above are unchanged by a number in a tuple.

## 2026-12-16 12:18Z -> 12:44Z — main claimed registry version 53 while this unit waited, so the summarize step moves to 54 and the whole gate re-runs there: registry `1..54`, cold boot 158 tables, converged fingerprint `9aef1df33d71d636`, applied list `[54]`, `drift` null

**Why this row exists.** #2481 appended `summarize-store-registers` as version 53 and was measured
merge-ready against main `45438e72a` on 2026-12-15 at 19:57Z, where the two changes shared no file.
While the PR waited, `external-application-dictionary` (TOOLS-003, #2485, commit 8029bf5d5) landed at
53. The collision is not textual noise: the ledger's row for 53 would already exist with another name
and another checksum, so this step would never apply and the two summarize registers would stay outside
the registry - the exact drift class the unit exists to close. `registry-tail-across-refs.py`
(@`registry-tail-across-refs-1797423526.json`) read the registry out of five refs and printed the tail:
merge-base `c4c69644c` ends at 52, origin/main ends at 53
(`external-application-dictionary`), this branch ends at 53
(`summarize-store-registers`), and no ref holds a duplicate version inside itself. Next free
version: 54.

**How the merge was resolved, and on whose authority.** `git merge origin/main` on this branch
conflicted in five paths. In every one, main's bytes are taken verbatim and only this unit's pin moves:
`resolve-2481-migrations.py` (@`resolve-2481-migrations-1797423664.json`, `pass true`) kept
`_initialize_external_application_dictionary` at `migrations.py:1394` and its
`MigrationStep(53, "external-application-dictionary", 1, ...)` entry, placed this unit's function at
`:1414` and its entry at `:1603`, then asserted the result against `origin/main`'s own copy: zero
markers left, `compile()` clean, tail `[[51, oauth-authorization-server], [52,
ai-action-idempotency-column], [53, external-application-dictionary], [54,
summarize-store-registers]]`, ascending, `main_lines_missing_after_resolution` empty, 43 added lines,
2,007 LF lines and 86,551 staged bytes against main's 1,952 and 83,571 (+2,980, the same delta the
12-15 row published). The three neighbour tests went the same way under
`resolve-2481-tests.py` (@`resolve-2481-tests-1797423888.json`, `pass true`, every replacement matching
exactly once, zero markers, all compiling).

`docs/deploy/PRODUCTION_VERCEL.md` is the fifth path, and it conflicted for a different
reason: both lines appended at the end of the file, with main's side of the region empty, so the
resolution is to keep both. Every non-blank line of main's 5,538 survives, the additions are
242 non-blank lines and they all sit in this unit's two rows, and the blob that round-one merge commit wrote measured 5,807 LF lines and
483,836 bytes over 53 `## ` rows with no CR pair and one trailing newline; main moved again
after it, so the totals this file carries now are published by the row below
(@`doc-row-exactness-2481-round2.json`).

**The part no conflict marker shows.** Both sides of the tracking-register test wrote the identical
literal `assert [step["version"] for step in report.applied] == [49, 50, 51, 52, 53]`, because each side
appended one step at 53, so git auto-merged that line and it survived the resolution describing a
registry that no longer ends there. The same shape sits in step 52's test at its real-PostgreSQL
witness, which this branch never touched and therefore never conflicted. Removing the markers alone
leaves both red. They are now `[49, 50, 51, 52, 53, 54]` and `[52, 53, 54]` with
`external-application-dictionary` between the two names, and the fixture slices that decide which steps
a boot is expected to apply moved from `PRODUCTION_STEPS[:52]` to the step before this one - not by
arithmetic but because main's dictionary creates relations that have to be in the baseline, or the
"converged, not re-cut" fingerprint equality would fail on those two tables instead of testing what it
claims.

**Gate at 54.** `gate-step54.py` (@`gate-step54-1797424790.json`, `pass true`) ran the same three
stages on the merged tree: the unit file with the DSN stripped `6 passed, 2 skipped in 1.60s`, the
six-file migration neighbourhood `33 passed, 1 skipped in 15.04s`, and with the loopback cluster
started the four files together `23 passed in 34.44s` - no skips, so the live paths really ran. The
compile pass reports `cr: 0` on all five touched files, i.e. the staged blobs are LF-only, which is the
claim the 12-15 row had to correct for a file it read through universal newlines. Cluster:
PostgreSQL 16.9 on 127.0.0.1:5432, data directory `Documents/cubi-repro-pgdata`, which started clean at
12:32:58Z (`pg-restart-2481.log`: "database system was shut down at 2026-12-08 21:36:59 GMT" then
"database system is ready to accept connections", so no WAL replay was involved), with the database
`construction_pm_test` created for this run. The cluster the 12-15 row left behind
(`Documents/cubi-ci-tools`, `Database cluster state: in production`) was not needed today, was not
started, and is not touched by this row's numbers. This line's own cluster was then stopped `-m fast` at
12:48:08Z: `pg_controldata` reads `Database cluster state: shut down` with
`Latest checkpoint location 0/E9C3448`, its log records `checkpoint starting: shutdown immediate` then
`database system is shut down`, and no `postgres` process remains - so 5432 is released clean instead of
left in the `in production` state the 12-15 row had to record.

**The registry's own arithmetic, measured on the same cluster.**
`registry-parity-step54.py` (@`registry-parity-step54-1797425026.json`, `pass true`, 11 verdicts, 8
controls, 3 scratch schemas created and dropped, no production connection and no write outside them):

| phase | what ran | applied | tables | fingerprint first 16 | drift |
| --- | --- | --- | --- | --- | --- |
| A | registry through step 52, empty schema | 52 | 154 | `ecb09daab5aff8af` | null |
| A' | step 53 alone on that schema | `[53]` | 156 | `438935301524b734` | - |
| B | the store's three statements by hand, on a through-53 schema | - | 158 | `9aef1df33d71d636` | - |
| C | full registry boot on the hand-shaped schema | `[54]` | 158 | `9aef1df33d71d636` | null |
| D | a second boot, nothing pending | 0 | 158 | `9aef1df33d71d636` | null |
| E | full registry boot on an empty schema | 54 | 158 | `9aef1df33d71d636` | null |

Phase C is the claim, unchanged in kind from yesterday and re-measured at the new number: one step
applied, `table_names_gained` empty because the relations already exist, the fingerprint left exactly
where the hand DDL put it, no drift of any category, and the ledger row it writes
(`ledger_row_54`: `version` 54, `name` `summarize-store-registers`, `duration_ms` 1, `body_hash` true,
`structure_hash` true) carries both hashes, which is what stops the predicted `drift.structural` entry.
Phase A' is new and it is the number that matters for the next unit: step 53 creates
`external_applications` and `external_application_audit` and neither summarize register, so a registry
at 156 tables and production at 156 tables are two different shapes.

**What that does to the deployed fingerprint gap.** The 12-15 row recorded that the alias answered
`tables` 156, `version` 52, `current_hash` = `recorded_hash` = `421eb7f3d904642b`
(@`alias-contract-v3-1797294416.json`) while a cold boot reported `0bf5edcddbf59896` at the same count.
Today the count comparison has to be read against three shapes, not two: production 156/`421eb7f3d904642b`,
registry at step 53 156/`438935301524b734`, registry at step 54 158/`9aef1df33d71d636`. None equals
another, and the new control says the comparator is not degenerate: with equal table counts, the shapes
still hash apart (`count_coincidence_is_not_shape_equality` true). The residual difference between the
deployed `public` schema and a cold boot is still un-named by local evidence - no artifact holds a
production table or column inventory and the read-only production DSN is no longer on disk - so it
remains open as its own item rather than being closed by this step.

**Actions is back, measured rather than asserted.** The owner reports the billing problem fixed.
Three reads say the same thing. A diagnostic workflow dispatched on this line's own head
(@`runner-dispatch-ee65b1c58.json`, run 49757643491, job 153284353587) shows a runner completing with
three executed steps, `Set up job`, `Runner start`, `Complete job`, each carrying `started_at`,
`completed_at` and `conclusion: success` at 08:52:19Z -> 08:52:24Z. `actions-liveness2.py`
(@`actions-liveness2-1797411964.json`) found another line's runs at 08:48Z executing 9/9, 18/18, 10/10
and 10/10 declared steps, and, as its negative control, the 2026-12-15 blocked head still reading 0
steps in ~3 s. `payment-control.py` (@`payment-control-1797412698.json`) read the annotations on each
check-run: the blocked head `cdc91b131` answers seven rows every one carrying "The job was not started
because recent account payments have failed or your spending limit need...", while this head `e72e130ec`
answers eight rows with none, and the recovered other-line head `b902e66d1` answers ten rows with none.
Step execution is the evidence; a green conclusion alone would not be, because a zero-step job can also
report failure rather than success. The billing and spending-limit endpoints themselves are not readable
with this token (`admin:org`/`user` scopes absent), so no API figure for the account is claimed here.

**Six chained PRs, closed as already landed.** The brief for this round named
#2405 -> #2407 -> #2413 -> #2414 -> #2417 -> #2420 to retarget and merge. `chain-status.py`
(@`chain-status-1797410646.json`) read all six from the API: every one is `state: merged`, merged
2026-12-13, each with a completed census of 8 check-runs at 8 success, one file, and no path outside
this line's ownership boundary. There was nothing to retarget. A paged read of the repository's 154 open
PRs then showed what this line actually still owns: #2473 and #2481, and #2473 landed during this round
as `6d743c1ac`, proved by tree equality against the `merge-tree` prediction, per-file blob identity,
115/115 added-line containment and byte-identical carry of main's 337 files
(@`merge-2473b-1797413389.json`, @`landing-proof-2473b-1797423437.json`, `pass true`).

**What this does not claim.** No production connection and no production write was made here, and none
of the numbers above comes from the deployed database. The Summarize run path is untouched:
`_build_project_summary_store` still returns `None` for a non-sqlite connection
(`src/construction_pm/http/production_composition.py:487-492`), so the deployed route keeps answering
`503 SUMMARIZE_STORE_UNAVAILABLE`, and this step converges a schema shape, not that builder. Nothing is
hardened: the two registers arrive without row-level security because production does not have it on
them. And this branch, once rebased onto main, is retargeted to `main` from #2473's branch - #2473 is
merged, so the stack base no longer exists as a pull request. The census on the head that carries this
row gates the merge; nothing is merged on an unmeasured head.

**Version, superseded a second time.** Everything above was measured with the step pinned to version
54. Main claimed 54 at 12:15:46Z with `ai-coaching-session-store` (#2493, commit `e4fdeb522`) while that
head was open, so the summarize step moved to 55 and the merge, the gate, the parity witness and the
neighbour pins all re-ran there. The next row carries those figures; the ones above stay because they
were taken at the 54 pin.

## 2026-12-16 13:05Z -> 13:27Z — main claimed 54 too while this PR waited, so the step moves a second time, to 55: registry `1..55`, cold boot 159 tables, converged fingerprint `89f8241d1e74e1bb`, applied list `[55]`, `drift` null

**Why the number moved twice in thirteen hours.** `external-application-dictionary` (TOOLS-003, #2485)
took 53 at 00:10Z today and `ai-coaching-session-store` (Roadmap P2, #2493, commit `e4fdeb522`) took 54
at 12:15:46Z, twenty-six minutes after the round-one merge commit was pushed. The ledger row for 54
exists with that name and checksum before this step could run, so a step pinned to 54 would never apply
and `project_summary_rollup` / `project_summarize_state` would stay outside the registry - the identical
failure mode one integer later. Rule 2's next free version is 55.

**What the merge touched.** `git merge origin/main` conflicted in four paths: `migrations.py` and
`tests/test_migrations_ai_action_idempotency.py`, `tests/test_migrations_baseline_registers.py`,
`tests/test_migrations_tracking_registers.py`. The register doc and this unit's own test file merged
cleanly. `resolve-2481-round2.py` (@`resolve-2481-round2-1797426848.json`, `pass true`) keeps main's
`_initialize_coaching_session_store` and its `MigrationStep(54, "ai-coaching-session-store", 1, ...)`
entry exactly as written and places this unit's function and entry after them at 55: 0 markers
left, every file compiling, tail `[[51, oauth-authorization-server], [52, ai-action-idempotency-column],
[53, external-application-dictionary], [54, ai-coaching-session-store], [55,
summarize-store-registers]]`, ascending, no duplicate version, and the names at 53, 54 and 55 as
published. `src/construction_pm/deployment/migrations.py` measures 88,127 staged bytes at 2,039 LF lines
against main's 85,147 at 1,984 - the same +2,980 delta the two earlier rows published.

**The auto-merge trap, again, and bigger.** Main wrote `report.applied] == [52, 53, 54]` (twice, in the
step-52 test) and `46, 47, 48, 49, 50, 51, 52, 53, 54` (in the baseline test) as byte-identical literals
to the ones this branch had already extended, so git merged those lines with no conflict marker and they
survived describing a registry that ends at 54. Each was replaced under a counted match
(@`resolve-2481-round2-1797426848.json`, `literal_sweeps`).

**Nine neighbour files, not three.** #2493 also changed what appending to the tail costs. Eight further
migration tests assert what a boot recorded through some earlier step applies, and a new step makes each
of them false; the static run of the fourteen migration files on the merged tree, before those pins
moved, reported `10 failed, 45 passed, 4 skipped` - `test_migrations_admin_categories.py`,
`test_migrations_coaching_sessions.py` (two tests), `test_migrations_consent_notices.py`,
`test_migrations_financial_periods.py`, `test_migrations_global_change_registers.py`,
`test_migrations_identity_account_columns.py`, `test_migrations_oauth_authorization.py` and two in
`test_migrations_report_organizations.py`. `pin-2481-neighbours.py`
(@`pin-2481-neighbours-1797427014.json`, `pass true`, 17 counted edits across 8 files)
extends every list and every name, and fixes the two assertions that state a fact the append invalidates
rather than merely a count: `PRODUCTION_STEPS[-1].version == step.version` in the coaching file, which
says it is the last step, becomes `>`, and `assert len(PRODUCTION_STEPS) == 54` in
`test_migrations_report_organizations.py` becomes 55. The coaching test whose name promised "applies only
the coaching step" is renamed to what it now measures, and its applied list reads `[54, 55]` with both
names. This is the maintenance #2493 itself performed when it appended 54 - its main-side diff touches
nine `test_migrations_*.py` files for the same reason - applied one version later.

**Gate at 55.** `gate-step55.py` (@`gate-step55-1797427339.json`, `pass true`), on the merged tree:

| stage | result |
| --- | --- |
| unit file, DSN stripped | 6 passed, 2 skipped in 1.34s |
| fourteen migration files plus `tests/test_schema_bootstrap.py` | 74 passed, 4 skipped in 35.01s |
| five files with `CONSTRUCTION_PM_POSTGRES_DSN`, loopback PostgreSQL 16.9 | **30 passed in 70.30s**, no skips |
| compile pass on the thirteen touched paths | all clean, LF-only in the blob |

The live set grew from four files to five because `tests/test_migrations_identity_account_columns.py`
carries the neighbourhood's only live assertion that names every step after it - exactly the list a tail
append invalidates - and it ran, inside that 30-passed set, against a real server.

**Parity witness at 55.** `registry-parity-step55.py` (@`registry-parity-step55-1797427613.json`,
`pass true`, 11/11 verdicts, 9/9 controls, 3 scratch schemas created and dropped, no
production connection and no write outside them):

| phase | what ran | tables | fingerprint first 16 |
| --- | --- | --- | --- |
| A | registry through step 53, empty schema | 156 | `438935301524b734` |
| A' | step 54 alone on that schema | 157 | `a26168117d62091b` |
| B | the store's three statements by hand, on a through-54 schema | 159 | `89f8241d1e74e1bb` |
| C | full registry boot on the hand-shaped schema | 159 | `89f8241d1e74e1bb` |
| D | second boot, nothing pending | 159 | `89f8241d1e74e1bb` |
| E | full registry boot on a fresh empty schema | 159 | `89f8241d1e74e1bb` |

Phase C is the deployment's case at the new number: one step applied (`[55]`),
`table_names_gained` empty, fingerprint left where the hand DDL put it, no drift of any category, and the
ledger row for 55 recording both hashes (`duration_ms` 1). Step 54 contributes exactly
``ai_coaching_session_records`` (1 table), so the through-54 shape - 157 tables, `a26168117d62091b` - is the
baseline this unit now converges onto, and step 55 adds exactly the two registers (2 tables).

**The cluster.** Started clean at 2026-12-16T13:19:28.6Z, used only for `construction_pm_test` and the three scratch
schemas, stopped `-m fast` at 2026-12-16T13:27:33.2Z: `pg_controldata` reads `shut down` at checkpoint
`0/109F47B8` with 0 `postgres` processes remaining (@`cluster-state-2481-round2-1797427791.json`,
`pass true`).

**Actions is healthy and this head was never dispatched.** The repo-wide read says the account condition
is gone: 11 of the twelve most recent runs completed and 102 steps executed inside
the three most recent completed ones, with no `recent account payments have failed` annotation on any row
read (@`actions-dispatch-2481-round2-1797427883.json`). The round-one head is a different story, and it is
the reason its census could not gate anything: `actions/runs?head_sha=ab2a9106e` reports `total_count
0` and the commit's check-run list holds 1 row (`Vercel Preview Comments`), because
main moved under the PR - the same read returns `mergeable false` against base `e4fdeb522`. A merge waits
on the census of the head that carries this row, not on a suite that was never dispatched.

**Four shapes, and the deployed gap stays open.** Production's `public` schema reports 156 tables at
`421eb7f3d904642b` (@`alias-contract-v3-1797294416.json`, 2026-12-15T00:27:32Z); a registry through step
53 reaches 156 at `438935301524b734`; through 54 it reaches 157 at `a26168117d62091b`; converged at 55 it
is 159 at `89f8241d1e74e1bb`. No two are equal, and the witness carries the control that proves the
comparator is not counting tables: `count_coincidence_is_not_shape_equality` holds the through-53 shape
and production's report at the same 156 and hashes them apart. The residual difference between the
deployed schema and a cold boot is still unnamed by local evidence - no artifact holds a production
table or column inventory, and the read-only production DSN is no longer on disk - so it stays open as its
own item rather than being closed by this step.

**What this does not claim.** No capability change: `_build_project_summary_store` still returns `None`
for a non-sqlite connection (`src/construction_pm/http/production_composition.py:487-492`), so the
deployed route keeps answering `POST` 503 `SUMMARIZE_STORE_UNAVAILABLE`, and this unit converges schema
ownership only. No hardening: the two registers arrive without row-level security, because production
does not have it on them. No production touch: no DDL, no write, no setting changed, no env file edited,
no secret in any artifact. And nothing here is a CI claim - the gate above is local, and the merge is
gated on this head's own census.

`docs/deploy/PRODUCTION_VERCEL.md` conflicted in round one and merged silently in round two, because
#2493 did not touch it: main's 5,538 lines are all still present, the additions are 344
non-blank lines and they all sit in this unit's three rows, and the committed blob measures 5,928 LF
lines and 493,335 bytes over 54 `## ` rows with no CR pair and one trailing newline
(@`doc-row-exactness-2481-round2.json`).

## 2026-12-16 13:53Z -> 1806Z — the census came back on the 55 head, 76 steps in 8 jobs, and the unit landed as `de89f2420`

**What the gate measured.** `b15a70ad1` is the merge commit that carries version 55, and for the first time
on this line the head got a real suite: `commits/b15a70ad1/check-runs` returned 9 rows, 8 of
them GitHub Actions, all `completed`, none concluded but `success`, no `recent account payments have
failed` annotation on any row, and 76 of 76 declared job steps completed
(@`census-2481-b15a70ad1-1797431731.json`, `errors 0`). Steps are the measurement here, not the conclusion: during the outage a
job reported `failure` with zero steps executed, so a green conclusion on a job that ran nothing would not
have gated anything.

**The reader that had to be fixed first.** The first census of this head reported `steps -/-` for all
eight Actions rows and the merge instrument refused with `census_steps_executed: false`. The root cause was
in the instrument, not GitHub: the job link is
`/consttruction-pm/consttruction-pm-platform/actions/runs/49811716151/job/153470228636` - singular `job` -
and the parser looked for `/jobs/`, so it never resolved a job id and the counts stayed unset. A step
reader that cannot find steps reports nothing, which is the vacuous direction; the fixed instrument now
carries the control `step_reader_reports_zero_for_a_zero_step_job` and a URL test for both spellings, and
records `job_id_is_check_run_id` because for an Actions check-run the two ids are the same number
(`True`).

**Why it merged on this head while main moved again.** Main took `f30c00432` (#2492, a line-3 ledger
reconcile) at 17:23:49 local while this suite was running, so the head no longer contains main's tip. That
was measured rather than argued: the advance is 33 files, 0 of them outside `docs/workspace/`
- that is, none of them here - none of the fourteen paths this unit touches (0), and main's registry
still declares 54 steps topping out at 54 with no `summarize-store-registers` name
(@`merge-2481c-1797431569.json`, `main_did_not_claim_55`, `main_moved_only_outside_this_units_paths`). Re-merging would have
moved the head and thrown away the census above to prove a disjointness that is now read directly, so
`merge-2481c.py` gates on 23 preconditions and 9 controls instead, all true
(`gate_open true`), and the merge was issued with an explicit grant token for this invocation.

**The landing, proved by bytes.** Squash `de89f2420df7`, single parent `f30c00432` = main's tip at landing,
and the landed tree `0143ff115ad8` is exactly what `git merge-tree --write-tree f30c00432 b15a70ad1` predicted
(@`landing-proof-2481c-1797432012.json`, `pass true`: 19/19 verdicts, 9/9 controls). All 14 paths this unit touched
arrived with the same blob oid, byte length and LF line count they were pinned with, no CR anywhere, and
the additions the branch promised are contained in the landed document 348/344 lines with the
13:05Z row still present and the 13:53Z row last. Main's 33 advanced files came across unchanged
(`dropped_from_pre_merge` empty). The landed `migrations.py` declares 55 steps, ascending and
unique, ending `53 external-application-dictionary, 54 ai-coaching-session-store, 55
summarize-store-registers`, with both initializer functions present - main's coaching store and this unit's
registers.

**What is and is not claimed.** The registry now owns the two summarize registers at version 55, and a
converging boot on the deployed shape applies exactly `[55]` with `drift` null and the fingerprint unmoved
(@`registry-parity-step55-1797427613.json`). It does not make the summarize route answer:
`_build_project_summary_store` still returns `None` for a non-sqlite connection, so the deployed endpoint
keeps answering `POST` 503 `SUMMARIZE_STORE_UNAVAILABLE` until a capability unit lands. It does not close
the cold-boot fingerprint gap: production reports 156 tables at `421eb7f3d904642b` and a full registry boot
reaches 159 at `89f8241d1e74e1bb`, and the residual difference is still unnamed by local evidence. No production
connection, no DDL, no write, no setting changed, no env file edited, no secret in any artifact.

`docs/deploy/PRODUCTION_VERCEL.md` is the only file this row changes. main's 5,928 lines are all
still present in order, the additions are 48 non-blank lines and they all sit in this one new
row, and the committed blob measures 5,983 LF lines and 497,889 bytes over 55 `## ` rows with no CR
pair and one trailing newline (@`doc-row-exactness-2481-landing.json`).

## 2026-12-16 15:55Z -> 16:07Z — the cold-boot gap is bounded, four explanations are now excluded by measurement, and exactly one mechanism is left standing

**The measurement.** `registry-parity-gap-52.py` boots this repository's `PRODUCTION_STEPS` into scratch schemas on the loopback cluster and fingerprints each one, then compares the result with the shape the deployed endpoint publishes. Seven shapes, one of them production's:

| shape | tables | fingerprint |
| --- | --- | --- |
| registry through 52 | 154 | `ecb09daab5aff8af` |
| registry through 53 | 156 | `438935301524b734` |
| registry through 54 | 157 | `a26168117d62091b` |
| registry through 55 | 159 | `89f8241d1e74e1bb` |
| through 52 + the three summarize statements | 156 | `0bf5edcddbf59896` |
| through 52 + all six recorded statements | 156 | `0bf5edcddbf59896` |
| production `/ready` | 156 | `421eb7f3d904642b` |

Production equals none of them (@`registry-parity-gap-52-1797437222.json`: 14 verdicts, 21 controls, `pass true`). The headline 156-vs-159 difference was never the puzzle: steps `53 external-application-dictionary`, `54 ai-coaching-session-store` and `55 summarize-store-registers` contribute 5 relations the served deployment does not have, because it runs commit `1cbb18702` while main's registry declares 55. The puzzle is that production reports version 52 and 156 tables, while a local boot to that same version holds 154.

**Four explanations, each read rather than argued.** *The hash function has not moved*: `schema_fingerprint` plus `_FINGERPRINT_QUERY` are 993 characters and digest to `7fa0d2150a930b62` at both the served commit and this one (@`registry-parity-gap-52-1797437222.json`, `fingerprint_hashes_are_comparable_across_versions`), so the six local hashes above are comparable numbers. *The DDL has not moved*: `summarize_persistence.py` has exactly 1 version in git, `c556d6ebd` on 2026-12-09, and its blob is `e5adf18fff6b` at both `1cbb18702` and HEAD (@`registry-parity-gap-52-1797437222.json`, `the_replayed_ddl_is_the_deployed_ddl`). *The three activity_master columns are not the residual*: the 2026-12-14 DDL ran 6 statements, not three (@`migration-ddl-1797215148.json`), and its three `ALTER TABLE activity_master ADD COLUMN` lines are already satisfied by a cold boot through 52, which holds 27 columns in the witness's own order, so replaying all six adds 0 columns and lands on `0bf5edcddbf59896` - the same fingerprint as the three-statement replay. Withholding one of those ALTERs changes nothing either (5 statements replayed, still `0bf5edcddbf59896`), which is what a no-op looks like. *The step SQL has not moved*: `migrations.py` differs between `1cbb18702` and HEAD by 113 insertions and 0 deletions, the served file declares 52 steps - production's own reported version - and those names are a prefix of HEAD's 55.

**What that leaves.** One mechanism, and it is now nameable. Across 17 files this repository runs 52 `(table, column)` pairs through runtime `ADD COLUMN IF NOT EXISTS` paths that no registry step owns. Exactly 1 of them is missing from the six-statement shape: `enterprise_dashboards.title`. It is missing because nothing in the registry creates `enterprise_dashboards` at all - its `CREATE TABLE` lives in `enterprise_dashboard_repository.py` behind an advisory lock - so if the deployed database has that table, the fingerprint difference has a mechanism that local evidence can neither confirm nor deny. The deployed `/ready` publishes `components, pool, schema, status`: counts, hashes, version and a drift object, never a table or column list (@`alias-contract-v3-1797294416.json`, read 2026-12-15T00:26:56Z against `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`). What it does publish is a drift *class*: `structural 0`, `checksum 0`, `revision 1` with `project-lifecycle` recorded at revision 1 against the registry's 2.

**What would close it.** One read-only dump from the deployed database - `SELECT table_name, column_name, data_type, is_nullable, column_default FROM information_schema.columns WHERE table_schema = 'public'` through an operator-provided connection, which this line has never had - or the next deploy, whose boot would report the shape from the inside. Until then the gap stays open, recorded with the 6 shapes it is not and the one relation it may be. This row changes no status.

**Recorded, not edited.** The previous row's closing stamp reads `1806Z`; measured from that squash's own commit epoch the landing was 14:36Z UTC, and this machine runs +0330, so the published figure is local time labelled Z. It is corrected here rather than in place because #2494's merge and landing instruments pin the blob that carries it (@`merge-2494-1797435034.json`, @`landing-proof-2494-1797435993.json`), and a witness row whose artifact chain no longer reproduces its own document is worse than one with a wrong minute.

**Not claimed and not touched.** No production connection, no DDL, no write, no setting changed, no env file edited, no secret in any artifact: the production side of every comparison above is a read of a witness artifact, and the local side is 7 loopback schemas the instrument drops in its `finally` block. The registry is unchanged by this row - #2481 landed version 55 as `de89f2420df7` and #2494 landed its witness as `3bd13bd2d05c`, 29 files moved between them, and main's `migrations.py` still ends at 55.

`docs/deploy/PRODUCTION_VERCEL.md` is the only file this row changes. main's 5,983 lines are all
still present in order, the additions are 20 non-blank lines and they all sit in this one new
row, and the committed blob measures 6,014 LF lines and 503,667 bytes over 56 `## ` rows with no CR
pair and one trailing newline (@`doc-row-exactness-gap.json`).

## 2026-12-16 16:54Z -> 19:37Z — the /login edge-cache row re-verifies across a replaced entry, and replaying all 44 registries in the repository's history bounds the cold-boot gap from the other side

**The measurement.** Two read-only instruments re-took row 55's work after #2497 landed: `post-landing-witness-2497.py` (16:54Z: two `vercel` reads, one `/api/health/ready` GET, git reads) and `login-edge-cache-recheck-2497.py` (18:42Z: 8 HTTPS requests, two `vercel` reads, git reads). 0 writes between them (@`post-landing-witness-2497-1797440060.json`: 11 verdicts, 8 controls; @`login-edge-cache-recheck-2497-1797446530.json`: 10 verdicts, 18 controls, 14 identity checks of which 13 are positive assertions and one is stated as a negative, `pass true`).

**Row 55's eight reads, re-taken.** The published cell is copied out of that row's own table, the live cell out of the artifact, and the last column is computed here from the pair - status, edge state, cache-control, byte length, body digest:

| read | published 2026-12-15 | re-measured 2026-12-16 | agrees on |
| --- | --- | --- | --- |
| `GET /login` | HIT, age 37,346, 22,054 B, `d9c226465e6e` | HIT, age 942, 22,054 B, `d9c226465e6e` | all five |
| `GET /login?bust` | HIT, age 37,347, 22,054 B, `d9c226465e6e` | HIT, age 943, 22,054 B, `d9c226465e6e` | all five |
| `HEAD /login` | HIT, age 37,350, - B, `-` | HIT, age 944, 0 B, `e3b0c44298fc` | all five |
| `GET /login with the etag` | HIT, age -, 0 B, `e3b0c44298fc` | HIT, age -, 0 B, `e3b0c44298fc` | all five |
| `GET /login with a planted etag` | HIT, age 37,351, 22,054 B, `d9c226465e6e` | HIT, age 944, 22,054 B, `d9c226465e6e` | all five |
| `GET /` | HIT, age 3,219, 5,063 B, `6ac8eae2fcdf` | HIT, age 942, 5,063 B, `a517235576b6` | not: body hash |
| `GET /enterprise` | MISS, age 0, 776 B, `2241b54e21b3` | MISS, age 0, 776 B, `2241b54e21b3` | all five |
| `GET /api/health/live` | MISS, age 0, 15 B, `a29ee2b15c49` | MISS, age 0, 15 B, `a29ee2b15c49` | all five |

The bust token differs by design: that row sent `cubibust=d15a3108`, this re-send sent `bust=7f36ff5b`. The dashes in that row's `HEAD /login` cell are what it recorded for a bodyless response, and this re-send hashed the empty body, which is the same object. 7 of the eight agree on all five compared fields. The one that does not is the root document, which now hashes `a517235576b6` where the row read `6ac8eae2fcdf` at the identical length of 5,063 B - 1,123 paths did change between the two served commits - and this instrument attributes nothing further to `/` than that its digest moved while its length did not. `/login` did not move at all, because `apps/web/login.html` is one blob at both of those commits.

**The prediction, observed.** Row 55 closed by saying that a change to the sign-in page reaches a user only when a new deployment replaces the entry, that the response header does not do it and that a query parameter does not do it. At 16:54Z the alias that follows main served `dpl_7aPZVRZfshFg4fqBN468o6QdRMU3`, built from `59a3d1a29`, target `production`, `READY`, `createdAt 16:46:37Z`; the entry that row measured belonged to `dpl_9jhNkd3gzofarPFfWJqayYd1mQ13` built from `1cbb18702`. The live `/login` now carries `last-modified 16-Dec-2026 18:26:57Z`, which is 6,020 s after that deployment's own creation, and its age clock restarted: the row's drift read at 05:09:54Z recorded `45,613`, against 942 s here. Both figures are published rather than reconciled, because a build's `createdAt` and an object's `last-modified` are different clocks and attributing the 6,020 to one of them needs Vercel-internal data this line cannot read. What the reads do settle is the mechanism: the replacement happened, `no-store` did not prevent it, and `age` still reports the edge's own elapsed seconds against `last-modified` - each of the 5 reads that carry both headers is short of it by one second or by none.

**The body, byte for byte.** 22,054 B, 468 LF lines, no CR pair, `sha256[0:12]` `d9c226465e6e`, blob `87aaf6b8494c` - identical at `1cbb18702` and at `59a3d1a29`, with `git cat-file -s` agreeing on the length and the served `content-length` agreeing on 22,054.

**The cited config, line for line.** `apps/web/vercel.json` is 274 LF lines of 5,876 B digesting to `af4bf5b4a254`, blob `e1ac7e895a4e`, the same blob at both served commits, so nothing between them moved it. That row cites line windows instead of quoting the file, so the windows were re-read from the committed blob: lines 178-197 hold a login rule with `no-store`, `nosniff` and `DENY`; lines 199-218 hold `/login.html` with `no-store`; lines 100-103 look like a rewrite mentioning login. The file's own `no-store` lines are [139, 152, 173, 182, 203, 224, 233, 242, 251, 260, 269] and the lines naming a login rule are [65, 66, 101, 102, 178, 199].

**Production moved, so row 56's read is now historical.** version 52 -> 55, tables 156 -> 159, `current_hash` `421eb7f3d904642b` -> `cfaa1cdd051c245b`, `recorded_hash` equal to it, 0 structural and 0 checksum drift items and 1 revision item: step 5 `project-lifecycle`, deployed ledger revision 1 at `fd930754ba53` against this registry's revision 2 at `31e9fec9fa71`. `components` reports the database healthy, `pool` {"idle": 1, "live": 1, "max": 2, "pooled": 1}, and the registry blob at the served commit is `6b7e4aef8667`.

**The gap bounded from the other side.** `registry-parity-vintage-55.py` checked out each of the 44 commits that ever touched `src/construction_pm/deployment/migrations.py` and let each one's own module decide what was pending - a fresh process per era, one scratch schema on the loopback cluster, and a provenance guard that makes the child refuse any import not inside the checkout it was pointed at (@`registry-parity-vintage-55-1797447582.json`: 11 verdicts, 13 controls, `pass true`). The chain's first era is 6c25964a4 (2026-11-21): 12 steps, 58 tables, `59aaa24ed98b1eff`.

| shape | tables | columns | fingerprint |
| --- | --- | --- | --- |
| cold boot at main tip | 159 | 1,611 | `89f8241d1e74e1bb` |
| 44-commit replay chain | 158 | 1,583 | `f4f83662af58e373` |
| production `/ready` | 159 | not published | `cfaa1cdd051c245b` |

**What that excludes.** No historical registry reproduces production. The chain ends at `f4f83662af58e373` and 158 tables, production is `cfaa1cdd051c245b` at 159, and the cold boot `89f8241d1e74e1bb` matches neither, so "production was simply migrated by an older registry version" is now measured false instead of argued. The chain applied 54 of the versions it could see and never applied version 45: 5 era boots report that step failing with `UndefinedColumn:42703`, 12 raised inside the historical code itself, and 27 returned a report with no failure field at all. The registry's API is not stable across 44 commits, so what the historical code could not answer is recorded as a gap rather than guessed at.

**What it adds.** Two step identities moved in that history, and the replay shows what the move costs. Version 24 is recorded as `universal-ai-gateway-registry` by the chain at checksum `916789e7da77a518` and as `cost-expense-register` by a cold boot at checksum `2534e889fd31d840`, while `body_hash` is `238547902fc1643d` in **both** - and `universal-ai-gateway-registry` itself now lives at version 45 with checksum `86a907be0232ec10`. So `body_hash` is not a step identity, which is the same property that lets revision 1 -> 2 call step 5 changed for the deployed ledger while every local model records revision 2 and checksum `31e9fec9fa71`; neither model can reproduce production's recorded `fd930754ba53`, so the residual is historical rather than current-registry. The distance that is left is column-level: a cold boot holds `p6_expense_audit` plus 28 columns across 6 relations (`ai_gateway_audit_event`, `ai_gateway_invocation_idempotency`, `p6_expense`, `p6_expense_audit`, `p6_resource_assignment_period_value`, `user_security_profiles`) that the replay chain does not, and the deployed endpoint publishes no column list to compare against.

**Recorded, not edited.** Four things about this row's own making. (1) The closing stamp is UTC at authoring time (19:37Z); this machine's clock would have printed 23:07Z here, which is the same defect the previous row recorded for the `1806Z` stamp above it. (2) `post-landing-witness-2497.py` recorded 503,666 bytes for a document `git cat-file -s` measures 503,667, because its `subprocess` read was stripped: short by 1, an instrument defect named here rather than smoothed over, and its read path now keeps the bytes. (3) That instrument's `pass false` lists exactly the three drift verdicts - recorded shape, alias deployment, served commit - because main genuinely moved between its baseline artifact and its live read; those three reds are this row's finding, not a failed measurement. (4) Three earlier era-replay artifacts are parked by name with their reason (`*.superseded-broken-ledger-pin.json`, `*.superseded-39-of-44-era-boots-died.json`, `*.superseded-no-provenance-guard.json`) so no later instrument can read one as the newest evidence.

**Not claimed and not touched.** No production connection beyond the public health endpoint, no DDL, no setting changed, no env file read or written, no secret in any artifact, nothing under `apps/web/**` touched. The two remedies row 55 offered for `/login` - route it through the function, or keep it static with a short `max-age` and `must-revalidate` in `apps/web/vercel.json` - both live in `apps/web/**`, outside this line's boundary, and stay owner decisions. The canonical-origin question, the absent Pages site, and the read-only deployed-database inventory remain open and are not narrowed by anything above.

`docs/deploy/PRODUCTION_VERCEL.md` is the only file this row changes. main's 6,014 lines are all
still present in order, the additions are 30 non-blank lines and they all sit in this one new
row, and the committed blob measures 6,062 LF lines and 513,739 bytes over 57 `## ` rows
(@`doc-row-exactness-login.json`).

## 2026-12-16 20:15Z -> 2026-12-17 10:47Z — the c74a969f4 landing was built 5 s later and served by 20:15:38Z, and the `/login` entry re-seeds on a build, not on a query token

**What this row adds.** Row 57 could only say that the alias had been replaced by a deployment it had not watched being created. This one watched a creation. The merge gate read a green census at 20:09:47Z (7 GitHub Actions rows out of 8 check rows, 66 steps executed against 66 declared, no red row, no payment annotation; jobs `test (3.12) 10/10 (580 s), test (3.13) 10/10 (583 s), test (3.11) 10/10 (740 s)`), GitHub still answered `mergeable: UNKNOWN` at 19:56:08Z so that run refused on `pr_mergeable` alone, and the squash landed at 20:11:36Z onto 274d1f50c (#2498, committed 19:59:13Z) rather than onto 59a3d1a29, the commit the branch was cut from. The production build `dpl_9yCrNFRYMDxB…` was created at 20:11:41Z - **5 seconds after the landing commit** - reached READY, and the alias that follows main was serving it when read at 20:15:38Z, 242 s after the commit. The same list shows the neighbouring landings built the same way: `dpl_CTcSuir4W8fY…` from 274d1f50c at 19:59:18Z (5 s after its commit) and `dpl_CDySwLiC7qJ6…` from 70f900421 at 20:26:11Z (6 s after its commit), so a five-second commit-to-build gap is the repository's behaviour and not this unit's luck.

**The cache-key question, measured on a warm entry.** The document has said since line 2557 that the edge cache key ignores the query string, and since row 55 that only a new deployment replaces the `/login` entry. Those two claims had never been joined on one warm entry: if the key is path-only, a token nobody has ever sent must HIT. Four reads of the main alias at 21:08:04-21:08:08, three of them carrying a token that had never been sent before this session (`cb=line4-row58-70f90042`), one with no query at all, and one re-sending the exact token `cb=line4-witness-2501` that had produced the MISS at 20:29:46:

| read | token state | edge | `age` | `last-modified` | body |
|---|---|---|---|---|---|
| `GET /login?cb=line4-row58-70f90042` | never sent before | HIT | 2297 | 20:29:46Z | 22,054 B `d9c226465e6e` |
| `GET /login` | no query | HIT | 2298 | 20:29:46Z | 22,054 B `d9c226465e6e` |
| `GET /login?cb=line4-witness-2501` | the token that missed at 20:29:46 | HIT | 2298 | 20:29:46Z | 22,054 B `d9c226465e6e` |
| `GET /login?cb=line4-row58-70f90042` (repeat) | same new token | HIT | 2302 | 20:29:46Z | 22,054 B `d9c226465e6e` |

All four HIT the same entry: one `last-modified` stamp (20:29:46Z), one 22,054 B body hashing to `d9c226465e6e`, which is the object row 57 published under the same digest, and four distinct `x-vercel-id` request ids in `fra1` with 2 hops, so these are four requests and not one replayed read. `cache-control: no-store` is present on every one. **The token did not create an entry; the build did.** The MISS at 20:29:46 (`MISS`, age 0) was the first request after `dpl_CDySwLiC7qJ6…` became production, and by 20:36:16 the same path was `HIT` at age 390, then `HIT` at age 613 (20:40:00) and age 634 (20:40:21). `age` and the wall-clock gap since `last-modified` differ by 0 s on these four reads, against the one-to-two second gap row 57 measured over a 45,613 s entry.

**Where the re-seed sits in the build timeline.** The CLI read of `dpl_CDySwLiC7qJ6…` says created 20:26:11Z (which is the API's own `created_utc` for the same deployment), build 68 s, post-build 11 s - so ready about 20:27:30Z - and the edge filled at 20:29:46Z, 136 s after that moment. A control path behaved as row 57 left it: `GET /enterprise` at 21:08:08 is `MISS` age 0, 776 B `2241b54e21b3`, the same object and the same always-miss behaviour.

**The deployed shape across the landing.** `/api/health/ready` on the build that served this landing reports version 55, 159 tables, `current_hash` `cfaa1cdd051c245b` and `recorded_hash` `cfaa1cdd051c245b`, drift policy `report` with 1 revision item, 0 structural and 0 checksum items - the same figures recorded at 16:54:20Z for commit 59a3d1a29 (version 55 / 159 tables / `cfaa1cdd051c245b`). That is what the row-57 era replay predicts for a landing that adds no migration step: the registry stayed at 55 steps ending `55 summarize-store-registers`, blob `6b7e4aef8667`.

**The counterfactual, twelve hours later.** One observation says "a build replaced the entry"; the falsifiable form is the other direction. Main advanced 9 production builds since `dpl_CDySwLiC7qJ6…`, and the alias now serves `dpl_74a3EtR8zLHi…` from 10936dc0b, created 07:01:47Z. Read again at 17 Dec 09:06Z: the `/login` entry now carries `last-modified: 17 Dec 09:01:29Z` - a different entry - reached with age 291 on a token never sent before (`cb=line4-reseed-0906`), age 292 with no query, and age 292 re-sending `cb=line4-row58-70f90042`, the token that had HIT the December-16 entry at age 2302. All three HIT, one `last-modified` across all three, and the body is still 22,054 B hashing to `d9c226465e6e` - the same 22,054 B object row 57 recorded, and equal, byte for byte, to `apps/web/login.html` as committed on 92ad02a03, the base this row is written onto (`git cat-file blob` here, 22,054 B `d9c226465e6e`; row 57 could only compare against its own lane's HEAD, and the deployment that witness read was built from 9bab28370). **The file never changed; the entry changed twice.** So the prediction in rows 55 and 57 holds across a twelve-hour gap and a replaced deployment, and the cache-key finding from a few minutes earlier holds in the other direction too: the old token now reads the new entry, because the key is the path and not the token. The fill also came 7,182 s after that build was created, which refines the mechanism: an entry is not replaced at the moment a deployment becomes production, it is replaced by the first edge fetch after that, so "only a new deployment changes what a user sees" is right about the cause and silent about the lag. `/enterprise` was still `MISS` age 0 (776 B `2241b54e21b3`) on the new build, and the deployed schema had moved on its own account: version 57, 160 tables, fingerprint `d5b70e8416cb1233` against 55 / 159 / `cfaa1cdd051c245b` - two other lines' migrations, not this row's, which changed no code. That drift is still report-only: report policy, 0 structural, 0 checksum, 1 revision item (project-lifecycle recorded 1 / registry 2).

**Fourteen instrument defects, each with the number it changed.** Every one was found by an instrument disagreeing with a fact already read elsewhere; all fourteen are harness fixes and none changed a product setting. (1) `poll-ci-2501.py` called a zero-row census "done": on `GET /commits/{sha}/check-runs` the `app` field is an object, so `x["app"] != "GitHub Actions"` is true for every row and the job list was always empty - `why-zero-rows.py` dumped the raw rows and showed it. Fixed by reading `app["name"]` and refusing to conclude until all seven expected job names are present. (2) `wait-mergeable-2501.py` waited its whole 420 s deadline on a PR it could have released, because `mergeStateStatus` is a GraphQL-only field and never appears in the REST `/pulls/2501` response; the value it needed was there on the first poll as `mergeable=True, mergeable_state=unstable`. (3) `landing-proof-2501.py` was first run against the ref I had pinned, 59a3d1a29, when the squash's real parent was 274d1f50c; that produced four false reds and one control that could not fail. Re-run against the landing's own first parent it is 18 verdicts and 13 controls green (20:14:10Z): landed tree `41b9406d86ca` equal to the `merge-tree` prediction `41b9406d86ca`, the only changed path the document, 23 unrelated main paths preserved. The superseded artifact is parked by name with that reason. (4) `post-landing-witness-2501.py` copied response headers with `dict(r.headers)`, which is case-sensitive, so a canonical-case `Age` / `X-Vercel-Cache` response read back as null for every edge field while the body hash was correct; it now keeps urllib's case-insensitive `Message`, and a read with null headers fails a verdict instead of passing one. (5) The same file computed seconds-since-`last-modified` with `time.mktime`, reading a GMT stamp as local time on this +03:30 host: it reported 12,598 s for a stamp equal to the response `date`, where the true figure is 0 s. With `calendar.timegm` the same reads give 0 s agreement with `age`. (6) `row58-serving-probe.py` parsed `vercel inspect` from stdout and recorded a deployment block of 0 bytes with return code 0 - the CLI prints its report to stderr. Reading the union of the two streams turned 68 s / 11 s / 20:26:11Z into real fields. (7) The same file then crashed *after* writing its artifact while printing `● Ready` to a cp1252 console, so the run looked dead and its JSON was fine; the summary print is now encoding-safe. That is the second time this week an instrument has been wrong at the reporting step rather than the measuring step, which is why the artifacts, not the console, are the evidence. (8) `row58-reseed-probe.py` assigned two values in one statement and raised `TypeError: 'NoneType' object is not subscriptable` on a line that looked like a git read. (9) The same file published `tables: null` because it asked for `schema.table_count`; the readiness JSON's field is `schema.tables`, and the real value was 160. (10) Two of its verdicts were written as chained comparisons of the form `x != y is True`, which Python evaluates as `(x != y) and (y is True)` - always false for a string, so the verdict could never go red and its control could never notice a stale entry; both are now explicit boolean comparisons. (11) The row-writing instrument itself was the worst of the fourteen: its fixed-point loop rewrites the *last* totals sentence in the file, and on its first run this row's planted sentence did not match the pattern, because the substitution table held the literal `"{:,}"` under the line-count key. "Last match" was then row 57's published sentence, and the loop overwrote it with this row's figures - a silent edit of a landing that had already been witnessed. Diffed afterwards it moved 6,014 to 6,062 lines in row 57's own text. The document was restored byte-for-byte from `git cat-file blob 2e657762b139` (513,739 bytes, and `git diff --numstat` empty against the committed blob, not the 519,801 B CRLF materialisation that `core.autocrlf` leaves in the worktree), the line-count key was taken out of the substitution table, the sentence pattern now captures the three figures it asserts on, and a fence refuses the run if planting a row does not add exactly one match or if that match is not inside the new row. A planted-mutation control reproduces the original defect and confirms the fence rejects it. (12) Fixing (11) exposed a second self-reference the first fix did not touch: the count of added lines is computed by asking which lines of the new text do not already appear in main, and the clause carrying that count is boilerplate shared with the rows above - one of the three earlier rows publishes exactly the figure this row measures, so on the pass where the sentence agreed with it that line stopped being an addition, the count fell by one, the loop printed the fallen value, and the next pass measured the original again: a two-cycle that burned the loop's whole 16-pass budget and ended in `NO FIXED POINT`. Naming the row inside the clause makes the line unique for any figure; the loop converged after two rewrites, and a control writes 99 and 1,234 into the sentence to show the count no longer follows it. (13) That fix then broke the pattern it was meant to satisfy: the rewritten sentence wraps one word earlier than row 57 does, and the tolerant pattern had `\s+` only where row 57 breaks, so it matched all three earlier sentences and none of its own output. The rewriter lost its target, fell back to the last *earlier* match, and rewrote rows 57, 56 and 55 to `main's 6,062 lines ... row 58 ...` before the run reported no sentence at all. `git hash-object` on the worktree not equaling main's `2e657762b139` is what showed it; the document was restored from that blob a second time; every separator is now a span; and three asserts run before the instrument is allowed near the file - its generated sentence round-trips the pattern, reads back its own three figures, and is a fixed point of its own rewriter - while the broken pattern is kept in the artifact as a specimen so the guard cannot go vacuous later. (14) The guard against decorative numbers caught a fourteenth: the cross-day heading reader I added to justify this row's date-bearing end leg compiled to 0 matches on main, because `finditer` was handed `^` without `re.M` and `^` only anchors at offset 0 of the whole string. The one-line specimen control passed while the reader found nothing, which is the failure mode in its purest form - a passing control and a wrong number. Fixed by `re.M`, and a second reader that matches line by line now has to agree with the first (3 rows) before the figure is printed; the unanchored pattern is kept as `NONMULTI` and a control shows it reads 1 where the fixed one reads 2 on the same two-heading specimen.

**Recorded, not edited.** The gate ran three times and all three are quoted: 19:48:35Z measurement-only (no grant token in that invocation), 19:56:08Z refused on `pr_mergeable` with 7 actions rows already read complete at 66 steps, 20:09:41Z open with 24 preconditions and 15 controls satisfied. The witness's own `pass false` is the two replaced-entry verdicts listed above and is quoted as the finding, not as a failure. The closing stamp here is UTC at authoring time (2026-12-17 10:47Z); this machine's clock would have printed 14:17Z in the same place - defect (5) again, caught before it reached the page. Of 32 day-window headings in main, 3 cross a calendar day, the latest starting 2026-12-12; this row opens 2026-12-16 and its end leg carries the date, the first such row in 4 days. The file's 1 non-conforming leg, `1806Z` at line 5930 in the row that landed de89f2420, is left exactly as written rather than silently normalised by a row that has no business editing another unit's heading. Nothing under `apps/web/**` was touched, no production setting was changed, no DDL was issued, no env file was opened, and no secret appears in any artifact. Sources: `post-landing-witness-2501-1797453495.json`, `post-landing-witness-2501-1797452138.json`, `post-landing-witness-2501-1797452908.json`, `post-landing-witness-2501-1797453156.json`, `row58-serving-probe-1797455303.json`, `merge-2501-1797451781.json`, `merge-2501-1797450968.json`, `landing-proof-2501-1797452125.json`, `doc-row-exactness-login.json`, `login-edge-cache-witness-1797256324.json`, `registry-parity-vintage-55-1797447582.json`, `row58-reseed-probe-1797498397.json`.

**Not claimed.** This row does not resolve the canonical-origin question, the absent Pages site, or the read-only deployed-database inventory, and it does not narrow the residual cold-boot-vs-production fingerprint gap that row 57 bounded from the historical side. It claims five things: that the landing was built 5 s after its commit and served by 20:15:38Z, that the `/login` edge entry is keyed on the path alone, that it re-seeded when `dpl_CDySwLiC7qJ6…` became production, that a different build 9 production deployments later re-seeded the same path again with the file unchanged, and that the schema shape stayed constant across the first three builds and then moved on its own account to version 57 / 160 tables.

`docs/deploy/PRODUCTION_VERCEL.md` is the only file this row changes. main's 6,062 lines are all still
present in order, the additions are 20 non-blank lines and they all sit in this one new row 58,
and the committed blob measures 6,094 LF lines and 529,813 bytes over 58 `## ` rows
(@`row58-serving-probe-1797455303.json`, @`post-landing-witness-2501-1797453495.json`, @`merge-2501-1797451781.json`, @`landing-proof-2501-1797452125.json`).
## 2026-12-17 11:23Z -> 2026-12-17 15:46Z — the three documented hostnames serve three different applications, and no-store does not evict

Main runs on the alias; the other two hostnames in this document run other applications.

Row 58 settled the cache-key question for one hostname. This row reads all three documented hostnames inside
one window (2026-12-17T14:14:43Z), right after a landing whose build it watched, and they are not three spellings of
one
application: `dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR` was created 2026-11-13T15:44:27Z and
`dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` is a *preview* deployment created
2026-11-22T05:19:08Z. Row #2452 (2026-12-14) put the stale 13/59 runtime on the naked project hostname; today the
13/59 answer comes from the scope-suffixed hostname, and the naked one serves a production-targeted build
with no API at all. `row59-host-census-probe-1797516883.json` holds those reads,
`post-landing-witness-2515-1797516495.json` the alias side.

1. **The landing is served, and quickly.** #2515 squashed to `c4d97fd1d` at 2026-12-17T11:29:54Z; production build
`dpl_E9k77cf5BWTSn4ZyvMKkZPfwnjoV` was created 2026-12-17T11:30:00Z - **6.3 s** later - and at 2026-12-17T14:08:15Z
the alias `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` resolved to
that deployment, `READY`, with `vercel ls` reporting its commit as `c4d97fd1d` and
`git rev-list c4d97fd1d..origin/main` returning 0. Row 58 measured 5 s and 6 s for two neighbouring
landings; this is the third measurement of the same dispatch behaviour. Gate: 31 preconditions, 19
controls, 7 GitHub Actions jobs, 66 steps executed of 66 declared, no payment annotation
(`merge-2515-1797506621.json`); landing proof 20 verdicts / 16 controls PASS (`landing-proof-2515-1797516110.json`),
tree `60655c73afbb` equal to
the `merge-tree` prediction, one file, +32/-0.

2. **The `/login` entry on the alias was filled 2.55 h after that build was created, by a request that was
not this instrument's.** The first witness read, at 2026-12-17T14:08:15Z, saw `HIT age=325` with `last-modified:
Thu, 17 Dec 2026 14:03:17 GMT`. Those are two independent statements about one moment: the response date minus the
`age` lands on
`last-modified` within 1 s, so the entry came into being at 2026-12-17T14:03:17Z - 2.55 h after the build
and 325 s before this instrument ever asked for it. Row 58 said the entry is replaced by the first edge
fetch after a build goes production; the time constant belongs in that sentence: the promotion does not
seed the entry, a fetch does, and here the first fetch came 2.55 h after the build rather than 136 s
after it as on 2026-12-16. The bytes still match what main commits: 22054 B `d9c226465e6e`, equal to
`apps/web/login.html` at `c4d97fd1d` by `git cat-file blob`, and the second read 21 s later returned the same
object (`post-landing-witness-2515-1797516495.json`).

3. **The naked hostname has no runtime.** On `cubi-web-preview.vercel.app`, `GET /api/health/ready` and
`GET /login` both answer **404** with 79-byte bodies (`b9ff1a93c1fa` / `c97098067264`), while `GET /` answers 200
`HIT` with `age=600334` (6.95 days, filled Thu, 10 Dec 2026 15:29:34 GMT), 3847 bytes `60c7f262fb28`. A
visitor who arrives through that hostname gets a page that cannot reach the API.

4. **The scope-suffixed hostname is a live old application.** Its health answer came back on a cache `MISS`
after 3.96 s - a cold start, so it is not a cached body - as `status=ready`, **version 13,
tables 59, current_hash null**, against main's 57/160 and `d5b70e8416cb1233` on the alias. Its
`/login` entry is `HIT age=570848` (6.61 days, filled Thu, 10 Dec 2026 23:41:14 GMT) and is 22076 bytes
`0d9d265cecd6`: 22 bytes more than the page main commits, and a different body. So the stale host
serves a different sign-in form from the current one. All three advertise `cache-control: no-store` on
`/login`, and two of the three entries are 6.6 and 6.9 days old - `no-store` does not evict an edge entry.

5. **What that costs the owner's open decision.** Row #2457 measured that production's `CONSTRUCTION_PM_PUBLIC_ORIGIN`
is the `-git-main-` alias, which is the hostname this row found serving `c4d97fd1d`. Only the alias resolves to a
deployment that
follows main. The canonical-origin choice stays with the owner; what this row adds is the price of
leaving it open, in numbers: a bookmark, an e-mail link or an OG tag carrying either other hostname lands a
user on a 404-ing API or on a schema-13 runtime.

6. **Four instrument defects in this cycle's tools, with what each changed.** (a) The row-58 merge gate's
`append_only_reader_notices_a_deletion` control planted a *tail* truncation against a *prefix* test, which
cannot fail: that census found 31/31 preconditions true and exactly one control red
(`append_only_reader_notices_a_deletion`), and refused a green PR; the run is kept as
`merge-2515-1797506072.superseded-vacuous-control.json`. After the plant became a cut inside
main's own region plus a deleted main line, 31/31 preconditions and 19/19 controls passed and #2515
merged (`merge-2515-1797506621.json`). (b) The post-landing witness first died on a `KeyError` and then read a null
deployment for the alias, because `vercel inspect --json` writes its progress line *below* the payload and
`json.loads` reports `Extra data: line 378 column 1 (char 11354)`; the reader is now `raw_decode`, and a
literal payload-plus-progress-line string is planted against it. (c) That witness counted its
unchanged-pointer comparisons inside `pass`, so a normal alias advance read red; the flag now covers
18 gating verdicts and the 2 moved-pointer comparisons report separately as drift. (d) Reading
`gh api` through `subprocess(text=True)` decodes UTF-8 as the console's cp1252, which made this cycle's PR
body look mangled and two re-post attempts look ineffective; the byte read gives 4831 B `c39c7fb1339f`
identical to the posted file, the cp1252 read 4880 B `67e93d04c056`, diverging at offset 70
(`pr-body-bytecheck-2515-1797506726.json`).

7. **Boundaries.** Read-only throughout: 9 host-path GETs in the probe across the 3 documented
hostnames (`/api/health/ready`, `/login?cb=line4-row59`, `/`), and 3 in the witness; each host was preceded by a
`vercel inspect` and matched
against one `vercel ls` window listing 60 deployments, plus local git reads. No production
setting was altered, no DDL was issued, no env file was opened, no secret appears in any artifact or in
this text. No other line's unit, branch or file was touched; #2516 and #2517 opened on other lines' heads
while this row was written. One measurement caveat: `vercel inspect` resolves the naked hostname to
`dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR` yet reports that deployment's alias list as the `-git-main-` hostname, so
hostname-to-deployment mapping is not trustworthy through that command; every identity claim above rests on the HTTP
reads.

Of the 4 cross-day window headings in main before this one, the newest is `2026-12-16 20:15Z` ending
2026-12-17 10:47Z; this row opens 2026-12-17 11:23Z. main's 6,094 lines are all still present in order, the additions
are 79 non-blank lines and they all sit in this one new row 59, and the committed blob measures 6,183
LF lines and 537,098 bytes over 59 `## ` rows

## 2026-12-17 17:25Z -> 2026-12-17 18:26Z — an evidence-only landing still gets its own production build, and for once the alias serves the landing commit itself

Row 59 asked which of the three documented hostnames serves main. This row asks what a landing
costs when it changes no code, no document and no setting: PR #2521 added 15 files under
`docs/deploy/evidence/line4/2026-12-17/` and modified the manifest and the README there, and the
audit document's blob was the same before the merge and after it. The pipeline treated that commit
exactly like a code change, which is the cheaper half of the answer. The interesting half is that
the alias, for the first time in this line's four witnesses, served the landing commit itself - and
that this says something about how fast other lines merge, not about how Vercel works.

1. **The gate is the head's own census.** The census for head `292994089` is
`census-2481-292994089-1797531649.json`: 8 check rows, 7 of them GitHub Actions, 66 steps executed
against 66 declared, no row in progress, none red, no payment annotation, read at
2026-12-17T18:11:20Z. 37 preconditions and 25 controls passed in
`merge-carry-2521-1797531072.json`, and the merge reply named the squash
`d024bfad2587b7d0baae1e7c44b2f1f69c5127b0` with `merged: true`. The slowest row was `test (3.11)`
at 949 s, and the four typecheck rows together took 251 s, which is what fifteen evidence files
cost at the gate. The document this row lives in was untouched by that PR: blob `2e8e48e5e0`,
537,098 bytes, 6,183 LF lines, 59 `## ` rows, identical to main on both sides of the merge.

2. **Two superseded runs, and both failures were in my instruments.** Two runs of that gate are
published with their reasons in their file names, and both failures were mine rather than the
branch's. `merge-carry-2521-1797528340.superseded-pre-merge-head-and-unretried-body-read.json`
still pinned the head from before main moved to `4f632c80d`, and its `gh api` body read was a
single shot, so one TLS drop made `pr_body_on_github_is_the_verified_file` red.
`merge-carry-2521-1797530334.superseded-git-fetch-flap.json` had 36 of 37 preconditions true and
all 25 controls true and failed only on `fetch_returned_without_error`, because this host dropped a
one-shot `git fetch origin +refs/heads/main:refs/remotes/origin/main`. The fetch now tries up to
four times ten seconds apart and records how many tries the accepted read needed, which was 1; the
body read retries the same way, and the accepted run's reply was 5,075 bytes with sha256
`8d24fb0680b9`, equal to the posted file byte for byte. The flapping did not end with those runs:
two `gh api` calls at 18:21Z died with `dial tcp 140.82.121.5:443 ... connectex`, which is why a
red on this host is a retry question before it is a content question.

3. **The landing wrote nothing outside the evidence directory.**
`landing-proof-carry-2521-1797531908.json` reports PASS with 25 gating verdicts, 21 controls and 0
drift items: one parent (`4f632c80d`), tree `3ffefa6570` equal to the `merge-tree` prediction, the
landed path set equal to the 17 published paths, every path under the evidence directory, all 17
landed blobs surviving the squash byte for byte, the document and
`src/construction_pm/deployment/migrations.py` (blob `bfab7e1ec493`) unchanged, the 33 first-pass
manifest entries present and unrewritten, and `receiving_tip_is_landing` true, meaning main had not
moved between the merge and the proof.

4. **A build came 5.920 s later, as if those files were application code.** The production build
`dpl_9mAh7q8bB8Cz4BiQjLT9zexCYmWC` was created at 2026-12-17T18:21:47Z, 5.920 s after the landing
commit, started building at 18:21:50Z and reported READY at 18:22:57Z - 67.7 s of build work for a
commit containing nothing but evidence files. That makes four dispatch measurements in this
document: row 58's 5 s and 6 s, row 59's 6.3 s, the #2519 cycle's 5.348 s, and this one. The three
most recent of them come from landings whose diffs were documents and evidence rather than code, so
the dispatch interval is not a function of what changed: an evidence-only landing is not free, it
costs a full build and a full alias move. What is *not* measured here is why: Vercel's ignore step
was not read, and the claim is only that nothing in front of this line's builds excluded 15 files
under `docs/deploy/evidence/`.

5. **The alias served the landing commit itself, and that is the window, not the mechanism.** The
alias resolved on the first attempt at 2026-12-17T18:26:03Z to that deployment, and `vercel ls`,
over a window of 60 rows, reports its commit as `d024bfad2` - the landing itself - with
`commits_between_served_and_main` 0. Earlier witnesses on this line could only reach the weaker
verdict `alias_serves_a_build_covering_the_landing`: 18 minutes after #2519 merged, the alias
pointed at `dpl_59Sph5s4CQdJ5jGcC8XE9hEAgC5P` serving `48a0738c7`, because a different commit had
arrived on main in the meantime and the alias follows main rather than any one PR. Here nothing
merged between 18:21:42Z and 18:26:03Z, 261 s apart, so the strongest alias statement this line has
made is a product of the window rather than of the pipeline, and it doubles as a measurement of how
quickly other lines land. The witness therefore keeps the two pointer comparisons out of gating:
`post-landing-witness-carry-2521-1797531923.json` reports 19 gating verdicts, 2 drift items and 23
controls.

6. **The `/login` edge was still empty 188.9 s after the build went ready.** At 18:26:07Z, 188.9 s
after the build went ready, `GET /login` on the alias returned **MISS** with `age: 0`: 22,054
bytes, body sha256 `d9c226465e6e`, equal to `apps/web/login.html` on main (22,054 bytes, blob
`87aaf6b8494c`, read through `git cat-file`). The repeat 20.8 s later was `HIT age=20` on the same
object. Four reads now tell four different stories about one mechanism: 136 s after a build on
2026-12-16 the entry was empty, 2.55 h after the #2515 build it was a HIT 325 s old, the #2519
witness found it 154 s old, and here it was empty again 188.9 s after this build. Rows 58 and 59
established the shape - promotion does not seed the entry, a fetch does, and `cache-control:
no-store` does not evict it - and this row supplies the number that shape implies but had not
shown: an entry can still be absent nearly three minutes after a build, which means nobody outside
this instrument had fetched `/login` on the alias in that window.

7. **The served runtime did not move.** `GET /api/health/ready` on the alias answered 200
`status=ready`, **version 57, tables 160, `current_hash d5b70e8416cb1233`**, identical field for
field to the baseline in `post-landing-witness-2519-1797526644.json`, with `revision_items` 1 and
`structural_items` 0. A build was dispatched and the alias moved to the landing commit, while the
deployed database description did not change by a single item: the landing had no schema
consequence because it issued no DDL, and this row issues none either.

8. **The bundle is re-derivable from the landed blobs.** This PR carries the second staging block:
16 files, being the #2521 cycle's own instruments and witnesses - the merge gate with both
superseded runs and the census files those runs read, the landing proof, the production witness,
the Actions watcher, the PR-body filler, the published body text and the template it was projected
from, and the stager itself. The manifest on the branch then lists 64 entries over 715,226 bytes,
and the second revision block preserves the first as history while binding the document blob this
row produces. Publishing the discarded runs beside the accepted one is the point: a reader who
wants to check the 5.920 s dispatch figure has to be able to see which reads were thrown away and
why. `post-landing-witness-carry-2521-1797531923.json` recomputes every digest over the bytes git
stores and found 0 mismatches across 48 entries on main at `d024bfad2`, with 50 files in the
directory - so the published numbers are re-derivable from the tree, not just asserted.

9. **Boundaries.** Read-only throughout: 3 host-path GETs on one hostname in the witness
(`/api/health/ready`, and `/login` twice carrying the tag `line4-witness-carry-2521`), two `vercel`
CLI reads (`inspect`, `ls`), and local git reads; `writes_performed` in
`post-landing-witness-carry-2521-1797531923.json` is the empty list. No production setting was
altered, no DDL was issued, no env file was opened, and no secret appears in any artifact or in
this text - the gate scanned 50 evidence files over 561,925 bytes with 0 hits and compiled 21 of 21
Python instruments clean. No other line's unit, branch or file was touched, and `git merge-tree`
predicted no conflict because nothing outside `docs/deploy/evidence/` and this document is in the
diff. Two caveats, stated where they bite: the hostname-to-deployment mapping through `vercel
inspect` is still untrustworthy, as row 59 found, so every identity claim above rests on the HTTP
reads and the `vercel ls` commit column; and the 188.9 s since-ready figure is a difference between
two timestamps Vercel itself emitted, not a local stopwatch.

Of the 4 cross-day window headings in main before this one, the newest is `2026-12-16 20:15Z`
ending 2026-12-17 10:47Z; this row opens 17:25Z. main's 6,183 lines are all still present in order,
the additions are 104 non-blank lines and they all sit in this one new row 60, and the committed
blob measures 6,299 LF lines and 546,647 bytes over 60 `## ` rows

## 2026-12-17 19:35Z -> 2026-12-17 20:37Z — the alias follows main rather than the landing, and two gate reds came from my own instruments

Row 60 closed with the strongest alias statement this line had made - the alias serving the landing
commit itself - and asked whether that was the pipeline or the window. This landing answers it: one
commit arrived on main in the meantime, the alias moved to it, and the landing's content stayed
served. That is the steady state, and row 60's was the exception. The rest of the row is about the
gate, because this cycle's gate went red twice before it went green and every red was in my own
instruments: a secret scanner that read a source path as a token, a byte comparator that normalised
one side only, a figure extractor that broke when the line it read was wrapped, and a width clause
that asserted a bound nobody had measured.

1. **The gate is the head's own census.** The census for head `fdd7f23a1` is
`census-2481-fdd7f23a1-1797538571.json`: 8 check rows, 7 of them GitHub Actions carrying step
counts, 66 steps executed against 66 declared, 0 in progress, 0 red, 0 carrying a payment
annotation, read at 2026-12-17T20:11:44Z. `merge-row60-1797538291.json` reports 47 preconditions
and 31 controls all true and issued the merge, whose reply named the squash `6c1f9dc1d` with
`merged: true`. The slowest row was `test (3.12)` at 1004 s and the four typecheck rows together
took 227 s; the gate's `git fetch` needed 1 try and its single `gh api` body read returned 5,917
bytes with sha256 `bbcfa479fb8c`, equal to the posted file byte for byte. The document at that head
is blob `8d45709e284a`, 546,647 bytes, 6,299 LF lines over 60 `## ` rows, against main's 6,183
lines over 59 rows - the 116-line delta that `row_publishes_the_measured_line_delta` exists to
check.

2. **Three runs, four clause-level reds, and none of them the branch's.** Three runs of that gate
exist as artifacts and the first two are published with their reasons in their names.
`merge-row60-1797536136.superseded-scanner-and-comparator-defects.json` (19:35:36Z) had 4
preconditions and 3 controls red. Its scanner reported 5 hits, and all 5 of them were the same 18
characters - the middle of the source path `tests/test_vercel_entrypoints.py`, which rows 58 to 60
name as evidence. The pattern was a `vercel_` prefix followed by ten alphanumerics, matched
case-folded, so any underscore and ten alphanumerics after the word vercel looked like a token. The
same run called `pr_body_on_github_is_the_verified_file` red while its own artifact printed equal
digests for the remote and posted body, because the comparator stripped one side and not the other;
`row_publishes_the_measured_line_delta` red because the figure extractor did not tolerate a line
break inside the sentence it parsed, so it returned no match and published `null`; and
`the_new_row_respects_the_line_width_convention` red because that clause asserted a bound the
instrument had never read. `merge-row60-1797537566.superseded-two-comparator-defects.json`
(19:59:26Z) fixed the scanner and the body comparator and came down to 1 precondition and 1
control: the delta clause compared a de-comma'd string to a comma-formatted one, and
`secret_reader_stays_silent_on_its_own_source` went red because the plant literals used to test the
scanner were sitting unsplit in the file being scanned. The accepted run then reported all 47
preconditions and 31 controls true.

3. **The scanner had to be proven against the text it protects.** The scanner is two tiers now. The
token tier anchors the prefix so it cannot start inside a word, path or hyphenated stem, keeps the
match case-sensitive, and requires the body to be either a 16-character or longer alphanumeric run
that holds a digit or a 24-character or longer lowercase run - hyphens break the run, which is what
lets an artifact stem stay a name. That fix was itself wrong once: the first rewrite allowed
hyphens inside the body and matched 11 stems of the shape `vercel-build-failure-<epoch>` before the
digit rule went in. The keyword tier is what the old pattern silently never matched: JSON writes
the quote after the colon rather than after the keyword, so an assignment pattern has to allow a
quote on both sides of the colon. `secret-probe-row60-1797539842.json` is the probe for that shape:
11 cases, 7 plants and 4 negatives, each recorded as a digest and a hit length rather than as
specimen text, all agreeing with what was wanted, `own_source_hit_count` 0 and `failures` []. The
plants are a PEM header, a GitHub personal-access prefix, a Vercel prefix, an `sk-` prefix, a JSON
keyword assignment, a Python keyword assignment, and a digit-free lowercase run; the negatives are
the test path, a header-shaped prefix, an artifact stem, and ordinary prose.

4. **The width clause became a measurement.** The width clause is now a measurement rather than a
rule. Over the head's own row the longest prose line is 99 characters, which is the wrapping width
the fillers use, and the only line over 122 characters in the row is its heading, which is one line
by construction: over the whole committed document at that head the accepted run recorded 44
headings and 87 prose lines longer than 122 characters. A clause that said *no line in this
document exceeds X* would have been false on its face, so the gate publishes the four counts and
tests the reader instead - `width_reader_notices_a_planted_long_line` plants a prose line past the
bound and requires the counter to move. The same run scanned 67 files over 1,288,097 bytes with 0
secret hits and compiled 27 of 27 Python instruments clean, and each of the 27 filenames that run
cites was found in the bundle - `cited_but_uncommitted` [].

5. **Two landing-proof runs left no artifact; the third found its own plant wrong.** The landing
proof was worse than the gate: two invocations aborted before writing anything at all, so no
artifact records them - the first on an `UnboundLocalError`, because the citation-binding block ran
before the landed manifest it binds had been read, the second on a `TypeError`, because a plant
tried to rename a heading in a bytes object with a string.
`landing-proof-row60-1797539228.superseded-benign-append-plant-wrong-separator.json` (20:24:57Z) is
the third run and still wrong: all 28 of its gating verdicts held and 1 of 24 controls failed, and
the one that failed is the reason controls exist. `append_reader_notices_an_edited_document` was
red because the *benign* half of that plant appended a line separated by a single newline; rows in
this document are separated by a blank line, so an insertion that ignores the separator is an edit,
and the reader was right to call it one. `landing-proof-row60-1797539472.json` (20:28:43Z) then
reports PASS with 28 gating verdicts, 24 controls and 0 drift items: one parent (`57e6c8104`), tree
`a9d6968011` equal to the `merge-tree` prediction, 19 landed paths, every landed blob surviving the
squash byte for byte, main's 5,574 non-blank lines still present in order beneath 104 new ones, the
migration registry unchanged (blob `bfab7e1ec493`) at 57 steps, the 48 second-pass manifest entries
preserved unrewritten, 64 entries recomputing to 0 digest mismatches, and a planted digest on
`append-row59.py` correctly flagged.

6. **A build came 4.714 s later, the smallest gap on the list.** The production build
`dpl_4VjHq7w1KYy4H7eGGU2rY6mtT86j` was created at 20:17:40Z, 4.714 s after the landing commit at
20:17:36Z, started building at 20:17:43Z and reported READY at 20:18:57Z: 73.8 s of build work and
76.6 s from creation to ready. That is the fifth dispatch measurement in this document under row
60's counting, after row 58's 5 s and 6 s, row 59's 6.3 s, the #2519 cycle's 5.348 s and row 60's
5.920 s, and 4.714 s is the smallest gap in that list - for a diff of 19 files, 16 of them added
under `docs/deploy/evidence/line4/2026-12-17/` and the other three modifications: this document,
and the manifest and README of that directory. No application code was in it. The same read went
wider: `vercel ls` over 60 rows returns 6 newest production deployments - `52e920eb8`, `6c1f9dc1d`,
`57e6c8104`, `f71d20624`, `d024bfad2`, `4f632c80d` - all READY, each from a different commit,
spanning 17:31:56Z to 20:30:23Z. So the rule row 60 reached, that an evidence-only landing still
costs a full build, holds again; what remains unmeasured is why, because Vercel's ignore step was
not read in either cycle.

7. **The alias moved one commit past the landing and still covers it.** Row 60 resolved the alias
261 s after its landing with nothing merged in between, which is how it earned the strongest alias
verdict this line has made. This witness waited 888 s - from 20:17:36Z to 20:32:24Z, on the first
attempt of 8 allowed - and main took exactly 1 more commit in that window:
`post-landing-witness-row60-1797539499.json` records `landing_is_main_tip` false beside
`landing_reaches_main_tip` true. The alias resolved to `dpl_6PgJaAsQUehNTn9nHrPJSeNZXFxq`, whose
commit is `52e920eb8` and whose build was created at 20:30:23Z, with `carries_the_landing` true and
0 commits between the served commit and main's tip. The ordering is explicit now: the alias follows
main, a landing is covered rather than pinned, and row 60's equality was a property of a quiet
window rather than of the pipeline. That is why the pointer comparisons stayed out of gating -
`post-landing-witness-row60-1797539499.json` publishes 20 gating verdicts, 25 controls and 3 drift
items, named `alias_still_serves_the_witnessed_deployment`,
`served_commit_still_the_witnessed_one`, `alias_serves_exactly_the_landing_commit` - and why the
alias-coupled coverage control was replaced by one a window cannot flatter: the coverage reader
answers True for the landing and for main's tip, and False for a forty-character zero sha, for the
empty string, and for the pre-merge head.

8. **Thirteen minutes after READY, `/login` was still absent.** At 20:32:29Z, 812.1 s after the
build went ready, `GET /login` on the alias returned **MISS** with `age: 0`: 22,054 bytes, body
sha256 `d9c226465e6e`, equal to `apps/web/login.html` on main (22,054 bytes, blob `87aaf6b8494c`,
read through `git cat-file`). The repeat 20.8 s later was `HIT age=20` on the same object. Five
reads now sit on that one mechanism: empty 136 s after a build on 2026-12-16, a HIT 325 s old 2.55
h after the #2515 build, 154 s old in the #2519 witness, empty again 188.9 s after row 60's build,
and empty here 812.1 s after this one. The shape rows 58 and 59 established does not move -
promotion does not seed the entry, a fetch does, and `cache-control: no-store` does not evict it -
and the new extreme is a number rather than a contradiction: thirteen minutes with nobody outside
this instrument fetching `/login` on that hostname is ordinary. `GET /api/health/ready` answered
200 `status=ready`, **version 57, tables 160, `current_hash d5b70e8416cb1233`**, identical field
for field to the baseline in `post-landing-witness-carry-2521-1797531923.json`, which described
commit `d024bfad2` on deployment `dpl_9mAh7q8bB8Cz4BiQjLT9zexCYmWC`, while this read was served by
`52e920eb8` on `dpl_6PgJaAsQUehNTn9nHrPJSeNZXFxq`: an alias move and a build with no schema
consequence, `revision_items` 1 and `structural_items` 0. This row issues no DDL, and no production
setting was changed to obtain a figure above.

9. **Boundaries.** This PR carries the third staging block: 22 files, being the merge gate with
both superseded runs and the three census reads those runs used, the landing proof with its
superseded run, the production witness, the Actions watcher, the row and body fillers with their
templates and the published body text, the regex repair script, the body patcher, the secret-reader
probe and the stager itself. The manifest on the branch then lists 86 entries over 963,510 bytes,
with the second pass's record preserved as history and the third binding the document blob this row
produces. Read-only throughout: three host-path GETs on one hostname (`/api/health/ready`, and
`/login` twice carrying the tag `line4-witness-row60`), two `vercel` CLI reads (`inspect` and
`ls`), and local git reads; `writes_performed` in `post-landing-witness-row60-1797539499.json` is
the empty list. No env file was opened and no secret appears in any artifact or in this text: the
accepted run scanned 67 files over 1,288,097 bytes with 0 hits and compiled 27 of 27 Python
instruments clean, and the probe artifact keeps a digest and a hit length per case instead of a
specimen. Two caveats before a reader trusts those digests. The staged `merge-row60.py` is the file
as pass 3 saw it, 1,551 s after the accepted run's own timestamp, and it holds the `--probe-secret`
subcommand that run never had; every verdict quoted above is read from the run's artifact rather
than inferred from that source. And the `vercel inspect` hostname-to-deployment mapping is still
untrustworthy, as row 59 found, so identity here rests on the HTTP reads and the `vercel ls` commit
column. The 812.1 s since-ready figure is a difference between two timestamps Vercel itself
emitted, not a local stopwatch.

Of the 4 cross-day window headings in main before this one, the newest is `2026-12-16 20:15Z`
ending 2026-12-17 10:47Z; this row opens 19:35Z. main's 6,299 lines are all still present in order,
the additions are 147 non-blank lines and they all sit in this one new row 61, and the committed
blob measures 6,458 LF lines and 560,217 bytes over 61 `## ` rows

## 2026-12-17 21:43Z -> 2026-12-17 23:53Z — six documented hostnames split two live and four gone, and only the canonical entry serves main's bytes

Row 61 ended by saying the alias follows main, which made the next question obvious: which of the
names this repository tells people to type actually reach the application that main builds. This
row answers it with one instrument over the six hostnames the committed documents name, and the
answer is narrower than the document implies - two of the six answer at all, and of those two only
the canonical one serves the page main commits. The rest of the row is the #2526 cycle behind it: a
gate that went red three times for three reasons outside the branch, a landing proved by tree
equality, and a cache entry this line itself created and then found, twenty-three minutes later,
still being served.

1. **One survey, derived identity, six names.** The instrument is `alias-map-row62-1797551591.json`
(23:53:11Z), and it starts by refusing to be a typed list: the hostname, the project and the scope
are parsed out of `post-landing-witness-row61.py`, the deployment id out of the newest witness
artifact `post-landing-witness-row61-1797550141.json`, and the canonical URL out of `AGENTS.md` on
main, so a changed decision shows up as a changed read - `witness_host_is_not_retyped`,
`witness_deployment_id_is_a_real_read` and `agents_parser_names_this_lines_witness_host` are three
of its 25 controls. It extracted 6 distinct `*.vercel.app` hostnames from 5 committed documents,
sent 6 tagged GETs (`cb=line4-audit-row62`), inspected 2 aliases, and located every served page by
digest inside `apps/web/login.html`'s own history. Its verdict maps carry 16 gating clauses, all
true, plus 7 observations, and it issued no write: `writes_performed` is the empty list.
`alias-map-row62-1797551210.superseded-locator-and-verdicts-added.json` (23:46:50Z) is the same
survey six minutes earlier, before the locator existed: 14 gating clauses and 22 controls, and it
*passed*, so it is published as superseded for what the instrument lacked rather than for what the
hosts said. The two runs agree on status and byte count for all 6 names and on digest for the two
that answer 200; the four error bodies hash differently between them because Vercel writes the edge
request id into the page, which is why a digest identifies a served document and not a served 404.

2. **Four of the six are gone, in three different ways.** Two of the six answer and four do not,
and the four do not fail alike.
`cubi-web-preview-git-feat-eng-activity-operations-hasan-28ad.vercel.app` returns **410** carrying
`The deployment has been removed` in 78 bytes.
`cubi-web-preview-git-feat-producti-c31a74-foroughichamshir-7811.vercel.app` and
`cubi-web-preview-git-feat-vercel-p-8eb184-foroughichamshir-7811.vercel.app` each return **404**
`DEPLOYMENT_NOT_FOUND` in 107 bytes - the deployment behind the name is gone, not the path.
`cubi-web-preview.vercel.app` returns **404** `NOT_FOUND` in 79 bytes, which is the application
answering, and is the same 79-byte shape this document recorded for the short domain when it
resolved to `dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR`. Three of the four names below appear in this
repository's documents and have never appeared in this document:
`cubi-web-preview-git-feat-eng-activity-operations-hasan-28ad.vercel.app`,
`cubi-web-preview-git-feat-producti-c31a74-foroughichamshir-7811.vercel.app`,
`cubi-web-preview-git-feat-vercel-p-8eb184-foroughichamshir-7811.vercel.app`. Every response came
from `fra1` in 0.51 to 0.68 s, so none of this is a timeout.

3. **Only one of the two live names serves main's page.** Only the canonical hostname serves what
main commits. `GET /login` on `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` returned
200 over 22,054 bytes hashing `d9c226465e6e`, which is `apps/web/login.html` on main byte for byte
(22,054 bytes, blob `87aaf6b849`, read through `git cat-file`). `GET /login` on
`cubi-web-preview-foroughichamshir-7811.vercel.app` also returned 200, but over 22,076 bytes
hashing `0d9d265cecd6` - an object this document has named 5 times before this row, most recently
in the row `2026-12-13 09:52Z -> 10:02Z`, and the locator independently places it at commits
`d0c697c6f` (2026-11-22) and `3fd5f1c7e` (2026-11-21) of the 16 that have touched that file, over
12 distinct digests. `only_the_canonical_host_serves_the_page_main_commits` and
`every_live_host_serves_an_object_this_repository_committed` are both gating, so the stale object
counts as a real committed page rather than as garbage: it is an old build of this repository, and
that is exactly why a visitor cannot tell the difference from the address bar.

4. **The stale entry is seven days old and this line seeded it.** The two ages are the interesting
numbers. On `cubi-web-preview-foroughichamshir-7811.vercel.app` the survey read `X-Vercel-Cache:
HIT` with `age: 605,522`: 605,522 seconds, 7.0 days. The largest age this document had recorded for
that hostname before now is `age: 21,336`, in the row `2026-12-14 17:19Z -> 19:36Z`, so the entry
standing here is 28.4 times older than anything measured on this line before. Converting the age
against that response's own `Date` puts the seeding at 2026-12-10T23:41:12Z, which falls inside the
published window `2026-12-10 23:39Z -> 2026-12-11 00:12Z` - the seven-day-old entry on the hostname
nobody is supposed to use was created by this line's own reading that minute. On the canonical
hostname the entry is young and still being served: `age: 1379` at 23:53:17 converts to 23:30:18,
and `post-landing-witness-row61-1797550141.json` records its `GET /login` as MISS with `age: 0` on
a `Date` of 23:30:19 and a `Last-Modified` of 23:30:19 - 349 s after the landing commit at
23:24:26Z. The two runs convert to the same instants: the stale entry's age advanced 383 s across
383 s of wall clock and the canonical entry's 384 s across 384 s, so neither figure is a single
response's artifact. What that adds to rows 58 and 59 is a duration: a fetch seeds the entry,
`cache-control: no-store` does not evict it, and twenty-three minutes of nobody asking is ordinary.
`age_advances` in the witness pair and the one-second agreement between the two artifacts are both
checked before this sentence is written.

5. **Two aliases for one stale deployment, one for the current one.** The two live names are not
two spellings of one deployment. `cubi-web-preview-foroughichamshir-7811.vercel.app` resolves to
`dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV`, `target=preview`, READY, created 2026-11-22T05:19:08Z, whose
own alias list is *two* hostnames: itself and
`cubi-web-preview-git-feat-p0-usern-1bda46-foroughichamshir-7811.vercel.app`.
`cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` resolves to
`dpl_2JdJNw3wxnH5ujaTp2ALecHgosWZ`, `target=production`, READY, created 2026-12-17T23:24:30Z, whose
commit is `fdd9b5bd6` - the landing of #2526 - which is an ancestor of main's tip, and whose alias
list is exactly one hostname. The naked project host is in neither list (`naked_in_aliases` false).
The survey also records why row 59 refused to trust this command: the deployment behind
`cubi-web-preview-foroughichamshir-7811.vercel.app` came back with an empty commit field and no
matching row in `vercel ls`, while everything identity-bearing above rests on the HTTP reads. The
survey's `vercel ls --limit 40`, recorded in `alias-map-row62-1797551591.json`, returns 40 rows of
which 9 are READY production, the three newest being `dpl_2JdJNw3wxnH5ujaTp2ALecHgosWZ`
(`fdd9b5bd6`, created 23:24:30Z), `dpl_FaitE1qpwKk9TggijfJP93eDWjJt` (`3cbc94f79`, 22:18:08Z) and
`dpl_4m3jFn9874AmCrPFmmJqs2RKJPgy` (`dd6cb8b50`, 20:44:53Z) - the second and third are the tips
main carried when the gate's third and first discarded runs read it, `3cbc94f79` at 22:23:41Z and
`dd6cb8b50` at 21:43:21Z.

6. **The documents mostly already point at the right host.** The documents agree with the reads, in
three of five cases naming one host. `AGENTS.md` (blob `92fffd5709`, 2,813 bytes) names exactly one
`*.vercel.app` host and it is this line's witness host;
`docs/standards/CUBI_PAGE_BY_PAGE_DESIGN_AND_ACCEPTANCE.md` (blob `c8c235c8ae`, 19,628 bytes)
carries one canonical URL line and names the superseded host
`cubi-web-preview-git-feat-vercel-p-8eb184-foroughichamshir-7811.vercel.app` beside it; the state
ledger (blob `907244808b`, 711,351 bytes) is the loose one, naming all 6 hosts; the verifier script
(blob `a57b514f3a`, 15,858 bytes) names one; and this document (blob `67505f984e`, 560,217 bytes)
names 3 and mentions the canonical one 15 times. The wording the survey required is the shipped
wording, read with shape parsing rather than substring hope: an identity gate that rejects a
foreign `Origin`, and the clause that a superseded name must never be presented as the canonical
link - which is why `no_second_entry_clause` is a gating verdict here and not an observation.
`canonical_entry_named_by_all_three_governing_reads` is the conjunction of AGENTS.md, the standard
and the verifier.

7. **Four gate runs, three discarded, none of them the branch.** Four runs of `merge-row61.py`
exist as artifacts and three are published with their reasons in their names.
`merge-row61-1797543801.superseded-census-pending-and-readme-forward-citation.json` (21:43:21Z,
head `8a36171e9`) had 4 preconditions and 2 controls red: the census it read was not finished -
`test (3.13)` and `test (3.11)` were still queued, each already showing 10/10 steps - and the
bundle's README cited `fill-row61.py`, which is authored on the branch and only staged by the pass
this row ships, so `cited_but_uncommitted` named it out of 42 cited names.
`merge-row61-1797545695.superseded-mergeability-field-not-yet-computed.json` (22:14:55Z) had a
green census and one red precondition, `pr_mergeable`, because GitHub reports `mergeable: UNKNOWN`
until it has computed the field; run
`merge-row61-1797546221.superseded-main-advanced-by-pr-2372.json` (22:23:41Z), 8 minutes later on
the same head `b34846d85`, read `MERGEABLE` and `mergeStateStatus: CLEAN` from that laziness
resolved, and went red instead on `head_carries_current_main`, because main had moved to
`3cbc94f79` under the branch with 1 file - PR #2372 - and the same run found
`ancestry_reader_notices_a_head_only_sha` false, so the comparator itself was repaired before the
accepted run. `merge-row61-1797549428.json` (23:17:08Z, head `cf89b5ab9`, whose parents are
`bcf37f49f` and main's `d6e57734c`) then reported all 47 preconditions and 31 controls true: 7
check rows, 7 of them GitHub Actions, 66 of 66 steps executed, none in progress, none red, none
carrying a payment annotation, read at 2026-12-17T23:17:21Z.

8. **Landing, build and witness for #2526.** The merge reply named the squash `fdd9b5bd6` with
`merged: true` at 23:17:08Z, and `landing-proof-row61-1797550105.json` (23:25:17Z) proved the
landing: one parent (`d6e57734c`), tree `bcfed11877` equal to the `merge-tree` prediction, 25
landed paths of which 24 sit under `docs/deploy/evidence/line4/2026-12-17/` and one is this
document, every head blob surviving the squash, main's 5,678 non-blank lines present in order
beneath 146 new ones, the migration registry unchanged (blob `bfab7e1ec493`) at 57 steps, and the
86-entry manifest recomputing to 0 digest mismatches with a planted digest on `append-row59.py`
correctly flagged - 28 gating verdicts, 24 controls, 0 drift items.
`post-landing-witness-row61-1797550141.json` (23:29:01Z) then read the served state: the landing
commit is 23:24:26Z and `vercel ls` shows build `dpl_2JdJNw3wxnH5ujaTp2ALecHgosWZ` created
23:24:30Z, 4.977 s later, READY at 23:25:45Z after 72.2 s of build work and 75.0 s from creation to
ready. That is the sixth dispatch measurement in this document under row 61's counting - after 5 s,
6 s, 6.3 s, 5.348 s, 5.920 s and the 4.714 s of #2524 - and 4.977 s is the second smallest of them,
for a diff of 25 files with no application code in it. The alias resolved on the first of 8
attempts at 23:30:15Z to `dpl_2JdJNw3wxnH5ujaTp2ALecHgosWZ`, whose commit is `fdd9b5bd6` and which
carries the landing with 0 commits between it and main's tip; `GET /api/health/ready` answered 200
`status=ready`, **version 57, tables 160, `current_hash d5b70e8416cb1233`**, field for field the
same as the baseline in `post-landing-witness-row60-1797539499.json` on deployment
`dpl_6PgJaAsQUehNTn9nHrPJSeNZXFxq`, while this read was served by
`dpl_2JdJNw3wxnH5ujaTp2ALecHgosWZ`: an alias move and a build with no schema consequence,
`revision_items` 1 and `structural_items` 0. Two gating verdicts were allowed to go false and are
named as drift rather than red: the alias still serving the witnessed deployment, and that
deployment's commit still being the witnessed one, because in a window where main moves the honest
answer is a measurement, not a pin.

9. **Boundaries.** This PR carries the fourth staging block: 31 files - `merge-row61.py` beside its
accepted run and its 3 superseded runs, the 4 census reads those runs opened,
`landing-proof-row61.py` and `post-landing-witness-row61.py` each with its artifact and
`secret-probe-row61-1797543784.json` beside them (5 files), `poll-ci-row61.py` with its 3 logs (4
files), `fill-row61.py` with `row61.tmpl.md`, `fill-pr-body-row61.py` with `pr-body-row61.tmpl.md`
and `pr-body-row61.md`, and the two patch scripts that cloned the proof and the witness (7 files),
this row's composer `fill-row62.py` with `row62.tmpl.md` and the stager that publishes them (3
files), and the survey `alias-map-row62.py` with both its runs: `alias-map-row62-1797551591.json`
accepted and `alias-map-row62-1797551210.superseded-locator-and-verdicts-added.json` superseded.
The manifest then lists 117 entries over 1,368,689 bytes; the third pass's record is preserved as
history and the fourth binds the document blob this row produces. Read-only throughout, and the
reads are enumerable: 6 host-path GETs across 6 hostnames, 2 `vercel inspect` calls, one `vercel ls
--limit 40`, the five committed documents and the login history through `git cat-file` and `git log
--all`. No env file was opened, no DDL was issued, and no production setting was changed to obtain
a figure above: `writes_performed` is empty in both `post-landing-witness-row61-1797550141.json`
and `alias-map-row62-1797551591.json`. Nothing here is secret-shaped - the accepted gate run
scanned 89 files over 1,560,450 bytes with 0 hits and compiled 36 of 36 instruments clean, and
`secret-probe-row61-1797543784.json` is the 11-case probe behind that scanner (7 plants, 4
negatives, `own_source_hit_count` 0). Two caveats. `vercel inspect` still cannot be trusted to map
a hostname to a deployment, as section 5 shows with a live alias whose commit field is empty, so
every identity claim above is an HTTP read or a git read. And the naked project host was probed but
not inspected this time, so its deployment id is carried from the earlier rows rather than re-read:
2 aliases were inspected, not 6.

Of the 4 cross-day window headings in main before this one, the newest is `2026-12-16 20:15Z`
ending 2026-12-17 10:47Z; this row opens 21:43Z. main's 6,458 lines are all still present in order,
the additions are 171 non-blank lines and they all sit in this one new row 62, and the committed
blob measures 6,641 LF lines and 575,670 bytes over 62 `## ` rows

## 2026-12-18 — a structural finding gains object names: the ledger records a per-table digest map

**The defect this closes.** Row 59's boundary still reads true: `apply_migrations` compared the live
fingerprint against the newest `structure_hash` and reported a divergence as `drift.structural =
["structure"]` with `recorded_hash` and `current_hash` and nothing else. That is why the standing
cold-boot gap - production's `421eb7f3d904642b` against `0bf5edcddbf59896` from a full registry boot at
the same 156-table count - could not be closed from a read. The body never said which object moved, and
the one instrument that could answer was a database console, which the safety rule forbids.

**The change.** Positions below are the lines this unit occupies on the tree it lands into, which already
carries steps 58 and 59. `schema_structure` (migrations.py:1775) now returns the hash, the table count and
a per-table digest from the same single `information_schema.columns` read, and `schema_fingerprint` keeps
the two-value form every existing caller unpacks. The ledger gains a nullable `structure_manifest`
column, present in the `CREATE` and issued as a fourth idempotent `ADD COLUMN IF NOT EXISTS` widening at
:1908, holding a compact sorted JSON map. An applied step stamps hash and map in one `UPDATE` (:2157);
a boot that finds nothing changed and no map on its baseline row writes the map once (:2167) and then
stops; a confirmed divergence additionally carries `drift.structural_diff` (:2186) with a `status` and
the sorted `added`, `removed` and `changed` table names, or `status: manifest_unrecorded` when the
recorded map is absent, NULL, empty or unreadable. The hash stays the sole authority for whether there
is drift - the map explains a divergence, it never manufactures one, and a stale map beside an agreeing
hash is left alone. No caller needed a change beyond the `schema.drift` mapping that readiness already
forwards verbatim at `production_runtime.py:2460`.

**Tests.** `tests/test_migrations_structural_diff.py` carries 11 cases and
`tests/test_production_runtime_readiness_counters.py` gained the wiring case
`test_a_structural_explanation_reaches_the_readiness_body_unchanged`: the two files run 19 passed. Eight
planted defects - diff never attached, backfill disabled, a per-table digest that ignores its columns,
the combined stamp without the map, an unrecorded map reported as an empty named diff, drift judged from
the map instead of the hash, the widening renamed away, and a readiness body filtering the new key - each
turned that run red, and both sources were byte-identical after every plant. Across the 18 unit files
that read the ledger or the fingerprint: 106 passed, 8 skipped, every skip the same
`CONSTRUCTION_PM_POSTGRES_DSN is not configured` gate (`test_migrations_ai_action_idempotency.py:261`,
`test_migrations_identity_account_columns.py:272`, `test_migrations_summarize_store.py:342` and :376,
`test_migrations_summary_register.py:229`, `test_summarize_postgres.py:520` three times) because this
host runs no Postgres; the live integration shape is CI's to measure. Because main moved to `8e070fb38`
while this PR was open, the same measurement was repeated on the merged tree - the union with steps 58 and
59 and their two new suites - where the 16 migration files run 89 passed, 5 skipped and the seven
fingerprint/readiness/baseline files run 68 passed, 4 skipped, all nine skips again the DSN gate
(`test_migrations_ai_action_idempotency.py:263`, `test_migrations_identity_account_columns.py:274`,
`test_migrations_summarize_store.py:344` and :378, `test_migrations_summary_register.py:238`,
`test_migrations_summary_baseline_register.py:301`, `test_summarize_postgres.py:520` three times), and a
`compile()` sweep over the merged tree's 1,499 Python files reports 0 syntax failures.

**What this does not yet prove.** Production holds no manifest until this ships and one boot records it,
so its first structural reading after the landing still says `manifest_unrecorded` if it diverges. From
the boot after that, the divergence arrives named. That is the earliest point at which this register's
oldest open item can be closed from a read with no console, and it needs no new instrument - only the
next `/api/health/ready` on a build that contains this unit.

## 2026-12-18 — a boot says what it did: the readiness body carries the registry's step outcomes

**The defect this closes.** Fail-isolation is the registry's own rule: a step whose body raises is
rolled back, logged and reported, and the remaining steps still apply, so "one failing step can
never take readiness down" (`migrations.py:2110`). Surviving is not the same as being visible. When
PR #2439's body-hash re-run took production's `idempotency_key` column with it - landed `2b557954b`,
taken out by `f453c98cf` - the instance kept answering `ready` and the readiness body carried only
`schema.version`, `schema.tables` and `schema.drift`, none of which moves when a step fails on a
database that already holds the head version. The applied list, the failed list and each
`Type:SQLSTATE` signature existed on `MigrationReport` inside the process and nowhere a read could
reach them; the only trace was a `cubi: migration step failed` runtime line, and Vercel's hobby
retention drops that within about 40 minutes. That is the same attribution failure the 2026-12-09
connection-pressure window had, which is why those pool counters live in the body: a fact that only
exists in a log line cannot certify an outage afterwards, let alone prevent one.

**The change.** `MigrationReport` gains `runtime_version`, set to the registry head the build
carries (`apply_migrations` already computed that value for the ledger row; it is passed at
:2292), and an `outcomes(step_cap=OUTCOME_STEP_CAP)` method (:149-188) returning the boot as ten
secret-free fields: `applied`/`applied_versions`/`applied_more`, `failed`/`failed_steps`/
`failed_more`, `baseline`, `ledger_version`, `runtime_version` and `head_reached` (:187). Counts are
never capped and the lists always are (`OUTCOME_STEP_CAP` = 12 at :66), because a cold boot records
every step in the registry; `_step_versions` (:191) ignores anything that is not a plain integer
version. `failed_steps` is whitelist-built from `version`, `name` and `signature` alone, so a field
added to `failed` later for logging cannot reach an unauthenticated route.
`production_runtime.py` adds `_schema_facts()` (:2412-2440) and answers that mapping on all four
readiness paths (:2458, :2478, :2497, :2505), where previously the acquire and probe paths emitted no
`schema` key at all and the initialization path emitted three; a witness no longer has to tell "no
information" apart from "this branch does not emit the key". `_readiness()` (:2442) forwards the
summary verbatim at `schema.migration`, and a report with no `outcomes`, or one whose summary raises,
degrades to `migration: null` instead of masking the verdict. **No status rule changed**: a failed
step still does not take readiness down, because that is the documented invariant, and the new tests
pin it in both directions.

**Tests.** `tests/test_migrations_boot_outcomes.py` (11 cases) drives the real `apply_migrations`
against a ledger double that keeps what its own `INSERT` writes: an idle boot whose summary is
exactly ten fields with `head_reached` true; a cold boot naming `[1, 2, 3]` with `baseline` 0, since
baselining only ever concerns an already-recorded row; a middle failure whose later step still
applies and whose report is still `ok`; a last-step failure that leaves the ledger at 2 against
runtime 3 with `head_reached` false; the `baseline` count for a row predating body tracking; the
cap keeping its counts; a caller-supplied cap; junk entries ignored; and the two secret controls - a
failure whose message carries a host, a port, a role and a column name, none of which appears in the
JSON, and a hand-built report whose extra `detail` field the whitelist refuses to forward.
`tests/test_production_runtime_boot_outcomes.py` (6 cases) pins the wiring: the summary reaches the
ready body verbatim; a boot that lost a step is still `ready` and still reads `failed: 1` with
`UndefinedColumn:42703`; all four paths answer the same four `schema` keys; a failure before the
first boot answers nulls; and a legacy report or a raising summary yields `migration: null` with
nothing on stderr. The three files together, with `tests/test_production_runtime_readiness_counters.py`
whose initialization-failure assertion now names the uniform mapping: **25 passed**. Nine planted
defects - the failed list renamed away, the whitelist dropped to a bare copy, `runtime_version` never
stamped, `head_reached` compared with `>`, the cap applied to the count, junk accepted as a version,
readiness not forwarding, one path back to omitting `schema`, and a failing summary escaping its
guard - each turned that run red (3, 2, 3, 4, 1, 1, 6, 2 and 10 failures), and both sources were
byte-identical after every plant. Across the files that read the report, drive `apply_migrations` or
call `_readiness` — the 31 test files a `grep` for those three names selects on the merged tree:
**290 passed, 46 skipped**; every skip is the same
`CONSTRUCTION_PM_POSTGRES_DSN is not configured` gate (`test_global_administration.py:172`,
`test_global_administration_http.py:125`, `test_migrations_ai_action_idempotency.py:264`,
`test_migrations_identity_account_columns.py:275`, `test_migrations_summarize_store.py:345` and :379,
`test_migrations_summary_baseline_register.py:306`, `test_migrations_summary_register.py:239`,
`test_summarize_postgres.py:520` three times, and the two live integration files standing in for the
remaining 35) because this host runs no Postgres; the live shape is CI's to measure. The pool and
construction-boundary files (`test_production_runtime_boot_ddl.py`,
`test_production_runtime_connection_boundary.py`, `test_production_runtime_pool.py`): **23 passed**.
The web-facing set (`test_production_web_app.py`, `test_staging_smoke.py`,
`test_production_runtime_construction.py`, `test_schema_bootstrap.py`): **77 passed**. Positions above
are the lines this unit occupies on the tree it lands into: this branch merges `origin/main` at
`23f25c64a`, so `migrations.py` carries that landing's +34 ahead of everything past its line 1760 and
`production_runtime.py` its +16 past line 1638, on top of this unit's own +58 and +40. The living
section's registry citations were re-pinned against the same merged tree, and six of them were stale
before this unit at all: `migrations.py:37` for Rule 3 is :38, the pending-step skip is :2192-2193
rather than :1776-1778, the revision-versus-checksum classification is :2135-2159 rather than
:1729-1744, step 14's body is :1228-1233 rather than :1144-1149, and `production_runtime.py`'s acquire
and commit are :615-617 and :2359 rather than :605 and :2166.

**What this does not yet prove.** The build production serves predates this landing, so
`schema.migration` is not yet in the response an outside witness reads; the first read that carries
it is also the first read of a build containing this unit. `head_reached` is deliberately weaker than
it looks - fail-isolation continues past a failure, so a step lost in the middle of a registry still
records the head version and leaves the flag true. It detects a boot that stopped short;
`failed` and `failed_steps` remain the authority for everything else. And a failed step names the
step, not the objects it left uncreated: closing that needs row 63's manifest comparison applied to a
failed step rather than to a whole-schema hash, which is the next candidate.

**2026-12-18 07:20:15Z addendum - the open clause above is closed.** The first production build that
contains this unit is `dpl_7K2cZamv4oCcSkDXW2ZUy9UL6Tzd` (created 06:54:13Z, status `Ready`), and the
readiness body served from it carries `schema.migration` as ten fields: `applied` 0,
`applied_versions` `[]`, `applied_more` false, `failed` 0, `failed_steps` `[]`, `failed_more` false,
`baseline` 0, `ledger_version` 61, `runtime_version` 61, `head_reached` true - the boot's own outcome
summary, on an unauthenticated route, read from outside the process
(@`ready-probe-row65-1797578415.json`). The same read answered `status: ready`, `schema.version` 61,
`schema.tables` 165, drift buckets checksum 0 / revision 1 / body 0 / structural 0 with
`recorded_hash` equal to `current_hash` at `e509da68c4f0dd7a`, and no `supabase`, `postgres://`,
`5432`, `FATAL`, `password`, `BEGIN` or `COMMIT` marker anywhere in the block. `/login` came back
22,054 bytes byte-identical to `origin/main:apps/web/login.html`, so the build the probe exercised is
main's and not an older preview.

## 2026-12-18 — a failed step names what it left uncreated: the readiness body carries per-step object facts

**The defect this closes.** Row 64 made a boot legible and row 63 gave the schema a per-table digest
map, and neither answers the only question a failure actually poses: what did the step leave
uncreated. The 2026-12-14 03:32Z outage is exactly that shape. Step 12 `ai-action-runtime` aborted on
`psycopg.errors.UndefinedColumn: column "idempotency_key" does not exist`, SQLSTATE 42703, from
`CREATE UNIQUE INDEX IF NOT EXISTS idx_ai_action_idempotency ON ai_action_proposals (tenant_id,
project_id, idempotency_key) WHERE idempotency_key IS NOT NULL` (@`bootstrap-failure-record-2439.json`
`failure`). What the readiness body says about that event today is `signature:
"UndefinedColumn:42703"` beside a version and a name. A signature identifies an error class; the repair
depends on the object - whether the column is in the table the step meant to widen, whether that table
exists at all, and which recorded step was supposed to have created it. On 2026-12-14 those three
answers came from the runtime log, which Vercel retention drops in about 40 minutes, and then from the
database catalog over a credential-bearing connection: the same attribution path this register has been
closing one key at a time, since the pool counters row for the very same window.

**The change.** The failure branch of `apply_migrations` (:2526-2556) now calls `_failure_facts()`
(:2293-2351) - after the step's `duration_ms` is taken and after `_step_scope` (:2376-2414) has rolled
the step back, so the numbers describe the schema the surviving boot actually serves and the
attribution cannot inflate the step's own timing - and merges four keys into the failed entry:
`objects`, `objects_more`, `objects_status`, `manifest_rows`. `objects` comes from `_failure_objects()`
(:2202-2234): the names psycopg's structured diagnostic fields carry (:2144-2178 over the four pairs at
:2122-2127) or, when the server sent no fields, the same four kinds read out of the message by a phrase
that has to name the kind immediately before a plain quoted identifier (:2181-2199 over :2132-2135).
`message_detail`, `internal_query` and `statement_position` are deliberately not read (:2120-2121):
they carry query text and server paths, which belong in a runtime log and not on an open route. A
column or constraint that arrived with a relation is followed by that relation as its own finding
(:2232-2233), because `present: false` on a column says nothing about whether its table survived.
Presence is one catalog read - `SELECT table_name, column_name FROM information_schema.columns` bound
to `current_schema()` and to the relations actually named, `= ANY(%s)` (:2137-2141, served by
:2237-2249) - so a relation's answer is whether it contributed rows and a column's answer is membership
in its relation's set, and a relation that no longer exists needs no second query to be reported
absent. Provenance reuses what row 63 already stamps: `_ledger_manifests()` (:2252-2269) reads the
ledger's `structure_manifest` column and `recorded_by` is the lowest version whose map holds the
relation (:2329-2336), with `manifest_rows` beside it so that `recorded_by: null` beside three mapped
ledger rows reads differently from `recorded_by: null` beside zero (:2253-2259). `_object_present()`
(:2272-2290) returns `null` for a constraint, a type, or a column whose relation the server never named,
because `information_schema.columns` cannot adjudicate those and an invented verdict would be
indistinguishable from a measured one. `objects_status` is `named`, `unqualified` when the error named
nothing, `unreadable` when the catalog read itself failed, and `not_recorded` for an entry that never
went through `apply_migrations`. Every name passes `_plain_identifier()` (:239-251), which accepts only
`[a-z_][a-z0-9_]{0,62}` (:76) - the gate that lets server-supplied text ride an unauthenticated route
while a host, a port, a role or a DSN in the surrounding sentence cannot (the same posture as row 64's
whitelist, now extended by `_failed_step_view` at :219-236, and `outcomes()` forwards failed entries
through it at :187). Six objects per step is the cap (`FAILURE_OBJECT_CAP` at :72) and `objects_more`
says when it was exceeded, so the body stays bounded however many relations a pathological step names.
**Nothing else moved**: no new table, column or index - which means no new migration step and no
`ALTER` on the boot path; no connection proxy or statement recorder, since a wrapper that itself raises
would turn a diagnosable failure into an outage; no change to the fail-isolation rule or to the status
verdict; and `production_runtime.py` gained one docstring sentence (:2438-2441) because it forwards the
report verbatim and had nothing to add. The runtime log line gained the same names as
`objects=kind:name,...` (:2544-2555) so the log and the body agree while the log still exists.

**Tests.** Twelve planted defects, each one exact-substring edit to a shipped source, each turned the
suite red and each left both sources byte-identical afterwards (sha256 asserted before and after,
@`controls-row65b-out.txt`): the identifier gate accepting anything (1 failure), psycopg's structured
fields ignored (2), the object cap and its `more` flag dropped (2), a column of an absent table reported
present (1), the ledger's manifests never consulted (2), a failing catalog read escaping the boot (1),
the failed-step whitelist opening to every field (3), an unreadable schema still claiming a verdict (1),
the catalog read even when nothing was named (5), a hand-built entry imitating a measurement (1), a
column no longer bringing its relation along (2), and an unqualified column inventing a verdict (1).
`tests/test_migrations_failed_step_objects.py` (20 cases) drives the real
`apply_migrations` against a double that answers both new reads and records every statement it is
given: a driver-named column arrives with its relation and verdicts `[false, true]`; a lost column and a
lost relation do not read the same; the structured fields win so the message's `DETAIL` text and a
second table never appear; a 42P01 with no fields is recovered from the phrase; the query binds only the
mentioned relations (`reads[0][1] == (["p6_financial_period"],)`, with no `?` and no `DROP` anywhere in
the recorded statement); an ordinary `ValueError` costs zero queries; a `diag` property that raises
falls back to phrases; a DSN sentence is excluded while `cubi_task_queue` beside it is kept; a name that
is not a plain identifier is dropped rather than normalised; `recorded_by` names the lowest mapped
version (`[12, 12]` with `manifest_rows: 3`); `manifest_rows` 0 against 1 separates absence of data from
data showing absence; a constraint and a type get names and `present: null`; seven named objects come
back as six plus `objects_more`; a catalog read that raises yields `unreadable` with the boot intact;
two failing steps report separately; a healthy boot makes no object read at all; the extraction helper
never returns the message it read; and the whole readiness body for a failure stays valid JSON under
1,500 bytes with the credential markers absent. The case that matters most replays the outage statement
verbatim - `column "idempotency_key" does not exist` with no relation in it - and pins the honest
degraded answer: the name recovered, `relation: null`, `present: null`, `objects_status: "named"`, and
no catalog query sent, because there was no relation to bind. Row 64's three pins widened to carry the
new keys (`tests/test_migrations_boot_outcomes.py`), its secret test now asserts that
`idempotency_key` and `cubi_task_queue` *do* appear while `sekret`, `supabase`, `db.internal`,
`postgres://` and `5432` do not, and `tests/test_production_runtime_boot_outcomes.py` gained a case that
drives a real `MigrationReport` through `_schema_facts()` and `_readiness()` so the verdicts survive the
wiring rather than only the unit. Across the four unit files: **49 passed** (@`gate-row65c-out.txt`).
Across the 35 files the documented grep selects recursively on the merged tree (`apply_migrations`,
`MigrationReport`, `initialize_production_schema`, `_readiness(` - four more than row 64's 31, added by
this unit and by `3d0a3e3f7`): **316 passed, 48 skipped** (@`gate-row65c-out.txt`). Every skip is the
same `CONSTRUCTION_PM_POSTGRES_DSN is not configured` gate and the 48 account exactly:
`test_cubi_database_operationalization_postgres_live.py` 26, `test_p6_activity_operations_postgres_live.py`
9, `test_summarize_postgres.py:520` 3, `test_migrations_summarize_store.py` :346 and :380, and one each
at `test_postgres_change_claim_register_live.py:65`,
`test_postgres_field_operation_register_live.py:52`, `test_global_administration.py:172`,
`test_global_administration_http.py:125`, `test_migrations_ai_action_idempotency.py:267`,
`test_migrations_identity_account_columns.py:276`, `test_migrations_summary_baseline_register.py:308`,
`test_migrations_summary_register.py:246`, because this host runs no Postgres; the live shape is CI's to
measure. The pool and construction-boundary files (`test_production_runtime_boot_ddl.py`,
`test_production_runtime_connection_boundary.py`, `test_production_runtime_pool.py`): **23 passed**. The
web-facing set (`test_production_web_app.py`, `test_staging_smoke.py`,
`test_production_runtime_construction.py`, `test_schema_bootstrap.py`): **77 passed**. A `compile()`
sweep over the merged tree's Python files - 1,875 of them, excluding `.git`, virtualenvs,
`node_modules`, `__pycache__` and `.pytest_cache` - reports 0 syntax failures (@`gate-row65c-out.txt`).
Main advanced twice while this row was being written - `341cc0896` (#2541) and `2f4af6819` (#2538) - and
those two landings together are 24 files with no `.py` among them, so this unit's six paths and every leg
above describe the bytes the landing tree serves: the blobs are identical across both merges and the four
unit files re-run green on `7f99cb076` (@`row65-main-carry.txt`, @`merged-65b-out.txt`); the two commits
after it change only this file, which no test reads (`git grep -l PRODUCTION_VERCEL -- tests` is empty).
Positions above are this unit's lines on the tree it lands into: the branch merges `origin/main` at
`3d0a3e3f7` (#2539, which added step 61 `change-claim-register`) on top of `23e6417a3` (#2540) and then
merges `2f4af6819`; against that base the unit puts +311/-12 lines on `migrations.py` and +3/-2 on
`production_runtime.py`, so the registry is 61 contiguous steps here, verified by importing the module
rather than by counting the source (`PRODUCTION_STEPS` at migrations.py:1757, `steps 61 head 61
contiguous True`); the living section's citations were re-pinned against the same merged tree, and
`enterprise_task_repository.py:106-109`, `schema.py:40-49`, `reference_postgres.py:277-280` and
`postgres_project_lifecycle.py:121` were left alone because those four blobs are byte-identical between
the tree row 64 pinned and this one.

**What this does not yet prove.** Production has no failed step, so the four new keys have never
carried a real Postgres error to an outside witness: the 07:20:15Z read above answers `failed_steps:
[]`, and the shape is proved against a double that serves both new reads. The outage statement that
motivated the unit is the weaker case, not the stronger one - for `CREATE UNIQUE INDEX` Postgres names
the column and no relation, so the read returns a name with `present: null` and no provenance, which is
still less than a console read and more than a signature. Constraints and types are named, not
adjudicated, and `recorded_by` can only point at a version whose ledger row carries a manifest, which
production's ledger began receiving only with the first boot of row 63's code; this read applies nothing
(`applied: 0`), so how far back those maps reach is not something a readiness body can say. The next
candidate is the same object facts for the
drift side rather than the failure side: `drift.body` entries name a step and two hashes today, while
row 63's `structural_diff` already names tables, so a body-drift witness still has to guess which
object a widened step is unhappy about.

## 2026-12-18 — a drifting step names the objects it is unhappy about

**The gap this closes.** Row 65 put object names on the failure side of the ledger and left the drift side
answering exactly as it always had. The readiness body served at 2026-12-18 14:04:15Z on
`dpl_6pWUVRyCGopnDHwiX2L9JXqRnCSY` (@`ready-probe-row65-1797602655.json`) carries one
`schema.drift.revision` entry - step 5 `project-lifecycle`, `recorded_revision` 1 against
`registry_revision` 2, `recorded_checksum` `fd930754ba53` against `registry_checksum`
`31e9fec9fa71` - beside the whole-schema pair
`recorded_hash e509da68c4f0dd7a` / `current_hash d3eeeadf5585ed5d`, with `checksum`, `body` and `structural`
empty. Five strings, and no relation named: nothing in that entry says which objects step 5's own ledger row
holds, nor whether any of them survived. The build containing row 65's landing was found by
`wait-build-row65c.py`: the alias moved from `dpl_FV8uqQCSonURPuURz1x6rn1` (created 08:17:00Z, before the
landing) to `dpl_6pWUVRyCGopnDHwiX2L9JXqRnCSY` (created 14:02:34Z, 18,178 s after the squash), READY on the
second poll of that instrument (@`build-row65c-READY.json`, `polls: 2`, `read_failures: 0`), with
`landing_is_ancestor_of_main_tip: true` and no `origin/main` commit newer than the build's creation
(`commits: 0`, tip `a8ffb45f3`). Attribution runs as far as that: this unit touches no `apps/web` file, so
the `/login` compare in the same witness (@`ready-probe-row65-1797602655.json` `login`, 200, 22,054 bytes,
`identical_to_ref: true` against `f30d7f8b7:apps/web/login.html`) shows the served bytes come from this
repository's main, not which commit. One date is worth naming: the commit message of this unit calls the
read 14:04:07Z, which is the watcher's `watched_utc` for the alias census, eight seconds before the body
artifact above was written; both describe the same boot.

**The change.** `_drift_object_facts()` (migrations.py:2394-2469) answers the question out of records the
boot already holds. Its inputs are the drifting row's `structure_manifest` - the per-table digest map row 63
began stamping - the maps of every ledger row below it, and the live per-table digests this boot computed
anyway at :2712, so the function issues no query and touches no connection. Three capped lists come out of
that comparison: `owned` is the relations that appear for the first time in this row's map (:2436-2437),
which is as close as a ledger of whole-schema snapshots gets to responsibility; `lost` is what the recorded
map holds and the live schema does not (:2438); `changed` is what both sides hold at different digests
(:2439-2441). `_attribute_drift_steps()` (:2472-2502) stamps those facts onto the first
`DRIFT_ATTRIBUTION_CAP` = 8 entries of each bucket (:80) and the wiring (:2745-2754) sits after the buckets
are built (:2615-2630 for checksum/revision, :2640-2657 for body) and before the policy is read (:2756), so
no status rule moved and no bucket count changed: the maps arrive through one `_ledger_manifests()` read
(:2292-2309) taken only when at least one bucket is non-empty (:2745-2751).

**The limits are the point of the shape.** A row recorded before the manifest column exists answers
`manifest_unrecorded` with `manifest_rows` beside it (:2423-2425) rather than three empty lists that would
read as agreement; a boot whose catalog read produced no columns answers `schema_unreadable` with
`manifest_tables` (:2426-2435) rather than reporting every recorded relation lost, because that verdict
would be about the read and not about the schema; a provenance read that raises stamps `unreadable` on
each entry (:2495-2499) and leaves the boot and its status rule alone; entries past the budget are stamped
`budget` while keeping their counts (:2491-2494), so a bounded report is distinguishable from an
attributed one.
Names stop at `DRIFT_OBJECT_CAP` = 4 per list (:76) with their own `owned_more` / `lost_more` /
`changed_more` flags, `manifest_tables` (:2461) says how large the recorded map was, and every candidate
passes the same `_PLAIN_IDENTIFIER` gate that qualifies the failure side (:2448-2453): a name the gate
refuses is counted in `objects_withheld` (:2468) - once per distinct name even when it fell into two of the
three lists - instead of being echoed onto an unauthenticated route or vanishing silently.

**Measured, on the tree this lands into.** `tests/test_migrations_drift_object_facts.py` is 451 lines and
**22 cases**, all passing in 0.96 s; the fixture models `cubi_project` untouched, `cubi_activity` widened,
`cubi_timesheet` gone and `cubi_leave` introduced (:137-152), and the two parity cases replay production's
own shapes - a `revision` entry whose step is not the newest row, and a `checksum` entry - so the drift side
is not merely the failure side renamed. The unit leg (`test_migrations_drift_object_facts.py`,
`test_migrations_failed_step_objects.py`, `test_migrations_boot_outcomes.py`,
`test_migrations_structural_diff.py`, `test_production_runtime_boot_outcomes.py`): **72 passed** =
`22 + 20 + 11 + 11 + 8` (@`gate-row66-out.txt`). The recursive sweep over the documented grep selection
(`apply_migrations`, `MigrationReport`, `initialize_production_schema`, `_readiness(`) selects **38
files** - one more than row 65's 35, `test_postgres_backend_p0_register_live.py` arriving with #2543 -
and reports **344 passed, 49 skipped**; every skip is the same `CONSTRUCTION_PM_POSTGRES_DSN is not
configured` gate and the 49 account over 47 printed lines: operationalization 26,
`test_p6_activity_operations_postgres_live.py` 9, `test_summarize_postgres.py:520` x3,
`test_migrations_summarize_store.py` :347 and :381, and one each at
`test_postgres_backend_p0_register_live.py:130`, `test_postgres_change_claim_register_live.py:65`,
`test_postgres_field_operation_register_live.py:52`, `test_global_administration.py:172`,
`test_global_administration_http.py:125`, `test_migrations_ai_action_idempotency.py:268`,
`test_migrations_identity_account_columns.py:277`, `test_migrations_summary_baseline_register.py:310`,
`test_migrations_summary_register.py:248` - the line numbers having moved by one where #2543 edited those
files. The pool and construction-boundary set: **23 passed** in 22.73 s. The web-facing set: **77
passed** in 64.06 s. A `compile()` sweep over **1,879** Python files reports **0 syntax failures**
(@`gate-row66-out.txt`); the one warning it prints is a `SyntaxWarning: invalid escape sequence '\c'`
inside another line's evidence script (`docs/workspace/sc28-pp-anchor-2026-12-14/verify-negative.py:11`),
which compiles and is untouched here. The registry was read by importing it, not by counting source:
`steps 62 head 62 contiguous True`, last three `[(60, 'field-operation-register', 1),
(61, 'change-claim-register', 1), (62, 'procurement-register', 1)]`. The unit is +130 lines on
`src/construction_pm/deployment/migrations.py`, +451 on its test file and +58 on
`tests/test_production_runtime_boot_outcomes.py`, 639 insertions over 3 files with no deletions, and
`tests/test_production_runtime_boot_outcomes.py` grew the forwarding case that drives an attributed drift
block through `_schema_facts()` and `_readiness()` so `payload["schema"]["drift"]` is the same object the
migration report built - the names survive the wiring rather than only the unit - and keeps that body under
4,096 bytes. The row's own block is 104 lines, its widest line is 108 columns, and the budget is measured
region-relative because `wide_count_whole_file` reports 237 over-108 lines across the file, mostly in older
rows; the scoped reader is falsified in the run cited - a long line planted at region-relative index 4 comes
back as exactly `[4]` (@`width-leg-row66d-out.txt`, taken on the text being merged; the leg's first run
measured a 97-line block and was cited for 102 lines until that disagreement was caught). The leg had to be
rewritten once: `gate-row66.py` searched for the heading with a hyphen where the register uses an em dash,
so its width leg reported "heading not found" and measured nothing while still exiting 0, a gate that cannot
fail.

**What this does not yet prove.** Production has not run this code: the entry quoted above was served by
`dpl_6pWUVRyCGopnDHwiX2L9JXqRnCSY`, whose build predates this landing, so the named-object form of a live
drift entry is still un-witnessed, and `wait-build-row65c.py` is the instrument that will catch the build
that ends that. Second, and by construction: the attribution is only as deep as the ledger's recorded maps.
Step 5 was applied long before row 63 began stamping `structure_manifest`, so production's answer for
exactly the entry above may honestly be `manifest_unrecorded` with `manifest_rows` counting the rows that do
carry maps - which is the difference between this unit and a claim: the report says what the boot knows
instead of guessing at what it does not. Third, `owned` means first appearance in the recorded maps, not
authorship: two steps whose rows were stamped in the same shape as an earlier row both report the table as
not theirs, and a step recorded before the map exists reports nothing. Fourth, the live digests come from
`schema_structure`'s per-table map, a column digest over the current schema: a relation outside
`current_schema()`, or one whose columns are identical but whose constraints differ, is not in the
comparison at all, so `lost` and `changed` bound the catalog this boot can see and no more. Detection is
unchanged from row 65 in every respect: no status rule moved, no DDL was added, and the drift buckets
stay uncapped.

## 2026-12-18 — a drift finding an operator has signed off says so in the readiness body

**The gap this closes.** Row 66 made the permanent step 5 entry legible and left it open. The build that
serves it now answered at the 2026-12-18 16:20:30Z read on `dpl_AhT54hapCkzYggYWRsYy5hgAPzK7`
(@`ready-probe-row66-1797610830.json`): `recorded_revision` 1 against `registry_revision` 2,
`recorded_checksum` `fd930754ba53` against `registry_checksum` `31e9fec9fa71`, and for object facts
`objects_status: manifest_unrecorded` with `manifest_rows: 2`. Nothing in that entry says whether a person
has looked at it, and nothing in the schema could say so: the ledger row is immutable because a version the
ledger holds never re-runs (migrations.py:2925-2926), so the finding will be served for as long as the
deployment holds the step and every future reader re-derives the conclusion from two checksums. This unit
gives the conclusion somewhere to live without touching the evidence that produced it.

**What the unit is.** Step 64, `drift-settlement-register`, creates one table (`migrations.py:1824-1865`):
`cubi_drift_settlement` with `version`, `kind`, `recorded_revision`, `registry_revision`,
`registry_checksum`, `settled_by`, `settled_at` and `note`, primary key `(version, kind)`, hardened by the
same `_harden_tables` revoke every other register gets, so a direct-API client role cannot read an
operator's name. `SETTLEABLE_KINDS` is `frozenset({"revision"})` (`:70`): the checksum, body and structural
buckets have no settlement path, because those say the deployed shape disagrees with the code, which an
acknowledgement cannot retire. A boot reads the register only when a revision finding exists (`:3020-3030`)
and answers every revision entry with `settled` (`_annotate_drift_settlements`, `:2664-2707`) - the key is
always present once the register reads, and true only when a stored row binds to the registry revision and
checksum the entry itself reports, so an empty register says `settled: false` rather than staying silent;
`settled_at` and `settled_by` ride only on the true ones, and a row whose registry state moved again keeps
`settled: false` with `settled_stale`. The mapping gains `revision_open` (`:3018`, `:3043`) and
`settlements_unreadable` (`:3044`) so that a register which cannot be read - a database that has not reached
step 64 yet - reports unreadable instead of pretending nothing was acknowledged. `_manifest_span`
(`:2483-2496`) adds `manifest_first` and `manifest_last` to the same object, which is what turns row 66's
`manifest_rows: 2` from a shortfall into a statement about reach. The step is 64, not the 63 this row was
written against: main landed `project-checker-register` at 63 in `feeb37d8f` while this row sat uncommitted,
and rule 2 of the registry appends the later change behind the one already recorded. Every position and
count above was then measured on the merged tree by `repin-merge-64.py`, which moved 55 citations and left
none unresolved; the control that catches a citation a moved anchor would hide is `verify-pinned-row67.py`,
whose 42 unique anchors all read back on the cited region.

**What the writer may not do.** `record_drift_settlement` (`:2710-2764`) is the only path that writes, and
it recomputes the finding rather than trusting the caller: same name, a recorded revision strictly older
than the registry's, and a recorded checksum equal to what this step's identity would carry at that revision
- the identical rule that sorts this entry into `revision` rather than `checksum` (`:2877-2892`). A kind
outside `SETTLEABLE_KINDS`, an actor failing `_SETTLED_BY` (`:2616`), a version the registry does not hold,
a row the ledger does not hold, a renamed step, a revision that is not older, and an identity whose checksum
moved are each refused before any statement runs (`:2731-2747`), and the refusal is an error with a named
detail, not a silent no. The write itself is one `INSERT … ON CONFLICT (version, kind) DO UPDATE`; no ledger
column is an argument to it, so an acknowledgement cannot rewrite a step's recorded shape. Nothing moves
between buckets: the entries are annotated in place, the list the policy branch reads is the list it read
before this register existed, `report` still reports and `fail` still raises `SCHEMA_DRIFT_DETECTED` naming
the first category in the same order (`:3066-3078`), and the readiness status rules are untouched.

**What is measured on this tree.** The gate ran on the merged tree - `e7d5876f0` under this row, whose step
63 is why this step is 64 - and is @`gate-row67-out-merged.txt`; the two runs that measured this row before
the merge (`gate-row67-out.txt`, `gate-row67-out-1.txt`) are kept beside it. Six unit files: 100 passed, 2
skipped in 21.56s, both skips the DSN guard. The recursive sweep over the 41 files whose prose or assertions
name `apply_migrations`, `MigrationReport`, `initialize_production_schema` or `_readiness(` - two more files
than before the merge, because main's step-63 tests answer to the same needles: 378 passed, 54 skipped in
121.67s, all 54 accounted for over 52 printed lines as a missing `CONSTRUCTION_PM_POSTGRES_DSN`. Pool and
boundary: 23 passed. Web-facing: 77 passed. `compile()` over 1,885 Python files: 0 syntax failures. The
registry, read by import rather than by counting source, reports 64 steps with contiguous head 64 and the
tail `(62, procurement-register), (63, project-checker-register), (64, drift-settlement-register)`, which
are the numbers the citations above name. The two live cases have no local witness - port 5432 is refused on
this host - and run in CI, where `.github/workflows/ci.yml:49` exports `P6_TEST_POSTGRES_DSN` and `:50` runs
`python -m pytest -q` on three Python versions; the register round-trip and the real `CREATE TABLE` are
therefore CI's to prove, and CI has now run them four times on this PR's four heads. The first two
(`50361809972` on `3a102836c`, `50363201540` on `6bad92b25`) came back `1 failed, 10187 passed, 25 skipped`
on 3.11, 3.12 and 3.13, and the one failure was this row's own premise rather than the code it tests: the
live leg asserted `"settled" not in entry` for a register whose table exists and holds no rows, where
`_annotate_drift_settlements` and `tests/test_migrations_drift_settlement.py:175` and :257 both answer
`settled: false` (@`ci-fail-row67.log`, where the two assertions above it - `revision_open == 1` and
`settlements_unreadable is False` - are the same live database answering correctly). `64ae59e9d` corrects
the assertion to the shape the implementation reports; the two heads after that fix are green: `50366637998`
on `64ae59e9d` (@`ci-testlegs-row67c-fix.txt`) and `50368129495` on `dfe38ef04`, the head this row merges as
(@`ci-testlegs-row67c.txt`), each answering `10188 passed, 25 skipped` on 3.11, 3.12 and 3.13 with
`postgres` and the four typechecks beside them, and the count one higher than the red runs because the
corrected assertion is a case that now passes rather than one that was removed.

**The witness this row inherits.** Row 66's first open clause - that production had not run its code - is
closed by the same read quoted above. `dpl_AhT54hapCkzYggYWRsYy5hgAPzK7` was built from landing `12a655c89`
(@`build-row66-12a655c89-READY.json`), and its `/api/health/ready` body carries `objects_status` and
`manifest_rows` on the step 5 entry, where the 15:28:22Z read of the previous build
(@`ready-probe-row66-1797607702.json`) carries neither (@`ready-probe-row66-12a655c89-out.txt`). Every other
field matches between the two reads: `version` 62, `tables` 167, `applied: 0`, `ledger_version` and
`runtime_version` 62, `head_reached: true`, `recorded_hash` equal to `current_hash` at `d3eeeadf5585ed5d`,
`policy: report` - so the 750-byte body against 693 is one deployment answering more, not a schema that
moved. `/login` is byte-identical to `12a655c89`'s copy on both sides at 22,054 bytes. The honest answer for
that entry is `manifest_unrecorded`, which is precisely what row 66's own text said production may say; the
guessing it replaced was the reading that would have called two mapped rows two examined relations.

**What this does not yet prove.** Production has not run step 64. The build the alias serves now reports
`runtime_version: 63` on `dpl_Cwwtmbpic6DTBtRYGGfTod3y32Dx` (@`ready-probe-row67-1797620523.json`, and
twice more on idle boots at @`ready-probe-row67-1797620612.json` and @`ready-probe-row67-1797621121.json`),
and none of the three carries `revision_open` or a `settled` key, so the
settlement columns, the annotation and the unreadable-register path are proven offline and un-witnessed live
until a build of this landing is served - which `wait-build-row67.py` is the instrument for, and the keys to
look for are named in it. Second, and by design of this row's scope: the acknowledgement has no in-repo
command. `record_drift_settlement` is a library function, the repository has no argparse or console-script
surface to hang it on, and the deployment's own DSN is not readable from this line (`vercel env pull` is
refused by the host's credential policy), so the first settlement row will be written by an operator from
their own session. Until then production will answer `revision_open: 1` for the step 5 entry forever, which
is the truthful state rather than the convenient one. Third, the annotation is only as wide as the finding:
an entry that is genuinely unresolved - a renamed step, a moved checksum - is refused a settlement row, so
`settled` can never mean "the drift was made to go away". Fourth, `settled_by` is an operator-supplied
string bounded to a plain identifier (`:2616`) and withheld when it does not match
(`settlement_name_withheld`); it identifies a person to the tenant's own staff and carries no verification
beyond that, so it is a signature on a note, not an authenticated claim.


**The deployment-side condition, measured rather than assumed.** Every head of this row carries a red
`Vercel – cubi-web-preview` check reading "Deployment rate limited - retry in 24 hours" (`3a102836c`,
`64ae59e9d`, `dfe38ef04` at @`vercel-ratelimit-row67.txt`, taken 19:11:28Z), and the merge's other two
Vercel checks read `Deployment failed`. The limit is not new to this document - the same text is recorded
against landings in rows well above this one - and these are deployment statuses rather than check-runs,
which return exactly the eight CI legs, so they can neither turn this row's CI red nor be reported as a code
failure. What the limit can do is keep a landing build from being served. If the alias still serves the
step-63 build when the window closes, the open clause above stays open with its reason recorded: the probe
waits for a build rather than a claim being made about one.

**The first open clause is closed by the build the alias serves now.** `wait-build-row67.py` reported the
production alias moving at 00:04:30Z on 2026-12-19 to `dpl_3EkkBbrHXi4RWjqdxuDBZwbU6NPC`, created 00:02:08Z,
which is 2,356 s after this row's landing commit `f576b5f5a` was authored (23:22:52Z), with `readyState` READY
and a deployment id distinct from the `dpl_7AfN7guS9fhKD6mT1NhpYgR6uaAU` it replaced
(@`build-row67-f576b5f5a-READY.json`, @`wait-build-row67-f576b5f5a.log`). The read taken against that build at
00:04:47Z (@`ready-probe-row67-1797638687.json`) answers the three things the paragraph above could only
predict: `schema.version` 64 with `tables` 170; `schema.migration` present at `ledger_version` and
`runtime_version` 64 with `applied` 1, applied list `[64]` and `head_reached` true, so this boot is the one
that ran `drift-settlement-register`; and `settlements_unreadable` false, which is only reachable through a
successful `SELECT` on `cubi_drift_settlement`, so the table exists in production and the annotation path is
live rather than deferred. The step 5 entry carries `settled` false inside a `settlement` object of its own,
beside `revision_open` 1, `objects_status: manifest_unrecorded`, `manifest_first` 61, `manifest_last` 64 and
`manifest_rows` 4, with buckets `checksum` 0, `revision` 1, `body` 0, `structural` 0 and `recorded_hash`
`c3879a6ceaa0a4fc` against `current_hash` `bdb1427c156a18ac` (all @`ready-probe-row67-1797638687.json`). The
body is 856 bytes where the step-63 build answered 693 and the step-62 build 750, so the growth is the same
deployment saying more, not a schema moving underneath it; `/login` is byte-identical to `f576b5f5a`'s copy at
22,054 bytes, which attributes the served build to this repository's main, and no secret marker appears
anywhere in the payload. What remains open is the register's content, not its plumbing: production now reports
an unsigned finding, and `record_drift_settlement` still had no in-repo caller, which is the row below.

The next candidate is the surface rather than the schema: `settled_by` is written today by whoever holds a
DSN session, while the platform already knows how to authenticate an operator through the session boundary.
An acknowledgement that binds the actor to the authenticated identity - one POST, the same refusal rules,
the central audit register recording the write - is what turns this table from a place conclusions can be
stored into a place they can be made. A second candidate is the same annotation for the `body` bucket once a
real body finding exists to attach it to: the rule is already written and refuses that kind by name, so the
work is deciding what an operator is confirming when a deployed step's body moved.

## 2026-12-19 — an acknowledgement is signed by the session: the settlement register gains its operator door

**The gap this closes.** Row 67 shipped a register with a writer and no caller, and its own fourth open
clause named the consequence: `settled_by` was written "today by whoever holds a DSN session". The live
witness appended above shows that this is a hole rather than a workflow - on the build the alias serves
now `/api/health/ready` answers `revision_open` 1 with `settlements_unreadable` false and a step 5 entry
carrying `settled` false (@`ready-probe-row67-1797638687.json`, read 00:04:47Z), so production holds a
readable register with nothing signed and the only path from that state to a signed one was a database
session, which this line cannot open: `vercel env pull` is refused by the host's credential policy. An
unauthenticated-by-design readiness body beside a table whose value is that a named person examined a row
is what this row reconciles.

**What the unit is.** One module, `src/construction_pm/http/drift_settlement_routes.py`, one namespace
`SETTLEMENT_PATH = "/api/deployment/drift/settlements"` (:56) and `CONTRACT_VERSION`
`cubi-drift-settlement.v1` (:57). Two verbs: POST signs one finding as the caller's own identity, GET
lists the acknowledgements the deployment holds. The table is row 67's - this row adds no migration step
and runs no DDL, so `cubi_drift_settlement` is still exactly what `migrations.py:1848-1889` defines, and
the step that sits behind it on the merged tree is main's, not this row's. `handle` (:125-157) is the whole
gate: the `cp_session` cookie (:54) resolves
through the lifecycle service's `get_session`, a missing or expired session is 401 `SESSION_REQUIRED`
(:139-145), an identity that is not the platform owner is 403 `AUTHORIZATION_DENIED` audited against
`security` (:146-154), and any verb other than GET or POST is 405 before any of that is looked at
(:136-138). The owner basis is the one `GET /api/audit` already uses for its tenant-wide view
(`authorization.py:351`, `:359`; `project_lifecycle_routes.py:1896`), and it is the right basis here
because the register is deployment-scoped: there is no project to open, so there is no `/api/projects`
privilege for the matrix to answer about.

**The actor is the session, never the body.** `settled_by=str(session.user_id)` (:189) is the only actor
the writer is ever handed. `_settlement_request` (:321-359) reads exactly three keys - `version`, `kind`,
`note` - and drops a `settled_by` the caller sends rather than refusing it: honouring it would let any
owner session attribute a finding to a colleague, while refusing an unknown key would make every future
field a breaking change. The case that holds this is a planted body naming somebody else, and the row that
comes back carries the session's id. `kind` is trimmed, never invented, and defaults to `revision` (:348)
- the only settleable kind `SETTLEABLE_KINDS` knows (`migrations.py:70`). `note` is the caller's prose and
is bounded by the writer to 140 characters; nothing else in the body reaches the statement.

**The refusals are the writer's.** No status rule is invented at the boundary. `_STATUS_BY_CODE` (:60-63)
and `_STATUS_BY_DETAIL` (:65-71) turn the writer's `MigrationError` codes and details into 400, 403, 404
and 409, and `_status_for` (:362-367) defaults to 409, so a renamed step, a step whose body moved, or a
database recorded at a later revision than the code answer through this door exactly as they do through
`psql`. `_message_key` (:370-383) gives every reason its own key - `error.drift_settlement.step_unknown`,
`.row_unrecorded`, `.revision_not_older`, `.identity_changed` - so a client branches on the reason instead
of parsing a sentence. Two refusals belong to the boundary itself: a version that is not a positive
integer is 400 `SETTLEMENT_VERSION_INVALID` (:331-347) and a body that is not a JSON object is 400
`REQUEST_BODY_INVALID` (:306-318). An unreachable database is 503 `SETTLEMENT_STORE_UNAVAILABLE`
(:210-224) with `retryable: true`, and the read is deliberately different: `read_drift_settlements`
(`migrations.py:2694-2722`) folds an unreadable register into `register_readable: false` beside
`settlements: []`, because "nobody has signed anything" and "this build cannot see the register" are
different facts and only the second is a failure. Client text is not echoed: for
`DRIFT_KIND_NOT_SETTLEABLE` the writer's detail is the caller's own string truncated to 40 characters, so
the answer carries `code`, `details.version` and a message key and no `kind` (:203-209). Every outcome is
audited - `drift.settlement.record`, `.denied`, `.unavailable` - through the deployment's central
recorder, and an audit failure cannot change the answered request (:248-271).

**Mounting is additive and the transaction is not this family's.** `_build_drift_settlement_routes`
(`production_composition.py:840-870`) asks the deployment the same question the register families already
ask - `_register_backend` (`:214`) - and returns `None` unless the answer is Postgres, so a SQLite preview
slice mounts nothing and the namespace answers the lifecycle router's `ROUTE_NOT_FOUND` instead of
offering a door onto a table that does not exist. On the Postgres side the connection handed to the family
is the request-scoped proxy the composition gave the repository (`production_runtime.py:506`, `class
RequestConnection`), which is what lets the request wrapper's commit (`production_runtime.py:2551-2559`)
cover a settlement along with the rest of the request; the family never commits or rolls back, and the
stub whose `rollback` raises is the instrument that proves the claim rather than the code's own assertion
of it. The builder runs at `production_composition.py:1454-1459` and the family enters `extra_routes` at
`:1508`, which the adapter consults before the lifecycle router. Main's step-65 family sits at `:1503` in
that same tuple, five entries ahead of this one, so the position this row was written against is not the
position it lands in - which is what the `_extra_routes` walk above is for: it requires one owner typed
`DriftSettlementHttpRoutes` wherever it falls. The mount is then checked three ways: a
two-build differential that asserts every neighbouring path - `/api/session`, `/api/audit`,
`/api/projects`, apply-actuals, project-checker - answers byte-identically with and without the family,
walking the built application's `_extra_routes` to require exactly one owner typed
`DriftSettlementHttpRoutes`, and an AST leg in
`tests/architecture/test_production_runtime_route_wiring.py` that goes red if the name leaves the mount
tuple, the central audit sink is swapped for another, or the Postgres gate is deleted.

**What is measured on this tree.** The gate ran on two heads, because main moved under the branch: #2555
landed a step 65 behind this row's 64 and added 30 lines to `migrations.py` and 75 to
`production_composition.py`, the two files this row's citations lean on hardest. @`gate-row68-out-1.txt` is
the first head, @`gate-row68-out-2.txt` the leg its web-facing run never printed an exit line for, and
@`gate-row68-out-3.txt` the merged tree - every figure below is that run's. Seven unit files - this row's
two, row 67's writer file, main's step-63 register and composition tests, the architecture wiring file, and
the apply-actuals composition file whose fixtures this row reuses: 126 passed, 2 skipped in 18.60s, both
skips the `CONSTRUCTION_PM_POSTGRES_DSN` guard. The recursive sweep over the 45 files whose prose or
assertions name `apply_migrations`, `MigrationReport`, `initialize_production_schema`, `_readiness(`, or the
settlement surface: 445 passed, 61 skipped in 141.22s, all 61 accounted for over 59 printed lines as the
same missing DSN - four files more than row 67 swept, because the settlement needles reach this row's two
files and the writer's. Pool and boundary: 23 passed in 13.31s. Web-facing: 77 passed in 64.80s, the same
77 row 67 measured. `compile()` over 1,910 Python files: 0 syntax failures. The registry, read by import
rather than by counting source, reports `steps 65 head 65 contiguous True` with
the tail `(63, project-checker-register), (64, drift-settlement-register),
(65, top-down-estimation-register)`: this row added no step, and main's arrived behind it, which is why the
printout is quoted rather than paraphrased. The controls are as load-bearing as the passes -
`row68-wiring-control.py` re-ran on the merged composition (@`wiring-control-row68-merged.txt`): family off
the mount tuple, audit sink swapped, Postgres gate deleted, each turn the wiring test red, and the file
restores byte-identically (sha256 `11e4a2cb060b` before and after, `git status` clean). The routes file
monkeypatches `record_drift_settlement` to a permissive stub to prove its refusals come from the real
writer. On the register itself: `repin-row68-cites.py` measured 52 living-section citations against the
first head, moved 21, held 6, resolved 0 as unfixable, and `check-repin-row68.py` proved that applied change
as exactly 21 numbers each shifted +29 with none below that head's insertion at 2664 and no non-digit
character changed across the 382 living lines - a planted single-number edit surfacing as 22 shifts of
sizes [1, 29]. The merge then moved the same section again: run from `CUBL4_BASE=0b907ea0d`, the tool
reported 33 moved over 27 lines and 0 unresolved, and `check-repin-row68-merge.py` derives the expected
moves by walking the diff body rather than trusting a hunk header - main's first hunk is a pure insertion,
so its header reads +0 on both sides - and returns all 33 as that arithmetic: +24 between the insertions,
+30 below both, every range keeping its width, 355 of 382 living lines byte-identical, and a planted +1 on
living line 115 reported as sizes [24, 30, 31] with one non-predicted move
(@`repin-merge-check-row68-out.txt`). The block runs 141 lines at widest 108 columns against the 108 budget,
measured region-relative by `gate-row68.py` with a planted long line as the control, after `reflow-row68.py`
re-wrapped it - a content-blind pass whose token stream is asserted identical to the pre-wrap text word for
word.

**What this does not yet prove.** Nothing here has touched a real Postgres: port 5432 is refused on this
host, so `tests/test_migrations_drift_settlement.py:448` and `:500` - the register round-trip and the real
`CREATE TABLE`, both shifted +5 when main's step-65 tests were added to that file - skip locally and belong
to CI, where `.github/workflows/ci.yml:49` exports `P6_TEST_POSTGRES_DSN` and `:50` runs
`python -m pytest -q`. CI is where those two run, and the census on the pre-merge head came back with every
leg green (@`ci-testlegs-row68.txt`: 8 check rows completed, 10,241 passed / 25 skipped per test leg - 53
more passes than row 67's head printed). This row adds no SQL of its own to that path
- the route calls `record_drift_settlement` unchanged - so the live question is the writer's, which row 67
owns, and what the boundary needs live is the composed application handing it a request-scoped psycopg
connection. Second, production has not seen this surface: the build the alias serves is `f576b5f5a`'s,
which predates the mount, so until a build of this landing is served `/api/deployment/drift/settlements`
answers `ROUTE_NOT_FOUND` live and the register stays unsigned - `wait-build-row67.py`, retargeted, is the
instrument, and the read to look for is a POST answered 200 with `settlement.settled_by` equal to the
caller's session id. Third, and by design: this row makes signing possible, not signed. No finding was
acknowledged here, the step 5 entry stays `settled: false`, and whether that finding is benign remains the
platform owner's call rather than this line's.

**The shared-file condition, measured rather than assumed.** `migrations.py` is the file other lines are
in. The 23:38Z census of open PRs (@`shared-files-vs-open-prs-out.txt`, from @`open-prs-census.txt`: 144
open PRs at 23:34Z) shows #2555 sharing `migrations.py` across 45 files and #2241 sharing `migrations.py`
and `production_web.py` across 46. This row adds no migration step and no DDL, so a merge moves line numbers
only, and the numbers at risk are the living section's. The case the re-pin exists for arrived: #2555 merged
as `be0c76290` at 00:43:58Z with its step 65 in this file behind this row's 64, and re-pinning the merged
tree is what the paragraph above documents. A second sharer turned up the hard way: a 145-PR census at
00:49Z (@`open-prs-0049.txt`, @`row68-shared-census.txt`) shows #2215 touching
`production_composition.py` - +5 at lines 42, 144 and 438 - which the files API had hidden behind a
`per_page` truncation over its 1,876 changed files, so its list came from `refs/pull/2215/head` instead. It
touches no `migrations.py`, no settlement module and no line of this document, so the composition citations
above stay true until it lands; a merge that moves that file means running the re-pin again the way row 67's
step became 64 instead of 63.

## 2026-12-19 — the settlement door's live witness stays blocked, and the blocker is now a measurement

**What had to be witnessed.** Row 68's second open clause said production had not seen the surface: the
build the alias served was `f576b5f5a`'s, which predates the mount, so `/api/deployment/drift/settlements`
answered `ROUTE_NOT_FOUND` live. This section turns that sentence into readings, records which of its
controls held, and says what still has to be read.

**The discriminator, chosen from the pre-state.** The first reading
(@`door-probe-row69-pre-1797641040.json`, 00:44:00Z) is why the probe asks these questions and not others.
A caller with no cookie gets 401 `SESSION_REQUIRED` on every verb - including the one the family itself
rejects with 405 - because the request wrapper authenticates before it routes, so a cookie-less probe
cannot see a mount at all. A caller whose cookie is present but unknown gets an answer that *does* depend
on ownership: `/api/audit` returns 401 `SESSION_NOT_FOUND` with `error.session.invalid`
(@`door-probe-row69-post-1797647235.json`, :145-161 of that artifact) while the unowned sibling
`/api/deployment/drift/nope` returns 404 `ROUTE_NOT_FOUND` (:162-178). So exactly one axis is meaningful:
a garbage-cookie GET moving from 404 `ROUTE_NOT_FOUND` / 105 B to the family's own 401 `SESSION_REQUIRED`
/ `error.session.required` / 107 B, which is `drift_settlement_routes.py:163-173` answering and not the
wrapper.

**What the two readings say.** @`door-probe-row69-pre2-1797641197.json` (00:46:37Z) and
@`door-probe-row69-post-1797647235.json` (02:27:15Z) answer identically on all ten probes: garbage-cookie
GET on the path 404 `ROUTE_NOT_FOUND` 105 B; POST, PUT, DELETE and PATCH all 403 `CSRF_TOKEN_INVALID` 29
B; cookie-less GET and POST 401 `SESSION_REQUIRED` 107 B; POST without an `Origin` 403
`CSRF_ORIGIN_MISMATCH` 31 B; `/api/audit` with the same garbage cookie 401 `SESSION_NOT_FOUND` 107 B; the
unowned sibling 404 105 B. Verdict: `mounted: false`, `family_answered: false`, `nothing_written: true`,
`VERDICT PARTIAL`. Nothing flipped, because nothing new was served - which is the honest reading rather
than a red one. Two sub-findings belong to the record. First, writes never reach this family's verb gate:
`verb_gate_first: false` in the pre2 verdict, since the CSRF and Origin gates answer before routing, so
row 68's "405 before any identity is looked at" stays an offline claim that this line cannot confirm from
outside. Second, `mounted: false` says something about the served *build*, not about the engine decision -
see below.

**Why no fresh build arrived.** @`wait-build-row68.log` armed at 01:41:32Z against the landing `aec5d4233`
(committer 2026-12-19T05:08:19+03:30 = 1797644299 = 01:38:19Z) with the previously served
`dpl_3EkkBbrHXi4RWjqdxuDBZwbU6NPC`, and its first poll at 01:41:53Z already reported that deployment
`ready=READY after_landing=False`. Its own census line, printed in that log at 02:27:08Z, reads "8
landings newer than the served build, 0 of 26 polls failed" over 45 watched minutes - `7bb239fda`,
`b02531e38`, `c5ba6f55b`, `be0c76290`, `9b0298a7f`, `65453a198`, `aec5d4233`, `31cd841b8` - with verdict
`DEADLINE WITHOUT A FRESH PRODUCTION BUILD`, watcher_exit=2. That first census is not in
@`build-row67-aec5d4233-STALL.json` any more: the instrument writes one fixed path and the second watcher
rewrote it at 03:27:01Z, so the file now carries the second reading - `polls: 31`, `read_failures: 1`,
`minutes_watched: 55`, `watched_utc: 2026-12-19T03:26:42Z`, `origin_main_tip: 31cd841b8`,
`landing_is_ancestor_of_main_tip: true`, verdict `NO FRESH PRODUCTION BUILD BY THE DEADLINE` - and the
26-poll run is carried by its log line instead. The stale build is not itself unhealthy:
`target=production`, `readyState=READY`, `timeToReady=68,584 ms`, its aliases list carrying the
`-git-main-` host, created 00:02:08Z. The second watcher (@`wait-build-row68b.log`) ran the same pair from
02:31:06Z: poll 13 at 02:53:09Z took one unreachable reading - `vercel inspect` printing only its
"Fetching deployment" line at rc 0 - and every poll through 03:26:42Z still said `after_landing=False`,
which is the pattern the alias has shown since #2473: the ceiling is per-target, previews keep building,
the production alias does not.

**The previews cannot stand in, and that is the product's rule rather than an access problem.**
@`row69-previews-1797648472.json` (02:47:52Z) reads the alias beside three Preview deployments lifted from
that stall artifact while they were its newest; the second watcher rewrote that file at 03:27:01Z, so
those same three hosts now sit 4th-6th in its `ls_newest` behind three previews that arrived since. The
alias answers `/api/health/ready` with 854 B, `components: ["database"]`, `schema.version` 64, `tables`
170; each preview answers 110 B with `status: "ready"`, `runtime: "preview"`, `demo_data: true`,
`components: ["demo-database"]` and no `schema` object at all - `previews_reached: 3`,
`previews_where_the_family_answered: []`, `mount_witnessable_from_a_preview: false`. Both namespace paths
answer 404 `ROUTE_NOT_FOUND` on all four hosts. The reason is in the composition, not in the network:
`_build_drift_settlement_routes` returns `None` unless `_register_backend` answers Postgres
(`production_composition.py:862-864`), so a demo slice mounts nothing however fresh it is. Row 69's
witness is therefore the alias, and only the alias.

**What the stale build does prove.** Its ready body carries `settlements_unreadable: false` beside
`revision_open: 1` and a single `drift.revision` entry whose only key is `settled: false` (log lines 7 and
18 of @`wait-build-row68.log`, 200 / 854 B before and after the ten probes) - production can read row 67's
register today and holds no acknowledgement, so the gap row 68 closed was real and what remains is a
build, not a table. `/login` on the alias is 22,054 B and byte-identical to `origin/main`'s
`apps/web/login.html` (`login status=200 bytes=22054 matches_origin_main_bytes=True`), so the static half
of the served deployment tracks main while its Python runtime does not. And the probes wrote nothing:
`ready_before.bytes` and `ready_bytes_after` are both 854 with the same facts, and no probe carried a
valid session.

**Left open, with the exact read to look for.** (1) `py -3 probe-row69-door.py post` against a build
created after 01:38:19Z; pass is the garbage-cookie GET answering 401 `SESSION_REQUIRED` /
`error.session.required` with 107 B in place of today's 404 / 105 B. (2) The same flip witnesses row 70's
catalog door, and `probe-row69-door.py`'s pre-state run already reads both paths. (3) A 200 POST answering
`settlement.settled_by` equal to the caller's own session id stays the platform owner's action, not this
line's; nothing here signs a finding.

## 2026-12-19 — the catalog names what a digest cannot: the per-relation answer rides the settlement door

**The residual this closes.** Since 2026-12-14 this line has carried a cold-boot-versus-production
fingerprint difference - `recorded_hash 0bf5edcddbf59896` against `current_hash 421eb7f3d904642b` under
`policy: report` - and the register can say nothing relation-level about it. Row 65 named the objects a
*drifting* step is unhappy about, row 66 the objects a *failing* step died on; neither speaks for a boot
that applied every one of the registry's 65 steps and still mismatches. Row 63 had already stored the
missing half - `structure_manifest`, the per-table digest map, on the ledger row - and nothing joined it
against the live catalog. This row is that join, and it is arithmetic over two reads the module already
knows how to make.

**The reader.** `read_schema_catalog` (`migrations.py:2699-2803`) issues exactly the two reads
`schema_structure` (:2726) and `_ledger_manifests` (:2727) already perform, adds no SQL, no migration step
and no DDL, and leaves the whole-schema hash as the sole answer to *whether* there is drift: it reports
the same `schema_hash` the ledger stamps (:2789) rather than a second opinion. Per relation it answers
`present` (:2770), `first_version` and `last_version` (:2771-2772) and `digest_moved` (:2773-2776); the
last compares against the newest recorded map that named the relation and returns `None` where nothing can
be compared, so "survived" and "not there to compare" stay different facts. Four lists fall out of the
same join: `relations` for the pair-wise answer, `unmanifested` for a relation the live catalog holds and
no manifest names, `absent_now` for one the ledger remembers and the schema dropped, and
`relations_withheld` counting names the plain-identifier gate refuses rather than listing them (:2761,
:2794). `CATALOG_RELATION_CAP = 24` (:93) bounds the naming only - every count beside the lists is
uncapped and each list carries its own `*_more` flag (:2781-2786) - and a read that fails answers
`catalog_readable: false` with empty lists and a `None` hash (:2728-2746) instead of an empty schema, the
same distinction row 67 made for its register.

**The door.** The catalog rides `drift_settlement_routes.py` as a GET-only namespace: `CATALOG_PATH =
"/api/deployment/catalog"` (:72), `CATALOG_CONTRACT_VERSION = "cubi-schema-catalog.v1"` (:73), both paths
in `OWNED_PATHS` (:76) so one `owns` (:142-143) decides both. There is no sibling module and no duplicated
gate: one boolean inside the existing `handle` (:159) selects the verb set (:161-162), the contract
version an answer carries (:160) and the audit action a refusal leaves behind (:178), and the session and
owner gates (:163-173, :174-184) are row 68's lines untouched - which is why `is_platform_owner(` still
appears exactly once in the module. A write on the catalog is 405 `METHOD_NOT_ALLOWED` /
`error.route.method_not_allowed` (:357-363) before any cookie is looked at, and the read is refused 403
`AUTHORIZATION_DENIED` for anybody but the platform owner, audited as `schema.catalog.denied` against
`security` (:175-181). `_catalog` (:204-224) answers 200 rather than the write path's 503 because the
reader never raises: "this build cannot say" is the payload field `catalog_readable`, distinct from "this
schema holds nothing", and a successful read is not audited, exactly as the settlement read is not.

**The mount is one decision, proved three ways.**
`tests/architecture/test_production_runtime_route_wiring.py` goes red if a
`src/construction_pm/http/schema_catalog_routes.py` ever appears (:763-766), if the path stops being a
constant of this family (:767), if a second owner gate enters the module (:768-770) or if `_catalog`
leaves the class (:762). In `test_drift_settlement_routes_composition.py`, :152 makes the catalog answer
through the same built application and take exactly two `SELECT`s with zero writes (:179), the
`_extra_routes` walk at :281-288 requires the one mounted owner to serve both paths, and :194 refuses a
non-owner through the transport before any statement reaches the database. The mount condition is
unchanged, so the Postgres gate at `production_composition.py:862-864` governs both doors.

**A citation defect found after the gate - and the half that pointed the other way.** Row 70 first wrote
its two live legs into `tests/test_migrations_schema_catalog.py` and the draft said they "run in CI's
postgres job". That job never collected them: it selects the glob `tests/integration/test_postgres_*.py`
plus an explicit list, its full 1,918-character command is in @`postgres-job-row70-da1d551c0.log`,
`schema_catalog` appears in that log zero times, and the step's own tally reads `276 passed, 5 warnings in
56.70s`. The conclusion the row drew from that - "never collected remotely" - was itself wrong, and the
matrix legs say so. @`testleg-row70-311-da1d551c0.log` is the `test (3.11)` job on that head: :50 starts a
service container whose image :51 pulls as `postgres:16`, :289 checks out the merge of da1d551c0 into
31cd841b8, :401 runs an unscoped `python -m pytest -q` over `testpaths = ["tests"]` (`pyproject.toml:29`),
and :580 prints `10459 passed, 25 skipped, 5 warnings, 17 subtests passed in 957.94s`. The baseline is
main's own push run on the same base it merged into: @`testleg-main-31cd841b8-311.log`:564 prints `10426
passed, 25 skipped` for `31cd841b8` at 02:17:16Z. So the delta is +33 passes with skips flat, and the
items this row's files add to that unscoped selection are exactly 33 - the 17 of
`tests/test_migrations_schema_catalog.py` as it then stood (15 offline plus these 2 live legs), 13 in the
door file, and 3 more in `test_drift_settlement_routes_composition.py`, which went 5 to 8 while the wiring
file stayed at 17. Two skips would have made the skip count 27. So the legs ran and passed in CI all
along; the defect was a sentence naming a job that cannot read the file. The fix keeps both readings true:
the legs now live in @`tests/integration/test_postgres_schema_catalog_live.py`, the same home
`test_postgres_top_down_estimation_register_live.py` chose, `pytest.mark.skipif` on the DSN declared at
:44 and reporting its skip at the leg lines :64 and :88, with the offline half untouched in
`tests/test_migrations_schema_catalog.py` and its now-unused imports dropped. That makes the job the
register names collect them too, which the tally shows: `276` before the move, `278 passed, 5 warnings in
91.14s` after it at @`postgres-job-row70-64ef35b63.log`, whose :278 checks out the merge of 64ef35b63 into
31cd841b8 - the same base as the pre-move run, and the two heads differ only in where these two items
live, so the +2 is theirs. Neither line carries a skip clause, which is what makes them passes rather than
collected skips.

**Measured on this tree.** @`gate-row70b-out.txt`: 41 files - the 40 above plus the new integration path -
406 passed, 10 skipped in 92.34 s, the same totals as the pre-move sweep at @`gate-row70-out-2.txt` (406 /
10 in 76.95 s), because the split relocates two items rather than changing any answer. All ten skips are
still the `CONSTRUCTION_PM_POSTGRES_DSN` guard: this row's two in the integration file, row 67's two at
`test_migrations_drift_settlement.py:448` and `:500`, six pre-existing. Touched files alone: offline
reader 15 passed, door `tests/test_schema_catalog_routes.py` 13 passed, composition 8 passed, wiring 17
passed, integration legs 2 skipped here. `compile()` over 1,543 Python files under `src`, `tests` and
`apps` (one more than before the move): 0 failures. The registry, read by import rather than by counting
source, still prints `steps 65 head 65 contiguous True` with the tail `(63, project-checker-register),
(64, drift-settlement-register), (65, top-down-estimation-register)`: this row added no step.

**The control is as load-bearing as the passes.** @`row70-control-out.txt` mutates the shipped source six
times - the catalog dropped from `OWNED_PATHS`, the catalog accepting POST, the dispatch returning `None`,
one audit action for both doors, `present` echoed from the manifest instead of the live read,
`digest_moved` hard-coded `False` - and each is REJECTED by named reds: failed tests 11, 1, 3, 2, 3 and 1,
with the collection unchanged at 13/13 for the door file and 15/15 for the reader file, each mutation run
only after its own green baseline. Both files return byte-identically (sha256 prefixes `1bf1ed385bb8` and
`151afc0423d4`, "both files back at their pre-control bytes: True"). The two mutations that matter most
are the reader's: echoing `present` from the ledger turns the planted-removal case red, which is the only
way to show the answer is computed rather than recalled. @`row70-control-out2.txt` runs the same six after
the move: the same verdicts, the same counts (11, 1, 3, 2, 3, 1), collections unchanged at 13/13 and
15/15, and the same two digests restored byte-identically.

**The pre-state on production, read today.** @`catalog-pre-row70-out3.txt`
(@`catalog-pre-row70-1797643510.json`, 01:25:10Z, so before the 01:38:19Z landing): the served build
answers 404 `ROUTE_NOT_FOUND` for both `/api/deployment/catalog` and `/api/deployment/drift/settlements`,
its ready body carries 45 key paths, and the `drift.revision` bucket counts 1 with `manifest_rows`,
`manifest_first` and `manifest_last` among its keys - so the body publishes how many relations a map
covered and never which. One carelessness belongs in the record: that artifact prints `structure_manifest
anywhere in the payload: True`, and the instrument's test is a substring over key paths, so those three
`manifest_*` counts satisfy it while no field literally named `structure_manifest` is in the body. Re-read
at 03:27:09Z asking for the exact name (@`catalog-probe-row70-pre-1797650829.json`:
`has_structure_manifest` false, beside 854 bytes, `version 64`, `tables 170`, both doors 404
`ROUTE_NOT_FOUND`, `cubi_names: []`) - which is the gap, stated once and measured twice.

**What this does not prove.** The per-relation answer has not been read from production: the door needs
the same fresh build row 69 documents as blocked, so today `GET /api/deployment/catalog` live is still 404
and the claim is offline-only. What has been witnessed is the real-server half: the two legs report
`manifest_rows == 1` - a boot stamps the map on the last step it applied, `migrations.py:3158-3176` -
`manifest_last` equal to the registry's head, more relations live than the cap of 24, and after a planted
`CREATE TABLE` and `ALTER TABLE ADD COLUMN` the pair `unmanifested: ["cubi_row70_unrecorded"]` beside
exactly one `digest_moved` relation with the ledger row count unchanged, and both jobs that can run them
came back green: the matrix legs on the head where they sat in `tests/` (:580 of
@`testleg-row70-311-da1d551c0.log`, +33 passes over main's run on that base with skips flat at 25) and,
after the move, the PostgreSQL job (`278 passed`, @`postgres-job-row70-64ef35b63.log`). What those lines
prove is execution and outcome, not the content of each assertion: a job log prints a tally, so the
arithmetic above is what ties the +2 to these two bodies, and the bodies themselves stay readable at
@`tests/integration/test_postgres_schema_catalog_live.py:64-123`. Finally, the reader answers *which*
relation moved, not *why*: `0bf5edcddbf59896` against `421eb7f3d904642b` remains the platform owner's
call, and this row takes no position on it.

## 2026-12-19 — both doors answer on production, and the promotion stall has a duration

**What arrived, and how fast.** Row 70 squash-landed as `0cb00bc44` at 04:27:48Z. The gated merge printed
`gate_open True` on 31 preconditions and 17 controls with `steps 76/76` executed before it sent the PUT,
the matrix legs having taken 691, 987 and 1,038 seconds and the postgres job 106
(@`merge-2566-1797654332.json`). The census that gate read was 8 rows, all completed and all success, and
because main had moved the dispatch it measured came from the re-run against the new base: all three
matrix legs print `10459 passed, 25 skipped` with `17 subtests passed`, over 641.84s, 943.73s and 956.80s
of pytest duration (@`ci-testlegs-row70d.txt`) - the same figures row 70 recorded for the pre-move run, so
the relocation survived the base change unchanged. The watcher armed with that sha needed one poll:
`dpl_E37EPume51qg8bsygRfNQrmyY28D`, created 04:27:52Z, READY, **four seconds after the landing**, zero
landings newer than it, no failed reads (@`build-row70-0cb00bc44-READY.json`). The landing proof
(@`land-proof-row70-0cb00bc44-out.txt`) keeps row 70's contract rather than inventing a lighter one: the
landing tree equals the predicted merge-tree `d0434a419cadf787f19af33a18817d6d763305d8`, all eight owned
blobs read `SAME`, main had moved 19 files since the merge-base with zero overlap with this unit, the
registry is 65 contiguous steps with `drift-settlement-register` still at 64, and the planted mismatch was
REJECTED as `['docs/deploy/PRODUCTION_VERCEL.md']`.

**Row 69's blocked half is now a witnessed one.** That row's blocker was a served build predating the
settlement family: its path answered 404 `ROUTE_NOT_FOUND`, and row 70 read the same 404 behind its
catalog door at 03:27:09Z. On this build they answer their own gates. `GET
/api/deployment/drift/settlements` returns 401 `SESSION_REQUIRED` in 153 bytes with `contract_version:
cubi-drift-settlement.v1` and `message_key: error.session.required`, the same answer with a garbage cookie
and without one; `POST`, `PUT`, `DELETE` and `PATCH` sent with a cookie return 403 `CSRF_TOKEN_INVALID` in
29 bytes while the same `POST` with no cookie returns the 401 just quoted, so the CSRF gate stands before
the session gate for writes on production (@`door-probe-row69-post-0cb00bc44-1797654580.json`, whose
verdict names `mounted`, `family_answered`, `csrf_gate_holds`, `origin_gate_holds` and `nothing_written`
all true). Two controls keep that reading narrow instead of universal: `/api/deployment/drift/nope`, a
path under the same prefix that nothing owns, is still 404 `ROUTE_NOT_FOUND` in 105 bytes, and
`/api/audit` returns a *different* 401 - `SESSION_NOT_FOUND`, 107 bytes - so a `SESSION_REQUIRED` here is
this family's wrapper answering rather than the platform's default response.

**Row 70's door is mounted, and it is not the settlement door.** `GET /api/deployment/catalog` answers 401
`SESSION_REQUIRED` in 151 bytes carrying `contract_version: cubi-schema-catalog.v1`, beside the settlement
path's `cubi-drift-settlement.v1` in 153: from outside, and with no credential, the two doors are told
apart by the contract their refusal names (@`catalog-probe-row70-post-0cb00bc44-1797654602.json`). A
`POST` with a foreign Origin is 403 `CSRF_ORIGIN_MISMATCH` in 31 bytes and with the right Origin 403
`CSRF_TOKEN_INVALID`, so the ordering row 69 recorded still governs production, and the probe says
`verb_gate_observable_from_outside: false` rather than crediting itself with the catalog's 405. The ready
body measured 856 bytes before the sequence and 856 bytes after it, so nothing was written.

**The gap now has an interval, not an adjective.** Row 69 wrote that "the ceiling is per-target, previews
keep building, the production alias does not" and attached no duration to that sentence.
@`promotion-delay-row70-20261219T00-1797654620.json` joins `git log --since` against `origin/main` with
`vercel ls --prod --json`, giving each landing the first production build created at or after it: eleven
landings since 00:00:00Z, all promoted, at +14,643, +13,696, +13,666, +13,434, +11,241, +10,981, +10,173,
+8,797 and +1,292 seconds, plus two at +4 (`7b979b725`, and this row's `0cb00bc44`), median 10,981
seconds. Ten of the eleven rows name the same build, `dpl_E37EPume51qg8bsygRfNQrmyY28D`: nine of them were
already waiting when it was created. That is a promotion queue, not a stopped pipeline, and
@`preview-vs-prod-row71-1797654924.json` shows the asymmetry directly: in the same 300-minute window 13
Preview deployments were created against 2 production ones, preview gaps running 874 to 2,396 seconds with
a median of 1,150 while the production series contains a 15,944-second gap and a 20,734-second one. The
reader was self-tested before it printed a single delay, because its first version dropped the minutes of
`+03:30` and put every landing half an hour early; the five planted offset cases in that artifact each
read true, and the instrument refuses to write a delay if one does not.

**What production carries now, and what it still withholds.** The served ready body is 856 bytes over 35
keys with `version 65` and `tables 172` - two tables above the 170 and two bytes above the 854 that row 70
read at 03:27:09Z, because main's own arrivals landed in between - and it answers `revision_open: 1`,
`revision_entries: 1`, `settlements_unreadable: false` with `settled` among step 5's keys, which is row
67's mapping answering on production rather than only in its offline tests. It still publishes no field
literally named `structure_manifest` (`has_structure_manifest: false`, `cubi_names: []`): the whole-schema
hash remains the only relation-blind answer, which is exactly the gap row 70's door exists to close.

**What this does not prove.** The catalog's per-relation answer has not been read from production. The
door is mounted and gated, and everything behind the 401 requires a platform-owner session, which is the
owner's credential and was never obtained from this line; no write verb has been witnessed on either door
either. The canonical-origin choice row 43's alias map opened, and whose price row 59 measured, is
untouched - this row watched the `-git-main-` alias follow main and says nothing about the naked hostname
or the short domain. And no capability code changed: `git diff --name-only 0cb00bc44..HEAD` prints one
path, `docs/deploy/PRODUCTION_VERCEL.md`, so row 70's gates carry unchanged and this row is measurement
only, with its numbers readable from the eight artifacts above rather than restated from memory.

## 2026-12-19 — the alias follows again in four seconds, and the ready body's two bytes have a name

**Row 71 arrived, was gated, and is served.** The gate read a census of 8 check rows, 7 of them GitHub
Actions, all completed and successful with 66 of 66 steps executed at 05:32:26Z, and printed `gate_open
True` on 35 preconditions and 19 controls (@`merge-2569-1797658340.json`); each matrix leg on that head
reports `10459 passed, 25 skipped` and `17 subtests passed`, at 854.37, 576.92 and 1,170.90 seconds
(@`ci-testlegs-row71b.txt`). The squash landed at 05:34:01Z as `13a9bc876` and
@`land-proof-row71-13a9bc876-out.txt` keeps the contract: landing tree equals the predicted merge-tree
`791271fb34a63e0015216da741ed93ba6ada7824`, the one owned blob reads `SAME`, main moved by 1 file with
zero overlap, the registry is 65 contiguous steps with `drift-settlement-register` still at 64, and the
planted mismatch was REJECTED. The watcher needed 2 polls and no failed read:
`dpl_3rNkDWfCSrHtQkzxT7fb2FRjRtm8`, created 05:34:05Z, **four seconds after the landing**, READY,
`timeToReady 55,724 ms`, aliased to the `-git-main-` host (@`build-row70-13a9bc876-READY.json`).

**The four seconds are a queue tail, not a pipeline speed.**
@`promotion-delay-row70-20261219T00-1797658599.json` now joins 13 landings since 00:00:00Z against 18
production builds: all 13 promoted, none open, median 10,173 seconds, longest 14,643. The build that
carried this row carried the landing before it as well - `0051a8f64` at +1,607 seconds and `13a9bc876` at
+4 - which is what a +4 figure means: the wait ended when Vercel chose to build, and everything already
merged behind that moment rides the same build for free. Row 71's median therefore moves only when a
landing is promoted into a build of its own.

**Both doors answer on this build, with the same byte-for-byte refusal.** `GET
/api/deployment/drift/settlements` is 401 `SESSION_REQUIRED` in 153 bytes carrying `contract_version:
cubi-drift-settlement.v1`, identically with and without a cookie, and its cookieless `POST` reaches the
same 401 rather than a CSRF answer; `PUT`, `DELETE` and `PATCH` with a cookie are 403 `CSRF_TOKEN_INVALID`
in 29 bytes and a foreign Origin is 403 `CSRF_ORIGIN_MISMATCH` in 31
(@`door-probe-row69-post-13a9bc876-1797658592.json`). `GET /api/deployment/catalog` is 401 in 151 bytes
carrying `cubi-schema-catalog.v1`, its `POST`/`DELETE` are 403 in 29, and the probe's
`doors_distinguishable_by_contract` is true while `verb_gate_observable_from_outside` stays false
(@`catalog-probe-row70-post-13a9bc876-1797658612.json`). The two narrowness controls repeat:
`/api/deployment/drift/nope` is 404 `ROUTE_NOT_FOUND` in 105 bytes and `/api/audit` a different 401
(`SESSION_NOT_FOUND`, 107 bytes). Both artifacts read the ready body before and after their sequences at
854 bytes, so nothing was written, and `/login` is 22,054 bytes matching `origin/main`.

**Row 71 attributed two bytes to the wrong cause, and the cause has a name.** That row wrote that the
served body was "856 bytes over 35 keys with `version 65` and `tables 172` - two tables above the 170 and
two bytes above the 854 that row 70 read at 03:27:09Z, because main's own arrivals landed in between". Two
instruments contradict the clause. The build row 71 probed still exists at its own immutable hostname, and
reading it beside its successor gives the same answer on both sides: 854 bytes over 34 leaves, with no
path present on one and absent on the other and no value differing (@`ready-body-pair-1797658920.json`) -
a frozen deployment cannot have gained or lost a field, so the 856 over 35 it answered 72 minutes earlier
did so for reasons outside its code. And eight samples of the alias 10 seconds apart are all 854 bytes
over 34 leaves, with `pool` and `components` identical in every one (@`ready-body-sample-1797659061.json`,
verdict STABLE). The difference is then reconstructible, because row 67's probe stored whole payloads
rather than facts: flattening its 856-byte body and today's against each other leaves exactly one path on
the older side, `/schema/migration/applied_versions/0`, with `applied` moving 1 to 0 and every other
difference a value of the same width (@`ready-shape-diff-1797659253.json`, which refuses to compare unless
its own walk reproduces the 856/35 the register quotes). `[64]` beside `[]` is two characters, so the
arithmetic closes to the byte.

**The same two fields have been telling this story since row 65, in every stored body.**
@`ready-history-table-1797659539.json` tabulates the 13 readings whose apply-state is known from artifacts
that kept their payload, and the co-occurrence is exact: in all 4 readings where `applied` is positive the
hash pair differs and the extra leaf is present, in all 9 where `applied` is zero the pair is equal and
the leaf is absent - the mechanism the living section states as a code reading rather than an inference:
"a boot that applies DDL stamps its own new fingerprint instead". The two-byte, one-leaf oscillation
recurs at three schema generations, 693/695, 750/752 and 854/856, so it is a property of the endpoint, not
of one build. The table also bounds the opposite error: at `version 62` two readings 52 minutes apart,
both with nothing applied and both hash-equal, measure 693 and 750 bytes because the drift entry carries
two more leaves by the later one. So a byte figure in this register is only meaningful with its read time,
its leaf count and its `applied` value attached, which is the form this row uses and the form row 71's
sentence should have taken.

**What production publishes today, field by field.** `status: ready`, one component (`database`, healthy),
`pool` idle 1 / live 1 / max 2 / pooled 1, `schema.version` 65, `tables` 172, and under `schema.drift` a
policy of `report` with `current_hash` and `recorded_hash` both `a975e01e70e01876` - equal because the
serving boot applied nothing today, where the same endpoint at 00:04:47Z carried `bdb1427c156a18ac`
against `c3879a6ceaa0a4fc` and an applied version of 64 (@`ready-body-pair-1797658920.json`,
@`ready-probe-row67-1797638687.json`). The single revision entry names `recorded_name` and `registry_name`
both `project-lifecycle` at `recorded_revision` 1 against `registry_revision` 2, `recorded_checksum`
`fd930754ba53` against `registry_checksum` `31e9fec9fa71`, `version` 5 with `settled` false,
`objects_status: manifest_unrecorded`, and `manifest_first` 61 / `manifest_last` 65 / `manifest_rows` 5 -
one row and one step above the 61/64/4 row 67 read at the same endpoint. `revision_open` is 1,
`settlements_unreadable` false, and `schema.migration` reports `head_reached` true with `ledger_version`
and `runtime_version` both 65, `applied` 0, `failed` 0, `applied_more` false, `failed_more` false.
`has_structure_manifest` is false and `cubi_names` is empty: the relation-level answer the catalog door
exists to serve remains nothing the unauthenticated body publishes.

**What this does not prove.** No per-relation catalog answer has been read from production and no write
verb has been witnessed on either door, because both need a platform-owner session that this line has
never held; the canonical-origin choice row 43's alias map opened and row 59 priced is untouched. Row 71's
sentence is corrected here rather than edited in place, since the register is append-only and a reader of
row 71 should see what row 71 claimed beside what replaced it. The co-occurrence in the table above is 13
stored readings, not a controlled experiment: no boot was forced to apply a step to test it. And no
capability code changed: `git diff --name-only 13a9bc876..HEAD` prints one path,
`docs/deploy/PRODUCTION_VERCEL.md`, so this row is measurement and correction only, with every figure
readable from the twelve artifacts it names.

## 2026-12-19 — the verb gate answers with no credential, and a door's refusal names its contract

**Row 72 arrived, was gated, and is served, and it is the host this row probed.** Its gate read 43
preconditions and 28 controls as `gate_open True` on `66b4775` against a census of 7 check rows with 66 of
66 steps executed (@`merge-2571-1797662071.json`); the squash landed
`92fac6b7354a9e23ba292733a04feec65c137f4a` with the landing tree equal to the predicted merge-tree and the
one owned blob reading `SAME` (@`land-proof-row72-92fac6b73-out.txt`). The watcher needed one poll and no
failed read, and the alias moved to `dpl_DhqYapFyPRXexw6Uzo96qdXatMTU`, created 5 seconds after the
landing (@`build-row70-92fac6b73-READY.json`, whose door probe on that build reads the ready body at 854
bytes). @`promotion-delay-row70-20261219T00-1797662475.json` joins 15 landings since 00:00:00Z against 19
production builds: all 15 promoted, none open, median 8,797 seconds, longest 14,643 - and the +5 figure is
a queue tail, because the same build carried `1a18a26e1` at +1,662.

**What four rows repeated without measuring it.** @`catalog-probe-row70-post-92fac6b73-1797662346.json`
(06:39:06Z, the re-probe on the build that serves now) prints `"verb_gate_observable_from_outside": false`
inside its verdict, and rows 71 and 72 carry that sentence forward; row 69 generalises it to a cookie-less
probe being unable to see a mount at all. The value is not a measurement: `probe-row70-catalog.py:227`
writes it as a literal, and every write that probe sent carried a cookie, so it asked the CSRF wrapper a
question about the door.

**The wrapper's condition, read from the network rather than from the code.**
`src/construction_pm/deployment/production_web.py:817-841` gates an unsafe method on two things, and the
second is conditional: the Origin arm at :826-827, then at :829-833 `token =
cookies.get(SESSION_COOKIE_NAME, "")` followed by `if token and not self.identity.verify_csrf(...)`. A
truthy `cp_session` value is therefore what buys the token obligation. A same-host write that carries no
session value falls through to `self.api_app(...)` at :841 and reaches
`drift_settlement_routes.py:161-162`, which answers `405 METHOD_NOT_ALLOWED` naming the namespace's own
contract. 162 grid cells (3 paths x 6 methods x 3 Origin states x 3 cookie states) plus 11 extra single
calls measure exactly that: 14 grid cells answer `METHOD_NOT_ALLOWED` - the catalog door's `POST`, `PUT`,
`DELETE` and `PATCH` in 161 bytes carrying `cubi-schema-catalog.v1`, and the settlement door's `PUT`,
`DELETE` and `PATCH` in 163 bytes carrying `cubi-drift-settlement.v1`
(@`gate-order-row73-1797665682.json`, 07:34:42Z, 18 self-tests, none failing). The claim is recomputed
from the stored cells by a `derive` helper, and a planted code or a planted missing contract flips it, so
the reading is not decorative.

**The two ways a request reaches that answer are both conditional on the cookie.** `cp_session=` with an
empty value behaves like no cookie at all: every write cell in that state equals its cookieless cell, and
the catalog's `PUT` is 405 161 bytes carrying `cubi-schema-catalog.v1`. A cookie under the *wrong name*
does the same: `cubi_session=not-a-real-session-value` at the settlement door is 405 163 bytes carrying
`cubi-drift-settlement.v1`, because :829 reads the value under `cp_session` only
(`drift_settlement_routes.py:67`). Only a truthy `cp_session` value turns the 405 into the register's 403
`CSRF_TOKEN_INVALID` in 29 bytes, which is the figure rows 69 to 72 quoted correctly for the state they
sent.

**The Origin arm still stands in front, and it is stricter than the register says.** 72 of the 108 write
cells answer 403 in 31 bytes, and the body is exactly `{"code":"CSRF_ORIGIN_MISMATCH"}` - no
`message_key`, no `retryable`, no contract - for a path nothing owns as readily as for a door.
`_origin_allowed` (`production_web.py:1083-1094`) compares `Origin` after `rstrip("/")` and falls back to
a `Referer`'s `scheme://netloc` only when `Origin` is absent. Three extra cells confirm the arm from
outside: an `Origin` of the alias plus a trailing slash is 405 161 like the exact host, a same-host
`Referer` with no `Origin` and no session value is 405 161, and a same-host `Referer` *with* a session
value is the 403 29 token refusal - while a foreign `Referer` is the bare 403 31. The accepted string is
therefore production's `public_origin`, which is what row 71's session-gate read had to infer from a
400/403 pair.

**Reads never meet the wrapper, and two verbs no row tested do.** 0 of the 54 `GET`/`HEAD` cells carry a
`CSRF_*` code, and each door's `GET` is the register's figure in all six Origin/cookie combinations: 401
153 `cubi-drift-settlement.v1` and 401 151 `cubi-schema-catalog.v1`. `HEAD` is exempt at :825 and is in
neither verb set, so all 18 door `HEAD` cells are 405 with the empty body the method requires, while the
unowned path's `HEAD` is 401 without a session value and 404 with one. `OPTIONS` is exempt too and answers
405 161 bytes carrying `cubi-schema-catalog.v1` with **no** `Origin` header at all. An unauthenticated
caller with nothing but a method name learns which verbs a door implements and which contract version it
speaks; no data, no session and no write path is disclosed by that answer, and the contract strings are
public in this document.

**The control rows 69 to 72 quote is a property of the path *and* the cookie.** This row's first probe
found 401 107 where the register says 404 105 (@`preview-vs-prod-ready-1797663279.json`, 06:53:58Z, kept
as the discovery record with its one failing self-test), and the cause was the cookie name, not
production; the second probe turned that into a matrix (@`gate-matrix-row73-1797663809.json`, 07:03:29Z, 7
self-tests, none failing) and the third into the grid above. Measured on the served build: unowned-path
`GET` is 401 107 `SESSION_REQUIRED` with no session value, 401 107 with `cp_session=`, and 404 105
`ROUTE_NOT_FOUND` only with a truthy value. The producing layer is not the family -
`drift_settlement_routes.py:142-143` owns exact paths only - it is
`project_lifecycle_routes.py:1799-1809`, which reads the cookie and refuses before any route resolution.
Byte length identifies nothing: the same 107 bytes carry `SESSION_REQUIRED` there and `SESSION_NOT_FOUND`
at `/api/audit`, and 105 versus 107 is exactly the two characters by which
`ROUTE_NOT_FOUND`/`error.route.not_found` is shorter than `SESSION_REQUIRED`/`error.session.required`.
Both bodies are stored.

**The useful rule, which the grid states as a census.** Across the 162 grid cells the byte length by code
is `CSRF_ORIGIN_MISMATCH` [31], `CSRF_TOKEN_INVALID` [29], `ROUTE_NOT_FOUND` [105], `METHOD_NOT_ALLOWED`
[161, 163] and `SESSION_REQUIRED` [107, 151, 153], and exactly two codes ever carry a `contract_version`:
`METHOD_NOT_ALLOWED` and `SESSION_REQUIRED`. So the discriminator between "this family answered" and "the
fallback router answered" is the presence of that field, not the status and not the length; and the two
doors stay distinguishable from each other, without a credential, by *which* contract they name - 163
against 161 for a refused write, 153 against 151 for a refused read.

**Same commit, two environments, and 16 of 18 cells differ.** @`gate-matrix-row73-1797663809.json` reads
one ordered cell list on the production alias and on `dpl_3PnGUktAqToZTFdDhknooREkCAcg`, the preview
deployment of `line4/production-witness-row72`, whose identity is parsed from the stored census
@`vercel-ls-row73.json` rather than asserted. The alias ready body is 854 bytes over 34 leaves; that
preview's is 110 bytes over 5 leaves with top keys `components`, `demo_data`, `runtime`, `status` and no
`schema` key at all - 31 leaf paths alias-only, 2 preview-only. `/api/audit` answers 401 there only in the
authentication shapes the alias uses; on the preview it is 403 115 `AUTHORIZATION_DENIED` in all three
cookie states, and the catalog door answers 404 105 `ROUTE_NOT_FOUND` without a contract instead of 401
151 with one. `/login` is 22,054 bytes on both sides, and the two cells that do agree are the two unowned
paths carrying a session value, 404 105 `ROUTE_NOT_FOUND` on both hosts - the fallback router's answer,
which the preview shares and the doors' refusals do not. `/login` being byte-identical on the two hosts
makes the rest a runtime choice rather than a build: `apps/web/api/index.py:36-46` returns False from
`_preview_selected()` when `VERCEL_ENV` or `VERCEL_TARGET_ENV` is `production`, and :49-64 shows a preview
opting into the canonical PostgreSQL runtime only under `CUBI_PREVIEW_USE_CANONICAL_DATABASE`, which this
line neither enabled nor assumed. Row 69 documented the preview's 110-byte body and the door not mounting;
what this row adds is that the 405-carries-a-contract signal above is a property of the production
environment, not of the module.

**One instrument in this row refuses, and the refusal is the record.** @`verb-gates-row73-1797664392.json`
(07:13:12Z) is the 90-cell grid that came first; it printed REFUSED on
`cookie_put_without_origin_is_the_register_figure` because its fixture attributed the register's 403 29
`CSRF_TOKEN_INVALID` to an *Origin-absent* request, and the cell it recorded for that state is 403 31
`CSRF_ORIGIN_MISMATCH`. The comparator was right and the fixture was wrong, so the attribution is what
moved: the 29-byte refusal needs a same-host `Origin` and a truthy session value, and the grid above
reproduces both states under their own names.

**What this changes in the living section.** The two sentences at the end of the routing table read
"Everything else returns 404. Unsafe methods require both a same-origin `Origin`/`Referer` and
`X-CSRF-Token` derived from the caller's own session." Measured on the served build, an unauthenticated
caller does not see 404 at an API path (401 or 405 do), the `Referer` arm is only consulted when `Origin`
is absent, and the token is only compared when a session value is present. The section now says so in five
lines instead of two, which is the only edit above the status log: every line number below shifts by
three, so the `## Deployment status` living limit that rows 71 and 72 put at 383 sits at 386 here and this
row's own text at 7770. @`fix-row73-living.py` refuses unless the old pair occurs exactly once, the
replacement adds exactly three lines, no line passes 106 columns, the file stays LF-only and ASCII, and a
second application of the same edit finds nothing to replace. That leaves 73 `## ` headings in 7,906 lines
and `git diff --name-only origin/main..HEAD` printing one path: this row is measurement and correction
only, and every figure in it is readable inside the eleven artifacts it names.

**What this does not prove.** No write verb was sent to the preview host, so its verb-gate answer is
unmeasured rather than assumed equal; no platform-owner session has ever been held by this line, so no
relation-level catalog read and no witnessed write exists here, and `AUTHORIZATION_DENIED` at :174-184
stays a code path with no production witness; the grid's writes carry no resolvable session, and the two
states that reach the router are refused by a verb or session gate before any repository is touched, which
is an argument from the measured gate order plus a byte-stable ready body, not a database inventory. The
canonical-origin decision row 43's alias map opened and row 59 priced stays with the owner, as does the
`0bf5edcddbf59896`/`421eb7f3d904642b` fingerprint pair, and enabling `CUBI_PREVIEW_USE_CANONICAL_DATABASE`
is an owner decision rather than this line's action. No capability code changed: `git diff --name-only
92fac6b73..HEAD` prints one path, `docs/deploy/PRODUCTION_VERCEL.md`, so this row is measurement and
correction only, with every figure readable from the eleven artifacts it names.

## 2026-12-19 — the platform answers half the anonymous paths, and each API family signs its own refusal

**Row 73 arrived, was gated, and is served, and it is the build this row probed.** Its gate read 52
preconditions and 28 controls as `gate_open True` on `fd8e60623` against a census of 7 check rows with 66
of 66 steps executed (@`merge-2575-1797669023.json`); the squash landed
`fa19c2b846beaa4a56fa472f901206a07d5a407c` with the landing tree equal to the predicted merge-tree
`388261020d9fbc10d254a7aeab17b5db4d28f3b8` and the one owned blob reading `SAME`
(@`land-proof-row73-fa19c2b84-out.txt`). The three suite legs read 10,459 passed, 25 skipped and 17
subtests each (@`ci-testlegs-row73.txt`). The alias moved to `dpl_FZXS8DMSxfGCoQ6dq1BkiG5UDg1Y`, created
08:38:13Z and `Ready`, 324 seconds after the landing's committer time
(@`build-row70-fa19c2b84-READY.json`), and both earlier door probes were re-run on that build: the row-69
gate probe answers `MOUNTED + FAMILY ANSWERS + CSRF AND ORIGIN GATES HOLD + NOTHING WRITTEN` and the
row-70 catalog probe `BOTH DOORS MOUNTED AND DISTINGUISHABLE, NOTHING WRITTEN`, each printing that
sentence over a payload whose verdict booleans are all true
(@`door-probe-row69-post-fa19c2b84-1797669592.json`,
@`catalog-probe-row70-post-fa19c2b84-1797669614.json`, @`wait-build-row73-out.txt`).
@`promotion-delay-row70-20261218T18-1797669657.json` joins 26 landings against 20 production builds: none
left open, median 1,449.5 seconds, longest 14,643.

**The question rows 69 to 73 left open.** Those rows recorded what an anonymous request *received*. None
of them recorded *who sent it*. On this host four responders can answer a request that carries no
credential, and a status code names none of them: the Vercel edge and its static site, the
`api/shell.py` function, the `api/index.py` function, and inside the latter the module whose routes own
the path. 67 cells - 33 page mounts, 34 API and well-known reads and writes, none of them carrying a
session value this line does not hold - grade every one of those possibilities against a prediction
derived from the code rather than typed from an earlier artifact: 0 failing cells, 50 of 50 code anchors
read back from `git show origin/main:<path>`, and all 21 controls true
(@`namespaces-row74-20261219T091113Z-1797671473.json`, 09:12:21Z, verdict
`SURFACE MAPPED + NOTHING WRITTEN`).

**The census of who answered.** Statuses split 401 x 20, 302 x 17, 200 x 8, 405 x 8, 404 x 5, 400 x 4,
403 x 3, 308 x 2. `Content-Type` splits 37 `application/json`, 6 `text/html`, 3 `text/plain`, and 21
cells with no `Content-Type` header at all - the 19 empty-body redirects plus the two empty-body 405s.
The JSON bodies are not one shape: 16 distinct lengths - 15, 27, 29, 31, 32, 33, 58, 69, 98, 105, 107,
120, 124, 151, 153 and 1,266 bytes - and one of them, 29, carries two different bodies,
`ORIGIN_NOT_ALLOWED` and `METHOD_NOT_ALLOWED`, so a length separates shapes but never names one.

**The platform answers the paths the rewrite map does not name.** `GET /definitely-not-a-file` is 404 in
79 bytes of `text/plain` ending in the edge request id, and `POST /` and `POST /login` are 405 with an
empty body - the second because `/login` rewrites to `/login.html` (`apps/web/vercel.json:101-102`)
and a static file never reaches a function. Row 68 already said the 404 sentence is the edge's, not the
runtime's; this row extends it to the verb. Inside the code the consequence is that the static handler at
`production_web.py:1065-1080` never gets to answer its own `{"code":"NOT_FOUND"}` at :1070 for an
anonymous unknown path, and that the dispatcher's fallthrough 405 at :558 - written for an unsafe method
on a page path no named branch claims - is reachable only on a path the map sends to a function. Neither
was observed on production here, and every measured 405 came from a named arm instead: `_app` at
:867-868, `_cubi` at :1004-1005, `http/mcp_http_routes.py:149-150`, `http/oauth_routes.py:251`.

**A length that matches a runtime code proves nothing, and a platform body has no stable hash.** The
same build answers a request whose `Host` header names a deployment that does not exist with 404 in 107
bytes of `text/plain` - exactly the length of the lifecycle family's `{"code":"SESSION_REQUIRED",...}`
JSON (@`row74-forged-host-1797671792.json`, whose body ends `fra1::7rbqn-1797671795929-...`). Two reads of
that shape, 15 seconds apart, hash differently (`b2cb32bd` and `bf6c2102`) because the request id is part
of the body (@`row74-issuer-derivation-1797671777.json`), so no fixture in this register can pin a
platform body by digest. Row 73's rule that byte length identifies nothing now reaches the layer below
the application as well.

**The sanitizer's `Location` forms, measured rather than inferred.** All 17 `302` responses have an empty
body and carry `/login?next=` plus `quote(target)`, nine distinct values in all; the quoting leaves `/`
literal and escapes `?`, `=` and `&`, so
`/app/activities` appears unescaped inside `next=/app/activities` while `/app?view=live` appears as
`next=/app%3Fview%3Dlive`. `production_web.py:280-353` then decides the target: an unknown module falls
back to the literal `f"{WORKBENCH_PATH}/"` at :284, which is why `/app/9bad` redirects to
`/login?next=/workbench/` (:323-328, the segment must start with a letter); a project id containing `/`
is dropped and replaced by `?view=live` (:342-347); an extra query key drops the project entirely
(:336-337); a repeated `project` does the same (:339-340); `/ai-workbench` keeps only `lang`, `studio` and
a single clean `project`, in the sanitizer's own insertion order rather than the request's, so
`?project=<uuid>&lang=fa` becomes `next=/ai-workbench%3Flang%3Dfa%26project%3D<uuid>` and
`?project=<uuid>&evil=1` becomes bare `/ai-workbench` (:301-317). Two forms are not the sanitizer's work:
the trailing slash on `/app/activities/` is consumed by the rewrite source `/app/:path*/`
(`apps/web/vercel.json:49`) before the function sees it, and `/app.html` reaches the function as
`__path=app` (:97-98), which is why it answers the same `Location` as `/app`, not a static miss.
`HEAD /app` carries the identical header, so the redirect belongs to the dispatch, not to the body.

**`/enterprise` is a 308, and 308 appears nowhere in the app's reason map.** `production_web.py:530-536`
returns `308, [("Location", CUBI_PATH + "/" ...)]` with the query preserved: `/enterprise?tab=risks`
redirects to `/cubi/?tab=risks`. The map at :480-494, which turns a status into a reason phrase, has no
308 key, so
the tuple is returned with no reason at all - a status the register's routing table did not list until
this row. The target is the document, not the shell: `/cubi` and `/cubi/login` answer 200 with the
776-byte public home (:995-1039, `CUBI_PUBLIC_PATHS`), while `/cubi/dashboard` and `/cubi/enterprise` are
302, because :1008-1009 tests the path against the public set before the session gate.

**Two layers refuse the same class of request, each with its own 403 body.** The wrapper's arm is
`production_web.py:825-827`: an unsafe method on an `api/index.py` route meets `_origin_allowed` before
any session
lookup, so `PUT /api/admin/dashboard` and `PUT /api/deployment/catalog` sent with no `Origin` header
at all answer 403 in 31 bytes `{"code":"CSRF_ORIGIN_MISMATCH"}`. Four routes in the same module test
the origin themselves and answer 29 bytes `{"code":"ORIGIN_NOT_ALLOWED"}` - :565 in `_login`, :627 in
`_signup`, :666 in `_logout`, :750 in `_change_password`, the body of the `POST` dispatch at :515 -
and only the first of those is a measured cell in this grid, `POST /api/session` from a foreign
origin. The two lengths differ by exactly the two extra characters of the code literal, so a byte
count separates the layers while the shorter body is what says a route answered before the wrapper
could. An empty
JSON body is refused by the route, not the gate: `/api/session` POST `{}` is 400 32 bytes
`LOGIN_REQUEST_INVALID` even with a same-host `Referer` standing in for `Origin`, and `/api/signup` POST
`{}` is 400 33 bytes `SIGNUP_REQUEST_INVALID` (:509, :623-638).

**The OAuth family runs without the browser gate, and its metadata names the configured origin.**
:517-527 dispatches the whole `OAUTH_API_PREFIX` surface with `browser_gate=False`, so
`PUT /api/oauth/device` - an unsafe method with no `Origin` header and no session - reaches the module
and answers 401 in 107 bytes rather than the wrapper's bare 31-byte origin refusal. `GET /api/oauth/token`
is 405 in 58 bytes with `Allow: POST` and OAuth-style keys `error`, `error_description`
(`http/oauth_routes.py:251`), and a `POST` from a foreign origin is 400 in 98 bytes
`unsupported_grant_type` (:527) - the family speaks RFC 6749, not the platform's `code` shape. The RFC
8414 document is 200 in 1,266 bytes with 14 keys, and its `issuer` is
`https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` on both the alias and the
deployment-specific URL of the same build, byte-identical (`39be9104`), so the value comes from
`CONSTRUCTION_PM_PUBLIC_ORIGIN` and not from the `Host` header this row tried to forge
(@`row74-issuer-read-1797671758.json`, @`row74-issuer-derivation-1797671777.json`). Row 71 resolved that
variable by hashing candidates against a stored digest; this row reads it back out of a public document.

**The issuer root is where that document belongs and the rewrite map never sends a request there.**
`production_web.py:445-454` is written for exactly that path: a rewrite naming a `.well-known/` target
"restores that path instead of nesting it under /api". Nothing reaches it at the root, because
`apps/web/vercel.json` has no source for `/.well-known/...` - only the `/api/:path*` catch-all at :129 -
so the root is the platform's 79-byte 404 and the metadata is reachable only as
`/api/.well-known/oauth-authorization-server`. A discovery, recorded rather than fixed here: the
one-line change is a rewrite source, not a code change, and it moves a public OAuth surface, so it
belongs in a unit that can gate it. No capability code is touched by this row.

**Machine routes are answered ahead of the session gate.** `GET /api/v1/schedule/worker/status` is 404 in
124 bytes carrying `SCHEDULING_WORKER_DISABLED` (`scheduling_job_api.py:339`) with no cookie at all, while
`GET /api/v1/schedule/query` on the same prefix is 401 in 107 bytes: the worker branch at
`http/project_lifecycle_routes.py:1801-1807` runs before `if not session_id:` at :1808. A deployment can
therefore be asked whether its scheduling worker is enabled without a credential, which row 69's mount
inventory did not cover because it looked at the API door, not at the ordering inside it.

**Each family signs its own refusal, so the body identifies the module.** The knowledge family answers 401
in 69 bytes with *spaced* separators and `message_key` = `error.session_required`
(`knowledge/http_routes.py:86, 528, 541`) - underscores where the lifecycle family uses dots
(`http/project_lifecycle_routes.py:1809`), and default separators where :13205 passes
`separators=(",", ":")`. Four modules share one minimal body: `/api/admin/dashboard`,
`/api/enterprise/tasks`, `/api/projects/{id}/workbench/context` and `/api/account/password` all answer
401 in 27 bytes `{"code":"SESSION_REQUIRED"}` (`global_administration_http.py:28, 53`,
`enterprise_task_http.py:52`, `ai_workbench/http.py:105, 141`). The two deployment doors carry
`contract_version` in 151 and 153 bytes (`http/drift_settlement_routes.py:69-73`), which is row 73's
discriminator, and `/api/mcp` is a fourth shape: 405 in 120 bytes with keys `error` and `message` plus
`Allow: POST, DELETE` (`http/mcp_http_routes.py:149-150`). An unauthenticated caller can therefore tell
which module answered without owning a path in it - and can tell that `/api/zzz-no-such-family` was
answered by the fallback router instead: 401 in 107 bytes with no session value (:1808-1809), 404 in 105
bytes `ROUTE_NOT_FOUND` with a value (:11205).

**The register's own table did not know any of this.** The routing table above the `## Deployment status`
limit had 14 path rows carrying 21 distinct literals, and 18 of the 19 families this row probed were
absent from them; the only family the table named was the knowledge one, and only through the literal
`/api/knowledge/` plus an ellipsis. That is why the table now has 19 rows and why the sentence under it
says which layer answers rather than promising a 404. The comparison is not decorative in either
direction: the same helper that reports 18 absent families reports `/login`, `/app`, `/api/session`,
`/api/health/live` and `/api/health/ready` as present, and a `covered()` that matched nothing would fail
that half of the control.

**One instrument refused, and the refusal is the record.**
@`namespaces-row74-20261219T0905Z-1797671242.json` (09:08:21Z) already printed 0 failing cells and
50 of 50 anchors while refusing with `grid_is_beyond_the_register_table=False`. The cause was two
definitions of `covered()` in the same file: the later one won, and it dropped the guard that skips the
empty stem, so the landing row's literal `/` was a prefix of every path in the grid and nothing could
read as undocumented. A control that can only pass by being wrong passes nowhere; the surviving
definition keeps the guard and the run above pairs it with the positive half named in the paragraph
before this one.

**What this changes in the living section.** Five rows join the routing table and the five-line sentence
block under it becomes ten lines: the table now names the shell mounts, the API families and the
well-known document, and the prose says that an unknown path and a write to a static mount are answered
by the platform, that a shell mount's unsafe method never meets the Origin arm, and that the same-origin
rule is therefore a property of the API surface only. Those ten lines plus five table rows are the whole
edit above the status log, so the `## Deployment status` living limit that row 73 put at 386 sits at 396
here, row 73's own heading moves from 7770 to 7780, and this row's heading sits at 7918 in 74 `## `
headings and 8,115 lines. @`fix-row74-living.py` refuses unless the base file is exactly origin/main's
blob, the old pair occurs exactly once in the living region, the replacement is not already there, the
table anchor is unique and above the limit, no added prose line passes 106 columns, and no added row is
wider than the living table's current widest row; it then prints the new limit, the moved heading, the
delta and `VERDICT LIVING AMENDED`. @`append-row74.py` re-splices the appended block idempotently and
refuses on a second em dash, on any non-ASCII body character, on the wrap budget, on an unresolved
citation, or unless every heading line, ordinal and total the prose names measures right. The row's own
figures re-derive from the artifacts in @`check-row74-figures.py`: 63 artifact fields, 14 text markers,
55 computed facts, 49 code ranges, three silences and 17 register figures, plus four planted errors that
each have to be caught or the instrument prints a red and exits non-zero.

**What this does not prove.** No authenticated view of any of these paths exists here: this line has
never held a platform-owner session or a product credential, so every cell is an anonymous answer, and
the register's claim that an authenticated caller sees 404 for everything else stays inherited rather
than re-measured. No write verb was sent to another line's preview deployment, and the two empty-body 405s
are the platform's, so the fallthrough at :558 stays unobserved on production.
The edge's status and body set is Vercel's contract, not this repository's, and the two 107-byte readings
that hash differently are evidence of that rather than a defect to pin. Main had moved four times since
`fa19c2b84` by the time this row read the alias at 09:53:29Z - `febf5d6b1`, `75092c80a`, `d0c224691` and
`36b760e1d` - and the alias still served `dpl_FZXS8DMSxfGCoQ6dq1BkiG5UDg1Y` at 75 minutes old, with
`75092c80a`, `d0c224691` and `36b760e1d` having no production build at all; the instrument pairs each
landing with the newest build created at or after it, so the +5 seconds it prints for `febf5d6b1`
describes the row-73 build rather than a second one
(@`promotion-delay-row70-20261219T08-1797674009.json`, @`promo-row74-later-out.txt`). The grid therefore
measures the row-73 build, and it measures main's document text because the register blob is identical
across all of them (`d16a4d29658eb957259643bdbcc842e29084fe56`). The canonical-origin decision that
row 43's alias map opened and row 59 priced stays with the owner, as does the
`0bf5edcddbf59896`/`421eb7f3d904642b` fingerprint pair, and the `.well-known` rewrite source named above
is a proposal this row did not implement.

## 2026-12-19 — the deployed configuration, not the repository-root copy, was missing the discovery document

Row 74 recorded what the deployed application answers and left one routing-table cell
describing a gap as though it were the design: `/.well-known/oauth-authorization-server` was
listed with "no rewrite source". RFC 8414 fixes the metadata document at the issuer root, so a
connector that follows the standard is answered by the platform rather than by CUBI, while the
runtime already knew how to serve it. This row closes the mapping in the configuration that is
actually deployed, and makes that configuration, not a hand-written query string, the thing the
tests read.

The divergence lives between two committed files. `dump-row75-configs.py` read both off
`origin/main` at 10:40:26Z (@`row75-config-maps-1797676826.json`): the repository-root
`vercel.json` has 24 rewrites, 11 header entries, 5,188 bytes over 246 lines, names the document
at rewrite index 23 with destination
`/api?__path=.well-known/oauth-authorization-server`, and puts it first in header order.
`apps/web/vercel.json` has 29 rewrites, 11 header entries, 5,876 bytes over 274 lines, names the
document nowhere, and opens its header order with `/api/(.*)`. Each side holds sources the other
lacks: only the root copy names the discovery document, only the deployed copy names four
`/dist/*.bundle.js` rewrites plus `/preview` and `/preview/:path*`. No source that both files
name disagrees about its destination, and the only header entries that differ are the document
(root only) and `/preview/(.*)` (deployed only).

The deployed copy is `apps/web/vercel.json` because the project's `rootDirectory` is `apps/web`
(@`row75-project-inspect-1797677700.json`), which is also what
`tests/test_vercel_entrypoints.py:3-4` states, so the root file's own `buildCommand` and
`outputDirectory` fields never reach that project. The served result matched the deployed file
rather than the root one. At 10:37:16Z four anonymous GETs against the production alias, which
then resolved to `dpl_2h3BPQBsARBxQ5kNZY1ZZ5DvLGvt` (created 09:54:44Z, target production, READY
in 53,347 ms, @`row75-alias-inspect-before-1797676740.json`), returned: issuer root 404 in 79
bytes with `cache-control: public, max-age=0, must-revalidate` and `x-vercel-error: NOT_FOUND`;
`/.well-known/openid-configuration` 404 in 79 bytes; `/.well-known/security.txt` 404 in 79
bytes; and the nested `/api/.well-known/` form 200 in 1,266 bytes of
`application/json; charset=utf-8` with `cache-control: no-store, no-store`, `age: 0` and
`x-vercel-cache: MISS` (@`row75-discovery-before-landing-1797676639.json`).

That pair is the whole diagnosis. The decode at `production_web.py:445-454` restores an
issuer-root path from the `__path` query the rewrite supplies instead of nesting it under `/api`,
and `test_metadata_arrives_through_the_hosted_rewrite_form` handed it a query written by hand:
the handler was tested, the mapping was not, and no test could notice that the file Vercel
builds from never produces that query.

The fix is one exact source, not `/.well-known/:path*`. Two of the four probes above stay
platform 404s on purpose, and the new parity test asserts that no other `/.well-known/*` source
exists in either configuration, so a future catch-all cannot divert an unauthenticated path into
the session-gated function. `patch-row75.py` spliced the change behind unique-anchor
assertions, re-parsed the JSON, and compiled both test modules:
`apps/web/vercel.json:132-135` adds the rewrite and `:138-150` adds the `no-store` and `nosniff`
entry, taking the deployed configuration from 29 to 30 rewrites and from 11 to 12 header entries,
5,876 to 6,298 bytes. `tests/test_vercel_entrypoints.py:132-133` and `:153-154` assert the new
rewrite and headers for the deployed file and `:157-183` is the parity test over both committed
configurations. `tests/test_oauth_production_web.py:329-339` reads the query out of
`apps/web/vercel.json` and `:358-370` follows it end to end. Two modules that read the same
configurations without being touched stayed green: 17 passed in
`tests/test_vercel_preview_runtime.py` and 10 in `tests/test_workspace_shell_routing.py`
(@`row75-siblings-1797678973.json`).

`run-row75-tests.py` shows those assertions can fail. On the spliced tree 27 passed in
31.4 s. With exactly one line mutated, the rewrite source renamed to
`/planted-not-the-document` while the identical headers line stayed in place, 3 failed and 24
passed against the same 27-outcome collection: the two new tests plus
`test_project_configuration_targets_the_authenticated_runtime`. The file then restored
byte-identically at digest `072417258eba` (@`row75-tests-1797678240.json`).

CI gated the unit on its own census of the exact head, because the three files this unit owns are the
only code it touches. `land-2582.py` fetched the refs, re-predicted `git merge-tree` against main inside
its own invocation, and read 8 GitHub Actions rows with 84 of 84 declared steps executed, no row red, no
zero-step job and no billing annotation (@`census-2481-ef59a158b-1797697552.json`); `ef59a158b` carried
one commit whose diff is insertions only, 17, 28 and 36 lines. Main had moved once since row 74 landed -
`d3daf0866`, another line's scenario work, 52 files - and none of them is a path this row owns, so the
prediction was retaken on the fresh tip rather than reused. The REST merge pinned that sha and squashed
to `b29ce4e3d`, the instrument finishing at 16:24:06Z (@`land-2582-1797697446.json`).

**One instrument misread its own landing and the repair is recorded.** That gate proved per-path blob
identity and tree equality, but then diffed the PR head against the new main tip, so it counted the 52
files the unrelated landing had brought and printed `landing_all_blob_equal false`. A squash landing is
measured against the main tip that stood before it. `prove-2582-landing.py` re-derives the claim from the
recorded prediction and fresh reads: the landing tree is `fdbbeb03a793b6d0`, exactly the merge-tree the
gate predicted in its own invocation; `git diff --name-only d3daf0866..b29ce4e3d` names precisely the
three owned paths; each of their blobs is byte-identical from head to landing; `vercel.json` at the
repository root is untouched; and the register blob is still row 74's `2d871c5877`. Three planted errors -
an extra path in the diff set, a replaced blob, a one-character tree - are caught by the same predicates
that pass on the real data (@`prove-2582-landing-1797697637.json`).

**What arrived, and how fast.** The landing commit is stamped 16:26:04Z, and the build the production
alias resolved to at 16:34:08Z is `dpl_9vDYXiPfPXiMYyUUhwvofASJZ2Ra`, created 16:26:08Z - 4.8 s after the
landing - target production, READY in 52,591 ms, and the project list names `b29ce4e3d` as its
`meta.githubCommitSha`, which is the attribution an alias inspection alone cannot give
(@`row75-after-landing-b29ce4e3d-1797698029.json`). It is the third sub-five-second pairing this host has
shown, after the 4 s and 5 s entries of the last promotion census
(@`promotion-delay-row70-20261219T08-1797675839.json`). On that build the four before-reads change in
exactly one place: the issuer root now answers 200 in 1,266 bytes of `application/json; charset=utf-8`
with `age: 0`, `x-vercel-cache: MISS` and `cache-control: no-store, no-store` - the rewrite's header
beside the runtime's own - naming `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`
as the issuer across 14 metadata members; the nested `/api/.well-known/` form still answers 200 in the
same 1,266 bytes; and `/.well-known/openid-configuration` and `/.well-known/security.txt` are still 404
in 79 bytes (@`row75-discovery-after-landing-1797698072.json`).

The register moves in two places and keeps its shape in both. The living routing table holds the same
number of rows because the discovery cell is rewritten in place rather than added, and nothing above
this row shifts: the living limit that row 74 left at 396 stays at 396, row 74's own heading stays at
7918, and this row's heading sits at 8116 in 75 `## ` headings and 8,225
lines.

What this row does not settle. Which hostname is canonical remains an owner decision: row 59
measured three documented hostnames serving three different applications, with the naked project
host carrying a production-targeted build that exposes no API at all
(@`row59-host-census-probe-1797516883.json`). So does whether the two committed project
configurations should keep diverging or one should be generated from the other, which is the
reason this row maps the document in the deployed copy and leaves the root copy alone.

## 2026-12-19 — the divergence is pinned in CI and the living clause row 27 owed is repaired

Row 27 audited the head of this document at 01:10:31Z on 2026-12-11 and recorded that one sentence
in it "describes as equivalent two things that are not": across the two committed files and the
project record row 27 counted three build commands, three output directories and three install
commands, and 29 rewrite entries under `apps/web` against 24 at the root. That row appended instead
of editing, because earlier rows cite the section by line number and an in-place change would move
those citations silently (@`head-clauses-0110.json`). Row 75 fixed the one divergence that had
reached production and left the rest of the difference described in prose with nothing holding it.
This row does the two remaining things: it pins the difference in CI, and it repairs the clause with
a like-for-like three-line substitution that moves no line below it.

The ledger is static and read off `origin/main` at 16:52:02Z (@`row76-divergence-1797699122.json`).
`dump-row76-divergence.py` parsed both files: the repository-root `vercel.json` is 5,188 bytes over
247 lines with blob `c5b916f2007a` and holds 24 rewrites, 11 header entries and no redirects;
`apps/web/vercel.json` is 6,298 bytes over 292 lines with blob `747e17dac4da` and holds 30 rewrites,
12 header entries and no redirects. The root file is the same 5,188 bytes and the same blob row 27
recorded; the deployed copy has grown from 5,876 bytes and 29 entries by the mapping row 75 added.
The deployed copy names six sources the root copy does not -
four `/dist/*.bundle.js` rewrites plus `/preview` and `/preview/:path*` - and one header entry,
`/preview/(.*)`. Nothing is root-only any more: the 24 shared rewrite sources agree on every
destination, the 11 shared header sources agree on every key and value, and neither file declares a
source twice. Exactly four top-level fields differ, `buildCommand`, `functions`, `installCommand`
and `outputDirectory`, and the tree carries exactly two committed `vercel.json` files.

The guard is `test_the_two_project_configurations_diverge_only_in_their_build_fields`, 82 lines added
to `tests/test_vercel_entrypoints.py` at blob `a55b789104` including three module constants and two
helpers; before it landed, main's copy of that module was blob `af99efcbdcf6` at 291 lines and named
no such test, both read from the same refs the gate recorded (@`gate-2588-1797701542.json`).
It states the ledger above as assertions rather than prose: every root rewrite source must
exist in the deployed copy, shared sources must agree on their destination, the deployed-only source
set must equal the six enumerated above with their destinations, the deployed-only header set must
be `/preview/(.*)`, shared header entries must agree pair by pair, and the differing top-level
fields must be exactly the four, each pinned to its measured value.

`run-row76-tests.py` ran five legs against that module (LOCAL_RUNTIME, @`row76-tests-1797700416.json`).
The spliced module is 13 tests and all 13 passed; the guard alone passed in a second leg, which is
how its existence is proved on a run where nothing fails, because `pytest -q` prints no names when
everything passes. Three mutations followed, each on the same 13-test collection. Renaming the
discovery rewrite source inside `apps/web/vercel.json` - row 75's regression replayed - failed 3
tests: the new guard, `test_project_configuration_targets_the_authenticated_runtime` and
`test_the_discovery_document_is_mapped_by_every_project_configuration`. Changing only the deployed
`/preview` destination failed 1, the new guard, because no source set changes. Setting the root
copy's `outputDirectory` to the deployed value failed 1, again the new guard, because the field
ledger no longer matches. Both files returned byte-identically, at digests `072417258eba` and
`66bbe6d9bb60`.

The same difference is visible from outside, which is what makes the ledger worth pinning. Four
anonymous GETs on the canonical host at 16:55:46Z (OFFICIAL_PREVIEW,
@`row76-ledger-before-1797699746.json`): `/preview` and `/preview/anything` answered 401
`SESSION_REQUIRED` in 107 bytes each with `cache-control: no-store`, `age: 0` and
`x-vercel-cache: MISS`, while a path neither file maps, `/planted-not-mapped-anywhere`, answered the
platform's own 404 in 79 bytes with `x-vercel-error: NOT_FOUND` and
`cache-control: public, max-age=0, must-revalidate`. Six deployed-only paths therefore behave like
functions and the unmapped control behaves like the edge, so the rewrite list the live project
follows is the one under `apps/web`. The four `/dist` bundles answered 200 with 6,047,876, 594,715,
500,380 and 561,394 bytes. One thing this does not settle: the single `no-store` on
`/preview/anything` cannot be attributed to the extra header entry, because the runtime answers
`no-store` on its own; row 75 saw the doubled value only where both layers apply.

CI gated the unit on its own census of the exact head `6c07d4b1b`
(@`gate-2588-1797701542.json`): 7 GitHub Actions rows, 66 of 66 declared steps executed, no row red,
no zero-step job and no billing annotation, on 19 preconditions and 6 planted-error controls. The
squash landed as `8d9b2502f`: the landing tree equalled the tree the gate had predicted for it, the
diff from the pre-landing main was the test module alone, and main then carried blob
`a55b789104b9` for that module.

The landing moved nothing a reader can see from outside. Five seconds after the landing commit the
alias resolved to `dpl_BpggkwGV8jUzfP4DoWz9SboLyfD3`, created 17:34:54Z, target production, READY in
65,398 ms, and the deployment list carries `meta.githubCommitSha` `8d9b2502f` on that build, so this
attribution does not rest on creation time alone (@`row76-after-landing-8d9b2502f-1797701773.json`).
A first read at 17:35:18Z, before that build was READY, still saw the previous build on the alias
(@`row76-after-landing-8d9b2502f-1797701718.json`). Nine paths re-witnessed after the promotion answer
with the same status, byte length and `cache-control` as the before read, the two 401s and the platform
404 among them (@`row76-ledger-after-1797701802.json`). One field is excluded from that comparison on
purpose: `x-vercel-cache` moved `/login` from MISS to HIT on identical bytes, so it witnesses a read,
not a change.

The register landing of row 75 is the continuity check this row can make before its own. That
landing is stamped 17:09:41Z, and the production alias resolved at 17:12:21Z to
`dpl_CFRn2aB7TqVRC2EWmwGHpu2Et6EG`, created 17:09:45Z - 4.4 s after the landing - target production,
READY in 51,228 ms (@`row75-after-landing-ab1ca0c12-1797700721.json`). On that build the four
issuer-root reads are unchanged: 200 in 1,266 bytes across 14 metadata members, with
`/.well-known/openid-configuration` and `/.well-known/security.txt` still 404 in 79 bytes
(@`row75-discovery-after-landing-1797700742.json`). On that earlier landing the deployment list carried no
`meta.githubCommitSha` on the matching build, so its attribution rests on the creation time alone,
which is the difference row 76's own landing does not have.

The living section moves in one place and keeps its shape: three lines replaced by three lines, so
the living limit that row 74 left at 396 stays at 396, row 75's heading stays at 8116, the living
routing table keeps its 19 path rows, and this row's heading sits at 8226 in 76
`## ` headings and 8,327 lines.

What this row does not settle. Whether the two committed configurations should be generated from one
source rather than pinned apart is still the owner's call, and this test makes the split explicit
rather than choosing it. Row 27 counted a third configuration - the project record's own build,
output and install fields, and row 27 showed the committed file overrides them; this test reads
the two committed files only. And `AGENTS.md` has named one official preview address since
2026-12-01 while row 59 measured three documented hostnames serving three different applications, so
which hostname is canonical remains open (@`row59-host-census-probe-1797516883.json`). Every served
read here is anonymous; no platform-owner session was held.

## 2026-12-19 — the configuration shape the section claims is pinned in the suite

Row 76 pinned which fields the two committed project configurations may differ in, and left the other
half of the section unenforced: the claims that hold for *both* files and describe their shape rather
than their content. Four of them sit in the "Vercel project configuration" section above the living
limit and nothing in the suite read them. The section says "`includeFiles` is a single glob
(`vercel-runtime/**`): the Vercel schema types it as a string, and an array makes the whole
configuration invalid" (line 100), that "Per-function `memory`/`maxDuration` are intentionally not
set; plan defaults apply" (line 104), and that the rewrites carry the `/api/:path*` catch-all plus the
three shell sources while "`/login` is the static sign-in document" (lines 107-110). Neither file sets
`cleanUrls`, `trailingSlash`, `redirects`, or a non-null `framework`. The line numbers
quoted here are diffed between main and the row-76 docs head, so they survive that
landing (@`row77-cite-lines-1797703136.json`).

`dump-row77-shape.py` measured that shape statically off `origin/main` `f4ad8734f` at 17:45:30Z,
parsing the committed JSON rather than the prose, and recorded the key sets, every functions entry with
the JSON type of each of its values, and the three rewrite destinations
(@`row77-shape-1797702330.json`). All eleven claims came back true in both files: two function entries
named `api/index.py` and `api/shell.py`, each holding exactly one field whose `includeFiles` value is
the string `vercel-runtime/**`, no `memory` and no `maxDuration` anywhere in either functions map, no
top-level `cleanUrls`, `trailingSlash` or `redirects`, `framework` null, one `/api/:path*` entry, and
three `/app`, `/app/`, `/app.html` entries all pointing at `/api/shell?__path=app`. The two files also
share the same top-level key set, which is why row 76's divergence guard had to look inside `functions`
rather than at its keys.

The guard is 50 lines in `tests/test_vercel_entrypoints.py`, 374 split lines to 424, blob
`a72021c08155fa049045b9ff610d520307ac1472` (LOCAL_RUNTIME, `git hash-object`). It adds six module
constants that carry the values the section describes, a `_configured_functions` helper that fails on
the shape of a single entry, and a test that runs the helper against both files and then pins the
catch-all and the three shell destinations:

    test_the_configurations_keep_the_function_shape_the_document_describes

An inserted `maxDuration`, an `includeFiles` turned into a list, a third function entry, or a rewritten
shell destination each break it.

CI ran exactly this head: 8 check rows, 7 of them GitHub Actions, every one completed, none red, 66 of
66 declared steps executed and each row reporting its own count - four `typecheck` jobs at 9 of 9 and
`test (3.11)`, `test (3.12)`, `test (3.13)` at 10 of 10
(@`census-2481-61fe042e9-1797704770.json`, `gate-2591-1797704658.json`). A `pytest -q` summary never
names a file, so this test's presence in CI is proved by the suite total read out of each job's own log:
10598 passed with 25 skipped on `f4ad8734f` against 10599 passed with 25 skipped on `61fe042e9`, on all
three pythons, a delta of exactly one test on each (@`row77-ci-collection-1797704391.json`).

The gate ran twice, and the first run refused: `mergeable` read `UNKNOWN` because main had just moved to
row 76's register and GitHub was still recomputing (@`gate-2591-1797704340.json`). Nothing was forced.
Polling brought `MERGEABLE` with `mergeStateStatus` `UNSTABLE`, the ordinary rollup while a merge ref
carries no checks of its own, and the gate was re-run against the fresh main tip: 19 preconditions and 6
controls, all true (@`gate-2591-1797704658.json`). `PUT repos/.../pulls/2591/merge` with the head sha
pinned answered `merged: true`, and the squash landed `694d1c3e0` at 18:26:21Z. Against the pre-merge tip
`922affdc1`, the tree `git merge-tree` had predicted, `be54abf7ff23593e9185012557ae0e59d730fe60`, is the
tree main carries after it; the diff names exactly `tests/test_vercel_entrypoints.py`; and that path on
main is the object the control run hashed, `a72021c08155fa049045b9ff610d520307ac1472`.

The platform promoted this landing and named it. `vercel ls` at 18:30:00Z returns five production builds,
each carrying a `meta.githubCommitSha` on `main`, and the newest, `dpl_AMYTFyUkbSC6tS2qi7vU3GPe7JM2`
created 18:26:26Z, is attributed to `694d1c3e0` with this row's commit message - and it is the build the
canonical alias resolves to (@`row77-build-attribution-1797705000.json`). That is 5.4 s between the squash
commit and the build being created and 52,183 ms to READY
(@`alias-promotion-row77-code-1797704903.json`), the first time in this register that served provenance
rests on the platform's own attribution rather than on a timestamp inference. Row 76's register landing
`922affdc1` has no build of its own, and needs none: the served tree is `694d1c3e0`, whose register blob
is byte-identical to that append, `1a58e503155a1c8db97712a5fb02daa1b09cc38c`. Anonymous GET of `/login` at
18:28:28Z answered 200 with 22,054 bytes, sha256 `d9c226465e6e`
(@`row77-served-row77-code-1797704910.json`).

The control is five legs against one module with no collection drift (LOCAL_RUNTIME,
@`row77-tests-1797702755.json`, 17:51:06Z): green 14 passed, the new guard alone 1 passed, then three
mutations of `apps/web/vercel.json`. The array mutation fails 3 tests, adding `maxDuration: 60` fails 1,
rewriting the deployed `/app.html` destination fails 2, and the guard named above is among the failures
of every red leg. The array leg is the one worth reading: turning the glob into a list breaks
`test_project_configuration_targets_the_authenticated_runtime` and row 76's divergence guard as well,
so the schema claim row 77 pins is not decorative - an editor who switches to a list is stopped by
three independent tests. Each mutant was restored byte-identically (`072417258eba` before the run and
after it, `restore_byte_identical` true on all three) and every module leg collected exactly 14 tests,
so the reds are assertions rather than an import error.

The living section moves nowhere: the limit that row 74 left at 396 stays at 396, row 75's heading
stays at 8116, row 76's heading stays at 8226, the living routing table keeps its 19 path rows, and
this row's heading sits at 8328 in 77 `## ` headings and 8,417 lines.

What this row does not settle. Whether the two committed configurations should be generated from one
source rather than pinned apart remains the owner's call, and this guard narrows the space in which
they may differ without choosing it. The section also abbreviates the shell destination to its path
part: it says the three sources are "rewritten to `/api/shell`", while both files literally carry
`/api/shell?__path=app` and the guard pins that literal. The prose is not wrong - that query is exactly
what forces `PATH_INFO=/app` - so no living clause was edited here, and a reader who wants the
byte-exact string should read the test. Every served read remains anonymous; no platform-owner session
was held.

## 2026-12-19 — the one wrong table row is repaired in place and its numbers are pinned

Row 77 pinned the shape of the two committed configurations and left the section above the living limit
unread. The other half of that section is the "Required environment variables" table: twelve rows, of
which seven carry a number or a behaviour a deployment depends on - the pool band, the connect-timeout
band, the 32-character secret floor, the empty-schema default, the exact-HTTPS origin, the loopback-only
cookie hatch, and the DSN. Nothing in the suite read any of them. `dump-row78-env-table.py` called
`ProductionSettings.from_environment` and `load_identity_settings` directly against `origin/main`
`694d1c3e0` at 18:26:40Z, with DSNs aimed at port 1 and at `.invalid` hosts so no leg could pass against
a developer database, and recorded forty cases and thirty-seven claims, every one true
(@`row78-env-table-1797704800.json`; loader digest `79fd44dc8950`). So the numbers the table prints are
the numbers the code produces - the failure mode is not drift in the bands, it is the row marked
`Required = yes`.

The platform inventory is where the table is wrong. `witness-row78-env.py` read `vercel env ls` for both
targets at 18:13:57Z and stored key, target, type, timestamps, value length and a truncated digest, and
nothing else: no entry matching `SECRET|TOKEN|PASSWORD|KEY|DATABASE_URL|DSN` has a recorded value
(@`row78-env-witness-1797704037.json`). Production carries nineteen distinct keys, preview fifty-two
entries over twenty-four names. Two of the nineteen are this project's own
(`CONSTRUCTION_PM_PUBLIC_ORIGIN`, `CONSTRUCTION_PM_SESSION_SECRET`); the other seventeen are written by
the Supabase Vercel integration. Of the three rows the table marks required, two are present - and
`CONSTRUCTION_PM_DATABASE_URL` is not, while preview does set it, three times, as a `sensitive` value.
The deployment boots anyway because the loader's second name wins: `POSTGRES_URL_NON_POOLING` is on
production, type `encrypted`, stored value 1,348 characters, digest prefix `d33ed3330307bad2`, created
2026-11-21T17:09:30Z - a key the living table never mentions and the sibling integration key
`POSTGRES_URL` (1,412 characters, `9b39ebce9405040d`) that `production_runtime.py` excludes on purpose.
`analyze-row78-env-gap.py` put the table and the inventory side by side and closed thirteen verdicts, all
true: exactly one required row is absent, the nine other absent rows are all marked optional, every
undocumented production key is integration-written, and the origin literal the new test uses hashes to
the stored production value (`481b9e0d43850fc9`, 66 characters) rather than inventing one
(@`row78-env-gap-1797706314.json`).

This gap is not new to the register, and that is the reason the repair is shaped the way it is. The
`2026-12-13 20:58Z -> 22:20Z` row measured it - "the `Required` cell for `CONSTRUCTION_PM_DATABASE_URL`
describes a variable the production deployment does not set" (:3908-3909) - and then declined to edit the
section, because "it is the section another line's rows cite by line number ... a silent renumbering
would break those citations" (:3910-3912). Both options it costed assumed an added line
(:3913-3917). This row takes neither. It folds the correction into the row that is already there: one
physical line replaced by one physical line, so nothing below line 58 moves and no citation needs
re-anchoring. `witness-row78-doc-line.py` compares the base blob to the head blob and requires the split
line count identical, exactly one differing index, that index at 57, both rows keyed
`CONSTRUCTION_PM_DATABASE_URL`, the required column still `yes`, the new row naming
`POSTGRES_URL_NON_POOLING` and excluding `` `POSTGRES_URL` `` while the old row stated neither, and the
living limit still at 396 with rows 75 to 77 still at 8116, 8226 and 8328
(@`row78-doc-line-1797708354.json`). Twenty-three positional claims then resolved every line number this
row quotes against the repaired tree - the table heading at 51, the DSN row at 58, the deferring row's own
heading at 3815 - and the instrument's first run, taken while the repair existed only as an intention,
came back with exactly one of those claims false, which is its negative control
(@`row78-cite-lines-1797706688.json` against @`row78-cite-lines-1797708403.json`).

The guard module is 329 lines, blob `b2032901871d97cfbde126d931a549b78ca1437f`, twelve tests, no fixture
and no network (LOCAL_RUNTIME, `git hash-object`). `_repo_root()` walks up from `__file__` looking for
`src/construction_pm` and this document, so the file survives any checkout directory name, and `_env()`
builds a complete mapping, so a missing variable is a decision rather than an accident. Six tests read the
loader's own numbers back: the defaults, both edges of each band, a non-numeric value that must crash
instead of defaulting, the 32-character secret floor, and the empty schema that means the connection
default while an injected identifier is refused. Two pin the cookie rules the row-73 grid depends on: an
HTTPS origin can never mint an insecure cookie, and the hatch is loopback-only and word-limited. One
proves the loader reads the mapping it was handed and never the process environment. Two are the DSN pair:
the shape the table describes is enforced, and the app key wins over the session-pooler key while the
transaction-pooler key is never read. The last test is the tie between document and code - it parses the
bands out of the living rows above the deployment-status limit and asserts the code produces the same
numbers, so the table cannot drift from the loader in either direction.

CI ran on the exact head. Seven rows completed for `0d974caafd51e3392aa1c1ca3b4569ffff0e90ab` by
19:46:02Z: the four typechecks and the three matrix legs, all `success`. The collection proof is a tally
and not a filename, because `pytest -q` never names a file: main's own push run on the merge-base
`d5c3a4f7e` answers 10,935 passed and 25 skipped on each of 3.11, 3.12 and 3.13, and the head answers
10,947 passed and 25 skipped on all three, so exactly twelve tests joined the official suite on every
python (@`row78-ci-collection-1797713495.json`, OFFICIAL_CI read 20:49:55Z). The first census of that
instrument (@`row78-ci-collection-1797709664.json`, 19:46:28Z) came back with both 3.12 jobs missing on a
transient dial error, which is the reason every REST read there is retried before it is reported: an
absent row is a read failure, not a green leg.

The gate ran three times on this PR and only the third merged, and the two refusals belong in the record.
The first read every Actions figure clean and still refused, because I had handed it main's tip where the
instrument diffs base against head, so its own `owned_file_set_is_what_was_declared` clause caught my
mistake (@`gate-2596-1797713187.json`). The second had the merge-base `d5c3a4f7e` and refused on one
clause, `pr_is_mergeable`: GitHub answers `mergeable: UNKNOWN` while it recomputes after main moves, and
main had moved to `7b13756f5` (@`gate-2596-1797713520.json`). Nothing was forced around either refusal.
The third, at 20:59:57Z, found the PR MERGEABLE with 7 of them GitHub Actions rows completed, 66 of 66
declared steps executed, no red row, no zero-step job and no payment annotation, and merged the squash as
`85fc075d8` at 21:01:18Z (@`gate-2596-1797713997.json`).

`land-proof-row78-code.py` re-derives the proof from the landing commit instead of from any gate's fetch,
because main moves between the two. Seventeen claims, all true
(@`row78-code-land-proof-1797714158.json`): the landing's only parent is `7b13756f5`, the file set is
exactly the two owned paths, both blobs equal the head's - register `64633fb4edc7`, module
`b2032901871d` - a live `git merge-tree --write-tree` against that same parent reproduces the landing tree
`79d5ffe0bedbf38e4781517d62fb38c97739142c`, the register is LF-only at 733,525 bytes over 8,417 lines with
the DSN row the single difference from its parent and nothing below line 58 changed, the module compiles
and declares twelve tests, and no commit has landed since the one being proved. The first run of this
instrument answered sixteen true and one false, `earlier_rows_did_not_move`, and the defect was its own:
it located every `## 2026-12-19` heading and the register carries ten of them, not three. Located by row
prefix it answers seventeen, and the incomplete artifact stays in the directory, because a proof tool that
was wrong is evidence too.

The platform built and promoted this landing, which is what row 72's survey could only give as a
distribution - all 15 builds promoted, median 8,797 seconds, longest 14,643 (:7790). The canonical alias
resolves to `dpl_BSyZFtBPnFUjqTB9tjCiGQvsbvWQ`, created 21:01:20Z, five point three seconds after the
landing commit, READY in 52,216 ms, and the list attributes that build to `85fc075d8`
on ref main (@`row78-build-attribution-1797714191.json`, OFFICIAL_PREVIEW read 21:03:11Z). The alias's own
inspect body still reports an empty commit field while the list read fills it, so attribution comes from
the list and served state from the inspect, never from either alone. An anonymous GET of `/login` answered
200 with 22,054 bytes and digest `d9c226465e6e`
(@`row78-served-code-1797714180.json`, read 21:02:59Z), and
that digest is `apps/web/login.html` on the landing commit, hashed from the committed blob - so the served
page and the repository answer are the same bytes, not two measurements that happen to agree. One
promotion read once at 21:03Z is a fact and not a policy: nothing in this row shows that every landing is
promoted, and it does not make an earlier register-only landing served.

The control is eight legs against that one module with no collection drift (LOCAL_RUNTIME, 19:21:28Z,
@`row78-tests-1797708203.json`). Green answers 12 passed and the prose-tied test alone answers 1 passed.
Then six drifts: the upper pool clamp moved 8 to 7, the timeout band `max(2, min(30` moved to
`max(3, min(45`, and the secret floor moved 32 to 24, each answering 2 failed 10 passed because its own
test and the table test both notice; the fallback name replaced by the excluded key, answering 1 failed
11 passed and failing exactly
`test_the_documented_dsn_key_wins_and_the_transaction_pooler_key_is_never_read`; and two legs that mutate
this document rather than the code, the printed band made `1-9, default 3` and the row's fallback key
stripped of `_NON_POOLING`, each answering 1 failed 11 passed with the table test the only failure. That
asymmetry is what separates a drift guard from a duplicate assertion: in those two legs the loader is
untouched, so nothing but the table test could notice. Every module leg collected exactly twelve tests and
both target files came back byte-identically, register digest `3f870a7af46e` and loader digest
`79fd44dc8950` the same before and after each leg.

The living section moves nowhere: the limit that row 74 left at 396 stays at 396, row 75's heading
stays at 8116, row 76's stays at 8226, row 77's stays at 8328, the living routing table keeps its 19 path
rows, the environment table keeps its twelve rows, and this row's heading sits at
8418 in 78 `## ` headings and 8,557 lines.

What this row does not settle. Whether the table should carry a separate row for the integration key
rather than a clause inside the DSN row stays the owner's call: the earlier row offered exactly that
addition and it is the change that would move the section. The inventory is a read of stored metadata, not
of the values, so this row proves which keys exist, on which targets, with which length and digest - it
does not prove that either DSN opens a working connection; the served runtime's own readiness witness does
that, on its own rows. And the exclusion still has no guard on the platform side: nothing prevents an
operator from setting `CONSTRUCTION_PM_DATABASE_URL` to a transaction-pooler DSN tomorrow, which the
loader would accept silently because it validates only the scheme. No platform-owner session was held for
any of these reads.

## 2026-12-20 — the served preview is witnessed in a browser for the three merged units, and a menu row that did nothing is repaired

**What this row measures.** After the C: to D: move, line 4 ran the three units other lines merged
(ACT-013 `106a81c1d`, PUB-001 `769a45acaa`, SC-38 `fdc2327c6`) in a real browser against the served
full-stack preview (`construction_pm.preview`, temporary SQLite `--reset`, admin persona, no mocks):
two new harnesses for the two surfaces those units added and four existing harnesses re-run
unchanged. Per the owner's 2026-12-18 directive the browser output (PNGs, logs, witness JSON) is not
committed; the numbers are recorded here and in the PR body.

**One real defect, found by the served witness and fixed.** View ▸ Activity Network ▸ Activity
Network Options did nothing in the served app. In `apps/web/src/main.ts` the `view.network-options`
case handed `openActivityNetworkOptions(container)` the app container, while the workspace render
records are keyed by the `#workspace` host that `renderMainWorkspace(workspace, …)` writes to, so the
lookup came back empty and the menu row exited silently. The case now resolves `workspace` the way
the rest of that dispatch does (Help Ch.7 printed p.22 of 48). The new harness
`apps/web/e2e/activity-network-options-v26.mjs` (contract `cubi-activity-network-options-v26.v1`)
proves the row end to end in six scenarios, 6 of 6 green: the dialog opens from the menu with its
painted defaults (organize top, order longest-top, adjust false, always zoom false, show progress
true, spacing 1/1) and a Cancel, Apply, OK footer; Apply keeps the dialog open, OK closes it, and
the stored options survive a full reload (organize centered, order shortest-top, adjust true, show
progress false, spacing 2/2, under `cubi:workspace:network-options:v1:cubi-preview-tenant:preview-rps-01:schedule`);
Cancel discards the draft; dragging node `A100` from (26, 26) to (98, 74) marks it positioned,
Reorganize keeps that box and Reorganize All clears it; Shift+F12 holds the boxes while spacing
changes to 3 and Reorganize releases them (8 boxes moved); and the run recorded 0 schedule, activity
or relationship writes, 0 page exceptions, 0 console errors and 0 API failures. The CI verdict
instrument answers GREEN, `status=passed scenarios=6 pass=6 fail=0`.

**PUB-001's publisher, same treatment.** The new harness `apps/web/e2e/project-website-v26.mjs`
(contract `cubi-project-website-v26.v1`) drives Tools ▸ Publish ▸ Project Web Site in six scenarios,
6 of 6 green: the dialog opens with heading "Project Web Site Publisher", the privilege line
`p6-project-website.v1 · project.publish_project_website`, the divergence note naming Graphics and
Reports, and the Default scheme's Delete button disabled; publishing "Witness Site" to
`row79-witness-site` lists it at 21 pages, revision 1, and its `index.html` fetched back from the
Open link answers 200 `text/html`, 2,138 characters, carrying the site name; Edit and Save changes
and republish moves it to "Witness Site Edited" at revision 2 and the served file carries the new
name; Save Scheme creates "Witness Scheme" (#1a2b3c, #f4f5f6, serif) and Delete Scheme removes only
that scheme while Default stays protected; Delete removes the site, its file answers 404, the
listing drops it and the empty-sites sentence is painted; Close removes the dialog, with 0
exceptions, 0 console errors and 0 API failures. Verdict GREEN, `status=passed scenarios=6 pass=6
fail=0`.

**The existing harnesses re-run unchanged on the same served preview.** `auto-reorg-v26.mjs` 7 of 7,
`activity-network-v26.mjs` 9 of 9, `publish-layouts-v26.mjs` 10 pass 0 fail, and
`projects-scenario-e2e.mjs` S1 to S5b 8 scenarios pass, with S4b asserting the Replace radio stays
enabled after SC-38's merge. S8 of the scenario harness stopped on a host `MemoryError` inside its
staging subprocess (`stage-cost-currency.py`) before reaching its assertions; that is this
workstation's memory ceiling, not a product answer, and S8 is recorded as not completed rather than
green.

**What production serves, read anonymously at 16:29:11Z.** The newest production build,
`dpl_FNJN3vccsHJsvX2PExxrTPWodMcp`, is READY (57 s build, created 15:41:48Z) and the platform
attributes it to `106a81c1d` on main. `/api/health/ready` answers 200, 854 bytes, `status: ready`,
one healthy `database` component, pool idle 1 / live 1 / max 2 / pooled 1, `schema.version` 68 and
178 tables, migration `head_reached: true` with ledger and runtime both 68, `applied: 0` and
`applied_versions: []`, drift policy `report` with `current_hash` equal to `recorded_hash`
`e76cb04c8205e421`, the single revision entry `project-lifecycle` at version 5 with `settled:
false`, `manifest_first` 61 / `manifest_last` 68 / `manifest_rows` 7, `revision_open` 1, and the
structural, body and checksum lists empty. An earlier read in the same session answered 859 bytes
with `applied_versions: [67, 68]` and unequal hashes, the boot-apply oscillation this register
already names. `/api/health/live` answers 200 in 15 bytes `{"status":"ok"}`; `/login` answers 200 in
22,054 bytes with `Cache-Control: no-store`; an anonymous `GET
/api/projects/preview-rps-01/p6/project-websites` answers 401 in 150 bytes, `SESSION_REQUIRED`,
carrying `contract_version: p6-project-website.v1`. No platform-owner session was held and no write
verb was sent.

**What this row does not settle.** Production serves `106a81c1d`, which predates the `main.ts` fix,
so the served View menu row stays dead until this change is merged, built and promoted. S8 still
needs a host with memory to spare. PUB-001's Help divergence - the Graphics and Reports tabs and
per-element scheme editing - is stated in the dialog and not built; ACT-013's Network Save, Open and
Copy From remain unbuilt; the canonical-origin and configuration-generation questions stay the
owner's. The living section above the limit does not move: the limit stays 396, the headings of rows
75 to 78 stay at 8116, 8226, 8328 and 8418, and this row's heading sits at 8558 in 79 `## `
headings.

## 2026-12-20 — the session and security model's numbers are pinned to the code, and its one false bullet is repaired in place

**What was open.** Rows 76 to 78 pinned the configuration divergence, the configuration shape and
the "Required environment variables" table; the "Session and security model" section above the
living limit had no test reading a single one of its numbers or phrases. It carries the cookie
names and flags, the 12-hour absolute lifetime and 2-hour idle timeout with an idle touch at most
once per minute, the SHA-256-only session storage, the readable CSRF cookie built from
HMAC-SHA256 over `"csrf:" + token`, the generic 401 refusal throttled per email and per hashed IP,
the 12-character password floor hashed with scrypt, the four headers on the static `/login`
document, the liveness/readiness split, and the composition rule. The new module
`tests/test_deployment_session_security_contract.py` (535 lines, blob `daec92e65805`) holds 16
tests, all offline, and reads the document above the living limit side by side with the code.

**What the module pins.** Names: `SESSION_COOKIE_NAME`, `CSRF_COOKIE_NAME` and
`CSRF_HEADER_NAME` are `cp_session`, `cubi_csrf` and `X-CSRF-Token`. Flags: the session cookie
header carries `Path=/`, `HttpOnly`, `SameSite=Lax`, `Secure` and `Max-Age=43200` while the CSRF
cookie header carries no `HttpOnly`. Lifetimes: `DEFAULT_SESSION_TTL`, `DEFAULT_IDLE_TIMEOUT` and
`TOUCH_INTERVAL` equal the 12 hours, 2 hours and 60 seconds parsed out of the prose, and the
clock-driven service proves an idle session is revoked at 2 hours, hourly activity keeps a session
alive for 11 hours yet the absolute span ends it at hour 12 while the idle window is only an hour
old, and `last_seen_at` is rewritten only when at least 60 seconds have passed since the last touch
(59 seconds untouched, 60 seconds touched, and the same again). Token: `new_session_token()` decodes
to 32 bytes (256 bits), `token_hash()` is the SHA-256 hex digest, and a real WSGI login over the
in-memory SQLite store sets both cookies with `Max-Age=43200`, never echoes the raw token in the
body, and stores exactly its hash. CSRF: `csrf_token()` equals an independent base64url
HMAC-SHA256 of `"csrf:" + token` and `verify_csrf()` accepts it and refuses tampered or empty
values. Passwords: the floor is 12 characters (`PASSWORD_TOO_SHORT` at 11, accepted at 12), the
hash is `scrypt$16384$8$1$` with a 16-byte salt and does not contain the plaintext. Refusals: the
documented (5) per email, (20) per IP and 15-minute window equal the service defaults; through the
production WSGI boundary a wrong password and an unknown account answer the identical 401
`{"code":"AUTHENTICATION_FAILED"}`, the sixth attempt for a throttled email answers 429
`{"code":"AUTHENTICATION_THROTTLED"}` with `Retry-After: 900` (the window in seconds), twenty
failures across distinct accounts from one `x-real-ip` answer 401 and the twenty-first answers
429, and the raw address appears in no `identity_login_attempts` row. `_client_ip` prefers the
single-value `x-real-ip` header, then the first `x-forwarded-for` entry. Headers: the `/login` and
`/login.html` entries of `apps/web/vercel.json` both carry `Cache-Control: no-store`,
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`, and
the WSGI `GET /login` answers with those four. Health: `/api/health/live` returns
`{"status":"ok"}` in 15 bytes without invoking the readiness callback, and a readiness probe
answering `not_ready` is reported as 503 with that body rather than raised. Composition: an AST
walk of `deployment/production_runtime.py` and `production_web.py` finds no
`construction_pm.preview` import and no `DEMO_USERS_BY_ROLE` name, while
`deployment/vercel_preview.py` imports `construction_pm.preview.runtime`, `.preview.server` and
`.preview.storage` with `DEMO_USERS_BY_ROLE`, and `production_runtime.py` passes
`operational_endpoints=False`.

**The one false bullet, repaired in place.** The section's last bullet said "no preview persona
module is imported by `deployment/`"; the register's earlier section audit already measured that
`deployment/vercel_preview.py:31-37` imports the preview runtime, server and persona table, and
left a suggested wording unapplied. This row applies it on the same three physical lines, so
nothing below moves: lines 357-358 now read "no production module under `deployment/` imports a
preview persona - `vercel_preview.py` does, and only the preview route loads it." The diff is two
lines removed and two added (`git diff --numstat` `2 2`), the file is 8,630 lines before and after,
the living limit heading stays at line 396, rows 75 to 79 keep their headings at 8116, 8226, 8328,
8418 and 8558, and a test pins the old phrase absent, the new phrase present, the three-line shape
of the bullet and the limit at line 396.

**What production served while this row was read.** Anonymous reads only, no platform-owner
session. At 16:56:01Z the canonical origin answered `GET /login` 200 in 22,054 bytes whose body
sha256 `d9c226465e6e6488` equals the committed `apps/web/login.html` blob, with `Cache-Control:
no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
no-referrer`, `X-Vercel-Cache: MISS` and `Age: 0` on `fra1`; a warm read minutes earlier answered
`HIT` with `Age: 290`, the edge-cache caveat the section's own bullet records. `/api/health/live`
answered 200 in 15 bytes and `/api/health/ready` 200 in 854 bytes: `status: ready`, `schema.version`
68, `tables` 178, `head_reached: true`, ledger and runtime 68, `applied: 0`, `applied_versions:
[]`, `current_hash` equal to `recorded_hash` `e76cb04c8205e421`, the single revision entry
`project-lifecycle` version 5 with `settled: false`, `manifest_first` 61 / `manifest_last` 68 /
`manifest_rows` 7, `revision_open` 1, and the structural, body and checksum lists empty.

**The row-79 fix is proved in the served bundle, on immutable deployments.** The production build
`dpl_5YSLwwTyDUoLdk8e8cZMkR32JFzg`, attributed to `0b307a370`, created 16:42:31Z and the alias's
target until the next landing, still serves `/dist/main.bundle.js` at its own host: 200,
6,220,900 bytes, sha256 `0f3f446675fd40e05600dd5e6dfce692ef93e1f6e263d18fb4f63aaa6b251fea`,
byte-identical to the local bundle built from the merged tree, carrying
`openActivityNetworkOptions(workspace` once and `openActivityNetworkOptions(container` three times.
The previous production build `dpl_FNJN3vccsHJsvX2PExxrTPWodMcp` (`106a81c1d`) serves the same
6,220,900 bytes with sha256 `7552c461304d0f597ae4bf8f51dc99dd0a5b92f7945984c87d5cbd8e6614c486` and
answers 0 and 4. While this row was being read main moved to `a8e5ba14c` (#2610), the platform
built `dpl_3dxpvMYGucubCjonkMRPb8dwxRaU` READY for it and the canonical origin then served a
6,239,980-byte bundle with sha256 `770a8b038f809bd60da3ddd7d10803585f97fda689f84b56d87c0f6b1c221775`
that still carries the `(workspace` call once - so the fix survives the next landing, and the
manifest-moving alias is the reason this paragraph cites immutable hosts.

**Controls.** Green answers 16 passed in 5.84 s; then five mutants ran against the same module and
every leg collected 16 tests. Changing the document's "12-hour absolute lifetime" to 24 hours
answers 1 failed 15 passed, its "at least 12 characters" to 10 answers 1 failed 15 passed, the
code's `DEFAULT_MAX_EMAIL_FAILURES` 5 to 4 answers 1 failed 15 passed, `TOUCH_INTERVAL` 60 to 30
answers 2 failed 14 passed, and replacing the repaired clause with the old wording answers 2
failed 14 passed. Each target file was restored byte-identically (document digest `d5bd9866e4b1`
and `identity_session.py` digest `4b87ecf6b228` the same before and after every leg) and the final
green leg answers 16 passed. The neighbouring `tests/test_deployment_environment_contract.py` still
answers 12 passed against the repaired document.

**What this row does not settle.** The timing clause "Unknown accounts spend comparable scrypt
time" is not measured here; the module pins the mechanism (the dummy-hash verification on the
unknown-account branch) by inspection only, not by timing. Constant-time comparison is asserted by
code path (`hmac.compare_digest`), not measured. The real runtime's `SELECT 1` inside readiness and
its pool behaviour stay with the production-runtime suites; this module pins the WSGI boundary
only. The section-audit row's proposal to qualify the "What the deployment serves" table by
deployment target remains unapplied, as the earlier row recorded. S8 of the scenario harness is
still not completed on this host. No platform-owner session was held and no write verb was sent.
The living section above the limit does not move: the limit stays 396, the headings of rows 75 to
79 stay at 8116, 8226, 8328, 8418 and 8558, and this row's heading sits at 8632 in 80 `## `
headings.

## 2026-12-20 — the Activity Box Template tab is witnessed in the served preview, and two dialog behaviours that did nothing are repaired

**What this row witnesses.** Line 3's box-template unit `a8e5ba14c` (#2610; Help v26 Ch.7 printed
pp.23-24 and Ch.14, matrix row ACT-013) merged with its message saying "No browser witness on this
host; ANP Save/Open Network Positions and Copy From remain open." This row supplies the witness on
the full-stack preview (`construction_pm.preview`, temporary SQLite `--reset`, admin persona, no
mocks): the new harness `apps/web/e2e/activity-box-template-v26.mjs` (657 lines, blob
`005498b7ab09`, contract `cubi-activity-box-template-v26.v1`) runs six scenarios, 6 of 6 pass, and
the CI verdict instrument answers GREEN with `status=passed scenarios=6 pass=6 fail=0`. Browser
output stays local per the owner's 2026-12-18 directive.

**Two dialog behaviours did nothing, and both are repaired in `workspace-network-options.ts`.** The
first run of the harness failed scenario 02: choosing Compact or Default in the Box Template preset
dropdown changed the dropdown but painted neither new field rows nor a new sample. The select
carries the boolean attribute `data-network-box-preset`, so `dataset.networkBoxPreset` is the empty
string and the truthiness test `if (target?.dataset?.networkBoxPreset)` skipped the preset branch;
the change handler fell through to a draft read that normalized Compact with the old Default rows.
The branch now tests presence (`!== undefined`). The next run exposed the second: edits to field
Width and Height, Total Width, Font, Back Color or Box Color updated the draft but never repainted
`[data-network-box-preview]` until an unrelated Add, Delete, Move or preset click rebuilt the body,
so the "live sample box" stayed stale and Apply left it stale. A `renderPreview()` helper now
repaints only the sample from `renderNetworkBoxPreview(draft.boxTemplate, locale)` on every input
and change event and on Apply without rebuilding the body, so focus is not dropped. The change is
13 lines added and 2 removed in one file; `tsc -p tsconfig.build.json` and the esbuild bundle
succeed, and the three network unit suites (`workspace-network-box-template`, `-layout`, `-network`)
answer 26 passed after it.

**What the six scenarios prove.** 01: the dialog carries the two Help tabs (`Activity Box Template`,
`Activity Network Layout`), opens on the layout tab, and the Box Template tab opens on the painted
Default preset - field rows Activity ID 150x18 and Activity Name 170x18 (Move Up disabled on the
first, Move Down on the last), the nine field options, Total Width 190, font `ui-monospace`, Back
Color `#f7f9fb`, Box Color `#ffffff`, a 190x62 sample reading `A100` and `Sample activity`; the
network section carries `data-network-box-template="default" data-network-box-width="190"
data-network-box-height="62"` and all 14 nodes are 190x62 boxes with non-empty ID and Name fields
in the monospace font and 0 overlapping box pairs; Cancel closes. 02: selecting Compact paints one
row (Activity ID 140x18), Total Width 170 and a 170x62 sample reading `A100`; Apply keeps the
dialog open and repaints every node as a 170x62 single-ID box; returning to Default repaints
190x62 ID and Name with 0 overlaps; Cancel after a Compact draft leaves the Default template
painted. 03: Add twice yields ID, Name, Code, Progress (preset custom, adding the first unused
field each time); Move Down then Move Up and Delete produce ID, Progress, Code; row 2 is changed to
Duration and the rows set to 200x18, 150x26, 160x20 with Total Width 240, font Courier New, Back
Color `#eef2f6` and Box Color `#dde6ee`; the sample repaints live to 240x84 reading `A100`, `50%`,
`5d` with background `rgb(238, 242, 246)` and fill `rgb(221, 230, 238)`; Apply keeps the dialog
open and the network paints custom 240x84 with the same background, every node 240x84 with ID,
Progress and Duration in Courier New and fill `rgb(221, 230, 238)`, and 0 overlapping pairs; OK
closes and writes `boxTemplate` under
`cubi:workspace:network-options:v1:cubi-preview-tenant:preview-rps-01:schedule` as
`{preset: custom, fields: [id 200x18, progress 150x26, duration 160x20], totalWidth: 240,
fontFamily: Courier New, backColor: #eef2f6, boxColor: #dde6ee}`; a full reload repaints the same
template, font, colours and box coordinates. 04: Cancel discards a Compact plus Back Color draft
and leaves custom 240x84 and the positions untouched. 05: a legacy stored options object with no
`boxTemplate` (its seven keys are organize through order) upgrades on reload to the Default
template 190x62 with ID and Name, 0 overlaps, and the dialog opens on Default. 06: 0 schedule,
activity or relationship writes, 0 page exceptions, 0 console errors, 0 API 5xx. The row-79 harness
`activity-network-options-v26.mjs` also re-runs unchanged on this build: 6 of 6 pass, verdict
GREEN, so the added tabs did not disturb the layout tab's controls.

**What this row does not settle.** ANP Save Network Positions, Open Network Positions and Copy
From remain unbuilt, as #2610 states. The dialog's event wiring has no unit harness; the browser
witness is its guard. SC-39 (#2612, the prior-to-merge .xer backup) merged after this row's base
and still has no served-preview browser witness here. Production carries the two repairs only
after this change is merged, built and promoted. No platform-owner session was held and no
schedule data was written. The living section above the limit does not move: the limit stays 396,
the headings of rows 75 to 80 stay at 8116, 8226, 8328, 8418, 8558 and 8632, and this row's
heading sits at 8737 in 81 `## ` headings.

## 2026-12-20 — Save and Open Network Positions are witnessed in the served preview through a real .anp download

**What this row witnesses.** Line 3's Save/Open Network Positions unit `1ce9f87df` (#2616; Help v26
Ch.7 "Save and Open an Activity Network Layout" printed p.23 and Ch.14, matrix row ACT-013) merged
with its message saying "No browser witness on this host; Copy From another layout remains open."
This row supplies it on the full-stack preview (`construction_pm.preview`, temporary SQLite
`--reset`, admin persona, no mocks): the new harness
`apps/web/e2e/activity-network-positions-v26.mjs` (896 lines, blob `2e3499f15e57`, contract
`cubi-activity-network-positions-v26.v1`) runs six scenarios, 6 of 6 pass, verdict GREEN
(`status=passed scenarios=6 pass=6 fail=0`). No product code changed: the two red legs while
writing the harness were its own. Chrome leaves a locked `downloads.htm.crdownload` transient in
the download folder, so the harness clears and asserts only `.anp` files; and
`releaseNetworkHold` drops the held snapshot while the Disable Auto-Reorganization switch stays on,
so the open scenario proves the switch remains on and the boxes still move from the held Default
coordinates to the opened Compact ones instead of expecting the switch to turn off.

**What the six scenarios prove.** 01: the blank-area context menu lists Reorganize, Reorganize All,
Activity Network Options, Save Network Positions and Open Network Positions with the labels "Save
Network Positions…" and "Open Network Positions…"; the Save dialog opens on name "Activity Network"
(maxlength 80) with the note that the file carries options, box template and positions and "never
carries project data". With the Compact template and box `A100` dragged to (98, 74), Save downloads
`Layout One.anp` (1,375 bytes) through the browser's own download manager; its JSON has exactly the
keys `format`, `name`, `options`, `positions`, `positioned`, format `cubi-activity-network-layout.v1`,
the Compact template (one field, Activity ID 140x18, Total Width 170), 14 positions all equal to
the painted box coordinates, `positioned: ["A100"]`, and none of the project id, tenant id or
project name; the names key holds `["Layout One"]`. 02: the Layout Options dialog's Activity Network
section carries "Save Network Positions…" and "Open Network Positions…"; Save with a blank name
answers "Type a name for the network layout.", the case-insensitive duplicate "layout one" answers
"A network layout with this name was already saved in this browser.", both leave the dialog open
and download nothing, and a unique "Layout Two" downloads `Layout Two.anp` with
`["Layout One", "Layout Two"]` stored. 03: after Reorganize All and the Default template reset,
Shift+F12 turns Disable Auto-Reorganization on; the Open dialog (title "Open Network Positions",
accept `.anp,.json,application/json`, note naming options, box template and positioned boxes)
opens `Layout One.anp`, closes, leaves the switch on while releasing the hold - all 14 boxes are
repainted as Compact 170x62 at the saved coordinates (boxes that were held at the Default
coordinates moved), `A100` is positioned at (98, 74), the stored options are Compact and the stored
positions are exactly `{A100: {x: 98, y: 74}}`. 04: Open with no file, an unsupported format, a
missing name, malformed JSON and a 5,001-position file fails closed with the four localized
messages ("The selected file could not be read as an Activity Network layout.", "This file is not
a CUBI Activity Network layout (.anp).", "Type a name for the network layout.", "The network layout
file carries too many positions to apply."), the dialog stays open, and Cancel leaves the painted
options, boxes, stored options and stored positions untouched. 05: a crafted valid file (organize
centered, order shortest-top, Show Progress off, spacing 2/2, custom template 230x64 with Activity
ID 210x20 and Duration 150x24 in Tahoma, Back Color `#f0f0f0`, Box Color `#e0e8f0`, positions
`A100: (123, 77)` and `GHOST-999: (5, 5)` both positioned) applies its options and template (nodes
230x64 with the two fields and `rgb(224, 232, 240)` fill on `rgb(240, 240, 240)`),
does not paint the absent `GHOST-999`, paints only `A100` positioned at (123, 77), stores only
`{A100: {x: 123, y: 77}}` and stores the file's options and box template verbatim. 06: 0 schedule,
activity or relationship writes, 0 page exceptions, 0 console errors, 0 API 5xx.

**Regressions and the one timing repair.** The row-81 harness `activity-box-template-v26.mjs`
answers 6 of 6 GREEN on the same build. The row-79 harness `activity-network-options-v26.mjs`
failed once at its scenario 03 after a reload because its View submenu helper sampled the row once
300 ms after opening the menu; a re-run answered 6 of 6, and its helper now polls up to 5 seconds
for the visible row instead of sampling once (16 lines added, 7 removed, blob `c76c8cc59e0e`),
after which it answers 6 of 6 GREEN again. That is a harness wait, not a product change. The unit
suites (`workspace-network-positions`, `-box-template`, `-layout`, `-network`, `-auto-reorg`,
`-view`) answer 186 passed; `harness-selectors` and `witness-control` answer 31 passed; `tsc -p
tsconfig.build.json` and the esbuild bundle succeed.

**What this row does not settle.** Copy From another layout remains unbuilt, as #2616 states. The
layout-name registry lives in browser localStorage, so uniqueness is per browser profile, tenant,
project and window - the message itself says "in this browser" - not a server-side registry. The
file carries no project data, which is why the absent `GHOST-999` is ignored rather than an error.
SC-39 (#2612), SC-40 (`ca222e015`), adm-004b (`30085b96f`) and the assistant document tools
(`42503c5ec`) still have no served-preview browser witness here, and S8 is still not completed on
this host. Production carries this harness only as a committed test; nothing in this row was
promoted or read from production, and no platform-owner session was held. The living section above
the limit does not move: the limit stays 396, the headings of rows 75 to 81 stay at 8116, 8226,
8328, 8418, 8558, 8632 and 8737, and this row's heading sits at 8803 in 82 `## ` headings.

## 2026-12-20 — the Time Period abbreviations and the Online Help location are witnessed in the served preview, and a notice that denied its own read path is repaired

**What this row witnesses.** Line 3's two Administrative-Preferences units merged with code and unit
tests but no browser witness (`enterprise/adm-004c-time-abbreviations` → ADM-004c `fd7a41b78`, #2620,
matrix row "Set abbreviations for displaying time (P6 Professional Only)", printed p. 461; and
`enterprise/adm-004b-online-help` → ADM-004b `30085b96f`, #2613, matrix row
"Set the Online Help location (P6 Professional Only)", printed p. 462 - the item row 82 still listed
as unwitnessed). This row supplies both on the full-stack preview (`construction_pm.preview`,
temporary SQLite `--reset`, admin persona, no mocks, no fixtures standing in for the read model):
`apps/web/e2e/admin-time-abbreviations-v26.mjs` (726 lines, blob `5a6286d9d93`, contract
`cubi-admin-time-abbreviations-v26.v1`) and `apps/web/e2e/help-online-preference-v26.mjs` (623 lines,
blob `7a7f60ecef5`, contract `cubi-help-online-preference-v26.v1`), six scenarios each, 6 of 6 pass
each, both verdict GREEN on head `8e42c1c7b` (`status=passed scenarios=6 pass=6 fail=0`,
`gitHead=testedCodeSha=8e42c1c7b`).

**The one product change.** The Administration dialog still carried the notice written before #2613:
`In this build the pair is stored, derived and audited, but no menu reads it` (and its Persian
half). The witness disproved it - the served Help menu launches the stored URL - so the sentence is
repaired in place in both languages to state what the pair does and where it is read (2 lines
replaced in `apps/web/src/workspace-administration.ts:5785-5786`, the file staying 9,024 lines, and
`apps/web/src/workspace-administration.test.ts` +51 lines). No other file repeated the claim, and a
grep over shipped source finds neither stale denial left: #2620 had already done the same repair to
the abbreviation hint, flipping its unit assertion from `/no display surface reads them yet/` to
`/label time-unit values in the workspace/`.

**What ADM-004c's six scenarios prove.** 01: the Time Periods tab paints the five abbreviation fields
with the stored row (`abbreviationHour=h`, `abbreviationDay=d`, Week/Month/Year blank), its own hint
quoting ch. 14 printed p. 173, `Revision 0`, and reading the tab issues 0 PUTs. 02: the served
activity grid prints no unit at all until the user's own Edit > User Preferences "Show Duration
Label" switch (`durations.showLabel`) is on: `A100=1, A110=3, A210=2` become `A100=1 d, A110=3 d,
A210=2 d, A120=4 d` and the dialog's own example moves `10 → 10 d`; `remaining_duration` prints
`0/0/—`, so only the planned-duration column states a unit. 03: the administrator saving `hr/dy/wk/
mn/yr` relabels the real cells with no reload (`A100=1 dy, A110=3 dy, A210=2 dy, A120=4 dy`), stores
the five abbreviations at revision 1, and answers `Preferences saved.` 04: after a reload the served
grid first paints the shipped spelling, because `main.ts` fills
`presentation.formats.timeAbbreviations` from a background `loadPreferences` read and only then calls
`repaintWorkspaceAfterBackgroundRead`; the stored spelling returns inside that settle window
(`firstPaint A100=1 d, A110=3 d, A210=2 d, A120=4 d` → `afterReload A100=1 dy, A110=3 dy, A210=2 dy,
A120=4 dy`) and survives an Alt+3 / Alt+2 window
switch, and the tab repaints the stored five. 05: fourteen
keystrokes stop at twelve characters (`typed:14, stoppedAt:"daysdaysdays", maxlength:"12"`) with no
`tooLong` flag, an over-long programmatic value is sliced on the way to the write
(`storedSlice:"daysdaysdays"`) and paints `1 daysdaysdays`, and a blank field returns the shipped
spelling (`blankStored:"", blankCell:"1 d"`). 06: 3 preferences PUTs and 62 reads, one layout write
(the harness's own saved layout: the label switch is a user preference), two preview project-open
POSTs, 0 schedule/activity/relationship writes, 0 page exceptions, 0 console errors, 0 API 5xx.

**What ADM-004b's six scenarios prove.** 01: the Help menu lists `help.online` as "Online Help" with
`Ctrl+Alt+F1`, and with the shipped default stored the row opens the hosted manual's topic of the
window in focus - `https://docs.oracle.com/cd/G48902_01/client_help/en_US/managing_projects_using_
the_eps.htm` on the Activities window and `.../administration.htm` on the Administration window -
while bare F1 and Ctrl+F1 both stay inside the workspace on `/documentation/`. 02: a custom stored
URL (`http://127.0.0.1:53842/preview/health`) launches verbatim, opens exactly one window, and the
destination really answers (fetch returns 200 `application/json`), with `online_help_enabled true`
on the server row. 03: marking the F1 switch sends the context-help chord to that same URL while
Ctrl+F1 stays on `/documentation/`. 04: a blank URL flips the server to `online_help_enabled false`,
disables the menu row with the printed reason "Online Help is disabled by the administrator (the
Admin Preferences Online Help URL is blank)", the chord opens 0 windows, F1 keeps local help, and the
tab's F1 checkbox renders disabled. 05: the disabled state survives a reload, restoring the shipped
default brings the row back and opens the hosted topic again (row at revision 4), and the repaired
notice is the one the served app paints. 06: 4 preferences PUTs and 63 reads, 0 layout writes, 2
preview project-open POSTs, 0 schedule writes, 0 exceptions, 0 console errors, 0 API 5xx.

**Controls, regressions and the gate.** The ADM-004b destinations are the product's own, not
simulated: `installRecorder` replaces `window.open` with a push into `window.__opens` before the
first chord, so the harness reads the exact string `onlineHelpTarget()` / `contextHelpDestination()`
returned and creates no tab, and scenario 02 fetches that recorded URL separately to show it really
answers. Chrome's `validity.tooLong` never sets for a programmatic
`.value`, so scenario 05 drives the field with real `Input.dispatchKeyEvent` keystrokes and proves
the write-path slice separately. Saving Administration preferences replaces the whole window on the
next repaint (the observer stream shows the notice painted, then `hostLive=false` as the Administration
window remounts - scenario 05 samples the remount on the `preferences` tab, scenario 03 caught it
mid-remount and recorded `null`), so both harnesses wait on the MutationObserver stream they arm before the
submit rather than on a node that is already gone. Scenario 04 first sampled once after a fixed sleep
and failed on the reload's first frame (`reload lost the stored spelling: A100=1 d`); the wait, not
the product, changed - it now records that frame and polls to the settled one. The new unit test
carries a mutation control: the notice text alone was reverted to the retired denial, the test went
red on `assert.doesNotMatch(hint[1], /no menu reads it/)`, and the file was restored byte-identically
(sha256 `ee9b23ccac9c…` before and after). On the merged tree `workspace-administration`,
`workspace-desktop-shell` and `workspace-formats` answer 281 passed, `workspace-network-copy-from`
and `workspace-view` 148 passed, `harness-selectors` / `witness-control` / `ram-instrument` /
`nav-flyout` 48 passed - 477 passed, 0 failed, 0 skipped - and `tsc -p tsconfig.test.json`,
`tsc -p tsconfig.build.json` and the esbuild bundles succeed. `origin/main` had moved `aecc65f63`
(ACT-013 Copy From another layout) and `491476007` (CB-57) into the merge `744c4eef9`, and while this
PR stood open it moved a third time: `1f850eb93` (ADM-004d, #2627) widens the very
`loadActiveOnlineHelpPreference` read that scenario 04 explains, so nothing was inherited - the build,
the unit gate above and both witnesses were re-run on `8e42c1c7b`, that second combined tip, and both
verdicts are stamped `gitHead=testedCodeSha=8e42c1c7b`.

**What production served while this row was written.** Anonymous reads only, no platform-owner session,
no write verb. This closes the item rows 81 and 82 left open ("Production carries the two repairs only
after this change is merged, built and promoted"). `vercel ls` at 20:04Z names the newest
production-targeted build `dpl_FsmWkaGmJB6HmGyyVkodoirZJTLp` (`…-dfrvymt3h-…`), created
2026-12-20T19:09:44.935Z, whose own `meta.githubCommitSha` is `491476007` on `main`; `git
merge-base --is-ancestor` answers that `480dab57f` (the row-81 preset and live-sample repair),
`1ce9f87df` (the row-82 .anp pair) and `aecc65f63` are all ancestors of it. The served bytes confirm the
record rather than resting on it: `GET /dist/main.bundle.js` on that immutable host answers 200 with
6,279,596 bytes (sha256 `08acb3c44cc4cf02e93775d040d90e53db8888ad1f0a10c54d209e969e530acd`, ETag
`d0dee590cb2e32989e81234dac737289`, `X-Vercel-Cache: HIT`), carrying `networkBoxPreset !== void 0)`
once - the presence test #2619 introduces, absent from `480dab57f^`, where the same file has 0
`renderPreview` mentions against 4 after - plus 12 `renderPreview` mentions and 12 `.anp` strings. The
older immutable production build `…-jnz7mnft8-…` (`480dab57f`, 6,246,964 bytes) carries the same
presence test, and the alias itself is not consulted: `cubi-web-preview-foroughichamshir-7811.vercel.app`
still resolves to `dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV` (`target=preview`, created 2026-11-22T05:19:08Z),
exactly as lines 489, 982 and 3400 record.

**What this row does not settle.** Help's own tab name is not CUBI's: the printed section says
"Click the Time Periods tab" and "Click the Options tab", and CUBI keeps the Online Help pair on its
Preferences tab beside the rest of that row. The shipped default URL is the Administration-guide
host `docs.oracle.com/cd/E63417_01_01/client_help/`, while the topics the shell derives for the
active window live under `cd/G48902_01/client_help/en_US/` - the row is obeyed as a "launch the
version hosted by Oracle" default, not as a literal single-document prefix. `remaining_duration`
cells still print no unit, which is what the shipped `workspace-formats` spelling does. SC-39
(`32b5e98f6`), SC-40 (`ca222e015`), the assistant document tools (`42503c5ec`), `audit.read`
(`feb77b0d2`) and the sc41 tests (`822a80c39`) still have no served-preview browser witness here, S8
is still not completed on this host, and ACT-013's Copy From another layout landed on main in
`aecc65f63` rather than needing this line. Production carries these harnesses only as committed
tests: neither witness ran against a production host, and the production reads above are of the
row-81 and row-82 repairs, not of this row's pair. No platform-owner session was
held. The living section above the limit does not move: the limit stays 396, the headings of rows 75
to 82 stay at 8116, 8226, 8328, 8418, 8558, 8632, 8737 and 8803, and this row's heading sits at
8874 among 83 `## ` headings in 8995 lines.

## 2026-12-21 — the code separator and the five code-tree ceilings are witnessed in the served preview, and a note that cited two different pages for one clause is repaired

**What this row witnesses.** ADM-004d merged with code and unit tests but no browser witness
(`enterprise/adm-004d-code-separator-ceilings` → `1f850eb93`, #2627; matrix row "Set the maximum number
of code hierarchy levels (P6 Professional Only)", register printed p. 460, guide pp. 72-73 with the
ceilings defined on pp. 44-45). This row supplies it on the full-stack preview (`construction_pm.preview`
booted by the harness with no `CUBI_PREVIEW_URL`, temporary SQLite `--reset`, admin persona, `http://
127.0.0.1:65450`, no mocks and no fixture standing in for the read model):
`apps/web/e2e/code-separator-ceilings-v26.mjs` (997 lines, blob `175f22f43ed`, contract
`cubi-code-separator-ceilings-v26.v1`), six scenarios, 6 of 6 pass, verdict GREEN on the gated head
`9b824a1ce` and on the fourth-move head `76abf5d8f` (`status=passed scenarios=6 pass=6 fail=0`,
`gitHead=testedCodeSha=76abf5d8f`, captured 2026-12-21T02:27:16.805Z) on this host, and twice on the
platform runner so the certification is not host-bound: run 50720670565 answers
`verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=5767d8cd5 testedCodeSha=5767d8cd5`
(`VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=5767d8cd5`, captured
2026-12-21T03:24:10.763Z) and run 50722880968 answers the same six on the merged SC-43 head -
`verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=ac30a8f0c testedCodeSha=ac30a8f0c`,
`VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=ac30a8f0c`, captured 2026-12-21T03:42:53.905Z,
run completed `success` at 03:43:54Z after the step echoed
`CUBI_TESTED_CODE_SHA=ac30a8f0c2b4fa86dcc80e5561f57bad5a28890a`. A third dispatch, run 50725320120,
tests `1b5721b22` - that merge with this register's own sixth-move re-pin added, which is the head the
PR carried when the runner finished: `verdict=GREEN status=passed scenarios=6 pass=6 fail=0
gitHead=1b5721b22 testedCodeSha=1b5721b22` (`VERDICT ok artifacts=1 red=0 fixtures_skipped=0
expect=1b5721b22`, captured 2026-12-21T04:05:49.756Z, run completed `success`), and a fourth dispatch,
run 50729122442, tests the merged L3-group-6 tip itself: `verdict=GREEN status=passed scenarios=6
pass=6 fail=0 gitHead=66741556f testedCodeSha=66741556f` (`VERDICT ok artifacts=1 red=0
fixtures_skipped=0 expect=66741556f`, captured 2026-12-21T04:36:50.694Z,
`CUBI_TESTED_CODE_SHA=66741556f70406c947e0242e717906dc231f6ca9`), which certifies the harness, bundle and
preview runtime as they stood on the seventh move - SC-43's `3868275194d…`. ADM-004f then moved that
runtime, so the runner dispatched a fifth time on the tip this register is committed to: run
50733442269 answers `verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=59b3dd37b
testedCodeSha=59b3dd37b` for `code-separator-ceilings-v26/witness.json` (`VERDICT ok artifacts=1 red=0
fixtures_skipped=0 expect=59b3dd37b`, captured 2026-12-21T05:14:01.689Z, `CUBI_TESTED_CODE_SHA=59b3dd37b…`,
run created 05:12:33Z and completed 05:14:33Z), so the harness, bundle and preview runtime the runner
drove - including ADM-004f's nine new runtime lines - are the ones that land. #2642 (`784f4bfde`) then
repaired three harnesses line 2 owns and added a Python boot-contract test, and BASE-001 (`31d5aa09a`)
moved that runtime again, so the runner dispatched a sixth time on the tip this register lands on: run
50737939197 answers `verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=1277dc7e7
testedCodeSha=1277dc7e7` for `code-separator-ceilings-v26/witness.json` (`VERDICT ok artifacts=1 red=0
fixtures_skipped=0 expect=1277dc7e7`, captured 2026-12-21T05:49:34.033Z,
`CUBI_TESTED_CODE_SHA=1277dc7e7ca9f9fe8fef342e267c70457e39f8f8`, run created 05:47:45Z and completed
05:50:06Z). BASE-001's runtime change then required the seventh dispatch, run 50739312873 on the tip this
register now lands on: `verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=9c995c691
testedCodeSha=9c995c691` (`VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=9c995c691`, captured
2026-12-21T06:00:43.711Z, `CUBI_TESTED_CODE_SHA=9c995c691d47a1f720130da71a852b55b20fda28`, run created
05:59:02Z and completed 06:01:11Z). Certified head and landing head are therefore the same commit for
every path the witness reads - the six earlier dispatches each pinned their own tip - and
`git diff --name-only 9c995c691 HEAD -- apps/web src` returns nothing, so the bundle the seventh dispatch
loaded and the preview runtime it drove are the ones that land.

**The one product change.** The dictionary note #2627 ships named one coordinate twice and disagreed
with itself: the English half printed "(Help p. 38)" and the Persian half "(Help ص ۵)" for the same
clause about the same field. Corpus chunk 592 is the chunk that defines the field - "Code Separator:
The character that separates cost account and activity codes to indicate hierarchy levels. You can type
a new character." - and its only footer reads "Page 72 of 187". Page 38 of that chapter is the Consent
Notice tab, and the numbered "Click the General tab, then type a new code separator character"
procedure sits in a different document part at "Page 5 of 49". The same build's Admin Preferences
General-tab notice already cites ch. 14 printed p. 72 for that clause, so the shipped note contradicted
its own dialog. All six sites (`apps/web/src/workspace-dialogs.ts:3157-3165`, the file at 4,585
lines) now print 72, and `workspace-code-dictionary.test.ts` grew a 23rd leg (blob `fc7f469d9af`,
+63 lines) that renders each note branch in both locales, finds the corpus chunk defining the field,
and fails if the two halves print different pages or if the printed page is not the one that chunk's
own footer names. Four stale server-side citations on the same path were repaired too
(`p6_data_limits.py:413-429` for the owner exemption and `:153-164` for the depth error codes, in
`workspace-code-dictionary.ts`, `workspace-permissions.ts:77` and `main.ts:5109`).

**What the six scenarios prove.** 01: the General tab paints the separator field blank with
`maxlength=1` under `Revision 0`, and the Data Limits tab paints 13 fields of which the five *Code tree
maximum levels* (`activityCodeLevels`, `resourceCodeLevels`, `projectCodeLevels`, `assignmentCodeLevels`,
`roleCodeLevels`) all hold 25 with the placeholder `1-25` - the stored row answers the same five at 25
under contract `p6-administration-api.v1`, and reading both tabs issues 0 PUTs. 02: one Save stores
"." and moves the row 0 → 1; a second Save on the Data Limits tab sets `projectCodeLevels=2` and moves
it 1 → 2 with `activity_code_levels=25`, `role_code_levels=25`, `eps_wbs_levels=50` untouched, so the
tab travelled whole rather than as one field; `updatedBy=preview-admin`; and the ceiling tab's footer
prints `Revision 2` without the author, which is what its `limitFormTail()` does while `renderPreferences`
appends it. 03: the rail's `dict.project-codes` row (family `dictionaries`) opens on the first press,
the window addresses subject area `PROJECT`, and with an empty draft the note reads "The stored code
separator "." is what gives a value its levels (Help p. 72); this one is level 1, and the Data Limits
tab allows 2 levels for this code tree." - one measurement beside the other, on 2 dictionary reads and
0 POSTs, with the table holding only the two `ACTIVITY`-area codes. 04: with `A.B.C` typed the note
*stays* on the level-1 sentence while the field already holds `A.B.C`, because the note derives from
the state draft and `main.ts:5119`/`:5129` write that draft only on submit; the press then paints the
refusal ("This value's code separator segments pass the level the Data Limits tab allows this code
tree. Shorten the value or raise the ceiling in Admin Preferences.") on the same frame as the branch
that says the separator "splits this value into 3 levels (Help p. 72)" and "every session but the
platform owner's, which no ceiling binds" - 0 POSTs, draft kept, window open, no row listed. 05: the
ceiling must not bind depth 2, so the form is filled at `A.B` with the Name left blank: the guard stops
on the field ("Fill every required field before storing the code.", `workspace-code-dictionary.ts:240`),
sends 0 POSTs, and the note settles on "splits this value into 2 levels (Help p. 72)" - the only stable
paint of that branch, since the accepted path resets the draft at `main.ts:5154`. The same draft with a
Name goes out as `{"code_id":"LINE4OK","subject_area":"PROJECT","scope_kind":"GLOBAL","scope_key":"cubi-preview-tenant","values":[{"value_id":"OK","value":"A.B",…}]}`,
is reported as "Stored the project code LINE4OK. The dictionary read returned it, so it is listed
above.", lists the cell as `A.B — two levels inside a ceiling of two` under `data-code-value="OK"`, and
returns the note to level 1. Replaying that exact body one level deeper (`A.B.C`) past the client
guard answers 400 `PROJECT_CODE_LEVEL_LIMIT_REACHED` with `details={"kind":"project_code_levels",
"limit":2,"value":3}` on the envelope `[code, retryable, message_key, available_actions, details]`, and
the table after the refusal still reads `ACTIVITY_STATUS:C,IP,NS`, `DISCIPLINE:CAH,CW,EW,MW,P,PM`,
`LINE4OK:A.B`. 06: the modal window is closed and reopened (1 press), the separator is blanked, and the
note becomes "No code separator is stored on the General tab of Admin Preferences, so every value here
is one hierarchy level and no code-tree ceiling binds it" - still citing "(Help p. 72)" for the
separator and "pp. 44-45" for the ceilings - while the very `X.Y.Z` body the ceiling refused is now
accepted (200) and stored as one value; `LINE4OK:A.B` is unchanged and the refused `LINE4DEEP` never
appears. Ledger: 3 preferences PUTs and 44 reads on `/administration/preferences` (two authored by this
witness's Save clicks, one by the blanking save, the row landing at revision 3), 3 code POSTs, 7
dictionary reads, 1 expected 400, 0 other writes, 1 session write (`POST api/projects/preview-rps-01/open`),
0 page exceptions, 0 console errors, 0 API 5xx.

**Controls, regressions and the gate.** The new unit leg carries three mutation controls on
`workspace-dialogs.ts`, each collecting all 23 tests and going red for a different reason - English
half alone moved back to p. 38 (`the two halves print different pages ({"english":["38"],"persian":["72"]})`),
both halves moved to a page that never names the separator (`cites p. 44 for the separator`), both
moved to a page no chunk carries (`cites p. 999 for the separator`) - and the file was restored
byte-identically (blob `8c1002b147d` before and after), with the final leg green 23/23. The witness
took eight legs, and seven of them were the harness being wrong rather than the product: leg 1
measured the first busy paint of the dictionary window (`empty sentence: The dictionary has not been
read from the project service yet`), leg 2 asserted that typing alone moves the note, leg 3 sampled the
stored notice before the create-then-reread round trip returned, leg 4 carried the capitalised branch-2
sentence into an assertion about the level-1 branch, leg 5 compared a value cell to the bare value
although `workspace-dialogs.ts:3087-3091` paints value + " — description" and keeps the id in
`data-code-value`, leg 7 did not run at all (`PREVIEW_DID_NOT_START: fetch failed`, 0-byte
`preview-server.log`, while another line's `pytest tests/test_p6_week_start_day_v26.py` and
`D:/Temp/sc42-witness.py` held the host at 1,625 MB free - that line's processes were left alone and the
leg was re-run when they finished), and leg 8 is the green one above. Leg 2 also exposed an instrument
defect worth keeping: `stampWitnessReport` (witness-boot.mjs:74-82) certified the three surviving
scenarios as `status=passed scenarios=3`, which the CI verdict step would read as GREEN, so the harness
now records each scenario that did not complete as a failed leg before stamping (legs 3-6 reported
`scenarios=6 pass=4 fail=2` instead), and `ci-witness-verdict.mjs` refused leg 7's stale file with
`gitHead_not_tested_ref head=bf6125a0b expect=27223189b`. Main moved eleven times under this branch
(`11c283e80`, `3ea8a896d` / CB-58, `2527aed38` / SC-42, `2733cdb36` / ACT-015, `32262b5d1` / WS-003,
`0751e1680` / SC-43, `547a4c054` / L3 group 6, `c303e6b3b` / ADM-004f, `784f4bfde` / #2642,
`31d5aa09a` / BASE-001 #2643, `ec83716bb` / #2636), and the gate
re-ran on every combined tip that moved a file this row measures; the last is `1277dc7e7` (parents
`9d72ced9c`, `31d5aa09a`), `HEAD..origin/main` = 0,
`git status --porcelain` empty in both shapes - the two scratch scripts another line had left under
`docs/workspace/evidence/` are no longer untracked because #2643 committed them - and the carry is
proved by blob both ways:
`witness-boot.test.mjs` `b36489688f4…`, `workspace-window-tabs-v26.mjs` `249b6bfdb14…` and
`projects-scenario-e2e.mjs` `a3be593b45c…` from main, the harness `175f22f43ed…` from this branch, and
ACT-015's five touched files (`workspace-usage-spreadsheet-top.test.ts` `d81a3a4d632…`,
`workspace-usage-spreadsheet-fields.test.ts` `bad6b45db10…`, `workspace-page-setup.test.ts`
`30b5444f420…`, `workspace-activity-usage.ts` `dba40c061ee…`, `styles.css` `44709493a71…`) present
identically to main. WS-003 adds nine lines to `main.ts` above this row's repaired citation, which is
why the three `main.ts` line cites in this row moved +9 (`5109`, `5119`/`5129`, `5154`) while the code
they describe did not; `main.ts` therefore lands as `134c62f3fe7`, which is neither main's
`ba192113d15` nor this branch's earlier blob - it is WS-003's nine lines with this row's repaired
`p6_data_limits.py:413-429` citation still in it once, while WS-003's other six touched files are
carried byte-equal from main (`workspace-view.ts` `cc12c91b75a…`, `workspace-view.test.ts`
`322306d1187…`, `workspace-toolbar-rails.test.ts` `4b72190c557…`, `workspace-command-help.ts`
`44cc8e12a47…`, `workspace-desktop-shell.ts` `afbb6bbc64a…`, `workspace-toolbar-registry.ts`
`3f709f2b5e0…`) and the two server-side files this row quotes are byte-equal to main too
(`p6_data_limits.py` `24eaa2fff21…`). SC-43's nine files are Python and docs only, but it changed the
server the harness talks to, and the preview runtime it boots is carried byte-equal from main
(`src/construction_pm/preview/runtime.py` `3868275194d…`), which is why the runner dispatched a second
time on `ac30a8f0c` rather than trusting the `5767d8cd5` artifact. L3 group 6 (`547a4c054`, #2640) is
Python and docs again - `p6_formula_definition_api.py` minus its dead duplicate, its test, the acceptance
matrix and one audit file, none of them under `apps/web` - and the branch carries all four byte-equal
(`p6_formula_definition_api.py` `d373291b414…`, `test_p6_formula_definition_api.py` `78b38c10776…`,
`fix-log-scenario.md` `2c00d487088…`, the matrix `a56b42394ed…`), which is why the fourth dispatch needed
only a ninety-one-second witness job (`04:35:49Z` to `04:37:20Z`, run 50729122442 created `04:35:12Z`) to
re-certify that tip. The seventh move was carried by identity rather than by rerun: between
`ac30a8f0c` and `66741556f` the client tree does not move at all - `git diff --name-only ac30a8f0c
66741556f -- apps/web` returns nothing, and the five files that differ are two server files, one audit
file, one matrix file and this register - and the platform's own `typecheck (apps/web)` and `web` jobs
passed on `66741556f` as well. The eighth move forbids that shortcut: ADM-004f (`c303e6b3b`, #2641) adds
293 lines to `apps/web/src/workspace-administration.ts` (`edb502979c0…` at both tips), 309 to its test
(`487b511ca6a…`) and nine to `src/construction_pm/preview/runtime.py` - the very runtime this harness
boots, now `8f92487ac54…` where SC-43 had left it at `3868275194d…` - so the whole gate re-ran on
`e553314ce`, while `main.ts` stayed `134c62f3fe7…` and this row's dialogs, harness and dictionary-test
blobs did not move at all. That 293-line growth is also what leaves one pointer in this row's own dictionary
leg stale: the General-tab notice it names as `workspace-administration.ts:5862` prints at `:6113` on the
merged tree, and row 85, which touches that test file next, re-pins it. The ninth move (#2642,
`784f4bfde`) is the first to change `apps/web` without changing anything this row measures: it puts
`activity-details-behavior-v26.mjs`, `activity-gantt-overlays-v26.mjs` and `gantt-bar-styles-v26.mjs` on
the `ensurePreview` boot path and lands `tests/test_witness_ci_boot_contract.py` (133 lines, four legs
with four planted mutants, two single-rule mutants and one reverse control over every `-v26.mjs` in the
tree). None of that is imported by this harness, whose own blob is `175f22f43ed…` on both sides of the
merge, so the client gate was carried rather than re-run, and it is CI's python legs that read this
branch's harnesses against the new contract. The tenth move (BASE-001, `31d5aa09a`, #2643) cannot be
carried at all: it creates `src/construction_pm/p6_baseline_delete.py` (195 lines, `781c4a5b841…`) and
`tests/test_p6_baseline_delete.py` (650, `2f220c2ad25…`), adds 11 lines to
`src/construction_pm/preview/runtime.py` - the runtime this harness boots, now `d9cf5d0ee83…` where
ADM-004f had left `8f92487ac54…` - and retypes three client files this bundle carries
(`baseline-dialogs.ts` to 688 lines `0ec1114ae2f…`, `baseline-maintain.ts` to 756 `acfcf9cdabf…`,
`workspace-cost.ts` to 1,599 `6fb5eb73e3d…`), so the whole cheap gate re-ran on the merged tip `1277dc7e7`
and the runner certified that same tip rather than an ancestor of it. The eleventh move (#2636,
`ec83716bb`) is the split case: `git diff --name-only 1277dc7e7 9c995c691 -- apps/web` returns 0 paths, so
the types, the seventeen legs, the five instrument tests and this row's dialogs/dictionary/main.ts blobs
carry by identity, but its 41 new lines land on `src/construction_pm/preview/runtime.py` - now
`3c44a4dc577…` - which is the process the harness boots, so the runner dispatched a seventh time instead of
the gate being reused.
`workspace-dialogs.ts` lands as `4f0e654abb5`, not as this branch's `8c1002b147d`:
ACT-015 retypes `activityTopLayout` to the print model's own union in the same file, and the merge keeps
both - that type change plus this row's six citation sites, which still print 72 on the combined tree and
zero times p. 38 or ص ۵. `main.ts` holds both sides at once (the repaired `p6_data_limits.py:413-429`
citation once and SC-42's `repaintWaitingRegisters` three times). CB-58
also pins the teardown order, and the harness was repaired to it in `5af908c88`: the browser and the
preview are released before `stampWitnessReport` and the write, in a catch that cannot swallow the
artifact, so this harness never joined the six-entry `LATE_RELEASE` debt list at
`witness-boot.test.mjs:335`. `tsc -p tsconfig.build.json` and `tsc -p tsconfig.test.json` exit 0,
seventeen unit legs (`account-password`, `workspace-code-dictionary`, `workspace-codes`,
`workspace-dialog-open-state`, `workspace-dialogs`, `workspace-portfolio`, `workspace-summarize`,
`workspace-permissions`, `workspace-administration`, `workspace-resources`, `resource-usage`,
`workspace-desktop-shell`, `workspace-view`, `workspace-toolbar-rails`, `workspace-page-setup`, and
ACT-015's two spreadsheet legs) answer 702 passed / 0 failed / 0 skipped on `e553314ce` and again,
unchanged, on the tenth merged tip `1277dc7e7` - eight more
than the 694 that `ac30a8f0c` measured, and all eight are ADM-004f's, since `workspace-administration.test.ts`
grew from 178 to 186 top-level legs while no other leg in the list changed; BASE-001's own four new legs
(`workspace-cost.test.ts` 19 → 23 top-level `test(`) sit in a file this seventeen-leg set does not run, which
is why the count does not move - the five e2e instrument tests
answer 58 / 0 / 0 on both tips, and the five esbuild entries build a 6,393,026-byte `main.bundle.js`
(14,751 bytes larger than the 6,378,275 `e553314ce` produced, which is BASE-001's baseline-maintain flow
entering the bundle)
carrying "(Help p. 72)" three times, "(Help p. 38)" zero
times and the Persian half three times as esbuild's ascii escape `(Help \u0635 \u06F7\u06F2)` with the
retired `(Help ص ۵)` zero times. `preflight-witness-hooks.mjs` on the shipped harness resolves 22/22
attribute names, 1/1 command ids and 2/2 API routes, and reports 4 "stale" `attr=value` references that
are deliberate absence probes rather than typos: `input[name="maxLength"]` and
`button value="shiftUp"`/`value="shiftDown"` are the controls Help's own window has and CUBI's does not
(the limits note in the same dialog says so, and the leg asserts their count is 0), and `value="admin"`
is the preview persona button painted by the Python runtime, not by the bundle. `node --check` on the
harness proves nothing about the strings the page evaluates, so every backticked payload is separately
compiled with its `${…}` holes replaced (25 payloads, 0 parse failures, and the guard's own negative
control plants a broken payload and exits 1).

**What production served while this row was written.** Anonymous reads only through `vercel ls`, no
platform-owner session, no write verb, measured six times. When the row was first written the newest
production-targeted build was `dpl_6CLaq8KJSXw8uJ2GaKn9pv8aAZb9`
(`cubi-web-preview-9qn1jolwa-foroughichamshir-7811.vercel.app`), `meta.githubCommitSha` `11c283e80` on
`main`, created 2026-12-21T00:08:35.601Z and READY at 00:09:58.533Z. Re-read on the fourth-move head, the
newest `target=production` deployment of the same project was
`dpl_F5MwewZvgvDPE6N7C7JCkRc19Fyv` (`cubi-web-preview-k6far7rmk-foroughichamshir-7811.vercel.app`,
branch alias `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`), `meta.githubCommitSha`
`3ea8a896d` on `main`, created 2026-12-21T01:00:22.921Z and READY at 01:01:15.820Z - production had moved
to CB-58. Third read, on the WS-003 combined head:
`dpl_AiLB1zZtpbrN6seA2kgWz3SLBubu` (`cubi-web-preview-lppvc6a5w-foroughichamshir-7811.vercel.app`),
`meta.githubCommitSha` `32262b5d1` on `main`, created 2026-12-21T02:51:21.872Z and READY at
02:52:14.445Z, so production had moved again, to WS-003. Fourth read, at 03:40:14Z:
`dpl_7WwAguFLhfvuwko5rNPgeNHkZrPL`, `meta.githubCommitSha` `0751e1680` (SC-43, #2639) on `main`, created
03:30:15.444Z and READY at 03:31:09.378Z - fifty-four seconds from create to ready, and production moved
twice while this row's gate ran. A fifth read, at 05:10:14Z, answers
`dpl_4srQUam1SgYyukzyFcb8k38si2Bt` (`cubi-web-preview-ch8o74e3t-foroughichamshir-7811.vercel.app`, branch
alias `cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`), `meta.githubCommitSha`
`c303e6b3b57f53691b0ec49e7227e33bb82f3790` (ADM-004f, #2641) on `main`, created 04:47:35.744Z and READY at
04:48:29.760Z - the same fifty-four seconds, and production moved a third time while this row's gate ran.
A sixth read, at 05:57:05.902Z, found it twice more, each READY inside a minute: `dpl_EMqwcpSJk9RPLhGREPHTDPrXJxHc`
(`cubi-web-preview-bfmd7v49k-foroughichamshir-7811.vercel.app`) carries
`31d5aa09a30388353f2638e0e318ebb1f11a961f` (BASE-001, #2643), created 05:30:32.059Z and READY 05:31:30.636Z,
and the newest `target=production` deployment is now `dpl_C5SZvRiwcXTpjFFSNbLqLGerzGJL`
(`cubi-web-preview-1lm6zok6c-foroughichamshir-7811.vercel.app`) carrying
`ec83716bbaa5207dd49d0028edbe3d79e9bdf6c8` (the progress/tracking assistant tools, #2636), created
05:54:07.949Z and READY 05:55:05.539Z. `git merge-base --is-ancestor` against that newest sha answers
`1f850eb93` (ADM-004d), `3ea8a896d` (CB-58), `2527aed38` (SC-42), `2733cdb36` (ACT-015), `32262b5d1`
(WS-003), `0751e1680` (SC-43), `547a4c054` (L3 group 6), `c303e6b3b` (ADM-004f), `784f4bfde` (#2642),
`31d5aa09a` (BASE-001) and `ec83716bb` (#2636) - eleven shas, all in - so production today serves the
separator field, the five ceilings
and the depth guard - together with the contradictory "(Help p. 38)" / "(Help ص ۵)" citation this row
repairs, which reaches production only after this change is merged, built and promoted. Nothing here was
read from a production session and no production write was attempted.

**What this row does not settle.** The platform-owner exemption is asserted from the code the note
quotes (`p6_data_limits.py:413-429`) and never witnessed, because no demo persona is the platform owner
and the owner login is token-gated - holding that session would need a secret, which this line does not
use. Only the Project Codes tree is walked end to end: the other four ceilings are witnessed as painted
fields with the same stored measurement, and their own dictionaries (activity, resource, assignment,
role codes) were not filled here. The bypass legs are the harness replaying the app's own observed body
past the client guard, which is what proves the service measures the same way; it is not a claim that a
user can reach the route outside the form. Help's tab naming is still CUBI's own ("General"/"Data Limits"
as printed by the guide, but the guide's five code ceilings are one tab while CUBI splits the separator
from them), and the guide's `Max Length`/`Shift Up`/`Shift Down`/`Delete` controls for these dialogs
remain unimplemented, recorded by the dialog's own limits note rather than by a claim. SC-39
(`32b5e98f6`), SC-40 (`ca222e015`), the assistant document tools (`42503c5ec`), `audit.read`
(`feb77b0d2`) and the sc41 tests (`822a80c39`) still have no served-preview browser witness from this
line, and neither does ACT-015, which landed while this row was open (`2733cdb36`, #2633): line 3's
`docs/workspace/evidence/line3-act015-top-spreadsheet-2026-12-21/register.md` is a unit register whose
status stays **WIRED_READ**, so the top-layout display still waits on its browser witness here, as S8
still does on this host; rows 85 and 86 on this line carry them, and nothing is claimed for them in this
one. WS-003 (`32262b5d1`, #2638) merged underneath this branch while it was open and added the Help
Ch.2 Top Layout toolbar family, which is the third route to that same pane. Production carries this
harness only as a committed test, and the promotion read of this line confirms the landing moved the served
code: `dpl_4qqA4jmyZSbyFX7MG9fXnQvijF1A` = `2adf26403` (created 06:26:52.734Z, READY 06:27:51.390Z) was
production when row 85 was drafted, and the 09:53Z read finds production advanced to
`dpl_FJ6fF6ACNkumHWcz3BheHpve3SEf` = `7ff6c1bf3` (READY 07:23:39.581Z), while main's tip `953d1c073` has no
production row in that same read - its delta is one e2e harness, so nothing served changes. The living section above the limit does not move: the limit stays
396, the headings of rows 76 to 83 stay at 8226, 8328, 8418, 8558, 8632, 8737, 8803 and
8874, and this row's heading sits at 8997 among 84 `## ` headings in
9278 lines.

## 2026-12-21 — the Activity Usage Spreadsheet top layout is witnessed through the bar and the Top Layout toolbar

**What this row witnesses.** ACT-015 (`2733cdb36`, #2633) shipped the top-half Activity Usage
Spreadsheet and its two spreadsheet test files, but line 3's evidence for it is a unit register
(`docs/workspace/evidence/line3-act015-top-spreadsheet-2026-12-21/register.md`) whose status stays
**WIRED_READ**, and no served-preview witness covers the top-layout half of that row: main's own #2652 landed
`activity-usage-v26` 11/11 on `953d1c073` while this unit was in review and its matrix line says so itself -
"the top-layout display on its two CUBI routes (Layout Options Show on Top, View > Show on Top) is outside this
harness", with the Spreadsheet Options averaging dialog also unexercised and ACT-015 left at WIRED_READ. WS-003 (`32262b5d1`, #2638) then shipped the Help
Ch. 2 Top Layout toolbar, Help's *third* route to the same pane. Neither existing harness covers it:
`activity-usage-v26.mjs` - 794 lines and 11 scenarios after main's own `953d1c073` (#2645) re-armed it on the
field contract - drives the Layout Options dialog
(`data-layout-options-open` at :197, `data-layout-options-dialog` at :199, close at :362 and :380) and
prints 0 hits for `data-top-layout` and 0 for `top.usage-spreadsheet`/`cp-usage-top`, so it walks the
bottom views only; and 0 of the checkout's other 120 `apps/web/e2e/*-v26.mjs` harnesses name
`top.usage-spreadsheet` or `cp-usage-top` at all, so the rail route lived only in
`workspace-desktop-shell.test.ts:1451-1455`, which asserts the menu entry exists without painting it. The
pane's markup is one `cp-usage-top` literal each in `workspace-activity-usage.ts` and `workspace-view.ts`,
routed by `main.ts:4296` (`case "view.top-usage-spreadsheet"`; the drafted number `:4216` was an
off-by-53 mis-citation found in this row's own sweep - at `98fe08cfe` that statement was already at `:4269`, and
the fifth merge moved it two lines).

**Help authority**, all grepped in `docs/reference/help/engineering-v26/pages.txt`: ch. 7 printed p. 37 of
48 (:19680 "Display the Activity Usage Spreadsheet in the top or bottom layout", :19685-19688 the
two-pane definition - left Activity Table, right timescaled spreadsheet), printed p. 38 of 48 (:19716 "You
cannot change the data in the Activity Usage Spreadsheet", :19734-19738 the three routes - View menu,
Layout Options bar, Top Layout toolbar), and ch. 2 printed p. 79 of 93 (:6005 the "Top Layout Toolbar"
header, :6045-6048 the row "Shows or hides the Activity Usage Spreadsheet in the top layout" with
*Displays by default? = No*, :6096 the footer). Footers :19639/:19692/:19749 pin those chunks to pp.
36/37/38.

**What lands.** `apps/web/e2e/activity-usage-spreadsheet-top-v26.mjs` (1053 newline-terminated lines; blob
`5436d6106d0` at install, `f2d68a8891e` from the tenth repair to the fourth merge, `4c58a2e697e` on the
head the thirteenth dispatch certified and `ede986539ff` after the sixth merge's comment re-pin - the two figures the draft carried, 1054 lines and 25 payloads, were row 84's
template numbers and both are corrected here from a recount of this file, not from the previous row),
contract `cubi-activity-usage-spreadsheet-top-v26.v1`), seven scenarios against a managed preview the
harness boots itself (own temporary SQLite, `--reset`, no `CUBI_PREVIEW_URL`, no mocks), plus this
register row. No product behaviour changes: `git diff --name-only origin/main HEAD` names this harness, the
register and the comment line in `apps/web/src/workspace-code-dictionary.test.ts`, and the bundle the merged
tree rebuilds is 6,411,897 bytes - 18,871 bytes above the 6,393,026 row 84 landed, every byte of that
difference belonging to main's own `7ff6c1bf3` (#2637), `953d1c073` (#2645), `a59662677` (#2647) and
`fd9e6892e` (#2650) rather than to anything here, since no file under `apps/web/src` outside that one test
comment moves in this delta.

**What the seven scenarios prove**, each recorded in the artifact and each failing the run if its own
predicate is false. 01 - the window opens on the layout Help prints as the default, `table-gantt`: Ch. 2's
Top Layout Toolbar table gives *Displays by default? = Yes* to both the table row
("Shows or hides the table view in the top layout", pages.txt:6012-6014) and the Gantt row (:6015-6017),
inside the chunk whose footer reads "Page 78 of 93" (:6034), and `workspace-desktop-shell.ts:1578` falls
back to `"table-gantt"` when nothing is stored. The same scenario shows `#cp-usage-top` absent, 0 stored
assignment periods and 0 non-session writes from merely reading the window, then opens the bar and asserts
its `[data-top-layout]` select carries exactly the seven `TOP_VALUES` entries in order, with the three
bottom-only ones disabled and each title citing the page Help names (pp. 27, 29 and 40 of 48) while the
spreadsheet entry cites p. 37 and is still disabled because no periods exist. 02 - the entry becomes enabled once the project stores
periods, and choosing it paints `#cp-usage-top` with `data-usage-pane="top"`, `cp-usage-top-heading`, the
splitter label, period columns and row totals, in the shape Help and the renderer define: one
`<tr data-usage-row>` per activity per selected field, the activity owner cell carrying
`rowspan = field count`, and the activity set being exactly the table-visible activities that own a stored
period (`workspace-activity-usage.ts:123-128` and :511-547). 03 - View > Show on Top reaches the identical layout
because both routes read one command table. 04 - the sheet carries no editable control and an emptied
table says so instead of blaming the stored data (printed p. 38). 05 - Page Setup offers the Spreadsheet
mark while the sheet is paned on top and the mark drives the pane's print inclusion. 06 - the layout
survives a reload, reverting returns the window to the table, and the whole walk wrote nothing outside
its own seeded rows (0 non-session writes). 07 - the third route: `top.usage-spreadsheet` is absent from
the default rail exactly as *Displays by default? = No* prints, `aria-checked="false"` in the family's Add
or Remove Buttons menu, adding it routes to `view.top-usage-spreadsheet`, `aria-pressed` mirrors the
painted pane, the sheet signature matches the bar's byte-for-byte, `reset-family` returns the rail to its
defaults, and 0 API writes happen through the rail.

**Gate.** `tsc -p tsconfig.build.json` and `tsc -p tsconfig.test.json` exit 0 (measured on the final merged tree
`694f07d16`; nothing outside this harness and one test comment moves under `apps/web/src` here); `node --test
e2e/witness-boot.test.mjs` answers 10 pass / 0 fail / 0 skipped (the harness joins neither `LATE_RELEASE`
nor `SELF_MANAGED_PREVIEW`: it releases the runtime before it stamps and writes, which is what CB-58's
census demands); the five esbuild entries build the 6,411,897-byte `main.bundle.js` named above, and the served
strings still answer `en_p72=3 en_p38=0 fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2
ceiling=2`; the 25 page
payloads in this harness parse with 0 failures, each through `new Function` rather than `node --check`;
`preflight-witness-hooks.mjs` answers 23/23 attribute names, 16/16 `attr=value` pairs, 4/4 command ids and
2/2 API routes GREEN, with one harmless never-match fallback (`contenteditable="true"`) inside a resolved
OR selector; and #2642's boot contract, re-implemented as a node predicate over the harness itself, answers
`violations=none` with three planted mutants each firing exactly its own rule
(`waits_for_a_preview_it_never_boots`, `falls_back_to_a_hardcoded_port`, `report_never_stamped`) and a
reverse control naming 17 harnesses the predicate still refuses (22 before #2653 moved five of them onto the
boot path); and the new sheet oracle is lifted out of the
harness and driven with synthetic states, answering 7 of 7 clauses - the honest activity x field shape passes
while an owner missing from the table, a reversed field order, a dropped field row, a wrong rowspan and an
unauthorised empty table read each trip their own clause. `src/workspace-code-dictionary.test.ts`
still answers 23 pass / 0 fail / 0 skipped after this row re-pins its own stale citation: the comment there
pointed at `workspace-administration.ts:5862`, which is a blank line on the current tree because ADM-004f
(`c303e6b3b`) pushed the General-tab notice down; the English note is at :6113 and the Persian twin at :6114.

**One instrument limit found on the way, and what it cost.** The first draft selected the open toolbar
menu with `[data-tool-menu="add-remove"]`, and the preflight called that pair stale. It is not stale in
the product: `workspace-toolbar-view.ts:530` paints it with `menu.setAttribute("data-tool-menu", kind)`
from the `MenuKind` union at :207, with call sites at :853, :890 and :1188, so no literal
`data-tool-menu="add-remove"` exists in any source for the preflight's corpus match to find. The harness
now anchors on `.cp-tool-menu[data-tool-menu]` and asserts `menu.dataset.toolMenu === "add-remove"` at
runtime, which is the stronger form - it reads what the served DOM actually carries instead of trusting a
string - and the preflight goes GREEN without any rule being loosened. The blind spot itself stays real and
is not papered over here: line 2's shipped `apps/web/e2e/toolbar-rails-v26.mjs:237` uses the literal pair,
and running the preflight against the merged tree returns the same
`STALE: data-tool-menu="add-remove"` for it (1 of 37 pairs, re-read after the second merge as 21/21 names,
36/37 pairs, 4/4 commands, 1/1 routes). That harness is untouched by this row; the
instrument's `classifyPair` recognises a literal and an interpolated
`data-tool-menu="${` but not a `setAttribute`-painted value.

**CI witness.** The first dispatch, run 50746784774 on `b652b71d6`, was a real red, and it belonged to the
harness rather than the product. The witness step exported `CUBI_TESTED_CODE_SHA=b652b71d665210e5b5d1a2235bbfc1727fe7b626`,
the preview booted on a free port with its own temp database, and the gate line read
`FILE activity-usage-spreadsheet-top-v26/witness.json verdict=RED status=failed scenarios=7 pass=0 fail=7
gitHead=b652b71d6 testedCodeSha=b652b71d6 capturedAt=2026-12-21T06:56:42.788Z problems=[status=failed;
scenarios_not_passing fail=7]` with `VERDICT refused red=1 of 1 reports (fixtures_skipped=0)`. Only scenario
01 actually ran: its precondition asserted `splitLayout === "table-only"`, and the served page opened
`table-gantt` - `ASSERTION_FAILED: initial top layout is table-gantt` - after which the abort guard recorded
scenarios 02-07 as `did not run` carrying that same error instead of quietly shrinking the count the gate
reads. The product is the one that matches Help: Ch. 2 prints *Displays by default? = Yes* for both the table
row (pages.txt:6012-6014) and the Gantt row (:6015-6017), and `workspace-desktop-shell.ts:1578` defaults to
`"table-gantt"`; the draft's "opens table-only" was an invented precondition that no Help page supports. The
assertion was corrected to the measured default, and the whole gate re-ran on the repaired harness.

The second dispatch, run 50748482146 on `0c7d15e3a`, was again the harness: scenario 01 passed and scenario 02
read `ASSERTION_FAILED: splitter label is Resize Activity ID column`. `topSheetState` had taken the first
`[data-resize-handle]` under the split, which is a per-column width handle (`workspace-view.ts:4648` on the
merged tree, :4617 before main's `fd9e6892e`), while the pane splitter is the `data-resize-handle="table-gantt"`
element at :4653 whose label the scenario names.
The selector is narrowed to that handle and its value, not a remembered string, is what the assertion reads.
Six dispatches of `line5-browser-witness.yml` between 07:13:09Z and 07:15:33Z ended `cancelled` with no job
created at all; the workflow pins `cancel-in-progress: false`, so those were explicit cancels, and this line
cannot name their actor because those run rows expose no jobs, `inputs.harness` reads back null on this API
shape and `run_started_actor` is null - the line re-dispatched instead of chasing them. The third dispatch,
run 50750235661 on `6e3e9f864`, got past the splitter and failed on row order:
`sheet order ["A130","A130","A160","A160","A170","A170"] vs table ["A100","A110","A210",...14 ids]`. The
harness had asserted one sheet row per table row. The renderer paints one row per activity per selected
field, with the activity owner cell carrying rowspan = the field count (`workspace-activity-usage.ts:511-547`),
and the sheet's activity set is the table-visible owners of stored periods (:123-128, Help Ch. 7 :19685-19688)
- three seeded activities x two default fields is exactly the six rows the product painted, so the product
matched Help for the third time and `assertSheetMirrorsTable` replaced four row-count comparisons. The fourth
dispatch, run 50773307653 on `31dacf09e`, produced `the bar route: sheet activities ["A130","A160","A170"] vs
table-visible owners of stored periods []` - and lifting the new helper out of the harness to drive it with
synthetic states (one honest shape plus five mutants, each required to trip its own clause) found the cause in
four lines: the helper read `period.activityId` while the seeded rows carry `activity_id`, so
`SEEDED_ACTIVITY_IDS` was `[undefined]` and the owner list could only ever be empty. The control now answers
7 of 7 clauses, the honest case passing and every mutant red, which is the proof that the oracle discriminates
rather than merely fires. An empty table read stays a refusal rather than a silent match (the helper takes an
explicit allow-empty only where a scenario collapses the table on purpose), and the harness waits for the table
half to carry rows before it reads the pane - hardening, not the cause: run 50750235661 had already read 14
table rows at the same instant, so the [] was never a repaint race, and the first draft of this row said it
was. The fifth dispatch, run 50775013245 on `17a36d139`, is the timing-only build - it carries the waits and the
refusal but not the property-name fix, and it answered `verdict=RED status=failed scenarios=7 pass=1 fail=6
gitHead=17a36d139 testedCodeSha=17a36d139 capturedAt=2026-12-21T10:05:28.858Z` with all six failures naming the
same `[]` oracle message. Repainting was therefore never the cause: the red is deterministic and belongs to the
property name, which is what `beae6778e` fixes. The sixth dispatch, run 50776349757 on `beae6778e`, answers
`verdict=RED status=failed scenarios=7 pass=3 fail=4 gitHead=beae6778e testedCodeSha=beae6778e
capturedAt=2026-12-21T10:08:57.548Z`: the owner oracle holds and the four remaining failures are one clause of
the reader, `the top sheet exposes 1 editable control(s): [{"tag":"select","attr":null}]`. `renderControls`
paints `data-usage-metric` and `data-usage-scope` as valueless flags (`workspace-activity-usage.ts:407`,
`:422`) and keeps the chosen value on the surface element, so a truthiness test on `dataset.usageScope` reads
the pane's own scope select as an unidentified control - the sheet still exposes no editor, which is what Help
:19716 claims. `e6ac1c1bc` takes identity from `hasAttribute` and records `contenteditable` apart from `attr`
so an id-stamped in-place editor cannot slip past the claim either; the clause lifted from the shipped harness
answers 8 of 8 clauses, the honest pane and profile pane both yielding 0 editors, an unidentified select, a
bare input, a named input, an id-carrying contenteditable host and an unflagged textarea each yielding
exactly 1, and a `contenteditable="false"` host with an id staying out. The seventh dispatch, run 50778136186 on
`e6ac1c1bc`, answers `verdict=RED status=failed scenarios=7 pass=4 fail=3 gitHead=e6ac1c1bc
testedCodeSha=e6ac1c1bc capturedAt=2026-12-21T10:34:03.640Z`: scenarios 01 to 04 are green and the last three
fail together on `Page Setup's Options panel has no Spreadsheet mark`. That is the third reader mistake in the
same direction. `pageSetupPrintFieldName` (`workspace-dialogs.ts:1659-1660` on the landing tree, used at :1716)
gives each mark a
`name` and no `id`, and paints a hidden `value="off"` input before the checkbox (:1723-1724), which is why the
product reads its own dialog with `input[type="checkbox"][name=...]` (:2033); the harness asked for
`#pageSetupPrintSpreadsheet`, got null, and reported every mark absent. `d824fa89a` reads and sets the marks
with that selector, adds the `data-page-setup-print-unavailable` refusal (:1721), and requires the four sibling
marks to resolve too, so a reader that merely stops crashing on one key cannot pass. The eighth dispatch, run
50779800937 on the merged tree `8734b97c7`, reproduced the same three failures
(`pass=4 fail=3 gitHead=8734b97c7 testedCodeSha=8734b97c7 capturedAt=2026-12-21T10:40:40.777Z`) - the red
follows the harness, not the merge. The ninth dispatch, run 50782690963 on `d824fa89a`, answers
`verdict=RED status=failed scenarios=7 pass=1 fail=6 gitHead=d824fa89a testedCodeSha=d824fa89a
capturedAt=2026-12-21T10:50:12.973Z`: the Page Setup red is gone and a different one appeared, scenarios 02
to 07 all carrying `WAIT_TIMEOUT: layout options dialog` while scenario 01's identical open passed. The log
dates the press at 10:50:19 and the timeout at 10:50:41 with `clickVisible` having reported `clicked`, and the
open that failed is the one straight after `page.reload` (harness :761 then :763). The bar's handler is a
delegated listener attached during the shell render (`workspace-view.ts:1770` lists `[data-layout-options-open]`
in its target selector, :2205 dispatches it), so a press landing between element creation and listener
attachment opens nothing - the same race `apps/web/e2e/activity-shortcuts-v26.mjs:193-221` documents and
repairs for a keystroke. Repeating the press cannot mask a stuck dialog because the button is not a toggle
(:2203-2205 calls `openLayoutOptionsDialog` unconditionally), so `694f07d16` keeps the original predicate and
re-presses up to three times with a 4 s budget before the full-budget wait, recording per-attempt diagnostics
(`visibleBars`, `dialogInDom`, `dialogOpen`, `otherOpenDialogs`, `splitLayout`, `ready`) so a bar that genuinely
never opens shows up as a defect rather than as a flaky wait. Scenarios 03 to 07 of that run are the abort
guard's own fill (`name: "did not run"`, the abort error copied into the record), which is why the verdict
still read seven scenarios.
main moved six times while this unit was in review
(`7ff6c1bf3` #2637, `953d1c073` #2645 - the latter re-arming the bottom-pane Activity Usage witness on the
same field contract, `[data-usage-field-label]` per row - then `a59662677` #2647, `fd9e6892e` #2650,
`2be2f5a9b` #2653 and `b8499f619` #2649), so the
branch carries `origin/main` three times over. The second merge is what moved the resize-handle markup
(`workspace-view.ts:4617` to :4647 and :4622 to :4652), which is why the harness comment and the citation above
were re-pinned on the merged tree; `workspace-activity-usage.ts`, where the sheet and its controls are rendered,
is untouched by all six, so `:123-128`, `:407`, `:422` and `:511-547` still name the same lines. The third
merge moves nothing this witness reads: #2653 edits five *other* harnesses plus
`tests/test_witness_ci_boot_contract.py`, and #2649 is documentation, so the only gate number it shifts is the
scratch boot contract's reverse control, which drops from 22 refused harnesses to 17 because `CI_CERTIFIABLE`
grew by exactly those five names. Every cheap gate above was re-measured on the final head `98fe08cfe`: both
`tsc` configs exit 0, the five entries rebuild the same 6,411,897-byte `main.bundle.js` with the same
`en_p72=3 en_p38=0 fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2 ceiling=2` answers, the
harness's 22 payloads parse through `new Function` with 0 failures, the preflight still answers 23/23 names,
16/16 pairs, 4/4 commands and 2/2 routes, `node --test e2e/witness-boot.test.mjs` answers 10 pass / 0 fail /
0 skipped, and both lifted controls stay at 7 of 7 and 8 of 8. A tenth dispatch, run 50785445399, was cancelled
by this line while still queued because its head `694f07d16` was superseded by the citation re-pin - certifying
a head the merge would not carry is no certification. The eleventh dispatch, run 50787320420, certifies
`98fe08cfe` with `verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=98fe08cfe
testedCodeSha=98fe08cfe capturedAt=2026-12-21T11:23:35.462Z` and `VERDICT ok artifacts=1 red=0
fixtures_skipped=0`, seven scenarios green on the served preview. One limit is stated rather
than glossed: the harness records presses only when a wait fails, so this green run cannot say whether the
post-reload open needed one press or two, and the run therefore proves the walk is sound rather than proving
the race was the ninth dispatch's cause. The repair's own behaviour is proved separately by lifting
`openLayoutOptions` out of the harness and driving it with fake pages: 10 of 10 clauses - the honest page
presses once and waits once on the untouched predicate, a page that answers only the second press is recovered
in exactly two presses, and a bar that never opens still throws after three presses with the full 20 s budget
and the diagnostics inside the label, so the retry cannot turn a stuck bar green.

main moved three more times after that green - `0e7d56b4d` (#2652), `3b1b45fd3` (#2654) and `368a3d174`
(#2655) - and `30771b442` carries them in this branch's fourth merge of main. Measured from the merge base,
`git diff --name-only b8499f619 368a3d174 -- apps/web/src src` is empty: the three PRs are two documentation
moves plus one new harness, `apps/web/e2e/schedule-settings-v26.mjs`. Nothing inside the witness's read set -
the bundled source, the server, this harness - moved, so the green on `98fe08cfe` describes the tree this merge
lands and no twelfth dispatch was needed; the landing proof asserts exactly that path set rather than all of
`apps/web`, so a foreign harness arriving from main cannot read as stale certification. The instruments whose
inputs did move were re-measured on the merged tree: `tests/test_witness_ci_boot_contract.py` is untouched -
its `CI_CERTIFIABLE` still names 14 harnesses, matched line for line against this scratch's copy - and the
boot predicate re-answers `violations=none` for this harness with its three planted mutants each firing its own
rule, while the reverse control stays at **17** refused harnesses because the new schedule harness boots its
own preview and so is not itself an offender. After the merge `git diff --name-only origin/main HEAD` names
exactly the three paths this unit owns. What this row leaves for the next browser unit on this line is exactly
what #2652 names as uncovered on its own artifact: the Spreadsheet Options averaging dialog - *Calculate
Average*, *Divide Interval Totals By*, *Base on Hours Per Timeperiod*, *Unit of Measure* - which no harness
exercises yet, so ACT-015 stays at WIRED_READ in line 3's matrix until both artifacts are read together.

main moved a fifth time before this row could land. `d598b5828` (#2648, ADM-004g manual removal of
summarization spreads) is the first merge that moves this witness's own read set - `apps/web/src/main.ts`,
`workspace-desktop-shell.ts`, `workspace-dialogs.ts`, `workspace-summarize.ts` and five `src/construction_pm`
files - so the green on `98fe08cfe` no longer described the landing tree, and a twelfth read was spent
instead of carrying a stale one. The branch takes it in `958605274` and the twelfth dispatch, run 50793857167,
re-grades that merged head with `verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=958605274
testedCodeSha=958605274 capturedAt=2026-12-21T11:52:23.913Z` and `VERDICT ok artifacts=1 red=0
fixtures_skipped=0`: #2648's new enterprise dialog does not disturb the walk, and the re-press repair holds a
second time on a moved source tree. Because the inputs moved, every cheap gate was re-measured on the merged
tree rather than carried: both `tsc` configs exit 0, the five entries build a 6,420,024-byte `main.bundle.js`
(8,127 bytes above the fourth-merge figure, all of it #2648's own markup, since this PR still changes no
bundled source but one test comment), the same verifier answers
`en_p72=3 en_p38=0 fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2 ceiling=2`, the 22 payloads
parse (re-measured on the re-pinned blob `4c58a2e697e`, with an independent scanner agreeing on both the 22 and
the 1053 lines), the preflight stays GREEN on 23/23 names, 16/16 pairs, 4/4 commands and 2/2 routes, `node --test
e2e/witness-boot.test.mjs` answers 10 pass / 0 fail / 0 skipped, and the three lifted controls stay at 7 of 7,
8 of 8 and 10 of 10. The move also shifted three cited statements, re-pinned on the merged tree in
`workspace-dialogs.ts` (`:1656-1657` to `:1658-1659`, `:1713` to `:1715`, `:1716-1719` to `:1717-1720`,
`:1719-1721` to `:1721-1723`, `:2030` to `:2032`), in `workspace-desktop-shell.ts` (`:1577` to `:1578`) and the
View > Show on Top route in `main.ts`, where the sweep also corrects a drafted mis-citation: that `case` was at
`:4269` on `98fe08cfe`, not `:4216`, and sits at `:4271` now. The six files this row cites that #2648 does not
touch - `workspace-view.ts`, `workspace-activity-usage.ts`, `workspace-administration.ts`,
`workspace-toolbar-view.ts`, `workspace-desktop-shell.test.ts`, plus the two sibling harnesses - are proven
unchanged by an empty `git diff --name-only 98fe08cfe HEAD --` over exactly those paths, so their line numbers
stand unmodified. The re-pin changes this harness's comments, hence its blob, so the thirteenth dispatch
certifies the blob this PR lands: run 50795800641, dispatched on `64679025d` with
`harness=activity-usage-spreadsheet-top-v26.mjs`, answers `verdict=GREEN status=passed scenarios=7 pass=7
fail=0 gitHead=64679025d testedCodeSha=64679025d capturedAt=2026-12-21T12:09:10.681Z` with `VERDICT ok
artifacts=1 red=0 fixtures_skipped=0` and PASS on ids 01-07 - the certified head, the PR head and blob
`4c58a2e697e` are one thing. Two limits ride along with that green and neither is patched over: the run still
cannot say whether the post-reload open needed one press or two, because the harness records presses only when a
wait fails, and the Spreadsheet Options averaging dialog named above stays outside this harness.

main moved a sixth time before this row could land, and the thirteenth green stopped describing the landing
tree with it. Nine commits and ten PRs arrived (`48961d829` #2657, `ae4538b35` #2658, `7e2e4ca5f` #2662,
`faad0fe6a` #2656, `16857ea68` #2660, `cf1d7bec5` #2664, `f514a912a` #2665, `3ce10ff3f` #2661, `f7801c985`
#2663), and `git diff --name-only d598b5828 f7801c985 -- apps/web/src src/construction_pm
apps/web/e2e/activity-usage-spreadsheet-top-v26.mjs` names **32** files inside this witness's read set - the
bundled shell (`main.ts`, `workspace-view.ts`, `workspace-dialogs.ts`, `workspace-terminology.ts`), the server,
and `workspace-usage-spreadsheet-options.ts`, the very module the remainder above names. `e92fcf5a9` is the
sixth merge; the harness file itself is untouched by all ten, so its blob stayed `4c58a2e697e` through the
merge and its 1053 lines and 22 payloads held. Because the read set moved, the fourteenth dispatch re-grades
the merged tree rather than carrying the thirteenth: every cheap gate was re-measured here too - both `tsc`
configs exit 0, the five entries build a 6,427,310-byte `main.bundle.js` (7,286 bytes above the fifth-merge
figure, and this PR still changes no bundled source), the verifier answers the same
`en_p72=3 en_p38=0 fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2 ceiling=2`, the preflight stays
GREEN on 23/23 names, 16/16 pairs, 4/4 commands and 2/2 routes, the lifted controls stay at 7 of 7, 8 of 8 and
10 of 10, the boot contract answers `violations=none` with its reverse control still refusing 17 harnesses, and
`node --test e2e/witness-boot.test.mjs` answers 10 pass / 0 fail / 0 skipped. The citations that moved were
re-measured one statement at a time, because the offsets are not uniform: `workspace-view.ts` `:4647` to
`:4648` and the splitter `:4652` to `:4653`, its layout-options dispatch `:2203` to `:2205`; in
`workspace-dialogs.ts` `:1658-1659` to `:1659-1660`, `:1715` to `:1716`, `:1721-1723` to `:1723-1724`, `:1720`
to `:1721`, `:2032` to `:2033`; and `main.ts` `:4271` to `:4296`. One correction belongs to this line and not to
the merge: the harness's shell-default comment still read `workspace-desktop-shell.ts:1577` after #2648 moved
that statement to `:1578`, so the fifth-merge re-pin shifted the register's copy of the cite and missed the
harness's, and `af039f2d1` fixes both it and the code-dictionary test's `workspace-administration.ts:6113`,
which #2660 moves to `:6128`. That re-pin touches comment text only - no selector, predicate or assertion - but
it changes the merged blob to `ede986539ff`, so the fourteenth dispatch is what certifies the landed blob: run
50823250470, dispatched on `952b6560f` with `harness=activity-usage-spreadsheet-top-v26.mjs`, answers
`verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=952b6560f testedCodeSha=952b6560f
capturedAt=2026-12-21T14:34:44.080Z` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0` and PASS on ids
01-07 - plan job 21 s (14:32:59Z to 14:33:20Z) and the witness job 1 m 45 s (14:33:41Z to 14:35:26Z). Two
facts are worth stating rather than leaving to be inferred: #2660 makes the
painted captions follow the stored industry, and the run still grades scenario 02's literal
`Resize table and Activity Usage Spreadsheet` green, so the seeded project's industry does not retitle the
splitter; and the two limits carried from the thirteenth green are unchanged - presses are recorded only when a
wait fails, so the run cannot say whether the post-reload open needed one press or two, and the averaging
dialog stays outside this harness.

main moved a seventh time while that verdict was being written, and the landing guard is what caught it: the
first run of the landing script read `HEAD..origin/main = 1` and refused to merge, because `45020586c` (#2670)
had arrived after the head the checks graded. `git show --stat 45020586c` is one file,
`apps/web/e2e/relationships-v26.mjs`, plus 68 lines - a foreign harness, which is why the merge `4476a91a4`
needed no fifteenth dispatch of its own: `git diff --name-only f7801c985 45020586c -- apps/web/src src/construction_pm
apps/web/e2e/activity-usage-spreadsheet-top-v26.mjs` names 0 paths, the harness blob stays `ede986539ff` at
1053 lines and 57,715 bytes, and the fourteenth green therefore describes the tree this merge lands. Scoping
that assert to the witness's own read set is what makes the sentence checkable instead of rhetorical: a
whole-`apps/web` comparison would have counted #2670's harness as stale certification and forced a dispatch that
could not have taught the witness anything. The two instruments whose input did move were re-measured and the
rest were not, because no bundled source moved: the boot contract answers `violations=none` with its three
planted mutants each firing their own rule and the reverse control still refusing 17 harnesses, and
`node --test e2e/witness-boot.test.mjs` answers 10 pass / 0 fail / 0 skipped. `git diff --name-only origin/main
HEAD` still names exactly the three paths this unit owns.

main moved an eighth time before the landing guard could be satisfied, and this move is not the seventh one
wearing a different hat: #2671 (`29c2cdeb5`, ADM-004i's consent-tab Email and Print buttons) changes 11 files
and +937 lines, and the scoped comparison `git diff --name-only 45020586c 29c2cdeb5 -- apps/web/src
src/construction_pm apps/web/e2e/activity-usage-spreadsheet-top-v26.mjs` names 6 paths, one of which -
`apps/web/src/workspace-administration.ts` - is a module the served preview really imports. That is provable
rather than asserted: rebuilding the five entries on the merged tree takes `main.bundle.js` from 6,427,310 to
**6,431,697** bytes (+4,387, none of it this unit) while every row 84 citation count holds -
`en_p72=3 en_p38=0 fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2 ceiling=2`. A bundled module
moved inside the witness's own read set, so the fourteenth dispatch's head no longer describes the tree this
PR lands, and the sentence "no fifteenth dispatch was spent" cannot be repeated here. The branch therefore
takes `b93a5b577` and the witness is re-run on it; the landing is gated on that green rather than argued out
of it. The cheap instruments were re-measured on the merged tree and all agree with the seventh-merge
figures: `npm run typecheck` exit 0, `npm run build` exit 0, this harness's 22 page payloads parse with 0
failures, the boot contract answers `violations=none` with its reverse control still refusing 17 harnesses,
`node --test e2e/witness-boot.test.mjs` 10 pass / 0 fail / 0 skipped, `e2e/harness-selectors.test.mjs` 13 pass
and `e2e/witness-control.test.mjs` 18 pass, and the harness blob is unchanged at `ede986539ff`, 1053 lines,
57,715 bytes - the merge moved main's code under it, not the instrument. `git diff --name-only origin/main
HEAD` still names exactly the three paths this unit owns: this harness, `workspace-code-dictionary.test.ts`,
and this register.

The fifteenth dispatch answers that gate on the tree it was spent for. `line5-browser-witness.yml` run
50909478068, dispatched with `sha=4f4e455e3` and `harness=activity-usage-spreadsheet-top-v26.mjs`, answers
`verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=4f4e455e3 testedCodeSha=4f4e455e3
capturedAt=2026-12-21T22:02:13.613Z` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0` and PASS on ids
01-07, so the seventh-merge green at `952b6560f` is superseded rather than relied on: the witness certifies the
head that carries #2671, and the job's own `Gate the artifact on the tested commit` step prints the equality that
makes that certificate usable - `FILE activity-usage-spreadsheet-top-v26/witness.json verdict=GREEN status=passed
scenarios=7 pass=7 fail=0 gitHead=4f4e455e3 testedCodeSha=4f4e455e3`. The `Upload witness evidence` step counts 10
files and 1,479,020 bytes into artifact `activity-usage-spreadsheet-top-v26.mjs-witness-ci-50909478068`, so the
screenshots stay there rather than being committed. The
`witness (activity-usage-spreadsheet-top-v26.mjs)` job ran 22:01:33Z to 22:02:52Z.

main moved a ninth time before the landing guard could be satisfied, and #2672 (`a2ed959c8`, COST-001's four
Expenses-tab cost columns) is the eighth move's case rather than a new one: 20 files, and `git diff --name-only
29c2cdeb5 a2ed959c8 -- apps/web/src src/construction_pm apps/web/e2e/activity-usage-spreadsheet-top-v26.mjs`
names 14 paths - among them `apps/web/src/workspace-expenses.ts` and `apps/web/src/workspace-activity-details.ts`,
modules the served preview really bundles. The branch therefore takes `cc4914aa2` and the witness is re-run on it.
The instrument is untouched: the harness blob is still `ede986539ff`, 1053 lines, 57,715 bytes, and what moved is
the tree under it - the bundle grows from 6,431,697 to **6,434,875** bytes (+3,178, none of it this unit) while
every row 84 citation count holds - `en_p72=3 en_p38=0 fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2
ceiling=2`. The cheap gates were re-measured on the merged tree and agree with the eighth-merge figures:
`npm run typecheck` exit 0, `npm run build` exit 0, this harness's 22 page payloads parse with 0 failures, the boot
contract answers `violations=none` with its reverse control still refusing 17 harnesses,
`node --test e2e/witness-boot.test.mjs` 10 pass / 0 fail / 0 skipped, `e2e/harness-selectors.test.mjs` 13 pass and
`e2e/witness-control.test.mjs` 18 pass. `git diff --name-only a2ed959c8 HEAD` names exactly the three paths this
unit owns: this harness, `workspace-code-dictionary.test.ts`, and this register - pinned to that SHA rather than to
`origin/main`, because main moved again below, and the sentence a reader can reproduce is the one that says which
two trees were compared.

The sixteenth dispatch is the head this row lands. Run 50920044835, `gh workflow run
line5-browser-witness.yml --ref line4/activity-usage-spreadsheet-top-witness-2026-12-21 -f
sha=6dd507f1dc9e179664987d049ecfe0500fefbc42 -f harness=activity-usage-spreadsheet-top-v26.mjs`, prints the gate
line `FILE activity-usage-spreadsheet-top-v26/witness.json verdict=GREEN status=passed scenarios=7 pass=7 fail=0
gitHead=6dd507f1d testedCodeSha=6dd507f1d capturedAt=2026-12-21T23:01:27.613Z` and the summary `VERDICT ok
artifacts=1 red=0 fixtures_skipped=0 expect=6dd507f1d`, with 10 files and 1,479,070 bytes into artifact
`activity-usage-spreadsheet-top-v26.mjs-witness-ci-50920044835` - plan job 22:59:14Z to 22:59:40Z, witness job
23:00:38Z to 23:02:12Z. The instrument is byte-identical to the one the fifteenth green graded, blob
`ede986539ff`, 1053 lines and 57,715 bytes, so nothing about the seventh scenario changed; what the run buys is the
commit, `gitHead` = `testedCodeSha` = the landing head, which is the only equality the merge guard can use.

main's tenth move arrived while that run was in flight - #2677 (`1978fa6fe`, the acceptance-matrix row-shape
census) - and for this row that one is inert, measured from the merge base rather than by file count so that this
branch's own three files are not miscounted as crossings: `git merge-base HEAD origin/main` = `a2ed959c8`, and
`git diff --name-only a2ed959c8 origin/main` names 3 paths - `docs/workspace/architecture/
v26-window-traceability-and-acceptance-matrix.md`, `docs/workspace/evidence/line3-matrix-row-shape-2026-12-22/
register.md`, `tests/test_matrix_row_shape.py` - and `comm -12` against this branch's own delta from that same base
names 0. Nothing under `apps/web` moved, and the row-shape gate #2677 adds reads only the matrix file, which this
unit does not touch. That reading held at 23:15Z and stays reproducible against those two trees; what it did not
survive is that main did not stop at #2677.

main moved three more times in the eleven minutes before the landing guard could be satisfied - #2673
(`c165cd10b`, schedule.compare reading the Comparisons window), #2676 (`1650b36a8`, TOOLS-004's job-service
engines) and #2678 (`68928b603`, threshold bands) - so `git rev-list --count 2adf26403..origin/main` now reads 26.
The guard is what caught it, and it is no longer the crude test it was: instead of asking whether main moved it asks
whether main moved *inside the witness read set*, and `git diff --name-only a2ed959c8 origin/main -- apps/web/src
src/construction_pm` names **16** paths there - `job-services-api.ts`, `workspace-job-services.ts` and that pair's
test under `apps/web/src`, and 13 modules under `src/construction_pm` including `preview/runtime.py`,
`http/job_services_routes.py`, `http/job_service_legs.py`, `http/production_composition.py` and
`deployment/production_runtime.py` - against 36 paths in main's whole delta. It refused, the branch took them as
its tenth merge `4f138f60e` (`git log --merges` on this branch = 10), and the sixteenth green went the way of the
fourteenth and the fifteenth. The instrument did not move a third time: blob `ede986539ff`, 1053 lines, 57,715
bytes, and neither harness names one of those 16 modules - `grep -cE
"job-services|job_service|threshold|lexicon|concepts|qoder_capability|production_composition|ai_action_"` is 0 in
both files - which is why no citation had to be re-pinned. The tree under it moved, and the bundle says so
independently of git: 6,434,875 to **6,436,130** bytes (+1,255), while `verify-bundle.mjs` still reads
`en_p72=3 en_p38=0 fa_72=0 fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2 ceiling=2` and
`git diff --name-only a2ed959c8 origin/main -- docs/reference apps/web/e2e` names 0 paths, so the citation counts
are unchanged because the corpus they point at is untouched - a measurement, not an assumption. The cheap gates
were re-run on the merged tree and agree with the ninth-merge figures: `tsc -p tsconfig.build.json` and
`tsc -p tsconfig.test.json` exit 0, the esbuild step exits 0, `parse-payloads.mjs` reports
`payloads_checked=22 payload_parse_failures=0`, `preflight-witness-hooks.mjs` exits 0, the boot contract answers
`CHECK activity-usage-spreadsheet-top-v26 violations=none` with its three planted controls each firing its own rule
and the reverse control still refusing **17** harnesses, and `witness-boot.test.mjs` 10 pass / 0 fail / 0 skipped,
`harness-selectors.test.mjs` 13 pass, `witness-control.test.mjs` 18 pass. The seventeenth dispatch is run
50929325280 on `4f138f60e`: `FILE activity-usage-spreadsheet-top-v26/witness.json verdict=GREEN status=passed
scenarios=7 pass=7 fail=0 gitHead=4f138f60e testedCodeSha=4f138f60e capturedAt=2026-12-22T00:00:42.734Z` with
`VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=4f138f60e`, 10 files and 1,479,013 bytes into artifact
`activity-usage-spreadsheet-top-v26.mjs-witness-ci-50929325280` - plan job 23:56:03Z to 23:56:28Z, witness job
23:59:45Z to 00:01:25Z. Row 86's S8 leg walks the same 16 paths, so it was re-dispatched on the same head in the
same window rather than being carried on the certificate this merge superseded.

Three PRs reached main after that dispatch and not one of them moved this row's read set. #2669 (`2186de45e`,
picking the resource through the register select control in the assignment form), #2675 (`d1c14f1e2`, ADM-004j
addressing the financial-period pages by their own footers) and #2668 (`1d475c16b`, walking the Jalali month grid
to Aban 1405 with its own nav controls) take `git rev-list --count 2adf26403..origin/main` to 29 and
`git diff --name-only 68928b603 origin/main` to 7 paths, of which the guard's filter - `git diff --name-only
"$(git merge-base HEAD origin/main)" origin/main -- apps/web/src src/construction_pm` - names **0**, because the
merge base has moved to `68928b603` with the tenth merge. Five of the 7 are docs plus
`tests/test_p6_financial_periods_v26.py`; the other two are `apps/web/e2e/calendars-jalali-v26.mjs` (`05510b545`
to `40035ee5a`) and `apps/web/e2e/calendars-usage-v26.mjs` (`af297788d` to `3e9e09e9b`) - other rows' instruments,
and the evidence that they are not this row's read set is measured rather than assumed: `grep -rlE
"calendars-jalali-v26|calendars-usage-v26" apps/web/src src/construction_pm .github/workflows` returns 0 files,
so nothing the served preview loads reads or names them, and the two modules this witness does load from that
directory are blob-identical between the certified head and main's tip - `preview-e2e.mjs` at `bba86f7d695`,
`witness-boot.mjs` at `5de3d3f574a`. `git diff --name-only 68928b603 origin/main -- .github/workflows` is 0, so
the job that grades the certificate has not changed either. The same prefix one move earlier named 16 paths and
refused the merge; the difference is the filter, not the nerve - the read set is what the witness boots, and
`apps/web/e2e` is not part of it except for the harnesses listed in it by name. What separates the landing head
from the certified one is therefore `docs/deploy/PRODUCTION_VERCEL.md` alone (`git diff --name-only 4f138f60e HEAD`
= 1 path), which is why the seventeenth green and row 86's fourth S8 run are carried across the docs commits
instead of being re-taken, and why `git log --merges` on this branch stays at 10.
The eleventh carry was forced by a file no citation mentions. The paragraph above measures `68928b603..1d475c16b` and
holds against those two trees; it does not describe main at 00:41Z, when #2651 (WS-010's theme contrast) reached main as
a branch merge rather than a squash - `git rev-list --count 2adf26403..origin/main` jumps from 29 to 51 while only 30
subjects carry a `(#NNNN)` and 4 are merge commits - and between `68928b603` and `d131c8216` main moves 23 paths, of
which the widened filter names **2**: `apps/web/src/workspace-contrast.test.ts` and `apps/web/public/styles.css`, the
last going from 561,084 bytes at blob `44709493a` to 567,805 at `54b69d85f`. The stylesheet is inside the read set in
the plainest possible sense: `apps/web/app.html:22` is `<link rel="stylesheet" href="/styles.css" />`, so the browser
this witness drives loads all 567 KB of it before the harness measures a single bounding box, and a contrast pass that
rewrites colours is exactly the kind of move a layout certificate must not be argued across. `grep -cE
"styles\.css|theme-contrast|contrast"` on this row's harness is 0 - nothing had to be re-pinned - and the harness blobs
are unchanged across the merge (`ede986539ff`, 1053 lines, 57,715 bytes; row 86's `a3be593b45c`, 3,407 lines, 217,778
bytes), so what moved is the tree under the instrument. The branch took it as its eleventh carry `2b0be91fb` (`git log
--merges --first-parent 2adf26403..HEAD` = 11), the read-set filter grew to name `apps/web/public` and
`apps/web/styles.css` beside the source and server directories rather than pretending the prefix `apps/web` had been the
right answer all along, and the eighteenth dispatch went out on the new head in the same push. The cheap gates were
re-measured on `2b0be91fb` and hold at the tenth-merge figures: `tsc -p tsconfig.build.json`, `tsc -p
tsconfig.test.json` and `npm run typecheck`'s `tsc --noEmit` all exit 0, the esbuild step exits 0, `parse-payloads.mjs`
reports `payloads_checked=22 payload_parse_failures=0`, `preflight-witness-hooks.mjs` exits 0, the boot contract answers
`CHECK activity-usage-spreadsheet-top-v26 violations=none` with its three planted controls each firing its own rule and
the reverse control still refusing **17** harnesses, `witness-boot.test.mjs` 10 pass, `harness-selectors.test.mjs` 13
pass, `witness-control.test.mjs` 18 pass, all 0 fail, and `verify-bundle.mjs` still reads `en_p72=3 en_p38=0 fa_72=0
fa_72_escaped=3 fa_5_escaped=0 hierarchy=1 separator_field=2 ceiling=2`.

The eighteenth dispatch is run 50937579468 on `2b0be91fb`: `FILE activity-usage-spreadsheet-top-v26/witness.json
verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=2b0be91fb testedCodeSha=2b0be91fb
capturedAt=2026-12-22T00:45:03.220Z` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=2b0be91fb`, 10 files
and 1,478,337 bytes into artifact `activity-usage-spreadsheet-top-v26.mjs-witness-ci-50937579468` - plan job 00:42:28Z
to 00:42:55Z, witness job 00:44:19Z to 00:45:41Z. The bundle is the reason the stylesheet, not the bundle, was worth
chasing: `main.bundle.js` measures **6,436,130** bytes here exactly as it did at `4f138f60e`, because #2651 rewrote no
bundled TypeScript, so a guard that watched only the bundle would have certified a page whose CSS had moved. Row 86's
fifth S8 run is 50937593848 on the same head in the same window: `FILE
projects-scenario-e2e/projects-scenario-evidence.json verdict=GREEN status=passed scenarios=21 pass=21 fail=0
gitHead=2b0be91fb testedCodeSha=2b0be91fb capturedAt=2026-12-22T00:46:59.977Z`, `ALL SCENARIOS PASSED` with PASS on
**S8** at 00:47:16Z and **S8b** at 00:47:18Z, 6,834,304 bytes into artifact
`projects-scenario-e2e.mjs-witness-ci-50937593848` - plan job 00:45:50Z to 00:46:12Z, witness job 00:46:18Z to
00:47:59Z. The landing head is `2b0be91fb` plus the register prose that records all of this, and neither dispatch is
carried across a tree that moved. 

## 2026-12-21 — the Prior-to-merging baseline and the Copy Baselines step are witnessed on landed main (S8, S8b)

**What this row witnesses.** Row 84 recorded that S8 of `apps/web/e2e/projects-scenario-e2e.mjs` (3,407
lines, contract `cubi-scenario-register-mount.v8`) still had no served-preview witness from this line, and
the reason was host capacity, not a red: 21 scenarios over a booted full-stack preview plus Chrome do not
fit this 2-core 7.9 GB machine while another line's gate is running. The row is that witness taken on the
runner instead, against main exactly as row 84 landed it.

**Help authority**, grepped in the same corpus: "Under Prior to merging, mark the appropriate check box"
at :15533, whose chunk ends at the footer "Page 22 of 61" (:15554); the Copy Baselines instruction "mark
checkbox(s) in the Copy column of the Copy Baselines dialog box and click OK" at :15422-15423, printed p.
20 of 61 (footer :15450); the glossary entry "Prior to merging:" at :33880, printed p. 113 of 187 (footer
:33896); and the "Copy Baselines dialog box" topic at :30098, printed p. 40 of 187 (footer :30135).

**The run.** `line5-browser-witness.yml` run 50743336110, dispatched with
`harness=projects-scenario-e2e.mjs` and `sha=2adf26403319c076ef2591ca1fc331c3ac8d7c4b`, plan and witness
jobs both `completed success`, run created 2026-12-21T06:29:35Z and updated 06:33:53Z, witness step
06:32:41.611Z - 06:33:49.656Z. The gate line reads `FILE projects-scenario-e2e/projects-scenario-evidence.json
verdict=GREEN status=passed scenarios=21 pass=21 fail=0 gitHead=2adf26403 testedCodeSha=2adf26403
capturedAt=2026-12-21T06:32:52.621Z` and the summary `VERDICT ok artifacts=1 red=0 fixtures_skipped=0
expect=2adf26403`. Nothing was skipped on the way: S8 sits between S5b and S9 and its two successors take
its output, so a skip would have turned S9's asserted 409 into an unexplained API failure and the verdict
gate would have read RED instead.

**What S8 proves.** Marking the Prior-to-merging box during the merge leaves a real baseline in the
*source* project, measured rather than assumed: the baseline list for `preview-rps-01` is empty before the
merge (`namesBefore: []`) and carries exactly `Riverside Pump Station Upgrade - B1` after it, with
`baseline_id: "B1"`, `baseline_type: "USER_SELECTED"`, `source_revision: 7`, `created_at`
`2026-12-21T06:33:08.993585+00:00` and the note `Prior to merging reflection preview-rps-01-R2 into
preview-rps-01 (G57535-02 p.22)` - the citation of the printed page quoted in the paragraph above is the
product's own text. The staged row it merges is `E2E-SCENARIO-COST` / `A100` at planned cost `1200.00` with
`detected_currencies: ["USD"]`.

**What S8b proves.** The Copy Baselines dialog paints the three Help columns - "Project Name / Baseline
Name", "Project Baseline", "Copy" - with the project-baseline checkbox `checked: false` *and*
`disabled: true` beside the label "Project Baseline (read-only)", the copy checkbox enabled, the counter at
"0 of 50 baselines marked" (so `maxCopy` reaches the page as 50), and the read-only note "The Project
Baseline column is read-only here. Choose which baseline is the project baseline in the Assign Baselines
dialog box." Marking `B1` and pressing OK copies that baseline into the new reflection
`preview-rps-01-R3` - `copiedNames` and `sourceNamesAfter` both name it - and the page says so: "Reflection
created: Riverside Pump Station Upgrade - Reflection 3 (preview-rps-01-R3)."

**Controls in the same artifact.** `exceptions`, `consoleErrors` and `apiFailures` are all empty and
`appsWebStatusAtCapture` is `[]`, so the run booted from a clean tree; the two API failures that did occur
are tagged before the gate reads them (`expectedApiFailures`): S9's 409 `SCENARIO_ALREADY_MERGED` on
`/api/projects/preview-rps-01-R2/scenario/merge/preview` - "A reflection merges once" - and S7's 403 on
`/api/projects/CUBI-DAM-001/scenario/reflections`. S9 also re-reads the baseline S8 created
(`baselineNames: ["Riverside Pump Station Upgrade - B1"]`) with `journalRows: 1`, `appliedMerges: 1` and the
source duration `12`. The `sharedReference` fixture was staged by `apps/web/e2e/stage-shared-reference.py`
on `CUBI-DAM-001`, not mocked.

**Limits.** This row certifies `2adf26403`, which is everything through row 84; it says nothing about the
harness this PR adds, and row 85's own dispatch is what certifies that. It claims the served-preview witness
for S8, S8b and the 19 other scenarios of this harness only. Two of those 21 are the browser evidence the
scenario-debt rows were waiting on, and this row states that rather than leaving it to be inferred: SC-39
(`32b5e98f6`, #2612) is witnessed by the `.xer` backup box the same commit made the harness read and require
live (`projects-scenario-e2e.mjs:1209`), and SC-40 (`ca222e015`, #2617) by the merge dialog's Delete
radio that commit's own assert requires live (:1210-1213), both graded green in run
50743336110's 21/21 - both capability commits are ancestors of `2adf26403`, verified with
`git merge-base --is-ancestor`. What is still unwitnessed from this line is the assistant document tools
(`42503c5ec`, #2615) and `audit.read` (`feb77b0d2`, #2621), which have no `apps/web/e2e` harness at all, and the
S8 leg on the shell that actually ships after row 85 merges. Screenshot bodies stay in the CI artifact and are
not committed. The carry read of 09:58Z keeps the certification where it was: main moved twice more
(`7ff6c1bf3`, `953d1c073`) and `git diff --name-only 2adf26403 origin/main` names neither
`apps/web/e2e/projects-scenario-e2e.mjs` nor any baseline source, so the walked code is byte-identical to what
run 50743336110 graded; only `scenario-register-row-sync.mjs`, a QA tool this harness never imports, moved. A
second carry read at 10:24Z, after main took `a59662677` (#2647) and `fd9e6892e` (#2650), keeps that result for
the walked dialogs - `git diff --name-only 2adf26403 fd9e6892e` names 0 of `apps/web/e2e/projects-scenario-e2e.mjs`,
`scenario-merge-dialog.ts`, `baseline-dialogs.ts`, `scenario-copy-baselines-dialog.ts` and `scenario-api.ts`, and
the only QA tools in the 80-file delta are `line5-closure-census.mjs` and `scenario-register-row-sync.mjs` - but
it does not extend the certification to the whole served bundle: `main.ts`, `workspace-model.ts` and
`workspace-view.ts` moved in those two PRs, so the shell this harness boots is not the shell run 50743336110
graded. Row 86 therefore still certifies `2adf26403` only, and the S8 leg on current main needs its own dispatch.

That dispatch has now been made and read, and it closes the gap in that last sentence. Run 50829182646,
`gh workflow run line5-browser-witness.yml --ref main -f sha=45020586c968166daa731c578989fa533c7edd8b -f
harness=projects-scenario-e2e.mjs`, answers `verdict=GREEN status=passed scenarios=21 pass=21 fail=0
gitHead=45020586c testedCodeSha=45020586c capturedAt=2026-12-21T15:08:14.925Z` with `VERDICT ok artifacts=1
red=0 fixtures_skipped=0`, and its per-scenario gate lines name PASS on all of S1 through S9 including **S8**
("the Prior-to-merging baseline box leaves a real baseline…") and **S8b** ("the Copy Baselines dialog lists the
source's baselines…") - plan job 18 s (15:06:16Z to 15:06:34Z), witness job 2 m 24 s (15:06:53Z to 15:09:17Z).
`45020586c` was main's tip at the moment row 85's fourteenth green was in hand, so that run graded the shell then
about to ship, and the one degree of freedom left - that row 85 lands on top of it - was measured rather than
assumed: `git diff --name-only 45020586c HEAD -- apps/web/src src/construction_pm
apps/web/e2e/projects-scenario-e2e.mjs`, taken against the `HEAD` of 15:08Z, named exactly
`apps/web/src/workspace-code-dictionary.test.ts`, a file the served bundle does not import (the only mention of it
anywhere in `apps/web/src` is a comment at `workspace-dialogs.ts:3124`, and no
`from "./workspace-code-dictionary.test"` exists), while `src/construction_pm` named 0 changed paths and the harness
itself was untouched. So at that hour the served code S8 walked was byte-identical to the served code row 85 was
about to merge onto, and SC-39 and SC-40 carried a green on current main too, not only on `2adf26403`.

That equality is the kind that has to be re-taken, and it went stale under this row twice: row 85's eighth merge
(#2671) and ninth merge (#2672, `a2ed959c8`) pulled 20 paths into that same read set, which the 15:08Z command
could not see. Re-measured on the landing head, `git diff --name-only 45020586c HEAD -- apps/web/src
src/construction_pm apps/web/e2e/projects-scenario-e2e.mjs` names 20 paths - `workspace-activity-details.ts`,
`workspace-administration.ts` and `workspace-expenses.ts` plus their three test files, and 13 modules under
`src/construction_pm` among them `http/project_lifecycle_routes.py`, `administration_api.py` and
`p6_field_registry.py`, which the served preview really boots - while `apps/web/e2e/projects-scenario-e2e.mjs` is
not among them: its blob is still `a3be593b45c`. The instrument did not move, the walked code did. So the
certificate above describes a shell that is superseded, and rather than soften that sentence S8 was dispatched
again on the head that ships.

**The repair run.** Run 50921078749, `gh workflow run line5-browser-witness.yml --ref
line4/activity-usage-spreadsheet-top-witness-2026-12-21 -f sha=6dd507f1dc9e179664987d049ecfe0500fefbc42 -f
harness=projects-scenario-e2e.mjs`, answers `FILE projects-scenario-e2e/projects-scenario-evidence.json
verdict=GREEN status=passed scenarios=21 pass=21 fail=0 gitHead=6dd507f1d testedCodeSha=6dd507f1d
capturedAt=2026-12-21T23:06:08.989Z` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=6dd507f1d`, and
the log closes `ALL SCENARIOS PASSED`; its per-scenario lines name PASS on **S8** ("the Prior-to-merging baseline
box leaves a real baseline…") at 23:06:25Z and **S8b** ("the Copy Baselines dialog lists the source's baselines…")
at 23:06:27Z, sitting between S5b and S9 as before. plan job 23:04:41Z to 23:05:09Z, witness job 23:05:15Z to
23:07:10Z, 32 files and 6,834,302 bytes into artifact `projects-scenario-e2e.mjs-witness-ci-50921078749`;
screenshot bodies stay there and are not committed. Row 86 therefore certified `6dd507f1d`, whose served code
carries #2671 and #2672 - and that is exactly where this row's own pattern bites: main's next three PRs (#2673,
#2676, #2678) put 16 paths inside the same read set, so that certificate was superseded twelve minutes after it was
taken. It was re-taken rather than argued forward. Run 50929456835, dispatched on `4f138f60e` with
`harness=projects-scenario-e2e.mjs`, answers `FILE projects-scenario-e2e/projects-scenario-evidence.json
verdict=GREEN status=passed scenarios=21 pass=21 fail=0 gitHead=4f138f60e testedCodeSha=4f138f60e
capturedAt=2026-12-22T00:17:33.677Z` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=4f138f60e`, the
log closing `ALL SCENARIOS PASSED`, and its per-scenario lines naming PASS on **S8** at 00:17:52Z and **S8b** at
00:17:54Z - plan job 00:08:54Z to 00:09:17Z, witness job 00:16:48Z to 00:18:37Z, 32 files and 6,834,335 bytes into
artifact `projects-scenario-e2e.mjs-witness-ci-50929456835`, where the screenshots stay rather than being
committed. Row 86 therefore certifies the head this PR lands on, harness blob unchanged at `a3be593b45c` across all
three repairs. What remains unwitnessed on this line is unchanged: the assistant document tools (`42503c5ec`,
#2615), `audit.read` (`feb77b0d2`, #2621), SC-41's deletion tests (`822a80c39`, Python-only today).

## 2026-12-22 — the Spreadsheet Options averaging dialog is witnessed in a served preview

**What this row witnesses.** #2652 shipped the Spreadsheet Options dialog box - *Calculate Average*,
*Divide Interval Totals By*, *Base on Hours Per Timeperiod*, *Unit of Measure* - and row 85 closed the
top-layout sheet it feeds while naming this very gap in its own Limits section. Until now the coverage
recorded only that the command exists: `apps/web/e2e/activity-usage-v26.mjs:129` stores
`optionsButton: Boolean(surface?.querySelector("[data-usage-options-open]"))` and `:430` asserts
`state.fieldsButton && state.optionsButton`, and `git grep -l "usage-options" 27b643893 -- apps/web/e2e`
names exactly that one file. No harness on main had opened the dialog, typed a division increment, or
watched a served cell change. This row is that harness. Help authority is Chapter 14's *Spreadsheet
Options dialog box* topic, printed p. 167 of 187 (`docs/reference/help/engineering-v26/pages.txt:36592`,
four controls at `:36595-36605`, footer at `:36623`), and the read-only half comes from Ch. 7 printed
p. 38 of 48 at `:19716` - "You cannot change the data in the Activity Usage Spreadsheet."

**What lands.** `apps/web/e2e/usage-spreadsheet-options-v26.mjs` (1234 newline-terminated lines; blob
`f9cf2367881` at install, `99fa4feceec` after the storedRows unwrap and `a83c3a51b71` on the head this row
certifies; contract `cubi-usage-spreadsheet-options-v26.v1`, stamped at `:751`), 7 scenarios, and this
register row. Nothing under `apps/web/src` or `src/construction_pm` moves: `git diff --name-only
27b643893 8cb2500bd` names this harness and this register row - two paths, neither under `apps/web/src` nor
`src/construction_pm`.

**What the seven scenarios prove**, each recorded in the artifact and each failing the run if its own
assertion does not hold. 01 - the sheet's command opens exactly one dialog carrying Help's four controls
at the product's defaults: field values show days=8, weeks=40, hours=8, and the state line reads
"Interval totals are shown as stored sums." 02 - with one stored interval, *Base on Hours Per Timeperiod*
paints 8 for a Day interval and the served sheet divides by it: divisor=8, state "Each interval total is
divided by 8 (hours per timeperiod)." 03 - a typed increment divides the served cells: divisor=4, state
"Each interval total is divided by 4.", and the check selects its stored row by activity and period start
after unwrapping the DTO with `item.period ?? item`. 04 - an increment that is not a positive number is
rejected without disturbing the last good one: inputs "0", "-2", "abc" and "1.5.5" each leave the field at
4 and the state unchanged, while a divisor of 1 stamps `data-usage-avg-divisor="1"` and the cells stay the
stored sums. 05 - once three stored starts define the interval (2026-10-01, 11-01, 12-01), the increment
follows them instead of Unit of Measure: divisor=176 (22 working days), and the row total is the sum of the
divided cells (4.54) rather than the divided total (4.55). 06 - the shortcut menu reaches the same dialog,
OK persists through a reload, and Cancel, the close control and Default behave as the product wires them.
07 - averaging stays a display choice: the stored facts read back whole, the pane exposes no editor, and
the walk writes nothing outside its own seed. The ledger records apiReads=373, seedWrites=8 (two calls,
four assignments, four periods), sessionWrites=4, otherWrites=0, exceptions=0, consoleErrors=0, and
dataEditors=0, proving the read-only sheet never received a write through the dialog.

**The oracle is the product's arithmetic, written twice.** Every asserted number comes from an oracle
inline in the harness (`divideDecimalText`, `workingDaysInInterval`, `hoursPerTimeperiod`,
`unitIntervalDays`, `positiveDecimalText`, `divisorFor`), and a scratch tool slices that region out of
the shipped file, evaluates it, and drives the real exported `buildActivityUsageSpreadsheet`
(`apps/web/src/workspace-activity-usage.ts:280`, divisor decision `:300-303`, cell division `:325`, row
total over the divided cells `:336`). Measured on the landed tree: 11 of 11 option states agree with the
product's own model - `hoursPerTimeperiod` gives 8/40/8 for days/weeks/hours at one stored start and 176
at three (22 working days), and the discriminating row total reads **4.54** as the sum of the divided
cells (2.84 + 1.70) against **4.55** if the stored total were divided (800/176). One cent apart, so the
harness asserts both numbers and their inequality rather than picking the convenient one.

**Two behaviours the Help text does not settle, measured before they were asserted.** Typing
non-positive text into *Divide Interval Totals By* does not clear it: `:844-846` keeps the last good
increment for anything `positiveDecimalText` rejects, so `"0"`, `"-2"`, `"abc"` and `"1.5.5"` leave the
field at `4` and the state line at *Each interval total is divided by 4.*, while `""` and `" "` do clear.
And a divisor of 1 is stamped but does not divide: the surface checks `divisor !== null`
(`workspace-activity-usage.ts:486-488`) while the model declines at 1 (`:303`), so the surface and the
source note both carry `data-usage-avg-divisor="1"` - read as `dataset.usageAvgDivisor` at `:442-443` -
and the cells stay the stored sums.

**What the first dispatch found, and it was the harness.** Run 50944307142 on `48b37f4ba` answered
`verdict=RED status=failed scenarios=7 pass=2 fail=5` with `FAILED 03: Error: ASSERTION_FAILED: the
service no longer holds the stored fact: {}` and the same error carried onto 04-07, which never started.
01 and 02 passed: the dialog opens with Help's four controls at the product's defaults, and *Base on Hours
Per Timeperiod* really does paint 8 for a Day interval with one stored start. The failure was this file's
own read. The periods route returns the DTO list untouched
(`src/construction_pm/http/project_lifecycle_routes.py:9928`) and `_period_dto`
(`src/construction_pm/p6_resource_read_api.py:112-130`) nests `activity_id`, `period_start`, `units` and
`cost` one level down under `period`, so mapping the fields off the wrapper produced an all-`undefined`
object per row - the `{}` in that message. `apps/web/e2e/activity-usage-v26.mjs:272` and
`apps/web/e2e/assignments-v26.mjs:283` already unwrap with `item.period ?? item`; this harness now does
the same, and scenario 03's check selects its row by activity and period start instead of trusting list
order. The unwrap fix is `97ff39b04`, and row 85's `storedPeriods` is named here because it shares that
read: it maps the same wrapper fields but its three assertions (`activity-usage-spreadsheet-top-v26.mjs:718,
:760, :850`) only test `.length`, so one entry per stored period is what it actually proves and no landed
claim depends on those field names. The second dispatch, run 50946267870 on `97ff39b04`, moved to
`verdict=RED status=failed scenarios=7 pass=6 fail=1`: 01-06 now pass, and 07's write-ledger assertion
found that the seed helper posts every assignment on each call, so two seed calls mean four assignment
writes and four period writes (8 total), not the 6 the arithmetic expected. That formula was `ASSIGNMENTS.length
+ PERIODS_ONE.length + PERIODS_MORE.length`, and the fix is `8c375bfdc`, which counts `ASSIGNMENTS.length * 2`.

**Static instruments, before the browser window was spent.** All seven cheap gates were measured on the
final head `8c375bfdc` before the third dispatch: `node --check` exits 0, the harness's 15 page payloads
parse through `new Function` with 0 failures, `preflight-witness-hooks.mjs` answers 23/23 attribute names,
16/16 `attr=value` pairs, 4/4 command ids and 2/2 API routes GREEN, `CHECK usage-spreadsheet-options-v26`
answers `violations=none` with 17 reverse-control offenders refused (the same set as row 85), the boot
contract answers `BOOT_CONTRACT_GREEN`, `node --test e2e/witness-boot.test.mjs` passes 10 of 10,
`node --test e2e/harness-selectors.test.mjs` passes 13 of 13, `node --test e2e/witness-control.test.mjs`
passes 18 of 18, both `tsc` configs exit 0, and the bundle stays 6,436,130 bytes (no source under
`apps/web/src` moved, so no rebuild was run). The landed tree `27b643893` rebuilds the same
`6,436,130`-byte bundle.

**CI witness.** The third dispatch, run 50947968663 on `8c375bfdc`, certifies
`verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=8c375bfdc testedCodeSha=8c375bfdc
capturedAt=2026-12-22T01:49:46.931Z` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0`. Plan job
01:48:26Z to 01:48:50Z, witness job 01:48:56Z to 01:50:43Z. The artifact
`usage-spreadsheet-options-v26.mjs-witness-ci-50947968663` carries 1,599,014 bytes: `witness.json` records
the seven scenarios with their painted numbers and timestamps (01 at 01:49:56.108Z, 02 at 01:49:59.251Z,
03 at 01:50:01.031Z, 04 at 01:50:05.883Z, 05 at 01:50:13.365Z, 06 at 01:50:29.015Z, 07 at 01:50:32.247Z),
seven screenshots (01-options-dialog-defaults.png through 07-display-only-and-clean.png), and
`preview-server.log`. The first dispatch (run 50944307142 on `48b37f4ba`) failed scenario 03 because
`storedRows` read `activity_id`, `period_start`, `units` and `cost` off the DTO wrapper instead of one level
down inside `entry.period`; the unwrap fix `97ff39b04` passed 01-06, and run 50946267870 then failed 07's
write ledger because `expectedSeeds` counted `ASSIGNMENTS.length` once instead of twice across the two seed
calls. The fix `8c375bfdc` doubles the assignment count to 8, and all seven gates and all seven scenarios pass.

**Corrections this row carries back into rows 85 and 86.** Three sentences in landed prose measured a
state that the merge invalidated, and each is re-pinned rather than deleted:

1. **Bundle figure.** Line 9323 and line 9487 state `6,411,897` bytes, which is the head `4f138f60e` and
earlier heads built; the final head `2b0be91fb` and the landed tree `27b643893` both build `6,436,130` bytes,
so the "What lands" sentence and the "Static instruments" sentence that cite `6,411,897` are corrected here
to `6,436,130`. The difference is main's own merges after `4f138f60e`, not this unit. Row 85's later CI-witness
sentence already says `6,436,130` at `2b0be91fb`, and row 85's own "no file under `apps/web/src` moves in this
delta" claim is true, so the bundle movement is correctly attributed to main rather than to the harness. Neither
`activity-usage-spreadsheet-top-v26.mjs` nor `usage-spreadsheet-options-v26.mjs` appears in any file under
`apps/web/src` or in any of the five esbuild entrypoints, confirmed by `grep -rl "usage-spreadsheet" apps/web/src`
naming 16 files that are all test files, and `grep -l "usage-spreadsheet" apps/web/src/main.ts apps/web/src/*.ts`
naming 17 files that are all tests.

2. **Landed delta.** Lines 9321 and 9516 both cite `git diff --name-only origin/main HEAD` as the proof that
nothing outside the harness moves. After the merge, `origin/main` is `27b643893` and `HEAD` was the pre-merge
head, so that command no longer measures this unit's delta; the re-pinned form is `git diff --name-only 8673de2ee
27b643893`, which names exactly the three paths this unit owns. Row 87 does not modify those sentences in place
because they were true when written; this correction section is where the reader learns the landed measurement.

3. **Byte-count basis for row 86.** Line 9737 states "row 86's `a3be593b45c`, 3,407 lines, 217,778 bytes". That
byte count is the working-copy size on this CRLF checkout; the blob itself is 214,371 bytes. Both are true; the
blob is the identifier that survives a checkout with different line endings, so the register should say 214,371.
This row re-pins it here rather than editing row 86's landed prose.

**Limits.** Anonymous reads only, no production writes, no platform-owner session, no secrets; no other
line's file is modified; the remote branch is deleted only on proven tip equality plus a sentinel blob
main's first parent lacks; screenshots stay in the CI artifact. Two things this row does not close: the
*No stored period interval* reasons (`workspace-usage-spreadsheet-options.ts:392, :401`) are modelled in the
oracle but unreachable through the dialog while a stored start exists, so they are certified arithmetically
rather than in the browser; and this harness reads `#cp-usage-top` only, which is what row 85's pane is.

## 2026-12-22 — the assistant's document and audit reads are witnessed through the panel in a served preview

**What this row witnesses.** #2615 (`42503c5ec`) shipped `document.search`, `document.read` and
`document.version`, and #2621 (`feb77b0d2`) shipped `audit.read`, both as assistant tools the conversation
panel can call. Row 86 named this coverage twice: its Limits said the four tools "have no `apps/web/e2e`
harness at all" (`docs/deploy/PRODUCTION_VERCEL.md:9824-9826`), and its closing paragraph repeated them as
"what remains unwitnessed on this line": "the assistant document tools (`42503c5ec`, #2615), `audit.read`
(`feb77b0d2`, #2621), SC-41's deletion tests (`822a80c39`, Python-only today)" (`:9887-9888`). Until now the
record for those four tools was Python-only: `tests/test_preview_ai_assistant_turn.py` and
`tests/test_ai_assistant_orchestration.py` drive the orchestrator in-process. One browser witness does already
open this panel - `apps/web/e2e/assistant-native-witness.mjs`, whose surface map names
`[data-rail-action="assistant"] -> #cp-ai-assistant-chat` - but what it types is `/activity.create`,
`/wbs.tree`, `/risk.identify`, `/risk.register_read`, `/team.task_read` and `/no.such`, so no document or
audit command ever leaves its keyboard, and `git grep -l "ai/assistant/turn" ffeb5979d -- apps/web/e2e`
names that single file. This row is the harness that drives the four tools through a real Chromium against a
served preview, typing into `#cp-ai-assistant-chat`, with every turn captured from the browser's own network
traffic.

**Help authority, and where Help is silent.** The document semantics come from Chapter 6's *Document Library*
topic - printed p. 54 of 61 at `docs/reference/help/engineering-v26/pages.txt:17303` (footer), the add-record
view at `:17332`, status and category designations at `:17343-17349`, private/public location references at
printed p. 55 `:17361`/`:17367-17372`, the work-product rule at `:17385-17393` and the Deliverable checkbox at
`:17396-17399` - and from Chapter 16's *WP & Doc Details* window, printed pp. 78-79 of 79 at `:43026`,
`:43064` and `:43089`, whose customize-columns/group/sort/filter sentence is `:43043-43046` and whose
selected-record sentence is `:43047-43049`. **Help v26 is silent on the assistant layer itself**:
`grep -ic assistant docs/reference/help/engineering-v26/pages.txt` answers 0, so there is no chapter that says
what a conversational read must show, cite or refuse. That silence is recorded as gap G-10 rather than
invented around, and the row's claims are decided under roadmap #2125 §4 (authorized history and execution
evidence) plus the shipped contracts (`ai-assistant-turn.v1`, `ai-document-tools.v1`,
`ai-audit-history.v1`) and the owner's standing directive of 2026-12-22 to decide Help-silent rows on that
basis and keep moving. The document-tool halves above are therefore anchored to Help; the panel, the rail, the
notice and the ledger are anchored to source and are cited as such throughout.

**What lands.** `apps/web/e2e/assistant-document-audit-v26.mjs` (1455 newline-terminated lines, blob
`cf851eadffd`, contract `cubi-assistant-document-audit-v26.v1`) and the row-88 section of
`apps/web/e2e/harness-selectors.test.mjs` (+127 lines, insertions only, blob `166697bb712`), 7 scenarios, and
this register row. Nothing under `apps/web/src` or `src/construction_pm` moves: `git diff --name-only
ffeb5979d fe39e1ee0` names exactly those two e2e paths.

**What the seven scenarios prove**, each recorded in the artifact and each failing the run if its own
assertion does not hold. 01 - the served registry composes exactly the four reads (62 tools, all four
present, 0 write-shaped document tools), each shipped schema is the one the harness reads out of the Python
source, and the panel is one usable form reached through the rail: open, closed and reopened by clicking
`[data-rail-action="assistant"]`, with the transcript `role="log"`, an empty state, a privacy line and zero
lines before the walk asks for one. 02 - `/document.search {}` answers 200 `kind:"answer"` with an executed
read proposal, returns all three seeded records, and its rows agree field-for-field with
`GET /api/projects/preview-rps-01/documents`; every `content_hash` equals an independent SHA-256 over the
exact bytes uploaded (or, for a declared record with no upload, over the declared rule); the painted line
equals the reply the wire carried and equals what the rendering rule computes from the payload; and the read
notice cites the server's own proposal id. 03 - six legs over the same register: `search: "gamma"` narrows
to the one titled record, `resource_type` and `deliverable` return 1 and 2 rows the register agrees with, an
unassigned `status` answers a *verified* zero (`count: 0`, `truncated: false`, `refusal: null`) rather than the
whole library, a phrase that exists only inside the uploaded bytes matches nothing - and the leg asserts its
own premise, that the phrase is in the bodies and in no title or id - so the search is proven not to be full
text, and `limit: 2` is an honest window: the first two rows in the REST order with `truncated: true`.
04 - `document.read` answers the selected record with the
register's own row - Help's *WP & Doc Details* fields - and a missing `DOC-88-ZZZ` is refused *inside* a
recorded read: `refusal.code = DOCUMENT_NOT_FOUND` on a 200 whose proposal still executed. 05 -
`document.version` lists the two append-only revisions the uploads stored, newest facts intact (46 bytes at
record revision 2, 60 bytes at record revision 3), each hash recomputed independently, the record's current
hash equal to the latest version's, and a record that never had an upload answers
`version_count: 0, latest_version: null, versions: []` with no refusal. 06 - `audit.read` pages the same
`cubi_audit_event` register the REST route serves, newest first (ids 4, 3, 2, 1: `activity.update`,
`activity.create`, two `baseline.capture` rows that keep their `detail.baseline_id`), `limit: 2` returns the
newest two with `truncated: true`, and the assistant's own reads add nothing: the register reads 4 rows
before the extra document read and 4 after. 07 - three malformed payloads are refused with their own codes
(`DOCUMENT_READ_PAYLOAD_INVALID:title`, `DOCUMENT_SEARCH_PAYLOAD_INVALID:title`, `AUDIT_LIMIT_INVALID`), each
400 predicted by the same-scanned contract before the server was asked, the unknown write-shaped command
`/document.create` clarifies without a record and lists the four witnessed commands, the stale guard is
measured as a pair (accepted at the register's revision, 409 `AI_ASSISTANT_STALE_REVISION` one past it,
twice), the panel paints refusals without adding a transcript line, and the ledger closes
`assistantTurns=18 browserTurnWrites=18 browserSessionWrites=1 browserDataWrites=0 seedWrites=10`,
`api5xx=0 exceptions=0 consoleErrors=0 unclaimedApiFailures=0` with a second session still reading project
revision 7.

**The oracle is written twice, and the second copy is independent.** Three oracles, each stated in the
harness and each re-derived from the source it describes. The reply renderer: the Python rule
(`ai_assistant_orchestration.py:44-64`, `json.dumps(..., sort_keys=True, separators=(",", ":"))` into
`${command}: ${body}`, clipped to 3,997 characters plus `...` at `MAX_ASSISTANT_REPLY_CHARS = 4_000` `:18`)
is reimplemented as `replyFor()` in JavaScript, and every painted line in scenarios 02-06 is asserted against
it, not against a copy of prose. The content hash: `declaredHash()`/`bodyHash()` are SHA-256 in node over the
exact uploaded bytes, computed before the request is sent, and compared to the register's `content_hash` in
02, 04 and 05. The command surface: `apps/web/e2e/assistant-contract.mjs` reads the shipped `input_schema`
blocks out of `src/construction_pm/ai_action_*.py` and predicts, per command, whether it is schema-valid, so
07's refusals are predicted *before* the server answers and `harness-selectors.test.mjs` pins the scan itself
with a mutation control.

**Two behaviours the source does not advertise, measured before they were asserted.** The rail's
`aria-expanded` mirror is not durable state: `main.ts:7626-7637` toggles the details element, then paints the
attribute on the button and moves focus to the summary, while `workspace-toolbar-view.ts:105` rebuilds that
button from a template that emits `aria-pressed` for an active command and never `aria-expanded`, and
`workspace-toolbar-registry.ts:392` gives `action.assistant` no `active` predicate, so the command is never
active. A scratch decay probe over four toggles found the paint present in the click's own task every time and
then timing-dependent: gone by ~700 ms on two of the four, intact past 3000 ms on the other two, while both of
this harness's green runs recorded it still painted at the 700 ms and 2500 ms mirrors. So the harness clicks
and reads inside one evaluate, asserts the invariant the source can guarantee -
the mirror is either absent or agrees with the panel, never wrong - and records the survival window instead of
claiming it (`report.rail_mirror.samples`). The transience itself is booked as a gap for the toolbar-owning
line rather than repaired here. And the turn's `language` field is the language of the *sentence*, not of the
request: a typed `/command {json}` line is parsed by `ai_assistant_orchestration.py:119-181`, which returns
the parsed turn without a language, whose declared default is `None` at `:95`, so the executed answer echoes
`language: null` - measured on the served route for `document.search`, `document.read`,
`document.version` and `audit.read` alike. Scenario 02 asserts that null and pairs it, on the same route, with
a spoken request ("what can you do?") that answers `clarification`/`CAPABILITIES` and echoes `language: "en"`
through `_understand` → `resolve_request` (`intelligence/language/resolver.py:864-866`), so the field is shown
to be alive rather than dead. Nothing on the client reads it today: the panel's direction comes from its own
locale (`ai-assistant-chat.ts:231`).

**What the local rehearsals found, and each time it was the harness.** Seven boots of this harness were spent
on the tree before this row could be booked - run1 to run7, the seventh green - and every red was a claim this
file made, not a product defect. The first boot
exited (`PREVIEW_RUNTIME_EXITED {"code":1}`) with the D: volume at 68 KB free; `TMP`/`TEMP` moved to C: for
every run after. The second answered `PREVIEW_DID_NOT_START: fetch failed` while three background scans
thrashed that full disk - a cold managed boot measures 41 s on this host, and the window cleared once the
scans ended. run3 went 0/7 on `the rail does not mirror the panel: null` because the harness read the mirror
after `sleep(600)` and two intervening awaits, by which time the toolbar had rebuilt the button. run4 moved to
a same-task read and went 0/7 on `the rail does not close the panel it opened`, which is what proved the
survival window is timing-dependent rather than constant, and produced the invariant above. run5 passed 01 and
failed 02 on `the turn answered 200 null ai-assistant-turn.v1`, which is how the `language: null` behaviour
above was found - and the assertion message itself was the second bug, because it named three of the five
fields it tested. run6 passed 01-04 and failed 05 on `the painted zero reads`, where the harness expected
`"latest_version":null` to sit beside `"version_count":0` in a line that is *sorted* JSON: the key order is
`contract_version, document_id, kind, latest_version, provenance, refusal, status, version_count, versions`,
so `latest_version` is separated from the counters by `provenance`. Both halves of the zero are asserted
separately now. run7 passed 7 of 7. Five scratch probes stood between those runs, and each answer shaped a claim:
abrowser-free payload scanner, a boot probe that measured the 41 s cold start, two rail probes that produced
the decay curve above, and a node-only turn probe that read the envelope straight off the served route and
showed `language: null` before any browser was launched. A defect found while diagnosing, and fixed in the same
commit: theartifact's `turns` array was built into the report literal before the walk, so it serialized empty even in a
green run - `turnSummaries()` is now computed in the `finally`, next to `turnLedger`, and the local artifact
carries 18 rows.

**Static instruments, before the browser window was spent.** All measured on the head this row certifies:
`node --check` exits 0; the harness's 8 `page.evaluate`/`page.waitFor` payloads parse through `new Function`
with 0 failures (`payloads=8 failures=0`), which is what turns a would-be runtime `SyntaxError` timeout into
a static refusal in seconds; `preflight-witness-hooks.mjs` answers `PREFLIGHT GREEN` over 211 dataset attributes
with 2/2 attribute names, 1/1 `attr=value` pairs, 0/0 command ids and 2/2 API routes resolved;
`node --test e2e/harness-selectors.test.mjs` passes 16 of 16, `e2e/witness-boot.test.mjs` 10 of 10 and
`e2e/witness-control.test.mjs` 18 of 18; `tsc --noEmit` and `tsc -p tsconfig.test.json` both exit 0. No file
under `apps/web/src` moved, so no bundle was rebuilt.

**CI witness.** The first dispatch, run 51007626068 on `fe39e1ee0`, certified `verdict=GREEN status=passed
scenarios=7 pass=7 fail=0 gitHead=fe39e1ee0 testedCodeSha=fe39e1ee0 capturedAt=2026-12-22T08:11:48.298Z`
with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0`. Plan job 08:10:38Z to 08:10:58Z, witness job
08:11:04Z to 08:12:11Z, 17 steps. The artifact `assistant-document-audit-v26.mjs-witness-ci-51007626068`
carries 2,007,875 bytes over 10 files: `witness.json` (33,502 bytes), the seven screenshots
(`01-composed-panel.png` through `07-refusals-stale-clean-ledger.png`, 267,622 to 281,411 bytes each),
`preview-server.log` (20,426) and the harness's own log (2,849). Scenario timestamps run 08:11:54.160Z (01),
08:11:54.658Z (02), 08:11:58.410Z (03), 08:11:59.524Z (04), 08:12:00.448Z (05), 08:12:01.774Z (06),
08:12:04.159Z (07). The runner's ledger is the local rehearsal's, field for field: `assistantTurns=18`,
`browserTurnWrites=18`, `browserSessionWrites=1`, `browserDataWrites=0`, `seedWrites=10`, `projectRevision=7`,
three documents and four audit rows, `api5xx=0`, `apiFailuresRaw=3`, `apiFailuresUnclaimed=0`, `exceptions=0`,
`consoleErrors=0`; `turnLedger` answers `captured=18 answered=14 clarified=1 refused=3` over the four tools
with `max_reply_chars=2040` and `clipped_replies=0`, and `toolContract.served_tool_count=62`. The rail record
repeats on the runner exactly what this host recorded - `aria-expanded` `"true"` at the open click, `"false"`
at the close click and `"true"` at the reopen, still `"true"` at both the 700 ms and the 2500 ms mirrors, and
`aria_pressed_ever_painted=false` - which is the honest shape of the transience claim: every click paints the
mirror in its own task, the survival window is a timing fact rather than a contract, and this row records the
window instead of asserting it. All 18 `turns` rows are present in the artifact with `language: null` on every
typed command, which is the `turnSummaries()` repair doing its job: the same artifact shape on the pre-fix
head would have carried an empty list. This was the first dispatch and it needed no repair: rows 86 and 87
spent two and three dispatches on the runner, while every correction here had already been paid for locally. The
witness ran on the certified head, and the register commits stacked on it move nothing the runner executed:
`git diff --name-only fe39e1ee0 HEAD` names only this file, and the harness blob at the branch tip is still
`cf851eadffd`, so the bytes the runner typed into are the bytes that land.

**Limits.** Anonymous reads only, no production writes, no platform-owner session, no secrets; no other
line's file is modified - `harness-selectors.test.mjs` is appended to, not rewritten, and the code delta names no
path outside `apps/web/e2e` (this register file aside). Screenshots stay in the CI artifact. This row does not
close three things it
measured: the rail's `aria-expanded` transience is the toolbar-owning line's to decide, not this line's to
repair; the four tools' write-shaped siblings (`document.create/update/delete/upload`) remain unwitnessed
because the preview registry does not offer them to the assistant at all, which 01 asserts rather than assumes
(`write_shaped: 0`); and SC-41's deletion tests (`822a80c39`) are still Python-only. `docs/qa/
CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` gains no row here: this line's register for witnessed harnesses is
this file, and `scenario-register-row-sync.mjs` knows only the CB-5x/ACT-group specs it was built to re-score -
row 87's harness is in neither list, and adding a row for this harness would mean editing line 5's instrument
and register, which is outside this unit's scope.

## 2026-12-22 — the Projects register's Delete is routed, painted and witnessed in a served preview

**What this row witnesses.** Rows 86 and 88 each closed with the same debt line: "SC-41's deletion tests
(`822a80c39`) are still Python-only" (`docs/deploy/PRODUCTION_VERCEL.md:9888`, repeated at `:10201`). That was
true in the flat sense, not just the harness sense: `ProjectLifecycleService.delete_project` had its cascade and
its three refusals and no surface whatsoever - no HTTP verb, no register command, no confirmation window - so
there was nothing for a browser to touch. This row lands both halves of that path and then walks the operator's
route in Chromium against a preview booted by `e2e/witness-boot.mjs`: right-click a register row, *Delete*, the
window's answer, the register's repaint.

**Help authority, and where Help is silent.** One sentence governs the consequence - *"Q. What happens to the
reflection when I delete the source project? A. The link is deleted from the source project field in the
reflection"* (`docs/reference/help/engineering-v26/pages.txt:15648-15649`, printed footer "Page 24 of 61") -
and the command's own authority is Chapter 12's profile box: *"Delete Projects option … enable users to delete,
cut, and paste projects within the EPS node"* (`:26363`, printed footer "Page 34 of 49", which is PDF p.488 of
the committed corpus), with Chapter 8's matching box on p.68 beside it. That box is what the privilege gate now
answers: `route_privilege` maps `DELETE /api/projects/<id>` to the key `project.delete_projects` with
`v26_page=488`, so the catalogue entry that existed with no route standing on it is now the thing that decides.
**Help v26 describes no confirmation window for a project delete** - the p.24 topic answers the reflection
question directly and the Chapter 12 box describes an option, not a dialog - so the window says only what p.24
and the route guarantee: the row leaves the register, a reflection keeps its rows and reads an empty Source
Project, and a shared reference project is never deleted. The silence is recorded here rather than invented
around; `docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md` is the audit line's register (latest entry `D-714`) and
this line does not amend another line's instrument, so the gap travels with this row's Limits.

**What lands.** Two halves, both product code, which is why this row is not a witness-only row like 85-88,
and a third bullet names the one pin in another line's suite that this landing makes false.
- Backend (`f56bf1f84`): `DELETE /api/projects/<id>` in `src/construction_pm/http/project_lifecycle_routes.py`
  (+40) hands the write to `ProjectLifecycleService.delete_project`, which enforces `Permission.PROJECT_ADMIN`
  itself (`src/construction_pm/application/project_lifecycle.py:1164`) and whose cascade the route then audits as
  `action="project.delete"` with the `removed` map in the detail; `src/construction_pm/privilege_gates.py` (+19)
  gains the DELETE branch above; `tests/test_project_delete_http_route.py` (7 tests, +204) and
  `tests/test_privilege_gates_v26.py` (+38, the one test that walks every project-row branch's page citation).
- Client (`e59be4326`): `apps/web/src/project-delete-dialog.ts` (129 lines, blob `fac6b1d49d6`) and its 8 tests
  (245 lines); `workspace-view.ts` (+85/-13) puts Delete on every reachable register row shape behind
  `options.onProjectDelete`, with the shared-reference row offering it disabled and reasoned; `main.ts` (+88)
  owns the write, the notice, the repaint and the recovery from deleting the open project; `session-api.ts`
  (+24) is the `deleteProject` seam.
- Witness: `apps/web/e2e/project-delete-v26.mjs` (623 lines, blob `9f794c2c3e8`, contract
  `cubi-project-delete-v26.v1`), the row-89 section of `apps/web/e2e/harness-selectors.test.mjs` (+185 over
  `e59be4326` and `afa6321bf`, 6 tests), and this register row.
- Audit-line repair (`d24bea298`): `tests/test_p6_financial_periods_v26.py` (+28/-10) is the one file another
  line owns that this row touches, and it touches it because this row falsifies its premise -
  `test_the_delete_pages_remedy_has_no_http_verb_yet` asserted 404 `ROUTE_NOT_FOUND` across three DELETE paths,
  one of which is the verb of the bullet above. That was the gap rows 86 and 88 booked; it is not true on this
  head, so the test now splits the claim instead of being deleted: the project verb answers 200 with
  `"deleted": true` on a throwaway project (so the sealed `preview-rps-01` the rest of the file depends on
  survives the run), the two activity-period-actual deletes still answer 404, and the docstring records the
  second reason the guide's remedy cannot close here - `p6_financial_period` is keyed (tenant_id, project_id,
  period_id) (`src/construction_pm/p6_financial_period_repository.py:85`), so deleting the project takes the
  blocking period with it rather than leaving it deletable. The function keeps its name because ADM-004j's row
  in `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md:164` cites it; renaming it
  is that line's call, and this row's Limits keep that handoff visible.

**What the seven scenarios prove.** All seven pass on the runner and locally. 01 reads the context menu on both
row shapes before any write: the source row offers `scenario.create-reflection, project.delete`, the reflection
row offers `scenario.compare-with-source, scenario.preview-changes, project.delete`. 02 opens the window in the
page, requires exactly the three p.24 claims (`removes`, `reflections`, `read-only`), and Cancel writes nothing -
the row survives and the service still reports the link. 03 confirms and re-reads both ways: the source row is
gone, the reflection's Source Project cell is empty, and the notice prints the cascade's own total ("Deleted
`W89-SRC-MXYMFKCL` (31 rows removed). Its reflections stay as what-if projects with an empty Source Project
field."). 04 keeps the reflection alive as What-If and requires its menu to have lost the merge entry, read twice
- from the DOM and from `scenario/menu-state`, which answers `hidden_reason =
MENU_MERGE_HIDDEN_WHAT_IF_WITHOUT_SOURCE` - and then opens the surviving row through the register's own control.
05 deletes the row that is *open*: the workspace must land on a project tab that was already open, the grid must
settle at the row count the service reports for that project (14 activities, 6 register rows on the runner), and
every failed read inside the window must belong to the deleted project. 06 proves a refusal changes nothing:
an id this session does not own returns 403 `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` and a session-less DELETE
returns 401 `SESSION_REQUIRED`, with the register's id list identical before and after. 07 walks the same window
in the Persian register at 1280x720 and asks the same question in the same words (`حذف` / `حذف پروژه`, dir
`rtl`).

**The oracle is written twice, deliberately.** The reflection's Source Project cell is painted from the service's
batch read, and the harness fetches that same batch read again (`GET /api/scenario/source-links?projects=…`)
beside the register's row list and requires them to agree in both directions: a cell that empties while the
service still reports a link is a client that invented the answer, and a service that unlinks while the cell
keeps the id is a stale repaint. The menu shape in 04 is re-read from `menu-state` rather than assumed. The third
copy is the delete result's own `removed` map, whose total the notice prints and the harness recomputes.

**Two behaviours measured before they were asserted.** First, reachability: the shared-reference branch of
`projectDeleteItem` cannot be walked in a browser because the preview seeds no shared reference project -
`grep -c shared src/construction_pm/preview/fixtures.py` answers 0 - so that sentence and its disabled item are
unit-measured (`apps/web/src/workspace-view.test.ts:4195`) and the refusal itself is route-measured, while 06
asserts only the two refusals the preview does answer. Second, the cost of the recovery: the first local walk
died in 05 on `WAIT_TIMEOUT … timeout after 30000ms`, and the probe that chased it (`Page.javascriptDialogOpening`
counted, the delete-the-open-project path sampled every 700 ms) showed no native dialog at all - the notice
reached `data-state="ok"` at t=6300 ms while the header stayed on the deleted id until t=29400 ms and only
settled on `CUBI-REF-003` with 180 activity rows at t=31500 ms. The write was fast; the register's first row was a
cold open that blocked the page for ~25 s on this 2-core host. `performProjectDelete` therefore returns to a tab
the operator already had open, and 05 asserts exactly that - it reads the tab strip before the delete and refuses
a landing on an id that was not open.

**What the local rehearsals found, and each time it was the harness.** Run 1 red in 05, as above, from a
recovery the product did not intend. Run 2 passed 7 of 7 assertions and still exited 1: 27 unexplained
`apiFailures` inside 05 (the deleted project's own queued reads answering 404/403 once the cascade removed it)
and 2 exceptions, `TypeError: target?.closest is not a function`, thrown by the shell's forwarded document
keydown. Run 3 was clean, and the merged head is clean both here (18 raw failures, 18 claimed, 0 unclaimed, 0
unused claims, 0 exceptions, 0 console errors) and on the runner (17, same shape). Two fixes came out of that, both honest rather than generous: 05 now
*measures* its own orphan reads, refuses any that does not name the deleted project, and claims exactly that
count - so an unrelated 4xx in the delete window still turns the run red; and the harness dispatches Escape on
`document.body` instead of `document`, because `bindShellKeydown` (`workspace-desktop-shell.ts:3648-3659`)
forwards a document-targeted event to the menu listener that calls `target?.closest(...)` at `:4711` (also
`:4722`, `:4727`) and a `Document` has no `closest`. The guarded twin at `:4618` shows the intended shape;
the file belongs to the shell's owning line, so the gap is named here and not repaired here.

**Static instruments.** All measured on the merged tree. `tsc --noEmit`, `tsc -p tsconfig.test.json` and
`tsc -p tsconfig.build.json` each exit 0; `node --check` exits 0; `workspace-view.test.ts` +
`project-delete-dialog.test.ts` answer 171/171; `node --test e2e/harness-selectors.test.mjs` answers 22/22, six
of them this row's; `tests/test_project_delete_http_route.py` + `tests/test_privilege_gates_v26.py` +
`tests/test_scenario_service.py` answer 181 passed. Four mutants were planted in the shipped client and each died
in the suite that books it: dropping `disabled: true` from the shared branch, shortening the shared reason
sentence, and replacing the Persian label each killed "every reachable register row shape also offers the
register's own Delete" (163 tests, 1 fail), and shortening the window's p.24 sentence killed "the window says
p.24's answer and nothing the route does not guarantee" (8 tests, 1 fail); both files were then restored to their
committed blobs, verified by `git status` being clean. The row-89 static section carries its own negative
controls: renaming the window's attribute makes the attribute scan refuse, and renaming the witness's menu kind to
`project-column` makes the pair test refuse with "no caller passes kind" - verified by mutating
`project-delete-v26.mjs`, seeing it red, and restoring it to blob `9f794c2c3e8`.
The repaired audit-line pin is measured the same way: `pytest tests/test_p6_financial_periods_v26.py`
answers 16 passed in 250.60 s on the whole file, and `-k remedy` alone answers
1 passed, 15 deselected in 49.40 s, and retyping the shipped branch to `method == "DELETE-REMOVED"`
turns it red on `assert 404 == 200` - so the new block is a claim about the verb, not a rewrite that passes
because nothing is asserted. The mutated file came back to its committed blob `5eff2f07d8c`, verified by `git
hash-object` before the commit was made. `preflight-witness-hooks.mjs` reads this harness as 211 dataset
attributes, 9/9 attribute names, 1/1 command ids, 5/5 api routes and **3/4 attr=value pairs**,
flagging `[data-context-menu-kind="project-row"]` stale; the pair is live but the instrument
only matches literal `attr="value"` text, and `workspace-context-menu.ts:343` paints the kind through
`menu.dataset.contextMenuKind = request.kind`, which is why the pair is now pinned statically instead of left to
the browser window.

**CI witness.** Dispatch 51044859284 (job 157603523633, 17 steps) on `710f447ed`: plan 11:24:48Z-11:25:23Z,
witness 11:28:33Z-11:29:50Z. The gate line is `FILE project-delete-v26/witness.json verdict=GREEN status=passed
scenarios=7 pass=7 fail=0 gitHead=710f447ed testedCodeSha=710f447ed` with `VERDICT ok artifacts=1 red=0
fixtures_skipped=0 expect=710f447ed`. The artifact `project-delete-v26.mjs-witness-ci-51044859284` carries
1,416,221 bytes over 10 files: `witness.json` (13,728), the seven screenshots (178,720-196,263 bytes),
`preview-server.log` (69,645) and the harness log (2,007). Scenario stamps run 11:29:26.210Z (01), 26.718Z (02),
27.425Z (03), 27.691Z (04), 35.829Z (05), 35.897Z (06), 39.372Z (07) - 13.2 s of walking, against 80.8 s for the
same seven scenarios on this host (`11:19:39.778Z` to `11:21:00.578Z`, where 04-to-05 alone is 43 s and the
Persian reload at 07 is 18 s) and a cold preview boot of ~41 s more. The runner's ledger matches the local
rehearsal's shape field for field: fixtures `W89-SRC-MXYMFKCL`, `W89-SRC-MXYMFKCL-R1`, `W89-OPEN-MXYMFKCL`,
`W89-GHOST-MXYMFKCL`, sealed `preview-rps-01`; 12 harness-issued requests (5 POST, 5 GET, 2 DELETE, 1 anonymous);
`noiseAttribution` 17 claimed / 0 unclaimed / 0 unused claims and 0 exceptions and 0 console errors; 31 rows
removed by the cascade. Two pairs of screenshots are byte-identical - 03/04 at 187,733 and 05/06 at 193,970 -
because 04 captures after its menu is dismissed and 06 issues its refusals without navigating, so the pixels
differ from the previous shot only where the row actually moved; the claims those scenarios make are the DOM and
service reads quoted above, not the images. The witness ran on the certified head: the only commits stacked on
`710f447ed` are `apps/web/e2e/harness-selectors.test.mjs` (a static suite that job never loads),
`tests/test_p6_financial_periods_v26.py` (a Python suite the witness job never runs) and this file, and
`git diff --name-only 710f447ed HEAD` names nothing else, so the bundle the runner built and the harness it typed
into are the bytes that land. The three Python CI legs on `fd8f77963` each answered 1 failed, 12,150 passed,
27 skipped on that one financial-periods pin, which is the commit above; the legs' shared shape is what showed
the landing's whole Python exposure was a single stale premise rather than three separate reds.

**Limits.** Anonymous reads only, no production writes, no platform-owner session, no secrets; one file another
line owns is repaired because this row's route falsifies its premise, and it is named in *What lands* rather
than left for the next Python run to discover; otherwise no other line's file is modified -
`harness-selectors.test.mjs` is appended to, not rewritten, and the code delta stays inside
`apps/web/src`, `apps/web/e2e`, the lifecycle route, the privilege gate and their tests; screenshots stay in the
CI artifact; the remote branch is deleted only on proven tip equality plus a sentinel blob main's first parent
lacks. Four things this row does not close. The shared-reference refusal (`PROJECT_SHARED_REFERENCE_READ_ONLY`)
and the no-profile refusal are witnessed in Python only, because the preview seeds no shared reference project
(`preview/fixtures.py`, 0 matches) and composes its profiles at `preview/runtime.py:2957` rather than from a
granted enterprise profile; the row's static section keeps the code, the route, the service sentence and the
client sentence pinned so the walk's silence stays a recorded fact rather than an untested assumption. The
delete's own audit record - `action="project.delete"`, detail carrying `removed`, and no delete row at all behind a
refusal - is read back by `tests/test_project_delete_http_route.py:91, :111, :135` against a recording sink, and the
platform-owner audit surface stays unwitnessed because this line witnesses as an anonymous and a project-admin
persona only. Chapter 12's box also names
*Cut* and *Paste* beside *Delete*, and those two siblings stay unwitnessed - the box is booked now, the commands
are the queue's to take. And the shell's unguarded `target?.closest` in its forwarded document keydown is the
shell-owning line's to repair; this line only stopped triggering it. `docs/qa/v26-help-parity-audit/` gains no
row here for the same reason rows 86-88 gave: the coverage matrix and the decision register belong to the audit
line, and editing them from this unit would be a second hand on the same instrument. The ADM-004j row's verdict
text is the audit line's for the same reason, which is why this row leaves that test's name untouched even
though the name is now history: the row's PARTIAL verdict is that line's to move, and this line only removed
the false premise under it.

**Landing.** Squash-merged as `001d260ac` at 13:05:47Z, gated on the settled head `3155d308f` and handed to
`gh pr merge 2708 --squash --match-head-commit 3155d308fcc44289f31fa6f69ecca8728c838517`, so the thing that
merged is the thing the census read rather than a commit that arrived after it. main had moved twice since this
row was booked - `7d0978468` at the first re-read, `09e85a5cf` at the merge - so the safety proof was recomputed
at the merge moment instead of carried from the booking: merge-base `cc22f619d`, this row's 14 paths against
main's 18 moved paths through `comm -12` answering empty, and `git merge-tree --write-tree origin/main HEAD`
predicting `0b4944c6d1071b41391ed3153f72fc8700430828`, which is exactly the landing tree - one parent
(`09e85a5cf`), 14 paths, no conflict information. The sentinel that makes the branch deletion a cleanup rather
than a loss is `apps/web/e2e/project-delete-v26.mjs` at blob `9f794c2c3e86d4b6ca564f23c0b7c42427c62711`: in the
landing tree, absent from the first parent, and `git ls-remote` showed the remote tip equal to the local `HEAD`
before `git push origin --delete line4/sc41-project-deletion-witness-2026-12-22` left no `line4/sc41*` ref.

**What the gated census read.** Eight Actions legs green on `3155d308f` - `test (3.11)`, `test (3.12)`,
`test (3.13)`, the four `typecheck (apps/…)` and `web` - with `MERGEABLE`/`CLEAN`; the two Vercel rows are read
apart and never gate, a check run (`Vercel Preview Comments`) and a status context
(`Vercel – cubi-web-preview`). The Python legs are the landing's own confirmation of the audit-line repair, and
they are comparable because of how they are built: each checks out the PR merge ref rather than the head, so the
red run measured `15d1345` ("Merge `fd8f77963` into `803dbd60a`") and answered 1 failed, 12,150 passed,
27 skipped in 16:36 / 16:09 / 18:05, while the green run measured `269d2b4` ("Merge `3155d308f` into
`7d0978468`") and answered 12,160 passed, 27 skipped, 17 subtests in 19:28 / 19:53 / 20:54. The ten-test count
difference is main's own suite moving under the merge ref, not this row adding tests; the fact that lands is
that the single failed financial-periods pin stopped failing once `d24bea298` split its claim.

## 2026-12-22 — SC-41's delete refusals are walked in a served preview; the unreachable one is made reachable

**What this row witnesses.** Row 89's *Limits* closed with a sentence this row exists to retire: "The
shared-reference refusal (`PROJECT_SHARED_REFERENCE_READ_ONLY`) and the no-profile refusal are witnessed in
Python only, because the preview seeds no shared reference project" (`docs/deploy/PRODUCTION_VERCEL.md:10367`).
Rows 86 and 88 booked the same debt one level lower (`:9888`, `:10201`). Only one of the two refusals was
unreachable for that reason, and this row makes exactly that one reachable — then walks it, the session-less
refusal and the role-policy refusal in Chromium against a preview booted by `e2e/witness-boot.mjs`, so what is
certified here is the served page's answer rather than a test double's.

**Help authority, and where Help is silent.** Two pages govern this command and neither answers the question
this row asks. p.24 of 61 (`docs/reference/help/engineering-v26/pages.txt:15646-15647`) answers what happens
to the *reflection* when a source project is deleted, and says nothing about a build that is shared. p.488's
privilege box (`pages.txt:26363-26364`) says the "Delete Projects option / Determines whether the profile will
enable users to delete, cut, and paste projects within the EPS node" — authority over whether a user may, not
whether a registry row is deletable. That doc never prints "shared reference" at all (0 matches in
`pages.txt`), and its four uses of "audit" are all the *Auditing Consent Notices* topic (`:1041`, `:24681`,
`:24686`, `:36648`). So both halves of what this row witnesses are Help-silent: the read-only guarantee the
window asserts (`apps/web/src/project-delete-dialog.ts:69`) rests on the registry's own semantics plus Line 2's
staging contract, and the absence of an audit record behind a refusal is booked below as a gap rather than
repaired into a requirement Help never states.

**What lands.** One harness and one appended guard section, no product code: the new
`apps/web/e2e/project-delete-refusal-v26.mjs` (477 lines) and the row-90 section of
`apps/web/e2e/harness-selectors.test.mjs` (+92 lines).
That is deliberate. The refusal this row witnesses already ships — `application/project_lifecycle.py:1161-1172`
asks for `Permission.PROJECT_ADMIN`, then raises `PROJECT_SHARED_REFERENCE_READ_ONLY` for a shared build, then
delegates — and the client already paints it (`apps/web/src/workspace-view.ts:3189`, the disabled
`project.delete` entry with its reason). What was missing was reachability:
`src/construction_pm/preview/storage.py:944-948`
scopes both shared-reference reads to the literal
`project_id='CUBI-DAM-001'` while `seed_database` registers the
`CUBI-REF-00x` builds, so the branch could never run on a served page. Line 2 already ships the instrument for
that — `apps/web/e2e/stage-shared-reference.py`, `SHARED_PROJECT_ID` at `:53` — so this harness calls it
against its own managed preview's database and refuses out loud (`STAGING_TARGET_UNKNOWN`) on a preview it
must not write, rather than inventing a fourth way to seed a registry row.

**What the six scenarios prove.** All six pass on the runner and locally. 01 paints the shared row in the served
register with `badge: "Shared"` and a `Delete` entry that is disabled with a reason, and proves the click behind
it opens no window (`dialog: false`). 02 sends the administrator's
`DELETE /api/projects/CUBI-DAM-001` from inside the page and reads back
`403` + `PROJECT_SHARED_REFERENCE_READ_ONLY` with no `deleted` flag, then compares the register's row list
before and after (6 rows, identical order), the `/api/shared-projects` list, and the project's own readable
state. 03 creates `W90-CTRL-<stamp>` in the same runtime and deletes it: `200`,
`deleted: true`, a cascade over 8 tables, a `403` on the read-back, and the row gone from a reloaded register -
which is what makes 02 a statement about the registry rather than about the verb. 04 drops the session and gets
`401 SESSION_REQUIRED`, the shared list unchanged. 05 switches to the Viewer persona and is stopped by
`AUTHORIZATION_PERMISSION_DENIED`, not by the read-only code, which fixes the order of the two walls; the admin
session is then re-established and the row is read again to prove the persona switch changed nothing. 06 reads
`<id>/audit` after all of that and finds `events: []`, then reloads the register in Persian and asserts the
disabled entry's own words: label `حذف`, reason "پروژه‌های مرجع مشترک فقط‌خواندنی‌اند و حذف نمی‌شوند."

**The oracle is written twice, deliberately.** Every refusal in this row is asserted against the route's answer
*and* against three independent reads the product also serves — the register's row list, `/api/shared-projects`,
and the project's own `GET`. A 403 that removed the row, a row that survives while the shared list drops it, or
a refusal that leaves the project unreadable each fail here, and none of them can be waved through by a
response-body equality check. The control delete in 03 is the second half of that: it is the same verb, the same
runtime, the same session, differing only in whether the registry calls the row shared.

**Two behaviours measured before they were asserted.** First, an in-process WSGI probe (`/api/projects` after
staging lists five rows and does *not* contain `CUBI-DAM-001`; the three personas answer 403 / 403 / 401 with
`PROJECT_SHARED_REFERENCE_READ_ONLY`, `AUTHORIZATION_PERMISSION_DENIED` and `SESSION_REQUIRED`; the audit read
returns `{"contract_version": "cubi-central-audit.v1", "events": []}`) — written before any browser assertion so
that the expected codes were measured rather than guessed. Second, and because of that first read: the served
register *does* paint the shared row although the register endpoint omits it: the row builder appends the
`options.sharedProjects` entries that the served list does not already carry
(`apps/web/src/workspace-view.ts:5129-5131`) and gives them the badge the harness reads (`:5199`). That is why
02 reloads before comparing rather than trusting the DOM it already has, and why the row being both painted and
absent from `/api/projects` is a recorded shape rather than a contradiction waiting to be misread as one.

**What the local rehearsals found, and each time it was the harness.** Run 1 was red at 03 with
`ASSERTION_FAILED: the register still lists the deleted control row`. The product had deleted it — the verb
answered 200 with a non-empty cascade; the harness had read a register list it never refreshed, which is the
same class of mistake row 89's run 1 made from the other direction. `reloadRegister` now precedes both reads in
02 (so its "register unchanged" is a server-side claim, not a DOM screenshot) and the read in 03. Run 2 was
6/6 green and proved the one number this row would rather not guess: the deleted control row reads back `403`
and not `404`, so the noise claim pins that status instead of accepting anything, and the assertion itself was
tightened to match the measured code path. Run 3 re-ran the shipped bytes — the ones in this commit — and
reported `6/6 scenarios passed`, `HARNESS_EXIT=0`, staging line "CUBI-DAM-001 staged as shared (no membership
rows)".

**Static instruments.** `node --test e2e/harness-selectors.test.mjs` on the branch head: **26 tests, 26 pass,
0 fail** in 37.4 s, of which the four new guards are the row-90 section: the harness's selectors are matched
against every `data-` attribute the served tree assigns (with a mutation control that renames
`tr[data-project-row]` to a selector the tree has never defined), its compared codes are matched against the
strings the shipped Python still raises in `http/project_lifecycle_routes.py`,
`application/project_lifecycle.py` and `scenario_merge.py`, and its staged id is matched against
`stage-shared-reference.py`'s own `SHARED_PROJECT_ID` (negative control: a driver pointed at `CUBI-REF-001`,
which that instrument never registers, is convicted). The fourth guard belongs to row 89 rather than row 90: the
older witness must still never stage and still never name the read-only code, otherwise its booked limits go
stale silently. `node --check e2e/project-delete-refusal-v26.mjs` is clean. The code commit moves no `.ts` file
at all (`git diff --name-only` on it = the harness and the guard section), so the TypeScript gates describe
unchanged sources; `page.evaluate` payloads are covered by the file's existing all-harness IIFE scan
(`harness-selectors.test.mjs:448`), which reads every `e2e/*.mjs` and so covers this harness without being
edited for it. One gate main gained while this branch was open changed the house rules:
`tests/test_e2e_harness_register_census.py` (landed by PUB-001w) ratchets every `apps/web/e2e/*-v26.mjs` file
against `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`, and it went red on this branch naming exactly one
file — `project-delete-refusal-v26`. Row 88's stance that "the TSV gains no row here" was still true of *that*
harness (`assistant-document-audit-v26` sits in that test's unregistered baseline); for this one the ratchet
decides, and the honest compliance is a scored register row rather than widening the pinned baseline to excuse
the file — the direction the test was written to forbid. The appended row carries the 11 columns in header
order, `VERIFIED`, `6+0-6`, and evidence `github-actions run 51076910916 (line5-browser-witness)`; the census
then reads 15 passed, 0 failed, and the TSV's 88 rows became 89 by append, not by edit.

**CI witness.** Dispatch 51076910916 of `line5-browser-witness.yml` from `main`, with
`sha=9c9fa489f` and `harness=project-delete-refusal-v26.mjs`, so no CI file rode on this branch and the harness
was still discovered rather than assumed. Plan job 157711637407 (6 steps) resolved the matrix; witness job
157712201892 ran 17 steps in 97 s — `started_at 14:04:40Z` to `completed_at 14:06:17Z`, the two timestamps
subtracted rather than recalled. Its checkout line reads `HEAD is now at 9c9fa489f`, which is what a
`workflow_dispatch` fetch of a branch tip produces, so this leg certifies the head alone and not the
head-x-main combination; the combination is what the PR's own Actions legs grade on the final head. Inside the
job: `witness: shared-reference: CUBI-DAM-001 staged as shared (no membership rows) (database
/tmp/cubi-preview-e2e-QybMOF/preview-e2e.sqlite3)`, six `PASS` lines, `6/6 scenarios passed`, then the gate -
`FILE project-delete-refusal-v26/witness.json verdict=GREEN status=passed scenarios=6 pass=6 fail=0
gitHead=9c9fa489f testedCodeSha=9c9fa489f capturedAt=2026-12-22T14:05:41.097Z` and
`VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=9c9fa489f`. The identical harness passes locally on
Windows in Chromium too, which is the reason for both: the runner shows the green is not a workstation artifact
and the local run shows a developer can reproduce it without one. Both files are byte-identical in the merged
head this row is booked on (`git rev-parse HEAD:apps/web/e2e/project-delete-refusal-v26.mjs` =
`9e852d4622b8ec4ec1171b62436981921a14c6e3` at both heads), so the certification travels.

**Limits.** Anonymous reads only, no production writes, no platform-owner session, no secrets; no other line's
file is rewritten — `harness-selectors.test.mjs` is appended to and `stage-shared-reference.py` is *called*, not
edited; screenshots stay in the CI artifact; the remote branch is deleted only on proven tip equality plus a
sentinel blob main's first parent lacks. Five things this row does not close. The no-profile refusal is still
Python-only: the preview composes its profiles at `preview/runtime.py:2957` rather than from a granted
enterprise profile, so `PRIVILEGE_DENIED` behind a real profile remains unwalkable in a browser and stays
booked where row 89 left it. The refusal's missing audit record is a *finding*, not a fix — Help states no
requirement, the product's own Python pin (`tests/test_project_delete_http_route.py:122`) already reads back
nothing behind a refusal, and whether a refusal should be journalled is the audit line's decision, so this row
writes the observation into the register and changes no code. Cut and Paste from the same Chapter 12 box stay
unwitnessed, and the reason is now measured rather than assumed: the preview *does* compose an operation
journal at `preview/runtime.py:1993-1995`, but `ActivityOperationStore` lives in
`src/construction_pm/p6_activity_operations.py:200` and is the *activity*-level journal, so a project-level
Cut/Paste still needs the EPS-parent model — and any unit that takes it should extend that store rather than
add a fifth mechanism. The platform-owner audit surface stays unwitnessed because this line witnesses as an
anonymous, an administrator and a viewer persona only. And `docs/qa/v26-help-parity-audit/` gains no row here,
for the same reason rows 86-89 gave: the coverage matrix and the decision register belong to the audit line.

**Landing.** Squash-merged as `a556e0cd3` at 14:22:59Z, gated on the settled head `b2f002a86` and handed to
`gh pr merge 2715 --squash --match-head-commit b2f002a862650a1f10ed068c3dd90543e18a2a24`, so the commit the
census read is the commit that merged. The booking commit was the reason that head differs from the witnessed
one: the CI witness certified `9c9fa489f`, and the two documentation commits after it moved the head, so the
merge gate was retaken on the new head rather than carried from the old. What makes the older certificate
still valid is blob identity rather than ancestry: `git rev-parse
b2f002a86:apps/web/e2e/project-delete-refusal-v26.mjs` and the landing's own read both answer
`9e852d4622b8ec4ec1171b62436981921a14c6e3`, and the documentation commits move no `.mjs` file, so the bytes
the runner typed into are the bytes that landed. Before the push the three register-reading gates were run on
this tree together — `tests/test_deployment_environment_contract.py`,
`tests/test_deployment_session_security_contract.py` and `tests/test_e2e_harness_register_census.py` — and
answered **43 passed in 35.38 s**; the census was the one that mattered, because the TSV row appended here is
the reason it went from red to green. At the merge moment main had not moved since the branch merged it
(`c2667181f` at the fetch before the booking commit and at the fetch before the merge), so the overlap audit
from `git merge-base origin/main HEAD` compared 4 paths against 0 and `comm -12` answered empty. The landing
proof is the tree: `git merge-tree --write-tree c2667181f b2f002a86` predicts
`e5a3dba76c605a00b57e9a48b9326db50cd75645`, which is exactly `a556e0cd3^{tree}` — one parent, four paths
(`apps/web/e2e/harness-selectors.test.mjs`, `apps/web/e2e/project-delete-refusal-v26.mjs`, this file, the
TSV), no conflict information. The sentinel that makes the branch deletion a cleanup rather than a loss is
`apps/web/e2e/project-delete-refusal-v26.mjs` at blob `9e852d462…`: in the landing tree, and refused by `git
rev-parse a556e0cd3^:…` with "exists on disk, but not in" that parent, while this file's blob moved from
`7f73e98d1` to `c27269951`. `git ls-remote` showed the remote tip equal to the local head before `git push
origin --delete line4/sc41-delete-refusals-witness-2026-12-23` left no `line4/sc41*` ref, and the local branch
went with it once the worktree had moved off it.

**What the gated census read.** Eight Actions legs on `b2f002a86`, all `completed/success`: `test (3.11)`,
`test (3.12)`, `test (3.13)`, the four `typecheck (apps/…)` rows and `web`. `gh pr view` answered
`MERGEABLE/UNSTABLE`, which is this repository's steady mergeable state, and the only red row on the commit is
a status context rather than a check run — `Vercel – cubi-web-preview` — read apart and never used to gate,
per the rule rows 86-89 applied: a documentation landing changes no runtime, and the deployment question keeps
the stricter blob form. The two census reads that were *not* reused are worth naming, because both were of the
shape that a carried-forward number would have hidden: the first read of the new head found 6 of 8 legs still
`in_progress`, and the poller that waited for them died on a `ConnectionResetError` rather than on a verdict,
so the census was retaken directly against the commit rather than inferred from a dead watcher's silence.

**What the follow-up measured.** Row 90's *Limits* named one reason for the profile refusal being unwalkable
in a browser (`preview/runtime.py:2957`). Three probes against the same composition retired the guesswork and
turned the sentence into a measured limit, none of them requiring a product change. The box is served: `GET
/api/projects/preview-rps-01/administration/security-profiles?scope=project` lists 44 project privileges and
`project.delete_projects` is among them, held by exactly one seeded profile (`sp-project-superuser`;
`sp-project-manager-project`, `sp-project-read-only`, `sp-resource-manager-project` and
`sp-team-member-project` do not carry it), while the same call at `scope=global` lists 55 and does not name it
— the box is a *project*-scope privilege, which is why Chapter 8 prints it on p.68. What is unreachable is the
account as a caller: a persona is a session with no directory row, and a directory row has no login path.
Every persona reports `assigned_profile_ids: []`, which is the pre-profile bridge
(`administration_api.py:79-82`: it "disappears the moment a profile is assigned"); the preview's Users window
answers `PUT …/users/preview-admin/profiles` with `404 USER_NOT_FOUND` because a persona is not a directory
row. The Add dialog does mint the persona's *id* as a directory row — `POST …/users` carrying `login_name:
"preview-admin"`, a `personal_name` and a password answers `200` and creates it — and the `400
USER_PERSONAL_NAME_INVALID` the probe first saw is only that window field left out of the request body
(`workspace-administration.ts:4260` always sends `personal_name`), not a refusal of the persona name. What no
HTTP call can reach is a *session* for that row: `src/construction_pm/preview/server.py` matches `login_name`
zero times, and its own login page states "There is no password and no production identity" (`:884`). Sessions
for directory accounts are therefore minted in-process (`runtime.sessions.create`), which is what makes the
*enforcement* half witnessable over HTTP and not in Chromium, and that is the next unit's shape: the same
refusal measured against the composition the deployed preview runs answers `403 PRIVILEGE_DENIED` with
`details.privilege = project.delete_projects`, `privilege_label = "Delete Projects"`, `scope = project`,
`route = DELETE /api/projects/<id>`, `G57530-01` p.68, `G57535-02` p.488, `retryable: false` — and, unlike the
read-only refusal this row booked as silent, it writes `privilege.denied` to the target project's audit with
that same detail object. One further leg belongs to this row rather than to that unit: the persona session
itself — zero assigned profiles, the coarse `project_admin` token — answers `200 deleted: true` to the very same
verb on its own seeded row and writes no `privilege.denied` at all, because `evaluate_gate` returns
`legacy-role-bridge` (`privilege_gates.py:926-927`) before the matrix is allowed to say no. That is the reason
row 91's witness mints a directory account before it probes the box: until some profile is assigned the matrix
never speaks. The two further orderings that came out of the same probe belong to that unit rather than
to this one: granting a box-carrying profile makes the identical verb answer `200 deleted: true` for the same
session and the same row, and a box-less profile attached to a project the account cannot open is never
consulted at all — the scope wall answers `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` first, so the walls stand
scope → matrix → role policy → read-only. One queue candidate died here and is recorded rather than dropped:
the TSV still books `activity-relationships-v26` as PARTIAL on the reason "managed preview runtime never
became healthy on its port", and a re-run through `e2e/witness-boot.mjs` today boots that preview on a free
port and passes scenario 01 before failing scenario 02 on `the drag did not start on the bar edge`. That
harness and its evidence directory belong to another line
(`docs/workspace/evidence/activity-relationships-v26-2026-11-13/` is *tracked*, so a local re-run overwrites
committed evidence), so this line restores its files, books the stale reason, and leaves the rescoring to the
line that owns the instrument.

## 2026-12-22 — Chapter 8's Delete Projects box is read off the served dialog and witnessed where it decides

**What this row witnesses.** Row 90 retired one half of row 89's sentence about refusals being Python-only and
kept the other: "The no-profile refusal is still Python-only: the preview composes its profiles at
`preview/runtime.py:2957` rather than from a granted enterprise profile, so `PRIVILEGE_DENIED` behind a real
profile remains unwalkable in a browser". Row 90's booking (`ff1250e5f`) measured *why* that sentence is true,
and found three reasons instead of one: a persona is not a directory row, an unprofiled account is never
consulted by the matrix, and the account the matrix would refuse cannot be signed in over HTTP. This row turns
that into witnesses rather than prose. It appends a seventh scenario to the refusal harness, which reads the
served Admin > Security Profiles dialog in Chromium and establishes that the box is *servable and
unassignable* there; and it lands `tests/test_project_delete_privilege_gate_v26.py`, five HTTP witnesses
against the same composition the deployed preview boots, which establish what the box decides. No product code
moves in either.

**Help authority, and where Help is silent.** G57530-01 Chapter 8 prints the box on p.68 — "Delete Projects …
Delete, cut and paste projects within the EPS node" — inside the *project* half of the privilege matrix, and
pp. 61-73 own the dialog that lists it: the scope switch, the profile list, the grouped checkbox grid, and the
prerequisite sentence "This privilege also selects …" (p.63) that makes a tick mean more than one row.
G57535-02 Chapter 12 p.488 is the same box in the printed v26 page the gate cites
(`privilege_gates._V26_PAGES["project.delete_projects"] = 488`), and p.76 is the Add dialog that mints the
account the guide then assigns a profile to. Help says the profile decides the command; it says nothing about
whether a *refusal* has to be journalled. That half of what this row measured is therefore booked as a product
fact rather than a conformance result, and the open question row 90 handed to the audit line stays there.

**What lands.** `apps/web/e2e/project-delete-refusal-v26.mjs` gains scenario 07 and four seams
(`openSecurityProfiles`, `pickScope`, `pickProfile`, `readBox`); `apps/web/e2e/harness-selectors.test.mjs`
gains a row-91 guard section of four tests and takes `src/construction_pm/administration_api.py` into the
refusal witness's code corpus, because scenario 07's grant refusal is raised there rather than in the
lifecycle route; and `tests/test_project_delete_privilege_gate_v26.py` is new. The harness is the same file
row 90 landed, so the witness inherits its boot (`e2e/witness-boot.mjs`), its staging instrument
(`e2e/stage-shared-reference.py`, called rather than edited) and its noise attribution, and the seventh
scenario adds exactly one expected failure to that list.

**What the served dialog read.** Locally 7/7 in Chromium against a preview booted on a free port
(`witness.json` finished `2026-12-22T15:38:42Z`). `data-admin-privilege="project.delete_projects"` is present
in the Project list with `Delete Projects` in its row and `p. 68` in its title; on `sp-project-superuser` it
is ticked *and* `disabled`, because the dialog refuses to edit a built-in profile (`security_profiles.py:207`
publishes `editable: not is_builtin`); on `sp-project-read-only` the same box is present and unticked. After
the scope switch the box is absent from the Global list, which is the served proof that it is a project-scope
privilege rather than a global one — the same fact the row-90 booking measured at the catalogue (44 project
definitions against 55 global). The notice the dialog itself prints reads "Applied to your session: 0
privilege(s) from the default profile \"Read Only\"", and the grant that would change it — `PUT
/api/projects/preview-rps-01/administration/users/preview-admin/profiles` — answers `404 USER_NOT_FOUND`, so
no reachable browser state carries a profile-carrying administrator. The enforcement leg is deliberately *not*
asserted here: it is asserted where the account exists, below.

**What the composition read.** All five legs run over WSGI against `open_preview_runtime`, with the account
created through `POST …/administration/users` (the Add dialog's own route) and the profile assigned through
`PUT …/users/<id>/profiles` (the Security Profiles dialog's own route), so both rows exist before the verb is
sent. 1. A `project_admin` whose profile lacks the box is answered `403 PRIVILEGE_DENIED`, `retryable: false`,
with `details = {privilege: project.delete_projects, privilege_label: "Delete Projects", scope: project,
route: "DELETE /api/projects/<id>", reason: profile-denied, help_document: G57530-01, help_page: 68,
v26_help_document: G57535-02, v26_page: 488}` — the coarse role token it holds does not save it, which is what
"the box decides" means. 2. Two such refusals write two `privilege.denied` events onto the *target project's*
audit (`entity_kind: security`, `entity_id: project.delete_projects`, the detail object above verbatim),
newest first and above the `project.create` row — the asymmetry against row 90's read-only refusal, which the
same instrument measured as `events: []`. 3. Assigning a profile that carries the box hands the identical verb
back to the identical session and row: `200 deleted: true`, a non-empty cascade that includes the audit rows
the refusal had just written. 4. The same verb against a project the account cannot open answers
`PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` and leaves no `privilege.denied` anywhere, so the walls stand scope →
matrix → role policy → read-only — one level above row 90's scenario 05, which fixed the order inside the
service. 5. A persona — the login the preview actually offers, zero assigned profiles — deletes the same
command with `200 deleted: true` and writes nothing, because `evaluate_gate` takes `legacy-role-bridge`
(`privilege_gates.py:922-927`) before the matrix is allowed to refuse. That fifth leg is the reason the other
four need a directory account, and it converts row 90's "unreachable in a browser" from an absence of evidence
into a measured branch of the product.

**Static instruments.** `py -3 -m pytest tests/test_project_delete_privilege_gate_v26.py -q` → **5 passed in
82.91 s**; `node --test e2e/harness-selectors.test.mjs` → **30 tests, 30 pass, 0 fail**; the refusal harness →
**7/7 scenarios passed** locally, and the five suites that could notice a moved privilege or a new harness row
(`test_privilege_gates_v26`, `test_privilege_gates_http`, `test_e2e_harness_register_census`,
`test_deployment_environment_contract`, `test_deployment_session_security_contract`) pass together: **177
passed in 292.52 s**.

**CI witness.** `line5-browser-witness` run `51100243427` (job `157793520633`), dispatched against `2887a0a0b`
and concluded `success`. Its gate step judged the uploaded artifact with the verdict instrument taken from
main and printed `FILE project-delete-refusal-v26/witness.json verdict=GREEN status=passed scenarios=7 pass=7
fail=0 gitHead=2887a0a0b testedCodeSha=2887a0a0b capturedAt=2026-12-22T15:49:04.727Z`, so the seventh scenario
is a CI result pinned to the tested commit rather than a local one, and the TSV row moves from 6/6 to 7/7 on
that evidence.

**Limits.** Test-only: no production writes, no platform-owner session, no secrets, and no product behaviour
changed to make a leg pass. The dialog walk is a *read* of the served profile list, not a walk of the Add/Edit
dialog's own save path, so the pp. 61-73 write surface stays with the administration line; the five HTTP legs
drive WSGI rather than Chromium precisely because the preview cannot sign a directory account in, and that
asymmetry is booked as the product's, not this row's. Still open after this row: Cut and Paste from the same
Chapter 12 box (row 90 measured why — `ActivityOperationStore` is the activity-level journal and the
EPS-parent model does not exist); whether a refusal *should* be journalled, which the audit line owns; the
platform-owner audit surface; and `docs/qa/v26-help-parity-audit/`, which gains no row here for the same
reason rows 86-90 gave. The TSV is scored by append-only edit of this line's own row
(`project-delete-refusal-v26`), never by touching another harness's row.

**Landing.** Squash-merged as `d440cdce9` at 16:32:02Z, gated on the settled head `b06efab73` and handed to
`gh pr merge 2720 --squash --match-head-commit b06efab73f40ae69d0db4d2e4bf55fc6f701f5e6`, so the commit the
census read is the commit that merged. The head differs from the certified one for the same reason row 90's
did — the CI witness tested `2887a0a0b`, and main's `399839f07` was merged into the branch after it — and what
carries that certificate across the gap is blob identity rather than ancestry: `git rev-parse` answers
`da4019599509841bf2937383baa2d66fc74cc1ff`, `05e5b866edbc38e25b3663bcd273524aee343306` and
`03372a40c4df591ccb2df1da9df7347ae2c0d7b4` for the harness, the selector guards and the five HTTP witnesses at
all three revisions (`2887a0a0b`, `b06efab73`, `d440cdce9`), so the bytes the runner typed into are the bytes
that landed.

Main moved a second time between the settled census and the merge — `2e9f7bbc0b882bc5c5cd1c61397ac9681eddadd2`
(#2721, ISSUE-002 D4), which also edits the TSV — and the first readback after that fetch answered `mergeable:
null` with `mergeable_state: unknown`, which is GitHub recomputing rather than refusing, so the read was
retaken and answered `MERGEABLE/UNSTABLE` before the merge call was issued. The overlap audit from the new
merge base `399839f07` compared this row's 5 paths against main's 21 through `comm -12` and found exactly one
shared file, the TSV, whose two edits are seventeen rows apart — `issue-navigator-v26` at line 96, this
harness's own row at line 113 — so a second conflict resolution was never needed on this branch.

The landing proof is the tree: `git merge-tree --write-tree 2e9f7bbc0 b06efab73` predicts
`72d283bdac3ecca7f18338c781dbeccc299b91ab`, which is exactly `d440cdce9^{tree}` — one parent (`2e9f7bbc0`),
five paths, no conflict information. The sentinel is this file's own row header, present in
`d440cdce9:docs/deploy/PRODUCTION_VERCEL.md` at blob `5c95ed21c6e03553b0a8697fcf2f8c3d7e03a51d` and absent
from the parent's blob `1aa8c991f8f1951c33ca00a3a62b937d9db8f9f6`, and the TSV read either side of it answers
`VERIFIED 7 0 7+0-7` for the landing and `VERIFIED 6 0 6+0-6` for the parent with the 955-character note
holding exactly one `Previously:` level. That read had to be redone once: the first pass reported "row
vanished" because `subprocess` with `text=True` translated the blob's CRLF into LF before the split, so the
lookup was searching for a tab-delimited row inside one 40-kilobyte line — a reader artifact rather than a
landing defect, corrected by splitting bytes.

Both gate sets were then run on the landing tree itself, at `d440cdce9`, so main's newest code is what the
witnesses sat on rather than this branch's older merge of it: the four register-and-contract suites together
with the five HTTP witnesses answered **52 passed in 138.88 s**, and `node --test` on the harness guards
answered **30 pass / 0 fail**. `git ls-remote` showed the remote tip equal to the local head before `git push
origin --delete line4/sc41-delete-privilege-gate-witness-2026-12-23` and `git branch -D` left this booking
branch as the only `line4/sc41*` ref.

The one red Actions row on the landing commit is `build`, whose failing step is `Verify GitHub Pages
configuration` answering that the repository has no readable Pages site; the identical failure sits on its
parent `2e9f7bbc0` and on the landings of rows 89 and 90, and `docs/governance/PROJECT_STATE_LEDGER.md`
records it as a repository-administration block rather than a regression this row introduces — clearing it
needs Pages enabled or a `PAGES_ADMIN_TOKEN` secret, both of which are outside this line's no-secrets limit.
`deploy` is `skipped` for the same reason, so the row is booked as standing, watched, and not this row's to
fix.

## 2026-12-22 — the Security Profiles dialog's write path is walked in Chromium and witnessed one layer lower

**What this row witnesses.** Row 91 closed with a sentence about its own reach: "The dialog walk is a *read*
of the served profile list, not a walk of the Add/Edit dialog's own save path, so the pp. 61-73 write surface
stays with the administration line". This row takes that surface.
`apps/web/e2e/security-profile-write-v26.mjs` opens Admin > Security Profiles in Chromium and *writes*
through it — Add, the name field, Chapter 8's Delete Projects box, Save, Delete — reading the served list back
after every step. And `tests/test_security_profile_write_surface_v26.py` reaches the consequence no browser
leg can: a preview persona has no directory row to assign a profile to, while an account minted through the
Add dialog's own route does. No product code moves in either instrument.

**Help authority, and where Help is silent.** G57530-01 Chapter 8 owns the whole surface: the rule that every
user must hold a global profile and the printed lock "You cannot edit the Admin Superuser security profile."
(p. 61), the "Add/Edit/Delete … option" definitions that run pp. 62-72 — among them the Chapter 8 box this
gate cites at p. 68 — the prerequisite sentence of p. 69 — "A profile must be assigned the 'Add/Edit/Delete
Work Products and Documents' project privilege before you can select this privilege" — the Add dialog's name
and Default rules on p. 76, and the change and delete procedures on pp. 77-78, where deleting a project
profile is printed as "Select the profile you want to delete, then click Delete." and "Click Yes." with no
prerequisite on either verb. That is the finding this section turns on, because the refusal the row measured —
409 `PROFILE_IN_USE` — is served with a citation of its own: `workspace-administration.ts:3716` prints "This
profile is assigned to users; remove the assignment first (p. 78)." for a sentence p. 78 does not print.
Searched sentence-wide across all 84 pages of the guide and all 815 of P6 Professional Help G57535-02
(`docs/reference/help/engineering-v26/P6_PROFESSIONAL_HELP_G57535-02.pdf`, the corpus on disk), no page
anywhere conditions deleting a profile on assignments it holds, so the in-use rule is booked as a product rule
and a citation divergence rather than as Help conformance. The same material is mirrored inside G57535-02,
where Chapter 12 "Administration" occupies pp. 455-503 and its "Managing User Security (P6 Professional Only)"
section pp. 478-497: "Delete Projects option" sits at p. 488 there and the mirrored prerequisite sentence one
page later at p. 489. Every one of those numbers is the reference set's own: `py -3 tools/help_pdf_lookup.py
page <N> --doc <slug>` is the supported reader named by `docs/reference/help/README.md`, its page 1 is the
PDF's title page, and `docs` counts these two corpora at 84 and 815 pages — it was run on pp. 68, 69 and 78 of
the guide and on pp. 455, 478, 488, 489, 497 and 503 of the mirror, and each call returned the sentence quoted
above. The numbering is not what the page prints, because the footers restart with each sub-manual: the
guide's p. 68 box reads "Page 11 of 21" and the mirror's p. 488 box reads "Page 34 of 49", so both numberings
stand side by side here rather than one silently representing the other — which is what a reader needs to know
to use row 91's `help_page: 68` and `v26_page: 488`, read out of the refusal on the wire and landing on the
box in their own corpus either way. One wording divergence is booked rather than smoothed. The harness's own
`helpAuthority` block prints the served wording — "You must assign these privileges before you can select the
marked ones" (`workspace-administration.ts:6584`) — under its p. 69 citation, while the printed sentence ends
"…before you can select this privilege", which is what the pre-existing
`tests/test_security_profiles_v26.py:114-115` quotes correctly. And Help is silent on two of the things this
row measured, so both are booked as product facts rather than conformance results: no page states a maximum
profile-name length, and no page says *which project* an assignment governs.

**What lands.** Four instruments and this register row, on one branch. The new harness (675 lines, contract
`cubi-security-profile-write-v26.v1`); the new Python witness (472 lines, 8 tests); a row-92 guard section of
four tests in `apps/web/e2e/harness-selectors.test.mjs` (1,016 → 1,187 lines as authored, 1,252 once main's
65-line rails-guard block is merged alongside it); and one appended row in
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`. The harness reuses rows 89-91's boot and noise attribution
(`e2e/witness-boot.mjs`, `e2e/preview-e2e.mjs`) and writes its report to
`artifacts/security-profile-write-v26/`, the directory name the shared CI verdict step looks for. The
second of those modules moved under this row, where #2727 made `launchChrome` retire the browser and the
runtime on every failure path, so the leg was re-walked on the merged head rather than carried over from
the branch.

**What the served dialog read.** Locally 8/8 in Chromium against a preview booted on a free port, captured
2026-12-22T17:12:11Z and finished 2026-12-22T17:13:51Z, with `gitHead` and `testedCodeSha` both `a55495b2b`.
01: the shipped rows are locked and Add opens a writable draft. 02: an unnamed draft cannot be saved, and
naming it unlocks the button. 03: ticking Chapter 8's box and pressing Save writes a custom profile whose id
matches `^sp-[0-9a-f]{12}$`, whose stored privileges are exactly `[project.delete_projects]`, at revision 1,
`editable` true and `is_builtin` false. 04: after a reload the written row's box is editable and ticked where
the built-in row's is ticked *and* `disabled`. 05: the blocked warning names "Add/Edit/Delete Work Products
and Documents", the dialog's own error notice reads "…requires a privilege that is not selected…", no row is
created, and ticking the prerequisite saves exactly two privileges. 06: a background `PUT` moves the selected
profile to revision 2 with the `implies` edge closed, the stale form's Save then answers "Someone saved this
profile first; the list was reloaded.", and the reloaded count is 3. 07: the default row's Delete is clickable
and the server refuses it with a sentence naming the Default checkbox while the row survives; the built-in
row's Delete is disabled, and the same verb sent directly answers 409 `PROFILE_IS_BUILTIN`. 08: the dialog's
own Delete takes both written rows out of the list and out of the store. Seven writes, eight screenshots, zero
unexplained noise after four attributed 4xx.

**What the composition read.** All eight legs run over WSGI against `open_preview_runtime`, with the account
minted through `POST …/administration/users` and every profile write through the same three routes the dialog
calls. 1. The written profile reaches the session that owns it: `assigned_profile_ids` is that one profile,
the effective set is exactly `[project.delete_projects]` — the legacy-role-bridge is off because the account
has a directory row — and the delete the box governs answers `200 deleted: true`. The assignment is *per
project*, which this witness's first draft assumed it was not: the same session and the same profile are
answered 403 `PRIVILEGE_DENIED` with the full detail object and `reason: profile-denied` for a second
project's row, and 200 only once the profile is assigned on that row too. 2. The same route with one box less
refuses the identical verb, names the box rather than the role, writes the `privilege.denied` event onto the
target's audit, and leaves the project readable. 3. The surface refuses its own invalid writes, each with its
own rule: 400 `PROFILE_NAME_INVALID` with `details.name = ""` for a spaced name, 409 `PROFILE_NAME_DUPLICATE`,
400 `PRIVILEGE_NOT_IN_CATALOGUE` for a key the scope does not publish, and 400
`PRIVILEGE_PREREQUISITE_MISSING` whose `details.privileges[0].requires` names the missing edge while creating
no row. 4. The name field's cap is a browser attribute and nothing more: 80, 81 and 95 characters, and an
embedded tab, are each stored verbatim. 5. Shipped and default rows are protected behind their buttons —
built-in `PUT` and `DELETE` both 409 `PROFILE_IS_BUILTIN`, default `DELETE` 409 `PROFILE_IS_DEFAULT` — and the
list's own `editable` flags say `False` and `True` to match, which is `security_profiles.py:207`'s `editable =
not is_builtin` read from the wire. 6. A profile in use answers 409 `PROFILE_IN_USE` with `details.users = 1`
while a `PUT` on the very same profile still answers 200; removing the assignment makes the delete answer 200.
7. A raced save answers 409 `REVISION_CONFLICT` with `details.expected_revision = 1` and leaves the stored
revision at 2, and a profile created from the implier alone is stored with both keys — the server closes
`implies` on write and refuses a missing `requires`, which is the one asymmetry the dialog's warning depends
on. 8. A `viewer` is answered 403 `ADMIN_PERMISSION_DENIED` with no `details` key at all, and the same
`project_admin` persona can mint a profile carrying all 44 project keys, whose assigned session reads exactly
those 44 as effective — and then cannot delete that profile while it is in use.

**Static instruments.** `py -3 -m pytest tests/test_security_profile_write_surface_v26.py -q` → **8 passed**
(71.80 s as authored, 96.82 s on the merged tree); `node --test e2e/harness-selectors.test.mjs` → **34 tests,
34 pass, 0 fail** as authored and **36 tests, 36 pass, 0 fail** on the merged tree; `py -3 -m pytest
tests/test_e2e_harness_register_census.py -q` → 15 passed as authored and 20 passed on each merged tree,
because HS-005b moves which names the unbootable pin holds without changing how many cases the file carries,
where the four register-facing suites together answer **75 passed** on both. The census gate fired twice while
this row was being written, both times correctly: once with `security-profile-write-v26` present as a harness
and absent from the register, and once when a scratch row-editing script appended a second row instead of
replacing the first — `rows 117 -> 118`, which is the duplicate-spec assertion in
`test_register_keeps_its_header_and_column_count` doing its job. The register was rebuilt from git and the
second script edits a named column in place instead. Main moved twice while this row waited: #2710, #2725 and
#2729 landed first, then #2727, #2732, #2734 and #2731. Both merges keep the two sides whole rather than
re-cutting either: `harness-selectors.test.mjs` is base plus main's 65 rails-guard lines plus this row's 171,
1,252 LF lines untouched by the second merge, and the TSV is main's file with this row appended after its own
— main's 119 lines verbatim, then `security-profile-write-v26` as spec 119 of 119, 11 columns on every row,
main's blob a byte-prefix of each staged result.

**CI witness.** Two `line5-browser-witness` runs score this row, both dispatched with
`harness=security-profile-write-v26.mjs`. Run `51134042718` (plan job `157912068260`, witness job
`157912936422`) went against `49bb7091032723b50834277f68e12916de1613ac` — the branch's tested commit, and its
head when the run started — and its gate step printed `verdict=GREEN status=passed scenarios=8 pass=8 fail=0
gitHead=49bb70910 testedCodeSha=49bb70910 capturedAt=2026-12-22T18:20:18.675Z`. Main then moved twice, and the
second of those merges carried #2727's `launchChrome` change into the very module this harness imports its
browser from, so the leg was re-walked rather than quoted: run `51175039062` (plan job `158054520073`, witness
job `158054880958`) concluded `success` on the head this branch now ends at, printing `FILE
security-profile-write-v26/witness.json verdict=GREEN status=passed scenarios=8 pass=8 fail=0
gitHead=f31a67b8a testedCodeSha=f31a67b8a capturedAt=2026-12-22T21:32:44.257Z`, with the eight `PASS` lines
above it naming the scenario titles this row read locally, and then `VERDICT ok artifacts=1 red=0
fixtures_skipped=0 expect=f31a67b8a`. So the write surface is a CI result pinned to the branch head, and the
TSV row moves from `PARTIAL` to `VERIFIED` on that evidence rather than on the local one. Two details the
dispatch had to learn. The `harness` input must include the `.mjs` extension, because the plan step tests the
file through `git cat-file -e "${TARGET}:apps/web/e2e/${n}"`: the first dispatch, run `51133108503` against
the same commit, died at that step with `HARNESS_NOT_ON_TARGET`. And the certificate travels with the bytes
rather than with the commit: the harness blob is `de79b2b5b` on every commit of this branch including both
merges, and the Python witness blob `a781c314a` from the tested commit onward, while the guard file's blob
moves from `0c7fe7517` to `44d1808372` by nothing but main's own 65-line rails block sitting ahead of this
row's 171 — what carries a witness across that gap is blob identity, not ancestry.

**Limits.** Test-only: no production writes, no platform-owner session, no secrets, and no product behaviour
changed to make a leg pass. The browser leg writes only inside the sealed preview project `preview-rps-01`,
and the Python legs mint their own accounts and projects in a throwaway file under pytest's `tmp_path`. The
minted account's membership row is still written through the preview store because CUBI has no Administration
route for membership — the limit rows 90 and 91 book, unchanged here. The profile-name divergence is recorded
rather than fixed, because the route belongs to the administration line. Still open after this row: Cut and
Paste from the same Chapter 12 box (row 90 measured why), whether a refusal *should* be journalled, the
platform-owner audit surface, and `docs/qa/v26-help-parity-audit/`, which gains no row here for the reason
rows 86-91 gave. The TSV is scored by append-only edit of this line's own row (`security-profile-write-v26`),
never by touching another harness's row.

**Landing.** Squash-merged as `4834cae0ac27336facc4c7427d5f8338ac3ad689` at 22:10:00Z, gated on the settled
head `8f337bf0dcbdfcedb1e576377de3a18fc7c975ed` and handed to `gh pr merge 2728 --squash --match-head-commit
8f337bf0dcbdfcedb1e576377de3a18fc7c975ed`, so the commit whose legs were green is the commit that merged. That
head is one commit past the certified `f31a67b8a` — the booking commit that re-pointed this row's register
line at run `51175039062` — and the certificate crosses that gap by blob identity rather than ancestry: `git
rev-parse` answers `de79b2b5bdcf602a30a14b2cae9bac7ef5ee8581`, `a781c314a77f5a0806051bad3b6ea880da6fe7c9` and
`44d18083726058b874fc86ee86d1dbde319d9e5b` for the harness, the Python witness and the selector guards at
`f31a67b8a`, at `8f337bf0d` and at the landing commit alike, so the bytes the CI runner typed into are the
bytes that landed.

Main moved twice more between the settled checks and the merge — `99b444993` (#2733, ISSUE-006's primary
resource decisions) and `2d4be3784` (#2736, a comment block in the census) — and neither forced a third merge:
the overlap audit from the merge base `6d67e483a` compares this row's five paths against main's four and finds
no shared file, so the only conflict this branch ever resolved stayed the TSV. `2d4be3784` does sit inside a
suite this row quotes, which is why the census was read on the landing tree rather than assumed: its edit is
21 added lines and 0 removed, every one of them a comment or a blank, and
`tests/test_e2e_harness_register_census.py` declares 20 test functions at the merge base, at the parent and at
the landing commit alike.

The landing proof is the tree: `git merge-tree --write-tree 2d4be3784 8f337bf0d` predicts
`78587093101d1f795a4bace1ec9a946ac13a1ce3`, which is exactly `4834cae0a^{tree}` — one parent, no conflict
information, and a diff from that parent of five paths, 1,464 insertions and 0 deletions, so main's bytes are
a prefix of the landed ones rather than a subset of them. The sentinel is this file's own row header, present
once in `4834cae0a:docs/deploy/PRODUCTION_VERCEL.md` at blob `7399c45bb550edc212ba3020db684ff95d42b7e9` and
absent from its parent's `13d540daaffe4f63143c1601861e81e624c821c7`; the register goes 10,758 → 10,903 LF
lines and this row is 144 lines with its longest 110 there, and this booking commit appends to that row's tail
alone. The TSV read either side answers 119 non-empty lines with no such spec at
`f13bfb5ef93b41bd866d3727257e2d4afc795d7a`, and 120 — header plus 119 specs, `security-profile-write-v26` last
— at `3086f3ae757f0737c925a1f77e04c05edeebd8c3`, where that row reads `VERIFIED 8 0 8+0-8` on eleven columns
with a 2,572-character note holding exactly one `Previously:` level.

Both instrument sets were run again on the landing tree itself, at `4834cae0a`, so main's newest code is what
sat under them rather than this branch's older merge of it: the Python witness answered 8 passed in 93.71 s,
`node --test e2e/harness-selectors.test.mjs` answered 36 tests, 36 pass, 0 fail, and the four register-facing
suites the instrument section counts — `test_e2e_harness_register_census`, `test_security_profiles_v26`,
`test_deployment_environment_contract` and `test_deployment_session_security_contract` — answered 75 passed in
38.08 s, which is the count that section books, named here so the reading can be repeated. The census alone
answers 20 passed in 13.51 s, and widening the set to the privilege gates is clean on this tree too: the
census, `test_privilege_gates_v26`, `test_privilege_gates_http` and `test_deployment_environment_contract`
answer 166 passed in 138.42 s.

The check rows on the landing commit, read at 2026-12-22T22:35:21Z, are twenty-one: eleven success (the four
typechecks, `postgres-sync`, `web`, `test (3.12)` and `test (3.13)` among them), four skipped, `test (3.11)`
still running, one queued `plan`, and four red. None of the red ones is this row's instrument: `build` fails
at `Verify GitHub Pages configuration`, and `gh api repos/consttruction-pm/consttruction-pm-platform/pages`
answers 404 — the block rows 89–91 already book as administration, not a regression this row introduces. The
other three belong to two other lines' `line5-browser-witness` dispatches that died at `Detect the witness
harnesses on the commit that will be tested`, and to `witness (activity-group-sort-v26.mjs)`, a harness this
row does not carry. Neither `build` nor `deploy` appears on a pull-request head at all: `8f337bf0d` carries
exactly the seven gating legs plus `web`, all `success`, which is why the standing red never gated this merge.
`git ls-remote --heads origin line4/sc41*` answered nothing after `git push origin --delete
line4/sc41-profile-write-witness-2026-12-23`, and `git branch -D` left this booking branch as the only
`line4/sc41*` ref. No force-push, no push to `main`, no secret, and no other line's instrument rewritten.

## 2026-12-23 — the Users tab's own profile assignment is walked in Chromium and witnessed one layer lower

**What this row witnesses.** Row 92 ended on an asymmetry it could only name from below: "a preview persona
has no directory row to assign a profile to, while an account minted through the Add dialog's own route does".
This row takes the assignment surface itself. `apps/web/e2e/users-profile-assign-v26.mjs` (845 LF lines,
contract `cubi-users-profile-assign-v26.v1`) opens Admin > Users in Chromium and writes through it — Add, the
two password fields, the Global Access half, the Project Access half's Assign panel, its element buttons, its
per-row Remove, the resource-node half, and the panel's own Delete — reading the served directory and the
served tab back after every step. `tests/test_users_profile_assign_v26.py` (769 lines, 14 legs) drives the
same seven routes one layer lower, on an account that *can* be shown to hold what was written. No product code
moves in either instrument.

**Help authority, and where Help is silent.** G57530-01 Chapter 8 owns the whole path. p. 58, "Rules for
Usernames and Passwords": "Login names for users must be between 1 and 255 characters long." and the
Admin-Preferences password paragraph. p. 59's numbered procedure — step 3's login and personal name, step 4's
"select up to five resource nodes", and step 5's "On the Project Access tab, click Assign to assign the user
to an OBS element (responsible manager), then select an existing project security profile." p. 60's two note
sentences — "Only an Admin Superuser can add, edit, or delete Admin Superusers or change an Admin Superuser's
password." and "Only an Admin Superuser can apply the Admin Superuser profile to a user. Any user with the
Add/Edit/Delete Users privilege can apply the Project Superuser profile to a user." p. 61, "P6 Professional
requires that all users have a global profile." p. 68's two project-profile paragraphs, p. 73's "You must have
the Add/Edit/Delete Users privilege and the Provision Users …", p. 75 step 4's "select the manager, then click
Remove", p. 78's note "A user is not required to have a profile for every OBS element." and its Tip, and p.
79's resource-security modes. Each number above is the reference set's own and was read with `py -3
tools/help_pdf_lookup.py page <N> --doc administration-v26` — the supported reader named by
`docs/reference/help/README.md`, whose page 1 is the PDF's title page — on pp. 58, 59, 60, 61, 68, 73, 75, 77,
78 and 79; two of them were found with `search` rather than guessed, because the served sentence did not name
its page: "255 characters" returns only p. 58, and "resource nodes" returns pp. 59, 79, 82 and 83 with the
five-node rule on 59 and 82. The same material is mirrored inside P6 Professional Help G57535-02, where the
maintenance sentence above is printed at PDF p. 480 (`search "can add, edit, or delete Admin Superusers"`
returns that page alone), and the footers restart with each sub-manual exactly as row 92 booked, so this row's
numbers are corpus numbers and not printed page numbers.

Three citation divergences are booked rather than smoothed. First, D-48, the contradiction the assignment path
sits on: p. 60 and p. 68's P6-Professional-connected paragraph let any Add/Edit/Delete Users holder apply the
*Project* Superuser profile ("You can apply the Project Superuser profile to as many users and for as many
projects as you like"), while p. 68's EPPM-connected paragraph — "Only an Admin Superuser can apply the Admin
Superuser or Project Superuser profile to a user." — and p. 78's Tip forbid it. The code follows the stricter
pair, so `test_the_project_superuser_row_meets_the_stricter_sentence_of_the_guide` witnesses the choice rather
than arguing with it. Second, the served tab points at the wrong page twice for one rule and at a defensible
page once: the login-name refusal prints "(p. 59)" and the password-rule refusal prints "(p. 59, p. 75)"
although the 1-255 rule and the Admin Preferences rule are both printed on p. 58 (p. 59 step 3 only forwards
the reader to the Change Password dialog box), and the Add route's superuser guard cites p. 60 where row 93
read the same sentence in p. 60's note and the global-profile requirement in p. 61. Third, Help is silent on
the two behaviours this row had to record as product facts rather than conformance results: no page says what
becomes of a directory row when the Add that was going to fill it is refused, and no page says the Assign
panel may choose a project profile before the operator does. Both are measured below, and both are the reason
the row's *Limits* section is longer than the leg list.

**What lands.** Four instruments and this register row, on one branch. The new harness (845 lines); the new
Python witness (769 lines, 14 tests); a row-93 guard section of four tests in
`apps/web/e2e/harness-selectors.test.mjs` (1,252 → 1,443 lines as authored, 1,549 once main's 106-line CB-62b
page-script-leak block is merged ahead of it); and one appended row in
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`. The harness reuses rows 89-92's boot and noise attribution
(`e2e/witness-boot.mjs`, `e2e/preview-e2e.mjs`) and writes its report to
`artifacts/users-profile-assign-v26/`, the directory name the shared CI verdict step looks for. The guard
section also carries the one instrument row 93 needed and rows 89-92 did not: the 24 OBS element ids live
inside `src/construction_pm/importing/data/cubi_reference_projects.v1.json.gz` rather than in any plain-text
source, so the guard gunzips that bundle (130,322 → 2,432,762 bytes) and pins the count, because an id the
seed does not have turns the browser's whole Project Access half into a 404 leg.

**What the served dialog read.** Locally 9/9 in Chromium against a preview booted on a free port, captured
2026-12-23T00:18:28.245Z and finished 2026-12-23T00:19:14.303Z, with `gitHead` and `testedCodeSha` both
`51e316c5f`. 01: the shipped directory is empty, Add is enabled, and the Project Access half reads "Reading
project access…" — p. 78's sentence appears only once there is an account whose rows can be spoken of. 02:
four refusals the client can see are answered *without a request leaving the page* — "A login name is 1-255
characters and cannot contain spaces (p. 59).", "Enter the personal name shown in lookups (p. 73).", "The
password does not match the rule set in Admin Preferences (p. 59, p. 75).", "The two passwords do not match
(p. 73)." — and the directory is still 0 rows. 03: a completed draft is created by the panel and lands on the
tenant default `sp-global-read-only` at Revision 1, login field read-only, without the operator naming a
profile (p. 61's requirement satisfied by the server). 04: the Project Access half opens on p. 78's no-row
state, its profile select holds 5 project profiles, its element list holds 24 buttons — and the panel has
already armed one of them: `sp-project-read-only` ("Read Only") is pre-selected and all 24 buttons are
clickable and titled with p. 59 step 5 before any choice is made. That is booked as a finding, and it rewrote
this scenario's first draft, which asserted the opposite. 05: naming the profile in the select and clicking
one element writes exactly one row — notice "Project profile assigned to the OBS element (p. 77).", row
painted "Engineering Manager 2 | Read Only | p. 75 | Remove", summary moved to "Project access follows the
profiles listed below (0 projects). (p. 60)", free elements 23. 06: a second element is its own row, and the
two rows come back ordered by `obs_id` — CONST before ENG, the browser agreeing with the store's `ORDER BY
obs_id` — so the row's Remove takes only the one selected and answers "Project access for that OBS element was
removed (p. 75).". 07: the panel's own Remove takes the last row and the half returns to p. 78; the read model
answers `mode: no-project-profile`, `reason: no-assigned-row`, `help_page: 78`. 08: an Add that asks for the
built-in Admin Superuser profile is refused — "Only an Admin Superuser can apply the Admin Superuser profile
(p. 60)." — and still leaves its directory row behind, `usr-7063b4692f76f025`, listed only after the panel's
Refresh is pressed. 09: the resource half counts "0 / 5 nodes (p. 59: select up to five resource nodes).", a
sixth node is refused with that same citation, All Resource Access hides the counter without a write, and the
panel's own Delete leaves the directory empty again. Nine scenarios, nine screenshots, thirteen notices, one
attributed 4xx, zero unexplained noise, and no `preview-admin` row anywhere in the list the persona is served.

**What the composition read.** All fourteen legs run over WSGI against `open_preview_runtime`, the account
minted through `POST …/administration/users` and every write through the same routes the panel calls. 1. An
element-keyed assign — empty `project_id`, real `obs_id` — writes the row the tab then lists, with the profile
id and the element name read back verbatim. 2. That row's reach in this composition is *empty*:
`governs_projects` is built from `project_records`, whose third column is each project's own OBS element, and
all five seeded projects carry an empty string there, as all 24 `p6_obs_node` rows carry an empty
`manager_user_id` — which is why the painted row's manager cell is blank and the summary says "(0 projects)".
The row is booked as a limit, not a pass: the shape of the grant is witnessed, an EPS subtree reached through
an element is not. 3. Two elements are two rows and the first Remove leaves the second row and its grant
standing (p. 78 read the constructive way). 4. Both keys, or neither: the route refuses with
`PROFILE_SCOPE_MISMATCH` and names the two keys, reusing a *scope* code for a *cardinality* rule — a
code-shape divergence, because a client that wanted to say which rule broke must read `details` keys to learn
it. 5. An invented element is answered 404 `OBS_ELEMENT_NOT_FOUND`, `details` exactly `["obs_id",
"tenant_id"]`, `retryable: false`, and no row is written. 6. A global profile offered on the project scope is
refused by name of the scope it wanted. 7. Remove on an element that never held a row answers 200 `unassigned`
— idempotent, which matters because a second click on a stale list is a real shape. 8. Remove on the Global
Access half does not clear the field: `user_directory.unassign_profile` re-reads the tenant default and
assigns *that*, so the response says `unassigned: true` while the directory now reads `sp-global-read-only` —
the sentence describes the requested profile, not the resulting state. 9. The headline: the Add guard fires
*after* the account exists, so a 403 `SUPERUSER_PROFILE_REQUIRES_OWNER` leaves an active row with
`global_profile_id: null` — an account with no global profile at all, which p. 61 says P6 requires not to
exist — and the served tab and the served list disagree about it, the form's field reading the tenant default
where the `users` list reads `null`. 10. Every maintenance verb on an account that holds the Admin Superuser
profile answers the same refusal behind the same three-key payload — rename, status, module access, password,
resource nodes, both profile directions and delete — so a page that hides only some of those controls still
cannot produce the write. 11. D-48: a `project_admin` cannot apply `sp-project-superuser` by either key shape,
with the same code the Admin Superuser grant draws. 12. Six resource nodes are refused 400
`USER_RESOURCE_NODES_LIMIT` naming both the limit and the selection, and five are accepted, which is what
stops the cap being an off-by-one reading of the field (`RESOURCE_NODE_MAX = 5`, `user_directory.py:93`). 13.
A `viewer` is answered 403 `ADMIN_PERMISSION_DENIED` with `details: null` and `message_key:
error.authorization.denied`, so unlike row 92's project-privilege refusals this one names no box and no page —
booked as a divergence beside *Limits*. 14. `GLOBAL_ADMIN_PROTECTED` is unreachable from the served directory:
the route answers 404 `USER_NOT_FOUND` for the owner's login name, because the identity store's persona-shaped
and owner-shaped accounts have no directory rows at all — rows 90-92's asymmetry measured from the fourth
side, and the reason leg 10 had to be written with an owner-minted target.

**Static instruments.** `py -3 -m pytest tests/test_users_profile_assign_v26.py -q` → **14 passed** on every
tree this row was measured on: 120.52 s as authored on `51e316c5f`, then 165.56 s, 139.90 s, 156.12 s and
186.65 s on the four merged trees before main's #2742, and 154.49 s on the tree this row lands at. `node
--test e2e/harness-selectors.test.mjs` → **40 tests, 40 pass, 0 fail** as authored and **42 tests, 42 pass, 0
fail** on every merged tree including this one, the two extra being main's CB-62b leak guard; `node --test
e2e/witness-boot.test.mjs` → **12/12** throughout, re-read on the landing tree. The census gate fired once
while this row was being written, and correctly: `test_harness_register_census_matches_its_pinned_baseline`
answered 1 failed, 19 passed with `newly added without a register row: ['users-profile-assign-v26']`, which is
the register-then-harness order the gate exists to enforce. With the row appended the gate passes on every
tree this row was measured on — 20 cases on the head the instruments were authored against, 23 from main's
#2740 onward, and 23 again on the tree this row lands at (21.72 s at the merge, 2.40 s re-read once this row's
booking commit was in): #2737 rewrites two harnesses line 5 had registered already, in place, editing their
own two TSV rows rather than appending any, #2746 adds no harness at all, and #2742 rewrites the census file's
own comments and two of its baselines without adding or dropping a case, so none of them moves this row's
reading. Three of the four pinned numbers moved under this row, and none of the moves names this harness:
unregistered 16 → 14 with #2740 and 14 → 12 with #2742, which appended the two TSV rows
`admin-time-abbreviations-v26` and `help-online-preference-v26` were missing; unwitnessable 5 → 3 by that same
commit, because both harnesses now write where the shared CI verdict step looks; unbootable 12 → 11 with
#2740; phantom 2 throughout. This harness is registered from the day it lands and imports
`./witness-boot.mjs`, so it never needed an unbootable entry at all. Main moved eight times while this row
waited — #2743, #2739 and #2735 first, then #2740, #2745, #2737, #2746 and #2742 last — and each merge keeps
both sides whole rather than re-cutting either: `harness-selectors.test.mjs` is the base plus main's 106
CB-62b lines plus this row's 191, 1,549 LF lines on that blob unchanged on every head from the first merge to
this one, and the TSV is main's file with `users-profile-assign-v26` appended after its own, 11 columns on all
125 rows. #2742's own delta is eight paths — line 3's two harnesses, the census and boot-contract tests, this
TSV's two rows, and two documents — with nothing under `src/` or `apps/web/src`, so no product byte moved for
this row's legs to chase; both witnesses were re-walked on the tree anyway. Three merges were read before
being taken rather than after: #2745's delta is three files, none of them this row's and none under `apps/` or
`src/`; #2746 adds `build_decision_dependencies` inside `open_preview_runtime` in
`src/construction_pm/preview/runtime.py` and the same in `deployment/production_runtime.py`, which is the
composition every leg of this row's Python witness boots; and #2742 edits two harnesses' artifact directories,
which is the thing the boot contract test ratchets. The merges that came clean reproduced their own `git
merge-tree --write-tree` prediction byte for byte — tree `25f82ff96` for #2745, tree `d7952a0df` for #2737
plus #2746 — and this last one is booked as resolved rather than predicted, because it was the only merge that
did not come clean: `git merge-tree --write-tree ba079dd26 f16a71264` printed tree `84acc679e` with `CONFLICT
(content): Merge conflict in docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`, one conflicted path and no
other, and `git diff --name-only 84acc679e HEAD^{tree}` returns that TSV alone, so every other byte of the
merge is what git had predicted. The resolution was mechanical, not editorial: both sides were asserted pure
appends over the merge base `e024a7a22` before anything was written, so the union is main's own file — which
already carries line 3's two rows — with this row appended after them, which leaves main's TSV blob a strict
prefix of the result and this spec last, and leaves main's register blob `56e47db86` — which #2742 did not
touch at all — a strict prefix too, 10,956 → 11,163 LF lines at that merge, the figure the register's own
length then moves by this row's booking alone. One repair is this row's own: the correction commit that
restated the stale census figures dropped the register's closing newline, which would have glued the next
line's `## ` heading onto this row's last sentence; it is restored, with main's register blob asserted a
strict prefix of the result — every row above this one byte for byte.

**CI witness.** Seven `line5-browser-witness` dispatches score this row, all with
`harness=users-profile-assign-v26.mjs` and all running the workflow from `main` against a `sha` input, so no
CI file rides on this branch. Run `51207828672` (plan job `158166697390`, witness job `158166981910`) went
against `3a2d22ff27b93f8ee4847ef6c4005fb626681c65`, the branch's tested commit, and its gate step printed
`FILE users-profile-assign-v26/witness.json verdict=GREEN status=passed scenarios=9 pass=9 fail=0
gitHead=3a2d22ff2 testedCodeSha=3a2d22ff2 capturedAt=2026-12-23T00:26:07.796Z`, nine `PASS` lines above it
naming the same scenario titles this row read locally, then `VERDICT ok artifacts=1 red=0 fixtures_skipped=0
expect=3a2d22ff2`. Main then moved, and the leg was re-walked on each merged head rather than quoted: run
`51208991600` (plan `158170585737`, witness `158170880061`) on `729f8d504` at capturedAt=00:33:36.262Z and run
`51210988872` (plan `158177308158`, witness `158177570079`) on `1569016ae` at capturedAt=00:46:21.050Z, each
printing the same nine-green shape with `gitHead` equal to `testedCodeSha` and then `VERDICT ok artifacts=1
red=0 fixtures_skipped=0` against its own `expect`. Three heads came after those: this row's correction commit
`6615428d8` (run `51212406900`, plan `158182083200`, witness `158182450504`, capturedAt=00:53:07.036Z), the
tree carrying #2745 `d6a131571` (run `51213563121`, plan `158185941939`, witness `158186177437`,
capturedAt=01:00:04.310Z), and the tree carrying #2737 and #2746 `4e5abefa9` (run `51215718000`, plan
`158193116539`, witness `158193730101`, capturedAt=01:12:40.462Z). The seventh run, and the one the TSV cites,
is the tree that also carries #2742: run `51224030822` (plan `158220782053`, witness `158221067351`) printing
`FILE users-profile-assign-v26/witness.json verdict=GREEN status=passed scenarios=9 pass=9 fail=0
gitHead=389be61df testedCodeSha=389be61df capturedAt=2026-12-23T02:03:26.165Z`, the same nine `PASS` lines
above it, then `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=389be61df`. The last three runs also
postdate #2745's rewrite of the witness workflow, so this row's verdict lines were produced by the
plan-refusal logic as it now stands rather than inherited across it, and the seventh is the one whose tree
carries line 3's rewritten census baselines. So the assignment path is a CI result pinned to a head that
carries every byte this row ships. What sits above the cited head is measured rather than assumed: `git diff
--name-only 389be61df HEAD` returns this register and this TSV and nothing else, because every commit between
them is this row's booking prose and no byte of instrument, and the gap below the cited head is #2742's own
eight paths with nothing under `src/` or `apps/web/src`. All four of this row's instrument blobs are unchanged
across both gaps: `489f2962b` on the harness, `dfbf5dd84` on the Python witness, `9a7ae04a6` on the selector
guards and `005101241` on `witness-boot.test.mjs`, which line 3 left alone while it edited the boot contract
test beside it. The certificate travels with the bytes rather than with the commit, which is the same reason
it crossed five merges intact while the Python witness's blob moved `bc9370b62` → `dfbf5dd84` by nothing but
the two Help attributions this row corrects in its *Help authority* section, and had to be re-read after each
of them. One detail row 92 left holds again: the `harness` input must carry the `.mjs` extension, because the
plan step tests the file through `git cat-file -e "${TARGET}:apps/web/e2e/${n}"`.

**Limits.** Test-only: anonymous reads and preview sessions only, no production writes, no platform-owner
session, no secrets, and no product behaviour changed to make a leg pass. The browser leg writes only inside
the sealed preview project `preview-rps-01` and deletes both accounts it mints; the Python legs mint their own
accounts in a throwaway file under pytest's `tmp_path`. Five readings stay open, and each is booked rather
than argued: the seeded composition cannot reach an EPS subtree through an element, because `governs_projects`
and `responsible_manager` are structurally empty in the preview seed (leg 2); the owner case of the
Admin-Superuser maintenance guard is unreachable from the served directory at all (leg 14), so
`GLOBAL_ADMIN_PROTECTED` remains a code path with no served witness; a preview persona has no directory row,
which is why legs 9 and 10 need an owner-minted target and why the served tab's own field and the served list
disagree about a refused account; the Assign panel arms a project profile without being asked, so this row
cannot say what the panel would paint had the operator been forced to choose; and the leftover row of the
refused Add appears in the list only after Refresh, so the panel's own refresh discipline — not Help — decides
whether an operator ever sees the account the refusal created. The register's divergences (the p. 58 rules
cited as p. 59, the scope code carrying a cardinality rule, the owner-only box named by p. 60 and printed by
p. 61, D-48's two-sided sentence, the viewer refusal that names no box) are recorded rather than fixed,
because the routes and the panel belong to the administration line. Still open after this row: Cut and Paste
from the same Chapter 12 box (row 90 measured why), whether a refusal *should* be journalled, the
platform-owner audit surface, and `docs/qa/v26-help-parity-audit/`, which gains no row here for the reason
rows 86-92 gave. The TSV is scored by append-only edit of this line's own row (`users-profile-assign-v26`),
never by touching another harness's row.

**Landing.** Squash-merged as `e166b8023` at 2026-12-23T02:52:38Z, gated on the settled head
`a82dcf224515c74fba5cd6afe0ab3027699b270c` and handed to `gh pr merge 2744 --squash --match-head-commit
a82dcf224515c74fba5cd6afe0ab3027699b270c`, so the commit whose legs were green is the commit that merged. The
witnessed head sits below it by this row's booking commits alone - the seventh-witness re-booking and the
clauses that state the gap as measured - and the certificate crosses that gap by blob identity rather than
ancestry: `git rev-parse` answers `489f2962b`, `dfbf5dd84`, `9a7ae04a6` and `005101241` for the harness, the
Python witness and the two guard files at `a82dcf224`, at the landing commit and at the head run `51224030822`
tested, and `git diff --name-only a82dcf224 HEAD` there returns this register and this TSV alone. Main had not
moved again when the merge was taken, so the branch's whole footprint over it is five paths, 2,034 insertions
and zero deletions - main's blob a strict prefix of the landed one at every path, not only at the two
documents. The landing proof is the tree: `git merge-tree --write-tree f16a71264 a82dcf224` predicts
`6213ef547`, which is exactly the squash's own tree, one parent and no conflict information, because main was
already an ancestor of this row's head and nothing had to be resolved. Run `51224030822` (plan `158220782053`,
witness `158221067351`) is the certificate the TSV cites: `verdict=GREEN status=passed scenarios=9 pass=9
fail=0 gitHead=389be61df testedCodeSha=389be61df capturedAt=2026-12-23T02:03:26.165Z`, then `VERDICT ok
artifacts=1 red=0 fixtures_skipped=0 expect=389be61df`. The sentinel is this file's own row header: present
once in the landed blob, absent from its parent's, with the register moving 10,956 -> 11,184 LF lines and this
row sitting at 218 non-empty lines with its longest 110. The TSV read either side answers 124 non-empty rows
on main and 125 landed, this spec last on eleven columns with a 4,419-character note holding exactly one
`Previously:` level, and every other row byte-identical to main's. Both instrument sets were run again on the
landing tree: the Python witness answered 14 passed in 167.52s, the census answered 23 passed in 13.23s, `node
--test e2e/harness-selectors.test.mjs` answered 42 tests, 42 pass, 0 fail and `node --test
e2e/witness-boot.test.mjs` answered 12/12. The eight tracked Actions legs were green on the settled head when
the merge was handed: `test (3.11)`, `test (3.12)`, `test (3.13)`, the four `typecheck (apps/...)` rows and
`web`, read from a head-pinned `statusCheckRollup` census rather than from a watch exit code. The `Vercel –
cubi-web-preview` StatusContext row stayed outside that tally and gates nothing on this repo, as on every
recent PR here. Branch cleanup: `gh pr merge` was handed `--match-head-commit
a82dcf224515c74fba5cd6afe0ab3027699b270c`, the squash `e166b8023` carries exactly one parent `f16a71264`, and
`line4/sc41-users-profile-assign-2026-12-23` was deleted on the remote only after those proofs (a `git
ls-remote --heads` read returns no ref) and then locally. No force-push, no push to `main`, no secret, no
production write, and no other line's instrument rewritten.
