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

## 2027-01-01 — the build moved to `d882de7fb`, the گزارش node went fully green, and F-8 narrowed to the persistence layer

Deployed identity: `GET /api/health/ready` answers `schema.version` 79 / `tables` 189, which is only
possible from migration steps 77-79 (`deployment/migrations.py:2556-2582`), so the origin serves
`d882de7fb` (#2935). My project `l4walk3-1798720028` survived that deployment: wbs 2 rows, activities
1 row, relationships 0 (measured, `walk-d882de7fb.json`).

**Correction to the 2026-12-31 section, owed to whoever reads it next.** That section attributes the
snapshot 500 to the route's own `except (TypeError, KeyError)` arm. That is wrong, and the envelope
proves it: that arm calls `self._error(500, "INTERNAL_ERROR", "error.internal")`, which returns
`{"code","retryable","message_key","available_actions"}` — exactly what `/p6/codes` answers (measured
again at 03:31:09.397Z, `t6zd8-1798774279286-525fe354e79a`). The snapshot, summarize and expenses
failures answer `{"code": "INTERNAL_ERROR"}` and nothing else, i.e. `deployment/production_web.py:505-507`,
the bare `except Exception:` that prints `traceback.print_exc()` and never reaches the route's arms.
F-9 and F-8 therefore have **different producers**, and every bare-envelope 500 is guaranteed to have
written a traceback. Same section, second correction: it treats the null activity dates as evidence of
F-8's reach. `GET /p6/activities` now reads A-100 back with `duration_value "5" working-day`,
`status "Not Started"`, `record_revision 1` and `actual_start`, `actual_finish`, `expected_finish`,
`planned_finish` all null — the first three are progress fields this account never wrote, so their
nulls describe my data, not the defect. The only defensible statement is the weak one: no schedule
output exists because no snapshot has ever published.

**F-8 is not a request-shape, permission or seeding problem.** Three hypotheses were tested and two
died. (a) Optional headers: `Idempotency-Key`, `X-Request-Id`, or both — still 500 at 03:47:56.537Z,
03:47:57.190Z and 03:47:57.764Z (`lt5w9-…5580`, `hctg7-…22cd`, `jm2bn-…f1ff`); `publish()` accepts both
as `None` (`p6_schedule_snapshot_publication_api.py:181-191`). (b) Permissions: the settings write is
guarded by the same `_require_schedule_permission(…, Permission.PROJECT_SCHEDULE)`
(`p6_schedule_snapshot_publication_api.py:58-80,119`) and it returned 201 on this project minutes
before, so the privilege exists. (c) Seeding: this project had no calendar and no settings row, which
is the difference between it and the platform's own acceptance test. It was seeded with exactly the
bodies that test uses (`tests/integration/test_engineering_acceptance_postgres_live.py:272-386` on this
commit, with `schedule_options` built by the server's own
`project_schedule_settings_repository._schedule_options_payload`, 27 fields): `POST /p6/calendars` → 200
`CAL-L4-SEED@v1`, `record_revision 1`, `schedulable true` (03:53:00.640Z, `28nvd-…021`);
`POST /p6/schedule/settings` → **201** (03:53:01.272Z, `jdrrs-…96de`) and `GET` reads it back 200 with
`mode DATE_BASED` and the calendar bound (03:53:01.851Z). With both rows stored, the snapshot still
answers the same bare 500 (03:53:02.402Z `jj7cn-…54e`, and again 03:55:05.268Z `zbhcz-…717`). What is
left: `schedule_snapshot_publisher.py:140-144` already converts `TypeError/ValueError/ArithmeticError`
into a caught `ScheduleSnapshotPublicationError`, and the route also catches `TypeError/KeyError`
(`http/project_lifecycle_routes.py:3998`), so the escaping type is neither of those classes — it comes
from inside `with self.transaction_manager.transaction()` as a database/driver error or an
`AttributeError` from a composed dependency, which is exactly what the traceback names. Line 1 owns it;
the freshest ids to pull are 03:53:02.402Z and 03:55:05.268Z.

**گزارش is now proven end-to-end on Preview, with real persisted rows — it does not depend on F-8.**
`POST /p6/summarize` is broken (below) but the report path is not: `POST /api/projects/<pid>/reports`
with an `Idempotency-Key` created `L4-RPT-1` at 03:43:57.244Z (200, `record_revision 1`), `GET` read it
back (03:43:57.818Z), `POST …/reports/L4-RPT-1/run` returned `run_id RUN-L4-RPT-1-1` with
`row_count 1` and the real row `{"activity_id":"A-100","name":"Activity A-100","activity_type":"Task
Dependent","status":"Not Started"}` (03:43:58.357Z), `GET …/runs` listed it (03:43:58.920Z),
`GET …/runs/RUN-L4-RPT-1-1` re-read the same row (03:43:59.475Z), and both exports returned real
documents: CSV 200 with the labelled header line `"Activity ID,Activity Name,Activity Type,Status,Actual
Start,Expected Finish"` and the data row (03:44:00.001Z), XLSX 200 as a genuine zip stream (03:44:00.552Z).
Replaying the create with the same idempotency key returned the same definition (03:44:01.378Z); a
second subject worked the same way (`L4-RPT-2`, subject `resources`, create 03:44:01.909Z, run 200
`row_count 0` — the project has no resources). Concurrency and lifecycle were then exercised on the
same definition: a stale `PUT` with `expected_revision 99` refused `409 REPORT_REVISION_CONFLICT`
(03:45:28.725Z), the correct `PUT` advanced `record_revision` 1 → 2 (03:45:29.252Z), the next run bound
`report_revision 2` (03:45:29.777Z), and both definitions deleted cleanly (`{"deleted": true}` at
03:45:30.326Z and 03:45:30.875Z), leaving `reports: 0` — the project holds no leftovers. The served
catalogue offers three subjects with 8/7/8 fields (`activities`, `resources`, `risks`). Two contract
notes for the owning line: `parameters` must be a **list** of bindings on the definition
(`report_parameters.py:200-215`) but a **dict** of values on the run (`http/project_lifecycle_routes.py:7246-7253`),
and `POST /reports` without an idempotency key refuses `400 REPORT_IDEMPOTENCY_KEY_REQUIRED`
(03:34:23.529Z) — both are intent, recorded not filed.

**Two new failures, filed with their causes.** *F-16*: `POST /api/projects/<pid>/p6/summarize` answers
the bare-envelope 500 for every body this origin's own contract allows — valid catalogue fields at
03:34:21.889Z (`8dnl9-…2616`) and 03:47:56 (independent attempts), empty body at 03:34:22.743Z
(`tbk92-…edec`), and again after the calendar+settings seeding at 03:55:02.903Z (`55tdc-…5b03`). The
handler's declared input is only `contract_version`, `scope`, `starting_wbs_id`
(`summarize.py:992-1006`), so this is not a probe artifact, and it is a **second independent root for
زمان‌بندی output**: summarize does not read a snapshot, so fixing F-8 will not make the Summary Service
answer. Owner: the schedule/summary line (2/5). *F-17*: `GET /api/projects/<pid>/p6/expenses` answers
the same bare envelope with no query (03:31:08.149Z `nrtqv-…97ba`, 03:34:24.654Z `xxgcd-…60dd`,
03:55:03.629Z `96pxc-…e13`), with `?activity_id=A-100`, and with `?wbs_id=SUB-A`; the handler has no 500
arm at all, only `except (TypeError, ValueError, ArithmeticError) → 400 P6_EXPENSE_REQUEST_INVALID`, so
like F-8 the exception escapes to the catch-all. This is the costs surface that PR #2934 (`0245e62b0`)
bound to the identity costs tab hours earlier, so it goes to that author with the read-back that
`GET /p6/cost-accounts` and `GET /p6/financial-periods` answer 200 — the register reads around it work,
the expenses read does not.

**Three probes retracted, so nobody chases them.** `GET /p6/schedule` (03:55:04.761Z),
`GET /p6/comparisons/latest` (03:56:59.315Z) and `POST /p6/earned-value/summary` (03:56:58.746Z) all
answered `404 ROUTE_NOT_FOUND`, and none of those three paths exists anywhere in the deployed tree —
they were my inventions, not unwired doors. Correct-by-design; nothing filed.

**The baseline → earned-value chain is one F-8 fix away and refuses honestly.** `POST /p6/baselines/capture`
for a new `BL-L4B` returned `404 BASELINE_CAPTURE_SCHEDULE_SNAPSHOT_MISSING` (03:56:56.512Z,
`h8nkf-…a9b8`), `GET /p6/baselines` is `[]` (03:56:57.107Z), and `GET /p6/baselines/summary` answers the
role table with all four roles null (03:56:57.668Z). After last week's `POST /p6/financial-periods/batch`
seeded 12 monthly periods, `POST /p6/earned-value/periods` no longer complains about periods; it now
refuses `EVM_BASELINE_ACTIVITIES_EMPTY:BL-L4B` (03:56:58.199Z) — accurate, since nothing can populate a
baseline without a published snapshot. One wording nit for the EVM owner: that code says the baseline's
activities are empty while its `message_key` says `error.p6.baseline.not_found` and the baseline list is
indeed empty, so a nonexistent id and an empty baseline are reported with one mixed signal.

**Leveling has no run verb on this build, and that is a scope question rather than a crash.**
`GET /p6/level-resources` answers 200 `{"kind":"level_resources_catalogue", …}` (03:55:05.814Z,
`5mgm7-…84f9`) and the settings read it needs now works, but `POST /p6/level-resources` answers 405 and
`/p6/level-resources` is the only leveling path in the deployed HTTP layer
(`http/project_lifecycle_routes.py:3722-3731`). The client matches: `Shift+F9` / Tools ▸ Level Resources
resolves to `dialog.level-resources` (`apps/web/src/workspace-desktop-shell.ts:2069,3671`) and its own
test states the dialog's job is "to read the leveling catalogue"
(`apps/web/src/workspace-desktop-shell.test.ts:1392`). So Tools ▸ Level Resources can show a plan but
cannot apply one through this origin; whether applying is in this release's scope belongs to the
leveling owner, and it is recorded here as a question, not as a defect.

F-9, F-11 and F-12 were re-checked on `d882de7fb` and are unchanged: `/p6/codes` 500 (platform
envelope, `retryable true`), `/ai/actions/tools` 404 with `/ai/actions/proposals` 403 (both now fast,
~0.5 s), and the authenticated `/workbench/` and `/app` pages never reached an interactive state inside
the bounded waits. `VERIFIED_ON_PREVIEW` stays **BLOCKED**, now on F-8, F-9, F-11, F-12, F-14, F-15,
F-16 and F-17, with the reports chain explicitly **not** part of that blocked set.

## 2027-01-01 (UTC) — F-8's fix landed as step 85, then the whole Preview origin went 503 (F-18)

Two things happened since the previous section, and the second one outranks every open finding because
it takes the acceptance target away from all six lines at once.

**F-8's fix is on `main`.** `gh api repos/…/pulls/2928` answers `state=closed merged=true` with
merge commit `16cff4d8dc10e1c48d0fd98376fe1d237b3ac94f`, title "fix(line-4): F-8 snapshot schema
convergence + F-9 code list + F-11 AI-action authority". `origin/main` had moved 36 commits past the
merge base `583be9b52` while that branch was being carried, so the migration step this section first
numbered 80 lands as **step 85 `resource-assignment-progress-columns`**, after 83
`update-progress-register` and 84 `constraint-register`. The registry tail and the step name are read
from `src/construction_pm/deployment/migrations.py`; the F-8 root cause it repairs —
`psycopg.errors.UndefinedColumn: column "remaining_units" does not exist` — is documented in that
file's own initializer comment, which is what makes the fix readable later.

Read-back on `99aacccea`, run locally rather than inferred from the merge: the two path-claim gates
that the merge had to re-derive are green (`tests/test_key_matrix_check.py -k path_claims` → 2 passed,
39 deselected in 26.58 s), the whole re-pinned migration-registry set is green
(`tests/test_migrations_admin_categories.py`, `…_ai_action_idempotency`, `…_baseline_registers`,
`…_baseline_current_source`, `…_change_claim_register`, `…_summary_register`,
`…_mcp_project_selection_register`, `…_resource_assignment_progress_columns` plus
`tests/test_ai_credit_sharing.py` → 147 passed, 2 skipped in 19.01 s), and the boot-safety pair
(`tests/test_production_runtime_boot_ddl.py`, `tests/test_production_runtime_construction.py` → 8
passed in 35.00 s) passes on this tree. A note for anyone re-running those here: 24 files under
`tests/` import the `tests` package by name, so `py -I` (isolated mode, which implies `-P` and drops
the working directory from `sys.path`) turns collection into `ModuleNotFoundError: No module named
'tests'`. Plain `py -m pytest` is the correct invocation; the red that produced was mine and it was an
artifact.

Because `main`'s registry now carries steps 77-85, `/api/health/ready`'s `schema.version` is once again
a usable build-identity marker — it was not on `d882de7fb`, where `migrations.py` was byte-identical
across six commits and only behaviour markers could tell builds apart.

**F-18 — the origin stopped serving anything at all.** First measured 2027-01-01T21:50:24Z:

| path | status | body | seconds |
| --- | --- | --- | --- |
| `/api/health/live` | 200 | `{"status": "ok"}` | 0.77 |
| `/api/health/ready` | 503 | `{"status": "not_ready", "code": "CONFIGURATION_REQUIRED"}` | 0.62 |
| `/` | 200 | 5,127-byte HTML | 0.71 |
| `/login` | 200 | 22,313-byte HTML | 0.61 |
| `/workbench/` | 503 | 133-byte "CUBI Unavailable" page | 0.48 |
| `POST /api/session` | 503 | `CONFIGURATION_REQUIRED` | 0.62 |
| `POST /api/projects` | 503 | `CONFIGURATION_REQUIRED` | 0.66 |

Fourteen further `/api/health/ready` probes between 21:52:51Z and 21:58:18Z, twenty seconds apart, all
answered the same 503, so this is not a cold start or a one-request blip. The acceptance chain aborted
at its fourth leg: login, session read and project create were all refused, which means F-8's fix, F-16
and F-17 remain *unmeasured on a live build* — not fixed and not still broken. The walker for that
chain is kept out-of-tree with the rest of the scratch harnesses.

The producer is small enough to name exactly. `_unavailable()` in `apps/web/api/index.py:83-94` is the
only thing in the entrypoint that emits `CONFIGURATION_REQUIRED`, and it answers 200 on
`/api/health/live` while 503-ing everything else — which is precisely the observed signature. On a
canonical-Preview deployment (`CUBI_PREVIEW_USE_CANONICAL_DATABASE` set, non-production) that handler
is reached from `apps/web/api/index.py:122-131` in exactly two ways: the runtime import failed, or
`get_runtime()` raised. The fixture-Preview path would instead say `PREVIEW_UNAVAILABLE`
(`apps/web/api/index.py:105-115`), so the flag is still set and the opt-in is intact.

What `get_runtime()` can raise before touching the database is enumerated by
`ProductionSettings.from_environment` in `src/construction_pm/deployment/production_runtime.py:466-504`:
`CONSTRUCTION_PM_DATABASE_URL_INVALID` when neither `CONSTRUCTION_PM_DATABASE_URL` nor the Supabase
integration's `POSTGRES_URL_NON_POOLING` yields a `postgresql://` DSN, `CUBI_DATABASE_POOLER_HOST_INVALID`,
`CUBI_DATABASE_POOLER_SOURCE_INVALID`, `CONSTRUCTION_PM_SESSION_SECRET_MISSING` when the CSRF secret is
shorter than 32 characters, and `CONSTRUCTION_PM_PUBLIC_ORIGIN_INVALID` when the public origin is not
`https://`. No connection is opened in that function, and the local tree passes its boot pair, so the
shape of this outage is a deployment-configuration loss on the current Preview deployment rather than a
code regression on `main`. The likely first suspect is the DSN, because the Supabase Vercel integration
republishes `POSTGRES_URL_NON_POOLING` per deployment and this section's own Step 2 table lists
`CONSTRUCTION_PM_DATABASE_URL` as the app-specific override.

Two consequences worth stating plainly. First, whoever restores the Preview deployment needs the
Vercel function log line, because the entrypoint prints the exception type there
(`apps/web/api/index.py:129`) and never puts it in the response — from outside, a missing DSN, a short
session secret and a bad pooler host are indistinguishable. Second, that is a standing observability
gap rather than a one-off: the four messages above are configuration-key names, not secrets, and a
readiness body that carried the reason would have turned this investigation into one `curl`. It is
recorded here as a referral to whoever owns the entrypoint, not fixed under this line, because the
file is shared by other lines' work.

**F-12's transport explanation is withdrawn; the bundle does arrive.** On 2027-01-01T04:xxZ I recorded
full-body static responses stalling on this origin: `GET /dist/main.bundle.js` declared
`Content-Length: 6788882` and delivered 39,214 bytes in 150 s, and a repeat attempt reached 310,229
bytes in 585.60 s (529 B/s) before `curl: (56) Recv failure: Connection was reset`, while `Range`
requests for the same file ran at 125-146 KB/s. That asymmetry does **not** reproduce on the build now
deployed, so it was not the mechanism and must not be quoted as such. Measured at 2027-01-01T21:59Z:
the file declares `Content-Length: 6791301` with `Accept-Ranges: bytes`, a full-body `GET` completed —
6,791,301 bytes in 4.85 s, 1,368.2 KB/s, byte count equal to the declared length — and a `Range` request
for `bytes=0-262143` answered 206 with 262,144 bytes in 0.96 s (265.5 KB/s). Full-body delivery is
faster than the ranged request here, which is the opposite of the earlier reading. One of my own paths
in that earlier evidence was also wrong: I probed `/dist/styles.css`, which answers 404 with a 79-byte
body because the served page references `/styles.css` — my invention, not a missing asset.

What survives from F-12 is therefore narrower and still real: a single 6,791,301-byte bundle is worth a
code-splitting ticket on its own terms, and #2927's boot-state claim is still unverified *in a browser*
— but nothing about that is explained by transport any more, and the remaining blocker for checking it
is F-18, since the static layer serves fine while every `/api/*` route refuses.

`VERIFIED_ON_PREVIEW` moves from "blocked on eight named defects" to **blocked on F-18 alone** for as
long as the origin answers 503; F-8, F-9, F-11, F-14, F-15, F-16 and F-17 stay open but re-measurable
the moment the deployment boots, and F-12's transport numbers are unaffected by this outage because
they were taken from static asset requests.

## 2027-01-02 — F-17's cause proven from the code, corrected as registry step 86, and the F-8 branch closed

F-17 was the `500 {"code":"INTERNAL_ERROR"}` that `GET /api/projects/<pid>/p6/expenses` answers on the
deployed build. It is now explained without a live probe, because the whole defect is visible in the
tree. `PostgresP6ExpenseRepository.initialize()` and `cost_expense_store._HELP_COLUMNS:85-88` both name
`vendor` and `auto_compute_actuals`, and both `get` and `list` select those two columns. Those columns
arrived with COST-001 (`a2ed959c8`, #2672) *inside the stores' own schema bodies* — and `p6_expense` was
recorded by step 24 (`cost-expense-register`) long before that. A database already through step 24 never
re-runs it, so the deployed register is missing the pair, every read that names `vendor` raises
`psycopg.errors.UndefinedColumn`, and the route's `(TypeError, KeyError)` handler does not catch it, so
`production_web.py:505-507` answers the bare envelope. This is the same drift class as F-8's step 85:
a body change without a registry version. Fresh databases and CI databases get the new shape, which is
why the live pack stayed green over a broken live route.

The correction is `MigrationStep(86, "expense-register-cost-columns", 1, ...)` at the registry tail,
which delegates to the two stores' own additive DDL rather than restating it — no new CREATE, no
`_harden_tables` call, because step 24 already created and hardened both relations. The new test file
pins the step's shape (additive only, no `UPDATE`/`DELETE`/`DROP`/`TRUNCATE`/`COMMIT`), its single
registration at the current version, and both converge legs on a ledger connection; the integration leg
in `tests/integration/test_cost_expense_register_postgres_live.py` rebuilds `p6_expense` in its step-24
shape inside one transaction, measures the `UndefinedColumn` the route hits, runs the step, and confirms
the reads answer and the row count is untouched — then rolls back, so the deployment's own register is
left exactly as it was found.

Carrying the tail from 85 to 86 touched far more pins than the first sweep found, and the forms worth
naming are the ones a numeric search misses: `PRODUCTION_STEPS[-1].name == "..."` tail-name claims,
full-registry and successor **name** lists that must grow one element beside their version lists, and
`PRODUCTION_STEPS[-1].version == _STEP_VERSION + N` arithmetic. Two of those classes produced 24 local
failures after the first pass; all are repaired in the same commit as the step.

**The F-8 fix branch is closed as superseded, not merged.** `fix/line4-f9-postgres-code-list` (worktree
`cubi-l4-f8fix`, tip `60c3aafbc`) carried F-8's step-85 correction, F-9's proposal-grant rule and F-11's
tools route. The four source files it changed — `deployment/migrations.py`,
`deployment/production_runtime.py`, `http/project_lifecycle_routes.py`, `p6_code_repository.py` — are each
byte-identical to `origin/main` when compared tip-to-tip, which is the positive test that a squash merge
otherwise hides (`git cherry` calls those commits not-upstream precisely because squashing changes the
patch-id). Everything else the branch still differs on is content `main` has since rewritten: the
branch's `fill_down_routes.py` is 112 lines against `main`'s 715 behind `d66708b48`, and the pin
re-derivations are there in squashed form. The branch therefore holds nothing `main` needs; it is kept on
disk, branch and worktree both, for the audit trail rather than deleted.

That same comparison says something about F-14: `main` now carries a served fill-down family
(`d66708b48 feat(fill-down): run Help's Edit > Fill Down against a served family`), so F-14's "dead
wiring" referral is probably already answered on `main` — but it stays unmeasured, like F-8/F-9/F-11/F-16
and F-17, until the origin boots again.

**F-18 is still the only blocker to the live chain.** Re-measured on the same origin at
2027-01-01T22:46:05Z (`/api/health`) and 22:46:12Z (`/api/projects`): both `503
{"status": "not_ready", "code": "CONFIGURATION_REQUIRED"}`. Nothing in this section changes with a
restored deployment except that F-17 then becomes *measured* instead of *proven from source*, which is
why the acceptance walk stays ready to run rather than being run blind.
