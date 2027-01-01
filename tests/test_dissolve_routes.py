"""Transport evidence for Edit > Dissolve's door (Help v26 K023, p.16 / p.71 + p.72).

The referral this suite exists because of is a one-line claim: ``Dissolve`` answered 501 to
everything, from a route family that never even received the served request. The two halves below
are therefore about the *door*, not the arithmetic - the engine's own behaviour, including the
rejoined links, the mixed-unit ``Retain lag`` refusal and the stale-revision rollback, is measured
against real SQLite repositories in ``tests/test_activity_dissolve_api.py``.

* The unit half drives :class:`DissolveHttpRoutes` with stub collaborators so each transport
  decision is attributable: which path the family claims, what order the answers come in, which of
  the two matrix boxes spoke, which body field was rejected before anything was opened, and which
  status every engine code travels with.
* The WSGI half mounts the family through the same adapter the deployment runs
  (:class:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp`), because the 501 was partly a
  dispatch failure: the dispatcher hands additively mounted families the *full* request path, and the
  old ``owns`` only matched ``/p6/activities/...``. A served POST has to reach the engine here, and
  mounting has to cost the activities family nothing.

The scope legs are the point of the referral («scope را از session بگیر»), so they are asserted
actively: a body that names another tenant, project or revision is measured against what the engine
was *asked* for, and the answer is the opened project's own scope every time.

Box basis, read out of the catalogue rather than assumed: Admin > Project carries "Add/Edit/Delete
Activity Relationships" (G57530-01 Ch.8 p.71) and "Delete Activities" (p.72), both recorded at v26
p.492, and a dissolve performs both acts in one command.
"""

from __future__ import annotations

import json
import pathlib
import re
from typing import Any

import pytest

import construction_pm.http.dissolve_routes as routes_module
from construction_pm.activity_dissolve_api import (
    DISSOLVE_ERROR_STATUS,
    ActivityDissolveError,
    ActivityDissolveResult,
    DissolveLink,
)
from construction_pm.application.authorization import AuthorizationContext, AuthorizationError
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.dissolve_routes import (
    CONTRACT_VERSION,
    DISSOLVE_DELETE_BOX,
    DISSOLVE_ROUTE_SHAPE,
    DissolveHttpRoutes,
    _parse_dissolve,
    build_dissolve_routes,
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
    path_diversion,
    route_privilege,
)
from construction_pm.project_checkout import ProjectCheckoutConflict

PROJECT = "P-1"
ACTIVITY = "B 130/1"
ENCODED = "B%20130%2F1"
DP = f"/api/projects/{PROJECT}/p6/activities/{ENCODED}/dissolve"
BOX_RELATIONSHIPS = "project.add_edit_delete_activity_relationships"
# The client half lives in the same repository, and its contract is what this door answers to.
WEB_SRC = pathlib.Path(__file__).resolve().parents[1] / "apps" / "web" / "src"
CLIENT_CONTRACT = WEB_SRC / "activity-dissolve.ts"
CLIENT_COMMAND = WEB_SRC / "activity-dissolve-command.ts"


class _StubDissolve:
    """Stands in for the engine, and records the call so scope provenance is measurable."""

    def __init__(self, *, refusal: BaseException | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.refusal = refusal

    def dissolve(
        self,
        scope,
        activity_id,
        *,
        auth_context,
        idempotency_key,
        expected_revision,
        retain_lag,
    ) -> ActivityDissolveResult:
        self.calls.append(
            {
                "scope": scope,
                "activity_id": activity_id,
                "auth_context": auth_context,
                "idempotency_key": idempotency_key,
                "expected_revision": expected_revision,
                "retain_lag": retain_lag,
            }
        )
        if self.refusal is not None:
            raise self.refusal
        return ActivityDissolveResult(
            activity_id=activity_id,
            created_relationships=("REL-DISSOLVE-1",),
            removed_relationships=("REL-A-B", "REL-B-C"),
            project_revision=scope.project_revision,
            retain_lag=retain_lag,
            created_links=(
                DissolveLink(
                    predecessor_id="A",
                    successor_id="C",
                    relationship_type="FS",
                    lag_value="2",
                    lag_unit="working-day",
                ),
            ),
        )


class _StubAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)

    def actions(self) -> list[str]:
        return [event["action"] for event in self.events]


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
            project_id=PROJECT,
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
        return _StubOpened(self.context)


