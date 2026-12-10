"""How the MCP server is composed, rather than how it dispatches.

test_mcp_server.py and test_mcp_bearer_authentication.py drive a server that a test
built. This file drives the one the product builds: ``mcp_server_cli.main()`` opens
the shared CUBI store and wires the authenticator itself, so the question is whether
a bearer minted against that store - by the hosted authorization server, in another
process - is accepted by the connector the Qoder plugin actually launches, and what
happens when the deployment names no issuer.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm import mcp_server_cli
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
    MCPAuthenticationError,
)
from construction_pm.mcp_server import MCPServer
from construction_pm.oauth_authorization import OAUTH_SCOPES, OAuthAuthorizationService
from construction_pm.oauth_store import SQLiteOAuthStore
from construction_pm.preview.storage import PreviewStore
from construction_pm.project_collaboration import (
    ACCESS_LEVEL_WRITE,
    SqlProjectAccessStore,
)


PASSWORD = "correct-horse-battery-staple"
ORIGIN = "https://cubi.test"
CLIENT_ID = "qoder-desktop-client"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def _mint_bearer(db_path: str) -> str:
    """Run §9 steps 2-6 against the store the connector will open next."""

    conn = sqlite3.connect(db_path)
    # The connector opens a database the platform already bootstrapped; it is not a
    # migration runner, so the base schema is created here the way a deployment has
    # it before the MCP command is launched.
    PreviewStore(conn)
    identity_store = SQLiteIdentityStore(conn)
    identity_store.initialize()
    identity_store.upsert_user(
        IdentityUser(
            user_id="u-cli",
            tenant_id="t-cli",
            email="hasan@cubi.test",
            display_name="Hasan",
            roles=frozenset({"planner"}),
            password_hash=hash_password(PASSWORD),
            username="hasan",
            account_type="pro_user",
        )
    )
    grants = SQLiteOAuthStore(conn)
    grants.initialize()
    identity = IdentityService(identity_store, csrf_secret="c" * 40)
    service = OAuthAuthorizationService(grants, identity, issuer=ORIGIN)
    service.register_client(
        client_name="Qoder Desktop",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )
    session = identity.login("hasan", PASSWORD).token
    outcome = service.authorize(
        session_token=session,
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
    token = service.exchange_code(
        client_id=CLIENT_ID,
        code=code,
        redirect_uri=REDIRECT_URI,
        code_verifier=VERIFIER,
    ).access_token
    conn.close()
    return token


@pytest.fixture(name="db")
def _db(tmp_path):
    """A CUBI database as a deployment has it before the MCP command is launched.

    The connector is not a migration runner: it opens the store the platform already
    bootstrapped, so the base schema is created here first.
    """

    path = tmp_path / "cubi-mcp.db"
    conn = sqlite3.connect(str(path))
    PreviewStore(conn)
    conn.close()
    return str(path)


@pytest.fixture(name="captured")
def _captured(monkeypatch):
    """Call the real entry point, but keep the objects it composed."""

    captured: dict[str, object] = {}

    def _capture(gateway, config, *, authenticator, project_access, **kwargs):
        captured["gateway"] = gateway
        captured["config"] = config
        captured["authenticator"] = authenticator
        captured["project_access"] = project_access

    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    return captured


def _seed_membership(db_path: str, *, project_id: str = "project-cli") -> None:
    """The project row and the grant the Engineering authorizer reads on each call."""

    conn = sqlite3.connect(db_path)
    PreviewStore(conn)
    store = SqlProjectAccessStore.for_preview(conn)
    store.ensure_schema()
    PreviewStore(conn).insert_project(
        tenant_id="t-cli",
        project_id=project_id,
        name="Connector project",
        revision=3,
        wbs_by_activity={},
        demo=False,
        created_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
    )
    store.set_project_owner_id("t-cli", project_id, "u-cli")
    store.upsert_grant(
        "t-cli",
        project_id,
        "u-cli",
        level=ACCESS_LEVEL_WRITE,
        can_manage_members=True,
        can_manage_settings=True,
        wbs_scope_limited=False,
        wbs_roots=(),
        granted_by="u-cli",
        granted_at="2026-12-10T08:00:00+00:00",
    )
    conn.close()


def _boot(
    db: str,
    monkeypatch,
    *,
    issuer: str | None,
    credential: str | None = None,
    revision: str | None = None,
) -> None:
    monkeypatch.setenv("CUBI_MCP_DB", db)
    if credential is None:
        monkeypatch.delenv("CUBI_MCP_CREDENTIAL", raising=False)
    monkeypatch.setenv("CUBI_MCP_PROJECT", "project-cli")
    if revision is None:
        monkeypatch.delenv("CUBI_MCP_REVISION", raising=False)
    else:
        monkeypatch.setenv("CUBI_MCP_REVISION", revision)
    if issuer is None:
        monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    else:
        monkeypatch.setenv("CUBI_PUBLIC_ORIGIN", issuer)
    if credential is not None:
        monkeypatch.setenv("CUBI_MCP_CREDENTIAL", credential)
    mcp_server_cli.main()


class TestComposeTheStdioConnector:
    def test_a_bearer_minted_elsewhere_works_here(self, db, monkeypatch, captured):
        token = _mint_bearer(db)
        _boot(db, monkeypatch, issuer=ORIGIN)
        identity = captured["authenticator"].resolve(token)
        assert identity.bearer is True
        assert identity.user_id == "u-cli"
        assert set(identity.scopes) == set(OAUTH_SCOPES)

    def test_the_composed_server_answers_the_bearer(self, db, monkeypatch, captured):
        token = _mint_bearer(db)
        _boot(db, monkeypatch, issuer=ORIGIN)
        server = MCPServer(
            gateway=captured["gateway"],
            config=captured["config"],
            authenticator=captured["authenticator"],
            project_access=captured["project_access"],
        )
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        listed = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {"_cubi_token": token},
            }
        )
        names = [tool["name"] for tool in listed["result"]["tools"]]
        # A scope is not an entitlement. This account holds cubi.tools.discover, and
        # the Engineering authorizer still decides, project row by project row: with
        # no membership in the pinned deployment project the bearer sees nothing.
        assert names == []
        assert captured["project_access"].grant_for("t-cli", "project-cli", "u-cli") is None
        refused = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": {},
                    "_cubi_token": token,
                },
            }
        )
        # The refusal is named, not waved at. A revision the deployment never
        # pinned cannot be invented by a prompt, and an unscoped write tool must
        # not be able to reach a form library at all.
        assert refused["result"]["isError"] is True
        assert refused["result"]["content"][0]["text"] == (
            "Error: QODER_INVOCATION_FAILED:GATEWAY_REVISION_REQUIRED"
        )

    def test_a_pinned_revision_and_a_membership_run_the_write(
        self, db, monkeypatch, captured
    ):
        """The desktop connector's own path: a real draft, journalled and audited.

        Nothing here is a stub: the connector composes the same
        ``FormBuilderAPI`` the form window calls, so the answer is a template row
        in the shared store, and the Gateway records the call twice over - the
        durable audit trail and the write-idempotency claim.
        """

        token = _mint_bearer(db)
        _seed_membership(db)
        _boot(db, monkeypatch, issuer=ORIGIN, revision="3")
        server = MCPServer(
            gateway=captured["gateway"],
            config=captured["config"],
            authenticator=captured["authenticator"],
            project_access=captured["project_access"],
        )
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        listed = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_cubi_token": token}}
        )
        names = [tool["name"] for tool in listed["result"]["tools"]]
        assert "form_create" in names
        called = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": {"prompt": "A daily site safety checklist with photos"},
                    "_cubi_token": token,
                },
            }
        )
        assert called["result"].get("isError") is None, called["result"]
        payload = json.loads(called["result"]["content"][0]["text"])
        assert payload["kind"] == "form_template"
        # Draft only: the connector cannot publish, approve or touch project data.
        assert payload["status"] == "draft"
        assert payload["published_version"] is None
        assert payload["created_by"] == "u-cli"
        assert payload["draft_origin"]["publishes_or_approves"] is False
        connection = sqlite3.connect(db)
        try:
            claim = connection.execute(
                "SELECT status FROM ai_gateway_invocation_idempotency"
                " WHERE capability_id = 'form_create' AND subject_id = 'u-cli'"
            ).fetchall()
            assert claim == [("succeeded",)], "the write left no durable replay claim"
        finally:
            connection.close()
        events = captured["gateway"].audit_sink.read_audit(
            tenant_id="t-cli",
            organization_id=None,
            subject_id="u-cli",
            capability_id="form_create",
            project_id="project-cli",
        )
        assert [event["event_type"] for event in events] == [
            "invocation_started",
            "invocation_succeeded",
        ]

    def test_a_denied_membership_leaves_the_write_unrun(
        self, db, monkeypatch, captured
    ):
        """Permission is re-read per invoke, so a removed grant stops the tool."""

        token = _mint_bearer(db)
        _seed_membership(db)
        _boot(db, monkeypatch, issuer=ORIGIN, revision="3")
        server = MCPServer(
            gateway=captured["gateway"],
            config=captured["config"],
            authenticator=captured["authenticator"],
            project_access=captured["project_access"],
        )
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        conn = sqlite3.connect(db)
        conn.execute(
            "DELETE FROM preview_project_member WHERE tenant_id='t-cli'"
            " AND project_id='project-cli' AND user_id='u-cli'"
        )
        conn.commit()
        conn.close()
        assert captured["project_access"].grant_for("t-cli", "project-cli", "u-cli") is None
        refused = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": {"prompt": "Anything"},
                    "_cubi_token": token,
                },
            }
        )
        assert refused["result"]["isError"] is True
        assert "GATEWAY_PERMISSION_DENIED" in refused["result"]["content"][0]["text"]
        connection = sqlite3.connect(db)
        try:
            assert connection.execute(
                "SELECT count(*) FROM ai_gateway_invocation_idempotency"
            ).fetchone() == (0,)
        finally:
            connection.close()

    def test_the_entry_point_registers_the_part_i_tools(self, db, monkeypatch, captured):
        _boot(db, monkeypatch, issuer=ORIGIN)
        registered = {
            contract.capability_id for contract in captured["gateway"].registry.snapshot()
        }
        assert {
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
        }.issubset(registered)

    def test_an_unnamed_issuer_refuses_every_bearer(self, db, monkeypatch, captured):
        token = _mint_bearer(db)
        _boot(db, monkeypatch, issuer=None)
        with pytest.raises(MCPAuthenticationError) as exc:
            captured["authenticator"].resolve(token)
        assert exc.value.code == AUTH_BEARER_UNCONFIGURED

    def test_the_deployment_project_pins_without_a_credential(self, db, monkeypatch, captured):
        _boot(db, monkeypatch, issuer=ORIGIN)
        assert captured["config"].project_id == "project-cli"
        # The composition carries no principal of its own: no default user, no
        # anonymous pass, and a token that was never minted resolves to nothing.
        authenticator = captured["authenticator"]
        with pytest.raises(MCPAuthenticationError) as missing:
            authenticator.resolve(None)
        assert missing.value.code == AUTH_REQUIRED
        with pytest.raises(MCPAuthenticationError) as bogus:
            authenticator.resolve("not-a-token")
        assert bogus.value.code == AUTH_INVALID_TOKEN

    def test_a_credential_only_server_still_refuses_anonymous_work(
        self, db, monkeypatch, captured
    ):
        _boot(db, monkeypatch, issuer=ORIGIN)
        server = MCPServer(
            gateway=captured["gateway"],
            config=captured["config"],
            authenticator=captured["authenticator"],
            project_access=captured["project_access"],
        )
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        anonymous = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        )
        assert anonymous["error"]["message"] == "MCP_AUTHENTICATION_REQUIRED"
        assert "tools" not in anonymous


class TestProvisionTheConnector:
    def test_the_environment_bearer_becomes_the_connectors_own(self, db, monkeypatch, captured):
        """This is how the Qoder plugin connects: no password in the chat.

        The connector is launched with the bearer the account approved on the CUBI
        consent screen, and an unqualified request is answered as that account.
        """

        token = _mint_bearer(db)
        _boot(db, monkeypatch, issuer=ORIGIN, credential=token)
        assert captured["config"].credential == token
        server = MCPServer(
            gateway=captured["gateway"],
            config=captured["config"],
            authenticator=captured["authenticator"],
            project_access=captured["project_access"],
        )
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        status = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "auth/status", "params": {}}
        )
        assert status["result"]["via"] == "oauth_bearer"
        assert status["result"]["user_id"] == "u-cli"
        assert token not in json.dumps(status, default=str)

    def test_a_non_bearer_credential_refuses_to_boot(self, db, monkeypatch, captured):
        """A session token stands for the whole account, so it is not a connector key."""

        with pytest.raises(ValueError) as excinfo:
            _boot(db, monkeypatch, issuer=ORIGIN, credential="cp_not_a_bearer")
        assert str(excinfo.value) == "MCP_CREDENTIAL_MUST_BE_A_BEARER_TOKEN"
        assert captured == {}
