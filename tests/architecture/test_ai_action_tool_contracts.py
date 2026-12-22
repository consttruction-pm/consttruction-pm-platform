"""Every tool a deployment composes must survive the Gateway contract.

A tool factory can return a perfect definition and still be unreachable. The
Gateway refuses a capability whose permission is unmapped or whose schema
advertises a type it cannot validate; the assistant skips a tool whose executor
does not follow the runtime's calling convention. Every one of those failures
was live in this repository at once: the legacy schedule tools reached
:func:`build_ai_action_tools` with keyword-only executors, no schemas, no
descriptions and ``action`` words the side-effect map did not know, so the
composition built contracts the Gateway could not register.

These guards therefore audit the tools the product actually composed -
``open_preview_runtime`` for the schedule, calendar, change and report surface,
and the same dependency wiring the stdio connector performs for the Form Builder
surface - rather than a fixture list that could fall behind the composition.
"""

from __future__ import annotations

import inspect
import json
import os
import sqlite3
from pathlib import Path

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_comparison_tools import (
    ProjectComparisonDependencies,
)
from construction_pm.ai_action_coaching_tools import build_coaching_dependencies
from construction_pm.ai_action_team_tools import (
    TEAM_TOOL_NAMES,
    build_team_dependencies,
)
from construction_pm.ai_action_document_tools import (
    DOCUMENT_TOOL_NAMES,
    DocumentToolDependencies,
)
from construction_pm.ai_action_audit_tools import (
    AUDIT_TOOL_NAMES,
    AuditToolDependencies,
)
from construction_pm.ai_action_knowledge_tools import (
    KNOWLEDGE_TOOL_NAMES,
    KnowledgeToolDependencies,
)
from construction_pm.ai_action_schedule_tools import (
    SCHEDULE_CALCULATE_TOOL_NAMES,
    SCHEDULE_COMPARE_TOOL_NAMES,
    ScheduleCalculateDependencies,
    SchedulingJobApiHolder,
)
from construction_pm.http.production_composition import compose_scheduling_job_api
from construction_pm.scheduling_job_lifecycle import InMemorySchedulingJobRepository
from construction_pm.central_audit import CentralAuditAPI, SQLiteCentralAuditStore
from construction_pm.knowledge.runtime import compose_knowledge_services
from construction_pm.knowledge.sqlite_store import SqliteKnowledgeStore
from construction_pm.document_api import DocumentAPI
from construction_pm.document_application import DocumentApplicationService
from construction_pm.document_content_repository import SQLiteDocumentContentRepository
from construction_pm.document_persistence import (
    RolePermissionDocumentLifecycleAuthorizer,
    SQLiteDocumentStore,
)
from construction_pm.enterprise_task_sqlite_repository import (
    SQLiteEnterpriseTaskRepository,
)
from construction_pm.ai_action_bid_tools import (
    BID_TOOL_NAMES,
    build_bid_dependencies,
)
from construction_pm.administration_application import AdministrationApplicationService
from construction_pm.administration_persistence import SQLiteAdministrationStore
from construction_pm.backend_p0.persistence import SQLiteBackendP0Repository
from construction_pm.ai_action_form_tools import FormToolDependencies
from construction_pm.ai_action_report_intelligence_tools import (
    REPORT_TOOL_NAMES,
    ReportToolDependencies,
)
from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import (
    Permission,
    default_project_policy,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.coaching_persistence import SQLiteCoachingSessionStore
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.form_builder_api import FormBuilderAPI
from construction_pm.form_builder_repository import SQLiteFormBuilderRepository
from construction_pm.p6_baseline_activity_repository import (
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_repository import SQLiteP6BaselineRepository
from construction_pm.p6_baseline_update import P6BaselineUpdateService
from construction_pm.p6_current_activity_value_repository import (
    SQLiteP6CurrentActivityRepository,
)
from construction_pm.p6_resource_master_repository import SQLiteP6ResourceRepository
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PreviewStore
from construction_pm.project_collaboration import (
    ProjectAccessService,
    SqlProjectAccessStore,
)
from construction_pm.project_comparison import ProjectComparisonService
from construction_pm.qoder_agent_bridge import QODER_AGENT_TOOL_NAMES
from construction_pm.qoder_capability_registration import (
    CANONICAL_CAPABILITY_PERMISSIONS,
    canonical_permission_for,
    register_tools_as_capabilities,
)
from construction_pm.report_api import ReportAPI
from construction_pm.report_application import (
    AuthoritativeReportDataset,
    ReportApplicationService,
)
from construction_pm.report_persistence import SQLiteReportStore
from construction_pm.risk_persistence import SQLiteRiskStore
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)


def _initialise(store):
    """Create the store's own tables, as the connector does when it boots."""

    store.initialize()
    return store


# The assistant's own surface: the schedule, calendar, global-change and report
# tools the preview/production app registers.
APP_COMPOSED: tuple[AIActionToolDefinition, ...] = ()
CONNECTOR_COMPOSED: tuple[AIActionToolDefinition, ...] = ()


def _compose_app_tools(tmp_path: Path) -> tuple[AIActionToolDefinition, ...]:
    previous = os.environ.get("CUBI_AI_ACTIONS_ENABLED")
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    try:
        runtime = open_preview_runtime(tmp_path / "contracts.sqlite3", reset=True)
    finally:
        if previous is None:
            os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        else:
            os.environ["CUBI_AI_ACTIONS_ENABLED"] = previous
    try:
        return tuple(runtime.ai_action_tools)
    finally:
        runtime.close()


def _compose_connector_tools(tmp_path: Path) -> tuple[AIActionToolDefinition, ...]:
    """The stdio connector's composition, copied from ``mcp_server_cli.main``.

    The connector is what Qoder launches, so its tool set is part of the surface
    this guard must cover; it is built over the same store a deployment bootstraps.
    """

    connection = sqlite3.connect(str(tmp_path / "connector.sqlite3"))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    PreviewStore(connection)
    transaction_manager = SQLiteTransactionManager(connection)
    policy = default_project_policy()
    access_store = SqlProjectAccessStore.for_preview(connection)
    access_store.ensure_schema()
    project_access = ProjectAccessService(access_store)
    comparison = ProjectComparisonDependencies(
        comparison_service=ProjectComparisonService(
            baseline_service=P6BaselineUpdateService(
                repository=SQLiteP6BaselineActivityRepository(connection),
                transaction_manager=transaction_manager,
                baseline_repository=SQLiteP6BaselineRepository(connection),
                current_source=SQLiteP6CurrentActivityRepository(connection),
            ),
            activity_repository=None,
            snapshot_repository=SQLiteScheduleInputSnapshotRepository(connection),
        )
    )
    forms = FormToolDependencies(
        form_api=FormBuilderAPI(SQLiteFormBuilderRepository(connection), policy),
        authorization_policy=policy,
        project_access=project_access,
    )
    reports = ReportToolDependencies(
        report_api=ReportAPI(
            ReportApplicationService(
                _initialise(SQLiteReportStore(connection)),
                AuthoritativeReportDataset(
                    SQLiteActivityMasterRepository(connection),
                    SQLiteP6ResourceRepository(connection),
                    _initialise(SQLiteRiskStore(connection)),
                ),
                policy,
                transaction_manager,
            )
        ),
        authorization_policy=policy,
        project_access=project_access,
    )
    return build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=transaction_manager,
        project_comparison=comparison,
        form_tools=forms,
        report_intelligence=reports,
        # The connector composes coaching over the journal store on its own connection, which is
        # the composition this guard has to see: coaching needs no project register, so it is the
        # one family the connector builds from a store alone.
        coaching=build_coaching_dependencies(
            session_store=SQLiteCoachingSessionStore(connection),
            authorization_policy=policy,
            project_access=project_access,
        ),
        # Bids are the other family the connector builds itself, over the procurement register and
        # the currency rows on the connection Qoder pointed it at.
        # The task register is the one Enterprise store whose adapter takes a connection without
        # running a statement, so the connector composes the coordination family too; the same
        # three ids must reach the host that launches this server.
        teams=build_team_dependencies(
            tasks=_initialise(SQLiteEnterpriseTaskRepository(connection)),
            authorization_policy=policy,
            project_access=project_access,
        ),
        bids=build_bid_dependencies(
            repository=SQLiteBackendP0Repository(connection),
            administration=AdministrationApplicationService(
                _initialise(SQLiteAdministrationStore(connection)),
                policy,
                transaction_manager,
            ),
            authorization_policy=policy,
            project_access=project_access,
        ),
        # The Work Products and Documents family is composed by the connector over the
        # documents register on the same connection, through the canonical DocumentAPI.
        documents=DocumentToolDependencies(
            document_api=DocumentAPI(
                DocumentApplicationService(
                    _initialise(SQLiteDocumentStore(connection)),
                    policy,
                    RolePermissionDocumentLifecycleAuthorizer(),
                    transaction_manager,
                    content_repository=_initialise(
                        SQLiteDocumentContentRepository(connection)
                    ),
                )
            ),
            authorization_policy=policy,
            project_access=project_access,
        ),
        # The audit history reads the central audit register on the same connection,
        # through the canonical CentralAuditAPI.
        audit=AuditToolDependencies(
            central_audit_api=CentralAuditAPI(
                SQLiteCentralAuditStore(connection), policy
            ),
            authorization_policy=policy,
            project_access=project_access,
        ),
        # The corpus reads the knowledge base on this same connection through the canonical
        # KnowledgeAPI, exactly as ``mcp_server_cli.main`` composes it.
        knowledge=KnowledgeToolDependencies(
            knowledge_api=compose_knowledge_services(
                policy=policy, store=SqliteKnowledgeStore(connection)
            ).api,
            authorization_policy=policy,
            project_access=project_access,
        ),
    )


