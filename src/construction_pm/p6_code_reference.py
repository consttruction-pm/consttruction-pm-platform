"""CUBI P6 Code Reference — versioned requirement-to-code registry.

Machine-readable compatibility register, not a second scheduling engine. Calculation
formulas belong in the Shared Scheduling/Calculation Core. This module records the
required semantics, P6 UI options, official sources, CUBI code/test locations and
evidence status. Descriptions are original summaries; Oracle documentation is linked,
not reproduced verbatim.

Authority set: Oracle Primavera P6 Professional Help/User Guide, Version 26, plus
related version-26 API and data-map guides as applicable.

Status definitions:
* MAPPED_NOT_PROVEN: likely code path located; parity has NOT been proven by exhaustive
  review and passing tests.
* KNOWN_GAP: concrete unsupported behavior observed.
* INVENTORY_REQUIRED: exhaustive options/fields and exact test mapping remain open.
A class, API field, UI control, or isolated test does not alone prove parity.
Every change affecting a requirement must update this register and regression evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Iterable

REFERENCE_ID: Final[str] = "CUBI-P6-CODE-REFERENCE"
REFERENCE_VERSION: Final[str] = "0.8.9"
REFERENCE_AS_OF: Final[str] = "2026-11-02"
TARGET_P6_VERSION: Final[str] = "Oracle Primavera P6 Professional Help / User Guide Version 26"
REPOSITORY: Final[str] = "consttruction-pm/consttruction-pm-platform"

MAPPED_NOT_PROVEN: Final[str] = "MAPPED_NOT_PROVEN"
KNOWN_GAP: Final[str] = "KNOWN_GAP"
INVENTORY_REQUIRED: Final[str] = "INVENTORY_REQUIRED"


@dataclass(frozen=True, slots=True)
class P6CodeReference:
    """One traceable requirement in the P6-to-CUBI compatibility register."""

    id: str
    area: str
    feature: str
    p6_ui_entry: str
    required_semantics: str
    user_options: tuple[str, ...]
    official_sources: tuple[str, ...]
    cubi_code_paths: tuple[str, ...]
    regression_tests: tuple[str, ...]
    coverage: str = INVENTORY_REQUIRED
    known_gap: str = ""
    acceptance_evidence: tuple[str, ...] = ()
    product_context: str = "P6_PROFESSIONAL_HELP_V26; verify product-specific applicability"


@dataclass(frozen=True, slots=True)
class P6FormulaReference:
    """A source-linked equation/algorithm contract, not an independent scheduler."""

    id: str
    feature: str
    formula_or_algorithm: str
    input_fields: tuple[str, ...]
    controlling_options: tuple[str, ...]
    units_and_calendar_rules: str
    edge_cases: tuple[str, ...]
    official_sources: tuple[str, ...]
    cubi_code_paths: tuple[str, ...]
    regression_tests: tuple[str, ...]
    status: str = "FORMULA_DOCUMENTED_PARITY_NOT_PROVEN"
    known_gap: str = ""


ORACLE_ROOT: Final[str] = "https://docs.oracle.com/cd/G48902_01/client_help/en_US/"
ORACLE_USER_GUIDE: Final[str] = "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-user/index.html"
ORACLE_SOURCES: Final[dict[str, str]] = {
    "help_toc": ORACLE_ROOT + "toc.htm",
    "pro_user_guide_portal": ORACLE_USER_GUIDE,
    "pro_all_guides": "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/books.html",
    "eppm_all_guides": "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-project/26/books.html",
    "eppm_rest_api": "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-project/26/rest-api/index.html",
    "eppm_import_export": "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-project/26/importexport.html",
    "eppm_integration": "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-project/26/integration.html",
    "schedule": ORACLE_ROOT + "scheduling_projects.htm",
    "schedule_dialog": ORACLE_ROOT + "schedule_dialog_box.htm",
    "schedule_options_advanced": ORACLE_ROOT + "advanced_tab_-_schedule_options_dialog_box.htm",
    "leveling_dialog": ORACLE_ROOT + "level_resources_dialog_box.htm",
    "multiple_float_paths": ORACLE_ROOT + "analyzing_the_schedule_using_multiple_critical_float_paths.htm",
    "relationship_lag": ORACLE_ROOT + "choose_a_calendar_for_relationship_lag.htm",
    "schedule_options": ORACLE_ROOT + "general_tab_-_schedule_options_dialog_box.htm",
    "constraints": ORACLE_ROOT + "types_of_constraints.htm",
    "critical": ORACLE_ROOT + "define_critical_activities.htm",
    "data_date": ORACLE_ROOT + "data_date.htm",
    "relationships": ORACLE_ROOT + "relationships.htm",
    "relationship_details": ORACLE_ROOT + "relationships_tab_-_activity_details.htm",
    "activity_general": ORACLE_ROOT + "general_tab_-_activity_details.htm",
    "duration_types": ORACLE_ROOT + "define_activity_duration_types.htm",
    "activity_status": ORACLE_ROOT + "status_tab_-_activity_details.htm",
    "resources": ORACLE_ROOT + "resources_tab_-_activity_details.htm",
    "driving": ORACLE_ROOT + "driving_resource.htm",
    "nondriving": ORACLE_ROOT + "scheduling__nondriving__resource_assignments.htm",
    "calendars": ORACLE_ROOT + "calendars.htm",
    "edit_calendar": ORACLE_ROOT + "edit_a_global_calendar.htm",
    "assignment_calculations": "https://docs.oracle.com/cd/G48902_01/English/User_Guides/p6_pro_user/select_calculation_options_for_resource_and_role_assignments.htm",
    "unit_entry": "https://docs.oracle.com/cd/G48902_01/English/User_Guides/p6_pro_user/enter_unit_information_for_resource_assignments.htm",
    "progress": ORACLE_ROOT + "update_progress_dialog_box.htm",
    "physical_percent": "https://docs.oracle.com/cd/G48902_01/English/User_Guides/p6_pro_user/enter_a_physical_percent_complete_for_activities.htm",
    "wbs_earned_value": ORACLE_ROOT + "earned_value_tab_-_wbs_details.htm",
    "create_baseline": ORACLE_ROOT + "create_a_baseline.htm",
    "assign_baseline": ORACLE_ROOT + "assign_baselines_to_projects.htm",
    "update_baseline": ORACLE_ROOT + "update_baseline_dialog_box.htm",
    "resource_planning": ORACLE_ROOT + "planning_tab_-_resource_assignments_details.htm",
}


P6_CODE_REFERENCE: Final[tuple[P6CodeReference, ...]] = (
    P6CodeReference(
        id="SCH-001", area="Scheduling / CPM", feature="Forward pass and early dates",
        p6_ui_entry="Tools > Schedule; Activities / Gantt early dates",
        required_semantics="Evaluate network activities using duration, relationship type, signed lag, applicable working calendars, constraints, actual/progress state and Data Date to derive Early Start/Early Finish. Never calculate dates in a UI client.",
        user_options=("Schedule mode", "Data Date", "Activity calendar", "Relationship-lag calendar"),
        official_sources=(ORACLE_SOURCES["schedule"], ORACLE_SOURCES["schedule_options"]),
        cubi_code_paths=("src/construction_pm/scheduling/forward_pass.py", "src/construction_pm/scheduling/time_forward_pass.py", "src/construction_pm/scheduling/schedule.py", "src/construction_pm/schedule_evaluator.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py"),
        coverage=MAPPED_NOT_PROVEN,
        acceptance_evidence=("Date-based and time-aware modes checked separately", "Calendar/constraint interaction tests pass"),
    ),
    P6CodeReference(
        id="SCH-002", area="Scheduling / CPM", feature="Backward pass and late dates",
        p6_ui_entry="Tools > Schedule; Activities / Gantt late dates",
        required_semantics="Run a genuine backward pass from the applicable project finish boundary. Preserve relationship feasibility, calendars, constraints and selected float interpretation; never substitute early dates for late dates.",
        user_options=("Schedule mode", "Project/opened-project finish boundary", "Constraint set"),
        official_sources=(ORACLE_SOURCES["schedule"], ORACLE_SOURCES["constraints"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule.py", "src/construction_pm/scheduling/time_schedule.py", "src/construction_pm/scheduling/constraints.py", "src/construction_pm/scheduling/multi_project_float.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py"),
        coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="SCH-003", area="Scheduling / Float", feature="Total Float calculation selection",
        p6_ui_entry="Tools > Schedule > Options > General > Compute Total Float as",
        required_semantics="Start Float = Late Start - Early Start. Finish Float = Late Finish - Early Finish. Smallest Float = min(Start Float, Finish Float). Use the selected option consistently for published float and dependent criticality.",
        user_options=("Start Float", "Finish Float", "Smallest of Start Float and Finish Float"),
        official_sources=(ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["critical"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/schedule.py", "src/construction_pm/scheduling/time_schedule.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py"),
        coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="SCH-004", area="Scheduling / Critical path", feature="Critical activity definition",
        p6_ui_entry="Tools > Schedule > Options > General",
        required_semantics="Critical classification must use the selected method, not a hidden fixed rule. Float-threshold mode applies the configured threshold. Longest Path traces driving relationships from the terminal activity/finish boundary; critical and longest-path membership are not interchangeable.",
        user_options=("Total Float less than or equal to threshold", "Longest Path"),
        official_sources=(ORACLE_SOURCES["critical"], ORACLE_SOURCES["schedule_options"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/p6_activity_scheduler_outputs.py", "src/construction_pm/scheduling/schedule.py"),
        regression_tests=("tests/scheduling/test_schedule.py",),
        coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="SCH-005", area="Scheduling / Multiple float paths", feature="Multiple critical float paths and path ordering",
        p6_ui_entry="Tools > Schedule > Options > Advanced; Activity fields FloatPath / FloatPathOrder",
        required_semantics="When enabled, calculate the configured number of paths using the selected endpoint and path method; persist stable path rank/order. These outputs are calculated fields, not manually edited values.",
        user_options=("Enable/disable", "Maximum path count", "Ending activity", "Total Float or Free Float method"),
        official_sources=(ORACLE_SOURCES["critical"], ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/p6_activity_scheduler_outputs.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Exact Version 26 advanced-option mapping and end-to-end path regression evidence remain to be completed.",
    ),
    P6CodeReference(
        id="SCH-006", area="Scheduling / Progress boundary", feature="Data Date and scheduling boundary",
        p6_ui_entry="Project > Activities / Schedule dialog / Update Progress",
        required_semantics="Treat Data Date as the boundary from which remaining work is scheduled. Progress through the prior work period must be reconciled before advancing it. Data Date, time zone, actuals and remaining work must be explicit in immutable calculation input.",
        user_options=("Current Data Date", "New Data Date", "Manual or automatic scheduling"),
        official_sources=(ORACLE_SOURCES["data_date"], ORACLE_SOURCES["progress"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/remaining_work.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/scheduling/test_schedule.py",), coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="SCH-007", area="Scheduling / Out-of-sequence", feature="Progressed-activity relationship logic",
        p6_ui_entry="Tools > Schedule > Options > General > When scheduling progressed activities use",
        required_semantics="Retained Logic keeps remaining work subject to unfinished predecessor logic. Progress Override allows progressed work to advance without that remaining logic. Actual Dates bases passes on recorded actual dates. The selected policy must never silently fall back.",
        user_options=("Retained Logic", "Progress Override", "Actual Dates"),
        official_sources=(ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/out_of_sequence.py", "src/construction_pm/scheduling/oos_policy.py", "src/construction_pm/scheduling/remaining_work.py"),
        regression_tests=("tests/scheduling/test_schedule.py",), coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="SCH-008", area="Scheduling / Relationships", feature="Relationship types, lead/lag and selected lag calendar",
        p6_ui_entry="Project > Activities > Activity Details > Relationships / Tools > Schedule > Options",
        required_semantics="Support FS, SS, FF, SF and signed lag/lead. Boundary constraints are: FS successor start >= predecessor finish + lag; SS successor start >= predecessor start + lag; FF successor finish >= predecessor finish + lag; SF successor finish >= predecessor start + lag. These are working-calendar/time-boundary constraints, not naive Gregorian date arithmetic: resolve duration/lag through the correct activity and lag calendars, actual/progress state and time precision. Use the selected P6-compatible lag calendar; never discard negative lag.",
        user_options=("FS", "SS", "FF", "SF", "Positive lag", "Negative lag/lead", "Successor calendar", "Predecessor calendar", "24-hour calendar", "Project default calendar"),
        official_sources=(ORACLE_SOURCES["relationships"], ORACLE_SOURCES["relationship_details"], ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["relationship_lag"]),
        cubi_code_paths=("src/construction_pm/scheduling/relationships.py", "src/construction_pm/scheduling/forward_pass.py", "src/construction_pm/scheduling/time_forward_pass.py", "src/construction_pm/scheduling/calendar_context.py", "src/construction_pm/scheduling/calendar_resolution.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/authoritative_schedule_input_composer.py", "src/construction_pm/schedule_snapshot_materializer.py", "src/construction_pm/schedule_evaluator.py", "src/construction_pm/scheduling/schedule_options.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py", "tests/scheduling/test_calendar_resolution.py", "tests/test_authoritative_schedule_snapshot_composer.py"),
        coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="SCH-009", area="Scheduling / Constraints", feature="Primary, secondary and mandatory constraints",
        p6_ui_entry="Project > Activities > Activity Details > Status / Constraints",
        required_semantics="Model each supported constraint by its exact early/late-pass semantics. Mandatory Start/Finish are hard constraints; date-window constraints are soft and can distort float. Never clamp negative float to zero or propagate a constraint contrary to P6 semantics.",
        user_options=("Start On", "Start On or Before", "Start On or After", "Finish On", "Finish On or Before", "Finish On or After", "Mandatory Start", "Mandatory Finish", "As Late As Possible where applicable"),
        official_sources=(ORACLE_SOURCES["constraints"],),
        cubi_code_paths=("src/construction_pm/scheduling/constraints.py", "src/construction_pm/scheduling/time_constraints.py", "src/construction_pm/scheduling/schedule.py", "src/construction_pm/constraint_master_repository.py"),
        regression_tests=("tests/test_authoritative_schedule_snapshot_composer.py", "tests/scheduling/test_schedule.py"),
        coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="SCH-010", area="Scheduling / Advanced options", feature="Expected Finish, open ends, opened projects and external relationships",
        p6_ui_entry="Tools > Schedule > Options > General / Advanced",
        required_semantics="Keep each option explicit in settings and immutable input. Expected Finish, open-ended activity criticality, open-project finish boundary, external relationships and external resource assignments must not be silently ignored.",
        user_options=("Use Expected Finish Dates", "Make open-ended activities critical", "Each Project vs Opened Projects", "Ignore other-project relationships", "Include external resource assignments"),
        official_sources=(ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/multi_project_float.py", "src/construction_pm/scheduling/authoritative_schedule.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Each advanced setting needs source-to-contract-to-engine-to-test trace, including external-project scenarios.",
    ),
    P6CodeReference(
        id="CAL-001", area="Calendars", feature="Global, project and resource calendars",
        p6_ui_entry="Enterprise > Calendars; Project Details; Activity Details; Resource Details",
        required_semantics="Represent calendar kind, identity, version, base/inherited calendar, assignment scope, workweek, date exceptions and effective references. Task Dependent uses activity calendar; Resource Dependent uses assigned resource calendars. Never guess a default for an unresolved calendar.",
        user_options=("Global calendar", "Project calendar", "Resource calendar", "Calendar assignment", "Base/inherited calendar"),
        official_sources=(ORACLE_SOURCES["calendars"], ORACLE_SOURCES["activity_general"], ORACLE_SOURCES["driving"]),
        cubi_code_paths=("src/construction_pm/scheduling/calendar.py", "src/construction_pm/scheduling/time_calendar.py", "src/construction_pm/scheduling/calendar_context.py", "src/construction_pm/scheduling/calendar_resolution.py", "src/construction_pm/calendar_master_repository.py", "src/construction_pm/p6_calendar_api.py", "src/construction_pm/p6_versioned_resource_calendar_resolver.py"),
        regression_tests=("tests/test_calendar_exception_repository.py", "tests/test_authoritative_schedule_snapshot_composer.py"),
        coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="CAL-002", area="Calendars", feature="Work intervals, exceptions and hours-per-time-period conversions",
        p6_ui_entry="Enterprise > Calendars > Modify / Calendar dialog > Workweek / Time Periods",
        required_semantics="Preserve normal workdays, nonwork exceptions, forced workdays, intraday work/nonwork intervals, work hours per day and calendar-specific conversion factors. Use version-bound snapshots for deterministic replay.",
        user_options=("Workday", "Nonworkday", "Standard day", "Total work hours/day", "Detailed work hours/day", "Workweek", "Time Periods", "Inherit holidays/exceptions"),
        official_sources=(ORACLE_SOURCES["calendars"], ORACLE_SOURCES["edit_calendar"]),
        cubi_code_paths=("src/construction_pm/scheduling/calendar.py", "src/construction_pm/scheduling/time_calendar.py", "src/construction_pm/scheduling/calendar_periods.py", "src/construction_pm/calendar_exception_repository.py", "src/construction_pm/calendar_work_hours_repository.py", "src/construction_pm/calendar_snapshot_repository.py"),
        regression_tests=("tests/test_calendar_exception_repository.py",), coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="CAL-003", area="Calendars / Localization", feature="Jalali display calendar versus calculation calendar",
        p6_ui_entry="Project calendar settings / localized date fields / timeline",
        required_semantics="Keep stable canonical storage/calculation dates separate from Jalali/Gregorian display. Changing locale must not shift a stored instant or schedule date.",
        user_options=("Gregorian display", "Jalali display", "Project calculation time zone"),
        official_sources=(ORACLE_SOURCES["help_toc"],),
        cubi_code_paths=("src/construction_pm/scheduling/calendar_system.py", "src/construction_pm/scheduling/time_calendar.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Localization date-boundary and round-trip tests are required; this is a CUBI extension, not a native P6 feature claim.",
    ),
    P6CodeReference(
        id="ACT-001", area="Activities", feature="Activity types and calendar driving rules",
        p6_ui_entry="Project > Activities > Activity Details > General",
        required_semantics="Support Task Dependent, Resource Dependent, Level of Effort, Start Milestone, Finish Milestone and WBS Summary with distinct scheduling behavior. They must not share one generic duration algorithm.",
        user_options=("Task Dependent", "Resource Dependent", "Level of Effort", "Start Milestone", "Finish Milestone", "WBS Summary"),
        official_sources=(ORACLE_SOURCES["activity_general"],),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_activity_type_scheduling.py", "tests/test_authoritative_schedule_snapshot_composer.py", "tests/test_scheduling_activity_semantics.py"), coverage=MAPPED_NOT_PROVEN,
        known_gap="Task Dependent, zero-duration milestones, the Resource Dependent subset, Level of Effort and WBS Summary are scheduled by the shared core. Start and Finish Milestones are validated as zero-duration work; a persisted milestone that carries a duration, original duration or remaining duration fails closed with INVALID_PERSISTED_ACTIVITY rather than moving itself and its successors. Release 24.12 removed the former milestone relationship-type restriction, so Start and Finish milestones accept FS, SS, FF and SF relationships on either side. LOE dates use the documented start/finish-linked neighbour span, never drive successors, reject constraints and are excluded from leveling. WBS Summary dates roll up the earliest start and latest finish of snapshot-bound WBS descendants and ignore relationships and constraints during scheduling and leveling; its Activity % Complete and Status aggregate the same descendants. Version 26 reference fixtures are still required to prove numeric parity, and the public help does not define LOE or WBS Summary late dates/float, so those values follow the shared project-finish boundary and remain explicitly unverified.",
    ),
    P6CodeReference(
        id="ACT-002", area="Activities", feature="Activity duration type and recalculation relationships",
        p6_ui_entry="Project > Activities > Activity Details > General > Duration Type",
        required_semantics="Enforce each duration-type invariant across duration, total units and Units/Time. Fixed Units/Time keeps Units/Time fixed as duration changes; Fixed Duration & Units/Time fixes duration and rate so units are derived; Fixed Units keeps total units fixed so duration/rate depend on the edited variable; Fixed Duration & Units keeps duration and units fixed so Units/Time is derived. Implement trigger-specific recalculation when duration, total units or rate changes; respect resource/role assignment calculation preferences and working-time conversions. Milestones must reject duration-type operations where P6 disables them.",
        user_options=("Fixed Units/Time", "Fixed Duration & Units/Time", "Fixed Units", "Fixed Duration & Units"),
        official_sources=(ORACLE_SOURCES["duration_types"], ORACLE_SOURCES["assignment_calculations"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_write_api.py"),
        regression_tests=("tests/test_p6_resource_assignment_repository.py",), coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="ACT-003", area="Activities / Status", feature="Original, actual, remaining and at-completion values",
        p6_ui_entry="Project > Activities > Activity Details > Status",
        required_semantics="Keep Original/Planned, Actual, Remaining and At Complete duration distinct. P6 defines At Complete Duration as Actual Duration + Remaining Duration. Validate legal edits by activity state and preserve coherent actual-date/remaining-work invariants.",
        user_options=("Original/Planned Duration", "Actual Duration", "Remaining Duration", "At Complete Duration", "Actual Start", "Actual Finish"),
        official_sources=(ORACLE_SOURCES["activity_status"], ORACLE_SOURCES["progress"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/scheduling/remaining_work.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/test_authoritative_schedule_snapshot_composer.py"), coverage=MAPPED_NOT_PROVEN,
        known_gap="Original, Actual and Remaining values are composed from persisted data. The composer fails closed with COMPLETED_STATUS_REQUIRES_ACTUAL_FINISH, NOT_STARTED_STATUS_CONFLICTS_WITH_ACTUALS or IN_PROGRESS_STATUS_REQUIRES_ACTUAL_START when the persisted status contradicts the actual dates, because progress state is derived from actual dates rather than from the label. Suspend/resume edit rules, Actual Duration derivation and full at-completion edit-rule parity remain unproven.",
        acceptance_evidence=("Status/actual-date contradictions fail closed before a snapshot is published", "Completed status requires an actual finish", "Not Started status rejects actual dates and In Progress status requires an actual start"),
    ),
    P6CodeReference(
        id="ACT-004", area="Activities / Percent complete", feature="Duration, Units, Physical and scope percent complete",
        p6_ui_entry="Project > Activities > Activity Details > General / Status",
        required_semantics="Duration % = 100 × (Original/Planned Duration - Remaining Duration) / Original/Planned Duration, with an explicit P6-compatible zero-duration/zero-plan rule. Units % = 100 × actual labor+nonlabor units / (actual labor+nonlabor units + remaining labor+nonlabor units), using the applicable P6 labor/nonlabor/unit rules and explicit zero-denominator behavior. Physical % is separately entered/computed from configured weighted steps where applicable. Scope is product/context-specific and must not be equated to Physical. Store the percent-complete type with the value and recalculate only through shared calculation logic.",
        user_options=("Duration", "Units", "Physical", "Scope only where supported by selected P6 product/context"),
        official_sources=(ORACLE_SOURCES["activity_general"], ORACLE_SOURCES["activity_status"], ORACLE_SOURCES["physical_percent"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/scheduling/remaining_work.py"),
        regression_tests=("tests/scheduling/test_schedule.py",), coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="ACT-005", area="Activities / Structure", feature="WBS, activity identifiers, codes, UDFs, status and hierarchy",
        p6_ui_entry="Project > WBS; Project > Activities; activity columns and codes",
        required_semantics="Keep hierarchy identity separate from display order, preserve stable field/code IDs, validate activity-to-WBS membership and expose editable fields through typed permission-checked contracts. WBS Summary behavior remains distinct from ordinary tasks.",
        user_options=("WBS hierarchy", "Activity ID/name", "Activity codes", "UDF/custom fields", "Status/status code"),
        official_sources=(ORACLE_SOURCES["activity_general"], ORACLE_SOURCES["help_toc"]),
        cubi_code_paths=("src/construction_pm/activity_master_repository.py", "src/construction_pm/p6_code_repository.py", "src/construction_pm/http/project_lifecycle_routes.py", "apps/web/src/p6-activity-wbs-grid.ts"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Full field registry, hierarchy contract, UI column inventory and import/export mapping remain to be reconciled.",
    ),
    P6CodeReference(
        id="RES-001", area="Resources / Resource dependent scheduling", feature="Driving and nondriving resource assignments",
        p6_ui_entry="Project Details > Resources > Drive Activity Dates by Default; Activity Details > Resources",
        required_semantics="A driving resource can determine Resource Dependent activity duration from remaining work and assignment Units/Time. With multiple driving assignments, the limiting/longest completion time determines activity duration. Nondriving assignments are placed using their own schedule rules after activity dates are determined; persisting the flag alone is insufficient.",
        user_options=("Default driving flag", "Per-assignment driving override", "Assignment Units/Time and conversion period"),
        official_sources=(ORACLE_SOURCES["driving"], ORACLE_SOURCES["nondriving"], ORACLE_SOURCES["resource_planning"]),
        cubi_code_paths=("src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_write_api.py", "src/construction_pm/p6_resource_read_api.py", "src/construction_pm/authoritative_schedule_input_composer.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/scheduling/resource_dependent.py", "src/construction_pm/scheduling/resource_dependent_placement.py", "src/construction_pm/p6_persisted_resource_leveling_resolver.py", "src/construction_pm/p6_resource_leveling_read_adapter.py", "docs/architecture/RESOURCE_CALENDAR_VERSION_BINDING_2026-10-21.md"),
        regression_tests=("tests/test_p6_resource_assignment_repository.py", "tests/test_p6_postgres_resource_assignment.py", "tests/test_authoritative_schedule_snapshot_composer.py", "tests/scheduling/test_resource_dependent.py", "tests/scheduling/test_resource_dependent_assignment_windows.py", "tests/scheduling/test_resource_dependent_placement.py", "tests/test_persisted_resource_leveling_resolver.py", "tests/test_schedule_evaluator.py", "tests/test_authoritative_schedule_query.py"),
        coverage=MAPPED_NOT_PROVEN,
        known_gap="Implemented subset: date-based Resource Dependent activities derive duration from driving assignments. For a not-started activity, Planned Units divided by the driver's daily rate gives total duration, and a persisted Remaining Duration must equal that derived duration rather than silently compressing the schedule. For an in-progress activity, every assignment must declare Actual Units plus Remaining Units that reconcile to Planned Units (actual + remaining = planned); total duration still comes from Planned Units, remaining duration from Remaining Units, and the longest remaining driver selects the activity calendar and remaining duration, with an equal-remaining tie between different calendars failing closed. Persisted time-phased rows for an in-progress assignment are remaining demand, must reconcile to Remaining Units, and are placed only as work still to be performed; a changed remaining row or remaining duration after publication fails closed as stale. Each driver's daily rate is evaluated on its own exact versioned resource calendar. Nondriving assignments are placed independently against their exact versioned calendars and persisted capacity. Remaining gaps include completed Resource Dependent activities, non-daily and fractional driving rates, Level of Effort and WBS Summary handling, and parity between the forward-pass progress anchor and the Data Date/remaining-start P6 behavior. The wider relationship, lag, calendar, priority and infeasible-window matrix remains unqualified; do not claim complete Version 26 parity.",
        acceptance_evidence=("Driving flag and time-phased demand traverse persistence/read/write/snapshot/hash", "Longest driving assignment controls duration in the supported daily-rate subset", "Multiple driving assignments may use different versioned calendars and units; the longest driver selects the activity calendar and an equal-duration calendar tie fails closed", "Not-started Remaining Duration must equal the derived duration; in-progress assignments derive remaining duration from Remaining Units, reconcile actual + remaining to Planned Units, and fail closed on mismatch, missing progress, completed activities or calendar ties", "Persisted remaining-demand rows for an in-progress assignment are placed only as remaining work and a changed row after publication fails closed as stale", "Nondriving assignments are independently placed against versioned resource calendars and capacity", "SQLite and PostgreSQL integration plus focused regression tests pass on the same commit"),
    ),
    P6CodeReference(
        id="RES-002", area="Resources / Leveling", feature="Resource leveling controls and priority order",
        p6_ui_entry="Tools > Level Resources / Tools > Schedule > Options > Level Resources",
        required_semantics="Leveling must respect persisted, time-phased resource demand, effective available capacity, activity relationships/constraints, resolved per-activity calendars, activity priority, selected resources, float limits, allowed overallocation, preserve-Early/Late settings and calculation options. Production leveling must consume an immutable input bound to the same tenant/project/revision, schedule snapshot hash and calculation identity; it must fail closed for missing or mismatched calendar versions, capacity slices or authorization scope. The final resource-load invariant must remain enforced after each accepted movement and CPM recalculation.",
        user_options=("Level all resources", "Selected resource list", "Level within activity Total Float", "Minimum float to preserve", "Maximum percent to over-allocate", "Consider assignments in other projects with priority equal/higher than", "Preserve scheduled Early/Late dates", "Recalculate assignment costs after leveling", "Priority field", "Sort: Ascending/Descending/Hierarchy where allowed", "Write leveling log / View log", "Projects whose scheduling options control leveling"),
        official_sources=(ORACLE_SOURCES["schedule"], "https://docs.oracle.com/cd/G48902_01/client_help/en_US/level_resources.htm", ORACLE_SOURCES["leveling_dialog"], ORACLE_SOURCES["resource_planning"]),
        cubi_code_paths=("src/construction_pm/p6_persisted_resource_leveling_resolver.py", "src/construction_pm/backend_p0/authoritative_schedule_query.py", "src/construction_pm/http/production_composition.py", "src/construction_pm/authoritative_schedule_input_composer.py", "src/construction_pm/p6_resource_leveling_read_adapter.py", "src/construction_pm/p6_versioned_resource_calendar_resolver.py", "src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/scheduling/leveling_boundary.py", "src/construction_pm/scheduling/resource_leveling.py", "src/construction_pm/scheduling/leveling_scheduler.py", "src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/schedule_evaluator.py"),
        regression_tests=("tests/test_persisted_resource_leveling_resolver.py", "tests/test_authoritative_schedule_snapshot_composer.py", "tests/test_authoritative_schedule_query.py", "tests/test_p6_resource_leveling_read_adapter.py", "tests/scheduling/test_public_forward_backward_leveling.py", "tests/scheduling/test_authoritative_schedule_batch.py"),
        coverage=MAPPED_NOT_PROVEN,
        known_gap="The production write/commit/snapshot/query path and exact calendar version binding are implemented and tested, but full Version 26 equivalence is not proven. Independent semantic fixtures/review are still required for demand versus capacity units and hours-per-period conversion, complete PriorityList/ResourceList and hierarchical ordering behavior, resource shifts, multi-project thresholds, movement horizon, cost recalculation, and unresolved-overload logging. Keep Issue #1468 open until those cases are accepted.",
        acceptance_evidence=("Exact-head Python 3.11/3.12/3.13, web/desktop/mobile/client-sync typecheck and PostgreSQL Sync State Integration pass on the merged production path", "Real persisted assignments and periods resolve exact resource calendar ID+version", "Stale snapshot, missing calendar version and authorization-scope mismatch fail closed", "Independent semantic review validates every selected leveling option and resource unit conversion"),
    ),
    P6CodeReference(
        id="RES-003", area="Resources / Capacity and calendars", feature="Max Units/Time, effective rates and unit/time conversion",
        p6_ui_entry="Enterprise > Resources > Resource Details > Units & Prices / Calendar",
        required_semantics="Resource capacity is effective-dated and unit-aware. Use the exact versioned resource calendar and its work-time rules for each capacity slice. Demand and capacity must share a documented unit and time-period basis; explicit resource Max Units/Time, assignment Units/Time and the Hours-per-Time-Period conversion are distinct sources. Percentage capacity needs an explicit full-time base. Never infer an 8-hour day, treat Max Units/Time as assignment rate, or fall back to an ID-only/latest calendar.",
        user_options=("Max Units/Time", "Effective date", "Rate time period", "Calendar/global time-period source", "Unit of measure", "Percentage or absolute capacity where supported", "Standard work hours and time-period conversions", "Calendar version and effective exceptions"),
        official_sources=(ORACLE_SOURCES["calendars"], ORACLE_SOURCES["resource_planning"], ORACLE_SOURCES["resources"], "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-project/26/rest-api/op-calendar-standarddetailedworkhours-put.html", "https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-project/26/rest-api/op-calendar-detailedworkhours-put.html"),
        cubi_code_paths=("src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/p6_versioned_resource_calendar_resolver.py", "src/construction_pm/p6_persisted_resource_leveling_resolver.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_read_api.py", "src/construction_pm/scheduling/calendar_periods.py", "docs/architecture/RESOURCE_CALENDAR_VERSION_BINDING_2026-10-21.md"),
        regression_tests=("tests/test_authoritative_schedule_snapshot_composer.py", "tests/test_persisted_resource_leveling_resolver.py", "tests/test_p6_versioned_resource_calendar_resolver.py", "tests/test_p6_resource_leveling_read_adapter.py"),
        coverage=MAPPED_NOT_PROVEN,
        known_gap="Exact ID/version and capacity-slice identity are implemented, but there is still no full verified mapping for resource Max Units/Time, calendar total_work_hours, date-specific DetailedWorkHours and Hours-per-Time-Period conversion. Until the underlying persisted source contracts agree and reference cases prove unit conversion, fail closed for unsupported or ambiguous records. Do not claim full resource-capacity semantic parity.",
    ),
    P6CodeReference(
        id="RES-004", area="Resources / Assignment calculations", feature="Assignment units, actual units, remaining units and Units/Time",
        p6_ui_entry="Edit > User Preferences > Calculations / Activity Details > Resources",
        required_semantics="Preserve assignment Units/Time separately from resource Max Units/Time. When staffing changes, honor preserve-versus-recalculate preference and activity duration type. Validate actual/remaining values against activity state and retain explicit units.",
        user_options=("Preserve Units, Duration and Units/Time", "Recalculate Units, Duration and Units/Time", "Rate type", "Role/resource assignment"),
        official_sources=(ORACLE_SOURCES["assignment_calculations"], ORACLE_SOURCES["unit_entry"], ORACLE_SOURCES["resources"]),
        cubi_code_paths=("src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_write_api.py", "src/construction_pm/p6_resource_read_api.py"),
        regression_tests=("tests/test_p6_resource_assignment_repository.py", "tests/test_p6_postgres_resource_assignment.py"),
        coverage=MAPPED_NOT_PROVEN,
    ),
    P6CodeReference(
        id="CST-001", area="Cost / Resource and role rates", feature="Resource and role cost calculation",
        p6_ui_entry="Activity Details > Resources > Rate Type / Resource Details > Units & Prices",
        required_semantics="For each assigned resource/role, calculate planned/budgeted, actual and remaining cost separately from the applicable quantity × price/unit and selected rate type/source/effective time period. Preserve currency and precision. At-completion cost and variance rollups must identify their source baseline and cost components. Scheduling/leveling recalculates multi-rate costs only when the configured option requests it; never use one current rate for all periods without checking effective dates.",
        user_options=("Rate Type", "Currency", "Recalculate assignment costs after scheduling", "Planned/Actual/Remaining values"),
        official_sources=(ORACLE_SOURCES["resources"], ORACLE_SOURCES["schedule_options"]),
        cubi_code_paths=("src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_cost_account_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Complete P6 cost field/rate precedence, effective-date and rounding policies need exhaustive reference and formula tests.",
    ),
    P6CodeReference(
        id="CST-002", area="Cost / Expenses", feature="Project expenses and cost accounts",
        p6_ui_entry="Project > Activities > Activity Details > Expenses / Cost Accounts",
        required_semantics="Keep expense item, cost account, accrual timing, planned/actual cost and assignment/resource cost as separate concepts. Activity/WBS/project linkage and rollup rules must be explicit.",
        user_options=("Expense item/type", "Accrual type", "Cost account", "Planned/Actual cost"),
        official_sources=(ORACLE_SOURCES["help_toc"],),
        cubi_code_paths=("src/construction_pm/p6_expense_repository.py", "src/construction_pm/p6_cost_account_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Official field-by-field expense semantics and rollup/rounding test cases remain to be completed.",
    ),
    P6CodeReference(
        id="EVM-001", area="Progress / Earned Value", feature="WBS Earned Value technique settings",
        p6_ui_entry="Project > WBS > WBS Details > Earned Value",
        required_semantics="Honor WBS-level technique for performance percent complete and ETC. Methods such as 0/100, 50/50 and custom percent complete have distinct earning rules; ETC may use remaining cost or configured performance factor. Overrides/default inheritance must be traceable.",
        user_options=("Activity Percent Complete", "Resource curves/future-period buckets", "WBS milestones/weighted milestones", "0/100", "50/50", "Custom Percent Complete", "ETC = remaining activity cost", "PF=1", "PF=1/CPI", "PF=1/(CPI*SPI)", "User-defined PF", "WBS-specific setting"),
        official_sources=(ORACLE_SOURCES["wbs_earned_value"],),
        cubi_code_paths=("src/construction_pm/scheduling/evm_source.py", "src/construction_pm/scheduling/earned_schedule.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/p6_baseline_activity_repository.py", "src/construction_pm/p6_earned_value_read_model.py", "src/construction_pm/project_schedule_settings_repository.py"),
        regression_tests=("tests/scheduling/test_evm_source.py", "tests/test_p6_baseline_activity_repository.py", "tests/test_p6_earned_value_read_model.py"),
        coverage=INVENTORY_REQUIRED,
        known_gap="Activity-level earned-value techniques and all documented ETC estimators are implemented and tested. Still open: inheritance and overrides of the technique at WBS level, weighted WBS milestones (whose required facts are not yet persisted and therefore fail closed), and an end-to-end field audit of every WBS Earned Value setting.",
    ),
    P6CodeReference(
        id="EVM-002", area="Progress / Earned Schedule", feature="Earned Schedule and schedule-performance reconciliation",
        p6_ui_entry="Project control reports / progress and performance analysis",
        required_semantics="Keep earned-value schedule indicators distinct from time-based Earned Schedule measures. Document each metric's definition, period basis, zero-denominator behavior, calendar/time unit and reconciliation between schedule variance/index and duration/time variance/index.",
        user_options=("Reporting period", "Baseline selection", "Calculation date/Data Date", "Time unit and calendar"),
        official_sources=(ORACLE_SOURCES["help_toc"],),
        cubi_code_paths=("src/construction_pm/scheduling/earned_schedule.py", "src/construction_pm/scheduling/__init__.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="CUBI Earned Schedule extension formulas and native P6 metric boundaries must be documented separately.",
    ),
    P6CodeReference(
        id="BAS-001", area="Baselines", feature="Create, maintain and assign baselines",
        p6_ui_entry="Project > Maintain Baselines / Project > Assign Baselines",
        required_semantics="Separate baseline snapshot creation from assignment for summarization/comparison. Support project, primary, secondary and tertiary roles as applicable, with immutable identity and audit semantics.",
        user_options=("Create current-project copy", "Convert another project to baseline", "Project baseline", "Primary", "Secondary", "Tertiary"),
        official_sources=(ORACLE_SOURCES["create_baseline"], ORACLE_SOURCES["assign_baseline"]),
        cubi_code_paths=("src/construction_pm/p6_baseline_api.py", "src/construction_pm/p6_baseline_repository.py", "src/construction_pm/p6_baseline_activity_repository.py", "src/construction_pm/p6_baseline_assignment.py", "src/construction_pm/p6_baseline_conversion.py", "src/construction_pm/p6_earned_value_read_model.py", "shared/contracts/p6-baseline-api.v1.schema.json", "shared/contracts/p6-baseline-assignment-api.v1.schema.json", "shared/contracts/p6-baseline-conversion-api.v1.schema.json"),
        regression_tests=("tests/test_p6_baseline_repository.py", "tests/test_p6_baseline_activity_repository.py", "tests/test_p6_baseline_assignment_and_conversion.py", "tests/test_p6_baseline_role_http.py", "tests/test_p6_postgres_baseline_assignment.py", "tests/test_p6_earned_value_read_model.py"),
        coverage=MAPPED_NOT_PROVEN,
        known_gap="Project/primary/secondary/tertiary baseline identity, scoped reads, revision conflicts and immutable baseline-activity values are implemented and tested against both SQLite and PostgreSQL repositories. Summary-role assignment (with explicit reassignment and audit history) and atomic cross-project conversion now exist over versioned contract/API/HTTP boundaries. Still open: Version 26 reference fixtures for assign/convert, selective baseline update (#1483 scope), and PostgreSQL execution from CI.",
    ),
    P6CodeReference(
        id="BAS-002", area="Baselines", feature="Selective baseline update and comparison",
        p6_ui_entry="Project > Maintain Baselines > Update / Activities baseline variance columns",
        required_semantics="Updating a baseline must preserve selected scope: project details, all activities or filtered subset, plus activity/resource-assignment data choices. Never overwrite data excluded by the user's selection.",
        user_options=("Project details", "All activities", "Filtered activities", "Add/Delete/Update records", "Activity data types", "Resource assignment data types"),
        official_sources=(ORACLE_SOURCES["update_baseline"], ORACLE_SOURCES["assign_baseline"]),
        cubi_code_paths=("src/construction_pm/p6_baseline_api.py", "src/construction_pm/p6_baseline_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Per-tab/per-field baseline update mapping and variance formula test matrix remain to be enumerated.",
    ),
    P6CodeReference(
        id="VIEW-001", area="Views / Activity grid and Gantt", feature="Configurable columns, sorting, grouping, filters and timeline scales",
        p6_ui_entry="Project > Activities; Layout / columns / filters / group and sort / Gantt timescale",
        required_semantics="Separate stored field identity from each view's column settings. Persist stable field IDs, order, visibility, width, sort/group/filter definitions and timescale. Timeline/grid edits must call authoritative typed APIs and must not calculate schedule dates in the UI.",
        user_options=("Show/hide columns", "Reorder/resize", "Sort", "Group", "Filter", "Gantt timescale", "Layout scope and persistence"),
        official_sources=(ORACLE_SOURCES["help_toc"],),
        cubi_code_paths=("apps/web/src/p6-activity-wbs-grid.ts", "apps/web/src/workspace-model.ts", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Full menu/column/field inventory, persistence and end-to-end timeline edit tests are still required.",
    ),
    P6CodeReference(
        id="VIEW-002", area="Views / Reports and print", feature="Saved report profiles, output layout and printable reports",
        p6_ui_entry="Reports / Layouts / print-preview and export workflows",
        required_semantics="A saved report profile is configuration, not output. Bind reports to project revision/Data Date/baseline and selected fields; preserve units/localization and report missing/unsupported fields instead of silently dropping them.",
        user_options=("Report profile", "Selected fields", "Project/revision", "Baseline", "Date range", "Locale", "Page layout/output format"),
        official_sources=(ORACLE_SOURCES["help_toc"],),
        cubi_code_paths=("src/construction_pm/p6_report_profile_repository.py", "docs/architecture/P6_REPORT_PROFILE_MAPPING_PERSISTENCE_V1.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="P6 report menu inventory and CUBI A4/PDF/XLSX output parity are not certified by this registry.",
    ),
    P6CodeReference(
        id="DATA-001", area="Interoperability", feature="P6 project/resource import-export mapping",
        p6_ui_entry="File > Import / Export and supported integration APIs",
        required_semantics="Maintain versioned field maps for project XER, resource-only XER, XLSX and APIs where supported. Record type, units, nullable/default behavior, read/write capability, version provenance and round-trip behavior. Report unsupported data rather than silently dropping it.",
        user_options=("Format/version", "Project vs resource-only export", "Selected scope", "Conflict/update behavior", "Import validation report"),
        official_sources=(ORACLE_SOURCES["help_toc"], ORACLE_SOURCES["pro_user_guide_portal"], ORACLE_SOURCES["eppm_import_export"], ORACLE_SOURCES["eppm_rest_api"]),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md", "src/construction_pm/activity_master_repository.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_baseline_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        product_context="P6 Professional Version 26 + EPPM Version 26 import/export/API sources; record applicability per format",
        known_gap="Current official portals list project XER, resource-only XER, role-only XER, XLSX, MPX/XML, CPP, IPMDAR, UN/CEFACT and Unifier maps as applicable. Every field and round-trip rule still needs a concrete CUBI mapping.",
    ),
    P6CodeReference(
        id="DATA-002", area="Data model / Field registry", feature="Complete field, column, enum and formula catalog",
        p6_ui_entry="All P6 menus, tabs, dialogs, Activity/WBS/resource tables and layouts",
        required_semantics="For every field record stable ID, display name, business object, type, unit, read/write status, null/default rule, calculated/stored status, sort/filter support, product context, version, API/database/import/export mapping and test evidence.",
        user_options=("Filter/sort", "Editable/read-only", "Calculated/stored", "Version/context", "UDF/custom field"),
        official_sources=(ORACLE_SOURCES["help_toc"], ORACLE_SOURCES["pro_user_guide_portal"], ORACLE_SOURCES["eppm_all_guides"], ORACLE_SOURCES["eppm_rest_api"]),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md", "src/construction_pm/p6_code_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        product_context="P6 Professional UI field catalog + P6 EPPM data dictionary/API where applicable",
        known_gap="The full P6 Professional UI/field inventory must remain separate from EPPM data dictionary/API objects; exhaustive field-level mapping remains open.",
    ),
    P6CodeReference(
        id="DATA-003", area="Data model / Custom formulas", feature="Safe formula engine and recalculation dependencies",
        p6_ui_entry="Formula-capable fields/columns and project-control calculations",
        required_semantics="If custom formulas are offered, compile through tokenizer/parser/typed AST/dependency graph, detect cycles, enforce units/null behavior, evaluate deterministically and never execute arbitrary Python/JavaScript via eval-style execution.",
        user_options=("Formula definition", "Result type", "Units", "Null behavior", "Dependency/recalculation policy"),
        official_sources=(ORACLE_SOURCES["help_toc"],),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md",),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="The CUBI formula field catalog and executable evaluator path must be linked and tested before any formula-parity claim.",
    ),
    P6CodeReference(
        id="AUTH-001", area="Authoritative input / Reproducibility", feature="Persisted records to immutable schedule snapshot",
        p6_ui_entry="Schedule/recalculation command and every action that changes scheduling inputs",
        required_semantics="Read authoritative activities, relationships, constraints, settings, calendars and resources within tenant/project/revision scope; validate them; bind exact versions to an immutable snapshot/hash; calculate from that snapshot; publish with revision checks. Unsupported semantics must fail closed rather than be omitted.",
        user_options=("Project revision", "Schedule mode", "Calculation time zone", "Calendar versions", "Resource/relationship settings", "Snapshot identity"),
        official_sources=(ORACLE_SOURCES["help_toc"], ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/authoritative_schedule_input_composer.py", "src/construction_pm/schedule_snapshot_materializer.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/http/production_composition.py", "src/construction_pm/http/project_lifecycle_routes.py"),
        regression_tests=("tests/test_authoritative_schedule_snapshot_composer.py",),
        coverage=MAPPED_NOT_PROVEN,
    ),

    P6CodeReference(
        id="SCH-011", area="Scheduling / General controls", feature="Automatic scheduling and coupled schedule actions",
        p6_ui_entry="Tools > Schedule > Options > General",
        required_semantics="Represent automatic recalculation after date-affecting changes, automatic resource leveling during scheduling, and cost recalculation after scheduling as separate user-selected settings. Do not silently turn on leveling or cost recalculation merely because schedule calculation runs. Record which open project's schedule options control a multi-project scheduling run.",
        user_options=("Schedule automatically when a change affects dates", "Level resources during scheduling", "Recalculate assignment costs after scheduling", "Use scheduling options from selected open project", "Default settings/reset"),
        official_sources=(ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["schedule_dialog"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/schedule_evaluator.py", "src/construction_pm/project_schedule_settings_repository.py", "src/construction_pm/http/project_lifecycle_routes.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Each general-option persisted value must be traced into production composition and tested for both enabled and disabled behavior.",
    ),
    P6CodeReference(
        id="SCH-012", area="Scheduling / Out-of-sequence SS logic", feature="Start-to-start lag expiry basis",
        p6_ui_entry="Tools > Schedule > Options > General > Calculate start-to-start lag from",
        required_semantics="When an SS predecessor is out of sequence, the chosen basis changes how expired and remaining lag are computed. Early Start bases expiry on the predecessor internal Early Start and elapsed work periods; Actual Start bases it on the recorded actual start and elapsed time. This selector is disabled when Actual Dates mode is used and must not be treated as active in that mode.",
        user_options=("Early Start", "Actual Start", "Disabled under Actual Dates mode"),
        official_sources=(ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["relationship_lag"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/out_of_sequence.py", "src/construction_pm/scheduling/relationships.py", "src/construction_pm/scheduling/time_forward_pass.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py"),
        coverage=MAPPED_NOT_PROVEN,
        acceptance_evidence=("SS out-of-sequence tests distinguish Early Start from Actual Start", "Actual Dates mode rejects/ignores no user option silently; behavior matches official rule"),
    ),
    P6CodeReference(
        id="SCH-013", area="Scheduling / Schedule dialog", feature="Multi-project Data Date, forecast start and scheduling log",
        p6_ui_entry="Tools > Schedule dialog",
        required_semantics="Support each project's own Data Date or applying one selected Data Date to all open projects. The forecast-start option, when selected, uses the forecast date rather than the project's planned start/current Data Date. Scheduling logs must report the run and distinguish append/overwrite and HTML/plain output where offered.",
        user_options=("All projects use their own Data Date", "Apply selected Data Date to all opened projects", "Set Data Date and Project Planned Start to Project Forecast Start during scheduling", "Log to file", "HTML/plain log", "Overwrite/append existing log", "Schedule/Cancel/View Log"),
        official_sources=(ORACLE_SOURCES["schedule_dialog"], ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/authoritative_schedule_input_composer.py", "src/construction_pm/schedule_evaluator.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Multi-project run orchestration, forecast-start handling and schedule-log fidelity require dedicated contracts and end-to-end tests.",
    ),
    P6CodeReference(
        id="RES-005", area="Resources / Cross-project leveling", feature="Leveler project priority, resource selection and result log",
        p6_ui_entry="Tools > Level Resources dialog",
        required_semantics="In addition to per-activity priority, record the selected project settings source and any threshold for including assignments from other projects. Project leveling priority is ranked 1 (highest) through 100 (lowest). Respect hierarchical priority sort where available, output the requested leveling log, and never hide remaining over-allocation.",
        user_options=("Scheduling options source project", "Include other projects with priority at or above configured threshold", "Project leveling priority 1-100", "Field priorities", "Ascending/Descending/Hierarchy", "Level all/selected resources", "Write/View log", "Default settings"),
        official_sources=(ORACLE_SOURCES["leveling_dialog"], ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/scheduling/resource_leveling.py", "src/construction_pm/scheduling/leveling_scheduler.py", "src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/p6_resource_leveling_read_adapter.py"),
        regression_tests=("tests/test_authoritative_schedule_snapshot_composer.py",), coverage=INVENTORY_REQUIRED,
        known_gap="Cross-project priority thresholds and leveling-log behavior are not yet proven by the current registry's test mapping.",
    ),

    P6CodeReference(
        id="PRJ-001", area="Projects / EPS", feature="EPS hierarchy, project properties, defaults and project-level controls",
        p6_ui_entry="Projects window / Enterprise Project Structure / Project Details",
        required_semantics="Preserve the EPS hierarchy and project identity separately from displayed project names. Record project planned start/finish, forecast start where applicable, responsible organization, project calendar, Data Date, status and project-level defaults. The selected project context must determine settings without cross-project leakage.",
        user_options=("EPS parent/child", "Project ID/name", "Planned Start/Finish", "Forecast Start", "Project Calendar", "Data Date", "Project status", "Default project/template"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["schedule_dialog"]),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "src/construction_pm/project_schedule_settings_repository.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/test_project_lifecycle_http_routes.py",),
        coverage=INVENTORY_REQUIRED,
        known_gap="A complete Version 26 project/EPS field registry and end-to-end inheritance/default-resolution test matrix still need to be enumerated.",
    ),
    P6CodeReference(
        id="WBS-001", area="WBS / Work breakdown", feature="WBS hierarchy, status, earned-value defaults and rollups",
        p6_ui_entry="Project > WBS > WBS Details",
        required_semantics="Maintain stable WBS identity, parent/child relationships, responsible organization, WBS dates/status and hierarchy-specific defaults. WBS summarization and Earned Value must use explicit rollup rules and selected baseline/technique; never treat WBS Summary activity as a regular task.",
        user_options=("WBS hierarchy/order", "WBS code/name", "Responsible OBS", "WBS status/dates", "Earned Value technique", "WBS milestones/weight", "Activity assignment to WBS"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["wbs_earned_value"]),
        cubi_code_paths=("apps/web/src/p6-activity-wbs-grid.ts", "apps/web/src/workspace-model.ts", "src/construction_pm/http/project_lifecycle_routes.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="The current scan did not verify a dedicated WBS master domain/repository. Field-level WBS persistence, authorization and summary-rollup mapping must be established before parity is claimed.",
    ),
    P6CodeReference(
        id="CODE-001", area="Codes / Custom fields", feature="Activity, project, resource and role codes; UDFs",
        p6_ui_entry="Enterprise > Project Codes / Resource Codes / Activity Codes / User Defined Fields",
        required_semantics="Keep code dictionary, code value and assignment as separate entities; preserve hierarchy, scope, stable IDs, data types, applicable subject area and assignment cardinality. UDFs must retain typed value/null semantics, and code changes must not corrupt saved layouts or filters.",
        user_options=("Global vs project/activity scope", "Code hierarchy", "Code value/description", "UDF data type", "Required/default/read-only rules", "Assignment/unassignment", "Sort/filter/group"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/p6_code_repository.py", "src/construction_pm/activity_master_repository.py", "apps/web/src/p6-activity-wbs-grid.ts"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="The complete Version 26 code/UDF types, scopes, import/export mappings and UI catalog are not yet cross-referenced to all subject-area repositories.",
    ),
    P6CodeReference(
        id="ACT-006", area="Activities / Steps", feature="Activity Steps, weighted progress and templates",
        p6_ui_entry="Project > Activities > Activity Details > Steps / Activity Step Templates",
        required_semantics="Keep activity steps as identifiable child records with their own names, sequence, weight and completion state. For weighted Physical Percent Complete, calculate from the defined step-weight method and prevent invalid sums/ambiguous empty-step behavior. Template application must preserve chosen scope and avoid duplicate step identities.",
        user_options=("Add/reorder/delete steps", "Step weight", "Step completion", "Weighted physical progress", "Create/apply step template", "Selected activity scope"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/p6_activity_step_template_repository.py",),
        regression_tests=("tests/test_p6_activity_step_template_repository.py", "tests/integration/test_p6_activity_step_template_postgres_live.py"),
        coverage=MAPPED_NOT_PROVEN,
        known_gap="Step-template persistence has code/test mappings; exact Version 26 editing rules and weighted-progress recalculation still need field-by-field acceptance evidence.",
    ),
    P6CodeReference(
        id="RES-006", area="Resources / Distribution", feature="Resource curves and future-period bucket values",
        p6_ui_entry="Enterprise > Resources > Resource Curves; Activity Details > Resources > Spreadsheet / Future Period Buckets",
        required_semantics="Preserve planned/remaining assignment units and costs by bucket, selected curve and bucket calendar/time basis. Curve distribution rules and manually entered future-period bucket values must remain distinguishable. Resource leveling must not silently reinterpret a curve as actual bucket data.",
        user_options=("Resource curve selection", "Curve shape/distribution", "Future-period bucket edit", "Time interval", "Units/cost display", "Manual bucket overrides"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["resources"], ORACLE_SOURCES["resource_planning"]),
        cubi_code_paths=("src/construction_pm/p6_resource_spread_repository.py", "src/construction_pm/p6_resource_spread_api.py", "src/construction_pm/p6_resource_assignment_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="A complete curve library, per-bucket formula mapping, UI spreadsheet mapping and round-trip tests were not verified in this pass.",
    ),
    P6CodeReference(
        id="PROG-001", area="Progress / Update workflow", feature="Update progress, apply actuals and close periods",
        p6_ui_entry="Tools > Update Progress / Tools > Store Period Performance",
        required_semantics="Distinguish entered status/progress from a scheduling run and from applying actuals. Update Progress uses Current Data Date and New Data Date; the user can update all activities highlighted by Progress Spotlight or only selected activities. When actuals are applied from timesheets, remaining duration can be recalculated based on activity Duration Type, or always recalculated under the documented Fixed Units and Fixed Units/Time behavior. Reconcile actual start/finish, actual/remaining units/cost/duration and out-of-sequence policy. Store Period Performance is a period-addressed operation distinct from an ordinary current-state update.",
        user_options=("Current Data Date", "New Data Date", "Update all highlighted activities / selected activities", "Apply actuals from timesheets", "Recalculate remaining duration based on activity Duration Type", "Always recalculate remaining duration (activities treated as Fixed Units and Fixed Units/Time)", "Remaining Duration/Units", "Actual Start/Finish", "Out-of-sequence policy", "Store period performance", "Financial period"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["progress"], ORACLE_SOURCES["data_date"]),
        cubi_code_paths=("src/construction_pm/scheduling/progress_state.py", "src/construction_pm/scheduling/remaining_work.py", "src/construction_pm/scheduling/out_of_sequence.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/scheduling/test_schedule.py",),
        coverage=INVENTORY_REQUIRED,
        known_gap="The exact Update Progress dialog operations, apply-actuals rules and closed-period performance records need a complete menu-to-domain-to-test map.",
    ),
    P6CodeReference(
        id="PORT-001", area="Portfolio / Budget", feature="Project budgets, funding sources and budget change controls",
        p6_ui_entry="Project > Budget Summary / Funding / Project Details",
        required_semantics="Keep original budget, approved changes, current budget, funding source/period and forecast cost as distinct values. Rollups must preserve project/WBS ownership, currency, approval history and the difference between budget and schedule-derived cost.",
        user_options=("Budget amount", "Funding source", "Funding period", "Approved/unapproved change", "Project/WBS rollup", "Currency", "Forecast vs budget"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md", "src/construction_pm/http/project_lifecycle_routes.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="This scan did not find a verified complete P6 budget/funding implementation path; domain schemas, currency/period behavior and audit tests must be identified or built.",
    ),
    P6CodeReference(
        id="RISK-001", area="Project controls / Risks and issues", feature="Issues, thresholds, risks and linked project documents",
        p6_ui_entry="Project > Issues / Thresholds / Risks / Project Documents",
        required_semantics="Maintain a risk as a distinct entity with stable identity, risk category, cause/event/effect, probability, impact, response/owner/status and linked activity/WBS scope. Risk assessment and response state must be auditable and must not be conflated with threshold-generated issues or ordinary issues.",
        user_options=("Risk category", "Probability/impact", "Response/owner/status", "Assign/remove risk from activity", "Linked WBS/activity/evidence"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md", "src/construction_pm/http/project_lifecycle_routes.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="P6 Professional Help labels this risk feature as Professional-only; the risk model, risk assignment behavior and response history do not yet have a verified dedicated CUBI domain/path and end-to-end tests.",
    ),
    P6CodeReference(
        id="VIEW-003", area="Views / Timeline", feature="Gantt editing, data-date/progress lines, bars and timescale",
        p6_ui_entry="Project > Activities > Gantt Chart > Timescale / Bars / Progress Line / Data Date Line",
        required_semantics="A Gantt drag/edit must submit a domain mutation and then recalculate with the same authoritative engine as all other clients. Distinguish planned/early/late/actual/baseline/remaining dates and progress from drawing coordinates. Zoom/timescale and line/bar visibility are presentation state, not calculation settings.",
        user_options=("Edit start/finish/duration where permitted", "Data Date line", "Progress line", "Baseline bars", "Early/Late bars", "Timescale unit/interval", "Nonwork display", "Bar styles and visibility", "Zoom/scroll"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("apps/web/src/p6-activity-wbs-grid.ts", "apps/web/src/workspace-model.ts", "src/construction_pm/http/project_lifecycle_routes.py", "src/construction_pm/schedule_evaluator.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="A production Gantt/timeline read-edit-write-recalculate path and visual regression tests have not been proven through the current mapping.",
    ),
    P6CodeReference(
        id="VIEW-004", area="Views / Analysis", feature="Activity Network, Trace Logic, usage profiles and tracking layouts",
        p6_ui_entry="Project > Activities > Activity Network / Trace Logic / Activity Usage / Resource Usage / Tracking Layout",
        required_semantics="Views must render from versioned schedule, relationship and time-phased assignment facts. Trace Logic should show the actual driving predecessor/successor chain from the calculation result. Usage profile values must reconcile to assignment-period data; zoom/scale must not alter underlying values.",
        user_options=("Activity Network display", "Trace Logic path", "Activity/resource usage profile", "Spreadsheet time scale", "Unit/cost display", "Tracking layout", "Baseline/actual/remaining series"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["critical"], ORACLE_SOURCES["resource_planning"]),
        cubi_code_paths=("src/construction_pm/scheduling/p6_activity_scheduler_outputs.py", "src/construction_pm/scheduling/resource_leveling.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_spread_repository.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="No exhaustive source-to-renderer map for Activity Network, Trace Logic, profiles, and tracking layouts has yet been established.",
    ),
    P6CodeReference(
        id="VIEW-005", area="Views / Layout operations", feature="Group, sort, filter, summarize and reusable layouts",
        p6_ui_entry="Project > Activities > Layout / Group and Sort / Filters / Summarize",
        required_semantics="Keep field identity, view layout and filter definition separate. Support stable criteria, grouping levels, sort direction, WBS/project rollups, user/project/global scope and persistence. Calculated columns use the typed shared calculation engine. A filter must not mutate or delete records.",
        user_options=("Saved layouts", "Column selection/order/width", "Group levels", "Sort field/direction", "Filter rules", "User/project/global scope", "Summary/rollup behavior"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("apps/web/src/p6-activity-wbs-grid.ts", "apps/web/src/workspace-model.ts", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Exact P6 saved-layout scope, filter operators, group/sort fields and rollup behavior need a complete menu/field matrix.",
    ),
    P6CodeReference(
        id="REPORT-001", area="Reports / Publishing", feature="Reports, project website publishing and summary services",
        p6_ui_entry="Tools > Reports / Tools > Publish / Summary services",
        required_semantics="Report definitions must record selected fields, grouping, filters, baseline, project revision, Data Date, locale and output format. Published output and summarization must be reproducible from identified source data; unsupported fields must be reported rather than omitted silently.",
        user_options=("Report definition", "Report fields/grouping/filter", "Output format", "Publishing scope", "Schedule/period", "Summary service policy", "Locale and page settings"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/p6_report_profile_repository.py", "docs/architecture/P6_REPORT_PROFILE_MAPPING_PERSISTENCE_V1.md", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="P6 report catalog, website publishing and summary-service schedule need exact implementation paths and reproducible output tests.",
    ),
    P6CodeReference(
        id="TOOLS-001", area="Tools / Global change", feature="Global Change, date arithmetic and safe custom updates",
        p6_ui_entry="Tools > Global Change",
        required_semantics="Any bulk-change feature must model target object, filter criteria, old-value conditions, assignment expressions, arithmetic/date arithmetic, preview, affected-record count and explicit commit. Validate types/units and tenant/project scope; keep an audit of before/after values. Never evaluate arbitrary Python or JavaScript expressions.",
        user_options=("Select target subject/field", "Filter condition", "Assignment expression", "Arithmetic/date arithmetic", "Preview changes", "Apply/cancel", "Audit"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md", "src/construction_pm/http/project_lifecycle_routes.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="No verified safe Global Change evaluator/transaction path was found in this source scan; do not expose the capability as complete before it exists and is tested.",
    ),
    P6CodeReference(
        id="TOOLS-002", area="Tools / Quality checking", feature="Project Checker and top-down estimation",
        p6_ui_entry="Tools > Check Schedule / Project Checker / Top-Down Estimation",
        required_semantics="Quality checks must be deterministic, versioned and explain every finding with affected entity and evidence. Top-down estimates must record allocation rule, total, WBS scope and allocation basis; they must not overwrite detailed estimates without explicit confirmation.",
        user_options=("Check profile", "Severity thresholds", "Run scope", "Estimate total", "WBS/activity allocation basis", "Preview/accept"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md", "docs/roadmap/STAGE_STATUS.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Exact Project Checker and Top-Down Estimation implementation mappings and acceptance suites remain unverified.",
    ),
    P6CodeReference(
        id="FIN-001", area="Administration / Units and finance", feature="Admin preferences, currencies and financial periods",
        p6_ui_entry="Admin Preferences / Admin Categories > Currencies / Financial Periods / Time Periods",
        required_semantics="Central defaults such as hours/day, hours/week, hours/month, hours/year, currency precision/exchange rate and financial period definitions must be versioned and explicit in calculations. A user locale or UI preference must not silently change a project calculation's persisted unit conversions.",
        user_options=("Hours per day/week/month/year", "Standard time period", "Currency/precision/exchange rate", "Financial periods", "Week start/day preferences", "Default duration/EV settings"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["calendars"]),
        cubi_code_paths=("src/construction_pm/scheduling/calendar_periods.py", "src/construction_pm/scheduling/calendar.py", "src/construction_pm/project_schedule_settings_repository.py", "src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/p6_cost_account_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Admin-category complete list, currency/time-period precedence, precision and financial period rules are not fully mapped to source and tests.",
    ),
    P6CodeReference(
        id="AUTH-002", area="Administration / Security", feature="Users, global/project profiles and resource security",
        p6_ui_entry="Admin Categories > Users / Security Profiles / Global Profiles / Project Profiles / OBS",
        required_semantics="Enforce least privilege at the domain/API layer, with project and organization scope checked for every read/write. UI hiding is not authorization. Changing profiles must not mutate project data; all denied writes must have no side effects and privileged operations must be auditable.",
        user_options=("User account", "Global profile", "Project profile", "OBS scope", "Resource access", "Field/operation permission"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "src/construction_pm/http/production_composition.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=("tests/test_project_lifecycle_http_routes.py",),
        coverage=INVENTORY_REQUIRED,
        known_gap="P6 security profile and resource-access matrix must be compared to CUBI authorization contracts action by action.",
    ),
    P6CodeReference(
        id="OFFLINE-001", area="Projects / Offline and multi-project", feature="Project checkout/check-in, local cache and multi-project boundaries",
        p6_ui_entry="File > Open / Check Out / Check In / Multiple Projects / Local Cache",
        required_semantics="Treat online authoritative revision, local cached revision, pending edits and conflicts as distinct state. Check-in must use optimistic concurrency, preserve immutable mutation identity and reject conflicting reuse. Multi-project calculations must explicitly bind external relationships and resource assumptions instead of combining arbitrary cached snapshots.",
        user_options=("Open one/multiple projects", "Check out/check in", "Offline cache", "Refresh/reconcile", "Conflict resolution", "Retry queue", "Project revision"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/scheduling/multi_project_float.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="CUBI offline contracts exist in the architecture; full P6 workflow equivalence and multi-project cache consistency remain unverified.",
    ),

    P6CodeReference(
        id="ROLE-001", area="Resources / Roles", feature="Roles, proficiency, limits and role-rate calculations",
        p6_ui_entry="Enterprise > Roles; Activity Details > Resources > Assign by Role",
        required_semantics="Keep role definitions, proficiency, role limits, role-to-resource mapping, assignment role, role rate and actual assigned resource distinct. Role-based planning differs from assigning a named resource; substitution must preserve quantities, rate source and cost basis.",
        user_options=("Role", "Proficiency", "Role limit by time", "Price/unit rates over time", "Assign role to activity", "Assign resource from role", "Rate type", "Rate source", "Replace resource/role"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["resources"], ORACLE_SOURCES["assignment_calculations"]),
        cubi_code_paths=("src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/p6_resource_write_api.py", "src/construction_pm/p6_cost_account_repository.py"),
        regression_tests=("tests/test_p6_resource_assignment_repository.py",),
        coverage=INVENTORY_REQUIRED,
        product_context="P6 Professional Version 26; validate role parity separately",
        known_gap="No verified full role-master, role-rate and role-limit persistence chain was found in the current source inventory.",
    ),
    P6CodeReference(
        id="PREF-001", area="Preferences / Calculation defaults", feature="User and project resource/role assignment calculation options",
        p6_ui_entry="Edit > User Preferences > Calculations / Projects > Defaults / Admin Preferences",
        required_semantics="Calculation preferences must be explicit and versioned. Assignment changes must honor preserve/recalculate rules for duration, units and Units/Time. Project defaults for activity type, duration type, percent complete, rate type and calendar apply to new records unless the user explicitly requests a bulk change.",
        user_options=("Preserve Units, Duration and Units/Time", "Recalculate Units, Duration and Units/Time", "Default activity type", "Default duration type", "Default percent complete type", "Default activity calendar", "Default resource rate type", "Default cost account", "Hours per time period"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["assignment_calculations"], ORACLE_SOURCES["edit_calendar"]),
        cubi_code_paths=("src/construction_pm/project_schedule_settings_repository.py", "src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/calendar_periods.py", "src/construction_pm/p6_resource_assignment_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Each preference needs schema/version, persisted setting, UI binding and regression proving a changed default does not silently mutate existing data.",
    ),
    P6CodeReference(
        id="REFL-001", area="Projects / Reflection and what-if", feature="Reflection creation, comparison and controlled merge",
        p6_ui_entry="Project > Create Reflection / Reflection differences / Merge with source project",
        required_semantics="A what-if/reflection copy preserves source identity and revision; differences are compared by typed entities; merge requires explicit scope and conflict policy; stale updates are rejected and accepted changes audited. A reflection must not silently overwrite authoritative activity/relationship data.",
        user_options=("Create reflection", "Compare differences", "Print difference report", "Select merge scope", "Conflict handling", "Merge/cancel"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["pro_user_guide_portal"]),
        cubi_code_paths=("src/construction_pm/schedule_snapshot_materializer.py", "src/construction_pm/http/project_lifecycle_routes.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        product_context="P6 Professional Version 26 / CUBI what-if workflow",
        known_gap="No complete reflection entity, difference-report or merge-conflict implementation was verified in this review.",
    ),
    P6CodeReference(
        id="NOTE-001", area="Activities / Notes and documents", feature="Activity notebooks, topics and timeline attachments",
        p6_ui_entry="Activity Details > Notebook / Gantt Chart > Text and Curtain Attachments / Admin Categories > Notebook Topics",
        required_semantics="Keep a notebook record separate from the activity, support topic/sequence and access context, and link attachments through stable references. Hiding/removing a visual Gantt attachment must not delete its source note/document unless explicitly requested.",
        user_options=("Notebook topic", "Note text", "Activity/WBS/project association", "Gantt text attachment", "Curtain attachment", "Show/hide attachment", "Permission and audit"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/activity_master_repository.py", "apps/web/src/p6-activity-wbs-grid.ts", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Dedicated notebook/topic/attachment domain and storage paths are not yet mapped; activity-grid support does not prove notebook parity.",
    ),
    P6CodeReference(
        id="ANALYSIS-001", area="Resource analysis / Forecasting", feature="Resource explorer, analysis profiles and dynamic leveling",
        p6_ui_entry="Tracking > Project Gantt/Profile and Resource Analysis / Resource Explorer",
        required_semantics="Forecast capacity and demand as a time-phased view bound to assignment periods, current rates, calendar snapshots and project scope. Dynamic leveling proposals explain assumed availability and do not change the authoritative schedule until explicitly applied.",
        user_options=("Resource/project scope", "Profile/spreadsheet display", "Availability/limits/overtime", "Time scale", "Forecast/dynamic leveling", "Save tracking layout", "Apply/cancel proposal"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["leveling_dialog"]),
        cubi_code_paths=("src/construction_pm/p6_resource_leveling_read_adapter.py", "src/construction_pm/scheduling/resource_leveling.py", "src/construction_pm/scheduling/leveling_scheduler.py", "src/construction_pm/p6_resource_capacity_contract.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Profiles and dynamic resource-analysis forecasting need a dedicated read model and UI/contract/test mapping; existing leveling code alone does not prove parity.",
    ),
    P6CodeReference(
        id="VIZ-001", area="Visualization / P6 Visualizer", feature="Time-scaled logic diagrams and advanced visual output",
        p6_ui_entry="Tools > P6 Visualizer",
        required_semantics="Visualizer outputs derive from the same schedule snapshot as the activity grid/Gantt. Relationship logic, calendar-scaled duration, path highlighting and selected baseline remain consistent; visual positioning cannot recalculate the network.",
        user_options=("Timescaled logic diagram", "Selected activities/relationships", "Calendar/time scale", "Critical/float-path highlighting", "Baseline/actual/remaining display", "Export/print layout"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["pro_all_guides"]),
        cubi_code_paths=("src/construction_pm/scheduling/p6_activity_scheduler_outputs.py", "src/construction_pm/scheduling/authoritative_schedule.py", "apps/web/src/p6-activity-wbs-grid.ts"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        product_context="P6 Visualizer is a separate companion product; treat this as an equivalent CUBI visualization capability",
        known_gap="A separate visualizer-equivalent layout/output and logic-diagram regression suite are not mapped in this catalog.",
    ),
    P6CodeReference(
        id="DATA-004", area="Interoperability / API", feature="REST, SOAP and data dictionary contracts",
        p6_ui_entry="Integration > P6 EPPM REST API / Web Services / Data Dictionary",
        required_semantics="Maintain API endpoint/entity/field mappings separately from UI fields. Record HTTP operation, read/write behavior, ID mapping, nullability, enumerations, date/time serialization, errors, paging and concurrency. Do not infer that the API exposes every Professional UI field.",
        user_options=("API release/version", "Endpoint/entity", "Read/write capability", "Authentication/permission", "Paging/filtering", "Error mapping", "Date/time serialization"),
        official_sources=(ORACLE_SOURCES["eppm_rest_api"], ORACLE_SOURCES["eppm_integration"], ORACLE_SOURCES["eppm_all_guides"]),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "src/construction_pm/http/production_composition.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        product_context="P6 EPPM REST API Version 26; separate from Professional UI semantics",
        known_gap="Endpoint-by-endpoint API coverage, data-dictionary field mapping and contract round-trip evidence remain unenumerated.",
    ),
    P6CodeReference(
        id="DATA-005", area="Interoperability / Exchange formats", feature="Format-specific import/export semantics and loss reporting",
        p6_ui_entry="File > Import / Export",
        required_semantics="For each supported format map relevant fields, dependencies, enums, calendars, baselines, assignments, codes and custom fields. Report unsupported/transformed information before exchange; round-trip tests distinguish intentionally nonportable values from implementation loss.",
        user_options=("XER project", "XER resource-only", "XER role-only", "XLSX", "P6 XML", "Microsoft Project MPX/XML where supported", "CPP", "IPMDAR", "UN/CEFACT", "Unifier schedule-sheet integration", "Conflict/update option", "Validation report"),
        official_sources=(ORACLE_SOURCES["eppm_import_export"], ORACLE_SOURCES["eppm_all_guides"], ORACLE_SOURCES["pro_user_guide_portal"]),
        cubi_code_paths=("docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md", "src/construction_pm/activity_master_repository.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_baseline_repository.py"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        product_context="Format/product-specific; verify support for Professional versus EPPM per format",
        known_gap="No format should be treated as implemented until a versioned field map and fixture-based round-trip tests exist.",
    ),

    P6CodeReference(
        id="ISSUE-001", area="Project controls / Issues", feature="Issues, ownership, history and linked tracking layouts",
        p6_ui_entry="Project > Issues / Assign responsibility / Issue Navigator",
        required_semantics="An issue is its own record with status, priority/owner, dates/duration, history and linked project/WBS/activity/resource references. Issue duration and risk duration are not activity duration. Status changes and responsibility reassignment must be audited.",
        user_options=("Create/edit/delete issue", "Issue status", "Assign responsible OBS/resource", "Link activity/WBS/resource", "Tracking layout", "Issue history", "Email/notification"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=("tests/test_project_lifecycle_http_routes.py",),
        coverage=INVENTORY_REQUIRED,
        known_gap="A dedicated issue record/repository, duration/history behavior and every issue UI operation were not verified in the current CUBI code scan.",
    ),
    P6CodeReference(
        id="ISSUE-002", area="Project controls / Issues", feature="Issue Navigator across projects and jump to the record",
        p6_ui_entry="Tools > Issue Navigator; row commands open the issue, its activity or its WBS",
        required_semantics="One window lists issues from every project the signed-in session can see, each row carrying the project it came from, and selecting a row opens that record in its own project rather than the project the shell happens to show. The default view is open work only; filters are validated against the stored vocabulary, and a project that cannot be read is reported instead of silently dropped.",
        user_options=("Scope: every visible project or one named project", "State open/all", "Status", "Priority", "Owner", "Issue type", "Free-text search", "Result limit", "Open the issue / activity / WBS from the row"),
        official_sources=(ORACLE_SOURCES["help_toc"], ORACLE_SOURCES["pro_user_guide_portal"]),
        cubi_code_paths=(
            "docs/reference/help/engineering-v26/pages.txt",
            "src/construction_pm/p6_issue_api.py",
            "src/construction_pm/p6_issue_repository.py",
            "src/construction_pm/http/project_lifecycle_routes.py",
            "src/construction_pm/http/wsgi.py",
            "src/construction_pm/privilege_gates.py",
            "apps/web/src/main.ts",
            "apps/web/src/workspace-issue-navigator.ts",
            "apps/web/src/workspace-issues.ts",
            "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
        ),
        regression_tests=(
            "tests/test_p6_issue_navigator_routes.py",
            "tests/test_p6_issue_repository.py",
            "tests/test_privilege_gates_v26.py",
            "apps/web/src/workspace-issue-navigator.test.ts",
            "apps/web/src/workspace-issues.test.ts",
            "apps/web/e2e/issue-navigator-v26.mjs",
        ),
        coverage=MAPPED_NOT_PROVEN,
        acceptance_evidence=(
            "Route tests pin the contract, ordering, open-only default, filters, skip row and limit at the HTTP boundary",
            "Served witness over the running preview runtime repeats the aggregate read outside a test harness",
            "Browser witness drives Tools, the window, the filters and the row jumps on the built bundle",
        ),
        known_gap="Parity with P6's navigator columns, saved filters and the Tracking/Resources/Notify buttons is not proven; across projects the jump opens the destination window and lands on the issue record, but selecting the activity or WBS element named by a foreign row is not implemented.",
    ),
    P6CodeReference(
        id="THRESH-001", area="Project controls / Thresholds", feature="Threshold definitions and threshold-generated issues",
        p6_ui_entry="Project > Thresholds / Threshold Parameter Definitions / Monitor Threshold",
        required_semantics="A threshold includes a specific monitored parameter, comparison rule/value, applicable project/WBS scope, responsible owner and assigned tracking layout. Monitoring must evaluate the selected period/revision deterministically and create/update/remove alerts according to explicit lifecycle rules; never rely on hard-coded UI warning logic.",
        user_options=("Parameter", "Comparison/operator", "Threshold value", "Project/WBS scope", "Responsible OBS", "Tracking layout", "Enable/disable", "Monitor/delete generated issue"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="No verified threshold definition model/evaluator or threshold-to-issue lifecycle path is mapped to CUBI yet.",
    ),
    P6CodeReference(
        id="DOC-001", area="Project controls / Work products and documents", feature="Document library, deliverables, status and activity/WBS association",
        p6_ui_entry="Project > Work Products and Documents / Assign to Activities or WBS",
        required_semantics="A document/work product record holds stable identity, category/status, location/version reference and deliverable flag; associations to activity, WBS and project are separate links. Removing a link must not delete the underlying stored file or record. Access, revision and integrity checks are required for every attachment.",
        user_options=("Create/delete document record", "Category/status", "Work product/deliverable flags", "Location reference", "Assign/remove activity/WBS link", "Open document", "Document revision/access"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="CUBI has general document-control domains, but P6-style Work Products and Documents fields/associations need an explicit parity mapping and round-trip tests.",
    ),
    P6CodeReference(
        id="ORG-001", area="Organization / OBS", feature="OBS hierarchy, WBS responsibility and scope security",
        p6_ui_entry="Enterprise > OBS / WBS Details > Responsible Manager / OBS Security",
        required_semantics="Keep OBS hierarchy and responsible-manager assignment independent of WBS and user profile records. Responsibility and security scope must be enforced in API/domain authorization, not only by hiding UI items. Moving an OBS node must preserve valid assignments and audit scope changes.",
        user_options=("Create/edit/delete OBS node", "Hierarchy/order", "Assign OBS to WBS", "Issue responsibility", "Resource/project security scope"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "src/construction_pm/http/production_composition.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=("tests/test_project_lifecycle_http_routes.py",), coverage=INVENTORY_REQUIRED,
        known_gap="A dedicated OBS domain/repository and the complete P6 OBS-to-user/resource-security matrix are not verified in this reference pass.",
    ),
    P6CodeReference(
        id="PORTFOLIO-001", area="Portfolio / Project selection", feature="Portfolios, included projects and project-window scope",
        p6_ui_entry="Enterprise > Portfolios / Projects window > Current Portfolio",
        required_semantics="Portfolio membership, access and displayed portfolio details are distinct from the EPS hierarchy. Any portfolio-level summary or calculation must explicitly state which projects and revisions are included; it must not silently alter project membership or schedule calculations.",
        user_options=("Create/edit/delete portfolio", "Add/remove projects", "Portfolio membership", "Add/remove users", "Change current portfolio", "Portfolio scope for summaries"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm",),
        cubi_code_paths=("src/construction_pm/http/project_lifecycle_routes.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="Portfolio data model, membership permissions and summary aggregation have not been verified as an end-to-end CUBI feature.",
    ),
    P6CodeReference(
        id="RES-007", area="Resources / Shifts", feature="Resource shifts and shift-aware leveling",
        p6_ui_entry="Enterprise > Resources > Define Resource Shifts / Resource Calendar",
        required_semantics="Shift capacity and shift time windows must be explicit, time-zone-aware, calendar-versioned and associated with a resource/rate. Leveling cannot silently treat multiple shifts as a single default shift or aggregate overlapping shift capacity twice.",
        user_options=("Shift definition", "Working interval", "Resource/shift assignment", "Calendar version", "Shift effective period", "Capacity/unit rate per shift"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["calendars"], ORACLE_SOURCES["leveling_dialog"]),
        cubi_code_paths=("src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/p6_versioned_resource_calendar_resolver.py", "src/construction_pm/scheduling/resource_leveling.py", "docs/architecture/RESOURCE_CALENDAR_VERSION_BINDING_2026-10-21.md"),
        regression_tests=(), coverage=KNOWN_GAP,
        known_gap="The current resource-leveling input contract explicitly lacks full shift-level leveling support; do not model multiple shifts as the generic default calendar.",
    ),
    P6CodeReference(
        id="EVM-003", area="Progress / EVM formulas", feature="EV, PV, AC, CV/SV, CPI/SPI, EAC/ETC/VAC formula definitions",
        p6_ui_entry="Activity/WBS Earned Value fields / earned-value report",
        required_semantics="For a selected status date and selected baseline, preserve the definitions EV (earned budget value), PV (planned budget value), AC (actual cost), CV=EV-AC, SV=EV-PV, CPI=EV/AC and SPI=EV/PV. EAC/ETC must follow the selected WBS ETC technique and performance-factor choice; do not impose one universal EAC formula. VAC=BAC-EAC. Each denominator-zero, missing-baseline, currency and period rule must be explicit and tested.",
        user_options=("Baseline", "Status/Data Date", "WBS EV technique", "ETC method", "Performance factor", "Cost currency", "Financial/reporting period"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["wbs_earned_value"], ORACLE_SOURCES["pro_user_guide_portal"]),
        cubi_code_paths=("src/construction_pm/scheduling/evm_source.py", "src/construction_pm/scheduling/earned_value.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/p6_baseline_activity_repository.py", "src/construction_pm/p6_earned_value_read_model.py", "src/construction_pm/p6_earned_value_read_model_api.py", "src/construction_pm/p6_earned_value_period_series.py", "src/construction_pm/p6_earned_value_period_series_api.py", "src/construction_pm/p6_financial_period_repository.py", "src/construction_pm/p6_activity_period_actual_repository.py", "src/construction_pm/http/project_lifecycle_routes.py", "src/construction_pm/project_schedule_settings_repository.py", "shared/contracts/p6-earned-value-read-model.v1.schema.json", "shared/contracts/p6-earned-value-period-series.v1.schema.json"),
        regression_tests=("tests/scheduling/test_evm_source.py", "tests/scheduling/test_earned_value.py", "tests/test_p6_baseline_activity_repository.py", "tests/test_p6_earned_value_read_model.py", "tests/test_p6_earned_value_http.py", "tests/test_p6_earned_value_period_series.py", "tests/test_p6_earned_value_period_series_postgres.py", "tests/test_evm_persisted_integration.py"),
        coverage=MAPPED_NOT_PROVEN,
        product_context="Native P6 Earned Value settings plus clearly separated CUBI Earned Schedule extensions",
        known_gap="EV/PV/AC/BAC are selected from one immutable baseline-activity snapshot and one explicit status/Data Date, with the persisted read model composing current percent complete and period/expense actual cost without reading live activity rows during measurement. Activity, WBS and project expense costs are attributed to their own rollup or the project total rather than being dropped or spread across activities, and a WBS adjustment must reference a baseline WBS. Activity-level techniques ACTIVITY_PERCENT_COMPLETE, CUSTOM_PERCENT_COMPLETE, ZERO_HUNDRED and FIFTY_FIFTY are implemented; WBS technique inheritance/overrides, weighted milestones, explicit future-period PV buckets, resource-curve PV and assignment-level cost decomposition are implemented and persisted through the read model. Planned Value records its explicit method in every result. The versioned HTTP boundary accepts only the baseline/Data Date/currency/ETC selection and typed WBS settings; planned values, progress and costs always come from persisted facts. Still open: multi-currency conversion (a mixed-currency input fails closed), historical per-period percent-complete persistence, and Version 26 fixture equivalence for the implemented methods.",
    ),

    P6CodeReference(
        id="SCH-014", area="Scheduling / Schedule checks", feature="Check Schedule diagnostics",
        p6_ui_entry="Tools > Check Schedule",
        required_semantics="Run explicit schedule-quality checks against the selected project revision and schedule settings. Each finding identifies the rule, affected activities/relationships and actionable evidence. A diagnostic check does not silently rewrite the schedule and is distinct from a separate Project Checker workflow.",
        user_options=("Check selected project/scope", "Selected check rules where supported", "Severity/report results", "Open affected activities", "Re-run after fixes"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["schedule"], ORACLE_SOURCES["critical"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule.py", "src/construction_pm/scheduling/relationships.py", "src/construction_pm/scheduling/constraints.py", "src/construction_pm/schedule_evaluator.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/test_authoritative_schedule_snapshot_composer.py"),
        coverage=INVENTORY_REQUIRED,
        known_gap="P6 Check Schedule rule catalog, severity mapping and result presentation are not yet enumerated against a CUBI checker implementation.",
    ),
    P6CodeReference(
        id="ADMIN-003", area="Administration / Category dictionaries", feature="Baseline, expense, WBS, document, risk, notebook and units-of-measure categories",
        p6_ui_entry="Admin Categories",
        required_semantics="Treat category dictionaries as their own versioned domain/enum with stable IDs, allowed usages, rename/delete constraints and reference checks. Renaming/deleting must not orphan assigned values or silently change semantic meaning.",
        user_options=("Baseline types", "Expense categories", "WBS categories", "Document categories/statuses", "Risk categories", "Notebook topics", "Units of Measure", "Create/edit/rename/delete/assign"),
        official_sources=("https://docs.oracle.com/cd/G48902_01/client_help/en_US/toc.htm", ORACLE_SOURCES["pro_user_guide_portal"]),
        cubi_code_paths=("src/construction_pm/p6_code_repository.py", "src/construction_pm/p6_cost_account_repository.py", "src/construction_pm/p6_expense_repository.py", "src/construction_pm/p6_baseline_repository.py", "docs/architecture/P6_26_4_PARITY_AND_NO_OMISSION.md"),
        regression_tests=(), coverage=INVENTORY_REQUIRED,
        known_gap="A complete Version 26 admin-category schema and foreign-reference behavior matrix remains required; the shared code repository does not prove every category exists.",
    ),

)



FORMULA_REFERENCE: Final[tuple[P6FormulaReference, ...]] = (
    P6FormulaReference(
        id="FRM-TF-001",
        feature="Total Float — selected calculation option",
        formula_or_algorithm="Start Float = Late Start - Early Start; Finish Float = Late Finish - Early Finish; Smallest Float = min(Start Float, Finish Float). Publish the value selected by Tools > Schedule > Options > General.",
        input_fields=("Early Start", "Late Start", "Early Finish", "Late Finish"),
        controlling_options=("Compute Total Float as: Start Float / Finish Float / Smallest of Start Float and Finish Float", "Hours-per-time-period administrative/calendar policy"),
        units_and_calendar_rules="Convert the date/time difference using the P6-compatible working-time and hours-per-time-period policy. Do not assume that a calendar-day subtraction equals P6 duration hours.",
        edge_cases=("Missing early/late dates", "Different activity calendars", "Negative float", "Time-aware versus date-only calculation", "Hours/day, hours/week and hours/month policy changes"),
        official_sources=(ORACLE_SOURCES["schedule_options"],),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/schedule.py", "src/construction_pm/scheduling/time_schedule.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py"),
    ),
    P6FormulaReference(
        id="FRM-CRIT-001",
        feature="Critical activity classification",
        formula_or_algorithm="Threshold mode: activity is critical when selected Total Float <= configured threshold. Longest Path mode: identify terminal activities with the latest calculated Early Finish and trace all driving relationships back through the network. Multiple Float Paths is a separate path-analysis feature and does not replace the General-tab criticality option.",
        input_fields=("Early/Late dates", "Selected Total Float", "Finish boundary", "Relationships and driving relationships"),
        controlling_options=("Total Float <= threshold", "Longest Path", "Each Project / Opened Projects", "Multiple paths: Total Float / Free Float; endpoint and count"),
        units_and_calendar_rules="The threshold must be converted with the selected P6 time-period rules. Longest Path must respect multi-calendar scheduling and the selected project/open-project boundary.",
        edge_cases=("Open-ended activities", "Non-driving relationships", "Hard/soft constraints", "Multiple open projects", "Multiple calendars"),
        official_sources=(ORACLE_SOURCES["critical"], ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["schedule_options_advanced"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/p6_activity_scheduler_outputs.py", "src/construction_pm/scheduling/multi_project_float.py"),
        regression_tests=("tests/scheduling/test_schedule.py",),
    ),
    P6FormulaReference(
        id="FRM-REL-001",
        feature="Relationship lower bounds in the scheduling passes",
        formula_or_algorithm="FS: Successor Start >= Predecessor Finish + Lag; SS: Successor Start >= Predecessor Start + Lag; FF: Successor Finish >= Predecessor Finish + Lag; SF: Successor Finish >= Predecessor Start + Lag. These are boundary constraints; date/time boundaries and lag are resolved with the configured P6 calendar rules, then evaluated in forward/backward passes.",
        input_fields=("Predecessor Start/Finish", "Successor Start/Finish", "Relationship type", "Signed lag", "Predecessor/successor/project/24-hour lag calendar choice"),
        controlling_options=("FS / SS / FF / SF", "Signed Lag/Lead", "Calendar for scheduling Relationship Lag", "SS lag expiry basis"),
        units_and_calendar_rules="Do not add raw calendar days. Convert lag through the selected lag calendar and duration through the applicable activity/resource calendar; preserve date-only or time-aware precision required by the schedule mode.",
        edge_cases=("Negative lag", "Zero-duration milestones", "Different calendars", "Out-of-sequence status", "Actual Dates mode disabling the SS lag-expiry selector"),
        official_sources=(ORACLE_SOURCES["relationships"], ORACLE_SOURCES["relationship_details"], ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["relationship_lag"]),
        cubi_code_paths=("src/construction_pm/scheduling/relationships.py", "src/construction_pm/scheduling/forward_pass.py", "src/construction_pm/scheduling/time_forward_pass.py", "src/construction_pm/scheduling/calendar_context.py", "src/construction_pm/scheduling/calendar_resolution.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py"),
    ),
    P6FormulaReference(
        id="FRM-DURTYPE-001",
        feature="Activity duration type dependency rules",
        formula_or_algorithm="Fixed Units/Time: hold Units/Time constant and derive quantity/duration according to the edited independent value. Fixed Duration & Units/Time: duration and Units/Time are fixed; total units are derived. Fixed Units: total units are fixed and duration/Units-Time adjust according to the edited value. Fixed Duration & Units: duration and units are fixed; Units/Time is derived. Apply the selected P6 assignment recalculation preference and do not use one generic equation for all change events.",
        input_fields=("Original/remaining duration", "Budgeted/planned units", "Units/Time", "Activity duration type", "Resource/role assignment", "Edit operation"),
        controlling_options=("Fixed Units/Time", "Fixed Duration & Units/Time", "Fixed Units", "Fixed Duration & Units", "Preserve or recalculate Units/Duration/Units-Time"),
        units_and_calendar_rules="Units/Time is a rate whose time-period conversion must be explicit. Working-time duration must use the applicable calendar; resource/role rate types are separate cost settings.",
        edge_cases=("Add/remove resource", "Change duration", "Change total units", "Change Units/Time", "Milestones", "Zero duration", "Multiple resources and roles"),
        official_sources=(ORACLE_SOURCES["duration_types"], ORACLE_SOURCES["assignment_calculations"], ORACLE_SOURCES["unit_entry"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_write_api.py"),
        regression_tests=("tests/test_p6_resource_assignment_repository.py",),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="Change-event-specific P6 recalculation behavior requires reference test vectors for all four duration types and resource/role assignment paths.",
    ),
    P6FormulaReference(
        id="FRM-ACDUR-001",
        feature="At Complete Duration",
        formula_or_algorithm="At Complete Duration = Actual Duration + Remaining Duration.",
        input_fields=("Actual Duration", "Remaining Duration"),
        controlling_options=("Progress state", "Duration percent complete type", "Data Date"),
        units_and_calendar_rules="Both durations must share the same normalized unit and calendar interpretation before summing.",
        edge_cases=("Not-started activity", "In-progress activity", "Completed activity", "Milestone/zero duration", "Missing/invalid actuals"),
        official_sources=(ORACLE_SOURCES["activity_status"], ORACLE_SOURCES["progress"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/scheduling/remaining_work.py"),
        regression_tests=("tests/scheduling/test_schedule.py",),
    ),
    P6FormulaReference(
        id="FRM-PC-001",
        feature="Duration Percent Complete",
        formula_or_algorithm="Duration % Complete = 100 * (Original/Planned Duration - Remaining Duration) / Original/Planned Duration when Original/Planned Duration is non-zero. The zero-denominator behavior must follow a separately verified P6 rule rather than an assumed default.",
        input_fields=("Original/Planned Duration", "Remaining Duration", "Percent Complete Type"),
        controlling_options=("Duration percent complete", "Schedule Data Date", "Progress update method"),
        units_and_calendar_rules="Normalize duration units before arithmetic. Do not compute date subtraction in the UI or mix elapsed hours with working-day durations.",
        edge_cases=("Original duration zero", "Negative remaining duration", "Duration beyond original", "Completed activity", "Milestone"),
        official_sources=(ORACLE_SOURCES["activity_general"], ORACLE_SOURCES["activity_status"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/scheduling/progress_state.py"),
        regression_tests=("tests/scheduling/test_schedule.py",),
        status="FORMULA_DOCUMENTED_EDGE_RULE_REQUIRED",
        known_gap="The zero-original-duration result and boundary clamping must be verified against P6 Version 26 behavior before copying as production logic.",
    ),
    P6FormulaReference(
        id="FRM-PC-002",
        feature="Units Percent Complete",
        formula_or_algorithm="Units % Complete = 100 * Actual Labor and Nonlabor Units / (Actual Labor and Nonlabor Units + Remaining Labor and Nonlabor Units), subject to the applicable P6 unit/assignment rules.",
        input_fields=("Actual labor units", "Actual nonlabor units", "Remaining labor units", "Remaining nonlabor units"),
        controlling_options=("Percent Complete Type = Units", "Resource/role assignments", "Assignment units and conversions"),
        units_and_calendar_rules="Normalize compatible unit-of-measure quantities before summation. Material units cannot be added to hours without an explicit unit conversion.",
        edge_cases=("Zero total units", "Mixed unit types", "No resource assignments", "Negative/invalid remaining units", "Multiple resource rates"),
        official_sources=(ORACLE_SOURCES["activity_general"], ORACLE_SOURCES["activity_status"], ORACLE_SOURCES["resources"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/p6_resource_assignment_repository.py"),
        regression_tests=("tests/test_p6_resource_assignment_repository.py",),
        status="FORMULA_DOCUMENTED_EDGE_RULE_REQUIRED",
        known_gap="Exact handling of zero total units and eligible assignment units must be verified with P6 Version 26 fixtures.",
    ),
    P6FormulaReference(
        id="FRM-RESOURCE-DUR-001",
        feature="Resource Dependent activity duration from driving resources",
        formula_or_algorithm="For each driving assignment, estimate remaining duration from quantity/work remaining divided by the driving assignment's Units/Time on its applicable resource calendar. When multiple driving resources exist, the resource taking the longest to complete governs activity duration; then place nondriving assignments under their own calendar/date rules.",
        input_fields=("Remaining work/units", "Assignment Units/Time", "Driving flag", "Resource calendar/version", "Effective rate/period conversion"),
        controlling_options=("Activity Type = Resource Dependent", "Drive Activity Dates by Default", "Per-assignment driving override", "Assignment units/time period"),
        units_and_calendar_rules="Calendar-aware inverse-rate calculation is required; never use resource Max Units/Time as a substitute for assignment Units/Time.",
        edge_cases=("Missing driving flag", "No driving assignments", "Multiple driving resources", "Different resource calendars", "Rate changes/effective dates", "Actual/remaining work", "Nondriving placement"),
        official_sources=(ORACLE_SOURCES["driving"], ORACLE_SOURCES["nondriving"], ORACLE_SOURCES["resources"]),
        cubi_code_paths=("src/construction_pm/authoritative_schedule_input_composer.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/scheduling/resource_dependent.py", "src/construction_pm/scheduling/resource_dependent_placement.py", "src/construction_pm/p6_persisted_resource_leveling_resolver.py", "src/construction_pm/p6_resource_leveling_read_adapter.py", "src/construction_pm/schedule_evaluator.py"),
        regression_tests=("tests/test_authoritative_schedule_snapshot_composer.py", "tests/test_p6_resource_assignment_repository.py", "tests/scheduling/test_resource_dependent.py", "tests/scheduling/test_resource_dependent_assignment_windows.py", "tests/scheduling/test_resource_dependent_placement.py", "tests/test_persisted_resource_leveling_resolver.py", "tests/test_schedule_evaluator.py"),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="Implemented for date-based not-started and in-progress activities with daily driving rates and integral working-day durations. Not-started duration = Planned Units / daily rate, and a persisted Remaining Duration must equal that derived duration. In-progress assignments must reconcile Actual Units + Remaining Units to Planned Units; total duration uses Planned Units, remaining duration uses Remaining Units, and the longest remaining driver selects the activity calendar. Driving assignments may use different versioned calendars and units; equal-duration or equal-remaining calendar ties fail closed. Completed activities, non-daily or fractional durations, Level of Effort, and the data-date/remaining-start progress-anchor parity remain unsupported or unqualified. No full Version 26 parity claim is made.",
    ),
    P6FormulaReference(
        id="FRM-CAP-001",
        feature="Resource capacity normalization from rate and available work hours",
        formula_or_algorithm="For absolute rate basis: Capacity = Max Units/Time * Available Work Hours / Hours per rate period. For percent capacity where supported: Capacity = Percent/100 * Full-Time Units per rate period * Available Work Hours / Hours per rate period.",
        input_fields=("Max Units/Time", "Available work hours", "Hours per rate period", "Capacity basis", "Full-time capacity base", "Unit of measure"),
        controlling_options=("Resource rate time period", "Calendar/global conversion source", "Resource calendar", "Absolute/percentage capacity basis"),
        units_and_calendar_rules="The conversion period and work-hours factor must be explicitly versioned with the resource/calendar snapshot; no assumed 8-hour day. Output remains in the same unit of measure as capacity input.",
        edge_cases=("Zero availability", "Percent basis without full-time base", "Mismatched units", "Rate effective-date transition", "Shift-specific capacity", "Nonworking calendar exceptions"),
        official_sources=(ORACLE_SOURCES["calendars"], ORACLE_SOURCES["resources"], ORACLE_SOURCES["resource_planning"]),
        cubi_code_paths=("src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/p6_versioned_resource_calendar_resolver.py", "src/construction_pm/scheduling/resource_leveling.py"),
        regression_tests=("tests/test_authoritative_schedule_snapshot_composer.py",),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
    ),
    P6FormulaReference(
        id="FRM-EVM-001",
        feature="Earned Value cost and schedule variances / performance indices",
        formula_or_algorithm="CV = EV - AC; SV = EV - PV; CPI = EV / AC; SPI = EV / PV. EV, PV and AC must be drawn from the selected baseline, status date, WBS Earned Value technique and applicable activity/resource values.",
        input_fields=("Earned Value EV", "Planned Value PV", "Actual Cost AC", "Baseline", "Data Date", "WBS Earned Value technique"),
        controlling_options=("Selected baseline", "WBS performance percent-complete technique", "Status/Data Date", "Currency and reporting period"),
        units_and_calendar_rules="Money values must be converted/compared in a consistent project currency and financial period. SPI is a ratio of value measures; it is not automatically identical to an Earned Schedule time index.",
        edge_cases=("AC=0", "PV=0", "No baseline", "WBS override", "Different currencies", "Unclosed financial period"),
        official_sources=(ORACLE_SOURCES["wbs_earned_value"], ORACLE_SOURCES["progress"]),
        cubi_code_paths=("src/construction_pm/scheduling/earned_value.py", "src/construction_pm/scheduling/earned_schedule.py", "src/construction_pm/scheduling/progress_state.py", "src/construction_pm/project_schedule_settings_repository.py"),
        regression_tests=("tests/scheduling/test_earned_value.py", "tests/resources/test_evm_bridge.py"),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="The shared formula core computes CV/SV and CPI/SPI with explicit null policy (AC=0 leaves CPI undefined, PV=0 leaves SPI undefined) and deterministic Decimal arithmetic; tests cover the identities, zero denominators, non-finite inputs and the resource EVM bridge. Sourcing EV/PV/AC from a selected baseline, Data Date and WBS technique, currency conversion and rollup parity remain unproven.",
    ),
    P6FormulaReference(
        id="FRM-EVM-002",
        feature="ETC, EAC and VAC under selected WBS technique",
        formula_or_algorithm="VAC = BAC - EAC. If the selected ETC technique is performance-factor based: ETC = PF * (BAC - EV); EAC = AC + ETC. The selected WBS ETC method determines whether PF=1, PF=1/CPI, PF=1/(CPI*SPI) or a user-entered PF is used; a single universal EAC formula is not valid for all P6 settings.",
        input_fields=("BAC", "EV", "AC", "CPI", "SPI", "Remaining activity cost", "PF", "WBS EV technique"),
        controlling_options=("ETC = Remaining Activity Cost", "PF=1", "PF=1/CPI", "PF=1/(CPI*SPI)", "User-defined PF", "WBS-specific override"),
        units_and_calendar_rules="BAC, EV, AC, ETC and EAC must be comparable cost values in the same currency and reporting context.",
        edge_cases=("CPI=0", "SPI=0", "Missing BAC/EV/AC", "WBS-specific method override", "Resource curve/manual future bucket methods"),
        official_sources=(ORACLE_SOURCES["wbs_earned_value"],),
        cubi_code_paths=("src/construction_pm/scheduling/earned_value.py", "src/construction_pm/scheduling/earned_schedule.py", "src/construction_pm/scheduling/progress_state.py"),
        regression_tests=("tests/scheduling/test_earned_value.py", "tests/resources/test_evm_bridge.py"),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="The shared core implements Remaining Cost, PF=1, PF=1/CPI, PF=1/(CPI*SPI) and a user-defined PF separately, with fail-closed missing-input, zero-index, non-positive-PF and EV>BAC rules. WBS-specific method selection, manual future-period buckets/resource curves and Version 26 acceptance fixtures remain unproven.",
    ),
    P6FormulaReference(
        id="FRM-DATA-DATE-001",
        feature="Data Date as the start boundary of the next work period",
        formula_or_algorithm="Treat Data Date as the start of the current scheduling workperiod. Reconcile progress through the end of the preceding period, record actual dates/quantities and remaining work, then advance Data Date and reschedule. Work performed on the Data Date itself belongs to the work period beginning at that date and is not counted as pre-Data-Date progress by default.",
        input_fields=("Current Data Date", "New Data Date", "Actual Start/Finish", "Actual quantities/costs", "Remaining duration/units", "Calculation time zone"),
        controlling_options=("Data Date", "Apply selected Data Date to open projects or use each project's own date", "Retained Logic / Progress Override / Actual Dates"),
        units_and_calendar_rules="Treat the date as a configured workperiod boundary; do not derive progress from wall-clock elapsed time without project/resource calendar and actual-value evidence.",
        edge_cases=("Data Date on nonworkday", "Update through prior period close", "Actual on/after Data Date", "Time-aware schedules", "Different project Data Dates", "Data Date and forecast-start option"),
        official_sources=(ORACLE_SOURCES["data_date"], ORACLE_SOURCES["schedule_dialog"], ORACLE_SOURCES["schedule_options"]),
        cubi_code_paths=("src/construction_pm/scheduling/progress_state.py", "src/construction_pm/scheduling/remaining_work.py", "src/construction_pm/scheduling/authoritative_schedule.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/test_authoritative_schedule_snapshot_composer.py"),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
    ),
    P6FormulaReference(
        id="FRM-CPM-PASS-001",
        feature="CPM early/late date passes",
        formula_or_algorithm="Forward pass: derive each Early Start from the project boundary, applicable start constraints and all predecessor relationship lower bounds; derive Early Finish by advancing the activity's duration on its applicable scheduling calendar. Backward pass: derive each Late Finish from the project finish boundary, applicable finish constraints and successor relationship upper bounds; derive Late Start by subtracting duration on the correct calendar. Then compute selected float from early/late values. A date-only shortcut is not a valid replacement for calendar-aware/time-aware passes.",
        input_fields=("Activity duration/type", "Relationships and lag", "Activity/resource calendars", "Constraints", "Data Date/progress policy", "Project/opened-project finish boundary"),
        controlling_options=("Schedule mode", "Retained Logic / Progress Override / Actual Dates", "Total Float method", "Critical activity method", "Relationship lag calendar", "Open-ended activity and expected-finish options"),
        units_and_calendar_rules="All date boundaries and durations must be resolved through shared calendar logic; record both calendar reference/version and date/time precision in the snapshot.",
        edge_cases=("Multiple predecessors/successors", "Negative lag", "Mandatory and soft constraints", "Different calendars", "Open ends", "Out-of-sequence progress", "Zero-duration milestones", "Time-aware schedules"),
        official_sources=(ORACLE_SOURCES["schedule"], ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["constraints"], ORACLE_SOURCES["calendars"]),
        cubi_code_paths=("src/construction_pm/scheduling/forward_pass.py", "src/construction_pm/scheduling/time_forward_pass.py", "src/construction_pm/scheduling/schedule.py", "src/construction_pm/scheduling/time_schedule.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_time_schedule.py"),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="Exact P6 reference scenario coverage for every option interaction is still required; this contract is not an assertion that all interactions already pass.",
    ),
    P6FormulaReference(
        id="FRM-MFP-001",
        feature="Multiple critical float paths",
        formula_or_algorithm="When enabled, identify a configured number of paths to the selected endpoint. Record path rank and within-path activity order. Total Float mode uses relationship float-path selection; Free Float mode selects the path by longest-path semantics. The result ranks/analyses paths; it does not replace the General-tab critical-activity method.",
        input_fields=("Calculated early/late dates", "Relationship graph", "Selected endpoint", "Number of paths", "Float values"),
        controlling_options=("Calculate multiple float paths", "Number of paths", "Total Float / Free Float", "Endpoint activity"),
        units_and_calendar_rules="Consume the completed calendar-aware schedule and its driving-relationship facts; never compute paths from displayed Gantt coordinates.",
        edge_cases=("No endpoint selected", "Multiple terminal activities", "Tied paths", "Open ends", "Multi-project boundary", "Activities critical but outside selected paths"),
        official_sources=(ORACLE_SOURCES["multiple_float_paths"], ORACLE_SOURCES["schedule_options_advanced"], ORACLE_SOURCES["critical"]),
        cubi_code_paths=("src/construction_pm/scheduling/schedule_options.py", "src/construction_pm/scheduling/p6_activity_scheduler_outputs.py", "src/construction_pm/scheduling/multi_project_float.py"),
        regression_tests=("tests/scheduling/test_schedule.py",),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="Version 26 Total Float versus Free Float selection behavior needs targeted end-to-end oracle fixtures and stable path-order tests.",
    ),
    P6FormulaReference(
        id="FRM-LEVEL-001",
        feature="Resource leveling decision loop",
        formula_or_algorithm="For every resource/time period, compare time-phased demand with effective available capacity. For an overallocated period, rank competing assignments using the selected priority fields/order, then apply delay/placement decisions subject to activity relationships, selected float limits, maximum over-allocation and preserve-Early/Late settings. Recalculate dates and demand after each accepted change; publish a result/log that explains unresolved overallocations.",
        input_fields=("Time-phased resource demand", "Effective capacity", "Activity network and float", "Leveling priorities", "Selected resource scope"),
        controlling_options=("Level all/selected resources", "Level within activity Total Float", "Minimum float to preserve", "Max percent to over-allocate", "Preserve early/late dates", "Priority fields/order", "Cross-project priority threshold", "Recalculate assignment costs"),
        units_and_calendar_rules="Demand and capacity use the same resource unit/time-period basis and versioned resource calendar/rate inputs. Never level against a guessed capacity or silently collapse shift calendars.",
        edge_cases=("Unresolvable overload", "Priority ties", "Cross-project assignments", "Resource Dependent activities", "WBS Summary assignments", "Resource shifts", "No float", "Max over-allocation threshold reached"),
        official_sources=(ORACLE_SOURCES["leveling_dialog"], ORACLE_SOURCES["schedule"], ORACLE_SOURCES["resource_planning"]),
        cubi_code_paths=("src/construction_pm/p6_persisted_resource_leveling_resolver.py", "src/construction_pm/backend_p0/authoritative_schedule_query.py", "src/construction_pm/http/production_composition.py", "src/construction_pm/authoritative_schedule_input_composer.py", "src/construction_pm/p6_resource_leveling_read_adapter.py", "src/construction_pm/p6_versioned_resource_calendar_resolver.py", "src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/scheduling/leveling_boundary.py", "src/construction_pm/scheduling/resource_leveling.py", "src/construction_pm/scheduling/leveling_scheduler.py", "src/construction_pm/schedule_evaluator.py"),
        regression_tests=("tests/test_persisted_resource_leveling_resolver.py", "tests/test_authoritative_schedule_snapshot_composer.py", "tests/test_authoritative_schedule_query.py", "tests/test_p6_versioned_resource_calendar_resolver.py", "tests/scheduling/test_public_forward_backward_leveling.py", "tests/scheduling/test_authoritative_schedule_batch.py"),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="Persisted date-based resource leveling is wired through the authoritative production query and exact calendar versions, but Version 26 leveling heuristic/order and output parity still require independent reference fixtures for demand/capacity units, PriorityList/ResourceList ordering and interactions, calendar-hour conversion, shift capacity, movement horizon, multi-project selection, cost recalculation and unresolved-overload logging. Current passing CI proves the CUBI path and its regressions, not complete external-product equivalence.",
    ),
    P6FormulaReference(
        id="FRM-ACT-TYPES-001",
        feature="Activity type-specific scheduling behavior",
        formula_or_algorithm="Do not run every activity type through the task-duration algorithm: milestones represent zero-duration events; Task Dependent timing follows the activity calendar; Resource Dependent timing follows assigned driving resource calendars; Level of Effort and WBS Summary derive timing from their supported relationship/child-activity semantics. Exact type-specific constraints and invalid operations must be enforced at the domain boundary.",
        input_fields=("Activity Type", "Activity/resource calendar", "Relationships", "Child WBS activities", "Driving resource assignments"),
        controlling_options=("Task Dependent", "Resource Dependent", "Level of Effort", "Start Milestone", "Finish Milestone", "WBS Summary"),
        units_and_calendar_rules="Milestone date conventions, resource calendars and start/finish boundaries must be handled by the shared scheduler; never assign fictitious working duration to a milestone.",
        edge_cases=("Milestone duration edit", "WBS Summary with child activities", "Level of Effort start/finish relationships", "Resource Dependent with missing driving flag", "Mixed calendars"),
        official_sources=(ORACLE_SOURCES["activity_general"], ORACLE_SOURCES["driving"], ORACLE_SOURCES["nondriving"], ORACLE_SOURCES["schedule"]),
        cubi_code_paths=("src/construction_pm/scheduling/activity.py", "src/construction_pm/scheduling/schedule.py", "src/construction_pm/authoritative_schedule_input_composer.py"),
        regression_tests=("tests/scheduling/test_schedule.py", "tests/scheduling/test_activity_type_scheduling.py", "tests/test_authoritative_schedule_snapshot_composer.py", "tests/test_scheduling_activity_semantics.py"),
        status="FORMULA_DOCUMENTED_PARITY_NOT_PROVEN",
        known_gap="Start and Finish Milestones enforce zero duration, original duration and remaining duration at the Activity boundary. Since Release 24.12 any relationship type may attach to a milestone, so Start and Finish milestones accept FS, SS, FF and SF on either side and the successor is placed by the declared relationship end. Level of Effort start and finish are derived from the documented earliest-start/latest-finish span of activities linked to its start and finish ends; LOE never drives a successor, rejects constraints and is excluded from leveling. WBS Summary dates aggregate the earliest start and latest finish of activities in its own and subordinate snapshot-bound WBS elements, its Activity % Complete and Status aggregate the same members, and its relationships and constraints are ignored for scheduling and leveling. Independent Version 26 fixtures are still required to prove numeric parity; the help does not define LOE or WBS Summary late dates/float.",
    ),
    P6FormulaReference(
        id="FRM-COST-001",
        feature="Resource/role assignment costs with multiple rates",
        formula_or_algorithm="For each cost component and period: calculate cost from the applicable quantity (budgeted/planned, actual, or remaining) × the rate selected by rate type/source and effective date; then aggregate periods/components in the selected currency. Resource/role, labor/nonlabor/material, expense and cost-account values remain distinct until the documented rollup stage.",
        input_fields=("Budgeted/planned units", "Actual units", "Remaining units", "Rate type/source", "Price per unit", "Effective date", "Currency", "Cost component"),
        controlling_options=("Rate type", "Rate source", "Multiple effective-dated rates", "Recalculate assignment costs after scheduling/leveling", "Currency/precision", "Resource curve/future-period buckets"),
        units_and_calendar_rules="The quantity and rate units must be compatible; effective dates and bucket time periods must be honored. Do not apply one current price to all historical/future periods unless selected source semantics require it.",
        edge_cases=("Rate change in the middle of an assignment", "Zero units", "Material units", "Role/resource substitution", "Currency conversion", "Expense accrual timing", "Future-period manual values"),
        official_sources=(ORACLE_SOURCES["resources"], ORACLE_SOURCES["schedule_options"], ORACLE_SOURCES["assignment_calculations"]),
        cubi_code_paths=("src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_capacity_contract.py", "src/construction_pm/p6_cost_account_repository.py", "src/construction_pm/p6_expense_repository.py"),
        regression_tests=("tests/test_p6_resource_assignment_repository.py",),
        status="FORMULA_DOCUMENTED_EDGE_RULE_REQUIRED",
        known_gap="Rate-source precedence, component rollups, currency precision and multi-rate acceptance vectors still require full Version 26 field/formula mapping.",
    ),
    P6FormulaReference(
        id="FRM-EVM-003",
        feature="Earned Value when resource curves or future-period buckets are selected",
        formula_or_algorithm="For eligible activities assigned a resource curve, the Version 26 WBS Earned Value option specifies EV = Units Percent Complete × Budget at Completion (BAC), overriding the ordinary Activity Percent Complete technique. The WBS option also covers manually entered future-period bucket values; curve-assigned activity behavior and manually entered bucket behavior must be verified separately rather than assumed identical.",
        input_fields=("WBS Earned Value technique", "BAC", "Units Percent Complete", "Assigned resource curve", "Manual future-period bucket values"),
        controlling_options=("Use resource curves/future-period buckets", "Activity Percent Complete", "WBS milestone percent complete", "0/100", "50/50", "Custom percent complete"),
        units_and_calendar_rules="Units Percent Complete uses eligible assignment quantities and the time-phased bucket/calendar basis. BAC and EV must refer to the selected baseline and cost structure.",
        edge_cases=("Curve assigned to one of multiple resource assignments", "Manual future-period values", "No curve/bucket data", "WBS milestone technique", "Zero BAC", "Missing baseline"),
        official_sources=(ORACLE_SOURCES["wbs_earned_value"], ORACLE_SOURCES["resource_planning"]),
        cubi_code_paths=("src/construction_pm/scheduling/earned_schedule.py", "src/construction_pm/p6_resource_assignment_repository.py", "src/construction_pm/p6_resource_spread_repository.py", "src/construction_pm/project_schedule_settings_repository.py"),
        regression_tests=(),
        status="FORMULA_DOCUMENTED_EDGE_RULE_REQUIRED",
        known_gap="Curve-only and manually-entered-bucket scenarios must be tested separately against Version 26; this formula is documented, not claimed implemented.",
    ),

)


def validate_formula_registry(items: Iterable[P6FormulaReference] = FORMULA_REFERENCE) -> tuple[str, ...]:
    """Validate formula catalog structure; does not prove calculation parity."""
    errors: list[str] = []
    seen: set[str] = set()
    allowed_statuses = {"FORMULA_DOCUMENTED_PARITY_NOT_PROVEN", "FORMULA_DOCUMENTED_EDGE_RULE_REQUIRED", KNOWN_GAP}
    for item in items:
        if item.id in seen:
            errors.append(f"DUPLICATE_FORMULA_ID:{item.id}")
        seen.add(item.id)
        if not item.official_sources:
            errors.append(f"MISSING_FORMULA_SOURCE:{item.id}")
        if not item.cubi_code_paths:
            errors.append(f"MISSING_FORMULA_CODE_MAPPING:{item.id}")
        if item.status not in allowed_statuses:
            errors.append(f"INVALID_FORMULA_STATUS:{item.id}:{item.status}")
        if item.status == KNOWN_GAP and not item.known_gap:
            errors.append(f"MISSING_FORMULA_GAP_EXPLANATION:{item.id}")
    return tuple(errors)


def get_formula_reference(formula_id: str) -> P6FormulaReference:
    """Look up a formula/algorithm contract by stable ID."""
    for item in FORMULA_REFERENCE:
        if item.id == formula_id:
            return item
    raise KeyError(formula_id)


def validate_registry(items: Iterable[P6CodeReference] = P6_CODE_REFERENCE) -> tuple[str, ...]:
    """Return catalog defects without filesystem, network, or project-data access."""
    errors: list[str] = []
    seen: set[str] = set()
    allowed = {MAPPED_NOT_PROVEN, KNOWN_GAP, INVENTORY_REQUIRED}
    for item in items:
        if item.id in seen:
            errors.append(f"DUPLICATE_ID:{item.id}")
        seen.add(item.id)
        if item.coverage not in allowed:
            errors.append(f"INVALID_COVERAGE:{item.id}:{item.coverage}")
        if not item.official_sources:
            errors.append(f"MISSING_OFFICIAL_SOURCE:{item.id}")
        if not item.cubi_code_paths:
            errors.append(f"MISSING_CODE_MAPPING:{item.id}")
        if item.coverage == KNOWN_GAP and not item.known_gap:
            errors.append(f"MISSING_GAP_EXPLANATION:{item.id}")
    return tuple(errors)


def get_reference(reference_id: str) -> P6CodeReference:
    """Look up a requirement by stable registry ID."""
    for item in P6_CODE_REFERENCE:
        if item.id == reference_id:
            return item
    raise KeyError(reference_id)


def references_for_area(area: str) -> tuple[P6CodeReference, ...]:
    """Return all requirements whose area label matches exactly."""
    return tuple(item for item in P6_CODE_REFERENCE if item.area == area)


def coverage_summary() -> dict[str, int]:
    """Summarize evidence labels; these are not project completion percentages."""
    result = {MAPPED_NOT_PROVEN: 0, KNOWN_GAP: 0, INVENTORY_REQUIRED: 0}
    for item in P6_CODE_REFERENCE:
        result[item.coverage] += 1
    result["TOTAL_REGISTERED"] = len(P6_CODE_REFERENCE)
    return result



# Documentation audit manifest. This deliberately distinguishes an indexed page from a
# page reviewed in detail and a behavior proven by tests; these are three separate gates.
DOC_CORE_RULES_EXTRACTED: Final[str] = "CORE_RULES_EXTRACTED_NOT_FULL_PARITY_PROVEN"
DOC_INDEXED_NOT_LINE_REVIEWED: Final[str] = "INDEXED_NOT_LINE_REVIEWED"
DOC_TOPIC_MAP_PARTIAL: Final[str] = "TOPIC_MAP_PARTIAL"
DOC_PRODUCT_SCOPE_PENDING: Final[str] = "PRODUCT_SCOPE_AND_DETAIL_REVIEW_PENDING"


@dataclass(frozen=True, slots=True)
class P6DocumentationAudit:
    """One official document/page family and its explicit review state."""

    id: str
    title: str
    product_scope: str
    official_url: str
    review_status: str
    reviewed_scope: str
    linked_requirement_ids: tuple[str, ...] = ()
    remaining_work: str = ""


P6_DOCUMENTATION_AUDIT: Final[tuple[P6DocumentationAudit, ...]] = (
    P6DocumentationAudit(
        id="DOC-PRO-TOC-V26",
        title="P6 Professional Help Version 26 — full topic tree",
        product_scope="P6 Professional desktop Help",
        official_url=ORACLE_SOURCES["help_toc"],
        review_status=DOC_TOPIC_MAP_PARTIAL,
        reviewed_scope="Topic tree scanned to establish feature families; leaf pages are not all reviewed line by line yet.",
        linked_requirement_ids=("SCH-001", "SCH-008", "ACT-001", "CAL-001", "RES-001", "DATA-002"),
        remaining_work="Enumerate every menu, submenu, dialog, tab, option, field and linked help topic from the entire TOC; assign a stable requirement ID and exact page URL to each.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-USER-GUIDE-V26",
        title="P6 Professional User Guide Version 26",
        product_scope="P6 Professional desktop workflows and UI behavior",
        official_url=ORACLE_SOURCES["pro_user_guide_portal"],
        review_status=DOC_INDEXED_NOT_LINE_REVIEWED,
        reviewed_scope="Official current guide entry point identified; chapter-by-chapter and figure/table-level behavior review remains open.",
        remaining_work="Review every chapter and each linked detailed topic, including project/WBS setup, activities, layouts, tracking, import/export and multi-project workflows.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-SCHEDULING-V26",
        title="Scheduling Projects and Schedule Options",
        product_scope="P6 Professional scheduling calculation and settings",
        official_url=ORACLE_SOURCES["schedule"],
        review_status=DOC_CORE_RULES_EXTRACTED,
        reviewed_scope="Core CPM flow, Data Date, criticality modes, multiple float paths, constraints, progressed activities and scheduling entry points summarized into the register.",
        linked_requirement_ids=("SCH-001", "SCH-002", "SCH-003", "SCH-004", "SCH-005", "SCH-006", "SCH-007", "SCH-008", "SCH-009", "SCH-010", "SCH-011", "SCH-012", "SCH-013", "SCH-014"),
        remaining_work="Extract every General and Advanced tab option including enabled/disabled conditions, default values, interactions, precision/calendar rules and test vectors; prove behavior against P6 reference fixtures.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-ACTIVITY-V26",
        title="Activity Details, Activity Types, Duration Types and Status",
        product_scope="P6 Professional activity editor and activity scheduling semantics",
        official_url=ORACLE_SOURCES["activity_general"],
        review_status=DOC_CORE_RULES_EXTRACTED,
        reviewed_scope="Activity type/calendar differences and core duration/percent-complete concepts entered in the code reference.",
        linked_requirement_ids=("ACT-001", "ACT-002", "ACT-003", "ACT-004", "ACT-005"),
        remaining_work="Enumerate every activity field across every tab, status-specific editability, duration type recomputation triggers, remaining units/duration and zero-denominator rules.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-RELATIONSHIPS-V26",
        title="Relationships, Lag and Relationship Lag Calendar",
        product_scope="P6 Professional activity dependencies and scheduling",
        official_url=ORACLE_SOURCES["relationship_details"],
        review_status=DOC_CORE_RULES_EXTRACTED,
        reviewed_scope="FS/SS/FF/SF, signed lag and calendar choice are in the rule register.",
        linked_requirement_ids=("SCH-008", "SCH-012"),
        remaining_work="Audit each relationship field, predecessor/successor UI operation, external relationship behavior, circular logic rejection and all calendar/actual-progress edge cases.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-CALENDAR-V26",
        title="Calendars, Work Time, Exceptions and Conversion Factors",
        product_scope="P6 Professional global/project/resource calendar pools",
        official_url=ORACLE_SOURCES["calendars"],
        review_status=DOC_CORE_RULES_EXTRACTED,
        reviewed_scope="Calendar pools, assignment differences, exceptions and default work-time conversion recorded at a high level.",
        linked_requirement_ids=("CAL-001", "CAL-002", "CAL-003"),
        remaining_work="Line-review calendar editing dialogs, inheritance/linked calendars, holidays, work intervals, default hours per period, DST/time-zone assumptions and date round-trips.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-CONSTRAINTS-V26",
        title="Activity Constraints",
        product_scope="P6 Professional forward/backward calculation rules",
        official_url=ORACLE_SOURCES["constraints"],
        review_status=DOC_CORE_RULES_EXTRACTED,
        reviewed_scope="Hard versus soft constraints and the named constraint families are inventoried.",
        linked_requirement_ids=("SCH-009",),
        remaining_work="Verify exact boundary handling, secondary constraints, ALAP context, conflicting constraints, negative float and each constraint/calendar combination.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-RESOURCE-DRIVING-V26",
        title="Driving and Nondriving Resource Assignments",
        product_scope="P6 Professional Resource Dependent activities and assignment placement",
        official_url=ORACLE_SOURCES["driving"],
        review_status=DOC_CORE_RULES_EXTRACTED,
        reviewed_scope="Driving resources determine duration from quantity/rate; multiple drivers and nondriving assignments are identified as separate algorithms.",
        linked_requirement_ids=("RES-001", "RES-002", "RES-003", "RES-004", "RES-005", "RES-006"),
        remaining_work="Multiple-driving-resource and calendar-specific duration fixtures are implemented and passing, including fail-closed calendar ties. In-progress derivation from reconciled Actual/Remaining Units, remaining-duration selection, remaining-demand placement and stale-remaining-row rejection are implemented and passing. Complete the unit/time conversion, completed-activity, nondriving progress placement, out-of-sequence, backward-pass and Data Date/remaining-start anchor reviews. No full Version 26 parity claim is made while those reviews remain open.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-PROGRESS-EVM-V26",
        title="Update Progress, Earned Value, Resource Curves and Future Period Buckets",
        product_scope="P6 Professional progress update and native earned-value options",
        official_url=ORACLE_SOURCES["progress"],
        review_status=DOC_TOPIC_MAP_PARTIAL,
        reviewed_scope="Core Data Date/progress and selected WBS Earned Value options are summarized; this is not yet a line-by-line formula catalog.",
        linked_requirement_ids=("PROG-001", "EVM-001", "EVM-002", "RES-006"),
        remaining_work="For every EV method and ETC/performance-factor selector, record baseline basis, numerator/denominator, period, currency/unit, defaults, overrides, null/zero handling and a numeric reference fixture.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-BASELINE-V26",
        title="Maintain, Assign, Update and Compare Baselines",
        product_scope="P6 Professional baseline and variance workflows",
        official_url=ORACLE_SOURCES["create_baseline"],
        review_status=DOC_TOPIC_MAP_PARTIAL,
        reviewed_scope="Baseline creation/assignment/update scope has requirement entries; every field and calculation has not been enumerated.",
        linked_requirement_ids=("BAS-001", "BAS-002"),
        remaining_work="Trace primary/secondary/tertiary baseline roles, assignment scope, selective update, variance formulas and baseline selection per project/user.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-RESOURCE-CALCULATIONS-V26",
        title="Resource/Roles Units, Rates and Cost Calculations",
        product_scope="P6 Professional resource assignment and cost calculation",
        official_url=ORACLE_SOURCES["resources"],
        review_status=DOC_TOPIC_MAP_PARTIAL,
        reviewed_scope="Assignment Units/Time is explicitly distinguished from resource Max Units/Time; multi-rate cost and resource curves remain incomplete.",
        linked_requirement_ids=("RES-003", "RES-004", "CST-001", "CST-002", "ROLE-001"),
        remaining_work="Audit all resource/role fields, price/unit type precedence, effective dates, assignment calculation preferences, resource curve shapes and cost roll-up precision.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-REPORTING-ADMIN-V26",
        title="Reporting Guide, Administration Guide and Admin Categories",
        product_scope="P6 Professional reports and configuration dictionaries",
        official_url=ORACLE_SOURCES["pro_all_guides"],
        review_status=DOC_INDEXED_NOT_LINE_REVIEWED,
        reviewed_scope="Official all-guides landing page identified; individual guides and details have not all been read line by line.",
        remaining_work="Open each applicable guide and all its chapters; enumerate Reports, Admin Preferences, calendars/time periods, currencies, categories, UDFs, security, project publishing and summary services.",
    ),
    P6DocumentationAudit(
        id="DOC-PRO-VISUALIZER-V26",
        title="P6 Visualizer Help",
        product_scope="Standalone charts, Gantt and Timescaled Logic Diagrams",
        official_url=ORACLE_SOURCES["pro_all_guides"],
        review_status=DOC_INDEXED_NOT_LINE_REVIEWED,
        reviewed_scope="Visualizer identified as a separate guide family; its own chart/report options have not been exhaustively inventoried.",
        remaining_work="Trace visualizer data sources, time scales, chart series, logic diagrams, export/print options and which configuration is distinct from the P6 Activities Gantt.",
    ),
    P6DocumentationAudit(
        id="DOC-EPPM-API-V26",
        title="P6 EPPM REST API and Integration Guides",
        product_scope="P6 EPPM APIs/integration; not automatically equivalent to P6 Professional UI",
        official_url=ORACLE_SOURCES["eppm_rest_api"],
        review_status=DOC_PRODUCT_SCOPE_PENDING,
        reviewed_scope="Version-26 API entry point found and kept separate from the desktop UI specification.",
        remaining_work="Map each API resource/property/enum/version and import/export contract only where CUBI needs interoperability; do not infer an undocumented desktop calculation rule from an API schema.",
    ),
    P6DocumentationAudit(
        id="DOC-EPPM-IMPORT-EXPORT-V26",
        title="P6 EPPM Import/Export and Data Maps",
        product_scope="Import/export interoperability, product/version specific",
        official_url=ORACLE_SOURCES["eppm_import_export"],
        review_status=DOC_PRODUCT_SCOPE_PENDING,
        reviewed_scope="Official import/export entry point identified; per-format and per-field round-trip mappings are not complete.",
        linked_requirement_ids=("DATA-001", "DATA-002"),
        remaining_work="Catalog XER, resource-only XER, XLSX, XML/MPX and other documented formats separately; map field, nullable/default semantics, read/write support, version, precision and loss reporting.",
    ),
    P6DocumentationAudit(
        id="DOC-P6-ALL-GUIDES-V26",
        title="Oracle P6 Professional Version 26 — All Guides Index",
        product_scope="Official version-26 documentation-set inventory",
        official_url=ORACLE_SOURCES["pro_all_guides"],
        review_status=DOC_TOPIC_MAP_PARTIAL,
        reviewed_scope="The guide-family listing has been checked to establish source inventory; each guide's contents remain tracked separately above.",
        remaining_work="Mark every guide as intentionally applicable/not applicable and keep product version/context on every requirement.",
    ),
)


def validate_documentation_audit(items: Iterable[P6DocumentationAudit] = P6_DOCUMENTATION_AUDIT) -> tuple[str, ...]:
    """Validate audit-manifest completeness; this does not claim every page has been read."""
    errors: list[str] = []
    seen: set[str] = set()
    allowed = {
        DOC_CORE_RULES_EXTRACTED,
        DOC_INDEXED_NOT_LINE_REVIEWED,
        DOC_TOPIC_MAP_PARTIAL,
        DOC_PRODUCT_SCOPE_PENDING,
    }
    requirement_ids = {item.id for item in P6_CODE_REFERENCE}
    for item in items:
        if item.id in seen:
            errors.append(f"DUPLICATE_DOCUMENT_ID:{item.id}")
        seen.add(item.id)
        if not item.title.strip():
            errors.append(f"MISSING_DOCUMENT_TITLE:{item.id}")
        if not item.official_url.startswith("https://docs.oracle.com/"):
            errors.append(f"NON_ORACLE_DOCUMENT_SOURCE:{item.id}")
        if item.review_status not in allowed:
            errors.append(f"INVALID_DOCUMENT_REVIEW_STATUS:{item.id}:{item.review_status}")
        if not item.reviewed_scope.strip() or not item.remaining_work.strip():
            errors.append(f"MISSING_DOCUMENT_REVIEW_BOUNDARY:{item.id}")
        for requirement_id in item.linked_requirement_ids:
            if requirement_id not in requirement_ids:
                errors.append(f"UNKNOWN_REQUIREMENT_ID:{item.id}:{requirement_id}")
        if item.review_status == DOC_CORE_RULES_EXTRACTED and not item.linked_requirement_ids:
            errors.append(f"REVIEWED_DOCUMENT_WITHOUT_REQUIREMENTS:{item.id}")
    return tuple(errors)


def documentation_audit_summary() -> dict[str, int]:
    """Report document-page review state separately from feature coverage."""
    result = {
        DOC_CORE_RULES_EXTRACTED: 0,
        DOC_INDEXED_NOT_LINE_REVIEWED: 0,
        DOC_TOPIC_MAP_PARTIAL: 0,
        DOC_PRODUCT_SCOPE_PENDING: 0,
    }
    for item in P6_DOCUMENTATION_AUDIT:
        result[item.review_status] += 1
    result["TOTAL_DOCUMENT_FAMILIES"] = len(P6_DOCUMENTATION_AUDIT)
    return result


def validate_all_reference_data() -> tuple[str, ...]:
    """Run structural checks for rule, formula and official-document registers."""
    return validate_registry() + validate_formula_registry() + validate_documentation_audit()

if __name__ == "__main__":
    defects = validate_all_reference_data()
    if defects:
        raise SystemExit("\n".join(defects))
    print(f"{REFERENCE_ID} v{REFERENCE_VERSION}: {coverage_summary()}, formula_refs={len(FORMULA_REFERENCE)}, documentation={documentation_audit_summary()}")