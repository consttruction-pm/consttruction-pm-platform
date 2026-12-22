"""Unit 14 (COST-003): Help's monthly Spending Plan tab and the figures it feeds.

Every expectation here is a quoted clause of G57535-02, cited by its line in
``docs/reference/help/engineering-v26/pages.txt`` (latin-1, 43,090 lines) with the printed page
taken from the nearest following ``Page N of M`` footer:

* ``:42221-42235`` (printed p. 62 of 79, footer at ``:42241``) - the Spending Plan tab of Project
  Details, whose columns are Date, Spending Plan, Spending Plan Tally, Undistributed Current
  Variance, Benefit Plan, Benefit Plan Tally, Benefit Variance, and whose date range "spans three
  months before a project starts to four years after the project start date".
* ``:39663-39682`` (printed p. 13 of 79, footer at ``:39693``) - the Budget Summary tab, "All
  fields on this tab are calculated from values entered in the Budget Log and Spending Plan tab",
  with the eight equations the tests below measure.
* ``:14373-14375`` and ``:14485-14489`` (printed pp. 1 and 3 of 61) - the same plan stated as
  monthly spending: "You can record monthly spending of budgeted funds, track the current and
  undistributed variance amounts", "Type total expenditures for each month in the Spending Plan
  column".

The four fields that need a tally are asserted ``None``, not ``Decimal("0")``: a tally is the rollup
of the projects below a selected EPS node, and CUBI groups projects by Business Domain with no
hierarchy (``application/project_lifecycle.py:87-91``).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.budget_application import BudgetApplicationService
from construction_pm.budget_persistence import (
    BudgetChange,
    BudgetLine,
    BudgetPersistenceError,
    BudgetRevisionConflict,
    FundingSource,
    SQLiteBudgetStore,
    SpendingPlanEntry,
    SPENDING_PLAN_MONTH_COUNT,
    spending_audit_id,
    spending_plan_window,
)

NOW = datetime(2026, 11, 12, 11, 0, tzinfo=timezone.utc)
START = "2026-03-17"


def context(role: str = "planner", *, tenant: str = "T-1", project: str = "P-1", user: str = "u-1"):
    return AuthorizationContext(tenant, project, user, frozenset({role}))


def service() -> tuple[BudgetApplicationService, SQLiteBudgetStore]:
    store = SQLiteBudgetStore(sqlite3.connect(":memory:"))
    store.initialize()
    return (
        BudgetApplicationService(store, default_project_policy(), SQLiteTransactionManager(store.connection)),
        store,
    )


def entry(**changes: object) -> SpendingPlanEntry:
    values = {
        "tenant_id": "T-1",
        "project_id": "P-1",
        "currency": "USD",
        "month": "2026-03",
        "spending_amount": Decimal("1000.00"),
        "benefit_amount": Decimal("0.00"),
    }
    values.update(changes)
    return SpendingPlanEntry(**values)  # type: ignore[arg-type]


def plan(svc: BudgetApplicationService, month: str, spending: str, benefit: str = "0.00", *, revision: int = 0):
    return svc.set_spending(
        entry=entry(month=month, spending_amount=Decimal(spending), benefit_amount=Decimal(benefit)),
        expected_revision=revision,
        project_start_date=START,
        context=context(),
        actor_id="u-1",
        occurred_at=NOW,
    )


# -- the window -----------------------------------------------------------
def test_window_is_fifty_two_inclusive_months_anchored_on_the_start_month() -> None:
    """Help's span both ways: three months before the start, four years after, start included."""
    window = spending_plan_window(START)
    assert len(window) == SPENDING_PLAN_MONTH_COUNT == 52
    assert window[0] == "2025-12"          # three months before 2026-03
    assert window[3] == "2026-03"          # the month the project starts in is a column
    assert window[-1] == "2030-03"         # four years after it
    assert len(set(window)) == 52


def test_window_rolls_over_the_year_in_both_directions() -> None:
    window = spending_plan_window("2026-12-01")
    assert (window[0], window[-1]) == ("2026-09", "2030-12")
    january = spending_plan_window("2027-01-31")
    assert (january[0], january[-1]) == ("2026-10", "2031-01")


