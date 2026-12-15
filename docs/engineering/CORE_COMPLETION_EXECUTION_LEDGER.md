# CUBI Core Completion Execution Ledger

Branch: `codex/jalal/resource-dependent-core-20261102`
Baseline: `main` at `2577a56287f446fe0177458808e77952c12d4d7a`
Latest implementation/test head: `a0823f4c` (this ledger update follows it)
Latest main sync merge: `ece716f8` (includes `origin/main` at `ea4e1ce9`)
PR: #1668 (open; not yet Ready/merged)

This ledger is the durable continuation record for the core-calculation mission.
It records what is implemented in real code, which tests prove it, what remains
open, and which acceptance criteria are still unmet. A capability is never
promoted to parity-tested merely because code or a unit test exists. No licensed
Version 26 reference run is available in this environment, so no row is marked
`IMPLEMENTED_AND_PARITY_TESTED` on this branch.

## Compliance matrix

The matrix uses exactly the sixteen required columns. Column key:

1. ID — stable capability ID
2. Capability
3. Version 26 reference behavior
4. Formula / algorithm
5. Inputs and units
6. Calendar or time basis
7. Current CUBI code path
8. Current test path
9. Actual implementation status
10. Observed difference
11. Required change
12. Required numeric test
13. Required integration test
14. Test result at this head
15. Official reference URL
16. Implementation/test SHA

