"""§10/§11 - a hosted write cannot reach its handler until a human has approved that exact call.

Every leg drives the seam a Qoder ``tools/call`` actually travels:
``UniversalCapabilityGateway.invoke`` -> the executor ``register_tools_as_capabilities`` composed ->
``HostedWriteApprovalGate`` -> ``AIActionRuntime.propose``/``execute`` -> the handler. The handler
counts its own invocations, so "no mutation happened" is a measurement and not a reading of the
source. ``sqlite3`` is real, the proposal register is the durable one, and the gateway validates
every answer against the contract's ``output_schema``, so an envelope the contract does not promise
fails the leg instead of shipping.

The approval is always granted by calling ``AIActionRuntime.decide`` as a *different* subject - that
is the human-facing surface (``POST
/api/projects/<id>/ai/actions/proposals/<proposal_id>/decision``,
``http/project_lifecycle_routes.py:11502``), and the connector composes no path to it. Nothing in
this module can approve a proposal; the strongest thing a caller can do is name one.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.ai_action_boundary import ReferenceAIToolPermissionAdapter
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionToolDefinition,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_gateway import CapabilityRegistry, GatewayPrincipal, UniversalCapabilityGateway
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.gateway_audit_sqlite import SQLiteGatewayAuditSink
from construction_pm.qoder_capability_registration import register_tools_as_capabilities
from construction_pm.qoder_hosted_approval import (
    APPROVAL_META_KEY,
    PENDING_KIND,
    PENDING_SCHEMA,
    GatewayAuthorizerAIActionAdapter,
    HostedWriteApprovalGate,
    intent_digest,
)

WRITE_ID = "activity.create"
READ_ID = "activity.read"
CALLER = "qoder-subject"
APPROVER = "engineer-owner"
REVISION = "7"


class _Handler:
    """The authoritative use case, counting how many times the gate let it run."""

    def __init__(self, answer=None) -> None:
        self.calls: list[dict] = []
        self.answer = answer if answer is not None else {"kind": "activity_created", "activity_id": "A-1"}

    def __call__(self, payload, proposal, idempotency_key, context) -> dict:
        self.calls.append(dict(payload))
        return dict(self.answer)


class _Authorizer:
    """Stand-in for ``EngineeringGatewayAuthorizer`` with one revocable grant."""

    def __init__(self, *, allow: bool = True) -> None:
        self.allow = allow
        self.questions: list[tuple[str, str]] = []

    def allowed(self, principal: GatewayPrincipal, contract) -> bool:
        self.questions.append((principal.subject_id, contract.capability_id))
        return self.allow


def _write_tool(handler: _Handler, *, scoped=True) -> AIActionToolDefinition:
    seen: list[str] = []

    def _scope(payload, context) -> None:
        if scoped:
            seen.append(context.project_id)

    return AIActionToolDefinition(
        tool_name=WRITE_ID,
        action="create",
        resource_domain="activities",
        requires_human_approval=True,
        description="Create one activity in the project's own activity register.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
        },
        # The write's contract carries both outcomes: what the handler measures and the pending
        # envelope the gate answers with while it waits. The gateway enforces this on every call.
        output_schema={
            "type": "object",
            "additionalProperties": True,
            "properties": {
                **{key: dict(node) for key, node in PENDING_SCHEMA.items()},
                "activity_id": {"type": "string"},
            },
        },
        validate_payload=lambda payload: {"title": str(payload["title"])},
        validate_scope=_scope,
        execute=handler,
    )


def _read_tool(handler: _Handler) -> AIActionToolDefinition:
    return AIActionToolDefinition(
        tool_name=READ_ID,
        action="read",
        resource_domain="activities",
        requires_human_approval=False,
        description="Read the project's activities.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {},
            "required": [],
        },
        output_schema={"type": "object", "additionalProperties": True, "properties": {"kind": {"type": "string"}}},
        validate_payload=lambda payload: {},
        execute=handler,
    )


def _principal(subject: str = CALLER, *, project: str = "project-1", revision: str = REVISION):
    return GatewayPrincipal(
        subject_id=subject,
        tenant_id="tenant-1",
        roles=("planner",),
        project_id=project,
        revision_id=revision,
        account_type="pro_user",
    )


def _context(subject: str = CALLER, *, project: str = "project-1", revision: str = REVISION):
    return AIActionRuntimeContext(
        subject_id=subject,
        tenant_id="tenant-1",
        project_id=project,
        project_revision_id=revision,
        roles=frozenset({"planner"}),
        account_type="pro_user",
    )


@dataclass
class _Surface:
    gateway: UniversalCapabilityGateway
    registry: CapabilityRegistry
    runtime: AIActionRuntime
    connection: sqlite3.Connection
    write: _Handler
    read: _Handler
    authorizer: _Authorizer
    gate: HostedWriteApprovalGate
    calls: list = field(default_factory=list)

    def invoke(self, payload, *, principal=None, approval=None, capability_id=WRITE_ID, handler=None):
        """One ``tools/call``: the connector's own ``_meta`` binding around the real gateway invoke."""

        from construction_pm.qoder_hosted_approval import hosted_approval_reference

        # A fresh transport key per call, which is exactly what ``mcp_server.py`` does
        # (``idempotency_key = f"mcp-{uuid4().hex}"``), so a leg that repeats a call exercises the
        # executor rather than the gateway journal's replay branch.
        self.calls.append((capability_id, payload))
        with hosted_approval_reference(approval):
            return self.gateway.invoke(
                principal or _principal(),
                host="qoder",
                capability_id=capability_id,
                version="1.0",
                payload=payload,
                idempotency_key=f"mcp-{len(self.calls)}",
            )

    def approve(self, proposal_id: str, *, subject: str = APPROVER, revision: str = REVISION, project="project-1"):
        """The human surface: ``decide`` as a distinct authenticated subject, then nothing else."""

        return self.runtime.decide(
            _context(subject, project=project, revision=revision), proposal_id, approved=True
        )

    def rows(self) -> list[tuple]:
        return self.connection.execute(
            "SELECT proposal_id, status, decided_by, idempotency_key, project_id "
            "FROM ai_action_proposals ORDER BY rowid"
        ).fetchall()


