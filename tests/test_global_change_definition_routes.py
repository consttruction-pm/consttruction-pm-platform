"""Route-layer evidence for the saved Global Change specifications register.

The unit half drives :class:`GlobalChangeDefinitionHttpRoutes` and the WSGI adapter
against stub collaborators, so the transport decisions -- which path this family
claims, which it hands back untouched, which gate answers first, what an error
envelope looks like -- are proven without a database. Nothing here evaluates a
statement: that is the engine's job and it is covered by
``tests/test_global_change_definition_api.py``.

Permission basis (Administration Guide G57530-01 Ch.8, committed inside G57535-02):
"Run Global Change option" (chunk 491) owns this register's writes, and "Edit Global
Change Definitions option ... create, modify, and remove Global Change specifications
available to all users" (chunk 482) owns the audience. The register routes through the
same ``route_privilege`` table, so these tests assert against the real table rather than
a copy of it.

The rule this family is written to prove is the one in the module docstring: the
register cannot change an activity row. There is no apply handler to reach, and the
run-plan handler only hands back the v1 requests -- so every call below that would
mutate data lands on ``/p6/global-changes`` instead, which the mount does not own.
"""

from __future__ import annotations

import json

import pytest

from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.application.authorization import Permission
from construction_pm.global_change_api import GlobalChangeError
from construction_pm.http.global_change_definition_routes import (
    GLOBAL_CHANGE_DEFINITION_NAMESPACE,
    GlobalChangeDefinitionHttpRoutes,
    _parse_scope,
)
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.privilege_gates import (
    GateDecision,
    PRIVILEGE_DENIED,
    MODULE_DENIED,
    route_privilege,
)

PROJECT = "p1"
GCD = f"/api/projects/{PROJECT}/p6/{GLOBAL_CHANGE_DEFINITION_NAMESPACE}"
CONTRACT = "p6-global-change-definitions.v1"

DOCUMENT = {
    "contract_version": CONTRACT,
    "kind": "global_change_definition_document",
    "name": "Delay sweep",
    "subject": "activities",
    "available_to": "current-user",
    "statements": [
        {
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
        }
    ],
    "revision": 1,
}


# ------------------------------------------------------------- the stub frame


class _StubPolicy:
    def __init__(self, *, read: bool = True, write: bool = True) -> None:
        self.read = read
        self.write = write
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        return self.read if permission is Permission.PROJECT_READ else self.write


