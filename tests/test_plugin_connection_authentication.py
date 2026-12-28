"""The plugin's connection is a CUBI account, proved on the composed application.

The unit this file belongs to asked for one product requirement: a CUBI connection
established by the plugin has to come from a username and a password that CUBI itself
validated, and nothing on the MCP surface may be reachable without it. That requirement is
not carried by a new login system - the repository already has one - so the legs below walk
the official chain instead of a stand-in for it:

``POST /api/session`` (the form ``apps/web/login.html`` posts to) →
``GET/POST /api/oauth/authorize`` (CUBI's consent page, CSRF-gated) →
``POST /api/oauth/token`` (PKCE exchange) → ``POST /api/mcp`` (the transport Qoder opens).

Everything runs on ``build_project_lifecycle_wsgi_app`` wrapped in ``ProductionWebApp`` -
the same seam ``deployment/production_runtime.py`` calls - over the real 27-id hosted
catalog with ``HostedWriteApprovalGate`` registered, so a write here is refused or accepted
by the code that will refuse or accept one in production. The stores are SQLite: what this
proves is the composition and the path, not a deployed host.

The ten scenarios the unit listed, in order, and the leg that answers each:

1. valid credentials connect - ``TestTheOfficialChain::test_the_login_form_to_tools_list_walk_succeeds``
2. empty username refused - ``TestTheLoginForm::test_a_blank_field_is_refused_as_invalid_input``
3. empty password refused - same leg, and ``..._never_reaches_an_account_lookup``
4. wrong password refused - ``TestTheLoginForm::test_a_wrong_password_and_an_unknown_account_answer_identically``
5. inactive account refused - ``TestTheAccountState::test_a_deactivated_account_is_cut_at_sign_in_and_mid_session``
   (and ``..._a_locked_account_and_an_expired_one_are_both_closed``)
6. expired or revoked session refused - ``TestTheSessionEnds`` (five legs, cookie and bearer alike)
7. another user's session refused - ``TestTheSessionBelongsToItsOwner`` (both transports)
8. out-of-permission project refused - ``TestTheProjectScope`` (both legs)
9. a direct write without a valid session refused - ``TestWritesNeedIdentityAndApproval`` (four legs)
10. no password or token in a body, row or log - ``TestNoCredentialLeaks``

Two legs answer the product requirement behind the list rather than an item in it:
``test_a_client_the_account_has_never_approved_is_asked_first`` shows the page the account is
actually shown between signing in and connecting a plugin, and
``TestThePackagedConnectorShipsNoCredential::test_the_stdio_connector_refuses_work_until_the_account_proves_itself``
shows the connector as shipped - no credential in the declaration, no protected method reachable
without one.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

from construction_pm.deployment.production_web import ProductionWebApp, StaticSite
from construction_pm.http.mcp_http_routes import MCP_ENDPOINT, SESSION_HEADER
from construction_pm.http.oauth_routes import TOKEN_ENDPOINT
from construction_pm.identity_session import SESSION_COOKIE_NAME
from construction_pm.oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    AUTHORIZATION_ENDPOINT,
    CODE_PREFIX,
    OAUTH_SCOPES,
    REVOCATION_ENDPOINT,
)

from test_mcp_http_production_composition import (
    CHALLENGE,
    CLIENT_ID,
    ORIGIN,
    OTHER_PROJECT,
    OTHER_USER,
    PASSWORD,
    PROJECT,
    REDIRECT_URI,
    TENANT,
    USER,
    VERIFIER,
    _approve,
    _bearer,
    _drafts,
    _open,
    _payload,
    _pin,
    _proposal_rows,
    _rpc,
    _tool,
    _world,
)


ROOT = Path(__file__).resolve().parents[1]
LOGIN_FORM = ROOT / "apps" / "web" / "login.html"
SESSION_PATH = "/api/session"

# The modules that stand between a credential and the platform. A leg below asserts none of
# them holds a logger, which is the only way "the password never reaches a log" can be stated
# about code that has no logging to inspect.
CREDENTIAL_PATH_MODULES = (
    "construction_pm/deployment/production_web.py",
    "construction_pm/http/mcp_http_routes.py",
    "construction_pm/http/oauth_routes.py",
    "construction_pm/identity_session.py",
    "construction_pm/mcp_authentication.py",
    "construction_pm/mcp_server.py",
    "construction_pm/oauth_authorization.py",
)


# -- the harness ----------------------------------------------------------
def _web(tmp_path: Path):
    """The composed application behind the deployment boundary, with a served login page.

    ``ProductionWebApp`` is what applies the same-origin rule to a cookie surface and exempts
    the bearer endpoint; mounting the composed API under it rather than calling the transport
    object directly is what makes these legs the real path.
    """

    world = _world()
    (tmp_path / "login.html").write_text(
        "<!doctype html><title>CUBI Login</title>", encoding="utf-8"
    )
    world["web"] = ProductionWebApp(
        api_app=world["app"],
        identity=world["identity"],
        site=StaticSite(tmp_path),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready", "components": []},
        oauth_enabled=True,
    )
    return world


@pytest.fixture()
def web(tmp_path: Path):
    world = _web(tmp_path)
    yield world
    world["conn"].close()


def _post(web, path: str, payload: dict, *, origin: str | None = ORIGIN):
    """One JSON POST through the deployment boundary, with the cookies read back."""

    from io import BytesIO

    body = json.dumps(payload).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/json",
        "wsgi.input": BytesIO(body),
        "HTTP_COOKIE": "",
    }
    if origin is not None:
        environ["HTTP_ORIGIN"] = origin
    captured: dict[str, object] = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = list(headers)

    raw = b"".join(web["web"](environ, start_response))
    cookies: dict[str, str] = {}
    for key, value in captured["headers"]:  # type: ignore[union-attr]
        if key.lower() == "set-cookie":
            name, _, rest = str(value).partition("=")
            cookies[name.strip()] = rest.split(";", 1)[0].strip()
    text = raw.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = text
    return int(str(captured["status"]).split()[0]), cookies, parsed


def _get(web, path: str, *, query: str = "", cookie: str = ""):
    from io import BytesIO

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(b""),
        "HTTP_COOKIE": cookie,
    }
    captured: dict[str, object] = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)  # type: ignore[arg-type]

    raw = b"".join(web["web"](environ, start_response))
    headers = captured["headers"]
    assert isinstance(headers, dict)
    text = raw.decode("utf-8", "replace")
    return int(str(captured["status"]).split(" ", 1)[0]), headers, text


def _form_post(web, path: str, fields: dict[str, str], *, cookie: str = ""):
    from io import BytesIO

    body = urlencode(fields).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/x-www-form-urlencoded",
        "wsgi.input": BytesIO(body),
        "HTTP_COOKIE": cookie,
    }
    captured: dict[str, object] = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)  # type: ignore[arg-type]

    raw = b"".join(web["web"](environ, start_response))
    headers = captured["headers"]
    assert isinstance(headers, dict)
    text = raw.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = text
    return int(str(captured["status"]).split(" ", 1)[0]), headers, parsed


def _sign_in(web, username: str = "hasan", password: str = PASSWORD):
    return _post(web, SESSION_PATH, {"username": username, "password": password})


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


def _grant_code(web, *, session_token: str) -> str:
    """Steps 2-6 of §9 over HTTP: CUBI's consent page, then the owner's approval.

    An account that already approved this client is answered with the code redirect straight
    away, so the helper walks whichever half of the real flow it is handed instead of assuming
    the page. :func:`test_a_client_the_account_has_never_approved_is_asked_first` pins the page.
    """

    page = _get(
        web,
        AUTHORIZATION_ENDPOINT,
        query=_authorize_query(),
        cookie=f"{SESSION_COOKIE_NAME}={session_token}",
    )
    assert page[0] in {200, 302}, page[2][:400]
    if page[0] == 302:
        location = str(page[1].get("Location", ""))
        assert location.startswith(REDIRECT_URI), location
        return parse_qs(urlsplit(location).query)["code"][0]
    status, headers, body = _form_post(
        web,
        AUTHORIZATION_ENDPOINT,
        {
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "scope": " ".join(OAUTH_SCOPES),
            "state": "st-1",
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "consent": "allow",
            "csrf_token": web["identity"].csrf_for(session_token),
        },
        cookie=f"{SESSION_COOKIE_NAME}={session_token}",
    )
    assert status == 302, body
    location = str(headers.get("Location", ""))
    assert "error=" not in location, location
    return parse_qs(urlsplit(location).query)["code"][0]


def _add_account(web, *, user_id: str, username: str, email: str) -> None:
    """A third test account, on the store the composed application already reads."""

    from construction_pm.identity_session import IdentityUser, hash_password

    web["identity"].store.upsert_user(
        IdentityUser(
            user_id=user_id,
            tenant_id=TENANT,
            email=email,
            display_name=username.title(),
            roles=frozenset({"planner"}),
            password_hash=hash_password(PASSWORD),
            username=username,
            account_type="pro_user",
        )
    )


def _exchange(web, code: str) -> dict:
    status, _headers, body = _form_post(
        web,
        TOKEN_ENDPOINT,
        {
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "code_verifier": VERIFIER,
        },
    )
    assert status == 200, body
    return body


def _connect(web, username: str = "hasan", password: str = PASSWORD) -> tuple[str, str]:
    """The whole §9 chain, returning ``(bearer, session_token)`` like a connected plugin."""

    status, cookies, body = _sign_in(web, username, password)
    assert status == 200, body
    session_token = cookies[SESSION_COOKIE_NAME]
    code = _grant_code(web, session_token=session_token)
    issued = _exchange(web, code)
    return issued["access_token"], session_token


def _init(web, token: str):
    return _rpc(
        web["web"],
        {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
        token=token,
    )


def _create_args(prompt: str, **extra) -> dict:
    """A well-formed ``form_create`` payload.

    The tool accepts a prompt and three optional keys, and its schema rejects anything else - so
    the write legs below argue about identity and approval rather than about a malformed body. A
    refusal of a call the engine would have executed anyway is the only refusal worth pinning.
    """

    return {"prompt": prompt, **extra}


# -- 1. the official chain, walked once, for real -------------------------
class TestTheOfficialChain:
    def test_the_login_form_to_tools_list_walk_succeeds(self, web):
        assert LOGIN_FORM.exists(), "the plugin's login page is a shipped asset"
        form = LOGIN_FORM.read_text(encoding="utf-8")
        for field in ('name="username"', 'name="password"'):
            assert field in form, field
        # Both fields are marked required, and the legs below show the server does not rely on it.
        assert re.search(r'name="username"[^>]*required', form, re.S)
        assert re.search(r'name="password"[^>]*required', form, re.S)
        assert "/api/session" in form

        bearer, _session_token = _connect(web)
        assert bearer.startswith(ACCESS_TOKEN_PREFIX)
        status, headers, answer = _init(web, bearer)
        assert status == 200, answer
        assert answer["result"]["serverInfo"]["name"] == "cubi-gateway"
        session = headers["mcp-session-id"]
        listed = _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            token=bearer,
            session=session,
        )[2]
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert "form_read" in names and "form_create" in names, sorted(names)[:5]
        # The account behind the connection is the one that signed in, not a configured principal.
        # ``auth/status`` answers with a result object rather than a tool envelope, so this reads
        # the same shape the connector reads.
        status, _, who = _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 2, "method": "auth/status", "params": {}},
            token=bearer,
            session=session,
        )
        assert status == 200
        identity = who["result"]
        assert identity["authenticated"] is True
        assert identity["user_id"] == USER
        assert identity["tenant_id"] == TENANT
        assert identity["via"] == "oauth_bearer"

    def test_a_client_the_account_has_never_approved_is_asked_first(self, web):
        """The consent step belongs to CUBI, and an answer of ``deny`` issues nothing.

        This is the page a plugin's first connection lands on after the login form. It is
        served by the same origin as the account, it carries the CSRF token the server issued
        for that session, and it is the only way a code leaves this endpoint.
        """

        _add_account(web, user_id="u-3", username="sara", email="sara@cubi.test")
        status, cookies, _body = _sign_in(web, "sara")
        assert status == 200, _body
        token = cookies[SESSION_COOKIE_NAME]
        page_status, _headers, page = _get(
            web,
            AUTHORIZATION_ENDPOINT,
            query=_authorize_query(),
            cookie=f"{SESSION_COOKIE_NAME}={token}",
        )
        assert page_status == 200, page[:400]
        assert 'name="csrf_token"' in page, page[:400]
        assert 'value="allow"' in page and 'value="deny"' in page, page[:400]
        assert CLIENT_ID in page
        # No credential of any kind is in the page the account has not answered yet.
        for shape in (CODE_PREFIX, ACCESS_TOKEN_PREFIX, PASSWORD):
            assert shape not in page, shape
        refused = _form_post(
            web,
            AUTHORIZATION_ENDPOINT,
            {
                "client_id": CLIENT_ID,
                "redirect_uri": REDIRECT_URI,
                "response_type": "code",
                "scope": " ".join(OAUTH_SCOPES),
                "state": "st-1",
                "code_challenge": CHALLENGE,
                "code_challenge_method": "S256",
                "consent": "deny",
                "csrf_token": web["identity"].csrf_for(token),
            },
            cookie=f"{SESSION_COOKIE_NAME}={token}",
        )
        # CUBI answers a refusal with its own page, not a redirect back to the client: the
        # application learns that the owner said no by getting nothing, and no code, token or
        # error detail is placed in a URL the account did not approve.
        assert refused[0] == 403, refused[2]
        page = refused[2] if isinstance(refused[2], str) else json.dumps(refused[2])
        assert "access_denied" in page, page[:400]
        assert CODE_PREFIX not in page and ACCESS_TOKEN_PREFIX not in page, page[:400]
        # Answered the other way, the same account gets a code it can spend once.
        code = _grant_code(web, session_token=token)
        assert code.startswith(CODE_PREFIX)

    def test_the_consent_page_refuses_a_post_without_the_sessions_csrf_token(self, web):
        """The page is a form on a cookie session, so it is CSRF-gated like every other one."""

        _add_account(web, user_id="u-4", username="nur", email="nur@cubi.test")
        status, cookies, _body = _sign_in(web, "nur")
        assert status == 200, _body
        token = cookies[SESSION_COOKIE_NAME]
        forged = _form_post(
            web,
            AUTHORIZATION_ENDPOINT,
            {
                "client_id": CLIENT_ID,
                "redirect_uri": REDIRECT_URI,
                "response_type": "code",
                "scope": " ".join(OAUTH_SCOPES),
                "state": "st-1",
                "code_challenge": CHALLENGE,
                "code_challenge_method": "S256",
                "consent": "allow",
                "csrf_token": "not-the-sessions-token",
            },
            cookie=f"{SESSION_COOKIE_NAME}={token}",
        )
        assert forged[0] == 403, forged[2]
        assert forged[2]["error_description"] == "A valid CUBI CSRF token is required"
        # And the code the account did approve is the one that mints a bearer, so the refusal
        # above is the only answer a forged post ever got.
        bearer, _ = _connect(web, "nur")
        assert bearer.startswith(ACCESS_TOKEN_PREFIX)

    def test_no_password_or_code_travels_over_the_mcp_transport(self, web):
        """``auth/login`` is refused here, so a chat can never carry the password."""

        bearer, _ = _connect(web)
        session = _init(web, bearer)[1][SESSION_HEADER.lower()]
        status, _, answer = _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "auth/login",
                "params": {"username": "hasan", "password": PASSWORD},
            },
            token=bearer,
            session=session,
        )
        assert status == 403
        assert answer["error"] == "MCP_AUTH_LOGIN_NOT_ALLOWED_ON_HTTP"


# -- 2, 3 and 4. the form's input is validated by the server --------------
class TestTheLoginForm:
    def test_a_blank_field_is_refused_as_invalid_input(self, web):
        for payload in (
            {"username": "", "password": ""},
            {"username": "hasan", "password": ""},
            {"username": "", "password": PASSWORD},
            {"username": "   ", "password": "   "},
            {"password": PASSWORD},
            {"username": "hasan"},
            {"username": None, "password": PASSWORD},
        ):
            status, cookies, body = _post(web, SESSION_PATH, payload)
            assert status == 400, (payload, status, body)
            assert body["code"] in {"LOGIN_FIELDS_REQUIRED", "LOGIN_REQUEST_INVALID"}, payload
            assert cookies == {}, f"an invalid sign-in issued a session cookie: {cookies}"

    def test_a_blank_field_never_reaches_an_account_lookup(self, web):
        """Five blanks are not five failed passwords: the throttle is for credential guesses.

        ``IdentityService`` counts a failure per address and per pseudonymised IP
        (5 and 20 inside 15 minutes). If an empty field were answered by the credential path,
        a user who pressed Enter twice would be walking into a lockout of their own account.
        The two codes are the two different situations: with no account named the request has
        no shape (``LOGIN_REQUEST_INVALID``), with one named and a field left out it is a
        missing field (``LOGIN_FIELDS_REQUIRED``). Both are answered before the identity layer,
        which is the property the leg is actually about.
        """

        missing_field = "LOGIN_FIELDS_REQUIRED"
        no_identity_named = "LOGIN_REQUEST_INVALID"
        attempts = [
            ({"username": "", "password": PASSWORD}, no_identity_named),
            ({"username": "hasan", "password": ""}, missing_field),
            ({"username": "   ", "password": "   "}, missing_field),
            ({"username": "", "password": ""}, no_identity_named),
            ({"username": "nobody@cubi.test", "password": ""}, missing_field),
        ]
        for payload, code in attempts:
            status, cookies, body = _post(web, SESSION_PATH, payload)
            assert status == 400, payload
            assert body["code"] == code, payload
            assert cookies == {}, payload
        # The proof, not the assumption: the same account still signs in on the next attempt,
        # so none of the blanks above spent one of its five slots.
        status, cookies, body = _sign_in(web)
        assert status == 200, body
        assert SESSION_COOKIE_NAME in cookies

    def test_a_wrong_password_and_an_unknown_account_answer_identically(self, web):
        status_unknown, cookies_unknown, body_unknown = _sign_in(
            web, "ghost@cubi.test", "not-the-password"
        )
        status_wrong, cookies_wrong, body_wrong = _sign_in(web, "hasan", "not-the-password")
        assert status_unknown == status_wrong == 401
        assert body_unknown == body_wrong == {"code": "AUTHENTICATION_FAILED"}
        assert cookies_unknown == cookies_wrong == {}

    def test_the_wrong_password_refusal_does_consume_the_throttle(self, web):
        """The control on the leg above: a real guess *is* counted, five times, then locked."""

        for _ in range(5):
            assert _sign_in(web, "hasan", "not-the-password")[0] == 401
        status, _cookies, body = _sign_in(web)
        assert status == 429, body
        assert body["code"] == "AUTHENTICATION_THROTTLED"

    def test_a_sign_in_needs_the_sites_own_origin(self, web):
        status, cookies, body = _post(
            web,
            SESSION_PATH,
            {"username": "hasan", "password": PASSWORD},
            origin="https://evil.example.test",
        )
        assert status == 403
        assert body["code"] == "ORIGIN_NOT_ALLOWED"
        assert cookies == {}


# -- 5. the account's own state decides ----------------------------------
class TestTheAccountState:
    def test_a_deactivated_account_is_cut_at_sign_in_and_mid_session(self, web):
        bearer, session_token = _connect(web)
        session = _init(web, bearer)[1][SESSION_HEADER.lower()]
        store = web["identity"].store
        user = store.find_user_by_id(USER)
        assert user is not None
        store.upsert_user(replace(user, active=False))
        # A fresh sign-in is refused with the same answer a wrong password gives.
        assert _sign_in(web)[0] == 401
        # The cookie that was already issued stops resolving on the next request. This is the
        # half Global Administration used to miss: ``user.update`` revokes no session, so a
        # deactivated account kept browsing until its cookie aged out.
        assert web["identity"].resolve(session_token) is None
        assert web["identity"].tenant_of(session_token) is None
        # And so does the bearer the plugin was holding, on the session it had already opened:
        # even ``initialize`` cannot be bought a second time with a dead account.
        status, _headers, answer = _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 4, "method": "tools/list", "params": {}},
            token=bearer,
            session=session,
        )
        assert status == 401
        assert answer["error"] == "invalid_token"
        assert web["oauth"].resolve_access_token(bearer) is None
        assert _init(web, bearer)[0] == 401

    def test_a_locked_account_and_an_expired_one_are_both_closed(self, web):
        """``locked_at`` and ``expires_at`` are the admin surface's columns, so they are set as it sets them."""

        store = web["identity"].store
        user = store.find_user_by_id(USER)
        assert user is not None
        now = datetime.now(timezone.utc)
        for column, value in (
            ("locked_at", now),
            ("expires_at", now - timedelta(minutes=1)),
        ):
            status, cookies, _body = _sign_in(web)
            assert status == 200, column
            live = cookies[SESSION_COOKIE_NAME]
            assert web["identity"].resolve(live) is not None
            web["conn"].execute(
                f"UPDATE identity_users SET {column} = ? WHERE user_id = ?",
                (value.isoformat(), USER),
            )
            web["conn"].commit()
            assert _sign_in(web)[0] == 401, column
            assert web["identity"].resolve(live) is None, column
            web["conn"].execute(
                f"UPDATE identity_users SET {column} = NULL WHERE user_id = ?", (USER,)
            )
            web["conn"].commit()
        assert _sign_in(web)[0] == 200

    def test_a_role_change_lands_without_waiting_for_the_cookie_to_expire(self, web):
        """The session carries the roles it was minted with; the account row is the authority.

        Re-reading the row on resolve is what keeps this true: an owner demoted from
        ``planner`` to ``viewer`` is served the new roles on the next request rather than the
        ones captured at sign-in for the rest of the twelve-hour cookie.
        """

        bearer, session_token = _connect(web)
        assert sorted(web["identity"].resolve(session_token).roles) == ["planner"]
        store = web["identity"].store
        user = store.find_user_by_id(USER)
        store.upsert_user(replace(user, roles=frozenset({"viewer"}), account_type="free_user"))
        resolved = web["identity"].resolve(session_token)
        assert resolved is not None
        assert sorted(resolved.roles) == ["viewer"]
        assert resolved.account_type == "free_user"
        # The plugin's half of the same rule: a bearer is resolved against the live row, so the
        # connection sees the new role set on its next request rather than the one it was minted with.
        granted = web["oauth"].resolve_access_token(bearer)
        assert granted is not None
        assert sorted(granted.roles) == ["viewer"]


