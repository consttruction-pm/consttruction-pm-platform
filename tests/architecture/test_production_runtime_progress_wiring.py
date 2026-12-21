"""The progress pair must read the surfaces the platform already serves.

``build_ai_action_tools`` registers ``progress.read`` and ``tracking.read`` only when handed a
``ProgressToolDependencies``, and that bag has to carry the very objects the windows use:
``compose_update_progress_service`` is the family's single construction site (the Update Progress
dialog is mounted over its result at ``http/production_composition.py:1911``) and
``compose_tracking_read_api`` is the tracking read model's (the page is mounted over its result by
``build_project_lifecycle_wsgi_app``). A second composition would mean two projections that can
disagree: a percent the tracking page shows and an answered turn cites would then be unrelated
numbers, which is exactly the failure the corpus and audit files in this directory exist to keep out.

Two asymmetries here are deliberate, so both are pinned rather than assumed. The assistant's service
carries ``progress_api=None`` because that collaborator exists only to append a progress event
(``update_progress_api.py:475`` and ``:684``, both write paths) and this family never writes -- the
route's composition keeps the real one. And the tracking object is composed *outside* the preview's
assistant gate, because ``/tracking/read`` is served whether or not the assistant is on; moving it
inside made the preview raise ``UnboundLocalError`` on every boot with the flag off.
"""

from __future__ import annotations

import ast
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

REPO = Path(__file__).parents[2]
PRODUCTION = REPO / "src" / "construction_pm" / "deployment" / "production_runtime.py"
PREVIEW = REPO / "src" / "construction_pm" / "preview" / "runtime.py"
COMPOSITION = REPO / "src" / "construction_pm" / "http" / "production_composition.py"
CONNECTOR = REPO / "src" / "construction_pm" / "mcp_server_cli.py"

PROGRESS_IDS = ("progress.read", "tracking.read")


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _called(node: ast.AST) -> str:
    func = getattr(node, "func", None)
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _bound(call: ast.Call) -> dict[str, ast.expr]:
    return {kw.arg: kw.value for kw in call.keywords if kw.arg}


def _assigned_calls(path: Path, name: str, called: str) -> list[ast.Call]:
    found: list[ast.Call] = []
    for node in ast.walk(_tree(path)):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or target.id != name:
            continue
        if isinstance(node.value, ast.Call) and _called(node.value) == called:
            found.append(node.value)
    return found


def _call_sites(path: Path, called: str) -> Iterator[ast.Call]:
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Call) and _called(node) == called:
            yield node


def _named_in(call_value: ast.expr | None, name: str) -> bool:
    return isinstance(call_value, ast.Name) and call_value.id == name


def _is_gate(node: ast.AST) -> bool:
    """True for ``if <...>ai_actions_enabled...:`` -- the assistant-only block."""

    return isinstance(node, ast.If) and "ai_actions_enabled" in ast.dump(node.test)


def _inside_gate(path: Path, name: str) -> bool | None:
    """Whether the single assignment to ``name`` sits inside the assistant gate."""

    tree = _tree(path)
    parents = _parents(tree)
    target: ast.AST | None = None
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ):
            assert target is None, f"{name} is assigned more than once in {path.name}"
            target = node
    assert target is not None, f"{name} is never assigned in {path.name}"
    return _any_ancestor_gate(target, parents)


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    found: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            found[child] = parent
    return found


