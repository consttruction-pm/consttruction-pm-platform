"""The Scenario family is composed for the hosted engine, not only for the preview.

``compose_scenario_services`` is new; what it replaces is a deployment that had every
piece of the reflection dialogs except the mount. ``ScenarioService``,
``ScenarioDifferenceService`` and ``ScenarioMergeService`` were built only in
``preview/runtime.py``, and ``ScenarioHttpMiddleware`` -- which owns ``/api/scenario*``
and delegates every other path -- was wrapped only around the preview app. The shipped
web client calls those endpoints (``apps/web/src/scenario-api.ts``: reflections,
menu-state, merge, merge/preview, merge/history, copy-baselines, source-links), so on
``cubi-web-preview-git-main`` each one fell through to the lifecycle router and answered
``ROUTE_NOT_FOUND``: a Projects view with a What-If menu and a dialog that could never
read or write a journal.

The rules these legs pin, in the order they can be broken:

* **the deployment's engine answers postgres, and composing the family issues no
  statement and opens no transaction.** ``PostgresScenarioRepository`` takes its schema
  from migration step 77 (``scenario-reflection-registers``). Calling ``initialize()``
  while the WSGI app is being assembled is the CB-15 failure shape: it aborts the real
  boot while every in-process leg stays green.
* **one authority per journal.** The merge dialog writes the reflection and the
  Comparisons window reads it back, so the deployment hands the *same* differences
  service and the *same* store to ``compose_comparisons_service``. Two instances would be
  two authorities over one append-only register -- the failure this module's docstring in
  :mod:`construction_pm.http.production_composition` argues against.
* **``None`` is a real answer, and a partial family is not.** Help G57535-02 printed
  p.19-20 of 61 makes the Copy Baselines dialog part of creating a reflection, and p.22 of
  61 makes the baseline copy part of the merge, so a family wired without the baseline
  registers would answer a marked check box by silently copying nothing. Refusing to mount
  is better than mounting a dialog that lies.
* **the same family is what the assistant, the studio status and the simulation read.**
  ``studios.py`` says its scenario flag "tracks the scenario service the runtime actually composed",
  so a deployment that mounts the middleware may still report BLOCKED only if it did not mount it;
  ``scenario.read_reflection`` is built from the family's services, not a second build, so the
  assistant's answer about a reflection comes from the journal the dialog writes; and
  ``scenario.simulate_impact`` is handed the deployment's own lifecycle, snapshot publication,
  settings register and calendar repositories, because a simulation that wrote through a second set
  would report an impact the comparison journal never saw.

The SQLite slice keeps its behaviour, schema included: the preview runtime's own store
still builds its tables, and the engine decision is shared with every other register
family through :func:`_register_backend` rather than restated here.
"""

from __future__ import annotations

import sqlite3

import pytest