def test_window_refuses_a_project_without_a_start_date_instead_of_guessing() -> None:
    """Anchoring on today would move the grid every time the tab was opened."""
    for missing in (None, "", "   "):
        with pytest.raises(BudgetPersistenceError, match="SPENDING_PLAN_PROJECT_START_UNSET"):
            spending_plan_window(missing)
    with pytest.raises(BudgetPersistenceError, match="INVALID_PROJECT_START_DATE"):
        spending_plan_window("17/03/2026")


# -- the stored cells -----------------------------------------------------
def test_store_records_a_month_and_revises_it_under_its_own_revision() -> None:
    _, store = service()
    created = store.put_spending(
        entry(), expected_revision=0, actor_id="u-1", occurred_at=NOW
    )
    assert created.revision == 1
    assert store.get_spending("T-1", "P-1", "USD", "2026-03").entry.spending_amount == Decimal("1000.00")

    again = store.put_spending(
        entry(spending_amount=Decimal("1200.00"), benefit_amount=Decimal("50.00")),
        expected_revision=1,
        actor_id="u-1",
        occurred_at=NOW,
        audit_reason="Second estimate",
    )
    assert again.revision == 2
    read = store.get_spending("T-1", "P-1", "USD", "2026-03")
    assert (read.entry.spending_amount, read.entry.benefit_amount) == (
        Decimal("1200.00"), Decimal("50.00"),
    )
    history = store.spending_history("T-1", "P-1", "USD", "2026-03")
    assert [item.event_type for item in history] == ["created", "updated"]
    assert history[1].reason == "Second estimate"
    assert all(item.entity_id == spending_audit_id("USD", "2026-03") for item in history)


def test_store_refuses_a_stale_revision_and_a_claim_that_the_cell_was_empty() -> None:
    _, store = service()
    store.put_spending(entry(), expected_revision=0, actor_id="u-1", occurred_at=NOW)
    with pytest.raises(BudgetRevisionConflict):
        store.put_spending(entry(spending_amount=Decimal("1.00")), expected_revision=0,
                           actor_id="u-1", occurred_at=NOW)
    # The mirror case: typing into a month the client believes is blank, but which is not.
    with pytest.raises(BudgetRevisionConflict):
        store.put_spending(entry(month="2026-04"), expected_revision=3, actor_id="u-1", occurred_at=NOW)


def test_store_isolates_currencies_and_months_and_keeps_both_amounts_distinct() -> None:
    _, store = service()
    store.put_spending(entry(), expected_revision=0, actor_id="u-1", occurred_at=NOW)
    store.put_spending(entry(currency="EUR", spending_amount=Decimal("900.00")),
                       expected_revision=0, actor_id="u-1", occurred_at=NOW)
    store.put_spending(entry(month="2026-04", spending_amount=Decimal("2000.00")),
                       expected_revision=0, actor_id="u-1", occurred_at=NOW)
    assert [item.entry.month for item in store.list_spending("T-1", "P-1", currency="USD")] == [
        "2026-03", "2026-04",
    ]
    assert [item.entry.currency for item in store.list_spending("T-1", "P-1")] == [
        "EUR", "USD", "USD",
    ]
    assert store.list_spending("T-1", "P-1") == tuple(
        sorted(store.list_spending("T-1", "P-1"), key=lambda item: (item.entry.currency, item.entry.month))
    )


def test_entry_validation_rejects_a_malformed_month_a_bad_currency_and_a_sub_cent_amount() -> None:
    with pytest.raises(BudgetPersistenceError, match="INVALID_SPENDING_PLAN_MONTH"):
        entry(month="2026-3").validate()
    with pytest.raises(BudgetPersistenceError, match="INVALID_SPENDING_PLAN_MONTH"):
        entry(month="2026-13").validate()
    with pytest.raises(BudgetPersistenceError, match="INVALID_BUDGET_CURRENCY"):
        entry(currency="us").validate()
    with pytest.raises(BudgetPersistenceError, match="INVALID_SPENDING_PLAN_AMOUNT"):
        entry(spending_amount=Decimal("1.001")).validate()
    with pytest.raises(BudgetPersistenceError, match="INVALID_BENEFIT_PLAN_AMOUNT"):
        entry(benefit_amount=Decimal("0.005")).validate()
    # A cell typed with one decimal is stored at cent precision, exactly as every other amount in
    # this register is: the field's own value is unchanged, only its text is normalised.
    loose = entry(benefit_amount=Decimal("0.5"))
    loose.validate()
    assert loose.as_dict()["benefit_amount"] == "0.50"
    # Help states no sign rule for either column (:42225, :42230), and its only stated arithmetic
    # is a sum, so a downward correction stays expressible.
    entry(spending_amount=Decimal("-250.00")).validate()


