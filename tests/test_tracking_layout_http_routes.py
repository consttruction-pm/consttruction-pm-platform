"""The tracking-layout register over real HTTP (TRK-002), inside the Preview.

Companion to ``tests/test_tracking_layout_routes.py``, which proves the transport
decisions against stubs. Everything here travels through the same composition the
deployed Preview runs (:func:`open_preview_runtime`): a cookie, a JSON body, a
status line, and the SQLite file the app itself opened. So a green run means a
layout saved through the window's routes really is in the register, that the
platform owner is not restricted by a gate this line added, and that no schedule
data moved while it happened.

Help basis: G57535-02 Ch.8 — p.373 (open, four kinds, sharing), p.374 (Save/Save
As, Export .PLF, Import, Delete, Expand/Collapse), p.375 (hide top/bottom/left
columns, No Bottom Layout), p.382 (Project Gantt/Profiles). Permission basis:
G57530-01 p.63 "Edit Global Tracking Layouts", committed inside G57535-02 at
p.483; the refusal below re-derives that page from the corpus.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser
from construction_pm.security_privileges import GLOBAL_SCOPE
from construction_pm.security_profiles import Actor, SecurityProfileService, SecurityProfileStore, TargetUser
from construction_pm.tracking_layout import TRACKING_LAYOUT_CONTRACT

PROJECT = "preview-rps-01"
OTHER_PROJECT = "preview-nse-02"
P6 = f"/api/projects/{PROJECT}/p6"
TL = f"{P6}/tracking-layouts"
TL_OTHER = f"/api/projects/{OTHER_PROJECT}/p6/tracking-layouts"
ADMIN = f"/api/projects/{PROJECT}/administration"
BOX = "global.edit_global_tracking_layouts"
PASSWORD = "Trk-2026-Route!"

OWNER = DemoUser(
    "preview-admin", "Owner", "مالک", "owner",
    frozenset({"global_admin", "project_admin"}),
)

HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)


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


def table_layout(name: str = "Suite layout", **overrides) -> dict:
    body = {
        "schema_version": TRACKING_LAYOUT_CONTRACT,
        "kind": "project-table",
        "name": name,
        "available_to": "current-user",
        "revision": 0,
        "top": {
            "pane": "table",
            "visible": True,
            "show_left_columns": True,
            "columns": [column("activity.id", 0), column("activity.name", 1, width=160.0)],
        },
        "bottom": {"pane": "hidden", "visible": False, "show_left_columns": False, "columns": []},
        "filter": {"combinator": "any", "rows": [{"field": "activity.status", "is": "is one of", "value": "Active"}]},
        "timescale": {"major": "week", "minor": "day", "date_format": "yyyy-MM-dd"},
    }
    body.update(overrides)
    return body


def gantt_profile_layout(name: str = "Suite Gantt/Profile") -> dict:
    """What p.382 describes, sent as one document."""

    return {
        "schema_version": TRACKING_LAYOUT_CONTRACT,
        "kind": "project-gantt-profile",
        "name": name,
        "available_to": "current-user",
        "revision": 0,
        "top": {
            "pane": "gantt",
            "visible": True,
            "show_left_columns": True,
            "columns": [column("activity.id", 0), column("activity.total_float", 1, alignment="end")],
            "bars": [
                {"bar_id": "b-current", "name": "Current", "timescale": "current"},
                {"bar_id": "b-target", "name": "Target", "timescale": "target", "visible": False},
            ],
        },
        "bottom": {
            "pane": "profile",
            "visible": True,
            "show_left_columns": False,
            "profile": {
                "basis": "cost",
                "actuals": "past-period-actuals",
                "resource_classes": ["labor", "material", "expense"],
                "series": [
                    {"source": "baseline", "depiction": "cumulative"},
                    {"source": "actual", "depiction": "date"},
                    {"source": "remaining", "depiction": "cumulative", "visible": False},
                ],
                "earned_value_cumulative": True,
                "histogram": "stacked",
            },
        },
        "group_sort": {"standard": "eps-wbs", "sort": "start", "direction": "desc"},
        "timescale": {"major": "month", "minor": "week", "date_format": "MM/dd/yyyy"},
    }


# ---------------------------------------------------------------- the runtime


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    runtime = open_preview_runtime(
        tmp_path_factory.mktemp("tracking-layout-http") / "preview.sqlite3", reset=True
    )
    try:
        yield runtime
    finally:
        runtime.connection.close()


@pytest.fixture()
def owner(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _request(runtime, method, path, *, body=None, cookie=None, raw_body: bytes | None = None):
    """One real WSGI round trip: environ in, status line and bytes out."""

    raw = raw_body if raw_body is not None else (b"" if body is None else json.dumps(body).encode())
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "HTTP_HOST": "preview",
        "wsgi.url_scheme": "http",
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        if "status" not in captured:
            captured["status"] = status

    chunks = b"".join(runtime.app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _create(runtime, cookie: str, payload: dict) -> dict:
    status, body = _request(runtime, "POST", TL, body=payload, cookie=cookie)
    assert status == 201, body[:600]
    return _json(body)


def _listed(runtime, cookie: str) -> list[dict]:
    status, body = _request(runtime, "GET", TL, cookie=cookie)
    assert status == 200, body[:400]
    payload = _json(body)
    assert payload["kind"] == "tracking_layout_list"
    return payload["layouts"]


def _rows(runtime, table: str) -> int:
    return int(runtime.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def _activity_state(runtime, cookie: str) -> dict:
    """The schedule data a layout must never touch, as the window reads it."""

    status, body = _request(runtime, "GET", f"{P6}/activities", cookie=cookie)
    assert status == 200, body[:400]
    items = _json(body)["activities"]
    return {
        item["activity"]["activity_id"]: str(item["activity"]["duration_value"]) for item in items
    }


def _revision(runtime, cookie: str) -> int:
    status, body = _request(runtime, "GET", f"{P6}/activities", cookie=cookie)
    assert status == 200, body[:400]
    return int(_json(body)["activities"][0]["scope"]["project_revision"])


def _audit(runtime, cookie: str, action: str) -> list[dict]:
    status, body = _request(runtime, "GET", f"/api/projects/{PROJECT}/audit", cookie=cookie)
    assert status == 200, body[:400]
    return [event for event in _json(body)["events"] if event["action"] == action]


def _member_session(runtime, user_id: str, roles: frozenset[str]) -> str:
    # Project membership has no Administration route in CUBI yet, so the member row
    # is written through the preview store; every claim below travels over HTTP.
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    return runtime.sessions.create(
        DemoUser(user_id, "TRK User", "کاربر ردیابی", "planner", roles)
    ).session_id


def _create_account(runtime, owner: str, login_name: str) -> str:
    """Admin > Users > Add (G57530-01 p. 76). Returns the directory user_id."""

    status, body = _request(
        runtime,
        "POST",
        f"{ADMIN}/users",
        body={
            "login_name": login_name,
            "personal_name": f"TRK {login_name}",
            "password": PASSWORD,
            "modules": ["engineering"],
        },
        cookie=owner,
    )
    assert status == 200, body[:400]
    created = _json(body)["user"]
    assert created["global_profile_id"] == "sp-global-read-only", created
    return str(created["user_id"])


def _grant_box(runtime, user_id: str, roles: frozenset[str], *, name: str) -> str:
    """Tick "Edit Global Tracking Layouts" on a global profile and assign it.

    Admin > Users assigns an existing profile through the project-scope route; the
    global assignment is written through the same service the Security Profiles
    window uses (``tests/test_security_profiles_http.py`` does the same), because no
    CUBI route posts a global assignment yet. The read-back below is HTTP either
    way, which is what the claim is about.
    """

    service = SecurityProfileService(SecurityProfileStore(runtime.connection, dialect="sqlite"))
    actor = Actor(OWNER.user_id, PREVIEW_TENANT_ID, frozenset({"global_admin"}))
    target = TargetUser(user_id, PREVIEW_TENANT_ID, roles)
    profile_id = service.create_profile(
        actor, scope=GLOBAL_SCOPE, name=name, privileges=[BOX]
    )["profile"]["profile_id"]
    service.assign_global_profile(actor, target, profile_id)
    service.store.commit()
    return profile_id


def _restore_default_profile(runtime, user_id: str, roles: frozenset[str]) -> None:
    service = SecurityProfileService(SecurityProfileStore(runtime.connection, dialect="sqlite"))
    actor = Actor(OWNER.user_id, PREVIEW_TENANT_ID, frozenset({"global_admin"}))
    service.assign_global_profile(actor, TargetUser(user_id, PREVIEW_TENANT_ID, roles), "sp-global-read-only")
    service.store.commit()


def _delete_profile(runtime, owner: str, profile_id: str) -> None:
    status, body = _request(
        runtime, "DELETE", f"{ADMIN}/security-profiles/{profile_id}?scope=global", cookie=owner
    )
    assert status == 200, body[:400]


def _delete_account(runtime, owner: str, user_id: str) -> None:
    status, body = _request(runtime, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner)
    assert status == 200, body[:400]


# --------------------------------------------------------------------- the cycle


def test_the_catalogue_offers_the_four_kinds_of_page_373(runtime, owner) -> None:
    status, body = _request(runtime, "GET", f"{TL}/catalogue", cookie=owner)
    assert status == 200, body[:400]
    payload = _json(body)
    assert payload["kind"] == "tracking_layout_catalogue"
    assert payload["contract_version"] == TRACKING_LAYOUT_CONTRACT
    assert [item["kind"] for item in payload["kinds"]] == [
        "project-table",
        "project-bar-chart",
        "project-gantt-profile",
        "resource-analysis",
    ]
    assert payload["kinds"][2]["top_pane"] == "gantt"
    assert payload["kinds"][0]["bottom_panes"] == ["profile", "spreadsheet", "hidden"]
    assert payload["availability"] == ["current-user", "all-users", "another-user"]

    # The help text still names each of them, and the citation page still prints.
    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")
    body_text = " ".join(pages[373 - 1].split())
    for label in ("Project Table", "Project Bar Chart", "Project Gantt/Profile", "Resource Analysis"):
        assert label in body_text, label
    assert "Page 2 of 31" in body_text


def test_the_owner_runs_save_open_share_export_import_delete_over_http(runtime, owner) -> None:
    """The full p.373-374 cycle, with nothing but the routes answering."""

    before = _activity_state(runtime, owner)
    revision_before = _revision(runtime, owner)
    layouts_before = _rows(runtime, "tracking_layouts")
    operations_before = _rows(runtime, "p6_activity_operation")

    created = _create(runtime, owner, table_layout("Cycle layout"))
    layout = created["layout"]
    layout_id = layout["layout_id"]
    assert created["kind"] == "tracking_layout_document"
    assert layout_id.startswith("tl-") and layout["revision"] == 0
    assert "owner" not in layout, "the document is content; the register holds the owner"
    assert created["visibility"] == {
        "top": True,
        "bottom": False,
        "left_columns": True,
        "bottom_left_columns": False,
    }

    entries = _listed(runtime, owner)
    entry = next((item for item in entries if item["layout_id"] == layout_id), None)
    assert entry is not None, [item["layout_id"] for item in entries]
    assert entry["name"] == "Cycle layout" and entry["revision"] == 0
    # Ownership lives in the register row, which is what the Open dialog lists (p.373).
    assert entry["owner"] == OWNER.user_id, entry

    # Open it back.
    status, body = _request(runtime, "GET", f"{TL}/{layout_id}", cookie=owner)
    assert status == 200, body[:400]
    assert _json(body)["layout"]["top"]["columns"][1]["width"] == 160.0

    # Save the next revision: hide the left columns (p.375).
    saved = {**_json(body)["layout"], "revision": 1}
    saved["top"]["show_left_columns"] = False
    status, body = _request(runtime, "PUT", f"{TL}/{layout_id}", body=saved, cookie=owner)
    assert status == 200, body[:600]
    bumped = _json(body)
    assert bumped["layout"]["revision"] == 1
    assert bumped["visibility"]["left_columns"] is False
    assert bumped["layout"]["top"]["columns"], "hiding the columns does not delete them"

    # Resending the saved document is a replay of the head, not a second revision:
    # the register must not grow when the window double-clicks Save.
    status, body = _request(runtime, "PUT", f"{TL}/{layout_id}", body=saved, cookie=owner)
    assert status == 200, body[:400]
    assert _json(body)["layout"]["revision"] == 1

    # A stale tab is refused: it writes *different* content against an old head.
    stale = {**saved, "revision": 0, "notes": "this tab never saw revision 1"}
    status, body = _request(runtime, "PUT", f"{TL}/{layout_id}", body=stale, cookie=owner)
    assert status == 409, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_REVISION_CONFLICT"
    assert _json(body)["message_key"] == "error.tracking_layout.revision_conflict"
    assert _json(body)["details"]["detail"] == "head=1 submitted=0", _json(body)["details"]

    status, body = _request(runtime, "GET", f"{TL}/{layout_id}/revisions", cookie=owner)
    assert status == 200, body[:400]
    assert [item["revision"] for item in _json(body)["revisions"]] == [1, 0]

    # Save As (p.373) with a different audience, then share the copy.
    status, body = _request(
        runtime, "POST", f"{TL}/{layout_id}/copy", body={"name": "Cycle copy", "available_to": "all-users"}, cookie=owner
    )
    assert status == 201, body[:600]
    copy = _json(body)["layout"]
    assert copy["layout_id"] != layout_id and copy["revision"] == 0
    assert copy["available_to"] == "all-users"

    status, body = _request(
        runtime,
        "POST",
        f"{TL}/{copy['layout_id']}/share",
        body={"available_to": "another-user", "shared_user_id": "someone-else", "revision": 0},
        cookie=owner,
    )
    assert status == 200, body[:600]
    shared = _json(body)["layout"]
    assert shared["revision"] == 1 and shared["shared_user_id"] == "someone-else"

    # Export (p.374): a layout file, with no tenant, project or activity data in it.
    status, body = _request(runtime, "GET", f"{TL}/{layout_id}/export", cookie=owner)
    assert status == 200, body[:400]
    document = _json(body)
    assert document["format"] == "cubi-tracking-layout.v1"
    exported_text = json.dumps(document, sort_keys=True)
    for forbidden in ("tenant_id", "project_id", "owner_user_id", PREVIEW_TENANT_ID, PROJECT):
        assert forbidden not in exported_text, forbidden

    # Import it back under its own name: the owner already has that name.
    status, body = _request(runtime, "POST", f"{TL}/import", body=document, cookie=owner)
    assert status == 409, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_NAME_TAKEN"

    renamed = dict(document, name="Cycle imported")
    status, body = _request(runtime, "POST", f"{TL}/import", body=renamed, cookie=owner)
    assert status == 201, body[:600]
    imported = _json(body)["layout"]
    assert imported["revision"] == 0 and imported["name"] == "Cycle imported"
    assert imported["top"]["show_left_columns"] is False, "the imported file keeps the saved visibility"

    # Delete: the revision the window was looking at is required, then honored.
    status, body = _request(runtime, "DELETE", f"{TL}/{layout_id}", cookie=owner)
    assert status == 400, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_REVISION_REQUIRED"
    status, body = _request(runtime, "DELETE", f"{TL}/{layout_id}", body={"revision": 99}, cookie=owner)
    assert status == 409, body[:400]
    status, body = _request(runtime, "DELETE", f"{TL}/{layout_id}?revision=1", cookie=owner)
    assert status == 200, body[:400]
    assert _json(body)["kind"] == "tracking_layout_deleted"
    status, body = _request(runtime, "GET", f"{TL}/{layout_id}", cookie=owner)
    assert status == 404, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_NOT_FOUND"
    # The register keeps what the layout contained; only the entry is gone.
    assert _rows(runtime, "tracking_layout_revisions") >= 2

    events = {event["action"] for event in _audit(runtime, owner, "tracking_layout.saved")}
    assert events, "saving a layout is auditable"
    saved_events = _audit(runtime, owner, "tracking_layout.saved")
    assert any(event["entity_id"] == layout_id for event in saved_events), saved_events[:3]
    for action in ("tracking_layout.copied", "tracking_layout.shared", "tracking_layout.imported", "tracking_layout.deleted"):
        assert _audit(runtime, owner, action), action

    # Nothing in this cycle moved the schedule.
    assert _activity_state(runtime, owner) == before
    assert _revision(runtime, owner) == revision_before
    # Nothing but the register was written: the activity master is untouched, and
    # the cycle's own layout rows are there.
    assert _rows(runtime, "activity_master")
    assert _rows(runtime, "p6_activity_operation") == operations_before
    assert _rows(runtime, "tracking_layouts") > layouts_before
    assert _rows(runtime, "tracking_layout_revisions") >= 2


def test_a_gantt_profile_layout_round_trips_every_setting(runtime, owner) -> None:
    """The Bottom Layout profile of p.382 is stored, not flattened away."""

    posted = gantt_profile_layout("Gantt suite")
    created = _create(runtime, owner, posted)
    stored = created["layout"]
    assert stored["kind"] == "project-gantt-profile"
    assert [bar["timescale"] for bar in stored["top"]["bars"]] == ["current", "target"]
    assert stored["top"]["bars"][1]["visible"] is False
    profile = stored["bottom"]["profile"]
    assert profile["basis"] == "cost" and profile["actuals"] == "past-period-actuals"
    assert profile["resource_classes"] == ["labor", "material", "expense"]
    assert [series["depiction"] for series in profile["series"]] == ["cumulative", "date", "cumulative"]
    assert profile["earned_value_cumulative"] is True and profile["histogram"] == "stacked"
    assert stored["group_sort"] == {"standard": "eps-wbs", "sort": "start", "direction": "desc"}
    assert stored["timescale"]["date_format"] == "MM/dd/yyyy"
    assert created["visibility"] == {
        "top": True,
        "bottom": True,
        "left_columns": True,
        "bottom_left_columns": False,
    }

    # And an invalid document is refused with the model's own code, over HTTP.
    broken = gantt_profile_layout("Broken suite")
    broken["bottom"]["profile"]["basis"] = "hours"
    status, body = _request(runtime, "POST", TL, body=broken, cookie=owner)
    assert status == 400, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_PROFILE_BASIS"
    assert _json(body)["contract_version"] == TRACKING_LAYOUT_CONTRACT

    bad_filter = gantt_profile_layout("Bad filter")
    bad_filter["filter"] = {
        "combinator": "any",
        "rows": [{"field": "activity.name", "is": "sounds like", "value": "x"}],
    }
    status, body = _request(runtime, "POST", TL, body=bad_filter, cookie=owner)
    assert status == 400, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_FILTER_OPERATOR"

    smuggled = gantt_profile_layout("Smuggled")
    smuggled["activity_ids"] = ["A-100"]
    status, body = _request(runtime, "POST", TL, body=smuggled, cookie=owner)
    assert status == 400, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_UNKNOWN_FIELD"


def test_layouts_are_scoped_to_the_project_that_saved_them(runtime, owner) -> None:
    created = _create(runtime, owner, table_layout("Scoped layout"))
    layout_id = created["layout"]["layout_id"]

    status, body = _request(runtime, "GET", TL_OTHER, cookie=owner)
    assert status == 200, body[:400]
    assert layout_id not in [item["layout_id"] for item in _json(body)["layouts"]]
    status, body = _request(runtime, "GET", f"{TL_OTHER}/{layout_id}", cookie=owner)
    assert status == 404, body[:400]
    assert _json(body)["code"] == "TRACKING_LAYOUT_NOT_FOUND"


# ------------------------------------------------------------------ refusals


def test_a_viewer_opens_the_window_but_cannot_save(runtime, owner) -> None:
    """``preview-viewer`` has never been assigned a profile, so the coarse role answers."""

    _create(runtime, owner, table_layout("Visible to all", available_to="all-users"))
    viewer = runtime.sessions.create(
        DemoUser("preview-viewer", "Viewer", "بازبین", "viewer", frozenset({"viewer"}))
    ).session_id
    status, body = _request(runtime, "GET", TL, cookie=viewer)
    assert status == 200, body[:400]
    payload = _json(body)
    assert payload["kind"] == "tracking_layout_list"
    assert any(item["name"] == "Visible to all" for item in payload["layouts"]), payload

    status, body = _request(runtime, "POST", TL, body=table_layout("Viewer layout"), cookie=viewer)
    assert status == 403, body[:400]
    payload = _json(body)
    assert payload["code"] == "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED", payload
    assert payload["message_key"] == "error.tracking_layout.write"
    assert payload["contract_version"] == TRACKING_LAYOUT_CONTRACT
    assert "Viewer layout" not in [item["name"] for item in _listed(runtime, owner)]

    denied = _audit(runtime, owner, "tracking_layout.denied")
    assert any(event["entity_id"] == "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED" for event in denied), denied[:3]


def test_an_account_without_membership_never_reaches_the_register(runtime, owner) -> None:
    outsider = runtime.sessions.create(
        DemoUser(
            "preview-newcomer", "New account (no projects)", "حساب تازه", "newcomer",
            frozenset({"project_admin"}),
        )
    ).session_id
    for method, path, body in (
        ("GET", TL, None),
        ("POST", TL, table_layout("Outsider layout")),
        ("DELETE", f"{TL}/tl-whatever", {"revision": 0}),
    ):
        status, raw = _request(runtime, method, path, body=body, cookie=outsider)
        assert status == 403, (method, raw[:400])
        assert _json(raw)["code"] == "AUTHORIZATION_DENIED", (method, raw[:400])

    # An anonymous caller is not even told the namespace exists.
    status, body = _request(runtime, "GET", TL)
    assert status == 401, body[:400]
    assert _json(body)["code"] == "SESSION_REQUIRED"


def test_the_edit_global_tracking_layouts_box_is_what_opens_the_writes(runtime, owner) -> None:
    """G57530-01 p.63, committed at p.483: the box decides create/modify/remove.

    A fresh account holds the default global profile, which does not tick it, so the
    write is refused with the matrix's own code and the box named — including the
    v26 page, which :func:`_box_citation` reads out of the corpus instead of
    trusting. Reads were never this box's to refuse.
    """

    user_id = _create_account(runtime, owner, "trk.layout.editor")
    roles = frozenset({"planner"})
    client = _member_session(runtime, user_id, roles)
    shared = _create(runtime, owner, table_layout("Box test shared", available_to="all-users"))[
        "layout"
    ]

    status, body = _request(runtime, "POST", TL, body=table_layout("Boxed layout"), cookie=client)
    assert status == 403, body[:600]
    payload = _json(body)
    assert payload["code"] == "PRIVILEGE_DENIED", payload
    assert payload["message_key"] == "error.privilege.denied"
    details = payload["details"]
    assert details["privilege"] == BOX, details
    assert details["privilege_label"] == "Edit Global Tracking Layouts", details
    assert details["scope"] == "global", details
    assert details["reason"] == "profile-denied", details
    assert details["help_document"] == "G57530-01" and details["help_page"] == 63, details
    assert details["v26_help_document"] == "G57535-02" and details["v26_page"] == _box_citation(), details

    status, body = _request(runtime, "GET", TL, cookie=client)
    assert status == 200, body[:400]

    denied = _audit(runtime, owner, "privilege.denied")
    event = next((item for item in denied if item["entity_id"] == BOX), None)
    assert event is not None, [item["entity_id"] for item in denied][:5]
    assert str(event["actor_user_id"]) == user_id, event

    profile_id = _grant_box(runtime, user_id, roles, name="Layout Editor")
    status, body = _request(runtime, "POST", TL, body=table_layout("Boxed layout"), cookie=client)
    assert status == 201, body[:600]
    created = _json(body)["layout"]
    entries = _listed(runtime, client)
    # The register lists the layout for the account that saved it (p.373)...
    assert [item["owner"] for item in entries if item["layout_id"] == created["layout_id"]] == [
        user_id
    ], entries
    # ...and everything else it can see is a layout offered to all users (p.374).
    foreign = [item for item in entries if item["owner"] != user_id]
    assert shared["layout_id"] in [item["layout_id"] for item in foreign], foreign
    assert all(item["available_to"] == "all-users" for item in foreign), foreign

    # The same account may now save its own layout forward and delete it again.
    saved = {**created, "revision": 1, "notes": "edited by the box holder"}
    status, body = _request(runtime, "PUT", f"{TL}/{created['layout_id']}", body=saved, cookie=client)
    assert status == 200, body[:400]
    status, body = _request(
        runtime, "DELETE", f"{TL}/{created['layout_id']}", body={"revision": 1}, cookie=client
    )
    assert status == 200, body[:400]

    # Untick the box: the same live session is refused again, per request.
    _restore_default_profile(runtime, user_id, roles)
    status, body = _request(runtime, "POST", TL, body=table_layout("After untick"), cookie=client)
    assert status == 403, body[:400]
    assert _json(body)["code"] == "PRIVILEGE_DENIED"

    _delete_profile(runtime, owner, profile_id)
    _delete_account(runtime, owner, user_id)


def _box_citation() -> int:
    """The pages.txt index whose body carries the "Edit Global Tracking Layouts" box."""

    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")
    for index, page in enumerate(pages, start=1):
        if "Edit Global Tracking Layouts option" in page:
            return index
    pytest.fail("the committed help text no longer carries the box this gate cites")


# ------------------------------------------------------ nothing else is shadowed


def test_mounting_the_family_leaves_the_other_routes_alone(runtime, owner) -> None:
    """The regression the owner asked for: no existing route changes answer."""

    expectations = (
        (f"{P6}/activities", "p6-activity-master-api.v1"),
        (f"{P6}/global-changes", "p6-global-change-api.v1"),
        (f"{P6}/wbs", "p6-wbs-master-api.v1"),
    )
    for path, contract in expectations:
        status, body = _request(runtime, "GET", path, cookie=owner)
        assert status == 200, (path, body[:300])
        assert _json(body)["contract_version"] == contract, (path, body[:200])

    # A sibling namespace is not claimed by the family, so lifecycle answers it.
    status, body = _request(runtime, "GET", f"{P6}/tracking-layouts-extra", cookie=owner)
    assert status != 200 or b"tracking_layout" not in body, body[:200]

    # The project shell the window is mounted in still answers the same way.
    status, body = _request(runtime, "GET", f"/api/projects/{PROJECT}", cookie=owner)
    assert status == 200, body[:300]
    assert _json(body)["project"]["project_id"] == PROJECT, body[:200]
    status, body = _request(runtime, "GET", "/api/session", cookie=owner)
    assert status == 200, body[:300]
    status, body = _request(runtime, "GET", "/api/projects", cookie=owner)
    assert status == 200, body[:300]
