"""``issue.*`` answers from the project-issue register each surface already serves.

The Issues window is not a new idea this unit had to find a home for: ``/api/projects/<id>/p6/issues*``
is served by one :class:`~construction_pm.p6_issue_api.P6IssueAPI` that ``preview/runtime.py`` and
``production_runtime.py`` each build, and the seven MCP tools are allowed to answer from *that*
object or from nothing. Two registers over one project is the failure this file pins, because the
things that make an issue write trustworthy -- the revision counter, the append-only journal, the
status-transition table, the reference checks against the resource master and the tracking-layout
register -- all live inside that one object (``p6_issue_api.py``), and a second instance would keep
a second, quietly divergent opinion about them.

The three surfaces reach the register differently, on purpose:

* the preview and the deployment build their tools tuple *before* the register exists, so they hand
  the family a :class:`~construction_pm.ai_action_issue_tools.IssueApiHolder` and ``adopt`` the
  route-mounted API once it is composed -- late binding, and :meth:`adopt` refuses a *second*
  different authority;
* the stdio connector composes the register right there in ``_compose``, in front of the call that
  builds its tools, so it hands over the object itself and needs no holder.

One leg is about a bug this unit actually hit: the preview declares its holder *outside* the
``if ai_actions_enabled:`` gate. Inside it, a deployment that leaves the assistant switched off
raised ``NameError`` at boot, because ``adopt`` runs outside the gate. The booted legs below pin the
order in the only way that counts -- by booting with the flag both ways.
"""

from __future__ import annotations

import ast
import os
import sqlite3
from pathlib import Path

import pytest

REPO = Path(__file__).parents[2]
SRC = REPO / "src" / "construction_pm"
PREVIEW = SRC / "preview" / "runtime.py"
PRODUCTION = SRC / "deployment" / "production_runtime.py"
CONNECTOR = SRC / "mcp_server_cli.py"

RUNTIMES = {"preview": PREVIEW, "deployment": PRODUCTION}
HOLDER = "ai_issue_api_holder"
ISSUE_IDS = (
    "issue.list",
    "issue.read",
    "issue.history",
    "issue.create",
    "issue.update",
    "issue.comment",
    "issue.delete",
)


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _callee(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _keywords(call: ast.Call) -> dict[str, ast.expr]:
    return {kw.arg: kw.value for kw in call.keywords if kw.arg}


def _assigned_once(tree: ast.Module, called: str) -> tuple[str, ast.Assign]:
    """The single ``name = called(...)`` in the tree, with the name it was bound to."""

    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and _callee(node.value) == called
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    ]
    assert len(found) == 1, (
        f"exactly one {called}() construction is expected, found {[f.lineno for f in found]}"
    )
    return found[0].targets[0].id, found[0]


def _adopt_sites(tree: ast.Module, holder: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "adopt"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == holder
    ]


def _sink_call(tree: ast.Module, callee: str) -> ast.Call:
    """The one call to ``callee`` in the file, so its keywords can be inspected."""

    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _callee(node) == callee
    ]
    assert len(found) == 1, f"{callee} is called {len(found)} times, expected one composition site"
    return found[0]


# -- the two runtimes that bind the register late ------------------------------------


