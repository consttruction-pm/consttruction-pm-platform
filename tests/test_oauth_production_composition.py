"""The authorization server must arrive through the production composition.

``tests/test_oauth_production_web.py`` drives the hosted boundary with a family the
test mounts itself. That leaves the one seam §9 actually ships through untested:
``build_project_lifecycle_wsgi_app`` has to mount the family when the deployment
hands it an identity service and a grant service, and must mount nothing when it
does not. Half-wired, the deployed Preview answers ``ROUTE_NOT_FOUND`` on
``/api/oauth/authorize`` while the plugin still advertises a CUBI connection - the
exact shape the administration composition tests exist to prevent for other
surfaces.

The dynamic-registration switch is pinned here too, because it is read from the
environment at composition time: an accidental ``1`` in a deployment would turn the
closed §12 endpoint into an open one.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from io import BytesIO

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.oauth_authorization import (
    OAUTH_SCOPES,
    OAuthAuthorizationService,
)
from construction_pm.oauth_store import SQLiteOAuthStore
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)

ORIGIN = "https://cubi.test"
PASSWORD = "correct-horse-battery"
CLIENT_ID = "qoder-desktop-client"
REDIRECT_URI = "http://127.0.0.1:53124/callback"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


class _Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class _Projects:
    def list_for_user(self, tenant_id, user_id):
        return (ProjectSummary("p1", tenant_id, "Dam", 9),)

    def get_for_user(self, tenant_id, project_id, user_id):
        return ProjectSummary(project_id, tenant_id, "Dam", 9)


class _EmptyRegistry:
    def resolve(self, reference):
        raise KeyError(reference)


def _world(connection: sqlite3.Connection):
    identity_store = SQLiteIdentityStore(connection)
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
    identity = IdentityService(identity_store, csrf_secret="c" * 40, now=lambda: NOW)
    grants = SQLiteOAuthStore(connection)
    grants.initialize()
    service = OAuthAuthorizationService(grants, identity, issuer=ORIGIN, clock=lambda: NOW)
    service.register_client(
        client_name="Qoder Desktop",
        redirect_uris=[REDIRECT_URI],
        scopes=OAUTH_SCOPES,
        client_id=CLIENT_ID,
    )
    return identity, service, grants


def _app(
    connection: sqlite3.Connection,
    *,
    with_oauth: bool,
    environment: dict[str, str] | None = None,
):
    identity, service, grants = _world(connection)
    session = AuthenticatedSession(
        "s1", "u-1", "t-1", frozenset({"planner"}), NOW
    )
    kwargs: dict[str, object] = {}
    if with_oauth:
        kwargs["identity_service"] = identity
        kwargs["oauth_service"] = service
    return (
        build_project_lifecycle_wsgi_app(
            lifecycle_api=ProjectLifecycleAPI(
                ProjectLifecycleService(
                    _Sessions(session), _Projects(), default_project_policy()
                )
            ),
            snapshot_repository=SQLiteScheduleInputSnapshotRepository(connection),
            calendar_registry_factory=lambda: _EmptyRegistry(),
            calculation_context_repository=SQLiteCalculationContextRepository(connection),
            authorization_policy=default_project_policy(),
            clock=type("Clock", (), {"now": lambda self: NOW})(),
            environment={} if environment is None else environment,
            **kwargs,
        ),
        service,
        grants,
    )


def _request(app, method: str, path: str, *, query: str = "", body: bytes = b""):
    captured: dict[str, object] = {}

    def start_response(status, headers) -> None:
        captured["status"] = status
        captured["headers"] = dict(headers)

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/x-www-form-urlencoded",
        "wsgi.input": BytesIO(body),
        "HTTP_COOKIE": "",
    }
    chunks = b"".join(app(environ, start_response))
    status = int(str(captured["status"]).split(" ", 1)[0])
    headers = {str(k): str(v) for k, v in captured["headers"].items()}
    text = chunks.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    return status, headers, text, parsed


def test_the_composed_app_serves_the_authorization_server(tmp_path) -> None:
    connection = sqlite3.connect(tmp_path / "oauth.sqlite3")
    app, _service, _grants = _app(connection, with_oauth=True)

    status, _, _, body = _request(
        app, "GET", "/.well-known/oauth-authorization-server"
    )
    assert status == 200, body
    assert body["issuer"] == ORIGIN

    # The authorization request is a query string, and the composed app must hand it
    # to the family rather than answer it from the router.
    status, headers, _, _ = _request(
        app,
        "GET",
        "/api/oauth/authorize",
        query=(
            "response_type=code&client_id=" + CLIENT_ID
            + "&redirect_uri=" + REDIRECT_URI
            + "&scope=cubi.identity&state=s&code_challenge=E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
            "&code_challenge_method=S256"
        ),
    )
    assert status == 302, headers
    assert headers["Location"].startswith("/login?next=")

    # The grant endpoint answers with OAuth vocabulary, which the lifecycle router
    # never produces: the family is in front of it, not shadowed by it.
    status, _, _, body = _request(app, "POST", "/api/oauth/token")
    assert status == 400, (status, body)
    assert body["error"] == "unsupported_grant_type", body


def test_a_composition_without_the_services_mounts_nothing(tmp_path) -> None:
    connection = sqlite3.connect(tmp_path / "oauth-off.sqlite3")
    app, _service, _grants = _app(connection, with_oauth=False)

    # Nothing of the authorization server survives. Both paths fall through to the
    # lifecycle router, which answers with its own error envelope (``code``, never the
    # OAuth ``error`` member), so an unwired deployment cannot be mistaken for a live
    # authorization server - and cannot be confused with one by a connector either.
    for method, path in (
        ("GET", "/.well-known/oauth-authorization-server"),
        ("POST", "/api/oauth/token"),
    ):
        status, _, _, body = _request(app, method, path)
        assert status == 401, (path, status, body)
        assert body["code"] == "SESSION_REQUIRED", (path, body)
        assert "error" not in body, (path, body)


def test_dynamic_registration_stays_closed_unless_the_environment_opens_it(tmp_path) -> None:
    connection = sqlite3.connect(tmp_path / "oauth-reg.sqlite3")
    app, _service, _grants = _app(connection, with_oauth=True)

    status, _, _, body = _request(
        app,
        "POST",
        "/api/oauth/register",
        body=b"client_name=Anybody&redirect_uris=http%3A%2F%2F127.0.0.1%3A9%2Fcb",
    )
    assert status == 403, body
    assert body["error"] == "invalid_client"
    assert "administrator" in body["error_description"]

    # The closed deployment must not advertise the route it refuses. One environment
    # variable answers both the document and the transport, so a connector cannot be
    # sent by discovery into a registration call that is guaranteed to fail.
    closed_status, _, _, closed_meta = _request(
        app, "GET", "/.well-known/oauth-authorization-server"
    )
    assert closed_status == 200, closed_meta
    assert "registration_endpoint" not in closed_meta, closed_meta

    opened, _service2, _grants2 = _app(
        sqlite3.connect(tmp_path / "oauth-reg-open.sqlite3"),
        with_oauth=True,
        environment={"CUBI_OAUTH_DYNAMIC_REGISTRATION": "true"},
    )
    status, _, _, body = _request(
        opened,
        "POST",
        "/api/oauth/register",
        body=b"client_name=Anybody&redirect_uris=http%3A%2F%2F127.0.0.1%3A9%2Fcb",
    )
    assert status == 201, body
    assert body["token_endpoint_auth_method"] == "none"

    open_status, _, _, open_meta = _request(
        opened, "GET", "/.well-known/oauth-authorization-server"
    )
    assert open_status == 200, open_meta
    assert open_meta["registration_endpoint"] == ORIGIN + "/api/oauth/register"
