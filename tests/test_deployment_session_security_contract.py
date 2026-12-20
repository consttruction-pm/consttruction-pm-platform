"""The "Session and security model" section is the code's contract, not a suggestion.

`docs/deploy/PRODUCTION_VERCEL.md` describes the session and security model in nine bullets: the
cookie names and flags, the 12-hour absolute lifetime and 2-hour idle timeout with an idle touch at
most once per minute, the SHA-256-only session storage, the readable CSRF cookie built from
HMAC-SHA256 over `"csrf:" + token`, the generic 401 refusal throttled per email and per hashed IP,
the 12-character password floor hashed with scrypt (n=2^14, r=8, p=1), the four headers on the
static `/login` document, the liveness/readiness split, and the composition rule that no preview
persona is imported by production. No test read a single number or phrase out of that section
before this file; the config-shape and environment-table rows pinned the sections above it and left
this one open.

One sentence in the section was false and is repaired in place on the same three physical lines, so
nothing below it moves: `deployment/vercel_preview.py` imports `construction_pm.preview.runtime`,
`.preview.server` and the persona table `DEMO_USERS_BY_ROLE`, while `production_runtime.py` and
`production_web.py` import no preview module. The bullet now names that exception; the tests below
read the repaired sentence and the real import graph side by side.

Every test here is offline: the password throttle cases run against an in-memory SQLite identity
store behind the WSGI boundary, no socket is opened, and no real deployment is contacted.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import hmac
import io
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from wsgiref.util import setup_testing_defaults

from construction_pm.deployment.production_web import ProductionWebApp, StaticSite, _client_ip
from construction_pm.identity_session import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    DEFAULT_FAILURE_WINDOW,
    DEFAULT_IDLE_TIMEOUT,
    DEFAULT_MAX_EMAIL_FAILURES,
    DEFAULT_MAX_IP_FAILURES,
    DEFAULT_SESSION_TTL,
    PASSWORD_MIN_LENGTH,
    SCRYPT_N,
    SCRYPT_P,
    SCRYPT_R,
    SESSION_COOKIE_NAME,
    TOUCH_INTERVAL,
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    csrf_cookie_header,
    csrf_token,
    hash_password,
    load_identity_settings,
    new_session_token,
    password_policy_error,
    session_cookie_header,
    token_hash,
)

ORIGIN = "https://cubi.example.test"
SECRET = "contract-test-session-secret-0123456789"
PASSWORD = "correct horse battery staple"


def _repo_root() -> Path:
    """The checkout that owns this test file, found by marker rather than by directory name."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "src" / "construction_pm").is_dir() and (
            parent / "docs" / "deploy" / "PRODUCTION_VERCEL.md"
        ).is_file():
            return parent
    raise AssertionError(f"no checkout root above {here}")


REPO_ROOT = _repo_root()
DOC = REPO_ROOT / "docs" / "deploy" / "PRODUCTION_VERCEL.md"
SRC = REPO_ROOT / "src" / "construction_pm"
WEB_ROOT = REPO_ROOT / "apps" / "web"


def _doc_text() -> str:
    return DOC.read_text(encoding="utf-8").replace("\r\n", "\n")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _living_text() -> str:
    """The prose above the living limit only, so an archived row cannot satisfy a claim."""
    lines = _doc_text().split("\n")
    limit = [i for i, line in enumerate(lines)
             if line.startswith("## Deployment status and the remaining")]
    assert len(limit) == 1, limit
    return "\n".join(lines[: limit[0]])


def _section() -> str:
    text = _doc_text()
    start = text.index("## Session and security model")
    end = text.index("## Verification (what was actually run)", start)
    return text[start:end]


def _clock(start: datetime):
    current = {"now": start}

    def read() -> datetime:
        return current["now"]

    def advance(delta: timedelta) -> None:
        current["now"] = current["now"] + delta

    return read, advance


def _store() -> SQLiteIdentityStore:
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
    return store


def _identity() -> IdentityService:
    return IdentityService(_store(), csrf_secret=SECRET)


