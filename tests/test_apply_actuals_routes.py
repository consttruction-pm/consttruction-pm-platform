"""Transport evidence for Apply Actuals (PRO-002).

Two halves, in the shape the leveling-log suite established. The unit half drives
:class:`ApplyActualsHttpRoutes` against stub collaborators so the *transport* decisions are
proven without a database: which path this family claims, which gate answers a write
attempt and in what precedence, which refusal becomes which status, and what the audit
trail looks like for a run. The WSGI half mounts the family through
:class:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp`, because the dialog's real
requests are query-string requests (``?limit=``, ``?project_name=``) and the adapter only
carries a query string for families it names -- so the plumbing is proven through the same
adapter the deployment runs, and mounting this family cannot shadow a lifecycle route.

Help basis (G57535-02 Ch.6, committed text): the dialog lists each project with its own
data date (index 510, printed "Page 7 of 18": "Apply actuals: Each open project's data
date is used…") and updates activities and assignments "for the periods between the
current data date and the new data date" (printed "Page 16 of 61").

Permission basis: Admin > Project > "Apply Actuals option … Determines whether the profile
will enable users to apply actuals to activities in a project", read out of the committed
chunk 489 (footer "Page 35 of 49") and asserted here against the real gate table, not a
stub.
"""

from __future__ import annotations

import json
from pathlib import Path

import construction_pm.http.apply_actuals_routes as routes_module
from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.apply_actuals import (
    DATA_DATE_PER_PROJECT,
    P6_APPLY_ACTUALS_CONTRACT,
    RECALCULATE_ALWAYS,
    RECALCULATE_BY_DURATION_TYPE,
    ApplyActualsError,
)
from construction_pm.apply_actuals_persistence import DEFAULT_LIST_LIMIT, MAX_LIST_LIMIT
from construction_pm.http.apply_actuals_routes import (
    APPLY_ACTUALS_NAMESPACE,
    ApplyActualsHttpRoutes,
    _parse_scope,
)
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.privilege_gates import (
    GATE_RULES,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    GateDecision,
    route_privilege,
)

PROJECT = "P-1"
AA = f"/api/projects/{PROJECT}/p6/{APPLY_ACTUALS_NAMESPACE}"
HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)

RECEIPT = {
    "contract_version": P6_APPLY_ACTUALS_CONTRACT,
    "kind": "p6_apply_actuals_run",
    "run_id": "aa-1",
    "actor_user_id": "u1",
    "requested_at": "2026-11-01T08:00:00+00:00",
    "data_date_mode": DATA_DATE_PER_PROJECT,
    "recalculate_mode": RECALCULATE_BY_DURATION_TYPE,
    "previous_data_date": "2026-10-31",
    "new_data_date": "2026-11-30",
    "settings_revision": 8,
    "applied_period_ids": ["2026-11"],
    "updated_activity_ids": ["A", "B"],
    "totals": {
        "activities_changed": 2,
        "activities_started": 1,
        "activities_finished": 0,
        "applied_actual_units": "40",
        "applied_actual_cost": "0",
    },
    "content_sha256": "d" * 64,
    "plan": {"kind": "p6_apply_actuals_plan"},
    "applied": {
        "activities_updated": 2,
        "data_date_moved_to": "2026-11-30",
        "settings_revision": 8,
    },
}


# ------------------------------------------------------------- the unit half


class _StubPlan:
    """The service's plan object is only asked for ``to_payload()`` here; the arithmetic
    and the real payload shape belong to the service suite and the composition witness."""

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs

    def to_payload(self) -> dict:
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_plan",
            "new_data_date": str(self.kwargs.get("new_data_date")),
            "recalculate_mode": self.kwargs.get("mode"),
            "data_date_mode": self.kwargs.get("data_date_mode"),
            "totals": {"activities_changed": 2},
            "activities": [],
            "limitations": [],
        }


