"""Application boundary: assigned resources, roles and expenses -> Resource / Cost check facts.

Help's Check Schedule asks for "the percentage of activities that have not been assigned
at least one resource, role, or expenses" (engineering-v26 pages.txt:34446-34453, printed p. 124 of
187). An immutable schedule snapshot carries activities, relationships, constraints and calendars, and
deliberately not the assignment tables, so answering that question needs a read outside the snapshot.

Rules are deliberately strict:

* the read goes through the authorized resource and expense APIs, the same ``PROJECT_READ`` boundary
  every other assignment read uses - this module never opens a connection or writes SQL;
* only counts leave here. Costs belong to another analysis, and the book says an activity passes "the
  test" on an assignment "regardless of whether any costs have been assigned" to it, so a price is
  never part of this answer;
* an activity nothing is assigned to is reported by absence, and the schedule query's own read of the
  snapshot turns that absence into an explicit zero. A caller that cannot read one of the two tables
  gets no resolver at all, which the check layer reports as an analysis that did not run rather than a
  project in which nothing is assigned anywhere.
"""

from __future__ import annotations

from typing import Callable, Final, Mapping

from .backend_p0.models import BackendScope
from .application.authorization import AuthorizationContext
from .p6_expense_api import P6ExpenseAPI
from .p6_resource_read_api import P6ResourceReadAPI
from .scheduling.schedule_checks import ASSIGNMENT_COUNT_KEYS

#: A seam the schedule query provider calls per answered query: scope plus authorized caller in,
#: per-activity assignment counts out. Activities with nothing assigned are simply not named.
AssignmentFactsResolver = Callable[
    [BackendScope, AuthorizationContext], Mapping[str, Mapping[str, int]]
]


def _counted(value: object) -> str:
    """The trimmed identity an assignment row names, or an empty string when it names nothing."""
    return "" if value is None else str(value).strip()


def build_schedule_assignment_facts_resolver(
    resource_read_api: P6ResourceReadAPI | None,
    expense_api: P6ExpenseAPI | None,
) -> AssignmentFactsResolver | None:
    """Bind the two authorized reads into one Resource / Cost fact seam, or refuse to half-answer.

    Both stores are needed for the same reason: Help credits an activity on a resource, a role or an
    expense, so a composition that can read only one of them would report activities assigned the other
    way as failures. ``None`` is therefore the honest return when either side is unwired, and the
    caller reports the analysis as unrun instead of a schedule full of unassigned work.
    """
    if resource_read_api is None or expense_api is None:
        return None

    def resolve(
        scope: BackendScope, auth_context: AuthorizationContext
    ) -> Mapping[str, Mapping[str, int]]:
        facts: dict[str, dict[str, int]] = {}

        def counts_for(activity_id: str) -> dict[str, int]:
            return facts.setdefault(
                activity_id, dict.fromkeys(ASSIGNMENT_COUNT_KEYS, 0)
            )

        for item in resource_read_api.list_assignments(scope, auth_context=auth_context):
            assignment = item.get("assignment") if isinstance(item, dict) else None
            if not isinstance(assignment, dict):
                continue
            activity_id = _counted(assignment.get("activity_id"))
            if not activity_id:
                continue
            # A row books a resource, a role, or both. One that names neither assigns nothing, so it
            # must not credit the activity - and must not silently drop it either, which is why the
            # entry is created only once a kind is actually named.
            if _counted(assignment.get("resource_id")):
                counts_for(activity_id)["resource_count"] += 1
            if _counted(assignment.get("role_id")):
                counts_for(activity_id)["role_count"] += 1

        for item in expense_api.list(scope, auth_context=auth_context):
            expense = item.get("expense") if isinstance(item, dict) else None
            if not isinstance(expense, dict):
                continue
            activity_id = _counted(expense.get("activity_id"))
            if not activity_id:
                continue
            # An expense booked to the WBS rather than to an activity is not an assignment to that
            # activity: the analysis counts what the activity itself carries.
            counts_for(activity_id)["expense_count"] += 1

        return facts

    return resolve


__all__ = ["ASSIGNMENT_COUNT_KEYS", "AssignmentFactsResolver", "build_schedule_assignment_facts_resolver"]
