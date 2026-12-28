"""The Streamable HTTP MCP transport, tested as the transport and not as the server.

``test_mcp_bearer_authentication.py`` proves what an MCPServer does with a bearer.
This file proves the rules that belong to the hosted transport instead, plus the
Streamable-HTTP framing a real client depends on:

- the ``Authorization`` header is the only credential: a cookie, a query parameter
  and a body field named ``_cubi_token`` are all refused or overwritten;
- ``auth/login`` never reaches the password handler over this transport, and the
  handshake itself is paid for with a bearer the authorization server issued;
- one ``Mcp-Session-Id`` means one server instance, so a pinned project cannot
  travel to the next connection.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm.ai_gateway import (
    CapabilityContract,
    CapabilityRegistry,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.http.mcp_http_routes import (
    MCP_ENDPOINT,
    PROTECTED_RESOURCE_PATH,
    SESSION_HEADER,
    build_mcp_http_routes,
    protected_resource_metadata,
)
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.mcp_authentication import MCPAuthenticator
from construction_pm.mcp_server import MCPServerConfig
from construction_pm.oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    OAUTH_SCOPES,
    OAuthAuthorizationService,
)
from construction_pm.oauth_store import SQLiteOAuthStore
from construction_pm.qoder_host_adapter import QODER_HOST_ID


PASSWORD = "correct-horse-battery-staple"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
CLIENT_ID = "qoder-cloud-client"
ORIGIN = "https://cubi.test"

# RFC 7636 appendix B, so the exchange proves real PKCE rather than a lax server.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"

# Well-formed and never issued: only the header could make it a credential.
FAKE_BEARER = ACCESS_TOKEN_PREFIX + "0" * 32


class _RecordingAuthorizer:
    def __init__(self) -> None:
        self.principals: list[GatewayPrincipal] = []

    def allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        self.principals.append(principal)
        return True


class _NoopAudit:
    def record(self, **kwargs) -> None:
        return None


class _StubProjectAccess:
    def __init__(self, members: set[tuple[str, str, str]]) -> None:
        self.members = members

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        return object() if (tenant_id, project_id, user_id) in self.members else None


def _contract() -> CapabilityContract:
    return CapabilityContract(
        capability_id="form_read",
        version="1.0",
        title="Read a form definition",
        description="Test capability form_read",
        permission="form.read",
        scope="tenant/project",
        service_binding="ai_action_runtime.read:form_read",
        side_effect="none",
        approval_mode="none",
        idempotent=True,
        revision_required=False,
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        output_schema={"type": "object", "additionalProperties": True},
        supported_hosts=(QODER_HOST_ID, "internal"),
    )


@pytest.fixture(name="world")
def _world():
    """A real CUBI account and authorization server, as §9 requires them."""

    conn = sqlite3.connect(":memory:")
    identity_store = SQLiteIdentityStore(conn)
    identity_store.initialize()
    identity_store.upsert_user(
        IdentityUser(
            user_id="u-1",
            tenant_id="t-1",
            email="hasan@cubi.test",
            display_name="Hasan",
            roles=frozenset({"planner"}),
            password_hash=hash_password(PASSWORD),
            username="hasan",
            account_type="pro_user",
        )
    )
    identity = IdentityService(identity_store, csrf_secret="c" * 40)
    grants = SQLiteOAuthStore(conn)
    grants.initialize()
    service = OAuthAuthorizationService(grants, identity, issuer=ORIGIN)
    service.register_client(
        client_name="Qoder Cloud",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )
    yield {"conn": conn, "identity": identity, "service": service}
    conn.close()


def _bearer(world, *, username: str = "hasan") -> str:
    """Walk §9 steps 2-6 for real and return the access token Qoder would hold."""

    outcome = world["service"].authorize(
        session_token=world["identity"].login(username, PASSWORD).token,
        client_id=CLIENT_ID,
        redirect_uri=REDIRECT_URI,
        response_type="code",
        scope=" ".join(OAUTH_SCOPES),
        state="st-1",
        code_challenge=CHALLENGE,
        code_challenge_method="S256",
        consent="allow",
    )
    code = (parse_qs(urlsplit(outcome.redirect_url or "").query).get("code") or [""])[0]
    assert code.startswith("cac_"), outcome.redirect_url
    return world["service"].exchange_code(
        client_id=CLIENT_ID,
        code=code,
        redirect_uri=REDIRECT_URI,
        code_verifier=VERIFIER,
    ).access_token


def _add_account(world, *, user_id: str, username: str, email: str) -> None:
    """A second real CUBI account in the same tenancy, for every cross-account leg.

    Written through the identity store the fixture already uses, because a refusal that only
    appears when the other person exists in the directory is the refusal worth testing.
    """

    world["identity"].store.upsert_user(
        IdentityUser(
            user_id=user_id,
            tenant_id="t-1",
            email=email,
            display_name=username.title(),
            roles=frozenset({"viewer"}),
            password_hash=hash_password(PASSWORD),
            username=username,
            account_type="pro_user",
        )
    )


def _routes(
    world, *, members: set[tuple[str, str, str]] | None = None, issuer: str | None = ORIGIN
) -> dict[str, Any]:
    authorizer = _RecordingAuthorizer()
    registry = CapabilityRegistry()
    gateway = UniversalCapabilityGateway(
        registry, authorizer=authorizer, audit_sink=_NoopAudit()
    )
    registry.register(_contract(), lambda c, p, payload, ik: {"result": "ok"})
    transport = build_mcp_http_routes(
        gateway=gateway,
        config=MCPServerConfig(project_id="project-default"),
        authenticator=MCPAuthenticator(world["identity"], oauth_service=world["service"]),
        project_access=_StubProjectAccess(set(members or set())),
        issuer=issuer,
    )
    return {"transport": transport, "authorizer": authorizer}


def _post(
    transport,
    payload: Any,
    *,
    token: str | None = None,
    session: str | None = None,
    path: str = MCP_ENDPOINT,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], Any]:
    request_headers = dict(headers or {})
    if token is not None:
        request_headers["Authorization"] = f"Bearer {token}"
    if session is not None:
        request_headers[SESSION_HEADER] = session
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    status, response_headers, raw = transport.handle(
        "POST", path, body=body, headers=request_headers
    )
    return status, response_headers, (json.loads(raw.decode("utf-8")) if raw else None)


def _get(transport, path: str, *, method: str = "GET"):
    """One read of a non-JSON-RPC surface, with the body already decoded."""

    answer = transport.handle(method, path, body=b"{}" if method == "POST" else b"")
    if answer is None:
        return None
    status, headers, raw = answer
    return status, headers, (json.loads(raw.decode("utf-8")) if raw else None)


def _delete(transport, *, session: str | None = None, token: str | None = None):
    """One ``DELETE /api/mcp`` with the body decoded, so a refusal can be read not squatted on."""

    headers: dict[str, str] = {}
    if session is not None:
        headers[SESSION_HEADER] = session
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    status, response_headers, raw = transport.handle("DELETE", MCP_ENDPOINT, headers=headers)
    return status, response_headers, (json.loads(raw.decode("utf-8")) if raw else None)


def _rpc(method: str, *, request_id: int = 1, **params: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


def _open_session(world, transport) -> str:
    status, headers, _ = _post(transport, _rpc("initialize", request_id=0), token=_bearer(world))
    assert status == 200
    return headers[SESSION_HEADER]


class TestTheHeaderIsTheCredential:
    def test_an_unauthenticated_post_is_refused_with_a_challenge(self, world):
        transport = _routes(world)["transport"]
        status, headers, body = _post(transport, _rpc("initialize"))
        assert status == 401
        assert body["error"] == "invalid_token"
        assert headers["WWW-Authenticate"].startswith("Bearer")

    def test_a_cookie_is_not_a_credential(self, world):
        """The browser session that minted the bearer gets nothing here."""

        session_token = world["identity"].login("hasan", PASSWORD).token
        transport = _routes(world)["transport"]
        status, _, _ = _post(
            transport,
            _rpc("initialize"),
            headers={"Cookie": f"cubi_session={session_token}"},
        )
        assert status == 401
        assert transport.open_sessions == 0

    def test_a_query_parameter_is_not_a_credential(self, world):
        token = _bearer(world)
        transport = _routes(world)["transport"]
        status, _, _ = _post(
            transport, _rpc("initialize"), path=f"{MCP_ENDPOINT}?access_token={token}"
        )
        assert status == 401

    def test_only_the_bearer_scheme_and_shape_are_read(self, world):
        token = _bearer(world)
        transport = _routes(world)["transport"]
        for header in (
            f"Basic {token}",
            "Bearer",
            f"Bearer {token[len(ACCESS_TOKEN_PREFIX):]}",
            f"Bearer cp_{token[5:]}",
            f"Token {token}",
        ):
            status, _, _ = _post(transport, _rpc("initialize"), headers={"Authorization": header})
            assert status == 401, header
        assert transport.open_sessions == 0

    def test_the_handshake_is_paid_for_with_a_real_bearer(self, world):
        """A well-formed but unissued token must not be able to open sessions."""

        transport = _routes(world)["transport"]
        for attempt in range(3):
            status, _, body = _post(
                transport, _rpc("initialize", request_id=0), token=f"{FAKE_BEARER}{attempt}"
            )
            assert status == 401, attempt
            assert body["error"] == "invalid_token"
        assert transport.open_sessions == 0

    def test_a_body_token_cannot_name_another_credential(self, world):
        """The header wins outright: the body value is replaced, not merged."""

        transport = _routes(world)["transport"]
        token = _bearer(world)
        session = _open_session(world, transport)
        status, _, body = _post(
            transport,
            _rpc("tools/list", _cubi_token=FAKE_BEARER),
            token=token,
            session=session,
        )
        assert status == 200
        # The body's forged token named nothing: the catalog is the header credential's own, and the
        # selector published beside it is the transport's, not another capability.
        assert [tool["name"] for tool in body["result"]["tools"]] == [
            "form_read",
            "cubi_project_select",
        ]
        assert world["service"].resolve_access_token(FAKE_BEARER) is None

    def test_a_valid_body_token_without_a_header_is_still_refused(self, world):
        transport = _routes(world)["transport"]
        status, _, _ = _post(
            transport, _rpc("tools/list", _cubi_token=_bearer(world))
        )
        assert status == 401

    def test_a_revoked_bearer_stops_working_on_the_next_request(self, world):
        bundle = _routes(world)
        transport = bundle["transport"]
        token = _bearer(world)
        session = _open_session(world, transport)
        assert _post(transport, _rpc("tools/list"), token=token, session=session)[0] == 200
        assert world["service"].revoke_own_token(token) == {"revoked": True}
        status, headers, body = _post(transport, _rpc("tools/list"), token=token, session=session)
        # The transport answers this one itself. It used to dispatch the message into the session
        # and let ``MCPServer`` refuse it, which meant a dead bearer could still learn which
        # methods a live session answers; now the grant is resolved before any method is read, so
        # the connection ends where the account does - with the discovery challenge attached.
        assert status == 401
        assert body["error"] == "invalid_token"
        assert headers["WWW-Authenticate"].startswith("Bearer")
        assert bundle["authorizer"].principals[-1].subject_id == "u-1"
        assert len(bundle["authorizer"].principals) == 1

    def test_a_session_id_is_not_a_credential_for_another_account(self, world):
        """One account cannot ride another account's open session, nor end it."""

        _add_account(world, user_id="u-2", username="mara", email="mara@cubi.test")
        transport = _routes(world)["transport"]
        mine = _open_session(world, transport)
        theirs = _bearer(world, username="mara")
        for method, params in (
            ("tools/list", {}),
            ("ping", {}),
            ("cubi/project_select", {"project_id": "project-x"}),
        ):
            status, _, body = _post(
                transport, _rpc(method, **params), token=theirs, session=mine
            )
            assert status == 404, method
            assert body["error"] == "MCP_SESSION_NOT_FOUND", method
        # The owner still gets an answer, and the intruder's own handshake still works: the refusal
        # is about whose session it is, not a block on the second account.
        assert _post(transport, _rpc("tools/list"), token=_bearer(world), session=mine)[0] == 200
        own = _post(
            transport, _rpc("initialize", request_id=0), token=theirs
        )
        assert own[0] == 200
        assert own[1][SESSION_HEADER] != mine


