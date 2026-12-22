"""The durable recalculation is wired to the operator's own job API on every surface.

``schedule.calculate`` is the assistant-side half of a write the product already has: the
``POST /api/v1/schedule/projects/<id>/jobs`` route queues a run and a token-carrying worker
calculates it. The unit is only true if both surfaces address *one* register, because the
single-flight claim that stops a schedule being calculated twice lives inside
:class:`~construction_pm.scheduling_job_lifecycle.SchedulingJobService`, not in this tool. Two
instances over one repository would be two authorities disagreeing about whether a run is already
in flight -- so the seam is tested as identity, not as configuration.

The static half reads the shipped source with :mod:`ast`: one construction site, the sink fed the
route-mounted instance, and the preview and connector passing neither a register nor the id. The
live half boots the real composition over the durable fixture from
``tests/test_schedule_query_production_composition.py`` and proves the sharing end to end: a job
the *route* submitted is the job the assistant's holder deduplicates against, and a worker tick
served to the browser is visible through the holder's own read.
"""

from __future__ import annotations

import ast
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.ai_action_schedule_tools import (
    ScheduleCalculateDependencies,
    SchedulingJobApiHolder,
    build_schedule_calculate_tool,
)
from construction_pm.http.production_composition import (
    build_project_lifecycle_wsgi_app,
    compose_scheduling_job_api,
)
from construction_pm.scheduling_job_api import SchedulingJobAPI, SchedulingJobScope

SRC = Path(__file__).resolve().parents[2] / "src" / "construction_pm"
COMPOSITION = SRC / "http" / "production_composition.py"
PRODUCTION = SRC / "deployment" / "production_runtime.py"
PREVIEW = SRC / "preview" / "runtime.py"
CONNECTOR = SRC / "mcp_server_cli.py"

TOOL_ID = "schedule.calculate"
NOW = datetime(2026, 9, 30, tzinfo=timezone.utc)


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"no function {name} in the tree")


def _keywords(call: ast.Call) -> list[str]:
    return [kw.arg for kw in call.keywords if kw.arg]


def _calls_to(node: ast.AST, func_name: str) -> list[ast.Call]:
    return [
        inner
        for inner in ast.walk(node)
        if isinstance(inner, ast.Call)
        and isinstance(inner.func, ast.Name)
        and inner.func.id == func_name
    ]


def _call_keywords(path: Path, func_name: str) -> list[str]:
    calls = _calls_to(_tree(path), func_name)
    assert calls, f"no {func_name} call found in {path.name}"
    return _keywords(calls[0])


# ------------------------------------------------------- one construction site, one authority


def test_the_whole_tree_builds_the_durable_api_in_exactly_one_module() -> None:
    """A second ``SchedulingJobAPI(`` anywhere would be a second authority over the job register."""

    sites = sorted(
        {path.name for path in SRC.rglob("*.py") if "SchedulingJobAPI(" in path.read_text(encoding="utf-8")}
    )
    assert sites == ["production_composition.py"], sites


def test_that_one_module_builds_it_only_inside_the_compose_helper() -> None:
    tree = _tree(COMPOSITION)
    owners = sorted(
        {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and _calls_to(node, "SchedulingJobAPI")
        }
    )
    # Both returns -- explicit runner, or repository plus mode -- sit in the helper. The route
    # builder never composes one of its own.
    assert owners == ["compose_scheduling_job_api"], owners
    from inspect import signature

    assert list(signature(compose_scheduling_job_api).parameters) == [
        "provider",
        "snapshot_repository",
        "scheduling_job_repository",
        "scheduling_job_runner",
        "scheduling_execution_mode",
        "scheduling_worker_token",
        "environment",
    ]


