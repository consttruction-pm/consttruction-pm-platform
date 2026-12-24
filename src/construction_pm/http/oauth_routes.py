"""WSGI route family for the CUBI OAuth 2.1 authorization server.

Owner decision 1 makes CUBI the identity and permission authority for the Qoder
connection, and §9 requires the browser part of that flow to run on the CUBI
origin: the account owner signs in on the CUBI login page, sees which connector
is asking and for what, and only then does an authorization code leave. This
family is that boundary; every decision - PKCE, consent, expiry, revocation - is
the service's (:mod:`construction_pm.oauth_authorization`), not the transport's.

Like the other families mounted through ``extra_routes``, it answers only its own
paths and returns ``None`` for anything else, so mounting it cannot shadow an
existing lifecycle route. Two rules are enforced here because they belong to the
transport: state-changing browser calls (the consent decision, disconnecting a
connector, registering one as an administrator) carry the same ``X-CSRF-Token``
double-submit the rest of the product verifies, and an error page never reflects a
value back unescaped.

An error at the authorization endpoint is answered on the CUBI page rather than
redirected to the connector: a redirect target is produced only by a successful
authorization, so a crafted request can never turn this server into a courier for
an unregistered endpoint.
"""
from __future__ import annotations

import html
import json
from base64 import b64decode
from typing import Any, Mapping
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from ..identity_session import CSRF_HEADER_NAME, SESSION_COOKIE_NAME
from ..oauth_authorization import (
    ACCESS_TOKEN_PREFIX,
    ADMIN_REGISTRATION_ENDPOINT,
    AUTHORIZATION_ENDPOINT,
    CONNECTIONS_ENDPOINT,
    GRANTS_ENDPOINT,
    INTROSPECTION_ENDPOINT,
    ISSUER_PATH,
    REFRESH_TOKEN_PREFIX,
    REGISTRATION_ENDPOINT,
    REVOCATION_ENDPOINT,
    SCOPE_DESCRIPTIONS_EN,
    TOKEN_ENDPOINT,
    OAuthAuthorizationService,
    OAuthError,
)


_OWNED_PATHS = frozenset(
    {
        ISSUER_PATH,
        AUTHORIZATION_ENDPOINT,
        TOKEN_ENDPOINT,
        INTROSPECTION_ENDPOINT,
        REVOCATION_ENDPOINT,
        REGISTRATION_ENDPOINT,
        ADMIN_REGISTRATION_ENDPOINT,
        CONNECTIONS_ENDPOINT,
        GRANTS_ENDPOINT,
    }
)

# Only the code may ever appear in a redirect. A bearer, a refresh token or a
# client secret that found its way into a response is a defect, so the transport
# refuses to send one instead of trusting the caller to have checked.
_NEVER_REDIRECT = (ACCESS_TOKEN_PREFIX, REFRESH_TOKEN_PREFIX)

_JSON_HEADERS = {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}
_HTML_HEADERS = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
_MAX_FIELD_CHARS = 512


def _clean(value: object) -> str:
    if isinstance(value, str):
        return value.strip()[:_MAX_FIELD_CHARS]
    if isinstance(value, (list, tuple)) and value:
        return _clean(value[0])
    return ""


