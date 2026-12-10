"""Engineering permission model decides every Gateway capability.

Owner decision 4 binds the MCP and Gateway paths to the canonical Engineering
authorization model, and §12 requires a revocation to take effect. These tests
prove the authorizer answers from the real membership row on each call rather
than from a claim in the request, and that a capability whose permission is not
an Engineering ``Permission`` is unreachable instead of quietly allowed.
"""
from __future__ import annotations

import sqlite3

import pytest

from construction_pm.ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    CapabilityRegistry,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.application.authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_GLOBAL_ADMIN,
    ACCOUNT_PRO_USER,
    AuthorizationContext,
    Permission,
    default_project_policy,
)
from construction_pm.gateway_audit_sqlite import SQLiteGatewayAuditSink
from construction_pm.gateway_engineering_authorization import (
    EngineeringGatewayAuthorizer,
)
from construction_pm.project_collaboration import (
    ACCESS_LEVEL_READ,
    ACCESS_LEVEL_WRITE,
    ProjectAccessGrant,
)


class _StubGrants:
    """Stand-in for the canonical collaboration reader, keyed by membership row."""

    def __init__(self, grants: dict[tuple[str, str, str], ProjectAccessGrant | None] | None = None):
        self.grants = grants or {}
        self.calls: list[tuple[str, str, str]] = []

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        self.calls.append((tenant_id, project_id, user_id))
        return self.grants.get((tenant_id, project_id, user_id))


def _principal(**overrides) -> GatewayPrincipal:
    values = {
        "subject_id": "user-1",
        "tenant_id": "tenant-1",
        "roles": ("planner",),
        "project_id": "project-1",
        "revision_id": "1",
        "account_type": ACCOUNT_PRO_USER,
    }
    values.update(overrides)
    return GatewayPrincipal(**values)


def _contract(permission: str = "form.read", **overrides) -> CapabilityContract:
    values = {
        "capability_id": "form_read",
        "version": "1.0",
        "title": "Read a form template",
        "description": "Read one template from the canonical Form Builder.",
        "permission": permission,
        "scope": "tenant/project",
        "service_binding": "form_builder_api.get_template",
        "side_effect": "none",
        "approval_mode": "none",
        "idempotent": True,
        "revision_required": False,
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "output_schema": {
            "type": "object",
            "properties": {"ok": {"type": "boolean"}},
            "required": ["ok"],
            "additionalProperties": False,
        },
        "supported_hosts": ("internal", "mcp"),
    }
    values.update(overrides)
    return CapabilityContract(**values)


def _grant(level: str, **flags) -> ProjectAccessGrant:
    return ProjectAccessGrant(
        tenant_id="tenant-1",
        project_id="project-1",
        user_id="user-1",
        level=level,
        **flags,
    )