| 1 ID | 2 Capability | 3 Reference behavior | 4 Formula / algorithm | 5 Inputs and units | 6 Calendar / time basis | 7 Current CUBI code path | 8 Current test path | 9 Status | 10 Observed difference | 11 Required change | 12 Required numeric test | 13 Required integration test | 14 Test result | 15 Official URL | 16 SHA |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CPM-01 | Forward pass | Early dates honor project start, Data Date, duration, calendars, relationships, lag, constraints and progress. | Event-time propagation; `ES = max(predicate bounds, constraint bounds, project start, data date)`; `EF = ES + duration - 1` in working days. | Activity durations, remaining durations, actual dates, constraints; days. | Activity calendar; project calendar; Data Date. | `src/construction_pm/scheduling/forward_pass.py`, `schedule.py` | `tests/scheduling/test_forward_pass.py`, `test_progress_data_date_anchor.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference fixture equivalence for every calendar/lag/constraint combination is not yet run. | Add Version 26 numeric fixtures for combined calendar/lag/constraint/progress cases. | ES/EF for FS/SS/FF/SF with positive, zero and negative lag across two calendars. | Full schedule composed from persisted snapshot; assert dates and floats. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Schedule calculations) | bf0424db |
| CPM-02 | Backward pass | Late dates honor project finish, relationships, lag, constraints, float options and leveling changes. | Backward event propagation; `LS`, `LF`, total float and free float from authoritative CPM outputs. | Late constraints, project finish, durations; days. | Activity calendar; project finish basis. | `src/construction_pm/scheduling/forward_pass.py`, `schedule.py` | `tests/scheduling/test_backward_constraints.py`, `test_schedule.py` | IMPLEMENTED_TESTED_PARITY_PENDING | No licensed reference fixture for project-finish and constraint combinations. | Add reference fixtures for backward pass with negative float and leveling constraints. | Late dates and floats for each relationship type and constraint kind. | Backward pass after resource-leveling constraints; assert float paths. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Schedule calculations) | bf0424db |
| CPM-03 | Relationships FS/SS/FF/SF and lag/lead | All four types apply the correct start/finish bound with calendar-aware lag. | FS: successor start ≥ predecessor finish + lag; SS: start ≥ start + lag; FF: finish ≥ finish + lag; SF: finish ≥ start + lag; inverse for backward. | Relationship type, lag, lag unit/calendar; days/hours. | Relationship lag calendar; activity calendars. | `src/construction_pm/scheduling/relationships.py`, `forward_pass.py`, `schedule_options.py` | `tests/scheduling/test_relationships.py`, `test_relationships` cases in `test_schedule.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Version 26 fixture equivalence and every lag-calendar interaction are not certified. | Build reference fixtures for each type × lag sign × lag calendar. | Hand-computed working dates for the 4×3 matrix. | Persisted relationship ingestion and schedule assertion. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Relationships and lag) | bf0424db |
| CPM-04 | Float and critical path | Total/Free Float selection and critical-path rules are configurable and explicit. | Start float = LS−ES; finish float = LF−EF; smallest float; critical when float ≤ threshold; open-ended critical option. | Float options, threshold; days. | Activity calendar. | `src/construction_pm/scheduling/schedule.py`, `schedule_options.py` | `tests/scheduling/test_schedule.py`, `test_public_forward_backward_leveling.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference threshold/path fixtures absent. | Add reference fixtures for each float mode and critical rule. | Float values and critical flag for each mode. | Schedule options persisted and replayed through API. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Float and critical activities) | bf0424db |
| CPM-05 | Multiple float paths | Path count, endpoint and Total/Free Float basis are honored. | Rank near-critical paths from the selected endpoint; emit path number per activity. | Path count 0–1000, endpoint ID/short name, float basis. | Activity calendar. | `src/construction_pm/scheduling/schedule.py` (`_multiple_float_paths`, `_resolve_ending_activity_short_name`) | `tests/scheduling/test_schedule.py`, `tests/scheduling/test_schedule_options_capabilities.py`, `tests/scheduling/test_multi_project_float.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Persisted short-name endpoint resolution is implemented: a unique persisted short name selects the endpoint, while missing, ambiguous and non-driving matches fail closed, and an object-id/short-name disagreement is rejected. Reference path ordering and float-basis behavior are not certified. | Add Version 26 reference fixtures for path numbering and float basis. | Path numbers for two near-critical chains. | Endpoint resolution from persisted activity identity. | PASS — short-name selector and rejection matrix covered; full suite result recorded in Stage 10. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Multiple float paths) | 2609330e |
| CPM-06 | Out-of-sequence and Data Date progress | Retained Logic, Progress Override and Actual Dates are distinct; progressed work anchors at the Data Date. | Remaining work starts at max(Data Date, actual/early bound); completed work retains actual finish; OOS policy controls remaining-logic propagation. | Actual start/finish, remaining duration, Data Date; days. | Activity calendar; Data Date. | `src/construction_pm/scheduling/progress_state.py`, `out_of_sequence.py`, `forward_pass.py` | `tests/scheduling/test_out_of_sequence.py`, `test_oos_policy.py`, `test_progress_data_date_anchor.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference fixtures for each OOS mode in combination with constraints are not run. | Add combined OOS × constraint × Data Date fixtures. | In-progress activity with stale early dates measured at Data Date. | Progress snapshot through authoritative composer. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Out-of-sequence scheduling) | bf0424db |
| CPM-07 | Data Date anchor and completed work | Data Date never moves completed actual dates; unstarted activities keep early dates; remaining work begins no earlier than Data Date. | Completed: keep actual end. In progress: `remaining_start = max(Data Date, actual/early bound)`. Not started: CPM early start. | Data Date, actual dates, remaining duration. | Activity calendar. | `src/construction_pm/scheduling/forward_pass.py`, `authoritative_schedule.py` | `tests/scheduling/test_progress_data_date_anchor.py` | IMPLEMENTED_TESTED_PARITY_PENDING | No licensed reference run for boundary weekends/holidays at Data Date. | Add reference fixtures for Data Date on nonworking days and completed-without-finish states. | Completed, in-progress and not-started rows around a weekend Data Date. | Persisted progress → composed schedule → date assertions. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Data Date and progress) | bf0424db |
| CPM-08 | Constraints | Primary and secondary constraints bind start/finish and are validated against relationships. | Start/Finish No Earlier/Later/Mandatory and secondary constraints map to event bounds; violations reported explicitly. | Constraint type and date; day. | Activity calendar. | `src/construction_pm/scheduling/constraints.py`, `forward_pass.py` | `tests/scheduling/test_constraints.py`, `test_time_constraints.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Full reference matrix of constraint × relationship × progress is not certified. | Add reference fixtures for every constraint kind combined with progress. | ES/LS under each constraint kind. | Constraints persisted and applied through the composer. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Activity constraints) | bf0424db |
| CPM-09 | Calendars and lag calendars | Work hours, exceptions, inherited calendars and per-relationship lag calendars are explicit and versioned. | Working-time resolver; duration addition/subtraction; previous/next working day; calendar snapshots hashed. | Calendar versions, work hours, exceptions; hours/days. | Calendar snapshot and version. | `src/construction_pm/scheduling/calendar.py`, `calendar_system.py`, `time_calendar.py` | `tests/scheduling/test_calendar.py`, `test_calendar_exceptions.py`, `test_time_calendar_boundaries.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference DST/time-zone and multi-shift fixtures are not run. | Add versioned reference fixtures for exceptional weeks and lag calendars. | Elapsed working days across holiday/exception and 24-hour calendar. | Calendar manifest through persisted snapshot. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Calendars) | bf0424db |
| CPM-10 | Infeasible/negative-float diagnostics | Impossible bound combinations are reported, not silently rewritten. | Detect negative float and contradictory constraint/relationship bounds; fail closed where an event cannot satisfy inputs; defensive guards are marked so they never mask a reachable defect. | Schedule graph, constraints, Data Date. | Activity calendar. | `src/construction_pm/scheduling/diagnostics.py`, `schedule.py`, `constraints.py`, `src/construction_pm/schedule_evaluator.py`, `backend_p0/authoritative_schedule_query.py` | `tests/scheduling/test_schedule_diagnostics.py`, `tests/test_schedule_evaluator.py`, `tests/test_authoritative_schedule_query.py` | IMPLEMENTED_TESTED_PARITY_PENDING | The codified `INFEASIBILITY_MATRIX` assigns each case a stable code and severity; the evaluator wraps failures as `SCHEDULE_INFEASIBLE:<CODE>`; Schedule Query FACT/EXPLANATION/FILTER now expose diagnostics scoped to selected activities. Version 26 fixture equivalence for coupled conflicts is not run. | Add Version 26 reference fixtures for coupled constraint/relationship conflicts and certify severity mapping. | Negative float and each infeasibility code with severity and fail-closed flag. | Evaluator and query API on a persisted infeasible project. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL; targeted diagnostics, evaluator and query tests pass. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Schedule diagnostics) | e210f5c1 |
| RES-01 | Resource Dependent driving | Driving assignment determines activity duration from resource quantities and calendar. | Duration derived from assigned units/rate and driving calendar; driving assignment marked. | Units, units/time, calendar, resource rates; units/days. | Resource calendar version. | `src/construction_pm/scheduling/resource_dependent.py`, `resource_dependent_placement.py` | `tests/scheduling/test_resource_dependent.py`, `test_resource_dependent_placement.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Version 26 reference comparison for driving selection is not run. | Add licensed reference fixtures for driving assignment selection. | Duration for daily and non-daily rates. | Persisted assignments and calendar -> derived duration. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Resource Dependent scheduling) | bf0424db |
| RES-02 | Resource Dependent nondriving, in-progress and completed | Nondriving assignments are placed within activity windows; in-progress remaining duration uses Remaining Units; completed work keeps actuals. | Nondriving placement consumes capacity; in-progress duration = remaining units / rate; completed rows use actual units. | Assignment demand, Remaining Units, actual dates. | Activity/resource calendars. | `src/construction_pm/scheduling/resource_dependent_placement.py`, `src/construction_pm/p6_persisted_resource_leveling_resolver.py` | `tests/scheduling/test_resource_dependent_assignment_windows.py`, `test_resource_dependent_placement.py`, `tests/test_persisted_resource_leveling_resolver.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference parity for nondriving-only projects and same-day capacity boundaries is not certified. | Add reference fixtures for nondriving-only and completed-only projects. | Placement windows and remaining duration for each status. | Persisted assignment/period rows -> placement result. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Resource Dependent scheduling) | bf0424db |
| RES-03 | Non-daily and fractional rates | Rates expressed per hour/day/week/month convert with the exact calendar hours-per-day factor. | `duration = units / (rate × hours_per_day)` for period rates; Decimal arithmetic; invalid calendar factors fail closed. | Fractional units, `units_per_time_period`, calendar hours/day. | Versioned resource calendar. | `src/construction_pm/scheduling/resource_dependent.py`, `src/construction_pm/p6_persisted_resource_leveling_resolver.py` | `tests/scheduling/test_resource_dependent.py`, `tests/test_persisted_resource_leveling_resolver.py` | IMPLEMENTED_TESTED_PARITY_PENDING | No reference run for every period unit and rounding convention. | Add reference fixtures for hour/day/week/month rates and rounding. | Fractional rate conversion across 8h/10h calendars. | Persisted rate + calendar -> derived duration. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Resource rates) | bf0424db |
| RES-04 | Resource leveling core | Forward/backward leveling, priorities, selected resources, over-allocation tolerance, within-float and final ledger validation. | Move overloaded activities by working days inside float/priority order; re-run CPM; reject remaining overloads; capacity is the sum of non-overlapping shift windows, and overlapping windows fail closed. | Demand, capacity, priorities, over-allocation %, min float, resource rates; units/days. | Resource calendar; shift/time-window calendars; activity calendars. | `src/construction_pm/scheduling/resource_leveling.py`, `leveling_scheduler.py`, `leveling_boundary.py`, `leveling_cost_recalculation.py`, `p6_versioned_resource_calendar_resolver.py`, `src/construction_pm/resources/rate_facts.py`, `p6_resource_rate_repository.py`, `p6_resource_leveling_cost_service.py`, `p6_resource_rate_read_api.py`, `p6_resource_rate_write_api.py` | `tests/scheduling/test_resource_leveling.py`, `test_resource_leveling_backward.py`, `test_leveling_final_resource_demand.py`, `test_leveling_cost_recalculation.py`, `test_leveling_cross_project_priority.py`, `tests/test_p6_versioned_resource_calendar_resolver.py`, `tests/test_p6_resource_rate_repository.py`, `tests/test_p6_resource_leveling_cost_service.py`, `tests/test_p6_postgres_resource_rate.py`, `tests/test_schedule_evaluator.py`, `tests/test_authoritative_schedule_query.py`, `tests/test_preview_runtime.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Shift/time-window capacity, cross-project priority thresholds, persisted effective-dated rate facts with append-only supersession, and exact post-leveling assignment-cost recomputation are implemented. A content-addressed SQLite/PostgreSQL rate-fact repository, application service, versioned read/write APIs and HTTP routes now provide the rate inputs through the application-bound `cost_inputs_resolver` seam; the evaluator never reads a repository. PostgreSQL rate tests skip locally without a DSN and run in the PostgreSQL CI job. Version 26 leveling fixtures are not run. | Add Version 26 reference fixtures for priority/within-float/over-allocation combinations at the final head. | Overload removal under each priority and float mode; capacity across overlapping/non-overlapping shift windows; cost spreading after leveling. | Persisted demand/capacity -> leveled schedule -> final ledger and recalculated assignment cost; persisted rate facts -> cost inputs -> HTTP read/write and cost service. | PASS — persisted rate repository, cost service, evaluator/query binding and preview rate HTTP tests pass; 2 PostgreSQL rate tests skip locally without a DSN and execute in PostgreSQL CI. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Resource leveling) | ddff9af7 |
| ACT-01 | Level of Effort | LOE spans linked neighbours and never drives successors. | Start = earliest start of start-linked neighbours; finish = latest finish of finish-linked neighbours; no successor propagation; constraints rejected. | LOE activity, neighbour dates. | Activity calendar. | `src/construction_pm/scheduling/activity.py`, `forward_pass.py`, `schedule.py` | `tests/scheduling/test_activity_type_scheduling.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference behavior for partially linked LOE and progress display is not certified. | Add reference fixtures for one-ended and unlinked LOE. | LOE span derived from neighbours. | Snapshot composer with LOE and successors. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Level of Effort) | bf0424db |
| ACT-02 | WBS Summary | Dates roll up earliest start/latest finish of WBS descendants; percent complete and status aggregate from the same descendants; relationships and constraints are ignored. | `start = min(descendant early starts)`; `finish = max(descendant early finishes)`; duration-weighted percent complete and derived status over snapshot-bound ancestry. | WBS identity/ancestry, descendant dates, percent and status. | Descendant calendars. | `src/construction_pm/scheduling/activity.py`, `schedule.py`, `schedule_snapshot_materializer.py`, `backend_p0/authoritative_schedule_query.py` | `tests/scheduling/test_activity_type_scheduling.py`, `tests/test_authoritative_schedule_snapshot_composer.py`, `tests/test_authoritative_schedule_query.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Date rollup plus duration-weighted percent-complete and status aggregation are implemented and exposed through the Schedule Query FACT projection; task rows intentionally report `None` because the persisted Activity row owns those facts. Version 26 summary fixtures are not run. | Add Version 26 reference fixtures for mixed-descendant summaries, including completed-only and zero-duration descendants. | Summary dates, percent and status for mixed descendants. | Persisted WBS ancestry -> composed schedule -> query fact. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL; targeted persisted mixed-descendant query test passes. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (WBS Summary activities) | b7483eca |
| ACT-03 | Milestones | Start and Finish milestones are zero-duration events; since Release 24.12 any relationship type may attach to either milestone, and the declared relationship end places the successor. | Zero duration; FS/SS/FF/SF bind from the milestone's start or finish exactly as for a zero-duration activity; nonzero persisted duration fails closed. | Milestone type, date, relationship type. | Activity calendar. | `src/construction_pm/scheduling/activity.py`, `schedule.py`, `backend_p0/authoritative_schedule_query.py` | `tests/scheduling/test_activity_type_scheduling.py`, `tests/test_authoritative_schedule_snapshot_composer.py`, `tests/test_authoritative_schedule_query.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Release 26 target semantics permit all four relationship types on both milestone types, so the obsolete pre-24.12 start/finish restriction is intentionally not enforced. All four combinations are verified as predecessor and as successor, including a persisted snapshot placement. Version 26 fixtures are not run. | Add Version 26 reference fixtures covering all four relationship types on both milestone types. | Successor dates from Start vs Finish milestones for FS/SS/FF/SF. | Persisted milestone with relationships through the composer and query. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL; targeted milestone relationship matrix and persisted placement tests pass. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Milestones) | b7483eca |
| BAS-01 | Baseline identity and immutable values | Baseline roles/identity are separate from assignment; baseline activity values are immutable and auditable. | Immutable `(tenant, project, baseline, activity)` rows with FK to baseline; identical replay idempotent; divergent replay rejected; summary roles assigned through a separate revision-guarded slot with append-only audit. | Baseline type, activity planned window, budget, currency, technique; summary role and assignment provenance. | Baseline planned dates. | `src/construction_pm/p6_baseline_repository.py`, `p6_baseline_activity_repository.py`, `p6_baseline_api.py`, `p6_baseline_assignment.py`, `p6_baseline_assignment_api.py`, `p6_baseline_conversion.py`, `p6_baseline_conversion_api.py`, `shared/contracts/p6-baseline-assignment-api.v1.schema.json`, `shared/contracts/p6-baseline-conversion-api.v1.schema.json` | `tests/test_p6_baseline_repository.py`, `tests/test_p6_baseline_activity_repository.py`, `tests/test_p6_baseline_assignment_and_conversion.py`, `tests/test_p6_baseline_role_http.py`, `tests/test_p6_postgres_baseline_activity.py`, `tests/test_p6_postgres_baseline_assignment.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Role assignment to PROJECT/PRIMARY/SECONDARY/TERTIARY summary slots, explicit reassignment with audit history, and atomic cross-project conversion from source current values or a source baseline are implemented over SQLite/PostgreSQL repositories and versioned APIs/HTTP. PostgreSQL assignment/conversion tests skip locally without a DSN; Version 26 assign/convert reference fixtures have not been run. | Add Version 26 reference fixtures for assign/convert and execute the PostgreSQL CI job. | Immutable set replay; role-slot conflict; conversion target conflict; same-project and cross-tenant refusal; metadata rollback on row-write failure. | SQLite and PostgreSQL repository round trip, immutability, revision conflict, missing-parent FK, assignment audit, conversion atomicity and HTTP scope/permission contract. | PASS — 15 new tests passed (13 SQLite/HTTP, 2 PostgreSQL skipped locally without DSN); existing baseline suites green. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Maintain Baselines) | 08d7524d / b4bd4430 |
| BAS-02 | Selective baseline update and comparison | Update only selected project/activity/resource data; compare baseline to current. | Scoped field/activity selection with preview/apply; the target baseline is new and immutable; variance rows report changed and one-sided fields explicitly. | Selection flags, field set, activity subset, add/remove switches, currency. | Baseline/current planned dates. | `src/construction_pm/p6_baseline_update.py`, `p6_baseline_activity_repository.py`, `p6_baseline_repository.py` | `tests/test_p6_baseline_update.py` (10), `tests/test_p6_postgres_baseline_activity.py` (4) | IMPLEMENTED_TESTED_PARITY_PENDING | Scoped update, deterministic plan payload, apply-to-new-immutable-baseline and comparison/variance are implemented; invalid scopes and currency mismatches fail closed. PostgreSQL coverage is wired into the live CI job. Version 26 update/compare fixtures are not run. | Add Version 26 reference fixtures for selective update and variance output. | Variance for changed, unchanged and one-sided activity fields. | Persisted update selection -> baseline diff under SQLite and PostgreSQL. | PASS — 10 SQLite tests pass; 4 PostgreSQL tests skip locally without a DSN and execute in the PostgreSQL CI job; full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Update Baselines) | 54eabd13 / 3c29300a |
| EVM-01 | EV/PV/AC/BAC source selection | Values come from one selected baseline and one status date; all activity and WBS totals reconcile. | Per activity `PV = budget × planned% / 100`; `EV = budget × earned% / 100`; AC sums period actuals and activity/WBS/project expenses; `BAC = sum budget`; delegate CV/SV/CPI/SPI/ETC/EAC/VAC to the formula core. | Baseline budget/date, Data Date, progress, actual/remaining cost, currency. | Baseline working days; Data Date. | `src/construction_pm/scheduling/evm_source.py`, `p6_earned_value_read_model.py`, `p6_earned_value_read_model_api.py`, `http/project_lifecycle_routes.py`, `shared/contracts/p6-earned-value-read-model.v1.schema.json` | `tests/scheduling/test_evm_source.py`, `tests/test_p6_earned_value_read_model.py`, `tests/test_p6_earned_value_http.py`, `tests/test_evm_persisted_integration.py` | IMPLEMENTED_TESTED_PARITY_PENDING | PV uses the explicit linear working-day activity-budget distribution; reference curve/bucket parity is not run. | Add resource-curve/future-period reference fixtures. | PV/EV/AC/BAC for in-progress and completed rows, including WBS/project expenses. | Persisted baseline + current facts -> versioned read model API -> HTTP route and contract schema. | PASS — EVM source, read model, versioned HTTP (5) and persisted integration tests pass; full suite re-verified at the final head. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Earned Value) | 1b121f22 / 1a9dbfea |
| EVM-02 | EV techniques and ETC formulas | 0/100, 50/50, custom and activity percent complete earn distinctly; ETC methods and PF are explicit. | Technique-specific earned percent; ETC remaining cost, PF=1, PF=1/CPI, PF=1/(CPI×SPI), user PF; zero denominators fail closed. | Technique, percent, actual start/finish, costs. | Status date working days. | `src/construction_pm/scheduling/evm_source.py`, `earned_value.py`, `p6_earned_value_read_model_api.py`, `http/project_lifecycle_routes.py` | `tests/scheduling/test_evm_source.py`, `test_earned_value.py`, `tests/test_p6_earned_value_http.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference fixtures for each technique and PF choice are not run. | Add reference fixtures for all technique × ETC combinations. | EV/ETC/EAC/VAC for each technique. | Persisted technique setting -> read model -> versioned HTTP with typed validation. | PASS — targeted technique/ETC and HTTP validation tests pass; full suite re-verified at the final head. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (WBS Earned Value) | bf0424db / 1a9dbfea |
| EVM-03 | WBS aggregation, weighted milestones and future periods | WBS technique inheritance/overrides, weighted milestones and resource-curve/manual future-period PV are supported. | WBS-level technique resolution and weighted milestone earning; explicit `PERIOD_BUCKET_PV` buckets, a `RESOURCE_CURVE_PV` cumulative distribution over the activity working window, or linear activity-budget PV; `RESOURCE_CURVE` Units % Complete earning. | WBS overrides, milestone weights, future-period buckets, curve points, curve technique. | Financial/reporting periods; activity working days. | `src/construction_pm/scheduling/evm_source.py`, `p6_earned_value_read_model.py`, `p6_baseline_activity_repository.py`, `http/project_lifecycle_routes.py`, `shared/contracts/p6-earned-value-read-model.v1.schema.json` | `tests/scheduling/test_evm_source.py`, `tests/test_p6_earned_value_read_model.py`, `tests/test_evm_persisted_integration.py`, `tests/test_p6_earned_value_http.py` | IMPLEMENTED_TESTED_PARITY_PENDING | WBS technique inheritance/overrides, weighted milestones, explicit future-period buckets, resource-curve PV, `RESOURCE_CURVE` Units % Complete and assignment-level cost decomposition are implemented with persisted SQLite integration and a versioned HTTP boundary that accepts only selection plus typed settings. Assignment planned costs must reconcile exactly to the immutable activity budget; each assignment reports its own PV/EV and currency, and a RESOURCE_CURVE activity earns from per-assignment Units Percent Complete (derived from persisted budgeted/actual units) with the weighted result reported on the activity. Curve and bucket inputs are mutually exclusive and no distribution is silently approximated. Version 26 fixtures are not run. | Add Version 26 reference fixtures for WBS overrides, weighted milestones and curve/bucket PV. | WBS override and weighted milestone numeric cases; interpolated curve PV at start, mid-window, weekend and finish. | Persisted WBS settings and curve/bucket inputs -> EVM read model -> versioned HTTP and contract schema. | PASS — targeted EVM, read-model curve, persisted integration and HTTP settings tests pass; full suite re-verified at the final head. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (WBS Earned Value) | f69503ee / 3a780106 / 1a9dbfea |
| EVM-04 | Earned Schedule | Time-based ES/SPI(t) is kept distinct from cost-based EVM. | Earned schedule from PV curve crossing; schedule variance/index in time units. | PV curve, status date. | Reporting periods. | `src/construction_pm/scheduling/earned_schedule.py` | `tests/scheduling/test_earned_schedule.py` | IMPLEMENTED_TESTED_PARITY_PENDING | Reference fixtures for ES boundaries and zero-PV behavior are not run. | Add reference fixtures for ES at project start/finish and flat PV. | ES/SPI(t) for three status dates. | Baseline PV -> earned schedule. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Earned Schedule) | bf0424db |
| INT-01 | XER/XML/XLSX interchange | Supported interchange formats preserve types, units, nulls and round-trip identity. | Versioned field maps, typed canonical values and a round-trip verifier; unsupported mappings are reported explicitly. | Import/export documents. | Imported calendars/time units. | `src/construction_pm/p6_interchange_adapter.py`, `p6_interchange_mapping.py`, `p6_interchange_typed_conversion.py`, `p6_interchange_values.py`, `p6_interchange_verification.py`, `p6_xer_codec.py`, `p6_primavera_xml_codec.py`, `p6_msproject_xml_codec.py`, `p6_xls_codec.py`, `p6_xlsx_codec.py`, `p6_mpx_codec.py` | `tests/test_p6_interchange_roundtrip.py`, `tests/test_p6_interchange_schedule_integration.py`, `tests/test_p6_xer_typed_roundtrip_certification.py`, per-codec tests | IMPLEMENTED_TESTED_PARITY_PENDING | Six codecs (XER, Primavera XML, MS Project XML, XLS, XLSX, MPX) share typed value conversion; the round-trip verifier checks typed equality; the new cross-module test imports XLSX dates, persists an activity, runs the shared scheduler and re-exports the scheduled dates. Licensed provider files for byte-level parity are not available. | Certify byte/semantic parity against authorized XER/XML/XLSX fixtures per format. | Round-trip equality for typed date, Decimal and null fields. | Import -> persist -> shared schedule -> export with real SQLite persistence. | PASS — full suite 3457 passed / 1 skipped with live PostgreSQL; round-trip verifier, per-codec and schedule-integration tests pass. | https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm (Import/Export) | 55fe65f2 / 3c29300a |