class OAuthHttpRoutes:
    """The §9 authorization surface, mounted beside the existing API families."""

    def __init__(
        self,
        *,
        service: OAuthAuthorizationService,
        identity: Any,
        allow_dynamic_registration: bool = False,
        login_path: str = "/login",
    ) -> None:
        if service is None or identity is None:
            raise ValueError("OAUTH_DEPENDENCY_MISSING")
        self._service = service
        self._identity = identity
        self._allow_dynamic_registration = bool(allow_dynamic_registration)
        self._login_path = login_path

    def owns(self, path: str) -> bool:
        """Whether this request belongs to the authorization server namespace."""

        return urlsplit(path).path in _OWNED_PATHS

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Answer one authorization-server request, or ``None`` for a foreign path."""

        route = urlsplit(path).path
        if route not in _OWNED_PATHS:
            return None
        method = str(method or "").upper()
        cookie_values = dict(cookies or {})
        request_headers = {
            str(key).lower(): str(value) for key, value in (headers or {}).items()
        }
        session_token = cookie_values.get(SESSION_COOKIE_NAME, "")
        params, decode_error = _request_params(method, path, body, request_headers)
        if decode_error is not None:
            return _json(400, {"error": "invalid_request", "error_description": decode_error})
        try:
            if route == ISSUER_PATH:
                return self._metadata(method)
            if route == AUTHORIZATION_ENDPOINT:
                return self._authorization(method, session_token, params, request_headers)
            if route == TOKEN_ENDPOINT:
                return self._token(method, params, request_headers)
            if route == REVOCATION_ENDPOINT:
                return self._revoke(method, params, request_headers, session_token)
            if route == INTROSPECTION_ENDPOINT:
                return self._introspect(method, params, request_headers)
            if route == REGISTRATION_ENDPOINT:
                return self._register(method, params, request_headers)
            if route == ADMIN_REGISTRATION_ENDPOINT:
                return self._admin_register(
                    method, session_token, params, request_headers, body
                )
            if route == CONNECTIONS_ENDPOINT:
                return self._connections(method, session_token)
            return self._grants(method, session_token, params, request_headers)
        except OAuthError as error:
            return _json(error.status, error.to_body())
        except Exception:  # noqa: BLE001 - an auth surface never echoes internals
            return _json(500, {"error": "server_error"})

    # -- discovery ----------------------------------------------------------
    def _metadata(self, method: str) -> tuple[int, dict[str, str], bytes]:
        if method != "GET":
            return _method_not_allowed("GET")
        # One field answers both the document and the POST: the same
        # ``self._allow_dynamic_registration`` that makes ``_register`` refuse is what
        # decides whether the document names the endpoint at all. Kept as one owner so
        # the discovery answer and the transport answer cannot drift apart.
        return _json(
            200,
            self._service.metadata(
                allow_dynamic_registration=self._allow_dynamic_registration
            ),
        )

    # -- authorization ------------------------------------------------------
    def _authorization(
        self,
        method: str,
        session_token: str,
        params: dict[str, str],
        headers: Mapping[str, str],
    ) -> tuple[int, dict[str, str], bytes]:
        if method not in {"GET", "POST"}:
            return _method_not_allowed("GET, POST")
        if method == "POST" and not self._csrf_ok(session_token, params, headers):
            return _json(
                403,
                {
                    "error": "invalid_request",
                    "error_description": "A valid CUBI CSRF token is required",
                },
            )
        try:
            outcome = self._service.authorize(
                session_token=session_token or None,
                client_id=params.get("client_id"),
                redirect_uri=params.get("redirect_uri"),
                response_type=params.get("response_type"),
                scope=params.get("scope"),
                state=params.get("state"),
                code_challenge=params.get("code_challenge"),
                code_challenge_method=params.get("code_challenge_method"),
                consent=params.get("consent") or None,
            )
        except OAuthError as error:
            if error.code == "login_required":
                return self._sign_in_first(params)
            return _page(
                error.status,
                "CUBI could not connect this application",
                # The code travels alongside the reason so a support trace names the
                # refusal exactly; it is one of this server's own fixed codes.
                "<p>The connection request was refused: %s.</p><p><code>%s</code></p>"
                % (html.escape(_human(error)), html.escape(error.code)),
            )
        if outcome.redirect_url is not None:
            if any(secret in outcome.redirect_url for secret in _NEVER_REDIRECT):
                return _json(500, {"error": "server_error"})
            return 302, {"Location": outcome.redirect_url, **_JSON_HEADERS}, b""
        if outcome.consent is None:
            return _json(500, {"error": "server_error"})
        return _page(*_consent_document(outcome.consent, self._identity, session_token))

    def _sign_in_first(
        self, params: dict[str, str]
    ) -> tuple[int, dict[str, str], bytes]:
        """Send the browser to the CUBI login page with the request attached.

        Only this server's own authorization path is ever offered as ``next``, so
        the redirect cannot be aimed at a foreign host.
        """

        forward = {
            name: params[name]
            for name in (
                "client_id",
                "redirect_uri",
                "response_type",
                "scope",
                "state",
                "code_challenge",
                "code_challenge_method",
            )
            if params.get(name)
        }
        target = f"{AUTHORIZATION_ENDPOINT}?{urlencode(forward)}" if forward else AUTHORIZATION_ENDPOINT
        return (
            302,
            {"Location": f"{self._login_path}?{quote('next')}={quote(target, safe='')}", **_JSON_HEADERS},
            b"",
        )

    def _csrf_ok(
        self, session_token: str, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> bool:
        if not session_token:
            return False
        candidate = params.get("csrf_token") or headers.get(CSRF_HEADER_NAME.lower())
        try:
            return bool(self._identity.verify_csrf(session_token, candidate))
        except Exception:  # noqa: BLE001 - a broken CSRF check is a refusal, never a pass
            return False

    # -- token ------------------------------------------------------------
    def _token(
        self, method: str, params: dict[str, str], headers: Mapping[str, str]
    ) -> tuple[int, dict[str, str], bytes]:
        if method != "POST":
            return _method_not_allowed("POST")
        client_id, client_secret = self._client_credential(params, headers)
        grant_type = params.get("grant_type", "")
        if grant_type == "authorization_code":
            tokens = self._service.exchange_code(
                client_id=client_id,
                code=params.get("code"),
                redirect_uri=params.get("redirect_uri"),
                code_verifier=params.get("code_verifier"),
                client_secret=client_secret,
            )
            return _json(200, tokens.to_body(), {"Pragma": "no-cache"})
        if grant_type == "refresh_token":
            tokens = self._service.refresh(
                client_id=client_id,
                refresh_token=params.get("refresh_token"),
                scope=params.get("scope") or None,
                client_secret=client_secret,
            )
            return _json(200, tokens.to_body(), {"Pragma": "no-cache"})
        raise OAuthError(
            "unsupported_grant_type", description="Only authorization_code and refresh_token"
        )

    def _client_credential(
        self, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> tuple[str, str | None]:
        """Read ``client_id``/secret from the body, or from HTTP basic."""

        client_id = params.get("client_id", "")
        secret = params.get("client_secret") or None
        encoded = headers.get("authorization", "")
        if not secret and encoded.lower().startswith("basic "):
            try:
                decoded = b64decode(encoded[6:].strip(), validate=True).decode("utf-8")
            except Exception:  # noqa: BLE001 - a malformed header is simply no credential
                return client_id, None
            user, _, password = decoded.partition(":")
            if user and (client_id in ("", user)):
                client_id, secret = user, (password or None)
        return client_id, secret

    # -- revocation and introspection -------------------------------------
    def _revoke(
        self,
        method: str,
        params: dict[str, str],
        headers: Mapping[str, str],
        session_token: str,
    ) -> tuple[int, dict[str, str], bytes]:
        if method != "POST":
            return _method_not_allowed("POST")
        client_id, client_secret = self._client_credential(params, headers)
        if not client_id:
            # The revocation is being made on the strength of the session cookie, so
            # it is a browser call and carries the browser proof. Without this, a
            # foreign page could post a form here with the owner's cookie attached and
            # cut their connection - the hosted transport gate deliberately does not
            # run on this namespace, because the same gate would refuse a native
            # connector's code exchange.
            if not self._csrf_ok(session_token, params, headers):
                return _json(
                    403,
                    {
                        "error": "invalid_request",
                        "error_description": "A valid CUBI CSRF token is required",
                    },
                )
        report = self._service.revoke(
            client_id=client_id or None,
            token=params.get("token"),
            client_secret=client_secret,
            session_token=session_token or None,
        )
        return _json(200, report)

    def _introspect(
        self, method: str, params: dict[str, str], headers: Mapping[str, str]
    ) -> tuple[int, dict[str, str], bytes]:
        if method != "POST":
            return _method_not_allowed("POST")
        client_id, client_secret = self._client_credential(params, headers)
        return _json(200, self._service.introspect(
            client_id=client_id, token=params.get("token"), client_secret=client_secret
        ))

    # -- registration -----------------------------------------------------
    def _register(
        self, method: str, params: dict[str, str], headers: Mapping[str, str]
    ) -> tuple[int, dict[str, str], bytes]:
        if method != "POST":
            return _method_not_allowed("POST")
        if not self._allow_dynamic_registration:
            # §12: an open registration endpoint hands any caller a connector
            # identity. It stays closed until the platform decides to operate one.
            return _json(
                403,
                {
                    "error": "invalid_client",
                    "error_description": (
                        "Dynamic registration is disabled; register the connector as an "
                        "administrator"
                    ),
                },
            )
        raw_uris = params.get("redirect_uris") or ""
        uris = [part for part in raw_uris.replace(",", " ").split() if part]
        client, secret = self._service.register_client(
            client_name=params.get("client_name", ""),
            redirect_uris=uris,
            scopes=params.get("scope") or None,
        )
        body: dict[str, Any] = {
            "client_id": client.client_id,
            "client_name": client.client_name,
            "redirect_uris": list(client.redirect_uris),
            "grant_types": list(client.grant_types),
            "scope": " ".join(client.scopes),
            "token_endpoint_auth_method": client.token_endpoint_auth_method,
        }
        if secret:
            body["client_secret"] = secret
        return _json(201, body)

    def _admin_register(
        self,
        method: str,
        session_token: str,
        params: dict[str, str],
        headers: Mapping[str, str],
        raw_body: bytes,
    ) -> tuple[int, dict[str, str], bytes]:
        """Register a fixed connector client as the platform owner (§12, path "ج").

        The policy - which roles, which redirect URIs, public or confidential - is the
        service's, in ``register_operator_client``. What lives here is only what the
        transport has to add: this route answers to a browser session rather than to a
        connector, and the ``/api/oauth/`` namespace skips the edge browser-Origin gate
        (``deployment/production_web.py``) because a native connector posts a code
        exchange with no Origin at all. With that gate skipped, the double-submit CSRF
        token is the only thing standing between a logged-in owner and another site's
        form, so it is required before anything is written.

        The 401 is answered here rather than left to the service's session check so that
        an operator whose tab has expired sees "sign in" instead of a refusal that reads
        like a permissions problem; the service still checks the session and the role.
        """

        if method != "POST":
            return _method_not_allowed("POST")
        if not session_token:
            return _json(
                401,
                {
                    "error": "login_required",
                    "error_description": "A signed-in CUBI session is required",
                },
            )
        if not self._csrf_ok(session_token, params, headers):
            return _json(
                403,
                {
                    "error": "invalid_request",
                    "error_description": "A valid CUBI CSRF token is required",
                },
            )
        client = self._service.register_operator_client(
            session_token=session_token,
            client_name=params.get("client_name", ""),
            redirect_uris=_redirect_uri_list(raw_body, headers, params),
            client_id=params.get("client_id") or None,
            scopes=params.get("scope") or None,
        )
        # The field set is the dynamic registration's, minus the secret and never with
        # one: the service refuses to mint a secret here, and the response is shaped so
        # that a future change to ``register_client`` cannot leak one through this route
        # by accident.
        return _json(201, {
            "client_id": client.client_id,
            "client_name": client.client_name,
            "redirect_uris": list(client.redirect_uris),
            "grant_types": list(client.grant_types),
            "scope": " ".join(client.scopes),
            "token_endpoint_auth_method": client.token_endpoint_auth_method,
        })

    # -- the account owner's own surface ----------------------------------
    def _connections(
        self, method: str, session_token: str
    ) -> tuple[int, dict[str, str], bytes]:
        if method != "GET":
            return _method_not_allowed("GET")
        listed = self._service.connected_clients(session_token=session_token or None)
        return _json(200, {"connections": [dict(row) for row in listed]})

    def _grants(
        self,
        method: str,
        session_token: str,
        params: dict[str, str],
        headers: Mapping[str, str],
    ) -> tuple[int, dict[str, str], bytes]:
        if method != "DELETE":
            return _method_not_allowed("DELETE")
        if not self._csrf_ok(session_token, params, headers):
            return _json(
                403,
                {
                    "error": "invalid_request",
                    "error_description": "A valid CUBI CSRF token is required",
                },
            )
        report = self._service.drop_consent(
            session_token=session_token or None, client_id=params.get("client_id")
        )
        return _json(200, report)


def _request_params(
    method: str, path: str, body: bytes, headers: Mapping[str, str]
) -> tuple[dict[str, str], str | None]:
    """Flatten query or form/JSON input into one string map.

    A repeated key keeps its first value: none of these fields is ever a list, and
    taking the last would let an attacker append a parameter to a crafted link.
    """

    query = urlsplit(path).query
    pairs = parse_qs(query, keep_blank_values=True) if query else {}
    if method == "GET" or not body:
        return {name: _clean(values) for name, values in pairs.items()}, None
    content_type = headers.get("content-type", "")
    if "application/json" in content_type.lower():
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return {}, "Request body is not valid JSON"
        if not isinstance(payload, dict):
            return {}, "Request body is not a JSON object"
        merged = {name: _clean(value) for name, value in payload.items()}
        for name, values in pairs.items():
            merged.setdefault(name, _clean(values))
        return merged, None
    try:
        form = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    except UnicodeDecodeError:
        return {}, "Request body is not valid text"
    merged = {name: _clean(values) for name, values in form.items()}
    for name, values in pairs.items():
        merged.setdefault(name, _clean(values))
    return merged, None


def _redirect_uri_list(
    raw_body: bytes, headers: Mapping[str, str], params: Mapping[str, str]
) -> tuple[str, ...]:
    """Every ``redirect_uris`` entry the caller actually sent, in order, deduplicated.

    ``_request_params`` flattens a JSON array to its first element because no other
    endpoint in this family reads a list. The operator registration is the exception:
    an allowlist is only a guarantee if the second URI in the array is looked at before
    a client is minted, so the body is read once more here instead of trusting the
    flattened map. A malformed body cannot reach this helper - ``_request_params``
    already answered it with ``invalid_request``.
    """

    content_type = headers.get("content-type", "")
    if raw_body and "application/json" in content_type.lower():
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            # Unreachable in practice: ``_request_params`` answered the same bad body
            # with ``invalid_request`` before this handler ran.
            return _split_uris(params.get("redirect_uris") or "")
        if isinstance(payload, dict) and isinstance(
            payload.get("redirect_uris"), (list, tuple)
        ):
            sent = [str(value).strip() for value in payload["redirect_uris"]]
            return tuple(dict.fromkeys(value for value in sent if value))
    return _split_uris(params.get("redirect_uris") or "")


def _split_uris(raw: str) -> tuple[str, ...]:
    """The comma/space-delimited reading of the field, as ``_register`` also accepts."""

    return tuple(dict.fromkeys(part for part in raw.replace(",", " ").split() if part))


def _json(
    status: int, payload: Mapping[str, object], extra: Mapping[str, str] | None = None
) -> tuple[int, dict[str, str], bytes]:
    headers = dict(_JSON_HEADERS)
    headers.update(extra or {})
    return status, headers, json.dumps(
        dict(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _method_not_allowed(allowed: str) -> tuple[int, dict[str, str], bytes]:
    return 405, {**_JSON_HEADERS, "Allow": allowed}, json.dumps(
        {"error": "invalid_request", "error_description": f"Use {allowed}"},
        separators=(",", ":"),
    ).encode("utf-8")


def _page(
    status: int, title: str, message: str, *, extra: Mapping[str, str] | None = None
) -> tuple[int, dict[str, str], bytes]:
    headers = dict(_HTML_HEADERS)
    headers.update(extra or {})
    return status, headers, _document(title, message).encode("utf-8")


def _document(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{html.escape(title)} - CUBI</title></head><body>"
        f"<main><h1>{html.escape(title)}</h1>{body}</main></body></html>"
    )


def _human(error: OAuthError) -> str:
    return error.description or error.code


def _consent_document(
    request: Any, identity: Any, session_token: str
) -> tuple[int, str, str]:
    """Render the §9 step-5 confirmation: who is asking, for what, and the choice."""

    scope_lines = "".join(
        "<li>%s</li>" % html.escape(SCOPE_DESCRIPTIONS_EN.get(name, name))
        for name in request.scopes
    )
    hidden = "".join(
        f"<input type=\"hidden\" name=\"{html.escape(name)}\" "
        f"value=\"{html.escape(str(value))}\">"
        for name, value in (
            ("client_id", request.client.client_id),
            ("redirect_uri", request.redirect_uri),
            ("response_type", "code"),
            ("scope", " ".join(request.scopes)),
            ("state", request.state or ""),
            ("code_challenge", request.code_challenge),
            ("code_challenge_method", request.code_challenge_method),
        )
    )
    csrf = html.escape(str(identity.csrf_for(session_token)))
    body = (
        "<p><strong>%s</strong> is asking CUBI for permission to:</p><ul>%s</ul>"
        "<p>It will act as your account (<code>%s</code>) and only within the "
        "projects and permissions you already hold. CUBI checks every call again "
        "on the server, so a revoked membership stops working on the next request.</p>"
        "<form method=\"post\" action=\"%s\">%s"
        "<input type=\"hidden\" name=\"csrf_token\" value=\"%s\">"
        "<p><button type=\"submit\" name=\"consent\" value=\"allow\">Connect</button> "
        "<button type=\"submit\" name=\"consent\" value=\"deny\">Cancel</button></p>"
        "</form>" % (
            html.escape(request.client.client_name),
            scope_lines,
            html.escape(request.user.user_id),
            AUTHORIZATION_ENDPOINT,
            hidden,
            csrf,
        )
    )
    return 200, "Confirm the CUBI connection", body


def build_oauth_routes(
    *,
    service: OAuthAuthorizationService | None,
    identity: Any,
    allow_dynamic_registration: bool = False,
    login_path: str = "/login",
) -> OAuthHttpRoutes | None:
    """Build the family, or ``None`` fail-closed when the service is absent.

    A deployment without an identity service gets no authorization surface at all
    rather than one that answers 401 on every path.
    """

    if service is None or identity is None:
        return None
    return OAuthHttpRoutes(
        service=service,
        identity=identity,
        allow_dynamic_registration=allow_dynamic_registration,
        login_path=login_path,
    )


__all__ = ["OAuthHttpRoutes", "build_oauth_routes"]
