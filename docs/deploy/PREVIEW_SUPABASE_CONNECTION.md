# Preview → Supabase connection runbook

This is the exact procedure to point the CUBI Vercel **Preview** deployment at
the existing Supabase project and prove the full chain: login → project → save →
form → assistant proposal → approval → logout → re-login → restore.

It does **not** create a database, copy data to a new project, or reset
anything. The target is the existing reference database.

## The immutable target

| Fact | Value |
| --- | --- |
| Supabase project | `CUBI-Platform-Core-DB` |
| Project ref | `pbgosszuzemljgoccppk` |
| Region | Frankfurt (`eu-central-1`) |
| Vercel project | `cubi-web-preview` (`prj_E1psnPyPs9doA82oZ4OcmiIqarle`) |
| Vercel root directory | `apps/web` |
| Target environment | Vercel **Preview** (Production only with separate approval) |

Prohibited: a second Supabase project, a parallel test database, a local
database presented as success, deleting or resetting the current database,
changing existing rows without a backup/migration plan, or committing a DSN,
password, session secret or service-role key.

## Baseline rows to preserve

Before any change, record these counts. They must not decrease.

| Table | Expected baseline |
| --- | --- |
| `knowledge_source` | 9 |
| `knowledge_topic` | 353 |
| `knowledge_card` | 360 |
| `knowledge_audit` | 9 |
| everything else | 0 |

```sql
-- read-only, run in the Supabase SQL editor
select 'knowledge_source' as tbl, count(*) from knowledge_source
union all select 'knowledge_topic', count(*) from knowledge_topic
union all select 'knowledge_card',  count(*) from knowledge_card
union all select 'knowledge_audit', count(*) from knowledge_audit;
```

Take a logical backup before the first migration. From a machine that holds the
DSN (never from this repository):

```bash
pg_dump --no-owner --no-privileges --schema=public \
  "$CONSTRUCTION_PM_DATABASE_URL" > cubi-core-db-$(date +%Y%m%dT%H%M%SZ).sql
```

## Step 1 — build the connection string

The runtime uses `psycopg` and needs TLS. Two Supabase endpoints work:

- **Session pooler** (recommended for this runtime), port `5432`:
  `postgresql://postgres.<ref>:<password>@aws-0-eu-central-1.pooler.supabase.com:5432/postgres?sslmode=require`
- **Direct connection**, port `5432`:
  `postgresql://postgres:<password>@db.<ref>.supabase.co:5432/postgres?sslmode=require`

Do not use the transaction pooler on port `6543` unless prepared statements are
disabled. The runtime keeps a small per-instance connection pool and psycopg
prepares statements after repeated use, which a transaction pooler does not
guarantee across requests.

Set `connect_timeout` via `CONSTRUCTION_PM_DB_CONNECT_TIMEOUT` (default 10s) and
keep `CONSTRUCTION_PM_DB_POOL_SIZE` low (1–2) for serverless.

## Step 2 — set Vercel Preview environment variables

In the Vercel project → Settings → Environment Variables, add these for the
**Preview** scope only (Production is out of scope without explicit approval):

| Name | Value |
| --- | --- |
| `CONSTRUCTION_PM_DATABASE_URL` | the DSN from Step 1 (marked *Sensitive*) |
| `CONSTRUCTION_PM_SESSION_SECRET` | ≥ 32 random chars: `python -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `CONSTRUCTION_PM_PUBLIC_ORIGIN` | the exact preview origin, e.g. `https://cubi-web-preview-git-<branch>-<team>.vercel.app` |
| `CONSTRUCTION_PM_DB_POOL_SIZE` | `2` (optional) |
| `CONSTRUCTION_PM_DB_CONNECT_TIMEOUT` | `10` (optional) |
| `CONSTRUCTION_PM_DB_SCHEMA` | leave unset for the real `public` schema (optional; only used to isolate test schemas) |
| `CUBI_AI_ENABLED` | `1` only if a server-side provider is configured (see Step 6) |
| `CUBI_AI_ACTIONS_ENABLED` | `1` to allow proposals/execution |
| `CUBI_AI_REQUIRE_DISTINCT_APPROVER` | `1` to require a second human approver |

