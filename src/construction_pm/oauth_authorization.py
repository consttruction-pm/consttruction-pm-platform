"""OAuth 2.1 Authorization Code + PKCE with CUBI as the identity authority.

Owner decision: the Qoder -> CUBI connection is authenticated with OAuth 2.1
Authorization Code + PKCE, CUBI is the authority for identity and permissions,
and no anonymous or shared access is permitted. §9 adds the rules this module
implements: installing a plugin or starting an MCP server must never reach a CUBI
account, a wrong password must fail, an existing valid CUBI session may be reused
only after server-side validation, and expiry, logout, revocation and a change of
access must take effect.

Two properties carry those rules:

* an access token is bound to the CUBI *session row* that authorized it, so
  ``logout`` on the web surface ends the bearer token on its next use;
* identity, roles and account type are read from the *user row* at resolution
  time, never from a claim inside the token, so a permission change is felt
  immediately and a model or a Qoder prompt cannot forge a scope.

The Engineering permission model still decides every capability. An OAuth scope
here only gates the transport method that asks for it; it is deliberately not a
second authorization system (see :class:`construction_pm.gateway_engineering_authorization.EngineeringGatewayAuthorizer`).

Nothing in this module keeps a password. The authorization code, the access token
and the refresh token are opaque random strings; only their SHA-256 hash is
stored, the same rule :mod:`construction_pm.identity_session` applies to session
cookies.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Protocol, Sequence
from urllib.parse import urlencode, urlsplit

from .application.authorization import is_platform_owner
from .identity_session import IdentityError, IdentityService, token_hash


ISSUER_PATH = "/.well-known/oauth-authorization-server"
AUTHORIZATION_ENDPOINT = "/api/oauth/authorize"
TOKEN_ENDPOINT = "/api/oauth/token"
INTROSPECTION_ENDPOINT = "/api/oauth/introspect"
REVOCATION_ENDPOINT = "/api/oauth/revoke"
REGISTRATION_ENDPOINT = "/api/oauth/register"
# The administrator's half of §12. The refusal body on ``REGISTRATION_ENDPOINT`` has
# always said "register the connector as an administrator"; this is the route that
# makes that sentence true. It is not RFC 7591 - it answers to a live CUBI session held
# by the platform owner, it is deliberately absent from the discovery document, and it
# can only mint a client whose redirect URI is already on the allowlist below.
ADMIN_REGISTRATION_ENDPOINT = "/api/oauth/admin/register"
# Qoder's own loopback callback, read off the wire rather than guessed (see
# ``docs/integrations/qoder-plugin/QODER-CONNECTION.md`` item 14): path
# ``/oauth/callback`` on ``http://127.0.0.1``, and the port was the same - 52425 - in
# every sample taken across two connector rows and three attempts. An allowlist is the
# point: an administrator may name a connector, never redirect CUBI's login and consent
# pages to somebody else's host. ``OAuthClient.allows_dynamic_port`` already forgives a
# loopback port that moves, so a deployment that has to widen this changes one line.
OPERATOR_REDIRECT_ALLOWLIST = frozenset({"http://127.0.0.1:52425/oauth/callback"})
# An operator-chosen id has to survive the column, the audit trail and a URL, so it is
# pinned to a shape rather than to a length.
OPERATOR_CLIENT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
# The account owner's own surface: which connectors stand connected, and the one
# button that ends a connection. These answer to a CUBI session, never to a
# client credential, because disconnecting must not require the connector's
# agreement.
CONNECTIONS_ENDPOINT = "/api/oauth/connections"
GRANTS_ENDPOINT = "/api/oauth/grants"

# An issued credential is recognisable by its prefix alone, which keeps resolution
# unambiguous: a bearer string that does not carry the prefix is never treated as
# one, so a CUBI session cookie can not be replayed as an access token.
CODE_PREFIX = "cac_"
ACCESS_TOKEN_PREFIX = "coat_"
REFRESH_TOKEN_PREFIX = "cqrt_"
CLIENT_SECRET_PREFIX = "ocs_"

CODE_TTL = timedelta(minutes=5)
ACCESS_TOKEN_TTL = timedelta(minutes=15)
REFRESH_TOKEN_TTL = timedelta(days=30)

SUPPORTED_RESPONSE_TYPES = ("code",)
SUPPORTED_GRANT_TYPES = ("authorization_code", "refresh_token")
SUPPORTED_CHALLENGE_METHODS = ("S256",)
SUPPORTED_TOKEN_AUTH_METHODS = ("none", "client_secret_post")

# The transport methods an MCP client may ask for. Each one maps to a JSON-RPC
# method on the existing MCP surface; none of them widens what the Engineering
# policy allows inside an invoke.
SCOPE_IDENTITY = "cubi.identity"
SCOPE_TOOLS_DISCOVER = "cubi.tools.discover"
SCOPE_TOOLS_INVOKE = "cubi.tools.invoke"
SCOPE_PROJECT_SELECT = "cubi.project.select"
OAUTH_SCOPES = (
    SCOPE_IDENTITY,
    SCOPE_TOOLS_DISCOVER,
    SCOPE_TOOLS_INVOKE,
    SCOPE_PROJECT_SELECT,
)

SCOPE_DESCRIPTIONS_EN = {
    SCOPE_IDENTITY: "See which CUBI account this connection is",
    SCOPE_TOOLS_DISCOVER: "List the CUBI capabilities this account may see",
    SCOPE_TOOLS_INVOKE: "Run CUBI capabilities through the Gateway",
    SCOPE_PROJECT_SELECT: "Choose which CUBI project the connection works in",
}

_CLIENT_ID = re.compile(r"^[A-Za-z0-9_.-]{8,128}$")
_VERIFIER = re.compile(r"^[A-Za-z0-9\-._~]{43,128}$")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


class OAuthError(ValueError):
    """An RFC 6749 error code with the HTTP status this server answers with."""

    def __init__(self, code: str, *, description: str = "", status: int = 400) -> None:
        super().__init__(code)
        self.code = code
        self.description = description
        self.status = status

    def to_body(self) -> dict[str, str]:
        body = {"error": self.code}
        if self.description:
            body["error_description"] = self.description
        return body


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _new_credential(prefix: str, *, nbytes: int = 32) -> str:
    return f"{prefix}{secrets.token_urlsafe(nbytes).rstrip('=')}"


def hash_credential(value: str) -> str:
    """The only form an issued credential is ever stored in."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _b64url_sha256(value: str) -> str:
    return (
        base64.urlsafe_b64encode(hashlib.sha256(value.encode("ascii")).digest())
        .decode("ascii")
        .rstrip("=")
    )


