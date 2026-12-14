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