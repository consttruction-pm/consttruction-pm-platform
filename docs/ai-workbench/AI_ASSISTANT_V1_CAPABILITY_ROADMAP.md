# CUBI Engineering — Native Assistant Capability Roadmap (11 Capabilities)

**Status:** Owner-directed roadmap proposal; implementation order must be reconciled against the exact current main, active PRs, and existing issue ownership before scheduling.  
**Date:** 2026-12-14  
**Parent execution issue:** #2125 — CUBI Native AI Assistant V1  
**Related work:** #1989 (Schedule Scenario Service), #2093 (Command Orchestration Layer), #2370 (Project Checker), #1799 (project import), #2090, #1530, #1423, #1706.  
**Scope:** Engineering first. This document records decisions and a proposed sequence; it does not assert that the capabilities are implemented or verified.

## 1. Executive decision

The eleven proposed assistant capabilities are approved as a capability roadmap, subject to the contracts and safeguards below. The CUBI assistant is an orchestration layer over existing canonical application/domain services. It must not recreate scheduling, resource leveling, risk, reporting, compliance, procurement, approval, or audit engines.

The three proposal groups are consolidated here:
1. Four foundational tools: schedule health analysis, field-event logging, change-request drafting, and resource availability.
2. Seven scenario/workflow capabilities: training sessions, schedule-impact simulation, custom reports, contractor-bid comparison, compliance checks, project-risk identification, and team-task coordination.
3. Four architectural enablers: environment-aware database Fail-Fast, a typed Engineering Context Resolver, reference-project pre-flight validation, and disciplined GitHub/PR sequencing. End-to-end traceability is added as a cross-cutting requirement.

## 2. Binding architecture and safety rules

