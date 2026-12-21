"""Authenticated application boundary over per-relationship lag-calendar assignments.

Help v26 exposes the lag calendar as one project-wide selector on the General
tab of the Schedule Options dialog
(``docs/reference/help/engineering-v26/pages.txt:32641-32646``, printed
p. 78 of 187)::

    Calendar for scheduling Relationship Lag: Select a calendar to calculate the
    lag between predecessors and successors for all activities. If you do not
    select a calendar, Successor Activity Calendar is used to calculate lag. You
    can calculate lag based on the Predecessor Activity Calendar; calculate lag
    based on the 24 Hour Calendar that uses continuous work periods; or calculate
    lag using the Project Default Calendar which is the calendar selected as
    Default for New Activities on the Defaults tab of Project Details.

and the same note appears twice, at ``pages.txt:16481-16483`` (printed
p. 34 of 61) and ``pages.txt:32647-32648``::

    Lag entered in a unit other than hours is converted to hours based on the
    predecessor activity's calendar.

This boundary does not calculate anything. It stores the assignment rows that
``AuthoritativeScheduleInputComposer`` reads into the shared calculation core
(``resolve_relationship_lag_resolvers``), so a stored row overrides the
project-wide option for exactly one relationship. The four option names are
Help's own vocabulary; storing an assignment *per relationship* instead of only
project-wide is the documented divergence, because Help describes no such dialog
and the platform already persists the rows.

Calendar references are validated the same way the composer validates them at
read time: the relationship must exist, the calendar master row must exist, its
kind must match the project's authoritative mode, and its snapshot must be
published. That prevents the editor from storing a row that would make the next
schedule run refuse.
"""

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
from .calendar_master_repository import (
    CalendarPersistenceError,
    RelationshipLagCalendarAssignmentMaster,
)
from .project_checkout import ProjectCheckoutLease, require_project_write_ownership
from .scheduling.authoritative_schedule import AuthoritativeScheduleMode
from .scheduling.calendar_context import RelationshipLagCalendar

P6_RELATIONSHIP_LAG_API_VERSION = "p6-relationship-lag-api.v1"

#: The four policies Help names in Tools > Schedule > Options > General.
LAG_CALENDAR_OPTIONS: tuple[RelationshipLagCalendar, ...] = (
    RelationshipLagCalendar.SUCCESSOR,
    RelationshipLagCalendar.PREDECESSOR,
    RelationshipLagCalendar.TWENTY_FOUR_HOUR,
    RelationshipLagCalendar.PROJECT_DEFAULT,
)

#: Options Help describes as a fixed calendar rather than a picked one, so they
#: carry no calendar reference (``RelationshipLagCalendarAssignmentMaster``
#: refuses one) and the editor must not offer a calendar for them.
LAG_CALENDAR_FIXED_REFERENCE_OPTIONS = frozenset(
    {RelationshipLagCalendar.TWENTY_FOUR_HOUR, RelationshipLagCalendar.PROJECT_DEFAULT}
)


class RelationshipLagApiError(ValueError):
    """A stable refusal code raised before anything is written."""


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


def _parse_option(raw: object) -> RelationshipLagCalendar:
    if isinstance(raw, RelationshipLagCalendar):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        raise RelationshipLagApiError("RELATIONSHIP_LAG_OPTION_REQUIRED")
    try:
        option = RelationshipLagCalendar(raw.strip().upper())
    except ValueError as exc:
        raise RelationshipLagApiError(
            f"RELATIONSHIP_LAG_UNKNOWN_OPTION:{raw}"
        ) from exc
    if option not in LAG_CALENDAR_OPTIONS:  # pragma: no cover - enum is closed
        raise RelationshipLagApiError(f"RELATIONSHIP_LAG_UNKNOWN_OPTION:{raw}")
    return option


def _reference(raw: object) -> str | None:
    """Trim a calendar reference and treat blank or absent input as unset."""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise RelationshipLagApiError("RELATIONSHIP_LAG_INVALID_CALENDAR_REFERENCE")
    return raw.strip() or None


def _expected_calendar_kind(settings: object | None) -> str | None:
    """The calendar kind the composer will demand for an explicit reference.

    ``None`` means the project has no persisted schedule settings yet, so the
    mode is unknown and the kind is left to the composer's own read-time check.
    """
    mode = getattr(settings, "mode", None)
    if mode is None:
        return None
    if mode is AuthoritativeScheduleMode.DATE_BASED:
        return "working-day"
    return "working-time"


