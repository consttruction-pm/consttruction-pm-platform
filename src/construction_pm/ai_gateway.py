"""Provider-neutral capability registry and invocation boundary for CUBI.

This is an internal application component, not a host-specific plugin. Authentication
and trusted project scope are resolved by the caller before constructing a principal.
Every discovery and invocation is authorized server-side; discovery never grants
permission. Canonical application services remain the source of business logic.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from typing import Callable, Mapping, Protocol


class AIGatewayError(ValueError):
    """Stable, non-sensitive gateway error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# Underscores are allowed because the Workstream A tool identifiers the Registry
# documents are ``form_create`` … ``form_report_provenance``, and an agent must see
# in ``tools/list`` exactly the identifier it is told to call. Nothing parses a
# capability id, only this grammar and equality against an entitlement list.
_CAPABILITY_ID = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_VERSION = re.compile(r"^[1-9][0-9]*\.[0-9]+(?:\.[0-9]+)?$")
_HOST = re.compile(r"^[a-z][a-z0-9-]{1,31}$")
_PERMISSION = re.compile(r"^[a-z][a-z0-9]*(?:[.:_-][a-z0-9]+)*$")


def _json_object(value: Mapping[str, object], code: str) -> dict[str, object]:
    if not isinstance(value, Mapping):
        raise AIGatewayError(code)
    try:
        encoded = json.dumps(dict(value), ensure_ascii=False, sort_keys=True, allow_nan=False)
        decoded = json.loads(encoded)
    except (TypeError, ValueError) as exc:
        raise AIGatewayError(code) from exc
    if not isinstance(decoded, dict):
        raise AIGatewayError(code)
    return decoded


def _validate_schema_node(schema: Mapping[str, object], *, code: str) -> None:
    allowed_types = {"string", "integer", "number", "boolean", "object", "array", "null"}
    if not isinstance(schema, Mapping) or schema.get("type") not in allowed_types:
        raise AIGatewayError(code)
    expected = schema["type"]
    if "enum" in schema and (
        not isinstance(schema["enum"], list) or not schema["enum"]
    ):
        raise AIGatewayError(code)
    if expected == "object":
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        if not isinstance(properties, Mapping) or not isinstance(required, list):
            raise AIGatewayError(code)
        if any(not isinstance(key, str) or key not in properties for key in required):
            raise AIGatewayError(code)
        if "additionalProperties" in schema and not isinstance(schema["additionalProperties"], bool):
            raise AIGatewayError(code)
        for name, child in properties.items():
            if not isinstance(name, str) or not isinstance(child, Mapping):
                raise AIGatewayError(code)
            _validate_schema_node(child, code=code)
    if expected == "array":
        items = schema.get("items")
        if not isinstance(items, Mapping):
            raise AIGatewayError(code)
        _validate_schema_node(items, code=code)
    for key in ("minLength", "maxLength", "minItems", "maxItems"):
        if key in schema and (
            isinstance(schema[key], bool) or not isinstance(schema[key], int) or schema[key] < 0
        ):
            raise AIGatewayError(code)
    for key in ("minimum", "maximum"):
        if key in schema and (
            isinstance(schema[key], bool) or not isinstance(schema[key], (int, float))
        ):
            raise AIGatewayError(code)
    if expected == "string" and (
        ("minItems" in schema) or ("maxItems" in schema) or
        ("minimum" in schema) or ("maximum" in schema)
    ):
        raise AIGatewayError(code)
    if expected == "array" and (
        ("minLength" in schema) or ("maxLength" in schema) or
        ("minimum" in schema) or ("maximum" in schema)
    ):
        raise AIGatewayError(code)
    if expected in {"integer", "number"} and (
        ("minLength" in schema) or ("maxLength" in schema) or
        ("minItems" in schema) or ("maxItems" in schema)
    ):
        raise AIGatewayError(code)
    if "minimum" in schema and "maximum" in schema and schema["minimum"] > schema["maximum"]:
        raise AIGatewayError(code)
    if "minLength" in schema and "maxLength" in schema and schema["minLength"] > schema["maxLength"]:
        raise AIGatewayError(code)
    if "minItems" in schema and "maxItems" in schema and schema["minItems"] > schema["maxItems"]:
        raise AIGatewayError(code)
    _json_object(schema, code)


