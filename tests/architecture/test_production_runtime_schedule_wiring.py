"""The schedule comparison id is wired to the window's own service on every surface.

``schedule.compare`` is only a capability if it answers from the same
:class:`construction_pm.comparisons_api.ComparisonsService` that mounts
``/api/projects/<id>/p6/comparisons``. A recorded comparison is a persisted run, so two
instances would be two authorities over one journal of runs, and an answered difference could
not be reopened from the window that shows it. These tests read the call sites rather than
trusting the prose: the deployed runtime hands the id to the builder, the preview hands the same
object to both surfaces, the connector is pinned absent along with every lifecycle service, and
the whole tree is pinned to one construction site.
"""

from __future__ import annotations

import ast
import io
import json
from pathlib import Path

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.comparisons_api import ComparisonsService
from construction_pm.http.production_composition import compose_comparisons_service
from construction_pm.preview.storage import DemoUser

SRC = Path(__file__).resolve().parents[2] / "src" / "construction_pm"
PRODUCTION = SRC / "deployment" / "production_runtime.py"
PREVIEW = SRC / "preview" / "runtime.py"
COMPOSITION = SRC / "http" / "production_composition.py"
CONNECTOR = SRC / "mcp_server_cli.py"

TOOL_ID = "schedule.compare"
SOURCE_PROJECT = "preview-rps-01"
OWNER = DemoUser(
    "schedule-wiring-owner", "Owner", "مالک", "owner",
    frozenset({"global_admin", "project_admin"}),
)