# -- the tab as the application serves it ---------------------------------
def test_read_returns_helps_columns_with_blanks_before_anything_is_typed() -> None:
    svc, _ = service()
    svc.create_line(line(), idempotency_key="l-1", context=context(), actor_id="u-1", occurred_at=NOW)
    rows = svc.spending_plan(
        tenant_id="T-1", project_id="P-1", context=context(),
        project_start_date=START, currency="USD",
    )
    assert len(rows) == 52
    assert rows[3].month == "2026-03"
    assert all(row.spending_amount is None and row.revision == 0 for row in rows)

    typed = plan(svc, "2026-03", "1000.00", "50.00")
    assert (typed.revision, typed.spending_amount) == (1, Decimal("1000.00"))
    after = svc.spending_plan(
        tenant_id="T-1", project_id="P-1", context=context(),
        project_start_date=START, currency="USD",
    )
    assert after[3].spending_amount == Decimal("1000.00")
    assert after[3].benefit_amount == Decimal("50.00")
    assert after[4].spending_amount is None      # a column never typed stays blank


def test_a_month_outside_helps_window_and_an_unknown_currency_are_refused() -> None:
    svc, _ = service()
    svc.create_line(line(), idempotency_key="l-1", context=context(), actor_id="u-1", occurred_at=NOW)
    with pytest.raises(ValueError, match="SPENDING_PLAN_MONTH_OUTSIDE_HELP_WINDOW"):
        plan(svc, "2030-04", "100.00")          # one column past the last
    with pytest.raises(ValueError, match="SPENDING_PLAN_MONTH_OUTSIDE_HELP_WINDOW"):
        plan(svc, "2025-11", "100.00")          # one column before the first
    with pytest.raises(ValueError, match="SPENDING_PLAN_CURRENCY_UNKNOWN"):
        svc.set_spending(
            entry=entry(currency="EUR"), expected_revision=0, project_start_date=START,
            context=context(), actor_id="u-1", occurred_at=NOW,
        )
    with pytest.raises(BudgetPersistenceError, match="SPENDING_PLAN_PROJECT_START_UNSET"):
        svc.set_spending(
            entry=entry(), expected_revision=0, project_start_date=None,
            context=context(), actor_id="u-1", occurred_at=NOW,
        )
    assert svc.store.list_spending("T-1", "P-1") == ()


def test_reading_the_plan_needs_read_and_writing_it_needs_write_scope() -> None:
    svc, _ = service()
    svc.create_line(line(), idempotency_key="l-1", context=context(), actor_id="u-1", occurred_at=NOW)
    with pytest.raises(ValueError, match="BUDGET_CROSS_SCOPE_ACCESS"):
        svc.spending_plan(
            tenant_id="T-1", project_id="P-2", context=context(),
            project_start_date=START, currency="USD",
        )
    with pytest.raises(ValueError, match="BUDGET_CROSS_SCOPE_ACCESS"):
        svc.set_spending(
            entry=entry(project_id="P-2"), expected_revision=0, project_start_date=START,
            context=context(), actor_id="u-1", occurred_at=NOW,
        )


# -- the Budget Summary equations -----------------------------------------
def line(**changes: object) -> BudgetLine:
    values = {
        "tenant_id": "T-1",
        "project_id": "P-1",
        "budget_line_id": "BL-1",
        "description": "Concrete works",
        "currency": "USD",
        "original_amount": Decimal("1000.00"),
        "cost_account_id": "CA-1",
    }
    values.update(changes)
    return BudgetLine(**values)  # type: ignore[arg-type]


def summary_row(svc: BudgetApplicationService, currency: str = "USD"):
    rows = svc.summary(tenant_id="T-1", project_id="P-1", context=context())
    return next(row for row in rows if row.currency == currency)


