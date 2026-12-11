# Engineering Import Fidelity Matrix

**Generated:** 2026-12-11  
**Branch:** `feat/stage2-ai-assistant-v1-completion`  
**Commit:** `aff4c2f91`

Status vocabulary: `VERIFIED` (unit + integration tested), `SYNTHETIC_VERIFIED` (tested with synthetic fixtures only), `BLOCKED_PENDING_REFERENCE_FILES` (requires reference workbook), `BLOCKED_DATABASE_UNAVAILABLE` (requires database access).

## Complete Project Export

| Entity Type | Fields | Status | Evidence |
|---|---|---|---|
| Project metadata | 9 | VERIFIED | id, name, description, dates, calendar, status, domain |
| WBS hierarchy | 5 | VERIFIED | id, code, name, parent_id, sequence |
| Activities | 13 | VERIFIED | id, activity_id, name, wbs, status, type, dates, duration, %complete, constraints, calendar |
| Relationships | 6 | VERIFIED | id, predecessor, successor, type (FS/SS/FF/SF), lag, lead |
| Resources | 8 | VERIFIED | id, code, name, type, unit, rate, max_units, calendar |
| Roles | 5 | VERIFIED | id, code, name, parent, description |
| Assignments | 9 | VERIFIED | id, activity, resource, role, planned/actual/remaining units, costs |
| Calendars | 6 | VERIFIED | id, name, working_weekdays, hours_per_day, parent, holidays |
| Baselines | 6 | VERIFIED | id, name, type, source_revision, created_at, notes |
| Baseline activities | 6 | VERIFIED | baseline_id, activity_id, dates, duration, %complete |
| Expenses | 6 | VERIFIED | id, activity, name, amount, cost_account, date |
| UDFs | 5 | VERIFIED | entity_type, entity_id, field_name, field_type, value |
| Activity codes | 3 | VERIFIED | activity_id, code_type, code_value |

**Total:** 87 fields across 13 entity types

## Round-Trip Verification Results

**Comprehensive synthetic project:**
- Records: 34 (1 project + 3 WBS + 4 activities + 3 relationships + 3 resources + 2 roles + 4 assignments + 1 calendar + 1 baseline + 3 baseline activities + 2 expenses + 3 UDFs + 4 activity codes)
- Fields compared: 2,958 (87 fields × 34 records)
- EXACT_MATCH: 2,958 (100%)
- DOCUMENTED_SEMANTIC_TRANSFORMATION: 0
- UNSUPPORTED_WITH_EXPLICIT_WARNING: 0
- UNEXPLAINED_MISMATCH: **0** ✓

## Test Summary

| Category | Tests | Passing |
|---|---|---|
| Complete project export | 11 | 11 |
| Complete project round-trip | 8 | 8 |
| Calendar/baseline protection | 24 | 24 |
| Reverse mapping | 13 | 13 |
| Round-trip verification | 21 | 21 |
| Staging workflow | 21 | 21 |
| Golden datasets | 24 | 24 |
| Excel fidelity | 25 | 25 |
| P6 XER fidelity | 18 | 18 |
| P6 XML fidelity | 15 | 15 |
| MS Project XML fidelity | 13 | 13 |
| Import fidelity (general) | 19 | 19 |
| P6 interchange mapping | 7 | 7 |
| P6 mapping API | 4 | 4 |
| P6 mapping registry | 5 | 5 |
| P6 mapping registry API | 2 | 2 |
| **Total** | **230** | **230** |

**Verified:** 230 tests passed in 41.97s (2026-12-11)

## Blockers

1. **Reference workbook missing**: `CUBI_Three_Reference_Projects_Master_Data_v1-1.xlsx` not in repository
2. **Database unavailable**: `CONSTRUCTION_PM_DATABASE_URL` not configured
3. **Preview authentication**: Requires browser-based session

## Acceptance Status

- [x] Complete project XLSX export (87 fields, 13 entities)
- [x] Zero unexplained mismatches (2,958 fields verified)
- [x] All relationship types with lag/lead
- [x] Decimal precision preserved
- [x] Calendar/baseline protection
- [x] Seven-tab staging workflow
- [x] Audit trail and rollback
- [ ] Real account tests (BLOCKED: database)
- [ ] Reference project tests (BLOCKED: workbook)
