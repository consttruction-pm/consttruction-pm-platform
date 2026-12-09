"""Transport evidence for ``p6-comparisons.v1`` (CUBI-003).

Two halves, exactly as the leveling-log family does it. The unit half drives
:class:`ComparisonsHttpRoutes` against stub collaborators so the *routing* decisions are
proven without a database: which path this family claims, which it hands back untouched,
which gate answered a write attempt, what immutability looks like on the wire, and that a
refusal never reached the difference engine. The WSGI half mounts the family through
:class:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp` against the real scenario stack,
so the query-string plumbing the window needs (``?group_by=…``, ``?limit=…``) is proven
through the same adapter the deployment runs — that is where a forgotten whitelist rule
turns into a silently ignored filter.

The behaviour of the difference itself is not tested here; that belongs to
``tests/test_comparisons_api.py`` and the composed-app witness. What is proven here is that
this namespace cannot be used to write, apply, or read across a scope boundary.
"""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from urllib.parse import quote

import pytest

from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.comparisons_api import (
    COMPARISONS_CONTRACT,
    DEFAULT_HISTORY_LIMIT,
    HISTORY_LIMIT_MAX,
    ComparisonsError,
    ComparisonsService,
)
from construction_pm.http.comparisons_routes import (
    SESSION_COOKIE,
    ComparisonsHttpRoutes,
    _parse_scope,
)
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.privilege_gates import MODULE_DENIED, route_privilege
from construction_pm.preview.storage import PREVIEW_TENANT_ID
from construction_pm.scenario_diff import GROUP_BY_SUBJECT_AREA, ScenarioDifferenceService
from construction_pm.scenario_repository import RUN_DIFFERENCE

from test_scenario_service import SOURCE, Harness, _seed_source

PROJECT = "R-REFLECT-1"
P6 = f"/api/projects/{PROJECT}/p6"
CMP = f"{P6}/comparisons"
RUN_ID = "diff-t1-R-REFLECT-1-0123456789abcdef"


# ------------------------------------------------------------- the unit half