def _validate_schema(schema: Mapping[str, object], *, code: str) -> None:
    if not isinstance(schema, Mapping) or schema.get("type") != "object":
        raise AIGatewayError(code)
    _validate_schema_node(schema, code=code)


def _validate_value(value: object, schema: Mapping[str, object] | None, *, code: str) -> None:
    if schema is None:  # no measured contract: neither promised nor enforced
        return
    expected = schema.get("type")
    if not isinstance(expected, str):
        raise AIGatewayError(code)
    matches = {
        "string": lambda v: isinstance(v, str),
        "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "boolean": lambda v: isinstance(v, bool),
        "object": lambda v: isinstance(v, Mapping),
        "array": lambda v: isinstance(v, list),
        "null": lambda v: v is None,
    }
    if expected not in matches or not matches[expected](value):
        raise AIGatewayError(code)
    if "enum" in schema and value not in schema["enum"]:
        raise AIGatewayError(code)
    if expected == "string":
        if "minLength" in schema and len(value) < schema["minLength"]:
            raise AIGatewayError(code)
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            raise AIGatewayError(code)
    if expected == "object":
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        if any(key not in value for key in required):
            raise AIGatewayError(code)
        if schema.get("additionalProperties", False) is False and any(
            key not in properties for key in value
        ):
            raise AIGatewayError(code)
        for key, child in properties.items():
            if key in value:
                _validate_value(value[key], child, code=code)
    if expected == "array":
        if "minItems" in schema and len(value) < schema["minItems"]:
            raise AIGatewayError(code)
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            raise AIGatewayError(code)
        item_schema = schema.get("items")
        if not isinstance(item_schema, Mapping):
            raise AIGatewayError(code)
        for item in value:
            _validate_value(item, item_schema, code=code)
    if expected in {"integer", "number"}:
        if "minimum" in schema and value < schema["minimum"]:
            raise AIGatewayError(code)
        if "maximum" in schema and value > schema["maximum"]:
            raise AIGatewayError(code)


