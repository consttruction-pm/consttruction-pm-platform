"""The Issue Navigator route: one read across the projects the session can see.

Authority: Help, Chapter 6 "Use the issue navigator" (pages.txt:16700-16701, the page footed
`Page 43 of 61` at corpus line 16704) opens the window from Tools, and the "Issue Navigator dialog
box" reference (pages.txt:32776-32789, footed `Page 92 of 187` at 32801) says its table
"Lists open issues (and associated details)". The acceptance row adds the plural: issues from
multiple projects list with their status, and a row opens the issue in its project. Each test
below pins one of those clauses at the HTTP boundary, on two real projects.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectSummary,
    ProjectLifecycleService,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.p6_issue_api import (
    P6_ISSUE_API_VERSION,
    P6_ISSUE_NAVIGATOR_VERSION,
    P6IssueAPI,
)
from construction_pm.p6_issue_repository import (
    P6IssuePersistenceError,
    SQLiteP6IssueRepository,
)

NOW = datetime(2026, 11, 12, 9, 30, tzinfo=timezone.utc)
NAVIGATOR = "/api/p6/issue-navigator"


class Sessions:
    def __init__(self, session): self.session = session
    def get(self, session_id): return self.session if session_id == self.session.session_id else None


class Projects:
    """Two projects in the session's tenant; the navigator's scan set is exactly these."""

    def __init__(self):
        self.rows = (
            ProjectSummary("p1", "t1", "Tower A", 2),
            ProjectSummary("p2", "t1", "Tower B", 5),
        )

    def list_for_user(self, tenant_id, user_id):
        return tuple(row for row in self.rows if row.tenant_id == tenant_id)

    def get_for_user(self, tenant_id, project_id, user_id):
        return next(
            (row for row in self.rows if row.tenant_id == tenant_id and row.project_id == project_id),
            None,
        )

    def create_for_user(self, tenant_id, user_id, project_id, name, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


def routes(roles: frozenset[str] = frozenset({"planner"}), *, with_issue_api: bool = True):
    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    api = (
        P6IssueAPI(SQLiteP6IssueRepository(sqlite3.connect(":memory:")), default_project_policy())
        if with_issue_api
        else None
    )
    return ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        p6_issue_api=api,
    )


def _call(router, method, path, payload=None):
    body = b"" if payload is None else json.dumps(payload).encode()
    status, _, raw = router.handle(method, path, cookies={"cp_session": "s1"}, body=body)
    return status, json.loads(raw) if raw else {}


def _issue(issue_id, title, **overrides):
    payload = {
        "issue_id": issue_id,
        "title": title,
        "description": "Waiting on the design office.",
        "issue_type": "schedule",
        "status": "open",
        "priority": "high",
        "owner": "u-owner",
        "responsible_manager": "u-manager",
        "date_identified": "2026-11-01",
        "due_date": "2026-11-20",
        "wbs_id": "WBS-1",
        "activity_id": "A100",
        "document_refs": ["DOC-1"],
    }
    payload.update(overrides)
    return payload


def _seed(router) -> None:
    """One open issue per project, plus a resolved one in p2 and a critical one in p1."""
    assert _call(router, "POST", "/api/projects/p1/p6/issues", _issue("P1-1", "Foundation RFI late"))[0] == 200
    assert _call(router, "POST", "/api/projects/p1/p6/issues", _issue(
        "P1-2", "Crane hire clash", priority="critical", issue_type="cost"
    ))[0] == 200
    assert _call(router, "POST", "/api/projects/p2/p6/issues", _issue(
        "P2-1", "Shop drawings missing", owner="u-other", status="open", priority="low",
        issue_type="quality",
    ))[0] == 200
    assert _call(router, "POST", "/api/projects/p2/p6/issues", _issue("P2-2", "Late variant"))[0] == 200
    status, resolved = _call(
        router, "PUT", "/api/projects/p2/p6/issues/P2-2",
        _issue("P2-2", "Late variant", status="resolved", expected_revision=1,
               resolution_note="Issued drawing revision C on site."),
    )
    assert status == 200, resolved


def test_navigator_lists_the_open_issues_of_every_visible_project() -> None:
    router = routes()
    _seed(router)
    status, payload = _call(router, "GET", NAVIGATOR)
    assert status == 200, payload
    # The contract the client parses, and the scan it covers: both visible projects, none skipped.
    assert payload["contract_version"] == P6_ISSUE_NAVIGATOR_VERSION
    assert payload["kind"] == "p6_issue_navigator"
    assert payload["scanned_projects"] == 2
    assert payload["skipped"] == []
    assert payload["truncated"] is False
    assert payload["listed_by_project"] == [
        {"project_id": "p1", "count": 2},
        {"project_id": "p2", "count": 1},
    ]
    # Each row carries the project it came from, which is what lets a row open the issue
    # in its own project instead of the one the shell happens to show.
    assert [
        (item["scope"]["project_id"], item["issue"]["issue_id"], item["issue"]["status"])
        for item in payload["issues"]
    ] == [("p1", "P1-1", "open"), ("p1", "P1-2", "open"), ("p2", "P2-1", "open")]
    assert [item["scope"]["project_revision"] for item in payload["issues"]] == [2, 2, 5]
    assert all(item["contract_version"] == P6_ISSUE_API_VERSION for item in payload["issues"])


def test_navigator_defaults_to_open_work_and_state_all_adds_the_rest() -> None:
    router = routes()
    _seed(router)
    default = _call(router, "GET", NAVIGATOR)[1]
    assert [item["issue"]["issue_id"] for item in default["issues"]] == ["P1-1", "P1-2", "P2-1"]
    everything = _call(router, "GET", f"{NAVIGATOR}?state=all")[1]
    assert [item["issue"]["issue_id"] for item in everything["issues"]] == [
        "P1-1", "P1-2", "P2-1", "P2-2",
    ]
    assert everything["state"] == "all"
    assert everything["listed_by_project"] == [
        {"project_id": "p1", "count": 2},
        {"project_id": "p2", "count": 2},
    ]


def test_navigator_narrows_by_status_priority_owner_type_and_search() -> None:
    router = routes()
    _seed(router)
    cases = {
        "status=resolved": ["P2-2"],
        "state=all&status=resolved": ["P2-2"],
        "priority=critical": ["P1-2"],
        "owner=u-other": ["P2-1"],
        "issue_type=quality": ["P2-1"],
        "search=crane": ["P1-2"],
        "state=all&priority=low": ["P2-1"],
    }
    for query, expected in cases.items():
        status, payload = _call(router, "GET", f"{NAVIGATOR}?{query}")
        assert status == 200, (query, payload)
        assert [item["issue"]["issue_id"] for item in payload["issues"]] == expected, query


def test_navigator_reports_a_cut_instead_of_hiding_rows_beyond_the_page() -> None:
    router = routes()
    _seed(router)
    status, payload = _call(router, "GET", f"{NAVIGATOR}?limit=2")
    assert status == 200, payload
    assert [item["issue"]["issue_id"] for item in payload["issues"]] == ["P1-1", "P1-2"]
    assert payload["truncated"] is True and payload["limit"] == 2
    # An unusable limit falls back to the display bound rather than refusing the window.
    for raw in ("abc", "", "0", "-4"):
        status, fallback = _call(router, "GET", f"{NAVIGATOR}?limit={raw}")
        assert status == 200, (raw, fallback)
        assert fallback["limit"] == ProjectLifecycleHttpRoutes.NAVIGATOR_DEFAULT_LIMIT
    status, clamped = _call(router, "GET", f"{NAVIGATOR}?limit=99999")
    assert status == 200 and clamped["limit"] == ProjectLifecycleHttpRoutes.NAVIGATOR_MAX_LIMIT


def test_navigator_narrows_to_named_projects_and_keeps_an_unreachable_one_as_a_row() -> None:
    router = routes()
    _seed(router)
    status, payload = _call(router, "GET", f"{NAVIGATOR}?project=p2")
    assert status == 200, payload
    assert payload["scanned_projects"] == 1
    assert [item["issue"]["issue_id"] for item in payload["issues"]] == ["P2-1"]
    status, payload = _call(router, "GET", f"{NAVIGATOR}?project=p1&project=ghost")
    assert status == 200, payload
    # A project the session may not list is reported, not swallowed: the register still
    # answers for the projects it could read.
    assert payload["scanned_projects"] == 1
    assert payload["skipped"] == [{"project_id": "ghost", "error": "PROJECT_NOT_VISIBLE"}]
    assert [item["issue"]["issue_id"] for item in payload["issues"]] == ["P1-1", "P1-2"]


def test_navigator_refuses_an_unknown_filter_with_a_stable_code() -> None:
    router = routes()
    _seed(router)
    for query, code in (
        ("state=bogus", "INVALID_STATE_FILTER"),
        # The vocabulary is case-sensitive because the stored values are the codes, and a
        # silently lower-cased filter would report an empty register as if it were correct.
        ("state=Open", "INVALID_STATE_FILTER"),
        ("status=unknown", "INVALID_STATUS_FILTER"),
        ("priority=urgent", "INVALID_PRIORITY_FILTER"),
        ("issue_type=budget", "INVALID_ISSUE_TYPE_FILTER"),
    ):
        status, payload = _call(router, "GET", f"{NAVIGATOR}?{query}")
        assert status == 400, (query, payload)
        assert payload["code"] == code, (query, payload)
    # A cleared filter field is not a filter, so it must not error the window.
    status, payload = _call(router, "GET", f"{NAVIGATOR}?owner=&status=&search=&limit=")
    assert status == 200, payload
    assert [item["issue"]["issue_id"] for item in payload["issues"]] == ["P1-1", "P1-2", "P2-1"]


def test_a_read_only_account_navigates_but_cannot_write_the_register() -> None:
    router = routes(frozenset({"viewer"}))
    status, denied = _call(router, "POST", "/api/projects/p1/p6/issues", _issue("P1-9", "x"))
    assert status == 403, denied
    assert _call(router, "POST", "/api/projects/p1/p6/issues", _issue("P1-1", "Foundation RFI late"))[0] == 403
    # The navigator is a read, so the same account gets the empty-but-valid list rather
    # than a refusal: it may see issues, it just cannot create them here.
    status, payload = _call(router, "GET", NAVIGATOR)
    assert status == 200, payload
    assert payload["scanned_projects"] == 2 and payload["issues"] == []


def test_one_read_never_joins_two_tenants() -> None:
    """The aggregated read stays inside one account, and says so with its own code.

    The route builds its targets from the session's own project list, so a set that spans tenants
    can only arrive from a caller that assembled scopes itself. Refusing it is the honest answer:
    a project id is only unique inside its tenant, so a joined read could not name where a row came
    from. The preview runtime keeps every listed project under one tenant, which is why the served
    witness scans seven projects and never trips this guard.
    """

    register = P6IssueAPI(SQLiteP6IssueRepository(sqlite3.connect(":memory:")), default_project_policy())
    targets = [
        (BackendScope("t1", "p1", 2), AuthorizationContext("t1", "p1", "u1", frozenset({"planner"}))),
        (BackendScope("t2", "p1", 4), AuthorizationContext("t2", "p1", "u1", frozenset({"planner"}))),
    ]
    with pytest.raises(P6IssuePersistenceError) as refused:
        register.navigator(targets)
    assert str(refused.value) == "NAVIGATOR_TENANT_MIXED"


def test_the_route_answers_only_when_the_register_is_composed() -> None:
    router = routes(with_issue_api=False)
    status, payload = _call(router, "GET", NAVIGATOR)
    assert status == 404, payload
    assert payload["code"] == "ROUTE_NOT_FOUND"


def test_the_wsgi_layer_carries_the_navigator_query_to_the_route() -> None:
    """Prove the query reaches the route through the transport, not only in the harness.

    ``ProjectLifecycleWsgiApp`` strips the query string from the routed path unless the path
    family is listed as query-driven, so a navigator mounted outside ``/api/projects/`` fails
    here rather than in the browser if that list is not extended.
    """

    router = routes()
    _seed(router)
    app = ProjectLifecycleWsgiApp(router)
    captured: list[tuple[str, dict[str, str]]] = []

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        captured.append((status, dict(headers)))

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": NAVIGATOR,
        "QUERY_STRING": "state=all&project=p2&status=resolved",
        "HTTP_COOKIE": "cp_session=s1",
        "CONTENT_LENGTH": "0",
        "wsgi.input": type("Stream", (), {"read": lambda self, _n: b""})(),
    }
    body = b"".join(app(environ, start_response))
    assert captured[0][0] == "200 OK", captured
    payload = json.loads(body)
    assert [item["issue"]["issue_id"] for item in payload["issues"]] == ["P2-2"], payload
    assert payload["scanned_projects"] == 1 and payload["skipped"] == []