class _StubService:
    """Records what the router asked for, so "refused before the engine" is provable."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.refusals: list[dict] = []
        self.raise_on: str | None = None

    def _maybe_raise(self, name: str) -> None:
        if self.raise_on == name:
            raise ComparisonsError(
                "COMPARISONS_NOT_A_REFLECTION", f"{name} is a source project", status=409
            )

    def view(self, **kwargs) -> dict:
        self.calls.append(("view", kwargs))
        self._maybe_raise("view")
        return {"contract_version": COMPARISONS_CONTRACT, "kind": "comparisons_view"}

    def record(self, **kwargs) -> dict:
        self.calls.append(("record", kwargs))
        self._maybe_raise("record")
        return {"kind": "comparisons_recorded", "persisted": True, "run": {"run_id": RUN_ID}}

    def latest(self, **kwargs) -> dict:
        self.calls.append(("latest", kwargs))
        return {"kind": "comparisons_latest", "run": {"run_id": RUN_ID}}

    def history(self, **kwargs) -> dict:
        self.calls.append(("history", kwargs))
        return {"kind": "comparisons_history", "runs": [], "count": 0}

    def open_run(self, **kwargs) -> dict:
        self.calls.append(("open_run", kwargs))
        return {"kind": "comparisons_run", "run": {"run_id": kwargs["run_id"]}}

    def catalogue(self) -> dict:
        self.calls.append(("catalogue", {}))
        return {"kind": "comparisons_catalogue", "record_writable": True}

    def refuse_mutation(self, **kwargs) -> None:
        self.refusals.append(kwargs)
        raise ComparisonsError("COMPARISONS_IMMUTABLE", f"{kwargs['action']}", status=409)

    def refuse_apply(self) -> None:
        raise ComparisonsError("COMPARISONS_APPLY_ELSEWHERE", "use scenario/merge", status=405)


class _StubPolicy:
    def __init__(self, *, write: bool = True, read: bool = True) -> None:
        self.write = write
        self.read = read
        self.checked: list[str] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        name = getattr(permission, "name", str(permission))
        self.checked.append(name)
        return self.write if name == "PROJECT_WRITE" else self.read


class _StubAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)

    def actions(self) -> list[str]:
        return [str(event["action"]) for event in self.events]


class _StubContext:
    tenant_id = "t1"
    project_id = PROJECT
    revision = 7

    def authorization_context(self, roles: object) -> AuthorizationContext:
        return AuthorizationContext(
            tenant_id="t1", project_id=PROJECT, user_id="u1", roles=frozenset({"planner"})
        )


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
    def __init__(self, *, module_allowed: bool = True) -> None:
        self.module_allowed = module_allowed
        self.modules: list[dict] = []
        self.routes: list[object] = []

    def module_gate(self, **kwargs):
        from construction_pm.privilege_gates import GateDecision

        self.modules.append(kwargs)
        return GateDecision(
            self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied"
        )

    def mutation_gate(self, auth, *, route):
        from construction_pm.privilege_gates import GateDecision

        self.routes.append(route)
        return GateDecision(True, "profile-granted", route)


def _routes(
    service: _StubService | None = None,
    *,
    policy: _StubPolicy | None = None,
    sessions: _StubSessions | None = None,
    administration: _StubAdministration | None = None,
    audit: _StubAudit | None = None,
) -> tuple[ComparisonsHttpRoutes, _StubService, _StubAudit]:
    stub = service if service is not None else _StubService()
    recorder = audit if audit is not None else _StubAudit()
    routes = ComparisonsHttpRoutes(
        service=stub,  # type: ignore[arg-type]
        sessions=sessions if sessions is not None else _StubSessions(),  # type: ignore[arg-type]
        administration_api=administration,
        authorization_policy=policy if policy is not None else _StubPolicy(),  # type: ignore[arg-type]
        audit_recorder=recorder,
    )
    return routes, stub, recorder


def _call(
    routes: ComparisonsHttpRoutes,
    method: str,
    path: str,
    *,
    session: str | None = "good",
    body: bytes = b"",
) -> tuple[int, dict]:
    response = routes.handle(
        method,
        path,
        cookies={SESSION_COOKIE: session} if session is not None else {},
        body=body,
    )
    assert response is not None
    status, _headers, payload = response
    return status, json.loads(payload)


# -- claiming paths -----------------------------------------------------------


@pytest.mark.parametrize(
    "path, claimed",
    [
        (CMP, True),
        (f"{CMP}/latest", True),
        (f"{CMP}/history", True),
        (f"{CMP}/run/{RUN_ID}", True),
        (f"{CMP}/catalogue", True),
        (f"{CMP}?group_by=subject-area", True),
        (f"{P6}/leveling-log", False),
        (f"{P6}/global-changes", False),
        (f"{P6}/scenario/merge", False),
        (f"/api/projects/{PROJECT}/p6", False),
        ("/api/projects", False),
        (f"/api/projects//{P6.split('/api/projects/')[1]}", False),
    ],
)
def test_the_family_claims_only_its_own_namespace(path: str, claimed: bool) -> None:
    routes, stub, _ = _routes()
    assert routes.owns(path) is claimed
    # An unclaimed path is handed back, not answered: the lifecycle router still owns it.
    assert (routes.handle("GET", path, cookies={SESSION_COOKIE: "good"}) is not None) is claimed


def test_the_scope_helper_never_mistakes_a_tail_for_a_run_id() -> None:
    assert _parse_scope(f"/api/projects/{PROJECT}/p6/comparisons") == (PROJECT, [])
    assert _parse_scope(f"/api/projects/{PROJECT}/p6/comparisons/run/x/y") == (PROJECT, ["run", "x", "y"])
    assert _parse_scope(f"/api/projects/x/p6/comparisons?q=1") == ("x", [])
    assert _parse_scope("/api/projects/x/p6/leveling-log") is None
    assert _parse_scope("/api/projects/x/leveling-log") is None


# -- session and membership ---------------------------------------------------


def test_anonymous_and_expired_sessions_are_told_to_sign_in() -> None:
    """Both cases are 401, not 403: nobody has been identified, so nothing is denied."""

    routes, stub, audit = _routes()

    for session in (None, "expired-session-id"):
        status, payload = _call(routes, "GET", CMP, session=session)
        assert status == 401, (session, payload)
        assert payload["code"] == "SESSION_REQUIRED"
        assert payload["retryable"] is False
        assert payload["contract_version"] == COMPARISONS_CONTRACT

    for method in ("POST", "DELETE"):
        status, payload = _call(routes, method, CMP, session=None)
        assert status == 401, (method, payload)
        assert payload["code"] == "SESSION_REQUIRED"

    assert stub.calls == []
    assert audit.events == []


def test_a_project_the_session_cannot_open_shows_nothing_about_it() -> None:
    routes, stub, audit = _routes(sessions=_StubSessions(openable=False))

    status, payload = _call(routes, "GET", CMP)

    assert status == 403
    # The refusal says only that access was denied: an outsider learns nothing about whether
    # the reflection exists, and the engine was never consulted.
    assert payload["code"] == "AUTHORIZATION_DENIED"
    assert "detail" not in json.dumps(payload)
    assert stub.calls == []
    assert audit.events == []


# -- the module gate ----------------------------------------------------------


def test_a_module_denial_closes_the_whole_window_before_anything_else() -> None:
    """One refused module, not six refused endpoints."""

    administration = _StubAdministration(module_allowed=False)
    routes, stub, audit = _routes(administration=administration)

    for method, path in (
        ("GET", CMP),
        ("GET", f"{CMP}/history"),
        ("GET", f"{CMP}/catalogue"),
        ("POST", CMP),
        ("DELETE", f"{CMP}/run/{RUN_ID}"),
    ):
        status, payload = _call(routes, method, path)
        assert status == 403, (method, path, payload)
        assert payload["code"] == MODULE_DENIED, (method, path, payload)

    assert stub.calls == []
    assert audit.actions().count("module.denied") == 5
    # The gate is asked once per request, with the session's own identity.
    assert [call["user_id"] for call in administration.modules] == ["u1"] * 5


def test_no_privilege_box_was_invented_for_comparison() -> None:
    """v26 has no comparison privilege, so the profile matrix is not consulted here.

    The absence is the finding: ``route_privilege`` yields no route for this namespace, which
    is why the coarse :class:`Permission` decides recording, and the profile gate is never
    asked to invent a rule it does not have.
    """

    for verb in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        assert route_privilege(verb, CMP, b"{}", project_id=PROJECT) is None, verb

    administration = _StubAdministration()
    routes, stub, _ = _routes(administration=administration)
    status, payload = _call(routes, "POST", CMP)

    assert status == 200, payload
    assert [name for name, _ in stub.calls] == ["record"]
    assert administration.routes == []
    assert administration.modules == [
        {"user_id": "u1", "tenant_id": "t1", "roles": frozenset({"planner"})}
    ]


# -- reads --------------------------------------------------------------------


def test_a_read_of_the_window_computes_the_difference_and_banks_nothing() -> None:
    routes, stub, audit = _routes()

    status, payload = _call(routes, "GET", CMP)

    assert status == 200, payload
    assert payload["kind"] == "comparisons_view"
    assert [name for name, _ in stub.calls] == ["view"]
    # Scope comes from the server-side context, never from the request body or query.
    called = stub.calls[0][1]
    assert called["tenant_id"] == "t1"
    assert called["project_id"] == PROJECT
    assert called["actor_user_id"] == "u1"
    assert called["session_id"] == "good"
    assert audit.events == []


def test_the_group_by_query_reaches_the_engine_and_nothing_else_decides_it() -> None:
    """*Group Changes by* is a query parameter; the engine owns its vocabulary.

    The router does not validate the value — it forwards it and the engine's own
    ``SCENARIO_GROUP_BY_UNKNOWN`` becomes ``COMPARISONS_GROUP_BY``. Asserting the exact
    spelling here also pins the wire value against the engine constant, which is
    ``subject_area`` with an underscore.
    """

    routes, stub, _ = _routes()
    status, _payload = _call(routes, "GET", CMP)
    assert status == 200
    assert "group_by" not in stub.calls[0][1]

    routes, stub, _ = _routes()
    status, _payload = _call(routes, "GET", f"{CMP}?group_by={GROUP_BY_SUBJECT_AREA}")
    assert status == 200
    assert stub.calls[0][1]["group_by"] == GROUP_BY_SUBJECT_AREA

    # A value the engine refuses is a 400 with the engine's meaning, not a silent default.
    routes, stub, _ = _routes(service=_BadGroupByService())
    status, payload = _call(routes, "GET", f"{CMP}?group_by=subject-area")
    assert status == 400, payload
    assert payload["code"] == "COMPARISONS_GROUP_BY"
    assert stub.seen == ["subject-area"]


class _BadGroupByService:
    """Stands in for the real service so the *transport* of that refusal is what is tested."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def view(self, *, group_by: str, **_kwargs) -> dict:
        self.seen.append(group_by)
        raise ComparisonsError("COMPARISONS_GROUP_BY", f"unknown banding: {group_by}", status=400)