### Status summary at this head

| Status | Rows |
|---|---:|
| IMPLEMENTED_AND_PARITY_TESTED | 0 |
| IMPLEMENTED_TESTED_PARITY_PENDING | 24 |
| IMPLEMENTED_BUT_INCOMPLETE | 0 |
| KNOWN_GAP | 0 |
| BLOCKED_BY_EXTERNAL_DEPENDENCY | 0 |

`IMPLEMENTED_AND_PARITY_TESTED` is intentionally zero: no licensed Version 26
project run is available to establish reference equivalence. `BLOCKED_BY_EXTERNAL_DEPENDENCY`
is currently zero because the open items above are implementable in this
repository; they are not waiting on external input.

## Execution ledger

### Stage 1 — Repository, branch and PR inspection

- What was done: fetched `origin/main`, confirmed `main` is contained in the
  branch, reviewed PR #1668 and Issues #1517/#1483/#1468, preserved prior
  commits.
- Commit: none (inspection only).
- Files: none changed.
- Tests: none.
- Open: none for this stage.
- Next: close the documented core gaps without opening a parallel PR.
- Acceptance criterion: real code on the existing branch and PR.

### Stage 2 — Data Date and remaining-start anchoring

- What was done: completed activities keep actual dates; remaining work starts
  at the Data Date; unstarted activities keep CPM early dates; persisted
  milestone duration and contradictory status fail closed.
- Commit: `dba5000b`, `68f9fc92`, `235aed7f`.
- Files: `scheduling/forward_pass.py`, `progress_state.py`,
  `authoritative_schedule.py`, composer/materializer paths, tests.
- Tests: `tests/scheduling/test_progress_data_date_anchor.py` and full suite.
- Open: licensed reference fixtures for Data Date boundaries.
- Next: Resource Dependent status coverage.
- Acceptance criterion: integrated CPM + Data Date tests.

### Stage 3 — Resource Dependent coverage

- What was done: in-progress remaining duration from Remaining Units, each
  driving resource on its own calendar, non-daily/fractional rates, completed
  and nondriving placement, immutable assignment placement ledger.
- Commits: `6c62f5d8`, `139d08dd`, `cbbca438`, `0752f9ee`.
- Files: `scheduling/resource_dependent.py`,
  `scheduling/resource_dependent_placement.py`,
  `p6_persisted_resource_leveling_resolver.py`, tests.
- Tests: resource-dependent and resolver suites.
- Open: shift-aware leveling; reference fixtures.
- Next: LOE and WBS Summary.
- Acceptance criterion: driving/nondriving/in-progress/completed tested.

### Stage 4 — LOE and WBS Summary

- What was done: LOE spans linked neighbours and never drives successors; WBS
  Summary rolls up snapshot-bound descendants; both excluded from leveling and
  float/critical analysis; immutable WBS ancestry.
- Commit: `f813f07f`.
- Files: `scheduling/activity.py`, `forward_pass.py`, `schedule.py`,
  `authoritative_schedule_input_composer.py`,
  `schedule_snapshot_materializer.py`,
  `p6_persisted_resource_leveling_resolver.py`, registry and generated web
  catalog, tests.
- Tests: `tests/scheduling/test_activity_type_scheduling.py`, composer and
  resolver tests, full suite 3019 passed / 129 skipped at the time.
- Open: WBS percent/status aggregation; milestone placement restrictions.
- Next: baseline/EVM source selection.
- Acceptance criterion: real algorithms, not status relabeling.

### Stage 5 — Baseline-based EVM source selection

- What was done: immutable baseline activity budgets/dates/currencies/techniques;
  persisted current-progress composition; PV/EV/AC/BAC selection; WBS rollups;
  formula-core delegation; scoped read-model API; explicit fail-closed cases.
- Commit: `bf0424db`.
- Files: `scheduling/evm_source.py`,
  `p6_baseline_activity_repository.py`, `p6_earned_value_read_model.py`,
  `p6_earned_value_read_model_api.py`, registry, generated catalog, three test
  files.
- Tests: `tests/scheduling/test_evm_source.py` (14),
  `tests/test_p6_baseline_activity_repository.py` (10),
  `tests/test_p6_earned_value_read_model.py` (6); full suite 3049 passed /
  129 skipped in 94.89s at that commit.
- Open: WBS technique inheritance/overrides, weighted milestones, resource-curve
  and manual future-period PV, multi-currency conversion, reference fixtures.
- Next: shift-aware leveling and infeasible matrix, then CI/PR.
- Acceptance criterion: EV/PV/AC/BAC are traceable to one baseline and status
  date; no invented data.

### Stage 6 — This ledger

- What was done: created the sixteen-column matrix and durable execution record.
- Commit: see the commit that adds this file (follows `bf0424db`).
- Files: `docs/engineering/CORE_COMPLETION_EXECUTION_LEDGER.md`.
- Tests: documentation-only change; test suite unchanged.
- Open: row-level parity fixtures; remaining implementation rows.
- Next: run full CI-equivalent checks, update PR #1668, and continue with the
  highest-impact open row (RES-04 shift-aware leveling / CPM-10 infeasible
  matrix).
- Acceptance criterion: every stage and unmet criterion is recorded.

### Stage 7 — Cost attribution, persistence evidence and persisted EVM path

- What was done: PostgreSQL baseline-activity persistence tests and FK error
  mapping; activity expense actuals now enter AC; WBS/project expenses become
  explicit `EarnedValueCostAdjustment` rows included in project totals and only
  in their own WBS rollup; unknown-baseline actual/expense rows fail closed;
  unfinished work without remaining cost fails closed while completed work
  defaults to zero; a SQLite persisted end-to-end EVM integration test runs
  baseline -> progress -> actuals/expenses -> read model.
- Commits: `481a1b0b`, `1b121f22`.
- Files: `scheduling/evm_source.py`, `p6_earned_value_read_model.py`,
  `p6_baseline_activity_repository.py`, registry and generated catalog,
  `tests/scheduling/test_evm_source.py`,
  `tests/test_p6_earned_value_read_model.py`,
  `tests/test_p6_postgres_baseline_activity.py`,
  `tests/test_evm_persisted_integration.py`.
- Tests: EVM source (16), read model (9), persisted integration (1), PostgreSQL
  baseline activity (3, skipped locally without DSN); full suite 3054 passed /
  132 skipped.
- Open: WBS technique inheritance/overrides, weighted milestones, curve/future
  period PV, multi-currency; those remain recorded on EVM-03.
- Next: highest-impact remaining rows (RES-04 shift-aware leveling, CPM-10
  infeasible matrix, ACT-02/ACT-03 aggregation and milestone placement).
- Acceptance criterion: cost facts are never silently dropped or spread, and
  the full persisted path is exercised.

### Stage 8 — Exact-head verification and PostgreSQL CI repair

- What was done: fixed the PostgreSQL baseline-activity fixture to pass calendar
  dates instead of strings, and wired that test file into the dedicated
  PostgreSQL Integration workflow paths and command. Confirmed the PR
  description now reflects the implemented scope and the remaining gaps.
- Commits: `750d721f`, `4d569a1c`, `78d78414`.
- Tests: local full suite 3055 passed / 132 skipped; exact-head CI 9/9 on
  `78d78414` (Python 3.11/3.12/3.13, Web, PostgreSQL, four client typechecks).
- Open: PR remains Draft because the acceptance criteria below are not all
  met; marking Ready or merging now would present incomplete rows as complete.
- Next: implement the remaining matrix rows or obtain a licensed reference run
  before claiming parity.
- Acceptance criterion: CI is green on the exact pushed head with no weakened
  tests.

### Stage 9 — Closure of the seven mandatory implementation rows

