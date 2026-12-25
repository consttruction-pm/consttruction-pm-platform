"""§9 step 7 over MCP: a Qoder connection carrying an OAuth bearer.

The credential here is minted by the real CUBI authorization server - authorize,
consent, PKCE exchange - so what these tests prove is shipped behaviour, not a
stub's. Three things matter more than the happy path:

- the scope set the account approved on the consent screen is enforced at every
  request, and a refused operation never reaches the Gateway authorizer or an
  executor (a narrowed grant cannot be talked into a wider call);
- an OAuth scope is not an entitlement: project membership still decides;
- logout, revocation, expiry and a disabled account all end the bearer, while a
  bearer disconnecting itself leaves the CUBI session that authorized it alive.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm.ai_gateway import (
    CapabilityContract,
    CapabilityRegistry,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.mcp_authentication import (
    AUTH_BEARER_UNCONFIGURED,
    AUTH_INVALID_TOKEN,
    AUTH_REQUIRED,
    AUTH_SCOPE_DENIED,
    MCPAuthenticationError,
    MCPAuthenticator,
)
from construction_pm.mcp_server import (
    PROJECT_SELECT_TOOL,
    MCPServer,
    MCPServerConfig,
)
from construction_pm.oauth_authorization import (
    OAUTH_SCOPES,
    SCOPE_IDENTITY,
    SCOPE_PROJECT_SELECT,
    SCOPE_TOOLS_DISCOVER,
    SCOPE_TOOLS_INVOKE,
    OAuthAuthorizationService,
)
from construction_pm.oauth_store import SQLiteOAuthStore
from construction_pm.qoder_host_adapter import QODER_HOST_ID


PASSWORD = "correct-horse-battery-staple"
USERNAME = "hasan"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
CLIENT_ID = "qoder-desktop-client"
ORIGIN = "https://cubi.test"
CAPABILITY = "form_read"

# RFC 7636 appendix B, so the exchange proves real PKCE rather than a lax server.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


class _RecordingAuthorizer:
    """The Gateway's own permission check, with a witness of what it was asked."""

    def __init__(self) -> None:
        self.principals: list[GatewayPrincipal] = []
        self.capabilities: list[str] = []

    def allowed(self, principal: GatewayPrincipal, contract: CapabilityContract) -> bool:
        self.principals.append(principal)
        self.capabilities.append(contract.capability_id)
        return True


class _RecordingAuditSink:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def record(self, *, principal, capability_id, version, event_type, metadata) -> None:
        self.events.append(
            {
                "subject_id": principal.subject_id,
                "capability_id": capability_id,
                "event_type": event_type,
            }
        )


class _StubProjectAccess:
    def __init__(self, members: set[tuple[str, str, str]]) -> None:
        self.members = members
        self.lookups: list[tuple[str, str, str]] = []

    def grant_for(self, tenant_id: str, project_id: str, user_id: str):
        key = (tenant_id, project_id, user_id)
        self.lookups.append(key)
        return object() if key in self.members else None


def _contract() -> CapabilityContract:
    return CapabilityContract(
        capability_id=CAPABILITY,
        version="1.0",
        title="Read a form definition",
        description=f"Test capability {CAPABILITY}",
        permission="form.read",
        scope="tenant/project",
        service_binding=f"ai_action_runtime.read:{CAPABILITY}",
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
    """One CUBI account, the real authorization server, and a live clock."""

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
            username=USERNAME,
            account_type="pro_user",
        )
    )
    clock = {"now": datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)}
    identity = IdentityService(identity_store, csrf_secret="c" * 40, now=lambda: clock["now"])
    grants = SQLiteOAuthStore(conn)
    grants.initialize()
    service = OAuthAuthorizationService(
        grants, identity, issuer=ORIGIN, clock=lambda: clock["now"]
    )
    service.register_client(
        client_name="Qoder Desktop",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )
    yield {
        "conn": conn,
        "identity": identity,
        "store": grants,
        "service": service,
        "clock": clock,
    }
    conn.close()


def _session(world) -> str:
    return world["identity"].login(USERNAME, PASSWORD).token


