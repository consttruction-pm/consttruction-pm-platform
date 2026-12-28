# CUBI Unified Assistant & Desktop Execution Roadmap

**Date:** 2026-12-08
**Baseline SHA:** `c828d6acd` (origin/main)
**Status:** DRAFT — awaiting owner approval
**Authority:** Owner Master Directive 2026-12-08

---

## Executive Summary

This roadmap consolidates all AI assistant, desktop application, external host connectivity, and knowledge hub work into a single execution plan. It supersedes all prior fragmented plans and aligns with Principle 13 (no local/remote model runtime for the internal assistant).

**Seven stages, ordered by priority and dependency:**

| Stage | Title | Priority | Status | Key PRs/Issues |
|-------|-------|----------|--------|----------------|
| 0 | Fix contradictions + cleanup legacy | P0 | IN_PROGRESS | #2304, #2203 |
| 1 | Complete security & permissions | P0 | NOT_STARTED | #2125, #1530 |
| 2 | Complete internal CUBI assistant | P0 | NOT_STARTED | #2125, #2090 |
| 3 | Unify Tool Registry & Capability Gateway | P1 | NOT_STARTED | #2201, #2202 |
| 4 | Prepare external host connectivity | P1 | NOT_STARTED | #2196, #2200, #2197 |
| 5 | Standalone Windows application | P1/P2 | NOT_STARTED | #1670, #1678 |
| 6 | Complete Knowledge Hub | P2 | NOT_STARTED | #2204, #2025 |

---

## Part A: Actual Status Register

### A.1 Internal AI Assistant

| Capability | Status | Evidence | Notes |
|------------|--------|----------|-------|
| Provider abstraction | LEGACY_TO_RETIRE | `ai_assistant_orchestration.py:49-238` | `AIChatProvider` Protocol + `OpenAICompatibleChatProvider`; violates Principle 13 |
| Turn orchestrator | WIRED_READ | `ai_assistant_orchestration.py:241-385` | Single-turn; builds system prompt with tool schemas, calls provider, validates JSON |
| Tool: `activity.create` | WIRED_WRITE | `ai_action_activity_tools.py:197-400` | Requires approval, validates WBS scope, idempotent |
| Tool: `project.plan.create` | WIRED_WRITE (preview only) | `ai_action_project_plan_tools.py:208-544` | Full project plan; not mounted in production composition |
| AI action permission | WIRED_WRITE | `ai_action_boundary.py:99-126` | Default-deny; exact-match on subject+tenant+project+domain+operation+tool |
| AI action approval policy | WIRED_WRITE | `ai_action_boundary.py:160-176` | Controls self-approval; can require distinct approver |
| AI action audit | WIRED_WRITE | `ai_action_runtime.py:224-237,402-431` | Append-only INSERT; no SQL-level immutability trigger |
| Production mounting | NOT_ACTIVE | `production_runtime.py:336-363` | `ProductionRuntime._build()` does NOT pass AI deps; assistant disabled in production |
| Preview mounting | LIVE_VERIFIED | `preview/runtime.py:1737-1776` | Preview runtime mounts full AI stack when `CUBI_AI_ENABLED=true` |
| Composition layer | WIRED_READ | `production_composition.py:217-293` | Provider + runtime wiring exists but not reached from production |
| Knowledge assistant | LIVE_VERIFIED | `knowledge/` (20 files) | Provider-free, rule-based, BM25 search, multilingual, 3 modes |
| Capability Registry | NOT_IMPLEMENTED | — | No dedicated registry; tools stored in `AIActionRuntime.tools` dict |
| Workbench | NOT_IMPLEMENTED | — | `ai_workbench/` does not exist in source; only in branch names and docs |

### A.1b: Contradiction Detail