def test_every_documented_read_tail_maps_to_its_own_service_method() -> None:
    routes, stub, _ = _routes()

    cases = [
        (f"{CMP}/latest", "latest", {}),
        (f"{CMP}/history", "history", {"limit": 50}),
        (f"{CMP}/history?limit=3", "history", {"limit": 3}),
        (f"{CMP}/run/{RUN_ID}", "open_run", {"run_id": RUN_ID}),
        (f"{CMP}/catalogue", "catalogue", {}),
    ]
    for path, method, expected in cases:
        status, payload = _call(routes, "GET", path)
        assert status == 200, (path, payload)
        name, kwargs = stub.calls[-1]
        assert name == method, path
        assert all(kwargs[key] == value for key, value in expected.items()), (path, kwargs)


def test_a_run_id_is_url_decoded_before_the_store_looks_it_up() -> None:
    routes, stub, _ = _routes()

    status, _payload = _call(routes, "GET", f"{CMP}/run/{quote('diff t/1#x', safe='')}")

    assert status == 200
    assert stub.calls[-1][1]["run_id"] == "diff t/1#x"


@pytest.mark.parametrize("path", [f"{CMP}/run", f"{CMP}/run/"])
def test_a_run_request_without_an_id_is_a_bad_request_not_a_miss(path: str) -> None:
    routes, stub, _ = _routes()

    status, payload = _call(routes, "GET", path)

    assert status == 400, payload
    assert payload["code"] == "COMPARISONS_RUN_ID"
    assert stub.calls == []


