"""WSGI-level tests for the production HTTP surface.

The inner API application is stubbed here: these tests are about the boundary
that the real deployment puts in front of it (login, logout, cookies, CSRF,
origin checks, the ``/app`` gate and static delivery). The full composed stack
against PostgreSQL is covered by the integration test.
"""

from __future__ import annotations

import io
import json
import sqlite3
from pathlib import Path
from wsgiref.util import setup_testing_defaults

import pytest

from construction_pm.deployment.production_web import (
    ProductionWebApp,
    StaticSite,
    _client_ip,
    _safe_next,
)
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)

ORIGIN = "https://cubi.example.test"
SECRET = "web-test-session-secret-0123456789abc"
PASSWORD = "correct horse battery staple"


class StubApi:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        # The projects this session's own register answers with. The ``/app``
        # gate reads it, so a test that wants an account with nothing to open
        # empties it rather than inventing a second stub.
        self.project_ids: tuple[str, ...] = ("p1",)

    def __call__(self, environ, start_response):
        self.calls.append((environ["REQUEST_METHOD"], environ["PATH_INFO"]))
        start_response(
            "200 OK",
            [
                ("Content-Type", "application/json"),
                ("Content-Length", "2"),
                ("X-Frame-Options", "DENY"),
            ],
        )
        session_id = environ.get("HTTP_COOKIE", "")
        payload = (
            {
                "projects": [{"project_id": pid} for pid in self.project_ids],
                "seen": "/api/projects",
            }
            if environ["PATH_INFO"] == "/api/projects"
            else {"ok": True, "seen": environ["PATH_INFO"]}
        )
        return [json.dumps(payload).encode()]