class _StubService:
    """Records what the router asked for, so "refused before any arithmetic" is provable."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.refusal: tuple[str, ApplyActualsError] | None = None

    def _refuse_if(self, name: str) -> None:
        if self.refusal is not None and self.refusal[0] == name:
            raise self.refusal[1]

    def row(self, scope, *, project_name=None) -> dict:
        self._refuse_if("row")
        self.calls.append(("row", {"project_name": project_name, "project_id": scope.project_id}))
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_row",
            "project_id": scope.project_id,
            "current_data_date": "2026-10-31",
        }

    def catalogue(self) -> dict:
        self.calls.append(("catalogue", {}))
        return {"contract_version": P6_APPLY_ACTUALS_CONTRACT, "kind": "p6_apply_actuals_catalogue"}

    def list_runs(self, scope, *, limit=DEFAULT_LIST_LIMIT) -> dict:
        self._refuse_if("list_runs")
        self.calls.append(("list_runs", {"limit": limit, "project_id": scope.project_id}))
        return {
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
            "kind": "p6_apply_actuals_run_list",
            "count": 1,
            "runs": [{"run_id": "aa-1"}],
        }

    def open_run(self, scope, run_id) -> dict:
        self._refuse_if("open_run")
        self.calls.append(("open_run", {"run_id": run_id}))
        return {"contract_version": P6_APPLY_ACTUALS_CONTRACT, "kind": "p6_apply_actuals_run", "run_id": run_id}

    def plan(self, scope, **kwargs) -> _StubPlan:
        self._refuse_if("plan")
        self.calls.append(("plan", dict(kwargs)))
        return _StubPlan(**kwargs)

    def run(self, scope, **kwargs) -> dict:
        # Recorded before the refusal: the point of an empty-body POST is that the router
        # still asked the service to run, and the service is what names the missing date.
        self.calls.append(("run", dict(kwargs)))
        self._refuse_if("run")
        return json.loads(json.dumps(RECEIPT, default=str))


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
            # A context minted for another tenant or project is the case the register's
            # own scope check has to catch before it trusts either id.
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

    def get_session(self, session_id: str, *, now: object) -> _StubSession:
        if session_id != "good":
            raise SessionError("SESSION_NOT_FOUND")
        return _StubSession()

    def open_project(self, session_id: str, project_id: str, *, now: object) -> _StubOpened:
        self.opened.append((session_id, project_id))
        if not self.openable:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND")
        return _StubOpened(self.context)


class _StubAdministration:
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


class _StubPolicy:
    def __init__(self, *, write: bool = True, read: bool = True) -> None:
        self.write = write
        self.read = read
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        name = getattr(permission, "name", str(permission))
        return self.write if name == "PROJECT_WRITE" else self.read


def _unit_routes(
    service: _StubService | None = None,
    *,
    write_allowed: bool = True,
    read_allowed: bool = True,
    sessions: _StubSessions | None = None,
    administration_api: _StubAdministration | None = None,
    audit: _StubAudit | None = None,
) -> tuple[ApplyActualsHttpRoutes, _StubService, _StubAudit, _StubSessions]:
    stub_service = service or _StubService()
    stub_audit = audit or _StubAudit()
    stub_sessions = sessions or _StubSessions()
    return (
        ApplyActualsHttpRoutes(
            service=stub_service,
            sessions=stub_sessions,
            administration_api=administration_api,
            authorization_policy=_StubPolicy(write=write_allowed, read=read_allowed),
            audit_recorder=stub_audit,
        ),
        stub_service,
        stub_audit,
        stub_sessions,
    )


def _call(routes, method: str, path: str, *, cookies=None, body: dict | None = None):
    return routes.handle(
        method,
        path,
        cookies={"cp_session": "good"} if cookies is None else cookies,
        body=b"" if body is None else json.dumps(body).encode("utf-8"),
    )


def _payload(response) -> dict:
    assert response is not None
    status, headers, body = response
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    return {"status": status, **json.loads(body)}


# -- routing ---------------------------------------------------------------


def test_the_family_claims_its_own_namespace_and_nothing_else():
    routes, _, _, _ = _unit_routes()
    assert _parse_scope(f"{AA}") == (PROJECT, [])
    # The tail is handed over still encoded; the read decodes the id, the router does not.
    assert _parse_scope(f"{AA}/runs/aa%201") == (PROJECT, ["runs", "aa%201"])
    assert _parse_scope(f"{AA}?limit=2") == (PROJECT, [])
    assert routes.owns(f"{AA}/runs") is True
    for foreign in (
        "/api/projects/P-1",
        "/api/projects/P-1/p6",
        "/api/projects/P-1/p6/leveling-log",
        "/api/projects/P-1/p6/apply-actuals-extra",
        "/api/projects/p6/apply-actuals",
        "/api/forms/apply-actuals",
    ):
        assert routes.owns(foreign) is False, foreign
        assert routes.handle("GET", foreign, cookies={"cp_session": "good"}) is None


def test_anonymous_and_unknown_sessions_are_answered_before_anything_is_read():
    routes, service, audit, sessions = _unit_routes()
    for cookies in ({}, {"cp_session": "wrong"}):
        result = _payload(_call(routes, "GET", AA, cookies=cookies))
        assert result["status"] == 401, cookies
        assert result["code"] == "SESSION_REQUIRED"
        assert result["contract_version"] == P6_APPLY_ACTUALS_CONTRACT
        assert result["retryable"] is False
    assert service.calls == []
    assert sessions.opened == []
    assert audit.events == []


def test_a_project_the_session_cannot_open_says_nothing_about_the_project():
    routes, service, _, _ = _unit_routes(sessions=_StubSessions(openable=False))
    result = _payload(_call(routes, "GET", AA))
    assert result["status"] == 403
    assert result["code"] == "AUTHORIZATION_DENIED"
    assert service.calls == []
    # The refusal does not name the project, so it cannot be used to probe existence.
    assert "message_key" in result and "P-1" not in json.dumps(result)


def test_a_cross_scope_authorization_context_is_refused_before_the_family_runs():
    routes, service, audit, _ = _unit_routes(
        sessions=_StubSessions(context=_StubContext(cross_scope=True))
    )
    result = _payload(_call(routes, "GET", AA))
    assert result["status"] == 403
    assert result["code"] == "CROSS_SCOPE_ACCESS"
    assert service.calls == []
    assert audit.events == []


# -- gates -----------------------------------------------------------------


def test_a_module_denial_answers_before_the_project_is_even_opened():
    administration = _StubAdministration(module_allowed=False)
    routes, service, audit, sessions = _unit_routes(administration_api=administration)
    result = _payload(_call(routes, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30"}))
    assert result["status"] == 403
    assert result["code"] == MODULE_DENIED
    assert administration.modules and administration.modules[0]["user_id"] == "u1"
    assert sessions.opened == []
    assert service.calls == []
    assert audit.actions() == ["module.denied"]


def test_the_apply_actuals_box_answers_a_write_before_the_service_is_asked():
    administration = _StubAdministration(mutation_allowed=False, reason="profile-denied")
    routes, service, audit, _ = _unit_routes(administration_api=administration)
    for tail in ("plan", "run"):
        result = _payload(
            _call(routes, "POST", f"{AA}/{tail}", body={"new_data_date": "2026-11-30"})
        )
        assert result["status"] == 403, tail
        assert result["code"] == PRIVILEGE_DENIED, tail
        assert result["details"]["reason"] == "profile-denied", tail
    # The route handed to the matrix is this family's rule, resolved from the real table.
    assert [route.key for route in administration.routes] == [
        "project.apply_actuals",
        "project.apply_actuals",
    ]
    assert {route.v26_page for route in administration.routes} == {489}
    assert service.calls == []
    assert audit.actions() == ["privilege.denied", "privilege.denied"]


def test_a_matrix_refusal_that_is_not_a_profile_denial_falls_back_to_the_write_answer():
    administration = _StubAdministration(mutation_allowed=False, reason="role-denied")
    routes, service, audit, _ = _unit_routes(administration_api=administration)
    result = _payload(_call(routes, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30"}))
    assert result["status"] == 403
    assert result["code"] == "APPLY_ACTUALS_WRITE_NOT_AUTHORIZED"
    assert service.calls == []
    assert audit.actions() == ["apply_actuals.denied"]


def test_without_a_matrix_the_write_still_costs_the_coarse_project_write():
    policy = _StubPolicy(write=False)
    service = _StubService()
    audit = _StubAudit()
    routes = ApplyActualsHttpRoutes(
        service=service,
        sessions=_StubSessions(),
        authorization_policy=policy,
        audit_recorder=audit,
    )
    result = _payload(_call(routes, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30"}))
    assert result["status"] == 403
    assert result["code"] == "APPLY_ACTUALS_WRITE_NOT_AUTHORIZED"
    assert service.calls == []
    assert audit.actions() == ["apply_actuals.denied"]
    assert [permission.name for permission in policy.checked] == ["PROJECT_WRITE"]


def test_reads_need_only_the_project_read_and_are_not_gated_by_the_box():
    administration = _StubAdministration()
    routes, service, audit, _ = _unit_routes(
        read_allowed=True, write_allowed=False, administration_api=administration
    )
    result = _payload(_call(routes, "GET", AA))
    assert result["status"] == 200
    assert result["kind"] == "p6_apply_actuals_row"
    # A reader without the box still reads; the box is what the write answers to.
    assert administration.routes == []
    routes2, _, _, _ = _unit_routes(read_allowed=False)
    refused = _payload(_call(routes2, "GET", AA))
    assert refused["status"] == 403
    assert refused["code"] == "AUTHORIZATION_DENIED"


def test_the_gate_table_binds_every_write_of_this_family_to_the_cited_box():
    for verb, tail in (
        ("POST", "plan"),
        ("POST", "run"),
        ("PUT", "run"),
        ("PATCH", "runs/aa-1"),
        ("DELETE", "runs/aa-1"),
    ):
        route = route_privilege(verb, f"{AA}/{tail}", b"{}", project_id=PROJECT)
        assert route is not None, (verb, tail)
        assert route.key == "project.apply_actuals", (verb, tail)
        assert route.v26_page == 489, (verb, tail)
    assert route_privilege("GET", f"{AA}/runs", b"", project_id=PROJECT) is None
    # Neighbouring families keep their own boxes: this rule cannot be reached by them.
    other = route_privilege("POST", "/api/projects/P-1/p6/leveling-log", b"{}", project_id=PROJECT)
    assert other is not None and other.key == "project.level_resources"


def test_the_cited_help_chunk_actually_carries_the_box_this_line_gates_on():
    pages = HELP_TEXT.read_text(encoding="utf-8", errors="replace").split("\f")
    chunk = pages[489 - 1]
    assert "Apply Actuals option" in chunk
    assert "enable users to apply actuals to activities in a project" in chunk
    assert "Page 35 of 49" in chunk
    assert any(rule.key == "project.apply_actuals" for rule in GATE_RULES)


# -- reads -----------------------------------------------------------------


def test_the_row_carries_the_dialogs_own_columns_and_can_be_named_from_the_list():
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", AA))
    assert result["status"] == 200
    assert service.calls[-1] == ("row", {"project_name": None, "project_id": PROJECT})
    result = _payload(_call(routes, "GET", f"{AA}?project_name=Line%20Three"))
    assert result["status"] == 200
    # The name reaches the service; it is not swallowed by the transport.
    assert service.calls[-1] == ("row", {"project_name": "Line Three", "project_id": PROJECT})


def test_the_catalogue_is_a_read_and_answers_from_the_contract():
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", f"{AA}/catalogue"))
    assert result["status"] == 200
    assert result["kind"] == "p6_apply_actuals_catalogue"
    assert ("catalogue", {}) in service.calls


def test_the_runs_register_pages_and_refuses_a_size_the_contract_does_not_have():
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", f"{AA}/runs?limit=3"))
    assert result["status"] == 200
    assert result["kind"] == "p6_apply_actuals_run_list"
    assert service.calls[-1] == ("list_runs", {"limit": 3, "project_id": PROJECT})

    _payload(_call(routes, "GET", f"{AA}/runs"))
    assert service.calls[-1][1]["limit"] == DEFAULT_LIST_LIMIT

    for raw in ("0", "-1", "201", "many", "1.5"):
        bad = _payload(_call(routes, "GET", f"{AA}/runs?limit={raw}"))
        assert bad["status"] == 400, raw
        assert bad["code"] == "APPLY_ACTUALS_LIMIT_INVALID", raw
        assert bad["details"]["detail"] == {"limit": raw}, raw
        assert bad["message_key"] == "error.apply_actuals.limit_invalid"
    assert service.calls[-1][0] == "list_runs"


def test_one_receipt_is_opened_by_id_with_the_decoding_the_window_needs():
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", f"{AA}/runs/aa%2D1"))
    assert result["status"] == 200
    assert result["run_id"] == "aa-1"
    result = _payload(_call(routes, "GET", f"{AA}/runs/aa%20space"))
    assert result["run_id"] == "aa space"
    # A tail that is not one id is a bad request, not a listing.
    confused = _payload(_call(routes, "GET", f"{AA}/runs/aa-1/plan"))
    assert confused["status"] == 400
    assert confused["code"] == "APPLY_ACTUALS_RUN_ID_REQUIRED"


def test_a_missing_receipt_is_404_and_our_own_unreadable_row_is_500():
    routes, service, audit, _ = _unit_routes()
    service.refusal = ("open_run", ApplyActualsError("APPLY_ACTUALS_RUN_NOT_FOUND", {"run_id": "x"}))
    gone = _payload(_call(routes, "GET", f"{AA}/runs/x"))
    assert gone["status"] == 404
    assert gone["code"] == "APPLY_ACTUALS_RUN_NOT_FOUND"
    assert gone["retryable"] is False

    service.refusal = ("open_run", ApplyActualsError("APPLY_ACTUALS_RUN_TAMPERED"))
    tampered = _payload(_call(routes, "GET", f"{AA}/runs/x"))
    assert tampered["status"] == 500
    assert tampered["retryable"] is True
    assert tampered["available_actions"] == ["retry"]
    # A 404 for a stranger's id is not an attempt; a tampered stored row is worth a trail.
    assert audit.actions() == ["apply_actuals.refused"]


# -- writes ----------------------------------------------------------------


def test_a_plan_is_the_preview_it_promises_and_says_so_on_the_wire():
    routes, service, audit, _ = _unit_routes()
    result = _payload(
        _call(
            routes,
            "POST",
            f"{AA}/plan",
            body={
                "recalculate_mode": RECALCULATE_ALWAYS,
                "data_date_mode": "shared",
                "new_data_date": "2026-11-30",
                "project_name": "Line Three",
            },
        )
    )
    assert result["status"] == 200
    assert result["writes"] is False
    assert result["kind"] == "p6_apply_actuals_plan"
    assert service.calls[-1] == (
        "plan",
        {
            "mode": RECALCULATE_ALWAYS,
            "data_date_mode": "shared",
            "new_data_date": "2026-11-30",
            "project_name": "Line Three",
        },
    )
    assert audit.actions() == ["apply_actuals.plan"]


def test_the_plan_defaults_are_the_two_switches_help_describes():
    routes, service, _, _ = _unit_routes()
    _payload(_call(routes, "POST", f"{AA}/plan", body={"new_data_date": "2026-11-30"}))
    kwargs = dict(service.calls[-1][1])
    assert kwargs["mode"] == RECALCULATE_BY_DURATION_TYPE
    assert kwargs["data_date_mode"] == DATA_DATE_PER_PROJECT


def test_the_plan_forwards_the_revision_when_the_envelope_names_one():
    routes, service, _, _ = _unit_routes()
    _payload(
        _call(
            routes,
            "POST",
            f"{AA}/plan",
            body={"new_data_date": "2026-11-30", "expected_settings_revision": "8"},
        )
    )
    assert service.calls[-1][1]["expected_settings_revision"] == 8
    # Without the field the preview request stays exactly what it was: digits are coerced,
    # an absent revision is not invented into a guard the caller never asked for.
    routes, service, _, _ = _unit_routes()
    _payload(_call(routes, "POST", f"{AA}/plan", body={"new_data_date": "2026-11-30"}))
    assert "expected_settings_revision" not in service.calls[-1][1]


def test_a_run_is_applied_with_the_sessions_actor_and_is_audited_from_the_receipt():
    routes, service, audit, sessions = _unit_routes()
    result = _payload(
        _call(
            routes,
            "POST",
            f"{AA}/run",
            body={"new_data_date": "2026-11-30", "expected_settings_revision": "8"},
        )
    )
    assert result["status"] == 200
    assert result["kind"] == "p6_apply_actuals_run"
    assert result["applied"]["data_date_moved_to"] == "2026-11-30"
    call = dict(service.calls[-1][1])
    assert call["actor_user_id"] == "u1"
    # A revision the window typed as a string still compares as a number.
    assert call["expected_settings_revision"] == 8
    assert call["new_data_date"] == "2026-11-30"
    event = audit.events[-1]
    assert event["action"] == "apply_actuals.run"
    assert event["entity_id"] == "aa-1"
    assert event["project_id"] == PROJECT
    assert event["tenant_id"] == "t1"
    assert event["detail"] == {
        "activities_updated": 2,
        "data_date_moved_to": "2026-11-30",
        "settings_revision": 8,
        "totals": RECEIPT["totals"],
        "content_sha256": RECEIPT["content_sha256"],
        "new_data_date": "2026-11-30",
        "recalculate_mode": RECALCULATE_BY_DURATION_TYPE,
        "data_date_mode": DATA_DATE_PER_PROJECT,
    }


def test_service_refusals_get_the_status_the_contract_promises():
    cases = [
        ("APPLY_ACTUALS_MODE_INVALID", 400),
        ("APPLY_ACTUALS_DATA_DATE_MODE_INVALID", 400),
        ("APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED", 400),
        ("APPLY_ACTUALS_DATA_DATE_NOT_FORWARD", 400),
        ("APPLY_ACTUALS_SETTINGS_REVISION_INVALID", 400),
        ("APPLY_ACTUALS_SETTINGS_MISSING", 409),
        ("APPLY_ACTUALS_SETTINGS_STALE", 409),
        ("APPLY_ACTUALS_WINDOW_EMPTY", 409),
        ("APPLY_ACTUALS_PERIOD_ALREADY_APPLIED", 409),
        ("APPLY_ACTUALS_ACTIVITY_WRITE_REFUSED", 409),
        ("APPLY_ACTUALS_RUN_UNREADABLE", 500),
    ]
    for code, status in cases:
        routes, service, audit, _ = _unit_routes()
        service.refusal = ("run", ApplyActualsError(code, {"why": code.lower()}))
        result = _payload(
            _call(routes, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30"})
        )
        assert result["status"] == status, code
        assert result["code"] == code
        assert result["message_key"] == "error.apply_actuals." + code[len("APPLY_ACTUALS_"):].lower()
        assert result["retryable"] is (status >= 500)
        if status < 409:
            assert audit.actions() == [], code
        else:
            assert audit.actions() == ["apply_actuals.refused"], code
            assert audit.events[-1]["entity_id"] == code


def test_a_refusal_that_is_only_a_bad_date_is_not_reported_as_an_attempt():
    routes, service, audit, _ = _unit_routes()
    service.refusal = ("plan", ApplyActualsError("APPLY_ACTUALS_DATE_REQUIRED", {"value": "''"}))
    result = _payload(_call(routes, "POST", f"{AA}/plan", body={"new_data_date": ""}))
    assert result["status"] == 400
    assert result["code"] == "APPLY_ACTUALS_DATE_REQUIRED"
    assert result["details"] == {"detail": {"value": "''"}}
    assert audit.actions() == []


def test_a_malformed_body_is_refused_before_the_service_is_asked():
    routes, service, _, _ = _unit_routes()
    for body in (b"not json", b"[1,2]", b"\xff\xfe"):
        response = routes.handle(
            "POST", f"{AA}/run", cookies={"cp_session": "good"}, body=body
        )
        result = _payload(response)
        assert result["status"] == 400, body[:8]
        assert result["code"] == "REQUEST_BODY_INVALID", body[:8]
    assert service.calls == []


def test_an_empty_body_still_reaches_the_service_which_names_the_missing_date():
    routes, service, _, _ = _unit_routes()
    service.refusal = ("run", ApplyActualsError("APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED"))
    result = _payload(routes.handle("POST", f"{AA}/run", cookies={"cp_session": "good"}))
    assert result["status"] == 400
    assert result["code"] == "APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED"
    assert service.calls[-1][0] == "run"


def test_the_transport_answers_verbs_and_tails_this_family_does_not_have():
    routes, service, _, _ = _unit_routes()
    cases = [
        ("PUT", f"{AA}/plan", {}),
        ("PATCH", f"{AA}", {}),
        ("DELETE", f"{AA}", {}),
        ("POST", f"{AA}", {"new_data_date": "2026-11-30"}),
        ("POST", f"{AA}/apply", {}),
        ("GET", f"{AA}/nonsense", None),
    ]
    for method, path, body in cases:
        response = _call(routes, method, path, body=body if body else None)
        result = _payload(response)
        assert result["status"] == 405, (method, path)
        assert result["code"] == "METHOD_NOT_ALLOWED", (method, path)
    assert service.calls == []


def test_an_audit_failure_never_loses_the_run_it_records():
    class _ExplodingAudit(_StubAudit):
        def record(self, **kwargs) -> None:
            raise RuntimeError("audit store unavailable")

    routes, service, audit, _ = _unit_routes(audit=_ExplodingAudit())
    result = _payload(
        _call(routes, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30"})
    )
    assert result["status"] == 200
    assert result["run_id"] == "aa-1"
    assert audit.events == []


# -- the WSGI half ---------------------------------------------------------


class _LifecycleStub:
    """Proves what the lifecycle router still answers, so "no shadowing" is measurable."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []

    def handle(self, method, path, *, cookies, body, headers):
        self.seen.append((method, path))
        return (404, {"Content-Type": "application/json"}, b'{"code":"LIFECYCLE_FALLBACK"}')


