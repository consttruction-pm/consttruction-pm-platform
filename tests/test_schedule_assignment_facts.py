"""Unit 20 (SCH-004 / Help p. 124): the seam that turns assignment rows into check facts.

Help's "Resource / Cost - Activities that do not have an expense or a resource assigned"
(engineering-v26 pages.txt:34446-34453, printed p. 124 of 187) is the one Check Schedule analysis
whose facts are not in the calculation input, so the platform reads them from the two stores that
do hold them. These tests pin the read seam itself: the shapes it accepts, the rows it must refuse to
credit, and the fact that it goes through the authorized APIs with the caller's own authorization
rather than around them.

The fakes below answer with the dictionaries the real APIs build (`_assignment_dto` in
src/construction_pm/p6_resource_read_api.py:93-109 and `_dto` in
src/construction_pm/p6_expense_api.py:42-66), so a contract change on either side shows up here
instead of quietly turning the analysis into a zero.
"""

from __future__ import annotations

import pytest

from construction_pm.schedule_assignment_facts import build_schedule_assignment_facts_resolver


class _Scope:
    tenant_id = "T-1"
    project_id = "P-1"
    project_revision = 9


class _Caller:
    tenant_id = "T-1"
    project_id = "P-1"
    user_id = "user-1"


def _assignment(activity_id, resource_id=None, role_id=None, **extra):
    return {
        "kind": "resource_assignment",
        "assignment": {
            "activity_id": activity_id,
            "resource_id": resource_id,
            "role_id": role_id,
            **extra,
        },
    }


def _expense(activity_id=None, wbs_id=None, **extra):
    return {"kind": "p6_expense", "expense": {"activity_id": activity_id, "wbs_id": wbs_id, **extra}}


class _ResourceReadAPI:
    def __init__(self, items):
        self._items = items
        self.calls = []

    def list_assignments(self, scope, *, auth_context, **filters):
        self.calls.append((scope, auth_context))
        return tuple(self._items)


class _ExpenseAPI:
    def __init__(self, items):
        self._items = items
        self.calls = []

    def list(self, scope, *, auth_context, **filters):
        self.calls.append((scope, auth_context))
        return tuple(self._items)


def test_the_seam_refuses_to_answer_with_only_half_of_the_facts():
    """A composition that cannot read one store gets no resolver, so the analysis says it did not run.

    Half the answer is worse than none: with only the resource read, every activity assigned through
    an expense would be reported as unassigned.
    """
    resources = _ResourceReadAPI([])
    expenses = _ExpenseAPI([])
    assert build_schedule_assignment_facts_resolver(None, expenses) is None
    assert build_schedule_assignment_facts_resolver(resources, None) is None
    assert build_schedule_assignment_facts_resolver(None, None) is None


def test_an_activity_is_credited_by_any_kind_of_assignment():
    resolver = build_schedule_assignment_facts_resolver(
        _ResourceReadAPI(
            [
                # One row can carry a resource, a role, or both; each named kind counts once.
                _assignment("A1", resource_id="R-1", role_id="ROLE-1"),
                _assignment("A2", role_id="ROLE-2"),
            ]
        ),
        _ExpenseAPI([_expense(activity_id="A3", expense_id="E-1")]),
    )

    assert resolver(_Scope(), _Caller()) == {
        "A1": {"resource_count": 1, "role_count": 1, "expense_count": 0},
        "A2": {"resource_count": 0, "role_count": 1, "expense_count": 0},
        "A3": {"resource_count": 0, "role_count": 0, "expense_count": 1},
    }


def test_two_assignments_do_not_make_an_activity_twice_as_assigned_as_one():
    """The pass rule is a threshold of one, so the report counts kinds rather than weighting them."""
    resolver = build_schedule_assignment_facts_resolver(
        _ResourceReadAPI(
            [_assignment("A1", resource_id="R-1"), _assignment("A1", resource_id="R-2")]
        ),
        _ExpenseAPI([]),
    )

    # The counts are what the read saw, and the check layer only asks whether any of them is nonzero.
    assert resolver(_Scope(), _Caller()) == {
        "A1": {"resource_count": 2, "role_count": 0, "expense_count": 0}
    }


def test_a_row_that_names_no_activity_or_no_kind_assigns_nothing():
    resolver = build_schedule_assignment_facts_resolver(
        _ResourceReadAPI(
            [
                # An assignment with neither a resource nor a role is not an assignment.
                _assignment("A1"),
                # An id of only whitespace is the same as no id.
                _assignment("   ", resource_id="R-1"),
                # A resource assigned to no activity cannot answer an activity-level question.
                _assignment(None, resource_id="R-1"),
                # Anything that is not the documented dto shape is skipped, not guessed at.
                "not-a-dto",
                {"assignment": None},
            ]
        ),
        _ExpenseAPI(
            [
                # An expense booked to the WBS is not an expense assigned to an activity.
                _expense(wbs_id="WBS-1", expense_id="E-1"),
                _expense(expense_id="E-2"),
                {"expense": "not-a-dto"},
                None,
            ]
        ),
    )

    assert resolver(_Scope(), _Caller()) == {}


def test_costs_never_enter_the_answer():
    """Help passes an activity "regardless of whether any costs have been assigned", so price is out."""
    resolver = build_schedule_assignment_facts_resolver(
        _ResourceReadAPI(
            [_assignment("A1", resource_id="R-1", planned_cost="0", actual_cost="0", remaining_cost="0")]
        ),
        _ExpenseAPI([_expense(activity_id="A2", planned_cost="12500.00")]),
    )

    facts = resolver(_Scope(), _Caller())
    assert all(set(entry) == {"resource_count", "role_count", "expense_count"} for entry in facts.values())
    # A zero-cost resource still credits the activity, and a priced expense still counts once.
    assert facts["A1"]["resource_count"] == 1
    assert facts["A2"]["expense_count"] == 1


def test_the_read_carries_the_caller_s_authorization_and_no_bypass():
    """The seam is a caller of the APIs, never a holder of a connection."""
    resources = _ResourceReadAPI([_assignment("A1", resource_id="R-1")])
    expenses = _ExpenseAPI([])
    resolver = build_schedule_assignment_facts_resolver(resources, expenses)
    scope, caller = _Scope(), _Caller()

    resolver(scope, caller)

    assert resources.calls == [(scope, caller)]
    assert expenses.calls == [(scope, caller)]


def test_an_unreadable_store_raises_to_the_caller_that_can_report_it():
    """The seam does not swallow its own failure into an empty answer; the schedule query does that."""
    class _Broken:
        def list_assignments(self, scope, *, auth_context, **filters):
            raise RuntimeError("p6_resource_assignment is not reachable")

    resolver = build_schedule_assignment_facts_resolver(_Broken(), _ExpenseAPI([]))
    with pytest.raises(RuntimeError):
        resolver(_Scope(), _Caller())
