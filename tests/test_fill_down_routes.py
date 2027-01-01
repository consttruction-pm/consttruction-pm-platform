"""Transport evidence for Edit > Fill Down's door (Help v26 K033, F-14).

Line 4 recorded this row as F-14 with two observations, both of which are measured rather than
argued here: the canonical path answered ``404``, and the envelope was not the house envelope. Both
were true of the stub that stood on ``fill_down_routes.py`` on main, and each had a separate cause -
the ``owns`` shape (the family never received the served request at all, so the lifecycle router
answered it) and a ``{"error", "message"}`` body beside a ``501`` that no engine could ever have
replaced, because the ``return`` sat inside the ``try`` whose ``except`` clauses it made unreachable.

The legs below are the door's, not the arithmetic's. ``tests/test_activity_fill_down_api.py`` drives
the real SQLite repositories for the per-row revisions, the rollback and the tenant boundary; this
suite drives :class:`FillDownHttpRoutes` with stub collaborators so each transport decision is
attributable, plus a WSGI half through the same adapter the deployment runs, because that is where
the 404 actually happened.

Box basis, read out of the catalogue rather than assumed: "Add/Edit Activities Except Relationships"
is G57530-01 Ch.8's box for editing activity table cells (committed at v26 p.492,
``project.add_edit_activities_except_relationships``). ``GATE_RULES`` carries no rule for a
``fill-down`` namespace - measured below - so the route asks
:func:`construction_pm.privilege_gates.companion_privilege` for that box instead of leaving the
command gated by nothing but the coarse role. That is the same instrument dissolve uses for the
delete half it also performs (``dissolve_routes.py:371-373``), and it means this unit changes no
gate table and therefore re-derives no register.
"""

from __future__ import annotations

import ast
import json
import pathlib
from typing import Any

import pytest

import construction_pm.http.fill_down_routes as routes_module
from construction_pm.activity_fill_down_api import (
    ActivityFillDownCell,
    ActivityFillDownError,
    ActivityFillDownResult,
    ActivityFillDownTargetNotFoundError,
    FILLABLE_FIELDS,
)
from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.fill_down_routes import (
    CONTRACT_VERSION,
    FILL_DOWN_EDIT_BOX,
    FILL_DOWN_ERROR_STATUS,
    FILL_DOWN_ROUTE_SHAPE,
    FillDownHttpRoutes,
    _parse_fill_down,
    build_fill_down_routes,
)
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.privilege_gates import (
    GATE_RULES,
    MODULE_DENIED,
    PRIVILEGE_BY_KEY,
    PRIVILEGE_DENIED,
    GateDecision,
    RoutePrivilege,
    companion_privilege,
    is_engineering_path,
    route_privilege,
)
from construction_pm.project_checkout import ProjectCheckoutConflict

PROJECT = "P-1"
FP = f"/api/projects/{PROJECT}/p6/fill-down"
# The two ids Help's worked example carries (pages.txt:1863-1864).
SOURCE = "A1350"
TARGETS = ["A1840", "A1850", "A1860"]


def _body(**overrides) -> dict[str, Any]:
    body = {
        "field": "name",
        "source_activity_id": SOURCE,
        "targets": [
            {"activity_id": "A1840", "expected_revision": 1},
            {"activity_id": "A1850", "expected_revision": 1},
            {"activity_id": "A1860", "expected_revision": 1},
        ],
    }
    body.update(overrides)
    return body


class _StubFill:
    """Stands in for the engine, and records the call so scope provenance is measurable."""

    def __init__(self, *, refusal: BaseException | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.refusal = refusal

    def fill_down(self, scope, source_activity_id, field_name, expected_revisions, *, auth_context):
        self.calls.append(
            {
                "scope": scope,
                "source_activity_id": source_activity_id,
                "field_name": field_name,
                "expected_revisions": dict(expected_revisions),
                "auth_context": auth_context,
            }
        )
        if self.refusal is not None:
            raise self.refusal
        targets = tuple(expected_revisions)
        return ActivityFillDownResult(
            source_activity_id=source_activity_id,
            target_activity_ids=targets,
            field_name=field_name,
            project_revision=scope.project_revision,
            cells=tuple(
                ActivityFillDownCell(activity_id=activity_id, record_revision=revision + 1)
                for activity_id, revision in expected_revisions.items()
            ),
        )


class _StubAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)

    def actions(self) -> list[str]:
        return [event["action"] for event in self.events]


class _BrokenAudit(_StubAudit):
    def record(self, **kwargs) -> None:
        raise RuntimeError("audit store unreachable")