def test_a_history_limit_is_parsed_here_and_bounded_by_the_service() -> None:
    """The router turns text into an int; the contract decides which ints exist.

    So a non-number is refused before the store is touched, and a number is forwarded
    unchanged — including one the service will refuse. Clamping here would give the window a
    second, quieter limit rule that the API contract does not have.
    """

    routes, stub, _ = _routes()
    status, payload = _call(routes, "GET", f"{CMP}/history?limit=many")
    assert status == 400, payload
    assert payload["code"] == "COMPARISONS_LIMIT"
    assert stub.calls == []

    for raw, expected in (("3", 3), ("0", 0), ("-1", -1), ("9999", 9999)):
        routes, stub, _ = _routes()
        status, _payload = _call(routes, "GET", f"{CMP}/history?limit={raw}")
        assert status == 200, raw
        assert stub.calls[-1][1]["limit"] == expected, raw

    # Absent means the documented default, not an unbounded read.
    routes, stub, _ = _routes()
    _call(routes, "GET", f"{CMP}/history")
    assert stub.calls[-1][1]["limit"] == DEFAULT_HISTORY_LIMIT


def test_a_limit_the_service_refuses_stays_refused_over_http() -> None:
    """The bounds live in one place: :meth:`ComparisonsService.history`."""

    harness, session_id, reflection_id, service = _fixture_service()
    app, _ = _mounted(harness, service, session_id)
    path = f"/api/projects/{reflection_id}/p6/comparisons"
    cookie = f"{SESSION_COOKIE}={session_id}"
    try:
        for raw in ("0", "-1", "201"):
            status, payload = _wsgi_request(
                app, "GET", f"{path}/history", query=f"limit={raw}", cookies=cookie
            )
            assert status == "400 Bad Request", (raw, payload)
            assert payload["code"] == "COMPARISONS_LIMIT", (raw, payload)
    finally:
        harness.close()


