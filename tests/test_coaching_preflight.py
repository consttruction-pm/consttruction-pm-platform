"""The reference-project pre-flight: readiness measured from rows, never asserted from a label.

§4.3 of the Roadmap describes an internal validation service -- not a tool a caller invokes --
that reports readiness "for structure, WBS/activity links, relationships, calendars, dates,
baselines, calculation viability and performance" and answers ``READY`` / ``READY_WITH_WARNINGS``
/ ``BLOCKED`` "with diagnostics and supported operations", under the boundary that it is
read-only against reference data (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:74-78).

Two claims are worth testing, and they are different:

*the verdicts are the product of measurements.* Each mutation control removes or corrupts one
section of the real bundle and asserts the named check flips, then checks the *rule* against the
curriculum: every lesson that requires the check must be blocked by it, every lesson that merely
watches it must report a warning. That is what proves BLOCKED comes from deficiency rather than
from a table of expected answers.

*the differentiation the roadmap states holds.* "A project may be suitable for beginner training
but unsuitable for CPM simulation" -- the cycle control shows exactly that on one project, with
foundation still READY while the simulation capability is BLOCKED.
"""

from __future__ import annotations

import copy
import json

import pytest

from construction_pm.coaching_playbook import (
    DEFAULT_PLAYBOOK,
    LESSONS,
    PLAYBOOK_VERSION,
    SKILL_LEVELS,
    CoachingLesson,
    CoachingPlaybook,
    playbook_for,
)
from construction_pm.coaching_preflight import (
    ACTIVITY_SCALE_LIMIT,
    CAPABILITY_FAMILIES,
    CHECK_IDS,
    CHECK_STATUSES,
    CPM_SIMULATION_CAPABILITY,
    CPM_SIMULATION_CHECKS,
    PREFLIGHT_CONTRACT,
    READINESS_STATUSES,
    WBS_SCALE_LIMIT,
    PreflightError,
    PreflightFinding,
    evaluate_readiness,
    facts_from_bundle,
    preflight_reference_project,
    run_checks,
)
from construction_pm.importing.reference_persistence import BUNDLE_CONTRACT, load_bundle

PROJECT = "CUBI-REF-001"
REFERENCE_PROJECTS = ("CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003")
BUNDLE = load_bundle()


@pytest.fixture(scope="module")
def facts():
    return facts_from_bundle(BUNDLE, PROJECT)


def _variant(section: str, replacement, project_code: str = PROJECT) -> dict:
    """A deep copy of the real bundle with one section replaced.

    The copy is what the service judges: the committed bundle stays untouched, so the read-only
    claim is testable instead of merely stated.
    """

    payload = copy.deepcopy(BUNDLE)
    project = payload["projects"][project_code]
    project[section] = (
        replacement(project[section]) if callable(replacement) else replacement
    )
    return payload


def _decides(report, check_id: str) -> None:
    """Assert the lesson verdicts follow the curriculum's own required/watch rule.

    The expectation is read from the playbook rather than written out per control, so a control
    that passes here proves the mechanism, not a snapshot of today's lesson list.
    """

    status = report.diagnostics(check_id).status
    for readiness in report.lessons:
        lesson = DEFAULT_PLAYBOOK.lesson(readiness.lesson_id)
        assert lesson is not None, readiness.lesson_id
        required = check_id in lesson.required_checks
        watched = check_id in lesson.watch_checks
        if not required and not watched:
            assert check_id not in readiness.blockers + readiness.warnings + readiness.skipped
            continue
        if status == "FAIL" and required:
            assert check_id in readiness.blockers, (readiness.lesson_id, readiness.blockers)
            assert readiness.status == "BLOCKED", readiness.lesson_id
            assert readiness.supported_operations == (), readiness.lesson_id
        elif status == "FAIL":
            # A watched failure is a warning to the learner, not a wall; only a required
            # failure may stop the lesson.
            assert check_id not in readiness.blockers
            required_failures = [
                other
                for other in lesson.required_checks
                if report.diagnostics(other).status == "FAIL"
            ]
            assert required_failures or readiness.status != "BLOCKED", readiness.lesson_id
        elif status == "WARNING":
            assert check_id in readiness.warnings, (readiness.lesson_id, readiness.warnings)
            assert readiness.status == "READY_WITH_WARNINGS", readiness.lesson_id
        elif status == "SKIPPED":
            assert check_id in readiness.skipped, (readiness.lesson_id, readiness.skipped)
            assert readiness.status == "READY_WITH_WARNINGS", readiness.lesson_id