class _StubContext:
    def __init__(
        self,
        *,
        tenant_id: str = "t1",
        project_id: str = PROJECT,
        revision: int = 7,
        cross_scope: bool = False,
    ) -> None:
        self.tenant_id = tenant_id
        self.project_id = project_id
        self.revision = revision
        self.cross_scope = cross_scope

    def authorization_context(self, roles: object) -> AuthorizationContext:
        return AuthorizationContext(
            tenant_id="other" if self.cross_scope else self.tenant_id,
            project_id=self.project_id,
            user_id="u1",
            roles=frozenset({"planner"}),
        )


class _StubOpened:
    def __init__(self, context: _StubContext) -> None:
        self.context = context


class _StubSession:
    user_id = "u1"
    tenant_id = "t1"
    roles = frozenset({"planner"})


class _StubSessions:
    def __init__(self, *, openable: bool = True, context: _StubContext | None = None) -> None:
        self.openable = openable
        self.context = context or _StubContext()
        self.opened: list[tuple[str, str]] = []
        self.lookup_of: list[str] = []

    def get_session(self, session_id: str, *, now: object) -> _StubSession:
        self.lookup_of.append(session_id)
        if session_id != "good":
            raise SessionError("SESSION_NOT_FOUND")
        return _StubSession()

    def open_project(self, session_id: str, project_id: str, *, now: object) -> _StubOpened:
        self.opened.append((session_id, project_id))
        if not self.openable:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND")
        # Opening a project yields that project's context, which is the whole point of the legs
        # below: the scope is read back from it, never from the request.
        self.context.project_id = project_id
        return _StubOpened(self.context)


class _StubAdministration:
    def __init__(
        self,
        *,
        module_allowed: bool = True,
        deny: tuple[str, ...] = (),
        reason: str = "profile-denied",
    ) -> None:
        self.module_allowed = module_allowed
        self.deny = deny
        self.reason = reason
        self.modules: list[dict] = []
        self.routes: list[RoutePrivilege] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(
            self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied"
        )

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        allowed = route.key not in self.deny
        return GateDecision(allowed, self.reason if not allowed else "profile-granted", route)


class _StubPolicy:
    def __init__(self, *, write: bool = True) -> None:
        self.write = write
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        return self.write


def _routes(
    *,
    engine: _StubFill | None = None,
    sessions: _StubSessions | None = None,
    administration_api: _StubAdministration | None = None,
    policy: _StubPolicy | None = None,
    audit: _StubAudit | None = None,
) -> tuple[FillDownHttpRoutes, _StubFill, _StubSessions, _StubAudit]:
    stub_engine = engine or _StubFill()
    stub_sessions = sessions or _StubSessions()
    stub_audit = audit or _StubAudit()
    return (
        FillDownHttpRoutes(
            fill_down_api=stub_engine,
            sessions=stub_sessions,
            administration_api=administration_api,
            authorization_policy=policy or _StubPolicy(),
            audit_recorder=stub_audit,
        ),
        stub_engine,
        stub_sessions,
        stub_audit,
    )


def _call(routes, method, path, *, cookies=None, body: dict | None = None, raw: bytes | None = None):
    return routes.handle(
        method,
        path,
        cookies={"cp_session": "good"} if cookies is None else cookies,
        body=json.dumps(body).encode("utf-8") if raw is None and body is not None else (raw or b""),
    )


def _payload(response) -> dict:
    assert response is not None
    status, headers, body = response
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    return {"status": status, **json.loads(body)}


# -- routing: the half that produced the 404 --------------------------------


def test_the_family_claims_the_fill_down_command_and_nothing_beside_it():
    routes, engine, _, _ = _routes()
    assert _parse_fill_down(FP) == PROJECT
    assert _parse_fill_down(f"/api/projects/{PROJECT}/p6/fill-down?x=1") == PROJECT
    assert routes.owns(FP) is True
    for foreign in (
        # The shape the old ``owns`` was written for and the dispatcher never delivered
        # (``fill_down_routes.py:36-40`` on main): a path that begins at /p6/activities/.
        "/p6/activities/fill-down",
        "/p6/fill-down",
        f"/api/projects/{PROJECT}/p6/activities/fill-down",
        f"/api/projects/{PROJECT}/p6/activities/{SOURCE}/fill-down",
        f"/api/projects/{PROJECT}/p6/fill-down/{SOURCE}",
        f"/api/projects/{PROJECT}/p6/fill-downs",
        f"/api/projects/{PROJECT}/p6/fill-down/x",
        f"/api/projects/{PROJECT}/p6/update-progress",
        f"/api/projects/{PROJECT}/p6/activities/{SOURCE}",
        "/api/projects/p6/fill-down",
        "/api/projects//p6/fill-down",
        "/api/forms/projects/p6/fill-down",
    ):
        assert routes.owns(foreign) is False, foreign
        assert routes.handle("POST", foreign, cookies={"cp_session": "good"}, body=b"{}") is None, foreign
    assert engine.calls == []