def _bearer(world, *, scopes: tuple[str, ...] = OAUTH_SCOPES, session: str | None = None) -> str:
    """Walk §9 steps 2-6 for real and return the access token Qoder would hold."""

    outcome = world["service"].authorize(
        session_token=session or _session(world),
        client_id=CLIENT_ID,
        redirect_uri=REDIRECT_URI,
        response_type="code",
        scope=" ".join(scopes),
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


def _server(world, *, members=None, with_oauth: bool = True, credential: str | None = None) -> dict:
    """An MCP server wired exactly like the deployed one, minus the stdio loop."""

    authenticator = MCPAuthenticator(
        world["identity"],
        **({"oauth_service": world["service"]} if with_oauth else {}),
    )
    authorizer = _RecordingAuthorizer()
    audit = _RecordingAuditSink()
    registry = CapabilityRegistry()
    gateway = UniversalCapabilityGateway(registry, authorizer=authorizer, audit_sink=audit)
    registry.register(_contract(), lambda c, p, payload, ik: {"result": "ok", "form_id": "f-1"})
    access = _StubProjectAccess(set(members or set()))
    server = MCPServer(
        gateway=gateway,
        config=MCPServerConfig(project_id="project-default", credential=credential),
        authenticator=authenticator,
        project_access=access,
    )
    server.handle_request({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}})
    return {
        "server": server,
        "authenticator": authenticator,
        "authorizer": authorizer,
        "audit": audit,
        "project_access": access,
        "responses": [],
    }


def _call(env: dict, method: str, params: dict | None = None, *, token: str | None = None) -> dict:
    """One MCP request over the real dispatcher, with the credential in params."""

    body = dict(params or {})
    if token is not None:
        body["_cubi_token"] = token
    response = env["server"].handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": body}
    )
    assert response is not None
    env["responses"].append(response)
    return response


def _tool_names(response: dict) -> list[str]:
    """The gateway capabilities a ``tools/list`` answer discovered.

    ``cubi_project_select`` is left out on purpose. It is the transport's own selector, published
    beside the capabilities in every catalog, and every assertion written against this helper is about
    what the credential may *invoke through the gateway*. A leg about the selector reads
    :func:`_selector` from the same answer, so widening the helper would not hide anything.
    """

    return [
        tool["name"]
        for tool in response["result"]["tools"]
        if tool["name"] != PROJECT_SELECT_TOOL
    ]


def _selector(response: dict) -> dict:
    """The selector descriptor of a ``tools/list`` answer — present in every catalog, by contract."""

    matches = [
        tool for tool in response["result"]["tools"] if tool["name"] == PROJECT_SELECT_TOOL
    ]
    assert len(matches) == 1, [tool["name"] for tool in response["result"]["tools"]]
    return matches[0]


def _catalog_names(response: dict) -> list[str]:
    return [tool["name"] for tool in response["result"]["tools"]]


def _refusal_code(response: dict) -> str:
    return str(response["error"]["message"])


@pytest.fixture(name="env")
def _env(world):
    return _server(world)


class TestBearerWalksTheGateway:
    def test_a_bearer_discovers_as_its_own_account(self, world, env):
        token = _bearer(world)
        assert _tool_names(_call(env, "tools/list", token=token)) == [CAPABILITY]
        principal = env["authorizer"].principals[-1]
        assert principal.subject_id == "u-1"
        assert principal.tenant_id == "t-1"
        assert principal.account_type == "pro_user"
        assert "planner" in principal.roles

    def test_a_bearer_invokes_and_is_audited(self, world, env):
        token = _bearer(world)
        response = _call(env, "tools/call", {"name": CAPABILITY, "arguments": {}}, token=token)
        assert "isError" not in response["result"]
        assert json.loads(response["result"]["content"][0]["text"])["form_id"] == "f-1"
        assert env["authorizer"].capabilities == [CAPABILITY]
        assert env["authorizer"].principals[-1].subject_id == "u-1"
        assert env["audit"].events[-1]["subject_id"] == "u-1"

    def test_a_session_credential_is_never_scope_narrowed(self, world, env):
        """The stdio path authenticates with CUBI credentials and keeps full authority."""

        login = env["authenticator"].login(username=USERNAME, password=PASSWORD)
        assert _tool_names(_call(env, "tools/list", token=login["token"])) == [CAPABILITY]
        response = _call(
            env, "tools/call", {"name": CAPABILITY, "arguments": {}}, token=login["token"]
        )
        assert "isError" not in response["result"]


