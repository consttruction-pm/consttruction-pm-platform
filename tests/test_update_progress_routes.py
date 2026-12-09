"""Transport evidence for Update Progress (PRO-001).

Two halves, in the shape this line's earlier families established. The unit half drives
:class:`UpdateProgressHttpRoutes` against stub collaborators, so the *transport* decisions are proven
without a database: which path the family claims, which gate answers a write and in what precedence,
which refusal becomes which status, and what the audit trail looks like for an Apply. The WSGI half
mounts the family through :class:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp`, because this
dialog's requests are query-string requests (``?new_data_date=``, ``?limit=``, ``?project_name=``) and
the adapter only carries a query string for families it names.

Help basis (G57535-02, Ch.6 printed "Page 13 of 61" and Ch.14 printed "Page 181 of 187"): the dialog
shows the Current Data Date, takes a New Data Date, offers the two scopes and the recalculate switch,
and Apply writes the promised rows.

Permission basis: the reference product's Admin > Project matrix names no "Update Progress" box, so
both POSTs answer to the box that owns bulk actuals — "Apply Actuals option … Determines whether the
profile will enable users to apply actuals to activities in a project" — asserted here against the
real gate table, not a stub.
"""

from __future__ import annotations

import json
from pathlib import Path

import construction_pm.http.update_progress_routes as routes_module
from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.update_progress_routes import (
    UPDATE_PROGRESS_NAMESPACE,
    UpdateProgressHttpRoutes,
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
from construction_pm.update_progress import (
    P6_UPDATE_PROGRESS_CONTRACT,
    RECALCULATE_ALWAYS,
    RECALCULATE_BY_DURATION_TYPE,
    SCOPE_ALL_HIGHLIGHTED,
    SCOPE_SELECTED,
    UpdateProgressError,
)
from construction_pm.update_progress_persistence import DEFAULT_LIST_LIMIT, MAX_LIST_LIMIT

PROJECT = "P-1"
UP = f"/api/projects/{PROJECT}/p6/{UPDATE_PROGRESS_NAMESPACE}"
HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)

RECEIPT = {
    "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
    "kind": "p6_update_progress_run",
    "run_id": "up-1",
    "actor_user_id": "u1",
    "requested_at": "2026-02-01T09:00:00+00:00",
    "scope_mode": SCOPE_ALL_HIGHLIGHTED,
    "recalculate_mode": RECALCULATE_BY_DURATION_TYPE,
    "previous_data_date": "2026-01-15",
    "new_data_date": "2026-01-31",
    "settings_revision": 2,
    "updated_activity_ids": ["A100", "A200"],
    "progress_event_ids": ["A100@2", "A200@2"],
    "totals": {"considered": 4, "in_scope": 2, "changed": 2, "refused": 2, "days_moved": 16},
    "content_sha256": "a" * 64,
    "plan": {"kind": "p6_update_progress_plan"},
    "applied": {
        "activities_updated": 2,
        "assignment_units_updated": 1,
        "progress_events_recorded": 2,
        "data_date_moved_to": "2026-01-31",
        "settings_revision": 2,
    },
}


class _StubPlan:
    """The service's plan object is only asked for its envelope here; the arithmetic belongs to
    ``tests/test_update_progress.py`` and the writes to the composition suite."""

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs

    def to_payload(self) -> dict:
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_plan",
            "new_data_date": str(self.kwargs.get("new_data_date")),
            "scope_mode": self.kwargs.get("scope_mode"),
            "recalculate_mode": self.kwargs.get("recalculate_mode"),
            "rows": [],
            "counts": {"considered": 0, "in_scope": 0, "changed": 0, "refused": 0},
        }

    def content_sha256(self) -> str:
        return "b" * 64