The provider code (`OpenAICompatibleChatProvider`) is:
- **Imported** in `production_composition.py:82` and `preview/runtime.py:32`
- **Instantiated** via `from_environment()` in `production_composition.py:221` and `preview/runtime.py:1740`
- **NOT reached** in production because `ProductionRuntime._build()` passes `environment={}` (no `CUBI_AI_ENABLED`)
- **Active** only in preview runtime when `CUBI_AI_ENABLED=true`

The architecture guard (`tests/knowledge/test_architecture.py:29`) checks for "ollama" string but only in `knowledge/*.py` — it cannot see the provider code in the parent package.

### A.2 External Host Connectivity

| Capability | Status | Evidence | Notes |
|------------|--------|----------|-------|
| MCP server | NOT_IMPLEMENTED | — | No MCP server in codebase |
| Qoder plugin | PLANNED | #2198, #2199 | Blueprint + package draft |
| ChatGPT plugin | PLANNED | #2200 | Feasibility issue only |
| Capability Gateway | PARTIAL | #2202 | Core draft exists |
| OAuth for external hosts | NOT_IMPLEMENTED | — | No OAuth implementation |

### A.3 Desktop Application

| Capability | Status | Evidence | Notes |
|------------|--------|----------|-------|
| Standalone Windows app | NOT_IMPLEMENTED | — | Issues #1670, #1678 exist |
| Shared Core integration | LIVE_VERIFIED | `src/construction_pm/deployment/production_runtime.py` | Core exists |
| Offline mode | PLANNED | `docs/roadmap/STAGE_33_4_OFFLINE_*.md` | Design docs exist |
| Sync protocol | PLANNED | `docs/roadmap/STAGE_33_4_SYNC_*.md` | Design docs exist |

### A.4 Knowledge Hub

| Capability | Status | Evidence | Notes |
|------------|--------|----------|-------|
| Knowledge base schema | WIRED_WRITE | `src/construction_pm/knowledge/` | Tables exist |
| Versioned knowledge | PARTIAL | #1729 | Migration draft |
| Citation system | PARTIAL | #2206 | Draft PR |
| Federated sync | PLANNED | #2025 | Issue only |
| Legacy DB recovery | BLOCKED | #2204 | Supabase migration needed |

### A.5 Security & Permissions

| Capability | Status | Evidence | Notes |
|------------|--------|----------|-------|
| AI action permission (per-tool) | LIVE_VERIFIED | `ai_action_boundary.py:99-126` | Default-deny; exact-match grant records |
| AI action approval policy | LIVE_VERIFIED | `ai_action_boundary.py:160-176` | Self-approval control |
| Module Access gate | NOT_IMPLEMENTED | — | `privilege_gates.py` does not exist; no module-level gate for AI routes |
| Knowledge route auth | WIRED_READ | `knowledge/http_routes.py` | Uses `Permission.KNOWLEDGE_READ/CONTRIBUTE`; no module gate |
| Audit immutability (SQL) | MISSING | — | All audit tables are INSERT-only by convention; no DB-level PREVENT UPDATE/DELETE triggers |
| Domain read-back (`activity.create`) | WIRED_WRITE | `ai_action_activity_tools.py:270` | `validate_scope` checks WBS reference exists |
| Tenant/Project domain control | WIRED_WRITE | `ai_action_boundary.py:99-126` | Exact-match includes tenant_id + project_id |
| Revocation immediate effect | NOT_AUDITED | — | Permission grants are checked per-request; revocation path not verified |

---

## Part B: Dependency Map

```
Stage 0 (contradictions) ──┐
                            ├─→ Stage 1 (security) ──→ Stage 2 (internal assistant)
                            │                              │
                            │                              ├─→ Stage 3 (registry/gateway)
                            │                              │         │
                            │                              │         ├─→ Stage 4 (external hosts)
                            │                              │         │
                            │                              │         └─→ Stage 5 (desktop)
                            │                              │
                            │                              └─→ Stage 6 (knowledge hub)
                            │
                            └─→ [all stages depend on clean architecture]
```

