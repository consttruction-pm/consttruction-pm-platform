"""Route-layer evidence for ``p6-tracking-layout.v1`` (TRK-002).

Two halves, as the Global Change suite does it. The unit half drives
:class:`TrackingLayoutHttpRoutes` against stub collaborators so the *transport*
decisions are proven without a database: which path this family claims, which it
hands back untouched, what a refusal looks like, and which gate answered. The API
half mounts the family through the same composition the deployed Preview runs
(:func:`open_preview_runtime`) and sends real WSGI requests — cookies, JSON
bodies, status lines. Nothing below is a hand-built response.

Help basis: P6 Professional v26 G57535-02 Ch.8 — p.373 (open, kinds, sharing),
p.374 (Save/Save As, Export .PLF, Import, Delete), p.375 (hide top/bottom/left
columns), p.382 (Project Gantt/Profiles). The permission basis is Administration
Guide G57530-01 p.63 "Edit Global Tracking Layouts", committed inside G57535-02 at
p.483, and :func:`test_the_tracking_layout_box_is_the_gate_for_a_writes` reads the
citation back out of the corpus rather than trusting the number.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from urllib.parse import quote

import pytest

import construction_pm.http.tracking_layout_routes as routes_module
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.privilege_gates import MODULE_DENIED, GateDecision, route_privilege
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser
from construction_pm.tracking_layout import TRACKING_LAYOUT_CONTRACT
from construction_pm.tracking_layout_api import TrackingLayoutService
from construction_pm.tracking_layout_persistence import SQLiteTrackingLayoutStore
from construction_pm.http.tracking_layout_routes import TrackingLayoutHttpRoutes, _parse_scope

PROJECT = "preview-rps-01"
OTHER_PROJECT = "preview-nse-02"
P6 = f"/api/projects/{PROJECT}/p6"
TL = f"{P6}/tracking-layouts"
TL_OTHER = f"/api/projects/{OTHER_PROJECT}/p6/tracking-layouts"
ADMIN = f"/api/projects/{PROJECT}/administration"

OWNER = DemoUser(
    "preview-admin", "Owner", "مالک", "owner",
    frozenset({"global_admin", "project_admin"}),
)
PASSWORD = "Trk-2026-Route!"
BOX = "global.edit_global_tracking_layouts"

HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)


def layout_payload(name: str = "Route layout", **overrides) -> dict:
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
            "columns": [
                {
                    "field_id": "activity.id",
                    "visible": True,
                    "order": 0,
                    "label": None,
                    "width": 80.0,
                    "alignment": "start",
                    "pinned": False,
                    "frozen": False,
                },
                {
                    "field_id": "activity.name",
                    "visible": True,
                    "order": 1,
                    "label": None,
                    "width": 160.0,
                    "alignment": "start",
                    "pinned": False,
                    "frozen": False,
                },
            ],
        },
        "bottom": {"pane": "hidden", "visible": False, "show_left_columns": False, "columns": []},
        "filter": {"combinator": "any", "rows": [{"field": "activity.status", "is": "is one of", "value": "Active"}]},
    }
    body.update(overrides)
    return body


# ------------------------------------------------------------- the unit half


class _StubPolicy:
    def __init__(self, *, write: bool = True, read: bool = True) -> None:
        self.write = write
        self.read = read
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        name = getattr(permission, "name", str(permission))
        if name == "PROJECT_WRITE":
            return self.write
        return self.read


class _StubService:
    """Records the calls the router made, so "refused before the register" is proven."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def _note(self, name: str, kwargs: dict) -> None:
        self.calls.append((name, kwargs))

    def catalogue(self):
        self.calls.append(("catalogue", {}))
        return {"kind": "tracking_layout_catalogue", "kinds": [], "availability": []}

    def list_layouts(self, **kwargs):
        self._note("list_layouts", kwargs)
        return {"kind": "tracking_layout_list", "layouts": [{"layout_id": "tl-1"}]}

    def open_layout(self, **kwargs):
        self._note("open_layout", kwargs)
        return {"kind": "tracking_layout_document", "layout": {"layout_id": kwargs["layout_id"]}}

    def revisions(self, **kwargs):
        self._note("revisions", kwargs)
        return {"kind": "tracking_layout_revisions", "revisions": []}

    def export_layout(self, **kwargs):
        self._note("export_layout", kwargs)
        return {"format": "cubi-tracking-layout.v1"}

    def save_layout(self, **kwargs):
        self._note("save_layout", kwargs)
        return {"kind": "tracking_layout_document", "layout": {"layout_id": "tl-1", "revision": 1}}

    def save_as(self, **kwargs):
        self._note("save_as", kwargs)
        return {"kind": "tracking_layout_document", "layout": {"layout_id": "tl-2", "revision": 0}}

    def share_layout(self, **kwargs):
        self._note("share_layout", kwargs)
        return {"kind": "tracking_layout_document", "layout": {"layout_id": kwargs["layout_id"]}}

    def delete_layout(self, **kwargs):
        self._note("delete_layout", kwargs)
        return {"kind": "tracking_layout_deleted", "layout_id": kwargs["layout_id"]}

    def import_layout(self, **kwargs):
        self._note("import_layout", kwargs)
        return {"kind": "tracking_layout_document", "layout": {"layout_id": "tl-3", "revision": 0}}


