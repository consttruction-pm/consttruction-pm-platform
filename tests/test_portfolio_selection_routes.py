"""Route-layer evidence for ``cubi-portfolio-selection.v1`` (ENG-KEY-K013, Alt-F, L).

Help basis, all measured in ``docs/reference/help/engineering-v26/pages.txt`` and asserted below
rather than paraphrased: the chord row ``Alt-F, L   Select Project Portfolio`` (2062), the action
description "Opens the Select a Portfolio dialog box … closes all open projects, then displays the
projects contained in the selected portfolio" (2853-2862), the procedure "Change the current
portfolio" with Help's own "Click Yes" step (6750-6759), and the filter sentence "Only projects in
the selected portfolio are available in the Open Project table" (33562).

CUBI has no portfolio entity: the project register persists Business Domain instead of P6's EPS
(``application/project_lifecycle.py:87-90``), and the Enterprise authoring surface is settled as
MENU_ABSENT_BY_PRODUCT_DECISION on K071. So the portfolios this dialog can honestly list are the
domains the tenant's own projects carry, and the only thing stored is which one the session chose.
A picker over a hard-coded list, or over ``backend_p0/portfolio_query.py`` (whose provider Protocol
nothing under ``src/`` implements), would be decoration; these tests are written so that a stub
answer cannot pass them.

Two halves, as the leveling-log suite does it: the pure module (derivation, matching, the store's
roundtrip) and the route (which path is claimed, what the list does through a stored choice, and
what refusal looks like when nothing can store).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.http.production_composition import (
    _build_portfolio_selection_store,
)
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.portfolio_selection_persistence import (
    ALL_PORTFOLIO_KEY,
    PORTFOLIO_SELECTION_CONTRACT,
    UNASSIGNED_PORTFOLIO_KEY,
    InMemoryPortfolioSelectionStore,
    PortfolioSelectionError,
    SQLitePortfolioSelectionStore,
    derive_portfolios,
    filter_projects,
    is_known_portfolio,
    matches_portfolio,
    portfolio_payload,
)

NOW = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)
PORTFOLIO_PATH = "/api/session/portfolio"
HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)


def _project(project_id: str, domain: str) -> ProjectSummary:
    return ProjectSummary(
        project_id, "t1", f"Project {project_id}", 2, business_domain=domain
    )


REGISTER = (
    _project("infra-1", "infrastructure"),
    _project("infra-2", "infrastructure"),
    _project("indus-1", "industrial"),
    _project("plain-1", ""),
)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    """The register the route reads, mutable so a test can change a project's domain."""

    def __init__(self, rows: tuple[ProjectSummary, ...] = REGISTER) -> None:
        self.rows = list(rows)

    def list_for_user(self, tenant_id: str, user_id: str):
        return tuple(self.rows)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        for row in self.rows:
            if row.project_id == project_id:
                return row
        return None


def _router(
    *, portfolio_store: object | None = None, rows: tuple[ProjectSummary, ...] = REGISTER
) -> tuple[ProjectLifecycleHttpRoutes, Projects]:
    session = AuthenticatedSession(
        "s1", "u1", "t1", frozenset({"planner"}), NOW + timedelta(hours=1)
    )
    projects = Projects(rows)
    router = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(
            ProjectLifecycleService(
                Sessions(session), projects, default_project_policy()
            )
        ),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        portfolio_store=portfolio_store,
    )
    return router, projects


def _call(
    router: ProjectLifecycleHttpRoutes,
    method: str,
    path: str,
    payload: dict | None = None,
) -> tuple[int, dict]:
    body = b"" if payload is None else json.dumps(payload).encode()
    status, _, raw = router.handle(method, path, cookies={"cp_session": "s1"}, body=body)
    return status, json.loads(raw) if raw else {}


@pytest.fixture()
def store() -> SQLitePortfolioSelectionStore:
    connection = sqlite3.connect(":memory:")
    sqlite_store = SQLitePortfolioSelectionStore(connection)
    sqlite_store.initialize()
    yield sqlite_store
    connection.close()


# ---------------------------------------------------------------- Help references


