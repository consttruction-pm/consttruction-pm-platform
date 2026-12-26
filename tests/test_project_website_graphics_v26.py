"""PUB-001b: Help's Graphics tab publishes the project's activity and tracking layouts.

Two printed pages carry the rule. Ch.10 "Publish Projects as Web Site", printed p. 3 of 5, step 5
(``pages.txt:22864``): "Click the Graphics tab and specify which activity or tracking layouts to include
as graphical reports in the Web site." Ch.14 "Project Web Site Publisher Options", printed p. 85 of 187
(``pages.txt:32411-32414``): "Include in project web site: Mark to include the activity and tracking
layouts on the project Web site."

The legs below hold the shape that authority implies: the assignment is resolved against the layouts the
publisher can actually see, each assigned layout becomes its own graphical report page, a site nobody
asked for graphics is byte-for-byte the site this register always published, and a request the dialog
could not have produced is refused rather than half-applied.
"""

from __future__ import annotations

import ast
import inspect
import sqlite3
from datetime import datetime, timezone
from typing import Any

import pytest

from construction_pm.deployment import migrations as migrations_module
from construction_pm.deployment.migrations import PRODUCTION_STEPS
from construction_pm.project_website import (
    GRAPHICS_FAMILIES,
    LAYOUT_SNAPSHOT_FIELDS,
    InMemoryProjectWebsiteRegister,
    P6_PROJECT_WEBSITE_CONTRACT,
    ProjectWebsiteError,
    ProjectWebsiteService,
    WebsiteLayout,
    WebsiteLayouts,
    default_scheme,
    normalize_layout_selection,
    render_project_website,
)
from construction_pm.project_website_persistence import SqliteProjectWebsiteRegister, _SITE_DDL
from tests.test_project_website import SNAPSHOT, Context, publish_payload
from tests.test_project_website_routes import (
    BASE,
    AdministrationApi,
    Gateway,
    RecordingAudit,
    call,
)
from construction_pm.http.project_website_routes import ProjectWebsiteHttpRoutes

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)

# Two families, as Help names them. The tracking layout deliberately carries a column outside
# LAYOUT_SNAPSHOT_FIELDS ("activity.total_float" is not on the published snapshot) so the page has to
# disclose it rather than invent a number.
LAYOUT_ACTIVITY = WebsiteLayout(
    "act:default",
    "Activity Table (default)",
    "activity",
    (("activity.id", "Activity ID"), ("activity.name", "Activity Name"), ("activity.planned_finish", "Finish")),
)
LAYOUT_TRACKING = WebsiteLayout(
    "trk:late",
    "Late Activities",
    "tracking",
    (("activity.name", "Activity Name"), ("activity.total_float", "Total Float"), ("activity.status", "Status")),
)


def layout_source(**overrides: Any):
    catalog = WebsiteLayouts(
        activity=tuple(overrides.get("activity", (LAYOUT_ACTIVITY,))),
        tracking=tuple(overrides.get("tracking", (LAYOUT_TRACKING,))),
    )
    seen: list[tuple[Any, Any]] = []

    def source(context: Any, auth_context: Any) -> WebsiteLayouts:
        seen.append((context, auth_context))
        return catalog

    source.seen = seen  # type: ignore[attr-defined]
    return source


def service(*, layouts: Any = None, register: Any = None) -> ProjectWebsiteService:
    return ProjectWebsiteService(
        register or InMemoryProjectWebsiteRegister(),
        lambda context, auth: SNAPSHOT,
        clock=lambda: NOW,
        layout_source=layouts if layouts is not None else layout_source(),
    )


# --------------------------------------------------------------------------- the normalizers


def test_the_layout_selection_is_ordered_text_and_the_empty_answer_is_nothing() -> None:
    assert normalize_layout_selection(None, field="activity_layouts") == ()
    assert normalize_layout_selection([], field="activity_layouts") == ()
    assert normalize_layout_selection(["b", "a", "b"], field="activity_layouts") == ("b", "a")
    for bad, field, code in (
        ({"a": 1}, "activity_layouts", "INVALID_WEBSITE_ACTIVITY_LAYOUTS"),
        ("not-a-list", "activity_layouts", "INVALID_WEBSITE_ACTIVITY_LAYOUTS"),
        ([12], "tracking_layouts", "INVALID_WEBSITE_TRACKING_LAYOUTS"),
        ([None], "tracking_layouts", "INVALID_WEBSITE_TRACKING_LAYOUTS"),
        (["   "], "tracking_layouts", "INVALID_WEBSITE_TRACKING_LAYOUTS"),
    ):
        with pytest.raises(ProjectWebsiteError) as exc:
            normalize_layout_selection(bad, field=field)
        assert exc.value.code == code
        assert exc.value.detail == {"field": field}