def test_the_compose_helper_still_answers_the_two_guard_codes() -> None:
    """Lifting the block must not have softened a guard: both codes are the builder's own."""

    with pytest.raises(ValueError) as mode:
        compose_scheduling_job_api(
            provider=object(),  # type: ignore[arg-type]
            snapshot_repository=None,  # type: ignore[arg-type]
            scheduling_job_repository=object(),  # type: ignore[arg-type]
            scheduling_execution_mode="background",
        )
    assert str(mode.value) == "SCHEDULING_EXECUTION_MODE_INVALID"
    with pytest.raises(ValueError) as process:
        compose_scheduling_job_api(
            provider=object(),  # type: ignore[arg-type]
            snapshot_repository=None,  # type: ignore[arg-type]
            scheduling_job_repository=object(),  # type: ignore[arg-type]
            scheduling_execution_mode="process",
        )
    assert str(process.value) == "SCHEDULING_PROCESS_MODE_REQUIRES_RUNNER"


def test_no_register_composes_anything_at_all() -> None:
    """The preview and the connector hand neither runner nor repository, so they get ``None``.

    That ``None`` is why ``schedule.calculate`` is absent from their catalogs instead of mounted on
    an object that could never execute -- and why an unfilled holder is a reachable state.
    """

    assert compose_scheduling_job_api(provider=object(), snapshot_repository=None) is None  # type: ignore[arg-type]


# ------------------------------------------------------------------ the seam through the builder


def test_the_builder_hands_the_route_mounted_object_back_through_the_sink() -> None:
    tree = _tree(COMPOSITION)
    builder = _function(tree, "build_project_lifecycle_wsgi_app")
    parameters = [a.arg for a in builder.args.args] + [a.arg for a in builder.args.kwonlyargs]
    assert "scheduling_job_api_sink" in parameters, parameters
    compose = _calls_to(builder, "compose_scheduling_job_api")
    assert len(compose) == 1, "the builder composes the durable authority more than once"
    assert _keywords(compose[0]) == [
        "provider",
        "snapshot_repository",
        "scheduling_job_repository",
        "scheduling_job_runner",
        "scheduling_execution_mode",
        "scheduling_worker_token",
        "environment",
    ]
    # The sink is fed the very name the routes are mounted on, and only when a sink exists.
    sinks = [
        call
        for call in ast.walk(builder)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "scheduling_job_api_sink"
    ]
    assert len(sinks) == 1, sinks
    assert isinstance(sinks[0].args[0], ast.Name)
    assert sinks[0].args[0].id == "scheduling_job_api"
    guarded = any(
        isinstance(node, ast.If)
        and any(
            isinstance(inner, ast.Name) and inner.id == "scheduling_job_api_sink"
            for inner in ast.walk(node.test)
        )
        for node in ast.walk(builder)
    )
    assert guarded, "the sink call is no longer conditional on a caller wanting it"
    mounted = [
        kw
        for call in ast.walk(builder)
        if isinstance(call, ast.Call)
        for kw in call.keywords
        if kw.arg == "scheduling_job_api"
    ]
    assert len(mounted) == 1
    assert isinstance(mounted[0].value, ast.Name) and mounted[0].value.id == "scheduling_job_api"
    # Ordering is the whole point: the sink is filled before the catalog's caller could use it,
    # and both read one name.
    assert sinks[0].lineno < mounted[0].lineno


def test_the_deployed_runtime_fills_the_holder_the_catalog_reads() -> None:
    """One holder, adopted by the app builder and read by the catalog, proven on the shipped AST."""

    tree = _tree(PRODUCTION)

    def keyword(call_name: str, arg: str) -> ast.keyword:
        calls = _calls_to(tree, call_name)
        assert calls, f"no {call_name} call in production_runtime.py"
        found = [kw for call in calls for kw in call.keywords if kw.arg == arg]
        assert found, f"{call_name}(...) no longer passes {arg}"
        return found[0]

    tools = keyword("build_ai_action_tools", "schedule_calculate")
    assert isinstance(tools.value, ast.Call)
    assert isinstance(tools.value.func, ast.Name)
    assert tools.value.func.id == "ScheduleCalculateDependencies"
    holder_kw = [kw for kw in tools.value.keywords if kw.arg == "holder"]
    assert len(holder_kw) == 1
    assert isinstance(holder_kw[0].value, ast.Name)
    assert holder_kw[0].value.id == "ai_scheduling_job_holder"

    sink = keyword("build_project_lifecycle_wsgi_app", "scheduling_job_api_sink")
    assert isinstance(sink.value, ast.Attribute)
    assert sink.value.attr == "adopt"
    assert isinstance(sink.value.value, ast.Name)
    assert sink.value.value.id == "ai_scheduling_job_holder"
    # Same name on both sides: the catalog's holder is the app's adoption target, so the tool
    # cannot be reading an object the routes never filled.
    assert holder_kw[0].value.id == sink.value.value.id

    # One holder object is constructed on the deployed runtime; two would be two authorities to
    # adopt, and the holder refuses the second anyway.
    holders = [
        call
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "SchedulingJobApiHolder"
    ]
    assert len(holders) == 1, holders
    # And the holder is filled before the catalog is built -- the seam exists because the app that
    # adopts is composed after the tools that read it.
    tools_call = _calls_to(tree, "build_ai_action_tools")[0]
    app_call = _calls_to(tree, "build_project_lifecycle_wsgi_app")[0]
    assert app_call.lineno > tools_call.lineno