def _session(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _served_get(runtime, path: str, *, session_id: str):
    """Call the mounted WSGI app, exactly as the browser does, and read its status."""

    environ = {
        "REQUEST_METHOD": "GET", "PATH_INFO": path, "QUERY_STRING": "",
        "CONTENT_LENGTH": "0", "HTTP_COOKIE": f"cp_session={session_id}",
        "wsgi.input": io.BytesIO(b""), "wsgi.errors": io.StringIO(),
        "wsgi.url_scheme": "http", "SERVER_NAME": "preview", "SERVER_PORT": "80",
    }
    captured: dict[str, object] = {}

    def start_response(status, headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(runtime.app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks or b"{}")


def _call_keywords(path: Path, func_name: str) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[list[str]] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == func_name
        ):
            found.append([kw.arg for kw in node.keywords if kw.arg])
    assert found, f"no {func_name} call found in {path.name}"
    return found[0]


def _compose_call_keywords(path: Path) -> list[str]:
    """The keywords of the ``compose_comparisons_service(...)`` call in ``path``."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "compose_comparisons_service"
    ]
    assert calls, f"no compose_comparisons_service call found in {path.name}"
    return [kw.arg for kw in calls[0].keywords if kw.arg]


def _compose_call_keyword_sources(path: Path) -> dict[str, str]:
    """``{keyword: source of the value handed}`` for the same deployed call.

    The names alone would pass with ``differences=None``, which is the shape the deployment had
    before the scenario family was mounted: the registers it reads would silently be its own.
    """

    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "compose_comparisons_service"
    ]
    assert calls, f"no compose_comparisons_service call found in {path.name}"
    return {
        kw.arg: ast.get_source_segment(text, kw.value) or ""
        for kw in calls[0].keywords
        if kw.arg
    }


# ---------------------------------------------------------------- the single construction site


def test_the_whole_tree_builds_the_service_in_exactly_one_place() -> None:
    """One construction site, measured across ``src`` rather than promised in a docstring.

    A second ``ComparisonsService(`` anywhere would be a second authority over the run
    register, which is the failure this unit exists to prevent.
    """

    sites = []
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "ComparisonsService(" in text:
            sites.append(path.name)
    assert sites == ["production_composition.py"], sites
    # ...and inside that module it sits in the compose helper, not in the route builder.
    tree = ast.parse(COMPOSITION.read_text(encoding="utf-8"))
    owner = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(
            isinstance(inner, ast.Call)
            and isinstance(inner.func, ast.Name)
            and inner.func.id == "ComparisonsService"
            for inner in ast.walk(node)
        )
    ]
    assert owner == ["compose_comparisons_service"], owner


def test_the_compose_helper_answers_a_service_over_a_sqlite_register(tmp_path) -> None:
    """Both directions come from the shipped function, not from a stand-in."""

    import sqlite3

    from construction_pm.relationship_master_repository import (
        SQLiteRelationshipMasterRepository,
    )
    from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository

    connection = sqlite3.connect(str(tmp_path / "compose.sqlite3"))
    connection.row_factory = sqlite3.Row
    SQLiteTransactionManager(connection)
    activities = SQLiteActivityMasterRepository(connection)
    built = compose_comparisons_service(
        activities=activities,
        wbs=SQLiteWBSMasterRepository(connection),
        relationships=SQLiteRelationshipMasterRepository(connection),
        lifecycle_api=object(),
        audit_recorder=None,
        clock=None,
    )
    assert isinstance(built, ComparisonsService)
    # The register it answers from is the scenario store on that same connection, so a run the
    # window banks is a run the assistant can reopen.
    assert type(built._runs).__name__ == "SQLiteScenarioRepository"
    assert built._runs.connection is activities.connection is connection
    # And the engine side reads the same repositories, not a copy of them.
    assert built._differences._activities is activities
    assert type(built._differences).__name__ == "ScenarioDifferenceService"


def test_the_compose_helper_says_no_to_a_surface_it_cannot_back(tmp_path) -> None:
    """The deployed branch: no SQLite register, so no service and no id, never a half-bound one."""

    import sqlite3

    from construction_pm.relationship_master_repository import (
        SQLiteRelationshipMasterRepository,
    )
    from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository

    class _Proxy:
        """Stands in for the request-scoped psycopg proxy: no ``sqlite3.Connection`` to bind."""

        connection = object()

    connection = sqlite3.connect(str(tmp_path / "proxy.sqlite3"))
    connection.row_factory = sqlite3.Row
    assert (
        compose_comparisons_service(
            activities=_Proxy(),
            wbs=SQLiteWBSMasterRepository(connection),
            relationships=SQLiteRelationshipMasterRepository(connection),
            lifecycle_api=object(),
            audit_recorder=None,
            clock=None,
        )
        is None
    )
    # A caller that already owns the engine and its store is served without either rebuild,
    # which is how the preview keeps one scenario journal across the merge dialog and the window.
    sentinel = object()

    class _Runs:
        def list_runs(self, *args, **kwargs):  # pragma: no cover - never called by the helper
            return ()

    handed = compose_comparisons_service(
        activities=None,
        wbs=None,
        relationships=None,
        lifecycle_api=object(),
        audit_recorder=None,
        clock=None,
        differences=sentinel,
        runs=_Runs(),
    )
    assert isinstance(handed, ComparisonsService)
    assert handed._differences is sentinel


# ---------------------------------------------------------------- the deployed runtime


def test_the_deployed_runtime_passes_the_schedule_compare_dependency() -> None:
    production_keywords = _call_keywords(PRODUCTION, "build_ai_action_tools")
    assert "schedule_compare" in production_keywords, production_keywords


def test_the_deployed_runtime_composes_the_family_over_the_lifecycle_api() -> None:
    """Every keyword the deployed composition supplies the helper, read off the call itself.

    The deployed runtime's ``_build`` cannot be run here -- it needs a live Postgres -- so this
    asserts the call shape and lets :func:`compose_comparisons_service` decide the answer. The
    point of listing them is that a missing one is a silent ``None``: the id would simply vanish
    from a working deployment, which is exactly the failure this unit's report rules out for
    ``progress.read``. ``differences`` and ``runs`` are on the list because the deployed
    Comparisons window reads the scenario family's own registers, not a second set it builds.
    """

    keywords = _compose_call_keywords(PRODUCTION)
    assert set(keywords) == {
        "activities",
        "wbs",
        "relationships",
        "lifecycle_api",
        "audit_recorder",
        "clock",
        "differences",
        "runs",
    }, keywords
    sources = _compose_call_keyword_sources(PRODUCTION)
    for name in ("differences", "runs"):
        assert "scenario_family" in sources[name], (name, sources[name])


def test_the_deployed_runtime_hands_one_service_to_the_window_and_the_tool() -> None:
    """The app mount consumes the same variable the builder call was built from."""

    tree = ast.parse(PRODUCTION.read_text(encoding="utf-8"))
    assigned: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            if (
                isinstance(node.value.func, ast.Name)
                and node.value.func.id == "compose_comparisons_service"
            ):
                assigned |= {
                    target.id for target in node.targets if isinstance(target, ast.Name)
                }
    assert assigned == {"ai_comparisons_service"}, assigned

    used: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            for keyword in node.keywords:
                if keyword.arg in {"comparisons_service", "schedule_compare"}:
                    used.append(f"{node.func.id}:{keyword.arg}")
    assert "build_ai_action_tools:schedule_compare" in used, used
    assert "build_project_lifecycle_wsgi_app:comparisons_service" in used, used


# ---------------------------------------------------------------- the preview runtime


def test_the_preview_passes_the_dependency_and_the_same_service_to_its_app() -> None:
    preview_builder_keywords = _call_keywords(PREVIEW, "build_ai_action_tools")
    assert "schedule_compare" in preview_builder_keywords, preview_builder_keywords
    app_keywords = _call_keywords(PREVIEW, "build_project_lifecycle_wsgi_app")
    assert "comparisons_service" in app_keywords, app_keywords
    # The preview already owns the scenario engine and its store for the reflection tools, so it
    # hands both down: one journal across the merge dialog, the window and the assistant.
    keywords = _compose_call_keywords(PREVIEW)
    assert {"differences", "runs"} <= set(keywords), keywords


def test_the_composition_consumes_the_service_for_the_route_builder() -> None:
    """The window's own builder reaches the same helper, so a bare mount cannot fork a service."""

    from inspect import signature

    from construction_pm.http.production_composition import _build_comparisons_routes

    assert "comparisons_service" in signature(_build_comparisons_routes).parameters
    tree = ast.parse(COMPOSITION.read_text(encoding="utf-8"))
    # The route builder is the composition's only caller of the helper, and it keeps the
    # handed-in service when there is one -- which is how production mounts the same object the
    # assistant reads.
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "compose_comparisons_service"
    ]
    assert calls, "the route builder no longer reaches the compose helper at all"
    owners = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(call in ast.walk(node) for call in calls)
    ]
    assert owners == ["_build_comparisons_routes"], owners
    keywords = [kw.arg for call in calls for kw in call.keywords if kw.arg]
    assert set(keywords) == {
        "activities",
        "wbs",
        "relationships",
        "lifecycle_api",
        "audit_recorder",
        "clock",
    }, keywords
    # A handed-in service is the one the routes carry, which is how the deployed window reads the
    # very object the assistant's id was built over. The six keywords above are only a fallback.
    sentinel = object()
    mounted = _build_comparisons_routes(
        activities=None,
        wbs=None,
        relationships=None,
        lifecycle_api=object(),
        administration_api=None,
        audit_recorder=None,
        clock=None,
        comparisons_service=sentinel,
    )
    assert mounted is not None and mounted._service is sentinel
    # Nothing handed in and nothing to build over: the window is absent, never half-mounted.
    assert (
        _build_comparisons_routes(
            activities=None,
            wbs=None,
            relationships=None,
            lifecycle_api=object(),
            administration_api=None,
            audit_recorder=None,
            clock=None,
        )
        is None
    )


