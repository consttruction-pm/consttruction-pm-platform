"""Resource Explorer projection: the left pane of the Tracking Bottom Layout.

Help G57535-02 Ch. 8 (Project Gantt/Profile and Resource Analysis) documents this
window in five clauses, each quoted from the page whose footer names it:

* "The Resource Explorer window displays in the left pane of the Tracking Bottom
  Layout window when a Resource Analysis layout is open." — printed p. 12 of 31.
* "you can arrange the resource information in this window according to resource
  or role and you can filter, group and sort resources, and specify which column
  data you want to display"; "To display data in the current layout for a resource
  element, click the element in the Resource Explorer window."; and the resource
  security bullets — printed p. 13 of 31.
* "choose Select View and one of the following options: By Resource: Displays
  resources by resource ID. By Role: Displays all resources by role." — printed
  p. 13 of 31.
* "choose Group and Sort By and choose Default to show resources by level, List to
  show resources in a flat list, Primary Role to show resources grouped by their
  primary role, or Customize to specify more detailed group and sort options", and
  the Tip "When you group resources by resource code or primary role, the resource
  profile displays a total for the code or role, as well as for each resource
  assigned to the code or role." — heading printed p. 16 of 31.
* "choose Filter By and one of the options listed below. … All Active Resources /
  All Resources / Current Project's Resources / Customize … All Roles / Current
  Project's Roles / Customize" — printed p. 17 of 31.

Everything here is a *read* of facts that already exist: the resource master
(``p6_resource_master``), the persisted assignments (``p6_resource_assignment``),
their time-phased values (``p6_resource_assignment_period``) and the role
dictionary (``p6_role``, ``p6_role_resource`` with its one primary role per
resource). The module runs no CPM, no leveling and no money calculation, and it
never invents a period a database does not store.

Two scope facts are recorded rather than hidden. P6's filter list is
enterprise-wide, while CUBI's tracking read is project-scoped, so "All Resources"
means every resource in this project's dictionary and the payload says so. And
P6's "All Resources and All Active Resources display … all current project
resources for all the projects you select" has no multi-project selection in this
read, so the payload reports the single project scope instead of approximating one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Mapping, Sequence

from .application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.models import BackendScope
from .p6_general_settings import P6GeneralSettingsPolicy, settings_or_defaults
from .p6_resource_assignment_repository import (
    P6ResourceAssignmentPeriodRepository,
    P6ResourceAssignmentRepository,
)
from .p6_resource_master_repository import P6ResourceRepository
from .p6_role_dictionary_repository import P6RoleDictionaryRepository
from .p6_role_repository import P6RoleRepository
from .resource_security import ResourceAccess
from .tracking_layout import FILTER_OPERATORS, FilterRow

RESOURCE_EXPLORER_VERSION = "resource-explorer.v1"

# Select View (printed p. 13): By Resource / By Role.
EXPLORER_VIEWS = ("resource", "role")

# Filter By for the resource view and for the role view (printed p. 17). The two
# option sets differ in the reference product, so they stay separate here.
RESOURCE_FILTERS = ("all", "all_active", "current_project", "customize")
ROLE_FILTERS = ("all", "current_project", "customize")

# Group and Sort By (printed p. 16): Default is the resource level hierarchy,
# List is flat, Primary Role groups on the dictionary's one primary role per
# resource, and Customize names an explicit group field beside the sort.
EXPLORER_GROUPS = ("level", "list", "primary_role", "customize")
RESOURCE_GROUP_FIELDS = (
    "resource_type",
    "primary_role",
    "unit_of_measure",
    "is_active",
    "parent_resource_id",
)
ROLE_GROUP_FIELDS = ("parent_role_id", "name")

RESOURCE_SORTS = (
    "resource_id",
    "name",
    "resource_type",
    "primary_role",
    "assignment_count",
    "activity_count",
    "planned_units",
    "actual_units",
    "remaining_units",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
    "level",
)
ROLE_SORTS = (
    "role_id",
    "name",
    "resource_count",
    "assignment_count",
    "activity_count",
    "planned_units",
    "actual_units",
    "remaining_units",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
)
EXPLORER_DIRECTIONS = ("asc", "desc")
EXPLORER_SCALES = ("day", "week", "month")

# The label for "no role recorded". In the resource view it is the bucket a
# resource with no primary role lands in when grouped by primary role; in the role
# view it is the row the assignments without a ``role_id`` aggregate onto. The Help
# names neither bucket, but dropping the rows would hide stored facts, so they are
# kept, labelled, and marked as synthetic in the payload.
NO_PRIMARY_ROLE = "Unassigned"

# Fields the explorer can filter on, in the tracking layout's filter vocabulary.
# A field the read model cannot supply is refused rather than matched against an
# empty value, so a filter never silently selects everything or nothing.
RESOURCE_FILTER_FIELDS = (
    "resource_id",
    "name",
    "resource_type",
    "primary_role",
    "unit_of_measure",
    "is_active",
    "parent_resource_id",
)
ROLE_FILTER_FIELDS = ("role_id", "name", "parent_role_id")

_UNARY_OPERATORS = frozenset({"is empty", "is not empty"})
_FILTER_COMBINATORS = ("all", "any")
_FILTER_ROWS_MAX = 40
_NUMERIC_SUFFIXES = ("_count", "_units", "_cost")
_TOTAL_FIELDS = (
    "planned_units",
    "actual_units",
    "remaining_units",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
)
_ASSIGNMENT_FIELDS = (
    ("planned_units", "units"),
    ("actual_units", "actual_units"),
    ("remaining_units", "remaining_units"),
    ("planned_cost", "planned_cost"),
    ("actual_cost", "actual_cost"),
    ("remaining_cost", "remaining_cost"),
)


class ResourceExplorerError(ValueError):
    """A request the projection cannot honour from the stored facts."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code if not detail else f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _require(condition: bool, code: str, detail: str = "") -> None:
    if not condition:
        raise ResourceExplorerError(code, detail)


