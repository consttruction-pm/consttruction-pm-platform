"""The hosted MCP surface as the composed application answers it.

``test_mcp_http_routes.py`` drives the transport object directly. This file drives
``build_project_lifecycle_wsgi_app`` - the seam the production runtime calls - with
the same pieces ``deployment/production_runtime.py`` now passes: a gateway over the
real Engineering authorizer, the §9 authorization server behind it, and Workstream A's
twenty tools registered as capabilities.

Two gaps this closes. The Qoder desktop plugin's stdio connector can never be synced
to Qoder Cloud Agents, so the hosted endpoint has to exist in the composed app; and a
form tool must be reached through the same ``FormBuilderAPI`` the window calls, or the
connector would be a parallel access path. The write case is included because it is
the honest one: a ``form_create`` over MCP yields a proposal awaiting approval, never
a silent row.

The stores here are SQLite, so what this proves is the composition, not a deployed
PostgreSQL Preview. That distinction is carried into the mission report.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_form_tools import FormToolDependencies
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.form_builder_api import FormBuilderAPI
from construction_pm.form_builder_repository import SQLiteFormBuilderRepository
from construction_pm.gateway_audit_sqlite import SQLiteGatewayAuditSink
from construction_pm.gateway_engineering_authorization import EngineeringGatewayAuthorizer
from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway
from construction_pm.http.mcp_http_routes import (
    MCP_ENDPOINT,
    PROTECTED_RESOURCE_PATH,
    SESSION_HEADER,
)
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.oauth_authorization import (
    ISSUER_PATH,
    OAUTH_SCOPES,
    OAuthAuthorizationService,
)
from construction_pm.oauth_store import SQLiteOAuthStore
from construction_pm.project_collaboration import (
    ACCESS_LEVEL_WRITE,
    ProjectAccessGrant,
)
from construction_pm.qoder_capability_registration import register_tools_as_capabilities
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)


TENANT = "t-1"
PROJECT = "project-1"
USER = "u-1"
PASSWORD = "correct-horse-battery-staple"
ORIGIN = "https://cubi.test"
CLIENT_ID = "qoder-cloud-client"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)

PART_I_TOOLS = {
    "form_create",
    "form_read",
    "form_update",
    "form_validate",
    "form_preview",
    "form_clone",
    "form_compare_versions",
    "form_publish",
    "form_list",
    "form_library_search",
    "form_submission_list",
    "form_submission_read",
    "form_submission_search",
    "form_submission_validate",
    "form_report_summarize",
    "form_report_analyze",
    "form_report_compare",
    "form_approval_status",
    "form_report_export",
    "form_report_provenance",
}


class _Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class _Projects:
    def list_for_user(self, tenant_id, user_id):
        return (ProjectSummary(PROJECT, tenant_id, "Project One", 3),)

    def get_for_user(self, tenant_id, project_id, user_id):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Project One", 3)

    def create_for_user(self, tenant_id, user_id, project_id, name, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class _StubAccess:
    """The membership row the Engineering authorizer reads on every request."""

    def __init__(self) -> None:
        self.lookups: list[str] = []

    def grant_for(self, tenant_id, project_id, user_id):
        self.lookups.append(project_id)
        if (tenant_id, project_id, user_id) != (TENANT, PROJECT, USER):
            return None
        return ProjectAccessGrant(
            tenant_id=tenant_id,
            project_id=project_id,
            user_id=user_id,
            level=ACCESS_LEVEL_WRITE,
            is_owner=True,
        )


def _world():
    """A composed app plus the §9 credential a hosted Qoder would carry."""

    conn = sqlite3.connect(":memory:")
    identity_store = SQLiteIdentityStore(conn)
    identity_store.initialize()
    identity_store.upsert_user(
        IdentityUser(
            user_id=USER,
            tenant_id=TENANT,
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
    oauth = OAuthAuthorizationService(grants, identity, issuer=ORIGIN)
    oauth.register_client(
        client_name="Qoder Cloud",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )

    policy = default_project_policy()
    access = _StubAccess()
    audit = SQLiteGatewayAuditSink(conn)
    audit.initialize()
    registry = CapabilityRegistry()
    tools = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
        form_tools=FormToolDependencies(
            form_api=FormBuilderAPI(SQLiteFormBuilderRepository(conn), policy),
            authorization_policy=policy,
            project_access=access,
        ),
    )
    register_tools_as_capabilities(registry, tools)
    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=EngineeringGatewayAuthorizer(policy=policy, grants=access),
        audit_sink=audit,
        invocation_journal=audit,
    )
    session = AuthenticatedSession(
        "s-hosted", USER, TENANT, frozenset({"planner"}), NOW + timedelta(hours=1)
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=ProjectLifecycleAPI(
            ProjectLifecycleService(_Sessions(session), _Projects(), policy)
        ),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: _EmptyRegistry(),
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=policy,
        clock=_Clock(),
        identity_service=identity,
        oauth_service=oauth,
        mcp_gateway=gateway,
        mcp_project_access=access,
    )
    token = _bearer(identity, oauth)
    return {
        "app": app,
        "token": token,
        "oauth": oauth,
        "audit": audit,
        "access": access,
        "conn": conn,
        "tools": tools,
    }


class _EmptyRegistry:
    def resolve(self, reference):
        raise KeyError(reference)


class _Clock:
    def now(self) -> datetime:
        return NOW


def _bearer(identity, oauth) -> str:
    outcome = oauth.authorize(
        session_token=identity.login("hasan", PASSWORD).token,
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
    return oauth.exchange_code(
        client_id=CLIENT_ID,
        code=code,
        redirect_uri=REDIRECT_URI,
        code_verifier=VERIFIER,
    ).access_token


def _rpc(app, payload: Any, *, token: str | None = None, session: str | None = None):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": MCP_ENDPOINT,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "wsgi.input": BytesIO(body),
    }
    if token is not None:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    if session is not None:
        environ["HTTP_MCP_SESSION_ID"] = session
    captured: dict[str, Any] = {"headers": {}}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = {str(k).lower(): str(v) for k, v in headers}

    chunks = list(app(environ, start_response))
    raw = b"".join(chunks)
    return (
        int(captured["status"].split(" ", 1)[0]),
        captured["headers"],
        (json.loads(raw.decode("utf-8")) if raw else None),
    )


def _request(app, method: str, path: str, *, token: str | None = None, session=None,
             cookie: str | None = None):
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(b""),
    }
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    if token is not None:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    if session is not None:
        environ["HTTP_MCP_SESSION_ID"] = session
    captured: dict[str, str] = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["location"] = dict(headers).get("Location", "")

    chunks = list(app(environ, start_response))
    raw = b"".join(chunks)
    try:
        parsed = json.loads(raw.decode("utf-8")) if raw else None
    except json.JSONDecodeError:
        parsed = None
    return int(captured["status"].split(" ", 1)[0]), captured, parsed


def _open(world) -> str:
    status, headers, body = _rpc(
        world["app"],
        {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
        token=world["token"],
    )
    assert status == 200, body
    assert body["result"]["serverInfo"]["name"] == "cubi-gateway"
    return headers[SESSION_HEADER.lower()]


def _pin(world, session: str, *, request_id: int = 1) -> None:
    """Select the project first: every tool contract is scoped to one."""

    status, _, answer = _rpc(
        world["app"],
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "cubi/project_select",
            "params": {"project_id": PROJECT, "revision_id": "3"},
        },
        token=world["token"],
        session=session,
    )
    assert status == 200, answer
    assert answer["result"].get("isError") is None, answer


def _tool(world, session: str, name: str, arguments: dict, *, request_id: int = 2):
    return _rpc(
        world["app"],
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
        token=world["token"],
        session=session,
    )


def _payload(answer) -> dict:
    result = answer["result"]
    assert result.get("isError") is None, result
    return json.loads(result["content"][0]["text"])


def _audit(world, capability_id: str) -> list[str]:
    """The durable trail for one capability, oldest first."""

    return [
        event["event_type"]
        for event in world["audit"].read_audit(
            tenant_id=TENANT,
            organization_id=None,
            subject_id=USER,
            capability_id=capability_id,
            project_id=PROJECT,
        )
    ]


class TestTheComposedApplicationAnswers:
    def test_the_endpoint_is_mounted_on_the_composed_app(self, world_fixture):
        status, headers, body = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
            token=world_fixture["token"],
        )
        assert status == 200
        assert headers[SESSION_HEADER.lower()]
        assert body["result"]["capabilities"]["tools"]["listChanged"] is False

    def test_an_anonymous_request_never_reaches_a_capability(self, world_fixture):
        status, headers, body = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert status == 401
        assert headers["www-authenticate"].startswith("Bearer")
        assert body["error"] == "invalid_token"
        assert world_fixture["access"].lookups == []

    def test_the_family_does_not_shadow_the_lifecycle_router(self, world_fixture):
        """Mounting /api/mcp must not move any lifecycle route behind it.

        The connector's own path answers with a transport code while a signed-in
        browser still reads its projects and an unknown path still gets the
        router's ``ROUTE_NOT_FOUND``.
        """

        app = world_fixture["app"]
        status, _, body = _request(app, "GET", "/api/mcp")
        assert status == 405
        assert body["error"] == "MCP_STREAM_NOT_SUPPORTED"
        projects = _request(app, "GET", "/api/projects", cookie="s-hosted")
        assert projects[0] == 200
        assert [row["project_id"] for row in projects[2]["projects"]] == [PROJECT]
        unknown = _request(app, "GET", "/api/no-such-surface", cookie="s-hosted")
        assert (unknown[0], unknown[2]["code"]) == (404, "ROUTE_NOT_FOUND")

    def test_an_app_without_a_gateway_has_no_endpoint(self):
        """A deployment that composes no gateway gets no /api/mcp, not a dead one."""

        world = world_without_gateway()
        status, _, body = _rpc(
            world["app"],
            {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
            token=world["token"],
        )
        # The lifecycle router answers in its own shape: a code, never the
        # transport's ``error`` field, and no Mcp-Session-Id.
        assert status != 200
        assert "error" not in body
        assert body["code"] == "SESSION_REQUIRED"


class TestTheHostedConnectorWalksTheWholePath:
    def test_twenty_part_i_tools_are_discoverable_over_http(self, world_fixture):
        session = _open(world_fixture)
        status, _, listed = _rpc(
            world_fixture["app"],
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/list",
                "params": {"project_id": PROJECT},
            },
            token=world_fixture["token"],
            session=session,
        )
        assert status == 200
        names = {tool["name"] for tool in listed["result"]["tools"]}
        # An OAuth scope is not an entitlement: with no project pinned the account
        # holds nothing, so discovery is empty even for the owner of a project.
        assert names == set()
        select = _rpc(
            world_fixture["app"],
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "cubi/project_select",
                "params": {"project_id": PROJECT, "revision_id": "3"},
            },
            token=world_fixture["token"],
            session=session,
        )
        assert select[2]["result"]["selected"] is True
        status, _, listed = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
            token=world_fixture["token"],
            session=session,
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert PART_I_TOOLS.issubset(names), sorted(PART_I_TOOLS - names)
        for tool in listed["result"]["tools"]:
            assert tool["inputSchema"]["type"] == "object"
            assert tool["description"]

    def test_a_read_tool_answers_from_the_real_library(self, world_fixture):
        session = _open(world_fixture)
        _pin(world_fixture, session)
        status, _, answer = _tool(world_fixture, session, "form_list", {})
        assert status == 200
        payload = _payload(answer)
        assert payload["kind"] == "form_template_list"
        assert payload["library"] == "project"
        assert isinstance(payload["templates"], list)
        assert payload["contract_version"] == "cubi-form-builder-api.v1"
        assert _audit(world_fixture, "form_list") == [
            "invocation_started",
            "invocation_succeeded",
        ]
        # The permission decision was made per call, off the membership row.
        assert world_fixture["access"].lookups.count(PROJECT) >= 1

    def test_a_write_tool_creates_a_draft_it_cannot_publish(self, world_fixture):
        # FORM-01 is a real write on the real form library, and the boundary the
        # mission demands is that the write stops at a draft an authorized human
        # has to review: no published version, no approval, no project data.
        session = _open(world_fixture)
        _pin(world_fixture, session)
        status, _, answer = _tool(
            world_fixture,
            session,
            "form_create",
            {"prompt": "A daily site safety checklist with photos"},
        )
        assert status == 200
        payload = _payload(answer)
        assert payload["kind"] == "form_template"
        assert payload["status"] == "draft"
        assert payload["published_version"] is None
        assert payload["created_by"] == USER
        assert payload["draft_origin"]["publishes_or_approves"] is False
        assert payload["draft_origin"]["external_provider"] is False
        _, _, listed = _tool(world_fixture, session, "form_list", {}, request_id=3)
        assert payload["template_id"] in {
            template["template_id"] for template in _payload(listed)["templates"]
        }
        assert _audit(world_fixture, "form_create") == [
            "invocation_started",
            "invocation_succeeded",
        ]
        rows = world_fixture["conn"].execute(
            "SELECT status, response_json IS NOT NULL FROM ai_gateway_invocation_idempotency"
            " WHERE capability_id = 'form_create'"
        ).fetchall()
        assert rows == [("succeeded", 1)], "the write left no durable replay claim"

    def test_revoking_the_bearer_ends_the_connection_immediately(self, world_fixture):
        session = _open(world_fixture)
        _pin(world_fixture, session)
        assert world_fixture["oauth"].revoke_own_token(world_fixture["token"]) == {
            "revoked": True
        }
        _, _, after = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            token=world_fixture["token"],
            session=session,
        )
        assert after["error"]["message"] == "MCP_AUTHENTICATION_INVALID_TOKEN"


@pytest.fixture(name="world_fixture")
def _world_fixture():
    world = _world()
    yield world
    world["conn"].close()


def world_without_gateway():
    """The same app, composed by a deployment that passes no gateway."""

    conn = sqlite3.connect(":memory:")
    identity_store = SQLiteIdentityStore(conn)
    identity_store.initialize()
    identity_store.upsert_user(
        IdentityUser(
            user_id=USER,
            tenant_id=TENANT,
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
    oauth = OAuthAuthorizationService(grants, identity, issuer=ORIGIN)
    oauth.register_client(
        client_name="Qoder Cloud",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )
    policy = default_project_policy()
    session = AuthenticatedSession(
        "s-hosted", USER, TENANT, frozenset({"planner"}), NOW + timedelta(hours=1)
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=ProjectLifecycleAPI(
            ProjectLifecycleService(_Sessions(session), _Projects(), policy)
        ),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: _EmptyRegistry(),
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=policy,
        clock=_Clock(),
        identity_service=identity,
        oauth_service=oauth,
    )
    return {"app": app, "token": _bearer(identity, oauth), "conn": conn}


class TestTheHostedDiscoveryChainCloses:
    """What a connector needs before it can hold a token: discovery, not typed URLs.

    Qoder stores the credential itself, which means it has to find §9 on its own. Two
    answers make that possible on one origin: the RFC 9728 document this family now
    serves, and the 401 challenge that points at it. The legs below read them through
    the composed WSGI app, so a mount that only exists on the transport object fails.
    """

    @staticmethod
    def _read(app, method: str, path: str, *, token: str | None = None):
        body = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
            .encode("utf-8")
            if method == "POST"
            else b""
        )
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": path,
            "QUERY_STRING": "",
            "CONTENT_LENGTH": str(len(body)),
            "CONTENT_TYPE": "application/json",
            "wsgi.input": BytesIO(body),
        }
        if token is not None:
            environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        captured: dict[str, Any] = {}

        def start_response(status, headers):
            captured["status"] = status
            captured["headers"] = {str(k).lower(): str(v) for k, v in headers}

        raw = b"".join(app(environ, start_response))
        return (
            int(captured["status"].split(" ", 1)[0]),
            captured["headers"],
            (json.loads(raw.decode("utf-8")) if raw else None),
        )

    def test_the_composed_app_publishes_the_protection_metadata(self, world_fixture):
        status, headers, body = self._read(
            world_fixture["app"], "GET", PROTECTED_RESOURCE_PATH
        )
        assert status == 200, body
        assert body["resource"] == f"{ORIGIN}{MCP_ENDPOINT}"
        assert body["authorization_servers"] == [ORIGIN]
        assert sorted(body["scopes_supported"]) == sorted(OAUTH_SCOPES)
        assert headers["access-control-allow-origin"] == "*"
        assert headers["cache-control"] == "no-store"

    def test_the_refusal_leads_to_a_document_the_same_app_answers(
        self, world_fixture
    ):
        """Follow the chain a client follows: 401 -> metadata -> authorization server."""

        status, headers, _ = self._read(world_fixture["app"], "POST", MCP_ENDPOINT)
        assert status == 401
        challenge = headers["www-authenticate"]
        pointer = challenge.split('resource_metadata="', 1)[1].split('"', 1)[0]
        assert pointer == f"{ORIGIN}{PROTECTED_RESOURCE_PATH}"
        doc_status, _, document = self._read(
            world_fixture["app"], "GET", PROTECTED_RESOURCE_PATH
        )
        assert doc_status == 200
        assert document["authorization_servers"] == [ORIGIN]
        as_status, _, metadata = self._read(world_fixture["app"], "GET", ISSUER_PATH)
        assert as_status == 200
        # One authority: the origin the resource names is the origin that issues tokens.
        assert metadata["issuer"] == document["authorization_servers"][0]
        # And the chain stops being a promise the deployment does not keep: a hosted
        # composition that refuses dynamic registration leaves the member out, so an
        # MCP client goes straight to an operator-registered client instead of
        # discovering the endpoint and then being refused by it.
        assert "registration_endpoint" not in metadata, metadata

    def test_a_bearer_only_read_of_the_document_needs_no_credential(
        self, world_fixture
    ):
        """Discovery runs before any account exists, so it must not demand one."""

        for path in (PROTECTED_RESOURCE_PATH, PROTECTED_RESOURCE_PATH + MCP_ENDPOINT):
            status, _, body = self._read(world_fixture["app"], "GET", path)
            assert status == 200, (path, body)
            assert body["resource"] == f"{ORIGIN}{MCP_ENDPOINT}"

    def test_the_document_does_not_shadow_the_lifecycle_router(self, world_fixture):
        status, _, body = self._read(
            world_fixture["app"], "GET", "/api/health/ready"
        )
        assert status == 200
        assert body["status"] == "ready"
        missing = self._read(world_fixture["app"], "GET", "/.well-known/no-such-document")
        assert missing[0] != 200
