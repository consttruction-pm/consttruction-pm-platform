---
name: cubi-capability-discovery
description: Discover which CUBI Engineering and Enterprise capabilities exist and what their real status is. Use when the user asks what CUBI can do, whether a feature is implemented, which MCP tools Qoder may call, or asks for a capability status, evidence, or gap list before any write.
---

# CUBI Capability Discovery

Use this skill to discover what CUBI Engineering and Enterprise capabilities are available, their status, and how to access them.

## When to use

- When the user asks "what can CUBI do?" or "what capabilities are available?"
- When the user wants to know if a specific feature is implemented
- When the user needs to understand the current state of CUBI modules
- Before attempting any operation to verify the capability is LIVE_VERIFIED or WIRED_*

## Safety rules that outrank a status claim

Open [rules/safety-and-authorization.md](${QODER_PLUGIN_ROOT}/rules/safety-and-authorization.md)
before proposing any write: the plugin host does not load `rules/` on its own. Never
report a PARTIAL, PLANNED or BLOCKED capability as live, never substitute a fixture for
missing data, and never route around a refusal.

## Capability status model

Every CUBI capability has one of these statuses:

| Status | Meaning |
|---|---|
| **LIVE_VERIFIED** | Complete real workflow proven on named runtime with end-to-end tests |
| **WIRED_READ** | Canonical read path is connected and tested |
| **WIRED_WRITE** | Canonical write path with proposal/approval is connected and tested |
| **PARTIAL** | Some canonical pieces exist; full workflow is incomplete |
| **PLANNED** | Design exists; canonical implementation not proven |
| **BLOCKED** | Required service or dependency is absent |

## Engineering capabilities (Stage 1.5 COMPLETE)

### Project and WBS
- `project.plan.create` — WIRED_WRITE — Create project plan with activities and relationships
- `activity.create` — WIRED_WRITE — Create activity with WBS assignment
- `activity.update` — WIRED_WRITE — Update activity properties
- `activity.delete` — WIRED_WRITE — Delete activity
- `wbs.tree` — WIRED_READ — Read WBS hierarchy

### Relationships and Dependencies
- `relationship.create` — WIRED_WRITE — Create FS/SS/FF/SF relationships
- `relationship.update` — WIRED_WRITE — Update relationship properties
- `relationship.delete` — WIRED_WRITE — Delete relationship

### Calendar and Data Date
- `activity.calendar.assign` — WIRED_WRITE — Assign calendar to activity
- `calendar.read` — WIRED_READ — Read calendar configuration
- `calendar.working_days.update` — WIRED_WRITE — Update working days
- `project.data_date.read` — WIRED_READ — Read project data date
- `project.data_date.update` — WIRED_WRITE — Update project data date

### Baseline and Change Management
- `baseline.capture` — WIRED_WRITE — Create baseline snapshot
- `baseline.variance` — WIRED_READ — Compare current vs baseline
- `global_change.preview` — WIRED_READ — Preview global change impact
- `global_change.execute` — WIRED_WRITE — Apply global change with approval
- `change.history.read` — WIRED_READ — Read change history

### Resources and Capacity
- `resource.assignment.create` — WIRED_WRITE — Assign resource to activity
- `resource.capacity` — WIRED_READ — Read resource capacity and allocation
- `resource.leveling` — WIRED_READ — Read resource leveling results

### Cost and EVM
- `evm.summary` — WIRED_READ — Read earned value metrics (CPI, SPI, EAC)

### Schedule Analysis
- `schedule.critical_path` — WIRED_READ — Read critical path activities

### Management Reporting
- `management.report` — WIRED_READ — Aggregated management report with real data

## How to verify capability status

1. Check the roadmap: `docs/roadmap/CUBI_MASTER_PRODUCT_COMPLETION_ROADMAP.md`
2. Check the implementation ledger: `docs/ai-workbench/IMPLEMENTATION_STATUS.md`
3. Check the test coverage: `tests/test_ai_action_*.py`
4. Verify on Preview: https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app

## Hard prohibitions

- Do not claim a capability is live without checking the roadmap and tests
- Do not invent API endpoints or credentials
- Do not create duplicate calculation engines
- Do not connect directly to databases
- Do not use mock or fixture data as evidence of live functionality

## Evidence requirements

Every capability claim must cite:
- Source file path and line number
- Test file and test name
- Runtime (Preview or Production)
- SHA where verified
- Browser evidence (if applicable)
