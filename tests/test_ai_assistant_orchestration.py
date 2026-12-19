from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_assistant_orchestration import (
    AIAssistantProviderError,
    AIAssistantTurnOrchestrator,
    DeterministicCommandParser,
)


def build_runtime():
    connection = sqlite3.connect(":memory:")
    store = SQLiteAIActionRuntimeStore(connection)
    executed = []
    grant = AIActionPermissionGrant(
        subject_id="user-1",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision_id="12",
        resource_domain="activities",
        operation="create",
        tool_name="activity.create",
    )

    def validate_payload(payload):
        if set(payload) != {"activity_id", "name", "duration_value", "duration_unit"}:
            raise ValueError("invalid activity payload")
        if not isinstance(payload["activity_id"], str) or not payload["activity_id"].strip():
            raise ValueError("invalid activity id")
        if not isinstance(payload["name"], str) or not payload["name"].strip():
            raise ValueError("invalid activity name")
        if isinstance(payload["duration_value"], bool) or float(payload["duration_value"]) < 0:
            raise ValueError("invalid duration")
        if payload["duration_unit"] not in {"working-day", "working-hour"}:
            raise ValueError("invalid unit")
        return {
            "activity_id": payload["activity_id"].strip(),
            "name": payload["name"].strip(),
            "duration_value": str(payload["duration_value"]),
            "duration_unit": payload["duration_unit"],
        }

    def execute(payload, proposal, idempotency_key, context):
        executed.append(dict(payload))
        return {"activity_id": payload["activity_id"]}

    tool = AIActionToolDefinition(
        tool_name="activity.create",
        action="create",
        resource_domain="activities",
        requires_human_approval=True,
        validate_payload=validate_payload,
        execute=execute,
        description="Create one activity after explicit user approval.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["activity_id", "name", "duration_value", "duration_unit"],
            "properties": {
                "activity_id": {"type": "string", "minLength": 1},
                "name": {"type": "string", "minLength": 1},
                "duration_value": {"type": "number", "minimum": 0},
                "duration_unit": {"type": "string", "enum": ["working-day", "working-hour"]},
            },
        },
    )
    permission_adapter = UserConfiguredAIActionPermissionAdapter(lambda: [grant])
    runtime = AIActionRuntime(
        store=store,
        permission_adapter=permission_adapter,
        audit_sink=store,
        tools=(tool,),
        clock=lambda: datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    return runtime, store, executed, connection


def context():
    return AIActionRuntimeContext(
        subject_id="user-1",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision_id="12",
    )


def test_parser_rejects_empty_message():
    runtime, _, _, connection = build_runtime()
    try:
        parser = DeterministicCommandParser(runtime)
        result = parser.parse(user_message="", language="en", allow_mutations=True)
        assert result.kind == "clarification"
        assert "Empty" in result.message
    finally:
        connection.close()


def test_parser_rejects_unknown_command():
    runtime, _, _, connection = build_runtime()
    try:
        parser = DeterministicCommandParser(runtime)
        result = parser.parse(user_message="/unknown.command {}", language="en", allow_mutations=True)
        assert result.kind == "clarification"
        assert "Unknown command" in result.message
    finally:
        connection.close()


def test_parser_accepts_valid_command():
    runtime, _, _, connection = build_runtime()
    try:
        parser = DeterministicCommandParser(runtime)
        payload = {"activity_id": "A1", "name": "Test", "duration_value": 5, "duration_unit": "working-day"}
        result = parser.parse(
            user_message=f"/activity.create {json.dumps(payload)}",
            language="en",
            allow_mutations=True,
        )
        assert result.kind == "action_proposal"
    finally:
        connection.close()


def test_parser_rejects_invalid_json():
    runtime, _, _, connection = build_runtime()
    try:
        parser = DeterministicCommandParser(runtime)
        result = parser.parse(user_message="/activity.create {invalid}", language="en", allow_mutations=True)
        assert result.kind == "clarification"
        assert "Invalid JSON" in result.message
    finally:
        connection.close()


def test_parser_rejects_mutations_when_disabled():
    runtime, _, _, connection = build_runtime()
    try:
        parser = DeterministicCommandParser(runtime)
        payload = {"activity_id": "A1", "name": "Test", "duration_value": 5, "duration_unit": "working-day"}
        result = parser.parse(
            user_message=f"/activity.create {json.dumps(payload)}",
            language="en",
            allow_mutations=False,
        )
        assert result.kind == "clarification"
        assert "Mutations not allowed" in result.message
    finally:
        connection.close()


def test_orchestrator_creates_proposal():
    runtime, store, executed, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        payload = {"activity_id": "A1", "name": "Test", "duration_value": 5, "duration_unit": "working-day"}
        result = orchestrator.turn(
            context(),
            user_message=f"/activity.create {json.dumps(payload)}",
            language="en",
            allow_mutations=True,
        )
        assert result.kind == "action_proposal"
        assert result.proposal is not None
        assert result.proposal.status == "proposed"
        assert result.proposal.proposal.tool_name == "activity.create"
    finally:
        connection.close()


def test_orchestrator_rejects_invalid_request():
    runtime, _, _, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        with pytest.raises(AIAssistantProviderError) as exc:
            orchestrator.turn(
                context(),
                user_message="",
                language="en",
                allow_mutations=True,
            )
        assert exc.value.code == "AI_ASSISTANT_REQUEST_INVALID"
    finally:
        connection.close()


def test_orchestrator_rejects_invalid_language():
    runtime, _, _, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        with pytest.raises(AIAssistantProviderError) as exc:
            orchestrator.turn(
                context(),
                user_message="/activity.create {}",
                language="invalid-language-tag",
                allow_mutations=True,
            )
        assert exc.value.code == "AI_ASSISTANT_REQUEST_INVALID"
    finally:
        connection.close()


def test_orchestrator_returns_clarification_for_natural_language():
    """An under-specified sentence is answered with the gap, never with a guess.

    The request names the command but supplies none of its four required values, so
    the assistant must ask for those values, propose nothing, and record nothing: a
    proposal built from invented parameters would reach the project through the very
    approval path this test is checking stays shut.
    """
    runtime, _, executed, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        turn_context = context()
        result = orchestrator.turn(
            turn_context,
            user_message="Create an activity for me",
            language="en",
            allow_mutations=True,
        )
        assert result.kind == "clarification"
        assert result.code == "MISSING_PARAMETERS"
        assert "activity.create" in result.message
        for name in ("activity_id", "name", "duration_value", "duration_unit"):
            assert name in result.message, name
        assert result.command_name is None
        assert result.payload is None
        assert result.proposal is None
        assert executed == []
        assert runtime.list_proposals(turn_context) == ()
    finally:
        connection.close()


def test_orchestrator_refuses_a_command_the_registry_does_not_have():
    """Understanding language must not invent a command: only the registry decides."""
    runtime, _, executed, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        turn_context = context()
        # The critical path is a real CUBI concept, but this registry carries no tool
        # for it, so the turn must come back empty-handed.
        result = orchestrator.turn(
            turn_context,
            user_message="show me the critical path",
            language="en",
            allow_mutations=True,
        )
        assert result.kind == "clarification"
        assert result.code == "NO_MATCH"
        assert result.command_name is None
        assert result.proposal is None
        assert executed == []
        assert runtime.list_proposals(turn_context) == ()
    finally:
        connection.close()


def test_orchestrator_blocks_a_mutating_sentence_when_mutations_are_disabled():
    """Language cannot open a write the caller closed: the registry filter runs first."""
    runtime, _, executed, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        turn_context = context()
        result = orchestrator.turn(
            turn_context,
            user_message=(
                "create activity A-1 named \"Pour slab\" duration 5 working-day"
            ),
            language="en",
            allow_mutations=False,
        )
        assert result.kind == "clarification"
        assert result.code == "NO_MATCH"
        assert result.command_name is None
        assert result.proposal is None
        assert executed == []
        assert runtime.list_proposals(turn_context) == ()
    finally:
        connection.close()


def test_orchestrator_understands_a_persian_request_into_the_registered_command():
    """A sentence in the user's own language reaches the same typed command."""
    runtime, _, executed, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        result = orchestrator.turn(
            context(),
            user_message="فعالیت A-1 به نام \"بتن‌ریزی\" با ظرف 5 روز کاری بساز",
            language="fa",
            allow_mutations=True,
        )
        assert result.kind == "action_proposal"
        assert result.command_name == "activity.create"
        assert result.payload == {
            "activity_id": "A-1",
            "name": "بتن‌ریزی",
            "duration_value": "5.0",
            "duration_unit": "working-day",
        }
        # The proposal is created but never executed: approval still belongs to the user.
        assert result.proposal is not None
        assert result.proposal.status == "proposed"
        assert executed == []
    finally:
        connection.close()


def test_capability_question_lists_every_registered_command():
    """Asked what it can do, the assistant answers from the live registry.

    The registry is the only source of the list, so a tool registered later is
    discoverable without anything in the language engine changing.
    """
    runtime, _, executed, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        turn_context = context()
        result = orchestrator.turn(
            turn_context,
            user_message="what can you do?",
            language="en",
            allow_mutations=True,
        )
        assert result.kind == "clarification"
        assert result.code == "CAPABILITIES"
        assert result.language == "en"
        assert "activity.create" in result.message
        assert result.command_name is None
        assert result.proposal is None
        assert executed == []
        assert runtime.list_proposals(turn_context) == ()
    finally:
        connection.close()


def test_capability_question_is_answered_in_the_language_it_was_asked_in():
    runtime, _, _, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        result = orchestrator.turn(
            context(),
            user_message="چه کارهایی می‌توانی انجام بدهی؟",
            language="en",
            allow_mutations=True,
        )
        assert result.kind == "clarification"
        assert result.code == "CAPABILITIES"
        # The client's UI tag was English; the sentence was Persian, and the reply
        # follows the sentence.
        assert result.language == "fa"
        assert result.message.startswith("من می‌توانم")
        assert "/activity.create" in result.message
    finally:
        connection.close()


def test_an_unrelated_sentence_does_not_get_the_capability_list():
    """The capability answer needs an empty request, not any request it cannot run."""
    runtime, _, _, connection = build_runtime()
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        result = orchestrator.turn(
            context(),
            user_message="sing about the weather",
            language="en",
            allow_mutations=True,
        )
        assert result.kind == "clarification"
        assert result.code == "NO_MATCH"
        assert "activity.create" not in result.message
    finally:
        connection.close()


def test_parser_reports_the_command_it_resolved():
    """The parser hands the orchestrator one interpretation of one request."""
    runtime, _, _, connection = build_runtime()
    try:
        parser = DeterministicCommandParser(runtime)
        result = parser.parse(
            user_message="create activity A-1 named \"Pour slab\" duration 5 working-day",
            language="en",
            allow_mutations=True,
            session_project="project-1",
        )
        assert result.kind == "action_proposal"
        assert result.code is None
        assert result.command_name == "activity.create"
        # The payload is what the tool's own validator returned, so the registry keeps
        # the last word on normalisation: it stores this duration as the text "5.0".
        assert dict(result.payload) == {
            "activity_id": "A-1",
            "name": "Pour slab",
            "duration_value": "5.0",
            "duration_unit": "working-day",
        }
    finally:
        connection.close()


def build_read_runtime(*, empty_result: bool):
    """One registered read, granted for reading only, whose executor returns data or nothing.

    The grant carries no write operation, so the read path is exercised without any
    mutation authority in the process.
    """
    connection = sqlite3.connect(":memory:")
    store = SQLiteAIActionRuntimeStore(connection)
    grant = AIActionPermissionGrant(
        subject_id="user-1",
        tenant_id="tenant-1",
        project_id="project-1",
        project_revision_id="12",
        resource_domain="risks",
        operation="read",
        tool_name="risk.register_read",
    )

    def execute(payload, proposal, idempotency_key, context):
        return None if empty_result else {"risks": [], "revision": proposal.project_revision_id}

    tool = AIActionToolDefinition(
        tool_name="risk.register_read",
        action="read",
        resource_domain="risks",
        requires_human_approval=False,
        validate_payload=lambda payload: dict(payload),
        execute=execute,
        description="Read the canonical risk register.",
        input_schema={"type": "object", "additionalProperties": False, "properties": {}},
    )
    runtime = AIActionRuntime(
        store=store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: [grant]),
        audit_sink=store,
        tools=(tool,),
        clock=lambda: datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    return runtime, connection


def test_read_command_answers_from_the_registered_tool_without_write_authority():
    runtime, connection = build_read_runtime(empty_result=False)
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        result = orchestrator.turn(
            context(),
            user_message="/risk.register_read {}",
            language="en",
            allow_mutations=False,
        )
        assert result.kind == "answer"
        assert result.proposal is not None
        assert result.proposal.status == "executed"
        assert result.proposal.proposal.requires_human_approval is False
        assert result.proposal.result == {"risks": [], "revision": "12"}
        # The reply is the tool payload rendered, not a sentence about it.
        assert result.message == 'risk.register_read: {"revision":"12","risks":[]}'
    finally:
        connection.close()


def test_read_without_a_result_never_reaches_the_executed_state():
    """An "executed" read always carries a citable payload, so no surface can report a
    measurement that the tool did not actually return."""
    runtime, connection = build_read_runtime(empty_result=True)
    try:
        orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
        with pytest.raises(AIActionRuntimeError) as exc:
            orchestrator.turn(
                context(),
                user_message="/risk.register_read {}",
                language="en",
                allow_mutations=False,
            )
        assert str(exc.value) == "AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN"
        rows = connection.execute("SELECT status, result_json FROM ai_action_proposals").fetchall()
        assert [row[0] for row in rows] == ["uncertain"]
        assert rows[0][1] is None
    finally:
        connection.close()