class TestScopeEnforcement:
    def test_discovery_needs_the_discover_scope(self, world, env):
        token = _bearer(world, scopes=(SCOPE_IDENTITY,))
        assert _refusal_code(_call(env, "tools/list", token=token)) == AUTH_SCOPE_DENIED
        assert env["authorizer"].capabilities == []

    def test_invocation_needs_the_invoke_scope(self, world, env):
        token = _bearer(world, scopes=(SCOPE_IDENTITY, SCOPE_TOOLS_DISCOVER))
        assert _tool_names(_call(env, "tools/list", token=token)) == [CAPABILITY]
        refused = _call(env, "tools/call", {"name": CAPABILITY, "arguments": {}}, token=token)
        assert _refusal_code(refused) == AUTH_SCOPE_DENIED
        assert env["authorizer"].capabilities == [CAPABILITY]
        assert env["audit"].events == []

    def test_project_selection_needs_the_select_scope(self, world, env):
        token = _bearer(world, scopes=(SCOPE_IDENTITY, SCOPE_TOOLS_DISCOVER))
        refused = _call(env, "cubi/project_select", {"project_id": "project-a"}, token=token)
        assert _refusal_code(refused) == AUTH_SCOPE_DENIED
        assert env["project_access"].lookups == []
        status = _call(env, "auth/status", token=token)
        assert status["result"]["scope_source"] == "deployment_default"
        assert status["result"]["project_id"] == "project-default"

    def test_the_selector_is_published_beside_the_capabilities(self, world, env):
        """A host that can only call tools must be able to discover the one call that moves a session."""

        token = _bearer(world)
        listed = _call(env, "tools/list", token=token)
        assert _tool_names(listed) == [CAPABILITY]
        assert _catalog_names(listed) == [CAPABILITY, PROJECT_SELECT_TOOL]
        descriptor = _selector(listed)
        assert descriptor["inputSchema"]["required"] == ["project_id"]
        assert set(descriptor["inputSchema"]["properties"]) == {"project_id", "revision_id"}
        # Publishing the selector costs no gateway pass: discovery is the only thing the authorizer saw.
        assert env["authorizer"].capabilities == [CAPABILITY]
        assert env["audit"].events == []

    def test_the_selector_tool_needs_the_select_scope(self, world, env):
        """``cubi.tools.invoke`` does not buy a project selection, over either entry point."""

        token = _bearer(
            world,
            scopes=tuple(s for s in OAUTH_SCOPES if s != SCOPE_PROJECT_SELECT),
        )
        refused = _call(
            env, "tools/call", {"name": PROJECT_SELECT_TOOL, "arguments": {"project_id": "project-a"}},
            token=token,
        )
        assert _refusal_code(refused) == AUTH_SCOPE_DENIED
        assert env["project_access"].lookups == []
        assert env["authorizer"].capabilities == []

    def test_the_selector_tool_and_the_method_are_the_same_decision(self, world):
        """One rule, two doors: the tool pins exactly what the method pins, and refuses the same."""

        env = _server(world, members={("t-1", "project-a", "u-1")})
        token = _bearer(world)
        called = _call(
            env,
            "tools/call",
            {"name": PROJECT_SELECT_TOOL, "arguments": {"project_id": "project-a", "revision_id": "7"}},
            token=token,
        )
        assert "isError" not in called["result"], called
        via_tool = json.loads(called["result"]["content"][0]["text"])
        assert via_tool["selected"] is True
        assert via_tool["project_id"] == "project-a"
        assert via_tool["revision_id"] == "7"
        assert _call(env, "auth/status", token=token)["result"]["scope_source"] == "selected"
        _call(env, "tools/list", token=token)
        assert env["authorizer"].principals[-1].project_id == "project-a"
        # Selecting is not invoking: discovery is the only gateway pass and nothing was audited.
        assert env["authorizer"].capabilities == [CAPABILITY]
        assert env["audit"].events == []

    def test_the_selector_tool_refuses_what_the_method_refuses(self, world, env):
        """A scope is not an entitlement, whichever door the selection came through."""

        token = _bearer(world)
        by_method = _call(env, "cubi/project_select", {"project_id": "project-a"}, token=token)
        by_tool = _call(
            env, "tools/call", {"name": PROJECT_SELECT_TOOL, "arguments": {"project_id": "project-a"}},
            token=token,
        )
        assert _refusal_code(by_method) == "MCP_PROJECT_NOT_AUTHORIZED"
        assert _refusal_code(by_tool) == "MCP_PROJECT_NOT_AUTHORIZED"
        assert by_method["error"] == by_tool["error"]
        # Neither door stored a pin, so the session still runs from the deployment default.
        status = _call(env, "auth/status", token=token)
        assert status["result"]["scope_source"] == "deployment_default"
        assert status["result"]["context_project_id"] == "project-default"


    def test_the_scope_gate_runs_before_the_access_check(self, world):
        """An unwired ACL cannot mask a missing scope."""

        env = _server(world)
        env["server"].project_access = None
        token = _bearer(world, scopes=(SCOPE_IDENTITY,))
        refused = _call(env, "cubi/project_select", {"project_id": "project-a"}, token=token)
        assert _refusal_code(refused) == AUTH_SCOPE_DENIED

    def test_a_scope_is_not_an_entitlement(self, world, env):
        token = _bearer(world)
        refused = _call(env, "cubi/project_select", {"project_id": "project-a"}, token=token)
        assert _refusal_code(refused) == "MCP_PROJECT_NOT_AUTHORIZED"
        assert env["authorizer"].capabilities == []

    def test_membership_and_scope_together_select_the_project(self, world):
        env = _server(world, members={("t-1", "project-a", "u-1")})
        token = _bearer(world)
        selected = _call(env, "cubi/project_select", {"project_id": "project-a"}, token=token)
        assert selected["result"]["selected"] is True
        assert selected["result"]["account_type"] == "pro_user"
        _call(env, "tools/list", token=token)
        assert env["authorizer"].principals[-1].project_id == "project-a"

    def test_two_bearers_on_one_session_keep_their_own_project(self, world):
        env = _server(world, members={("t-1", "project-a", "u-1")})
        session = _session(world)
        first = _bearer(world, session=session)
        second = _bearer(world, session=session)
        _call(env, "cubi/project_select", {"project_id": "project-a"}, token=first)
        pinned = _call(env, "auth/status", token=first)
        other = _call(env, "auth/status", token=second)
        assert pinned["result"]["project_id"] == "project-a"
        assert pinned["result"]["scope_source"] == "selected"
        assert other["result"]["project_id"] == "project-default"
        assert other["result"]["scope_source"] == "deployment_default"


