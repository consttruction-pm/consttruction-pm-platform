"""Tests for the Qoder host adapter connecting to the CUBI AI Gateway."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from construction_pm.ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    CapabilityRegistry,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.qoder_host_adapter import (
    QODER_HOST_ID,
    QoderHostAdapter,
    QoderHostAdapterError,
    QoderSession,
)


TENANT_ID = "tenant-1"
SUBJECT_ID = "user-1"
SESSION_ID = "qoder-session-1"


def _make_principal(**overrides) -> GatewayPrincipal:
    defaults = dict(
        subject_id=SUBJECT_ID,
        tenant_id=TENANT_ID,
        roles=("project_manager",),
        active_context="personal",
        project_id="project-1",
        revision_id="1",
    )
    defaults.update(overrides)
    return GatewayPrincipal(**defaults)


def _make_session(**overrides) -> QoderSession:
    principal = _make_principal(**overrides.pop("principal_overrides", {}))
    return QoderSession(principal=principal, session_id=overrides.get("session_id", SESSION_ID))


def _make_contract(
    *,
    capability_id: str = "evm.summary",
    version: str = "1.0",
    supported_hosts: tuple[str, ...] = (QODER_HOST_ID,),
    side_effect: str = "none",
    approval_mode: str = "none",
) -> CapabilityContract:
    return CapabilityContract(
        capability_id=capability_id,
        version=version,
        title=f"Test {capability_id}",
        description=f"Test capability {capability_id}",
        permission="evm.read",
        scope="tenant/project",
        service_binding="ai_action_runtime.read:evm.summary",
        side_effect=side_effect,
        approval_mode=approval_mode,
        idempotent=True,
        revision_required=True,
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        output_schema={"type": "object", "properties": {"result": {"type": "string"}}, "additionalProperties": False},
        supported_hosts=supported_hosts,
    )


def _make_gateway(
    *,
    contracts: list[CapabilityContract] | None = None,
    authorizer=None,
) -> tuple[UniversalCapabilityGateway, CapabilityRegistry]:
    registry = CapabilityRegistry()
    if authorizer is None:
        authorizer = MagicMock()
        authorizer.allowed.return_value = True
    audit_sink = MagicMock()
    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=authorizer,
        audit_sink=audit_sink,
    )
    for contract in contracts or []:
        registry.register(contract, lambda c, p, payload, ik: {"result": "ok"})
    return gateway, registry


class TestQoderSession:
    """Test QoderSession validation."""

    def test_valid_session(self):
        session = _make_session()
        session.validate()

    def test_invalid_session_id(self):
        session = QoderSession(principal=_make_principal(), session_id="")
        with pytest.raises(QoderHostAdapterError, match="QODER_SESSION_ID_INVALID"):
            session.validate()


class TestQoderHostAdapterDiscover:
    """Test capability discovery through Qoder adapter."""

    def test_discover_returns_qoder_capabilities(self):
        contract = _make_contract(supported_hosts=(QODER_HOST_ID,))
        gateway, _ = _make_gateway(contracts=[contract])
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        result = adapter.discover(session)

        assert len(result) == 1
        assert result[0]["capability_id"] == "evm.summary"

    def test_discover_filters_by_host(self):
        qoder_contract = _make_contract(
            capability_id="evm.summary",
            supported_hosts=(QODER_HOST_ID,),
        )
        internal_contract = _make_contract(
            capability_id="internal.tool",
            supported_hosts=("internal",),
        )
        gateway, _ = _make_gateway(contracts=[qoder_contract, internal_contract])
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        result = adapter.discover(session)

        assert len(result) == 1
        assert result[0]["capability_id"] == "evm.summary"

    def test_discover_without_schemas(self):
        contract = _make_contract(supported_hosts=(QODER_HOST_ID,))
        gateway, _ = _make_gateway(contracts=[contract])
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        result = adapter.discover(session, include_schemas=False)

        assert len(result) == 1
        assert "input_schema" not in result[0]
        assert "output_schema" not in result[0]


class TestQoderHostAdapterInvoke:
    """Test capability invocation through Qoder adapter."""

    def test_invoke_read_capability(self):
        contract = _make_contract(
            supported_hosts=(QODER_HOST_ID,),
            side_effect="none",
        )
        gateway, _ = _make_gateway(contracts=[contract])
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        result = adapter.invoke(
            session,
            capability_id="evm.summary",
            version="1.0",
            payload={},
        )

        assert result == {"result": "ok"}

    def test_invoke_rejects_invalid_capability_id(self):
        gateway, _ = _make_gateway()
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        with pytest.raises(QoderHostAdapterError, match="QODER_CAPABILITY_ID_INVALID"):
            adapter.invoke(
                session,
                capability_id="",
                version="1.0",
                payload={},
            )

    def test_invoke_rejects_invalid_version(self):
        gateway, _ = _make_gateway()
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        with pytest.raises(QoderHostAdapterError, match="QODER_VERSION_INVALID"):
            adapter.invoke(
                session,
                capability_id="evm.summary",
                version="",
                payload={},
            )

    def test_invoke_rejects_invalid_payload(self):
        gateway, _ = _make_gateway()
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        with pytest.raises(QoderHostAdapterError, match="QODER_PAYLOAD_INVALID"):
            adapter.invoke(
                session,
                capability_id="evm.summary",
                version="1.0",
                payload="not-a-dict",
            )

    def test_invoke_wraps_gateway_errors(self):
        gateway, _ = _make_gateway(contracts=[])
        adapter = QoderHostAdapter(gateway)
        session = _make_session()

        with pytest.raises(QoderHostAdapterError, match="QODER_INVOCATION_FAILED"):
            adapter.invoke(
                session,
                capability_id="nonexistent",
                version="1.0",
                payload={},
            )


class TestQoderHostId:
    """Test Qoder host ID constant."""

    def test_host_id_is_qoder(self):
        assert QODER_HOST_ID == "qoder"