`CONSTRUCTION_PM_PUBLIC_ORIGIN` must match the host the browser actually opens.
A mismatch makes login and every mutation return `403 ORIGIN_MISMATCH` by
design. Vercel branch previews get a unique host per branch, so set the origin
for the branch you will test, or promote a fixed preview alias.

Do not set `CONSTRUCTION_PM_INSECURE_COOKIES`; it is ignored on HTTPS.

## Step 3 — deploy the preview

1. Push the branch and let Vercel build, or redeploy with the new variables:
   `vercel --preview --cwd apps/web` (or trigger Redeploy in the dashboard after
   changing env vars — existing deployments do not pick up new values).
2. Record the **Deployment ID** and the **Preview URL** from the deployment.
3. Confirm the function sees configuration:

```bash
curl -sS "https://<preview-host>/api/health/live"
# {"status":"ok","schema":null}   (or schema omitted)

curl -sS "https://<preview-host>/api/health/ready"
# 200 {"status":"ready","components":[{"name":"database","healthy":true}],
#      "schema":{"version":15,"tables":94,"drift":null}}
```

The runtime applies pending migrations on first request through
`initialize_production_schema`, records them in `cubi_schema_migration`, and
reports the ledger version and table count in readiness. A first cold start on
an empty schema applies 15 steps and creates 94 tables. Re-running applies
zero steps.

If readiness returns `503 not_ready` with `database` unhealthy, the DSN, TLS
mode, network allow-list or password is wrong. If it returns
`schema.drift`, read the next section before proceeding.

## Step 4 — apply migrations explicitly (optional but preferred)

Applying at startup is safe and repeatable, but running it once from an
operator machine makes the first failure visible without a cold-start timeout:

```bash
export CONSTRUCTION_PM_DATABASE_URL='postgresql://…?sslmode=require'
PYTHONPATH=src python scripts/provision_workspace.py init
# prints: schema ready
```

This runs the same versioned registry. It is additive: `CREATE TABLE IF NOT
EXISTS`, `ALTER TABLE … ADD COLUMN IF NOT EXISTS`, no `DROP`, `TRUNCATE` or
`RESET`. The knowledge tables and their rows are untouched.

## Step 5 — provision the real test tenant

```bash
# real admin
PYTHONPATH=src python scripts/provision_workspace.py user \
  --tenant cubi-acceptance --email owner@example.com --roles project_admin \
  --display-name "Acceptance Admin" --password-stdin < /secure/password.txt

# real project with the curated field registry and layout
PYTHONPATH=src python scripts/provision_workspace.py project \
  --tenant cubi-acceptance --project-id acceptance-project \
  --name "Acceptance Project" --member owner@example.com --seed-presentation
```

Then create the planner and viewer memberships through the real API (or the
Enterprise organization-access routes), not by editing rows. The acceptance
needs Admin, Planner and Viewer roles to prove permissions.

## Step 6 — configure the assistant (optional, needed for P0-G)

The assistant is server-only and HTTPS-only. Providers are configured by
environment, never in the browser:

| Name | Purpose |
| --- | --- |
| `CUBI_AI_ENABLED` | instantiate the OpenAI-compatible provider |
| `CUBI_AI_BASE_URL` | provider base URL (HTTPS) |
| `CUBI_AI_API_KEY` | provider key (Sensitive) |
| `CUBI_AI_MODEL` | model name |
| `CUBI_AI_ACTIONS_ENABLED` | enable proposals and execution |
| `CUBI_AI_REQUIRE_DISTINCT_APPROVER` | forbid self-approval |

Without a provider the deterministic planner still runs; the assistant returns
an honest `BLOCKED`/`PARTIAL` capability instead of a fabricated answer. Do not
claim AI verification until a real model response is observed.

## Step 7 — verify the deployment

Run the evidence script. It is read-only by default and never prints secrets:

