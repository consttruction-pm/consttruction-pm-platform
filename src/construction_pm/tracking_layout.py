"""Server-side model of a P6 Professional tracking layout (TRK-002).

Help basis: P6 Professional v26 G57535-02, Ch.8, as committed in
``docs/reference/help/engineering-v26/pages.txt``. Each page number below is the
page of that file whose footer the text sits above (the same derivation
``tests/test_privilege_gates_v26.py`` uses for the privilege table):

* p.373 "Types of tracking layouts" -- a tracking layout is one of four kinds,
  and a Project Gantt/Profile is *columns plus a Gantt Chart in the Top Layout
  window* with *time-distributed data as a profile or spreadsheet in the Bottom
  Layout window*.
* p.373 "Share a layout with other users" and p.374 "Save a tracking layout" --
  a layout is named and its availability is Current User, All Users, or Another
  User.
* p.374 "Export a tracking layout" / "Import a tracking layout" / "Delete a
  tracking layout" -- the register is a document store with an exchange format,
  and a layout is removed explicitly.
* p.375 "Hide or show the bottom window…", "…the top window…", "…the left
  columns…" -- visibility is part of the saved layout, in three independent
  toggles, and the same page adds "Define columns for a tracking layout".
* p.377 "Filter a tracking layout" -- a filter is Any/All of the Following over
  ordered ``Parameter / Is / Value`` rows.
* p.382 "Project Gantt/Profiles" -- profile settings choose cost or unit data,
  actual-to-date or past-period actuals, the resource classes to include, bars
  or curves for baseline/actual/remaining values by date or cumulatively, and a
  cumulative earned-value curve; a spreadsheet selects time-distributed fields;
  the timescale and date format apply to Gantt, profile and spreadsheet alike.
* p.384 "Create a Project Gantt/Profile" -- bars carry a name, a timescale and a
  filter, and the creator picks the users the layout is available to.

What this module is: the document, its validation, and its exchange form. It
computes nothing. It does not schedule, level, or price anything, and it holds no
activity rows -- a layout names *what to show*, which is why the export format
refuses anything else (see :func:`from_exchange_document`).

Boundary with existing units, kept deliberately:

* ``p6_layout_definition_repository.LayoutColumn`` is reused instead of a second
  column record, so a tracking layout's columns normalize exactly the way the
  Columns dialog already normalizes them, and ``label`` stays optional.
* ``tracking_read_model.py`` answers *what the numbers are* (scale, grouping,
  sorting of persisted facts). This module answers *what a saved layout says to
  display*. The read model is not modified and does not read this store.
* ``privilege_gates.py`` owns the ``global.edit_global_tracking_layouts`` box
  (G57530-01 p.63, "Edit Global Tracking Layouts option", committed at p.483);
  nothing here decides authorization.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any, Mapping, Sequence

from .p6_layout_definition_repository import (
    LayoutColumn,
    P6LayoutPersistenceError,
    layout_column_from_mapping,
)

TRACKING_LAYOUT_CONTRACT = "p6-tracking-layout.v1"
TRACKING_LAYOUT_EXCHANGE_FORMAT = "cubi-tracking-layout.v1"

# p.373: the four kinds a tracking layout may be.
LAYOUT_KINDS = (
    "project-table",
    "project-bar-chart",
    "project-gantt-profile",
    "resource-analysis",
)

# p.373 + p.382: the kind decides what the Top Layout window can show. The
# mapping is the audit's answer to "which panes does a layout own" -- a layout
# that contradicts its own kind is refused rather than silently reinterpreted.
KIND_TOP_PANE = {
    "project-table": "table",
    "project-bar-chart": "bar-chart",
    "project-gantt-profile": "gantt",
    "resource-analysis": "gantt",
}

# p.375: the top window is hidden with "Hide Top Window", which leaves its kind
# alone, so hiding is the ``visible`` flag and never a pane value. The bottom
# window has both -- "Hide Bottom Window" *and* "View, Show on Bottom, No Bottom
# Layout" -- so a bottom pane may genuinely be "hidden".
TOP_PANES = ("table", "bar-chart", "gantt")
BOTTOM_PANES = ("profile", "spreadsheet", "hidden")

# p.373: availability of a saved layout.
LAYOUT_AVAILABILITY = ("current-user", "all-users", "another-user")

# p.377: the Parameter/Is/Value table. The operator vocabulary is the comparison
# set the dialog offers for the fields CUBI's read model can actually supply; a
# value the reference product has but CUBI does not store is not offered here.
FILTER_COMBINATORS = ("all", "any")
FILTER_OPERATORS = (
    "is",
    "is not",
    "is one of",
    "is not one of",
    "contains",
    "does not contain",
    "begins with",
    "ends with",
    "is greater than",
    "is greater than or equal to",
    "is less than",
    "is less than or equal to",
    "is empty",
    "is not empty",
)
_UNARY_OPERATORS = frozenset({"is empty", "is not empty"})

# p.377 "Group and sort … using standard settings": "you can group and sort by
# project, EPS/WBS, OBS, or WBS category".
GROUP_STANDARD = ("none", "project", "eps-wbs", "obs", "wbs-category")
TRACKING_SORTS = (
    "activity_id",
    "name",
    "start",
    "finish",
    "total_float",
    "percent_complete",
    "status",
)
SORT_DIRECTIONS = ("asc", "desc")

# p.382: profile settings.
PROFILE_BASIS = ("cost", "units")
PROFILE_ACTUALS = ("actual-to-date", "past-period-actuals")
PROFILE_RESOURCE_CLASSES = ("labor", "nonlabor", "material", "expense")
PROFILE_SERIES_SOURCES = ("baseline", "actual", "remaining", "forecast", "projected")
PROFILE_SERIES_DEPICTIONS = ("date", "cumulative")
PROFILE_HISTOGRAMS = ("regular", "stacked")

# p.382: "specify a timescale and date format". ``day/week/month`` are the
# increments the persisted tracking read model buckets on; anything else would
# describe a view CUBI cannot render, so it is refused instead of approximated.
TIMESCALE_INCREMENT = ("day", "week", "month", "quarter", "year", "fiscal-year", "fiscal-period")
DATE_FORMATS = ("yyyy-MM-dd", "MM/dd/yyyy", "dd/MM/yyyy", "dd.MM.yyyy")

# p.384: a Gantt bar of a Project Gantt/Profile has a name, a timescale and a
# filter, beside its style and label. Style and label are presentation the
# window applies at draw time; the layout stores the identity the bar is known by.
BAR_TIMESCALES = ("current", "forecast", "expected", "target", "actual", "remaining", "projected")

LAYOUT_NAME_MAX = 80
LAYOUT_COLUMNS_MAX = 120
FILTER_ROWS_MAX = 40
PROFILE_SERIES_MAX = 24
BARS_MAX = 40

_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


class TrackingLayoutError(ValueError):
    """A layout document, a register operation, or an exchange file is invalid.

    ``code`` is what the HTTP layer emits and ``detail`` names the offending
    field, so the window can point at it instead of guessing.
    """

    def __init__(self, code: str, status: int = 400, detail: str = "") -> None:
        super().__init__(code if not detail else f"{code}: {detail}")
        self.code = code
        self.status = status
        self.detail = detail


def _require(condition: bool, code: str, detail: str) -> None:
    if not condition:
        raise TrackingLayoutError(code, detail=detail)


# ------------------------------------------------------------------ filter

@dataclass(frozen=True)
class FilterRow:
    field_id: str
    operator: str
    value: str | None = None

    def validate(self) -> None:
        _require(
            bool(self.field_id) and len(self.field_id) <= 120,
            "TRACKING_LAYOUT_FILTER_FIELD",
            self.field_id,
        )
        _require(self.operator in FILTER_OPERATORS, "TRACKING_LAYOUT_FILTER_OPERATOR", self.operator)
        if self.operator in _UNARY_OPERATORS:
            _require(self.value is None, "TRACKING_LAYOUT_FILTER_VALUE_FORBIDDEN", self.operator)
        else:
            _require(
                self.value is not None and self.value != "",
                "TRACKING_LAYOUT_FILTER_VALUE_REQUIRED",
                self.operator,
            )

    def as_dict(self) -> dict[str, Any]:
        return {"field": self.field_id, "is": self.operator, "value": self.value}


@dataclass(frozen=True)
class LayoutFilter:
    """p.377: "Any of the Following" or "All of the Following" over ordered rows."""

    combinator: str = "all"
    rows: tuple[FilterRow, ...] = ()

    def validate(self) -> None:
        _require(self.combinator in FILTER_COMBINATORS, "TRACKING_LAYOUT_FILTER_COMBINATOR", self.combinator)
        _require(len(self.rows) <= FILTER_ROWS_MAX, "TRACKING_LAYOUT_FILTER_ROWS_LIMIT", str(len(self.rows)))
        for row in self.rows:
            row.validate()

    def as_dict(self) -> dict[str, Any]:
        return {"combinator": self.combinator, "rows": [row.as_dict() for row in self.rows]}


def filter_from_payload(payload: object) -> LayoutFilter:
    if payload is None:
        return LayoutFilter()
    _require(isinstance(payload, Mapping), "TRACKING_LAYOUT_FILTER_SHAPE", type(payload).__name__)
    assert isinstance(payload, Mapping)
    rows = payload.get("rows", ())
    _require(isinstance(rows, Sequence) and not isinstance(rows, str), "TRACKING_LAYOUT_FILTER_ROWS_SHAPE", "")
    combinator = str(payload.get("combinator", "all"))
    parsed = tuple(_filter_row_from_mapping(row) for row in rows)
    layout_filter = LayoutFilter(combinator=combinator, rows=parsed)
    layout_filter.validate()
    return layout_filter


def _filter_row_from_mapping(item: object) -> FilterRow:
    _require(isinstance(item, Mapping), "TRACKING_LAYOUT_FILTER_ROW_SHAPE", type(item).__name__)
    assert isinstance(item, Mapping)
    raw = item.get("value", None)
    return FilterRow(
        field_id=str(item.get("field", "")),
        operator=str(item.get("is", "")),
        value=None if raw is None else str(raw),
    )


# ------------------------------------------------------------ panes

@dataclass(frozen=True)
class GanttBar:
    bar_id: str
    name: str
    timescale: str = "current"
    filter_id: str | None = None
    visible: bool = True

    def validate(self) -> None:
        _require(bool(self.bar_id) and len(self.bar_id) <= 80, "TRACKING_LAYOUT_BAR_ID", self.bar_id)
        _require(bool(self.name) and len(self.name) <= LAYOUT_NAME_MAX, "TRACKING_LAYOUT_BAR_NAME", self.name)
        _require(self.timescale in BAR_TIMESCALES, "TRACKING_LAYOUT_BAR_TIMESCALE", self.timescale)

    def as_dict(self) -> dict[str, Any]:
        return {
            "bar_id": self.bar_id,
            "name": self.name,
            "timescale": self.timescale,
            "filter_id": self.filter_id,
            "visible": self.visible,
        }


@dataclass(frozen=True)
class ProfileSeries:
    """p.382: bars/curves that depict baseline, actual, remaining or forecast values."""

    source: str
    depiction: str = "date"
    visible: bool = True
    color: str | None = None

    def validate(self) -> None:
        _require(self.source in PROFILE_SERIES_SOURCES, "TRACKING_LAYOUT_SERIES_SOURCE", self.source)
        _require(self.depiction in PROFILE_SERIES_DEPICTIONS, "TRACKING_LAYOUT_SERIES_DEPICTION", self.depiction)

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "depiction": self.depiction,
            "visible": self.visible,
            "color": self.color,
        }


@dataclass(frozen=True)
class ProfileOptions:
    """p.382 profile settings, stored as the layout states rather than recomputed."""

    basis: str = "cost"
    actuals: str = "actual-to-date"
    resource_classes: tuple[str, ...] = ()
    series: tuple[ProfileSeries, ...] = ()
    earned_value_cumulative: bool = False
    histogram: str = "regular"

    def validate(self) -> None:
        _require(self.basis in PROFILE_BASIS, "TRACKING_LAYOUT_PROFILE_BASIS", self.basis)
        _require(self.actuals in PROFILE_ACTUALS, "TRACKING_LAYOUT_PROFILE_ACTUALS", self.actuals)
        _require(self.histogram in PROFILE_HISTOGRAMS, "TRACKING_LAYOUT_PROFILE_HISTOGRAM", self.histogram)
        _require(
            len(self.resource_classes) == len(set(self.resource_classes)),
            "TRACKING_LAYOUT_PROFILE_CLASSES_DUPLICATE",
            ",".join(self.resource_classes),
        )
        for name in self.resource_classes:
            _require(name in PROFILE_RESOURCE_CLASSES, "TRACKING_LAYOUT_PROFILE_CLASS", name)
        _require(len(self.series) <= PROFILE_SERIES_MAX, "TRACKING_LAYOUT_SERIES_LIMIT", str(len(self.series)))
        for series in self.series:
            series.validate()

    def as_dict(self) -> dict[str, Any]:
        return {
            "basis": self.basis,
            "actuals": self.actuals,
            "resource_classes": list(self.resource_classes),
            "series": [series.as_dict() for series in self.series],
            "earned_value_cumulative": self.earned_value_cumulative,
            "histogram": self.histogram,
        }


def profile_from_payload(payload: object) -> ProfileOptions:
    if payload is None:
        return ProfileOptions()
    _require(isinstance(payload, Mapping), "TRACKING_LAYOUT_PROFILE_SHAPE", type(payload).__name__)
    assert isinstance(payload, Mapping)
    series = payload.get("series", ())
    _require(isinstance(series, Sequence) and not isinstance(series, str), "TRACKING_LAYOUT_SERIES_SHAPE", "")
    classes = payload.get("resource_classes", ())
    _require(
        isinstance(classes, Sequence) and not isinstance(classes, str),
        "TRACKING_LAYOUT_PROFILE_CLASSES_SHAPE",
        "",
    )
    options = ProfileOptions(
        basis=str(payload.get("basis", "cost")),
        actuals=str(payload.get("actuals", "actual-to-date")),
        resource_classes=tuple(str(name) for name in classes),
        series=tuple(_series_from_mapping(item) for item in series),
        earned_value_cumulative=bool(payload.get("earned_value_cumulative", False)),
        histogram=str(payload.get("histogram", "regular")),
    )
    options.validate()
    return options


def _series_from_mapping(item: object) -> ProfileSeries:
    _require(isinstance(item, Mapping), "TRACKING_LAYOUT_SERIES_ITEM_SHAPE", type(item).__name__)
    assert isinstance(item, Mapping)
    color = item.get("color")
    return ProfileSeries(
        source=str(item.get("source", "")),
        depiction=str(item.get("depiction", "date")),
        visible=bool(item.get("visible", True)),
        color=None if color is None else str(color),
    )


@dataclass(frozen=True)
class LayoutPane:
    """One Top/Bottom Layout window: what it shows and whether it is hidden.

    ``show_left_columns`` is p.375's "Hide or show the left columns": the columns
    stay part of the layout, only their display changes, which is why the
    visibility flag lives beside the column list instead of replacing it.
    """

    pane: str
    visible: bool = True
    show_left_columns: bool = True
    columns: tuple[LayoutColumn, ...] = ()
    bars: tuple[GanttBar, ...] = ()
    timescale_fields: tuple[str, ...] = ()
    profile: ProfileOptions | None = None

    def validate(self, *, side: str) -> None:
        allowed = TOP_PANES if side == "top" else BOTTOM_PANES
        _require(self.pane in allowed, "TRACKING_LAYOUT_PANE", f"{side}:{self.pane}")
        _require(len(self.columns) <= LAYOUT_COLUMNS_MAX, "TRACKING_LAYOUT_COLUMNS_LIMIT", side)
        _normalized_columns(self.columns, side)
        _require(len(self.bars) <= BARS_MAX, "TRACKING_LAYOUT_BARS_LIMIT", side)
        _require(
            len({bar.bar_id for bar in self.bars}) == len(self.bars),
            "TRACKING_LAYOUT_BAR_DUPLICATE",
            side,
        )
        for bar in self.bars:
            bar.validate()
        _require(
            len(self.timescale_fields) == len(set(self.timescale_fields)),
            "TRACKING_LAYOUT_TIMEFIELD_DUPLICATE",
            side,
        )
        for name in self.timescale_fields:
            _require(bool(name), "TRACKING_LAYOUT_TIMEFIELD", side)
        if self.pane == "gantt" and side == "top":
            # p.382: a Gantt Chart is columns *plus* bars; an empty bar list is a
            # chart with nothing in it, so the layout says so explicitly instead.
            _require(bool(self.bars), "TRACKING_LAYOUT_GANTT_NEEDS_BARS", side)
        if self.pane == "profile" and side == "bottom":
            _require(self.profile is not None, "TRACKING_LAYOUT_PROFILE_REQUIRED", side)
        if self.profile is not None:
            self.profile.validate()

    def as_dict(self) -> dict[str, Any]:
        return {
            "pane": self.pane,
            "visible": self.visible,
            "show_left_columns": self.show_left_columns,
            "columns": [_column_dict(column) for column in self.columns],
            "bars": [bar.as_dict() for bar in self.bars],
            "timescale_fields": list(self.timescale_fields),
            "profile": None if self.profile is None else self.profile.as_dict(),
        }


def pane_from_payload(payload: object, *, side: str, default_pane: str) -> LayoutPane:
    if payload is None:
        return LayoutPane(pane=default_pane)
    _require(isinstance(payload, Mapping), "TRACKING_LAYOUT_PANE_SHAPE", f"{side}:{type(payload).__name__}")
    assert isinstance(payload, Mapping)
    profile = payload.get("profile")
    pane = LayoutPane(
        pane=str(payload.get("pane", default_pane)),
        visible=bool(payload.get("visible", True)),
        show_left_columns=bool(payload.get("show_left_columns", True)),
        columns=_columns_from_payload(payload.get("columns")),
        bars=tuple(_bar_from_mapping(item) for item in _sequence(payload.get("bars"), "TRACKING_LAYOUT_BARS_SHAPE")),
        timescale_fields=tuple(str(name) for name in _sequence(payload.get("timescale_fields"), "TRACKING_LAYOUT_TIMEFIELD_SHAPE")),
        profile=None if profile is None else profile_from_payload(profile),
    )
    pane.validate(side=side)
    return pane


def _bar_from_mapping(item: object) -> GanttBar:
    _require(isinstance(item, Mapping), "TRACKING_LAYOUT_BAR_SHAPE", type(item).__name__)
    assert isinstance(item, Mapping)
    return GanttBar(
        bar_id=str(item.get("bar_id", "")),
        name=str(item.get("name", "")),
        timescale=str(item.get("timescale", "current")),
        filter_id=None if item.get("filter_id") is None else str(item.get("filter_id")),
        visible=bool(item.get("visible", True)),
    )


def _sequence(value: object, code: str) -> Sequence[object]:
    _require(value is None or (isinstance(value, Sequence) and not isinstance(value, str)), code, "")
    return () if value is None else value


def _columns_from_payload(value: object) -> tuple[LayoutColumn, ...]:
    if value is None:
        return ()
    _require(isinstance(value, Sequence) and not isinstance(value, str), "TRACKING_LAYOUT_COLUMNS_SHAPE", "")
    try:
        return tuple(layout_column_from_mapping(item) for item in value)
    except P6LayoutPersistenceError as exc:
        raise TrackingLayoutError("TRACKING_LAYOUT_COLUMN", detail=str(exc)) from exc


def _normalized_columns(columns: Sequence[LayoutColumn], side: str) -> None:
    if tuple(column.order for column in columns) != tuple(range(len(columns))):
        raise TrackingLayoutError("TRACKING_LAYOUT_COLUMNS_NOT_NORMALIZED", detail=side)
    ids = [column.field_id for column in columns]
    if any(not str(field_id).strip() for field_id in ids):
        raise TrackingLayoutError("TRACKING_LAYOUT_COLUMN_FIELD", detail=side)
    if len(ids) != len(set(ids)):
        raise TrackingLayoutError("TRACKING_LAYOUT_COLUMN_DUPLICATE", detail=side)
    for column in columns:
        if column.alignment not in {"start", "center", "end"} or column.width < 0:
            raise TrackingLayoutError("TRACKING_LAYOUT_COLUMN_PRESENTATION", detail=side)


def _column_dict(column: LayoutColumn) -> dict[str, Any]:
    return dict(column.__dict__)


# ------------------------------------------------------------ group / sort / time

@dataclass(frozen=True)
class GroupSort:
    """p.377: a standard grouping, or a custom one the layout names itself."""

    standard: str = "none"
    sort: str = "start"
    direction: str = "asc"

    def validate(self) -> None:
        _require(self.standard in GROUP_STANDARD, "TRACKING_LAYOUT_GROUP_STANDARD", self.standard)
        _require(self.sort in TRACKING_SORTS, "TRACKING_LAYOUT_SORT", self.sort)
        _require(self.direction in SORT_DIRECTIONS, "TRACKING_LAYOUT_SORT_DIRECTION", self.direction)

    def as_dict(self) -> dict[str, Any]:
        return {"standard": self.standard, "sort": self.sort, "direction": self.direction}


@dataclass(frozen=True)
class Timescale:
    major: str = "month"
    minor: str = "week"
    date_format: str = "yyyy-MM-dd"

    def validate(self) -> None:
        _require(self.major in TIMESCALE_INCREMENT, "TRACKING_LAYOUT_TIMESCALE_MAJOR", self.major)
        _require(self.minor in TIMESCALE_INCREMENT, "TRACKING_LAYOUT_TIMESCALE_MINOR", self.minor)
        _require(self.date_format in DATE_FORMATS, "TRACKING_LAYOUT_DATE_FORMAT", self.date_format)

    def as_dict(self) -> dict[str, Any]:
        return {"major": self.major, "minor": self.minor, "date_format": self.date_format}


# ------------------------------------------------------------ the layout document

@dataclass(frozen=True)
class TrackingLayout:
    """One saved tracking layout, as the register stores it."""

    tenant_id: str
    project_id: str
    layout_id: str
    name: str
    kind: str
    owner_user_id: str
    available_to: str = "current-user"
    shared_user_id: str | None = None
    revision: int = 0
    top: LayoutPane = field(default_factory=lambda: LayoutPane("table"))
    bottom: LayoutPane = field(default_factory=lambda: LayoutPane("hidden"))
    visibility_expand: str = "highest"
    group_sort: GroupSort = field(default_factory=GroupSort)
    timescale: Timescale = field(default_factory=Timescale)
    layout_filter: LayoutFilter = field(default_factory=LayoutFilter)
    created_by: str = ""
    notes: str | None = None

    def validate(self) -> None:
        _require(bool(self.tenant_id), "TRACKING_LAYOUT_TENANT_REQUIRED", "")
        _require(bool(self.project_id), "TRACKING_LAYOUT_PROJECT_REQUIRED", "")
        _require(
            bool(self.layout_id) and all(char in _ID_CHARS for char in self.layout_id),
            "TRACKING_LAYOUT_ID",
            self.layout_id,
        )
        _require(bool(self.owner_user_id), "TRACKING_LAYOUT_OWNER_REQUIRED", "")
        name = self.name
        _require(
            bool(name.strip()) and name == name.strip() and 0 < len(name) <= LAYOUT_NAME_MAX,
            "TRACKING_LAYOUT_NAME",
            name,
        )
        _require(
            not any(ord(char) < 32 for char in name),
            "TRACKING_LAYOUT_NAME",
            "control characters",
        )
        _require(self.kind in LAYOUT_KINDS, "TRACKING_LAYOUT_KIND", self.kind)
        _require(self.available_to in LAYOUT_AVAILABILITY, "TRACKING_LAYOUT_AVAILABILITY", self.available_to)
        if self.available_to == "another-user":
            _require(bool(self.shared_user_id), "TRACKING_LAYOUT_SHARED_USER_REQUIRED", self.available_to)
        else:
            _require(self.shared_user_id is None, "TRACKING_LAYOUT_SHARED_USER_FORBIDDEN", self.available_to)
        # p.373: the kind decides the Top Layout window's content.
        _require(self.top.pane == KIND_TOP_PANE[self.kind], "TRACKING_LAYOUT_KIND_PANE_MISMATCH", f"{self.kind}/{self.top.pane}")
        _require(
            self.visibility_expand in ("all", "highest"),
            "TRACKING_LAYOUT_EXPAND",
            self.visibility_expand,
        )
        _require(self.revision >= 0, "TRACKING_LAYOUT_REVISION", str(self.revision))
        self.top.validate(side="top")
        self.bottom.validate(side="bottom")
        self.group_sort.validate()
        self.timescale.validate()
        self.layout_filter.validate()

    # -- derived views the window needs, without a second source of truth --
    def visibility(self) -> dict[str, bool]:
        """p.375's three toggles, read back the way the window asks for them."""

        return {
            "top": self.top.visible and self.top.pane != "hidden",
            "bottom": self.bottom.visible and self.bottom.pane != "hidden",
            "left_columns": self.top.show_left_columns,
            "bottom_left_columns": self.bottom.show_left_columns,
        }

    def visible_columns(self, side: str = "top") -> tuple[LayoutColumn, ...]:
        pane = self.top if side == "top" else self.bottom
        if not pane.show_left_columns:
            return ()
        return tuple(column for column in pane.columns if column.visible)

    def as_document(self) -> dict[str, Any]:
        """The stored/persisted form of this layout."""

        return {
            "schema_version": TRACKING_LAYOUT_CONTRACT,
            "layout_id": self.layout_id,
            "name": self.name,
            "kind": self.kind,
            "available_to": self.available_to,
            "shared_user_id": self.shared_user_id,
            "revision": self.revision,
            "top": self.top.as_dict(),
            "bottom": self.bottom.as_dict(),
            "visibility_expand": self.visibility_expand,
            "group_sort": self.group_sort.as_dict(),
            "timescale": self.timescale.as_dict(),
            "filter": self.layout_filter.as_dict(),
            "notes": self.notes,
        }

    def as_entry(self) -> dict[str, Any]:
        """The list-row form: enough to render the Open dialog, not the document."""

        return {
            "layout_id": self.layout_id,
            "name": self.name,
            "kind": self.kind,
            "available_to": self.available_to,
            "revision": self.revision,
            "owner": self.owner_user_id,
            "created_by": self.created_by or self.owner_user_id,
        }

    def canonical(self) -> str:
        """Stable text of the layout content, used to detect an idempotent retry.

        ``revision`` and the ownership fields are excluded: a retry of the same
        content must hash the same whether it is the first write or the third, and
        an availability change is a *different* layout state, so it is included.
        """

        document = self.as_document()
        for key in ("revision",):
            document.pop(key, None)
        return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)

    def with_revision(self, revision: int) -> "TrackingLayout":
        return replace(self, revision=revision)


