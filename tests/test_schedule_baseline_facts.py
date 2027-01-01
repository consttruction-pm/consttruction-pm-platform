"""Unit 22 (SCH-006 / Help p. 52): the seam that reads the project baseline for Late Activities.

Help's Late Activities analysis needs one fact the schedule snapshot does not carry - the finish date
the *project baseline* gives each activity ("scheduled to finish later than the corresponding activity
in the project baseline", engineering-v26 pages.txt:30742-30749, printed p. 52 of 187) - and it needs
to know which baseline that is, which is an assignment rather than a schedule input. These tests pin
the read seam itself: which slot it honours, what it does with an unassigned project, the rows it
refuses to credit, and the fact that it goes through the two authorized APIs with the caller's own
authorization instead of around them.

The fakes answer with the dictionaries the real APIs build (`_activity_dto` in
src/construction_pm/p6_baseline_activity_api.py:57-66 and ``project_baseline_source`` in
src/construction_pm/p6_baseline_assignment.py:870-886), so a contract change on either side shows up
here instead of quietly turning the analysis into a zero.
"""

from __future__ import annotations

import pytest

from construction_pm.schedule_baseline_facts import build_schedule_baseline_facts_resolver
from construction_pm.scheduling.schedule_checks import BASELINE_FACT_KEYS


class _Scope:
    tenant_id = "T-1"
    project_id = "P-1"
    project_revision = 9


class _Caller:
    tenant_id = "T-1"
    project_id = "P-1"
    user_id = "user-1"


def _slot(baseline_id, kind="BASELINE"):
    """What the Project Baseline field states, in the shape the assignment service returns."""
    if baseline_id is None:
        return None
    return {
        "kind": kind,
        "baseline_id": baseline_id,
        "assigned_at": "2026-01-04T09:00:00+00:00",
        "assigned_by": "user-1",
    }


def _row(activity_id, planned_finish="2026-02-20", **extra):
    return {
        "activity_id": activity_id,
        "planned_start": "2026-01-05",
        "planned_finish": planned_finish,
        "budgeted_cost": "0",
        "currency": "USD",
        "wbs_id": "WBS-1",
        "earned_value_technique": "UH",
        **extra,
    }


class _AssignmentAPI:
    def __init__(self, slot):
        self._slot = slot
        self.calls = []

    def project_baseline_source(self, scope, *, auth_context, **extra):
        self.calls.append((scope, auth_context))
        return self._slot


class _ActivityAPI:
    def __init__(self, rows):
        self._rows = rows
        self.calls = []

    def list(self, scope, baseline_id, *, auth_context):
        self.calls.append((scope, baseline_id, auth_context))
        if not isinstance(self._rows, list):
            return self._rows
        return {
            "contract_version": "p6-baseline-activity.v1",
            "kind": "p6_baseline_activity_list",
            "baseline_id": baseline_id,
            "activities": self._rows,
        }


def test_the_seam_refuses_to_answer_with_only_half_of_the_facts():
    """A composition that cannot read one of the two stores gets no resolver at all.

    The slot and the windows are separate stores for a reason - an operator assigns a baseline without
    recapturing it - so a caller that can read only one of them cannot say what the analysis means.
    """
    assignments = _AssignmentAPI(_slot("BL-1"))
    activities = _ActivityAPI([_row("A1")])
    assert build_schedule_baseline_facts_resolver(None, activities) is None
    assert build_schedule_baseline_facts_resolver(assignments, None) is None
    assert build_schedule_baseline_facts_resolver(None, None) is None


def test_an_assigned_baseline_answers_with_one_finish_per_activity():
    resolver = build_schedule_baseline_facts_resolver(
        _AssignmentAPI(_slot("BL-1")),
        _ActivityAPI([_row("A1", "2026-02-20"), _row("A2", "2026-03-05")]),
    )

    facts = resolver(_Scope(), _Caller())
    assert set(facts) == set(BASELINE_FACT_KEYS)
    assert facts == {
        "assigned": True,
        "baseline_id": "BL-1",
        "finishes": {"A1": "2026-02-20", "A2": "2026-03-05"},
        "covered": ["A1", "A2"],
    }