# -- 6. expiry, logout and revocation ------------------------------------
class TestTheSessionEnds:
    def test_logout_and_revocation_end_the_cookie_and_the_bearer(self, web):
        bearer, session_token = _connect(web)
        session = _init(web, bearer)[1][SESSION_HEADER.lower()]
        assert web["identity"].resolve(session_token) is not None
        assert _rpc(web["web"], {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                    token=bearer, session=session)[0] == 200
        # The account owner disconnects the connector from CUBI's own surface.
        assert web["oauth"].revoke_own_token(bearer) == {"revoked": True}
        # The plugin's next request - any request, including one that names no capability - is
        # refused at the transport, with the discovery challenge that tells it to reauthorize.
        for method in ("tools/list", "ping", "auth/status"):
            status, headers, body = _rpc(
                web["web"],
                {"jsonrpc": "2.0", "id": 2, "method": method, "params": {}},
                token=bearer,
                session=session,
            )
            assert status == 401, method
            assert body["error"] == "invalid_token"
            assert headers["www-authenticate"].startswith("Bearer")
        # The bearer never comes back in an answer, and the session id is not a fallback.
        assert bearer not in json.dumps(body)

    def test_an_absolute_expiry_ends_the_cookie(self, web):
        _bearer_value, session_token = _connect(web)
        assert web["identity"].resolve(session_token) is not None
        # The idle and absolute windows are enforced from the clock the service was given, so
        # this moves the clock rather than the row: 12 hours of absolute life, 2 of idleness.
        web["identity"]._clock = lambda: datetime.now(timezone.utc) + timedelta(hours=13)
        assert web["identity"].resolve(session_token) is None

    def test_the_authorization_code_is_single_use_and_short(self, web):
        status, cookies, _body = _sign_in(web)
        assert status == 200
        session_token = cookies[SESSION_COOKIE_NAME]
        code = _grant_code(web, session_token=session_token)
        assert code.startswith(CODE_PREFIX)
        issued = _exchange(web, code)
        assert issued["access_token"].startswith(ACCESS_TOKEN_PREFIX)
        assert issued["expires_in"] == 900
        # The same code cannot be spent twice, and a spent code's replay does not mint a second
        # credential the account never approved.
        again_status, _headers, again = _exchange_failed(web, code)
        assert again_status == 400
        assert again["error"] in {"invalid_grant", "invalid_client"}
        assert ACCESS_TOKEN_PREFIX + issued["access_token"][len(ACCESS_TOKEN_PREFIX):] != again.get(
            "access_token", ACCESS_TOKEN_PREFIX + "x"
        )

    def test_a_password_grant_does_not_exist(self, web):
        """No resource-owner-password path: the server will not trade a password for a token.

        This is the shape that would let a connector collect credentials itself and skip the
        account's own consent, so the refusal is worth pinning rather than assuming.
        """

        _bearer_value, session_token = _connect(web)
        status, _headers, body = _form_post(
            web,
            TOKEN_ENDPOINT,
            {
                "grant_type": "password",
                "client_id": CLIENT_ID,
                "username": "hasan",
                "password": PASSWORD,
            },
            cookie=f"{SESSION_COOKIE_NAME}={session_token}",
        )
        assert status == 400
        assert body["error"] == "unsupported_grant_type"
        assert "access_token" not in body

    def test_revocation_endpoint_ends_the_family_it_is_handled_for(self, web):
        bearer, session_token = _connect(web)
        # The endpoint is cookie-authenticated, so it is CSRF-gated like every other one, and a
        # post that cannot prove it came from the account's own page revokes nothing.
        forged = _form_post(
            web,
            REVOCATION_ENDPOINT,
            {
                "token": bearer,
                "token_type_hint": "access_token",
                "csrf_token": "not-the-sessions-token",
            },
            cookie=f"{SESSION_COOKIE_NAME}={session_token}",
        )
        assert forged[0] == 403, forged[2]
        assert web["oauth"].resolve_access_token(bearer) is not None
        status, _headers, body = _form_post(
            web,
            REVOCATION_ENDPOINT,
            {
                "token": bearer,
                "token_type_hint": "access_token",
                "csrf_token": web["identity"].csrf_for(session_token),
            },
            cookie=f"{SESSION_COOKIE_NAME}={session_token}",
        )
        assert status == 200, body
        assert web["oauth"].resolve_access_token(bearer) is None


def _exchange_failed(web, code: str):
    return _form_post(
        web,
        TOKEN_ENDPOINT,
        {
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "code_verifier": VERIFIER,
        },
    )


# -- 7. a session id is not a right --------------------------------------
class TestTheSessionBelongsToItsOwner:
    def test_another_accounts_bearer_cannot_use_or_end_the_session(self, web):
        mine, _ = _connect(web)
        other = _bearer(web["identity"], web["oauth"], username="mara")
        session = _init(web, mine)[1][SESSION_HEADER.lower()]
        for method in ("tools/list", "ping", "cubi/project_select"):
            status, _headers, body = _rpc(
                web["web"],
                {"jsonrpc": "2.0", "id": 5, "method": method, "params": {}},
                token=other,
                session=session,
            )
            assert status == 404, method
            assert body["error"] == "MCP_SESSION_NOT_FOUND", method
        assert _delete(web, session=session, token=other)[0] == 404
        # The owner is untouched by the attempt.
        assert _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 6, "method": "tools/list", "params": {}},
            token=mine,
            session=session,
        )[0] == 200

    def test_an_anonymous_delete_cannot_empty_the_session_table(self, web):
        mine, _ = _connect(web)
        session = _init(web, mine)[1][SESSION_HEADER.lower()]
        status, headers, body = _delete(web, session=session)
        assert status == 401
        assert body["error"] == "invalid_token"
        assert headers["www-authenticate"].startswith("Bearer")
        assert _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 7, "method": "tools/list", "params": {}},
            token=mine,
            session=session,
        )[0] == 200
        # The owner ends their own connection, and then the id is really gone.
        assert _delete(web, session=session, token=mine)[0] == 200
        assert _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 8, "method": "tools/list", "params": {}},
            token=mine,
            session=session,
        )[0] == 404