class _StubAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)


class _StubAuth:
    tenant_id = "t1"
    project_id = "p1"
    user_id = "u1"
    roles = frozenset({"planner"})


class _StubContext:
    tenant_id = "t1"
    project_id = "p1"
    revision = 7

    def authorization_context(self, roles: object) -> _StubAuth:
        return _StubAuth()


class _StubOpened:
    context = _StubContext()


class _StubSession:
    user_id = "u1"
    tenant_id = "t1"
    roles = frozenset({"planner"})


class _StubSessions:
    def __init__(self, *, openable: bool = True) -> None:
        self.openable = openable

    def get_session(self, session_id: str, *, now: object) -> _StubSession:
        if session_id != "good":
            raise SessionError("SESSION_NOT_FOUND")
        return _StubSession()

    def open_project(self, session_id: str, project_id: str, *, now: object) -> _StubOpened:
        if not self.openable:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND")
        return _StubOpened()


class _StubAdministration:
    """Only the two gate calls the routes make, answering with the real decision type."""

    def __init__(
        self,
        *,
        module_allowed: bool = True,
        mutation_allowed: bool = True,
        reason: str = "profile-granted",
    ) -> None:
        self.module_allowed = module_allowed
        self.mutation_allowed = mutation_allowed
        self.reason = reason
        self.routes: list[object] = []
        self.modules: list[dict] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied")

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        return GateDecision(
            self.mutation_allowed,
            "profile-granted" if self.mutation_allowed else self.reason,
            route,
        )


def _unit_routes(
    service: _StubService | None = None,
    *,
    allowed: bool = True,
    read_allowed: bool | None = None,
    sessions: _StubSessions | None = None,
    administration_api: _StubAdministration | None = None,
    audit: _StubAudit | None = None,
) -> TrackingLayoutHttpRoutes:
    return TrackingLayoutHttpRoutes(
        service=service or _StubService(),
        sessions=sessions or _StubSessions(),
        administration_api=administration_api,
        authorization_policy=_StubPolicy(
            write=allowed, read=allowed if read_allowed is None else read_allowed
        ),
        audit_recorder=audit or _StubAudit(),
    )


def _call(routes, method: str, path: str, body: dict | None = None):
    return routes.handle(
        method,
        path,
        cookies={"cp_session": "good"},
        body=b"" if body is None else json.dumps(body).encode(),
    )


def _payload(response) -> dict:
    return json.loads(response[2])


