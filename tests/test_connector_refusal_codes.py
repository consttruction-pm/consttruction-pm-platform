"""The connector names the refusal it got, instead of "execution failed".

``UniversalCapabilityGateway.invoke`` (``ai_gateway.py:647``) turns any exception that is not an
``AIGatewayError`` into ``GATEWAY_EXECUTION_FAILED``. Every Engineering tool refuses by raising
``AIActionRuntimeError``, which is a ``ValueError`` -- so on the connector surface a stale
revision, a scope denial and a missing session all arrived as one generic failure, the same code a
crashed handler or an unreachable database produces. The web surface answers those same refusals
with their own codes, and the plugin contract tells a host to *act* on ``AI_ACTION_STALE_REVISION``
by re-reading and retrying, which it cannot do with the code hidden.

The fix is at the seam Engineering owns: both connector executors translate the runtime's own
refusal into an ``AIGatewayError`` carrying the code, bounded by ``gateway_refusal_code`` so a
message that is not a code shape stays generic. Nothing here changes which calls are allowed --
the gateway's own authorizer still answers ``GATEWAY_PERMISSION_DENIED`` first, and a handler
crash is still ``GATEWAY_EXECUTION_FAILED``.

The session legs are the other half of the story. ``GatewayPrincipal`` carries no lifecycle
session (``mcp_server.py:547`` mints a throwaway ``mcp-xxxx`` handle per call, and neither
connector context builder passes ``session_id``), so the session-bound families must abstain. That
abstention is now visible: the connector answers ``AI_ACTION_*_SESSION_REQUIRED`` instead of a
generic failure, and it answers it before any store is touched -- these tools are built over
dependencies that would raise if a lookup ever happened.
"""

from __future__ import annotations

import pytest

from construction_pm.ai_action_cost_tools import build_cost_read_tool
from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.ai_action_scenario_read_tools import build_scenario_read_tool
from construction_pm.ai_action_schedule_tools import build_schedule_compare_tool
from construction_pm.ai_gateway import (
    CapabilityRegistry,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.qoder_capability_registration import register_tools_as_capabilities
from construction_pm.qoder_host_adapter import QODER_HOST_ID


class _AllowAll:
    def allowed(self, principal, contract) -> bool:
        return True


class _DenyAll:
    def allowed(self, principal, contract) -> bool:
        return False


class _Audit:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def record(self, *, principal, capability_id, version, event_type, metadata) -> None:
        self.events.append((event_type, dict(metadata)))


def _principal(**changes) -> GatewayPrincipal:
    values = {
        "subject_id": "u1",
        "tenant_id": "T-1",
        "roles": ("project_admin",),
        "project_id": "P-1",
        "revision_id": "9",
        "account_type": "pro_user",
    }
    values.update(changes)
    return GatewayPrincipal(**values)


def _gateway(tool, *, authorizer=None):
    registry = CapabilityRegistry()
    contracts = register_tools_as_capabilities(registry, (tool,))
    audit = _Audit()
    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=authorizer or _AllowAll(),
        audit_sink=audit,
    )
    return gateway, contracts[0], audit


def _call(gateway, contract, payload=None, principal=None):
    return gateway.invoke(
        principal or _principal(),
        host=QODER_HOST_ID,
        capability_id=contract.capability_id,
        version=contract.version,
        payload=dict(payload or {}),
    )


def _refusal_code(gateway, contract, payload=None, principal=None) -> str:
    with pytest.raises(Exception) as raised:
        _call(gateway, contract, payload, principal)
    assert type(raised.value).__name__ == "AIGatewayError", raised.value
    return raised.value.code


# -- a read tool that refuses, and one that crashes -----------------------------------------


#: A capability name the registration bridge maps to a permission. ``canonical_permission_for``
#: refuses an unmapped name, and the legs must travel the same registration path the connector
#: ships rather than a fictional one; the shape under test is the refusal, not the identity.
_MAPPED_READ_TOOL = "evm.summary"


def _tool(*, scope=None, execute=None):
    from construction_pm.ai_action_runtime import AIActionToolDefinition

    return AIActionToolDefinition(
        tool_name=_MAPPED_READ_TOOL,
        action="read",
        resource_domain="earned_value",
        requires_human_approval=False,
        validate_payload=lambda payload: dict(payload),
        validate_scope=scope,
        execute=execute or (lambda payload, proposal, key, context: {"ok": True}),
        description="Connector leg tool naming a refusal code.",
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    )


