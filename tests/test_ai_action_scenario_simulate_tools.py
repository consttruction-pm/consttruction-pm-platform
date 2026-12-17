"""Tests for the what-if simulation AI tool — capability 2 of the V1 roadmap."""
from __future__ import annotations

import io
import json
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import ActivityMaster, SQLiteActivityMasterRepository
from construction_pm.ai_action_read_tools import ScheduleHealthReadDependencies
from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.ai_action_scenario_tools import (
    SUPPORTED_CHANGE_KINDS,
    ScenarioSimulationDependencies,
    build_simulate_schedule_impact_tool,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_schedule_snapshot_publication_api import (
    P6_SCHEDULE_SNAPSHOT_API_VERSION,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.relationship_master_repository import RelationshipMaster, SQLiteRelationshipMasterRepository
from construction_pm.scheduling.activity import (
    ActivityDurationType,
    ActivityStatusCode,
    ActivityType,
    PercentCompleteType,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    PercentCompleteTechnique,
    SQLiteWBSMasterRepository,
    WBSParentKind,
    WBSMaster,
)

TENANT_ID = "cubi-preview-tenant"
TOOL_NAME = "scenario.simulate_impact"


class _Stub:
    """Satisfies the tool's connection coherence: .connection and .repository.connection."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.connection = conn
        self.repository = self


def test_the_tool_is_registered_as_an_approval_required_create() -> None:
    conn = sqlite3.connect(":memory:")
    definition = build_simulate_schedule_impact_tool(
        simulation=ScenarioSimulationDependencies(
            scenario_service=_Stub(conn),  # type: ignore[arg-type]
            difference=_Stub(conn),  # type: ignore[arg-type]
            lifecycle=_Stub(conn),  # type: ignore[arg-type]
            publication_api=_Stub(conn),  # type: ignore[arg-type]
            schedule_facts_provider=_Stub(conn),  # type: ignore[arg-type]
            activity_api=_Stub(conn),  # type: ignore[arg-type]
            calendar_api=_Stub(conn),
            settings_repository=_Stub(conn),
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=_Stub(conn),
    )
    assert definition.tool_name == TOOL_NAME
    assert definition.action == "create"
    assert definition.resource_domain == "scenario"
    assert definition.requires_human_approval is True


def _tool_over(connection: sqlite3.Connection):
    transaction_manager = SQLiteTransactionManager(connection)
    idempotency = SQLiteAIActionExecutionIdempotencyStore(connection)
    tool = build_simulate_schedule_impact_tool(
        simulation=ScenarioSimulationDependencies(
            scenario_service=_Stub(connection),  # type: ignore[arg-type]
            difference=_Stub(connection),  # type: ignore[arg-type]
            lifecycle=_Stub(connection),  # type: ignore[arg-type]
            publication_api=_Stub(connection),  # type: ignore[arg-type]
            schedule_facts_provider=_Stub(connection),  # type: ignore[arg-type]
            activity_api=_Stub(connection),  # type: ignore[arg-type]
            calendar_api=_Stub(connection),
            settings_repository=_Stub(connection),
        ),
        idempotency_store=idempotency,
        transaction_manager=transaction_manager,
    )
    return tool


def test_an_unsupported_change_kind_is_refused_with_the_supported_list(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "t.db"))
    tool = _tool_over(conn)
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload(
            {
                "changes": [
                    {
                        "kind": "activity_remaining_duration_change",
                        "activity_id": "A",
                        "value": 3,
                    }
                ]
            }
        )
    assert str(excinfo.value) == "AI_ACTION_SCENARIO_CHANGE_KIND_UNSUPPORTED"


def test_every_supported_change_kind_is_named_explicitly(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "t.db"))
    tool = _tool_over(conn)
    assert set(SUPPORTED_CHANGE_KINDS) == {
        "activity_duration_set",
        "activity_duration_extension",
        "activity_start_delay",
        "activity_finish_delay",
        "relationship_create",
        "relationship_update",
        "relationship_delete",
        "calendar_assignment",
    }
    validated = tool.validate_payload(
        {
            "changes": [
                {"kind": "activity_duration_set", "activity_id": "A", "duration_value": "4"},
                {"kind": "activity_duration_extension", "activity_id": "A", "duration_value": 2},
                {
                    "kind": "relationship_create",
                    "relationship_id": "R-1",
                    "predecessor_id": "A",
                    "successor_id": "B",
                    "relationship_type": "FS",
                    "lag_value": "1",
                    "lag_unit": "working-day",
                },
                {"kind": "relationship_update", "relationship_id": "R-1", "lag_value": "2"},
                {"kind": "relationship_delete", "relationship_id": "R-1"},
                {
                    "kind": "calendar_assignment",
                    "activity_id": "A",
                    "calendar_id": "CAL-1",
                    "calendar_version": "1",
                },
            ]
        }
    )
    validated_two = tool.validate_payload(
        {"changes": [
            {"kind": "activity_start_delay", "activity_id": "A", "days": 3},
            {"kind": "activity_finish_delay", "activity_id": "A", "days": 2},
        ]}
    )
    assert len(validated_two["changes"]) == 2
    assert len(validated["changes"]) == 6


def test_a_half_populated_change_is_refused(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "t.db"))
    tool = _tool_over(conn)
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_payload({"changes": [{"kind": "activity_duration_set", "activity_id": "A"}]})
    assert str(excinfo.value) == "AI_ACTION_SCENARIO_DURATION_INVALID"


def test_a_session_is_required_before_a_proposal_exists(tmp_path) -> None:
    conn = sqlite3.connect(str(tmp_path / "t.db"))
    tool = _tool_over(conn)
    payload = tool.validate_payload(
        {"changes": [{"kind": "activity_duration_set", "activity_id": "A", "duration_value": "2"}]}
    )
    context = type(
        "Context",
        (),
        {
            "tenant_id": TENANT_ID,
            "project_id": "P-1",
            "project_revision_id": "1",
            "subject_id": "user-1",
            "roles": frozenset({"project_admin"}),
            "session_id": None,
            "validate": lambda self: None,
        },
    )()
    with pytest.raises(AIActionRuntimeError) as excinfo:
        tool.validate_scope(payload, context)
    assert str(excinfo.value) == "AI_ACTION_SCENARIO_SESSION_REQUIRED"


def _request(app, method: str, path: str, cookie: str, body: dict | None = None):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(payload)),
        "CONTENT_TYPE": "application/json",
        "HTTP_COOKIE": f"cp_session={cookie}",
        "wsgi.input": io.BytesIO(payload),
        "wsgi.errors": io.StringIO(),
        "wsgi.url_scheme": "http",
        "SERVER_NAME": "test",
        "SERVER_PORT": "80",
    }
    captured: dict[str, object] = {}

    def start_response(status: str, headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks or b"{}")


def test_a_simulation_runs_through_the_real_assistant_journey(tmp_path) -> None:
    """Assistant turn -> human approval -> execution over the real composition.

    The seeded reference project is the documented acceptance fixture: the
    reflection must carry the change and the Shared Core calculation, and the
    source project must be provably untouched afterwards.
    """
    import os

    from construction_pm.ai_action_boundary import (
        AIActionPermissionGrant,
        UserConfiguredAIActionPermissionAdapter,
    )
    from construction_pm.ai_action_runtime import (
        AIActionRuntime,
        AIActionRuntimeContext,
        SQLiteAIActionRuntimeStore,
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
    from construction_pm.backend_p0.models import BackendScope

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        project_id = "CUBI-REF-001"

        def current_scope():
            summary = runtime.store.get_for_tenant(TENANT_ID, project_id)
            return BackendScope(TENANT_ID, project_id, summary.revision)

        revision = current_scope().project_revision
        grants = (
            AIActionPermissionGrant(
                subject_id="admin-1",
                tenant_id=TENANT_ID,
                project_id=project_id,
                project_revision_id=str(revision),
                resource_domain="scenario",
                operation="create",
                tool_name=TOOL_NAME,
            ),
        )
        action_store = SQLiteAIActionRuntimeStore(runtime.connection)
        action_runtime = AIActionRuntime(
            store=action_store,
            permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
            audit_sink=action_store,
            tools=list(runtime.ai_action_tools),
            transaction_manager=SQLiteTransactionManager(runtime.connection),
        )
        context = AIActionRuntimeContext(
            tenant_id=TENANT_ID,
            project_id=project_id,
            subject_id="admin-1",
            project_revision_id=str(revision),
            roles=frozenset({"project_admin"}),
            session_id=admin.session_id,
        )

        orchestrator = AIAssistantTurnOrchestrator(action_runtime=action_runtime)
        turn = orchestrator.turn(
            context,
            user_message=f"/{TOOL_NAME} " + json.dumps({
                "changes": [
                    {
                        "kind": "activity_start_delay",
                        "activity_id": "CUBI-REF-001-ACT-0002",
                        "days": 500,
                    }
                ]
            }),
            language="en",
        )
        assert turn.kind == "action_proposal", turn
        assert turn.proposal is not None, turn
        assert turn.proposal.status == "proposed", turn.proposal.status

        approved = action_runtime.decide(context, turn.proposal.proposal.proposal_id, approved=True)
        assert approved.status == "approved"
        executed = action_runtime.execute(context, turn.proposal.proposal.proposal_id)
        assert executed.status == "executed"
        result = dict(executed.result or {})
        assert result["contract_version"] == "ai-simulate-schedule-impact.v1", result

        scenario = result["scenario"]
        assert scenario["source_project_id"] == project_id
        assert scenario["reflection_project_id"].startswith(f"{project_id}-sim-")
        assert result["source_immutability"]["unchanged"] is True
        assert (
            result["source_immutability"]["source_revision_before"]
            == result["source_immutability"]["source_revision_after"]
        )
        change = result["changes"][0]
        assert change["kind"] == "activity_start_delay"
        assert change["activity_id"] == "CUBI-REF-001-ACT-0002"
        assert change["after"]["actual_start"] != change["before"]["actual_start"]
        assert change["after"]["actual_finish"] != change["before"]["actual_finish"]
        # The activity is 100 % complete in the reference fixture: its dates are
        # recorded history, so moving them does not re-plan the future, and the
        # unchanged chain/float/finish are the model's honest answer. The impact
        # is proven by a fresh authoritative calculation over the changed input
        # (a new calculation run identity) and the difference service naming the
        # changed row; a future activity's delay would additionally move float.
        assert (
            result["before"]["calculation_run_identity"]
            != result["after"]["calculation_run_identity"]
        )
        assert result["before"]["project_finish"] and result["after"]["project_finish"]
        assert result["before"]["critical_activity_count"] >= 1
        assert result["difference"]["summary"] is not None
        assert result["difference"]["changed_activity_count"] == 1
        assert result["before"]["calculation_run_identity"]
        assert result["after"]["calculation_run_identity"]
        assert result["provenance"]["engine"] == "shared-scheduling-core"
        assert result["provenance"]["reflection_snapshot_id"]
        assert result["resources"]["status"] == "insufficient_data"
        assert result["cost"]["status"] == "insufficient_data"
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()