class TestEngineeringGatewayAuthorizer:
    def test_non_engineering_permission_is_unreachable(self):
        # A contract may name any string; nothing outside the Engineering enum gets
        # a decision, so an unmapped capability cannot widen the surface.
        authorizer = EngineeringGatewayAuthorizer(grants=_StubGrants())
        assert authorizer.allowed(_principal(), _contract(permission="activity.read")) is False
        assert authorizer.permission_for(_contract(permission="activity.read")) is None

    def test_blank_identity_is_refused(self):
        authorizer = EngineeringGatewayAuthorizer(grants=_StubGrants())
        assert authorizer.allowed(
            _principal(tenant_id="   "), _contract()
        ) is False
        assert authorizer.allowed(_principal(subject_id=""), _contract()) is False

    @pytest.mark.parametrize("project_id", [None, "", "   "])
    def test_principle_without_project_scope_holds_nothing(self, project_id):
        # Every Engineering permission is decided inside a project, so an
        # un-scoped session reaches nothing - not even the platform owner.
        authorizer = EngineeringGatewayAuthorizer(grants=_StubGrants({
            ("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_WRITE),
        }))
        contract = _contract(permission=Permission.PROJECT_READ.value)
        assert authorizer.allowed(_principal(project_id=project_id), contract) is False

    def test_pro_user_without_membership_row_is_denied(self):
        # The account column is authoritative: a stale legacy role token on the
        # session grants nothing in a project the account is not a member of.
        authorizer = EngineeringGatewayAuthorizer(grants=_StubGrants())
        assert authorizer.allowed(_principal(), _contract()) is False

    def test_read_membership_grants_read_and_not_write(self):
        authorizer = EngineeringGatewayAuthorizer(
            grants=_StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_READ)})
        )
        assert authorizer.allowed(
            _principal(), _contract(permission=Permission.FORM_READ.value)
        ) is True
        assert authorizer.allowed(
            _principal(),
            _contract(capability_id="form_create", permission=Permission.FORM_CREATE.value),
        ) is False
        assert authorizer.allowed(
            _principal(),
            _contract(capability_id="form_publish", permission=Permission.FORM_PUBLISH.value),
        ) is False

    def test_write_membership_grants_write_but_not_library_admin(self):
        authorizer = EngineeringGatewayAuthorizer(
            grants=_StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_WRITE)})
        )
        assert authorizer.allowed(
            _principal(),
            _contract(capability_id="form_create", permission=Permission.FORM_CREATE.value),
        ) is True
        # Publishing and organization-library administration stay separate grants;
        # a writer membership never implies them.
        assert authorizer.allowed(
            _principal(),
            _contract(capability_id="form_publish", permission=Permission.FORM_PUBLISH.value),
        ) is False
        assert authorizer.allowed(
            _principal(),
            _contract(
                capability_id="form_library_search",
                permission=Permission.FORM_LIBRARY_ADMIN.value,
            ),
        ) is False

    def test_membership_is_read_per_project(self):
        grants = _StubGrants({
            ("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_WRITE),
        })
        authorizer = EngineeringGatewayAuthorizer(grants=grants)
        assert authorizer.allowed(_principal(), _contract()) is True
        assert authorizer.allowed(
            _principal(project_id="project-2"), _contract()
        ) is False
        assert [call[1] for call in grants.calls] == ["project-1", "project-2"]

    def test_revoked_membership_refuses_the_next_call(self):
        # No caching in the authorizer is the whole point: the row is read again,
        # so removing it is enough to cut access mid-session.
        grants = _StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_WRITE)})
        authorizer = EngineeringGatewayAuthorizer(grants=grants)
        contract = _contract(capability_id="form_create", permission=Permission.FORM_CREATE.value)
        assert authorizer.allowed(_principal(), contract) is True
        grants.grants.clear()
        assert authorizer.allowed(_principal(), contract) is False
        assert len(grants.calls) == 2

    def test_free_user_reaches_the_form_family_only(self):
        authorizer = EngineeringGatewayAuthorizer(grants=_StubGrants({
            # Even a write row cannot widen a Free User past its account-type rule.
            ("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_WRITE),
        }))
        assert authorizer.allowed(
            _principal(account_type=ACCOUNT_FREE_USER, roles=("free_user",)),
            _contract(permission=Permission.FORM_FILL.value),
        ) is True
        assert authorizer.allowed(
            _principal(account_type=ACCOUNT_FREE_USER, roles=("free_user",)),
            _contract(capability_id="project_read", permission=Permission.PROJECT_READ.value),
        ) is False

    def test_global_admin_is_allowed_every_engineering_permission(self):
        authorizer = EngineeringGatewayAuthorizer(grants=_StubGrants())
        principal = _principal(
            account_type=ACCOUNT_GLOBAL_ADMIN, roles=("global_admin",), project_id="any-project"
        )
        for permission in (
            Permission.PROJECT_READ,
            Permission.FORM_PUBLISH,
            Permission.FORM_LIBRARY_ADMIN,
            Permission.KNOWLEDGE_PUBLISH,
        ):
            assert authorizer.allowed(
                principal, _contract(permission=permission.value)
            ) is True

    def test_legacy_session_keeps_its_role_token_authority(self):
        # An empty account column means the row predates the decision; the policy
        # must not strip access the account already had before it is migrated.
        authorizer = EngineeringGatewayAuthorizer(grants=_StubGrants())
        legacy = _principal(account_type="", roles=("project_admin",))
        assert authorizer.allowed(
            legacy, _contract(capability_id="form_publish", permission=Permission.FORM_PUBLISH.value)
        ) is True

    def test_no_grants_reader_means_no_project_access(self):
        # Without the collaboration reader a Pro User holds nothing; the authorizer
        # never invents a default membership.
        authorizer = EngineeringGatewayAuthorizer()
        assert authorizer.allowed(_principal(), _contract()) is False

    def test_default_policy_is_the_canonical_engineering_policy(self):
        # Nothing in this module composes its own rule set: with no policy injected
        # the answer equals what the platform-wide policy says for the same context.
        grants = _StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_READ)})
        authorizer = EngineeringGatewayAuthorizer(grants=grants)
        policy = default_project_policy()
        for permission in Permission:
            context = AuthorizationContext(
                tenant_id="tenant-1",
                project_id="project-1",
                user_id="user-1",
                roles=frozenset({"planner"}),
                account_type=ACCOUNT_PRO_USER,
            ).with_grant(grants.grants[("tenant-1", "project-1", "user-1")])
            assert (
                authorizer.allowed(_principal(), _contract(permission=permission.value))
                is policy.is_allowed(context, permission)
            )

    def test_injected_policy_is_the_only_authority(self):
        class _RecordingPolicy:
            def __init__(self):
                self.seen = []

            def is_allowed(self, context, permission):
                self.seen.append((context.project_id, permission))
                return False

        policy = _RecordingPolicy()
        authorizer = EngineeringGatewayAuthorizer(
            policy=policy,
            grants=_StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_WRITE)}),
        )
        assert authorizer.allowed(_principal(), _contract()) is False
        assert policy.seen == [("project-1", Permission.FORM_READ)]