def test_an_unknown_tail_in_the_namespace_is_not_a_window_route() -> None:
    routes, stub, _ = _routes()

    status, payload = _call(routes, "GET", f"{CMP}/preview-changes")

    assert status == 405, payload
    assert payload["code"] == "METHOD_NOT_ALLOWED"
    assert stub.calls == []


def test_a_reader_may_read_but_may_not_record() -> None:
    """The split the window depends on: viewers see the grid, owners bank it."""

    routes, stub, audit = _routes(policy=_StubPolicy(write=False))

    status, payload = _call(routes, "GET", CMP)
    assert status == 200, payload

    status, payload = _call(routes, "POST", CMP)
    assert status == 403, payload
    assert payload["code"] == "COMPARISONS_WRITE_NOT_AUTHORIZED"
    assert [name for name, _ in stub.calls] == ["view"]
    assert audit.actions() == ["comparisons.denied"]
    assert audit.events[0]["entity_id"] == "COMPARISONS_WRITE_NOT_AUTHORIZED"
    assert audit.events[0]["project_id"] == PROJECT


def test_a_denied_read_leaves_no_trail_and_no_leak() -> None:
    """A read refusal is the lifecycle's normal answer, not a comparison event."""

    routes, stub, audit = _routes(policy=_StubPolicy(read=False))

    status, payload = _call(routes, "GET", CMP)

    assert status == 403, payload
    assert payload["code"] == "AUTHORIZATION_DENIED"
    assert stub.calls == []
    assert audit.events == []


# -- immutability and apply ---------------------------------------------------


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_a_stored_run_can_be_written_to_only_by_refusal(method: str) -> None:
    """409 with a trail, because the caller had the role and the run is the wall."""

    routes, stub, audit = _routes()

    status, payload = _call(routes, method, f"{CMP}/run/{RUN_ID}")

    assert status == 409, payload
    assert payload["code"] == "COMPARISONS_IMMUTABLE"
    assert payload["retryable"] is False
    assert payload["available_actions"] == []
    assert payload["message_key"] == "error.comparisons.immutable"
    assert stub.refusals == [{"action": method, "target": f"run/{RUN_ID}"}]
    assert audit.actions() == ["comparisons.immutable"]
    assert audit.events[0]["entity_kind"] == "comparisons"
    assert audit.events[0]["entity_id"] == f"run/{RUN_ID}"


def test_a_write_attempt_refused_by_role_is_not_also_audited_as_immutability() -> None:
    routes, stub, audit = _routes(policy=_StubPolicy(write=False))

    status, payload = _call(routes, "DELETE", f"{CMP}/run/{RUN_ID}")

    assert status == 403, payload
    assert payload["code"] == "COMPARISONS_WRITE_NOT_AUTHORIZED"
    # One refusal, one row: the trail says "not allowed", not "not allowed and immutable".
    assert audit.actions() == ["comparisons.denied"]
    assert stub.refusals == []


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_the_bare_namespace_refuses_every_write_but_post(method: str) -> None:
    routes, stub, _ = _routes()

    status, payload = _call(routes, method, CMP)

    if method == "POST":
        assert status == 200, payload
        assert [name for name, _ in stub.calls] == ["record"]
        return
    assert status == 409, payload
    assert payload["code"] == "COMPARISONS_IMMUTABLE"
    assert stub.refusals[-1] == {"action": method, "target": None}


