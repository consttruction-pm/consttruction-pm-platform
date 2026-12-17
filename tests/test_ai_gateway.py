from __future__ import annotations

import pytest

from construction_pm.ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    CapabilityRegistry,
    GatewayPrincipal,
    GatewayOrganizationMembership,
    EntitlementScopedGatewayAuthorizer,
    GatewayEntitlement,
    OrganizationScopedGatewayAuthorizer,
    UniversalCapabilityGateway,
)


class Authorizer:
    def __init__(self, allowed=True):
        self.allowed_value = allowed
        self.calls = []

    def allowed(self, principal, contract):
        self.calls.append((principal.subject_id, contract.capability_id))
        return self.allowed_value


class Audit:
    def __init__(self):
        self.events = []

    def record(self, **event):
        self.events.append(event)


def principal(**overrides):
    values = {
        "subject_id": "user-1",
        "tenant_id": "tenant-1",
        "roles": ("planner",),
        "workspace_id": "workspace-1",
        "project_id": "project-1",
        "revision_id": "revision-7",
    }
    values.update(overrides)
    return GatewayPrincipal(**values)


def contract(**overrides):
    values = {
        "capability_id": "project.activity.read",
        "version": "1.0",
        "title": "Read activities",
        "description": "Read project activities from the canonical service.",
        "permission": "activity.read",
        "scope": "tenant/project/revision",
        "service_binding": "activity_read_api.list",
        "side_effect": "none",
        "approval_mode": "none",
        "idempotent": True,
        "revision_required": True,
        "input_schema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}},
            "required": ["limit"],
            "additionalProperties": False,
        },
        "output_schema": {
            "type": "object",
            "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {}}}},
            "required": ["items"],
            "additionalProperties": False,
        },
        "supported_hosts": ("internal", "mcp"),
    }
    values.update(overrides)
    return CapabilityContract(**values)


def setup(*, allowed=True, executor=None, contract_scope="tenant/project/revision"):
    registry = CapabilityRegistry()
    calls = []

    def run(contract_def, trusted_principal, payload, idempotency_key):
        calls.append((trusted_principal, dict(payload), idempotency_key))
        if executor:
            return executor(contract_def, trusted_principal, payload, idempotency_key)
        return {"items": []}

    registry.register(contract(scope=contract_scope), run)
    auth = Authorizer(allowed)
    audit = Audit()
    return UniversalCapabilityGateway(registry, authorizer=auth, audit_sink=audit), auth, audit, calls


def test_discovery_is_dynamic_host_filtered_and_authorized():
    gateway, auth, _, _ = setup()
    discovered = gateway.discover(principal(), host="mcp")
    assert [item["capability_id"] for item in discovered] == ["project.activity.read"]
    assert auth.calls == [("user-1", "project.activity.read")]
    assert gateway.discover(principal(), host="qoder") == ()


def test_discovery_hides_disabled_and_unauthorized_capabilities():
    registry = CapabilityRegistry()
    registry.register(contract(enabled=False), lambda *_: {"items": []})
    auth, audit = Authorizer(False), Audit()
    gateway = UniversalCapabilityGateway(registry, authorizer=auth, audit_sink=audit)
    assert gateway.discover(principal(), host="internal") == ()


def test_invocation_rechecks_permission_and_passes_only_trusted_scope():
    gateway, auth, audit, calls = setup()
    result = gateway.invoke(
        principal(), host="mcp", capability_id="project.activity.read",
        version="1.0", payload={"limit": 10},
    )
    assert result == {"items": []}
    assert len(auth.calls) == 1
    assert calls[0][0].tenant_id == "tenant-1"
    assert calls[0][0].project_id == "project-1"
    assert audit.events[0]["event_type"] == "invocation_started"
    assert audit.events[-1]["event_type"] == "invocation_succeeded"


def test_unauthorized_invocation_is_denied_and_never_calls_service():
    gateway, _, audit, calls = setup(allowed=False)
    with pytest.raises(AIGatewayError, match="GATEWAY_PERMISSION_DENIED"):
        gateway.invoke(
            principal(), host="internal", capability_id="project.activity.read",
            version="1.0", payload={"limit": 10},
        )
    assert calls == []
    assert audit.events[-1]["event_type"] == "invocation_denied"