class TestGatewayEndToEndWithEngineeringAuthorizer:
    """The authorizer is exercised through the Gateway, not only in isolation."""

    def _gateway(self, grants: _StubGrants):
        conn = sqlite3.connect(":memory:")
        audit = SQLiteGatewayAuditSink(conn)
        audit.initialize()
        registry = CapabilityRegistry()
        seen: list[str] = []

        def executor(contract_def, principal, payload, idempotency_key):
            seen.append(contract_def.capability_id)
            return {"ok": True}

        registry.register(
            _contract(capability_id="form_read", permission=Permission.FORM_READ.value),
            executor,
        )
        registry.register(
            _contract(
                capability_id="form_publish",
                permission=Permission.FORM_PUBLISH.value,
                side_effect="write",
                approval_mode="human",
                service_binding="ai_action_runtime.propose:form_publish",
            ),
            executor,
        )
        gateway = UniversalCapabilityGateway(
            registry,
            authorizer=EngineeringGatewayAuthorizer(grants=grants),
            audit_sink=audit,
        )
        return gateway, audit, seen

    def test_discovery_lists_only_what_the_membership_row_allows(self):
        grants = _StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_READ)})
        gateway, _, _ = self._gateway(grants)
        discovered = gateway.discover(_principal(), host="mcp")
        assert [item["capability_id"] for item in discovered] == ["form_read"]

    def test_invocation_of_an_unauthorized_capability_is_refused_and_recorded(self):
        grants = _StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_READ)})
        gateway, audit, seen = self._gateway(grants)
        with pytest.raises(AIGatewayError) as excinfo:
            gateway.invoke(
                _principal(),
                capability_id="form_publish",
                version="1.0",
                payload={},
                host="mcp",
                idempotency_key="idem-1",
            )
        assert excinfo.value.code == "GATEWAY_PERMISSION_DENIED"
        assert seen == []
        events = audit.read_audit(
            tenant_id="tenant-1",
            organization_id=None,
            subject_id="user-1",
            capability_id="form_publish",
            project_id="project-1",
        )
        assert [event["event_type"] for event in events] == ["invocation_denied"]
        assert events[0]["metadata"] == {"reason": "permission_denied"}

    def test_membership_revocation_stops_a_previously_allowed_invocation(self):
        grants = _StubGrants({("tenant-1", "project-1", "user-1"): _grant(ACCESS_LEVEL_WRITE)})
        gateway, audit, seen = self._gateway(grants)
        result = gateway.invoke(
            _principal(),
            capability_id="form_read",
            version="1.0",
            payload={},
            host="mcp",
        )
        assert result == {"ok": True}
        assert seen == ["form_read"]
        grants.grants.clear()
        with pytest.raises(AIGatewayError) as excinfo:
            gateway.invoke(
                _principal(),
                capability_id="form_read",
                version="1.0",
                payload={},
                host="mcp",
            )
        assert excinfo.value.code == "GATEWAY_PERMISSION_DENIED"
        assert seen == ["form_read"]
        events = audit.read_audit(
            tenant_id="tenant-1",
            organization_id=None,
            subject_id="user-1",
            capability_id="form_read",
            project_id="project-1",
        )
        assert [event["event_type"] for event in events] == [
            "invocation_started",
            "invocation_succeeded",
            "invocation_denied",
        ]