def _compose_durable_tools(tmp_path: Path) -> tuple[AIActionToolDefinition, ...]:
    """The one family only the deployed surface composes, built over the deployed seam.

    ``schedule.calculate`` exists where a durable scheduling-job register exists. Neither the
    preview nor the stdio connector passes ``build_project_lifecycle_wsgi_app`` a job repository or
    a runner, so no :class:`SchedulingJobAPI` is composed for them to hand over. This helper fills
    a holder the way ``production_runtime.py`` does -- through ``compose_scheduling_job_api`` and
    the builder's ``scheduling_job_api_sink`` -- so the guards below audit a real composition rather
    than a permission row that points at nothing. Only this family is composed here; the rest of the
    deployed catalog is the same code the app surface above already builds.
    """

    connection = sqlite3.connect(str(tmp_path / "durable.sqlite3"))
    connection.row_factory = sqlite3.Row
    transaction_manager = SQLiteTransactionManager(connection)
    holder = SchedulingJobApiHolder()
    holder.adopt(
        compose_scheduling_job_api(
            # The provider is only read by the runner when a worker claims a job. Nothing in this
            # file ticks a worker, and ``inline`` mode is what lets a register exist without a live
            # calculation; the object the tool submits through is the real composed API.
            provider=type("StandInScheduleProvider", (), {})(),
            snapshot_repository=None,
            scheduling_job_repository=InMemorySchedulingJobRepository(),
            scheduling_execution_mode="inline",
            scheduling_worker_token="contracts-fixture-token",
        )
    )
    return build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=transaction_manager,
        schedule_calculate=ScheduleCalculateDependencies(holder=holder),
    )


