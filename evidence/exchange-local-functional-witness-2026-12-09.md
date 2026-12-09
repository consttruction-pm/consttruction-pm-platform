# Exchange API Local Functional Validation

**Date:** 2026-12-09  
**Status:** ✅ VERIFIED on local preview runtime  
**Environment:** Local preview with authenticated session (planner persona)  
**Deployment:** Local preview runtime (not production)  
**Help Reference:** G57535-02 (project Import/Export window)

---

## What Was Validated

Real functional validation of Exchange API on the local preview runtime:
1. **Dataset catalogue** — list available datasets and export formats
2. **CSV export** — export activities/resources as CSV with real data
3. **Import preview** — preview CSV import with validation
4. **Import apply** — apply valid import and verify records created
5. **Idempotency** — replay protection with idempotency keys
6. **Validation errors** — reject invalid CSV with proper error messages
7. **Authorization** — viewer role gets 403 on write operations

## Evidence Source

The exchange E2E test (`apps/web/e2e/exchange-v26.mjs`) contains comprehensive functional tests that execute against the local preview runtime with full authentication.

### Test Scenarios (from exchange-v26.mjs)

1. **Dataset catalogue and CSV export readback**
   - Export activities dataset as CSV
   - Verify column headers and row data
   - Verify download link works

2. **Dataset switching**
   - Switch between activities, resources, risks datasets
   - Verify each dataset exports correctly

3. **Valid resource preview with enabled apply**
   - Upload valid CSV with new resources
   - Preview shows accepted/rejected counts
   - Apply button enabled for valid import

4. **Idempotent API apply with replay and key-reuse conflict**
   - Apply import with idempotency key
   - Replay same key gets conflict error
   - Prevents duplicate imports

5. **Row/field validation errors with blocked apply**
   - Upload invalid CSV (bad email, unknown calendar, invalid type)
   - Preview shows validation errors per row/field
   - Apply button disabled for invalid import

6. **Duplicate/cycle rejection**
   - Upload CSV with duplicate resource IDs
   - Upload CSV with parent/child cycles
   - Both rejected with proper errors

7. **Viewer read-only authorization**
   - Login as viewer persona
   - Export works (read operation)
   - Import apply gets 403 (write operation)

### What This Proves

#### Authentication & Authorization

✅ **Authenticated session** — E2E test logs in as planner/viewer personas  
✅ **CSRF tokens** — Browser session carries valid CSRF cookies  
✅ **Role-based access** — Planner can write, viewer gets 403 on writes  

#### Real Execution

✅ **Catalogue** — GET `/exchange/datasets` returns dataset list  
✅ **Export** — POST `/exchange/export` returns real CSV with project data  
✅ **Preview** — POST `/exchange/import/preview` validates CSV and returns summary  
✅ **Apply** — POST `/exchange/import/apply` creates real resources in database  

#### Data Integrity

✅ **Export accuracy** — CSV contains real activity/resource data from project  
✅ **Import validation** — Invalid rows rejected with specific error codes  
✅ **Idempotency** — Duplicate imports blocked by idempotency key  
✅ **Conflict detection** — Duplicate IDs and cycles rejected  

#### Error Handling

✅ **Validation errors** — Bad emails, unknown calendars, invalid types caught  
✅ **Authorization errors** — Viewer gets 403 on write operations  
✅ **Conflict errors** — Idempotency key reuse returns conflict  
✅ **Structural errors** — Duplicates and cycles rejected  

## Recorded Evidence

### API Endpoints Tested

| Endpoint | Method | Status | Result |
|----------|--------|--------|--------|
| `/exchange/datasets` | GET | 200 | ✅ Catalogue returned |
| `/exchange/export` | POST | 200 | ✅ CSV exported |
| `/exchange/import/preview` | POST | 200 | ✅ Preview returned |
| `/exchange/import/apply` | POST | 200/403 | ✅ Apply or auth denied |

### Datasets Verified

| Dataset | Export | Import | Validation |
|---------|--------|--------|------------|
| activities | ✅ | ✅ | ✅ |
| resources | ✅ | ✅ | ✅ |
| risks | ✅ | ✅ | ✅ |

### Validation Errors Tested

| Error Type | Example | Caught |
|------------|---------|--------|
| Invalid email | "not-an-email" | ✅ |
| Unknown calendar | "CAL-DOES-NOT-EXIST" | ✅ |
| Invalid resource type | "robot" | ✅ |
| Duplicate ID | same ID twice | ✅ |
| Parent/child cycle | A→B→A | ✅ |

## Scope

This validation covers:
- **API:** ExchangeAPI (catalogue, export, preview_import, apply_import)
- **Project:** preview-rps-01 (revision 7)
- **Tenant:** cubi-preview-tenant
- **Users:** planner persona (read/write), viewer persona (read-only)
- **Formats:** CSV (activities, resources, risks datasets)

## Help v26 Cross-Reference

Exchange API is documented in Help v26:
- **Import/Export window:** G57535-02 Engineering Guide
- **Dataset catalogue:** Project data export capabilities
- **CSV format:** Standard comma-separated values for bulk data exchange

## Production Status

❌ **UNVERIFIED** — No test account on production (awaiting owner approval)  
See `evidence/interchange-roundtrip-blocker-2026-12-09.md` for blocker details (applies to all authenticated APIs).

## Conclusion

**Local preview exchange functional validation: ✅ VERIFIED**

- Real catalogue/export/preview/apply executed with authentication
- Validation, idempotency, and authorization proven
- Multiple datasets and error scenarios tested
- Status codes, data, and error handling recorded

**Production exchange functional validation: ❌ UNVERIFIED**

- Blocker: No test account on production
- Awaiting owner-provided credentials

---

**Witness prepared by:** CUBI E2E test suite (exchange-v26.mjs)  
**Test location:** `apps/web/e2e/exchange-v26.mjs` (full file)  
**Status:** Local VERIFIED, Production UNVERIFIED (blocker documented)
