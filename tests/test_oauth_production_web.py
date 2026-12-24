"""The §9 authorization server over the real hosted boundary.

``tests/test_oauth_routes.py`` proves the family's own transport rules. This file
proves the family survives the two layers that actually sit in front of it on the
deployed app:

* ``ProductionWebApp``, which rejects any state-changing ``/api`` call whose browser
  Origin does not match. A native connector sends no Origin and no Referer at all,
  so without a namespaced exception the connector's ``POST /api/oauth/token`` would
  die as ``CSRF_ORIGIN_MISMATCH``; with an unscoped exception the origin gate would
  simply be gone. Both halves are pinned here.
* The WSGI adapter, which only carries a query string to the router for whitelisted
  path shapes -- the authorization request *is* a query string, so an unlisted
  namespace silently loses client_id, PKCE challenge and state.

Everything below runs through ``ProductionWebApp.__call__`` with the real
``IdentityService`` and the real grant store. No layer of the flow is stubbed except
the lifecycle router, which is not part of §9.
"""

from __future__ import annotations

import io
import html
import json
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

import pytest

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.deployment.production_web import (
    OAUTH_API_PREFIX,
    OAUTH_METADATA_PATH,
    ProductionWebApp,
    StaticSite,
)
from construction_pm.http.oauth_routes import (
    AUTHORIZATION_ENDPOINT,
    INTROSPECTION_ENDPOINT,
    REGISTRATION_ENDPOINT,
    REVOCATION_ENDPOINT,
    TOKEN_ENDPOINT,
    build_oauth_routes,
)
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    CODE_PREFIX,
    OAUTH_SCOPES,
    SCOPE_DESCRIPTIONS_EN,
    SCOPE_IDENTITY,
    SCOPE_TOOLS_INVOKE,
    OAuthAuthorizationService,
)
from construction_pm.oauth_store import SQLiteOAuthStore

ORIGIN = "https://cubi.example.test"
SECRET = "oauth-web-test-secret-0123456789abcd"
PASSWORD = "correct horse battery staple"
EMAIL = "hasan@cubi.test"
CLIENT_ID = "cubi-client-qoder"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
# RFC 7636 Appendix B.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


class _Sessions:
    def __init__(self, session) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session


class _Projects:
    def list_for_user(self, tenant_id, user_id):
        return (ProjectSummary("p1", tenant_id, "Dam", 9),)

    def get_for_user(self, tenant_id, project_id, user_id):
        return ProjectSummary(project_id, tenant_id, "Dam", 9)


def _lifecycle_stub() -> ProjectLifecycleHttpRoutes:
    """A real router object answering real lifecycle paths, for the fall-through check."""

    service = ProjectLifecycleService(_Sessions(None), _Projects(), default_project_policy())
    return ProjectLifecycleHttpRoutes(ProjectLifecycleAPI(service))


@pytest.fixture()
def world(tmp_path: Path):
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
    family = build_oauth_routes(service=service, identity=identity)
    api_app = ProjectLifecycleWsgiApp(
        _lifecycle_stub(), extra_routes=(family,)
    )
    app = ProductionWebApp(
        api_app=api_app,
        identity=identity,
        site=StaticSite(tmp_path),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready", "components": []},
        oauth_enabled=True,
    )
    return {
        "app": app,
        "identity": identity,
        "store": identity_store,
        "grants": grants,
        "service": service,
        "connection": connection,
    }


def _call(
    app,
    method: str,
    path: str,
    *,
    query: str = "",
    cookie: str = "",
    form: dict[str, str] | None = None,
    payload: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    origin: str | None = ORIGIN,
):
    body = b""
    content_type = ""
    if form is not None:
        body = urlencode(form).encode("utf-8")
        content_type = "application/x-www-form-urlencoded"
    elif payload is not None:
        body = json.dumps(payload).encode("utf-8")
        content_type = "application/json"
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
        "wsgi.url_scheme": "https",
        "HTTP_COOKIE": cookie,
    }
    if content_type:
        environ["CONTENT_TYPE"] = content_type
    if origin is not None:
        environ["HTTP_ORIGIN"] = origin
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


