from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_cash_flow_read_model import (
    P6_CASH_FLOW_READ_MODEL_VERSION,
    CashFlowQuery,
    P6CashFlowReadModelError,
    P6CashFlowService,
)


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if (
        scope.tenant_id != auth_context.tenant_id
        or scope.project_id != auth_context.project_id
    ):
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _iso(value: object, code: str) -> str:
    if isinstance(value, datetime):
        raise P6CashFlowReadModelError(code)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise P6CashFlowReadModelError(code)


@dataclass(frozen=True)
class P6CashFlowAPI:
    """Typed transport boundary for the authoritative cash-flow projection.

    The boundary only forwards the reporting window and grouping choice; every
    amount is read from persisted expense facts inside the shared read model so
    the client can never supply a computed cash flow.
    """

    service: P6CashFlowService
    authorization_policy: AuthorizationPolicy

    def read(
        self,
        scope: BackendScope,
        *,
        from_date: date | str | None,
        to_date: date | str | None,
        currency: str | None,
        auth_context: AuthorizationContext,
        granularity: str = "MONTH",
        group_by: str = "NONE",
        contract_version: str | None = None,
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        if not self.authorization_policy.is_allowed(
            auth_context, Permission.PROJECT_READ
        ):
            raise AuthorizationError(
                "authorization denied for permission=project.read"
            )
        if (
            contract_version is not None
            and contract_version != P6_CASH_FLOW_READ_MODEL_VERSION
        ):
            raise P6CashFlowReadModelError(
                "CASH_FLOW_CONTRACT_VERSION_UNSUPPORTED"
            )
        query = CashFlowQuery(
            scope=scope,
            from_date=_iso(from_date, "CASH_FLOW_FROM_DATE_INVALID"),
            to_date=_iso(to_date, "CASH_FLOW_TO_DATE_INVALID"),
            currency=currency if isinstance(currency, str) else "",
            granularity=granularity,
            group_by=group_by,
        ).validate()
        return self.service.read(query).to_payload()


__all__ = [
    "P6_CASH_FLOW_READ_MODEL_VERSION",
    "P6CashFlowAPI",
]