@pytest.fixture(scope="module", name="composed")
def _composed(tmp_path_factory) -> dict[str, tuple[AIActionToolDefinition, ...]]:
    shared = tmp_path_factory.mktemp("contracts")
    return {
        "app": _compose_app_tools(shared),
        "connector": _compose_connector_tools(shared),
        "durable": _compose_durable_tools(shared),
    }


@pytest.fixture(scope="module")
def tools(composed) -> dict[str, AIActionToolDefinition]:
    """Name -> definition across every composition the product runs."""

    merged = {
        tool.tool_name: tool
        for tool in (*composed["app"], *composed["connector"], *composed["durable"])
    }
    assert merged, "the compositions built no tools to audit"
    return merged


@pytest.fixture(scope="module")
def contracts(composed) -> dict[str, object]:
    """Register every composed tool as a Gateway capability, for real.

    ``CapabilityRegistry.register`` runs ``CapabilityContract.validate()``, so
    registration is the assertion: an unmapped permission or an invalid schema
    raises here instead of quietly shrinking what Qoder can discover.
    """

    by_name: dict[str, object] = {}
    for tool in (*composed["app"], *composed["connector"], *composed["durable"]):
        registered = register_tools_as_capabilities(CapabilityRegistry(), (tool,))
        by_name[tool.tool_name] = registered[0]
    return by_name