@pytest.fixture()
def site_root(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text("<!doctype html><title>CUBI</title>", encoding="utf-8")
    (tmp_path / "app.html").write_text("<!doctype html><title>CUBI Workspace</title>", encoding="utf-8")
    (tmp_path / "enterprise.html").write_text("<!doctype html><title>CUBI Enterprise Workbench</title>", encoding="utf-8")
    (tmp_path / "login.html").write_text("<!doctype html><title>CUBI Login</title>", encoding="utf-8")
    (tmp_path / "ai-workbench.html").write_text(
        '<!doctype html><div id="aiw-root"></div>', encoding="utf-8"
    )
    (tmp_path / "ai-workbench.css").write_text(".aiw-shell{}", encoding="utf-8")
    public = tmp_path / "public"
    public.mkdir()
    (public / "theme.css").write_text("body{}", encoding="utf-8")
    dist = tmp_path / "dist" / "web" / "src"
    dist.mkdir(parents=True)
    (dist / "main.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "dist" / "landing-entry.bundle.js").write_text("console.log(2)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not public", encoding="utf-8")
    return tmp_path


@pytest.fixture()
def identity() -> IdentityService:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    store = SQLiteIdentityStore(connection)
    store.initialize()
    store.upsert_user(
        IdentityUser(
            user_id="user-1",
            tenant_id="tenant-a",
            email="engineer@example.test",
            display_name="Engineer",
            roles=frozenset({"planner"}),
            password_hash=hash_password(PASSWORD),
        )
    )
    store.upsert_user(
        IdentityUser(
            user_id="user-owner",
            tenant_id="tenant-owner",
            email="owner@example.test",
            display_name="Owner",
            roles=frozenset({"global_admin"}),
            password_hash=hash_password(PASSWORD),
        )
    )
    return IdentityService(store, csrf_secret=SECRET)


@pytest.fixture()
def app(identity: IdentityService, site_root: Path) -> ProductionWebApp:
    return ProductionWebApp(
        api_app=StubApi(),
        identity=identity,
        site=StaticSite(site_root),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready", "components": []},
    )


def call(
    app,
    method: str,
    path: str,
    *,
    body: object | None = None,
    cookie: str = "",
    headers: dict[str, str] | None = None,
    origin: str | None = ORIGIN,
    query: str = "",
    scheme: str = "https",
) -> tuple[int, dict[str, list[str]], bytes]:
    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    environ["QUERY_STRING"] = query
    environ["wsgi.url_scheme"] = scheme
    if origin is not None:
        environ["HTTP_ORIGIN"] = origin
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(raw))
    environ["wsgi.input"] = io.BytesIO(raw)
    if body is not None:
        environ["CONTENT_TYPE"] = "application/json"
    environ["HTTP_COOKIE"] = cookie

    captured: dict[str, object] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = response_headers

    payload = b"".join(app(environ, start_response))
    headers_out: dict[str, list[str]] = {}
    for key, value in captured["headers"]:
        headers_out.setdefault(key.lower(), []).append(value)
    return int(str(captured["status"]).split()[0]), headers_out, payload


def login(app, email: str = "engineer@example.test", *, password: str = PASSWORD) -> tuple[str, str]:
    status, headers, body = call(
        app, "POST", "/api/session", body={"email": email, "password": password}
    )
    assert status == 200, body
    cookies = headers["set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf = next(value for value in cookies if value.startswith("cubi_csrf="))
    from urllib.parse import unquote

    return session.split(";", 1)[0], unquote(csrf.split(";", 1)[0].split("=", 1)[1])


def test_login_page_is_anonymous_and_not_cached(app):
    status, headers, body = call(app, "GET", "/login")
    assert status == 200
    assert headers["cache-control"] == ["no-store"]
    assert b"CUBI Login" in body


def test_app_without_session_redirects_to_login_and_keeps_target(app):
    status, headers, _ = call(app, "GET", "/app", query="project=preview-rps-01&view=live")
    assert status == 302
    location = headers["location"][0]
    assert location.startswith("/login?next=/app")
    assert "project%3Dpreview-rps-01" in location
    assert "view%3Dlive" in location
    assert headers["cache-control"] == ["no-store"]


def test_login_rejects_foreign_origin(app):
    status, _, body = call(
        app,
        "POST",
        "/api/session",
        body={"email": "engineer@example.test", "password": PASSWORD},
        origin="https://evil.example",
    )
    assert status == 403
    assert json.loads(body)["code"] == "ORIGIN_NOT_ALLOWED"


def test_login_rejects_missing_origin(app):
    status, _, _ = call(
        app,
        "POST",
        "/api/session",
        body={"email": "engineer@example.test", "password": PASSWORD},
        origin=None,
    )
    assert status == 403


def test_login_rejects_non_json_and_oversized_bodies(app):
    status, _, _ = call(app, "POST", "/api/session", body=None)
    assert status == 400

    environ_body = b"x" * (9 * 1024)
    status, _, _ = call(app, "POST", "/api/session", body=environ_body.decode("latin-1"))
    assert status == 400


def test_login_returns_generic_401_without_issuing_cookies(app):
    status, headers, body = call(
        app, "POST", "/api/session", body={"email": "engineer@example.test", "password": "wrong-password-1"}
    )
    assert status == 401
    assert json.loads(body) == {"code": "AUTHENTICATION_FAILED"}
    assert "set-cookie" not in headers


def test_login_sets_hardened_cookies_and_never_returns_the_token(app):
    status, headers, body = call(
        app, "POST", "/api/session", body={"email": "engineer@example.test", "password": PASSWORD}
    )
    assert status == 200
    cookies = headers["set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    for attribute in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/", "Max-Age="):
        assert attribute in session
    token = session.split(";", 1)[0].split("=", 1)[1]
    payload = json.loads(body)
    assert token not in body.decode()
    assert payload["user_id"] == "user-1"
    assert payload["tenant_id"] == "tenant-a"
    assert payload["roles"] == ["planner"]
    assert "token" not in payload


def test_engineering_shell_requires_a_server_authorized_project(app):
    cookie, _ = login(app)
    # A project this session cannot reach stays a bounce, with or without a view.
    for query in ("project=not-authorized&view=live", "project=not-authorized"):
        status, headers, _ = call(app, "GET", "/app", cookie=cookie, query=query)
        assert status == 303, query
        assert headers["location"] == ["/workbench/"], query


def test_engineering_shell_follows_the_session_project_register(app):
    """G57530-01 pp. 59 and 78 key project entry to the Project Access rows.

    Those rows are exactly what ``GET /api/projects`` answers with, and the
    workspace shell lists the same register, so an account that can reach a
    project through the API opens the same document - it does not need the
    platform owner role, which D-59 makes unassignable in the product.
    """

    cookie, _ = login(app)
    status, headers, body = call(app, "GET", "/app", cookie=cookie)
    assert status == 200
    assert b"CUBI Workspace" in body
    assert headers["cache-control"] == ["no-store"]
    # The register read is the authorization; nothing is served on the role.
    assert app.api_app.calls.count(("GET", "/api/projects")) == 1


def test_engineering_shell_bounces_an_account_with_no_project(app):
    # No authorized project means nothing to open: the account stays on the AI
    # Workbench, which is the page that explains its own empty state.
    app.api_app.project_ids = ()
    cookie, _ = login(app)
    status, headers, _ = call(app, "GET", "/app", cookie=cookie)
    assert status == 303
    assert headers["location"] == ["/workbench/"]

    status, headers, _ = call(
        app, "GET", "/app", cookie=cookie, query="project=p1&view=live"
    )
    assert status == 303
    assert headers["location"] == ["/workbench/"]

    # The platform owner still opens the picker before the first project exists.
    owner, _ = login(app, "owner@example.test")
    status, _, body = call(app, "GET", "/app", cookie=owner)
    assert status == 200
    assert b"CUBI Workspace" in body


def test_session_survives_across_requests_and_app_serves_shell(app):
    cookie, _ = login(app)
    status, headers, body = call(app, "GET", "/api/session", cookie=cookie)
    assert status == 200

    status, headers, body = call(app, "GET", "/app", cookie=cookie, query="project=p1&view=live")
    assert status == 200
    assert b"CUBI Workspace" in body
    assert headers["cache-control"] == ["no-store"]


def test_ai_workbench_document_is_gated_and_served_as_its_own_shell(app):
    status, headers, _ = call(
        app, "GET", "/ai-workbench", query="project=p1&lang=fa"
    )
    assert status == 302
    location = headers["location"][0]
    assert location.startswith("/login?next=")
    assert "ai-workbench" in location
    assert headers["cache-control"] == ["no-store"]

    cookie, _ = login(app)
    status, headers, body = call(
        app, "GET", "/ai-workbench", cookie=cookie, query="project=p1&lang=fa"
    )
    assert status == 200
    assert b'id="aiw-root"' in body
    assert b"CUBI Workspace" not in body
    assert headers["cache-control"] == ["no-store"]
    assert headers["content-type"] == ["text/html; charset=utf-8"]

    status, headers, body = call(app, "GET", "/ai-workbench.css", cookie=cookie)
    assert status == 200
    assert b".aiw-shell" in body


def test_login_page_sends_an_authenticated_user_to_the_personal_workbench(app):
    cookie, _ = login(app)
    for query in (
        "next=%2Fapp%3Fproject%3Dp1",
        "next=%2Fadmin",
        "next=%2Fcubi%2Fenterprise%2Fdashboard",
        "",
    ):
        status, headers, _ = call(app, "GET", "/login", cookie=cookie, query=query)
        assert status == 303, query
        # Every role, the tenant owner included, starts on the Workbench.
        assert headers["location"] == ["/workbench/"], query


def test_admin_document_requires_the_tenant_owner_role(app):
    # Anonymous: the sign-in page, with the admin document remembered.
    status, headers, _ = call(app, "GET", "/admin")
    assert status == 302
    assert headers["location"][0] == "/login?next=/admin"

    # A signed-in non-owner never receives the Global Administration document.
    cookie, _ = login(app)
    for path in ("/admin", "/admin/", "/admin/users"):
        status, headers, body = call(app, "GET", path, cookie=cookie)
        assert status == 303, path
        assert headers["location"] == ["/workbench/"], path
        assert b"CUBI Workspace" not in body
        assert headers["cache-control"] == ["no-store"]

    # The tenant owner is served the same shell the client boots into /admin.
    owner, _ = login(app, "owner@example.test")
    for path in ("/admin", "/admin/users"):
        status, headers, body = call(app, "GET", path, cookie=owner)
        assert status == 200, path
        assert b"CUBI Workspace" in body
        assert headers["cache-control"] == ["no-store"]



def test_login_page_sanitizes_open_redirect_targets(app):
    cookie, _ = login(app)
    for hostile in ("//evil.example/app", "https://evil.example/", "/\\evil", "/app\nX"):
        status, headers, _ = call(app, "GET", "/login", cookie=cookie, query=f"next={hostile}")
        if status == 303:
            # Unknown or hostile destinations never become Engineering.
            assert headers["location"][0] == "/workbench/"


def test_unsafe_api_requests_require_origin_and_csrf(app):
    cookie, csrf = login(app)

    status, _, body = call(app, "POST", "/api/projects/p1/open", cookie=cookie, origin=None)
    assert status == 403
    assert json.loads(body)["code"] == "CSRF_ORIGIN_MISMATCH"

    status, _, body = call(app, "POST", "/api/projects/p1/open", cookie=cookie, origin=ORIGIN)
    assert status == 403
    assert json.loads(body)["code"] == "CSRF_TOKEN_INVALID"

    status, _, _ = call(
        app,
        "POST",
        "/api/projects/p1/open",
        cookie=cookie,
        origin=ORIGIN,
        headers={"X-CSRF-Token": csrf},
    )
    assert status == 200


def test_unsafe_api_request_with_forged_session_cookie_is_rejected(app):
    status, _, body = call(
        app,
        "POST",
        "/api/projects/p1/open",
        cookie="cp_session=forged; cubi_csrf=forged",
        origin=ORIGIN,
        headers={"X-CSRF-Token": "forged"},
    )
    assert status == 403


def test_read_requests_do_not_require_csrf(app):
    cookie, _ = login(app)
    status, _, _ = call(app, "GET", "/api/projects", cookie=cookie)
    assert status == 200


def test_logout_requires_csrf_and_clears_cookies(app):
    cookie, csrf = login(app)
    status, _, _ = call(app, "DELETE", "/api/session", cookie=cookie, origin=ORIGIN)
    assert status == 403

    status, headers, _ = call(
        app, "DELETE", "/api/session", cookie=cookie, origin=ORIGIN, headers={"X-CSRF-Token": csrf}
    )
    assert status == 204
    cookies = headers["set-cookie"]
    assert any(value.startswith("cp_session=;") and "Max-Age=0" in value for value in cookies)
    assert any(value.startswith("cubi_csrf=;") and "Max-Age=0" in value for value in cookies)

    token = cookie.split("=", 1)[1]
    assert app.identity.resolve(token) is None
    status, _, _ = call(app, "GET", "/app", cookie=cookie)
    assert status == 302


def test_logout_without_a_session_still_clears_cookies(app):
    status, headers, _ = call(app, "DELETE", "/api/session", origin=ORIGIN)
    assert status == 204
    assert "set-cookie" in headers


def test_api_rewrite_path_is_restored_before_delegation(app):
    cookie, _ = login(app)
    status, _, body = call(
        app, "GET", "/api/index", cookie=cookie, query="__path=projects&x=1"
    )
    assert status == 200
    assert json.loads(body)["seen"] == "/api/projects"


def test_platform_header_fallback_restores_the_original_api_path(app):
    cookie, _ = login(app)
    status, _, body = call(
        app,
        "GET",
        "/api/index",
        cookie=cookie,
        headers={"X-Vercel-Original-Path": "/api/projects/p1"},
    )
    assert status == 200
    assert json.loads(body)["seen"] == "/api/projects/p1"


def test_health_endpoints_are_split(app):
    status, _, body = call(app, "GET", "/api/health/live")
    assert status == 200
    assert json.loads(body)["status"] == "ok"

    status, _, body = call(app, "GET", "/api/health/ready")
    assert status == 200
    assert json.loads(body)["status"] == "ready"


def test_readiness_failure_returns_503(site_root, identity):
    app = ProductionWebApp(
        api_app=StubApi(),
        identity=identity,
        site=StaticSite(site_root),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "not_ready"},
    )
    status, _, body = call(app, "GET", "/api/health/ready")
    assert status == 503
    assert json.loads(body)["status"] == "not_ready"


def test_static_assets_have_cache_headers_and_no_directory_listing(app):
    status, headers, body = call(app, "GET", "/theme.css", origin=None)
    assert status == 200
    assert headers["content-type"] == ["text/css; charset=utf-8"]
    assert body == b"body{}"

    status, headers, _ = call(app, "GET", "/dist/main.js", origin=None)
    assert status == 200
    assert "immutable" in headers["cache-control"][0]

    # The Vercel build flattens bundles into public/dist; the shell references
    # them as /dist/<name>.bundle.js.
    status, _, _ = call(app, "GET", "/dist/landing-entry.bundle.js", origin=None)
    assert status == 200

    status, _, _ = call(app, "GET", "/", origin=None)
    assert status == 200


def test_static_site_refuses_traversal_and_dotfiles(app, site_root):
    assert call(app, "GET", "/../secret.txt", origin=None)[0] == 404
    assert call(app, "GET", "/%2e%2e/secret.txt", origin=None)[0] == 404
    assert call(app, "GET", "/.git/config", origin=None)[0] == 404
    assert call(app, "GET", "/missing-file.js", origin=None)[0] == 404


def test_security_headers_and_hsts(app):
    status, headers, _ = call(app, "GET", "/login", scheme="https", origin=None)
    assert status == 200
    assert headers["x-content-type-options"] == ["nosniff"]
    assert headers["x-frame-options"] == ["DENY"]
    assert headers["referrer-policy"] == ["no-referrer"]
    assert headers["strict-transport-security"] == ["max-age=63072000; includeSubDomains"]


def test_unsupported_method_on_html_surface_is_405(app):
    status, _, body = call(app, "POST", "/login", origin=None)
    assert status == 405
    assert json.loads(body)["code"] == "METHOD_NOT_ALLOWED"


def test_unknown_api_route_goes_to_the_application_app(app):
    cookie, _ = login(app)
    status, _, _ = call(app, "GET", "/api/v2/workspace/control-room/read", cookie=cookie)
    assert status == 200


def test_plain_http_origins_are_only_accepted_on_loopback(site_root, identity):
    def build(origin: str) -> ProductionWebApp:
        return ProductionWebApp(
            api_app=StubApi(),
            identity=identity,
            site=StaticSite(site_root),
            public_origin=origin,
            secure_cookies=False,
            readiness=lambda: {"status": "ready"},
        )

    build("http://127.0.0.1:4180")
    build("http://localhost:4180")
    with pytest.raises(ValueError):
        build("http://cubi.example.test")
    with pytest.raises(ValueError):
        build("http://203.0.113.9")


def test_direct_catch_all_function_invocation_has_no_route(identity, site_root):
    stub = StubApi()
    app = ProductionWebApp(
        api_app=stub,
        identity=identity,
        site=StaticSite(site_root),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready"},
    )
    cookie, _ = login(app)
    status, _, body = call(app, "GET", "/api", cookie=cookie)
    assert status == 200
    assert json.loads(body)["seen"] == "/api/__cubi_root"


def test_client_ip_prefers_the_platform_single_value_header():
    environ = {
        "HTTP_X_REAL_IP": "203.0.113.5",
        "HTTP_X_FORWARDED_FOR": "198.51.100.9, 203.0.113.5",
    }
    assert _client_ip(environ) == "203.0.113.5"
    assert _client_ip({"HTTP_X_FORWARDED_FOR": "198.51.100.9, 203.0.113.5"}) == "198.51.100.9"
    assert _client_ip({"REMOTE_ADDR": "203.0.113.7"}) == "203.0.113.7"


def test_the_retired_enterprise_route_redirects_to_the_canonical_document(app):
    for path in ("/enterprise", "/enterprise/"):
        status, headers, _ = call(app, "GET", path, query="project=alpha&view=live")
        assert status == 308
        location = headers["location"][0]
        # The retired address must never serve, or redirect into, the
        # Engineering shell.
        assert location.startswith("/cubi/")
        assert "/app" not in location


def test_enterprise_documents_are_gated_by_the_session(app):
    status, headers, _ = call(app, "GET", "/cubi/enterprise/dashboard")
    assert status == 302
    assert headers["location"][0] == "/login?next=/cubi/enterprise/dashboard"

    # A requested deep link with a query survives the sign-in round trip
    # instead of being replaced by the bare Enterprise entry document.
    status, headers, _ = call(
        app, "GET", "/cubi/enterprise/tasks", query="project=alpha&status=open"
    )
    assert status == 302
    assert headers["location"][0] == (
        "/login?next=/cubi/enterprise/tasks%3Fproject%3Dalpha%26status%3Dopen"
    )


def test_enterprise_public_entry_pages_render_without_a_session(app):
    for path in ("/cubi/", "/cubi", "/cubi/login"):
        status, headers, body = call(app, "GET", path)
        assert status == 200, (path, body)
        assert headers["content-type"] == ["text/html; charset=utf-8"]
        assert headers["cache-control"] == ["no-store"]
        assert b"CUBI Enterprise Workbench" in body


def test_an_engineering_session_opens_the_enterprise_data_area(app):
    # CUBI-ARCH-ROLE-001: Enterprise is a reporting/view-only consumer of the
    # Engineering role model, so a Planner session opens its shell without a
    # separate enterprise_* grant. Record authorization stays server-side.
    cookie, _ = login(app)
    status, headers, body = call(app, "GET", "/cubi/enterprise/dashboard", cookie=cookie)
    assert status == 200
    assert b"CUBI Enterprise Workbench" in body

    # The session keeps working inside the Enterprise document itself: the
    # public entry page is a signed-in document, not Engineering.
    status, headers, body = call(app, "GET", "/cubi/login", cookie=cookie)
    assert status == 200
    assert headers["content-type"] == ["text/html; charset=utf-8"]
    assert headers["cache-control"] == ["no-store"]
    assert b"CUBI Enterprise Workbench" in body
    assert b"CUBI Workspace" not in body


def test_static_site_maps_the_enterprise_document_not_the_engineering_shell(site_root: Path):
    site = StaticSite(site_root)
    for path in ("/cubi", "/cubi/", "/cubi/enterprise/dashboard", "/enterprise", "/enterprise/"):
        assert site.resolve(path) == (site_root / "enterprise.html").resolve()


def test_safe_next_defaults_to_the_personal_workbench_and_preserves_real_deep_links():
    assert _safe_next(None) == "/workbench/"
    assert _safe_next("") == "/workbench/"
    assert _safe_next("/") == "/workbench/"
    assert _safe_next("/unknown") == "/workbench/"
    assert _safe_next("/workbench") == "/workbench"
    assert _safe_next("/workbench/") == "/workbench/"
    assert _safe_next("/cubi/enterprise/dashboard") == "/cubi/enterprise/dashboard"
    assert _safe_next("/app") == "/app?view=live"
    assert _safe_next("/app?view=live") == "/app?view=live"
    assert _safe_next("/app?project=alpha&view=live") == "/app?project=alpha&view=live"
    assert _safe_next("/app?view=live&next=//evil.test") == "/app?view=live"
    assert _safe_next("//evil.test/cubi/") == "/workbench/"
    assert _safe_next("https://evil.test/cubi/") == "/workbench/"
    assert _safe_next("/app?project=a/b") == "/app?view=live"
    # The AI Workbench keeps only its documented scope parameters.
    assert _safe_next("/ai-workbench") == "/ai-workbench"
    assert _safe_next("/ai-workbench?project=alpha&lang=fa") == (
        "/ai-workbench?lang=fa&project=alpha"
    )
    assert _safe_next("/ai-workbench?project=alpha&redirect=//evil.test") == "/ai-workbench"
    assert _safe_next("/ai-workbench?project=a/b") == "/ai-workbench"


def test_module_deep_link_without_session_redirects_to_login_and_keeps_target(app):
    for path in ("/app/activities/", "/app/wbs/", "/app/calendars/", "/app/activities"):
        status, headers, body = call(app, "GET", path)
        assert status == 302, (path, status, body)
        assert headers["location"][0] == "/login?next=" + path


def test_module_deep_link_with_session_serves_the_workspace_shell(app):
    session, _ = login(app)
    for path in ("/app/activities/", "/app/wbs/", "/app/calendars/", "/app/activities"):
        status, headers, body = call(app, "GET", path, cookie=session)
        assert status == 200, (path, status)
        assert headers["content-type"] == ["text/html; charset=utf-8"]
        assert b"CUBI Workspace" in body
        assert headers["cache-control"] == ["no-store"]


def test_app_shell_does_not_hijack_files_under_the_app_prefix(site_root):
    from construction_pm.deployment.production_web import StaticSite

    (site_root / "app").mkdir()
    (site_root / "app" / "theme.css").write_text("body{}", encoding="utf-8")
    site = StaticSite(site_root)
    assert site.resolve("/app/theme.css") == site_root / "app" / "theme.css"
    assert site.resolve("/app/activities/") == site_root / "app.html"


def _change_password(app, session, csrf, current, new):
    return call(
        app,
        "POST",
        "/api/account/password",
        body={"current_password": current, "new_password": new},
        cookie=session,
        headers={"X-CSRF-Token": csrf},
    )


def test_change_password_rehashes_revokes_old_sessions_and_keeps_the_caller(app):
    session, csrf = login(app)
    # Help's policy-on shape (ch.2 printed page 84 of 93): 8-20 characters with at
    # least one letter and one number. The pre-AUTH-001 value here was 30 characters
    # long, which is the rule this unit brought under the checkbox.
    new_password = "Rotated-2026-key"
    status, headers, body = _change_password(app, session, csrf, PASSWORD, new_password)
    assert status == 200, body
    cookies = headers["set-cookie"]
    rotated = next(value for value in cookies if value.startswith("cp_session="))
    rotated_session = rotated.split(";", 1)[0]
    assert rotated_session != session
    assert "httponly" in rotated.lower()

    # The old token is gone: it can no longer reach the workspace.
    status, _, _ = call(app, "GET", "/app", cookie=session)
    assert status == 302
    # The rotated token still works: it reaches the workspace document, where the
    # pre-rotation token does not even have a session to open.
    status, headers, body = call(app, "GET", "/app", cookie=rotated_session)
    assert status == 200, body
    assert b"CUBI Workspace" in body
    assert headers["cache-control"] == ["no-store"]
    # The old password no longer authenticates; the new one does.
    status, _, _ = call(
        app, "POST", "/api/session", body={"email": "engineer@example.test", "password": PASSWORD}
    )
    assert status == 401
    status, _, _ = call(
        app,
        "POST",
        "/api/session",
        body={"email": "engineer@example.test", "password": new_password},
    )
    assert status == 200


def test_change_password_rejects_the_wrong_current_password(app):
    session, csrf = login(app)
    status, _, body = _change_password(app, session, csrf, "wrong password", "another long passphrase 9")
    assert status == 403
    assert json.loads(body)["code"] == "CURRENT_PASSWORD_INVALID"
    status, _, _ = call(app, "POST", "/api/session", body={"email": "engineer@example.test", "password": PASSWORD})
    assert status == 200


def test_change_password_enforces_the_policy_and_csrf(app):
    session, csrf = login(app)
    status, _, body = _change_password(app, session, csrf, PASSWORD, "short")
    assert status == 400
    assert json.loads(body)["code"] == "PASSWORD_POLICY_TOO_SHORT"
    status, _, body = call(
        app,
        "POST",
        "/api/account/password",
        body={"current_password": PASSWORD, "new_password": "a long enough passphrase 7"},
        cookie=session,
    )
    assert status == 403
    assert json.loads(body)["code"] == "CSRF_TOKEN_INVALID"


def test_change_password_applies_helps_policy_on_rules(app):
    """Marked checkbox: 8-20 alphanumeric with at least one letter and one number."""
    session, csrf = login(app)
    cases = {
        "lettersonly": "PASSWORD_POLICY_NEEDS_DIGIT",
        "12345678": "PASSWORD_POLICY_NEEDS_ALPHA",
        "x" * 21: "PASSWORD_POLICY_TOO_LONG",
    }
    for new_password, code in cases.items():
        status, _, body = _change_password(app, session, csrf, PASSWORD, new_password)
        assert status == 400, (new_password, body)
        assert json.loads(body)["code"] == code, (new_password, body)
    # Every refusal above wrote nothing: the old credential still authenticates.
    status, _, _ = call(
        app, "POST", "/api/session",
        body={"email": "engineer@example.test", "password": PASSWORD},
    )
    assert status == 200
    # The lower bound of the same sentence is accepted at exactly eight characters.
    status, _, body = _change_password(app, session, csrf, PASSWORD, "abcd1234")
    assert status == 200, body


def test_change_password_refuses_a_mismatched_confirmation(app):
    """Help step 6 is a second entry, and a mismatch writes nothing (p. 83 of 93)."""
    session, csrf = login(app)
    status, _, body = call(
        app,
        "POST",
        "/api/account/password",
        body={
            "current_password": PASSWORD,
            "new_password": "Rotated-2026-key",
            "password_confirm": "Rotated-2026-keys",
        },
        cookie=session,
        headers={"X-CSRF-Token": csrf},
    )
    assert status == 400, body
    assert json.loads(body)["code"] == "PASSWORD_CONFIRM_MISMATCH"
    status, _, _ = call(
        app, "POST", "/api/session",
        body={"email": "engineer@example.test", "password": PASSWORD},
    )
    assert status == 200
    # The same request with the entry repeated is accepted, so the rule is the
    # agreement between the two fields and not a ban on short-but-valid values.
    status, _, body = call(
        app,
        "POST",
        "/api/account/password",
        body={
            "current_password": PASSWORD,
            "new_password": "Rotated-2026-key",
            "password_confirm": "Rotated-2026-key",
        },
        cookie=session,
        headers={"X-CSRF-Token": csrf},
    )
    assert status == 200, body


def test_change_password_reports_the_rejected_credential_as_unchanged(app):
    """Re-entering the live password is named, but the policy is judged first.

    The seeded credential is 28 characters long, which is outside the marked
    checkbox's band, so the first rotation reports the policy and only a
    policy-shaped value can reach the unchanged comparison.
    """
    session, csrf = login(app)
    status, _, body = _change_password(app, session, csrf, PASSWORD, PASSWORD)
    assert status == 400, body
    assert json.loads(body)["code"] == "PASSWORD_POLICY_TOO_LONG"
    rotated = "Rotated-2026-key"
    session, csrf = login(app, password=PASSWORD)
    status, _, body = _change_password(app, session, csrf, PASSWORD, rotated)
    assert status == 200, body
    session, csrf = login(app, password=rotated)
    status, _, body = _change_password(app, session, csrf, rotated, rotated)
    assert status == 400, body
    assert json.loads(body)["code"] == "PASSWORD_UNCHANGED"
    # The refusal left the live credential alone.
    session, csrf = login(app, password=rotated)
    assert session


def test_account_password_read_names_the_rule_the_change_uses(app):
    """The dialog shows the rule the server will apply, not one typed into the client."""
    session, csrf = login(app)
    status, headers, body = call(app, "GET", "/api/account/password", cookie=session)
    assert status == 200, body
    payload = json.loads(body)
    # No administration preferences row is wired in this fixture, so this is Help's
    # marked default (ch.14 printed page 72), and the read says so rather than
    # pretending a stored row answered it.
    assert payload["policy_enabled"] is True
    assert payload["source"] == "help_default_marked"
    assert payload["case_sensitive"] is True
    assert payload["confirm_required"] is True
    assert payload["limits"] == {
        "min_length": 8,
        "max_length": 20,
        "requires_letter": True,
        "requires_digit": True,
    }
    assert headers["cache-control"] == ["no-store"]
    # The read needs a session; an anonymous caller gets the named refusal.
    status, _, body = call(app, "GET", "/api/account/password")
    assert status == 401
    assert json.loads(body)["code"] == "SESSION_REQUIRED"


def test_cleared_policy_checkbox_widens_the_self_service_rule(site_root, identity):
    """The same endpoint judged by a cleared checkbox: Help's 1-20 band (p. 84 of 93).

    The Administration window writes its Password Policy per project, so this is
    the store-level proof of the flag's effect; the browser witness covers the
    marked default, which is the state the product ships in.
    """
    policy_off = ProductionWebApp(
        api_app=StubApi(),
        identity=identity,
        site=StaticSite(site_root),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready", "components": []},
        password_policy=lambda tenant_id: False,
    )
    session, csrf = login(policy_off)
    status, _, body = call(
        policy_off, "GET", "/api/account/password", cookie=session
    )
    payload = json.loads(body)
    assert payload["source"] == "admin_preferences"
    assert payload["limits"] == {
        "min_length": 1, "max_length": 20, "requires_letter": False, "requires_digit": False,
    }
    # Four characters with no digit: refused while the box is marked, accepted here.
    status, _, body = _change_password(policy_off, session, csrf, PASSWORD, "abcd")
    assert status == 200, body
    status, _, body = call(
        policy_off,
        "POST",
        "/api/session",
        body={"email": "engineer@example.test", "password": "abcd"},
    )
    assert status == 200
    # The cleared checkbox keeps Help's upper bound of twenty characters.
    session, csrf = login(policy_off, password="abcd")
    status, _, body = _change_password(policy_off, session, csrf, "abcd", "x" * 21)
    assert status == 400
    assert json.loads(body)["code"] == "PASSWORD_TOO_LONG"


def test_nested_public_sections_resolve_their_index_document(site_root):
    """The assembled root has no nested ``public`` dir; two-level sections must still resolve."""
    from construction_pm.deployment.production_web import StaticSite

    feature = site_root / "features" / "scheduling"
    feature.mkdir(parents=True)
    (feature / "index.html").write_text("<title>Scheduling</title>", encoding="utf-8")
    site = StaticSite(site_root)
    assert site.resolve("/features/scheduling") == (feature / "index.html").resolve()
    assert site.resolve("/features/scheduling/") == (feature / "index.html").resolve()
def test_signup_creates_persisted_viewer_session(app):
    status, headers, body = call(
        app, "POST", "/api/signup",
        body={"username": "fresh.planner", "password": PASSWORD, "display_name": "Fresh Planner"},
    )
    assert status == 201, body
    payload = json.loads(body)
    assert payload["roles"] == ["viewer"]
    assert len(headers["set-cookie"]) == 2
    session_cookie = next(value for value in headers["set-cookie"] if value.startswith("cp_session="))
    token = session_cookie.split(";", 1)[0].split("=", 1)[1]
    session = app.identity.resolve(token)
    assert session is not None
    assert session.user_id == payload["user_id"]


def test_signup_rejects_foreign_origin(app):
    status, _, body = call(
        app, "POST", "/api/signup",
        body={"username": "hostile.user", "password": PASSWORD},
        origin="https://evil.example",
    )
    assert status == 403
    assert json.loads(body)["code"] == "ORIGIN_NOT_ALLOWED"


# --- login identifier parsing ----------------------------------------------
# Production witness 2026-12-09: the admin-created E2E account has ``username IS NULL``
# in ``identity_users`` and is identified by email only. ``payload.get("username",
# payload.get("email"))`` consulted the email only when the key was *absent*, so a JSON
# client that serializes its empty username field as ``null`` got a 400 while a client
# that omitted the field got a 200.


def test_login_falls_back_to_email_when_username_is_explicit_null(app):
    status, headers, body = call(
        app, "POST", "/api/session",
        body={"username": None, "email": "engineer@example.test", "password": PASSWORD},
    )
    assert status == 200, body
    assert any(value.startswith("cp_session=") for value in headers["set-cookie"])


def test_login_falls_back_to_email_when_username_is_empty(app):
    status, _, body = call(
        app, "POST", "/api/session",
        body={"username": "", "email": "engineer@example.test", "password": PASSWORD},
    )
    assert status == 200, body


def test_login_still_prefers_the_username_field(app):
    status, _, body = call(
        app, "POST", "/api/session",
        body={"username": "engineer@example.test", "password": PASSWORD},
    )
    assert status == 200, body


@pytest.mark.parametrize(
    "body",
    [
        {"username": None, "email": None, "password": PASSWORD},
        {"email": "engineer@example.test", "password": None},
        {"password": PASSWORD},
        {"email": "engineer@example.test"},
    ],
)
def test_login_without_any_usable_identifier_or_password_is_rejected(app, body):
    status, _, payload = call(app, "POST", "/api/session", body=body)
    assert status == 400
    assert json.loads(payload)["code"] == "LOGIN_REQUEST_INVALID"


def test_login_rejects_a_json_body_that_is_not_an_object(app):
    status, _, payload = call(app, "POST", "/api/session", body=["engineer@example.test"])
    assert status == 400
    assert json.loads(payload)["code"] == "LOGIN_REQUEST_INVALID"


def test_login_rejects_a_non_json_body(app):
    status, _, payload = call(
        app,
        "POST",
        "/api/session",
        headers={"content-type": "application/json"},
        body=None,
    )
    assert status == 400
    assert json.loads(payload)["code"] == "LOGIN_REQUEST_INVALID"


def test_personal_workbench_nested_document_is_session_gated_without_project_selection(app):
    owner, _ = login(app, email="owner@example.test")
    for path in ("/workbench/profile", "/workbench/settings"):
        status, _, body = call(app, "GET", path, cookie=owner)
        assert status == 200, path
        assert b"CUBI Workspace" in body


def test_global_admin_can_open_engineering_project_picker_before_first_project_exists(app):
    owner, _ = login(app, email="owner@example.test")
    status, headers, body = call(app, "GET", "/app", cookie=owner)
    assert status == 200
    assert b"CUBI Workspace" in body
    assert headers["cache-control"] == ["no-store"]
