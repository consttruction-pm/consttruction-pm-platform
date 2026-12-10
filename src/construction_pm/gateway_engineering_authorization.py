"""Gateway authorization decided by the canonical Engineering permission model.

The Universal AI Gateway takes any object exposing ``allowed(principal, contract)``.
The Qoder path was previously bound to an authorizer that returned ``True``, so
neither discovery nor invocation was authorized by anything. This module binds the
Gateway to the same account-type, project-membership and permission rules the
Engineering web surface applies, through the same policy object.

No permission is invented here. A contract whose ``permission`` is not a member of
:class:`construction_pm.application.authorization.Permission` is refused, so an
unmapped capability is unreachable rather than quietly widened.
"""
from __future__ import annotations

from .ai_gateway import CapabilityContract, GatewayPrincipal
from .application.authorization import (
    AuthorizationContext,
    Permission,
    default_project_policy,
)


class EngineeringGatewayAuthorizer:
    """Decide every capability against the authenticated account's real standing.

    ``grants`` is the canonical project-collaboration reader. It is consulted on
    every call rather than cached, which is what makes a revoked membership take
    effect on the next request. Without it a Pro User holds nothing in any
    project, because the policy treats a Pro User with no membership row as
    having no grant.
    """

    def __init__(self, *, policy=None, grants=None) -> None:
        self._policy = policy if policy is not None else default_project_policy()
        self._grants = grants

    def permission_for(self, contract: CapabilityContract) -> Permission | None:
        try:
            return Permission(contract.permission)
        except ValueError:
            return None

    def allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        permission = self.permission_for(contract)
        if permission is None:
            return False
        if not principal.tenant_id.strip() or not principal.subject_id.strip():
            return False
        # Every Engineering permission is decided inside one project, and the
        # context refuses an empty one. A principal with no project scope can
        # therefore never reach a capability, whatever its roles claim.
        if not principal.project_id or not principal.project_id.strip():
            return False
        grant = None
        if self._grants is not None:
            grant = self._grants.grant_for(
                principal.tenant_id, principal.project_id, principal.subject_id
            )
        context = AuthorizationContext(
            tenant_id=principal.tenant_id,
            project_id=principal.project_id,
            user_id=principal.subject_id,
            roles=frozenset(principal.roles),
            account_type=getattr(principal, "account_type", "") or "",
        ).with_grant(grant)
        return self._policy.is_allowed(context, permission) is True


__all__ = ["EngineeringGatewayAuthorizer"]