- What was done:
  - CPM-10: codified the infeasibility matrix with stable codes and severity,
    marked the unreachable backward-bound guard as defensive and fail-closed,
    wrapped evaluator failures as `SCHEDULE_INFEASIBLE:<CODE>`, and exposed
    diagnostics in the Schedule Query FACT/EXPLANATION/FILTER projections with
    selection scoping.
  - ACT-02: rolled up duration-weighted percent complete and derived status over
    snapshot-bound WBS ancestry and exposed them in the Schedule Query fact;
    task rows return `None` so persisted facts are not duplicated.
  - ACT-03: enforced zero-duration milestone invariants and verified all four
    relationship types on both milestone types, because the Release 26 target
    removed the obsolete pre-24.12 restriction. Updated the provider reference
    metadata and regenerated the web catalog.
  - RES-04: added shift/time-window capacity with fail-closed overlapping
    windows, cross-project priority thresholds and exact post-leveling
    assignment-cost recomputation.
  - BAS-02: implemented scoped field/activity selection, preview/apply, a new
    immutable target baseline, and explicit variance comparison; wired the
    PostgreSQL test file into the live CI job and command.
  - EVM-03: implemented WBS technique inheritance/overrides, weighted
    milestones, explicit future-period buckets, `RESOURCE_CURVE` Units %
    Complete and interpolated resource-curve PV over the activity working
    window, with persisted SQLite integration and fail-closed curve validation.
  - INT-01: added the round-trip verifier, lossless typed values and a real
    cross-module import -> persist (SQLite) -> shared schedule -> export test.
- Commits: `ed26aef7`, `72a18596`, `2bd88bf4`, `4c851b75`, `f69503ee`,
  `54eabd13`, `55fe65f2`, `ddff9af7`, `e210f5c1`, `b7483eca`, `3c29300a`,
  `3a780106`; ledger commits `12771e14` and `66072977` follow, then this
  final evidence update.
- Files: scheduling diagnostics, evaluator, Schedule Query projection,
  activity/schedule WBS and milestone paths, resource leveling and cost
  recalculation, baseline update, EVM source and read model, interchange
  adapter/values/verification/codecs, PostgreSQL workflow, tests, provider
  metadata and generated web catalog, this ledger.
- Tests at the final implementation head: full suite 3193 passed / 133 skipped
  / 2 warnings in 58.95s with `PYTHONPATH=src py -3 -m pytest -q`. The skipped tests are the
  live PostgreSQL suite without a local DSN; that suite executes in the
  dedicated CI job. Targeted coverage added: infeasibility matrix, evaluator
  wrapping, scoped query diagnostics, persisted WBS summary progress, milestone
  relationship matrix and persisted placement, shift capacity and overlap
  rejection, cross-project priority, cost recalculation, baseline update (10
  SQLite + 4 PostgreSQL), EVM WBS/milestone/bucket/curve integration,
  interchange round-trip and import/persist/schedule/export.
- Exact-head CI on the final code head `66072977`: 9/9 green. ConstructionPM CI
  run `41392001760` (jobs 125105219025 `test (3.11)`, 125105219148
  `test (3.12)`, 125105219176 `test (3.13)`); PostgreSQL Integration run
  `41392001753` (job 125105218931 `postgres`); Client Typecheck run
  `41392001902` (jobs 125105219370 `apps/desktop`, 125105219580
  `apps/client-sync`, 125105219618 `apps/mobile`, 125105219736 `apps/web`);
  ConstructionPM Web CI run `41392001782` (job 125105219108 `web`). All
  concluded `success`. The prior code head `3c29300a` was also 9/9 green
  (runs `41390618837`, `41390618603`, `41390618649`, `41390618561`). This
  ledger-only commit does not change code.
- Open: no matrix row is `IMPLEMENTED_BUT_INCOMPLETE` or `KNOWN_GAP`. No
  licensed Version 26 reference run exists, so no row is
  `IMPLEMENTED_AND_PARITY_TESTED`; external parity fixtures remain the only
  outstanding evidence.
- Next: exact-head CI verification, PR description update, and external parity
  fixtures when an authorized reference environment is available.
- Acceptance criterion: the seven mandated rows have real code and regression
  coverage; remaining limitations are recorded rather than relabeled.

### Stage 10 — HTTP exposure of baseline roles, conversion and earned value

- What was done:
  - CPM-05: the activity short-name endpoint now resolves a unique
    project-scoped short name to the full activity identifier and fails closed
    on ambiguity or a non-driving match; the ledger row now reflects the real
    implementation instead of the earlier "not exposed" note.
  - BAS-01: summary baseline roles (PROJECT/PRIMARY/SECONDARY/TERTIARY) are
    assigned through a revision-guarded, append-only audited slot, and a
    cross-project conversion copies either source current values or a source
    baseline into an immutable target; both are exposed through versioned APIs,
    HTTP routes and JSON schemas.
  - EVM-01/02/03: `P6EarnedValueReadModelAPI` accepts an optional contract
    version and typed settings; the read-model service resolves the project
    working calendar per scope through `resolver_provider`; the new
    `POST /api/projects/{project_id}/p6/earned-value` route validates unknown
    keys, dates, guarded decimals, technique overrides, milestones, buckets and
    curves, and maps fail-closed errors to 400/403/404/409. Preview composition
    binds persisted baseline activities, current activities, period actuals,
    expenses, WBS hierarchy, assignments and the persisted calendar registry.
  - The versioned payload contract is published as
    `shared/contracts/p6-earned-value-read-model.v1.schema.json`; a contract
    test asserts the required key sets and version constants.
- Commits: `2609330e` (CPM-05), `08d7524d` + `b4bd4430` (BAS-01), `1a9dbfea`
  (EVM HTTP exposure, typed API, schema and preview wiring).
- Files: `http/project_lifecycle_routes.py`, `http/production_composition.py`,
  `preview/runtime.py`, `p6_earned_value_read_model.py`,
  `p6_earned_value_read_model_api.py`, baseline assignment/conversion modules,
  `shared/contracts/p6-earned-value-read-model.v1.schema.json`,
  `src/construction_pm/p6_code_reference.py`, tests, this ledger.
- Tests: full suite at code head `1a9dbfea` reported 3280 passed / 139 skipped
  / 2 warnings in 49.16s with `PYTHONPATH=src py -3 -m pytest -q`; the
  skipped tests are the live PostgreSQL suites without a local DSN and execute
  in the dedicated PostgreSQL CI job. Targeted coverage added:
  `tests/test_p6_earned_value_http.py` (5 route/contract tests) and a persisted
  preview EVM round trip in `tests/test_preview_runtime.py`.
- Open: multi-currency/financial-period conversion and licensed Version 26
  reference fixtures remain unproven. `gh` is not installed on this
  workstation, so exact-head CI status and the PR body cannot be updated from
  here without forbidden credential extraction; the PR stays Draft.
- Next: exact-head CI query from an environment that has `gh`, then external
  parity fixtures when an authorized reference environment is available.
- Acceptance criterion: every claimed core capability is reachable through a
  versioned server-side boundary and exercised by executable tests, with
  unproven parity recorded honestly.

### Stage 11 — Main sync, live PostgreSQL reproduction and exact-head CI

- What was done:
  - Merged `origin/main` (`ea4e1ce9`) into the branch as `ece716f8`. The only
    conflict was a duplicated Gantt Monday-tick assertion in
    `apps/web/e2e/preview-e2e.mjs`; the branch kept its existing stronger
    assertion instead of duplicating it. Web unit tests, typecheck and the web
    CI job pass on the merged tree.
  - The merge made the PR mergeable again, which unblocked the `pull_request`
    workflows that GitHub had stopped creating while the branch was dirty.
    The first exact-head run then exposed real failures that the local
    DSN-less suite could not see:
    - `psycopg 3.3` returns JSONB columns as Python objects, so
      `calendar_work_hours_repository._row_to_rule` must accept an
      already-decoded list as well as a JSON string. Fixed without changing
      the stored format or any schedule semantics.
    - The two new PostgreSQL baseline tests advanced only a subset of rows to
      a new project revision (correctly rejected as a mixed-revision state) and
      asserted `500` for a variance computed from a two-decimal seeded budget
      (`500.00`). The tests now advance the whole set and assert the exact
      Decimal result; no implementation expectation was weakened.
  - Installed an embedded PostgreSQL server on the workstation
    (`pgserver`, PostgreSQL on `127.0.0.1`) to run the live suite locally
    instead of reporting PostgreSQL coverage as skipped.
- Commits: `ece716f8` (main sync), `a0823f4c` (PostgreSQL fixes and corrected
  test expectations); this ledger update follows them.
- Verification:
  - Dedicated PostgreSQL command reproduced 2 failures and 136 passes before
    the fix; after the fix all 6 baseline-activity tests pass.
  - Full suite with live PostgreSQL on a clean database:
    3457 passed / 1 skipped / 2 warnings in 94.86s. The remaining skip is a
    platform-specific test, not a DSN skip.
  - Exact-head CI on `a0823f4c`: 9/9 green. ConstructionPM CI run
    `41578994058` (jobs 125729111480 `test (3.11)`, 125729111308
    `test (3.12)`, 125729111065 `test (3.13)`); PostgreSQL Integration run
    `41578994123` (job 125729111395 `postgres`); Client Typecheck run
    `41578994028` (four typecheck jobs, overall success); ConstructionPM Web
    CI run `41578994030` (job 125729111534 `web`). All concluded `success`.
- Open: no licensed Version 26 reference run exists, so no row is
  `IMPLEMENTED_AND_PARITY_TESTED`. The PR body is still the older
  `3055 passed / 78d78414` description because the GitHub API requires
  authentication to edit it and credential extraction is forbidden; the PR
  remains Draft and is **not** merged.
- Next: update the PR description from an authorized environment, then add
  external parity fixtures when a licensed reference environment is available.
- Acceptance criterion: exact-head CI is green with real PostgreSQL execution,
  no test was skipped or weakened to obtain it, and all unproven parity remains
  recorded.

### Stage 12 — Gantt `INVALID_GANTT_DATA` root-cause fix and full backend gate

- What was done: the shared-core forward pass no longer normalizes a completed
  activity's recorded actual dates. `normalize_start` moves a date forward to the
  next working day and `normalize_finish` moves it backward to the previous one, so
  actual start and actual finish recorded on the same non-working day crossed and
  published `start > finish`. That inverted bar is what made the workspace abort with
  `INVALID_GANTT_DATA` for `CUBI-REF-003-ACT-0056` and `CUBI-REF-003-ACT-0140`. Both
  completed branches — the task branch and `_schedule_level_of_effort` — now preserve
  the recorded interval verbatim; `Activity` already guarantees
  `actual_finish >= actual_start`. In-progress and not-started placement still
  normalizes through the calendar, which is correct for work that has not happened.
- Root cause confirmed three independent ways: live before/after over
  `GET /api/v2/workspace/control-room/read` against an isolated copy of the preview
  database; a direct measurement that bypasses `forward_pass` and feeds the two
  normalizers the dates and calendar read straight out of
  `calendar_master_snapshot.snapshot_json`; and a full reconciliation of all 180
  published activities against `activity_master`. The same normalization had silently
  truncated the recorded actual finish of 70 of the 139 completed activities.
- Commits: `d65e3e752` (task branch + 29 regression tests + evidence),
  `3e56635d9` (level-of-effort branch + 18 further regression tests + authority
  section), `45bf40c63` (fidelity-matrix resolution status).
- Full backend suite at `45bf40c630c0b544b9270828ff17ffd0271a8e15`:
  **8281 passed / 394 skipped / 0 failed / 0 errors / 17 subtests passed.**
  Measured with a chunked driver rather than one process: `git ls-files 'tests/**.py'`
  yields 851 files, all unique, split into 22 disjoint chunks of at most 40 files
  (`split -l 40`), each run as `py -m pytest <chunk files> -q --tb=line
  -p no:randomly`. Every one of the 22 chunks returned exit code `0`, and no chunk log
  contains a `FAILED` or `ERROR` marker. Wall clock 12:27:23 → 14:26:10 local on
  2026-12-13.
  - Why chunked: the single-process full run was `SIGKILL`ed at roughly 80% under
    memory pressure on this 2-core, 8 GB host, which yields no trustworthy summary at
    all. Chunking bounds the blast radius per process.
  - Honest scope of the figure: this is an aggregate over a proven-disjoint file
    partition, not the transcript of one pytest process. Because the partition is
    disjoint and each chunk's own exit code is the pass signal, no test is counted
    twice and no failure is masked. The slowest chunk (`test_preview_*` /
    `test_production_runtime_*`, 40 files) alone took 28m38s.
  - The only commit created while the run was in flight was `45bf40c63`, which touches
    `docs/engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md` only and has a zero-file
    delta against `3e56635d9` under `src/`, `tests/` and `apps/`. The measured source
    tree is therefore the tree of the recorded head.
