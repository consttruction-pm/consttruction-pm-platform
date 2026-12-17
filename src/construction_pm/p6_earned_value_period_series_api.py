from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_earned_value_period_series import (
    P6_EARNED_VALUE_PERIOD_SERIES_VERSION,
    P6EarnedValuePeriodSeriesService,
)
from .p6_earned_value_read_model import (
    P6EarnedValueReadModelError,
    P6EarnedValueSettings,
)


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if (
        scope.tenant_id != auth_context.tenant_id
        or scope.project_id != auth_context.project_id
    ):
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


@dataclass(frozen=True)
class P6EarnedValuePeriodSeriesAPI:
    """Typed transport boundary for a financial-period EVM series."""

    service: P6EarnedValuePeriodSeriesService
    authorization_policy: AuthorizationPolicy

    def get(
        self,
        scope: BackendScope,
        baseline_id: str,
        *,
        auth_context: AuthorizationContext,
        currency: str | None = None,
        data_date: date | None = None,
        etc_method: str | None = None,
        performance_factor: Decimal | str | float | int | None = None,
        settings: P6EarnedValueSettings | None = None,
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
            and contract_version != P6_EARNED_VALUE_PERIOD_SERIES_VERSION
        ):
            raise P6EarnedValueReadModelError(
                "EVM_PERIOD_SERIES_CONTRACT_VERSION_UNSUPPORTED"
            )
        if data_date is not None and isinstance(data_date, datetime):
            raise P6EarnedValueReadModelError("EVM_DATA_DATE_INVALID")
        if currency is not None and (
            not isinstance(currency, str) or not currency.strip()
        ):
            raise P6EarnedValueReadModelError("EVM_CURRENCY_REQUIRED")
        kwargs: dict[str, Any] = {}
        if etc_method is not None:
            kwargs["etc_method"] = etc_method
        if performance_factor is not None:
            if isinstance(performance_factor, bool):
                raise P6EarnedValueReadModelError(
                    "EVM_PERFORMANCE_FACTOR_INVALID"
                )
            try:
                kwargs["performance_factor"] = Decimal(str(performance_factor))
            except (ArithmeticError, ValueError) as exc:
                raise P6EarnedValueReadModelError(
                    "EVM_PERFORMANCE_FACTOR_INVALID"
                ) from exc
        if settings is not None:
            kwargs["settings"] = settings
        result = self.service.read(
            scope,
            baseline_id,
            currency=currency,
            data_date=data_date,
            **kwargs,
        )
        return result.to_payload()


__all__ = [
    "P6_EARNED_VALUE_PERIOD_SERIES_VERSION",
    "P6EarnedValuePeriodSeriesAPI",
]