def test_a_project_with_nothing_assigned_is_an_answer_not_a_failure():
    """``assigned: False`` is what lets the check report the analysis as unrun instead of scoring zero."""
    activities = _ActivityAPI([_row("A1")])
    resolver = build_schedule_baseline_facts_resolver(_AssignmentAPI(None), activities)

    assert resolver(_Scope(), _Caller()) == {
        "assigned": False,
        "baseline_id": None,
        "finishes": {},
        "covered": [],
    }
    # Nothing to look up, so no second read either: the seam does not guess which baseline to list.
    assert activities.calls == []


def test_a_slot_pointed_at_the_current_project_has_no_baseline_to_compare():
    """The Project Baseline field may name the live data (p6_baseline_assignment.py:51-53).

    Comparing a schedule with its own dates would report every activity on time, which is a cleaner
    answer than the project earned, so the current-project slot is treated as having no baseline.
    """
    activities = _ActivityAPI([_row("A1", "2026-02-20")])
    resolver = build_schedule_baseline_facts_resolver(
        _AssignmentAPI(_slot("CURRENT_PROJECT", kind="CURRENT_PROJECT")), activities
    )

    assert resolver(_Scope(), _Caller())["assigned"] is False
    assert activities.calls == []


def test_a_row_that_names_no_activity_or_no_finish_states_nothing():
    """A blank window would move the activity into the no-counterpart clause, so it is skipped."""
    resolver = build_schedule_baseline_facts_resolver(
        _AssignmentAPI(_slot("BL-1")),
        _ActivityAPI(
            [
                _row("   ", "2026-02-20"),
                _row("A2", None),
                _row("A3", ""),
                # Anything outside the documented dto shape is skipped rather than guessed at.
                "not-a-dto",
                None,
                {"activity_id": "A4"},
                # A window with a start but no finish cannot answer a finish-date question.
                {"activity_id": "A5", "planned_start": "2026-01-05", "planned_finish": None},
                # And this one can.
                _row("A6", "2026-04-01"),
            ]
        ),
    )

    assert resolver(_Scope(), _Caller())["finishes"] == {"A6": "2026-04-01"}
    # The rows without a window are still rows the baseline holds, which is the only thing the
    # "activities missing assigned baseline" analysis asks. Blank id names nothing, so it counts
    # for nothing on either side.
    assert resolver(_Scope(), _Caller())["covered"] == ["A2", "A3", "A4", "A5", "A6"]


def test_the_reads_carry_the_caller_s_authorization_and_the_assigned_id():
    """The seam is a caller of the APIs, never a holder of a connection."""
    assignments = _AssignmentAPI(_slot("  BL-7  "))
    activities = _ActivityAPI([_row("A1")])
    resolver = build_schedule_baseline_facts_resolver(assignments, activities)
    scope, caller = _Scope(), _Caller()

    facts = resolver(scope, caller)

    assert assignments.calls == [(scope, caller)]
    # The id is trimmed on the way to the second read, so a padded slot still finds its baseline.
    assert activities.calls == [(scope, "BL-7", caller)]
    assert facts["baseline_id"] == "BL-7"


def test_an_unreadable_baseline_raises_to_the_caller_that_can_report_it():
    """The seam does not swallow its own failure into "no baseline": that would be a wrong answer."""
    class _Broken:
        def list(self, scope, baseline_id, *, auth_context):
            raise RuntimeError("p6_baseline_activity is not reachable")

    resolver = build_schedule_baseline_facts_resolver(_AssignmentAPI(_slot("BL-1")), _Broken())
    with pytest.raises(RuntimeError):
        resolver(_Scope(), _Caller())


def test_a_response_that_states_no_rows_is_no_answer():
    """A list without ``activities`` is a contract change, and None is how the check hears it."""
    for payload in (None, {}, {"activities": None}, {"activities": "A1"}):
        resolver = build_schedule_baseline_facts_resolver(
            _AssignmentAPI(_slot("BL-1")), _ActivityAPI(payload)
        )
        assert resolver(_Scope(), _Caller()) is None


def test_a_baseline_captured_with_no_activity_rows_still_answers():
    """An empty window list is a real read of an empty baseline, not an unreadable one."""
    resolver = build_schedule_baseline_facts_resolver(
        _AssignmentAPI(_slot("BL-1")), _ActivityAPI([])
    )

    assert resolver(_Scope(), _Caller()) == {
        "assigned": True,
        "baseline_id": "BL-1",
        "finishes": {},
        "covered": [],
    }