def _site_root(tmp_path: Path) -> Path:
    for name, body in (
        ("login.html", "<!doctype html><title>CUBI Login</title>"),
        ("index.html", "<!doctype html><title>CUBI</title>"),
        ("app.html", "<!doctype html><title>CUBI Workspace</title>"),
    ):
        (tmp_path / name).write_text(body, encoding="utf-8")
    return tmp_path


def _app(identity: IdentityService, tmp_path: Path, *, readiness=None) -> ProductionWebApp:
    def stub_api(environ, start_response):
        body = b"{}"
        start_response(
            "200 OK",
            [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
        )
        return [body]

    return ProductionWebApp(
        api_app=stub_api,
        identity=identity,
        site=StaticSite(_site_root(tmp_path)),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=readiness or (lambda: {"status": "ready", "components": []}),
    )


def _call(
    app: ProductionWebApp,
    method: str,
    path: str,
    *,
    body: object | None = None,
    headers: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, list[str]], bytes]:
    environ: dict[str, Any] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    environ["QUERY_STRING"] = ""
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(raw))
    environ["wsgi.input"] = io.BytesIO(raw)
    if body is not None:
        environ["CONTENT_TYPE"] = "application/json"
    environ["HTTP_COOKIE"] = ""
    captured: dict[str, Any] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = response_headers

    payload = b"".join(app(environ, start_response))
    merged: dict[str, list[str]] = {}
    for key, value in captured["headers"]:
        merged.setdefault(key.lower(), []).append(value)
    return int(str(captured["status"]).split()[0]), merged, payload


def _login(app: ProductionWebApp, email: str, password: str, *, headers=None):
    return _call(app, "POST", "/api/session", body={"email": email, "password": password},
                 headers=headers)


def test_the_documented_cookie_names_are_the_ones_the_code_issues():
    section = _section()
    assert "Session cookie `cp_session`" in section
    assert "CSRF cookie `cubi_csrf`" in section
    assert "`X-CSRF-Token`" in section
    assert SESSION_COOKIE_NAME == "cp_session"
    assert CSRF_COOKIE_NAME == "cubi_csrf"
    assert CSRF_HEADER_NAME == "X-CSRF-Token"


def test_the_session_cookie_header_carries_the_documented_attributes():
    section = _section()
    for literal in ("`HttpOnly`", "`SameSite=Lax`", "`Secure`"):
        assert literal in section, literal
    header = session_cookie_header(
        name=SESSION_COOKIE_NAME, value="tok", max_age=43200, secure=True
    )
    for part in (
        f"{SESSION_COOKIE_NAME}=tok",
        "Path=/",
        "HttpOnly",
        "SameSite=Lax",
        "Secure",
        "Max-Age=43200",
    ):
        assert part in header, part
    insecure = session_cookie_header(
        name=SESSION_COOKIE_NAME, value="tok", max_age=43200, secure=False
    )
    assert "Secure" not in insecure
    assert int(DEFAULT_SESSION_TTL.total_seconds()) == 43200


def test_the_documented_lifetimes_and_touch_interval_are_the_session_defaults():
    living = _living_text()
    absolute = re.search(r"(\d+)-hour absolute lifetime", living)
    idle = re.search(r"(\d+)-hour idle timeout", living)
    assert absolute is not None and idle is not None
    assert DEFAULT_SESSION_TTL == timedelta(hours=int(absolute.group(1)))
    assert DEFAULT_IDLE_TIMEOUT == timedelta(hours=int(idle.group(1)))
    assert "idle touch at most once per minute" in _squash(_section())
    assert TOUCH_INTERVAL == timedelta(seconds=60)


def test_the_idle_timeout_revokes_activity_that_never_wakes_and_the_absolute_span_ends_it_anyway():
    start = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    read, advance = _clock(start)
    service = IdentityService(_store(), csrf_secret=SECRET, now=read)

    idle_session = service.login("engineer@example.test", PASSWORD)
    advance(DEFAULT_IDLE_TIMEOUT)
    assert service.resolve(idle_session.token) is None

    active = service.login("engineer@example.test", PASSWORD)
    for _ in range(11):
        advance(timedelta(hours=1))
        assert service.resolve(active.token) is not None
    advance(DEFAULT_SESSION_TTL - timedelta(hours=11))
    # The idle window is only an hour old here; the absolute span is what ends the session.
    assert service.resolve(active.token) is None