class TestOneSessionOneServer:
    def test_initialize_issues_a_session_and_everything_else_needs_it(self, world):
        transport = _routes(world)["transport"]
        token = _bearer(world)
        assert transport.open_sessions == 0
        status, headers, body = _post(transport, _rpc("initialize", request_id=0), token=token)
        assert status == 200
        assert body["result"]["serverInfo"]["name"] == "cubi-gateway"
        assert transport.open_sessions == 1
        session = headers[SESSION_HEADER]
        assert len(session) >= 16
        for extra in ({}, {SESSION_HEADER: "never-issued"}):
            status, _, refused = _post(
                transport, _rpc("tools/list"), token=token, headers=extra
            )
            assert status == 404
            assert refused["error"] == "MCP_SESSION_NOT_FOUND"

    def test_a_pinned_project_belongs_to_its_own_connection(self, world):
        members = {("t-1", "project-x", "u-1")}
        transport = _routes(world, members=members)["transport"]
        token = _bearer(world)
        pinned = _open_session(world, transport)
        unpinned = _open_session(world, transport)
        assert pinned != unpinned
        status, _, body = _post(
            transport,
            _rpc("cubi/project_select", project_id="project-x", revision_id="rev-9"),
            token=token,
            session=pinned,
        )
        assert status == 200
        assert body["result"]["selected"] is True
        here = _post(transport, _rpc("auth/status"), token=token, session=pinned)[2]["result"]
        there = _post(transport, _rpc("auth/status"), token=token, session=unpinned)[2]["result"]
        assert (here["project_id"], here["scope_source"]) == ("project-x", "selected")
        assert (there["project_id"], there["scope_source"]) == (
            "project-default",
            "deployment_default",
        )

    def test_a_project_the_account_is_not_a_member_of_is_refused(self, world):
        transport = _routes(world)["transport"]
        session = _open_session(world, transport)
        body = _post(
            transport,
            _rpc("cubi/project_select", project_id="project-other"),
            token=_bearer(world),
            session=session,
        )[2]
        assert body["error"]["message"] == "MCP_PROJECT_NOT_AUTHORIZED"

    def test_delete_ends_a_session_and_the_id_stops_working(self, world):
        transport = _routes(world)["transport"]
        token = _bearer(world)
        session = _open_session(world, transport)
        assert transport.open_sessions == 1
        status, _, _ = transport.handle(
            "DELETE",
            MCP_ENDPOINT,
            headers={SESSION_HEADER: session, "Authorization": f"Bearer {token}"},
        )
        assert status == 200
        assert transport.open_sessions == 0
        assert _post(transport, _rpc("tools/list"), token=token, session=session)[0] == 404
        assert (
            transport.handle(
                "DELETE",
                MCP_ENDPOINT,
                headers={"Authorization": f"Bearer {token}"},
            )[0]
            == 404
        )

    def test_ending_a_connection_needs_the_account_that_opened_it(self, world):
        """``DELETE`` was reachable with nothing but a guessed id. That was a defect."""

        _add_account(world, user_id="u-2", username="mara", email="mara@cubi.test")
        transport = _routes(world)["transport"]
        token = _bearer(world)
        session = _open_session(world, transport)
        # No credential at all: refused with the same challenge a read gets.
        status, headers, body = _delete(transport, session=session)
        assert status == 401
        assert body["error"] == "invalid_token"
        assert headers["WWW-Authenticate"].startswith("Bearer")
        assert transport.open_sessions == 1
        # A well-formed bearer nobody issued: also refused, and still nothing was ended.
        assert _delete(transport, session=session, token=FAKE_BEARER)[0] == 401
        assert transport.open_sessions == 1
        # A live bearer belonging to another account: answered exactly as an id this process
        # never issued, so the probe cannot tell the two apart, and the session survives it.
        status, _, body = _delete(
            transport, session=session, token=_bearer(world, username="mara")
        )
        assert status == 404
        assert body["error"] == "MCP_SESSION_NOT_FOUND"
        assert transport.open_sessions == 1
        assert _post(transport, _rpc("tools/list"), token=token, session=session)[0] == 200

    def test_a_deployment_with_too_many_open_sessions_says_no(self, world, monkeypatch):
        monkeypatch.setattr("construction_pm.http.mcp_http_routes.MAX_SESSIONS", 1)
        transport = _routes(world)["transport"]
        token = _bearer(world)
        _open_session(world, transport)
        status, _, body = _post(transport, _rpc("initialize", request_id=0), token=token)
        assert status == 503
        assert body["error"] == "MCP_SESSION_LIMIT"
        assert transport.open_sessions == 1

    def test_a_tool_call_over_http_reaches_the_gateway_as_the_real_account(self, world):
        bundle = _routes(world)
        transport = bundle["transport"]
        session = _open_session(world, transport)
        status, _, body = _post(
            transport,
            _rpc("tools/call", name="form_read", arguments={}),
            token=_bearer(world),
            session=session,
        )
        assert status == 200
        assert body["result"].get("isError") is None
        assert json.loads(body["result"]["content"][0]["text"])["result"] == "ok"
        principal = bundle["authorizer"].principals[-1]
        assert (principal.subject_id, principal.tenant_id) == ("u-1", "t-1")
        assert principal.account_type == "pro_user"