def test_the_tab_switch_only_answers_a_boolean() -> None:
    """The payload box is a checkbox, so 0/1 are refused exactly as the other flags refuse them.

    ``_bool`` is the shipped rule for ``auto_launch_preview`` and ``overwrite``
    (``project_website.py:178-183``); the Graphics tick follows it rather than inventing its own.
    """

    from construction_pm.project_website import graphics_enabled

    assert graphics_enabled(None) is False
    assert graphics_enabled(True) is True
    assert graphics_enabled(False) is False
    for bad in (0, 1, "yes", [True], {"on": True}):
        with pytest.raises(ProjectWebsiteError) as exc:
            graphics_enabled(bad)
        assert exc.value.code == "INVALID_WEBSITE_INCLUDE_GRAPHICS"


# --------------------------------------------------------------------------- the additive boundary


def test_an_unassigned_site_publishes_the_pages_this_register_always_published() -> None:
    """Scope discipline: the tab exists, so a site that does not use it must not change shape."""

    svc = service()
    plain = svc.publish(Context(), object(), publish_payload(), actor_id="u1")["website"]
    ticked_off = svc.publish(
        Context(),
        object(),
        publish_payload(directory="second", include_graphics=False, activity_layouts=[], tracking_layouts=[]),
        actor_id="u1",
    )["website"]
    assert plain["page_count"] == ticked_off["page_count"] == 8
    assert plain["include_graphics"] is False
    assert plain["activity_layouts"] == []
    assert plain["tracking_layouts"] == []
    a = svc.site("T1", "P1", plain["website_id"]).files
    b = svc.site("T1", "P1", ticked_off["website_id"]).files
    assert sorted(a) == sorted(b)
    assert not [name for name in a if name.startswith("graphics/")]
    assert "Graphics" not in a["index.html"]
    # Identical body, different directory: the graphics code path leaves no trace of itself.
    assert a["index.html"].replace("riverside-site", "second") == b["index.html"]


def test_the_assigned_layouts_publish_as_one_graphical_report_each() -> None:
    svc = service()
    website = svc.publish(
        Context(),
        object(),
        publish_payload(
            topics=["general", "dates"],
            include_graphics=True,
            activity_layouts=["act:default"],
            tracking_layouts=["trk:late"],
        ),
        actor_id="u1",
    )["website"]
    assert website["include_graphics"] is True
    assert website["activity_layouts"] == ["act:default"]
    assert website["page_count"] == 11  # the plain eight, plus the group index and two reports

    files = svc.site("T1", "P1", website["website_id"]).files
    assert "graphics/index.html" in files
    assert sorted(name for name in files if name.startswith("graphics/")) == [
        "graphics/1.html",
        "graphics/2.html",
        "graphics/index.html",
    ]
    index = files["index.html"]
    assert '<a href="graphics/index.html">Graphics</a>' in index
    group = files["graphics/index.html"]
    assert "Activity Table (default)" in group and "Late Activities" in group
    assert "layouts assigned to this web site as graphical reports (2)" in group.lower()

    report = files["graphics/1.html"]
    assert "<th>Activity ID</th>" in report and "<th>Activity Name</th>" in report
    assert "A100" in report and "Riverside Pump Station" not in report
    assert "2026-12-07" in report  # activity.planned_finish, read off the published snapshot
    assert "<script" not in report
    # The layout's own name came from the register, so it prints escaped like every other title.
    assert "&lt;b&gt;Pour&lt;/b&gt; deck" in report and "<b>Pour</b>" not in report

    # The read happened under the caller's own context, not a fabricated one.
    assert len(svc._layout_source.seen) == 1  # type: ignore[attr-defined]


