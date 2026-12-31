"""Route-layer evidence for ``p6-leveling-log.v1`` (SCH-005).

Two halves, as the tracking-layout suite does it. The unit half drives
:class:`LevelingLogHttpRoutes` against stub collaborators so the *transport* decisions
are proven without a database: which path this family claims, which it hands back
untouched, which gate answered a write attempt, and what immutability looks like on the
wire. The WSGI half mounts the family through
:class:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp` with the real register and a
real SQLite file, so the query-string plumbing the window uses (``?verdict=…&limit=…``)
is proven through the same adapter the deployment runs -- and that mounting this family
cannot shadow a lifecycle route.

Help basis: G57535-02 Ch.6 -- index 301 (printed "Page 39 of 61": "Mark the **Log to
File** checkbox to record your leveling results in a log file") and index 302 (printed
"Page 40 of 61": an assignment that fails leveling "is noted in the leveling report").
Permission basis: Admin > Project > "Level Resources option" (G57530-01 p.69, committed
inside G57535-02 at p.489), asserted against the real gate table rather than a stub.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from urllib.parse import quote

import pytest

import construction_pm.http.leveling_log_routes as routes_module
from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.leveling_log_routes import LevelingLogHttpRoutes, _parse_scope
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.leveling_log import (
    LEVELING_LOG_CONTRACT,
    LevelingLogError,
    RunIdentity,
    leveling_log_from_run,
)
from construction_pm.leveling_log_api import LevelingLogService, log_id_for
from construction_pm.leveling_log_persistence import SQLiteLevelingLogStore
from construction_pm.privilege_gates import (
    GATE_RULES,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    WRITE_METHODS,
    GateDecision,
    denial_detail,
    route_privilege,
)
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.resource_leveling import (
    BackwardLevelingActivity,
    LevelingActivity,
    LevelingShift,
    OverAllocation,
    ResourceCapacity,
    ResourceDemand,
    ResourceLevelingOptions,
)
from datetime import date
from decimal import Decimal

PROJECT = "P-1"
P6 = f"/api/projects/{PROJECT}/p6"
LL = f"{P6}/leveling-log"
RUN = "7" * 64
HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)


# ------------------------------------------------------------- the unit half


class _StubPolicy:
    def __init__(self, *, write: bool = True, read: bool = True) -> None:
        self.write = write
        self.read = read
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        name = getattr(permission, "name", str(permission))
        return self.write if name == "PROJECT_WRITE" else self.read


class _StubService:
    """Records the calls the router made, so "refused before the register" is proven."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.refusals: list[dict] = []

    def catalogue(self) -> dict:
        self.calls.append(("catalogue", {}))
        return {"kind": "leveling_log_catalogue", "verdicts": [], "client_writable": False}

    def list_logs(self, **kwargs) -> dict:
        self.calls.append(("list_logs", kwargs))
        return {"kind": "leveling_log_list", "logs": [{"log_id": "ll-1"}]}

    def open_log(self, **kwargs) -> dict:
        self.calls.append(("open_log", kwargs))
        return {"kind": "leveling_log_document", "log": {"log_id": kwargs["log_id"]}}

    def open_run_log(self, **kwargs) -> dict:
        self.calls.append(("open_run_log", kwargs))
        return {"kind": "leveling_log_document", "log": {"log_id": "ll-run"}}

    def export_log(self, **kwargs) -> dict:
        self.calls.append(("export_log", kwargs))
        return {
            "kind": "leveling_log_exchange",
            "format": "cubi-leveling-log.v1",
            "content_sha256": "c" * 64,
        }

    def refuse_mutation(self, **kwargs) -> None:
        self.refusals.append(kwargs)
        raise LevelingLogError(
            "LEVELING_LOG_IMMUTABLE",
            f"{kwargs['action']}:{kwargs.get('target')}",
            status=409,
        )


class _StubAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)


