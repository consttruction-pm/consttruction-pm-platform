# CUBI capability status model

This document defines how the Qoder plugin reports capability availability. It is not a claim that every listed CUBI module is implemented.

| Status | Meaning | Evidence threshold |
|---|---|---|
| LIVE_VERIFIED | Complete real workflow proven on named runtime and exact commit | End-to-end tests, persistence, authorization, read-back, audit and browser evidence |
| WIRED_READ | Canonical read path is connected and tested | Service/API + authorization + contract/integration test |
| WIRED_WRITE | Canonical write path is connected and tested | Proposal/approval where required, revision guard, persistence, audit, read-back and tests |
| GATED_WRITE | Canonical write path is connected, but a gate keeps it from being taken as usable end to end | The gate named exactly (destructive confirmation, unexecuted hosted leg, absent production witness) plus the same evidence as WIRED_WRITE below it |
| PARTIAL | Some canonical pieces exist; full workflow is incomplete | Exact implemented subset and missing contracts named |
| NOT_WIRED | Canonical logic exists and is reachable from the product, but no assistant/MCP tool answers from it | The service/API and its own tests, plus the absent call site that would mount it |
| NOT_IMPLEMENTED | No canonical implementation on the audited tree | Search evidence that no service, route or tool carries the behaviour |
| NOT_AUDITED | In scope for the mission but not yet examined | Named as unexamined, never as working |
| PLANNED | Design or intended work exists; canonical implementation not proven | Design/issue only |
| BLOCKED | Required service, permission contract or dependency is absent | Exact missing dependency and source location |

The last four rows were added 2026-12-27 because `ASSISTANT_TOOL_REGISTRY.md` already classified its
Tables A–E with `GATED_WRITE`, `NOT_WIRED` and `NOT_IMPLEMENTED`, and a status model that cannot name the
state a row is actually in is what lets a table full of ids read as proof.

## Known baseline from the repository Workbench ledger (must be re-verified on current main)

