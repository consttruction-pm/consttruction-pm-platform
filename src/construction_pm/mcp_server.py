"""MCP Server transport layer for the CUBI Universal AI Gateway.

Implements the Model Context Protocol (MCP) over STDIO, bridging Qoder
to the CUBI Gateway through the QoderHostAdapter. All discovery and
invocation goes through the Gateway — no parallel access paths.

Protocol: JSON-RPC 2.0. On stdio the transport is newline-delimited JSON, which is what the MCP
stdio transport specifies and what Qoder reads; ``Content-Length`` framing is available behind
``MCPServerConfig.stdio_framing`` for a caller that needs the older form. On HTTP the framing is
the deployment's, not this module's.

Supported methods:
- initialize: handshake and capability announcement
- auth/login, auth/logout, auth/status: CUBI session identity
- cubi/project_select: pin a project after its membership row is read
- tools/list: discover CUBI capabilities via Gateway, plus the selector itself
- tools/call: invoke a CUBI capability via Gateway, or run cubi_project_select
- shutdown: graceful termination

Credentials are either a CUBI session token or an OAuth 2.1 access token issued
by the CUBI authorization server (§9). A bearer is checked against the scope the
account approved, on every request, in addition to the Gateway's own permission
check.
"""
from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass, field
from typing import IO, Any, Callable, Mapping, NoReturn

from .ai_gateway import CapabilityRegistry, GatewayPrincipal, UniversalCapabilityGateway
from .application.authorization import (
    ACCOUNT_GLOBAL_ADMIN,
    account_type_for_roles,
)
from .mcp_authentication import (
    SCOPE_IDENTITY,
    SCOPE_PROJECT_SELECT,
    SCOPE_TOOLS_DISCOVER,
    SCOPE_TOOLS_INVOKE,
    MCPAuthenticatedIdentity,
    MCPAuthenticationError,
    MCPAuthenticator,
    extract_token,
)
from .mcp_project_context import (
    CONTEXT_SOURCE_SELECTED,
    MCPProjectContext,
    REFUSAL_MEMBERSHIP_AMBIGUOUS,
    REFUSAL_SELECTION_STALE,
    resolve_project_context,
    selection_is_authorized,
)
from .mcp_project_selection import (
    MCPProjectSelectionStore,
    ProjectSelection,
)
from .oauth_authorization import ACCESS_TOKEN_PREFIX
from .qoder_hosted_approval import APPROVAL_META_KEY, hosted_approval_reference
from .qoder_host_adapter import QODER_HOST_ID, QoderHostAdapter, QoderSession


MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "cubi-gateway"
SERVER_VERSION = "0.1.0"

# The two shapes the stdio loop can write, and only one of them is the default.
#
# Qoder gives a connector 30 s to finish handshaking and then drops it with "did not finish
# connecting within 30000ms", which is what every CUBI stdio row on this host reported while the
# same process answered ``initialize`` in 0.43 s when probed directly. The child was never slow: it
# answered with ``Content-Length`` headers, and the MCP stdio transport is newline-delimited JSON,
# so the host read a header line where a message was due and waited out its budget. Measured as an
# A/B on one host in one minute: a zero-work stdio server that answers on ``Content-Length`` frames
# goes ``failed`` at 30000ms, and the same file with the same paths answering newline-delimited
# goes ``ready`` with its tools listed. Input stays lenient (``_read_message`` takes either),
# because a client that sends headers is harmless; output is what the host has to be able to parse.
STDIO_FRAMING_NDJSON = "ndjson"
STDIO_FRAMING_CONTENT_LENGTH = "content-length"
STDIO_FRAMINGS = frozenset({STDIO_FRAMING_NDJSON, STDIO_FRAMING_CONTENT_LENGTH})
# Read by the stdio entry point so a deployment can restore the old wire without a code change.
STDIO_FRAMING_ENV = "CUBI_MCP_STDIO_FRAMING"


