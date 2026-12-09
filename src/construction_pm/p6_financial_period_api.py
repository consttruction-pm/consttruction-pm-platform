from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Iterable

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodApplicationService,
)

if TYPE_CHECKING:  # pragma: no cover - annotation only
    from .p6_financial_period_batch import P6FinancialPeriodBatchRequest

P6_FINANCIAL_PERIOD_API_VERSION = "p6-financial-period-api.v1"


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _require_permission(
    policy: AuthorizationPolicy,
    auth_context: AuthorizationContext,
    permission: Permission,
) -> None:
    if not policy.is_allowed(auth_context, permission):
        raise AuthorizationError(f"authorization denied for permission={permission.value}")


def _scope_dto(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


def _dto(period: P6FinancialPeriod) -> dict[str, Any]:
    return {
        "contract_version": P6_FINANCIAL_PERIOD_API_VERSION,
        "kind": "p6_financial_period",
        "scope": _scope_dto(period.scope),
        "financial_period": {
            "period_id": period.period_id,
            "name": period.name,
            "start_date": period.start_date,
            "end_date": period.end_date,
            "status": period.status,
        },
    }


@dataclass(frozen=True)
class P6FinancialPeriodAPI:
    """Typed transport boundary over authoritative financial-period persistence."""

    service: P6FinancialPeriodApplicationService
    authorization_policy: AuthorizationPolicy

    def create(
        self,
        period: P6FinancialPeriod,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(period.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        return _dto(self.service.save(period))

    def get(
        self,
        scope: BackendScope,
        period_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        result = self.service.read(scope, period_id)
        return None if result is None else _dto(result)

    def list(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        return tuple(_dto(item) for item in self.service.list(scope))

    def delete(
        self,
        scope: BackendScope,
        period_id: str,
        *,
        auth_context: AuthorizationContext,
        contains_actuals: Callable[[BackendScope, str], bool],
    ) -> dict[str, Any]:
        """Admin, Financial Periods → Delete (Help printed p.24)."""

        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        return {
            "contract_version": P6_FINANCIAL_PERIOD_API_VERSION,
            "kind": "p6_financial_period_delete",
            "scope": _scope_dto(scope),
            "period_id": period_id,
            "deleted": self.service.delete(scope, period_id, contains_actuals=contains_actuals),
        }

    def delete_batch(
        self,
        scope: BackendScope,
        period_ids: Iterable[str],
        *,
        auth_context: AuthorizationContext,
        contains_actuals: Callable[[BackendScope, str], bool],
    ) -> dict[str, Any]:
        """Admin, Financial Periods → select periods, Delete (Help printed p.24).

        The acknowledgement names every period the delete removed. One refusal —
        a period that still carries past period actuals, or one that is not in the
        register — means none of them were removed, so the answer never lists a
        period the window could still read back.
        """

        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        deleted = self.service.delete_many(scope, period_ids, contains_actuals=contains_actuals)
        return {
            "contract_version": P6_FINANCIAL_PERIOD_API_VERSION,
            "kind": "p6_financial_period_delete_batch",
            "scope": _scope_dto(scope),
            "period_ids": list(deleted),
            "deleted": True,
        }

    def batch_create(
        self,
        scope: BackendScope,
        request: "P6FinancialPeriodBatchRequest",
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Admin, Financial Periods → Batch Create (Help printed p.23).

        The response carries the same period envelopes the list endpoint uses, so
        the window reads a created batch exactly as it reads stored periods.
        """

        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        stored = self.service.create_batch(scope, request)
        return {
            "contract_version": P6_FINANCIAL_PERIOD_API_VERSION,
            "kind": "p6_financial_period_batch",
            "scope": _scope_dto(scope),
            "batch": {
                "start_date": request.start_date,
                "end_date": request.end_date,
                "unit": request.normalized_unit,
                "interval": request.interval,
                "periods_end_on": request.ends_on,
            },
            "created": len(stored),
            "financial_periods": tuple(_dto(item) for item in stored),
        }


__all__ = ["P6_FINANCIAL_PERIOD_API_VERSION", "P6FinancialPeriodAPI"]
