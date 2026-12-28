"""``issue.*`` -- the seven tools over the deployment's own project-issue register.

Nothing here doubles the register. The claim under test is that an assistant turn writes the row the
issues window writes and refuses the row the register refuses, so every leg runs a real
:class:`construction_pm.p6_issue_api.P6IssueAPI` over :class:`SQLiteP6IssueRepository` on one
in-memory connection -- the composition the connector and the preview runtime mount (production
mounts the same class over ``PostgresP6IssueRepository``) -- and every expected code, revision and
event type below was read off that API's own answers first. The two reference dictionaries are the
narrow exception, and they are the exception ``tests/test_p6_issue_api.py:113-146`` already makes for
the same reason: :class:`P6IssueAPI` is what decides an unknown resource id, and handing it a real
resource master would test that repository instead of this family's pass-through.

Coverage follows the mission's test plan: registry and discovery, the three reads, the four writes
each with read-after-write, idempotency, revision and approval binding, then the negative set
(unauthorized role, unknown field, blank mandatory field, stale revision, illegal transition, replay,
unauthorized destructive, holder refusals), and finally the two surfaces the family must appear on.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_issue_tools import (
    ISSUE_COMMENT_MAX,
    ISSUE_LIST_DEFAULT_LIMIT,
    ISSUE_LIST_MAX_LIMIT,
    ISSUE_TOOL_NAMES,
    ISSUE_WRITE_CONTRACT_VERSION,
    IssueApiHolder,
    IssueToolDependencies,
    build_issue_dependencies,
    build_issue_tools,
)
from construction_pm.ai_action_decision_tools import build_decision_dependencies
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.enterprise_workbench_http import EnterpriseWorkbenchStore
from construction_pm.p6_issue_api import P6_ISSUE_API_VERSION, P6IssueAPI
from construction_pm.p6_issue_repository import (
    ISSUE_STATUS_TRANSITIONS,
    P6IssuePersistenceError,
    SQLiteP6IssueRepository,
)
from construction_pm.qoder_capability_registration import (
    CANONICAL_CAPABILITY_PERMISSIONS,
    canonical_permission_for,
    register_tools_as_capabilities,
)
from construction_pm.tracking_layout import TrackingLayoutError

TENANT = "t1"
PROJECT = "p1"
REVISION = "3"
NOW = datetime(2026, 12, 26, 9, 0, tzinfo=timezone.utc)

#: The row every create leg starts from: the register's own non-empty columns.
BASE = {
    "issue_id": "ISS-1",
    "title": "Utility clash at zone B",
    "description": "Storm line clashes with the foundation grid.",
    "issue_type": "scope",
    "priority": "normal",
    "owner": "u-owner",
    "date_identified": "2026-11-05",
}


class ResourceDictionary:
    """The resource master as the register sees it: an id is a resource only if this says so."""

    def __init__(self, known: dict[str, bool]) -> None:
        self.known = known
        self.asked: list[tuple[str, str, str]] = []

    def get_any_revision(self, tenant_id: str, project_id: str, resource_id: str):
        self.asked.append((tenant_id, project_id, resource_id))
        if resource_id not in self.known:
            return None
        return SimpleNamespace(resource_id=resource_id, is_active=self.known[resource_id])


class LayoutRegister:
    """The tracking layout register, refusing with the store's own error contract."""

    def __init__(self, visible: tuple[str, ...]) -> None:
        self.visible = visible

    def get(self, *, tenant_id: str, project_id: str, layout_id: str, actor_user_id: str):
        if layout_id not in self.visible:
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
        return layout_id


def context(
    *,
    roles: frozenset[str] = frozenset({"planner"}),
    tenant_id: str = TENANT,
    project_id: str = PROJECT,
    revision: str = REVISION,
    subject_id: str = "planner-1",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=tenant_id,
        project_id=project_id,
        subject_id=subject_id,
        project_revision_id=revision,
        roles=roles,
        session_id="session-1",
    )


