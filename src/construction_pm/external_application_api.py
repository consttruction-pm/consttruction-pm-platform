"""The external-application register's service and transport boundary (Help v26 Ch.11).

Two objects, neither of which knows about HTTP:

* :class:`ExternalApplicationService` — the write path. It decides who may change the
  dictionary and then delegates the storage rules to
  :mod:`construction_pm.external_application_persistence`.
* :class:`ExternalApplicationAPI` — the versioned dict adapter the route layer calls, in the
  shape ``document_api.py:480-505`` established (``_resource``/``_error``, no status codes).

Entitlement is checked twice on purpose. ``GATE_RULES`` refuses the request before the handler
runs (``privilege_gates.route_privilege``), and ``privilege_granted`` is asked again here, so a
write path reached by another caller — a future command surface, a test, a batch — cannot skip
the box. Both halves cite the same two Help sentences: "create, modify, and remove entries in
the list of global external applications" (26203-26204) and "modify entries in the External
Applications feature" (26416-26417).

The service never starts a process. :meth:`ExternalApplicationService.resolve` returns the
resolved command line and says, in the payload itself, that no execution happened — Help's
``<Application>`` is a workstation ``.exe`` (22991) and this deployment has no workstation to
run it on. That is decision D1, recorded in the audit, not an implementation shortcut.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Mapping, Sequence

from .api_errors import (
    APIError,
    authorization_error,
    conflict_error,
    persistence_error,
    validation_error,
)
from .application.authorization import AuthorizationContext, AuthorizationPolicy, Permission
from .backend_p0.transactions import TransactionManager
from .external_application_persistence import (
    DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE,
    EXTERNAL_APPLICATION_API_VERSION,
    EXTERNAL_APPLICATION_SECRET_PLACEHOLDERS,
    GLOBAL_SCOPE,
    NO,
    PROJECT_SCOPE,
    YES,
    ExternalApplicationAuditEvent,
    ExternalApplicationIdempotencyReuse,
    ExternalApplicationNameNotUnique,
    ExternalApplicationRecord,
    ExternalApplicationRevisionConflict,
    ExternalApplicationStore,
    StoredExternalApplication,
    external_application_needs_open_projects,
    external_application_placeholders,
)

GLOBAL_PRIVILEGE = "global.administer_global_external_applications"
PROJECT_PRIVILEGE = "project.administer_project_external_applications"

# Help 23067-23088 lists the placeholders; these are the ones a CUBI session can answer from
# facts it actually holds. The rest — $RUNDIR, $TEMPDIR, $CURRENT_DBNAME, $ALIASNAME,
# $BREBOOTSTRAPFILEPATH, $SCHEDCOMPAREBRAND, $BRE_CONNECTION_PARAMS, $COOKIELOCATION,
# $PRODUCT_CODE, $UPDATE_BASELINE_OPTION_FILE, $SELECTED_BASELINE_ID when none is selected —
# describe a workstation install this deployment does not have, so they are reported as
# unresolved instead of being given an invented value.
RESOLVABLE_PLACEHOLDERS = frozenset(
    {
        "$USER",
        "$PROJECT_IDS",
        "$PROJECT_CODES",
        "$LANGUAGE",
        "$COUNTRY",
        "$APPNAME",
        "$CALLING_APP",
        "$TSLDSELECTEDPROJECTS",
        "$SELECTED_PROJECT_ID",
        "$SELECTED_BASELINE_ID",
    }
)

APP_NAME = "CUBI Engineering"
CALLING_APP = "CUBI Web Workspace"

_PLACEHOLDER_RE = re.compile(r"\$[A-Z][A-Z0-9_]*")

# What the payload says instead of a process id. Kept as one constant so a test can assert the
# exact string and no reader mistakes the field for a stub that will later flip on its own.
EXECUTION_NOT_PERFORMED = "not_performed"
EXECUTION_DEFERRED_REASON = "EXTERNAL_APPLICATION_SPAWN_IS_OWNER_DECISION_D1"


class ExternalApplicationLaunchContext:
    """The current selection a launch resolves against (Help 22993-22994, 23089-23091).

    Plain values, no policy: the caller — the route, or the shell's read model — supplies what
    the session actually has open, and resolution refuses to imagine more.
    """

    __slots__ = (
        "user_id",
        "open_project_ids",
        "selected_project_id",
        "selected_baseline_id",
        "project_codes",
        "language",
        "country",
    )

    def __init__(
        self,
        *,
        user_id: str,
        open_project_ids: Sequence[str] = (),
        selected_project_id: str = "",
        selected_baseline_id: str = "",
        project_codes: Mapping[str, Sequence[str]] | Sequence[str] = (),
        language: str = "en",
        country: str = "US",
    ) -> None:
        self.user_id = user_id
        self.open_project_ids = tuple(open_project_ids)
        self.selected_project_id = selected_project_id
        self.selected_baseline_id = selected_baseline_id
        self.project_codes = project_codes
        self.language = language
        self.country = country

    @property
    def has_open_projects(self) -> bool:
        return bool(self.open_project_ids)


@dataclass(frozen=True)
class ExternalApplicationService:
    """Application boundary for the Ch.11 dictionary."""

    store: ExternalApplicationStore
    authorization_policy: AuthorizationPolicy
    transaction_manager: TransactionManager
    privilege_granted: Callable[[AuthorizationContext, str], bool] | None = None

    def privilege_key(self, scope: str) -> str:
        return GLOBAL_PRIVILEGE if scope == GLOBAL_SCOPE else PROJECT_PRIVILEGE

    def create(
        self,
        record: ExternalApplicationRecord,
        *,
        context: AuthorizationContext,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredExternalApplication:
        self._authorize_write(record.scope, record.project_id, record.tenant_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.persist(
                record,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update(
        self,
        record: ExternalApplicationRecord,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> StoredExternalApplication:
        self._authorize_write(record.scope, record.project_id, record.tenant_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.update(
                record,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                audit_reason=audit_reason,
            )

    def delete(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> dict[str, Any]:
        """Remove an entry, and answer with what the deleted row held.

        The body of a DELETE carries nothing, so the privilege box is chosen from the row
        being destroyed — the same reading :func:`privilege_gates.route_privilege` applies to
        global-change definitions, where the register "checks the row it is about to destroy".
        Returning the removed record lets the route gate and this service agree on one scope
        without either guessing from a URL.
        """

        current = self.store.get(tenant_id, scope, project_id, entry_name)
        self._authorize_write(scope, project_id, tenant_id, context, actor_id)
        with self.transaction_manager.transaction():
            self.store.delete(
                tenant_id,
                scope,
                project_id,
                entry_name,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                audit_reason=audit_reason,
            )
        return {
            "contract_version": EXTERNAL_APPLICATION_API_VERSION,
            "deleted": True,
            "entry_name": entry_name,
            "scope": scope,
            "project_id": project_id,
            "revision": current.revision,
        }

    def read(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        context: AuthorizationContext,
    ) -> StoredExternalApplication:
        self._check_permission(context, tenant_id, scope, project_id, Permission.PROJECT_READ)
        return self.store.get(tenant_id, scope, project_id, entry_name)

    def list(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        context: AuthorizationContext,
        visible_only: bool = False,
        search: str | None = None,
        limit: int = DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE,
    ) -> tuple[StoredExternalApplication, ...]:
        self._check_permission(context, tenant_id, scope, project_id, Permission.PROJECT_READ)
        return self.store.list(
            tenant_id, scope, project_id, visible_only=visible_only, search=search, limit=limit
        )

    def history(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        context: AuthorizationContext,
    ) -> tuple[ExternalApplicationAuditEvent, ...]:
        self._check_permission(context, tenant_id, scope, project_id, Permission.PROJECT_READ)
        self.store.get(tenant_id, scope, project_id, entry_name)
        return self.store.history(tenant_id, scope, project_id, entry_name)

    def menu(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        launch: ExternalApplicationLaunchContext,
    ) -> tuple[dict[str, Any], ...]:
        """The Tools rows Help's dictionary produces for the current selection (O3, O4).

        Both lists are read — the tenant's global entries and the open project's own — and
        concatenated global-first, each in ``sort_order``. Entries with
        ``<VisibleInMenu>N</VisibleInMenu>`` are absent, exactly as 23092-23093 makes them absent
        from P6's menu, and the rest carry the ``enabled`` answer Help's 23048-23049 and 23089-23091
        rules give for this selection.
        """

        rows: list[dict[str, Any]] = []
        self._check_permission(context, tenant_id, GLOBAL_SCOPE, "", Permission.PROJECT_READ)
        for scope, project in ((GLOBAL_SCOPE, ""), (PROJECT_SCOPE, project_id)):
            if scope == PROJECT_SCOPE and not project:
                continue
            # Both halves of the menu are a read of their own scope: the project rows belong to
            # the open window, and an actor who may not read that project gets the global half only.
            self._check_permission(context, tenant_id, scope, project, Permission.PROJECT_READ)
            for stored in self.store.list(
                tenant_id, scope, project, visible_only=True, limit=DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE
            ):
                rows.append(
                    {
                        "entry_name": stored.application.entry_name,
                        "scope": scope,
                        "project_id": project,
                        "label_en": stored.application.menu_name,
                        "label_fa": stored.application.menu_name,
                        "sort_order": stored.application.sort_order,
                        "revision": stored.revision,
                        "api_application": stored.application.api_application == YES,
                        "enabled": not (
                            external_application_needs_open_projects(stored.application)
                            and not launch.has_open_projects
                        ),
                        "disabled_reason": (
                            ""
                            if not (
                                external_application_needs_open_projects(stored.application)
                                and not launch.has_open_projects
                            )
                            else "EXTERNAL_APPLICATION_NO_OPEN_PROJECT"
                        ),
                    }
                )
        return tuple(rows)

    def resolve(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        context: AuthorizationContext,
        launch: ExternalApplicationLaunchContext,
    ) -> dict[str, Any]:
        """The command line Help's entry describes, with this selection substituted.

        Substitution is limited to the tokens in ``RESOLVABLE_PLACEHOLDERS``; a credential
        placeholder is withheld and an unknown-but-listed workstation placeholder is left in
        place and named, because inventing a run directory is how a resolved payload starts
        lying about the machine it ran on.
        """

        self._check_permission(context, tenant_id, scope, project_id, Permission.PROJECT_READ)
        stored = self.store.get(tenant_id, scope, project_id, entry_name)
        record = stored.application
        if record.visible_in_menu == NO:
            # Nothing in Help says a hidden entry is launchable by name, and the menu is the
            # only surface the chapter describes, so a direct launch is refused rather than
            # silently allowed. It applies to both privilege boxes: <VisibleInMenu>N</VisibleInMenu>
            # (23092-23093) hides the row from the Tools menu wherever the entry is defined.
            raise ValueError("EXTERNAL_APPLICATION_NOT_VISIBLE")
        if external_application_needs_open_projects(record) and not launch.has_open_projects:
            raise ValueError("EXTERNAL_APPLICATION_NO_OPEN_PROJECT")
        values = self._values(record, launch)
        requested = external_application_placeholders(record.parameters)
        substituted: dict[str, str] = {}
        withheld: list[str] = []
        unresolved: list[str] = []
        for token in requested:
            if token in EXTERNAL_APPLICATION_SECRET_PLACEHOLDERS:
                withheld.append(token)
            elif token in values:
                substituted[token] = values[token]
            else:
                unresolved.append(token)

        def _replace(match: re.Match[str]) -> str:
            return substituted.get(match.group(0), match.group(0))

        resolved_parameters = _PLACEHOLDER_RE.sub(_replace, record.parameters)
        return {
            "contract_version": EXTERNAL_APPLICATION_API_VERSION,
            "entry_name": record.entry_name,
            "scope": scope,
            "project_id": project_id,
            "menu_name": record.menu_name,
            "api_application": record.api_application,
            "application": record.application,
            "working_dir": record.working_dir,
            "parameters": record.parameters,
            "resolved_parameters": resolved_parameters,
            "substituted": substituted,
            "withheld": withheld,
            "unresolved": unresolved,
            "revision": stored.revision,
            "execution": EXECUTION_NOT_PERFORMED,
            "execution_reason": EXECUTION_DEFERRED_REASON,
        }

    def _values(
        self, record: ExternalApplicationRecord, launch: ExternalApplicationLaunchContext
    ) -> dict[str, str]:
        values: dict[str, str] = {}
        if launch.user_id:
            values["$USER"] = launch.user_id
        if "$PROJECT_IDS" in record.parameters or "$TSLDSELECTEDPROJECTS" in record.parameters:
            values["$PROJECT_IDS"] = ",".join(launch.open_project_ids)
            values["$TSLDSELECTEDPROJECTS"] = ",".join(launch.open_project_ids)
        if launch.selected_project_id:
            values["$SELECTED_PROJECT_ID"] = launch.selected_project_id
        if launch.selected_baseline_id:
            values["$SELECTED_BASELINE_ID"] = launch.selected_baseline_id
        if isinstance(launch.project_codes, Mapping):
            rendered = ",".join(f"{k}={','.join(v)}" for k, v in sorted(launch.project_codes.items()))
        else:
            rendered = ",".join(str(code) for code in launch.project_codes)
        if rendered:
            values["$PROJECT_CODES"] = rendered
        if launch.language:
            values["$LANGUAGE"] = launch.language
        if launch.country:
            values["$COUNTRY"] = launch.country
        values["$APPNAME"] = APP_NAME
        values["$CALLING_APP"] = CALLING_APP
        return values

    def _authorize_write(
        self,
        scope: str,
        project_id: str,
        tenant_id: str,
        context: AuthorizationContext,
        actor_id: str,
    ) -> None:
        if actor_id != context.user_id:
            raise PermissionError("EXTERNAL_APPLICATION_ACTOR_MISMATCH")
        self._check_permission(context, tenant_id, scope, project_id, Permission.PROJECT_WRITE)
        if self.privilege_granted is None:
            # A deployment composed without the profile service leaves entitlement to the
            # route matrix; the register does not pretend to have checked it.
            return
        if not self.privilege_granted(context, self.privilege_key(scope)):
            raise PermissionError("EXTERNAL_APPLICATION_PRIVILEGE_DENIED")

    def _check_permission(
        self,
        context: AuthorizationContext,
        tenant_id: str,
        scope: str,
        project_id: str,
        permission: Permission,
    ) -> None:
        if context.tenant_id != tenant_id:
            raise PermissionError("EXTERNAL_APPLICATION_CROSS_TENANT")
        if scope == PROJECT_SCOPE and context.project_id != project_id:
            # The same scope rule the document register applies: an open window may not
            # address another project's rows by name.
            raise PermissionError("EXTERNAL_APPLICATION_CROSS_SCOPE")
        if scope == GLOBAL_SCOPE and project_id:
            raise ValueError("EXTERNAL_APPLICATION_GLOBAL_SCOPE_HAS_PROJECT")
        if not context.user_id.strip():
            raise PermissionError("EXTERNAL_APPLICATION_ACTOR_REQUIRED")
        if not self.authorization_policy.is_allowed(context, permission):
            raise PermissionError("EXTERNAL_APPLICATION_PERMISSION_DENIED")

    @staticmethod
    def error_dto(exc: Exception) -> APIError:
        text = str(exc)
        if isinstance(exc, ExternalApplicationRevisionConflict):
            return conflict_error("EXTERNAL_APPLICATION_REVISION_CONFLICT", text or "EXTERNAL_APPLICATION_REVISION_CONFLICT")
        if isinstance(exc, ExternalApplicationIdempotencyReuse):
            return conflict_error("EXTERNAL_APPLICATION_IDEMPOTENCY_KEY_REUSE", text)
        if isinstance(exc, ExternalApplicationNameNotUnique):
            return conflict_error("EXTERNAL_APPLICATION_NAME_NOT_UNIQUE", text)
        if isinstance(exc, KeyError):
            code = text.strip("'\"") or "EXTERNAL_APPLICATION_NOT_FOUND"
            if code.startswith("EXTERNAL_APPLICATION_"):
                return validation_error(code, code)
            return validation_error("EXTERNAL_APPLICATION_NOT_FOUND", code)
        if isinstance(exc, PermissionError):
            return authorization_error(text or "EXTERNAL_APPLICATION_PERMISSION_DENIED", text or "")
        if isinstance(exc, ValueError):
            return validation_error(text or "EXTERNAL_APPLICATION_REQUEST_INVALID", text)
        return persistence_error("EXTERNAL_APPLICATION_STORE_UNAVAILABLE", text or type(exc).__name__)


class ExternalApplicationAPI:
    """Thin versioned transport adapter over the external-application boundary."""

    def __init__(self, service: ExternalApplicationService) -> None:
        self.service = service

    def create(
        self,
        record: ExternalApplicationRecord,
        *,
        context: AuthorizationContext,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _resource(self.service.create(
                record,
                context=context,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            ))
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def update(
        self,
        record: ExternalApplicationRecord,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> dict[str, Any]:
        try:
            return _resource(self.service.update(
                record,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
                audit_reason=audit_reason,
            ))
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def delete(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> dict[str, Any]:
        try:
            return self.service.delete(
                tenant_id=tenant_id,
                scope=scope,
                project_id=project_id,
                entry_name=entry_name,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
                audit_reason=audit_reason,
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def read(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return _resource(self.service.read(
                tenant_id=tenant_id, scope=scope, project_id=project_id,
                entry_name=entry_name, context=context,
            ))
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def list(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        context: AuthorizationContext,
        visible_only: bool = False,
        search: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        try:
            items = self.service.list(
                tenant_id=tenant_id, scope=scope, project_id=project_id, context=context,
                visible_only=visible_only, search=search,
                limit=limit if limit is not None else DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE,
            )
            return {
                "contract_version": EXTERNAL_APPLICATION_API_VERSION,
                "scope": scope,
                "project_id": project_id,
                "applications": [_resource(item) for item in items],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def menu(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        launch: ExternalApplicationLaunchContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": EXTERNAL_APPLICATION_API_VERSION,
                "items": list(self.service.menu(
                    tenant_id=tenant_id, project_id=project_id, context=context, launch=launch
                )),
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def resolve(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        context: AuthorizationContext,
        launch: ExternalApplicationLaunchContext,
    ) -> dict[str, Any]:
        try:
            return self.service.resolve(
                tenant_id=tenant_id, scope=scope, project_id=project_id,
                entry_name=entry_name, context=context, launch=launch,
            )
        except Exception as exc:
            return _error(self.service.error_dto(exc))

    def history(
        self,
        *,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            events = self.service.history(
                tenant_id=tenant_id, scope=scope, project_id=project_id,
                entry_name=entry_name, context=context,
            )
            return {
                "contract_version": EXTERNAL_APPLICATION_API_VERSION,
                "events": [_event(event, entry_name) for event in events],
            }
        except Exception as exc:
            return _error(self.service.error_dto(exc))


def _resource(stored: StoredExternalApplication) -> dict[str, Any]:
    payload = stored.application.as_dict()
    payload.update({"contract_version": EXTERNAL_APPLICATION_API_VERSION, "revision": stored.revision})
    return payload


def _event(event: ExternalApplicationAuditEvent, entry_name: str) -> dict[str, Any]:
    return {
        "entry_name": event.entry_name or entry_name,
        "revision": event.revision,
        "event_type": event.event_type,
        "actor_id": event.actor_id,
        "occurred_at": event.occurred_at.isoformat(),
        "reason": event.reason,
    }


def _error(error: APIError) -> dict[str, Any]:
    error.validate()
    return {
        "contract_version": EXTERNAL_APPLICATION_API_VERSION,
        "category": error.category.value,
        "code": error.code,
        "message": error.message,
        "retryable": error.retryable,
    }


def error_payload(exc: Exception) -> dict[str, Any]:
    """The transport DTO for an exception raised outside the facade's own try blocks.

    A route that calls the service directly -- or that catches something the facade never saw --
    still has to answer with the same ``{category, code, message, retryable}`` shape, because an
    unmapped exception would otherwise reach the workspace as a bare 500 with no code to show.
    """

    return _error(ExternalApplicationService.error_dto(exc))


def record_from_payload(
    payload: Mapping[str, Any],
    *,
    tenant_id: str,
    scope: str,
    project_id: str,
    entry_name: str,
) -> ExternalApplicationRecord:
    """The record a request body describes, with the identity taken from the route.

    JSON booleans are accepted for the three flags and normalised to Help's Y/N: the register
    stores the XML spelling, and a client that sends ``true`` means the same thing. Anything
    else — a string, a number, ``null`` — is refused instead of coerced, because Help gives the
    flags no third value (23044-23045, 23093).
    """

    def flag(field: str, default: str = NO) -> str:
        value = payload.get(field, default)
        if isinstance(value, bool):
            return YES if value else NO
        if value in (YES, NO):
            return str(value)
        raise ValueError(f"INVALID_EXTERNAL_APPLICATION_{field.upper()}")

    def sort_order() -> int:
        # Truncating 1.5 or coercing "abc" would let a body silently change the menu order, so a
        # value that is not an integer is refused the same way the three flags are.
        raw = payload.get("sort_order", 0)
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError("INVALID_EXTERNAL_APPLICATION_SORT_ORDER")
        return raw

    return ExternalApplicationRecord(
        tenant_id=tenant_id,
        scope=scope,
        project_id=project_id,
        entry_name=str(entry_name or payload.get("entry_name") or ""),
        menu_name=str(payload.get("menu_name") or ""),
        api_application=flag("api_application"),
        application=str(payload.get("application") or ""),
        enable_if_no_projects=flag("enable_if_no_projects"),
        parameters=str(payload.get("parameters") or ""),
        visible_in_menu=flag("visible_in_menu", YES),
        working_dir=str(payload.get("working_dir") or ""),
        sort_order=sort_order(),
    )