class TestLoginNeverTravelsOverHttp:
    def test_auth_login_is_refused_before_any_dispatch(self, world):
        transport = _routes(world)["transport"]
        status, _, body = _post(
            transport,
            _rpc("auth/login", username="hasan", password=PASSWORD),
            token=_bearer(world),
        )
        assert status == 403
        assert body["error"] == "MCP_AUTH_LOGIN_NOT_ALLOWED_ON_HTTP"
        # Refused with no session, so no half-initialised server was created either.
        assert transport.open_sessions == 0

    def test_auth_login_is_refused_inside_an_open_session_too(self, world):
        transport = _routes(world)["transport"]
        session = _open_session(world, transport)
        status, _, body = _post(
            transport,
            _rpc("auth/login", username="hasan", password=PASSWORD),
            token=_bearer(world),
            session=session,
        )
        assert status == 403
        assert "CUBI sign-in page" in body["message"]

    def test_the_password_never_comes_back(self, world):
        transport = _routes(world)["transport"]
        token = _bearer(world)
        _, _, body = _post(
            transport, _rpc("auth/login", username="hasan", password=PASSWORD), token=token
        )
        assert PASSWORD not in json.dumps(body)
        assert token not in json.dumps(body)


class TestTheFramingAClientDependsOn:
    def test_get_is_an_honest_refusal_not_an_empty_success(self, world):
        transport = _routes(world)["transport"]
        status, headers, raw = transport.handle("GET", MCP_ENDPOINT, headers={})
        assert status == 405
        assert headers["Allow"] == "POST, DELETE"
        assert json.loads(raw)["error"] == "MCP_STREAM_NOT_SUPPORTED"

    def test_an_unrouted_verb_is_refused(self, world):
        transport = _routes(world)["transport"]
        status, headers, _ = transport.handle("PUT", MCP_ENDPOINT, body=b"{}", headers={})
        assert status == 405
        assert headers["Allow"] == "POST, DELETE"

    def test_the_family_answers_only_its_own_path(self, world):
        transport = _routes(world)["transport"]
        assert transport.owns(MCP_ENDPOINT) is True
        assert transport.owns("/api/mcp/extra") is False
        assert transport.owns("/workbench/") is False
        assert transport.handle("POST", "/api/oauth/token", body=b"{}", headers={}) is None

    def test_a_notification_is_accepted_with_nothing_to_say_back(self, world):
        transport = _routes(world)["transport"]
        session = _open_session(world, transport)
        status, _, raw = _post(
            transport,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            token=_bearer(world),
            session=session,
        )
        assert status == 202
        assert raw is None

    def test_a_batch_is_answered_as_a_batch(self, world):
        transport = _routes(world)["transport"]
        session = _open_session(world, transport)
        status, headers, body = _post(
            transport,
            [_rpc("ping", request_id=7), _rpc("tools/list", request_id=8)],
            token=_bearer(world),
            session=session,
        )
        assert status == 200
        assert headers[SESSION_HEADER] == session
        assert sorted(answer["id"] for answer in body) == [7, 8]
        assert "result" in body[0]

    def test_a_malformed_batch_element_is_refused_as_a_transport_error(self, world):
        transport = _routes(world)["transport"]
        session = _open_session(world, transport)
        status, _, body = _post(
            transport, [_rpc("ping"), "not-an-object"], token=_bearer(world), session=session
        )
        assert status == 400
        assert body["error"]["code"] == 400

    def test_unparseable_and_unframed_bodies_get_jsonrpc_errors(self, world):
        transport = _routes(world)["transport"]
        token = _bearer(world)
        for body, code, echoed_id in (
            (b"{not json", -32700, None),
            (b"5", -32600, None),
            (b'{"jsonrpc":"1.0","id":1,"method":"ping"}', -32600, 1),
        ):
            status, _, answer = _post(transport, body, token=token)
            assert status == 400, body
            assert answer["error"]["code"] == code
            # A request that was readable enough to carry an id is answered with it,
            # so the client can pair the refusal with its own call.
            assert answer["id"] == echoed_id

    def test_an_oversized_body_is_refused_before_parsing(self, world):
        transport = _routes(world)["transport"]
        big = (
            b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{"blob":"'
            + b"x" * (1 << 20)
            + b'"}}'
        )
        status, _, body = _post(transport, big, token=_bearer(world))
        assert status == 413
        assert body["error_description"] == "request too large"

    def test_every_answer_is_uncached_and_unsniffable(self, world):
        transport = _routes(world)["transport"]
        session = _open_session(world, transport)
        answers = (
            _post(transport, _rpc("ping"), token=_bearer(world), session=session),
            _post(transport, _rpc("ping"), headers={"Authorization": "Bearer nope"}),
        )
        for status, headers, _ in answers:
            assert headers["Cache-Control"] == "no-store"
            assert headers["X-Content-Type-Options"] == "nosniff"
            assert headers["Content-Type"].startswith("application/json")

    def test_no_response_carries_the_bearer(self, world):
        transport = _routes(world)["transport"]
        token = _bearer(world)
        session = _open_session(world, transport)
        for answer in (
            _post(transport, _rpc("tools/list"), token=token, session=session)[2],
            _post(transport, _rpc("auth/status"), token=token, session=session)[2],
            _post(
                transport,
                _rpc("tools/call", name="form_read", arguments={}),
                token=token,
                session=session,
            )[2],
        ):
            assert token not in json.dumps(answer)


class TestTheConnectorDiscoversTheAuthorityItself:
    """RFC 9728: a refused connector must be able to find §9 without typed endpoints."""

    def test_the_document_names_this_endpoint_and_its_authority(self, world):
        transport = _routes(world)["transport"]
        status, headers, body = _get(transport, PROTECTED_RESOURCE_PATH)
        assert status == 200
        assert body["resource"] == f"{ORIGIN}{MCP_ENDPOINT}"
        assert body["authorization_servers"] == [ORIGIN]
        assert body["bearer_methods_supported"] == ["header"]
        assert sorted(body["scopes_supported"]) == sorted(OAUTH_SCOPES)
        assert headers["Cache-Control"] == "no-store"

    def test_the_document_also_answers_the_form_derived_from_the_endpoint(self, world):
        # A strict client inserts the well-known segment in front of the resource path,
        # so ``/.well-known/oauth-protected-resource/api/mcp`` has to answer too.
        transport = _routes(world)["transport"]
        _, _, by_root = _get(transport, PROTECTED_RESOURCE_PATH)
        status, _, by_path = _get(transport, PROTECTED_RESOURCE_PATH + MCP_ENDPOINT)
        assert status == 200
        assert by_path == by_root

    def test_the_document_survives_a_cross_origin_read(self, world):
        # RFC 9728 §3.3: discovery happens from the origin the client was refused on.
        transport = _routes(world)["transport"]
        _, headers, _ = _get(transport, PROTECTED_RESOURCE_PATH)
        assert headers["Access-Control-Allow-Origin"] == "*"

    def test_a_write_to_the_document_is_refused(self, world):
        transport = _routes(world)["transport"]
        status, headers, _ = _get(transport, PROTECTED_RESOURCE_PATH, method="POST")
        assert status == 405
        assert headers["Allow"] == "GET"

    def test_the_refusal_points_at_the_document(self, world):
        transport = _routes(world)["transport"]
        status, headers, _ = _post(transport, _rpc("initialize"))
        assert status == 401
        assert f'resource_metadata="{ORIGIN}{PROTECTED_RESOURCE_PATH}"' in headers["WWW-Authenticate"]

    def test_a_bearer_the_server_never_issued_gets_the_same_pointer(self, world):
        transport = _routes(world)["transport"]
        status, headers, _ = _post(transport, _rpc("initialize"), token=FAKE_BEARER)
        assert status == 401
        assert f'resource_metadata="{ORIGIN}{PROTECTED_RESOURCE_PATH}"' in headers["WWW-Authenticate"]

    def test_a_deployment_without_a_published_origin_says_so(self, world):
        transport = _routes(world, issuer=None)["transport"]
        status, _, body = _get(transport, PROTECTED_RESOURCE_PATH)
        assert status == 404
        assert body["error"] == "MCP_RESOURCE_ORIGIN_UNSET"
        # The 401 still works: the client derives the well-known path itself.
        _, headers, _ = _post(transport, _rpc("initialize"))
        assert headers["WWW-Authenticate"].startswith("Bearer error=")
        assert "resource_metadata" not in headers["WWW-Authenticate"]

    def test_the_discovery_paths_do_not_widen_the_family(self, world):
        transport = _routes(world)["transport"]
        for path in ("/api/mcp/extra", "/.well-known/oauth-authorization-server", "/api/projects"):
            assert transport.owns(path) is False
            assert transport.handle("GET", path) is None

    def test_the_document_is_the_same_for_a_relocated_endpoint(self, world):
        transport = build_mcp_http_routes(
            gateway=UniversalCapabilityGateway(CapabilityRegistry(), authorizer=_RecordingAuthorizer(), audit_sink=_NoopAudit()),
            config=MCPServerConfig(),
            authenticator=MCPAuthenticator(world["identity"], oauth_service=world["service"]),
            path="/enterprise/api/mcp",
            issuer=ORIGIN,
        )
        status, _, body = _get(transport, PROTECTED_RESOURCE_PATH + "/enterprise/api/mcp")
        assert status == 200
        status_root, _, body_root = _get(transport, PROTECTED_RESOURCE_PATH)
        assert status_root == 200
        # The document describes the endpoint this transport actually answers, not the
        # default one it was written against.
        assert body["resource"] == f"{ORIGIN}/enterprise/api/mcp"
        assert body_root == protected_resource_metadata(ORIGIN, "/enterprise/api/mcp")
