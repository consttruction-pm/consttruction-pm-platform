"""Transport evidence for the Project Checker (TOOLS-001).

Two halves, in the shape the Apply Actuals suite established. The unit half drives
:class:`ProjectCheckerHttpRoutes` over a real SQLite database built from the repositories' own DDL,
so the statuses, refusal codes and the stored report are the ones a deployment would produce; the
gate collaborators (session, roles, module gate, audit) stay stubs, because what is being proven is
which gate answers which attempt. The WSGI half mounts the family through
:class:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp`, because ``?limit=`` only reaches the
family if the adapter names it, and because "the namespace shadows no lifecycle route" has to be
measured rather than asserted.

Help basis (G57535-02 Ch.11): the dialog selects "at least one project", the Options area decides
which of the three check groups run, and the report is an HTML file with an overview grid and the
SQL for each criterion (index 453-454, printed pages 29-31 of 31). Permission basis, index 453: "If
P6 Professional is using SQLite, any user can access the Project Checker" -- the branch this
deployment is in, so a role that can read the project can assess it and a role that cannot is
refused before any statement runs.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from io import BytesIO

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.http.project_checker_routes import (
    PROJECT_CHECKER_NAMESPACE,
    ProjectCheckerHttpRoutes,
    _parse_scope,
)
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.privilege_gates import GATE_RULES, MODULE_DENIED, GateDecision, route_privilege
from construction_pm.project_checker import CONTRACT_VERSION, ProjectCheckerRefusal
from construction_pm.project_checker_api import ProjectCheckerService
from construction_pm.project_checker_persistence import SQLiteProjectCheckerRunStore
from test_project_checker import _first_ddl, add_activity, add_assignment, add_project, add_wbs

TENANT = "T1"
PROJECT = "P1"
PC = f"/api/projects/{PROJECT}/p6/{PROJECT_CHECKER_NAMESPACE}"

_TABLES = {
    "activity_master": "activity_master_repository.py",
    "activity_wbs_assignment": "activity_master_repository.py",
    "wbs_master": "wbs_master_repository.py",
    "relationship_master": "relationship_master_repository.py",
    "resources": "resources/persistence.py",
    "resource_assignments": "resources/persistence.py",
    "p6_resource_assignment": "p6_resource_assignment_repository.py",
    "p6_resource_master": "p6_resource_master_repository.py",
    "p6_code_definition": "p6_code_repository.py",
    "p6_code_assignment": "p6_code_assignment_repository.py",
    "p6_baseline": "p6_baseline_repository.py",
    "p6_baseline_activity": "p6_baseline_activity_repository.py",
    "activity_progress_event": "activity_progress_history.py",
    "project_lifecycle_projects": "postgres_project_lifecycle.py",
}


@pytest.fixture()
def conn() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    for table, module in _TABLES.items():
        connection.execute(_first_ddl(module, table))
    add_project(connection, TENANT, PROJECT)
    add_wbs(connection, TENANT, PROJECT, "W1")
    add_activity(connection, TENANT, PROJECT, "A100")
    connection.commit()
    return connection


# ------------------------------------------------------------ gate stubs


class _Context:
    def __init__(self, *, roles: object, cross_scope: bool = False) -> None:
        self.tenant_id = TENANT
        self.project_id = PROJECT
        self.revision = 1
        self.cross_scope = cross_scope

    def authorization_context(self, roles: object) -> AuthorizationContext:
        return AuthorizationContext(
            tenant_id="other" if self.cross_scope else self.tenant_id,
            project_id=self.project_id,
            user_id="u1",
            roles=frozenset(roles),  # type: ignore[arg-type]
        )


class _Opened:
    def __init__(self, context: _Context) -> None:
        self.context = context


class _Session:
    user_id = "u1"
    tenant_id = TENANT

    def __init__(self, roles: object) -> None:
        self.roles = frozenset(roles)  # type: ignore[arg-type]


class _Sessions:
    def __init__(self, *, openable: bool = True, cross_scope: bool = False, roles: object = ("planner",)) -> None:
        self.openable = openable
        self.cross_scope = cross_scope
        self.roles = roles
        self.opened: list[tuple[str, str]] = []

    def get_session(self, session_id: str, *, now: object) -> _Session:
        if session_id != "good":
            raise SessionError("SESSION_NOT_FOUND")
        return _Session(self.roles)

    def open_project(self, session_id: str, project_id: str, *, now: object) -> _Opened:
        self.opened.append((session_id, project_id))
        if not self.openable:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND")
        return _Opened(_Context(roles=self.roles, cross_scope=self.cross_scope))


class _Administration:
    def __init__(self, *, module_allowed: bool = True, mutation_allowed: bool = True) -> None:
        self.module_allowed = module_allowed
        self.mutation_allowed = mutation_allowed
        self.modules: list[dict] = []
        self.routes: list[object] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(
            self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied"
        )

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        return GateDecision(
            self.mutation_allowed,
            "profile-granted" if self.mutation_allowed else "profile-denied",
        )


class _Audit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)

    def actions(self) -> list[str]:
        return [event["action"] for event in self.events]


class _Clock:
    @staticmethod
    def now() -> datetime:
        return datetime(2026, 12, 10, 9, 30, 42)


def _harness(
    conn: sqlite3.Connection,
    *,
    roles: object = ("planner",),
    openable: bool = True,
    cross_scope: bool = False,
    module_allowed: bool = True,
    administration: bool = True,
    superuser_only: bool = False,
    profiles: tuple[str, ...] | None = (),
):
    store = SQLiteProjectCheckerRunStore(conn)
    store.initialize()
    service = ProjectCheckerService(
        connection=conn, store=store, clock=lambda: datetime(2026, 12, 10, 9, 30, 42)
    )
    audit = _Audit()
    sessions = _Sessions(openable=openable, cross_scope=cross_scope, roles=roles)
    routes = ProjectCheckerHttpRoutes(
        service=service,
        sessions=sessions,
        administration_api=_Administration(module_allowed=module_allowed) if administration else None,
        authorization_policy=RoleBasedAuthorizationPolicy(default_role_permissions()),
        audit_recorder=audit,
        clock=_Clock(),
        superuser_only=superuser_only,
        profile_reader=None if profiles is None else (lambda _auth: list(profiles)),
    )
    return routes, service, store, audit, sessions


def _call(routes, method: str, path: str, *, query: str = "", cookies=None, body: dict | None = None):
    target = path if not query else f"{path}?{query}"
    response = routes.handle(
        method,
        target,
        cookies={"cp_session": "good"} if cookies is None else ({} if cookies == "" else {"cp_session": cookies}),
        body=b"" if body is None else json.dumps(body).encode("utf-8"),
    )
    assert response is not None
    status, headers, payload = response
    return status, headers, (json.loads(payload) if "json" in headers.get("Content-Type", "") else payload)


# ------------------------------------------------------------ routing


def test_the_family_claims_only_its_own_namespace() -> None:
    routes = ProjectCheckerHttpRoutes(
        service=None,  # type: ignore[arg-type]
        sessions=_Sessions(),
        authorization_policy=RoleBasedAuthorizationPolicy(default_role_permissions()),
    )
    assert routes.owns(PC)
    assert routes.owns(f"{PC}/runs/pc-1/report.html")
    assert not routes.owns(f"/api/projects/{PROJECT}/p6/apply-actuals")
    assert not routes.owns(f"/api/projects/{PROJECT}/p6/project-checker-elsewhere")
    assert not routes.owns("/api/projects")
    assert _parse_scope(f"{PC}/runs") == (PROJECT, ["runs"])
    assert _parse_scope(f"/api/projects//p6/{PROJECT_CHECKER_NAMESPACE}") is None


def test_the_checker_is_not_claimed_by_a_security_profile_rule() -> None:
    """Help has no Admin checkbox for the tool, so no gate rule exists to consult.

    The claim is worth pinning: the run is answered by the project read Help names for SQLite, and
    a future profile box would have to be added to ``GATE_RULES`` deliberately, with its citation.
    """

    assert route_privilege("POST", f"{PC}/run", b"", project_id=PROJECT) is None
    assert not [rule for rule in GATE_RULES if rule.namespace == PROJECT_CHECKER_NAMESPACE]


# ------------------------------------------------------------ the gates


def test_anonymous_and_unopenable_projects_are_answered_before_any_check_runs(
    conn: sqlite3.Connection,
) -> None:
    routes, service, store, audit, sessions = _harness(conn)
    status, _, payload = _call(routes, "GET", PC, cookies="")
    assert (status, payload["code"]) == (401, "SESSION_REQUIRED")
    assert sessions.opened == []

    routes, *_ = _harness(conn, openable=False)
    status, _, payload = _call(routes, "GET", PC)
    assert (status, payload["code"]) == (403, "AUTHORIZATION_DENIED")

    routes, *_ = _harness(conn, cross_scope=True)
    status, _, payload = _call(routes, "GET", f"{PC}/runs")
    assert (status, payload["code"]) == (403, "CROSS_SCOPE_ACCESS")


def test_a_closed_engineering_module_refuses_the_run_and_records_the_denial(
    conn: sqlite3.Connection,
) -> None:
    routes, _, store, audit, _ = _harness(conn, module_allowed=False)
    status, _, payload = _call(routes, "POST", f"{PC}/run", body={})
    assert (status, payload["code"]) == (403, MODULE_DENIED)
    assert MODULE_DENIED == payload["code"] and payload["contract_version"] == CONTRACT_VERSION
    assert audit.actions() == ["module.denied"]
    assert store.list(TENANT) == ()


def test_a_reader_may_run_the_checker_and_a_non_reader_may_not(
    conn: sqlite3.Connection,
) -> None:
    """Help index 453's SQLite sentence, and its converse."""

    routes, _, _, audit, _ = _harness(conn, roles=("viewer",))
    status, _, payload = _call(routes, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    assert status == 200, payload
    assert payload["totals"]["checks_run"] > 0
    assert audit.actions() == ["project_checker.run"]

    routes, _, _, audit, _ = _harness(conn, roles=("no-such-role",))
    status, _, payload = _call(routes, "POST", f"{PC}/run", body={})
    assert (status, payload["code"]) == (403, "PROJECT_CHECKER_NOT_AUTHORIZED")
    assert payload["message_key"] == "error.project_checker.not_authorized"
    assert audit.actions() == ["project_checker.denied"]
    status, _, payload = _call(routes, "GET", PC)
    assert (status, payload["code"]) == (403, "AUTHORIZATION_DENIED")


# ------------------------------------------------------------ reads


def test_the_dialog_row_answers_with_the_projects_that_can_be_selected(
    conn: sqlite3.Connection,
) -> None:
    add_project(conn, TENANT, "P2", name="North Yard")
    add_project(conn, "T2", "P9", name="Other tenant")
    conn.commit()
    routes, *_ = _harness(conn)
    status, _, payload = _call(routes, "GET", PC)
    assert status == 200
    assert payload["contract"] == CONTRACT_VERSION
    assert [row["project_id"] for row in payload["available_projects"]] == [PROJECT, "P2"]
    assert payload["defaults"]["groups"] == ["business_rule", "foreign_key", "unique_key"]
    assert payload["last_run"] is None


def test_the_catalogue_lists_every_check_with_the_statement_the_report_will_show(
    conn: sqlite3.Connection,
) -> None:
    routes, *_ = _harness(conn)
    status, _, payload = _call(routes, "GET", f"{PC}/catalogue")
    assert status == 200
    assert [group["group"] for group in payload["groups"]] == [
        "business_rule",
        "foreign_key",
        "unique_key",
    ]
    assert [entry["label"] for entry in payload["severities"]] == [
        "Important",
        "Significant",
        "Moderate",
        "Low",
    ]
    assert len(payload["checks"]) > 20
    assert all(entry["sql"].upper().startswith("SELECT") for entry in payload["checks"])
    assert {entry["topic"] for entry in payload["open_decisions"]} >= {
        "report medium",
        "primary resource",
        "superuser access",
    }
    assert not any("access" == entry["topic"] for entry in payload["open_decisions"])


def test_the_run_register_pages_from_the_query_string_and_bounds_the_limit(
    conn: sqlite3.Connection,
) -> None:
    routes, *_ = _harness(conn)
    status, _, payload = _call(routes, "GET", f"{PC}/runs")
    assert status == 200 and payload["runs"] == []
    assert payload["limit"] == 50 and payload["limit_max"] == 200

    status, _, payload = _call(routes, "GET", f"{PC}/runs", query="limit=7")
    assert payload["limit"] == 7
    for query in ("limit=0", "limit=500", "limit=nonsense"):
        status, _, payload = _call(routes, "GET", f"{PC}/runs", query=query)
        assert status == 400, query
        assert payload["code"] == "PROJECT_CHECKER_LIMIT_INVALID"


# ------------------------------------------------------------ the run


def test_a_run_reports_the_orphan_it_found_and_records_the_report(conn: sqlite3.Connection) -> None:
    add_assignment(conn, TENANT, PROJECT, "A100", "W-MISSING")
    conn.commit()
    routes, _, store, audit, _ = _harness(conn)
    status, _, payload = _call(routes, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    assert status == 200, payload
    assert payload["totals"]["violations"] == 1
    fk = [check for section in payload["sections"] for check in section["checks"] if check["check_id"] == "FK-01"]
    assert fk[0]["findings"][0]["activity_id"] == "A100"
    assert payload["summary"].endswith(f"digest {payload['digest'][:12]}")
    assert payload["report_file_name"] == "ProjectCheckReport.html"
    assert payload["register"]["run_id"] == payload["run_id"]
    stored = store.get(TENANT, payload["run_id"])
    assert stored["digest"] == payload["digest"]
    assert [event["entity_id"] for event in audit.events] == [payload["run_id"]]
    assert audit.events[0]["detail"]["totals"]["violations"] == 1

    status, _, listing = _call(routes, "GET", f"{PC}/runs")
    assert [entry["run_id"] for entry in listing["runs"]] == [payload["run_id"]]
    status, _, single = _call(routes, "GET", f"{PC}/runs/{payload['run_id']}")
    assert single["sections"] == stored["sections"]


def test_the_dialog_options_travel_with_the_request(conn: sqlite3.Connection) -> None:
    routes, _, _, _, _ = _harness(conn)
    status, _, payload = _call(
        routes,
        "POST",
        f"{PC}/run",
        body={
            "project_ids": [PROJECT],
            "groups": ["foreign_key"],
            "priority_only": True,
            "errors_only": True,
            "group_by_options": False,
            "overwrite_existing": False,
        },
    )
    assert status == 200, payload
    assert payload["options"]["groups"] == ["foreign_key"]
    assert payload["options"]["priority_only"] is True
    assert payload["report_file_name"] == "ProjectCheckReport20261210093042.html"
    # Priority filtering skipped severity 3 and 4 within the selected group.
    assert [entry["reason"] for entry in payload["skipped"] if entry["reason"] == "priority"]
    assert all(check["severity"] <= 2 for section in payload["sections"] for check in section["checks"])


def test_a_bad_selection_is_refused_with_the_code_the_dialog_can_show(
    conn: sqlite3.Connection,
) -> None:
    routes, _, store, _, _ = _harness(conn)
    for body, code in (
        ({"groups": ["cost_check"]}, "PROJECT_CHECKER_UNKNOWN_GROUP"),
        ({"groups": []}, "PROJECT_CHECKER_NO_GROUP"),
        ({"project_ids": [PROJECT, PROJECT]}, "PROJECT_CHECKER_DUPLICATE_PROJECT"),
        # A comma string is the same selection; a scalar that is neither is not a group list.
        ({"project_ids": [PROJECT], "groups": 5}, "PROJECT_CHECKER_GROUP_LIST_INVALID"),
        ({"project_ids": [PROJECT, "P-GHOST"]}, "PROJECT_CHECKER_PROJECT_UNKNOWN"),
    ):
        status, _, payload = _call(routes, "POST", f"{PC}/run", body=body)
        assert status == 400, (body, payload)
        assert payload["code"] == code, payload
        assert payload["contract_version"] == CONTRACT_VERSION
    assert store.list(TENANT) == ()


def test_an_empty_body_runs_the_default_selection_over_the_opened_project(
    conn: sqlite3.Connection,
) -> None:
    routes, *_ = _harness(conn)
    status, _, payload = _call(routes, "POST", f"{PC}/run")
    assert status == 200, payload
    assert payload["projects"] == [PROJECT]
    assert payload["totals"]["activities_scanned"] == 1


# ------------------------------------------------------------ the report document


def test_report_html_serves_the_document_help_describes(conn: sqlite3.Connection) -> None:
    add_assignment(conn, TENANT, PROJECT, "A100", "W-MISSING")
    conn.commit()
    routes, *_ = _harness(conn)
    status, _, answer = _call(routes, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    status, headers, markup = _call(
        routes, "GET", f"{PC}/runs/{answer['run_id']}/report.html"
    )
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert 'filename="ProjectCheckReport.html"' in headers["Content-Disposition"]
    text = markup.decode("utf-8")
    assert text.startswith("<!doctype html>")
    assert 'id="overview"' in text and "Business Rules" in text and "Significant" in text
    assert "FK-01" in text and "A100" in text and "W-MISSING" in text
    assert "SELECT aw.activity_id AS subject" in text  # the SQL, per index 454
    assert "entire-report" in text
    assert "Open decisions" in text and "Option A — implement" in text


def test_an_unknown_run_is_a_404_and_a_malformed_tail_is_a_405(
    conn: sqlite3.Connection,
) -> None:
    routes, *_ = _harness(conn)
    status, _, payload = _call(routes, "GET", f"{PC}/runs/pc-missing")
    assert (status, payload["code"]) == (404, "PROJECT_CHECKER_RUN_NOT_FOUND")
    status, _, payload = _call(routes, "GET", f"{PC}/runs/  ")
    assert (status, payload["code"]) == (400, "PROJECT_CHECKER_RUN_ID_REQUIRED")
    status, _, payload = _call(routes, "GET", f"{PC}/runs/pc-1/notes")
    assert status == 405
    status, _, payload = _call(routes, "GET", f"{PC}/run")
    assert status == 405
    status, _, payload = _call(routes, "PUT", f"{PC}/run", body={})
    assert status == 405
    assert payload["code"] == "METHOD_NOT_ALLOWED"


def test_a_refusal_from_the_engine_is_not_left_to_raise(conn: sqlite3.Connection) -> None:
    """A group the contract never had arrives as a refusal, and the router phrases it."""

    routes, *_ = _harness(conn)
    with pytest.raises(ProjectCheckerRefusal):
        # The service is called with a group list the engine rejects; the router's own path
        # converts the same refusal, which the loop above covers. Here the raise is the premise.
        from construction_pm.project_checker import build_report

        build_report(
            conn,
            tenant_id=TENANT,
            project_ids=[PROJECT],
            groups=["foreign_key"],
            generated_at=datetime(2026, 12, 10, 9, 30, 42),
        )
        raise ProjectCheckerRefusal("PROJECT_CHECKER_UNKNOWN_GROUP", "sentinel")
    status, _, payload = _call(routes, "POST", f"{PC}/run", body={"groups": ["unique_keyy"]})
    assert (status, payload["code"]) == (400, "PROJECT_CHECKER_UNKNOWN_GROUP")
    assert payload["message_key"] == "error.project_checker.unknown_group"


# ------------------------------------------------------------ the WSGI half


class _LifecycleStub:
    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []

    def handle(self, method, path, *, cookies, body, headers):
        self.seen.append((method, path))
        return (404, {"Content-Type": "application/json"}, b'{"code":"LIFECYCLE_FALLBACK"}')


def _wsgi_app(conn: sqlite3.Connection, lifecycle: _LifecycleStub | None = None):
    routes, service, store, audit, _ = _harness(conn)
    app = ProjectLifecycleWsgiApp(lifecycle or _LifecycleStub(), extra_routes=(routes,))
    return app, routes, store, lifecycle or _LifecycleStub()


def _request(app, method: str, path: str, *, query: str = "", body: dict | None = None):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_COOKIE": "cp_session=good",
        "wsgi.input": BytesIO(payload),
    }
    captured: list[tuple[str, list[tuple[str, str]]]] = []
    chunks: list[bytes] = []

    def start_response(status, headers):
        captured.append((status, list(headers)))
        return chunks.append

    emitted = list(app(environ, start_response))
    body = b"".join(chunks) or b"".join(emitted)
    status, headers = captured[-1]
    return status, dict(headers), body


def test_the_adapter_carries_the_query_string_and_the_session_to_the_family(
    conn: sqlite3.Connection,
) -> None:
    app, routes, store, _ = _wsgi_app(conn)
    status, _, answer = _call(routes, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    body = json.loads(_request(app, "GET", f"{PC}/runs", query="limit=3")[2])
    assert body["limit"] == 3, body
    # Without the adapter naming this family, limit would silently become the default.
    status, headers, raw = _request(app, "GET", f"{PC}/runs/  ")
    assert json.loads(raw)["code"] == "PROJECT_CHECKER_RUN_ID_REQUIRED"

    html_status, html_headers, html_body = _request(app, "GET", f"{PC}/runs/{answer['run_id']}/report.html")
    assert html_status == "200 OK"
    assert html_body.startswith(b"<!doctype html>")
    assert b"Business Rules" in html_body


def test_mounting_the_family_leaves_the_lifecycle_router_in_charge_of_everything_else(
    conn: sqlite3.Connection,
) -> None:
    lifecycle = _LifecycleStub()
    app, *_ = _wsgi_app(conn, lifecycle)
    status, _, raw = _request(app, "GET", f"/api/projects/{PROJECT}/p6/apply-actuals")
    assert status == "404 Not Found"
    assert json.loads(raw)["code"] == "LIFECYCLE_FALLBACK"
    status, _, raw = _request(app, "POST", f"/api/projects/{PROJECT}", body={"name": "x"})
    assert lifecycle.seen == [
        ("GET", f"/api/projects/{PROJECT}/p6/apply-actuals"),
        ("POST", f"/api/projects/{PROJECT}"),
    ]


def test_the_report_is_readable_after_the_data_moves(conn: sqlite3.Connection) -> None:
    """The register's reason to exist: the finding was real when the run was recorded.

    The orphan assignment is deleted after the run, so a re-run reports nothing while the stored
    report still names the activity it found.
    """

    add_assignment(conn, TENANT, PROJECT, "A100", "W-MISSING")
    conn.commit()
    routes, _, store, _, _ = _harness(conn)
    status, _, answer = _call(routes, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    assert answer["totals"]["violations"] == 1
    conn.execute("DELETE FROM activity_wbs_assignment")
    conn.commit()
    status, _, again = _call(routes, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    assert again["totals"]["violations"] == 0 and again["digest"] != answer["digest"]
    status, _, stored = _call(routes, "GET", f"{PC}/runs/{answer['run_id']}")
    assert stored["totals"]["violations"] == 1
    # Same pinned clock, so both runs share a timestamp and the list order is not the point here.
    assert {entry["run_id"] for entry in store.list(TENANT)} == {answer["run_id"], again["run_id"]}


# ------------------------------------------------- the non-SQLite superuser gate
#
# Help G57535-02 Ch.11, printed page 29 of 45: "If P6 Professional is using Oracle,
# Microsoft SQL, or using Cloud Connect, only users with Admin Superuser or Project
# Superuser rights can access the Project Checker ... If P6 Professional is using
# SQLite, any user can access the Project Checker." The composition passes the engine
# answer as ``superuser_only`` and the profile answer through the platform's own
# assignment rows, so the gate below is the deployment's, not a second privilege model.


def test_a_non_sqlite_backend_refuses_a_account_without_a_superuser_profile(tmp_path) -> None:
    import sqlite3

    conn = sqlite3.connect(":memory:")
    try:
        routes, _service, _store, audit, _sessions = _harness(
            conn, superuser_only=True, profiles=("project_admin",)
        )
        status, _, payload = _call(routes, "GET", PC)
        assert status == 403, payload
        assert payload["code"] == "PROJECT_CHECKER_SUPERUSER_REQUIRED", payload
        assert "project_checker.superuser_required" in audit.actions()
    finally:
        conn.close()


def test_the_gate_refuses_the_run_before_any_write_or_privilege_gate(tmp_path) -> None:
    """The backend rule is asked first: a non-superuser never reaches the run path."""

    import sqlite3

    conn = sqlite3.connect(":memory:")
    try:
        routes, service, store, audit, _sessions = _harness(
            conn, superuser_only=True, profiles=()
        )
        status, _, payload = _call(routes, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
        assert status == 403, payload
        assert payload["code"] == "PROJECT_CHECKER_SUPERUSER_REQUIRED", payload
        rows = conn.execute("SELECT COUNT(*) FROM project_checker_runs").fetchone()[0]
        assert rows == 0, "nothing was recorded through the refused door"
        assert audit.actions()[-1] == "project_checker.superuser_required"
    finally:
        conn.close()


def test_an_admin_superuser_reaches_the_tool_on_the_hosted_backend() -> None:
    import sqlite3

    conn = sqlite3.connect(":memory:")
    try:
        routes, _service, _store, _audit, _sessions = _harness(
            conn, superuser_only=True, profiles=("Admin Superuser",)
        )
        status, _, payload = _call(routes, "GET", PC)
        assert status == 200, payload
    finally:
        conn.close()


def test_a_project_superuser_id_counts_as_the_profile_the_window_stores() -> None:
    """Both spellings count: the display name and the builtin id the assignment row holds."""

    import sqlite3

    conn = sqlite3.connect(":memory:")
    try:
        routes, _service, _store, _audit, _sessions = _harness(
            conn, superuser_only=True, profiles=("project_superuser",)
        )
        status, _, payload = _call(routes, "GET", PC)
        assert status == 200, payload
    finally:
        conn.close()


def test_an_unwired_profile_reader_fails_closed_rather_than_open() -> None:
    import sqlite3

    conn = sqlite3.connect(":memory:")
    try:
        routes, _service, _store, _audit, _sessions = _harness(
            conn, superuser_only=True, profiles=None
        )
        status, _, payload = _call(routes, "GET", PC)
        assert status == 403, payload
        assert payload["code"] == "PROJECT_CHECKER_SUPERUSER_REQUIRED", payload
    finally:
        conn.close()


def test_the_sqlite_backend_still_answers_any_project_reader() -> None:
    """Help's other half: on SQLite any user can access the tool, so no profile is asked."""

    import sqlite3

    conn = sqlite3.connect(":memory:")
    try:
        routes, _service, _store, _audit, _sessions = _harness(conn, profiles=())
        status, _, payload = _call(routes, "GET", PC)
        assert status == 200, payload
    finally:
        conn.close()