def test_a_column_the_snapshot_does_not_carry_prints_empty_and_says_so() -> None:
    """Help publishes the layout's shape; the snapshot decides what can be filled.

    ``activity.total_float`` is a real registry column and is not on the published snapshot, so the cell
    stays empty and the page states how many columns were read. An invented figure would turn a schedule
    report into a cost/float report the operator never asked for (printed p. 71 keeps those privileges
    apart).
    """

    svc = service()
    website = svc.publish(
        Context(),
        object(),
        publish_payload(include_graphics=True, tracking_layouts=["trk:late"], activity_layouts=[]),
        actor_id="u1",
    )["website"]
    page = svc.site("T1", "P1", website["website_id"]).files["graphics/1.html"]
    assert "Total Float" in page
    assert "2 of 3 column(s) read from the published snapshot" in page
    assert "<td></td>" in page
    assert "0.0" not in page.split("Total Float")[1][:200]
    assert "In Progress" in page  # activity.status, the registry's canonical id, is answered


def test_a_deployment_that_offers_no_layouts_publishes_no_reports() -> None:
    svc = service(layouts=lambda context, auth: WebsiteLayouts())
    assert svc.graphics_options(Context(), object())["activity"] == []
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.publish(
            Context(), object(), publish_payload(include_graphics=True, activity_layouts=["act:default"]), actor_id="u1"
        )
    assert exc.value.code == "WEBSITE_LAYOUT_NOT_FOUND"
    # The tab alone, with nothing assigned, is a legal publish and stays the plain site.
    website = svc.publish(Context(), object(), publish_payload(include_graphics=True), actor_id="u1")["website"]
    assert website["page_count"] == 8
    assert svc.site("T1", "P1", website["website_id"]).files.get("graphics/index.html") is None


# --------------------------------------------------------------------------- the refusals


def test_a_layout_the_read_never_offered_refuses_the_publish_and_stores_nothing() -> None:
    register = InMemoryProjectWebsiteRegister()
    svc = service(register=register)
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.publish(
            Context(),
            object(),
            publish_payload(include_graphics=True, activity_layouts=["act:gone"]),
            actor_id="u1",
        )
    assert exc.value.code == "WEBSITE_LAYOUT_NOT_FOUND"
    assert exc.value.detail == {"family": "activity", "layout_id": "act:gone"}
    assert register.list_sites("T1", "P1") == ()
    # A family is a pool, not a global id space: the tracking id is not an activity layout.
    with pytest.raises(ProjectWebsiteError) as swapped:
        svc.publish(
            Context(),
            object(),
            publish_payload(include_graphics=True, activity_layouts=["trk:late"], tracking_layouts=["trk:late"]),
            actor_id="u1",
        )
    assert swapped.value.code == "WEBSITE_LAYOUT_NOT_FOUND"


def test_naming_layouts_while_the_tab_is_off_is_refused_on_a_new_site() -> None:
    """A create that asserts both things has no honest rendering, so nothing is stored.

    An update is different: un-marking the printed checkbox is one click that Help treats as dropping the
    layouts (p. 85), so it clears the assignment instead of refusing — leg below.
    """

    svc = service()
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.publish(
            Context(), object(), publish_payload(activity_layouts=["act:default"], tracking_layouts=["trk:late"]), actor_id="u1"
        )
    assert exc.value.code == "INVALID_WEBSITE_INCLUDE_GRAPHICS"
    assert exc.value.detail == {"reason": "layouts_without_include"}
    published = svc.publish(
        Context(),
        object(),
        publish_payload(include_graphics=True, activity_layouts=["act:default"], tracking_layouts=["trk:late"]),
        actor_id="u1",
    )["website"]
    assert svc.site("T1", "P1", published["website_id"]).revision == 1


# --------------------------------------------------------------------------- the reads


def test_the_graphics_read_answers_the_two_families_with_their_columns() -> None:
    svc = service()
    read = svc.graphics_options(Context(), object())
    assert read["families"] == list(GRAPHICS_FAMILIES) == ["activity", "tracking"]
    assert [entry["layout_id"] for entry in read["activity"]] == ["act:default"]
    assert read["tracking"][0]["name"] == "Late Activities"
    assert read["activity"][0]["columns"] == [
        {"field_id": "activity.id", "header": "Activity ID"},
        {"field_id": "activity.name", "header": "Activity Name"},
        {"field_id": "activity.planned_finish", "header": "Finish"},
    ]
    assert read["contract_version"] == svc.catalogue("T1")["contract_version"]
    assert svc.catalogue("T1")["graphics_families"] == ["activity", "tracking"]