def test_the_idle_touch_is_written_at_most_once_per_minute():
    start = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    read, advance = _clock(start)
    store = _store()
    service = IdentityService(store, csrf_secret=SECRET, now=read)
    issued = service.login("engineer@example.test", PASSWORD)
    hashed = token_hash(issued.token)

    def last_seen() -> str:
        return str(store.connection.execute(
            "SELECT last_seen_at FROM identity_sessions WHERE token_hash=?",
            (hashed,),
        ).fetchone()[0])

    assert last_seen() == start.isoformat()
    advance(timedelta(seconds=59))
    assert service.resolve(issued.token) is not None
    assert last_seen() == start.isoformat(), "a resolve inside the minute rewrote last_seen_at"
    advance(timedelta(seconds=1))
    assert service.resolve(issued.token) is not None
    touched = start + timedelta(seconds=60)
    assert last_seen() == touched.isoformat()
    advance(timedelta(seconds=59))
    assert service.resolve(issued.token) is not None
    assert last_seen() == touched.isoformat()
    advance(timedelta(seconds=1))
    assert service.resolve(issued.token) is not None
    assert last_seen() == (touched + timedelta(seconds=60)).isoformat()


def test_the_token_is_256_bits_and_only_its_sha256_is_stored():
    section = _squash(_section())
    bits = re.search(r"opaque (\d+)-bit token", section)
    assert bits is not None and int(bits.group(1)) == 256
    assert "Only the SHA-256 of the token is stored" in section
    token = new_session_token()
    raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
    assert len(raw) == 32
    digest = token_hash(token)
    assert digest == hashlib.sha256(token.encode("utf-8")).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", digest)


def test_the_csrf_cookie_is_script_readable_and_holds_the_documented_hmac():
    section = _squash(_section())
    assert 'HMAC-SHA256(session_secret, "csrf:" + token)' in section
    token = "an-opaque-session-token"
    expected = base64.urlsafe_b64encode(
        hmac.new(SECRET.encode("utf-8"), f"csrf:{token}".encode("utf-8"), hashlib.sha256).digest()
    ).decode("ascii").rstrip("=")
    assert csrf_token(SECRET, token) == expected
    header = csrf_cookie_header(
        name=CSRF_COOKIE_NAME, value=expected, max_age=43200, secure=True
    )
    assert "HttpOnly" not in header
    assert "SameSite=Lax" in header and "Secure" in header
    service = IdentityService(_store(), csrf_secret=SECRET)
    assert service.verify_csrf(token, expected) is True
    assert service.verify_csrf(token, expected + "x") is False
    assert service.verify_csrf(token, "") is False


def test_the_documented_password_floor_and_scrypt_parameters_are_the_code_constants():
    living = _squash(_living_text())
    floor = re.search(r"password must be at least (\d+) characters", living)
    assert floor is not None and int(floor.group(1)) == PASSWORD_MIN_LENGTH == 12
    params = re.search(r"scrypt \(n=2\^(\d+), r=(\d+), p=(\d+)\) and never printed", living)
    assert params is not None
    assert (2 ** int(params.group(1)), int(params.group(2)), int(params.group(3))) == (
        SCRYPT_N,
        SCRYPT_R,
        SCRYPT_P,
    ) == (2**14, 8, 1)
    assert password_policy_error("x" * (PASSWORD_MIN_LENGTH - 1)) == "PASSWORD_TOO_SHORT"
    assert password_policy_error("x" * PASSWORD_MIN_LENGTH) is None
    encoded = hash_password(PASSWORD)
    parts = encoded.split("$")
    assert parts[0] == "scrypt"
    assert [int(parts[1]), int(parts[2]), int(parts[3])] == [SCRYPT_N, SCRYPT_R, SCRYPT_P]
    assert PASSWORD not in encoded
    salt = base64.urlsafe_b64decode(parts[4] + "=" * (-len(parts[4]) % 4))
    assert len(salt) == 16


