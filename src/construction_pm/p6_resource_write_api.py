from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentPeriodValue,
)
from .p6_resource_master_repository import P6ResourceRepository
from .p6_time_periods import TimePeriods
from .resources.future_periods import (
    DEFAULT_TIME_DISTRIBUTED_INTERVAL,
    assignment_curve,
    bucket_write_is_allowed,
    linked_bucket_pair,
    parse_bucket_entry,
    spread_total_over_periods,
)
from .scheduling.calendar_periods import CalendarTimePeriodFactors

P6_RESOURCE_WRITE_API_VERSION = "p6-resource-write-api.v1"


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _require_write(policy: AuthorizationPolicy, auth_context: AuthorizationContext) -> None:
    if not policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
        raise AuthorizationError("RESOURCE_WRITE_NOT_AUTHORIZED")


def _scope_dto(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


def _bucket_cost(value: object) -> Decimal:
    """A bucket's cost, defaulted to zero rather than to a guess.

    The stored row keeps ``cost`` non-null because the schedule composer reads it as a
    money series; a spreadsheet cell in which the user typed only units therefore stores
    zero cost, which is what the window shows for an unfilled cost column.
    """

    if value is None:
        return Decimal(0)
    amount = Decimal(str(value))
    if not amount.is_finite():
        raise ValueError("INVALID_ASSIGNMENT_PERIOD_COST")
    return amount


def _calendar_of(assignment: P6ResourceAssignment) -> CalendarTimePeriodFactors:
    """The conversion the assignment's own calendar already states.

    ``hours_per_units_time_period`` is the stored calendar fact behind an assignment's
    Units/Time (p6_resource_assignment_repository.py:55-57); when the assignment declares
    a daily rate it is the hours-per-day a "1d" entry converts with, and the remaining
    factors fall back to :class:`CalendarTimePeriodFactors`, whose defaults are the same
    numbers the Admin Preferences tab ships. Nothing here restates a factor.
    """

    if (
        assignment.units_per_time_period == "day"
        and assignment.hours_per_units_time_period is not None
    ):
        return CalendarTimePeriodFactors(
            hours_per_day=assignment.hours_per_units_time_period
        )
    return CalendarTimePeriodFactors()


@dataclass(frozen=True)
class P6ResourceWriteAPI:
    """Versioned write boundary over authoritative resource persistence.

    The resource master is the assignment dictionary. A ``resource_id`` is
    never trusted as free text: it must name an active resource in the same
    tenant/project/revision before an assignment is written. Existing
    assignments are unaffected; only new writes are checked.
    """

    period_service: P6ResourceAssignmentPeriodApplicationService
    authorization_policy: AuthorizationPolicy
    resource_repository: P6ResourceRepository
    # Optional so existing deployments stay read/period-write compatible.
    assignment_service: P6ResourceAssignmentApplicationService | None = None

    def _require_dictionary_resource(self, value: P6ResourceAssignment) -> None:
        resource = self.resource_repository.get_any_revision(
            value.scope.tenant_id,
            value.scope.project_id,
            value.resource_id,
        )
        if resource is None:
            raise ValueError("RESOURCE_NOT_FOUND")
        if not resource.is_active:
            raise ValueError("RESOURCE_INACTIVE")

    def save_assignment(
        self,
        value: P6ResourceAssignment,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(value.scope, auth_context)
        _require_write(self.authorization_policy, auth_context)
        if self.assignment_service is None:
            raise ValueError("RESOURCE_ASSIGNMENT_WRITE_SERVICE_NOT_CONFIGURED")
        self._require_dictionary_resource(value)
        stored = self.assignment_service.save(value)
        return _assignment_dto(stored)

    def save_assignment_period(
        self,
        value: P6ResourceAssignmentPeriodValue,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(value.scope, auth_context)
        _require_write(self.authorization_policy, auth_context)
        stored = self.period_service.save(value)
        return _period_dto(stored)

    def plan_future_bucket(
        self,
        *,
        scope: BackendScope,
        assignment_id: str,
        period_start: str,
        planned_units: object,
        planned_cost: object = None,
        remaining_units: object = None,
        remaining_cost: object = None,
        timescale: str = "day",
        interval: str = DEFAULT_TIME_DISTRIBUTED_INTERVAL,
        link_planned_and_at_completion: bool = False,
        not_started: bool = False,
        periods: TimePeriods | None = None,
        calendar: CalendarTimePeriodFactors | None = None,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Enter or modify one future bucket the way the spreadsheet does.

        The cell the user types is not necessarily in the unit the row stores: "if the
        Unit/Time user preference is set to Hour and you enter 1d, the value is
        converted to 8h" (G57535-02 PDF p. 248). ``unit_time`` is therefore taken from
        the assignment's own Units/Time rather than from the request, and every number
        is converted through :func:`resources.future_periods.parse_bucket_entry` before
        it reaches the store. A bucket finer than the interval preference is refused
        here and grayed in the grid, which is what makes the two agree.

        A bucket the caller types is stored with ``origin="MANUAL"``; the repository
        keeps the immutability rule for the buckets a reference file wrote and lets this
        one be replaced (PDF p. 492: "enter, modify, and delete").
        """

        _require_scope(scope, auth_context)
        _require_write(self.authorization_policy, auth_context)
        assignment = self._require_assignment(scope, assignment_id)
        bucket_write_is_allowed(timescale=timescale, interval=interval)
        unit_time = assignment.units_per_time_period or "hour"
        resolved_periods = periods if periods is not None else TimePeriods.defaults()
        resolved_calendar = calendar if calendar is not None else _calendar_of(assignment)
        planned = parse_bucket_entry(
            planned_units,
            unit_time=unit_time,
            periods=resolved_periods,
            calendar=resolved_calendar,
        )
        remaining = (
            None
            if remaining_units is None
            else parse_bucket_entry(
                remaining_units,
                unit_time=unit_time,
                periods=resolved_periods,
                calendar=resolved_calendar,
            )
        )
        planned, remaining = linked_bucket_pair(
            link_planned_and_at_completion=link_planned_and_at_completion,
            not_started=not_started,
            planned=planned,
            remaining=remaining,
        )
        value = P6ResourceAssignmentPeriodValue(
            scope=scope,
            assignment_id=assignment.assignment_id,
            activity_id=assignment.activity_id,
            resource_id=assignment.resource_id,
            period_start=str(period_start),
            units=planned,
            cost=_bucket_cost(planned_cost),
            remaining_units=remaining,
            remaining_cost=(
                None if remaining is None or remaining_cost is None else _bucket_cost(remaining_cost)
            ),
            origin="MANUAL",
        )
        stored = self.period_service.save(value)
        result = _period_dto(stored)
        result["period"]["origin"] = stored.origin
        result["period"]["curve"] = assignment_curve(
            item.origin
            for item in self.period_service.list(scope, stored.assignment_id)
        )
        result["period"]["unit_time"] = unit_time
        result["period"]["timescale"] = timescale
        return result

    def spread_future_buckets(
        self,
        *,
        scope: BackendScope,
        assignment_id: str,
        total_units: object,
        period_starts: tuple[str, ...],
        planned_cost: object = None,
        timescale: str = "day",
        interval: str = DEFAULT_TIME_DISTRIBUTED_INTERVAL,
        periods: TimePeriods | None = None,
        calendar: CalendarTimePeriodFactors | None = None,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Spread an entered total evenly over the activity's planned buckets.

        PDF p. 247: "When you enter the total budgeted or planned or remaining units for
        an assignment, the values are spread evenly over the budgeted or planned duration
        of the activity. Then, you can modify the values manually." The spread is the
        starting point the sentence describes, so every bucket it writes is MANUAL and
        stays editable afterwards.
        """

        _require_scope(scope, auth_context)
        _require_write(self.authorization_policy, auth_context)
        assignment = self._require_assignment(scope, assignment_id)
        bucket_write_is_allowed(timescale=timescale, interval=interval)
        unit_time = assignment.units_per_time_period or "hour"
        resolved_periods = periods if periods is not None else TimePeriods.defaults()
        resolved_calendar = calendar if calendar is not None else _calendar_of(assignment)
        total = parse_bucket_entry(
            total_units,
            unit_time=unit_time,
            periods=resolved_periods,
            calendar=resolved_calendar,
        )
        cost = _bucket_cost(planned_cost)
        share_cost = (cost / Decimal(len(tuple(period_starts)))).quantize(
            Decimal("0.000001")
        )
        saved: list[dict[str, Any]] = []
        buckets = spread_total_over_periods(total, period_starts)
        for index, (period, units) in enumerate(buckets):
            last = index == len(buckets) - 1
            value = P6ResourceAssignmentPeriodValue(
                scope=scope,
                assignment_id=assignment.assignment_id,
                activity_id=assignment.activity_id,
                resource_id=assignment.resource_id,
                period_start=period,
                units=units,
                # The last bucket absorbs the rounding remainder so the spread adds up
                # to the entered total exactly, as spread_units already does.
                cost=(cost - share_cost * Decimal(len(buckets) - 1)) if last else share_cost,
                origin="MANUAL",
            )
            saved.append(_period_dto(self.period_service.save(value))["period"])
        result = {
            "contract_version": P6_RESOURCE_WRITE_API_VERSION,
            "kind": "resource_assignment_period_spread",
            "scope": _scope_dto(scope),
            "assignment_id": assignment_id,
            "unit_time": unit_time,
            "timescale": timescale,
            "total_units": str(total),
            "periods": saved,
        }
        return result

    def delete_future_bucket(
        self,
        *,
        scope: BackendScope,
        assignment_id: str,
        period_start: str,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Remove one bucket the user typed (PDF p. 492, "delete").

        The repository refuses the call for a bucket that arrived from a reference file,
        so this leg cannot erase provenance, and an unknown bucket reports as absent
        rather than as a deletion.
        """

        _require_scope(scope, auth_context)
        _require_write(self.authorization_policy, auth_context)
        removed = self.period_service.remove(scope, assignment_id, str(period_start))
        return {
            "contract_version": P6_RESOURCE_WRITE_API_VERSION,
            "kind": "resource_assignment_period_delete",
            "scope": _scope_dto(scope),
            "assignment_id": assignment_id,
            "period_start": str(period_start),
            "deleted": bool(removed),
        }

    def _require_assignment(
        self, scope: BackendScope, assignment_id: str
    ) -> P6ResourceAssignment:
        if self.assignment_service is None:
            raise ValueError("RESOURCE_ASSIGNMENT_WRITE_SERVICE_NOT_CONFIGURED")
        assignment = self.assignment_service.read(scope, assignment_id)
        if assignment is None:
            raise ValueError("RESOURCE_ASSIGNMENT_NOT_FOUND")
        return assignment


def _assignment_dto(item: P6ResourceAssignment) -> dict[str, Any]:
    return {
        "contract_version": P6_RESOURCE_WRITE_API_VERSION,
        "kind": "resource_assignment",
        "scope": _scope_dto(item.scope),
        "assignment": {
            "assignment_id": item.assignment_id,
            "activity_id": item.activity_id,
            "resource_id": item.resource_id,
            "role_id": item.role_id,
            "units": item.units,
            "actual_units": item.actual_units,
            "remaining_units": item.remaining_units,
            "planned_cost": item.planned_cost,
            "actual_cost": item.actual_cost,
            "remaining_cost": item.remaining_cost,
            "unit": item.unit,
            "currency": item.currency,
            "calendar_id": item.calendar_id,
            "calendar_version": item.calendar_version,
            "note": item.note,
            "is_driving": item.is_driving,
            "units_per_time": item.units_per_time,
            "units_per_time_period": item.units_per_time_period,
            "hours_per_units_time_period": item.hours_per_units_time_period,
        },
    }


def _period_dto(item: P6ResourceAssignmentPeriodValue) -> dict[str, Any]:
    return {
        "contract_version": P6_RESOURCE_WRITE_API_VERSION,
        "kind": "resource_assignment_period",
        "scope": _scope_dto(item.scope),
        "period": {
            "assignment_id": item.assignment_id,
            "activity_id": item.activity_id,
            "resource_id": item.resource_id,
            "period_start": item.period_start,
            "units": item.units,
            "cost": item.cost,
            # The second series the 'Edit Future Periods' box names, reported as absent
            # rather than as zero when the assignment carries no separate remaining plan.
            "remaining_units": item.remaining_units,
            "remaining_cost": item.remaining_cost,
            "origin": item.origin,
        },
    }


__all__ = ["P6_RESOURCE_WRITE_API_VERSION", "P6ResourceWriteAPI"]