def layout_from_payload(
    payload: object,
    *,
    tenant_id: str,
    project_id: str,
    owner_user_id: str,
    layout_id: str,
    revision: int,
    created_by: str = "",
) -> TrackingLayout:
    """Parse one request document, refusing anything outside the layout vocabulary.

    The key set is a strict allow-list on purpose: a tracking layout is
    presentation, and a caller who smuggles activity ids, dates or money into a
    layout save must be told the shape is wrong rather than have the field
    ignored.
    """

    _require(isinstance(payload, Mapping), "TRACKING_LAYOUT_SHAPE", type(payload).__name__)
    assert isinstance(payload, Mapping)
    unknown = sorted(key for key in payload if key not in _DOCUMENT_KEYS)
    _require(not unknown, "TRACKING_LAYOUT_UNKNOWN_FIELD", ",".join(str(key) for key in unknown))
    schema_version = payload.get("schema_version", TRACKING_LAYOUT_CONTRACT)
    _require(
        schema_version == TRACKING_LAYOUT_CONTRACT,
        "TRACKING_LAYOUT_CONTRACT_VERSION_UNSUPPORTED",
        str(schema_version),
    )
    kind = str(payload.get("kind", ""))
    top = pane_from_payload(
        payload.get("top"),
        side="top",
        default_pane=KIND_TOP_PANE.get(kind, "table"),
    )
    bottom = pane_from_payload(
        payload.get("bottom"),
        side="bottom",
        default_pane="hidden",
    )
    group_sort = _group_sort_from_payload(payload.get("group_sort"))
    timescale = _timescale_from_payload(payload.get("timescale"))
    name = str(payload.get("name", ""))
    shared = payload.get("shared_user_id")
    layout = TrackingLayout(
        tenant_id=tenant_id,
        project_id=project_id,
        layout_id=layout_id,
        name=name,
        kind=kind,
        owner_user_id=owner_user_id,
        available_to=str(payload.get("available_to", "current-user")),
        shared_user_id=None if shared is None else str(shared),
        revision=revision,
        top=top,
        bottom=bottom,
        visibility_expand=str(payload.get("visibility_expand", "highest")),
        group_sort=group_sort,
        timescale=timescale,
        layout_filter=filter_from_payload(payload.get("filter")),
        created_by=created_by or owner_user_id,
        notes=None if payload.get("notes") is None else str(payload.get("notes")),
    )
    layout.validate()
    return layout