def test_the_fill_down_path_is_on_the_engineering_data_plane():
    assert is_engineering_path(FP) is True


def test_the_route_shape_the_module_advertises_is_the_one_the_parser_accepts():
    # F-14's "envelope نادرست" leg has a sibling: the audit row and the gate refusal advertise a
    # shape. If it were not the shape the parser accepts, both would name a path nobody can call.
    assert routes_module.FILL_DOWN_NAMESPACE == "fill-down"
    shape = FILL_DOWN_ROUTE_SHAPE.split(" ", 1)[1]
    concrete = shape.replace("<id>", PROJECT)
    assert _parse_fill_down(concrete) == PROJECT
    assert concrete == FP


def test_the_canonical_shape_does_not_shadow_an_activity_row_named_fill_down():
    # ``/p6/activities/fill-down`` is also the read of one activity whose id is literally
    # "fill-down" (Help lets an id be anything the id-length guide allows). The command stands
    # beside the namespace for that reason, so the row read keeps answering.
    routes, _, _, _ = _routes()
    assert routes.owns(f"/api/projects/{PROJECT}/p6/activities/fill-down") is False


# -- the envelope every answer uses ----------------------------------------


def test_every_refusal_carries_the_house_envelope():
    """F-14's second observation, held to: not ``{"error", "message"}``.

    The stub answered with ``{"error": code, "message": key}``, a shape no other family in this
    directory emits and no client can read (``apps/web`` consumes ``code``/``message_key``).
    """

    routes, _, _, _ = _routes(
        administration_api=_StubAdministration(deny=(FILL_DOWN_EDIT_BOX,))
    )
    refusals = [
        # (label, call)
        ("401", routes.handle("POST", FP, cookies={}, body=json.dumps(_body()).encode())),
        ("405", _call(routes, "GET", FP)),
        ("403", _call(routes, "POST", FP, body=_body())),
        ("400", _call(routes, "POST", FP, body=_body(field="activity_id"))),
        ("400-body", _call(routes, "POST", FP, raw=b"{")),
    ]
    for label, response in refusals:
        result = _payload(response)
        for field in ("code", "retryable", "message_key", "available_actions", "contract_version"):
            assert field in result, (label, result, field)
        assert result["contract_version"] == CONTRACT_VERSION, label
        assert result["retryable"] is (result["status"] >= 500), label
        assert "error" not in result and "message" not in result, label


def test_the_stub_answers_this_family_never_gave():
    """The replaced file's two remaining behaviours, asserted away rather than left to memory.

    Read off the syntax tree, not the text: the module's own docstring quotes the defects it removes,
    and a grep would find them there. ``501`` and ``NOT_IMPLEMENTED`` appear nowhere as values, and the
    identity objects the stub constructed - ``BackendScope("default", "default", 1)`` with
    ``AuthorizationContext(user_id="anonymous", roles={"planner"})`` at ``fill_down_routes.py:64-70``
    on main - are not constructed from literals here. A scope may be built (it has to be, to reach the
    engine), but every value that goes into it is read from the opened project, never written in this
    file.
    """

    tree = ast.parse(pathlib.Path(routes_module.__file__).read_text(encoding="utf-8"))
    constants = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)}
    assert 501 not in constants
    assert "NOT_IMPLEMENTED" not in constants
    assert "error.fill_down.not_implemented" not in constants
    assert "anonymous" not in constants
    assert "planner" not in constants
    hardcoded = []
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"BackendScope", "AuthorizationContext"}
        ):
            continue
        values = [*node.args, *(keyword.value for keyword in node.keywords)]
        if any(
            isinstance(value, ast.Constant) and isinstance(value.value, str) for value in values
        ):
            hardcoded.append(node)
    assert hardcoded == []


# -- transport precedence ---------------------------------------------------


def test_an_anonymous_or_unknown_session_is_answered_before_anything_is_read():
    sessions = _StubSessions()
    routes, engine, _, audit = _routes(sessions=sessions)
    for cookies in ({}, {"cp_session": "bad"}):
        result = _payload(routes.handle("POST", FP, cookies=cookies, body=json.dumps(_body()).encode()))
        assert result["status"] == 401, result
        assert result["code"] == "SESSION_REQUIRED"
        assert result["message_key"] == "error.session.required"
    assert engine.calls == []
    assert sessions.opened == []
    assert audit.events == []