# ------------------------------------------------------------ the measurement


def test_the_bundle_measures_into_rows_the_verdicts_can_cite(facts):
    rows = BUNDLE["projects"][PROJECT]

    assert facts.project_code == PROJECT
    assert facts.bundle_contract == BUNDLE_CONTRACT
    assert len(facts.reference_digest) == 64
    assert facts.identity.get("project_id") == PROJECT
    # The regression this pins: ``project`` and ``settings`` are stored as mappings, and a reader
    # that only accepted sequences measured them as empty and reported spurious failures.
    assert facts.settings.get("status_date") == "2026-11-22"
    assert facts.option.get("data_date") == "2026-11-22"
    assert facts.counts["activities"] == len(rows["activities"])
    assert facts.structure["activities"] == len(rows["activities"])


def test_one_reference_project_measures_differently_from_another():
    digests = {
        code: facts_from_bundle(BUNDLE, code).reference_digest
        for code in REFERENCE_PROJECTS
    }

    assert len(set(digests.values())) == len(digests), "the digest is not identifying the project"


def test_the_pre_flight_never_writes_to_the_reference_bundle():
    before = json.dumps(BUNDLE, sort_keys=True, default=str)

    for code in REFERENCE_PROJECTS:
        for level in SKILL_LEVELS:
            preflight_reference_project(BUNDLE, code, skill_level=level)

    assert json.dumps(BUNDLE, sort_keys=True, default=str) == before
    # And a variant the service judges red still leaves the source bundle intact.
    red = preflight_reference_project(_variant("activities", []), PROJECT)
    assert red.status == "BLOCKED"
    assert json.dumps(BUNDLE, sort_keys=True, default=str) == before


def test_the_report_measures_the_counts_it_quotes(facts):
    rows = BUNDLE["projects"][PROJECT]
    report = evaluate_readiness(facts)

    assert report.measured["activities"] == len(rows["activities"])
    assert report.measured["wbs_nodes"] == len(rows["wbs"])
    assert report.measured["relationships"] == len(rows["activity_relationships"])
    assert report.measured["baselines"] == len(rows["baselines"])
    assert report.measured["risks"] == len(rows["risk_register"])
    assert report.measured["checks_run"] == len(CHECK_IDS)
    assert report.measured["data_date"] == rows["schedule_options"][0]["data_date"]
    assert report.measured["reference_project_materialised"] is None, (
        "no persisted answer was supplied, so the report must not invent one"
    )


# ----------------------------------------------------------------- the checks


def test_every_curriculum_dependency_is_a_check_the_service_implements():
    missing = sorted(DEFAULT_PLAYBOOK.check_ids() - set(CHECK_IDS))

    assert missing == [], missing
    # And the reverse: nothing is measured that no lesson and no capability depends on. A check
    # nobody reads is dead code that still costs a report row.
    unconsumed = set(CHECK_IDS) - DEFAULT_PLAYBOOK.check_ids() - set(CPM_SIMULATION_CHECKS)
    assert sorted(unconsumed) == [], sorted(unconsumed)


def test_every_check_answers_once_with_a_legible_finding(facts):
    findings = run_checks(facts)

    assert tuple(findings) == CHECK_IDS, "the checks ran out of declaration order"
    assert len(findings) == len(set(findings)) == 49
    for check_id, finding in findings.items():
        assert finding.check_id == check_id
        assert finding.status in CHECK_STATUSES, check_id
        assert finding.message.strip(), check_id
        assert finding.rule, check_id
        # The whole report has to survive json for the tool envelope.
        json.dumps(finding.as_dict(), default=str)