_PERMISSION_VALUES = {member.value for member in Permission}


class TestTheCompositionsExposeRealCapabilities:
    def test_the_schedule_and_report_tools_reach_the_assistant(
        self, composed
    ) -> None:
        # These ids were unreachable before the registry bridged the legacy tools;
        # naming them keeps a regression from passing as "the composition changed".
        names = {tool.tool_name for tool in composed["app"]}
        assert {
            "calendar.read",
            "calendar.working_days.update",
            "change.history.read",
            "evm.summary",
            "global_change.execute",
            "global_change.preview",
            "management.report",
            "project.data_date.read",
            "project.data_date.update",
            "resource.capacity",
            "resource.leveling",
            "schedule.critical_path",
            "wbs.tree",
        } <= names

    def test_the_connector_exposes_the_form_builder_surface(self, composed) -> None:
        names = {tool.tool_name for tool in composed["connector"]}
        assert {"form_create", "form_read", "form_submission_write"} <= names
        assert "project.comparison" in names

    def test_both_surfaces_expose_the_report_intelligence_ids(self, composed) -> None:
        # §5 runs through Qoder (the connector) and through the native assistant, so
        # the ids must be present in each composition, not merely in the registry doc.
        for surface in ("app", "connector"):
            names = {tool.tool_name for tool in composed[surface]}
            assert set(REPORT_TOOL_NAMES) <= names, f"{surface} composes {sorted(names)}"

    def test_both_surfaces_expose_the_bid_comparison_ids(self, composed) -> None:
        # compare_contractor_bids reaches the user through the native assistant and through the
        # connector Qoder launches, so an id present only in the roadmap document is a failure.
        for surface in ("app", "connector"):
            names = {tool.tool_name for tool in composed[surface]}
            assert set(BID_TOOL_NAMES) <= names, f"{surface} composes {sorted(names)}"

    def test_both_surfaces_expose_the_team_coordination_ids(self, composed) -> None:
        # coordinate_team_tasks is one capability line: the assistant surface and the connector must
        # both carry the three ids, and neither may arrive with a write the acceptance boundary
        # holds back. The task repositories take a connection without running a statement, which is
        # why this family composes on the deployed runtime where procurement cannot.
        for surface in ("app", "connector"):
            names = {tool.tool_name for tool in composed[surface]}
            assert set(TEAM_TOOL_NAMES) <= names, f"{surface} composes {sorted(names)}"
        by_name = {
            tool.tool_name: tool
            for tool in (*composed["app"], *composed["connector"])
            if tool.tool_name in TEAM_TOOL_NAMES
        }
        assert set(by_name) == set(TEAM_TOOL_NAMES)
        for name, tool in sorted(by_name.items()):
            assert tool.action == "read", f"{name} presents {tool.action} as a read"
            assert tool.requires_human_approval is False, name
            assert canonical_permission_for(name) == "project.read", name

    def test_both_surfaces_expose_the_document_library_ids(self, composed) -> None:
        # The Work Products and Documents family (#2125 §4 / G-10) must reach both the native
        # assistant and the connector Qoder launches, and every id must stay a read on the grant
        # the canonical DocumentAPI enforces.
        for surface in ("app", "connector"):
            names = {tool.tool_name for tool in composed[surface]}
            assert set(DOCUMENT_TOOL_NAMES) <= names, f"{surface} composes {sorted(names)}"
        by_name = {
            tool.tool_name: tool
            for tool in (*composed["app"], *composed["connector"])
            if tool.tool_name in DOCUMENT_TOOL_NAMES
        }
        assert set(by_name) == set(DOCUMENT_TOOL_NAMES)
        for name, tool in sorted(by_name.items()):
            assert tool.action == "read", f"{name} presents {tool.action} as a read"
            assert tool.requires_human_approval is False, name
            assert tool.resource_domain == "document", name
            assert canonical_permission_for(name) == "project.read", name

    def test_both_surfaces_expose_the_audit_history_id(self, composed) -> None:
        # #2125 §4 audit.read reaches the native assistant and the connector Qoder launches,
        # and stays a read on the grant the canonical CentralAuditAPI enforces.
        for surface in ("app", "connector"):
            names = {tool.tool_name for tool in composed[surface]}
            assert set(AUDIT_TOOL_NAMES) <= names, f"{surface} composes {sorted(names)}"
        by_name = {
            tool.tool_name: tool
            for tool in (*composed["app"], *composed["connector"])
            if tool.tool_name in AUDIT_TOOL_NAMES
        }
        assert set(by_name) == set(AUDIT_TOOL_NAMES)
        for name, tool in sorted(by_name.items()):
            assert tool.action == "read", f"{name} presents {tool.action} as a read"
            assert tool.requires_human_approval is False, name
            assert tool.resource_domain == "audit", name
            assert canonical_permission_for(name) == "project.read", name

    def test_both_surfaces_expose_the_knowledge_corpus_ids(self, composed) -> None:
        # The engineering knowledge base reaches the native assistant and the connector
        # Qoder launches, and every id stays a read on ``knowledge.read`` - the permission
        # the canonical KnowledgeAPI enforces itself, unlike the register reads above that
        # ride the project grant.
        for surface in ("app", "connector"):
            names = {tool.tool_name for tool in composed[surface]}
            assert set(KNOWLEDGE_TOOL_NAMES) <= names, f"{surface} composes {sorted(names)}"
        by_name = {
            tool.tool_name: tool
            for tool in (*composed["app"], *composed["connector"])
            if tool.tool_name in KNOWLEDGE_TOOL_NAMES
        }
        assert set(by_name) == set(KNOWLEDGE_TOOL_NAMES)
        for name, tool in sorted(by_name.items()):
            assert tool.action == "read", f"{name} presents {tool.action} as a read"
            assert tool.requires_human_approval is False, name
            assert tool.resource_domain == "knowledge", name
            assert canonical_permission_for(name) == "knowledge.read", name
            assert tool.input_schema["additionalProperties"] is False, name

    def test_the_schedule_comparison_id_reaches_only_the_mounted_surface(
        self, composed
    ) -> None:
        # ``schedule.compare`` reads the reflection difference journal, which the stdio connector
        # does not compose at all: no lifecycle application, no scenario store, no Comparisons
        # window. The id is therefore present on the app surface and pinned absent on the
        # connector, and the registry records the gap rather than letting the connector invent a
        # difference. The contract is the same read contract either way, so it is asserted once
        # here instead of being quietly skipped.
        app_names = {tool.tool_name for tool in composed["app"]}
        connector_names = {tool.tool_name for tool in composed["connector"]}
        assert set(SCHEDULE_COMPARE_TOOL_NAMES) <= app_names, sorted(app_names)
        assert not set(SCHEDULE_COMPARE_TOOL_NAMES) & connector_names, sorted(connector_names)
        for name in SCHEDULE_COMPARE_TOOL_NAMES:
            tool = next(t for t in composed["app"] if t.tool_name == name)
            assert tool.action == "read", f"{name} presents {tool.action} as a read"
            assert tool.requires_human_approval is False, name
            assert tool.resource_domain == "schedule", name
            assert canonical_permission_for(name) == "project.read", name
            assert tool.input_schema["additionalProperties"] is False, name

    def test_the_durable_run_id_reaches_only_the_surface_with_a_register(
        self, composed
    ) -> None:
        # The mirror image of the comparison guard, and for the same reason in reverse: a
        # recalculation needs the durable job register, which only the deployed composition builds
        # because only it hands the builder a job repository or a runner. On the preview and the
        # connector the id is absent rather than present-and-unable, and
        # ``docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md`` records the gap.
        app_names = {tool.tool_name for tool in composed["app"]}
        connector_names = {tool.tool_name for tool in composed["connector"]}
        durable_names = {tool.tool_name for tool in composed["durable"]}
        assert set(SCHEDULE_CALCULATE_TOOL_NAMES) <= durable_names, sorted(durable_names)
        assert not set(SCHEDULE_CALCULATE_TOOL_NAMES) & app_names, sorted(app_names)
        assert not set(SCHEDULE_CALCULATE_TOOL_NAMES) & connector_names, sorted(connector_names)
        for name in SCHEDULE_CALCULATE_TOOL_NAMES:
            tool = next(t for t in composed["durable"] if t.tool_name == name)
            assert tool.action == "create", f"{name} presents {tool.action}"
            assert tool.requires_human_approval is True, name
            assert tool.resource_domain == "schedule", name
            assert canonical_permission_for(name) == "project.write", name
            assert tool.input_schema["additionalProperties"] is False, name
            assert set(tool.input_schema["properties"]) == {"snapshot_id"}, name

    def test_the_assistant_reports_the_tools_it_composes(self, composed) -> None:
        # ``/health`` publishes these names, so a definition object leaking into
        # that list would fail JSON serialisation on a live deployment.
        names = [tool.tool_name for tool in composed["app"]]
        assert json.dumps({"available_tools": names})
        assert len(names) == len(set(names))

    def test_no_definition_survives_as_a_legacy_dict(self, composed) -> None:
        for tool in (*composed["app"], *composed["connector"], *composed["durable"]):
            assert isinstance(tool, AIActionToolDefinition)


