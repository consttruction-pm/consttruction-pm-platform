"""How the MCP server is composed, rather than how it dispatches.

test_mcp_server.py and test_mcp_bearer_authentication.py drive a server that a test
built. This file drives the one the product builds: ``mcp_server_cli.main()`` opens
the shared CUBI store and wires the authenticator itself, so the question is whether
a bearer minted against that store - by the hosted authorization server, in another
process - is accepted by the connector the Qoder plugin actually launches, and what
happens when the deployment names no issuer.
"""
from __future__ import annotations

import base64
import hashlib
import json
import pathlib
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm import mcp_server_cli
from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_report_intelligence_tools import REPORT_TOOL_NAMES
from construction_pm.backend_p0.models import BackendScope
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
from construction_pm.mcp_server import MCPServer, PROJECT_SELECT_TOOL
from construction_pm.oauth_authorization import OAUTH_SCOPES, OAuthAuthorizationService
from construction_pm.oauth_store import SQLiteOAuthStore
from construction_pm.preview.storage import PreviewStore
from construction_pm.project_collaboration import (
    ACCESS_LEVEL_WRITE,
    SqlProjectAccessStore,
)
from construction_pm.report_parameters import ReportParameterBinding
from construction_pm.report_persistence import ReportDefinition, SQLiteReportStore
from construction_pm.risk_persistence import SQLiteRiskStore
from construction_pm.scheduling.activity import ActivityStatus
from construction_pm.scheduling.time_duration import DurationUnit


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

    def _capture(connector, config=None, *, authenticator=None, project_access=None, **kwargs):
        # The stdio entry point hands the loop a factory; a caller that already composed a
        # gateway still passes it positionally, so the fixture covers both shapes the way
        # ``run_mcp_server`` does.
        bundle = (
            connector()
            if callable(connector)
            else {
                "gateway": connector,
                "config": config,
                "authenticator": authenticator,
                "project_access": project_access,
            }
        )
        captured["gateway"] = bundle["gateway"]
        captured["config"] = bundle["config"]
        captured["authenticator"] = bundle["authenticator"]
        captured["project_access"] = bundle["project_access"]
        captured["project_reader"] = bundle.get("project_reader")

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
    pin: str | None = "project-cli",
) -> None:
    monkeypatch.setenv("CUBI_MCP_DB", db)
    if credential is None:
        monkeypatch.delenv("CUBI_MCP_CREDENTIAL", raising=False)
    if pin is None:
        monkeypatch.delenv("CUBI_MCP_PROJECT", raising=False)
    else:
        monkeypatch.setenv("CUBI_MCP_PROJECT", pin)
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
        # no membership in the pinned deployment project the bearer sees no capability.
        # The one entry that is always published is the transport's own selector, which is
        # not a gateway capability and grants nothing beyond moving this credential.
        assert [n for n in names if n != "cubi_project_select"] == [], names
        assert names == ["cubi_project_select"], names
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


