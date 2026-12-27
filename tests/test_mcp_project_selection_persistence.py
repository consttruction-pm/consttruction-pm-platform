"""The project a connector chose, tested where it has to survive: on disk, past the process.

``mcp_project_selection`` exists because a selection used to be a dictionary entry on one
:class:`~construction_pm.mcp_server.MCPServer`, keyed by the hash of the access token that arrived
with the request. That key is designed to disappear — an access token lives ``ACCESS_TOKEN_TTL``
seconds and a refresh rotates it — and a hosted deployment answers from whichever instance its
router picks, so the dictionary was not even shared between two requests of one session. The
observable symptom was the one this whole line exists to remove: a Qoder connector that had already
selected its project and still discovered exactly one tool.

So these legs refuse to use an in-memory stand-in for the thing under test. Every one runs against a
real SQLite **file** that several independent connections open, through the real §9 authorization
server (authorization code + PKCE, then refresh), the real identity store, the real membership rows
the Engineering authorizer reads, and a real gateway holding real tools. Where a leg needs a second
instance it builds one — its own connection, authenticator, server object and empty
``_project_scope`` — so a pass cannot come from memory the test happened to share. Leg 3 makes that
concrete with a negative control: an instance built *without* the durable store cannot see a
selection its neighbour wrote, and the same instance built with it can.

The thirteen numbered legs are the thirteen mandatory cases of the mission brief. Two more follow: the
same durability across the Streamable-HTTP transport the hosted connector actually speaks, and a
transport that has no store at all degrading into the selector instead of failing. The engine a
deployment runs is PostgreSQL, and that dialect is judged in
``tests/integration/test_postgres_mcp_project_selection_live.py`` — selected by the ``PostgreSQL
Integration`` job, skipped here — rather than by a leg that would only ever skip in this file.

Nothing here fabricates an entitlement. Memberships come from ``upsert_grant`` and go by
``delete_grant`` — the product's own writes — and every refusal leg asserts that nothing was
created, because a selector that could mint access would be worse than the bug it replaces.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_form_tools import FormToolDependencies
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway
from construction_pm.application.authorization import default_project_policy
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.form_builder_api import FormBuilderAPI
from construction_pm.form_builder_repository import SQLiteFormBuilderRepository
from construction_pm.gateway_audit_sqlite import SQLiteGatewayAuditSink
from construction_pm.gateway_engineering_authorization import EngineeringGatewayAuthorizer
from construction_pm.http.mcp_http_routes import (
    MCP_ENDPOINT,
    SESSION_HEADER,
    build_mcp_http_routes,
)
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.mcp_authentication import AUTH_INVALID_TOKEN, MCPAuthenticator
from construction_pm.mcp_project_context import (
    CONTEXT_SOURCE_MEMBERSHIP,
    CONTEXT_SOURCE_SELECTED,
    REFUSAL_MEMBERSHIP_AMBIGUOUS,
    REFUSAL_MEMBERSHIP_REQUIRED,
    selection_is_authorized,
)
from construction_pm.mcp_project_selection import (
    ProjectSelection,
    SQLiteMCPProjectSelectionStore,
)
from construction_pm.mcp_server import MCPServer, PROJECT_SELECT_TOOL, build_server_config
from construction_pm.oauth_authorization import OAUTH_SCOPES, OAuthError, OAuthAuthorizationService
from construction_pm.oauth_store import SQLiteOAuthStore
from construction_pm.preview.storage import PreviewStore
from construction_pm.project_collaboration import (
    ACCESS_LEVEL_WRITE,
    ProjectAccessService,
    SqlProjectAccessStore,
)
from construction_pm.qoder_capability_registration import register_tools_as_capabilities


TENANT = "t-persist"
FOREIGN_TENANT = "t-elsewhere"
HASAN = "u-persist-hasan"
MARA = "u-persist-mara"
OUTSIDER = "u-persist-outsider"
PROJECT_A = "project-alpha"
PROJECT_B = "project-beta"
# A project in HASAN's own tenancy that he holds no grant on: the shape a selection has to refuse
# even though the tenant matches and the project really exists.
PROJECT_GAMMA = "project-gamma"
FOREIGN_PROJECT = "project-elsewhere"
PASSWORD = "correct-horse-battery-staple"
ORIGIN = "https://cubi.test"
CLIENT_ID = "qoder-persistence-client"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
CSRF_SECRET = "c" * 40
CREATED = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)

# RFC 7636 appendix B, so the exchange proves a real PKCE verifier rather than a lax server.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"

# The read tool every catalog leg calls. ``form_list`` is published by the real registry, is
# authorised by the real Engineering policy, and writes nothing — the honest minimum for "the
# connector can actually work in this project", which the brief requires over an HTTP witness.
READ_TOOL = "form_list"
# The data a selection is forbidden to create or modify: the project register, the membership rows the
# authorizer reads, and the accounts. Named so leg 13 can snapshot exactly them.
PROJECT_TABLE = "preview_project"
MEMBER_TABLE = "preview_project_member"
ACCOUNT_TABLE = "identity_users"
SNAPSHOT_TABLES = (PROJECT_TABLE, MEMBER_TABLE, ACCOUNT_TABLE)


# Leg 10's budgets, named. The leg judges an overlap, and an unbounded sample loop turns a loaded
# runner into a false refusal: CI run 52061156881 (job ``test (3.13)``, main ``d2f0fc233``) failed
# with "the reader never saw a row at all" at 1 failed / 13007 passed, while the same leg passes 3/3
# locally in 32-53 s on that exact sha. The reader used to fire 120 loads back to back the moment the
# barrier opened, so it could retire before the writers' first commit and report its own earliness as
# a torn write. These four names are the race's whole cost envelope, and the leg prints what it spent.

LEG10_WRITERS = 8
LEG10_SAVES = 30
LEG10_READER_SAMPLES = 2000
LEG10_READER_WINDOW_S = 10.0


def _connect(path: str) -> sqlite3.Connection:
    """A connection as an instance opens it: its own, against the shared file.

    ``timeout`` is not decoration. SQLite serialises writers and leg 10 deliberately races several of
    them; without a busy timeout the loser of a write would raise ``database is locked`` and the leg
    would report a concurrency failure that is really a harness limitation.
    """

    return sqlite3.connect(path, timeout=30.0)


def _user(store: SQLiteIdentityStore, *, user_id: str, tenant_id: str, username: str) -> None:
    store.upsert_user(
        IdentityUser(
            user_id=user_id,
            tenant_id=tenant_id,
            email=f"{username}@cubi.test",
            display_name=username.title(),
            roles=frozenset({"planner"}),
            password_hash=hash_password(PASSWORD),
            username=username,
            account_type="pro_user",
        )
    )


class _Instance:
    """One server process: its own connections, stores, gateway and in-process scope.

    Only the database file is shared with another :class:`_Instance`, which is exactly the property a
    hosted deployment has and the one the old dictionary lacked.
    """

    def __init__(self, world: "_World", *, label: str, with_selection_store: bool = True) -> None:
        self.label = label
        self.conn = _connect(world.path)
        identity_store = SQLiteIdentityStore(self.conn)
        identity_store.initialize()
        self.identity = IdentityService(identity_store, csrf_secret=CSRF_SECRET)
        self.oauth = OAuthAuthorizationService(
            SQLiteOAuthStore(self.conn), self.identity, issuer=ORIGIN
        )
        self.authenticator = MCPAuthenticator(self.identity, oauth_service=self.oauth)
        self.access = ProjectAccessService(SqlProjectAccessStore.for_preview(self.conn))
        # The deployment's project repository — the same read the product's own project list performs.
        self.reader = PreviewStore(self.conn)
        self.selection = (
            SQLiteMCPProjectSelectionStore(self.conn) if with_selection_store else None
        )
        policy = default_project_policy()
        audit = SQLiteGatewayAuditSink(self.conn)
        audit.initialize()
        registry = CapabilityRegistry()
        register_tools_as_capabilities(
            registry,
            build_ai_action_tools(
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(self.conn),
                transaction_manager=SQLiteTransactionManager(self.conn),
                form_tools=FormToolDependencies(
                    form_api=FormBuilderAPI(SQLiteFormBuilderRepository(self.conn), policy),
                    authorization_policy=policy,
                    project_access=self.access,
                ),
            ),
        )
        self.gateway = UniversalCapabilityGateway(
            registry,
            authorizer=EngineeringGatewayAuthorizer(policy=policy, grants=self.access),
            audit_sink=audit,
            invocation_journal=audit,
        )
        self.server = MCPServer(
            gateway=self.gateway,
            # Nothing pinned, deliberately: the deployment does not know which project a connector
            # works in, so everything these legs observe came from a selection or from membership.
            config=build_server_config(),
            authenticator=self.authenticator,
            project_access=self.access,
            project_reader=self.reader,
            project_selection=self.selection,
        )
        self.server.handle_request(
            {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}}
        )

    # -- the connector surface -------------------------------------------
    def ask(self, method: str, params: dict[str, Any] | None = None, *, token: str) -> dict[str, Any]:
        body = dict(params or {})
        body["_cubi_token"] = token
        answer = self.server.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": body}
        )
        assert answer is not None, method
        return answer

    def catalog(self, token: str) -> list[str]:
        answer = self.ask("tools/list", token=token)
        assert "error" not in answer, f"{self.label}: tools/list was refused: {answer['error']}"
        return [tool["name"] for tool in answer["result"]["tools"]]

    def capabilities(self, token: str) -> list[str]:
        return [name for name in self.catalog(token) if name != PROJECT_SELECT_TOOL]

    def select(self, token: str, project: Any, **arguments: Any) -> dict[str, Any]:
        return self.ask(
            "tools/call",
            {"name": PROJECT_SELECT_TOOL, "arguments": dict({"project_id": project}, **arguments)},
            token=token,
        )

    def call(self, token: str, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.ask(
            "tools/call", {"name": name, "arguments": dict(arguments or {})}, token=token
        )

    def status(self, token: str) -> dict[str, Any]:
        return self.ask("auth/status", token=token)["result"]

    def context(self, token: str) -> Any:
        """The resolution this credential gets right now, through the server's own path."""

        return self.server._project_context(self.authenticator.resolve(token))

    def remembered(self) -> int:
        """How much this process holds in memory — the half a second instance cannot see."""

        return len(self.server._project_scope)

    def close(self) -> None:
        self.conn.close()