class _StubContext:
    """A real authorization context, so the WSGI half exercises the real policy."""

    tenant_id = "t1"
    project_id = PROJECT
    revision = 7

    def authorization_context(self, roles: object) -> AuthorizationContext:
        return AuthorizationContext(
            tenant_id="t1",
            project_id=PROJECT,
            user_id="u1",
            roles=frozenset({"planner"}),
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
    def __init__(
        self, *, module_allowed: bool = True, mutation_allowed: bool = True, reason: str = "profile-granted"
    ) -> None:
        self.module_allowed = module_allowed
        self.mutation_allowed = mutation_allowed
        self.reason = reason
        self.routes: list[object] = []
        self.modules: list[dict] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(
            self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied"
        )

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
    write_allowed: bool = True,
    read_allowed: bool = True,
    sessions: _StubSessions | None = None,
    administration_api: _StubAdministration | None = None,
    audit: _StubAudit | None = None,
) -> tuple[LevelingLogHttpRoutes, _StubService, _StubAudit]:
    stub_service = service or _StubService()
    stub_audit = audit or _StubAudit()
    return (
        LevelingLogHttpRoutes(
            service=stub_service,
            sessions=sessions or _StubSessions(),
            administration_api=administration_api,
            authorization_policy=_StubPolicy(write=write_allowed, read=read_allowed),
            audit_recorder=stub_audit,
        ),
        stub_service,
        stub_audit,
    )