def test_login_refusals_are_generic_and_throttled_at_the_documented_email_rate(tmp_path):
    living = _squash(_living_text())
    rates = re.search(
        r"throttled per email \((\d+)\) and per hashed IP \((\d+)\) in (\d+) minutes, "
        r"and return `429` with `Retry-After`",
        living,
    )
    assert rates is not None, "the throttle sentence moved"
    email_max, ip_max, window_minutes = (int(group) for group in rates.groups())
    assert (email_max, ip_max) == (DEFAULT_MAX_EMAIL_FAILURES, DEFAULT_MAX_IP_FAILURES) == (5, 20)
    assert DEFAULT_FAILURE_WINDOW == timedelta(minutes=window_minutes) == timedelta(minutes=15)
    assert "generic (`401 AUTHENTICATION_FAILED`)" in living

    identity = _identity()
    app = _app(identity, tmp_path)
    status, _, unknown_body = _login(app, "nobody@example.test", "wrong-password-here")
    assert status == 401 and json.loads(unknown_body) == {"code": "AUTHENTICATION_FAILED"}
    for _ in range(email_max):
        status, headers, body = _login(app, "engineer@example.test", "wrong-password-here")
        assert status == 401
        assert json.loads(body) == {"code": "AUTHENTICATION_FAILED"}
        assert body == unknown_body, "a wrong password and an unknown account differ in the body"
        assert "retry-after" not in headers
    status, headers, body = _login(app, "engineer@example.test", PASSWORD)
    assert status == 429
    assert json.loads(body) == {"code": "AUTHENTICATION_THROTTLED"}
    assert headers["retry-after"] == [str(int(DEFAULT_FAILURE_WINDOW.total_seconds()))] == ["900"]


def test_the_ip_rate_counts_across_accounts_and_the_raw_address_is_never_stored(tmp_path):
    identity = _identity()
    app = _app(identity, tmp_path)
    address = "198.51.100.77"
    for index in range(DEFAULT_MAX_IP_FAILURES):
        status, _, body = _login(
            app, f"user{index}@example.test", "wrong-password-here", headers={"x-real-ip": address}
        )
        assert status == 401, (index, body)
    status, headers, body = _login(
        app, "fresh@example.test", "wrong-password-here", headers={"x-real-ip": address}
    )
    assert status == 429
    assert json.loads(body) == {"code": "AUTHENTICATION_THROTTLED"}
    assert headers["retry-after"] == ["900"]
    rows = identity.store.connection.execute("SELECT * FROM identity_login_attempts").fetchall()
    assert rows
    assert all(address not in " ".join(str(value) for value in tuple(row)) for row in rows)


def test_the_client_address_prefers_x_real_ip_then_the_first_forwarded_entry():
    assert "single-value `x-real-ip` header, then `x-forwarded-for`" in _squash(_section())
    assert _client_ip({
        "HTTP_X_REAL_IP": " 203.0.113.5 ",
        "HTTP_X_FORWARDED_FOR": "198.51.100.9, 10.0.0.1",
    }) == "203.0.113.5"
    assert _client_ip({"HTTP_X_FORWARDED_FOR": "198.51.100.9, 10.0.0.1"}) == "198.51.100.9"
    assert _client_ip({"REMOTE_ADDR": "192.0.2.4"}) == "192.0.2.4"


def test_a_real_login_sets_the_documented_cookies_and_never_echoes_the_token(tmp_path):
    identity = _identity()
    app = _app(identity, tmp_path)
    status, headers, body = _login(app, "engineer@example.test", PASSWORD)
    assert status == 200, body
    cookies = headers["set-cookie"]
    session = next(value for value in cookies if value.startswith(f"{SESSION_COOKIE_NAME}="))
    csrf = next(value for value in cookies if value.startswith(f"{CSRF_COOKIE_NAME}="))
    for part in ("Path=/", "HttpOnly", "SameSite=Lax", "Secure", "Max-Age=43200"):
        assert part in session, session
    assert "HttpOnly" not in csrf and "SameSite=Lax" in csrf and "Secure" in csrf
    token = session.split(";", 1)[0].split("=", 1)[1]
    assert token.encode("utf-8") not in body
    stored = [row[0] for row in identity.store.connection.execute(
        "SELECT token_hash FROM identity_sessions"
    ).fetchall()]
    assert stored == [token_hash(token)]