from construction_pm.activity_master_repository import PostgresActivityMasterRepository
from construction_pm.application.authorization import (
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from construction_pm.http.production_composition import (
    _register_backend,
    compose_comparisons_service,
    compose_scenario_services,
)
from construction_pm.scenario_repository import (
    PostgresScenarioRepository,
    SQLiteScenarioRepository,
)
from tests.test_portfolio_selection_postgres_composition import _FakeRequestConnection


class _Register:
    """A repository stand-in that fails loudly if composition reaches for the database."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __getattr__(self, name: str):
        def _never(*_args, **_kwargs):
            raise AssertionError(f"composition must not call {name}()")

        return _never


def _hosted(**overrides):
    """The deployment shape: Postgres repositories over the request-scoped proxy."""

    connection = _FakeRequestConnection()
    activities = PostgresActivityMasterRepository(connection)
    kwargs = dict(
        activities=activities,
        wbs=_Register(),
        relationships=_Register(),
        baselines=_Register(),
        baseline_activities=_Register(),
        baseline_role_assignments=_Register(),
        lifecycle_api=_Register(),
        policy=RoleBasedAuthorizationPolicy(default_role_permissions()),
        transactions=_Register(),
        checkout_lease=None,
        baseline_capture=None,
        data_limits=None,
        id_lengths=None,
        audit_recorder=None,
        clock=None,
    )
    kwargs.update(overrides)
    return kwargs, connection


# ------------------------------------------------------- the deployment composes it

def test_the_hosted_engine_composes_the_scenario_family() -> None:
    kwargs, connection = _hosted()
    family = compose_scenario_services(**kwargs)
    assert family is not None, (
        "the hosted engine used to answer None for every /api/scenario* route"
    )
    scenarios, differences, merge, store = family
    assert store.__class__ is PostgresScenarioRepository
    assert scenarios._scenarios is store
    assert differences._scenarios is store
    assert merge._scenarios is store
    assert connection.statements == [], "composing the family must issue no statement"
    assert connection.transactions_opened == 0
    assert (connection.commits, connection.rollbacks) == (0, 0)


def test_the_family_carries_the_dialogs_input_authorities() -> None:
    """The merge keeps the transaction boundary and the policy the deployment handed it."""

    kwargs, _connection = _hosted()
    transactions, policy = kwargs["transactions"], kwargs["policy"]
    _scenarios, _differences, merge, _store = compose_scenario_services(**kwargs)
    assert merge._transactions is transactions, (
        "a merge without the request transaction could leave the source half-changed"
    )
    assert merge._policy is policy


def test_the_comparisons_window_reads_the_journal_the_merge_writes() -> None:
    """One differences service, one store, for both the window and the dialog."""

    kwargs, _connection = _hosted()
    _scenarios, differences, merge, store = compose_scenario_services(**kwargs)
    comparisons = compose_comparisons_service(
        activities=kwargs["activities"],
        wbs=kwargs["wbs"],
        relationships=kwargs["relationships"],
        lifecycle_api=kwargs["lifecycle_api"],
        audit_recorder=None,
        clock=None,
        differences=differences,
        runs=store,
    )
    assert comparisons is not None
    held = list(vars(comparisons).values())
    assert any(value is differences for value in held), (
        "the window built its own differences service: two authorities over one journal"
    )
    assert any(value is store for value in held)
    assert merge._differences is differences


# ------------------------------------------------ refuse rather than half-mount

def test_a_family_without_the_baseline_registers_mounts_nothing() -> None:
    for absent in ("baselines", "baseline_activities", "baseline_role_assignments"):
        kwargs, _connection = _hosted(**{absent: None})
        assert compose_scenario_services(**kwargs) is None, absent


def test_a_family_without_a_transaction_boundary_mounts_nothing() -> None:
    kwargs, _connection = _hosted(transactions=None)
    assert compose_scenario_services(**kwargs) is None


def test_an_unrecognised_repository_still_mounts_no_scenario_family() -> None:
    opaque = type("Repo", (), {"connection": object()})()
    kwargs, _connection = _hosted(activities=opaque)
    assert _register_backend(opaque) is None
    assert compose_scenario_services(**kwargs) is None


# ------------------------------------------------------------ the SQLite slice intact

def test_the_sqlite_slice_still_builds_its_own_schema() -> None:
    raw = sqlite3.connect(":memory:")
    try:
        holder = type("Repo", (), {"connection": raw})()
        kwargs, _connection = _hosted(activities=holder)
        family = compose_scenario_services(**kwargs)
        assert family is not None
        _scenarios, _differences, _merge, store = family
        assert isinstance(store, SQLiteScenarioRepository)
        tables = {
            row[0]
            for row in raw.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {"scenario_reflection", "scenario_run"} <= tables
    finally:
        raw.close()


# ------------------------------------------- the mounted app answers its own paths

def _drive(app, method: str, path: str, cookie: str | None = None):
    environ = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": ""}
    if cookie:
        environ["HTTP_COOKIE"] = cookie
    seen: list = []
    body = b"".join(app(environ, lambda status, headers: seen.append((status, headers))))
    return seen[0][0], body


def _wrapped(family) -> tuple:
    """The middleware over an app that answers every path the way the router does alone.

    The inner app is the pre-fix deployment: no scenario mount, so the lifecycle router
    answers ROUTE_NOT_FOUND. Anything the middleware owns therefore cannot be proven by a
    status code alone -- the codes below are the ones only the scenario transport emits.
    """

    from construction_pm.http.scenario_routes import ScenarioHttpMiddleware

    def inner(environ, start_response):
        start_response("404 Not Found", [("Content-Type", "application/json")])
        return [b'{"code":"ROUTE_NOT_FOUND"}']

    middleware = ScenarioHttpMiddleware(
        inner,
        scenarios=family[0],
        merge=family[2],
        lifecycle_api=object(),
    )
    return middleware, inner


def test_the_reflection_paths_are_served_rather_than_reported_missing() -> None:
    raw = sqlite3.connect(":memory:")
    try:
        kwargs, _connection = _hosted(
            activities=type("Repo", (), {"connection": raw})()
        )
        app, inner = _wrapped(compose_scenario_services(**kwargs))
        for path in (
            "/api/projects/p1/scenario/reflections",
            "/api/projects/p1/scenario/menu-state",
            "/api/projects/p1/scenario/merge/history",
            "/api/projects/p1/scenario/copy-baselines",
        ):
            status, body = _drive(app, "GET", path)
            assert status.startswith("401"), f"{path} -> {status} {body!r}"
            assert b"SESSION_REQUIRED" in body, path
            # The same request without the mount: the answer the deployment gave before.
            assert b"ROUTE_NOT_FOUND" in _drive(inner, "GET", path)[1], path
        status, body = _drive(app, "GET", "/api/scenario/source-links")
        assert status.startswith("401") and b"SESSION_REQUIRED" in body, (
            "the register-wide Source Project column (printed p.24 of 61) is not owned either"
        )
    finally:
        raw.close()


def test_the_mount_leaves_every_other_path_to_the_app_beneath_it() -> None:
    """Adding the dialogs must not shadow the lifecycle router by one byte."""

    raw = sqlite3.connect(":memory:")
    try:
        kwargs, _connection = _hosted(
            activities=type("Repo", (), {"connection": raw})()
        )
        app, _inner = _wrapped(compose_scenario_services(**kwargs))
        for path in (
            "/api/projects/p1/p6/activities",
            "/api/projects/p1/p6/comparisons",
            "/api/projects/p1/scenarios",
            "/api/scenario/source-links/extra",
        ):
            status, body = _drive(app, "GET", path)
            assert status.startswith("404") and b"ROUTE_NOT_FOUND" in body, (
                f"{path} was claimed by the scenario mount: {status} {body!r}"
            )
    finally:
        raw.close()


# ------------------------------- the same family carries the assistant and the studio

def _hosted_family():
    kwargs, connection = _hosted()
    return compose_scenario_services(**kwargs), connection


def _registry_tools(**kwargs) -> list:
    from construction_pm.ai_action_tool_registry import build_ai_action_tools

    kwargs.setdefault("idempotency_store", None)
    kwargs.setdefault("transaction_manager", None)
    return build_ai_action_tools(**kwargs)


def test_the_hosted_family_registers_the_reflection_read_tool() -> None:
    """``scenario.read_reflection`` exists on the deployment, over the mounted objects.

    The registry builds a tool per dependency it is handed, so the deployed runtime passing no
    ``scenario_read`` is why the id was absent there while Preview answered it. The tool is
    built from the family's own three services, which is what keeps one difference run and one
    merge journal shared with the dialog.
    """

    from construction_pm.ai_action_runtime import AIActionRuntimeError
    from construction_pm.ai_action_scenario_read_tools import ScenarioReadDependencies

    family, connection = _hosted_family()
    scenarios, differences, merge, _store = family
    deps = ScenarioReadDependencies(
        scenario_service=scenarios, merge=merge, difference=differences
    )
    # The registry refuses to publish an empty tool list, which is the negative control here:
    # handed nothing it does not silently answer with a bare list, and handed the family it
    # carries exactly the one reflection read.
    with pytest.raises(AIActionRuntimeError) as empty:
        _registry_tools()
    assert str(empty.value) == "AI_ACTION_TOOL_REGISTRY_EMPTY"
    tools = _registry_tools(scenario_read=deps)
    by_name = [tool for tool in tools if tool.tool_name == "scenario.read_reflection"]
    assert len(by_name) == 1, [tool.tool_name for tool in tools]
    tool = by_name[0]
    assert tool.action == "read" and tool.resource_domain == "scenario"
    assert tool.requires_human_approval is False, (
        "a reflection read is not an approval subject; merging is, and this tool refuses it"
    )
    assert connection.statements == []


def test_the_hosted_read_tool_authorizes_only_through_the_product_session() -> None:
    """No session means a refusal, not an unscoped store lookup -- and no statement either.

    The five HTTP contexts of the deployed lifecycle router carry ``session_id``; the connector
    contexts do not, so the tool abstains there. Either way the tenant comes from the resolved
    session, never from the payload.
    """

    from construction_pm.ai_action_runtime import AIActionRuntimeError
    from construction_pm.ai_action_runtime import AIActionRuntimeContext
    from construction_pm.ai_action_scenario_read_tools import (
        ScenarioReadDependencies,
        build_scenario_read_tool,
    )

    family, connection = _hosted_family()
    scenarios, differences, merge, _store = family
    tool = build_scenario_read_tool(
        reads=ScenarioReadDependencies(
            scenario_service=scenarios, merge=merge, difference=differences
        ),
        idempotency_store=None,
        transaction_manager=None,
    )
    context = AIActionRuntimeContext(
        subject_id="u1",
        tenant_id="t1",
        project_id="p1",
        project_revision_id="r1",
        roles=frozenset({"project_admin"}),
    )
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.validate_scope({}, context)
    assert str(refused.value) == "AI_ACTION_SCENARIO_SESSION_REQUIRED"

    # A write-shaped argument is refused out loud rather than dropped, so an assistant that
    # meant to create a reflection cannot read a success from a payload it never applied.
    with pytest.raises(AIActionRuntimeError) as shaped:
        tool.validate_payload({"create": True})
    assert "WRITE_FIELD_UNSUPPORTED" in str(shaped.value)
    assert connection.statements == []


def test_the_mounted_deployment_does_not_report_a_blocked_scenario_studio() -> None:
    """``studios.py`` states the flag is the record of what the runtime composed.

    Leaving it ``False`` after mounting the dialogs would print "No revision-bound scenario
    service is mounted" on a deployment whose routes answer -- the studio panel contradicting
    the product. The flag is read from the same object the mount is guarded by, so the two
    cannot drift apart.
    """

    from construction_pm.ai_workbench.studios import (
        Capabilities,
        StudioId,
        StudioStatus,
        studios,
    )

    mounted = {
        studio.id: studio
        for studio in studios(
            Capabilities(proposal_execution=True, scenario_service=True)
        )
    }[StudioId.SCHEDULE_SCENARIO]
    assert mounted.status == StudioStatus.PARTIAL and mounted.can_open
    assert "mounted" in (mounted.blocked_reason or "")

    refused = {
        studio.id: studio for studio in studios(Capabilities(proposal_execution=True))
    }[StudioId.SCHEDULE_SCENARIO]
    assert refused.status == StudioStatus.BLOCKED and not refused.can_open


def _simulation_dependencies(family, activity_repository, policy, manager_connection):
    """The deployed construction, over the deployment's own request connection."""

    from construction_pm.ai_action_scenario_tools import ScenarioSimulationDependencies
    from construction_pm.deployment.production_runtime import _RequestTransactionManager
    from construction_pm.p6_activity_master_api import P6ActivityMasterAPI

    scenarios, differences, _merge, _store = family
    deps = ScenarioSimulationDependencies(
        scenario_service=scenarios,
        difference=differences,
        lifecycle=_Register(),
        publication_api=_Register(),
        schedule_facts_provider=_Register(),
        activity_api=P6ActivityMasterAPI(activity_repository, policy),
        calendar_api=_Register(),
        settings_repository=_Register(),
        relationship_api=_Register(),
        calendar_assignment=_Register(),
    )
    return deps, _RequestTransactionManager(manager_connection)


def test_the_hosted_family_registers_the_simulation_tool() -> None:
    """``scenario.simulate_impact`` answers on the deployment, and its atomicity guard holds.

    The tool refuses to be built unless the transaction manager, the activity repository and the
    idempotency store are the *same* connection object, because a simulation writes a reflection
    project, its activities, its calendar copy and its settings through separate services and must
    commit as one. On SQLite that identity is trivially true; on the deployment every repository is
    built over ``self.connection``, the request-scoped proxy, so the guard either holds for the
    whole family or the tool does not exist. This leg is the proof it holds -- and the second half
    is the proof the guard is not vacuous: over a different connection the same build refuses.
    """

    from construction_pm.ai_action_activity_tools import AIActionExecutionIdempotencyStore
    from construction_pm.ai_action_runtime import AIActionRuntimeError
    from construction_pm.deployment.production_runtime import _RequestTransactionManager

    kwargs, connection = _hosted()
    family = compose_scenario_services(**kwargs)
    deps, manager = _simulation_dependencies(
        family, kwargs["activities"], kwargs["policy"], connection
    )
    store = AIActionExecutionIdempotencyStore(
        connection, placeholder="%s", initialize=False
    )
    tools = _registry_tools(
        scenario_simulation=deps, idempotency_store=store, transaction_manager=manager
    )
    by_name = [
        tool for tool in tools if tool.tool_name == "scenario.simulate_impact"
    ]
    assert len(by_name) == 1, [tool.tool_name for tool in tools]
    tool = by_name[0]
    assert tool.action == "create" and tool.resource_domain == "scenario"
    assert tool.requires_human_approval is True, (
        "a simulation creates a reflection project; it may not run without a decision record"
    )
    assert connection.statements == [], "building the tool must open no transaction"

    other = _FakeRequestConnection()
    mismatched, split_manager = _simulation_dependencies(
        family, PostgresActivityMasterRepository(other), kwargs["policy"], other
    )
    with pytest.raises(AIActionRuntimeError) as refused:
        _registry_tools(
            scenario_simulation=mismatched,
            idempotency_store=store,
            transaction_manager=split_manager,
        )
    assert str(refused.value) == (
        "AI_ACTION_SCENARIO_TOOL_TRANSACTION_CONNECTION_MISMATCH"
    )


def test_an_unmounted_family_registers_no_simulation_tool() -> None:
    """The guard is the family's guard: no reflection store means no simulation, no crash."""

    kwargs, connection = _hosted(baselines=None)
    assert compose_scenario_services(**kwargs) is None
    assert connection.statements == []


