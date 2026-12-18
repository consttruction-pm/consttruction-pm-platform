from __future__ import annotations

"""Versioned API boundary for baseline summary-role assignment (BAS-001)."""

from dataclasses import dataclass
from typing import Any

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_baseline_assignment import (
    BASELINE_CURRENT_SOURCE_ROLES,
    BASELINE_SOURCE_BASELINE,
    P6BaselineAssignmentError,
    P6BaselineAssignmentService,
    require_baseline_role,
    require_baseline_source,
)

P6_BASELINE_ASSIGNMENT_API_VERSION = "p6-baseline-assignment-api.v1"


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


def _require_contract(contract_version: str) -> None:
    if contract_version != P6_BASELINE_ASSIGNMENT_API_VERSION:
        raise P6BaselineAssignmentError("BASELINE_ASSIGNMENT_CONTRACT_VERSION_UNSUPPORTED")


def _require_revision(scope: BackendScope, expected_revision: int) -> None:
    if (
        isinstance(expected_revision, bool)
        or not isinstance(expected_revision, int)
        or expected_revision < 0
    ):
        raise P6BaselineAssignmentError("BASELINE_ASSIGNMENT_REVISION_INVALID")
    if expected_revision != scope.project_revision:
        raise P6BaselineAssignmentError("BASELINE_ASSIGNMENT_STALE_REVISION")


def _scope_payload(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


@dataclass(frozen=True)
class P6BaselineAssignmentAPI:
    """Transport boundary over the authoritative role-assignment service."""

    service: P6BaselineAssignmentService
    authorization_policy: AuthorizationPolicy

    def assign(
        self,
        scope: BackendScope,
        role: str,
        baseline_id: str | None,
        *,
        expected_revision: int,
        replace: bool,
        auth_context: AuthorizationContext,
        source_kind: str = BASELINE_SOURCE_BASELINE,
        contract_version: str = P6_BASELINE_ASSIGNMENT_API_VERSION,
    ) -> dict[str, Any]:
        """Fill one slot. ``source_kind`` says whether the value is a snapshot or the live project.

        Help's Assign Baselines dialog names the second case only for the Project Baseline field —
        "If you want to use the current project to summarize baseline project data, select the
        current project" — so a ``CURRENT_PROJECT`` request carries no ``baseline_id`` and is
        refused for the comparison roles here, at the boundary, rather than being quietly accepted
        and dropped by the store.
        """
        _require_contract(contract_version)
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_WRITE
        )
        _require_revision(scope, expected_revision)
        role = require_baseline_role(role)
        source_kind = require_baseline_source(source_kind)
        if source_kind == BASELINE_SOURCE_BASELINE:
            if not isinstance(baseline_id, str) or not baseline_id.strip():
                raise P6BaselineAssignmentError("INVALID_BASELINE_ID")
        else:
            if role not in BASELINE_CURRENT_SOURCE_ROLES:
                raise P6BaselineAssignmentError("BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED")
            if baseline_id not in (None, ""):
                # Refused rather than normalized away: a caller that sends both a snapshot and
                # "current project" has a bug, and silently dropping one half of it would store a
                # choice the operator never made.
                raise P6BaselineAssignmentError("BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN")
            baseline_id = None
        if not isinstance(replace, bool):
            raise P6BaselineAssignmentError("INVALID_REPLACE_FLAG")
        assignment, replaced = self.service.assign(
            scope,
            role,
            baseline_id,
            assigned_by=auth_context.user_id,
            replace=replace,
            source_kind=source_kind,
        )
        return {
            "contract_version": P6_BASELINE_ASSIGNMENT_API_VERSION,
            "kind": "p6_baseline_role_assignment",
            "scope": _scope_payload(scope),
            "role": role,
            "assignment": assignment.to_payload(),
            "replaced": replaced,
        }

    def project_baseline_source(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
        contract_version: str = P6_BASELINE_ASSIGNMENT_API_VERSION,
    ) -> dict[str, Any] | None:
        """The Project Baseline field's value for a summarization run, or ``None`` when unset.

        Reads like every other call here: PROJECT_READ, cross-scope refusal. A caller that cannot
        read the project cannot learn which baseline its run would have used.
        """
        _require_contract(contract_version)
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        return self.service.project_baseline_source(scope)

    def summary(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
        contract_version: str = P6_BASELINE_ASSIGNMENT_API_VERSION,
    ) -> dict[str, Any]:
        _require_contract(contract_version)
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        payload = self.service.summary(scope).to_payload()
        return {
            "contract_version": P6_BASELINE_ASSIGNMENT_API_VERSION,
            "kind": "p6_baseline_summary",
            **payload,
        }

    def history(
        self,
        scope: BackendScope,
        role: str,
        *,
        auth_context: AuthorizationContext,
        contract_version: str = P6_BASELINE_ASSIGNMENT_API_VERSION,
    ) -> dict[str, Any]:
        _require_contract(contract_version)
        _require_scope(scope, auth_context)
        _require_permission(
            self.authorization_policy, auth_context, Permission.PROJECT_READ
        )
        role = require_baseline_role(role)
        rows = self.service.history(scope, role)
        return {
            "contract_version": P6_BASELINE_ASSIGNMENT_API_VERSION,
            "kind": "p6_baseline_role_history",
            "scope": _scope_payload(scope),
            "role": role,
            "history": [row.to_payload() for row in rows],
        }


__all__ = [
    "P6_BASELINE_ASSIGNMENT_API_VERSION",
    "P6BaselineAssignmentAPI",
]