def test_the_login_document_carries_the_documented_headers_in_config_and_wsgi(tmp_path):
    section = _squash(_section())
    expected = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
    }
    for key, value in expected.items():
        assert f"`{key}: {value}`" in section, key
    config = json.loads((WEB_ROOT / "vercel.json").read_text(encoding="utf-8"))
    sources = {
        entry["source"]: {header["key"]: header["value"] for header in entry["headers"]}
        for entry in config.get("headers", [])
    }
    for source in ("/login", "/login.html"):
        assert source in sources, source
        for key, value in expected.items():
            assert sources[source].get(key) == value, (source, key, sources[source].get(key))

    app = _app(_identity(), tmp_path)
    status, headers, body = _call(app, "GET", "/login")
    assert status == 200
    for key, value in expected.items():
        assert headers.get(key.lower()) == [value], (key, headers.get(key.lower()))
    assert b"CUBI Login" in body


def test_liveness_never_calls_readiness_and_readiness_answers_not_ready_with_503(tmp_path):
    section = _squash(_section())
    assert "Liveness (`/api/health/live`) never opens a database connection" in section
    assert "reports `503 not_ready` instead of raising" in section
    calls = {"count": 0}

    def readiness():
        calls["count"] += 1
        return {"status": "not_ready", "components": []}

    app = _app(_identity(), tmp_path, readiness=readiness)
    status, headers, body = _call(app, "GET", "/api/health/live")
    assert status == 200
    assert json.loads(body) == {"status": "ok"}
    assert calls["count"] == 0, "liveness consulted the readiness probe"
    status, headers, body = _call(app, "GET", "/api/health/ready")
    assert status == 503
    assert json.loads(body)["status"] == "not_ready"
    assert calls["count"] == 1
    assert headers["cache-control"] == ["no-store"]


def _imports(path: Path) -> tuple[list[str], set[str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: list[str] = []
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.append(node.module or "")
            names.update(alias.name for alias in node.names)
    return modules, names


def test_the_repaired_composition_bullet_matches_the_import_graph_and_the_operator_flag():
    section = _squash(_section())
    assert "no preview persona module is imported by `deployment/`" not in section
    assert (
        "no production module under `deployment/` imports a preview persona - `vercel_preview.py` "
        "does, and only the preview route loads it." in section
    )
    deployment = SRC / "deployment"
    for name in ("production_runtime.py", "production_web.py"):
        modules, names = _imports(deployment / name)
        assert not [module for module in modules if module.startswith("construction_pm.preview")], name
        assert "DEMO_USERS_BY_ROLE" not in names, name
    modules, names = _imports(deployment / "vercel_preview.py")
    assert "construction_pm.preview.runtime" in modules
    assert "construction_pm.preview.server" in modules
    assert "construction_pm.preview.storage" in modules and "DEMO_USERS_BY_ROLE" in names
    runtime_source = (deployment / "production_runtime.py").read_text(encoding="utf-8")
    assert re.search(r"operational_endpoints\s*=\s*False", runtime_source)
    assert "`operational_endpoints=False`" in section


def test_the_repair_kept_the_bullet_three_lines_and_the_living_limit_in_place():
    lines = _doc_text().split("\n")
    assert lines[395] == "## Deployment status and the remaining external input"
    index = lines.index("- The production composition never mounts operational, preview or demo")
    assert lines[index + 1].strip() == (
        "endpoints (`operational_endpoints=False`); no production module under"
    )
    assert lines[index + 2].strip() == (
        "`deployment/` imports a preview persona - `vercel_preview.py` does, and only the "
        "preview route loads it."
    )
    assert lines[index + 3] == ""
