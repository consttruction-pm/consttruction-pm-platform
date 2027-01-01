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
the honest one: ``_world`` composes the same ``HostedWriteApprovalGate`` as
``mcp_server_cli._compose``, so a ``form_create`` over MCP yields a proposal awaiting a
distinct human decision, never a silent row - and the draft it eventually creates is
still one a human has to publish.

The stores here are SQLite, so what this proves is the composition, not a deployed
PostgreSQL Preview. That distinction is carried into the mission report.
"""
from __future__ import annotations

import io
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_boundary import (
    AIActionApprovalPolicy,
    ReferenceAIToolPermissionAdapter,
)
from construction_pm.ai_action_form_tools import FormToolDependencies
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    SQLiteAIActionRuntimeStore,
)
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
from construction_pm.mcp_authentication import MCPAuthenticator
from construction_pm.mcp_server import build_server_config, run_mcp_server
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
from construction_pm.qoder_hosted_approval import (
    GatewayAuthorizerAIActionAdapter,
    HostedWriteApprovalGate,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)


TENANT = "t-1"
PROJECT = "project-1"
OTHER_PROJECT = "project-2"
USER = "u-1"
OTHER_USER = "u-2"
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
    """The deployment's project repository - the read the product's own project list performs.

    Two surfaces, one source: the browser's ``/api/projects`` and the connector's project context
    both come from these rows, so a test that wants an account with no membership, or with several,
    changes the rows rather than the resolution. ``revision`` on each row is that project's data
    version, which is what the resolved context carries.
    """

    def __init__(self, rows: dict[str, tuple[ProjectSummary, ...]] | None = None) -> None:
        self.rows = (
            dict(rows)
            if rows is not None
            else {USER: (ProjectSummary(PROJECT, TENANT, "Project One", 3),)}
        )
        # What the connector asked the store for. Proof that the project came from the account's own
        # membership and not from anything the request named.
        self.queries: list[tuple[str, str]] = []

    def list_for_user(self, tenant_id, user_id):
        self.queries.append((tenant_id, user_id))
        return tuple(
            row for row in self.rows.get(user_id, ()) if row.tenant_id == tenant_id
        )

    def get_for_user(self, tenant_id, project_id, user_id):
        return next(
            (
                row
                for row in self.rows.get(user_id, ())
                if row.project_id == project_id and row.tenant_id == tenant_id
            ),
            None,
        )

    def create_for_user(self, tenant_id, user_id, project_id, name, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class _StubAccess:
    """The membership row the Engineering authorizer reads on every request."""

    def __init__(self, projects: tuple[str, ...] = (PROJECT,)) -> None:
        self.projects = set(projects)
        self.lookups: list[str] = []

    def grant_for(self, tenant_id, project_id, user_id):
        self.lookups.append(project_id)
        if (tenant_id, user_id) != (TENANT, USER) or project_id not in self.projects:
            return None
        return ProjectAccessGrant(
            tenant_id=tenant_id,
            project_id=project_id,
            user_id=user_id,
            level=ACCESS_LEVEL_WRITE,
            is_owner=True,
        )


def _world(
    *,
    rows: dict[str, tuple[ProjectSummary, ...]] | None = None,
    grants: tuple[str, ...] = (PROJECT,),
    with_reader: bool = True,
):
    """A composed app plus the §9 credential a hosted Qoder would carry.

    ``rows`` are the account's membership rows, ``grants`` the projects the Engineering authorizer
    answers for, and ``with_reader`` whether the deployment handed the transport its project
    repository at all - the shape a composition that predates the context resolution had.
    """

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
    # A second account in the same tenancy that belongs to no project. It is the control that shows
    # a resolution from membership is not an open door.
    identity_store.upsert_user(
        IdentityUser(
            user_id=OTHER_USER,
            tenant_id=TENANT,
            email="mara@cubi.test",
            display_name="Mara",
            roles=frozenset({"viewer"}),
            password_hash=hash_password(PASSWORD),
            username="mara",
            account_type="pro_user",
        )
    )
    identity = IdentityService(identity_store, csrf_secret="c" * 40)
    grants_store = SQLiteOAuthStore(conn)
    grants_store.initialize()
    oauth = OAuthAuthorizationService(grants_store, identity, issuer=ORIGIN)
    oauth.register_client(
        client_name="Qoder Cloud",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )

    policy = default_project_policy()
    access = _StubAccess(grants)
    projects = _Projects(rows)
    audit = SQLiteGatewayAuditSink(conn)
    audit.initialize()
    registry = CapabilityRegistry()
    transaction_manager = SQLiteTransactionManager(conn)
    tools = build_ai_action_tools(
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=transaction_manager,
        form_tools=FormToolDependencies(
            form_api=FormBuilderAPI(SQLiteFormBuilderRepository(conn), policy),
            authorization_policy=policy,
            project_access=access,
        ),
    )
    authorizer = EngineeringGatewayAuthorizer(policy=policy, grants=access)
    # §10/§11: the hosted write path is the connector's own composition, so this app registers the
    # tools behind ``HostedWriteApprovalGate`` exactly as ``mcp_server_cli._compose`` does. Two
    # runtimes share one register here because that is what the deployment is: the connector proposes
    # and executes through the Gateway authorizer, while the human decision belongs to the
    # application's own runtime over the same ``ai_action_proposals`` table.
    action_store = SQLiteAIActionRuntimeStore(conn)
    hosted_runtime = AIActionRuntime(
        store=action_store,
        permission_adapter=GatewayAuthorizerAIActionAdapter(
            registry=registry, authorizer=authorizer
        ),
        audit_sink=action_store,
        tools=tools,
        transaction_manager=transaction_manager,
        approval_policy=AIActionApprovalPolicy(allow_self_approval=False),
    )
    human_runtime = AIActionRuntime(
        store=action_store,
        permission_adapter=ReferenceAIToolPermissionAdapter({t.tool_name for t in tools}),
        audit_sink=action_store,
        tools=tools,
        transaction_manager=transaction_manager,
        approval_policy=AIActionApprovalPolicy(allow_self_approval=False),
    )
    register_tools_as_capabilities(
        registry,
        tools,
        approval_gate=HostedWriteApprovalGate(runtime=hosted_runtime),
    )
    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=authorizer,
        audit_sink=audit,
        invocation_journal=audit,
    )
    session = AuthenticatedSession(
        "s-hosted", USER, TENANT, frozenset({"planner"}), NOW + timedelta(hours=1)
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=ProjectLifecycleAPI(
            ProjectLifecycleService(_Sessions(session), projects, policy)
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
        mcp_project_reader=projects if with_reader else None,
    )
    token = _bearer(identity, oauth)
    return {
        "app": app,
        "token": token,
        "oauth": oauth,
        "identity": identity,
        "audit": audit,
        "access": access,
        "projects": projects,
        "gateway": gateway,
        "conn": conn,
        "tools": tools,
        "hosted_runtime": hosted_runtime,
        "human_runtime": human_runtime,
        "registry": registry,
    }


def _propose(world, session: str, name: str, arguments: dict, *, request_id: int = 2):
    """One hosted ``tools/call`` of a write, returned as the pending envelope it must be."""

    status, _, answer = _tool(world, session, name, arguments, request_id=request_id)
    assert status == 200, answer
    payload = _payload(answer)
    assert payload["kind"] == "approval_required", payload
    assert payload["requires_human_approval"] is True
    return payload


def _approve(
    world, proposal_id: str, *, revision: str = "3", project: str = PROJECT, subject: str = OTHER_USER
) -> str:
    """The human half: a distinct subject decides on the application's own runtime.

    ``OTHER_USER`` is the second identity in this composition. Deciding as ``USER`` would be the
    model approving its own request, which the connector's policy forbids - the leg
    :func:`test_a_write_needs_a_human_this_composition_does_not_have` shows that refusal.
    """

    world["human_runtime"].decide(
        AIActionRuntimeContext(
            subject_id=subject,
            tenant_id=TENANT,
            project_id=project,
            project_revision_id=revision,
            roles=frozenset({"planner"}),
            session_id="s-human",
        ),
        proposal_id,
        approved=True,
    )
    return proposal_id


def _proposal_rows(world) -> list[tuple]:
    return world["conn"].execute(
        "SELECT proposal_id, status, json_extract(proposal_json, '$.tool_name'), "
        "project_revision_id, idempotency_key FROM ai_action_proposals ORDER BY rowid"
    ).fetchall()


def _drafts(world) -> list[tuple]:
    """What the real form library holds, read straight from the store the window uses."""

    return world["conn"].execute(
        "SELECT template_id, status FROM form_template_head ORDER BY rowid"
    ).fetchall()


class _EmptyRegistry:
    def resolve(self, reference):
        raise KeyError(reference)


class _Clock:
    def now(self) -> datetime:
        return NOW


def _bearer(identity, oauth, *, username: str = "hasan") -> str:
    outcome = oauth.authorize(
        session_token=identity.login(username, PASSWORD).token,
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


def _audit(world, capability_id: str, *, project_id: str = PROJECT) -> list[str]:
    """The durable trail for one capability, oldest first."""

    return [
        event["event_type"]
        for event in world["audit"].read_audit(
            tenant_id=TENANT,
            organization_id=None,
            subject_id=USER,
            capability_id=capability_id,
            project_id=project_id,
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
                # A project named by the caller is not a project the caller gets. The request asks
                # for one this account has no row in, and the answer has to stay the account's own.
                "params": {"project_id": "project-stranger"},
            },
            token=world_fixture["token"],
            session=session,
        )
        assert status == 200
        names = {tool["name"] for tool in listed["result"]["tools"]}
        # Nothing is pinned and nothing was selected: the account's single membership row is the
        # context. Before this resolution existed the same call answered ``{"tools": []}``, and a
        # connector showing ``ready`` with zero tools was indistinguishable from an account that
        # holds nothing.
        assert PART_I_TOOLS.issubset(names), sorted(PART_I_TOOLS - names)
        assert "project-stranger" not in world_fixture["access"].lookups
        assert world_fixture["projects"].queries == [(TENANT, USER)]
        for tool in listed["result"]["tools"]:
            assert tool["inputSchema"]["type"] == "object"
            assert tool["description"]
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
        # Selecting the project the account was already served from widens nothing: discovery is the
        # permission filters' answer, not a knob.
        assert {tool["name"] for tool in listed["result"]["tools"]} == names

    def test_the_hosted_set_is_counted_on_its_own_and_only_writes_are_gated(self, world_fixture):
        """§4/§6: the deployed composition's own numbers, read off a real ``tools/list``.

        A tool existing in ``build_ai_action_tools`` says nothing about this transport: the world above
        composes the stores and the form bag this app has, and nothing else, so 27 ids are discoverable
        where the preview assistant boots 78 and the stdio connector registers 70
        (``tests/architecture/test_assistant_surface_census.py``). What has to hold for *this* surface is
        that every id is one the catalog measured, and that the gated set is exactly the write half.
        """

        session = _open(world_fixture)
        names = _names(_list(world_fixture, session)[1])
        from construction_pm.ai_action_output_schemas import OUTPUT_SCHEMAS

        assert len(names) == 27, sorted(names)
        # ``cubi_project_select`` is the transport's own tool: it picks a project, so it has no AI
        # action runtime call and no measured answer shape. Everything else is catalogued.
        assert names - set(OUTPUT_SCHEMAS) == {"cubi_project_select"}, sorted(
            names - set(OUTPUT_SCHEMAS)
        )
        contracts = {c.capability_id: c for c in world_fixture["registry"].snapshot()}
        gated = sorted(name for name in names if name in contracts
                       and contracts[name].side_effect != "none")
        assert gated == [
            "form_clone",
            "form_create",
            "form_publish",
            "form_submission_write",
            "form_update",
            "form_workflow",
        ], gated
        for name in gated:
            assert contracts[name].approval_mode == "human", name
            assert contracts[name].idempotent is False, name
        assert not [
            name
            for name in names
            if name in contracts and contracts[name].side_effect == "none"
            and contracts[name].approval_mode == "human"
        ], "a read on the hosted surface carries an approval gate"
        for tool in _list(world_fixture, session)[1]["result"]["tools"]:
            assert tool["description"]
            assert tool["inputSchema"]["type"] == "object"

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
        # FORM-01 is a real write on the real form library, and the boundary the mission demands is
        # twice over: the hosted call may not mutate anything until a human has approved *this*
        # proposal (§10/§11), and the write itself stops at a draft an authorized human still has to
        # review - no published version, no approval, no project data.
        session = _open(world_fixture)
        _pin(world_fixture, session)
        pending = _propose(
            world_fixture,
            session,
            "form_create",
            {"prompt": "A daily site safety checklist with photos"},
            request_id=2,
        )
        assert pending["status"] == "proposed"
        assert pending["tool_name"] == "form_create"
        assert pending["payload_keys"] == sorted(
            {"library", "locale", "prompt", "template_id"}
        ), "the answer must name the arguments it is about, and only their keys"
        assert "A daily site safety checklist with photos" not in json.dumps(pending)
        assert _drafts(world_fixture) == [], "the hosted call mutated the library on its own authority"
        assert [row[1] for row in _proposal_rows(world_fixture)] == ["proposed"]

        _approve(world_fixture, pending["proposal_id"])
        status, _, answer = _tool(
            world_fixture,
            session,
            "form_create",
            {"prompt": "A daily site safety checklist with photos"},
            request_id=3,
        )
        assert status == 200
        payload = _payload(answer)
        assert payload["kind"] == "form_template"
        assert payload["status"] == "draft"
        assert payload["published_version"] is None
        assert payload["created_by"] == USER
        assert payload["draft_origin"]["publishes_or_approves"] is False
        assert payload["draft_origin"]["external_provider"] is False
        _, _, listed = _tool(world_fixture, session, "form_list", {}, request_id=4)
        assert payload["template_id"] in {
            template["template_id"] for template in _payload(listed)["templates"]
        }
        assert _audit(world_fixture, "form_create") == [
            "invocation_started",
            "invocation_succeeded",
            "invocation_started",
            "invocation_succeeded",
        ]
        assert [row[1] for row in _proposal_rows(world_fixture)] == ["executed"]
        rows = world_fixture["conn"].execute(
            "SELECT status, response_json IS NOT NULL FROM ai_gateway_invocation_idempotency"
            " WHERE capability_id = 'form_create'"
        ).fetchall()
        assert rows == [("succeeded", 1), ("succeeded", 1)], "a write left no durable replay claim"

    def test_a_repeated_write_over_mcp_is_one_intent_not_a_second_attempt_to_mutate(
        self, world_fixture
    ):
        """§2.A and §10 together: the transport never replays, the approval record is what coalesces.

        ``UniversalCapabilityGateway`` answers a retry from the journal only when
        ``invocation_journal.begin_invocation`` recognises the key, and those rules are real
        (``tests/test_gateway_audit_sqlite.py::TestWriteJournal``). What defeats them sits one layer
        above this stack: ``mcp_server.MCPServer._handle_tools_call`` builds
        ``idempotency_key = f"mcp-{uuid.uuid4().hex}"`` per request, so an identical resend arrives
        with a key nobody has claimed - the two distinct claims below are that fact, and both
        attempts really did reach the executor. What they reached is the approval gate, which keys
        its proposal by a digest of the exact operation, so the second attempt answers the same open
        intent instead of stacking a second one, and the library still holds nothing.

        Only after a distinct human decides does an attempt mutate, and once it has, a resend of the
        same intent replays that stored answer rather than trying the write a second time. Each call
        is recorded by the Gateway as ``invocation_succeeded`` because the *call* did succeed: what
        distinguishes them is not the transport status but whether the handler ran, which the
        ``_drafts`` census below reads off the real form library.
        """

        session = _open(world_fixture)
        _pin(world_fixture, session)
        arguments = {"prompt": "Weekly formwork inspection card"}
        first = _propose(world_fixture, session, "form_create", arguments, request_id=2)
        resend = _propose(world_fixture, session, "form_create", arguments, request_id=3)

        assert first["proposal_id"] == resend["proposal_id"], "an unapproved retry stacked intents"
        assert _drafts(world_fixture) == []
        claims = world_fixture["conn"].execute(
            "SELECT idempotency_key, status FROM ai_gateway_invocation_idempotency"
            " WHERE capability_id = 'form_create' ORDER BY rowid"
        ).fetchall()
        assert [status for _key, status in claims] == ["succeeded", "succeeded"], claims
        keys = {key for key, _status in claims}
        assert len(keys) == 2, claims
        assert all(key.startswith("mcp-") for key in keys), keys

        _approve(world_fixture, first["proposal_id"])
        created = _payload(
            _tool(world_fixture, session, "form_create", arguments, request_id=4)[2]
        )
        assert created["kind"] == "form_template"
        assert created["status"] == "draft"
        landed = _drafts(world_fixture)
        assert len(landed) == 1 and landed[0][0] == created["template_id"]

        again = _payload(_tool(world_fixture, session, "form_create", arguments, request_id=5)[2])
        assert again == created, "a resend of a landed write must answer from the proposal, not re-run"
        assert _drafts(world_fixture) == landed, "the retry created a second template"
        assert [row[1] for row in _proposal_rows(world_fixture)] == ["executed"]
        assert _audit(world_fixture, "form_create") == [
            "invocation_started",
            "invocation_succeeded",
        ] * 4

        contract = world_fixture["gateway"].registry.get("form_create", "1.0")
        assert contract.side_effect == "write"
        assert contract.idempotent is False, (
            "the dedup above is the approval record's, not a property of the capability"
        )

    def test_a_write_whose_arguments_changed_needs_its_own_approval(self, world_fixture):
        """§6 on the hosted surface: the confirmation is bound to the exact parameters."""

        session = _open(world_fixture)
        _pin(world_fixture, session)
        approved_for = _propose(
            world_fixture,
            session,
            "form_create",
            {"prompt": "Weekly formwork inspection card"},
            request_id=2,
        )
        _approve(world_fixture, approved_for["proposal_id"])

        changed = _propose(
            world_fixture,
            session,
            "form_create",
            {"prompt": "Weekly formwork inspection card and photos"},
            request_id=3,
        )

        assert changed["proposal_id"] != approved_for["proposal_id"]
        assert changed["status"] == "proposed"
        assert _drafts(world_fixture) == [], "an approval for one argument set executed another"
        assert [row[1] for row in _proposal_rows(world_fixture)] == ["approved", "proposed"]

    def test_two_distinct_writes_over_mcp_leave_two_answers_not_one(self, world_fixture):
        """The other half of the same measurement: two intents are two approvals and two effects.

        Two prompts, sent one after the other, are two digests, so the gate that coalesces a retry
        must not merge them; each needs its own human decision, and approving one does not carry the
        other. A transport that reused the first key would have answered the second call from the
        journal - which is what a host would read as idempotency, and what the contract refuses to
        claim.
        """

        session = _open(world_fixture)
        _pin(world_fixture, session)
        one_intent = _propose(
            world_fixture, session, "form_create", {"prompt": "Concrete pour continuity card"}
        )
        two_intent = _propose(
            world_fixture,
            session,
            "form_create",
            {"prompt": "Rebar cover sign-off card"},
            request_id=3,
        )
        assert one_intent["proposal_id"] != two_intent["proposal_id"]
        assert _drafts(world_fixture) == []
        # One approval is not a licence for the intent it was not about.
        _approve(world_fixture, one_intent["proposal_id"])
        still_waiting = _propose(
            world_fixture,
            session,
            "form_create",
            {"prompt": "Rebar cover sign-off card"},
            request_id=4,
        )
        assert still_waiting["proposal_id"] == two_intent["proposal_id"]
        assert _drafts(world_fixture) == []

        _approve(world_fixture, two_intent["proposal_id"])
        one = _payload(
            _tool(
                world_fixture,
                session,
                "form_create",
                {"prompt": "Concrete pour continuity card"},
                request_id=5,
            )[2]
        )
        two = _payload(
            _tool(
                world_fixture,
                session,
                "form_create",
                {"prompt": "Rebar cover sign-off card"},
                request_id=6,
            )[2]
        )

        assert one["kind"] == two["kind"] == "form_template"
        assert one["template_id"] != two["template_id"]
        assert one["title"] != two["title"]

        _, _, listed = _tool(world_fixture, session, "form_list", {}, request_id=7)
        titles = {template["template_id"]: template["title"] for template in _payload(listed)["templates"]}
        assert {one["template_id"], two["template_id"]} <= set(titles)

        claims = world_fixture["conn"].execute(
            "SELECT idempotency_key, status FROM ai_gateway_invocation_idempotency"
            " WHERE capability_id = 'form_create'"
        ).fetchall()
        assert [status for _key, status in claims] == ["succeeded"] * 5
        assert len({key for key, _status in claims}) == 5

    def test_revoking_the_bearer_ends_the_connection_immediately(self, world_fixture):
        session = _open(world_fixture)
        _pin(world_fixture, session)
        assert world_fixture["oauth"].revoke_own_token(world_fixture["token"]) == {
            "revoked": True
        }
        status, headers, after = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            token=world_fixture["token"],
            session=session,
        )
        # Refused at the transport, on the composed application, before the session is read: the
        # grant behind the header no longer resolves, so the connection has no more rights than an
        # anonymous POST on the same path. The 401 still carries the RFC 9728 pointer, which is how
        # a connector learns to reauthorize rather than retry.
        assert status == 401
        assert after["error"] == "invalid_token"
        assert headers["www-authenticate"].startswith("Bearer")
        assert "resource_metadata=" in headers["www-authenticate"]
        # Even a method that needs no identity is gone with it.
        assert _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 3, "method": "ping", "params": {}},
            token=world_fixture["token"],
            session=session,
        )[0] == 401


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


# ---------------------------------------------------------------------------
# The project a hosted session is served from.
#
# Measured on the deployed preview: three Qoder rows - ``cubi-gateway-hosted``,
# ``cubi-gateway-live`` and the plugin's stdio row - each reported ``ready`` with ``tools/list``
# answering zero tools. The cause was structural, not an OAuth or an environment gap: every CUBI
# contract is registered with ``scope = "tenant/project"``, and both ``ai_gateway._scope_available``
# and ``EngineeringGatewayAuthorizer.allowed`` refuse a principal whose ``project_id`` is blank.
# The Streamable-HTTP transport was mounted with no deployment pin and no way to read the caller's
# memberships, so an account that *was* a member of a project got the same bytes as an account that
# is a member of nothing. ``mcp_project_context.resolve_project_context`` is the shared answer, and
# the legs below are the seven things the fix has to prove - over the composed app, not over a stub.
# ---------------------------------------------------------------------------


def _open_with(world, token: str) -> str:
    status, headers, body = _rpc(
        world["app"],
        {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
        token=token,
    )
    assert status == 200, body
    return headers[SESSION_HEADER.lower()]


def _list(world, session: str, *, token: str | None = None, params: dict | None = None,
          request_id: int = 1):
    """``tools/list`` as a hosted connector sends it: ``(status, answer)``."""

    status, _, answer = _rpc(
        world["app"],
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/list",
            "params": dict(params or {}),
        },
        token=token or world["token"],
        session=session,
    )
    return status, answer


def _names(answer) -> set:
    assert "result" in answer, answer
    return {tool["name"] for tool in answer["result"]["tools"]}


def _refusal(answer):
    """``(code, data)`` of a JSON-RPC refusal, so a leg asserts on the name and not on prose."""

    message = answer["error"]["message"]
    return message.split(":", 1)[0], (answer["error"].get("data") or {})


def _select(world, session: str, project_id: str, *, revision, request_id: int = 2):
    params: dict = {"project_id": project_id}
    if revision is not None:
        params["revision_id"] = revision
    return _rpc(
        world["app"],
        {"jsonrpc": "2.0", "id": request_id, "method": "cubi/project_select", "params": params},
        token=world["token"],
        session=session,
    )


class TestTheHostedProjectContextIsResolved:
    def test_one_an_unpinned_member_is_resolved_from_its_membership_row(self, world_fixture):
        """1: an authenticated member gets a project from its own membership, not from the request."""

        session = _open(world_fixture)
        status, answer = _list(world_fixture, session)
        assert status == 200
        assert PART_I_TOOLS.issubset(_names(answer)), sorted(PART_I_TOOLS - _names(answer))
        # The read that produced the context is the product's own, keyed by the *resolved identity* -
        # not by anything the caller named.
        assert world_fixture["projects"].queries == [(TENANT, USER)]
        assert world_fixture["access"].lookups.count(PROJECT) >= 1

        _, _, status_body = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 2, "method": "auth/status", "params": {}},
            token=world_fixture["token"],
            session=session,
        )
        result = status_body["result"]
        # 7: the payload distinguishes "ready" from "served". ``scope_source`` keeps its old meaning
        # - where the config scope came from - and ``context_*`` says what discovery actually used.
        assert result["scope_source"] == "deployment_default"
        assert result["project_id"] is None
        assert result["context_source"] == "membership"
        assert result["context_project_id"] == PROJECT
        assert result["context_revision_id"] == "3"
        assert result["membership_count"] == 1
        assert "context_refusal" not in result, result

    def test_one_the_revision_travels_with_its_own_project(self, world_fixture):
        """The revision is read off the same row as the id, never from a second source."""

        world_fixture["projects"].rows[USER] = (
            ProjectSummary(PROJECT, TENANT, "Project One", 11),
        )
        session = _open(world_fixture)
        _, _, status_body = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 1, "method": "auth/status", "params": {}},
            token=world_fixture["token"],
            session=session,
        )
        assert status_body["result"]["context_revision_id"] == "11"
        assert status_body["result"]["context_project_id"] == PROJECT

    def test_two_stdio_and_http_discover_the_same_catalog_for_one_context(self, world_fixture):
        """2: same account, same project, same permissions - two transports, one answer."""

        world = world_fixture
        http_names = _names(_list(world, _open(world))[1])
        assert PART_I_TOOLS.issubset(http_names)

        stdin = io.BytesIO(
            b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
            b'{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}\n'
        )
        stdout = io.BytesIO()
        run_mcp_server(
            world["gateway"],
            # No project id and no revision: exactly the hosted shape, reached through the same
            # canonical builder so neither transport can define "unpinned" for itself.
            build_server_config(credential=world["token"]),
            authenticator=MCPAuthenticator(world["identity"], oauth_service=world["oauth"]),
            project_access=world["access"],
            project_reader=world["projects"],
            stdin=stdin,
            stdout=stdout,
        )
        replies = [
            json.loads(line)
            for line in stdout.getvalue().decode("utf-8").splitlines()
            if line.strip()
        ]
        assert len(replies) == 2, replies
        stdio_names = _names(replies[1])
        assert stdio_names, "the stdio loop discovered nothing to compare"
        assert stdio_names == http_names, stdio_names ^ http_names

    def test_three_an_authorized_tool_runs_over_http_with_nothing_selected(self, world_fixture):
        """3: a real invocation, not a count - and a write, which also needs the revision."""

        session = _open(world_fixture)
        status, _, read = _tool(world_fixture, session, "form_list", {})
        assert status == 200
        assert _payload(read)["kind"] == "form_template_list"

        pending = _propose(
            world_fixture,
            session,
            "form_create",
            {"prompt": "A weekly plant inspection sheet"},
            request_id=3,
        )
        # A write is refused outright without a revision (GATEWAY_REVISION_REQUIRED), so reaching the
        # point where an intent is registered at all - and registered at the revision the membership
        # row carries, not a default - is what proves the unpinned session resolved one.
        assert pending["project_revision_id"] == "3"
        assert "GATEWAY_REVISION_REQUIRED" not in json.dumps(pending)
        _approve(world_fixture, pending["proposal_id"], revision="3")
        status, _, created = _tool(
            world_fixture,
            session,
            "form_create",
            {"prompt": "A weekly plant inspection sheet"},
            request_id=4,
        )
        assert status == 200
        payload = _payload(created)
        assert payload["kind"] == "form_template"
        assert payload["status"] == "draft"
        assert payload["created_by"] == USER
        assert _audit(world_fixture, "form_create") == [
            "invocation_started",
            "invocation_succeeded",
            "invocation_started",
            "invocation_succeeded",
        ]

    def test_a_write_needs_a_human_this_composition_does_not_have(self, world_fixture):
        """§6: with no second approver, the hosted write stays a proposal forever.

        The caller is the only identity that asked for the change, and the connector composes
        ``AIActionApprovalPolicy(allow_self_approval=False)`` (:file:`mcp_server_cli.py:515`), so the
        decision the model could obtain for itself is refused and nothing reaches the form library.
        """

        session = _open(world_fixture)
        _pin(world_fixture, session)
        pending = _propose(
            world_fixture,
            session,
            "form_create",
            {"prompt": "A checklist nobody reviewed"},
            request_id=2,
        )
        from construction_pm.ai_action_runtime import AIActionRuntimeError

        with pytest.raises(AIActionRuntimeError) as refused:
            _approve(world_fixture, pending["proposal_id"], subject=USER)

        assert str(refused.value) == "AI_ACTION_SELF_APPROVAL_FORBIDDEN"
        answer = _payload(_tool(
            world_fixture,
            session,
            "form_create",
            {"prompt": "A checklist nobody reviewed"},
            request_id=3,
        )[2])
        assert answer["kind"] == "approval_required"
        assert _drafts(world_fixture) == [], "the caller approved its own write and it ran"

    def test_four_a_non_member_sees_no_tool_and_runs_no_tool(self, world_fixture):
        """4: another account in the same tenancy gets neither the catalog nor the data."""

        world = world_fixture
        stranger = _bearer(world["identity"], world["oauth"], username="mara")
        assert stranger != world["token"]
        session = _open_with(world, stranger)
        _, listed = _list(world, session, token=stranger)
        code, data = _refusal(listed)
        assert code == "MCP_PROJECT_MEMBERSHIP_REQUIRED"
        assert data["membership_count"] == 0
        assert data["next_step"] == "cubi/project_select"

        called = _rpc(
            world["app"],
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "form_list", "arguments": {}},
            },
            token=stranger,
            session=session,
        )
        assert _refusal(called[2])[0] == "MCP_PROJECT_MEMBERSHIP_REQUIRED"
        # The refusal did not pay for itself by widening a grant read: project-1 was never offered to
        # the authorizer on this account's behalf, and every read asked was the stranger's own -
        # twice, once per refused request, with the member's user id never appearing.
        assert world["access"].lookups.count(PROJECT) == 0
        assert set(world["projects"].queries) == {(TENANT, OTHER_USER)}
        assert len(world["projects"].queries) == 2
        assert (TENANT, USER) not in world["projects"].queries

    def test_four_a_refused_selection_keeps_the_resolved_context(self, world_fixture):
        """The same control from the member's side: naming a foreign project changes nothing."""

        world = world_fixture
        session = _open(world)
        refused = _select(world, session, "project-stranger", revision=None)
        assert refused[2]["error"]["message"] == "MCP_PROJECT_NOT_AUTHORIZED"
        assert "project-stranger" in world["access"].lookups
        # No half-applied state: the refused selection left the membership context intact rather
        # than dropping the session back to the blank-project shape that produced zero tools.
        _, listed = _list(world, session, request_id=3)
        assert PART_I_TOOLS.issubset(_names(listed))

    def test_five_an_account_in_two_projects_is_refused_rather_than_guessed(self):
        """5: several candidates stays a question — and the question is now something a host can ask.

        The leg keeps its original meaning: nothing is guessed. What changed is that the ambiguous case
        no longer ends the session on an error the model cannot act on. Discovery serves exactly one
        tool, the transport's own selector, carrying the account's own candidates as its allowed values;
        invocation of an engineering capability is still refused by name; and ``auth/status`` still
        reports the refusal, so an operator diagnosing a thin catalog sees the code either way.
        """

        world = _world(
            rows={
                USER: (
                    ProjectSummary(PROJECT, TENANT, "Project One", 3),
                    ProjectSummary(OTHER_PROJECT, TENANT, "Project Two", 7),
                )
            },
            grants=(PROJECT, OTHER_PROJECT),
        )
        try:
            session = _open(world)
            status, listed = _list(world, session)
            assert status == 200, listed
            assert _names(listed) == {"cubi_project_select"}, _names(listed)
            selector = listed["result"]["tools"][0]
            assert sorted(selector["inputSchema"]["properties"]["project_id"]["enum"]) == sorted(
                [PROJECT, OTHER_PROJECT]
            )
            # The ambiguity came from real grant reads, one per candidate.
            assert set(world["access"].lookups) >= {PROJECT, OTHER_PROJECT}

            _, _, status_body = _rpc(
                world["app"],
                {"jsonrpc": "2.0", "id": 4, "method": "auth/status", "params": {}},
                token=world["token"],
                session=session,
            )
            result = status_body["result"]
            assert result["context_refusal"] == "MCP_PROJECT_MEMBERSHIP_AMBIGUOUS"
            assert result["membership_count"] == 2
            assert sorted(result["context_candidates"]) == sorted([PROJECT, OTHER_PROJECT])

            called = _rpc(
                world["app"],
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "form_list", "arguments": {}},
                },
                token=world["token"],
                session=session,
            )
            code, data = _refusal(called[2])
            assert code == "MCP_PROJECT_MEMBERSHIP_AMBIGUOUS"
            assert data["next_step"] == "cubi/project_select"

            # The way out is a tool call, not a JSON-RPC method a hosted client has no way to raise.
            _, _, answered = _tool(
                world,
                session,
                "cubi_project_select",
                {"project_id": OTHER_PROJECT, "revision_id": "7"},
                request_id=3,
            )
            payload = _payload(answered)
            assert payload["selected"] is True
            assert payload["project_id"] == OTHER_PROJECT
            assert payload["revision_id"] == "7"
            assert payload["tenant_id"] == TENANT

            _, after = _list(world, session, request_id=5)
            assert PART_I_TOOLS.issubset(_names(after)), sorted(PART_I_TOOLS - _names(after))
            assert "cubi_project_select" in _names(after)
            # Selection moved the session, it did not merely record a preference: the capability runs.
            _, _, ran = _tool(world, session, "form_list", {}, request_id=6)
            assert _payload(ran)["kind"] == "form_template_list"
            assert _audit(world, "form_list", project_id=OTHER_PROJECT)[
                -1
            ] == "invocation_succeeded"
        finally:
            world["conn"].close()

    def test_five_an_account_with_no_membership_is_refused_by_name(self):
        """5: an absent project is a stated absence, not an empty list wearing a ready badge."""

        world = _world(rows={USER: ()})
        try:
            session = _open(world)
            _, listed = _list(world, session)
            code, data = _refusal(listed)
            assert code == "MCP_PROJECT_MEMBERSHIP_REQUIRED"
            assert data["membership_count"] == 0
            _, _, status_body = _rpc(
                world["app"],
                {"jsonrpc": "2.0", "id": 2, "method": "auth/status", "params": {}},
                token=world["token"],
                session=session,
            )
            assert status_body["result"]["context_refusal"] == "MCP_PROJECT_MEMBERSHIP_REQUIRED"
            assert status_body["result"]["context_project_id"] is None
        finally:
            world["conn"].close()

    def test_five_a_transport_with_no_reader_refuses_instead_of_showing_nothing(self):
        """5: a composition that never handed over the repository is a named fault too.

        This is the pre-fix shape of the deployment, kept as the negative control: the honest answer
        for it is a refusal an operator can read, not the ambiguous zero-tool catalog that took a
        whole diagnosis to attribute.
        """

        world = _world(with_reader=False)
        try:
            session = _open(world)
            _, listed = _list(world, session)
            code, data = _refusal(listed)
            assert code == "MCP_PROJECT_CONTEXT_UNRESOLVED"
            assert "cubi/project_select" in data["detail"]
            # A selection still works, because it is the other trusted source.
            assert _select(world, session, PROJECT, revision="3")[2]["result"]["selected"] is True
            _, after = _list(world, session, request_id=3)
            assert PART_I_TOOLS.issubset(_names(after))
        finally:
            world["conn"].close()

    def test_six_switching_projects_leaves_nothing_of_the_previous_one(self):
        """6: the new context serves the new catalog and the new data, with no carry-over."""

        world = _world(
            rows={
                USER: (
                    ProjectSummary(PROJECT, TENANT, "Project One", 3),
                    ProjectSummary(OTHER_PROJECT, TENANT, "Project Two", 7),
                )
            },
            grants=(PROJECT, OTHER_PROJECT),
        )
        try:
            session = _open(world)
            assert _select(world, session, PROJECT, revision="3")[2]["result"]["selected"] is True
            intent = _propose(
                world, session, "form_create", {"prompt": "Concrete pour continuity card"}
            )
            assert intent["project_revision_id"] == "3"
            _approve(world, intent["proposal_id"], revision="3", project=PROJECT)
            drafted = _payload(
                _tool(
                    world, session, "form_create", {"prompt": "Concrete pour continuity card"},
                    request_id=3,
                )[2]
            )
            template_id = drafted["template_id"]
            _, _, in_one = _tool(world, session, "form_list", {}, request_id=4)
            assert template_id in {
                row["template_id"] for row in _payload(in_one)["templates"]
            }, "the write did not land in the project the session selected"

            assert _select(
                world, session, OTHER_PROJECT, revision="7", request_id=5
            )[2]["result"]["selected"] is True
            _, listed = _list(world, session, request_id=6)
            assert PART_I_TOOLS.issubset(_names(listed))
            _, _, in_two = _tool(world, session, "form_list", {}, request_id=7)
            payload = _payload(in_two)
            assert payload["kind"] == "form_template_list"
            assert template_id not in {
                row["template_id"] for row in payload["templates"]
            }, "the previous project's row leaked into the switched context"
            # The grant the authorizer read after the switch is the new project's, and the pinned
            # revision moved with it.
            assert world["access"].lookups[-1] == OTHER_PROJECT
            # And the switch was honoured rather than re-derived: a selection is the first-trusted
            # source, so the membership read never ran for this session at all.
            assert world["projects"].queries == []
        finally:
            world["conn"].close()

    def test_seven_a_selection_outranks_the_membership_row(self, world_fixture):
        """7: ``ready`` is never evidence of tools, and a chosen scope is never re-derived.

        The selection is the first-trusted source, so it wins over the membership read; the pin is
        the second, and a deployment that states one project is stating a fact about the
        installation - ``test_mcp_bearer_authentication.py`` holds that contract with a pin and no
        membership rows at all.
        """

        session = _open(world_fixture)
        assert _select(world_fixture, session, PROJECT, revision=None)[2]["result"]["selected"]
        _, _, status_body = _rpc(
            world_fixture["app"],
            {"jsonrpc": "2.0", "id": 3, "method": "auth/status", "params": {}},
            token=world_fixture["token"],
            session=session,
        )
        result = status_body["result"]
        assert result["scope_source"] == "selected"
        assert result["context_source"] == "selected"
        assert result["context_project_id"] == PROJECT
        assert result["project_id"] == PROJECT
        # A selection with no revision keeps none: the resolver invents nothing, and a write tool
        # asked to run in that session is refused for the revision it does not have.
        assert result["context_revision_id"] is None
        _, _, refused = _tool(world_fixture, session, "form_create", {
            "prompt": "Any sheet at all"
        }, request_id=4)
        assert refused["result"]["isError"] is True
        assert "GATEWAY_REVISION_REQUIRED" in refused["result"]["content"][0]["text"]