def _surface(
    tmp_path,
    *,
    ttl=900,
    allow_self_approval=False,
    tools=None,
    authorizer=None,
    runtime_authorizer=None,
):
    """The connector composition of :func:`build_mcp_adapter`, copied line for line.

    ``allow_self_approval`` defaults to false because that is what ``mcp_server_cli`` registers
    (:file:`mcp_server_cli.py:515`); the deployment flips it only when
    ``CUBI_AI_REQUIRE_DISTINCT_APPROVER`` is unset.
    """

    connection = sqlite3.connect(str(tmp_path / "connector.sqlite3"))
    transaction_manager = SQLiteTransactionManager(connection)
    store = SQLiteAIActionRuntimeStore(connection)
    registry = CapabilityRegistry()
    audit_sink = SQLiteGatewayAuditSink(connection)
    audit_sink.initialize()
    auth = authorizer if isinstance(authorizer, _Authorizer) else _Authorizer()
    # A second, separately revocable authorizer for the approval runtime, so a leg can let the call
    # past the Gateway and then withdraw the grant: the runtime asks again before it mutates, which
    # the Gateway's single pre-invoke check cannot show on its own.
    runtime_auth = runtime_authorizer if isinstance(runtime_authorizer, _Authorizer) else auth
    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=auth,
        audit_sink=audit_sink,
        invocation_journal=audit_sink,
    )
    write_handler, read_handler = _Handler(), _Handler(answer={"kind": "activities_listed"})
    if tools is None:
        tools = (
            _write_tool(write_handler),
            _read_tool(read_handler),
        )
    runtime = AIActionRuntime(
        store=store,
        permission_adapter=GatewayAuthorizerAIActionAdapter(
            registry=registry,
            authorizer=runtime_auth,
            delegate=ReferenceAIToolPermissionAdapter({WRITE_ID, READ_ID}),
        ),
        audit_sink=store,
        tools=tools,
        transaction_manager=transaction_manager,
        approval_policy=_policy(allow_self_approval),
    )
    gate = HostedWriteApprovalGate(runtime=runtime, approval_ttl_seconds=ttl)
    register_tools_as_capabilities(registry, tools, approval_gate=gate)
    surface = _Surface(
        gateway=gateway,
        registry=registry,
        runtime=runtime,
        connection=connection,
        write=write_handler,
        read=read_handler,
        authorizer=runtime_auth,
        gate=gate,
    )
    return surface


def _policy(allow_self_approval: bool):
    from construction_pm.ai_action_boundary import AIActionApprovalPolicy

    return AIActionApprovalPolicy(allow_self_approval=allow_self_approval)


def _pending_id(surface: _Surface) -> str:
    answer = surface.invoke({"title": "Pour slab 3"})
    assert answer["kind"] == PENDING_KIND, answer
    return str(answer["proposal_id"])


# ---------------------------------------------------------------------------
# A. The bypass is gone: a hosted write proposes, it does not mutate
# ---------------------------------------------------------------------------