def test_a_check_that_reports_another_identity_is_refused(facts, monkeypatch):
    import construction_pm.coaching_preflight as preflight

    original = preflight.CHECKS
    tampered = list(original)
    index = next(i for i, item in enumerate(tampered) if item.check_id == "baseline.present")
    check = tampered[index]
    tampered[index] = type(check)(
        check_id=check.check_id,
        area=check.area,
        describe=check.describe,
        run=lambda measured, persisted: PreflightFinding(
            check_id="something.else",
            area=check.area,
            status="PASS",
            rule=check.describe,
            message="mislabelled",
            evidence={},
        ),
    )
    monkeypatch.setattr(preflight, "CHECKS", tuple(tampered))
    try:
        with pytest.raises(PreflightError) as refused:
            preflight.run_checks(facts)
    finally:
        monkeypatch.setattr(preflight, "CHECKS", original)
    assert refused.value.code == "COACHING_PREFLIGHT_CHECK_MISMATCH"
    # The guard is the reason the report can be trusted to name what it measured; with the real
    # checks restored, the same call succeeds.
    assert run_checks(facts)["baseline.present"].check_id == "baseline.present"


def test_a_passing_verdict_still_names_what_it_measured(facts):
    findings = run_checks(facts)

    activities = findings["structure.activities_present"]
    assert activities.status == "PASS"
    # A PASS with no citation would be indistinguishable from a check that forgot to measure.
    assert sum(activities.evidence["statuses"].values()) == facts.structure["activities"]
    assert findings["schedule.relationship_endpoints"].status == "PASS"
    assert findings["baseline.present"].status == "PASS"


# ------------------------------------------------------------------ refusals


def test_an_unapproved_project_code_is_a_refusal_not_an_empty_report():
    with pytest.raises(PreflightError) as refused:
        preflight_reference_project(BUNDLE, "CUBI-REF-999")
    assert refused.value.code == "COACHING_REFERENCE_PROJECT_UNKNOWN"
    assert "CUBI-REF-001" in refused.value.args[0]


def test_an_unusable_bundle_is_refused_rather_than_reported_ready():
    for bundle, code in [
        (None, "COACHING_REFERENCE_BUNDLE_INVALID"),
        ({}, "COACHING_REFERENCE_BUNDLE_EMPTY"),
        ({"contract": BUNDLE_CONTRACT, "projects": {}}, "COACHING_REFERENCE_BUNDLE_EMPTY"),
    ]:
        with pytest.raises(PreflightError) as refused:
            preflight_reference_project(bundle, PROJECT)
        assert refused.value.code == code, bundle


def test_an_unknown_skill_level_is_refused():
    facts = facts_from_bundle(BUNDLE, PROJECT)

    with pytest.raises(PreflightError) as refused:
        evaluate_readiness(facts, skill_level="expert")
    assert refused.value.code == "COACHING_SKILL_LEVEL_UNSUPPORTED"


def test_an_unknown_lesson_set_is_refused():
    with pytest.raises(PreflightError) as unknown:
        preflight_reference_project(BUNDLE, PROJECT, lesson_ids=["found.not-a-lesson"])
    assert unknown.value.code == "COACHING_LESSON_UNKNOWN"
    assert "found.not-a-lesson" in unknown.value.args[0]

    with pytest.raises(PreflightError) as empty:
        preflight_reference_project(BUNDLE, PROJECT, lesson_ids=["  "])
    assert empty.value.code == "COACHING_LESSON_SET_EMPTY"


def test_a_curriculum_that_names_an_unimplemented_check_cannot_ship():
    orphan = CoachingLesson(
        lesson_id="found.orphan",
        title="A lesson whose check does not exist",
        objective="Prove the integrity guard fires.",
        skill_level="foundation",
        domain="structure",
        practice_activity="nothing",
        tools=("project.read",),
        reference_sections=("G57535-02 ch.1",),
        required_checks=("no.such.check",),
        watch_checks=(),
        steps=("step",),
        success_criteria=("criterion",),
        estimated_minutes=10,
    )
    tampered = CoachingPlaybook(version=PLAYBOOK_VERSION, lessons=(orphan,))

    with pytest.raises(PreflightError) as refused:
        evaluate_readiness(
            facts_from_bundle(BUNDLE, PROJECT), playbook=tampered, skill_level="foundation"
        )
    assert refused.value.code == "COACHING_LESSON_CHECK_UNKNOWN"
    assert "no.such.check" in refused.value.args[0]


def test_an_unknown_playbook_version_is_a_refusal_not_a_default():
    assert playbook_for(PLAYBOOK_VERSION) is DEFAULT_PLAYBOOK

    with pytest.raises(ValueError) as refused:
        playbook_for("cubi-coaching-playbook.v2")
    assert "COACHING_PLAYBOOK_VERSION_UNSUPPORTED" in str(refused.value)


