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
from .p6_id_lengths import P6IdLengthPolicy, limits_or_defaults
from .p6_data_limits import (
    P6DataLimitPolicy,
    chain_depth,
    limits_or_defaults as data_limits_for,
)
from .project_checkout import (
    ProjectCheckoutLease,
    require_project_write_ownership,
)
from .project_collaboration import visible_wbs_ids
from .wbs_master_repository import (
    PercentCompleteTechnique,
    WBSMaster,
    WBSMasterRepository,
    WBSMilestone,
    weighted_percent_complete,
)


P6_WBS_MASTER_API_VERSION = "p6-wbs-master-api.v1"

DELETE_ACTIVITY_ACTIONS = ("reject", "reassign_to_parent")


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _scope_dto(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


def _milestone_dto(item: WBSMilestone) -> dict[str, Any]:
    return {
        "milestone_id": item.milestone_id,
        "name": item.name,
        "weight": float(item.weight),
        "completed": item.completed,
        "sequence_number": item.sequence_number,
        "record_revision": item.record_revision,
    }


def _dto(
    item: WBSMaster, milestones: tuple[WBSMilestone, ...] | None = None
) -> dict[str, Any]:
    loaded = milestones or ()
    percent = (
        weighted_percent_complete(loaded)
        if item.percent_complete_technique is PercentCompleteTechnique.MILESTONES
        else None
    )
    return {
        "contract_version": P6_WBS_MASTER_API_VERSION,
        "kind": "p6_wbs_master",
        "scope": _scope_dto(item.scope),
        "wbs": {
            "wbs_id": item.wbs_id,
            "parent_kind": item.parent_kind.value,
            "parent_wbs_id": item.parent_wbs_id,
            "code": item.code,
            "name": item.name,
            "sequence_number": item.sequence_number,
            "record_revision": item.record_revision,
            "status": item.status.value,
            "percent_complete_technique": item.percent_complete_technique.value,
            "percent_complete": percent,
        },
        "milestones": [_milestone_dto(entry) for entry in loaded],
    }


@dataclass(frozen=True)
class P6WBSMasterAPI:
    """Authenticated application boundary for canonical WBS master data."""

    repository: WBSMasterRepository
    authorization_policy: AuthorizationPolicy
    checkout_lease: ProjectCheckoutLease | None = None
    # G57530-01 §4 p. 39: WBS Code maximum characters.
    id_lengths: P6IdLengthPolicy | None = None
    # G57530-01 §4 p. 38: EPS/WBS tree maximum levels (G57535-02 p. 565, 1-50).
    data_limits: P6DataLimitPolicy | None = None

    def _visible_wbs_ids(
        self,
        scope: BackendScope,
        auth_context: AuthorizationContext,
    ) -> frozenset[str] | None:
        """In-scope WBS ids for this caller, or ``None`` when nothing narrows.

        Only Limited WBS Read narrows the structure, and it is narrowed here in
        the application boundary rather than in the browser: the brief is that
        an out-of-scope branch must not be *retrievable*, so the read itself has
        to drop it. An owner, a Write member and the platform owner all keep
        ``wbs_scope_limited`` false and see the whole tree unchanged.
        """

        if not auth_context.wbs_scope_limited:
            return None
        return visible_wbs_ids(
            auth_context.wbs_roots,
            ((node.wbs_id, node.parent_wbs_id) for node in self.repository.list(scope)),
        )

    def _check_depth(self, item: WBSMaster, actor_roles: frozenset) -> None:
        """Refuse a WBS element the tab's ceiling would not allow.

        G57530-01 §4 p. 38 puts this on the Data Limits tab and G57535-02 p. 565
        bounds it: "EPS/WBS tree maximum levels: Specify the maximum number of
        hierarchy levels for the enterprise project structure (EPS) and work
        breakdown structures (WBS). Valid values are 1-50." CUBI has no separate EPS
        write path, so the one field governs the WBS tree, and a node hung straight
        off the project is level 1 - a ceiling of 1 means "roots only".

        The walk reads the stored tree, so the element being written is excluded by
        id: an update that re-parents a node measures the new position rather than
        counting the node twice.
        """

        parent_of = {
            node.wbs_id: node.parent_wbs_id
            for node in self.repository.list(item.scope)
            if node.wbs_id != item.wbs_id
        }
        data_limits_for(
            self.data_limits,
            item.scope.tenant_id,
            item.scope.project_id,
            actor_roles=actor_roles,
        ).check_depth("eps_wbs_levels", chain_depth(item.parent_wbs_id, parent_of.get))

    def create(self, item: WBSMaster, *, auth_context: AuthorizationContext) -> dict[str, Any]:
        _require_scope(item.scope, auth_context)
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
            raise AuthorizationError("authorization denied for permission=project.write")
        require_project_write_ownership(self.checkout_lease, item.scope, auth_context)
        # The tab has a single WBS field; CUBI keeps two typed identifiers on a
        # WBS row - the id the register keys on and the code the WBS column
        # shows - so the one maximum bounds both.
        wbs_limits = limits_or_defaults(
            self.id_lengths,
            item.scope.tenant_id,
            item.scope.project_id,
            actor_roles=auth_context.roles,
        )
        for value in (item.wbs_id, item.code):
            wbs_limits.check("wbs_code", value)
        self._check_depth(item, auth_context.roles)
        return _dto(self.repository.save(item, expected_revision=0))

    def update(
        self,
        item: WBSMaster,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(item.scope, auth_context)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ValueError("EXPECTED_REVISION_REQUIRED")
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
            raise AuthorizationError("authorization denied for permission=project.write")
        require_project_write_ownership(self.checkout_lease, item.scope, auth_context)
        # The tab has a single WBS field; CUBI keeps two typed identifiers on a
        # WBS row - the id the register keys on and the code the WBS column
        # shows - so the one maximum bounds both.
        wbs_limits = limits_or_defaults(
            self.id_lengths,
            item.scope.tenant_id,
            item.scope.project_id,
            actor_roles=auth_context.roles,
        )
        for value in (item.wbs_id, item.code):
            wbs_limits.check("wbs_code", value)
        self._check_depth(item, auth_context.roles)
        stored = self.repository.save(item, expected_revision=expected_revision)
        return _dto(stored, self.repository.list_milestones(item.scope, stored.wbs_id))

    def delete(
        self,
        scope: BackendScope,
        wbs_id: str,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
        activity_action: str = "reject",
    ) -> dict[str, Any]:
        """Delete a WBS node for a current, authorized revision.

        ``activity_action`` selects the V26 delete prompt branch. ``reject``
        refuses an element that still has activity assignments; the CUBI
        extension ``reassign_to_parent`` moves those assignments to the parent
        WBS element in the same transaction before deleting the element. The
        documented "delete the element and its activities" branch is not offered
        because no audited activity-delete capability exists yet.
        """
        _require_scope(scope, auth_context)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ValueError("EXPECTED_REVISION_REQUIRED")
        if activity_action not in DELETE_ACTIVITY_ACTIONS:
            raise ValueError("WBS_DELETE_ACTIVITY_ACTION_INVALID")
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
            raise AuthorizationError("authorization denied for permission=project.write")
        require_project_write_ownership(self.checkout_lease, scope, auth_context)
        reassigned = self.repository.delete(
            scope,
            wbs_id,
            expected_revision=expected_revision,
            reassign_activities_to_parent=activity_action == "reassign_to_parent",
        )
        return {
            "contract_version": P6_WBS_MASTER_API_VERSION,
            "kind": "p6_wbs_master_delete",
            "scope": _scope_dto(scope),
            "wbs_id": wbs_id,
            "deleted": True,
            "activity_action": activity_action,
            "reassigned_activities": reassigned,
        }

    def copy(
        self,
        scope: BackendScope,
        wbs_id: str,
        *,
        target_parent_wbs_id: str,
        root_code: str,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Copy a WBS subtree beneath a target element as new records."""
        _require_scope(scope, auth_context)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ValueError("EXPECTED_REVISION_REQUIRED")
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
            raise AuthorizationError("authorization denied for permission=project.write")
        require_project_write_ownership(self.checkout_lease, scope, auth_context)
        nodes = self.repository.copy_subtree(
            scope,
            wbs_id,
            target_parent_wbs_id=target_parent_wbs_id,
            root_code=root_code,
            expected_revision=expected_revision,
        )
        return {
            "contract_version": P6_WBS_MASTER_API_VERSION,
            "kind": "p6_wbs_copy",
            "scope": _scope_dto(scope),
            "source_wbs_id": wbs_id,
            "target_parent_wbs_id": target_parent_wbs_id,
            "root_wbs_id": nodes[0].wbs_id,
            "wbs_nodes": [
                _dto(node, self.repository.list_milestones(scope, node.wbs_id))
                for node in nodes
            ],
        }

    def get(
        self,
        scope: BackendScope,
        wbs_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_READ):
            raise AuthorizationError("authorization denied for permission=project.read")
        item = self.repository.get(scope, wbs_id)
        if item is None:
            return None
        visible = self._visible_wbs_ids(scope, auth_context)
        if visible is not None and item.wbs_id not in visible:
            # The same answer as "there is no such node". Reporting a distinct
            # error would confirm that the hidden branch exists.
            return None
        return _dto(item, self.repository.list_milestones(scope, wbs_id))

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
            _dto(item, self.repository.list_milestones(scope, item.wbs_id))
            for item in self.repository.list(scope)
            if visible is None or item.wbs_id in visible
        )

    def replace_milestones(
        self,
        scope: BackendScope,
        wbs_id: str,
        milestones: tuple[WBSMilestone, ...],
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 1
        ):
            raise ValueError("EXPECTED_REVISION_REQUIRED")
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_WRITE):
            raise AuthorizationError("authorization denied for permission=project.write")
        require_project_write_ownership(self.checkout_lease, scope, auth_context)
        item, stored = self.repository.replace_milestones(
            scope, wbs_id, milestones, expected_revision=expected_revision
        )
        return _dto(item, stored)


__all__ = ["P6_WBS_MASTER_API_VERSION", "P6WBSMasterAPI"]