def test_a_service_without_a_layout_source_offers_an_empty_group_not_a_failure() -> None:
    svc = ProjectWebsiteService(
        InMemoryProjectWebsiteRegister(), lambda context, auth: SNAPSHOT, clock=lambda: NOW
    )
    assert svc.assignable_layouts(Context(), object()) == WebsiteLayouts()
    assert svc.graphics_options(Context(), object())["tracking"] == []
    website = svc.publish(Context(), object(), publish_payload(), actor_id="u1")["website"]
    assert website["include_graphics"] is False


def routes_with_layouts(layouts: Any = None) -> tuple[ProjectWebsiteHttpRoutes, RecordingAudit]:
    audit = RecordingAudit()
    routes = ProjectWebsiteHttpRoutes(
        service=ProjectWebsiteService(
            InMemoryProjectWebsiteRegister(),
            lambda context, auth: SNAPSHOT,
            clock=lambda: NOW,
            layout_source=layouts if layouts is not None else layout_source(),
        ),
        sessions=Gateway(),
        administration_api=AdministrationApi(),
        audit_recorder=audit,
        clock=type("Clock", (), {"now": lambda self: NOW})(),
    )
    return routes, audit


def test_the_http_boundary_serves_the_graphics_read_and_the_assigned_publish() -> None:
    routes, audit = routes_with_layouts()
    status, _, read = call(routes, "GET", f"{BASE}/graphics")
    assert status == 200
    assert [entry["layout_id"] for entry in read["activity"]] == ["act:default"]
    assert read["tracking"][0]["columns"][1]["field_id"] == "activity.total_float"

    status, _, result = call(
        routes,
        "POST",
        BASE,
        body=publish_payload(include_graphics=True, activity_layouts=["act:default"], tracking_layouts=["trk:late"]),
    )
    assert status == 201
    website_id = result["website"]["website_id"]
    assert result["website"]["page_count"] == 11
    assert audit.actions()[-1] == "project_website.publish"

    status, _, page = call(routes, "GET", f"{BASE}/{website_id}/files/graphics/index.html")
    assert status == 200 and "Activity Table (default)" in page

    status, _, missing = call(routes, "GET", f"{BASE}/{website_id}/files/graphics/9.html")
    assert status == 404 and missing["code"] == "WEBSITE_FILE_NOT_FOUND"

    status, _, refused = call(
        routes,
        "POST",
        BASE,
        body=publish_payload(directory="elsewhere", include_graphics=True, activity_layouts=["act:gone"]),
    )
    assert status == 404 and refused["code"] == "WEBSITE_LAYOUT_NOT_FOUND"
    assert refused["details"] == {"family": "activity", "layout_id": "act:gone"}

    status, _, half = call(
        routes, "POST", BASE, body=publish_payload(directory="half", activity_layouts=["act:default"])
    )
    assert status == 400 and half["code"] == "INVALID_WEBSITE_INCLUDE_GRAPHICS"


# --------------------------------------------------------------------------- persistence


def test_the_sqlite_row_carries_the_assignment_and_survives_an_update_that_omits_it() -> None:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    register = SqliteProjectWebsiteRegister(connection)  # the constructor owns the DDL
    svc = service(register=register)
    published = svc.publish(
        Context(),
        object(),
        publish_payload(include_graphics=True, activity_layouts=["act:default"], tracking_layouts=["trk:late"]),
        actor_id="u1",
    )["website"]

    reopened = SqliteProjectWebsiteRegister(connection).get_site("T1", "P1", published["website_id"])
    assert reopened is not None
    assert reopened.include_graphics is True
    assert reopened.activity_layouts == ("act:default",)
    assert reopened.tracking_layouts == ("trk:late",)

    # A Settings-tab rename says nothing about graphics; the assignment and its reports stay.
    renamed = svc.update(
        Context(),
        object(),
        published["website_id"],
        {"revision": published["revision"], "name": "Renamed"},
        actor_id="u1",
    )["website"]
    assert renamed["revision"] == 2
    assert renamed["include_graphics"] is True
    assert renamed["activity_layouts"] == ["act:default"]
    assert renamed["page_count"] == 11

    # Turning the tab off drops the assignment in the same write instead of refusing a combination the
    # operator can produce with one click.
    off = svc.update(
        Context(),
        object(),
        published["website_id"],
        {"revision": renamed["revision"], "include_graphics": False},
        actor_id="u1",
    )["website"]
    assert off["include_graphics"] is False
    assert off["activity_layouts"] == [] and off["tracking_layouts"] == []
    assert off["page_count"] == 8
    stored = SqliteProjectWebsiteRegister(connection).get_site("T1", "P1", published["website_id"])
    assert stored is not None and stored.include_graphics is False


