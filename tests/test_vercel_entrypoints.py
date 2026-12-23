"""Tests for the Vercel entrypoints in the ``apps/web`` project root.

The production Vercel project is rooted at ``apps/web``, so its functions live
in ``apps/web/api`` and import the runtime staged into ``vercel-runtime``.
These tests cover the bootstrap behaviour without a database: liveness must
stay honest, and every other route must report a configuration requirement
instead of pretending to be authenticated or ready.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
from pathlib import Path

import pytest

WEB_ROOT = Path(__file__).resolve().parents[1] / "apps" / "web"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    before = dict(os.environ)
    try:
        spec.loader.exec_module(module)
    finally:
        # The entrypoints default CUBI_WEB_ROOT for the deployed layout; never
        # leak that into the rest of the suite.
        os.environ.clear()
        os.environ.update(before)
    return module


@pytest.fixture()
def unconfigured(monkeypatch):
    for name in (
        "CONSTRUCTION_PM_DATABASE_URL",
        "CONSTRUCTION_PM_SESSION_SECRET",
        "CONSTRUCTION_PM_PUBLIC_ORIGIN",
    ):
        monkeypatch.delenv(name, raising=False)
    from construction_pm.deployment import production_runtime

    monkeypatch.setattr(production_runtime, "_RUNTIME", None)
    return _load("cubi_vercel_index", WEB_ROOT / "api" / "index.py"), _load(
        "cubi_vercel_shell", WEB_ROOT / "api" / "shell.py"
    )


def _call(app, method: str, path: str, query: str = "", body: bytes = b""):
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "wsgi.url_scheme": "https",
        "wsgi.input": io.BytesIO(body),
        "CONTENT_LENGTH": str(len(body)),
        "HTTP_X_FORWARDED_PROTO": "https",
    }
    captured: dict[str, object] = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = headers

    payload = b"".join(app(environ, start_response))
    headers = {key.lower(): value for key, value in captured["headers"]}
    return int(str(captured["status"]).split()[0]), headers, payload


def test_liveness_stays_available_without_configuration(unconfigured):
    index, _ = unconfigured
    status, headers, body = _call(index.app, "GET", "/api", "__path=health/live")
    assert status == 200
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert json.loads(body)["status"] == "ok"


def test_readiness_reports_configuration_required(unconfigured):
    index, _ = unconfigured
    status, _, body = _call(index.app, "GET", "/api", "__path=health/ready")
    assert status == 503
    assert json.loads(body) == {"status": "not_ready", "code": "CONFIGURATION_REQUIRED"}


def test_login_is_not_faked_when_configuration_is_missing(unconfigured):
    index, _ = unconfigured
    status, _, body = _call(index.app, "POST", "/api", "__path=session", b"{}")
    assert status == 503
    assert json.loads(body)["code"] == "CONFIGURATION_REQUIRED"


def test_app_shell_never_serves_workspace_html_without_configuration(unconfigured):
    _, shell = unconfigured
    status, headers, body = _call(shell.app, "GET", "/api/shell")
    assert status == 503
    assert headers["x-frame-options"] == "DENY"
    assert headers["x-content-type-options"] == "nosniff"
    assert b"<html" in body
    assert b"workspace" not in body.lower()


def test_entrypoints_expose_a_wsgi_callable():
    assert callable(_load("cubi_index_callable", WEB_ROOT / "api" / "index.py").app)
    assert callable(_load("cubi_shell_callable", WEB_ROOT / "api" / "shell.py").app)


def test_project_configuration_targets_the_authenticated_runtime():
    config = json.loads((WEB_ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert config["outputDirectory"] == "vercel-site"
    assert config["buildCommand"].endswith("vercel-project-build.mjs")
    for function in config["functions"].values():
        # The Vercel schema types includeFiles as one glob string.
        assert isinstance(function["includeFiles"], str)
        assert function["includeFiles"].startswith("vercel-runtime/")
    rewrites = {entry["source"]: entry["destination"] for entry in config["rewrites"]}
    assert rewrites["/app"] == "/api/shell?__path=app"
    assert rewrites["/app/"] == "/api/shell?__path=app"
    assert rewrites["/app/:path*/"] == "/api/shell?__path=app/:path*"
    assert rewrites["/enterprise"] == "/api/shell?__path=enterprise"
    assert rewrites["/enterprise/"] == "/api/shell?__path=enterprise"
    assert rewrites["/api/:path*"] == "/api?__path=:path*"
    # RFC 8414 fixes the metadata document at the issuer root, and this is the
    # configuration the deployed project builds from, so the mapping has to live
    # here rather than only in the repository-root copy.
    discovery = "/.well-known/oauth-authorization-server"
    assert rewrites[discovery] == "/api?__path=" + discovery.lstrip("/")
    redirects = {entry["source"]: entry["destination"] for entry in config.get("redirects", [])}
    # The Enterprise document links back to ``/workbench/``; the deployment must
    # serve the Personal Workbench document there instead of the platform 404.
    # It is the same application shell as ``/app``: the client router keys the
    # Personal Workbench off the address, so the address must stay ``/workbench/``.
    assert rewrites["/workbench"] == "/api/shell?__path=workbench"
    assert rewrites["/workbench/"] == "/api/shell?__path=workbench"
    assert rewrites["/workbench/:path*"] == "/api/shell?__path=workbench/:path*"
    assert rewrites["/admin"] == "/api/shell?__path=admin"
    assert rewrites["/admin/"] == "/api/shell?__path=admin"
    assert rewrites["/admin/:path*"] == "/api/shell?__path=admin/:path*"
    assert "/workbench" not in redirects
    headers = {
        entry["source"]: {item["key"]: item["value"] for item in entry["headers"]}
        for entry in config["headers"]
    }
    assert headers["/login"]["Cache-Control"] == "no-store"
    assert headers["/login"]["X-Frame-Options"] == "DENY"
    assert headers["/login.html"]["X-Content-Type-Options"] == "nosniff"
    assert headers[discovery]["Cache-Control"] == "no-store"
    assert headers[discovery]["X-Content-Type-Options"] == "nosniff"


def test_the_discovery_documents_are_mapped_by_every_project_configuration():
    """Two configurations exist; the deployed project reads only one of them.

    A connector probes the issuer root for two documents: RFC 8414 for the authority
    that issues its token, RFC 9728 for the resource that refuses it. A mapping living
    solely in the repository-root copy leaves the deployed app answering the platform's
    own 404 - which is what row 74 measured. The mapping stays narrow on purpose: only
    these named documents are diverted into an authenticated function, never all of
    ``/.well-known/``.
    """
    documents = {
        "/.well-known/oauth-authorization-server":
            "/api?__path=.well-known/oauth-authorization-server",
        "/.well-known/oauth-protected-resource":
            "/api?__path=.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/:path*":
            "/api?__path=.well-known/oauth-protected-resource/:path*",
    }
    repo_root = WEB_ROOT.parents[1]
    for name in (repo_root / "vercel.json", WEB_ROOT / "vercel.json"):
        config = json.loads(name.read_text(encoding="utf-8"))
        sources = [entry["source"] for entry in config["rewrites"]]
        for source, destination in documents.items():
            assert sources.count(source) == 1, (name, source, sources)
            assert any(
                entry["source"] == source and entry["destination"] == destination
                for entry in config["rewrites"]
            ), (name, source)
        assert sorted(s for s in sources if s.startswith("/.well-known/")) == sorted(
            documents
        ), (name, sources)
        headers = {
            entry["source"]: {item["key"]: item["value"] for item in entry["headers"]}
            for entry in config["headers"]
        }
        for source in (
            "/.well-known/oauth-authorization-server",
            "/.well-known/oauth-protected-resource",
            "/.well-known/oauth-protected-resource/(.*)",
        ):
            assert headers[source]["Cache-Control"] == "no-store", (name, source)
            assert headers[source]["X-Content-Type-Options"] == "nosniff", (name, source)



# The project's ``rootDirectory`` is ``apps/web``, so only the second file below reaches a
# deployment. The pair is recorded here as a ledger: what the deployed copy adds, and the four
# build fields where the two files are allowed to disagree.
DEPLOYED_ONLY_REWRITES = {
    "/dist/ai-workbench-entry.bundle.js": "/dist/web/src/ai-workbench-entry.bundle.js",
    "/dist/enterprise-entry.bundle.js": "/dist/web/src/enterprise-entry.bundle.js",
    "/dist/global-assistant-launcher.bundle.js": "/dist/web/src/global-assistant-launcher.bundle.js",
    "/dist/main.bundle.js": "/dist/web/src/main.bundle.js",
    "/preview": "/api?__path=preview",
    "/preview/:path*": "/api?__path=preview/:path*",
}
DEPLOYED_ONLY_HEADER_SOURCES = ["/preview/(.*)"]
DIVERGING_CONFIGURATION_FIELDS = ["buildCommand", "functions", "installCommand", "outputDirectory"]
ROUTING_FIELDS = ("redirects", "rewrites", "headers")


def _entries_by_source(config, kind):
    entries = {}
    for entry in config.get(kind) or []:
        assert entry["source"] not in entries, ("duplicate source", kind, entry["source"])
        entries[entry["source"]] = entry
    return entries


def _header_pairs(entry):
    return {item["key"]: item["value"] for item in entry.get("headers") or []}


def test_the_two_project_configurations_diverge_only_in_their_build_fields():
    """Routing must stay shared; only the four build fields may differ.

    Row 75 measured what a quiet divergence costs: the issuer-root discovery document was
    mapped only in the repository-root copy, which the deployed project never reads, so the
    live application answered the platform's own 404 at the path RFC 8414 requires. The two
    files are separate on purpose where a build is concerned - the root copy stages functions
    from ``src`` and the deployed one from ``vercel-runtime`` - so this test does not force
    them together. It pins the difference, which makes any further drift an explicit edit
    rather than a surprise a connector discovers in production.
    """
    repo_root = WEB_ROOT.parents[1]
    root = json.loads((repo_root / "vercel.json").read_text(encoding="utf-8"))
    deployed = json.loads((WEB_ROOT / "vercel.json").read_text(encoding="utf-8"))

    root_rewrites = _entries_by_source(root, "rewrites")
    deployed_rewrites = _entries_by_source(deployed, "rewrites")
    unmapped = sorted(set(root_rewrites) - set(deployed_rewrites))
    assert unmapped == [], (
        "the deployed project does not map sources the root copy names: %s" % unmapped)
    disagreed = sorted(
        source for source in set(root_rewrites) & set(deployed_rewrites)
        if root_rewrites[source].get("destination") != deployed_rewrites[source].get("destination"))
    assert disagreed == [], ["shared rewrite sources with different destinations"] + disagreed
    extra = sorted(set(deployed_rewrites) - set(root_rewrites))
    assert extra == sorted(DEPLOYED_ONLY_REWRITES), extra
    for source, destination in DEPLOYED_ONLY_REWRITES.items():
        assert deployed_rewrites[source].get("destination") == destination, source

    root_headers = _entries_by_source(root, "headers")
    deployed_headers = _entries_by_source(deployed, "headers")
    missing_headers = sorted(set(root_headers) - set(deployed_headers))
    assert missing_headers == [], (
        "the deployed project sets no headers for sources the root copy does: %s" % missing_headers)
    differed_headers = sorted(
        source for source in set(root_headers) & set(deployed_headers)
        if _header_pairs(root_headers[source]) != _header_pairs(deployed_headers[source]))
    assert differed_headers == [], ["shared header sources with different pairs"] + differed_headers
    assert sorted(set(deployed_headers) - set(root_headers)) == DEPLOYED_ONLY_HEADER_SOURCES

    differing = sorted(key for key in set(root) | set(deployed)
                       if key not in ROUTING_FIELDS and root.get(key) != deployed.get(key))
    assert differing == DIVERGING_CONFIGURATION_FIELDS, differing
    assert root["buildCommand"] == "bash scripts/vercel_build.sh"
    assert root["outputDirectory"] == "public"
    assert root["installCommand"] == "npm --prefix apps/web ci --no-audit --no-fund"
    assert all("apps/web/*.html" in entry["includeFiles"] for entry in root["functions"].values())
    assert deployed["buildCommand"] == "node scripts/vercel-project-build.mjs"
    assert deployed["outputDirectory"] == "vercel-site"
    assert deployed["installCommand"] == "npm ci --no-audit --no-fund && node scripts/prepare-vercel-runtime.mjs"
    assert all(entry["includeFiles"] == "vercel-runtime/**" for entry in deployed["functions"].values())


FUNCTION_ENTRY_NAMES = ["api/index.py", "api/shell.py"]
UNSET_TOP_LEVEL_FIELDS = ["cleanUrls", "trailingSlash"]
UNSET_FUNCTION_FIELDS = ["memory", "maxDuration"]
SHELL_REWRITE_SOURCES = ["/app", "/app/", "/app.html"]
SHELL_REWRITE_DESTINATION = "/api/shell?__path=app"
API_CATCH_ALL_DESTINATION = "/api?__path=:path*"


def _configured_functions(config, label):
    """Each function entry holds one string field, and only the two WSGI handlers exist."""
    functions = config.get("functions")
    assert isinstance(functions, dict), (label, type(functions).__name__)
    assert sorted(functions) == FUNCTION_ENTRY_NAMES, [label, sorted(functions)]
    for name, entry in functions.items():
        assert isinstance(entry, dict), (label, name, type(entry).__name__)
        assert sorted(entry) == ["includeFiles"], (label, name, sorted(entry))
        assert isinstance(entry["includeFiles"], str), (
            label, name, "includeFiles must stay a single glob string, not %s"
            % type(entry["includeFiles"]).__name__)
        for field in UNSET_FUNCTION_FIELDS:
            assert field not in entry, (label, name, field)
    return functions


def test_the_configurations_keep_the_function_shape_the_document_describes():
    """Pin the shape the section claims, in both committed configurations.

    Row 76 pinned which fields the two files may differ in. This pins what neither of them may
    contain. The section says ``includeFiles`` is "a single glob (`vercel-runtime/**`): the Vercel
    schema types it as a string, and an array makes the whole configuration invalid", that the
    functions map has the two WSGI entries, that per-function ``memory`` and ``maxDuration`` are
    "intentionally not set; plan defaults apply", and that ``/login`` is static while ``/app`` and
    its two siblings are rewritten to the shell. Each of those is a shape fact a future edit can
    break without changing any destination, so the assertions below read the files rather than the
    prose; row 77 measured them at @`row77-shape-1797702330.json`.
    """
    repo_root = WEB_ROOT.parents[1]
    for label, path in (("repository root", repo_root / "vercel.json"),
                        ("deployed project", WEB_ROOT / "vercel.json")):
        config = json.loads(path.read_text(encoding="utf-8"))
        _configured_functions(config, label)
        for field in UNSET_TOP_LEVEL_FIELDS:
            assert field not in config, (label, field)
        assert config.get("framework") is None, (label, config.get("framework"))
        rewrites = _entries_by_source(config, "rewrites")
        assert rewrites["/api/:path*"]["destination"] == API_CATCH_ALL_DESTINATION, label
        for source in SHELL_REWRITE_SOURCES:
            assert rewrites[source]["destination"] == SHELL_REWRITE_DESTINATION, (label, source)


def test_shell_resolves_each_workspace_route_without_a_second_shell():
    shell = _load("cubi_shell_paths", WEB_ROOT / "api" / "shell.py")
    assert shell._workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": "__path=app"}) == "/app"
    assert shell._workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": "__path=enterprise"}) == "/enterprise"
    assert shell._workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": "__path=enterprise/"}) == "/enterprise"
    assert shell._workspace_path({"PATH_INFO": "/enterprise/", "QUERY_STRING": ""}) == "/enterprise"
    # The Personal Workbench and the administration panel are documents of the
    # same session-gated family and ship no static file of their own.
    assert shell._workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": "__path=workbench"}) == "/workbench"
    assert shell._workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": "__path=admin"}) == "/admin"
    # An unknown rewrite never turns into an arbitrary route.
    assert shell._workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": "__path=docs"}) == "/app"
    assert shell._workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": "__path=etc/passwd"}) == "/app"

def test_canonical_preview_routes_api_and_shell_through_the_same_runtime(monkeypatch):
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.delenv("VERCEL_TARGET_ENV", raising=False)
    monkeypatch.setenv("CUBI_PREVIEW_USE_CANONICAL_DATABASE", "1")
    index = _load("cubi_canonical_index", WEB_ROOT / "api" / "index.py")
    shell = _load("cubi_canonical_shell", WEB_ROOT / "api" / "shell.py")
    calls = []

    class CanonicalRuntime:
        def __call__(self, environ, start_response):
            calls.append((environ["REQUEST_METHOD"], environ["PATH_INFO"]))
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "9")])
            return [b"canonical"]

    runtime = CanonicalRuntime()
    monkeypatch.setattr(index, "get_runtime", lambda: runtime)
    monkeypatch.setattr(shell, "get_runtime", lambda: runtime)

    api_status, _, api_body = _call(index.app, "GET", "/api", "__path=health/ready")
    shell_status, _, shell_body = _call(shell.app, "GET", "/api/shell", "__path=app")

    assert api_status == shell_status == 200
    assert api_body == shell_body == b"canonical"
    assert calls == [("GET", "/api"), ("GET", "/app")]


def test_supabase_session_pooler_integration_dsn_is_accepted(monkeypatch, tmp_path):
    from construction_pm.deployment.production_runtime import ProductionSettings

    (tmp_path / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (tmp_path / "app.html").write_text("<!doctype html>", encoding="utf-8")
    dsn = "postgresql://postgres.project-ref:secret@aws-0-eu-central-1.pooler.supabase.com:5432/postgres?sslmode=require"
    monkeypatch.delenv("CONSTRUCTION_PM_DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_URL_NON_POOLING", dsn)
    monkeypatch.setenv("CONSTRUCTION_PM_SESSION_SECRET", "test-session-secret-with-at-least-32-characters")
    monkeypatch.setenv("CONSTRUCTION_PM_PUBLIC_ORIGIN", "https://preview.example.test")
    monkeypatch.setenv("CUBI_WEB_ROOT", str(tmp_path))

    settings = ProductionSettings.from_environment()

    assert settings.database_url == dsn
    assert settings.public_origin == "https://preview.example.test"


def test_shipped_html_contains_no_unresolved_merge_markers():
    """The public documents are served verbatim.

    A conflict marker left in a committed page is not a build error: Vercel
    serves it and the marker becomes visible text on the live preview. Guard
    every HTML document the project ships, including the nested locales.
    """

    documents = [*WEB_ROOT.glob("*.html"), *WEB_ROOT.glob("public/**/*.html")]
    assert documents, "the project ships HTML documents"

    def markers(text: str) -> list[str]:
        found = []
        for number, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if (
                stripped.startswith("<<<<<<<")
                or stripped.startswith(">>>>>>>")
                or re.fullmatch(r"={7}", stripped)
            ):
                found.append(f"{number}:{line}")
        return found

    offenders = {
        str(path.relative_to(WEB_ROOT)): markers(path.read_text(encoding="utf-8"))
        for path in documents
    }
    assert {name: found for name, found in offenders.items() if found} == {}

def test_supabase_direct_dsn_uses_the_explicit_project_pooler_host(monkeypatch, tmp_path):
    from construction_pm.deployment.production_runtime import ProductionSettings

    (tmp_path / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (tmp_path / "app.html").write_text("<!doctype html>", encoding="utf-8")
    dsn = "postgresql://postgres:secret@db.pbgosszuzemljgoccppk.supabase.co:5432/postgres?sslmode=require"
    monkeypatch.delenv("CONSTRUCTION_PM_DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_URL_NON_POOLING", dsn)
    monkeypatch.setenv("CUBI_DATABASE_POOLER_HOST", "aws-0-eu-central-1.pooler.supabase.com")
    monkeypatch.setenv("CONSTRUCTION_PM_SESSION_SECRET", "test-session-secret-with-at-least-32-characters")
    monkeypatch.setenv("CONSTRUCTION_PM_PUBLIC_ORIGIN", "https://preview.example.test")
    monkeypatch.setenv("CUBI_WEB_ROOT", str(tmp_path))

    settings = ProductionSettings.from_environment()

    assert settings.database_url == (
        "postgresql://postgres.pbgosszuzemljgoccppk:secret@"
        "aws-0-eu-central-1.pooler.supabase.com:6543/postgres?sslmode=require"
    )
