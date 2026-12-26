# CUBI Native AI Assistant — Main-Branch Runtime Gap Audit

**Audit date:** 2026-11-30  
**Audited base:** `main` at `bb67b36943340ba024c2309f25e6a33c0a7b3e7a`  
**Parent execution issue:** #2125  
**Scope:** code-level trace of the existing native Knowledge Assistant, Workbench command planner, AI action runtime, and provider-gated conversational endpoint. This is a gap audit, not a release-completion claim.

## Executive finding

CUBI already contains a substantial **provider-free, deterministic Knowledge Assistant** and a resumable project-creation workflow. Separately, the AI Workbench has a deterministic command-to-studio planner and a provider-gated natural-language turn/action-proposal path. These are currently adjacent systems, not one fully integrated operational assistant.

The most important V1 gap is therefore not “build another assistant.” It is to complete and connect the existing CUBI-owned knowledge, command, workflow, canonical Engineering services and approval runtime through one authenticated assistant entry, without creating a second orchestrator or requiring a third-party model.

## Verified implementation map

| Area | Main-branch evidence | Verified state | Remaining gap |
|---|---|---|---|
| Native knowledge assistant | `src/construction_pm/knowledge/assistant.py` | Deterministic multilingual retrieval, grounded answers, guide mode, language handling, knowledge-gap abstention | Does not by itself provide the full Engineering project-controls tool surface |
| Knowledge application facade | `src/construction_pm/knowledge/api.py` | Shared API facade for knowledge search/cards/assistant/workflows | Must be connected to the single Workbench assistant entry and canonical project context |
| Knowledge HTTP/runtime | `src/construction_pm/knowledge/http_routes.py`, `knowledge/runtime.py` | Session-derived principal; request-scoped session binding; explicit runtime mounting | Verify exact production composition and database-backed behavior for the target deployment |
| Project-creation workflow | `src/construction_pm/knowledge/workflow.py` | Resumable 10-step flow: organization/EPS, discipline, identity, review, creation, settings, WBS, activities, schedule, control; lifecycle gateway resolves the caller's session | Full workflow acceptance must prove canonical project/WBS/activity/relationship persistence and fresh read-back on the approved environment |
| Workbench command planner | `src/construction_pm/ai_workbench/orchestrator.py`, `ai_workbench/http.py` | Bilingual deterministic intent resolution; scoped envelope; studio capability states; read-only command planning | Planner does not itself read project domain facts, calculate, or execute writes |
| AI action runtime | `src/construction_pm/ai_action_runtime.py`, `ai_action_boundary.py` | Server-owned action registry, typed validation, durable proposal/decision/execution lifecycle, permission checks, revision guards, idempotency/audit primitives | Current production composition and tool catalogue cover only a narrow subset; no universal Engineering tool registry |
| Current action tools | `src/construction_pm/ai_action_activity_tools.py`, `ai_action_project_plan_tools.py` | `activity.create` and `project.plan.create` are registered in the inspected preview composition | Not yet a complete typed read/write tool set for WBS, relationships, calendars, progress, resources, costs, reports and other required domains |
| Provider-gated chat adapter | `src/construction_pm/ai_assistant_orchestration.py`, `http/production_composition.py` | Optional HTTPS OpenAI-compatible provider; server-side key; provider response can create an approval-gated proposal only | This is not the CUBI-native runtime and must not become a required V1 dependency |
| Workbench chat behavior | `apps/web/src/ai-assistant-chat.ts`, `apps/web/src/workbench/model.ts`, `docs/ai-workbench/IMPLEMENTATION_STATUS.md` | When provider is absent/fails, the UI falls back to the read-only deterministic command planner | A fallback to studio routing is not equivalent to a grounded assistant answer or live domain operation |
| Project import | `docs/ai-workbench/STUDIO_CAPABILITY_MATRIX.md`, `PROJECT_IMPORT_STAGING_SPEC.md` | Register-exchange only; project import/staging remains partial and is owned by #1799 | Do not create a duplicate importer in the assistant |
| Schedule scenarios | `SCHEDULE_SCENARIO_STUDIO_SPEC.md`, #1989 | Shared calculation core exists; persisted revision-bound scenario service is absent in audited baseline | Keep blocked until #1989 supplies the canonical service |
| Resources/cost/risk/report | Existing canonical domain APIs and current capability docs | Some services are wired independently; no proof that the full assistant tool lifecycle covers them | Add mappings only where canonical services, permissions, persistence and tests exist |