_DOCUMENT_KEYS = frozenset(
    {
        "schema_version",
        "layout_id",
        "name",
        "kind",
        "available_to",
        "shared_user_id",
        "revision",
        "top",
        "bottom",
        "visibility_expand",
        "group_sort",
        "timescale",
        "filter",
        "notes",
    }
)


def _group_sort_from_payload(payload: object) -> GroupSort:
    if payload is None:
        return GroupSort()
    _require(isinstance(payload, Mapping), "TRACKING_LAYOUT_GROUP_SHAPE", type(payload).__name__)
    assert isinstance(payload, Mapping)
    group_sort = GroupSort(
        standard=str(payload.get("standard", "none")),
        sort=str(payload.get("sort", "start")),
        direction=str(payload.get("direction", "asc")),
    )
    group_sort.validate()
    return group_sort


def _timescale_from_payload(payload: object) -> Timescale:
    if payload is None:
        return Timescale()
    _require(isinstance(payload, Mapping), "TRACKING_LAYOUT_TIMESCALE_SHAPE", type(payload).__name__)
    assert isinstance(payload, Mapping)
    timescale = Timescale(
        major=str(payload.get("major", "month")),
        minor=str(payload.get("minor", "week")),
        date_format=str(payload.get("date_format", "yyyy-MM-dd")),
    )
    timescale.validate()
    return timescale