class TestEveryToolCarriesADecidableContract:
    def test_advertises_an_object_schema_the_gateway_can_validate(self, tools) -> None:
        broken = []
        for name, tool in sorted(tools.items()):
            schema = tool.input_schema
            if not isinstance(schema, dict) or schema.get("type") != "object":
                broken.append(f"{name}: no object schema")
                continue
            if not isinstance(schema.get("properties"), dict):
                broken.append(f"{name}: properties is not an object")
            required = schema.get("required", [])
            if not isinstance(required, list) or not set(required) <= set(
                schema.get("properties", {})
            ):
                broken.append(f"{name}: requires a field it does not declare")
        assert not broken, "; ".join(broken)

    def test_explains_itself_to_the_model(self, tools) -> None:
        silent = [
            name
            for name, tool in sorted(tools.items())
            if not tool.description.strip() or len(tool.description) > 500
        ]
        assert not silent, f"missing or oversized description: {silent}"

    def test_accepts_the_calling_convention_the_runtime_uses(self, tools) -> None:
        # ``AIActionRuntime._execute`` passes payload, proposal, key, context.
        unusable = []
        for name, tool in sorted(tools.items()):
            try:
                inspect.signature(tool.execute).bind({}, None, "idem-1", None)
                inspect.signature(tool.validate_payload).bind({})
            except TypeError as exc:
                unusable.append(f"{name}: {exc}")
        assert not unusable, "; ".join(unusable)

    def test_validators_return_a_mapping_or_refuse(self, tools) -> None:
        misbehaving = []
        for name, tool in sorted(tools.items()):
            try:
                validated = tool.validate_payload({})
            except (AIActionRuntimeError, TypeError, ValueError):
                # The runtime converts a TypeError/ValueError into
                # AI_ACTION_TOOL_PAYLOAD_INVALID, so a plain refusal is a
                # legitimate answer for an empty payload.
                continue
            except Exception as exc:  # anything else escapes the runtime unmapped
                misbehaving.append(f"{name}: raises {type(exc).__name__}")
                continue
            if not isinstance(validated, dict):
                misbehaving.append(f"{name}: returns {type(validated).__name__}")
        assert not misbehaving, "; ".join(misbehaving)

    def test_is_bound_to_a_permission_the_account_model_can_grant(self, tools) -> None:
        invented = []
        for name in sorted(tools):
            permission = canonical_permission_for(name)
            if permission not in _PERMISSION_VALUES:
                invented.append(f"{name}->{permission}")
        assert not invented, f"permissions Engineering cannot hold: {invented}"

    def test_no_mapping_outlives_a_tool_the_product_composes(self, tools) -> None:
        stale = set(CANONICAL_CAPABILITY_PERMISSIONS) - set(tools) - set(
            QODER_AGENT_TOOL_NAMES
        )
        assert not stale, f"permissions mapped for tools nothing builds: {sorted(stale)}"


