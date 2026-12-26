"""MCP authentication against real CUBI identity.

Implements mandatory authentication for the MCP Server. No tool discovery
or invocation is possible without a valid CUBI credential.

Two credential kinds are accepted:

- a CUBI session token from ``auth/login`` (the local stdio connector), and
- an OAuth 2.1 access token minted by the CUBI authorization server (§9), which
  carries the narrowed scope set the account approved on the consent screen.

Methods:
- auth/login: exchange CUBI credentials for a session token
- auth/logout: revoke the presented credential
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
from .oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    SCOPE_IDENTITY,
    SCOPE_PROJECT_SELECT,
    SCOPE_TOOLS_DISCOVER,
    SCOPE_TOOLS_INVOKE,
)


AUTH_REQUIRED = "MCP_AUTHENTICATION_REQUIRED"
AUTH_FAILED = "MCP_AUTHENTICATION_FAILED"
AUTH_INVALID_TOKEN = "MCP_AUTHENTICATION_INVALID_TOKEN"
AUTH_SESSION_EXPIRED = "MCP_AUTHENTICATION_SESSION_EXPIRED"
AUTH_BEARER_UNCONFIGURED = "MCP_AUTHENTICATION_BEARER_UNCONFIGURED"
AUTH_SCOPE_DENIED = "MCP_AUTHENTICATION_SCOPE_DENIED"


class MCPAuthenticationError(Exception):
    """Raised when an MCP operation requires authentication that is absent."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class MCPAuthenticatedIdentity:
    """A resolved CUBI identity bound to one MCP credential.

    ``scope_key`` is the in-process key the pinned project is stored under, so two
    connectors on one CUBI account never share a project selection. ``grant_id`` is the
    durable half of the same idea: the OAuth token family the bearer was minted into, which
    survives access-token rotation and refresh and is the unit revocation acts on. It is empty
    for a credential that has no OAuth family behind it - a session from ``auth/login``, which
    lives in one process for its whole life and is served by ``scope_key`` alone. A selection
    that must outlive a token therefore keys on ``grant_id``, never on ``scope_key``.

    ``scopes`` only means something for a bearer credential: a session obtained through
    ``auth/login`` carries the account's own authority and is never narrowed.
    """

    user_id: str
    tenant_id: str
    roles: frozenset[str]
    account_type: str
    scope_key: str
    scopes: tuple[str, ...] = ()
    bearer: bool = False
    grant_id: str = ""

    def has_scope(self, scope: str) -> bool:
        return not self.bearer or scope in self.scopes


class MCPAuthenticator:
    """Authenticates MCP requests against the real CUBI identity store.

    The server holds no credentials and no hardcoded principal. Every
    protected request resolves an opaque token through the same IdentityService
    the HTTP surface uses (and, for a bearer, through the OAuth authorization
    server), so expiry, logout, revocation and permission changes take effect
    immediately.
    """

    def __init__(
        self,
        identity_service: IdentityService,
        *,
        ip_hash_secret: str = "cubi-mcp-ip-hash",
        oauth_service: object | None = None,
    ) -> None:
        self._identity = identity_service
        self._ip_hash_secret = ip_hash_secret
        self._oauth = oauth_service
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
            scope_key=token,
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
        """Revoke the credential the caller presented."""
        self._active.pop(token, None)
        if token.startswith(ACCESS_TOKEN_PREFIX):
            # A connector may disconnect itself, but a bearer has no right to sign
            # the account out of CUBI, so only its own grant family ends here.
            if self._oauth is None:
                return {"revoked": False}
            return self._oauth.revoke_own_token(token)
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

        if token.startswith(ACCESS_TOKEN_PREFIX):
            return self._resolve_bearer(token)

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
                scope_key=token,
            )

        identity = MCPAuthenticatedIdentity(
            user_id=session.user_id,
            tenant_id=session.tenant_id,
            roles=session.roles,
            account_type=session.account_type,
            scope_key=token,
        )
        self._active[token] = identity
        return identity

    def _resolve_bearer(self, token: str) -> MCPAuthenticatedIdentity:
        """Resolve an OAuth access token against the live grant, with no cache.

        Nothing is remembered between calls: the account, its roles and the scope
        set are read on every request, so a role change or a revocation lands on
        the next invoke rather than at the end of a cached identity's life.
        """

        if self._oauth is None:
            raise MCPAuthenticationError(AUTH_BEARER_UNCONFIGURED)
        granted = self._oauth.resolve_access_token(token)
        if granted is None:
            raise MCPAuthenticationError(AUTH_INVALID_TOKEN)
        return MCPAuthenticatedIdentity(
            user_id=granted.user_id,
            tenant_id=granted.tenant_id,
            roles=granted.roles,
            account_type=granted.account_type,
            scope_key=granted.access_token_hash,
            scopes=tuple(granted.scopes),
            bearer=True,
            grant_id=granted.family_id,
        )

    def require_scope(self, identity: MCPAuthenticatedIdentity, scope: str) -> None:
        """Refuse an operation the connection was never granted."""
        if not identity.has_scope(scope):
            raise MCPAuthenticationError(AUTH_SCOPE_DENIED)

    def status(self, token: str | None) -> dict[str, Any]:
        """Report authentication state without raising."""
        if not token:
            return {"authenticated": False}
        try:
            identity = self.resolve(token)
        except MCPAuthenticationError:
            return {"authenticated": False}
        result: dict[str, Any] = {
            "authenticated": True,
            "via": "oauth_bearer" if identity.bearer else "cubi_session",
        }
        if identity.bearer:
            result["scopes"] = list(identity.scopes)
        if identity.has_scope(SCOPE_IDENTITY):
            result["user_id"] = identity.user_id
            result["tenant_id"] = identity.tenant_id
            result["roles"] = sorted(identity.roles)
            result["account_type"] = identity.account_type
        return result


def extract_token(params: Any) -> str | None:
    """Read a CUBI credential from MCP request params.

    A hosted transport that carries the credential in an ``Authorization`` header
    overwrites what it reads here, so a client cannot name someone else's token.
    """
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
    "AUTH_BEARER_UNCONFIGURED",
    "AUTH_FAILED",
    "AUTH_INVALID_TOKEN",
    "AUTH_REQUIRED",
    "AUTH_SCOPE_DENIED",
    "AUTH_SESSION_EXPIRED",
    "MCPAuthenticatedIdentity",
    "MCPAuthenticationError",
    "MCPAuthenticator",
    "SCOPE_IDENTITY",
    "SCOPE_PROJECT_SELECT",
    "SCOPE_TOOLS_DISCOVER",
    "SCOPE_TOOLS_INVOKE",
    "extract_token",
]