def verify_pkce(verifier: str, challenge: str, method: str) -> bool:
    """PKCE S256 check (RFC 7636). ``plain`` is never accepted.

    OAuth 2.1 drops the ``plain`` transform outright, and a public client has no
    secret to protect, so the code challenge is the only thing binding the
    client that started the flow to the client that redeems the code.
    """

    if method not in SUPPORTED_CHALLENGE_METHODS:
        return False
    if not isinstance(verifier, str) or not _VERIFIER.fullmatch(verifier):
        return False
    if not isinstance(challenge, str) or not challenge:
        return False
    return hmac.compare_digest(_b64url_sha256(verifier), challenge)


def _normalize_scope(raw: object) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        parts = raw.split()
    elif isinstance(raw, Iterable):
        parts = [str(item) for item in raw]
    else:
        raise OAuthError("invalid_scope", description="Scope must be a string or a list")
    cleaned = tuple(dict.fromkeys(part.strip() for part in parts if part and part.strip()))
    unknown = [scope for scope in cleaned if scope not in OAUTH_SCOPES]
    if unknown:
        # An unknown scope is refused instead of dropped: silently narrowing what
        # the client asked for would produce a token that fails later, somewhere
        # with no explanation the user can act on.
        raise OAuthError(
            "invalid_scope",
            description="Unsupported scope: " + ", ".join(sorted(unknown)),
        )
    return cleaned


def _validate_uri(uri: str, *, field_name: str) -> str:
    if not isinstance(uri, str) or not uri or len(uri) > 2048:
        raise OAuthError("invalid_client", description=f"{field_name} is required")
    parts = urlsplit(uri)
    if not parts.scheme or not parts.netloc:
        raise OAuthError("invalid_client", description=f"{field_name} must be absolute")
    if parts.fragment:
        raise OAuthError("invalid_client", description=f"{field_name} must not carry a fragment")
    if uri != uri.strip():
        raise OAuthError("invalid_client", description=f"{field_name} has surrounding space")
    return uri


def _is_loopback(uri: str) -> bool:
    parts = urlsplit(uri)
    return parts.scheme == "http" and (parts.hostname or "") in _LOOPBACK_HOSTS


@dataclass(frozen=True)
class OAuthClient:
    """One registered connector. Qoder Desktop is a public (PKCE-only) client."""

    client_id: str
    client_name: str
    redirect_uris: tuple[str, ...]
    grant_types: tuple[str, ...] = SUPPORTED_GRANT_TYPES
    response_types: tuple[str, ...] = SUPPORTED_RESPONSE_TYPES
    scopes: tuple[str, ...] = OAUTH_SCOPES
    token_endpoint_auth_method: str = "none"
    confidential: bool = False
    created_at: str = ""
    revoked_at: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.client_id, str) or not _CLIENT_ID.fullmatch(self.client_id):
            raise OAuthError(
                "invalid_client",
                description="client_id must be 8-128 characters of [A-Za-z0-9._-]",
            )
        if not isinstance(self.client_name, str) or not self.client_name.strip():
            raise OAuthError("invalid_client", description="client_name is required")
        if not self.redirect_uris:
            raise OAuthError("invalid_client", description="at least one redirect_uri is required")
        for uri in self.redirect_uris:
            _validate_uri(uri, field_name="redirect_uri")
        if any(not isinstance(gt, str) or gt not in SUPPORTED_GRANT_TYPES for gt in self.grant_types):
            raise OAuthError("unsupported_grant_type", description="Unknown grant type")
        if any(rt not in SUPPORTED_RESPONSE_TYPES for rt in self.response_types):
            raise OAuthError("unsupported_response_type", description="Unknown response type")
        if not self.scopes or any(scope not in OAUTH_SCOPES for scope in self.scopes):
            raise OAuthError("invalid_scope", description="Client scopes must be known scopes")
        if self.token_endpoint_auth_method not in SUPPORTED_TOKEN_AUTH_METHODS:
            raise OAuthError(
                "invalid_client", description="Unsupported token_endpoint_auth_method"
            )
        if self.confidential != (self.token_endpoint_auth_method != "none"):
            raise OAuthError(
                "invalid_client",
                description="A confidential client is the only client with a secret",
            )

    @property
    def allows_dynamic_port(self) -> bool:
        """Whether an installed app may use any loopback port it is listening on."""

        return any(_is_loopback(uri) for uri in self.redirect_uris)


