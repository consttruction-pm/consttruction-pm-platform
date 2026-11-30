---
name: cubi-engineering-project-controls
description: Work on CUBI Engineering project controls including WBS, activities, calendars, relationships, CPM scheduling, baselines, progress, resources, cost, EVM, imports, reports, and project lifecycle. Use for Engineering implementation, diagnosis, acceptance, and project-controls analysis in the CUBI repository.
---

# CUBI Engineering Project Controls

## Source-of-truth rules

- Treat the CUBI repository and canonical application services as authoritative.
- Inspect existing services and tests before coding. Reuse canonical domain logic.
- The Shared Scheduling/Calculation Core is the only schedule calculation authority.
- Do not create a second CPM engine, resource-leveling engine, cost/EVM engine, import engine, risk store or approval workflow.
- Preserve Engineering as an independently usable environment; Enterprise roles must not silently reduce or expand local Engineering permissions.

## Domain checklist

For relevant tasks, inspect and preserve:
- project/workspace and revision scope;
- EPS/WBS hierarchy and activity identity;
- working calendars, inheritance, exceptions, shifts and time zones;
- FS/SS/FF/SF relationships, lag/lead and validation;
- constraints, data date, actuals, remaining duration and out-of-sequence policy;
- baseline identity and comparison;
- resources, roles, labor/equipment/material assignments, capacity, rates, spreads and leveling;
- costs, expenses, budgets, cash flow, currency, EVM and forecast inputs;
- audit, import/export fidelity and closeout traceability.

Never calculate dates, float, critical path, cost or EVM in the browser or in the plugin. Invoke the canonical CUBI service and preserve its calculation identity and input context.

## Implementation workflow

1. Pin project, tenant, revision, data date and calendar context from trusted server context.
2. Identify the owning application service and contract.
3. Validate input semantics and units before mutation.
4. For writes, create a typed proposal and impact preview.
5. Require explicit approval bound to the exact proposal version and base revision.
6. Re-check actor grants and source revision immediately before execution.
7. Execute through the canonical service with transaction/idempotency guarantees.
8. Fresh-read persisted results and verify expected values.
9. Record durable audit evidence.

If any step is unsupported, stop at the boundary and report the exact missing contract. Do not simulate completion.
