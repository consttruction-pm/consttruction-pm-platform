---
name: cubi-schedule-scenario-integrity
description: Review CPM schedule calculations, what-if scenarios, recovery plans, delays, calendars, critical path, float, and schedule comparisons in CUBI. Use when analyzing or implementing schedule scenario workflows while protecting the source project.
---

# CUBI Schedule and Scenario Integrity

## Non-negotiable calculation rules

- The Shared Scheduling/Calculation Core is the sole calculation engine.
- A scenario must be an isolated, persisted fork of an immutable source snapshot.
- Pin source project revision, data date, calendars, baseline context, engine/version and input/output hashes.
- Scenario create, edit, run and compare must not mutate the source project.
- Compare using field-level diffs and identify all changed inputs and calculated outputs.
- Promotion/merge is a separate consequential action; it requires an implemented canonical contract, exact diff, fresh permission/revision checks and explicit approval.

## Current known repository baseline

The current Workbench implementation ledger records Schedule Scenario Studio as `BLOCKED` because the revision-bound scenario entity/service, immutable run history, comparison and promotion contract are absent. Re-verify current main before relying on this statement.

## Procedure

1. Read the current source schedule and authoritative revision.
2. Confirm scenario service availability and its tests.
3. If absent, do not create an alternate scenario store or run an approximate calculation; return `BLOCKED` with the missing dependency.
4. If present, verify isolated scenario persistence and invoke only the Shared Scheduling/Calculation Core.
5. Compare source and scenario using server-produced results; preserve provenance.
6. Test that source project rows and revision remain unchanged after scenario operations.

## Required output

State source revision, data date, calendar context, calculation engine/version, scenario/run IDs, diff summary, source-mutation test and unresolved limits. Never present an estimate as a canonical schedule result.