def _dto(assignment: RelationshipLagCalendarAssignmentMaster) -> dict[str, Any]:
    return {
        "contract_version": P6_RELATIONSHIP_LAG_API_VERSION,
        "kind": "p6_relationship_lag_calendar",
        "scope": _scope_dto(assignment.scope),
        "assignment": {
            "relationship_id": assignment.relationship_id,
            "option": assignment.option.value,
            "calendar_id": assignment.calendar_id,
            "calendar_version": assignment.calendar_version,
            "record_revision": assignment.record_revision,
        },
    }


@dataclass(frozen=True)
class P6RelationshipLagAPI:
    """Permission-, lease-, revision- and composer-consistency-guarded lag editor."""

    assignment_repository: Any
    authorization_policy: AuthorizationPolicy
    relationship_repository: Any | None = None
    calendar_repository: Any | None = None
    calendar_snapshot_repository: Any | None = None
    settings_repository: Any | None = None
    checkout_lease: ProjectCheckoutLease | None = None

    def get(
        self,
        scope: BackendScope,
        relationship_id: str,
        *,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any] | None:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        result = self._read(scope, relationship_id)
        return None if result is None else _dto(result)

    def list(
        self, scope: BackendScope, *, auth_context: AuthorizationContext
    ) -> tuple[dict[str, Any], ...]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_READ)
        return tuple(_dto(item) for item in self.assignment_repository.list_relationship_lag(scope))

    def save(
        self,
        scope: BackendScope,
        relationship_id: str,
        option: object,
        *,
        calendar_id: str | None = None,
        calendar_version: str | None = None,
        expected_revision: int | None = None,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        require_project_write_ownership(self.checkout_lease, scope, auth_context)
        if not isinstance(relationship_id, str) or not relationship_id.strip():
            raise RelationshipLagApiError("RELATIONSHIP_LAG_RELATIONSHIP_ID_REQUIRED")
        parsed_option = _parse_option(option)
        calendar_id = _reference(calendar_id)
        calendar_version = _reference(calendar_version)
        current = self._read(scope, relationship_id)
        self._validate_reference(
            scope,
            relationship_id,
            parsed_option,
            calendar_id=calendar_id,
            calendar_version=calendar_version,
        )
        assignment = RelationshipLagCalendarAssignmentMaster(
            scope,
            relationship_id.strip(),
            parsed_option,
            calendar_id,
            calendar_version,
            0 if current is None else current.record_revision,
        )
        try:
            stored = self.assignment_repository.save_relationship_lag(
                assignment,
                expected_revision=0 if current is None else expected_revision,
            )
        except CalendarPersistenceError as exc:
            raise self._translate(exc) from exc
        return _dto(stored)

    def clear(
        self,
        scope: BackendScope,
        relationship_id: str,
        *,
        expected_revision: int,
        auth_context: AuthorizationContext,
    ) -> dict[str, Any]:
        _require_scope(scope, auth_context)
        _require_permission(self.authorization_policy, auth_context, Permission.PROJECT_WRITE)
        require_project_write_ownership(self.checkout_lease, scope, auth_context)
        if not isinstance(relationship_id, str) or not relationship_id.strip():
            raise RelationshipLagApiError("RELATIONSHIP_LAG_RELATIONSHIP_ID_REQUIRED")
        delete = getattr(self.assignment_repository, "delete_relationship_lag", None)
        if delete is None:  # pragma: no cover - both shipped repositories define it
            raise RelationshipLagApiError("RELATIONSHIP_LAG_DELETE_UNSUPPORTED")
        try:
            deleted = delete(
                scope, relationship_id.strip(), expected_revision=expected_revision
            )
        except CalendarPersistenceError as exc:
            raise self._translate(exc) from exc
        return {
            "contract_version": P6_RELATIONSHIP_LAG_API_VERSION,
            "kind": "p6_relationship_lag_calendar_clear",
            "scope": _scope_dto(scope),
            "relationship_id": relationship_id.strip(),
            "deleted": deleted,
        }

    def _read(
        self, scope: BackendScope, relationship_id: str
    ) -> RelationshipLagCalendarAssignmentMaster | None:
        if not isinstance(relationship_id, str) or not relationship_id.strip():
            raise RelationshipLagApiError("RELATIONSHIP_LAG_RELATIONSHIP_ID_REQUIRED")
        try:
            return self.assignment_repository.get_relationship_lag(scope, relationship_id.strip())
        except CalendarPersistenceError as exc:
            raise self._translate(exc) from exc

    def _validate_reference(
        self,
        scope: BackendScope,
        relationship_id: str,
        option: RelationshipLagCalendar,
        *,
        calendar_id: str | None,
        calendar_version: str | None,
    ) -> None:
        """Refuse anything the snapshot composer or the shared core would refuse.

        The core rejects a per-relationship assignment on a TIME_AWARE snapshot
        (``TIME_AWARE_RELATIONSHIP_LAG_ASSIGNMENTS_UNSUPPORTED``) and rejects a
        row whose predecessor-successor pair is stored twice, so an editor that
        allowed either would hand the next schedule run a refusal instead of a
        result. Help has nothing to say about either case; the conservative path
        is to refuse, not to store a row that cannot be scheduled.
        """
        settings = (
            None
            if self.settings_repository is None
            else self.settings_repository.get(scope)
        )
        if (
            getattr(settings, "mode", None)
            is AuthoritativeScheduleMode.TIME_AWARE
        ):
            raise RelationshipLagApiError("RELATIONSHIP_LAG_MODE_UNSUPPORTED")
        if self.relationship_repository is not None:
            relationship = self.relationship_repository.get(scope, relationship_id.strip())
            if relationship is None:
                raise RelationshipLagApiError("RELATIONSHIP_LAG_RELATIONSHIP_NOT_FOUND")
            same_pair = sum(
                1
                for item in self.relationship_repository.list(scope)
                if (item.predecessor_id, item.successor_id)
                == (relationship.predecessor_id, relationship.successor_id)
            )
            if same_pair > 1:
                raise RelationshipLagApiError("RELATIONSHIP_LAG_AMBIGUOUS_PAIR")
        has_id = calendar_id is not None
        has_version = calendar_version is not None
        if option in LAG_CALENDAR_FIXED_REFERENCE_OPTIONS and (has_id or has_version):
            raise RelationshipLagApiError(
                f"RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:{option.value}"
            )
        if not has_id and not has_version:
            return
        if has_id != has_version:
            raise RelationshipLagApiError("RELATIONSHIP_LAG_INCOMPLETE_CALENDAR_REFERENCE")
        if self.calendar_repository is None:
            return
        calendar = self.calendar_repository.get(scope, calendar_id, calendar_version)
        if calendar is None:
            raise RelationshipLagApiError(
                f"RELATIONSHIP_LAG_CALENDAR_NOT_FOUND:{calendar_id}@{calendar_version}"
            )
        expected_kind = _expected_calendar_kind(settings)
        if expected_kind is not None and calendar.kind != expected_kind:
            raise RelationshipLagApiError(
                f"RELATIONSHIP_LAG_CALENDAR_KIND_MISMATCH:{calendar_id}@{calendar_version}"
            )
        if self.calendar_snapshot_repository is not None:
            snapshot = self.calendar_snapshot_repository.get(calendar)
            if snapshot is None:
                raise RelationshipLagApiError(
                    f"RELATIONSHIP_LAG_CALENDAR_SNAPSHOT_NOT_FOUND:{calendar_id}@{calendar_version}"
                )

    @staticmethod
    def _translate(exc: CalendarPersistenceError) -> RelationshipLagApiError:
        code = str(exc)
        if code == "REVISION_CONFLICT":
            return RelationshipLagApiError("RELATIONSHIP_LAG_STALE_REVISION")
        if code in (
            "24_HOUR_CALENDAR_CANNOT_HAVE_REFERENCE",
            "PROJECT_DEFAULT_CANNOT_HAVE_REFERENCE",
        ):
            return RelationshipLagApiError("RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION")
        if code == "INCOMPLETE_CALENDAR_REFERENCE":
            return RelationshipLagApiError("RELATIONSHIP_LAG_INCOMPLETE_CALENDAR_REFERENCE")
        if code in ("INVALID_RELATIONSHIP_LAG_ASSIGNMENT", "INVALID_RECORD_REVISION"):
            return RelationshipLagApiError(f"RELATIONSHIP_LAG_REQUEST_INVALID:{code}")
        if code == "INVALID_EXPECTED_REVISION":
            return RelationshipLagApiError("RELATIONSHIP_LAG_STALE_REVISION")
        return RelationshipLagApiError(f"RELATIONSHIP_LAG_PERSISTENCE_REFUSED:{code}")


__all__ = [
    "LAG_CALENDAR_FIXED_REFERENCE_OPTIONS",
    "LAG_CALENDAR_OPTIONS",
    "P6_RELATIONSHIP_LAG_API_VERSION",
    "P6RelationshipLagAPI",
    "RelationshipLagApiError",
]