def _help_lines() -> list[str]:
    """The corpus numbered the way ``grep -n`` and ``wc -l`` number it.

    ``str.splitlines()`` must not be used here: the PDF extraction that produced pages.txt puts a
    form feed (\\x0c) at every page break, so splitlines() invents extra lines and every register
    cite lands on the wrong row - the drift CB-19 recorded. Splitting on the line terminator only,
    then dropping the page separators, keeps these numbers equal to the ones written into the
    parity register.
    """

    text = HELP_TEXT.read_text(encoding="utf-8", errors="replace")
    return [line.strip("\x0c") for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]


def test_help_lines_the_matrix_cites_are_present_and_say_what_the_rows_claim() -> None:
    """The register cites these lines; the citation must not rot silently."""

    lines = _help_lines()
    assert len(lines) in (43_089, 43_090), len(lines)

    def at(number: int) -> str:
        return lines[number - 1]

    assert "Select Project Portfolio" in at(2062), at(2062)
    assert "Alt-F, L" in at(2062), at(2062)
    assert "closes all open projects" in _joined(lines, 2853, 2862)
    assert "Opens the Select a Portfolio" in _joined(lines, 2853, 2862)
    procedure = _joined(lines, 6750, 6759)
    assert "Choose File, Select Project Portfolio" in procedure, procedure
    assert "Yes" in procedure, procedure
    assert "Only projects in the selected portfolio are available" in _joined(lines, 33560, 33566)
    # Help's File hot-key block, the evidence that L belongs to the portfolio row and that no
    # File row of Help's claims the letter CUBI's Open Layout row moves to.
    file_block = "\n".join(lines[2039:2069])
    assert "Commit Change" in file_block and "Select Project Portfolio" in file_block


def _joined(lines: list[str], start: int, end: int) -> str:
    """One Help paragraph, wrapped text folded back into a single line."""

    return " ".join(" ".join(lines[start - 1 : end]).split())


# ------------------------------------------------------------------ derivation


def test_portfolios_derive_from_persisted_domains_not_from_a_written_list() -> None:
    options = derive_portfolios(REGISTER)
    keys = [option.key for option in options]
    assert keys[0] == ALL_PORTFOLIO_KEY
    # Ordered by size then key, so the list is stable across requests.
    assert keys[1:] == ["infrastructure", "industrial", UNASSIGNED_PORTFOLIO_KEY]
    counts = {option.key: option.project_count for option in options}
    assert counts == {
        ALL_PORTFOLIO_KEY: 4,
        "infrastructure": 2,
        "industrial": 1,
        UNASSIGNED_PORTFOLIO_KEY: 1,
    }
    assert all(option.source != "" for option in options)
    infrastructure = next(option for option in options if option.key == "infrastructure")
    assert infrastructure.project_ids == ("infra-1", "infra-2")
    assert infrastructure.source == "project.business_domain"


def test_a_project_without_a_domain_is_listed_not_dropped() -> None:
    options = derive_portfolios(REGISTER)
    unassigned = next(option for option in options if option.key == UNASSIGNED_PORTFOLIO_KEY)
    assert unassigned.project_ids == ("plain-1",)
    assert unassigned.label == "Unclassified"


def test_filtering_matches_helps_filter_sentence() -> None:
    assert [p.project_id for p in filter_projects(REGISTER, "infrastructure")] == [
        "infra-1",
        "infra-2",
    ]
    assert [p.project_id for p in filter_projects(REGISTER, ALL_PORTFOLIO_KEY)] == [
        "infra-1",
        "infra-2",
        "indus-1",
        "plain-1",
    ]
    assert [p.project_id for p in filter_projects(REGISTER, UNASSIGNED_PORTFOLIO_KEY)] == [
        "plain-1"
    ]
    assert matches_portfolio(REGISTER[0], "industrial") is False
    assert is_known_portfolio(derive_portfolios(REGISTER), "industrial") is True
    assert is_known_portfolio(derive_portfolios(REGISTER), "no-such-domain") is False