## Critical distinction: three different assistant surfaces

1. **Knowledge Assistant** — CUBI-owned and deterministic. It answers from published knowledge, supports guided procedures and routes supported project-creation workflows.
2. **Workbench command planner** — CUBI-owned and deterministic. It resolves a command into a scoped plan/studio, but is deliberately read-only and does not claim domain execution.
3. **Provider-backed conversational turn** — optional adapter around `AIAssistantTurnOrchestrator`. It can propose a registered action but cannot approve or execute it. Its provider configuration is explicitly opt-in.

These must be unified at the product/entry and orchestration-contract level, not duplicated into a fourth assistant implementation.

## Documentation inconsistency to resolve

`docs/deploy/PRODUCTION_VERCEL.md` currently describes `/api/projects/{id}/ai/assistant/turn` as a “deterministic assistant turn with knowledge grounding,” while `docs/database/CUBI_DATABASE_ARCHITECTURE.md` and `docs/architecture/AI_ASSISTANT_PROVIDER_CONFIGURATION.md` describe that same route as provider-gated and returning 503 without `CUBI_AI_ENABLED` and a configured provider.

Until the production route is traced end-to-end and tests prove the actual composition, the route must be labelled **PARTIAL / provider-gated**, not a verified native Knowledge Assistant endpoint. The separately mounted `/api/knowledge/*` assistant endpoints must not be conflated with the Workbench turn route.

## Required next implementation sequence under #2125

### Slice 1 — one native assistant entry (no new assistant engine)
- Trace the actual production `/api/knowledge` assistant endpoint and the Workbench turn route through the final WSGI composition.
- Define one versioned, typed assistant-turn envelope carrying trusted server-resolved actor/tenant/active context/project/revision/locale; never accept those identity fields from the client.
- Route grounded knowledge questions to the existing KnowledgeAssistant and command intents to the existing Workbench planner/domain services.
- Keep provider-backed chat optional and clearly separate; no provider key, external inference service or external fallback may be required.
- Preserve the existing action proposal/approval/execution boundary; do not allow knowledge answers or planner output to execute writes.
- Add contract tests proving no-provider operation, session/tenant/project isolation, insufficient-knowledge abstention, bilingual behavior, stale revision rejection and no mutation from read-only turns.

### Slice 2 — canonical capability/tool registry
- Reconcile `AIActionRuntime.tools` with the single versioned assistant capability registry required by #2125.
- Add read capabilities only when backed by canonical read models and exact-scope authorization.
- Add write tools only when typed proposal, explicit approval, revision recheck, canonical transaction, idempotency, fresh read-back and durable audit are all tested.
- Expose truthful capability states and reasons; do not surface a shell or placeholder as live.

### Slice 3 — connect domain owners, do not duplicate them
- Import/staging: consume #1799.
- Revision-bound scenarios: consume #1989 and the Shared Scheduling/Calculation Core.
- Engineering proposals/grants: coordinate #1530, #1423 and #2090.
- Resources, costs/EVM, risk, tracking, documents and reports: bind existing canonical services; build only genuinely missing contracts with their owning issues.
- Enterprise reuse remains after Engineering stabilization.

### Slice 4 — integrated acceptance
Prove one authenticated journey using real persisted project data: knowledge answer → project context → authoritative read → typed proposal → exact preview → explicit approval → canonical execution → fresh read-back → audit. Add negative tests for unknown knowledge, viewer writes, cross-tenant/project access, stale revisions, revoked grants, duplicate replay, malformed payloads and transaction/read-back failure.

## Release and safety gates

- No new third-party inference/provider dependency, paid infrastructure, external MCP endpoint or live database migration is authorized by this audit.
- Do not mount PR #2202's universal gateway or apply its migration 24; it is outside this native-assistant slice and remains Draft/unmerged.
- Do not start external Qoder/ChatGPT/MCP rollout before Engineering release acceptance and Native Assistant V1 completion.
- The only approved Preview URL for any future UI validation is:
  `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app/login?next=/workbench`
- A local unit test, fixture, deterministic studio plan, HTTP 200, or documentation statement alone is not end-to-end acceptance.
- This audit does not claim that the current production deployment has the Knowledge Assistant mounted or that its live Supabase data has been verified.

## Completion evidence required

For every capability marked live, record the exact main/PR SHA, source path, service binding, server-side authorization source, persistence/read-back evidence, positive and negative tests, CI run, and approved Preview evidence. Keep #2125 open until all mandatory P0 criteria and integrated acceptance pass.