def _split(raw: object) -> tuple[str, ...]:
    text = str(raw or "")
    return tuple(part.strip() for part in text.split(",") if part.strip())


def _filter_rows_from_query(raw: object) -> tuple[FilterRow, ...]:
    """The ``filter_rows`` query parameter, in either documented encoding.

    The pane sends a JSON array because a filter value may itself contain a comma
    ("is one of" reads a comma list). ``field:op=value`` clauses separated by commas
    stay accepted so a hand-written link still works.
    """

    text = str(raw or "").strip()
    if not text:
        return ()
    if text.startswith("["):
        try:
            decoded = json.loads(text)
        except (TypeError, ValueError) as exc:
            raise ResourceExplorerError("RESOURCE_EXPLORER_FILTER_ROW_SHAPE", text) from exc
        if not isinstance(decoded, list):
            raise ResourceExplorerError("RESOURCE_EXPLORER_FILTER_ROW_SHAPE", text)
        rows: list[FilterRow] = []
        for entry in decoded:
            if not isinstance(entry, Mapping):
                raise ResourceExplorerError("RESOURCE_EXPLORER_FILTER_ROW_SHAPE", text)
            field_id = entry.get("field") or entry.get("field_id")
            operator = entry.get("is") or entry.get("operator")
            value = entry.get("value")
            if not isinstance(field_id, str) or not isinstance(operator, str):
                raise ResourceExplorerError("RESOURCE_EXPLORER_FILTER_ROW_SHAPE", text)
            rows.append(
                FilterRow(
                    field_id=field_id.strip(),
                    operator=operator.strip(),
                    value=None if value is None else str(value),
                )
            )
        return tuple(rows)
    parsed: list[FilterRow] = []
    for clause in _split(text):
        field_id, marker, rest = clause.partition(":")
        operator, _, value = rest.partition("=")
        if not marker or not field_id.strip() or not operator.strip():
            raise ResourceExplorerError("RESOURCE_EXPLORER_FILTER_ROW_SHAPE", clause)
        parsed.append(
            FilterRow(
                field_id=field_id.strip(),
                operator=operator.strip(),
                value=None if value == "" else value.strip(),
            )
        )
    return tuple(parsed)


def _decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def _decimal_text(value: Decimal) -> str:
    return format(value, "f")


def _is_numeric_field(name: str) -> bool:
    return name.endswith(_NUMERIC_SUFFIXES)


@dataclass(frozen=True)
class ResourceExplorerRequest:
    """One explorer state: view, filter, grouping, sort, scale and selection."""

    view: str = "resource"
    resource_filter: str = "current_project"
    role_filter: str = "all"
    group: str = "level"
    group_field: str | None = None
    sort: str | None = None
    direction: str = "asc"
    scale: str = "week"
    filter_combinator: str = "all"
    filter_rows: tuple[FilterRow, ...] = ()
    selected: tuple[str, ...] = ()

    def validate(self) -> None:
        _require(self.view in EXPLORER_VIEWS, "RESOURCE_EXPLORER_VIEW", self.view)
        _require(
            self.resource_filter in RESOURCE_FILTERS,
            "RESOURCE_EXPLORER_RESOURCE_FILTER",
            self.resource_filter,
        )
        _require(
            self.role_filter in ROLE_FILTERS, "RESOURCE_EXPLORER_ROLE_FILTER", self.role_filter
        )
        _require(self.group in EXPLORER_GROUPS, "RESOURCE_EXPLORER_GROUP", self.group)
        if self.group == "customize":
            allowed = ROLE_GROUP_FIELDS if self.view == "role" else RESOURCE_GROUP_FIELDS
            _require(
                self.group_field in allowed,
                "RESOURCE_EXPLORER_GROUP_FIELD",
                str(self.group_field),
            )
        elif self.group_field is not None:
            raise ResourceExplorerError("RESOURCE_EXPLORER_GROUP_FIELD_NOT_APPLICABLE", self.group)
        sorts = ROLE_SORTS if self.view == "role" else RESOURCE_SORTS
        if self.sort is not None:
            _require(self.sort in sorts, "RESOURCE_EXPLORER_SORT", str(self.sort))
        _require(
            self.direction in EXPLORER_DIRECTIONS, "RESOURCE_EXPLORER_DIRECTION", self.direction
        )
        _require(self.scale in EXPLORER_SCALES, "RESOURCE_EXPLORER_SCALE", self.scale)
        _require(
            self.filter_combinator in _FILTER_COMBINATORS,
            "RESOURCE_EXPLORER_FILTER_COMBINATOR",
            self.filter_combinator,
        )
        _require(
            len(self.filter_rows) <= _FILTER_ROWS_MAX,
            "RESOURCE_EXPLORER_FILTER_ROWS_LIMIT",
            str(len(self.filter_rows)),
        )
        allowed_fields = ROLE_FILTER_FIELDS if self.view == "role" else RESOURCE_FILTER_FIELDS
        for row in self.filter_rows:
            _require(
                bool(row.field_id) and len(row.field_id) <= 120,
                "RESOURCE_EXPLORER_FILTER_FIELD",
                row.field_id,
            )
            _require(
                row.operator in FILTER_OPERATORS,
                "RESOURCE_EXPLORER_FILTER_OPERATOR",
                row.operator,
            )
            _require(
                row.field_id in allowed_fields,
                "RESOURCE_EXPLORER_FILTER_FIELD_UNAVAILABLE",
                row.field_id,
            )
            if row.operator in _UNARY_OPERATORS:
                _require(
                    row.value is None, "RESOURCE_EXPLORER_FILTER_VALUE_FORBIDDEN", row.operator
                )
            else:
                _require(
                    row.value is not None and row.value != "",
                    "RESOURCE_EXPLORER_FILTER_VALUE_REQUIRED",
                    row.operator,
                )
        if self.view == "role" and self.group == "primary_role":
            # A role list is already keyed by role, so grouping it by primary role
            # has no referent; it is refused rather than silently becoming List.
            raise ResourceExplorerError("RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE", "primary_role")

    @property
    def active_filter(self) -> str:
        return self.resource_filter if self.view == "resource" else self.role_filter

    @property
    def effective_sort(self) -> str:
        return self.sort or ("role_id" if self.view == "role" else "resource_id")

    @classmethod
    def from_query(cls, query: Mapping[str, str]) -> "ResourceExplorerRequest":
        """Parse the explorer's HTTP query into a validated request.

        ``filter`` follows the pane, because the Help lists a different option set
        for each view: the resource view reads resource filters, the role view
        reads role filters. An option named in the other list is refused rather
        than quietly reinterpreted.
        """

        view = str(query.get("view") or "resource")
        raw_filter = str(query.get("filter") or ("all" if view == "role" else "current_project"))
        rows = _filter_rows_from_query(query.get("filter_rows"))
        request = cls(
            view=view,
            resource_filter=raw_filter if view == "resource" else "current_project",
            role_filter=raw_filter if view == "role" else "all",
            group=str(query.get("group") or "level"),
            group_field=query.get("group_field") or None,
            sort=query.get("sort") or None,
            direction=str(query.get("direction") or "asc"),
            scale=str(query.get("scale") or "week"),
            filter_combinator=str(query.get("filter_combinator") or "all"),
            filter_rows=tuple(rows),
            selected=tuple(dict.fromkeys(_split(query.get("selected", "")))),
        )
        request.validate()
        return request

    def as_dict(self) -> dict[str, object]:
        return {
            "view": self.view,
            "filter": self.active_filter,
            "group": self.group,
            "group_field": self.group_field,
            "sort": self.effective_sort,
            "direction": self.direction,
            "scale": self.scale,
            "filter_combinator": self.filter_combinator,
            "filter_rows": [row.as_dict() for row in self.filter_rows],
            "selected": list(self.selected),
        }


