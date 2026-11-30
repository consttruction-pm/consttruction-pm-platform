---
name: cubi-scenario-review
description: Review CUBI schedule scenario and what-if requirements, service readiness, calculation authority, isolation, and acceptance evidence.
---

Review the current scenario workflow against the canonical CUBI contract.

- Verify whether a persisted revision-bound scenario service exists on current HEAD.
- Verify immutable source snapshot, scenario/run identity, data date, calendar/baseline context, engine version, hashes and field-level comparison.
- Prove all calculations route through the Shared Scheduling/Calculation Core.
- Verify create/edit/run/compare leave source project records and revision unchanged.
- Verify promotion is separately authorized and approved.
- If any required service is missing, mark BLOCKED and do not implement a parallel scheduler or scenario store.