@dataclass(frozen=True)
class AuthorizationRequest:
    """One validated ``/authorize`` request, before the resource owner decides."""

    client: OAuthClient
    redirect_uri: str
    scopes: tuple[str, ...]
    state: str | None
    code_challenge: str
    code_challenge_method: str
    session_token_hash: str
    user: Any


@dataclass(frozen=True)
class AuthorizeOutcome:
    """Either a redirect the browser can follow, or a consent decision to render."""

    redirect_url: str | None = None
    consent: AuthorizationRequest | None = None


@dataclass(frozen=True)
class TokenSet:
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: str | None
    scope: tuple[str, ...]
    issued_at: str

    def to_body(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "access_token": self.access_token,
            "token_type": self.token_type,
            "expires_in": self.expires_in,
            "scope": " ".join(self.scope),
            "issued_at": self.issued_at,
        }
        if self.refresh_token:
            body["refresh_token"] = self.refresh_token
        return body


@dataclass(frozen=True)
class OAuthIdentity:
    """The account a bearer token resolves to, read live from the identity store.

    ``family_id`` is the OAuth token family this access token was minted into: stable across
    rotation and refresh, per consent, and the unit ``revoke_family`` acts on. A caller that has
    to remember something about the *grant* rather than the request uses it; a caller that must
    not let two credentials of one account share state uses ``access_token_hash`` instead.
    """

    user_id: str
    tenant_id: str
    roles: frozenset[str]
    account_type: str
    scopes: tuple[str, ...]
    client_id: str
    session_token_hash: str
    expires_at: datetime
    access_token_hash: str
    family_id: str = ""

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes


class OAuthGrantStore(Protocol):
    """Durable state for clients, codes, tokens and standing consent."""

    def initialize(self) -> None: ...

    def save_client(self, client: OAuthClient, *, secret_hash: str | None) -> None: ...

    def find_client(self, client_id: str) -> tuple[OAuthClient, str | None] | None: ...

    def save_code(
        self,
        *,
        code_hash: str,
        client_id: str,
        user_id: str,
        tenant_id: str,
        session_token_hash: str,
        scopes: Sequence[str],
        redirect_uri: str,
        code_challenge: str,
        code_challenge_method: str,
        issued_at: datetime,
        expires_at: datetime,
    ) -> None: ...

    def consume_code(self, *, code_hash: str, now: datetime) -> dict[str, Any] | None: ...

    def save_token(
        self,
        *,
        kind: str,
        token_hash_value: str,
        family_id: str,
        client_id: str,
        user_id: str,
        tenant_id: str,
        session_token_hash: str,
        scopes: Sequence[str],
        issued_at: datetime,
        expires_at: datetime,
        replaced_by: str | None = None,
    ) -> None: ...

    def find_token(self, *, kind: str, token_hash_value: str) -> dict[str, Any] | None: ...

    def revoke_family(self, *, family_id: str, now: datetime) -> int: ...

    def revoke_token(self, *, kind: str, token_hash_value: str, now: datetime) -> bool: ...

    def find_consent(
        self, *, user_id: str, client_id: str
    ) -> tuple[str, ...] | None: ...

    def save_consent(
        self, *, user_id: str, client_id: str, scopes: Sequence[str], granted_at: datetime
    ) -> None: ...

    def revoke_consent(self, *, user_id: str, client_id: str, now: datetime) -> bool: ...

    def revoke_tokens_for_grant(
        self, *, user_id: str, client_id: str, now: datetime
    ) -> int: ...

    def list_consent(self, *, user_id: str) -> tuple[dict[str, Any], ...]: ...


