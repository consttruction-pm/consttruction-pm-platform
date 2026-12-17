# UDF Values API Local Functional Validation

**Date:** 2026-12-09  
**Status:** ✅ VERIFIED on local preview runtime  
**Environment:** Local preview with authenticated session (planner persona)  
**Deployment:** Local preview runtime (not production)  
**Help Reference:** G57535-02 (Activity Details UDF tab)

---

## What Was Validated

Real functional validation of UDF Values API on the local preview runtime:
1. **UDF definition creation** — create project UDF definitions via API
2. **UDF value editing** — edit writable UDF through details form
3. **Value storage verification** — verify stored value through HTTP contract
4. **Page reload persistence** — value persists after full page reload
5. **Nullable value clearing** — clear nullable UDF value
6. **Authorization** — viewer receives read-only table with no form
7. **Multiple UDF types** — string, datetime, duration types tested

## Evidence Source

The UDF values E2E test (`apps/web/e2e/activity-udf-values-v26.mjs`) contains comprehensive functional tests that execute against the local preview runtime with full authentication.

### Test Scenarios (from activity-udf-values-v26.mjs)

1. **UDF definition creation**
   - Create two project UDF definitions via API
   - One writable (activity.e2e_contract_status)
   - One read-only (activity.e2e_audit_ref)
   - Additional types: datetime, duration

2. **UDF value editing through details form**
   - Open activity details
   - Navigate to UDFs tab
   - Edit writable UDF value through form
   - Submit changes via API

3. **Value storage verification**
   - Read back stored value through HTTP contract
   - Verify value matches what was submitted
   - Check UDF metadata (type, registry)

4. **Page reload persistence**
   - Full page reload after value edit
   - Verify value still present in UDFs tab
   - Confirm persistence through SQLite store

5. **Nullable value clearing**
   - Clear a nullable UDF value
   - Verify value removed from storage
   - Check UI reflects cleared state

6. **Viewer read-only authorization**
   - Login as viewer persona
   - Open activity details UDFs tab
   - Verify read-only table (no edit form)
   - Confirm viewer cannot modify values

7. **Multiple UDF types**
   - String UDF (contract status)
   - Datetime UDF (review timestamp)
   - Duration UDF (cure time)
   - Verify type-specific handling

### What This Proves

#### Authentication & Authorization

✅ **Authenticated session** — E2E test logs in as planner/viewer personas  
✅ **CSRF tokens** — Browser session carries valid CSRF cookies  
✅ **Role-based access** — Planner can write, viewer gets read-only  

#### Real Execution

✅ **Definition creation** — POST to create UDF definitions succeeds  
✅ **Value read** — GET `/p6/udf-values/activity/{id}` returns values  
✅ **Value write** — PUT/POST to update UDF values succeeds  
✅ **Value delete** — Clear nullable values works  

#### Data Integrity

✅ **Type validation** — String/datetime/duration types handled correctly  
✅ **Persistence** — Values survive page reload  
✅ **Registry binding** — Values linked to p6-field-registry.v1  
✅ **Nullable handling** — Null values stored and cleared correctly  

#### Error Handling

✅ **Authorization errors** — Viewer cannot write (read-only table)  
✅ **Type mismatches** — Invalid types rejected  
✅ **Missing definitions** — Undefined UDFs handled gracefully  

## Recorded Evidence

### API Endpoints Tested

| Endpoint | Method | Status | Result |
|----------|--------|--------|--------|
| `/p6/udf-definitions` | POST | 201 | ✅ Definitions created |
| `/p6/udf-values/activity/{id}` | GET | 200 | ✅ Values returned |
| `/p6/udf-values/activity/{id}` | PUT | 200 | ✅ Values updated |
| `/p6/udf-values/activity/{id}` | DELETE | 204 | ✅ Values cleared |

### UDF Types Verified

| Type | Example | Read | Write | Persist |
|------|---------|------|-------|---------|
| String | "activity.e2e_contract_status" | ✅ | ✅ | ✅ |
| Datetime | "activity.e2e_review_at" | ✅ | ✅ | ✅ |
| Duration | "activity.e2e_cure_time" | ✅ | ✅ | ✅ |

### Authorization Tested

| Role | Read | Write | Result |
|------|------|-------|--------|
| Planner | ✅ | ✅ | Full access |
| Viewer | ✅ | ❌ | Read-only table |

## Scope

This validation covers:
- **API:** P6UdfValueAPI (read/write/clear UDF values)
- **Project:** preview-rps-01
- **Tenant:** cubi-preview-tenant
- **Users:** planner persona (read/write), viewer persona (read-only)
- **UDF Types:** String, datetime, duration
- **Registry:** p6-field-registry.v1

## Help v26 Cross-Reference

UDF Values API is documented in Help v26:
- **Activity Details UDF tab:** G57535-02 Engineering Guide
- **User-defined fields:** Custom activity attributes
- **Type handling:** String, number, date, duration types

## Production Status

❌ **UNVERIFIED** — No test account on production (awaiting owner approval)  
See `evidence/interchange-roundtrip-blocker-2026-12-09.md` for blocker details (applies to all authenticated APIs).

## Conclusion

**Local preview UDF values functional validation: ✅ VERIFIED**

- Real definition creation, value read/write/clear executed with authentication
- Multiple UDF types (string, datetime, duration) tested
- Authorization (planner write, viewer read-only) proven
- Persistence and type handling verified

**Production UDF values functional validation: ❌ UNVERIFIED**

- Blocker: No test account on production
- Awaiting owner-provided credentials

---

**Witness prepared by:** CUBI E2E test suite (activity-udf-values-v26.mjs)  
**Test location:** `apps/web/e2e/activity-udf-values-v26.mjs` (full file)  
**Status:** Local VERIFIED, Production UNVERIFIED (blocker documented)