**Critical dependencies:**
- Stage 1 cannot start until Stage 0 resolves the Principle 13 contradiction
- Stage 2 cannot start until Stage 1 completes security fixes
- Stage 3 cannot start until Stage 2 completes the internal assistant
- Stage 4 cannot start until Stage 3 completes the capability registry
- Stage 5 can proceed in parallel with Stage 4 after Stage 2
- Stage 6 can proceed in parallel after Stage 2

---

## Part C: Prioritized Work Items

### Stage 0: Fix Contradictions + Cleanup Legacy (P0)

**Owner:** farmj22002-droid (Hasan)
**Dependencies:** None
**Files:** `docs/architecture/*.md`, `src/construction_pm/deployment/production_runtime.py`, `tests/knowledge/test_architecture.py`

#### Work Item 0.1: Reconcile Principle 13 contradiction
- **Priority:** P0
- **Status:** IN_PROGRESS
- **PR:** #2304 (Draft)
- **Deliverable:** Decision record documenting contradiction and resolution options
- **Acceptance criteria:** Owner selects Option A/B/C
- **Tests:** N/A (docs only)
- **Evidence:** PR #2304
- **Effort:** 0.5 day (doc written, awaiting decision)

#### Work Item 0.2: Remove provider code from production runtime
- **Priority:** P0
- **Status:** BLOCKED (awaiting 0.1 decision)
- **Dependencies:** 0.1
- **Files:** `src/construction_pm/deployment/production_runtime.py:38,1007`
- **Deliverable:** Remove `OpenAICompatibleChatProvider` import and instantiation
- **Acceptance criteria:** No provider imports in production code
- **Tests:** Expand `test_architecture.py` to scan entire `src/construction_pm/` tree
- **Evidence:** pytest pass, CI green
- **Effort:** 1 day

#### Work Item 0.3: Expand CI architecture guard
- **Priority:** P0
- **Status:** BLOCKED (awaiting 0.2)
- **Dependencies:** 0.2
- **Files:** `tests/knowledge/test_architecture.py:21-37`
- **Deliverable:** Guard scans entire `src/construction_pm/` for provider tokens
- **Acceptance criteria:** Guard catches provider imports in any subpackage
- **Tests:** Add test case that reintroduces provider import, verify guard fails
- **Evidence:** pytest pass
- **Effort:** 0.5 day

#### Work Item 0.4: Clean up legacy commands and docs
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 0.1
- **Files:** `AGENTS.md`, `docs/architecture/*.md`, `docs/ideas/README.md`
- **Deliverable:** Mark superseded docs with `SUPERSEDED` label, remove contradictory active commands
- **Acceptance criteria:** No active commands contradict Principle 13
- **Tests:** Manual review
- **Evidence:** List of marked docs
- **Effort:** 1 day

### Stage 1: Complete Security & Permissions (P0)

**Owner:** farmj22002-droid (Hasan)
**Dependencies:** Stage 0
**Files:** `src/construction_pm/ai_action_boundary.py`, `src/construction_pm/ai_action_runtime.py`, `src/construction_pm/knowledge/http_routes.py`, `src/construction_pm/deployment/migrations.py`

#### Work Item 1.1: Verify AI route authorization coverage
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 0.2
- **Files:** `src/construction_pm/http/project_lifecycle_routes.py`, `src/construction_pm/ai_action_boundary.py`
- **Deliverable:** Verify all AI routes go through permission check; document any gaps
- **Acceptance criteria:** Every AI endpoint checks `AIToolPermissionAdapter.allowed()` before execution
- **Tests:** Add negative test for unauthorized access
- **Evidence:** pytest pass
- **Effort:** 1 day

