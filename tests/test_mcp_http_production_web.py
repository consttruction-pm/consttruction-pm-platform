"""The hosted MCP surface over the real deployment boundary, gate included.

``test_mcp_http_routes.py`` drives the transport and
``test_mcp_http_production_composition.py`` drives the composed API. Neither one sees
the layer this file is about: ``ProductionWebApp``, which rejects a state-changing
``/api`` call whose browser Origin does not match its own host.

That layer decided whether a tools-bearing witness was possible at all. Measured on the
live Preview on 2026-12-23, an anonymous ``POST /api/mcp`` answered
``403 {"code": "CSRF_ORIGIN_MISMATCH"}`` - the gate fired before the transport, so the
401 challenge that tells a connector to authorize was unreachable, and no amount of
Qoder-side packaging could discover §9. The legs below pin both halves of the fix: the
bearer endpoint is exempt from a gate that protects a credential it never reads, and the
gate is still standing on every cookie surface.
"""

from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path
from urllib.parse import quote
from urllib.parse import parse_qs, urlsplit

import pytest

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway
from construction_pm.deployment.production_web import (
    OAUTH_METADATA_PATH,
    ProductionWebApp,
    StaticSite,
)
from construction_pm.http.mcp_http_routes import (
    MCP_ENDPOINT,
    PROTECTED_RESOURCE_PATH,
    build_mcp_http_routes,
)
from construction_pm.http.oauth_routes import TOKEN_ENDPOINT, build_oauth_routes
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.mcp_authentication import MCPAuthenticator
from construction_pm.oauth_authorization import OAUTH_SCOPES, OAuthAuthorizationService
from construction_pm.oauth_store import SQLiteOAuthStore

ORIGIN = "https://cubi.example.test"
SECRET = "mcp-web-test-secret-0123456789abcde"
PASSWORD = "correct horse battery staple"
EMAIL = "hasan@cubi.test"
CLIENT_ID = "cubi-client-qoder"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
# RFC 7636 Appendix B, so the credential is issued by a real PKCE exchange.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


class _NoAuthorizer:
    def authorize(self, contract, principal, payload, *, is_read_only):
        raise AssertionError("no capability may be reached without a bearer")


class _NoopAudit:
    def record(self, *args, **kwargs):
        return None


def _lifecycle_stub() -> ProjectLifecycleHttpRoutes:
    class _Sessions:
        def get(self, session_id):
            return None

    class _Projects:
        def list_for_user(self, tenant_id, user_id):
            return (ProjectSummary("p1", tenant_id, "Dam", 9),)

        def get_for_user(self, tenant_id, project_id, user_id):
            return ProjectSummary(project_id, tenant_id, "Dam", 9)

    service = ProjectLifecycleService(_Sessions(), _Projects(), default_project_policy())
    return ProjectLifecycleHttpRoutes(ProjectLifecycleAPI(service))


def _world(tmp_path: Path, *, oauth_enabled: bool = True):
    (tmp_path / "login.html").write_text(
        "<!doctype html><title>CUBI Login</title>", encoding="utf-8"
    )
    (tmp_path / "app.html").write_text("<title>work</title>", encoding="utf-8")
    connection = sqlite3.connect(":memory:")
    identity_store = SQLiteIdentityStore(connection)
    identity_store.initialize()
    identity_store.upsert_user(
        IdentityUser(
            user_id="u-1",
            tenant_id="t-1",
            email=EMAIL,
            display_name="Hasan",
            roles=frozenset({"planner"}),
            password_hash=hash_password(PASSWORD),
            username="hasan",
            account_type="pro_user",
        )
    )
    identity = IdentityService(identity_store, csrf_secret=SECRET)
    grants = SQLiteOAuthStore(connection)
    grants.initialize()
    service = OAuthAuthorizationService(grants, identity, issuer=ORIGIN)
    service.register_client(
        client_name="Qoder Desktop",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )
    api_app = ProjectLifecycleWsgiApp(
        _lifecycle_stub(),
        extra_routes=(
            build_oauth_routes(service=service, identity=identity),
            build_mcp_http_routes(
                gateway=UniversalCapabilityGateway(
                    CapabilityRegistry(), authorizer=_NoAuthorizer(), audit_sink=_NoopAudit()
                ),
                authenticator=MCPAuthenticator(identity, oauth_service=service),
                issuer=service.issuer,
            ),
        ),
    )
    app = ProductionWebApp(
        api_app=api_app,
        identity=identity,
        site=StaticSite(tmp_path),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready", "components": []},
        oauth_enabled=oauth_enabled,
    )
    return {"app": app, "identity": identity, "service": service, "connection": connection}


