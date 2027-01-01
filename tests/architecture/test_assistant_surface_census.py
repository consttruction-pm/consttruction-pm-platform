"""§4/§10 - the three tool sets are counted separately, and every difference is explained.

``build_ai_action_tools`` is one function with twenty-odd optional dependency bags, so its output is a
function of who calls it: the preview runtime, the stdio connector and a deployed app each get a
different catalog. Treating one of those numbers as "what Qoder can call" is exactly the mistake §4
warns about ("صرف وجود ابزار در build_ai_action_tools را معادل دسترسی Qoder ندان"), so this file
measures each surface on its own and pins what each difference is made of:

* the preview assistant boots 78 tool definitions, the connector registers 70 capability contracts, and
  43 ids are on both -- the connector's unique 27 are the Form Builder family plus
  ``project.comparison``, the preview's unique 35 are the Part I lifecycle ids the connector never
  composed. Nothing is on a surface that the documentation does not name.
* 37 ids are write-class, and the gated set is *exactly* those 37: no read carries an approval gate,
  no write escapes one (§10/§11).
* the schedule family is missing from both because neither composition passes the durable register it
  needs, which is a named gap in ``ASSISTANT_TOOL_REGISTRY.md`` rather than a tool that can only
  refuse -- proven here by composing the bag and watching the three ids arrive.

The hosted HTTP transport's own set (what a ``tools/list`` really returns through the deployed
composition) is pinned in ``tests/test_mcp_http_production_composition.py``, because measuring it
means booting that app.
"""

from __future__ import annotations

import importlib.util
import re
import sqlite3
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "docs" / "integrations" / "qoder-plugin" / "ASSISTANT_TOOL_REGISTRY.md"

PREVIEW_IDS = 78
CONNECTOR_IDS = 70
SHARED_IDS = 43
WRITE_CLASS_IDS = 37
PREVIEW_WRITES = 31
CONNECTOR_WRITES = 21

#: The ids only a deployment that composed the durable scheduling register builds. See
#: :func:`construction_pm.ai_action_tool_registry.build_ai_action_tools` and Table D of the registry.
DEPLOYMENT_ONLY = frozenset(
    {"schedule.calculate", "schedule.job_status", "schedule.job_result"}
)


