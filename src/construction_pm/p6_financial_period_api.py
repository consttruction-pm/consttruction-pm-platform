from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_activity_period_actual_repository import P6ActivityPeriodActualRepository
from .p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodApplicationService,
    P6FinancialPeriodBatch,
    P6FinancialPeriodPersistenceError,
)

P6_FINANCIAL_PERIOD_API_VERSION = "p6-financial-period-api.v1"


class P6FinancialPeriodDeletionBlocked(ValueError):
    """G57530-01 p. 57: "You cannot delete a financial period that contains past
    period actual data for at least one project."  Carries the period that
    blocked the request so the transport can name it."""

    def __init__(self, period_id: str) -> None:
        super().__init__("FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS")
        self.period_id = period_id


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
    period_actuals: P6ActivityPeriodActualRepository | None = None
    """Past period actuals, when the composition owns them. The delete paths ask
    it before removing a period, which is the guard G57530-01 p. 57 states; a
    composition without an actuals store has no actuals to block the delete.
    """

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

    def create_batch(
        self,
        batch: P6FinancialPeriodBatch,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Batch Create (G57530-01 p. 56): "You can create a batch of financial
        periods when each financial period will have the same duration ... over an
        extended period of time."

        The cadence is expanded before anything is written and the batch is saved as
        one transaction, so a period that overlaps the register leaves the dialog
        exactly as it stood instead of half-filled.
        """

        _require_scope(batch.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        created = self.service.save_many(batch.periods())
        return {
            "contract_version": P6_FINANCIAL_PERIOD_API_VERSION,
            "kind": "p6_financial_period_batch_create",
            "scope": _scope_dto(batch.scope),
            "batch": {
                "batch_start": batch.batch_start,
                "batch_end": batch.batch_end,
                "interval": batch.normalized_interval,
                "every": batch.every,
                "ends_on": (batch.ends_on or "").strip().lower(),
            },
            "financial_periods": [_dto(item) for item in created],
        }

    def _carries_actuals(self, scope: BackendScope, period_id: str) -> bool:
        if self.period_actuals is None:
            return False
        return bool(self.period_actuals.list(scope, None, period_id))

    def delete(
        self,
        scope: BackendScope,
        period_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        """Admin, Financial Period Calendars, Delete (G57530-01 p. 57).

        Reads first so the response can carry the period that left the register,
        and so a period that still holds past period actuals is refused instead of
        silently orphaning them.
        """

        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        existing = self.service.read(scope, period_id)
        if existing is None:
            return None
        if self._carries_actuals(scope, period_id):
            raise P6FinancialPeriodDeletionBlocked(period_id)
        self.service.delete(scope, period_id)
        return _dto(existing)

    def delete_many(
        self,
        scope: BackendScope,
        period_ids: tuple[str, ...],
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Delete several selected periods at once.

        p. 57: "If you attempt to delete multiple financial periods at the same
        time, none of the financial periods will be deleted if any period contains
        past period actual data", so every period is checked before any is removed
        and the removal itself is one transaction.
        """

        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        for period_id in period_ids:
            if self.service.read(scope, period_id) is None:
                raise P6FinancialPeriodPersistenceError("FINANCIAL_PERIOD_NOT_FOUND")
            if self._carries_actuals(scope, period_id):
                raise P6FinancialPeriodDeletionBlocked(period_id)
        deleted = self.service.delete_many(scope, tuple(period_ids))
        return {
            "contract_version": P6_FINANCIAL_PERIOD_API_VERSION,
            "kind": "p6_financial_period_batch_delete",
            "scope": _scope_dto(scope),
            "deleted_period_ids": list(deleted),
        }


__all__ = [
    "P6_FINANCIAL_PERIOD_API_VERSION",
    "P6FinancialPeriodAPI",
    "P6FinancialPeriodBatch",
    "P6FinancialPeriodDeletionBlocked",
]