def _sign_in(world) -> str:
    """Log in through the hosted endpoint and keep only the session cookie.

    The browser Origin is sent because that is what the login endpoint requires of
    any caller: §9 has the user sign in on the CUBI page, not through the connector.
    """

    status, headers, _, body = _call(
        world["app"], "POST", "/api/session", payload={"email": EMAIL, "password": PASSWORD}
    )

    assert status == 200, (status, body)
    return next(
        value.split(";", 1)[0]
        for value in headers["set-cookie"]
        if value.startswith("cp_session=")
    )


def _authorize_query(**overrides) -> str:
    params = {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "scope": " ".join(OAUTH_SCOPES),
        "state": "xyz-123",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
    }
    params.update(overrides)
    return urlencode(params)


def _hidden_fields(page: str) -> dict[str, str]:
    """The hidden inputs of the consent form, exactly as CUBI rendered them."""

    fields = {}
    for chunk in page.split("<input")[1:]:
        if 'type="hidden"' not in chunk:
            continue
        name = chunk.split('name="', 1)[1].split('"', 1)[0]
        value = chunk.split('value="', 1)[1].split('"', 1)[0]
        fields[name] = html.unescape(value)
    return fields


def _consent(world, cookie: str) -> tuple[str, dict[str, str]]:
    status, _, page, _ = _call(
        world["app"], "GET", AUTHORIZATION_ENDPOINT, query=_authorize_query(), cookie=cookie
    )
    assert status == 200, page
    return page, _hidden_fields(page)


def _approved_code(world, cookie: str) -> tuple[str, dict[str, str]]:
    _, fields = _consent(world, cookie)
    status, headers, page, _ = _call(
        world["app"],
        "POST",
        AUTHORIZATION_ENDPOINT,
        form={**fields, "consent": "allow"},
        cookie=cookie,
        # A same-origin HTML form post carries no CSRF header; the form field is what
        # the family verifies.
        origin=None,
        headers=None,
    )
    assert status == 302, page
    location = headers["location"][0]
    code = parse_qs(urlsplit(location).query)["code"][0]
    return code, {"state": parse_qs(urlsplit(location).query).get("state", [""])[0]}


def _exchange(world, code: str) -> dict:
    status, headers, text, body = _call(
        world["app"],
        "POST",
        TOKEN_ENDPOINT,
        form={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "code_verifier": VERIFIER,
        },
        # The native connector: no Origin, no Referer, no cookies.
        origin=None,
    )
    assert status == 200, text
    return body


# -- discovery ------------------------------------------------------------


def test_metadata_is_served_at_the_issuer_root(world) -> None:
    status, headers, text, body = _call(
        world["app"], "GET", OAUTH_METADATA_PATH, origin=None
    )

    assert status == 200, text
    assert body["issuer"] == ORIGIN
    assert body["authorization_endpoint"] == ORIGIN + AUTHORIZATION_ENDPOINT
    assert body["token_endpoint"] == ORIGIN + TOKEN_ENDPOINT
    assert body["revocation_endpoint"] == ORIGIN + REVOCATION_ENDPOINT
    assert body["introspection_endpoint"] == ORIGIN + INTROSPECTION_ENDPOINT
    # The served document follows the mounted policy. This deployment registers no
    # connector dynamically, so it must not advertise the route it refuses with 403.
    assert "registration_endpoint" not in body, body
    # Omitting the member is not the same as removing the route: a caller that ignores
    # discovery still reaches a deliberate refusal that says what to do about it, rather
    # than a 404 that reads as a broken deployment.
    refused, _, _, refused_body = _call(
        world["app"],
        "POST",
        REGISTRATION_ENDPOINT,
        form={"client_name": "Anyone", "redirect_uris": "http://127.0.0.1:9/cb"},
        origin=None,
    )
    assert refused == 403, refused_body
    assert refused_body["error"] == "invalid_client"
    # Only the method PKCE was written with.
    assert body["code_challenge_methods_supported"] == ["S256"]
    # Both the family and the WSGI adapter insist on no-store; the value arriving
    # twice is a transport detail, the guarantee is that nothing else does.
    assert set(headers["cache-control"]) == {"no-store"}
    # The hosted layer adds its own transport headers on top of the family's.
    assert headers["strict-transport-security"][0].startswith("max-age=")
    assert headers["x-content-type-options"] == ["nosniff"]