def test_a_module_denial_answers_before_the_project_is_even_opened():
    # Same order as dissolve's (``test_dissolve_routes.py:365``): the Engineering module is the
    # cheaper and more private answer, and giving the project answer first would let an
    # unentitled account probe which projects a session can open.
    sessions = _StubSessions()
    admin = _StubAdministration(module_allowed=False)
    routes, engine, _, audit = _routes(sessions=sessions, administration_api=admin)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["code"] == MODULE_DENIED
    assert result["message_key"] == "error.module.denied"
    assert admin.modules == [{"user_id": "u1", "tenant_id": "t1", "roles": _StubSession.roles}]
    assert sessions.opened == []
    assert engine.calls == []
    denied = [event for event in audit.events if event["action"] == "module.denied"]
    assert len(denied) == 1
    assert denied[0]["project_id"] is None
    assert denied[0]["entity_kind"] == "security"


def test_fill_down_is_a_command_so_every_other_verb_has_nothing_to_answer():
    routes, engine, sessions, _ = _routes()
    for verb in ("GET", "PUT", "PATCH", "DELETE", "HEAD"):
        result = _payload(_call(routes, verb, FP, body=_body()))
        assert result["status"] == 405, (verb, result)
        assert result["code"] == "METHOD_NOT_ALLOWED"
    assert engine.calls == []
    assert sessions.opened == []


def test_a_project_the_session_cannot_open_says_nothing_about_the_project():
    routes, engine, _, audit = _routes(sessions=_StubSessions(openable=False))
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["code"] == "AUTHORIZATION_DENIED"
    assert "PROJECT_NOT_FOUND" not in json.dumps(result)
    assert engine.calls == []
    assert audit.events == []


def test_a_cross_scope_authorization_context_is_refused_before_a_box_is_asked():
    admin = _StubAdministration()
    routes, engine, _, _ = _routes(
        administration_api=admin, sessions=_StubSessions(context=_StubContext(cross_scope=True))
    )
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["code"] == "CROSS_SCOPE_ACCESS"
    assert admin.routes == []
    assert engine.calls == []


# -- the matrix box ---------------------------------------------------------


def test_the_gate_table_has_no_rule_for_this_path_so_the_companion_box_decides():
    # Measured, not assumed: ``route_privilege`` matches on a namespace and no rule carries
    # "fill-down", which is why the route asks the catalogue for the box beside it rather than
    # trusting a table entry that does not exist.
    assert route_privilege("POST", FP, b"{}", project_id=PROJECT) is None
    assert [rule for rule in GATE_RULES if rule.namespace == "fill-down"] == []
    # The box it asks for is a real catalogue entry, carrying the pages an auditor would check.
    box = companion_privilege(FILL_DOWN_EDIT_BOX, FILL_DOWN_ROUTE_SHAPE)
    assert box.key == FILL_DOWN_EDIT_BOX
    assert box.route == FILL_DOWN_ROUTE_SHAPE
    assert box.help_page == PRIVILEGE_BY_KEY[FILL_DOWN_EDIT_BOX].page
    assert box.v26_page > 0


def test_a_profile_without_the_edit_box_is_refused_before_any_row_is_read():
    admin = _StubAdministration(deny=(FILL_DOWN_EDIT_BOX,))
    routes, engine, _, audit = _routes(administration_api=admin)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["code"] == PRIVILEGE_DENIED
    assert result["message_key"] == "error.privilege.denied"
    assert result["details"]["privilege"] == FILL_DOWN_EDIT_BOX
    assert [route.key for route in admin.routes] == [FILL_DOWN_EDIT_BOX]
    assert engine.calls == []
    assert "privilege.denied" in audit.actions()


def test_the_box_the_table_would_carry_is_asked_before_the_companion_one(monkeypatch):
    # Today the table names nothing for this path, so only the companion box is asked (measured
    # above). Should a gate rule ever be added, the route asks both, in the order the two-act
    # families use - the table's box first, the box it cannot name second. Simulated by standing in
    # for the lookup, because there is no rule to order against yet.
    admin = _StubAdministration()
    table_box = RoutePrivilege(
        key="project.add_edit_delete_activity_relationships",
        route="POST /api/projects/<id>/p6/fill-down",
        help_page=71,
        v26_page=492,
    )
    routes, engine, _, _ = _routes(administration_api=admin)
    monkeypatch.setattr(routes_module, "route_privilege", lambda *a, **k: table_box)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 200, result
    assert [route.key for route in admin.routes] == [table_box.key, FILL_DOWN_EDIT_BOX]
    assert len(engine.calls) == 1


def test_a_denial_of_the_table_box_names_that_box_and_not_the_companion_one(monkeypatch):
    admin = _StubAdministration(deny=("project.add_edit_delete_activity_relationships",))
    routes, engine, _, _ = _routes(administration_api=admin)
    monkeypatch.setattr(
        routes_module,
        "route_privilege",
        lambda *a, **k: RoutePrivilege(
            key="project.add_edit_delete_activity_relationships",
            route="POST /api/projects/<id>/p6/fill-down",
            help_page=71,
            v26_page=492,
        ),
    )
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["details"]["privilege"] == "project.add_edit_delete_activity_relationships"
    assert engine.calls == []