def test_a_playbook_from_another_version_cannot_be_measured():
    facts = facts_from_bundle(BUNDLE, PROJECT)
    future = CoachingPlaybook(version="cubi-coaching-playbook.v2", lessons=LESSONS)

    with pytest.raises(PreflightError) as refused:
        evaluate_readiness(facts, playbook=future)
    assert refused.value.code == "COACHING_PLAYBOOK_VERSION_UNSUPPORTED:cubi-coaching-playbook.v2"


# ------------------------------------------------------- verdicts on the real data


@pytest.mark.parametrize("project_code", REFERENCE_PROJECTS)
def test_foundation_training_is_ready_on_every_reference_project(project_code):
    report = preflight_reference_project(BUNDLE, project_code, skill_level="foundation")

    assert report.status == "READY", [
        (item.lesson_id, item.blockers) for item in report.lessons if item.blockers
    ]
    assert report.blocking_checks == ()
    assert report.contract_version == PREFLIGHT_CONTRACT
    assert report.playbook_version == PLAYBOOK_VERSION
    assert report.project_code == project_code
    assert report.lessons and all(item.skill_level == "foundation" for item in report.lessons)
    assert report.supported_operations, "a READY lesson with no operations cannot be coached"
    assert set(report.capability_readiness) == set(CAPABILITY_FAMILIES) | {
        CPM_SIMULATION_CAPABILITY
    }


@pytest.mark.parametrize("project_code", REFERENCE_PROJECTS)
def test_the_higher_tiers_report_honest_gaps_rather_than_false_certainty(project_code):
    for level in ("practitioner", "advanced"):
        report = preflight_reference_project(BUNDLE, project_code, skill_level=level)

        assert report.status in READINESS_STATUSES
        assert report.status != "BLOCKED", [
            (item.lesson_id, item.blockers) for item in report.lessons if item.blockers
        ]
        # The cumulative tiers reach the resource lessons, whose two computed checks cannot be
        # answered from reference rows alone; the report says SKIPPED with a reason instead of
        # inventing an over-allocation figure.
        assert report.skipped_checks, [(item.lesson_id, item.status) for item in report.lessons]
        for check_id in report.skipped_checks:
            assert report.diagnostics(check_id).message.strip(), check_id
        assert report.blocking_checks == ()


def test_cpm_simulation_is_ready_on_the_reference_projects():
    for project_code in REFERENCE_PROJECTS:
        report = preflight_reference_project(BUNDLE, project_code)
        not_passing = [
            (check_id, report.diagnostics(check_id).status)
            for check_id in CPM_SIMULATION_CHECKS
            if report.diagnostics(check_id).status not in {"PASS", "SKIPPED"}
        ]

        assert report.capability_readiness[CPM_SIMULATION_CAPABILITY] == "READY", not_passing


def test_a_blocked_lesson_offers_no_operations():
    facts = facts_from_bundle(_variant("activities", []), PROJECT)

    report = evaluate_readiness(facts, skill_level="foundation")

    assert report.status == "BLOCKED"
    blocked = [item for item in report.lessons if item.status == "BLOCKED"]
    assert blocked
    for item in blocked:
        assert item.supported_operations == ()
        assert item.unavailable_operations, "the caller needs to know what it cannot do"
    assert report.supported_operations == tuple(
        dict.fromkeys(op for row in report.lessons for op in row.supported_operations)
    )


def test_composed_operations_split_supported_from_unavailable(facts):
    lesson = DEFAULT_PLAYBOOK.plan("foundation")[0]
    limited = [lesson.tools[0]]

    report = evaluate_readiness(
        facts, lesson_ids=[lesson.lesson_id], composed_operations=limited
    )
    readiness = report.lesson(lesson.lesson_id)

    assert readiness.status != "BLOCKED"
    assert list(readiness.supported_operations) == limited
    assert set(readiness.unavailable_operations) == set(lesson.tools) - set(limited)
    assert report.supported_operations == tuple(limited)


# ----------------------------------------------------- the persisted contract


def test_performance_is_unmeasured_rather_than_assumed_without_a_run(facts):
    findings = run_checks(facts)

    assert findings["performance.run_duration"].status == "SKIPPED"
    assert "unmeasured" in findings["performance.run_duration"].message