def _deployed_rewrite_query() -> str:
    """The query string ``apps/web/vercel.json`` really sends to the function."""
    config = json.loads(
        (
            Path(__file__).resolve().parents[1] / "apps" / "web" / "vercel.json"
        ).read_text(encoding="utf-8")
    )
    for entry in config["rewrites"]:
        if entry["source"] == OAUTH_METADATA_PATH:
            return entry["destination"].split("?", 1)[1]
    raise AssertionError("apps/web/vercel.json names no issuer-root document")


def test_metadata_arrives_through_the_hosted_rewrite_form(world) -> None:
    # vercel.json maps the well-known path onto the API function as
    # ``/api?__path=.well-known/oauth-authorization-server``. The decode in
    # ProductionWebApp has to restore the issuer-root path rather than nest it.
    status, _, text, body = _call(
        world["app"],
        "GET",
        "/api",
        query="__path=" + quote(OAUTH_METADATA_PATH.lstrip("/"), safe=""),
        origin=None,
    )

    assert status == 200, text
    assert body["issuer"] == ORIGIN


def test_the_deployed_mapping_reaches_the_issuer_root(world) -> None:
    # The rewrite above restates what vercel.json is expected to do. This one reads
    # the file and follows the mapping with the query it actually carries, so
    # deleting the rewrite fails in CI instead of answering a connector with the
    # platform 404.
    status, headers, text, body = _call(
        world["app"], "GET", "/api", query=_deployed_rewrite_query(), origin=None
    )

    assert status == 200, text
    assert body["issuer"] == ORIGIN
    assert body["authorization_endpoint"] == ORIGIN + AUTHORIZATION_ENDPOINT
    assert set(headers["cache-control"]) == {"no-store"}


# -- the login bounce -----------------------------------------------------


def test_an_authorization_request_without_a_session_bounces_to_the_login_page(
    world,
) -> None:
    status, headers, _, _ = _call(
        world["app"], "GET", AUTHORIZATION_ENDPOINT, query=_authorize_query(), origin=None
    )

    assert status == 302
    location = headers["location"][0]
    assert location.startswith("/login?next=%2Fapi%2Foauth%2Fauthorize")
    # The whole request travels with the bounce, so the connector's callback, PKCE
    # challenge and state survive the sign-in round trip intact.
    forwarded = urlsplit(unquote(location.split("next=", 1)[1]))
    assert forwarded.path == AUTHORIZATION_ENDPOINT
    carried = parse_qs(forwarded.query)
    assert carried["client_id"] == [CLIENT_ID]
    assert carried["redirect_uri"] == [REDIRECT_URI]
    assert carried["code_challenge"] == [CHALLENGE]
    assert carried["code_challenge_method"] == ["S256"]
    assert carried["state"] == ["xyz-123"]


def test_a_signed_out_owner_cannot_authorize(world) -> None:
    cookie = _sign_in(world)
    _consent(world, cookie)

    # Signing out is a browser call: the hosted logout needs the CSRF twin of the
    # session it ends.
    status, _, text, _ = _call(
        world["app"],
        "DELETE",
        "/api/session",
        cookie=cookie,
        headers={"x-csrf-token": world["identity"].csrf_for(cookie.split("=", 1)[1])},
    )

    assert status == 204, text
    status, headers, _, _ = _call(
        world["app"], "GET", AUTHORIZATION_ENDPOINT, query=_authorize_query(), origin=None
    )
    assert status == 302
    assert headers["location"][0].startswith("/login?next=")


# -- the confirmation screen ---------------------------------------------