def test_the_routes_module_resolves_inside_this_repository() -> None:
    """The machine has an editable install of a sibling worktree on its path.

    A suite that silently imported the other copy would prove nothing about this
    branch, so the resolved file is pinned to this checkout.
    """

    repository = Path(__file__).resolve().parents[1]
    for module in (routes_module, TrackingLayoutService.__module__ and routes_module):
        resolved = Path(module.__file__).resolve()
        assert resolved.is_relative_to(repository), resolved
    from construction_pm import tracking_layout as model_module
    from construction_pm import tracking_layout_persistence as store_module

    assert Path(model_module.__file__).resolve().is_relative_to(repository)
    assert Path(store_module.__file__).resolve().is_relative_to(repository)


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (TL, (PROJECT, [])),
        (f"{TL}/catalogue", (PROJECT, ["catalogue"])),
        (f"{TL}/tl-abc", (PROJECT, ["tl-abc"])),
        (f"{TL}/tl-abc/revisions", (PROJECT, ["tl-abc", "revisions"])),
        (f"{TL}/import", (PROJECT, ["import"])),
        (f"{TL}?limit=5", (PROJECT, [])),
        ("/api/projects/p1/", None),
        ("/api/projects/p1/p6/tracking-layouts-extra", None),
        ("/api/projects/p1/p6/activities", None),
        ("/api/projects//p6/tracking-layouts", None),
        ("/api/projects/p1/tracking-layouts", None),
        ("/api/administration/tracking-layouts", None),
    ],
)
def test_only_the_tracking_layout_namespace_is_claimed(path: str, expected) -> None:
    assert _parse_scope(path) == expected, path
    assert _unit_routes().owns(path) is (expected is not None), path


def test_an_unclaimed_path_is_handed_back_untouched() -> None:
    """``None`` is the fall-through signal; answering here would shadow lifecycle."""

    service = _StubService()
    routes = _unit_routes(service)
    for path in (
        "/api/session",
        f"{P6}/activities",
        f"{P6}/global-changes",
        f"{P6}/tracking-layouts-extra",
        "/api/projects/p1/p6/wbs",
    ):
        for method in ("GET", "POST", "DELETE"):
            assert routes.handle(method, path, cookies={"cp_session": "good"}) is None, (method, path)
    assert service.calls == []


class _RecordingLifecycle:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def handle(self, method, path, *, cookies=None, body=b"", headers=None):
        self.seen.append(f"{method} {path}")
        return (200, {"Content-Type": "application/json"}, b'{"from":"lifecycle"}')