@pytest.mark.parametrize(("surface", "path"), sorted(RUNTIMES.items()))
def test_the_family_is_handed_the_holder_and_never_a_second_register(
    surface: str, path: Path
) -> None:
    """``issues=IssueToolDependencies(issue_api=ai_issue_api_holder, ...)`` -- nothing else.

    A sink that named the route's ``P6IssueAPI`` directly would either have to be composed before the
    register exists or would build a second one here; both give the assistant a register that is not
    the window's.
    """

    tree = _tree(path)
    holder_name, _ = _assigned_once(tree, "IssueApiHolder")
    assert holder_name == HOLDER, f"{surface} names its holder {holder_name!r}"
    sink = _keywords(_sink_call(tree, "build_ai_action_tools"))
    assert "issues" in sink, f"{surface} composes no issue family at all"
    dependencies = sink["issues"]
    assert isinstance(dependencies, ast.Call) and _callee(dependencies) == "IssueToolDependencies", (
        f"{surface} hands 'issues' something other than IssueToolDependencies"
    )
    bound = _keywords(dependencies)
    assert isinstance(bound.get("issue_api"), ast.Name) and bound["issue_api"].id == HOLDER, (
        f"{surface} must give the family the holder, not the register itself"
    )
    # The holder is filled by exactly one adoption, from the variable that the web composition also
    # receives -- so the tools and the /issues routes cannot be pointed at different objects.
    adopts = _adopt_sites(tree, HOLDER)
    assert len(adopts) == 1, f"{surface} adopts the register {len(adopts)} times"
    assert isinstance(adopts[0].args[0], ast.Name), (
        f"{surface} must adopt the composed register by name, not build one inline"
    )
    register_name = adopts[0].args[0].id
    built, _ = _assigned_once(tree, "P6IssueAPI")
    assert register_name == built, f"{surface} adopts {register_name!r} but builds {built!r}"
    mounted = [
        value
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        for kw, value in _keywords(call).items()
        if kw == "p6_issue_api"
    ]
    assert len(mounted) == 1, f"{surface} mounts the issue register {len(mounted)} times"
    assert isinstance(mounted[0], ast.Name) and mounted[0].id == register_name, (
        f"{surface} serves its routes from a different object than the tools answer from"
    )


def test_the_preview_declares_its_holder_outside_the_assistant_gate() -> None:
    """The order is load-bearing: ``adopt`` runs whether or not the assistant is switched on."""

    tree = _tree(PREVIEW)
    _, holder_assignment = _assigned_once(tree, "IssueApiHolder")
    adoption = _adopt_sites(tree, HOLDER)[0]
    register_line = _assigned_once(tree, "P6IssueAPI")[1].lineno
    gates = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and "ai_actions_enabled" in ast.dump(node.test)
    ]
    assert gates, "the preview has lost the assistant gate this guard is about"
    enclosing = [
        node.lineno
        for node in gates
        if node.lineno <= holder_assignment.lineno <= (node.end_lineno or node.lineno)
    ]
    assert not enclosing, f"the holder is declared inside the assistant gate at line {enclosing}"
    assert holder_assignment.lineno < adoption.lineno, "the holder is adopted before it is declared"
    assert adoption.lineno > register_line, f"{PREVIEW.name} adopts before the register is built"


# -- the connector, which needs no holder --------------------------------------------


def test_the_connector_composes_one_register_in_front_of_its_tools() -> None:
    """The stdio surface builds its register before the tool call, so late binding is unnecessary.

    ``SQLiteP6IssueRepository`` creates its own relations on construction, so this is the one surface
    where a plain object cannot drift from a route: the connector serves no HTTP routes at all. What
    it must not do is grow a second :class:`P6IssueAPI` or import the holder and fill it twice.
    """

    tree = _tree(CONNECTOR)
    register_name, register_assignment = _assigned_once(tree, "P6IssueAPI")
    register = register_assignment.value
    assert register_name == "connector_issue_api", register_name
    assert _callee(register) == "P6IssueAPI"
    assert not any(
        isinstance(node, ast.Name) and node.id == "IssueApiHolder" for node in ast.walk(tree)
    ), "the connector has no holder to adopt into; a second one would be a second authority"
    builder, _ = _assigned_once(tree, "build_issue_dependencies")
    bound = _keywords(_sink_call(tree, "build_issue_dependencies"))
    assert isinstance(bound.get("issue_api"), ast.Name) and bound["issue_api"].id == register_name, (
        f"{CONNECTOR.name} builds its issue tools over {bound.get('issue_api')!r}"
    )
    sink = _keywords(_sink_call(tree, "build_ai_action_tools"))
    assert isinstance(sink.get("issues"), ast.Name) and sink["issues"].id == builder, (
        f"{CONNECTOR.name} must hand 'issues' the bag it built, not rebuild one inline"
    )
    # The register shares the connector's connection and transaction manager with its expense writes,
    # so one connection owns both the money rows and the issue rows.
    assert any(
        isinstance(node, ast.Call) and _callee(node) == "SQLiteP6IssueRepository"
        for node in ast.walk(register)
    ), "the connector's issue register is not built on the issue repository"
    assert any(
        isinstance(node, ast.Name) and node.id == "conn" for node in ast.walk(register)
    ), f"{CONNECTOR.name} opens a connection of its own instead of reusing the connector's"
    assert any(
        isinstance(node, ast.Name) and node.id == "transaction_manager"
        for node in ast.walk(register)
    ), "the issue writes must join the connector's one transaction manager"


