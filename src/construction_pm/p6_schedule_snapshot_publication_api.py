from __future__ import annotations

"""Authenticated API boundary for publishing authoritative schedule snapshots."""

from dataclasses import dataclass
from typing import Any, Protocol

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .authoritative_schedule_input_composer import (
    ScheduleInputCompositionError,
)
from .calendar_master_repository import CalendarMasterRepository
from .project_schedule_settings_repository import (
    ProjectScheduleSettings,
    ProjectScheduleSettingsPersistenceError,
    ProjectScheduleSettingsRepository,
    _schedule_options_payload,
)
from .schedule_snapshot_publisher import (
    AuthoritativeScheduleSnapshotPublisher,
    ScheduleSnapshotPublicationError,
)


P6_SCHEDULE_SNAPSHOT_API_VERSION = "p6-schedule-snapshot-api.v1"
P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION = "p6-project-schedule-settings-api.v1"


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


class ProjectCheckoutLease(Protocol):
    """Read the exclusive checkout holder for one project scope, if any."""

    def checked_out_by(self, scope: BackendScope) -> str | None: ...


@dataclass(frozen=True)
class P6ScheduleSnapshotPublicationAPI:
    """Requires scheduling permission and publishes only from fresh persisted reads."""

    publisher: AuthoritativeScheduleSnapshotPublisher
    authorization_policy: AuthorizationPolicy
    project_schedule_settings_repository: ProjectScheduleSettingsRepository
    calendar_repository: CalendarMasterRepository
    checkout_lease: ProjectCheckoutLease | None = None

    def _require_schedule_permission(
        self,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        *,
        minimum: Permission = Permission.PROJECT_SCHEDULE,
    ) -> None:
        """Guard one schedule call at the permission its verb deserves.

        Writing schedule authority (a setting, a snapshot) is the planner
        privilege G57530-01 pp. 61-63 marks in the Permission Matrix, so it keeps
        PROJECT_SCHEDULE. Reading the Schedule Settings window is a view of a
        project this account is already authorized to open, and p. 74 gives the
        Read Only profile exactly that: «فقط مشاهده» across the modules it can
        reach. A member that can list the project's WBS and activities must not be
        refused the settings row those windows describe.
        """

        _require_scope(scope, auth_context)
        if not self.authorization_policy.is_allowed(auth_context, minimum):
            raise AuthorizationError(
                f"authorization denied for permission={minimum.value}"
            )

    @staticmethod
    def _settings_dto(settings: ProjectScheduleSettings) -> dict[str, Any]:
        return {
            "contract_version": P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION,
            "kind": "project_schedule_settings",
            "scope": {
                "tenant_id": settings.scope.tenant_id,
                "project_id": settings.scope.project_id,
                "project_revision": settings.scope.project_revision,
            },
            "record_revision": settings.record_revision,
            "mode": settings.mode.value,
            "project_calendar": {
                "calendar_id": settings.project_calendar.calendar_id,
                "calendar_version": settings.project_calendar.calendar_version,
                "kind": settings.project_calendar.kind,
                "system": settings.project_calendar.system.value,
            },
            "project_start": settings.project_start.isoformat(),
            "project_finish": (
                None if settings.project_finish is None else settings.project_finish.isoformat()
            ),
            "schedule_options": _schedule_options_payload(settings.schedule_options),
            "project_leveling_priority": settings.project_leveling_priority,
            # Help Ch.16 printed p.13 of 79: the Calculations tab's link option is a project
            # fact, so the read model hands it to the panel that paints that tab.
            "link_planned_and_at_completion": settings.link_planned_and_at_completion,
        }

    def save_settings(
        self,
        scope: BackendScope,
        *,
        settings: ProjectScheduleSettings,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        self._require_schedule_permission(scope, auth_context)
        if settings.scope != scope:
            raise ProjectScheduleSettingsPersistenceError("SETTINGS_SCOPE_MISMATCH")
        if self.checkout_lease is not None:
            holder = self.checkout_lease.checked_out_by(scope)
            if holder is not None and holder != auth_context.user_id:
                raise ProjectScheduleSettingsPersistenceError(
                    "PROJECT_CHECKED_OUT_BY_OTHER"
                )
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 0:
            raise ProjectScheduleSettingsPersistenceError("INVALID_EXPECTED_REVISION")
        try:
            settings.validate()
            # The project calendar is a stored reference. Reject a missing or
            # wrong-kind reference when the setting is saved instead of letting
            # the next schedule run discover it, so the persisted settings never
            # point at a calendar this project cannot resolve.
            reference = settings.project_calendar
            calendar = self.calendar_repository.get(
                scope, reference.calendar_id, reference.calendar_version
            )
            if calendar is None:
                raise ProjectScheduleSettingsPersistenceError(
                    "PROJECT_CALENDAR_NOT_FOUND"
                )
            if calendar.kind != reference.kind:
                raise ProjectScheduleSettingsPersistenceError(
                    "PROJECT_CALENDAR_KIND_MISMATCH"
                )
            stored = self.project_schedule_settings_repository.save(
                settings,
                expected_revision=expected_revision,
            )
        except ProjectScheduleSettingsPersistenceError:
            raise
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise ProjectScheduleSettingsPersistenceError(
                f"INVALID_PROJECT_SCHEDULE_SETTINGS:{exc}"
            ) from exc
        return self._settings_dto(stored)

    def get_settings(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        self._require_schedule_permission(scope, auth_context, minimum=Permission.PROJECT_READ)
        try:
            settings = self.project_schedule_settings_repository.get(scope)
        except ProjectScheduleSettingsPersistenceError:
            raise
        if settings is None:
            return None
        return self._settings_dto(settings)

    def publish(
        self,
        scope: BackendScope,
        *,
        timezone_name: str,
        auth_context: AuthorizationContext,
        request_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        self._require_schedule_permission(scope, auth_context)
        try:
            result = self.publisher.publish(
                scope,
                timezone_name=timezone_name,
                actor_id=auth_context.user_id,
                request_id=request_id,
                idempotency_key=idempotency_key,
            )
        except (ScheduleSnapshotPublicationError, ScheduleInputCompositionError):
            raise
        return {
            "contract_version": P6_SCHEDULE_SNAPSHOT_API_VERSION,
            "kind": "schedule_input_snapshot",
            "scope": {
                "tenant_id": result.scope.tenant_id,
                "project_id": result.scope.project_id,
                "project_revision": result.scope.project_revision,
            },
            "snapshot_id": result.snapshot_id,
            "snapshot_hash": result.snapshot_hash,
            "calculation_identity": result.calculation_identity,
            "created_at": result.created_at.isoformat(),
        }


__all__ = [
    "P6_SCHEDULE_SNAPSHOT_API_VERSION",
    "P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION",
    "P6ScheduleSnapshotPublicationAPI",
]
