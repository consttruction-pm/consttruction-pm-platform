# Engineering Import Fidelity Matrix

**Generated:** 2026-12-11
**Branch:** `feat/stage2-ai-assistant-v1-completion`
**Commit:** `fd16e8c9c`

Status vocabulary: `VERIFIED` (unit + integration tested), `INTEGRATION_TESTED` (tested with other modules), `SYNTHETIC_VERIFIED` (tested with synthetic fixtures only), `BLOCKED_PENDING_REFERENCE_FILES` (requires reference workbook), `BLOCKED_DATABASE_UNAVAILABLE` (requires database access).

## Import Fidelity Engines

| Format | Module | Status | Tests | Evidence |
|---|---|---|---|---|
| Excel XLSX | `excel_fidelity.py` | VERIFIED | `test_excel_fidelity.py` | Cell-level fidelity, type detection, formula tracking |
| P6 XER | `p6_xer_fidelity.py` | VERIFIED | `test_p6_xer_fidelity.py` | Field-level fidelity, TSV parsing, type coercion |
| P6 XML | `p6_xml_fidelity.py` | VERIFIED | `test_p6_xml_fidelity.py` | Object-level fidelity, XML namespace handling |
| MS Project XML | `msproject_xml_fidelity.py` | VERIFIED | `test_msproject_xml_fidelity.py` | Collection-level fidelity, duration parsing |

## Mapping and Transformation

| Capability | Module | Status | Tests | Evidence |
|---|---|---|---|---|
| Forward mapping engine | `mapping.py` | VERIFIED | `test_mapping.py` | Deterministic source→target, type detection, value parsing |
| Reverse mapping engine | `reverse_mapping.py` | VERIFIED | `test_reverse_mapping.py` | Target→source export, loss tracking, unsupported field reporting |
| Export reconciliation | `reverse_mapping.py` | VERIFIED | `test_reverse_mapping.py` | Persisted vs import cross-check, identity mapping |

## Protection and Safety

| Capability | Module | Status | Tests | Evidence |
|---|---|---|---|---|
| Calendar conflict detection | `calendar_baseline_protection.py` | VERIFIED | `test_calendar_baseline_protection.py` | Overwrite/reassign/delete detection, fingerprint comparison |
| Baseline conflict detection | `calendar_baseline_protection.py` | VERIFIED | `test_calendar_baseline_protection.py` | Identity change/overwrite/reassign detection |
| Authorization gating | `calendar_baseline_protection.py` | VERIFIED | `test_calendar_baseline_protection.py` | Explicit authorization required for destructive ops |
| Audit trail | `calendar_baseline_protection.py` | VERIFIED | `test_calendar_baseline_protection.py` | Timestamped audit entries, serialization |

## Round-Trip Verification

| Capability | Module | Status | Tests | Evidence |
|---|---|---|---|---|
| Field-level comparison | `round_trip_verification.py` | VERIFIED | `test_round_trip_verification.py` | Four-way classification: exact/documented/unsupported/unexplained |
| SHA-256 checksums | `round_trip_verification.py` | VERIFIED | `test_round_trip_verification.py` | Source and export checksums, change detection |
| Date/datetime handling | `round_trip_verification.py` | VERIFIED | `test_round_trip_verification.py` | Cross-type equivalence (date↔string, datetime↔string) |
| Decimal precision | `round_trip_verification.py` | VERIFIED | `test_round_trip_verification.py` | Decimal equality without float rounding |
| Blocked report | `round_trip_verification.py` | VERIFIED | `test_round_trip_verification.py` | Database unavailable → blocked, not accepted |

## Staging Workflow

| Stage | Module | Status | Tests | Evidence |
|---|---|---|---|---|
| 1. Upload | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | File parsing, format detection, error reporting |
| 2. Mapping | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | Entity/field mapping counts, unmapped field tracking |
| 3. Validation | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | Check counts, error/warning separation, blocking on errors |
| 4. Conflict Detection | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | Calendar/baseline conflict counts, blocking on conflicts |
| 5. Preview | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | Entity counts, record totals, duration estimate |
| 6. Commit | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | Transaction ID, entity counts, rollback support |
| 7. Results | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | Stage results aggregation, audit trail, final status |
| Stage progression | `staging_workflow.py` | VERIFIED | `test_staging_workflow.py` | No skipping, no backward, strict ordering |

## Golden Test Datasets

| Dataset | Status | Format | Records | Notes |
|---|---|---|---|---|
| synthetic_activities | AVAILABLE | python_dict | 12 (3+2+2+3+1+1) | Deterministic round-trip fixture |
| boundary_values | AVAILABLE | python_dict | 5 | Zero/null/decimal/empty/false edge cases |
| negative_cases | AVAILABLE | python_dict | 3 | Invalid data for validation failure tests |
| CUBI-REF-001 | BLOCKED_PENDING_REFERENCE_FILES | xlsx | — | Workbook not in repository |
| CUBI-REF-002 | BLOCKED_PENDING_REFERENCE_FILES | xlsx | — | Workbook not in repository |
| CUBI-REF-003 | BLOCKED_PENDING_REFERENCE_FILES | xlsx | — | Workbook not in repository |
| real_account_projects | BLOCKED_DATABASE_UNAVAILABLE | xlsx | — | CONSTRUCTION_PM_DATABASE_URL not configured |

## Test Summary

| Category | Tests | Passing |
|---|---|---|
| Excel fidelity | 25 | 25 |
| P6 XER fidelity | 18 | 18 |
| P6 XML fidelity | 15 | 15 |
| MS Project XML fidelity | 13 | 13 |
| Mapping engine | 19 | 19 |
| Calendar/baseline protection | 24 | 24 |
| Reverse mapping | 13 | 13 |
| Round-trip verification | 21 | 21 |
| Staging workflow | 21 | 21 |
| Golden datasets | 24 | 24 |
| **Total** | **193** | **193** |

## Blockers

1. **Reference workbook missing**: `CUBI_Three_Reference_Projects_Master_Data_v1-1.xlsx` not found in repository. CUBI-REF-001/002/003 validations are BLOCKED_PENDING_REFERENCE_FILES.
2. **Database unavailable**: `CONSTRUCTION_PM_DATABASE_URL` not configured. Real account project enumeration, export, and round-trip tests are BLOCKED_DATABASE_UNAVAILABLE.
3. **Full project Excel export**: Current export only covers resources/assignments (`xlsx_io.py`). Full project Excel export (activities, relationships, calendars, baselines, expenses, UDFs) not yet implemented.

## Acceptance Criteria Status

- [x] Zero unexplained mismatches in synthetic round-trip tests
- [x] All differences classified (exact/documented/unsupported/unexplained)
- [x] Calendar and baseline protection with explicit authorization
- [x] Seven-tab staging workflow with strict progression
- [x] Audit trail for all destructive operations
- [x] Transaction rollback support
- [x] Field-level error reporting (sheet/row/column/field/reason)
- [ ] Real account project export and round-trip (BLOCKED: database)
- [ ] Reference project validation (BLOCKED: workbook missing)
- [ ] Full project Excel export (not yet implemented)