# ---------------------------------------------------------------- the connector


def test_the_connector_composes_no_comparison_read_and_says_nothing_about_it() -> None:
    """The gap is the product's own boundary, and the assertion proves it is not an oversight.

    The connector hands no lifecycle application, no calendar registry and no project services to
    the builder, so there is no session to authorize a comparison with and the Comparisons window
    is not mounted either. The id is absent from its catalog for the same reason, and
    ``docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md`` records it as a gap rather than
    letting the connector answer with an invented difference.
    """

    keywords = _call_keywords(CONNECTOR, "build_ai_action_tools")
    assert "schedule_compare" not in keywords, keywords
    # The three collaborators every comparison needs are all absent from this call site.
    assert not {"lifecycle_api", "activity_api", "comparisons_service"} & set(keywords), keywords
    # The connector does not reach the family at all, so the gap cannot be a forgotten keyword.
    text = CONNECTOR.read_text(encoding="utf-8")
    for mention in ("ComparisonsService", "compose_comparisons_service", "schedule_compare"):
        assert mention not in text, mention


@pytest.fixture(scope="module")
def runtime(tmp_path_factory: pytest.TempPathFactory):
    import os

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    from construction_pm.preview.runtime import open_preview_runtime

    stack = open_preview_runtime(
        tmp_path_factory.mktemp("schedule-wiring") / "preview.sqlite3", reset=True
    )
    try:
        yield stack
    finally:
        stack.connection.close()
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)


def test_preview_gives_the_assistant_the_window_service(runtime) -> None:
    """Read back from the booted composition: one service, two surfaces.

    ``schedule.compare`` answers through the object the preview runtime carries for its own
    ``/p6/comparisons`` mount, built over the scenario engine the reflection tools already use.
    """

    service = runtime.comparisons_service
    assert isinstance(service, ComparisonsService)
    assert service._differences is runtime.scenario_differences
    assert runtime.ai_tool_names.count(TOOL_ID) == 1, runtime.ai_tool_names
    # The definition the runtime actually holds, not a copy of the factory list.
    assert any(tool.tool_name == TOOL_ID for tool in runtime.ai_action_tools)
    # The window is mounted on that same instance: without a service the family's routes are
    # absent and answer 404 through the lifecycle router. Any other status, including the
    # engine's own refusal for a project that is not a reflection, proves the mount is live.
    status, body = _served_get(
        runtime, f"/api/projects/{SOURCE_PROJECT}/p6/comparisons", session_id=_session(runtime)
    )
    assert status != 404, (status, body)
    assert status != 401, (status, body)  # the mount resolves the same session the assistant uses