#### Work Item 1.2: Add SQL-level immutability triggers for audit tables
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 0.2
- **Files:** `src/construction_pm/deployment/migrations.py`, `src/construction_pm/ai_action_runtime.py`
- **Deliverable:** PostgreSQL trigger prevents UPDATE/DELETE on `ai_action_audit_events`
- **Acceptance criteria:** Attempting to modify audit log raises error
- **Tests:** Add test for immutability
- **Evidence:** pytest pass
- **Effort:** 1 day

#### Work Item 1.3: Verify revocation immediate effect
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 1.1
- **Files:** `src/construction_pm/ai_action_boundary.py`
- **Deliverable:** Verify permission grants are checked per-request (not cached)
- **Acceptance criteria:** Revoking a grant immediately blocks subsequent requests
- **Tests:** Add test for revocation
- **Evidence:** pytest pass
- **Effort:** 0.5 day

#### Work Item 1.4: Expand architecture guard to cover all AI code
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 0.3
- **Files:** `tests/knowledge/test_architecture.py`
- **Deliverable:** Guard scans entire `src/construction_pm/` for provider tokens
- **Acceptance criteria:** Guard catches provider imports in any subpackage
- **Tests:** Add test that reintroduces provider import, verify guard fails
- **Evidence:** pytest pass
- **Effort:** 0.5 day

### Stage 2: Complete Internal CUBI Assistant (P0)

**Owner:** farmj22002-droid (Hasan)
**Dependencies:** Stage 1
**Files:** `src/construction_pm/ai_assistant_orchestration.py`, `src/construction_pm/ai_action_runtime.py`, `src/construction_pm/ai_action_*_tools.py`

#### Work Item 2.1: Replace provider with deterministic orchestrator
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 0.2, 1.4
- **Files:** `src/construction_pm/ai_assistant_orchestration.py`
- **Deliverable:** Replace `AIChatProvider` + `OpenAICompatibleChatProvider` with deterministic command parser that doesn't require external model
- **Acceptance criteria:** Assistant can parse structured commands, discover tools, execute without external model; OR assistant is disabled until provider-free alternative is built
- **Tests:** Integration tests for command flow
- **Evidence:** pytest pass, manual demo
- **Effort:** 5 days

**Design decision required:** Should the assistant use:
- (a) Structured command parsing (user types `/activity.create ...`)?
- (b) Natural language with keyword extraction (no LLM)?
- (c) Form-based UI only (no text input)?
- (d) Disable assistant entirely until a provider-free NLP solution is available?

#### Work Item 2.2: Mount AI assistant in production runtime
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 2.1
- **Files:** `src/construction_pm/deployment/production_runtime.py`
- **Deliverable:** `ProductionRuntime._build()` passes AI dependencies to `build_project_lifecycle_wsgi_app()`
- **Acceptance criteria:** AI assistant active in production when `CUBI_AI_ENABLED=true`
- **Tests:** Integration test for production composition
- **Evidence:** pytest pass, Vercel deployment test
- **Effort:** 1 day

#### Work Item 2.3: Mount `project.plan.create` in production
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 2.2
- **Files:** `src/construction_pm/http/production_composition.py`
- **Deliverable:** Production composition builds both tools (currently only `activity.create`)
- **Acceptance criteria:** Both tools available in production
- **Tests:** Integration test
- **Evidence:** pytest pass
- **Effort:** 0.5 day

#### Work Item 2.4: Expand tool catalog
- **Priority:** P0
- **Status:** NOT_STARTED
- **Dependencies:** 2.2
- **Files:** `src/construction_pm/ai_action_*_tools.py`
- **Deliverable:** Add tools for: read project, read WBS, manage relations, read calendar, read baseline, analyze schedule, check progress, check resources, check cost/EVM, analyze risk
- **Acceptance criteria:** All Engineering operations accessible via assistant
- **Tests:** Unit tests for each tool
- **Evidence:** pytest pass
- **Effort:** 10 days

### Stage 3: Unify Tool Registry & Capability Gateway (P1)