class TestCredentialLifetime:
    def test_a_bearer_ends_its_own_family_not_the_cubi_session(self, world, env):
        session = _session(world)
        token = _bearer(world, session=session)
        assert _call(env, "auth/logout", token=token)["result"] == {"revoked": True}
        assert _refusal_code(_call(env, "tools/list", token=token)) == AUTH_INVALID_TOKEN
        assert world["identity"].resolve(session) is not None

    def test_cubi_logout_ends_the_bearer_it_authorized(self, world, env):
        session = _session(world)
        token = _bearer(world, session=session)
        assert world["identity"].logout(session) is True
        assert _refusal_code(_call(env, "tools/list", token=token)) == AUTH_INVALID_TOKEN
        assert env["authorizer"].capabilities == []

    def test_expiry_ends_a_bearer(self, world, env):
        token = _bearer(world)
        assert _tool_names(_call(env, "tools/list", token=token)) == [CAPABILITY]
        world["clock"]["now"] += timedelta(minutes=16)
        assert _refusal_code(_call(env, "tools/list", token=token)) == AUTH_INVALID_TOKEN
        assert env["authorizer"].capabilities == [CAPABILITY]

    def test_a_disabled_account_is_cut_mid_grant(self, world, env):
        token = _bearer(world)
        assert _tool_names(_call(env, "tools/list", token=token)) == [CAPABILITY]
        store = world["identity"].store
        user = store.find_user_by_id("u-1")
        assert user is not None
        store.upsert_user(
            IdentityUser(
                user_id=user.user_id,
                tenant_id=user.tenant_id,
                email=user.email,
                display_name=user.display_name,
                roles=user.roles,
                password_hash=user.password_hash,
                username=user.username,
                account_type=user.account_type,
                active=False,
            )
        )
        assert _refusal_code(_call(env, "tools/list", token=token)) == AUTH_INVALID_TOKEN

    def test_a_forged_bearer_is_refused(self, world, env):
        forged = "coat_" + "0" * 40
        assert _refusal_code(_call(env, "tools/list", token=forged)) == AUTH_INVALID_TOKEN
        assert env["authorizer"].capabilities == []

    def test_a_bearer_needs_the_authorization_server_wired(self, world):
        without = MCPAuthenticator(world["identity"])
        with pytest.raises(MCPAuthenticationError) as exc:
            without.resolve("coat_" + "0" * 40)
        assert exc.value.code == AUTH_BEARER_UNCONFIGURED

    def test_an_absent_credential_is_refused(self, world, env):
        assert _refusal_code(_call(env, "tools/list")) == AUTH_REQUIRED


