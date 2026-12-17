from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from io import BytesIO

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.enterprise_task import (
    EnterpriseTask,
    EnterpriseTaskPriority,
    EnterpriseTaskStatus,
)
from construction_pm.enterprise_task_sqlite_repository import SQLiteEnterpriseTaskRepository
from construction_pm.preview.runtime import PreviewAIPermissionAdapter, open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, PREVIEW_TENANT_ID

RPS_PROJECT = "preview-rps-01"
TURN_PATH = f"/api/projects/{RPS_PROJECT}/ai/assistant/turn"
AI_ENVIRONMENT = (
    "CUBI_AI_ENABLED",
    "CUBI_AI_ACTIONS_ENABLED",
    "CUBI_AI_REQUIRE_DISTINCT_APPROVER",
    "CUBI_AI_API_KEY",
    "CUBI_AI_BASE_URL",
    "CUBI_AI_MODEL",
)


def _clear_ai_environment(monkeypatch) -> None:
    for name in AI_ENVIRONMENT:
        monkeypatch.delenv(name, raising=False)


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str | None = None):
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path.split("?", 1)[0],
        "QUERY_STRING": path.split("?", 1)[1] if "?" in path else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    payload = None
    try:
        payload = json.loads(chunks.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = None
    return int(str(captured["status"]).split(" ", 1)[0]), payload


def _revision(runtime, user) -> int:
    project = runtime.store.get_for_user(PREVIEW_TENANT_ID, RPS_PROJECT, user.user_id)
    assert project is not None
    return int(project.revision)


def _proposal_rows(runtime, subject_id: str) -> list[tuple[str, str, str]]:
    return [
        (row[0], row[1], row[2])
        for row in runtime.connection.execute(
            "SELECT json_extract(proposal_json,'$.tool_name'), status,"
            " json_extract(proposal_json,'$.requested_by')"
            " FROM ai_action_proposals"
            " WHERE json_extract(proposal_json,'$.requested_by')=?",
            (subject_id,),
        ).fetchall()
    ]


def test_health_reports_the_turn_surface_the_routes_actually_hold(tmp_path, monkeypatch) -> None:
    """The health block may only claim what the composition really mounted."""
    _clear_ai_environment(monkeypatch)
    monkeypatch.setenv("CUBI_AI_ENABLED", "true")
    runtime = open_preview_runtime(tmp_path / "composed.sqlite3", reset=True)
    try:
        assistant = runtime.health()["assistant"]
        assert assistant["enabled"] is True
        assert assistant["actions_enabled"] is True
        assert assistant["turn_surface_composed"] is True
        # The native path is provider-free, so an environment flag alone must never read
        # as "a chat provider exists"; no provider env is set in this process.
        assert assistant["provider_environment_complete"] is False
        registered = {tool.tool_name: tool for tool in runtime.ai_action_tools}
        assert set(assistant["available_tools"]) == set(registered)
        for tool in (
            "risk.identify",
            "risk.register_read",
            "wbs.tree",
            "team.task_read",
            "team.briefing_prepare",
            "activity.create",
        ):
            assert tool in registered
        # The self-declared read is the only thing the permission grant admits without a
        # decision, so what a tool declares for itself is a tested fact, not an assumption.
        for tool in ("risk.identify", "risk.register_read", "wbs.tree", "team.task_read",
                     "team.briefing_prepare"):
            assert registered[tool].action == "read"
            assert registered[tool].requires_human_approval is False
        assert registered["activity.create"].action == "create"
        assert registered["activity.create"].requires_human_approval is True
    finally:
        runtime.close()


def test_actions_enabled_without_the_turn_surface_says_so_and_refuses(tmp_path, monkeypatch) -> None:
    """A proposal surface without the conversational route is reported as such."""
    _clear_ai_environment(monkeypatch)
    monkeypatch.setenv("CUBI_AI_ACTIONS_ENABLED", "true")
    runtime = open_preview_runtime(tmp_path / "uncomposed.sqlite3", reset=True)
    try:
        assistant = runtime.health()["assistant"]
        assert assistant["actions_enabled"] is True
        assert assistant["turn_surface_composed"] is False
        session = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(
            runtime.app, "POST", TURN_PATH,
            body={"expected_revision": _revision(runtime, DEMO_USERS_BY_ROLE["planner"]),
                  "message": "/wbs.tree {}", "language": "en"},
            cookie=session.session_id,
        )
        assert status == 503
        assert body["code"] == "AI_ASSISTANT_NOT_CONFIGURED"
    finally:
        runtime.close()


def test_reader_may_execute_a_registered_read_and_the_server_records_it(
    tmp_path, monkeypatch
) -> None:
    """A self-declared read runs through the same authorization as the panel's REST reads."""
    _clear_ai_environment(monkeypatch)
    monkeypatch.setenv("CUBI_AI_ENABLED", "true")
    runtime = open_preview_runtime(tmp_path / "read.sqlite3", reset=True)
    try:
        viewer = DEMO_USERS_BY_ROLE["viewer"]
        session = runtime.sessions.create(viewer)
        before = len(_proposal_rows(runtime, viewer.user_id))
        status, body = _request(
            runtime.app, "POST", TURN_PATH,
            body={"expected_revision": _revision(runtime, viewer),
                  "message": "/risk.register_read {}", "language": "en"},
            cookie=session.session_id,
        )
        assert status == 200, body
        assert body["contract_version"] == "ai-assistant-turn.v1"
        assert body["kind"] == "answer"
        proposal = body["proposal"]
        assert proposal["tool_name"] == "risk.register_read"
        assert proposal["action"] == "read"
        assert proposal["status"] == "executed"
        assert proposal["requires_human_approval"] is False
        assert proposal["requested_by"] == viewer.user_id
        assert proposal["result"] is not None
        rows = _proposal_rows(runtime, viewer.user_id)
        assert len(rows) == before + 1
        assert (proposal["tool_name"], "executed", viewer.user_id) in rows
        events = [
            row[0] for row in runtime.connection.execute(
                "SELECT event_type FROM ai_action_audit_events"
            ).fetchall()
        ]
        assert "assistant_turn_requested" in events
    finally:
        runtime.close()


def test_a_read_only_session_cannot_prepare_a_mutation_and_nothing_is_stored(
    tmp_path, monkeypatch
) -> None:
    _clear_ai_environment(monkeypatch)
    monkeypatch.setenv("CUBI_AI_ENABLED", "true")
    runtime = open_preview_runtime(tmp_path / "role.sqlite3", reset=True)
    try:
        viewer = DEMO_USERS_BY_ROLE["viewer"]
        session = runtime.sessions.create(viewer)
        before = len(_proposal_rows(runtime, viewer.user_id))
        status, body = _request(
            runtime.app, "POST", TURN_PATH,
            body={
                "expected_revision": _revision(runtime, viewer),
                "message": "/activity.create " + json.dumps({
                    "activity_id": "A9-READER", "name": "must not be prepared",
                    "duration_value": 1, "duration_unit": "working-day", "wbs_id": "wbs-root",
                }),
                "language": "en",
            },
            cookie=session.session_id,
        )
        assert status == 200, body
        assert body["kind"] == "clarification"
        assert body.get("proposal") is None
        assert "not allowed" in str(body["message"]).lower()
        assert len(_proposal_rows(runtime, viewer.user_id)) == before
    finally:
        runtime.close()


def test_stale_revision_is_refused_with_its_own_code(tmp_path, monkeypatch) -> None:
    _clear_ai_environment(monkeypatch)
    monkeypatch.setenv("CUBI_AI_ENABLED", "true")
    runtime = open_preview_runtime(tmp_path / "stale.sqlite3", reset=True)
    try:
        planner = DEMO_USERS_BY_ROLE["planner"]
        session = runtime.sessions.create(planner)
        status, body = _request(
            runtime.app, "POST", TURN_PATH,
            body={"expected_revision": _revision(runtime, planner) + 5,
                  "message": "/risk.register_read {}", "language": "en"},
            cookie=session.session_id,
        )
        assert status == 409
        assert body["code"] == "AI_ASSISTANT_STALE_REVISION"
    finally:
        runtime.close()


def test_permission_grant_follows_the_registered_definition_not_the_caller(
    tmp_path, monkeypatch
) -> None:
    """The read grant keys off fields copied from the tool definition, so it cannot be widened."""
    _clear_ai_environment(monkeypatch)
    monkeypatch.setenv("CUBI_AI_ENABLED", "true")
    runtime = open_preview_runtime(tmp_path / "grant.sqlite3", reset=True)
    try:
        planner = DEMO_USERS_BY_ROLE["planner"]
        viewer = DEMO_USERS_BY_ROLE["viewer"]
        adapter = PreviewAIPermissionAdapter(runtime.sessions, runtime.store)
        revision = str(_revision(runtime, planner))
        sessions = [
            runtime.sessions.create(planner),
            runtime.sessions.create(viewer),
        ]
        read = AIActionProposal(
            tenant_id=PREVIEW_TENANT_ID, project_id=RPS_PROJECT, proposal_id="prop-read",
            tool_name="risk.register_read", action="read", requires_human_approval=False,
            requested_by=planner.user_id, project_revision_id=revision,
        )
        assert adapter.allowed(read, subject_id=sessions[0].user_id) is True
        # An actor with no server-held session, or another subject's session, gets nothing.
        assert adapter.allowed(read, subject_id="preview-absent") is False
        assert adapter.allowed(read, subject_id="   ") is False
        # A caller-supplied "read" label on a mutating tool does not earn the grant: the
        # approval flag is the one copied from the definition, so a mismatch is refused.
        forged = AIActionProposal(
            tenant_id=PREVIEW_TENANT_ID, project_id=RPS_PROJECT, proposal_id="prop-forged",
            tool_name="activity.create", action="read", requires_human_approval=True,
            requested_by=planner.user_id, project_revision_id=revision,
        )
        assert adapter.allowed(forged, subject_id=sessions[0].user_id) is False
        # A registered read stays inside the read path; it never needs write authority.
        stale = AIActionProposal(
            tenant_id=PREVIEW_TENANT_ID, project_id=RPS_PROJECT, proposal_id="prop-stale",
            tool_name="wbs.tree", action="read", requires_human_approval=False,
            requested_by=planner.user_id, project_revision_id="999999",
        )
        assert adapter.allowed(stale, subject_id=sessions[0].user_id) is False
        assert sessions[1].user_id == viewer.user_id
        # A reader keeps the read grant: the mutation limit is applied while the record is
        # created, so this adapter neither widens nor narrows it afterwards.
        assert adapter.allowed(read, subject_id=sessions[1].user_id) is True
    finally:
        runtime.close()


def _seed_project_task(runtime, user_id: str) -> None:
    """One in-progress task in the project the turn route serves."""

    created = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
    SQLiteEnterpriseTaskRepository(runtime.connection).create(
        EnterpriseTask(
            task_id="T-WITNESS-BRIEF", tenant_id=PREVIEW_TENANT_ID,
            title="Close the handover checklist", created_by_user_id=user_id,
            created_at=created, updated_at=created, due_at=created + timedelta(days=1),
            status=EnterpriseTaskStatus.IN_PROGRESS,
            priority=EnterpriseTaskPriority.NORMAL,
            assigned_user_id=user_id, project_id=RPS_PROJECT,
        ),
        idempotency_key="seed-witness-brief", actor_id=user_id, occurred_at=created,
    )


def test_a_brief_with_nothing_to_report_refuses_before_a_record_is_reserved(
    tmp_path, monkeypatch
) -> None:
    """A foreseeable empty read scope is a refusal with its own code, never an uncertain execution."""

    _clear_ai_environment(monkeypatch)
    monkeypatch.setenv("CUBI_AI_ENABLED", "true")
    runtime = open_preview_runtime(tmp_path / "brief.sqlite3", reset=True)
    try:
        planner = DEMO_USERS_BY_ROLE["planner"]
        session = runtime.sessions.create(planner)
        message = '/team.briefing_prepare {"mode": "standup"}'
        before = _proposal_rows(runtime, planner.user_id)
        status, body = _request(
            runtime.app, "POST", TURN_PATH,
            body={"expected_revision": _revision(runtime, planner),
                  "message": message, "language": "en"},
            cookie=session.session_id,
        )
        assert status == 400, body
        assert body["code"] == "TEAM_BRIEF_NOTHING_TO_REPORT", body
        # No answer was rendered, so nothing can be quoted back as the project's data.
        assert body.get("kind") is None and "message" not in body, body
        assert _proposal_rows(runtime, planner.user_id) == before, "the refusal left a record behind"
        stuck = runtime.connection.execute(
            "SELECT status FROM ai_action_proposals WHERE status IN ('uncertain','executing')"
        ).fetchall()
        assert not stuck, f"a read that wrote nothing is reported as {stuck}"

        # Control: the same command on the same route answers once the register holds a task, which
        # is what proves the refusal above described the scope rather than a route that never runs.
        _seed_project_task(runtime, planner.user_id)
        status, body = _request(
            runtime.app, "POST", TURN_PATH,
            body={"expected_revision": _revision(runtime, planner),
                  "message": message, "language": "en"},
            cookie=session.session_id,
        )
        assert status == 200, body
        assert body["kind"] == "answer", body
        assert str(body["message"]).startswith("team.briefing_prepare:"), body
        assert body["proposal"]["status"] == "executed", body
        assert ("team.briefing_prepare", "executed", planner.user_id) in _proposal_rows(
            runtime, planner.user_id
        )
    finally:
        runtime.close()