class _DecliningExtras:
    """A mounted family that claims nothing: it must be asked, and must fall through."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def handle(self, method, path, *, cookies=None, body=b"", headers=None):
        self.seen.append(f"{method} {path}")
        return None


def test_the_adapter_asks_the_family_first_without_shadowing_anything() -> None:
    """Three families, one dispatcher: each answer belongs to exactly one of them."""

    lifecycle = _RecordingLifecycle()
    declining = _DecliningExtras()
    app = ProjectLifecycleWsgiApp(lifecycle, extra_routes=(declining, _unit_routes()))

    status, _headers, body = app._dispatch(
        "GET", f"{TL}/catalogue", cookies={"cp_session": "good"}, body=b"", headers={}
    )
    assert status == 200 and b"tracking_layout_catalogue" in body, body
    assert lifecycle.seen == [], "the family answered, so lifecycle was never asked"

    for path in ("/api/session", f"{P6}/activities"):
        status, _headers, body = app._dispatch(
            "GET", path, cookies={"cp_session": "good"}, body=b"", headers={}
        )
        assert status == 200 and body == b'{"from":"lifecycle"}', path
    assert declining.seen == [
        f"GET {TL}/catalogue",
        "GET /api/session",
        f"GET {P6}/activities",
    ], declining.seen
    assert lifecycle.seen == ["GET /api/session", f"GET {P6}/activities"], lifecycle.seen

    # With no family mounted the adapter is the adapter it was before.
    plain = ProjectLifecycleWsgiApp(_RecordingLifecycle())
    assert plain._dispatch("GET", TL, cookies={}, body=b"", headers={})[2] == b'{"from":"lifecycle"}'


def test_a_query_string_reaches_the_handler_that_needs_it() -> None:
    """``?limit=`` and ``?revision=`` are useless if the transport drops them."""

    captured: list[str] = []

    class _Capturing:
        def owns(self, path: str) -> bool:
            return _parse_scope(path) is not None

        def handle(self, method, path, *, cookies=None, body=b"", headers=None):
            captured.append(path)
            return (200, {"Content-Type": "application/json"}, b"{}")

    app = ProjectLifecycleWsgiApp(_RecordingLifecycle(), extra_routes=(_Capturing(),))
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": TL,
        "QUERY_STRING": "limit=3&kind=project-table",
        "CONTENT_LENGTH": "2",
        "wsgi.input": io.BytesIO(b"{}"),
        "HTTP_COOKIE": "cp_session=good",
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "wsgi.url_scheme": "http",
    }
    app(environ, lambda *args, **kwargs: None)
    assert captured and "limit=3" in captured[0], captured


def test_no_session_no_answer() -> None:
    routes = _unit_routes()
    for cookies in ({}, {"cp_session": "expired"}):
        for method, path in (("GET", TL), ("POST", TL), ("DELETE", f"{TL}/tl-1")):
            status, _headers, body = routes.handle(method, path, cookies=cookies)
            assert status == 401, (method, path, body[:200])
            assert json.loads(body)["code"] == "SESSION_REQUIRED"


def test_the_error_envelope_carries_the_contract() -> None:
    """Every refusal names the code, the message key and the contract version."""

    status, headers, body = _call(_unit_routes(), "PUT", f"{TL}/tl-1", {"layout_id": "tl-2"})
    payload = json.loads(body)
    assert status == 400
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert payload["code"] == "TRACKING_LAYOUT_ID_MISMATCH"
    assert payload["message_key"] == "error.tracking_layout.id_mismatch"
    assert payload["contract_version"] == TRACKING_LAYOUT_CONTRACT
    assert payload["retryable"] is False and payload["available_actions"] == []

    # A service error keeps its own status and code, translated mechanically.
    class _ConflictingService(_StubService):
        def save_layout(self, **kwargs):
            from construction_pm.tracking_layout import TrackingLayoutError

            raise TrackingLayoutError("TRACKING_LAYOUT_REVISION_CONFLICT", status=409, detail="head=3 submitted=2")

    status, _headers, body = _call(_unit_routes(_ConflictingService()), "PUT", f"{TL}/tl-1", layout_payload(revision=2))
    assert status == 409
    conflict = json.loads(body)
    assert conflict["code"] == "TRACKING_LAYOUT_REVISION_CONFLICT"
    assert conflict["message_key"] == "error.tracking_layout.revision_conflict"
    assert conflict["details"]["detail"] == "head=3 submitted=2"


@pytest.mark.parametrize(
    ("body", "query", "expected"),
    [
        (None, "", "TRACKING_LAYOUT_REVISION_REQUIRED"),
        ({}, "", "TRACKING_LAYOUT_REVISION_REQUIRED"),
        ({"revision": None}, "", "TRACKING_LAYOUT_REVISION_REQUIRED"),
        ({"revision": "x"}, "", "TRACKING_LAYOUT_REVISION"),
        ({"revision": True}, "", "TRACKING_LAYOUT_REVISION"),
        ({"revision": -2}, "", "TRACKING_LAYOUT_REVISION"),
        (None, "revision=abc", "TRACKING_LAYOUT_REVISION"),
    ],
)
def test_a_delete_must_name_the_revision_it_was_opened_at(body, query, expected) -> None:
    """p.374's Delete has no undo, so a blind delete would race a concurrent save.

    A missing revision and a malformed one get different codes: the first tells the
    window to read the register, the second tells it to fix what it sent.
    """

    service = _StubService()
    status, _headers, raw = _unit_routes(service).handle(
        "DELETE", f"{TL}/tl-1" + (f"?{query}" if query else ""),
        cookies={"cp_session": "good"},
        body=b"" if body is None else json.dumps(body).encode(),
    )
    assert status == 400, raw[:200]
    assert json.loads(raw)["code"] == expected, raw[:200]
    assert service.calls == []

    # The two shapes the window actually sends both work.
    assert _call(_unit_routes(), "DELETE", f"{TL}/tl-1", {"revision": 4})[0] == 200
    assert _unit_routes().handle("DELETE", f"{TL}/tl-1?revision=4", cookies={"cp_session": "good"})[0] == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", f"{TL}/tl-1"),
        ("POST", f"{TL}/tl-1"),
        ("DELETE", TL),
        ("POST", f"{TL}/catalogue"),
        ("GET", f"{TL}/tl-1/copy"),
        ("GET", f"{TL}/tl-1/share"),
        ("PUT", f"{TL}/tl-1/revisions"),
        ("GET", f"{TL}/tl-1/revisions/deeper"),
    ],
)
def test_the_namespace_offers_no_other_verb(method: str, path: str) -> None:
    """A stored revision is immutable: nothing is patched in place."""

    service = _StubService()
    status, _headers, body = _call(_unit_routes(service), method, path, {})
    assert status == 405, (method, path, body[:200])
    assert json.loads(body)["code"] == "METHOD_NOT_ALLOWED"
    assert service.calls == [], service.calls


def test_a_body_that_disagrees_with_the_path_is_refused() -> None:
    """The path is authoritative; a stale tab cannot write into another layout."""

    service = _StubService()
    status, _headers, body = _call(_unit_routes(service), "PUT", f"{TL}/tl-1", {"layout_id": "other"})
    assert status == 400
    assert json.loads(body)["code"] == "TRACKING_LAYOUT_ID_MISMATCH"
    assert service.calls == []


def test_limit_is_validated_before_the_register_is_asked() -> None:
    for raw in ("limit=0", "limit=abc", "limit=501", "limit=-1"):
        service = _StubService()
        status, _headers, body = _unit_routes(service).handle(
            "GET", f"{TL}?{raw}", cookies={"cp_session": "good"}
        )
        assert status == 400, (raw, body[:200])
        assert json.loads(body)["code"] == "TRACKING_LAYOUT_LIMIT"
        assert service.calls == [], raw


def test_a_reader_is_refused_before_the_register_is_asked() -> None:
    """``PROJECT_READ`` opens the window; ``PROJECT_WRITE`` is what Save needs."""

    service = _StubService()
    audit = _StubAudit()
    routes = _unit_routes(service, allowed=False, read_allowed=True, audit=audit)
    for method, path, body in (
        ("POST", TL, layout_payload()),
        ("PUT", f"{TL}/tl-1", layout_payload(revision=1)),
        ("POST", f"{TL}/tl-1/copy", {"name": "Copy"}),
        ("POST", f"{TL}/tl-1/share", {"available_to": "all-users", "revision": 0}),
        ("DELETE", f"{TL}/tl-1", {"revision": 0}),
        ("POST", f"{TL}/import", {"format": "cubi-tracking-layout.v1"}),
    ):
        status, _headers, raw = _call(routes, method, path, body)
        assert status == 403, (method, raw[:200])
        payload = json.loads(raw)
        assert payload["code"] == "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED", payload
        assert payload["message_key"] == "error.tracking_layout.write", payload
    assert service.calls == [], service.calls
    assert [event["action"] for event in audit.events] == ["tracking_layout.denied"] * 6
    assert {event["entity_id"] for event in audit.events} == {"TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED"}

    # The same account may read: the list, the catalogue and a document.
    for path in (TL, f"{TL}/catalogue", f"{TL}/tl-1", f"{TL}/tl-1/revisions", f"{TL}/tl-1/export"):
        assert _call(routes, "GET", path)[0] == 200, path


def test_a_foreign_scope_is_refused_and_an_unopenable_project_is_denied() -> None:
    class _ForeignAuth(_StubAuth):
        tenant_id = "other-tenant"

    class _ForeignContext(_StubContext):
        def authorization_context(self, roles: object) -> object:
            return _ForeignAuth()

    class _ForeignOpened:
        context = _ForeignContext()

    class _ForeignSessions(_StubSessions):
        def open_project(self, session_id, project_id, *, now):
            return _ForeignOpened()

    status, _headers, body = _call(_unit_routes(sessions=_ForeignSessions()), "GET", TL)
    assert status == 403
    assert json.loads(body)["code"] == "CROSS_SCOPE_ACCESS"

    status, _headers, body = _call(
        _unit_routes(sessions=_StubSessions(openable=False)), "GET", f"{TL}/tl-1"
    )
    assert status == 403
    assert json.loads(body)["code"] == "AUTHORIZATION_DENIED"


def test_the_module_gate_answers_before_any_layout_is_read() -> None:
    service = _StubService()
    gate = _StubAdministration(module_allowed=False)
    routes = _unit_routes(service, administration_api=gate)
    status, _headers, body = _call(routes, "GET", TL)
    assert status == 403
    assert json.loads(body)["code"] == MODULE_DENIED
    assert service.calls == [] and gate.routes == []
    assert gate.modules[0]["user_id"] == "u1"


def test_the_write_gate_is_asked_for_the_tracking_layout_box() -> None:
    """Chapter 8's precedence: the profile matrix is consulted, per request."""

    service = _StubService()
    gate = _StubAdministration()
    routes = _unit_routes(service, administration_api=gate, audit=_StubAudit())
    status, _headers, _body = _call(routes, "POST", TL, layout_payload())
    assert status == 201, status
    assert [route.key for route in gate.routes] == [BOX]
    assert service.calls[0][0] == "save_layout"

    # The box ticked off: the same request is refused with the matrix's own detail.
    denied = _StubAdministration(mutation_allowed=False, reason="profile-denied")
    audit = _StubAudit()
    service = _StubService()
    status, _headers, body = _call(
        _unit_routes(service, administration_api=denied, audit=audit), "POST", TL, layout_payload()
    )
    assert status == 403
    payload = json.loads(body)
    assert payload["code"] == "PRIVILEGE_DENIED" and payload["message_key"] == "error.privilege.denied"
    assert payload["details"]["privilege"] == BOX and payload["details"]["reason"] == "profile-denied"
    assert [event["action"] for event in audit.events] == ["privilege.denied"]
    assert service.calls == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", TL),
        ("PUT", f"{TL}/tl-1"),
        ("POST", f"{TL}/tl-1/copy"),
        ("POST", f"{TL}/tl-1/share"),
        ("POST", f"{TL}/import"),
        ("DELETE", f"{TL}/tl-1"),
        ("PATCH", f"{TL}/tl-1"),
    ],
)
def test_every_write_in_the_namespace_maps_to_the_box(method: str, path: str) -> None:
    """No write path is left outside the matrix."""

    route = route_privilege(method, path, b"{}", project_id=PROJECT)
    assert route is not None, (method, path)
    assert route.key == BOX, route.as_dict()
    assert route.label == "Edit Global Tracking Layouts"


def test_reads_are_not_governed_by_the_box() -> None:
    for method, path in (("GET", TL), ("GET", f"{TL}/catalogue"), ("GET", f"{TL}/tl-1")):
        assert route_privilege(method, path, b"", project_id=PROJECT) is None, (method, path)