@dataclass(frozen=True)
class GatewayPrincipal:
    """Trusted identity and scope created by CUBI's authenticated application layer."""

    subject_id: str
    tenant_id: str
    roles: tuple[str, ...]
    active_context: str = "personal"
    organization_id: str | None = None
    workspace_id: str | None = None
    project_id: str | None = None
    object_id: str | None = None
    revision_id: str | None = None
    # The stored account column, not a claim: ``pro_user`` / ``global_admin`` /
    # ``free_user``. The Engineering policy treats an empty value as a session
    # that predates the column and derives the type from the role tokens.
    account_type: str = ""

    def validate(self) -> None:
        for field in ("subject_id", "tenant_id"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise AIGatewayError("GATEWAY_PRINCIPAL_INVALID")
        if self.active_context not in {"personal", "organization"}:
            raise AIGatewayError("GATEWAY_ACTIVE_CONTEXT_INVALID")
        if self.active_context == "personal" and self.organization_id is not None:
            raise AIGatewayError("GATEWAY_ACTIVE_CONTEXT_MISMATCH")
        if self.active_context == "organization" and not self.organization_id:
            raise AIGatewayError("GATEWAY_ACTIVE_CONTEXT_MISMATCH")
        if not isinstance(self.roles, tuple) or not self.roles or any(
            not isinstance(role, str) or not role.strip() for role in self.roles
        ):
            raise AIGatewayError("GATEWAY_PRINCIPAL_INVALID")
        for field in ("organization_id", "workspace_id", "project_id", "object_id", "revision_id"):
            value = getattr(self, field)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise AIGatewayError("GATEWAY_PRINCIPAL_INVALID")


@dataclass(frozen=True)
class CapabilityContract:
    """Versioned, host-neutral contract bound to one canonical CUBI service."""

    capability_id: str
    version: str
    title: str
    description: str
    permission: str
    scope: str
    service_binding: str
    side_effect: str
    approval_mode: str
    idempotent: bool
    revision_required: bool
    input_schema: Mapping[str, object]
    #: What the capability answers with, or ``None`` when nothing has measured it. A contract is
    #: enforced on every result (``invoke`` validates against this), so a permissive placeholder is
    #: not a safe default: it promises the caller that any shape is correct. ``None`` is the honest
    #: state of an unmeasured id - the Gateway neither promises nor enforces, and the registry
    #: reports it as a gap rather than as a contract.
    output_schema: Mapping[str, object] | None = None
    supported_hosts: tuple[str, ...] = ("internal",)
    units: Mapping[str, str] | None = None
    date_semantics: str | None = None
    enabled: bool = True

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if not isinstance(self.capability_id, str) or not _CAPABILITY_ID.fullmatch(self.capability_id):
            raise AIGatewayError("GATEWAY_CAPABILITY_ID_INVALID")
        if not isinstance(self.version, str) or not _VERSION.fullmatch(self.version):
            raise AIGatewayError("GATEWAY_CAPABILITY_VERSION_INVALID")
        for field in ("title", "description", "permission", "scope", "service_binding"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip():
                raise AIGatewayError("GATEWAY_CAPABILITY_METADATA_INVALID")
        if not _PERMISSION.fullmatch(self.permission):
            raise AIGatewayError("GATEWAY_CAPABILITY_PERMISSION_INVALID")
        scope_parts = self.scope.split("/")
        allowed_scope_parts = ("tenant", "organization", "workspace", "project", "object", "revision")
        if (
            not scope_parts or scope_parts[0] != "tenant"
            or len(set(scope_parts)) != len(scope_parts)
            or any(part not in allowed_scope_parts for part in scope_parts)
            or [allowed_scope_parts.index(part) for part in scope_parts]
               != sorted(allowed_scope_parts.index(part) for part in scope_parts)
        ):
            raise AIGatewayError("GATEWAY_CAPABILITY_SCOPE_INVALID")
        if not isinstance(self.side_effect, str) or self.side_effect not in {"none", "write", "destructive"}:
            raise AIGatewayError("GATEWAY_CAPABILITY_SIDE_EFFECT_INVALID")
        if not isinstance(self.approval_mode, str) or self.approval_mode not in {"none", "human"}:
            raise AIGatewayError("GATEWAY_CAPABILITY_APPROVAL_INVALID")
        if self.side_effect == "destructive" and self.approval_mode != "human":
            raise AIGatewayError("GATEWAY_DESTRUCTIVE_ACTION_REQUIRES_APPROVAL")
        if self.side_effect == "write" and self.approval_mode != "human":
            raise AIGatewayError("GATEWAY_WRITE_ACTION_REQUIRES_APPROVAL")
        if self.side_effect != "none" and not self.service_binding.startswith(
            "ai_action_runtime.propose:"
        ):
            raise AIGatewayError("GATEWAY_WRITE_MUST_USE_APPROVAL_RUNTIME")
        if not isinstance(self.idempotent, bool) or not isinstance(self.revision_required, bool):
            raise AIGatewayError("GATEWAY_CAPABILITY_METADATA_INVALID")
        if not isinstance(self.enabled, bool):
            raise AIGatewayError("GATEWAY_CAPABILITY_METADATA_INVALID")
        if not isinstance(self.supported_hosts, tuple) or not self.supported_hosts:
            raise AIGatewayError("GATEWAY_CAPABILITY_HOSTS_INVALID")
        if any(not isinstance(host, str) or not _HOST.fullmatch(host) for host in self.supported_hosts):
            raise AIGatewayError("GATEWAY_CAPABILITY_HOSTS_INVALID")
        if len(set(self.supported_hosts)) != len(self.supported_hosts):
            raise AIGatewayError("GATEWAY_CAPABILITY_HOSTS_INVALID")
        _validate_schema(self.input_schema, code="GATEWAY_INPUT_SCHEMA_INVALID")
        if self.output_schema is not None:
            _validate_schema(self.output_schema, code="GATEWAY_OUTPUT_SCHEMA_INVALID")
        if self.units is not None:
            _json_object(self.units, "GATEWAY_UNITS_INVALID")
        if self.date_semantics is not None and (
            not isinstance(self.date_semantics, str) or not self.date_semantics.strip()
        ):
            raise AIGatewayError("GATEWAY_DATE_SEMANTICS_INVALID")

    @property
    def key(self) -> tuple[str, str]:
        return self.capability_id, self.version

    def public_contract(self) -> dict[str, object]:
        """Return discovery metadata only; never expose Python handlers or secrets."""
        return {
            "capability_id": self.capability_id,
            "version": self.version,
            "title": self.title,
            "description": self.description,
            "permission": self.permission,
            "scope": self.scope,
            "service_binding": self.service_binding,
            "side_effect": self.side_effect,
            "approval_mode": self.approval_mode,
            "idempotent": self.idempotent,
            "revision_required": self.revision_required,
            "input_schema": dict(self.input_schema),
            "output_schema": None if self.output_schema is None else dict(self.output_schema),
            "supported_hosts": list(self.supported_hosts),
            "units": None if self.units is None else dict(self.units),
            "date_semantics": self.date_semantics,
        }


class GatewayAuthorizer(Protocol):
    def allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool: ...


@dataclass(frozen=True)
class GatewayEntitlement:
    """Server-resolved plan and feature grants for one explicit active context."""

    subject_id: str
    tenant_id: str
    context: str
    plan: str
    status: str
    capability_ids: tuple[str, ...]

    def validate(self) -> None:
        for name, value in (
            ("subject_id", self.subject_id), ("tenant_id", self.tenant_id),
            ("context", self.context), ("plan", self.plan), ("status", self.status),
        ):
            if not isinstance(value, str) or not value.strip():
                raise AIGatewayError("GATEWAY_ENTITLEMENT_INVALID")
        if self.context not in {"personal", "organization"}:
            raise AIGatewayError("GATEWAY_ENTITLEMENT_INVALID")
        if self.plan not in {"free", "pro_monthly"}:
            raise AIGatewayError("GATEWAY_ENTITLEMENT_INVALID")
        if self.status not in {"active", "trial", "pending_payment", "past_due", "grace", "cancelled", "expired", "inactive"}:
            raise AIGatewayError("GATEWAY_ENTITLEMENT_INVALID")
        if not isinstance(self.capability_ids, tuple) or any(
            not isinstance(item, str) or not _CAPABILITY_ID.fullmatch(item)
            for item in self.capability_ids
        ):
            raise AIGatewayError("GATEWAY_ENTITLEMENT_INVALID")


class GatewayEntitlementResolver(Protocol):
    """Must resolve billing/feature grants from canonical CUBI services, never claims."""

    def resolve(self, principal: GatewayPrincipal) -> GatewayEntitlement | None: ...


class EntitlementScopedGatewayAuthorizer:
    """Compose plan/feature entitlement with the canonical context/role authorizer.

    This is an adapter boundary only. It deliberately has no local billing store,
    role map, trial inference, or quota counter. The injected resolver must be backed
    by authoritative CUBI entitlement services; quota enforcement remains mandatory
    inside canonical write services in the same transaction as their mutations.
    """

    def __init__(
        self, entitlement_resolver: GatewayEntitlementResolver,
        context_authorizer: GatewayAuthorizer,
    ) -> None:
        self.entitlement_resolver = entitlement_resolver
        self.context_authorizer = context_authorizer

    def allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        entitlement = self.entitlement_resolver.resolve(principal)
        if entitlement is None:
            return False
        entitlement.validate()
        if (
            entitlement.subject_id != principal.subject_id
            or entitlement.tenant_id != principal.tenant_id
            or entitlement.context != principal.active_context
            or entitlement.status not in {"active", "trial"}
            or contract.capability_id not in entitlement.capability_ids
        ):
            return False
        contract_is_organization_scoped = "organization" in contract.scope.split("/")
        if contract_is_organization_scoped != (principal.active_context == "organization"):
            return False
        if principal.active_context == "organization" and not principal.organization_id:
            return False
        if principal.active_context == "personal" and principal.organization_id is not None:
            return False
        return self.context_authorizer.allowed(principal, contract) is True


@dataclass(frozen=True)
class GatewayOrganizationMembership:
    """Trusted membership facts resolved from the canonical Enterprise domain."""

    tenant_id: str
    organization_id: str
    subject_id: str
    role: str
    membership_status: str
    organization_status: str
    project_ids: tuple[str, ...]

    def validate(self) -> None:
        for name, value in (
            ("tenant_id", self.tenant_id),
            ("organization_id", self.organization_id),
            ("subject_id", self.subject_id),
            ("role", self.role),
        ):
            if not isinstance(value, str) or not value.strip():
                raise AIGatewayError("GATEWAY_ORGANIZATION_MEMBERSHIP_INVALID")
        if self.membership_status not in {"active", "suspended", "removed"}:
            raise AIGatewayError("GATEWAY_ORGANIZATION_MEMBERSHIP_INVALID")
        if self.organization_status not in {"active", "suspended", "archived"}:
            raise AIGatewayError("GATEWAY_ORGANIZATION_MEMBERSHIP_INVALID")
        if not isinstance(self.project_ids, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.project_ids
        ):
            raise AIGatewayError("GATEWAY_ORGANIZATION_MEMBERSHIP_INVALID")


class GatewayOrganizationMembershipResolver(Protocol):
    def resolve(self, principal: GatewayPrincipal) -> GatewayOrganizationMembership | None: ...


class GatewayOrganizationRolePolicy(Protocol):
    def allows(self, role: str, permission: str) -> bool: ...


class OrganizationScopedGatewayAuthorizer:
    """Enforce active organization membership, explicit project scope and role grants.

    The resolver must read the canonical Enterprise organization source. The role
    policy is injected so the gateway does not invent or duplicate role mappings.
    Personal Engineering operations use a separate injected authorizer.
    """

    def __init__(
        self,
        membership_resolver: GatewayOrganizationMembershipResolver,
        role_policy: GatewayOrganizationRolePolicy,
        *,
        personal_authorizer: GatewayAuthorizer,
    ) -> None:
        self.membership_resolver = membership_resolver
        self.role_policy = role_policy
        self.personal_authorizer = personal_authorizer

    def allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        if "organization" not in contract.scope.split("/"):
            return principal.active_context == "personal" and self.personal_authorizer.allowed(principal, contract) is True
        if principal.active_context != "organization" or not principal.organization_id:
            return False
        membership = self.membership_resolver.resolve(principal)
        if membership is None:
            return False
        membership.validate()
        if (
            membership.tenant_id != principal.tenant_id
            or membership.organization_id != principal.organization_id
            or membership.subject_id != principal.subject_id
            or membership.membership_status != "active"
            or membership.organization_status != "active"
        ):
            return False
        if "project" in contract.scope.split("/") and (
            not principal.project_id or principal.project_id not in membership.project_ids
        ):
            return False
        return self.role_policy.allows(membership.role, contract.permission) is True


class GatewayAuditSink(Protocol):
    def record(
        self, *, principal: GatewayPrincipal, capability_id: str, version: str,
        event_type: str, metadata: Mapping[str, object],
    ) -> None: ...


CapabilityExecutor = Callable[
    [CapabilityContract, GatewayPrincipal, Mapping[str, object], str | None],
    Mapping[str, object],
]


class CapabilityRegistry:
    """Thread-safe in-process registry; durable publication is a later composition step."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._contracts: dict[tuple[str, str], CapabilityContract] = {}
        self._executors: dict[tuple[str, str], CapabilityExecutor] = {}

    def register(self, contract: CapabilityContract, executor: CapabilityExecutor) -> None:
        contract.validate()
        if not callable(executor):
            raise AIGatewayError("GATEWAY_EXECUTOR_REQUIRED")
        with self._lock:
            if contract.key in self._contracts:
                raise AIGatewayError("GATEWAY_DUPLICATE_CAPABILITY_VERSION")
            self._contracts[contract.key] = contract
            self._executors[contract.key] = executor

    def get(self, capability_id: str, version: str) -> CapabilityContract:
        with self._lock:
            contract = self._contracts.get((capability_id, version))
        if contract is None:
            raise AIGatewayError("GATEWAY_CAPABILITY_NOT_FOUND")
        return contract

    def snapshot(self) -> tuple[CapabilityContract, ...]:
        with self._lock:
            return tuple(
                self._contracts[key]
                for key in sorted(self._contracts)
            )

    def executor(self, key: tuple[str, str]) -> CapabilityExecutor:
        with self._lock:
            executor = self._executors.get(key)
        if executor is None:
            raise AIGatewayError("GATEWAY_EXECUTOR_NOT_FOUND")
        return executor


class GatewayInvocationJournal(Protocol):
    """Durable write idempotency journal sharing the caller's DB transaction."""

    def begin_invocation(
        self, principal: GatewayPrincipal, contract: CapabilityContract, *,
        idempotency_key: str, payload: Mapping[str, object],
    ) -> dict[str, object] | None: ...

    def complete_invocation(
        self, principal: GatewayPrincipal, contract: CapabilityContract, *,
        idempotency_key: str, response: Mapping[str, object],
    ) -> dict[str, object]: ...


class UniversalCapabilityGateway:
    """Dynamic discovery and invocation over canonical CUBI application services."""

    def __init__(
        self,
        registry: CapabilityRegistry,
        *,
        authorizer: GatewayAuthorizer,
        audit_sink: GatewayAuditSink,
        invocation_journal: GatewayInvocationJournal | None = None,
    ) -> None:
        self.registry = registry
        self.authorizer = authorizer
        self.audit_sink = audit_sink
        self.invocation_journal = invocation_journal

    def discover(
        self, principal: GatewayPrincipal, *, host: str, include_schemas: bool = True,
    ) -> tuple[dict[str, object], ...]:
        principal.validate()
        if not isinstance(host, str) or not _HOST.fullmatch(host):
            raise AIGatewayError("GATEWAY_HOST_INVALID")
        visible = []
        for contract in self.registry.snapshot():
            if not contract.enabled or host not in contract.supported_hosts:
                continue
            if not self._scope_available(principal, contract):
                continue
            if self._allowed(principal, contract):
                item = contract.public_contract()
                if not include_schemas:
                    item.pop("input_schema", None)
                    item.pop("output_schema", None)
                visible.append(item)
        return tuple(visible)

    def invoke(
        self, principal: GatewayPrincipal, *, host: str, capability_id: str,
        version: str, payload: Mapping[str, object], idempotency_key: str | None = None,
    ) -> dict[str, object]:
        principal.validate()
        if not isinstance(host, str) or not _HOST.fullmatch(host):
            raise AIGatewayError("GATEWAY_HOST_INVALID")
        contract = self.registry.get(capability_id, version)
        if not contract.enabled:
            raise AIGatewayError("GATEWAY_CAPABILITY_DISABLED")
        if not self._scope_available(principal, contract):
            raise AIGatewayError("GATEWAY_REQUIRED_SCOPE_MISSING")
        if host not in contract.supported_hosts:
            raise AIGatewayError("GATEWAY_HOST_NOT_SUPPORTED")
        if contract.revision_required and not principal.revision_id:
            raise AIGatewayError("GATEWAY_REVISION_REQUIRED")
        if contract.side_effect != "none" and (
            not isinstance(idempotency_key, str) or not idempotency_key.strip()
        ):
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_REQUIRED")
        if idempotency_key is not None and (
            not isinstance(idempotency_key, str) or len(idempotency_key) > 200
        ):
            raise AIGatewayError("GATEWAY_IDEMPOTENCY_KEY_INVALID")
        if not self._allowed(principal, contract):
            self._audit(principal, contract, "invocation_denied", {"reason": "permission_denied"})
            raise AIGatewayError("GATEWAY_PERMISSION_DENIED")
        clean_payload = _json_object(payload, "GATEWAY_INPUT_INVALID")
        _validate_value(clean_payload, contract.input_schema, code="GATEWAY_INPUT_INVALID")
        # Audit the attempt before crossing the canonical service boundary.
        replay: dict[str, object] | None = None
        if contract.side_effect != "none":
            if self.invocation_journal is None:
                raise AIGatewayError("GATEWAY_DURABLE_IDEMPOTENCY_UNAVAILABLE")
            replay = self.invocation_journal.begin_invocation(
                principal, contract, idempotency_key=idempotency_key,
                payload=clean_payload,
            )
            if replay is not None:
                _validate_value(replay, contract.output_schema, code="GATEWAY_OUTPUT_INVALID")
                self._audit(principal, contract, "invocation_replayed", {
                    "host": host, "idempotency_key_present": True,
                })
                return replay
        self._audit(principal, contract, "invocation_started", {
            "host": host, "side_effect": contract.side_effect,
            "idempotency_key_present": idempotency_key is not None,
        })
        try:
            result = self.registry.executor(contract.key)(
                contract, principal, clean_payload, idempotency_key
            )
            clean_result = _json_object(result, "GATEWAY_OUTPUT_INVALID")
            _validate_value(clean_result, contract.output_schema, code="GATEWAY_OUTPUT_INVALID")
            if contract.side_effect != "none":
                clean_result = self.invocation_journal.complete_invocation(
                    principal, contract, idempotency_key=idempotency_key,
                    response=clean_result,
                )
                _validate_value(clean_result, contract.output_schema, code="GATEWAY_OUTPUT_INVALID")
        except Exception as exc:
            self._audit(principal, contract, "invocation_failed", {
                "failure_type": type(exc).__name__,
            })
            if isinstance(exc, AIGatewayError):
                raise
            raise AIGatewayError("GATEWAY_EXECUTION_FAILED") from exc
        try:
            self._audit(principal, contract, "invocation_succeeded", {
                "output_keys": sorted(clean_result),
            })
        except Exception as exc:
            # The service may already have committed. Never claim success or retry
            # automatically when the audit confirmation itself is unavailable.
            raise AIGatewayError("GATEWAY_AUDIT_CONFIRMATION_UNCERTAIN") from exc
        return clean_result

    @staticmethod
    def _scope_available(principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        scope_values = {
            "tenant": principal.tenant_id,
            "organization": principal.organization_id,
            "workspace": principal.workspace_id,
            "project": principal.project_id,
            "object": principal.object_id,
            "revision": principal.revision_id,
        }
        return all(scope_values.get(part) for part in contract.scope.split("/"))

    def _allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        try:
            return self.authorizer.allowed(principal, contract) is True
        except Exception as exc:
            raise AIGatewayError("GATEWAY_AUTHORIZATION_UNAVAILABLE") from exc

    def _audit(
        self, principal: GatewayPrincipal, contract: CapabilityContract,
        event_type: str, metadata: Mapping[str, object],
    ) -> None:
        try:
            self.audit_sink.record(
                principal=principal, capability_id=contract.capability_id,
                version=contract.version, event_type=event_type, metadata=metadata,
            )
        except Exception as exc:
            raise AIGatewayError("GATEWAY_AUDIT_UNAVAILABLE") from exc