```bash
python scripts/verify_preview_runtime.py \
  --base-url "https://<preview-host>" \
  --email owner@example.com \
  --password-stdin \
  --project-id acceptance-project \
  --out preview-evidence.json < /secure/password.txt
```

Add `--write` to also create one risk and one AI proposal (it never approves or
executes them). The script checks, in order: liveness, readiness with schema
version, login, `GET /api/session`, `GET /api/projects`, project open, workspace
read v2, risks, AI proposals, organization form templates, knowledge coverage,
optional writes with read-back, logout `204`, revoked session `401`, re-login,
and project restore. Exit code 0 means every required check passed; a recorded
`BLOCKED` capability does not fail the run.

Then run the manual browser journey on the same origin:

1. Open `/login`, sign in as the admin.
2. Create or open the acceptance project.
3. Add a WBS node and an activity; reload and confirm it persisted.
4. Design a form, submit it, review and approve it (Planner → Admin).
5. Ask the assistant for an activity proposal, approve it, execute it.
6. Log out, sign in again in the same or a new browser, and confirm the
   project, activity, form approval and audit history are intact.
7. Sign in as Viewer and confirm writes return `403`; sign in as another tenant
   and confirm the project is invisible.

## Drift policy and rollback

- Default drift policy is `report`: a legacy database may legitimately differ;
  readiness still succeeds and the structured drift summary is logged.
- Set `fail` only after an audit confirms the expected fingerprint, so a real
  structural change stops readiness instead of being ignored.
- A migration failure aborts the whole bootstrap transaction; no partial step
  is recorded in the ledger.
- Rollback of schema is by restoring the `pg_dump` taken in the baseline step.
  The ledger is append-only; never edit it by hand.

## Counts after acceptance

Re-run the baseline query. Expected additions: identity users/sessions for the
acceptance tenant, one organization and memberships, one project with WBS,
activities, relationships, calendar, assignments, baseline, one or more forms
and submissions, one or more risks, AI proposals and their audit events. The
four knowledge counts must remain exactly 9 / 353 / 360 / 9.

## External blockers (what cannot be done from this sandbox)

This environment has **no Supabase credentials and no Vercel token**. It cannot
read the reference database, set its environment variables, deploy a Preview,
or observe the deployed origin. Therefore:

- Migration registry, storage adapters, security and the full save/restore
  chain are verified on a **real local PostgreSQL 14** with disposable schemas
  (`tests/integration/test_cubi_database_operationalization_postgres_live.py`,
  12 tests).
- `VERIFIED_ON_SUPABASE` and `VERIFIED_ON_PREVIEW` remain **BLOCKED** until an
  owner runs Steps 1–7 above and returns the deployment ID, preview URL,
  readiness payload and `preview-evidence.json`.

No part of this runbook requires a code change: the deployment becomes live as
soon as the environment variables are set and the preview is redeployed.

## 2026-12-30 — measured from this sandbox against the served origin (OFFICIAL_PREVIEW)

Earlier rows in this file recorded that the sandbox could not observe a deployed
origin. That sentence is superseded for the HTTPS surface: the origin below was
reached over the network and every figure here is a response it returned on
2026-12-30, not a local runtime. What this sandbox still cannot do is read the
database directly, so the baseline counts above remain unverified here.

Served entry: `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`
— the one canonical Preview URL `AGENTS.md` names. The retired short alias
`cubi-web-preview.vercel.app` answers `404` on `/api/health/live` (measured, 79-byte
edge `NOT_FOUND`), which is the same stale-alias condition the 2026-11-20 notes
already booked; reassigning it is a hosting action, referred onward.

| Read | Result |
| --- | --- |
| `GET /api/health/live` | `200 {"status":"ok"}` — 1.17 s cold, 0.55 s warm |
| `GET /api/health/ready` | `200 status ready`, `database healthy`, pool `live 1 / max 2`, `schema.version 74`, `tables 180`, `migration.applied 0`, `head_reached true` |
| readiness drift | `policy report`, `revision_open 1`, one entry `project-lifecycle` registry rev 2 against recorded rev 1, `settled false`, `objects_status manifest_unrecorded`, `structural []`, body/checksum hashes matching |