def test_a_write_over_the_gateway_creates_a_proposal_and_never_reaches_the_handler(tmp_path) -> None:
    surface = _surface(tmp_path)

    answer = surface.invoke({"title": "Pour slab 3"})

    assert answer["kind"] == PENDING_KIND
    assert answer["status"] == "proposed"
    assert answer["requires_human_approval"] is True
    assert surface.write.calls == [], "the mutation ran on the model's own authority"
    rows = surface.rows()
    assert len(rows) == 1 and rows[0][1] == "proposed" and rows[0][2] is None
    assert rows[0][3].startswith("mcp-intent-")


def test_the_pending_answer_is_the_proposal_the_human_reviews(tmp_path) -> None:
    surface = _surface(tmp_path)

    answer = surface.invoke({"title": "Pour slab 3"})

    record = surface.runtime.get_proposal(_context(APPROVER), answer["proposal_id"])
    assert dict(record.payload) == {"title": "Pour slab 3"}
    assert answer["payload_keys"] == ["title"]
    assert "Pour slab 3" not in json.dumps(answer), "the answer echoes argument values"
    assert len(answer["intent_digest"]) == 64
    assert datetime.fromisoformat(answer["expires_at"]) > datetime.now(timezone.utc)
    assert APPROVAL_META_KEY in answer["next_step"]


def test_the_pending_answer_satisfies_the_advertised_output_contract(tmp_path) -> None:
    """The gateway validates every executor result, so an unlisted pending key is a failure here."""

    surface = _surface(tmp_path)
    contract = surface.registry.get(WRITE_ID, "1.0")

    answer = surface.invoke({"title": "Pour slab 3"})

    assert contract.output_schema is not None
    for key in answer:
        assert key in contract.output_schema["properties"], key


# ---------------------------------------------------------------------------
# B. Only a distinct human decision lets the same call through
# ---------------------------------------------------------------------------


def test_a_write_executes_once_a_distinct_subject_has_approved_it(tmp_path) -> None:
    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    assert surface.write.calls == []

    surface.approve(proposal_id)
    answer = surface.invoke({"title": "Pour slab 3"})

    assert answer == {"kind": "activity_created", "activity_id": "A-1"}
    assert len(surface.write.calls) == 1
    assert surface.rows()[0][1] == "executed"
    assert surface.rows()[0][2] == APPROVER


def test_the_pending_call_survives_a_restarted_process_before_executing(tmp_path) -> None:
    """The register is the connector's own database, so the intent is not held in request memory."""

    path = str(tmp_path / "connector.sqlite3")
    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    connection = sqlite3.connect(path)
    reopened = _surface(tmp_path)  # same tmp dir, new database file; rows are read from ``path``
    rows = connection.execute(
        "SELECT status FROM ai_action_proposals WHERE proposal_id=?", (proposal_id,)
    ).fetchall()

    assert [row[0] for row in rows] == ["proposed"]
    assert reopened.write.calls == []
    connection.close()


def test_self_approval_on_the_human_surface_is_forbidden_by_the_policy(tmp_path) -> None:
    from construction_pm.ai_action_runtime import AIActionRuntimeError

    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)

    with pytest.raises(AIActionRuntimeError) as refused:
        surface.approve(proposal_id, subject=CALLER)

    assert str(refused.value) == "AI_ACTION_SELF_APPROVAL_FORBIDDEN"
    assert surface.write.calls == []


def test_an_approval_the_model_recorded_for_itself_is_still_not_redeemable(tmp_path) -> None:
    """The gate's own second look, which holds even where a deployment permits self-approval.

    ``AIActionApprovalPolicy.allow_self_approval`` defaults to true so a single-operator install
    keeps working. That is a decision about the *human* surface; an approval carried over MCP must
    still name a decider who is not the caller, and this leg proves the gate checks the record
    rather than trusting whoever wrote it.
    """

    surface = _surface(tmp_path, allow_self_approval=True)
    proposal_id = _pending_id(surface)
    surface.runtime.decide(_context(CALLER), proposal_id, approved=True)

    with pytest.raises(Exception) as refused:
        surface.invoke({"title": "Pour slab 3"})

    assert "AI_ACTION_APPROVAL_ACTOR_NOT_DISTINCT" in str(refused.value)
    assert surface.write.calls == []
    assert surface.rows()[0][1] == "approved", "the mutation must not have been started"


# ---------------------------------------------------------------------------
# C. Missing, expired, reused, mismatched - each refused, each with no mutation
# ---------------------------------------------------------------------------


