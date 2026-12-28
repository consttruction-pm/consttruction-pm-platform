"""MCP Streamable HTTP transport, so a hosted Qoder can reach the same Gateway.

The stdio transport (``mcp_server_cli``) is what the Qoder desktop plugin launches,
and it cannot be synced to Qoder Cloud Agents: the official connector documentation
states that Cloud can only use Streamable HTTP connectors authorized with the user's
own account, and that stdio and plugin-bundled servers are ineligible. This family is
the transport that satisfies that contract - HTTPS, JSON-RPC over one endpoint, and
the credential carried in the ``Authorization`` header the way §9 requires.

Four rules are enforced here because they belong to the transport, not the server:

- the header is the credential. A client-supplied ``_cubi_token`` in the body is
  overwritten, never merged, so one connection cannot name another account's token,
  and a session cookie is not a credential at all here;
- ``auth/login`` is refused. The password goes to the secure CUBI page (§9 steps 3-4),
  not into a chat, an MCP request, or this process's environment;
- each ``Mcp-Session-Id`` gets its own server instance, so a pinned project belongs to
  one connection instead of leaking to whoever initializes next;
- a session id belongs to the account that opened it. Every request after the
  handshake - and the ``DELETE`` that ends it - is resolved against the live grant and
  compared to that owner, so a dead bearer, a foreign session id or an unauthenticated
  teardown gets the same answer as a session that was never issued.

One more piece belongs to the transport as well: the RFC 9728 protected-resource
document, plus the ``resource_metadata`` pointer in the 401 challenge, so a refused
connector discovers the authorization server by itself instead of having its endpoints
typed in. Discovery is what lets Qoder hold the token in its own store.
"""
from __future__ import annotations

import json
import secrets
from dataclasses import dataclass, field
from typing import Any, Mapping
from urllib.parse import urlsplit

from ..mcp_authentication import MCPAuthenticationError, MCPAuthenticator
from ..mcp_server import MCPServer, MCPServerConfig, build_server_config
from ..oauth_authorization import ACCESS_TOKEN_PREFIX, OAUTH_SCOPES


JSONRPC_INVALID_REQUEST = -32600

MCP_ENDPOINT = "/api/mcp"
SESSION_HEADER = "Mcp-Session-Id"
PROTOCOL_VERSION_HEADER = "MCP-Protocol-Version"

# RFC 9728: a connector that is refused with 401 has to learn which authorization
# server may issue the credential, and the MCP transport spec makes that discovery -
# not a hand-typed endpoint list - the normal path. The document lives at the issuer
# root; the suffixed form is what a strict client derives by inserting the well-known
# segment in front of ``/api/mcp``, so both names answer the same body.
PROTECTED_RESOURCE_PATH = "/.well-known/oauth-protected-resource"

# A connector that opens sessions and never closes them must not grow the process
# without bound; a refused session is retried by the client after it disconnects.
MAX_SESSIONS = 128
MAX_BODY_BYTES = 1 << 20

_UNAUTHORISED = {
    "error": "invalid_token",
    "error_description": "A CUBI access token is required",
}
_CHALLENGE = {
    "WWW-Authenticate": 'Bearer error="invalid_token", error_description='
    '"Present the access token issued by the CUBI sign-in flow"'
}


def _challenge_for(origin: str) -> dict[str, str]:
    """The 401 challenge, naming the RFC 9728 document when the origin is known.

    A deployment that composes the transport without a public origin still gets the
    bearer error: the client then falls back to deriving the well-known path from the
    resource URL, which is the same document this handler serves.
    """

    if not origin:
        return _CHALLENGE
    return {
        "WWW-Authenticate": (
            'Bearer error="invalid_token", '
            f'resource_metadata="{origin}{PROTECTED_RESOURCE_PATH}", '
            'error_description="Present the access token issued by the CUBI sign-in flow"'
        )
    }


