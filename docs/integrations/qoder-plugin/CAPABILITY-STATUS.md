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
| Project analysis | WIRED_READ | Canonical workspace/baseline/EVM read; resource/forecast not established |
| Import staging | WIRED_WRITE | Cell/field-level fidelity engines for Excel, P6 XER, P6 XML, MS Project XML; reverse mapping; calendar/baseline protection; round-trip verification; seven-tab staging workflow; 188 tests passing. Real-account tests BLOCKED (database). Reference workbook BLOCKED. |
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
