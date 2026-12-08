from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pytest

from construction_pm.application.authorization import AuthorizationContext, AuthorizationError, default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodApplicationService,
    SQLiteP6FinancialPeriodRepository,
)
from construction_pm.p6_financial_period_api import (
    P6_FINANCIAL_PERIOD_API_VERSION,
    P6FinancialPeriodAPI,
)


class TransactionManager:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    @contextmanager
    def transaction(self):
        try:
            yield
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise


def scope(revision: int = 7) -> BackendScope:
    return BackendScope("t1", "p1", revision)


def auth(*, tenant_id: str = "t1", project_id: str = "p1", role: str = "planner") -> AuthorizationContext:
    return AuthorizationContext(
        tenant_id=tenant_id,
        project_id=project_id,
        user_id="u1",
        roles=frozenset({role}),
    )


def period(period_id: str = "2026-09") -> P6FinancialPeriod:
    return P6FinancialPeriod(scope(), period_id, "September 2026", "2026-09-01", "2026-09-30", "OPEN")


def api() -> P6FinancialPeriodAPI:
    connection = sqlite3.connect(":memory:")
    repository = SQLiteP6FinancialPeriodRepository(connection)
    service = P6FinancialPeriodApplicationService(repository, TransactionManager(connection))
    return P6FinancialPeriodAPI(service, default_project_policy())


def test_versioned_typed_create_get_and_list_boundary() -> None:
    schema_path = Path(__file__).parents[1] / "shared/contracts/p6-financial-period-api.v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert P6_FINANCIAL_PERIOD_API_VERSION == schema["properties"]["contract_version"]["const"]
    instance = api()
    created = instance.create(period(), auth_context=auth())
    assert created["contract_version"] == P6_FINANCIAL_PERIOD_API_VERSION
    assert created["kind"] == "p6_financial_period"
    assert created["financial_period"]["status"] == "OPEN"
    assert instance.get(scope(), "2026-09", auth_context=auth()) == created
    assert instance.list(scope(), auth_context=auth()) == (created,)


def test_cross_scope_and_missing_permission_are_rejected() -> None:
    instance = api()
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        instance.create(period(), auth_context=auth(tenant_id="other"))
    with pytest.raises(AuthorizationError, match="authorization denied"):
        instance.get(scope(), "2026-09", auth_context=auth(role="writer"))


def _api_with_service() -> tuple[P6FinancialPeriodAPI, P6FinancialPeriodApplicationService]:
    connection = sqlite3.connect(":memory:")
    repository = SQLiteP6FinancialPeriodRepository(connection)
    service = P6FinancialPeriodApplicationService(repository, TransactionManager(connection))
    return P6FinancialPeriodAPI(service, default_project_policy()), service


def test_delete_returns_the_acknowledgement_the_contract_allows() -> None:
    """p.24: Delete on a period that holds no past period actuals."""

    schema_path = Path(__file__).parents[1] / "shared/contracts/p6-financial-period-api.v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    ack_branch = next(
        branch
        for branch in schema["oneOf"]
        if branch["properties"]["kind"]["const"] == "p6_financial_period_delete"
    )
    instance, service = _api_with_service()
    created = instance.create(period(), auth_context=auth())

    result = instance.delete(
        scope(), "2026-09", auth_context=auth(), contains_actuals=lambda _s, _p: False
    )
    assert result["kind"] == "p6_financial_period_delete"
    assert result["contract_version"] == P6_FINANCIAL_PERIOD_API_VERSION
    assert result["deleted"] is True
    assert result["period_id"] == "2026-09"
    assert sorted(result) == sorted(
        [*schema["required"], *ack_branch["required"]]
    )
    assert instance.list(scope(), auth_context=auth()) == ()
    # The row is gone for every later read, not just in this response.
    assert service.read(scope(), "2026-09") is None