def test_a_recorded_engine_run_decides_the_performance_verdict(facts):
    fast = run_checks(facts, persisted={"exists": True, "run": {"duration_ms": 1200, "status": "success"}})
    slow = run_checks(facts, persisted={"exists": True, "run": {"duration_ms": 90_000, "status": "success"}})
    failed = run_checks(facts, persisted={"exists": True, "run": {"duration_ms": 1200, "status": "error"}})
    warned = run_checks(
        facts,
        persisted={"exists": True, "run": {"duration_ms": 1200, "status": "success", "warnings": ["x"]}},
    )

    assert fast["performance.run_duration"].status == "PASS"
    assert slow["performance.run_duration"].status == "WARNING"
    assert failed["performance.run_duration"].status == "FAIL"
    assert warned["performance.run_duration"].status == "WARNING"
    assert fast["performance.run_duration"].evidence["duration_ms"] == 1200
    # The materialisation answer is carried into the report, so a session can name the reference
    # state it was approved against.
    report = evaluate_readiness(facts, persisted={"exists": True, "run": {"duration_ms": 5}})
    assert report.measured["reference_project_materialised"] is True


def test_capacity_figures_change_the_lesson_rather_than_the_reverse(facts):
    without = run_checks(facts)
    over = run_checks(
        facts,
        persisted={
            "capacity_load": {"resources": [{"resource_id": "R-1", "overallocated": True}]},
            "leveling_log": [{"leveling_log_id": "L-1"}],
        },
    )
    clean = run_checks(
        facts,
        persisted={"capacity_load": {"resources": [{"resource_id": "R-1"}]}, "leveling_log": []},
    )

    assert without["resources.overallocation"].status == "SKIPPED"
    assert without["resources.leveling_log"].status == "SKIPPED"
    assert over["resources.overallocation"].status == "PASS"
    assert over["resources.leveling_log"].status == "PASS"
    assert clean["resources.overallocation"].status == "WARNING"
    assert clean["resources.leveling_log"].status == "WARNING"

    decided = evaluate_readiness(
        facts,
        skill_level="advanced",
        persisted={
            "capacity_load": {"resources": [{"resource_id": "R-1", "overallocated": True}]},
            "leveling_log": [{"leveling_log_id": "L-1"}],
        },
    )
    _decides(decided, "resources.overallocation")
    _decides(decided, "resources.leveling_log")


# ---------------------------------------------------- the mutation controls


@pytest.mark.parametrize(
    ("section", "replacement", "check_id"),
    [
        ("activities", lambda rows: [], "structure.activities_present"),
        ("baselines", lambda rows: [], "baseline.present"),
        ("wbs", lambda rows: [], "structure.wbs_roots"),
        ("calendar_workweeks", lambda rows: [dict(row, is_working_day=False) for row in rows], "calendar.workweeks_defined"),
        ("risk_register", lambda rows: [], "risk.register_populated"),
        ("resource_master", lambda rows: [], "resources.pool"),
    ],
)
def test_removing_a_section_blocks_the_lessons_that_need_it(section, replacement, check_id):
    report = preflight_reference_project(
        _variant(section, replacement), PROJECT, skill_level="advanced"
    )

    assert report.diagnostics(check_id).status == "FAIL", report.diagnostics(check_id).message
    assert report.diagnostics(check_id).message.strip()
    _decides(report, check_id)


def test_a_calendar_that_simply_has_no_workweek_rows_warns_instead_of_blocking():
    # The severity split is the claim: an absent pattern is inferable and costs a warning, while a
    # pattern with no working day at all cannot be scheduled and blocks. Deleting the rows must not
    # be reported as the second case.
    report = preflight_reference_project(
        _variant("calendar_workweeks", lambda rows: []), PROJECT, skill_level="advanced"
    )

    finding = report.diagnostics("calendar.workweeks_defined")
    assert finding.status == "WARNING"
    assert "inferred" in finding.message
    _decides(report, "calendar.workweeks_defined")


def test_an_activity_hanging_off_an_unknown_wbs_node_is_named():
    offender = BUNDLE["projects"][PROJECT]["activities"][0]["activity_id"]

    def edit(rows):
        rows[0]["wbs_id"] = "CUBI-REF-001-WBS-NOPE"
        return rows

    report = preflight_reference_project(
        _variant("activities", edit), PROJECT, skill_level="advanced"
    )

    finding = report.diagnostics("structure.activity_wbs_links")
    assert finding.status == "FAIL"
    assert offender in json.dumps(finding.evidence, default=str), finding.evidence
    _decides(report, "structure.activity_wbs_links")