@dataclass(frozen=True)
class ResourceExplorerSources:
    """The stores the projection reads. Absence of one is reported, not faked."""

    resource_repository: P6ResourceRepository | None = None
    assignment_repository: P6ResourceAssignmentRepository | None = None
    period_repository: P6ResourceAssignmentPeriodRepository | None = None
    role_repository: P6RoleRepository | None = None
    role_dictionary_repository: P6RoleDictionaryRepository | None = None


@dataclass
class _Accumulator:
    """Mutable totals for one element, serialized as decimal text."""

    assignment_count: int = 0
    activity_ids: set[str] = field(default_factory=set)
    totals: dict[str, Decimal] = field(
        default_factory=lambda: {name: Decimal("0") for name in _TOTAL_FIELDS}
    )
    periods: dict[str, dict[str, Decimal]] = field(default_factory=dict)
    currency: str | None = None

    def add_assignment(self, assignment: Any) -> None:
        self.assignment_count += 1
        self.activity_ids.add(str(assignment.activity_id))
        for target, source in _ASSIGNMENT_FIELDS:
            value = _decimal(getattr(assignment, source, None))
            if value is not None:
                self.totals[target] += value
        if self.currency is None:
            self.currency = getattr(assignment, "currency", None) or None

    def add_period(self, bucket: str, units: Decimal | None, cost: Decimal | None) -> None:
        entry = self.periods.setdefault(bucket, {"units": Decimal("0"), "cost": Decimal("0")})
        if units is not None:
            entry["units"] += units
        if cost is not None:
            entry["cost"] += cost

    def absorb(self, element: Mapping[str, object]) -> None:
        self.assignment_count += int(element["assignment_count"])  # type: ignore[arg-type]
        self.activity_ids |= set(element["activity_ids"])  # type: ignore[arg-type]
        for name in _TOTAL_FIELDS:
            self.totals[name] += _decimal(element[name]) or Decimal("0")
        for period in element["periods"]:  # type: ignore[union-attr]
            self.add_period(
                str(period["bucket"]), _decimal(period["units"]), _decimal(period["cost"])
            )
        if self.currency is None:
            self.currency = element.get("currency")  # type: ignore[assignment]

    def serialized_totals(self) -> dict[str, str]:
        return {name: _decimal_text(self.totals[name]) for name in _TOTAL_FIELDS}

    def serialized_periods(self) -> list[dict[str, str]]:
        return [
            {
                "bucket": bucket,
                "units": _decimal_text(self.periods[bucket]["units"]),
                "cost": _decimal_text(self.periods[bucket]["cost"]),
            }
            for bucket in sorted(self.periods)
        ]


def _rollup(elements: Sequence[Mapping[str, object]]) -> dict[str, object]:
    accumulator = _Accumulator()
    for element in elements:
        accumulator.absorb(element)
    return {
        **accumulator.serialized_totals(),
        "assignment_count": accumulator.assignment_count,
        "activity_count": len(accumulator.activity_ids),
        "currency": accumulator.currency,
        "periods": accumulator.serialized_periods(),
    }