class _StubService:
    """Records every call, so "refused before the service" is proven not claimed."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.raise_on: tuple[str, GlobalChangeError] | None = None

    def _record(self, name: str, kwargs: dict) -> dict:
        self.calls.append((name, kwargs))
        if self.raise_on and self.raise_on[0] == name:
            raise self.raise_on[1]
        return {"kind": name, "definitions": [], "plan_id": "gcp-0001"}

    def catalogue(self) -> dict:
        self.calls.append(("catalogue", {}))
        return {"kind": "global_change_definition_catalogue", "subjects": ["activities"]}

    def list_definitions(self, **kwargs):
        return self._record("list_definitions", kwargs)

    def save_definition(self, **kwargs):
        return self._record("save_definition", kwargs)

    def open_definition(self, **kwargs):
        return self._record("open_definition", kwargs)

    def update_definition(self, **kwargs):
        return self._record("update_definition", kwargs)

    def copy_definition(self, **kwargs):
        return self._record("copy_definition", kwargs)

    def set_availability(self, **kwargs):
        return self._record("set_availability", kwargs)

    def run_plan(self, **kwargs):
        return self._record("run_plan", kwargs)

    def delete_definition(self, **kwargs):
        return self._record("delete_definition", kwargs)

    def record_run(self, **kwargs):
        return self._record("record_run", kwargs)

    def names(self) -> list[str]:
        return [name for name, _ in self.calls]

    def kwargs(self, name: str) -> dict:
        return next(kwargs for called, kwargs in self.calls if called == name)


class _StubAuth:
    def __init__(self, tenant_id="t1", project_id="p1", roles=frozenset({"planner"})) -> None:
        self.tenant_id = tenant_id
        self.project_id = project_id
        self.user_id = "u1"
        self.roles = roles


class _StubContext:
    def __init__(self, auth: _StubAuth) -> None:
        self.tenant_id = auth.tenant_id
        self.project_id = auth.project_id
        self._auth = auth

    def authorization_context(self, roles: object) -> _StubAuth:
        return self._auth


class _StubSessions:
    def __init__(self, *, auth: _StubAuth | None = None, open_error: bool = False) -> None:
        self.auth = auth or _StubAuth()
        self.open_error = open_error

    def get_session(self, session_id: str, *, now: object):
        if session_id != "good":
            raise SessionError("SESSION_NOT_FOUND")
        return _StubSessionView(self.auth)

    def open_project(self, session_id: str, project_id: str, *, now: object):
        if self.open_error:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND")
        return _StubOpenedView(_StubContext(self.auth))


class _StubSessionView:
    def __init__(self, auth: _StubAuth) -> None:
        self.user_id = auth.user_id
        self.tenant_id = auth.tenant_id
        self.roles = auth.roles


class _StubOpenedView:
    def __init__(self, context: _StubContext) -> None:
        self.context = context


class _StubAdministration:
    """The administration API surface the router consults, with scripted answers."""

    def __init__(self, *, module_allowed=True, mutation: GateDecision | None = None) -> None:
        self.module_allowed = module_allowed
        self.mutation = mutation
        self.module_calls: list[dict] = []
        self.route_keys: list[str | None] = []

    def module_gate(self, *, user_id: str, tenant_id: str, roles) -> GateDecision:
        self.module_calls.append({"user_id": user_id, "tenant_id": tenant_id})
        return GateDecision(allowed=self.module_allowed, reason="module-denied")

    def mutation_gate(self, auth, *, route) -> GateDecision:
        self.route_keys.append(None if route is None else route.key)
        if self.mutation is not None:
            return self.mutation
        return GateDecision(allowed=True, reason="allowed", route=route)


class _StubAudit:
    def __init__(self, *, fail: bool = False) -> None:
        self.rows: list[dict] = []
        self.fail = fail

    def record(self, **kwargs) -> None:
        if self.fail:
            raise RuntimeError("audit store is down")
        self.rows.append(kwargs)

    def actions(self) -> list[str]:
        return [row["action"] for row in self.rows]


def _build(
    *,
    service: _StubService | None = None,
    policy: _StubPolicy | None = None,
    administration: _StubAdministration | None = None,
    audit: _StubAudit | None = None,
    sessions: _StubSessions | None = None,
):
    service = service or _StubService()
    routes = GlobalChangeDefinitionHttpRoutes(
        service=service,
        sessions=sessions or _StubSessions(),
        administration_api=administration,
        authorization_policy=policy or _StubPolicy(),
        audit_recorder=audit if audit is not None else _StubAudit(),
    )
    return routes, service


def _call(routes, verb, path, *, body=None, cookies=None, headers=None):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    return routes.handle(
        verb,
        path,
        cookies={"cp_session": "good"} if cookies is None else cookies,
        body=payload,
        headers=headers or {},
    )


def _result(response) -> dict:
    status, headers, body = response
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    return status, json.loads(body.decode("utf-8"))


# ------------------------------------------------------------ the routing half


def test_namespace_is_claimed_in_full_not_by_prefix():
    """``global-changes`` is a different family; a router answering for both would
    let one request be claimed by two mounts."""

    assert _parse_scope(f"{GCD}") == (PROJECT, [])
    assert _parse_scope(f"{GCD}/gcd-1/run-plan") == (PROJECT, ["gcd-1", "run-plan"])
    assert _parse_scope(f"/api/projects/{PROJECT}/p6/global-changes") is None
    assert _parse_scope(f"/api/projects/{PROJECT}/p6/global-changes/GCH-1") is None
    # A namespace that merely starts the same way is not this family either.
    assert _parse_scope(f"{GCD}-extra") is None
    assert _parse_scope(f"/api/projects/{PROJECT}/global-change-definitions") is None
    assert _parse_scope("/api/organization/global-change-definitions") is None


def test_owns_agrees_with_handle_for_every_foreign_path():
    routes, service = _build()
    foreign = f"/api/projects/{PROJECT}/p6/global-changes"
    assert routes.owns(foreign) is False
    assert routes.handle("GET", foreign, cookies={"cp_session": "good"}) is None
    assert service.names() == []


def test_query_string_survives_the_wsgi_adapter():
    """The list page and the delete guard both read ``?limit=``/``?revision=`` from
    the query string, which ``PATH_INFO`` alone does not carry."""

    seen: list[str] = []

    class _Capture:
        def owns(self, path: str) -> bool:
            return GLOBAL_CHANGE_DEFINITION_NAMESPACE in path

        def handle(self, method, path, *, cookies, body, headers):
            seen.append(path)
            return (200, {"Content-Type": "application/json"}, b"{}")

    app = ProjectLifecycleWsgiApp(
        _LifecycleStub(), extra_routes=[_Capture()]
    )
    started: list[str] = []

    def start_response(status, headers):
        started.append(status)

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": GCD,
        "QUERY_STRING": "limit=5",
        "CONTENT_LENGTH": "0",
        "HTTP_COOKIE": "cp_session=good",
        "wsgi.input": _Body(b""),
    }
    app(environ, start_response)
    assert started == ["200 OK"]
    assert seen == [f"{GCD}?limit=5"]


class _LifecycleStub:
    def handle(self, method, path, *, cookies, body, headers):
        raise AssertionError(f"the lifecycle router must not see {path}")


class _Body:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self, size: int) -> bytes:
        chunk, self._data = self._data[:size], self._data[size:]
        return chunk


# ------------------------------------------------------------- the session half


@pytest.mark.parametrize(
    "cookies",
    [{}, {"cp_session": "expired"}, {"cp_session": ""}],
    ids=["absent", "unknown", "empty"],
)
def test_anonymous_and_expired_sessions_are_refused_before_any_data(cookies):
    routes, service = _build()
    status, payload = _result(_call(routes, "GET", GCD, cookies=cookies))
    assert (status, payload["code"]) == (401, "SESSION_REQUIRED")
    assert service.names() == []


def test_a_project_the_caller_cannot_open_says_nothing_about_its_register():
    routes, service = _build(sessions=_StubSessions(open_error=True))
    status, payload = _result(_call(routes, "GET", GCD))
    assert (status, payload["code"]) == (403, "AUTHORIZATION_DENIED")
    assert service.names() == []


def test_a_context_outside_the_resolved_scope_is_refused():
    """The authorization context must belong to the project it was opened for; one
    that names another tenant is refused before any row is read."""

    class _MismatchedContext:
        tenant_id = "other-tenant"
        project_id = "p1"

        def authorization_context(self, roles: object) -> _StubAuth:
            return _StubAuth(tenant_id="t1", project_id="p1")

    class _MismatchedSessions(_StubSessions):
        def open_project(self, session_id, project_id, *, now):
            return _StubOpenedView(_MismatchedContext())

    routes, service = _build(sessions=_MismatchedSessions())
    status, payload = _result(_call(routes, "GET", GCD))
    assert (status, payload["code"], payload["message_key"]) == (
        403,
        "CROSS_SCOPE_ACCESS",
        "error.authorization.denied",
    )
    assert service.names() == []


# -------------------------------------------------------------- the verb table


def test_get_list_and_get_catalogue_reach_the_service():
    routes, service = _build()
    status, _ = _result(_call(routes, "GET", f"{GCD}?limit=20"))
    assert status == 200
    assert service.kwargs("list_definitions")["limit"] == 20
    assert service.kwargs("list_definitions")["actor_id"] == "u1"
    status, payload = _result(_call(routes, "GET", f"{GCD}/catalogue"))
    assert status == 200 and payload["subjects"] == ["activities"]


def test_reads_ask_the_role_policy_for_read_only():
    policy = _StubPolicy(read=True, write=False)
    routes, _ = _build(policy=policy)
    assert _result(_call(routes, "GET", GCD))[0] == 200
    assert policy.checked == [Permission.PROJECT_READ]


def test_a_reader_without_project_read_cannot_list_the_register():
    routes, service = _build(policy=_StubPolicy(read=False))
    status, payload = _result(_call(routes, "GET", GCD))
    assert (status, payload["code"]) == (403, "AUTHORIZATION_DENIED")
    assert service.names() == []


@pytest.mark.parametrize(
    "query,expected",
    [("", 50), ("limit=5", 5), ("limit=200", 200), ("limit=0", 400),
     ("limit=201", 400), ("limit=abc", 400), ("limit=-3", 400)],
    ids=["default", "small", "max", "zero", "over", "text", "negative"],
)
def test_list_limit_defaults_and_bounds(query, expected):
    routes, service = _build()
    status, payload = _result(_call(routes, "GET", f"{GCD}?{query}" if query else GCD))
    if expected == 400:
        assert (status, payload["code"], payload["details"]["field"]) == (
            400,
            "GLOBAL_CHANGE_VALUE_INVALID",
            "limit",
        )
    else:
        assert status == 200
        assert service.kwargs("list_definitions")["limit"] == expected


@pytest.mark.parametrize(
    "verb,path,expected_status",
    [
        ("PUT", GCD, 405),
        ("DELETE", GCD, 405),
        ("POST", f"{GCD}/catalogue", 405),
        ("PUT", f"{GCD}/catalogue", 405),
        ("POST", f"{GCD}/gcd-1", 405),
        ("GET", f"{GCD}/gcd-1/copy", 405),
        ("GET", f"{GCD}/gcd-1/run-plan", 405),
        ("POST", f"{GCD}/gcd-1/unknown", 405),
        ("GET", f"{GCD}/gcd-1/statements/0", 405),
    ],
)
def test_verbs_the_family_does_not_offer_are_refused(verb, path, expected_status):
    routes, service = _build()
    status, payload = _result(_call(routes, verb, path, body=dict(DOCUMENT)))
    assert (status, payload["code"]) == (expected_status, "METHOD_NOT_ALLOWED")
    assert service.names() == []


def test_a_statement_level_route_does_not_exist_by_design():
    """Order is semantics, so a reorder is one PUT with a reordered list -- there is
    no move verb that could half-apply."""

    routes, service = _build()
    assert routes.owns(f"{GCD}/gcd-1/statements/0") is True
    status, _ = _result(_call(routes, "PATCH", f"{GCD}/gcd-1/statements/0", body=DOCUMENT))
    assert status == 405
    assert service.names() == []


def test_no_export_or_import_route_is_mounted():
    for tail in ("export", "import", "gcd-1/export", "gcd-1/import"):
        assert _parse_scope(f"{GCD}/{tail}") is not None
    routes, service = _build()
    status, _ = _result(_call(routes, "POST", f"{GCD}/gcd-1/export", body=DOCUMENT))
    assert status == 405
    status, _ = _result(_call(routes, "POST", f"{GCD}/import", body=DOCUMENT))
    assert status == 405
    assert service.names() == []


def test_register_never_applies():
    """No apply handler exists here; the v1 routes own token state and revision
    checks, so the register cannot touch an activity row by construction."""

    routes, service = _build()
    for tail in ("gcd-1/apply", "apply", "gcd-1/run"):
        assert _parse_scope(f"{GCD}/{tail}") is not None
        status, payload = _result(_call(routes, "POST", f"{GCD}/{tail}", body=DOCUMENT))
        assert (status, payload["code"]) == (405, "METHOD_NOT_ALLOWED")
    assert service.names() == []


# --------------------------------------------------------- the document frame


@pytest.mark.parametrize(
    "mutate,code",
    [
        ({"contract_version": "p6-global-change-definitions.v0"},
         "GLOBAL_CHANGE_DEFINITION_CONTRACT_VERSION_UNSUPPORTED"),
        ({"kind": "global_change_plan"}, "GLOBAL_CHANGE_DEFINITION_KIND_REQUIRED"),
        ({"kind": "global_change_definition_copy"}, "GLOBAL_CHANGE_DEFINITION_KIND_REQUIRED"),
    ],
    ids=["old-version", "engine-kind", "wrong-family-kind"],
)
def test_a_body_of_the_wrong_contract_is_refused_before_the_service(mutate, code):
    routes, service = _build()
    body = {**DOCUMENT, **mutate}
    status, payload = _result(_call(routes, "POST", GCD, body=body))
    assert (status, payload["code"]) == (400, code)
    assert service.names() == []


def test_a_body_that_names_no_contract_is_refused_rather_than_assumed():
    """The v1 preview route requires ``contract_version`` for the same reason: a
    register that guessed which contract a stale tab meant could store a document its
    own reader cannot rebuild."""

    routes, service = _build()
    body = {key: value for key, value in DOCUMENT.items() if key != "contract_version"}
    status, payload = _result(_call(routes, "POST", GCD, body=body))
    assert (status, payload["code"]) == (
        400,
        "GLOBAL_CHANGE_DEFINITION_CONTRACT_VERSION_UNSUPPORTED",
    )
    assert service.names() == []


@pytest.mark.parametrize("body", [b"not json", b'["a"]', b"{", b"17"],
                        ids=["text", "array", "truncated", "scalar"])
def test_a_body_that_is_not_a_json_object_is_refused(body: bytes):
    routes, service = _build()
    response = routes.handle("POST", GCD, cookies={"cp_session": "good"}, body=body, headers={})
    status, payload = _result(response)
    assert (status, payload["code"]) == (400, "REQUEST_BODY_INVALID")
    assert service.names() == []


def test_create_sends_the_document_and_reports_the_new_row_as_created():
    routes, service = _build()
    status, payload = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert status == 201 and payload["kind"] == "save_definition"
    kwargs = service.kwargs("save_definition")
    assert kwargs["document"]["name"] == "Delay sweep"
    assert kwargs["tenant_id"] == "t1" and kwargs["project_id"] == "p1"


def test_the_envelope_this_boundary_defined_never_reaches_the_document():
    """``kind``, ``contract_version``, ``definition_id`` and ``revision`` are the
    request's own words. The validator's unknown-field rule refuses them, so a route
    that forwarded its own envelope would refuse the request it defines."""

    routes, service = _build()
    _result(_call(routes, "POST", GCD, body=DOCUMENT))
    _result(_call(routes, "PUT", f"{GCD}/gcd-1", body=DOCUMENT))
    for name in ("save_definition", "update_definition"):
        sent = service.kwargs(name)["document"]
        assert "kind" not in sent, sent
        assert "contract_version" not in sent, sent
        assert "definition_id" not in sent, sent
        assert "revision" not in sent, sent
        assert set(sent) <= {"name", "subject", "statements", "available_to", "shared_with"}


def test_update_treats_the_path_as_authoritative_over_the_body():
    routes, service = _build()
    body = {**DOCUMENT, "definition_id": "gcd-other"}
    status, payload = _result(_call(routes, "PUT", f"{GCD}/gcd-1", body=body))
    assert (status, payload["code"]) == (400, "GLOBAL_CHANGE_DEFINITION_ID_MISMATCH")
    assert service.names() == []
    status, _ = _result(_call(routes, "PUT", f"{GCD}/gcd-1", body={**DOCUMENT, "definition_id": "gcd-1"}))
    assert status == 200
    assert service.kwargs("update_definition")["definition_id"] == "gcd-1"
    assert "definition_id" not in service.kwargs("update_definition")["document"]


@pytest.mark.parametrize(
    "field,expected",
    [
        ({"omit_revision": True}, "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED"),
        ({"revision": 0}, "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED"),
        ({"revision": "2"}, "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED"),
        ({"revision": True}, "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED"),
    ],
    ids=["absent", "zero", "text", "boolean"],
)
def test_a_write_needs_the_revision_the_window_says_it_read(field, expected):
    """A specification row is created at revision 1, so 0 is not a value any caller
    can legitimately hold -- unlike the tracking-layout register."""

    routes, service = _build()
    body = {key: value for key, value in DOCUMENT.items() if not field.get("omit_revision") or key != "revision"}
    body.update({key: value for key, value in field.items() if key != "omit_revision"})
    status, payload = _result(_call(routes, "PUT", f"{GCD}/gcd-1", body=body))
    assert (status, payload["code"]) == (400, expected)
    assert service.names() == []


def test_delete_requires_the_revision_from_either_the_body_or_the_query():
    routes, service = _build()
    status, payload = _result(_call(routes, "DELETE", f"{GCD}/gcd-1"))
    assert (status, payload["code"]) == (400, "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED")
    assert service.names() == []

    status, _ = _result(_call(routes, "DELETE", f"{GCD}/gcd-1?revision=2"))
    assert status == 200
    assert service.kwargs("delete_definition")["expected_revision"] == 2

    status, payload = _result(_call(routes, "DELETE", f"{GCD}/gcd-1?revision=recent"))
    assert (status, payload["code"]) == (400, "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED")


def test_a_body_revision_wins_over_a_stale_query_revision():
    routes, service = _build()
    status, _ = _result(_call(routes, "DELETE", f"{GCD}/gcd-1?revision=1", body={"revision": 4}))
    assert status == 200
    assert service.kwargs("delete_definition")["expected_revision"] == 4


def test_copy_needs_a_name_and_returns_created():
    routes, service = _build()
    body = {"contract_version": CONTRACT, "kind": "global_change_definition_copy", "name": "  "}
    status, payload = _result(_call(routes, "POST", f"{GCD}/gcd-1/copy", body=body))
    assert (status, payload["code"]) == (400, "GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED")
    assert payload["details"]["field"] == "name"
    status, _ = _result(
        _call(routes, "POST", f"{GCD}/gcd-1/copy", body={**body, "name": "Delay sweep 2"})
    )
    assert status == 201
    assert service.kwargs("copy_definition")["name"] == "Delay sweep 2"


def test_a_drive_reports_its_own_outcome_as_created():
    """``run-record`` is the register's only write of a run fact, and it writes the
    association to the central audit rather than to a receipt table of its own."""

    routes, service = _build()
    body = {
        "contract_version": CONTRACT,
        "kind": "global_change_definition_run_record",
        "plan_id": "gcp-1234abcd",
        "statement_count": 2,
        "results": [
            {"position": 0, "status": "applied", "run_id": "GCH-1"},
            {"position": 1, "status": "failed", "run_id": None},
        ],
    }
    status, payload = _result(_call(routes, "POST", f"{GCD}/gcd-1/run-record", body=body))
    assert status == 201
    kwargs = service.kwargs("record_run")
    assert kwargs["plan_id"] == "gcp-1234abcd"
    assert kwargs["statement_count"] == 2
    assert [item["status"] for item in kwargs["results"]] == ["applied", "failed"]

    status, payload = _result(
        _call(routes, "POST", f"{GCD}/gcd-1/run-record",
              body={**body, "statement_count": "two"})
    )
    assert (status, payload["code"]) == (400, "GLOBAL_CHANGE_VALUE_INVALID")

    status, _ = _result(_call(routes, "GET", f"{GCD}/gcd-1/run-record"))
    assert status == 405


def test_availability_and_run_plan_use_their_own_kinds():
    routes, service = _build()
    availability = {
        "contract_version": CONTRACT,
        "kind": "global_change_definition_availability",
        "available_to": "all-users",
        "revision": 1,
    }
    status, _ = _result(_call(routes, "POST", f"{GCD}/gcd-1/availability", body=availability))
    assert status == 200
    kwargs = service.kwargs("set_availability")
    assert kwargs["available_to"] == "all-users" and kwargs["shared_with"] is None

    run_plan = {
        "contract_version": CONTRACT,
        "kind": "global_change_definition_run_plan",
        "revision": 3,
    }
    status, payload = _result(_call(routes, "POST", f"{GCD}/gcd-1/run-plan", body=run_plan))
    assert status == 200 and payload["plan_id"] == "gcp-0001"
    assert service.kwargs("run_plan")["expected_revision"] == 3


def test_run_plan_caps_the_preview_limit_at_the_engines_bound():
    routes, service = _build()
    base = {"contract_version": CONTRACT, "kind": "global_change_definition_run_plan", "revision": 1}
    _result(_call(routes, "POST", f"{GCD}/gcd-1/run-plan", body=base))
    assert service.kwargs("run_plan")["preview_limit"] == 100
    service.calls.clear()
    _result(_call(routes, "POST", f"{GCD}/gcd-1/run-plan", body={**base, "preview_limit": 5_000}))
    assert service.kwargs("run_plan")["preview_limit"] == 100
    service.calls.clear()
    _result(_call(routes, "POST", f"{GCD}/gcd-1/run-plan", body={**base, "preview_limit": 5}))
    assert service.kwargs("run_plan")["preview_limit"] == 5
    status, payload = _result(
        _call(routes, "POST", f"{GCD}/gcd-1/run-plan", body={**base, "preview_limit": True})
    )
    assert (status, payload["code"]) == (400, "GLOBAL_CHANGE_VALUE_INVALID")


# ---------------------------------------------------------------- the gates


def test_module_access_is_answered_before_the_register_or_the_project():
    administration = _StubAdministration(module_allowed=False)
    routes, service = _build(administration=administration, policy=_StubPolicy(write=False))
    status, payload = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert status == 403 and payload["code"] == MODULE_DENIED
    assert payload["message_key"] == "error.module.denied"
    assert payload["details"]["module"] == "engineering"
    # A denied module is refused before any privilege is looked up.
    assert administration.route_keys == []
    assert service.names() == []


def test_an_assigned_profile_outranks_the_coarse_role():
    """Chapter 8 precedence: a viewer whose profile grants "Run Global Change" may
    save a specification, so the matrix answer is the whole answer."""

    administration = _StubAdministration(mutation=GateDecision(allowed=True, reason="allowed"))
    routes, service = _build(administration=administration, policy=_StubPolicy(write=False))
    status, _ = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert status == 201
    assert administration.route_keys == ["project.run_global_change"]
    assert service.names() == ["save_definition"]


def test_a_profile_that_denies_the_command_reports_the_privilege_denial():
    route = route_privilege("POST", GCD, b"{}", project_id=PROJECT)
    administration = _StubAdministration(
        mutation=GateDecision(allowed=False, reason="profile-denied", route=route)
    )
    audit = _StubAudit()
    routes, service = _build(administration=administration, audit=audit)
    status, payload = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert status == 403 and payload["code"] == PRIVILEGE_DENIED
    assert payload["message_key"] == "error.privilege.denied"
    assert payload["details"]["privilege"] == "project.run_global_change"
    assert service.names() == []
    assert audit.rows[0]["action"] == "privilege.denied"
    assert audit.rows[0]["entity_kind"] == "security"


def test_a_coarse_role_denial_uses_the_registers_own_code():
    administration = _StubAdministration(
        mutation=GateDecision(allowed=False, reason="role-denied",
                              route=route_privilege("POST", GCD, b"{}", project_id=PROJECT))
    )
    audit = _StubAudit()
    routes, service = _build(administration=administration, audit=audit)
    status, payload = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert (status, payload["code"], payload["message_key"]) == (
        403,
        "GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED",
        "error.global_change_definition.write",
    )
    assert service.names() == []
    assert audit.rows[0]["entity_id"] == "GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED"


def test_without_a_matrix_the_coarse_role_alone_answers():
    routes, service = _build(policy=_StubPolicy(write=False))
    status, payload = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert (status, payload["code"]) == (403, "GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED")
    assert service.names() == []


def test_an_audience_write_asks_the_global_box_instead_of_the_run_box():
    """Chunk 482: "Edit Global Change Definitions" owns what makes a specification
    everybody's business; chunk 491's run box owns everything else here."""

    administration = _StubAdministration()
    routes, service = _build(administration=administration)
    everybody = {**DOCUMENT, "available_to": "all-users"}
    _result(_call(routes, "POST", GCD, body=everybody))
    assert administration.route_keys == ["global.edit_global_change_definitions"]

    administration.route_keys.clear()
    _result(_call(routes, "POST", f"{GCD}/gcd-1/availability",
                  body={"contract_version": CONTRACT,
                        "kind": "global_change_definition_availability",
                        "available_to": "current-user", "revision": 1}))
    assert administration.route_keys == ["global.edit_global_change_definitions"]

    administration.route_keys.clear()
    _result(_call(routes, "POST", f"{GCD}/gcd-1/run-plan",
                  body={"contract_version": CONTRACT,
                        "kind": "global_change_definition_run_plan",
                        "revision": 1, "available_to": "all-users"}))
    # A run-plan merely mentions an audience; it does not store one.
    assert administration.route_keys == ["project.run_global_change"]


def test_the_registers_all_users_hook_is_only_a_fallback_for_a_missing_matrix():
    """With the matrix wired, handing the service a second opinion would be a
    different opinion -- the coarse role, not the profile."""

    administration = _StubAdministration()
    routes, service = _build(administration=administration)
    _result(_call(routes, "POST", GCD, body={**DOCUMENT, "available_to": "all-users"}))
    assert service.kwargs("save_definition")["all_users_allowed"] is None


def test_without_a_matrix_project_write_is_not_a_claim_on_every_account():
    routes, service = _build(policy=_StubPolicy(write=True))
    status, _ = _result(_call(routes, "POST", GCD, body={**DOCUMENT, "available_to": "all-users"}))
    assert status == 201
    hook = service.kwargs("save_definition")["all_users_allowed"]
    assert callable(hook) and hook() is False

    owner = _build(sessions=_StubSessions(auth=_StubAuth(roles=frozenset({"global_admin"}))))
    routes_owner, service_owner = owner
    status, _ = _result(_call(routes_owner, "POST", GCD, body={**DOCUMENT, "available_to": "all-users"}))
    assert status == 201
    assert service_owner.kwargs("save_definition")["all_users_allowed"]() is True


# ------------------------------------------------------------ error plumbing


def test_an_engine_code_keeps_the_engines_message_key():
    """A bad statement inside a specification is the engine's diagnosis; its
    translation must stay in one place."""

    service = _StubService()
    service.raise_on = ("save_definition", GlobalChangeError("GLOBAL_CHANGE_FIELD_UNSUPPORTED", 400, "budget"))
    routes, _ = _build(service=service)
    status, payload = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert status == 400
    assert payload["code"] == "GLOBAL_CHANGE_FIELD_UNSUPPORTED"
    assert payload["message_key"] == "error.global_change.field_unsupported"
    assert payload["details"]["detail"] == "budget"


def test_a_registers_own_code_uses_the_registers_key():
    service = _StubService()
    service.raise_on = (
        "update_definition",
        GlobalChangeError("GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT", 409, "gcd-1"),
    )
    routes, _ = _build(service=service)
    status, payload = _result(_call(routes, "PUT", f"{GCD}/gcd-1", body=DOCUMENT))
    assert status == 409
    assert payload["message_key"] == "error.global_change_definition.revision_conflict"


def test_the_error_envelope_is_the_one_the_frontend_already_renders():
    service = _StubService()
    service.raise_on = ("delete_definition", GlobalChangeError("DEFINITION_GONE", 500, "boom"))
    routes, _ = _build(service=service)
    status, payload = _result(_call(routes, "DELETE", f"{GCD}/gcd-1?revision=1"))
    assert status == 500
    assert payload == {
        "code": "DEFINITION_GONE",
        "retryable": True,
        "message_key": "error.request.invalid",
        "available_actions": ["retry"],
        "contract_version": CONTRACT,
        "details": {"detail": "boom"},
    }


def test_a_refusal_without_a_detail_carries_no_details_key():
    routes, _ = _build(policy=_StubPolicy(write=False))
    _, payload = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert "details" not in payload
    assert payload["retryable"] is False and payload["available_actions"] == []


def test_a_rejected_write_is_audited_as_rejected_and_a_denied_one_as_denied():
    audit = _StubAudit()
    service = _StubService()
    service.raise_on = ("save_definition", GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG", 400, "x"))
    routes, _ = _build(audit=audit, service=service)
    status, _ = _result(_call(routes, "POST", GCD, body=DOCUMENT))
    assert status == 400
    assert audit.actions() == ["global_change.definition.rejected"]
    assert audit.rows[0]["entity_id"] == "GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG"


def test_issuing_a_run_plan_is_audited_with_what_it_issued():
    audit = _StubAudit()
    routes, service = _build(audit=audit)
    _result(_call(routes, "POST", f"{GCD}/gcd-1/run-plan",
                  body={"contract_version": CONTRACT,
                        "kind": "global_change_definition_run_plan", "revision": 2}))
    assert audit.actions() == ["global_change.definition.plan_issued"]
    row = audit.rows[0]
    assert row["entity_kind"] == "global_change_definition"
    assert row["entity_id"] == "gcp-0001"
    assert row["detail"] == {"definition_id": "gcd-1", "statement_count": 0, "project_revision": 2}


def test_an_audit_outage_never_fails_the_request():
    routes, service = _build(audit=_StubAudit(fail=True))
    status, _ = _result(_call(routes, "POST", f"{GCD}/gcd-1/run-plan",
                              body={"contract_version": CONTRACT,
                                    "kind": "global_change_definition_run_plan", "revision": 1}))
    assert status == 200
    assert service.names() == ["run_plan"]


def test_head_and_options_are_not_supported_by_this_family():
    routes, service = _build()
    for verb in ("HEAD", "OPTIONS", "TRACE"):
        status, payload = _result(_call(routes, verb, GCD, body=DOCUMENT))
        assert (status, payload["code"]) == (405, "METHOD_NOT_ALLOWED")
    assert service.names() == []