def test_a_post_with_a_tail_is_not_a_second_way_to_record() -> None:
    routes, stub, audit = _routes()

    status, payload = _call(routes, "POST", f"{CMP}/latest")

    assert status == 409, payload
    assert payload["code"] == "COMPARISONS_IMMUTABLE"
    # Recording happens on the bare namespace only, so "POST /latest" cannot fork a run.
    assert [name for name, _ in stub.calls] == []
    assert audit.actions() == ["comparisons.immutable"]


@pytest.mark.parametrize("method", ["HEAD", "OPTIONS"])
def test_a_verb_outside_the_documented_set_is_not_answered_as_a_window(method: str) -> None:
    routes, stub, audit = _routes()

    status, payload = _call(routes, method, CMP)

    assert status == 405, payload
    assert payload["code"] == "METHOD_NOT_ALLOWED"
    assert stub.calls == []
    assert audit.events == []


def test_this_window_does_not_apply_a_difference() -> None:
    """No apply verb exists here; the merge dialog owns that step.

    Proven at the transport level: none of the six documented routes reaches an apply, and
    the service's own refusal is 405 with the merge path named.
    """

    harness, _, _, service = _fixture_service()
    try:
        with pytest.raises(ComparisonsError) as refused:
            service.refuse_apply()
        assert refused.value.status == 405
        assert refused.value.code == "COMPARISONS_APPLY_ELSEWHERE"
        assert "scenario/merge" in refused.value.detail
    finally:
        harness.close()

    routes, stub, _ = _routes()
    for method, path in (
        ("POST", f"{CMP}/apply"),
        ("POST", f"{CMP}/merge"),
        ("PUT", f"{CMP}"),
    ):
        status, payload = _call(routes, method, path)
        assert status == 409, (path, payload)
        assert payload["code"] == "COMPARISONS_IMMUTABLE", (path, payload)
    assert stub.calls == []


# -- the engine's refusals on the wire ---------------------------------------


def test_an_engine_refusal_keeps_its_status_through_the_transport() -> None:
    routes, stub, audit = _routes()
    stub.raise_on = "view"

    status, payload = _call(routes, "GET", CMP)

    assert status == 409, payload
    assert payload["code"] == "COMPARISONS_NOT_A_REFLECTION"
    assert payload["message_key"] == "error.comparisons.not_a_reflection"
    assert payload["retryable"] is False
    # The engine's own explanation travels, so a client can tell a source project from a typo.
    assert "source project" in payload["details"]["detail"]
    assert audit.events == []


def test_a_server_side_failure_is_marked_retryable() -> None:
    routes, _, _ = _routes()
    routes._service = _RaisingService()  # type: ignore[assignment]

    status, payload = _call(routes, "GET", CMP)

    assert status == 500, payload
    assert payload["retryable"] is True
    assert payload["available_actions"] == ["retry"]


class _RaisingService:
    def view(self, **_kwargs) -> dict:
        raise ComparisonsError("COMPARISONS_RUN_WRITE_FAILED", "disk", status=500)

    def __getattr__(self, name: str):
        raise AssertionError(f"unexpected service call: {name}")


# -- the audit recorder must not decide the outcome --------------------------


class _ExplodingAudit:
    def record(self, **_kwargs) -> None:
        raise RuntimeError("audit is down")


def test_a_broken_audit_recorder_never_loses_the_users_read_or_the_refusal() -> None:
    routes, stub, _ = _routes(audit=_ExplodingAudit())  # type: ignore[arg-type]

    status, payload = _call(routes, "GET", CMP)
    assert status == 200, payload
    assert [name for name, _ in stub.calls] == ["view"]

    refused_routes, refused_stub, _ = _routes(audit=_ExplodingAudit())  # type: ignore[arg-type]
    status, payload = _call(refused_routes, "DELETE", f"{CMP}/run/{RUN_ID}")
    assert status == 409, payload
    assert payload["code"] == "COMPARISONS_IMMUTABLE"
    # The refusal came from the service's immutability rule, and no run was written.
    assert refused_stub.refusals == [{"action": "DELETE", "target": f"run/{RUN_ID}"}]
    assert refused_stub.calls == []