def test_a_relationship_to_an_activity_that_does_not_exist_is_named():
    def edit(rows):
        broken = dict(rows[0])
        broken["relationship_id"] = "CUBI-REF-001-REL-GHOST"
        broken["successor_id"] = "CUBI-REF-001-ACT-9999"
        return rows + [broken]

    report = preflight_reference_project(
        _variant("activity_relationships", edit), PROJECT, skill_level="advanced"
    )

    finding = report.diagnostics("schedule.relationship_endpoints")
    assert finding.status == "FAIL"
    # The report names the row a coach would go and repair, not the phantom endpoint it points at.
    assert "CUBI-REF-001-REL-GHOST" in json.dumps(finding.evidence, default=str), finding.evidence
    assert finding.evidence["count"] == 1
    _decides(report, "schedule.relationship_endpoints")
    assert report.capability_readiness[CPM_SIMULATION_CAPABILITY] == "BLOCKED"


def test_a_self_link_is_a_defect_the_pre_flight_refuses_to_pass():
    def edit(rows):
        loop = dict(rows[0])
        loop["relationship_id"] = "CUBI-REF-001-REL-SELF"
        loop["successor_id"] = loop["predecessor_id"]
        return rows + [loop]

    report = preflight_reference_project(
        _variant("activity_relationships", edit), PROJECT, skill_level="advanced"
    )

    assert report.diagnostics("schedule.no_self_links").status == "FAIL"
    assert report.capability_readiness[CPM_SIMULATION_CAPABILITY] == "BLOCKED"


def test_a_cycle_blocks_the_simulation_but_not_beginner_training():
    # This is the sentence in §4.3: "A project may be suitable for beginner training but
    # unsuitable for CPM simulation." Same project, same data, two different answers.
    def edit(rows):
        first = rows[0]
        back = dict(first)
        back["relationship_id"] = "CUBI-REF-001-REL-CYCLE"
        back["predecessor_id"] = first["successor_id"]
        back["successor_id"] = first["predecessor_id"]
        back["relationship_type"] = "FS"
        return rows + [back]

    corrupted = _variant("activity_relationships", edit)

    beginner = preflight_reference_project(corrupted, PROJECT, skill_level="foundation")
    simulator = preflight_reference_project(corrupted, PROJECT, skill_level="advanced")

    assert beginner.status == "READY", [
        (item.lesson_id, item.blockers) for item in beginner.lessons if item.blockers
    ]
    assert simulator.capability_readiness[CPM_SIMULATION_CAPABILITY] == "BLOCKED"
    assert simulator.diagnostics("schedule.cycle_free").status == "FAIL"
    _decides(simulator, "schedule.cycle_free")


def test_a_baseline_removal_leaves_beginner_training_ready_and_blocks_variance():
    corrupted = _variant("baselines", lambda rows: [])

    beginner = preflight_reference_project(corrupted, PROJECT, skill_level="foundation")
    advanced = preflight_reference_project(corrupted, PROJECT, skill_level="advanced")

    assert beginner.status == "READY"
    assert "baseline.present" not in beginner.blocking_checks
    assert advanced.status == "BLOCKED"
    assert "baseline.present" in advanced.blocking_checks
    _decides(advanced, "baseline.present")
    # The capability families keep their own answer: the beginner tier is still usable.
    assert advanced.capability_readiness["coaching.foundation"] == "READY"


def test_a_default_calendar_that_is_not_a_recorded_calendar_blocks_the_calendar_lesson():
    def edit(settings):
        settings["default_calendar_id"] = "CUBI-REF-001-CAL-NOPE"
        return settings

    report = preflight_reference_project(
        _variant("settings", edit), PROJECT, skill_level="foundation"
    )

    assert report.diagnostics("calendar.default_exists").status == "FAIL"
    _decides(report, "calendar.default_exists")


def test_a_project_that_does_not_require_the_engine_is_flagged_for_calculation_lessons():
    def edit(settings):
        settings["schedule_engine_required"] = False
        return settings

    report = preflight_reference_project(
        _variant("settings", edit), PROJECT, skill_level="advanced"
    )

    assert report.diagnostics("calc.engine_required").status == "FAIL"
    _decides(report, "calc.engine_required")