def protected_resource_metadata(origin: str, endpoint: str = MCP_ENDPOINT) -> dict[str, Any]:
    """The RFC 9728 protection metadata for one MCP endpoint on one origin."""

    base = str(origin or "").rstrip("/")
    return {
        "resource": f"{base}{endpoint}",
        "authorization_servers": [base] if base else [],
        "bearer_methods_supported": ["header"],
        "resource_name": "CUBI Engineering Assistant",
        # The repository's own connection note is not a served route: the deployed site
        # ships the marketing pages under ``apps/web/public``, and it answered this pointer
        # with the platform 404 when the first witness was probed live on 2026-12-23. A
        # pointer a connector cannot read is worse than none, so the document names a page
        # the same deployment serves; ``tests/test_mcp_http_production_web.py`` pins that
        # the named path really ships.
        "resource_documentation": f"{base}/integrations/",
        # The four grants §9 issues; a connector asks for exactly these.
        "scopes_supported": list(OAUTH_SCOPES),
    }

_JSON_HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
}

_REFUSAL = {
    "MCP_AUTH_LOGIN_NOT_ALLOWED_ON_HTTP": (
        "CUBI passwords are not accepted over MCP. Use the CUBI sign-in page, then "
        "connect with the access token it issued."
    ),
    "MCP_SESSION_NOT_FOUND": (
        "This connection was ended. Send initialize again to open a new session."
    ),
    "MCP_SESSION_LIMIT": (
        "This deployment has too many open MCP sessions. Disconnect one and retry."
    ),
    "MCP_STREAM_NOT_SUPPORTED": (
        "This server sends no server-initiated messages. POST a request instead."
    ),
    "MCP_RESOURCE_ORIGIN_UNSET": (
        "This deployment has not published its public origin, so it cannot name the "
        "authorization server that issues MCP access tokens."
    ),
}


def _json(status: int, payload: Any, extra: Mapping[str, str] | None = None):
    headers = dict(_JSON_HEADERS)
    headers.update(extra or {})
    return status, headers, json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        default=str,
    ).encode("utf-8")


def _rpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


@dataclass
class _Answer:
    """One JSON-RPC reply, plus the session it belongs to."""

    response: dict[str, Any] | None = None
    session_id: str | None = None
    opened: bool = False


@dataclass
class _Refusal:
    """A transport-level rejection that ends the whole POST."""

    status: int
    payload: Any
    extra: Mapping[str, str] = field(default_factory=dict)