def test_the_consent_screen_names_the_client_and_every_scope(world) -> None:
    cookie = _sign_in(world)
    page, fields = _consent(world, cookie)

    assert "Qoder Desktop" in page
    assert "is asking CUBI for permission to" in page
    for scope in OAUTH_SCOPES:
        assert SCOPE_DESCRIPTIONS_EN[scope] in page, scope
    assert "csrf_token" in page
    # The session credential itself never reaches the page; only its CSRF twin does.
    assert cookie.split("=", 1)[1] not in page
    assert fields["code_challenge"] == CHALLENGE
    assert fields["response_type"] == "code"


def test_the_consent_post_needs_no_csrf_header_because_the_form_carries_the_token(
    world,
) -> None:
    cookie = _sign_in(world)
    _, fields = _consent(world, cookie)

    status, headers, text, _ = _call(
        world["app"],
        "POST",
        AUTHORIZATION_ENDPOINT,
        form={**fields, "consent": "allow"},
        cookie=cookie,
        origin=None,
    )

    assert status == 302, text
    query = parse_qs(urlsplit(headers["location"][0]).query)
    assert query["state"] == ["xyz-123"]
    assert query["code"][0].startswith(CODE_PREFIX)


def test_a_consent_post_with_a_forged_csrf_token_is_refused(world) -> None:
    cookie = _sign_in(world)
    _, fields = _consent(world, cookie)

    status, _, text, body = _call(
        world["app"],
        "POST",
        AUTHORIZATION_ENDPOINT,
        form={**fields, "consent": "allow", "csrf_token": "forged"},
        cookie=cookie,
        origin=None,
    )

    assert status == 403, text
    assert body["error"] == "invalid_request"
    assert "CSRF" in body["error_description"]


def test_declining_leaves_the_connector_with_nothing(world) -> None:
    cookie = _sign_in(world)
    _, fields = _consent(world, cookie)

    status, headers, text, _ = _call(
        world["app"],
        "POST",
        AUTHORIZATION_ENDPOINT,
        form={**fields, "consent": "deny"},
        cookie=cookie,
        origin=None,
    )

    # Refusal is answered on the CUBI page, never redirected to the connector.
    assert status == 403, text
    assert "location" not in headers
    assert "access_denied" in text


# -- the connector's own calls -------------------------------------------


def test_a_native_token_exchange_needs_no_origin_or_referer(world) -> None:
    cookie = _sign_in(world)
    code, _ = _approved_code(world, cookie)

    tokens = _exchange(world, code)

    assert tokens["access_token"].startswith(ACCESS_TOKEN_PREFIX)
    assert tokens["token_type"].lower() == "bearer"
    assert set(tokens["scope"].split()) == set(OAUTH_SCOPES)
    assert tokens["refresh_token"]


def test_an_introspection_and_revocation_post_reach_the_family_too(world) -> None:
    cookie = _sign_in(world)
    code, _ = _approved_code(world, cookie)
    tokens = _exchange(world, code)

    status, _, text, body = _call(
        world["app"],
        "POST",
        INTROSPECTION_ENDPOINT,
        form={"token": tokens["access_token"], "client_id": CLIENT_ID},
        origin=None,
    )
    # RFC 7662 makes introspection a confidential-client call, and this connector is
    # public. The point of the assertion is which refusal arrives: the family's named
    # OAuth error, not the transport's CSRF_ORIGIN_MISMATCH.
    assert status == 400, text
    assert body["error"] == "unauthorized_client"

    # A foreign page can post this form with the owner's cookie attached and no
    # proof of intent: the namespace skips the browser Origin gate, so the family's
    # own CSRF requirement is what stops it.
    status, _, text, body = _call(
        world["app"],
        "POST",
        REVOCATION_ENDPOINT,
        form={"token": tokens["refresh_token"]},
        cookie=cookie,
        origin=None,
    )
    assert status == 403, text
    assert body["error"] == "invalid_request"

    status, _, text, body = _call(
        world["app"],
        "POST",
        REVOCATION_ENDPOINT,
        form={"token": tokens["refresh_token"]},
        cookie=cookie,
        headers={"x-csrf-token": world["identity"].csrf_for(cookie.split("=", 1)[1])},
        origin=None,
    )
    assert status == 200, text
    assert body == {"revoked": True}