# ------------------------------------------------------------ exchange (p.374)

_EXCHANGE_KEYS = frozenset({"format", "name", "layout"})


def to_exchange_document(layout: TrackingLayout) -> dict[str, Any]:
    """The exported file body: presentation only, never project data.

    ``format`` is a deliberate sibling of the client's ``cubi-layout.v1`` column
    exchange (``workspace-layout-selector.ts``) so one importer can tell the two
    documents apart instead of guessing from the payload.
    """

    return {
        "format": TRACKING_LAYOUT_EXCHANGE_FORMAT,
        "name": layout.name,
        "layout": layout.as_document(),
    }


def layout_from_exchange_document(
    document: object,
    *,
    tenant_id: str,
    project_id: str,
    owner_user_id: str,
    layout_id: str,
    created_by: str = "",
) -> TrackingLayout:
    """Read an exported file back, with the same strictness as a save.

    An import always lands as revision 0 owned by the importing user: the file
    carries no tenant, no project and no owner, so the values the caller supplies
    win over whatever the file claims, and a layout imported into another project
    can never point at rows that project does not have.
    """

    _require(isinstance(document, Mapping), "TRACKING_LAYOUT_EXCHANGE_SHAPE", type(document).__name__)
    assert isinstance(document, Mapping)
    unknown = sorted(key for key in document if key not in _EXCHANGE_KEYS)
    _require(not unknown, "TRACKING_LAYOUT_EXCHANGE_UNKNOWN_FIELD", ",".join(str(key) for key in unknown))
    _require(
        document.get("format") == TRACKING_LAYOUT_EXCHANGE_FORMAT,
        "TRACKING_LAYOUT_EXCHANGE_FORMAT_UNSUPPORTED",
        str(document.get("format")),
    )
    body = document.get("layout")
    _require(isinstance(body, Mapping), "TRACKING_LAYOUT_EXCHANGE_LAYOUT_SHAPE", "")
    assert isinstance(body, Mapping)
    name = str(document.get("name") or body.get("name") or "")
    payload = dict(body)
    payload["name"] = name
    payload.pop("tenant_id", None)
    payload.pop("project_id", None)
    layout = layout_from_payload(
        payload,
        tenant_id=tenant_id,
        project_id=project_id,
        owner_user_id=owner_user_id,
        layout_id=layout_id,
        revision=0,
        created_by=created_by or owner_user_id,
    )
    return layout