The readiness shape (a live pool, a ledger version, 180 tables) is the canonical
PostgreSQL runtime, not the fixture-backed Preview adapter — the fixture runtime
reports the component `demo-database` instead of `database`.

Identity and authorization legs, run through the HTTP surface with an account
minted by `POST /api/signup` (that endpoint is the documented self-service door and
`production_web.py:548` routes it):

| Leg | Result |
| --- | --- |
| `POST /api/signup` | `201`, roles `["viewer"]`, own tenant, 12-hour session |
| `POST /api/session` / `GET /api/session` | `200`, `cp_session` and `cubi_csrf` issued |
| `GET /api/projects` | `200`, zero visible to a fresh tenant |
| `POST /api/projects` with a valid CSRF header | `403 AUTHORIZATION_PERMISSION_DENIED` |
| `POST /api/projects` without a CSRF header | `403 CSRF_TOKEN_INVALID` |
| `POST /api/session` with a foreign `Origin` | `403 ORIGIN_NOT_ALLOWED` |
| wrong password / short password / duplicate name / invalid name | `401 AUTHENTICATION_FAILED` / `400 PASSWORD_TOO_SHORT` / `409 USERNAME_TAKEN` / `400 USERNAME_INVALID` |
| read or open another tenant's project id | `403 PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`, including for an id that does not exist |
| `DELETE /api/session` → old token → re-login | `204` → `401 SESSION_NOT_FOUND` → `200`, same user, tenant and roles |
| `GET /api/knowledge/coverage`, `GET /api/forms/organization/templates` | both `200` |

The chain stops at project creation, so the project-scoped half this runbook exists
to prove (WBS, activities, relationships, schedule, save/restore, form approval,
assistant proposal) is still unmeasured on the served origin, and
`VERIFIED_ON_PREVIEW` stays **BLOCKED** — now for a code reason, not a network one.
The refusal is a Pro-User rule that the served decision cannot reach, referred to
the line that owns project creation; when it lands, the next leg is exactly:

```bash
python scripts/verify_preview_runtime.py \
  --base-url https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app \
  --email <pro-user-name> --password-stdin --create-project --write \
  --out preview-evidence.json
```

### The same account walked in a real browser on the same origin

The legs above are HTTP-client results. They were repeated inside a served page (1280x677
viewport) because the acceptance criterion is what a user actually sees. Screenshots were not
obtainable — the host reported `NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`, no visible surface was
attached — so every figure here is page text or a network status read from that same page.

| Step in the served page | Measured |
| --- | --- |
| open `/login?next=/workbench` | `200`, `<html lang="fa" dir="rtl">`, title `CUBI Workspace — ورود`, one `h1` (ورود), `#cp-login-username` + `#cp-login-password`, buttons `ورود` / `ثبتنام` / `گذرواژه را فراموش کردهاید؟`, language combobox with ten locales |
| submit that form with the Pro-User account | `POST /api/session` `200`, page lands on `/workbench/`, title `CUBI · میزکار شخصی` |
| identity block on the workbench | user `de6c9e45-…`, organization `c8da83b2-…`, roles `viewer`, session end printed as `۱۰ دی ۱۴۰۵، ۱۰:۱۸`; the page's own `GET /api/session` → `200` `roles: ["viewer"]` |
| Engineering environment card | copy ends `برای این حساب مجاز نیست` and the card holds **no** link or button; `GET /app/` from that page follows a redirect back to `/workbench/` (final `200`, 1510-byte redirect body) |
| Enterprise environment card | offers `ورود به محیط` → `/cubi/enterprise/dashboard` `200`, which mounts and renders its Persian navigation and portlet grid |
| in-page `POST /api/projects` with the page's own `cubi_csrf` cookie | `403 AUTHORIZATION_PERMISSION_DENIED`, `retryable: false`, `message_key: error.authorization.denied`, 409 ms — so the blocker is not an artifact of a hand-rolled HTTP client |
| password panel | reveal opens the three entries, `GET /api/account/password` → `200` `{"policy_enabled": true, "source": "admin_preferences", "limits": {"min_length": 8, "max_length": 20, "requires_digit": true, "requires_letter": true}}` |
| change with a wrong current password | `POST /api/account/password` `403` and the panel prints `رمز عبور فعلی درست نیست.` in its `data-state="error"` readout — a sentence, not a bare code |
| `خروج` | page lands on `/login`, `GET /api/session` → `401 SESSION_REQUIRED` |
| sign in again in the same page | back on `/workbench/` with the same user, same tenant, same `viewer` role |

