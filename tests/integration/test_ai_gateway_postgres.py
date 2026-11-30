from __future__ import annotations

import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest

psycopg = pytest.importorskip("psycopg")

from construction_pm.ai_gateway import (
    CapabilityContract,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.ai_gateway_persistence import (
    PostgresAIGatewayStore,
    PostgresCapabilityRegistry,
)


@pytest.fixture()
def postgres_connection():
    dsn = os.getenv("P6_TEST_POSTGRES_DSN") or os.getenv("CONSTRUCTION_PM_POSTGRES_DSN")
    if not dsn:
        pytest.skip("P6_TEST_POSTGRES_DSN is not configured")
    connection = psycopg.connect(dsn)
    try:
        yield connection
    finally:
        connection.rollback()
        connection.close()


class AllowAll:
    def allowed(self, principal, contract):
        return True


def _contract(capability_id: str) -> CapabilityContract:
    return CapabilityContract(
        capability_id=capability_id,
        version="1.0",
        title="Write proposal demo",
        description="A durable gateway proposal contract test.",
        permission="activity.create",
        scope="tenant/organization/project/revision",
        service_binding="ai_action_runtime.propose:activity.create",
        side_effect="write",
        approval_mode="human",
        idempotent=True,
        revision_required=True,
        input_schema={
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
            "additionalProperties": False,
        },
        output_schema={
            "type": "object",
            "properties": {"proposal_id": {"type": "string"}},
            "required": ["proposal_id"],
            "additionalProperties": False,
        },
        supported_hosts=("internal",),
    )


def test_postgres_gateway_registry_idempotency_and_audit_round_trip(postgres_connection):
    suffix = uuid4().hex
    capability = _contract(f"test.gateway.{suffix}")
    principal = GatewayPrincipal(
        subject_id=f"user-{suffix}",
        tenant_id=f"tenant-{suffix}",
        roles=("project_manager",),
        active_context="organization",
        organization_id=f"org-{suffix}",
        project_id=f"project-{suffix}",
        revision_id="revision-1",
    )
    now = datetime.now(timezone.utc)
    store = PostgresAIGatewayStore(postgres_connection)
    store.initialize()
    postgres_connection.commit()

    with postgres_connection.transaction():
        store.publish(capability, occurred_at=now)
        published = store.list_enabled(host="internal")
        assert capability in published

        # The durable catalogue only advertises capabilities with an exact
        # code-owned canonical service binding.
        registry = PostgresCapabilityRegistry(store)
        assert registry.snapshot() == ()
        execution_calls = []
        def execute_proposal(contract, caller, payload, key):
            execution_calls.append((caller.organization_id, dict(payload), key))
            return {"proposal_id": f"proposal-{key}"}
        registry.register(capability, execute_proposal)
        gateway = UniversalCapabilityGateway(
            registry, authorizer=AllowAll(), audit_sink=store,
            invocation_journal=store,
        )
        discovered = gateway.discover(principal, host="internal")
        assert [item["capability_id"] for item in discovered] == [
            capability.capability_id
        ]
        first_result = gateway.invoke(
            principal, host="internal", capability_id=capability.capability_id,
            version=capability.version, payload={"name": "Foundation"},
            idempotency_key="gateway-proposal-1",
        )
        replay_result = gateway.invoke(
            principal, host="internal", capability_id=capability.capability_id,
            version=capability.version, payload={"name": "Foundation"},
            idempotency_key="gateway-proposal-1",
        )
        assert replay_result == first_result
        assert len(execution_calls) == 1

        assert store.begin_invocation(
            principal, capability, idempotency_key="proposal-1",
            payload={"name": "Foundation"}, occurred_at=now,
        ) is None
        response = {"proposal_id": "proposal-1"}
        assert store.complete_invocation(
            principal, capability, idempotency_key="proposal-1",
            response=response, occurred_at=now,
        ) == response

        assert store.begin_invocation(
            principal, capability, idempotency_key="proposal-1",
            payload={"name": "Foundation"}, occurred_at=now,
        ) == response
        with pytest.raises(ValueError, match="GATEWAY_IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_INPUT"):
            store.begin_invocation(
                principal, capability, idempotency_key="proposal-1",
                payload={"name": "Different"}, occurred_at=now,
            )

        # A same-tenant user may have distinct authority in another organization.
        # Its idempotency namespace must not replay the first organization's result.
        other_org_principal = GatewayPrincipal(
            subject_id=principal.subject_id,
            tenant_id=principal.tenant_id,
            roles=principal.roles,
            active_context="organization",
            organization_id=f"org-other-{suffix}",
            project_id=principal.project_id,
            revision_id=principal.revision_id,
        )
        assert store.begin_invocation(
            other_org_principal, capability, idempotency_key="proposal-1",
            payload={"name": "Foundation"}, occurred_at=now,
        ) is None
        other_response = {"proposal_id": "proposal-other-org"}
        assert store.complete_invocation(
            other_org_principal, capability, idempotency_key="proposal-1",
            response=other_response, occurred_at=now,
        ) == other_response
        store.record(
            principal=other_org_principal,
            capability_id=capability.capability_id,
            version=capability.version,
            event_type="proposal_created",
            metadata={"proposal_id": "proposal-other-org"},
        )

        store.record(
            principal=principal,
            capability_id=capability.capability_id,
            version=capability.version,
            event_type="proposal_created",
            metadata={"proposal_id": "proposal-1"},
        )
        events = store.read_audit(
            tenant_id=principal.tenant_id,
            organization_id=principal.organization_id,
            subject_id=principal.subject_id,
            project_id=principal.project_id,
            capability_id=capability.capability_id,
        )
        other_org_events = store.read_audit(
            tenant_id=other_org_principal.tenant_id,
            organization_id=other_org_principal.organization_id,
            subject_id=other_org_principal.subject_id,
            project_id=other_org_principal.project_id,
            capability_id=capability.capability_id,
        )
        assert len(events) == 4  # start, success, replay, and explicit proposal audit
        assert any(event["metadata"] == {"proposal_id": "proposal-1"} for event in events)
        assert len(other_org_events) == 1
        assert other_org_events[0]["metadata"] == {"proposal_id": "proposal-other-org"}

    with postgres_connection.transaction():
        assert store.set_enabled(
            capability.capability_id, capability.version, False, occurred_at=now
        )
        assert capability not in store.list_enabled(host="internal")