class _StubService:
    """Records what the router asked for, so "refused before any arithmetic" is provable."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.refusal: tuple[str, UpdateProgressError] | None = None

    def _refuse_if(self, name: str) -> None:
        if self.refusal is not None and self.refusal[0] == name:
            raise self.refusal[1]

    def row(self, scope, *, project_name=None, auth_context=None) -> dict:
        self._refuse_if("row")
        self.calls.append(
            ("row", {"project_name": project_name, "project_id": scope.project_id,
                     "auth": type(auth_context).__name__})
        )
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_row",
            "project_id": scope.project_id,
            "current_data_date": "2026-01-15",
            "settings_revision": 1,
        }

    def catalogue(self) -> dict:
        self.calls.append(("catalogue", {}))
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_catalogue",
        }

    def counts(self, scope, *, new_data_date, auth_context=None) -> dict:
        self._refuse_if("counts")
        self.calls.append(("counts", {"new_data_date": new_data_date}))
        # The real service answers this read bare, with no ``kind`` and no ``contract_version``
        # (see the wire capture of ``UpdateProgressService.counts``), so the stub does too. The
        # client therefore reads the four counters by field type instead of by envelope.
        return {
            "highlighted": 2,
            "refused": 2,
            "facts": 4,
            "facts_source": "published-schedule-facts",
        }

    def list_runs(self, scope, *, limit=DEFAULT_LIST_LIMIT) -> dict:
        self._refuse_if("list_runs")
        self.calls.append(("list_runs", {"limit": limit}))
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_run_list",
            "count": 1,
            "runs": [{"run_id": "up-1"}],
        }

    def open_run(self, scope, run_id) -> dict:
        self._refuse_if("open_run")
        self.calls.append(("open_run", {"run_id": run_id}))
        if run_id == "up-missing":
            raise UpdateProgressError("UPDATE_PROGRESS_RUN_NOT_FOUND", {"run_id": run_id})
        if run_id == "up-tampered":
            raise UpdateProgressError("UPDATE_PROGRESS_RUN_TAMPERED", {"run_id": run_id})
        return {
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
            "kind": "p6_update_progress_run",
            "run_id": run_id,
        }

    def plan(self, scope, **kwargs) -> _StubPlan:
        # Recorded before the refusal so a stub can prove the router never got as far as arithmetic.
        self.calls.append(("plan", dict(kwargs)))
        self._refuse_if("plan")
        return _StubPlan(**kwargs)

    def run(self, scope, **kwargs) -> dict:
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
        reason: str = "profile-denied",
    ) -> None:
        self.module_allowed = module_allowed
        self.mutation_allowed = mutation_allowed
        self.reason = reason
        self.routes: list[object] = []
        self.modules: list[dict] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(self.module_allowed, "module-granted" if self.module_allowed else "module-denied")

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
) -> tuple[UpdateProgressHttpRoutes, _StubService, _StubAudit, _StubSessions]:
    stub_service = service or _StubService()
    stub_audit = audit or _StubAudit()
    stub_sessions = sessions or _StubSessions()
    return (
        UpdateProgressHttpRoutes(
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


def test_the_family_claims_its_own_namespace_and_nothing_else() -> None:
    routes, _, _, _ = _unit_routes()
    assert _parse_scope(UP) == (PROJECT, [])
    # A run id reaches the router still encoded; the read decodes it, the scope parse does not.
    assert _parse_scope(f"{UP}/runs/up%201") == (PROJECT, ["runs", "up%201"])
    assert _parse_scope(f"{UP}/counts?new_data_date=2026-01-31") == (PROJECT, ["counts"])
    assert routes.owns(f"{UP}/plan") is True
    for foreign in (
        "/api/projects/P-1",
        "/api/projects/P-1/p6",
        "/api/projects/P-1/p6/apply-actuals",
        "/api/projects/P-1/p6/update-progress-extra",
        "/api/projects/p6/update-progress",
        "/api/forms/update-progress",
    ):
        assert routes.owns(foreign) is False, foreign
        assert routes.handle("GET", foreign, cookies={"cp_session": "good"}) is None


def test_anonymous_and_unknown_sessions_are_answered_before_anything_is_read() -> None:
    routes, service, audit, sessions = _unit_routes()
    for cookies in ({}, {"cp_session": "wrong"}):
        result = _payload(_call(routes, "GET", UP, cookies=cookies))
        assert result["status"] == 401, cookies
        assert result["code"] == "SESSION_REQUIRED"
        assert result["contract_version"] == P6_UPDATE_PROGRESS_CONTRACT
        assert result["retryable"] is False
    assert service.calls == []
    assert sessions.opened == []
    assert audit.events == []


def test_a_project_the_session_cannot_open_says_nothing_about_the_project() -> None:
    routes, service, _, _ = _unit_routes(sessions=_StubSessions(openable=False))
    result = _payload(_call(routes, "GET", UP))
    assert result["status"] == 403
    assert result["code"] == "AUTHORIZATION_DENIED"
    assert service.calls == []
    assert "P-1" not in json.dumps(result)


def test_a_cross_scope_authorization_context_is_refused_before_the_family_runs() -> None:
    routes, service, audit, _ = _unit_routes(
        sessions=_StubSessions(context=_StubContext(cross_scope=True))
    )
    result = _payload(_call(routes, "POST", f"{UP}/run", body={"new_data_date": "2026-01-31"}))
    assert result["status"] == 403
    assert result["code"] == "CROSS_SCOPE_ACCESS"
    assert service.calls == []
    assert audit.events == []


def test_a_read_needs_the_ordinary_project_read_and_says_so() -> None:
    routes, service, audit, _ = _unit_routes(read_allowed=False)
    result = _payload(_call(routes, "GET", UP))
    assert result["status"] == 403
    assert result["code"] == "AUTHORIZATION_DENIED"
    assert service.calls == []
    # A denied read is not an attempt against a privilege box, so it writes no security row.
    assert audit.events == []


# -- the Engineering module gate -------------------------------------------


def test_an_assigned_profile_decides_before_the_coarse_role() -> None:
    """A viewer whose profile carries the Apply Actuals box can still preview the arithmetic; the
    role that says "no project writes" is not consulted once the matrix says yes."""

    admin = _StubAdministration(module_allowed=True, mutation_allowed=True)
    routes, service, audit, _ = _unit_routes(
        write_allowed=False, read_allowed=False, administration_api=admin
    )
    result = _payload(_call(routes, "POST", f"{UP}/plan", body={"new_data_date": "2026-01-31"}))
    assert result["status"] == 200
    assert [call[0] for call in service.calls] == ["plan"]
    assert admin.routes and admin.routes[0].key == "project.apply_actuals"
    assert audit.actions() == ["update_progress.plan"]
    # A denied read for that same profile is the coarse role's answer, not a privilege-box row.
    denied = _payload(_call(routes, "GET", UP))
    assert denied["status"] == 403
    assert denied["code"] == "AUTHORIZATION_DENIED"
    assert audit.actions() == ["update_progress.plan"]


def test_the_engineering_module_gate_answers_before_the_dialog_row_is_read() -> None:
    admin = _StubAdministration(module_allowed=False)
    routes, service, audit, _ = _unit_routes(administration_api=admin)
    result = _payload(_call(routes, "GET", UP))
    assert result["status"] == 403
    assert result["code"] == MODULE_DENIED
    assert service.calls == []
    assert admin.modules and admin.modules[0]["user_id"] == "u1"
    assert audit.actions() == ["module.denied"]


def test_the_module_gate_does_not_swallow_a_privilege_denial_of_its_own() -> None:
    admin = _StubAdministration(module_allowed=True, mutation_allowed=False)
    routes, service, audit, _ = _unit_routes(administration_api=admin)
    result = _payload(_call(routes, "POST", f"{UP}/run", body={"new_data_date": "2026-01-31"}))
    assert result["status"] == 403
    # "profile-denied" is the administration matrix speaking, not the coarse role.
    assert result["code"] == PRIVILEGE_DENIED
    assert service.calls == []
    assert audit.actions() == ["privilege.denied"]


def test_the_gate_table_binds_this_family_to_the_apply_actuals_box() -> None:
    """Help names no separate Update Progress privilege, so nothing is invented here: the writes
    answer to the box that governs applying actuals to activity rows."""

    run_route = route_privilege("POST", f"{UP}/run", b"{}", project_id=PROJECT)
    plan_route = route_privilege("POST", f"{UP}/plan", b"{}", project_id=PROJECT)
    assert run_route is not None and plan_route is not None
    assert run_route.key == plan_route.key == "project.apply_actuals"
    assert route_privilege("GET", UP, b"", project_id=PROJECT) is None
    namespaces = {rule.namespace for rule in GATE_RULES}
    assert UPDATE_PROGRESS_NAMESPACE in namespaces
    for verb in ("POST", "PUT", "PATCH", "DELETE"):
        assert route_privilege(verb, UP, b"{}", project_id=PROJECT) is not None, verb


# -- reads -----------------------------------------------------------------


def test_the_dialog_row_names_the_project_and_the_authorization_context_it_carried() -> None:
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", f"{UP}?project_name=Tower%20A"))
    assert result["status"] == 200
    assert result["kind"] == "p6_update_progress_row"
    name, auth_type = service.calls[0][1]["project_name"], service.calls[0][1]["auth"]
    # The tail is decoded once, at the edge, and the service gets the real context object.
    assert name == "Tower A"
    assert auth_type == "AuthorizationContext"


def test_the_catalogue_is_answered_without_reading_a_project() -> None:
    routes, service, _, sessions = _unit_routes()
    result = _payload(_call(routes, "GET", f"{UP}/catalogue"))
    assert result["status"] == 200
    assert result["kind"] == "p6_update_progress_catalogue"
    # The switches and limitations come from the contract, not from this project's rows.
    assert [call[0] for call in service.calls] == ["catalogue"]
    assert sessions.opened == [("good", PROJECT)]


def test_counts_refuse_a_missing_new_data_date_before_asking_the_service() -> None:
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", f"{UP}/counts"))
    assert result["status"] == 400
    assert result["code"] == "UPDATE_PROGRESS_NEW_DATA_DATE_MISSING"
    assert result["message_key"] == "error.update_progress.new_data_date_missing"
    assert service.calls == []


def test_counts_pass_the_date_the_dialog_is_still_previewing() -> None:
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", f"{UP}/counts?new_data_date=2026-01-31"))
    assert result["status"] == 200
    assert result["highlighted"] == 2 and result["refused"] == 2
    assert result["facts"] == 4 and result["facts_source"] == "published-schedule-facts"
    # The one read the client parses by field type instead of by envelope: a bare answer, so the
    # document carries no ``kind`` and no ``contract_version`` key at all.
    assert "kind" not in result and "contract_version" not in result
    assert service.calls == [("counts", {"new_data_date": "2026-01-31"})]


def test_the_runs_register_pages_only_within_the_agreed_window() -> None:
    routes, service, _, _ = _unit_routes()
    for query, expected in (("", DEFAULT_LIST_LIMIT), ("limit=5", 5), (f"limit={MAX_LIST_LIMIT}", MAX_LIST_LIMIT)):
        result = _payload(_call(routes, "GET", f"{UP}/runs?{query}"))
        assert result["status"] == 200, query
        assert service.calls[-1] == ("list_runs", {"limit": expected}), query
    for query in ("limit=0", "limit=-3", "limit=abc", f"limit={MAX_LIST_LIMIT + 1}"):
        result = _payload(_call(routes, "GET", f"{UP}/runs?{query}"))
        assert result["status"] == 400, query
        assert result["code"] == "UPDATE_PROGRESS_LIMIT_INVALID", query
    assert [call[0] for call in service.calls].count("list_runs") == 3


def test_a_run_id_is_decoded_once_and_an_unreachable_tail_is_not_invented() -> None:
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "GET", f"{UP}/runs/up%201"))
    assert result["status"] == 200
    assert service.calls[-1] == ("open_run", {"run_id": "up 1"})
    assert _payload(_call(routes, "GET", f"{UP}/spotlight"))["status"] == 405


def test_a_missing_receipt_is_404_and_a_tampered_one_is_500_and_only_the_latter_is_audited() -> None:
    """A receipt that is not there is a navigation problem; a receipt whose rows no longer match
    their own hash is an integrity problem, and only an integrity problem leaves a security trail."""

    routes, _, audit, _ = _unit_routes()
    missing = _payload(_call(routes, "GET", f"{UP}/runs/up-missing"))
    assert missing["status"] == 404
    assert missing["code"] == "UPDATE_PROGRESS_RUN_NOT_FOUND"
    assert missing["retryable"] is False
    assert audit.events == []
    tampered = _payload(_call(routes, "GET", f"{UP}/runs/up-tampered"))
    assert tampered["status"] == 500
    assert tampered["retryable"] is True
    assert tampered["available_actions"] == ["retry"]
    assert [event["action"] for event in audit.events] == ["update_progress.refused"]
    assert audit.events[0]["entity_id"] == "UPDATE_PROGRESS_RUN_TAMPERED"
    assert audit.events[0]["detail"]["request"] == "runs"


# -- writes ----------------------------------------------------------------


def test_only_the_two_post_tails_exist_and_gets_stay_reads() -> None:
    routes, service, _, _ = _unit_routes()
    for tail in ("", "counts", "runs", "catalogue"):
        path = f"{UP}/{tail}".rstrip("/")
        assert _payload(_call(routes, "POST", path, body={}))["status"] == 405, path
    assert _payload(_call(routes, "PUT", f"{UP}/run", body={}))["status"] == 405
    assert service.calls == []


def test_a_body_that_is_not_an_object_is_refused_at_the_edge() -> None:
    routes, service, _, _ = _unit_routes()
    for body in (b"not json", b'"a date"', b"[]", b"5", b"\xff\xfe"):
        result = _payload(routes.handle("POST", f"{UP}/plan", cookies={"cp_session": "good"}, body=body))
        assert result["status"] == 400, body
        assert result["code"] == "REQUEST_BODY_INVALID", body
    assert service.calls == []


def test_selected_ids_that_are_not_a_list_of_ids_never_reach_the_service() -> None:
    routes, service, _, _ = _unit_routes()
    for value in ({"a": 1}, "A100", [None], [{"id": "A100"}], [True]):
        result = _payload(
            _call(
                routes,
                "POST",
                f"{UP}/plan",
                body={"new_data_date": "2026-01-31", "selected_activity_ids": value},
            )
        )
        assert result["status"] == 400, value
        assert result["code"] == "UPDATE_PROGRESS_SELECTED_IDS_INVALID", value
    assert service.calls == []


def test_a_plan_preview_writes_nothing_and_says_so_in_its_own_envelope() -> None:
    routes, service, audit, _ = _unit_routes()
    result = _payload(
        _call(
            routes,
            "POST",
            f"{UP}/plan",
            body={"new_data_date": "2026-01-31", "scope_mode": SCOPE_SELECTED,
                  "recalculate_mode": RECALCULATE_ALWAYS, "selected_activity_ids": ["A300", " A100 "]},
        )
    )
    assert result["status"] == 200
    assert result["writes"] is False
    assert result["content_sha256"] == "b" * 64
    kwargs = service.calls[0][1]
    assert kwargs["scope_mode"] == SCOPE_SELECTED
    assert kwargs["recalculate_mode"] == RECALCULATE_ALWAYS
    # ids arrive trimmed and in the client's order; the defaults are the dialog's own two switches.
    assert kwargs["selected_ids"] == ("A300", "A100")
    assert kwargs["auth_context"].__class__.__name__ == "AuthorizationContext"
    assert audit.actions() == ["update_progress.plan"]


def test_plan_defaults_are_the_help_radio_buttons_not_an_empty_body() -> None:
    routes, service, _, _ = _unit_routes()
    result = _payload(_call(routes, "POST", f"{UP}/plan", body={"new_data_date": "2026-01-31"}))
    assert result["status"] == 200
    kwargs = service.calls[0][1]
    assert kwargs["scope_mode"] == SCOPE_ALL_HIGHLIGHTED
    assert kwargs["recalculate_mode"] == RECALCULATE_BY_DURATION_TYPE
    # No revision in the envelope means "show me the arithmetic", not "assume the row is current".
    assert "expected_settings_revision" not in kwargs


def test_a_revision_written_as_digits_in_text_is_still_the_compare_and_set_number() -> None:
    routes, service, _, _ = _unit_routes()
    _payload(_call(routes, "POST", f"{UP}/plan", body={"new_data_date": "2026-01-31",
                                                       "expected_settings_revision": "8"}))
    assert service.calls[0][1]["expected_settings_revision"] == 8
    service = _StubService()
    service.refusal = (
        "plan",
        UpdateProgressError("UPDATE_PROGRESS_SETTINGS_REVISION_INVALID", {"expected_settings_revision": "x"}),
    )
    routes, _, _, _ = _unit_routes(service)
    result = _payload(_call(routes, "POST", f"{UP}/plan", body={"new_data_date": "2026-01-31",
                                                                "expected_settings_revision": "x"}))
    assert result["status"] == 400
    assert result["code"] == "UPDATE_PROGRESS_SETTINGS_REVISION_INVALID"


def test_a_stale_revision_on_a_run_is_a_conflict_with_a_security_row() -> None:
    service = _StubService()
    service.refusal = (
        "run",
        UpdateProgressError("UPDATE_PROGRESS_SETTINGS_STALE", {"record_revision": 4}),
    )
    routes, _, audit, _ = _unit_routes(service)
    result = _payload(
        _call(routes, "POST", f"{UP}/run", body={"new_data_date": "2026-01-31",
                                                 "expected_settings_revision": 1})
    )
    assert result["status"] == 409
    assert result["code"] == "UPDATE_PROGRESS_SETTINGS_STALE"
    assert result["details"] == {"detail": {"record_revision": 4}}
    assert [event["action"] for event in audit.events] == ["update_progress.refused"]
    assert audit.events[0]["entity_id"] == "UPDATE_PROGRESS_SETTINGS_STALE"


def test_a_written_run_is_audited_with_the_numbers_an_assembler_cares_about() -> None:
    routes, service, audit, _ = _unit_routes()
    result = _payload(
        _call(routes, "POST", f"{UP}/run", body={"new_data_date": "2026-01-31",
                                                 "expected_settings_revision": 1})
    )
    assert result["status"] == 200
    assert result["kind"] == "p6_update_progress_run"
    kwargs = service.calls[0][1]
    assert kwargs["actor_user_id"] == "u1"
    assert kwargs["auth_context"].__class__.__name__ == "AuthorizationContext"
    assert len(service.calls) == 1
    event = audit.events[-1]
    assert event["action"] == "update_progress.run"
    assert event["entity_id"] == "up-1"
    assert event["entity_kind"] == "update_progress"
    detail = event["detail"]
    assert detail["activities_updated"] == 2
    assert detail["assignment_units_updated"] == 1
    assert detail["progress_events_recorded"] == 2
    assert detail["data_date_moved_to"] == "2026-01-31"
    assert detail["totals"]["days_moved"] == 16
    assert detail["content_sha256"] == "a" * 64
    # The whole receipt is not audit payload material: no plan body, no activity id lists.
    assert "plan" not in detail and "updated_activity_ids" not in detail


# -- the WSGI half ---------------------------------------------------------


class _LifecycleStub:
    """The lifecycle router keeps answering every path it answered before this family was mounted.

    ``handle`` returns its own not-found envelope so the "did the new family shadow anything"
    question is answerable; any other attribute on it would mean this unit reached into transport
    code it does not own.
    """

    def handle(self, method: str, path: str, **kwargs):
        return (
            404,
            {"Content-Type": "application/json; charset=utf-8"},
            b'{"code":"ROUTE_NOT_FOUND"}',
        )

    def __getattr__(self, name: str):
        raise AssertionError(f"lifecycle should not be reached: {name}")


def _wsgi_app(routes) -> ProjectLifecycleWsgiApp:
    return ProjectLifecycleWsgiApp(_LifecycleStub(), extra_routes=(routes,))


def _request(app, method: str, path: str, *, query: str = "", cookies="cp_session=good",
             body: dict | None = None):
    from io import BytesIO

    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "HTTP_COOKIE": cookies,
        "CONTENT_LENGTH": str(len(payload)),
        "wsgi.input": BytesIO(payload),
    }
    captured: dict = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    body_out = b"".join(app(environ, start_response))
    status_line = captured["status"]
    return {
        "status": int(status_line.split()[0]),
        "status_line": status_line,
        **json.loads(body_out or b"{}"),
    }


def test_the_wsgi_adapter_carries_this_family_query_string_to_the_dialog() -> None:
    service = _StubService()
    routes, _, _, _ = _unit_routes(service)
    app = _wsgi_app(routes)
    # The dialog row asks for its project by name while the workspace still holds the id.
    row = _request(app, "GET", UP, query="project_name=Tower%20A")
    assert row["status"] == 200, row
    assert row["status_line"] == "200 OK"
    assert service.calls[-1][0] == "row"
    assert service.calls[-1][1]["project_name"] == "Tower A"
    # Counts and the register both live in the query string; neither is answered by the row.
    counts = _request(app, "GET", f"{UP}/counts", query="new_data_date=2026-01-31")
    assert counts["status"] == 200
    assert counts["highlighted"] == 2 and "kind" not in counts
    assert service.calls[-1] == ("counts", {"new_data_date": "2026-01-31"})
    listed = _request(app, "GET", f"{UP}/runs", query="limit=7")
    assert listed["status"] == 200
    assert service.calls[-1] == ("list_runs", {"limit": 7})


def test_the_family_does_not_shadow_the_apply_actuals_namespace_it_borrows_a_box_from() -> None:
    service = _StubService()
    routes, _, _, _ = _unit_routes(service)
    app = _wsgi_app(routes)
    foreign = _request(app, "GET", f"/api/projects/{PROJECT}/p6/apply-actuals")
    # Nothing in this family answers an apply-actuals path, so the adapter moves on rather than 404ing.
    assert foreign["code"] == "ROUTE_NOT_FOUND", foreign
    assert service.calls == []


def test_the_dialog_reaches_the_same_routes_over_sockets_as_the_unit_half() -> None:
    service = _StubService()
    routes, _, _, _ = _unit_routes(service)
    app = _wsgi_app(routes)
    assert _request(app, "GET", UP)["status"] == 200
    refused = _request(app, "GET", f"{UP}/counts")
    assert refused["status"] == 400
    assert refused["code"] == "UPDATE_PROGRESS_NEW_DATA_DATE_MISSING"
    planned = _request(app, "POST", f"{UP}/plan", body={"new_data_date": "2026-01-31"})
    assert planned["status"] == 200 and planned["writes"] is False
    anonymous = _request(app, "GET", UP, cookies="")
    assert anonymous["status"] == 401, anonymous
    assert anonymous["code"] == "SESSION_REQUIRED"


# -- the Help text this family quotes --------------------------------------


def test_every_quoted_help_sentence_is_in_the_committed_pages_file() -> None:
    """The dialog's labels and refusals quote G57535-02. If the committed text stops containing
    them, the citation in the module docstrings is wrong and this line's evidence is too.

    The PDF extraction wraps sentences across lines, so both sides are compared with whitespace
    collapsed; the wording itself is not adjusted to make a match.
    """

    if not HELP_TEXT.exists():
        raise AssertionError(f"committed Help text is missing at {HELP_TEXT}")
    pages = " ".join(HELP_TEXT.read_bytes().decode("utf-8", "replace").split())
    for fragment in (
        "the activities that fall between the last data date and the new data date",
        "update the remaining units according to the new data date",
        "changes Current Data date to the New Data Date you specify",
        "At Complete Units(or Cost) = Actual Units(or Cost) + Remaining Units(or Cost)",
        "spotlighted or selected activities",
    ):
        assert fragment in pages, fragment


def test_the_family_exports_the_namespace_the_composition_mounts() -> None:
    assert routes_module.UPDATE_PROGRESS_NAMESPACE == "update-progress"
    assert "UpdateProgressHttpRoutes" in routes_module.__all__
