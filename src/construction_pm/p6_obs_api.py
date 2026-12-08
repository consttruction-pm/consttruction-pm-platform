"""Versioned API over the enterprise responsibility-structure hierarchy."""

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
from .p6_data_limits import (
    P6DataLimitPolicy,
    chain_depth,
    limits_or_defaults as data_limits_for,
)
from .p6_obs_repository import P6OBSApplicationService, P6OBSNode

P6_OBS_NODE_API_VERSION = "p6-obs-node-api.v1"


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


def _dto(node: P6OBSNode) -> dict[str, Any]:
    return {
        "contract_version": P6_OBS_NODE_API_VERSION,
        "kind": "p6_obs_node",
        "obs_node": {
            "obs_id": node.obs_id,
            "parent_obs_id": node.parent_obs_id,
            "code": node.code,
            "name": node.name,
            "manager_user_id": node.manager_user_id,
            "sequence_number": node.sequence_number,
        },
    }


@dataclass(frozen=True)
class P6OBSNodeAPI:
    """Scoped API over the tenant-wide responsibility-structure store."""

    service: P6OBSApplicationService
    authorization_policy: AuthorizationPolicy
    # G57530-01 §4 p. 38: OBS tree maximum levels (G57535-02 p. 566, 1-25). The
    # structure is tenant-wide, so the ceiling is the one on the preferences row the
    # write is authorized against - the same (tenant, project) scoping open item the
    # ID Lengths tab records for Project ID.
    data_limits: P6DataLimitPolicy | None = None

    def save(
        self, node: P6OBSNode, *, auth_context: AuthorizationContext
    ) -> dict[str, Any]:
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_WRITE
        )
        if node.tenant_id != auth_context.tenant_id:
            raise AuthorizationError("CROSS_SCOPE_ACCESS")
        parent_of = {
            item.obs_id: item.parent_obs_id
            for item in self.service.list(auth_context.tenant_id)
            if item.obs_id != node.obs_id
        }
        data_limits_for(
            self.data_limits,
            auth_context.tenant_id,
            auth_context.project_id,
            actor_roles=auth_context.roles,
        ).check_depth("obs_levels", chain_depth(node.parent_obs_id, parent_of.get))
        return _dto(self.service.save(node))

    def get(
        self,
        scope: BackendScope,
        obs_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        node = self.service.read(auth_context.tenant_id, obs_id)
        return None if node is None else _dto(node)

    def list(
        self, scope: BackendScope, *, auth_context: AuthorizationContext
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        return {
            "contract_version": P6_OBS_NODE_API_VERSION,
            "obs_nodes": [
                _dto(node)["obs_node"]
                for node in self.service.list(auth_context.tenant_id)
            ],
        }


__all__ = ["P6_OBS_NODE_API_VERSION", "P6OBSNodeAPI"]