class TestTheDeployedSurfaceCompositionDrift:
    """§4 / U2: the deployed transport's exact discoverable set is a test, not a prose note.

    ``test_the_hosted_set_is_counted_on_its_own_and_only_writes_are_gated`` pins that the deployed
    ``tools/list`` answers 27 ids and that the gated half is exactly the six ``form_*`` writes, but no
    leg names *which* 27 -- so swapping one discoverable read for another (count unchanged, every id
    still catalogued, gated set untouched) would leave all of that green while a capability quietly
    moved on or off the wire. This class pins the exact membership and the six ids the surface audit
    records as bootable on an assistant surface yet absent from the deployed composition, so
    composition parity has a detector rather than a comment. The offline side of those six -- which
    surface carries each -- is pinned in ``tests/architecture/test_assistant_surface_census.py``.
    LOCAL only: the deployed Postgres wire itself (the "live 94" the audit contrasts with this pinned
    27) needs a DSN this host does not carry and §7 does not authorize against, so the seam closure
    stays owner-gated (MISSION_83419_REPORT.md §9) -- this gate detects drift in the *testable* surface,
    it does not boot the deployed runtime.
    """

    #: The Form Builder family plus the transport's own project selector -- nothing else is
    #: discoverable over ``/api/mcp`` on the deployed composition. Measured on this tree, 27 ids.
    DEPLOYED_IDS = frozenset(
        {
            "cubi_project_select",
            "form_approval_status",
            "form_clone",
            "form_compare_versions",
            "form_create",
            "form_get_version",
            "form_library_search",
            "form_list",
            "form_list_assignees",
            "form_list_versions",
            "form_preview",
            "form_publish",
            "form_read",
            "form_report_analyze",
            "form_report_compare",
            "form_report_export",
            "form_report_provenance",
            "form_report_summarize",
            "form_submission_list",
            "form_submission_read",
            "form_submission_search",
            "form_submission_validate",
            "form_submission_write",
            "form_test_formula",
            "form_update",
            "form_validate",
            "form_workflow",
        }
    )

    #: Bootable on an assistant surface but not answered over the deployed transport (84216 §4 / U2).
    AUDIT_GAP_IDS = frozenset(
        {
            "project.plan.create",
            "project.comparison",
            "scenario.simulate_impact",
            "scenario.read_reflection",
            "schedule.compare",
            "progress.read",
        }
    )

    def _deployed_names(self, world_fixture) -> set:
        return _names(_list(world_fixture, _open(world_fixture))[1])

    def test_the_deployed_transport_answers_exactly_the_pinned_membership(
        self, world_fixture
    ) -> None:
        names = self._deployed_names(world_fixture)
        assert len(names) == len(self.DEPLOYED_IDS) == 27, sorted(names)
        assert names == self.DEPLOYED_IDS, (
            f"discovered {sorted(names - self.DEPLOYED_IDS)}; "
            f"lost {sorted(self.DEPLOYED_IDS - names)}"
        )

    def test_only_the_project_selector_is_discoverable_outside_the_form_family(
        self, world_fixture
    ) -> None:
        # The deployed surface is form-scoped. A non-form id other than the transport's own selector
        # reaching ``tools/list`` means the deployed composition started wiring a family it is not
        # meant to carry -- exactly the half-bound service the composition's own comments refuse.
        non_form = {n for n in self._deployed_names(world_fixture) if not n.startswith("form_")}
        assert non_form == {"cubi_project_select"}, sorted(non_form)

    def test_the_six_audit_gaps_are_absent_from_the_deployed_transport(
        self, world_fixture
    ) -> None:
        names = self._deployed_names(world_fixture)
        assert not (self.AUDIT_GAP_IDS & names), sorted(self.AUDIT_GAP_IDS & names)
