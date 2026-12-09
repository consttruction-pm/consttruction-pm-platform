from __future__ import annotations

"""Versioned API boundary for assigning a calendar to an activity.

The assignment table is the only place that says which calendar an activity is
scheduled on, and until now only the importer wrote it. This boundary makes the
same write reachable to authenticated callers under optimistic revision, and
refuses a calendar that cannot schedule anything: a master without a stored
definition is visible in the catalogue but explicitly not schedulable.
"""

from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any, Protocol

from .activity_master_repository import ActivityMasterRepository
from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .backend_p0.transactions import TransactionManager
from .calendar_master_repository import (
    ActivityCalendarAssignmentMaster,
    CalendarMasterRepository,
)
from .calendar_snapshot_repository import CalendarSnapshotRepository

P6_CALENDAR_ASSIGNMENT_API_VERSION = "p6-calendar-assignment-api.v1"


class P6CalendarAssignmentAPIError(ValueError):
    pass


class CalendarAssignmentRepository(Protocol):
    def save_activity(
        self,
        assignment: ActivityCalendarAssignmentMaster,
        expected_revision: int | None = None,
    ) -> ActivityCalendarAssignmentMaster: ...

    def get_activity(
        self, scope: BackendScope, activity_id: str
    ) -> ActivityCalendarAssignmentMaster | None: ...

    def list_activities(
        self, scope: BackendScope
    ) -> tuple[ActivityCalendarAssignmentMaster, ...]: ...


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if (
        scope.tenant_id != auth_context.tenant_id
        or scope.project_id != auth_context.project_id
    ):
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _require_permission(
    policy: AuthorizationPolicy,
    auth_context: AuthorizationContext,
    permission: Permission,
) -> None:
    if not policy.is_allowed(auth_context, permission):
        raise AuthorizationError(
            f"authorization denied for permission={permission.value}"
        )


def _require_text(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise P6CalendarAssignmentAPIError(code)
    return value.strip()


def _assignment_payload(
    assignment: ActivityCalendarAssignmentMaster,
) -> dict[str, Any]:
    return {
        "activity_id": assignment.activity_id,
        "calendar_id": assignment.calendar_id,
        "calendar_version": assignment.calendar_version,
        "record_revision": assignment.record_revision,
    }


def _scope_payload(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


@dataclass(frozen=True)
class P6CalendarAssignmentAPI:
    """Authenticated boundary over the activity calendar assignment table."""

    assignment_repository: CalendarAssignmentRepository
    calendar_repository: CalendarMasterRepository
    snapshot_repository: CalendarSnapshotRepository
    activity_repository: ActivityMasterRepository
    authorization_policy: AuthorizationPolicy
    transaction_manager: TransactionManager | None = None

    def assign(
        self,
        scope: BackendScope,
        *,
        activity_id: str,
        calendar_id: str,
        calendar_version: str,
        auth_context: AuthorizationContext,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Point an activity at a stored, schedulable calendar version."""
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_WRITE
        )
        if expected_revision is not None and (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0
        ):
            raise P6CalendarAssignmentAPIError(
                "CALENDAR_ASSIGNMENT_EXPECTED_REVISION_INVALID"
            )
        activity = _require_text(activity_id, "CALENDAR_ASSIGNMENT_ACTIVITY_INVALID")
        calendar = _require_text(calendar_id, "CALENDAR_ASSIGNMENT_CALENDAR_INVALID")
        version = _require_text(
            calendar_version, "CALENDAR_ASSIGNMENT_CALENDAR_VERSION_INVALID"
        )
        if self.activity_repository.get(scope, activity) is None:
            raise P6CalendarAssignmentAPIError("CALENDAR_ASSIGNMENT_ACTIVITY_NOT_FOUND")
        master = self.calendar_repository.get(scope, calendar, version)
        if master is None:
            raise P6CalendarAssignmentAPIError("CALENDAR_ASSIGNMENT_CALENDAR_NOT_FOUND")
        if self.snapshot_repository.get(master) is None:
            raise P6CalendarAssignmentAPIError(
                "CALENDAR_ASSIGNMENT_CALENDAR_DEFINITION_MISSING"
            )
        with self._transaction():
            stored = self.assignment_repository.save_activity(
                ActivityCalendarAssignmentMaster(scope, activity, calendar, version),
                expected_revision,
            )
        return {
            "contract_version": P6_CALENDAR_ASSIGNMENT_API_VERSION,
            "kind": "activity_calendar_assignment",
            "scope": _scope_payload(scope),
            "assignment": _assignment_payload(stored),
        }

    def get(
        self, scope: BackendScope, activity_id: str, *, auth_context: AuthorizationContext
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        stored = self.assignment_repository.get_activity(scope, activity_id)
        if stored is None:
            return None
        return {
            "contract_version": P6_CALENDAR_ASSIGNMENT_API_VERSION,
            "kind": "activity_calendar_assignment",
            "scope": _scope_payload(scope),
            "assignment": _assignment_payload(stored),
        }

    def list(
        self, scope: BackendScope, *, auth_context: AuthorizationContext
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        return {
            "contract_version": P6_CALENDAR_ASSIGNMENT_API_VERSION,
            "kind": "activity_calendar_assignment_catalog",
            "scope": _scope_payload(scope),
            "assignments": [
                _assignment_payload(item)
                for item in self.assignment_repository.list_activities(scope)
            ],
        }

    def _transaction(self):
        # Without a manager the repository keeps its own commit behaviour; with
        # one, the assignment joins the caller's application transaction.
        if self.transaction_manager is None:
            return nullcontext()
        return self.transaction_manager.transaction()


__all__ = [
    "P6_CALENDAR_ASSIGNMENT_API_VERSION",
    "CalendarAssignmentRepository",
    "P6CalendarAssignmentAPI",
    "P6CalendarAssignmentAPIError",
]
