"""The §9 authorization server at the HTTP boundary.

Two layers are proven here. The family is mounted through
:class:`ProjectLifecycleWsgiApp`, so the query string reaches it the way the real
server delivers it, a foreign path still falls through to the unchanged lifecycle
router, and the consent form round-trips through a real session cookie and CSRF
token - the only way an account owner can approve a connection.

The security half matters more than the happy path: no bearer, refresh token,
authorization code, password or session token may leave this server in a body or
a header, a state-changing browser call without a CSRF token is refused, and
dynamic registration stays closed until a deployment opens it.
"""
from __future__ import annotations

import json
import sqlite3
from base64 import b64encode
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from construction_pm.http.oauth_routes import OAuthHttpRoutes, build_oauth_routes
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.identity_session import (
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    ADMIN_REGISTRATION_ENDPOINT,
    AUTHORIZATION_ENDPOINT,
    CONNECTIONS_ENDPOINT,
    GRANTS_ENDPOINT,
    INTROSPECTION_ENDPOINT,
    ISSUER_PATH,
    OAUTH_SCOPES,
    OPERATOR_REDIRECT_ALLOWLIST,
    REGISTRATION_ENDPOINT,
    REVOCATION_ENDPOINT,
    TOKEN_ENDPOINT,
    OAuthAuthorizationService,
    hash_credential,
)
from construction_pm.oauth_store import SQLiteOAuthStore


PASSWORD = "correct-horse-battery"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
CLIENT_ID = "qoder-desktop-client"
ORIGIN = "https://cubi.test"
# The id an operator would pin on the deployment's connector row. It is deliberately not
# the shape the server mints (``cubi-client-<hex>``), so a test that confuses the two
# cannot pass by accident.
PINNED_ID = "cubi-qoder-desktop"

# RFC 7636 appendix B: the canonical verifier/challenge pair, so a passing exchange
# proves the transport forwards PKCE rather than the service accepting anything.
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