class _StubAdministration:
    """Answers the two matrices, and can deny one box while granting the other."""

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
    engine: _StubDissolve | None = None,
    sessions: _StubSessions | None = None,
    administration_api: _StubAdministration | None = None,
    policy: _StubPolicy | None = None,
    audit: _StubAudit | None = None,
) -> tuple[DissolveHttpRoutes, _StubDissolve, _StubSessions, _StubAudit]:
    stub_engine = engine or _StubDissolve()
    stub_sessions = sessions or _StubSessions()
    stub_audit = audit or _StubAudit()
    return (
        DissolveHttpRoutes(
            dissolve_api=stub_engine,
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


GOOD_BODY = {"expected_revision": 7, "idempotency_key": "d-1", "retain_lag": False}


def _payload(response) -> dict:
    assert response is not None
    status, headers, body = response
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    return {"status": status, **json.loads(body)}


# -- routing ---------------------------------------------------------------


def test_the_family_claims_the_dissolve_command_and_nothing_beside_it():
    routes, engine, _, _ = _routes()
    assert _parse_dissolve(DP) == (PROJECT, ACTIVITY)
    assert _parse_dissolve(f"/api/projects/{PROJECT}/p6/activities/B/dissolve?x=1") == (
        PROJECT,
        "B",
    )
    assert routes.owns(DP) is True
    for foreign in (
        f"/api/projects/{PROJECT}/p6/activities/B",
        f"/api/projects/{PROJECT}/p6/activities/B/relationships",
        f"/api/projects/{PROJECT}/p6/activities/B/dissolve/x",
        f"/api/projects/{PROJECT}/p6/activities/dissolve",
        f"/api/projects/{PROJECT}/p6/activities/B/dissolve-preview",
        f"/api/projects/{PROJECT}/p6/dissolve",
        f"/api/projects/{PROJECT}/p6/activity-operations/dissolve",
        "/p6/activities/B/dissolve",
        "/api/forms/activities/B/dissolve",
        f"/api/projects//p6/activities/B/dissolve",
    ):
        assert routes.owns(foreign) is False, foreign
        assert routes.handle("POST", foreign, cookies={"cp_session": "good"}) is None, foreign
    assert engine.calls == []


def test_the_activity_id_is_read_from_the_path_and_url_decoded():
    # A real P6 id carries spaces and slashes; the route the client builds encodes them, and the
    # row that gets dissolved has to be the one the menu was opened on, not a decoded-guess cousin.
    routes, engine, _, _ = _routes()
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 200, result
    assert engine.calls[0]["activity_id"] == ACTIVITY


def test_the_dissolve_path_is_on_the_engineering_data_plane():
    assert is_engineering_path(DP) is True


# -- the shape the gate table and the client both use ----------------------


def test_the_gate_table_charges_the_relationships_box_for_this_path_only():
    route = route_privilege("POST", DP, b"{}", project_id=PROJECT)
    assert route is not None
    assert route.key == BOX_RELATIONSHIPS
    assert route.help_page == PRIVILEGE_BY_KEY[BOX_RELATIONSHIPS].page == 71
    assert route.v26_page == 492
    # The diversion is keyed on the command tail, so a neighbouring path keeps its own box.
    assert route_privilege(
        "POST", f"/api/projects/{PROJECT}/p6/activities/B/dissolve-preview", b"{}", project_id=PROJECT
    ).key == "project.add_edit_activities_except_relationships"
    assert path_diversion("activities", "POST", f"/{ACTIVITY}/dissolve", "fallback") == (
        BOX_RELATIONSHIPS
    )
    assert path_diversion("activities", "POST", f"/{ACTIVITY}", "fallback") == "fallback"
    assert path_diversion("activities", "DELETE", "/x/dissolve", "fallback") == "fallback"
    assert path_diversion("costs", "POST", "/x/dissolve", "fallback") == "fallback"


def test_the_companion_box_is_the_delete_the_command_also_performs():
    box = companion_privilege(DISSOLVE_DELETE_BOX, DISSOLVE_ROUTE_SHAPE)
    assert (box.key, box.route, box.help_page, box.v26_page) == (
        "project.delete_activities",
        DISSOLVE_ROUTE_SHAPE,
        PRIVILEGE_BY_KEY["project.delete_activities"].page,
        492,
    )
    assert PRIVILEGE_BY_KEY[DISSOLVE_DELETE_BOX].label_en == "Delete Activities"
    with pytest.raises(KeyError):
        companion_privilege("project.not_a_box", DISSOLVE_ROUTE_SHAPE)


# -- transport precedence --------------------------------------------------


def test_an_anonymous_or_unknown_session_is_answered_before_anything_is_read():
    for cookies in ({}, {"cp_session": "wrong"}):
        routes, engine, sessions, audit = _routes()
        result = _payload(_call(routes, "POST", DP, cookies=cookies, body=GOOD_BODY))
        assert result["status"] == 401, cookies
        assert result["code"] == "SESSION_REQUIRED"
        assert result["contract_version"] == CONTRACT_VERSION
        assert result["retryable"] is False
        assert engine.calls == []
        assert sessions.opened == []
        assert audit.events == []


def test_a_module_denial_answers_before_the_project_is_even_opened():
    administration = _StubAdministration(module_allowed=False)
    routes, engine, sessions, audit = _routes(administration_api=administration)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == MODULE_DENIED
    assert administration.modules[0]["user_id"] == "u1"
    assert sessions.opened == []
    assert engine.calls == []
    assert audit.actions() == ["module.denied"]


def test_dissolve_is_a_command_so_every_other_verb_has_nothing_to_answer():
    routes, engine, sessions, audit = _routes()
    for method in ("GET", "PUT", "PATCH", "DELETE", "HEAD"):
        result = _payload(_call(routes, method, DP, body=GOOD_BODY))
        assert result["status"] == 405, method
        assert result["code"] == "METHOD_NOT_ALLOWED"
    assert engine.calls == []
    # The verb is decided before the project is opened: nothing a read asks for exists here.
    assert sessions.opened == []
    assert audit.events == []


def test_a_project_the_session_cannot_open_says_nothing_about_the_project():
    routes, engine, _, audit = _routes(sessions=_StubSessions(openable=False))
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == "AUTHORIZATION_DENIED"
    assert engine.calls == []
    assert audit.events == []
    assert PROJECT not in json.dumps(result)


def test_a_cross_scope_authorization_context_is_refused_before_a_box_is_asked():
    administration = _StubAdministration()
    routes, engine, _, audit = _routes(
        administration_api=administration, sessions=_StubSessions(context=_StubContext(cross_scope=True))
    )
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == "CROSS_SCOPE_ACCESS"
    assert engine.calls == []
    assert administration.routes == []
    assert audit.events == []


# -- the two matrix boxes --------------------------------------------------


def test_a_profile_holding_neither_box_is_refused_by_the_first_one():
    administration = _StubAdministration(deny=(BOX_RELATIONSHIPS, DISSOLVE_DELETE_BOX))
    routes, engine, sessions, audit = _routes(administration_api=administration)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == PRIVILEGE_DENIED
    assert result["details"]["privilege"] == BOX_RELATIONSHIPS
    assert result["details"]["reason"] == "profile-denied"
    # Short-circuited: the second box is not spent, because the command is already dead.
    assert [route.key for route in administration.routes] == [BOX_RELATIONSHIPS]
    assert engine.calls == []
    assert sessions.opened == [("good", PROJECT)]  # the scope was resolved before the box spoke
    assert audit.actions() == ["privilege.denied"]
    assert audit.events[0]["entity_kind"] == "security"
    assert audit.events[0]["entity_id"] == BOX_RELATIONSHIPS


def test_the_relationships_box_alone_is_not_enough_and_the_refusal_names_the_delete():
    administration = _StubAdministration(deny=(DISSOLVE_DELETE_BOX,))
    routes, engine, _, audit = _routes(administration_api=administration)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == PRIVILEGE_DENIED
    assert result["details"]["privilege"] == DISSOLVE_DELETE_BOX
    # An operator told "you may not dissolve" needs to know which checkbox the administrator left
    # off, so the refusal names the box that spoke, with its label and the pages it is documented on.
    assert result["details"]["privilege_label"] == "Delete Activities"
    assert (result["details"]["help_page"], result["details"]["v26_page"]) == (72, 492)
    assert [route.key for route in administration.routes] == [BOX_RELATIONSHIPS, DISSOLVE_DELETE_BOX]
    assert {route.v26_page for route in administration.routes} == {492}
    assert audit.actions() == ["privilege.denied"]
    assert audit.events[0]["entity_id"] == DISSOLVE_DELETE_BOX
    assert engine.calls == []


def test_a_refusal_that_is_not_the_matrix_speaking_stays_this_family_s_own():
    administration = _StubAdministration(deny=(BOX_RELATIONSHIPS,), reason="checkout-held")
    routes, engine, _, audit = _routes(administration_api=administration)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == "DISSOLVE_NOT_AUTHORIZED"
    assert result["message_key"] == "error.dissolve.not_authorized"
    assert audit.actions() == ["activity.dissolve.denied"]
    assert audit.events[0]["entity_kind"] == "activity_dissolve"
    assert engine.calls == []


def test_both_boxes_granted_lets_the_command_through_to_the_engine():
    administration = _StubAdministration()
    routes, engine, _, audit = _routes(administration_api=administration)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 200, result
    assert [route.key for route in administration.routes] == [BOX_RELATIONSHIPS, DISSOLVE_DELETE_BOX]
    assert engine.calls[0]["scope"] == _scope("t1", PROJECT, 7)
    assert audit.actions() == ["activity.dissolve"]


def test_without_an_administration_api_the_coarse_role_decides():
    engine = _StubDissolve()
    routes, _, _, audit = _routes(engine=engine, policy=_StubPolicy(write=False))
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == "DISSOLVE_NOT_AUTHORIZED"
    assert engine.calls == []
    assert audit.actions() == ["activity.dissolve.denied"]

    granted = _StubDissolve()
    routes, _, _, audit = _routes(engine=granted, policy=_StubPolicy(write=True))
    assert _payload(_call(routes, "POST", DP, body=GOOD_BODY))["status"] == 200
    assert granted.calls[0]["auth_context"].user_id == "u1"


# -- the scope is the session, never the body ------------------------------


def _scope(tenant_id: str, project_id: str, revision: int):
    from construction_pm.backend_p0.models import BackendScope

    return BackendScope(tenant_id, project_id, revision)


def test_a_body_naming_another_project_and_revision_is_ignored_for_the_scope():
    engine = _StubDissolve()
    routes, _, sessions, _ = _routes(engine=engine)
    body = dict(
        GOOD_BODY,
        tenant_id="evil-tenant",
        project_id="OTHER",
        project_revision=999,
        scope={"tenant_id": "evil-tenant", "project_id": "OTHER"},
        user_id="someone-else",
        roles=["global_admin"],
        activity_id="Z",
    )
    result = _payload(_call(routes, "POST", DP, body=body))
    assert result["status"] == 200, result
    asked = engine.calls[0]
    # tenant, project and revision come from the opened project; the id comes from the path.
    assert asked["scope"] == _scope("t1", PROJECT, 7)
    assert asked["activity_id"] == ACTIVITY
    assert asked["expected_revision"] == 7  # the body's own expected_revision, which is an
    # optimistic-lock value the engine compares against rows - not a licence to choose a partition.
    assert sessions.opened == [("good", PROJECT)]
    assert asked["auth_context"].tenant_id == "t1"
    assert asked["auth_context"].project_id == PROJECT


def test_the_revision_the_route_hands_the_engine_is_the_opened_project_s():
    sessions = _StubSessions(context=_StubContext(revision=42))
    engine = _StubDissolve()
    routes, _, _, _ = _routes(engine=engine, sessions=sessions)
    result = _payload(_call(routes, "POST", DP, body=dict(GOOD_BODY, expected_revision=3)))
    assert result["status"] == 200
    # BackendScope carries the partition the rows live on; expected_revision is a separate,
    # per-row lock the caller supplies. Conflating them would let a stale client dissolve at
    # whatever partition it guessed.
    assert engine.calls[0]["scope"].project_revision == 42
    assert engine.calls[0]["expected_revision"] == 3
    assert result["project_revision"] == 42


def test_an_absent_retain_lag_defaults_to_the_help_default_and_survives_to_the_engine():
    engine = _StubDissolve()
    routes, _, _, _ = _routes(engine=engine)
    body = {"expected_revision": 7, "idempotency_key": "no-lag"}
    assert _payload(_call(routes, "POST", DP, body=body))["status"] == 200
    assert engine.calls[0]["retain_lag"] is False

    engine = _StubDissolve()
    routes, _, _, _ = _routes(engine=engine)
    body = dict(GOOD_BODY, retain_lag=True)
    result = _payload(_call(routes, "POST", DP, body=body))
    assert engine.calls[0]["retain_lag"] is True
    assert result["retain_lag"] is True


# -- the body is refused before anything opens -----------------------------


def test_a_malformed_body_is_refused_before_the_engine_is_asked():
    routes, engine, _, _ = _routes()
    for raw in (b"not json", b"[1,2]", b"\xff\xfe"):
        result = _payload(_call(routes, "POST", DP, raw=raw))
        assert result["status"] == 400, raw[:8]
        assert result["code"] == "REQUEST_BODY_INVALID", raw[:8]
    assert engine.calls == []


@pytest.mark.parametrize(
    "field, value",
    [
        ("expected_revision", "7"),
        ("expected_revision", 7.0),
        ("expected_revision", -1),
        ("expected_revision", True),
        ("contract_version", "p6-activity-dissolve.v2"),
    ],
)
def test_an_unusable_revision_or_contract_is_refused_without_a_transaction(field, value):
    engine = _StubDissolve()
    routes, _, _, audit = _routes(engine=engine)
    body = dict(GOOD_BODY, **{field: value})
    result = _payload(_call(routes, "POST", DP, body=body))
    assert result["status"] == 400
    assert result["code"] == "P6_ACTIVITY_OPERATION_INVALID"
    assert result["details"] == {"detail": {"field": field}}
    assert engine.calls == []
    assert audit.events == []


@pytest.mark.parametrize("key", [None, "", "   ", 7, ["k"]])
def test_an_idempotency_key_that_is_not_a_usable_string_is_refused(key):
    # The key is what makes a retry of this write safe; without it the same dissolve could run twice.
    engine = _StubDissolve()
    routes, _, _, _ = _routes(engine=engine)
    body = dict(GOOD_BODY, idempotency_key=key) if key is not None else {
        k: v for k, v in GOOD_BODY.items() if k != "idempotency_key"
    }
    result = _payload(_call(routes, "POST", DP, body=body))
    assert result["status"] == 400, key
    assert result["code"] == "P6_IDEMPOTENCY_KEY_REQUIRED", key
    assert engine.calls == []


# -- engine refusals travel with their own status -------------------------


def test_every_code_the_engine_map_carries_keeps_its_status_and_a_safe_message_key():
    for code, status in sorted(DISSOLVE_ERROR_STATUS.items()):
        engine = _StubDissolve(refusal=ActivityDissolveError(code, f"inner text {code}"))
        routes, _, _, audit = _routes(engine=engine)
        result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
        assert result["status"] == status, code
        assert result["code"] == code, code
        assert result["retryable"] is (status >= 500), code
        if code.startswith("P6_ACTIVITY_DISSOLVE_"):
            assert result["message_key"].startswith("error.dissolve."), code
        else:
            assert result["message_key"].startswith("error.p6."), code
        # A refusal the engine *decided* is not our failure: 5xx would invite a retry of data
        # that will refuse again.
        if status >= 409 and status != 422:
            # A write the data stopped is an attempt worth a trail; a request-shape refusal is not.
            assert audit.actions() == ["activity.dissolve.refused"], code
            assert audit.events[0]["entity_id"] == code, code
            assert audit.events[0]["entity_kind"] == "activity_dissolve", code
        else:
            assert audit.actions() == [], code


def test_a_refusal_that_is_only_about_the_request_does_not_look_like_an_attempt():
    engine = _StubDissolve(
        refusal=ActivityDissolveError(
            "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH",
            "mixed units",
            # The engine's own detail keys, as measured in test_activity_dissolve_api.py.
            detail={"predecessor_lag_unit": "working-day", "successor_lag_unit": "working-hour"},
        )
    )
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 422
    assert result["details"] == {
        "detail": {"predecessor_lag_unit": "working-day", "successor_lag_unit": "working-hour"}
    }
    assert audit.actions() == []


def test_a_code_the_map_does_not_carry_is_a_conflict_not_our_internal_error():
    engine = _StubDissolve(refusal=ActivityDissolveError("P6_ACTIVITY_DISSOLVE_FUTURE_RULE", "later"))
    routes, _, _, _ = _routes(engine=engine)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 409
    assert result["code"] == "P6_ACTIVITY_DISSOLVE_FUTURE_RULE"
    assert result["retryable"] is False


def test_an_unexpected_failure_never_carries_the_exception_s_text():
    engine = _StubDissolve(refusal=RuntimeError("no such table: activity_master_tenant_secret"))
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 500
    assert result["code"] == "INTERNAL_ERROR"
    assert result["message_key"] == "error.internal"
    assert result["retryable"] is True
    assert result["available_actions"] == ["retry"]
    assert "tenant_secret" not in json.dumps(result)
    assert audit.events == []


def test_a_checkout_held_by_another_user_is_a_conflict_that_names_no_holder():
    engine = _StubDissolve(refusal=ProjectCheckoutConflict("u2"))
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 409
    assert result["code"] == "PROJECT_CHECKED_OUT_BY_OTHER"
    assert result["message_key"] == "error.project.checkout_conflict"
    assert "u2" not in json.dumps(result)
    assert audit.actions() == ["activity.dissolve.refused"]


def test_the_engine_s_own_authorization_refusal_is_a_403_not_a_500():
    engine = _StubDissolve(refusal=AuthorizationError("project write denied"))
    routes, _, _, audit = _routes(engine=engine)
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 403
    assert result["code"] == "AUTHORIZATION_DENIED"
    assert audit.actions() == ["activity.dissolve.denied"]


# -- the receipt -----------------------------------------------------------


def test_the_receipt_carries_the_joined_links_the_acceptance_rule_asks_for():
    routes, engine, _, audit = _routes()
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 200, result
    assert result["kind"] == "activity_dissolve"
    assert result["contract_version"] == CONTRACT_VERSION
    assert result["activity_id"] == ACTIVITY
    assert result["created_relationships"] == ["REL-DISSOLVE-1"]
    assert result["removed_relationships"] == ["REL-A-B", "REL-B-C"]
    assert result["created_links"] == [
        {
            "predecessor_id": "A",
            "successor_id": "C",
            "relationship_type": "FS",
            "lag_value": "2",
            "lag_unit": "working-day",
        }
    ]
    assert result["project_revision"] == 7
    assert audit.events == [
        {
            "tenant_id": "t1",
            "project_id": PROJECT,
            "actor_user_id": "u1",
            "action": "activity.dissolve",
            "entity_kind": "activity_dissolve",
            "entity_id": ACTIVITY,
            "detail": {
                "created_relationships": 1,
                "removed_relationships": 2,
                "retain_lag": False,
                "project_revision": 7,
            },
        }
    ]


def test_an_audit_failure_never_loses_the_dissolve_it_records():
    class _ExplodingAudit(_StubAudit):
        def record(self, **kwargs) -> None:
            raise RuntimeError("audit store unavailable")

    routes, engine, _, audit = _routes(audit=_ExplodingAudit())
    result = _payload(_call(routes, "POST", DP, body=GOOD_BODY))
    assert result["status"] == 200
    assert result["created_relationships"] == ["REL-DISSOLVE-1"]
    assert audit.events == []
    assert len(engine.calls) == 1


def test_the_clock_the_session_boundary_needs_is_timezone_aware():
    class _Clock:
        def __init__(self) -> None:
            self.calls = 0

        def now(self):
            self.calls += 1
            from datetime import datetime, timezone

            return datetime(2026, 12, 31, tzinfo=timezone.utc)

    clock = _Clock()
    routes = DissolveHttpRoutes(
        dissolve_api=_StubDissolve(),
        sessions=_StubSessions(),
        authorization_policy=_StubPolicy(),
        clock=clock,
    )
    status, _, _ = routes.handle("POST", DP, cookies={"cp_session": "good"}, body=b"{}")
    assert status == 400  # no expected_revision, but the clock was consulted before that
    assert clock.calls == 1
    # The deployment default is measured, not asserted from a comment.
    aware = DissolveHttpRoutes(dissolve_api=_StubDissolve(), sessions=_StubSessions())._now()
    assert aware.tzinfo is not None


# -- the builder refuses to mount what cannot be atomic --------------------


class _Holder:
    def __init__(self, connection: object | None = None) -> None:
        if connection is not None:
            self.connection = connection


def _builder_kwargs(**overrides):
    connection = object()
    kwargs = {
        "relationship_api": object(),
        "activity_operation_api": object(),
        "relationship_master_repository": _Holder(connection),
        "transaction_manager": _Holder(connection),
        "lifecycle_api": _StubSessions(),
    }
    kwargs.update(overrides)
    return kwargs


def test_a_composition_missing_any_part_mounts_nothing():
    for missing in (
        "relationship_api",
        "activity_operation_api",
        "relationship_master_repository",
        "transaction_manager",
        "lifecycle_api",
    ):
        assert build_dissolve_routes(**_builder_kwargs(**{missing: None})) is None, missing


def test_a_repository_and_boundary_on_two_connections_mount_nothing():
    # Two connections means the rejoin commits and the delete can still be lost. The builder is the
    # only place that can see both parts, so it is the only place allowed to decide.
    assert build_dissolve_routes(**_builder_kwargs(transaction_manager=_Holder(object()))) is None


def test_the_real_composition_mounts_the_family():
    routes = build_dissolve_routes(**_builder_kwargs())
    assert isinstance(routes, DissolveHttpRoutes)
    # A store that does not advertise a connection is not a proven mismatch; the check refuses
    # only what it can actually see, so a future repository shape does not silently unmount p.16.
    plain = build_dissolve_routes(
        **_builder_kwargs(
            relationship_master_repository=_Holder(), transaction_manager=_Holder()
        )
    )
    assert isinstance(plain, DissolveHttpRoutes)


def test_the_builder_wires_the_engine_with_the_boundary_it_needs():
    connection = object()
    repository = _Holder(connection)
    boundary = _Holder(connection)
    routes = build_dissolve_routes(
        **_builder_kwargs(relationship_master_repository=repository, transaction_manager=boundary)
    )
    engine = routes._dissolve_api
    assert engine.relationship_repository is repository
    assert engine.transaction_manager is boundary


# -- the WSGI half: the dispatch that the 501 never survived --------------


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
    # This is the referral's acceptance leg: the path the client builds, carried by the adapter the
    # deployment runs, answered by the engine - and not the 501 the stub returned.
    engine = _StubDissolve()
    routes = build_dissolve_routes(
        **_builder_kwargs(),
    )
    assert routes is not None
    routes._dissolve_api = engine
    status, payload = _request(_app(routes), "POST", DP, body=GOOD_BODY)
    assert status == "200 OK", payload
    assert payload["created_links"][0]["predecessor_id"] == "A"
    assert engine.calls[0]["activity_id"] == ACTIVITY


def test_a_query_string_on_the_command_path_does_not_hide_it_from_the_family():
    engine = _StubDissolve()
    routes = DissolveHttpRoutes(dissolve_api=engine, sessions=_StubSessions())
    status, payload = _request(_app(routes), "POST", DP, query="dry=1", body=GOOD_BODY)
    assert status == "200 OK", payload
    assert len(engine.calls) == 1


def test_an_anonymous_request_through_the_adapter_never_reaches_the_engine():
    engine = _StubDissolve()
    routes = DissolveHttpRoutes(dissolve_api=engine, sessions=_StubSessions())
    status, payload = _request(_app(routes), "POST", DP, cookies="", body=GOOD_BODY)
    assert status == "401 Unauthorized", payload
    assert payload["code"] == "SESSION_REQUIRED"
    assert engine.calls == []


def test_mounting_the_dissolve_family_cannot_shadow_the_activity_families():
    lifecycle = _LifecycleStub()
    engine = _StubDissolve()
    routes = DissolveHttpRoutes(dissolve_api=engine, sessions=_StubSessions())
    app = _app(routes, lifecycle=lifecycle)
    for method, path in (
        ("GET", f"/api/projects/{PROJECT}/p6/activities/{ENCODED}"),
        ("POST", f"/api/projects/{PROJECT}/p6/activities/{ENCODED}/relationship"),
        ("DELETE", f"/api/projects/{PROJECT}/p6/activities/{ENCODED}"),
        ("POST", f"/api/projects/{PROJECT}/p6/activity-operations"),
    ):
        status, payload = _request(app, method, path)
        assert payload["code"] == "LIFECYCLE_FALLBACK", path
        assert status == "404 Not Found", path
    assert engine.calls == []
    assert [entry[1] for entry in lifecycle.seen] == [
        f"/api/projects/{PROJECT}/p6/activities/{ENCODED}",
        f"/api/projects/{PROJECT}/p6/activities/{ENCODED}/relationship",
        f"/api/projects/{PROJECT}/p6/activities/{ENCODED}",
        f"/api/projects/{PROJECT}/p6/activity-operations",
    ]


# -- the ledgers this unit has to agree with ------------------------------


def test_the_route_shape_the_module_advertises_is_the_one_the_parser_accepts():
    assert routes_module.DISSOLVE_NAMESPACE == "activities"
    assert routes_module.DISSOLVE_SUFFIX == "dissolve"
    # The client builds activityDissolvePath(projectId, id) -> this exact shape, so the audit detail
    # and the gate's route string stay honest about what was refused.
    shape = DISSOLVE_ROUTE_SHAPE.split(" ", 1)[1]
    concrete = shape.replace("<id>", PROJECT).replace("<activity>", "B")
    assert _parse_dissolve(concrete) == (PROJECT, "B")


def test_both_boxes_are_catalogue_entries_and_the_delete_one_governs_the_plain_row_delete():
    relationships = next(rule for rule in GATE_RULES if rule.key == BOX_RELATIONSHIPS)
    # The box's own row is the relationships family; the dissolve path reaches it through the
    # activities rule, which is what ``path_diversion`` exists for (measured in the leg above).
    assert relationships.namespace == "relationships"
    assert "p6/relationships" in relationships.route
    assert (relationships.help_page, relationships.v26_page) == (71, 492)

    delete = route_privilege(
        "DELETE", f"/api/projects/{PROJECT}/p6/activities/B", b"", project_id=PROJECT
    )
    assert delete is not None and delete.key == DISSOLVE_DELETE_BOX
    assert (delete.help_page, delete.v26_page) == (72, 492)


def test_the_client_error_union_names_every_code_this_door_can_answer():
    """``ActivityDissolveErrorCode`` in apps/web/src/activity-dissolve.ts has to track the server.

    The shell words its refusal out of ``ClientError.code``, so a code the door can answer that is
    absent from the union silently degrades to ``Dissolve failed (CODE).`` - and a code the union
    invents is a claim about a server that never says it. Both directions are checked against the
    two sets that are actually reachable: ``DISSOLVE_ERROR_STATUS`` (what the engine raises, and
    therefore what ``_service_error`` forwards) and the codes this suite proves the door answers
    before or after the engine runs.
    """

    source = CLIENT_CONTRACT.read_text(encoding="utf-8")
    marker = "export type ActivityDissolveErrorCode ="
    assert marker in source, "the client contract no longer carries the union this leg pins"
    codes: set[str] = set()
    for line in source.split(marker, 1)[1].splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("|"):
            break
        codes.update(re.findall(r'"([A-Z0-9_]+)"', stripped))
    door_codes = {
        "SESSION_REQUIRED",
        "AUTHORIZATION_DENIED",
        "CROSS_SCOPE_ACCESS",
        MODULE_DENIED,
        PRIVILEGE_DENIED,
        "DISSOLVE_NOT_AUTHORIZED",
        "METHOD_NOT_ALLOWED",
        "INTERNAL_ERROR",
    }
    assert codes, "the parsed union is empty, so the leg would pass on nothing"
    assert sorted(set(DISSOLVE_ERROR_STATUS) - codes) == []
    assert sorted(door_codes - codes) == []
    # NETWORK_ERROR / NETWORK_TIMEOUT never come from the route: client.ts raises them for its own
    # transport failure, which is why isDissolveOutcomeUncertain has to name them separately.
    known = set(DISSOLVE_ERROR_STATUS) | door_codes | {"NETWORK_ERROR", "NETWORK_TIMEOUT"}
    assert sorted(codes - known) == []
    assert f"/{routes_module.DISSOLVE_SUFFIX}`;" in source, "the client path must end on the suffix this family claims"


def test_only_a_5xx_answer_leaves_the_idempotency_key_pending():
    """The client keeps a key for a retry exactly when ``retryable`` is set, i.e. status >= 500.

    A code the map carried at 500 or above that the client treated as settled would let a second
    POST rewire the pair; the leg below makes any such code visible here instead.
    """

    retryable = {code for code, status in DISSOLVE_ERROR_STATUS.items() if status >= 500}
    assert retryable <= {"INTERNAL_ERROR"}, retryable


# -- the client half of the same flow ------------------------------------


def test_the_client_command_sends_what_this_door_requires():
    """The command in apps/web/src/activity-dissolve-command.ts has to keep the body this suite answers.

    ``expected_revision``, ``idempotency_key`` and the contract tag are refused with a 400 before any
    transaction opens (measured above). The wire names therefore have to be in the contract module that
    builds the body, and the command has to reach them through ``activityDissolveRequest`` rather than
    retyping them; its own half is the camelCase input it hands that builder. The key is also what makes
    a retry safe, so the command routes its uncertainty decision through ``isDissolveOutcomeUncertain``
    rather than guessing.
    """

    source = CLIENT_COMMAND.read_text(encoding="utf-8")
    for field in ("expectedRevision", "idempotencyKey", "retainLag"):
        assert field in source, field
    assert "isDissolveOutcomeUncertain" in source
    assert "activityDissolveRequest" in source, "the body is built by the contract module, not retyped here"
    assert "activityDissolvePath" in source, "the command addresses the family through the contract's path builder"
    contract = CLIENT_CONTRACT.read_text(encoding="utf-8")
    for field in ("expected_revision", "idempotency_key", "retain_lag"):
        assert field in contract, field