**Owner:** farmj22002-droid (Hasan)
**Dependencies:** Stage 2
**Related PRs:** #2202 (draft)

#### Work Item 3.1: Implement Capability Registry
- **Priority:** P1
- **Status:** NOT_STARTED
- **Dependencies:** 2.1
- **Files:** `src/construction_pm/capability_registry/`
- **Deliverable:** Versioned registry of all tools with metadata (name, version, service, permission, domain, operation type, side effects, approval requirement, audit behavior)
- **Acceptance criteria:** All tools registered, registry queryable
- **Tests:** Unit tests for registry
- **Evidence:** pytest pass
- **Effort:** 3 days

#### Work Item 3.2: Review and rebase PR #2202
- **Priority:** P1
- **Status:** NOT_STARTED
- **Dependencies:** 3.1
- **PR:** #2202
- **Deliverable:** Rebase gateway core on Capability Registry
- **Acceptance criteria:** Gateway uses registry for tool discovery
- **Tests:** Integration tests
- **Evidence:** pytest pass, CI green
- **Effort:** 1 day

### Stage 4: Prepare External Host Connectivity (P1)

**Owner:** farmj22002-droid (Hasan)
**Dependencies:** Stage 3
**Related Issues:** #2196, #2200, #2197

#### Work Item 4.1: Implement MCP server
- **Priority:** P1
- **Status:** NOT_STARTED
- **Dependencies:** 3.1
- **Files:** `src/construction_pm/mcp_server/`
- **Deliverable:** MCP server exposing CUBI capabilities
- **Acceptance criteria:** MCP clients can discover and invoke tools
- **Tests:** Integration tests with MCP client
- **Evidence:** pytest pass, manual demo with Qoder
- **Effort:** 5 days

#### Work Item 4.2: Implement Qoder plugin
- **Priority:** P1
- **Status:** NOT_STARTED
- **Dependencies:** 4.1
- **PR:** #2199 (draft)
- **Deliverable:** Installable Qoder plugin package
- **Acceptance criteria:** Plugin installs in Qoder, exposes CUBI tools
- **Tests:** Manual installation test
- **Evidence:** Installation screenshot, tool invocation log
- **Effort:** 2 days

#### Work Item 4.3: Implement ChatGPT plugin adapter
- **Priority:** P1
- **Status:** NOT_STARTED
- **Dependencies:** 4.1
- **Deliverable:** ChatGPT plugin manifest + adapter
- **Acceptance criteria:** ChatGPT can invoke CUBI tools via plugin
- **Tests:** Manual test with ChatGPT
- **Evidence:** Conversation log
- **Effort:** 3 days

#### Work Item 4.4: Implement OAuth for external hosts
- **Priority:** P1
- **Status:** NOT_STARTED
- **Dependencies:** 4.1
- **Files:** `src/construction_pm/auth/oauth.py`
- **Deliverable:** OAuth flow for external host authentication
- **Acceptance criteria:** External hosts authenticate as real CUBI users
- **Tests:** Integration tests for OAuth flow
- **Evidence:** pytest pass
- **Effort:** 3 days

### Stage 5: Standalone Windows Application (P1/P2)

**Owner:** farmj22002-droid (Hasan)
**Dependencies:** Stage 2
**Related Issues:** #1670, #1678, #94

#### Work Item 5.1: Design Desktop architecture
- **Priority:** P1/P2
- **Status:** NOT_STARTED
- **Dependencies:** 2.1
- **Deliverable:** Architecture doc for Desktop app
- **Acceptance criteria:** Doc covers packaging, offline mode, sync, security
- **Tests:** N/A
- **Evidence:** Doc review
- **Effort:** 2 days

#### Work Item 5.2: Implement offline mode
- **Priority:** P2
- **Status:** NOT_STARTED
- **Dependencies:** 5.1
- **Files:** `src/construction_pm/offline/`
- **Deliverable:** Offline mutation queue + sync protocol
- **Acceptance criteria:** App works offline, syncs on reconnect
- **Tests:** Integration tests for sync
- **Evidence:** pytest pass
- **Effort:** 5 days

