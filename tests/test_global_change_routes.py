"""Route-layer evidence for ``p6-global-change-api.v1``.

Two halves. The unit half drives :class:`GlobalChangeHttpRoutes` and the WSGI
adapter against stub collaborators, so the routing decisions — which path this
family claims, which it hands back untouched, what an error envelope looks like —
are checked without a database. The API half mounts the family through the same
composition the deployed Preview runs (:func:`open_preview_runtime`) and sends
real WSGI requests: cookies, JSON bodies, status lines. No response below is
hand-built.

Guide basis for the permission half: Administration Guide G57530-01 Chapter 8,
"Run Global Change option … enables users to run Global Change to update activity
detail information" (p. 71, committed inside G57535-02 at PDF p. 491). The
contract that asks for these routes is
``docs/workspace/architecture/p6-global-change-contract-request.md``.

The preview project is ``preview-rps-01``: fourteen activities at project
revision 7, ten of them ``Not Started``. Every count below is compared against
what the same test read back over HTTP, so a fixture edit changes a comparison
rather than producing a false green.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import pytest

import construction_pm.http.global_change_routes as routes_module
from construction_pm.application.project_lifecycle import SessionError
from construction_pm.http.global_change_routes import GlobalChangeHttpRoutes, _parse_scope
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser

PROJECT = "preview-rps-01"
OTHER_PROJECT = "preview-nse-02"
P6 = f"/api/projects/{PROJECT}/p6"
GC = f"{P6}/global-changes"
ADMIN = f"/api/projects/{PROJECT}/administration"
GC_OTHER = f"/api/projects/{OTHER_PROJECT}/p6/global-changes"

OWNER = DemoUser(
    "preview-admin", "Owner", "مالک", "owner",
    frozenset({"global_admin", "project_admin"}),
)
PASSWORD = "Gc-2026-Route!"
DEFAULT_GLOBAL_PROFILE = "sp-global-read-only"

PLAN = {
    "contract_version": "p6-global-change-api.v1",
    "kind": "global_change_plan",
    "subject": "activities",
    "filter": {
        "match": "all",
        "conditions": [
            {"field": "status", "operator": "equals", "value": "Not Started"}
        ],
    },
    "action": {
        "kind": "assign",
        "assignments": [
            {"field": "duration_value", "operator": "add", "value": "2"}
        ],
    },
    "preview_limit": 50,
}


# ------------------------------------------------------------- the unit half
#
# Stubs stand in for the service, the session gateway and the role policy. They
# record whether a handler was reached, which is how "refused before evaluation"
# is proven rather than asserted.


class _StubPolicy:
    def __init__(self, allowed: bool) -> None:
        self.allowed = allowed
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        return self.allowed


class _StubService:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def preview(self, **kwargs):
        self.calls.append(("preview", kwargs))
        return {"kind": "global_change_preview", "preview_token": "tok"}

    def apply(self, **kwargs):
        self.calls.append(("apply", kwargs))
        return {"kind": "global_change_run", "run_id": "GCH-1"}

    def list_runs(self, **kwargs):
        self.calls.append(("list_runs", kwargs))
        return [{"run_id": "GCH-1"}]

    def read_run(self, **kwargs):
        self.calls.append(("read_run", kwargs))
        return {"kind": "global_change_run", "run_id": kwargs["run_id"]}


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
    def get_session(self, session_id: str, *, now: object) -> _StubSession:
        if session_id != "good":
            raise SessionError("SESSION_NOT_FOUND")
        return _StubSession()

    def open_project(self, session_id: str, project_id: str, *, now: object) -> _StubOpened:
        return _StubOpened()


def _unit_routes(service: _StubService | None = None, *, allowed: bool = True):
    return GlobalChangeHttpRoutes(
        service=service or _StubService(),
        sessions=_StubSessions(),
        authorization_policy=_StubPolicy(allowed),
    )


def _call(routes, method: str, path: str, body: dict | None = None):
    return routes.handle(
        method,
        path,
        cookies={"cp_session": "good"},
        body=b"" if body is None else json.dumps(body).encode(),
    )


def test_the_routes_module_resolves_inside_this_repository() -> None:
    """The machine has an editable install of a sibling worktree on its path.

    A suite that silently imported the other copy would prove nothing about this
    branch, so the resolved file is pinned to this checkout.
    """

    repository = Path(__file__).resolve().parents[1]
    resolved = Path(routes_module.__file__).resolve()
    assert resolved.is_relative_to(repository), resolved


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/api/projects/p1/p6/global-changes", ("p1", [])),
        ("/api/projects/p1/p6/global-changes/preview", ("p1", ["preview"])),
        ("/api/projects/p1/p6/global-changes/GCH-7", ("p1", ["GCH-7"])),
        ("/api/projects/p1/p6/global-changes?limit=5", ("p1", [])),
        ("/api/projects/p1/", None),
        ("/api/projects/p1/p6/global-changes-extra", None),
        ("/api/projects/p1/p6/activities", None),
        ("/api/projects//p6/global-changes", None),
        ("/api/projects/p1/global-changes", None),
        ("/api/administration/global-changes", None),
    ],
)
def test_only_the_global_change_namespace_is_claimed(path: str, expected) -> None:
    assert _parse_scope(path) == expected, path
    assert _unit_routes().owns(path) is (expected is not None), path


def test_an_unclaimed_path_is_handed_back_untouched() -> None:
    """The mount must not swallow a route that already has an owner.

    ``None`` is the fall-through signal :meth:`ProjectLifecycleWsgiApp._dispatch`
    looks for; returning a response here would shadow the lifecycle router.
    """

    service = _StubService()
    routes = _unit_routes(service)
    for path in ("/api/projects/p1/p6/activities", "/api/session", "/api/projects/p1/p6/wbs"):
        for method in ("GET", "POST", "DELETE"):
            assert routes.handle(method, path, cookies={"cp_session": "good"}) is None, path
    assert service.calls == []


class _RecordingLifecycle:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def handle(self, method, path, *, cookies=None, body=b"", headers=None):
        self.seen.append(f"{method} {path}")
        return (200, {"Content-Type": "application/json"}, b'{"from":"lifecycle"}')


class _NamedExtras:
    """An extra family with no ``owns``: it must be asked, and may decline."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def handle(self, method, path, *, cookies=None, body=b"", headers=None):
        self.seen.append(path)
        return None


