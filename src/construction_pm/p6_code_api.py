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
    GLOBAL_SCOPE_KIND,
    P6CodeApplicationService,
    P6CodeDefinition,
    P6CodePersistenceError,
    is_global_catalogue_scope,
)
from .p6_data_limits import (
    DataLimits,
    P6DataLimitPolicy,
    limits_or_defaults as data_limits_for,
)
from .p6_general_settings import (
    GeneralSettings,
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


def _require_tenant_scope(scope: BackendScope, auth_context: AuthorizationContext) -> None:
    """Tenant equality, and nothing else - the check a catalogue row answers to (D-731).

    A tenant-wide definition is filed on the catalogue key, so it fails the project half of
    _require_scope() above for every real session. The sentinel is deliberately *not*
    exempted inside that function: doing so would fold a foreign tenant's global read into
    the general project path and make the refusal depend on caller discipline instead of on
    the check, and CROSS_SCOPE_ACCESS is one of the refusals this unit has to prove.
    """

    scope.validate()
    auth_context.validate()
    if scope.tenant_id != auth_context.tenant_id:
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
                    # D-740: the Color column Help prints for these values (G57535-02 pp. 146-147)
                    # has to be painted from something the window can read, and a p. 147 removal is
                    # a stored answer rather than an absence: the record carries the hex the
                    # operator chose, "#FFFFFF" included, and a value written before the field
                    # existed arrives here as the default the field declares.
                    "colour": item.colour,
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
        # D-740: the same measurement the create paths make, in one function, so a value list
        # cannot pass the ceiling on one verb and fail it on another.
        _bound_value_depth(definition, limits=limits, settings=settings)
        if subject == "activity" and existing is None:
            total = 1 + self._activity_code_count(definition.scope)
            limits.check_count("activity_codes_per_project", total)
        return _code_dto(self.service.save(definition))

    def _activity_code_count(self, project_scope: BackendScope) -> int:
        """How many activity-area definitions the opened project carries.

        D-731 counts GLOBAL rows inside the per-project ceiling: Help's sentence bounds what
        a project carries ("Maximum activity codes per project ... Valid values are 0-500",
        G57535-02 p. 566), and a tenant-wide code appears in that project's picker, so it is
        part of what the project carries. The platform-owner exemption (D-44) applies to the
        same number unchanged because the bound is still checked inside DataLimits. Subject
        areas are stored with inconsistent capitalisation, so the fold is the same one
        create() uses.
        """

        carried = self.service.list(project_scope)
        shared = self.service.list_global(project_scope.tenant_id)
        return sum(
            1
            for item in (*carried, *shared)
            if item.subject_area.strip().lower() == "activity"
        )

    def definitions(
        self,
        scope: BackendScope,
        *,
        subject_area: str | None = None,
        include_global: bool = True,
    ) -> tuple[P6CodeDefinition, ...]:
        """The project's own definitions plus the tenant catalogue's, in code_id order.

        One merge, in one place, so a caller that reads records rather than DTOs (the
        exchange workbook compares stored value order) cannot silently miss the catalogue.
        A project that owns a code_id shadows the catalogue row of the same name: two entries
        under one key in one list would make every dictionary built from it disagree with
        itself, and Help gives the project's own dictionary the row in its own window.
        """

        rows = list(self.service.list(scope, subject_area=subject_area))
        if not include_global:
            return tuple(rows)
        owned = {item.code_id for item in rows}
        rows.extend(
            item
            for item in self.service.list_global(scope.tenant_id, subject_area=subject_area)
            if item.code_id not in owned
        )
        return tuple(sorted(rows, key=lambda item: item.code_id))

    def create_global(
        self,
        definition: P6CodeDefinition,
        *,
        project_scope: BackendScope,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Create one tenant-wide definition: Enterprise > Activity Codes (Help pp. 145-148).

        Three things differ from create(), and together they are this unit. The scope is the
        catalogue's, so the tenant check replaces the project check. The row keeps the
        immutability guard it would have as a project row - re-saving it with a different name
        or value list still answers IMMUTABLE_CODE_DEFINITION, which is why ADM-004q added an edit
        verb beside this one rather than relaxing it, and left 134/135 for the delete unit. The
        per-project ceiling is measured against the project the request came from, because that is
        the project whose picker gains a code; ``project_scope`` is a named argument precisely so
        the answer cannot be guessed from the definition's own sentinel scope.
        """

        if definition.scope_kind != GLOBAL_SCOPE_KIND or not is_global_catalogue_scope(definition.scope):
            raise P6CodePersistenceError("GLOBAL_CATALOGUE_SCOPE_MISMATCH")
        _require_tenant_scope(definition.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        tenant_id = definition.scope.tenant_id
        existing = self.service.read_global(tenant_id, definition.code_id)
        limits = data_limits_for(
            self.data_limits,
            tenant_id,
            project_scope.project_id,
            actor_roles=auth_context.roles,
        )
        settings = general_settings_for(self.general_settings, tenant_id, project_scope.project_id)
        _bound_value_depth(definition, limits=limits, settings=settings)
        if definition.subject_area.strip().lower() == "activity" and existing is None:
            limits.check_count(
                "activity_codes_per_project", 1 + self._activity_code_count(project_scope)
            )
        return _code_dto(self.service.save(definition))

    def get(
        self,
        scope: BackendScope,
        code_id: str,
        *,
        auth_context: AuthorizationContext,
        include_global: bool = True,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        result = self.service.read(scope, code_id)
        if result is None and include_global:
            # A Global row is not the project's row, so it is found by the tenant read rather
            # than by relaxing the project read. The scope the DTO carries is the catalogue's,
            # which is the truth a client can check: project_id is the sentinel, not the
            # project that asked.
            result = self.service.read_global(scope.tenant_id, code_id)
        return None if result is None else _code_dto(result)

    def list(
        self,
        scope: BackendScope,
        *,
        subject_area: str | None = None,
        auth_context: AuthorizationContext,
        include_global: bool = True,
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        return tuple(
            _code_dto(item)
            for item in self.definitions(
                scope, subject_area=subject_area, include_global=include_global
            )
        )

    def update(
        self,
        definition: P6CodeDefinition,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Modify a stored definition: Enterprise > Activity Codes > Modify (Help p. 147).

        Help's three Modify procedures - "Edit global activity codes" (engineering-v26
        pages.txt:8102-8113), "Edit global activity code values" (engineering-v26
        pages.txt:8117-8128) and "Edit color of global activity code value" (engineering-v26
        pages.txt:8132-8159) - each rewrite one stored row, so they need one verb here rather
        than three. create() cannot serve them: a re-saved row that differs answers
        IMMUTABLE_CODE_DEFINITION (p6_code_repository.py:_update_guard), which is the right
        refusal for the same code arriving twice and the wrong one for an edit, and it is why
        parity rows 131/132/133 could only read GAP.

        Two of create()'s checks carry over unchanged and one does not. PROJECT_WRITE and the
        scope check are the same, because an edit is a write to the same record. The depth
        bound is re-measured on the values being written rather than skipped because the row
        already exists: a stored code whose value list grows past the ceiling is the same
        ceiling the Data Limits tab states (G57530-01 pp. 44-45). The per-project count check
        is absent on purpose - editing a code that exists adds no code, which is what create()'s
        own subject-area comment (lines 146-147 above) already says in the same words.
        """

        _require_scope(definition.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        stored = self.service.read(definition.scope, definition.code_id)
        if stored is None:
            raise P6CodePersistenceError("CODE_DEFINITION_NOT_FOUND")
        limits = data_limits_for(
            self.data_limits, definition.scope.tenant_id, definition.scope.project_id,
            actor_roles=auth_context.roles,
        )
        settings = general_settings_for(
            self.general_settings, definition.scope.tenant_id, definition.scope.project_id
        )
        _bound_value_depth(definition, limits=limits, settings=settings)
        return _code_dto(self.service.edit(definition))

    def update_global(
        self,
        definition: P6CodeDefinition,
        *,
        project_scope: BackendScope,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Modify a tenant-catalogue definition, measured against the opened project's limits.

        The same three differences create_global() lists (:236-243) apply here: the scope is
        the catalogue's, so tenant equality replaces the project check; the row keeps the
        identity guard, so subject area, scope kind and scope key still refuse by name; and
        the depth bound is the opened project's, because that is the project whose Data Limits
        tab was read. ``project_scope`` is named for the same reason - a catalogue row's own
        sentinel scope says nothing about which project asked.
        """

        if definition.scope_kind != GLOBAL_SCOPE_KIND or not is_global_catalogue_scope(definition.scope):
            raise P6CodePersistenceError("GLOBAL_CATALOGUE_SCOPE_MISMATCH")
        _require_tenant_scope(definition.scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        tenant_id = definition.scope.tenant_id
        stored = self.service.read_global(tenant_id, definition.code_id)
        if stored is None:
            raise P6CodePersistenceError("CODE_DEFINITION_NOT_FOUND")
        limits = data_limits_for(
            self.data_limits, tenant_id, project_scope.project_id, actor_roles=auth_context.roles
        )
        settings = general_settings_for(self.general_settings, tenant_id, project_scope.project_id)
        _bound_value_depth(definition, limits=limits, settings=settings)
        return _code_dto(self.service.edit(definition))


def _bound_value_depth(
    definition: P6CodeDefinition,
    *,
    limits: DataLimits,
    settings: GeneralSettings,
) -> None:
    """Refuse a value that reaches past the *Code tree maximum levels* field for its area.

    The check runs through the same DataLimits call all three write paths use, so the
    platform-owner exemption (D-44) covers an edit exactly as it covers a create. It is one
    function rather than three copies of a loop because this file's own history says what
    duplicating a rule across a class does: the same sentence written twice is two sentences that
    can disagree, and D-740 found the disagreement in `list()` of the sibling module.

    It sits below the classes because every line range in this file is cited from the parity ledger
    and from the client, and a method inserted among them moves those anchors for no reason.
    """

    ceiling = settings.ceiling_kind_for_subject_area(definition.subject_area)
    if ceiling is None:
        return
    for item in definition.values:
        limits.check_depth(ceiling, settings.code_depth(item.value))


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