Re-verified on 2026-12-27 against `81935d64d` (this branch's tip, cut from `origin/main` `5f254473c`) for the
four rows this unit touched — Project analysis untouched, Schedule scenarios and Decision & approval corrected,
Project issues added — and left standing for the rest, which the note under the table says is not the same as
being current.

| Capability | Recorded state | Limitation |
|---|---|---|
| Command orchestration | Implemented foundation | Deterministic read/planning layer; not a full provider-backed operational assistant |
| Risk register | WIRED_WRITE | Risk create/edit and audit; quantitative analysis coverage incomplete |
| Project analysis | WIRED_READ | Canonical workspace/baseline/EVM read; resource/forecast not established. The v2 control-room read is healthy on the preview runtime (8 projects, 574 activity rows, 560 bars) except for two bars of the seeded `CUBI-REF-003` whose published early dates are inverted, which makes the web client throw `INVALID_GANTT_DATA` and render no activity table for that one project — see `docs/engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md`, "Gantt-bar defect observed on the preview runtime". |
| Import staging | WIRED_WRITE | Cell/field-level fidelity engines for Excel, P6 XER, P6 XML, MS Project XML; reverse mapping; calendar/baseline protection; round-trip verification; seven-tab staging workflow. Whole-project XLSX workbook routes (export/preview/apply) are wired into `/app/exchange/` and proven by the persisted multi-entity witness `docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/roundtrip.json` (latest re-measurement: `docs/workspace/evidence/engineering-workbook-codes-2026-12-12-qoder/roundtrip.json`), and the same flow was driven in a real browser (`browser-e2e.json` in that directory: 134 keyed fields, 0 unexplained, seven staging rows, replay, viewer and cross-tenant refusal); test counts are recorded per module there, never as a single total. The workbook now carries 10 importable sheets (calendars, resources, wbs, activities, constraints, code_definitions, code_assignments, assignments, costs, relationships) plus 3 read-only ones (project, risks, manifest); 336 field values compared, 334 exact, 2 documented WBS transformations, 0 unexplained; the six per-row constraint refusals, a mid-batch constraint fault, and nine per-row code refusals are in that file's `scenarios`. The row stays WIRED_WRITE rather than LIVE_VERIFIED because browser evidence exists only on the local preview runtime at an uncommitted increment, with no screenshot obtainable and no production deployment. Real-account projects BLOCKED (no authenticated production account was available). Baselines, baseline activity values, UDFs and roles are declared `WORKBOOK_ENTITY_NOT_EXPORTED`. Activity constraints and activity codes are no longer among them: the `constraints` sheet carries `constraint_id, activity_id, constraint_type, constraint_date` through export → preview → apply → `constraint_master` → re-export, and the `code_definitions` and `code_assignments` sheets carry code dictionaries (with ordered value lists, GLOBAL/PROJECT scope, and formula-escaping names) and code-to-activity assignments through the same round trip, proven by `docs/workspace/evidence/engineering-workbook-codes-2026-12-12-qoder/roundtrip.json` (68 code field values compared, 68 exact, 0 unexplained; the nine per-row code refusals are in that file's `scenarios`). The browser evidence above predates those sheets, so the constraint and code rows have no `PREVIEW_END_TO_END_VERIFIED` claim yet. |
| Schedule scenarios | WIRED_READ on the assistant surfaces, NOT_WIRED as a persisted scenario write | The `BLOCKED / Persisted revision-bound scenario service absent` this row carried is no longer true and was corrected 2026-12-27 against the audited tree: `scenario_repository.py` carries `SQLiteScenarioRepository` (:307) and `PostgresScenarioRepository` (:715) over a `ScenarioRepository` protocol (:249), each copy records the `source_revision` it was taken at (:99) and `_require_revision` (:56) refuses an unbound one, and `ScenarioService` sits over them at `scenario_api.py:245`. What the assistant answers from is two tools — `scenario.simulate_impact` (`ai_action_scenario_tools.py:872`) and `scenario.read_reflection` (`ai_action_scenario_read_tools.py:304`), both present once in a booted preview's 78 ids — while the creating/listing/deleting surface a Scenario Studio workflow needs is still `NOT_WIRED`, and the deployed composition passes no `scenario_simulation` dependency at all, which is what gap 6 of `ASSISTANT_TOOL_REGISTRY.md` records rather than this row. |
| Project issues (Issues window) | WIRED_READ for the three reads, WIRED_WRITE for the three mutations, GATED_WRITE for the delete | Re-measured 2026-12-26/27 over the project-issue register slice. `P6IssueAPI` is the single authority: the preview mounts it on `/api/projects/<id>/p6/issues*` and adopts it into the tool family's holder, the deployed composition does the same at its own coordinates, and the stdio connector builds one over its own `conn` and `transaction_manager` (`mcp_server_cli.py:439-446`). The seven ids are registered on all three surfaces — connector 70, preview 78 measured by booting, deployed 100 by the arithmetic the registry's gap 6 documents because no Postgres DSN exists on this host — and `tests/test_ai_action_issue_tools.py` (42 legs) plus `tests/architecture/test_production_runtime_issue_wiring.py` (8 legs) cover the contract, the revision guard, the read-back, the idempotency fingerprint and the one-authority rule. `issue.delete` stays GATED_WRITE, not WIRED_WRITE: the destructive class needs the operator-side confirmation to be exercised against a real deployment before it can be called a proven workflow, and none of the seven is LIVE_VERIFIED, because the hosted wire still answers 94 tools until the owner redeploys. |
| Decision & approval | PARTIAL | Enterprise approvals exist and the assistant answers two ids over them — `decision.read` and `decision.record`, both present once in the same booted preview census and mounted on the connector at `mcp_server_cli.py:464` — but the Engineering exact-version proposal/execution lifecycle those rows should be able to drive is still incomplete, which is why this row stays PARTIAL rather than moving to WIRED_WRITE with its tools. |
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