class MCPHttpRoutes:
    """One MCP endpoint, dispatched through the same :class:`MCPServer` as stdio."""

    def __init__(
        self,
        *,
        gateway: object,
        config: MCPServerConfig,
        authenticator: MCPAuthenticator,
        project_access: object | None = None,
        project_reader: object | None = None,
        project_selection: object | None = None,
        path: str = MCP_ENDPOINT,
        issuer: str | None = None,
    ) -> None:
        if gateway is None or authenticator is None:
            raise ValueError("MCP_HTTP_NEEDS_GATEWAY_AND_AUTHENTICATOR")
        self._route = urlsplit(path).path
        self._origin = str(issuer or "").rstrip("/")
        self._gateway = gateway
        self._config = config
        self._authenticator = authenticator
        self._project_access = project_access
        # The transport is a thin frame around the same MCPServer stdio runs, so the deployment's
        # project repository has to travel with it: without a reader an HTTP session that holds no
        # pin and made no selection could only ever be refused, which is honest but not the whole
        # answer the account is entitled to.
        self._project_reader = project_reader
        # The durable half of the same problem. An HTTP deployment answers from whichever instance
        # the router picked, so a selection kept only in ``MCPServer._project_scope`` — a dict on one
        # server object in one process — is invisible to the next request. The store handed here is
        # what makes «this grant works in project X» survive a rotation, a refresh and a route.
        self._project_selection = project_selection
        self._sessions: dict[str, MCPServer] = {}
        # ``(tenant_id, user_id)`` for each open session id, recorded from the grant that paid for
        # the handshake. Keyed on the account rather than the token because a silent refresh
        # rotates the ``coat_`` bearer underneath a connection that is still the same person; the
        # identity is what must not change. An entry is missing only for a session this process
        # never issued, which is answered exactly like an unknown id.
        self._session_owners: dict[str, tuple[str, str]] = {}

    # -- routing ----------------------------------------------------------
    def owns(self, path: str) -> bool:
        route = urlsplit(path).path
        return route == self._route or route in self._metadata_routes()

    def _metadata_routes(self) -> tuple[str, ...]:
        return (PROTECTED_RESOURCE_PATH, PROTECTED_RESOURCE_PATH + self._route)

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        route = urlsplit(path).path
        verb = str(method or "").upper()
        if route in self._metadata_routes():
            return self._resource_metadata(verb)
        if route != self._route:
            return None
        request_headers = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
        if verb == "GET":
            # Honest, not an omission disguised as a success: no server->client stream.
            return _json(
                405,
                {"error": "MCP_STREAM_NOT_SUPPORTED", "message": _REFUSAL["MCP_STREAM_NOT_SUPPORTED"]},
                {"Allow": "POST, DELETE"},
            )
        if verb == "DELETE":
            return self._terminate(request_headers)
        if verb != "POST":
            return _json(
                405,
                {"error": "invalid_request", "error_description": "Use POST"},
                {"Allow": "POST, DELETE"},
            )
        return self._post(request_headers, body)

    def _resource_metadata(self, verb: str) -> tuple[int, dict[str, str], bytes]:
        """Answer the RFC 9728 discovery read, which carries no credential."""

        if verb not in {"GET", "HEAD"}:
            return _json(
                405,
                {"error": "invalid_request", "error_description": "Use GET"},
                {"Allow": "GET"},
            )
        if not self._origin:
            return _json(
                404,
                {"error": "MCP_RESOURCE_ORIGIN_UNSET", "message": _REFUSAL["MCP_RESOURCE_ORIGIN_UNSET"]},
            )
        extra = dict(_JSON_HEADERS)
        # A connector discovers this document from the origin it was refused on, which
        # is a different origin from the one it will authorize against; RFC 9728 §3.3
        # requires the read to survive that crossing. The body names only the issuer,
        # the scopes and the endpoint, so widening it to any caller reveals nothing a
        # 401 challenge would not say anyway.
        extra["Access-Control-Allow-Origin"] = "*"
        return _json(200, protected_resource_metadata(self._origin, self._route), extra)

    # -- one POST ---------------------------------------------------------
    def _post(self, headers: Mapping[str, str], body: bytes) -> tuple[int, dict, bytes]:
        if len(body) > MAX_BODY_BYTES:
            return _json(413, {"error": "invalid_request", "error_description": "request too large"})
        credential = _bearer(headers.get("authorization", ""))
        if credential is None:
            return _json(401, _UNAUTHORISED, _challenge_for(self._origin))
        # Resolved once per POST, before any method is read: the transport answers for a live
        # grant or not at all, which is why `ping`, a notification and a handshake all stop the
        # moment the account behind them is revoked, and why one resolve cannot be spent twice on
        # a twenty-part batch.
        try:
            identity = self._authenticator.resolve(credential)
        except MCPAuthenticationError:
            return _json(401, _UNAUTHORISED, _challenge_for(self._origin))
        try:
            message = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _json(400, _rpc_error(None, -32700, "Parse error"))
        if isinstance(message, list):
            return self._dispatch_many(message, credential, identity, headers, batch=True)
        if not isinstance(message, dict):
            return _json(400, _rpc_error(None, JSONRPC_INVALID_REQUEST, "Invalid request"))
        return self._dispatch_many([message], credential, identity, headers, batch=False)

    def _dispatch_many(
        self,
        messages: list[Any],
        credential: str,
        identity: Any,
        headers: Mapping[str, str],
        *,
        batch: bool,
    ) -> tuple[int, dict, bytes]:
        answers: list[dict[str, Any]] = []
        opened: str | None = None
        reused: str | None = None
        for message in messages:
            if not isinstance(message, dict):
                return _json(400, _rpc_error(None, 400, "Invalid request"))
            outcome = self._one(message, credential, identity, headers)
            if isinstance(outcome, _Refusal):
                return _json(outcome.status, outcome.payload, outcome.extra)
            if outcome.response is not None:
                answers.append(outcome.response)
            if outcome.opened:
                opened = outcome.session_id
            elif outcome.session_id:
                reused = outcome.session_id
        extra: dict[str, str] = dict(_JSON_HEADERS)
        if opened:
            extra[SESSION_HEADER] = opened
        elif reused:
            extra[SESSION_HEADER] = reused
        if not answers:
            # Every message was a notification: accepted, nothing to say back.
            return 202, extra, b""
        payload = answers if batch else answers[0]
        return 200, extra, _json_body(payload)

    def _one(
        self,
        message: dict[str, Any],
        credential: str,
        identity: Any,
        headers: Mapping[str, str],
    ) -> _Answer | _Refusal:
        method = message.get("method")
        request_id = message.get("id")
        if message.get("jsonrpc") != "2.0" or not isinstance(method, str):
            return _Refusal(400, _rpc_error(request_id, -32600, "Invalid request"))
        session_id = headers.get(SESSION_HEADER.lower(), "").strip()
        if method == "initialize":
            # The handshake opens a server instance that outlives this request. ``_post`` already
            # refused it unless the bearer is a grant this authorization server issued and can
            # still resolve, so what is left here is to remember whose instance it is.
            if len(self._sessions) >= MAX_SESSIONS:
                return _Refusal(
                    503, {"error": "MCP_SESSION_LIMIT", "message": _REFUSAL["MCP_SESSION_LIMIT"]}
                )
            server = self._new_server()
            response = server.handle_request(message)
            issued = secrets.token_urlsafe(24)
            self._sessions[issued] = server
            self._session_owners[issued] = _owner_of(identity)
            return _Answer(response=response, session_id=issued, opened=True)
        if method == "auth/login":
            # Refused before any dispatch: this transport never carries a password,
            # so a prompt cannot reach the stdio login handler over HTTP.
            return _Refusal(
                403,
                {
                    "error": "MCP_AUTH_LOGIN_NOT_ALLOWED_ON_HTTP",
                    "message": _REFUSAL["MCP_AUTH_LOGIN_NOT_ALLOWED_ON_HTTP"],
                },
            )
        server = self._sessions.get(session_id) if session_id else None
        if server is None:
            # Everything after the handshake belongs to a session, because that is
            # the only way a pinned project can stay with the connection that chose it.
            return _Refusal(
                404, {"error": "MCP_SESSION_NOT_FOUND", "message": _REFUSAL["MCP_SESSION_NOT_FOUND"]}
            )
        if self._session_owners.get(session_id) != _owner_of(identity):
            # An id is not a credential. Answer exactly as for a session that was never issued, so
            # one account cannot learn which ids another one holds.
            return _Refusal(
                404, {"error": "MCP_SESSION_NOT_FOUND", "message": _REFUSAL["MCP_SESSION_NOT_FOUND"]}
            )
        raw = message.get("params")
        params: Any = dict(raw) if isinstance(raw, Mapping) else (raw or {})
        if isinstance(params, dict):
            # The header is the credential. Whatever the client named in the body is
            # replaced, so one connection cannot invoke with another token.
            params["_cubi_token"] = credential
        framed: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params}
        if "id" in message:
            framed["id"] = request_id
        return _Answer(response=server.handle_request(framed), session_id=session_id)


    def _terminate(self, headers: Mapping[str, str]) -> tuple[int, dict, bytes]:
        session_id = headers.get(SESSION_HEADER.lower(), "").strip()
        credential = _bearer(headers.get("authorization", ""))
        if credential is None:
            # Ending a connection is a write on connection state. Before this it was reachable with
            # nothing but a guessed id, which let anyone empty the deployment's session table.
            return _json(401, _UNAUTHORISED, _challenge_for(self._origin))
        try:
            identity = self._authenticator.resolve(credential)
        except MCPAuthenticationError:
            return _json(401, _UNAUTHORISED, _challenge_for(self._origin))
        if (
            not session_id
            or session_id not in self._sessions
            or self._session_owners.get(session_id) != _owner_of(identity)
        ):
            return _json(
                404,
                {"error": "MCP_SESSION_NOT_FOUND", "message": _REFUSAL["MCP_SESSION_NOT_FOUND"]},
                {},
            )
        del self._sessions[session_id]
        self._session_owners.pop(session_id, None)
        return 200, _JSON_HEADERS, b""

    def _new_server(self) -> MCPServer:
        # One server per opened session, built through the same canonical config builder the stdio
        # launcher uses. Copying the deployment's own scope is not a second implementation: a session
        # inherits the installation's pin, and everything the caller can name stays out of it.
        return MCPServer(
            gateway=self._gateway,  # type: ignore[arg-type]
            config=build_server_config(
                project_id=self._config.project_id,
                revision_id=self._config.revision_id,
                credential=self._config.credential,
                stdio_framing=self._config.stdio_framing,
            ),
            authenticator=self._authenticator,
            project_access=self._project_access,
            project_reader=self._project_reader,
            project_selection=self._project_selection,
        )

    @property
    def open_sessions(self) -> int:
        return len(self._sessions)