def test_payload_reports_the_stored_choice_and_the_count_it_implies() -> None:
    payload = portfolio_payload(projects=REGISTER, current_key="industrial", persisted=True)
    assert payload["contract_version"] == PORTFOLIO_SELECTION_CONTRACT
    assert payload["current"] == "industrial"
    assert payload["current_project_count"] == 1
    assert payload["total_project_count"] == 4
    assert payload["persisted"] is True
    # A key that is not in the register can never be presented as current.
    stale = portfolio_payload(projects=REGISTER, current_key="gone", persisted=False)
    assert stale["current"] == ALL_PORTFOLIO_KEY
    assert stale["persisted"] is False


# ----------------------------------------------------------------------- store


def test_sqlite_store_roundtrips_one_row_per_session(store: SQLitePortfolioSelectionStore) -> None:
    assert store.get(session_id="s1") == ALL_PORTFOLIO_KEY
    assert store.set(session_id="s1", portfolio_key="industrial", now=NOW) == "industrial"
    assert store.get(session_id="s1") == "industrial"
    # One row per session: a second write replaces, it does not append.
    store.set(session_id="s1", portfolio_key="infrastructure", now=NOW)
    assert store.get(session_id="s1") == "infrastructure"
    assert store.sessions_using("infrastructure") == 1
    assert store.sessions_using("industrial") == 0
    assert store.get(session_id="other") == ALL_PORTFOLIO_KEY


def test_store_rejects_a_key_that_cannot_be_a_portfolio(
    store: SQLitePortfolioSelectionStore,
) -> None:
    with pytest.raises(PortfolioSelectionError):
        store.set(session_id="s1", portfolio_key="  ", now=NOW)
    with pytest.raises(PortfolioSelectionError):
        store.set(session_id="s1", portfolio_key="line\nbreak", now=NOW)
    with pytest.raises(PortfolioSelectionError):
        store.set(session_id="", portfolio_key="industrial", now=NOW)


def test_in_memory_store_honours_the_same_contract() -> None:
    memory = InMemoryPortfolioSelectionStore()
    memory.initialize()
    assert memory.get(session_id="s1") == ALL_PORTFOLIO_KEY
    memory.set(session_id="s1", portfolio_key="industrial", now=NOW)
    assert memory.get(session_id="s1") == "industrial"


def test_composition_builds_a_store_on_either_engine() -> None:
    """The engine answer is ``_register_backend``'s, not a ``sqlite3.Connection`` test.

    The hosted half -- that mounting on a PostgreSQL repository creates a store and issues no DDL --
    is pinned in ``tests/test_portfolio_selection_postgres_composition.py``. This leg keeps the
    preview slice honest and keeps ``None`` an answer for a repository the composition does not know.
    """

    connection = sqlite3.connect(":memory:")
    try:
        holder = type("Repo", (), {"connection": connection})()
        built = _build_portfolio_selection_store(activities=holder)
        assert isinstance(built, SQLitePortfolioSelectionStore)
        # No connection, no store: the route then refuses the write instead of pretending.
        assert _build_portfolio_selection_store(activities=None) is None
        assert _build_portfolio_selection_store(activities=object()) is None
    finally:
        connection.close()


# ----------------------------------------------------------------------- route


def test_get_answers_with_the_derived_rows_and_the_default_choice() -> None:
    router, _ = _router(portfolio_store=InMemoryPortfolioSelectionStore())
    status, payload = _call(router, "GET", PORTFOLIO_PATH)
    assert status == 200
    assert payload["contract_version"] == PORTFOLIO_SELECTION_CONTRACT
    assert payload["current"] == ALL_PORTFOLIO_KEY
    assert payload["persisted"] is True
    assert {row["key"] for row in payload["portfolios"]} == {
        ALL_PORTFOLIO_KEY,
        "infrastructure",
        "industrial",
        UNASSIGNED_PORTFOLIO_KEY,
    }


def test_the_project_list_is_untouched_until_a_portfolio_is_stored() -> None:
    memory = InMemoryPortfolioSelectionStore()
    router, _ = _router(portfolio_store=memory)
    status, payload = _call(router, "GET", "/api/projects")
    assert status == 200
    assert len(payload["projects"]) == 4