def _delete(web, *, session: str | None = None, token: str | None = None):
    from io import BytesIO

    environ = {
        "REQUEST_METHOD": "DELETE",
        "PATH_INFO": MCP_ENDPOINT,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(b""),
    }
    if session is not None:
        environ["HTTP_MCP_SESSION_ID"] = session
    if token is not None:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    captured: dict[str, object] = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)  # type: ignore[arg-type]

    raw = b"".join(web["web"](environ, start_response))
    headers = captured["headers"]
    assert isinstance(headers, dict)
    return (
        int(str(captured["status"]).split(" ", 1)[0]),
        {key.lower(): value for key, value in headers.items()},
        (json.loads(raw.decode("utf-8")) if raw else None),
    )


# -- 8. the project scope is not the caller's to name --------------------
class TestTheProjectScope:
    def test_a_project_the_account_is_not_a_member_of_stays_closed(self, web):
        bearer, _ = _connect(web)
        session = _init(web, bearer)[1][SESSION_HEADER.lower()]
        status, _, answer = _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "cubi/project_select",
                "params": {"project_id": OTHER_PROJECT},
            },
            token=bearer,
            session=session,
        )
        assert status == 200
        assert answer["error"]["message"] == "MCP_PROJECT_NOT_AUTHORIZED"
        # Naming it inside a tool payload does not do better. ``form_create`` has no project
        # argument at all - the scope of a call is the session's, never the caller's to state - so
        # a smuggled id is refused by the input contract before the engine sees a write.
        status, _headers, answer = _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": _create_args("Smuggled", project_id=OTHER_PROJECT),
                },
            },
            token=bearer,
            session=session,
        )
        assert status == 200
        assert answer["result"].get("isError") is True, answer
        assert "GATEWAY_INPUT_INVALID" in json.dumps(answer), answer
        assert _drafts(web) == []

    def test_a_connection_with_no_membership_is_refused_by_name(self, web):
        """Mara belongs to no project, so the surface says so instead of serving an empty catalog.

        A silently empty ``tools/list`` reads as "this account has nothing to do" to a host and as
        "the connection is healthy" to a log. The refusal names the missing grant, discloses only
        the account's own numbers, and is the same answer for discovery and for invocation.
        """

        other = _bearer(web["identity"], web["oauth"], username="mara")
        session = _init(web, other)[1][SESSION_HEADER.lower()]
        _status, _headers, answer = _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 11, "method": "tools/list", "params": {}},
            token=other,
            session=session,
        )
        error = answer["error"]
        assert error["data"]["refusal"] == "MCP_PROJECT_MEMBERSHIP_REQUIRED", error
        assert error["data"]["membership_count"] == 0, error
        assert error["data"]["candidates"] == [], error
        assert error["data"]["next_step"] == "cubi/project_select", error
        assert "form_read" not in json.dumps(answer), answer
        # An invocation is refused by the same gate as a discovery: the context is resolved before
        # the payload is even read, so an account with no membership cannot reach a write.
        _status, _headers, called = _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": _create_args("Not mine", project_id=PROJECT),
                },
            },
            token=other,
            session=session,
        )
        assert called["error"]["data"]["refusal"] == "MCP_PROJECT_MEMBERSHIP_REQUIRED", called
        assert _drafts(web) == []
        assert _proposal_rows(web) == []
        # Selecting that project is refused too, with the answer that does not enumerate it.
        assert _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "cubi/project_select",
                "params": {"project_id": PROJECT},
            },
            token=other,
            session=session,
        )[2]["error"]["message"] == "MCP_PROJECT_NOT_AUTHORIZED"