class MCPError(Exception):
    """JSON-RPC error with code and message."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data is not None:
            result["data"] = self.data
        return result


PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# Two things live behind this set, at very different prices: the identity surface (a
# connection, the identity store, the §9 grant service) and the platform behind the gateway.
# A request in this list resolves the first in ``_dispatch`` and the second only in
# ``_require_gateway``, because the commonest protected request on a fresh connector is the one
# it is refused — and a refusal used to pay for the whole surface to say no.
# ``initialize``, ``initialized``, ``shutdown``, ``exit`` and ``ping`` need neither, and that is
# the reason the composition can wait at all: the host's MCP client will not hold a server it has
# not finished shaking hands with, and Qoder gives the handshake 30 seconds. Measured on the launch
# the plugin declares (``py -3 -m construction_pm.mcp_server_cli``, cwd the plugin root), importing
# that module at all is 21.6 s warm and 28.5 s cold, while importing this module alone is 1.4-2.0 s.
PROJECT_SELECT_METHOD = "cubi/project_select"

# The same handler, reachable as a tool.
#
# ``cubi/project_select`` has always been a JSON-RPC method, which made it invisible to a host:
# an account whose membership is ambiguous got ``MCP_PROJECT_MEMBERSHIP_AMBIGUOUS`` out of
# ``tools/list``, so the connector showed no catalog at all and the one call that could rescue the
# session was not something the model could discover or raise. Publishing it as a tool closes that
# loop without inventing an access path: the descriptor describes a choice among projects the
# account is already a member of, it is served only with the ``cubi.project.select`` scope, and it
# runs :meth:`MCPServer._select_project` - the very function the method runs, not a copy of it.
# It is deliberately not a gateway capability, so it appears in no capability registry, no
# assistant prompt and no tool-count ledger.
PROJECT_SELECT_TOOL = "cubi_project_select"

PROTECTED_METHODS = frozenset(
    {
        "auth/login",
        "auth/logout",
        "auth/status",
        PROJECT_SELECT_METHOD,
        "tools/list",
        "tools/call",
    }
)


@dataclass
class MCPServerConfig:
    """Deployment scope for the MCP surface. It never carries a principal.

    Identity comes only from the authenticator, so there is no default user and no
    default role here. ``project_id`` is the scope a session starts in; a session
    moves to another project only through ``cubi/project_select``, which reads the
    membership row before pinning it. A model or a Qoder prompt cannot name a
    project the account is not a member of. With nothing pinned, the project a
    session is served from comes from that account's own membership rows — see
    :mod:`construction_pm.mcp_project_context` — and never from a guess.

    ``credential`` is the connector's own OAuth access token, provisioned by the
    deployment after the §9 browser flow. A Qoder prompt is never asked for a
    password, so the process holds a limited bearer instead - and nothing else:
    a session token or a password is refused at construction.
    """

    project_id: str | None = None
    revision_id: str | None = None
    credential: str | None = None
    stdio_framing: str = STDIO_FRAMING_NDJSON

    def __post_init__(self) -> None:
        if self.credential and not self.credential.startswith(ACCESS_TOKEN_PREFIX):
            raise ValueError("MCP_CREDENTIAL_MUST_BE_A_BEARER_TOKEN")
        # A typo here would silently put the connector back behind the wall this field exists to
        # clear, so an unknown framing is a construction failure rather than a quiet default.
        if self.stdio_framing not in STDIO_FRAMINGS:
            raise ValueError(
                "MCP_STDIO_FRAMING_UNSUPPORTED: {!r} (expected one of {})".format(
                    self.stdio_framing, ", ".join(sorted(STDIO_FRAMINGS))
                )
            )


def build_server_config(
    *,
    project_id: object = None,
    revision_id: object = None,
    credential: object = None,
    stdio_framing: str = STDIO_FRAMING_NDJSON,
) -> MCPServerConfig:
    """The one way an :class:`MCPServerConfig` is built from operator-supplied values.

    Both transports come through here — the stdio launcher from the environment it reads, the
    Streamable-HTTP transport from whatever the deployment chose to pin — so an empty string,
    a padded value and an absent value mean the same thing on every path: *not pinned*. That
    distinction matters because ``MCPServerConfig.project_id`` is the second-trusted source in
    :func:`construction_pm.mcp_project_context.resolve_project_context`: a stray whitespace pin
    would otherwise be honoured as a real project and quietly produce the empty catalog this
    unit exists to remove.

    Nothing here reads an environment variable, a request, or a default project. A deployment with
    no pin passes nothing and gets ``None`` fields, which is what makes the session's own
    memberships the source instead.
    """

    def _clean(value: object) -> str | None:
        text = str(value if value is not None else "").strip()
        return text or None

    return MCPServerConfig(
        project_id=_clean(project_id),
        revision_id=_clean(revision_id),
        credential=_clean(credential),
        stdio_framing=stdio_framing,
    )


@dataclass
class MCPServer:
    """MCP Server bridging Qoder to the CUBI Universal AI Gateway.

    All tool discovery and invocation goes through the Gateway via
    QoderHostAdapter. The server does not access canonical services
    directly.

    Every protected operation requires a valid CUBI credential, resolved from the
    real identity store on each request: a session token from ``auth/login``, or
    the OAuth bearer the deployment provisioned in ``MCPServerConfig.credential``.
    Without an authenticator the server refuses every protected operation.

    ``connector`` is how the stdio entry point hands over its composition lazily: a
    zero-argument callable returning the ``gateway``/``config``/``authenticator``/
    ``project_access``/``project_reader`` bundle, resolved once on the first request that survives
    its identity check rather than before the handshake. A server built with an explicit ``gateway``
    — every test and every in-process deployment — never looks at it.

    ``identity_connector`` is the cheaper factory beside it: a zero-argument callable
    returning at least ``authenticator``, built for the first request that needs to resolve a
    caller rather than to serve a capability. A refusal is such a request, so an anonymous
    ``tools/list`` never imports the platform behind the surface it was refused from. A server
    that declares only ``connector`` behaves exactly as it did before this factory existed.

    ``project_reader`` is the deployment's own project repository — the object that answers
    ``list_for_user(tenant_id, user_id)`` for the product's project list — and it is what lets a
    session with no selection and no pin be served from its own membership instead of being shown
    an empty catalog. Discovery and invocation resolve the context through
    :mod:`construction_pm.mcp_project_context`; a context that cannot be resolved is a named
    refusal, never a silently empty tool list. A server that declares no reader keeps the behaviour
    it had before the field existed: the pin or the selection, and nothing else.

    ``project_selection`` is where a chosen project is *remembered*. Left unset, the choice lives in
    this process only, which is what a single-process stdio connector needs and what the server did
    before the durable store existed. A hosted deployment passes the grant-keyed store from
    :mod:`construction_pm.mcp_project_selection`, so the selection survives an access-token rotation,
    a refresh, and a request that lands on a different instance — and because that row now outlives
    the request that wrote it, every read of it is re-authorized through
    :func:`construction_pm.mcp_project_context.selection_is_authorized` on the way to a catalog.
    """

    gateway: UniversalCapabilityGateway | None = None
    config: MCPServerConfig = field(default_factory=MCPServerConfig)
    authenticator: MCPAuthenticator | None = None
    project_access: object | None = None
    project_reader: object | None = None
    project_selection: MCPProjectSelectionStore | None = None
    connector: Callable[[], Mapping[str, Any]] | None = None
    identity_connector: Callable[[], Mapping[str, Any]] | None = None
    _initialized: bool = field(default=False, init=False, repr=False)
    _resolved: bool = field(default=False, init=False, repr=False)
    _identity_resolved: bool = field(default=False, init=False, repr=False)
    _project_scope: dict[str, tuple[str | None, str | None]] = field(
        default_factory=dict, init=False, repr=False
    )

    def _resolve_connector(self) -> None:
        """Build the composed surface, once, on the first request that needs it.

        The handshake deliberately gets here without composing: ``initialize`` answers
        from the constants above, and the platform graph behind a real gateway costs more
        than the host's 30-second connect budget on a cold cache. A bundle that fails to
        compose is not memoised — the next request tries again rather than serving a
        half-built surface for the life of the process — and the failure surfaces as the
        JSON-RPC error ``handle_request`` already produces, with the composing exception's
        own message.
        """

        if self.connector is None or self._resolved:
            return
        bundle = self.connector()
        self.gateway = bundle["gateway"]
        self.config = bundle["config"]
        self.authenticator = bundle["authenticator"]
        self.project_access = bundle["project_access"]
        # Optional on purpose: a bundle composed before this field existed still resolves, and a
        # deployment that passed its own reader alongside the connector keeps it.
        if "project_reader" in bundle:
            self.project_reader = bundle["project_reader"]
        # Optional on purpose, for the same reason the reader is: a bundle composed before the
        # durable selection store existed still resolves, and a deployment that passed its own
        # store beside the connector keeps it.
        if "project_selection" in bundle:
            self.project_selection = bundle["project_selection"]
        self._resolved = True

    def _resolve_identity(self) -> None:
        """Build the identity surface, once, on the first request that resolves a caller.

        This is the cheap half of the lazy composition. ``tools/list`` and ``tools/call``
        refuse an anonymous caller *through the authenticator*, so the refusal needs the real
        identity store and nothing else; composing the gateway first made every refusal pay
        for the whole platform. A deployment that declares only ``connector`` falls through to
        it, which is the behaviour every server had before this factory existed.

        Like the full bundle, a failure is not memoised — the next request tries again.
        """

        if self.authenticator is not None or self._identity_resolved:
            return
        if self.identity_connector is None:
            self._resolve_connector()
            return
        bundle = self.identity_connector()
        self.authenticator = bundle["authenticator"]
        if bundle.get("config") is not None:
            self.config = bundle["config"]
        self._identity_resolved = True

    def _require_gateway(self) -> UniversalCapabilityGateway:
        """The composed surface, or an error that names what is missing.

        A server built with neither a gateway nor a connector is a deployment mistake,
        so it fails here with a name rather than as an ``AttributeError`` from inside
        the adapter. Every caller of this method has already passed its identity check,
        which is what makes composing the platform here rather than in ``_dispatch`` the
        honest place for the cost.
        """

        self._resolve_connector()
        if self.gateway is None:
            raise MCPError(INTERNAL_ERROR, "MCP_SERVER_HAS_NO_COMPOSED_SURFACE")
        return self.gateway

    def _selection_key(
        self, identity: MCPAuthenticatedIdentity
    ) -> tuple[str, str, str] | None:
        """The triple a durable row may be read by, or ``None`` when this credential has no grant.

        Two absences disable the durable path, each for its own reason: a deployment that composed
        no store keeps its historical in-process behaviour, and a credential that came from
        ``auth/login`` rather than an OAuth family has no grant id to be read back by — its session
        lives in one process for its whole life, so ``scope_key`` is already durable enough for it.
        """

        if self.project_selection is None or not identity.grant_id:
            return None
        return (identity.tenant_id, identity.user_id, identity.grant_id)

    def _read_selection(
        self, identity: MCPAuthenticatedIdentity
    ) -> tuple[str | None, str | None] | None:
        """What this grant chose, from shared storage first and this process second.

        The order matters for the hosted case. Two instances of a stateless deployment each hold
        their own ``_project_scope``; the row is the only answer they share, so reading the store
        first is what makes a selection written on one instance visible on the other.
        """

        key = self._selection_key(identity)
        if key is not None:
            row = self.project_selection.load(  # type: ignore[union-attr]
                tenant_id=key[0], user_id=key[1], grant_id=key[2]
            )
            if row is not None:
                return (row.project_id, row.revision_id)
        return self._project_scope.get(identity.scope_key)

    def _write_selection(
        self,
        identity: MCPAuthenticatedIdentity,
        project_id: str,
        revision_id: str | None,
    ) -> None:
        """Remember a validated choice, in this process and for this grant everywhere."""

        self._project_scope[identity.scope_key] = (project_id, revision_id)
        key = self._selection_key(identity)
        if key is None:
            return
        self.project_selection.save(  # type: ignore[union-attr]
            ProjectSelection(
                tenant_id=key[0],
                user_id=key[1],
                grant_id=key[2],
                project_id=project_id,
                revision_id=revision_id,
            )
        )

    def _forget_selection(self, identity: MCPAuthenticatedIdentity) -> None:
        """Drop a selection from both places, because it no longer means anything."""

        self._project_scope.pop(identity.scope_key, None)
        key = self._selection_key(identity)
        if key is None:
            return
        self.project_selection.forget(  # type: ignore[union-attr]
            tenant_id=key[0], user_id=key[1], grant_id=key[2]
        )

    def _project_context(self, identity: MCPAuthenticatedIdentity) -> MCPProjectContext:
        """The project this credential will be served from, or why it cannot be named.

        Deliberately reads only what is already composed: the selection store, the deployment pin, and
        the reader the transport was built with. Resolving the *connector* from here would make
        ``auth/status`` — the cheapest protected request, and the one a diagnosis starts from — pay
        for the whole platform, which is the laziness ``PROTECTED_METHODS`` exists to keep. Discovery
        and invocation reach this method after ``_require_gateway``, so on those paths the bundle's
        reader is already in place.
        """

        account_type = identity.account_type or account_type_for_roles(identity.roles)
        common = {
            "pinned_project_id": self.config.project_id,
            "pinned_revision_id": self.config.revision_id,
            "reader": self.project_reader,
            "tenant_id": identity.tenant_id,
            "user_id": identity.user_id,
            "project_access": self.project_access,
            "global_admin": account_type == ACCOUNT_GLOBAL_ADMIN,
        }
        context = resolve_project_context(
            selected=self._read_selection(identity),
            **common,
        )
        if context.refusal != REFUSAL_SELECTION_STALE:
            return context
        # The row is older than the authority that justified it. Forgetting it is not a courtesy:
        # a stale selection kept on the books would refuse every later request forever, including
        # the ones the account could now satisfy from its own membership. Re-resolving with nothing
        # selected puts the session back on the ordinary order — pin, membership, or a named
        # ambiguity the caller can answer with ``cubi_project_select``.
        self._forget_selection(identity)
        return resolve_project_context(selected=None, **common)

    def _refuse_project_context(self, context: MCPProjectContext) -> NoReturn:
        """Raise the named refusal that a resolved-but-unavailable context carries.

        Split out of :meth:`_require_project_context` because ``tools/list`` needs the same refusal for
        the two codes that no selection can rescue (``MCP_PROJECT_MEMBERSHIP_REQUIRED``,
        ``MCP_PROJECT_CONTEXT_UNRESOLVED``) while handling the third one — an ambiguous account — by
        serving the selector instead of an error. One helper holds the payload so the three cases cannot
        drift apart in what they disclose: the refusal code, the detail, the account's own membership
        count and up to :data:`~construction_pm.mcp_project_context._MAX_NAMED_CANDIDATES` of its own
        project ids.
        """

        detail = context.detail or "no project context could be resolved"
        raise MCPError(
            INVALID_REQUEST,
            "{}: {}".format(context.refusal or "MCP_PROJECT_CONTEXT_UNRESOLVED", detail),
            data={
                "refusal": context.refusal,
                "detail": detail,
                "membership_count": context.membership_count,
                "candidates": list(context.candidates),
                "next_step": PROJECT_SELECT_METHOD,
            },
        )

    def _require_project_context(
        self, identity: MCPAuthenticatedIdentity
    ) -> MCPProjectContext:
        """The context, or a JSON-RPC refusal that names which case this is.

        An empty catalog and a named refusal are not the same answer. Before this existed a hosted
        session with no project got ``{"tools": []}`` — the same bytes an account with no entitlement
        gets — and a connector showing ``ready`` with zero tools gave an operator nothing to act on.
        The code travels in the message so it survives whatever a given host shows of an error.
        """

        context = self._project_context(identity)
        if not context.available:
            self._refuse_project_context(context)
        return context

    def _project_select_tool(self, context: MCPProjectContext) -> dict[str, Any]:
        """The descriptor for :data:`PROJECT_SELECT_TOOL`, built for the identity being served.

        Static apart from one deliberate detail: when the resolver found several candidate projects and
        named all of them (never when it truncated the list at the disclosure cap, which would hide a
        selectable project behind an ``enum``), ``project_id`` carries that list as its allowed values.
        That is the one case where a host has no other way to learn the choices, and the ids are the
        caller's own projects, already present in the same response's refusal payload.
        """

        project_id: dict[str, Any] = {
            "type": "string",
            "description": (
                "The project this connection should act in. Must be a project the authenticated "
                "account holds a membership grant in; any other id is refused with "
                "MCP_PROJECT_NOT_AUTHORIZED."
            ),
        }
        if (
            len(context.candidates) > 1
            and context.membership_count == len(context.candidates)
        ):
            project_id["enum"] = list(context.candidates)
        return {
            "name": PROJECT_SELECT_TOOL,
            "description": (
                "Select which CUBI project this connection works in. Use this when tools/list is "
                "limited to this one tool — that means the account belongs to several projects and "
                "naming one would be a guess. Also use it to move the session to another project the "
                "account is a member of. The choice is remembered for this credential only, never "
                "for the account or for another connector."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "project_id": project_id,
                    "revision_id": {
                        "type": "string",
                        "description": (
                            "Optional workspace revision to work from. Omit to use the project's "
                            "current revision."
                        ),
                    },
                },
                "required": ["project_id"],
            },
        }

    def _get_session(
        self,
        identity: MCPAuthenticatedIdentity,
        context: MCPProjectContext | None = None,
    ) -> QoderSession:
        """The gateway principal for this credential, carrying the resolved project.

        ``context`` is the already-resolved project so a caller that resolved it for its own reasons —
        ``tools/list`` has to, to know whether the catalog is the whole surface or only the selector —
        does not pay for a second membership read. Left out, the resolution happens here and a refusal
        is raised, which is the older single-call contract these handlers had.
        """

        if context is None:
            context = self._require_project_context(identity)
        principal = GatewayPrincipal(
            subject_id=identity.user_id,
            tenant_id=identity.tenant_id,
            roles=tuple(sorted(identity.roles)),
            active_context="personal",
            project_id=context.project_id,
            revision_id=context.revision_id,
            # The stored account column travels with the resolved identity and is
            # never read from the request. Without it the Engineering policy would
            # treat a Pro User session as predating the column.
            account_type=identity.account_type,
        )
        return QoderSession(
            principal=principal,
            session_id=f"mcp-{uuid.uuid4().hex[:12]}",
        )

    def _credential(self, params: Any) -> str | None:
        """The request's own credential, else the bearer the deployment provisioned."""

        return extract_token(params) or self.config.credential

    def _require_identity(
        self, params: Any, scope: str | None = None
    ) -> MCPAuthenticatedIdentity:
        self._resolve_identity()
        if self.authenticator is None:
            raise MCPError(
                INVALID_REQUEST,
                "MCP_AUTHENTICATION_NOT_CONFIGURED",
            )
        token = self._credential(params)
        try:
            identity = self.authenticator.resolve(token)
            if scope is not None:
                self.authenticator.require_scope(identity, scope)
            return identity
        except MCPAuthenticationError as exc:
            raise MCPError(INVALID_REQUEST, exc.code) from exc

    def _require_scope(
        self, identity: MCPAuthenticatedIdentity, scope: str
    ) -> None:
        """A second scope on an already-resolved identity.

        Reaching for :meth:`_require_identity` again would resolve the token a second time — a fresh
        read of the identity or OAuth store for every request that needs two permissions. The bearer
        is the same bytes, so the answer can only be the one the authenticator already gave.
        """

        try:
            self.authenticator.require_scope(identity, scope)
        except MCPAuthenticationError as exc:
            raise MCPError(INVALID_REQUEST, exc.code) from exc

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """Handle a single JSON-RPC request. Returns response dict or None for notifications."""
        jsonrpc = request.get("jsonrpc")
        if jsonrpc != "2.0":
            raise MCPError(INVALID_REQUEST, "Invalid JSON-RPC version")

        method = request.get("method")
        if not isinstance(method, str):
            raise MCPError(INVALID_REQUEST, "Missing method")

        params = request.get("params", {})
        request_id = request.get("id")

        is_notification = request_id is None

        try:
            result = self._dispatch(method, params)
        except MCPError as exc:
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": exc.to_dict(),
            }
        except Exception as exc:
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": INTERNAL_ERROR, "message": str(exc)},
            }

        if is_notification:
            return None

        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": result,
        }

    def _dispatch(self, method: str, params: Any) -> Any:
        if method == "initialize":
            return self._handle_initialize(params)
        if method == "initialized":
            return None
        if method == "shutdown":
            return self._handle_shutdown()
        if method == "exit":
            sys.exit(0)
        if method in PROTECTED_METHODS:
            # Every one of these reads an identity, a grant store, a pin or the registry, so
            # this is where the *identity* bundle is built. The platform behind the gateway is
            # not: ``_require_gateway`` composes it for the requests that survive their identity
            # check, which is the only reason an anonymous refusal costs about a second instead
            # of the whole surface. ``ping`` and the handshake stay free of both on purpose.
            self._resolve_identity()
        if method == "auth/login":
            return self._handle_auth_login(params)
        if method == "auth/logout":
            return self._handle_auth_logout(params)
        if method == "auth/status":
            return self._handle_auth_status(params)
        if method == "cubi/project_select":
            return self._handle_project_select(params)
        if method == "tools/list":
            return self._handle_tools_list(params)
        if method == "tools/call":
            return self._handle_tools_call(params)
        if method == "ping":
            return {}
        raise MCPError(METHOD_NOT_FOUND, f"Method not found: {method}")

    def _handle_auth_login(self, params: Any) -> dict[str, Any]:
        if self.authenticator is None:
            raise MCPError(INVALID_REQUEST, "MCP_AUTHENTICATION_NOT_CONFIGURED")
        if not isinstance(params, Mapping):
            raise MCPError(INVALID_PARAMS, "Params must be an object")
        username = params.get("username")
        password = params.get("password")
        if (
            not isinstance(username, str)
            or not isinstance(password, str)
            or not username.strip()
            or not password.strip()
        ):
            # Blank is as absent as ``null`` here: an empty string is not a credential attempt, and
            # handing it to ``IdentityService`` would spend a throttle slot on an account the caller
            # never named. Validation lives on this side of the wire, not in whoever renders a form.
            raise MCPError(INVALID_PARAMS, "Username and password are required")
        client_ip = params.get("client_ip", "")
        try:
            return self.authenticator.login(
                username=username,
                password=password,
                client_ip=str(client_ip),
            )
        except MCPAuthenticationError as exc:
            raise MCPError(INVALID_REQUEST, exc.code) from exc

    def _handle_auth_logout(self, params: Any) -> dict[str, Any]:
        if self.authenticator is None:
            raise MCPError(INVALID_REQUEST, "MCP_AUTHENTICATION_NOT_CONFIGURED")
        # A connector that was given its own bearer may disconnect with no argument
        # at all; it is revoking the credential the deployment already holds.
        token = self._credential(params)
        if not token:
            raise MCPError(INVALID_PARAMS, "Session token is required")
        pinned: MCPAuthenticatedIdentity | None = None
        try:
            pinned = self.authenticator.resolve(token)
        except MCPAuthenticationError:
            pinned = None
        result = self.authenticator.logout(token)
        if pinned is not None:
            # Disconnecting ends the grant family, so the project that family chose goes with it —
            # from this process and from shared storage, or a later consent that somehow reused
            # the family would start inside a project nobody selected in this one.
            self._forget_selection(pinned)
        return result

    def _handle_auth_status(self, params: Any) -> dict[str, Any]:
        if self.authenticator is None:
            return {"authenticated": False}
        token = self._credential(params)
        identity: MCPAuthenticatedIdentity | None = None
        try:
            identity = self.authenticator.resolve(token)
        except MCPAuthenticationError:
            identity = None
        if identity is None:
            return self.authenticator.status(token)
        if not identity.has_scope(SCOPE_IDENTITY):
            # A grant that was never allowed to say who it connects as does not get
            # to learn the deployment's project either.
            return {"authenticated": True, "via": "oauth_bearer", "scopes": list(identity.scopes)}
        status = self.authenticator.status(token)
        selection = self._read_selection(identity)
        if selection is not None:
            project_id, revision_id = selection
            status["project_id"] = project_id
            status["revision_id"] = revision_id
            status["scope_source"] = CONTEXT_SOURCE_SELECTED
        else:
            status["project_id"] = self.config.project_id
            status["revision_id"] = self.config.revision_id
            status["scope_source"] = "deployment_default"
        # Additive diagnosis, and the only place a caller can see the resolution without paying for
        # the platform: ``context_*`` answers what ``tools/list`` would be served from, which is the
        # question a zero-tool connector actually raises. ``project_id``/``scope_source`` above keep
        # their old meaning — where the *config* scope came from — so an existing reader of this
        # payload cannot be misled by a third source name appearing beside them.
        context = self._project_context(identity)
        status["context_source"] = context.source
        status["context_project_id"] = context.project_id
        status["context_revision_id"] = context.revision_id
        if context.membership_count is not None:
            status["membership_count"] = context.membership_count
        if context.refusal:
            status["context_refusal"] = context.refusal
            status["context_detail"] = context.detail
            status["context_candidates"] = list(context.candidates)
        return status

    def _handle_project_select(self, params: Any) -> dict[str, Any]:
        """Pin one project to a session after its membership row is read.

        Without a membership row the account cannot act in the project, and the
        refusal deliberately reads the same as a project that does not exist.
        """

        if not isinstance(params, Mapping):
            raise MCPError(INVALID_PARAMS, "Params must be an object")
        identity = self._require_identity(params, SCOPE_PROJECT_SELECT)
        return self._select_project(
            identity, params.get("project_id"), params.get("revision_id")
        )

    def _select_project(
        self,
        identity: MCPAuthenticatedIdentity,
        raw_project: Any,
        raw_revision: Any,
    ) -> dict[str, Any]:
        """The whole selection rule, reached from both of its two entry points.

        ``cubi/project_select`` and the ``cubi_project_select`` tool are the same decision about the
        same grant: the project must be one this identity may act in right now, and the choice is
        remembered both in this process and — for a credential that carries an OAuth grant family —
        in the durable store this deployment composed. One function holds that rule so a later
        change to membership semantics cannot land on one transport or entry point and miss the
        other, and so the read path cannot accept a project the write path would have refused: both
        call :func:`construction_pm.mcp_project_context.selection_is_authorized`.
        """

        if not isinstance(raw_project, str) or not raw_project.strip():
            raise MCPError(INVALID_PARAMS, "project_id is required")
        project_id = raw_project.strip()
        revision_id = None if raw_revision is None else str(raw_revision).strip() or None
        # Membership lives beside the platform, not in the identity bundle, and this request
        # has already authenticated — so this is where the full surface is legitimately paid.
        self._resolve_connector()
        if self.project_access is None:
            raise MCPError(INVALID_REQUEST, "MCP_PROJECT_ACCESS_NOT_CONFIGURED")
        account_type = identity.account_type or account_type_for_roles(identity.roles)
        allowed, _reason = selection_is_authorized(
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            project_id=project_id,
            project_access=self.project_access,
            reader=self.project_reader,
            global_admin=account_type == ACCOUNT_GLOBAL_ADMIN,
        )
        if not allowed:
            # The same answer for "not yours" and "not there", so a selection cannot be used to
            # enumerate the projects of another tenant.
            raise MCPError(INVALID_REQUEST, "MCP_PROJECT_NOT_AUTHORIZED")
        self._write_selection(identity, project_id, revision_id)
        return {
            "selected": True,
            "project_id": project_id,
            "revision_id": revision_id,
            "tenant_id": identity.tenant_id,
            "roles": sorted(identity.roles),
            "account_type": account_type,
        }

    def _handle_initialize(self, params: Any) -> dict[str, Any]:
        self._initialized = True
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": False},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
        }

    def _handle_shutdown(self) -> None:
        self._initialized = False
        self._project_scope.clear()

    def _handle_tools_list(self, params: Any) -> dict[str, Any]:
        if not self._initialized:
            raise MCPError(INTERNAL_ERROR, "Server not initialized")

        identity = self._require_identity(params, SCOPE_TOOLS_DISCOVER)

        # Composed first, on purpose: the connector bundle can install the deployment pin, the
        # membership reader and the grant store, so a context resolved before it would report
        # ``MCP_PROJECT_CONTEXT_UNRESOLVED`` for a server that was about to be given a reader.
        adapter = QoderHostAdapter(self._require_gateway())
        context = self._project_context(identity)
        if not context.available:
            if context.refusal != REFUSAL_MEMBERSHIP_AMBIGUOUS:
                self._refuse_project_context(context)
            # The account is in several projects and naming one would be a guess. Serving the whole
            # catalog from a project we refuse to pick is exactly the bug this resolver removed, and
            # serving an error leaves the host with nothing it can call back — so the catalog is the
            # one tool that resolves it. No engineering tool appears until a project is selected.
            return {"tools": [self._project_select_tool(context)]}

        adapter = QoderHostAdapter(self._require_gateway())
        session = self._get_session(identity, context)
        contracts = adapter.discover(session, include_schemas=True)

        tools = []
        for contract in contracts:
            tool = {
                "name": contract["capability_id"],
                "description": contract.get("description", ""),
                "inputSchema": contract.get("input_schema", {
                    "type": "object",
                    "properties": {},
                }),
            }
            tools.append(tool)

        # The selector is the server's own operation, not a gateway capability: it is served here so a
        # host that can only call tools can also move a session, and it is appended rather than
        # counted so nothing about the gateway catalog's size or membership changes because of it.
        tools.append(self._project_select_tool(context))

        return {"tools": tools}

    def _handle_tools_call(self, params: Any) -> dict[str, Any]:
        if not self._initialized:
            raise MCPError(INTERNAL_ERROR, "Server not initialized")

        if not isinstance(params, Mapping):
            raise MCPError(INVALID_PARAMS, "Params must be an object")

        identity = self._require_identity(params, SCOPE_TOOLS_INVOKE)

        name = params.get("name")
        if not isinstance(name, str) or not name.strip():
            raise MCPError(INVALID_PARAMS, "Missing tool name")

        arguments = params.get("arguments", {})
        if not isinstance(arguments, Mapping):
            raise MCPError(INVALID_PARAMS, "Arguments must be an object")

        if name == PROJECT_SELECT_TOOL:
            # Runs the same function as ``cubi/project_select``, under that method's own scope, before
            # any gateway composition: selecting a project is not invoking a capability, and an account
            # whose membership is ambiguous must be able to resolve it without the project context this
            # very call is choosing.
            self._require_scope(identity, SCOPE_PROJECT_SELECT)
            selected = self._select_project(
                identity, arguments.get("project_id"), arguments.get("revision_id")
            )
            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(
                            selected, ensure_ascii=False, indent=2, default=str
                        ),
                    },
                ],
            }

        adapter = QoderHostAdapter(self._require_gateway())
        session = self._get_session(identity, self._require_project_context(identity))

        idempotency_key = f"mcp-{uuid.uuid4().hex}"

        # ``_meta`` is JSON-RPC/MCP call metadata, not a tool argument, so no ``input_schema`` grew a
        # field a model could set. It carries only the *name* of a proposal the caller wants redeemed;
        # whether that proposal authorizes anything is decided from its stored ``status``,
        # ``decided_by`` and the digest of the exact call, in ``qoder_hosted_approval``. Absent,
        # malformed or invented, the write is not executed.
        meta = params.get("_meta")
        if meta is not None and not isinstance(meta, Mapping):
            raise MCPError(INVALID_PARAMS, "_meta must be an object")
        reference = None if meta is None else meta.get(APPROVAL_META_KEY)

        try:
            with hosted_approval_reference(reference):
                result = adapter.invoke(
                    session,
                    capability_id=name,
                    version="1.0",
                    payload=arguments,
                    idempotency_key=idempotency_key,
                )
        except Exception as exc:
            error_msg = str(exc)
            return {
                "content": [
                    {"type": "text", "text": f"Error: {error_msg}"},
                ],
                "isError": True,
            }

        result_text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
        return {
            "content": [
                {"type": "text", "text": result_text},
            ],
        }