class TestTheStdioSessionIsResolvedFromMembership:
    """The stdio half of one rule: no environment pin, only the account's own membership row.

    ``CUBI_MCP_PROJECT`` is unset in every leg here, which is the shape §4 of the directive
    demands - the fix may not depend on a variable added to the launcher. So the only way a
    session gets a project is a real row in the store the connector opened, read through the same
    resolver the hosted transport uses. The refusal legs are the negative control: before this
    unit an unpinned launcher with no row answered ``{"tools": []}``, which Qoder renders exactly
    like an account with no permissions.
    """

    def _server(self, captured) -> MCPServer:
        return MCPServer(
            gateway=captured["gateway"],
            config=captured["config"],
            authenticator=captured["authenticator"],
            project_access=captured["project_access"],
            project_reader=captured["project_reader"],
        )

    def test_an_unpinned_launcher_is_served_from_its_membership_row(
        self, db, monkeypatch, captured
    ):
        token = _mint_bearer(db)
        _seed_membership(db)
        _boot(db, monkeypatch, issuer=ORIGIN, pin=None)
        assert captured["config"].project_id is None, "the launcher invented a pin"
        assert captured["config"].revision_id is None
        server = self._server(captured)
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

        status = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "auth/status",
                "params": {"_cubi_token": token},
            }
        )["result"]
        # The long-standing fields keep their meaning: the config really does name no project.
        assert status["project_id"] is None
        assert status["scope_source"] == "deployment_default"
        # What the session will actually be served from is the new, named answer.
        assert (status["context_source"], status["context_project_id"]) == (
            "membership",
            "project-cli",
        )
        assert status["context_revision_id"] == "3"
        assert status["membership_count"] == 1
        assert "context_refusal" not in status
        assert token not in json.dumps(status, default=str)

        listed = server.handle_request(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {"_cubi_token": token}}
        )
        names = [tool["name"] for tool in listed["result"]["tools"]]
        assert "form_create" in names
        assert "form_list" in names
        # The revision came off the membership row, so a side-effect tool runs with no
        # CUBI_MCP_REVISION anywhere in the environment.
        called = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": {"prompt": "A weekly lookahead for the paving crew"},
                    "_cubi_token": token,
                },
            }
        )
        assert called["result"].get("isError") is None, called["result"]
        payload = json.loads(called["result"]["content"][0]["text"])
        assert payload["status"] == "draft"
        assert payload["created_by"] == "u-cli"

    def test_an_unpinned_account_with_no_membership_is_refused_by_name(
        self, db, monkeypatch, captured
    ):
        token = _mint_bearer(db)
        _boot(db, monkeypatch, issuer=ORIGIN, pin=None)  # no membership seeded
        server = self._server(captured)
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        listed = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_cubi_token": token}}
        )
        assert "tools" not in listed, "an empty catalog was served instead of a refusal"
        assert listed["error"]["message"].startswith("MCP_PROJECT_MEMBERSHIP_REQUIRED")
        data = listed["error"]["data"]
        assert data["refusal"] == "MCP_PROJECT_MEMBERSHIP_REQUIRED"
        assert data["membership_count"] == 0
        assert data["next_step"] == "cubi/project_select"
        status = server.handle_request(
            {"jsonrpc": "2.0", "id": 3, "method": "auth/status", "params": {"_cubi_token": token}}
        )["result"]
        assert status["context_refusal"] == "MCP_PROJECT_MEMBERSHIP_REQUIRED"
        assert "cubi/project_select" in status["context_detail"]

    def test_a_selection_outranks_the_membership_row_and_a_foreign_one_is_refused(
        self, db, monkeypatch, captured
    ):
        token = _mint_bearer(db)
        _seed_membership(db)
        _boot(db, monkeypatch, issuer=ORIGIN, pin=None)
        server = self._server(captured)
        real_reader = captured["project_reader"]
        reads: list[tuple[str, str]] = []

        class _CountingReader:
            def list_for_user(self, tenant_id, user_id):
                reads.append((tenant_id, user_id))
                return real_reader.list_for_user(tenant_id, user_id)

        server.project_reader = _CountingReader()
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        stranger = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "cubi/project_select",
                "params": {"project_id": "project-stranger", "_cubi_token": token},
            }
        )
        assert stranger["error"]["message"] == "MCP_PROJECT_NOT_AUTHORIZED"
        assert server._project_scope == {}, "a refused selection still pinned the credential"
        chosen = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "cubi/project_select",
                "params": {
                    "project_id": "project-cli",
                    "revision_id": "3",
                    "_cubi_token": token,
                },
            }
        )["result"]
        assert chosen["selected"] is True
        assert chosen["project_id"] == "project-cli"
        assert reads == [], "selecting a project paid for a membership read it had already done"
        status = server.handle_request(
            {"jsonrpc": "2.0", "id": 4, "method": "auth/status", "params": {"_cubi_token": token}}
        )["result"]
        assert (status["scope_source"], status["context_source"]) == ("selected", "selected")
        assert status["context_project_id"] == "project-cli"
        listed = server.handle_request(
            {"jsonrpc": "2.0", "id": 5, "method": "tools/list", "params": {"_cubi_token": token}}
        )
        assert [tool["name"] for tool in listed["result"]["tools"]]
        # The selection is the whole answer now: no further membership read is made for it.
        assert reads == []

    def test_one_config_builder_answers_for_both_transports(self):
        """§2 forbids two implementations, so the builder must be literally one object.

        The stdio launcher and the Streamable-HTTP transport each used to read their scope from
        wherever they liked. Both now import the same function, and a grep-visible second
        construction of ``MCPServerConfig`` from operator values would make "unpinned" mean two
        things again.
        """

        import construction_pm.http.mcp_http_routes as mcp_http_routes
        from construction_pm import mcp_server as mcp_server_module

        assert mcp_http_routes.build_server_config is mcp_server_module.build_server_config
        assert mcp_server_cli.build_server_config is mcp_server_module.build_server_config

        built = []
        for module in (mcp_server_module, mcp_http_routes, mcp_server_cli):
            built.append(
                pathlib.Path(module.__file__).read_text(encoding="utf-8").count("MCPServerConfig(")
            )
        # Only the canonical builder names the class; every caller goes through it.
        assert built == [1, 0, 0], built

    def test_the_selector_is_the_only_published_tool_that_is_not_a_capability(
        self, db, monkeypatch, captured
    ):
        """The published selector invents no capability, no access path and no ledger row.

        Brief item 2 is allowed to make one thing discoverable and nothing else: the selection the
        transport already performs. So the catalog over the composed CLI surface must be exactly the
        gateway's own discoverable contracts plus one named exception, the exception must be absent from
        the registry the assistant and the tool-count ledger read, and the name must live in one module
        in ``src`` — a second file naming it would be a second implementation of the same decision.
        """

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
        registered = {contract.capability_id for contract in captured["gateway"].registry.snapshot()}
        assert names.count(PROJECT_SELECT_TOOL) == 1, names
        assert [name for name in names if name not in registered] == [PROJECT_SELECT_TOOL], names
        assert set(names) - {PROJECT_SELECT_TOOL} <= registered
        assert PROJECT_SELECT_TOOL not in registered, "the selector was registered as a capability"

        repo_root = pathlib.Path(__file__).resolve().parents[1]
        namers = sorted(
            path.relative_to(repo_root).as_posix()
            for path in (repo_root / "src").rglob("*.py")
            if PROJECT_SELECT_TOOL in path.read_text(encoding="utf-8")
        )
        assert namers == ["src/construction_pm/mcp_server.py"], namers