def test_a_read_refusal_crosses_the_connector_with_its_own_code() -> None:
    """The gap, closed: the code the host acts on survives the gateway."""

    def scope(payload, context):
        raise AIActionRuntimeError("AI_ACTION_STALE_REVISION")

    gateway, contract, audit = _gateway(_tool(scope=scope))
    assert _refusal_code(gateway, contract) == "AI_ACTION_STALE_REVISION"
    # The attempt is still audited as a failure of that call, not swallowed.
    assert [event for event, _ in audit.events] == [
        "invocation_started",
        "invocation_failed",
    ], audit.events


def test_a_bounded_detail_suffix_travels_with_the_code() -> None:
    """Some families qualify the code (``MODE_INVALID:<mode>``); the qualifier is kept."""

    def scope(payload, context):
        raise AIActionRuntimeError("AI_ACTION_COST_READ_MODE_INVALID:expensesx")

    gateway, contract, _ = _gateway(_tool(scope=scope))
    assert _refusal_code(gateway, contract) == "AI_ACTION_COST_READ_MODE_INVALID:expensesx"


def test_free_text_stays_generic_so_a_message_cannot_be_republished_as_a_code() -> None:
    def scope(payload, context):
        raise AIActionRuntimeError("the row X-1 belongs to another tenant and was not read")

    gateway, contract, _ = _gateway(_tool(scope=scope))
    code = _refusal_code(gateway, contract)
    assert code == "GATEWAY_EXECUTION_FAILED", code


def test_a_handler_crash_is_still_an_execution_failure_and_leaks_nothing() -> None:
    """Only refusals the runtime raised itself change; a real crash keeps the old answer."""

    def execute(payload, proposal, key, context):
        raise RuntimeError("connection string user=*** host=prod refused")

    gateway, contract, _ = _gateway(_tool(execute=execute))
    code = _refusal_code(gateway, contract)
    assert code == "GATEWAY_EXECUTION_FAILED", code


def test_the_gateways_own_permission_denial_still_answers_first() -> None:
    """The translation opens no door: an unauthorized principal never reaches the handler."""

    reached: list[str] = []

    def execute(payload, proposal, key, context):
        reached.append("handler")
        return {"ok": True}

    gateway, contract, audit = _gateway(_tool(execute=execute), authorizer=_DenyAll())
    assert _refusal_code(gateway, contract) == "GATEWAY_PERMISSION_DENIED"
    assert not reached
    assert [event for event, _ in audit.events] == ["invocation_denied"], audit.events


# -- the session-bound families abstain by name --------------------------------------------


def _store_never_reached():
    """A dependency that would raise on any attribute access.

    Each of these families checks the session before it reads anything, so a leg that answers a
    session code over the connector has also proved no store lookup happened.
    """

    class _Poison:
        def __getattr__(self, name):  # pragma: no cover - reaching this fails the leg
            raise AssertionError(f"connector read a store through {name}")

    return _Poison()


def _session_bound_tools():
    poison = _store_never_reached()
    return (
        build_cost_read_tool(
            deps=poison, idempotency_store=poison, transaction_manager=poison
        ),
        build_scenario_read_tool(
            reads=poison, idempotency_store=poison, transaction_manager=poison
        ),
        build_schedule_compare_tool(
            deps=poison, idempotency_store=poison, transaction_manager=poison
        ),
    )


@pytest.mark.parametrize(
    ("tool", "payload", "code"),
    [
        (
            _session_bound_tools()[0],
            {},
            "AI_ACTION_COST_READ_SESSION_REQUIRED",
        ),
        (
            _session_bound_tools()[1],
            {},
            "AI_ACTION_SCENARIO_SESSION_REQUIRED",
        ),
        (
            _session_bound_tools()[2],
            {"mode": "current", "reflection_project_id": "P-1R"},
            "AI_ACTION_SCHEDULE_COMPARE_SESSION_REQUIRED",
        ),
    ],
    ids=["cost.read", "scenario.read_reflection", "schedule.compare"],
)
def test_a_session_bound_family_abstains_on_the_connector_by_name(tool, payload, code) -> None:
    """The refusal names the missing session, and no store was opened to answer it.

    ``schedule.compare`` is asked with the one field its schema makes required: with no reflection
    named, the payload refusal would answer first and the session leg would prove nothing.
    """

    gateway, contract, _ = _gateway(tool)
    assert _refusal_code(gateway, contract, payload) == code, contract.capability_id


def test_a_payload_cannot_supply_the_session_the_connector_lacks() -> None:
    """The trusted context is built from the principal only.

    ``AIActionRuntimeContext.session_id`` stays ``None`` on both connector paths, so a payload
    field naming a browser session cannot borrow it: the gateway's own schema refuses the unknown
    field, and the family's scope check refuses a missing session either way.
    """

    gateway, contract, _ = _gateway(_session_bound_tools()[1])
    assert _refusal_code(gateway, contract, {"session_id": "s-browser"}) == "GATEWAY_INPUT_INVALID"