- Focused gates on the same head: new regression file 47 passed;
  `tests/scheduling/` 1687 passed / 32 skipped;
  `tests/p6/ tests/backend_p0/ tests/architecture/` 289 passed; authoritative schedule,
  progress/workspace/round-trip and exchange/fidelity selection 405 passed / 6 skipped
  with exit code 0.
- Test-worthiness proved, not asserted: with the level-of-effort fix temporarily
  reverted, 7 of the 18 new tests fail with
  `ValueError: level-of-effort actual dates are invalid:LOE-1`; the pre-fix task branch
  fails 16 of 29. With the fixes applied all 47 pass, and the parked file was restored
  byte-identically (sha256 `276e4031c4f597bbea22616d5bd76ceb5a24e2fc01783cdc7076c22e61e76bee`).
- Merge state measured read-only, not yet landed: `origin/main` at `2d8b19345`,
  merge-base `314f64e8a`, branch 23 ahead / 20 behind. `git merge-tree --write-tree`
  produces `8bfe34da4` with no conflict; 351 files arrive from main, 45 of them Python,
  and exactly three files overlap: `forward_pass.py`,
  `http/project_lifecycle_routes.py`, `preview/runtime.py`. The combined `forward_pass.py`
  blob keeps both completed branches (lines 385 and 687) and places main's
  `_suspend_split_remaining_span` (PRO-004 `ef7b090ab`, defined at 216, called at 734)
  inside the `elif progressed:` branch, so the two changes are structurally disjoint.
  All three combined blobs pass `py_compile`.
- Not yet verified, deliberately left open: browser-rendered Gantt witness on Preview,
  the seven-project inverted-bar sweep re-measured on the fixed tree, and a refreshed
  workbook round-trip witness at this head. None of these is claimed as done.
- Acceptance criterion for closing this stage: the figure above comes from exit codes
  and per-chunk transcripts on the recorded head, no test was deselected, skipped, or
  weakened to obtain it, and the unproven items remain named.

### Stage 13 — cross-project Gantt sweep re-measured on the fixed tree; browser witness measured as blocked

- What was done: the stale 2026-12-11 seven-project probe was replaced with a sweep run at
  head `673683c88` (`docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/cross-project-sweep.py`,
  output `cross-project-sweep.json`). A preview server was started against an isolated copy
  of `.preview/cubi-preview.sqlite3` and every project was read through
  `GET /api/v2/workspace/control-room/read`, the route the workspace client consumes. The
  user's source database was not written to.
- Result: 6 of 6 projects returned `200`; **0 inverted bars**; **0 of 421 completed
  activities that publish a bar** published a date other than the one recorded in
  `activity_master`; 0 invalid `progressPercent`; 0 non-boolean `critical`. `CUBI-REF-003`
  still reports its 3 valid negative-float activities
  (`ACT-0138`, `ACT-0139`, `ACT-0141`), which is the sweep's own proof that the float cells
  were inspected rather than defaulted to zero.
- Two coverage gaps inside that pass are recorded rather than smoothed over: `rt-fix-test`
  publishes `gantt = null` for all 14 of its rows, so its zero counts examined nothing, and
  `CUBI-DAM-001` has no rows in this preview database at all, so it is reported as absent,
  not as verified and not replaced with a synthetic stand-in.
- Browser-rendered witness: **attempted, not achieved, with the blocking measurement**
  (ROOT-CAUSE §5.6). The bundle was built from this head (exit 0, 5 bundles) and the real
  in-app browser signed in through the persona form. `CUBI-REF-003` opened, then the client
  aborted its own read: the 346,792-byte response measures **56.2 s and 70.4 s** from this
  server against `API_REQUEST_TIMEOUT_MS = 45_000`, so the page renders the workspace
  failure card with reference `NETWORK_TIMEOUT`. `preview-rps-01` read in 0.3 s and rendered
  without `INVALID_GANTT_DATA`, but no observation of its DOM could be captured: every
  snapshot, script evaluation and console listing hit the automation host's 15 s
  per-operation ceiling while the page kept loading, and a screenshot is refused without a
  visible Browser surface (`NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`). **No Gantt screenshot
  exists and none is claimed.** The finding that the affected project exceeds the client's
  request budget on this host is itself unresolved and is now the blocker for this witness,
  not the Gantt defect.
- Recorded while seeding an experiment: `activity_master.actual_start` / `actual_finish`
  edits in an isolated copy do not move a published bar. The read route's authoritative
  input is `schedule_input_snapshot.canonical_payload`. A date-seeding witness must rewrite
  that payload or it silently tests nothing.
- This stage changes documentation and evidence files only; no file under `src/`, `tests/`
  or `apps/` differs from `673683c88`.
- Acceptance criterion: the sweep figures come from HTTP responses of the served build at
  the recorded head, every zero is accompanied by the count it inspected, and the browser
  witness stays open until a rendered Gantt is captured on a host where the read fits the
  client budget.

### Stage 14 — origin/main merged into the branch and the merged tree gated

- Branch state before the merge, read from real git: `feat/stage2-ai-assistant-v1-completion`
  at `fb940c7ea` (pushed, 0 unpushed, tracked tree clean), merge-base `314f64e8a`, and
  `origin/main` had moved twice since the last probe — `2d8b19345` → `74a3db721` →
  `13dd9d032` — so the earlier static probe against `2d8b19345` was discarded rather than
  reused. Measured divergence at merge time: **54 behind / 30 ahead**.
- Merge: `git merge --no-edit 13dd9d032…` produced **`6b0434ec1`** with **no conflicts**.
  It brings **668 files** into the branch: 532 docs, 67 `apps/web` (25 of them non-test
  client source), 37 `src`, 31 `tests`. `main` itself was not touched; the merge is on this
  branch only, and no force-push was used.
- Shared-file attribution, read against the **pre-merge** branch tip rather than from the
  merge output: exactly six files were changed on both sides —
  `scheduling/forward_pass.py`, `http/project_lifecycle_routes.py`, `preview/runtime.py`,
  `p6_resource_master_repository.py`, `deployment/production_runtime.py`,
  `ENGINEERING_PAGE_FIELD_HELP_MATRIX.md`. `forward_pass.py` keeps all three behaviors in
  the combined blob: the completed task branch preserving recorded actuals (line 687), the
  completed level-of-effort branch preserving them too (line 382), and main's
  `_suspend_split_remaining_span` (PRO-004 `ef7b090ab`, defined at 216, called at 734 inside
  the `elif progressed:` branch). The only hunk main contributes inside `forward_pass` is
  that call-site replacement, so the two changes remain structurally disjoint.
- Compile gate on the merged tree: all **80** Python files the merge brings in were
  `compile()`-d — **80 clean, 0 failures**. This gate is separate from the suite because
  `ast.parse` accepts some constructs that only `compile()` rejects.
- Test gates on the merged tree, single process at a time (2.5 GB free of 8 GB on this
  4-thread host):
  | gate | result |
  | --- | --- |
  | `tests/scheduling/test_completed_activity_actual_dates.py` + main's three suspend/resume suites | **73 passed**, exit 0, 24.45 s |
  | `tests/scheduling/` | **1687 passed, 32 skipped, 0 failed**, exit 0, 7 m 41 s |
  | `npm run typecheck` (client) | clean, exit 0 |
- Functional witness re-run on the merged tree: the six-project Gantt sweep was executed
  again against a preview server started **from the merged working tree** on port 4479 over
  the same isolated database copy (`cross-project-sweep-merged-6b0434ec1.json`, head stamped
  `6b0434ec1`, measured 2026-12-14). Result is identical to §5.5 of the root-cause
  document: 6 of 6 `200`, **0 inverted bars**, **0 of 421 completed activities that publish
  a bar** carrying a non-recorded date, `CUBI-REF-003` still reporting its 3 valid
  negative-float activities. The two coverage gaps were re-confirmed, not smoothed over:
  `rt-fix-test` publishes 0 bars for 14 rows and `CUBI-DAM-001` is still absent from this
  database.