def test_a_refusal_that_is_not_the_matrix_speaking_stays_this_family_s_own():
    admin = _StubAdministration(deny=(FILL_DOWN_EDIT_BOX,), reason="role-denied")
    routes, engine, _, audit = _routes(administration_api=admin)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["code"] == "FILL_DOWN_NOT_AUTHORIZED"
    assert result["message_key"] == "error.fill_down.not_authorized"
    assert engine.calls == []
    assert "privilege.denied" not in audit.actions()
    assert "activity.fill_down.denied" in audit.actions()


def test_without_an_administration_api_the_coarse_role_decides():
    policy = _StubPolicy(write=False)
    routes, engine, _, audit = _routes(policy=policy)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["code"] == "FILL_DOWN_NOT_AUTHORIZED"
    assert policy.checked
    assert engine.calls == []
    assert audit.actions() == ["activity.fill_down.denied"]


def test_the_granted_box_lets_the_command_through_to_the_engine():
    admin = _StubAdministration()
    routes, engine, _, _ = _routes(administration_api=admin)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 200, result
    assert len(engine.calls) == 1
    assert [route.key for route in admin.routes] == [FILL_DOWN_EDIT_BOX]


# -- the scope is the session, never the body ------------------------------


def test_a_body_naming_another_tenant_project_and_revision_is_ignored_for_the_scope():
    # «scope را از session بگیر» - the referral's centre, and the defect the stub carried at
    # ``fill_down_routes.py:64-70``.
    routes, engine, sessions, _ = _routes()
    result = _payload(
        _call(
            routes,
            "POST",
            FP,
            body=_body(
                tenant_id="tenant-victim",
                project_id="project-victim",
                project_revision=99,
                scope="default",
            ),
        )
    )
    assert result["status"] == 200, result
    scope = engine.calls[0]["scope"]
    assert (scope.tenant_id, scope.project_id, scope.project_revision) == ("t1", PROJECT, 7)
    auth = engine.calls[0]["auth_context"]
    assert auth.user_id == "u1"
    assert auth.tenant_id == "t1"
    # The invention the stub handed the engine, asserted absent by value as well as by source.
    assert "default" not in (scope.tenant_id, scope.project_id)
    assert auth.user_id != "anonymous"
    assert sessions.opened == [("good", PROJECT)]


def test_the_path_decides_which_project_opens_and_which_scope_the_engine_gets():
    # The stub read the project off nothing at all: it handed "default" to both halves. So this leg
    # is measured on a second project, with a body that still names the first one.
    routes, engine, sessions, _ = _routes()
    other = "/api/projects/P-2/p6/fill-down"
    result = _payload(_call(routes, "POST", other, body=_body(project_id=PROJECT)))
    assert result["status"] == 200, result
    assert sessions.opened == [("good", "P-2")]
    assert engine.calls[0]["scope"].project_id == "P-2"
    assert engine.calls[0]["auth_context"].project_id == "P-2"  # the opened context, not the body


def test_the_per_row_revisions_the_client_read_reach_the_engine_in_order():
    routes, engine, _, _ = _routes()
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 200, result
    assert list(engine.calls[0]["expected_revisions"]) == TARGETS
    assert engine.calls[0]["expected_revisions"] == {"A1840": 1, "A1850": 1, "A1860": 1}
    assert engine.calls[0]["source_activity_id"] == SOURCE
    assert engine.calls[0]["field_name"] == "name"


# -- the body is refused before anything opens -----------------------------


@pytest.mark.parametrize(
    ("field", "value", "status", "code"),
    [
        ("field", None, 400, "P6_ACTIVITY_FILL_DOWN_INVALID"),
        ("field", "", 400, "P6_ACTIVITY_FILL_DOWN_INVALID"),
        ("field", "activity_id", 422, "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE"),
        ("field", "primary_resource_id", 422, "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE"),
        ("targets", [], 400, "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED"),
        ("targets", "A1840", 400, "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED"),
        ("targets", [{"expected_revision": 1}], 400, "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED"),
        ("targets", ["A1840"], 400, "P6_ACTIVITY_FILL_DOWN_TARGETS_INVALID"),
        (
            "targets",
            [{"activity_id": "B", "expected_revision": 1}, {"activity_id": "B", "expected_revision": 2}],
            400,
            "P6_ACTIVITY_FILL_DOWN_DUPLICATE_TARGET",
        ),
        ("source_activity_id", "", 400, "P6_ACTIVITY_FILL_DOWN_INVALID"),
        ("contract_version", "p6-activity-fill-down.v0", 400, "P6_ACTIVITY_FILL_DOWN_INVALID"),
    ],
)
def test_an_unusable_request_is_refused_without_a_write(field, value, status, code):
    routes, engine, _, audit = _routes()
    body = _body()
    if value is None:
        body.pop(field)
    else:
        body[field] = value
    result = _payload(_call(routes, "POST", FP, body=body))
    assert result["status"] == status, result
    assert result["code"] == code, result
    assert result["contract_version"] == CONTRACT_VERSION
    assert engine.calls == []
    # 400 and 422 both speak about the request, so neither leaves a trail that could read as an
    # attempt - the carve-out ``dissolve_routes.py:419-426`` makes for the same reason.
    assert audit.events == []