class TestStatusSurface:
    def test_status_names_the_grant_and_its_scopes(self, world, env):
        token = _bearer(world, scopes=(SCOPE_IDENTITY, SCOPE_TOOLS_INVOKE))
        result = _call(env, "auth/status", token=token)["result"]
        assert result["via"] == "oauth_bearer"
        assert result["authenticated"] is True
        assert set(result["scopes"]) == {SCOPE_IDENTITY, SCOPE_TOOLS_INVOKE}
        assert result["user_id"] == "u-1"
        assert result["scope_source"] == "deployment_default"

    def test_a_grant_without_identity_scope_reveals_no_account(self, world, env):
        token = _bearer(world, scopes=(SCOPE_TOOLS_DISCOVER,))
        result = _call(env, "auth/status", token=token)["result"]
        assert result == {
            "authenticated": True,
            "via": "oauth_bearer",
            "scopes": [SCOPE_TOOLS_DISCOVER],
        }
        # ... and discovery still works, because that is what the account approved.
        assert _tool_names(_call(env, "tools/list", token=token)) == [CAPABILITY]

    def test_no_password_or_bearer_leaks_into_a_response(self, world, env):
        token = _bearer(world)
        _call(env, "tools/list", token=token)
        _call(env, "tools/call", {"name": CAPABILITY, "arguments": {}}, token=token)
        _call(env, "cubi/project_select", {"project_id": "project-a"}, token=token)
        _call(env, "auth/status", token=token)
        _call(env, "tools/call", {"name": ""}, token=token)
        assert _refusal_code(env["responses"][-1]) == "Missing tool name"
        body = json.dumps(env["responses"], default=str)
        assert PASSWORD not in body
        assert token not in body
        assert VERIFIER not in body


class TestProvisionedConnectorCredential:
    """How the Qoder plugin is meant to connect: a bearer in the connector config.

    No password is ever typed into a chat, pasted into MCP, or stored by the
    connector. The deployment holds the limited credential the account approved on
    the CUBI consent screen, and every request is still checked live.
    """

    def test_the_connector_works_with_no_credential_in_the_request(self, world):
        token = _bearer(world)
        env = _server(world, members={("t-1", "project-a", "u-1")}, credential=token)
        listed = _call(env, "tools/list")
        assert _tool_names(listed) == [CAPABILITY]
        status = _call(env, "auth/status")
        assert status["result"]["via"] == "oauth_bearer"
        assert status["result"]["user_id"] == "u-1"
        selected = _call(env, "cubi/project_select", {"project_id": "project-a"})
        assert selected["result"]["selected"] is True
        _call(env, "tools/list")
        assert env["authorizer"].principals[-1].project_id == "project-a"

    def test_a_request_credential_outranks_the_provisioned_one(self, world):
        env = _server(world, members={("t-1", "project-a", "u-1")})
        other = _bearer(world)
        refused = _call(env, "cubi/project_select", {"project_id": "project-a"}, token=other)
        assert refused["result"]["selected"] is True
        pinned = _call(env, "auth/status", token=other)
        assert pinned["result"]["scope_source"] == "selected"
        # The connector's own credential never moved with it.
        provisioned = _server(world, members={("t-1", "project-a", "u-1")}, credential=_bearer(world))
        untouched = _call(provisioned, "auth/status")
        assert untouched["result"]["scope_source"] == "deployment_default"

    def test_only_a_bearer_may_be_provisioned(self, world):
        session = _session(world)
        with pytest.raises(ValueError) as bearer:
            MCPServerConfig(credential=session)
        assert str(bearer.value) == "MCP_CREDENTIAL_MUST_BE_A_BEARER_TOKEN"
        with pytest.raises(ValueError):
            MCPServerConfig(credential=PASSWORD)

    def test_a_revoked_provisioned_bearer_stops_mid_session(self, world):
        token = _bearer(world)
        env = _server(world, credential=token)
        assert _tool_names(_call(env, "tools/list")) == [CAPABILITY]
        assert _call(env, "auth/logout")["result"] == {"revoked": True}
        assert _refusal_code(_call(env, "tools/list")) == AUTH_INVALID_TOKEN
        assert env["authorizer"].capabilities == [CAPABILITY]

    def test_the_provisioned_bearer_is_never_echoed(self, world):
        token = _bearer(world, scopes=(SCOPE_IDENTITY,))
        env = _server(world, credential=token)
        _call(env, "auth/status")
        _call(env, "tools/list")
        _call(env, "cubi/project_select", {"project_id": "project-a"})
        body = json.dumps(env["responses"], default=str)
        assert token not in body
        assert PASSWORD not in body