def _bucket_for(
    raw: str,
    scale: str,
    week_bucket_start: Callable[[date], date] | None = None,
) -> str | None:
    """One stored period start as the bucket label the request's scale asks for.

    ``week_bucket_start`` is the Admin Preferences General tab's Starting Day of Week
    (G57535-02 ch. 12 printed p. 5 with its Note, repeated at G57530-01 §4 printed p. 3,
    defined at ch. 14 printed p. 72: "The first day
    of the week for global, project, and resource calendars"). A period's own date is
    never moved; only the boundary that groups it is the stored one, and a service
    built without the tab keeps opening weekly buckets on Monday.
    """

    try:
        parsed = date.fromisoformat(raw[:10])
    except (TypeError, ValueError):
        return None
    if scale == "day":
        return parsed.isoformat()
    if scale == "week":
        start = (
            week_bucket_start(parsed)
            if week_bucket_start is not None
            else parsed - timedelta(days=parsed.weekday())
        )
        return start.isoformat()
    return parsed.replace(day=1).isoformat()


def _matches(row: FilterRow, actual: str | None) -> bool:
    """One Parameter/Is/Value row against one field value.

    Count, unit and cost fields compare numerically; every other field compares as
    text, and a field with no stored value compares as the empty string, which is
    how a blank cell behaves in the reference product's filter table. A blank
    therefore fails the relational operators rather than matching by accident,
    because there is no number to order.
    """

    operator = row.operator
    if operator == "is empty":
        return actual is None or actual == ""
    if operator == "is not empty":
        return actual is not None and actual != ""
    wanted = row.value or ""
    effective = "" if actual is None else actual
    if operator == "is":
        return effective == wanted
    if operator == "is not":
        return effective != wanted
    if operator == "is one of":
        return effective in list(_split(wanted))
    if operator == "is not one of":
        return effective not in list(_split(wanted))
    if operator == "contains":
        return wanted in effective
    if operator == "does not contain":
        return wanted not in effective
    if operator == "begins with":
        return effective.startswith(wanted)
    if operator == "ends with":
        return effective.endswith(wanted)
    left = _decimal(effective)
    right = _decimal(wanted)
    if left is None or right is None:
        # A text value against a relational operator has no ordering to compare;
        # matching on a prefix would invent one.
        return False
    if operator == "is greater than":
        return left > right
    if operator == "is greater than or equal to":
        return left >= right
    if operator == "is less than":
        return left < right
    if operator == "is less than or equal to":
        return left <= right
    return False


def _rows_pass(
    rows: Sequence[FilterRow], combinator: str, values: Mapping[str, str | None]
) -> bool:
    if not rows:
        return True
    results = [_matches(row, values.get(row.field_id)) for row in rows]
    return any(results) if combinator == "any" else all(results)


