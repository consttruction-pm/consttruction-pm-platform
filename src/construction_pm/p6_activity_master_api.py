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
from .activity_master_repository import ActivityMaster, ActivityMasterRepository
from .backend_p0.models import BackendScope
from .p6_id_lengths import P6IdLengthPolicy, limits_or_defaults
from .project_checkout import (
    ProjectCheckoutLease,
    require_project_write_ownership,
)
from .project_collaboration import visible_wbs_ids
from .wbs_master_repository import WBSMasterRepository
from .scheduling.activity import (
    ActivityDurationType,
    ActivityLevelingPriority,
    ActivityStatus,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)


P6_ACTIVITY_MASTER_API_VERSION = "p6-activity-master-api.v1"


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _optional_iso(value: date | datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def _scope_dto(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


def _dto(item: ActivityMaster) -> dict[str, Any]:
    return {
        "contract_version": P6_ACTIVITY_MASTER_API_VERSION,
        "kind": "p6_activity_master",
        "scope": _scope_dto(item.scope),
        "activity": {
            "activity_id": item.activity_id,
            "name": item.name,
            "short_name": item.short_name,
            "activity_type": item.activity_type.value,
            "status": item.status.value,
            "status_code": item.status_code.value,
            "duration_value": str(item.duration_value),
            "duration_unit": item.duration_unit.value,
            "duration_type": item.duration_type.value,
            "cost_account_id": item.cost_account_id,
            # RES-006: the activity's own primary resource reference, carried beside
            # the assignment set rather than derived from it.
            "primary_resource_id": item.primary_resource_id,
            "actual_start": _optional_iso(item.actual_start),
            "actual_finish": _optional_iso(item.actual_finish),
            "remaining_duration": item.remaining_duration,
            "remaining_start": _optional_iso(item.remaining_start),
            "percent_complete": item.percent_complete,
            "percent_complete_type": item.percent_complete_type.value,
            "expected_finish": _optional_iso(item.expected_finish),
            "planned_finish": _optional_iso(item.planned_finish),
            # Read back so the Status tab shows what is stored rather than an empty box: these are the
            # two whole days P6 records for an interruption of progress (printed p.4 of 68).
            "suspend_date": _optional_iso(item.suspend_date),
            "resume_date": _optional_iso(item.resume_date),
            "leveling_priority": item.leveling_priority.value,
            "original_duration": item.original_duration,
            "wbs_id": item.wbs_id,
            "record_revision": item.record_revision,
        },
    }


@dataclass(frozen=True)
class P6ActivityMasterAPI:
    """Authenticated application boundary over authoritative Activity Master persistence."""

    repository: ActivityMasterRepository
    authorization_policy: AuthorizationPolicy
    checkout_lease: ProjectCheckoutLease | None = None
    # G57530-01 §4 p. 39: Admin Preferences, ID Lengths tab.
    id_lengths: P6IdLengthPolicy | None = None
    # Only needed to expand a Limited WBS Read grant into the branches below the
    # selected nodes. It stays optional so every existing composition keeps
    # working; without it the grant narrows to exactly the selected nodes rather
    # than falling open.
    wbs_repository: WBSMasterRepository | None = None

    def _visible_wbs_ids(
        self,
        scope: BackendScope,
        auth_context: AuthorizationContext,
    ) -> frozenset[str] | None:
        """In-scope WBS ids for this caller, or ``None`` when nothing narrows.

        An activity carries the ``wbs_id`` of the branch it hangs off, so the
        same tree rule that hides nodes from the WBS read hides the work
        recorded inside them.
        """

        if not auth_context.wbs_scope_limited:
            return None
        if self.wbs_repository is None:
            return visible_wbs_ids(auth_context.wbs_roots, ())
        return visible_wbs_ids(
            auth_context.wbs_roots,
            ((node.wbs_id, node.parent_wbs_id) for node in self.wbs_repository.list(scope)),
        )

    def create(
        self,
        activity: ActivityMaster,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(activity.scope, auth_context)
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
            raise AuthorizationError("authorization denied for permission=project.write")
        require_project_write_ownership(self.checkout_lease, activity.scope, auth_context)
        limits_or_defaults(
            self.id_lengths,
            activity.scope.tenant_id,
            activity.scope.project_id,
            actor_roles=auth_context.roles,
        ).check("activity_id", activity.activity_id)
        return _dto(self.repository.save(activity, expected_revision=0))

    def update(
        self,
        activity: ActivityMaster,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(activity.scope, auth_context)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ValueError("EXPECTED_REVISION_REQUIRED")
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
            raise AuthorizationError("authorization denied for permission=project.write")
        require_project_write_ownership(self.checkout_lease, activity.scope, auth_context)
        # The guide's Note: a lowered maximum blocks the next edit of an
        # existing code too, without touching the stored row.
        limits_or_defaults(
            self.id_lengths,
            activity.scope.tenant_id,
            activity.scope.project_id,
            actor_roles=auth_context.roles,
        ).check("activity_id", activity.activity_id)
        return _dto(self.repository.save(activity, expected_revision=expected_revision))

    def get(
        self,
        scope: BackendScope,
        activity_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_READ):
            raise AuthorizationError("authorization denied for permission=project.read")
        item = self.repository.get(scope, activity_id)
        if item is None:
            return None
        visible = self._visible_wbs_ids(scope, auth_context)
        if visible is not None and item.wbs_id is not None and item.wbs_id not in visible:
            # Indistinguishable from "no such activity", so the read cannot be
            # used to probe a hidden branch.
            return None
        return _dto(item)

    def list(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_READ):
            raise AuthorizationError("authorization denied for permission=project.read")
        visible = self._visible_wbs_ids(scope, auth_context)
        return tuple(
            _dto(item)
            for item in self.repository.list(scope)
            # An activity with no WBS assignment belongs to no branch, so a
            # scoped grant neither reveals nor hides it.
            if visible is None or item.wbs_id is None or item.wbs_id in visible
        )


__all__ = ["P6_ACTIVITY_MASTER_API_VERSION", "P6ActivityMasterAPI"]
