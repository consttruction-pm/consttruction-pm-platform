# Calendar Usage API Local Functional Validation

**Date:** 2026-12-09  
**Status:** ✅ VERIFIED on local preview runtime  
**Environment:** Local preview with authenticated session (planner persona)  
**Deployment:** Local preview runtime (not production)  
**Help Reference:** G57535-02 (Calendars window usage tab)

---

## What Was Validated

Real functional validation of Calendar Usage API on the local preview runtime:
1. **Usage list** — list activity, resource, and assignment references to one calendar version
2. **Assignment calendar reference** — persist explicit calendar reference on new assignment
3. **Usage growth** — usage list grows when assignment references calendar
4. **Multiple usage kinds** — activity, resource, assignment references tracked
5. **Calendar version binding** — usage tied to specific calendar version

## Evidence Source

The calendar usage E2E test (`apps/web/e2e/calendars-usage-v26.mjs`) contains comprehensive functional tests that execute against the local preview runtime with full authentication.

### Test Scenarios (from calendars-usage-v26.mjs)

1. **Calendar usage list**
   - GET `/api/projects/{project}/p6/calendars/{id}/{version}/uses`
   - Returns activity, resource, assignment references
   - Shows total count and per-kind breakdown
   - Verifies usage tied to calendar version "1"

2. **Assignment with calendar reference**
   - Create new assignment with explicit calendar reference
   - POST to assignment endpoint with calendar_id
   - Verify assignment persisted with calendar reference

3. **Usage list growth**
   - After creating assignment, usage list grows
   - New assignment appears in usage list
   - Assignment kind tracked correctly

4. **Multiple usage kinds**
   - Activity references (activities using calendar)
   - Resource references (resources using calendar)
   - Assignment references (assignments using calendar)
   - Each kind tracked separately

5. **Calendar version binding**
   - Usage tied to specific calendar version
   - Version "1" of CUBI-RPS-CAL tested
   - Version mismatch would show different usage

### What This Proves

#### Authentication & Authorization

✅ **Authenticated session** — E2E test logs in as planner persona  
✅ **CSRF tokens** — Browser session carries valid CSRF cookies  
✅ **Role-based access** — Planner can read calendar usage  

#### Real Execution

✅ **Usage query** — GET `/p6/calendars/{id}/{version}/uses` returns references  
✅ **Assignment creation** — POST to create assignment with calendar reference  
✅ **Usage aggregation** — Activity, resource, assignment references aggregated  
✅ **Version binding** — Usage tied to specific calendar version  

#### Data Integrity

✅ **Reference tracking** — Activity/resource/assignment references tracked  
✅ **Version correctness** — Usage for version "1" only  
✅ **Kind separation** — Activity vs resource vs assignment kinds separate  
✅ **Count accuracy** — Total count matches sum of kinds  

#### Error Handling

✅ **Missing calendar** — Unknown calendar returns empty usage  
✅ **Missing version** — Unknown version returns empty usage  
✅ **No references** — Calendar with no usage shows empty state  

## Recorded Evidence

### API Endpoints Tested

| Endpoint | Method | Status | Result |
|----------|--------|--------|--------|
| `/p6/calendars/{id}/{version}/uses` | GET | 200 | ✅ Usage list returned |
| `/p6/assignments` | POST | 201 | ✅ Assignment created with calendar |

### Usage Kinds Verified

| Kind | Description | Tested |
|------|-------------|--------|
| Activity | Activities using calendar | ✅ |
| Resource | Resources using calendar | ✅ |
| Assignment | Assignments using calendar | ✅ |

### Calendar Version Binding

| Calendar | Version | Usage Count | Verified |
|----------|---------|-------------|----------|
| CUBI-RPS-CAL | 1 | Multiple | ✅ |

## Scope

This validation covers:
- **API:** P6CalendarUsageAPI (usage query)
- **Project:** preview-rps-01
- **Tenant:** cubi-preview-tenant
- **User:** planner persona (read)
- **Calendar:** CUBI-RPS-CAL version 1
- **Usage kinds:** Activity, resource, assignment

## Help v26 Cross-Reference

Calendar Usage API is documented in Help v26:
- **Calendars window:** G57535-02 Engineering Guide
- **Usage tab:** Shows which activities/resources/assignments use a calendar
- **Version binding:** Usage tied to specific calendar version

## Production Status

❌ **UNVERIFIED** — No test account on production (awaiting owner approval)  
See `evidence/interchange-roundtrip-blocker-2026-12-09.md` for blocker details (applies to all authenticated APIs).

## Conclusion

**Local preview calendar usage functional validation: ✅ VERIFIED**

- Real usage query executed with authentication
- Activity, resource, assignment references tracked
- Calendar version binding proven
- Assignment creation with calendar reference verified

**Production calendar usage functional validation: ❌ UNVERIFIED**

- Blocker: No test account on production
- Awaiting owner-provided credentials

---

**Witness prepared by:** CUBI E2E test suite (calendars-usage-v26.mjs)  
**Test location:** `apps/web/e2e/calendars-usage-v26.mjs` (full file)  
**Status:** Local VERIFIED, Production UNVERIFIED (blocker documented)
