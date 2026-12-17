# CUBI Engineering & Enterprise Assistant — Qoder Plugin Build Blueprint

**Status:** Initial implementation blueprint; not a claim of plugin completion  
**Owner direction:** 2026-11-30  
**Tracking:** [Issue #2197](https://github.com/consttruction-pm/consttruction-pm-platform/issues/2197)  
**Plugin display name:** CUBI Engineering & Enterprise Assistant  
**Plugin ID:** `cubi-engineering-enterprise-assistant`  
**Target host:** Qoder Plugin / App Plugin  
**Build branch:** `feat/qoder-cubi-plugin-foundation`

## 1. Product intent

Deliver one final Qoder plugin that acts as a permission-aware operational assistant over the complete available CUBI Engineering and CUBI Enterprise capability surfaces. It must support real project lifecycle operations, analysis, authoritative schedule/calculation scenarios, reporting, and controlled changes—not merely conversational explanations.

The plugin is a host adapter and user experience. It is not a second CUBI product, project database, calculation engine, authorization authority, approval engine, importer, resource leveler, risk engine, or reporting backend.

## 2. Repository audit findings and mandatory reuse

The repository already defines a binding CUBI-owned assistant architecture in:

- `docs/architecture/AI_ASSISTANT_V1_MINIMUM_STANDARD_AND_GAP_EXECUTION.md`
- `docs/ai-workbench/ARCHITECTURE.md`
- `docs/ai-workbench/COMMAND_CONTRACT.md`
- `docs/ai-workbench/API_AND_PERSISTENCE.md`
- `docs/ai-workbench/SECURITY_AND_AUTHORIZATION.md`
- `docs/ai-workbench/DECISION_APPROVAL_EXECUTION_SPEC.md`
- `docs/ai-workbench/SCHEDULE_SCENARIO_STUDIO_SPEC.md`
- `docs/ai-workbench/PROJECT_IMPORT_STAGING_SPEC.md`
- `docs/ai-workbench/STUDIO_CAPABILITY_MATRIX.md`
- `docs/ai-workbench/IMPLEMENTATION_STATUS.md`

The internal assistant baseline requires one command/orchestration entry, one versioned typed tool registry, trusted server-side identity and grants, canonical application services, the single Shared Scheduling/Calculation Core, revision-bound proposals, explicit human approval, reauthorization, idempotency, fresh read-back and durable audit. Qoder must reuse these contracts; it must not create another orchestrator or domain implementation.

The current implementation ledger explicitly records important gaps, including incomplete project-level import/apply, a blocked persisted scenario service, incomplete Engineering proposal/action coverage, incomplete resource/cost/risk/report tool coverage, and Enterprise reuse as planned. These must remain honestly BLOCKED/PARTIAL until the corresponding canonical services and tests exist. The Qoder plugin cannot close a CUBI backend gap by simulating it.

## 3. Qoder execution and packaging constraints

Use Qoder's current official extension model:

- A Plugin may bundle Skills, MCP servers/connectors, Agents, Commands, Rules and Hooks.
- A UI-enabled App Plugin may provide a standalone interactive workbench and must be developed against the MCP Apps protocol and the host capabilities of the tested Qoder client.
- Qoder's Plugin Creator can generate the manifest, Skills, MCP configuration and UI pages from a local Qoder task; the generated package must be reviewed, installed and tested locally.
- Current publishing guidance specifies a ZIP containing `.qoder-plugin/plugin.json`, with a 20 MB package limit and no extra wrapper folder at the ZIP root. Re-check the current official schema and limits before packaging/release.
- Qoder Cloud Agents are a separate execution runtime. The current Cloud Agent SDK documentation explicitly says that Cloud runtime does not support local-CLI plugins, MCP servers, settings, hooks or local permission configuration. Therefore do not claim that a plugin can be installed, loaded or end-to-end tested inside a Cloud Agent session. Cloud Agents may assist with repository authoring/review where supported; plugin import, Plugin Creator, App Plugin rendering and final installation verification require a supported Qoder client.
- Current official developer documentation says pure Skills and standard MCP tools can be used across the Qoder product suite, while custom App Plugin UI currently renders in Qoder Desktop on macOS/Windows and falls back to tool workflows in CLI/cloud environments. Verify the actual current client/version before relying on UI support.
- No Qoder PAT, CUBI credential, API key, OAuth token, or secret may be committed into the package or repository.

Official references:
- https://docs.qoder.com/extensions/plugins
- https://docs.qoder.com/qoder/plugins
- https://docs.qoder.com/developers/quickstart
- https://docs.qoder.com/developers/publishing/overview
- https://docs.qoder.com/cli/sdk/cloud-agent

## 4. Target architecture

```text
Qoder Plugin: CUBI Engineering & Enterprise Assistant
  |
  +-- Main Assistant / capability discovery
  +-- Engineering Skills
  +-- Enterprise Skills
  +-- Commands (explicit user-invoked workflows)
  +-- Rules (safety, provenance, truthfulness)
  +-- Optional App Plugin UI (MCP Apps; host-dependent)
  +-- Replaceable CUBI API / MCP adapter
             |
             v
     Versioned CUBI Assistant Tool Contract
             |
             v
     CUBI trusted identity + scoped authorization
             |
             v
     Existing CUBI command orchestration / canonical application services
             |
       +-----+-------------------------------+
       |                                     |
 Engineering domain services          Enterprise domain services
       |                                     |
       +----------- Shared CUBI primitives --+
                     |
        Shared Scheduling/Calculation Core
                     |
         canonical persistence + audit
```

The plugin must not connect directly to Supabase/Postgres. It must not store project facts as its own source of truth. All domain reads/writes go through approved CUBI APIs or approved MCP tools and enforce authorization server-side.

## 5. Capability coverage model

Build a traceability catalogue, not a speculative list of live features. Each row must map:

`environment → module/page/workflow → canonical capability ID → service/API → Qoder tool/Skill/Command → required grant → side-effect class → revision/approval contract → test evidence → status`.

Required status values:

- `LIVE_VERIFIED`
- `WIRED_READ`
- `WIRED_WRITE`
- `PARTIAL`
- `PLANNED`
- `BLOCKED`

The catalogue must cover every capability actually present in both environments and must be refreshed against the canonical CUBI registry as new capabilities ship. Do not equate every UI menu item with a working backend operation.

### Engineering coverage domains

Project/workspace context; project lifecycle; EPS/WBS; activities and codes/UDFs; calendars and exceptions; relationships and lags/leads; constraints; baselines; schedule calculation and comparison; data date; progress/actuals; out-of-sequence handling; resources/roles/assignments/capacity/rates/loading/leveling; cost/expense/budget/cash flow/EVM/forecast; risk/issues/changes/decisions; documents; import/export; reports; audit and administration—only where a canonical service and permission contract exist.

### Enterprise coverage domains

Organization and tenant context; workspace; portfolio/program; project registry and lifecycle; organization/project governance; memberships and role assignments; delegated management scope; portfolio/program rollups; cross-project reporting and dashboards; risk/issues/changes/decisions/documents/approvals; audit and administration—only where the canonical Enterprise service and its independent permission model exist.

Engineering and Enterprise grants must not be conflated. Enterprise authority must not silently expand local Engineering rights, and an Engineering grant must not imply organization-wide Enterprise authority.

## 6. Assistant Scenario and calculation contract

The plugin must expose the full authorized scenario workflow through the canonical CUBI scenario service:

1. Read the authorized project's current persisted snapshot and revision.
2. Create an isolated scenario pinned to the immutable source snapshot.
3. Propose typed changes to supported schedule, calendar, progress, resource and cost inputs.
4. Validate inputs and report missing/unsupported facts.
5. Invoke only the canonical Shared Scheduling/Calculation Core.
6. Read calculation outputs with engine/version and context provenance.
7. Compare scenario to source and other scenarios with field-level diffs.
8. Preserve scenario/run IDs, source revision, data date, calendar context, engine/version and input/output hashes.
9. Prove create/edit/run/compare leave the source project and revision unchanged.
10. Keep promotion/merge disabled unless a canonical promotion contract exists and the exact proposal is separately authorized and approved.

No client-side CPM, alternate scheduler, approximate result, mock calculation or independent resource/cost/EVM implementation is permitted. If the scenario service or calculation endpoint is absent, mark it `BLOCKED` with the exact dependency.

## 7. Consequential change lifecycle

Every consequential operation must use the CUBI-side lifecycle:

`request → authoritative read → typed proposal/change set → impact analysis → preview/diff → scoped permission check → explicit approval bound to exact proposal + base revision → fresh authorization and revision check → canonical service execution → idempotency/transaction → fresh read-back → durable audit`.

This applies to both Engineering and Enterprise writes, including project creation, imports, schedule/progress/resource/cost changes, governance changes, membership/role changes, approvals and scenario promotion.

No silent/inferred approval. No broad blanket consent. High-impact/bulk/admin operations require an explicit separate confirmation. Stale revision, revoked grant, cross-scope access, duplicate replay, rejection or partial failure must fail closed. Undo/compensation is offered only where the canonical service supports a safe operation.

## 8. Proposed package organization

The following is a target package organization, subject to validation against the exact current Qoder plugin schema before adding the manifest:

```text
.qoder-plugin/
  plugin.json
skills/
  cubi-capability-discovery/SKILL.md
  cubi-engineering-lifecycle/SKILL.md
  cubi-enterprise-lifecycle/SKILL.md
  cubi-scheduling-and-cpm/SKILL.md
  cubi-assistant-scenarios/SKILL.md
  cubi-resources-and-cost/SKILL.md
  cubi-progress-and-evm/SKILL.md
  cubi-risk-and-governance/SKILL.md
  cubi-change-approval-audit/SKILL.md
  cubi-reporting/SKILL.md
  cubi-import-export/SKILL.md
agents/
  cubi-main-agent.md
  cubi-engineering-specialist.md
  cubi-enterprise-specialist.md
commands/
  cubi-project-status.md
  cubi-plan-project.md
  cubi-run-scenario.md
  cubi-compare-scenarios.md
  cubi-generate-report.md
  cubi-propose-change.md
rules/
  safety-and-authorization.md
  canonical-services-only.md
  provenance-and-honest-status.md
.mcp.json                 # no secrets; optional until approved CUBI endpoint exists
app/                      # optional MCP App UI, only if host capability is confirmed
tests/
docs/
```

Do not create a duplicate specialist Agent for every small feature if Skills and the central agent can handle it. Keep the package modular but small enough to maintain and below the current Qoder package size limit.

## 9. Build phases and gates

### Phase A — repository contract audit (start now)

- Read the canonical assistant architecture, command/tool contracts, security, decision/approval, scenario, import and capability matrix.
- Inventory current Engineering and Enterprise module/service/tool coverage.
- Inspect related issues and active work before claiming any endpoint or service is available.
- Produce the capability traceability matrix with evidence-backed status.
- Identify exactly which package elements are host-only and which can be reused by the CUBI Native Assistant.
- Record current official Qoder manifest, Skill, command, Agent, MCP and App Plugin schemas.

### Phase B — portable plugin core (build before live CUBI endpoints)

- Create the Qoder package manifest and stable plugin identity.
- Implement capability discovery guidance and reusable domain Skills.
- Implement safety rules and explicit user-invoked commands.
- Define typed adapter contracts and error/status vocabulary without hardcoding a future endpoint.
- Add offline/static validation and test fixtures that never pretend to be live CUBI data.
- Keep secrets out of the repository.

### Phase C — Qoder App Plugin UI (conditional)

- Decide after verifying host support and UI requirements whether a persistent visual workbench materially improves the workflow.
- If built, use MCP Apps and a standalone app entry point; all data/action operations still call canonical CUBI tools.
- Keep tool-only fallback usable when UI is unavailable.
- Do not recreate the CUBI Engineering/Enterprise application pages inside Qoder; surface assistant workflows, scenario review, impact previews and reports, and deep-link to the canonical CUBI Workbench where appropriate.

### Phase D — live service adapter

- Connect only after approved CUBI API/MCP contracts and auth are available.
- Use least-privilege OAuth/session delegation; never embed a shared secret in the plugin.
- Test scoped reads, exact-proposal approval, stale revision, revocation, idempotency, audit, read-back and tenant/org/project isolation.

### Phase E — install, verify and publish

- Import/install in a supported Qoder client.
- Verify Skills, Commands, Agent selection, connector auth and any App Plugin UI on the named client/version.
- Test positive and negative journeys against real authorized CUBI services.
- Produce self-test report and package size/hash.
- Marketplace publication is optional and requires owner approval plus Qoder publisher verification/review. Local installation/testing is a separate earlier gate.

## 10. Acceptance gates

The plugin is not final because its ZIP imports or its chat responds. Final acceptance requires:

1. Full Engineering + Enterprise capability catalogue accounted for with evidence-based status.
2. No duplicate domain service, scheduler, project store, authorization or approval system.
3. All available read tools return live authorized CUBI data with source revision and provenance.
4. All available writes follow exact proposal/approval/revision/authorization/idempotency/audit/read-back controls.
5. Scenario create/edit/run/compare is isolated and uses the authoritative CUBI calculation core; source project remains unchanged.
6. Reports are generated from live authorized data and carry scope, as-of date, source revision and calculation provenance.
7. Negative tests deny viewer writes, cross-tenant/org/project access, revoked grants, stale proposals and duplicate replay.
8. Unsupported or unavailable CUBI services are clearly marked `BLOCKED`, never mocked as operational.
9. Qoder installation and host compatibility are proven on an explicitly named client/version.
10. No new paid infrastructure, recurring service or mandatory paid model/provider is introduced without explicit owner approval.

## 11. Preview and source-of-truth rules

- The GitHub repository and canonical CUBI services are the source of truth.
- Any CUBI browser validation must use only this official Preview:
  https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app/login?next=/workbench
- Do not use any legacy/parallel Vercel Preview.
- Do not change Engineering release priorities or destabilize current CUBI work for this plugin.