def test_a_pre_graphics_row_reads_as_an_unassigned_site() -> None:
    """Step 39's precedent: a row written before the columns exist has never been assigned graphics.

    The table below is the shipped DDL with the three step-71 lines removed, so it is exactly the shape a
    deployment recorded through step 70 has — including every column the publisher's own select names.
    """

    legacy_ddl = _SITE_DDL
    for line in (
        "    include_graphics INTEGER NOT NULL DEFAULT 0,\n",
        "    activity_layouts_json TEXT NOT NULL DEFAULT '[]',\n",
        "    tracking_layouts_json TEXT NOT NULL DEFAULT '[]',\n",
    ):
        assert line in legacy_ddl, line
        legacy_ddl = legacy_ddl.replace(line, "", 1)
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(legacy_ddl)
    connection.execute(
        "INSERT INTO p6_project_website (tenant_id, project_id, website_id, directory, name, scheme_id,"
        " scheme_name, published_at, contract_version) VALUES (?,?,?,?,?,?,?,?,?)",
        ("T1", "P1", "ws-old", "old", "Old", "default", "Default", "2026-12-19T09:00:00+00:00", P6_PROJECT_WEBSITE_CONTRACT),
    )
    connection.commit()
    # Migration steps belong to the Postgres boot; a legacy SQLite database reaches the same shape through
    # the register's own additive ALTERs, which is what a deployment that recorded step 70 looks like after
    # the storage layer opens it.
    for column, default in (
        ("include_graphics", "INTEGER NOT NULL DEFAULT 0"),
        ("activity_layouts_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("tracking_layouts_json", "TEXT NOT NULL DEFAULT '[]'"),
    ):
        connection.execute(f"ALTER TABLE p6_project_website ADD COLUMN {column} {default}")
    connection.commit()
    legacy = SqliteProjectWebsiteRegister(connection).get_site("T1", "P1", "ws-old")
    assert legacy is not None
    assert legacy.include_graphics is False
    assert legacy.activity_layouts == () and legacy.tracking_layouts == ()


def test_step_71_is_additive_idempotent_and_holds_the_tail_slot() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == "project-website-graphics-columns"]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 71
    assert step.revision == 1
    assert step.run is migrations_module._initialize_website_graphics_columns
    assert PRODUCTION_STEPS[-1].version == 72
    assert [entry.version for entry in PRODUCTION_STEPS] == list(range(1, len(PRODUCTION_STEPS) + 1))

    source = inspect.getsource(migrations_module._initialize_website_graphics_columns)
    # CI's live Postgres legs are the reason this is pinned. A statement that raises inside the migration
    # transaction aborts every statement after it, so the step may not learn a column exists by catching an
    # error; it reads the catalog and skips the statement instead.
    assert "information_schema.columns" in source
    tree = ast.parse(source[source.index("def ") :])
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.Try)], (
        "step 71 recovers from a statement that raised, which on Postgres aborts the caller's transaction"
    )

    class Cursor:
        def __init__(self, rows: list[tuple[str]]) -> None:
            self.rows = rows

        def fetchall(self) -> list[tuple[str]]:
            return self.rows

    class Connection:
        """Postgres semantics: an ALTER on a column that exists aborts the caller's transaction."""

        def __init__(self, present: tuple[str, ...]) -> None:
            self.present = present
            self.issued: list[str] = []
            self.aborted = False

        def execute(self, sql: str, params: Any = ()) -> Cursor:
            if self.aborted:
                raise RuntimeError("current transaction is aborted, commands ignored until end of transaction block")
            if sql.lstrip().upper().startswith("SELECT"):
                return Cursor([(name,) for name in self.present])
            self.issued.append(sql)
            target = next(
                column
                for column in ("include_graphics", "activity_layouts_json", "tracking_layouts_json")
                if column in sql
            )
            if target in self.present:
                self.aborted = True
                raise RuntimeError('column "%s" of relation "p6_project_website" already exists' % target)
            return Cursor([])

    # A deployed database builds p6_project_website from the shipped DDL, which already carries the columns.
    fresh = Connection(("include_graphics", "activity_layouts_json", "tracking_layouts_json"))
    migrations_module._initialize_website_graphics_columns(fresh)  # type: ignore[arg-type]
    assert fresh.issued == [], fresh.issued
    assert not fresh.aborted

    legacy = Connection(())
    migrations_module._initialize_website_graphics_columns(legacy)  # type: ignore[arg-type]
    assert len(legacy.issued) == 3, legacy.issued
    assert all(statement.lstrip().upper().startswith("ALTER TABLE") for statement in legacy.issued)
    assert all("ADD COLUMN " in statement for statement in legacy.issued)
    assert not [statement for statement in legacy.issued if "IF NOT EXISTS" in statement.upper()]
    assert {
        column
        for statement in legacy.issued
        for column in ("include_graphics", "activity_layouts_json", "tracking_layouts_json")
        if column in statement
    } == {"include_graphics", "activity_layouts_json", "tracking_layouts_json"}
    assert not [statement for statement in legacy.issued if "DROP" in statement.upper() or "UPDATE " in statement.upper()]

    # A database that is half-migrated reaches the same end state without touching the column it already has.
    half = Connection(("include_graphics",))
    migrations_module._initialize_website_graphics_columns(half)  # type: ignore[arg-type]
    assert len(half.issued) == 2, half.issued
    assert not any("include_graphics" in statement for statement in half.issued)
    assert not half.aborted

    # The SQLite path needs no step at all — the register builds its own table from the same DDL, which is
    # why a fresh preview can store an assignment the moment it boots.
    assert all(
        line in _SITE_DDL
        for line in (
            "    include_graphics INTEGER NOT NULL DEFAULT 0,",
            "    activity_layouts_json TEXT NOT NULL DEFAULT '[]',",
            "    tracking_layouts_json TEXT NOT NULL DEFAULT '[]',",
        )
    )
    real = sqlite3.connect(":memory:")
    real.row_factory = sqlite3.Row
    store = SqliteProjectWebsiteRegister(real)
    columns = {row[1] for row in real.execute("PRAGMA table_info(p6_project_website)")}
    assert {"include_graphics", "activity_layouts_json", "tracking_layouts_json"} <= columns
    assert store.list_sites("T1", "P1") == ()