def _instrument():
    import sys

    sys.path.insert(0, str(REPO / "src"))
    path = REPO / "tools" / "assistant_contract_integrity.py"
    spec = importlib.util.spec_from_file_location("assistant_contract_integrity", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def surface() -> dict:
    """Both bootable surfaces, composed the way a host composes them."""

    return _instrument().boot()


@pytest.fixture(scope="module")
def classes(surface) -> dict[str, str]:
    """side_effect per id, straight from the contracts rather than from a table in the docs."""

    rows, problems = _instrument().analyse(surface)
    assert not problems, problems
    return {row["id"]: row["side_effect"] for row in rows}


class TestEachSurfaceIsCountedOnItsOwn:
    def test_the_preview_assistant_and_the_connector_are_different_sets(self, surface) -> None:
        preview, connector = set(surface["preview"]), set(surface["connector"])
        assert len(preview) == PREVIEW_IDS, sorted(preview)
        assert len(connector) == CONNECTOR_IDS, sorted(connector)
        assert len(preview & connector) == SHARED_IDS
        assert len(preview | connector) == PREVIEW_IDS + CONNECTOR_IDS - SHARED_IDS

    def test_the_difference_between_the_surfaces_is_exactly_the_families_they_compose(
        self, surface
    ) -> None:
        preview, connector = set(surface["preview"]), set(surface["connector"])
        connector_only = connector - preview
        assert all(name.startswith("form_") or name == "project.comparison" for name in connector_only), (
            f"connector-only ids outside the Form Builder family: {sorted(connector_only)}"
        )
        preview_only = preview - connector
        assert not [name for name in preview_only if name.startswith("form_")], sorted(preview_only)
        # The preview boots the lifecycle services the connector's lighter composition never builds,
        # so the ids that need them are the preview's alone. A form id appearing here would mean the
        # connector lost a family it advertises today.
        assert len(preview_only) == PREVIEW_IDS - SHARED_IDS

    def test_every_advertised_contract_is_bridged_to_the_ai_action_runtime(self, surface) -> None:
        # §2's "no parallel engine" rule, measured on what a host actually registers: a contract is
        # either bridged to ``ai_action_runtime`` for its own id or it is a second implementation of
        # the capability under another name. The connector's 27 ids are not in
        # ``runtime.ai_action_tools`` -- it composes the Form Builder family itself -- so the bridge
        # record is the thing both surfaces have in common.
        assert set(surface["preview"]) <= set(surface["tools"])
        stray = []
        for name, contract in sorted({**surface["preview"], **surface["connector"]}.items()):
            binding = str(getattr(contract, "service_binding", "") or "")
            if not binding.startswith("ai_action_runtime.") or binding.rpartition(":")[2] != name:
                stray.append(f"{name}: {binding or 'no service binding'}")
        assert not stray, f"contracts not bridged to their own runtime call: {stray}"


class TestWritesAreGatedAndReadsAreNot:
    def test_the_gated_set_is_exactly_the_write_class_set(self, surface, classes) -> None:
        every = {**surface["preview"], **surface["connector"]}
        writes = {name for name, effect in classes.items() if effect in ("write", "destructive")}
        assert len(writes) == WRITE_CLASS_IDS
        gated = {
            name
            for name, contract in every.items()
            if getattr(contract, "requires_human_approval", False)
            or getattr(contract, "approval_mode", "") == "human"
        }
        assert gated == writes, f"gated-only: {sorted(gated - writes)} write-only: {sorted(writes - gated)}"
        ungated_writes = sorted(name for name in writes if every[name].approval_mode != "human")
        assert not ungated_writes, f"writes a host may run without a decision: {ungated_writes}"

    def test_each_surface_carries_its_own_share_of_the_writes(self, surface, classes) -> None:
        writes = {name for name, effect in classes.items() if effect in ("write", "destructive")}
        assert len(writes & set(surface["preview"])) == PREVIEW_WRITES
        assert len(writes & set(surface["connector"])) == CONNECTOR_WRITES


class TestTheDocumentationCoversWhatHostsCanCall:
    def test_every_advertised_id_is_named_in_the_registry_document(self, surface) -> None:
        advertised = set(surface["preview"]) | set(surface["connector"])
        text = DOC.read_text(encoding="utf-8")
        named = {
            a or b
            for a, b in re.findall(
                r"`([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)`|`([a-z][a-z]*_[a-z0-9_]+)`", text
            )
        }
        silent = sorted(advertised - named)
        assert not silent, f"ids a host can call that the registry does not describe: {silent}"

    def test_the_output_catalog_and_the_advertised_surface_are_the_same_set(self, surface) -> None:
        from construction_pm.ai_action_output_schemas import OUTPUT_SCHEMAS, UNMEASURED

        advertised = set(surface["preview"]) | set(surface["connector"])
        assert set(OUTPUT_SCHEMAS) == advertised
        assert UNMEASURED == (), f"ids advertised with no measured shape: {UNMEASURED}"


class TestTheScheduleFamilyIsANamedGap:
    """The gap is composition, not absence -- proved by composing the bag it needs."""

    def test_neither_bootable_surface_advertises_the_schedule_family(self, surface) -> None:
        advertised = set(surface["preview"]) | set(surface["connector"])
        assert not (advertised & DEPLOYMENT_ONLY), sorted(advertised & DEPLOYMENT_ONLY)

    def test_the_ids_arrive_once_a_deployment_passes_the_durable_register(self) -> None:
        from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
        from construction_pm.ai_action_schedule_tools import (
            ScheduleCalculateDependencies,
            SchedulingJobApiHolder,
        )
        from construction_pm.ai_action_tool_registry import build_ai_action_tools
        from construction_pm.backend_p0.transactions import SQLiteTransactionManager

        conn = sqlite3.connect(":memory:")
        bags = {
            "idempotency_store": SQLiteAIActionExecutionIdempotencyStore(conn),
            "transaction_manager": SQLiteTransactionManager(conn),
        }
        built = build_ai_action_tools(
            schedule_calculate=ScheduleCalculateDependencies(holder=SchedulingJobApiHolder()),
            **bags,
        )
        names = {tool.tool_name for tool in built}
        assert DEPLOYMENT_ONLY <= names, sorted(DEPLOYMENT_ONLY - names)

    def test_the_registry_document_reports_the_family_as_deployment_only(self) -> None:
        text = DOC.read_text(encoding="utf-8")
        table_d = text.split("## Table D", 1)
        assert len(table_d) == 2, "Table D is where the schedule surface is documented"
        for name in sorted(DEPLOYMENT_ONLY):
            assert f"`{name}`" in table_d[1], name
        assert "deploy" in table_d[1].lower(), "Table D must say why these ids are not on every surface"


#: The six ids the surface audit (84216 §4 / U2) records as bootable on an assistant surface but
#: absent from the deployed composition. The schedule gap above is a whole family missing from both
#: bootable surfaces; these six are the inverse -- each is reachable on one surface, so the deployed
#: transport's silence about them is a real parity gap, not an unbuilt tool. Their deployed-side absence
#: is pinned in ``tests/test_mcp_http_production_composition.py``; here we pin the offline attribution,
#: so moving one onto the surface it was not measured on fires just as adding one to the builder would.
DEPLOYED_ABSENT_GAPS = frozenset(
    {
        "project.plan.create",
        "project.comparison",
        "scenario.simulate_impact",
        "scenario.read_reflection",
        "schedule.compare",
        "progress.read",
    }
)


class TestTheDeployedAbsentGapFamilyIsNamed:
    """U2: the six bootable-but-not-deployed ids are a pinned family, not a docstring sentence."""

    def test_every_gap_id_is_reachable_on_exactly_one_assistant_surface(self, surface) -> None:
        preview, connector = set(surface["preview"]), set(surface["connector"])
        for name in sorted(DEPLOYED_ABSENT_GAPS):
            on = (name in preview) + (name in connector)
            assert on == 1, (
                f"{name} reachable on {on} assistant surfaces, expected exactly one "
                f"(preview={name in preview}, connector={name in connector})"
            )

    def test_project_comparison_is_the_connector_only_member_of_the_gap(self, surface) -> None:
        preview, connector = set(surface["preview"]), set(surface["connector"])
        assert "project.comparison" in connector, "Comparisons window id left the connector"
        assert "project.comparison" not in preview
        for name in sorted(DEPLOYED_ABSENT_GAPS - {"project.comparison"}):
            assert name in preview, f"preview-only gap member missing from the preview runtime: {name}"
            assert name not in connector, f"preview-only gap member leaked onto the connector: {name}"