# -- the booted proof ---------------------------------------------------------------


@pytest.mark.parametrize("flag", ("1", "0"))
def test_a_booted_preview_carries_the_family_only_when_the_assistant_is_on(tmp_path, flag: str) -> None:
    """Both flag legs boot for real -- the ``NameError`` this unit produced is unbootable, not red.

    With the flag off the holder is still constructed and still adopted, because the register exists
    for the ``/issues`` routes either way; what is absent is the tool family.
    """

    from construction_pm.preview.runtime import open_preview_runtime

    previous = os.environ.get("CUBI_AI_ACTIONS_ENABLED")
    if flag == "1":
        os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    else:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    try:
        runtime = open_preview_runtime(str(tmp_path / f"issue-flag-{flag}.sqlite3"), reset=True)
    finally:
        if previous is None:
            os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        else:
            os.environ["CUBI_AI_ACTIONS_ENABLED"] = previous
    try:
        names = [tool.tool_name for tool in runtime.ai_action_tools]
        if flag == "1":
            assert runtime.ai_actions_enabled is True
            for name in ISSUE_IDS:
                assert names.count(name) == 1, (name, names)
        else:
            assert runtime.ai_actions_enabled is False
            assert names == [], names
            assert runtime.ai_tool_names == ()
    finally:
        runtime.close()


# -- the negative control -----------------------------------------------------------


@pytest.mark.parametrize(
    ("anchor", "replacement", "expected"),
    (
        (
            "ai_issue_api_holder.adopt(issue_api)",
            "ai_issue_api_holder.adopt(P6IssueAPI(SQLiteP6IssueRepository(connection)))",
            "inline",
        ),
        (
            "issue_api=ai_issue_api_holder,",
            "issue_api=issue_api,",
            "holder",
        ),
    ),
)
def test_the_mutation_that_would_split_the_register_is_caught(
    tmp_path, anchor: str, replacement: str, expected: str
) -> None:
    """Not merely true: the exact regression has to fail the guard, and the real file has to pass it.

    The first mutation gives the holder a register of its own; the second skips the holder so the
    family would have to be composed after the route's object exists -- which is the ordering bug the
    gate leg above describes.
    """

    source = PREVIEW.read_text(encoding="utf-8")
    assert source.count(anchor) == 1, f"the premise of this control moved: {anchor!r}"
    mutated = tmp_path / "runtime_mutated.py"
    mutated.write_text(source.replace(anchor, replacement, 1), encoding="utf-8")
    tree = _tree(mutated)
    if expected == "inline":
        with pytest.raises(AssertionError, match="inline"):
            _assert_single_adoption(tree)
    else:
        with pytest.raises(AssertionError, match="holder"):
            _assert_holder_sink(tree)
    # And the shipped file still satisfies both, which is what shows the control tested the
    # instrument rather than the temporary copy.
    _assert_single_adoption(_tree(PREVIEW))
    _assert_holder_sink(_tree(PREVIEW))


def _assert_single_adoption(tree: ast.Module) -> None:
    adoption = _adopt_sites(tree, HOLDER)[0]
    assert isinstance(adoption.args[0], ast.Name), (
        "the preview must adopt the composed register by name, not build one inline"
    )


def _assert_holder_sink(tree: ast.Module) -> None:
    bound = _keywords(_keywords(_sink_call(tree, "build_ai_action_tools"))["issues"])
    assert isinstance(bound["issue_api"], ast.Name) and bound["issue_api"].id == HOLDER, (
        "the preview must give the family the holder, not the register itself"
    )