def test_the_adapter_asks_extra_routes_first_and_still_reaches_lifecycle() -> None:
    lifecycle = _RecordingLifecycle()
    declining = _NamedExtras()
    app = ProjectLifecycleWsgiApp(lifecycle, extra_routes=(declining, _unit_routes()))

    # A session is required before the family will answer anything, so the
    # dispatch proof uses the same cookie the unit routes accept.
    handled = app._dispatch("GET", GC, cookies={"cp_session": "good"}, body=b"", headers={})
    assert handled[0] == 200 and b"global_change_run_list" in handled[2], handled
    assert lifecycle.seen == [], "the family answered, so lifecycle was never asked"

    status, _headers, body = app._dispatch(
        "GET", f"{GC}/preview", cookies={"cp_session": "good"}, body=b"", headers={}
    )
    assert status == 405 and b"METHOD_NOT_ALLOWED" in body, body

    for path in ("/api/session", "/api/projects/p1/p6/activities"):
        status, _headers, body = app._dispatch(
            "GET", path, cookies={"cp_session": "good"}, body=b"", headers={}
        )
        assert status == 200 and body == b'{"from":"lifecycle"}', path
    assert lifecycle.seen == [
        "GET /api/session",
        "GET /api/projects/p1/p6/activities",
    ], lifecycle.seen
    assert declining.seen == [
        GC, f"{GC}/preview", "/api/session", "/api/projects/p1/p6/activities",
    ], declining.seen

    # With no family mounted the adapter is the adapter it was before.
    plain = ProjectLifecycleWsgiApp(_RecordingLifecycle())
    assert plain._dispatch("GET", GC, cookies={}, body=b"", headers={})[0] == 200


def test_a_query_string_reaches_the_family_it_belongs_to() -> None:
    """``?limit=`` is only useful if the transport carries it to the handler."""

    class _Capturing:
        def __init__(self) -> None:
            self.path = ""

        def owns(self, path: str) -> bool:
            return _parse_scope(path) is not None

        def handle(self, method, path, *, cookies=None, body=b"", headers=None):
            self.path = path
            return (200, {"Content-Type": "application/json"}, b"{}")

    captured = _Capturing()
    app = ProjectLifecycleWsgiApp(_RecordingLifecycle(), extra_routes=(captured,))
    raw = b"{}"
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": GC,
        "QUERY_STRING": "limit=3&locale=fa",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
        "HTTP_COOKIE": "cp_session=good",
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "wsgi.url_scheme": "http",
    }
    captured_response: dict[str, object] = {}

    def start_response(status, headers, exc_info=None) -> None:
        captured_response["status"] = status

    list(app(environ, start_response))
    assert captured.path == f"{GC}?limit=3&locale=fa", captured.path
    assert str(captured_response["status"]).startswith("200 "), captured_response


def test_a_missing_session_is_refused_before_any_scope_is_resolved() -> None:
    routes = _unit_routes()
    status, headers, body = routes.handle("GET", GC)
    assert status == 401
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    payload = json.loads(body)
    assert payload["code"] == "SESSION_REQUIRED"
    assert payload["message_key"] == "error.session.required"
    assert payload["retryable"] is False
    assert payload["available_actions"] == []


def test_an_unusable_session_is_a_401_not_a_crash() -> None:
    status, _, body = GlobalChangeHttpRoutes(
        service=_StubService(), sessions=_StubSessions()
    ).handle("GET", f"{GC}/GCH-1", cookies={"cp_session": "revoked"})
    assert status == 401, body
    assert json.loads(body)["code"] == "SESSION_REQUIRED"


def test_the_contract_version_is_refused_before_the_evaluator_runs() -> None:
    service = _StubService()
    routes = _unit_routes(service)
    status, _, body = _call(
        routes, "POST", f"{GC}/preview", dict(PLAN, contract_version="p6-global-change-api.v0")
    )
    assert status == 400
    assert json.loads(body)["code"] == "GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED"
    assert service.calls == [], service.calls

    status, _, body = _call(
        routes, "POST", f"{GC}/preview", {"kind": "global_change_plan"}
    )
    assert status == 400, body
    assert json.loads(body)["code"] == "GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED"
    assert service.calls == [], service.calls


def test_a_foreign_document_kind_never_reaches_the_service() -> None:
    service = _StubService()
    routes = _unit_routes(service)
    status, _, body = _call(
        routes, "POST", f"{GC}/preview", dict(PLAN, kind="global_change_apply")
    )
    assert status == 400
    payload = json.loads(body)
    assert payload["code"] == "GLOBAL_CHANGE_SUBJECT_UNSUPPORTED"
    assert payload["details"]["field"] == "kind"
    assert service.calls == [], service.calls

    status, _, body = _call(
        routes, "POST", GC, {"contract_version": "p6-global-change-api.v1", "kind": "nope"}
    )
    assert status == 400
    assert json.loads(body)["code"] == "GLOBAL_CHANGE_SUBJECT_UNSUPPORTED"
    assert service.calls == [], service.calls