def _seed_report_register(db_path: str) -> None:
    """One stored definition and the activities it must report on.

    Written through the repositories the report service reads, so the rows a test
    sees are the rows the engineer's register holds - nothing is passed to the tool.
    """

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    report_store = SQLiteReportStore(conn)
    report_store.initialize()
    risk_store = SQLiteRiskStore(conn)
    risk_store.initialize()
    activities = SQLiteActivityMasterRepository(conn)
    for activity_id, status, days in (
        ("A-1", ActivityStatus.IN_PROGRESS, 5),
        ("A-2", ActivityStatus.COMPLETED, 3),
    ):
        activities.save(
            ActivityMaster(
                scope=BackendScope("t-cli", "project-cli", 3),
                activity_id=activity_id,
                duration_value=Decimal(days),
                duration_unit=DurationUnit.WORKING_DAY,
                actual_start=date(2026, 11, 2),
                name=f"{activity_id} pour",
                status=status,
                percent_complete=50.0 if status is not ActivityStatus.COMPLETED else 100.0,
            )
        )
    report_store.create_definition(
        ReportDefinition(
            tenant_id="t-cli",
            project_id="project-cli",
            report_id="RPT-WEEKLY",
            name="Weekly progress",
            subject="activities",
            columns=("activity_id", "name", "status", "duration", "percent_complete"),
            description="Stored activities with duration.",
            parameters=(ReportParameterBinding(key="status"),),
        ),
        idempotency_key="seed-report-1",
        actor_id="u-cli",
        occurred_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
    )
    conn.commit()
    conn.close()


