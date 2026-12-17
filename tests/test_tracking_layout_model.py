"""The tracking-layout document: what V26 says a layout is, and what this build refuses.

Row: TRK-002 ("Tracking top/bottom layout and profiles … Visibility, column,
filter and Gantt/profile tests") in
``docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md``.

Help basis: P6 Professional v26 G57535-02, Ch.8, as committed in
``docs/reference/help/engineering-v26/pages.txt``. The page numbers below are the
pages of that file whose footer the heading sits above -- the same derivation
``tests/test_privilege_gates_v26.py`` uses for the privilege table -- and
``test_the_help_text_still_names_the_four_kinds`` re-reads them so a citation
fails instead of rotting.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from construction_pm.tracking_layout import (
    BOTTOM_PANES,
    GROUP_STANDARD,
    LAYOUT_KINDS,
    TOP_PANES,
    TRACKING_LAYOUT_CONTRACT,
    TRACKING_LAYOUT_EXCHANGE_FORMAT,
    TrackingLayout,
    TrackingLayoutError,
    layout_from_exchange_document,
    layout_from_payload,
    profile_from_payload,
    to_exchange_document,
)

HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)

# Chapter 8 of G57535-02 starts at pages.txt index 372, so index n prints
# "Page {n - 371} of 31". Every citation below is an index; the printed page is
# re-derived in help_page().
CHAPTER_8_FIRST_PAGE = 372
# "Types of tracking layouts" and what each kind puts in which window.
KIND_HELP_PAGE = 373
# Save/Save As, Export (.PLF), Import, Delete, Expand/Collapse all.
LIFECYCLE_HELP_PAGE = 374
# Hide top / bottom / left columns, "Edit Column Titles", No Bottom Layout.
VISIBILITY_HELP_PAGE = 375
# "Filter a tracking layout" (Parameter/Is/Value) and group & sort standards.
FILTER_HELP_PAGE = 377
# "Project Gantt/Profiles".
PROFILE_HELP_PAGE = 382

IDENTITY = {
    "tenant_id": "t-1",
    "project_id": "p-1",
    "owner_user_id": "u-1",
    "layout_id": "tl-0001",
}


def column(field_id: str, order: int, **overrides) -> dict:
    payload = {
        "field_id": field_id,
        "visible": True,
        "order": order,
        "label": None,
        "width": 90.0,
        "alignment": "start",
        "pinned": False,
        "frozen": False,
    }
    payload.update(overrides)
    return payload


def gantt_profile(**overrides) -> dict:
    """A Project Gantt/Profile as p.382 describes one, minimal but complete."""

    payload = {
        "schema_version": TRACKING_LAYOUT_CONTRACT,
        "kind": "project-gantt-profile",
        "name": "Monthly cost tracking",
        "available_to": "current-user",
        "revision": 0,
        "top": {
            "pane": "gantt",
            "visible": True,
            "show_left_columns": True,
            "columns": [
                column("activity.id", 0),
                column("activity.name", 1, width=160.0),
                column("activity.total_float", 2, alignment="end"),
            ],
            "bars": [
                {"bar_id": "b-current", "name": "Current", "timescale": "current"},
                {"bar_id": "b-target", "name": "Target", "timescale": "target"},
            ],
        },
        "bottom": {
            "pane": "profile",
            "visible": True,
            "show_left_columns": False,
            "profile": {
                "basis": "cost",
                "actuals": "past-period-actuals",
                "resource_classes": ["labor", "expense"],
                "series": [
                    {"source": "baseline", "depiction": "cumulative"},
                    {"source": "actual", "depiction": "date"},
                ],
                "earned_value_cumulative": True,
                "histogram": "stacked",
            },
        },
        "filter": {
            "combinator": "all",
            "rows": [{"field": "activity.status", "is": "is one of", "value": "Active"}],
        },
        "group_sort": {"standard": "eps-wbs", "sort": "start", "direction": "asc"},
        "timescale": {"major": "month", "minor": "week", "date_format": "yyyy-MM-dd"},
    }
    payload.update(overrides)
    return payload


def build(**overrides) -> TrackingLayout:
    payload = overrides.pop("payload", None) or gantt_profile(**overrides)
    return layout_from_payload(payload, **IDENTITY, revision=payload.get("revision", 0))


def help_page(page: int) -> str:
    """One page of the committed help, flowed onto a single line.

    ``pages.txt`` splits on the form feeds, so page *n* is index *n-1*, and the
    literal line breaks of the PDF would otherwise break every phrase check.
    Chapter 8 starts at index 372, so the printed footer of index *n* reads
    ``Page {n - 371} of 31`` -- checked here, exactly as
    ``tests/test_privilege_gates_v26.py`` checks it for the privilege table, so a
    citation breaks on a corpus shift instead of quietly pointing somewhere else.
    """

    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")
    body = pages[page - 1]
    assert f"Page {page - CHAPTER_8_FIRST_PAGE + 1} of 31" in body, page
    return " ".join(body.split())


def code_of(call) -> str:
    try:
        call()
    except TrackingLayoutError as exc:
        return exc.code
    pytest.fail("expected a TrackingLayoutError")


# ------------------------------------------------------------------ the kinds


def test_the_help_text_still_names_the_four_kinds() -> None:
    """The vocabulary is read back out of the committed help, not remembered.

    Each kind is checked against the English name V26 prints on p.373; a layout
    type the help does not name cannot be added silently.
    """

    body = help_page(KIND_HELP_PAGE)
    assert "You can create four types of tracking layouts" in body
    for label in (
        "Project Table: displays project data in a table",
        "Project Bar Chart: displays project data in a horizontal bar chart",
        "Project Gantt/Profile: displays project information in columns and a Gantt Chart in the Top Layout window",
        "Resource Analysis: displays time-distributed resource usage information in three formats",
    ):
        assert label in body, label
    assert LAYOUT_KINDS == (
        "project-table",
        "project-bar-chart",
        "project-gantt-profile",
        "resource-analysis",
    )


def test_the_kind_decides_the_top_layout_window() -> None:
    """p.373: a table kind shows a table, a Gantt/Profile kind shows a Gantt."""

    for kind, pane in (
        ("project-table", "table"),
        ("project-bar-chart", "bar-chart"),
        ("project-gantt-profile", "gantt"),
        ("resource-analysis", "gantt"),
    ):
        payload = gantt_profile(kind=kind)
        if pane != "gantt":
            payload["top"] = {
                "pane": pane,
                "visible": True,
                "show_left_columns": True,
                "columns": [column("activity.id", 0)],
            }
        layout = layout_from_payload(payload, **IDENTITY, revision=0)
        assert layout.top.pane == pane
        assert layout.kind == kind
    assert "hidden" not in TOP_PANES, "the top window is hidden with the visible flag, not a pane"
    assert "hidden" in BOTTOM_PANES


def test_a_layout_that_contradicts_its_kind_is_refused() -> None:
    """The kind is not decoration: a Gantt pane under a table kind is a bug."""

    assert code_of(lambda: build(kind="project-table")) == "TRACKING_LAYOUT_KIND_PANE_MISMATCH"


def test_an_unknown_kind_is_refused() -> None:
    assert code_of(lambda: build(kind="dashboard")) == "TRACKING_LAYOUT_KIND"


# ----------------------------------------------------------- visibility


def test_visibility_is_three_independent_toggles_per_page_375() -> None:
    """Top, bottom and the left columns each answer separately (p.375)."""

    body = help_page(VISIBILITY_HELP_PAGE)
    for heading in (
        "Hide or show the bottom window in a tracking layout",
        "Hide or show the top window in a tracking layout",
        "Hide or show the left columns in a tracking layout",
        "Define columns for a tracking layout",
    ):
        assert heading in body, heading
    for control in ("Hide Bottom Window", "No Bottom Layout", "Hide Top Window", "Hide Left Columns"):
        assert control in body, control

    layout = build()
    assert layout.visibility() == {
        "top": True,
        "bottom": True,
        "left_columns": True,
        "bottom_left_columns": False,
    }
    assert len(layout.visible_columns("top")) == 3
    # Hiding the left columns keeps the columns; only their display changes.
    columns_before_hide = layout.top.columns
    layout_bottom_off = build(bottom={**gantt_profile()["bottom"], "visible": False})
    assert layout_bottom_off.visibility()["bottom"] is False
    assert columns_before_hide == layout.visible_columns("top")
    assert layout.visible_columns("bottom") == ()


def test_expand_and_collapse_are_the_two_states_page_374_describes() -> None:
    """p.374: Expand All, or collapse to "display only the highest level"."""

    body = help_page(LIFECYCLE_HELP_PAGE)
    assert "Expand all information in a tracking layout" in body
    assert "close all detailed levels of information to display only the highest level" in body
    assert build(visibility_expand="all").visibility_expand == "all"
    assert build(visibility_expand="highest").visibility_expand == "highest"
    assert code_of(lambda: build(visibility_expand="mid")) == "TRACKING_LAYOUT_EXPAND"


def test_a_hidden_top_window_keeps_its_columns_and_its_pane() -> None:
    """p.375 hides the top *window*; the layout keeps what it was showing."""

    payload = gantt_profile()
    payload["top"] = {**payload["top"], "visible": False}
    layout = layout_from_payload(payload, **IDENTITY, revision=0)
    assert layout.top.pane == "gantt" and layout.top.visible is False
    assert layout.visibility()["top"] is False
    assert len(layout.top.columns) == 3, "columns survive the hide, they are not deleted"


def test_a_bottom_window_can_be_no_bottom_layout() -> None:
    """"View, Show on Bottom, No Bottom Layout" (p.375) is a state, not a hide."""

    payload = gantt_profile()
    payload["bottom"] = {
        "pane": "hidden",
        "visible": True,
        "show_left_columns": False,
        "columns": [column("activity.id", 0)],
    }
    layout = layout_from_payload(payload, **IDENTITY, revision=0)
    assert layout.bottom.pane == "hidden" and layout.bottom.profile is None
    assert layout.bottom.visible is True, "No Bottom Layout is a pane choice, not the hide toggle"

    payload["bottom"]["pane"] = "profile"
    assert code_of(lambda: layout_from_payload(payload, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_PROFILE_REQUIRED"
    )


def test_a_gantt_top_window_without_bars_is_refused() -> None:
    """p.382: a Gantt Chart is columns *plus* bars; an empty bar list is not one."""

    payload = gantt_profile()
    payload["top"] = {**payload["top"], "bars": []}
    assert code_of(lambda: layout_from_payload(payload, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_GANTT_NEEDS_BARS"
    )


# ----------------------------------------------------------- columns


def test_columns_must_be_normalized_and_unique() -> None:
    duplicate = gantt_profile()
    duplicate["top"]["columns"] = [column("activity.id", 0), column("activity.id", 1)]
    assert code_of(lambda: layout_from_payload(duplicate, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_COLUMN_DUPLICATE"
    )

    unordered = gantt_profile()
    unordered["top"]["columns"] = [column("activity.id", 1), column("activity.name", 0)]
    assert code_of(lambda: layout_from_payload(unordered, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_COLUMNS_NOT_NORMALIZED"
    )

    bad_width = gantt_profile()
    bad_width["top"]["columns"] = [column("activity.id", 0, width=-1.0)]
    assert code_of(lambda: layout_from_payload(bad_width, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_COLUMN_PRESENTATION"
    )


def test_a_column_label_stays_optional() -> None:
    """The foundation's parser is reused, so a new column may arrive without one."""

    payload = gantt_profile()
    stripped = [{key: value for key, value in item.items() if key != "label"} for item in payload["top"]["columns"]]
    payload["top"]["columns"] = stripped
    layout = layout_from_payload(payload, **IDENTITY, revision=0)
    assert all(column_.label is None for column_ in layout.top.columns)