@pytest.mark.parametrize(
    "value", [0, -1, True, "1", None, 1.5], ids=["zero", "negative", "bool", "str", "null", "float"]
)
def test_an_expected_revision_the_store_would_reject_is_refused_here(value):
    # ``p6_activity_master_api.py:156-161`` raises ``ValueError`` for these, which through this door
    # would be a 500 about somebody's JSON.
    routes, engine, _, _ = _routes()
    body = _body(targets=[{"activity_id": "A1840", "expected_revision": value}])
    result = _payload(_call(routes, "POST", FP, body=body))
    assert result["status"] == 400, result
    assert result["code"] == "P6_ACTIVITY_FILL_DOWN_INVALID"
    assert result["details"]["detail"]["activity_id"] == "A1840"
    assert result["details"]["detail"]["field"] == "expected_revision"
    assert engine.calls == []


def test_a_malformed_body_is_refused_before_the_engine_is_asked():
    for raw in (b"{", b'"a string"', b"[]"):
        routes, engine, _, _ = _routes()
        result = _payload(_call(routes, "POST", FP, raw=raw))
        assert result["status"] == 400, (raw, result)
        assert result["code"] == "REQUEST_BODY_INVALID"
        assert engine.calls == []


def test_an_empty_body_is_a_refusal_not_a_fill_of_everything():
    routes, engine, _, _ = _routes()
    result = _payload(_call(routes, "POST", FP, raw=b""))
    assert result["status"] == 400, result
    assert result["code"] == "P6_ACTIVITY_FILL_DOWN_INVALID"
    assert engine.calls == []


# -- engine refusals travel with their own status --------------------------


def test_every_code_the_engine_map_carries_keeps_its_status_and_a_safe_message_key():
    for code, status in FILL_DOWN_ERROR_STATUS.items():
        engine = _StubFill(
            refusal=ActivityFillDownError(
                code, "internal text", detail={"activity_id": "A1850"}
            )
        )
        routes, _, _, audit = _routes(engine=engine)
        result = _payload(_call(routes, "POST", FP, body=_body()))
        assert result["status"] == status, (code, result)
        assert result["code"] == code
        assert result["message_key"].startswith("error."), (code, result)
        assert "internal text" not in json.dumps(result), code
        if status in (400, 422):
            assert audit.events == [], code
        else:
            assert audit.actions() == ["activity.fill_down.refused"], code


def test_a_code_the_map_does_not_carry_is_a_conflict_not_our_internal_error():
    engine = _StubFill(refusal=ActivityFillDownError("P6_ACTIVITY_FILL_DOWN_SOMETHING_NEW", "text"))
    routes, _, _, _ = _routes(engine=engine)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 409, result
    assert result["code"] == "P6_ACTIVITY_FILL_DOWN_SOMETHING_NEW"


def test_a_missing_row_is_a_404_and_the_refusal_keeps_its_id():
    engine = _StubFill(refusal=ActivityFillDownTargetNotFoundError("A1860"))
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 404, result
    assert result["code"] == "P6_ACTIVITY_NOT_FOUND"
    assert result["message_key"] == "error.p6.activity_not_found"
    assert result["details"]["detail"] == {"activity_id": "A1860", "role": "target"}
    assert audit.actions() == ["activity.fill_down.refused"]


def test_a_checkout_held_by_another_user_is_a_conflict_that_names_no_holder():
    engine = _StubFill(refusal=ProjectCheckoutConflict("another user holds P-1"))
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 409, result
    assert result["code"] == engine.refusal.code
    assert "another user" not in json.dumps(result)
    assert audit.actions() == ["activity.fill_down.refused"]


def test_the_engine_s_own_authorization_refusal_is_a_403_not_a_500():
    from construction_pm.application.authorization import AuthorizationError

    engine = _StubFill(refusal=AuthorizationError("authorization denied for permission=project.write"))
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 403, result
    assert result["code"] == "AUTHORIZATION_DENIED"
    assert audit.actions() == ["activity.fill_down.denied"]


