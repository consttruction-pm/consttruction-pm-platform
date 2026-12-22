"""``cost.read`` must answer from the Cost API the ``/cost/*`` routes already serve.

``build_ai_action_tools`` registers ``cost.read`` only when handed a ``CostReadDependencies``, and
that bag has to carry the deployment's own ``CostAPI``: the Expenses surface and the assistant would
otherwise read two registers over one project, which is the failure every file in this directory
exists to keep out. Unlike the progress family, none of this degrades to ``None`` on the deployment
-- ``CostAPI`` is composed over ``P6ExpenseCostStore`` (Postgres there, SQLite here) and the same
call already mounts ``/cost/*`` -- so the id is published on all three surfaces, and the connector
carries it too because it built a ``CostAPI`` for the risk tools long before this slice asked.

The unit also computes nothing. Help's remaining-cost figure (Planned minus Actual) lives in
``Expense.with_costs_resolved()`` inside ``cost_persistence.py``, which the canonical service calls
on write, and the tool passes those amounts through with ``provenance.amounts_recomputed`` false. A
second arithmetic site is what the register, the report and the answered turn would disagree on.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
SRC = REPO / "src" / "construction_pm"
PRODUCTION = SRC / "deployment" / "production_runtime.py"
PREVIEW = SRC / "preview" / "runtime.py"
CONNECTOR = SRC / "mcp_server_cli.py"
COST_TOOLS = SRC / "ai_action_cost_tools.py"

SURFACES = {
    "deployment": (PRODUCTION, "cost_api"),
    "preview": (PREVIEW, "cost_api"),
    "connector": (CONNECTOR, "connector_cost_api"),
}

COST_ID = "cost.read"

CASES = [(surface, path, var) for surface, (path, var) in sorted(SURFACES.items())]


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


def _named_in(value: ast.expr | None, name: str) -> bool:
    return isinstance(value, ast.Name) and value.id == name


def _call_sites(path: Path, called: str) -> list[ast.Call]:
    return _calls_in(_tree(path), called)


def _calls_in(tree: ast.Module, called: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _called(node) == called
    ]


def _assigned_calls_in(tree: ast.Module, name: str, called: str) -> list[ast.Call]:
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == name
        and isinstance(node.value, ast.Call)
        and _called(node.value) == called
    ]


def _assigned_call(path: Path, name: str, called: str) -> ast.Call:
    """The single ``name = called(...)`` in ``path``, or a failure that says which half is missing."""

    found = _assigned_calls_in(_tree(path), name, called)
    assert len(found) == 1, (
        f"{path.name} must build {called} exactly once for {name}, found {len(found)}"
    )
    return found[0]


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    found: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            found[child] = parent
    return found


def _inside_gate(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    cursor = parents.get(node)
    while cursor is not None:
        if isinstance(cursor, ast.If) and "ai_actions_enabled" in ast.dump(cursor.test):
            return True
        cursor = parents.get(cursor)
    return False


def _cost_bag_in(tree: ast.Module, label: str, var: str) -> tuple[ast.Call, ast.Call]:
    tools = _calls_in(tree, "build_ai_action_tools")
    assert tools, f"{label} never calls build_ai_action_tools"
    assert len(tools) == 1, f"{label} builds the assistant {len(tools)} times"
    passed = _bound(tools[0]).get("cost")
    assert passed is not None, f"{label} builds the assistant without a cost bag"
    if isinstance(passed, ast.Name):
        found = _assigned_calls_in(tree, passed.id, "CostReadDependencies")
        assert len(found) == 1, f"{label} builds the cost bag {len(found)} times"
        bag = found[0]
    elif isinstance(passed, ast.Call) and _called(passed) == "CostReadDependencies":
        bag = passed
    else:
        raise AssertionError(
            f"{label} hands the assistant a cost bag that is not a CostReadDependencies: "
            + ast.dump(passed)
        )
    assert _named_in(_bound(bag).get("cost_api"), var), (
        f"{label} hands the assistant a Cost API that is not {var}"
    )
    assert _named_in(_bound(bag).get("authorization_policy"), "policy"), (
        f"{label} authorizes the assistant's cost reads with a second policy"
    )
    assert _named_in(_bound(bag).get("project_access"), "project_access"), (
        f"{label} scopes the assistant's cost reads without the deployment's access service"
    )
    return bag, tools[0]


def _cost_bag(path: Path, var: str) -> tuple[ast.Call, ast.Call]:
    """The ``CostReadDependencies`` the tools call receives, and the ``build_ai_action_tools`` itself.

    The deployment binds the bag to a name because two readers need it; the preview and the connector
    build it inside the call. Both shapes are accepted here and both are required to name the one
    object, which is the claim this file is about -- the shape is incidental to it.

    ``path`` is parsed once and the pair comes out of that tree, so a caller that also wants the
    gate placement can walk the *same* parents map. A node looked up in a second parse of the same
    file is a different object, and an ancestor check against the other tree's parents answers
    ``False`` without complaining -- the silent wrong answer the gate test below refuses to carry.
    """

    return _cost_bag_in(_tree(path), path.name, var)


@pytest.mark.parametrize(("surface", "path", "var"), CASES)
def test_each_surface_composes_exactly_one_cost_api(
    surface: str, path: Path, var: str
) -> None:
    # One construction site is the whole point of the family: the tool answers from the register the
    # window writes. A second ``CostAPI(`` would not fail any test on its own, which is why this is a
    # count rather than a search, and why it runs per surface.
    built = _call_sites(path, "CostAPI")
    assert len(built) == 1, f"{path.name} composes {len(built)} Cost API objects"
    assigned = [
        node
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == var for t in node.targets)
    ]
    assert len(assigned) == 1, f"{path.name} binds {var} {len(assigned)} times"
    assert _called(assigned[0].value) == "CostAPI", (
        f"{var} must be the CostAPI construction itself, not a stand-in for it"
    )


@pytest.mark.parametrize(("surface", "path", "var"), CASES)
def test_the_assistant_bag_and_the_tools_read_the_same_cost_object(
    surface: str, path: Path, var: str
) -> None:
    bag, tools = _cost_bag(path, var)
    # The bag names the one object (asserted in _cost_bag) and the Cost API has to be composed before
    # the call that consumes it, or the mount is a name the function has not bound yet.
    composed = _call_sites(path, "CostAPI")[0]
    assert composed.lineno < tools.lineno, (
        f"{path.name} builds the assistant (line {tools.lineno}) before the Cost API "
        f"(line {composed.lineno})"
    )
    assert composed.lineno <= bag.lineno, (
        f"{path.name} hands the assistant a bag built above the Cost API it names"
    )


@pytest.mark.parametrize("path,var", sorted(SURFACES.values()))
def test_the_cost_api_reaches_the_surface_it_mounts(path: Path, var: str) -> None:
    # The window's door and the assistant's door are one object. On the connector there is no app,
    # so the equivalent claim is that the risk tools -- the pre-existing reader -- are handed the
    # same object, which is what the shared store below depends on.
    apps = _call_sites(path, "build_project_lifecycle_wsgi_app")
    risks = _call_sites(path, "build_risk_dependencies")
    assert apps or risks, f"{path.name} mounts neither an app nor the risk family"
    for call in apps + risks:
        assert _named_in(_bound(call).get("cost_api"), var), (
            f"{path.name} line {call.lineno} receives a Cost API other than {var}; "
            "the assistant and this surface would read two registers"
        )


def test_the_deployment_composes_cost_before_the_route_mount_and_the_tools() -> None:
    # Ordering is the boot failure this pins: the bag at :1848 and the mount at :2307 both name
    # ``cost_api``, so moving the construction below either turns a working deployment into a
    # NameError at startup. Measured on this head, not inherited from the previous slice.
    composed = _call_sites(PRODUCTION, "CostAPI")[0]
    bag, tools = _cost_bag(PRODUCTION, "cost_api")
    mount = _call_sites(PRODUCTION, "build_project_lifecycle_wsgi_app")[0]
    assert composed.lineno < bag.lineno < tools.lineno < mount.lineno, (
        composed.lineno,
        bag.lineno,
        tools.lineno,
        mount.lineno,
    )


def test_the_preview_composes_cost_outside_the_assistant_gate() -> None:
    # ``/cost/*`` is served whether or not the assistant is enabled, so the Cost API sits ahead of
    # ``if ai_actions_enabled:`` and only the bag follows it. Moving the construction inside made the
    # preview raise ``UnboundLocalError`` on every boot with the flag off -- the same trap the
    # progress family documents for the tracking object, measured here for this one.
    #
    # Every node below comes out of ONE parse. Ancestors are identity-keyed, so asking a parents map
    # built from a second parse whether a node from the first is gated answers ``False`` quietly, and
    # a gate check that quietly says ``False`` is the assertion this file would then never fail.
    tree = _tree(PREVIEW)
    parents = _parents(tree)
    composed = _calls_in(tree, "CostAPI")
    assert len(composed) == 1, f"the preview composes {len(composed)} Cost API objects"
    assert _inside_gate(composed[0], parents) is False, (
        f"the preview Cost API is composed inside the assistant gate (line {composed[0].lineno})"
    )
    bag, tools = _cost_bag_in(tree, PREVIEW.name, "cost_api")
    assert _inside_gate(tools, parents) is True, (
        "the preview builds its assistant tools outside the gate; the flag would not stop it"
    )
    assert _inside_gate(bag, parents) is True, (
        "the cost bag is the only assistant state here and it must stay gated with the assistant"
    )
    assert composed[0].lineno < tools.lineno
    mount = _calls_in(tree, "build_project_lifecycle_wsgi_app")
    assert mount, "the preview never mounts the lifecycle app"
    for app in mount:
        assert _inside_gate(app, parents) is False, (
            f"the preview mounts /cost/* inside the assistant gate (line {app.lineno})"
        )


def test_the_connector_shares_its_risk_cost_api_with_the_assistant() -> None:
    # The connector built this Cost API for the risk tools' overrun figures long before ``cost.read``
    # existed. Reusing it is the reason the connector mounts the id with nothing half-built: a second
    # store on the same connection would let a candidate risk and an answered expense list disagree.
    built = _assigned_call(CONNECTOR, "connector_cost_api", "CostAPI")
    inner = _bound(built)
    assert len(built.args) == 1 or "service" in inner, (
        "the connector must wrap the canonical CostApplicationService, not a stand-in"
    )
    service = built.args[0] if built.args else inner["service"]
    assert _called(service) == "CostApplicationService", ast.dump(service)
    store = _call_sites(CONNECTOR, "SQLiteCostStore")
    assert len(store) == 1, "the connector composes the cost register more than once"
    bag, _tools = _cost_bag(CONNECTOR, "connector_cost_api")
    assert bag.lineno > store[0].lineno


def test_the_gateway_grants_cost_read_the_permission_the_service_checks() -> None:
    from construction_pm.qoder_capability_registration import (
        CANONICAL_CAPABILITY_PERMISSIONS,
        _SIDE_EFFECT_MAP,
        canonical_permission_for,
    )

    assert canonical_permission_for(COST_ID) == "project.read"
    assert CANONICAL_CAPABILITY_PERMISSIONS[COST_ID] == "project.read"
    # A read is side-effect-free: the alternative would demand a project revision the tool never
    # names and bind it to ``propose`` instead of ``read``.
    assert _SIDE_EFFECT_MAP["read"] == "none"
    with pytest.raises(ValueError, match="CUBI_CAPABILITY_PERMISSION_UNMAPPED"):
        canonical_permission_for("cost.write")


def test_the_tool_itself_gates_the_same_permission_and_writes_nothing() -> None:
    # The grant in the contract is only honest while the service repeats it. Both readings are from
    # the module's own syntax: the scope helper asks for PROJECT_READ and the module never mentions
    # PROJECT_WRITE, so no path through the tool can act on a privilege the contract withholds.
    text = COST_TOOLS.read_text(encoding="utf-8")
    tree = ast.parse(text)
    names = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr.startswith("PROJECT_")
    }
    assert "PROJECT_READ" in names, sorted(names)
    assert "PROJECT_WRITE" not in names, sorted(names)
    assert "def _checked_scope" in text
    # ``action="read"`` and no approval, so the Gateway registers a read binding rather than a
    # proposal the engineer would have to approve for a page they can already open.
    registration = _call_sites(COST_TOOLS, "AIActionToolDefinition")
    assert registration, "the cost module registers no AIActionToolDefinition"
    for call in registration:
        bound = _bound(call)
        stated = {
            kw.arg: kw.value.value
            for kw in call.keywords
            if kw.arg in ("tool_name", "action", "requires_human_approval")
            and isinstance(kw.value, ast.Constant)
        }
        assert stated.get("tool_name") == COST_ID, stated
        assert stated.get("action") == "read", stated
        assert stated.get("requires_human_approval") is False, stated


@pytest.mark.parametrize("flag", ("1", "0"))
def test_a_booted_preview_hands_one_cost_object_to_both_doors(tmp_path, flag: str) -> None:
    from construction_pm.cost_api import CostAPI
    from construction_pm.preview.runtime import open_preview_runtime

    if flag == "1":
        os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    else:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    runtime = open_preview_runtime(str(tmp_path / f"cost-flag-{flag}.sqlite3"), reset=True)
    try:
        assert isinstance(runtime.cost_api, CostAPI), (
            "the preview returns no Cost API, so the published object and the route's are unproven"
        )
        names = [tool.tool_name for tool in runtime.ai_action_tools]
        if flag == "1":
            assert names.count(COST_ID) == 1, names
            assert list(runtime.ai_tool_names).count(COST_ID) == 1, runtime.ai_tool_names
            assert runtime.ai_actions_enabled is True
        else:
            # The gate closes the id, not the register: /cost/* still answers, and the assistant has
            # nothing to route an expense sentence to.
            assert COST_ID not in names, names
            assert runtime.ai_tool_names == ()
            assert runtime.ai_actions_enabled is False
    finally:
        runtime.close()
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)


def test_the_mutation_that_would_break_the_family_is_caught(tmp_path) -> None:
    # Negative control, so the assertions above are not merely true: splitting the object in two --
    # the exact regression this file exists to prevent -- has to fail them. Rewritten into a copy
    # rather than the working tree, because a proof that edits the deployment is not a proof.
    source = PREVIEW.read_text(encoding="utf-8")
    anchor = "cost=CostReadDependencies(\n                        cost_api=cost_api,"
    assert source.count(anchor) == 1, "the premise of this control moved"
    twin = tmp_path / "runtime_mutated.py"
    twin.write_text(
        source.replace(
            anchor,
            "cost=CostReadDependencies(\n                        cost_api=CostAPI(None),",
            1,
        ),
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="not cost_api"):
        _cost_bag(twin, "cost_api")
    # And the untouched preview still passes, which is what shows the control tested the instrument
    # rather than the temporary file.
    _cost_bag(PREVIEW, "cost_api")