# -- 9. a write needs the account *and* a decision -----------------------
class TestWritesNeedIdentityAndApproval:
    def test_a_write_with_no_credential_is_refused_before_the_engine(self, web):
        body = {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "form_create",
                "arguments": _create_args("Anonymous"),
            },
        }
        anonymous = _rpc(web["web"], body)
        assert anonymous[0] == 401
        assert anonymous[2]["error"] == "invalid_token"
        assert anonymous[2].get("result") is None
        # A session id bought by a live connection is not a credential of its own: without a
        # bearer the write is refused at the transport, so the gateway never sees the call.
        bearer, _ = _connect(web)
        session = _init(web, bearer)[1][SESSION_HEADER.lower()]
        stripped = _rpc(web["web"], {**body, "id": 13}, session=session)
        assert stripped[0] == 401
        assert _drafts(web) == []
        assert _proposal_rows(web) == []

    def test_a_write_on_a_revoked_session_is_refused_and_leaves_no_row(self, web):
        bearer, _ = _connect(web)
        session = _init(web, bearer)[1][SESSION_HEADER.lower()]
        assert web["oauth"].revoke_own_token(bearer) == {"revoked": True}
        status, _headers, answer = _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 14,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": _create_args("Dead session"),
                },
            },
            token=bearer,
            session=session,
        )
        assert status == 401, answer
        assert answer["error"] == "invalid_token"
        assert _drafts(web) == []
        assert _proposal_rows(web) == []

    def test_a_write_without_a_decision_only_becomes_a_pending_request(self, web):
        """The ungated case, on the same path: a proposal is filed, nothing is executed.

        The approval gate is registered on the composition, so the first call of a write can
        only ask. The row it leaves is ``proposed`` and the form library stays empty, which is
        the difference between "awaiting a human" and "the model wrote to the project".
        """

        session = _open(web)
        _pin(web, session)
        status, _headers, answer = _tool(
            web, session, "form_create", _create_args("Ungated"), request_id=15
        )
        assert status == 200, answer
        pending = _payload(answer)
        assert pending["kind"] == "approval_required"
        assert pending["status"] == "proposed"
        assert pending["requires_human_approval"] is True
        assert _drafts(web) == []
        assert [row[1] for row in _proposal_rows(web)] == ["proposed"]

    def test_a_pending_approval_matures_only_through_a_distinct_human(self, web):
        """The write path end to end: propose, decide as somebody else, redeem, then refuse reuse."""

        bearer, _ = _connect(web)
        session = _open(web)
        _pin(web, session)
        pending = _payload(
            _tool(web, session, "form_create", _create_args("Daily check"))[2]
        )
        assert pending["kind"] == "approval_required"
        assert pending["requested_by"] == USER
        assert _drafts(web) == []
        _approve(web, pending["proposal_id"], subject=OTHER_USER)
        status, _headers, answer = _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 20,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": _create_args("Daily check"),
                    "_meta": {"io.cubi/approval": pending["proposal_id"]},
                },
            },
            token=bearer,
            session=session,
        )
        assert status == 200
        created = _payload(answer)
        assert created["kind"] == "form_template"
        assert len(_drafts(web)) == 1
        reuse = _rpc(
            web["web"],
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {
                    "name": "form_create",
                    "arguments": _create_args("Daily check"),
                    "_meta": {"io.cubi/approval": pending["proposal_id"]},
                },
            },
            token=bearer,
            session=session,
        )[2]
        assert "AI_ACTION_APPROVAL_ALREADY_CONSUMED" in json.dumps(reuse)
        assert len(_drafts(web)) == 1