def test_an_unexpected_failure_never_carries_the_exception_s_text():
    engine = _StubFill(refusal=RuntimeError("no such table: activity_master tenant-7"))
    routes, _, _, _ = _routes(engine=engine)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 500, result
    assert result["code"] == "INTERNAL_ERROR"
    assert result["retryable"] is True
    assert result["available_actions"] == ["retry"]
    assert "tenant-7" not in json.dumps(result)


def test_a_revision_conflict_reports_which_row_moved_and_writes_nothing_else():
    from construction_pm.activity_fill_down_api import ActivityFillDownRevisionError

    engine = _StubFill(refusal=ActivityFillDownRevisionError("A1850", expected=1, stored=3))
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 409, result
    assert result["code"] == "P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT"
    assert result["details"]["detail"] == {"activity_id": "A1850", "expected": 1, "stored": 3}
    assert audit.actions() == ["activity.fill_down.refused"]


# -- the receipt ------------------------------------------------------------


def test_the_receipt_names_each_filled_row_and_the_revision_it_moved_to():
    routes, engine, _, audit = _routes()
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 200, result
    assert result["kind"] == "activity_fill_down"
    assert result["source_activity_id"] == SOURCE
    assert result["field"] == "name"
    assert result["target_activity_ids"] == TARGETS
    assert result["cells"] == [
        {"activity_id": "A1840", "record_revision": 2},
        {"activity_id": "A1850", "record_revision": 2},
        {"activity_id": "A1860", "record_revision": 2},
    ]
    # The revision the write ran at, not an incremented number the project never carried.
    assert result["project_revision"] == 7
    assert result["contract_version"] == CONTRACT_VERSION
    assert audit.actions() == ["activity.fill_down"]
    assert audit.events[0]["entity_id"] == SOURCE
    assert audit.events[0]["detail"] == {"field": "name", "targets": 3, "project_revision": 7}
    assert audit.events[0]["entity_kind"] == "activity_fill_down"


def test_an_audit_failure_never_loses_the_fill_it_records():
    routes, engine, _, _ = _routes(audit=_BrokenAudit())
    result = _payload(_call(routes, "POST", FP, body=_body()))
    assert result["status"] == 200, result
    assert len(engine.calls) == 1


def test_the_clock_the_session_boundary_needs_is_timezone_aware():
    # ``SessionError: NOW_MUST_BE_TIMEZONE_AWARE`` - a naive default would 401 every request in a
    # deployment that does not inject a clock, which is the failure the dissolve family documents at
    # ``dissolve_routes.py:436-442``.
    from datetime import datetime, timezone

    routes, _, _, _ = _routes()
    aware = routes._now()
    assert isinstance(aware, datetime)
    assert aware.tzinfo is not None
    assert aware.utcoffset() == timezone.utc.utcoffset(None)


# -- the builder refuses to mount what cannot be atomic --------------------


class _Holder:
    def __init__(self, connection: object | None = None) -> None:
        if connection is not None:
            self.connection = connection


def _builder_kwargs(**overrides):
    connection = object()
    kwargs = {
        "activity_api": object(),
        "activity_repository": _Holder(connection),
        "transaction_manager": _Holder(connection),
        "lifecycle_api": _StubSessions(),
    }
    kwargs.update(overrides)
    return kwargs


def test_a_composition_missing_any_part_mounts_nothing():
    for missing in (
        "activity_api",
        "activity_repository",
        "transaction_manager",
        "lifecycle_api",
    ):
        assert build_fill_down_routes(**_builder_kwargs(**{missing: None})) is None, missing


def test_a_repository_and_boundary_on_two_connections_mount_nothing():
    # Two connections means the rollback cannot reach the first three writes.
    assert build_fill_down_routes(**_builder_kwargs(transaction_manager=_Holder(object()))) is None


def test_the_builder_wires_the_engine_with_the_parts_it_needs():
    connection = object()
    repository = _Holder(connection)
    boundary = _Holder(connection)
    api = object()
    routes = build_fill_down_routes(
        **_builder_kwargs(activity_api=api, activity_repository=repository, transaction_manager=boundary)
    )
    assert isinstance(routes, FillDownHttpRoutes)
    engine = routes._fill_down_api
    assert engine.activity_api is api
    assert engine.activity_repository is repository
    assert engine.transaction_manager is boundary


def test_a_store_that_does_not_advertise_a_connection_still_mounts():
    routes = build_fill_down_routes(
        **_builder_kwargs(activity_repository=_Holder(), transaction_manager=_Holder())
    )
    assert isinstance(routes, FillDownHttpRoutes)


# -- the WSGI half: the dispatch that the 404 never survived --------------