class ResourceExplorerService:
    """Shapes the explorer payload for one project scope."""

    def __init__(
        self,
        sources: ResourceExplorerSources,
        general_settings: P6GeneralSettingsPolicy | None = None,
    ) -> None:
        self.sources = sources
        # The Admin Preferences General tab, read live per payload so a saved starting day
        # reaches the next open without a restart. A service built without it keeps Monday.
        self.general_settings = general_settings

    def build(
        self,
        scope: BackendScope,
        *,
        request: ResourceExplorerRequest,
        resource_access: ResourceAccess | None = None,
    ) -> dict[str, object]:
        request.validate()
        warnings: list[dict[str, object]] = []
        # One read of the tab per payload, the way the code write reads it per write: the
        # same stored cell both the Administration window and the summarizer follow.
        week_bucket_start = settings_or_defaults(
            self.general_settings, scope.tenant_id, scope.project_id
        ).week_bucket_start
        if request.view == "resource":
            payload = self._resource_view(
                scope, request, resource_access, warnings, week_bucket_start
            )
        else:
            payload = self._role_view(scope, request, warnings, week_bucket_start)
        payload["warnings"] = warnings
        payload["contract_version"] = RESOURCE_EXPLORER_VERSION
        payload["scope"] = {
            "tenant_id": scope.tenant_id,
            "project_id": scope.project_id,
            "project_revision": scope.project_revision,
        }
        payload["request"] = request.as_dict()
        return payload

    # ------------------------------------------------------------- by resource

    def _resource_view(
        self,
        scope: BackendScope,
        request: ResourceExplorerRequest,
        resource_access: ResourceAccess | None,
        warnings: list[dict[str, object]],
        week_bucket_start: Callable[[date], date] | None = None,
    ) -> dict[str, object]:
        master_source = self.sources.resource_repository
        master: list[Any] = []
        if master_source is None:
            warnings.append({"code": "RESOURCE_EXPLORER_MASTER_UNAVAILABLE"})
        else:
            master = list(
                master_source.list(scope.tenant_id, scope.project_id, scope.project_revision)
            )
        master_by_id = {str(item.resource_id): item for item in master}

        assignments = self._assignments(scope, warnings)
        assigned_ids = {str(item.resource_id) for item in assignments}
        primary_roles = self._primary_role_map(scope, warnings)

        ids, security_note = self._filtered_resource_ids(
            request, master_by_id, assigned_ids, primary_roles, resource_access
        )
        if security_note is not None:
            warnings.append(security_note)
        if request.resource_filter == "customize" and not request.filter_rows:
            warnings.append({"code": "RESOURCE_EXPLORER_FILTER_ROWS_EMPTY"})

        accumulators, period_basis = self._aggregate(
            scope, assignments, ids, request, week_bucket_start
        )
        levels = self._levels(master_by_id)
        elements: list[dict[str, object]] = []
        for resource_id in ids:
            record = master_by_id.get(resource_id)
            accumulator = accumulators.get(resource_id) or _Accumulator()
            role_id = primary_roles.get(resource_id)
            elements.append(
                {
                    "key": f"resource:{resource_id}",
                    "kind": "resource",
                    "resource_id": resource_id,
                    "name": str(record.name) if record is not None else resource_id,
                    "resource_type": str(record.resource_type) if record is not None else None,
                    "parent_resource_id": _text_or_none(
                        record.parent_resource_id if record is not None else None
                    ),
                    "level": levels.get(resource_id, 0),
                    "unit_of_measure": _text_or_none(
                        record.unit_of_measure if record is not None else None
                    ),
                    "is_active": bool(record.is_active) if record is not None else None,
                    "primary_role": role_id,
                    "primary_role_basis": (
                        "role_dictionary_primary_flag"
                        if role_id is not None
                        else "no_primary_role_recorded"
                    ),
                    "assignment_count": accumulator.assignment_count,
                    "activity_count": len(accumulator.activity_ids),
                    "activity_ids": sorted(accumulator.activity_ids),
                    **accumulator.serialized_totals(),
                    "currency": accumulator.currency,
                    "periods": accumulator.serialized_periods(),
                    "in_master": record is not None,
                }
            )

        groups, ordered = self._apply_grouping(elements, request, "resource")
        return {
            "basis": {
                "assignments": _presence(self.sources.assignment_repository, "persisted_assignments"),
                "periods": period_basis,
                "resource_master": _presence(
                    self.sources.resource_repository, "persisted_resource_master"
                ),
                "primary_role": _presence(
                    self.sources.role_dictionary_repository, "role_dictionary_primary_flag"
                ),
                "scope": "project",
            },
            "divergence": [_PROJECT_SCOPE_DIVERGENCE],
            "security": None if resource_access is None else resource_access.as_dict(),
            "columns": _columns(RESOURCE_SORTS),
            "elements": ordered,
            "groups": groups,
            "totals": _rollup(elements),
            "selection": self._selection(ordered, request, period_basis, groups),
        }

    def _filtered_resource_ids(
        self,
        request: ResourceExplorerRequest,
        master_by_id: Mapping[str, Any],
        assigned_ids: set[str],
        primary_roles: Mapping[str, str],
        resource_access: ResourceAccess | None,
    ) -> tuple[list[str], dict[str, object] | None]:
        """The Filter By option (printed p. 17), then the p. 13 security bullets."""

        chosen = request.resource_filter
        note: dict[str, object] | None = None
        if chosen == "current_project":
            # "Current Project's Resources: Displays resources assigned to the
            # project currently selected in the Project Explorer window" — inside a
            # project-scoped store the resource master already holds this project's
            # dictionary, so the option is that master plus any assignment that names
            # a resource the master no longer carries. What separates it from All
            # Resources is the enterprise scope recorded in ``divergence``, not these
            # rows.
            ids = sorted(set(assigned_ids) | set(master_by_id))
            if resource_access is not None and not resource_access.unrestricted:
                outside = [
                    item for item in ids if not resource_access.allows(item)
                ]
                if outside:
                    # Admin guide p. 81 keeps the current project's resources
                    # readable in assignment views even outside the granted nodes,
                    # so this option is reported rather than filtered.
                    note = {
                        "code": "RESOURCE_EXPLORER_SECURITY_CARVEOUT",
                        "count": len(outside),
                        "resource_ids": sorted(outside),
                    }
            return ids, note
        if chosen == "all_active":
            ids = [key for key, item in master_by_id.items() if item.is_active]
        elif chosen == "all":
            ids = sorted(master_by_id)
        else:
            universe = sorted(set(master_by_id) | assigned_ids)
            kept = [
                key
                for key in universe
                if _rows_pass(
                    request.filter_rows,
                    request.filter_combinator,
                    _resource_filter_values(key, master_by_id.get(key), primary_roles.get(key)),
                )
            ]
            if resource_access is not None and not resource_access.unrestricted:
                kept = [key for key in kept if resource_access.allows(key)]
            return sorted(dict.fromkeys(kept)), note
        if resource_access is not None and not resource_access.unrestricted:
            ids = [key for key in ids if resource_access.allows(key)]
        return sorted(dict.fromkeys(ids)), note

    # ----------------------------------------------------------------- by role

    def _role_view(
        self,
        scope: BackendScope,
        request: ResourceExplorerRequest,
        warnings: list[dict[str, object]],
        week_bucket_start: Callable[[date], date] | None = None,
    ) -> dict[str, object]:
        role_source = self.sources.role_repository
        roles: list[Any] = []
        if role_source is None:
            warnings.append({"code": "RESOURCE_EXPLORER_ROLE_MASTER_UNAVAILABLE"})
        else:
            roles = list(
                role_source.list(scope.tenant_id, scope.project_id, scope.project_revision)
            )
        role_by_id = {str(item.role_id): item for item in roles}

        assignments = self._assignments(scope, warnings)
        accumulators: dict[str, _Accumulator] = {}
        member_ids: dict[str, set[str]] = {}
        for assignment in assignments:
            role_id = _text_or_none(assignment.role_id) or NO_PRIMARY_ROLE
            accumulators.setdefault(role_id, _Accumulator()).add_assignment(assignment)
            member_ids.setdefault(role_id, set()).add(str(assignment.resource_id))

        period_basis = "unavailable"
        period_repository = self.sources.period_repository
        if period_repository is not None:
            period_basis = "persisted_assignment_periods"
            role_of_assignment = {
                str(item.assignment_id): (_text_or_none(item.role_id) or NO_PRIMARY_ROLE)
                for item in assignments
            }
            for value in period_repository.list(scope):
                role_id = role_of_assignment.get(str(value.assignment_id))
                if role_id is None:
                    continue
                bucket = _bucket_for(str(value.period_start), request.scale, week_bucket_start)
                if bucket is None:
                    continue
                accumulators.setdefault(role_id, _Accumulator()).add_period(
                    bucket, _decimal(value.units), _decimal(value.cost)
                )
        else:
            warnings.append({"code": "RESOURCE_EXPLORER_PERIOD_SOURCE_UNAVAILABLE"})

        dictionary = self.sources.role_dictionary_repository
        if dictionary is not None:
            for role_id in sorted(role_by_id):
                for mapping in dictionary.list_role_resources(
                    scope.tenant_id, scope.project_id, scope.project_revision, role_id
                ):
                    member_ids.setdefault(role_id, set()).add(str(mapping.resource_id))

        chosen = request.role_filter
        if chosen == "current_project":
            # "Current Project's Roles: Displays roles assigned to the project
            # currently selected" — the roles the project's assignments name.
            keys = sorted({str(item.role_id) for item in assignments if item.role_id} | set(member_ids))
        else:
            keys = sorted(set(role_by_id) | set(accumulators))
        if chosen == "customize":
            if not request.filter_rows:
                warnings.append({"code": "RESOURCE_EXPLORER_FILTER_ROWS_EMPTY"})
            keys = [
                key
                for key in keys
                if _rows_pass(
                    request.filter_rows,
                    request.filter_combinator,
                    _role_filter_values(key, role_by_id.get(key)),
                )
            ]

        elements: list[dict[str, object]] = []
        for role_id in keys:
            accumulator = accumulators.get(role_id) or _Accumulator()
            role = role_by_id.get(role_id)
            members = member_ids.get(role_id, set())
            elements.append(
                {
                    "key": f"role:{role_id}",
                    "kind": "role",
                    "role_id": role_id,
                    "name": str(role.name) if role is not None else role_id,
                    "parent_role_id": _text_or_none(role.parent_role_id if role is not None else None),
                    "resource_count": len(members),
                    "resource_ids": sorted(members),
                    "assignment_count": accumulator.assignment_count,
                    "activity_count": len(accumulator.activity_ids),
                    "activity_ids": sorted(accumulator.activity_ids),
                    **accumulator.serialized_totals(),
                    "currency": accumulator.currency,
                    "periods": accumulator.serialized_periods(),
                    "in_dictionary": role is not None,
                    # The bucket row for assignments that store no role; the
                    # dictionary has no such role, so the pane must be able to say
                    # that the row is a labelling of missing data.
                    "synthetic": role_id == NO_PRIMARY_ROLE,
                }
            )
        if NO_PRIMARY_ROLE in keys:
            warnings.append(
                {
                    "code": "RESOURCE_EXPLORER_ASSIGNMENT_WITHOUT_ROLE",
                    "count": int(accumulators[NO_PRIMARY_ROLE].assignment_count),
                }
            )

        groups, ordered = self._apply_grouping(elements, request, "role")
        return {
            "basis": {
                "assignments": _presence(self.sources.assignment_repository, "persisted_assignments"),
                "periods": period_basis,
                "resource_master": _presence(
                    self.sources.resource_repository, "persisted_resource_master"
                ),
                "roles": "role_dictionary"
                if self.sources.role_repository is not None
                else "assignment_role_ids",
                "role_membership": "role_dictionary_resources"
                if dictionary is not None
                else "assignment_role_ids",
                "scope": "project",
            },
            "divergence": [_PROJECT_SCOPE_DIVERGENCE],
            "security": None,
            "columns": _columns(ROLE_SORTS),
            "elements": ordered,
            "groups": groups,
            "totals": _rollup(elements),
            "selection": self._selection(ordered, request, period_basis, groups),
        }

    # ------------------------------------------------------------- shared parts

    def _assignments(
        self, scope: BackendScope, warnings: list[dict[str, object]]
    ) -> list[Any]:
        source = self.sources.assignment_repository
        if source is None:
            warnings.append({"code": "RESOURCE_EXPLORER_ASSIGNMENT_SOURCE_UNAVAILABLE"})
            return []
        return list(source.list(scope))

    def _aggregate(
        self,
        scope: BackendScope,
        assignments: Sequence[Any],
        ids: Sequence[str],
        request: ResourceExplorerRequest,
        week_bucket_start: Callable[[date], date] | None = None,
    ) -> tuple[dict[str, _Accumulator], str]:
        """Assignment totals plus the time-phased buckets the profile draws.

        The bucket boundary is the caller's one read of the General tab, so the resource
        profile and the role view group a period start onto the same week.
        """

        wanted = set(ids)
        accumulators: dict[str, _Accumulator] = {}
        for assignment in assignments:
            resource_id = str(assignment.resource_id)
            if resource_id not in wanted:
                continue
            accumulators.setdefault(resource_id, _Accumulator()).add_assignment(assignment)
        period_repository = self.sources.period_repository
        if period_repository is None:
            return accumulators, "unavailable"
        kept = {
            str(assignment.assignment_id)
            for assignment in assignments
            if str(assignment.resource_id) in wanted
        }
        for value in period_repository.list(scope):
            if str(value.assignment_id) not in kept:
                continue
            bucket = _bucket_for(str(value.period_start), request.scale, week_bucket_start)
            if bucket is None:
                continue
            accumulators.setdefault(str(value.resource_id), _Accumulator()).add_period(
                bucket, _decimal(value.units), _decimal(value.cost)
            )
        return accumulators, "persisted_assignment_periods"

    def _primary_role_map(self, scope: BackendScope, warnings: list[dict[str, object]]) -> dict[str, str]:
        dictionary = self.sources.role_dictionary_repository
        role_source = self.sources.role_repository
        if dictionary is None or role_source is None:
            warnings.append({"code": "RESOURCE_EXPLORER_ROLE_DICTIONARY_UNAVAILABLE"})
            return {}
        result: dict[str, str] = {}
        for role in role_source.list(scope.tenant_id, scope.project_id, scope.project_revision):
            role_id = str(role.role_id)
            for mapping in dictionary.list_role_resources(
                scope.tenant_id, scope.project_id, scope.project_revision, role_id
            ):
                if not mapping.is_primary:
                    continue
                resource_id = str(mapping.resource_id)
                current = result.get(resource_id)
                _require(
                    current is None or current == role_id,
                    "RESOURCE_PRIMARY_ROLE_CONFLICT",
                    resource_id,
                )
                result[resource_id] = role_id
        return result

    def _levels(self, master_by_id: Mapping[str, Any]) -> dict[str, int]:
        levels: dict[str, int] = {}

        def depth(resource_id: str, guard: frozenset[str]) -> int:
            if resource_id in levels:
                return levels[resource_id]
            record = master_by_id.get(resource_id)
            parent = _text_or_none(record.parent_resource_id if record is not None else None)
            if parent is None or parent == resource_id or parent in guard or parent not in master_by_id:
                levels[resource_id] = 0
                return 0
            value = 1 + depth(parent, guard | {resource_id})
            levels[resource_id] = value
            return value

        for resource_id in master_by_id:
            depth(resource_id, frozenset())
        return levels

    def _apply_grouping(
        self,
        elements: Sequence[dict[str, object]],
        request: ResourceExplorerRequest,
        kind: str,
    ) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
        sort_field = request.effective_sort
        numeric = _is_numeric_field(sort_field)

        def sort_value(element: Mapping[str, object]) -> tuple[int, Any]:
            value = element.get(sort_field)
            if value is None or value == "":
                return (1, "")
            if numeric:
                parsed = _decimal(value)
                return (0, parsed if parsed is not None else "")
            if isinstance(value, bool):
                return (0, int(value))
            return (0, str(value))

        ordered = sorted(elements, key=sort_value, reverse=request.direction == "desc")
        identity = [{**element, "group_key": None, "group_label": None} for element in ordered]

        if request.group == "list":
            return [], identity
        if request.group == "level":
            return [], self._order_hierarchy(ordered, kind)

        if request.group == "primary_role":
            def group_of(element: Mapping[str, object]) -> tuple[str, str]:
                label = _text_or_none(element.get("primary_role")) or NO_PRIMARY_ROLE
                return (f"primary_role:{label}", label)
        else:
            group_field = str(request.group_field)

            def group_of(element: Mapping[str, object]) -> tuple[str, str]:
                raw = element.get(group_field)
                if group_field == "is_active":
                    label = "Active" if raw else "Inactive"
                elif raw is None or raw == "":
                    label = NO_PRIMARY_ROLE
                else:
                    label = str(raw)
                return (f"{group_field}:{label}", label)

        buckets: dict[str, dict[str, Any]] = {}
        members: dict[str, list[dict[str, object]]] = {}
        for element in ordered:
            group_key, label = group_of(element)
            members.setdefault(group_key, []).append(element)
            entry = buckets.setdefault(group_key, {"label": label, "keys": [], "acc": _Accumulator()})
            entry["keys"].append(str(element["key"]))
            entry["acc"].absorb(element)
        groups = [
            {
                "key": group_key,
                "label": buckets[group_key]["label"],
                "element_keys": buckets[group_key]["keys"],
                "element_count": len(buckets[group_key]["keys"]),
                **_rollup(members[group_key]),
            }
            for group_key in sorted(buckets)
        ]
        grouped: list[dict[str, object]] = []
        for group in groups:
            key = str(group["key"])
            for element in members[key]:
                grouped.append({**element, "group_key": key, "group_label": group["label"]})
        return groups, grouped

    def _order_hierarchy(
        self, ordered: Sequence[dict[str, object]], kind: str
    ) -> list[dict[str, object]]:
        """Default grouping: children under their parent, orphans after the roots.

        A parent that the filter excluded is not invented; its children are placed
        after the visible roots in the requested sort order, which is what the
        reference product's tree does with a filtered-out ancestor.
        """

        id_field = "role_id" if kind == "role" else "resource_id"
        parent_field = "parent_role_id" if kind == "role" else "parent_resource_id"
        by_id = {str(element[id_field]): element for element in ordered}
        children: dict[str | None, list[dict[str, object]]] = {}
        # A row whose parent exists in the master but not in this filtered set is
        # shown at the root and named detached, because the pane must be able to say
        # why the child has no ancestor above it.
        orphaned: set[str] = set()
        for element in ordered:
            key = str(element[id_field])
            raw = _text_or_none(element.get(parent_field))
            if raw is not None and (raw == key or raw not in by_id):
                orphaned.add(key)
            parent = raw if raw in by_id and raw != key else None
            children.setdefault(parent, []).append(element)
        result: list[dict[str, object]] = []
        visited: set[str] = set()
        placed_level: dict[str, int] = {}

        def visit(parent: str | None, guard: frozenset[str]) -> None:
            for element in children.get(parent, []):
                key = str(element[id_field])
                if key in visited or key in guard:
                    continue
                visited.add(key)
                level = 0 if parent is None else placed_level.get(parent, 0) + 1
                placed_level[key] = level
                result.append(
                    {
                        **element,
                        "group_key": None,
                        "group_label": None,
                        "tree_level": level,
                        "detached": key in orphaned,
                    }
                )
                visit(key, guard | {key})

        visit(None, frozenset())
        for element in ordered:
            key = str(element[id_field])
            if key in visited:
                continue
            visited.add(key)
            placed_level[key] = 0
            result.append(
                {
                    **element,
                    "group_key": None,
                    "group_label": None,
                    "tree_level": 0,
                    # Its parent exists but the active filter excluded it, so the
                    # row is shown at the root and named as detached.
                    "detached": _text_or_none(element.get(parent_field)) is not None,
                }
            )
        return result

    def _selection(
        self,
        elements: Sequence[dict[str, object]],
        request: ResourceExplorerRequest,
        period_basis: str,
        groups: Sequence[dict[str, object]] = (),
    ) -> dict[str, object]:
        """The clicked elements, and the totals the layout's profile draws from them.

        "To display data in the current layout for a resource element, click the
        element in the Resource Explorer window" (printed p. 13) — so the payload
        carries the selection's own rollup and time-phased buckets rather than
        leaving the client to re-add the visible rows. A grouped tree is clickable
        at its header row too, so a group key resolves to the sum of its members; an
        element selected beside its own group is named as superseded rather than
        counted twice.
        """

        by_key = {str(element["key"]): element for element in elements}
        group_by_key = {str(group["key"]): group for group in groups}
        members: dict[str, list[dict[str, object]]] = {}
        for element in elements:
            group_key = element.get("group_key")
            if group_key is not None:
                members.setdefault(str(group_key), []).append(element)
        selected_groups = [key for key in request.selected if key in group_by_key]
        resolved: list[str] = list(selected_groups)
        unknown: list[str] = []
        superseded: list[str] = []
        included: list[dict[str, object]] = []
        for key in selected_groups:
            included.extend(members.get(key, ()))
        for key in request.selected:
            if key in group_by_key:
                continue
            element = by_key.get(key)
            if element is None:
                unknown.append(key)
                continue
            group_key = element.get("group_key")
            if group_key is not None and str(group_key) in group_by_key and str(group_key) in selected_groups:
                superseded.append(key)
                continue
            resolved.append(key)
            included.append(element)
        resource_ids: set[str] = set()
        for element in included:
            if element["kind"] == "resource":
                resource_ids.add(str(element["resource_id"]))
            else:
                resource_ids |= {str(item) for item in element.get("resource_ids", ())}
        return {
            "requested": list(request.selected),
            "resolved": resolved,
            "unknown": unknown,
            "superseded": superseded,
            "resource_ids": sorted(resource_ids),
            "period_basis": period_basis if included else "none_selected",
            "totals": _rollup(included),
        }