# -- 10. nothing a plugin writes may hold the credential -----------------
class TestNoCredentialLeaks:
    def test_no_logging_on_the_credential_path(self):
        """The seven modules that handle a password or a bearer hold no logger at all.

        A capture-based test can only prove what a run happened to log. This proves the
        stronger claim the unit asked for: there is no logger on this path for a credential
        to reach, so a future ``logger.debug`` would have to be added deliberately and would
        turn this leg red before it turned production into a credential store.
        """

        for relative in CREDENTIAL_PATH_MODULES:
            source = (ROOT / "src" / relative).read_text(encoding="utf-8")
            assert "import logging" not in source, relative
            assert "getLogger" not in source, relative

    def test_a_failed_connection_leaves_no_credential_in_any_row_or_body(self, web, caplog):
        caplog.set_level(logging.DEBUG)
        wrong = _sign_in(web, "hasan", "not-the-password")
        blank = _post(web, SESSION_PATH, {"username": "hasan", "password": ""})
        bearer, _ = _connect(web)
        session = _init(web, bearer)[1][SESSION_HEADER.lower()]
        refused = _rpc(
            web["web"],
            {"jsonrpc": "2.0", "id": 30, "method": "tools/call", "params": {
                "name": "form_create", "arguments": _create_args("No pin")}},
            token=bearer,
            session=session,
        )
        shapes = {
            "login wrong": wrong,
            "login blank": blank,
            "mcp refused": refused,
        }
        for label, answer in shapes.items():
            text = json.dumps(answer)
            assert PASSWORD not in text, label
            assert "not-the-password" not in text, label
            assert bearer not in text, label
        # Every record the run produced, at any level, from any logger.
        for record in caplog.records:
            rendered = record.getMessage() + " " + " ".join(map(repr, record.args or ()))
            assert PASSWORD not in rendered, record
            assert "not-the-password" not in rendered, record
            assert bearer not in rendered, record
        # The durable tables. A session row holds a SHA-256 of the token by construction and an
        # OAuth row holds a hash of the access token; this checks every credential-bearing table in
        # the database rather than trusting a column list.
        dumps = []
        for table, column in (
            ("identity_sessions", "*"),
            ("identity_users", "*"),
            ("oauth_token", "*"),
            ("oauth_authorization_code", "*"),
            ("oauth_client_consent", "*"),
            ("oauth_clients", "*"),
            ("ai_action_proposals", "*"),
        ):
            try:
                rows = web["conn"].execute(f"SELECT {column} FROM {table}").fetchall()
            except Exception as error:  # pragma: no cover - a renamed table is a finding
                pytest.fail(f"{table}: {error}")
            dumps.append((table, "\n".join(map(str, rows))))
        for table, blob in dumps:
            assert PASSWORD not in blob, table
            assert "not-the-password" not in blob, table
            assert bearer not in blob, table
            assert web["identity"].store is not None

    def test_the_password_is_stored_only_as_a_derived_hash(self, web):
        _bearer_value, _ = _connect(web)
        row = web["conn"].execute(
            "SELECT password_hash FROM identity_users WHERE user_id = ?", (USER,)
        ).fetchone()
        assert row and PASSWORD not in row[0]
        assert row[0].startswith("scrypt$"), row[0][:20]
        sessions = web["conn"].execute(
            "SELECT token_hash FROM identity_sessions LIMIT 5"
        ).fetchall()
        assert sessions
        for (stored,) in sessions:
            assert len(stored) == 64 and re.fullmatch(r"[0-9a-f]{64}", stored), stored