# --------------------------------------------------------------- filter


def test_the_filter_is_any_or_all_over_ordered_rows_per_page_377() -> None:
    """p.377 is a Parameter/Is/Value table whose rows can be reordered."""

    body = help_page(FILTER_HELP_PAGE)
    assert "Filter a tracking layout" in body
    assert "select Any of the Following or All of the Following" in body
    assert "In the Parameter column" in body
    assert "In the Is column" in body
    assert "In the Value column" in body
    assert "To change the order of the filter criteria" in body

    layout = build()
    assert layout.layout_filter.combinator == "all"
    assert layout.layout_filter.rows[0].as_dict() == {
        "field": "activity.status",
        "is": "is one of",
        "value": "Active",
    }

    bad_combinator = gantt_profile()
    bad_combinator["filter"] = {"combinator": "most", "rows": []}
    assert code_of(lambda: layout_from_payload(bad_combinator, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_FILTER_COMBINATOR"
    )

    bad_operator = gantt_profile()
    bad_operator["filter"] = {"combinator": "all", "rows": [{"field": "activity.name", "is": "sounds like", "value": "x"}]}
    assert code_of(lambda: layout_from_payload(bad_operator, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_FILTER_OPERATOR"
    )

    missing_value = gantt_profile()
    missing_value["filter"] = {"combinator": "all", "rows": [{"field": "activity.name", "is": "contains", "value": None}]}
    assert code_of(lambda: layout_from_payload(missing_value, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_FILTER_VALUE_REQUIRED"
    )

    unary_value = gantt_profile()
    unary_value["filter"] = {"combinator": "all", "rows": [{"field": "activity.name", "is": "is empty", "value": "x"}]}
    assert code_of(lambda: layout_from_payload(unary_value, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_FILTER_VALUE_FORBIDDEN"
    )


# -------------------------------------------------------------- profiles


def test_profile_settings_are_the_choices_the_help_lists() -> None:
    """p.382: cost or unit data, actual-to-date or past period, the resource
    classes, bars/curves by date or cumulatively, cumulative earned value."""

    body = help_page(PROFILE_HELP_PAGE)
    assert "Project Gantt/Profiles" in body
    for phrase in (
        "display cost or unit data",
        "actual to date or past period actual values",
        "labor, nonlabor, material",
        "by date or cumulatively",
        "earned value curves cumulatively",
    ):
        assert phrase in body, phrase

    options = profile_from_payload(gantt_profile()["bottom"]["profile"])
    assert options.basis == "cost" and options.actuals == "past-period-actuals"
    assert options.resource_classes == ("labor", "expense")
    assert [series.depiction for series in options.series] == ["cumulative", "date"]
    assert options.earned_value_cumulative is True
    assert options.histogram == "stacked"

    assert code_of(lambda: profile_from_payload({"basis": "hours"})) == "TRACKING_LAYOUT_PROFILE_BASIS"
    assert code_of(lambda: profile_from_payload({"resource_classes": ["labor", "labor"]})) == (
        "TRACKING_LAYOUT_PROFILE_CLASSES_DUPLICATE"
    )
    assert code_of(lambda: profile_from_payload({"resource_classes": ["contractor"]})) == (
        "TRACKING_LAYOUT_PROFILE_CLASS"
    )
    assert code_of(lambda: profile_from_payload({"series": [{"source": "budget"}]})) == (
        "TRACKING_LAYOUT_SERIES_SOURCE"
    )


def test_a_profile_pane_without_settings_is_refused() -> None:
    payload = gantt_profile()
    payload["bottom"] = {**payload["bottom"], "profile": None}
    assert code_of(lambda: layout_from_payload(payload, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_PROFILE_REQUIRED"
    )


def test_a_spreadsheet_bottom_pane_selects_time_distributed_fields() -> None:
    payload = gantt_profile()
    payload["bottom"] = {
        "pane": "spreadsheet",
        "visible": True,
        "show_left_columns": True,
        "columns": [column("activity.id", 0)],
        "timescale_fields": ["thissumremainedlabor", "thisperiodactualcost"],
    }
    layout = layout_from_payload(payload, **IDENTITY, revision=0)
    assert layout.bottom.pane == "spreadsheet"
    assert layout.bottom.profile is None
    assert layout.bottom.timescale_fields == ("thissumremainedlabor", "thisperiodactualcost")

    duplicate = payload["bottom"].copy()
    duplicate["timescale_fields"] = ["a", "a"]
    payload["bottom"] = duplicate
    assert code_of(lambda: layout_from_payload(payload, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_TIMEFIELD_DUPLICATE"
    )


# ------------------------------------------------- names, sharing, contract


@pytest.mark.parametrize(
    "name, expected",
    [
        ("  Padded name  ", "TRACKING_LAYOUT_NAME"),
        ("", "TRACKING_LAYOUT_NAME"),
        ("x" * 81, "TRACKING_LAYOUT_NAME"),
        ("line\nbreak", "TRACKING_LAYOUT_NAME"),
    ],
)
def test_a_layout_name_is_trimmed_bounded_and_plain(name: str, expected: str) -> None:
    assert code_of(lambda: build(name=name)) == expected


@pytest.mark.parametrize(
    "available_to, shared_user_id, expected",
    [
        ("another-user", None, "TRACKING_LAYOUT_SHARED_USER_REQUIRED"),
        ("another-user", "", "TRACKING_LAYOUT_SHARED_USER_REQUIRED"),
        ("all-users", "u-9", "TRACKING_LAYOUT_SHARED_USER_FORBIDDEN"),
        ("current-user", "u-9", "TRACKING_LAYOUT_SHARED_USER_FORBIDDEN"),
        ("team", None, "TRACKING_LAYOUT_AVAILABILITY"),
    ],
)
def test_sharing_follows_the_three_audiences_of_page_374(
    available_to: str, shared_user_id: str | None, expected: str
) -> None:
    """p.374: "available to All Users, the Current User, or Another User"."""

    body = help_page(LIFECYCLE_HELP_PAGE)
    assert "indicate whether the layout should be available to All Users, the Current User, or Another User" in body
    assert help_page(KIND_HELP_PAGE).count("available to all users (global) or only to a specific user") == 1
    assert code_of(lambda: build(available_to=available_to, shared_user_id=shared_user_id)) == expected


def test_an_unknown_request_field_is_refused_rather_than_ignored() -> None:
    """A layout is presentation; project data smuggled into it is a shape error."""

    payload = gantt_profile()
    payload["activity_ids"] = ["A-100", "A-110"]
    assert code_of(lambda: layout_from_payload(payload, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_UNKNOWN_FIELD"
    )

    wrong_version = gantt_profile(schema_version="p6-tracking-layout.v0")
    assert code_of(lambda: layout_from_payload(wrong_version, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_CONTRACT_VERSION_UNSUPPORTED"
    )

    assert code_of(lambda: layout_from_payload(["nope"], **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_SHAPE"
    )


def test_group_sort_and_timescale_use_the_documented_vocabularies() -> None:
    """p.377: "group and sort by project, EPS/ WBS, OBS, or WBS category"."""

    body = help_page(FILTER_HELP_PAGE)
    assert "Group and sort a tracking layout using standard settings" in body
    assert "group and sort by project, EPS/ WBS, OBS, or WBS category" in body
    assert GROUP_STANDARD == ("none", "project", "eps-wbs", "obs", "wbs-category")

    bad_group = gantt_profile()
    bad_group["group_sort"] = {"standard": "resource", "sort": "start", "direction": "asc"}
    assert code_of(lambda: layout_from_payload(bad_group, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_GROUP_STANDARD"
    )

    bad_timescale = gantt_profile()
    bad_timescale["timescale"] = {"major": "hour", "minor": "week", "date_format": "yyyy-MM-dd"}
    assert code_of(lambda: layout_from_payload(bad_timescale, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_TIMESCALE_MAJOR"
    )

    bad_format = gantt_profile()
    bad_format["timescale"] = {"major": "month", "minor": "week", "date_format": "MM-dd-yy"}
    assert code_of(lambda: layout_from_payload(bad_format, **IDENTITY, revision=0)) == (
        "TRACKING_LAYOUT_DATE_FORMAT"
    )


# --------------------------------------------------------- exchange (p.374)


def test_export_and_import_are_lossless_and_carry_no_project_data() -> None:
    """p.374 exports a layout file (.PLF) and imports one; nothing else travels."""

    original = build()
    document = to_exchange_document(original)
    assert document["format"] == TRACKING_LAYOUT_EXCHANGE_FORMAT
    assert document["name"] == original.name
    text = json.dumps(document, sort_keys=True)
    for forbidden in ("tenant_id", "project_id", "owner_user_id", "A-100", "activity_ids"):
        assert forbidden not in text, forbidden

    # The importer owns the identity: the same file lands as revision 0 elsewhere.
    imported = layout_from_exchange_document(
        json.loads(json.dumps(document)),
        tenant_id="t-2",
        project_id="p-9",
        owner_user_id="u-7",
        layout_id="tl-imported",
    )
    assert (imported.tenant_id, imported.project_id, imported.owner_user_id) == ("t-2", "p-9", "u-7")
    assert imported.revision == 0, "an import always starts its own history"

    # Losslessness is about content: back through the same identity, the
    # canonical form the register hashes for replay detection is unchanged.
    replayed = layout_from_exchange_document(
        json.loads(json.dumps(document)),
        tenant_id="t-1",
        project_id="p-1",
        owner_user_id="u-1",
        layout_id="tl-0001",
    )
    assert replayed.canonical() == original.canonical()
    assert [column.field_id for column in replayed.top.columns] == [
        column.field_id for column in original.top.columns
    ]
    assert replayed.bottom.profile.resource_classes == original.bottom.profile.resource_classes
    assert json.dumps(to_exchange_document(replayed), sort_keys=True) == json.dumps(document, sort_keys=True)


def test_an_import_refuses_a_foreign_or_inflated_document() -> None:
    document = to_exchange_document(build())
    assert code_of(
        lambda: layout_from_exchange_document(
            {**document, "format": "cubi-layout.v1"}, tenant_id="t-1", project_id="p-1", owner_user_id="u-1", layout_id="tl-x"
        )
    ) == "TRACKING_LAYOUT_EXCHANGE_FORMAT_UNSUPPORTED"
    assert code_of(
        lambda: layout_from_exchange_document(
            {**document, "activities": []}, tenant_id="t-1", project_id="p-1", owner_user_id="u-1", layout_id="tl-x"
        )
    ) == "TRACKING_LAYOUT_EXCHANGE_UNKNOWN_FIELD"
    assert code_of(
        lambda: layout_from_exchange_document(
            "not a document", tenant_id="t-1", project_id="p-1", owner_user_id="u-1", layout_id="tl-x"
        )
    ) == "TRACKING_LAYOUT_EXCHANGE_SHAPE"


def test_the_canonical_form_is_the_document_minus_revision() -> None:
    """A retry of the same content must hash the same; a different layout may not.

    The register detects an idempotent replay from this digest. Scope lives in the
    register's own key (tenant, project, owner) rather than in the document, which
    is what lets the same file be imported into another project unchanged; the one
    excluded field is the revision the register assigns.
    """

    first = build(revision=0)
    same_content_other_revision = build(revision=4)
    assert first.canonical() == same_content_other_revision.canonical()
    shared = build(revision=0, available_to="all-users")
    assert first.canonical() != shared.canonical()
    renamed = build(name="Renamed layout")
    assert first.canonical() != renamed.canonical()
    hidden_columns = gantt_profile()
    hidden_columns["top"]["columns"][1]["visible"] = False
    assert first.canonical() != layout_from_payload(hidden_columns, **IDENTITY, revision=0).canonical()
    other_project = layout_from_payload(
        gantt_profile(), tenant_id="t-1", project_id="p-2", owner_user_id="u-1", layout_id="tl-0001", revision=0
    )
    assert first.canonical() == other_project.canonical(), "scope is the register's key, not the document's"
    assert json.loads(first.canonical())["layout_id"] == "tl-0001"
    assert "revision" not in json.loads(first.canonical())


def test_the_stored_document_reads_back_through_the_same_model() -> None:
    """``as_document`` is the single serialized form; a round trip proves it."""

    layout = build(revision=3)
    document = layout.as_document()
    assert document["schema_version"] == TRACKING_LAYOUT_CONTRACT
    assert document["revision"] == 3
    rebuilt = layout_from_payload(document, **IDENTITY, revision=3)
    assert rebuilt.canonical() == layout.canonical()
    assert isinstance(rebuilt, TrackingLayout)
    assert rebuilt.as_entry()["layout_id"] == "tl-0001"