def test_an_apply_without_a_token_is_refused_before_the_service() -> None:
    service = _StubService()
    routes = _unit_routes(service)
    for token in (None, "", "   "):
        body = {"contract_version": "p6-global-change-api.v1", "kind": "global_change_apply"}
        if token is not None:
            body["preview_token"] = token
        status, _, raw = _call(routes, "POST", GC, body)
        assert status == 400, raw
        assert json.loads(raw)["code"] == "GLOBAL_CHANGE_PREVIEW_UNKNOWN", raw
    assert service.calls == [], service.calls

    for key in ("", "   ", 42):
        status, _, raw = _call(routes, "POST", GC, {
            "contract_version": "p6-global-change-api.v1", "kind": "global_change_apply",
            "preview_token": "tok", "idempotency_key": key,
        })
        assert status == 400, raw
        assert json.loads(raw)["details"]["field"] == "idempotency_key", raw


def test_a_non_json_body_is_a_400_and_not_a_service_call() -> None:
    service = _StubService()
    routes = _unit_routes(service)
    for raw in (b"not json", b"[1,2]", b"\xff\xfe"):
        status, _, body = routes.handle(
            "POST", f"{GC}/preview", cookies={"cp_session": "good"}, body=raw
        )
        assert status == 400, raw
        assert json.loads(body)["code"] == "REQUEST_BODY_INVALID", raw
    assert service.calls == [], service.calls


def test_the_history_limit_is_validated_on_the_way_in() -> None:
    service = _StubService()
    routes = _unit_routes(service)
    assert json.loads(_call(routes, "GET", GC)[2])["runs"] == [{"run_id": "GCH-1"}]
    service.calls.clear()

    for query, expected_limit in (("?limit=5", 5), ("", 50), ("?limit=200", 200)):
        _call(routes, "GET", f"{GC}{query}")
        assert service.calls[-1][1]["limit"] == expected_limit, query
    for query in ("?limit=0", "?limit=-3", "?limit=201", "?limit=many"):
        status, _, body = _call(routes, "GET", f"{GC}{query}")
        assert status == 400, query
        assert json.loads(body)["details"]["field"] == "limit", query
    assert [call[0] for call in service.calls] == ["list_runs"] * 3, service.calls


def test_a_write_by_a_role_without_project_write_gets_the_contract_code() -> None:
    """No matrix wired: the coarse role policy is the whole answer, and the code is
    the one the frontend was told to expect for a viewer."""

    routes = _unit_routes(allowed=False)
    status, _, body = _call(routes, "POST", f"{GC}/preview", PLAN)
    assert status == 403
    payload = json.loads(body)
    assert payload["code"] == "GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED"
    assert payload["message_key"] == "error.global_change.write"


def test_a_read_by_a_role_without_project_read_is_refused() -> None:
    service = _StubService()
    routes = _unit_routes(service, allowed=False)
    for method, path in (("GET", GC), ("GET", f"{GC}/GCH-1")):
        status, _, body = _call(routes, method, path)
        assert status == 403, path
        assert json.loads(body)["code"] == "AUTHORIZATION_DENIED", path
    assert service.calls == [], service.calls


def test_a_run_is_immutable_and_an_unrouted_verb_is_a_405() -> None:
    service = _StubService()
    routes = _unit_routes(service)
    for method in ("PUT", "PATCH", "DELETE"):
        status, _, body = _call(routes, method, f"{GC}/GCH-1", {})
        assert status == 405, method
        assert json.loads(body)["code"] == "GLOBAL_CHANGE_RUN_IMMUTABLE", method
    status, _, body = _call(routes, "HEAD", GC)
    assert status == 405
    assert json.loads(body)["code"] == "METHOD_NOT_ALLOWED"
    status, _, body = _call(routes, "POST", f"{GC}/GCH-1/again", {})
    assert status == 405
    assert json.loads(body)["code"] == "METHOD_NOT_ALLOWED"
    # /preview is POST-only: a GET there is not a way to re-read a spent token.
    for method in ("GET", "PUT", "DELETE"):
        status, _, body = _call(routes, method, f"{GC}/preview", {})
        assert status == 405, method
        assert json.loads(body)["code"] == "METHOD_NOT_ALLOWED", method
    # POSTing to a run id is a mutation of a stored run, which the contract has none of.
    status, _, body = _call(routes, "POST", f"{GC}/GCH-1", {})
    assert status == 405
    assert json.loads(body)["code"] == "GLOBAL_CHANGE_RUN_IMMUTABLE"
    assert service.calls == [], service.calls


def test_a_service_failure_keeps_its_own_status_code_and_detail() -> None:
    from construction_pm.global_change_api import GlobalChangeError

    class _Failing:
        def preview(self, **_kwargs):
            raise GlobalChangeError("GLOBAL_CHANGE_REVISION_CONFLICT", 409)

        def list_runs(self, **_kwargs):
            raise GlobalChangeError("GLOBAL_CHANGE_APPLY_FAILED", 500, "disk")

    routes = GlobalChangeHttpRoutes(
        service=_Failing(), sessions=_StubSessions(), authorization_policy=_StubPolicy(True)
    )
    status, _, body = _call(routes, "POST", f"{GC}/preview", PLAN)
    assert status == 409
    payload = json.loads(body)
    assert payload["code"] == "GLOBAL_CHANGE_REVISION_CONFLICT"
    assert payload["message_key"] == "error.global_change.revision_conflict"
    assert payload["retryable"] is False

    status, _, body = _call(routes, "GET", GC)
    assert status == 500
    payload = json.loads(body)
    # A bulk apply that failed is not advertised as retryable: a blind retry could
    # double the change, and the run detail is how to see what actually happened.
    assert payload["code"] == "GLOBAL_CHANGE_APPLY_FAILED"
    assert payload["retryable"] is False, payload
    assert payload["details"]["detail"] == "disk", payload