class TestTheConnectorServesReportIntelligence:
    """§5 and §6 through the transport Qoder launches, not a direct API call."""

    def _server(self, db, monkeypatch, captured, token):
        _seed_membership(db)
        _seed_report_register(db)
        _boot(db, monkeypatch, issuer=ORIGIN, revision="3")
        server = MCPServer(
            gateway=captured["gateway"],
            config=captured["config"],
            authenticator=captured["authenticator"],
            project_access=captured["project_access"],
        )
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        return server

    def _call(self, server, token, name, arguments, request_id):
        response = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments, "_cubi_token": token},
            }
        )
        result = response["result"]
        text = result["content"][0]["text"]
        if result.get("isError"):
            return {"_refusal": text}, True
        return json.loads(text), False

    def test_the_report_capabilities_are_discoverable_and_nothing_internal_is(
        self, db, monkeypatch, captured
    ):
        token = _mint_bearer(db)
        server = self._server(db, monkeypatch, captured, token)
        listed = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_cubi_token": token}}
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert set(REPORT_TOOL_NAMES) <= names
        assert not [name for name in names if name.startswith("qoder.agent.")]

    def test_a_report_runs_on_the_engineers_own_rows_and_exports_both_formats(
        self, db, monkeypatch, captured
    ):
        token = _mint_bearer(db)
        server = self._server(db, monkeypatch, captured, token)
        catalogue, refused = self._call(server, token, "report.catalogue", {}, 2)
        assert refused is False
        assert catalogue["contract_version"] == "p6-report-api.v1"
        assert {subject["subject"] for subject in catalogue["subjects"]} >= {"activities"}

        definitions, _ = self._call(
            server, token, "report.list_definitions", {"subject": "activities"}, 3
        )
        assert [row["report_id"] for row in definitions["reports"]] == ["RPT-WEEKLY"]

        run, refused = self._call(
            server,
            token,
            "report.run",
            {"report_id": "RPT-WEEKLY", "parameters": {"status": "In Progress"}},
            4,
        )
        assert refused is False
        # Only the in-progress activity is in the project's register, so a report that
        # invented a row would show up here as a count of two.
        assert run["row_count"] == 1
        assert run["rows"] == [
            {
                "activity_id": "A-1",
                "name": "A-1 pour",
                "status": "In Progress",
                "duration": "5 working-day",
                "percent_complete": 50.0,
            }
        ]
        assert run["parameter_sources"] == {"status": "explicit"}
        assert run["project_revision"] == 3

        for export_format, magic in (("xlsx", b"PK"), ("pdf", b"%PDF-")):
            exported, refused = self._call(
                server,
                token,
                "report.export_run",
                {"report_id": "RPT-WEEKLY", "run_id": run["run_id"], "format": export_format},
                5,
            )
            assert refused is False
            body = base64.b64decode(exported["body_base64"])
            assert body.startswith(magic)
            assert len(body) == exported["byte_length"]
            assert hashlib.sha256(body).hexdigest() == exported["content_sha256"]
            assert exported["filename"].endswith("." + export_format)
            assert exported["charts"] == "UNSUPPORTED_IN_REPORT_PIPELINE"

    def test_an_undeclared_argument_is_refused_before_the_register_is_read(
        self, db, monkeypatch, captured
    ):
        token = _mint_bearer(db)
        server = self._server(db, monkeypatch, captured, token)
        refused, is_error = self._call(
            server,
            token,
            "report.run",
            {"report_id": "RPT-WEEKLY", "project_id": "other-project"},
            2,
        )
        assert is_error is True
        assert "GATEWAY_INPUT_INVALID" in refused["_refusal"]
        connection = sqlite3.connect(db)
        try:
            assert connection.execute(
                "SELECT count(*) FROM project_report_run"
            ).fetchone() == (0,)
        finally:
            connection.close()

    def test_a_revoked_membership_stops_the_next_report(self, db, monkeypatch, captured):
        token = _mint_bearer(db)
        server = self._server(db, monkeypatch, captured, token)
        _, refused = self._call(
            server, token, "report.run", {"report_id": "RPT-WEEKLY"}, 2
        )
        assert refused is False
        conn = sqlite3.connect(db)
        conn.execute(
            "DELETE FROM preview_project_member WHERE tenant_id='t-cli'"
            " AND project_id='project-cli' AND user_id='u-cli'"
        )
        conn.commit()
        conn.close()
        denied, refused = self._call(
            server, token, "report.run", {"report_id": "RPT-WEEKLY"}, 3
        )
        assert refused is True
        assert "GATEWAY_PERMISSION_DENIED" in denied["_refusal"]
