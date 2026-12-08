from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .p6_financial_period_calendar_repository import (
    P6FinancialPeriodCalendar,
    P6FinancialPeriodCalendarApplicationService,
)

P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION = "p6-financial-period-calendar-api.v1"

# G57535-02 printed p.24 names the privilege that owns this register: "You must have
# the Add/Edit/Delete Financial Period Calendars global privilege to add or edit data
# in the Financial Periods dialog box." The catalogue already carries it (Calendars
# group), so a write path that only checks project write would be weaker than the
# guide. ``privilege_check`` is the seam the runtime plugs its security profiles into.
FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE = (
    "global.add_edit_delete_financial_period_calendars"
)


def _require_tenant(tenant_id: str, auth_context: AuthorizationContext) -> None:
    """A calendar register belongs to one organization, never to another."""

    auth_context.validate()
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise AuthorizationError("INVALID_TENANT_ID")
    if tenant_id != auth_context.tenant_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _require_permission(
    policy: AuthorizationPolicy,
    auth_context: AuthorizationContext,
    permission: Permission,
) -> None:
    if not policy.is_allowed(auth_context, permission):
        raise AuthorizationError(f"authorization denied for permission={permission.value}")


def _calendar_dto(calendar: P6FinancialPeriodCalendar) -> dict[str, Any]:
    return {
        "contract_version": P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION,
        "kind": "p6_financial_period_calendar",
        "tenant_id": calendar.tenant_id,
        "financial_period_calendar": {
            "calendar_id": calendar.calendar_id,
            "name": calendar.name,
            "is_default": calendar.is_default,
        },
    }


@dataclass(frozen=True)
class P6FinancialPeriodCalendarAPI:
    """Typed boundary over the organization's financial period calendar register.

    Reads need the ordinary project-read grant the rest of the Administration window
    already requires. Writes additionally need the global privilege the printed note
    names, when the runtime can answer that question.
    """

    service: P6FinancialPeriodCalendarApplicationService
    authorization_policy: AuthorizationPolicy
    privilege_check: Callable[[AuthorizationContext, str], bool] | None = None

    def _require_read(self, tenant_id: str, auth_context: AuthorizationContext) -> None:
        _require_tenant(tenant_id, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)

    def _require_write(self, tenant_id: str, auth_context: AuthorizationContext) -> None:
        _require_tenant(tenant_id, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        if self.privilege_check is None:
            return
        if not self.privilege_check(auth_context, FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE):
            raise AuthorizationError(
                f"authorization denied for privilege={FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE}"
            )

    def list(
        self, tenant_id: str, *, auth_context: AuthorizationContext
    ) -> dict[str, Any]:
        """Admin, Financial Period Calendars: the dialog lists the organization's calendars."""

        self._require_read(tenant_id, auth_context)
        stored = self.service.list(tenant_id)
        return {
            "contract_version": P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION,
            "kind": "p6_financial_period_calendar_list",
            "tenant_id": tenant_id,
            "financial_period_calendars": [_calendar_dto(item) for item in stored],
            "default_calendar_id": next(
                (item.calendar_id for item in stored if item.is_default),
                None,
            ),
        }

    def get(
        self, tenant_id: str, calendar_id: str, *, auth_context: AuthorizationContext
    ) -> dict[str, Any] | None:
        self._require_read(tenant_id, auth_context)
        calendar = self.service.read(tenant_id, calendar_id)
        return None if calendar is None else _calendar_dto(calendar)

    def save(
        self, calendar: P6FinancialPeriodCalendar, *, auth_context: AuthorizationContext
    ) -> dict[str, Any]:
        """Add (p.21) or Modify (p.22 step 2) one calendar of the register."""

        self._require_write(calendar.tenant_id, auth_context)
        return _calendar_dto(self.service.save(calendar))

    def delete(
        self,
        tenant_id: str,
        calendar_id: str,
        *,
        auth_context: AuthorizationContext,
        has_periods: Callable[[str, str], bool],
    ) -> dict[str, Any]:
        self._require_write(tenant_id, auth_context)
        return {
            "contract_version": P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION,
            "kind": "p6_financial_period_calendar_delete",
            "tenant_id": tenant_id,
            "calendar_id": calendar_id,
            "deleted": self.service.delete(tenant_id, calendar_id, has_periods=has_periods),
        }

    def assign(
        self,
        tenant_id: str,
        project_id: str,
        calendar_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Ch.14, Assign Financial Period Calendars: OK assigns the selected calendar."""

        self._require_write(tenant_id, auth_context)
        self.service.assign(tenant_id, project_id, calendar_id)
        calendar = self.service.read(tenant_id, calendar_id)
        assert calendar is not None  # assign() refuses an unknown calendar
        return {
            "contract_version": P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION,
            "kind": "p6_financial_period_calendar_assignment",
            "tenant_id": tenant_id,
            "project_id": project_id,
            "calendar_id": calendar_id,
            "assigned": True,
            "financial_period_calendar": _calendar_dto(calendar)["financial_period_calendar"],
        }

    def unassign(
        self, tenant_id: str, project_id: str, *, auth_context: AuthorizationContext
    ) -> dict[str, Any]:
        self._require_write(tenant_id, auth_context)
        self.service.unassign(tenant_id, project_id)
        # The answer states the state that holds afterwards: the project has no
        # calendar of its own again, so the default one is in force (p.21 step 4).
        return {
            "contract_version": P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION,
            "kind": "p6_financial_period_calendar_assignment",
            "tenant_id": tenant_id,
            "project_id": project_id,
            "calendar_id": None,
            "assigned": False,
        }

    def effective(
        self, tenant_id: str, project_id: str, *, auth_context: AuthorizationContext
    ) -> dict[str, Any]:
        """The calendar the project's periods live in: assigned, else the default.

        p.21 step 4 makes the default calendar the one a new or imported project gets,
        so an unassigned project still has a calendar in force.
        """

        self._require_read(tenant_id, auth_context)
        calendar = self.service.effective_calendar(tenant_id, project_id)
        return {
            "contract_version": P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION,
            "kind": "p6_financial_period_calendar_effective",
            "tenant_id": tenant_id,
            "project_id": project_id,
            "calendar_id": None if calendar is None else calendar.calendar_id,
            "assigned": self.service.assignment(tenant_id, project_id) is not None,
            **(
                {"financial_period_calendar": _calendar_dto(calendar)["financial_period_calendar"]}
                if calendar is not None
                else {}
            ),
        }


__all__ = [
    "FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE",
    "P6_FINANCIAL_PERIOD_CALENDAR_API_VERSION",
    "P6FinancialPeriodCalendarAPI",
]