class OAuthAuthorizationService:
    """Authorization Code + PKCE over the real CUBI identity."""

    def __init__(
        self,
        store: OAuthGrantStore,
        identity: IdentityService,
        *,
        issuer: str,
        clock: Any = None,
        code_ttl: timedelta = CODE_TTL,
        access_ttl: timedelta = ACCESS_TOKEN_TTL,
        refresh_ttl: timedelta = REFRESH_TOKEN_TTL,
    ) -> None:
        self._store = store
        self._identity = identity
        self._issuer = issuer.rstrip("/")
        self._clock = clock
        self._code_ttl = code_ttl
        self._access_ttl = access_ttl
        self._refresh_ttl = refresh_ttl

    # -- infrastructure ---------------------------------------------------
    @property
    def store(self) -> OAuthGrantStore:
        return self._store

    def _now(self) -> datetime:
        raw = self._clock() if callable(self._clock) else datetime.now(timezone.utc)
        return _as_utc(raw)

    @property
    def issuer(self) -> str:
        """The public origin this server issues against, without a trailing slash.

        The MCP transport needs it to name itself as a protected resource: an RFC 9728
        document and a bearer challenge both carry absolute URLs, and a deployment that
        composes the authorization server already knows its own origin.
        """

        return self._issuer

    def metadata(self, *, allow_dynamic_registration: bool = False) -> dict[str, Any]:
        """Authorization server metadata, per RFC 8414.

        Discovery is what lets an MCP client in Qoder start the flow with no
        manually typed endpoints; it advertises only what this server accepts.

        That second sentence used to be a promise the code did not keep. The document
        named ``registration_endpoint`` unconditionally while the mounted surface
        refused every ``POST`` to it with 403, so a connector that believed the
        discovery answer spent a registration round trip that was always going to
        fail, and the failure looked like a policy of the authorization server rather
        than like a deployment that never intended to operate RFC 7591. The object
        that knows the deployment's policy is ``OAuthHttpRoutes`` - it is the surface
        the ``CUBI_OAUTH_DYNAMIC_REGISTRATION`` switch is read for - so it passes the
        answer down and the member appears only while registration is genuinely open.
        Nothing else about the document changes with the switch: an operator-registered
        connector (``register_client`` with a fixed ``client_id``) authorizes against
        the same endpoints either way.
        """

        return {
            "issuer": self._issuer,
            "authorization_endpoint": f"{self._issuer}{AUTHORIZATION_ENDPOINT}",
            "token_endpoint": f"{self._issuer}{TOKEN_ENDPOINT}",
            "introspection_endpoint": f"{self._issuer}{INTROSPECTION_ENDPOINT}",
            "revocation_endpoint": f"{self._issuer}{REVOCATION_ENDPOINT}",
            **({"registration_endpoint": f"{self._issuer}{REGISTRATION_ENDPOINT}"}
               if allow_dynamic_registration else {}),
            "response_types_supported": list(SUPPORTED_RESPONSE_TYPES),
            "grant_types_supported": list(SUPPORTED_GRANT_TYPES),
            "code_challenge_methods_supported": list(SUPPORTED_CHALLENGE_METHODS),
            "token_endpoint_auth_methods_supported": list(SUPPORTED_TOKEN_AUTH_METHODS),
            "scopes_supported": list(OAUTH_SCOPES),
            # Same reason as the protection document: the repository's connection note is
            # not a route the deployment serves, so the document names the integrations
            # page the marketing site ships. ``tests/test_mcp_http_production_web.py``
            # resolves both documents against ``apps/web/public``.
            "service_documentation": f"{self._issuer}/integrations/",
            "response_modes_supported": ["query"],
            "error_codes_supported": [
                "invalid_request",
                "invalid_client",
                "invalid_grant",
                "invalid_scope",
                "unauthorized_client",
                "unsupported_grant_type",
                "unsupported_response_type",
            ],
        }

    # -- clients ----------------------------------------------------------
    def register_client(
        self,
        *,
        client_name: str,
        redirect_uris: Sequence[str],
        scopes: object = None,
        grant_types: Sequence[str] = SUPPORTED_GRANT_TYPES,
        public: bool = True,
        client_id: str | None = None,
    ) -> tuple[OAuthClient, str | None]:
        """Register one connector; a confidential client gets a printable secret once."""

        cleaned = tuple(dict.fromkeys(str(uri) for uri in redirect_uris if str(uri).strip()))
        granted = _normalize_scope(scopes) or OAUTH_SCOPES
        client = OAuthClient(
            client_id=client_id or f"cubi-client-{secrets.token_hex(8)}",
            client_name=str(client_name).strip(),
            redirect_uris=cleaned,
            grant_types=tuple(grant_types),
            scopes=granted,
            token_endpoint_auth_method="none" if public else "client_secret_post",
            confidential=not public,
            created_at=self._now().isoformat(),
        )
        secret = None
        secret_hash = None
        if client.confidential:
            secret = _new_credential(CLIENT_SECRET_PREFIX)
            secret_hash = hash_credential(secret)
        self._store.save_client(client, secret_hash=secret_hash)
        return client, secret

    def register_operator_client(
        self,
        *,
        session_token: str | None,
        client_name: str,
        redirect_uris: Sequence[str],
        client_id: str | None = None,
        scopes: object = None,
    ) -> OAuthClient:
        """Register one connector as the platform owner, under a fixed public identity.

        This is the path §12's refusal points at, and the invariant lives here rather
        than in the HTTP layer so that any future surface - a CLI, an operator page -
        inherits the same three guarantees instead of re-deciding them:

        * authority comes from a *live CUBI session* held by the platform owner, read
          from the user row, never from a claim or a token an operator pasted;
        * the redirect set is closed: every URI must already be on
          :data:`OPERATOR_REDIRECT_ALLOWLIST`, so registering a connector cannot turn
          CUBI's own login and consent pages into an open redirect;
        * the client is public, so no secret is minted, returned, hashed or stored. The
          PKCE pair is the whole authentication, which is what RFC 8252 asks of a
          native application on the same machine as the browser.

        Grants stay ``authorization_code`` + ``refresh_token`` because those are the two
        this server implements (:data:`SUPPORTED_GRANT_TYPES`); a caller cannot widen
        them here.

        A caller may pin ``client_id``, and that is the point of the route: Qoder mints a
        different registered client on every authorization attempt (item 14), so an operator
        who wants one stable connector identity has to name it once and reuse it. A pinned id
        that already exists is refused by the store's own ``invalid_client`` rather than
        quietly updated, because widening a live client's redirect set is a different decision
        from creating one.
        """

        user = self._require_live_session(session_token)
        if not is_platform_owner(frozenset(user.roles)):
            raise OAuthError(
                "access_denied",
                description="A CUBI platform owner session is required",
                status=403,
            )
        wanted = tuple(dict.fromkeys(str(uri).strip() for uri in redirect_uris if str(uri).strip()))
        if not wanted:
            raise OAuthError(
                "invalid_request", description="redirect_uris is required"
            )
        outside = [uri for uri in wanted if uri not in OPERATOR_REDIRECT_ALLOWLIST]
        if outside:
            # Both halves are named, the way ``Unknown scope:`` names its offenders: an
            # operator who sent four URIs needs to know which one was rejected, and the
            # permitted list is what they have to change it to. The values are the
            # caller's own, bounded by the transport, and the answer is a refusal body.
            raise OAuthError(
                "invalid_request",
                description=(
                    "redirect_uri is not on the operator allowlist: "
                    + ", ".join(outside)
                    + "; permitted values are "
                    + ", ".join(sorted(OPERATOR_REDIRECT_ALLOWLIST))
                ),
                status=400,
            )
        if client_id is not None and str(client_id).strip():
            pinned = str(client_id).strip()
            if not OPERATOR_CLIENT_ID_PATTERN.match(pinned):
                raise OAuthError(
                    "invalid_request",
                    description="client_id must be lower-case and match [a-z0-9][a-z0-9._-]{2,127}",
                )
        else:
            pinned = None
        granted = _normalize_scope(scopes) or OAUTH_SCOPES
        unknown = [scope for scope in granted if scope not in OAUTH_SCOPES]
        if unknown:
            raise OAuthError(
                "invalid_scope",
                description="Unknown scope: " + ", ".join(unknown),
            )
        client, secret = self.register_client(
            client_name=str(client_name).strip()[:120] or "CUBI connector",
            redirect_uris=wanted,
            scopes=granted,
            grant_types=SUPPORTED_GRANT_TYPES,
            public=True,
            client_id=pinned,
        )
        # ``register_client`` mints a secret only for a confidential client. Checked
        # rather than asserted, because an ``-O`` run must not be able to turn a public
        # connector registration into a credential-bearing one.
        if secret is not None:  # pragma: no cover - public=True cannot mint one
            raise OAuthError(
                "server_error",
                description="Operator registration refused to stay public",
                status=500,
            )
        return client

    def _load_client(self, client_id: object) -> OAuthClient:
        if not isinstance(client_id, str) or not client_id.strip():
            raise OAuthError("invalid_client", description="client_id is required")
        found = self._store.find_client(client_id.strip())
        if found is None:
            # An id that was never registered is refused with the generic code, so
            # this endpoint never confirms which connector ids exist.
            raise OAuthError("invalid_client", description="Unknown client")
        client, _secret_hash = found
        if client.revoked_at is not None:
            # A connector an account owner or an admin switched off is a different
            # refusal: the id is real, and its standing is not.
            raise OAuthError("unauthorized_client", description="Client revoked")
        return client

    def _authenticate(self, client: OAuthClient, *, client_secret: object) -> None:
        if not client.confidential:
            # A public client has no secret to check; PKCE is its proof of
            # possession, which is exactly why the challenge is mandatory.
            return
        found = self._store.find_client(client.client_id)
        expected = (found or (None, None))[1]
        if not expected or not isinstance(client_secret, str) or not client_secret:
            raise OAuthError("invalid_client", description="Client authentication failed")
        if not hmac.compare_digest(hash_credential(client_secret), expected):
            raise OAuthError("invalid_client", description="Client authentication failed")

    # -- authorization ----------------------------------------------------
    def authorize(
        self,
        *,
        session_token: str | None,
        client_id: object = None,
        redirect_uri: object = None,
        response_type: object = None,
        scope: object = None,
        state: object = None,
        code_challenge: object = None,
        code_challenge_method: object = None,
        consent: object = None,
    ) -> AuthorizeOutcome:
        """Validate the request, then either redirect or ask the user to decide.

        A request that fails validation never redirects, so an unregistered
        ``redirect_uri`` cannot be used to fish a code into a foreign endpoint.
        """

        request = self._validate_authorize(
            session_token=session_token,
            client_id=client_id,
            redirect_uri=redirect_uri,
            response_type=response_type,
            scope=scope,
            state=state,
            code_challenge=code_challenge,
            code_challenge_method=code_challenge_method,
        )
        standing = self._store.find_consent(
            user_id=request.user.user_id, client_id=request.client.client_id
        )
        if standing is not None and set(request.scopes).issubset(set(standing)):
            return AuthorizeOutcome(redirect_url=self._issue_code(request))
        if consent is None:
            return AuthorizeOutcome(consent=request)
        decision = str(consent).strip().lower()
        if decision in {"deny", "reject", "cancel"}:
            raise OAuthError(
                "access_denied",
                description="The account owner declined this connection",
                status=403,
            )
        if decision not in {"allow", "approve"}:
            raise OAuthError("invalid_request", description="consent must be allow or deny")
        self._store.save_consent(
            user_id=request.user.user_id,
            client_id=request.client.client_id,
            scopes=request.scopes,
            granted_at=self._now(),
        )
        return AuthorizeOutcome(redirect_url=self._issue_code(request))

    def _validate_authorize(
        self,
        *,
        session_token: str | None,
        client_id: object,
        redirect_uri: object,
        response_type: object,
        scope: object,
        state: object,
        code_challenge: object,
        code_challenge_method: object,
    ) -> AuthorizationRequest:
        client = self._load_client(client_id)
        if response_type not in SUPPORTED_RESPONSE_TYPES:
            raise OAuthError("unsupported_response_type")
        requested = _normalize_scope(scope)
        if not requested:
            raise OAuthError("invalid_scope", description="At least one scope is required")
        outside = sorted(set(requested) - set(client.scopes))
        if outside:
            # The client cannot ask for more than it was registered for.
            raise OAuthError("invalid_scope", description="Scope outside the client registration")
        uri = _validate_uri(str(redirect_uri or ""), field_name="redirect_uri")
        self._match_redirect_uri(client, uri)
        if not isinstance(code_challenge, str) or not code_challenge.strip():
            raise OAuthError(
                "invalid_request", description="code_challenge is required (PKCE is mandatory)"
            )
        # RFC 7636 defines the method as a case-sensitive token; only the exact
        # ``S256`` spelling is accepted, so a sloppy client fails here instead of
        # silently falling back to a weaker transform.
        method = str(code_challenge_method or "S256")
        if method not in SUPPORTED_CHALLENGE_METHODS:
            raise OAuthError(
                "invalid_request", description="Only the S256 code challenge is supported"
            )
        user = self._require_live_session(session_token)
        if not user.active:
            raise OAuthError("invalid_grant", description="Account disabled")
        return AuthorizationRequest(
            client=client,
            redirect_uri=uri,
            scopes=requested,
            state=(str(state) if isinstance(state, str) and state else None),
            code_challenge=code_challenge.strip(),
            code_challenge_method=method,
            session_token_hash=token_hash(str(session_token)),
            user=user,
        )

    def _match_redirect_uri(self, client: OAuthClient, uri: str) -> None:
        if uri in client.redirect_uris:
            return
        # RFC 8252: an installed app listens on a random loopback port, so a
        # registered loopback redirect matches on everything except the port.
        # Anything else must match character for character.
        if not client.allows_dynamic_port or not _is_loopback(uri):
            raise OAuthError("invalid_client", description="redirect_uri is not registered")
        parts = urlsplit(uri)
        for registered in client.redirect_uris:
            if not _is_loopback(registered):
                continue
            base = urlsplit(registered)
            if (
                base.hostname == parts.hostname
                and base.path == parts.path
                and base.query == parts.query
            ):
                return
        raise OAuthError("invalid_client", description="redirect_uri is not registered")

    def _require_live_session(self, session_token: str | None) -> Any:
        """Return the live identity user behind a CUBI session, or refuse.

        §9 step 5: an existing session may be reused, but only after this
        server-side check; a session that expired or was logged out never
        authorizes a connection.
        """

        if not isinstance(session_token, str) or not session_token.strip():
            raise OAuthError(
                "login_required", description="A CUBI session is required", status=401
            )
        try:
            stored = self._identity.store.load_session(
                token_hash(session_token), now=self._now()
            )
        except IdentityError as exc:
            raise OAuthError("invalid_grant", description="Session unreadable") from exc
        if stored is None:
            raise OAuthError("login_required", description="No such CUBI session", status=401)
        if stored.revoked_at is not None or self._now() >= stored.expires_at:
            self._identity.store.revoke_session(stored.token_hash, when=self._now())
            raise OAuthError("login_required", description="Session ended", status=401)
        user = self._identity.store.find_user_by_id(stored.user_id)
        if user is None or not user.active:
            raise OAuthError("invalid_grant", description="Account unavailable")
        return user

    def _issue_code(self, request: AuthorizationRequest) -> str:
        now = self._now()
        code = _new_credential(CODE_PREFIX)
        self._store.save_code(
            code_hash=hash_credential(code),
            client_id=request.client.client_id,
            user_id=request.user.user_id,
            tenant_id=request.user.tenant_id,
            session_token_hash=request.session_token_hash,
            scopes=request.scopes,
            redirect_uri=request.redirect_uri,
            code_challenge=request.code_challenge,
            code_challenge_method=request.code_challenge_method,
            issued_at=now,
            expires_at=now + self._code_ttl,
        )
        query: dict[str, str] = {"code": code}
        if request.state:
            query["state"] = request.state
        separator = "&" if "?" in request.redirect_uri else "?"
        return f"{request.redirect_uri}{separator}{urlencode(query)}"

    # -- token ------------------------------------------------------------
    def exchange_code(
        self,
        *,
        client_id: object,
        code: object,
        redirect_uri: object,
        code_verifier: object,
        client_secret: object = None,
    ) -> TokenSet:
        client = self._load_client(str(client_id) if client_id else "")
        if "authorization_code" not in client.grant_types:
            raise OAuthError("unauthorized_client", description="Client may not redeem codes")
        self._authenticate(client, client_secret=client_secret)
        if not isinstance(code, str) or not code.startswith(CODE_PREFIX):
            raise OAuthError("invalid_grant", description="Authorization code is not valid")
        if not isinstance(redirect_uri, str) or not redirect_uri:
            raise OAuthError("invalid_request", description="redirect_uri is required")
        row = self._store.consume_code(
            code_hash=hash_credential(code), now=self._now()
        )
        if row is None:
            # Unknown, already used, or expired all answer the same way, and a
            # replayed code revokes the whole family so a leaked code cannot be
            # raced by the real client.
            raise OAuthError("invalid_grant", description="Authorization code rejected")
        if row["client_id"] != client.client_id:
            raise OAuthError("invalid_grant", description="Code was issued to another client")
        if row["redirect_uri"] != redirect_uri:
            raise OAuthError("invalid_grant", description="redirect_uri does not match the code")
        if not verify_pkce(
            str(code_verifier or ""), str(row["code_challenge"]), str(row["code_challenge_method"])
        ):
            raise OAuthError("invalid_grant", description="PKCE verification failed")
        self._require_session_still_live(row["session_token_hash"])
        scopes = tuple(row["scopes"])
        now = self._now()
        return self._mint(
            client=client,
            user_id=str(row["user_id"]),
            tenant_id=str(row["tenant_id"]),
            session_token_hash=str(row["session_token_hash"]),
            scopes=scopes,
            now=now,
            family_id=None,
            rotate_refresh=False,
            previous_refresh_hash=None,
        )

    def refresh(
        self,
        *,
        client_id: object,
        refresh_token: object,
        scope: object = None,
        client_secret: object = None,
    ) -> TokenSet:
        client = self._load_client(str(client_id) if client_id else "")
        if "refresh_token" not in client.grant_types:
            raise OAuthError("unauthorized_client", description="Client may not refresh")
        self._authenticate(client, client_secret=client_secret)
        if not isinstance(refresh_token, str) or not refresh_token.startswith(
            REFRESH_TOKEN_PREFIX
        ):
            raise OAuthError("invalid_grant", description="Refresh token is not valid")
        row = self._store.find_token(
            kind="refresh", token_hash_value=hash_credential(refresh_token)
        )
        if row is None or row["client_id"] != client.client_id:
            raise OAuthError("invalid_grant", description="Refresh token rejected")
        if row["revoked_at"] is not None:
            # A revoked row being presented means the family is compromised.
            self._store.revoke_family(family_id=row["family_id"], now=self._now())
            raise OAuthError("invalid_grant", description="Refresh token revoked")
        if _as_utc(row["expires_at"]) <= self._now():
            raise OAuthError("invalid_grant", description="Refresh token expired")
        self._require_session_still_live(row["session_token_hash"])
        scopes = tuple(row["scopes"])
        if scope is not None:
            narrowing = _normalize_scope(scope)
            if not narrowing or not set(narrowing).issubset(set(scopes)):
                raise OAuthError("invalid_scope", description="Refresh may only narrow scopes")
            scopes = narrowing
        now = self._now()
        # Rotation is not optional: the presented refresh token dies with this call.
        return self._mint(
            client=client,
            user_id=str(row["user_id"]),
            tenant_id=str(row["tenant_id"]),
            session_token_hash=str(row["session_token_hash"]),
            scopes=scopes,
            now=now,
            family_id=str(row["family_id"]),
            rotate_refresh=True,
            previous_refresh_hash=str(row["token_hash"]),
        )

    def _mint(
        self,
        *,
        client: OAuthClient,
        user_id: str,
        tenant_id: str,
        session_token_hash: str,
        scopes: tuple[str, ...],
        now: datetime,
        family_id: str | None,
        rotate_refresh: bool,
        previous_refresh_hash: str | None,
    ) -> TokenSet:
        family = family_id or f"cubi-oauth-{secrets.token_hex(8)}"
        access = _new_credential(ACCESS_TOKEN_PREFIX)
        refresh_new = _new_credential(REFRESH_TOKEN_PREFIX)
        access_expiry = now + self._access_ttl
        refresh_expiry = now + self._refresh_ttl
        self._store.save_token(
            kind="access",
            token_hash_value=hash_credential(access),
            family_id=family,
            client_id=client.client_id,
            user_id=user_id,
            tenant_id=tenant_id,
            session_token_hash=session_token_hash,
            scopes=scopes,
            issued_at=now,
            expires_at=access_expiry,
        )
        self._store.save_token(
            kind="refresh",
            token_hash_value=hash_credential(refresh_new),
            family_id=family,
            client_id=client.client_id,
            user_id=user_id,
            tenant_id=tenant_id,
            session_token_hash=session_token_hash,
            scopes=scopes,
            issued_at=now,
            expires_at=refresh_expiry,
        )
        if rotate_refresh and previous_refresh_hash:
            self._store.revoke_token(
                kind="refresh", token_hash_value=previous_refresh_hash, now=now
            )
        return TokenSet(
            access_token=access,
            token_type="Bearer",
            expires_in=max(0, int((access_expiry - now).total_seconds())),
            refresh_token=refresh_new,
            scope=scopes,
            issued_at=now.isoformat(),
        )

    def _require_session_still_live(self, session_token_hash: str) -> None:
        """CUBI logout ends the bearer credential it authorized."""

        stored = self._identity.store.load_session(session_token_hash, now=self._now())
        if stored is None or stored.revoked_at is not None or self._now() >= stored.expires_at:
            raise OAuthError(
                "invalid_grant", description="The CUBI session behind this grant has ended"
            )

    # -- bearer resolution ------------------------------------------------
    def resolve_access_token(self, token: object) -> OAuthIdentity | None:
        """Resolve a bearer token to the live account, or ``None``.

        Roles and account type come from the identity store on this call, and an
        inactive, revoked, expired or logged-out credential resolves to nothing.
        """

        if not isinstance(token, str) or not token.startswith(ACCESS_TOKEN_PREFIX):
            return None
        row = self._store.find_token(kind="access", token_hash_value=hash_credential(token))
        if row is None:
            return None
        now = self._now()
        if row["revoked_at"] is not None or _as_utc(row["expires_at"]) <= now:
            return None
        stored = self._identity.store.load_session(str(row["session_token_hash"]), now=now)
        if stored is None or stored.revoked_at is not None or now >= stored.expires_at:
            # The session behind this token is gone; take the whole family with it
            # so the trail records the cut instead of leaving live rows behind.
            self._store.revoke_family(family_id=str(row["family_id"]), now=now)
            return None
        user = self._identity.store.find_user_by_id(str(row["user_id"]))
        if user is None or not user.active:
            self._store.revoke_family(family_id=str(row["family_id"]), now=now)
            return None
        return OAuthIdentity(
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            roles=frozenset(user.roles),
            account_type=user.effective_account_type,
            scopes=tuple(row["scopes"]),
            client_id=str(row["client_id"]),
            session_token_hash=str(row["session_token_hash"]),
            expires_at=_as_utc(row["expires_at"]),
            access_token_hash=str(row["token_hash"]),
            family_id=str(row["family_id"]),
        )

    def introspect(self, *, client_id: object, token: object, client_secret: object = None) -> dict:
        """RFC 7662 introspection, for a confidential client checking a token."""

        client = self._load_client(str(client_id) if client_id else "")
        if not client.confidential:
            raise OAuthError(
                "unauthorized_client", description="Only a confidential client may introspect"
            )
        self._authenticate(client, client_secret=client_secret)
        identity = self.resolve_access_token(token)
        if identity is None:
            return {"active": False}
        return {
            "active": True,
            "sub": identity.user_id,
            "client_id": identity.client_id,
            "scope": " ".join(identity.scopes),
            "tenant_id": identity.tenant_id,
            "token_type": "Bearer",
            "exp": int(identity.expires_at.timestamp()),
            "iss": self._issuer,
        }

    # -- revocation -------------------------------------------------------
    def revoke(
        self,
        *,
        client_id: object = None,
        token: object,
        client_secret: object = None,
        session_token: str | None = None,
    ) -> dict[str, bool]:
        """RFC 7009: always answers success, and kills the whole grant family.

        The resource owner may call this with their CUBI session instead of a
        client credential, which is what the CUBI "disconnect this connector"
        surface uses.
        """

        actor: OAuthClient | None = None
        if client_id:
            found = self._store.find_client(str(client_id))
            if found is not None:
                actor = found[0]
                self._authenticate(actor, client_secret=client_secret)
        if actor is None:
            if client_id and not session_token:
                raise OAuthError("invalid_client", description="Unknown client")
            # Without a client credential the caller acts as the resource owner,
            # so the same live CUBI session that could log in is required.
            self._require_live_session(session_token)
        if not isinstance(token, str) or not token:
            raise OAuthError("invalid_request", description="token is required")
        if actor is not None:
            identity = self.resolve_access_token(token)
            if identity is not None and identity.client_id != actor.client_id:
                raise OAuthError("invalid_client", description="Token belongs to another client")
        hashed = hash_credential(token)
        for kind, prefix in (("access", ACCESS_TOKEN_PREFIX), ("refresh", REFRESH_TOKEN_PREFIX)):
            if not token.startswith(prefix):
                continue
            row = self._store.find_token(kind=kind, token_hash_value=hashed)
            if row is None:
                break
            if actor is not None and row["client_id"] != actor.client_id:
                raise OAuthError("invalid_client", description="Token belongs to another client")
            self._store.revoke_family(family_id=str(row["family_id"]), now=self._now())
            return {"revoked": True}
        return {"revoked": False}

    def revoke_own_token(self, token: object) -> dict[str, bool]:
        """RFC 7009 self-revocation: a bearer credential ends its own family.

        A connector holding only its access token can disconnect itself. Nothing
        else is reachable through this path: the family is found by the hash of the
        presented token, so it cannot revoke another credential, and the CUBI
        session that authorized the grant survives.
        """

        if not isinstance(token, str) or not token.startswith(ACCESS_TOKEN_PREFIX):
            return {"revoked": False}
        row = self._store.find_token(kind="access", token_hash_value=hash_credential(token))
        if row is None:
            return {"revoked": False}
        self._store.revoke_family(family_id=str(row["family_id"]), now=self._now())
        return {"revoked": True}

    def drop_consent(self, *, session_token: str | None, client_id: object) -> dict[str, bool]:
        """Withdraw the standing consent one account gave one connector.

        Revoking the consent also revokes every token minted under it: otherwise
        a connector that was already holding an access token would keep working
        after the account owner said stop.
        """

        user = self._require_live_session(session_token)
        client = self._load_client(client_id)
        revoked = self._store.revoke_consent(
            user_id=user.user_id, client_id=client.client_id, now=self._now()
        )
        self._store.revoke_tokens_for_grant(
            user_id=user.user_id, client_id=client.client_id, now=self._now()
        )
        return {"revoked": bool(revoked)}

    def connected_clients(self, *, session_token: str | None) -> tuple[dict[str, Any], ...]:
        """Which connectors this account has authorized, for the CUBI UI."""

        user = self._require_live_session(session_token)
        return tuple(self._store.list_consent(user_id=user.user_id))