def drive(
    tool: AIActionToolDefinition,
    payload: dict,
    ctx: AIActionRuntimeContext,
    *,
    key: str = "key-1",
    proposal_revision: str | None = None,
) -> dict:
    """The order the runtime itself imposes: payload, scope, then execution against the proposal.

    ``ai_action_runtime`` calls ``definition.validate_scope`` before it creates a proposal (:589) and
    again before it executes (:774), then serialises the answer (:798) -- so a leg that skips any of
    those steps would be testing a call path the assistant can never make.
    """

    validated = tool.validate_payload(payload)
    tool.validate_scope(validated, ctx)
    record = AIActionProposal(
        tenant_id=ctx.tenant_id,
        project_id=ctx.project_id,
        proposal_id="prop-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=ctx.subject_id,
        project_revision_id=proposal_revision or ctx.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    record.validate()
    result = dict(tool.execute(validated, record, key, ctx))
    json.dumps(result, sort_keys=True)
    return result


class Harness:
    """One connection, one register, one tool catalog -- the register answers the tools and the test."""

    def __init__(
        self,
        *,
        resources: ResourceDictionary | None = None,
        layouts: LayoutRegister | None = None,
        api: P6IssueAPI | IssueApiHolder | None = None,
    ) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.transaction_manager = SQLiteTransactionManager(self.connection)
        self.register = P6IssueAPI(
            SQLiteP6IssueRepository(self.connection),
            default_project_policy(),
            self.transaction_manager,
            resource_repository=resources,
            tracking_layout_store=layouts,
        )
        self.api = api if api is not None else self.register
        self.dependencies = build_issue_dependencies(
            issue_api=self.api,
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
        self.tools = {
            tool.tool_name: tool
            for tool in build_issue_tools(
                dependencies=self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(self.connection),
                transaction_manager=self.transaction_manager,
            )
        }

    def answer(
        self,
        name: str,
        payload: dict,
        *,
        key: str = "key-1",
        ctx: AIActionRuntimeContext | None = None,
        proposal_revision: str | None = None,
    ) -> dict:
        return drive(
            self.tools[name],
            payload,
            ctx or context(),
            key=key,
            proposal_revision=proposal_revision,
        )

    def create(self, *, key: str = "key-1", **fields) -> dict:
        return self.answer("issue.create", dict(BASE, **fields), key=key)

    def live(self, issue_id: str = "ISS-1", **kwargs) -> dict:
        kwargs.pop("issue_id", None)
        return self.answer("issue.read", {"issue_id": issue_id}, **kwargs)

    def scope(self) -> BackendScope:
        return BackendScope(TENANT, PROJECT, int(REVISION))

    def auth(self, *, roles: frozenset[str] = frozenset({"planner"})) -> AuthorizationContext:
        return AuthorizationContext(TENANT, PROJECT, "planner-1", roles)

    def row(self, issue_id: str = "ISS-1") -> dict | None:
        """Straight from the register, with no tool in the way."""

        return self.register.get(self.scope(), issue_id, auth_context=self.auth())

    def events(self, issue_id: str = "ISS-1") -> list[str]:
        return [
            str(item["event"]["event_type"])
            for item in self.register.history(self.scope(), issue_id, auth_context=self.auth())
        ]


# -- registry and discovery -----------------------------------------------


def test_the_family_is_seven_named_tools_and_no_more() -> None:
    harness = Harness()
    assert tuple(harness.tools) == ISSUE_TOOL_NAMES
    assert len(ISSUE_TOOL_NAMES) == 7
    for tool in harness.tools.values():
        assert isinstance(tool, AIActionToolDefinition)
        tool.validate()
        assert tool.resource_domain == "issues", tool.tool_name
        assert tool.input_schema["type"] == "object"
        assert tool.input_schema["additionalProperties"] is False, tool.tool_name
        assert callable(tool.validate_scope), f"{tool.tool_name} has no scope validator"
        assert 20 < len(tool.description) <= 500, tool.tool_name


def test_reads_are_unapproved_and_writes_wait_for_a_human() -> None:
    harness = Harness()
    reads = {"issue.list", "issue.read", "issue.history"}
    for name, tool in harness.tools.items():
        if name in reads:
            assert tool.action == "read", name
            assert tool.requires_human_approval is False, name
        else:
            assert tool.action in {"create", "update", "delete"}, name
            assert tool.requires_human_approval is True, name
    assert harness.tools["issue.delete"].action == "delete"
    # ``update`` and ``comment`` both move the row's revision, so both are writes, not reads.
    assert harness.tools["issue.comment"].action == "update"


def test_registration_derives_the_side_effect_and_approval_from_the_action() -> None:
    harness = Harness()
    reads = {"issue.list", "issue.read", "issue.history"}
    for name, tool in harness.tools.items():
        contract = register_tools_as_capabilities(CapabilityRegistry(), (tool,))[0]
        # The capability id is the tool name verbatim (qoder_capability_registration.py:309 area), so
        # a client that discovered ``issue.create`` on tools/list can call exactly that id.
        assert contract.capability_id == name, name
        if name == "issue.delete":
            assert contract.side_effect == "destructive", name
        elif name in reads:
            assert contract.side_effect == "none", name
        else:
            assert contract.side_effect == "write", name
        assert contract.approval_mode == ("none" if name in reads else "human"), name
        assert contract.permission == canonical_permission_for(name), name
        if name in reads:
            assert contract.revision_required is False, name
        else:
            assert contract.revision_required is True, name
        assert "qoder" in contract.supported_hosts, name


def test_the_permission_map_covers_every_id_with_the_planes_own_grant() -> None:
    for name in ISSUE_TOOL_NAMES:
        assert name in CANONICAL_CAPABILITY_PERMISSIONS, name
        expected = (
            "project.read"
            if name in {"issue.list", "issue.read", "issue.history"}
            else "project.write"
        )
        assert canonical_permission_for(name) == expected, name


def test_the_registry_only_adds_the_family_when_the_dependencies_are_handed_over() -> None:
    """The family is opt-in per composition, and it adds exactly seven ids and nothing else.

    The baseline is the decision pair rather than an empty call because the registry refuses to
    compose with no dependency at all (``AI_ACTION_TOOL_REGISTRY_EMPTY``), and a family counted against
    nothing would not prove the delta.
    """

    connection = sqlite3.connect(":memory:")
    baseline_kwargs = {
        "idempotency_store": SQLiteAIActionExecutionIdempotencyStore(connection),
        "transaction_manager": SQLiteTransactionManager(connection),
        "project_access": object(),
        "decisions": build_decision_dependencies(
            enterprise_store=EnterpriseWorkbenchStore(connection),
            authorization_policy=default_project_policy(),
            project_access=object(),
        ),
    }
    without = [tool.tool_name for tool in build_ai_action_tools(**baseline_kwargs)]
    assert not [name for name in without if name.startswith("issue.")], sorted(without)

    harness = Harness()
    with_family = [
        tool.tool_name for tool in build_ai_action_tools(**baseline_kwargs, issues=harness.dependencies)
    ]
    assert sorted(name for name in with_family if name.startswith("issue.")) == sorted(ISSUE_TOOL_NAMES)
    assert len(with_family) == len(without) + len(ISSUE_TOOL_NAMES)
    assert len(with_family) == len(set(with_family)), "the family was composed twice into one catalog"


def test_an_incomplete_family_refuses_rather_than_shipping_a_partial_surface() -> None:
    """A silent rename inside the family is a discovery bug on the wire, so the builder refuses it."""

    import dataclasses

    import construction_pm.ai_action_issue_tools as module

    harness = Harness()
    original = module.build_issue_read_tool
    try:
        def renamed(**kwargs):
            return dataclasses.replace(original(**kwargs), tool_name="issue.fetch")

        module.build_issue_read_tool = renamed  # type: ignore[assignment]
        with pytest.raises(AIActionRuntimeError) as refusal:
            build_issue_tools(
                dependencies=harness.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(harness.connection),
                transaction_manager=harness.transaction_manager,
            )
        assert str(refusal.value).startswith("AI_ACTION_ISSUE_TOOL_FAMILY_INCOMPLETE")
    finally:
        module.build_issue_read_tool = original  # type: ignore[assignment]
    assert tuple(
        tool.tool_name
        for tool in build_issue_tools(
            dependencies=harness.dependencies,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(harness.connection),
            transaction_manager=harness.transaction_manager,
        )
    ) == ISSUE_TOOL_NAMES


# -- reads -----------------------------------------------------------------


def test_issue_list_answers_the_rows_the_register_stores() -> None:
    harness = Harness()
    harness.create()
    harness.create(issue_id="ISS-2", title="Rebar delivery slip", issue_type="resource", key="k-two")
    answer = harness.answer("issue.list", {})
    assert answer["kind"] == "issue_list"
    assert answer["contract_version"] == P6_ISSUE_API_VERSION
    assert answer["write_contract"] == ISSUE_WRITE_CONTRACT_VERSION
    assert answer["scope"] == {"tenant_id": TENANT, "project_id": PROJECT}
    assert answer["project_revision_id"] == REVISION
    assert [row["issue_id"] for row in answer["issues"]] == ["ISS-1", "ISS-2"]
    assert answer["returned"] == answer["total"] == 2
    assert answer["truncated"] is False
    assert answer["allowed_values"]["status"] == sorted(ISSUE_STATUS_TRANSITIONS)
    assert answer["provenance"]["service"] == "p6-issue-api"
    assert answer["provenance"]["actor_id"] == "planner-1"
    # The register's DTO frame is unwrapped once, so the row itself carries its revision.
    assert answer["issues"][0]["record_revision"] == 1


def test_issue_list_filters_with_the_registers_own_filters_only() -> None:
    harness = Harness()
    harness.create()
    harness.create(issue_id="ISS-2", title="Pump failure", issue_type="resource", priority="high", key="k-two")
    harness.create(issue_id="ISS-3", title="Formwork defect", issue_type="quality", status="open", key="k-three")
    by_status = harness.answer("issue.list", {"status": "open"}, key="k-open")
    assert {row["issue_id"] for row in by_status["issues"]} >= {"ISS-1", "ISS-3"}
    assert by_status["filters"]["status"] == "open"
    by_priority = harness.answer("issue.list", {"priority": "high"}, key="k-high")
    assert [row["issue_id"] for row in by_priority["issues"]] == ["ISS-2"]
    by_search = harness.answer("issue.list", {"search": "Formwork"}, key="k-search")
    assert [row["issue_id"] for row in by_search["issues"]] == ["ISS-3"]
    by_type = harness.answer("issue.list", {"issue_type": "scope"}, key="k-type")
    assert [row["issue_id"] for row in by_type["issues"]] == ["ISS-1"]


def test_issue_list_pages_and_says_when_rows_remain() -> None:
    harness = Harness()
    for index in range(5):
        harness.create(issue_id=f"BULK-{index}", title=f"row {index}", key=f"make-{index}")
    first = harness.answer("issue.list", {"limit": 2, "offset": 0}, key="p1")
    second = harness.answer("issue.list", {"limit": 2, "offset": 2}, key="p2")
    tail = harness.answer("issue.list", {"limit": 2, "offset": 4}, key="p3")
    assert [row["issue_id"] for row in first["issues"]] == ["BULK-0", "BULK-1"]
    assert [row["issue_id"] for row in second["issues"]] == ["BULK-2", "BULK-3"]
    assert [row["issue_id"] for row in tail["issues"]] == ["BULK-4"]
    assert first["page"] == {"limit": 2, "offset": 0}
    assert first["total"] == 5
    assert (first["truncated"], second["truncated"], tail["truncated"]) == (True, True, False)
    default = harness.answer("issue.list", {}, key="p0")
    assert default["page"]["limit"] == ISSUE_LIST_DEFAULT_LIMIT
    assert default["issues"] == [row for row in default["issues"]]


def test_issue_read_returns_the_revision_and_the_legal_moves() -> None:
    harness = Harness()
    harness.create()
    answer = harness.live()
    assert answer["kind"] == "issue_read"
    assert answer["record_revision"] == 1
    assert answer["issue"]["title"] == BASE["title"]
    assert answer["issue"]["document_refs"] == []
    assert answer["next_statuses"] == sorted(ISSUE_STATUS_TRANSITIONS["open"])
    assert "closed" in answer["next_statuses"]


def test_issue_read_refuses_a_missing_row_with_the_registers_word() -> None:
    harness = Harness()
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.live(issue_id="GONE")
    assert str(refusal.value) == "ISSUE_NOT_FOUND"


def test_issue_history_reads_the_journal_the_register_appended() -> None:
    harness = Harness()
    harness.create()
    harness.answer(
        "issue.update",
        dict(BASE, status="in_progress", expected_revision=1),
        key="k-move",
    )
    harness.answer(
        "issue.comment",
        {"issue_id": "ISS-1", "comment": "Survey booked.", "expected_revision": 2},
        key="k-note",
    )
    answer = harness.answer("issue.history", {"issue_id": "ISS-1"}, key="k-hist")
    assert answer["kind"] == "issue_history"
    assert answer["returned"] == 3
    assert answer["issue_id"] == "ISS-1"
    # The journal the register holds, in the order it appended it -- the tool copied, it did not keep.
    assert [str(entry["event"]["event_type"]) for entry in answer["events"]] == harness.events()
    assert answer["event_types"] == sorted({verb for verb in harness.events()})
    assert answer["events"][-1]["event"]["actor_id"] == "planner-1"
    assert answer["events"][-1]["event"]["detail"]["comment"] == "Survey booked."


def test_issue_history_refuses_a_row_that_does_not_exist() -> None:
    harness = Harness()
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer("issue.history", {"issue_id": "GONE"}, key="k-h")
    assert str(refusal.value) == "ISSUE_NOT_FOUND"


# -- writes ---------------------------------------------------------------


def test_create_writes_through_the_register_and_reads_the_row_back() -> None:
    harness = Harness()
    answer = harness.create()
    assert answer["kind"] == "issue_create"
    assert answer["status"] == "created"
    assert answer["writes_performed"] == 1
    assert answer["issue"]["record_revision"] == 1
    assert answer["record_revision"] == 1
    assert answer["read_back"]["verified"] is True
    assert answer["read_back"]["issue"]["issue_id"] == "ISS-1"
    # The same call to the register, with no tool in between, reports the same row.
    stored = harness.row()["issue"]
    assert stored["title"] == BASE["title"]
    assert stored["status"] == "open"  # the route's default, not a value this family invented
    assert harness.events() == ["created"]
    assert answer["provenance"]["idempotency_key"] == "key-1"


def test_create_leaves_the_columns_the_payload_did_not_send_absent() -> None:
    harness = Harness()
    answer = harness.create(document_refs=["DOC-7", "DOC-8"])
    row = answer["read_back"]["issue"]
    assert row["document_refs"] == ["DOC-7", "DOC-8"]
    assert row["due_date"] is None
    assert row["resource_id"] is None
    assert row["resolution_note"] is None


def test_update_moves_the_revision_and_reports_what_it_changed() -> None:
    harness = Harness()
    harness.create()
    answer = harness.answer(
        "issue.update",
        dict(BASE, status="in_progress", priority="high", expected_revision=1),
        key="k-upd",
    )
    assert answer["status"] == "updated"
    assert answer["revision_before"] == 1
    assert answer["record_revision"] == 2
    assert answer["issue"]["priority"] == "high"
    assert answer["status_changed"] is True
    assert answer["read_back"]["verified"] is True
    assert harness.row()["issue"]["status"] == "in_progress"
    assert "status_changed" in harness.events() or "updated" in harness.events()


def test_update_is_a_replace_and_says_so_in_what_it_persists() -> None:
    harness = Harness()
    harness.create(description="Storm line clashes with the foundation grid.")
    answer = harness.answer(
        "issue.update",
        {
            "issue_id": "ISS-1",
            "expected_revision": 1,
            "title": "Utility clash at zone B",
            "issue_type": "scope",
            "status": "open",
            "priority": "normal",
            "owner": "u-owner",
            "date_identified": "2026-11-05",
        },
        key="k-replace",
    )
    # A field the payload omitted is blank in the row, because the register writes what it is
    # handed. The tool's description states this; the row proves the description is true.
    assert answer["issue"]["description"] == ""
    assert harness.row()["issue"]["description"] == ""


def test_comment_appends_one_event_without_editing_the_row() -> None:
    harness = Harness()
    harness.create(title="Original", description="Kept")
    answer = harness.answer(
        "issue.comment",
        {"issue_id": "ISS-1", "comment": "Rebar inspected at 09:40.", "expected_revision": 1},
        key="k-cmt",
    )
    assert answer["status"] == "commented"
    assert answer["record_revision"] == 2
    assert answer["comment_events"] == 1
    assert answer["read_back"]["verified"] is True
    assert answer["read_back"]["last_comment"]["event"]["detail"]["comment"] == "Rebar inspected at 09:40."
    stored = harness.row()["issue"]
    assert stored["title"] == "Original"
    assert stored["description"] == "Kept"
    assert stored["status"] == "open"


def test_delete_removes_the_row_and_proves_it_is_no_longer_readable() -> None:
    harness = Harness()
    harness.create()
    answer = harness.answer(
        "issue.delete",
        {"issue_id": "ISS-1", "expected_revision": 1, "reason": "duplicate of ISS-4"},
        key="k-del",
    )
    assert answer["status"] == "deleted"
    assert answer["deleted"]["deleted"] is True
    assert answer["deleted"]["kind"] == "p6_issue_delete"
    assert answer["read_back"]["verified"] is True
    assert answer["read_back"]["still_readable"] is False
    assert harness.row() is None
    assert harness.answer("issue.list", {}, key="k-after")["total"] == 0
    assert answer["provenance"]["reason"] == "duplicate of ISS-4"


def test_two_writes_on_one_key_cannot_both_open_the_row() -> None:
    """The durable record, not the model's goodwill, is what stops a repeated approved write."""

    harness = Harness()
    payload = dict(BASE)
    harness.answer("issue.create", payload, key="shared")
    # A second proposal that reuses the key for a different payload is refused outright: the key
    # belongs to one request, and silently running the second would double-book the register.
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer("issue.create", dict(BASE, issue_id="ISS-OTHER"), key="shared")
    assert "IDEMPOTENCY" in str(refusal.value)
    assert [row["issue_id"] for row in harness.answer("issue.list", {}, key="l")["issues"]] == ["ISS-1"]


# -- the negative set -----------------------------------------------------


def test_a_viewer_may_read_but_cannot_write_or_delete() -> None:
    harness = Harness()
    viewer = context(roles=frozenset({"viewer"}), subject_id="viewer-1")
    harness.create()
    assert harness.live(ctx=viewer)["record_revision"] == 1
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer("issue.create", dict(BASE, issue_id="ISS-V"), ctx=viewer, key="v1")
    assert str(refusal.value) == "AI_ACTION_ISSUE_WRITE_NOT_AUTHORIZED"
    with pytest.raises(AIActionRuntimeError) as deletion:
        harness.answer("issue.delete", {"issue_id": "ISS-1", "expected_revision": 1}, ctx=viewer, key="v2")
    assert str(deletion.value) == "AI_ACTION_ISSUE_WRITE_NOT_AUTHORIZED"
    assert harness.row()["issue"]["issue_id"] == "ISS-1"


def test_a_read_by_a_role_without_the_read_grant_is_refused() -> None:
    class NoReadPolicy:
        def is_allowed(self, auth, permission) -> bool:
            return False

    connection = sqlite3.connect(":memory:")
    tm = SQLiteTransactionManager(connection)
    register = P6IssueAPI(SQLiteP6IssueRepository(connection), default_project_policy(), tm)
    tools = {
        tool.tool_name: tool
        for tool in build_issue_tools(
            dependencies=IssueToolDependencies(
                issue_api=register, authorization_policy=NoReadPolicy(), clock=lambda: NOW
            ),
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
            transaction_manager=tm,
        )
    }
    tool = tools["issue.list"]
    ctx = context()
    with pytest.raises(AIActionRuntimeError) as refusal:
        tool.validate_scope(tool.validate_payload({}), ctx)
    assert str(refusal.value) == "AI_ACTION_ISSUE_NOT_AUTHORIZED"


def test_a_foreign_scope_cannot_be_named_by_the_payload_or_the_context() -> None:
    harness = Harness()
    harness.create()
    other_tenant = context(tenant_id="t2")
    other_project = context(project_id="p2")
    # The context is the only source of scope, so a caller that moves to another tenant sees an
    # empty register and cannot reach this row at all.
    assert harness.answer("issue.list", {}, ctx=other_tenant, key="x1")["issues"] == []
    assert harness.answer("issue.list", {}, ctx=other_project, key="x2")["issues"] == []
    with pytest.raises(AIActionRuntimeError) as read:
        harness.live(ctx=other_project, key="x3")
    assert str(read.value) == "ISSUE_NOT_FOUND"
    with pytest.raises(AIActionRuntimeError) as write:
        harness.answer(
            "issue.update",
            dict(BASE, status="open", expected_revision=1),
            ctx=other_tenant,
            key="x4",
        )
    assert str(write.value) == "ISSUE_NOT_FOUND"
    assert harness.row()["issue"]["title"] == BASE["title"]


def test_a_payload_cannot_reach_fields_the_register_owns() -> None:
    harness = Harness()
    for field, value in (("record_revision", 99), ("tenant_id", "t9"), ("created_at", "1999-01-01")):
        with pytest.raises(AIActionRuntimeError) as refusal:
            harness.tools["issue.create"].validate_payload(
                dict(BASE, issue_id="ISS-X", **{field: value})
            )
        assert str(refusal.value) == f"AI_ACTION_ISSUE_FIELD_NOT_AUTHORITY:{field}"
    with pytest.raises(AIActionRuntimeError) as listing:
        harness.tools["issue.list"].validate_payload({"colour": "red"})
    assert str(listing.value) == "AI_ACTION_ISSUE_FIELD_UNKNOWN:colour"


@pytest.mark.parametrize("field", ["title", "issue_type", "owner", "date_identified"])
def test_a_blank_mandatory_column_is_refused_before_a_proposal_exists(field: str) -> None:
    harness = Harness()
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.tools["issue.create"].validate_payload(dict(BASE, **{field: "   "}))
    assert str(refusal.value) == f"AI_ACTION_ISSUE_FIELD_INVALID:{field}"


def test_a_missing_expected_revision_is_refused_on_every_revision_pinned_write() -> None:
    harness = Harness()
    harness.create()
    live = harness.live()["record_revision"]
    cases = {
        "issue.update": dict(BASE, status="open", expected_revision=live),
        "issue.comment": {"issue_id": "ISS-1", "comment": "x", "expected_revision": live},
        "issue.delete": {"issue_id": "ISS-1", "expected_revision": live},
    }
    for name, payload in cases.items():
        stripped = {key: value for key, value in payload.items() if key != "expected_revision"}
        with pytest.raises(AIActionRuntimeError) as refusal:
            harness.tools[name].validate_payload(stripped)
        assert "expected_revision" in harness.tools[name].input_schema["required"], name
        assert str(refusal.value) == "EXPECTED_REVISION_REQUIRED"


def test_a_stale_revision_invalidates_the_approval_before_it_is_spent() -> None:
    harness = Harness()
    harness.create()
    harness.answer(
        "issue.comment",
        {"issue_id": "ISS-1", "comment": "window edit", "expected_revision": 1},
        key="k-bump",
    )
    assert harness.live()["record_revision"] == 2
    for name, payload in (
        ("issue.update", dict(BASE, status="open", expected_revision=1)),
        ("issue.comment", {"issue_id": "ISS-1", "comment": "late", "expected_revision": 1}),
        ("issue.delete", {"issue_id": "ISS-1", "expected_revision": 1}),
    ):
        with pytest.raises(AIActionRuntimeError) as refusal:
            harness.answer(name, payload, key=f"stale-{name}")
        assert str(refusal.value) == "ISSUE_REVISION_CONFLICT", name
        # The refusal came from the scope validator, so no proposal and no approval were created.
        assert harness.live()["record_revision"] == 2


def test_an_illegal_status_move_is_refused_by_the_registers_table() -> None:
    harness = Harness()
    harness.create()
    harness.answer(
        "issue.update",
        dict(BASE, status="resolved", resolution_note="grouted", expected_revision=1),
        key="k-res",
    )
    live = harness.live()["record_revision"]
    assert harness.live()["next_statuses"] == sorted(ISSUE_STATUS_TRANSITIONS["resolved"])
    harness.answer(
        "issue.update",
        dict(BASE, status="closed", resolution_note="signed off", expected_revision=live),
        key="k-close",
    )
    closed = harness.live()
    assert closed["next_statuses"] == []
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer(
            "issue.update",
            dict(BASE, status="open", expected_revision=closed["record_revision"]),
            key="k-reopen",
        )
    assert str(refusal.value) == "ISSUE_STATUS_TRANSITION_INVALID"


def test_a_write_the_register_refuses_is_reported_in_its_own_words() -> None:
    harness = Harness(resources=ResourceDictionary({"R-1": True, "R-2": False}))
    with pytest.raises(AIActionRuntimeError) as ghost:
        harness.create(resource_id="ghost-resource", key="g1")
    assert str(ghost.value) == "ISSUE_RESOURCE_NOT_FOUND"
    with pytest.raises(AIActionRuntimeError) as inactive:
        harness.create(resource_id="R-2", key="g2")
    assert str(inactive.value) == "ISSUE_RESOURCE_INACTIVE"
    with pytest.raises(AIActionRuntimeError) as layout:
        Harness(layouts=LayoutRegister(())).create(tracking_layout_id="L-9", key="g3")
    assert str(layout.value) == "TRACKING_LAYOUT_NOT_FOUND"
    assert harness.answer("issue.list", {}, key="g4")["issues"] == []


def test_a_closed_status_without_a_note_is_refused_by_the_register_not_reimplemented() -> None:
    harness = Harness()
    harness.create()
    live = harness.live()["record_revision"]
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer(
            "issue.update",
            dict(BASE, status="closed", expected_revision=live),
            key="k-noteless",
        )
    assert str(refusal.value) == "ISSUE_RESOLUTION_NOTE_REQUIRED"


def test_an_existing_id_is_refused_before_the_approval_rather_than_after_it() -> None:
    harness = Harness()
    harness.create()
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer("issue.create", dict(BASE, issue_id="ISS-1"), key="k-dup-scope")
    assert str(refusal.value) == "ISSUE_ALREADY_EXISTS"


def test_a_proposal_that_drifted_from_the_live_context_does_not_execute() -> None:
    harness = Harness()
    harness.create()
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer(
            "issue.delete",
            {"issue_id": "ISS-1", "expected_revision": 1},
            key="k-drift",
            proposal_revision="9",
        )
    assert str(refusal.value) == "AI_ACTION_ISSUE_SCOPE_MISMATCH"
    assert harness.row()["issue"]["issue_id"] == "ISS-1"


def test_a_context_without_a_numeric_project_revision_is_refused() -> None:
    harness = Harness()
    with pytest.raises(AIActionRuntimeError) as refusal:
        harness.answer("issue.list", {"limit": 5}, ctx=context(revision="draft"), key="k-draft")
    assert str(refusal.value) == "AI_ACTION_ISSUE_PROJECT_REVISION_INVALID"


def test_a_catalog_built_before_the_register_was_adopted_refuses_loudly() -> None:
    holder = IssueApiHolder()
    harness = Harness(api=holder)
    for name in ISSUE_TOOL_NAMES:
        tool = harness.tools[name]
        ctx = context()
        if name == "issue.list":
            payload = {}
        elif name == "issue.create":
            payload = dict(BASE)
        elif name == "issue.update":
            payload = dict(BASE, status="open", expected_revision=1)
        elif name == "issue.comment":
            payload = {"issue_id": "ISS-1", "comment": "x", "expected_revision": 1}
        elif name == "issue.delete":
            payload = {"issue_id": "ISS-1", "expected_revision": 1}
        else:  # issue.read, issue.history -- the row id is the whole request
            payload = {"issue_id": "ISS-1"}
        validated = tool.validate_payload(payload)
        with pytest.raises(AIActionRuntimeError) as refusal:
            tool.validate_scope(validated, ctx)
        assert str(refusal.value) == "ISSUE_REGISTER_NOT_MOUNTED", name
        # And the envelope of a refusal never names a register that is not there.
        assert holder.api is None


def test_the_holder_refuses_a_second_authority() -> None:
    holder = IssueApiHolder()
    first = Harness().register
    second = Harness().register
    holder.adopt(first)
    holder.adopt(first)
    assert holder.require() is first
    with pytest.raises(AIActionRuntimeError) as refusal:
        holder.adopt(second)
    assert str(refusal.value) == "AI_ACTION_ISSUE_SECOND_AUTHORITY"
    assert holder.require() is first


def test_limits_and_sizes_are_enforced_at_the_boundary() -> None:
    harness = Harness()
    with pytest.raises(AIActionRuntimeError) as limit:
        harness.tools["issue.list"].validate_payload({"limit": ISSUE_LIST_MAX_LIMIT + 1})
    assert str(limit.value) == "AI_ACTION_ISSUE_LIMIT_INVALID"
    with pytest.raises(AIActionRuntimeError) as offset:
        harness.tools["issue.list"].validate_payload({"offset": -1})
    assert str(offset.value) == "AI_ACTION_ISSUE_OFFSET_INVALID"
    with pytest.raises(AIActionRuntimeError) as title:
        harness.tools["issue.create"].validate_payload(dict(BASE, title="x" * 400))
    assert str(title.value).startswith("AI_ACTION_ISSUE_FIELD_INVALID:title")
    with pytest.raises(AIActionRuntimeError) as comment:
        harness.tools["issue.comment"].validate_payload(
            {"issue_id": "ISS-1", "comment": "x" * (ISSUE_COMMENT_MAX + 1), "expected_revision": 1}
        )
    assert str(comment.value).startswith("AI_ACTION_ISSUE_FIELD_INVALID:comment")
    with pytest.raises(AIActionRuntimeError) as blank:
        harness.tools["issue.comment"].validate_payload(
            {"issue_id": "ISS-1", "comment": "   ", "expected_revision": 1}
        )
    assert str(blank.value) == "ISSUE_COMMENT_REQUIRED"


def test_no_answer_carries_a_credential_or_an_internal_object() -> None:
    harness = Harness()
    created = harness.create()
    read = harness.live()
    history = harness.answer("issue.history", {"issue_id": "ISS-1"}, key="h")
    for answer in (created, read, history):
        text = json.dumps(answer, sort_keys=True)
        for marker in ("password", "token", "secret", "Authorization", "<P6Issue", "object at 0x"):
            assert marker not in text, marker
        assert answer["provenance"]["register"] in {"P6IssueAPI", "IssueApiHolder"}


# -- the two surfaces -----------------------------------------------------


def test_the_preview_assistant_writes_the_register_its_issues_window_reads(tmp_path) -> None:
    """The Native Assistant's own surface, booted, driven, and read back underneath itself.

    This is the holder's whole claim: ``preview/runtime.py`` adopts the one :class:`P6IssueAPI` it
    built for its ``/issues`` routes, so an issue the assistant creates is the issue the window shows.
    The read-back therefore runs through a second :class:`P6IssueAPI` object over the runtime's *own*
    connection -- a reader, not a second authority. Handing the tools a different register is what
    :func:`test_the_holder_refuses_a_second_authority` refuses.
    """

    previous = os.environ.get("CUBI_AI_ACTIONS_ENABLED")
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    try:
        from construction_pm.preview.runtime import open_preview_runtime

        runtime = open_preview_runtime(tmp_path / "assistant-issues.sqlite3", reset=True)
    finally:
        if previous is None:
            os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        else:
            os.environ["CUBI_AI_ACTIONS_ENABLED"] = previous
    try:
        composed = [tool.tool_name for tool in runtime.ai_action_tools]
        for name in ISSUE_TOOL_NAMES:
            assert composed.count(name) == 1, name
        assert len(composed) == len(set(composed)), "duplicate tool id on the assistant surface"
        assert list(runtime.ai_tool_names) == composed, "health and composition disagree"
        by_name = {tool.tool_name: tool for tool in runtime.ai_action_tools}
        for name in ISSUE_TOOL_NAMES:
            assert by_name[name].requires_human_approval is (name not in {"issue.list", "issue.read", "issue.history"})

        project = runtime.store.project_rows()[0]
        ctx = context(
            tenant_id=str(project["tenant_id"]),
            project_id=str(project["project_id"]),
            revision=str(project["revision"]),
        )
        listed = drive(by_name["issue.list"], {}, ctx, key="preview-list")
        assert listed["scope"]["tenant_id"] == ctx.tenant_id, listed["scope"]

        created = drive(
            by_name["issue.create"],
            dict(BASE, issue_id="ISS-ASSISTANT", title="Formwork reuse beyond plan"),
            ctx,
            key="preview-create",
        )
        assert created["read_back"]["verified"] is True, created
        window = P6IssueAPI(
            SQLiteP6IssueRepository(runtime.connection),
            default_project_policy(),
            SQLiteTransactionManager(runtime.connection),
        )
        row = window.get(
            BackendScope(ctx.tenant_id, ctx.project_id, int(ctx.project_revision_id)),
            "ISS-ASSISTANT",
            auth_context=AuthorizationContext(
                ctx.tenant_id, ctx.project_id, ctx.subject_id, ctx.roles
            ),
        )["issue"]
        assert row["title"] == "Formwork reuse beyond plan", row
        assert row["record_revision"] == created["record_revision"], (row, created)
    finally:
        runtime.close()


def test_the_connector_qoder_launches_discovers_the_issue_family(tmp_path, monkeypatch) -> None:
    """The stdio entry point, not a test-built server.

    A capability the connector cannot list is one the engineer never sees from Qoder, so discovery
    runs on the composition ``python -m construction_pm.mcp_server_cli`` actually starts.
    """

    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(connector, config=None, **kwargs) -> None:
        bundle = connector() if callable(connector) else {"gateway": connector}
        captured["gateway"] = bundle["gateway"]

    monkeypatch.setenv("CUBI_MCP_DB", str(tmp_path / "cubi-mcp.db"))
    monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    mcp_server_cli.main()
    contracts = {
        contract.capability_id: contract for contract in captured["gateway"].registry.snapshot()
    }
    assert set(ISSUE_TOOL_NAMES) <= set(contracts), sorted(contracts)
    for name in ISSUE_TOOL_NAMES:
        assert canonical_permission_for(name) == contracts[name].permission, name
        # ``_SIDE_EFFECT_MAP`` in qoder_capability_registration.py:32-40 turns the tool's own verb into
        # the host's side-effect class: read -> none, create/update -> write, delete -> destructive.
        assert contracts[name].side_effect == {
            "issue.list": "none",
            "issue.read": "none",
            "issue.history": "none",
            "issue.create": "write",
            "issue.update": "write",
            "issue.comment": "write",
            "issue.delete": "destructive",
        }[name], name
        if name in {"issue.create", "issue.update", "issue.comment", "issue.delete"}:
            assert contracts[name].approval_mode == "human", name
        else:
            assert contracts[name].approval_mode == "none", name