def test_the_rendered_reports_only_reach_a_site_that_asked_for_them() -> None:
    scheme = default_scheme("T1", now="2026-12-20T09:00:00+00:00")
    plain = render_project_website(SNAPSHOT, name="N", description="", scheme=scheme, topics=("general",), published_at="2026-12-20T09:00:00+00:00", published_by="u1")
    with_graphics = render_project_website(
        SNAPSHOT,
        name="N",
        description="",
        scheme=scheme,
        topics=("general",),
        published_at="2026-12-20T09:00:00+00:00",
        published_by="u1",
        layouts=(LAYOUT_ACTIVITY,),
    )
    assert set(with_graphics) - set(plain) == {"graphics/1.html", "graphics/index.html"}
    assert set(plain) <= set(with_graphics)
    assert with_graphics["activities.html"] == plain["activities.html"]
    assert with_graphics["index.html"] != plain["index.html"]  # the group is reachable from the home page


def test_the_snapshot_map_answers_the_canonical_ids_a_stored_layout_carries() -> None:
    """The map is keyed on registry ids, and the registry offers a canonical id plus its long alias."""

    assert LAYOUT_SNAPSHOT_FIELDS["activity.primary_resource"] == "primary_resource_id"
    for field_id, attribute in (("activity.id", "activity_id"), ("activity.name", "name"), ("activity.status", "status"), ("activity.type", "activity_type")):
        assert LAYOUT_SNAPSHOT_FIELDS[field_id] == attribute
    assert "activity.total_float" not in LAYOUT_SNAPSHOT_FIELDS