def test_equations_one_four_five_and_benefit_total_on_a_worked_set_of_months() -> None:
    """Help's four computable equations, on amounts that separate each of them."""
    svc, _ = service()
    svc.create_line(line(original_amount=Decimal("100000.00")), idempotency_key="l-1",
                    context=context(), actor_id="u-1", occurred_at=NOW)
    svc.create_change(BudgetChange("T-1", "P-1", "BL-1", "BC-1", Decimal("5000.00"), "Approved add"),
                      context=context(), actor_id="u-1", occurred_at=NOW)
    svc.create_change(BudgetChange("T-1", "P-1", "BL-1", "BC-2", Decimal("25000.00"), "Awaiting"),
                      context=context(), actor_id="u-1", occurred_at=NOW)
    svc.transition_change(tenant_id="T-1", project_id="P-1", change_id="BC-1", status="approved",
                          expected_revision=1, context=context("project_admin"), actor_id="u-1",
                          occurred_at=NOW)

    plan(svc, "2026-03", "40000.00", "1000.00")
    plan(svc, "2026-04", "60000.00", "2000.00")
    plan(svc, "2027-03", "10000.00", "500.00")

    row = summary_row(svc)
    # :39668 "Current Budget: Original budget plus approved budgets." - pending is not counted.
    assert row.current_budget == Decimal("105000.00")
    assert row.pending_changes == Decimal("25000.00")
    # :39676 "Total Spending Plan: Sum of the monthly spending plan."
    assert row.total_spending_plan == Decimal("110000.00")
    # :39673 "Current Variance: Current budget minus the total spending plan." - overspent here.
    assert row.current_variance == Decimal("-5000.00")
    # :39681 "Total Benefit Plan: Sum of the monthly benefit plan."
    assert row.total_benefit_plan == Decimal("3500.00")
    # A third of the plan sits outside the start year, which is what the 52-column window is for.
    assert row.funding_balance == Decimal("105000.00")


def test_the_tally_fields_are_null_because_cubi_has_no_eps_node_to_sum() -> None:
    """:39669-39670, :39677-39678, :39682 and :42234-42235 all take a tally as an operand."""
    svc, _ = service()
    svc.create_line(line(), idempotency_key="l-1", context=context(), actor_id="u-1", occurred_at=NOW)
    plan(svc, "2026-03", "700.00", "70.00")
    row = summary_row(svc)
    assert row.total_spending_plan == Decimal("700.00")
    assert (
        row.distributed_current_budget,
        row.unallocated_budget,
        row.total_spending_plan_tally,
        row.undistributed_current_variance,
        row.total_benefit_plan_tally,
        row.benefit_variance,
    ) == (None, None, None, None, None, None)


def test_an_empty_tab_adds_up_to_zero_and_a_zero_variance_against_no_budget() -> None:
    """A project with funding but no lines and no plan is not a failure to compute."""
    svc, _ = service()
    svc.create_funding(FundingSource("T-1", "P-1", "FS-1", "Owner equity", "internal", "USD",
                                     Decimal("400.00")), idempotency_key="f-1", context=context(),
                       actor_id="u-1", occurred_at=NOW)
    row = summary_row(svc)
    assert row.total_spending_plan == Decimal("0.00")
    assert row.current_variance == Decimal("0.00")
    assert row.funding_balance == Decimal("-400.00")


def test_a_zeroed_cell_and_an_untouched_cell_sum_alike_but_stay_distinguishable() -> None:
    """The tab sums columns, so 0.00 changes no figure; the blank/typed difference is display."""
    svc, _ = service()
    svc.create_line(line(), idempotency_key="l-1", context=context(), actor_id="u-1", occurred_at=NOW)
    plan(svc, "2026-03", "1000.00")
    plan(svc, "2026-04", "0.00", revision=0)
    assert summary_row(svc).total_spending_plan == Decimal("1000.00")
    rows = svc.spending_plan(
        tenant_id="T-1", project_id="P-1", context=context(),
        project_start_date=START, currency="USD",
    )
    typed = {row.month: row for row in rows if row.revision}
    assert set(typed) == {"2026-03", "2026-04"}
    assert typed["2026-04"].spending_amount == Decimal("0.00")