def test_the_authorization_query_string_survives_the_wsgi_adapter(world) -> None:
    # The adapter only carries a query string for whitelisted shapes. A dropped query
    # here would look like a malformed request, not a missing feature.
    cookie = _sign_in(world)
    status, _, page, _ = _call(
        world["app"],
        "GET",
        AUTHORIZATION_ENDPOINT,
        query=_authorize_query(scope="cubi.identity"),
        cookie=cookie,
        origin=None,
    )

    assert status == 200, page
    # Only the identity scope was asked for, so only its sentence may be offered.
    assert SCOPE_DESCRIPTIONS_EN[SCOPE_IDENTITY] in page
    assert SCOPE_DESCRIPTIONS_EN[SCOPE_TOOLS_INVOKE] not in page


# -- the gate stays everywhere else --------------------------------------


def test_a_non_oauth_post_still_requires_a_browser_origin(world) -> None:
    cookie = _sign_in(world)

    status, _, text, body = _call(
        world["app"],
        "POST",
        "/api/projects/p1/p6/tracking-layouts",
        payload={"name": "x"},
        cookie=cookie,
        origin=None,
    )

    assert status == 403, text
    assert body["code"] == "CSRF_ORIGIN_MISMATCH"


def test_a_deployment_that_wires_no_authorization_server_says_so(tmp_path: Path) -> None:
    connection = sqlite3.connect(":memory:")
    identity_store = SQLiteIdentityStore(connection)
    identity_store.initialize()
    identity = IdentityService(identity_store, csrf_secret=SECRET)
    app = ProductionWebApp(
        api_app=ProjectLifecycleWsgiApp(_lifecycle_stub()),
        identity=identity,
        site=StaticSite(tmp_path),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready", "components": []},
    )

    for target in (OAUTH_METADATA_PATH, TOKEN_ENDPOINT):
        status, _, text, body = _call(app, "GET", target, origin=None)
        assert status == 404, (target, text)
        assert body["code"] == "OAUTH_SURFACE_DISABLED", target
    status, _, text, body = _call(app, "POST", TOKEN_ENDPOINT, form={}, origin=None)
    assert status == 404, text
    assert body["code"] == "OAUTH_SURFACE_DISABLED"


# -- nothing secret leaves the server ------------------------------------


def test_no_credential_appears_in_any_hosted_response(world) -> None:
    cookie = _sign_in(world)
    session_value = cookie.split("=", 1)[1]
    observed: list[tuple[int, dict, str]] = []

    observed.append(
        _call(world["app"], "GET", OAUTH_METADATA_PATH, origin=None)[:3]
    )
    observed.append(
        _call(
            world["app"], "GET", AUTHORIZATION_ENDPOINT, query=_authorize_query(), origin=None
        )[:3]
    )
    page, fields = _consent(world, cookie)
    status, headers, text, _ = _call(
        world["app"],
        "POST",
        AUTHORIZATION_ENDPOINT,
        form={**fields, "consent": "allow"},
        cookie=cookie,
        origin=None,
    )
    observed.append((status, headers, text))
    code = parse_qs(urlsplit(headers["location"][0]).query)["code"][0]
    status, headers, text, body = _call(
        world["app"],
        "POST",
        TOKEN_ENDPOINT,
        form={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "code_verifier": VERIFIER,
        },
        origin=None,
    )
    observed.append((status, headers, text))

    never_emitted = {session_value, PASSWORD, VERIFIER}
    for status, headers, text in observed:
        flat = text + " ".join(
            f"{key}:{value}" for key, values in headers.items() for value in values
        )
        for secret in never_emitted:
            assert secret not in flat, (status, secret[:6])
    # The code is the one credential a redirect may carry (RFC 6749 §4.1.2), and it
    # appears exactly there: once, in the authorization response.
    assert sum(
        code in text + " ".join(v for values in headers.values() for v in values)
        for status, headers, text in observed
    ) == 1
    # The bearer belongs to the connector that asked for it, so it is present exactly
    # once: in the token response body.
    assert sum(body["access_token"] in text for _, _, text in observed) == 1