def _call(routes, method: str, path: str, *, cookies=None, body: dict | None = None):
    return routes.handle(
        method,
        path,
        cookies={"cp_session": "good"} if cookies is None else cookies,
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
    from construction_pm import leveling_log as model_module
    from construction_pm import leveling_log_api as service_module
    from construction_pm import leveling_log_persistence as store_module

    for module in (routes_module, model_module, service_module, store_module):
        resolved = Path(module.__file__).resolve()
        assert resolved.is_relative_to(repository), resolved


@pytest.mark.parametrize(
    "path, claimed",
    [
        (LL, True),
        (f"{LL}?verdict=feasible", True),
        (f"{LL}/ll-{'1' * 16}", True),
        (f"{LL}/ll-{'1' * 16}/export", True),
        (f"{LL}/catalogue", True),
        (f"{LL}/by-run/{RUN}", True),
        (f"/api/projects/{PROJECT}/p6/global-changes", False),
        (f"/api/projects/{PROJECT}/p6/tracking-layouts", False),
        (f"/api/projects/{PROJECT}/p6", False),
        ("/api/projects", False),
        ("/api/v1/schedule/query", False),
    ],
)
def test_the_family_claims_its_own_namespace_and_nothing_else(path, claimed):
    routes, _, _ = _unit_routes()
    assert routes.owns(path) is claimed
    if not claimed:
        assert routes.handle("GET", path, cookies={"cp_session": "good"}) is None


@pytest.mark.parametrize(
    "path, tail",
    [
        (LL, []),
        (f"{LL}/catalogue", ["catalogue"]),
        (f"{LL}/by-run/{RUN}", ["by-run", RUN]),
        (f"{LL}/ll-abc", ["ll-abc"]),
        (f"{LL}/ll-abc/export", ["ll-abc", "export"]),
    ],
)
def test_the_route_table_matches_the_documented_surface(path, tail):
    assert _parse_scope(path) == (PROJECT, tail)


#: Every request the browser makes is assembled in apps/web/src/workspace-level-resources.ts
#: from the base the Level Resources catalogue publishes (`leveling_log_base_path`,
#: src/construction_pm/level_resources.py:195), never from a reassembled namespace -- that
#: second spelling was divergence D3. The strings below are what that builder emits for a
#: project whose published base is ``LL``, so a route rename or a builder edit that lets the
#: two drift apart fails here instead of in the panel.
CLIENT_BUILT_REQUESTS = [
    (LL, "list_logs"),
    (f"{LL}?verdict=over-allocated", "list_logs"),
    (f"{LL}?verdict=feasible&limit=20", "list_logs"),
    (f"{LL}/catalogue", "catalogue"),
    (f"{LL}/by-run/{RUN}", "open_run_log"),
    (f"{LL}/ll-abc", "open_log"),
    (f"{LL}/ll-abc/export", "export_log"),
]


@pytest.mark.parametrize("path, service_call", CLIENT_BUILT_REQUESTS)
def test_the_paths_the_client_builds_are_the_paths_this_router_answers(path, service_call):
    routes, service, _ = _unit_routes()
    response = _call(routes, "GET", path)
    assert response is not None, path
    assert response[0] == 200, path
    assert service.calls[-1][0] == service_call


def test_the_published_base_is_the_one_the_client_parser_accepts():
    """``publishedLevelingLogBase`` only keeps a base ending in this family's namespace.

    The client refuses anything else rather than guessing, so the suffix the server publishes
    and the suffix the client trusts have to be the same string. The published value itself is
    pinned in tests/test_level_resources.py:427.
    """

    from construction_pm.http.leveling_log_routes import LEVELING_LOG_NAMESPACE

    assert LEVELING_LOG_NAMESPACE == "leveling-log"
    assert LL.endswith(f"/p6/{LEVELING_LOG_NAMESPACE}")


def test_an_escaped_identifier_cannot_reach_a_deeper_route():
    """The client escapes each identifier with ``encodeURIComponent``.

    A smuggled slash stays inside one path segment, so it cannot climb out of this family or
    land on the ``/export`` sub-route. The router unquotes it into a single (impossible)
    identifier, and the read is scoped to the session's tenant and project either way.
    """

    routes, service, _ = _unit_routes()
    smuggled = f"{LL}/ll%2F..%2F..%2Fother%2Fexport"
    assert _parse_scope(smuggled) == (PROJECT, ["ll%2F..%2F..%2Fother%2Fexport"])
    assert _call(routes, "GET", smuggled)[0] == 200
    name, kwargs = service.calls[-1]
    assert name == "open_log"
    assert kwargs["log_id"] == "ll/../../other/export"
    assert (kwargs["tenant_id"], kwargs["project_id"]) == ("t1", PROJECT)


def test_anonymous_and_unknown_project_requests_say_nothing_about_the_register():
    routes, service, _ = _unit_routes()
    status, _, body = _call(routes, "GET", LL, cookies={})
    assert (status, json.loads(body)["code"]) == (401, "SESSION_REQUIRED")
    assert service.calls == []

    status, _, body = _call(routes, "GET", LL, cookies={"cp_session": "expired"})
    assert (status, json.loads(body)["code"]) == (401, "SESSION_REQUIRED")

    routes, service, _ = _unit_routes(sessions=_StubSessions(openable=False))
    status, _, body = _call(routes, "GET", LL)
    assert (status, json.loads(body)["code"]) == (403, "AUTHORIZATION_DENIED")
    assert service.calls == []


def test_a_read_needs_the_ordinary_project_read_and_no_privilege_box():
    routes, service, audit = _unit_routes(read_allowed=False)
    status, _, body = _call(routes, "GET", LL)
    assert (status, json.loads(body)["code"]) == (403, "AUTHORIZATION_DENIED")
    assert service.calls == [] and audit.events == []


def test_the_list_route_forwards_the_scope_filter_and_page_size():
    routes, service, _ = _unit_routes()
    response = _call(routes, "GET", f"{LL}?verdict=over-allocated&limit=5")
    assert response[0] == 200
    assert _payload(response)["kind"] == "leveling_log_list"
    name, kwargs = service.calls[-1]
    assert name == "list_logs"
    assert kwargs == {
        "tenant_id": "t1",
        "project_id": PROJECT,
        "actor_user_id": "u1",
        "verdict": "over-allocated",
        "limit": 5,
    }


def test_a_default_page_needs_no_query_string():
    routes, service, _ = _unit_routes()
    assert _call(routes, "GET", LL)[0] == 200
    assert service.calls[-1][1]["limit"] == 50
    assert service.calls[-1][1]["verdict"] is None


@pytest.mark.parametrize("query", ["limit=0", "limit=-3", "limit=201", "limit=many"])
def test_a_page_size_that_cannot_be_a_page_is_refused_before_the_register(query):
    routes, service, _ = _unit_routes()
    status, _, body = _call(routes, "GET", f"{LL}?{query}")
    assert status == 400
    assert json.loads(body)["code"] == "LEVELING_LOG_LIMIT"
    assert json.loads(body)["message_key"] == "error.leveling_log.limit"
    assert service.calls == []


def test_open_export_and_by_run_each_answer_their_own_document():
    routes, service, _ = _unit_routes()
    log_id = "ll-" + "a" * 16

    assert _call(routes, "GET", f"{LL}/{log_id}")[0] == 200
    assert service.calls[-1] == (
        "open_log",
        {"tenant_id": "t1", "project_id": PROJECT, "actor_user_id": "u1", "log_id": log_id},
    )

    assert _payload(_call(routes, "GET", f"{LL}/{log_id}/export"))["content_sha256"] == "c" * 64
    assert service.calls[-1][0] == "export_log"

    assert _call(routes, "GET", f"{LL}/by-run/{RUN}")[0] == 200
    assert service.calls[-1][1]["calculation_run_identity"] == RUN

    assert _payload(_call(routes, "GET", f"{LL}/catalogue"))["kind"] == "leveling_log_catalogue"


def test_a_run_identity_has_to_be_a_run_identity():
    routes, service, _ = _unit_routes()
    status, _, body = _call(routes, "GET", f"{LL}/by-run/")
    assert (status, json.loads(body)["code"]) == (400, "LEVELING_LOG_RUN_ID")
    assert service.calls == []
    # A percent-encoded identity is decoded before the register sees it, so the window
    # can pass the hex string it read out of a calculation payload verbatim.
    _call(routes, "GET", f"{LL}/by-run/{quote(RUN)}")
    assert service.calls[-1][1]["calculation_run_identity"] == RUN

    # A blank one is refused rather than answered with somebody else's log.
    connection = sqlite3.connect(":memory:")
    store = SQLiteLevelingLogStore(connection)
    store.initialize()
    real = LevelingLogHttpRoutes(
        service=LevelingLogService(store=store), sessions=_StubSessions()
    )
    status, _, body = _call(real, "GET", f"{LL}/by-run/{quote('   ')}")
    assert (status, json.loads(body)["code"]) == (400, "LEVELING_LOG_RUN_ID")
    status, _, body = _call(real, "GET", f"{LL}/by-run/{'0' * 64}")
    assert (status, json.loads(body)["code"]) == (404, "LEVELING_LOG_NOT_FOUND")
    connection.close()


def test_a_service_refusal_keeps_its_status_and_gets_a_message_key():
    class _Refusing(_StubService):
        def open_log(self, **kwargs):
            raise LevelingLogError("LEVELING_LOG_NOT_FOUND", kwargs["log_id"], status=404)

        def list_logs(self, **kwargs):
            raise LevelingLogError("LEVELING_LOG_VERDICT_FILTER", "balanced")

    routes, _, _ = _unit_routes(_Refusing())
    status, _, body = _call(routes, "GET", f"{LL}/ll-{('a' * 16)}")
    assert (status, json.loads(body)["code"]) == (404, "LEVELING_LOG_NOT_FOUND")
    assert json.loads(body)["message_key"] == "error.leveling_log.not_found"
    assert json.loads(body)["details"]["detail"] == "ll-" + "a" * 16

    status, _, body = _call(routes, "GET", f"{LL}?verdict=balanced")
    assert (status, json.loads(body)["code"]) == (400, "LEVELING_LOG_VERDICT_FILTER")
    assert json.loads(body)["available_actions"] == []
    assert json.loads(body)["contract_version"] == LEVELING_LOG_CONTRACT


# ---------------------------------------------------------------- the gates


@pytest.mark.parametrize("verb", ["POST", "PUT", "PATCH", "DELETE"])
def test_a_write_passes_the_box_then_meets_the_register(verb):
    """No create endpoint exists, and a permitted writer is still refused.

    The order is the point: the operator is told the truth about the register
    (immutability), not told they lack a privilege they do have.
    """

    administration = _StubAdministration(mutation_allowed=True)
    routes, service, audit = _unit_routes(administration_api=administration)
    path = f"{LL}/ll-{('b' * 16)}" if verb in {"PUT", "PATCH", "DELETE"} else LL
    status, _, body = _call(routes, verb, path, body={})
    assert status == 409
    assert json.loads(body)["code"] == "LEVELING_LOG_IMMUTABLE"
    assert json.loads(body)["message_key"] == "error.leveling_log.immutable"
    assert administration.routes, "the box was never consulted"
    assert service.refusals[0]["action"] == verb
    assert audit.events == [
        {
            "tenant_id": "t1",
            "project_id": PROJECT,
            "actor_user_id": "u1",
            "action": "leveling_log.immutable",
            "entity_kind": "leveling_log",
            "entity_id": (None if verb == "POST" else path.rsplit("/", 1)[-1]),
            "detail": None,
        }
    ]


def test_a_profile_that_denies_level_resources_is_answered_before_the_register():
    administration = _StubAdministration(mutation_allowed=False, reason="profile-denied")
    routes, service, audit = _unit_routes(administration_api=administration)
    status, _, body = _call(routes, "POST", LL, body={})
    assert status == 403
    assert json.loads(body)["code"] == PRIVILEGE_DENIED
    details = json.loads(body)["details"]
    assert details["privilege"] == "project.level_resources"
    assert details["help_document"] == "G57530-01"
    assert details["help_page"] == 69
    assert details["v26_help_document"] == "G57535-02"
    assert details["v26_page"] == 489
    assert service.refusals == []
    assert audit.events[0]["action"] == "privilege.denied"


def test_a_role_only_writer_is_told_the_privilege_is_missing_not_the_log_frozen():
    administration = _StubAdministration(mutation_allowed=False, reason="legacy-role-bridge")
    routes, service, audit = _unit_routes(administration_api=administration)
    status, _, body = _call(routes, "DELETE", f"{LL}/ll-{('c' * 16)}")
    assert (status, json.loads(body)["code"]) == (403, "LEVELING_LOG_WRITE_NOT_AUTHORIZED")
    assert json.loads(body)["message_key"] == "error.leveling_log.write_not_authorized"
    assert service.refusals == []
    assert audit.events[0]["entity_id"] == "LEVELING_LOG_WRITE_NOT_AUTHORIZED"


def test_without_an_administration_surface_the_role_bridge_decides():
    routes, service, audit = _unit_routes(write_allowed=False)
    status, _, body = _call(routes, "POST", LL, body={})
    assert (status, json.loads(body)["code"]) == (403, "LEVELING_LOG_WRITE_NOT_AUTHORIZED")
    assert service.refusals == [] and audit.events[0]["action"] == "leveling_log.denied"

    routes, service, _ = _unit_routes(write_allowed=True)
    status, _, body = _call(routes, "POST", LL, body={})
    assert (status, json.loads(body)["code"]) == (409, "LEVELING_LOG_IMMUTABLE")


def test_a_module_gate_denial_closes_the_namespace_for_reads_too():
    administration = _StubAdministration(module_allowed=False)
    routes, service, audit = _unit_routes(administration_api=administration)
    status, _, body = _call(routes, "GET", LL)
    assert (status, json.loads(body)["code"]) == (403, MODULE_DENIED)
    assert service.calls == []
    assert audit.events[0]["action"] == "module.denied"


def test_the_level_resources_box_is_the_real_gate_for_this_namespace():
    """The stub administration surface proves the router asks; this proves what it asks.

    ``route_privilege`` is the product's own table, so the citation below is read out of
    the committed help text instead of being trusted from the constant.
    """

    route = route_privilege("POST", LL, b"{}", project_id=PROJECT)
    assert route is not None
    assert route.key == "project.level_resources"
    assert route.help_page == 69
    assert route.v26_page == 489
    detail = dict(denial_detail(GateDecision(False, "profile-denied", route)))
    assert detail["help_document"] == "G57530-01"
    assert detail["v26_help_document"] == "G57535-02"
    assert detail["route"] == route.route
    rule = next(rule for rule in GATE_RULES if rule.namespace == "leveling-log")
    assert rule.key == "project.level_resources"
    assert rule.methods == frozenset(WRITE_METHODS)
    text = HELP_TEXT.read_text(encoding="utf-8", errors="replace")
    page = text.split("\f")[489 - 1]
    assert "Level Resources option" in page, page[:200]
    assert "Determines whether" in page, page[:200]
    assert "level resources" in page.lower()


def test_an_unsupported_method_inside_the_namespace_is_not_a_refusal_of_the_register():
    routes, service, _ = _unit_routes()
    status, _, body = _call(routes, "HEAD", f"{LL}/ll-{('d' * 16)}/export/extra")
    assert (status, json.loads(body)["code"]) == (405, "METHOD_NOT_ALLOWED")
    assert service.refusals == []


# ---------------------------------------------------------------- the wire


def _fixture():
    connection = sqlite3.connect(":memory:")
    store = SQLiteLevelingLogStore(connection)
    store.initialize()
    audits: list[dict] = []

    class _Audit:
        def record(self, **kwargs):
            audits.append(kwargs)

    service = LevelingLogService(store=store, audit_recorder=_Audit())
    rows = (
        LevelingActivity(
            activity_id="A",
            start=date(2026, 10, 19),
            finish=date(2026, 10, 19),
            total_float=4,
            resource_demands=(ResourceDemand("R-1", date(2026, 10, 19), Decimal("8")),),
        ),
        LevelingActivity(
            activity_id="B",
            start=date(2026, 10, 19),
            finish=date(2026, 10, 19),
            total_float=2,
            resource_demands=(ResourceDemand("R-1", date(2026, 10, 19), Decimal("8")),),
        ),
    )
    leveling_input = SchedulerLevelingInput(
        forward_activities=rows,
        backward_activities=tuple(
            BackwardLevelingActivity(
                activity_id=row.activity_id,
                early_start=row.start,
                early_finish=row.finish,
                late_start=row.start,
                late_finish=row.finish,
                resource_demands=row.resource_demands,
                total_float=row.total_float,
            )
            for row in rows
        ),
        capacities=(
            ResourceCapacity("R-1", date(2026, 10, 19), Decimal("8"), "RC-1", "v1", "b" * 64),
            ResourceCapacity("R-1", date(2026, 10, 20), Decimal("8"), "RC-1", "v1", "b" * 64),
        ),
        options=ResourceLevelingOptions(level_all_resources=True),
    )
    service.record_run(
        tenant_id="t1",
        project_id=PROJECT,
        actor_user_id="u1",
        run=RunIdentity(
            snapshot_id="S-WIRE",
            snapshot_hash="a" * 64,
            calculation_identity="calc-wire",
            calculation_run_identity=RUN,
            project_revision=7,
            mode="DATE_BASED",
        ),
        leveling_input=leveling_input,
        forward_shifts=(
            LevelingShift("B", 1, date(2026, 10, 20), date(2026, 10, 20), 1, 1),
        ),
        conflicts_before=(
            OverAllocation(
                "R-1", date(2026, 10, 19), Decimal("16"), Decimal("8"), Decimal("8"), Decimal("8")
            ),
        ),
    )
    return connection, service, audits


class _LifecycleStub:
    """The lifecycle router the WSGI app falls back to; it must never see this family."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []

    def handle(self, method, path, *, cookies, body, headers):
        self.seen.append((method, path))
        return (404, {"Content-Type": "application/json"}, b'{"code":"LIFECYCLE_FALLBACK"}')


def _request(app, method: str, path: str, *, query: str = "", cookies="cp_session=good"):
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
    return captured[0], json.loads(b"".join(chunks)), environ


def test_the_wsgi_adapter_routes_the_family_before_the_lifecycle_router():
    connection, service, _ = _fixture()
    lifecycle = _LifecycleStub()
    app = ProjectLifecycleWsgiApp(
        lifecycle, extra_routes=(LevelingLogHttpRoutes(service=service, sessions=_StubSessions()),)
    )
    try:
        status, payload, _ = _request(app, "GET", LL, query="verdict=feasible&limit=3")
        assert status == "200 OK", payload
        assert payload["kind"] == "leveling_log_list"
        # The query string reached the family: a verdict filter and a page size, not a dump.
        assert [entry["verdict"] for entry in payload["logs"]] == ["feasible"]
        assert lifecycle.seen == []

        status, payload, _ = _request(app, "GET", LL, query="verdict=nope")
        assert status == "400 Bad Request", status
        assert payload["code"] == "LEVELING_LOG_VERDICT_FILTER", payload
        # A vocabulary the contract does not have cannot become a filter, even by URL.
        assert payload["details"]["detail"] == "nope"
        # Cross-scope reads are refused by the register's own scope check, not by luck:
        # the lifecycle router still answers every path it answered before this family
        # was mounted.
        status, payload, _ = _request(app, "GET", "/api/projects/P-1/p6/global-changes")
        assert payload["code"] == "LIFECYCLE_FALLBACK"
        status, payload, _ = _request(app, "POST", LL, cookies="")
        assert payload["code"] == "SESSION_REQUIRED"
    finally:
        connection.close()


def test_a_written_log_survives_the_http_boundary_byte_for_byte():
    """The document the register stored is the document the window reads."""

    connection, service, _ = _fixture()
    app = ProjectLifecycleWsgiApp(
        _LifecycleStub(),
        extra_routes=(LevelingLogHttpRoutes(service=service, sessions=_StubSessions()),),
    )
    log_id = log_id_for(tenant_id="t1", project_id=PROJECT, calculation_run_identity=RUN)
    try:
        status, listing, _ = _request(app, "GET", LL)
        assert status == "200 OK"
        assert [entry["log_id"] for entry in listing["logs"]] == [log_id]

        status, opened, _ = _request(app, "GET", f"{LL}/{log_id}")
        assert status == "200 OK"
        assert opened["log"]["moves"] == [
            {
                "activity_id": "B",
                "direction": "forward",
                "shift_working_days": 1,
                "new_start": "2026-10-20",
                "new_finish": "2026-10-20",
                "consumed_float": 1,
                "remaining_float": 1,
                "advanced_days": None,
            }
        ]
        assert opened["summary"]["conflict_count"] == 1
        assert opened["log"]["run"]["calculation_run_identity"] == RUN
        # Scope columns stay server-side.
        assert "tenant_id" not in json.dumps(opened["log"])
        assert '"logged_by"' not in json.dumps(opened["log"])

        status, by_run, _ = _request(app, "GET", f"{LL}/by-run/{RUN}")
        assert status == "200 OK" and by_run["log"]["log_id"] == log_id

        status, exported, _ = _request(app, "GET", f"{LL}/{log_id}/export")
        assert status == "200 OK"
        assert exported["format"] == "cubi-leveling-log.v1"
        assert len(exported["content_sha256"]) == 64
        assert exported["log"]["log_id"] == log_id

        status, refused, _ = _request(app, "PUT", f"{LL}/{log_id}", query="")
        assert status == "409 Conflict", refused
        assert refused["code"] == "LEVELING_LOG_IMMUTABLE"
        assert refused["retryable"] is False
    finally:
        connection.close()


def test_a_project_that_never_ran_leveling_reads_an_empty_register():
    connection = sqlite3.connect(":memory:")
    store = SQLiteLevelingLogStore(connection)
    store.initialize()
    service = LevelingLogService(store=store)
    routes = LevelingLogHttpRoutes(service=service, sessions=_StubSessions())
    response = _call(routes, "GET", "/api/projects/P-OTHER/p6/leveling-log")
    assert response[0] == 200
    payload = json.loads(response[2])
    assert payload["logs"] == []
    assert payload["verdicts"] == ["feasible", "over-allocated", "no-capacity-data"]
    assert payload["limit_max"] == 200
    connection.close()
