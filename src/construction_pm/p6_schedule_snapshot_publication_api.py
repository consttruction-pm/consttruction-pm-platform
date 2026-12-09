from __future__ import annotations

"""Authenticated API boundary for publishing authoritative schedule snapshots."""

import hashlib
import json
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
from .schedule_input_snapshot_repository import ScheduleInputSnapshot
from .schedule_snapshot_publisher import (
    AuthoritativeScheduleSnapshotPublisher,
    PublishedScheduleSnapshot,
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


SNAPSHOT_COLLECTION_FIELDS = (
    "activities",
    "relationships",
    "activity_calendar_assignments",
    "relationship_lag_calendar_assignments",
    "constraints",
)


def snapshot_input_counts(snapshot: ScheduleInputSnapshot) -> dict[str, int]:
    """Count what the published input actually carries, from the stored bytes.

    The numbers come out of ``canonical_payload`` — the exact string the snapshot
    hash was taken over — rather than from a fresh compose. A compose would
    report the repository's current state and silently break the parity claim
    this exists to support: the whole point of a snapshot is that the count a
    client is shown belongs to the input the engine ran on.
    """

    payload = json.loads(snapshot.canonical_payload)
    if not isinstance(payload, dict):
        raise ScheduleSnapshotPublicationError("SNAPSHOT_PAYLOAD_NOT_A_MAPPING")
    counts: dict[str, int] = {}
    for field in SNAPSHOT_COLLECTION_FIELDS:
        value = payload.get(field, [])
        if not isinstance(value, list):
            raise ScheduleSnapshotPublicationError(
                f"SNAPSHOT_PAYLOAD_COLLECTION_INVALID:{field}"
            )
        counts[field] = len(value)
    return counts


def activity_id_digest(snapshot: ScheduleInputSnapshot) -> str:
    """Digest of the sorted activity-id set published inside ``snapshot``.

    Lets a read-only client check *which* activities the count covers, not just
    how many, without shipping 180+ ids per request: the same digest recomputed
    over the stored activity records or over a FACT query's ``activities`` map is
    an id-set equality check.
    """

    payload = json.loads(snapshot.canonical_payload)
    activities = payload.get("activities") if isinstance(payload, dict) else None
    if not isinstance(activities, list):
        raise ScheduleSnapshotPublicationError("SNAPSHOT_PAYLOAD_COLLECTION_INVALID:activities")
    ids: list[str] = []
    for activity in activities:
        # ``AuthoritativeScheduleInput.__post_init__`` builds its identity set
        # from ``activity.id`` (authoritative_schedule.py:173), so the canonical
        # payload carries the id under "id".
        activity_id = activity.get("id") if isinstance(activity, dict) else None
        if not isinstance(activity_id, str) or not activity_id:
            raise ScheduleSnapshotPublicationError("SNAPSHOT_ACTIVITY_IDENTITY_INVALID")
        ids.append(activity_id)
    if len(set(ids)) != len(ids):
        raise ScheduleSnapshotPublicationError("SNAPSHOT_ACTIVITY_ID_DUPLICATED")
    return hashlib.sha256("\n".join(sorted(ids)).encode("utf-8")).hexdigest()


def _snapshot_dto(
    published: PublishedScheduleSnapshot,
    snapshot: ScheduleInputSnapshot,
    *,
    kind: str,
) -> dict[str, Any]:
    return {
        "contract_version": P6_SCHEDULE_SNAPSHOT_API_VERSION,
        "kind": kind,
        "scope": {
            "tenant_id": published.scope.tenant_id,
            "project_id": published.scope.project_id,
            "project_revision": published.scope.project_revision,
        },
        "snapshot_id": published.snapshot_id,
        "snapshot_hash": published.snapshot_hash,
        "calculation_identity": published.calculation_identity,
        "created_at": published.created_at.isoformat(),
        "record_revision": snapshot.record_revision,
        "calculation_identity_version": snapshot.calculation_identity_version,
        "activity_id_digest": activity_id_digest(snapshot),
        **snapshot_input_counts(snapshot),
    }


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
        return _snapshot_dto(
            result,
            self.publisher.record(scope, result.snapshot_id),
            kind="schedule_input_snapshot",
        )

    def latest(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Read the newest published snapshot summary for ``scope``.

        Read-only by construction: it needs PROJECT_READ, the same bar Help v26
        p. 74 gives the Read Only profile for the Schedule windows, and it takes
        its numbers from records that are already stored. This is the surface a
        viewer - or the schedule panel's cache - uses to learn which authoritative
        input a count came from without publishing one.
        """

        self._require_schedule_permission(scope, auth_context, minimum=Permission.PROJECT_READ)
        snapshot, context = self.publisher.latest_records(scope)
        return _snapshot_dto(
            PublishedScheduleSnapshot.from_records(snapshot, context),
            snapshot,
            kind="schedule_input_snapshot_summary",
        )


__all__ = [
    "P6_SCHEDULE_SNAPSHOT_API_VERSION",
    "P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION",
    "SNAPSHOT_COLLECTION_FIELDS",
    "P6ScheduleSnapshotPublicationAPI",
    "activity_id_digest",
    "snapshot_input_counts",
]