@pytest.mark.parametrize("payload", [
    {"limit": 0},
    {"limit": 10, "tenant_id": "tenant-attacker"},
    {"limit": True},
    {},
])
def test_input_schema_rejects_invalid_or_scope_smuggling_payload(payload):
    gateway, _, _, calls = setup()
    with pytest.raises(AIGatewayError, match="GATEWAY_INPUT_INVALID"):
        gateway.invoke(
            principal(), host="internal", capability_id="project.activity.read",
            version="1.0", payload=payload,
        )
    assert calls == []


def test_revision_is_required_before_service_invocation():
    gateway, _, _, calls = setup(contract_scope="tenant/project")
    with pytest.raises(AIGatewayError, match="GATEWAY_REVISION_REQUIRED"):
        gateway.invoke(
            principal(revision_id=None), host="internal",
            capability_id="project.activity.read", version="1.0",
            payload={"limit": 5},
        )
    assert calls == []


def test_write_contract_requires_human_approval_and_idempotency():
    with pytest.raises(AIGatewayError, match="GATEWAY_WRITE_ACTION_REQUIRES_APPROVAL"):
        contract(side_effect="write", approval_mode="none")
    with pytest.raises(AIGatewayError, match="GATEWAY_IDEMPOTENCY_KEY_REQUIRED"):
        contract_def = contract(
            capability_id="project.activity.create", permission="activity.create",
            service_binding="ai_action_runtime.propose:activity.create", side_effect="write",
            approval_mode="human",
        )
        registry = CapabilityRegistry()
        registry.register(contract_def, lambda *_: {"items": []})
        gateway = UniversalCapabilityGateway(
            registry, authorizer=Authorizer(True), audit_sink=Audit()
        )
        gateway.invoke(
            principal(), host="internal", capability_id="project.activity.create",
            version="1.0", payload={"limit": 1},
        )


def test_destructive_contract_cannot_disable_human_approval():
    with pytest.raises(AIGatewayError, match="GATEWAY_DESTRUCTIVE_ACTION_REQUIRES_APPROVAL"):
        contract(side_effect="destructive", approval_mode="none")

def test_write_contract_cannot_bind_directly_to_mutating_service():
    with pytest.raises(AIGatewayError, match="GATEWAY_WRITE_MUST_USE_APPROVAL_RUNTIME"):
        contract(
            capability_id="project.activity.create",
            permission="activity.create",
            side_effect="write",
            approval_mode="human",
            service_binding="activity_api.create",
        )


def test_unknown_version_and_unsupported_host_fail_closed():
    gateway, _, _, calls = setup()
    with pytest.raises(AIGatewayError, match="GATEWAY_CAPABILITY_NOT_FOUND"):
        gateway.invoke(
            principal(), host="internal", capability_id="project.activity.read",
            version="2.0", payload={"limit": 5},
        )
    with pytest.raises(AIGatewayError, match="GATEWAY_HOST_NOT_SUPPORTED"):
        gateway.invoke(
            principal(), host="qoder", capability_id="project.activity.read",
            version="1.0", payload={"limit": 5},
        )
    assert calls == []


def test_invalid_service_output_is_not_returned_as_success():
    gateway, _, audit, _ = setup(executor=lambda *_: {"items": "not-an-array"})
    with pytest.raises(AIGatewayError, match="GATEWAY_OUTPUT_INVALID"):
        gateway.invoke(
            principal(), host="internal", capability_id="project.activity.read",
            version="1.0", payload={"limit": 5},
        )
    assert audit.events[-1]["event_type"] == "invocation_failed"


def test_duplicate_contract_version_is_rejected():
    registry = CapabilityRegistry()
    registry.register(contract(), lambda *_: {"items": []})
    with pytest.raises(AIGatewayError, match="GATEWAY_DUPLICATE_CAPABILITY_VERSION"):
        registry.register(contract(), lambda *_: {"items": []})



