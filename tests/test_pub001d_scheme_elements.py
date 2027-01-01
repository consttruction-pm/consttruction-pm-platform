"""PUB-001d: the Web Site Display Properties dialog edits one element at a time and the site serves it.

Help ch. 10 "Customize a Project Website" ends with the gesture that makes the dialog worth having: "Click
Save As to save the modified scheme. Use the existing scheme name to replace the old scheme with the modified
one" (printed p.4 of 5, ``pages.txt:22906-22908``). Ch. 14 prints what a scheme holds per element - Item, then
Color, Location, Font, Size, Color, B, I (Splash tab, printed p.167 of 187, ``pages.txt:36582-36589``; the
same eight lines on the Main Form tab, printed p.97 of 187, ``pages.txt:33041-33049``) - and that the dialog
"contains two tabs" (printed p.186 of 187, ``pages.txt:37557-37559``). It never prints the element inventory,
so this file pins the inventory to what ``render_project_website`` paints rather than to a list someone
invented: an item nobody can see in a published page is a dead control.

The one place this pack deliberately does not follow Help is the Location line. Help's field sets "the
location of a graphical element to add to the splash page" (``pages.txt:36584``); this site has no element the
operator adds, so the two offsets move the element the layout already placed. That divergence is asserted
below rather than only documented, so the day the product grows an added graphic the test says so.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

import pytest

from construction_pm.deployment import migrations as migrations_module
from construction_pm.deployment.migrations import PRODUCTION_STEPS
from construction_pm.http.project_website_routes import _message_key, _status_for
from construction_pm.project_website import (
    ELEMENT_FIELDS,
    ELEMENT_SELECTORS,
    ELEMENT_TABS,
    InMemoryProjectWebsiteRegister,
    MAX_ELEMENT_SIZE,
    MAX_ELEMENT_X,
    MAX_ELEMENT_Y,
    MIN_ELEMENT_OFFSET,
    MIN_ELEMENT_SIZE,
    ProjectWebsiteError,
    ProjectWebsiteService,
    SchemeElementStyle,
    WEBSITE_SCHEME_ELEMENTS,
    WEBSITE_SCHEME_TABS,
    WebsiteActivity,
    WebsiteDocument,
    WebsiteIssue,
    WebsiteResource,
    WebsiteRole,
    WebsiteScheme,
    WebsiteSnapshot,
    WebsiteWbs,
    normalize_scheme_elements,
    render_project_website,
)
from construction_pm.project_website_persistence import SqliteProjectWebsiteRegister

NOW = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)
NEW_STEP = "project-website-scheme-elements"


class Context:
    tenant_id = "T1"
    project_id = "P1"
    revision = 4


SNAPSHOT = WebsiteSnapshot(
    project_id="P1",
    project_name="Riverside Pump Station",
    wbs=(WebsiteWbs("W1", "1", "Civil", None, 1, "active"),),
    activities=(
        WebsiteActivity(
            activity_id="A100",
            name="Pour deck",
            wbs_id="W1",
            status="In Progress",
            start="2026-12-01",
            finish="2026-12-07",
        ),
    ),
    resources=(WebsiteResource("R1", "Concrete Crew", "Labor"),),
    roles=(WebsiteRole("RO1", "Mason"),),
    documents=(WebsiteDocument("D1", "Method statement"),),
    issues=(WebsiteIssue("I1", "Late delivery"),),
)


def service() -> ProjectWebsiteService:
    return ProjectWebsiteService(
        InMemoryProjectWebsiteRegister(),
        lambda context, auth: SNAPSHOT,
        clock=lambda: NOW,
    )


def publish_payload(**overrides: Any) -> dict[str, Any]:
    # A site with no description paints no description paragraph at all (``project_website.py:967``), so the
    # payload carries one: the coverage leg below has to be able to find the element it claims exists.
    payload: dict[str, Any] = {"name": "Riverside Web Site", "description": "Plan of record", "directory": "rps"}
    payload.update(overrides)
    return payload


def scheme(**overrides: Any) -> WebsiteScheme:
    values: dict[str, Any] = {
        "tenant_id": "T1",
        "scheme_id": "ocean",
        "name": "Ocean",
        "splash_text": "Plan splash",
        "accent_color": "#004466",
        "background_color": "#ffffff",
        "font_family": "sans",
    }
    values.update(overrides)
    return WebsiteScheme(**values)


def published_files(**elements: Any) -> dict[str, str]:
    svc = service()
    svc.save_scheme("T1", {"name": "Ocean", "elements": elements})
    result = svc.publish(Context(), object(), publish_payload(scheme_id="ocean"), actor_id="u1")
    return svc.site("T1", "P1", result["website"]["website_id"]).files


def rule(html: str, element: str) -> str:
    marker = f"/* scheme-element {element} */ "
    start = html.index(marker) + len(marker)
    return html[start : html.index("}", start) + 1]


# --------------------------------------------------------------------------- the inventory


def test_the_dialog_offers_two_tabs_and_only_the_elements_the_renderer_paints() -> None:
    catalogue = service().catalogue("T1")
    assert [(entry["value"], entry["label"]) for entry in catalogue["scheme_tabs"]] == list(WEBSITE_SCHEME_TABS)
    assert [(entry["value"], entry["tab"], entry["label"]) for entry in catalogue["scheme_elements"]] == list(
        WEBSITE_SCHEME_ELEMENTS
    )
    assert [entry["value"] for entry in catalogue["scheme_elements"] if entry["tab"] == "splash"] == [
        "site-name",
        "splash-text",
        "description",
    ]
    assert [entry["value"] for entry in catalogue["scheme_elements"] if entry["tab"] == "main"] == [
        "navigation",
        "page-heading",
        "table-heading",
        "body-text",
    ]
    assert all(entry["fields"] == list(ELEMENT_FIELDS) for entry in catalogue["scheme_elements"])
    assert catalogue["element_limits"] == {
        "size_min": MIN_ELEMENT_SIZE,
        "size_max": MAX_ELEMENT_SIZE,
        "x_min": MIN_ELEMENT_OFFSET,
        "x_max": MAX_ELEMENT_X,
        "y_min": MIN_ELEMENT_OFFSET,
        "y_max": MAX_ELEMENT_Y,
    }


def test_every_element_selector_matches_a_node_the_published_site_serves() -> None:
    # Help's Item field is only honest if the item exists on a page. The inventory was derived from the
    # renderer, so the derivation itself is the claim under test: walk every selector back to markup.
    files = published_files()
    html = "\n".join(files.values())
    for element, selectors in ELEMENT_SELECTORS.items():
        assert selectors, element
        for selector in selectors:
            for segment in selector.split():
                tag, _, classes = segment.partition(".")
                if tag:
                    assert f"<{tag}" in html, (element, selector, tag)
                for css_class in classes.split("."):
                    assert re.search(rf'class="[^"]*\b{re.escape(css_class)}\b', html), (element, selector, css_class)


def test_the_page_shell_carries_the_base_stylesheet_before_any_element_rule() -> None:
    html = published_files()["index.html"]
    # Equal specificity means source order decides, so an element rule that arrived before the stylesheet it
    # customizes would be overridden by it and the dialog would appear to do nothing.
    assert ".wbs-list li{margin:4px 0}" in html
    assert html.index(".wbs-list li{margin:4px 0}") < html.index("</style>")


# --------------------------------------------------------------------------- rendering


def test_an_untouched_scheme_and_an_all_empty_one_render_the_same_bytes() -> None:
    plain = render_project_website(
        SNAPSHOT,
        name="Site",
        description="",
        scheme=scheme(),
        topics=("general", "codes", "resources"),
        published_at="2026-12-27T09:00:00+00:00",
        published_by="u1",
    )
    touched = render_project_website(
        SNAPSHOT,
        name="Site",
        description="",
        scheme=scheme(elements={name: SchemeElementStyle() for name, _, _ in WEBSITE_SCHEME_ELEMENTS}),
        topics=("general", "codes", "resources"),
        published_at="2026-12-27T09:00:00+00:00",
        published_by="u1",
    )
    assert plain == touched
    assert not any("scheme-element" in page for page in plain.values())


def test_a_colour_and_a_size_the_dialog_picked_reach_the_served_page_named() -> None:
    files = published_files(**{"page-heading": {"format_color": "#FFCC00", "size": 30, "bold": True}})
    assert rule(files["index.html"], "page-heading") == "main h2{color:#ffcc00;font-size:30px;font-weight:700}"
    assert files["activities.html"].count("/* scheme-element page-heading */") == 1


def test_the_two_colour_lines_mean_background_then_text_in_helps_printed_order() -> None:
    files = published_files(**{"site-name": {"color": "#123456", "format_color": "#ffffff"}})
    assert rule(files["index.html"], "site-name") == "header.splash h1{background:#123456;color:#ffffff}"


def test_navigation_styles_the_pane_and_its_links_because_the_links_carry_their_own_colour() -> None:
    # The base sheet colours ``nav.panes a`` directly; a rule for the pane alone would paint nothing an
    # operator could see change, which is why this element is the one with two selectors.
    files = published_files(**{"navigation": {"format_color": "#aa0000", "bold": True}})
    assert rule(files["index.html"], "navigation") == "nav.panes, nav.panes a{color:#aa0000;font-weight:700}"


def test_the_table_and_body_elements_reach_a_page_that_actually_holds_a_table() -> None:
    files = published_files(
        **{"table-heading": {"format_color": "#00ff00"}, "body-text": {"color": "#eeeeee", "italic": True}}
    )
    assert rule(files["activities.html"], "table-heading") == "main th{color:#00ff00}"
    assert rule(files["activities.html"], "body-text") == "main td{background:#eeeeee;font-style:italic}"
    assert rule(files["roles.html"], "body-text") == "main td{background:#eeeeee;font-style:italic}"


def test_the_rules_follow_the_registry_whatever_order_the_request_used() -> None:
    forwards = published_files(
        **{"site-name": {"size": 20}, "page-heading": {"size": 30}, "body-text": {"size": 12}}
    )["index.html"]
    backwards = published_files(
        **{"body-text": {"size": 12}, "page-heading": {"size": 30}, "site-name": {"size": 20}}
    )["index.html"]
    assert forwards == backwards
    ids = re.findall(r"/\* scheme-element ([a-z-]+) \*/", forwards)
    assert ids == ["site-name", "page-heading", "body-text"]


def test_a_location_offsets_the_painted_element_which_is_where_this_pack_diverges() -> None:
    files = published_files(**{"splash-text": {"x": 12, "y": -4}})
    declarations = rule(files["index.html"], "splash-text")
    assert "position:relative;left:12px;top:-4px" in declarations
    # Help's Location line moves a graphic the operator adds. This site adds none, so the offsets translate
    # the element the layout placed. Absolute positioning would take it out of the flow instead.
    assert "position:absolute" not in declarations
    assert rule(published_files(**{"splash-text": {"x": 7}})["index.html"], "splash-text") == (
        "header.splash p.splash-text{position:relative;left:7px;top:0px}"
    )


def test_the_two_flags_never_unbold_what_the_scheme_already_bolded() -> None:
    # Untouched is not "off": a False here means the operator never opened the checkbox, and Help's B/I are
    # toggles over the scheme's own weight, not a second stylesheet that could reset it.
    assert SchemeElementStyle(bold=False, italic=False).css() == ""
    assert SchemeElementStyle(bold=True).css() == "font-weight:700"
    assert SchemeElementStyle(bold=True, italic=True).css() == "font-weight:700;font-style:italic"


# --------------------------------------------------------------------------- refusals


def test_an_item_the_dialog_cannot_name_is_refused_rather_than_dropped() -> None:
    with pytest.raises(ProjectWebsiteError) as exc:
        normalize_scheme_elements({"logo": {"color": "#000000"}})
    assert exc.value.code == "INVALID_WEBSITE_SCHEME_ELEMENT"
    assert exc.value.detail == {"element": "logo"}
    with pytest.raises(ProjectWebsiteError) as blank:
        normalize_scheme_elements({"  ": {}})
    assert blank.value.code == "INVALID_WEBSITE_SCHEME_ELEMENT"


def test_a_field_the_dialog_never_printed_is_refused_by_name() -> None:
    with pytest.raises(ProjectWebsiteError) as exc:
        normalize_scheme_elements({"page-heading": {"weight": 900, "underline": False}})
    assert exc.value.code == "INVALID_WEBSITE_ELEMENT_FIELD"
    assert exc.value.detail == {"element": "page-heading", "fields": ["underline", "weight"]}


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ([], "INVALID_WEBSITE_SCHEME_ELEMENTS"),
        ("blue", "INVALID_WEBSITE_SCHEME_ELEMENTS"),
        ({"page-heading": "blue"}, "INVALID_WEBSITE_SCHEME_ELEMENTS"),
        ({"page-heading": {"bold": "yes"}}, "INVALID_WEBSITE_ELEMENT_FLAG"),
        ({"page-heading": {"italic": 1}}, "INVALID_WEBSITE_ELEMENT_FLAG"),
        ({"page-heading": {"size": MIN_ELEMENT_SIZE - 1}}, "INVALID_WEBSITE_SIZE"),
        ({"page-heading": {"size": MAX_ELEMENT_SIZE + 1}}, "INVALID_WEBSITE_SIZE"),
        ({"page-heading": {"size": "12"}}, "INVALID_WEBSITE_SIZE"),
        ({"page-heading": {"size": True}}, "INVALID_WEBSITE_SIZE"),
        ({"page-heading": {"x": MIN_ELEMENT_OFFSET - 1}}, "INVALID_WEBSITE_LOCATION"),
        ({"page-heading": {"x": MAX_ELEMENT_X + 1}}, "INVALID_WEBSITE_LOCATION"),
        ({"page-heading": {"y": MAX_ELEMENT_Y + 1}}, "INVALID_WEBSITE_LOCATION"),
        ({"page-heading": {"y": 1.5}}, "INVALID_WEBSITE_LOCATION"),
        ({"page-heading": {"color": "blue"}}, "INVALID_WEBSITE_COLOR"),
        ({"page-heading": {"format_color": "#12345"}}, "INVALID_WEBSITE_COLOR"),
        ({"page-heading": {"font": "Comic Sans"}}, "INVALID_WEBSITE_FONT"),
    ],
)
def test_each_field_refuses_what_helps_own_words_rule_out(value: Any, code: str) -> None:
    with pytest.raises(ProjectWebsiteError) as exc:
        normalize_scheme_elements(value)
    assert exc.value.code == code


@pytest.mark.parametrize(
    "value",
    [None, {}, {"page-heading": None}, {"page-heading": {}}, {"body-text": {"size": ""}}],
)
def test_what_the_operator_never_touched_is_not_a_refusal_and_paints_nothing(value: Any) -> None:
    styles = normalize_scheme_elements(value)
    assert all(style.is_empty() for style in styles.values())
    files = published_files(**{name: {} for name in styles})
    assert not any("scheme-element" in page for page in files.values())


def test_a_refusal_names_the_element_and_the_field_it_came_from() -> None:
    with pytest.raises(ProjectWebsiteError) as size:
        normalize_scheme_elements({"body-text": {"size": 200}})
    assert size.value.detail == {"element": "body-text", "field": "size", "min": MIN_ELEMENT_SIZE,
                                 "max": MAX_ELEMENT_SIZE}
    with pytest.raises(ProjectWebsiteError) as color:
        normalize_scheme_elements({"site-name": {"color": "navy"}})
    assert color.value.detail == {"field": "elements.site-name.color"}


def test_blank_fields_mean_untouched_rather_than_white() -> None:
    styles = normalize_scheme_elements({"description": {"color": "   ", "font": "", "x": "", "y": None}})
    assert styles["description"].is_empty() is True
    assert styles["description"].as_dict() == {name: None for name in ELEMENT_FIELDS}
    assert not any("scheme-element" in page for page in published_files(description={"color": "  "}).values())


def test_the_map_is_keyed_by_element_id_and_ordered_by_the_registry() -> None:
    styles = normalize_scheme_elements({"body-text": {"size": 11}, "site-name": {"size": 22}})
    assert list(styles) == ["site-name", "body-text"]
    assert styles["body-text"].as_dict()["size"] == 11
    assert ELEMENT_TABS["body-text"] == "main"


# --------------------------------------------------------------------------- the service and the store


def test_save_scheme_reports_the_elements_it_stored_on_both_paths() -> None:
    svc = service()
    created = svc.save_scheme("T1", {"name": "Ocean", "elements": {"page-heading": {"size": 30}}})
    assert created["created"] is True
    assert created["scheme"]["elements"] == {"page-heading": dict({**{name: None for name in ELEMENT_FIELDS}, "size": 30})}
    replaced = svc.save_scheme("T1", {"name": "Ocean", "elements": {"site-name": {"bold": True}}})
    assert replaced["created"] is False
    assert replaced["scheme"]["revision"] == 2
    assert list(replaced["scheme"]["elements"]) == ["site-name"]


def test_the_store_keeps_the_element_map_and_a_pre_step_row_reads_as_none() -> None:
    connection = sqlite3.connect(":memory:")
    register = SqliteProjectWebsiteRegister(connection)
    register.save_scheme(scheme(elements=normalize_scheme_elements({"page-heading": {"size": 30, "x": 4}})))
    loaded = register.get_scheme("T1", "ocean")
    assert loaded is not None
    assert loaded.elements["page-heading"].as_dict()["size"] == 30
    assert loaded.elements["page-heading"].as_dict()["x"] == 4
    assert isinstance(loaded.elements["page-heading"], SchemeElementStyle)
    # A row written before step 74 - the ALTER's own default, or one whose JSON has gone unreadable - is a
    # scheme with no styles, not a licence to invent them. The column is NOT NULL, so "" is what a value
    # cleared by hand looks like; NULL is not reachable.
    for stored in ("{}", "", "not json", "[]"):
        connection.execute("UPDATE p6_project_website_scheme SET elements_json = ? WHERE scheme_id = 'ocean'", (stored,))
        again = register.get_scheme("T1", "ocean")
        assert again is not None and dict(again.elements) == {}


def test_two_requests_that_mean_the_same_store_the_same_bytes() -> None:
    connection = sqlite3.connect(":memory:")
    register = SqliteProjectWebsiteRegister(connection)
    register.save_scheme(
        scheme(elements=normalize_scheme_elements({"page-heading": {"size": 30}, "site-name": {"bold": True}}))
    )
    register.save_scheme(
        scheme(elements=normalize_scheme_elements({"site-name": {"bold": True}, "page-heading": {"size": 30}}))
    )
    rows = [
        row[0]
        for row in connection.execute("SELECT elements_json FROM p6_project_website_scheme").fetchall()
    ]
    assert len(rows) == 1
    assert json.loads(rows[0]) == {
        "page-heading": {**{name: None for name in ELEMENT_FIELDS}, "size": 30},
        "site-name": {**{name: None for name in ELEMENT_FIELDS}, "bold": True},
    }
    assert sorted(json.loads(rows[0])) == list(json.loads(rows[0]))


# --------------------------------------------------------------------------- migration step 74


class _Recorder:
    """Fake driver connection: answers the column probe with a fixed inventory and records the SQL."""

    def __init__(self, columns: tuple[str, ...]) -> None:
        self.columns = columns
        self.statements: list[str] = []

    def execute(self, sql: str, params: Any = ()) -> Any:
        self.statements.append(sql)
        rows = [(name,) for name in self.columns]
        return type("Result", (), {"fetchall": lambda inner: rows})()


def test_step_74_is_the_new_tail_and_adds_only_one_column() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == NEW_STEP]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 74
    assert step.revision == 1
    # A landed step keeps its number, so this pack owns the slot it arrived in and
    # the rule that the registry only grows at the tail. Step 75 grew after it, and
    # the four AI steps (76 usage ledger, 77 pricing, 78 settlement, 79 sharing) behind
    # that — which is why this leg claims the slot rather than the distance to the tail.
    assert PRODUCTION_STEPS[73] is step
    assert PRODUCTION_STEPS[-1].version >= step.version
    assert step.run is migrations_module._initialize_website_scheme_elements

    missing = _Recorder(("tenant_id", "scheme_id", "name", "revision"))
    migrations_module._initialize_website_scheme_elements(missing)  # type: ignore[arg-type]
    alter = [sql for sql in missing.statements if sql.startswith("ALTER")]
    assert alter == ["ALTER TABLE p6_project_website_scheme ADD COLUMN elements_json TEXT NOT NULL DEFAULT '{}'"]
    assert not [sql for sql in missing.statements if "DROP" in sql.upper() or "UPDATE" in sql.upper()]
    assert not [sql for sql in missing.statements if "pg_advisory" in sql or "LOCK" in sql.upper()]

    present = _Recorder(("tenant_id", "elements_json"))
    migrations_module._initialize_website_scheme_elements(present)  # type: ignore[arg-type]
    assert [sql for sql in present.statements if sql.startswith("ALTER")] == []
    assert len(present.statements) == 1


def test_the_shared_scheme_ddl_already_carries_the_column_the_step_adds() -> None:
    # A fresh deployment never runs the ALTER; a deployed one never rebuilds the DDL. Both must land on the
    # same shape or the fingerprint step reports drift on every boot after this pack.
    from construction_pm.project_website_persistence import _SCHEME_DDL, SCHEME_COLUMNS

    assert "elements_json TEXT NOT NULL DEFAULT '{}'" in _SCHEME_DDL
    assert SCHEME_COLUMNS[-1] == "elements_json" or "elements_json" in SCHEME_COLUMNS


# --------------------------------------------------------------------------- the route answers


def test_the_new_refusals_answer_as_bad_requests_with_their_own_message_key() -> None:
    assert {
        code: (_status_for(code), _message_key(code))
        for code in (
            "INVALID_WEBSITE_SCHEME_ELEMENTS",
            "INVALID_WEBSITE_SCHEME_ELEMENT",
            "INVALID_WEBSITE_ELEMENT_FIELD",
            "INVALID_WEBSITE_ELEMENT_FLAG",
            "INVALID_WEBSITE_LOCATION",
            "INVALID_WEBSITE_SIZE",
        )
    } == {
        "INVALID_WEBSITE_SCHEME_ELEMENTS": (400, "error.project_website.scheme_elements"),
        "INVALID_WEBSITE_SCHEME_ELEMENT": (400, "error.project_website.scheme_element"),
        "INVALID_WEBSITE_ELEMENT_FIELD": (400, "error.project_website.element_field"),
        "INVALID_WEBSITE_ELEMENT_FLAG": (400, "error.project_website.element_flag"),
        "INVALID_WEBSITE_LOCATION": (400, "error.project_website.location"),
        "INVALID_WEBSITE_SIZE": (400, "error.project_website.size"),
    }
