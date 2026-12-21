"""Help v26's expense cost identities, vendor and auto-compute flag (COST-001).

Help's Activity Details *Expenses* tab (docs/reference/help/engineering-v26/pages.txt:40206-40246,
printed "Page 23 of 79", whose footer sits at pages.txt:40217) states four rules the
platform did not obey:

* "Remaining Cost = Budgeted or Planned Cost - Actual Cost" (pages.txt:40234-40236)
* "At Completion Cost = Remaining Cost + Actual Cost" (pages.txt:40237-40239)
* "Vendor: Lists the business or organization to which each of the selected
  activity's expenses are payable." (pages.txt:40240-40241)
* "Auto Compute Actuals: Indicates if an expense's actual cost is automatically
  calculated according to the selected activity's completion percentage."
  (pages.txt:40242-40244)

Every leg runs the rule through the code the product runs, and each carries the
control that shows the rule is what decided the answer: an entered remaining cost
stays an override, a missing planned cost invents nothing, and an unmarked expense
keeps its stored actual.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from construction_pm.activity_master_repository import ActivityMaster
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.cost_expense_store import P6ExpenseCostStore
from construction_pm.cost_persistence import CostPersistenceError, Expense, SQLiteCostStore
from construction_pm.p6_baseline_activity_repository import P6BaselineActivity
from construction_pm.p6_earned_value_read_model import (
    P6EarnedValueReadModelError,
    P6EarnedValueReadModelService,
)
from construction_pm.p6_expense_api import P6ExpenseAPI
from construction_pm.p6_expense_cost import (
    HELP_AT_COMPLETION_COST_CITATION,
    HELP_AUTO_COMPUTE_ACTUALS_CITATION,
    HELP_EXPENSE_TAB_CITATION,
    HELP_REMAINING_COST_CITATION,
    HELP_VENDOR_CITATION,
    auto_computed_actual_cost,
    resolved_at_completion_cost,
    resolved_remaining_cost,
    resolve_expense_costs,
)
from construction_pm.p6_expense_repository import (
    P6Expense,
    P6ExpenseApplicationService,
    P6ExpensePersistenceError,
    SQLiteP6ExpenseRepository,
)
from construction_pm.p6_field_registry import field_catalog, get_field, validate_catalog
from construction_pm.scheduling.activity import ActivityStatus
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.evm_source import EVM_TECHNIQUE_ACTIVITY_PERCENT_COMPLETE
from construction_pm.scheduling.time_duration import DurationUnit

SCOPE = BackendScope("tenant-a", "project-a", 1)
AUTH = AuthorizationContext("tenant-a", "project-a", "user-1", frozenset({"planner"}))
NOW = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)


def _expense(**overrides) -> P6Expense:
    values: dict[str, object] = {
        "scope": SCOPE,
        "expense_id": "e-1",
        "name": "Temporary facilities",
        "category": "SITE",
        "activity_id": "a-1",
        "wbs_id": "wbs-1",
        "expense_date": "2026-09-15",
        "planned_cost": Decimal("1000.00"),
        "actual_cost": Decimal("400.25"),
        "remaining_cost": Decimal("599.75"),
        "currency": "USD",
        "note": "stored",
    }
    values.update(overrides)
    return P6Expense(**values)  # type: ignore[arg-type]


# ------------------------------------------------------ Help's identities ----


def test_remaining_cost_fills_from_help_subtraction_only_when_absent():
    assert resolved_remaining_cost(
        planned_cost=Decimal("1000.00"), actual_cost=Decimal("400.25"), remaining_cost=None
    ) == Decimal("599.75")
    # A blank actual is an unknown, not a zero: writing planned here would put a
    # number into a stored column the user never filled, and the live Postgres
    # acceptance row asserts NULL for exactly this expense.
    assert resolved_remaining_cost(
        planned_cost=Decimal("1000.00"), actual_cost=None, remaining_cost=None
    ) is None
    # The same Help bullet ends "To change an expense's remaining cost,
    # double-click it", so a value the user entered is never recomputed away.
    assert resolved_remaining_cost(
        planned_cost=Decimal("1000.00"),
        actual_cost=Decimal("400.25"),
        remaining_cost=Decimal("0.00"),
    ) == Decimal("0.00")


def test_missing_planned_cost_invents_no_remaining_cost():
    assert resolved_remaining_cost(
        planned_cost=None, actual_cost=Decimal("400.25"), remaining_cost=None
    ) is None


def test_at_completion_cost_is_helps_sum_and_unknown_until_both_halves_are_known():
    assert resolved_at_completion_cost(
        remaining_cost=Decimal("599.75"), actual_cost=Decimal("400.25")
    ) == Decimal("1000.00")
    assert resolved_at_completion_cost(remaining_cost=None, actual_cost=Decimal("400.25")) is None
    assert resolved_at_completion_cost(remaining_cost=Decimal("599.75"), actual_cost=None) is None


def test_auto_computed_actual_scales_planned_by_percentage_and_rounds_half_up():
    assert auto_computed_actual_cost(
        planned_cost=Decimal("1000.00"), percent_complete=Decimal("40")
    ) == Decimal("400.00")
    assert auto_computed_actual_cost(
        planned_cost=Decimal("1000.00"), percent_complete=Decimal("33.333")
    ) == Decimal("333.33")
    assert auto_computed_actual_cost(
        planned_cost=Decimal("0.10"), percent_complete=Decimal("5")
    ) == Decimal("0.01")
    assert auto_computed_actual_cost(planned_cost=None, percent_complete=Decimal("40")) is None
    assert auto_computed_actual_cost(planned_cost=Decimal("1000.00"), percent_complete=None) is None


def test_resolve_publishes_the_computed_actual_when_the_flag_is_marked():
    costs = resolve_expense_costs(
        planned_cost=Decimal("1000.00"),
        actual_cost=Decimal("100.00"),
        remaining_cost=Decimal("500.00"),
        auto_compute_actuals=True,
        percent_complete=Decimal("40"),
    )
    assert costs.actual_cost == Decimal("400.00")
    assert costs.remaining_cost == Decimal("600.00")
    assert costs.at_completion_cost == Decimal("1000.00")
    assert costs.auto_computed is True
    assert costs.auto_compute_actuals is True


def test_resolve_keeps_a_stored_actual_when_the_flag_is_clear():
    costs = resolve_expense_costs(
        planned_cost=Decimal("1000.00"),
        actual_cost=Decimal("100.00"),
        remaining_cost=Decimal("500.00"),
        auto_compute_actuals=False,
        percent_complete=Decimal("40"),
    )
    assert costs.actual_cost == Decimal("100.00")
    assert costs.remaining_cost == Decimal("500.00")
    assert costs.at_completion_cost == Decimal("600.00")
    assert costs.auto_computed is False


def test_resolve_fills_an_absent_remaining_from_the_planned_minus_actual_rule():
    costs = resolve_expense_costs(
        planned_cost=Decimal("1200.50"), actual_cost=Decimal("400.25"), remaining_cost=None
    )
    assert costs.remaining_cost == Decimal("800.25")
    assert costs.at_completion_cost == Decimal("1200.50")


# ------------------------------------------------------- the P6 register ----


def _api(connection: sqlite3.Connection) -> P6ExpenseAPI:
    repo = SQLiteP6ExpenseRepository(connection)
    return P6ExpenseAPI(
        P6ExpenseApplicationService(repo, SQLiteTransactionManager(connection)),
        default_project_policy(),
    )


def test_repository_stores_the_vendor_and_the_auto_compute_flag():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteP6ExpenseRepository(connection)
    repo.upsert(_expense(vendor="Pars Concrete", auto_compute_actuals=True))
    read = repo.get(SCOPE, "e-1")
    assert read is not None
    assert read.vendor == "Pars Concrete"
    assert read.auto_compute_actuals is True
    assert repo.list(SCOPE, activity_id="a-1")[0].vendor == "Pars Concrete"


def test_repository_heals_a_table_written_before_the_help_columns_existed():
    connection = sqlite3.connect(":memory:")
    SQLiteP6ExpenseRepository(connection)
    # Drop what this unit adds, write a row shaped like the old register, and let
    # a second open prove the repair runs on an existing database.
    connection.execute("ALTER TABLE p6_expense DROP COLUMN vendor")
    connection.execute("ALTER TABLE p6_expense DROP COLUMN auto_compute_actuals")
    connection.execute(
        "INSERT INTO p6_expense (tenant_id,project_id,project_revision,expense_id,name,category,"
        "activity_id,wbs_id,expense_date,planned_cost,actual_cost,remaining_cost,currency,note) "
        "VALUES ('tenant-a','project-a',1,'e-old','Old','SITE','a-1','wbs-1','2026-01-05',"
        "'500.00','100.00','400.00','USD','written before the Help columns')"
    )
    connection.commit()
    healed = SQLiteP6ExpenseRepository(connection)
    read = healed.get(SCOPE, "e-old")
    assert read is not None
    assert read.vendor is None
    assert read.auto_compute_actuals is False
    assert read.costs.at_completion_cost == Decimal("500.00")
    columns = {row[1] for row in connection.execute("PRAGMA table_info(p6_expense)")}
    assert {"vendor", "auto_compute_actuals"} <= columns


def test_api_publishes_help_columns_and_applies_the_write_rule():
    connection = sqlite3.connect(":memory:")
    api = _api(connection)
    created = api.create(_expense(remaining_cost=None), auth_context=AUTH)
    assert created["expense"]["vendor"] is None
    assert created["expense"]["auto_compute_actuals"] is False
    assert created["expense"]["remaining_cost"] == "599.75"
    assert created["expense"]["at_completion_cost"] == "1000.00"
    assert api.get(SCOPE, "e-1", auth_context=AUTH) == created
    kept = api.create(
        _expense(expense_id="e-2", remaining_cost=Decimal("0.00")), auth_context=AUTH
    )
    assert kept["expense"]["remaining_cost"] == "0.00"
    assert kept["expense"]["at_completion_cost"] == "400.25"


def test_api_rejects_an_invalid_vendor_or_flag():
    connection = sqlite3.connect(":memory:")
    api = _api(connection)
    with pytest.raises(P6ExpensePersistenceError, match="INVALID_VENDOR"):
        api.create(_expense(vendor=42), auth_context=AUTH)
    with pytest.raises(P6ExpensePersistenceError, match="INVALID_AUTO_COMPUTE_ACTUALS"):
        api.create(_expense(auto_compute_actuals="yes"), auth_context=AUTH)


# -------------------------------------------------------- the cost register ----

REGISTER_TENANT = "tenant-cost-help"
REGISTER_PROJECT = "project-cost-help"


def _register_store() -> P6ExpenseCostStore:
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    store = P6ExpenseCostStore(
        SQLiteCostStore(connection),
        connection,
        dialect="sqlite",
        revision_resolver=lambda tenant_id, project_id: 3,
        activity_exists=lambda tenant_id, project_id, activity_id: activity_id == "A100",
        wbs_exists=lambda tenant_id, project_id, wbs_id: wbs_id == "WBS-1",
    )
    store.initialize()
    return store


def _register_expense(**overrides) -> Expense:
    values: dict[str, object] = {
        "tenant_id": REGISTER_TENANT,
        "project_id": REGISTER_PROJECT,
        "expense_id": "EXP-HELP",
        "name": "Concrete",
        "category": "material",
        "currency": "USD",
        "activity_id": "A100",
        "wbs_id": "WBS-1",
        "cost_account_id": None,
        "expense_date": "2026-11-15",
        "accrual_type": "START",
        "planned_amount": Decimal("1000.00"),
        "actual_amount": Decimal("600.00"),
        "remaining_amount": Decimal("400.00"),
        "note": "delivered",
    }
    values.update(overrides)
    return Expense(**values)  # type: ignore[arg-type]


def test_register_round_trips_the_vendor_and_the_auto_compute_flag():
    store = _register_store()
    created = store.create_expense(
        _register_expense(vendor="Pars Concrete", auto_compute_actuals=True),
        idempotency_key="idem-help-1",
        actor_id="user-planner",
        occurred_at=NOW,
    )
    assert created.expense.vendor == "Pars Concrete"
    assert created.expense.auto_compute_actuals is True
    read = store.get_expense(REGISTER_TENANT, REGISTER_PROJECT, "EXP-HELP")
    assert read.expense.vendor == "Pars Concrete"
    assert read.expense.auto_compute_actuals is True
    assert store.list_expenses(REGISTER_TENANT, REGISTER_PROJECT)[0].expense.vendor == "Pars Concrete"


def test_register_update_persists_a_changed_vendor():
    store = _register_store()
    store.create_expense(
        _register_expense(), idempotency_key="idem-help-2", actor_id="user-planner", occurred_at=NOW
    )
    updated = store.update_expense(
        _register_expense(vendor="Isfahan Steel"),
        expected_revision=1,
        actor_id="user-planner",
        occurred_at=NOW,
    )
    assert updated.expense.vendor == "Isfahan Steel"
    assert store.get_expense(REGISTER_TENANT, REGISTER_PROJECT, "EXP-HELP").expense.vendor == "Isfahan Steel"


def test_register_rejects_an_invalid_vendor_or_flag():
    store = _register_store()
    with pytest.raises(CostPersistenceError, match="INVALID_EXPENSE_VENDOR"):
        store.create_expense(
            _register_expense(vendor="   "),
            idempotency_key="idem-help-3",
            actor_id="user-planner",
            occurred_at=NOW,
        )
    with pytest.raises(CostPersistenceError, match="INVALID_EXPENSE_AUTO_COMPUTE_ACTUALS"):
        store.create_expense(
            _register_expense(auto_compute_actuals=1),
            idempotency_key="idem-help-4",
            actor_id="user-planner",
            occurred_at=NOW,
        )


# ------------------------------------------------- the earned-value seam ----


def _resolver() -> WorkingTimeResolver:
    return WorkingTimeResolver(
        WorkingCalendar(working_weekdays=frozenset({0, 1, 2, 3, 4}), holidays=frozenset())
    )


def _baseline_activity() -> P6BaselineActivity:
    return P6BaselineActivity(
        scope=SCOPE,
        baseline_id="B-1",
        activity_id="a-1",
        planned_start=date(2026, 11, 2),
        planned_finish=date(2026, 11, 6),
        budgeted_cost=Decimal("1000.00"),
        currency="USD",
        wbs_id="wbs-1",
        earned_value_technique=EVM_TECHNIQUE_ACTIVITY_PERCENT_COMPLETE,
    )


def _current_activity() -> ActivityMaster:
    return ActivityMaster(
        scope=SCOPE,
        activity_id="a-1",
        duration_value=Decimal("5"),
        duration_unit=DurationUnit.WORKING_DAY,
        actual_start=date(2026, 11, 2),
        percent_complete=40.0,
        status=ActivityStatus.IN_PROGRESS,
    )


def _ev_service(expenses) -> P6EarnedValueReadModelService:
    return P6EarnedValueReadModelService(
        baseline_activities=SimpleNamespace(
            list=lambda scope, baseline_id: (_baseline_activity() if baseline_id == "B-1" else (),)
        ),
        activities=SimpleNamespace(list=lambda scope: (_current_activity(),)),
        actuals=SimpleNamespace(list=lambda scope: ()),
        expenses=SimpleNamespace(list=lambda scope: tuple(expenses)),
        resolver=_resolver(),
    )


def _earned(expenses):
    result = _ev_service(expenses).read(
        SCOPE, "B-1", data_date=date(2026, 11, 4), currency="USD"
    )
    return result.result.earned_value


def test_auto_compute_flag_makes_the_activity_percentage_drive_earned_value():
    earned = _earned([
        _expense(
            planned_cost=Decimal("1000.00"),
            actual_cost=Decimal("100.00"),
            remaining_cost=Decimal("500.00"),
            auto_compute_actuals=True,
        )
    ])
    assert earned.earned_value == Decimal("400.00")
    assert earned.actual_cost == Decimal("400.00")
    assert earned.estimate_to_complete == Decimal("600.00")
    assert earned.estimate_at_completion == Decimal("1000.00")


def test_an_unmarked_expense_keeps_its_stored_amounts_in_earned_value():
    earned = _earned([
        _expense(
            planned_cost=Decimal("1000.00"),
            actual_cost=Decimal("100.00"),
            remaining_cost=Decimal("500.00"),
            auto_compute_actuals=False,
        )
    ])
    assert earned.earned_value == Decimal("400.00")
    assert earned.actual_cost == Decimal("100.00")
    assert earned.estimate_to_complete == Decimal("500.00")
    assert earned.estimate_at_completion == Decimal("600.00")


def test_a_flagged_expense_without_a_planned_cost_is_left_alone():
    earned = _earned([
        _expense(
            planned_cost=None,
            actual_cost=Decimal("100.00"),
            remaining_cost=Decimal("500.00"),
            auto_compute_actuals=True,
        )
    ])
    assert earned.actual_cost == Decimal("100.00")
    assert earned.estimate_to_complete == Decimal("500.00")


def test_a_flagged_expense_on_an_activity_the_baseline_lacks_is_refused():
    # Not a silent skip: the core refuses an expense whose activity is outside the
    # selected baseline (p6_earned_value_read_model.py:312-315, pre-existing from
    # 1b121f22c), so the auto-compute branch that follows that guard never runs for it
    # and no cost is invented against a baseline that does not hold the activity.
    service = _ev_service([
        _expense(
            expense_id="e-other",
            activity_id="a-9",
            planned_cost=Decimal("1000.00"),
            actual_cost=Decimal("100.00"),
            remaining_cost=Decimal("500.00"),
            auto_compute_actuals=True,
        )
    ])
    with pytest.raises(
        P6EarnedValueReadModelError, match="EVM_EXPENSE_ACTIVITY_NOT_IN_BASELINE:a-9"
    ):
        service.read(SCOPE, "B-1", data_date=date(2026, 11, 4), currency="USD")


# --------------------------------------------------------- field registry ----


def test_help_expense_columns_are_registered_with_their_read_only_derivation():
    validate_catalog()
    at_completion = get_field("expense.at_completion_cost")
    assert at_completion.computed is True
    assert at_completion.writable is False
    vendor = get_field("expense.vendor")
    assert vendor.writable is True
    assert vendor.computed is False
    auto = get_field("expense.auto_compute_actuals")
    assert auto.writable is True
    assert auto.computed is False
    assert {vendor.subject_area, at_completion.subject_area, auto.subject_area} == {"Expense"}
    assert sum(1 for field in field_catalog() if field.subject_area == "Expense") >= 6


def test_citations_name_the_help_lines_they_were_read_from():
    assert HELP_EXPENSE_TAB_CITATION.endswith("pages.txt:40206-40246")
    assert HELP_REMAINING_COST_CITATION.endswith("pages.txt:40234-40236")
    assert HELP_AT_COMPLETION_COST_CITATION.endswith("pages.txt:40237-40239")
    assert HELP_VENDOR_CITATION.endswith("pages.txt:40240-40241")
    assert HELP_AUTO_COMPUTE_ACTUALS_CITATION.endswith("pages.txt:40242-40244")