def test_a_missing_status_date_blocks_the_lessons_that_read_as_of_a_date():
    def drop_settings(settings):
        settings.pop("status_date")
        return settings

    payload = _variant("settings", drop_settings)
    payload["projects"][PROJECT]["project"].pop("status_date")

    report = preflight_reference_project(payload, PROJECT, skill_level="advanced")

    assert report.diagnostics("dates.status_date").status == "FAIL"
    _decides(report, "dates.status_date")


def test_a_missing_data_date_is_a_failure_not_a_warning():
    def edit(rows):
        rows[0].pop("data_date")
        return rows

    report = preflight_reference_project(
        _variant("schedule_options", edit), PROJECT, skill_level="advanced"
    )

    assert report.diagnostics("dates.data_date_order").status == "FAIL"
    _decides(report, "dates.data_date_order")


def test_an_unapproved_or_mutable_baseline_is_not_a_reference_point():
    def edit(rows):
        rows[0]["immutable_snapshot"] = "NO"
        return rows

    mutated = preflight_reference_project(
        _variant("baselines", edit), PROJECT, skill_level="advanced"
    )
    assert mutated.diagnostics("baseline.immutable").status == "FAIL"
    _decides(mutated, "baseline.immutable")

    withdrawn = preflight_reference_project(
        _variant("approval_records", lambda rows: []), PROJECT, skill_level="advanced"
    )
    assert withdrawn.diagnostics("baseline.approved").status == "FAIL"
    _decides(withdrawn, "baseline.approved")


def test_a_project_larger_than_the_teaching_scale_is_flagged_not_silently_accepted():
    def edit(rows):
        oversized = []
        for index in range(ACTIVITY_SCALE_LIMIT + 1):
            source = dict(rows[index % len(rows)])
            source["activity_id"] = f"CUBI-REF-001-ACT-X{index:05d}"
            oversized.append(source)
        return oversized

    report = preflight_reference_project(
        _variant("activities", edit), PROJECT, skill_level="advanced"
    )

    finding = report.diagnostics("performance.activity_scale")
    assert finding.status == "WARNING"
    assert finding.evidence["activities"] == ACTIVITY_SCALE_LIMIT + 1
    assert WBS_SCALE_LIMIT >= ACTIVITY_SCALE_LIMIT


def test_a_project_with_nothing_left_to_do_is_not_a_basis_for_a_remaining_work_lesson():
    def edit(rows):
        for row in rows:
            row["status"] = "Completed"
        return rows

    report = preflight_reference_project(
        _variant("activities", edit), PROJECT, skill_level="advanced"
    )

    assert report.diagnostics("calc.open_work").status in {"WARNING", "FAIL"}
    _decides(report, "calc.open_work")


# ----------------------------------------------------------------- the shape


def test_the_report_serialises_for_the_tool_envelope(facts):
    report = evaluate_readiness(facts, skill_level="advanced")

    payload = report.as_dict()
    rendered = json.dumps(payload, default=str, sort_keys=True)

    assert payload["contract_version"] == PREFLIGHT_CONTRACT
    assert payload["status"] in READINESS_STATUSES
    assert len(payload["lessons"]) == len(report.lessons)
    assert len(payload["checks"]) == len(CHECK_IDS)
    assert "cpm_simulation" in payload["capability_readiness"]
    assert len(rendered) > 1000
    # An unknown lesson or check id reads as absent rather than raising at a caller.
    assert report.lesson("found.nope") is None
    assert report.diagnostics("found.nope") is None


def test_the_skill_levels_and_their_cumulative_plans_are_stable():
    assert SKILL_LEVELS == ("foundation", "practitioner", "advanced")
    foundation = DEFAULT_PLAYBOOK.lesson_ids_for("foundation")
    practitioner = DEFAULT_PLAYBOOK.lesson_ids_for("practitioner")
    advanced_only = DEFAULT_PLAYBOOK.lesson_ids_for("advanced", cumulative=False)

    assert set(foundation) < set(practitioner), "the tiers are not cumulative"
    assert len(set(foundation)) == len(foundation)
    assert DEFAULT_PLAYBOOK.lesson(foundation[0]).skill_level == "foundation"
    assert set(advanced_only) & set(foundation) == set(), "the tiers stopped being distinct"