def _text_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None


def _presence(source: object, when_present: str) -> str:
    return when_present if source is not None else "unavailable"


def _columns(names: Sequence[str]) -> list[dict[str, object]]:
    return [{"field": name, "numeric": _is_numeric_field(name)} for name in names]


def _resource_filter_values(
    resource_id: str, record: Any, primary_role: str | None
) -> dict[str, str | None]:
    return {
        "resource_id": resource_id,
        "name": _text_or_none(record.name if record is not None else None) or resource_id,
        "resource_type": _text_or_none(record.resource_type if record is not None else None),
        "primary_role": primary_role,
        "unit_of_measure": _text_or_none(record.unit_of_measure if record is not None else None),
        "is_active": None
        if record is None
        else ("true" if record.is_active else "false"),
        "parent_resource_id": _text_or_none(record.parent_resource_id if record is not None else None),
    }


def _role_filter_values(role_id: str, role: Any) -> dict[str, str | None]:
    return {
        "role_id": role_id,
        "name": _text_or_none(role.name if role is not None else None) or role_id,
        "parent_role_id": _text_or_none(role.parent_role_id if role is not None else None),
    }


_PROJECT_SCOPE_DIVERGENCE: dict[str, object] = {
    "code": "ENTERPRISE_FILTER_SCOPE_PROJECT",
    "detail": (
        "All Resources, All Active Resources and All Roles read this project's "
        "dictionaries; the reference product reads the enterprise and accumulates "
        "current project resources across every selected project."
    ),
}


