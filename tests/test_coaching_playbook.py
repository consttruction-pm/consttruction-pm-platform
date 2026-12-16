"""The coaching curriculum is a contract, so it is tested like one.

``coaching_playbook.py`` is data: fifteen lessons across three tiers, each naming the checks the
pre-flight service must measure and the operations a learner is allowed to practise (§4.3 of
docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md selects lessons by skill level). Data that
nothing reads is decoration, so the tests here are about the two ways this curriculum can rot:

*a lesson can cite something that does not exist.* Every required and watched check has to be a
check :mod:`construction_pm.coaching_preflight` actually implements, and every operation the
curriculum advertises has to be a capability the action registry can grant. Either claim drifting
means the assistant tells a learner to do something the platform cannot measure or cannot allow.

*the tiers can stop meaning anything.* They are cumulative by design, so a practitioner plan has to
contain the foundation lessons, and a lesson has to belong to exactly one tier.
"""

from __future__ import annotations

import json

from construction_pm.coaching_playbook import (
    COACHING_DOMAINS,
    CURRICULUM_SECTIONS,
    DEFAULT_PLAYBOOK,
    LESSONS,
    PLAYBOOK_VERSION,
    SKILL_LEVELS,
    playbook_for,
)
from construction_pm.coaching_preflight import CHECK_IDS
from construction_pm.qoder_capability_registration import CANONICAL_CAPABILITY_PERMISSIONS

MINUTES_FLOOR = 5
MINUTES_CEILING = 90


def test_the_curriculum_is_versioned_and_resolves_only_for_that_version():
    assert PLAYBOOK_VERSION == "cubi-coaching-playbook.v1"
    assert DEFAULT_PLAYBOOK.version == PLAYBOOK_VERSION
    assert playbook_for(PLAYBOOK_VERSION) is DEFAULT_PLAYBOOK
    assert [lesson.lesson_id for lesson in DEFAULT_PLAYBOOK.lessons] == [
        lesson.lesson_id for lesson in LESSONS
    ]
    # An unknown version is refused rather than quietly served the current curriculum.
    try:
        playbook_for("cubi-coaching-playbook.v0")
    except ValueError as refused:
        assert "COACHING_PLAYBOOK_VERSION_UNSUPPORTED" in str(refused)
    else:  # pragma: no cover - the refusal above is the whole point of the test
        raise AssertionError("playbook_for accepted an unsupported version")


def test_every_lesson_is_fully_written_and_belongs_to_one_tier():
    assert len({lesson.lesson_id for lesson in LESSONS}) == len(LESSONS)
    for lesson in LESSONS:
        assert lesson.skill_level in SKILL_LEVELS, lesson.lesson_id
        assert lesson.domain in COACHING_DOMAINS, lesson.lesson_id
        assert lesson.title.strip() and lesson.objective.strip(), lesson.lesson_id
        assert lesson.practice_activity.strip(), lesson.lesson_id
        assert lesson.steps and all(step.strip() for step in lesson.steps), lesson.lesson_id
        assert lesson.success_criteria, lesson.lesson_id
        # A lesson that cannot be finished inside one sitting is not a lesson.
        assert MINUTES_FLOOR <= lesson.estimated_minutes <= MINUTES_CEILING, lesson.lesson_id
        assert lesson.required_checks or lesson.watch_checks, lesson.lesson_id
        # The curriculum names its source, which is what makes it auditable against the manuals.
        assert lesson.reference_sections, lesson.lesson_id
        # A check cannot be both a precondition and an observation for the same lesson.
        assert not set(lesson.required_checks) & set(lesson.watch_checks), lesson.lesson_id
        assert lesson.required_checks == tuple(dict.fromkeys(lesson.required_checks))
        json.dumps(lesson.as_dict(), default=str)


def test_the_curriculum_only_depends_on_checks_the_pre_flight_implements():
    declared = set(DEFAULT_PLAYBOOK.check_ids())

    assert declared == {
        check_id
        for lesson in LESSONS
        for check_id in (*lesson.required_checks, *lesson.watch_checks)
    }
    unimplemented = sorted(declared - set(CHECK_IDS))
    assert unimplemented == [], f"lessons depend on checks that do not exist: {unimplemented}"


def test_the_curriculum_only_advertises_operations_the_registry_can_grant():
    advertised = sorted({tool for lesson in LESSONS for tool in lesson.tools})

    assert advertised, "a lesson with no operations teaches nothing the learner can do"
    unknown = [tool for tool in advertised if tool not in CANONICAL_CAPABILITY_PERMISSIONS]
    assert unknown == [], f"lessons advertise operations that no capability grants: {unknown}"
    for lesson in LESSONS:
        assert lesson.tools == tuple(dict.fromkeys(lesson.tools)), lesson.lesson_id


def test_every_domain_the_curriculum_advertises_is_actually_taught():
    taught = {lesson.domain for lesson in LESSONS}

    assert taught == set(COACHING_DOMAINS), sorted(set(COACHING_DOMAINS) ^ taught)


def test_the_tiers_are_cumulative_and_each_lesson_lands_in_exactly_one():
    for index, level in enumerate(SKILL_LEVELS):
        ids = DEFAULT_PLAYBOOK.lesson_ids_for(level)
        assert ids, level
        assert set(ids) == set(DEFAULT_PLAYBOOK.lesson_ids_for(level, cumulative=False)) | (
            set(DEFAULT_PLAYBOOK.lesson_ids_for(SKILL_LEVELS[index - 1])) if index else set()
        ), level
        # ``plan`` returns lesson objects in the same selection the ids describe.
        assert [lesson.lesson_id for lesson in DEFAULT_PLAYBOOK.plan(level)] == list(ids)
    assert set(DEFAULT_PLAYBOOK.lesson_ids_for("advanced", cumulative=False)) & set(
        DEFAULT_PLAYBOOK.lesson_ids_for("foundation")
    ) == set()
    assert DEFAULT_PLAYBOOK.lesson_ids_for("nope") == ()


def test_the_plans_are_ordered_foundations_first_and_get_longer_with_tier():
    advanced = DEFAULT_PLAYBOOK.plan("advanced")

    assert [lesson.skill_level for lesson in advanced].index("foundation") == 0
    assert {lesson.skill_level for lesson in advanced} == set(SKILL_LEVELS)
    minutes = {
        level: sum(lesson.estimated_minutes for lesson in DEFAULT_PLAYBOOK.plan(level))
        for level in SKILL_LEVELS
    }
    assert minutes["foundation"] < minutes["practitioner"] < minutes["advanced"], minutes


def test_the_curriculum_cites_manuals_that_exist_and_the_report_counts_lessons():
    assert CURRICULUM_SECTIONS == tuple(
        dict.fromkeys(section for lesson in LESSONS for section in lesson.reference_sections)
    )
    for section in CURRICULUM_SECTIONS:
        assert section.strip() == section and section, repr(section)
    assert len(CURRICULUM_SECTIONS) >= len(SKILL_LEVELS), "tiers with no distinct source"

    payload = DEFAULT_PLAYBOOK.as_dict()
    assert payload["version"] == PLAYBOOK_VERSION
    assert payload["lesson_count"] == len(LESSONS)
    assert len(payload["lessons"]) == len(LESSONS)
    json.dumps(payload, default=str)


def test_a_lesson_id_nobody_asked_for_reads_as_absent_not_an_exception():
    assert DEFAULT_PLAYBOOK.lesson("found.nope") is None