def _owner_of(identity: Any) -> tuple[str, str]:
    """Whose connection an MCP session id belongs to.

    The account, never the token: ``_post`` resolves the live grant on every request, so a
    rotation that keeps the same person keeps their session, while a different person - or a
    grant that expired, was revoked, or whose account was deactivated - never reaches the
    comparison as its owner.
    """

    return (str(getattr(identity, "tenant_id", "") or ""), str(getattr(identity, "user_id", "") or ""))


def _bearer(value: str) -> str | None:
    """Read the ``Authorization: Bearer`` credential, rejecting anything else."""

    scheme, _, raw = value.partition(" ")
    if scheme.strip().lower() != "bearer":
        return None
    token = raw.strip()
    if not token.startswith(ACCESS_TOKEN_PREFIX):
        return None
    return token


def _json_body(payload: Any) -> bytes:
    return json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        default=str,
    ).encode("utf-8")


def build_mcp_http_routes(
    *,
    gateway: object,
    config: MCPServerConfig | None = None,
    authenticator: MCPAuthenticator,
    project_access: object | None = None,
    project_reader: object | None = None,
    project_selection: object | None = None,
    path: str = MCP_ENDPOINT,
    issuer: str | None = None,
) -> MCPHttpRoutes:
    """Mount the MCP endpoint beside the existing families.

    ``issuer`` is the deployment's own public origin. Two discovery answers need it:
    the RFC 9728 document and the ``resource_metadata`` pointer inside the 401
    challenge both have to name absolute URLs.

    ``project_reader`` is the deployment's project repository — the same object the product's
    project list reads. With it a hosted session that has neither a pin nor a selection is served
    from its own membership; without it such a session is *refused* by name rather than shown an
    empty catalog. Either way the answer is not the ambiguous zero-tool state this plumbing exists
    to remove, and neither path ever takes a project id from the request.

    ``project_selection`` is the deployment's durable «which project did this grant pick» store
    (:mod:`construction_pm.mcp_project_selection`). It is what makes a hosted answer outlive the
    process that wrote it: without it a selection lives only in one server object's dictionary, so a
    rotated access token or a request routed to another instance silently falls back to the
    selector-only catalog. Omitting it is legal and leaves the transport exactly as it was.
    """

    return MCPHttpRoutes(
        gateway=gateway,
        # The canonical builder, so "no config passed" and "config passed with empty strings" mean
        # the same unpinned thing on this transport that they mean on stdio.
        config=config or build_server_config(),
        authenticator=authenticator,
        project_access=project_access,
        project_reader=project_reader,
        project_selection=project_selection,
        path=path,
        issuer=issuer,
    )


__all__ = [
    "MCP_ENDPOINT",
    "PROTECTED_RESOURCE_PATH",
    "protected_resource_metadata",
    "PROTOCOL_VERSION_HEADER",
    "SESSION_HEADER",
    "MCPHttpRoutes",
    "build_mcp_http_routes",
]