Two refusals on this path are correct and are written down so they are not re-filed as bugs: the
workbench entitlement probe `GET /api/admin/dashboard` answers `403` for an account that is not the
tenant owner by design (`apps/web/src/personal-workbench.ts:709-731`), and a viewer reading the
audit trail gets `403 AUTHORIZATION_DENIED`.

The browser pass added one failure that the HTTP probes could not see, and it is on the Enterprise
surface rather than the Engineering one: the dashboard's own boot fires `GET
/api/enterprise/notifications?limit=50` and `GET /api/enterprise/approvals` and the page records
both as failed loads. Probed on the same session, `tasks` answers `200`
(`cubi-enterprise-task-list.v1`) while `notifications`, `approvals`, `risks` and `dashboards` all
answer `{"code": "ROUTE_NOT_FOUND"}`. The middleware that defines those kinds exists
(`src/construction_pm/enterprise_workbench_http.py:49-77`, class at `:811`) but the canonical
runtime composes only the knowledge, global-administration, enterprise-task and AI-workbench layers
(`src/construction_pm/deployment/production_runtime.py:2642-2677`). Until that surface is mounted,
the dashboard's project-scoped portlets can only ever render `No accessible project.`, which is why
this section changes no code and is referred to the line that owns the Enterprise surface.

`VERIFIED_ON_PREVIEW` therefore stays **BLOCKED** on two separate code reasons — the Pro-User
project-creation refusal above and the unmounted Enterprise workbench surface — while the identity,
session, permission, tenant-isolation and password-policy halves of the chain are now proven against
the served origin in a real browser as well as over HTTP.

## 2026-12-31 — the blocker lifted: the same chain walked to completion on the served origin

The sentence above is superseded for the first of its two reasons. PR #2918 merged on `main` as
`3d070d8f70ad248699c01c996bc825284380f035`, and the served origin redeployed: `GET /api/health/ready`
now answers `schema.version 75` with `migration.applied 1` and `applied_versions [75]`, where the
pre-merge build reported `74` and `applied 0` — that ledger move is how this run knows the box is
serving the build that contains the fix rather than a stale deployment.

`POST /api/projects` answers `201` now, and the project-scoped half this runbook exists to prove ran
end to end over HTTPS against the canonical origin, in a throwaway project on this tenant:
`open 200` → WBS root `201` + child `201` → activities `A-100`/`A-200` `201` → FS relationship `200`
→ `control-room read 200` with the scope headers → `logout 204` → revoked session `401` → re-login
`200` → and after that real logout the same session reads back **2 WBS nodes, 2 activities, 1
relationship**. Every figure is a response status from `scripts/verify_preview_runtime.py
--create-project --write` (exit 0, `required_failures: 0`) and from the same walk; nothing here is a
local runtime. In the served page, the Engineering card that used to read `برای این حساب مجاز
 نیست` now offers `ورود به محیط`, all four API-created projects appear under «پروژههای مجاز», and
`/app?project=…&view=live` no longer redirects back to `/workbench/`.

Three legs of that walk still fail, and they are product failures rather than client mistakes:
`POST /p6/schedule/snapshots` answers `500 INTERNAL_ERROR` on four attempts across three projects
(the route's only 500 arm is `except (TypeError, KeyError)` in
`src/construction_pm/http/project_lifecycle_routes.py:3998`, and `schedule_snapshot_publisher.py:140`
already converts the other error families into a 400, so a `KeyError` escapes on the durable
runtime), which is what keeps baseline capture at `404 BASELINE_CAPTURE_SCHEDULE_SNAPSHOT_MISSING`;
`GET /p6/codes` answers `500 INTERNAL_ERROR` (`retryable: true`) on three attempts; and
`POST /ai/actions/proposals` answers `403 AI_TOOL_NOT_PERMITTED` for a session whose own
`open` context says `project_level: "write"`, `is_project_owner: true` and which created an activity
by REST one second earlier. The schedule and code-register refusals are referred to the line that
owns that runtime, the assistant-permission one to the AI-action owner.

Two apparent failures in the first pass were **this runbook's own probe being wrong** and are
recorded so the next reader does not repeat them: `/p6/earned-value` and `/p6/earned-value/periods`
are POST-only (`project_lifecycle_routes.py:12474`, `:12591`), so the `404 ROUTE_NOT_FOUND` a GET
probe sees is the verb, not a missing route — sent as POST with `baseline_id` and `currency` they
answer `400 EVM_DATA_DATE_INVALID` and `404 EVM_FINANCIAL_PERIODS_EMPTY`, both real read-model codes.
A baseline capture without `expected_revision` answers `400 BASELINE_CAPTURE_REVISION_INVALID`, which
is the documented field set working.

`VERIFIED_ON_PREVIEW` stays **BLOCKED**, now on the schedule/code-register/assistant failures above,
on the unmounted Enterprise surface, and on one client-side observation this sandbox could not get
past: the Engineering window printed its `WORKSPACE_STARTUP_SLOW` panel (`apps/web/src/main.ts:9818-9820`
shows it when `bootstrap.start()` has not resolved within 20 s) and then stopped answering every
tab-bound automation operation, while the workbench tab in the same browser answered instantly — so
the boot stall is inside the client, not a refused read, and the WBS tree was never confirmed to
render in the real UI from this host.

## 2026-12-31 (second pass) — re-measured on the build `main` now ships, and two new defects

`main` moved again: PR #2920 (the line 2/5 Dissolve family plus the seeded Admin Users directory)
merged at 09:32:17Z as `3aefe9b1c`. #2920 adds no migration, so the readiness fingerprint is
unchanged (`schema.version 75`, `tables 180`, `migration.applied 0`, `applied_versions []`) and
deployment identity had to be proven behaviourally instead: `POST /api/projects/<pid>/p6/activities/
A-200/dissolve` now answers its own `p6-activity-dissolve.v1` contract rather than
`ROUTE_NOT_FOUND`, which is only possible if `build_dissolve_routes(...)` is composed into the
served runtime. On this build `POST /api/projects` is still `201` for a `viewer`-role owner session,
so the F-1 fix from #2918 holds.

Four legs that were never reachable are now green and are recorded as proven, not assumed. The
leveling log answers `200` on list and catalogue and refuses a `POST` (append-only surface). The
forms surfaces all answer `200` — `/api/projects/<pid>/forms/overview`,
`/api/forms/organization/templates`, `/api/projects/<pid>/forms` — with **zero** templates in the
organization library, so the design → submit → approve journey still has no fixture on Preview.
**Edit ▸ Dissolve works end to end**: dissolving the middle activity of `A-100 → A-200 → A-300`
returned `200` with `created_relationships: [REL-DISSOLVE-REL-L4-R1-REL-L4-R2]`, removed the two
originals, created the rejoin link `A-100 > A-300 FS 0 working-day` with `retain_lag: true`, and that
graph survived a real `DELETE /api/session` + re-login. The audited cascade delete also holds:
`DELETE /p6/activities/A-300` with `X-Confirm-Dependencies: true` returned `200` and
`removed_rows: {relationship_master: 1, activity_wbs_assignment: 1}`. Read back after re-login: 2 WBS
nodes, `A-100` only, no relationships.

Three referred failures reproduce unchanged, because the files that answer them are byte-identical
between `3d070d8f7` and `3aefe9b1c` (verified with `git diff`, then measured rather than assumed):
`POST /p6/schedule/snapshots` `500 INTERNAL_ERROR` (5 attempts across 4 projects), `GET /p6/codes`
`500 INTERNAL_ERROR retryable: true` (4 attempts), and the assistant surface — `POST
/ai/actions/proposals` `403` after 9.1 s, `GET /ai/actions/tools` `404` after 16.9 s. Stored
activities read back with `expected_finish`, `planned_finish` and `remaining_start` all `null`, which
means every schedule output on this path is strictly downstream of the snapshot failure rather than an
independent defect.

Two new defects are filed here for the first time. **F-14**: fill-down is dead wiring — the canonical
`POST /api/projects/<pid>/p6/activities/fill-down` answers `404 ROUTE_NOT_FOUND` and the bare
`/p6/activities/fill-down` prefix answers an HTML `404`, while `src/construction_pm/http/
fill_down_routes.py` hardcodes `BackendScope("default", "default", 1)`, an anonymous planner, an
unconditional `501 NOT_IMPLEMENTED`, and an `{"error","message"}` body instead of the platform
`{"code", …}` envelope; nothing in the composed runtime mounts it, so the feature has no reachable
door. **F-15**: the dissolve route forwards the *project* revision from `POST /open`
(`context.revision = 0`) as the engine's per-activity `expected_revision`, and
`p6_activity_operations.py:170-184` rejects anything `< 1`; because
`activity_dissolve_api.py:152-162` maps `P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED` but not
`P6_ACTIVITY_EXPECTED_REVISIONS_INVALID`, that refusal collapses into
`P6_ACTIVITY_DISSOLVE_DELETE_REFUSED` with an empty detail. Sending the activity's own
`record_revision` succeeds, so the contract is reachable — but a correct-looking call fails
uninformatively, which is what the shell does today.

The single real-browser pass on this build corrected one instrument assumption and one candidate
finding. Login is genuinely proven through the page itself: after `form.requestSubmit()` the tab
navigated to `/workbench/` (`CUBI · میزکار شخصی`) and a later navigation to
`/app?project=l4walk3-…&view=live` (2.9 s) no longer bounced to `/login`, so the browser session is
accepted for the project the HTTP chain built. `/login` ignores `?next=` by documented design
(`apps/web/login.html:463-466`), so a deep link cannot survive sign-in — recorded as intent, not
filed as a defect. What initially looked like an inert sign-in button was **this harness's synthetic
click, not the product**: three clicks on the submit button produced no fetch through an in-page
`window.fetch` wrapper, and a control click on the purely client-side "forgot password" toggle
produced zero events in a document-level capture-phase listener while `form.checkValidity()` was
`true`, so no pointer event reaches the page at all; the same handler drives `fill` values correctly
(`u.length=15`, `p.length=20`). `automation.listNetworkRequests` / `listConsoleMessages` also returned
`total = 0` on a page whose `performance.getEntriesByType('resource')` listed four loaded
subresources, so an empty observer log proves nothing here — the fetch wrapper and the resource
entries are the only trustworthy signals in this environment.

F-12 reproduces and is now worse-bounded: on the authenticated build, every tab-bound operation on
both `/workbench/` and `/app` timed out at the 15 s host cap — a minimal `() => location.href` with
`waitForStableDom: false` and `dialogAction: 'accept'`, and a `jpeg` screenshot at quality 40 — while
`tabs.list()` answered in milliseconds and `tab.close()` in 60 ms. A final trivial read **104 s** after
the `/app` navigation completed still hit the cap, so the page never became interactive inside two
minutes, and no menu, table row or startup panel could be read. F-13 (English copy inside the Persian
shell) therefore remains **unmeasurable** on this build rather than fixed: the login page and the
workbench title were correct Persian, and the panel that carries the offending copy is behind the
stall. `VERIFIED_ON_PREVIEW` stays **BLOCKED** on F-8/F-9/F-11/F-12 plus F-14/F-15, with the client-side
boot stall as the only gate that cannot be worked around from the wire.
