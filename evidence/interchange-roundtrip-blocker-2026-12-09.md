# Interchange Round-Trip Functional Validation — BLOCKER

**Date:** 2026-12-09  
**Status:** ❌ UNVERIFIED — Authentication blocker  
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

### Missing Test Account on Production

Per project memory (`reference-deployed-e2e-requirements.md`):
> "production URL known (`-*-git-main-*`); **only missing piece is test account on prod**, registered as awaiting owner approval; do not remove from registers"

Per project memory (`cubi-baseline-dialogs-2026-12-09.md`):
> "E2E harness local only; **deployed-app E2E awaiting owner-provided test account on production**"

### What This Means

1. **No test account exists** on the deployed production runtime
2. **No credentials have been provided** by the owner
3. **Cannot authenticate** without real user credentials
4. **Cannot obtain CSRF tokens** without an authenticated session
5. **Cannot execute real import/export** without authentication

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

To complete functional validation:

1. **Owner provides test account** on production:
   - Email address
   - Password
   - Tenant/project scope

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
- Test account on production (awaiting owner approval)
- Authentication credentials
- CSRF token handling

**Do not claim "interchange functional validation succeeded"** — it has not been executed.

The only proven fact is that the routes are mounted and reject unauthenticated requests correctly.

---

**Witness prepared by:** CUBI automated probe  
**Blocker registered:** 2026-12-09  
**Status:** Awaiting owner-provided test account on production