class _LifecycleStub:
    """Stands in for the router so a fall-through is visible, not assumed."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []

    def handle(self, method, path, *, cookies=None, body=b"", headers=None):
        self.seen.append((method, path))
        return 404, {"Content-Type": "application/json"}, b'{"code":"LIFECYCLE_FALLBACK"}'


def _build_world(*, allow_dynamic_registration: bool = False):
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
    # The operator registration route is gated on platform ownership, so the world
    # carries an owner as well as an ordinary account owner. The role token is the real
    # one from ``application.authorization``, not a stand-in.
    identity_store.upsert_user(
        IdentityUser(
            user_id="u-owner",
            tenant_id="t-1",
            email="owner@cubi.test",
            display_name="Owner",
            roles=frozenset({"global_admin"}),
            password_hash=hash_password(PASSWORD),
            username="owner",
            account_type="global_admin",
        )
    )
    clock = {"now": datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)}
    identity = IdentityService(
        identity_store, csrf_secret="c" * 40, now=lambda: clock["now"]
    )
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
    routes = _LifecycleStub()
    family = build_oauth_routes(
        service=service,
        identity=identity,
        allow_dynamic_registration=allow_dynamic_registration,
        login_path="/login",
    )
    app = ProjectLifecycleWsgiApp(routes, extra_routes=(family,))
    return {
        "conn": conn,
        "identity": identity,
        "store": grants,
        "service": service,
        "family": family,
        "routes": routes,
        "app": app,
        "clock": clock,
    }


@pytest.fixture(name="world")
def _world():
    world = _build_world()
    yield world
    world["conn"].close()


@pytest.fixture(name="open_world")
def _open_world():
    world = _build_world(allow_dynamic_registration=True)
    yield world
    world["conn"].close()


def _request(
    app,
    method: str,
    target: str,
    *,
    cookies: str = "",
    form: dict[str, str] | None = None,
    payload: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    query: str = "",
):
    """One WSGI call, returning the status, the response headers and the body."""

    body = b""
    content_type = ""
    if form is not None:
        body = urlencode(form).encode("utf-8")
        content_type = "application/x-www-form-urlencoded"
    elif payload is not None:
        body = json.dumps(payload).encode("utf-8")
        content_type = "application/json"
    split = urlsplit(target)
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": split.path or target,
        "QUERY_STRING": query or split.query,
        "CONTENT_TYPE": content_type,
        "CONTENT_LENGTH": str(len(body)),
        "HTTP_COOKIE": cookies,
        "wsgi.input": BytesIO(body),
    }
    for name, value in (headers or {}).items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = dict(response_headers)

    chunks = b"".join(app(environ, start_response))
    status = int(str(captured["status"]).split(" ", 1)[0])
    response_headers = captured["headers"]
    assert isinstance(response_headers, dict)
    content = str(response_headers.get("Content-Type", ""))
    parsed: object
    if "application/json" in content and chunks:
        parsed = json.loads(chunks)
    else:
        parsed = chunks.decode("utf-8", "replace")
    return status, response_headers, parsed


def _session(world, username: str = "hasan") -> tuple[str, str]:
    """Sign in for real and return the session token with its CSRF token."""

    issued = world["identity"].login(username, PASSWORD)
    return issued.token, world["identity"].csrf_for(issued.token)


def _cookie(name: str, value: str) -> str:
    return f"{name}={value}"


def _authorize_query(**overrides) -> str:
    fields = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(OAUTH_SCOPES),
        "state": "st-1",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
    }
    fields.update(overrides)
    return urlencode(fields)


def _consent_form(**overrides) -> dict[str, str]:
    fields = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(OAUTH_SCOPES),
        "state": "st-1",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
    }
    fields.update(overrides)
    return fields


def _grant_code(world, *, session: str) -> str:
    """Walk §9 steps 2-6 over HTTP and hand back the authorization code."""

    status, _headers, _page = _request(
        world["app"],
        "GET",
        AUTHORIZATION_ENDPOINT,
        cookies=_cookie(SESSION_COOKIE_NAME, session),
        query=_authorize_query(),
    )
    assert status == 200, _page
    status, headers, page = _request(
        world["app"],
        "POST",
        AUTHORIZATION_ENDPOINT,
        cookies=_cookie(SESSION_COOKIE_NAME, session),
        form=_consent_form(
            consent="allow", csrf_token=world["identity"].csrf_for(session)
        ),
    )
    assert status == 302, page
    location = str(headers["Location"])
    assert "error=" not in location
    return parse_qs(urlsplit(location).query)["code"][0]


def _tokens(world, *, code: str) -> dict[str, str]:
    status, _headers, body = _request(
        world["app"],
        "POST",
        TOKEN_ENDPOINT,
        form={
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "code_verifier": VERIFIER,
        },
    )
    assert status == 200, body
    assert isinstance(body, dict)
    return body


def _connected(world, session: str) -> str:
    """Sign in, consent and exchange; return the whole token body."""

    return _tokens(world, code=_grant_code(world, session=session))


def _next_of(location: str) -> str:
    values = parse_qs(urlsplit(location).query)
    return values.get("next", [""])[0]


def _basic(user: str, secret: str) -> str:
    return "Basic " + b64encode(f"{user}:{secret}".encode("utf-8")).decode("ascii")


class TestDiscoveryDocument:
    def test_the_metadata_is_public_json_and_uncachable(self, world):
        status, headers, body = _request(world["app"], "GET", ISSUER_PATH)
        assert status == 200, body
        assert headers["Content-Type"].startswith("application/json")
        assert headers["Cache-Control"] == "no-store"
        assert body["issuer"] == ORIGIN
        assert body["authorization_endpoint"] == ORIGIN + AUTHORIZATION_ENDPOINT
        assert body["token_endpoint"] == ORIGIN + TOKEN_ENDPOINT
        assert body["code_challenge_methods_supported"] == ["S256"]
        assert body["scopes_supported"] == list(OAUTH_SCOPES)

    def test_the_metadata_endpoint_only_answers_get(self, world):
        status, headers, body = _request(world["app"], "POST", ISSUER_PATH)
        assert status == 405
        assert headers["Allow"] == "GET"
        assert body["error_description"] == "Use GET"

    def test_a_closed_registration_endpoint_is_absent_from_the_document(self, world):
        """The document must not name a route this deployment refuses.

        Before this, discovery advertised ``/api/oauth/register`` while the same family
        answered every POST to it with 403, so a connector that trusted RFC 8414 paid a
        registration round trip that was always going to fail — which is exactly the
        dead end Qoder hit on the hosted preview.
        """

        status, _, body = _request(world["app"], "GET", ISSUER_PATH)
        assert status == 200, body
        assert "registration_endpoint" not in body, body
        # The refusal is still there for anyone who ignores discovery and POSTs anyway.
        refused, _, _ = _request(
            world["app"],
            "POST",
            REGISTRATION_ENDPOINT,
            form={"client_name": "Anyone", "redirect_uris": "http://127.0.0.1:1/cb"},
        )
        assert refused == 403, refused

    def test_an_open_registration_endpoint_is_advertised_by_the_document(self, open_world):
        status, _, body = _request(open_world["app"], "GET", ISSUER_PATH)
        assert status == 200, body
        assert body["registration_endpoint"] == ORIGIN + REGISTRATION_ENDPOINT
        # One field answers both questions, so the advertised route really does work.
        issued, _, client = _request(
            open_world["app"],
            "POST",
            REGISTRATION_ENDPOINT,
            form={"client_name": "Qoder CLI", "redirect_uris": "http://127.0.0.1:41000/cb"},
        )
        assert issued == 201, client


class TestConsentScreen:
    def test_an_unsigned_authorize_request_lands_on_the_cubi_login_page(self, world):
        status, headers, _ = _request(
            world["app"], "GET", AUTHORIZATION_ENDPOINT, query=_authorize_query()
        )
        assert status == 302, status
        assert headers["Location"].startswith("/login?next=")
        target = _next_of(headers["Location"])
        assert target.startswith(AUTHORIZATION_ENDPOINT + "?")
        assert "client_id=" + CLIENT_ID in target
        assert "code_challenge=" in target

    def test_the_login_handoff_never_offers_a_foreign_next(self, world):
        # Whatever the request carries, the only path this server hands the login
        # page is its own authorization endpoint.
        status, headers, _ = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            query=_authorize_query(next="https://evil.example/after-login"),
        )
        assert status == 302
        target = _next_of(headers["Location"])
        assert target.startswith(AUTHORIZATION_ENDPOINT + "?")
        assert "evil.example" not in target

    def test_an_unknown_client_is_refused_rather_than_sent_to_login(self, world):
        # §9: the connector identity is checked before the browser is bounced, so
        # this server never hands an unregistered client a login page to complete.
        status, _headers, page = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            query=_authorize_query(client_id="never-registered-client"),
        )
        assert status == 400
        assert "invalid_client" in str(page)

    def test_a_signed_in_owner_sees_who_is_asking_and_for_what(self, world):
        session, _csrf = _session(world)
        status, headers, page = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            query=_authorize_query(),
        )
        assert status == 200, page
        assert headers["Content-Type"].startswith("text/html")
        assert headers["Cache-Control"] == "no-store"
        assert headers["X-Frame-Options"] == "DENY"
        assert "Qoder Desktop" in page
        assert "Run CUBI capabilities through the Gateway" in page
        assert 'name="csrf_token"' in page
        assert session not in page

    def test_only_the_requested_scopes_are_offered(self, world):
        session, _csrf = _session(world)
        status, _, page = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            query=_authorize_query(scope="cubi.identity"),
        )
        assert status == 200
        assert "See which CUBI account this connection is" in page
        assert "Run CUBI capabilities through the Gateway" not in page

    def test_a_client_name_cannot_inject_markup_into_the_page(self, world):
        world["service"].register_client(
            client_name="<script>alert(1)</script>",
            redirect_uris=[REDIRECT_URI],
            client_id="injecting-client",
        )
        session, _csrf = _session(world)
        status, _, page = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            query=_authorize_query(client_id="injecting-client", scope="cubi.identity"),
        )
        assert status == 200
        assert "<script>alert(1)</script>" not in page
        assert "&lt;script&gt;" in page

    def test_the_owner_approval_mints_a_code_for_the_registered_endpoint(self, world):
        session, _csrf = _session(world)
        code = _grant_code(world, session=session)
        assert code.startswith("cac_")

    def test_a_consent_post_without_a_csrf_token_is_refused(self, world):
        session, _csrf = _session(world)
        status, _, body = _request(
            world["app"],
            "POST",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            form=_consent_form(consent="allow"),
        )
        assert status == 403, body
        assert body["error_description"] == "A valid CUBI CSRF token is required"

    def test_a_forged_csrf_token_is_refused(self, world):
        session, _csrf = _session(world)
        status, _, body = _request(
            world["app"],
            "POST",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            form=_consent_form(consent="allow", csrf_token="guessed-value"),
        )
        assert status == 403
        assert body["error"] == "invalid_request"
        assert world["conn"].execute("SELECT COUNT(*) FROM oauth_authorization_code").fetchone()[0] == 0

    def test_the_csrf_token_also_travels_as_a_header(self, world):
        session, csrf = _session(world)
        status, headers, _ = _request(
            world["app"],
            "POST",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={"X-CSRF-Token": csrf},
            form=_consent_form(consent="allow"),
        )
        assert status == 302, status
        assert parse_qs(urlsplit(str(headers["Location"])).query)["code"][0].startswith("cac_")

    def test_declining_issues_nothing(self, world):
        session, _csrf = _session(world)
        status, _, page = _request(
            world["app"],
            "POST",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            form=_consent_form(
                scope="cubi.identity",
                consent="deny",
                csrf_token=world["identity"].csrf_for(session),
            ),
        )
        assert status == 403, status
        assert "access_denied" in str(page)
        assert world["conn"].execute("SELECT COUNT(*) FROM oauth_authorization_code").fetchone()[0] == 0

    def test_a_refusal_is_never_redirected_to_the_connector(self, world):
        session, _csrf = _session(world)
        status, headers, page = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            query=_authorize_query(redirect_uri="https://evil.example/steal"),
        )
        assert status in {400, 401}, status
        assert "Location" not in headers
        assert "evil.example" not in str(page)

    def test_an_unsupported_response_type_is_named_on_the_page(self, world):
        session, _csrf = _session(world)
        status, _, page = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            query=_authorize_query(response_type="token"),
        )
        assert status == 400
        assert "unsupported_response_type" in str(page)

    def test_an_authorize_get_from_a_browser_is_the_only_way_to_consent(self, world):
        session, _csrf = _session(world)
        status, _, body = _request(
            world["app"],
            "PUT",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            query=_authorize_query(),
        )
        assert status == 405
        assert body["error_description"] == "Use GET, POST"


class TestTokenEndpoint:
    def test_the_code_exchanges_for_a_bearer_over_http(self, world):
        session, _csrf = _session(world)
        tokens = _tokens(world, code=_grant_code(world, session=session))
        assert tokens["token_type"] == "Bearer"
        assert tokens["expires_in"] == 900
        identity = world["service"].resolve_access_token(tokens["access_token"])
        assert identity is not None
        assert identity.user_id == "u-1"
        assert identity.roles == frozenset({"planner"})

    def test_the_token_endpoint_never_answers_get(self, world):
        status, headers, body = _request(world["app"], "GET", TOKEN_ENDPOINT)
        assert status == 405
        assert headers["Allow"] == "POST"
        assert body["error_description"] == "Use POST"

    def test_a_missing_client_id_is_refused_as_an_unknown_client(self, world):
        status, _, body = _request(
            world["app"],
            "POST",
            TOKEN_ENDPOINT,
            payload={"grant_type": "authorization_code"},
        )
        assert status == 400
        assert body["error"] == "invalid_client"

    def test_json_input_works_for_a_client_that_prefers_it(self, world):
        session, _csrf = _session(world)
        code = _grant_code(world, session=session)
        status, _, body = _request(
            world["app"],
            "POST",
            TOKEN_ENDPOINT,
            payload={
                "grant_type": "authorization_code",
                "client_id": CLIENT_ID,
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "code_verifier": VERIFIER,
            },
        )
        assert status == 200, body
        assert body["access_token"].startswith(ACCESS_TOKEN_PREFIX)

    def test_an_unsupported_grant_type_is_named(self, world):
        status, _, body = _request(
            world["app"],
            "POST",
            TOKEN_ENDPOINT,
            form={
                "grant_type": "password",
                "client_id": CLIENT_ID,
                "username": "hasan",
                "password": PASSWORD,
            },
        )
        assert status == 400
        assert body["error"] == "unsupported_grant_type"

    def test_a_malformed_json_body_is_refused_without_a_traceback(self, world):
        environ = {
            "REQUEST_METHOD": "POST",
            "PATH_INFO": TOKEN_ENDPOINT,
            "QUERY_STRING": "",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": "5",
            "HTTP_COOKIE": "",
            "wsgi.input": BytesIO(b"{oops"),
        }
        captured: dict[str, object] = {}
        chunks = b"".join(
            world["app"](environ, lambda s, h: captured.update(status=s))
        )
        assert str(captured["status"]).startswith("400 ")
        assert json.loads(chunks)["error"] == "invalid_request"
        assert b"Traceback" not in chunks

    def test_a_query_parameter_cannot_overwrite_the_body(self, world):
        # The query string only fills gaps: an attacker cannot append a field to a
        # connector's request and change what it asks for.
        session, _csrf = _session(world)
        code = _grant_code(world, session=session)
        status, _, body = _request(
            world["app"],
            "POST",
            TOKEN_ENDPOINT + "?grant_type=password",
            form={
                "grant_type": "authorization_code",
                "client_id": CLIENT_ID,
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "code_verifier": VERIFIER,
            },
        )
        assert status == 200, body

    def test_a_bearer_response_is_never_cachable(self, world):
        session, _csrf = _session(world)
        status, headers, _body = _request(
            world["app"],
            "POST",
            TOKEN_ENDPOINT,
            form={
                "grant_type": "authorization_code",
                "client_id": CLIENT_ID,
                "code": _grant_code(world, session=session),
                "redirect_uri": REDIRECT_URI,
                "code_verifier": VERIFIER,
            },
        )
        assert status == 200
        assert headers["Cache-Control"] == "no-store"
        assert headers["Pragma"] == "no-cache"


class TestRevocationAndOwnerSurface:
    def test_a_native_client_revokes_with_its_body_credential(self, world):
        session, _csrf = _session(world)
        tokens = _connected(world, session)
        status, _, body = _request(
            world["app"],
            "POST",
            REVOCATION_ENDPOINT,
            form={"client_id": CLIENT_ID, "token": tokens["access_token"]},
        )
        assert status == 200 and body == {"revoked": True}
        assert world["service"].resolve_access_token(tokens["access_token"]) is None

    def test_an_owner_revocation_without_the_browser_proof_is_refused(self, world):
        # The hosted transport gate cannot cover this namespace (a native connector
        # posts the code exchange with no Origin at all), so a session-cookie-only
        # revocation has to carry the CSRF twin or any foreign page could cut the
        # owner's connection with a form post.
        session, _csrf = _session(world)
        tokens = _connected(world, session)
        status, _, body = _request(
            world["app"],
            "POST",
            REVOCATION_ENDPOINT,
            form={"token": tokens["access_token"]},
            cookies=_cookie("cp_session", session),
        )

        assert status == 403, body
        assert body["error_description"] == "A valid CUBI CSRF token is required"
        # Refused means untouched: the bearer still resolves.
        assert world["service"].resolve_access_token(tokens["access_token"]) is not None

    def test_an_owner_revocation_with_the_csrf_token_still_works(self, world):
        session, csrf = _session(world)
        tokens = _connected(world, session)
        status, _, body = _request(
            world["app"],
            "POST",
            REVOCATION_ENDPOINT,
            form={"token": tokens["access_token"], "csrf_token": csrf},
            cookies=_cookie("cp_session", session),
        )

        assert status == 200, body
        assert world["service"].resolve_access_token(tokens["access_token"]) is None

    def test_a_forged_owner_revocation_cannot_be_carried_by_the_query_string(self, world):
        # A cross-site form can only post body fields it knows; proving the query
        # string cannot substitute for the body token keeps the crafted-link shape out.
        session, _csrf = _session(world)
        tokens = _connected(world, session)
        status, _, body = _request(
            world["app"],
            "POST",
            REVOCATION_ENDPOINT + f"?token={tokens['access_token']}&csrf_token=forged",
            form={},
            cookies=_cookie("cp_session", session),
        )

        assert status == 403, body
        assert world["service"].resolve_access_token(tokens["access_token"]) is not None

    def test_basic_client_authentication_reaches_introspection(self, world):
        confidential, secret = world["service"].register_client(
            client_name="Trusted Connector",
            redirect_uris=[REDIRECT_URI],
            scopes=OAUTH_SCOPES,
            public=False,
            client_id="trusted-connector-http",
        )
        session, _csrf = _session(world)
        tokens = _connected(world, session)
        status, _, body = _request(
            world["app"],
            "POST",
            INTROSPECTION_ENDPOINT,
            headers={"Authorization": _basic(confidential.client_id, secret)},
            form={"token": tokens["access_token"]},
        )
        assert status == 200, body
        assert body["active"] is True
        assert body["sub"] == "u-1"
        assert secret not in json.dumps(body)

    def test_a_public_client_cannot_introspect(self, world):
        session, _csrf = _session(world)
        tokens = _connected(world, session)
        status, _, body = _request(
            world["app"],
            "POST",
            INTROSPECTION_ENDPOINT,
            form={"client_id": CLIENT_ID, "token": tokens["access_token"]},
        )
        assert status == 400, body
        assert body["error"] == "unauthorized_client"

    def test_the_owner_lists_then_disconnects_a_connector(self, world):
        session, csrf = _session(world)
        tokens = _connected(world, session)
        status, _, listed = _request(
            world["app"],
            "GET",
            CONNECTIONS_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
        )
        assert status == 200, listed
        assert [row["client_id"] for row in listed["connections"]] == [CLIENT_ID]

        status, _, dropped = _request(
            world["app"],
            "DELETE",
            GRANTS_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={"X-CSRF-Token": csrf},
            form={"client_id": CLIENT_ID},
        )
        assert status == 200, dropped
        assert dropped == {"revoked": True}
        assert world["service"].resolve_access_token(tokens["access_token"]) is None

    def test_disconnecting_without_a_csrf_token_is_refused(self, world):
        session, _csrf = _session(world)
        status, _, body = _request(
            world["app"],
            "DELETE",
            GRANTS_ENDPOINT + "?client_id=" + CLIENT_ID,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
        )
        assert status == 403
        assert body["error"] == "invalid_request"

    def test_an_anonymous_owner_surface_gets_nothing(self, world):
        status, _, body = _request(world["app"], "GET", CONNECTIONS_ENDPOINT)
        assert status == 401, body
        assert body["error"] == "login_required"

    def test_the_grants_endpoint_only_answers_delete(self, world):
        session, _csrf = _session(world)
        status, _, body = _request(
            world["app"],
            "GET",
            GRANTS_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
        )
        assert status == 405
        assert body["error_description"] == "Use DELETE"


class TestRegistrationStaysClosed:
    def test_dynamic_registration_is_refused_by_default(self, world):
        status, _, body = _request(
            world["app"],
            "POST",
            REGISTRATION_ENDPOINT,
            form={"client_name": "Anyone", "redirect_uris": "http://127.0.0.1:1/cb"},
        )
        assert status == 403, body
        assert body["error"] == "invalid_client"
        assert "disabled" in body["error_description"]

    def test_an_opened_registration_issues_a_public_client(self, open_world):
        status, _, body = _request(
            open_world["app"],
            "POST",
            REGISTRATION_ENDPOINT,
            form={"client_name": "Qoder CLI", "redirect_uris": "http://127.0.0.1:41000/cb"},
        )
        assert status == 201, body
        assert body["client_id"]
        assert body["token_endpoint_auth_method"] == "none"
        assert "client_secret" not in body
        # The registered connector then works through the same flow.
        session, _csrf = _session(open_world)
        status, _headers, page = _request(
            open_world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            query=_authorize_query(
                client_id=body["client_id"],
                redirect_uri="http://127.0.0.1:41000/cb",
                scope="cubi.identity",
            ),
        )
        assert status == 200, page


class TestOperatorRegistrationAtTheBoundary:
    """``POST /api/oauth/admin/register`` - §12's refusal with a way through it.

    The service owns the policy (see ``tests/test_oauth_authorization.py``); what this
    class pins is that the transport cannot be walked around: no session is a 401 rather
    than a silent 403, a session without the double-submit token cannot write, a
    signed-in non-owner is refused, the answer never carries a secret, and the route
    stays out of the discovery document even on a deployment that opened dynamic
    registration.
    """

    def test_the_route_needs_a_signed_in_session(self, world):
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            payload={
                "client_name": "Qoder Desktop",
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert status == 401, body
        assert body["error"] == "login_required"

    def test_the_route_needs_the_csrf_token(self, world):
        session, _csrf = _session(world, "owner")
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            payload={
                "client_name": "Qoder Desktop",
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert status == 403, body
        assert body["error_description"] == "A valid CUBI CSRF token is required"

    def test_a_signed_in_non_owner_is_refused(self, world):
        session, csrf = _session(world)
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Planner tries",
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert status == 403, body
        assert body["error"] == "access_denied"
        assert world["conn"].execute(
            "SELECT count(*) FROM oauth_clients WHERE client_name=?", ("Planner tries",)
        ).fetchone()[0] == 0

    def test_the_operator_registers_a_public_client_and_nothing_else(self, world):
        session, csrf = _session(world, "owner")
        status, headers, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Qoder Desktop",
                "client_id": PINNED_ID,
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert status == 201, body
        assert body["client_id"] == PINNED_ID
        assert body["redirect_uris"] == sorted(OPERATOR_REDIRECT_ALLOWLIST)
        assert body["grant_types"] == ["authorization_code", "refresh_token"]
        assert body["token_endpoint_auth_method"] == "none"
        assert "client_secret" not in body
        assert headers["Cache-Control"] == "no-store"
        # The registration is real, not just a 201: the same client then reaches the
        # consent page over HTTP with the loopback redirect it was given.
        owner_session, _ = _session(world)
        status, _, page = _request(
            world["app"],
            "GET",
            AUTHORIZATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, owner_session),
            query=_authorize_query(
                client_id=PINNED_ID,
                redirect_uri=sorted(OPERATOR_REDIRECT_ALLOWLIST)[0],
                scope="cubi.identity",
            ),
        )
        assert status == 200, page
        assert "Qoder Desktop" in page

    def test_a_redirect_uri_outside_the_allowlist_is_refused(self, world):
        session, csrf = _session(world, "owner")
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Elsewhere",
                "redirect_uris": ["https://attacker.example/oauth/callback"],
            },
        )
        assert status == 400, body
        assert "attacker.example" in body["error_description"]

    def test_a_json_array_is_read_in_full(self, world):
        """The second element of the array reaches the allowlist check.

        Every other endpoint in this family flattens a JSON array to its first value,
        which would make ``[allowed, evil]`` read as ``[allowed]`` and mint a client on
        a request the transport never evaluated. This leg is the difference.
        """

        session, csrf = _session(world, "owner")
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Two targets",
                "redirect_uris": [*sorted(OPERATOR_REDIRECT_ALLOWLIST), "https://evil.test/cb"],
            },
        )
        assert status == 400, body
        assert "evil.test" in body["error_description"]

    def test_a_delimited_form_field_is_split(self, world):
        session, csrf = _session(world, "owner")
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            form={
                "client_name": "Form caller",
                "redirect_uris": ",".join(sorted(OPERATOR_REDIRECT_ALLOWLIST)),
                "client_id": PINNED_ID,
            },
        )
        assert status == 201, body
        assert body["client_id"] == PINNED_ID

    def test_a_pinned_id_that_exists_is_refused_not_updated(self, world):
        session, csrf = _session(world, "owner")
        first, _, _ = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Qoder Desktop",
                "client_id": PINNED_ID,
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert first == 201
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Replaced",
                "client_id": PINNED_ID,
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert status == 400, body
        assert body["error"] == "invalid_client"
        row = world["conn"].execute(
            "SELECT client_name FROM oauth_clients WHERE client_id=?", (PINNED_ID,)
        ).fetchone()
        assert row[0] == "Qoder Desktop"

    def test_a_client_id_outside_the_operator_shape_is_refused(self, world):
        session, csrf = _session(world, "owner")
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Wrong shape",
                "client_id": "QODER Desktop",
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert status == 400, body
        assert "client_id" in body["error_description"]

    def test_the_route_answers_only_post(self, world):
        session, csrf = _session(world, "owner")
        status, headers, _body = _request(
            world["app"],
            "GET",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
        )
        assert status == 405
        assert headers["Allow"] == "POST"

    def test_the_static_path_does_not_open_the_dynamic_one(self, world):
        """Both halves of the owner decision, on one deployment.

        Registering as an administrator must not be the crack that reopens §12: on a
        world built with ``allow_dynamic_registration=False`` the operator call succeeds
        and the anonymous call still refuses.
        """

        session, csrf = _session(world, "owner")
        status, _, body = _request(
            world["app"],
            "POST",
            ADMIN_REGISTRATION_ENDPOINT,
            cookies=_cookie(SESSION_COOKIE_NAME, session),
            headers={CSRF_HEADER_NAME: csrf},
            payload={
                "client_name": "Qoder Desktop",
                "client_id": PINNED_ID,
                "redirect_uris": sorted(OPERATOR_REDIRECT_ALLOWLIST),
            },
        )
        assert status == 201, body
        refused, _, why = _request(
            world["app"],
            "POST",
            REGISTRATION_ENDPOINT,
            payload={"client_name": "Anyone", "redirect_uris": ["http://127.0.0.1:9/cb"]},
        )
        assert refused == 403, why
        assert "disabled" in why["error_description"]

    def test_the_route_is_not_advertised(self, world, open_world):
        """Discovery stays silent about it, with the dynamic switch in either state.

        The document describes what an anonymous connector may call. This route answers
        to a platform owner's browser session, so naming it there only shows a scanner
        where to aim.
        """

        for fixture in (world, open_world):
            status, _, body = _request(fixture["app"], "GET", ISSUER_PATH)
            assert status == 200
            assert ADMIN_REGISTRATION_ENDPOINT not in json.dumps(body)
            assert "admin/register" not in json.dumps(body)


class TestNamespaceExclusivity:
    def test_every_other_path_still_reaches_the_lifecycle_router(self, world):
        for target in (
            "/api/projects/P-1/p6/leveling-log",
            "/api/oauth2/token",
            "/api/oauth",
            "/api/oauth/",
            "/.well-known/openid-configuration",
            "/login",
        ):
            status, _, body = _request(world["app"], "GET", target)
            assert status == 404, (target, status)
            assert body["code"] == "LIFECYCLE_FALLBACK", target
        assert [path for _method, path in world["routes"].seen] == [
            "/api/projects/P-1/p6/leveling-log",
            "/api/oauth2/token",
            "/api/oauth",
            "/api/oauth/",
            "/.well-known/openid-configuration",
            "/login",
        ]

    def test_the_family_claims_only_its_own_paths(self, world):
        family = world["family"]
        assert isinstance(family, OAuthHttpRoutes)
        for path in (
            AUTHORIZATION_ENDPOINT,
            AUTHORIZATION_ENDPOINT + "?client_id=x",
            TOKEN_ENDPOINT,
            REVOCATION_ENDPOINT,
            INTROSPECTION_ENDPOINT,
            REGISTRATION_ENDPOINT,
            ADMIN_REGISTRATION_ENDPOINT,
            CONNECTIONS_ENDPOINT,
            GRANTS_ENDPOINT,
            ISSUER_PATH,
        ):
            assert family.owns(path) is True, path
        for path in ("/api/oauth", "/api/oauth/", "/api/oauth2/token", "/login", "/"):
            assert family.owns(path) is False, path

    def test_a_family_without_its_dependencies_is_not_mounted(self, world):
        assert build_oauth_routes(service=None, identity=world["identity"]) is None
        assert build_oauth_routes(service=world["service"], identity=None) is None
        assert build_oauth_routes(service=None, identity=None) is None


class TestNothingSecretLeavesTheServer:
    def test_no_response_carries_a_credential_of_the_running_flow(self, world):
        session, _csrf = _session(world)
        code = _grant_code(world, session=session)
        tokens = _tokens(world, code=code)
        probes = (
            ("GET", ISSUER_PATH, None, ""),
            ("GET", AUTHORIZATION_ENDPOINT, None, _authorize_query()),
            ("POST", TOKEN_ENDPOINT, {"grant_type": "bogus", "client_id": CLIENT_ID}, ""),
            ("POST", REVOCATION_ENDPOINT, {"client_id": CLIENT_ID, "token": ""}, ""),
            ("GET", CONNECTIONS_ENDPOINT, None, ""),
            ("POST", REGISTRATION_ENDPOINT, {"client_name": "x"}, ""),
        )
        secrets = (
            tokens["access_token"],
            tokens["refresh_token"],
            code,
            PASSWORD,
            session,
        )
        for method, target, form, query in probes:
            status, headers, body = _request(
                world["app"],
                method,
                target,
                cookies=_cookie(SESSION_COOKIE_NAME, session),
                form=form,
                query=query,
            )
            rendered = json.dumps(body, default=str) + " " + " ".join(
                f"{key}={value}" for key, value in headers.items()
            )
            for secret in secrets:
                assert secret not in rendered, (target, status)

    def test_the_grant_tables_hold_only_hashes(self, world):
        session, _csrf = _session(world)
        code = _grant_code(world, session=session)
        tokens = _tokens(world, code=code)
        assert [row[0] for row in world["conn"].execute(
            "SELECT code_hash FROM oauth_authorization_code"
        ).fetchall()] == [hash_credential(code)]
        assert sorted(row[0] for row in world["conn"].execute(
            "SELECT token_hash FROM oauth_token"
        ).fetchall()) == sorted(
            [hash_credential(tokens["access_token"]), hash_credential(tokens["refresh_token"])]
        )
