"""Local full-stack HTTP surface for the CUBI preview.

This module only translates HTTP. Authentication decisions stay in the real
lifecycle service, scheduling stays in the Shared Domain/Calculation Core and
the browser assets are the real built Web client. The preview adds exactly two
things: a fixture-only demo login (there is no production login here) and a
guard that keeps the workspace shell behind that demo session.
"""

from __future__ import annotations

import argparse
import gzip
import html
import hmac
import json
import os
import sys
import threading
import traceback
from http.cookies import SimpleCookie
from pathlib import Path
from socketserver import ThreadingMixIn
from typing import Iterable, Mapping
from urllib.parse import parse_qs, urlencode, urlsplit
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from construction_pm.application.authorization import (
    ENGINEERING_READ_ROLES,
    PLATFORM_OWNER_ROLE,
    unified_roles,
)
from construction_pm.application.project_lifecycle import AuthenticatedSession

from .runtime import PreviewRuntime, PreviewRuntimeError, open_preview_runtime
from .storage import (
    DEMO_USERS,
    DEMO_USERS_BY_ROLE,
    PRIVATE_OWNER_USER,
    PREVIEW_SEED_VERSION,
    PREVIEW_SESSION_TTL,
)

SESSION_COOKIE = "cp_session"
LOGIN_PATH = "/preview/login"
LOGOUT_PATH = "/preview/logout"
PRIVATE_LOGIN_PATH = "/preview/private-login"
HEALTH_PATH = "/preview/health"

_ALLOWED_ROOT_FILES = {
    "index.html",
    "styles.css",
    "ai-workbench.css",
    "cubi-platform-logo-primary.svg",
    "cubi-hero-field.svg",
    "favicon.ico",
}
_ALLOWED_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".map": "application/json; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".otf": "font/otf",
    ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8",
    ".webmanifest": "application/manifest+json",
}

def _json(status: int, payload: Mapping[str, object]) -> tuple[int, dict[str, str], bytes]:
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return status, {"Content-Type": "application/json; charset=utf-8"}, body


def _html(status: int, document: str) -> tuple[int, dict[str, str], bytes]:
    return status, {"Content-Type": "text/html; charset=utf-8"}, document.encode("utf-8")


def _safe_next(raw: object) -> str:
    """Return a same-origin destination, defaulting to the Personal Workbench.

    A normal sign-in must land on the Personal Workbench, never directly in the
    Engineering workspace: the workbench is where the caller chooses an
    environment. Two explicit destinations survive the round trip: a requested
    Engineering deep link (``/app?view=live`` with an optional project) and a
    requested Enterprise document (``/cubi/*``). The AI Workbench and the
    visual-identity document keep their own address as well, each carrying only
    the project it was opened with. Anything else resolves to the workbench.
    """
    fallback = "/workbench/"
    value = str(raw or "").strip()
    try:
        parsed = urlsplit(value)
    except ValueError:
        return fallback
    if (
        parsed.scheme
        or parsed.netloc
        or parsed.fragment
        or "\\" in value
        or any(ord(char) < 0x20 for char in value)
    ):
        return fallback
    if parsed.path == "/cubi" or parsed.path.startswith("/cubi/"):
        # The Enterprise Workbench owns its own client router under /cubi/*.
        return value or "/cubi/"
    if parsed.path in {"/workbench", "/workbench/", "/admin", "/admin/"}:
        # The Personal Workbench is the single signed-in entry to both
        # environments; ignore any query it was not asked to carry.
        return value
    if parsed.path in {"/ai-workbench", "/ai-workbench/"}:
        # The AI Workbench keeps the project and interface language it was
        # opened with; no other query is carried through sign-in.
        query = parse_qs(parsed.query, keep_blank_values=True)
        if set(query) - {"project", "lang", "studio"}:
            return "/ai-workbench"
        project_values = query.get("project", [])
        project_id = project_values[0].strip() if len(project_values) == 1 else ""
        if project_values and (
            not project_id
            or len(project_id) > 200
            or any(ord(char) < 0x20 or char in "/\\" for char in project_id)
        ):
            return "/ai-workbench"
        preserved = {key: [query[key][0]] for key in ("lang", "studio") if key in query}
        if project_id:
            preserved["project"] = [project_id]
        return "/ai-workbench" + ("?" + urlencode(preserved, doseq=True) if preserved else "")
    if parsed.path == "/identity" or parsed.path.startswith("/identity/"):
        # A requested visual-identity environment survives sign-in, so a deep link
        # into the document is uninterrupted. Only the project id is carried
        # through: an arbitrary query must not ride a destination the login page
        # echoes, which is the constraint the AI Workbench branch above sets.
        query = parse_qs(parsed.query, keep_blank_values=True)
        project_values = query.get("project", [])
        project_id = project_values[0].strip() if len(project_values) == 1 else ""
        if project_id and (
            len(project_id) > 200
            or any(ord(char) < 0x20 or char in "/\\" for char in project_id)
        ):
            project_id = ""
        normalized = "/identity/" if parsed.path == "/identity" else parsed.path
        return normalized + (f"?{urlencode({'project': project_id})}" if project_id else "")
    if parsed.path not in {"/app", "/app/"}:
        return fallback
    query = parse_qs(parsed.query, keep_blank_values=True)
    if set(query) - {"project", "view"}:
        return "/app?view=live"
    project_values = query.get("project", [])
    if len(project_values) > 1:
        return "/app?view=live"
    project_id = project_values[0].strip() if project_values else ""
    if project_values and (
        not project_id
        or len(project_id) > 200
        or any(ord(char) < 0x20 or char in "/\\" for char in project_id)
    ):
        return "/app?view=live"
    view_values = query.get("view", [])
    if len(view_values) > 1 or (view_values and view_values[0] not in {"live", "visual"}):
        return "/app?view=live"
    if project_id:
        return "/app?" + urlencode({"project": project_id, "view": "live"})
    return "/app?view=live"


