# Interchange Round-Trip Functional Validation — BLOCKER

> **Superseded on 2026-12-09 (§"Missing Test Account" below is stale).** A live
> read-only probe proves two E2E accounts exist on the deployed runtime and
> authenticate (`POST /api/session` → 200, roles readable). The blocker is no
> longer credentials: `GET /api/projects` returns `{"projects":[]}`, so the test
> tenant has no project to import into or export from, and the owner's
> 2026-12-09 decision forbids creating one in production. See
> `evidence/production-blocker-witness-2026-12-09.md` for the transcript. The
> UNVERIFIED conclusion of this file still stands; only its cause is corrected.

**Date:** 2026-12-09  
**Status:** ❌ UNVERIFIED — no project reachable for the authenticated test tenant  
**Deployment:** https://cubi-web-preview-fugjuoxyk-foroughichamshir-7811.vercel.app

---

## What Was Attempted

Real functional round-trip validation of interchange API:
1. Import a small XER file via POST `/api/projects/{project}/p6/interchange/XER_PROJECT/import`
2. Read back created records via GET/SELECT
3. Export the same project via POST `/api/projects/{project}/p6/interchange/XER_PROJECT/export`
4. Verify output file content matches input
5. Record 200/201 status codes, created IDs, and record counts

## What Blocked This

### Authentication Requirement

The interchange API requires:
- **Authenticated session** (session cookie `cp_session`)
- **Valid CSRF token** (cookie `cubi_csrf` + header `X-CSRF-Token`)
- **Authorized user** with PROJECT_WRITE permission

### Missing Project On The Test Account (cause corrected 2026-12-09)

This section originally read "No test account exists on the deployed production
runtime / No credentials have been provided by the owner". The live read-only
probe recorded in `evidence/production-blocker-witness-2026-12-09.md`
contradicts that: accounts `test-e2e-20261209` and `test-e2e-20261209b` exist,
were provisioned through the product's own Admin create path, and log in with
HTTP 200 (`roles`, `tenant_id`, `user_id` and an expiry all readable from
`GET /api/session`). What the authenticated tenant is missing is a **project** —
`GET /api/projects` → `{"projects":[]}` — and creating one in production is not
authorized by the owner's 2026-12-09 decision.

### What This Means (items 1-3 corrected 2026-12-09)

1. ~~**No test account exists** on the deployed production runtime~~ — **false**;
   two E2E accounts exist and authenticate (probe §1).
2. ~~**No credentials have been provided** by the owner~~ — **false**; the
   credentials are held in `%USERPROFILE%/cubi-e2e-secrets`.
3. ~~**Cannot authenticate** without real user credentials~~ — **false**;
   `POST /api/session` → 200 with `cp_session` issued.
4. **No project belongs to the authenticated test tenant**, so there is no
   scope to import into or export from; creating one in production is
   unauthorized.
5. **Cannot execute the real round-trip on production data** for that reason —
   not for lack of authentication.

## What Was Actually Proven

The previous witness (`evidence/interchange-and-app-routes-witness-2026-12-09.md`) proved:
- ✅ Routes are mounted (403 CSRF_ORIGIN_MISMATCH, NOT 404)
- ✅ Auth middleware is engaged
- ✅ /app routes are valid (302 redirect, NOT 404)

This is **route existence proof**, NOT functional validation.

## What Remains UNVERIFIED

❌ **Real import execution** — no test account, cannot POST with auth  
❌ **Record creation** — cannot verify activities/projects/datasets are created  
❌ **Real export execution** — cannot POST with auth to export  
❌ **Round-trip integrity** — cannot verify output matches input  
❌ **Status codes 200/201** — only observed 403 (CSRF rejection)  
❌ **Created IDs and counts** — no records created without auth  

## What Would Be Needed

To complete functional validation (item 1 corrected 2026-12-09 — accounts and
login already work, see `evidence/production-blocker-witness-2026-12-09.md`):

1. **Owner grants one project scope** to an existing E2E account, either by
   giving it read access to an existing project or by approving a project
   creation inside tenant `test-e2e-20261209b`:
   - Email address — already provisioned
   - Password — already held outside the repo
   - Tenant/project scope — **this is the missing piece**

2. **Authentication flow**:
   - POST to login endpoint with credentials
   - Receive session cookie (`cp_session`)
   - Receive CSRF cookie (`cubi_csrf`)
   - Extract CSRF token for header

3. **Real round-trip test**:
   - Create small XER file (5-10 activities)
   - POST import with auth + CSRF
   - Expect 200/201 with created record IDs
   - GET/SELECT to verify records exist
   - POST export with auth + CSRF
   - Expect 200 with encoded document
   - Decode and verify content matches input

4. **Evidence to record**:
   - HTTP status codes (200/201, not 403)
   - Created activity/project IDs
   - Record counts before/after
   - Export file content preview
   - Round-trip lossless verification

## Conclusion

**This band is UNVERIFIED.**

The interchange API routes exist and are reachable (proven by 403 responses), but real functional round-trip validation cannot be completed without:
- A project the authenticated E2E tenant may use (owner approval; accounts and credentials already exist)
- Nothing else on the authentication side — session and CSRF handling are proven working

**Do not claim "interchange functional validation succeeded"** — it has not been executed.

The only proven fact is that the routes are mounted and reject unauthenticated requests correctly.

---

**Witness prepared by:** CUBI automated probe  
**Blocker registered:** 2026-12-09  
**Status:** Awaiting owner-provided test account on production
