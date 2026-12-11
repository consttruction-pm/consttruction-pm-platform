# CUBI capability status model

This document defines how the Qoder plugin reports capability availability. It is not a claim that every listed CUBI module is implemented.

| Status | Meaning | Evidence threshold |
|---|---|---|
| LIVE_VERIFIED | Complete real workflow proven on named runtime and exact commit | End-to-end tests, persistence, authorization, read-back, audit and browser evidence |
| WIRED_READ | Canonical read path is connected and tested | Service/API + authorization + contract/integration test |
| WIRED_WRITE | Canonical write path is connected and tested | Proposal/approval where required, revision guard, persistence, audit, read-back and tests |
| PARTIAL | Some canonical pieces exist; full workflow is incomplete | Exact implemented subset and missing contracts named |
| PLANNED | Design or intended work exists; canonical implementation not proven | Design/issue only |
| BLOCKED | Required service, permission contract or dependency is absent | Exact missing dependency and source location |

## Known baseline from the repository Workbench ledger (must be re-verified on current main)

| Capability | Recorded state | Limitation |
|---|---|---|
| Command orchestration | Implemented foundation | Deterministic read/planning layer; not a full provider-backed operational assistant |
| Risk register | WIRED_WRITE | Risk create/edit and audit; quantitative analysis coverage incomplete |
| Project analysis | WIRED_READ | Canonical workspace/baseline/EVM read; resource/forecast not established. The v2 control-room read is healthy on the preview runtime (8 projects, 574 activity rows, 560 bars) except for two bars of the seeded `CUBI-REF-003` whose published early dates are inverted, which makes the web client throw `INVALID_GANTT_DATA` and render no activity table for that one project — see `docs/engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md`, "Gantt-bar defect observed on the preview runtime". |
| Import staging | WIRED_WRITE | Cell/field-level fidelity engines for Excel, P6 XER, P6 XML, MS Project XML; reverse mapping; calendar/baseline protection; round-trip verification; seven-tab staging workflow. Whole-project XLSX workbook routes (export/preview/apply) are wired into `/app/exchange/` and proven by the persisted multi-entity witness `docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/roundtrip.json` (latest re-measurement: `docs/workspace/evidence/engineering-workbook-codes-2026-12-12-qoder/roundtrip.json`), and the same flow was driven in a real browser (`browser-e2e.json` in that directory: 134 keyed fields, 0 unexplained, seven staging rows, replay, viewer and cross-tenant refusal); test counts are recorded per module there, never as a single total. The workbook now carries 10 importable sheets (calendars, resources, wbs, activities, constraints, code_definitions, code_assignments, assignments, costs, relationships) plus 3 read-only ones (project, risks, manifest); 336 field values compared, 334 exact, 2 documented WBS transformations, 0 unexplained; the six per-row constraint refusals, a mid-batch constraint fault, and nine per-row code refusals are in that file's `scenarios`. The row stays WIRED_WRITE rather than LIVE_VERIFIED because browser evidence exists only on the local preview runtime at an uncommitted increment, with no screenshot obtainable and no production deployment. Real-account projects BLOCKED (no authenticated production account was available). Baselines, baseline activity values, UDFs and roles are declared `WORKBOOK_ENTITY_NOT_EXPORTED`. Activity constraints and activity codes are no longer among them: the `constraints` sheet carries `constraint_id, activity_id, constraint_type, constraint_date` through export → preview → apply → `constraint_master` → re-export, and the `code_definitions` and `code_assignments` sheets carry code dictionaries (with ordered value lists, GLOBAL/PROJECT scope, and formula-escaping names) and code-to-activity assignments through the same round trip, proven by `docs/workspace/evidence/engineering-workbook-codes-2026-12-12-qoder/roundtrip.json` (68 code field values compared, 68 exact, 0 unexplained; the nine per-row code refusals are in that file's `scenarios`). The browser evidence above predates those sheets, so the constraint and code rows have no `PREVIEW_END_TO_END_VERIFIED` claim yet. |
| Schedule scenarios | BLOCKED | Persisted revision-bound scenario service absent |
| Decision & approval | PARTIAL | Enterprise approvals exist; Engineering exact-version proposal/execution lifecycle incomplete |
| Enterprise assistant reuse | PLANNED | Requires stable shared contracts and Enterprise service coverage |
| Resources/cost/risk analytics/reports | PARTIAL or PLANNED | Verify individual canonical services and tests before exposure |

Do not copy this table forward without checking current source and issue/PR changes. The implementation ledger may be stale.

## Required traceability fields

Every capability row must contain:
- environment and module/workflow;
- canonical capability ID and API/service;
- source path/symbol;
- Qoder skill/command/tool;
- required permission/grant;
- read/write/compute and side-effect class;
- project/tenant/revision scope;
- approval and idempotency requirements;
- tests and runtime evidence;
- status and exact evidence SHA.

## Hard prohibitions

- No direct Supabase/Postgres connection from Qoder.
- No invented API endpoint, credentials, or shared token.
- No duplicate CPM, import, scenario, leveling, cost/EVM, risk, reporting or approval engine.
- No claim of live functionality based on mock, fixture, UI shell or documentation alone.
- No use of old or alternate CUBI Preview URLs.