def test_nested_array_item_schema_is_validated_and_enforced():
    nested = {
        "type": "object",
        "properties": {
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"code": {"type": "string", "minLength": 2}},
                    "required": ["code"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["rows"],
        "additionalProperties": False,
    }
    registry = CapabilityRegistry()
    definition = contract(input_schema=nested)
    registry.register(definition, lambda *_: {"items": []})
    gateway = UniversalCapabilityGateway(
        registry, authorizer=Authorizer(True), audit_sink=Audit()
    )
    with pytest.raises(AIGatewayError, match="GATEWAY_INPUT_INVALID"):
        gateway.invoke(
            principal(), host="internal", capability_id="project.activity.read",
            version="1.0", payload={"rows": [{"code": "x"}]},
        )
    with pytest.raises(AIGatewayError, match="GATEWAY_INPUT_INVALID"):
        gateway.invoke(
            principal(), host="internal", capability_id="project.activity.read",
            version="1.0", payload={"rows": [{"unexpected": "value"}]},
        )


def test_invalid_nested_array_schema_is_rejected_at_registration():
    malformed = {
        "type": "object",
        "properties": {
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"count": {"type": "not-a-supported-type"}},
                },
            }
        },
    }
    registry = CapabilityRegistry()
    with pytest.raises(AIGatewayError, match="GATEWAY_INPUT_SCHEMA_INVALID"):
        registry.register(contract(input_schema=malformed), lambda *_: {"items": []})


def test_invalid_host_is_rejected_before_capability_lookup():
    gateway, _, _, calls = setup()
    with pytest.raises(AIGatewayError, match="GATEWAY_HOST_INVALID"):
        gateway.invoke(
            principal(), host="bad host", capability_id="project.activity.read",
            version="1.0", payload={"limit": 5},
        )
    assert calls == []



@pytest.mark.parametrize("overrides", [
    {"side_effect": ["write"]},
    {"approval_mode": ["human"]},
    {"input_schema": {"type": ["object"], "properties": {}}},
])
def test_malformed_contract_metadata_fails_with_gateway_error(overrides):
    with pytest.raises(AIGatewayError):
        contract(**overrides)



def test_organization_scoped_capability_requires_server_resolved_organization():
    definition = contract(
        capability_id="organization.activity.read",
        scope="tenant/organization/project/revision",
    )
    registry = CapabilityRegistry()
    registry.register(definition, lambda *_: {"items": []})
    gateway = UniversalCapabilityGateway(
        registry, authorizer=Authorizer(True), audit_sink=Audit()
    )
    without_org = principal(organization_id=None)
    assert gateway.discover(without_org, host="internal") == ()
    with pytest.raises(AIGatewayError, match="GATEWAY_REQUIRED_SCOPE_MISSING"):
        gateway.invoke(
            without_org, host="internal",
            capability_id=definition.capability_id, version=definition.version,
            payload={"limit": 1},
        )


@pytest.mark.parametrize("scope", [
    "organization/project",
    "tenant/project/organization",
    "tenant/project/project",
    "tenant/unknown/project",
])
def test_capability_scope_contract_rejects_noncanonical_scope(scope):
    with pytest.raises(AIGatewayError, match="GATEWAY_CAPABILITY_SCOPE_INVALID"):
        contract(scope=scope)



class MembershipResolver:
    def __init__(self, membership):
        self.membership = membership

    def resolve(self, principal):
        return self.membership


class RolePolicy:
    def __init__(self, allowed=True):
        self.allowed_value = allowed
        self.calls = []

    def allows(self, role, permission):
        self.calls.append((role, permission))
        return self.allowed_value