- Not re-run at this head, and therefore not claimed: the chunked full backend suite
  (2 hours of wall clock on this host; the merge adds 31 test files and 37 `src` files from
  main, which is exactly the population that gate exists to cover), the browser-rendered
  Gantt witness (blocked by the 56–70 s read against the client's 45 s budget, Stage 13),
  and the workbook round-trip witness. The web build was not re-emitted, so the merged
  client bundle on disk is stale relative to the 25 changed client sources.
- Housekeeping: the preview server started for this stage (port 4479) was closed; the
  `:4216` and `:4299` servers belong to other lines and were left running.
- Acceptance criterion: every figure above is the real exit code or HTTP response of the
  named command on the merged tree at `6b0434ec1`, with no test deselected and no
  configuration weakened to obtain it.

### Stage 15 — second main sync (`6c4754218`) and the witness re-stamped at the PR head

- After Stage 14 was pushed, `origin/main` moved one more time: `13dd9d032` → **`6c4754218`**
  (`test(audit): SC-24 — the checker reads the blob … (#2438)`). Measured from the merge-base
  `13dd9d032`, that delta is **1 commit / 9 files**, and the overlap with this branch's own
  changed files is **0 files** — it is audit evidence under `docs/audit` and
  `docs/workspace/evidence/sc24-checker-read-normalization-2026-12-14/`.
- Merge: `git merge --no-edit 6c4754218` produced **`28892afc0`** with **no conflicts**.
  A `merge-tree --write-tree` dry run taken *before* the merge agreed (`3a9ff631aa`, no
  conflict output), and `git diff --shortstat origin/main...HEAD` now reports
  **141 files, +38590 / −324** as this branch's only remaining delta against main. `main`
  was not written to and no force-push was used.
- Gate carry, proven rather than repeated: `git diff --name-only 6b0434ec1 28892afc0` lists
  13 files, all under `docs/`, and **0 files** under `src/`, `tests/` or `apps/web/`. Because
  the executable tree is byte-identical to `6b0434ec1`, the Stage 14 figures carry to this
  head by blob identity: `tests/scheduling/` **1687 passed / 32 skipped / 0 failed**, the
  focused regression plus suspend/resume slice **73 passed**, `npm run typecheck` clean.
  They were not silently re-labelled as new runs.
- Compile gate for what the merge actually brings: the **4** Python files in the delta were
  `compile()`-d — **4 clean, 0 failures**.
- Functional witness re-run at the exact PR head: a preview server was started from the
  merged tree on port 4479 and the six-project sweep re-executed, stamped
  `head=28892afc0`, `measured_at=2026-12-14`
  (`docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/cross-project-sweep-merged-28892afc0.json`).
  This run used a **fresh** isolated copy of the preview database, taken through the SQLite
  backup API rather than a file copy, because the earlier `iso.sqlite3` had been written to
  by the abandoned actual-date seeding experiment described in §5.5; the copy reports
  **574 activity rows**, matching the source. Result is unchanged: **6 of 6 projects `200`**,
  **0 inverted bars**, **0 of 421 completed activities that publish a bar** carrying a
  non-recorded date, **0 invalid progress**, **0 non-boolean critical**, and the same three
  genuine negative-float activities (`ACT-0138/0139/0141`). Population read across the six
  projects: 574 rows, 560 Gantt bars, 424 completed activities. The two coverage gaps stay
  open: `rt-fix-test` publishes 0 bars for 14 rows, `CUBI-DAM-001` is absent from this database.
- Still not claimed at this head: the chunked full backend suite (its exact-head witness is
  CI), the browser-rendered Gantt witness (56–70 s read against the client's 45 s budget),
  the workbook round-trip witness, and a re-emitted web build (the on-disk client bundle
  remains stale relative to the 25 client sources main brought in).
- Housekeeping: this stage's server (PID 25580, port 4479) was terminated; `:4216` (PID 14364)
  and `:4299` (PID 15252) were confirmed still listening and untouched. Work stayed
  single-process throughout on a host with 2.2 GB free of 8 GB.

### Stage 16 — PR opened and downstream consumers re-measured on the merged tree

- Push: `ffba7bab3..00a8f3aa2`, verified with `git rev-list --count origin/<branch>..HEAD` =
  **0**. Pull request **#2442** opened against `main` from
  `feat/stage2-ai-assistant-v1-completion` at `00a8f3aa2` (non-draft, `mergeable: MERGEABLE`).
  No merge has been performed; `main` is untouched and no force-push was used.
- Downstream-consumer gate (matrix row A5) executed on the merged tree at `00a8f3aa2`,
  single process, `PYTHONPATH=src`: 16 suites that consume the scheduler output rather than
  produce it — `test_schedule_evaluator.py`, `test_schedule_snapshot_materializer.py`,
  `test_authoritative_schedule_{query,snapshot_composer,validation}.py`,
  `test_activity_scale_snapshot_completeness.py`,
  `test_schedule_input_snapshot_repository.py`,
  `test_p6_earned_value_{http,read_model,period_series}.py`,
  `test_project_xlsx_export.py`, `test_report_export.py`, `test_metrics_export.py`,
  `test_preview_cost_register.py`, `backend_p0/test_workspace_read_provider.py`,
  `p6/test_activity_registry_alias_resolution_20261003.py` →
  **277 passed, 4 skipped, 0 failed**, exit 0, **130.53 s**
  (console capture kept locally as `downstream_00a8f3aa2.log`, not committed). The
  live-PostgreSQL variants of the EVM and
  schedule-settings suites were excluded from this slice and are covered by the `postgres`
  CI job instead.
- Exact-head CI at `00a8f3aa2`, read from `commits/<sha>/check-runs` (not from stale commit
  statuses): `typecheck (apps/web)`, `typecheck (apps/desktop)`, `typecheck (apps/mobile)`,
  `typecheck (apps/client-sync)`, `postgres` and `web` **completed / success**; the three
  `test (3.11 / 3.12 / 3.13)` jobs of `ConstructionPM CI` were still **in_progress** when this
  stage was written. Those three jobs are the witness for the full backend population on the
  merged tree, which was not re-run locally (Stage 14).
- Three Vercel commit statuses (`consttruction-pm-platform-public`,
  `consttruction-pm-platform-web`, `cubi-web-preview`) reported **FAILURE** with a target URL
  carrying `upgradeToPro=build-rate-limit`. That is a genuine build-rate refusal on the
  account, not a stale-status artifact, and it is recorded rather than worked around.
- Merge policy for this PR: merge only when the real `test (3.x)` check runs on `00a8f3aa2`
  report success. The Vercel rate-limit refusal is reported to the owner as a blocker that
  cannot be cleared from code.

### Stage 17 — workbook round-trip witness driven again at the current head (mission phase B)

The last witness bundle predates this branch's workbook work: it measured 24 source rows over
seven datasets at `b26cc97fa` (2026-12-11) and 450 field values at `ae3e3474` (2026-12-12).
Phase B requires the same driver re-run against the head that now carries constraints, codes,
UDFs, baselines and roles, on a non-empty fixture.

- Interface drift found first: the committed driver calls `harness._seed_entities(app, cookie,
  SRC)`, but the harness signature is now `(runtime, app, cookie, project_id)`, so the run died
  with `TypeError: _seed_entities() missing 1 required positional argument: 'project_id'`. Both
  call sites (`witness.py:430` and `witness.py:672`) were given the `runtime` argument; the two
  other harness seams the driver reaches into, `P6ActivityMasterAPI.create(self, activity, *,
  auth_context)` and `_register(runtime, dataset, project_id, identity)`, were checked
  statically and still match. Committed as `2be15fe26`.
- Witness run: `py -3 witness.py --out … --pytest-log <label>=<path>` ×29 → exit **0**,
  evidence in
  [`workbook-roundtrip-2026-12-14/roundtrip.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/workbook-roundtrip-2026-12-14/roundtrip.json).
  The first successful drive stamped `run.head = 3e8f82381`; the bundle that is committed here
  was re-stamped on the merged tree at `run.head = b22a5b4dc` (Stage 19), 29 attached logs, exit
  **0** in **32 s**, and the figures below are that re-stamped run.
- Fixture is not empty and is not synthetic-substituted: **64 source rows across 15 datasets**
  (`activities 4`, `assignments 2`, `baseline_activity_values 3`, `baselines 2`, `calendars 5`,
  `code_assignments 4`, `code_definitions 6`, `constraints 6`, `costs 2`, `relationships 4`,
  `resources 3`, `roles 3`, `udf_definitions 6`, `udf_values 10`, `wbs 4`), `zero_row_fixture:
  false`, source project `wb-rt-src`, distinct target project `wb-rt-dst`.
- Measurement limit found in the same pass, recorded rather than smoothed over:
  `baseline_activity_values` is compared on `baseline_id` alone, not on a composite
  `(baseline_id, activity_id)` key like the code and UDF sheets use, so its 3 fixture rows
  collapse to **2** comparison rows on each side (16 field values instead of 24) and
  `source_rows` reads back as 2. All three rows *are* durable —
  `persistence.delta_equals_created.baseline_activity_values = 3` — and no row appears as
  `source_only_rows` or `target_only_rows`, but the field-level count for that dataset is
  therefore one row short of the fixture. Fixing the key is a witness-tool change, not a product
  change, and is left open here.
- Field-level comparison: **62 rows / 493 field values compared, 491 exact, 2 documented
  semantic transformations, 0 unexplained mismatches, 0 unsupported**, and
  `comparison.source_only_unexpected = []`. The 2 documented rows are the WBS root pair in the
  `wbs` dataset (`WBS-wb-rt-src` expected-only, `WBS-wb-rt-dst` target-only) — the identity of
  the root node changes by design, which is the `wbs_root_policy` behaviour under test.
- Export → apply → re-export: export `22702` bytes sha256 `73f72a8d…`, apply `200` with
  `atomic: true` and `created_count 60`, persistence `delta_equals_created` summing to the same
  60, re-export `22777` bytes sha256 `b1e49377…`. Staging trail reached all seven stages
  (`upload, mapping, validation, conflict_detection, preview, commit, results`) with
  13 `STAGE_COMPLETE`/audit entries, `mapping.fields_mapped 121`, `fields_unmapped 0`,
  `validation.errors 0`, `commit.records_persisted 60`, `rolled_back: false`.
- Idempotency and refusal scenarios, each with its own number: replay `200` /
  `replayed: true` / `replay_created_count 60`; same key with a different payload → `409
  EXCHANGE_IDEMPOTENCY_KEY_REUSE`; viewer apply → `403 EXCHANGE_PERMISSION_DENIED` while viewer
  export and preview stay `200`; foreign tenant export and preview `403`;
  `rows_written_by_refused_roles: false`. Injected `ACTIVITY_PERSISTENCE_FAULT` → `400`,
  `nothing_written: true`, `rolled_back: true`, same-key retry then writes the 60 rows again
  (`200`, not a replay). Constraint refusals: 6 codes with row/field detail
  (`CONSTRAINT_ACTIVITY_NOT_FOUND`, `CONSTRAINT_ACTIVITY_TYPE_UNSUPPORTED:Level of Effort`,
  `CONSTRAINT_DATE_REQUIRED`, `CONSTRAINT_ID_DUPLICATE_IN_FILE`, `DUPLICATE_CONSTRAINT_TYPE`,
  `INVALID_CONSTRAINT_TYPE`), `nothing_written: true`, staging `blocked`; constraint rollback
  `3` create calls reached before the fault and `nothing_survives_the_rollback: true`. Invalid
  reference `ACTIVITY_WBS_NOT_FOUND` and the unknown-sheet/bad-row probe
  (`EXCHANGE_COLUMN_UNKNOWN`, `EXCHANGE_ROW_ARITY`, `WORKBOOK_SHEET_UNKNOWN`) both left
  `table_counts_unchanged: true`. `source_untouched: true` — the fixture project kept its
  fingerprints, so nothing was written back into the source.
- Regression attachments: 29 per-module pytest logs under
  [`workbook-roundtrip-2026-12-14/logs/`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/workbook-roundtrip-2026-12-14/logs),
  every one ending in its own `EXIT=0` line, `regression_exit_zero: true`. Per the evidence file's
  own rule (`counts_are_unique`) these module counts are reported per module and are **not** added
  into a single total, because the modules share fixtures.
- What the driver's exit code means, from `witness.py:993`: it returns 0 only when
  `unexplained_mismatch == 0`, `comparison.source_only_unexpected == []`,
  `source_untouched.unchanged`, the constraint-refusal scenario wrote nothing, its
  `well_formed_pending_row_errors` list is empty, and the constraint rollback leaves nothing
  durable. All six conditions held; the file itself is not trusted to be honest about them
  because the printed summary and the JSON are produced from the same measured payload.
- Not claimed here: the browser-driven workbook flow (task #8) and a `REAL_ACCOUNT_VERIFIED`
  status; this is the in-process HTTP/app-runtime witness over the committed routes.

### Stage 18 — exact-head CI at `dd71179e0` reported red; both causes fixed at the cause

- `ConstructionPM CI` on `dd71179e0`: **3 failed, 8952 passed, 25 skipped** on each of
  `test (3.11)` (867.35 s), `test (3.12)` (759.24 s) and `test (3.13)` (644.44 s). The same
  three node IDs on all three interpreters, so this is a deterministic break, not a flake. The
  four `typecheck` jobs, `postgres` and `web` were success.
- Cause 1 — `tests/integration/test_exchange_postgres_live.py::test_live_postgres_exchange_apply_replay_and_idempotency_conflict`
  and `::test_live_postgres_exchange_failure_rolls_back_every_row`:
  `AttributeError: '_ResourceAPI' object has no attribute 'calendar_repository'`. This branch's
  commit `cba538bc2` added the eager read
  `self.resource_api.calendar_repository.list(scope)` in
  `exchange_application._validate_resource_dataset` (`src/construction_pm/exchange_application.py:3359`),
  which is part of the real `P6ResourceAPI` contract; the hand-written test double did not model
  it. Fixed on the test side, not in production code: the double now takes a
  `PostgresCalendarMasterRepository` over the same connection (`ab85dad2c`, +16/−2). The fixture
  CSV leaves `calendar_id` blank (`RESOURCE_COLUMNS` index 4), so no validation outcome changes —
  the assertion set is untouched. Verified locally: the file compiles, both node IDs collect, and
  the module reports `1 skipped` without `CONSTRUCTION_PM_POSTGRES_DSN`. `origin/main` was proven
  green on its own last CI runs, so the break is branch-only. The other line's Postgres listener
  (PID 17908 on `:5432`) was **not** attached to; the `postgres` CI job remains the executing
  witness for these two tests.
- Cause 2 — `tests/p6/test_public_page_proof_parity.py::test_matrix_json_twin_agrees_with_the_markdown`:
  `twin disagrees with the markdown for ['ENG-WS-EXCHANGE']`. `cba538bc2` promoted that markdown
  row to `WIRED_WRITE` (workbook import/apply proved) without refreshing its machine-readable
  twin. The twin row in `ENGINEERING_PAGE_FIELD_HELP_MATRIX.json` now mirrors the markdown's four
  evidence paths and status (`3e8f82381`); `source_status` stays `PARTIAL` deliberately. The
  parity suite passes **12/12** locally on the merged tree. The generator
  `scripts/generate_master_page_matrices.py` was deliberately not run, because it rewrites
  hand-audited markdown rows.
- Neither failure was cleared by weakening a gate, skipping a test, or changing configuration.
- Terminal state of those runs, read from `commits/dd71179e0/check-runs` on
  `consttruction-pm/consttruction-pm-platform`: `test (3.11)`, `test (3.12)` and `test (3.13)`
  are all **completed / failure**. The head that carries the two fixes is therefore not this one,
  and Stage 19 pushes it.
- Operational note: every push restarts the three `test (3.x)` jobs (~11–15 min each), so the
  Stage 17/18 evidence and the third main sync (Stage 19) are pushed as one batch instead of one
  push per commit.

### Stage 19 — third main sync (`f7aa8d4d4`) and the gates re-measured on that combined tree

- `origin/main` had moved again after Stage 15: `6c4754218` → `25f96e7ee` (RES-007 future-period
  assignment buckets) → `f7aa8d4d4` (migrations body-change detection, #2441). The delta from the
  merge-base is **130 files, +20244 / −98**, of which **7** are under `src/`, **4** under `tests/`
  and **6** under `apps/web/` — unlike the Stage 15 sync, this one moves executable code, so no
  gate could be carried wholesale.
- Overlap with this branch: **one** file,
  `src/construction_pm/http/project_lifecycle_routes.py`, +62 lines here (the workbook
  export/preview/apply routes) and +166 lines there (the future-bucket verbs plus
  `_handle_future_bucket_route` / `_future_bucket_error`). Structural read of both additions
  shows they enter different dispatchers. Merged as `b22a5b4dc` with `--no-ff`, no conflicts,
  `main` untouched, no force-push.
- Hunk-level proof on the merged blob, not an assumption: every non-blank added line of both
  sides was tested for presence in `git show HEAD:<file>` → branch **62 added / 0 missing**,
  main **158 added / 0 missing**.
- Compile gate: the **12** Python files in the merge delta were `compile()`-d — **12 clean, 0
  failures**.
- Combined-tree targeted gates (single process, `PYTHONPATH=src`, console kept locally under
  `merged3/`): main's own suites against this branch's code — migrations body-change detection
  **7 passed**, migration tracking registers **5 passed**, future-bucket planning **20 passed**,
  privilege gates (http + v2.6) **105 passed** in 245.21 s; the branch suites that import the
  modules main changed — resource write + master **27 passed**, `test_exchange_api` **9 passed**
  in 117.71 s, `test_exchange_workbook` **11 passed** in 180.15 s. All exit 0.
  `tests/integration/test_postgres_issue_678_backend_runtime_regression_live.py` reports
  **1 skipped** (module-level skip without `CONSTRUCTION_PM_POSTGRES_DSN`), which is why that
  slice exits 5 rather than 0; the `postgres` CI job runs it for real.
- Module-log carry, proven with an import closure rather than assumed: of the 29 witness modules,
  only **7** have a transitive import into a src file main changed (`project_lifecycle_routes`,
  `p6_resource_{read,write}_api`, `p6_resource_assignment_repository` for the five
  `test_exchange_*` modules; the two resource-API modules additionally through
  `p6_resource_write_api` / `p6_resource_assignment_repository`). The other **22** have
  byte-identical inputs and their logs carry from `3e8f82381`. The closure tool was
  negative-controlled — pointed at `src/construction_pm/exchange_application.py`, it flags
  `test_exchange_workbook` and leaves `test_p6_calendar_api` and `test_p6_mapping_registry`
  clean, so its "clean" verdict is not vacuous. The per-module head and log hash are recorded in
  `workbook-roundtrip-2026-12-14/logs-carry-manifest.json`.
- Witness re-stamped on the merged tree: `WITNESS_EXIT=0` in 32 s with
  `run.head = b22a5b4dc09519c8c8bb03bf16165ab50ee8cd2a`, **493 field values compared / 491 exact /
  2 documented / 0 unsupported / 0 unexplained**, `source_only_unexpected = []`,
  `documented_pairs_not_as_declared = {}`, `source_untouched.unchanged = True`, and the
  constraint-refusal and constraint-rollback scenarios left nothing durable. The exported file is
  22702 bytes (`73f72a8d…`), the re-export 22777 bytes (`b1e49377…`); those byte sizes differ from
  the 2026-12-12 bundle because the XLSX container stamps its own creation time per run, not
  because the datasets changed — the sheet set is identical apart from `calendars` 5 → 6 rows.
- Client gates on the merged tree: `npm run typecheck` exit **0** in 105 s, `npx tsc -p
  tsconfig.test.json` exit **0** in 96 s, and the five targeted suites (`future-buckets`,
  `resource-usage`, `workspace-activity-usage`, `workspace-assignments`,
  `workspace-exchange-workbook`) run through `npx tsx --test` → **64 tests / 64 pass / 0 fail /
  0 skipped**, exit 0 in 82 s. The 2062-test DOM suite and `npm run build` were not re-run here and
  stay attributed to `5df89b1e5` in the matrix rather than being carried as this head's numbers.
- Cross-project Gantt sweep re-stamped at the same head:
  `cross-project-sweep-merged-b22a5b4dc.json`, `SWEEP_EXIT=0`, served from a fresh
  SQLite-backup-API copy (574 `activity_master` rows) on port 4479 started from this working tree —
  **6/6 projects `200`, 0 inverted bars, 0 of 421 completed activities that publish a bar holding a
  date other than the recorded one** (424 completed activities across the six projects, 3 of them
  in `rt-fix-test` publishing no bar). `rt-fix-test` still publishes 0 bars over its 14 rows and
  `CUBI-DAM-001` is still absent from this database; both gaps are recorded inside the evidence
  file instead of being scored as passes. The server was stopped by resolving the real Windows
  listener PID through `Get-NetTCPConnection`, and ports 4216 and 4299 were re-checked as still
  served by their original processes.

### Stage 20 — evidence batch pushed, exact-head CI green, PR #2442 merged with the landing proof

- Everything Stage 19 measured shipped as one docs-only commit
  `b1cefcc793292c482bfa40e88e001f6d14f43e39` (34 files: the matrix tables, the refreshed witness
  bundle and this ledger) and was pushed in one batch — `dd71179e0..b1cefcc79`, `PUSH_EXIT = 0`,
  `git rev-list --count origin/feat/stage2-ai-assistant-v1-completion..HEAD` = **0** afterwards.
  `cubi-qoder-plugin.zip` and the local `logs/` scratch directory stayed untracked on purpose.
- `origin/main` moved twice more before the merge — `c8352907c` (#2445, SC-25 citation bands) and
  `c467eb919` (#2447, migrations step 52). A fourth sync was deliberately not run; the gates carry
  only with an identity argument:
  - #2445 (`c8352907c`) changes **21** files, of which only three are code:
    `src/construction_pm/scenario_api.py`, `src/construction_pm/scenario_merge.py` and
    `apps/web/src/scenario-merge-dialog.ts`. The two Python modules sit on the witness's boot path
    (`preview/runtime.py` imports `ScenarioService` and `ScenarioMergeService` inside
    `open_preview_runtime`), so they were compared rather than assumed: with module, class and
    function docstrings stripped, the AST dump of each is **identical** to its content at the
    branch's base `f7aa8d4d4` (`scenario_api.py` 43358 → 43393 bytes, `scenario_merge.py`
    103053 → 103167 bytes, both raw-different and AST-identical) — the drift is prose only. The
    comparator was negative-controlled on `http/project_lifecycle_routes.py`, where the same
    comparison reports **not identical**. The `.ts` file is not touched by this branch, so the
    combined-tree client evidence is the `typecheck (apps/web)` and `web` jobs on `main` at
    `aa85076e6` recorded below, not the `b22a5b4dc` client runs.
  - #2447's **11** changed files share **0** paths with this branch's **176**, as do #2445's
    **21** — both overlaps measured file-by-file, not assumed.
- Exact-head CI at `b1cefcc79` (workflow run `49240986541`), read from the three downloaded job
  logs rather than from the check badge alone: `test (3.11)` job `151487173465` **success** —
  `8962 passed, 25 skipped, 17 subtests passed in 434.55s` (job wall 514 s); `test (3.12)` job
  `151487172954` **success** — `8962 passed, 25 skipped, 17 subtests passed in 543.36s` (603 s);
  `test (3.13)` job `151487173488` **success** — `8962 passed, 25 skipped, 17 subtests passed in
  766.43s` (833 s). No `failed` token appears in any of the three summaries. The node IDs that
  were red at `dd71179e0` (`test_exchange_postgres_live` on two interpreters and
  `test_public_page_proof_parity`) pass on all three, and the collected total rose **8952 → 8962**:
  coverage was added to close Stage 18's gap, nothing was deleted, skipped or deselected. The four
  `typecheck` jobs, `postgres` and `web` are **success** at the same head.
- The only failing commit status at `b1cefcc79` is one context, `Vercel – cubi-web-preview`, whose
  target URL is the account `build-rate-limit` page. It is an external account limit, so no code,
  workflow or configuration was changed for it; GitHub consequently reports
  `mergeable = MERGEABLE` with `mergeable_state = unstable`, not `blocked`.
- Landing proof before merging, against GitHub's own merge ref `refs/pull/2442/merge` =
  `e7e3b18d8777145c3bf57cd88261431b6747a45c` (parents `c8352907c` and `b1cefcc79`): branch **176**
  changed files → **176** blobs identical, **39825** non-blank added lines → **0** missing; main
  **21** changed files → **21** blobs identical, **1539** added lines → **0** missing →
  `MERGE_REF_LANDING_PROOF = PASS`.
- Merged as the squash commit `aa85076e67e1324360ed4ba3b2c4937e47ba791f`,
  `fix(scheduling): completed activities keep their recorded actual dates (#2442)`, matching the
  current `main` convention. The head branch was **not** deleted: this ledger and the evidence
  bundle pin `3e8f82381`, `2be15fe26`, `b22a5b4dc` and `b1cefcc79`. `main` was never written to
  directly and no force-push was used.
- Landing proof re-run against the real tree rather than the merge ref, because the merge landed on
  top of `c467eb919`: **176/176** branch blobs byte-identical in `aa85076e6`, and **32/32** files
  `main` had changed since `f7aa8d4d4` byte-identical — nothing of #2445 or #2447 was dropped —
  with **0** files in common between the two sets.
  `src/construction_pm/scheduling/forward_pass.py` is `5a31227d2ad7e3db1834d89fc7bf468bf813e9c7`
  on both sides. The evidence itself landed: `workbook-roundtrip-2026-12-14/roundtrip.json`,
  `logs-carry-manifest.json`, **29** module logs,
  `cross-project-sweep-merged-b22a5b4dc.json`, the fidelity matrix and this ledger. The comparator
  is negative-controlled — it reports **32** genuinely differing paths between the branch and
  `c467eb919` — so its identical verdicts are not vacuous → `MERGED_LANDING_PROOF = PASS`.
- CI on the merged `main` head `aa85076e6` is green across all twelve checks, which is the
  exact-head combined-tree gate the branch never needed to fake: `ConstructionPM CI` run
  `49248031933` — `test (3.11)` job `151510795387` **8968 passed, 25 skipped, 17 subtests passed
  in 595.21s**, `test (3.12)` job `151510795470` **8968 passed, 25 skipped, 17 subtests passed in
  861.81s**, `test (3.13)` job `151510794853` **8968 passed, 25 skipped, 17 subtests passed in
  535.42s**, zero `FAILED` lines in the three logs; plus `web`, `postgres`, `postgres-sync`, `build`,
  `deploy` and the four `typecheck` jobs all **success**. The collected total rises again
  (**8962 → 8968**) because #2445 and #2447 add their own tests on top of this branch. The single
  failing commit status on `main` is still `Vercel – cubi-web-preview` with the same
  `build-rate-limit` target URL; nothing was changed for it here either.

### Stage 21 — the blocked browser Gantt witness closed by making the read faster, not the budget looser

- Stage 13 recorded the browser witness as **BLOCKED** at `56–70 s` against the 45 s client
  timeout. It is closed with a real render. `API_REQUEST_TIMEOUT_MS` (`apps/web/src/client.ts:3`)
  was left at **45 000 ms**: no timeout, budget or assertion was loosened to obtain a pass.
- Cause, from `py-spy` on a live authenticated read (an unauthenticated read answers 401 in
  0.18 s and profiles nothing):
  `evaluate_schedule_snapshot → schedule() → _multiple_float_paths / _max_holding_delay →
  WorkingTimeResolver.next_working_day / add_working_duration / working_days_between →
  ExceptionAwareWorkingCalendar.effective_rule`, constructing a fresh `CalendarExceptionResolver`
  per date probe, and each `resolve()` rebuilding both by-date maps from every exception. An
  exception overlay has no working-day index by design, so the resolver steps day by day and
  re-derived the same date rules repeatedly.
- Fix in `src/construction_pm/scheduling/calendar_exception_overlay.py`: the effective rule is
  memoized per date in both overlays (`_rule_cache`, plus `_intervals_cache` for the time
  overlay), keyed on `calendar.to_gregorian(value)`. Layers are frozen tuples and the cached
  rule/interval values are immutable, so a memoized answer cannot go stale.
- Gate on the fixed tree: `tests/scheduling/test_calendar_exception_overlay_cache.py` adds **7**
  tests (counting proxies prove one wrapped-calendar question per date; cached answers equal a
  fresh uncached overlay with and without inherited layers; duplicate exception dates still raise),
  and `tests/scheduling` reports **1694 passed, 32 skipped**. A `compile()` sweep of every touched
  Python file ran before the suite, as always.
- Measured on one host against one isolated `sqlite3.backup()` copy of
  `.preview/cubi-preview.sqlite3` served on port 4481 (ports 4216, 4226 and 4299 belong to other
  lines and were not touched): control-room read for `CUBI-REF-003` went from
  **43.35 / 45.72 / 47.20 / 50.32 s** before the change to **7.07 / 7.71 / 8.28 s** at
  `36ccd4d7b`, and **10.28 / 9.53 / 9.67 s** on the combined tree `063b2fe26` plus this change.
  Click-to-rows render: **19.2 s** and **23.1 s**.
- Browser witness `apps/web/e2e/gantt-completed-actual-dates.mjs`: **5/5 PASS** on the combined
  head — no `.cp-shell-error` and no `INVALID_GANTT_DATA` in page exceptions or console, 180 grid
  rows / 180 Gantt rows / 180 primary bars, the page's own authenticated read publishes actuals
  for **139/139** completed activities with 0 inverted intervals, every completed activity has a
  bar, `CUBI-REF-003-ACT-0056` and `ACT-0140` show their recorded dates in the details Status
  panel, and `gantt-CUBI-REF-003-full.png` came off the rendered page. Scenario 04 first failed on
  a probe defect (`data-activity-detail-tab` is not a name the live DOM uses); it was corrected to
  `#cp-details [data-detail-panel="status"]` **before** any pass was claimed.
- Non-vacuity: the same probe against the same server with two expectations deliberately shifted
  (ACT-0056 finish +3 d, ACT-0140 finish −5 d) fails, naming exactly those two ids and nothing
  else. Re-run as a control on the final head, not only on the pre-rebase tree.
- Raw evidence: `docs/workspace/evidence/gantt-browser-witness-2026-12-14/` (`README.md`,
  `gantt-completed-actual-dates-final.json`, `gantt-completed-actual-dates-control-final.json`,
  the PNG, and the superseded pre-rebase records kept with their defects explained).
- Exact-head CI at `a933d67464209cbfda9189965b6c9e5cfd6ccc9d`: **9 of 9** check-runs `success`,
  read from `commits/<sha>/check-runs`. PR #2454 squash-merged into `main` as
  `de97d2fff64da1355dbe495136f2a2757a585aa3` at 2026-12-14T14:09:45Z. Landing proof: every one of
  the **10** files the branch changed is blob-identical between `a933d6746` and `de97d2fff`
  (**0** mismatches, compared with `git rev-parse <ref>:<path>` after `git ls-tree | awk` produced
  a false difference), `git diff --name-only 063b2fe26 de97d2fff` is exactly that file set, the
  squash tree hash equals the `git merge-tree --write-tree` prediction, and a planted-mismatch
  control makes the comparator non-vacuous. `main` was never written to directly; no force-push.
- Not claimed. `Vercel – cubi-web-preview` status contexts stay as the external account-limit
  blocker and no code changed for them. The `mountSettingsPanel` null-data crash
  (`apps/web/src/schedule-cycle.ts:1112` reaching `calendarsResult.data` because
  `apps/web/src/client.ts:220-225` returns `{ok:true,data:null}` for an unparseable 2xx) is
  recorded as a separate pre-existing finding, not fixed here and not claimed as closed. The
  Phase C acceptance on `CUBI-DAM-001` stays open: the identity is not seeded by the preview
  fixtures (`SELECT distinct project_id` over the source database and the isolated copy lists
  `CUBI-REF-001/002/003`, `preview-nse-02`, `preview-rps-01`, `rt-*` and no `DAM` row), but it is
  not data-blocked — `apps/web/e2e/projects-scenario-e2e.mjs` stages it through
  `apps/web/e2e/stage-shared-reference.py` into its own temporary database, so what is missing is
  a re-stamp on the current head; the last full pass is recorded at `ae59d8bc9` on 2026-12-09.

### Stage 22 — the workbook round-trip witness: risks imported for real, and the controls made honest

- The browser witness found a real fidelity gap: the `risks` sheet travelled out of a project
  but was never imported. `EXCHANGE_DATASETS["risks"]` was `importable: False` and the sheet sat
  in `WORKBOOK_READ_ONLY_SHEETS`, so an export → apply lost every risk row. Three independent
  pre-fix runs (targets `b1t`, `b2t`, `b3t`) reproduced it identically: 6/7 scenarios, the
  workbook diff naming exactly the `risks` sheet with `15 → 0` rows.
- Owner decision: implement real import (Option A). `src/construction_pm/exchange_application.py`
  now carries `risks` in `WORKBOOK_IMPORT_ORDER`, publishes **16** lossless columns
  (`risk_id`, `title`, `description`, `category`, `status`, `probability`, `impact`, `score`,
  `exposure`, `owner`, `response_strategy`, `date_identified`, `response_owner`,
  `response_due_date`, `responsible_manager`, `closure_note` — the export previously dropped
  `description` and the optional response fields), and writes through
  `SQLiteRiskStore.create_risk` with a per-risk idempotency key. `project` and `manifest` remain
  the only read-only sheets, and they say so in the manifest.
- Validation mirrors the risk model instead of inventing a second rule set: `_validate_risk_row`
  enforces the category/status/strategy enums, ratings 1–5, ISO dates (a date cell arrives as a
  datetime and is normalized to its date), `response_due_date >= date_identified`, the closure
  note a closed risk requires, and `score`/`exposure` agreement with the two ratings.
  `_check_risks` reports `RISK_ALREADY_EXISTS` and `RISK_ID_DUPLICATE_IN_FILE` before any write.
- Tests: three targeted ones in `tests/test_exchange_workbook.py` (field-by-field round trip with
  Persian text and every optional field; five refusal codes for inconsistent rows; replay
  idempotency plus self-import refusal), and the three contract tests that encoded "risks is
  read-only" now assert the new contract — the protections they carried (empty register still
  ships a sheet, existing ids are refused, catalogue truthfulness) were kept, not weakened.
- Post-fix witness, three fresh independent targets (`p1t`, `p2t`, `p3t`): truth **9/9 ×3** —
  `1315/1315` accepted, `0` rejected, the workbook data diff **empty** across all 18 sheets
  (risks `15/15`), the rendered read model equal on activities `180`, relationships `238` and
  WBS `145`, and the replay scenario proving idempotency in the browser (replay re-validates,
  apply stays disabled, the target inventory is unchanged). In-place import of a project's own
  workbook: **6/6 ×3**, `181` accepted / `1134` rejected with the `*_ALREADY_EXISTS` family of
  codes. Corrupted workbook: **6/6 ×3** with `CONTROL_OK`.
- The corrupted-workbook control was found vacuous before it was trusted: it asserted only the
  absence of a summary. The refusal is reported in `[data-exchange-notice][data-state="error"]`
  ("اعتبارسنجی دفترچه ناموفق بود (EXCHANGE_XLSX_INVALID)") while the summary lives in another
  element, so the page had been refusing all along and the harness could not see it. The control
  now requires the server's `400` with its error code **and** the page's own words **and** an
  untouched target, and the three runs above were re-taken on that basis.
- Two runs died with `DEVTOOLS_CLOSED` under concurrent load. That is an environment failure and
  is now classified as `ENVIRONMENT_FAILURE` ("this result proves nothing about the product"),
  recorded in a separate diagnostics file; the 240 s unattended wait for a summary that a corrupt
  upload can never produce was removed, which was the longest exposure window on this host.
- Two more real fixes rode the same unit: `apps/web/src/client.ts` no longer reports an unparseable
  2xx as `{ok:true, data:null}` (it answers `API_RESPONSE_UNPARSEABLE`, retryable; the empty 204
  contract is preserved) and `apps/web/src/schedule-cycle.ts` reads `data?.calendars` — the cause
  of the recurring `Cannot read properties of null (reading 'calendars')`. After rebuilding the
  bundle, `truth-runtime-proof` is 9/9 with **0** page errors and **0** promise rejections, where
  every pre-rebuild run recorded 5–6 of them. The `apps/web/e2e/stage-*.py` helpers also discover
  the checkout root by walking up instead of `parents[2]`, which silently resolved to the
  editable-installed copy of another clone.
- Phase C acceptance is re-stamped on this head: `projects-scenario-e2e.mjs` reports
  **16/16** scenarios (contract `cubi-scenario-register-mount.v7`) including the `CUBI-DAM-001`
  shared-reference read-only refusal, with its evidence and screenshots recaptured.
- Not claimed. `Vercel – cubi-web-preview` contexts remain the external account-limit blocker.
  Real-account verification stays blocked. The browser fixture holds 0 UDF and 0 code rows, so
  those two sheets round-trip structurally but their field-level fidelity rests on the persisted
  round-trip tests.

## Remaining acceptance criteria

1. All core capabilities inspected in real code — yes: every matrix row names
   concrete code paths and tests; no row relies on documentation alone.
2. All in-scope capabilities implemented or repaired — **yes for the shared
   core**: all 24 matrix rows have a real implementation and regression
   coverage, including BAS-02, INT-01, RES-04, ACT-02, ACT-03, CPM-10 and
   EVM-03. External reference equivalence remains unproven.
3. Important behavior aligned with valid reference documentation — behavioral
   mapping exists; licensed reference-run certification is pending.
4. All main formulas have numeric and boundary tests — formula core and EVM
   source rows pass; reference boundary fixtures remain.
5. CPM, relationships, calendars, actual dates, Data Date and resource
   scheduling integrated and tested — integrated composition tests pass; full
   cross-domain reference fixtures remain.
6. Known Resource Dependent gaps dispositioned — dispositioned in the registry
   and matrix; shift-aware leveling, cross-project thresholds, post-leveling
   cost recalculation and a persisted, versioned P6 rate-fact repository wired
   through the application `cost_inputs_resolver` seam are implemented.
7. Regression and integration tests pass — full Python suite passes.
8. No known fixable failure remains in required tests — none observed in the
   Python suite at this head; cross-language CI is verified separately.
9. CUBI code reference updated with real paths/tests — updated for EVM-001,
   EVM-003, BAS-001, ACT-001 and FRM-ACT-TYPES-001; the generated web catalog
   was regenerated and checked.
10. Final commits saved on GitHub — **yes**. The branch
    `feat/stage2-ai-assistant-v1-completion` is pushed through head `b1cefcc79` with
    `git rev-list --count origin/<branch>..HEAD` = **0**, and pull request **#2442** was
    squash-merged into `main` as `aa85076e67e1324360ed4ba3b2c4937e47ba791f` after the blob
    landing proof passed on GitHub's merge ref and again on the merged tree (Stage 20).
    The follow-up performance branch `perf/calendar-exception-overlay-cache` is pushed through head
    `a933d67464209cbfda9189965b6c9e5cfd6ccc9d`, pull request **#2454** passed **9/9** exact-head
    checks and squash-merged into `main` as `de97d2fff64da1355dbe495136f2a2757a585aa3` under the
    same blob landing proof (Stage 21).
    (The earlier note about implementation/test head `a0823f4c` describes Stage 11 and is
    superseded by Stages 14–16.)
11. PR contains latest code, precise description and real CI results — **yes**. PR #2442 was
    non-draft, `mergeable: MERGEABLE`, and its body states the merged-tree gate table with the
    Stage 14–19 figures rather than the old `3055 passed / 78d78414` evidence. Exact-head CI at
    the merged head `b1cefcc79` is green: `test (3.11)`, `test (3.12)` and `test (3.13)` each
    report **8962 passed, 25 skipped, 17 subtests passed** with no failures, alongside the four
    `typecheck` jobs, `postgres` and `web`. One commit status still fails —
    `Vercel – cubi-web-preview`, pointing at the account `build-rate-limit` page — which is an
    external account limit outside this branch; no code or configuration was changed to hide it,
    and that is why the PR reads `mergeable_state = unstable` instead of `clean`.
12. Unproven capabilities and external limits clearly identified — recorded
    above with zero falsely certified rows.

## Continuation rule

After any session restart: read this file, then compare its head SHA with
`git rev-parse HEAD` and the PR head. Continue from the first open row whose
code, tests or evidence is missing. Do not close the mission because a stage or
a test run ends.
