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
`4d0ff59f6` (`resource.check_availability`). Not merged: merge waits for a
separate authorization.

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
- Status: `WIRED_WRITE` in both the preview and production compositions. The
  tool drafts a typed claim — `change`, `variation`, `notice` or `claim` —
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
- Remaining gap: the domain's submit/approve/reject transitions stay behind the
  change/claim workflow API and are deliberately not exposed as tools; a
  status-transition capability would be a separate future slice.

**Blockers and next dependency:** conversational turns need the provider key
(`CUBI_AI_ENABLED`) — the deterministic command path runs every tool without
it. Production/MCP wiring of the scenario service is #1989's integration.
Next capability by the approved priority: P1 `check_compliance` (dependent on
Project Checker #2370, which has not landed on main).

## Delivery record — `check_compliance` (2026-12-16)

**PR:** #2483 (`feat/ai-assistant-check-compliance`), tested SHA `43af247a8`,
branched from `45438e72a`. Not merged: merge waits for a separate authorization.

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
  both `project.read`, both composed in the three real compositions — the preview
  runtime, the production runtime and the stdio connector `mcp_server_cli` that
  the Qoder plugin launches. Server-side scope comes from the session and the
  permission from the policy on every invocation; a checker bound to a different
  connection than the transaction manager refuses at boot
  (`AI_ACTION_COMPLIANCE_TOOL_TRANSACTION_CONNECTION_MISMATCH`) rather than
  storing a report nobody can open.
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
  cases). GitHub Actions remains billing-blocked for this organization (every job
  reports 0 steps), so the local run above is the gate.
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

**Next capability by the approved priority:** P1 `identify_project_risks`
(canonical Risk API/register; observed facts kept separate from inferred
candidates).