- One assistant command entry and the existing Command Orchestration Layer (#2093), extended through one versioned typed Assistant Tool Registry. No second orchestrator or per-studio assistant runtime.
- Resolve trusted server identity, tenant/organization, project, selected object, current revision, data date, locale/timezone, and scoped grants. Default deny; reauthorize immediately before every mutation.
- Tools call canonical CUBI application services/use cases. Shared Scheduling/Calculation Core is the sole calculation authority.
- Every consequential write follows: typed proposal/change set → validation and evidence preview → explicit human approval bound to the exact proposal and base revision → fresh authorization/revision check → canonical service execution → idempotency/transaction → fresh read-back → durable append-only audit.
- Scenario create/edit/run/compare operates on immutable source snapshots and isolated revision-bound scenarios. It never mutates the source project. Promotion/merge remains a separate future gate.
- Reference projects CUBI-REF-001/002/003 remain immutable. Use isolated copies/snapshots for exercises and simulations.
- No fake data, hidden fallback, client-side authoritative calculations, duplicate engines, or claiming capability based only on a shell, fixture, HTTP 200, or unit test.
- Capability states must be explicit: LIVE_VERIFIED, WIRED_READ, WIRED_WRITE, PARTIAL, SHELL_ONLY, PLANNED, BLOCKED, VERIFY.
- Missing inputs or unsupported semantics require a focused clarification or explicit abstention, never fabricated values.

## 3. Eleven capabilities and priority

Priority labels below describe the proposed capability rollout, not permission to bypass the mandatory P0 foundations already recorded in #2125.

| Priority | Capability | Intended behavior | Canonical reuse / dependency | Acceptance boundary |
|---|---|---|---|---|
| P0 | `analyze_schedule_health` | Summarize schedule health, critical path, variance, resource conflicts and available SPI/CPI with provenance. | Shared Scheduling Core, baseline, progress/EVM, resource services. | No KPI unless source facts/method are sufficient; expose data date, baseline and engine/revision. |
| P0 | `simulate_schedule_impact` | What-if delay/change simulation and comparison against baseline/source. | #1989 Scenario Service + Shared Scheduling Core. | Immutable snapshot → isolated scenario → typed change → authoritative calculation → diff; prove source revision/data unchanged. Require explicit delay semantics (start delay, duration extension, remaining-duration change, actual delay, etc.). |
| P0 | `check_resource_availability` | Availability/overallocation over a requested period. | Canonical assignments, calendars, capacity and leveling services. | Respect calendars, units, assignments, resource scope and date boundaries; do not create a second leveling engine. |
| P1 | `generate_custom_report` | Configure filters/parameters and generate persisted reports with supported exports. | Existing Report Intelligence/report-run/export services. | Reuse catalogue and supported CSV/XLSX/PDF paths; charts/dashboard only if actual service supports them. |
| P1 | `log_field_event` | Prepare and record field event, equipment breakdown, safety observation, NCR or daily report. | Field Operations canonical services. | Draft/preview/approval where consequential; validate event type, project scope, date and evidence; persist and read back. |
| P1 | `draft_change_request` | Create structured change-request proposal with reason and estimated impact. | Change/Claim services + existing proposal/approval runtime. | Typed draft, impact assumptions and source revision; no direct write/approval from natural language. |
| P1 | `check_compliance` | Run supported project checks against explicitly mapped rule sets. | Project Checker #2370 and canonical validation services. | Do not label generic checks as DCMA 14-point, PMBOK or ISO compliance without a verified rule-by-rule mapping, evidence and version. |
| P1 | `identify_project_risks` | Surface evidence-based risk candidates across schedule, cost, resources and quality. | Existing Risk API/register and supported analysis services. | Separate observed facts from inferred candidates; probability/impact scoring only with declared method and inputs; Monte Carlo only with approved distributions, correlations and seed. |
| P2 | `start_training_session` | Guided, stateful coaching by skill level using approved reference projects. | Immutable reference fixtures, lesson/session state and existing assistant runtime. | Read-only against reference data; session progress may be persisted separately; pre-flight readiness for each lesson/activity. |
| P2 | `compare_contractor_bids` | Compare bid submissions using approved criteria, eligibility rules and weights. | Procurement/RFQ/quote/bid-comparison services. | Normalize comparable scope/currency/tax/units/terms; expose missing data and conflicts; never invent weights or silently rank incomparable bids. |
| P2 | `coordinate_team_tasks` | Prepare standup/weekly review/issue-resolution summaries and proposed follow-ups. | Canonical work tracking, assignment and collaboration services. | Begin read-only; task assignment, notifications or external meeting actions require their own permission and approval contracts. |

### Priority interpretation

- **P0 capability layer:** connect schedule health, isolated schedule-impact simulation and resource availability after/alongside the central registry, secure context, canonical service contracts and scenario prerequisites already mandatory in #2125.
- **P1 operational breadth:** reports, field events, change proposals, compliance and risk.
- **P2 experience/workflow breadth:** guided training, bid comparison and team coordination.
- If repository inspection shows a prerequisite is already completed, do not redo it; advance to the next unblocked dependency. If a capability is already genuinely connected, verify it and update its state rather than rebuilding it.

## 4. Four architectural enablers and one cross-cutting requirement

### 4.1 Environment-aware MCP database Fail-Fast

The MCP runtime must never silently imply durable/PostgreSQL operation while using ephemeral `:memory:` storage.

- Unit tests may explicitly opt into in-memory SQLite.
- Local development may use it only with a conspicuous warning and explicit opt-in.
- Integration tests must require their declared persistent test database.
- Preview/production-like deployments must fail startup/health checks if required database configuration, connection, schema/migrations, or expected database type is invalid.
- Validate the actual connection and migration state; presence of `CUBI_MCP_DB` alone is not proof.
- Preserve the supported test harness; do not impose a universal production-only assertion on all environments.

### 4.2 Typed Engineering Context Resolver

Use strict typed contracts (Pydantic where compatible with repository conventions) for intent resolution and tool inputs. Resolve and validate project/object identity, operation, units, dates/calendars, source revision, assumptions and required grants.

Structural validation is not domain validation: Pydantic validates shape/types/enums; canonical services validate object ownership, domain semantics, business rules and authorization. For schedule changes, distinguish start delay, duration extension, remaining-duration change, actual delay and other supported change types. Convert Jalali/localized dates to canonical dates with explicit calendar and timezone semantics before Shared Core invocation.

### 4.3 Reference-project pre-flight validation

Implement this first as an internal validation service, not automatically as a new public MCP tool. It should report capability-specific readiness for structure, WBS/activity links, relationships, calendars, dates, baselines, calculation viability and performance.

Return `READY`, `READY_WITH_WARNINGS` or `BLOCKED`, with diagnostics and supported operations. A project may be suitable for beginner training but unsuitable for CPM simulation. The service is read-only and never repairs or mutates immutable reference data.

### 4.4 GitHub execution discipline

- Keep #2125 as the parent V1 execution issue; update its checklist/traceability rather than creating duplicate umbrella issues.
- Preserve existing ownership in #1989, #2370, #1799 and other related issues.
- Each implementation slice should be a focused PR with explicit file/path ownership and non-overlapping worktrees.
- Refresh exact main SHA, open PRs, issue state, dependencies and tests before each slice.
- Run targeted tests continuously; reserve the broad integrated audit for milestones/release acceptance. Do not block routine implementation on repeated heavyweight approvals or audits.
- Do not merge around repository-required review/branch protections.

### 4.5 End-to-end traceability

Each tool invocation must record actor, tenant/project/object scope, tool ID/version, input digest or safe structured parameters, source revision, canonical service/engine version, result status, proposal/approval identity where applicable, idempotency key, audit correlation ID and fresh-read verification evidence. Do not log secrets or unnecessary sensitive payloads.

## 5. Dependency-aware execution roadmap

### Stage 0 — Reconcile current state (short, non-blocking)
Refresh exact main, active PRs, issue ownership and implementation evidence. Map all eleven capabilities to existing service contracts, registry IDs, authorization, tests, persistence and runtime composition. Mark each state honestly. This is a quick routing audit, not a reason to pause all development.

### Stage 1 — Close mandatory V1 foundations from #2125
Complete/verify one central registry and command orchestration integration; trusted context and scoped grants; proposal/approval/revision/idempotency/audit/read-back contracts; canonical database/runtime composition; import and scenario prerequisites already required by #2125/#1799/#1989. Work in parallel only across non-overlapping ownership slices.

### Stage 2 — P0 capability connections
1. `analyze_schedule_health`
2. `simulate_schedule_impact` through #1989 and Shared Scheduling Core
3. `check_resource_availability`

These can proceed as soon as their canonical service contracts and security/registry hooks are ready; do not wait for unrelated P1/P2 features.

### Stage 3 — P1 operational capabilities
1. `generate_custom_report`
2. `log_field_event`
3. `draft_change_request`
4. `check_compliance`
5. `identify_project_risks`

Reuse Report Intelligence, Field Operations, Change/Claim, Project Checker and Risk services. Implement only missing contracts, persistence or integration.

### Stage 4 — P2 workflow and adoption
1. `start_training_session` with pre-flight checks and immutable reference fixtures
2. `compare_contractor_bids` with approved comparison policy
3. `coordinate_team_tasks` initially read-only

### Stage 5 — Integrated acceptance and release audit
On exact final SHA, run end-to-end browser/runtime and database evidence for representative positive and negative journeys. Verify scoped access, stale revisions, source immutability, date/calendar semantics, calculation identity, persistence/read-back, idempotency, approval binding, audit traceability, database mode, reference readiness, localization/RTL and performance. Distinguish SQLite, PostgreSQL integration, Preview and Production evidence. Do not claim all capabilities live unless each has its own passing acceptance evidence.

## 6. Definition of Done per capability

A capability is `LIVE_VERIFIED` only when:
1. Its typed registry contract and version are registered in the single orchestrator.
2. The real canonical service is wired in the actual runtime composition.
3. Server-side identity, scope, grants and revision checks are enforced.
4. Inputs, units, dates/calendars, assumptions and abstention conditions are validated.
5. Side effects follow proposal/preview/approval/execution controls where required.
6. Persistence, idempotency, audit/provenance and fresh read-back are tested.
7. Positive, negative, authorization and stale/conflict tests pass on the exact commit.
8. Browser/runtime evidence exists where the user-facing workflow requires it.

## 7. Required update loop

After each slice, update the capability matrix and this roadmap with:
- issue/PR and exact tested SHA;
- canonical service and code paths;
- status and remaining gap;
- tests/commands and exact pass/skip/fail counts;
- runtime/database environment;
- browser and independent persistence evidence;
- blockers and next dependency.

This roadmap is additive to #2125 and its related issues. It does not replace the mandatory V1 minimum standard, change security policy, or authorize production data changes.

## Delivery record — the three P0 capabilities (2026-12-15)

Per the update loop above, each delivered slice records its PR and tested SHA,
its canonical services, its status and remaining gap.

**PR:** #2468 (`feat/ai-assistant-schedule-health`), commits `06a46e82f`
(`schedule.health_summary`), `c8fdd5976` (`scenario.simulate_impact`),
`4d0ff59f6` (`resource.check_availability`). Merged 2026-12-15 07:05:24Z as squash
`1ab097a32`, which `git merge-base --is-ancestor` confirms is on `main`; the separate
authorization this record was written waiting for arrived the same day.

### `schedule_health` — `schedule.health_summary`

- Canonical services: `PublishedScheduleFactsProvider` (Shared Scheduling Core
  facts), `P6BaselineUpdateAPI.compare`, `P6EarnedValueReadModelAPI.get`,
  `P6ResourceCapacityReadAPI.list_segments`, `LevelingLogService.list_logs`;
  code path `src/construction_pm/ai_action_read_tools.py`.
- Status: `WIRED_READ`, composed wherever the published-schedule facts and the
  read bags exist (preview composition and, through the same registry, the
  assistant and MCP tool lists). Every answer carries snapshot id, calculation
  run identity, data date, baseline id and engine identity; sections without
  source facts report `insufficient_data`/`not-composed` reasons.
- Tests: `tests/test_ai_action_schedule_health_tools.py` — 7 passed (registry
  contract, registry omission without a published snapshot, one full assistant
  turn through the real runtime and audit, three abstention reasons, the
  half-populated measurement refusal, the canonical baseline sections).
- Remaining gap: none inside the read contract; breadth grows with the P1
  service connections (full cost/EVM depth, quantitative risk).

### `simulate_schedule_impact` — `scenario.simulate_impact`

- Canonical services: `ScenarioService.create_reflection`/`require_reflection`,
  `P6ActivityMasterAPI`, `P6RelationshipAPI`, `P6CalendarAssignmentAPI`,
  `P6CalendarAPI.import_calendar`, `P6ScheduleSnapshotPublicationAPI.publish`,
  `PublishedScheduleFactsProvider`, `ScenarioDifferenceService.compare`, the
  project schedule-settings repository; code path
  `src/construction_pm/ai_action_scenario_tools.py`.
- Status: `WIRED_WRITE` in the preview composition (human approval required;
  the source project is never modified and its revision is re-read and proved
  unchanged). The reflection carries the source's calendars, calendar
  assignments and schedule settings through the canonical calendar API so the
  same authoritative calculation runs on the changed copy — the dependency the
  Scenario Service's own copy step does not provide.
- Tests: `tests/test_ai_action_scenario_simulate_tools.py` — 6 passed (registry
  contract, the explicit change-kind list, payload refusals, the session
  requirement, and one full journey: orchestrator propose → human approval →
  execution, asserting the changed row, the fresh calculation-run identity,
  the difference summary and source immutability).
- Remaining gap: the production composition and the MCP CLI do not yet wire
  `ScenarioService` (its home issue #1989), so the tool registers only where
  those services are composed. Resource/cost impact reports
  `insufficient_data` (the difference contract covers stored schedule fields);
  promotion/merge remains the separate future gate it was before.

### `check_resource_availability` — `resource.check_availability`

- Canonical services: `P6ResourceCapacityReadAPI.list_segments` (Max
  Units/Time segments), the resource-assignment repository (demand rows),
  `PublishedScheduleFactsProvider` (authoritative activity dates),
  `LevelingLogService.list_logs` (the leveling engine's own verdicts);
  code path `src/construction_pm/ai_action_read_tools.py`.
- Status: `WIRED_READ`. Overallocation is flagged only where capacity and
  assignments carry comparable units-per-time semantics; the stored reference
  rows carry totals without units-per-time and the tool answers
  `RESOURCE_UNITS_PER_TIME_MISSING` for them instead of inventing a spread.
  Nothing is re-leveled.
- Tests: `tests/test_ai_action_resource_availability_tools.py` — 3 passed
  (registry contract, window/payload refusals, one full assistant journey over
  the real composition: 40 resources, honest per-resource reasons, the
  narrow-window boundary case).
- Remaining gap: no unit-conversion path between `unit_basis` and assignment
  periods beyond exact matches (`RESOURCE_UNITS_PERIOD_MISMATCH` is reported,
  not resolved); a future slice can reuse the capacity API's
  `capacity_on(basis=...)` conversion once assignments carry their period.

**Runtime/database environment:** the preview SQLite composition
(`open_preview_runtime`) with `CUBI_AI_ACTIONS_ENABLED=1`, exercised through
the real orchestrator/registry/audit path; PostgreSQL compositions carry the
same services but were not re-run for this slice. **Independent persistence:**
the simulate journey asserts the reflection's stored rows, its published
snapshot input and the source's unchanged revision through fresh repository
reads.

### `generate_custom_report` — `report.run` + `report.export_run` (verified already connected)

- Canonical services: `ReportAPI.run_report` / `ReportAPI.export_run` over
  `ReportApplicationService` and `AuthoritativeReportDataset`; code path
  `src/construction_pm/ai_action_report_intelligence_tools.py` (specs
  `report.catalogue`, `report.list_definitions`, `report.read_definition`,
  `report.run`, `report.list_runs`, `report.read_run`, `report.export_run`).
- Status: **already connected** — Stage 0's rule applies: a genuinely connected
  capability is verified and its state updated rather than rebuilt.
  `report.run` takes the definition's declared `parameters` (an explicit binding
  narrows the run, an unknown parameter refuses it, a default binding fills what
  the engineer left out), stores an immutable run with its audit event and waits
  for human approval; `report.export_run` renders `csv`, `xlsx` or `pdf` with a
  content sha256 and refuses charts with `UNSUPPORTED_IN_REPORT_PIPELINE`
  instead of describing a table as a chart.
- Tests: `tests/test_ai_action_report_intelligence_tools.py` — **22 passed** on
  the merged tree, including the full assistant journey added for this
  capability (message → proposal → human approval → execution → export of the
  stored run) beside the existing catalogue, binding, refusal, immutability,
  export-format and authorization coverage; adjacent regression
  (`management report tools + registry + architecture contracts`) **44 passed**.
- Remaining gap: none inside the capability's acceptance boundary; charts and
  dashboards stay refused because the actual report pipeline does not render
  them, which the boundary explicitly allows.

### `log_field_event` — `field.log_event`

- Canonical services: `FieldOperationAPI` over `FieldOperationService` and the
  new durable `SQLiteFieldOperationRepository` (the in-memory repository proved
  the contract; this one persists the same records and the same append-only
  idempotency/audit trail); code paths
  `src/construction_pm/ai_action_field_tools.py`,
  `src/construction_pm/field_operations.py`, `src/construction_pm/field_operations_api.py`.
- Status: `WIRED_WRITE` in both the preview and production compositions. The
  named event kinds map onto the service's real enum (equipment breakdown →
  `issue`, safety observation → `safety`, NCR → `quality`, daily report →
  `daily_log`, plus `observation`, `inspection`, `punch`, `photo`); any other
  kind is refused with the supported list. The event type, the project scope,
  the timezone-aware date and a non-empty evidence payload are validated before
  a proposal exists; the write waits for human approval and the stored record is
  read back in the same execution.
- Tests: `tests/test_ai_action_field_tools.py` — **4 passed** (registry contract
  and the supported kind list, the four refusals, the SQLite
  persist/read-back/idempotency round trip, and the full assistant journey
  propose → approval → execution → read-back with a fresh-connection durability
  check). Focused AI-line regression **359 passed, 44 skipped, 0 failed**;
  adjacent registry/contracts/field-service suites **37 passed**.
- Deployment gap closed 2026-12-18: production passed `field_operations=None` because both
  field-operation repositories ran `CREATE TABLE` inside `__init__` and bound SQLite `?`
  placeholders, which is the CB-15 failure shape on the request-scoped proxy.
  `PostgresFieldOperationRepository` now serves the same five-method protocol over the
  canonical `field_operation` / `field_operation_audit` relations, holds the connection
  without touching it, and gets its schema from migration step 60
  (`field-operation-register`), which also applies the step-16 direct-API lock to both
  tables. `tests/test_field_operations_postgres_repository.py` (**14 passed**) and
  `tests/test_migrations_field_operation_register.py` (**5 passed**) pin the protocol, the
  replay, the refusal of a stale revision, the tenant scoping, the registry membership of
  `field.log_event` and the composition itself; the migration-tail pins in the sibling
  `tests/test_migrations_*.py` files moved with the new version — **116 passed, 6 skipped**
  over that whole set, all six skips `CONSTRUCTION_PM_POSTGRES_DSN` guards; the related
  production-composition and registry contracts (`tests/test_ai_action_field_tools.py`,
  the three `test_production_runtime_*.py` files, `tests/test_mcp_http_production_composition.py`,
  `tests/test_ai_action_tool_registry.py`, `tests/architecture/test_ai_action_tool_contracts.py`)
  recorded **59 passed**.
- Remaining gap: the field-assurance workflow layer (templates, inspection
  execution) is not exposed as tools yet; the event payload is free-form
  evidence and per-type schemas are a future refinement, not a refusal today.

### `draft_change_request` — `change.draft_request`

- Canonical services: `ChangeClaimAPI` over `ChangeClaimService` and the new
  durable `SQLiteChangeClaimRepository` (the in-memory repository proved the
  contract; this one persists the same records and the same append-only
  idempotency/audit trail); code paths
  `src/construction_pm/ai_action_change_tools.py`,
  `src/construction_pm/change_claims.py`, `src/construction_pm/change_claim_api.py`.
- Status: `WIRED_WRITE` in the preview and stdio compositions; the deployed
  composition reached the same state on 2026-12-18 (see the deployment-gap
  bullet below). The tool drafts a typed claim — `change`, `variation`,
  `notice` or `claim` —
  carrying its reason, its impact assumptions and the source revision it was
  estimated against, with optional evidence references; any other claim type is
  refused with the supported list, and a non-draft status is refused because
  approving or rejecting a claim is the domain flow's decision, never a
  natural-language write. The project scope, the timezone-aware date and the
  three required draft fields are validated before a proposal exists; the write
  waits for human approval and the stored draft is read back in the same
  execution.
- Tests: `tests/test_ai_action_change_tools.py` — **4 passed** (registry
  contract and the supported claim-type list, the refusals — unsupported type,
  non-draft status, naive timestamp, missing impact/source-revision, bad
  evidence refs — the SQLite persist/read-back/idempotency round trip, and the
  full assistant journey propose → approval → execution → read-back with a
  fresh-connection durability check). Focused regression (architecture
  contracts + tool registry + orchestrator + field tools) **63 passed**.
- Deployment gap closed 2026-12-18: production passed `change_claims=None`
  because the durable repository was SQLite-only, and an already-deployed
  PostgreSQL database had no `change_claim` relation to write to — the same
  CB-15 shape the field operations hit: a repository that issues
  `CREATE TABLE` in its constructor cannot be built over the request-scoped
  proxy. `PostgresChangeClaimRepository` now serves the six-method
  `ChangeClaimRepository` protocol over the canonical `change_claim` /
  `change_claim_audit` relations with `%s` binds, holds the connection without
  touching it, and gets its schema from migration step 61
  (`change-claim-register`), which also applies the step-16 direct-API lock to
  both tables; `production_runtime` composes the API from it.
  `tests/test_change_claims_postgres_repository.py` (**14 passed**) and
  `tests/test_migrations_change_claim_register.py` (**5 passed**) pin the protocol surface, the
  replay of an idempotency key, the refusal of a stale revision, the tenant scoping, the registry
  membership of `change.draft_request`, the composition, and that the lock is attributed to
  the step rather than only the store; the functional half runs on a real server in
  `tests/integration/test_postgres_change_claim_register_live.py`, because that path is what the
  `PostgreSQL Integration` job selects — a DSN-gated leg anywhere else is skipped by every runner
  that has no DSN and never reached by the one that has one. The same file was added for step 60,
  whose register had no live coverage at all. The migration-tail pins in the sibling
  `tests/test_migrations_*.py` files moved with the new version — **118 passed,
  6 skipped** over that set, every skip a `CONSTRUCTION_PM_POSTGRES_DSN` guard,
  and **146 passed, 8 skipped** with the two PostgreSQL repository files and the two integration
  live legs included. Related registry, production-composition and field suites recorded
  **98 passed**; `tests/test_ai_action_*.py` together with the change-claim repository,
  migration and integration legs recorded **546 passed, 2 skipped**. On Python 3.11 (the CI matrix floor) the three PostgreSQL
  repository files recorded **33 passed, 1 skipped** and the change-claim family
  **29 passed, 1 skipped**, the protocol member set read off the class body
  because `Protocol.__protocol_attrs__` is 3.12+. Disclosure: this host runs no
  PostgreSQL, so both integration live legs — the deployed gap reproduced and retired on
  a real server — execute for the first time in CI, and the step-61 leg's server-side
  round trip is claimed only once that job reports.
- Remaining gap: the domain's submit/approve/reject transitions stay behind the
  change/claim workflow API and are deliberately not exposed as tools; a
  status-transition capability would be a separate future slice.

**Blockers and next dependency:** conversational turns need the provider key
(`CUBI_AI_ENABLED`) — the deterministic command path runs every tool without
it. Production/MCP wiring of the scenario service is #1989's integration.
Next capability by the approved priority: P1 `check_compliance`, whose dependency
Project Checker #2370 landed on main 2026-12-15 19:51:57Z as squash `45438e72a`; the
record below is the slice that followed it the same day.

## Delivery record — `check_compliance` (2026-12-16)

**PR:** #2483 (`feat/ai-assistant-check-compliance`), tested SHA `43af247a8`,
branched from the Project Checker squash `45438e72a`. Merged 2026-12-15 21:28:49Z as
squash `fa6d97304`, on `main` by the same ancestry check.

**Deployment-gap PR:** #2547 (`line2/compliance-postgres-checker`), branched from main `18903fc8d`,
tested head `a12732437` (five commits: `0858645c7`, `f45be1476`, `9fb97e88f`, `264419efe`,
`a12732437`). Merged 2026-12-18 17:37:22Z as squash `feeb37d8f`; `git fetch origin main` reported
`18903fc8d..feeb37d8f` and `git branch -r --contains feeb37d8f` returned `origin/main`, so the landed
tip is the number this record cites. That PR is the landing of the step-63 register, the
`project_checker_sql` dialect layer, the deployed `compliance.*` composition and both defects found by
running the live legs on a real server — described in the two bullets below and, until now, recorded
here without a PR or a SHA.

**Tool #2370 first, for the record.** `TOOLS-001` (Project Checker) was already
complete and pushed before this slice; its only residual state was that it had
not been merged. It is now **completed → merged** as `45438e72a` (merged 2026-12-15
19:51:57Z). Two things about that wait deserve correcting in this document rather
than repeating: `147669301` is on that branch but was not its merged head — the
head that merged was `908aca8c8`, and because the merge squashed, neither is an
ancestor of `45438e72a`. And the blocker was not only the missing merge
authorization: main had drifted past the branch since it opened, and the
shortcut-catalogue table in this roadmap was stale, so both had to be reconciled
before the unit could land.

- Canonical services: `ProjectCheckerService` (`catalogue`, `available_projects`,
  `run`, `open_run`, `list_runs`, `report_html`) over `SQLiteProjectCheckerRunStore`,
  i.e. the same service the Project Checker dialog and the served
  `ProjectCheckReport.html` use; code path
  `src/construction_pm/ai_action_compliance_tools.py`.
- Status: `WIRED_READ` for `compliance.rule_set` and `compliance.run_checks`,
  both `project.read`, both composed on the preview runtime and the stdio connector
  `mcp_server_cli` that the Qoder plugin launches. On 2026-12-16 the deployed runtime did not
  carry them: `production_runtime` passed `compliance=None`, and this record's claim to "the three
  real compositions" was written against the SQLite path alone. Server-side scope comes from the
  session and the permission from the policy on every invocation; a checker bound to a different
  connection than the transaction manager refuses at boot
  (`AI_ACTION_COMPLIANCE_TOOL_TRANSACTION_CONNECTION_MISMATCH`) rather than
  storing a report nobody can open.
- Deployment gap closed 2026-12-18 (migration step 63, `project-checker-register`):
  `PostgresProjectCheckerRunStore` serves the same store protocol with `%s` binds over the
  canonical `project_checker_runs` / `project_checker_run_projects` relations, never commits (the
  run belongs to the execution transaction), and takes its schema from the appended step rather
  than a constructor, so it survives the request-scoped proxy (CB-15). A `project_checker_sql`
  dialect layer renders the 22 rules — authored once, in SQLite, and shown to the client as such —
  into what Postgres can plan: text casts on every concatenation operand, `string_agg` for
  `group_concat`, `%(name)s` binds, `information_schema` for the catalog. Step 63 also applies the
  step-16 direct-API lock to both relations. The two stores read one schema, so a report written
  on either engine reads back through the other.
- Honest limit of that landing, pinned by name: **20 of the 22 rules run on the converged
  deployment**. `FK-05` and `UK-04` stay `table_absent` because `p6_code_assignment`,
  `p6_code_definition` and `resources` have no DDL anywhere in the ledger. The dialog HTTP
  namespace `/p6/project-checker` is likewise still preview-only —
  `_build_project_checker_routes` requires a real SQLite connection — so a Postgres deployment now
  cites stored reports from the assistant while its browser dialog 404s.
- Tests measured on the 2026-12-18 tree, this unit's related legs only: **595 passed, 10 skipped**.
  New offline files `tests/test_migrations_project_checker_register.py` (6),
  `tests/test_project_checker_postgres_store.py` (13) and `tests/test_project_checker_dialect.py`
  (17), plus two composition cases in `tests/test_ai_action_compliance_tools.py` (**15 passed** now:
  the deployed builder is asserted to compose a `PostgresProjectCheckerRunStore` while touching a
  request proxy that raises on any statement, and to still refuse a checker bound elsewhere).
  Re-running the same tree: Project Checker family **108 passed**; assistant families (compliance,
  risk, coaching, bid) + production-runtime wiring architecture contracts **177 passed, 3 skipped**;
  every `tests/test_migrations_*.py` **160 passed, 6 skipped** — the 18 sibling files whose pinned
  registry tail this step moved were repaired, not relaxed; boot DDL / readiness / schema bootstrap
  **21 passed**; tool registry + tool contracts + gateway-postgres **28 passed, 1 skipped**;
  stdio connector + MCP composition + plugin package + preview runtime **101 passed**. Every local skip
  is a Postgres DSN guard (`CONSTRUCTION_PM_POSTGRES_DSN` ×9, `P6_TEST_POSTGRES_DSN` ×1), which is exactly
  why that count could not be the last word. The first CI boot of this head (`0858645c7`) measured
  **5 failed on `test (3.13)`** and **2 failed on `postgres`**, and all five were claims this unit moved:
  `tests/test_migrations_ai_action_idempotency.py`, `tests/test_migrations_summary_register.py` and
  `tests/test_migrations_summary_baseline_register.py` each carry their own DSN-gated live half, which
  skips locally and so kept pinning the pre-63 registry tail, and the new live leg read
  `information_schema.columns` without `table_schema = current_schema()` on a server that sibling live
  legs also write to, while creating its SQLite registry table twice. `f45be1476` extends each tail to
  name step 63 and scopes/repairs the live leg — no assertion was widened, inverted or removed, and each
  repaired tail now asserts one more step than it did. Measured again on that tree: **32 passed,
  7 skipped** across the five files (every skip the same DSN guard) and **45 passed** for the checker
  composition, dialect and store files.
  `tests/integration/test_postgres_project_checker_live.py` (3 legs) is selected by path in the
  `PostgreSQL Integration` job, where a real server answers it. Two defects came out of writing this
  half, one in the translation and one in the shipped code. `SELECT (…) || '…'` cast the leading keyword
  instead of the parenthesised subquery. Then, on the second CI boot (`f45be1476`, where the register
  converged and all 20 runnable rules planned), leg 3 reached `build_report` and died in
  `_activity_count`: the scanned-activity count is the one statement the run builds inline rather than as
  a mapped rule, and it kept SQLite's `?` markers, which psycopg reads as a query with *no* placeholders —
  `psycopg.ProgrammingError: the query has 0 placeholders but 3 parameters were passed`. That is the
  deployed 500 on every `compliance.run_checks` call, with the register present and correct, and nothing
  short of a real server could have shown it: the statement is valid SQLite and the fake-engine tests
  translate binds rather than parsing them. `264419efe` threads the run's own engine decision into that
  statement and pins it twice — offline in `tests/test_project_checker_dialect.py`, on the server in
  leg 3 (`activities_scanned == 1` over the seeded pair). The gate on the exact head `a12732437`: the
  `PostgreSQL Integration` job measured **269 passed in 42.67s** (the red head measured 1 failed +
  268 passed — the same 269, so the three live legs ran on the server rather than being collected and
  skipped), and `test (3.11)`, `test (3.12)` and `test (3.13)` each measured **10158 passed,
  25 skipped, 17 subtests passed** (the red head: 5 failed / 10129 passed). All nine checks on that
  head completed successfully, with no third-party red; the merge followed the owner's explicit yes.
- Acceptance boundary, enforced rather than narrated: only the mapped rule set
  (`cubi-project-checker.v1`, 22 checks over the business-rule, foreign-key and
  unique-key groups) runs. A request naming DCMA 14-point, PMBOK or ISO-19650 /
  ISO-21500 is refused with its own `..._UNMAPPED` code inside `validate_payload`,
  which is before the executor starts — so the refusal is stored verbatim instead
  of as `AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN`, and no report row exists that
  could be delivered under a standard's name. Every run also carries
  `standards_note` and the published `unmapped_standards` reasons.
- Tests: `tests/test_ai_action_compliance_tools.py` — **13 passed**. Four of them
  run through the real assistant composition rather than a unit call: the
  rule-set read (22 checks, SQL withheld unless `detail="full"`, citations carried
  without inventing any), a full run whose cited digest matches `open_run` and
  whose HTML the dialog can serve, the same-second retry collapsing onto one
  register row, and a minute-earlier identical-findings run named as
  `prior_run_with_same_findings` (proved with the service clock, not a mock). The
  last one is the acceptance boundary from the assistant surface: after the DCMA
  refusal, `list_runs` is empty. Group and priority selection narrow the report,
  never the vocabulary, against the catalogue's own published threshold.
  Regression on the same tree: architecture contracts + capability registration +
  tool registry + assistant orchestration **48 passed**; the Project Checker
  family **78 passed**; MCP HTTP composition + stdio connector composition +
  plugin package + preview runtime **74 passed**. `compile()` over all seven
  touched modules.
- Runtime/database environment: Python 3.13 on Windows, `PYTHONPATH=src`,
  `py -3 -m pytest … -q -p no:cacheprovider`; SQLite in the temp preview file
  `open_preview_runtime` creates per test (plus `:memory:` for the unit-level
  cases). When the SQLite slice landed, GitHub Actions was billing-blocked for this organization
  (every job reported 0 steps), so the local run above was the gate; by 2026-12-18 the jobs ran real
  steps again, and the follow-up's gate is the Actions measurement quoted there — the local run and
  the CI run are two legs of one gate, not replacements for each other.
- Remaining gap: no browser evidence yet for the assistant surface, which is why
  the status is `WIRED_READ` and not `LIVE_VERIFIED` (§6 item 8); the rule set
  covers stored-data integrity, and the standards named in the acceptance boundary
  stay unmapped until someone produces a rule-by-rule mapping with evidence and a
  version.

**Incidental finding, not this unit's:** at `45438e72a`, `tests/test_help_quote_pairing.py`
was red in two tests (`test_repaired_ranges_keep_their_verdicts`,
`test_no_blind_creep_in_the_touched_files`: 24 blind cites against a pinned ceiling
of 14 in `apps/web/e2e/projects-scenario-e2e.mjs`). At the current main tip
`9befc3418` the same file passes 7/7, so #2478 already repaired it; this slice
touches none of its inputs.

**Next capability by the approved priority:** none is left un-wired in the section 3 table —
`coordinate_team_tasks` closes its last row, so the four Stage-4 records below each carry the head
their own gate measured. What is open is no longer a capability id but the boundaries those records
name: the write side of the section 3 read-only boundary and the Postgres-DSN boundary each record
repeats. Two boundaries those records left open have since closed, and each is recorded where it was
found rather than here: the browser/runtime evidence of section 6 item 8, which the native-browser
assistant witness (2026-12-17, last record) measured and closed, and the deployment-side absences
listed under Table E of
`docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md` — all thirteen family ids compose on the
deployed Postgres runtime now, `field_operations` through migration step 60 and `change_claims`
through 61 (2026-12-18), `procurement.*` through 62 and `compliance.*` through 63 (2026-12-18, PR
#2547).

## Delivery record — `identify_project_risks` (2026-12-16)

**PR:** #2491 (`feat/ai-assistant-identify-project-risks`), squash `72547d648`,
merged 2026-12-16 05:19:25Z. Tested head `b860e7258` (this unit + main `586d860c7`).

- Tools: `risk.register_read` and `risk.identify`, both `project.read`, composed once
  through `build_ai_action_tools` and exposed on the preview runtime and the stdio
  connector `mcp_server_cli`. The deployed Postgres runtime passed
  `compliance=None`, `change_claims=None`, `field_operations=None`, `checker=None` —
  absent, not stubbed, because those stores are SQLite-only and their constructors run
  DDL on the request-scoped proxy (§4 composition rule, CB-15). All four have since closed
  on the deployed runtime: `field_operations` through migration step 60 and `change_claims`
  through step 61 (2026-12-18), then `compliance` and the `checker` the risk tools read
  through step 63 (2026-12-18, recorded under `check_compliance` above) — one
  `ProjectCheckerService` object, composed over the deployment's own connection, is handed to
  `build_risk_dependencies` (`src/construction_pm/deployment/production_runtime.py:1708`, whose `checker=`
  keyword at `:1701` carries that same object), so
  `risk.identify` no longer takes the `RISK_CHECKER_SERVICE_NOT_COMPOSED` branch on that backend.
  The proof is the composition seam itself — `tests/test_ai_action_compliance_tools.py` builds the
  dependencies over a proxy that raises on any statement; no live test yet reads a deployed
  register row back through the risk surface.
- Acceptance boundary from §3, enforced as refusals rather than prose: observed facts and
  inferred candidates are two separate arrays; the nine declared rules `RISK-R1`…`RISK-R9`
  are published under `rules_version = identify-project-risks-rules-v1`; candidates carry
  `probability/impact/score/exposure_level = null` with `RISK_RATING_METHOD_REQUIRED`;
  Monte Carlo refuses with `RISK_MONTE_CARLO_INPUTS_REQUIRED`,
  `..._DISTRIBUTION_SET_UNAPPROVED`, `..._ENGINE_NOT_COMPOSED`. Exposure is cited from the
  register's own derivation and pinned by a test that recomputes all 25 cells.
- The checker is read, never run: the newest **stored** run is opened through `list_runs` →
  `open_run` with a digest read-back, and degrades to a named absence instead of a stub.
- Two blockers this gate found in code that is not this unit's, both proved pre-existing on
  `main` and fixed here: a naive `datetime.now()` fallback in
  `http/project_checker_routes.py` (which converts a signed-in administrator's session into
  401 `SESSION_REQUIRED`), and composition-time DDL in the deployed runtime (which makes
  `get_runtime()` raise for every route). See the PR body for the proof of each.
- Evidence on `b860e7258`: ten disjoint chunks over 507 files, every `CHUNK_i_exit=0`,
  **6147 passed / 61 skipped** recomputed from the markers (4177 s), `GATE_VERDICT=GREEN`;
  `COVERAGE_PROOF=PASS` on node ids (6208 chunk items = 6208 full items, inventory digest
  `6e59efe30549`); all 61 skips itemized as Postgres DSN guards. An earlier leg on
  `42ee54d71` recorded 6127 / 61 with the same partition shape.
- Status: `WIRED_READ`. Not `LIVE_VERIFIED`: §6 item 8 (browser evidence for the assistant
  surface) is still open, and no DSN was pointed at the Postgres instance another delivery
  line is using on port 5433.

## Delivery record — `start_training_session` (2026-12-16)

**PR:** #2493 (`feat/ai-assistant-start-training-session`), squash `e4fdeb522`,
merged 2026-12-16 12:45:47Z.

- Tools: the `coaching.*` surface over the versioned playbook (lessons per skill level) and
  persisted coaching sessions, with migration step 54 owning the session store.
- Pre-flight readiness is an internal service first, answering
  `READY` / `READY_WITH_WARNINGS` / `BLOCKED` for each lesson and activity, and the reference
  fixtures `CUBI-REF-001/002/003` stay immutable: the guard digests the bundle before and
  after the answer and reports `bundle_digest_before` / `bundle_digest_after`, with the
  positive case (stable register) and the negative case (a moved register must disagree)
  both covered — `tests/test_ai_action_coaching_tools.py`.
- Read-only against reference data; session progress is the only thing persisted, which is
  what §3 item 4 asks for.
- Evidence: the whole-repo chunked gate on the tested head recorded **6347 passed /
  61 skipped / 0 failed** over 5848 s (97.5 min) with every chunk `exit=0` and
  `GATE_VERDICT=GREEN`; see the PR body for the chunk table and the partition proof.
- Status: `WIRED_READ`.

## Delivery record — `compare_contractor_bids` (2026-12-16)

**PR:** #2500 (`feat/ai-assistant-compare-contractor-bids`), tested head `357d4e4c9`
(this unit + main `59a3d1a29`), squash `70f900421`, merged 2026-12-16 20:26:05Z. Landing proved
by tree equality, not by a merge-status flag: every one of the unit's 13 files is the identical blob on
`main`, `git diff --name-only c74a969f4 70f900421` is exactly those 13 files, and the `main` tree equals
`git merge-tree --write-tree c74a969f4 357d4e4c9` (`75ed42fe3`); the same instrument run against
`c74a969f4` as a fake landed tip reports FAIL. The first proof run was wrong (`files landed: 37`)
because `--pre-main` was pinned to `59a3d1a29` while main had advanced to `c74a969f4` by 24 documentation
files, none under `src/` or `tests/`.

- Tools: `procurement.bid_read`, `procurement.bid_policy_read`, `procurement.bid_compare`,
  all `project.read`, all composed on the preview runtime and the stdio connector; the
  deployed Postgres runtime passed `bids=None` until 2026-12-18 because
  `SQLiteBackendP0Repository` was the only persisting P0 register and it runs DDL in its
  constructor, which is the CB-15 shape on the request-scoped proxy.
- Deployment gap closed 2026-12-18: `PostgresBackendP0Repository` now serves the same
  three-method `BackendP0Repository` protocol (`save`, `get`, `list_records`) with `%s`
  binds over the canonical `backend_p0_records` relation, holds the connection without
  touching it, and gets its schema from migration step 62 (`procurement-register`), which
  also applies the step-16 direct-API lock to both relations. `compare_contractor_bids`
  therefore composes on the deployed runtime, not only on preview and the connector.
- Acceptance boundary from §3 item 6: criteria, weights and eligibility rules are the buyer's
  approved tenant data on the RFQ, never invented; a missing FX row makes the bid
  non-comparable instead of estimated at par; a lone bid is never ranked
  (`BID_RANKING_WITHHELD_INSUFFICIENT`); an unmeasured criterion abstains rather than scoring
  zero; unit mismatch refuses unless the policy declares an equivalence.
- Two shared-code defects this gate found and fixed: a stored quote could not be read back at
  all (`date.fromisoformat` on a value serialized from a `datetime` that
  `isinstance(x, date)` admitted), and the eligibility rule compared an instant against the
  comparison day. The reader now trims to the calendar day (`_day` in
  `backend_p0/persistence.py`) and the engine reads `_valid_until_day(quote)`.
- Evidence on `357d4e4c9`: ten disjoint chunks over 516 files, every `CHUNK_i_exit=0`,
  **6480 passed / 63 skipped / 0 failed / 0 errors** recomputed independently
  (6721 s = 112.0 min); `COVERAGE_PROOF=PASS` on pytest node ids (6543 chunk items = 6543
  full items, 0 missing, 0 extra, inventory digest `6d34cdcba93e`) with a planted-withhold
  control that reports FAIL; all 63 skips reconciled per chunk to three Postgres DSN guards;
  mutation control **5/5** with byte-identical restoration.
- CI: unlike the four capability units before it, this one lands with an exact-head GitHub
  Actions witness — `ConstructionPM CI` on Python 3.11/3.12/3.13 runs `pytest -q` over the
  whole `tests/` tree, including the subdirectory suites the local partition does not claim.
- Post-merge CI on the landed tip is blocked by infrastructure, not by this code: `test (3.11/3.12/3.13)`,
  `postgres` and `postgres-sync` all fail inside `Initialize containers` on
  `docker pull postgres:16` → `https://auth.docker.io/token: 429 Too Many Requests`, with zero test steps
  executed, on attempt 1 and attempt 2 alike (20:32Z). `Client Typecheck`, the one workflow that pulls no
  image, is green on `70f900421`, and the same three workflows were green on the pre-merge main
  `c74a969f4` and on the tested head. Re-runs continue until the anonymous-pull quota clears; the verdict
  for the landed tree rests on the local whole-repo gate plus this PR's exact-head CI.
- Status: `WIRED_READ`, composed on the preview runtime, the stdio connector and — from
  migration step 62 onward — the deployed Postgres runtime.


## Delivery record — `coordinate_team_tasks` (2026-12-17)

**PR:** #2507 (`feat/ai-assistant-coordinate-team-tasks`), branched from main `d5717a9fd`,
gate measured on `0684a7d54`, rebased onto main `c8e4f76e0` as `67a24dbbf` (the upstream delta is
docs-only; `git diff 0684a7d54 67a24dbbf -- src tests` is empty, so the gate surface is byte-identical
and 167 focused/architecture tests were re-run green on the landed head), squash `a0a7e6445`,
merged 2026-12-17T02:17:38Z.

- Tools: `team.task_read`, `team.briefing_prepare`, `team.collaboration_roster` — all
  `project.read`, all composed once through `build_ai_action_tools` and exposed on all three
  surfaces: the preview runtime (49 tools measured), the stdio connector (47 registrations
  measured, 44 discoverable by a `write`-level member) and the deployed Postgres runtime. This is
  the first capability family to reach the deployed runtime since the risk surface, and the reason
  is a measured property of the stores, not a choice: both Enterprise task repository constructors
  only hold a connection, and the schema arrives with the migration registry, so neither hits the
  CB-15 composition-time-DDL shape that kept `compliance.*` and `procurement.*` absent there until
  migration steps 62 and 63 (2026-12-18) gave both registers a PostgreSQL implementation.
- The derivation lives in `team_coordination.py`: pure functions over the canonical
  `EnterpriseTask` vocabulary, no SQL, no writes, and every claim attributable to a published rule.
  Ten derivation rules `TEAM-B1`…`TEAM-B10` and five follow-up rules `TEAM-P1`…`TEAM-P5` are
  published under `rules_version = coordinate-team-tasks-rules-v1`; an answer cites the rule ids it
  used, and the architecture contract asserts both surfaces carry the ids.
- Acceptance boundary from §3 item 3 ("begin read-only"), enforced as refusals rather than prose: a
  payload naming a write verb (`assign_to`, `notify`, `schedule_meeting`, `complete_task`) is refused
  as `TEAM_TASK_WRITE_FIELD_UNSUPPORTED` before the register is read — proved by a store spy that
  records zero calls — and every follow-up carries `execution: "not-executed"` plus the permission
  and canonical gate it would need. `writes: "none"` is measurable: rows, revisions and audit events
  are identical after all three tools run.
- Three honesty instruments, each with a planted negative control so a passing verdict means
  something: a page probe (`limit + 1`) turns a full page into `TASK_POPULATION_MAY_BE_TRUNCATED`
  and removes the census claim; bounded dependency reads (cap 40, tenant-scoped) resolve a blocker
  that fell outside the page and leave a cross-project dependency unresolved rather than half-quoted;
  the roster is read from the single writer of project grants and reports three states
  (`roster-read` / `roster-not-composed` / `roster-read-failed`), so an account outside the roster is
  named only when a roster was actually read.
- Two things the register does not have are named rather than invented: task rows carry no
  `project_revision`, so provenance publishes `task_register_is_revision_scoped: false` and echoes
  the caller's revision without filtering on it; and `EnterpriseTaskReferenceType` has no issue
  member, so an "issue resolution" line is answered from each task's stored `completed_at` and the
  missing link is reported.
- Two defects in this unit's own code that its tests found and fixed while being written: a blocked
  task whose dependency chain was never read was being reported as having *no visible cause*
  (TEAM-B6 over-claiming — the claim now requires the chain to have been read, and a read chain with
  no open dependency still reports it), and the team-assignment gap cited `TEAM-B9` (roster) instead
  of `TEAM-B8` (ownership).
- Tests: `tests/test_team_coordination.py` (64) and `tests/test_ai_action_team_tools.py` (59) —
  refusals, windows, truncation honesty, dependency closure, roster integrity, scope and identity,
  end-to-end against the real SQLite register and the real collaboration store, and read-back
  digests with the planted drift on both sides. `tests/architecture/test_ai_action_tool_contracts.py`
  gains the both-surfaces assertion for the three ids.
- Evidence on `0684a7d54`: 10 disjoint chunks (9 x 55 + 23 files) over 518 scope files, every
  `CHUNK_i_exit=0`, 6604 passed / 63 skipped / 0 failed / 0 errors / 17 subtests recomputed from the
  markers (70.7 min wall), `GATE_VERDICT=GREEN`; `COVERAGE_PROOF=PASS` on
  pytest node ids (6667 collected, zero overlap, zero missing, per-chunk collected == passed + skipped)
  with a planted-withhold control reporting FAIL (366 ids missing); all 63 skips reconciled to
  named DSN-absent reasons across 22 files; mutation control 6/6 with byte-identical restoration.
- Landing proof on `a0a7e6445` (parent `fb920a7ae`, branch head `67a24dbbf`): all 14 files byte-identical
  between main and the tested branch head, the landed file set is exactly those 14, main's tree equals
  the `merge-tree` prediction, and the squash leaves the branch a non-ancestor. The same checks run
  against the pre-merge tip fail on three of four, so the verdict is capable of failing.
- Exact-head CI on `67a24dbbf`: `test (3.11)` 11m14s, `test (3.12)` 15m47s, `test (3.13)` 20m33s,
  `postgres` and the four `typecheck (apps/*)` jobs all pass; the only red checks are the two Vercel
  deployment contexts that were already failing on main before this unit.
- Status: `WIRED_READ`, written against `67a24dbbf`, when §6 item 8 had no browser evidence at all. That
  reason is closed by the native-browser assistant witness below — `S1-TEAM PASS - the team capability
  answers from the same register the panel uses` measures this capability's tools in the shipped page —
  and the status does not move to `LIVE_VERIFIED` on it, because the second boundary named here stands:
  no DSN was pointed at the Postgres instance another delivery line is using on port 5433.

## Delivery record — native-browser assistant witness, §6 item 8 (2026-12-17)

**PR:** #2513 (`feat/ai-assistant-native-browser-witness`), branched from main `52e920eb8`, landed as
`d7a09bf2c18c24706be04563b1cb8f1b7acf15a7` at 2026-12-17T20:35:51Z — merged by the repository owner, not
by the agent that produced the evidence. Last tested branch head `2acdd67dcdfe063947c16c328cb160538189e1cd`.
Evidence: `docs/workspace/evidence/assistant-native-browser-witness-2026-12-17/` — 13 screenshots, the
ledger pairs for each leg plus the runs they superseded, the witness/contract/control tools, and
`code-digests.txt` over every shipped artifact except the two files that certify that ledger, which cannot
pin themselves.

- The instrument is a browser driver (`apps/web/e2e/assistant-native-witness.mjs`) that opens real pages
  on the preview runtime, types real `/command` lines into the shipped panel, and files every assistant
  turn against the document that issued it. Six surfaces are mapped in the ledger header — `S0 /preview/health`,
  `S1 /ai-workbench`, `S1-FA /ai-workbench?lang=fa`, `S2 /app`, `S3 /cubi/workspace`, `S4 /platform/` — and
  21 scenario rows ran on the grant-carrying leg. The enabled leg prints `WITNESS_VERDICT=PASS  2026-12-17T16:42:22Z`
  and the four-leg rollup is `TRIO_VERDICT=PASS`.
- **Read grant** is measured, not asserted: the same `/risk.identify` line that answers with a structured
  read on the granted surface is answered `503` with the code `AI_ASSISTANT_NOT_CONFIGURED` on the unmounted
  one, and the fallback leg's ledger records that turn with its status code rather than a friendly sentence
  (`S5-FALLBACK PASS - the unmounted surface refuses, and the panel says so out loud`,
  `S6-REFUSED PASS - the workspace panel reports unavailability instead of answering`). The refusal is the
  success condition, so the leg that fabricates a green answer would be red.
- **Health honesty** is read from the routes: `S0-COMPOSED PASS - the health block reports the turn surface
  the routes really hold`, and `S5-HEALTH PASS - the health block does not claim a surface the routes do
  not hold`. Model prose cannot set that verdict; the health payload is fetched and compared.
- **Executed-read wording** is bounded by counted zeros in the enabled ledger: `evidence cells claiming a
  read with no measurement behind them: 0`, `assistant messages carrying stand-in text: 0`,
  `assistant turns filed against no surface: 0`, `assistant turns with no verifiable issuing document: 0`,
  `5xx api responses: 0 (turn route 0, other api 0)` — and `S1-EMPTYREAD PASS - an executed read over an
  empty register reports the zero it measured`, which is the case a fabricated "read executed" claim cannot pass.
- The repaint defect this unit found in the product is fixed and proved with a before/after pair:
  `S2-RACE PASS - an answer that arrives across a repaint reaches the visible panel`, archived as
  `assistant-native-race-before.json` / `assistant-native-race-after.json` and covered by a CI-side test.
- Every verdict can fail, and each control that fires is recorded: the planted legs print
  `WITNESS_VERDICT=FAIL plant armed=S2-RACE,S1-UNKNOWN,S0-COMPOSED fired=S0-COMPOSED,S1-UNKNOWN,S2-RACE plant_coverage=COMPLETE`
  and `WITNESS_VERDICT=FAIL plant armed=S5-HEALTH fired=S5-HEALTH plant_coverage=COMPLETE`, each with
  `plant_measurement=COMPLETE` — the forced reds are attributed per row, not counted as noise; a driver
  field collision is refused outright (`DRIVER_FIELD_COLLISION S0-COMPOSED: status`); the digest list
  carries `planted_mismatch_control=PASS`.
- Backend gate for the unit: ten disjoint chunks, `SUITE_FINISHED failed=0 head=76763203f20abad3fd30f34e0f7629ec564965fc`
  with `SUITE_SUM_VERDICT=partition_ok collected=9808 module_skips=40 executed=9848` and node-id partition
  `id_partition=2026-12-17T10:12:36Z ids_from_chunks=9808 ids_from_tree=9808 id_cmp=0 collect_bad=0 tree_collect_exit=0`;
  skips itemized as `SKIP_ITEMIZATION=COMPLETE` with
  `reason_groups=14 itemized=401 counted=401`, whose own control prints
  `SKIP_ITEMIZATION=RED_AS_PLANTED itemized=383 counted=401`, and the partition instrument refuses a
  withheld chunk with `ID_PARTITION_REFUSED only_in_chunks=0 only_in_tree=29`. No file under `src/` or
  `tests/` differs between that gate head and the landed head; the exact-head CI ran nine checks
  green at `2acdd67dcdfe063947c16c328cb160538189e1cd`, archived in `logs/ci-checks-2acdd67dc.txt`
  (contexts `test (3.11)`, `test (3.12)`, `test (3.13)`, four `typecheck (apps/*)`, `web` and
  `Vercel Preview Comments`).
  The head this record was filed at, `8c29d068d`, is archived the same way at logs/ci-checks-8c29d068d.txt:
  eight checks, every one
  completed and success, with no web context, because that head changes only docs/ and the path filter of the
  web workflow matches apps/web/** — the condition this record disclosed rather than discovered afterwards.
  Commits added to the same branch afterwards run the same docs-only set, and this record does not claim their
  result before the API readback for that exact sha is in hand.
- The RAM-threshold question is answered in `assistant-ram-threshold-disclosure.md`: the only lowered gate
  in this bundle is 2.0 GB → 1.5 GB for the *chunked* legs, and the sensitivity comparison holds the result
  constant across the threshold — `RAM_SENS_VERDICT=PASS identical counts (78 passed, 188 skipped, no
  failures) at free_gb=2.52 and free_gb=1.78; low pass inside the 1.45-1.95 window: yes; durations 63s vs 58s`.
  A second attempt that never reached the armed window is filed as a refusal (`RAM_SENS_REFUSED
  never_reached_high_window`), not as a pass.
- Three verdicts stay separate, per the mission's rule that a hosted green cannot stand in for a local
  resource grant: `RAM_INSTRUMENT_PASS` on the instrumented Windows host
  (`RAM_CI head=98a1efb56e90d6750abadb2429c9d511e66d8033 platform=win32 node=v26.10.0 runner=local image=n/a assertions=17 pass=17 fail=0 skip=0 missing=none`,
  `RAM_CI_VERDICT=PASS assertions=17 host_read=executed`); `REMOTE_CI_PASS` on the hosted Linux runner
  (`RAM_WRAPPER platform=linux RAM_CI head=52b7c64370b4103e050ee33ef5bc3ca07e36da44 platform=linux node=v22.23.5 runner=GitHub Actions 1000092504 image=ubuntu26 assertions=17 pass=15 fail=0 skip=2 missing=none`,
  `RAM_CONTROLS platform=linux verdict=PASS`, `DISCLOSURE_QUOTES quoted=18 missing=0 control=planted_mismatch_detected(1)`,
  and the web rollups with `# tests 2452`, `# tests 16`, `# tests 8`, `# tests 18`, `# tests 3` each
  followed by `# fail 0`); and `LOCAL_RESOURCE_GATE_PASS`, which rests on the host's own
  `GlobalMemoryStatusEx` reads above and on nothing the runners printed — off the instrumented host the
  instrument prints `LOCAL_RESOURCE_GATE=not_proven_here` instead.
  `RAM_CONTROL_VERDICT=PASS unset_refused=68 duration_refused=69 replay_green=0 differ_refused=66 counts_mutant=PASS duration_mutant=PASS`
  covers the two guards independently: each single-guard mutant condemns exactly one guard and no unrelated
  one, and `counts_mutant=PASS` here means the mutant was caught by its own guard, not that it passed.
- The scoped workflow that would run those hosted legs on every push
  (`.github/workflows/assistant-ram-instrument.yml`) is authored but not delivered: the token on the
  instrumented machine is an OAuth App token without the `workflow` scope, so the file cannot be pushed.
  The hosted readback above is the extract of the `web` job at `2acdd67dc`
  (`logs/ram-instrument-ci-ubuntu.log`, run `50146926507`), whose checked-out sha is the pull-request
  merge ref `52b7c6437`, not the raw tip — recorded there rather than glossed.
- Landing proof on `d7a09bf2c` (parent `52e920eb8`, tested head `2acdd67dc`): `my_delta=281 landed_delta=281
  only_in_landed=0 only_in_mine=0`, `blob_identity checked=281 mismatched=0`, and the squash tree equals the
  `merge-tree` prediction (`40b755745`). The proof refuses a planted path that was never shipped
  (`control_planted_path_detected=True`) and fails against the near-miss parent head
  (`control_wrong_head_blob_mismatches=3`), so `LANDING_PROOF verdict=PASS pre=52e920eb8 squash=d7a09bf2c
  files=281` is a verdict that could have been red.
- The digest ledger carried a defect of its own, and the repair is measured with the repaired instrument. The
  pins were taken from the working copy, but this bundle ships `* text eol=lf`, so git stores every text blob
  with LF and a reader on another platform cannot reproduce them. The new verifier compares each pin against
  the object git stores: on main it reports
  `DIGEST_BLOB_VERIFY verdict=FAIL entries=273 pin_not_blob=69` (63 artifact rows and 6 tested-code rows), on
  the head before this fix `DIGEST_BLOB_VERIFY verdict=FAIL entries=282 pin_not_blob=70`, and after re-pinning
  `DIGEST_BLOB_VERIFY verdict=PASS entries=283 pin_not_blob=0` with `artifacts entries=271 pin_not_blob=0` and
  `tested_code_sha entries=12 pin_not_blob=0`. The re-pinned ledger prints
  `stored_object_digests=true gitattributes_eol=lf` above its rows, reports `newline_fold_control=PASS`, and
  the two planted mismatches still trip it: `control_appended_line_rejected=True control_fabricated_pin_rejected=True`. All three runs, both reds and the green, are archived in
  logs/digest-blob-verify.log, one of the two measurement files that code-digests.txt refuses to pin, because a
  verification of a checksum list cannot be certified by that list. A second instrument exports the tree with
  autocrlf and eol conversion switched off — the bytes a Linux clone receives — and re-hashes the whole ledger
  rather than a sample: `UNIX_EXPORT_VERIFY verdict=PASS` at `pin_mismatches=0`, including the thirteen PNG rows
  whose binary content is never eol-converted (`bundle_files_still_crlf=13 png_rows_pinned=13`). That run is in
  logs/digest-unix-export.log, excluded from pinning for the same reason.
- Status: this closes §6 item 8 for the assistant surface — it does not move any Stage-4 capability row to
  `LIVE_VERIFIED`. The write side of the §3 read-only boundary, the Postgres-DSN boundary named above, and
  the undelivered scoped workflow remain open, and the per-capability records keep the heads their own gates
  measured.
- The quotes on this page are checked by the bundle's own instrument, `tools/assistant-record-quotes.py`,
  whose run is archived as logs/record-quote-scan.log. The scan reads the archive's measurements only - never
  this section, and never the tool sources, which are allowed to contain lines that were invented to be
  refused. tools/mutant-record-quotes.py (logs/record-quote-mutant-control.log) proves that scanner can fail:
  it plants a nonce quote into this page, requires the scan to exit 66 naming it, and restores the page
  byte-for-byte.

## Delivery record — `document.search` / `document.read` / `document.version` (2026-12-20)

**PR:** #2615 (`feat/ai-assistant-documents-2026-12-20`), branched from main `0b307a370`,
code commit `2d48fb11a`.

This closes the Work Products and Documents slice of #2125 §4 and gap G-10 — the first of the
missing tool families named by the 2026-12-19 remaining-work report (`import / document / audit /
progress`). All three ids are `action="read"` on `project.read`, composed once through
`build_ai_action_tools(documents=...)` and reachable on the preview runtime (52 tools measured),
the stdio connector (50 registrations measured, stderr prints 50) and the deployed Postgres
runtime (76 by the composition arithmetic, bound to the existing `document_api`).

- Canonical service: `DocumentAPI` (`src/construction_pm/document_api.py`) over
  `DocumentApplicationService`; code path `src/construction_pm/ai_action_document_tools.py`.
- `document.search` is the canonical library filter over document id and title (not full-text
  content search); `document.read` returns the stored record and revision; `document.version`
  lists the append-only content versions with their sha256 hashes, uploader and scan verdict.
  Scope is the authenticated session and the grant is re-read through the project access
  resolver; undeclared or write-shaped payload fields are refused before any read.
- Ten-language routing: new `document` concept (`intelligence/concepts.py`) and three
  `TOOL_HINTS` (`intelligence/language/lexicon.py`); "show documents" resolves to
  `document.search` in all ten languages against the full registry.
- Tests on the code commit: `tests/test_ai_action_document_tools.py` (15), the ten-language
  additions in `tests/test_intelligence_language_engine.py` (183 total), architecture contracts
  and production documents wiring (23), intelligence/registry regressions (168), MCP/footprint
  (64), adjacent assistant/production/MCP suites (104). All green locally; CI carries the
  combined-tree gate.
- Status: `WIRED_READ`. Remaining gap: full-text content search and document history events
  stay outside this slice; the deployed-runtime and browser evidence that would raise it to
  `LIVE_VERIFIED` is unchanged from the other Table E rows (gap 2/7). Next open families from the
  same report: `import.*`, `audit.read`, `progress.read`/`tracking.read`, `knowledge.*`,
  `workspace.read`/`activity.read`/`project.read`, `schedule.calculate`/`schedule.compare`,
  `cost.*`, `risk.create`/`risk.update`, `decision.*`. (`audit.read` and `knowledge.*` were closed
  later the same day by the two records below; this list is kept as it was written then.)
- Docs in the same slice: `docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md` Table E
  rows and 50/52/76 counts, `QODER-CONNECTION.md` gap 5, `INSTALL-AND-VERIFY.md`; old `C:`
  absolute paths in the plugin docs this line owns repointed to the D: clone.

## Delivery record — `audit.read` (2026-12-20)

**PR:** #2621 (`feat/ai-assistant-audit-read-2026-12-20`), branched from main `42503c5ec`,
code commit `05228dc1c`.

The first missing tool id after the document family in #2125 §4 ("authorized history and
execution evidence"): `audit.read` reads the project's append-only central audit register
(`cubi_audit_event`) through `CentralAuditAPI.list_project` — the same object
`GET /api/projects/{id}/audit` serves — newest first, one bounded page (`limit` default 50,
max 200), truncation named from a +1 probe, no invented filters, scope from the session and
`project.read` from the policy. Composed once through `build_ai_action_tools(audit=...)` on
preview (53 tools measured), the stdio connector (51 registrations measured, stderr prints
51) and the deployed Postgres runtime (77 by composition arithmetic; the audit store, API and
recorder were hoisted before the tool builder so the route and the tool share one
`CentralAuditAPI`).

- Code path: `src/construction_pm/ai_action_audit_tools.py`; canonical service
  `src/construction_pm/central_audit.py` (`CentralAuditAPI.list_project`).
- Ten-language routing: new `audit` concept and `TOOL_HINTS["audit.read"]`; a generic
  "audit history" phrase in the full registry clarifies between `audit.read` and
  `change.history.read` rather than guessing; "show central audit register" resolves.
- Tests on the code commit: `tests/test_ai_action_audit_tools.py` (11), four intelligence
  suites including the ten-language additions (351), architecture contracts and production
  audit/documents wiring (36), MCP/production/orchestration/regression batch (106). All green
  locally; CI carries the combined-tree gate.
- Status: `WIRED_READ`. Remaining gap: the tenant-wide `/api/audit` (platform owner) view and
  the AI-action gateway journal are not exposed here; deployed-runtime/browser evidence that
  would raise it to `LIVE_VERIFIED` is unchanged (Table E gaps).
- Note on order: `import.*` is the first id in the §4 table still absent, but it waits on the
  whole-project import engine (#1799 / G-01 / G-02), which is its own program; this slice took
  the next bounded, unblocked §4 id (`audit.read`).

## Delivery record — `knowledge.search` / `knowledge.read` / `knowledge.ask` (2026-12-20)

**PR:** #2630 (`feat/ai-assistant-knowledge-read-2026-12-20`), branched from main `a27a2b1ae`,
code commit `9112a9db5`, docs commit `82b3d9295`. It was gated on three combined trees:
`90f6517a2` (main `491476007`), `0d9b77fb5` (main `1f850eb93`, #2627 — it touches
`production_runtime.py` and `preview/runtime.py`, merged without a conflict and re-gated leg by
leg), and the branch tip `d3964c795` (main `f2064a310`, #2628 + #2629), which is the head the last
gate ran on; the PR's final head was the docs-only `307c6bc78` and `c4cfe31c5` is the squash that
landed, so no python differs between the gated tip and what is on `main`. Main's last delta is
16 files under `apps/web/` and `docs/` and no file under `src/` or `tests/` — that is what makes the
carry honest rather than assumed: legs A and B were re-run on `d3964c795` (**330 passed, 24
skipped**) — a combined tree, since `merge-tree --write-tree` against main `f2064a310` predicts
exactly that head's tree `085651e04` — and legs C–F run over python whose bytes are identical on
both trees.

This takes the `knowledge.*` entry out of the open-families list this roadmap carries (line 853 of
the `document.*` record) and closes the sentence in #2125's safety section that the assistant must
run on "the existing CUBI-owned deterministic command/intent, domain-rule, knowledge and
orchestration architecture": before this slice the platform served `/api/knowledge*` and held a
published card register, while `build_ai_action_tools` had no knowledge dependency at all, so the
local assistant abstained on exactly the questions the corpus answers. All three ids are
`action="read"` on the `knowledge.read` grant (not `project.read`: the corpus is deployment-wide and
a card is not project state), composed once through `build_ai_action_tools(knowledge=...)` and
reachable on the preview runtime (**56** unique tools measured by booting the preview composition
and reading `runtime.ai_tool_names`), the stdio connector (**54** registrations measured in-process,
stderr printing 54) and the deployed Postgres runtime (**80** by the registry's declared arithmetic,
77 + 3, the three ids bound to the one `knowledge_services` object that also serves the HTTP
surface); both measurements were repeated on `0d9b77fb5` after the second merge, whose python the
gated tip carries unchanged.

- Canonical service: `KnowledgeAPI` (`src/construction_pm/knowledge/api.py`) over
  `compose_knowledge_services()` (`src/construction_pm/knowledge/runtime.py`); code path
  `src/construction_pm/ai_action_knowledge_tools.py`. Preview, connector and production each compose
  that one services object and hand its `.api` to the tools, so a card a reviewer publishes over
  HTTP is the card the assistant cites — proved live in
  `tests/test_ai_action_knowledge_tools.py` (the seeded card reads back through
  `/api/knowledge/cards/{id}` on the same runtime that answered the turn) and pinned structurally by
  `tests/architecture/test_production_runtime_knowledge_wiring.py`, which also refuses a second
  composition (`store=`/`database=` on the HTTP mount) and a DDL burst on the request proxy.
- What each id does: `knowledge.search` is the canonical tiered ranking (`knowledge_card` published
  only unless the caller may review unpublished central cards, then `project_knowledge`, then
  `assistant_memory`), one bounded page with a full page named `truncated`; `knowledge.read` answers
  a named `card_id` with content, provenance, `source_version` and `available_locales`, and refuses a
  draft to a principal without the review grant while a project admin reads it — the API's own rule,
  mirrored not loosened; `knowledge.ask` answers from published cards with per-citation
  `source_version`, and says so with `insufficient_knowledge`, `limitations` and a `next_step` when
  the corpus has no answer.
- Side effects, measured rather than assumed: only the `knowledge.ask` gap path persists anything,
  and only the assistant's own journals — 1 `assistant_memory` plus 1 `knowledge_audit` row, 0
  project rows — which is why the contracts stay `side_effect = none` (the same distinction the
  `coaching.*` rows draw).
- Product repairs found by the slice, not workarounds around it:
  `SqliteKnowledgeStore` accepted a borrowed `sqlite3.Connection` but needed its cursors to carry a
  row factory, so it either failed or had to mutate the shared handle's `row_factory` — the exact
  thing `form_builder_repository` and `update_progress_persistence` say never to do, and what
  `mcp_server_cli.py` already relied on. A cursor-scoped adapter now gives the corpus named rows and
  leaves the handle untouched, with a regression test whose negative control asserts other families
  still receive plain tuples from the same connection. Separately,
  `intelligence/language/detect.py` let Spanish win a Latin sentence carrying strictly more French
  evidence (`la`/`de` belong to both), so Spanish now has to match or beat the French score.
- Ten-language routing: new `knowledge` concept in `intelligence/concepts.py` with terminology kept
  clear of the `document` concept's words, and three `TOOL_HINTS`. A corpus sentence in each of the
  ten languages reaches the family (`test_a_knowledge_corpus_request_offers_the_three_registered_commands`),
  and two guard tests prove it does not steal the document-library request or a request about a
  specific register ("search the knowledge base for the critical path" still resolves to
  `schedule.critical_path`).
- Tests on the gated tree (per leg, not summed — `tests/architecture` is inside leg A and one of its
  files is inside leg D; legs A and B were then re-run on the gated tip `d3964c795` and gave the
  same 73 + 257 with the same 24 skips): A `tests/test_ai_action_knowledge_tools.py` (20 new) +
  `tests/architecture` (53, incl. 3 new) = **73 passed**; B `tests/knowledge` = **257 passed,
  24 skipped**; C the four intelligence suites = **363 passed**; D the document/audit/MCP/route-wiring/
  plugin-package batch = **79 passed**; E orchestration + preview assistant turn = **25 passed**;
  F the two P6 code-tree suites #2627 changed through the files this slice also edits = **23 passed**.
  All 24 skips in leg B carry one reason, `KNOWLEDGE_TEST_POSTGRES_DSN is not
  configured`, and this host has no server on 5432 or 5433; CI carries the combined-tree gate.
- Status: `WIRED_READ`. Remaining gaps, each with its own owner decision:
  (1) a natural-language corpus sentence names the family but cannot supply a card id or a question —
  `_slot_kind` treats free text as never-auto-filled, so the honest answer is the deliberate
  three-way clarification, and the `/knowledge.ask {...}` command form is what resolves and executes;
  (2) the corpus locale registry carries 9 locales while the intent engine speaks 10, so Spanish,
  Turkish and Hindi corpus requests are refused as `KNOWLEDGE_TOOL_LOCALE_INVALID` /
  `KNOWLEDGE_TOOL_LANGUAGE_INVALID` rather than answered in English;
  (3) `ai_learning_memory.py` is still composed by no runtime — the `assistant_memory` tier this
  search reads is the corpus store's own register, so the roadmap's "learning memory" half stays open;
  (4) `tests/knowledge/test_postgres_*` is selected by no CI job, so the `PostgresKnowledgeStore`
  corpus legs are unproven here and on CI, and adding them to `postgres-integration.yml` was left to
  the deployment line rather than changed under a workflow other gates run on;
  (5) the deployed-browser evidence that would raise the rows to `LIVE_VERIFIED` is unchanged
  (Table E gaps 2/7).
- Docs in the same slice: `ASSISTANT_TOOL_REGISTRY.md` Table E rows for the three ids, the twenty-id
  text, the 54/56/80 counts, gap 6 (including the discovery arithmetic for both levels) and the
  anchor-drift command now falling back to the working tree for a module that enters `main` with its
  own slice (`checked 56 drift 0`); `QODER-CONNECTION.md` gap 5; `INSTALL-AND-VERIFY.md` 51 → 54.
- Note on order: `import.*` is still the first §4 id absent and still waits on the whole-project
  import engine (#1799 / G-01 / G-02); scenario work belongs to line 2. This slice took the next
  bounded, unblocked family. The other ids the same open list names — `progress.read`/
  `tracking.read` (closed by the record below, 2026-12-21), `workspace.read`/`activity.read` (closed the
  same day by the two records after that one), `schedule.compare` (2026-12-21) and `schedule.calculate`
  (2026-12-22, the record that ends this file, which closes the pair), `project.read`, `cost.*`,
  `risk.create`/`risk.update`, `decision.*` — of which only the last four are still open. This bullet was
  re-read against the file rather than copied: three of the ids it named as open already have records
  below it, which is the same mistake class the anchor sweep exists to catch.

## Delivery record — `progress.read` / `tracking.read` (2026-12-21)

**PR:** #2636 (`feat/ai-assistant-progress-tracking-read-2026-12-21`), branched from main
`c4cfe31c5` (the `knowledge.*` squash), code commit `cbfc2e8f7`, then two merges of `main` into the
slice — `17a372e99` (main `2527aed38`, which carries #2631 ADM-004e, #2634 CB-58 and #2632 SC-42) and
`45c02e3fd` (main `0751e1680`, which carries SC-43) — and the evidence commit that carries this
record. The first merge's only overlap with main was the tracking construction: #2631 added the
Admin Preferences General tab to the inline `TrackingReadModelService` build inside
`build_project_lifecycle_wsgi_app`, which this slice had already replaced with
`compose_tracking_read_api`, so the merge carried `general_settings` *into* the helper and both
runtimes now pass their own `general_settings_policy` — keeping the assistant off the tab would have
made it bucket weeks on a default the tracking page no longer uses. Main then moved three more times
(`2733cdb36` #2633, `32262b5d1` #2638, `0751e1680` #2639). The first two are 26 files under
`apps/web/` and `docs/` and no file under `src/` or `tests/`. The third is not: SC-43's
`scenario.read_reflection` edits `ai_action_tool_registry.py`, `intelligence/language/lexicon.py`,
`preview/runtime.py` and `qoder_capability_registration.py`, the four files this slice also edits, so
the slice merged it (`45c02e3fd`) rather than land beside it. The python merged without a conflict —
1588 files compile, and the `scenario_read` keyword arrives next to the `progress` keyword — and the
one overlap was the registry's gap-6 sentence, where both families had re-measured the composition
counts after their own work; the resolution keeps SC-43's measurement as written and adds this
slice's, stating the preview figure for both trees. The merge-risk legs were then re-run on the
merged tree (below), and CI runs the whole combined suite on the landing head.

This takes the `progress.read`/`tracking.read` entry out of the open-families list this roadmap
carries (line 853 of the `document.*` record) and closes the two questions the Progress window
answers that the assistant used to abstain on — "what is the data date and the last run" and "what
does the tracking view say about this activity". Before the slice `build_ai_action_tools` had no
progress dependency at all: the platform served `/tracking/read` and owned the run register, while
the assistant could not reach either object. Both ids are `action="read"` on the existing
`project.read` grant, which the `read` and `write` authorisation bundles already hold
(`application/authorization.py:192` and `:199`), so the slice adds no permission to any surface.

- Canonical services: `UpdateProgressService` (reached only through `.row` and `.list_runs`) and
  `TrackingReadAPI`, both built at the family's single construction sites
  `compose_update_progress_service` / `compose_tracking_read_api`
  (`src/construction_pm/http/production_composition.py`); code path
  `src/construction_pm/ai_action_progress_tools.py`. Preview and production bind the *one* tracking
  object to the page and to the tool, so a week total the assistant quotes is the week total the bar
  chart shows — pinned in `tests/architecture/test_production_runtime_progress_wiring.py`, which also
  refuses a second composition and pins that the helpers return `None` for the shapes they cannot
  back. The assistant's service is composed with `progress_api=None` (the collaborator whose two
  write paths append a progress event); the HTTP route keeps its real one.
- What each id does: `progress.read` answers the data date, the last run of the register and the
  activity's progress rows; `tracking.read` projects the tracking view over `scale`/`group_by`/
  `sort`/`direction`/`limit`, with the tool's own page bounds, a full page naming itself `truncated`,
  chart-only sections reported as omitted rather than left out quietly, and any write-shaped field
  refused by name before either store opens. `tests/test_ai_action_progress_tools.py` counts the
  service methods a read touches through a wrapper rather than trusting the contract, and re-reads the
  project after two turns to show the settings revision and every row count unchanged.
- Three surfaces, measured: the preview composition carries both ids (**58** unique tools read from
  `runtime.ai_tool_names` on the pair's own tree, **59** on the merged tree that also carries
  SC-43's `scenario.read_reflection`), the stdio connector carries neither (**54**, unchanged —
  `mcp_server_cli.main()` passes no `progress` keyword, and the run register it would read is the
  SQLite table the dialog owns), and the deployed Postgres runtime composes **81** by the registry's
  arithmetic — 80 plus `tracking.read` alone, unchanged by SC-43 because no composition outside the
  preview passes `scenario_read`. This is the first family the *engine* splits rather
  than the surface: `compose_update_progress_service` returns `None` unless
  `activities.connection` is a real `sqlite3.Connection`, so `progress.read` is absent from Postgres
  while `tracking.read` is present. Both numbers and the split are gap 6 of the registry, not a claim
  made here.
- Product repairs found by the slice, not workarounds around it:
  (1) `tracking.read` first returned the live `TrackingRequest` inside its validated payload, and a
  resolution publishes that payload as the JSON command text the deterministic parser reads, so a
  Persian sentence about the tracking view ended in `TypeError: Object of type TrackingRequest is not
  JSON serializable` instead of an answer. The validated payload is plain values now and `execute`
  rebuilds the request through the same `_tracking_request` helper that validated it; the old shape
  passed every behavioural assertion the family had, which is how it survived to the routing layer.
  (2) The preview runtime kept its tracking model inside the `if ai_actions_enabled:` gate, so a boot
  with `CUBI_AI_ACTIONS_ENABLED` unset served no `/tracking/read`; the model moved out and both
  compositions share it. (3) The `general_settings` carry described above.
- Ten-language routing: two new concepts in `intelligence/concepts.py`, `progress_state` and
  `tracking_view` (the `progress` concept itself predates the slice), plus two `TOOL_HINTS` entries and
  a `SEGMENT_CONCEPTS` fallback. Twenty
  sentences (one per supported language per surface) and six bare-word requests resolve to the pair;
  every one was printed off the engine before being transcribed, because detection can override the
  caller's language — Turkish needs two markers, Spanish wins only at `spanish >= 2 and spanish >=
  french`, and a `de`/`fr` base from `knowledge_locales.detect_locale` answers at 0.75 confidence
  regardless, which is why `takip görünümü göster` and `afficher la vue de suivi` are not in the
  fixtures. Three single-file mutants, each restored byte-for-byte, say which annotation carries it:
  deleting the two `_concept` blocks turns **15** of the 30 routing ids red, deleting the tracking
  hint *and* its segment fallback turns **14** red (either alone turns none, which is why both are
  kept), and deleting the two `TOOL_HINTS` rows turns **3** red — the Arabic and German progress
  sentences plus the signature assertion. Two guard tests keep the pair from stealing
  `document.search`, `audit.read` or a critical-path request that names the schedule, and
  `test_a_sentence_that_names_both_surfaces_is_answered_by_the_one_it_names` pins the deliberate
  tracking answer for "search the tracking view for the critical path".
- Tests on the gated tree (per leg, never summed — `tests/architecture` is inside leg A and
  `tests/test_ai_action_knowledge_tools.py` is inside leg D). The legs ran on the working tree at
  `17a372e99` plus this record's own source change (the payload-shape repair) and the routing tests,
  which the branch's next commit carries, so the tree the gate measured is the tree that lands:
  A `tests/test_ai_action_progress_tools.py` (68, the file this slice created) +
  `tests/test_ai_action_tool_registry.py` (8) + `tests/architecture` (60, incl. the 7 new
  `test_production_runtime_progress_wiring.py`) = **136 passed**; B `tests/knowledge` = **257 passed,
  24 skipped**; C the four intelligence suites = **394 passed**, of which the language suite collects
  236 on this tree; D the knowledge/document/audit/MCP-composition/plugin-package batch =
  **82 passed**; E orchestration + preview assistant turn = **25 passed**; F the five
  P6-week-start / tracking-model / tracking-route / resource-explorer suites this slice edits through
  = **162 passed**. All six exits 0. Leg B's 24 skips carry one reason counted from the `-rs` report,
  `KNOWLEDGE_TEST_POSTGRES_DSN is not configured` (24 of 24), and this host has no server on 5432 or
  5433; CI carries the Postgres legs and the combined-tree gate. After merging #2639 the merge-risk
  legs were re-run on that tree and each returned the same tally it had on the pair's own tree —
  A′ **136 passed**, C′ **394 passed**, D′ **82 passed**, E′ **25 passed** — together with SC-43's own
  suite, `tests/test_ai_action_scenario_read_tools.py`, at **15 passed** on the merged tree. Legs B
  and F were not re-run: none of the four files #2639 edits is imported by `tests/knowledge` or by
  the five P6/tracking suites, and CI runs the whole combined suite on the landing head.
- Anchor drift: the registry's `checked 59 drift 0` sweep reads each row's `tool_name` line out of
  `git show origin/main:<module>` and, for a module that enters `main` with its own slice, falls back
  to the working tree and names that module in its output. The instrument was validated against a
  known-positive before its green was believed: planting `#L490 → #L400` in a copy of the registry
  makes it report `planted 1 stale anchor -> checked 59 drift 1 ['progress.read']`, so "drift 0" on
  the real file means the rows are pinned, not that the scanner matched nothing. Both runs were made
  on the merged tree, where the 59th row is SC-43's. The payload-shape repair moved both anchors
  (470/636 → 490/649) because the helper it added sits above both builders.
- CI: on the payload-repair head `db85c8989` the rollup settled at eight green rows — `test (3.11)`,
  `test (3.12)`, `test (3.13)`, `postgres`, the four `typecheck` jobs — and one red, the deployment
  class `Vercel – cubi-web-preview`. `build :: failure` reproduces on main's own head `32262b5d1`
  (measured over `…/commits/32262b5d1/check-runs`, every other job green there), so the red belongs to
  the account's deployment credentials and not to this slice; `main` carries no branch protection
  (`required_status_checks` answers 404 Branch not protected), so no required check was waived. On the
  earlier merge commit `17a372e99` the same class printed two rows
  (`Vercel – consttruction-pm-platform-public`, `Vercel – consttruction-pm-platform-web`). On
  `8bf1c9744` — the second merge commit plus this record's first form — the head-pinned rollup
  settled at **nine green rows and no red**: those eight rows plus `Vercel Preview Comments`. The
  watch was re-run on `cdc53f458`, the CI rewrite that follows it, and settled at **eight green rows
  and no red** — the same three `test` jobs, `postgres` and the four `typecheck` jobs, with
  `Vercel Preview Comments` not reported on that head either. Neither of those two heads lists a
  `Vercel – …` deployment row at all, which is the
  account's deployment state arriving and leaving between heads; the red on the earlier heads was
  measured there and belongs to the credentials, not to python this slice touched. The squash is
  gated on the head it lands, which after `cdc53f458` can only be a commit to this document: the
  pre-merge watch prints that head's rollup and stops on any red row, and `--match-head-commit` pins
  the merge to it.
- Status: `WIRED_READ`. Remaining gaps, each with its own owner decision: (1) `progress.read` cannot
  exist on the deployed Postgres runtime while the run register stays a SQLite table
  (`update_progress_persistence.py`), so the same sentence is answered on preview and abstained on in
  production — the fix is a Postgres-backed register, not a second writer here; (2) the stdio
  connector carries neither id, and whether it should is the same surface question the `document.*`
  and `knowledge.*` rows leave open; (3) a verb-first sentence ("update progress") is still decided by
  its verb and answered `AMBIGUOUS` with `/activity.update` and `/relationship.update`, identically
  with and without the pair registered — registry gap 10, whose remedy is an exact-phrase priority in
  the engine and therefore costs other families' answers; (4) `tests/knowledge` posts the same 24
  Postgres-corpus skips here as in the previous slice; (5) the deployed-browser evidence that would
  raise these rows to `LIVE_VERIFIED` is unchanged (Table E gaps 2/7).
- Docs in the same slice: `ASSISTANT_TOOL_REGISTRY.md` Table E rows for the two ids, the twenty-two-id
  text, the 54/58/81 counts and their re-measurement, the side-effect paragraph the pair forced
  (a write path sitting next to a `none` claim), the routing paragraph with its three mutant counts,
  the JSON-payload defect written up where a reader of that table will meet it, gap 6 rewritten for
  the engine split and the `project.read` bundle lines, new gap 10, the anchor-drift provenance clause
  and two new re-derive commands; `QODER-CONNECTION.md` gap 5 (why the connector is still 54);
  `INSTALL-AND-VERIFY.md` a note that 54 after this slice is correct rather than stale.
- Note on order: `import.*` is still the first §4 id absent and still waits on the whole-project
  import engine (#1799 / G-01 / G-02); scenario work belongs to line 2. The next bounded, unblocked
  family this list now points at is `workspace.read`/`activity.read`/`project.read`.


## Delivery record — `activity.read` (2026-12-21)

**PR:** #2647 (`feat/ai-assistant-activity-read-2026-12-21`), branched from `cf5f077dc` — this line's
certified head on #2636, whose content reached `main` as the squash `ec83716bb` — code commit
`6f7ff51ce` (13 files, 2209 insertions, 11 deletions), one merge of `main` into the slice
(`e86c923d5`, main `2adf26403`, which carries this line's own #2636 squash (`ec83716bb`) and,
above it, #2635 ADM-004d, #2644, #2643 BASE-001, #2642, #2641 ADM-004f, #2640, #2639 SC-43 and
#2638 WS-003), the registry-tables commit (`5e5efeb5e`), and the evidence
commit that carries this record. `main` moved twice more while the slice was open (#2637 WS-009 and
#2645 ACT-015, `953d1c073`); measured from the merge-base with `git diff --name-only 2adf26403
origin/main`, those two are 47 files and **none** of them is under `src/` or `tests/` — they are
`apps/web/` and `docs/` — so the python legs below were measured against the same code the combined
tree runs and were not re-run for a delta that touches no python. The two conflicts that merge did
produce were both append-at-the-same-tail: `intelligence/concepts.py` (main's `progress_state` /
`tracking_view` concepts above this slice's `activity_table`) and the language-engine suite (main's
progress section above this slice's Activity Table section). The resolution keeps both sides in that
order and drops only the markers — no construct from either side was resurrected, and the merged tree
re-ran the whole pair of files green rather than trusting the textual merge.

This takes the `activity.read` id out of the open-families list this roadmap carries (`:854` of the
`document.*` record, left open at `:990` of the progress record) and closes the question the Activity
Table answers that the assistant could only abstain on: "what rows does the table hold for this
project, filtered and sorted the way the engineer set them", and "what does the table say about this
one activity". Before the slice `build_ai_action_tools` had no read over the activity master at all —
the mutation tools were registered when an `activity_api` arrived, and nothing could ask the same
object for a row. `activity.read` is `action="read"` on the existing `project.read` grant, which the
`read` and `write` authorisation bundles already hold (`application/authorization.py:192` and `:199`),
so the slice adds no permission to any surface.

- Canonical service: `P6ActivityMasterAPI` — `.list` for the `activity_page` mode and `.get` for
  `activity_row` — the same object the Activity Table surface and the three mutation tools use, built
  once per runtime and now handed to the registry as `activity_api`
  (`production_runtime.py:1521`, `preview/runtime.py:2628`). The tool composes no second repository and
  issues no SQL: the rows, the filter and the sort are the service's own.
- Contract: `ai-action-activity-read.v1`; selectors `activity_id` plus
  `wbs_id/status/status_code/search/sort/direction/limit/offset`; `limit` default 25 and max 100,
  `offset` max 5000, `search` max 120 characters; sorts are the nine stored fields
  (`activity_id, name, duration_value, percent_complete, planned_finish, actual_start,
  remaining_duration, status, wbs_id`); `status` holds the Help's three words and `status_code` the
  six stored codes. Envelope counts are separated on purpose — `count` is the page,
  `matched_activity_count` the filtered set, `project_activity_count` every row the project holds, and
  `truncated` only when a further row exists — because a page of 25 out of 140 is not an empty table.
- Help v26: chapter 7 "Customizing Activity Layouts", topic **Activity Table**, corpus page index 329 (the
  ledger's own column, not a footer page), verdict `MATCH` in `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`. The next row of
  that ledger ("Change activity information in the Activity Table", that ledger's page index 331) is `PARTIAL` and
  stays with `activity.update`; this slice reads only. Layout, grouping and the column registry are
  named as out of scope in the tool itself — `test_a_grouped_answer_is_refused_because_the_service_returns_no_groups`
  refuses them by code rather than answering a grouped request with an ungrouped one.
- The authorization defect this slice closed, and the only behaviour change outside the new id: the
  Gateway's context carried `roles` but not `account_type`, so `application/authorization.py:473` —
  which refuses a migrated Pro User with no membership row *even while the session still holds a legacy
  `project_admin` token* — was unreachable from the assistant. `wbs.tree` therefore served the whole
  WBS tree to a user the web surface refuses. `build_wbs_tree_tool` and `build_activity_read_tool` now
  take the `ProjectAccessService`, call `grant_for(tenant, project, subject)` and hydrate the context
  with `with_grant` before either service is asked, both runtimes pass the object, and
  `test_a_migrated_pro_user_is_refused_where_the_role_token_alone_used_to_decide` pins the refusal on
  the hydrated and the bare surface alike — arriving as the runtime wrapper
  `AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN` whose `__cause__` is the `AuthorizationError` for
  `permission=project.read`, with the same user served at a real `write` grant. `wbs.tree` also answers
  with `membership_grant_available`, so "no membership service reached this tool" cannot be read as
  "the caller has the whole tree". Grant geometry is pinned where it is decided: a limited grant shows
  its named branch and everything below it but not the branch above
  (`project_collaboration.py:81-113`), an activity with no WBS assignment stays visible on every path
  (`p6_activity_master_api.py:208`), and an API built without its WBS repository narrows to the named
  roots alone (`p6_activity_master_api.py:123`, which is what
  `test_an_api_without_the_wbs_repository_narrows_to_the_named_branch_alone` says the assistant will
  see on that composition).
- Refusals are the tool's own codes, asserted by name:
  `AI_ACTION_ACTIVITY_READ_{PAYLOAD,ACTIVITY_ID,WBS_ID,STATUS,STATUS_CODE,SEARCH,SORT,DIRECTION,LIMIT,
  OFFSET,PROJECT_REVISION}_INVALID`, `AI_ACTION_ACTIVITY_READ_WRITE_FIELD_UNSUPPORTED` for the twenty
  fields that belong to `activity.update`, `AI_ACTION_ACTIVITY_TOOL_SCOPE_MISMATCH`,
  `..._TRANSACTION_CONNECTION_MISMATCH`, `..._STORAGE_ADAPTER_UNSUPPORTED`, and
  `AI_ACTION_TOOL_REGISTRY_EMPTY` from the builder when no dependency reaches it. A driver failure is
  classified against a closed set and never dressed up as an empty table, and a policy refusal keeps the
  service's own words instead of being flattened into "no rows".
- Tests, per leg and never summed: `tests/test_ai_action_activity_read_tools.py` **59 passed**;
  `tests/test_ai_action_wbs_read_tools.py` + `tests/test_ai_action_tool_registry.py` **17 passed**;
  `tests/test_intelligence_language_engine.py` **264 passed**;
  `tests/architecture/test_ai_action_tool_contracts.py` **23 passed**;
  `tests/test_mcp_server_composition.py` + `tests/test_mcp_http_production_composition.py` **22 passed**;
  `tests/architecture/test_production_runtime_progress_wiring.py` +
  `tests/architecture/test_production_runtime_knowledge_wiring.py` **10 passed**;
  `tests/test_ai_assistant_orchestration.py` **18 passed**;
  `tests/test_ai_workbench_orchestration.py` + `tests/test_preview_ai_assistant_turn.py` **34 passed**;
  `tests/test_ai_action_progress_tools.py` **68 passed**. All on the merged tree above. CI carries the
  whole combined suite, and the squash is gated on the head it lands: the pre-merge watch prints that
  head's rollup as `pending/success/failure` rows and stops on any red, and `--match-head-commit` pins
  the merge to it, so the number this record can quote is the number the merge actually saw.
- Reachability is engine work again, measured the same way the progress pair was. The Activity Table
  section of `tests/test_intelligence_language_engine.py` is **28** ids (ten languages, the JSON
  round trip, the named-row form, the status-phrase filter, the both-surfaces guard, the copula guard,
  the unbound-Persian-phrase gap and the signature assertion), green on the merged tree, and five
  single-file mutants bound what each annotation is responsible for — each restored byte-for-byte and
  `git status` clean afterwards:

  | Mutant | Reds on the 28 ids |
  |---|---|
  | `activity_table` concept id renamed away | **8** |
  | `TOOL_HINTS` row for `activity.read` dropped | **9** |
  | hint dropped **and** concept renamed | **9** |
  | the dropped Persian alias `لیست فعالیت‌ها` re-added | **1** |
  | resolver multi-word enum guard loosened to word matching | **1** |

  The joint mutant equals the hint mutant, which is what "the concept's eight sit inside the hint's
  nine" means and why neither row is decoration. The enum guard is pinned by exactly one id, and that
  is the honest size of the bug it prevents: "list the activities **in** the activity table" used to
  match the word `in` inside the option `in progress` and answer a filtered table for an unfiltered
  request, while "which activities are in progress" still says the phrase and still filters.
- One alias was deliberately not added, and the reason is measured rather than stylistic: `لیست فعالیت‌ها`
  publishes the bare word `لیست` to the fuzzy alphabet (multi-word aliases are indexed whole *and* by
  parts), and the folded copula `چیست` is **one** edit from the folded `ليست`. With the alias present,
  `concept_hits(tokens("مسیر بحرانی چیست"), language="fa")` answers `critical_path` exact *and*
  `activity_table` inexact where the kept spellings answer only `critical_path`; today's scoring stops
  that reaching a command, and the fourth mutant row above is what keeps the claim on the record.
  `فهرست فعالیت‌ها` carries the same meaning with a head word no question particle comes near.
- Composition re-measured on the merged tree, the same three ways as gap 6: the stdio connector boots
  **54** (in-process, its stderr printing 54, no activity id among them) because
  `mcp_server_cli.py:411` passes no `activity_api` keyword; the preview composes **60** (booted with
  `CUBI_AI_ACTIONS_ENABLED=1`, `activity.read` in `runtime.ai_tool_names` beside the three activity
  mutations, `wbs.tree` and `scenario.read_reflection`); production composes **82** by the dependency
  arithmetic, since the `activity_api` it hands the builder is the Postgres-backed object above and
  `progress.read` remains the one id the engine splits. The AST probe over the three call sites prints
  **35 / 36 / 13** keywords. `activity.read` therefore behaves like `tracking.read`, not like
  `progress.read`: composed on preview and production, absent from the connector.
- Docs in the same slice: `ASSISTANT_TOOL_REGISTRY.md` gains the 60th Table E row, the twenty-three-id
  text, the family clause, the side-effect paragraph this read forced, the routing table with its five
  mutant counts, the grant-semantics paragraph, gap 6's re-measurement with the new anchors
  (`build_ai_action_tools(` at `production_runtime.py:1897` on the tree this record lands on, `ai_tracking_api`
  at `:1812`, `_make_executor`'s proposal construction at `qoder_capability_registration.py:357` — all three had
  drifted and are re-pinned here, again by the `workspace.read` slice below), eight re-anchored rows for the modules this slice grew, and a drift
  command that now takes `REF` so a row can be proven against the landing head before it reaches
  `main`; `QODER-CONNECTION.md` gap 5 and `INSTALL-AND-VERIFY.md` say why the connector staying at 54
  is correct. The anchor sweep on the merged tree prints `checked 60 drift 0`, and the same command
  with `REF=origin/main` prints nine stale rows and exits 1 — the instrument still bites, so the green
  is a measurement and not an empty scan.
- Status: `WIRED_READ`. Remaining gaps, each with its own owner decision: (1) the Persian status phrase
  (`در حال انجام`) is not bound to the `in progress` filter yet — the suite names the gap with
  `test_a_persian_status_phrase_is_not_bound_yet` rather than leaving it implied, and binding it costs
  an alias-per-locale pass the engine does not have; (2) the connector carries no activity family at
  all, so a Qoder session cannot ask for the table even though the contracts exist — the same surface
  question the `progress.*` and `document.*` rows leave open; (3) grouping and the column registry are
  refused, so "group by WBS" is answered with a refusal code instead of an ungrouped table, and closing
  it needs the service to return groups; (4) `tests/knowledge` posts the same 24 Postgres-corpus skips
  as the previous slices; (5) the deployed-browser evidence that would raise this row to
  `LIVE_VERIFIED` is unchanged (Table E gaps 2/7).
- Note on order: the open list this record leaned on still names `workspace.read` as the next bounded
  id, with `project.read` behind it and blocked on the same thing the surface audit found — no
  canonical project read service exists to bind a read tool to, only per-window APIs. `import.*`
  remains the first §4 id absent and still waits on the whole-project import engine (#1799 / G-01 /
  G-02); scenario work belongs to line 2.

## Delivery record — `workspace.read` (2026-12-21)

**PR:** #2661 (`feat/ai-assistant-workspace-read-2026-12-21`), branched from `a59662677` — this
line's `activity.read` squash on `main`. Code commit `6d35ab51d` (12 files, 2362 insertions,
3 deletions), registry-tables commit `95c13c41f`, the citation re-pin `571ba9ce3`, the record commits
`0520ed64a`, `9cbbb788e` and `220003c14`, the held-counts head `f853ebc0d`, and
two merges of `main`. The landing squash is `3ce10ff3f6bef4e04a9b5df20bea019ff54c6976`, and the
landing is proved rather than narrated: `git merge-tree --write-tree f853ebc0d 3ce10ff3f^` predicts
tree `70f9f15ee269d03ca73d0c722e020eb2d2f78322` and `git rev-parse 3ce10ff3f^{tree}` prints the
identical oid, so `main` carries exactly what the certified head held. The first merge (`36b1f65a4` onto `d598b5828` — SCH-003's relationship-lag work,
WS-009, ACT-015 and ADM-004g's summarization-spread removal) auto-merged with no conflict: its
only edit to the two runtimes is SCH-003's `P6RelationshipLagAPI` composition (+17 production,
+15 preview lines, none of them at an assistant call site), so no capability id moves — the
composition probe re-run on that tree prints the same **36 / 37 / 13** keyword counts and the
preview still advertises **61** — but it does push the cited lines down, which is the whole reason for
the re-pin commit that follows. The shift is hunk arithmetic rather than a guess: production's +17/−0
arrives at `:175`, `:1451` and `:2406`, so every anchor between the second and third (the re-pinned
`:1495`→`:1511`, `:1703`→`:1719`, `:1751`→`:1767`, `:1824`→`:1840` and this slice's own `:1481`) moves
by sixteen, while preview's +15/−0 arrives
at `:430`, `:2257` and `:3137`, so its `:2124`/`:2138` move by one and its `:2588`/`:2723` by fourteen.

The second merge (`6c5e7cbaf` onto `faad0fe6a`, SCH-003b #2656) resolved nothing by hand, and that
is measured rather than asserted: `git merge-tree --write-tree origin/main HEAD` predicted
`8a5896df2229524e1fb4bb43f364c61b445e0c2c` and `git rev-parse HEAD^{tree}` on the merge commit
prints the identical oid. `main` had also moved twice before it, by #2657/#2658/#2662 whose whole
delta from `d598b5828` is **3** `apps/web/e2e/*-v26.mjs` files — no `src/`, no `tests/`, no `.py`,
and zero intersection with this slice's 16 paths, none of which is executed by any leg that ran on
this PR — so those three commits are a pure carry and are named here instead of bought with another
head. #2656 is the one whose shape matters: it edits both runtimes and `ai_action_data_date_tools.py`,
but its two runtime edits are single lines replaced in place (`production_runtime.py:1461`,
`preview/runtime.py:2266`), so not one prose citation moves, while the fourteen lines it adds above
the data-date builder push exactly one Table anchor from `ai_action_data_date_tools.py:275` to
`:289`, re-pinned in the same slice. Every number below is measured on the tree of that second merge.

This closes the first id of the `workspace.read`/`activity.read`/`project.read` triple this roadmap
carries as open (`:854` of the `document.*` record, left open at `:990` of the progress record, named
as what that list now points at by the `activity.read` record's ordering note at `:1145`). `project.read` stays open behind it and BLOCKED: no
canonical project read service exists to bind a read tool to, only per-window APIs.

- Canonical service: `WorkspaceControlRoomReadService.read` — the same object the v2 control-room
  route serves — handed to the builder as `workspace_read_service` (`production_runtime.py:1495`
  composed once and passed at :1986 beside the route's `workspace_read_v2_service`; preview's :2149
  canonical service, not its :2135 legacy one). The tool computes nothing: the layout, the formula
  columns, the early/late dates, float and criticality come from the provider and the published
  snapshot, and `PROJECT_READ` plus the Limited-WBS narrowing are the service's own
  (`backend_p0/workspace_read.py:137`); the builder hands the tool the deployment's
  `project_access` service, so the answer states `membership_grant_available` and `wbs_scope_limited`
  (`ai_action_workspace_tools.py:594-595`) instead of letting a narrowing read as an empty project.
- Contract: `ai-action-workspace-read.v1`; three modes (`workspace_layout`, `workspace_view`,
  `workspace_row`), selectors `activity_id/wbs_id/search/critical/columns/sort/direction/limit/offset`,
  `limit` default 25 max 100, `offset` max 5000, `search` max 120 characters, at most
  **12** requested columns. Envelope honesty: `read_model_contract` and `canonical_wbs` say which
  contract answered, `snapshot_published` and `calculated_row_count` say how many rows actually carry
  `activity.early_start`, and the **13** register sections every composed provider returns empty are
  reported with `authoritative: False` rather than as findings (`ai_action_workspace_tools.py:54`);
  the **6** procurement keys are authoritative only where a register is attached.
- Refusals are the tool's own codes, asserted by name from the payload path that produced them
  (`tests/test_ai_action_workspace_tools.py` drives a table of them): `MODE_INVALID`, `SORT_INVALID`,
  `DIRECTION_INVALID`, `SEARCH_INVALID` / `SEARCH_TOO_LONG`, `CRITICAL_INVALID`, `LIMIT_OUT_OF_RANGE`,
  `OFFSET_OUT_OF_RANGE`, `COLUMNS_INVALID` / `COLUMNS_TOO_MANY:12`, `PAYLOAD_INVALID:<unknown keys>`,
  `WRITE_FIELD_UNSUPPORTED:<fields>` for a write-shaped selector, `ACTIVITY_ID_REQUIRED`,
  `ACTIVITY_ID_NOT_ALLOWED_IN_PAGE_MODE`, `SINGLE_ROW_SELECTORS_CONFLICT:<selectors>`,
  `COLUMN_NOT_IN_LAYOUT:<columns>` and `PROJECT_REVISION_INVALID`, plus
  `AI_ACTION_WORKSPACE_TOOL_SCOPE_MISMATCH` / `..._TRANSACTION_CONNECTION_MISMATCH` at the seam and
  the assertion `WORKSPACE_READ_REFUSAL_UNCLASSIFIED:<error>` a driver escape would land on. The
  service's own `STALE_WORKSPACE_READ_SCOPE` conflict and a policy `FORBIDDEN` keep their words rather
  than being flattened into "no rows".
- Help v26: the same ledger row the Activity Table read quotes — chapter 7 section "Activity Table",
  topic "Activity Table", corpus index (the ledger's own `printed_page` column) **329**, verdict
  `MATCH` in `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`, data row **90** of that file
  (header excluded).
  This read is the layout half of that topic: the applied layout, its columns and its rows, with the
  mutation half (data row 91, p. 331, `PARTIAL`) left to `activity.update`. Two ledger rows are deliberately
  not claimed: the "Add line numbers" row (data row 89, p. 328, `MATCH`) is a client display toggle
  (`apps/web/src/workspace-view.ts:2919`, one line below where this record first pinned it — the `gantt`
  parameter took the line when the merged tree grew one above it) that no read model carries, so the assistant answers order by
  `sort`/`offset` and says nothing about a line number, and grouping is refused by code rather than
  answered with an ungrouped page.
- Tests, per leg and never summed, every leg **re-run on the second merged tree** (`6c5e7cbaf`, whose
  `HEAD^{tree}` equals the predicted `8a5896df2…`) and each exiting 0 with its tally read out of that
  run's progress records — the log carries no `N passed` line because the chain runs pytest under
  `-q -q` — with every sampled figure re-derived independently by `--collect-only -q`, which prints
  **50** for the workspace module, **8 + 9** for the registry pair, **68**, **59**, **10** and **291**:
  `tests/test_ai_action_workspace_tools.py` **50 passed**;
  `tests/test_ai_action_tool_registry.py` + `tests/test_ai_action_wbs_read_tools.py` **17 passed**;
  `tests/architecture/test_production_runtime_workspace_wiring.py` **5 passed** (including the two
  preview boots, ~50 s);
  `tests/architecture/test_ai_action_tool_contracts.py` **23 passed**;
  `tests/test_mcp_server_composition.py` + `tests/test_mcp_http_production_composition.py` **22 passed**;
  `tests/architecture/test_production_runtime_progress_wiring.py` +
  `tests/architecture/test_production_runtime_knowledge_wiring.py` **10 passed**;
  `tests/test_ai_action_data_date_tools.py` **10 passed** — the incoming commit's own assistant-module
  suite, listed rather than trusted because #2656 edits the module whose Table anchor this slice
  re-pins, so the re-pin and that module have to be true of one tree;
  `tests/test_ai_assistant_orchestration.py` + `tests/test_ai_workbench_orchestration.py` +
  `tests/test_preview_ai_assistant_turn.py` **52 passed** (18 + 34, the same pair the `activity.read`
  record split); `tests/test_ai_action_progress_tools.py` **68 passed**;
  `tests/test_ai_action_activity_read_tools.py` **59 passed** — re-run here because this slice touches
  the same builder and grant path; `tests/test_intelligence_language_engine.py` **291 passed**, which
  is the 264 the `activity.read` record measured plus this slice's 27, so no id was lost to either
  merge and none was quietly replaced. All ten legs shared with the first merged tree printed the same
  count twice, which is the measurement behind "this merge moved no assistant behaviour" instead of an
  assertion of it. One leg (`orchestration`) died mid-run on the first tree's first attempt with no
  summary line at all — an abrupt process death, not a red — and the isolated re-run of those three
  files is the 52 above; the pair of legs after it in that chain were re-run whole rather than carried.
  CI runs the combined suite on the merge ref, so the whole-tree gate is not this list.
- Composition, re-measured on the second merged tree by a probe rather than by prose: the connector
  boots **54** with no workspace id and no activity id (`mcp_server_cli.py:411` passes neither keyword, and
  `test_the_connector_composes_no_workspace_read_and_says_nothing_about_it` reads that call site);
  preview advertises **61** through `runtime.ai_tool_names`; production composes **83** by the same
  arithmetic as the `activity.read` record (82 + this id, the service already being composed for the
  route). The AST keyword probe prints **36 / 37 / 13**. Those three totals survived #2656 for a
  measured reason, not an assumed one: `git diff d598b5828 faad0fe6a -- src/construction_pm` adds and
  removes **zero** `tool_name=` occurrences and touches `ai_action_tool_registry.py` not at all, so the
  composed set is unchanged, and the preview figure was booted again rather than carried.
- Engine work, measured the same way as the previous two units: the Workspace section of
  `tests/test_intelligence_language_engine.py` carries **27** ids over ten languages, and five
  single-file mutants — each restored byte-for-byte with `git status` clean afterwards — bound what
  each annotation is responsible for. Two of them found real defects rather than documenting intent:
  publishing a multi-word alias (`فضای کاری`) handed its part `كاري` to the `workspace_view` concept
  and stole `working_day` questions, so concepts now publish head words only and
  `test_the_workspace_alias_does_not_claim_the_persian_working_day` keeps it that way; and naming the
  empty registers in the tool description made `tool_signature` turn those words into subject claims,
  which turned «wie ist der fortschritt» from one clear answer into AMBIGUOUS the moment the tool was
  registered. The third: `_enum_option` matched a shared prefix, so "show the workspace" bound the
  first alphabetical selector value and answered a column question instead of a page question; it now
  takes a unique word match first and a unique prefix match second, with **4** ids pinned to the
  implied-row rule that lets one named activity read its whole workspace row.
- Docs in the same slice: `ASSISTANT_TOOL_REGISTRY.md` gains the 61st Table E row, the twenty-six-id
  lead (the sentence enumerated twenty-four after the progress pair and the two reads since were
  appended without it), the workspace delivery section with its mutant table, and gap 6's
  re-measurement (54 / 61 / 83 with the AST probe counts); `QODER-CONNECTION.md` gap 5 and
  `INSTALL-AND-VERIFY.md` say why the connector still registers nothing here. Eleven line citations in
  these two documents had moved under the first merge and are re-pinned on that tree, and the second
  merge moves exactly one more Table anchor (`ai_action_data_date_tools.py:275` → `:289`, #2656's
  fourteen added lines above that builder) while shifting no prose citation, because its edits to
  `production_runtime.py:1461`, `preview/runtime.py:2266` and `apps/web/src/workspace-view.ts:4094` are
  single lines replaced in place; the client citation this record makes is `workspace-view.ts:2919`, the
  line-numbers toggle, which the merged tree pushed one line below the `:2918` this section first wrote
  (`:2918` is now the `gantt` parameter beside it — re-read on the blob, not guessed). The two runtime
  coordinates in that clause, `:1458` and `:2264`, are the values after the schedule slices' own insertions
  above them — `:1454` was the `schedule.compare` slice's number and this slice's four import lines are the
  further `+4`; the `+2`/`+6` shift is recorded there rather than left to silently renumber this sentence
  again. After both
  re-pins the anchor sweep prints `checked 61 drift 0 [] from working tree
  ['ai_action_workspace_tools.py']` — that last list is the instrument saying it read this slice's new
  module from the landing blob because `origin/main` does not carry it yet — and its
  bite is re-proven on the same tree by pointing it at `cf5f077dc`, where it reports **drift 10**
  naming the eight rows the `activity.read` slice re-anchored, `activity.read` itself, and the
  `project.data_date.update` row this merge moved, and at
  `d598b5828`, where it reports `drift 1 ['project.data_date.update']` and exits 1.
- Status: `WIRED_READ`. Open gaps, each with an owner decision behind it: the connector carries no
  workspace family at all; the field, quality, change and document registers are placeholders in the
  read model, so "how many claims" is refused rather than answered with a zero; grouping and column
  registry edits belong to other ids; `tests/knowledge` posts the same 24 Postgres-corpus skips; and
  the deployed-browser evidence that would raise this row to `LIVE_VERIFIED` is unchanged.
- Remaining for this line: **4 working days** — `schedule.calculate` + `schedule.compare` (~1.5),
  `cost.*` (~1), `risk.create` + `risk.update` (~0.75) and `decision.*` (~0.75). `project.read` and
  `import.*` stay excluded from that count because each waits on a service or an engine this line
  does not have, not on implementation time.

## Delivery record — `schedule.compare` (2026-12-21)

**PR:** #2673 (`feat/ai-assistant-schedule-compare-2026-12-21`), branched from `3ce10ff3f` — this line's
`workspace.read` squash on `main`. Code commit `fb4cda791` (13 files, 2678 insertions, 39 deletions), the
record commit that carries this section, and one merge of `main` (`bf0421d08` onto `29c2cdeb5` — ADM-004i's
consent-tab buttons, REL-001's lag-calendar e2e supplement, and line 3's help-decision rows from #2663).
The merge resolved nothing by hand and that is measured, not asserted: `git merge-tree --write-tree
origin/main HEAD` predicted `a97d8f85b4ddc3a71b3e8f13368531df77096439` and `git rev-parse HEAD^{tree}` on
the merge commit prints the identical oid. The twelve files `main` gained above this base touch none of
this slice's thirteen paths — the five python ones are `administration_api.py`,
`administration_application.py`, `administration_persistence.py`, `http/project_lifecycle_routes.py` and
`tests/test_admin_consent_notices_v26.py`, and none of them is a module or a test any leg below
collects — so the carry
is named rather than bought with a re-gate, and the legs were still re-run on the merged tree.

- Canonical service: `ComparisonsService` — the object the v2 Comparisons window's
  `/api/projects/<id>/p6/comparisons` routes are mounted on. The unit's falsifiable claim is that there is
  exactly one of them: `compose_comparisons_service` (`http/production_composition.py:1022`) is the only
  place in `src/` where `ComparisonsService(` is constructed, and
  `tests/architecture/test_production_runtime_schedule_wiring.py` proves it by parsing every module's AST
  for the constructor rather than grepping a pattern, then proves the preview hands the *same* object to
  the window and to the assistant (`runtime.comparisons_service is` the dependency bag's service, and its
  `_differences` is the register the reflection route banks into). `ai_action_schedule_tools.py`
  recomputes nothing.
- Contract: `ai-schedule-compare.v1` — the literal of `SCHEDULE_COMPARE_CONTRACT_VERSION`
  (`ai_action_schedule_tools.py:65`), which the envelope stamps at its `contract_version` key; this record
  first printed `ai-action-schedule-compare.v1`, and the shipped string is the shorter one. Four modes
  (`current`, `latest`, `history`, `run`), all keyed
  by `reflection_project_id`, so a request that names no reflection is answered with the slot it needs
  rather than a guessed side. `limit`/`offset` page the run list and the rows; `MAX_DIFFERENCE_ROWS` is 40
  and `MAX_RUN_ROWS` 20; `row_count_total` with `truncated` keeps a capped page from reading as the whole
  grid; `coverage` carries `compared_domains`, `incomparable` and `not_compared` so an empty list is never
  "nothing differs"; `provenance` passes the engine's own `captured_at` and
  `source_moved_after_reflection` stamp through instead of the tool's clock.
- Permission and effect: `project.read`, `read` → `none`, no worker token, no proposal. Nine write-shaped
  words (`record`, `save`, `persist`, `apply`, `merge`, `delete`, `update`, `edit`, `write`) are refused by
  name rather than served the read, and the engine's refusal codes are translated rather than swallowed:
  `COMPARISONS_RUN_NOT_FOUND` is retryable only in `mode=latest`, where it honestly means nothing has been
  banked yet, and the same code from `mode=run` names an id that will never exist.
- Composition re-measured on the merged tree, three ways, the same instruments gap 6 uses: the stdio
  connector boots **54** (it passes no `schedule_compare` keyword, so the id is absent and nothing claims
  otherwise), the preview boots **62** with `schedule.compare` in `runtime.ai_tool_names` and no duplicate,
  production stays **83**. The third figure is unchanged because this family splits by *store*, not by
  surface: the deployed Activity Master is the request-scoped Postgres proxy, `compose_comparisons_service`
  answers `None` for it, and the runtime then hands the builder `None`, so the window routes and the
  assistant id are absent together rather than one of them half-mounted (`production_runtime.py:1888`,
  `:1867`). The AST keyword probe prints **37 / 38 / 13** (36 and 37 before this keyword, 13 unchanged),
  and the Table E names tuple prints **23** ids. `schedule.compare` is therefore the mirror image of
  `project.comparison`: the connector composes that one and not this one, the preview composes this one
  and not that one.
- Routing, in ten languages: 33 ids in `tests/test_intelligence_language_engine.py` and 17 in
  `tests/test_ai_action_schedule_tools.py`, the latter run against the *booted* 62-id catalog because the
  20-id registry fixture carries no `procurement.bid_compare`, and every bid-vs-grid control that had been
  written against the fixture was moved once that was measured. The concept and the tool hint are both
  required, which is what the mutant table in the registry section shows: the hint row dropped and the
  concept removed each turn the same 9 of 10 routing ids red, and only the joint mutant stops
  `tool_signature` from still claiming the concept. The first vocabulary published two aliases — Persian
  `جدول مقایسه` and English "comparison grid" — that indexed the bare word "comparison" and let a bid
  question reach this read; both were dropped rather than the collision widened, and
  `test_the_dropped_persian_comparison_alias_does_not_claim_the_grid` fails if either returns.
- Tests, per leg and never summed, each re-run on the merged tree (`bf0421d08`, whose `HEAD^{tree}` equals
  the predicted `a97d8f85b…`): A `tests/architecture/test_ai_action_tool_contracts.py` +
  `tests/test_ai_action_tool_registry.py` + `tests/architecture/test_production_runtime_route_wiring.py` =
  **50 passed in 38.55s (24 contract ids + 8 registry ids + 18 route-wiring ids)**; B `tests/test_intelligence_language_engine.py` = **325 passed in 230.49s**; C
  `tests/test_ai_action_schedule_tools.py` = **52 passed in 47.47s**; D
  `tests/architecture/test_production_runtime_schedule_wiring.py` = **10 passed in 58.17s**. The four together are
  this slice's touched set; `tests/knowledge` still posts its 24 Postgres-corpus skips for legs that run it.
- Negative controls, each restored byte-for-byte: the preview `schedule_compare` keyword deleted turns
  **27** ids red across the three schedule suites, including
  `test_no_mapping_outlives_a_tool_the_product_composes`, and `preview/runtime.py` returned to the hash it
  had before the edit (`494d18a31142ce392b061eb6c8cb9a11c7a1f03625923d5ca175be76d75d417f`); the three
  language mutants are the routing table above; and the anchor sweep run against `origin/main` reads 61 rows
  out of shipped blobs and falls back to this branch for exactly one, which is the new module.
- Docs in the same slice: `ASSISTANT_TOOL_REGISTRY.md` gains the 62nd Table E row, the family-section
  lead, the WIRED_READ paragraph rewritten for the store split, the "Comparisons window read" section with
  its five-mutant table and its two selectors, gap 6's re-measurement and gap 11; `QODER-CONNECTION.md`
  gap 6 says why the connector staying at 54 is correct and names the mirror-image `project.comparison`
  claim; the roadmap gains this section and the `workspace.read` squash retrofit below. Eleven source
  coordinates moved under this slice's insertions and are re-pinned across the three documents
  (`production_runtime.py` 1452→1454, 1481→1483, 1511→1513, 1648→1650, 1719→1721, 1767→1769, 1806→1808,
  1840→1861; `preview/runtime.py` 2258→2264, 2588→2616; `qoder_capability_registration.py` 326→333), each
  located by matching the cited line and its two lines above against the old blob rather than by counting
  hunk lines — the bare text repeats, so `authorization_policy=policy,` has three homes in the deployed
  runtime and a digit-only search pins the citation into the wrong call. One citation was simply wrong
  rather than moved: the `workspace.read` record's `workspace-view.ts:2918` for the line-numbers toggle
  names that file's `gantt` parameter on `origin/main` and on the workspace squash alike; the toggle is
  `:2919`.
- Status: `WIRED_READ`. Open gaps, each with an owner decision behind it: (1) the connector carries no
  `schedule.compare`, so a Qoder session cannot ask for the grid even though the contracts exist — the
  same surface question the `progress.*`, `document.*`, `knowledge.*`, `activity.read` and `workspace.read`
  rows leave open; (2) the window's own knobs (`group_by`, the column registry, an unbounded page) are
  refused by code, so "group the differences by WBS" is a refusal rather than an ungrouped table, and
  closing it needs the service to return groups; (3) `mode=history` lists runs by identity only — payload
  bodies are deliberately not included, which is what `provenance.payload_bodies_included` says; (4) the
  engine's own `merge` of a reflection is a different permission and a different id, so this read never
  writes; (5) the deployed-browser evidence that would raise the row to `LIVE_VERIFIED` is unchanged.
- Remaining for this line: **3.25 working days** — `schedule.calculate` (~0.75, the write half of the pair
  this record delivers and the only one of the two that needs a worker token and the production-only
  `SchedulingJobAPI`), `cost.*` (~1), `risk.create` + `risk.update` (~0.75) and `decision.*` (~0.75) — four
  figures that sum to the one this bullet opens with. `project.read` and `import.*` stay excluded: each waits
  on a service or an engine this line does not have, not on implementation time.

## Delivery record — `schedule.calculate` (2026-12-22)

**PR:** #2690, **merged** as squash `ffbed0a2b` — the landing and its tree proof are the final section of this
record, not this line, because the sentence written here first said "ready and open against `main` with head
`58e470183`", which was true when it was measured and then went stale twice over: the head moved to the
PR-number commit `b088959a5`, and the checks ran green on that one. The first version of this sentence said
"none yet, and this record says so rather than inventing a number", which was also true when measured;
the number arrived when the branch was pushed, and the record carries the read-back
(`gh pr list --head … --json number,state,isDraft,headRefOid` → `{number: 2690, state: OPEN, isDraft: false}`)
rather than an assumed one. The work sits on
`feat/ai-assistant-schedule-calculate-2026-12-22`, branched from `c165cd10b` — the `schedule.compare`
squash (#2673) whose record ends the section above — with `origin/main` **39** commits ahead of that base
as this is written (tip `1c7a36f13`, #2688). The figure moved while this slice was being written: it read
**36** at the first measurement and a background `fetch origin main` fast-forwarded the remote ref three
commits mid-session, so the number here is the one `git rev-list --count c165cd10b..origin/main` prints now
rather than the one remembered from then. Two commits carry the slice — the code commit `825758ac3`, **12**
paths, `2212 insertions(+), 52 deletions(-)` for the commit as a whole, which is
`1186 insertions(+), 52 deletions(-)` across seven `src/` modules and three test edits, plus the two new
modules this slice adds (572 and 454
lines) — and a record commit, **3** documentation paths: 190/17 in this file, 162/27 in
`ASSISTANT_TOOL_REGISTRY.md`, 14/2 in `QODER-CONNECTION.md` (`git diff --numstat`, read at the moment this
sentence was written — the roadmap figure moves by its own lines until the commit is taken, which is why it
is quoted per file rather than as a remembered total). Then `main` was merged, not rebased: `git merge
--no-ff origin/main` at `1c7a36f13` produced `76288a3ba` with **no conflict**, because the 39 commits share
exactly one file with this slice — `src/construction_pm/http/production_composition.py`, which TOOLS-004
(#2676) grew with the due job services while this slice grew it with the scheduling-job holder seam. The
merge's carry was proved rather than assumed: of the record commit's 15 paths, **14** are blob-identical
between `1c1bf87ee` and `76288a3ba` and the one that differs is that shared file, where the diff is main's
`job_service_legs` import arriving. `python -m compileall src/construction_pm` exits 0 on the merged tree.
Every number this record claims was then re-read on that tree, and all of them held: the AST keyword probe
still prints **38 / 38 / 13**, the booted preview still composes **62** ids with `schedule.calculate` absent
from it, the Table E one-liner still prints **24**, the anchor sweep against the merged `HEAD` prints
`checked 63 drift 0 []` at exit 0 while `origin/main` keeps its `drift 2` until this lands, the published
CALC selector prints **88 passed, 314 deselected**, the six-path leg prints **124 passed**, and the language
module with the contracts and connector-composition files prints **449 passed**. Three
`http/production_composition.py` citations did move with main's growth and are re-pinned here
(`compose_comparisons_service` 1021 → 1022, `compose_scheduling_job_api` 1535 → 1558 with its two
constructions 1561/1583 → 1584/1606), and a fourth turned out to have been wrong on both trees: the
transport table's `production_composition.py:1007-1053`, which never held the MCP mount that now sits at
`:2274-2281`.

- Canonical authority: `SchedulingJobAPI` — the object the browser's recalculate control answers from on
  `/api/v1/schedule/projects/<id>/jobs`. The falsifiable claim is the *one-object* claim, and it is
  opposite to the read above: `compose_scheduling_job_api`
  (`http/production_composition.py:1558`) is the only place in `src/` that constructs one (`:1584`,
  `:1606`), it is called from inside `build_project_lifecycle_wsgi_app`, and that app hands the mounted
  instance back out through `scheduling_job_api_sink` (`:1709`, called at `:1838`). Because the deployed
  runtime composes its assistant catalog *before* it composes the app, what travels to the builder is
  `SchedulingJobApiHolder` (`ai_action_schedule_tools.py:590`): empty when the id is advertised, filled a
  moment later by `adopt` (`:605`), and refusing a second different object with
  `AI_ACTION_SCHEDULE_CALCULATE_SECOND_AUTHORITY` (`:607`). An unfilled holder answers
  `AI_ACTION_SCHEDULE_CALCULATE_NOT_MOUNTED` (`:723`) instead of queueing a run no worker will claim. The
  tool recomputes nothing and runs no engine.
- Contract: `ai-schedule-calculate.v1` — the literal of `SCHEDULE_CALCULATE_CONTRACT_VERSION`
  (`ai_action_schedule_tools.py:516`), the id tuple at `:515`. One input field, `snapshot_id`: every other
  fact a calculation needs is carried by the published snapshot itself (its calculation identity, activity
  and relationship counts, engine version) or by the session scope the run is bound in, so a
  caller-supplied copy would be a second authority over a schedule. `additionalProperties: False` (`:822`)
  plus an explicit refusal of the sixteen derived names (`_CALCULATE_REFUSED_FIELDS` at `:530`,
  `…_FIELD_NOT_AUTHORITY:` at `:686`, an unrecognised key at `:689`) means `{"snapshot_id": "S-1",
  "force": true}` cannot come back as a run that honoured the caller's `force`.
- Permission, effect, approval: `project.write`, `create` → `write` (`:806`), `resource_domain="schedule"`
  (`:807`), `requires_human_approval=True` (`:808`) — the only `human` cell among Table E's 26 rows, whose
  other 25 approval cells say `none` because they are reads; that is what re-reading the table for this
  record printed, and it is why this id is judged on a proposal rather than on an answer. The previous
  record said this half "needs a worker token"; the measured answer is narrower and is pinned rather than
  left as prose: the *tool* takes none
  (`worker_token_used: False`, `:657`), it only submits, and the worker that later claims the row is a
  different actor that this slice neither runs nor observes. Queued is not finished, so `status` reports
  the call (`queued`/`deduplicated`/`refused`, `:525`) while `job_state` reports the register
  (five states, `:521`), `read_back` carries the row fetched after submitting (`:791`),
  `recalculation_performed` is true only if that read-back says `SUCCEEDED` (`:797`), and a lost read-back
  keeps `writes_performed` at 1 and names the missing proof (`:773`, `:778-790`) instead of rewriting a
  landed write as a refusal. Twenty-three of the engine's codes are translated with `retryable` stated per
  code (`_CALCULATE_REFUSALS`, `:553-580`).
- Composition, re-measured on this tree with the same three instruments gap 6 uses: the connector boots
  **54** — in-process, its own stderr printing 54, with neither `schedule.compare` nor
  `schedule.calculate` among the ids — and its AST probe still hands the builder **13** keywords; the
  preview boots **62** from `runtime.ai_tool_names`, `schedule.compare` present and `schedule.calculate`
  absent, because it passes no scheduling-job repository or runner to the lifecycle app; production moves
  **83 → 84** by the same arithmetic it has always used on this line (no `P6_TEST_POSTGRES_DSN` exists on
  this host, so the deployed runtime is composed, not booted). The AST keyword probe prints **38 / 38 /
  13** — production gains the `schedule_calculate` keyword over the 37/38/13 the previous record measured,
  and preview and connector do not move, which is the whole composition claim in one line. The Table E
  names tuple prints **24** ids. This is the first id the *deployed* runtime composes and no other surface
  does — the mirror of the store split that cost `schedule.compare` its production row.
- Routing, in ten languages: **88** ids of the language module's 402 (the CALC section), selected by the
  `-k` line in the registry's family section. Every primary sentence and its second spelling resolves to
  the registered command in fa, en, ar, tr, fr, de, es, ru, zh and hi; the two annotations divide the
  work, which is measured rather than assumed (dropping the `TOOL_HINTS` row leaves Persian, Hindi and
  Chinese at `AMBIGUOUS`, removing the concept row adds Turkish, and the joint mutant equals the concept
  alone until `tool_signature` stops claiming `schedule_run`). Publishing the English alias
  "recalculation run" instead of "recalculate schedule" was tested and rejected: the multi-word spelling
  indexes the bare part `run`, which stole `schedule.compare`'s run-number leg, and
  `test_the_run_leaves_the_grids_own_row_number_with_the_grid` is one of the five ids that mutant turns
  red. Persian publishes the compound `دوباره‌محاسبه` for the same reason; Arabic pays a real cost, which
  is pinned instead of argued away — six read questions move onto other answers, and
  `test_the_run_vocabulary_moves_only_clarifications_onto_read_questions` asserts exactly the moved set
  (`ar`, `ar`, `es`, `es`, `fr`, `ru`) rather than a count. And a surface without the register is not
  quietly rerouted: with `schedule.calculate` removed from the 21-id live tool map, all ten primary
  sentences answer `clarification`/`AMBIGUOUS` with no command — measured on this tree — because the
  resolver scores only the tools it is handed.
- Tests, per leg and never summed, each run alone and then together: A
  `tests/test_ai_action_schedule_calculate_tools.py` = **20 passed in 16.83s** and B
  `tests/architecture/test_production_runtime_scheduling_job_wiring.py` = **9 passed in 43.64s** (the two
  modules this slice adds); C the CALC selector above = **88 passed in 122.96s**, inside D
  `tests/test_intelligence_language_engine.py` = **402 passed** in 269.20s and again, after the one docstring
  line this slice changes in that file, in **370.90s** — same count, wall time that varies with what else the
  machine was running, so the count is the claim here and not the seconds; E
  `tests/test_ai_action_schedule_tools.py` = **52 passed in 93.19s** (the read half, re-run to prove the
  shared guards this slice edited still answer), F
  `tests/architecture/test_ai_action_tool_contracts.py` = **25 passed in 6.10s**, G
  `tests/test_ai_action_tool_registry.py` = **8 passed in 16.49s** and H
  `tests/architecture/test_production_runtime_schedule_wiring.py` = **10 passed in 31.64s**; A, B, E–H in
  one command are **124 passed** — 197.50s the first time, 203.56s re-run after this record's prose settled,
  and `--collect-only` over the same six paths prints
  20 + 9 + 52 + 25 + 8 + 10 = 124, so no leg silently skipped. C and D are the same run at two depths and
  are not added to the 124. `schedule.calculate` is added to the registry module's mutation loop with
  `assert tools[mutation].action != "read"`, and to `EXPECTED_TOOLS`, so a registry that stops composing
  it fails rather than shrinking quietly.
- Negative controls: six mutants, each restoring its file byte-for-byte with the hash re-checked after the
  write-back and `git status` clean of residue afterwards — concept id renamed **24** of 88 red (74.02s),
  hint row dropped **23** (126.92s), both together **25** (240.20s), the English alias re-published as
  "recalculation run" **5** (169.27s), the payload refusal removed **1** of 20 (`test_every_authority_field_is_refused_by_name_instead_of_quietly_dropped`,
  7.48s) and the lifecycle sink removed **1** of 9
  (`test_the_deployed_runtime_fills_the_holder_the_catalog_reads`, 19.23s). The first three are why the
  vocabulary section states which annotation carries which language; the last two are why the write is
  tested against the composition and not only against itself.
- Docs in the same slice: the 63rd Table E row and the family section in `ASSISTANT_TOOL_REGISTRY.md`,
  gap 6's re-measurement, the Table E lead corrected from twenty-seven ids to the **26** rows the table
  actually carries, the `QODER-CONNECTION.md` gap note saying why the connector staying at 54 is correct,
  and this record. Nine prose coordinates moved under this slice's insertions and are re-pinned across the
  three documents (`production_runtime.py` 1454→1458, 1483→1487, 1513→1517, 1806→1812, 1843→1847,
  1851→1855, 1861→1872; `qoder_capability_registration.py` 333→336; `ai_action_schedule_tools.py` 63→65),
  each located by reading the line it names and the two above it. Four turned out wrong rather than moved
  and are corrected rather than shifted: gap 6's two `build_ai_action_tools(` links (named `:1721` and
  `:1769`, which hold comments — the call exists once, at `:1872`), the workspace-era `activity_api`
  citation that had gone stale by two slices (`:1511` → `:1517`), and this document's own `risk.identify`
  citation of `production_runtime.py:1660` for `build_risk_dependencies(` — `:1650` holds
  `report_schedule_store,` on `origin/main` and `policy,` on this head, while the call is `:1692`/`:1696`
  with its `checker=` keyword at `:1701`. Five markdown links whose visible text and `#L` fragment disagreed
  after the previous slice are closed, which an audit of every `[…:N](…#Lm)` link in the two files now
  confirms leaves one intentional case: `QODER-CONNECTION.md:305`, where a sentence names two coordinates
  and a fragment can carry one — re-run after this record's final edits, it still prints exactly that one.
  Six things inside this slice's own new prose were caught by the same instruments and fixed here: "fifteen"
  refused fields (the tuple is **16**), "twenty-four" translated
  codes (**23**), and the anchor sweep's predicted output — the module it cites is no longer new, so
  before the code commit `REF=HEAD` read the shipped 509-line blob and printed
  `checked 63 drift 2 ['schedule.compare', 'schedule.calculate'] from working tree []`, `REF=origin/main`
  printed the identical line because this branch tip *was* that commit, and only an unresolvable `REF` sent
  every module through the working-tree fallback, where the sweep prints `checked 63 drift 0 []` with 27
  module names after `from working tree`. After `825758ac3` the first reading changed and was re-measured:
  `REF=HEAD` now prints `checked 63 drift 0 []` with an empty fallback list, while `REF=origin/main` keeps
  its `drift 2` until the branch merges. All four runs are in the registry's provenance cell rather
  than the convenient one. The `live_tools` fixture's docstring claimed an "18-tool registry" and the
  counted figure is **21**. Two more of this record's own sentences failed their re-read: the closing bullet
  said the two schedule reads are reached "from all ten languages", which is true only of
  `schedule.critical_path` and only through `test_a_read_request_finds_the_registered_command`, and the
  `CALC_PROSE` anchor was written as `:2200` where the table opens at `:2198`. Both are corrected above
  rather than left plausible.
- Status: `WIRED_WRITE`. The row is wired through the real composition, the contract, the registry, the
  routing and the tests above; it is not `LIVE_VERIFIED`, and what stands between the two is the same
  thing gap 6 records: no Postgres DSN on this host, so no deployed runtime was booted, no worker claimed
  a submitted row, and no recalculation was observed to land. Open gaps, each an owner decision: (1) the
  connector and the preview carry no durable job register, so a Qoder session cannot ask for a
  recalculation at all — advertising the id there would be the worse product, and the refusal is tested
  (`test_the_durable_run_id_reaches_only_the_surface_with_a_register`); (2) nothing reads the register after
  the turn ends — the answer's own `read_back` is the only view of the row this line gives, and no assistant
  id anywhere in `src/` names a scheduling job (a grep for a `tool_name` holding `job` across the
  `ai_action_*tools.py` modules prints nothing), so "is that run finished yet?" has no surface to reach;
  closing it needs a job-status read id, which is a new capability rather than a wire; (3) a `str`-typed
  revision is refused before submission rather than normalised, because the register's single-flight
  fingerprint hashes a number and a string would queue a run the operator's own click does not recognise
  (`:736-745`, `http/project_lifecycle_routes.py:11131` on the turn door, `:11319` on the execute door); (4) the Arabic vocabulary cost above; (5) closed by
  the landing below, and only by it: #2690 merged as squash `ffbed0a2b` with all nine check rows green on the
  pinned head, and the tree equality proved. The status word does not move on that account — gap 6 is what
  holds `LIVE_VERIFIED`, and a merge does not boot a runtime.
- Remaining for this line: **2.5 working days** — `cost.*` (~1), `risk.create` + `risk.update` (~0.75) and
  `decision.*` (~0.75); the schedule pair is closed, so the `0.75` the previous record carried for this id
  is the only figure that left the sum. The §-table's third schedule name, `schedule.read`, was never a
  remaining figure on this line and stays out of it: the read a "how does the schedule stand" question needs
  is already served by Table D's `schedule.critical_path` and `schedule.health_summary`, measured against the
  21-id registry that now carries `schedule.calculate` — `test_a_read_request_finds_the_registered_command`
  (`tests/test_intelligence_language_engine.py:426`) runs each of the ten `READ_SENTENCES` (`:79-90`) to
  `schedule.critical_path`, and `schedule.health_summary` is pinned in German (`:519`, `:1844`), English
  (`:1843`) and Persian (`:1826`). The last three lines are this re-read, not the sentence I had drafted for
  them: I first wrote "reach from all ten languages" for both ids, then opened `CALC_NEIGHBOURS` (`:2186`) and
  its prose twin `CALC_PROSE` (`:2198`) and found `schedule.health_summary` in five languages there
  (en, de, fa, ru, zh) and `schedule.critical_path` in two (en, ru), so the ten-language claim survives only on
  the parametrised test's own table. `project.read` and `import.*` stay excluded: each
  waits on a service or an engine this line does not have, not on implementation time.

### Landing proof (2026-12-22)

The head this record names moved once after the record was written: the PR-number commit `b088959a5`
replaced `58e470183`, and `b088959a5` is what CI was gated on. That is why the gate is a census of
check runs for one pinned SHA and never a `gh pr checks --watch` exit code — a watch ends on
*some* conclusion, not necessarily one that belongs to the head under review. Measured on
`b088959a594d8392e515dfe2aea5e456ad1704f5`: `rows=9 success=9 failure=0`, the nine being `test (3.11)`,
`test (3.12)`, `test (3.13)`, `postgres`, four `typecheck (apps/…)` rows and `Vercel Preview Comments`.
Actions legs and vendor rows are counted together here because all nine are green; had a vendor row sat
red, `mergeStateStatus: UNSTABLE` would have been the steady state and the merge would have needed an
admin override that this line does not reach for.

The merge itself ran behind a live guard, not a remembered one: re-fetch `origin/main` and require it to
still be `1c7a36f1352e1f578e2d3a2dfa32330037ac5d78`, require `pulls/2690 .head.sha` to still be the gated
head, require `state == open`, and require exactly **1** open PR to carry that head. Only then
`gh pr merge 2690 --squash --match-head-commit b088959a5…`. First attempt did not merge at all — a
`TLS handshake timeout` on the API call broke the `&&` chain before the merge line, which is the correct
failure mode for a guard: silence, not a guess. Read-back is `{merged: true, state: closed,
merge_commit_sha: ffbed0a2b}`.

`prove_2690_landed.py` then decided the claim, run with its exit code captured directly rather than
behind a pipe (an earlier dry-run through `tail` printed `exit=0` next to a `landing: FAIL`, which is
exactly how a false PASS gets into a record). All eight clauses PASS at exit 0: the sentinel
`tests/test_ai_action_schedule_calculate_tools.py` is absent at `pre = origin/main^` and present at
`new_main`; `new_main^{tree}` = `a8f6b2dc8` equals both `git merge-tree --write-tree pre head` and the
head tree, so the landed content is the predicted content; `git diff --name-only pre new_main` is the
15 paths the PR record itself lists, with `extra=[] missing=[]`; zero per-file blob differences between
`head` and `new_main`; and 64 sampled paths outside the unit unmoved between `pre` and `new_main`, so the
squash did not rewrite other lines' work. The two planted controls confirm the instrument bites rather
than flatters: against the pre-merge head `58e470183` one blob differs (the docs re-pin that only the
gated head carries), and with the base moved to `origin/main~4` eight unexpected paths appear. A PASS
with silent controls would prove nothing.

Because the predicted squash tree equals the head tree — `merge-base(head, main)` *is* the main tip,
after the merge described above — the next unit's branch was cut from `b088959a5` rather than from a stale
local main, which is the difference between starting a slice on the landed content and starting it on
something 39 commits behind that later has to be reconciled.

## Delivery record — `cost.read` (2026-12-22)

**PR:** #2707, opened against `main` at `5932faa99` with head `106a26d0a`. The commit this record ships in
moves that head, which is exactly why the gate on it is a census of check runs for one pinned SHA and never a
`gh pr checks --watch` exit code: the landing proof appended after the merge names the head CI was gated on
rather than inferring it from the branch. The work sits on `feat/ai-assistant-cost-read-2026-12-22`, cut from `b088959a5` — the head
#2690 landed on, so the branch starts on the schedule pair rather than on a main that predates it. Three
commits carry the slice before the merge described below: the code commit `a6f945d7b` (**14** paths,
`1891 insertions(+), 3 deletions(-)`), the citation re-pin `fe94722f5` (3 documentation paths), and
`bf5bbfa74`, which merges `origin/main` at `c7fddcb07` with **one** conflicted file. `origin/main` then moved
again while this record was being written — `550fe9ccd` (WB-01's witness-boot leg) and then `5932faa99` (line
3's COST-002c, the project default cost account) — and the branch carries that merge too (`4e0a1c952`, **no**
conflicted file, `933 insertions(+), 50 deletions(-)` across 16 paths), because a green gate on a stale base is
not a merge gate.

That second merge is the interesting one for this family, and it was not assumed away: COST-002c grew
`src/construction_pm/cost_api.py` (+2) and `cost_application.py` (+32) — the very service this read wraps. The
merge moved `_error` from `cost_api.py:519` to `:521`, which is the coordinate this module's own docstring
cites twice, and the re-pin commit had missed it: the cite was **wrong on both trees** before this slice
(`:459` holds `"description": stored.account.description,`), found only by reading the line the sentence named
rather than trusting the arithmetic that moved the others. Both places now read `:521`, verified against
`git show HEAD:src/construction_pm/cost_api.py`. The write-side rule COST-002c adds — a default account
applied to *new* expenses only — changes nothing this read asserts, because the read passes the store's rows
through and never derives a number; the merged tree re-ran every leg below to prove that rather than argue it.

- Canonical authority: `construction_pm.cost_api.CostAPI`, the object the `/api/…/cost` routes answer from,
  handed to the registry whole as `cost=CostReadDependencies(cost_api=…, authorization_policy=policy,
  project_access=…)` (`mcp_server_cli.py:433`, `preview/runtime.py:2940`,
  `deployment/production_runtime.py:1867` building `ai_cost_dependencies` for the `cost` keyword at `:1979`).
  No second repository, no SQL in the assistant layer: the four modes are `list_expenses`, `read_expense`,
  `summary` and `list_accounts` (`ai_action_cost_tools.py:73`), each a method the service already has, and
  `test_each_surface_composes_exactly_one_cost_api` plus
  `test_the_assistant_bag_and_the_tools_read_the_same_cost_object` are what make the one-object claim a test
  rather than a sentence. The connector's copy is the `CostAPI` it had already built for the risk tools'
  overrun figures (`test_the_connector_shares_its_risk_cost_api_with_the_assistant`), so the family did not add
  a store to that surface — it added an id.
- Contract and refusals: `ai-cost-read.v1` (`:70`); seven accepted fields (`:75-77`), anything else refused by
  name with twelve write-shaped words separated out (`:87-100`, `:188-196`) so `post_cost` cannot read as an
  accepted key; `mode` bounded to the four (`:291`), `expense_id` required only by the mode that needs it
  (`:306`) and refused by the others (`:308`), `limit` 1–100 against `DEFAULT_EXPENSE_ROWS` 25 and
  `MAX_ACCOUNT_ROWS` 200 (`:81-83`, `:318-324`); a scope mismatch (`:102-103`) and a missing session are refused
  before any store lookup. `action="read"`, `resource_domain="cost"`, `requires_human_approval=False`
  (`:408-410`) — the row's approval cell is `none` because the module cannot write.
- Help basis, stated because the id is not a §5 stage item: G57529-01 page 32 (the expense triple, and
  "P6 Professional does not include expenses when leveling resources"), G57535-02 page 23 (Remaining Cost =
  Budgeted or Planned Cost − Actual Cost, applied at `cost_persistence.py:215`) and G57535-02 page 58 (the three
  accrual values, `cost_persistence.py:20`). The eleven §5 capabilities are delivered; this family is the same
  kind of Help-parity extension as `document.*`, `audit.read`, `knowledge.*`, the progress pair,
  `activity.read`, `workspace.read` and the schedule pair, and the roadmap's own open list carries it as
  `cost.*` at `:856`.
- Composition, measured on the merged tree with the three instruments gap 6 uses: connector **55** — up from 54,
  the first Table E id since the knowledge family to move that figure, because the `cost` keyword is passed on
  this leg (14 keywords, none `None`-valued); preview **63**; production **85** by keyword arithmetic, labelled
  as such because no `P6_TEST_POSTGRES_DSN` exists on this host. The AST probe prints **39 / 39 / 14**, the
  Table E names tuple prints **25** (`ai_action_cost_tools.py` publishes `COST_TOOL_NAMES`), and the anchor
  sweep prints `checked 64 drift 0 [] from working tree []` at exit 0 against `REF=HEAD`, and
  `checked 64 drift 0 [] from working tree ['ai_action_cost_tools.py']` against `REF=origin/main` — that last
  reading is the published fallback, not upstream support, because `origin/main` carries no such module and
  the row is therefore checked against the blob that lands it. Red is reachable: the same command against a
  copy of the registry with this row planted one line off (`#L407` → `#L409`) prints `checked 64 drift 1
  ['cost.read'] from working tree []` and exits 1. An earlier reading on this slice, before the module's own
  lines settled, did name the row: `drift 1 ['cost.read'] from working tree ['ai_action_cost_tools.py']` at
  exit 1, at 10:07 UTC.
- Routing, in ten languages: **49** ids of the language module's 452 (selector
  `-k "expense or turkish_accusative or cpi_question"`). Every primary sentence resolves in fa, en, ar, tr, fr,
  de, es, ru, zh and hi, with the Arabic ask answered in Persian (`COST_ANSWER_LANGUAGE`) because the detector
  puts both scripts in one bucket — the same engine behaviour the Comparisons record names. Six second spellings
  reach the same command, the three non-default modes bind from prose where the engine can bind them, and fifteen
  neighbour sentences were measured before and after: thirteen did not move, two moved correctly (a bare
  "Zeige die Kosten im Projekt" used to ask `schedule.compare` for a reflection id nobody mentioned).
- Two measured limits, both pinned rather than smoothed over. The Turkish accusative
  `proje giderlerini göster` does not reach the read and is not even offered: `resolver.py:222` keeps exact
  concept hits, «proje» is exact, so the expense noun is discarded before scoring, which costs the read its
  concept and its subject (15 against six reads tied at 19, `AMBIGUITY_MARGIN` being 2 at `resolver.py:46`,
  applied at `:812`). `giderlerini göster` — the same suffixes with no exact noun to displace — resolves at 22.
  The remedy is an agglutinative peel rule, not another alias, because an alias cannot reach a token that was
  dropped before scoring. Second: a category named in prose is not bound into `category`, so the answer is the
  unfiltered page; the payload's `category_vocabulary` is what keeps a typo'd category from reading as an empty
  project. Both are gap 12 of `ASSISTANT_TOOL_REGISTRY.md`.
- Tests, per leg and never summed, each exit 0 on `4e0a1c952`: cost unit **28** in 15.63s, cost wiring
  **17** in 56.37s, tool registry **8** in 25.10s, plugin package **22** in 54.75s, MCP composition (both
  files together) **22** in 67.63s, and the merged run of cost unit + language engine + registry +
  `tests/architecture` **592** in 947.35s. Alongside them the instruments were re-run rather than quoted:
  the connector boots **55** capabilities, the preview **63** with `cost.read` appearing exactly once and
  `runtime.cost_api` an instance of `CostAPI`, and the language module collects **452** ids of which the
  routing selector picks **49**.
- Negative controls: eight mutants on this tree, each restoring its file byte-for-byte with the bytes compared
  after the write-back and `git status` clean of the path afterwards — `TOOL_HINTS` row dropped **1 of 49**
  (only the annotation test, which is why it exists); `TOOL_SUBJECTS` row dropped **20**; `expense` concept id
  renamed **21**; hint **and** subject dropped **20**, proved to be the *same* twenty ids rather than a count
  that happens to match; `evm.summary` subject row dropped **2** (the CPI repair); the write-field refusal
  removed **5 of 28**; the whole-project filter guard removed **1 of 28**; the connector `cost` bag removed
  **2 of 47** across the wiring, registry and plugin-package suites
  (`test_the_assistant_bag_and_the_tools_read_the_same_cost_object[connector-…]` and
  `test_the_connector_shares_its_risk_cost_api_with_the_assistant`).
- Docs in the same slice: the 27th Table E row and the 64th row the sweep counts, the new
  `### The cost roll-up read` family section, gap 12, gap 6's re-measurement, the Table E lead moved from
  twenty-six ids to the **27** the table now carries, the Derivation and Line-anchors provenance cells, the
  `QODER-CONNECTION.md` gap 5 append (why 54 → 55 is correct rather than stale) and its per-account arithmetic
  at **52 of 55** and **48 of 55** — arithmetic, still labelled as such — and `INSTALL-AND-VERIFY.md` moved from
  54 to **55** in its three live figures. Forty-seven prose coordinates moved under this slice's insertions and
  were re-pinned across the three documents by hunk arithmetic, then checked a second way: **41** `file:line`
  pairs read back against `git show HEAD:src/construction_pm/<module>` printed `misses 0` at exit 0, with the
  checker itself under test — a planted reorder of `cost_persistence.py:20` registers as a miss, and a first
  version whose prefix lookup returned the dict key instead of its value reported the two language-suite rows
  as beyond end-of-file before that was caught. Historical A→B lists and
  dated re-measurement narratives were left exactly as written.
- Status: `WIRED_READ`. Not `LIVE_VERIFIED`, and the reason is the standing one rather than a new excuse: no
  Postgres DSN on this host, so the deployed runtime is composed and counted rather than booted, and no cost
  question has been asked from inside a Qoder session against a named deployment (gap 2's threshold, gap 6's
  three-surface split, gap 7's evidence rule). Open, each an owner decision: (1) the expense writes
  (`create_expense`, `update_expense`, `delete_expense`) stay unmounted, so an assistant can read a cost it
  cannot correct — closed 2026-12-23 by the expense-write record below, which mounts the trio beside this read
  under its own three ids; (2) `BudgetAPI.spending_plan` and the activity-level cost columns are outside this read and
  named in `omitted_surfaces`; (3) the two gaps above are engine work with a cross-family cost; (4) the read is
  page-bounded by this module (`MAX_EXPENSE_ROWS`), because `list_expenses` takes no limit, and a caller who
  needs the whole ledger needs an export rather than a chat answer.
- Remaining for this line: **2.0 working days**, down from the 2.5 the previous record carried. The `cost.*`
  entry was estimated at ~1 day for the family; the read is what that day bought, and the three expense writes
  are a second estimate rather than a remainder, because they run through the proposal lifecycle this read does
  not touch: `cost.*` writes ~0.5, `risk.create` + `risk.update` ~0.75, `decision.*` ~0.75. `project.read` and
  `import.*` stay out of the sum — one waits on a canonical project read service this line does not have, the
  other on an engine.

### CI finding on `70387fee0`, and the gate that missed it

The census armed on that head reported **5** green rows and three red ones — `test (3.11)`, `test (3.12)` and
`test (3.13)`, one workflow run (51044008861) with one failing statement in each:
`tests/test_ai_action_schedule_tools.py::test_the_preview_composition_registers_the_comparison_read`, at
`1 failed, 12236 passed, 27 skipped` (1089.13s, 1121.72s, 611.29s). That test pins the whole booted preview
catalog — the count assertion sat at `tests/test_ai_action_schedule_tools.py:774` then and at `:779` on that
tree (`:784` on this one) — and it is the only assertion
on the tree that counts the composition instead of naming an id, which is precisely what this family's mount
changes. The set it printed was the **63** the record above already carries, and the failure was reproduced
locally before anything was edited (`1 failed in 52.82s`). The pin moved in `13bec659a`, where the comment now
says the number snapshots the whole catalog and is bumped by whichever family adds an id while the schedule
family's own claim stays the presence assertion above it. Nothing else on the tree pins a composition total: the
capability-registration set (`tests/test_qoder_capability_registration.py:117-121`) is read over three tools the
test builds by hand at `:105-109`, the risk tests derive theirs from `RISK_TOOL_NAMES`
(`tests/test_ai_action_risk_tools.py:228` on this tree, `:223` on the one that record was written against, with `:939` and `:1067` as the subset reads that were `:930` and `:1058`), the deployed wiring test
counts how often one id appears rather than the catalog
(`tests/architecture/test_production_runtime_cost_wiring.py:342`), and the document family reads a subset
(`tests/test_ai_action_document_tools.py:758`).

The gate above did not run that file — the merged leg was cost tools, language engine, registry and
`tests/architecture` — so the red was the gate's blind spot rather than a product defect, and the gate is wider
now. `origin/main` moved twice while CI ran (`cc22f619d`, then `803dbd60a`, COV-02's help-parity TSVs and the
acceptance matrix), and the branch carries that merge as `8e1b58fc1` with **no** conflicted file. The merge's
paths are documentation-only, so the re-run targets what can actually read them. Every leg below exit 0 on
`8e1b58fc1`, per leg and never summed: schedule family **52** in 60.00s (the CI red, now a named leg),
help-parity proof drift **12** in 4.03s, the four doc-artefact readers **62** in 14.55s, cost unit **28** in
28.64s, cost wiring **17** in 72.20s, registry **8** in 27.13s, plugin package **22** in 60.30s, MCP composition
**22** in 97.56s, and the widened merged gate — cost tools, language engine, registry, `tests/architecture` and
the schedule family — **644** in 1334.83s (1354.5s wall), which is the earlier 592 plus the 52 the
schedule file contributes, so the two runs differ by exactly the leg that was missing. The instruments were
re-run rather than quoted: the connector boots **55** and its id census prints **55** names, the preview boots
**63** with `cost.read` appearing exactly once and `runtime.cost_api` an instance of `CostAPI`, and the
published anchor sweep prints `REF=HEAD` → `checked 64 drift 0 [] from working tree []` and `REF=origin/main` →
`checked 64 drift 0 [] from working tree ['ai_action_cost_tools.py']`, both at exit 0. The preview census was
re-run a second way by accident worth recording: the same script with `CUBI_AI_ACTIONS_ENABLED` unset in the
shell prints **31** ids, `cost.read count 0` and no `cost_api` attribute at all, which is the flag gate gap 6
names rather than a drift in this family.

One prose coordinate the same pass corrected. `INSTALL-AND-VERIFY.md` said the preview figure "the sentence
above carried as 61 is **63** on the same slice", which folded two slices into one: `schedule.compare` took the
catalog 61 → 62 on 2026-12-21 and this slice takes it 62 → 63. The sentence now says so. It is the same class of
error the citation rule exists to catch — arithmetic written where history was meant.

CI is re-armed on the head this commit produces, with the same census instrument whose red path is already
proven: it exited 1 naming the three jobs above on `70387fee0` instead of reporting the green it later has to
certify, so a `CI_CENSUS verdict=PASS` line is a state that instrument cannot reach by accident.

### Landing proof for #2707 (2026-12-22)

The gate was the census, not a watch: on `26e1ba0da` — the head after the third `origin/main` sync, whose
paths are disjoint from main's — `CI_CENSUS verdict=PASS rows=8 success=8 failure=0`. The merge ran behind a
live guard (`guard_2707.py`) that re-fetched `origin/main` and required it to still be
`001d260ac`, required `pulls/2707 .head.sha` to still be `26e1ba0da`, required `state == open` and exactly
**1** open PR carrying that head, and only then ran
`gh pr merge 2707 --squash --match-head-commit 26e1ba0da…`. It printed
`live_main=001d260ac expected=001d260ac match=True`, `checks rows=8 unfinished=[] red=[]`, merge rc 0, and the
read-back `{merged: true, state: closed, merge_commit_sha: 26225e172f…}` — so main's tip is the squash.

`land_proof_v2.py` decided the claim, with its exit code taken directly rather than behind a pipe. All of it
PASS at exit 0: `my_delta=19 landed_delta=19` with `only_in_landed=[] only_in_mine=[]`; **zero** blob
differences across the 19 shared paths between `head` and `squash`; `squash^{tree}` = `66be6d4c83` equals
`merge-tree --write-tree pre head`, so the landed content is the predicted content;
`head_is_ancestor_of_squash=False`, which is what a squash means; `squash_lines=+2273/-57`.

Two defects in the *instrument* are the real finding of this landing, and both came from a red run rather
than from review. The first script computed `FAIL` on a correct landing: it took `git rev-parse SQ^{tree}`
and got a commit oid, and its deltas came back empty, because the local clone had not fetched the squash's
objects — the guard fetched `main` only. Git wrote its complaint to stderr, the script read stdout, and the
verdict was printed anyway. A proof that cannot distinguish "the landing differs" from "git could not answer"
is not a proof, so every read in the second script is checked for a clean exit and a non-empty answer before
it is used, and it refuses on `GIT_READ_FAILED`, `REF_UNRESOLVED` and `EMPTY_DELTA` instead. Two further
defects surfaced while hardening it: `<sha>{commit}` is not peel syntax (only `<sha>^{commit}` is), and
`<rev>:<path>^{blob}` fails because a path revision already resolves to a blob oid.

The second defect was worse because it was silent. The first script's wrong-head control was `HEAD~1`, and
for a merge head that is the first parent — the same file contents — so the control compared equal bytes and
reported zero mismatches whether or not the comparison worked. A vacuous control is how a false PASS gets
filed. The wrong head is an argument now, and the proof refuses to certify unless it actually finds
mismatches — which this landing demonstrated twice over, because the first parent is exactly the commit the
refused control names.

Four re-runs of the same instrument on the same four shas, so the figures above are reproducible rather than
a transcript (the two content controls bite in every one of them: `control_planted_path verdict=FAIL
detected=True` for a path planted into the landed set, `control_dropped_path verdict=FAIL detected=True` for a
shared path dropped from it): wrong head `0616b4add` (the CI round-2 certified head, i.e. the branch before the third sync) →
`checked=19 mismatches=0 detected=False`, verdict `LANDING_PROOF verdict=PASS controls=VACUOUS`, **exit 1** —
the proof refuses to certify on a control that cannot bite, even though the landing itself is sound. Wrong
heads `fe94722f5` → `mismatches=7`, `106a26d0a` → `mismatches=3`, `a6f945d7b` → `mismatches=7`, each with
`controls=ok` and exit 0. `0616b4add` returning zero is not a bug in the control: the sync commit `26e1ba0da`
touched none of this PR's 19 paths, so its own files are byte-identical there, and only a head from before
`13bec659a` (the catalog-pin fix) or `fe94722f5` (the citation re-pin) differs on them.

The next branch — `feat/ai-assistant-risk-writes-2026-12-22`, the risk register's writes — was cut from
`26225e172` rather than from a remembered main, and the remote branch `feat/ai-assistant-cost-read-2026-12-22`
was deleted after the read-back confirmed the squash, so no future leg can silently start on pre-landing
content.


## Delivery record — `risk.create` / `risk.update` (2026-12-22)

**PR:** #2725, `https://github.com/consttruction-pm/consttruction-pm-platform/pull/2725`. The branch is
`feat/ai-assistant-risk-writes-2026-12-22`, cut from `26225e172` — the squash `main` carries after #2707 — so
the slice starts on the tree that already composes `cost.read` rather than on a remembered main. The head this
record ships in moved twice more than the draft expected — `ab6548a5b` for the seven-commit batch, then
`a3a304a0f` for the five that landed while this text was being written — which is why the gate on it is a census
of check runs for one pinned SHA rather than a `gh pr checks --watch` exit code. Two commits carry the work before
the docs: the code commit `171e5445b` (**6** paths,
`1446 insertions(+), 14 deletions(-)`) and the three documentation pages in `1125140c5`, preceded by
`4a60cbdc5`, which files the #2707 landing proof that could only be written after that merge.

- Canonical authority: the register the Risks window already mounts. The two writes join the family inside the
  one existing call — `ai_action_tool_registry.py:710-716` composes four ids under a single
  `if risks is not None:` with no write filter — over `RiskApplicationService`, so no second repository and no
  SQL appears in the assistant layer and an assistant answer cannot disagree with a window edit about a rating.
  The deployed runtime is the same story: `build_risk_dependencies(` is called once at
  `deployment/production_runtime.py:1711`, the bag is handed to the one `build_ai_action_tools(` at `:1913`
  through the `risks=` keyword at `:1948`, and nothing in that path filters by side effect.
- Contract, read off the module rather than asserted from the table: `ai-risk-write.v1`
  (`ai_action_risk_tools.py:1584`), fourteen create fields (`:1589`) of which eight are required (`:1598`) and
  thirteen are patchable (`:1596`), the missing-set computed at `:1712`. An accepted answer is the register's own
  row inside an eleven-key envelope (`:1671-1693`), the row being seventeen fields plus its own
  `contract_version` in `risk_api.py:173-192` — which is why `score` and `exposure_level` arrive already computed
  and are named again by `derived_by_register` as the register's arithmetic. A create adds three envelope keys
  (`fields_written`, `idempotency_key_source`, `revision_after`, at `:1873-1877`), an update five (`:2036-2042`). Refusals are the canonical service's, measured not transcribed:
  a duplicate id is a plain `RiskPersistenceError` filed as `validation` / `RISK_ALREADY_EXISTS` and answered
  **400** by the window through `_risk_reply` (`http/project_lifecycle_routes.py:6775-6786`), a viewer asking
  for a write is `authorization` / `RISK_PERMISSION_DENIED` (403), a blank key is
  `INVALID_RISK_IDEMPOTENCY_KEY`, a reused key on a different body is `RISK_IDEMPOTENCY_KEY_REUSE`, a stale
  revision is a `conflict` with `retryable=True` — the one refusal that asks to be retried — and an illegal
  status move is refused by the register's own `RISK_STATUS_TRANSITIONS` with the allowed set named back. A
  refused write leaves nothing behind because `SQLiteTransactionManager.transaction()` rolls back on the
  exception (`backend_p0/transactions.py:71-73`), which the family's three read-back witnesses drive inside a
  transaction and then read the register empty.
- The defect this slice found was in its own validator, and it is the reason the family's rating test exists:
  `risk.update` called `.strip()` on every patched field, so `{"impact": 4}` — a rating, which the register
  stores as an int — raised `'int' object has no attribute 'strip'`. Ratings are assigned, text is stripped, and
  a non-string outside the rating set is refused as `RISK_UPDATE_TEXT_FIELD_INVALID` (`:1873-1881`), with
  `RISK_UPDATE_RATING_INVALID` ahead of it so a bool cannot read as the int 1.
- Composition, measured on this tree by booting rather than counting a table: connector **57** — its own stderr
  prints `cubi-mcp: 57 capabilities registered` — with the bucket census `form_* 26`, `report.* 7`,
  Table E families **15**, `document.* 3`, `knowledge.* 3`, `audit.read`, `cost.read`, `project.comparison`, and
  its `side_effect` census **nine writes of 57**, six of them `form_*`: `risk.create` and `risk.update` join
  `report.run` as the only writes the connector carries outside the form tools. Each registered write contract
  came off the same snapshot: `project.write`, `side_effect=write`, `approval_mode=human`,
  `revision_required=True`, `service_binding=ai_action_runtime.propose:<id>`, `supported_hosts=('qoder',
  'internal')`. Preview **65** by `runtime.ai_tool_names`, each risk id counted exactly once,
  `requires_human_approval` True on the writes and False on the reads. Production **87** by keyword arithmetic
  over the 85 the cost record carries, labelled as arithmetic because no `P6_TEST_POSTGRES_DSN` exists on this
  host. Per-account discovery also moves on one side only: the grants ride `project.write`
  (`qoder_capability_registration.py:207` and `:189`), which the write bundle carries
  (`application/authorization.py:200`) and the read bundle does not (`:190-196`), so a write-level member
  discovers **54 of 57** and a read-level member **48 of 57** — denominator up, numerator not, which is the
  arithmetic shape of a capability withheld rather than absent, and still arithmetic rather than a discovery run.
- Routing, in ten languages: eleven new functions covering **34** ids of the language module's **486** (it was
  452 before this slice, and the whole file passes: `486 passed in 745.88s`). Persian, German, Spanish, Russian
  and Chinese reach the write far enough to be asked for its eight fields in the user's own language; English,
  Turkish, French and Hindi do not, because `risk` is itself an `analyze` cue so `risk.identify` scores the same
  27 as `risk.create` and the tie is settled by which candidate can run (`resolver.py:812-865`, where the
  runnability rule now sits at `:855-865` behind the supplied-slot step) — the read needs
  nothing and the write needs eight, so the read wins as the single runnable leader. Arabic is the tenth and
  answers neither way: `RISK_CREATE_OUTCOMES["ar"]` is `AMBIGUOUS`, so the engine offers a choice where the other
  four offer a read, and no fields are asked for there either. Nine of the ten update
  sentences say *close*, and no vocabulary in this engine maps *close* to `update`. Both halves are gap 13 of
  `ASSISTANT_TOOL_REGISTRY.md`, and the repair — a parameter-satisfaction rule in the tie-break — is deliberately
  not attempted in this slice because the same tie-break is what the `cost.read`, `schedule.*` and progress
  routing tests lean on. (Measured against that reason in the gap-13 record at the end of this document: the
  parameter-satisfaction step moved one routing outcome out of 486 legs — both English create legs, one sentence —
  and one mutant arm, and `cost.read`, `schedule.*` and progress all kept
  their answers. English reached the write on 2026-12-23.) What the writes do move, they move correctly: "show the risk register" used to resolve
  `schedule.health_summary` outright and now asks between three, and "change the response owner of RK-CRANE"
  grows from two options to three with `/risk.update` among them.
- A vocabulary row was mounted, measured, and removed. `tool_signature` already appends
  `_VERB_OF_REGISTRY_ACTION.get(action, "read")` for every tool (`lexicon.py:941`), the registry actions are
  `create` and `update`, and the +6 subject bonus comes from the tool's own name (`resolver.py:258-264`), so the
  two `TOOL_HINTS` rows changed no status, code, command or payload across the twenty family sentences — proved
  in two separate processes, because the first attempt popped the hints after warming `_SUBJECT_CACHE` and so
  compared a warm cache with itself. `lexicon.py` therefore carries no risk row; `gap 14` records the finding and
  `test_a_hint_row_for_the_writes_would_change_nothing` keeps it alive as a mutant that asserts 52 rows patched
  against 50 restored. This is the inverse of the cost slice, whose hint rows are load-bearing and stay.
- Tests, per leg and never summed, each exit 0 on the tree of `1125140c5` plus this record's documentation-only
  edits: risk family unit **46** in 85.09s, schedule
  family **52** in 100.38s (the leg whose preview pin this slice moved 63 → 65), plugin package **22** in 48.25s,
  MCP composition with capability registration **27** in 65.26s, tool contracts **25** in 36.24s, assistant turn
  with orchestration **25** in 119.45s, the language engine's whole file **486** in 745.88s, and the widened
  merged gate — risk tools, language engine, registry, schedule family and
  `tests/architecture` — **696** in 1123.15s, one process holding all five files at once rather than four sums.
- Negative controls, each restoring its file byte-for-byte with the digest compared after the write-back:
  `approval_off` (the write prepared with `requires_human_approval=False`) turns **4** of the risk unit red;
  `validator_bug` (the int `.strip()` defect restored) **3**; `family_name_dropped` (one id out of
  `RISK_TOOL_NAMES`) **1**; `writes_filtered` (the two writes filtered out of the registry's `extend`) **4**
  across the risk and schedule files, which is the leg that pins the preview catalog at 65. `grant_removed`
  — deleting `"risk.create": "project.write"` — was **vacuous** on its first attempt: `tests/test_qoder_capability_registration.py`
  stayed green at **13** because that file builds synthetic tool definitions and never consults
    The same mutant bites twice more, and the second of the two refutes a claim this record first made.
  Against `tests/architecture/test_ai_action_tool_contracts.py`: **1 failed, 22 passed, 2 errors** with
  `ValueError: CUBI_CAPABILITY_PERMISSION_UNMAPPED:risk.create`, the file green again at **25** once restored.
  Against the family leg itself: **3 failed, 43 passed in 89.87s**, the failures named
  `test_the_connector_qoder_launches_discovers_the_risk_family`,
  `test_the_write_tools_are_mounted_beside_the_reads` and
  `test_the_gateway_registers_the_writes_as_gated_proposals`, the leg green again at **46 passed in 71.88s**
  with the file restored byte-for-byte (`restored=True status_clean=True`). The raise is at
  `qoder_capability_registration.py:251` inside `canonical_permission_for` (226 before this slice moved it four lines), so the lookup is fail-closed rather
  than defaulted. The vacuity was therefore a file-scoping error of mine — I chose the mutant's scope by the
  *name* of the file (`test_qoder_capability_registration.py` converts synthetic tool definitions and never
  imports the map) instead of by where the assertion lives (`tests/test_ai_action_risk_tools.py:236` pins
  `canonical_permission_for(read) == "project.read"`, `:1194` pins the write to `project.write`) — and not a
  harness gap: the leg that boots the connector the assistant actually ships does pin the grant map. What the
  first scope still shows is a real, smaller gap: no leg under the name `test_qoder_capability_registration.py`
  reads `CANONICAL_CAPABILITY_PERMISSIONS` at all, so that file's **13** green tests are not the witness anyone
  would look for, and pointing one at the map is a candidate id for the next unit. The first attempt's green
  line is reported here rather than quietly replaced.
- The merge that landed under this record: `origin/main` took seven commits after `26225e172` (#2706, #2712
  through #2718) while the branch was open, none of them on a path this slice edits — the two
  `git diff --name-only` sets against `26225e172` are disjoint — so `ab6548a5b` merges clean. It still moves
  every `http/project_lifecycle_routes.py` coordinate sixteen lines down, which re-pins `_risk_reply` to
  `:6791-6802` in the registry's prose, in its `#L` fragment and in the module comment at
  `ai_action_risk_tools.py:1868` (1826 before `risk.delete` landed above it). The same commit `0747c8265` corrects a coordinate that was wrong *before*
  the merge rather than moved by it: the schedule paragraph cited `:10958` for `str(context.revision)`, and
  `:10958` is `params = parse_qs(route.query)` on both trees; the two sites that hold the quoted text are the
  assistant-turn context (`:11090` merged, `:11074` on the base) and the `/ai/actions/…/execute` context
  (`:11278`). A shift of that kind is invisible to both instruments — the sweep reads `#L` fragments only, and
  a prose cite that lands on a real line of a real file is not drift — so `:6791`, `:6802`, `:11090` and
  `:11278` were added to the citation instrument's anchor expectations, taking it from 27 to **30**, which is
  what turns a future silent move into a printed mismatch. The seven legs then ran again on the merged tree
  rather than being carried over by argument: risk family unit **46** in 67.56s, schedule family **52** in
  84.18s, plugin package **22** in 37.41s, mcp composition **27** in 44.38s, tool contracts **25** in 29.34s,
  assistant turn with orchestration **25** in 143.43s, and the widened five-file gate **696** in 1261.02s
  (`G2GATE_DONE 2026-12-22T17:25:57Z`, every leg exit 0, the last one behind an 1181s RAM wait). The counts are
  the same as the pre-merge run; the wall times are not, and the run is the record's rather than the argument.
  Main moved a second time while the record was being written -- five more commits (#2719, #2721, #2722, #2723
  and the row-91 e2e witness) -- and `comm -12` over the two `git diff --name-only` sets against the merge base
  `399839f07` prints nothing again (main 30 paths, branch 11), so `a3a304a0f` merges clean too. It moves the
  same module a second time: `_risk_reply` 6791 → **6809** with its 400 fallback now at **6820**, and the two
  revision doors 11090 → **11131** and 11278 → **11319**. It also moves three `production_runtime.py` call
  sites this slice quotes in prose and that the anchor set had never carried -- `build_risk_dependencies(`
  1697 → **1698**, `tools=build_ai_action_tools(` 1884 → **1885**, `risks=ai_risk_dependencies,` 1919 →
  **1920** -- which is the same hole through which `:10958` escaped a whole unit. Nothing is re-pinned by
  arithmetic on the previous shift; every site was read back by content, and the expectation set goes
  27 → 30 → **39** so the next move prints instead of passing. The figures the slice claims do not move on
  this tree, and that was measured rather than assumed: the connector boots **57** with all four risk ids
  present and the same contracts (`risk.create` and `risk.update` as `project.write` / `write` / `human` /
  `revision_required=True` / `ai_action_runtime.propose:<id>` / `('qoder', 'internal')`) and prints
  `SIDEEFFECT {'none': 48, 'write': 9}` with the same three non-form writes, preview is **65** by
  `runtime.ai_tool_names` with each risk id counted exactly once and approval True on the writes and False on
  the reads, and the published sweep still prints `checked 66 drift 0` at `REF=HEAD`. The four legs this
  second merge can affect then ran again on it: plugin package **22** in 58.97s, mcp composition with capability registration **27** in 60.14s, assistant turn with orchestration **25** in 140.88s, and five-file merged gate **696** in 802.04s (`G3GATE_DONE 2026-12-22T18:13:57Z`, all four exit 0, RAM waits 802s). Two more moves landed while this record was being
  finished — `5302fffe8` (#2724, HS-003's witness dispatch) and `f6a66983e` (#2717, CB-62a's Reset All
  Toolbars) — and they are a different class of merge from the first two: 15 paths between them, all QA
  evidence, the matrix page, `apps/web`, one `.mjs` tool and `tests/test_e2e_harness_register_census.py`, with
  nothing under `src/construction_pm` at all and nothing under `tests/architecture`, so it moves no coordinate,
  composes no capability and changes no line any leg of this slice's gate imports. The disjointness is measured
  measured against this branch's own eleven paths (`git diff --name-only origin/main...HEAD`, `comm -12` empty),
  not read off a commit title, and the merge is taken anyway so the landing head has no conflicts rather than a
  remembered base. The residue that no local leg covers is the whole suite, and that is CI's job on the pinned
  head, counted as runs rather than as a watch exit code. The merge is `1707d806b`; its message first named
  `5302fffe8`, because the base had moved once more between the fetch and the merge, and the amended message
  names the second parent that `git rev-parse HEAD^2` actually prints — the class of error a commit message
  makes silently if nobody reads the parent back.
- Docs in the same slice: Table E grows to **29** rows with the two `WIRED_WRITE` lines, its lead sentence and
  the published sweep's row floor move 64 → **66** with it, the two read anchors move 903 → 906 and 1524 → 1527
  because this slice wrote code below them in the same module, gaps 13 and 14 are new, the family section is new,
  and the Derivation and Recorded cells carry 57 and today's ids. `QODER-CONNECTION.md` gap 4 now enumerates the
  **57** with the Table E share at **15** and writes the `side_effect` census, and gap 5 carries the
  54-of-57 / 48-of-57 pair; `INSTALL-AND-VERIFY.md` moves its four live figures 55 → **57** and the preview
  history is restated as three moves (61 → 62 → 63 → **65**) rather than two. Two coordinates in the cost
  record's own paragraph moved under this slice and are re-pinned: `tests/test_ai_action_risk_tools.py:223` →
  `:228` with its subset reads at `:939` and `:1067`, and the schedule catalog assertion `:774` → `:779`
  (`:784` since the expense trio).
  Two instruments back the prose. The published anchor sweep — extracted from the registry page and run verbatim,
  not rewritten — prints `REF=HEAD` → `checked 66 drift 0 [] from working tree []` at exit 0 and
  `REF=origin/main` → `checked 66 drift 4 ['risk.register_read', 'risk.identify', 'risk.create',
  'risk.update'] from working tree []` at exit 1, naming exactly the two rows this slice moved and the two it
  added; moving the `risk.create` row's link fragment to `#L1810` prints `drift 1 ['risk.create']` at exit 1 and
  the file returns byte-for-byte (`5a69522a4369`). That control had a vacuous first version: it moved the row's
  *visible* coordinate and left the `#L` fragment alone, and printed `drift 0` — the instrument reads the
  fragment, which is the defect class the cost record names in prose links. The second instrument is new to this
  slice: a sweep of every `file.py:NNN` citation in these three documents — **311** of them, all resolved
  after one alias for the bare `authorization.py` that otherwise matches two tracked files. The count is
  post-append, because these three documents are inside the instrument's own scope; the same sweep over the
  tree before this record read **286**. It reports the five blank-line hits as what they are (three occurrences
  of one historical moved-*from* coordinate and two of another, each verified against its moved-*to* line:
  `ai_action_data_date_tools.py:275` → `:289`, `cost_api.py:519` → `:521`), plus **39** anchor expectations
  that assert the cited line actually holds the text the prose claims (`lexicon.py:941`,
  `qoder_capability_registration.py:207`, `resolver.py:855`, `risk_api.py:173` and the rest), printing
  `anchors 27 mismatch 0`. Its own negative control shifts every read one line early and turns 5 hits into **42**,
  so the zero is a comparison rather than a silent pass. Both instruments ran again after the merge with the four
  routes coordinates added to the expectation set (**27 → 30 → 39**), and both still print a zero they earned:
  the citation sweep at `checked 311 bad 5; anchors 39 mismatch 0` with the shift control at **42**, the
  published sweep at `checked 66 drift 0` for `REF=HEAD` against `drift 4` naming the four risk ids for
  `REF=origin/main`. The blank hits stay the same two coordinates across all three base moves — three printed
  before this record quoted them again, five after — which is the point of filing them as historical
  moved-*from* coordinates rather than silently re-pointing them.
- Status: `WIRED_WRITE`, not `LIVE_VERIFIED`, on the standing grounds rather than a new excuse — no Postgres DSN
  on this host, so the deployed runtime is composed and counted and not booted, and no risk write has been
  prepared by an assistant and clicked through a real Qoder session against a named deployment (gap 2's
  threshold, gap 6's split, gap 7's evidence rule). Four things were open on that tree, the first two the
  owner's because they are writes — three of the four are closed by the records that follow, and the fourth is
  engine work: (1) `risk.delete` stays unmounted, so an assistant can register and correct a risk but
  cannot retire one, and `decision.*` is the next unit on this line, subject to the survey below — both closed
  the same day by the records below, `risk.delete` by #2738 and the pair by #2746; (2) the expense writes stay
  unmounted for the same reason the cost record names, closed by the expense-write record at the end of this
  file; (3)
  gap 13's tie-break is engine work
  with a cross-family cost. Closed here rather than carried as a finding is the v26 Help trace this slice's draft
  filed as unresolvable, and it was never one: the corpus
  is committed in this clone (`docs/reference/help/`, six documents with `pages.txt`, `outline.json` and the
  PDFs), and the two numbers came from two documents. `docs/qa/CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md:679-680`
  cites *Deleting a risk* and *Modifying a risk* at `p.315` in **engineering-v26** (`P6 Professional Help`, 815
  physical pages, whose bookmark outline puts both at 315 and whose `pages.txt:17231` and `:17237` carry the two
  procedures inside the block the printed footer `Page 53 of 61` closes — and the two numberings are a constant
  offset apart, not a contradiction: engineering-v26's bookmarks sit 262 pages above its chapter footers
  (`Creating Risks` outline 312 / footer `Page 50 of 61`, `Responding`, `Deleting` and `Modifying` all 315 /
  footer 53), user-guide-v26's 141 (`Creating Risks` 189 / footer `Page 48 of 54`, `Responding to a risk` 191 /
  footer `Page 50 of 54`), which is the check that turns "315 next to a footer reading 53" from a discrepancy
  into an arithmetic identity. Both traces are correct as written; what is missing is the
  document name in the tool's own answer. That gap is closed by the unit this record's date turns into:
  `help_basis` is now `topics` + `fields` + `cubi_extension` (`ai_action_risk_tools.py:1761-1765`), built from
  `RISK_HELP_TOPICS` (`:1613`) and `RISK_HELP_FIELD_AUDIT` (`:1657`) in the shape `comparisons_api.HELP_BASIS`
  and `leveling_log_api` already use — document code, chapter, Help title, outline page index, printed footer —
  and each of the seven cites is re-derived from the archive by `tests/test_risk_help_basis_v26.py`. Two
  corrections came out of re-reading rather than renaming: the comment's claim that Help v26 has no *Modifying
  a risk* topic was true of the companion guide and false of G57535-02, whose printed p.53 carries
  *Responding*, *Deleting* and *Modifying* on one page; and `RISK_HELP_UNDOCUMENTED` (`:1684`, derived from the
  audit) is now `("title", "impact")` instead of four names, because the Creating Risks procedure asks for
  `In the Category field` and `In the Probability list` by name — the witness leg is a biconditional on those
  two input labels, so a verdict flipped to flatter the tuple fails. This bears on item (1): the engineering
  guide documents the delete procedure at printed p.53, so `risk.delete` has Help backing.
- Same night, the `help_basis` row of the estimate below closed as its own unit (`988db210c`, branch
  `feat/ai-assistant-risk-help-basis-2026-12-22`). It shipped more than the naming it was scoped to, because
  re-reading the corpus is what the naming required: the envelope now answers with `topics`, `fields` and
  `cubi_extension` (`ai_action_risk_tools.py:1761-1765`) whose seven cites and four verdicts are re-derived
  from `docs/reference/help/` by `tests/test_risk_help_basis_v26.py` (7 passed, 8.72s), and
  `RISK_HELP_UNDOCUMENTED` went from four field names to two after the Creating Risks procedure turned out to
  name Category and Probability as inputs. Gates on this tree: 47 passed `tests/test_ai_action_risk_tools.py`
  (46.49s), 486 passed `tests/test_intelligence_language_engine.py` (588.91s), 104 passed
  `tests/architecture` (146.68s); the citation sweep reads `checked 311 bad 5; anchors 44 mismatch 0` with its
  `CUBI_CITE_SHIFT=1` control at `bad 42`, and eleven registry plus three roadmap coordinates were re-pinned
  +79 for the lines this unit inserted. Three mutants (`verdict_flipped`, `footer_borrowed`, `corpus_swapped`)
  each bit, file restored byte-for-byte at digest `695071b18dd02252`.
  What the estimate below now reads, with this row spent and the `decision.*` survey resolved as a parked
  finding rather than a 1.0-day unit: **≈3.9** working days -- decision plane ≈2.0 if the owner names the
  canonical one, gap 13 tie-break ≈0.75, expense writes ≈0.5, `risk.delete` ≈0.25, one live Qoder session
  ≈0.25. The register-side work the parked unit needed is not lost: it sits on
  `feat/ai-assistant-decision-register-2026-12-22` (`998aa6223`, pushed, deliberately unopened) with the
  SQLite sibling, its eleven witnesses and a two-mutant dialect-split control.
- Remaining for this line: **≈2.9** working days against the 5.0 the line carried when `cost.read` landed.
  `decision.*` ~1.0 — raised from 0.75 by a survey run before this record was written: the canonical surface
  exists (`portfolio_decision_api.py`, 67 lines, `portfolio_decision_application.py`, 167, and
  `portfolio_decision_query.py`, 121, all on `portfolio-decision.v1`) but no `PortfolioDecision*` name appears
  anywhere in `deployment/` or `http/` on `origin/main`, so the unit opens with a composition seam the product
  does not have. That is precedent, not a block: `build_risk_dependencies` entered `production_runtime.py` on
  this line's own #2491, which is why the risk slice could mount inside an existing call. The survey was
  sharpened on the merged tree: nothing under `src/` constructs a `PortfolioDecisionAPI(` at all — the only
  production-side name is `enterprise_dashboard_application.py:816`, which builds a
  `PortfolioDecisionReadRequest` against an object it is handed — and the only store is
  `PostgresPortfolioDecisionStore` (`portfolio_decision_persistence.py:34`, 218 lines), with no SQLite sibling,
  so this unit's write witness needs the DSN the risk unit only missed for its deployed runtime. The unit's
  writes are also a class higher than the risk writes — `Permission.PROJECT_ADMIN`
  (`portfolio_decision_application.py:39`, `:73`, `:146`) rather than `project.write` — which moves the discovery
  arithmetic again. Gap 13's parameter-satisfaction tie-break ~0.75, cross-family because `cost.read`,
  `schedule.*` and the progress routing tests all lean on the tie-break it replaces. `risk.delete` ~0.25 and the
  expense writes ~0.5, each gated on a yes because they are writes. One live Qoder session that moves `risk.*`
  from `WIRED_WRITE` to `LIVE_VERIFIED` ~0.25, owner-side, since gap 2's threshold is a clicked approval against
  a named deployment. The `help_basis` corpus-naming line ~0.1. `project.read` stays BLOCKED on the standing
  reason — no canonical read service for it.

## Delivery record — `risk.delete` (2026-12-23)

- Owner authority, stated before the code: the 2026-12-22 ruling approves `risk.delete` "according to Help
  p.53" and says not to wait for a further GO. That page is real and it is the page the previous record
  corrected the family to: engineering G57535-02 outline index 315, footer "Page 53 of 61", chapter *Adding
  and Assigning Risks (P6 Professional Only)*, which prints *Deleting*, *Modifying* and *Responding* on one
  sheet. The delete procedure is three steps — "Choose Project, Risks." / "Select the risk you want to
  delete, then choose Edit, Delete." / "Click Yes." — and the last of them is the confirmation the tool's
  own description quotes as the human gate. The mount is therefore thin over what the register already
  does: `RiskAPI.delete_risk` answers `{"contract_version", "deleted": True}` and nothing else
  ([ai_action_risk_tools.py:2195](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L2195) calls it), and the fifth id arrives from
  the one `build_risk_tools` call the two reads already come from
  (`ai_action_tool_registry.py:710-716`), so no composition seam was invented for it.
- No new authority was claimed. `delete_risk` enters the service's authorization through the same
  `_authorize_write` as the other two writes (risk_application.py:138 → `Permission.PROJECT_WRITE` at
  :172), and the Risks window already serves DELETE on the same privilege line the register names
  `project.add_edit_delete_risks` ([privilege_gates.py:492](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/privilege_gates.py#L492)) — the mount rides a
  route the product serves, which is the difference between this slice and the decision plane below.
- The trap this unit found is in the register, not the assistant, and it is the reason the audit proof
  reads the store. `RiskApplicationService.risk_history` asks for the row before it asks for the trail
  (risk_application.py:84), so after a hard delete the API's own history route answers `RISK_NOT_FOUND`
  even though `delete_risk` journalled the `deleted` event first (risk_persistence.py:458-466) and those
  events survive in `project_risk_audit`. Five legs failed on that until it was read rather than assumed.
  The fix cites the entitlement it uses: `_checked_write_scope` already demanded the write grant for this
  scope, which is a class above the `PROJECT_READ` that route asks (risk_application.py:83).
- The envelope split is derived, not duplicated. `_write_envelope` gained a keyword-only `field_audit`
  ([ai_action_risk_tools.py:1787-1814](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L1787)), so the create and update answers
  still publish `cubi_extension: ["title", "impact"]` while the delete answer publishes
  `["expected_revision", "reason"]` — both `extension`, read off the three printed steps by the
  biconditional in `test_the_delete_verdicts_are_read_off_the_printed_procedure`, and the delete's
  `read_back.revision` is the audit event's revision because the row it describes has none
  ([ai_action_risk_tools.py:2244-2252](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L2244)).
- Gates on the merged tree (`60ddce5fd`, which is `origin/main` at `99b444993` plus this slice): **63**
  passed over `tests/test_ai_action_risk_tools.py` and `tests/test_risk_help_basis_v26.py` (49.71s), 486
  passed `tests/test_intelligence_language_engine.py` (521.08s), **52** passed
  `tests/test_ai_action_schedule_tools.py` (36.70s), 104 passed `tests/architecture` (203.88s). The family's
  own census leg is the fifth id: `sorted(risk_tools)` names all five and the registry grows by five over
  the live set.
- Numbers, each measured rather than derived from the last record: the connector boots **58**
  (`cubi-mcp: 58 capabilities registered`, all five risk ids present exactly once) and its `side_effect`
  census reads 48 none / 9 write / **1 destructive** — the surface gained a class, not a write, because
  `delete → destructive` is the Gateway's own map (`qoder_capability_registration.py:32-40`). Preview
  **66** then, counted by the census leg that sits at `tests/test_ai_action_schedule_tools.py:784` from
  this tree on, where it reads `== 71` after the expense trio. Production **88**, arithmetic across
  gap 6's one builder call, still no `P6_TEST_POSTGRES_DSN` on this host. Discovery, replayed against
  `_LEVEL_PERMISSIONS`: 55 of 58 write-level, 48 of 58 read-level.
- Three mutants, each restored byte-for-byte (`da1346901352bcf2` after the third): publishing the create
  audit on the delete answer, dropping the after-write read that refuses a row which outlived its own
  deletion, and calling `reason` documented against the steps that contradict it. Every one turned its
  named leg red. Anchor sweep on the landing head prints `checked 67 drift 0 [] from working tree []` and
  against `origin/main` `checked 67 drift 3 ['risk.create', 'risk.update', 'risk.delete']`; the floor is
  `len(rows)<67`; bending the delete row's coordinate and fragment together prints `drift 1
  ['risk.delete']` and the document returns to `6641428485ad4ac1`. Citation sweep: `checked 337 bad 5`,
  five being the blank-line citations the previous record already carried, with `CUBI_CITE_SHIFT=1` at
  `bad 44` — so the instrument can see a wrong coordinate. Two prose coordinates moved and are re-pinned:
  `qoder_capability_registration.py` 226 → 230 and `ai_action_risk_tools.py` 1826 → 1868.
- Owner rulings taken 2026-12-22, recorded here because they decide what the next unit is made of. (1) The
  canonical decision plane is the surface the current composition actually serves: the workbench's
  `enterprise_approval_decisions` rows, written by `EnterpriseWorkbenchStore.record_decision`
  (`enterprise_workbench_http.py:570`) and read back by `.decisions` (`:659`) — guards that already live in
  the store: `EXPECTED_REVISION_REQUIRED` (`:582`), the three-verb `DECISION_INVALID` set (`:584`),
  `DUPLICATE_DECISION` on any replay (`:601`) and `STALE_REVISION` (`:603`). What the store does **not**
  require is a reason: its field is an optional `comment` (`:608`), so a tool that demands a reason owns that
  requirement as a CUBI-side extension and must say so, exactly as the delete envelope above owns `reason`
  against the printed *Click Yes*. The route that serves it is `EnterpriseWorkbenchHttpMiddleware`
  (`:906-919`), and the preview app's approvals page calls that route
  (`apps/web/src/enterprise/api.ts:294-301`). `portfolio_decision_*` is **not** canonical and is logged as a
  gap, not a gate: nothing under `src/` constructs a `PortfolioDecisionAPI(`. What the plane lacks is
  **composition, not schema** — the four relations already arrive in a deployed database at
  `MigrationStep(15, "reference-enterprise")`, whose run (`deployment/migrations.py:1371`) calls
  `initialize_reference_enterprise_schema`, and that calls `PostgresEnterpriseWorkbenchStore(connection).initialize()`
  (`importing/reference_postgres.py:295`); `MigrationStep(16)` then revokes the client roles off
  `ALL TABLES IN SCHEMA public` (`migrations.py:1401`), which covers them without a per-table list. The ledger
  tail therefore stays `69 admin-earned-value-defaults`, `len(PRODUCTION_STEPS)` stays 69, and the 26 files
  that name `PRODUCTION_STEPS[-1]`/`len(PRODUCTION_STEPS)` plus the 18 that name the tail literally stay
  unpinned — the unit is a production store built over the request-scoped proxy (safe to build there:
  `__init__` only holds the connection at `enterprise_workbench_http.py:173-174` and the Postgres subclass
  sets `_commit_enabled = False` at `:712`, so no DDL and no commit happen at construction) beside the risk
  dependency, plus the tools. The one thing the plane does **not** supply is a service-level authority call:
  the write gate lives in the middleware (`_require_write` at `:997`, and `approvals` is absent from
  `_ADMIN_KINDS` at `:82`, so `ENTERPRISE_WRITE_ROLES` suffices), not inside `record_decision`, so the tool
  carries its own `_checked_write_scope` (`ai_action_risk_tools.py:1726`, called at six sites) and cites the
  middleware line as the served privilege — the reads in this surface take the lighter `_checked_scope`
  (`ai_action_cost_tools.py:152`), which is the difference the register's `side_effect` column already prints — an authority chain one step thinner than `risk.delete`'s, which the record
  above it does hold end-to-end.
  (2) The absent EPPM corpus does not gate the `decision.*` vocabulary: authority stays the six archived corpora, and EPPM is
  recorded as a gap/freeze. (3) Expense writes proceed only where Help covers the write path **and** a
  served seam exists. Both halves are now measured, so the ruling resolves to *proceed* rather than to a gap.
  Help: 96 expense hits in the engineering guide, 28 in the user guide, 6 in administration, 2 in reporting.
  Seam: `CostApplicationService.create_expense` (`cost_application.py:395`), `update_expense` (`:414`) and
  `delete_expense` (`:432`) each call `_authorize_write` (`:405`, `:423`, `:444`), which asks
  `Permission.PROJECT_WRITE` (`:478`) — the class the risk writes already ride; the API methods sit at
  `cost_api.py:336`, `:360` and `:382`; `CostAPI` is built in **both** runtimes
  (`production_runtime.py:1173`, `preview/runtime.py:2541`) and handed to the registry as `cost_api=`
  (`production_runtime.py:1868`); the route is served under its own privilege line
  `project.add_edit_delete_expenses` (`privilege_gates.py:401-406`); and the migration ledger already owns the
  family at `migrations.py:814`, which is why this unit carries no `MigrationStep` and no tail re-pin — the
  opposite of the decision plane above it.
- Remaining for this line: **≈3.0** working days, and the figure is the four parts added
  (1.5 + 0.75 + 0.5 + 0.25) rather than a carried estimate: decision plane ≈1.5 on the workbench basis —
  ≈0.5 less than the ≈2.0 this record first printed, because the schema half of that figure was the
  `MigrationStep(70)` and the 44-file tail re-pin, and ruling (1) above shows the relations already deploy at
  step 15; gap 13's tie-break ≈0.75; expense writes ≈0.5, unconditional now that the seam above is measured;
  one live Qoder session ≈0.25 to move `risk.*` from WIRED_WRITE to LIVE_VERIFIED. `risk.delete` is spent.

## Delivery record — `decision.read` / `decision.record` (2026-12-23)

- Code first, then the docs: **`fbd54886a`** then **`abe5376b0`**, eight files +1842/−2 over `365e72130`,
  landed as PR **#2746** squash **`e024a7a22`** onto `e8dc24ea8` at 01:04 UTC. Those three branch shas are
  not ancestors of main (a squash does not carry them), so the reachable citation is the squash, and the
  landing proof reads it as the tree it should be: 12 paths, `blob_mismatch=0`,
  `tree_equal squash=7c357930c7 merge_tree_pred=7c357930c7`, `head_is_ancestor_of_squash=False` as a squash
  requires, and both controls firing — the planted path verdict `FAIL detected=True`, a wrong head at
  `wrong_head_mismatch=4`. The new module
  `ai_action_decision_tools.py` (534 lines, digest `bf5a21f72ce05167`), its suite
  `tests/test_ai_action_decision_tools.py` (1237 lines, digest `8136c98e318ecd7e`), the four compositions
  the family must appear in (`mcp_server_cli.py`, `ai_action_tool_registry.py`,
  `deployment/production_runtime.py`, `preview/runtime.py`), the Gateway permission map
  (`qoder_capability_registration.py`) and the one count leg that pins the preview census
  (`tests/test_ai_action_schedule_tools.py`, +5/−2). No `MigrationStep`, no schema change, no tail re-pin:
  ruling (1) above put the four relations at `MigrationStep(15, "reference-enterprise")` already, so
  `len(PRODUCTION_STEPS)` stays **69** and the 44 files that name the tail stay untouched.
- The tools are thin over the served store and explicit about the one thing they add. The read answers what
  `EnterpriseWorkbenchStore.decisions` (`enterprise_workbench_http.py:659-665`) returns; the write posts
  through `record_decision` (`:570`) so the store keeps every authority it already owns:
  `EXPECTED_REVISION_REQUIRED` (`:582`), the three-verb set (`:584`), `DUPLICATE_DECISION` on any replay
  (`:598-601`), `STALE_REVISION` on the revision compare (`:602-603`), the idempotency INSERT (`:613`) and
  the compare-and-swap that moves the approval (`:625-626`). What the CUBI side adds — a non-empty `reason`
  where the store has an optional `comment`, a project scope the row's key
  `(tenant_id, approval_id, decision_id)` cannot express, and the gateway check that lives in the
  middleware rather than the store — is published as `DECISION_RECORD_FIELD_AUDIT`
  (`ai_action_decision_tools.py:75`) so an extension never reads as a verdict, exactly as the delete
  envelope above owns `reason` against the printed *Click Yes*.
- Two authority axes, measured apart because they are two maps. The register's `required_permission` is
  what the tools enforce (`_checked_roles` at `:166`, `_checked_write_scope` at `:183`); the Gateway's
  discovery-level map `_LEVEL_PERMISSIONS` (`application/authorization.py:189-205`) is what a client sees,
  and the pair enters it at the class the risk family sits at. Replaying the 60 contracts against that map
  reads **57 of 60** at write level and **49 of 60** at read level: `decision.read` appears at both,
  `decision.record` at write only, and a leg asserts the read narrows through the session's scope —
  unscoped it refuses (`ai_action_decision_tools.py:292`, `:303`).
- Two findings worth their price, both from reading rather than assuming. `select_approval` returns its
  decisions `ORDER BY occurred_at DESC`, so a join that re-sorted ascending would silently reverse the
  trail; the read preserves store order and a leg names the newest-first expectation
  (`tests/test_ai_action_decision_tools.py:700`). And the connector needs its own decision bag
  (`mcp_server_cli.py:319-323`, handed to the tools at `:412` in a call that grew from 14 keywords to
  **15** at `:323-358`) because the connector's SQLite approvals are a different table from the deployed
  workbench's rows — a fourth mount, not a detail. (The expense trio below hands a fifth bag to that same
  call, which is why its keyword count reads 16 and its span `:323-358` here.)
- Gates, one process per suite, exit codes and counts read off the printed logs: the family's own suite
  **34** legs / 24.71 s on the committed tree; `tests/test_intelligence_language_engine.py` 486 / 490.46 s;
  `tests/test_ai_action_risk_tools.py` 55 / 47.11 s — the family alone, which is the **63** in the record
  above less `test_risk_help_basis_v26.py`'s eight legs, the figure this slice's first draft carried wrong;
  `tests/test_ai_action_schedule_tools.py` 52 legs / 38.22 s, green only after its census leg was raised to
  `== 68` (`:782` there, `:784` here — the one coordinate whose referent this slice rewrote rather than
  moved, and which the expense trio rewrote again to `== 71`);
  `tests/test_ai_action_tool_registry.py` 8 / 11.11 s; `tests/test_qoder_capability_registration.py`
  13 / 5.58 s; `tests/test_qoder_plugin_package.py` 22 / 13.86 s; `tests/architecture` 104 / 170.61 s.
- Numbers, each re-measured here rather than carried, and each superseded by the expense record below:
  the connector boots **60**
  (`cubi-mcp: 60 capabilities registered`, both ids present exactly once) with a `side_effect` census of
  **49 none / 10 write / 1 destructive** — the pair added two reads-writes and no new class, unlike the
  slice above it; preview **68**, counted by that census leg; production **90** by gap 6's
  one-builder-call arithmetic (`tools=build_ai_action_tools(` opens at `:1913` here against `:1888` on the
  base blob, `store=ai_action_store,` at `:1910`, the family keywords at `:1948-1949`) — still no
  `P6_TEST_POSTGRES_DSN` on this host, so that number stays labelled as derived.
- Vocabulary measured, not assumed: six arms × thirteen sentences × six languages moved no row of the
  published table — `TOOL_HINTS` prints **50** rows before and after, and each probe arm adds exactly the
  hint rows it plants. The finding is an asymmetry: the natural approve/reject sentences route to
  `report.run` with `MISSING_PARAMETERS` (Arabic: `NO_MATCH`), never to the pair, while the Persian read
  phrasing narrows to exactly `{decision.read, decision.record}`. Gap 17 records that against the six
  archived corpora, which remain the authority; EPPM stays a freeze, not a gate, per ruling (2).
- Six mutants, each restored byte-for-byte (`restored digest bf5a21f72ce05167 (match=True)` after all six),
  five of them turning a named leg red — dropping the read-back comparison, the write-scoping site, the
  connector's `decisions=` keyword, the preview mount, the Gateway line. The sixth printed **0** red, and
  that is the record rather than a gap in the harness: removing either one of the two read-scoping sites
  (`:292`, `:303`) leaves the family green, because the read narrows twice and no leg distinguishes the
  two. The ledger's mutant paragraph says so instead of counting six kills.
- Sweeps, all run after the code commit: the anchor instrument, floor raised to `len(rows)<69`, prints
  `checked 69 drift 0 [] from working tree []` at `REF=HEAD`, and against `origin/main` `checked 69 drift 0
  [] from working tree ['ai_action_decision_tools.py']` — the documented landing-blob fallback, since no
  ref carries the module this branch added. Bending `decision.read`'s row anchor to `#L324` in place, the
  published command unchanged at `REF=origin/main`, prints `checked 69 drift 1 ['decision.read'] from
  working tree ['ai_action_decision_tools.py']` at exit 1, and the document comes back byte-for-byte at the
  digest it carried when that control ran (`8acad500e1d60300`, which the edits after it in the same commit
  naturally move). The
  citation instrument over the four delivery documents prints `checked 377 bad 5` — the five being the
  blank-line citations the earlier records already carried — with the `CUBI_CITE_SHIFT=1` control at
  `bad 58`, and 54 slice-specific text expectations with `mismatch 0`. **32** prose coordinates moved under
  this slice's insertions (71 rewrite sites across the four documents), re-pinned by three-line context
  match against the base blob rather than by hunk arithmetic: 38 of 38 doc-scoped pairs on the first pass,
  8 of 8 on the second, the list in the registry's Line-anchors cell.
- Gaps written rather than closed: **15** — the decision plane carries no service-level authority call, so
  the tool's `_checked_write_scope` stands in for the middleware's `_require_write`
  (`enterprise_workbench_http.py:997`, `approvals` absent from `_ADMIN_KINDS` at `:82`) and the chain is one
  step thinner than `risk.delete`'s; **16** — `portfolio_decision_*` stays non-canonical with no server-side
  composition; **17** — the approve/reject routing above. Both the table and the ledger now say
  `WIRED_READ` / `WIRED_WRITE`: no live deployment was touched, so nothing here is `LIVE_VERIFIED`.
- Remaining for this line: **≈1.5** working days, the 3.0 above less this unit's 1.5: gap 13's tie-break
  ≈0.75, expense writes ≈0.5 (unconditional, ruling (3)'s seam measured), and one live Qoder session ≈0.25
  to move `risk.*` from `WIRED_WRITE` to `LIVE_VERIFIED`. The decision pair is spent.

## Delivery record — the gap-13 supplied-slot tie-break (2026-12-23)

- Landed as PR #2750, squash `258e2c504` on `main` (the branch
  `feat/ai-assistant-gap13-tiebreak-2026-12-23` was deleted by the merge, so the squash is the handle),
  one module and one test file:
  `src/construction_pm/intelligence/language/resolver.py` (+37/−10) and
  `tests/test_intelligence_language_engine.py` (+135/−28). No vocabulary row, no lexicon edit, no
  registry table: the unit is the tie-break step inside `resolve_request` and the legs that hold it.
  Files touched:
  `AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md`, `PRODUCTION_VERCEL.md`, `ASSISTANT_TOOL_REGISTRY.md`,
  `resolver.py`, `test_intelligence_language_engine.py`.
- The step, in one line: when the intent scores leave two or more commands inside
  `AMBIGUITY_MARGIN` (`resolver.py:46`, `AMBIGUITY_MARGIN: Final[int] = 2`) and none of them is a
  clear winner, the candidate whose **own required slots the sentence fills** is the command the
  engine asks about — but only when that maximum is exact, unique, and the candidate still has gaps
  (`resolver.py:840-853`). A tie may be answered with a question, never with a run; the runnability
  rule that was the only tie-break before still stands underneath it (`resolver.py:855-865`).
- Measured on the 20 risk sentences (22 live ids + 5 risk = 27, the fixture the family's legs use):
  exactly one of twenty flips, `CREATE en` from `resolved risk.identify` to
  `clarification MISSING_PARAMETERS` naming `risk.create`, and the update half is unchanged, English
  included (`update risk RK-CRANE impact to 4` stays `AMBIGUOUS` between `/risk.identify` and
  `/risk.update`).
- Why the gaps-only limit is in the rule and not a nicety. The unit first shipped the step with a
  different guard — ask the candidate's own `validate_payload` whether it accepts what the sentence
  handed it — which produced the same suite figures (`3 failed, 483 passed in 654.60s`) and the same
  census, and was still unsafe: "update risk RK-CRANE impact to 4 revision 2" ties `/risk.update`
  with `/risk.identify`, fills both of the write's slots with the two numbers **transposed**, and the
  validator accepts it, because all it can see is that a patch exists. Printed from the mutant with
  the limit lifted, `/risk.update` resolved with:
  `{'risk_id': 'RK-CRANE', 'expected_revision': 4, 'impact': 2}`
  Under the shipped rule the same sentence answers `AMBIGUOUS`, and so does the one the first guard
  was written for.
- Blast radius, read with the tests untouched so the number means what it says:
  **3 failed, 483 passed of 486 in 477.95s**. Two of the three legs are this gap closing
  (`test_the_create_write_is_the_command_the_register_asks_for[en]`,
  `test_an_english_shaped_create_sentence_answers_the_analyze_read[en]`); the third is one arm of a
  schedule-difference mutant, where fa and ar used to answer `schedule.health_summary` with the
  concept unpublished and now ask `evm.summary` for `currency` and `data_date` — same mutant, same
  nine red ids, a question where a silently wrong command used to be. The published grid and the
  hint-row arm are byte-for-byte the same ten rows before and after, so nothing that answers cleanly
  today answers differently. `cost.read`, `schedule.*`, the progress routing, the Turkish accusative
  and the decision lexicon legs all kept their answers, which is the reason gap 13 could be attempted
  where the risk slice declined it.
- Tests: the create table now reads six languages to the write, three to the analyze read, Arabic
  asking (`RISK_CREATE_OUTCOMES`); the witness leg is retargeted to the three that still lose the tie
  and renamed `test_a_create_sentence_that_names_no_id_still_answers_the_analyze_read`; three legs
  added — `test_the_id_the_sentence_names_is_the_command_it_is_asked_about` (the outcome, and that
  `command is None`), `test_it_is_the_slot_rule_that_moves_english_and_not_the_wording` (the replaced
  rule run over the same sentence: `runnable` still holds exactly `risk.identify`, `filled` is
  `{"risk.create": 1, "risk.identify": 0}`), and
  `test_a_tie_the_slots_cannot_settle_is_never_answered_with_a_mutation` (three sentences, the options
  pinned in score order, plus the shared-maximum case where three updates each fill one slot with the
  same token and the rule says nothing). The file goes from 486 legs to 488: three added, and the
  retargeted witness leg dropping from four languages to three. Whole file: **488 passed in 598.88s**.
- Instruments: the citation sweep over the four delivery documents carries 68 slice-specific
  text expectations, 14 of them on `resolver.py` lines, and prints
  `checked 382 bad 5; anchors 68 mismatch 0` — read with this record in the document, the 5 being the
  same historical blank-line citations the two records above carried — with the `CUBI_CITE_SHIFT=1`
  control at `bad 57`. The anchor sweep over Tables D/E prints `checked 69 drift 0`,
  empty on both sides: no Table row moved under this unit, so the floor stays at 69. Each suite
  that routes through `resolve_request`, or through a document this unit re-pins, ran on this tree
  one at a time (legs in seconds):
  `test_ai_action_schedule_tools` 52 in 72.96s; `test_ai_action_decision_tools` 34 in 67.54s;
  `test_ai_action_risk_tools` 55 in 64.32s; `test_ai_action_activity_read_tools` 59 in 18.03s;
  `test_intelligence_footprint_offline` 20 in 104.06s; `test_intelligence_authorization_bypass`
  53 in 154.98s; `test_ai_assistant_orchestration` 18 in 12.15s;
  `test_preview_ai_assistant_turn` 7 in 126.78s; `test_ai_action_tool_registry` 8 in 20.66s;
  `architecture` 104 in 207.90s.
- Landing, read on the merged tree: `e166b8023..258e2c504` names exactly these five files and the
  squash tree equals `git merge-tree` for that pair, so the merge is the union of the two branches.
  Four of the five landed blobs are byte-identical to the certified head; the fifth is
  `PRODUCTION_VERCEL.md`, which differs only by the 228 lines PR #2744 appended to that file's end
  between this branch's rebase and its merge — below every line number the file cites about itself, so
  no self-reference moved, and this record's own re-pin sits at line 10132 on `main`. The three
  `Vercel – *` `StatusContext` rows were red on #2746 and are red here, and report apart rather than
  gate.
- Remaining for this line: **≈0.75** working days — expense writes ≈0.5 (unconditional now that the
  decision seam is measured) and one live Qoder session ≈0.25 to move `risk.*` from `WIRED_WRITE` to
  `LIVE_VERIFIED`. Gap 13's create half is spent; its Turkish/French/Hindi half and the *close* verb
  stay open in `ACTION_TERMS`, and gap 16 is untouched by this unit.

## Delivery record — `expense.create` / `expense.update` / `expense.delete` (2026-12-23)

- Code first, then these documents: **`8cb870a6c`** over **`ecc252fb1`**, ten files +2415/−4. The module
  `ai_action_expense_tools.py` (1119 lines, digest `6873a073da1fe613`), its suite
  `tests/test_ai_action_expense_tools.py` (841 lines, digest `30c03afb9838daf2`) and
  `tests/test_expense_help_basis_v26.py` (377 lines), plus the four compositions
  (`ai_action_tool_registry.py`, `mcp_server_cli.py`, `deployment/production_runtime.py`,
  `preview/runtime.py`) and the Gateway permission map. This record names the branch shas and leaves its
  own squash to the next unit's record, which is how gap 13 got the sha above.
- Ruling (3) resolved to *proceed*, both halves measured before the write: Help covers the path (96 expense
  hits in the engineering guide, 28 in the user guide) and the seam is the served one — every route the
  Expenses tab posts to reaches `CostApplicationService._authorize_write`
  (`cost_application.py:469`, asking `Permission.PROJECT_WRITE` at `:478`), and the tool's own
  `_checked_write_scope` (`ai_action_expense_tools.py:485`, the same permission at `:500`) asks that class
  before a proposal is prepared, so the grant in `qoder_capability_registration.py:114-116` cannot authorize
  a call the surface would refuse. The privilege line the p6 routes carry is
  `project.add_edit_delete_expenses` (`privilege_gates.py:402-404`).
- Contracts read off the built registry rather than written here: create and update are `write`, delete is
  `destructive` — the Gateway's own `_SIDE_EFFECT_MAP` from each tool's registry verb, not a declaration in
  this document — all three `project.write`, `approval_mode=human`, `revision_required=True`, idempotent,
  `resource_domain="expense"`, `additionalProperties: False`, money as the string
  `^\d+\.\d{2}$`, descriptions 428/335/406 characters, and `derived_by_register: ["at_completion_amount"]`
  so an assistant amount is the register's own arithmetic.
- The four doors are each proven by execution, not by this prose: `build_ai_action_tools` publishes exactly
  these three ids when `expenses=` is passed and none of them when it is not
  (`ai_action_tool_registry.py:849`); `register_tools_as_capabilities` turns each into the gated proposal
  contract above; the connector Qoder launches prints `cubi-mcp: 63 capabilities registered` with all three
  present once, mounting over the `CostAPI` it already composes (`mcp_server_cli.py:441`, the read at
  `:356`); the preview composition answers **71** names including the trio (`preview/runtime.py:2949`);
  production is **93** by gap 6's one-builder-call arithmetic (`deployment/production_runtime.py:1980`),
  still no `P6_TEST_POSTGRES_DSN` on this host, so that figure stays labelled as derived.
- Census, measured on a booted connector rather than added to the last record: **63** contracts,
  `side_effect` 49 none / 12 write / 2 destructive, 14 gated for a human, no duplicate capability id. The
  family carries no `MigrationStep` — `migrations.py:814` already owns the expense schema — so no tail
  re-pin rode this unit.
- Suites that route through the mount, one process each, all green on this tree: the family's own 23 legs,
  the Help-basis suite's 12, `test_ai_action_decision_tools` (its connector census leg raised 60 → 63),
  `test_ai_action_schedule_tools` (its preview leg raised 68 → 71 at `:784`),
  `test_qoder_capability_registration` 13, `test_ai_action_tool_registry` 8, the `tests/architecture`
  contract legs, and `test_intelligence_language_engine` 488. The whole-tree numbers are the gate's three
  test jobs, not a figure copied from a record.
- Instruments: the anchor sweep over Tables D/E prints `checked 72 drift 0 [] from working tree []` at
  `REF=HEAD` and `checked 72 drift 0 [] from working tree ['ai_action_expense_tools.py']` at
  `REF=origin/main` — the landing-blob fallback, labelled as such — with its floor raised 69 → 72 and the
  planted-mutant control printing `drift 1 ['expense.create']`. The citation sweep prints
  `checked 400 bad 5; anchors 94 mismatch 0` with the `CUBI_CITE_SHIFT=1` control at `bad 61`; the five are
  the roadmap's own superseded history coordinates, and fifteen older citations that had landed on
  comments were corrected to the call their sentence names (the registry record lists them, now including
  the preview cost mount at `preview/runtime.py:2940`).
- Still open, recorded rather than gated: `portfolio_decision_*` has no server-side composition so it is not
  the canonical decision plane (ruling (1)); the EPPM corpus stays a freeze, authority remaining the six
  archived corpora (ruling (2)); gap 13's Turkish/French/Hindi halves and the *close* verb stay out of
  `ACTION_TERMS`. Remaining for this line after this unit: **≈0.25** working days — one live Qoder session
  that moves `risk.*` and this family from `WIRED_WRITE` to `LIVE_VERIFIED`.

## Delivery record — the connector answers the handshake before it composes (2026-12-23)

- The previous unit's landing, read off `main` rather than from its own record: PR **#2758**, certified head
  **`0418319c9`** (`ecc252fb1` → `8cb870a6c` → `51ec65745` → `0418319c9`), squash **`7d2cbdadf`** over base
  `073fad7ce`, fourteen files. Thirteen of the fourteen landed blobs are byte-identical to that head; the
  exception is `tests/test_ai_action_decision_tools.py`, where **#2753**'s `notebook-note-store` step had
  already raised the pinned migration tail 69 → 70 in three assertions at `:821`, and the squash took main's
  line for that hunk. Same cause, same fingerprint: the two `deployment/migrations.py` citations this unit
  re-pins move +35 (`:1336→:1371`, `:1366→:1401`) while everything in `mcp_server_cli.py` moves +11.
- The owner's instruction split the line into (1) the boot and (2) the live session, with
  `D:\CUBI\Documents\GitHub\consttruction-pm-platform` untouched either way. This record is (1).
- Code: `mcp_server_cli.py` 416 → 437 lines — every import the composition needs (**67** statements, **65**
  relative) moved off module scope into the `_compose` factory and `main()` became `run_mcp_server(_compose)`;
  `mcp_server.py` 527 → 609 — `MCPServer` gained a `connector` field resolved once by `_resolve_connector`
  and called from `_dispatch` only for `PROTECTED_METHODS`, with `_require_gateway` naming
  `MCP_SERVER_HAS_NO_COMPOSED_SURFACE` when a surface was never built. `run_mcp_server` takes either a
  gateway or a factory, so the ten test stubs that captured `captured["gateway"]` now resolve the bundle the
  way the server does. New suite `tests/test_mcp_server_lazy_composition.py`, 254 lines, eight legs,
  including the subprocess leg that asserts the entry point imports no platform module — the durable form of
  the timing claim, because a wall clock is what this repository cannot promise a runner.
- Measured with one stdin probe on one host, the connector's own declared launch, twice after and once
  against landed `main`: `initialize` answered at **t+0.81 s** and **t+2.55 s** against **t+21.19 s**, with the
  63-capability banner moving from before the handshake to the first protected request (**t+12.11 s**,
  **t+23.96 s**), and the module's own import leg falling 19.83 s → 1.10 s / 0.74 s with `construction_pm`
  modules in `sys.modules` 501 → 14. Before, the same launch from a cold cache crossed the host's fixed
  30 000 ms (28.5 s of import, 31.9 s end to end), which is the failure §3 of
  [QODER-CONNECTION.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md)
  now records as measured rather than inferred.
- **63**, re-measured with the two commands
  [ASSISTANT_TOOL_REGISTRY.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md)
  publishes — executed out of the document rather than retyped, which is the only way a rewritten published
  command proves itself: `connector 63 {'none': 49, 'write': 12, 'destructive': 2}` with `['decision.read',
  'decision.record']`, and the one-line total `63` with all sixty-three ids named. Both had to change in this
  unit, because both reached for `g.registry` on the object the loop is now handed. The id sets the probe
  wrote before and after are byte-identical, so the surface moved out of the handshake and nothing else moved.
- Citation hygiene: **23** file citations found by matching the old blob's line text against the moved file,
  **12** bare `:NNN` continuations that inherit the shift from the sentence they sit in, and **2** migrations
  rows from #2753 — 37 tokens, all re-pinned by read rather than by arithmetic. The sweep over all four
  documents prints `checked 404 bad 5; anchors 112 mismatch 0` with the `CUBI_CITE_SHIFT=1` control at
  `bad 61`; the anchor drift command prints `checked 72 drift 0 [] from working tree []` at both `REF=HEAD`
  and `REF=origin/main`, the working-tree fallback having gone quiet because the expense module is on main now.
- Not bought by this change: the eleven-to-twenty-one seconds of composition still exist, they just arrive on
  the first request that needs a surface, so the first `tools/list` after `auth/login` stays slow on a
  two-core host. And the process the installed plugin spawns on this machine is still the 482-commits-behind
  sibling clone registering **34** ids (item 9 of that §4), so (2) cannot be driven from here without the
  owner either repointing the install or authorising work in that clone. Nothing is claimed `LIVE_VERIFIED`;
  `risk.*` and the expense trio stay `WIRED_WRITE`.
- Remaining for this line after this unit: **≈0.25** working days for the live session, plus the install
  repoint, which is packaging rather than code and is the owner's to cost.

## Delivery record — the served connector build was repointed at landed main (2026-12-23)

Same day, same line, and the half (2) the previous record left parked. The owner asked for the blocker in
numbers before deciding; the numbers were **34** served ids against the **63** this line publishes, and one
machine file carrying them.

- The decision, executed as given: a detached worktree of landed main (`cubi-served-main`) and *only* the
  reference changed. The file is
  `site-packages\__editable__.construction_pm_platform-0.1.0.pth` — one line, from
  `D:\CUBI\Documents\GitHub\consttruction-pm-platform\src` to `D:\CUBI\Documents\GitHub\cubi-served-main\src`.
  A byte-identical backup sits beside it as `.orig-2026-12-23.bak` (and in the probe scratch dir), so the
  revert is one file copy and the unit is reversible without touching git. The sparse set is `src apps
  shared scripts tools tests evidence skills` — **2 864 files, 50.1 MB** — chosen because `docs/` alone is
  575.8 of the tree's 637.9 compressed MB and D was already under the 15 GB floor at 14.2; the census
  composing **63** on that lean tree — and `tests/test_mcp_server_lazy_composition.py` passing **8/8** in it,
  3.84 s — is what proved the exclusion safe. `HEAD` and the branch of the old
  clone are unchanged (`3d9bf29c7` on `feat/qoder-oauth-pkce-identity`), and its 63 dirty entries are **50**
  under `apps/web/e2e/` plus **13** other `apps/web/` paths — 7 modified, one deleted, 5 untracked — with
  zero under `src/construction_pm` and every present one last written `2026-12-20 19:45` or earlier, three
  days before this repoint, so no server-side work of the owner's moved
  out of the served path.
- Measured with `served_probe.py` (probe scratch), which launches the connector the way
  [.mcp.json:4-7](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/.mcp.json#L4)
  declares it — `py -3 -m construction_pm.mcp_server_cli`, cwd the installed plugin directory, no
  `PYTHONPATH`, so only the `.pth` resolves anything:
  served main **before** #2766 (`71021ac1c`): `initialize` **t+44.91 s**, banner at the same instant, census
  **63**, id list byte-identical to the branch's (`sha256` prefix `55f67dcf4b3d`) — the repoint buys the id
  set immediately and the boot not at all.
  served main **after** it (`a91c5c0e1`), first launch with no bytecode cache: `initialize` **t+3.83 s** and
  `ping` in the same instant with no banner, banner and anonymous `tools/list` refusal together at
  **t+30.89 s**; warm repeat **t+1.39 s** / **t+18.55 s**. Census **63**, `side_effect`
  `{'none': 49, 'write': 12, 'destructive': 2}`.
- The honest remainder, which is not the clone and not the connector's boot any more: two `retry` calls on
  the managed entry after the repoint still read `status: failed` / `failureCategory: connectivity` /
  "did not finish connecting within 30000ms" word-for-word at the same configuration revision
  (`30196347428521`), `list_tools` returns the bare `MCP_RUNTIME_NOT_READY` with zero tools, and a separate
  fresh conversation — created to see what a live session actually gets — reads `cubi-gateway` as
  `status: disconnected` with `toolCount: 0`, no tool whose name contains `cubi` in its own surface, and a
  56-second process watch in which `python.exe` **never appeared** while the same conversation confirmed the
  `.pth` on disk resolves into `cubi-served-main`. An accepted `retry` on this host does not seem to re-spawn
  a stdio connector the running sessions have not demanded, which is a host-lifecycle question rather than
  anything in `src/`. Two readings from the same connector registry back that: the managed entry offers only
  `get_server` / `list_tools` / `retry` — a plugin-owned connector has no enable/disable here — and the
  unrelated `plugin:office-docx:office-docx` sits in the identical failed/connectivity state while **five** of
  the seven stdio entries in that list of thirteen read `ready`, so the 30 000 ms wall is not the stdio
  transport and `cubi-gateway` is not special in it. Re-measured cleanly: with an earlier probe's orphaned
  child killed and the watch filtered on the command line (`*mcp_server_cli*`) rather than the image name, the
  baseline was **zero**, a `retry` was accepted, and **30 samples over 102 s** produced **zero** spawns before
  the entry re-read the same revision and the same `MCP_RUNTIME_NOT_READY`.
- One connector-side number belongs with it, because it will be the first thing a real spawn hits: the
  request a client waits for after `initialize` is `tools/list`, and that method is protected, so the
  anonymous refusal builds the whole surface at
  [mcp_server.py:347](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server.py#L347)
  before answering at `:424` — **0.89 s** past the budget cold, 18.55 s warm. It cannot be fixed by reordering
  `_dispatch`, because `mcp_server.py:205-208` assigns the authenticator out of the same bundle; the shape is
  a second, smaller factory that composes the identity surface alone — which is the next record.
- Nothing moved in `CAPABILITY-STATUS.md` on the strength of this: `risk.*` and the expense trio stay
  `WIRED_WRITE`, because a live session has still not listed or called them through the connector — and the
  number a live Qoder session sees through it right now is **0**, not 63 and not 34.
- Remaining for this line after this unit: **≈0.35** working days — a host-lifecycle step nobody in `src/` can
  close (a session that demands the connector, or the app's own support path: ≈0.1 of owner-side decision and
  waiting), the identity-surface unit above once a spawn exists (≈0.15), and the live-session witness itself
  afterwards (≈0.1). The install repoint is no longer in that figure; it is done.

## Delivery record — the anonymous refusal answers from the identity surface (2026-12-23)

- The previous record's landing, read off `main` rather than from its own text: PR **#2768**, certified head
  **`16e6949dd`** over base `f2e15cac3`, squash **`32d57dcb7`**, three files, `+147 / −20`. The landing proof
  printed `verdict=PASS … files=3 blob_mismatch=0 control_plant=FAIL wrong_head_mismatch=3` — the planted
  wrong-head control is the leg that has to fail — with `tree_equal … equal=True`, all three landed blobs
  byte-identical to the certified head, and `my_delta=3 landed_delta=3`. The branch is gone locally and
  remotely (remote branch count **0**) and the `cubi-served-repoint-20261223` worktree was removed with it,
  which returned 0.70 GB and put D back at **15.96 GB**. The served path still resolves through
  `cubi-served-main`; the stale clone remains untouched.
- The owner's ruling on the connector witness was "solve it and manage it", with the app restart withheld
  until an idle window could be coordinated, so this unit took the only half that is code: the shape
  `QODER-CONNECTION.md` §4 item 10 had named as the requirement — a second, smaller factory composing the
  identity surface alone.
- Code: `mcp_server_cli.py` 437 → 497 lines and **72** import statements on both sides of the change, which
  is the point — nothing was added, six of those statements (`identity_session`, `mcp_authentication`,
  `oauth_authorization`, `oauth_store`, `os`, `secrets`) moved from `_compose` into the new
  `_compose_identity` and `_compose` now takes its bundle as an argument (`identity=None` falling back to
  building one), so the gateway reuses the authenticator, the config and the connection the refusal already
  opened rather than composing a second identity beside it. `main()` hands both factories to the loop with
  the identity bundle memoised in the process that owns it. `mcp_server.py` 609 → 656: `identity_connector`
  beside `connector`, `_resolve_identity` ahead of `_require_identity` and of the protected branch of
  `_dispatch`, `_require_gateway` now the only path that composes the platform, and `cubi/project_select`
  resolving the full bundle explicitly because it reads the pin. A deployment that declares only `connector`
  falls through to it, so every existing caller — including `auth/status` — behaves as before.
- The census of what each stage costs, measured in one process on this tree: **14** `construction_pm` modules
  at boot, **15** after `_compose_identity()`, **501** after `_compose()`. That single-module difference *is*
  the unit: the refusal used to pay the 501. Warm wall split — entry-point import **1.071 s**, identity
  bundle **0.039 s**, gateway **15.428 s**. Cold, with every `__pycache__` deleted, a fresh store per launch,
  and the stamp taken from the spawn of the declared command: before (served tree) `initialize` **t+1.10 s**
  and refusal **t+26.20 s**, **t+45.88 s** on the colder pass; after (this tree) `initialize` **t+2.02 s** and
  refusal **t+6.07 s**, **t+1.79 s** on the warmer pass, and the repeat `tools/list` answering in the same
  instant as the first in both runs, which is memoisation and not a second composition. The refusal is still
  the same refusal: `MCP_AUTHENTICATION_REQUIRED` carried as JSON-RPC `-32600`, `MCPError(INVALID_REQUEST, exc.code)`
  at [mcp_server.py:293](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server.py#L293).
- `tests/test_mcp_server_lazy_composition.py` 254 → 470 lines, **eight legs → fourteen**: the anonymous
  refusal never building the gateway, the stdio loop taking both factories and refusing without it, an
  authenticated `tools/list` composing the gateway exactly once with the bundle's project pin kept, the
  no-identity-factory fallback, a subprocess leg proving `_compose_identity` returns exactly
  `['authenticator', 'config', 'connection', 'database_path']` with no `gateway` key and that `_compose` over
  it returns the original four keys with the *same* authenticator and config objects, and a leg that runs
  `main()` against a stub loop to pin the wiring itself. Suites touched by the refactor, on this tree:
  the seven MCP suites **135 passed**, `tests/test_qoder_plugin_package.py` **22 passed**,
  `tests/test_ai_action_risk_tools.py` + `tests/test_ai_action_expense_tools.py` **78 passed**, the registry
  anchor sweep **72 rows / 0 drift** at both `REF=HEAD` and `REF=origin/main`, and the capability census
  re-run *through the new `main()`*: **63** ids, `side_effect` `{'none': 49, 'write': 12, 'destructive': 2}`.
  The plugin suite's first five failures in this worktree were cone-mode sparseness rather than code —
  `.qoder-plugin`, `skills`, `commands` and `rules` are tracked but absent until `git sparse-checkout add`
  names them, so a fresh worktree reads them as missing files.
- The witness itself is now attributed, and it is not the connector. The owner's restart-free option A — a
  **user-scope** row on the declared argv with the live `CUBI_MCP_DB` — did get spawned (PID 18932,
  13:44:40, matched on its command line, not its image name) and still hit "did not finish connecting within
  30000ms", with `list_session_servers` holding `cubi-gateway` at `status: disconnected` / `toolCount: 0`
  across 18 rows. The same launch mirrored in a probe against that same store answers `initialize` at
  **t+1.05 s** and the refusal at **t+8.02 s**, 22 s inside the wall, stderr empty, 909 312-byte database
  present. And an **instant** stdio control server, added through that same user-scope path — `initialize` in
  0.000 s, two tools listed — failed with the identical sentence after two spawns (PID 23628 13:49:37, PID
  6188 13:49:43) with `MCP_DAEMON_RELOAD_FAILED` logged in the window. A server that answers in a
  millisecond cannot be the reason a connect times out: this app instance's stdio connect path for rows added
  after boot is the blocker, and the only lever left is the reload/restart window, which the owner is
  scheduling. The `cubi-gateway-live` row stays in place for that window; the control row was deleted because
  this probe created it.
- Citation hygiene: every coordinate the four documents name inside the changed modules was re-pinned by
  matching the old line's text, not by arithmetic. The composition region moved **+71** uniformly
  (`mcp_server_cli.py` 227→298, 242→313, 334→405, 337→408, 346→417, 356→427, 364→435) and the boot
  block moved per-function (22→22 with the text now `_compose_identity`, 29→104, 105→176, 417→464,
  425→472, 432→492); `mcp_server.py` moved 147→153, 154→162, 175→206, 283→318, 560→600; the six boot
  legs of the lazy suite moved +2 each. Three range citations and five bare `:NNN` continuations had to be
  read by hand, because only the head of a range carries the filename
  (`:242-246`->`:313-317`, `:227-246`->`:298-317`, `:227-235`->`:298-306`, `:323`->`:394`,
  `:335`->`:406`), and item 8's sentence quoting `run_mcp_server(_compose)` was rewritten rather than
  renumbered because that call no longer exists. The sweep over the four documents prints
  **`checked 417 bad 5; anchors 129 mismatch 0`**, the anchor map now carrying this unit's own coordinates,
  and the `CUBI_CITE_SHIFT=1` control prints **`bad 66`** — an instrument that never looked at the text could
  not report that difference. The five bad lines are the same five the previous record carried: three
  naming line 275 of `ai_action_data_date_tools.py` and two naming line 519 of `cost_api.py`, verified
  blank in the `HEAD` blobs of files this unit did not touch.
- Nothing moved in `CAPABILITY-STATUS.md`: `risk.*` and the expense trio stay `WIRED_WRITE`, and a live Qoder
  session still sees **0** tools through the connector — the code is no longer why, and now neither is the
  boot.
- Remaining for this line after this unit: **≈0.2** working days, down from ≈0.35. The identity-surface half
  (≈0.15) is spent. What is left is entirely host-side and owner-scheduled: ≈0.1 for the reload/restart window
  to exist and the row to come up, and ≈0.1 for the live-session witness after it. No code work is queued on
  this line.


## Delivery record — the hosted connector discovers its authority (2026-12-23)

- The owner withheld the restart and set the order instead: work §4 item 3's packaging step, build
  everything a *tools-bearing* witness needs on the served tree, and choose a window only between units.
  That was the right call, because the packaging step had a blocker the restart could never have cleared,
  and it was measured rather than inferred. Four requests to the Preview, no credential:
  `GET /api/mcp` → **405** `MCP_STREAM_NOT_SUPPORTED`; `POST /api/mcp` → **403** `{"code":"CSRF_ORIGIN_MISMATCH"}`;
  `GET /.well-known/oauth-authorization-server` → **200**; `GET /.well-known/oauth-protected-resource` and
  its `/api/mcp`-suffixed twin → **404** carrying Vercel's own `NOT_FOUND … fra1::` body. A 403 written by
  the application and a 404 written by the platform are two different walls.
- Code, in one seam each. The bearer endpoint leaves the browser gate:
  [production_web.py:567](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_web.py#L567)
  routes `/api/mcp` and the two discovery names with `browser_gate=False` beside the OAuth precedent at
  `:566`, because the transport reads `Authorization` only (`_bearer`, `mcp_http_routes.py:377`), replaces any
  body `_cubi_token`, and refuses `auth/login` at `:320` - there is no ambient cookie authority to ride.
  Discovery is served by the transport itself: `PROTECTED_RESOURCE_PATH` (`:49`), the RFC 9728 body from
  `protected_resource_metadata` (`:85`), answered at both names with `Access-Control-Allow-Origin: *`
  (`_resource_metadata`, `:227`), and named from the refusal by `_challenge_for` (`:66`) so a client follows
  `401 → document → authorization server` without a typed endpoint. `mcp_http_routes.py` 333 → 424 lines.
- No new deployment knob: the origin is read off the authorization server the composition already built
  (`OAuthAuthorizationService.issuer`, [oauth_authorization.py:424](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/oauth_authorization.py#L424),
  passed at [production_composition.py:2284](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/http/production_composition.py#L2284)).
  A deployment that publishes no origin answers `MCP_RESOURCE_ORIGIN_UNSET` and its 401 stays a plain bearer
  error, which is the RFC's own fallback: the client derives the well-known path from the resource URL.
- The platform half moved too, because Python cannot answer a path Vercel never routes: two rewrites and two
  header blocks in `apps/web/vercel.json` plus the same in the repository-root copy. Row 74 is the reason both
  files carry them - a mapping that lives only in the copy the deployment never reads is no mapping.
  `tests/test_vercel_entrypoints.py` names all three well-known sources in both copies and still forbids any
  wider `/.well-known/` diversion.
- Tests: `tests/test_mcp_http_routes.py` **28 → 36**, `tests/test_mcp_http_production_composition.py`
  **8 → 12**, `tests/test_mcp_http_production_web.py` new at **11** legs over the real `ProductionWebApp`
  with a signed-in cookie, `tests/test_oauth_production_web.py` **15 passed**, `tests/architecture`
  **104 passed** including the route-wiring legs that keep `CSRF_ORIGIN_MISMATCH` required for browser paths.
  The control that matters is not a green suite: a browser page on a foreign origin, holding a live
  `cp_session`, POSTing `initialize` with no bearer, is still refused **401** with no `Mcp-Session-Id` -
  the exemption did not turn the endpoint into a cookie surface.
- One stale assertion on `main` was found by measuring and is corrected here:
  `tests/test_qoder_plugin_package.py::…test_the_shipped_argv_completes_the_handshake_and_refuses_an_anonymous_call`
  required the shipped launch to print `capabilities registered`, which stopped being true when #2777 made the
  anonymous refusal answer from the identity surface. It fails identically on the untouched served tree, so it
  is drift from that landing rather than anything in this unit; the leg now pins the new contract (no gateway
  composed, nothing on stderr) and the file reads **22 passed**.
- Citation hygiene, both instruments pointed at this worktree (`CUBI_REPO`, `REF=origin/main`): the
  four-document sweep prints **`checked 434 bad 5; anchors 129 mismatch 0`** - seventeen more citations than
  the previous record carried, every one of them landing on real text, and the same five pre-existing blanks -
  three naming line 275 of `ai_action_data_date_tools` and two naming line 519 of `cost_api`, both in files
  this unit did not touch. The registry anchor sweep reads **72 rows / 0 drift** against `origin/main`, so the
  63-id census this record cites is still the one the table carries.
- Remaining for this line, with the split the owner asked for: **packaging step ≈ 0.05 working days spent
  here**, leaving **≈ 0.15 d** for it - Preview redeploy, then the live re-probe of all four requests above
  (403→401, 404→200) and the hosted row created in Qoder with the token left in the host's own store. The
  **restart window is ≈ 0.1 d** and is owner-scheduled, not started: nothing was restarted and no `-Arm`/`-Go`
  ran in this unit. Line total after this unit: **≈ 0.25 working days**.


## Delivery record — the discovery chain read live, and one dead pointer repaired (2026-12-24)

- Continued from the parked point: the gate on #2780 was re-read on the pinned head and printed
  `VERDICT=GO` with ten tracked legs green (`postgres`, `test 3.11/3.12/3.13`, four `typecheck (apps/…)`,
  `web`) and the three `Vercel – *` externals reported apart, never gating. Squash merge with
  `--match-head-commit` landed `8c5a0eae14094fd2d3f41639ebe95049a5528127` from pre-merge main
  `855ed2fdd59e97700d413e1a0a9e979ca797240e`, and the landing instrument passed: **13/13** blobs identical,
  squash tree and merge-parent tree both `c671acd64f`, the planted wrong-path control **FAIL** as it must, the
  wrong-head control **13 mismatches**, `+965/-28`, file sets equal at 13. The remote branch is gone.
- `cubi-served-main` was fast-forwarded `c1567958c → 2e843876b` (line 2's ACT-004 landed on top of this unit)
  and the working tree is clean. Five connector suites there: **96 passed** - 36 transport, 11 deployment,
  12 composition, 22 plugin package, 15 OAuth web. Six plugin legs failed on the first pass for a reason
  worth naming rather than fixing silently: that tree's sparse set omitted `.qoder-plugin`, `commands`,
  `rules` and `docs`, so the legs met `FileNotFoundError`; adding the four paths made them pass without any
  code change. The witness pieces were then read on that tree: **63** capability ids registered over a
  throwaway store, **zero** internal-only names in the public surface, and a cold handshake launched from a
  temporary cwd with a stripped environment in **1.83 s**, answered by `serverInfo=cubi-gateway`, with an
  anonymous `tools/list` refused as `MCP_AUTHENTICATION_REQUIRED`.
- The anonymous live census flipped end to end: the request that was `403 CSRF_ORIGIN_MISMATCH` on
  2026-12-23 is now **401 + `resource_metadata`**, both protection-document names answer **200**, and the
  chain closes on the authorization-server document whose `issuer` equals `authorization_servers[0]`, with
  `registration_endpoint` and `code_challenge_methods_supported: ["S256"]`. `GET /api/mcp` is still **405**.
  No restart was performed and nothing was armed: the Preview rebuilt itself on the merge, which is the proof
  that the earlier blocker was never the host.
- Found and fixed by reading the served document instead of trusting the suite: both documents pointed their
  documentation field at `/docs/integrations/qoder`, a repository path that answers Vercel's **404** on the
  deployed host. `resource_documentation` (`mcp_http_routes.py`, `protected_resource_metadata`) and
  `service_documentation` (`oauth_authorization.py`, the metadata body) now name `/integrations/`, which
  answers **200**; `mcp_http_routes.py` 424 → **430** lines, `oauth_authorization.py` 1022 → **1026**. Nothing
  had pinned either field, which is the gap this unit closes:
  `test_the_documentation_pointers_name_pages_the_site_ships` reads both fields out of the composed app and
  resolves them against `apps/web/public`, so an unserved pointer is now a red leg rather than a live 404.
  Three anchors in these two records moved with the inserted comments (`:250 → :256`, `:314 → :320`,
  `:371 → :377`, `:221 → :227`) and were re-read off the tree rather than by arithmetic.
- Tests: `tests/test_mcp_http_production_web.py` **11 → 12** legs, and the MCP/OAuth/plugin set together
  reads **218 passed** on the branch (`test_mcp_http_routes`, `test_mcp_http_production_web`,
  `test_mcp_http_production_composition`, `test_oauth_routes`, `test_oauth_production_web`,
  `test_oauth_production_composition`, `test_oauth_authorization`, `test_qoder_plugin_package`). Citation
  hygiene, both instruments aimed at this tree: the document sweep still prints **`checked 434 bad 5;
  anchors 129 mismatch 0`** - the same five pre-existing blanks in `ai_action_data_date_tools` and `cost_api`,
  and no new one, because every anchor this edit moved was re-read off the tree - and the registry sweep prints
  **`checked 72 drift 0`**.
- Host state for the next window: the owner withheld it again this turn because the other lines are active
  once more, so the order stands as written - control stub `cubi-lifecycle-control` first, then the CUBI row,
  then delete the stub - and the free space on D is **20.37 GB** (above the 15 GB floor it was under on
  2026-12-23). What remains on this line is the row inside Qoder itself and the witness that follows it.
- Remaining for this line, in the split the owner set: this unit spent **≈ 0.03 working days** (the pointer
  repair, its leg, and the two records above). The **packaging step** still owns **≈ 0.1 d** - creating the
  hosted row in Qoder with the token left in the host's own store, and reading the tools-bearing witness off it -
  and the **restart window ≈ 0.1 d**, owner-scheduled and untouched here. **Line total: ≈ 0.2 working days.**
- *Landing handle, recorded late because the unit was written while the PR was still open.* This record shipped
  as **#2782** (`fix/ai-assistant-connector-doc-pointer-2026-12-24`, squash `2d05b599f033bad83e3b254d467739c605a1f6b4`,
  merged 2026-12-23T23:17:19Z), and the restart window above was retired the next day by §4 item 12: the hosted
  row appeared inside Qoder through an in-band `update` with no restart at all.

## Delivery record — the stdio loop answers on the wire the host actually reads (2026-12-24)

- Owner authority, stated before the code: the 2026-12-24 ruling took option (b) — dynamic client registration
  stays disabled on a public host and `CUBI_OAUTH_DYNAMIC_REGISTRATION` is not switched on — and authorised two
  units in the same message: this framing repair, and the static-client probe that follows it.
- What was actually wrong. Two days of host reports said the connector "did not finish connecting within
  30000 ms", and an earlier entry on this line concluded the host never spawned it. The process spawns and
  answers `initialize` in **0.43-0.59 s**; the host discards the answer because `MCPServer._write_message`
  prefixed every reply with `Content-Length: N\r\n\r\n` - the LSP shape - while the MCP stdio transport is
  newline-delimited JSON, which is what Qoder parses. Input was already lenient (`_read_message`,
  `mcp_server.py:560`), and that asymmetry is why every local probe stayed green: a probe written to read the
  connector's own framing is self-consistent and blind. The wall was the wire, not the clock.
- The A/B that separates it from a host-side lifecycle bug ran on one host inside one minute against one file:
  the zero-work control server kept its row, its absolute paths and its two tools, and only its output framing
  changed. Header-framed: `failed` at **30000 ms**. One message per line: **`ready`**, and `list_tools` returned
  those **2** tools. The control row was deleted after the measurement (`reconciliation: applied`), so the
  instrument does not outlive the claim.
- The fix leaves the old door open rather than sealing it. `MCPServerConfig.stdio_framing` (`mcp_server.py:137`,
  default `STDIO_FRAMING_NDJSON` at `:67`) chooses the output shape at `_write_message` (`:616`, branch `:628`,
  loop call site `:684`); `content-length` (`:68`) stays available for a caller written against the old form. An
  unknown value raises `MCP_STDIO_FRAMING_UNSUPPORTED` in `__post_init__` (`:144`) instead of defaulting quietly,
  because the quiet default is precisely what produced the wall. The stdio entry point reads
  `CUBI_MCP_STDIO_FRAMING` (`mcp_server_cli.py:524`, name at `mcp_server.py:71` — the read moved into `_stdio_framing_from_env` in the record below, which re-pinned this one) and input stays lenient in both
  directions. Files moved: `mcp_server.py` **655 → 692**, `mcp_server_cli.py` **496 → 502**.
- Tests: `tests/test_mcp_server_lazy_composition.py` **14 → 19** legs. The five new ones pin the mechanism, not
  the clock - no `Content-Length` byte appears on stdout by default (`:502`), the switch still frames (`:519`), a
  framed *request* is still understood (`:537`), an unknown framing value is refused at construction (`:549`),
  and the CLI hands the environment value to the config (`:556`), in a subprocess so the env read itself is
  pinned. The three pre-existing wire legs now decode lines through `_messages`, with `_header_frames` kept for
  the switch leg. `tests/test_qoder_plugin_package.py` needed no logic change - its `_exchange` was already
  framing-agnostic - so the false claim in its docstring was corrected (`:71`) instead of being left to mislead
  the next reader, as were the two documents that repeated the old shape: `ASSISTANT_TOOL_REGISTRY.md` and
  §4 items 8, 10 and 12 of `QODER-CONNECTION.md`, which now also carries item 13 with this measurement.
- Suites on this branch: `test_mcp_server_lazy_composition` + `test_mcp_server_composition` +
  `test_qoder_plugin_package` + `test_mcp_http_routes` together read **91 passed in 77.32 s**, of which the
  framing module contributes **19**.
- Inserting lines into the connector moved every document anchor below them, which is exactly what this line's
  citation instrument is for: it went from `anchors 129 mismatch 0` on main to **mismatch 43** on this branch.
  Each coordinate was re-read off the tree rather than computed - `mcp_server_cli.py` moves **+6** below the
  environment read, `test_mcp_server_lazy_composition.py` **+18** below the two framing decoders, and
  `mcp_server.py` **+20 / +29 / +37** across its three insertions - and the repair covers **43** citations on
  **32** lines of the four delivery documents, including six range citations whose far end has to move too or
  the prose ends up citing `319-317`. Three bare ``:NNN`` refs (`:394`, `:334`, `:406`) name no file and are
  invisible to a pattern that requires one; they were found by reading the sentences that hold them. The
  instrument's own coordinate table was re-pinned the same way, because a table left on the old numbering
  reports drift forever and no reader can tell that from decay. Both instruments on this branch now read
  **`checked 440 bad 5; anchors 129 mismatch 0`** - the same five pre-existing blanks in
  `ai_action_data_date_tools` and `cost_api`, none added here - and **`checked 72 drift 0`**, with the
  `CUBI_CITE_SHIFT=1` control still misreading **68**, so the sweep is demonstrably looking at text.
- What this repairs on the host, once the served tree carries it: the plugin's `cubi-gateway` row and
  `cubi-gateway-live`, both measured answering in the same window they were reported dead. What it does **not**
  do is move a capability row - `risk.*`, the expense trio and every other `WIRED_*` row still wait for the 63
  ids listed through a live hosted row, and that hop belongs to the static client, not the wire.
- Host state after this unit: `cubi-gateway-hosted` (`ee6a860d-81ce-41d7-9c09-40cf98008f68`) still stands at
  `needs-auth` with `authorize` refused at `stage: client_registration`, kept there by the decision above; the
  control stub row is gone; free space on D is **20.37 GB**, unchanged, as this unit writes no binaries.
- Remaining for this line: this unit spent **≈ 0.15 working days** (the A/B, the fix with its switch and refusal,
  five legs, four document claims). Unit 2 - whether a Qoder row can carry an operator-registered `client_id`,
  and whether a client can be registered by hand on this Preview - is **≈ 0.15 d**, unit 3 - advertise
  `registration_endpoint` only while dynamic registration is actually on - is **≈ 0.1 d**, and the packaging
  witness (the 63 ids through the hosted row) is **≈ 0.1 d**. The restart window from the record above is now
  **0 d**: measured away rather than spent. **Line total: ≈ 0.35 working days.**

## Delivery record — the authorization server stops advertising a route it refuses, and the host's registration body is read on loopback (2026-12-24)

- Owner authority, stated the same day: run the metadata honesty unit and the loopback capture together, keep
  dynamic registration **off** on the public host (no environment change there), spend exactly one `authorize`
  click on the existing hosted row and read only its failure stage, and **do not build the admin registration
  route** until the redirect path and the static-client behaviour were known. Both halves are now known, so the
  route is still unbuilt and the decision about it is reported below rather than taken here.
- Root cause of the advertised lie: `OAuthAuthorizationService.metadata()` documented that it "advertises only
  what this server accepts" and named `registration_endpoint` unconditionally (`oauth_authorization.py:434`
  before this unit; the member was a plain key in the dict). The surface that serves the document is the same
  object that refuses the `POST` it points at (`oauth_routes.py:359`, driven by `CUBI_OAUTH_DYNAMIC_REGISTRATION`
  at `production_composition.py:2290`), so a connector that trusted RFC 8414 spent a registration round trip that
  was always going to end in 403 - which is exactly how the hosted attempt in the record above died.
- The fix keeps one owner: `metadata()` now takes `allow_dynamic_registration` (`oauth_authorization.py:434`) and
  adds the member only while it is on (`:442`), and `_metadata` passes the field the composition already fed the
  refusal (`oauth_routes.py:169`). The environment read did not move, `register_client` did not change, and an
  operator-registered connector still authorizes against the same endpoints either way - the switch decides what
  is *promised*, not what is *possible*.
- Legs, both states: `tests/test_oauth_routes.py:328` (closed document names no registration endpoint while the
  blind `POST` is still refused) and `:349` (open document advertises it and the advertised call returns 201),
  `tests/test_oauth_authorization.py:903` (the switch moves that one member and no other),
  `tests/test_oauth_production_composition.py:218` (the environment variable alone decides document and
  transport), plus the two hosted chains that had pinned the old promise rewritten to pin its absence -
  `tests/test_oauth_production_web.py:320` and `tests/test_mcp_http_production_composition.py:677`. **151 passed**
  across the five OAuth suites, **80 passed** across the four adjacent connector suites.
- The host half of unit 2, settled by the one authorized click: a Qoder row *can* carry an operator-registered
  client. The hosted row's configuration was updated with an `oauth: {clientId: …}` member, the host persisted
  that unknown key verbatim (`MCP config reconciled` in its own log names it), and the attempt that followed
  logged `authorization_requested` → `sdk_authorization_response` → `browser_open_requested`
  (`callbackPort: 52425`) → `browser_open_accepted` with **no `client_registration` stage**, against the same
  row's earlier attempt that stopped at `client_registration` / `MCP_OAUTH_CLIENT_REGISTRATION_REJECTED` 403.
- The backend half, read off the tree rather than assumed: there is **no first-party operator registration path**
  on the served host today. `POST /api/oauth/register` is the only caller that creates a client over HTTP and it
  is switched off; the service primitive accepts a fixed id (`oauth_authorization.py:485`, defaulting only when
  none is passed at `:500`) but no shipped route or admin surface hands it one. Persistence is the
  `oauth_clients` table behind `PostgresOAuthStore`, so a hand-registered client survives instance churn, and the
  redirect matcher already forgives a changing loopback port (`:258`, `:747`).
  *(Superseded the same day by the record below: the route exists; the "hand-" part is still not how it works.)*
- What the loopback capture added, because a closed switch hides all of it: the real families served on
  `127.0.0.1` with registration open showed Qoder registering a **public** client (`token_endpoint_auth_method:
  none`, so no secret to store) whose redirect URI is **`http://127.0.0.1:52425/oauth/callback`** - the path an
  operator cannot guess from a 403 - with `grant_types` code+refresh, `response_types` `["code"]`, and a `scope`
  line that is our own `scopes_supported` echoed back. Three samples across two rows and two attempts all landed
  on port **52425**, and a second attempt on the same row registered under a *different* client id, so the host
  does not cache a dynamically registered client: with the switch off, the only way in is a client id the row
  carries. The `authorize` request also carries `resource=<the mcp endpoint>` beside PKCE `S256`, which is the
  audience the transport validates.
- Cleanup measured, not assumed: both attempts cancelled, `clear_authorization` answered `cleared: false` (no
  token, no client secret, no stored credential ever existed - the flow stopped at a sign-in redirect), the
  temporary row was deleted, and the capture process was stopped. The harness lives outside the repository, so
  the plugin still ships no credential and no probe code.
- Citation hygiene for this branch: the two source edits shift every later line in their files (+13 in
  `oauth_authorization.py`, +9 in `oauth_routes.py`), so the older documents that cite them were re-pinned by
  reading the branch tree, not by arithmetic, and this record's own coordinates were read off it after the
  change. See the sweep numbers in the commit note.
- What remains as a *decision*, not as research: the static client is now fully specified (public, one redirect
  URI, fixed-port-stable path, four scopes, no secret), so the only open question is who creates its row. Option
  (ج) - an admin-gated registration route - is the shape that keeps the CUBI API layer in the path; the
  alternative is an operator insert into `oauth_clients`, which the safety rules in this repository forbid
  bypassing the API for. Estimated **≈ 0.15 d** for whichever route the owner picks, plus **≈ 0.1 d** for the
  packaging witness (the 63 ids listed through a hosted row), which the static client unblocks. Unit 2 and unit 3
  together spent **≈ 0.3 working days**. **Line total after this record: ≈ 0.25 working days.**



## Delivery record — §12's refusal gets a way through it: an owner-gated connector registration (2026-12-24)

- The owner decision on 2026-12-24 was option (ج): build the administrator-gated route rather than insert a row
  into `oauth_clients`. The second was not merely inconvenient — the safety rules in this repository forbid
  reaching the data behind the API layer, so a hand-inserted client would have been an untraceable row with no
  proposal, no audit entry and no read-back. Everything below goes through the same service the HTTP transport
  already uses.
- The route: `POST /api/oauth/admin/register` (`oauth_authorization.py:55`), dispatched at
  `oauth_routes.py:147` and answered by `_admin_register` (`:391`). It is deliberately **not** RFC 7591 and
  deliberately **absent from the discovery document** (`tests/test_oauth_routes.py:1098`): that document tells an
  anonymous connector what it may call, and this route answers only to a signed-in platform owner, so naming it
  there would buy nothing and advertise something.
- Policy on the service (`oauth_authorization.py:517`) so any future surface inherits it rather than re-deciding
  it: a live CUBI session (`_require_live_session`), the repository's own ownership test
  (`:554` → `application/authorization.py:359`, no new role invented), a closed redirect set whose only permitted
  value is the callback measured off the wire in the previous record (`:63`), grants pinned to
  `authorization_code` + `refresh_token`, unknown scope refused (`:586` bounds a pinned id to a shape rather than
  a length), and a client that stays public — `register_client` is called with `public=True` and the method raises
  **500** if a secret ever comes back (`:608`), checked rather than asserted so an `-O` run cannot silently turn a
  public connector into a credential-bearing one. A rejected caller writes nothing: the refusal happens before the
  store is touched, pinned by a leg that counts rows.
- Two rules belong to the transport and exist for hosted-connector reasons. The `/api/oauth/` namespace skips the
  edge browser-Origin gate (`deployment/production_web.py`) because a native connector posts a code exchange with
  no Origin at all, so the double-submit CSRF token is required here before anything is written
  (`oauth_routes.py:430`); and an anonymous caller is answered **401** (`:422`) rather than a 403 that reads like
  a permissions problem, because the difference matters to a human whose tab expired.
- One quiet trap, found by reading the transport rather than by guessing: every other endpoint in this family
  flattens a JSON array to its first element, so a `redirect_uris` array reaching the allowlist check would have
  been checked on one entry and registered from one entry, silently. This route re-reads its body
  (`oauth_routes.py:520`, with the delimited form-field reading in `:549`) so an array that contains one
  off-allowlist target fails outright and names the offender (`oauth_authorization.py:565`) —
  `tests/test_oauth_routes.py:964` is the leg that would pass a narrower client than the caller described.
- The closed switch stays closed and is not quietly reopened by the new path: `tests/test_oauth_routes.py:1067`
  runs the operator call (**201**) and the blind dynamic call (**403**) against the *same* deployment, and
  `oauth_routes.py:359` remains the only thing that governs the anonymous one. `CUBI_OAUTH_DYNAMIC_REGISTRATION`
  was not set anywhere, and the public host keeps registration off.
- **29 legs** for the new surface: ten at the service (`tests/test_oauth_authorization.py:912`) — including a
  pinned id that already exists being refused rather than updated, and one that walks the whole flow with a
  registered client redeeming a code from a *different* loopback port, which is the property that makes a static
  client usable — and twelve at the boundary (`tests/test_oauth_routes.py:852`), plus the namespace and
  secret-leak classes extended to the new path. **150 collected / passed** across the two OAuth modules and
  **337 passed** across the thirteen OAuth and connector modules. Four unrelated collection errors in
  `tests/integration/*` (missing `shared` module, missing `tools/index_v26_references.py`) predate this branch and
  are not in the tracked CI legs.
- Citation hygiene: the two source edits shift every later line in their files
  (`+120` in `oauth_authorization.py`, `+110` in `oauth_routes.py`), so the records that cite them — including
  item 14 in `docs/integrations/qoder-plugin/QODER-CONNECTION.md:726` and the record above — were re-pinned by
  reading content off this branch rather than by arithmetic. Sweep numbers are in the commit note.
- The loopback proof of the whole chain ran the same day, over real HTTP against the real `ProductionWebApp` on
  `127.0.0.1` with a throwaway SQLite store and two throwaway accounts: owner signs in at `POST /api/session` →
  administrator route returns **201** with no `client_secret` member → consent page → approval → the code is
  received on a loopback callback → exchange with **no secret** → refresh rotates → the bearer opens an MCP
  session whose `tools/list` answers **63 tools**, matching the 63 capabilities that process registered. The
  cookie-only request stays **401**, `introspect` stays a confidential-client power
  (`oauth_authorization.py:1017`), and revocation goes through the API (`{"revoked": true}`, then **401** on a
  fresh handshake). Port 52425 was already held by the running host, so the flow completed through RFC 8252
  port matching rather than by moving the allowlist; and with no project in scope the same bearer sees **0**
  tools (`mcp_server.py:251`), which is the visibility rule, not the static-client path failing.
- What remains for the witness is a *deployment to call it on*: a platform-owner session on the served origin,
  which is an account question rather than a code one. The repository seeds no owner and self-registration
  yields a non-owner, and because the CSRF cookie is readable by design an owner already signed in on that
  origin can register the connector with one same-origin call from their own tab — no credential passing
  through this machine. Spent on this record: **≈ 0.55 working days** (≈ 0.35 for the route, ≈ 0.2 for the
  loopback witness). **Line total after this record: ≈ 0.8 working days.**
- **2026-12-24, the framing switch governs its first byte.** The stdio rows were re-measured after the
  connector documents landed, and the switch had a gap that only the wire could show: with
  `CUBI_MCP_STDIO_FRAMING=content-length` the loop answered `initialize` as `{"jsonrpc"…}
` and only the
  *next* message as `Content-Length: 96

{…}` — one deployment, two framings on one pipe. The cause is
  lazy composition rather than the writer: `main` handed the loop two factories and no config
  (`mcp_server_cli.py:503`), so the handshake was answered from `MCPServer.run_mcp_server`'s default
  `MCPServerConfig()`, and the environment-built config only replaced it once a request resolved a caller
  (`mcp_server.py:232`). Nothing was broken by it — a `Content-Length` reader skips a stray line, which is how
  every local probe stayed green — but the switch did not mean what it said. Fix: `main` now reads the
  environment through `_stdio_framing_from_env` (`mcp_server_cli.py:524`) and hands a framing-only config to
  the loop, while `_compose_identity` reads it through the same function so the two cannot diverge. Two
  consequences are pinned rather than assumed: the config carries framing only (`project_id`/`credential`
  stay `None` until the bundle answers, so no scope rides in on a formatting decision), and an unknown value
  now refuses the **spawn** instead of the first request — a loud process exit is diagnosable where a
  handshake that never finishes is just a wall.
- Tests: `tests/test_mcp_server_lazy_composition.py` **19 → 22** legs — `:580` that `main` hands the framing to
  the loop before anything composes (and hands nothing else), `:609` that the default stays newline-delimited,
  `:622` that a typo refuses the spawn without entering the loop. The thirteen OAuth and connector modules:
  **340 passed** (337 before this branch), and on the wire the first reply is now `Content-Length: 183

{…}`
  when the switch is on. Citation hygiene: `mcp_server_cli.py` grew 25 lines **below** its cited anchors, so only
  the citations inside `main` moved — `:490/:495/:498` re-pinned to `:495/:500/:503` by reading the file, and
  `QODER-CONNECTION.md` carries the two re-pinned `:503` links.
- Same day, on the host rather than in the repository: the served checkout the plugin resolves
  (`D:/CUBI/Documents/GitHub/cubi-served-main`) was eleven commits behind main and predated this framing
  entirely, which is why both stdio rows sat at `did not finish connecting within 30000ms`. After the
  owner-authorized `git merge --ff-only origin/main` (clean tree, detached head, no other worktree touched),
  the launch `.mcp.json` declares answers `initialize` on one line at **t+0.91–1.18 s**, `cubi-gateway` and
  `cubi-gateway-live` both report **`ready`** on retry, and a bearer minted through the operator route drives
  the same pipe to **63 tools** — the identical name set the loopback HTTP witness recorded. Two honest numbers
  came out of the same runs: the first `tools/list` pays the whole platform composition
  (**57 s, 63 s, 85 s** cold on this machine), and a plugin row launched with the empty env the manifest
  declares still lists **0** tools, because it has no `CUBI_MCP_DB`, no `CUBI_MCP_PROJECT` and no bearer.
  Spent on this record: **≈ 0.15 working days** (≈ 0.1 for the unit, ≈ 0.05 for the host re-measurement).
  **Line total after this record: ≈ 0.95 working days.**
- **2026-12-24, the catalog stopped importing what a listing never opens.** The framing unit moved the
  handshake off the cost path, but the first request that needs a capability still paid for the whole platform
  in one go while the host waited — **57–85 s** recorded cold on the served host against a **30 000 ms**
  connect window. Before choosing between a warm thread and a persisted catalog the cost got a shape, and the
  shape was not what the prose assumed: the child's whole `-X importtime` census is **7.9 s**, so the wall
  lives in composition executing, and an `__import__` spy named four module-scope library pulls inside it.
  `openpyxl` arrives through `src/construction_pm/resources/__init__.py:22` → `xlsx_io.py` (**3.01 s**
  standalone); `openpyxl` a second time through `ai_action_coaching_tools.py:80` → `importing/__init__.py:9`
  → `excel_fidelity.py`; `psycopg` twice more, through `form_builder_api.py:68` → `form_builder_repository.py`
  (**2.13 s** alone, **2.99 s** with `psycopg.rows`) and through `http/production_composition.py:186` →
  `summarize_postgres.py`. None of the four is needed to *describe* a capability: a `tools/list` reply is
  names and schemas, and a spreadsheet library and a database driver only matter once a tool actually runs.
- Fix — the import moved to where the work is, not the other way round. `export_resources_xlsx` imports
  `Workbook` inside the function (`resources/xlsx_io.py:13`) and `import_assignment_rows_xlsx` imports
  `load_workbook` (`resources/xlsx_io.py:35`), each with the measurement that justifies it next to it.
  `importing/excel_fidelity.py` keeps the annotations readable through `if TYPE_CHECKING:`
  (`importing/excel_fidelity.py:16`) and reaches the library through `_load_workbook()`
  (`importing/excel_fidelity.py:20`, first call `importing/excel_fidelity.py:187`), re-raising the original
  "openpyxl is required for Excel import" hint so the absence message a user sees did not change.
  `form_builder_repository.py` replaced its module-scope `dict_row` with a cached accessor
  (`form_builder_repository.py:22`, sole call site `form_builder_repository.py:1010`). `summarize_postgres.py`
  asks `importlib.util.find_spec("psycopg")` through `_driver_available()` (`summarize_postgres.py:47`,
  guard `summarize_postgres.py:150`) instead of importing the driver, so the store can be *named* at import
  time by `http/production_composition.py:186` without the driver being loaded; that file was kept exactly
  600 lines and its cited anchors were re-read off the tree, so no document citation moved.
- Measured with the same mechanism on both sides: two fresh copies per state (one exported from `HEAD`, one
  from the working tree), `__pycache__` excluded from both so neither starts with bytecode, one process per
  pass against a throwaway SQLite file. Cold first process **34.99 s and 31.14 s → 16.23 s and 16.35 s**,
  **63** capabilities registered in every run, and the heavy families reported as
  `['et_xmlfile', 'openpyxl', 'psycopg']` before against `none` after. Warm repeats **9.47 s and 13.09 s →
  8.17 s and 8.79 s** — which says the saving is mostly *reading and compiling* two large libraries the first
  time, and that the floor under the catalog is the platform's own composition. On the wire, same seed flow
  as the operator-route proof: `initialize` at **t+1.33 s**, the first authenticated `tools/list` at
  **t+8.20 s** with **63 tools**, the second listing **0.05 s** later, exit **0**, **12/12 GREEN**.
- One instrument correction is part of this record because it changed a number the line had been carrying.
  The first wire reading of the session said ~52 s for work the same child did in ~6 s: the witness sent
  `notifications/initialized` through the same helper that waits for a reply line, and a notification never
  draws one, so the figure was a client-side timeout rather than a pipe latency. The helper now separates
  fire-and-forget from a request that expects an answer, and every wire number above came from that version.
- Tests: `tests/test_mcp_server_lazy_composition.py` **22 → 26** legs — `:652` composes in a fresh process
  and asserts `openpyxl`, `et_xmlfile`, `psycopg` and `psycopg2` are absent from `sys.modules` with **63**
  capabilities registered, `:685` that naming the summary store does not import the driver, `:714` that the
  Excel hint still fires with its `__cause__` when the library is missing, `:731` that the row-factory helper
  resolves and that its `ModuleNotFoundError` path returns the sentinel. `tests/test_summarize_postgres.py`
  gained `:724` — the store refuses with `POSTGRES_DRIVER_UNAVAILABLE` before it is half-wired — and its skip
  condition now reads the helper at `:226`. Verification on this tree: **26 passed** in the composition
  module, **16 passed / 3 skipped** in the Postgres summary module, **145 passed** across the batch that
  exercises the four touched modules (resources, Excel fidelity, form-builder operational, xlsx codec and
  export), **40 passed / 5 skipped** across the migration-parity and architecture-guard batch, and **344
  passed** across the thirteen OAuth and connector modules — the same count the framing record landed with.
  Citation hygiene: 515 doc citations checked, the five known misses all of them historical coordinates that
  an earlier record names as *moved from* rather than as a live line; the 194 anchor expectations of this
  slice, including its own 21 new ones, resolved with **0** mismatches.
- What this unit deliberately did *not* build is the warm thread, and the numbers are the reason: the worst
  cold process composes in **16.4 s** and the wire answers the first listing in **8.2 s**, both inside the
  host's **30 000 ms** window, while a background thread would compose a platform the host may never call and
  would need a second lifecycle to test. The lever that stays on the shelf is a persisted catalog snapshot —
  `tools/list` answering from a stored manifest without importing the handlers — for the day a served-host
  cold start exceeds the window anyway. That re-measurement is the served checkout's to make, and this
  machine cannot reproduce its cold end honestly: extracting a copy has already read its files once.
  Spent on this record: **≈ 0.35 working days** (≈ 0.15 attribution and instruments, ≈ 0.2 the unit and its
  legs). **Line total after this record: ≈ 1.30 working days.** No engineering item is left on the line; the
  hosted owner-session witness (**≈ 0.15 working days**) waits on an account, not on code.

## Citation drift note — 63841-S3 audit (2026-12-29)

- The S3 audit of the CUBI AI surface re-checked this register's live line citations against
  `main` at `f42ec8ede` and found three drifted ones in `http/project_lifecycle_routes.py`.
  They are historical coordinates of earlier trees; the facts they argued still hold, the
  numbers do not. Recorded rather than silently rewritten, per the register's own convention:
  - the schedule-register entry citing "`:11131` on the turn door": at this head 11131 sits
    inside the p6 code-assignment POST handler; the turn door's `str`-revision refusal is at
    **11252-11254** (handler opens 11208).
  - the same entry citing "`:11319` on the execute door": 11319 at this head falls inside the
    **turn** handler; the `/ai/actions/` dispatch opens at **11370**.
  - the risk entry citing "`_risk_reply` (`http/project_lifecycle_routes.py:6775-6786`)": the
    def is at **6809** at this head (+34 drift).
- Forward warning for the provider-router PR on this branch: it inserts the
  `/ai/provider/status` + `/ai/provider/chat` handlers at ~11214 of the same file
  (+201 lines, verified by `git diff --stat`), so every coordinate at or after the turn door
  shifts again on the merge base. Prefer function-name anchors (`_risk_reply`, the
  `/ai/assistant/turn` path check) over bare line numbers in new records.