def _wsgi_app(routes=None, *, lifecycle=None, service=None):
    app = ProjectLifecycleWsgiApp(
        lifecycle or _LifecycleStub(),
        extra_routes=(
            routes
            or ApplyActualsHttpRoutes(
                service=service or _StubService(),
                sessions=_StubSessions(),
                authorization_policy=_StubPolicy(),
                audit_recorder=_StubAudit(),
            ),
        ),
    )
    return app


def _request(app, method: str, path: str, *, query: str = "", cookies="cp_session=good", body: dict | None = None):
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


def test_the_wsgi_adapter_carries_the_dialogs_query_string_to_the_family():
    service = _StubService()
    app = _wsgi_app(service=service)
    status, payload = _request(app, "GET", f"{AA}/runs", query="limit=7")
    assert status == "200 OK", payload
    assert payload["kind"] == "p6_apply_actuals_run_list"
    # Without the adapter naming this family, limit would silently become the default.
    assert service.calls[-1] == ("list_runs", {"limit": 7, "project_id": PROJECT})

    status, payload = _request(app, "GET", AA, query="project_name=Line%20Three")
    assert status == "200 OK"
    assert service.calls[-1] == ("row", {"project_name": "Line Three", "project_id": PROJECT})

    status, payload = _request(app, "GET", f"{AA}/runs", query="limit=nonsense")
    assert status == "400 Bad Request", payload
    assert payload["code"] == "APPLY_ACTUALS_LIMIT_INVALID"