def test_the_preview_and_connector_compose_no_durable_run_and_carry_no_write_id() -> None:
    """Their gap is the product's boundary, recorded so it reads as a decision rather than an oversight.

    Neither surface hands the builder a job repository or a runner, so no :class:`SchedulingJobAPI`
    exists to adopt; the id is absent from their catalogs, and the registry documents it as a gap.
    """

    for path in (PREVIEW, CONNECTOR):
        text = path.read_text(encoding="utf-8")
        for mention in (
            "SchedulingJobAPI",
            "compose_scheduling_job_api",
            "scheduling_job_repository",
            "schedule_calculate",
            "SchedulingJobApiHolder",
        ):
            assert mention not in text, f"{path.name} mentions {mention}"
        calls = _calls_to(_tree(path), "build_ai_action_tools")
        if calls:
            assert "schedule_calculate" not in _keywords(calls[0]), path.name


# ------------------------------------------------------------------------ the live composition


def _built_app(sink):
    from tests.test_schedule_query_production_composition import (
        _durable_job_fixture,
        _lifecycle_api,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.scheduling_job_lifecycle import InMemorySchedulingJobRepository

    snapshot_repo, context_repo, registry = _durable_job_fixture(NOW)
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(NOW),
        snapshot_repository=snapshot_repo,
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=context_repo,
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        scheduling_job_repository=InMemorySchedulingJobRepository(),
        scheduling_worker_token="wiring-token",
        scheduling_job_api_sink=sink,
    )
    return app


def _request(app, method, path, *, body: bytes = b"", cookie=None, headers=None):
    from io import BytesIO

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for name, value in (headers or {}).items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    seen: dict[str, object] = {}

    def capture(line, response_headers, exc_info=None):
        seen["status"] = line
        return None

    chunks = b"".join(app(environ, capture))
    return int(str(seen["status"]).split(" ", 1)[0]), json.loads(chunks or b"{}")


