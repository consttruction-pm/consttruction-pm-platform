# Deployed-production E2E blocker — read-only witness (2026-12-09)

**Matrix line:** `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`
**Status:** ❌ UNVERIFIED on the deployed app — blocker is *project data + write
authorization*, **not** credentials.
**Probe policy:** read-only. Owner decision 2026-12-09, item 6: "the production
blocker is registered with a read-only witness only; creating a new project or
inserting test data in production is forbidden."

## 1. Probe transcript (live, 2026-12-09T14:39:07Z → 14:39:37Z)

Target: `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`
(the `git-main` alias, i.e. whatever commit of `main` is deployed). Script:
`prod_probe.py`, parked outside the repository at
`%LOCALAPPDATA%/cubi-park/pg-e2e-2026-12-09/prod_probe.py`; raw transcript in
`prod-probe-witness.log` beside it. The script issues `GET` requests plus the
single login `POST`; no production write is attempted, and no credential,
cookie value or DSN password is printed.

| # | call | result |
| --- | --- | --- |
| 1 | `GET /api/health/live` | **200** `{"status":"ok"}` |
| 2 | `GET /api/health/ready` | **200** `{"components":[{"healthy":true,"name":"database"}],"schema":{...},"status":"ready"}` |
| 3 | `POST /api/session` (E2E account) | **200** — session issued |
| 4 | `GET /api/session` | **200** — identity readable |
| 5 | `GET /api/projects` | **200** `{"projects":[]}` |

Health detail from call 2: database component healthy, schema **version 47**,
**141** tables, drift **policy `report`**, `structural: []`,
`recorded_hash == current_hash == 3033b2e33fef22cd`. One non-blocking
**checksum** drift row is reported: migration `project-lifecycle` version 5,
recorded checksum `fd930754ba53` vs registry checksum `31e9fec9fa71`. It is a
checksum-of-file mismatch under a report-only policy — the structural ledger
and the schema hash agree, and every request above succeeded. Registered here
because it is a fact of the deployed runtime, not because it blocks anything.

Identity detail from calls 3–4 (test account provisioned through the product's
own Admin create path, tenant `test-e2e-20261209b`):

```
user_id   usr-b2f8488a1dbf6b36
tenant_id test-e2e-20261209b
roles     ["planner","test_user","viewer"]
expires   2026-12-10T02:39:20.530112+00:00
cookies   cp_session issued (Path, SameSite, Max-Age)
```

## 2. What this changes about the earlier blocker text

`evidence/interchange-roundtrip-blocker-2026-12-09.md` (same date, written
before the account existed) stated:

> 1. **No test account exists** on the deployed production runtime
> 2. **No credentials have been provided** by the owner

Both lines are **superseded by the transcript above**: two E2E accounts exist
(`test-e2e-20261209`, `test-e2e-20261209b`), authentication works, roles are
readable, and the deployed app answers 200 on the authenticated read paths. The
remaining gap is narrower and different in kind — see §3.

## 3. The precise blocker

`GET /api/projects` returns **200 with an empty list** for both E2E tenants.
The deployed runtime therefore has *nothing to read and nothing to write* on
the authenticated surface, and the owner's decision forbids the one action
that would change that (creating a project or seeding test data in production).
Consequently these remain UNVERIFIED *on the deployed app*:

- functional interchange round-trip (import → read-back → export → compare),
- baseline dialogs / inactivation against the deployed runtime,
- schedule snapshot publication and the schedule query over deployed data,
- any witness whose evidence is a record count rather than an HTTP status.

None of them is blocked by code, routing, authentication, or the schema. All
of them are blocked by the absence of a project the probe is allowed to touch.

## 4. Where the same paths *are* verified

The equivalent chains run against the isolated local environment, on the
dedicated Postgres test DSN (`cubi_e2e_test` @ `127.0.0.1:5433`, DSN held in
`%USERPROFILE%/cubi-e2e-secrets/pg-test.env`, password never echoed) and the
SQLite preview runtime. Numbers recorded on
`docs/workspace/evidence/baseline-inactivation-question-2026-12-09/summary.md`
§4/§6: **555 Postgres-live tests, 0 failed** net, plus the 3/3 baseline
inactivation witness and the 26-test operationalization chain. Environment
isolation is proven by the DSN itself (separate cluster, port 5433, separate
role and database, throw-away schema per test) — no write from any of these
runs can reach the deployed app.

## 5. What would unblock the deployed line (owner-side, minimal)

Either of these is sufficient, and both respect the read-only rule:

1. **Grant the E2E account read access to one existing project** in the owner's
   account. That alone upgrades every read-side witness (activity count, WBS,
   relationships, baseline list, snapshot summary) to VERIFIED on the deployed
   app, with no production write.
2. **Explicitly approve** creating one project inside the E2E tenant
   `test-e2e-20261209b` so the write-side chains (interchange round-trip,
   snapshot publication) can run there.

Until one is given, this line stays UNVERIFIED by decision, and this file is
the witness.

---

**Registered:** 2026-12-09 · probes: 14:39:07Z–14:39:37Z UTC
**Production writes performed:** none.