__all__ = [
    "ACCESS_TOKEN_PREFIX",
    "ADMIN_REGISTRATION_ENDPOINT",
    "AUTHORIZATION_ENDPOINT",
    "AuthorizationRequest",
    "AuthorizeOutcome",
    "CODE_PREFIX",
    "CONNECTIONS_ENDPOINT",
    "GRANTS_ENDPOINT",
    "INTROSPECTION_ENDPOINT",
    "ISSUER_PATH",
    "OAUTH_SCOPES",
    "OAuthAuthorizationService",
    "OAuthClient",
    "OAuthError",
    "OAuthGrantStore",
    "OAuthIdentity",
    "OPERATOR_CLIENT_ID_PATTERN",
    "OPERATOR_REDIRECT_ALLOWLIST",
    "REFRESH_TOKEN_PREFIX",
    "REGISTRATION_ENDPOINT",
    "REVOCATION_ENDPOINT",
    "SCOPE_DESCRIPTIONS_EN",
    "SCOPE_IDENTITY",
    "SCOPE_PROJECT_SELECT",
    "SCOPE_TOOLS_DISCOVER",
    "SCOPE_TOOLS_INVOKE",
    "TokenSet",
    "TOKEN_ENDPOINT",
    "hash_credential",
    "verify_pkce",
]