#### Work Item 5.3: Implement Windows packaging
- **Priority:** P2
- **Status:** NOT_STARTED
- **Dependencies:** 5.2
- **Deliverable:** Windows installer (MSI/EXE)
- **Acceptance criteria:** Installs without Python, runs standalone
- **Tests:** Manual installation test
- **Evidence:** Installation screenshot
- **Effort:** 3 days

### Stage 6: Complete Knowledge Hub (P2)

**Owner:** farmj22002-droid (Hasan)
**Dependencies:** Stage 2
**Related Issues:** #2204, #2025

#### Work Item 6.1: Complete legacy knowledge DB recovery
- **Priority:** P2
- **Status:** BLOCKED
- **Dependencies:** 2.1
- **Issue:** #2204
- **Deliverable:** Migrate legacy knowledge DB to Supabase
- **Acceptance criteria:** All knowledge records migrated
- **Tests:** Data integrity tests
- **Evidence:** Migration log
- **Effort:** 3 days

#### Work Item 6.2: Implement versioned knowledge
- **Priority:** P2
- **Status:** NOT_STARTED
- **Dependencies:** 6.1
- **PR:** #1729 (draft)
- **Deliverable:** Versioned knowledge schema
- **Acceptance criteria:** Knowledge has version, date, owner, approval status
- **Tests:** Unit tests
- **Evidence:** pytest pass
- **Effort:** 2 days

#### Work Item 6.3: Implement citation system
- **Priority:** P2
- **Status:** NOT_STARTED
- **Dependencies:** 6.2
- **PR:** #2206 (draft)
- **Deliverable:** Citation system for knowledge references
- **Acceptance criteria:** Assistant responses cite knowledge sources
- **Tests:** Unit tests
- **Evidence:** pytest pass
- **Effort:** 1 day

---

## Part D: Definition of Done

For each work item, "Done" means:

