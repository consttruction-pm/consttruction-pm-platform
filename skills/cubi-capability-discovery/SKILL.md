---
name: cubi-capability-discovery
description: Audit and map CUBI Engineering and Enterprise modules, pages, APIs, services, permissions, tools, tests, and implementation status. Use when asked what CUBI can actually do, to connect an assistant capability, or to prepare an evidence-based capability matrix.
---

# CUBI Capability Discovery

## Required approach

1. Confirm the repository, current branch, working tree and exact HEAD SHA before analysis.
2. Read the canonical assistant and domain architecture docs before proposing changes. At minimum inspect:
   - `docs/architecture/AI_ASSISTANT_V1_MINIMUM_STANDARD_AND_GAP_EXECUTION.md`
   - `docs/ai-workbench/ARCHITECTURE.md`
   - `docs/ai-workbench/COMMAND_CONTRACT.md`
   - `docs/ai-workbench/API_AND_PERSISTENCE.md`
   - `docs/ai-workbench/SECURITY_AND_AUTHORIZATION.md`
   - `docs/ai-workbench/STUDIO_CAPABILITY_MATRIX.md`
   - `docs/ai-workbench/IMPLEMENTATION_STATUS.md`
3. Inspect current source, route composition, application services, repositories, authorization gates and tests. Documentation alone is not proof.
4. For each capability record: environment, module/workflow, canonical capability ID, source path/symbol, API/service, required grant, read/write/compute classification, side effects, revision/approval requirements, tests and evidence SHA.
5. Use only these states:
   - `LIVE_VERIFIED`: complete real workflow verified against the named runtime and exact SHA.
   - `WIRED_READ`: canonical read path and tests are proven.
   - `WIRED_WRITE`: canonical write path and tests are proven; state any remaining end-to-end limits.
   - `PARTIAL`: some real pieces exist but the complete workflow is not proven.
   - `PLANNED`: documented intent/design without an implemented canonical service.
   - `BLOCKED`: required service, authorization contract or dependency is absent.
6. If evidence conflicts, report the conflict and do not upgrade status.
7. Do not infer backend capability from a visible menu, button, route stub, fixture, mock, deterministic planner or successful HTTP response alone.

## Engineering and Enterprise coverage

Inspect all present modules, including project/workspace, EPS/portfolio, WBS, activities, codes/UDFs, calendars, relationships, constraints, baselines, scheduling, progress, resources, costs/EVM, risk, documents, imports/exports, reports, audit, administration, organization, memberships, roles, delegation and governance.

Engineering and Enterprise authorization are independent. Never infer one environment's grants from the other.

## Output

Return:
- exact HEAD SHA and audit scope;
- a compact capability matrix with evidence paths and status;
- missing services and permission contracts;
- tests executed and results;
- explicit unknowns and next dependency-ordered action.

Do not implement speculative APIs or duplicate domain engines while auditing.