class TestWritesAreMarkedAsWrites:
    def test_a_mutation_never_presents_itself_as_a_read(self, tools, contracts) -> None:
        wrong: list[str] = []
        for name, tool in sorted(tools.items()):
            contract = contracts[name]
            if tool.action == "read":
                if (
                    contract.side_effect != "none"
                    or contract.approval_mode != "none"
                    or contract.revision_required
                    or contract.service_binding != f"ai_action_runtime.read:{name}"
                ):
                    wrong.append(f"{name}: a read is not advertised as a read")
                continue
            # ``create``/``update``/``delete`` are the tool's own words for a
            # mutation. Whatever the verb, the contract has to say so: a side
            # effect, a human, a revision, and the proposing service binding.
            if (
                contract.side_effect not in {"write", "destructive"}
                or contract.approval_mode != "human"
                or not contract.revision_required
                or not tool.requires_human_approval
                or contract.service_binding != f"ai_action_runtime.propose:{name}"
            ):
                wrong.append(f"{name}: a mutation is not gated as a mutation")
        assert not wrong, "; ".join(wrong)

    def test_a_verb_the_gateway_cannot_classify_is_refused(self) -> None:
        # An unknown action word used to default to ``side_effect="none"``, which
        # is how a mutating tool became reachable as a read.
        tool = AIActionToolDefinition(
            tool_name="activity.frobnicate",
            action="frobnicate",
            resource_domain="activities",
            requires_human_approval=True,
            validate_payload=lambda payload: dict(payload),
            execute=lambda payload, proposal, key, context: {},
            description="Deliberately unknown verb, to prove registration fails.",
            input_schema={"type": "object", "properties": {}},
        )
        with pytest.raises(ValueError) as refused:
            register_tools_as_capabilities(CapabilityRegistry(), (tool,))
        assert "CUBI_CAPABILITY_SIDE_EFFECT_UNMAPPED" in str(refused.value)

    def test_the_surface_actually_contains_writes(self, tools) -> None:
        writes = {name for name, tool in tools.items() if tool.action != "read"}
        assert {"activity.create", "global_change.execute", "form_publish", "report.run"} <= writes

    def test_every_capability_is_discoverable_by_the_qoder_host(self, contracts) -> None:
        from construction_pm.qoder_host_adapter import QODER_HOST_ID

        hidden = [
            name
            for name, contract in sorted(contracts.items())
            if QODER_HOST_ID not in contract.supported_hosts
        ]
        assert not hidden, f"registered but undiscoverable from Qoder: {hidden}"