def _read_message(stream: IO[bytes]) -> dict[str, Any] | None:
    """Read a single MCP message from a binary stream.

    Supports both Content-Length headers (MCP/LSP standard) and
    newline-delimited JSON (alternative framing).
    """
    line = stream.readline()
    if not line:
        return None

    line_str = line.decode("utf-8", errors="replace").strip()
    if not line_str:
        return None

    # Try newline-delimited JSON first
    if line_str.startswith("{"):
        try:
            return json.loads(line_str)
        except json.JSONDecodeError:
            pass

    # Otherwise, treat as Content-Length header
    headers: dict[str, str] = {}
    if ":" in line_str:
        key, _, value = line_str.partition(":")
        headers[key.strip().lower()] = value.strip()

    while True:
        header_line = stream.readline()
        if not header_line:
            return None
        header_str = header_line.decode("utf-8", errors="replace").strip()
        if not header_str:
            break
        if ":" in header_str:
            key, _, value = header_str.partition(":")
            headers[key.strip().lower()] = value.strip()

    content_length_str = headers.get("content-length")
    if content_length_str is None:
        return None
    try:
        content_length = int(content_length_str)
    except ValueError:
        return None

    body = stream.read(content_length)
    if len(body) < content_length:
        return None

    try:
        return json.loads(body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def _write_message(
    stream: IO[bytes], message: dict[str, Any], framing: str = STDIO_FRAMING_NDJSON
) -> None:
    """Write a single MCP message to a binary stream in the negotiated framing.

    ``ndjson`` (the default) writes one JSON object per line, which is the framing the MCP stdio
    transport specifies and the framing Qoder parses. ``content-length`` keeps the older
    LSP-style shape for a caller that was written against it; nothing about a request's handling
    changes between the two, only how the reply is delimited.
    """

    body = json.dumps(message, ensure_ascii=False, default=str).encode("utf-8")
    if framing == STDIO_FRAMING_CONTENT_LENGTH:
        stream.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii"))
        stream.write(body)
    else:
        stream.write(body + b"\n")
    stream.flush()


def run_mcp_server(
    connector_or_gateway: UniversalCapabilityGateway | Callable[[], Mapping[str, Any]],
    config: MCPServerConfig | None = None,
    *,
    authenticator: MCPAuthenticator | None = None,
    project_access: object | None = None,
    project_reader: object | None = None,
    identity_connector: Callable[[], Mapping[str, Any]] | None = None,
    stdin: IO[bytes] | None = None,
    stdout: IO[bytes] | None = None,
) -> None:
    """Run the MCP server loop reading from stdin and writing to stdout.

    The stdio entry point passes a zero-argument ``connector`` so the handshake answers
    before the platform is imported and composed, and the cheaper ``identity_connector`` beside it
    so a refusal is answered without the platform either; an in-process caller passes the built
    ``UniversalCapabilityGateway`` it already holds and nothing about its behaviour moves.
    ``project_reader`` belongs to that same in-process caller: a connector owns its own reader in the
    bundle, exactly as it owns its own grant service.
    """

    in_stream = stdin or sys.stdin.buffer
    out_stream = stdout or sys.stdout.buffer
    if isinstance(connector_or_gateway, UniversalCapabilityGateway):
        server = MCPServer(
            gateway=connector_or_gateway,
            config=config or build_server_config(),
            authenticator=authenticator,
            project_access=project_access,
            project_reader=project_reader,
        )
    else:
        # A connector owns the whole bundle, so nothing passed alongside it is honoured:
        # the identity store and the grant service it composes are the ones the connector
        # returns, and a caller that wanted to override them passes a gateway instead.
        # ``identity_connector`` is the exception — it is not an override, it is the same
        # bundle built earlier and cheaper, and a connector that composes identity itself
        # simply replaces it on the first gateway need.
        server = MCPServer(
            connector=connector_or_gateway,
            identity_connector=identity_connector,
            config=config or build_server_config(),
        )

    while True:
        request = _read_message(in_stream)
        if request is None:
            break

        response = server.handle_request(request)
        if response is not None:
            _write_message(out_stream, response, server.config.stdio_framing)


__all__ = [
    "MCPServer",
    "MCPServerConfig",
    "MCPError",
    "build_server_config",
    "run_mcp_server",
]