@pytest.mark.parametrize("verb", ["PUT", "POST"])
def test_a_stored_choice_narrows_the_project_list(verb: str) -> None:
    memory = InMemoryPortfolioSelectionStore()
    router, _ = _router(portfolio_store=memory)
    status, payload = _call(router, verb, PORTFOLIO_PATH, {"portfolio_key": "infrastructure"})
    assert status == 200
    assert payload["current"] == "infrastructure"
    assert payload["current_project_count"] == 2
    assert memory.get(session_id="s1") == "infrastructure"
    # The witness's real assertion: the set of projects changes, not a label.
    status, listed = _call(router, "GET", "/api/projects")
    assert status == 200
    assert [project["project_id"] for project in listed["projects"]] == ["infra-1", "infra-2"]
    status, again = _call(router, "GET", PORTFOLIO_PATH)
    assert (status, again["current"], again["current_project_count"]) == (
        200,
        "infrastructure",
        2,
    )


def test_a_choice_that_names_no_real_portfolio_is_refused(store: SQLitePortfolioSelectionStore) -> None:
    router, _ = _router(portfolio_store=store)
    status, payload = _call(router, "PUT", PORTFOLIO_PATH, {"portfolio_key": "no-such-domain"})
    assert status == 400
    assert payload["code"] == "PORTFOLIO_KEY_UNKNOWN"
    assert "no-such-domain" not in json.dumps(payload["details"]["known"])
    # Nothing was written, so the project list is still the whole register.
    _, listed = _call(router, "GET", "/api/projects")
    assert len(listed["projects"]) == 4
    for body in ({}, {"portfolio_key": "   "}, {"portfolio_key": 7}):
        refused, codes = _call(router, "PUT", PORTFOLIO_PATH, body)
        assert refused == 400, body
        assert codes["code"] == "PORTFOLIO_REQUEST_INVALID"
    broken = router.handle(
        "PUT", PORTFOLIO_PATH, cookies={"cp_session": "s1"}, body=b"{not json"
    )
    assert json.loads(broken[2])["code"] == "PORTFOLIO_REQUEST_INVALID"


def test_without_a_store_the_rows_are_still_real_but_the_write_refuses() -> None:
    router, _ = _router(portfolio_store=None)
    status, payload = _call(router, "GET", PORTFOLIO_PATH)
    assert status == 200
    assert payload["persisted"] is False
    assert payload["portfolios"]
    status, payload = _call(router, "PUT", PORTFOLIO_PATH, {"portfolio_key": "industrial"})
    assert status == 503
    assert payload["code"] == "PORTFOLIO_STORE_UNAVAILABLE"
    assert payload["retryable"] is True
    _, listed = _call(router, "GET", "/api/projects")
    assert len(listed["projects"]) == 4


def test_a_domain_renamed_away_narrows_nothing_and_reports_the_default(
    store: SQLitePortfolioSelectionStore,
) -> None:
    router, projects = _router(portfolio_store=store)
    _call(router, "PUT", PORTFOLIO_PATH, {"portfolio_key": "industrial"})
    projects.rows = [replace(row, business_domain="infrastructure") for row in REGISTER]
    _, listed = _call(router, "GET", "/api/projects")
    assert len(listed["projects"]) == 4
    status, payload = _call(router, "GET", PORTFOLIO_PATH)
    assert status == 200
    # The stored key is no longer a bucket; the read says "All", so list and dialog agree.
    assert payload["current"] == ALL_PORTFOLIO_KEY


def test_the_portfolio_route_leaves_every_other_route_alone() -> None:
    router, _ = _router(portfolio_store=InMemoryPortfolioSelectionStore())
    status, _ = _call(router, "DELETE", PORTFOLIO_PATH)
    assert status == 404
    status, _ = _call(router, "GET", "/api/shared-projects")
    assert status == 200
    status, payload = _call(router, "GET", "/api/projects/infra-1")
    assert status == 200
    assert payload["project"]["project_id"] == "infra-1"


def test_an_anonymous_caller_is_refused_before_any_portfolio_read() -> None:
    router, _ = _router(portfolio_store=InMemoryPortfolioSelectionStore())
    status, _, raw = router.handle("GET", PORTFOLIO_PATH, cookies={})
    assert status == 401
    assert json.loads(raw)["code"] == "SESSION_REQUIRED"
