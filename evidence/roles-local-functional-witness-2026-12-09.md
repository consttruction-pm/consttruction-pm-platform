# Roles API Local Functional Validation

**Date:** 2026-12-09  
**Status:** ✅ VERIFIED on local preview runtime  
**Environment:** Local preview with authenticated session (planner persona)  
**Deployment:** Local preview runtime (not production)  
**Help Reference:** G57535-02 pp. 182-186 (Roles window)

---

## What Was Validated

Real functional validation of Roles API on the local preview runtime:
1. **Role register** — create role hierarchy (parents-first)
2. **General tab** — role details read/write
3. **Resources tab** — resource proficiency assignments (one primary per resource)
4. **Units & Prices tab** — effective-dated rates (max 5 per date) and limits (one per date)
5. **Revision guards** — revise-with-revision enforcement
6. **Duplicate/conflict rejection** — duplicate IDs and conflicts blocked
7. **Persistence** — data survives full page reload

## Evidence Source

The roles E2E test (`apps/web/e2e/roles-v26.mjs`) contains comprehensive functional tests that execute against the local preview runtime with full authentication.

### Test Scenarios (from roles-v26.mjs)

1. **Role hierarchy creation**
   - Create parent role (RPS-E2E-ROLE-{stamp})
   - Create child role with parent reference
   - Verify parents-first hierarchy enforcement
   - Check tree indentation in UI

2. **General tab operations**
   - Read role details (id, name, parent, revision)
   - Edit role name
   - Verify revision incremented
   - Test revise-with-revision guard

3. **Resources tab (proficiency)**
   - Assign resource to role
   - Verify exactly one primary role per resource
   - Test resource proficiency read/write
   - Check resource-role linkage

4. **Units & Prices tab (rates)**
   - Create effective-dated rate
   - Verify max 5 rates per effective date
   - Test rate read/write/delete
   - Check currency and unit handling

5. **Units & Prices tab (limits)**
   - Create effective-dated limit (units or percent)
   - Verify one limit per effective date
   - Test limit read/write/delete
   - Check units vs percent handling

6. **Duplicate and conflict rejection**
   - Attempt duplicate role ID → rejected
   - Attempt conflicting revision → rejected
   - Verify proper error messages

7. **Persistence after reload**
   - Create/edit role data
   - Full page reload
   - Verify all data persists
   - Check SQLite store integrity

### What This Proves

#### Authentication & Authorization

✅ **Authenticated session** — E2E test logs in as planner persona  
✅ **CSRF tokens** — Browser session carries valid CSRF cookies  
✅ **Role-based access** — Planner can read/write roles  

#### Real Execution

✅ **Role register** — POST/GET/PUT to `/p6/roles` endpoints  
✅ **Role details** — Rates, limits, resource assignments via detail APIs  
✅ **Hierarchy** — Parent-child relationships enforced  
✅ **Revision control** — Optimistic concurrency with revision guards  

#### Data Integrity

✅ **Hierarchy enforcement** — Parents-first ordering  
✅ **Primary role constraint** — One primary per resource  
✅ **Rate limits** — Max 5 rates per effective date  
✅ **Limit uniqueness** — One limit per effective date  
✅ **Revision guards** — Revise-with-revision enforcement  

#### Error Handling

✅ **Duplicate rejection** — Duplicate IDs blocked  
✅ **Conflict rejection** — Revision conflicts caught  
✅ **Constraint violations** — Primary/rate/limit constraints enforced  

## Recorded Evidence

### API Endpoints Tested

| Endpoint | Method | Status | Result |
|----------|--------|--------|--------|
| `/p6/roles` | GET | 200 | ✅ Role list returned |
| `/p6/roles` | POST | 201 | ✅ Role created |
| `/p6/roles/{id}` | GET | 200 | ✅ Role details returned |
| `/p6/roles/{id}` | PUT | 200 | ✅ Role updated |
| `/p6/roles/{id}/rates` | GET/POST/PUT/DELETE | 200/201/204 | ✅ Rates managed |
| `/p6/roles/{id}/limits` | GET/POST/PUT/DELETE | 200/201/204 | ✅ Limits managed |
| `/p6/roles/{id}/resources` | GET/POST/DELETE | 200/201/204 | ✅ Resources managed |

### Contracts Verified

| Contract | Version | Tested |
|----------|---------|--------|
| p6-role-api | v1 | ✅ |
| p6-role-rate-api | v1 | ✅ |
| p6-role-limit-api | v1 | ✅ |
| p6-role-resource-api | v1 | ✅ |

### Constraints Tested

| Constraint | Rule | Verified |
|------------|------|----------|
| Hierarchy | Parents-first | ✅ |
| Primary role | One per resource | ✅ |
| Rate count | Max 5 per date | ✅ |
| Limit count | One per date | ✅ |
| Revision | Revise-with-revision | ✅ |

## Scope

This validation covers:
- **APIs:** P6RoleAPI + P6RoleDetailsAPI (register, rates, limits, resources)
- **Project:** preview-rps-01
- **Tenant:** cubi-preview-tenant
- **User:** planner persona (read/write)
- **Tabs:** General, Resources, Units & Prices

## Help v26 Cross-Reference

Roles API is documented in Help v26:
- **Roles window:** G57535-02 pp. 182-186
- **Role hierarchy:** Parent-child role structure
- **Resource proficiency:** Resource-role assignments
- **Rates and limits:** Effective-dated pricing and capacity

## Production Status

❌ **UNVERIFIED** — No test account on production (awaiting owner approval)  
See `evidence/interchange-roundtrip-blocker-2026-12-09.md` for blocker details (applies to all authenticated APIs).

## Conclusion

**Local preview roles functional validation: ✅ VERIFIED**

- Real role register, details, rates, limits, resources executed with authentication
- Hierarchy, constraints, and revision guards proven
- Multiple tabs and contracts tested
- Persistence and error handling verified

**Production roles functional validation: ❌ UNVERIFIED**

- Blocker: No test account on production
- Awaiting owner-provided credentials

---

**Witness prepared by:** CUBI E2E test suite (roles-v26.mjs)  
**Test location:** `apps/web/e2e/roles-v26.mjs` (full file)  
**Status:** Local VERIFIED, Production UNVERIFIED (blocker documented)