def _any_ancestor_gate(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    seen = False
    cursor: ast.AST | None = parents.get(node)
    while cursor is not None:
        if _is_gate(cursor):
            seen = True
        cursor = parents.get(cursor)
    return seen


def _tracking_shared_object(path: Path, var: str) -> None:
    """One ``compose_tracking_read_api`` result bound both to the page and to the tool."""

    built = _assigned_calls(path, var, "compose_tracking_read_api")
    assert len(built) == 1, (
        f"{path.name} must compose the tracking read model exactly once, found {len(built)} "
        f"assignments to {var}"
    )
    compose = built[0]
    bound = _bound(compose)
    assert "activity_master_repository" in bound and "schedule_facts_provider" in bound, (
        "the assistant may not be handed a tracking object the page's own helper would refuse"
    )
    assert _named_in(bound.get("authorization_policy"), "policy") or _named_in(
        bound.get("authorization_policy"), "authorization_policy"
    ), "the tracking read model must check the deployment's policy, not a second one"
    # The Admin Preferences tab decides where a weekly bucket opens. Because one object serves both
    # surfaces, an assistant composition that dropped it would take the tracking page's saved
    # Starting Day of Week away -- the merge that moved this construction into a helper is exactly
    # where that was lost, so the keyword is pinned here and exercised in the family suite.
    assert _named_in(bound.get("general_settings"), "general_settings_policy"), (
        f"{path.name} composes the shared tracking object without the deployment's General tab"
    )
    compose_line = compose.lineno

    deps = _assigned_calls(path, "ai_progress_dependencies", "ProgressToolDependencies")
    assert len(deps) == 1, f"{path.name} builds the progress bag {len(deps)} times"
    assert _named_in(_bound(deps[0]).get("tracking_read_api"), var), (
        f"{path.name} hands the assistant a tracking object that is not {var}"
    )
    assert _named_in(_bound(deps[0]).get("update_progress_service"), "ai_progress_service"), (
        f"{path.name} hands the assistant a progress service outside the composed one"
    )

    mounted = False
    for app in _call_sites(path, "build_project_lifecycle_wsgi_app"):
        assert _named_in(_bound(app).get("tracking_read_api"), var), (
            f"{path.name} mounts /tracking/read on an object the assistant does not read"
        )
        mounted = True
        assert app.lineno > compose_line, (
            f"{var} must be composed before the app that mounts it (compose line {compose_line}, "
            f"mount line {app.lineno})"
        )
    assert mounted, f"{path.name} never calls build_project_lifecycle_wsgi_app"

    tools = list(_call_sites(path, "build_ai_action_tools"))
    assert tools, f"{path.name} never calls build_ai_action_tools"
    for tool in tools:
        assert _named_in(_bound(tool).get("progress"), "ai_progress_dependencies"), (
            f"{path.name} builds the assistant without the composed progress bag"
        )
        assert tool.lineno > compose_line, (
            "the tracking object must exist before the tools that read it are built"
        )


def test_the_preview_binds_one_tracking_object_to_the_page_and_the_assistant() -> None:
    _tracking_shared_object(PREVIEW, "preview_tracking_api")


def test_the_deployment_binds_one_tracking_object_to_the_page_and_the_assistant() -> None:
    _tracking_shared_object(PRODUCTION, "ai_tracking_api")


def test_the_tracking_object_is_outside_the_gate_and_the_assistant_bag_inside_it() -> None:
    # ``/tracking/read`` is served whether or not the assistant is enabled, so the composition moved
    # ahead of ``if ai_actions_enabled:``. The bag that names it for the tools is assistant state and
    # stays gated -- the two placements are different decisions, and pinning only the first would let
    # the next refactor "tidy" the composition back into the block and break boot with the flag off.
    assert _inside_gate(PREVIEW, "preview_tracking_api") is False, (
        "the preview tracking composition sits behind the assistant gate; a boot with "
        "CUBI_AI_ACTIONS_ENABLED unset would raise UnboundLocalError on /tracking/read"
    )
    assert _inside_gate(PREVIEW, "ai_progress_dependencies") is True, (
        "the assistant's progress bag is the only consumer gated with the assistant"
    )
    assert _inside_gate(PREVIEW, "ai_progress_service") is True
    # The page mount itself is reachable with the flag off: an ungated route built from the composed
    # object is what the boot assertion at the end of this file then proves over HTTP-shaped state.
    tree = _tree(PREVIEW)
    parents = _parents(tree)
    mounts = list(_call_sites(PREVIEW, "build_project_lifecycle_wsgi_app"))
    assert mounts, "the preview never mounts the lifecycle app"
    for mount in mounts:
        assert _any_ancestor_gate(mount, parents) is False, (
            f"build_project_lifecycle_wsgi_app is called inside the assistant gate (line {mount.lineno})"
        )


def test_the_assistant_progress_service_has_no_write_collaborator() -> None:
    # Both runtimes compose the assistant's service through the family's single construction site and
    # both state the absent collaborator explicitly. The preview answer above is the one that actually
    # reads, because the deployment runs Postgres and the same call there returns None.
    for path in (PREVIEW, PRODUCTION):
        built = _assigned_calls(path, "ai_progress_service", "compose_update_progress_service")
        assert len(built) == 1, f"{path.name} composes the assistant's progress service twice"
        bound = _bound(built[0])
        assert isinstance(bound.get("progress_api"), ast.Constant), (
            f"{path.name} must state the absent progress collaborator, not omit it"
        )
        assert bound["progress_api"].value is None, (
            f"{path.name} hands the assistant the event-appending collaborator; this family never "
            "writes, and a shared instance would let a read path append a progress event"
        )
        for needed in ("activities", "settings_repository", "schedule_facts_provider"):
            assert needed in bound, f"{path.name} builds the service without {needed}"

    # The dialog keeps its real collaborator: the difference is assistant-only.
    route = list(_call_sites(COMPOSITION, "_build_update_progress_routes"))
    assert route, "the composition never mounts the Update Progress dialog"
    passed = _bound(route[0]).get("progress_api")
    assert _named_in(passed, "activity_progress_api"), (
        "the route must compose over the real progress API or the dialog loses its event history"
    )


def test_the_connector_advertises_neither_progress_id() -> None:
    # The MCP connector has a SQLite store of its own but no lifecycle app, so it composes neither
    # service. build_progress_tools registers an id only over the object it was handed, so an absent
    # bag means neither id is published -- the connector's capability list must not claim them.
    tools = list(_call_sites(CONNECTOR, "build_ai_action_tools"))
    assert tools, "the connector never calls build_ai_action_tools"
    for call in tools:
        bound = _bound(call)
        assert "progress" not in bound, (
            "the connector now passes a progress bag; its capability count and Table E rows change"
        )
        assert "knowledge" in bound, "the connector's corpus bag is the reference this check needs"
    assert not list(_call_sites(CONNECTOR, "compose_tracking_read_api"))
    assert not list(_call_sites(CONNECTOR, "compose_update_progress_service"))


class _NotSQLite:
    """A repository-shaped stand-in whose ``connection`` is not a ``sqlite3.Connection``."""

    def __init__(self) -> None:
        self.connection = object()


class _OpaqueRepository:
    connection = None


def test_the_progress_composition_refuses_an_engine_it_cannot_write(tmp_path) -> None:
    # The family's run register is a SQLite table, so the guard is an engine decision, not a style
    # preference: on Postgres ``compose_update_progress_service`` answers None and the deployment
    # publishes tracking.read only. Nothing is stubbed to make the count look complete.
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.http.production_composition import (
        compose_tracking_read_api,
        compose_update_progress_service,
    )

    policy = default_project_policy()
    provider = lambda *_: {}  # noqa: E731 - a published projection the guard never reaches

    def _progress(**overrides):
        kwargs = dict(
            activities=_NotSQLite(),
            settings_repository=object(),
            assignments=None,
            progress_api=None,
            schedule_facts_provider=provider,
            calendar_registry_factory=None,
            authorization_policy=policy,
        )
        kwargs.update(overrides)
        return compose_update_progress_service(**kwargs)

    assert _progress() is None, "a non-SQLite activity repository must not build the service"
    assert _progress(activities=None) is None
    assert _progress(settings_repository=None) is None
    assert _progress(schedule_facts_provider=None) is None, (
        "without the early dates every candidate row is a refusal; the dialog is not mounted either"
    )

    connection = sqlite3.connect(":memory:")
    try:
        class _Real:
            def __init__(self, conn) -> None:
                self.connection = conn

        built = _progress(activities=_Real(connection))
        assert built is not None, (
            "the helper must tolerate the absent optional collaborator rather than refuse the whole "
            "family -- that is what lets both runtimes pass progress_api=None"
        )
        assert built.progress_api is None, "the composed service kept an event writer it was not given"
        # The deployment hands the helper a ``Clock`` object and the service holds a callable, so the
        # assistant stamps a run receipt with the same moment the dialog would have used.
        moment = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)

        class _DeploymentClock:
            now = staticmethod(lambda: moment)

        with_clock = _progress(activities=_Real(connection), clock=_DeploymentClock())
        assert with_clock is not None and with_clock.clock() == moment, (
            "the helper must unwrap the Clock object into the callable the service stores"
        )
        clockless = _progress(activities=_Real(connection), clock=None)
        assert clockless is not None and clockless.clock is None, (
            "no clock must stay no clock rather than a frozen moment"
        )
    finally:
        connection.close()

    assert (
        compose_tracking_read_api(
            activity_master_repository=None,
            schedule_facts_provider=provider,
            authorization_policy=policy,
        )
        is None
    )
    assert (
        compose_tracking_read_api(
            activity_master_repository=_OpaqueRepository(),
            schedule_facts_provider=None,
            authorization_policy=policy,
        )
        is None
    )
    from construction_pm.tracking_read_model import TrackingReadAPI

    tracked = compose_tracking_read_api(
        activity_master_repository=_OpaqueRepository(),
        schedule_facts_provider=provider,
        authorization_policy=policy,
    )
    assert isinstance(tracked, TrackingReadAPI), (
        "the tracking helper is engine-agnostic; only a missing repository or projection stops it"
    )
    assert tracked.service.general_settings is None, (
        "a composition without the tab keeps the model's own Monday default, which is the "
        "documented behaviour rather than a silent loss of it"
    )
    tab = object()
    with_tab = compose_tracking_read_api(
        activity_master_repository=_OpaqueRepository(),
        schedule_facts_provider=provider,
        authorization_policy=policy,
        general_settings=tab,
    )
    assert with_tab is not None and with_tab.service.general_settings is tab, (
        "the helper must forward the General tab, not accept and drop it"
    )


def test_the_preview_advertises_both_ids_and_neither_with_the_flag_off(tmp_path) -> None:
    from construction_pm.preview.runtime import open_preview_runtime

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "progress-on.sqlite3"), reset=True)
    try:
        assert runtime.ai_actions_enabled is True
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        for name in PROGRESS_IDS:
            assert name in names, sorted(names)
            assert name in runtime.ai_tool_names
    finally:
        runtime.close()

    # Same composition path, assistant off: the page still resolves, and no progress id leaks out
    # of a gate that was closed.
    os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    runtime = open_preview_runtime(str(tmp_path / "progress-off.sqlite3"), reset=True)
    try:
        assert runtime.ai_actions_enabled is False
        assert runtime.ai_tool_names == ()
        assert not {name for name in PROGRESS_IDS} & {
            tool.tool_name for tool in runtime.ai_action_tools
        }
        assert hasattr(runtime, "app")
    finally:
        runtime.close()