def test_delete_is_write_authorized_and_keeps_the_period_when_actuals_exist() -> None:
    instance, _service = _api_with_service()
    instance.create(period(), auth_context=auth())
    with pytest.raises(AuthorizationError, match="authorization denied"):
        instance.delete(
            scope(), "2026-09", auth_context=auth(role="viewer"), contains_actuals=lambda *_: False
        )
    with pytest.raises(ValueError, match="FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"):
        instance.delete(
            scope(), "2026-09", auth_context=auth(), contains_actuals=lambda *_: True
        )
    assert instance.get(scope(), "2026-09", auth_context=auth()) is not None
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        instance.delete(
            scope(), "2026-09", auth_context=auth(project_id="other"), contains_actuals=lambda *_: False
        )


def test_an_empty_register_is_the_answer_the_contract_has_to_allow() -> None:
    """A project with no periods still answers the register read.

    The preview runtime already returns "financial_periods": [] for that read (four
    assertions in tests/test_preview_cost.py), so the published schema cannot demand
    one item: the at-least-one minimum belongs to Batch Create alone, where the
    caller asked for periods and none were stored.
    """

    schema_path = Path(__file__).parents[1] / "shared/contracts/p6-financial-period-api.v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["properties"]["financial_periods"]["minItems"] == 0
    batch_branch = next(
        branch
        for branch in schema["oneOf"]
        if branch["properties"]["kind"]["const"] == "p6_financial_period_batch"
    )
    assert batch_branch["properties"]["financial_periods"]["minItems"] == 1

    instance, service = _api_with_service()
    assert instance.list(scope(), auth_context=auth()) == ()
    assert service.list(scope()) == ()
    instance.create(period(), auth_context=auth())
    instance.delete(scope(), "2026-09", auth_context=auth(), contains_actuals=lambda *_: False)
    # Back to the empty register, through the same read the window performs.
    assert instance.list(scope(), auth_context=auth()) == ()


def test_delete_batch_answers_with_the_selection_the_contract_allows() -> None:
    """p.24 lets the window select several periods and delete them together."""

    schema_path = Path(__file__).parents[1] / "shared/contracts/p6-financial-period-api.v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    branch = next(
        item
        for item in schema["oneOf"]
        if item["properties"]["kind"]["const"] == "p6_financial_period_delete_batch"
    )
    instance, _service = _api_with_service()
    instance.create(period(), auth_context=auth())
    instance.create(
        P6FinancialPeriod(scope(), "2026-10", "October 2026", "2026-10-01", "2026-10-31"),
        auth_context=auth(),
    )

    result = instance.delete_batch(
        scope(), ["2026-09", "2026-10"], auth_context=auth(), contains_actuals=lambda *_args: False
    )

    assert result["kind"] == "p6_financial_period_delete_batch"
    assert result["contract_version"] == P6_FINANCIAL_PERIOD_API_VERSION
    assert result["deleted"] is True
    assert result["period_ids"] == ["2026-09", "2026-10"]
    assert sorted(result) == sorted([*schema["required"], *branch["required"]])
    assert schema["properties"]["period_ids"]["minItems"] == 1
    assert schema["properties"]["period_ids"]["uniqueItems"] is True
    assert instance.list(scope(), auth_context=auth()) == ()


def test_delete_batch_is_write_authorized_and_refuses_the_whole_selection() -> None:
    instance, _service = _api_with_service()
    instance.create(period(), auth_context=auth())
    instance.create(
        P6FinancialPeriod(scope(), "2026-10", "October 2026", "2026-10-01", "2026-10-31"),
        auth_context=auth(),
    )

    with pytest.raises(AuthorizationError, match="authorization denied"):
        instance.delete_batch(
            scope(), ["2026-09"], auth_context=auth(role="viewer"), contains_actuals=lambda *_args: False
        )
    # One period holding actuals refuses the other one too, and both stay readable.
    with pytest.raises(ValueError, match="FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"):
        instance.delete_batch(
            scope(),
            ["2026-09", "2026-10"],
            auth_context=auth(),
            contains_actuals=lambda _scope, period_id: period_id == "2026-10",
        )
    assert len(instance.list(scope(), auth_context=auth())) == 2
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        instance.delete_batch(
            scope(),
            ["2026-09"],
            auth_context=auth(project_id="other"),
            contains_actuals=lambda *_args: False,
        )