@dataclass(frozen=True)
class ResourceExplorerAPI:
    """Versioned HTTP-facing adapter with scope and permission enforcement."""

    service: ResourceExplorerService
    authorization_policy: AuthorizationPolicy
    resource_security: Any | None = None

    def read(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext,
        request: ResourceExplorerRequest | None = None,
    ) -> dict[str, object]:
        scope.validate()
        auth_context.validate()
        if (
            auth_context.tenant_id != scope.tenant_id
            or auth_context.project_id != scope.project_id
        ):
            raise AuthorizationError("CROSS_SCOPE_ACCESS")
        if not self.authorization_policy.is_allowed(auth_context, Permission.PROJECT_READ):
            raise AuthorizationError("RESOURCE_EXPLORER_READ_NOT_AUTHORIZED")
        explorer_request = request or ResourceExplorerRequest()
        return self.service.build(
            scope,
            request=explorer_request,
            resource_access=self._access(scope, auth_context, explorer_request),
        )

    def _access(
        self,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        request: ResourceExplorerRequest,
    ) -> ResourceAccess | None:
        if self.resource_security is None or request.view != "resource":
            return None
        source = self.service.sources.resource_repository
        if source is None:
            return None
        items = source.list(scope.tenant_id, scope.project_id, scope.project_revision)
        return self.resource_security.access_for(
            tenant_id=scope.tenant_id,
            user_id=auth_context.user_id,
            roles=auth_context.roles,
            pairs=tuple((item.resource_id, item.parent_resource_id or "") for item in items),
        )


__all__ = [
    "EXPLORER_DIRECTIONS",
    "EXPLORER_GROUPS",
    "EXPLORER_SCALES",
    "EXPLORER_VIEWS",
    "NO_PRIMARY_ROLE",
    "RESOURCE_EXPLORER_VERSION",
    "RESOURCE_FILTER_FIELDS",
    "RESOURCE_FILTERS",
    "RESOURCE_GROUP_FIELDS",
    "RESOURCE_SORTS",
    "ROLE_FILTER_FIELDS",
    "ROLE_FILTERS",
    "ROLE_GROUP_FIELDS",
    "ROLE_SORTS",
    "ResourceExplorerAPI",
    "ResourceExplorerError",
    "ResourceExplorerRequest",
    "ResourceExplorerService",
    "ResourceExplorerSources",
]