__all__ = [
    "BAR_TIMESCALES",
    "BOTTOM_PANES",
    "GROUP_STANDARD",
    "GanttBar",
    "KIND_TOP_PANE",
    "LAYOUT_AVAILABILITY",
    "LAYOUT_COLUMNS_MAX",
    "LAYOUT_KINDS",
    "LAYOUT_NAME_MAX",
    "LayoutFilter",
    "LayoutPane",
    "PROFILE_ACTUALS",
    "PROFILE_BASIS",
    "PROFILE_HISTOGRAMS",
    "PROFILE_RESOURCE_CLASSES",
    "PROFILE_SERIES_DEPICTIONS",
    "PROFILE_SERIES_SOURCES",
    "ProfileOptions",
    "ProfileSeries",
    "SORT_DIRECTIONS",
    "TIMESCALE_INCREMENT",
    "TOP_PANES",
    "TRACKING_LAYOUT_CONTRACT",
    "TRACKING_LAYOUT_EXCHANGE_FORMAT",
    "TRACKING_SORTS",
    "Timescale",
    "TrackingLayout",
    "TrackingLayoutError",
    "filter_from_payload",
    "layout_from_exchange_document",
    "layout_from_payload",
    "pane_from_payload",
    "profile_from_payload",
    "to_exchange_document",
]