# ------------------------------------------------------------- the WSGI half


def _fixture_service() -> tuple[Harness, str, str, ComparisonsService]:
    """A real reflection with a real edit, so the window answers with real data."""

    harness = Harness()
    session_id = harness.sign_in("author-1", ("project_admin",))
    _seed_source(harness, session_id)
    reflection_id = harness.service.create_reflection(
        session_id, SOURCE, now=harness.clock()
    )["scenario"]["project_id"]
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    activity = harness.activities.list(scope)[0]
    harness.activities.save(
        replace(activity, duration_value=Decimal("8")),
        expected_revision=activity.record_revision,
    )
    engine = ScenarioDifferenceService(
        scenarios=harness.scenarios,
        lifecycle=harness.lifecycle,
        wbs=harness.repositories.wbs,
        activities=harness.activities,
        relationships=harness.repositories.relationships,
        clock=harness.clock,
        audit=harness.audit,
    )
    service = ComparisonsService(differences=engine, runs=harness.scenarios, clock=harness.clock)
    return harness, session_id, reflection_id, service


class _LifecycleStub:
    """The lifecycle router this family must not shadow."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []

    def handle(self, method, path, *, cookies, body, headers):
        self.seen.append((method, path))
        return (404, {"Content-Type": "application/json"}, b'{"code":"LIFECYCLE_FALLBACK"}')


def _wsgi_request(app, method: str, path: str, *, query: str = "", cookies: str = ""):
    from io import BytesIO

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": "0",
        "HTTP_COOKIE": cookies,
        "wsgi.input": BytesIO(b""),
    }
    captured: list[str] = []
    chunks = list(app(environ, lambda status, headers: captured.append(status)))
    return captured[0], json.loads(b"".join(chunks))


class _PinnedClock:
    """The router wants ``clock.now()``; the fixture clock is callable.

    Production hands these routes the composition's :class:`Clock`. The harness pins time to
    ``NOW`` so its sessions never expire against the wall clock, so the adapter answers from
    that same moment instead of letting the router ask the real clock and watch the session
    lookup fail for a reason that has nothing to do with this family.
    """

    def __init__(self, clock) -> None:
        self._clock = clock

    def now(self) -> datetime:
        return self._clock()

    def __call__(self) -> datetime:
        return self._clock()


def _mounted(harness: Harness, service: ComparisonsService, session_id: str):
    """The same adapter the composition hands these routes: :class:`ProjectLifecycleAPI`.

    Not the application service — ``get_session``/``open_project().context`` are the API
    facade's, which is what :func:`_build_comparisons_routes` passes as ``lifecycle_api``.
    Mounting the wrong object here would test a shape production never uses.
    """

    from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI

    lifecycle = _LifecycleStub()
    return ProjectLifecycleWsgiApp(
        lifecycle,
        extra_routes=(
            ComparisonsHttpRoutes(
                service=service,
                sessions=ProjectLifecycleAPI(harness.lifecycle),
                audit_recorder=harness.audit,
                clock=_PinnedClock(harness.clock),
            ),
        ),
    ), lifecycle


def test_the_wsgi_adapter_routes_the_family_before_the_lifecycle_router() -> None:
    harness, session_id, reflection_id, service = _fixture_service()
    app, lifecycle = _mounted(harness, service, session_id)
    path = f"/api/projects/{reflection_id}/p6/comparisons"
    cookie = f"{SESSION_COOKIE}={session_id}"
    try:
        status, payload = _wsgi_request(app, "GET", path, cookies=cookie)
        assert status == "200 OK", payload
        assert payload["kind"] == "comparisons_view"
        assert payload["persisted"] is False
        # The real grid: one changed activity, with the Help columns.
        row = payload["result"]["groups"][0]["rows"][0]
        assert row["help_status"] == "Updated"
        field = next(item for item in row["fields"] if item["field"] == "duration_value")
        assert (field["value_before_merging"], field["value_after_merging"]) == ("10", "8")
        # Nothing fell through to the lifecycle router: this family answers its own paths.
        assert lifecycle.seen == []

        # Nothing is banked by reading, and the tail says so.
        status, payload = _wsgi_request(app, "GET", f"{path}/latest", cookies=cookie)
        assert status == "404 Not Found", payload
        assert payload["code"] == "COMPARISONS_RUN_NOT_FOUND"

        # Query strings survive the adapter's whitelist. Without the rule in
        # ``http/wsgi.py`` these would silently be ignored, which no unit test can see: the
        # banding would stay on ``activity`` and the page size would stay at the default.
        status, payload = _wsgi_request(
            app, "GET", path, query=f"group_by={GROUP_BY_SUBJECT_AREA}", cookies=cookie
        )
        assert status == "200 OK", payload
        band = payload["result"]["groups"][0]
        assert band["group_by"] == GROUP_BY_SUBJECT_AREA
        # Grouped by subject area, the band is the *Activities* subject, not an activity id.
        assert band["band"] == "Activities"
        # The two bannings do not share a shape, and the window has to know it: a
        # subject-area band has no ``band_label`` and is **not** itself merge-selectable
        # (helping a user see the group, not choose it), while its rows still are. Assuming
        # the activity shape here would render an empty header and a dead checkbox.
        assert "band_label" not in band
        assert band["merge_selectable"] is False
        assert [row["merge_selectable"] for row in band["rows"]] == [True]

        # The engine's own ``selection`` block is a merge-dialog instruction, not an echo of
        # the request: it says what the dialog pre-marks, so it does not change with banding.
        assert payload["result"]["selection"]["mode"] == "activity"

        status, payload = _wsgi_request(
            app, "GET", f"{path}/history", query="limit=1", cookies=cookie
        )
        assert status == "200 OK", payload
        assert payload["limit"] == 1

        # And a lifecycle path is still the lifecycle's to answer.
        status, payload = _wsgi_request(app, "GET", f"/api/projects/{reflection_id}/p6/leveling-log")
        assert payload["code"] == "LIFECYCLE_FALLBACK"

        status, payload = _wsgi_request(app, "POST", path)
        assert status == "401 Unauthorized", payload
        assert payload["code"] == "SESSION_REQUIRED"
    finally:
        harness.close()


def test_recording_then_reopening_over_http_returns_the_banked_difference() -> None:
    harness, session_id, reflection_id, service = _fixture_service()
    app, _ = _mounted(harness, service, session_id)
    path = f"/api/projects/{reflection_id}/p6/comparisons"
    cookie = f"{SESSION_COOKIE}={session_id}"
    try:
        status, recorded = _wsgi_request(app, "POST", path, cookies=cookie)
        assert status == "200 OK", recorded
        assert recorded["persisted"] is True
        run_id = recorded["run"]["run_id"]
        assert run_id.startswith(f"diff-")
        assert recorded["run"]["kind"] == RUN_DIFFERENCE

        status, listing = _wsgi_request(app, "GET", f"{path}/history", cookies=cookie)
        assert status == "200 OK", listing
        assert [row["run_id"] for row in listing["runs"]] == [run_id]

        status, latest = _wsgi_request(app, "GET", f"{path}/latest", cookies=cookie)
        assert status == "200 OK", latest
        assert latest["run"]["run_id"] == run_id
        assert latest["run"]["result_hash"] == recorded["run"]["result_hash"]

        status, document = _wsgi_request(app, "GET", f"{path}/run/{run_id}", cookies=cookie)
        assert status == "200 OK", document
        assert document["run"]["run_id"] == run_id
        assert document["result"]["sources"]["compared"]["project_id"] == reflection_id

        # The window cannot be used to change what it stored.
        status, refused = _wsgi_request(app, "DELETE", f"{path}/run/{run_id}", cookies=cookie)
        assert status == "409 Conflict", refused
        assert refused["code"] == "COMPARISONS_IMMUTABLE"

        status, still_there = _wsgi_request(app, "GET", f"{path}/run/{run_id}", cookies=cookie)
        assert status == "200 OK", still_there
    finally:
        harness.close()