1. **Code complete:** All functionality implemented per acceptance criteria
2. **Tests pass:** All unit and integration tests pass locally
3. **CI green:** GitHub Actions CI passes on the PR
4. **Review complete:** At least one reviewer approves (or owner approves for owner's own PRs)
5. **Merged:** PR squash-merged into `main`
6. **Post-merge CI green:** CI passes on `main` after merge
7. **Evidence recorded:** SHA, PR URL, test results documented
8. **Roadmap updated:** Status changed to LIVE_VERIFIED or equivalent

**Not sufficient for "Done":**
- Code exists but tests fail
- Tests pass locally but CI fails
- PR open but not merged
- Feature works in isolation but breaks other features
- Docs updated but code not implemented

---

## Part E: Prevent Rework

### Existing PRs Mapped to Roadmap

| PR | Title | Roadmap Stage | Action |
|----|-------|---------------|--------|
| #2304 | AI principle reconciliation | Stage 0 | IN_PROGRESS — awaiting owner decision |
| #2203 | Native assistant runtime gap audit | Stage 0 | Review and incorporate findings |
| #2202 | AI gateway core | Stage 3 | Rebase on Capability Registry (3.1) |
| #2199 | Qoder plugin package | Stage 4 | Complete after MCP server (4.1) |
| #2198 | Qoder plugin blueprint | Stage 4 | Review and update |
| #2206 | Knowledge citations | Stage 6 | Complete after versioned knowledge (6.2) |
| #1729 | Knowledge base phase A | Stage 6 | Complete after legacy recovery (6.1) |

### Existing Issues Mapped to Roadmap

| Issue | Title | Roadmap Stage | Action |
|-------|-------|---------------|--------|
| #2125 | Complete AI Assistant V1 | Stage 2 | Primary reference |
| #2090 | AI Workbench | Stage 2 | Incorporate into 2.2 |
| #2201 | Unified AI Assistant Plugin Gateway | Stage 3 | Primary reference |
| #2200 | ChatGPT Plugin feasibility | Stage 4 | Primary reference |
| #2197 | Qoder Plugin | Stage 4 | Primary reference |
| #2196 | MCP connectivity | Stage 4 | Primary reference |
| #1670, #1678 | Desktop app | Stage 5 | Primary reference |
| #2204 | Legacy knowledge DB recovery | Stage 6 | Primary reference |
| #2025 | Federated Knowledge Network | Stage 6 | Future consideration |

### Deduplication Rules

1. **No new PR for existing work:** If a PR already exists for a capability, update it rather than creating a new one
2. **No new issue for existing work:** If an issue already exists, link it rather than creating a new one
3. **Continue from actual state:** If a PR is draft, continue from its current state rather than restarting
4. **Rebase before merge:** If a PR is behind `main`, rebase before merging

---

## Part F: Execution Sequence

### Immediate Actions (This Session)

1. **Complete Stage 0.1:** Await owner decision on PR #2304 (Option A/B/C)
2. **Start Stage 0.2:** Remove provider code (after 0.1 decision)
3. **Start Stage 0.3:** Expand CI guard (after 0.2)
4. **Start Stage 0.4:** Clean up legacy docs (after 0.1)

### Next Session

5. **Start Stage 1.1-1.5:** Security fixes (after Stage 0)
6. **Start Stage 2.1:** Provider-free orchestration (after Stage 1)

### Subsequent Sessions

7. **Continue Stages 2-6** in dependency order

---

## Part G: Risk Register

| Risk | Impact | Mitigation |
|------|--------|------------|
| Owner delays decision on 0.1 | Blocks all stages | Escalate decision request |
| Provider code has hidden dependencies | Breaks functionality during removal | Comprehensive dependency analysis before deletion |
| CI guard expansion breaks existing tests | Blocks Stage 0.3 | Fix tests before expanding guard |
| Stage 2 scope creep | Delays all subsequent stages | Strict adherence to acceptance criteria |
| External host API changes | Breaks Stage 4 integrations | Abstract host-specific logic in adapters |
| Desktop offline sync conflicts | Data loss during sync | Implement conflict resolution protocol |

---

## Part H: Success Metrics

At the end of this roadmap:

1. ✅ Principle 13 contradiction resolved
2. ✅ Provider code removed from production runtime
3. ✅ CI guard covers entire `src/construction_pm/` tree
4. ✅ All security gaps closed (Module Access gates, GATE_RULES, audit immutability, domain read-back)
5. ✅ Internal assistant fully operational (provider-free)
6. ✅ Capability Registry complete and versioned
7. ✅ MCP server operational
8. ✅ Qoder plugin installable and functional
9. ✅ ChatGPT plugin operational
10. ✅ Desktop app installable on Windows
11. ✅ Knowledge Hub complete with versioning and citations
12. ✅ All tests pass, CI green
13. ✅ All PRs merged, all issues closed
14. ✅ Roadmap status matches actual code state

---

## Appendix: Contradiction Resolution Options

See PR #2304 for full details. Summary:

- **Option A (recommended):** Enforce Principle 13 strictly — delete provider code, amend V1 Requirements, expand CI guard
- **Option B (NOT recommended):** Amend Principle 13 to allow optional provider (contradicts owner directive)
- **Option C:** Retire provider code, keep V1 Requirements as historical record

**Owner decision required before proceeding with Stage 0.2+**

---

## References

- Owner Master Directive: attached 2026-12-08
- Principle 13: `docs/architecture/PRODUCT_PRINCIPLES.md:144`
- Baseline SHA: `c828d6acd` (origin/main at time of writing)
- PR #2304: https://github.com/consttruction-pm/consttruction-pm-platform/pull/2304