def test_the_sink_hands_the_assistant_the_object_the_routes_answer_from() -> None:
    """End to end, on a booted app: one register, so a route's run is the assistant's duplicate.

    The assistant submits the snapshot the *route* already queued and must be told
    ``deduplicated`` with the same job id -- which can only happen if both surfaces share the one
    ``SchedulingJobService`` that owns the single-flight key.
    """

    holder = SchedulingJobApiHolder()
    app = _built_app(holder.adopt)
    assert isinstance(holder.jobs, SchedulingJobAPI)

    status, served = _request(
        app,
        "POST",
        "/api/v1/schedule/projects/P-1/jobs",
        body=json.dumps({"snapshot_id": "S-PROD"}).encode(),
        cookie="s1",
    )
    assert status == 202, (status, served)
    assert served["state"] == "QUEUED"

    scope = SchedulingJobScope(
        tenant_id="T-1",
        project_id="P-1",
        project_revision=9,
        user_id="u1",
        roles=frozenset({"project_admin"}),
    )
    # The assistant's own path: a tool over the holder, no repository of its own.
    tool = build_schedule_calculate_tool(
        deps=ScheduleCalculateDependencies(holder=holder),
        idempotency_store=None,  # type: ignore[arg-type]
        transaction_manager=None,  # type: ignore[arg-type]
    )
    from construction_pm.ai_action_runtime import AIActionRuntimeContext
    from construction_pm.ai_action_boundary import AIActionProposal

    context = AIActionRuntimeContext(
        tenant_id="T-1",
        project_id="P-1",
        subject_id="u1",
        project_revision_id="9",
        roles=frozenset({"project_admin"}),
        session_id="wiring-session",
    )
    proposal = AIActionProposal(
        tenant_id="T-1",
        project_id="P-1",
        proposal_id="prop-1",
        tool_name=TOOL_ID,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by="u1",
        project_revision_id="9",
        resource_domain=tool.resource_domain,
    )
    proposal.validate()
    payload = tool.validate_payload({"snapshot_id": "S-PROD"})
    tool.validate_scope(payload, context)
    answer = dict(tool.execute(payload, proposal, "key-1", context))

    assert answer["status"] == "deduplicated", answer
    assert answer["job"]["job_id"] == served["job_id"]
    assert answer["job"]["request_fingerprint"] == served["request_fingerprint"]
    assert answer["provenance"]["writes_performed"] == 0
    assert answer["provenance"]["recalculation_performed"] is False
    assert answer["provenance"]["service"] == "SchedulingJobAPI"

    # The worker is served by the same app: ticking through the route moves the row the holder reads.
    status, tick = _request(
        app, "POST", "/api/v1/schedule/worker/tick", body=b"{}", headers={"X-Worker-Token": "wiring-token"}
    )
    assert status == 200, (status, tick)
    assert tick["outcome"]["succeeded"] == 1
    through_holder = holder.jobs.status(scope, served["job_id"])
    assert through_holder.job.state.value == "SUCCEEDED"
    assert through_holder.job.job_id == answer["read_back"]["job_id"]
    # And once the run is terminal, the register's single-flight window has closed: a fresh ask is
    # a new QUEUED row for the same fingerprint, not a phantom duplicate of a finished one. Stated
    # because the engine de-duplicates *active* runs (find_active), and an assistant that read
    # "same id" here would believe a recalculation happened when none did.
    again = dict(tool.execute(payload, proposal, "key-2", context))
    assert again["status"] == "queued", again
    assert again["job"]["job_id"] != served["job_id"]
    assert again["job"]["request_fingerprint"] == served["request_fingerprint"]


def test_an_unmounted_surface_leaves_the_holder_empty_and_the_tool_refuses() -> None:
    """The composition's ``None`` travels through the sink as ``None``: nothing half-mounted."""

    holder = SchedulingJobApiHolder()
    holder.adopt(compose_scheduling_job_api(provider=object(), snapshot_repository=None))  # type: ignore[arg-type]
    assert holder.jobs is None
    tool = build_schedule_calculate_tool(
        deps=ScheduleCalculateDependencies(holder=holder),
        idempotency_store=None,  # type: ignore[arg-type]
        transaction_manager=None,  # type: ignore[arg-type]
    )
    with pytest.raises(AIActionRuntimeError):
        tool.validate_payload({"snapshot_id": "S-PROD", "worker_token": "x"})
    answer = _refused_answer(tool)
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_CALCULATE_NOT_MOUNTED"
    assert answer["provenance"]["writes_performed"] == 0


def _refused_answer(tool) -> dict:
    from construction_pm.ai_action_boundary import AIActionProposal
    from construction_pm.ai_action_runtime import AIActionRuntimeContext

    context = AIActionRuntimeContext(
        tenant_id="T-1",
        project_id="P-1",
        subject_id="u1",
        project_revision_id="9",
        roles=frozenset({"project_admin"}),
        session_id="wiring-session",
    )
    proposal = AIActionProposal(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-2",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    proposal.validate()
    payload = tool.validate_payload({"snapshot_id": "S-PROD"})
    tool.validate_scope(payload, context)
    return dict(tool.execute(payload, proposal, "key-9", context))
