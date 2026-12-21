from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from .api_errors import APIError
from .application.authorization import AuthorizationContext
from .budget_application import (
    BudgetApplicationService,
    CurrencyBudgetSummary,
    SpendingPlanMonth,
)
from .budget_persistence import (
    BudgetAuditEvent,
    BudgetChange,
    BudgetLine,
    FundingSource,
    SpendingPlanEntry,
    StoredBudgetChange,
    StoredBudgetLine,
    StoredFundingSource,
    money_text,
    parse_budget_amount,
    parse_spending_plan_month,
    spending_plan_window,
)

BUDGET_API_VERSION = "p6-budget-api.v1"


@dataclass(frozen=True)
class BudgetAPI:
    """Thin versioned transport adapter over the budget application boundary."""

    service: BudgetApplicationService

    def list_lines(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        currency: str | None = None,
        cost_account_id: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": BUDGET_API_VERSION,
                "budget_lines": [
                    _line(item)
                    for item in self.service.list_lines(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        context=context,
                        currency=currency,
                        cost_account_id=cost_account_id,
                        search=search,
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def read_line(
        self,
        *,
        tenant_id: str,
        project_id: str,
        budget_line_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return _line(
                self.service.read_line(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    budget_line_id=budget_line_id,
                    context=context,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def create_line(
        self,
        line: BudgetLine,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _line(
                self.service.create_line(
                    line,
                    idempotency_key=idempotency_key,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def update_line(
        self,
        line: BudgetLine,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> dict[str, Any]:
        try:
            return _line(
                self.service.update_line(
                    line,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                    audit_reason=audit_reason,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def list_changes(
        self,
        *,
        tenant_id: str,
        project_id: str,
        budget_line_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": BUDGET_API_VERSION,
                "budget_line_id": budget_line_id,
                "changes": [
                    _change(item)
                    for item in self.service.list_changes(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        budget_line_id=budget_line_id,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def create_change(
        self,
        change: BudgetChange,
        *,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _change(
                self.service.create_change(
                    change,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def transition_change(
        self,
        *,
        tenant_id: str,
        project_id: str,
        change_id: str,
        status: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> dict[str, Any]:
        try:
            return _change(
                self.service.transition_change(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    change_id=change_id,
                    status=status,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                    reason=reason,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def list_funding(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": BUDGET_API_VERSION,
                "funding_sources": [
                    _funding(item)
                    for item in self.service.list_funding(
                        tenant_id=tenant_id, project_id=project_id, context=context
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def create_funding(
        self,
        funding: FundingSource,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _funding(
                self.service.create_funding(
                    funding,
                    idempotency_key=idempotency_key,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def update_funding(
        self,
        funding: FundingSource,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> dict[str, Any]:
        try:
            return _funding(
                self.service.update_funding(
                    funding,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                    audit_reason=audit_reason,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def line_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        budget_line_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": BUDGET_API_VERSION,
                "budget_line_id": budget_line_id,
                "events": [
                    _event(item)
                    for item in self.service.line_history(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        budget_line_id=budget_line_id,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def summary(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": BUDGET_API_VERSION,
                "currencies": [
                    _summary(item)
                    for item in self.service.summary(
                        tenant_id=tenant_id, project_id=project_id, context=context
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))


    def spending_plan(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        project_start_date: str | None,
        currency: str,
    ) -> dict[str, Any]:
        """The Spending Plan tab as one read: Help's window plus the stored cells."""
        try:
            months = self.service.spending_plan(
                tenant_id=tenant_id,
                project_id=project_id,
                context=context,
                project_start_date=project_start_date,
                currency=currency,
            )
            window = spending_plan_window(project_start_date)
            return {
                "contract_version": BUDGET_API_VERSION,
                "currency": currency,
                "project_start_date": project_start_date,
                "window": {
                    "first_month": window[0],
                    "last_month": window[-1],
                    "month_count": len(window),
                },
                "months": [_spending(item) for item in months],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def put_spending(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency: str,
        month: str,
        spending_amount: object,
        benefit_amount: object,
        expected_revision: int,
        project_start_date: str | None,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> dict[str, Any]:
        try:
            return _spending(
                self.service.set_spending(
                    entry=SpendingPlanEntry(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        currency=currency,
                        month=parse_spending_plan_month(month),
                        spending_amount=parse_budget_amount(
                            spending_amount, code="INVALID_SPENDING_PLAN_AMOUNT"
                        ),
                        benefit_amount=(
                            Decimal("0.00")
                            if benefit_amount in (None, "")
                            else parse_budget_amount(
                                benefit_amount, code="INVALID_BENEFIT_PLAN_AMOUNT"
                            )
                        ),
                    ),
                    expected_revision=expected_revision,
                    project_start_date=project_start_date,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                    audit_reason=reason,
                )
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def spending_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency: str,
        month: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": BUDGET_API_VERSION,
                "currency": currency,
                "month": parse_spending_plan_month(month),
                "events": [
                    _event(item)
                    for item in self.service.spending_history(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        currency=currency,
                        month=month,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))


def _spending(row: SpendingPlanMonth) -> dict[str, Any]:
    return {
        "contract_version": BUDGET_API_VERSION,
        "month": row.month,
        "spending_amount": None if row.spending_amount is None else money_text(row.spending_amount),
        "benefit_amount": None if row.benefit_amount is None else money_text(row.benefit_amount),
        "revision": row.revision,
    }


def _money_or_null(value: Decimal | None) -> str | None:
    """Help's tally fields travel as ``null``, never as ``"0.00"``.

    ``0.00`` is a figure the tab could have produced from real rows; ``null`` says the field has
    no operand here, which is the state of every tally column of a project that is not an EPS
    node. The client renders the difference and the matrix row names it.
    """
    return None if value is None else money_text(value)


def _line(stored: StoredBudgetLine) -> dict[str, Any]:
    return {
        "contract_version": BUDGET_API_VERSION,
        "budget_line_id": stored.line.budget_line_id,
        "description": stored.line.description,
        "currency": stored.line.currency,
        "original_amount": money_text(stored.line.original_amount),
        "cost_account_id": stored.line.cost_account_id,
        "period_id": stored.line.period_id,
        "revision": stored.revision,
    }


def _change(stored: StoredBudgetChange) -> dict[str, Any]:
    return {
        "contract_version": BUDGET_API_VERSION,
        "change_id": stored.change.change_id,
        "budget_line_id": stored.change.budget_line_id,
        "amount": money_text(stored.change.amount),
        "reason": stored.change.reason,
        "status": stored.change.status,
        "revision": stored.revision,
    }


def _funding(stored: StoredFundingSource) -> dict[str, Any]:
    return {
        "contract_version": BUDGET_API_VERSION,
        "funding_id": stored.funding.funding_id,
        "name": stored.funding.name,
        "source_type": stored.funding.source_type,
        "currency": stored.funding.currency,
        "amount": money_text(stored.funding.amount),
        "period_id": stored.funding.period_id,
        "revision": stored.revision,
    }


def _summary(row: CurrencyBudgetSummary) -> dict[str, Any]:
    return {
        "currency": row.currency,
        "original_budget": money_text(row.original_budget),
        "approved_changes": money_text(row.approved_changes),
        "current_budget": money_text(row.current_budget),
        "pending_changes": money_text(row.pending_changes),
        "funding": money_text(row.funding),
        "funding_balance": money_text(row.funding_balance),
        "total_spending_plan": money_text(row.total_spending_plan),
        "total_benefit_plan": money_text(row.total_benefit_plan),
        "current_variance": money_text(row.current_variance),
        "distributed_current_budget": _money_or_null(row.distributed_current_budget),
        "unallocated_budget": _money_or_null(row.unallocated_budget),
        "total_spending_plan_tally": _money_or_null(row.total_spending_plan_tally),
        "undistributed_current_variance": _money_or_null(row.undistributed_current_variance),
        "total_benefit_plan_tally": _money_or_null(row.total_benefit_plan_tally),
        "benefit_variance": _money_or_null(row.benefit_variance),
    }


def _event(event: BudgetAuditEvent) -> dict[str, Any]:
    return {
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "revision": event.revision,
        "event_type": event.event_type,
        "actor_id": event.actor_id,
        "occurred_at": event.occurred_at.isoformat(),
        "reason": event.reason,
    }


def _error(error: APIError) -> dict[str, Any]:
    error.validate()
    return {
        "contract_version": BUDGET_API_VERSION,
        "category": error.category.value,
        "code": error.code,
        "message": error.message,
        "retryable": error.retryable,
    }