def test_a_matrix_refusal_is_reported_as_the_box_that_denied_it() -> None:
    """Chapter 8's precedence, checked at the route: a profile that says no is
    ``PRIVILEGE_DENIED`` with the box named, while a coarse role that says no is
    still the contract's own ``GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED``."""

    from construction_pm.privilege_gates import GateDecision, RoutePrivilege

    class _Gate:
        def __init__(self, decision: GateDecision) -> None:
            self.decision = decision
            self.module_calls = 0

        def module_gate(self, *, user_id, tenant_id, roles):
            self.module_calls += 1
            return GateDecision(True, "no-profile-store", None)

        def mutation_gate(self, auth, *, route):
            return self.decision

    class _NoProfiles(_StubSessions):
        pass

    denied = GateDecision(
        False, "profile-denied",
        RoutePrivilege(
            key="project.run_global_change",
            route="POST /api/projects/<id>/p6/global-changes",
            help_page=71, v26_page=491,
        ),
    )
    audit: list[dict] = []

    class _Audit:
        def record(self, **kwargs):
            audit.append(kwargs)

    routes = GlobalChangeHttpRoutes(
        service=_StubService(), sessions=_NoProfiles(), administration_api=_Gate(denied),
        audit_recorder=_Audit(),
    )
    status, _, body = _call(routes, "POST", f"{GC}/preview", PLAN)
    assert status == 403
    payload = json.loads(body)
    assert payload["code"] == "PRIVILEGE_DENIED", payload
    assert payload["details"]["privilege"] == "project.run_global_change", payload
    assert payload["details"]["v26_page"] == 491, payload
    assert [event["action"] for event in audit] == ["privilege.denied"], audit
    assert audit[0]["entity_id"] == "project.run_global_change", audit

    bridged = GateDecision(False, "legacy-role-bridge", denied.route)
    audit.clear()
    routes = GlobalChangeHttpRoutes(
        service=_StubService(), sessions=_NoProfiles(), administration_api=_Gate(bridged),
        audit_recorder=_Audit(), authorization_policy=_StubPolicy(False),
    )
    status, _, body = _call(routes, "POST", f"{GC}/preview", PLAN)
    assert status == 403
    assert json.loads(body)["code"] == "GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED", body
    assert [event["action"] for event in audit] == ["global_change.denied"], audit

    # The owner passes the matrix and the command runs.
    audit.clear()
    granted = GateDecision(True, "platform-owner", denied.route)
    service = _StubService()
    routes = GlobalChangeHttpRoutes(
        service=service, sessions=_NoProfiles(), administration_api=_Gate(granted),
        audit_recorder=_Audit(), authorization_policy=_StubPolicy(False),
    )
    status, _headers, body = _call(routes, "POST", f"{GC}/preview", PLAN)
    assert status == 200, body
    assert service.calls[0][0] == "preview", service.calls
    assert audit == [], audit


def test_a_module_refusal_speaks_before_the_privilege_matrix() -> None:
    from construction_pm.privilege_gates import GateDecision

    class _Gate:
        def __init__(self) -> None:
            self.mutation_calls = 0

        def module_gate(self, *, user_id, tenant_id, roles):
            return GateDecision(False, "module-denied", None)

        def mutation_gate(self, auth, *, route):
            self.mutation_calls += 1
            return GateDecision(True, "profile-granted", route)

    gate = _Gate()
    service = _StubService()
    routes = GlobalChangeHttpRoutes(
        service=service, sessions=_StubSessions(), administration_api=gate
    )
    status, _, body = _call(routes, "POST", f"{GC}/preview", PLAN)
    assert status == 403, body
    payload = json.loads(body)
    assert payload["code"] == "MODULE_ACCESS_DENIED", payload
    assert payload["details"]["module"] == "engineering", payload
    assert gate.mutation_calls == 0
    assert service.calls == [], service.calls


# ---------------------------------------------------------------- the API half


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    runtime = open_preview_runtime(
        tmp_path_factory.mktemp("global-change-routes") / "preview.sqlite3", reset=True
    )
    try:
        yield runtime
    finally:
        runtime.connection.close()


