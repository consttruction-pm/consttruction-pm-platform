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
from .p6_code_repository import (
    P6CodeApplicationService,
    P6CodeDefinition,
)
from .p6_data_limits import (
    P6DataLimitPolicy,
    limits_or_defaults as data_limits_for,
)
from .p6_general_settings import (
    P6GeneralSettingsPolicy,
    settings_or_defaults as general_settings_for,
)
from .p6_code_assignment_repository import (
    P6CodeAssignment,
    P6CodeAssignmentApplicationService,
)

P6_CODE_API_VERSION = "p6-code-api.v1"
P6_CODE_ASSIGNMENT_API_VERSION = "p6-code-assignment-api.v1"


def _require_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id or scope.project_id != auth_context.project_id:
        raise AuthorizationError("CROSS_SCOPE_ACCESS")


def _require_permission(
    policy: AuthorizationPolicy,
    auth_context: AuthorizationContext,
    permission: Permission,
) -> None:
    if not policy.is_allowed(auth_context, permission):
        raise AuthorizationError(f"authorization denied for permission={permission.value}")


def _scope_dto(scope: BackendScope) -> dict[str, Any]:
    return {
        "tenant_id": scope.tenant_id,
        "project_id": scope.project_id,
        "project_revision": scope.project_revision,
    }


def _code_dto(definition: P6CodeDefinition) -> dict[str, Any]:
    return {
        "contract_version": P6_CODE_API_VERSION,
        "kind": "p6_code",
        "scope": _scope_dto(definition.scope),
        "code": {
            "code_id": definition.code_id,
            "name": definition.name,
            "subject_area": definition.subject_area,
            "scope_kind": definition.scope_kind,
            "scope_key": definition.scope_key,
            "values": [
                {
                    "value_id": item.value_id,
                    "value": item.value,
                    "description": item.description,
                }
                for item in definition.values
            ],
        },
    }


def _assignment_dto(assignment: P6CodeAssignment) -> dict[str, Any]:
    return {
        "contract_version": P6_CODE_ASSIGNMENT_API_VERSION,
        "kind": "p6_code_assignment",
        "scope": _scope_dto(assignment.scope),
        "assignment": {
            "code_id": assignment.code_id,
            "value_id": assignment.value_id,
            "owner_type": assignment.owner_type,
            "owner_id": assignment.owner_id,
            "metadata": assignment.metadata,
        },
    }


@dataclass(frozen=True)
class P6CodeAPI:
    """Typed authorization/application boundary for persisted P6 code definitions."""

    service: P6CodeApplicationService
    authorization_policy: AuthorizationPolicy
    # G57530-01 §4 p. 39: Maximum activity codes per project.
    data_limits: P6DataLimitPolicy | None = None
    # G57530-01 §4 p. 38 with ch. 14 p. 72: the General tab's Code Separator, which is
    # what gives the five *Code tree maximum levels* fields a hierarchy to measure.
    general_settings: P6GeneralSettingsPolicy | None = None

    def create(
        self,
        definition: P6CodeDefinition,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(definition.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        # "Maximum activity codes per project: Specify the maximum number of activity
        # codes for projects. Valid values are 0-500" (G57535-02 p. 566). The tab counts
        # codes, so a code is one definition and the measure is the definitions this
        # project already carries plus the one being added; editing a code that exists
        # does not add one. Subject areas are stored with inconsistent capitalisation
        # ("activity", "Activity", "ACTIVITY"), so the comparison is case-folded, and
        # only the activity area has a per-project ceiling on the tab.
        subject = definition.subject_area.strip().lower()
        existing = self.service.read(definition.scope, definition.code_id)
        limits = data_limits_for(
            self.data_limits,
            definition.scope.tenant_id,
            definition.scope.project_id,
            actor_roles=auth_context.roles,
        )
        # ADM-004d. "The global code separator is the character that separates cost
        # account and activity codes to indicate hierarchy levels" (G57530-01 p. 38,
        # repeated at ch. 14 printed p. 72), and the Data Limits tab states the levels
        # each of the five code trees may reach (ch. 14 printed pp. 44-45). The two
        # sentences only mean something together: the separator is what makes a code
        # value a hierarchy, so a value's segment count is the level it lands on and the
        # stored ceiling bounds it. An unset General tab stores no separator, which
        # leaves every value one segment at level 1 so no ceiling can bite - the same
        # "an unset tab moves nothing" rule week_bucket_start follows at :400-415. The
        # check runs through DataLimits, so the platform-owner exemption (D-44) covers
        # the level fields exactly as it covers the count below.
        settings = general_settings_for(
            self.general_settings, definition.scope.tenant_id, definition.scope.project_id
        )
        ceiling = settings.ceiling_kind_for_subject_area(definition.subject_area)
        if ceiling is not None:
            for item in definition.values:
                limits.check_depth(ceiling, settings.code_depth(item.value))
        if subject == "activity" and existing is None:
            total = 1 + sum(
                1
                for item in self.service.list(definition.scope)
                if item.subject_area.strip().lower() == "activity"
            )
            limits.check_count("activity_codes_per_project", total)
        return _code_dto(self.service.save(definition))

    def get(
        self,
        scope: BackendScope,
        code_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        result = self.service.read(scope, code_id)
        return None if result is None else _code_dto(result)

    def list(
        self,
        scope: BackendScope,
        *,
        subject_area: str | None = None,
        auth_context: AuthorizationContext,
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        return tuple(
            _code_dto(item)
            for item in self.service.list(scope, subject_area=subject_area)
        )


@dataclass(frozen=True)
class P6CodeAssignmentAPI:
    """Typed authorization/application boundary for persisted P6 code assignments."""

    service: P6CodeAssignmentApplicationService
    authorization_policy: AuthorizationPolicy

    def create(
        self,
        assignment: P6CodeAssignment,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(assignment.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        return _assignment_dto(self.service.save(assignment))

    def get(
        self,
        scope: BackendScope,
        code_id: str,
        value_id: str,
        owner_type: str,
        owner_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        result = self.service.read(scope, code_id, value_id, owner_type, owner_id)
        return None if result is None else _assignment_dto(result)

    def list(
        self,
        scope: BackendScope,
        *,
        owner_type: str | None = None,
        owner_id: str | None = None,
        auth_context: AuthorizationContext,
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        return tuple(
            _assignment_dto(item)
            for item in self.service.list(scope, owner_type=owner_type, owner_id=owner_id)
        )

    def delete(
        self,
        scope: BackendScope,
        code_id: str,
        value_id: str,
        owner_type: str,
        owner_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Remove one code value from one owner (Help v26 p.145 "Remove activity codes").

        The write needs the same PROJECT_WRITE privilege as the assignment itself,
        and the result reports the exact key that was removed so a client can
        confirm its own row disappeared instead of trusting a bare 200.
        """
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        removed = self.service.delete(scope, code_id, value_id, owner_type, owner_id)
        return {
            "contract_version": P6_CODE_ASSIGNMENT_API_VERSION,
            "kind": "p6_code_assignment_removal",
            "scope": _scope_dto(scope),
            "removed": removed,
            "assignment": {
                "code_id": code_id,
                "value_id": value_id,
                "owner_type": owner_type,
                "owner_id": owner_id,
            },
        }


__all__ = [
    "P6_CODE_API_VERSION",
    "P6_CODE_ASSIGNMENT_API_VERSION",
    "P6CodeAPI",
    "P6CodeAssignmentAPI",
]