class _LifecycleStub:
    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []

    def handle(self, method, path, *, cookies, body, headers):
        self.seen.append((method, path))
        return (404, {"Content-Type": "application/json"}, b'{"code":"LIFECYCLE_FALLBACK"}')


def _app(routes=None, *, lifecycle=None):
    return ProjectLifecycleWsgiApp(
        lifecycle or _LifecycleStub(),
        extra_routes=(routes or _routes()[0],),
    )


def _request(app, method, path, *, query="", cookies="cp_session=good", body=None):
    from io import BytesIO

    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_COOKIE": cookies,
        "wsgi.input": BytesIO(payload),
    }
    statuses: list[str] = []
    chunks = list(app(environ, lambda status, headers: statuses.append(status)))
    return statuses[0], json.loads(b"".join(chunks))


def test_a_served_post_reaches_the_engine_through_the_dispatch_adapter():
    # F-14's acceptance leg: the canonical path, carried by the adapter the deployment runs,
    # answered by the engine - not the 404 line 4 measured and not the 501 the stub returned.
    engine = _StubFill()
    routes = build_fill_down_routes(**_builder_kwargs())
    assert routes is not None
    routes._fill_down_api = engine
    status, payload = _request(_app(routes), "POST", FP, body=_body())
    assert status == "200 OK", payload
    assert payload["field"] == "name"
    assert [cell["activity_id"] for cell in payload["cells"]] == TARGETS
    assert engine.calls[0]["scope"].tenant_id == "t1"


def test_a_query_string_on_the_command_path_does_not_hide_it_from_the_family():
    engine = _StubFill()
    routes = FillDownHttpRoutes(fill_down_api=engine, sessions=_StubSessions())
    status, payload = _request(_app(routes), "POST", FP, query="x=1", body=_body())
    assert status == "200 OK", payload
    assert len(engine.calls) == 1


def test_an_anonymous_request_through_the_adapter_never_reaches_the_engine():
    engine = _StubFill()
    routes = FillDownHttpRoutes(fill_down_api=engine, sessions=_StubSessions())
    status, payload = _request(_app(routes), "POST", FP, cookies="", body=_body())
    assert status == "401 Unauthorized", payload
    assert payload["code"] == "SESSION_REQUIRED"
    assert engine.calls == []


def test_mounting_the_fill_down_family_cannot_shadow_the_activity_families():
    lifecycle = _LifecycleStub()
    engine = _StubFill()
    routes = FillDownHttpRoutes(fill_down_api=engine, sessions=_StubSessions())
    app = _app(routes, lifecycle=lifecycle)
    for method, path in (
        ("GET", f"/api/projects/{PROJECT}/p6/activities/{SOURCE}"),
        ("GET", f"/api/projects/{PROJECT}/p6/activities/fill-down"),
        ("POST", f"/api/projects/{PROJECT}/p6/activities/{SOURCE}/dissolve"),
        ("POST", f"/api/projects/{PROJECT}/p6/update-progress"),
        ("DELETE", f"/api/projects/{PROJECT}/p6/activities/{SOURCE}"),
    ):
        status, payload = _request(app, method, path)
        assert payload["code"] == "LIFECYCLE_FALLBACK", path
        assert status == "404 Not Found", path
    assert engine.calls == []


# -- the ledgers this unit has to agree with ------------------------------


def test_the_fillable_columns_the_route_advertises_are_the_engine_s_own_set():
    # The route refuses a column outside the set; the client's disabled command and any later
    # current-cell model must be refused for the same list, so neither side keeps a copy.
    assert sorted(FILLABLE_FIELDS) == sorted(routes_module.FILLABLE_FIELDS)
    assert "name" in FILLABLE_FIELDS


def test_the_client_command_stays_disabled_until_the_current_cell_model_lands():
    """Honest scope, pinned to the two lines that state it.

    This unit repairs the door, not the menu: §4 of the contract request books the current-cell model
    in ``apps/web/src/workspace-view.ts`` against line 3, so claiming K033's keyboard parity from a
    route nothing in the UI clicks would be a fixture presented as a feature. The toolbar entry and
    the row context menu both carry a permanent disabled reason, and the reason is Help's own
    sentence about where CUBI edits a cell.
    """

    src = pathlib.Path(__file__).resolve().parents[1] / "apps" / "web" / "src"
    registry = (src / "workspace-toolbar-registry.ts").read_text(encoding="utf-8")
    entry = next(
        line for line in registry.splitlines() if '"edit.fill-down"' in line
    )
    assert "disabledReason: always(" in entry, entry
    view = (src / "workspace-view.ts").read_text(encoding="utf-8")
    context = next(
        line for line in view.splitlines() if '"edit.fill-down"' in line
    )
    assert "disabled: true" in context, context
    assert "fillDown" in context, context