@pytest.fixture()
def owner(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _request(runtime, method, path, *, body=None, cookie=None, headers=None):
    """One real WSGI round trip: environ in, status line and bytes out."""

    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "HTTP_HOST": "preview",
        "wsgi.url_scheme": "http",
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ[f"HTTP_{key.upper().replace('-', '_')}"] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        if "status" not in captured:
            captured["status"] = status

    chunks = b"".join(runtime.app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _register(runtime, owner: str) -> dict[str, dict]:
    """The activity register as the window sees it: id → the stored DTO."""

    status, body = _request(runtime, "GET", f"{P6}/activities", cookie=owner)
    assert status == 200, body[:400]
    activities = _json(body)["activities"]
    assert activities, "the fixture project must have activities to change"
    return {item["activity"]["activity_id"]: item for item in activities}


def _durations(runtime, owner: str) -> dict[str, str]:
    return {
        key: str(item["activity"]["duration_value"])
        for key, item in _register(runtime, owner).items()
    }


def _activity(runtime, owner: str, activity_id: str) -> dict:
    status, body = _request(runtime, "GET", f"{P6}/activities/{activity_id}", cookie=owner)
    assert status == 200, body[:400]
    return _json(body)["activity"]


def _revision(runtime, owner: str) -> int:
    first = next(iter(_register(runtime, owner).values()))
    return int(first["scope"]["project_revision"])


def _revision_of(runtime, owner: str, project_id: str) -> int:
    status, body = _request(
        runtime, "GET", f"/api/projects/{project_id}/p6/activities", cookie=owner
    )
    assert status == 200, body[:400]
    activities = _json(body)["activities"]
    assert activities, f"{project_id} needs activities"
    return int(activities[0]["scope"]["project_revision"])


def _plan(runtime, owner: str, **override) -> dict:
    return dict(PLAN, expected_revision=_revision(runtime, owner), **override)


def _counts(runtime) -> dict[str, int]:
    return {
        table: int(
            runtime.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        )
        for table in (
            "global_change_run", "global_change_run_entry", "global_change_preview",
            "global_change_idempotency",
        )
    }


def _member_session(runtime, user_id: str, roles: frozenset[str]) -> str:
    # Project membership has no Administration route in CUBI yet, so the member row
    # is written through the preview store; every claim below travels over HTTP.
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    return runtime.sessions.create(
        DemoUser(user_id, "GC User", "کاربر آزمون", "planner", roles)
    ).session_id


def _create_account(runtime, owner: str, login_name: str) -> str:
    """POST Admin > Users > Add (G57530-01 p. 76). Returns the directory user_id."""

    status, body = _request(
        runtime,
        "POST",
        f"{ADMIN}/users",
        body={
            "login_name": login_name,
            "personal_name": f"GC {login_name}",
            "password": PASSWORD,
            "modules": ["engineering"],
        },
        cookie=owner,
    )
    assert status == 200, body[:400]
    created = _json(body)["user"]
    assert created["global_profile_id"] == DEFAULT_GLOBAL_PROFILE, created
    return str(created["user_id"])


def _create_profile(runtime, owner: str, *, name: str, privileges: list[str]) -> str:
    status, body = _request(
        runtime,
        "POST",
        f"{ADMIN}/security-profiles",
        body={"scope": "project", "name": name, "privileges": privileges},
        cookie=owner,
    )
    assert status == 200, body[:400]
    return _json(body)["profile"]["profile_id"]


def _assign_profile(runtime, owner: str, user_id: str, *, profile_id: str | None) -> None:
    body: dict = {"scope": "project", "project_id": PROJECT}
    body.update({"profile_id": profile_id} if profile_id else {"remove": True})
    status, raw = _request(
        runtime, "PUT", f"{ADMIN}/users/{user_id}/profiles", body=body, cookie=owner
    )
    assert status == 200, raw[:400]


def _delete_profile(runtime, owner: str, profile_id: str) -> None:
    status, body = _request(runtime, "DELETE", f"{ADMIN}/security-profiles/{profile_id}", cookie=owner)
    assert status == 200, body[:400]


def _delete_account(runtime, owner: str, user_id: str) -> None:
    status, body = _request(runtime, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner)
    assert status == 200, body[:400]


def _audit_actions(runtime, owner: str, action: str) -> list[dict]:
    status, body = _request(runtime, "GET", f"/api/projects/{PROJECT}/audit", cookie=owner)
    assert status == 200, body[:400]
    return [event for event in _json(body)["events"] if event["action"] == action]


def _apply(runtime, cookie: str, token: str, key: str):
    return _request(runtime, "POST", GC, body={
        "contract_version": "p6-global-change-api.v1",
        "kind": "global_change_apply",
        "preview_token": token,
        "idempotency_key": key,
    }, cookie=cookie)


def test_the_owner_previews_applies_and_reads_the_run_back(runtime, owner) -> None:
    """The four contract routes, in the order the window uses them."""

    register = _register(runtime, owner)
    revision = int(next(iter(register.values()))["scope"]["project_revision"])
    before = {key: str(item["activity"]["duration_value"]) for key, item in register.items()}
    targets = sorted(
        key for key, item in register.items() if item["activity"]["status"] == "Not Started"
    )
    started = _counts(runtime)
    assert targets, "the fixture needs a Not Started activity for the filter to hit"

    status, raw = _request(
        runtime, "POST", f"{GC}/preview", body=dict(PLAN, expected_revision=revision), cookie=owner
    )
    assert status == 200, raw[:600]
    preview = _json(raw)
    assert preview["kind"] == "global_change_preview"
    assert preview["run_id"] is None
    assert preview["contract_version"] == "p6-global-change-api.v1"
    assert preview["project_revision"] == revision
    token = preview["preview_token"]
    assert isinstance(token, str) and len(token) >= 16
    assert "T" in preview["expires_at"]
    assert preview["matched_count"] == len(targets), (preview["matched_count"], targets)
    assert preview["affected_count"] + preview["unchanged_count"] == preview["matched_count"]
    assert preview["truncated"] is False and preview["unsupported"] == []
    assert sorted(row["activity_id"] for row in preview["rows"]) == targets
    row = preview["rows"][0]
    assert row["before"]["duration_value"] == before[row["activity_id"]]
    assert row["after"]["duration_value"] == str(int(row["before"]["duration_value"]) + 2)
    # The server computed both sides; the client is given no arithmetic to redo.
    assert set(row) == {"activity_id", "label", "before", "after", "record_revision"}
    assert row["record_revision"] == _activity(runtime, owner, row["activity_id"])["record_revision"]

    # A preview is a promise, not a write.
    assert _durations(runtime, owner) == before
    after_preview = _counts(runtime)
    assert after_preview["global_change_run"] == started["global_change_run"]
    assert after_preview["global_change_preview"] == started["global_change_preview"] + 1

    status, raw = _apply(runtime, owner, token, "route-suite-apply-1")
    assert status == 200, raw[:600]
    run = _json(raw)
    assert run["kind"] == "global_change_run"
    assert run["status"] == "applied"
    assert run["actor"] == OWNER.user_id
    assert run["affected_count"] == preview["affected_count"]
    assert len(run["entries"]) == preview["affected_count"]
    assert run["project_revision_before"] == run["project_revision_after"] == revision
    assert "replayed" not in run, run

    applied = _durations(runtime, owner)
    for activity_id in targets:
        assert applied[activity_id] == str(int(before[activity_id]) + 2), activity_id
    assert {k: v for k, v in applied.items() if k not in targets} == {
        k: v for k, v in before.items() if k not in targets
    }, "a filtered change may not touch a row the filter missed"
    for entry in run["entries"]:
        assert entry["previous_record_revision"] + 1 == entry["new_record_revision"], entry
        assert _activity(runtime, owner, entry["activity_id"])["record_revision"] == (
            entry["new_record_revision"]
        )

    status, raw = _request(runtime, "GET", GC, cookie=owner)
    assert status == 200, raw[:400]
    listing = _json(raw)
    assert listing["kind"] == "global_change_run_list"
    assert listing["contract_version"] == "p6-global-change-api.v1"
    assert listing["project_revision"] == revision
    assert listing["runs"][0]["run_id"] == run["run_id"]
    assert [item["run_id"] for item in listing["runs"]] == [
        str(row[0])
        for row in runtime.connection.execute(
            "SELECT run_id FROM global_change_run WHERE project_id = ?"
            " ORDER BY applied_at DESC, run_id DESC",
            (PROJECT,),
        )
    ], "the register is newest first"

    status, raw = _request(runtime, "GET", f"{GC}/{run['run_id']}", cookie=owner)
    assert status == 200, raw[:400]
    detail = _json(raw)
    assert detail["plan"]["subject"] == "activities"
    assert detail["plan"]["action"]["assignments"][0]["value"] == "2"
    assert detail["idempotency_key"] == "route-suite-apply-1"
    assert detail["plan_sha256"] == run["plan_sha256"]
    assert {entry["activity_id"] for entry in detail["entries"]} == set(targets)

    status, raw = _request(runtime, "GET", f"{GC}/GCH-999999", cookie=owner)
    assert status == 404, raw[:300]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_RUN_NOT_FOUND"

    status, raw = _request(runtime, "PUT", f"{GC}/{run['run_id']}", body={}, cookie=owner)
    assert status == 405, raw[:300]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_RUN_IMMUTABLE"

    events = _audit_actions(runtime, owner, "global_change.applied")
    assert events[0]["entity_id"] == run["run_id"], events[:1]
    assert events[0]["detail"]["affected_count"] == run["affected_count"], events[0]
    assert events[0]["actor_user_id"] == OWNER.user_id, events[0]
    assert events[0]["detail"]["plan_sha256"] == run["plan_sha256"], events[0]


def test_a_token_is_single_use_and_an_idempotent_retry_replays_it(runtime, owner) -> None:
    status, raw = _request(runtime, "POST", f"{GC}/preview", body=_plan(runtime, owner), cookie=owner)
    assert status == 200, raw[:600]
    token = _json(raw)["preview_token"]
    status, raw = _apply(runtime, owner, token, "route-suite-retry")
    assert status == 200, raw[:600]
    run = _json(raw)
    before = _durations(runtime, owner)
    started = _counts(runtime)

    status, raw = _apply(runtime, owner, token, "route-suite-retry")
    assert status == 200, raw[:600]
    replay = _json(raw)
    assert replay["replayed"] is True and replay["run_id"] == run["run_id"], replay
    assert replay["entries"] == run["entries"]
    assert _durations(runtime, owner) == before
    assert _counts(runtime) == started, "a retry must not add a second run or a second write"

    status, raw = _apply(runtime, owner, token, "route-suite-other-key")
    assert status == 409, raw[:600]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED"
    assert _durations(runtime, owner) == before
    assert _counts(runtime) == started


def test_a_key_reused_for_a_different_plan_is_refused(runtime, owner) -> None:
    first = _json(_request(runtime, "POST", f"{GC}/preview",
                           body=_plan(runtime, owner), cookie=owner)[1])["preview_token"]
    status, raw = _apply(runtime, owner, first, "route-suite-reuse")
    assert status == 200, raw[:400]
    targets = [
        key for key, item in _register(runtime, owner).items()
        if item["activity"]["status"] == "Not Started"
    ]
    other_plan = dict(
        _plan(runtime, owner),
        preview_limit=7,
        action={"kind": "assign", "assignments": [
            {"field": "name", "operator": "set", "value": "Renamed by a reused key"}
        ]},
    )
    second = _json(_request(runtime, "POST", f"{GC}/preview", body=other_plan, cookie=owner)[1])[
        "preview_token"
    ]
    status, raw = _apply(runtime, owner, second, "route-suite-reuse")
    assert status == 409, raw[:400]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_IDEMPOTENCY_KEY_REUSE"
    for activity_id in targets:
        assert _activity(runtime, owner, activity_id)["name"] != "Renamed by a reused key"


def test_a_moved_row_and_an_aged_token_are_both_refused(runtime, owner) -> None:
    """The preview must describe the values the operator will get, or say nothing."""

    status, raw = _request(
        runtime, "POST", f"{GC}/preview",
        body=_plan(runtime, owner, preview_limit=100), cookie=owner,
    )
    assert status == 200, raw[:600]
    preview = _json(raw)
    token = preview["preview_token"]
    victim = preview["rows"][0]["activity_id"]
    revision = preview["rows"][0]["record_revision"]
    before = _durations(runtime, owner)
    started = _counts(runtime)

    status, raw = _request(
        runtime, "PATCH", f"{P6}/activities/{victim}",
        body={
            "contract_version": "p6-activity-master-api.v1",
            "expected_revision": revision,
            "name": f"Edited while previewed {victim}",
        },
        cookie=owner,
    )
    assert status == 200, raw[:600]

    status, raw = _apply(runtime, owner, token, "route-suite-stale")
    assert status == 409, raw[:600]
    payload = _json(raw)
    assert payload["code"] == "GLOBAL_CHANGE_PREVIEW_STALE", payload
    assert payload["retryable"] is False
    assert payload["details"]["detail"] == victim, payload
    # Not one other row moved, and no run was recorded.
    assert {k: v for k, v in _durations(runtime, owner).items() if k != victim} == {
        k: v for k, v in before.items() if k != victim
    }
    assert _counts(runtime)["global_change_run"] == started["global_change_run"]

    # Age the stored token past its TTL rather than waiting fifteen minutes.
    runtime.connection.execute(
        "UPDATE global_change_preview SET expires_at = '2020-01-01T00:00:00+00:00'"
        " WHERE token = ?",
        (token,),
    )
    runtime.connection.commit()
    status, raw = _apply(runtime, owner, token, "route-suite-expired")
    assert status == 409, raw[:600]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_PREVIEW_EXPIRED"
    assert _counts(runtime)["global_change_run"] == started["global_change_run"]


def test_the_run_global_change_box_is_what_opens_the_command(runtime, owner) -> None:
    """G57530-01 p. 71, committed at p. 491: the box decides the command.

    A fresh account holds the default profile, which does not tick "Run Global
    Change", so the preview is refused with the matrix's own code and the box named.
    Ticking that one box opens preview and apply. Reads were never this box's to
    refuse, which is why the window can still open for the refused account.
    """

    user_id = _create_account(runtime, owner, "gc.runner")
    client = _member_session(runtime, user_id, frozenset({"planner"}))

    status, raw = _request(runtime, "POST", f"{GC}/preview", body=_plan(runtime, owner), cookie=client)
    assert status == 403, raw[:600]
    payload = _json(raw)
    assert payload["code"] == "PRIVILEGE_DENIED", payload
    assert payload["message_key"] == "error.privilege.denied", payload
    assert payload["retryable"] is False
    details = payload["details"]
    assert details["privilege"] == "project.run_global_change", details
    assert details["privilege_label"] == "Run Global Change", details
    assert details["scope"] == "project", details
    assert details["reason"] == "profile-denied", details
    assert details["help_document"] == "G57530-01" and details["help_page"] == 71, details
    assert details["v26_help_document"] == "G57535-02" and details["v26_page"] == 491, details

    status, raw = _request(runtime, "GET", GC, cookie=client)
    assert status == 200, raw[:400]

    denied = _audit_actions(runtime, owner, "privilege.denied")
    event = next((item for item in denied if item["entity_id"] == "project.run_global_change"), None)
    assert event is not None, [item["entity_id"] for item in denied]
    assert str(event["actor_user_id"]) == user_id, event
    assert event["detail"]["v26_page"] == 491, event

    profile_id = _create_profile(
        runtime, owner, name="GC Runner", privileges=["project.run_global_change"]
    )
    _assign_profile(runtime, owner, user_id, profile_id=profile_id)
    status, raw = _request(runtime, "POST", f"{GC}/preview", body=_plan(runtime, owner), cookie=client)
    assert status == 200, raw[:600]
    token = _json(raw)["preview_token"]
    status, raw = _apply(runtime, client, token, "route-suite-box")
    assert status == 200, raw[:600]
    run = _json(raw)
    assert run["actor"] == user_id, run

    # Untick the box: the same live session is refused again, per request.
    _assign_profile(runtime, owner, user_id, profile_id=None)
    status, raw = _request(runtime, "POST", f"{GC}/preview", body=_plan(runtime, owner), cookie=client)
    assert status == 403, raw[:400]
    assert _json(raw)["code"] == "PRIVILEGE_DENIED"

    # The change that account applied is real and stays in the register; only the
    # identity fixture is taken back, which is what the Users window can do (p. 76).
    _delete_profile(runtime, owner, profile_id)
    _delete_account(runtime, owner, user_id)
    assert run["run_id"] in [
        item["run_id"] for item in _json(_request(runtime, "GET", GC, cookie=owner)[1])["runs"]
    ]


def test_a_viewer_and_a_foreign_account_are_refused_differently(runtime, owner) -> None:
    """The contract's refusals, each with its own code.

    ``preview-viewer`` is a seated identity no profile has ever touched, so
    Chapter 8's precedence leaves the coarse role policy to answer — the case the
    contract names ``GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED`` for. An account with no
    membership never reaches a decision about the command at all.
    """

    viewer = runtime.sessions.create(
        DemoUser("preview-viewer", "Viewer", "بازبین", "viewer", frozenset({"viewer"}))
    ).session_id
    status, raw = _request(runtime, "POST", f"{GC}/preview", body=_plan(runtime, owner), cookie=viewer)
    assert status == 403, raw[:600]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED"
    assert _json(raw)["message_key"] == "error.global_change.write"
    # The same account may read the register: the window opens, Apply stays dark.
    status, raw = _request(runtime, "GET", GC, cookie=viewer)
    assert status == 200, raw[:400]
    assert _json(raw)["kind"] == "global_change_run_list"

    outsider = runtime.sessions.create(
        DemoUser(
            "preview-newcomer", "New account (no projects)", "حساب تازه", "newcomer",
            frozenset({"project_admin"}),
        )
    ).session_id
    for method, path, body in (
        ("POST", f"{GC}/preview", _plan(runtime, owner)),
        ("POST", GC, {"contract_version": "p6-global-change-api.v1",
                      "kind": "global_change_apply", "preview_token": "whatever"}),
        ("GET", GC, None),
    ):
        status, raw = _request(runtime, method, path, body=body, cookie=outsider)
        assert status == 403, (method, raw[:400])
        assert _json(raw)["code"] == "AUTHORIZATION_DENIED", (method, raw[:400])

    # A token belongs to the project that minted it; another register cannot spend it.
    status, raw = _request(
        runtime, "POST", f"{GC_OTHER}/preview",
        body=dict(
            PLAN,
            expected_revision=_revision_of(runtime, owner, OTHER_PROJECT),
            preview_limit=5,
        ),
        cookie=owner,
    )
    assert status == 200, raw[:600]
    foreign_token = _json(raw)["preview_token"]
    started = _counts(runtime)
    status, raw = _apply(runtime, owner, foreign_token, "route-suite-cross")
    assert status == 404, raw[:600]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_PREVIEW_UNKNOWN"
    assert _counts(runtime)["global_change_run"] == started["global_change_run"]


def test_no_lifecycle_route_is_shadowed_by_the_mount(runtime, owner) -> None:
    """The additive mount may only add.

    Every path outside its namespace still reaches
    ``ProjectLifecycleHttpRoutes`` — including a sibling under the same ``p6``
    segment and a malformed body on a route the family does not own.
    """

    status, raw = _request(runtime, "GET", "/api/session", cookie=owner)
    assert status == 200, raw[:300]
    assert _json(raw)["user_id"] == OWNER.user_id

    status, raw = _request(runtime, "GET", f"{P6}/activities", cookie=owner)
    assert status == 200 and "activities" in _json(raw)

    status, raw = _request(runtime, "POST", f"{P6}/activities", body={}, cookie=owner)
    assert status == 400, raw[:300]
    assert _json(raw)["code"] == "INVALID_ACTIVITY_ID", raw[:300]

    # Inside the namespace, a verb with no route is answered by this family.
    status, raw = _request(runtime, "GET", f"{GC}/preview", cookie=owner)
    assert status == 405, raw[:300]
    assert _json(raw)["code"] == "METHOD_NOT_ALLOWED"


def test_the_family_is_mounted_by_the_production_composition(runtime) -> None:
    """The tables exist because the composition built the store on the preview
    connection, and the adapter holds the family in ``_extra_routes``. Without
    either, the requests above would be lifecycle 404s rather than the codes
    asserted here."""

    from construction_pm.http.production_composition import _build_global_change_routes

    # Type-aware: global_change_run_order is created by CREATE INDEX, and
    # run_sequence is a column rather than its own table, so the object list is
    # five tables and one index (DDL in global_change_persistence.py).
    #
    # The name-prefix query also sweeps the specifications register, whose DDL
    # runs on the same connection because the composition mounts both families.
    # Its three objects are listed rather than filtered out so this assertion
    # still fails on an object nobody claimed; the register's own shape is
    # asserted against sqlite_master in test_global_change_definition_persistence.py.
    objects = {
        (str(row[0]), str(row[1]))
        for row in runtime.connection.execute(
            "SELECT type, name FROM sqlite_master WHERE name LIKE 'global_change%'"
        )
    }
    assert objects == {
        ("table", "global_change_preview"),
        ("table", "global_change_run"),
        ("table", "global_change_run_entry"),
        ("table", "global_change_idempotency"),
        ("table", "global_change_project_token"),
        ("index", "global_change_run_order"),
        ("table", "global_change_definition"),
        ("index", "global_change_definition_name_uk"),
        ("index", "global_change_definition_updated"),
    }, sorted(objects)

    unwrapped: object = runtime.app
    mounted: list[object] = []
    for _ in range(12):
        extra = getattr(unwrapped, "_extra_routes", None)
        if extra is not None:
            mounted = list(extra)
            break
        unwrapped = (
            getattr(unwrapped, "app", None)
            or getattr(unwrapped, "_app", None)
            or getattr(unwrapped, "child", None)
        )
        if unwrapped is None:
            break
    assert isinstance(mounted[0], GlobalChangeHttpRoutes) if mounted else False, mounted
    assert isinstance(unwrapped, ProjectLifecycleWsgiApp), type(unwrapped)

    # A deployment whose activity store is not the SQLite one gets no window: the
    # routes are absent rather than pretending, and no table is created for it.
    assert _build_global_change_routes(
        activities=None, lifecycle_api=runtime.lifecycle_api, administration_api=None,
        audit_recorder=None, clock=None,
    ) is None