def _cookie_header(
    session: AuthenticatedSession,
    *,
    secure: bool = False,
) -> tuple[str, str]:
    max_age = int(PREVIEW_SESSION_TTL.total_seconds())
    attributes = ["Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
    if secure:
        attributes.append("Secure")
    value = f"{SESSION_COOKIE}={session.session_id}; " + "; ".join(attributes)
    return "Set-Cookie", value


def _clear_cookie_header() -> tuple[str, str]:
    return "Set-Cookie", f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"


# The visual-identity environments are one session-gated document (identity.html)
# and the design files it loads below /identity. Engineering is deliberately not
# part of this family: it keeps its own document, shell and stylesheet.
IDENTITY_PATH = "/identity"


def _identity_tail(path: str) -> str:
    """The part of an /identity address that names an environment or a file."""
    return path[len(IDENTITY_PATH) :].strip("/")


def _is_identity_asset(path: str) -> bool:
    """True when the last segment of an /identity address is a file name.

    A dotted tail is one of the document's own stylesheets, modules or fonts: it
    carries no user data, so it stays an ordinary static asset rather than being
    pulled behind the document gate.
    """
    tail = _identity_tail(path)
    return bool(tail) and "." in tail.rsplit("/", 1)[-1]


def _is_identity_document_path(path: str) -> bool:
    """True for the addresses that answer the identity document itself."""
    if path != IDENTITY_PATH and not path.startswith(IDENTITY_PATH + "/"):
        return False
    return not _is_identity_asset(path)


def _session_from_environ(runtime: PreviewRuntime, environ: Mapping[str, object]) -> AuthenticatedSession | None:
    raw = str(environ.get("HTTP_COOKIE", "") or "")
    if not raw:
        return None
    cookies = SimpleCookie()
    try:
        cookies.load(raw)
    except Exception:
        return None
    morsel = cookies.get(SESSION_COOKIE)
    if morsel is None or not morsel.value:
        return None
    return runtime.sessions.get(morsel.value)


def _wants_json(environ: Mapping[str, object]) -> bool:
    return str(environ.get("PATH_INFO", "")).startswith("/api/")


def _is_compressible(content_type: str) -> bool:
    lowered = content_type.lower()
    return any(
        lowered.startswith(prefix)
        for prefix in (
            "text/",
            "application/javascript",
            "application/json",
            "application/xml",
            "image/svg+xml",
        )
    )


class PreviewFrontend:
    """Explicit, non-traversable static file mapping for the built Web client."""

    def __init__(self, web_root: Path, *, require_build: bool = True) -> None:
        self.root = Path(web_root).expanduser().resolve()
        self.dist = self.root / "dist"
        self.public = self.root / "public"
        # A deployment that serves the built bundle as static assets (the
        # Vercel preview) only needs the HTML documents here; the bundle and
        # stylesheets come from the platform CDN on the same origin.
        if require_build and not (self.dist / "web" / "src" / "landing-entry.js").is_file():
            raise PreviewRuntimeError(
                "PREVIEW_WEB_BUILD_MISSING",
                "The Web client is not built. Run `npm run build` in apps/web first.",
            )

    def resolve(self, request_path: str) -> Path | None:
        raw = urlsplit(request_path).path
        try:
            pathname = raw.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pathname = raw
        if not pathname.startswith("/"):
            return None
        segments = [segment for segment in pathname.split("/") if segment]
        if any(segment in {".", ".."} or segment.startswith(".") for segment in segments):
            return None
        try:
            return self._resolve_segments(segments)
        except (OSError, ValueError):
            return None

    def _resolve_segments(self, segments: list[str]) -> Path | None:
        if not segments:
            return self._file(self.root / "index.html")
        if segments == ["app"] or segments == ["app", "index.html"]:
            return self._file(self.root / "app.html")
        if segments == ["app.html"]:
            return self._file(self.root / "app.html")
        if segments in (["ai-workbench"], ["ai-workbench", "index.html"], ["ai-workbench.html"]):
            return self._file(self.root / "ai-workbench.html")
        if segments and segments[0] == "cubi":
            # The Enterprise Workbench is its own document and bundle. Every
            # /cubi/* route is resolved by the client router, so all of them
            # serve the same shell.
            return self._file(self.root / "enterprise.html")
        if segments and segments[0] == "identity":
            # The visual-identity environments are one document of their own plus
            # the design files it loads below /identity. A tail with no dot is an
            # environment route the document's own router resolves, so it serves
            # the document; a tail with a dot is one of its files. Neither form
            # can answer with the Engineering shell, because identity.html is a
            # separate document that ships no Engineering markup.
            if "." not in segments[-1]:
                return self._file(self.root / "identity.html")
            return self._file(self.root.joinpath(*segments))
        if segments[0] == "dist":
            rest = segments[1:]
            if not rest:
                return None
            if rest[0] in {"web", "client-sync"}:
                candidate = self.dist.joinpath(*rest)
            else:
                candidate = self.dist.joinpath("web", "src", *rest)
            return self._file(candidate)
        if segments[:2] == ["client-sync", "src"]:
            return self._file(self.dist.joinpath("client-sync", "src", *segments[2:]))
        if len(segments) == 1 and segments[0] in _ALLOWED_ROOT_FILES:
            # Brand assets such as the logo live in `public/` for the built site
            # but are requested from the site root (`/cubi-platform-logo-primary.svg`).
            # Fall back to the public copy instead of returning a hard 404.
            return self._file(self.root / segments[0]) or self._file(
                self.public / segments[0]
            )
        if segments[0] == "public":
            if len(segments) < 2:
                return None
            return self._file(self.public.joinpath(*segments[1:]))
        public_candidate = self.public.joinpath(*segments)
        resolved = self._file(public_candidate)
        if resolved is not None:
            return resolved
        directory = public_candidate
        if directory.is_dir():
            return self._file(directory / "index.html")
        return None

    @staticmethod
    def _file(candidate: Path) -> Path | None:
        if not candidate.is_file():
            return None
        if candidate.suffix.lower() not in _ALLOWED_CONTENT_TYPES:
            return None
        return candidate


class PreviewApplication:
    """Small WSGI wrapper around the real CUBI WSGI application."""

    def __init__(self, runtime: PreviewRuntime, *, require_web_build: bool = True) -> None:
        if runtime.web_root is None:
            raise PreviewRuntimeError(
                "PREVIEW_WEB_ROOT_REQUIRED",
                "A full-stack preview requires the built Web root.",
            )
        self.runtime = runtime
        self._runtime_lock = threading.RLock()
        self.frontend = PreviewFrontend(runtime.web_root, require_build=require_web_build)
        self.public_demo = os.environ.get("CUBI_PREVIEW_PUBLIC_DEMO", "").strip().lower() in {
            "1", "true", "yes",
        }
        # A published preview can be reached through a low-bandwidth relay where
        # shipping the 1.2 MB Web bundle over the same link makes the workspace
        # unusable. When an asset base is configured, the built JS/CSS are
        # loaded from that CDN while every API call stays same-origin.
        self.asset_base = os.environ.get("CUBI_PREVIEW_ASSET_BASE", "").strip().rstrip("/")

    def __call__(self, environ: dict[str, object], start_response):
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        path = urlsplit(str(environ.get("PATH_INFO", "/"))).path
        session = _session_from_environ(self.runtime, environ)

        try:
            if path == HEALTH_PATH and method in {"GET", "HEAD"}:
                # Health checks read the same SQLite connection as the API.
                with self._runtime_lock:
                    status, headers, body = _json(200, self._health())
            elif path in {LOGIN_PATH, "/login"}:
                # `/login` is the canonical product path the shared shell and
                # the Personal Workbench redirect to. The preview-only
                # `/preview/login` stays as a compatibility alias.
                status, headers, body = self._login(method, environ, session)
            elif path == PRIVATE_LOGIN_PATH:
                status, headers, body = self._private_login(method, environ)
            elif path in {LOGOUT_PATH, "/logout"}:
                status, headers, body = self._logout(method, environ, session)
            elif path == "/api/session" and method == "DELETE":
                # The product contract signs out with DELETE /api/session. The
                # preview runtime has no password/CSRF handshake, so the demo
                # session is revoked directly and the cookie is cleared.
                status, headers, body = self._api_logout(session)
            elif path.startswith("/api/admin/"):
                # The preview composition never mounts
                # GlobalAdministrationHttpMiddleware (production_runtime.py
                # does), so nothing here can evaluate an administration
                # decision. Answering 403 GLOBAL_ADMIN_REQUIRED would state that
                # the caller lacks the owner role — untrue for global_admin and
                # forbidden by D-44/CUBI-ARCH-ROLE-001. This runtime reports the
                # honest capability gap instead; the workbench renders it as an
                # unverified environment, never as a denial.
                status, headers, body = _json(
                    503, {"code": "GLOBAL_ADMINISTRATION_NOT_MOUNTED"}
                )
            elif path.startswith("/api/"):
                status, headers, body = self._delegate(environ)
                if status == 404 and body.strip() == b'{"code":"ROUTE_NOT_FOUND"}':
                    status, headers, body = _json(404, {"code": "ROUTE_NOT_FOUND"})
                if status == 401:
                    try:
                        payload = json.loads(body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        payload = None
                    if isinstance(payload, dict) and payload.get("code") in {
                        "SESSION_REQUIRED",
                        "SESSION_NOT_FOUND",
                        "SESSION_EXPIRED",
                    }:
                        # A stale HttpOnly cookie otherwise survives the API
                        # failure and causes the same bootstrap error on retry.
                        headers["Set-Cookie"] = _clear_cookie_header()[1]
            elif path == "/enterprise" or path == "/enterprise/":
                # The retired Enterprise task-center route used to serve the
                # Engineering shell. It now resolves to the canonical
                # Enterprise document; it must never open Engineering.
                query = str(environ.get("QUERY_STRING", "") or "")
                status, headers, body = (
                    308,
                    {
                        "Location": "/cubi/" + (f"?{query}" if query else ""),
                        "Cache-Control": "no-store",
                    },
                    b"",
                )
            elif path == "/identity" or path.startswith("/identity/"):
                # The visual-identity environments are a session-gated document of
                # their own. The branch is additive and sits ahead of the /app
                # family, so an /identity address is never handed to the
                # Engineering shell and no existing Engineering path is routed
                # through it.
                status, headers, body = self._identity_shell(
                    path, method, environ, session
                )
            elif path == "/app" or path.startswith("/app/") or path == "/app.html":
                status, headers, body = self._app_shell(environ, session)
            elif path == "/workbench" or path.startswith("/workbench/"):
                # The Personal Workbench is the single signed-in entry to both
                # environments; it is the same application shell as /app.
                status, headers, body = self._app_shell(environ, session)
            elif path == "/ai-workbench" or path.startswith("/ai-workbench/"):
                # The AI Workbench is a dedicated shell inside the Engineering
                # environment. It requires a session and is never served as the
                # general workspace document.
                status, headers, body = self._workbench_shell(environ, session)
            elif path == "/cubi" or path.startswith("/cubi/"):
                status, headers, body = self._cubi_shell(path, environ, session)
            else:
                status, headers, body = self._static(path, method)
        except PreviewRuntimeError as exc:
            status, headers, body = _json(500, {"code": exc.code, "message": str(exc)})
        except Exception:
            traceback.print_exc()
            if _wants_json(environ):
                status, headers, body = _json(
                    500,
                    {"code": "PREVIEW_INTERNAL_ERROR", "message": "Unexpected preview server error."},
                )
            else:
                status, headers, body = _html(
                    500,
                    "<!doctype html><html><body><h1>Preview error</h1>"
                    "<p>The local preview server failed. See the terminal output.</p>"
                    "</body></html>",
                )

        if method == "HEAD":
            body = b""
        response_headers: list[tuple[str, str]] = list(headers.items())
        content_type = next(
            (
                value
                for key, value in response_headers
                if key.lower() == "content-type"
            ),
            "",
        )
        if (
            body
            and len(body) >= 1024
            and _is_compressible(content_type)
            and "gzip" in str(environ.get("HTTP_ACCEPT_ENCODING", "")).lower()
        ):
            # The published preview is often reached through a slow relay. The
            # Web bundle is over a megabyte, so compress text responses when the
            # client advertises support instead of shipping it uncompressed.
            body = gzip.compress(body, compresslevel=5)
            response_headers.append(("Content-Encoding", "gzip"))
            response_headers.append(("Vary", "Accept-Encoding"))
        cache_control = (
            "no-store"
            if path.startswith(("/api/", "/preview/"))
            or path in {"/app", "/app.html"}
            or path.startswith(("/app/", "/workbench", "/cubi", "/ai-workbench"))
            or _is_identity_document_path(path)
            or status in {301, 302, 303, 307, 308}
            else "public, max-age=60"
        )
        response_headers.extend([
            ("Content-Length", str(len(body))),
            ("Cache-Control", cache_control),
            ("X-Content-Type-Options", "nosniff"),
            ("X-Frame-Options", "DENY"),
            ("Referrer-Policy", "no-referrer"),
        ])
        start_response(self._status_text(status), response_headers)
        return [body]

    def _health(self) -> dict[str, object]:
        health = self.runtime.health()
        if self.public_demo:
            # Public readiness is deliberately minimal. The internal runtime
            # health contains filesystem paths, tenant identifiers, fixture
            # counts, and assistant/provider configuration; none of those are
            # needed by an anonymous readiness probe.
            return {
                "status": str(health.get("status", "ok")),
                "production": False,
                "demo_data": True,
                "public_demo": True,
                "read_only": True,
            }
        health.update(
            {
                "production": False,
                "demo_data": True,
                "database": str(self.runtime.database),
                "web_root": str(self.runtime.web_root),
                "public_demo": False,
                "read_only": False,
            }
        )
        return health

    def _login(
        self,
        method: str,
        environ: Mapping[str, object],
        session: AuthenticatedSession | None,
    ) -> tuple[int, dict[str, str], bytes]:
        if method == "GET":
            query = parse_qs(
                str(environ.get("QUERY_STRING", "") or ""),
                keep_blank_values=True,
            )
            next_values = query.get("next", [])
            next_path = _safe_next(next_values[0] if len(next_values) == 1 else "")
            if session is not None:
                return _html(
                    200,
                    self._login_page(session=session, next_path=next_path),
                )
            return _html(200, self._login_page(next_path=next_path))
        if method != "POST":
            return _json(405, {"code": "METHOD_NOT_ALLOWED"})
        length = _content_length(environ)
        if length is None:
            return _json(400, {"code": "PREVIEW_LOGIN_REQUEST_INVALID"})
        stream = environ.get("wsgi.input")
        raw = stream.read(length) if length and hasattr(stream, "read") else b""
        try:
            values = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
        except UnicodeDecodeError:
            return _json(400, {"code": "PREVIEW_LOGIN_REQUEST_INVALID"})
        next_values = values.get("next", [])
        next_path = _safe_next(next_values[0] if len(next_values) == 1 else "")
        role = str((values.get("role") or [""])[0]).strip()
        user = DEMO_USERS_BY_ROLE.get(role)
        if user is None or (self.public_demo and user.role != "viewer"):
            status = 403 if self.public_demo else 400
            message = (
                "The public demo is read-only. Choose the Viewer role."
                if self.public_demo
                else "Select one of the demo roles below."
            )
            return _html(
                status,
                self._login_page(error=message, next_path=next_path),
            )
        created = self.runtime.sessions.create(user)
        headers = {
            "Content-Type": "text/html; charset=utf-8",
            "Location": next_path,
            "Set-Cookie": _cookie_header(created, secure=self._secure_request(environ))[1],
        }
        return 303, headers, b""

    @staticmethod
    def _secure_request(environ: Mapping[str, object]) -> bool:
        forwarded = str(environ.get("HTTP_X_FORWARDED_PROTO", "") or "").strip().lower()
        scheme = str(environ.get("wsgi.url_scheme", "") or "").strip().lower()
        return forwarded == "https" or scheme == "https"

    def _private_login(
        self,
        method: str,
        environ: Mapping[str, object],
    ) -> tuple[int, dict[str, str], bytes]:
        expected = os.environ.get("CUBI_PREVIEW_PRIVATE_ACCESS_TOKEN", "").strip()
        if not expected:
            return _html(
                404,
                "<!doctype html><html><body><h1>Not found</h1>"
                "<p>Private staging access is not configured.</p></body></html>",
            )
        if method == "GET":
            return _html(200, self._private_login_page())
        if method != "POST":
            return _json(405, {"code": "METHOD_NOT_ALLOWED"})
        length = _content_length(environ)
        if length is None or length > 4096:
            return _json(400, {"code": "PREVIEW_PRIVATE_LOGIN_REQUEST_INVALID"})
        stream = environ.get("wsgi.input")
        raw = stream.read(length) if length and hasattr(stream, "read") else b""
        try:
            values = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
        except UnicodeDecodeError:
            return _json(400, {"code": "PREVIEW_PRIVATE_LOGIN_REQUEST_INVALID"})
        candidate = str((values.get("access_token") or [""])[0])
        if not candidate or not hmac.compare_digest(candidate, expected):
            return _html(403, self._private_login_page(error="Access token is invalid."))
        # The token is a staging owner gate, not a production identity system.
        # Public visitors still receive Viewer-only sessions on the ordinary login route.
        # Staging reviewers may additionally witness the platform owner's authority
        # (D-44 / CUBI-ARCH-ROLE-001); the owner role is never offered on the public
        # demo login, only behind this token.
        identity = str((values.get("identity") or [""])[0]).strip().lower()
        user = PRIVATE_OWNER_USER if identity == "owner" else DEMO_USERS_BY_ROLE["admin"]
        session = self.runtime.sessions.create(user)
        _, cookie = _cookie_header(session, secure=self._secure_request(environ))
        return 303, {
            "Content-Type": "text/html; charset=utf-8",
            "Location": "/app",
            "Set-Cookie": cookie,
        }, b""

    @staticmethod
    def _private_login_page(*, error: str | None = None) -> str:
        error_block = (
            f'<p class="error" role="alert">{html.escape(error)}</p>' if error else ""
        )
        return f"""<!doctype html>
<html lang="en" dir="ltr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CUBI private staging access</title><style>{_LOGIN_CSS}</style></head>
<body><main class="card">
<p class="eyebrow">CUBI · PRIVATE STAGING</p>
<h1>Owner access</h1>
<p class="lede">This is a protected test session for demo data, not a production account. Do not enter confidential or live project data.</p>
{error_block}
<form method="post" action="{PRIVATE_LOGIN_PATH}">
<label for="access_token">Private access token</label>
<input id="access_token" name="access_token" type="password" required maxlength="256" autocomplete="current-password">
<label for="identity">Session identity</label>
<select id="identity" name="identity">
<option value="admin" selected>Project administrator</option>
<option value="owner">Platform owner (role-authority verification)</option>
</select>
<p class="meta">The owner identity exists only behind this token. The public demo login never offers it, and the role is not assignable through the product (D-59).</p>
<button class="primary" type="submit">Open private workspace</button>
</form>
<p class="notice fa-note" lang="fa" dir="rtl">دسترسی خصوصی محیط آزمایشی؛ این ورود، حساب تولیدی نیست. اطلاعات محرمانه وارد نکنید.</p>
<p class="meta"><a href="{LOGIN_PATH}">Return to public read-only demo</a></p>
</main></body></html>"""

    def _logout(
        self,
        method: str,
        environ: Mapping[str, object],
        session: AuthenticatedSession | None,
    ) -> tuple[int, dict[str, str], bytes]:
        if method != "POST":
            return _json(405, {"code": "METHOD_NOT_ALLOWED"})
        if session is not None:
            self.runtime.sessions.revoke(session.session_id)
        headers = {
            "Content-Type": "text/html; charset=utf-8",
            "Location": "/login",
            "Set-Cookie": _clear_cookie_header()[1],
        }
        return 303, headers, b""

    def _api_logout(
        self, session: AuthenticatedSession | None
    ) -> tuple[int, dict[str, str], bytes]:
        if session is not None:
            self.runtime.sessions.revoke(session.session_id)
        headers = {
            "Set-Cookie": _clear_cookie_header()[1],
            "Cache-Control": "no-store",
        }
        return 204, headers, b""

    def _delegate(self, environ: dict[str, object]) -> tuple[int, dict[str, str], bytes]:
        captured: dict[str, object] = {}

        def start_response(status: str, headers: list[tuple[str, str]]) -> None:
            captured["status"] = status
            captured["headers"] = headers

        # Keep DB-backed API work serialized because PreviewRuntime owns one
        # shared SQLite connection. Static files and shell requests remain
        # concurrent, so browser asset fetches are not held behind API work.
        with self._runtime_lock:
            body = b"".join(self.runtime.app(environ, start_response))
            status_text = str(captured.get("status", "500 Internal Server Error"))
            try:
                status = int(status_text.split(" ", 1)[0])
            except ValueError:
                status = 500
            raw_headers = captured.get("headers") or []
            headers: dict[str, str] = {}
            for key, value in raw_headers:
                if key.lower() == "content-length":
                    continue
                headers[key] = value
            return status, headers, body

    def _app_shell(
        self,
        environ: Mapping[str, object],
        session: AuthenticatedSession | None,
    ) -> tuple[int, dict[str, str], bytes]:
        if session is None:
            path = urlsplit(str(environ.get("PATH_INFO", "/"))).path
            query = str(environ.get("QUERY_STRING", "") or "")
            if path == "/app":
                parameters = parse_qs(query, keep_blank_values=True)
                parameters["view"] = ["live"]
                query = urlencode(parameters, doseq=True)
            requested_next = path + ("?" + query if query else "")
            next_path = _safe_next(requested_next)
            headers = {
                "Content-Type": "text/html; charset=utf-8",
                "Location": f"/login?{urlencode({'next': next_path})}",
                "Set-Cookie": _clear_cookie_header()[1],
            }
            return 302, headers, b""
        shell = (self.frontend.root / "app.html").read_text(encoding="utf-8")
        # The client must not guess where sign-in lives: the preview serves its
        # own persona page, while the deployed runtime serves /login.
        meta = f'<meta name="cubi-login-path" content="{LOGIN_PATH}" />'
        if "</head>" in shell:
            shell = shell.replace("</head>", f"    {meta}\n  </head>", 1)
        else:
            shell = meta + shell
        if self.asset_base:
            # The bundle resolves shared brand assets with `new URL("../../../…",
            # import.meta.url)`, exactly as it does when served from /dist/. It
            # therefore must keep three directory levels below the CDN ref root
            # or the logo becomes a 404. The assistant launcher stays same-origin
            # because it derives the `/app/` workspace link from its own URL.
            for asset, remote in (
                ("/styles.css", "/styles.css"),
                ("/dist/main.bundle.js", "/apps/web/dist/main.bundle.js"),
            ):
                shell = shell.replace(f'"{asset}"', f'"{self.asset_base}{remote}"')
        banner = self._banner(session)
        if "</body>" in shell:
            shell = shell.replace("</body>", f"{banner}\n  </body>", 1)
        else:
            shell = shell + banner
        return 200, {"Content-Type": "text/html; charset=utf-8"}, shell.encode("utf-8")

    def _workbench_shell(
        self,
        environ: Mapping[str, object],
        session: AuthenticatedSession | None,
    ) -> tuple[int, dict[str, str], bytes]:
        if session is None:
            path = urlsplit(str(environ.get("PATH_INFO", "/ai-workbench"))).path
            query = str(environ.get("QUERY_STRING", "") or "")
            requested_next = path + ("?" + query if query else "")
            next_path = _safe_next(requested_next)
            headers = {
                "Content-Type": "text/html; charset=utf-8",
                "Location": f"/login?{urlencode({'next': next_path})}",
                "Set-Cookie": _clear_cookie_header()[1],
            }
            return 302, headers, b""
        shell_path = self.frontend.root / "ai-workbench.html"
        if not shell_path.is_file():
            return _json(503, {"code": "AI_WORKBENCH_SHELL_MISSING"})
        shell = shell_path.read_text(encoding="utf-8")
        if self.asset_base:
            for asset, remote in (
                ("/ai-workbench.css", "/apps/web/ai-workbench.css"),
                ("/dist/ai-workbench-entry.bundle.js", "/apps/web/dist/ai-workbench-entry.bundle.js"),
            ):
                shell = shell.replace(f'"{asset}"', f'"{self.asset_base}{remote}"')
        return 200, {"Content-Type": "text/html; charset=utf-8"}, shell.encode("utf-8")

    def _cubi_shell(
        self,
        path: str,
        environ: Mapping[str, object],
        session: AuthenticatedSession | None,
    ) -> tuple[int, dict[str, str], bytes]:
        """Serve the Enterprise document, gated outside the public entry pages."""
        public = path in {"/cubi", "/cubi/", "/cubi/login", "/cubi/login/"}
        if not public and session is None:
            query = str(environ.get("QUERY_STRING", "") or "")
            requested_next = path + ("?" + query if query else "")
            next_path = _safe_next(requested_next)
            return (
                302,
                {
                    "Content-Type": "text/html; charset=utf-8",
                    "Location": f"/login?{urlencode({'next': next_path})}",
                    "Set-Cookie": _clear_cookie_header()[1],
                },
                b"",
            )
        # The Enterprise data area is not a project surface. A session without
        # an Enterprise entitlement leaves it for the Personal Workbench, where
        # both environments are explained; the API also answers 403.
        if (
            session is not None
            and path.startswith("/cubi/enterprise")
            and not unified_roles(session.roles).intersection(
                ENGINEERING_READ_ROLES | {PLATFORM_OWNER_ROLE}
            )
        ):
            return (
                303,
                {
                    "Content-Type": "text/html; charset=utf-8",
                    "Location": "/workbench/",
                    "Cache-Control": "no-store",
                },
                b"",
            )
        shell_path = self.frontend.resolve("/cubi/")
        if shell_path is None or not shell_path.is_file():
            return _json(503, {"code": "ENTERPRISE_SHELL_MISSING"})
        shell = shell_path.read_text(encoding="utf-8")
        # The Enterprise client router must know where the preview sign-in
        # lives; the deployed runtime serves /login instead.
        meta = (
            f'<meta name="cubi-login-path" content="{LOGIN_PATH}" />'
            f'<meta name="cubi-workbench-path" content="/workbench/" />'
        )
        if "</head>" in shell:
            shell = shell.replace("</head>", f"    {meta}\n  </head>", 1)
        else:
            shell = meta + shell
        if self.asset_base:
            for asset, remote in (
                ("/styles.css", "/styles.css"),
                ("/dist/enterprise-entry.bundle.js", "/apps/web/dist/enterprise-entry.bundle.js"),
            ):
                shell = shell.replace(f'"{asset}"', f'"{self.asset_base}{remote}"')
        return 200, {"Content-Type": "text/html; charset=utf-8"}, shell.encode("utf-8")

    def _identity_shell(
        self,
        path: str,
        method: str,
        environ: Mapping[str, object],
        session: AuthenticatedSession | None,
    ) -> tuple[int, dict[str, str], bytes]:
        """Serve the visual-identity environments document behind the demo sign-in.

        The document renders the identity line's own sample set, so this gate
        decides only the two things the platform already decides elsewhere: whether
        a visitor has a session at all, and whether the account holds the
        Enterprise grant that the Enterprise document requires. No new role is
        invented here — the predicate is the one `/cubi/enterprise` already
        applies, and a missing grant returns the visitor to the Personal Workbench,
        which states the gap instead of rendering a screen they cannot use.
        """
        if _is_identity_asset(path):
            return self._static(path, method)
        if session is None:
            query = str(environ.get("QUERY_STRING", "") or "")
            requested_next = path + ("?" + query if query else "")
            return (
                302,
                {
                    "Content-Type": "text/html; charset=utf-8",
                    "Location": f"/login?{urlencode({'next': _safe_next(requested_next)})}",
                    "Set-Cookie": _clear_cookie_header()[1],
                },
                b"",
            )
        if _identity_tail(path) == "enterprise" and not unified_roles(
            session.roles
        ).intersection(ENGINEERING_READ_ROLES | {PLATFORM_OWNER_ROLE}):
            return (
                303,
                {
                    "Content-Type": "text/html; charset=utf-8",
                    "Location": "/workbench/",
                    "Cache-Control": "no-store",
                },
                b"",
            )
        shell_path = self.frontend.resolve("/identity/")
        if shell_path is None or not shell_path.is_file():
            # The document is not installed in this build. That is stated as a
            # missing shell, never answered with the Engineering or Enterprise
            # shell, so a preview can never show the wrong environment for an
            # /identity address.
            return _json(503, {"code": "IDENTITY_SHELL_MISSING"})
        return (
            200,
            {"Content-Type": "text/html; charset=utf-8"},
            shell_path.read_bytes(),
        )

    def _static(self, path: str, method: str) -> tuple[int, dict[str, str], bytes]:
        if method not in {"GET", "HEAD"}:
            return _json(405, {"code": "METHOD_NOT_ALLOWED"})
        # Browsers conventionally probe /favicon.ico even when the page declares
        # an SVG favicon. Serve the canonical CUBI artwork at that compatibility
        # path so the hosted preview does not emit a noisy 404 for every visit.
        if path == "/favicon.ico":
            logo = self.frontend.resolve("/cubi-platform-logo-primary.svg")
            if logo is not None:
                return 200, {"Content-Type": "image/svg+xml"}, logo.read_bytes()
        file = self.frontend.resolve(path)
        if file is None:
            return _html(
                404,
                "<!doctype html><html><body><h1>Not found</h1>"
                "<p><a href=\"/\">CUBI preview home</a></p></body></html>",
            )
        content_type = _ALLOWED_CONTENT_TYPES.get(file.suffix.lower(), "application/octet-stream")
        body = file.read_bytes()
        return 200, {"Content-Type": content_type}, body

    def _login_page(
        self,
        *,
        session: AuthenticatedSession | None = None,
        error: str | None = None,
        next_path: str = "/workbench/",
    ) -> str:
        safe_next = html.escape(_safe_next(next_path), quote=True)
        if session is not None:
            user_id = html.escape(session.user_id)
            eyebrow = "Public read-only demo" if self.public_demo else "Local full-stack preview"
            session_copy = (
                "The shared demo Viewer session is active for this browser. "
                "Only fixture data is available; do not enter confidential or production data."
                if self.public_demo
                else "Demo identity is active for this browser tab. The session lasts eight hours and is not a production credential."
            )
            return f"""<!doctype html>
<html lang="en" dir="ltr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CUBI preview session</title>
<style>{_LOGIN_CSS}</style></head>
<body><main class="card">
<p class="eyebrow">{eyebrow}</p>
<h1>You are signed in</h1>
<p>{session_copy} <code>{user_id}</code></p>
<p><a class="primary" href="{safe_next}">Open the CUBI workspace</a></p>
<form method="post" action="{LOGOUT_PATH}"><button class="secondary" type="submit">Sign out</button></form>
</main></body></html>"""
        cards = []
        users = (user for user in DEMO_USERS if not self.public_demo or user.role == "viewer")
        for user in users:
            label = html.escape(user.label_en)
            fa = html.escape(user.label_fa)
            role = html.escape(user.role)
            description = {
                "planner": "Read projects, edit activities, save layouts and publish schedule snapshots.",
                "viewer": "Read-only project access. Writes are denied by the server.",
                "admin": "Planner capabilities plus project creation.",
                "enterprise": "Enterprise reporting persona. Opens the /cubi Enterprise Workbench; its tier comes from the Engineering project_admin role, not from a separate Enterprise role.",
                "newcomer": "A new account with no project yet. Use it to create and open the first project.",
                "free": "A limited account. It has no Engineering entry and no project; it opens only the forms selected for it.",
            }[user.role]
            cards.append(
                f"""<form method="post" action="{LOGIN_PATH}" class="persona">
<input type="hidden" name="next" value="{safe_next}">
<button type="submit" name="role" value="{role}">
<span class="name">{label} <span class="fa" lang="fa" dir="rtl">{fa}</span></span>
<span class="desc">{html.escape(description)}</span>
</button></form>"""
            )
        error_block = (
            f'<p class="error" role="alert">{html.escape(error)}</p>' if error else ""
        )
        page_title = "CUBI public demo workspace" if self.public_demo else "CUBI local full-stack preview"
        eyebrow = "CUBI · PUBLIC READ-ONLY DEMO" if self.public_demo else "CUBI · local full-stack preview"
        lead = (
            "This is a public, read-only demonstration using shared fixture data. "
            "Do not enter real credentials, confidential information or production project data. "
            "Demo content may be reset. No production account or project is connected."
            if self.public_demo
            else "This page exists only on the local preview server. There is no password and no production identity. Each role is enforced by the real CUBI authorization policy after login."
        )
        data_notice = (
            "<strong>Shared demo data:</strong> all visitors see the same fixture projects in read-only mode. "
            "The real CUBI WSGI API and Shared Domain/Calculation Core power the workspace; no production data is used."
            if self.public_demo
            else "<strong>Demo data:</strong> two fixture projects are seeded into a guarded local SQLite database. The workspace reads and recalculates through the real WSGI API and Shared Domain/Calculation Core. No production system is contacted."
        )
        fa_notice = (
            "این یک پیش‌نمایش عمومی و فقط‌خواندنی با داده‌های آزمایشی مشترک است. اطلاعات محرمانه یا واقعی پروژه را وارد نکنید؛ داده‌ها ممکن است بازنشانی شوند."
            if self.public_demo
            else "این صفحه فقط برای پیش‌نمایش محلی است؛ دادهٔ نمایشی و نقش‌های آزمایشی است و به محیط تولید متصل نیست."
        )
        return f"""<!doctype html>
<html lang="en" dir="ltr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{page_title}</title>
<style>{_LOGIN_CSS}</style></head>
<body><main class="card">
<p class="eyebrow">{eyebrow}</p>
<h1>Choose a demo identity</h1>
<p class="lede">{lead}</p>
{error_block}
<div class="personas">{''.join(cards)}</div>
<p class="notice">{data_notice}</p>
{('<p class="notice"><a href="' + PRIVATE_LOGIN_PATH + '">Owner access · private staging</a></p>') if os.environ.get("CUBI_PREVIEW_PRIVATE_ACCESS_TOKEN", "").strip() else ""}
<p class="notice fa-note" lang="fa" dir="rtl">{fa_notice}</p>
<p class="meta">Seed: {html.escape(PREVIEW_SEED_VERSION)} · <a href="/preview/health">health</a> · <a href="/">landing page</a></p>
</main></body></html>"""

    def _banner(self, session: AuthenticatedSession) -> str:
        role = "viewer"
        for user in DEMO_USERS:
            if user.user_id == session.user_id:
                role = user.role
                break
        user_id = html.escape(session.user_id)
        role = html.escape(role)
        banner_title = (
            "PUBLIC DEMO · SHARED READ-ONLY DATA · NOT PRODUCTION"
            if self.public_demo
            else "LOCAL PREVIEW · DEMO DATA · NOT PRODUCTION"
        )
        banner_fa = (
            "پیش‌نمایش عمومی — دادهٔ مشترک فقط‌خواندنی — محیط تولید نیست"
            if self.public_demo
            else "پیش‌نمایش محلی — دادهٔ نمایشی — محیط تولید نیست"
        )
        return f"""<style>
  #cubi-preview-banner {{
    position: fixed; inset: auto 0 0 0; z-index: 2147483000;
    display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center;
    padding: 4px 12px; background: #f0f0f0; color: #111;
    font: 11px/1.5 "Segoe UI", Tahoma, system-ui, sans-serif;
    border-top: 1px solid #9a9a9a;
  }}
  #cubi-preview-banner strong {{ color: #a12a1f; letter-spacing: .04em; }}
  #cubi-preview-banner .fa {{ direction: rtl; unicode-bidi: isolate; }}
  #cubi-preview-banner .grow {{ flex: 1 1 auto; }}
  #cubi-preview-banner form {{ margin: 0; }}
  #cubi-preview-banner button {{
    border: 1px solid #7f9db9; background: linear-gradient(180deg, #fdfdfd, #e6e6e6); color: #111;
    border-radius: 0; padding: 1px 9px; cursor: pointer; font: inherit;
  }}
  #cubi-preview-banner button:hover {{ background: #e6f0fb; }}
</style>
<div id="cubi-preview-banner" role="status">
  <strong>{banner_title}</strong>
  <span class="fa">{banner_fa}</span>
  <span class="grow">Signed in as <b>{user_id}</b> ({role})</span>
  <form method="post" action="{LOGOUT_PATH}"><button type="submit">Sign out</button></form>
</div>
<style>body {{ padding-bottom: 46px; }}</style>"""

    @staticmethod
    def _status_text(status: int) -> str:
        reasons = {
            200: "OK",
            201: "Created",
            302: "Found",
            303: "See Other",
            304: "Not Modified",
            400: "Bad Request",
            401: "Unauthorized",
            403: "Forbidden",
            404: "Not Found",
            405: "Method Not Allowed",
            409: "Conflict",
            413: "Payload Too Large",
            500: "Internal Server Error",
            502: "Bad Gateway",
            503: "Service Unavailable",
        }
        return f"{status} {reasons.get(status, 'Response')}"


def _content_length(environ: Mapping[str, object]) -> int | None:
    raw = str(environ.get("CONTENT_LENGTH", "0") or "0")
    try:
        length = int(raw)
    except ValueError:
        return None
    if length < 0 or length > 64 * 1024:
        return None
    return length


_LOGIN_CSS = """
:root { color-scheme: dark; }
* { box-sizing: border-box; }
body {
  margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 28px 16px;
  background: radial-gradient(circle at 20% 0%, #1d4468 0%, #081a2f 46%, #050f1c 100%);
  color: #f3f8ff; font: 15px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif;
}
.card {
  width: min(760px, 100%); padding: 32px; border-radius: 18px;
  border: 1px solid rgba(255,255,255,.14);
  background: rgba(8, 26, 47, .88); box-shadow: 0 30px 80px rgba(0,0,0,.4);
}
.eyebrow { margin: 0 0 10px; color: #7fd1ff; font-size: 12px; letter-spacing: .14em; text-transform: uppercase; }
h1 { margin: 0 0 12px; font-size: clamp(26px, 4vw, 34px); line-height: 1.15; }
.lede { margin: 0 0 20px; color: #c5d6e8; }
.personas { display: grid; gap: 10px; margin: 22px 0; }
.persona button {
  width: 100%; text-align: left; cursor: pointer; color: inherit;
  border: 1px solid rgba(127, 209, 255, .32); border-radius: 12px;
  background: linear-gradient(180deg, rgba(30, 76, 118, .55), rgba(14, 39, 66, .55));
  padding: 15px 18px; display: grid; gap: 4px; font: inherit;
}
.persona button:hover, .persona button:focus-visible { outline: 2px solid #7fd1ff; outline-offset: 2px; }
.persona .name { font-weight: 700; font-size: 16px; }
.persona .fa { color: #9fc6e8; font-weight: 500; }
.persona .desc { color: #bed2e6; font-size: 13px; }
.notice { color: #a9bfd4; font-size: 13px; border-left: 3px solid #7fd1ff; padding-left: 12px; }
.fa-note { border-left: 0; border-right: 3px solid #7fd1ff; padding-left: 0; padding-right: 12px; }
.error { color: #ffb3b3; border: 1px solid #b54848; border-radius: 8px; padding: 10px 12px; }
.meta { color: #8fa8be; font-size: 12px; margin-bottom: 0; }
a { color: #8fd6ff; }
.primary {
  display: inline-block; margin: 6px 0 16px; padding: 10px 16px; border-radius: 8px;
  background: #0c8bcc; color: #fff; text-decoration: none; font-weight: 700;
}
.secondary {
  border: 1px solid rgba(255,255,255,.4); background: transparent; color: inherit;
  border-radius: 8px; padding: 8px 14px; font: inherit; cursor: pointer;
}
code { color: #ffd166; }
"""


def build_preview_application(runtime: PreviewRuntime) -> PreviewApplication:
    return PreviewApplication(runtime)


class PreviewRequestHandler(WSGIRequestHandler):
    # A dropped or idle browser connection must not block other requests.
    timeout = 10

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        sys.stderr.write(
            "%s - [%s] %s\n"
            % (self.address_string(), self.log_date_time_string(), format % args)
        )


class PreviewThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    """Serve browser assets concurrently without concurrent SQLite transactions."""

    daemon_threads = True
    request_queue_size = 64


def serve_preview(
    runtime: PreviewRuntime,
    *,
    host: str = "127.0.0.1",
    port: int = 4174,
) -> None:
    app = build_preview_application(runtime)
    server = make_server(
        host,
        port,
        app,
        server_class=PreviewThreadingWSGIServer,
        handler_class=PreviewRequestHandler,
    )
    display_host = host if host not in {"0.0.0.0", "::"} else "localhost"
    print("CUBI local full-stack preview (demo data, not production)")
    print(f"  URL:      http://{display_host}:{port}/")
    print(f"  Login:    http://{display_host}:{port}{LOGIN_PATH}")
    print(f"  Health:   http://{display_host}:{port}{HEALTH_PATH}")
    print(f"  Database: {runtime.database}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping CUBI local preview.")
    finally:
        server.server_close()

def _default_database() -> Path:
    root = Path(__file__).resolve().parents[3]
    return root / ".preview" / "cubi-preview.sqlite3"


def _default_web_root() -> Path:
    return Path(__file__).resolve().parents[3] / "apps" / "web"


def _is_loopback(host: str) -> bool:
    return host in {"127.0.0.1", "localhost", "::1"}


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cubi-preview",
        description=(
            "Run the CUBI Web client with the real WSGI API, SQLite persistence "
            "and Shared Domain/Calculation Core on a local demo database."
        ),
    )
    parser.add_argument("--database", type=Path, default=_default_database())
    parser.add_argument("--web-root", type=Path, default=_default_web_root())
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4174)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Back up the recognised preview database and rebuild the demo seed.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not _is_loopback(args.host) and os.environ.get("CUBI_PREVIEW_ALLOW_LAN") != "1":
        print(
            "Refusing to expose the demo login to a non-loopback address. "
            "The preview has no production authentication. Set "
            "CUBI_PREVIEW_ALLOW_LAN=1 only on a trusted machine.",
            file=sys.stderr,
        )
        return 2
    if not (args.web_root / "dist" / "web" / "src" / "landing-entry.js").is_file():
        print(
            f"Web build not found under {args.web_root}. Run `npm run build` in apps/web first.",
            file=sys.stderr,
        )
        return 2

    try:
        runtime = open_preview_runtime(
            args.database,
            web_root=args.web_root,
            reset=args.reset,
        )
    except PreviewRuntimeError as exc:
        print(f"Preview startup failed [{exc.code}]: {exc}", file=sys.stderr)
        return 1

    try:
        serve_preview(runtime, host=args.host, port=args.port)
    finally:
        runtime.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