class TestTheLegacyBridgeKeepsTheScope:
    """A bridged tool derives its scope from the context, never from a payload."""

    def test_a_proposal_outside_the_authenticated_scope_is_refused(self, tools) -> None:
        tool = tools["calendar.working_days.update"]
        context = AIActionRuntimeContext(
            subject_id="user-1",
            tenant_id="tenant-1",
            project_id="project-1",
            project_revision_id="7",
            roles=frozenset({"planner"}),
        )

        class Foreign:
            tenant_id = "tenant-1"
            project_id = "project-2"
            project_revision_id = "7"
            requested_by = "user-1"

        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute({"calendar_id": "CAL-1"}, Foreign(), "idem-1", context)
        assert "AI_ACTION_TOOL_SCOPE_MISMATCH" in str(refused.value)

    def test_a_revision_the_context_cannot_parse_is_refused(self, tools) -> None:
        tool = tools["project.data_date.update"]
        context = AIActionRuntimeContext(
            subject_id="user-1",
            tenant_id="tenant-1",
            project_id="project-1",
            project_revision_id="07",
            roles=frozenset({"planner"}),
        )

        class Same:
            tenant_id = context.tenant_id
            project_id = context.project_id
            project_revision_id = context.project_revision_id
            requested_by = context.subject_id

        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute({"data_date": "2026-12-10"}, Same(), "idem-1", context)
        assert "PROJECT_REVISION_INVALID" in str(refused.value)


class TestTheReverseDirectionStaysInternal:
    def test_a_deployment_without_a_credential_registers_nothing(self) -> None:
        from construction_pm.qoder_capability_registration import (
            register_qoder_agent_capabilities,
        )

        registry = CapabilityRegistry()
        assert register_qoder_agent_capabilities(registry, client=None) == ()
        assert tuple(registry.snapshot()) == ()