def test_a_posted_run_through_the_wsgi_adapter_writes_and_audit_trails_once():
    audit = _StubAudit()
    routes = ApplyActualsHttpRoutes(
        service=_StubService(),
        sessions=_StubSessions(),
        authorization_policy=_StubPolicy(),
        audit_recorder=audit,
    )
    app = _wsgi_app(routes=routes)
    status, payload = _request(
        app, "POST", f"{AA}/run", body={"new_data_date": "2026-11-30", "expected_settings_revision": 8}
    )
    assert status == "200 OK", payload
    assert payload["run_id"] == "aa-1"
    assert payload["applied"]["activities_updated"] == 2
    status, payload = _request(
        app, "POST", f"{AA}/plan", body={"new_data_date": "2026-11-30"}
    )
    assert status == "200 OK", payload
    assert payload["writes"] is False
    assert [event["action"] for event in audit.events] == ["apply_actuals.run", "apply_actuals.plan"]


def test_mounting_this_family_cannot_shadow_a_lifecycle_route():
    lifecycle = _LifecycleStub()
    service = _StubService()
    app = _wsgi_app(service=service, lifecycle=lifecycle)
    for method, path in (
        ("GET", "/api/projects/P-1/p6/leveling-log"),
        ("GET", "/api/projects/P-1/p6/global-changes"),
        ("POST", "/api/projects/P-1/p6/comparisons"),
        ("GET", "/api/projects/P-1"),
    ):
        status, payload = _request(app, method, path)
        assert payload["code"] == "LIFECYCLE_FALLBACK", path
        assert status == "404 Not Found", path
    assert service.calls == []
    assert [entry[1] for entry in lifecycle.seen] == [
        "/api/projects/P-1/p6/leveling-log",
        "/api/projects/P-1/p6/global-changes",
        "/api/projects/P-1/p6/comparisons",
        "/api/projects/P-1",
    ]


def test_an_anonymous_request_through_the_adapter_never_reaches_the_service():
    service = _StubService()
    app = _wsgi_app(service=service)
    status, payload = _request(app, "POST", f"{AA}/run", cookies="", body={"new_data_date": "2026-11-30"})
    assert status == "401 Unauthorized", payload
    assert payload["code"] == "SESSION_REQUIRED"
    assert service.calls == []


def test_the_namespace_the_routes_module_advertises_is_the_one_the_gate_table_names():
    assert APPLY_ACTUALS_NAMESPACE == "apply-actuals"
    rule = next(rule for rule in GATE_RULES if rule.key == "project.apply_actuals")
    assert "apply-actuals" in rule.route
    assert rule.v26_page == 489 and rule.help_page == 69
    assert routes_module._LIST_LIMIT_MAX == MAX_LIST_LIMIT == 200
    assert DEFAULT_LIST_LIMIT < routes_module._LIST_LIMIT_MAX