def _call(
    app,
    method: str,
    path: str,
    *,
    query: str = "",
    payload: dict[str, object] | None = None,
    cookie: str = "",
    token: str | None = None,
    origin: str | None = ORIGIN,
    headers: dict[str, str] | None = None,
):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "wsgi.input": io.BytesIO(body),
        "wsgi.url_scheme": "https",
        "HTTP_COOKIE": cookie,
    }
    if origin is not None:
        environ["HTTP_ORIGIN"] = origin
    if token is not None:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = response_headers

    raw = b"".join(app(environ, start_response))
    out: dict[str, list[str]] = {}
    for key, value in captured["headers"]:
        out.setdefault(key.lower(), []).append(value)
    text = raw.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    return int(str(captured["status"]).split()[0]), out, text, parsed


def _bearer(world) -> str:
    outcome = world["service"].authorize(
        session_token=world["identity"].login(EMAIL, PASSWORD).token,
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
    return world["service"].exchange_code(
        client_id=CLIENT_ID, code=code, redirect_uri=REDIRECT_URI, code_verifier=VERIFIER
    ).access_token


@pytest.fixture()
def world(tmp_path: Path):
    made = _world(tmp_path)
    yield made
    made["connection"].close()


# -- the bearer endpoint is not a cookie surface -------------------------


def test_an_anonymous_connector_post_reaches_the_transport(world) -> None:
    """No Origin header at all: that is a native connector, not an attack."""

    status, headers, text, body = _call(
        world["app"], "POST", MCP_ENDPOINT, payload={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        origin=None,
    )
    assert status == 401, text
    assert body["error"] == "invalid_token"
    assert headers["www-authenticate"][0].startswith("Bearer")
    assert "resource_metadata" in headers["www-authenticate"][0]


def test_the_document_the_challenge_names_is_served_by_the_same_host(world) -> None:
    _, headers, _, _ = _call(
        world["app"], "POST", MCP_ENDPOINT, payload={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        origin=None,
    )
    pointer = headers["www-authenticate"][0].split('resource_metadata="', 1)[1].split('"', 1)[0]
    assert pointer.startswith(ORIGIN)
    path = urlsplit(pointer).path
    status, doc_headers, _, document = _call(world["app"], "GET", path, origin=None)
    assert status == 200
    assert document["resource"] == f"{ORIGIN}{MCP_ENDPOINT}"
    assert document["authorization_servers"] == [ORIGIN]
    assert doc_headers["access-control-allow-origin"] == ["*"]
    # The chain ends where §9 says it ends.
    as_status, _, _, metadata = _call(world["app"], "GET", OAUTH_METADATA_PATH, origin=None)
    assert as_status == 200
    assert metadata["issuer"] == document["authorization_servers"][0]
    assert metadata["token_endpoint"] == f"{ORIGIN}{TOKEN_ENDPOINT}"


def test_a_cross_site_page_with_a_live_cookie_still_gets_no_session(
    world, tmp_path: Path
) -> None:
    """The exemption opens no CSRF surface: the transport never reads the cookie.

    A browser on another host POSTs with a signed-in CUBI cookie and no bearer. If the
    transport treated ambient cookie authority as a credential this would open an MCP
    session for a page that never authorized one.
    """

    status, headers, text, body = _call(
        world["app"], "POST", "/api/session", payload={"email": EMAIL, "password": PASSWORD}
    )
    assert status == 200, (status, text, body)
    cookie = next(
        value.split(";", 1)[0]
        for value in headers["set-cookie"]
        if value.startswith("cp_session=")
    )

    status, headers, text, body = _call(
        world["app"], "POST", MCP_ENDPOINT, payload={"jsonrpc": "2.0", "id": 0, "method": "initialize"},
        cookie=cookie, origin="https://attacker.example",
    )
    assert status == 401, text
    assert body["error"] == "invalid_token"
    assert "mcp-session-id" not in headers


def test_the_protection_document_answers_both_discovered_names(world) -> None:
    bodies = []
    for path in (PROTECTED_RESOURCE_PATH, PROTECTED_RESOURCE_PATH + MCP_ENDPOINT):
        status, _, text, body = _call(world["app"], "GET", path, origin=None)
        assert status == 200, (path, text)
        bodies.append(body)
    assert bodies[0] == bodies[1]


def test_the_documentation_pointers_name_pages_the_site_ships(world) -> None:
    """A connector must be able to read the page either document advertises.

    The first live witness probed the published documents and got ``/docs/integrations/qoder``
    back from both - a repository path the deployment never serves: the same host answered it
    with the platform 404. Rather than restating a route in a test, this leg follows each field
    out of the composed documents and resolves it the way the static site does -
    ``<path>/index.html`` under ``apps/web/public``, or the file itself - so pointing at an
    unserved path fails here.
    """

    site = Path(__file__).resolve().parents[1] / "apps" / "web" / "public"
    for path, field in (
        (PROTECTED_RESOURCE_PATH, "resource_documentation"),
        (OAUTH_METADATA_PATH, "service_documentation"),
    ):
        status, _, text, body = _call(world["app"], "GET", path, origin=None)
        assert status == 200, (path, text)
        pointer = body[field]
        assert pointer.startswith(ORIGIN), (path, pointer)
        rel = urlsplit(pointer).path.strip("/")
        resolved = [site / rel / "index.html", site / rel]
        assert any(candidate.is_file() for candidate in resolved), (
            f"{field} points at {rel!r}, which the deployed site does not serve"
        )


def test_a_signed_bearer_still_walks_the_endpoint_through_the_boundary(world) -> None:
    token = _bearer(world)
    status, headers, text, body = _call(
        world["app"],
        "POST",
        MCP_ENDPOINT,
        payload={"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
        token=token,
        origin=None,
    )
    assert status == 200, text
    assert headers["mcp-session-id"], headers
    assert body["result"]["serverInfo"]["name"] == "cubi-gateway"


# -- the gate stays everywhere else -------------------------------------


def test_a_non_mcp_post_still_requires_a_browser_origin(world) -> None:
    status, _, text, body = _call(
        world["app"],
        "POST",
        "/api/projects/p1/p6/tracking-layouts",
        payload={"name": "x"},
        origin=None,
    )
    assert status == 403, text
    assert body["code"] == "CSRF_ORIGIN_MISMATCH"


def test_a_deployment_with_the_authorization_surface_off_says_so(tmp_path: Path) -> None:
    made = _world(tmp_path, oauth_enabled=False)
    try:
        for method, target in (
            ("POST", MCP_ENDPOINT),
            ("GET", PROTECTED_RESOURCE_PATH),
            ("GET", PROTECTED_RESOURCE_PATH + MCP_ENDPOINT),
        ):
            status, _, text, body = _call(made["app"], method, target, payload={}, origin=None)
            assert status == 404, (target, text)
            assert body["code"] == "OAUTH_SURFACE_DISABLED", target
    finally:
        made["connection"].close()


def test_the_resource_document_carries_no_credential_and_is_never_cached(world) -> None:
    token = _bearer(world)
    _, _, text, _ = _call(world["app"], "GET", PROTECTED_RESOURCE_PATH, origin=None)
    assert token not in text
    status, headers, _, _ = _call(world["app"], "GET", PROTECTED_RESOURCE_PATH, origin=None)
    assert status == 200
    # The deployment appends its own no-store, so the header may arrive twice.
    assert set(headers["cache-control"]) == {"no-store"}


# -- the deployed mapping -------------------------------------------------


def _vercel_config() -> dict:
    return json.loads(
        (
            Path(__file__).resolve().parents[1] / "apps" / "web" / "vercel.json"
        ).read_text(encoding="utf-8")
    )


def _destination_for(source: str) -> str:
    for entry in _vercel_config()["rewrites"]:
        if entry["source"] == source:
            return entry["destination"]
    raise AssertionError(f"apps/web/vercel.json names no mapping for {source}")


def test_the_deployed_mapping_reaches_the_resource_document(world) -> None:
    """A connector on the Preview must not meet the platform 404.

    ``/.well-known/*`` is outside ``/api/:path*``, so the document needs its own
    rewrite. This leg follows the query the file really sends rather than a restated
    one, so deleting the mapping fails in CI.
    """

    destination = _destination_for(PROTECTED_RESOURCE_PATH)
    assert destination.startswith("/api?__path=")
    status, headers, text, body = _call(
        world["app"], "GET", "/api", query=destination.split("?", 1)[1], origin=None
    )
    assert status == 200, text
    assert body["resource"] == f"{ORIGIN}{MCP_ENDPOINT}"
    assert set(headers["cache-control"]) == {"no-store"}


def test_the_deployed_mapping_carries_the_endpoint_suffixed_form(world) -> None:
    destination = _destination_for(PROTECTED_RESOURCE_PATH + "/:path*")
    query = destination.split("?", 1)[1].replace(
        ":path*", quote(MCP_ENDPOINT.lstrip("/"), safe="")
    )
    status, _, text, body = _call(
        world["app"], "GET", "/api", query=query, origin=None
    )
    assert status == 200, text
    assert body["resource"] == f"{ORIGIN}{MCP_ENDPOINT}"


def test_the_endpoint_itself_travels_the_deployed_api_rewrite(world) -> None:
    """``/api/mcp`` rides ``/api/:path*``; the exemption must survive that shape."""

    destination = _destination_for("/api/:path*")
    query = destination.split("?", 1)[1].replace(":path*", "mcp")
    status, headers, text, body = _call(
        world["app"],
        "POST",
        "/api",
        query=query,
        payload={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        origin=None,
    )
    assert status == 401, text
    assert body["error"] == "invalid_token"
    assert f'resource_metadata="{ORIGIN}{PROTECTED_RESOURCE_PATH}"' in headers["www-authenticate"][0]
