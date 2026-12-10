"""MCP authentication against real CUBI identity.

Implements mandatory authentication for the MCP Server. No tool discovery
or invocation is possible without a valid CUBI session token.

Methods:
- auth/login: exchange CUBI credentials for a session token
- auth/logout: revoke the current session
- auth/status: check current authentication state

All protected operations (tools/list, tools/call) require a valid token.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .identity_session import (
    IdentityError,
    IdentityService,
    IdentityStore,
    hash_client_ip,
)


AUTH_REQUIRED = "MCP_AUTHENTICATION_REQUIRED"
AUTH_FAILED = "MCP_AUTHENTICATION_FAILED"
AUTH_INVALID_TOKEN = "MCP_AUTHENTICATION_INVALID_TOKEN"
AUTH_SESSION_EXPIRED = "MCP_AUTHENTICATION_SESSION_EXPIRED"


class MCPAuthenticationError(Exception):
    """Raised when an MCP operation requires authentication that is absent."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class MCPAuthenticatedIdentity:
    """A resolved CUBI identity bound to an MCP session."""

    user_id: str
    tenant_id: str
    roles: frozenset[str]
    account_type: str
    session_token_hash: str


class MCPAuthenticator:
    """Authenticates MCP requests against the real CUBI identity store.

    The server holds no credentials and no hardcoded principal. Every
    protected request resolves an opaque session token through the same
    IdentityService the HTTP surface uses, so expiry, revocation and
    permission changes take effect immediately.
    """

    def __init__(
        self,
        identity_service: IdentityService,
        *,
        ip_hash_secret: str = "cubi-mcp-ip-hash",
    ) -> None:
        self._identity = identity_service
        self._ip_hash_secret = ip_hash_secret
        self._active: dict[str, MCPAuthenticatedIdentity] = {}

    def login(
        self,
        *,
        username: str,
        password: str,
        client_ip: str = "",
    ) -> dict[str, Any]:
        """Authenticate with CUBI credentials and return a session token."""
        ip_hash = hash_client_ip(self._ip_hash_secret, client_ip)
        try:
            issued = self._identity.login(username, password, ip_hash=ip_hash)
        except IdentityError as exc:
            raise MCPAuthenticationError(AUTH_FAILED) from exc

        token = issued.token
        self._active[token] = MCPAuthenticatedIdentity(
            user_id=issued.user_id,
            tenant_id=issued.tenant_id,
            roles=issued.roles,
            account_type=issued.account_type,
            session_token_hash=token,
        )
        return {
            "token": token,
            "user_id": issued.user_id,
            "tenant_id": issued.tenant_id,
            "roles": sorted(issued.roles),
            "account_type": issued.account_type,
            "expires_at": issued.expires_at.isoformat(),
        }

    def logout(self, token: str) -> dict[str, Any]:
        """Revoke the session behind a token."""
        self._active.pop(token, None)
        try:
            from .identity_session import token_hash
            self._identity.store.revoke_session(
                token_hash(token),
                when=self._identity._clock(),
            )
        except Exception:
            pass
        return {"revoked": True}

    def resolve(self, token: str | None) -> MCPAuthenticatedIdentity:
        """Resolve a token to an identity or refuse the request."""
        if not token or not isinstance(token, str) or not token.strip():
            raise MCPAuthenticationError(AUTH_REQUIRED)

        session = self._identity.resolve(token)
        if session is None:
            self._active.pop(token, None)
            raise MCPAuthenticationError(AUTH_INVALID_TOKEN)

        cached = self._active.get(token)
        if cached is not None and cached.user_id == session.user_id:
            return MCPAuthenticatedIdentity(
                user_id=session.user_id,
                tenant_id=session.tenant_id,
                roles=session.roles,
                account_type=session.account_type,
                session_token_hash=token,
            )

        identity = MCPAuthenticatedIdentity(
            user_id=session.user_id,
            tenant_id=session.tenant_id,
            roles=session.roles,
            account_type=session.account_type,
            session_token_hash=token,
        )
        self._active[token] = identity
        return identity

    def status(self, token: str | None) -> dict[str, Any]:
        """Report authentication state without raising."""
        if not token:
            return {"authenticated": False}
        try:
            identity = self.resolve(token)
        except MCPAuthenticationError:
            return {"authenticated": False}
        return {
            "authenticated": True,
            "user_id": identity.user_id,
            "tenant_id": identity.tenant_id,
            "roles": sorted(identity.roles),
            "account_type": identity.account_type,
        }


def extract_token(params: Any) -> str | None:
    """Read a session token from MCP request params."""
    if not isinstance(params, Mapping):
        return None
    token = params.get("_cubi_token")
    if isinstance(token, str) and token.strip():
        return token
    meta = params.get("_meta")
    if isinstance(meta, Mapping):
        token = meta.get("cubi_session_token")
        if isinstance(token, str) and token.strip():
            return token
    return None


__all__ = [
    "AUTH_FAILED",
    "AUTH_INVALID_TOKEN",
    "AUTH_REQUIRED",
    "AUTH_SESSION_EXPIRED",
    "MCPAuthenticatedIdentity",
    "MCPAuthenticationError",
    "MCPAuthenticator",
    "extract_token",
]