def test_organization_authorizer_requires_active_membership_project_scope_and_role_grant():
    org_principal = principal(
        active_context="organization",
        organization_id="org-1",
        roles=("global_admin",),  # model/client role claims do not grant org access
    )
    definition = contract(
        capability_id="organization.activity.read",
        scope="tenant/organization/project/revision",
    )
    membership = GatewayOrganizationMembership(
        tenant_id="tenant-1",
        organization_id="org-1",
        subject_id="user-1",
        role="viewer",
        membership_status="active",
        organization_status="active",
        project_ids=("project-1",),
    )
    role_policy = RolePolicy(True)
    authorizer = OrganizationScopedGatewayAuthorizer(
        MembershipResolver(membership), role_policy,
        personal_authorizer=Authorizer(False),
    )
    assert authorizer.allowed(org_principal, definition) is True
    assert role_policy.calls == [("viewer", "activity.read")]
    assert OrganizationScopedGatewayAuthorizer(
        MembershipResolver(None), RolePolicy(True),
        personal_authorizer=Authorizer(True),
    ).allowed(org_principal, definition) is False

    inactive = GatewayOrganizationMembership(
        **{**membership.__dict__, "membership_status": "suspended"}
    )
    assert OrganizationScopedGatewayAuthorizer(
        MembershipResolver(inactive), role_policy,
        personal_authorizer=Authorizer(True),
    ).allowed(org_principal, definition) is False

    wrong_org = GatewayOrganizationMembership(
        **{**membership.__dict__, "organization_id": "org-other"}
    )
    assert OrganizationScopedGatewayAuthorizer(
        MembershipResolver(wrong_org), role_policy,
        personal_authorizer=Authorizer(True),
    ).allowed(org_principal, definition) is False

    wrong_project = GatewayOrganizationMembership(
        **{**membership.__dict__, "project_ids": ("project-other",)}
    )
    assert OrganizationScopedGatewayAuthorizer(
        MembershipResolver(wrong_project), role_policy,
        personal_authorizer=Authorizer(True),
    ).allowed(org_principal, definition) is False

    denied_role = OrganizationScopedGatewayAuthorizer(
        MembershipResolver(membership), RolePolicy(False),
        personal_authorizer=Authorizer(True),
    )
    assert denied_role.allowed(org_principal, definition) is False


class EntitlementResolver:
    def __init__(self, entitlement):
        self.entitlement = entitlement
        self.calls = 0

    def resolve(self, principal):
        self.calls += 1
        return self.entitlement


@pytest.mark.parametrize("plan,context", [("free", "personal"), ("pro_monthly", "personal")])
def test_entitlement_authorizer_allows_only_server_granted_capabilities(plan, context):
    caller = principal(active_context=context)
    grant = GatewayEntitlement(
        subject_id="user-1", tenant_id="tenant-1", context=context,
        plan=plan, status="active", capability_ids=("project.activity.read",),
    )
    resolver = EntitlementResolver(grant)
    wrapper = EntitlementScopedGatewayAuthorizer(resolver, Authorizer(True))
    assert wrapper.allowed(caller, contract()) is True
    assert resolver.calls == 1
    assert wrapper.allowed(caller, contract(capability_id="enterprise.portfolio.read")) is False


def test_entitlement_authorizer_rejects_context_fallback_and_untrusted_claims():
    caller = principal(
        active_context="organization", organization_id="org-1",
        roles=("global_admin",),
    )
    personal_grant = GatewayEntitlement(
        subject_id="user-1", tenant_id="tenant-1", context="personal",
        plan="pro_monthly", status="active", capability_ids=("organization.activity.read",),
    )
    definition = contract(
        capability_id="organization.activity.read",
        scope="tenant/organization/project/revision",
    )
    wrapper = EntitlementScopedGatewayAuthorizer(
        EntitlementResolver(personal_grant),
        OrganizationScopedGatewayAuthorizer(
            MembershipResolver(None), RolePolicy(True),
            personal_authorizer=Authorizer(True),
        ),
    )
    assert wrapper.allowed(caller, definition) is False


@pytest.mark.parametrize("status", ["pending_payment", "past_due", "cancelled", "expired", "inactive"])
def test_entitlement_authorizer_fails_closed_for_non_active_entitlement(status):
    caller = principal()
    grant = GatewayEntitlement(
        subject_id="user-1", tenant_id="tenant-1", context="personal",
        plan="free", status=status, capability_ids=("project.activity.read",),
    )
    assert EntitlementScopedGatewayAuthorizer(
        EntitlementResolver(grant), Authorizer(True)
    ).allowed(caller, contract()) is False



def test_entitlement_authorizer_rejects_capability_from_other_context_even_if_base_policy_allows():
    org_caller = principal(
        active_context="organization", organization_id="org-1",
    )
    grant = GatewayEntitlement(
        subject_id="user-1", tenant_id="tenant-1", context="organization",
        plan="pro_monthly", status="active",
        capability_ids=("project.activity.read",),
    )
    wrapper = EntitlementScopedGatewayAuthorizer(
        EntitlementResolver(grant), Authorizer(True)
    )
    assert wrapper.allowed(org_caller, contract()) is False
