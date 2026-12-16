"""The approved coaching catalogue behind ``start_training_session``.

The roadmap describes P2 ``start_training_session`` as "guided, stateful coaching by skill
level using approved reference projects", so the thing that has to exist before any session can
start is a declared curriculum: which lessons a learner at a given level is taken through, what
each lesson is practising on, and what has to be true of the reference data before that lesson
can be attempted instead of merely demonstrated. This module is that declaration. It carries no
readiness decision -- :mod:`construction_pm.coaching_preflight` computes those from the actual
reference rows -- and it deliberately contains no quotation from the Help corpus, because a
lesson that cites a manual page inherits that page's pairing obligation.

Each lesson names the CUBI operation the learner performs, the canonical tools that operation
reaches, the reference-bundle sections it must be able to see, and the pre-flight check ids that
gate it. Naming a check id that the pre-flight service does not implement is a refusal
(``COACHING_LESSON_CHECK_UNKNOWN``), never a silent pass, so a curriculum cannot quietly widen
beyond what the readiness service actually verifies.

Skill levels are cumulative: a ``practitioner`` session covers the foundation lessons too, and an
``advanced`` session covers both lower tiers. That is what makes "continue where I left off"
answerable from the persisted session rather than from the model's memory.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Bumped whenever a lesson's meaning changes, so a persisted session can name the curriculum it
#: was started against even after the catalogue moves.
PLAYBOOK_VERSION = "cubi-coaching-playbook.v1"

#: Cumulative tiers. ``foundation`` needs no baseline or CPM integrity, which is what lets a
#: project be ready for beginner coaching while still blocked for simulation practice.
SKILL_LEVELS = ("foundation", "practitioner", "advanced")

#: The subject areas the curriculum spans, used to group a session's plan.
COACHING_DOMAINS = (
    "structure",
    "calendar",
    "dates",
    "schedule_logic",
    "baseline",
    "progress",
    "resources",
    "risk",
    "analysis",
    "reporting",
    "change_control",
)


@dataclass(frozen=True)
class CoachingLesson:
    """One coached unit: what the learner does, and what must be true to let them do it."""

    lesson_id: str
    title: str
    objective: str
    skill_level: str
    domain: str
    practice_activity: str
    tools: tuple[str, ...]
    reference_sections: tuple[str, ...]
    required_checks: tuple[str, ...]
    watch_checks: tuple[str, ...]
    steps: tuple[str, ...]
    success_criteria: tuple[str, ...]
    estimated_minutes: int

    def as_dict(self) -> dict[str, object]:
        return {
            "lesson_id": self.lesson_id,
            "title": self.title,
            "objective": self.objective,
            "skill_level": self.skill_level,
            "domain": self.domain,
            "practice_activity": self.practice_activity,
            "tools": list(self.tools),
            "reference_sections": list(self.reference_sections),
            "required_checks": list(self.required_checks),
            "watch_checks": list(self.watch_checks),
            "steps": list(self.steps),
            "success_criteria": list(self.success_criteria),
            "estimated_minutes": self.estimated_minutes,
        }


def _lesson(
    lesson_id: str,
    title: str,
    objective: str,
    skill_level: str,
    domain: str,
    practice_activity: str,
    tools: tuple[str, ...],
    sections: tuple[str, ...],
    required: tuple[str, ...],
    watch: tuple[str, ...],
    steps: tuple[str, ...],
    criteria: tuple[str, ...],
    minutes: int,
) -> CoachingLesson:
    return CoachingLesson(
        lesson_id=lesson_id,
        title=title,
        objective=objective,
        skill_level=skill_level,
        domain=domain,
        practice_activity=practice_activity,
        tools=tools,
        reference_sections=sections,
        required_checks=required,
        watch_checks=watch,
        steps=steps,
        success_criteria=criteria,
        estimated_minutes=minutes,
    )


LESSONS: tuple[CoachingLesson, ...] = (
    _lesson(
        "found.project-identity",
        "Reading what a project actually is",
        "Establish the project record, its sector, contract type, budget basis and status date, "
        "and name the fields that decide every later calculation.",
        "foundation",
        "structure",
        "read the project identity and settings",
        ("project.data_date.read",),
        ("project", "settings", "organization", "eps"),
        ("structure.identity",),
        ("dates.status_date",),
        (
            "Ask for the project record and read the contract type, sector and planned window.",
            "Read the settings block and say which default calendar, duration unit and percent "
            "complete type the project will use.",
            "Name the status date and explain what a later data date would change.",
        ),
        (
            "The learner states the project's sector, contract type and status date from stored "
            "fields, not from assumption.",
            "The learner identifies the default calendar id and the percent-complete type.",
        ),
        12,
    ),
    _lesson(
        "found.wbs-tree",
        "Walking the work breakdown structure",
        "Navigate the WBS hierarchy, identify the summary levels and reach the activities that "
        "hang under a chosen node.",
        "foundation",
        "structure",
        "read the WBS tree and its activity membership",
        ("wbs.tree",),
        ("wbs", "activities", "eps"),
        ("structure.identity", "structure.wbs_roots", "structure.activity_wbs_links"),
        ("structure.wbs_orphans", "structure.wbs_depth"),
        (
            "Read the WBS and count the levels between the EPS entry and a deliverable.",
            "Pick one node and list its children and the activities assigned to it.",
            "Explain why an activity outside any WBS node cannot roll up.",
        ),
        (
            "The learner reaches a named activity by descending the tree, not by searching for "
            "its id.",
            "The learner names the WBS node a reported deliverable rolls into.",
        ),
        15,
    ),
    _lesson(
        "found.activity-fields",
        "The fields on an activity that matter",
        "Distinguish planned, actual, remaining and duration fields on a real activity row and "
        "say which ones a person records versus which ones the engine derives.",
        "foundation",
        "structure",
        "read one activity row in full",
        ("wbs.tree", "calendar.read"),
        ("activities", "activity_codes", "activity_budgets"),
        ("structure.identity", "structure.activities_present", "calendar.activity_coverage"),
        ("dates.window",),
        (
            "Open one activity and read its planned start, planned finish and duration.",
            "Read its actual start, actual finish and remaining duration, and say which of those "
            "are inputs.",
            "Identify the activity's calendar id and its code type.",
        ),
        (
            "The learner separates recorded fields from derived ones without prompting.",
            "The learner quotes the activity's own calendar id.",
        ),
        15,
    ),
    _lesson(
        "found.calendar-basics",
        "Calendars, workweeks and exceptions",
        "Read a calendar's working pattern and explain how a holiday changes an activity's finish.",
        "foundation",
        "calendar",
        "read calendar working days and exception dates",
        ("calendar.read",),
        ("calendars", "calendar_workweeks", "calendar_exceptions", "activity_calendar_assignments"),
        ("calendar.default_exists", "calendar.workweeks_defined"),
        ("calendar.exceptions_current", "calendar.activity_coverage", "calendar.resource_calendars"),
        (
            "Read the project's default calendar and list its working days per week.",
            "Find the exception dates inside the schedule window and predict which activities they "
            "move.",
            "Explain the difference between a calendar exception and a shift.",
        ),
        (
            "The learner names at least one exception date and the effect it has on a working-day "
            "count.",
            "The learner states which calendar an activity inherits when none is assigned.",
        ),
        18,
    ),
    _lesson(
        "found.data-date",
        "Data date, status date and as-of reporting",
        "Explain what the data date fixes, and read the same facts as of two different dates.",
        "foundation",
        "dates",
        "read the project data date and its stored history",
        ("project.data_date.read",),
        ("settings", "schedule_options", "activity_progress"),
        ("structure.identity", "dates.status_date", "dates.data_date_order"),
        ("dates.window", "progress.rows"),
        (
            "Read the current data date and the planned finish of the project.",
            "Compare an activity's progress row status date against the data date.",
            "Describe what changes in a variance report if the data date moves by a month.",
        ),
        (
            "The learner quotes the data date as a stored value.",
            "The learner names one report figure that moves with it and one that does not.",
        ),
        12,
    ),
    _lesson(
        "prac.relationships",
        "Logic: relationships, lag and types",
        "Read the relationship network around one activity and state which links drive its start.",
        "practitioner",
        "schedule_logic",
        "read predecessor and successor links with their types and lags",
        ("wbs.tree", "schedule.critical_path"),
        ("activity_relationships", "activities"),
        ("schedule.relationship_endpoints", "schedule.relationship_types", "schedule.no_self_links"),
        ("schedule.density", "schedule.lag_calendars"),
        (
            "Choose an activity mid-network and list its predecessors and successors.",
            "Read each relationship's type and lag, and convert the lag into the units it is stated "
            "in.",
            "Predict what happens to the successor when the predecessor slips by the lag.",
        ),
        (
            "The learner names the driving predecessor and its relationship type.",
            "The learner states the lag calendar the link resolves against.",
        ),
        20,
    ),
    _lesson(
        "prac.critical-path",
        "Float, longest path and critical activities",
        "Read a computed critical path, explain float, and identify which near-critical activities "
        "would become critical first.",
        "practitioner",
        "schedule_logic",
        "read the critical path and float for a live project",
        ("schedule.critical_path", "schedule.health_summary"),
        ("activities", "activity_relationships", "calendars", "settings", "schedule_options"),
        (
            "schedule.relationship_endpoints",
            "schedule.relationship_types",
            "schedule.no_self_links",
            "schedule.cycle_free",
            "calendar.activity_coverage",
            "calc.options_present",
            "calc.engine_required",
        ),
        ("structure.wbs_orphans", "schedule.density", "performance.run_duration"),
        (
            "Read the longest path and name the activities on it.",
            "Read total float for two near-critical activities and explain the units.",
            "Name the float path the project's own option settings say to use.",
        ),
        (
            "The learner distinguishes a critical activity from a high-float one using stored float "
            "values.",
            "The learner cites the critical-activity definition the project is configured with.",
        ),
        25,
    ),
    _lesson(
        "prac.baseline-variance",
        "Baselines and variance against them",
        "Read the approved baseline for an activity and compute the variance the baseline supports, "
        "without inventing a second baseline.",
        "practitioner",
        "baseline",
        "read baseline variance against the approved snapshot",
        ("baseline.variance", "baseline.capture"),
        ("baselines", "baseline_activities", "approval_records", "activities"),
        ("baseline.present", "baseline.activity_coverage", "baseline.immutable", "baseline.approved"),
        ("dates.window",),
        (
            "Read the approved baseline and its snapshot date.",
            "Compare baseline start, finish and duration for one activity against the live values.",
            "Explain why variance against an unapproved or missing baseline is not reportable.",
        ),
        (
            "The learner quotes the baseline id and snapshot date.",
            "The learner produces a duration and date variance for one activity from stored rows.",
        ),
        22,
    ),
    _lesson(
        "prac.progress-and-evm",
        "Recording progress and reading earned value",
        "Update physical progress the way the project's percent-complete type requires, then read "
        "the earned-value summary that follows from it.",
        "practitioner",
        "progress",
        "record progress and read the earned-value summary",
        ("activity.update", "evm.summary"),
        ("activity_progress", "activity_steps", "actual_costs", "cost_periods", "activity_budgets"),
        ("progress.rows", "progress.consistency", "structure.identity"),
        ("progress.actual_costs", "cost.periods", "cost.budget_coverage"),
        (
            "Read an activity's progress basis and current physical percent complete.",
            "State which fields must change when progress is recorded for this percent-complete "
            "type.",
            "Read the earned-value summary and identify where the budgeted and actual figures come "
            "from.",
        ),
        (
            "The learner names the recorded inputs and the derived measures separately.",
            "The learner ties one earned-value figure back to a stored cost or budget row.",
        ),
        25,
    ),
    _lesson(
        "prac.resource-assignment",
        "Resources, roles and capacity",
        "Read the resource pool, the roles it fills and the capacity available in a chosen window.",
        "practitioner",
        "resources",
        "read resource capacity and assignments for a window",
        ("resource.capacity", "resource.assignment.create", "resource.check_availability"),
        (
            "resource_master",
            "resource_roles",
            "resource_skills",
            "resource_assignments",
            "resource_availability",
            "resource_calendars",
        ),
        ("resources.pool", "resources.assignment_coverage"),
        ("resources.skills", "resources.availability", "resources.rate_coverage",
         "resources.overallocation"),
        (
            "Read the roles the project staffs and the resources assigned to each.",
            "Read capacity for one resource over a window and compare it with the assigned units.",
            "Identify one resource whose assignments exceed availability.",
        ),
        (
            "The learner names a resource, its role and its availability in the window.",
            "The learner points at an over-allocated resource using stored figures.",
        ),
        22,
    ),
    _lesson(
        "prac.risk-register",
        "Working the risk register",
        "Read the register, its exposure derivation and the observations about its own completeness, "
        "and distinguish a stored rating from a derived level.",
        "practitioner",
        "risk",
        "read the risk register and identify candidates",
        ("risk.register_read", "risk.identify"),
        ("risk_register", "risk_responses", "wbs"),
        ("risk.register_populated",),
        ("risk.owners_assigned", "risk.responses_present", "risk.wbs_links"),
        (
            "Read the register and give the counts by category and exposure.",
            "Pick the highest-scoring risk and name its owner and response strategy.",
            "Explain what the exposure level is derived from and what it is not.",
        ),
        (
            "The learner quotes probability, impact and the derived score from register rows.",
            "The learner names a register gap the observations report, if any.",
        ),
        20,
    ),
    _lesson(
        "adv.scenario-simulation",
        "What-if on a live schedule",
        "Run a bounded delay through the engine, read the propagated result, and keep the "
        "hypothetical clearly separate from the published schedule.",
        "advanced",
        "analysis",
        "simulate a schedule impact and read the delta",
        ("scenario.simulate_impact", "schedule.critical_path"),
        ("activities", "activity_relationships", "calendars", "schedule_options", "baselines"),
        (
            "schedule.relationship_endpoints",
            "schedule.no_self_links",
            "schedule.cycle_free",
            "calendar.activity_coverage",
            "calc.options_present",
            "calc.engine_required",
            "calc.open_work",
            "baseline.present",
        ),
        ("performance.activity_scale", "performance.run_duration", "schedule.density"),
        (
            "Choose one open activity and a delay in the project's duration unit.",
            "Run the simulation and read which downstream activities moved.",
            "State what the simulation did not change, and how to tell.",
        ),
        (
            "The learner reports a propagated finish delta naming the activities it passed through.",
            "The learner states that the published schedule is unchanged and how that is verified.",
        ),
        28,
    ),
    _lesson(
        "adv.health-analysis",
        "Reading schedule health",
        "Assemble a health picture from critical-path exposure, variance and earned value, and name "
        "which service produced each figure.",
        "advanced",
        "analysis",
        "analyze schedule health across read models",
        ("schedule.health_summary", "baseline.variance", "evm.summary", "resource.capacity"),
        ("activities", "activity_relationships", "baselines", "activity_progress", "actual_costs"),
        (
            "calc.open_work",
            "schedule.relationship_endpoints",
            "baseline.present",
            "progress.rows",
        ),
        ("structure.wbs_orphans", "cost.periods", "performance.run_duration"),
        (
            "Read the health summary and list the sections it could and could not source.",
            "Tie two reported figures back to the service that owns them.",
            "Name one thing the summary says nothing about.",
        ),
        (
            "The learner identifies an unavailable section and its reason instead of guessing a "
            "value for it.",
            "The learner attributes each cited figure to a named read model.",
        ),
        25,
    ),
    _lesson(
        "adv.compliance-review",
        "Data integrity checks and their findings",
        "Run the project checker over stored data, read its findings, and map a finding to the row "
        "that caused it.",
        "advanced",
        "change_control",
        "run compliance checks and read the report",
        ("compliance.run_checks", "compliance.rule_set"),
        ("activities", "activity_relationships", "resource_assignments", "cost_accounts"),
        ("structure.identity", "schedule.relationship_endpoints", "calendar.activity_coverage"),
        ("cost.accounts", "quality.registers"),
        (
            "Read the rule set that will be applied before running it.",
            "Run the checks and read one finding down to the row it names.",
            "Propose the smallest correction that makes the finding go away.",
        ),
        (
            "The learner names a finding by its rule id and the object it points at.",
            "The learner proposes a correction on stored data rather than a rewording.",
        ),
        24,
    ),
    _lesson(
        "adv.leveling-and-reports",
        "Leveling and telling the story",
        "Read a leveling pass over over-allocated resources, then generate the report that carries "
        "the conclusion to a decision maker.",
        "advanced",
        "reporting",
        "read a leveling pass and generate a management report",
        ("resource.leveling", "report.run", "management.report"),
        ("resource_assignments", "resource_availability", "document_register", "cost_periods"),
        ("resources.pool", "resources.assignment_coverage", "resources.overallocation"),
        ("report.forms_available", "resources.leveling_log", "documents.register"),
        (
            "Read the leveling result for one over-allocated resource.",
            "Choose the audience for the finding and the report that serves it.",
            "Generate the report and check the figures against the source rows.",
        ),
        (
            "The learner shows a leveling change and the availability figure that justified it.",
            "The learner produces a report whose figures reconcile to stored rows.",
        ),
        30,
    ),
)


@dataclass(frozen=True)
class CoachingPlaybook:
    """The immutable catalogue: version, tiers, and the lessons they select."""

    version: str
    lessons: tuple[CoachingLesson, ...]
    skill_levels: tuple[str, ...] = SKILL_LEVELS
    domains: tuple[str, ...] = COACHING_DOMAINS

    def lesson(self, lesson_id: str) -> CoachingLesson | None:
        return next((item for item in self.lessons if item.lesson_id == lesson_id), None)

    def lesson_ids_for(self, skill_level: str, *, cumulative: bool = True) -> tuple[str, ...]:
        """Lessons for a tier; cumulative because the tiers build on each other."""

        if skill_level not in self.skill_levels:
            return ()
        selected = (
            self.skill_levels[: self.skill_levels.index(skill_level) + 1]
            if cumulative
            else (skill_level,)
        )
        return tuple(
            item.lesson_id for item in self.lessons if item.skill_level in selected
        )

    def plan(self, skill_level: str) -> tuple[CoachingLesson, ...]:
        wanted = set(self.lesson_ids_for(skill_level))
        return tuple(item for item in self.lessons if item.lesson_id in wanted)

    def check_ids(self) -> frozenset[str]:
        """Every check id the curriculum depends on, for the pre-flight integrity test."""

        return frozenset(
            [
                *sum((list(item.required_checks) for item in self.lessons), []),
                *sum((list(item.watch_checks) for item in self.lessons), []),
            ]
        )

    def as_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "skill_levels": list(self.skill_levels),
            "domains": list(self.domains),
            "lesson_count": len(self.lessons),
            "lessons": [item.as_dict() for item in self.lessons],
        }


DEFAULT_PLAYBOOK = CoachingPlaybook(version=PLAYBOOK_VERSION, lessons=LESSONS)


#: The reference sections a curriculum depends on, aggregated so the pre-flight can prove it
#: looked at the data it claims to have coached against.
CURRICULUM_SECTIONS: tuple[str, ...] = tuple(
    dict.fromkeys(section for lesson in LESSONS for section in lesson.reference_sections)
)


def playbook_for(version: str) -> CoachingPlaybook:
    """Resolve a requested playbook version; an unknown one is a refusal, not a default."""

    if version != DEFAULT_PLAYBOOK.version:
        raise ValueError(f"COACHING_PLAYBOOK_VERSION_UNSUPPORTED:{version}")
    return DEFAULT_PLAYBOOK


__all__ = [
    "COACHING_DOMAINS",
    "CURRICULUM_SECTIONS",
    "DEFAULT_PLAYBOOK",
    "LESSONS",
    "PLAYBOOK_VERSION",
    "SKILL_LEVELS",
    "CoachingLesson",
    "CoachingPlaybook",
    "playbook_for",
]
