"""Help v26's expense cost identities, kept in one place (COST-001).

Help describes the Activity Details *Expenses* tab at
``docs/reference/help/engineering-v26/pages.txt:40206-40246`` (printed
"Page 23 of 79", whose footer sits at ``pages.txt:40217``; the Chapter 16
banner follows at ``pages.txt:40218``). Four of its bullets are arithmetic or
storage, not layout:

* "Remaining Cost: Lists the remaining cost for each of the selected
  activity's expenses. (Remaining Cost = Budgeted or Planned Cost - Actual
  Cost) To change an expense's remaining cost, double-click it."
  (``pages.txt:40234-40236``)
* "At Completion Cost: Lists the at completion cost for each of the selected
  activity's expenses. (At Completion Cost = Remaining Cost + Actual Cost) To
  change an expense's at complete cost, double-click it."
  (``pages.txt:40237-40239``)
* "Vendor: Lists the business or organization to which each of the selected
  activity's expenses are payable. To change a vendor, double-click it."
  (``pages.txt:40240-40241``)
* "Auto Compute Actuals: Indicates if an expense's actual cost is
  automatically calculated according to the selected activity's completion
  percentage. To auto compute an expense, mark the appropriate checkbox."
  (``pages.txt:40242-40244``)

Before this module the platform stored whatever three amounts a caller sent,
related none of them, and had no vendor or auto-compute field at all; the
Activity Details tab therefore rendered a literal em dash in exactly those
three Help columns (``apps/web/src/workspace-activity-details.ts:1229-1231``,
whose own hint said "the cost record does not store them").

Reading of Help taken here, stated rather than hidden:

* Help gives the remaining formula *and* invites an edit of remaining in the
  same bullet. An explicit value is therefore kept as the user's override and
  the formula only fills the gap: :func:`resolved_remaining_cost` derives
  remaining when it was never supplied. Nothing here rewrites a number a user
  actually entered.
* At completion is published as the sum Help names (derived at read, never
  stored) so it cannot contradict its own equation. Help also invites editing
  it, which in the reference product back-solves remaining; CUBI has no stored
  rule for that solve, so the edit is not offered and the derivation stands.
* "automatically calculated according to the ... completion percentage" needs
  the activity's percentage, which the expense register does not carry. The
  earned-value projection is the one seam that already resolves it, so
  :func:`resolve_expense_costs` is called there with the activity's effective
  percentage; the register keeps storing the checkbox plus the entered actual.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

HELP_EXPENSE_TAB_CITATION = "docs/reference/help/engineering-v26/pages.txt:40206-40246"
HELP_REMAINING_COST_CITATION = "docs/reference/help/engineering-v26/pages.txt:40234-40236"
HELP_AT_COMPLETION_COST_CITATION = "docs/reference/help/engineering-v26/pages.txt:40237-40239"
HELP_VENDOR_CITATION = "docs/reference/help/engineering-v26/pages.txt:40240-40241"
HELP_AUTO_COMPUTE_ACTUALS_CITATION = "docs/reference/help/engineering-v26/pages.txt:40242-40244"

#: Amounts the platform stores for an expense are two-decimal facts.
MONEY_QUANTUM = Decimal("0.01")

__all__ = [
    "HELP_AT_COMPLETION_COST_CITATION",
    "HELP_AUTO_COMPUTE_ACTUALS_CITATION",
    "HELP_EXPENSE_TAB_CITATION",
    "HELP_REMAINING_COST_CITATION",
    "HELP_VENDOR_CITATION",
    "MONEY_QUANTUM",
    "ExpenseCosts",
    "auto_computed_actual_cost",
    "resolved_at_completion_cost",
    "resolved_remaining_cost",
    "resolve_expense_costs",
]


def resolved_remaining_cost(
    *,
    planned_cost: Decimal | None,
    actual_cost: Decimal | None,
    remaining_cost: Decimal | None,
) -> Decimal | None:
    """Help's "Remaining Cost = Budgeted or Planned Cost - Actual Cost".

    A supplied remaining value is a user override and is returned untouched,
    because the same Help bullet ends "To change an expense's remaining cost,
    double-click it". The formula only fills a value that was never given, and
    it needs both of its operands to work from: with no planned figure, or with
    no actual figure yet recorded, the subtraction has no second term and
    nothing is invented. Reading a blank actual as zero would also contradict
    :func:`resolved_at_completion_cost`, which treats a missing half as unknown,
    and it would write a number into a stored column the user left empty - the
    live Postgres acceptance row asserts `remaining_cost IS NULL` for exactly
    that expense (`tests/integration/test_cubi_database_operationalization_postgres_live.py`).
    """

    if remaining_cost is not None:
        return remaining_cost
    if planned_cost is None or actual_cost is None:
        return None
    return planned_cost - actual_cost


def resolved_at_completion_cost(
    *,
    remaining_cost: Decimal | None,
    actual_cost: Decimal | None,
) -> Decimal | None:
    """Help's "At Completion Cost = Remaining Cost + Actual Cost".

    Both halves must be known: a missing remaining or actual is an unknown, not
    a zero, and silently reading it as zero would publish an at-completion
    figure the user never supported.
    """

    if remaining_cost is None or actual_cost is None:
        return None
    return remaining_cost + actual_cost


def auto_computed_actual_cost(
    *,
    planned_cost: Decimal | None,
    percent_complete: Decimal | None,
) -> Decimal | None:
    """Help's automatic actual: the planned cost times the activity percentage.

    Returns ``None`` when either half is unknown so the caller keeps the stored
    actual instead of publishing a computed zero for an unfinished record.
    """

    if planned_cost is None or percent_complete is None:
        return None
    return (planned_cost * percent_complete / Decimal("100")).quantize(
        MONEY_QUANTUM, rounding=ROUND_HALF_UP
    )


@dataclass(frozen=True)
class ExpenseCosts:
    """The three amounts Help lists for one expense, after its rules apply."""

    actual_cost: Decimal | None
    remaining_cost: Decimal | None
    at_completion_cost: Decimal | None
    auto_compute_actuals: bool = False
    auto_computed: bool = False


def resolve_expense_costs(
    *,
    planned_cost: Decimal | None = None,
    actual_cost: Decimal | None = None,
    remaining_cost: Decimal | None = None,
    auto_compute_actuals: bool = False,
    percent_complete: Decimal | None = None,
) -> ExpenseCosts:
    """Apply Help's expense rules to one expense's stored amounts.

    With ``auto_compute_actuals`` and both the planned cost and the activity's
    completion percentage available, the actual cost is the computed one and
    remaining follows Help's subtraction, because a stored override would
    contradict the checkbox the user marked. Otherwise the stored actual stands
    and remaining is only filled when absent. At completion is always the sum.
    """

    computed = (
        auto_computed_actual_cost(
            planned_cost=planned_cost, percent_complete=percent_complete
        )
        if auto_compute_actuals
        else None
    )
    if computed is not None:
        actual = computed
        remaining = None if planned_cost is None else planned_cost - computed
        return ExpenseCosts(
            actual_cost=actual,
            remaining_cost=remaining,
            at_completion_cost=resolved_at_completion_cost(
                remaining_cost=remaining, actual_cost=actual
            ),
            auto_compute_actuals=True,
            auto_computed=True,
        )
    remaining = resolved_remaining_cost(
        planned_cost=planned_cost, actual_cost=actual_cost, remaining_cost=remaining_cost
    )
    return ExpenseCosts(
        actual_cost=actual_cost,
        remaining_cost=remaining,
        at_completion_cost=resolved_at_completion_cost(
            remaining_cost=remaining, actual_cost=actual_cost
        ),
        auto_compute_actuals=bool(auto_compute_actuals),
        auto_computed=False,
    )