class _World:
    """One database file, seeded as a deployment is seeded, with as many instances as asked for."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.instances: list[_Instance] = []
        driver = _connect(path)
        self.driver = driver
        # Schemas in the order the product's own bootstrap uses them.
        PreviewStore(driver)
        identity_store = SQLiteIdentityStore(driver)
        identity_store.initialize()
        _user(identity_store, user_id=HASAN, tenant_id=TENANT, username="hasan")
        _user(identity_store, user_id=MARA, tenant_id=TENANT, username="mara")
        _user(identity_store, user_id=OUTSIDER, tenant_id=FOREIGN_TENANT, username="sara")
        access = SqlProjectAccessStore.for_preview(driver)
        access.ensure_schema()
        SQLiteOAuthStore(driver).initialize()
        SQLiteMCPProjectSelectionStore(driver).initialize()

        # Real projects and real membership rows. HASAN is in two projects, which is the state a
        # multi-project account is in and the reason a selection is needed at all; MARA is in one,
        # so her session resolves from membership with no choice to make.
        self._project(TENANT, PROJECT_A, "Alpha", owner=HASAN)
        self._project(TENANT, PROJECT_B, "Beta", owner=HASAN)
        self._project(TENANT, PROJECT_GAMMA, "Gamma", owner=OUTSIDER)
        self._project(FOREIGN_TENANT, FOREIGN_PROJECT, "Elsewhere", owner=OUTSIDER)
        self.grant_membership(TENANT, PROJECT_A, HASAN)
        self.grant_membership(TENANT, PROJECT_B, HASAN)
        self.grant_membership(TENANT, PROJECT_B, MARA)
        self.grant_membership(FOREIGN_TENANT, FOREIGN_PROJECT, OUTSIDER)
        driver.commit()

        self.identity = IdentityService(identity_store, csrf_secret=CSRF_SECRET)
        self.oauth = OAuthAuthorizationService(
            SQLiteOAuthStore(driver), self.identity, issuer=ORIGIN
        )
        self.oauth.register_client(
            client_name="Qoder",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            client_id=CLIENT_ID,
        )
        driver.commit()

    def _project(self, tenant_id: str, project_id: str, name: str, *, owner: str) -> None:
        PreviewStore(self.driver).insert_project(
            tenant_id=tenant_id,
            project_id=project_id,
            name=name,
            revision=7,
            wbs_by_activity={},
            demo=False,
            created_at=CREATED,
        )
        SqlProjectAccessStore.for_preview(self.driver).set_project_owner_id(
            tenant_id, project_id, owner
        )

    def grant_membership(self, tenant_id: str, project_id: str, user_id: str) -> None:
        SqlProjectAccessStore.for_preview(self.driver).upsert_grant(
            tenant_id,
            project_id,
            user_id,
            level=ACCESS_LEVEL_WRITE,
            can_manage_members=True,
            can_manage_settings=True,
            wbs_scope_limited=False,
            wbs_roots=(),
            granted_by=user_id,
            granted_at=CREATED.isoformat(),
        )

    def instance(
        self,
        *,
        label: str,
        with_selection_store: bool = True,
        keep: bool = True,
    ) -> _Instance:
        """A new server process. ``keep=False`` leaves its cleanup to the caller's own thread,
        which is what a connection must be — SQLite refuses to use one from another thread."""

        instance = _Instance(self, label=label, with_selection_store=with_selection_store)
        if keep:
            self.instances.append(instance)
        return instance

    # -- §9, walked for real ---------------------------------------------
    def consent(self, *, username: str = "hasan") -> dict[str, str]:
        """A fresh connector: code + PKCE, then the token set and the family it was minted into.

        A second call is a second consent, which is a second ``oauth_token.family_id`` for the same
        account — the unit the selection is keyed to, and therefore the unit two connectors of one
        user are isolated by.
        """

        session = self.identity.login(username, PASSWORD).token
        outcome = self.oauth.authorize(
            session_token=session,
            client_id=CLIENT_ID,
            redirect_uri=REDIRECT_URI,
            response_type="code",
            scope=" ".join(OAUTH_SCOPES),
            state="st-persist",
            code_challenge=CHALLENGE,
            code_challenge_method="S256",
            consent="allow",
        )
        code = (parse_qs(urlsplit(outcome.redirect_url or "").query).get("code") or [""])[0]
        assert code.startswith("cac_"), outcome.redirect_url
        issued = self.oauth.exchange_code(
            client_id=CLIENT_ID,
            code=code,
            redirect_uri=REDIRECT_URI,
            code_verifier=VERIFIER,
        )
        identity = self.oauth.resolve_access_token(issued.access_token)
        assert identity is not None and identity.family_id
        self.driver.commit()
        return {
            "access_token": issued.access_token,
            "refresh_token": issued.refresh_token or "",
            "grant_id": identity.family_id,
        }

    def rotate(self, grant: dict[str, str]) -> dict[str, str]:
        """Rotate a credential the way a 900-second expiry forces a connector to."""

        issued = self.oauth.refresh(client_id=CLIENT_ID, refresh_token=grant["refresh_token"])
        identity = self.oauth.resolve_access_token(issued.access_token)
        assert identity is not None
        grant["access_token"] = issued.access_token
        grant["refresh_token"] = issued.refresh_token or grant["refresh_token"]
        grant["grant_id"] = identity.family_id
        self.driver.commit()
        return grant

    def selections(self) -> list[tuple[str, str, str, str, str | None]]:
        """Every durable row, straight off the file — not through the object under test."""

        return list(
            self.driver.execute(
                "SELECT tenant_id, user_id, grant_id, project_id, revision_id "
                "FROM mcp_project_selection ORDER BY tenant_id, user_id, grant_id"
            ).fetchall()
        )

    def seed_selection(
        self, *, tenant_id: str, user_id: str, grant_id: str, project_id: str
    ) -> None:
        """Plant a row the connector itself could never have written, to test the read boundary."""

        SQLiteMCPProjectSelectionStore(self.driver).save(
            ProjectSelection(
                tenant_id=tenant_id,
                user_id=user_id,
                grant_id=grant_id,
                project_id=project_id,
            )
        )
        self.driver.commit()

    def snapshot(self) -> dict[str, list[tuple[Any, ...]]]:
        """The engineering data a selection must never touch, plus the accounts behind it."""

        return {
            name: list(self.driver.execute(f"SELECT * FROM {name} ORDER BY rowid"))
            for name in SNAPSHOT_TABLES
        }

    def close(self) -> None:
        for instance in self.instances:
            instance.close()
        self.driver.close()


@pytest.fixture(name="world")
def _world(tmp_path):
    world = _World(str(tmp_path / "cubi-persistence.db"))
    try:
        yield world
    finally:
        world.close()


def _refusal(answer: dict[str, Any]) -> str:
    """The named code of a JSON-RPC refusal, without its detail."""

    return str(answer["error"]["message"]).split(":", 1)[0]


def _payload(answer: dict[str, Any]) -> dict[str, Any]:
    result = answer["result"]
    assert not result.get("isError"), result
    return json.loads(result["content"][0]["text"])


# ------------------------------------------------------------------ leg 1
def test_01_a_selection_survives_an_access_token_rotation(world: _World) -> None:
    """Mandatory case 1: the credential changed, the grant did not, so the answer stands.

    This is the exact failure the durable store exists for, and the leg pins why it was a failure
    rather than a coincidence: the rotated token is asserted to resolve to a *different* ``scope_key``
    — the old key — so the pass below cannot come from the in-process mirror.
    """

    grant = world.consent()
    instance = world.instance(label="only")
    before = instance.authenticator.resolve(grant["access_token"])
    assert before.grant_id == grant["grant_id"]

    assert _payload(instance.select(grant["access_token"], PROJECT_A))["selected"] is True
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_A, None)]

    world.rotate(grant)
    after = instance.authenticator.resolve(grant["access_token"])
    assert after.scope_key != before.scope_key, "the rotation did not move the credential"
    assert after.grant_id == before.grant_id == grant["grant_id"]
    # The mirror was written under the old key, so it cannot be what answered.
    assert grant["access_token"] not in {
        key for key in instance.server._project_scope
    }, "the rotated token already had its own in-process pin"

    assert instance.capabilities(grant["access_token"]), "a rotation collapsed the catalog"
    context = instance.context(grant["access_token"])
    assert (context.project_id, context.source) == (PROJECT_A, CONTEXT_SOURCE_SELECTED)


# ------------------------------------------------------------------ leg 2
def test_02_a_selection_survives_the_refresh_token_and_chained_rotation(
    world: _World,
) -> None:
    """Mandatory case 2: through the refresh token itself, twice, the choice is still the choice.

    ``refresh`` rotates both halves — the presented refresh token dies behind it — so a key built on
    either credential is wrong twice over. The family is what stays, and it is what the row was
    written against, so two chained refreshes have to land on one selection, revision included.
    """

    grant = world.consent()
    instance = world.instance(label="only")
    assert (
        _payload(instance.select(grant["access_token"], PROJECT_B, revision_id="7"))["selected"]
        is True
    )

    originals = dict(grant)
    world.rotate(grant)
    middle = grant["access_token"]
    world.rotate(grant)
    assert grant["access_token"] not in (originals["access_token"], middle)
    assert grant["refresh_token"] != originals["refresh_token"]
    assert grant["grant_id"] == originals["grant_id"], "refresh changed the grant, not just a token"

    status = instance.status(grant["access_token"])
    assert status["authenticated"] is True
    assert status["context_project_id"] == PROJECT_B
    assert status["context_source"] == CONTEXT_SOURCE_SELECTED
    # The revision chosen at selection time travels with it rather than being re-guessed.
    assert status["context_revision_id"] == "7"
    assert status["scope_source"] == CONTEXT_SOURCE_SELECTED
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_B, "7")]

    # An instance that has never served this session answers both credentials from the one row. (A
    # rotated access token is not revoked by ``refresh`` until its own TTL, which is the §9 server's
    # business and not this line's; what matters here is that neither answer came from memory.)
    witness = world.instance(label="witness")
    assert witness.remembered() == 0
    assert witness.status(grant["access_token"])["context_revision_id"] == "7"
    assert witness.status(grant["access_token"])["context_project_id"] == PROJECT_B
    assert witness.capabilities(grant["access_token"])


# ------------------------------------------------------------------ leg 3
def test_03_a_selection_written_on_one_instance_is_read_by_another(world: _World) -> None:
    """Mandatory case 3: the instance boundary is real, and the store is what crosses it.

    Three instances, three connections, one file. The reader has never seen the selection request,
    so its ``_project_scope`` is empty by construction — asserted, not assumed. Then a fourth
    instance built the way a deployment that never composed the store is built answers with the
    selector alone: that negative control is the proof that the durability, and not shared test
    memory, is what made the other answer possible.
    """

    grant = world.consent()
    writer = world.instance(label="writer")
    assert _payload(writer.select(grant["access_token"], PROJECT_A))["selected"] is True
    assert writer.capabilities(grant["access_token"])

    reader = world.instance(label="reader")
    assert reader.remembered() == 0, "the second instance already knew the answer"
    assert reader.context(grant["access_token"]).project_id == PROJECT_A
    assert set(reader.capabilities(grant["access_token"])) == set(
        writer.capabilities(grant["access_token"])
    )
    # A call served by the instance that never chose anything still runs in the chosen project.
    assert _payload(reader.call(grant["access_token"], READ_TOOL))["kind"] == "form_template_list"

    # Third instance, still nothing in memory, still the same project.
    third = world.instance(label="third")
    assert third.status(grant["access_token"])["context_project_id"] == PROJECT_A

    without = world.instance(label="stateless", with_selection_store=False)
    assert without.remembered() == 0
    assert without.catalog(grant["access_token"]) == [PROJECT_SELECT_TOOL], (
        "a transport with no durable store published the catalog anyway"
    )
    assert _refusal(without.call(grant["access_token"], READ_TOOL)) == (
        REFUSAL_MEMBERSHIP_AMBIGUOUS
    )


# ------------------------------------------------------------------ leg 4
def test_04_two_grants_of_one_account_hold_two_selections(world: _World) -> None:
    """Mandatory case 4: per connector, not per user.

    Two consents mint two families for one ``(tenant, user)``. Each connector picks its own project
    and neither read may see the other's row — otherwise one window of the product leaks into
    another, which is precisely what the ``grant_id`` half of the triple exists to prevent.
    """

    desktop = world.consent()
    laptop = world.consent()
    assert desktop["grant_id"] != laptop["grant_id"]
    assert desktop["access_token"] != laptop["access_token"]

    instance = world.instance(label="both")
    assert _payload(instance.select(desktop["access_token"], PROJECT_A))["selected"] is True
    assert _payload(instance.select(laptop["access_token"], PROJECT_B))["selected"] is True

    assert instance.context(desktop["access_token"]).project_id == PROJECT_A
    assert instance.context(laptop["access_token"]).project_id == PROJECT_B
    assert sorted(
        (row[2], row[3]) for row in world.selections()
    ) == sorted([(desktop["grant_id"], PROJECT_A), (laptop["grant_id"], PROJECT_B)])

    # One server, two sessions: the in-process mirror is keyed per credential, the row per grant.
    assert instance.remembered() == 2

    # Revoking one connector ends that connector's context and leaves the other's standing.
    world.oauth.revoke(client_id=CLIENT_ID, token=laptop["access_token"])
    assert _refusal(instance.ask("tools/list", token=laptop["access_token"])) == AUTH_INVALID_TOKEN
    assert instance.context(desktop["access_token"]).project_id == PROJECT_A
    assert _payload(instance.call(desktop["access_token"], READ_TOOL))["library"] == "project"


# ------------------------------------------------------------------ leg 5
def test_05_no_row_crosses_a_user_or_a_tenant(world: _World) -> None:
    """Mandatory case 5: the triple *is* the primary key, so a partial match reads nothing.

    A replayed or collided ``grant_id`` is the interesting case, and it is the one a column-and-check
    implementation gets wrong: reading by two of the three values would hand MARA a project she never
    selected. The leg then shows both accounts resolving their own rows through their own credentials.
    """

    hasan = world.consent()
    mara = world.consent(username="mara")
    assert hasan["grant_id"] != mara["grant_id"]

    instance = world.instance(label="both")
    assert _payload(instance.select(hasan["access_token"], PROJECT_A))["selected"] is True
    # MARA's single membership resolves with no selection at all.
    assert instance.context(mara["access_token"]).source == CONTEXT_SOURCE_MEMBERSHIP
    assert instance.context(mara["access_token"]).project_id == PROJECT_B

    # Plant HASAN's project against MARA's grant, and MARA's grant id under HASAN's user.
    world.seed_selection(
        tenant_id=TENANT, user_id=HASAN, grant_id=mara["grant_id"], project_id=PROJECT_GAMMA
    )
    world.seed_selection(
        tenant_id=FOREIGN_TENANT, user_id=HASAN, grant_id=hasan["grant_id"], project_id=FOREIGN_PROJECT
    )

    assert instance.context(hasan["access_token"]).project_id == PROJECT_A
    assert instance.context(mara["access_token"]).project_id == PROJECT_B
    assert _payload(instance.call(hasan["access_token"], READ_TOOL))["library"] == "project"

    # The planted rows are reachable only by their own exact triple, which nothing presents.
    assert (
        instance.selection.load(
            tenant_id=TENANT, user_id=HASAN, grant_id=hasan["grant_id"]
        ).project_id
        == PROJECT_A
    )
    assert (
        instance.selection.load(
            tenant_id=TENANT, user_id=MARA, grant_id=hasan["grant_id"]
        )
        is None
    )
    assert (
        instance.selection.load(
            tenant_id=FOREIGN_TENANT, user_id=MARA, grant_id=mara["grant_id"]
        )
        is None
    )
    # Neither account was moved by the other's row, and neither learned a project of another tenant.
    assert instance.status(hasan["access_token"])["context_project_id"] == PROJECT_A
    assert instance.status(mara["access_token"])["context_project_id"] == PROJECT_B


# ------------------------------------------------------------------ leg 6
def test_06_a_selection_cannot_reach_a_project_the_account_is_not_in(world: _World) -> None:
    """Mandatory case 6: naming a project is not being entitled to it, at either door.

    The write door refuses before anything is stored, so a selection cannot be used to seed a context.
    The read door is the deeper half: a row that says ``project-gamma`` — planted as a stolen or
    corrupted write would — is refused on every request and then forgotten, rather than honoured
    because "the store said so".
    """

    grant = world.consent()
    instance = world.instance(label="only")

    refused = instance.select(grant["access_token"], PROJECT_GAMMA)
    assert _refusal(refused) == "MCP_PROJECT_NOT_AUTHORIZED", refused
    assert world.selections() == [], "a refused selection reached the durable store"
    assert instance.remembered() == 0, "a refused selection reached process memory"
    assert instance.catalog(grant["access_token"]) == [PROJECT_SELECT_TOOL]

    # The same rule, stated once, is what both doors run.
    allowed, _reason = selection_is_authorized(
        tenant_id=TENANT,
        user_id=HASAN,
        project_id=PROJECT_GAMMA,
        project_access=instance.access,
        reader=instance.reader,
        global_admin=False,
    )
    assert allowed is False

    # Now the read door: a row that could not have been written honestly is not honoured.
    world.seed_selection(
        tenant_id=TENANT, user_id=HASAN, grant_id=grant["grant_id"], project_id=PROJECT_GAMMA
    )
    context = instance.context(grant["access_token"])
    assert context.project_id != PROJECT_GAMMA, context
    assert context.refusal == REFUSAL_MEMBERSHIP_AMBIGUOUS, context.refusal
    # And it is not left on the books to refuse every later request forever.
    assert world.selections() == [], world.selections()
    assert _refusal(instance.call(grant["access_token"], READ_TOOL)) == (
        REFUSAL_MEMBERSHIP_AMBIGUOUS
    )


# ------------------------------------------------------------------ leg 7
def test_07_revoking_the_grant_ends_the_context_it_chose(world: _World) -> None:
    """Mandatory case 7: a revoked grant is not a session with a stale preference.

    Revocation kills the family and the identity is re-resolved on every request, so the bearer stops
    resolving at the door rather than inside the project check. The row a server-side revoke leaves
    behind belongs to a credential nothing can present; a *new* consent mints a new family, which is
    a fresh resolution rather than the old project handed over for free.
    """

    grant = world.consent()
    instance = world.instance(label="only")
    assert _payload(instance.select(grant["access_token"], PROJECT_A))["selected"] is True
    assert instance.capabilities(grant["access_token"])

    world.oauth.revoke(client_id=CLIENT_ID, token=grant["access_token"])

    assert _refusal(instance.ask("tools/list", token=grant["access_token"])) == (
        AUTH_INVALID_TOKEN
    )
    with pytest.raises(OAuthError):
        world.oauth.refresh(client_id=CLIENT_ID, refresh_token=grant["refresh_token"])

    # The dead family's row is still on disk and still reaches nobody.
    assert [row[2] for row in world.selections()] == [grant["grant_id"]]

    fresh = world.consent()
    assert fresh["grant_id"] != grant["grant_id"]
    assert fresh["access_token"] != grant["access_token"]
    # Two projects, no selection under the new family: the selector, not project-alpha's catalog.
    assert instance.catalog(fresh["access_token"]) == [PROJECT_SELECT_TOOL]
    assert instance.context(fresh["access_token"]).refusal == REFUSAL_MEMBERSHIP_AMBIGUOUS
    assert _refusal(instance.call(fresh["access_token"], READ_TOOL)) == (
        REFUSAL_MEMBERSHIP_AMBIGUOUS
    )

    # The connector's own door does clean up: disconnecting forgets the row as well as the grant.
    assert _payload(instance.select(fresh["access_token"], PROJECT_B))["selected"] is True
    assert instance.ask("auth/logout", token=fresh["access_token"])["result"]["revoked"] is True
    assert [row[2] for row in world.selections()] == [grant["grant_id"]], world.selections()


# ------------------------------------------------------------------ leg 8
def test_08_losing_the_membership_invalidates_a_stored_selection(world: _World) -> None:
    """Mandatory case 8: the row outlives its request, so its authority is read again every call.

    Deleting a grant is the product's own ``delete_grant``, not a fixture tweak. Afterwards the
    stored selection is refused and forgotten, and the session falls back to the ordinary
    resolution — here the project that is left, which is the honest answer: the account may still
    act there, and nothing is served from a membership that no longer exists.
    """

    grant = world.consent()
    instance = world.instance(label="only")
    assert _payload(instance.select(grant["access_token"], PROJECT_A))["selected"] is True
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_A, None)]
    assert instance.capabilities(grant["access_token"])

    assert (
        SqlProjectAccessStore.for_preview(world.driver).delete_grant(TENANT, PROJECT_A, HASAN)
        is True
    )
    world.driver.commit()

    context = instance.context(grant["access_token"])
    assert context.project_id == PROJECT_B, context
    assert context.source == CONTEXT_SOURCE_MEMBERSHIP, context.refusal
    assert world.selections() == [], "the stale selection stayed on the books"
    assert instance.remembered() == 0, "the stale selection stayed in this process"

    # And the catalog follows the fallback rather than the row.
    assert instance.status(grant["access_token"])["context_project_id"] == PROJECT_B
    assert _payload(instance.call(grant["access_token"], READ_TOOL))["kind"] == (
        "form_template_list"
    )

    # A second read of the same grant, from another instance, agrees.
    other = world.instance(label="witness")
    assert other.context(grant["access_token"]).project_id == PROJECT_B

    # Re-granting resurrects nothing: the account is ambiguous again, exactly as it was before the
    # first selection, because the choice was forgotten rather than parked. Selecting puts it back.
    world.grant_membership(TENANT, PROJECT_A, HASAN)
    world.driver.commit()
    restored = instance.context(grant["access_token"])
    assert restored.refusal == REFUSAL_MEMBERSHIP_AMBIGUOUS, restored
    assert instance.catalog(grant["access_token"]) == [PROJECT_SELECT_TOOL]
    assert _payload(instance.select(grant["access_token"], PROJECT_A))["selected"] is True
    assert instance.context(grant["access_token"]).project_id == PROJECT_A
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_A, None)]


# ------------------------------------------------------------------ leg 9
def test_09_an_unknown_project_and_a_foreign_one_refuse_identically(world: _World) -> None:
    """Mandatory case 9: a selection cannot enumerate, and a bad id leaves nothing behind.

    "Not yours" and "not there" answer with the same bytes, which is the disclosure the resolver was
    written to avoid. Neither one stores a row, and neither one touches the engineering tables — so a
    model cannot walk a deployment's tenancies through the selector.
    """

    grant = world.consent()
    instance = world.instance(label="only")
    before = world.snapshot()

    nonexistent = instance.select(grant["access_token"], "project-that-does-not-exist")
    foreign = instance.select(grant["access_token"], FOREIGN_PROJECT)
    same_name_other_tenant = instance.select(grant["access_token"], PROJECT_GAMMA)

    assert _refusal(nonexistent) == "MCP_PROJECT_NOT_AUTHORIZED", nonexistent
    assert _refusal(foreign) == _refusal(nonexistent), "the two refusals are distinguishable"
    assert _refusal(same_name_other_tenant) == _refusal(nonexistent)
    # Identical payloads, so the answer cannot be read as a probe result.
    assert foreign["error"] == nonexistent["error"], (foreign["error"], nonexistent["error"])
    assert world.selections() == []
    assert world.snapshot() == before

    # Malformed names are a parameter fault, not a membership read, and not a stored row either.
    for bad in ("", "   ", None, 12345, ["project-alpha"]):
        answer = instance.select(grant["access_token"], bad)
        assert "error" in answer, bad
        assert _refusal(answer) != "MCP_PROJECT_NOT_AUTHORIZED"
    assert world.selections() == []
    assert world.snapshot() == before

    # And the enum the selector publishes holds only the caller's own projects.
    listed = instance.ask("tools/list", token=grant["access_token"])["result"]["tools"][0]
    assert sorted(listed["inputSchema"]["properties"]["project_id"]["enum"]) == sorted(
        [PROJECT_A, PROJECT_B]
    )


# ----------------------------------------------------------------- leg 10
def test_10_concurrent_selections_settle_on_one_whole_row(world: _World) -> None:
    """Mandatory case 10: racing writers leave one complete answer, never a torn or doubled row.

    Eight threads, eight connections, one ``(tenant, user, grant)``, sixty interleaved writes. Each
    write pairs a project with a revision that names it, so a torn row — one half from a competing
    upsert — is detectable rather than plausible. The primary key plus the upsert is the whole claim:
    exactly one row survives, it is one of the eight, and the reader never observes a mismatch.
    """

    grant = world.consent()
    pairs = [(PROJECT_A, "a-0"), (PROJECT_B, "b-1")]
    errors: list[BaseException] = []
    observed: list[tuple[str, str]] = []
    writers_done: list[int] = []
    clock: dict[str, float] = {}
    start = threading.Barrier(LEG10_WRITERS + 1)

    def writer(index: int) -> None:
        conn = _connect(world.path)
        try:
            store = SQLiteMCPProjectSelectionStore(conn)
            start.wait(60)
            project, revision = pairs[index % 2]
            for _ in range(LEG10_SAVES):
                store.save(
                    ProjectSelection(
                        tenant_id=TENANT,
                        user_id=HASAN,
                        grant_id=grant["grant_id"],
                        project_id=project,
                        revision_id=revision,
                    )
                )
        except BaseException as exc:  # recorded, then asserted away
            errors.append(exc)
        finally:
            conn.close()
            writers_done.append(index)

    def reader() -> None:
        conn = _connect(world.path)
        try:
            store = SQLiteMCPProjectSelectionStore(conn)
            start.wait(60)
            t0 = time.monotonic()
            samples = 0
            first_hit = -1.0
            # Sample while the race is still running, and until a row has been seen. The old bound was
            # a bare count of loads, which let a reader scheduled first retire having proven nothing;
            # the wall clock is the budget that guarantees the samples overlap the writes.
            while (
                len(writers_done) < LEG10_WRITERS or not observed
            ) and samples < LEG10_READER_SAMPLES and time.monotonic() - t0 < LEG10_READER_WINDOW_S:
                samples += 1
                row = store.load(
                    tenant_id=TENANT, user_id=HASAN, grant_id=grant["grant_id"]
                )
                if row is not None:
                    if first_hit < 0:
                        first_hit = time.monotonic() - t0
                    observed.append((row.project_id, row.revision_id or ""))
            clock["samples"] = float(samples)
            clock["window_s"] = time.monotonic() - t0
            clock["first_hit_s"] = first_hit
        except BaseException as exc:
            errors.append(exc)
        finally:
            conn.close()

    threads = [
        threading.Thread(target=writer, args=(index,)) for index in range(LEG10_WRITERS)
    ]
    threads.append(threading.Thread(target=reader))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)
        assert not thread.is_alive(), "a racing writer never finished"

    assert not errors, errors
    assert clock, "the reader recorded no wait at all"
    print(
        "leg10 measured: reader spanned %.2fs of the %.0fs budget over %d loads, "
        "first row at %.3fs, %d whole-row observations"
        % (
            clock["window_s"],
            LEG10_READER_WINDOW_S,
            int(clock["samples"]),
            clock["first_hit_s"],
            len(observed),
        )
    )
    assert clock["window_s"] <= LEG10_READER_WINDOW_S + 1.0, clock
    assert clock["first_hit_s"] >= 0.0, clock
    rows = world.selections()
    assert len(rows) == 1, rows
    assert rows[0][3] in (PROJECT_A, PROJECT_B)
    assert rows[0][4] in ("a-0", "b-1")
    # No observation ever caught half of a write.
    assert set(observed) <= set(pairs), set(observed) - set(pairs)
    assert observed, "the reader never saw a row at all"

    # A server reads exactly what the race settled on, from a connection that never wrote.
    instance = world.instance(label="after")
    assert instance.context(grant["access_token"]).project_id == rows[0][3]
    assert instance.context(grant["access_token"]).revision_id == rows[0][4]

    # The same race through the connector's own door, which is the shape a serverless deployment
    # actually has: concurrent requests, one per instance, all for one grant. Each racer builds its
    # own server rather than sharing this one's SQLite connection across threads.
    raced: list[BaseException] = []

    def select(project: str) -> None:
        racer = None
        try:
            racer = world.instance(label=f"racer-{project}", keep=False)
            answer = racer.select(grant["access_token"], project, revision_id="7")
            assert "error" not in answer, answer
        except BaseException as exc:
            raced.append(exc)
        finally:
            if racer is not None:
                racer.close()

    callers = [
        threading.Thread(target=select, args=(project,))
        for project in (PROJECT_A, PROJECT_B)
        for _ in range(2)
    ]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join(60)
    assert not raced, raced
    assert len(world.selections()) == 1, world.selections()

    # Control that bites: the comparison above is not vacuous. A pair no writer ever held, saved and
    # read back through the same store on a second consent, is reported by the very set difference the
    # leg relies on - so a pass on ``observed`` means the channel was watching rather than blind.
    control = world.consent()
    conn = _connect(world.path)
    try:
        store = SQLiteMCPProjectSelectionStore(conn)
        store.save(
            ProjectSelection(
                tenant_id=TENANT,
                user_id=HASAN,
                grant_id=control["grant_id"],
                project_id=PROJECT_A,
                revision_id="torn-revision",
            )
        )
        seen = store.load(tenant_id=TENANT, user_id=HASAN, grant_id=control["grant_id"])
    finally:
        conn.close()
    assert seen is not None
    planted = (seen.project_id, seen.revision_id or "")
    assert planted not in set(pairs), planted
    assert (set(observed) | {planted}) - set(pairs) == {planted}, "the torn-write comparison is vacuous"


# ----------------------------------------------------------------- leg 11
def test_11_an_ambiguous_session_gets_only_the_selector_until_it_resolves(
    world: _World,
) -> None:
    """Mandatory case 11: the selector-only catalog is stable, repeatable, and instance-independent.

    Before a selection the account is in two projects, so naming one would be a guess. Every request
    on every instance answers with exactly the selector — never an empty list, never a guessed
    catalog — and the selector carries the account's own candidates so a host can resolve itself.
    """

    grant = world.consent()
    first = world.instance(label="edge-a")
    second = world.instance(label="edge-b")

    for attempt in range(3):
        assert first.catalog(grant["access_token"]) == [PROJECT_SELECT_TOOL], attempt
        assert second.catalog(grant["access_token"]) == [PROJECT_SELECT_TOOL], attempt
        for name in (READ_TOOL, "form_library_search"):
            refused = first.call(grant["access_token"], name)
            assert _refusal(refused) == REFUSAL_MEMBERSHIP_AMBIGUOUS, (attempt, name, refused)
            assert refused["error"]["data"]["membership_count"] == 2, refused
            assert sorted(refused["error"]["data"]["candidates"]) == sorted([PROJECT_A, PROJECT_B])

    selector = first.ask("tools/list", token=grant["access_token"])["result"]["tools"][0]
    assert selector["name"] == PROJECT_SELECT_TOOL
    assert selector["inputSchema"]["required"] == ["project_id"]
    assert sorted(selector["inputSchema"]["properties"]["project_id"]["enum"]) == sorted(
        [PROJECT_A, PROJECT_B]
    )
    # Neither instance remembered anything, and no row exists yet: the state is pure resolution.
    assert first.remembered() == 0 and second.remembered() == 0
    assert world.selections() == []

    # Until it resolves — through the first instance, observed by the second.
    assert _payload(first.select(grant["access_token"], PROJECT_B))["selected"] is True
    assert second.remembered() == 0
    assert second.capabilities(grant["access_token"]), "the far edge was still serving one tool"
    assert PROJECT_SELECT_TOOL in second.catalog(grant["access_token"])
    # The selector stays published beside the capabilities: moving a session is still callable.
    assert _payload(second.call(grant["access_token"], READ_TOOL))["kind"] == (
        "form_template_list"
    )


# ----------------------------------------------------------------- leg 12
def test_12_a_valid_selection_publishes_the_full_authorized_catalog(world: _World) -> None:
    """Mandatory case 12: after the choice, the project's tools are there and one really answers.

    "There" is measured against the same gateway the deployment would serve for that project — the
    real registry, the real Engineering authorizer, the real membership rows — so the claim is not
    ``count > 1``. It is that the connector publishes the authorized surface of the project it chose,
    on an instance that never chose it, and that a genuine read-only tool runs there.
    """

    grant = world.consent()
    chooser = world.instance(label="chooser")
    assert _payload(chooser.select(grant["access_token"], PROJECT_A))["selected"] is True

    serving = world.instance(label="serving")
    names = serving.catalog(grant["access_token"])
    capabilities = [name for name in names if name != PROJECT_SELECT_TOOL]
    assert len(capabilities) >= 20, len(capabilities)
    assert READ_TOOL in capabilities
    # The catalog is the gateway's own discoverable set for this principal, not a fixture list.
    discoverable = {
        contract.capability_id
        for contract in serving.gateway.registry.snapshot()
        if "qoder" in tuple(contract.supported_hosts or ())
    }
    assert set(capabilities) <= discoverable

    answer = serving.call(grant["access_token"], READ_TOOL)
    payload = _payload(answer)
    assert payload["kind"] == "form_template_list"
    assert payload["library"] == "project"
    assert isinstance(payload["templates"], list)
    assert payload["contract_version"] == "cubi-form-builder-api.v1"

    # The authorizer saw the chosen project, not a tenant default and not a request-supplied id.
    status = serving.status(grant["access_token"])
    assert status["context_project_id"] == PROJECT_A
    assert status["context_source"] == CONTEXT_SOURCE_SELECTED
    # No revision was named, so none is frozen: the session works from the project's current one,
    # which is why the row carries NULL rather than a version that would go stale on the next write.
    assert status["context_revision_id"] is None, status
    assert "context_refusal" not in status, status
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_A, None)]

    # Switching to the other project moves the catalog's *subject*, and the row follows.
    assert (
        _payload(serving.select(grant["access_token"], PROJECT_B, revision_id="7"))["selected"]
        is True
    )
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_B, "7")]
    assert serving.status(grant["access_token"])["context_revision_id"] == "7"
    assert _payload(serving.call(grant["access_token"], READ_TOOL))["library"] == "project"


# ----------------------------------------------------------------- leg 13
def test_13_selecting_creates_no_project_no_membership_and_no_credential(
    world: _World,
) -> None:
    """Mandatory case 13: the entire feature is one row in ``mcp_project_selection``.

    Snapshots around a consent, a selection, a catalog, a real read, a rotation and a disconnect: the
    project tables and the account table come back identical. The only writes a selection may make
    are its own row and — on ``auth/logout`` — the removal of that row.
    """

    baseline = world.snapshot()
    grant = world.consent()
    instance = world.instance(label="only")
    after_consent = world.snapshot()

    assert _payload(instance.select(grant["access_token"], PROJECT_A))["selected"] is True
    assert instance.capabilities(grant["access_token"])
    assert _payload(instance.call(grant["access_token"], READ_TOOL))["kind"] == (
        "form_template_list"
    )
    world.rotate(grant)
    assert instance.context(grant["access_token"]).project_id == PROJECT_A
    assert instance.status(grant["access_token"])["context_project_id"] == PROJECT_A

    assert world.snapshot() == after_consent, "a selection changed engineering data"
    # A consent mints credential rows and stamps the account's last login — the OAuth server's
    # business — but it never touches the project register or a membership row.
    assert after_consent[PROJECT_TABLE] == baseline[PROJECT_TABLE]
    assert after_consent[MEMBER_TABLE] == baseline[MEMBER_TABLE]
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_A, None)]

    # A refusal changes nothing either, and disconnecting removes exactly the one row it wrote.
    assert "error" in instance.select(grant["access_token"], FOREIGN_PROJECT)
    assert world.snapshot() == after_consent
    assert instance.ask("auth/logout", token=grant["access_token"])["result"]["revoked"] is True
    assert world.selections() == []
    assert world.snapshot() == after_consent
    assert _refusal(instance.ask("tools/list", token=grant["access_token"])) == (
        AUTH_INVALID_TOKEN
    )


# ------------------------------------------------------- hosted transport
def _rpc(method: str, *, request_id: int = 1, **params: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


def _post(
    transport,
    payload: dict[str, Any],
    *,
    token: str,
    session: str | None = None,
) -> tuple[int, dict[str, str], Any]:
    headers = {"Authorization": f"Bearer {token}"}
    if session is not None:
        headers[SESSION_HEADER] = session
    body = json.dumps(payload).encode("utf-8")
    answer = transport.handle("POST", MCP_ENDPOINT, body=body, headers=headers)
    assert answer is not None, MCP_ENDPOINT
    status, response_headers, raw = answer
    return status, response_headers, (json.loads(raw.decode("utf-8")) if raw else None)


def _open(transport, token: str) -> str:
    status, headers, answer = _post(
        transport, _rpc("initialize", request_id=0), token=token
    )
    assert status == 200, (status, answer)
    return headers[SESSION_HEADER]


def test_14_the_hosted_transport_shares_one_selection_across_two_instances(
    world: _World,
) -> None:
    """The same durability on the transport a hosted Qoder connection actually speaks.

    Two :class:`~construction_pm.http.mcp_http_routes.MCPHttpRoutes` objects, two connections, two
    per-session server caches — the shape of two serverless invocations of one deployment. Selecting
    through the first and discovering through the second is what a Qoder reconnect does when the
    router moves, and the second answer has to be the catalog rather than the selector.
    """

    grant = world.consent()
    edges = []
    for label in ("edge-a", "edge-b"):
        instance = world.instance(label=label)
        routes = build_mcp_http_routes(
            gateway=instance.gateway,
            authenticator=instance.authenticator,
            project_access=instance.access,
            project_reader=instance.reader,
            project_selection=instance.selection,
            issuer=ORIGIN,
        )
        edges.append((instance, routes))

    _, first = edges[0]
    _, second = edges[1]
    session = _open(first, grant["access_token"])

    status, _, before = _post(first, _rpc("tools/list"), token=grant["access_token"], session=session)
    assert [tool["name"] for tool in before["result"]["tools"]] == [PROJECT_SELECT_TOOL]

    status, _, answered = _post(
        first,
        _rpc(
            "tools/call",
            name=PROJECT_SELECT_TOOL,
            arguments={"project_id": PROJECT_A},
        ),
        token=grant["access_token"],
        session=session,
    )
    assert status == 200, answered
    assert _payload(answered)["selected"] is True

    # The far edge never saw that call; it opens its own session here for the first time.
    far = _open(second, grant["access_token"])
    _, _, listed = _post(second, _rpc("tools/list"), token=grant["access_token"], session=far)
    names = [tool["name"] for tool in listed["result"]["tools"]]
    assert len([name for name in names if name != PROJECT_SELECT_TOOL]) >= 20, names

    _, _, called = _post(
        second,
        _rpc("tools/call", name=READ_TOOL, arguments={}),
        token=grant["access_token"],
        session=far,
    )
    assert _payload(called)["kind"] == "form_template_list"
    # The only place the far edge could have learned this is the relation itself: it never ran the
    # selection, and each transport keeps its own per-session server objects.
    assert world.selections() == [(TENANT, HASAN, grant["grant_id"], PROJECT_A, None)]

    # A rotated credential, on the edge that did not write it, still resolves the same project.
    world.rotate(grant)
    rotated = _open(second, grant["access_token"])
    _, _, after = _post(second, _rpc("tools/list"), token=grant["access_token"], session=rotated)
    assert len(after["result"]["tools"]) == len(listed["result"]["tools"]), after
    _, _, status_answer = _post(
        second, _rpc("auth/status"), token=grant["access_token"], session=rotated
    )
    assert status_answer["result"]["context_project_id"] == PROJECT_A
    assert status_answer["result"]["context_source"] == CONTEXT_SOURCE_SELECTED


def test_15_a_transport_without_the_store_degrades_instead_of_failing(world: _World) -> None:
    """A composition that has not handed over the store still answers, honestly.

    The parameter is optional on both transports, so a deployment that predates it must not lose its
    connector: it keeps the old process-local behaviour, which means the selection is real inside one
    instance and invisible to its neighbour. That gap is asserted here rather than left implied,
    because it is the difference between «optional» and «silently broken».
    """

    grant = world.consent()
    holder = world.instance(label="holder")
    routes = build_mcp_http_routes(
        gateway=holder.gateway,
        authenticator=holder.authenticator,
        project_access=holder.access,
        project_reader=holder.reader,
        issuer=ORIGIN,
    )
    session = _open(routes, grant["access_token"])
    status, _, answered = _post(
        routes,
        _rpc("tools/call", name=PROJECT_SELECT_TOOL, arguments={"project_id": PROJECT_A}),
        token=grant["access_token"],
        session=session,
    )
    assert status == 200, answered
    _, _, listed = _post(routes, _rpc("tools/list"), token=grant["access_token"], session=session)
    assert len(listed["result"]["tools"]) > 1
    # Nothing reached storage, and the same selection is not waiting for another instance.
    assert world.selections() == []