# -- the packaged plugin cannot connect anonymously ----------------------
class TestThePackagedConnectorShipsNoCredential:
    def test_the_shipped_declaration_carries_no_bearer_and_no_password(self):
        declaration = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
        servers = declaration["mcpServers"]
        assert set(servers) == {"cubi-gateway"}, sorted(servers)
        for name, row in servers.items():
            assert row.get("env", {}) == {}, f"{name} ships an environment"
            for key in ("headers", "oauth"):
                assert key not in row, f"{name} ships {key}"
            text = json.dumps(row)
            assert "credential" not in text.lower()

    def test_the_stdio_connector_refuses_work_until_the_account_proves_itself(
        self, tmp_path, monkeypatch
    ):
        """``env: {}`` means the launched connector starts with no credential at all.

        Booted the way ``main`` boots it — with the two lazy factories, so nothing is composed
        until a request needs it — against a store of its own: the handshake and ``ping`` answer,
        and every method that could read or write CUBI data refuses until a credential arrives.
        Handing the server the same objects the CLI hands ``run_mcp_server`` is what makes this
        the shipped path rather than a likeness of it.
        """

        from construction_pm import mcp_server_cli
        from construction_pm.mcp_server import MCPServer

        captured: dict[str, object] = {}

        def _capture(connector, config=None, **kwargs):
            captured["connector"] = connector
            captured["config"] = config
            captured.update(kwargs)

        monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
        monkeypatch.setenv("CUBI_MCP_DB", str(tmp_path / "cubi-mcp.db"))
        monkeypatch.delenv("CUBI_MCP_CREDENTIAL", raising=False)
        monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
        mcp_server_cli.main()

        server = MCPServer(
            connector=captured["connector"],
            identity_connector=captured.get("identity_connector"),
            config=captured["config"],
        )
        assert server.config.credential in (None, ""), "the shipped row provisioned a bearer"
        assert server.authenticator is not None or captured.get("identity_connector"), (
            "the connector was booted without a way to resolve an account"
        )
        answer = server.handle_request(
            {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}}
        )
        assert answer["result"]["serverInfo"]["name"] == "cubi-gateway"
        for method, params in (
            ("tools/list", {}),
            ("tools/call", {"name": "form_create", "arguments": _create_args("x")}),
            ("cubi/project_select", {"project_id": "project-1"}),
        ):
            refused = server.handle_request(
                {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
            )
            assert refused["error"]["message"].startswith("MCP_AUTH"), (method, refused["error"])
        # ``auth/status`` is the one protected method that reports rather than refuses, and with no
        # credential it must say so without disclosing who the deployment would have been.
        status = server.handle_request(
            {"jsonrpc": "2.0", "id": 5, "method": "auth/status", "params": {}}
        )["result"]
        assert status == {"authenticated": False}, status
        # ``ping`` and the handshake stay free of identity, which is why this refusal is about the
        # data surface and not a server that never came up.
        assert server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "ping", "params": {}}
        )["result"] == {}
        for params in (
            {"username": "", "password": ""},
            {"username": "   ", "password": "   "},
            {"username": "hasan"},
            {"username": None, "password": PASSWORD},
            {"username": "hasan", "password": None},
        ):
            refused = server.handle_request(
                {"jsonrpc": "2.0", "id": 3, "method": "auth/login", "params": params}
            )
            assert refused["error"]["code"] == -32602, (params, refused)
            assert refused["error"]["message"] == "Username and password are required"
        # A well-formed guess is answered by the account, not by the connector: an empty store has
        # nobody in it, and the refusal says "credentials" rather than handing back a session.
        unknown = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "auth/login",
                "params": {"username": "hasan@cubi.test", "password": PASSWORD},
            }
        )
        assert "MCP_AUTHENTICATION_FAILED" in json.dumps(unknown), unknown
        assert "token" not in json.dumps(unknown), unknown