def test_an_unapproved_retry_does_not_stack_proposals_or_run_the_handler(tmp_path) -> None:
    surface = _surface(tmp_path)

    first = surface.invoke({"title": "Pour slab 3"})
    second = surface.invoke({"title": "Pour slab 3"})

    assert first["proposal_id"] == second["proposal_id"]
    assert len(surface.rows()) == 1
    assert surface.write.calls == []


def test_a_changed_argument_set_is_a_different_intent(tmp_path) -> None:
    """§6: a changed parameter voids the previous confirmation."""

    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)

    answer = surface.invoke({"title": "Pour slab 4"})

    assert answer["kind"] == PENDING_KIND
    assert answer["proposal_id"] != proposal_id
    assert surface.write.calls == []


def test_a_reference_to_another_intent_is_refused_as_mismatched(tmp_path) -> None:
    surface = _surface(tmp_path)
    approved_for = _pending_id(surface)
    surface.approve(approved_for)

    with pytest.raises(Exception) as refused:
        surface.invoke({"title": "Pour slab 4"}, approval="mcp-intent-" + "0" * 64)

    assert "AI_ACTION_PROPOSAL_NOT_FOUND" in str(refused.value) or "MISMATCHED" in str(
        refused.value
    )
    assert len(surface.write.calls) == 0


def test_a_reference_may_not_be_carried_to_another_project(tmp_path) -> None:
    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)

    with pytest.raises(Exception) as refused:
        surface.invoke(
            {"title": "Pour slab 3"},
            principal=_principal(project="project-2"),
            approval=proposal_id,
        )

    assert "AI_ACTION_PROPOSAL_NOT_FOUND" in str(refused.value)
    assert surface.write.calls == []


def test_a_reference_the_caller_does_not_own_is_refused(tmp_path) -> None:
    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)

    with pytest.raises(Exception) as refused:
        surface.invoke({"title": "Pour slab 3"}, principal=_principal("other-subject"), approval=proposal_id)

    assert "AI_ACTION_APPROVAL_MISMATCHED" in str(refused.value)
    assert surface.write.calls == []


def test_a_reference_must_be_redeemed_before_the_window_closes(tmp_path) -> None:
    surface = _surface(tmp_path, ttl=1)
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)
    surface.gate._clock = lambda: datetime.now(timezone.utc) + timedelta(seconds=2)

    with pytest.raises(Exception) as refused:
        surface.invoke({"title": "Pour slab 3"}, approval=proposal_id)

    assert "AI_ACTION_APPROVAL_EXPIRED" in str(refused.value)
    assert surface.write.calls == []


def test_a_consumed_approval_cannot_be_redeemed_by_name_again(tmp_path) -> None:
    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)
    assert surface.invoke({"title": "Pour slab 3"}, approval=proposal_id)["activity_id"] == "A-1"

    with pytest.raises(Exception) as refused:
        surface.invoke({"title": "Pour slab 3"}, approval=proposal_id)

    assert "AI_ACTION_APPROVAL_ALREADY_CONSUMED" in str(refused.value)
    assert len(surface.write.calls) == 1, "one approval bought two mutations"


def test_an_unnamed_retry_of_a_landed_write_answers_from_the_stored_result(tmp_path) -> None:
    """Replay is safe here for one reason only: the intent digest, not a caller-supplied key."""

    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)
    surface.invoke({"title": "Pour slab 3"})

    answer = surface.invoke({"title": "Pour slab 3"})

    assert answer == {"kind": "activity_created", "activity_id": "A-1"}
    assert len(surface.write.calls) == 1


def test_a_reference_that_names_nothing_is_refused(tmp_path) -> None:
    surface = _surface(tmp_path)

    with pytest.raises(Exception) as refused:
        surface.invoke({"title": "Pour slab 3"}, approval="proposal-that-does-not-exist")

    assert "AI_ACTION_PROPOSAL_NOT_FOUND" in str(refused.value)
    assert surface.write.calls == []
    assert surface.rows() == []


def test_a_malformed_meta_reference_reads_as_no_approval_at_all(tmp_path) -> None:
    surface = _surface(tmp_path)

    for junk in (12345, "", "   ", {"proposal_id": "x"}, ["x"], True):
        answer = surface.invoke({"title": "Pour slab 3"}, approval=junk)
        assert answer["kind"] == PENDING_KIND, junk

    assert surface.write.calls == []
    assert len(surface.rows()) == 1, "the digest coalesces the retries into one intent"


def test_a_new_revision_invalidates_an_approval_the_project_outlived(tmp_path) -> None:
    """The proposal records the revision it was reviewed against; the register has moved on."""

    surface = _surface(tmp_path)
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)

    with pytest.raises(Exception) as refused:
        surface.invoke(
            {"title": "Pour slab 3"},
            principal=_principal(revision="8"),
            approval=proposal_id,
        )

    assert "AI_ACTION_APPROVAL_MISMATCHED" in str(refused.value)
    assert surface.write.calls == []


