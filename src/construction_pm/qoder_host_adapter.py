"""Qoder host adapter for the CUBI Universal AI Gateway.

This module provides the connection boundary between Qoder and the CUBI Gateway.
It authenticates Qoder sessions, discovers available capabilities, and invokes
them through the Gateway's authorization and audit trail.

The adapter does NOT bypass Gateway controls. All discovery and invocation goes
through the same authorization, audit, and idempotency checks as any other host.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)


QODER_HOST_ID = "qoder"


class QoderHostAdapterError(ValueError):
    """Stable error code for Qoder host adapter failures."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class QoderSession:
    """Authenticated Qoder session with resolved principal.

    This is created by the application layer after verifying the Qoder OAuth
    token or API key. It carries the same identity the Gateway expects.
    """

    principal: GatewayPrincipal
    session_id: str

    def validate(self) -> None:
        self.principal.validate()
        if not isinstance(self.session_id, str) or not self.session_id.strip():
            raise QoderHostAdapterError("QODER_SESSION_ID_INVALID")


class QoderHostAdapter:
    """Host adapter connecting Qoder to the CUBI Universal AI Gateway.

    This adapter:
    1. Validates Qoder sessions and creates GatewayPrincipal
    2. Discovers capabilities with host="qoder"
    3. Invokes capabilities through the Gateway

    All operations go through the Gateway's authorization and audit trail.
    The adapter does not cache, bypass, or duplicate Gateway controls.
    """

    def __init__(
        self,
        gateway: UniversalCapabilityGateway,
    ) -> None:
        self.gateway = gateway

    def discover(
        self,
        session: QoderSession,
        *,
        include_schemas: bool = True,
    ) -> tuple[dict[str, object], ...]:
        """Discover capabilities available to this Qoder session.

        Returns capability contracts visible to the Qoder host, filtered by
        the session's principal scope and entitlements.
        """
        session.validate()
        try:
            return self.gateway.discover(
                session.principal,
                host=QODER_HOST_ID,
                include_schemas=include_schemas,
            )
        except AIGatewayError as exc:
            raise QoderHostAdapterError(f"QODER_DISCOVERY_FAILED:{exc.code}") from exc

    def invoke(
        self,
        session: QoderSession,
        *,
        capability_id: str,
        version: str,
        payload: Mapping[str, object],
        idempotency_key: str | None = None,
    ) -> dict[str, object]:
        """Invoke a capability through the Gateway.

        The invocation goes through the same authorization, audit, and
        idempotency checks as any other host. Write operations require
        an idempotency key.
        """
        session.validate()
        if not isinstance(capability_id, str) or not capability_id.strip():
            raise QoderHostAdapterError("QODER_CAPABILITY_ID_INVALID")
        if not isinstance(version, str) or not version.strip():
            raise QoderHostAdapterError("QODER_VERSION_INVALID")
        if not isinstance(payload, Mapping):
            raise QoderHostAdapterError("QODER_PAYLOAD_INVALID")

        try:
            return self.gateway.invoke(
                session.principal,
                host=QODER_HOST_ID,
                capability_id=capability_id,
                version=version,
                payload=payload,
                idempotency_key=idempotency_key,
            )
        except AIGatewayError as exc:
            raise QoderHostAdapterError(f"QODER_INVOCATION_FAILED:{exc.code}") from exc

    def get_capability(
        self,
        session: QoderSession,
        *,
        capability_id: str,
        version: str,
    ) -> CapabilityContract:
        """Get a specific capability contract by ID and version.

        This does not check authorization; use discover() or invoke() for
        authorized access.
        """
        session.validate()
        try:
            return self.gateway.registry.get(capability_id, version)
        except AIGatewayError as exc:
            raise QoderHostAdapterError(f"QODER_CAPABILITY_NOT_FOUND:{exc.code}") from exc


__all__ = [
    "QODER_HOST_ID",
    "QoderHostAdapter",
    "QoderHostAdapterError",
    "QoderSession",
]