# ---------------------------------------------------------------------------
# D. What this change must not touch: reads, grants, and a missing gate
# ---------------------------------------------------------------------------


def test_a_read_still_answers_and_creates_no_proposal(tmp_path) -> None:
    surface = _surface(tmp_path)

    answer = surface.invoke({}, capability_id=READ_ID)

    assert answer == {"kind": "activities_listed"}
    assert len(surface.read.calls) == 1
    assert surface.rows() == [], "a read was pushed through the approval runtime"


def test_a_revoked_grant_is_refused_at_execution_not_only_at_proposal(tmp_path) -> None:
    """No existing permission check is bypassed, and one more is now running than before.

    The replayed intent short-circuits ``propose`` before any grant question, so the only thing
    standing between a stale approval and the mutation is the runtime's own check immediately before
    it claims the proposal - ``_require_permission`` plus ``validate_scope``, both re-run inside
    ``execute``. A connector that had none of this would mutate on a withdrawn grant.
    """

    surface = _surface(tmp_path, runtime_authorizer=_Authorizer())
    proposal_id = _pending_id(surface)
    surface.approve(proposal_id)
    assert isinstance(surface.authorizer, _Authorizer)
    surface.authorizer.allow = False

    with pytest.raises(Exception) as refused:
        surface.invoke({"title": "Pour slab 3"})

    assert "AI_TOOL_NOT_PERMITTED" in str(refused.value)
    assert surface.write.calls == []
    assert surface.rows()[0][1] != "executed"


def test_a_write_registered_without_a_gate_refuses_instead_of_falling_back(tmp_path) -> None:
    """The bypass must not survive as a default for a composition that forgets the gate."""

    registry = CapabilityRegistry()
    handler = _Handler()
    (contract,) = register_tools_as_capabilities(registry, (_write_tool(handler),))
    connection = sqlite3.connect(":memory:")
    audit_sink = SQLiteGatewayAuditSink(connection)
    audit_sink.initialize()
    gateway = UniversalCapabilityGateway(
        registry, authorizer=_Authorizer(), audit_sink=audit_sink, invocation_journal=audit_sink
    )

    with pytest.raises(Exception) as refused:
        gateway.invoke(
            _principal(),
            host="qoder",
            capability_id=contract.capability_id,
            version="1.0",
            payload={"title": "x"},
            idempotency_key="mcp-1",
        )

    assert "AI_ACTION_APPROVAL_SURFACE_UNAVAILABLE" in str(refused.value)
    assert handler.calls == []


# ---------------------------------------------------------------------------
# E. The binding itself
# ---------------------------------------------------------------------------


def test_the_digest_binds_every_field_an_approval_is_about() -> None:
    base = {
        "tenant_id": "t",
        "project_id": "p",
        "subject_id": "s",
        "tool_name": WRITE_ID,
        "action": "create",
        "revision_id": "7",
        "payload": {"a": 1, "b": 2},
    }
    own = intent_digest(**base)
    assert own == intent_digest(**{**base, "payload": {"b": 2, "a": 1}}), "key order is not meaning"

    for field_name, other in (
        ("tenant_id", "t2"),
        ("project_id", "p2"),
        ("subject_id", "s2"),
        ("tool_name", "activity.update"),
        ("action", "update"),
        ("revision_id", "8"),
    ):
        assert intent_digest(**{**base, field_name: other}) != own, field_name
    assert intent_digest(**{**base, "payload": {"a": 1}}) != own


def test_the_permission_adapter_refuses_without_a_live_principal() -> None:
    adapter = GatewayAuthorizerAIActionAdapter(
        registry=CapabilityRegistry(), authorizer=_Authorizer(allow=True)
    )

    class _Proposal:
        tool_name = WRITE_ID

    assert adapter.allowed(_Proposal(), subject_id=CALLER) is False


def test_the_permission_adapter_sends_another_subject_to_the_delegate() -> None:
    seen: list[str] = []

    class _Delegate:
        def allowed(self, proposal, *, subject_id=None):
            seen.append(str(subject_id))
            return True

    adapter = GatewayAuthorizerAIActionAdapter(
        registry=CapabilityRegistry(), authorizer=_Authorizer(), delegate=_Delegate()
    )

    class _Proposal:
        tool_name = WRITE_ID

    assert adapter.allowed(_Proposal(), subject_id=APPROVER) is True
    assert seen == [APPROVER]
